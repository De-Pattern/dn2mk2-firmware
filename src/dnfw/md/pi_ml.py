"""P-IML: the Machinedrum's mallet (a physical model; docs/md.md), from DSP2's P-IML and
its host scale function.

A block: the mallet's excitation (a ROM recording, read at a pitch-dependent rate with
linear interpolation) times HARD, through a one-pole lowpass, drives eight two-pole modes
(frequencies from PTCH and the TENS envelope, radii from DEC through the decay curve);
the modes are summed onto the excitation's first sample, under a per-block amplitude
envelope.

Exactness. Everything but the modes is the 56300's arithmetic on integer words, exactly:
`xmul` is a 24 x 24-bit product (or the sum of two) floored at bit s, from 12-bit halves
whose float products are exact; the lowpass (coefficient $7FFFAC, a 48-bit accumulator)
is integer arithmetic on its word and fraction. The coefficients that set each mode's
pole are exact words, so a mode rings at the Machinedrum's frequency. The modes' 48-bit
states are floats (Q23): their rounding is far below the 24-bit output.

Quirks kept: init sets word 3 (HARD) to 0 after the host's words, so the first note after
the machine is chosen is silent on the Machinedrum. Not kept on the DN2: the voice runs
this machine's init before the host's words (INIT_FIRST; every other machine's after, as
the MD does), so that note plays, as the MD's second would. The excitation's step 6 pass, as the firmware has it,
leaves only the block's first excited sample in the sum (its state words Y24, Y25 stay 0);
the three per-block decays at Y28..Y30 are never read and are left out.
"""

from __future__ import annotations

from . import core as K
from .core import inp, s, ss, w, ws
from .gnd import pitch_word
from ..perc.dsl import Prog, s32

Q = K.Q23
TBASE = 0x143F38                  # PIML_T's first word: the mode tables, then the excitation
EXC0 = 0x143F50 - TBASE           # where a note starts reading
EXC_END = 0x1449C9 - TBASE        # where the stored pointer stops
Y8_LP = 0x7FFFAC                  # the lowpass coefficient (init): 1 - 84 / 2^23
Y9 = 0x7FDF3B                     # the decay index's scale (init)
MAXW, MINW = 0x7FFFFF, -0x800000


# -- exact integer helpers (shared with pi_ma) ------------------------------------------------
XMUL = True


def _xmul_body(p: Prog, sh: int, two: bool, rne: bool) -> None:
    """R2 = floor((R4 R5 [+ R6 R7] + R3) / 2^sh) (signed 24-bit words; |R3| < 2^25), or
    with RNE the 56300's convergent rounding of it (R3 = 2^(sh-1)). Clobbers R0, R1,
    R8-R15.

    2026-12-19 (fresh-eyes, the budget), XMUL: on the SHARC's fixed-point multiplier, as VO-6's series resonator
    (vo6._ser_body) and TRX-CP's filters: a product p of two words as hi = floor(p / 2^19) ((a << 6) (b << 6),
    SSF) and lo = p mod 2^19 (SSI, masked); with H, L their sums, floor((S + K) / 2^sh) =
    floor((H + floor((L + K) / 2^19)) / 2^(sh - 19)), and a tie is both remainders zero. The operands here reach
    2^24 (measured: R5 = 2^24 exactly, R4 2^23.58 in PI-ML), so each is shifted 6, good for |word| < 2^25, twice
    the widest seen; the model asserts it, and that the sum of products stays under 2^49. The same words bit for
    bit (scripts/fresh_hash.py), 9 instructions where the split float products took 27. XMUL = False: the old."""
    if XMUL:
        assert sh >= 19
        if p.run:
            for r in (4, 5) + ((6, 7) if two else ()):
                assert abs(s32(p.r[r])) < 1 << 25, "xmul: a word of 2^25 or more"
            assert abs(s32(p.r[3])) < 1 << 26
            assert abs(s32(p.r[4]) * s32(p.r[5])) + (abs(s32(p.r[6]) * s32(p.r[7])) if two else 0) < 1 << 49
        p.lsh(8, 4, 6)
        p.lsh(9, 5, 6)
        p.mul_ssf(10, 8, 9)                   # H
        p.mul_ssi(11, 4, 5)
        p.iconst(12, 0x7FFFF)
        p.iop(11, 11, "AND", 12)              # L
        if two:
            p.lsh(8, 6, 6)
            p.lsh(9, 7, 6)
            p.mul_ssf(13, 8, 9)
            p.iop(10, 10, "+", 13)
            p.mul_ssi(13, 6, 7)
            p.iop(13, 13, "AND", 12)
            p.iop(11, 11, "+", 13)
        p.iop(11, 11, "+", 3)                 # L + K
        if rne:
            p.iop(15, 11, "AND", 12)
        p.ash(14, 11, -19)
        p.iop(14, 10, "+", 14)                # u = H + floor((L + K) / 2^19)
        if sh > 19:
            p.ash(2, 14, -(sh - 19))
        else:
            p.ipass(2, 14)
        if rne:
            p.iconst(12, (1 << (sh - 19)) - 1)
            p.iop(14, 14, "AND", 12)
            p.iop(14, 14, "OR", 15)
            p.ifz(14, "EQ", lambda: (p.iconst(12, -2), p.iop(2, 2, "AND", 12)))
        return

    def split(x, lo, hi):
        p.iconst(12, 4095)
        p.iop(lo, x, "AND", 12)
        p.ash(hi, x, -12)

    def floats():
        p.iconst(12, 0)
        for r in (0, 1, 8, 9):
            p.float_(r, r, 12)
    split(4, 0, 1)                            # al, ah
    split(5, 8, 9)                            # bl, bh
    floats()
    p.fop(10, 1, "*", 9)                      # ah bh (|.| <= 2^24: exact)
    p.trunc(10, 10)
    p.fop(11, 1, "*", 8)                      # ah bl
    p.trunc(11, 11)
    p.fop(13, 0, "*", 9)                      # al bh
    p.trunc(13, 13)
    p.iop(11, 11, "+", 13)                    # m
    p.fop(13, 0, "*", 8)                      # al bl
    p.trunc(13, 13)
    p.iop(13, 13, "+", 3)                     # n (+ K)
    if two:
        split(6, 0, 1)
        split(7, 8, 9)
        floats()
        for a, b, acc in ((1, 9, 10), (1, 8, 11), (0, 9, 11), (0, 8, 13)):
            p.fop(14, a, "*", b)
            p.trunc(14, 14)
            p.iop(acc, acc, "+", 14)
    if rne:
        p.iconst(12, 4095)
        p.iop(15, 13, "AND", 12)
    p.ash(14, 13, -12)
    p.iop(14, 11, "+", 14)                    # t = m + (n >> 12)
    p.ash(11, 14, -(sh - 12))
    p.lsh(10, 10, 24 - sh)
    p.iop(2, 10, "+", 11)
    if rne:                                   # a tie (the bits below are exactly a half): even
        p.iconst(12, (1 << (sh - 12)) - 1)
        p.iop(14, 14, "AND", 12)
        p.iop(14, 14, "OR", 15)
        p.ifz(14, "EQ", lambda: (p.iconst(12, -2), p.iop(2, 2, "AND", 12)))


def xmul(p: Prog, sh: int = 23, two: bool = False, rne: bool = False) -> None:
    """R2 = _xmul_body(...) through one shared copy (a leaf subroutine). Clobbers R0, R1,
    R2, R8-R15, I12; keeps R3-R7."""
    name = f"pi_x{sh}{'d' if two else ''}{'r' if rne else ''}"
    p.call(name, lambda: _xmul_body(p, sh, two, rne))


def mulw(p: Prog, d: int, a: int, b: int, sh: int = 23, t: int = 14, u: int = 15) -> None:
    """v1.18 (the budget): Rd = floor(Ra Rb / 2^SH), three instructions: the fixed-point multiplier keeps floor(x y / 2^31), and
    x y is shifted up by the 31 - SH bits left over, six in Ra (|Ra| < 2^25), the rest in Rb. xmul's words where its R3 is 0.
    Clobbers Rt, Ru."""
    if p.run:
        assert abs(s32(p.r[a])) < 1 << 25 and abs(s32(p.r[b])) < 1 << (6 + sh - 23 + 23), "mulw: a word too large"
    p.lsh(t, a, 6)
    p.lsh(u, b, 25 - sh)
    p.mul_ssf(d, t, u)


def clamp(p: Prog, r: int, lo: int = MINW, hi: int = MAXW) -> None:
    """Rr = the 56300 limiter on an integer word. Clobbers R12."""
    p.iconst(12, hi)
    p.iop(r, r, "MIN", 12)
    p.iconst(12, lo)
    p.iop(r, r, "MAX", 12)


def to_word(p: Prog, d: int, a: int) -> None:
    """Rd = the Q23 float Fa as its integer word. Clobbers R12."""
    K.mul_k(p, d, a, 2.0 ** 23)
    p.trunc(d, d)


def floor23(p: Prog, d: int, a: int, t: int, u: int) -> None:
    """Fd = Fa floored to the Q23 grid (either sign). Clobbers R12, Rt, Ru (d may be a)."""
    K.mul_k(p, u, a, 2.0 ** 23)
    p.trunc(t, u)
    p.iconst(12, 0)
    p.float_(d, t, 12)
    p.if_(d, "GT", u, lambda: (p.iconst(12, -1), p.iop(t, 12, "+", t)))
    p.iconst(12, -23)
    p.float_(d, t, 12)


# =====================================================================================
class PIML:
    """P-IML (md_models-style integer model in ../md163/research/emu56k: PI_NOTES.md).
    Words (integers, 24-bit): W1 pitch, W2 the amplitude's decay a block, W3 = W7 HARD,
    W4 DEC << 9, W5 TENS depth, W6 TENS decay a block.
    State: the excitation pointer (word, fraction), the TENS envelope, the lowpass's word,
    the amplitude envelope (ints); per-block temps; the modes' (a, x1) and (k2, k1, g);
    the block's lowpassed excitation."""
    NAME, ID = "PI-ML", 67
    # v0.24: the voice runs this machine's init before its host words (the others' after,
    # as the Machinedrum does): the MD's own order leaves its first note silent (HARD 0)
    INIT_FIRST = True
    PNAMES = ("PTCH", "DEC", "HARD", "TENS", "-", "-", "-", "-")
    PI, PF, TENV, LP, AMP, XI, XF, FE, LPF, H0, CS, E8, CC, AW = range(14)
    MODE = 16                      # 8 x (a, x1, k2, k1, g), floats: a and x1 in 24-bit words' units (v1.18), the rest as they multiply
    STEP = 5
    LPB = 56                       # 32 floats

    @staticmethod
    def host(p: Prog, L: K.Layout) -> None:
        inp(p, 0, 0)                                    # PTCH
        p.lsh(0, 0, -6)
        pitch_word(p, L, 4, 0, 10)
        p.trunc(4, 4)
        p.iconst(12, -1000)
        p.iop(4, 12, "+", 4)
        ws(p, 1, 4)
        inp(p, 0, 1)                                    # DEC
        p.lsh(1, 0, -7)
        p.iconst(12, 280)
        p.iop(1, 12, "+", 1)
        K.table_f(p, L, 4, "hostQ", 1)
        to_word(p, 4, 4)
        ws(p, 2, 4)
        p.lsh(4, 0, 9)
        ws(p, 4, 4)
        inp(p, 0, 2)                                    # HARD: in 400 + 1000000
        p.iconst(12, 0)
        p.float_(4, 0, 12)
        K.mul_k(p, 4, 4, 400.0)
        K.add_k(p, 4, 4, 1000000.0)
        p.trunc(4, 4)
        ws(p, 3, 4)
        ws(p, 7, 4)
        inp(p, 0, 3)                                    # TENS

        def low():
            p.lsh(4, 0, 9)
            ws(p, 5, 4)
            p.iconst(1, 300)
            K.table_f(p, L, 4, "hostQ", 1)
            to_word(p, 4, 4)
            ws(p, 6, 4)

        def high():
            p.iconst(4, 0x400200)
            ws(p, 5, 4)
            p.iconst(12, -8192)
            p.iop(1, 12, "+", 0)
            p.lsh(1, 1, -7)
            p.iconst(12, 300)
            p.iop(1, 12, "+", 1)
            K.table_f(p, L, 4, "hostQ", 1)
            to_word(p, 4, 4)
            ws(p, 6, 4)
        p.iconst(12, 8191)
        p.if_(0, "LE", 12, low, high, kind="i")

    @staticmethod
    def init(p: Prog, L: K.Layout) -> None:
        M = PIML
        p.iconst(0, 0)
        ws(p, 3, 0)                                     # HARD = 0 (the firmware's quirk)
        ss(p, M.LP, 0)
        for k in range(8):
            ss(p, M.MODE + M.STEP * k, 0)
            ss(p, M.MODE + M.STEP * k + 1, 0)

    @staticmethod
    def trig(p: Prog, L: K.Layout) -> None:
        M = PIML
        p.iconst(0, EXC0)
        ss(p, M.PI, 0)
        p.iconst(0, 0)
        ss(p, M.PF, 0)
        p.iconst(0, 0x7FFFAC)
        ss(p, M.TENV, 0)
        ss(p, M.AMP, 0)

    @staticmethod
    def render(p: Prog, L: K.Layout) -> None:
        """v1.18 (the budget): the same words as v1.17's (scripts/md_identity.py), from one copy of the eight modes' code, the floored
        products on the core's multiplier (mulw) and the modes in 24-bit words' units: no scaling to and from Q23 in the loops."""
        M, C = PIML, L.C
        T = L.T["PIML_T"]
        # -- the block's increment and frequency scale (TENS's envelope) ------------------
        s(p, 7, M.TENV)
        w(p, 4, 6)
        mulw(p, 2, 4, 7)                                # env *= W6
        ss(p, M.TENV, 2)
        w(p, 4, 5)
        mulw(p, 2, 4, 7)
        p.iconst(12, 0x400000)
        p.iop(5, 12, "+", 2)
        clamp(p, 5)                                     # y0 = 0.5 + W5 env
        w(p, 4, 1)
        mulw(p, 2, 4, 5, 20)                            # X = W1 y0 >> 20 (48-bit increment)
        p.lsh(9, 2, -24)                                # its word (R9)
        p.iconst(12, 0xFFFFFF)
        p.iop(8, 2, "AND", 12)                          # its fraction (R8)
        p.lsh(0, 2, -2)
        clamp(p, 0)
        ss(p, M.FE, 0)                                  # Y:$FE
        # -- the excitation: read, HARD, lowpass ------------------------------------------
        # R0 the pointer's fraction, R1 its word, R2 the lowpass's word S, R3 its fraction F / 8 (F starts a block at 0 and its low
        # three bits never change), R6 HARD x 8, R7 the count, R8 and R9 the increment
        p.ld(0, C["mdb"])
        p.iconst(12, 4 * (K.S0 + M.LPB))
        p.iop(0, 12, "+", 0)
        p.seti(5, 0)
        s(p, 0, M.PF)
        s(p, 1, M.PI)
        s(p, 2, M.LP)
        p.iconst(3, 0)
        w(p, 6, 3)
        p.lsh(6, 6, 3)

        def sample(first: bool):
            p.iop(10, 8, "+", 0)
            p.lsh(11, 10, -24)                          # the carry
            p.iop(11, 11, "+", 9)
            p.iop(1, 11, "+", 1)
            p.iconst(12, 0xFFFFFF)
            p.iop(0, 10, "AND", 12)                     # f
            p.lsh(13, 1, 2)
            p.iconst(12, T)
            p.iop(13, 12, "+", 13)
            p.seti(1, 13)
            p.iconst(12, 23)
            p.ldi(4, 0, 1)
            p.ldi(5, 1, 1)
            p.fix_by(4, 4, 12)                          # T0 (the table holds whole words)
            p.fix_by(5, 5, 12)                          # T1
            p.iop(13, 5, "-", 4)                        # D = T1 - T0
            p.mul_ssi(10, 13, 0)
            p.iconst(12, 0x7FFFFF)
            p.iop(10, 10, "AND", 12)                    # D f's low bits
            mulw(p, 13, 13, 0)                          # and floor(D f / 2^23)
            p.iop(10, 10, "-", 4)
            p.ash(10, 10, -23)
            p.iop(13, 13, "+", 10)
            p.iop(13, 13, "+", 4)
            p.iop(13, 13, "+", 4)                       # V = 2 T0 + (D f - T0) >> 23
            clamp(p, 13)
            p.lsh(13, 13, 6)
            p.mul_ssf(13, 13, 6)                        # H = sat(V HARD >> 22)
            clamp(p, 13)
            if first:
                ss(p, M.H0, 13)
            # the lowpass, exactly: A = S 2^24 + F; A += 2 Y8 (H - S)
            p.float0(4, 2)
            p.stpost(5, 4)                              # the output: S before the sample
            p.iop(10, 13, "-", 2)
            p.iconst(12, 21)
            p.mul_ssi(10, 10, 12)
            p.iop(11, 3, "-", 10)                       # t = F / 8 - 21 (H - S)
            p.ash(10, 11, -21)
            p.iop(2, 13, "+", 10)                       # S = H + (t >> 21)
            p.iconst(12, 0x1FFFFF)
            p.iop(3, 11, "AND", 12)
        sample(True)
        p.loop_r(7, 31, lambda: sample(False))
        ss(p, M.LP, 2)
        p.iconst(12, EXC_END)                           # the stored pointer stops at $1449C9
        p.if_(1, "GE", 12, lambda: (p.iconst(1, EXC_END), p.iconst(0, 0)), kind="i")
        ss(p, M.PI, 1)
        ss(p, M.PF, 0)

        # -- the modes' coefficients ------------------------------------------------------
        # I5 the tables (T38, and T40 and T48 8 and 16 words on), I2 the mode. In R0, R1, R3: the frequency, DEC and HARD x 4
        p.iconst(0, T)
        p.seti(5, 0)
        p.ld(0, C["mdb"])
        p.iconst(12, 4 * (K.S0 + M.MODE))
        p.iop(0, 12, "+", 0)
        ss(p, M.CS, 0)
        s(p, 0, M.FE)
        p.lsh(0, 0, 2)
        w(p, 1, 4)
        p.lsh(1, 1, 2)
        w(p, 3, 7)
        p.lsh(3, 3, 2)

        def coef():
            s(p, 8, M.CS)
            p.seti(2, 8)
            p.iconst(12, 4 * M.STEP)
            p.iop(8, 8, "+", 12)
            ss(p, M.CS, 8)
            p.iconst(13, 0x7FFFFF)                      # the products' low bits
            p.ldpost(4, 5)
            p.ldi(5, 7, 5)
            p.ldi(6, 15, 5)
            p.iconst(12, 29)                            # a whole word x 64
            p.fix_by(4, 4, 12)
            p.fix_by(5, 5, 12)
            p.fix_by(6, 6, 12)
            p.mul_ssf(4, 4, 0)                          # w = T38 fe
            p.mul_ssf(5, 5, 1)                          # e0 = T40 DEC
            p.mul_ssf(6, 6, 3)                          # e8 = T48 HARD
            # cs = 1 - w^2 + w^4 / 6
            p.iconst(12, 0)
            p.iop(8, 12, "-", 4)                        # -w
            p.mul_ssi(9, 8, 4)
            p.iop(9, 9, "AND", 13)                      # -w^2's low bits
            mulw(p, 10, 8, 4)                           # y1 = floor(-w^2)
            p.lsh(14, 10, 6)
            p.iconst(15, 0x155555 << 2)
            p.mul_ssf(11, 14, 15)                       # y1b = y1 / 6
            p.mul_ssi(8, 11, 10)
            p.iop(8, 8, "AND", 13)
            p.iop(8, 8, "+", 9)
            p.lsh(8, 8, -23)
            mulw(p, 11, 11, 10)
            p.iop(8, 8, "+", 11)
            p.iop(8, 8, "+", 10)                        # y1b y1 - w^2
            p.iconst(12, MAXW)
            p.iop(8, 8, "+", 12)
            clamp(p, 8)                                 # cs
            # c, from the decay's curve
            p.lsh(14, 5, 6)
            p.iconst(15, Y9 << 2)
            p.mul_ssf(5, 14, 15)
            clamp(p, 5, 0, 511)
            p.lsh(12, 5, 2)
            p.iconst(14, L.T["PI_CURVE_142949"])
            p.iop(14, 14, "+", 12)
            p.seti(1, 14)
            p.ldi(5, 0, 1)
            p.iconst(12, 23)
            p.fix_by(5, 5, 12)                          # c
            # k1 = 2 c cs - 1, k2 = -c^2, g = 2 e8 (2 c cs - 1 - c^2)
            p.lsh(8, 8, 1)
            p.mul_ssi(9, 5, 8)
            p.iop(9, 9, "AND", 13)                      # 2 c cs's low bits
            mulw(p, 10, 5, 8)                           # and its word
            p.iconst(12, 0)
            p.iop(8, 12, "-", 5)
            p.mul_ssi(11, 8, 5)
            p.iop(11, 11, "AND", 13)
            mulw(p, 8, 8, 5)                            # -c^2's
            p.iop(9, 9, "+", 11)
            p.lsh(9, 9, -23)
            p.iop(9, 9, "+", 10)
            p.iop(9, 9, "+", 8)
            p.iconst(12, MINW)
            p.iop(9, 9, "+", 12)
            p.iop(10, 10, "+", 12)
            clamp(p, 9)
            clamp(p, 10)
            clamp(p, 8)
            mulw(p, 9, 6, 9, 22)
            clamp(p, 9)
            p.iconst(12, -23)
            p.float_(8, 8, 12)
            p.float_(10, 10, 12)
            p.float_(9, 9, 12)
            p.sti(2, 2, 8)                              # k2
            p.sti(3, 2, 10)                             # k1
            p.sti(4, 2, 9)                              # g
        p.loop_r(7, 8, coef)

        # -- the sum: the excitation's first sample, then each mode on top ---------------
        p.ld(0, C["mdb"])
        p.iconst(12, 4 * K.OUT0)
        p.iop(0, 12, "+", 0)
        p.seti(2, 0)
        s(p, 1, M.H0)
        p.float0(1, 1)
        p.stpost(2, 1)
        p.fconst(1, 0.0)
        p.loop_r(7, 31, lambda: p.stpost(2, 1))
        p.ld(0, C["mdb"])
        p.iconst(12, 4 * (K.S0 + M.MODE))
        p.iop(0, 12, "+", 0)
        p.seti(1, 0)
        p.fconst(7, 1.0)
        p.fconst(14, float(MAXW))
        p.fconst(15, float(MINW))

        def one(u: int, v: int):
            """a sample: Fu the sum's word two samples ago, Fv the last one's; the new one in Fu"""
            p.par(("fop", 12, u, "*", 4), ("ldpost", 2, 5))
            p.par(("fop", 12, v, "*", 5), ("fop", 8, 8, "+", 12), ("ldpost", 9, 2))
            p.par(("fop", 12, 2, "*", 6), ("fop", 8, 8, "+", 12))
            p.fop(8, 8, "+", 12)
            p.trunc(11, 8)
            p.float0(10, 11)
            p.if_fop(10, "GT", 8, 10, 10, "-", 7)       # the word, floored, before the limiter
            p.fop(9, 9, "+", 10)
            p.fop(9, 9, "MIN", 14)
            p.fop(9, 9, "MAX", 15)
            p.sti(-1, 2, 9)
            p.fop(u, 10, "MIN", 14)                     # and through it
            p.fop(u, u, "MAX", 15)

        def mode():
            p.ld(0, C["mdb"])
            p.iconst(12, 4 * (K.S0 + M.LPB))
            p.iop(1, 12, "+", 0)
            p.seti(5, 1)
            p.iconst(12, 4 * K.OUT0)
            p.iop(1, 12, "+", 0)
            p.seti(2, 1)
            p.ldpost(8, 1)                              # a
            p.ldpost(0, 1)                              # x1, the word before
            p.ldpost(4, 1)
            p.ldpost(5, 1)
            p.ldpost(6, 1)
            p.trunc(11, 8)
            p.float0(10, 11)
            p.if_fop(10, "GT", 8, 10, 10, "-", 7)
            p.fop(1, 10, "MIN", 14)                     # a's word (stored limited)
            p.fop(1, 1, "MAX", 15)
            p.loop_r(3, 16, lambda: (one(0, 1), one(1, 0)))
            # stored as the firmware stores it: A1 through the limiter, A0 as it is
            p.fop(8, 8, "-", 10)
            p.fop(8, 1, "+", 8)
            p.sti(-5, 1, 8)
            p.sti(-4, 1, 0)
        p.loop(C["n2"], 8, mode)

        # -- the amplitude: floor(env / 2), env *= W2 a block -------------------------------
        s(p, 5, M.AMP)
        w(p, 4, 2)
        mulw(p, 2, 4, 5)
        ss(p, M.AMP, 2)
        p.lsh(5, 5, -1)
        p.iconst(12, -23)
        p.float_(5, 5, 12)
        p.ld(0, C["mdb"])
        p.iconst(12, 4 * K.OUT0)
        p.iop(1, 12, "+", 0)
        p.seti(2, 1)
        p.fconst(4, 2.0 ** -23)
        p.fconst(7, 1.0)

        def out():
            p.ldi(6, 0, 2)
            p.fop(6, 6, "*", 5)
            p.trunc(11, 6)
            p.float0(10, 11)
            p.if_fop(10, "GT", 6, 10, 10, "-", 7)
            p.fop(6, 10, "*", 4)
            p.stpost(2, 6)
        p.loop_r(3, 32, out)


MACHINES = (PIML,)
