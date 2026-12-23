"""Stability audit pass 27: what each stock machine's track carries in the SHARC runner's `stock` step.

`step_stock` strikes WaveTone, FM TONE, FM DRUM and SWARMER on tracks 1-4 (each with its own machine page; track 0
MIDI) and checks that the build's image and stock's give bit-identical buffers, and that at least one of tracks 1-4 is
non-zero. Bit-identical silence or NaN on one of them passes both. This runs the step's own frames (frames(4)) on the
stock image and reports, per track 0-4, the peak after the machines and at the end of the chain, and the NaN count.

    cd <worktree> && ../pypy-venv/bin/python PATH/audit_stock_step_tracks.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu [--blocks 8] [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path.cwd() / "scripts"))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import fx, m1, m4                        # noqa: E402

NAMES = {1: "WaveTone", 2: "FM TONE", 3: "FM DRUM", 4: "SWARMER"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=8)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    others = {1: 1, 2: 0, 3: 2, 4: 3}                           # step_stock's own

    def fr(b):
        return R.base_frame(sound, machines, t0=4, others=others, trigger=(b == 1), trigger_others=True).to_bytes()

    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        run = R.run_blocks(R.init_on(snap, mach, R.Image(dk, stock)), fr, a.blocks)
    if not run["ok"]:
        raise SystemExit(f"run failed: {run.get('halt')}")

    def pk(v):
        f = [abs(x) for x in v if not math.isnan(x)]
        return round(max(f), 4) if f else 0.0
    res = {}
    for t in range(5):
        res[t] = {"machine": NAMES.get(t, "MIDI"),
                  "after_machines": [pk(run["machine"][b][t]) for b in range(a.blocks)],
                  "end_of_chain": [pk(run["buffers"][b][t]) for b in range(a.blocks)],
                  "nan_after_machines": sum(1 for b in range(a.blocks) for x in run["machine"][b][t] if math.isnan(x)),
                  "nan_end_of_chain": sum(1 for b in range(a.blocks) for x in run["buffers"][b][t] if math.isnan(x)),
                  "nonzero_bits_end": any(any(blk[t]) for blk in run["buffer_bits"])}
        print(t, json.dumps(res[t]))
    print("step_stock's `active` (tracks 1-15 with non-zero bits at the end):",
          [t for t in range(1, 16) if any(any(blk[t]) for blk in run["buffer_bits"])])
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
