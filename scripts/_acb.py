"""Stability audit (docs/qa/STABILITY-AUDIT.md, F2): what one voice costs in EACH block, not the
8-block mean that step_cost / step_costsweep report.

A measurement only: it reads the build's DSP program in the SHARC runner exactly as step_cost does
(our code's instructions and memory accesses between PERC's entry and the stock return), and
prints one row per block for each machine named. Nothing here is a gate step.

    pypy scripts/audit_cost_blocks.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--machines TRX-CY,VO-6,...] [--settings defaults,top,zero,fx] [--blocks 14] [--json out.json]

est = instructions + 0.9 x (4 x L2 + 10 x DDR): the gate's memory clock (step_stress).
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
from sharc_waverider_m5 import dsp, fx, m1, m4, PM  # noqa: E402


def setup(image: pathlib.Path, digikit: pathlib.Path, work: pathlib.Path):
    """The runner's own start (sharc_waverider_m5.main): the build's section 7 on the snapshot,
    the Machinedrum's tables already whole (warm)."""
    dk = m1.Digikit(digikit)
    fx.bind(str(digikit / "tools"))
    m4.IMAGE = image
    stock = m1.dn2_section7(image)
    sound, machines = m4.init_sound(image)
    m5 = R.Image(dk, dsp.section7(stock))
    snap, m2mach = R.snapshot_path(dk, stock, work)
    init = R.init_on(snap, m2mach, R.Image(dk, m5.stream), warm=True)
    return init, sound, machines


def per_block(init, fb, blocks: int) -> list[dict]:
    """Our code's cost in each block: PERC's entry (dsp.PERC_SW) to the stock return (dsp.PING_SW)."""
    counts, undo = R._count_memory()
    rows, cur = [], {}

    def at_perc(r):
        cur["a"] = r.steps_n
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True

    def at_ping(r):
        counts["on"] = False
        ins = r.steps_n - cur.get("a", r.steps_n)
        rows.append({"instructions": ins, "L1": counts["L1"], "L2": counts["L2"], "DDR": counts["DDR"],
                     "est": round(ins + 0.9 * (4 * counts["L2"] + 10 * counts["DDR"])),
                     "unit": round(ins + 3.6 * counts["L2"] + 3.76 * counts["DDR"])})   # pass 18: F47's fitted clock
    try:
        rr = R.run_blocks(init, fb, blocks, extra_hooks={dsp.PERC_SW: at_perc, dsp.PING_SW: at_ping})
    finally:
        undo()
    if not rr["ok"]:
        raise SystemExit(f"run failed: {rr.get('error')}")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--machines", default="TRX-CY,TRX-BD,EFM-SD,PI-SD")
    ap.add_argument("--settings", default="defaults", help="defaults,top,zero,fx (fx: defaults with PERC's track effects on)")
    ap.add_argument("--blocks", type=int, default=14)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = setup(a.image, a.digikit, pathlib.Path(tmp))
        base = per_block(init, lambda b: R.base_frame(sound, machines, trigger=False).to_bytes(), a.blocks)
        out["(nothing)"] = base
        from dnfw.mnm import machines as MMx
        from dnfw.perc import live as PL
        for name in a.machines.split(","):
            for setting in a.settings.split(","):
                if name in PM.NAMES:
                    k = PM.NAMES.index(name)
                    pp = {"defaults": None, "top": [1.0] * 8, "zero": [0.0] * 8, "fx": None}[setting]
                    fxv = [1.0] * len(PL.FX_OFF) if setting == "fx" else None
                    fb = (lambda k=k, pp=pp, fxv=fxv: lambda b: R.base_frame(
                        sound, machines, overrides=R.perc_words(k, pp, fxv), trigger=b == 1).to_bytes())()
                else:
                    k = MMx.NAMES.index(name)
                    kn = {"defaults": None, "top": [127] * 8, "zero": [0] * 8, "fx": None}[setting]

                    def fb(b, k=k, kn=kn):
                        f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
                        for slot, w in R.mnm_words(k, kn).items():
                            f.param(0, slot, w)
                        return f.to_bytes()
                    if setting == "fx":
                        continue                       # the track effects are PERC's
                rows = per_block(init, fb, a.blocks)
                out[f"{name} / {setting}"] = rows
                net = [r["est"] - b["est"] for r, b in zip(rows, base)]
                mean8 = sum(net[:8]) // 8
                unet = [r["unit"] - b["unit"] for r, b in zip(rows, base)]
                w = max(range(len(net)), key=lambda i: net[i])
                print(f"{name:9s} {setting:8s} mean8 {mean8:6d}  worst block {max(net):6d} ({max(net) / max(mean8, 1):.2f} x)  "
                      f"fitted clock: worst {max(unet):6d}  (that block: {rows[w]['instructions'] - base[w]['instructions']} instr, "
                      f"{rows[w]['L2'] - base[w]['L2']} L2, {rows[w]['DDR'] - base[w]['DDR']} DDR)  {unet}")
                sys.stdout.flush()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
