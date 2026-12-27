"""Stability audit pass 36 (F84, F85): `sharc_memmap.py` run on F85's scene (`audit_link_offset.scene` in the runner's step
`tdm`: a fast-link packet whose offset has bit 31 set). Does the memory map's write-over-code rule see where it lands?

    pypy scripts/audit_memmap_link.py OFFSET --out out/x.json --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu

OFFSET 9f0b8140 lands on ping.asm (ours); 9f0e1389 on sw 0x1c2712, stock's per-block routine (0x384e24). Run it with the
tree's own `sharc_memmap.py` (29372929: our objects) and with `docs/qa/data/pass36-f84-memmap.patch` (every executed
instruction). A measurement, not a gate step.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_link_offset as LO                           # noqa: E402
import sharc_memmap as MM                                 # noqa: E402

if __name__ == "__main__":
    LO.BAD_OFF = int(sys.argv[1], 16)
    LO.R.step_tdm = LO.scene
    rc = MM.main(sys.argv[2:] + ["--steps", "tdm"])
    print(f"LINK OFFSET {LO.BAD_OFF:#x}: {LO.OUT}; the memory map's writes over code: {MM.CODE_WRITES}; rc {rc}")
    sys.exit(0)
