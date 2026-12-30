"""Stability audit, pass 41: what the Digibank build costs a block while it runs (power-on, about 8,200 blocks), our code's
cost per block with the build's cursor set mid-build against the same blocks with it done (audit_cost_blocks' clock).

    pypy scripts/audit_digif_cost.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--blocks 6]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2, PL          # noqa: E402
import audit_cost_blocks as ACB                     # noqa: E402


def per_block(init, fb, blocks, cursor=None):
    counts, undo = R._count_memory()
    rows, cur = [], {}
    L = PL.layout().md.mnm

    def at_perc(r):
        if cursor is not None:                      # every block: the build at this place (its writes go to the same words)
            for name, v in zip(("w", "l", "j", "c"), cursor):
                m2.poke(r.state, L.DG[name], v)
        cur["a"] = r.steps_n
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True

    def at_ping(r):
        counts["on"] = False
        ins = r.steps_n - cur.get("a", r.steps_n)
        rows.append({"instructions": ins, "L1": counts["L1"], "L2": counts["L2"], "DDR": counts["DDR"],
                     "est": round(ins + 0.9 * (4 * counts["L2"] + 10 * counts["DDR"])),
                     "unit": round(ins + 3.6 * counts["L2"] + 3.76 * counts["DDR"])})
    try:
        rr = R.run_blocks(init, fb, blocks, extra_hooks={dsp.PERC_SW: at_perc, dsp.PING_SW: at_ping})
    finally:
        undo()
    if not rr["ok"]:
        raise SystemExit(f"run failed: {rr.get('error')}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = ACB.setup(a.image, a.digikit, pathlib.Path(tmp))

        def fb(b):
            return R.base_frame(sound, machines, trigger=False).to_bytes()
        done = per_block(init, fb, a.blocks)
        out["done"] = done
        for cur in ((5, 0, 100, 1), (5, 1, 100, 1), (5, 2, 100, 1), (5, 5, 10, 1)):
            rows = per_block(init, fb, a.blocks, cur)
            net = [r["est"] - d["est"] for r, d in zip(rows, done)]
            ddr = [r["DDR"] - d["DDR"] for r, d in zip(rows, done)]
            ins = [r["instructions"] - d["instructions"] for r, d in zip(rows, done)]
            out[str(cur)] = rows
            print(f"cursor {cur}: the build's share a block: est {net}  instructions {ins}  DDR {ddr}", flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
