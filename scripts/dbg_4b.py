"""Stability audit (pass 16, F49): which Type 4b access with (l, x, w) = (1, 1, 1) turns FM TONE to NaN under G13's rule?

Run from a tree of MAIN's runner (no G13), beside the bench: pypy scripts/dbg_4b.py MODE [PCS]

  log          FM TONE (type 0) and WAVETONE (type 1) on voice 1, a note at block 1, 8 blocks each, as main's runner has
               it (4b (1, 1, 1) a long-word pair, x8, G3's pair transfer). Lists every PC where a 4b (1, 1, 1) instruction
               was decoded for a step: how often, with SIMD on or off, load or store, the data register, the I register
               (and its value the first time), the offset, pre or post modify; then the peaks
  g13 PCS|all  the same runs with G13's Type 4b rule (l -> 0: this core's normal word, x4; in SIMD G1's companion) at
               those PCs only (hex, comma separated), or at all of them: the decoded instruction is rewritten in the
               runner's decode cache, so G3, G1 and the form all see the normal word, as on the stereo line's runner
  var SPEC     at single sites, one variant each: SPEC = "PC:PAIR:STRIDE[;...]", PAIR 1 a long-word pair store/load (main's
               runner), 0 the normal word (G13's); STRIDE the bytes the post-modify adds to I (main's x8, G13's x4)

DBG4B_TYPES=0 runs FM TONE alone. The peaks: the track buffer after the machine and out of the amp, per block (nan if any sample is NaN).
"""
import collections
import dataclasses
import math
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R                                    # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m4                    # noqa: E402

mode = sys.argv[1] if len(sys.argv) > 1 else "log"
sel = sys.argv[2] if len(sys.argv) > 2 else ""
dk = m1.Digikit(pathlib.Path("../digikit-wt-sharcemu"))
fx.bind("../digikit-wt-sharcemu/tools")
img_p = pathlib.Path("../Digitone_II_OS1.11.syx")
m4.IMAGE = img_p
stock = m1.dn2_section7(img_p)
sound, machines = m4.init_sound(img_p)
img = R.Image(dk, dsp.section7(stock))

F = fx.F
SEEN = collections.OrderedDict()
ALL = sel == "all"
PCS = set() if ALL or not sel or mode == "var" else {int(x, 16) for x in sel.split(",") if x}


def lxw(f):
    return (F(f, "l"), F(f, "x"), F(f, "w"))


orig_decode = fx.sr.Runner._decode
VAR = {}
if mode == "var":
    for spec in sel.split(";"):
        a, b, c = spec.split(":")
        VAR[int(a, 16)] = (int(b), int(c, 0))


def decode(self, pc):
    insn = orig_decode(self, pc)
    if insn.type_name != "4b":
        return insn
    f = insn.fields
    key = lxw(f)
    if key == (1, 1, 1) or getattr(insn, "_aud16", False):
        s = self.state
        row = SEEN.get(pc)
        if row is None:
            iv = s.uregs[16 + F(f, "i") + (8 if F(f, "g") else 0)]
            off = fx._signed((F(f, "data[5:5]") << 5) | F(f, "data[4:0]"), 6)
            row = SEEN[pc] = {"n": 0, "simd": set(), "op": "store" if F(f, "d") else "load", "dreg": F(f, "dreg"),
                              "i": F(f, "i") + (8 if F(f, "g") else 0), "i0": getattr(iv, "value", None), "off": off,
                              "post": bool(F(f, "u")), "cond": F(f, "cond")}
        row["n"] += 1
        row["simd"].add(fx.simd(s))
        if ((mode == "g13" and (ALL or pc in PCS)) or (mode == "var" and pc in VAR and not VAR[pc][0])) and key == (1, 1, 1):
            g = dict(f)
            for k in list(g):
                if k == "l" or k.startswith("l["):
                    g[k] = 0
            insn = dataclasses.replace(insn, fields=g)
            self._cache[pc] = insn
    return insn


fx.sr.Runner._decode = decode
if VAR:
    real_fixups = m4.fixups
    BEFORE = {}

    def fixups(hooks=None):
        f = real_fixups(hooks)
        for pc, (pair, stride) in VAR.items():
            i = None

            def before(r, pc=pc):
                insn = r._decode(pc)
                k = F(insn.fields, "i") + (8 if F(insn.fields, "g") else 0)
                BEFORE[pc] = (k, r.state.uregs[16 + k].value)
                nxt = pc + insn.length_bytes // 2
                if nxt not in f.hooks:
                    def after(r2, pc=pc, stride=stride):
                        if pc in BEFORE:
                            k2, v = BEFORE.pop(pc)
                            r2.state.uregs[16 + k2] = fx.Const((v + stride) & 0xFFFFFFFF)
                    f.hooks[nxt] = after
            prev = f.hooks.get(pc)
            f.hooks[pc] = (lambda p0, p1: lambda r: (p0(r) if p0 else None, p1(r)))(prev, before)
        return f
    m4.fixups = fixups


def pk(v):
    if any(isinstance(x, float) and math.isnan(x) for x in v):
        return "nan"
    return f"{max(abs(x) for x in v):.4f}"


with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
    init = R.init_on(snap, mach, img, warm=True)
    for typ in [int(x) for x in __import__("os").environ.get("DBG4B_TYPES", "0,1").split(",")]:
        def fb(b):
            f = R.base_frame(sound, machines, t0=typ, trigger=b == 1)
            f.sound(0, machines.get(typ, {}))
            return f.to_bytes()
        try:
            m = m4.run_blocks(init, 8, fb)
            print("type", typ, mode, sel or "-", "machine", [pk(m["machine"][32 * k:32 * k + 32]) for k in range(8)],
                  "amp", [pk(m["amp_out"][32 * k:32 * k + 32]) for k in range(8)], flush=True)
        except SystemExit as e:
            print("type", typ, mode, sel or "-", "the run stopped:", e, flush=True)
if mode == "log":
    for pc, r in SEEN.items():
        print(f"  {pc:#x} {r['op']:5s} R{r['dreg']:<2d} I{r['i']:<2d}={r['i0'] if r['i0'] is None else hex(r['i0'])} "
              f"off {r['off']:+d} {'post' if r['post'] else 'pre '} cond {r['cond']} simd {sorted(map(str, r['simd']))} "
              f"decodes {r['n']}")
print("PCS", ",".join(f"{pc:#x}" for pc in SEEN))
