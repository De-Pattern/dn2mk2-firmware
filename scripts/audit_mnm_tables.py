"""Stability audit, pass 24 (Q-D-36, F62): are the Monomachine tables in DSP memory the ones the host model reads?

    pypy scripts/audit_mnm_tables.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--blocks 3]

The DSP decodes the Monomachine's tables (dnfw.mnm.rom.table_words, as floats x 2^-23) from the zpack stream at power-on
(dnfw.md.core.table_fill). dnfw.mnm.bench puts rom.table_words() straight into its memory. Here: the words at
PERC_L.md.mnm.tables in the runner's DSP memory at PERC's entry after BLOCKS blocks, against the bench's, table by
table (VO-6's by name, dnfw.mnm.core.VO_TABLES). A measurement only.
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


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--blocks", type=int, default=3)
    a = p.parse_args(argv)
    from dnfw.mnm import core as MC, rom, bench
    from dnfw.perc.dsl import bits
    from dnfw.mnm import machines as MMx
    L = R.PERC_L.md.mnm
    want = [bits(v * MC.Q23) for v in rom.table_words()]
    with tempfile.TemporaryDirectory() as tmp:
        init, sound, machines = A.setup(a.image, a.digikit, pathlib.Path(tmp))
    got = {}

    def grab(r):
        got["w"] = [m2.word(r.state, L.tables + 4 * k) or 0 for k in range(len(want))]
        got["fill"] = m2.word(r.state, R.PERC_L.md.C["fill"])

    k = MMx.NAMES.index("VO-6")
    rr = R.run_blocks(init, lambda b: R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1).to_bytes(),
                      a.blocks, extra_hooks={dsp.SMP_SW: grab})
    w = got["w"]
    print(f"ok={rr['ok']} fill={got['fill']} words={len(want)}; differing: {sum(1 for x, y in zip(w, want) if x != y)}")
    # the bench's own layout gives each VO-6 table's offset from L.tables
    bl = bench.layout()
    for name, n in MC.VO_TABLES:
        off = (bl.VO[name] - bl.tables) // 4
        d = [i for i in range(n) if w[off + i] != want[off + i]]
        print(f"  VO-6 {name:6s} at +{off:#7x}, {n:5d} words: {len(d)} differ"
              + (f"; first {d[:6]}: dsp {[hex(w[off + i]) for i in d[:3]]} want {[hex(want[off + i]) for i in d[:3]]}" if d else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
