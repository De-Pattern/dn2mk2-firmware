"""Stability audit F48, trial AB (pass 18): park.asm in the runner. One stock voice (track 0) on its machine's default
sound with a short release: a note at block 1, its release at block OFF, the next note at block SECOND; the fifteen other
voices MIDI, as the gate's scenes have them. Run twice: park.asm on (as the image has it) and off (the runner skips it, so
the image is the same and stock is as it was). For each block: the per-block call's instructions, L2 and DDR accesses,
park.asm's own, the parked mask, the voice's block after its chain. Then:

- what a parked voice gives back: the mean per-block cost while it is parked, off less on, on the gate's clock
  (instructions + 0.9 x (4 L2 + 10 DDR)) and on the fitted one (instructions + 3.6 L2 + 3.76 DDR), and park.asm's own;
- the second note: the most its 32-sample blocks differ, off against on, from SECOND on (bit-identical is 0), and the
  first block it sounds in each run (the strike block).

    pypy scripts/audit_park_trial.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--types 0,1,2]
--off -1: a held note (no release): it must never be parked. --release 100: a long tail. --lock-at B: masks 38 and 40 alone
at block B (a trigger with no note bit): a parked voice must be given back its machine at B.
"""
from __future__ import annotations

import argparse
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4               # noqa: E402

NAMES = ("FM TONE", "WAVETONE", "FM DRUM", "SWARMER")
S = dsp.PARK_STATE_L2
MASK, NPARK = S + 8, S + 12
STILL = S + 0x2C0


def f32(w):
    return struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]


def frames(sound, machines, a, typ, track=0):
    def fb(b):
        f = R.base_frame(sound, machines, t0=typ if track == 0 else 4, trigger=False)
        if track:
            f.header(R.FR.MACHINE, track, typ)
        f.sound(track, machines.get(typ, {}))
        f.param(track, 85, a.release << 8)
        if getattr(a, "phrt", None) is not None:
            f.param(track, 33, a.phrt)               # FM TONE's PHASE RESET: 0x100 on, 0 off
        if getattr(a, "moved", None) and b >= a.moved[2]:
            f.param(track, a.moved[0], a.moved[1])   # (audit F70) one setting moved, and kept
        if getattr(a, "swap", None):                 # (the sibling's F128) two settings that trade values on block AT, and keep them
            s1, s2, v1, v2, at = a.swap
            f.param(track, s1, v2 if b >= at else v1)
            f.param(track, s2, v1 if b >= at else v2)
        if getattr(a, "tune", None) and b >= a.tune[1]:
            f.put(R.FR.MASTER_TUNE, a.tune[0])       # (audit F72) MASTER TUNE turned, and kept
        if getattr(a, "noteword", None) and b >= a.noteword[1]:
            f.header(R.FR.NOTE, track, a.noteword[0])            # (audit F72) the track's NOTE word moved with no trigger
        if b >= a.second and getattr(a, "note2", None):
            f.header(R.FR.NOTE, track, a.note2 << 8)
        if b in (1, a.second):
            f.trigger(track, masks=(34, 38))
        elif b == a.off:
            f.trigger(track, masks=(36, 40))
        elif b == a.lock_at:                     # a trigless lock's masks 38 and 40 alone (no note bit), as a parked voice may see
            f.trigger(track, masks=(38, 40))
        return f.to_bytes()
    return fb


def run(init, fb, blocks, counts, track=0, still_at=None):
    """STILL_AT: at this block the voice's page counts as having stood still for PARK_STILL blocks (128 ms the runner need not play)"""
    rows, state = [], init
    i7 = m2.word_reg(init, "I7")
    for b in range(blocks):
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        m4.PARK_LAST.clear()
        if b == still_at:
            m2.poke(state.state, STILL + 4 * track, 0)
        r = m4.unpack_call(state, fb(b), i7=i7)
        park = (m4.PARK_LAST.get("instructions", 0), counts["L2"], counts["DDR"])
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        res = fx.run(r, 8_000_000, m4.fixups())
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped: {res[0]} {getattr(res[1], 'pc_sw', None)}")
        buf = m2.word(r.state, 0x254A60 + 4 * track) or 0             # its track buffer, as the chain left it
        out = [f32(m2.word(r.state, buf + 4 * k) or 0) for k in range(32)]
        rows.append({"b": b, "instr": res[2], "L2": counts["L2"], "DDR": counts["DDR"], "park": park,
                     "mask": m2.word(r.state, MASK) or 0, "n": m2.word(r.state, NPARK) or 0,
                     "type": m2.word(r.state, 0x2554B8 + 0x234 * track + 0x1B4), "out": out})
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--types", default="0,1,2")
    ap.add_argument("--track", type=int, default=0)
    for k, v in (("off", 5), ("second", 56), ("blocks", 64), ("release", 2), ("lock_at", -1)):
        ap.add_argument(f"--{k.replace('_', '-')}", dest=k, type=int, default=v)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        print(f"park.asm in the image: {bool(m2.word(init.state, dsp.PARK_L2_LOAD))}; PARK_BLOCKS {dsp.PARK_BLOCKS}; "
              f"track {a.track}, note 1, release {a.off}, next note {a.second}, release knob {a.release}", flush=True)
        for typ in (int(x) for x in a.types.split(",")):
            got = {}
            for on in (False, True):
                m4.PARK = on
                got[on] = run(init, frames(sound, machines, a, typ, a.track), a.blocks, counts, a.track)
            m4.PARK = True
            off, on = got[False], got[True]
            pk = lambda rows, b: max(abs(x) for x in rows[b]["out"])                                   # noqa: E731
            parked = [r["b"] for r in on if r["mask"] >> a.track & 1]
            first = parked[0] if parked else None
            print(f"\n{NAMES[typ]}: parked blocks {first}..{parked[-1] if parked else None} ({len(parked)}); "
                  f"record type while parked {sorted({on[b]['type'] for b in parked})}", flush=True)
            print("  peak per block, off: " + " ".join(f"{pk(off, b):.0e}" for b in range(a.blocks)))
            print("  peak per block, on:  " + " ".join(f"{pk(on, b):.0e}" for b in range(a.blocks)))
            if parked:
                span = [b for b in parked if b > first]        # the block it is first parked runs the voice once more
                mean = lambda rows, k: sum(rows[b][k] for b in span) / len(span)                       # noqa: E731
                d = {k: mean(off, k) - mean(on, k) for k in ("instr", "L2", "DDR")}
                pi = sum(on[b]["park"][0] for b in span) / len(span)
                pl2 = sum(on[b]["park"][1] for b in span) / len(span)
                pddr = sum(on[b]["park"][2] for b in span) / len(span)
                print(f"  given back a block while parked (off - on): {d['instr']:.0f} instructions, {d['L2']:.0f} L2, "
                      f"{d['DDR']:.0f} DDR -> gate clock {d['instr'] + 0.9 * (4 * d['L2'] + 10 * d['DDR']):.0f}, "
                      f"fitted {d['instr'] + 3.6 * d['L2'] + 3.76 * d['DDR']:.0f}")
                print(f"  park.asm itself a block: {pi:.0f} instructions, {pl2:.0f} L2, {pddr:.0f} DDR "
                      f"(gate clock {pi + 0.9 * (4 * pl2 + 10 * pddr):.0f}, fitted {pi + 3.6 * pl2 + 3.76 * pddr:.0f})")
                pre = [b for b in range(a.off + 1, first)]
                if pre:
                    print(f"  park.asm on the quiet blocks before the park (it reads the buffer): "
                          f"{sum(on[b]['park'][0] for b in pre) / len(pre):.0f} instructions, "
                          f"{sum(on[b]['park'][2] for b in pre) / len(pre):.0f} DDR")
            diff = [max(abs(x - y) for x, y in zip(off[b]["out"], on[b]["out"])) for b in range(a.blocks)]
            strike = lambda rows: next((b for b in range(a.second, a.blocks) if pk(rows, b) > 1e-6), None)   # noqa: E731
            print(f"  second note: the most a block differs from block {a.second} on: {max(diff[a.second:]):.1e}; "
                  f"before it: {max(diff[:a.second]):.1e}; sounds from block off {strike(off)}, on {strike(on)}; "
                  f"peak off {max(pk(off, b) for b in range(a.second, a.blocks)):.4f} on {max(pk(on, b) for b in range(a.second, a.blocks)):.4f}",
                  flush=True)


if __name__ == "__main__":
    main()
