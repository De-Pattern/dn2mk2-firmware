"""Stability audit, pass 20: the guard's worst-block table (dnfw.perc.costs.HEAVIEST) against what the guard itself
measures for the same voice.

    pypy scripts/audit_guard_floor.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--machines TRX-CP,TRX-CY,GND-IM,...] [--blocks 6] [--table-from REV:src/dnfw/perc/costs.py]

The table is a floor: a struck voice is never expected under its machine's row x 1.25 (perc.guard.around,
struck_floor). Its rows come from audit_cost_blocks.py: est = instructions + 0.9 (4 L2 + 10 DDR) between PERC's entry
and PING's, net of a run whose track 0 is a PERC voice never struck. The guard measures a voice by EMUCLK around its
own call (COST_PERC[t], perc.guard). This prints, per machine at the table's setting (PERC: defaults with every track
effect on; Monomachine: every knob at its top), one voice on track 0 struck on block 1: COST_PERC[0] as the guard
left it after each block (read at the next block's PERC entry) on step_chords' memory-cost clock (EMUCLK moved by
instructions + 0.9 (4 L2 + 10 DDR), the table's own clock), the row, and the row x 1.25.
A measurement only, not a gate step.
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_cost_blocks as A                       # noqa: E402
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2, PM           # noqa: E402


def heaviest_from(spec: str | None) -> dict:
    if not spec:
        from dnfw.perc import costs
        return dict(costs.HEAVIEST)
    src = subprocess.run(["git", "show", spec], capture_output=True, text=True, check=True, cwd=HERE.parent).stdout
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "HEAVIEST" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit(f"no HEAVIEST in {spec}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--machines", default="TRX-CP,TRX-CY,TRX-MA,EFM-CY,GND-IM,PI-MA,DPRO-DENS,VO-6")
    p.add_argument("--blocks", type=int, default=6)
    p.add_argument("--table-from", action="append", default=[],
                   help="git REV:path of a costs.py whose HEAVIEST to compare (repeatable); default: this tree's")
    a = p.parse_args(argv)
    from dnfw.mnm import machines as MMx
    from dnfw.perc import guard as G
    from dnfw.perc import live as PL
    tables = {spec: heaviest_from(spec) for spec in (a.table_from or [None])}
    with tempfile.TemporaryDirectory() as tmp:
        init, sound, machines = A.setup(a.image, a.digikit, pathlib.Path(tmp))
    P, S = 666_667, 0.9
    sites = set(R._after_emuclk("perc")) | set(R._after_emuclk("smp"))
    counts, undo = R._count_memory()
    for name in a.machines.split(","):
        if name in PM.NAMES:
            k = PM.NAMES.index(name)
            fxv = [1.0] * len(PL.FX_OFF)
            fb = (lambda k=k: lambda b: R.base_frame(sound, machines, overrides=R.perc_words(k, None, fxv),
                                                    trigger=b == 1).to_bytes())()
        else:
            k = MMx.NAMES.index(name)

            def fb(b, k=k):
                f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
                for slot, w in R.mnm_words(k, [127] * 8).items():
                    f.param(0, slot, w)
                return f.to_bytes()
        seen = []
        b_now = {"b": 0}

        def cycles(r):
            return int(getattr(r, "steps_n", 0) + S * (4 * counts["L2"] + 10 * counts["DDR"]))

        def clock(r):                               # step_chords' memory-cost clock: the guard decides on it
            r.state.uregs[R.fx.UREG_CODES["R8"]] = R.fx.Const(((b_now["b"] + 1) * P + cycles(r)) & 0xFFFFFFFF)

        def at_dispatch(r):
            for x in ("L1", "L2", "DDR"):
                counts[x] = 0
            counts["on"] = True

        def at_perc(r, seen=seen):
            seen.append(m2.word(r.state, G.COST_PERC) or 0)
            base = (b_now["b"] + 1) * P
            m2.poke(r.state, G.MARK0, base & 0xFFFFFFFF)
            m2.poke(r.state, G.MARK, (base + cycles(r)) & 0xFFFFFFFF)

        def frame(b, fb=fb):
            b_now["b"] = b
            return fb(b)
        hooks = {dsp.PERC_SW: at_perc, R.m3.DISPATCH: at_dispatch}
        hooks.update({x: clock for x in sites})
        rr = R.run_blocks(init, frame, a.blocks + 1, extra_hooks=hooks)
        after = seen[1:]                                # COST_PERC[0] after block b, read at block b + 1's entry
        rows = "  ".join(f"{(spec or 'tree').split(':')[0][:10]} row {t.get(name, 0):6d} x1.25 {t.get(name, 0) * 5 // 4:6d}"
                         for spec, t in tables.items())
        print(f"{name:9s} ok={rr['ok']}  guard's COST_PERC[0] after blocks 0..{len(after) - 1}: {after}  max {max(after):6d}"
              f"  | {rows}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
