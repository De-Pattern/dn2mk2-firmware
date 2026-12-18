"""Stability audit (pass 16, F49): the first stores of a NaN into track 0's buffer (0x804acf90, 32 words) from block 1 on:
PC, form, word, value, and whether SIMD was on. pypy scripts/dbg_bufnan.py [VARSPEC]"""
import importlib, os, pathlib, sys
arg = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [sys.argv[0]] + (["var", arg] if arg else ["log"])
os.environ["DBG4B_TYPES"] = "0"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_waverider_m4 as m4
import sharc_core.memory as mem
CNT = {"blk": -1, "pc": None, "t": None, "n": 0, "simd": None}
HITS = []
real_run = fx.run
def run(runner, max_steps, fix, stop_at=()):
    CNT["blk"] += 1
    real_pre = fix.pre
    def pre(r, insn):
        CNT["pc"], CNT["t"], CNT["simd"] = r.state.pc_sw, insn.type_name, fx.simd(r.state)
        CNT["n"] += 1
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
m4.fx.run = run
real = mem._dm_write
LO = int(os.environ.get("BUF_LO", "0x804acf90"), 16)
SIZE = int(os.environ.get("BUF_SIZE", "0x80"), 16)
def wr(state, address, width, value, *a, **k):
    ca = mem._concrete_address(address)
    if CNT["blk"] >= 1 and ca is not None and LO <= ca < LO + SIZE and len(HITS) < 12:
        v = getattr(value, "value", None)
        if isinstance(v, int):
            for i, part in enumerate((v & 0xFFFFFFFF, (v >> 32) & 0xFFFFFFFF) if width == 8 else (v & 0xFFFFFFFF,)):
                if (part >> 23) & 0xFF == 0xFF and part & 0x7FFFFF:
                    HITS.append((CNT["blk"], CNT["n"], hex(CNT["pc"]) if CNT["pc"] else None, CNT["t"], CNT["simd"], (ca - LO) // 4 + i, hex(part)))
    return real(state, address, width, value, *a, **k)
for modname in ("sharc_core.memory", "sharc_core.forms_move", "sharc_core.forms_flow", "sharc_core.state", "sharc_run", "sharc_trace"):
    m = importlib.import_module(modname)
    if getattr(m, "_dm_write", None) is real:
        setattr(m, "_dm_write", wr)
if getattr(fx, "_dm_write", None) is real:
    fx._dm_write = wr
import runpy
try:
    runpy.run_path(str(HERE / "dbg_4b.py"), run_name="__main__")
finally:
    for h in HITS:
        print("  block %d step %d pc %s %s simd %s word %d = %s" % h)
