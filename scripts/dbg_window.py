"""Stability audit (pass 16, F49): the registers before every instruction from LO to TRIGGER (sw addresses), shown when
the register REG holds a NaN at TRIGGER (first two times, from block 1). Main's runner unless VARSPEC.
pypy scripts/dbg_window.py LO TRIGGER REG [VARSPEC]"""
import os, pathlib, struct, sys
lo, trig, reg = int(sys.argv[1], 16), int(sys.argv[2], 16), sys.argv[3]
arg = sys.argv[4] if len(sys.argv) > 4 else ""
sys.argv = [sys.argv[0]] + (["var", arg] if arg else ["log"])
os.environ["DBG4B_TYPES"] = "0"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_waverider_m4 as m4
from sharc_core.encoding import UREG_CODES
CNT = {"blk": -1, "shown": 0}
WIN = []
def f32(v):
    if not isinstance(v, int):
        return "?"
    return f"{struct.unpack('<f', struct.pack('<I', v & 0xFFFFFFFF))[0]:.5g}"
def dump(r, insn):
    u = r.state.uregs
    g = lambda n: getattr(u.get(UREG_CODES[n]), "value", None)
    rs = " ".join(f"R{k}={f32(g(f'R{k}'))}" for k in range(16))
    ims = " ".join(f"{n}={g(n) if g(n) is None else hex(g(n))}" for n in ("I0", "I1", "I2", "I4", "I6", "M4", "M6"))
    return f"  pc {r.state.pc_sw:#x} {insn.type_name:9s} {ims} {rs}"
real_run = fx.run
def run(runner, max_steps, fix, stop_at=()):
    CNT["blk"] += 1
    real_pre = fix.pre
    def pre(r, insn):
        pc = r.state.pc_sw
        if CNT["blk"] >= 1 and CNT["shown"] < 2 and lo <= pc <= trig:
            if pc == lo:
                WIN.clear()
            WIN.append(dump(r, insn))
            if pc == trig:
                v = getattr(r.state.uregs.get(UREG_CODES[reg]), "value", 0) or 0
                if (v >> 23) & 0xFF == 0xFF and v & 0x7FFFFF:
                    CNT["shown"] += 1
                    print(f"-- {reg} NaN at {trig:#x}, block {CNT['blk']}: the window from {lo:#x}")
                    print("\n".join(WIN[-40:]), flush=True)
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
m4.fx.run = run
import runpy
runpy.run_path(str(HERE / "dbg_4b.py"), run_name="__main__")
