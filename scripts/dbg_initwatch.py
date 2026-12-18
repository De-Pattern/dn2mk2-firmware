"""Stability audit (pass 16, F49): every DM write into LO..HI while scripts/sharc_waverider_voice.py runs (the engine's
init first, then its stock runs): PC, address, value, in order (the first 400), and the PCs that wrote ADDR.
pypy scripts/dbg_initwatch.py LO HI ADDR"""
import collections, importlib, pathlib, runpy, sys
lo, hi, addr = (int(x, 16) for x in sys.argv[1:4])
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_dn2_fixups as fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_core.memory as mem
LOG, AT = [], collections.Counter()
CUR = {"pc": None}
real_step = fx.sr.Runner.step
def step(self):
    CUR["pc"] = self.state.pc_sw
    return real_step(self)
fx.sr.Runner.step = step
real_run = fx.run
def run(runner, max_steps, fix, stop_at=()):
    real_pre = fix.pre
    def pre(r, insn):
        CUR["pc"] = r.state.pc_sw
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
real = mem._dm_write
def wr(state, address, width, value, *a, **k):
    ca = mem._concrete_address(address)
    if ca is not None and lo <= ca < hi:
        v = getattr(value, "value", value)
        if len(LOG) < 400:
            LOG.append((CUR["pc"], ca, width, v))
        for b in range(ca, ca + width, 4):
            if b == addr:
                AT[(CUR["pc"], v if not isinstance(v, int) else hex(v & 0xFFFFFFFF))] += 1
    return real(state, address, width, value, *a, **k)
for modname in ("sharc_core.memory", "sharc_core.forms_move", "sharc_core.forms_flow", "sharc_core.state", "sharc_run", "sharc_trace"):
    m = importlib.import_module(modname)
    if getattr(m, "_dm_write", None) is real:
        setattr(m, "_dm_write", wr)
if getattr(fx, "_dm_write", None) is real:
    fx._dm_write = wr
sys.argv = ["sharc_waverider_voice.py", "--image", "../Digitone_II_OS1.11.syx", "--digikit", "../digikit-wt-sharcemu"]
try:
    runpy.run_path(str(HERE / "sharc_waverider_voice.py"), run_name="__main__")
except SystemExit:
    pass
finally:
    print(f"== writes to {addr:#x}:", dict(AT) or "none")
    for pc, ca, width, v in LOG:
        print(f"  pc {pc if pc is None else hex(pc)} -> {ca:#x} w{width} {hex(v) if isinstance(v, int) else v}")
