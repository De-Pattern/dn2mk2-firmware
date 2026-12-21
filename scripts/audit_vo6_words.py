"""Stability audit, pass 24 (Q-D-36, F62): VO-6's slot words in the runner's DSP memory against the host bench's.

    pypy scripts/audit_vo6_words.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--cons 60] [--blocks 8]

Track 0 on VO-6 (CONS as given), a note on block 1. After PERC (the sample machines' entry) on each block: slot 0's
parameter words W[1..8], the voice words A, F, and the envelope state (x35, y35, x36, y36, y37, lev, k) -- then the same
words from dnfw.mnm.bench (the host model as test_mnm runs it), struck on its block 0. A measurement only.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_cost_blocks as A                       # noqa: E402
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2               # noqa: E402

NAMES = ("x35", "y35", "x36", "y36", "y37", "lev", "k", "x31", "y31", "x39", "y39")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--cons", type=int, default=60)
    p.add_argument("--blocks", type=int, default=8)
    a = p.parse_args(argv)
    from dnfw.mnm import machines as MMx, vo6, core as MC, bench
    from dnfw.md import core as K
    from dnfw.perc.dsl import flt
    k = MMx.NAMES.index("VO-6")
    knobs = list(MMx.DEFAULTS["VO-6"])
    knobs[4] = a.cons
    base = R.PERC_L.md.state
    rows = []

    def grab(r):
        st = r.state
        wd = lambda i: m2.word(st, base + 4 * i) or 0     # noqa: E731
        rows.append({"W": [flt(wd(K.W0 + MC.P0 + j)) for j in range(8)],
                     "A": flt(wd(MC.VW["A"])), "F": wd(MC.VW["F"]),
                     **{n: wd(K.S0 + vo6.S[n]) for n in NAMES}})

    with tempfile.TemporaryDirectory() as tmp:
        init, sound, machines = A.setup(a.image, a.digikit, pathlib.Path(tmp))

    def fb(b):
        f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
        for slot, w in R.mnm_words(k, knobs).items():
            f.param(0, slot, w)
        f.param(0, 84, 0x7F00)
        return f.to_bytes()
    rr = R.run_blocks(init, fb, a.blocks, extra_hooks={dsp.SMP_SW: grab})
    print(f"runner ok={rr['ok']}")
    for b, row in enumerate(rows):
        print(f"dsp   block {b}: W={[round(x, 4) for x in row['W']]} A={row['A']:.6g} F={row['F']} "
              + " ".join(f"{n}={row[n]:#x}" for n in NAMES))
    bb = bench.Bench(vo6)
    A60, F60 = int("00000105984aa5", 16), 10581
    for b in range(a.blocks - 1):
        bb.block(A60, F60, knobs if b == 0 else None, trig=b == 0)
        bb.block(A60, F60)
        wd = lambda i: bb.mem.get(bb.L.md.state + 4 * i)  # noqa: E731
        print(f"bench block {b}: W={[round(flt(wd(K.W0 + MC.P0 + j)), 4) for j in range(8)]} "
              + " ".join(f"{n}={wd(K.S0 + vo6.S[n]):#x}" for n in NAMES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
