"""SMEAR's machine number, knobs and records on DN2 mk2. No numpy: the build, the ColdFire's pages and the emulators read it.

Type 32: the first number neither this firmware nor the sibling has used (type numbers are in saved projects and shared
patches; the sibling's SMEAR is its type 9, which is WERP here). Nothing between 21 and 31 is a machine here: those load as
FM Tone, as before."""
from __future__ import annotations

SMEAR_TYPE = 32
# the slots the sample machines' own records leave free (dnfw.sampler.machines.RECORDS), with the top each is read against:
# page 2's OVLP on GRID's LEN record; SPRY, PRND, WIN and FRZ on records of their own: record -> (slot, lo, top)
RECORDS = {245: (36, 0, 127), 261: (48, 0, 127), 262: (49, 0, 127), 246: (28, 0, 100)}
KNOB_RECORDS = dict(TUNE=238, SPD=254, BLND=255, SAMP=256, STRT=239, SIZE=258, DENS=257, OVLP=260, SPRY=245, PRND=261,
                    WIN=262, LEV=241, FRZ=246)
TOPS = {"STRT": 120, "SIZE": 120}          # (their records' setters keep a fine word to 0..120)
FRZ_ON_RAW = 51                            # FRZ on its record's 0..100: OFF below (WaveTone's default, 50, is OFF), ON from it
MB_LATCH = 28                              # the mailbox word that holds a sounding note's frames (dnfw.smear.glue)
# the guard's figures, cycles (measured on the runner, 2026-12-26, probes/smear-cost.py: instructions + 4 L2 + 10 DDR):
# a note's block 18,900 to 28,900, over dense grains no more than the grains themselves (63,900)
SMR_FLOOR = 32_000
SMR_IDLE_FLOOR = 12_000                    # ringing on: its last cost x 1.25 rules (17,700 at the least a block)
# what a track starts at when it becomes SMEAR (dnfw.smear.live.DEFAULTS, which reads these), 0..127
DEFAULTS = dict(TUNE=64, SPD=80, BLND=0, SAMP=0, STRT=0, SIZE=127, DENS=64, OVLP=64, SPRY=0, PRND=0, WIN=3, LEV=100, FRZ=0)
