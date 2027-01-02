# Live recording's step clear in one call (v0.96)

From Ericxgao's pull request #6 (item 1, "record_clear"), ported to this tree's code and
gated with its own step. Source: `csrc/sampler/recclear.S`; hook site and guards:
`src/dnfw/waverider/coldfire.py` (`RC_SITE`, `RC_CALLERS`, `RC_BODY`).

## What stock does

Live recording clears a step through stock's group clear `0x40054850(obj, step, flag)`. It
calls the flag setter `0x40054690(obj, step, mask, value)` five times: `(1, flag)`, then
`(0x800, 0)`, `(0x1000, 0)`, `(0x2000, 0)` and `(0x4000, 0)`. Every setter call closes the
model's edit and notifies its views. While the step's bit 0 is clear it also runs the step's
cleanup: `0x4004fad6` (the note pool), `0x4004fcac` and `0x4004f986`. `0x4004fcac` clears bits
11 to 15 itself, along with the step's locks.

## What changes

- **Held-step maintenance** (the caller returning to `0x4005588a`, flag 0). Stock's call 1
  clears bit 0 and runs the cleanup, which already clears bits 11 to 14. Calls 2 to 5 then
  repeat that cleanup on a word with nothing left to clear. The hook makes one call with the
  union `0x7801`.
- **A recorded note's step** (the caller returning to `0x4004523a`, flag 1). Call 1 sets bit 0,
  initialising the note through `0x400544d8` if the bit was clear. With bit 0 set, the four
  clears run no cleanup, so the hook makes `(1, 1)`, then `(0x7800, 0)`.
- **Everything else** runs stock's own body: every other caller (live recording's other clear,
  from `0x4006c044`, among them) and any other flag from these two.

The build refuses to apply unless the site, both callers, the body after the site and the
setter's entry are stock 1.11's, byte for byte.

## What it saves

In the emulator, a live recording of REC + PLAY with KEYBOARD on, 7 trig keys held together
four times, made 28 step clears. Fourteen came from held-step maintenance and were batched;
the setter ran 84 times instead of 140. Every call saved four rounds of cleanup and four view
notifications. The PR's hardware trial (on an older image) saw the panel queue's waits fall
from 131–254 ms to about 4 ms with all its items together. The time from a key to its sound
was not measured.

## The gate step `recclear`

`scripts/emu_recclear.py` records the same live take twice from the same snapshot, with the
audio interrupt firing at its rate: once on the build, and once on the build with the hook's
8 bytes put back to stock. It checks three facts:

1. Calls were batched, and the others were handed to stock.
2. The step clear ran as often as on stock, and the setter ran fewer times.
3. Every mapped byte of the patterns (`0x41000000..0x42000000`) and of the kit
   (`0x80000000..0x80100000`) is identical, and neither run faulted.

What may differ is not compared: stacks, the message queue's counters, the views' heap objects,
tick times and our counters. All of these follow from fewer notifications.

The step's `--break` run is the negative control. It pokes `0x7800` for `0x7801` into the
batch, so bit 0 (the step's trig) is never cleared, and fact 3 must fail.

## Not covered

Key-to-sound latency on a unit is not measured.

## Correction, 2026-12-27: what the runs above were

The harness sent one key of a panel row at a time, so with RECORD held, PLAY let RECORD go: every
"live recording" described above was GRID RECORDING with keyboard notes, and keys "held together"
were held in turn (`scripts/emulib/panel.py`, fixed in 783cf384). The step `recclear` keeps that take,
now asked for by name (`--take grid`). The new step `reclive` (`--take live`) is real LIVE RECORDING:
4 step clears, all from a recorded note's step (`0x4004523a`, never reached before), the patterns and
the kit identical to stock's. Its control leaves the note's trig bit unset and fails fact 3.

A live take follows the clock: stock against itself with the audio interrupt 1 % apart
(`--stock-twice`) moves whole notes to other steps. Ours runs fewer instructions than stock, so a note
may fall one tick away in micro-timing (seen once in the first runs, not in the gate's); fact 3 allows
that byte, by one, and nothing else.

## 2027-01-01: a chord on a step's edge

`reclive` failed on v1.23-t1: 3 step clears against stock's 4, and a chord on step 2 (its seven notes 2 ticks early to
5 late) in our take and not in stock's. It is the clock, not the hook:

- Stock's own code keeps that chord with the interrupt every 75,750 instructions and loses it at 75,000 (both takes of
  2026-12-27, stock against itself).
- Ours has kept it and lost it too, on other builds, each time as stock did in the same pair.
- On the same v1.23-t1 build at 74,700 both lose it, and the takes agree note for note.

So the step now looks for a pair that can be compared: of four periods (75,000, 74,700, 75,300, 75,600) it judges the
first at which both clear as many steps, by every fact as before, byte for byte. With no such period it fails. The
control (`--break`) first finds a period at which the unbroken build agrees with stock, then runs the break there, and
must still fail fact 3.

## 2027-01-02: the same in the grid take

`recclear` failed on v1.24 at 75,000: 16 step clears against stock's 18, the patterns and the kit identical. It is the
clock again:

- Stock against itself with the interrupt 1 % apart (`--stock-twice`, grid): 19 step clears against 18, and patterns that
  differ.
- The same v1.24 build at 74,700: 18 against 18, the setter 62 times against 90, patterns and kit identical.

So the grid take is judged as the live one is: at the first of the four periods where both clear as many steps, by every
fact, byte for byte; none, and it fails. Its control first finds a period where the unbroken build agrees with stock, and
must still fail fact 3 there.
