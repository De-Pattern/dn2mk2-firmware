# The send effects rest while they are silent (v1.17)

## Why

Stock runs its chorus, delay and reverb on every frame, whether or not anything is sent to them. On the runner's memory clock
(instructions + 0.9 x (4 x L2 + 10 x DDR accesses); a frame is 666,667 cycles) that is about 170,000 cycles, a quarter of every
frame, taken from the voices of a kit that uses none of them:

| effect | the engine's call | what it calls | cycles a frame |
|---|---|---|---|
| chorus | sw 0x1c1be1 | 0xb84d5c | 57,500 |
| delay | sw 0x1c1c58 | 0xb8482c | 31,600 |
| reverb (its core is our plate) | sw 0x1c1d11 | 0xb836bc | 78,800 |

## How

`csrc/waverider/sharc/fxrest.asm` (written by `scripts/gen_fxrest_asm.py`; places and constants in `dnfw.waverider.fxrest`) stands at
the three calls. An effect rests once its input and its output have both been under 2^-25 (-117 dBFS at the outputs) for longer than
its longest line: 2,048 blocks (1.4 s) for the chorus and the reverb, 16,640 (11 s) for the delay. So nothing it could
still play is left in it. At rest its output is zeros.

- An input at the floor or over wakes it in the same block, before it is called: no send is late or cut.
- A changed setting, or tempo, makes a resting effect run three quarters of that time again, so stock's own smoothing (the delay time
  glides for a second or two) ends in silence, as before.
- An effect in use costs a few hundred cycles more than before; one at rest about a thousand in all.

## The guard

A wake must not be a surprise to the time our voices were given (`dnfw.perc.guard`). TAIL, the stock's tail after our voices, is now
kept without the send effects, whose own costs are measured one by one (EMUCLK round each call, the highest held, eased by 1/4096 a
block it runs). Each frame's limit then counts every effect that is not at rest, and every resting one that a send could wake: a
track's or an external input's send to it that is not 0, or one from an effect that may itself run. Stock works those sends out
earlier in the very same block, so an effect left out of the count cannot wake in it.

## What differs from stock

- The chorus's and the plate's slow movements stand still while they rest, so they go on from another point after it.
- A kit that sends to all three effects gains nothing.

## The 2^x table

PERC's table of 2^x (513 words) ships as its first 16; PERC's first block makes the rest, each word exactly twice the one 16 before
(`perc.machines.exp2_fill`). That is where the DSP image's room for this came from.

## Samples that are no numbers (v1.23, auditor's F97)

One block of NaN in an effect's input stays in its lines, and the three feed each other, so all sends went silent until power-off, even
with every send at 0 (0 x NaN is NaN). The input is read here anyway: a word whose exponent is all ones is made 0 before the effect sees
it. So is any word of 2^20 or more (auditor's F100): a finite 3e38 for one block breaks the chorus eight blocks later, and a voice running away passes
through such values first. All our tracks at full send sum to about 130. Every machine's own output guard stays; this catches what one of them, or a stock voice, might let through. The dry path is not covered.

## Gates

The SHARC runner's step `fxrest`, `test_waverider_dsp` (the three sites' stock bytes, the places), and the runner correction it needs:
`sharc_dn2_fixups.G12_FX_SITES` (without it every send effect's output went to four times its address in the runner, so no run before
v1.17 heard one).

## The tempo (2026-12-29)

The delay's time follows the frame's tempo, and none of its seven settings moves with it. v1.17 to v1.21 watched 0x26C3B8 for the tempo, the first entry of
a table nothing writes, so a delay at rest missed a new tempo: its next echo began at the old time and slid to the new one. `fxrest.TEMPO` is now 0x257E80,
the word stock's delay itself reads (sw 0xb84849). A move of 0.05 to 0.1 % or more counts as a moved setting, for all three effects; a followed clock's
wander does not. The gate's `fxrest` step holds the tempo still, wanders it by 0.05 BPM and jumps it from 120 to 90; the old code fails the jump.
