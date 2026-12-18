"""Stability audit (pass 16, F49): dump the data registers (R and S, as floats) and I/M 4..5 before chosen PCs, the first
few times each runs from block 1. pypy scripts/dbg_dump.py PCS [VARSPEC]"""
import os, pathlib, struct, sys
pcs = {int(x, 16) for x in sys.argv[1].split(",")}
arg = sys.argv[2] if len(sys.argv) > 2 else ""
sys.argv = [sys.argv[0]] + (["var", arg] if arg else ["log"])
os.environ["DBG4B_TYPES"] = "0"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_waverider_m4 as m4
from sharc_core.encoding import UREG_CODES
CNT = {"blk": -1}
SEEN = {}
def f32(v):
    if not isinstance(v, int):
        return "?"
    x = struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
    return f"{x:.4g}"
real_run = fx.run
def run(runner, max_steps, fix, stop_at=()):
    CNT["blk"] += 1
    real_pre = fix.pre
    def pre(r, insn):
        pc = r.state.pc_sw
        if CNT["blk"] >= 1 and pc in pcs and SEEN.get(pc, 0) < int(os.environ.get("DUMP_N", "3")):
            SEEN[pc] = SEEN.get(pc, 0) + 1
            u = r.state.uregs
            g = lambda n: getattr(u.get(UREG_CODES[n]), "value", None)
            rs = " ".join(f"R{k}={f32(g(f'R{k}'))}" for k in range(16))
            ss = " ".join(f"S{k}={f32(g(f'S{k}'))}" for k in range(16))
            print(f"-- blk {CNT['blk']} pc {pc:#x} {insn.type_name} simd {fx.simd(r.state)} " + " ".join(f"{n}={hex(g(n)) if isinstance(g(n), int) else g(n)}" for n in ("I0","I1","I2","I3","I4","I5","I6","I7")) + f"\n   {rs}\n   {ss}", flush=True)
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
m4.fx.run = run
import runpy
runpy.run_path(str(HERE / "dbg_4b.py"), run_name="__main__")
