"""DPRO-DENS and DPRO-DDRW's common ground (docs/mnm.md): three leaf subroutines and the tables.

Both read a Digibank wave (2048 24-bit words: nine mip levels, 1024 >> L samples at
2048 - 2^(11-L)) at twice the rate (32 samples a block) and bring it to 16 with the kernel's
2:1 allpass decimator (P:0x458). Per oscillator and block (the kernel's P:0x408/0x3EC and
P:0x421, and the machines' own level code):

- `start` (leaf): from the increment b (top-level samples a 2x step, 24 fraction bits, an
  unsigned int) and the phase u (top-level samples, 22 fraction bits: the Monomachine's
  phase >> 2, which keeps it exact: the phase moves 32 b a block), the level (shift
  = clamp(floor(log2 b) - 23, 0, 8), its mask and offset in the wave), the start sample
  i0 = floor(pos - hf) - 1 (mod the level's size) and frac0, the level's increment, and the
  top-1/16-octave crossfade weight wx = clamp(16 (mantissa(b) - 0.9375), 0, 1);
- the machine builds 37 samples from i0 into BUF;
- `interp` (leaf): 32 samples at frac0 + k inc from BUF through the kernel's 5-tap,
  32-phase filter with linear interpolation between phases (x/y:0x334.. of the kernel's
  internal memory: `rom.interp_coefs`), clamped, times `g`, into `out` (added to it if `m`);
- `dec2` (leaf): 32 samples at MIX -> 16 at I4 through nine first-order allpass stages,
  y_j = x_{j-1} + c (x_j - y_{j-1}), on the even samples (c1, c4, c1', then a delay: c = 0)
  and the odd ones (c2, c3, c2', a delay, c5), out_j = (even_j + odd_j) / 2: the kernel's
  P:0x458..0x4A7. State: two words a stage (the last input, the last output), 18.

The 56300's truncations (each stage's limited store, lim of the slope sum) are float here.
"""

from __future__ import annotations

from . import core as C
from . import rom
from ..md import core as K
from ..perc.dsl import Prog, bits

NBUF = 37                                     # samples built a level (the kernel's n2 + 1)
DEC_WORDS = 18
# v0.51 (owner, the lighter Monomachine machines): the waves read at OS times the output rate
# (the Monomachine's: 2, 32 samples a half, then the 2:1 decimator). At 1: 16 samples a half from
# the next mip level up (the increment doubled: the level's shift goes up one, so the wave stays
# band-limited for the output rate), the decimator gone. The phase moves as before (16 x 2b = 32 b).
# OS = 2 is the Monomachine's DDRW and DENS, bit for bit
OS = 1
N2 = 16 * OS                                  # samples a half the interpolator writes
PHASE_SH = 3 if OS == 2 else 2                # u += b << PHASE_SH (u: 22 fraction bits, b: 24)


def b_scaled(p: Prog, r: int) -> None:
    """Rr = the 2x increment in Rr as this rate's (doubled at OS 1, held under 2^32). Clobbers R12."""
    if OS == 2:
        return
    p.ifz(r, "LT", lambda: p.iconst(r, 0x7FFFFFFF))   # (an unsigned word at or past 2^31: kept)
    p.ipass(12, r)
    p.iop(r, 12, "+", r)


def q23(p: Prog, d: int, r: int) -> None:
    """Fd = the 24-bit word in Rr as a Q23 fraction. Clobbers R12."""
    p.lsh(d, r, 8)
    p.iconst(12, -31)
    p.float_(d, d, 12)


def addr(p: Prog, d: int, a: int, b: int) -> None:
    """Rd = Ra + Rb (integer; any registers). Clobbers R12 unless a is R8..R15."""
    if 8 <= a <= 15:
        p.iop(d, a, "+", b)
    else:
        p.ipass(12, a)
        p.iop(d, 12, "+", b)


# -- start --------------------------------------------------------------------------------
def _start(p: Prog, L: C.Layout) -> None:
    W = L.W
    p.ld(1, W["bs"])
    p.lsh(1, 1, -8)
    p.iconst(12, 0)
    p.float_(2, 1, 12)
    p.lsh(3, 2, -23)                            # the biased exponent of bs >> 8
    p.iconst(12, -142)
    p.iop(3, 12, "+", 3)
    p.iconst(12, 0)
    p.iop(3, 3, "MAX", 12)
    p.iconst(12, 8)
    p.iop(3, 3, "MIN", 12)
    p.st(W["sh"], 3)                            # shift
    p.iconst(12, 0)
    p.iop(4, 12, "-", 3)                        # -shift
    p.iconst(5, 1024)
    p.float_(6, 5, 4)
    p.trunc(5, 6)                               # size
    p.iconst(12, -1)
    p.iop(6, 12, "+", 5)
    p.st(W["msk"], 6)
    p.ipass(12, 5)
    p.iop(7, 12, "+", 5)
    p.iconst(12, 2048)
    p.iop(7, 12, "-", 7)
    p.st(W["boff"], 7)                          # 2048 - 2 size
    p.ld(1, W["b"])
    p.lsh(2, 1, -1)
    p.iconst(12, -23)
    p.iop(8, 12, "+", 4)
    p.float_(2, 2, 8)
    p.st(W["il"], 2)                            # b / 2^(24 + shift)
    p.lsh(1, 1, -8)
    p.iconst(12, 0)
    p.float_(2, 1, 12)
    p.iconst(12, 0x7FFFFF)
    p.iop(2, 2, "AND", 12)
    p.iconst(12, 0x3F000000)
    p.iop(2, 2, "OR", 12)                       # the mantissa, 0.5..1
    p.fconst(12, -0.9375)
    p.fop(2, 2, "+", 12)
    p.fconst(12, 16.0)
    p.fop(2, 2, "*", 12)
    p.fconst(12, 0.0)
    p.fop(2, 2, "MAX", 12)
    C.sat(p, 2)
    p.st(W["wx"], 2)
    # the start: pos = u >> shift (22 + shift fraction bits), less hf
    p.ld(1, W["u"])
    p.lsh(2, 1, -22)
    p.iconst(12, 0x3FFFFF)
    p.iop(3, 1, "AND", 12)
    p.float_(5, 2, 4)
    p.trunc(6, 5)                               # its whole part
    p.iconst(12, 0)
    p.float_(7, 6, 12)
    p.fop(5, 5, "-", 7)
    p.iconst(12, -22)
    p.iop(8, 12, "+", 4)
    p.float_(7, 3, 8)
    p.fop(5, 5, "+", 7)                         # its fraction
    p.ld(7, W["hf"])
    p.fop(5, 5, "-", 7)

    def borrow():
        p.fconst(12, 1.0)
        p.fop(5, 5, "+", 12)
        p.iconst(12, -1)
        p.iop(6, 12, "+", 6)
    p.ifz(5, "LT", borrow, kind="f")
    p.st(W["fr"], 5)
    p.iconst(12, -1)
    p.iop(6, 12, "+", 6)
    p.ld(7, W["msk"])
    p.iop(6, 6, "AND", 7)
    p.st(W["i0"], 6)


def start(p: Prog, L: C.Layout) -> None:
    """W b, bs, u, hf -> sh, msk, boff, il, wx, fr, i0. Clobbers R1-R8, R12, I12."""
    p.call("dp_start", lambda: _start(p, L))


def need(p: Prog, L: C.Layout) -> None:
    """R15 = the samples of BUF that interp reads this half: its last index is trunc(fr + (N2 - 1) il) + 4, so
    that + 5, and one more for the rounding of its N2 - 1 additions; at most NBUF. The waves are in DDR: each sample not
    built is three words not read. Clobbers R2, R3, R12."""
    p.ld(2, L.W["il"])
    p.fconst(12, float(N2 - 1))
    p.fop(2, 2, "*", 12)
    p.ld(3, L.W["fr"])
    p.fop(2, 2, "+", 3)
    p.trunc(2, 2)
    p.iconst(12, 6)
    p.iop(2, 12, "+", 2)
    p.iconst(12, NBUF)
    p.iop(15, 2, "MIN", 12)


def runs(p: Prog, left: int, i0: int, msk: int, n: int, t: int, waves, sample) -> None:
    """v1.18 (the budget): SAMPLE() once for each of the R(LEFT) samples from index R(I0), its wave words read by pointers that step,
    not by an address worked out each time. The wave is a ring of R(MSK) + 1 words, so the samples come in runs, each to the
    ring's end at most: at a run's start each pointer is set (WAVES: (I register, R base, log2 bytes an index)). The words and
    their order are the ones read before. R(N) counts a run; R(T) and R12 are clobbered between runs; SAMPLE keeps I0, MSK, N,
    LEFT and the bases; I0 ends past the last sample, as it did."""
    def run():
        p.iop(t, i0, "AND", msk)                # the run's first index
        p.iop(n, msk, "-", t)
        p.inc(n)
        p.iop(n, n, "MIN", left)                # to the ring's end, or all that is left
        p.iop(i0, i0, "+", n)
        p.iop(left, left, "-", n)
        for i, base, sh in waves:
            p.lsh(12, t, sh)
            p.iop(12, base, "+", 12)
            p.seti(i, 12)
        p.loop_r(n, None, sample)
    p.again(left, run)


# -- interp -------------------------------------------------------------------------------
def _interp_fast(p: Prog, L: C.Layout) -> None:
    """2026-12-23 (budget): _interp with its words in L1, the taps overlapped: a multiply, an add and a load in one cycle,
    three cycles a tap (seven instructions before). The same operations on the same values in the same order, so the same
    words. Long-lived: R2 P, R3 il, R6 g, R7 the count, R10 BUF, R11 0, R14 32.0, R15 1.0; I5 the output.
    v1.18: no jump inside the loop: the wrap is a conditional subtract, and the first oscillator (m = 0: nothing to add to) has
    a loop of its own."""
    W = L.W
    p.ld(2, W["fr"])
    p.ld(3, W["il"])
    p.ld(6, W["g"])
    p.ld(0, W["out"])
    p.seti(5, 0)
    p.iconst(10, L.BUF)
    p.iconst(11, 0)
    p.fconst(14, 32.0)
    p.fconst(15, 1.0)

    def one(add):
        p.trunc(0, 2)                           # the buffer index
        p.float_(1, 0, 11)
        p.fop(1, 2, "-", 1)
        p.fconst(12, 0.5)
        p.fop(1, 1, "+", 12)
        p.if_fop(1, "GE", 15, 1, 1, "-", 15)
        p.fop(1, 1, "*", 14)
        p.trunc(5, 1)                           # the phase, 0..31
        p.float_(8, 5, 11)
        p.fop(4, 1, "-", 8)                     # the residual
        p.lsh(0, 0, 2)
        p.iop(0, 10, "+", 0)
        p.seti(1, 0)
        p.lsh(8, 5, 4)
        p.lsh(9, 5, 2)
        p.iop(9, 8, "+", 9)                     # 20 bytes a phase
        p.iconst(12, L.INTERP_L1)
        p.iop(9, 12, "+", 9)
        p.seti(2, 9)                            # the a's
        p.iconst(12, C.INTERP_B_OFF)
        p.iop(9, 12, "+", 9)
        p.seti(0, 9)                            # the b's (I0: no machine keeps it across a call; I3 is the slot)
        p.fconst(8, 0.0)
        # tap k: F0 b, F12 b res, F9 a, F1 a + b res, F5 the sample, F13 its product, F8 the sum
        p.ldpost(0, 0)
        p.par(("fop", 12, 0, "*", 4), ("ldpost", 9, 2))
        p.par(("fop", 1, 9, "+", 12), ("ldpost", 5, 1))
        for _ in range(4):
            p.par(("fop", 13, 1, "*", 5), ("ldpost", 0, 0))
            p.par(("fop", 12, 0, "*", 4), ("fop", 8, 8, "+", 13), ("ldpost", 9, 2))
            p.par(("fop", 1, 9, "+", 12), ("ldpost", 5, 1))
        p.fop(13, 1, "*", 5)
        p.par(("fop", 8, 8, "+", 13))
        C.sat(p, 8)
        p.fop(8, 8, "*", 6)
        if add:
            p.ldi(9, 0, 5)
            p.fop(8, 8, "+", 9)
        p.par(("fop", 2, 2, "+", 3), ("stpost", 5, 8))
    p.ld(0, W["m"])
    p.ifz(0, "NE", lambda: p.loop_r(7, N2, lambda: one(True)), lambda: p.loop_r(7, N2, lambda: one(False)))
    p.st(W["P"], 2)
    p.ld(0, W["out"])
    p.iconst(12, 4 * N2)
    p.iop(0, 12, "+", 0)
    p.st(W["out"], 0)
    p.st(W["t"], 7)
    p.st(W["k"], 7)


def _interp(p: Prog, L: C.Layout) -> None:
    if L.INTERP_L1 is not None:
        return _interp_fast(p, L)
    W = L.W
    # v0.42: P, il, g and out held in registers (R0, R11, R13, R14) and the count in R15, the
    # five taps unrolled (v0.41 loaded them from L2 every sample, and counted the taps in a
    # scratch word): the same operations in the same order, the same words bit for bit
    # (scripts/mnm_identity.py); P and out stored back at the end, as v0.41 left them.
    p.ld(0, W["fr"])
    p.ld(11, W["il"])
    p.ld(13, W["g"])
    p.ld(14, W["out"])
    p.iconst(1, 0)                              # v1.14 (budget): FLOAT's 0 scale held in R1

    def one():
        p.trunc(2, 0)                           # the buffer index
        p.float_(3, 2, 1)
        p.fop(3, 0, "-", 3)
        p.fconst(12, 0.5)
        p.fop(3, 3, "+", 12)
        p.fconst(12, 1.0)
        p.if_(3, "GE", 12, lambda: p.fop(3, 3, "-", 12))
        p.fconst(12, 32.0)
        p.fop(3, 3, "*", 12)
        p.trunc(4, 3)                           # the phase, 0..31
        p.float_(5, 4, 1)
        p.fop(6, 3, "-", 5)                     # the residual
        p.lsh(2, 2, 2)
        p.iconst(12, L.BUF)
        p.iop(2, 12, "+", 2)
        p.seti(1, 2)
        if L.INTERP_L1 is None:
            p.lsh(5, 4, 5)
            p.lsh(7, 4, 3)
            p.ipass(12, 5)
            p.iop(5, 12, "+", 7)                # 40 bytes a phase
            p.iconst(12, L.DT["interp"])
            p.iop(5, 12, "+", 5)
            p.seti(2, 5)
        else:                                   # v1.14: the a's and the b's in L1, 20 bytes a phase each
            p.lsh(5, 4, 4)
            p.lsh(7, 4, 2)
            p.ipass(12, 5)
            p.iop(5, 12, "+", 7)
            p.iconst(12, L.INTERP_L1)
            p.iop(5, 12, "+", 5)
            p.seti(2, 5)
        p.fconst(7, 0.0)
        for _ in range(5):                      # the taps
            p.ldpost(8, 1)
            if L.INTERP_L1 is None:
                p.ldpost(9, 2)
                p.ldpost(10, 2)
            else:                               # b first, at the a's word + INTERP_B_OFF (no other register)
                p.ldi(10, C.INTERP_B_OFF // 4, 2)
                p.ldpost(9, 2)
            p.fop(10, 10, "*", 6)
            p.fop(9, 9, "+", 10)
            p.fop(9, 9, "*", 8)
            p.fop(7, 7, "+", 9)
        C.sat(p, 7)
        p.fop(7, 7, "*", 13)
        p.seti(5, 14)
        p.ld(10, W["m"])
        p.ifz(10, "NE", lambda: (p.ldi(9, 0, 5), p.fop(7, 7, "+", 9)))
        p.stpost(5, 7)
        p.iconst(12, 4)
        p.iop(14, 14, "+", 12)
        p.fop(0, 0, "+", 11)
    p.loop_r(15, N2, one)
    p.st(W["P"], 0)
    p.st(W["out"], 14)
    p.st(W["t"], 15)                            # (v0.41's tap count, 0 at the end)
    p.st(W["k"], 15)


def interp(p: Prog, L: C.Layout) -> None:
    """32 samples from BUF at W fr + k il -> W out (int address, walked), x W g (float), added
    to what is there if W m (int) != 0. Clobbers R0-R15 (v0.42: R13-R15 too), I1, I2, I5, I12."""
    p.call("dp_interp", lambda: _interp(p, L))


# -- dec2 ---------------------------------------------------------------------------------
def _dec2(p: Prog, L: C.Layout) -> None:
    W = L.W
    p.iconst(12, L.DT["dec2"])
    p.seti(1, 12)

    def stage():
        p.ldpost(3, 1)                          # c
        p.iconst(5, L.MIX)                      # stages 0..3 the even samples, 4..8 the odd
        p.ld(0, W["st"])
        p.iconst(12, 5)
        p.if_(0, "LE", 12, lambda: p.iconst(5, L.MIX + 4), kind="i")
        p.ldi(1, 0, 2)
        p.ldi(2, 1, 2)

        # v0.42: TOP, -1 and 8 held in R7..R9, the count in R10 (v0.41 loaded them as
        # constants every sample and counted in a scratch word): the same words bit for bit
        p.fconst(7, C.TOP)
        p.fconst(8, -1.0)
        p.iconst(9, 8)

        def one():
            p.seti(5, 5)
            p.ldi(4, 0, 5)
            p.fop(4, 4, "MIN", 7)
            p.fop(4, 4, "MAX", 8)               # C.sat
            p.fop(6, 4, "-", 2)
            p.fop(6, 6, "*", 3)
            p.fop(2, 1, "+", 6)
            p.sti(0, 5, 2)                      # (the next stage limits it as it reads it)
            p.fop(2, 2, "MIN", 7)
            p.fop(2, 2, "MAX", 8)               # fed back limited, as the 56300 stores it
            p.fpass(1, 4)
            p.iop(5, 9, "+", 5)
        p.loop_r(10, 16, one)
        p.st(W["j"], 10)
        p.stpost(2, 1)
        p.stpost(2, 2)
    p.loop(W["st"], 9, stage)
    p.iconst(12, L.MIX)
    p.seti(5, 12)

    def out():
        p.ldpost(1, 5)
        p.ldpost(2, 5)
        p.fop(1, 1, "+", 2)
        p.fconst(12, 0.5)
        p.fop(1, 1, "*", 12)
        C.sat(p, 1)
        p.stpost(4, 1)
    p.loop(W["j"], 16, out)


def dec2(p: Prog, L: C.Layout) -> None:
    """MIX (32) -> 16 at I4 (walked); I2 the 18 state words. Clobbers R0-R13, I1, I2, I5, I12.
    v0.51, at OS 1: MIX (16) to I4 as it is, limited (no decimator)."""
    if OS == 2:
        p.call("dp_dec2", lambda: _dec2(p, L))
        return
    p.iconst(12, L.MIX)
    p.seti(5, 12)

    def out():
        p.ldpost(1, 5)
        C.sat(p, 1)
        p.stpost(4, 1)
    p.loop(L.W["j"], 16, out)


def state_ptr(p: Prog, L: C.Layout, i: int, k: int) -> None:
    """Ii = the slot's state word k. Clobbers R12-R14."""
    p.ld(14, L.md.C["mdb"])
    p.iconst(13, 4 * (K.S0 + k))
    p.iop(13, 13, "+", 14)
    p.seti(i, 13)


def zero(p: Prog, L: C.Layout, k: int, n: int) -> None:
    """the slot's state words k..k+n-1 = 0. Clobbers R0-R1, R12-R14, I1."""
    state_ptr(p, L, 1, k)
    p.iconst(1, 0)
    p.loop(L.W["j"], n, lambda: p.stpost(1, 1))


def unsigned(p: Prog, d: int, f: int) -> None:
    """Rd = the float Ff (0 .. 2^32) as an unsigned 32-bit int (TRUNC saturates at 2^31).
    Clobbers R12, R13, Ff."""
    p.fconst(12, 2.0 ** 31)
    p.fop(f, f, "-", 12)
    p.trunc(d, f)
    p.iconst(13, 1 << 31)
    p.iop(d, 13, "+", d)


# -- the Digibank stand-in, built by the DSP ------------------------------------------------
def _mirror(p: Prog, L: C.Layout, a: int, w: int, t: int) -> None:
    """the level word R(W), just written at address R(A), as a float beside it (L.DIGIF). Clobbers I1, R(T), R12"""
    p.iconst(12, L.DIGIF - L.DIGI)
    p.iop(12, 12, "+", a)
    p.seti(1, 12)
    q23(p, t, w)
    p.sti(0, 1, t)


BUILD_PER_BLOCK = 8                           # outputs a call (at most about 1,900 instructions)


def _build_one(p: Prog, L: C.Layout) -> None:
    """One output of the build: wave w (0..31), pass l, sample j (L.DG). Pass 0: level 0
    (1024) = the ROM wave (512) zero-stuffed through the halfband x 2; pass l = 1..9: the
    halfband of level l-1 (N = 1024 >> (l-1) samples, circular), whose even samples are level
    l (l <= 8) and whose samples are level l-1's crossfade partner, two bytes in the low bytes
    of level l-2's words 2j, 2j+1 (l >= 2). Each level word: the 16-bit sample << 8."""
    G, W = L.DG, L.W
    p.ld(1, G["l"])
    p.iconst(12, -1)
    p.iop(2, 12, "+", 1)
    p.iconst(12, 0)
    p.iop(2, 2, "MAX", 12)
    p.iconst(12, 0)
    p.iop(2, 12, "-", 2)
    p.iconst(3, 1024)
    p.float_(3, 3, 2)
    p.trunc(3, 3)                               # N
    p.st(W["n2"], 3)
    p.iconst(12, -1)
    p.iop(4, 12, "+", 3)
    p.st(W["msk"], 4)
    p.ld(5, G["w"])
    p.lsh(6, 5, 13)
    p.iconst(12, L.DIGI)
    p.iop(6, 12, "+", 6)
    p.st(W["cb"], 6)                            # the wave's words
    p.lsh(7, 3, 1)
    p.iconst(12, 2048)
    p.iop(7, 12, "-", 7)
    p.lsh(7, 7, 2)
    addr(p, 7, 7, 6)
    p.st(W["fb"], 7)                            # level l-1's words (pass l >= 1)
    p.lsh(5, 5, 11)
    p.iconst(12, L.tables)
    p.iop(5, 12, "+", 5)
    p.st(W["wb"], 5)                            # the ROM wave's samples (pass 0)
    p.ld(1, G["j"])
    p.iconst(12, -3)
    p.iop(1, 12, "+", 1)                        # k = j - 3 (R1), the sum in F9
    p.iconst(12, L.DT["hb"])
    p.seti(2, 12)
    p.fconst(9, 0.0)
    p.ld(10, W["msk"])

    def tap(src):
        def body():
            p.iop(2, 1, "AND", 10)              # k mod N
            p.iconst(12, 1)
            p.iop(1, 12, "+", 1)
            if src:                             # the ROM wave, zero-stuffed (x 2)
                p.fconst(4, 0.0)
                p.iop(5, 2, "AND", 12)

                def even():
                    p.lsh(5, 2, 1)              # (k >> 1) x 4
                    p.iop(5, 11, "+", 5)
                    p.seti(1, 5)
                    p.ldi(4, 0, 1)
                    p.fop(4, 4, "+", 4)
                p.ifz(5, "EQ", even)
            else:                               # level l-1's word, its sample bits
                p.lsh(5, 2, 2)
                p.iop(5, 11, "+", 5)
                p.seti(1, 5)
                p.ldi(4, 0, 1)
                p.iconst(12, 0xFFFF00)
                p.iop(4, 4, "AND", 12)
                q23(p, 4, 4)
            p.ldpost(5, 2)
            p.fop(4, 4, "*", 5)
            p.fop(9, 9, "+", 4)
        return lambda: p.loop(W["t"], 7, body)
    p.ld(3, G["l"])

    def src():
        p.ld(11, W["wb"])
        tap(True)()

    def lev():
        p.ld(11, W["fb"])
        tap(False)()
    p.ifz(3, "EQ", src, lev)
    p.fconst(12, 32768.0)
    p.fop(9, 9, "*", 12)
    p.fconst(12, 32767.0)
    p.fop(9, 9, "MIN", 12)
    p.fconst(12, -32768.0)
    p.fop(9, 9, "MAX", 12)
    p.trunc(9, 9)                               # the 16-bit sample
    p.iconst(12, 0xFFFF)
    p.iop(8, 9, "AND", 12)
    p.lsh(8, 8, 8)                              # as a level word
    p.ld(1, G["l"])
    p.ld(2, G["j"])
    p.ld(3, W["n2"])

    def main0():                                # level 0, word j
        p.lsh(4, 2, 2)
        p.ld(5, W["cb"])
        addr(p, 4, 4, 5)
        p.seti(1, 4)
        p.sti(0, 1, 8)
        _mirror(p, L, 4, 8, 6)

    def mainl():                                # level l, word j / 2, j even, l <= 8
        p.iconst(12, 1)
        p.iop(4, 2, "AND", 12)
        p.iconst(12, 9)

        def go():
            p.lsh(4, 2, 1)                      # (j / 2) x 4
            p.iconst(12, 2048)
            p.iop(5, 12, "-", 3)                # level l's offset: 2048 - N
            p.lsh(5, 5, 2)
            addr(p, 4, 4, 5)
            p.ld(5, W["cb"])
            addr(p, 4, 4, 5)
            p.seti(1, 4)
            p.sti(0, 1, 8)
            _mirror(p, L, 4, 8, 6)
        p.ifz(4, "EQ", lambda: p.if_(1, "LT", 12, go, kind="i"))

        def partner():                          # level l-2: words 2j, 2j+1, offset 2048 - 4N
            # .. and as one float: level l-1's partner j (offset 2048 - 2N) in L.DIGIF's second half
            p.lsh(4, 2, 2)
            p.lsh(5, 3, 1)
            p.iconst(12, 2048)
            p.iop(5, 12, "-", 5)
            p.lsh(5, 5, 2)
            addr(p, 4, 4, 5)
            p.ld(5, W["cb"])
            addr(p, 4, 4, 5)
            p.iconst(12, C.DIGIF_PARTNER)
            p.iop(4, 12, "+", 4)
            p.lsh(6, 9, 16)
            p.lsh(6, 6, -8)
            _mirror(p, L, 4, 6, 6)
            p.lsh(4, 2, 3)
            p.lsh(5, 3, 2)
            p.iconst(12, 2048)
            p.iop(5, 12, "-", 5)
            p.lsh(5, 5, 2)
            addr(p, 4, 4, 5)
            p.ld(5, W["cb"])
            addr(p, 4, 4, 5)
            p.seti(1, 4)
            p.iconst(12, -0x100)
            p.ldi(5, 0, 1)
            p.iop(5, 5, "AND", 12)
            p.lsh(6, 9, -8)
            p.iconst(12, 0xFF)
            p.iop(6, 6, "AND", 12)
            p.iop(5, 5, "OR", 6)
            p.sti(0, 1, 5)
            p.ipass(7, 4)
            _mirror(p, L, 4, 5, 6)
            p.seti(1, 7)
            p.iconst(12, -0x100)
            p.ldi(5, 1, 1)
            p.iop(5, 5, "AND", 12)
            p.iconst(12, 0xFF)
            p.iop(6, 9, "AND", 12)
            p.iop(5, 5, "OR", 6)
            p.sti(1, 1, 5)
            p.iconst(12, 4)
            p.iop(4, 12, "+", 7)
            _mirror(p, L, 4, 5, 6)
        p.iconst(12, 2)
        p.if_(1, "GE", 12, partner, kind="i")
    p.ifz(1, "EQ", main0, mainl)
    # j, l, w move on
    p.ld(2, G["j"])
    p.iconst(12, 1)
    p.iop(2, 12, "+", 2)
    p.ld(3, W["n2"])

    def wrap():
        p.iconst(2, 0)
        p.ld(1, G["l"])
        p.iconst(12, 1)
        p.iop(1, 12, "+", 1)
        p.iconst(12, 10)

        def nextwave():
            p.iconst(1, 0)
            p.ld(4, G["w"])
            p.iconst(12, 1)
            p.iop(4, 12, "+", 4)
            p.st(G["w"], 4)
        p.if_(1, "GE", 12, nextwave, kind="i")
        p.st(G["l"], 1)
    p.if_(2, "GE", 3, wrap, kind="i")
    p.st(G["j"], 2)


def build(p: Prog, L: C.Layout) -> None:
    """The Digibank stand-in, BUILD_PER_BLOCK outputs a call, once the tables are filled
    (dnfw.md.core.table_fill: C['fill'] = Z_N) and until L.DG w = 32 (then DENS and DDRW
    play). Clobbers R0-R13, I1, I2."""
    W = L.W

    def sane():
        """v0.98 (audit F15): the cursor lives in render scratch nothing clears at load, so on a unit it can start
        as power-on garbage (the runner's `garbage` part: all-ones built wave -1, below the table). Only
        0 <= w <= 32, 0 <= l <= 9, 0 <= j < 2048 and c in {0, 1} are a cursor; anything else restarts the build
        from (0, 0, 0, 0), the DPRO tables' copy included."""
        p.iconst(13, 0)

        def bad():
            p.iconst(13, 1)
        for name, hi in (("w", 32), ("l", 9), ("j", 2047), ("c", 1)):
            p.ld(1, L.DG[name])
            p.ifz(1, "LT", bad)
            p.iconst(12, hi)
            p.if_(1, "GT", 12, bad, kind="i")
        # v1.00 (audit F17): j is bounded by its own pass's length, N = 1024 >> max(l - 1, 0), not by 2047:
        # an in-range (31, 9, 2046, 1) wrote two words 4,076 past the bank and reported done
        p.ld(1, L.DG["l"])
        p.iconst(12, -1)
        p.iop(2, 12, "+", 1)
        p.iconst(12, 0)
        p.iop(2, 2, "MAX", 12)
        p.iconst(12, 0)
        p.iop(2, 12, "-", 2)
        p.iconst(3, 1024)
        p.float_(3, 3, 2)
        p.trunc(3, 3)                           # N (0 for a wild l, already bad)
        p.ld(1, L.DG["j"])
        p.if_(1, "GE", 3, bad, kind="i")

        def reset():
            p.iconst(1, 0)
            for name in ("w", "l", "j", "c"):
                p.st(L.DG[name], 1)
        p.ifz(13, "NE", reset)

    def go():
        sane()
        if L.DT_AT is not None:                 # v0.36: the DPRO tables to L2, once, first
            def copy():
                p.iconst(1, L.DT_FROM)
                p.seti(1, 1)
                p.iconst(1, L.DT_AT)
                p.seti(2, 1)

                def word():                      # (R0 is the loop's counter)
                    p.ldpost(3, 1)
                    p.stpost(2, 3)
                p.loop(W["osc"], L.DT_WORDS, word)
                if L.INTERP_L1 is not None:     # v1.14: the interpolator's (a, b) pairs split to L1
                    p.iconst(1, L.DT_FROM + 4 * _interp_first())
                    p.seti(1, 1)
                    p.iconst(1, L.INTERP_L1)
                    p.seti(2, 1)

                    def pair():
                        p.ldpost(3, 1)
                        p.ldpost(4, 1)
                        p.sti(C.INTERP_B_OFF // 4, 2, 4)
                        p.stpost(2, 3)
                    p.loop(W["osc"], C.INTERP_PAIRS, pair)
                p.iconst(1, 1)
                p.st(L.DG["c"], 1)
            p.ld(1, L.DG["c"])
            p.ifz(1, "EQ", copy)

        def one():
            p.ld(1, L.DG["w"])
            p.iconst(12, 32)
            p.if_(1, "LT", 12, lambda: _build_one(p, L), kind="i")
        p.loop(W["osc"], BUILD_PER_BLOCK, one)
    p.ld(1, L.md.C["fill"])
    p.iconst(12, K.Z_N)
    p.if_(1, "GE", 12, go, kind="i")


def ready(p: Prog, L: C.Layout, then) -> None:
    """then() once the stand-in is built; else 16 zeros at I4 (DENS/DDRW are silent till then)"""
    def zeros():
        p.fconst(1, 0.0)
        p.loop(L.W["j"], 16, lambda: p.stpost(4, 1))
    p.ld(1, L.DG["w"])
    p.iconst(12, 32)
    p.if_(1, "EQ", 12, then, zeros, kind="i")      # v0.98 (F15): exactly done; a garbage w past 32 is not


_REF = None


def digibank_reference(L: C.Layout | None = None) -> tuple[int, ...]:
    """The stand-in as the DSP builds it: `build` run in run mode until done (this is its
    definition; the golden runs and the bench load these words). 32 x 2048 24-bit words."""
    global _REF
    if _REF is None:
        import hashlib, os, pathlib, struct, tempfile
        from . import bench
        L = L or bench.layout()
        import inspect
        src = inspect.getsource(_build_one) + inspect.getsource(build) + inspect.getsource(q23)
        key = hashlib.sha256((src + repr(rom.table_words()) + repr(L.DIGI)).encode()).hexdigest()[:16]
        f = pathlib.Path(tempfile.gettempdir()) / f"dnfw_mnm_digibank_{key}.bin"
        if f.exists():
            _REF = struct.unpack(f"<{C.DIGI_WORDS}I", f.read_bytes())
            return _REF
        from ..perc.dsl import Mem
        tm = {}
        for k, v in enumerate(rom.table_words()):
            tm[L.tables + 4 * k] = bits(v * C.Q23)
        tm[L.md.C["fill"]] = K.Z_N
        mem = Mem(lambda a: tm.get(a, 0))
        p = Prog("run", mem=mem)
        while mem.get(L.DG["w"]) < 32:
            build(p, L)
        _REF = tuple(mem.get(L.DIGI + 4 * k) & 0xFFFFFF for k in range(C.DIGI_WORDS))
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(struct.pack(f"<{C.DIGI_WORDS}I", *_REF))
        os.replace(tmp, f)
    return _REF


def float_words(L: C.Layout) -> dict[int, int]:
    """L.DIGIF from the stand-in's words, by what they mean: each word a Q23 fraction; a level's sample's partner the two low
    bytes of the finer level's words 2j and 2j + 1, a Q15 fraction (level 0 has none: 0). `build` writes the same, word by
    word (the golden step holds it to this)"""
    ref, out = digibank_reference(L), {}

    def s(v, n):
        return v - (1 << n) if v >> (n - 1) else v
    for k, v in enumerate(ref):
        out[L.DIGIF + 4 * k] = bits(s(v, 24) / 8388608.0)
    for w in range(32):
        for l in range(1, 9):
            size = 1024 >> l
            at, fine = 2048 - 2 * size, 2048 - 4 * size
            for j in range(size):
                a, b = ref[2048 * w + fine + 2 * j], ref[2048 * w + fine + 2 * j + 1]
                out[L.DIGIF + C.DIGIF_PARTNER + 4 * (2048 * w + at + j)] = bits(s((a & 255) << 8 | b & 255, 16) / 32768.0)
    return out


def bench_words(L: C.Layout) -> dict[int, int]:
    """the bench's memory past the shipped tables: the stand-in, built (and its done word)"""
    out = {L.DIGI + 4 * k: v for k, v in enumerate(digibank_reference(L))}
    out.update(float_words(L))
    out[L.DG["w"]] = 32
    if L.DT_AT is not None or L.INTERP_L1 is not None:
        from ..perc.dsl import bits
        words = rom.table_words()
        k0 = (L.DT_FROM - L.tables) // 4
    if L.INTERP_L1 is not None:
        i0 = k0 + _interp_first()
        for j in range(C.INTERP_PAIRS):
            out[L.INTERP_L1 + 4 * j] = bits(words[i0 + 2 * j] * C.Q23)
            out[L.INTERP_L1 + C.INTERP_B_OFF + 4 * j] = bits(words[i0 + 2 * j + 1] * C.Q23)
    if L.DT_AT is not None:                    # v0.36: and the DPRO tables' copy in L2, as build() leaves it
        for j in range(L.DT_WORDS):
            out[L.DT_AT + 4 * j] = bits(words[k0 + j] * C.Q23)
        out[L.DG["c"]] = 1
    return out


def _interp_first() -> int:
    """the interpolator's first word among the DPRO tables (its offset in DP_TABLES, words)"""
    k = 0
    for name, n in C.DP_TABLES:
        if name == "interp":
            assert n == 2 * C.INTERP_PAIRS
            return k
        k += n
    raise AssertionError
