"""Workarounds that let digikit's SHARC runner (work/sharc-emulator, 6f812e9)
run the DN2 1.11 voice path. Each one is a gap in the runner, measured on the
DN2 image, and documented in `docs/for-digikit-sharc-runner-dn2.md` (sections
6 onward) -- that is where a fix belongs; this file only steps around them.

digikit is a tool here (GPL-2.0+): `bind(tools_dir)` imports its modules from
a checkout the caller names, and nothing of it is copied. We call a few of its
private helpers (`_dm_read`, `_lw_load_codes`, ...) rather than re-implement
them, so the semantics stay digikit's own.

The stepping loop is `run(runner, steps, fixups)`. Per instruction a fixup
either does nothing (the runner steps as usual), runs after the step (a
post-fix), or replaces the step outright:

  G1  SIMD PEy is modelled only in Types 2c and 2a_short (compute) and 14a,
      (6b_shiftimm included since 2026-11-13: it has no compute field)
      3b and 15a (memory companion). Everything else runs PEx only. We run
      such an instruction twice in SISD: PEy on a copy with R<->S (and the
      other complementary pairs) swapped and the transfer address one
      normal word up, then PEx on the real state, and merge PEy's registers,
      status and companion writes.                              ("simd two-pass")
  G2  `Rn = data32` (Types 17a/17b) in SIMD sets Rn only; the firmware relies on
      Sn getting the same value (control: init's 1024-point sine table comes
      out right only with it).                                   ("simd 17a")
  G3  (LW) register-pair transfers in Types 4b and 3b read Unknown and write
      nothing; Types 3a, 14a, 15a and 15b already do the pair.   ("lw ...")
  G13 (2026-12-01) Type 4b's (l, x, w) = (1, 1, 1) is the plain normal word (this core: a
      long-word pair, x8), and a (lw) modifier steps in normal words (this core: x8). Both as
      upstream digikit now has them (TYPE4B_ACCESS_WIDTHS; _access_modifier_scale), PRM
      p.13-32 and p.6-9. Engine-init snapshots made without it are not reused (SNAP_TAG).
  G4  L1 normal-word addresses (0x90000..0xe7fff) are used as byte
      addresses, so the math library's coefficient tables read as zero and
      sinf(x) returns x. An immediate NW address loaded into an I register
      is rescaled to its byte image (x4).                        ("nw->byte")
  G5  a 16-bit Type 2c whose parcel is 0xc000..0xc07f decodes as a 32-bit
      Type 2b (the 2b pattern shadows it). At 0x1c0e13 and 0x1c4f4a selache
      and the following code agree on 2c; digikit's reading desynchronises
      the decoder (M1's "unmodelled shifter op at 0x1c4f4a").    ("2b->2c")
  G6  a conditional Type 6a/6b halts ("unsupported Type6b predicate"). The
      predicate is evaluated and the form run unconditionally or skipped.
  G7  Type 13a is decoded but not executed (not met on this path yet).
  G8  a conditional Type 7a (`IF EQ MODIFY(I4, M4)`, in the amp stage
      sw 0xb80345 once a note is on) halts ("unsupported Type7a
      predicate"): only "always" (31) and 0x17 run. Handled as G6.
  G10 Type 8a ignores the (LA) loop-abort bit: `_type_25a_direct` calls the
      transfer without `loop_abort`, although `_transfer` supports it (Type
      9a passes it). A JUMP (LA) out of a DO loop then leaves the loop's
      PC-stack entry behind, and the next RETURN halts ("return target
      differs"). Met in the amp stage sw 0xb80345 at 0xb803ee once a note is
      on. The predicate is evaluated here and, when taken, the loop and PC
      stacks are popped once, as `_apply_loop_abort` does for 9a.
  G11 FEXT (SE) (ShiftImm opcode 0x12, Types 6b/6a) sign-extends the shifted
      source without masking it to the field first: `_signed(src >> pos, len)`
      returns every bit above the field unchanged, so `fext r7 by 0:16 (se)`
      of 0x20204040 gives 0x20204040, not 0x4040. The frame unpack sw 0x1c2712
      splits each 32-bit frame word into two 16-bit parameters this way, so a
      parameter picked up its neighbour as bits 16-31 (Milestone 4, measured
      at 0x1c29fa; control: plain FEXT, opcode 0x10, at 0x1c28fc is right).
      The result register is recomputed after the step.
  G14 (2026-12-23) Types 3d and 4d (byte and short transfers) had no PEy transfer in SIMD: see
      MEM_NO_COMPANION.
  G9  (ours, not the runner's) G1's two-pass assumed every memory form names
      its DAG field `i`; the 16-bit Type 3c names it `dmi`. Met in SIMD at
      0x1c2857 in sw 0x1c2712 (Milestone 3).

Two accelerations, each measured against the emulated code it replaces:

  A1  `native_sin`: sw 0x1c10e4 (sinf) as float32(math.sin). <= 1 ulp from
      the routine run in the runner, on 58 inputs.
  A2  `native_additive`: the three 1024-point additive loops of the table
      builder sw 0x1c463b, in the firmware's float32 operation order.
      Compared word for word with the emulated loop on each loop's first
      three entries (see the M2 report).
"""

from __future__ import annotations

import collections
import os
import dataclasses
import math
import struct
import sys

sr = st = fm = seq = None
ACCESS_WIDTHS = UREG_CODES = None
_dm_read = _dm_write = _simd_active = None
Const = _signed = None


def bind(tools_dir: str) -> None:
    """Import digikit's runner from TOOLS_DIR (a checkout's tools/)."""
    global sr, st, fm, seq, ACCESS_WIDTHS, UREG_CODES, _dm_read, _dm_write, _simd_active
    global Const, _signed
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import sharc_run as _sr  # noqa: PLC0415
    import sharc_trace as _st  # noqa: PLC0415
    from sharc_core import forms_move as _fm  # noqa: PLC0415
    from sharc_core import sequencer as _seq  # noqa: PLC0415
    from sharc_core.encoding import ACCESS_WIDTHS as _aw, UREG_CODES as _uc  # noqa: PLC0415
    from sharc_core.memory import _dm_read as _r, _dm_write as _w  # noqa: PLC0415
    from sharc_core.state import _simd_active as _sa  # noqa: PLC0415
    from sharc_core.values import Const as _c, _signed as _s  # noqa: PLC0415
    sr, st, fm, seq = _sr, _st, _fm, _seq
    ACCESS_WIDTHS, UREG_CODES = _aw, _uc
    _dm_read, _dm_write, _simd_active = _r, _w, _sa
    Const, _signed = _c, _s
    _g13()


# -- G13 (2026-12-01; found by the owner's QA from a static read, confirmed against upstream digikit) ---
# This runner core (6f812e9) keys Type 4b's (l, x, w) = (1, 1, 1) as a long-word access: an 8-byte pair,
# its immediate modifier x8. The PRM (p.13-32, BH/BHSE for Type 4b) has no (lw) row for 4b: (1, 1, 1) is
# the plain normal word, x4. Upstream digikit corrected exactly this (sharc_core/encoding.py
# TYPE4B_ACCESS_WIDTHS). And a (lw) access's modifier steps in normal words, not 8 bytes (PRM p.6-9,
# Table 6-2: "except in the case of (lw)"; upstream's _access_modifier_scale). Both were wrong here, so
# stock's pan stage stepped its per-voice gains 0x38 apart (the unit: 0x1c) and the boot loop that
# builds the voice-block table (sw 0x1c14de, a 3b (lw) store with M0 = 2) wrote [v0, v1, 0, 0, v2, ..]
# instead of sixteen pointers. Applied by this module (digikit itself is not modified).
G13_APPLIED = False
# engine-init snapshots made before G13 hold the boot loop's mis-stepped tables: their names carry this
SNAP_TAG = ("" if os.environ.get("DNFW_G13") == "0" else "_g13") + ("_g12w" if os.environ.get("DNFW_G12_WIDE") == "1" else "")
# (dev: DNFW_G13=0 runs without G13; DNFW_G12_WIDE=1 applies G12 everywhere. Each changes the boot
# set-up, so each has its own engine-init snapshot: QA, 2026-12-02)


def _g13() -> None:
    global G13_APPLIED
    if G13_APPLIED or os.environ.get("DNFW_G13") == "0":
        return
    from sharc_core import forms as _forms  # noqa: PLC0415
    import sharc_core.memory as _mem  # noqa: PLC0415
    import sharc_core.forms_move as _fmv  # noqa: PLC0415
    import sharc_core.forms_dag as _fdg  # noqa: PLC0415
    import sharc_core.forms_compute as _fcp  # noqa: PLC0415
    orig4b = _forms.FORMS["4b"]

    def type_4b(state, insn, f, name):
        if (fm._field(f, "l"), fm._field(f, "x"), fm._field(f, "w")) == (1, 1, 1):
            f = dict(f)
            for k in list(f):
                if k == "l" or k.startswith("l["):
                    f[k] = 0                    # (0, 1, 1): this core's normal-word row
        return orig4b(state, insn, f, name)
    _forms.FORMS["4b"] = type_4b
    orig_scale = _mem._access_modifier_scale

    def scale(access_width, assume_nw32, *rest):
        return orig_scale("normal-word" if access_width == "long-word" else access_width, assume_nw32, *rest)
    for mod in (_mem, _fmv, _fdg, _fcp):
        if getattr(mod, "_access_modifier_scale", None) is orig_scale:
            mod._access_modifier_scale = scale
    G13_APPLIED = True


def F(f, name):
    return fm._field(f, name)


def cond_of(f) -> int:
    try:
        return fm._field(f, "cond")
    except KeyError:
        return 31


def simd(state) -> bool:
    return _simd_active(state) is True


# forms whose PEy the runner already models (compute, or memory companion)
SIMD_NATIVE = {"2c", "2a_short", "14a", "3b", "15a"}
# memory forms with no PEy companion transfer in the runner
MEM_NO_COMPANION = {"3a", "4a", "4b", "15b", "3c"}
# G14 (2026-12-23): the 48-bit byte and short forms, Types 3d and 4d, had no PEy transfer either. Stock's loop over the
# voices' trigger bytes (sw 0x1c9ac9..0x1c9acf, in SIMD, eight turns of two voices, its pointers two bytes a turn) stored
# only the first of each pair, so the amp (sw 0xb80345, its third argument DM(I3, M6) (bw) from 0x254ba4 + voice) never
# opened for voices 2, 4, .. 16: silent in every run. PEy's address is one element of the access up (a byte, a short word),
# not one normal word (SHARC+ PRM, "Byte Access in SIMD Mode": the two units take consecutive bytes). The same loop clears
# the sixteen pending bytes, and three more arrays of sixteen, in its eight turns by storing M13 (0): both elements are
# written although M13 has no complement. (The PRM's worked example, TCOUNT, a normal word, reads as one write; but stock's
# loop is wrong on that reading: every second voice's note would strike again every block, and no unit does that.) So a
# byte or short store of such a register writes both elements, in these two forms only.
# DNFW_G14=0: as before (dev; the negative control)
if os.environ.get("DNFW_G14") != "0":
    MEM_NO_COMPANION |= {"3d", "4d"}
FLOW = {"12a_imm", "12a_ureg", "11c", "11a", "9a_abs", "9b_abs", "25c_rframe", "9a_rel",
        "25a_direct", "25a_pcrel", "8a_abs", "8a_rel", "13a"}
COND_UNSUPPORTED = {"6b_shiftimm", "6a_mem", "7a"}
COND_NATIVE = {31, 0x17}          # the predicates the runner already runs (0x17: Type 7a only)
MR_PAIRS = (("MRF", "MSF"), ("MRB", "MSB"))     # PEx / PEy multiplier result registers
LOOP_ABORT_FORMS = {"8a_rel", "8a_abs"}
WATCH = COND_UNSUPPORTED | LOOP_ABORT_FORMS | {"3a", "4a", "4b", "3b", "15b", "13a", "17a", "17b", "2b"}
NW_LO, NW_HI = 0x240000 // 4, 0x3A0000 // 4
# PCs whose parcel digikit reads as a 32-bit Type 2b and selache as a 16-bit 2c
AS_2C = {0x1C0E13, 0x1C4F4A}


def _pairs():
    return [(k, k + 80) for k in range(16)] + [
        (UREG_CODES[a], UREG_CODES[b]) for a, b in
        (("ASTATX", "ASTATY"), ("STKYX", "STKYY"), ("USTAT1", "USTAT2"), ("USTAT3", "USTAT4"))]


def swap(u: dict) -> None:
    for a, b in _pairs():
        u[a], u[b] = u[b], u[a]


class COW(dict):
    """An overlay that reads through to BASE and keeps its own writes."""

    def __init__(self, base):
        super().__init__()
        self.base = base

    def __contains__(self, k):
        return dict.__contains__(self, k) or k in self.base

    def __getitem__(self, k):
        if dict.__contains__(self, k):
            return dict.__getitem__(self, k)
        return self.base[k]

    def get(self, k, d=None):
        return self[k] if k in self else d

    def own(self) -> dict:
        return dict(self.items())


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def as_float(v) -> float:
    return struct.unpack("<f", struct.pack("<I", v.value & 0xFFFFFFFF))[0]


def as_const(x: float):
    return Const(struct.unpack("<I", struct.pack("<f", x))[0])


# G12 applies only in stock's pan stage, where it was measured: there the stores must reach the
# stereo buffers the sends and the main bus read, as they do on every unit. Applied to every
# MODIFY without a width (2026-11-28, the v0.76-t1 gate), it moved some twenty other stock sites
# and two of our L2 routines' addresses that no unit has shown, and the runner's link and MAIN
# recorder steps then failed exactly alike on the released v0.76 (proven on units): its stock
# run's voices and its master-mix buffer moved. Every release before was gated, and confirmed on
# hardware, on the runner as it was there; widening G12 waits for each site's own evidence.
G12_LO, G12_HI = 0x1C9AE7, 0x1C9B30
# G12's second measured site (stability audit F53, trial AC, 2026-12-19): stock's two-pass loop in L2 code
# (LCNTR = 2 at sw 0xb8532d), reached through the per-block routine's third tail call (sw 0x1c3061) every block.
# Its second pass takes `I5 = MODIFY(I1, M2)` (Type 7b, sw 0xb85332, M2 = 4, no size suffix: bits 23 and 7, Type
# 7a's w and l, are 0). Scaled, I5 moved 16 bytes instead of 4: the pass took a saved frame pointer on the stack
# as its 32-word buffer and wrote over the routine's own frame (sw 0xb85362), so the routine ran its last calls
# with I6 = 0 and sw 0x1c244d wrote its 2,688 bytes wherever DM(4) pointed (the stereo step's 0x2e5b64 writes).
# Unscaled, nothing writes the stack and I6 is the routine's frame on every block of every step. Type 7b only,
# only here: every 7b unscaled also changes init and stock's voices elsewhere (F53), which waits for the 7b
# encode table. Engine init never runs this loop (0 of 5,019,618 instructions), so snapshots are unchanged.
# DNFW_G12_F53=0 (dev): the runner as before, the negative control of sharc_memmap's stack check.
G12_7B_SITES = () if os.environ.get("DNFW_G12_F53") == "0" else ((0xB85320, 0xB85370),)


# G12's third (v1.17, 2026-12-23): the three send effects (chorus, delay, reverb: sw 0xb84d5c, 0xb8482c, 0xb836bc). Each
# writes its block through `I = MODIFY(I<index>, M4)`, M4 the byte address of its output buffer (0x25b668, 0x25b068,
# 0x25b368, + 0x80 the right side), the index 0, 4, 8 ..: unscaled that is the very buffer the caller (sw 0x1c1738) reads
# back; scaled, the stores went to 4 x the address and every send effect was silent in every run. Each site measured
# (notes/frame-profile-2026-12-23). DNFW_G12_FX=0 (dev): as before.
G12_FX_SITES = frozenset() if os.environ.get("DNFW_G12_FX") == "0" else frozenset((
    0xB80CC5, 0xB80CD4, 0xB83402, 0xB83416, 0xB83434, 0xB83449, 0xB83F1E, 0xB83F47, 0xB849E7, 0xB849FE, 0xB84A16))


class Fixups:
    def __init__(self):
        self.counts = collections.Counter()
        self.sites = collections.defaultdict(set)
        self.skips: dict[int, int] = {}      # pc -> pc: step over a call and its delay slots
        self.hooks: dict = {}                # pc -> fn(runner); moving the pc replaces the step
        self.last = collections.deque(maxlen=80)
        self.simd_17a = True

    def note(self, what: str, pc: int) -> None:
        self.counts[what] += 1
        if pc not in self.sites[what] and os.environ.get("DNFW_FX_TRACE"):   # (dev: each new site, once)
            print(f"[fx] {what} at sw {pc:#x}", file=sys.stderr, flush=True)
        self.sites[what].add(pc)

    # -- dispatch ------------------------------------------------------------------
    def pre(self, runner, insn):
        act = self._pre0(runner, insn)
        fix = self.raw_modify(runner, insn)
        if fix is None:
            return act
        if act is None:
            return fix
        if callable(act):
            return lambda r: (act(r), fix(r))
        kind, fn = act
        return (kind, lambda r: (fn(r), fix(r)))

    # -- G12 -----------------------------------------------------------------------------
    def raw_modify(self, runner, insn):
        """MODIFY with no width suffix (Type 7a with w = 0 and l = 0, and Type 7b, which has no
        width bits) adds M as it stands; only "(nw)" (w = 1) scales it by 4. The runner scales
        both. Stock's pan stage (sw 0x1c9ae7..0x1c9b30) is where it shows: each voice's block x
        its L and R gain ramps goes to its stereo buffer through `I0 = MODIFY(I1, M4)`, M4 the
        buffer's byte address from the table at 0x258ee8 (w = 0), while the same loop steps the
        block-pointer table with `MODIFY(I3, M6) (nw)`, M6 = 1 (w = 1). Scaled, the stores went
        to 4 x the address and the stereo buffers (0x257ee8 + 0x100 v: what the sends and the
        main bus read, sw 0x1c179d, 0x1c1fb0) stayed zero in every run (docs/stereo-assessment.md).
        -> a post step that puts the destination at source + M, or None."""
        t = insn.type_name
        if t not in ("7a", "7b"):
            return None
        f = insn.fields
        if t == "7a" and (F(f, "w") or F(f, "l")):
            return None
        s = runner.state
        f53 = t == "7b" and any(lo <= s.pc_sw <= hi for lo, hi in G12_7B_SITES)
        if not (G12_LO <= s.pc_sw <= G12_HI) and not f53 and s.pc_sw not in G12_FX_SITES and os.environ.get("DNFW_G12_WIDE") != "1":
            return None                             # (only where it was measured: G12_LO's note, F53's; dev: DNFW_G12_WIDE=1)
        if not getattr(s, "assume_nw32", False):
            return None                             # (the runner scales by 1 already)
        bank = 8 if F(f, "g") else 0
        src_low = F(f, "is[2:2]") << 2 | F(f, "is[1:0]")
        src, dst, m = src_low + bank, (src_low ^ F(f, "idis")) + bank, F(f, "m") + bank
        length = s.uregs[UREG_CODES["L%d" % src]]
        i0, m0 = s.uregs[16 + src], s.uregs[32 + m]
        if not (isinstance(length, Const) and length.value == 0 and isinstance(i0, Const) and isinstance(m0, Const)):
            return None                             # (a circular buffer, or not known: left as it runs)
        want, scaled, pc = (i0.value + m0.value) & 0xFFFFFFFF, (i0.value + 4 * m0.value) & 0xFFFFFFFF, s.pc_sw

        def post(r):
            now = r.state.uregs[16 + dst]
            if isinstance(now, Const) and now.value == scaled and scaled != want:
                r.state.uregs[16 + dst] = Const(want)       # (not taken, or run otherwise: left)
                self.note("MODIFY without a width: M unscaled (G12, F53's site)" if f53
                          else "MODIFY without a width: M unscaled (G12)", pc)
        return post

    def _pre0(self, runner, insn):
        t = insn.type_name
        s = runner.state
        in_simd = simd(s)
        if t not in WATCH and not in_simd:
            return None
        f = insn.fields
        pc = s.pc_sw
        if in_simd and t not in SIMD_NATIVE and t not in ("17a", "17b"):
            if t in MEM_NO_COMPANION and not self.is_long(t, f):
                return ("replace", lambda r: self.two_pass(r, insn, memory=True))
            if t in FLOW:
                if "compute[22:16]" in f:
                    return ("replace", lambda r: self.two_pass(r, insn, flow=True))
            elif "compute[22:16]" in f or t in ("5a_move", "5b_move") \
                    or (t == "6b_shiftimm" and cond_of(f) == 31):
                # (2026-11-13, found by armio's DN2 port: the shift-immediate form carries its
                # operation in shiftimm fields, not compute, so it ran on PEx only and left Sn
                # and PEy's status stale; stock's chain hits it at 0x1c948f and 0x1c94a1. A
                # conditional one keeps G6's path. G11's FEXT mask still runs after, on Rn and Sn)
                return ("replace", lambda r: self.two_pass(r, insn))
        if t in LOOP_ABORT_FORMS:
            return self.loop_abort(insn, s, pc) if F(f, "a") else None
        if t in ("4b", "3b"):
            return self.long_word(t, f, s, pc)
        if t == "13a":
            return ("replace", lambda r: self._halt(r, insn, "Type 13a is not executed (G7)"))
        if t in ("17a", "17b"):
            return self.imm_17a(t, f, s, pc)
        if t in COND_UNSUPPORTED and cond_of(f) not in (COND_NATIVE if t == "7a" else {31}):
            return ("replace", lambda r: self.conditional(r, insn))
        return None

    @staticmethod
    def _halt(runner, insn, why):
        raise sr.Halt(why, runner.state.pc_sw, insn.type_name)

    @staticmethod
    def is_long(t, f) -> bool:
        if t == "3b":                           # (G13: Type 4b has no (lw) form)
            return ACCESS_WIDTHS.get((F(f, "l"), F(f, "x"), F(f, "w"))) == "long-word"
        if t in ("3a", "15b"):
            return bool(F(f, "l"))
        return False

    # -- G2 / G4: Type 17a ------------------------------------------------------------
    def imm_17a(self, t, f, s, pc):
        code = F(f, "ureg")
        if t == "17a":
            value = (F(f, "data[31:16]") << 16) | F(f, "data[15:0]")
        else:                                   # 17b: sign-extended 16-bit
            value = _signed(F(f, "data[15:0]"), 16) & 0xFFFFFFFF
        if self.simd_17a and code < 16 and simd(s):
            def post(r):
                r.state.uregs[code + 80] = Const(value)
                self.note("simd 17a/17b companion (G2)", pc)
            return post
        if t == "17a" and 16 <= code < 32 and NW_LO <= value < NW_HI:
            def post(r):
                r.state.uregs[code] = Const(4 * value)
                self.note("nw->byte I register (G4)", pc)
            return post
        return None

    # -- G6 ----------------------------------------------------------------------------
    def conditional(self, runner, insn):
        s = runner.state
        cond = cond_of(insn.fields)
        if simd(s):
            px, py = seq._predicate_pe(s, cond, "x"), seq._predicate_pe(s, cond, "y")
            if px != py:
                raise sr.Halt("SIMD conditional 6a/6b with differing PEs", s.pc_sw, insn.type_name)
            pred = px
        else:
            pred = seq._predicate(s, cond)
        if pred is None:
            raise sr.Halt("conditional predicate unknown", s.pc_sw, insn.type_name)
        if pred:
            key = [k for k in insn.fields if k.startswith("cond")][0]
            out = st._execute(s, dataclasses.replace(insn, fields={**insn.fields, key: 31}))
            if len(out) != 1 or out[0].stopped:
                raise sr.Halt("conditional emulation failed", s.pc_sw, insn.type_name)
            runner.state = out[0]
        else:
            runner.state = seq._advance(s, insn)[0]
        runner.instructions += 1
        self.note(f"conditional {insn.type_name} ({'G8' if insn.type_name == '7a' else 'G6'})", s.pc_sw)

    # -- G10 -----------------------------------------------------------------------------
    def loop_abort(self, insn, s, pc):
        cond = cond_of(insn.fields)
        pred = True if cond == 31 else seq._predicate(s, cond)
        if pred is None:
            return ("replace", lambda r: self._halt(r, insn, "JUMP (LA) predicate unknown (G10)"))
        if not pred:
            return None

        def post(r):
            seq._apply_loop_abort(r.state)
            self.note("jump (LA) loop abort (G10)", pc)
        return post

    # -- G3 ------------------------------------------------------------------------------
    def long_word(self, t, f, s, pc):
        if not self.is_long(t, f):
            return None
        if cond_of(f) != 31 and seq._predicate(s, cond_of(f)) is not True:
            return None
        if F(f, "g"):
            return None
        iv = s.uregs[16 + F(f, "i")]
        if not isinstance(iv, Const):
            return None
        if t == "4b":
            off = _signed((F(f, "data[5:5]") << 5) | F(f, "data[4:0]"), 6) * 8
            code = F(f, "dreg")
        else:
            mv = s.uregs[32 + F(f, "m")]
            if not isinstance(mv, Const):
                return None
            off = _signed(mv.value, 32) * 4         # (G13: a (lw) modifier steps in normal words)
            code = F(f, "ureg")
        addr = iv.value if F(f, "u") else (iv.value + off) & 0xFFFFFFFF
        if F(f, "d"):
            _, values = fm._lw_store_pair(dict(s.uregs), code)

            def post(r):
                for k, v in enumerate(values):
                    _dm_write(r.state, addr + 4 * k, 4, v)
                self.note(f"lw store {t} (G3)", pc)
            return post
        codes = fm._lw_load_codes(code)

        def post(r):
            for k, c in enumerate(codes):
                v = _dm_read(r.state, addr + 4 * k, 4)
                if v is not None:
                    r.state.uregs[c] = v
            self.note(f"lw load {t} (G3)", pc)
        return post

    # -- G1 ------------------------------------------------------------------------------
    def two_pass(self, runner, insn, memory=False, flow=False):
        s = runner.state
        m1 = UREG_CODES["MODE1"]
        mode1 = s.uregs[m1]
        sisd = Const(mode1.value & ~(1 << 21))
        f = insn.fields
        uy = dict(s.uregs)
        swap(uy)
        uy[m1] = sisd
        comp = False
        if memory:
            # the 16-bit Type 3c names its DAG fields dmi/dmm and is always DM
            idx = (16 + F(f, "dmi")) if "dmi[2:0]" in f else \
                16 + F(f, "i") + (8 if F(f, "g") else 0)
            iv = uy[idx]
            if not isinstance(iv, Const):
                raise sr.Halt("two-pass: I register not concrete", s.pc_sw, insn.type_name)
            step = 4
            if insn.type_name in ("3d", "4d"):      # G14: PEy's element is as wide as the access
                w = ACCESS_WIDTHS.get((F(f, "l"), F(f, "x"), F(f, "w"))) or ""
                step = 1 if w.startswith("byte") else 2 if w.startswith("short") else 4
            uy[idx] = Const((iv.value + step) & 0xFFFFFFFF)
            code = F(f, "dreg") if "dreg[3:0]" in f else F(f, "ureg")
            comp = fm._cureg_code(code) is not None
            if step < 4 and F(f, "d"):
                comp = True                         # G14: a store of a register without a complement writes both elements
        # PEy's multiplier result registers are MSF/MSB: give them to the
        # SISD pass under PEx's names, and take them back afterwards
        sp = dict(s.special)
        for a, b in MR_PAIRS:
            sp[a], sp[b] = s.special.get(b), s.special.get(a)
        sy = dataclasses.replace(s, uregs=uy, trace=[], overlay=COW(s.overlay),
                                 call_stack=list(s.call_stack), loops=list(s.loops),
                                 status_stack=list(s.status_stack), mmrs=dict(s.mmrs),
                                 special={k: v for k, v in sp.items() if v is not None})
        oy = st._execute(sy, insn)
        if not flow:
            s.uregs[m1] = sisd
        ox = st._execute(s, insn)
        if flow and len(ox) == 1 and oy:
            oy = oy[:1]
            oy[0].stopped = None
        if len(ox) != 1 or len(oy) != 1 or ox[0].stopped or oy[0].stopped:
            raise sr.Halt("two-pass SIMD emulation failed", s.pc_sw, insn.type_name,
                          "%s / %s" % (ox[0].stopped if ox else "", oy[0].stopped if oy else ""))
        x, y = ox[0], oy[0]
        swap(y.uregs)
        for _, b in _pairs():
            x.uregs[b] = y.uregs[b]
        if x.uregs[m1] == sisd:
            x.uregs[m1] = mode1
        for a, b in MR_PAIRS:
            if a in y.special:
                x.special[b] = y.special[a]
        if memory and comp and isinstance(y.overlay, COW):
            own = y.overlay.own()
            if own:
                x.overlay.update(own)
        runner.state = x
        runner.instructions += 1
        self.note("simd two-pass (G1)", s.pc_sw)


def as_2c(insn):
    """G5: re-read a mis-sized Type 2b as the 16-bit Type 2c its first parcel is."""
    first = (insn.raw >> 16) & 0xFFFF
    return dataclasses.replace(insn, length_bytes=2, type_name="2c", raw=first,
                               fields={"compute[11:0]": first & 0xFFF}, note="G5: read as 2c")


def run(runner, max_steps: int, fix: Fixups, stop_at=()):
    """Step RUNNER with FIX. -> ("stop", pc, n) | ("halt", Halt, n) | ("max", pc, n)."""
    stop_at = set(stop_at)
    n = 0
    while n < max_steps:
        pc = runner.state.pc_sw
        if pc in stop_at and n:
            return ("stop", pc, n)
        fix.last.append(pc)
        if pc in fix.skips:
            runner.state.pc_sw = fix.skips[pc]
            fix.note("skip", pc)
            continue
        if pc in fix.hooks:
            runner.steps_n = n                  # v0.32: a hook may read the block's count so far
            fix.hooks[pc](runner)
            if runner.state.pc_sw != pc:
                n += 1
                continue
        insn = runner._decode(pc)
        if insn.type_name == "2b" and pc in AS_2C:
            insn = as_2c(insn)
            runner._cache[pc] = insn
            fix.note("2b->2c decode (G5)", pc)
        act = fix.pre(runner, insn)
        g11 = fext_se_fix(runner, insn, fix) if insn.type_name in FEXT_SE_FORMS else None
        if isinstance(act, tuple):
            try:
                act[1](runner)
            except sr.Halt as h:
                return ("halt", h, n)
            if g11:
                g11(runner)
            n += 1
            continue
        try:
            runner.step()
        except sr.Halt as h:
            return ("halt", h, n)
        if act:
            act(runner)
        if g11:
            g11(runner)
        n += 1
    return ("max", runner.state.pc_sw, n)


# -- G11 --------------------------------------------------------------------------------

FEXT_SE_FORMS = {"6b_shiftimm", "6a_mem"}
FEXT_SE = 0x12


def fext_se_fields(fields) -> tuple[int, int, int, int] | None:
    """(rn, rx, position, length) of a ShiftImm FEXT (SE), else None -- the same
    field packing digikit's `_shift_immediate` reads."""
    try:
        field = (fields["shiftimm[22:16]"] << 16) | fields["shiftimm[15:0]"]
    except KeyError:
        return None
    if (field >> 16) & 0x3F != FEXT_SE:
        return None
    data8 = (field >> 8) & 0xFF
    length = (fields.get("dataex[3:0]", 0) << 2) | (data8 >> 6)
    return (field >> 4) & 0xF, field & 0xF, data8 & 0x3F, length


def fext_se(value: int, position: int, length: int) -> int:
    """FEXT Rx BY position:length (SE), 32-bit result."""
    if length == 0:
        return 0
    length = min(length, 32)
    v = (value >> position) & ((1 << length) - 1)
    if v & (1 << (length - 1)):
        v -= 1 << length
    return v & 0xFFFFFFFF


def fext_se_fix(runner, insn, fix: "Fixups"):
    """G11: a post-step that rewrites Rn (and Sn in SIMD) with the masked,
    sign-extended field -- only if the step left the unmasked value there."""
    got = fext_se_fields(insn.fields)
    if got is None:
        return None
    rn, rx, pos, length = got
    s = runner.state
    pairs = [(rn, rx)] + ([(rn + 80, rx + 80)] if simd(s) else [])
    before = {}
    for dst, src in pairs:
        v = s.uregs.get(src)
        if isinstance(v, Const):
            before[dst] = v.value
    if not before:
        return None
    pc = s.pc_sw

    def post(r):
        for dst, src_val in before.items():
            buggy = _signed(src_val >> pos, min(length, 32)) & 0xFFFFFFFF if length else 0
            now = r.state.uregs.get(dst)
            if isinstance(now, Const) and now.value == buggy and buggy != fext_se(src_val, pos, length):
                r.state.uregs[dst] = Const(fext_se(src_val, pos, length))
                fix.note("fext (se) mask (G11)", pc)
    return post


# -- accelerations ---------------------------------------------------------------------

SIN = 0x1C10E4


def native_sin(runner) -> None:
    """A1: sw 0x1c10e4 (sinf: F4 -> F0, both PEs in SIMD) as float32(math.sin)."""
    s = runner.state
    u = s.uregs
    u[0] = as_const(math.sin(as_float(u[4])))
    if simd(s):
        u[80] = as_const(math.sin(as_float(u[84])))
    s.pc_sw = s.call_stack.pop()
    seq._sync_pc_stack(s)


# DO pc -> (first pc after the loop, stack slots (words from I6) of the
# harmonic number, the amplitude, and the running k the loop leaves behind)
ADDITIVE = {
    0x1C47BE: (0x1C47EA, -8, -6, -4),
    0x1C48E2: (0x1C490E, -8, -6, -4),
    0x1C4A0C: (0x1C4A38, -8, -4, -6),
}


def native_additive(runner) -> None:
    """A2: table[k] += a * sinf(h * ((k + 0.5) * 2pi) * 2^-10), k = 0..1023,
    float32 in the firmware's order; PEx does even k and PEy odd k, which is
    the same arithmetic on the same slots."""
    s = runner.state
    after, h_slot, a_slot, k_slot = ADDITIVE[s.pc_sw]
    i6 = s.uregs[UREG_CODES["I6"]].value
    rd = lambda a: _dm_read(s, a, 4).value   # noqa: E731
    fl = lambda w: struct.unpack("<f", struct.pack("<I", w))[0]   # noqa: E731
    h = fl(rd(i6 + 4 * h_slot))
    amp = fl(rd(i6 + 4 * a_slot))
    two_pi = fl(0x40C90FDB)
    base = s.uregs[UREG_CODES["I3"]].value   # each loop starts at I2 = modify(I3, M5)
    for k in range(1024):
        x = f32(f32(f32(k + 0.5) * two_pi) * 2.0 ** -10)
        v = f32(amp * f32(math.sin(f32(h * x))))
        a = base + 4 * k
        _dm_write(s, a, 4, as_const(f32(fl(rd(a)) + v)))
    _dm_write(s, i6 + 4 * k_slot, 4, Const(1024))
    _dm_write(s, i6 + 4 * k_slot + 4, 4, Const(1025))
    s.uregs[UREG_CODES["I2"]] = Const(base + 4096)
    s.pc_sw = after
