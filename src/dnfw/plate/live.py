"""The master plate reverb (v0.91): Dattorro's plate (a figure-eight tank, stereo out) in the stock
reverb's place on the FX block, on the SHARC's arithmetic (docs/plate-reverb.md).

Only the stock reverb's core is replaced: the stock input stage (sends, the input HPF and LPF) still
makes the 32 mono samples the core reads, and the stock mix stage (MIX VOL, routing) still takes the 64
it writes. The page and its records are stock's. The core's controls are the frame's reverb words:

- PRE: the pre-delay, 0..0.3 s.
- DEC: the tank's decay, from a short room to a long plate.
- FREQ, GAIN (the stock "feedback shelving"): a high shelf in the tank's loop. FREQ is the shelf's
  corner (500 Hz .. 19 kHz), GAIN how much of the band above it stays (0: all of it damped; 127: none).

Always on, stereo (Dattorro's Table 2: the first seven taps the left, the last seven the right), one
instance. Float32 after every operation; no tanh, pow or division. The DSP program
(csrc/waverider/sharc/plate.asm) is held to this bit for bit (test/test_plate_program.py).
"""
from __future__ import annotations

import numpy as np

F = np.float32
LOG2E = F(1.44269504088896)
TWO_PI = F(6.28318530717958647692)


def floorf(x):
    t = F(int(np.int32(np.trunc(x)))) if abs(float(x)) < 2.1e9 else F(np.trunc(x))
    return F(t - F(1.0)) if t > x else t



def exp2f(x):
    x = F(x)
    if x < F(-126.0):
        return F(0.0)
    if x > F(127.0):
        x = F(127.0)
    n = floorf(x)
    f = F(x - n)
    p = F(0.000218775048)
    p = F(F(p * f) + F(0.00123878215))
    p = F(F(p * f) + F(0.00968458045))
    p = F(F(p * f) + F(0.0554804263))
    p = F(F(p * f) + F(0.240230502))
    p = F(F(p * f) + F(0.693146929))
    p = F(F(p * f) + F(1.0))
    s = np.array([(int(n) + 127) << 23], dtype=np.uint32).view(np.float32)[0]
    return F(p * s)



def expf(x):
    return exp2f(F(F(x) * LOG2E))



def _sin_half(x):
    x2 = F(x * x)
    p = F(-2.50521084e-8)
    p = F(F(p * x2) + F(2.75573192e-6))
    p = F(F(p * x2) - F(1.98412698e-4))
    p = F(F(p * x2) + F(8.33333333e-3))
    p = F(F(p * x2) - F(1.66666667e-1))
    return F(x + F(F(x * x2) * p))



def _sin_r(r):
    r = F(r)
    if r > F(0.25):
        r = F(F(0.5) - r)
    elif r < F(-0.25):
        r = F(F(-0.5) - r)
    return _sin_half(F(r * TWO_PI))



def sin_turns(ph):
    return _sin_r(F(ph - floorf(F(ph + F(0.5)))))




FS = 48000
SUB = 32
INV_T = F(F(1.0) / F(32512.0))        # a frame word: 0x7f00 is 1.0
IN_MAX = F(64.0)
WMASK = 0xFFFFFF
CHUNK = 4096                          # words cleared a block while a fresh instance starts (silent): 17 blocks, the last one
                                      # 2,048 words past TOTAL, inside dsp.PLATE_DDR_END (F96). 4,224 (16 blocks) was tried:
                                      # 1,664 cycles more after our voices, and LIMIT that much lower (F79's scene failed)
KR = F(F(48000.0) / F(29761.0))      # Dattorro's lengths are at 29,761 Hz

# the lines: the plate's tank and input allpasses, and the pre-delay (0.3 s: 14,400 samples)
# the lines: (name, Dattorro's length, size: a power of two above its longest use)
TANK = (("a_ap", 672, 2048), ("a_d1", 4453, 8192), ("a_ap2", 1800, 4096), ("a_d2", 3720, 8192),
        ("b_ap", 908, 2048), ("b_d1", 4217, 8192), ("b_ap2", 2656, 8192), ("b_d2", 3163, 8192))
IN_AP = (("i0", 142, 256), ("i1", 107, 256), ("i2", 379, 1024), ("i3", 277, 512))
PRE = ("pre", 0, 16384)
LINES = TANK + IN_AP + (PRE,)
OFF = {}
_at = 0
for _n, _l, _s in LINES:
    OFF[_n] = _at
    _at += _s
TOTAL = _at
SIZE = {n: s for n, _l, s in LINES}
LEN = {n: int(np.trunc(F(F(l) * KR))) for n, l, _s in TANK + IN_AP}
# Dattorro's Table 2: (line, tap, sign), the first seven the left, the last seven the right
TAPS = (("b_d1", 266, 1), ("b_d1", 2974, 1), ("b_ap2", 1913, -1), ("b_d2", 1996, 1),
        ("a_d1", 1990, -1), ("a_ap2", 187, -1), ("a_d2", 1066, -1),
        ("a_d1", 353, 1), ("a_d1", 3627, 1), ("a_ap2", 1228, -1), ("a_d2", 2673, 1),
        ("b_d1", 2111, -1), ("b_ap2", 335, -1), ("b_d2", 121, -1))
TAPK = tuple(int(np.trunc(F(F(t) * KR))) for _l, t, _s in TAPS)
EXC = F(F(16.0) * KR)                 # Table 1's excursion
LFO_INC = F(F(1.0) * F(F(SUB) / F(FS)))   # 1 Hz, a block's step (turns)
PRED_K = F(F(0.3) * F(48000.0))
OUT_K = F(0.6)                        # Dattorro's output gain, a side
INV_SUB = F(F(1.0) / F(32.0))
HMAX = F(F(0.45) * F(48000.0))
TWOPI_FS = F(F(6.28318530717958647692) * F(F(1.0) / F(48000.0)))
GI1, GI2 = F(0.75), F(0.625)
GD1 = F(-0.7)
# the tank's decay: gdec = min(0.1 + GDEC_SPAN (1 - (1 - DEC)^2), GDEC_MAX); measured (a noise burst, the time
# to fall 60 dB): DEC 127 31.6 s, DEC 96 12.4 s, DEC 64 4.05 s
GDEC_SPAN = F(0.87)
GDEC_MAX = F(0.97)


def onepole(hz):
    hz = F(hz)
    if hz > HMAX:
        hz = HMAX
    return F(F(1.0) - expf(F(F(0.0) - F(TWOPI_FS * hz))))


def trunc(x) -> int:
    return int(np.trunc(np.float32(x)))


def controls(pre: int, dec: int, freq: int, gain: int) -> dict:
    """the frame's four words (0..0x7f00) -> the block's settings, in the program's order"""
    p = F(F(pre) * INV_T)
    d = F(F(dec) * INV_T)
    fq = F(F(freq) * INV_T)
    g = F(F(gain) * INV_T)
    u = F(F(1.0) - d)
    gdec = F(min(F(F(0.1) + F(GDEC_SPAN * F(F(1.0) - F(u * u)))), GDEC_MAX))
    return {"pred": trunc(F(p * PRED_K)), "gdec": gdec,
            "gd2": F(min(max(F(gdec + F(0.15)), F(0.25)), F(0.5))),
            "c_sh": onepole(F(F(500.0) * exp2f(F(fq * F(5.25))))), "g_sh": g}


class Verb:
    """the one instance"""

    def __init__(self):
        self.buf = np.zeros(TOTAL, np.float32)
        self.clr = 0                      # a fresh instance clears its lines first
        self.w = 0
        self.ph = F(0.0)
        self.shA = self.shB = F(0.0)
        self.endA = self.endB = F(0.0)

    def rd(self, line: str, d: int) -> np.float32:
        return self.buf[OFF[line] + ((self.w - d) & (SIZE[line] - 1))]

    def wr(self, line: str, v) -> None:
        self.buf[OFF[line] + (self.w & (SIZE[line] - 1))] = v

    def ap(self, line: str, x, d: int, g):
        z = self.rd(line, d)
        v = F(x - F(g * z))
        self.wr(line, v)
        return F(z + F(g * v))

    def apf(self, line: str, x, d, g):
        di = trunc(d)
        fr = F(d - F(di))
        b0 = self.rd(line, di)
        b1 = self.rd(line, di + 1)
        z = F(b0 + F(F(b1 - b0) * fr))
        v = F(x - F(g * z))
        self.wr(line, v)
        return F(z + F(g * v))

    def block(self, words: tuple[int, int, int, int], x_in: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """WORDS: the frame's PRE, DEC, FREQ, GAIN; X_IN the 32 input samples -> (left, right)"""
        if self.clr < TOTAL:
            self.buf[self.clr:self.clr + CHUNK] = 0.0
            self.clr += CHUNK
            return np.zeros(SUB, np.float32), np.zeros(SUB, np.float32)
        c = controls(*words)
        gdec, gd2, c_sh, g_sh, pred = c["gdec"], c["gd2"], c["c_sh"], c["g_sh"], c["pred"]
        ph0 = self.ph
        ph1 = F(ph0 + LFO_INC)
        if ph1 >= F(1.0):
            ph1 = F(ph1 - F(1.0))
        ma = F(EXC * F(F(1.0) + sin_turns(ph0)))
        mb = F(EXC * F(F(1.0) + sin_turns(F(ph0 + F(0.25)))))
        dma = F(F(F(EXC * F(F(1.0) + sin_turns(ph1))) - ma) * INV_SUB)
        dmb = F(F(F(EXC * F(F(1.0) + sin_turns(F(ph1 + F(0.25))))) - mb) * INV_SUB)
        fa = F(LEN["a_ap"])
        fb = F(LEN["b_ap"])
        L = np.zeros(SUB, np.float32)
        R = np.zeros(SUB, np.float32)
        for i in range(SUB):
            x = F(x_in[i])
            if not (abs(x) < IN_MAX):
                x = F(0.0)
            self.wr("pre", x)
            if pred > 0:
                x = self.rd("pre", pred)
            x = self.ap("i0", x, LEN["i0"], GI1)
            x = self.ap("i1", x, LEN["i1"], GI1)
            x = self.ap("i2", x, LEN["i2"], GI2)
            x = self.ap("i3", x, LEN["i3"], GI2)
            a = self.apf("a_ap", F(x + F(gdec * self.endB)), F(fa + ma), GD1)
            self.wr("a_d1", a)
            a = self.rd("a_d1", LEN["a_d1"])
            self.shA = F(self.shA + F(c_sh * F(a - self.shA)))          # the shelf: lows kept, highs x GAIN
            a = F(F(self.shA + F(g_sh * F(a - self.shA))) * gdec)
            a = self.ap("a_ap2", a, LEN["a_ap2"], gd2)
            self.wr("a_d2", a)
            na = self.rd("a_d2", LEN["a_d2"])
            b = self.apf("b_ap", F(x + F(gdec * self.endA)), F(fb + mb), GD1)
            self.wr("b_d1", b)
            b = self.rd("b_d1", LEN["b_d1"])
            self.shB = F(self.shB + F(c_sh * F(b - self.shB)))
            b = F(F(self.shB + F(g_sh * F(b - self.shB))) * gdec)
            b = self.ap("b_ap2", b, LEN["b_ap2"], gd2)
            self.wr("b_d2", b)
            nb = self.rd("b_d2", LEN["b_d2"])
            self.endA, self.endB = na, nb
            yl = F(0.0)
            yr = F(0.0)
            for k, ((line, _t, sg), d) in enumerate(zip(TAPS, TAPK)):
                v = self.rd(line, d)
                if k < 7:
                    yl = F(yl + v) if sg > 0 else F(yl - v)
                else:
                    yr = F(yr + v) if sg > 0 else F(yr - v)
            L[i] = F(yl * OUT_K)
            R[i] = F(yr * OUT_K)
            ma = F(ma + dma)
            mb = F(mb + dmb)
            self.w = (self.w + 1) & WMASK
        self.ph = ph1
        return L, R
