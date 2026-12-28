"""The Monomachine's polyphase IIR decimator (docs/mnm.md): 64 (DPRO) or 192 (SID) samples
in, 16 out, with five words of state. One copy, a leaf subroutine, for every machine.

Registers (the 56300's, as floats): a F1, b F2, x0 F3, y0 F4, y1 F5, x1 F11 (the input's
gain); the state x:$f0..$f4 in F6..F10. In: I5 the input (walked), I4 the output (walked),
I2 the state's five words, I1 the ten coefficients; the scratch words `inner` (10 minus the
inner loop's count: 8 for DPRO, 0 for SID) and `shift` (2^5, 2^6 or 2^7, the output's
ASL). The 56300's MACR rounding and the limiter's E-bit test are a clamp here (sat).
"""

from __future__ import annotations

from . import core as C
from ..perc.dsl import Prog

A, B, X0, Y0, Y1, X1 = 1, 2, 3, 4, 5, 11
XS = (6, 7, 8, 9, 10)


def _body(p: Prog, L: C.Layout) -> None:
    W = L.W

    class St:
        p5 = 0

    def coef(step):
        p.ldi(Y0, St.p5, 1)
        St.p5 = (St.p5 + step) % 10

    def mpy(d, neg=False):                     # d = -/+ y0 x0
        p.fop(d, Y0, "*", X0)
        if neg:
            p.fconst(13, 0.0)
            p.fop(d, 13, "-", d)

    def mac(d, neg=False):
        p.fop(13, Y0, "*", X0)
        p.fop(d, d, "-" if neg else "+", 13)

    def asl(d):
        p.fop(d, d, "+", d)

    def macr_in(d):                            # d += y1 x1
        p.fop(13, Y1, "*", X1)
        p.fop(d, d, "+", 13)

    def sat(x):                                # C.sat, TOP held in F15 (v0.42)
        p.fop(x, x, "MIN", 15)
        p.fconst(12, -1.0)
        p.fop(x, x, "MAX", 12)

    def lim_to(xk, s):                         # X[k] = lim(s)
        p.fpass(XS[xk], s)
        sat(XS[xk])

    for k in range(5):
        p.ldi(XS[k], k, 2)
    p.fconst(15, C.TOP)

    def one():
        St.p5 = 0
        ptr = {"p1": 0, "p2": 2, "p3": 4}
        # I1..I5
        p.fpass(X0, XS[0]); ptr["p1"] = 1; coef(2)
        mpy(A, True); p.fpass(X0, XS[1]); ptr["p1"] = 0; coef(2)
        mac(A, True); p.fpass(XS[0], X0); ptr["p1"] = 1; p.ldpost(Y1, 5)
        asl(A)
        macr_in(A); p.fpass(X0, XS[2]); ptr["p2"] = 3; coef(2)
        p5_at_inner = St.p5

        def inner():
            St.p5 = p5_at_inner
            # J1..J12 (pointers: p1 = 1, p2 = 3 on entry, as on exit)
            mpy(B, True); p.fpass(X0, XS[3]); coef(2)                # x:(r2)- : X[3], p2 -> 2
            mac(B, True); p.fpass(XS[2], X0)                          # x0 -> X[2], p2 -> 3
            asl(B); lim_to(1, A)                                      # a -> X[1], p1 -> 0
            macr_in(B); p.fpass(X0, XS[4]); coef(2)                   # x:(r3)
            p.fpass(14, B); mpy(B, True); lim_to(3, 14)               # old b -> X[3], p2 -> 2
            asl(B)
            macr_in(B); p.fpass(X0, XS[0]); coef(2)                   # x:(r1)+ : X[0], p1 -> 1
            mpy(A, True); p.fpass(X0, XS[1]); coef(2)                 # x:(r1)- : X[1], p1 -> 0
            mac(A, True); p.fpass(XS[0], X0); p.ldpost(Y1, 5)         # x0 -> X[0], p1 -> 1
            asl(A); lim_to(4, B)                                      # b -> X[4]
            macr_in(A); p.fpass(X0, XS[2]); coef(2)                   # x:(r2)+ : X[2], p2 -> 3
            assert St.p5 == (p5_at_inner + 10) % 10

        # v0.42: the inner rounds counted in R0 (10 - inner of them), not ten rounds of a
        # scratch count each testing it against `inner`: the same rounds, the same words
        p.ld(14, L.W["inner"])
        p.iconst(12, 10)
        p.iop(0, 12, "-", 14)
        p.ifz(0, "NE", lambda: p.loop_r(0, None, inner))
        St.p5 = p5_at_inner
        # K1..K29 (p1 = 1, p2 = 3)
        mpy(B, True); p.fpass(X0, XS[3]); coef(2)                     # p2 -> 2
        mac(B, True); p.fpass(XS[2], X0)                              # p2 -> 3
        asl(B); lim_to(1, A)                                          # p1 -> 0
        macr_in(B); p.fpass(X0, XS[4]); coef(2)
        p.fpass(14, B); mpy(B, True); lim_to(3, 14)                   # p2 -> 2
        asl(B)
        macr_in(B); p.fpass(X0, XS[0]); coef(1)                       # p1 -> 1
        mpy(A, True); lim_to(4, B); coef(1)
        mpy(B); p.fpass(X0, XS[1]); coef(1)                           # p1 -> 0
        mac(A, True); p.fpass(XS[0], X0); coef(1)                     # p1 -> 1
        asl(A); p.ldpost(Y1, 5)
        macr_in(A)
        mac(B); p.fpass(X0, XS[2]); coef(1)                           # p2 -> 3
        p.fpass(14, A); mpy(A, True); lim_to(1, 14); coef(1)          # p1 -> 0
        mac(B); p.fpass(X0, XS[3]); coef(1)                           # p2 -> 2
        mac(A, True); p.fpass(XS[2], X0); coef(1)                     # p2 -> 3
        asl(A)
        macr_in(A)
        mac(B); p.fpass(X0, XS[4]); coef(1)
        p.fpass(14, A); mpy(A, True); lim_to(3, 14); coef(1)          # p2 -> 2
        asl(A)
        macr_in(A)
        mac(B)
        p.ld(13, L.W["shift"])
        p.fop(B, B, "*", 13)
        lim_to(4, A)
        sat(B)
        p.stpost(4, B)
        assert St.p5 == 0, St.p5
    p.loop(W["n4"], 16, one, one=12)
    p.iconst(12, 0)
    p.st(W["n5"], 12)                          # (v0.41's inner count, 0 at the end)
    for k in range(5):
        p.sti(k, 2, XS[k])


# v1.21 (the budget): the decimator as what it computes, not step by step as the 56300 did it. For each input v:
#   g = v x1;  A = sat(g - 2 (c0 X0 + c2 X1));  B = sat(g - 2 (c4 X2 + c6 X3));  C = sat(g - 2 c8 X4)
#   X0, X1, X2, X3, X4 = X1, A, X3, B, C
# and before the last of an output's four inputs moves them, out = sat((c1 X0 + c3 X1 + c5 X2 + c7 X3 + c9 X4) shift).
# (traced from _body symbolically, 2026-12-28.) The doubled coefficients are exact, -(p) - q is -(p + q) exactly, and every
# sum keeps its order: the same words. X0/X1 and X2/X3 change places instead of being copied. FAST4 False: _body.
FAST4 = True


def _four(p: Prog, L: C.Layout) -> None:
    """Four inputs an output (WAVE's, and SID's: OS 4, `inner` 8). As _body: I5 the input, I4 the output, I2 the state,
    I1 the coefficients (words 0 and 2 are written over: the gain and the shift), F11 the gain, `shift`.
    F0-F3 X0..X3, F4-F7 2 c0, 2 c2, 2 c4, 2 c6, F9 X4, F13 2 c8, F14, F15 the limiter's bounds, R11 the count;
    F8, F10, F12 work. The input is read no further than its end."""
    for k, r in ((0, 4), (2, 5), (4, 6), (6, 7), (8, 13)):
        p.ldi(r, k, 1)
        p.fop(r, r, "+", r)
    p.sti(0, 1, 11)
    p.ld(12, L.W["shift"])
    p.sti(2, 1, 12)
    for k, r in enumerate((0, 1, 2, 3, 9)):
        p.ldi(r, k, 2)
    p.fconst(14, C.TOP)
    p.fconst(15, -1.0)

    def step(x0, x1, x2, x3, nxt):
        """one input: F10 the input, F12 the gain, F8 = 2 c0 X0 (made in the step before); NXT: the next one's loads, or
        the sum's first coefficient, stand beside the limiters"""
        p.fop(10, 10, "*", 12)                                      # g
        p.fop(12, x1, "*", 5)
        p.par(("fop", 8, x2, "*", 6), ("fop", 12, 8, "+", 12))
        p.par(("fop", 12, x3, "*", 7), ("fop", x0, 10, "-", 12))    # A, where X0 was
        p.fop(12, 8, "+", 12)
        p.fop(x2, 10, "-", 12)                                      # B, where X2 was
        p.fop(12, 9, "*", 13)
        p.par(("fop", 8, x1, "*", 4), ("fop", 9, 10, "-", 12))      # the next 2 c0 X0; C
        loads = {"in": (("ldpost", 10, 5), ("ldi", 12, 0, 1)), "sum": (("ldi", 12, 1, 1),), "": ()}[nxt]
        ops = [("fop", x0, x0, "MIN", 14), ("fop", x0, x0, "MAX", 15), ("fop", x2, x2, "MIN", 14),
               ("fop", x2, x2, "MAX", 15), ("fop", 9, 9, "MIN", 14), ("fop", 9, 9, "MAX", 15)]
        for k, o in enumerate(ops):
            p.par(o, loads[k]) if k < len(loads) else p.fop(*o[1:])

    p.fop(8, 0, "*", 4)

    def one():
        p.ldpost(10, 5)
        p.ldi(12, 0, 1)
        step(0, 1, 2, 3, "in")
        step(1, 0, 3, 2, "in")
        step(0, 1, 2, 3, "sum")
        # X0..X3 are F1, F0, F3, F2 here
        p.par(("fop", 10, 1, "*", 12), ("ldi", 12, 3, 1))
        for x, k in ((0, 5), (3, 7), (2, 9), (9, 2)):
            p.fop(12, x, "*", 12)
            p.par(("fop", 10, 10, "+", 12), ("ldi", 12, k, 1))
        p.fop(10, 10, "*", 12)
        p.fop(10, 10, "MIN", 14)
        p.fop(10, 10, "MAX", 15)
        p.stpost(4, 10)
        p.ldpost(10, 5)
        p.ldi(12, 0, 1)
        step(1, 0, 3, 2, "")
    p.loop_r(11, 16, one)
    for k, r in enumerate((0, 1, 2, 3, 9)):
        p.sti(k, 2, r)


def decimate4(p: Prog, L: C.Layout) -> None:
    """The same for `inner` 8 (four inputs an output). Clobbers R0-R15, I4, I5, `inner`'s coefficients at I1."""
    p.call("mnm_dec4", lambda: _four(p, L))


def decimate(p: Prog, L: C.Layout) -> None:
    """Run the decimator (I1, I2, I4, I5, `inner`, `shift` set). Clobbers R0-R15 (v0.42: R15 too), I1, I4, I5."""
    p.call("mnm_dec", lambda: _body(p, L))
