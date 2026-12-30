# The master plate reverb (v0.91)

The owner (2026-12-06): port the master plate reverb into the next build. From v0.91 the master
reverb's core is Dattorro's plate (J. Dattorro, "Effect Design, Part 1", JAES 1997: a figure-eight tank
of two modulated allpasses and four delays, fed by four input diffusers, stereo out from fourteen taps).
Everything around the core is stock's.

## What the user sees

- The REVERB page and its records are stock's. The sends, the input HPF and LPF, MIX VOL and the
  routing work as they always did.
- **PRE**: the pre-delay, 0 to 0.3 s.
- **DEC**: the tank's decay, from a short room to a long plate. Measured (a noise burst, the time to fall
  60 dB): DEC 64 4.05 s, DEC 96 12.4 s, DEC 127 31.6 s.
- **FREQ, GAIN** (the stock "feedback shelving"): a high shelf in the tank's loop. FREQ is the shelf's
  corner (500 Hz to 19 kHz), GAIN how much of the band above it stays (0: all of it damped; 127: none).
- **Every saved project's reverb sounds different**: the stock reverb is gone, as on the owner's request.
- At power-on the plate clears its lines first, 4,096 words a block: 17 blocks (about 11 ms) of no reverb.

## How it runs

- `csrc/waverider/sharc/plate.asm` (`wr_plt`), generated from the model `src/dnfw/plate/live.py` for this
  firmware's layout. It is entered from the stock FX function: the stock core's call at sw `0xb8370c`
  (`CALL 0xb82d1a (DB)` and its two delay-slot pushes, 18 bytes, checked against the stock image)
  becomes `JUMP 0xbd5800`. `wr_plt` saves the registers it uses, reads the stock input stage's 32 mono
  samples (`0x80058778`), writes the 64 the mix stage reads (`0x800587f8` left, `0x80058878` right), puts
  the registers back and jumps on to sw `0xb83715`, past the call.
- Its places (`dnfw.waverider.dsp`, `PLATE_*`; `test_waverider_dsp` asserts they overlap nothing):
  - code at L2 `0x200ab000` (3.7 KB), after the DT2 reader's coefficients, in the L2 room proven on units;
    its 29 saved registers at `0x200aff00`;
  - the five short lines (the input diffusers and the A side's modulated allpass, 16 KB) at L2 `0x20098400`;
  - its 48 words at L1 `0x2e6c00..0x2e6cc0` (REGION's tail);
  - its state and the long lines (0x100 + 63,488 words, 254 KB) in DDR `0x82690000..0x826d2100`; the start's clear
    runs 8 KB on, to `0x826d4100`, which is kept free for it. The
    state's first 256 bytes load as zeros, so every power-on starts a fresh instance.
- Float32 after every operation; no tanh, pow or division. The program equals the model bit for bit.

## Cost

Measured in the runner (step `plate`), a block, from the call site to where the FX function goes on, at DEC
0x6000 (the cost model's estimate = instructions + 4 x L2 + 10 x DDR accesses, docs/dsp-cost.md):

| | instructions | L1 | L2 | DDR | estimate (cycles) |
|---|---|---|---|---|---|
| the plate | 15,739 | 840 | 362 | 2,386 | 41,047 |
| the stock core it replaces | 8,762 | 283 | 0 | 5,230 | 61,062 |

The plate costs about a third less than the stock core: its busiest lines are in L2, where the stock core
reads and writes DDR. About 6 % of a frame (666,667 cycles). The frame-time guard needs nothing new: it measures the stock tail after our voices
(the voice chain, the FX block and the mix) every frame and holds its peak (`perc.guard` TAIL), so the
plate's time is in that tail from the first frame.

## Gates

- `test/test_plate_live.py`: the model's output digests at four settings (taken when it was ported),
  a fresh instance silent while it clears, silence in gives silence out, a bad input sample taken as 0.
- The SHARC runner's step `plate` (its own part): the shipped program in the stock core's place, against
  the model, bit for bit, every block (noise at three settings, the controls moving, the longest
  pre-delay); silence in gives silence out; the model with PRE one step longer is told apart; `wr_plt`
  runs once a block; and its cost beside the stock core's.
- `test_waverider_dsp`: the site's 18 stock bytes, the JUMP, and every place clear of everything else.
