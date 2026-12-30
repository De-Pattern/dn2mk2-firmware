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
# 2026-12-25 (v1.18): all of them again, the same way, after the products on the core's multiplier, the machines with no calls in their
# sample loops and PI-ML in words: sum 630,519 -> 554,073. DENS at note 50 and VO-6 at note 108 as above (32,294 at 120).
# 2026-12-28 (v1.21): all of them again, the same way, after WAVE's and SID's decimator, FM+'s loops, the P-I drums' resonators and
# the TRX filters' paired moves: sum 554,073 -> 525,960. The machines whose code did not change measured the same to the cycle.
# DENS (unchanged code) keeps note 50's figure; VO-6 is note 108's as above.
# 2026-12-29: DENS and DDRW again, their waves read as floats (dpro.DIGIF): DENS 20,936 -> 16,456 (note 50). DDRW's figure was its cost off
# the crossfade: where its two mip levels cross (one semitone an octave) it is 21,296, now 20,408 (12,662 elsewhere), and that is the figure.
# 2026-12-30: both at their costliest note (audit pass 41 swept every note): DDRW 20,888 (note 124), DENS 16,848 (note 110).
HEAVIEST = {
    "TRX-BD": 6145, "TRX-B2": 8753, "TRX-SD": 9998, "TRX-XT": 6197, "TRX-CP": 14516, "TRX-RS": 9714, "TRX-CB": 9761,
    "TRX-CH": 14048, "TRX-OH": 14096, "TRX-CY": 17321, "TRX-MA": 12598, "TRX-CL": 8403, "TRX-XC": 6224, "TRX-S2": 12938,
    "EFM-BD": 9998, "EFM-SD": 13044, "EFM-XT": 11478, "EFM-CP": 11583, "EFM-RS": 15287, "EFM-CB": 14540, "EFM-HH": 12378,
    "EFM-CY": 15958, "GND-SN": 6083, "GND-NS": 5593, "GND-IM": 5370, "PI-BD": 16280, "PI-SD": 16974, "PI-MT": 18133,
    "PI-ML": 12335, "PI-MA": 10482, "PI-RS": 16628, "PI-RC": 18219, "PI-CC": 19291, "PI-HH": 17826, "SID 6581": 7089,
    "DPRO-WAVE": 8632, "DPRO-DDRW": 20888, "DPRO-DENS": 16848, "VO-6": 24289, "FM+STAT": 9626, "FM+PAR": 14105,
    "FM+DYN": 9717,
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
