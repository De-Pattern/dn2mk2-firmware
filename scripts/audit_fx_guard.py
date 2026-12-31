"""Stability audit, pass 44: the guard at the send effects' inputs (`rel/v123` `b7e0f4fb`, F97's second guard), attacked.

The build session's guard (scripts/gen_fxrest_asm.py, at `wr_fx_iloud`) makes 0 every input word whose exponent is all ones, once
the input scan has found the input loud. The sibling's auditor (its report 98, F174) measured the same code on its own image: it
holds for NaN and infinities, alone or in a burst, and a FINITE word of 3e38 in the inputs for one block still breaks the chorus
for good (its trial CE: compare against 2^20 instead of the all-ones exponent). This script runs those rows on THIS firmware's
tree, with the runner's `fxrest` machinery (step_fxrest's own `play`, copied: its frame, its SET, its hooks), BUILD (the tree's
image) against PLAIN (the same image with stock's three calls back):

  zero     nothing in, all three at rest from block 1 (the silent run the alone rows are compared with; put it first)
  alone-K  one quiet NaN at word 63 of effect K's input, every other word 0, all three at rest (block 1 on): broken blocks per effect
  big-X    every word of all three inputs X for one block (the burst's second): X = 1e30, 1e36, 1e37, 1e38, 3e38
  hold-X   every word of all three inputs X from HIT to the run's end (a voice that stays large)
  burst    step_fxrest's own row (the noise burst, its six bad words), for the control's sake
  loud-X   the noise burst x X (a loud but sane input): bit for bit against PLAIN (the guard must change nothing heard)

Each row: per effect, the count of output blocks with a word that is no number, the first such block, the last block's peak
(finite), and the delay's two lines' non-finite words at the end (--scan). An effect's output is read where stock's caller goes on.

    pypy scripts/audit_fx_guard.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--rows alone-0,big-3e38]
           [--plain] [--settle 40] [--after 40] [--scan] [--json out]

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
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from dnfw.waverider import dsp                      # noqa: E402
from dnfw.waverider import fxrest as FX             # noqa: E402

m1, m2, m4, fx, V = R.m1, R.m2, R.m4, R.fx, R.V
LINE, LINE_N, DIST, READ_AT, TIME = (0x80059230, 0x80259230), 524_288, 0x80459230, 0x80459238, 0x8045936C
SET = {25: 0, 26: 0x2000, 27: 0, 28: 0x4000, 29: 0, 30: 0, 31: 0x7F00,                  # chorus, depth 0 (step_fxrest's SET)
       32: 0x0100, 33: 0, 34: 0x4000, 35: 0x4000, 36: 0, 37: 0x7F00, 38: 0, 39: 0x7F00,  # delay, a short time
       41: 0, 42: 0x6000, 43: 0x4000, 44: 0x4000, 45: 0, 46: 0x7F00, 47: 0x7F00}         # reverb
E3 = FX.EFFECTS
HIT, FAR = 8, 100_000
BAD6 = {0: 0x7FC00000, 5: 0x7F800000, 31: 0xFF800000, 32: 0xFFC00001, 47: 0x7F800001, 63: 0x7FFFFFFF}


def f2w(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def bad_w(w: int) -> bool:
    return (w & 0x7F800000) == 0x7F800000


def line_scan(st) -> int:
    n = 0
    for base in LINE:
        for i in range(LINE_N):
            n += bad_w(m2.word(st, base + 4 * i) or 0)
    return n


def main() -> int:
    import numpy as np                              # noqa: PLC0415
    from dnfw.image import bootstream               # noqa: PLC0415
    from dnfw.sampler.program import TEMPO_OFFSET   # noqa: PLC0415
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--rows", default="burst,zero,alone-0,alone-1,alone-2,big-1e30,big-1e37,big-3e38,hold-1e36,loud-100")
    ap.add_argument("--plain", action="store_true", help="also run each row on PLAIN (stock's three calls back)")
    ap.add_argument("--settle", type=int, default=40)
    ap.add_argument("--after", type=int, default=40)
    ap.add_argument("--scan", action="store_true", help="the delay's lines at each row's end (2 x 524,288 words)")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    noise = [f2w(float(x) * 0.01) for x in np.random.RandomState(7).randn(192)]
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {"settle": a.settle, "after": a.after, "rows": {}}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        dk = m1.Digikit(a.digikit)
        fx.bind(str(a.digikit / "tools"))
        m4.IMAGE = a.image
        stock = m1.dn2_section7(a.image)
        sound, machines = m4.init_sound(a.image)
        build = bytes(dsp.section7(stock))
        plain = bytearray(build)
        for site, stock_j, _ours in dsp.fxrest_jumps():
            bootstream.write_span(plain, dsp.sw_to_load(site), stock_j)
        snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        imgs = {"BUILD": R.Image(dk, build), "PLAIN": R.Image(dk, bytes(plain))}

        def play(state, n, poke=None, rest_at=None):
            """step_fxrest's play: POKE(b, k, j) -> the word for effect K's input word J in block B, or None for 0"""
            rows, i7 = [], m2.word_reg(state, "I7")
            for b in range(n):
                f = bytearray(R.base_frame(sound, machines, t0=0).to_bytes())
                for i, v in SET.items():
                    struct.pack_into("<H", f, R.PLATE_FRAME_PRE + 2 * (i - 41), v)
                struct.pack_into("<H", f, TEMPO_OFFSET, 120 * 120)
                row = {"ran": set(), "out": {}}

                def at_first(r, b=b):
                    for k, e in enumerate(E3):
                        for j in range(64):
                            w = poke(b, k, j) if poke else None
                            m2.poke(r.state, e.inp + 4 * j, w or 0)
                        if b == 0:
                            m2.poke(r.state, FX.rec(k) + 4 * FX.R_NEED, FAR)
                        if b == rest_at:
                            m2.poke(r.state, FX.rec(k) + 4 * FX.R_AGE, FAR)
                hooks = {E3[0].site: at_first}
                for k, e in enumerate(E3):
                    hooks[e.stock] = lambda r, k=k, row=row: row["ran"].add(k)
                    for q in range(7, 12):
                        hooks[e.site + q] = lambda r, k=k, e=e, row=row: row["out"].setdefault(
                            k, [m2.word(r.state, e.out + 4 * j) or 0 for j in range(64)])
                r = m4.unpack_call(state, bytes(f), i7=i7)
                res = fx.run(r, 8_000_000, R.fixups(hooks))
                if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
                    raise RuntimeError(f"block {b}: {res[0]} {getattr(res[1], 'pc_sw', None)}")
                state = r
                rows.append(row)
            return rows, state

        def summary(rows, st):
            s = {}
            for k, e in enumerate(E3):
                br = [b for b, x in enumerate(rows) if any(bad_w(w) for w in x["out"].get(k, []))]
                last = [V.bits_f32(w) for w in rows[-1]["out"].get(k, [])]
                s[e.name] = {"broken": len(br), "first": br[0] if br else None, "last_broken": br[-1] if br else None,
                             "ran": sum(k in x["ran"] for x in rows),
                             "last_peak": max((abs(x) for x in last if math.isfinite(x)), default=0.0)}
            if a.scan:
                s["delay_lines_nonfinite"] = line_scan(st.state)
            return s

        n = HIT + a.after
        settled = {}
        for name, img in imgs.items():
            if name == "PLAIN" and not a.plain:
                continue
            t = time.time()
            _, settled[name] = play(R.init_on(snap, m2mach, img, warm=True), a.settle)
            print(f"settled {name} ({a.settle} blocks, {time.time() - t:.0f} s)", flush=True)

        def row_def(spec):
            kind, _, arg = spec.partition("-")
            if kind == "burst":
                return (lambda b, k, j: BAD6[j] if b == HIT + 1 and j in BAD6 else noise[64 * (b - HIT) + j]
                        if HIT <= b < HIT + 3 else None), None
            if kind == "zero":
                return (lambda b, k, j: None), 1
            if kind == "alone":
                kk = int(arg)
                return (lambda b, k, j: 0x7FC00000 if (b == HIT and k == kk and j == 63) else None), 1
            if kind == "big":
                w = f2w(float(arg))
                return (lambda b, k, j: w if b == HIT + 1 else None), None
            if kind == "hold":
                w = f2w(float(arg))
                return (lambda b, k, j: w if b >= HIT else None), None
            if kind == "loud":
                g = float(arg)
                return (lambda b, k, j: f2w(V.bits_f32(noise[64 * (b - HIT) + j]) * g) if HIT <= b < HIT + 3 else None), None
            raise SystemExit(f"unknown row {spec}")

        build_outs = {}
        for spec in filter(None, a.rows.split(",")):
            poke, rest_at = row_def(spec)
            res = {}
            outs = {}
            for name in settled:
                t = time.time()
                rows, st = play(settled[name], n, poke=poke, rest_at=rest_at)
                res[name] = summary(rows, st)
                outs[name] = [x["out"] for x in rows]
                res[name]["seconds"] = round(time.time() - t)
            if len(outs) == 2:
                res["BUILD==PLAIN bit for bit"] = outs["BUILD"] == outs["PLAIN"]
            build_outs[spec] = outs.get("BUILD")
            if spec.startswith("alone") and "zero" in build_outs:
                res["BUILD==zero bit for bit"] = build_outs[spec] == build_outs["zero"]
            out["rows"][spec] = res
            print(spec, json.dumps(res), flush=True)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
