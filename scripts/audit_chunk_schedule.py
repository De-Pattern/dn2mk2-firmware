"""Stability audit (docs/qa/STABILITY-AUDIT.md, F27): which blocks of a PERC or Monomachine voice render no chunk of
its engine, so cost a fraction of the rest. Host model only (instructions a block, defaults, one voice): a note at
block 1 and again at block 40, 80 blocks.

    python scripts/audit_chunk_schedule.py

For each machine: the median block after the first note, the first four blocks, the cheap blocks (under half the
median), and whether two cheap blocks ever follow each other. A guard that learns a voice's cost needs to know that.
"""
from __future__ import annotations

import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from dnfw.md import core as MDK                         # noqa: E402
from dnfw.mnm import dpro, machines as MM               # noqa: E402
from dnfw.perc import live as PL, machines as PM, program as PP   # noqa: E402

BLOCKS, NOTES = 80, (1, 40)


def costs(setup) -> list[int]:
    h = PL.Harness(0)
    setup(h)
    out = []
    for b in range(BLOCKS):
        s = h.steps
        h.block(60.0, b in NOTES)
        out.append(h.steps - s)
    return out


def row(name: str, c: list[int]) -> str:
    med = statistics.median(c[3:])
    low = [b for b in range(1, BLOCKS) if c[b] < med / 2]
    pairs = [b for b in low if b + 1 in low]
    return (f"{name:11s} median {med:7.0f}  most {max(c[1:]):6d}  first four {c[0]:6d} {c[1]:6d} {c[2]:6d} {c[3]:6d}  cheap at "
            + (" ".join(map(str, low)) or "none") + (f"  TWO IN A ROW at {pairs}" if pairs else ""))


def main() -> None:
    names = list(PM.NAMES)
    for k, n in enumerate(names):
        try:
            print(row(n, costs(lambda h: h.set_controls(k, PL.defaults(n)))), flush=True)
        except Exception as e:                           # noqa: BLE001  a machine the model cannot run is named, not hidden
            print(f"{n:11s} not run: {type(e).__name__} {e}", flush=True)
    for typ, k in PP.MNM_TYPES.items():
        n = MM.NAMES[k]

        def setup(h):
            h.words.update(dpro.bench_words(h.L.md.mnm))
            h.words[h.L.md.C["fill"]] = MDK.Z_N
            h.set_mnm(typ, list(MM.DEFAULTS[n]))
        try:
            print(row(n, costs(setup)), flush=True)
        except Exception as e:                           # noqa: BLE001
            print(f"{n:11s} not run: {type(e).__name__} {e}", flush=True)


if __name__ == "__main__":
    main()
