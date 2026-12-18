"""Stability audit (pass 16, F49): who reads and writes DM LO..HI while FM TONE plays (main's runner), with what form.
pypy scripts/dbg_watch.py LO HI [VARSPEC]  (VARSPEC as dbg_4b.py's var mode, applied by importing it)"""
import collections, os, pathlib, sys
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
sys.argv = [sys.argv[0], "var" if len(sys.argv) > 3 else "log"] + sys.argv[3:4]
os.environ["DBG4B_TYPES"] = "0"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx
fx.bind("../digikit-wt-sharcemu/tools")
import sharc_core.memory as mem
CUR = {"pc": None}
SEEN = collections.Counter()
VALS = collections.defaultdict(list)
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
        CUR["t"] = insn.type_name
        return real_pre(r, insn)
    fix.pre = pre
    return real_run(runner, max_steps, fix, stop_at)
fx.run = run
import sharc_waverider_m4 as m4
m4.fx.run = run
def wrap(name):
    real = getattr(mem, name)
    def w(state, address, width, *a, **k):
        c = mem._concrete_address(address)
        if c is not None and lo <= c < hi:
            SEEN[(name, CUR["pc"], CUR.get("t"), width, (c - lo))] += 1
            out = real(state, address, width, *a, **k)
            v = a[0] if name == "_dm_write" and a else out
            v = getattr(v, "value", v)
            if c - lo < 0x60 and len(VALS[(name, CUR["pc"], c - lo)]) < 4:
                import struct as _s
                fv = _s.unpack("<f", _s.pack("<I", v & 0xFFFFFFFF))[0] if isinstance(v, int) else None
                VALS[(name, CUR["pc"], c - lo)].append((hex(v) if isinstance(v, int) else v, fv))
            return out
        return real(state, address, width, *a, **k)
    return real, w
import importlib
for name in ("_dm_read", "_dm_write"):
    real, w = wrap(name)
    for modname in ("sharc_core.memory", "sharc_core.forms_move", "sharc_core.forms_flow", "sharc_core.state", "sharc_run", "sharc_trace"):
        m = importlib.import_module(modname)
        if getattr(m, name, None) is real:
            setattr(m, name, w)
    if getattr(fx, name, None) is real:
        setattr(fx, name, w)
import runpy
try:
    runpy.run_path(str(HERE / "dbg_4b.py"), run_name="__main__")
finally:
    by = collections.defaultdict(list)
    for (name, pc, t, width, off), n in SEEN.items():
        by[(name, pc, t, width)].append(off)
    for (name, pc, t, width), offs in sorted(by.items(), key=lambda kv: (kv[0][1] or 0)):
        offs = sorted(set(offs))
        print(f"  {name[4:]:5s} pc {pc:#x} {t} w{width}: {len(offs)} offsets {', '.join(hex(o) for o in offs[:20])}{' ...' if len(offs) > 20 else ''}")
    print("entry 0:")
    for (name, pc, off), vs in sorted(VALS.items(), key=lambda kv: (kv[0][2], kv[0][1] or 0)):
        print(f"  +{off:#04x} {name[4:]:5s} pc {pc:#x}: {vs}")
