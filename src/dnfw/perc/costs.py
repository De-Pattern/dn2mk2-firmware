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

# 2026-12-23 (v1.17): every machine measured again on this program (audit_cost_blocks.py, 10 blocks: PERC at its defaults with every
# track effect on and with every knob at its top; the Monomachine machines at their top and defaults, and swept over notes 24..120 with
# three knob sets, DENS over every semitone of two octaves, since their cost depends on the note). Sum 908,764 -> 675,044. Until now the
# guard still expected v0.96's costs, so December's lighter code did not become room for notes.
# 2026-12-24: all of them again after the loop counts in registers, VO-6's and DENS's recodes and the track effects' own loops:
# sum 675,044 -> 630,519. DENS's figure is note 50 (D: one semitone in each octave crossfades two wave levels; 15,480 at 49).
# VO-6 is its cost at note 108 (C8): it pays 2,500 a vocal pulse, 17,890 at note 60 and 32,765 at note 120. Its true worst here would refuse
# ordinary notes for a pitch nobody plays; above C8 the first note is expected up to 15,000 short, once (guard.RECS keeps what a slot
# has cost), inside the P/8 (83,333) the limit keeps clear before the frame's end (guard.tail_limit). Until v1.16: 30,577 against 53,895 at note 120.
HEAVIEST = {
    "TRX-BD": 6182, "TRX-B2": 9124, "TRX-SD": 10262, "TRX-XT": 6299, "TRX-CP": 15412, "TRX-RS": 10039,
    "TRX-CB": 11691, "TRX-CH": 15555, "TRX-OH": 15605, "TRX-CY": 21099, "TRX-MA": 15412, "TRX-CL": 8538,
    "TRX-XC": 6326, "TRX-S2": 16714, "EFM-BD": 15328, "EFM-SD": 16220, "EFM-XT": 16999, "EFM-CP": 17597,
    "EFM-RS": 19501, "EFM-CB": 19920, "EFM-HH": 15586, "EFM-CY": 21163, "GND-SN": 6125, "GND-NS": 5598,
    "GND-IM": 5385, "PI-BD": 18934, "PI-SD": 21873, "PI-MT": 20988, "PI-ML": 18750, "PI-MA": 11067,
    "PI-RS": 21527, "PI-RC": 18613, "PI-CC": 19883, "PI-HH": 18336, "SID 6581": 11111, "DPRO-WAVE": 16280,
    "DPRO-DDRW": 15714, "DPRO-DENS": 23708, "VO-6": 25199, "FM+STAT": 11684, "FM+PAR": 17393, "FM+DYN": 11779,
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
