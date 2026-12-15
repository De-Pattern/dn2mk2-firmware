# The frame guard's cushion: P/8 or 3P/32 (measured 2026-12-09)

The guard (`dnfw.perc.guard.tail_limit`) lets our voices run until LIMIT = min(0.6 P, max(P - TAIL - cushion, P/4)),
TAIL the stock's measured work after our voices (held at its peak, easing 1/4096 a frame). Ours has the cushion at
P/8 since v0.32. kittito's MnM FX fork lowered it to 3P/32 (his 0.648-t11) for fewer voices left out. The owner asked
for it measured on our build before any change.

`scripts/emu_cushion.py` (after kittito's emu_fx_load method): busy passages in the SHARC runner on a moving clock
(cycles = instructions + 0.9 x (4 L2 + 10 DDR), calibrated on the unit's silent frame), the stock's tail handed to the
guard each block as idle_load measures it on the unit. 96 blocks each, the speed build (b552d6a3) at P/8 against the
same tree at 3P/32 (worktree cush-wt, never released):

| passage | voices left out, P/8 | 3P/32 | mean load P/8 | 3P/32 | blocks over 0.95 P (after the first) |
|---|---|---|---|---|---|
| A: 8 FM + 4 PERC + 4 VO-6, struck every 8 blocks | 738 | 638 (-14 %) | 0.747 | 0.782 | 0 / 0 |
| B: 8 FM + 4 ONESHOT chord + 4 PERC | 584 | 486 (-17 %) | 0.778 | 0.807 | 0 / 0 |
| C: SID, DPRO-WAVE, VO-6, FM+DYN + 4 ONESHOT + 8 FM, every 4 blocks | 600 | 498 (-17 %) | 0.778 | 0.810 | 0 / 0 |
| D: 16 PERC, a new note each block | 1004 | 888 (-12 %) | 0.742 | 0.774 | 0 / 0 |

- The stock's tail in these passages is 0.57 P, so LIMIT is 0.31 P at P/8 and 0.34 P at 3P/32.
- No frame overrun with either cushion after the first block. The first block runs 1.12-1.15 P in every passage,
  silent ones too (passage E, nothing struck until block 8): a start-up cost of the runner's first block, the same at
  both cushions, not the voices.
- E: a full hit after a long quiet stretch (TAIL eased to 0, as after seconds of silence): the guard falls back to
  0.6 P and the block peaks at 0.876 P. No overrun.
- 3P/32 leaves 12-17 % fewer voice-blocks out and uses about 3 % more of the frame on average; every block after the
  first stays under 0.95 P in the model.

The model is calibrated on one frame of the unit; the unit's own meter (FUNC held on a PERC or Monomachine page) is
the measure. So 3P/32 goes to testers as its own test build, never straight into a release.
