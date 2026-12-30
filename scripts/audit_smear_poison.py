"""Stability audit, pass 42: what SMEAR's voice does with a non-finite value, and with a state DDR kept from before a restart.

PERC's voices have an output guard since v0.33 and the sample voices since v1.05 (Q-D-28): a block with a non-finite sample is
zeroed and the voice ended, because one NaN in stock's delay or reverb silences everything until a restart. SMEAR's stage
(smear.asm, dnfw.smear.stage) copies its voice's OUT to the track's buffer as it is. Its voice's state lives in DDR (16 x 512 B
from 0x82700000) and is cleared only when its first word is not STATE_MAGIC ("DDR is not cleared at power-on: the first use
clears it"); mk2's layout passes no power-on clears.

Scenes (the runner's warm start, as the gate's `smear` part; SMEAR on track 0, the bench's slot 40 = SAMP 41):
  A1  PLAY (BLND 0) on a float32 slot with NaN words in its first frames: is the track's buffer finite? stock's amp's output?
  A2  dense grains on the same slot; the NaN words made clean at block CLEAN and a new note struck at block CLEAN + 4: does the
      voice come back? (its limiter's mean square, state word 44, and gain, 45)
  A3  control: ONESHOT, the sample machine, on the same slot: its guard zeroes the block
  C1  a restart that kept DDR: voice 0's state holds STATE_MAGIC and a NaN mean square (as A2 leaves it); a clean slot, a note:
      the output; C1z the same with the state's first word 0 (what a power-on clear would leave): the output
  C2  a restart that kept DDR, the old state sane: the state of a dense-grain note on a 6,000-frame sample, then a 1,500-frame
      sample and a note; against the same with the first word 0: the blocks that differ, and the old grains' read points past
      the new sample's end

    pypy scripts/audit_smear_poison.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--json out.json]

A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
import audit_cost_blocks as ACB                     # noqa: E402
from dnfw.waverider import dsp                      # noqa: E402

m2, m3, SM, FR, V, PP = R.m2, R.m3, R.SM, R.FR, R.V, R.PP
NAN = 0x7FC00000


def f2w(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def finite_w(w: int) -> bool:
    return ((w >> 23) & 0xFF) != 0xFF


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=40)
    ap.add_argument("--clean", type=int, default=20)
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--only", default="", help="A1b: PLAY on the NaN words, a new note at CLEAN + 4 (does stock's stage come back?)")
    a = ap.parse_args()
    from dnfw.smear import params as SPA, program as SPR   # noqa: PLC0415
    S, P0 = dsp.smear_layout(), dsp.SMP_POOL_DDR
    ONE = SM.TYPE_OF["ONESHOT"]
    at_st = P0 + SM.REC_OFFSET + 0x40000
    entry = P0 + 8 + 16 * 40
    MS_K = (S.V.G.MS - S.V.MAGIC) // 4
    GAIN_K = (S.V.G.GAIN - S.V.MAGIC) // 4
    G0 = (S.V.G.G - S.V.MAGIC) // 4
    out = {}
    R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = ACB.setup(a.image, a.digikit, pathlib.Path(tmp))
        bad = range(40, 72)                            # 32 words in the slot's first frames
        dense = dict(BLND=127, DENS=127, OVLP=127, SPRY=60, PRND=40, SAMP=41)

        def go(kn, trigs, n, kind=SPA.SMEAR_TYPE, frames=6000, bad=range(0), clean_at=None, state=None, label="", bad_w=NAN,
               poweron=False):
            rows = []
            pv = {"b": 0}

            def dispatch(r):
                st = r.state
                b = pv["b"]
                for k in range(8):
                    m2.poke(st, SM.TRK_ROUTE + 4 * k, (2 * k) | (2 * k + 1) << 16)
                if b == 0:
                    for i in range(frames):
                        x = 0.25 * math.sin(i / 9) + 0.12 * math.sin(i / 23 + 1)
                        m2.poke(st, at_st + 4 * i, bad_w if i in bad else f2w(x))
                    for k, w in enumerate((at_st, frames, 0x3F800000, SM.FMT_F32)):
                        m2.poke(st, entry + 4 * k, w)
                    m2.poke(st, P0 + 4, 127)
                    if state is not None:                    # as DDR kept it over a restart
                        for k, w in enumerate(state):
                            m2.poke(st, S.STATE + 4 * k, w)
                    if poweron:                              # the stage's power-on block runs again (INIT loads as zero)
                        m2.poke(st, S.INIT, 0)
                if clean_at is not None and b == clean_at:
                    for i in bad:
                        x = 0.25 * math.sin(i / 9) + 0.12 * math.sin(i / 23 + 1)
                        m2.poke(st, at_st + 4 * i, f2w(x))

            def after(r):
                get = lambda x: m2.word(r.state, x) or 0     # noqa: E731
                buf = get(PP.BUFFERS)
                words = [get(buf + 4 * k) for k in range(R.BLOCK)]
                stw = [get(S.STATE + 4 * k) for k in range(S.V.STATE_WORDS)]
                rows.append({"nonfinite": sum(not finite_w(w) for w in words),
                             "peak": max((abs(V.bits_f32(w)) for w in words if finite_w(w)), default=0.0),
                             "amp": None,
                             "ms": V.bits_f32(stw[MS_K]), "gain": V.bits_f32(stw[GAIN_K]), "magic": stw[0] == SPR.STATE_MAGIC,
                             "grains_on": sum(1 for g in range(8) if stw[G0 + 8 * g] != 0),
                             "grain_pi": [stw[G0 + 8 * g + 1] for g in range(8) if stw[G0 + 8 * g] != 0],
                             "out": words, "state": stw})
                pv["b"] += 1

            def frame_of(b):
                if kind == SPA.SMEAR_TYPE:
                    words = R.smear_words(kn)
                else:
                    words = R.smp_words({SM.SAMP_REC: kn.get("SAMP", 41)})
                f = R.base_frame(sound, machines, t0=kind, trigger=False, overrides=words)
                f.header(FR.MACHINE, 0, kind)
                f.header(FR.NOTE, 0, 0x3C00)
                for slot, w in words.items():
                    f.param(0, slot, w)
                if b in trigs:
                    f.trigger(0, masks=(34,))
                return f.to_bytes()
            rr = R.run_blocks(init, frame_of, n, extra_hooks={m3.DISPATCH: dispatch, dsp.PING_SW: after})
            amp = rr.get("amp_out", [])
            res = {"ok": rr["ok"], "blocks": len(rows), "halt": rr.get("halt"),
                   "nonfinite_blocks": [k for k, x in enumerate(rows) if x["nonfinite"]],
                   "amp_out_nonfinite_blocks": sorted({k // R.BLOCK for k, x in enumerate(amp) if not math.isfinite(x)}),
                   "peaks": [round(x["peak"], 4) for x in rows],
                   "amp_out_peaks": [max((abs(v) for v in amp[R.BLOCK * k:R.BLOCK * (k + 1)] if math.isfinite(v)), default=0.0)
                                     for k in range(len(amp) // R.BLOCK)],
                   "ms": [x["ms"] if math.isfinite(x["ms"]) else str(x["ms"]) for x in rows],
                   "gain": [x["gain"] if math.isfinite(x["gain"]) else str(x["gain"]) for x in rows],
                   "magic": [x["magic"] for x in rows], "grains_on": [x["grains_on"] for x in rows],
                   "grain_pi": [x["grain_pi"] for x in rows]}
            print(f"  {label}: ok {res['ok']} blocks {res['blocks']} non-finite blocks {res['nonfinite_blocks']} "
                  f"amp-out non-finite blocks {res['amp_out_nonfinite_blocks']}", flush=True)
            print(f"     peaks {res['peaks']}", flush=True)
            print(f"     stock's amp stage peaks {['%.3g' % x for x in res['amp_out_peaks']]}", flush=True)
            print(f"     ms {res['ms'][:12]} ... {res['ms'][-3:]}", flush=True)
            res["_rows"] = rows
            return res

        n, c = a.blocks, a.clean
        if a.only == "P":                              # trial AW / AX: the restart scenes with the stage's power-on block, and A1, A2
            v = go(dense, (1, c + 4), n, bad=bad, clean_at=c, label="A2 grains")
            out["A2 grains on NaN words, clean at %d, new note at %d" % (c, c + 4)] = v
            st_nan = [SPR.STATE_MAGIC] + [0] * (S.V.STATE_WORDS - 1)   # a kept state: the magic, the mean square NaN
            st_nan[MS_K] = NAN
            out["C1P restart with the power-on block, the kept state's mean square NaN"] = go(dense, (1,), 16, state=st_nan, poweron=True,
                                                                                            label="C1P kept NaN state, power-on block")
            out["C1 restart, no power-on block (the guard alone)"] = go(dense, (1,), 16, state=st_nan, label="C1 kept NaN state")
            out["A1 PLAY on NaN words"] = go(dict(BLND=0, SPD=80, SAMP=41), (1,), n, bad=bad, clean_at=c, label="A1 PLAY")
            out["A1r PLAY on 1e30 words"] = go(dict(BLND=0, SPD=80, SAMP=41), (1,), 12, bad=bad, bad_w=f2w(1e30), label="A1r PLAY 1e30")
            for v in out.values():
                v.pop("_rows", None)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1, default=str))
            return 0
        if a.only == "A1r":                            # a finite runaway: 1e30 (v1.05's test), as int16 data read as float32 gives
            out["A1r PLAY on 1e30 words"] = go(dict(BLND=0, SPD=80, SAMP=41), (1,), 12, bad=bad, bad_w=f2w(1e30), label="A1r PLAY 1e30")
            out["A1r control: ONESHOT on 1e30 words"] = go(dict(SAMP=41), (1,), 12, kind=ONE, bad=bad, bad_w=f2w(1e30),
                                                           label="A1r ONESHOT 1e30")
            for v in out.values():
                v.pop("_rows", None)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1, default=str))
            return 0
        if a.only == "A1b":
            out["A1b PLAY on NaN words, a new note at %d" % (c + 4)] = go(dict(BLND=0, SPD=80, SAMP=41), (1, c + 4), n, bad=bad,
                                                                         clean_at=c, label="A1b PLAY, new note")
            out["A1b control: ONESHOT, a new note at %d" % (c + 4)] = go(dict(SAMP=41), (1, c + 4), n, kind=ONE, bad=bad,
                                                                        clean_at=c, label="A1b ONESHOT")
            for v in out.values():
                v.pop("_rows", None)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1, default=str))
            return 0
        out["A1 PLAY on NaN words"] = go(dict(BLND=0, SPD=80, SAMP=41), (1,), n, bad=bad, clean_at=c, label="A1 PLAY")
        out["A2 grains on NaN words, clean at %d, new note at %d" % (c, c + 4)] = go(
            dense, (1, c + 4), n, bad=bad, clean_at=c, label="A2 grains")
        out["A3 control: ONESHOT on NaN words"] = go(dict(SAMP=41), (1,), n, kind=ONE, bad=bad, clean_at=c, label="A3 ONESHOT")
        # C1: the state A2 left (its last block), kept over a restart
        st_nan = out[[k for k in out if k.startswith("A2")][0]]["_rows"][-1]["state"]
        out["C1 restart, the kept state's mean square NaN"] = go(dense, (1,), 16, state=st_nan, label="C1 kept NaN state")
        out["C1z the same, its first word 0 (a power-on clear)"] = go(dense, (1,), 16, state=[0] + st_nan[1:], label="C1z cleared")
        # C2: a sane old state: a dense-grain note on 6,000 frames, 12 blocks in; then 1,500 frames
        old = go(dense, (1,), 12, label="C2 the old session")["_rows"][-1]["state"]
        kept = go(dense, (1,), 12, frames=1500, state=old, label="C2 kept")
        fresh = go(dense, (1,), 12, frames=1500, state=[0] + old[1:], label="C2 cleared")
        differ = [k for k in range(12) if kept["_rows"][k]["out"] != fresh["_rows"][k]["out"]]
        past = [p for p in old[G0 + 1:G0 + 64:8] if p >= 1500]
        out["C2 restart, the old state sane"] = {"differ_blocks": differ, "old_grains_on": sum(1 for g in range(8) if old[G0 + 8 * g]),
                                                  "old_grain_pi": [old[G0 + 8 * g + 1] for g in range(8) if old[G0 + 8 * g]],
                                                  "old_read_points_past_the_new_end": past,
                                                  "kept_peaks": kept["peaks"], "cleared_peaks": fresh["peaks"]}
        print(f"  C2: blocks that differ {differ}; old grains' read points past 1,500: {past}", flush=True)
    for v in out.values():
        v.pop("_rows", None)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
