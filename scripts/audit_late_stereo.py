"""Stability audit pass 33: F76 (stab/v119 2811e54a) measured. A stereo note struck on a late block: is it promised a slot?

guard.tail_limit's Chain.limit counts STREF, the stereo slots there is no time for: SLOTS less those that fit in
R10 after our entry (MARK - MARK0) and DRUM_ROOM, at SLOT_NEEDS each. A stereo note with no slot is promised one only if
STNEXT + STREF < SLOTS; otherwise it is EX_MIX, L and R in one, until its next note (perc/program.py stereo_expect).
Before 2811e54a R10 was P - TAILX - P/32 with P the time left (TICK_LEFT, v1.19), so a late block refused slots for the
whole note; since 2811e54a it is FRAME - FRAME/32 - TAILX (a whole frame's), and LIMIT alone uses the time left.

The clock is scripts/audit_late_tick.py's (a block starts at its tick or when the one before it ended; one block made
long so that the next starts X late). The scene: tracks 0..N-1 ONESHOT on the pool's fifth slot, a stereo sample
(audit_guard_scenes.stereo_slot: BEAT on the left, the same a quarter later on the right), all struck on block HIT_AT + 1
only, the late block; tracks N..15 TRX-CY struck every 4 blocks (the same block among them: a busy frame).
Per block: how late it starts, LIMIT, STREF, the slots in use (ANY) and their voices, EXPECT's bit 0 for each stereo
track (the promise), its cost word, and how far the block's end is past the next tick (+ is late).

    pypy scripts/audit_late_stereo.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        [--stereo 4] [--lates 0,60000,133333,250000] [--band 333334,1000000] [--json out.json]

Run it from each tree (it imports that tree's runner): the build (2811e54a or later) against 1b699649 with --band (trial
AM's band on the build before F76: the control). A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import gc
import json
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_late_guard as LG                            # noqa: E402
import audit_late_tick as LT                             # noqa: E402
from audit_reserve import EC, FR, G, R, SM, dsp, fx, m1, m2, m4   # noqa: E402
from dnfw.sampler import live as SL                      # noqa: E402
from dnfw.sampler import stereo as ST                    # noqa: E402
from dnfw.sampler.program import V as SV                 # noqa: E402

STEREO_AT = dsp.SMP_POOL_DDR + 0x100000


def stereo_slot(state) -> None:
    """the pool's fifth slot, as audit_guard_scenes.stereo_slot"""
    pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
    for k, x in enumerate(pcm):
        m2.poke(state, STEREO_AT + 4 * k, (x & 0xFFFF) | (pcm[(k + len(pcm) // 4) % len(pcm)] & 0xFFFF) << 16)
    rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
    for k, w in enumerate((STEREO_AT, len(pcm), rate, SM.FMT_I16S)):
        m2.poke(state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
    m2.poke(state, dsp.SMP_POOL_DDR + 4, 5)


def frames(sound, machines, nst: int, strike_at: int):
    one = SM.TYPE_OF["ONESHOT"]
    sw = R.smp_words({SM.SAMP_REC: 5})
    perc = EC.perc("TRX-CY")

    def fb(b):
        hit = b % 4 == 1
        f = R.base_frame(sound, machines, t0=one, overrides=sw, trigger=b == strike_at)
        for t in range(1, 16):
            typ, w = (one, sw) if t < nst else EC.words_of(perc)
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
            f.header(FR.NOTE, t, EC.NOTES[t % 4] if t >= nst else 0x3C00)
            if (t < nst and b == strike_at) or (t >= nst and hit):
                f.trigger(t)
        return f.to_bytes()
    return fb


def words(st, nst) -> dict:
    """the stereo words as a block left them (read before the next block's unpack: the state is run in place)"""
    def w(a):
        return m2.word(st, a) or 0
    from dnfw.waverider import fxrest as FX
    return {"stref": w(ST.STREF), "stnext": w(ST.STNEXT), "any": w(ST.ANY), "tailx": w(FX.TAILX), "tail_w": w(G.TAIL),
            "entry": (w(G.MARK) - w(G.MARK0)) & 0xFFFFFFFF,
            "slot_voices": [w(ST.VOICE + 4 * k) for k in range(ST.SLOTS)],
            "expect": [w(ST.EXPECT + 4 * t) for t in range(nst)],
            "cost": [w(G.COST_SMP + 4 * t) for t in range(nst)],
            "on": [w(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["on"]) for t in range(nst)],
            "pos": [w(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["pos"]) for t in range(nst)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--stereo", type=int, default=4, help="stereo sample tracks (0..N-1)")
    ap.add_argument("--lates", default="0,60000,133333,250000")
    ap.add_argument("--band", default="")
    ap.add_argument("--tail", type=int, default=0)
    ap.add_argument("--blocks", type=int, default=20)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    real = dsp.objects
    if a.band:
        import sharc_waverider_m3 as m3
        from dnfw.image import sharc_object
        from dnfw.perc import guard as _G
        work = pathlib.Path(tempfile.mkdtemp(dir=R.OUT))

        def enc(v):
            return sharc_object.load_bytes(m3._selas_line(f"R10 = {v:#x};", work)[0])
        lo, hi = (int(x) for x in a.band.split(","))
        swap = {enc(_G.PERIOD_MIN): enc(lo), enc(_G.PERIOD_MAX): enc(hi)}

        def patched():
            o = dict(real())
            for x, y in swap.items():
                assert o["perc"].count(x) == 1, "a band constant is not in the PERC object once"
                o["perc"] = o["perc"].replace(x, y)
            return o
        dsp.objects = patched
    try:
        img = R.Image(dk, dsp.section7(stock))
    finally:
        dsp.objects = real
    counts, undo = R._count_memory()
    out = {"band": a.band or "as built", "stereo_tracks": a.stereo, "cases": {}}
    strike = LG.HIT_AT + 1
    real_call = m4.unpack_call
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            fb = frames(sound, machines, a.stereo, strike)
            for x in [int(v) for v in a.lates.split(",")]:
                init = R.init_on(snap, mach, img, warm=True)
                init._cache = {}
                stereo_slot(init.state)
                seen, last = [], []

                def call(state, frame, i7=None):
                    if last:
                        seen.append(words(getattr(state, "state", state), a.stereo))
                    r = real_call(state, frame, i7=i7)
                    last[:] = [r]
                    return r
                m4.unpack_call = call
                try:
                    rows = LT.run(init, fb, a.blocks, counts, {LG.HIT_AT: x} if x else {}, a.tail)
                finally:
                    m4.unpack_call = real_call
                seen.append(words(last[0].state, a.stereo))
                for row, wd in zip(rows, seen):
                    row.update(wd)
                out["cases"][x] = rows
                print(f"== band {out['band']}: block {strike} starts {x} late; {a.stereo} stereo notes struck on it")
                prev = rows[strike - 2]["skips"]
                for r in rows[strike - 1:strike + 5]:
                    prom = "".join("P" if e & 1 else ("m" if e else ".") for e in r["expect"])
                    print(f"  b{r['b']:3d} late {r['late']:8d} LIMIT {r['limit']:7d} STREF {r['stref']} ANY {r['any']} voices {r['slot_voices']} "
                          f"promise {prom} TAILX {r['tailx']} entry {r['entry']} cost {r['cost']} on {r['on']} past tick {r['past']:+8d} left out {r['skips'] - prev:2d} lost {r['lost']}")
                    prev = r["skips"]
                sys.stdout.flush()
                del init, seen, last
                gc.collect()
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
