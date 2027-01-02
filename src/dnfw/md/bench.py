"""Running a Machinedrum machine's DSL in run mode against the Machinedrum's own output
(test/test_md.py, scripts/md_compare.py).

The reference is the golden vectors: DSP2's own code for each machine run in a DSP56300
emulator on the owner's firmware (`MD_GOLDEN`, default ../md163/research/emu56k/golden
beside the repo; Elektron's output, so never in this repository). A case is a list of
events (block, eight 14-bit inputs, trigger), the host's words the OS sent at each, and
the 44.1 kHz output, 24-bit, every block.
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import struct

from . import core as K
from . import rom
from ..perc.dsl import Mem, Prog, bits

ROOT = pathlib.Path(__file__).resolve().parents[3]
GOLDEN = pathlib.Path(os.environ.get("MD_GOLDEN", str(ROOT.parent / "md163" / "research" / "emu56k" / "golden")))
STATE = 0x82100000                     # the bench's own slot 0 (the build's, until v0.31; v0.32 puts it in L2)
SCRATCH = 0x2DF000
TABLES = 0x82000000                    # dnfw.waverider.dsp.MD_TABLES_DDR


def layout() -> K.Layout:
    return K.Layout(STATE, SCRATCH, TABLES)


def golden_available() -> bool:
    return GOLDEN.is_dir() and rom.available()


def golden(name: str) -> dict:
    return json.loads((GOLDEN / f"{name.replace('-', '')}.json").read_text())


def unpack(s: str) -> list[float]:
    raw = base64.b64decode(s)
    return [x * K.Q23 for x in struct.unpack(f"<{len(raw) // 4}i", raw)]


_TABLE_MEM: dict[tuple, dict[int, int]] = {}


def table_mem(L: K.Layout) -> dict[int, int]:
    """The tables as the DSP holds them: the ROM's from the firmware, and the sine as the
    DSP's own fill computes it (run once here, through the DSL)."""
    # 2026-12-19: keyed by where the shipped part and the ready word are too, not the tables' address alone: the
    # bench's layout ships nothing (hostP and zpack in place) and PERC's ships them elsewhere, at the same tables
    # address, so whichever ran first in a process handed the other its tables (test_md then test_perc_live: the
    # default hits about -3 dB, the order effect fresh-eyes found)
    key = (L.tables, L.T[K.SHIPPED], L.T.get("hostP"), L.T.get("zpack"), L.ready)
    if key not in _TABLE_MEM:
        m: dict[int, int] = {}
        data = K.tables_bytes()
        base = L.T[K.SHIPPED]
        for k in range(0, len(data), 4):
            m[base + k] = struct.unpack_from("<I", data, k)[0]
        if L.ready is not None:                # v0.26: as the ColdFire leaves it once sent
            from ..sampler.machines import TABLE_MAGIC
            m[L.ready] = TABLE_MAGIC
            m[L.C["rdy"]] = 1                  # (past the first block, which clears a word left from before)
        mem = Mem(lambda a: m.get(a, 0))
        p = Prog("run", mem=mem)
        for _ in range(K.Z_N // K.Z_PER_BLOCK):
            K.table_fill(p, L)
        m.update({a: v for a, v in mem.w.items() if L.tables <= a < L.T[K.SHIPPED]})
        _TABLE_MEM[key] = m
    return _TABLE_MEM[key]


class Bench:
    """One slot running machine M in run mode, block by block, at 44.1 kHz."""

    def __init__(self, M):
        self.M, self.L = M, layout()
        tm = table_mem(self.L)
        self.mem = Mem(lambda a: tm.get(a, 0))
        self.first = True
        self.poison = None                     # a random.Random: garbage in the P-I scratch before each render

    def _prog(self) -> Prog:
        p = Prog("run", mem=self.mem)
        p.i[3] = self.L.state
        self.mem.put(self.L.C["mdb"], self.L.state)
        return p

    def block(self, inputs=None, trig=False) -> list[float]:
        p = self._prog()
        if inputs is not None:
            for k, x in enumerate(inputs):
                p.iconst(0, x)
                p.sti(K.INP0 + k, 3, 0)
            p.iconst(0, 1 if trig else 0)
            K.vws(p, "trg", 0)
            self.M.host(p, self.L)
        if self.first:
            self.M.init(p, self.L)
            self.first = False
        if trig:
            self.M.trig(p, self.L)
        if self.poison is not None:            # v0.75: the P-I block scratch is nobody's between renders
            for k in range(K.PI_SCRATCH_WORDS):
                self.mem.put(self.L.pi + 4 * k, self.poison.getrandbits(32))
        self.M.render(p, self.L)
        self.steps = p.steps
        return [struct.unpack("<f", struct.pack("<I", self.mem.get(self.L.state + 4 * (K.OUT0 + k))))[0]
                for k in range(32)]


def run_case(M, case: dict, poison=None) -> tuple[list[float], list[float]]:
    """-> (ours, the Machinedrum's), every sample of the case. POISON (a random.Random): the
    P-I block scratch is filled with garbage before every render."""
    ev = {b: (inputs, trig) for b, inputs, trig in case["events"]}
    b = Bench(M)
    b.poison = poison
    ours = []
    for k in range(case["nblocks"]):
        if k in ev:
            ours += b.block(ev[k][0], ev[k][1])
        else:
            ours += b.block()
    return ours, unpack(case["out"])


def compare(ours: list[float], theirs: list[float]) -> dict:
    """The error against the Machinedrum: its peak, its RMS, and the signal-to-error ratio
    (dB) over the case."""
    import math
    err = [a - b for a, b in zip(ours, theirs)]
    pe = max((abs(e) for e in err), default=0.0)
    sig = math.sqrt(sum(x * x for x in theirs) / max(1, len(theirs)))
    rms = math.sqrt(sum(e * e for e in err) / max(1, len(err)))
    snr = 200.0 if rms == 0 else (20 * math.log10(sig / rms) if sig > 0 else -200.0)
    return {"peak_err": pe, "rms_err": rms, "signal_rms": sig, "snr_db": snr}


# v0.51: TRX's hp1/res2 in float (trx2.EXACT False; TRX-CP kept exact). A noise-driven machine (hats,
# maracas) decorrelates sample for sample through its resonant filters, so it is held to the
# Machinedrum by level and octave-band shape instead (test_md.py, test_perc_live.py).
LIKE_LEVEL_DB, LIKE_BAND_DB = 1.0, 3.0


# v0.72: EFM's operators with feedback (CB, HH, CY) in float (efm.EXACT): the feedback loop turns
# a one-LSB difference into a different phase within a few hundred samples, so, like the float TRX
# hats, they are held by level and octave-band shape; EFM's other machines still by 60 dB SNR
EFM_FEEDBACK = ("EFM-CB", "EFM-HH", "EFM-CY")
# v0.72: P-I's metal (RC, CC, HH: pi_rc.py), whose resonators run on trx2.wmul, float since v0.72
PI_METAL = ("PI-RC", "PI-CC", "PI-HH")


def float_filters(name: str) -> bool:
    """a machine whose arithmetic runs in float and decorrelates sample for sample: a TRX machine
    with float filters (v0.51), an EFM machine with operator feedback, or P-I's metal (v0.72)"""
    from . import efm, trx2
    if name in EFM_FEEDBACK:
        return not efm.EXACT
    if name in PI_METAL:
        return not trx2.WMUL_EXACT
    return (not trx2.EXACT or not trx2.WMUL_EXACT) and name.startswith("TRX-") and name != "TRX-CP"


def likeness(ours, theirs, rate: float = 44100.0) -> dict:
    """level within LIKE_LEVEL_DB and every octave band within 20 dB of the reference's loudest within
    LIKE_BAND_DB (Hann window over the whole case)"""
    import math
    import numpy as np

    def bands(x):
        a = np.asarray(x, dtype=float)
        X = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
        f = np.fft.rfftfreq(len(a), 1 / rate)
        e = (0, 250, 500, 1000, 2000, 4000, 8000, 16000, rate / 2 + 1)
        return [10 * math.log10(X[(f >= lo) & (f < hi)].sum() + 1e-20) for lo, hi in zip(e, e[1:])]
    lo = sum(v * v for v in ours) / max(1, len(ours))
    lt = sum(v * v for v in theirs) / max(1, len(theirs))
    level = 10 * math.log10((lo + 1e-30) / (lt + 1e-30))
    bo, bt = bands(ours), bands(theirs)
    dev = max(abs(a - b) for a, b in zip(bo, bt) if b > max(bt) - 20.0)
    return {"ok": abs(level) <= LIKE_LEVEL_DB and dev <= LIKE_BAND_DB, "level_db": level, "band_dev_db": dev}
