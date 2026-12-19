"""v1.06 (stability audit F27, F29): each PERC and Monomachine machine's worst block, in cycles.

From the stability audit's cost table (docs/qa/COST-TABLE-worst-block.md on branch audit/stability, 2026-12-11),
the "heaviest" column: the costliest single block of one voice at the machine's heaviest setting (PERC: the
defaults with every track effect on; the Monomachine machines: every knob at its top), measured in the SHARC
runner on v0.96's DSP program.

The guard reads it from WORST_DDR (dnfw.waverider.dsp), indexed as guard.worst_of builds the index from the slot's
key: PERC (frame type MACHINE_TYPE) by its TYPE knob, 0..127; a Monomachine machine at 128 + its frame type.
A voice is then never expected at less than its machine's worst block (x 1.25), from its first note, so the guard
needs no first run to learn a machine (F27: after a load or a machine change the first blocks learned from a block
that rendered almost nothing; F29: a machine nothing had run yet was expected at FLOOR, 60,000, and with six
samples ringing that never fitted, so the track never played).
"""
from __future__ import annotations

import struct

# v1.12: VO-6 re-measured after its float ramps, consonant biquad and crossfade (audit_cost_blocks.py, top, 10 blocks):
# 40,902 -> 30,577
# 2026-12-19 (fresh-eyes): every machine re-measured on this tree (fresh/machines 357a2e52 less the one-pole bounds:
# d8624ec8) with audit_cost_blocks.py, 10 blocks, PERC at its defaults with every track effect on and the
# Monomachine machines at the top, as the table is defined: the slots in L1 (MD_STATE_L1) and the recodes
# (docs/fresh-eyes/machines/RECODE-2026-12-19.md). The old figures are in that file and in git. NOT reviewed by the
# auditor: this commit is on its own branch so the table can be taken or left.
HEAVIEST = {
    "TRX-CY": 23435, "TRX-BD": 7208, "EFM-CY": 22316, "PI-SD": 24801, "PI-HH": 20043, "GND-SN": 7183,
    "SID 6581": 11914, "DPRO-WAVE": 17328, "DPRO-DDRW": 19785, "DPRO-DENS": 35544, "VO-6": 28701,
    "FM+STAT": 12032, "FM+PAR": 17809, "FM+DYN": 12130, "TRX-B2": 10181, "TRX-SD": 11384, "TRX-XT": 7432,
    "TRX-CP": 17623, "TRX-RS": 11096, "TRX-CB": 13586, "TRX-CH": 17284, "TRX-OH": 17334, "TRX-MA": 17912,
    "TRX-CL": 9629, "TRX-XC": 7459, "TRX-S2": 18724, "EFM-BD": 16353, "EFM-SD": 17245, "EFM-XT": 17927,
    "EFM-CP": 18525, "EFM-RS": 20429, "EFM-CB": 20945, "EFM-HH": 16514, "GND-NS": 6655, "GND-IM": 6410,
    "PI-BD": 21549, "PI-MT": 23603, "PI-ML": 20820, "PI-MA": 12061, "PI-RS": 24453, "PI-RC": 20506,
    "PI-CC": 21680,
}
PERC_KNOBS = 128             # index 0..127: PERC by its TYPE knob
MNM_BASE = 128               # 128 + frame type: a Monomachine machine
WORDS = 160                  # the index is clamped to WORDS - 1
UNKNOWN = 60_000             # an index no machine has (guard.FLOOR): as before
LINES = 1 << 24              # audit trial D (F32): a flag on the machines that keep delay lines (md.voice clears them when
#                              a voice leaves one: 2,048 DDR words), and on the indexes no machine has


def lines(name: str) -> int:
    return LINES if name.startswith("PI-") or name == "VO-6" else 0


def table() -> list[int]:
    from . import machines as PM
    from . import program as PP
    from ..mnm import machines as MM
    out = [UNKNOWN | LINES] * WORDS
    n = len(PM.NAMES)
    for knob in range(PERC_KNOBS):
        name = PM.NAMES[min((knob * n) >> 7, n - 1)]
        out[knob] = HEAVIEST[name] | lines(name)
    for typ, k in PP.MNM_TYPES.items():
        out[MNM_BASE + typ] = HEAVIEST[MM.NAMES[k]] | lines(MM.NAMES[k])
    return out


def table_bytes() -> bytes:
    return struct.pack(f"<{WORDS}I", *table())
