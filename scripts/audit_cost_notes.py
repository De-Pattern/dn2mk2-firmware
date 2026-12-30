"""Stability audit, pass 41: each Monomachine machine's worst block over EVERY note, against the guard's table.

`perc/costs.py`'s HEAVIEST is what the guard expects of a voice from its first note (x 1.25). Since v1.17 the Monomachine
machines were measured "swept over notes 24..120 with three knob sets"; DDRW's figure missed its crossfade (one semitone an
octave) until 2026-12-29 (15be8849). This sweeps every note 0..127 (or --notes) for each knob set and reports the worst
block of each (the gate's clock, audit_cost_blocks' `est`, the nothing-playing blocks subtracted) against HEAVIEST.

    pypy scripts/audit_cost_notes.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --machines DPRO-DDRW,DPRO-DENS --sets top,defaults [--notes 0-127] [--blocks 4] [--json out.json]

A knob set is `top`, `defaults`, `zero`, or eight values joined by '.', e.g. 64.64.64.0.0.0.0.64.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
import audit_cost_blocks as ACB                     # noqa: E402
from dnfw.perc import costs as CO                   # noqa: E402


def knobs(setting: str, name: str):
    if setting == "top":
        return [127] * 8
    if setting == "zero":
        return [0] * 8
    if setting == "defaults":
        return None
    return [int(x) for x in setting.split(".")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--machines", default="DPRO-DDRW,DPRO-DENS")
    ap.add_argument("--sets", default="top,defaults")
    ap.add_argument("--notes", default="0-127")
    ap.add_argument("--frac", type=int, default=0, help="the note's fraction byte (8.8 frame note)")
    ap.add_argument("--blocks", type=int, default=4)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.notes.split("-"))
    from dnfw.mnm import machines as MMx
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {"blocks": a.blocks, "frac": a.frac, "heaviest": {}, "runs": {}}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = ACB.setup(a.image, a.digikit, pathlib.Path(tmp))
        base = ACB.per_block(init, lambda b: R.base_frame(sound, machines, trigger=False).to_bytes(), a.blocks)
        for name in a.machines.split(","):
            k = MMx.NAMES.index(name)
            h = CO.HEAVIEST[name]
            out["heaviest"][name] = h
            for setting in a.sets.split(","):
                kn = knobs(setting, name)
                rows_out, worst = {}, (0, None, None)
                t0 = time.time()
                for note in range(lo, hi + 1):
                    def fb(b, k=k, kn=kn, note=note):
                        f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1, note=(note << 8) | a.frac)
                        for slot, w in R.mnm_words(k, kn).items():
                            f.param(0, slot, w)
                        return f.to_bytes()
                    rows = ACB.per_block(init, fb, a.blocks)
                    net = [r["est"] - b["est"] for r, b in zip(rows, base)]
                    unet = [r["unit"] - b["unit"] for r, b in zip(rows, base)]
                    rows_out[note] = {"est": net, "unit": unet,
                                      "ddr": [r["DDR"] - b["DDR"] for r, b in zip(rows, base)]}
                    if max(net) > worst[0]:
                        worst = (max(net), note, net.index(max(net)))
                over = {n: max(v["est"]) for n, v in rows_out.items() if max(v["est"]) > h}
                key = f"{name} / {setting}"
                out["runs"][key] = {"worst": worst[0], "worst_note": worst[1], "worst_block": worst[2],
                                    "heaviest": h, "notes_over_heaviest": over, "per_note": rows_out}
                print(f"{name:9s} {setting:24s} worst {worst[0]:6d} at note {worst[1]} (block {worst[2]}); HEAVIEST {h}; "
                      f"notes over it: {len(over)} {dict(list(sorted(over.items(), key=lambda x: -x[1]))[:8])}  "
                      f"({time.time() - t0:.0f} s)", flush=True)
                if a.json:
                    a.json.write_text(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
