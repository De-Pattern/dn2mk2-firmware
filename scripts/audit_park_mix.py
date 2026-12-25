"""Stability audit pass 31: what a parked voice's track does at the MAIN MIX (after the track buffer the other park checks read):
the track's pan (89), volume (90), the FX sends (86..88) and the header's LEVEL (116 + 2t), moved while the voice is parked.

As scripts/audit_park_outside.py (FM TONE, PHASE RESET on, a note at 1, its release at OFF, the page counted as still from
block 2, one thing moved at MOVE while parked and kept, the next note at SECOND), but each block's main mix is read where the
engine call leaves it when it returns (dnfw.sampler.machines.MIX_BUF: L 32 floats, then R 32), park.asm on and off.
Reported per case: the parked blocks, whether the move woke the voice, and the next note's most different sample of the sixteen voices' panned
buffers (L and R) against their peak, from SECOND.

    DNFW_G12_WIDE=1 pypy scripts/audit_park_mix.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        [--track 0] [--cases pan,vol,sends,level] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4               # noqa: E402
import audit_park_outside as PO                                   # noqa: E402
from dnfw.sampler import machines as SM                           # noqa: E402

STILL = dsp.PARK_STATE_L2 + 0x2C0
PANNED = 0x257EE8                                                # each voice's stereo buffer after the pan stage (docs/stereo-assessment.md)
MASK = dsp.PARK_STATE_L2 + 8


def f32(w):
    return struct.unpack("<f", struct.pack("<I", (w or 0) & 0xFFFFFFFF))[0]


def run(init, fb, blocks, track, still_at=2):
    rows, state = [], init
    i7 = m2.word_reg(init, "I7")
    for b in range(blocks):
        if b == still_at:
            m2.poke(state.state, STILL + 4 * track, 0)
        r = m4.unpack_call(state, fb(b), i7=i7)
        res = fx.run(r, 8_000_000, m4.fixups())
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped: {res[0]}")
        # the engine call (sw 0x1c2712, given R4 = MIX_BUF by the handler) leaves the block's main mix there when it returns;
        # the driver's next call (0x1c9d3f, wr_pvmix's site) only copies it to the SPORT page, which this runner does not run
        # (MIX_BUF reads 0.0 here: the runner does not model stock's FX and master path, which goes NaN and is cleared;
        # docs/user-reports.md T3.) So each voice's stereo buffer after stock's pan stage (sw 0x1c9ae7..0x1c9b30:
        # 0x257ee8 + 0x100 v, L 32 floats, R 32 at +0x80), which the sends and the main bus read: all sixteen voices
        mix = [f32(m2.word(r.state, PANNED + 0x100 * v + 4 * k)) for v in range(16) for k in range(64)]
        rows.append({"b": b, "mask": m2.word(r.state, MASK) or 0, "mix": mix})
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--track", type=int, default=0)
    ap.add_argument("--cases", default="pan,vol,sends,level")
    ap.add_argument("--json", type=pathlib.Path)
    for k, v in (("off", 5), ("second", 44), ("blocks", 52), ("release", 2), ("move", 28), ("phrt", 0x100)):
        ap.add_argument(f"--{k}", type=int, default=v)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    f0 = PO.frames(sound, machines, a, [])(0)
    word = lambda off: f0[off] | f0[off + 1] << 8                # noqa: E731
    val = lambda s: word(R.FR.slot_offset(a.track, s))           # noqa: E731
    want = a.cases.split(",")
    cases = [("none", [])]
    if "pan" in want:
        cases += [("pan (89) hard left", [("param", 89, 0x0000)]), ("pan (89) hard right", [("param", 89, 0x7F00)])]
    if "vol" in want:
        cases.append(("volume (90)", [("param", 90, PO.away(val(90)))]))
    if "sends" in want:
        cases += [(f"slot {s}", [("param", s, PO.away(val(s)))]) for s in (86, 87, 88)]
    if "level" in want:
        lv = word(R.FR.header_offset(R.FR.LEVEL, a.track))
        cases.append(("header LEVEL", [("header", R.FR.LEVEL, PO.away(lv))]))
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = []
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        for name, moves in cases:
            got = {}
            for on in (False, True):
                m4.PARK = on
                got[on] = run(init, PO.frames(sound, machines, a, moves), a.blocks, a.track)
            m4.PARK = True
            no, yes = got[False], got[True]
            parked = [r["b"] for r in yes if r["mask"] >> a.track & 1]
            pk = lambda rows, b: max(abs(x) for x in rows[b]["mix"])                                  # noqa: E731
            dif = lambda b: max(abs(x - y) for x, y in zip(no[b]["mix"], yes[b]["mix"]))             # noqa: E731
            loud = max(pk(no, b) for b in range(a.second, a.blocks))
            diff = max(dif(b) for b in range(a.second, a.blocks))
            woke = (parked[-1] == a.move - 1) if parked and a.move in range(parked[0], a.second) else None
            row = {"track": a.track, "case": name, "moves": [[k, i, v] for k, i, v in moves],
                   "parked": [parked[0], parked[-1]] if parked else None, "woken at the move": woke,
                   "mix peak": loud, "diff": diff, "rel": diff / loud if loud else None,
                   "quiet blocks before SECOND, most different": max(dif(b) for b in range(a.move, a.second)),
                   "per block from SECOND": [dif(b) for b in range(a.second, min(a.blocks, a.second + 8))],
                   "voice 0 L peak, R peak at SECOND + 2": [max(abs(x) for x in no[a.second + 2]["mix"][:32]),
                                                            max(abs(x) for x in no[a.second + 2]["mix"][32:64])],
                   "voices with any sound from SECOND": sorted({i // 64 for b in range(a.second, a.blocks)
                                                                for i, x in enumerate(no[b]["mix"]) if abs(x) > 1e-6})}
            out.append(row)
            print(json.dumps(row), flush=True)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
