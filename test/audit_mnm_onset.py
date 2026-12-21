"""Audit (pass 24, Q-D-36): how long a Monomachine machine stays silent after its strike, in the host
model (dnfw.mnm.bench), against the rest rule (dnfw.perc.program: a Monomachine voice whose block peak
stays under MNM_QUIET_LEVEL for MNM_QUIET_BLOCKS blocks in a row rests: silent, not rendered, until
its next note; the strike block resets the count).

One DN2 block is two Monomachine halves (16 frames each). For each knob setting: strike at block 0,
render BLOCKS blocks, and report the longest run of quiet blocks before the first loud one (QUIET),
and whether that run reaches MNM_QUIET_BLOCKS (the note would rest before it sounds).

Run from a tree that sits inside the bench directory (ROOT.parent/md163, mnm132):
    python3 test/audit_mnm_onset.py [--machine VO6] [--blocks 160] [--grid full|quick]
"""

from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dnfw.mnm import bench, vo6  # noqa: E402
from dnfw.perc import program as P  # noqa: E402

A60, F60 = int("00000105984aa5", 16), 10581


def onset(M, knobs, blocks: int, retrig_at: int | None = None, knobs2=None):
    b = bench.Bench(M)
    peaks = []
    for k in range(blocks):
        trig = k == 0 or (retrig_at is not None and k == retrig_at)
        kn = knobs if k == 0 else (knobs2 if (retrig_at is not None and k == retrig_at and knobs2) else None)
        h1 = b.block(A60, F60, kn, trig=trig)
        h2 = b.block(A60, F60)
        peaks.append(max(abs(x) for x in h1 + h2))
    return peaks


def quiet_run(peaks, start: int = 1):
    """the longest run of quiet blocks from START before the first loud block; and that first loud block"""
    run = best = 0
    for k in range(start, len(peaks)):
        if peaks[k] < P.MNM_QUIET_LEVEL:
            run += 1
            best = max(best, run)
            if run >= P.MNM_QUIET_BLOCKS:
                return best, None
        else:
            return best, k
    return best, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", type=int, default=100)
    ap.add_argument("--grid", default="quick")
    ap.add_argument("--json")
    a = ap.parse_args()
    M = vo6
    d = list(M.DEFAULTS)
    if a.grid == "quick":
        axes = {4: range(0, 128, 6), 5: (0, 64, 127)}           # CONS, CLEN
    else:
        axes = {4: range(0, 128, 6), 5: (0, 32, 64, 96, 127), 2: (0, 63, 64, 127), 3: (0, 127), 6: (0, 127)}
    rows = []
    keys = list(axes)
    for vals in itertools.product(*(axes[k] for k in keys)):
        kn = list(d)
        for k, v in zip(keys, vals):
            kn[k] = v
        pk = onset(M, kn, a.blocks)
        q, first = quiet_run(pk)
        rows.append({"knobs": kn, "quiet": q, "first_loud": first, "rests": first is None,
                     "peak": max(pk)})
        print(f"{kn} quiet={q:3d} first_loud={first} peak={max(pk):.3g}" + ("  RESTS" if first is None else ""),
              flush=True)
    bad = [r for r in rows if r["rests"]]
    print(f"{len(bad)} of {len(rows)} settings rest before they sound (quiet >= {P.MNM_QUIET_BLOCKS} blocks)")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
