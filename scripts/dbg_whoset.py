"""Stability audit (pass 16, F49): the last instructions that changed I1 before FM TONE's oscillator loop (0x1c3862) is first
reached in block 1, with the values. pypy scripts/dbg_whoset.py [UREG] [AT]"""
import os, pathlib, sys
ureg = sys.argv[1] if len(sys.argv) > 1 else "I1"
at = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x1c3862
sys.argv = [sys.argv[0], "log"]
os.environ["DBG4B_TYPES"] = "0"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_waverider_m4 as m4
from sharc_core.encoding import UREG_CODES
C = UREG_CODES[ureg]
CNT = {"blk": -1, "done": False}
HIST = []
real_run = fx.run
def run(runner, max_steps, fix, stop_at=()):
    CNT["blk"] += 1
    real_pre = fix.pre
    def pre(r, insn):
        pc = r.state.pc_sw
        if CNT["blk"] == 1 and not CNT["done"]:
            if pc == at:
                CNT["done"] = True
                print(f"-- {ureg} = {getattr(r.state.uregs.get(C), 'value', None)} at {at:#x}; its last setters:")
                for h in HIST[-8:]:
                    print("  pc %s %s: %s -> %s" % h)
            before = getattr(r.state.uregs.get(C), "value", None)
            act = real_pre(r, insn)
            def post(r2, pc=pc, t=insn.type_name, before=before):
                now = getattr(r2.state.uregs.get(C), "value", None)
                if now != before:
                    HIST.append((hex(pc), t, before if before is None else hex(before), now if now is None else hex(now)))
            if isinstance(act, tuple):
                kind, fn = act
                return (kind, lambda r3: (fn(r3), post(r3)))
            if callable(act):
                return lambda r3: (act(r3), post(r3))
            return post
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
m4.fx.run = run
import runpy
runpy.run_path(str(HERE / "dbg_4b.py"), run_name="__main__")
