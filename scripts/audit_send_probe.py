"""Stability audit, pass 43 (a probe): which stock instructions write the send effects' inputs (fxrest.Effect.inp) in one block
of a sounding SMEAR note, and, with WIN and PCs, what the instructions within WIN of those PCs read.

    pypy scripts/audit_send_probe.py ../Digitone_II_OS1.11.syx ../digikit-wt-sharcemu [WIN PC ...]

Found on f653ceff: the loop at sw 0x1c1884..0x1c18a9 (15 passes a block) and sw 0x1c1806..0x1c1815 (the first) write them, from
per-voice buffers at 0x257eec, 0x257f6c, 0x257fe8, ...; sw 0x1c1832 / 0x1c1836 read the chorus's and the delay's `sends` words. PROBE_RANGE=0x257e00,0x258400: those per-voice
buffers are written by the pan stage (sw 0x1c9b21, 0x1c9b2d)."""
from __future__ import annotations
import collections, math, pathlib, struct, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
import audit_cost_blocks as ACB
import sharc_memmap as MM
from dnfw.waverider import dsp, fxrest as FX
m2, m3, SM, FR, V = R.m2, R.m3, R.SM, R.FR, R.V
E3 = FX.EFFECTS
image, digikit = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
win = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    init, sound, machines = ACB.setup(image, digikit, pathlib.Path(tmp))
    from dnfw.smear import params as SPA
    def frame(b):
        words = R.smear_words(dict(BLND=0, SPD=80, SAMP=41))
        f = R.base_frame(sound, machines, t0=SPA.SMEAR_TYPE, trigger=False, overrides=words)
        f.header(FR.MACHINE, 0, SPA.SMEAR_TYPE); f.header(FR.NOTE, 0, 0x3C00)
        for s, w in words.items(): f.param(0, s, w)
        if b == 1: f.trigger(0, masks=(34,))
        return f.to_bytes()
    st = R.run_blocks(init, frame, 6)["state"]          # a sounding SMEAR note first
    PC = [None]
    writers = collections.Counter(); reads = collections.defaultdict(collections.Counter)
    rng = [(e.name, e.inp, e.inp + 256) for e in E3]
    import os
    if os.environ.get("PROBE_RANGE"):                 # another range: LO,HI
        lo, hi = (int(x, 0) for x in os.environ["PROBE_RANGE"].split(","))
        rng = [("range", lo, hi)]
    Runner = R.fx.sr.Runner
    step0 = Runner.step
    def step(self):
        PC[0] = self.state.pc_sw
        try: return step0(self)
        finally: PC[0] = None
    import sharc_core.memory as mem
    ow, orr = mem._dm_write, mem._dm_read
    WIN = set()
    def w(state, address, width, value):
        a = getattr(address, "value", address)
        b = MM.norm(a) if isinstance(a, int) else None
        if b is not None and PC[0] is not None:
            for n, lo, hi in rng:
                if lo <= b < hi: writers[(n, hex(PC[0]))] += 1
        return ow(state, address, width, value)
    def r(state, address, width, *a_, **k):
        a = getattr(address, "value", address)
        if PC[0] is not None and win and any(abs(PC[0] - p) <= win for p in WIN):
            b = MM.norm(a) if isinstance(a, int) else None
            reads[hex(PC[0])][hex(b) if b is not None else str(a)] += 1
        return orr(state, address, width, *a_, **k)
    Runner.step = step
    for m in list(sys.modules.values()):
        for name, new, old in (("_dm_read", r, orr), ("_dm_write", w, ow)):
            if getattr(m, name, None) is old:
                try: setattr(m, name, new)
                except Exception: pass
    for p in sys.argv[4:]: WIN.add(int(p, 0))
    R.run_blocks(st, lambda b: frame(b + 6), 1)
    print("writers:", sorted(writers.items(), key=lambda x: -x[1])[:20])
    if win:
        for pc in sorted(reads, key=lambda x: int(x, 16)):
            print(pc, dict(reads[pc].most_common(6)))
