# USB audio's copies inline (v0.96)

From Ericxgao's pull request #6 (item 2, "usb_audio_copy"), ported to this tree's code and
gated with its own step. Source: `csrc/sampler/usbcopy.S`; hook sites and guards:
`src/dnfw/waverider/coldfire.py` (`UC_LOOPS`).

## What stock does

Stock's USB audio code copies each frame with its `memcpy` (`0x40134490`, a plain copy:
`memcpy(dst, src, n)` in 16-byte blocks, then longs, then bytes):

| loop | where | per frame |
|---|---|---|
| full | `0x40003264..0x400032ae` | 56 B from the padded source (stride 64, its start at `sp+44`) and 84 B from the packed source (`d6`), into one 140-byte frame at `a4` (`memcpy` in `a3`, set at `0x400031a6`) |
| returns | `0x40003480..0x400034a4` | 32 B from `d7` (stride 32) into the lower half of each 64-byte frame at `d6` (`memcpy` in `fp`, set at `0x40003434`) |

## What changes

Each loop's first instruction jumps to a copy made of long moves. The copy rejoins stock at
the loop's end, so the format, queue, clock, descriptors and sample counts don't change. The
copies leave `d7` (full) and `d5` (returns) at the frame count, `d6` and `a4` past the
copied frames, as stock's loops do.

What they leave different is `memcpy`'s scratch: `a0`, `a1`, `d0` and `d1`. After each
loop's end, stock writes each of them before reading it:

- after the full copy (`0x400032ae`): `d0` at `0x400032ae`, `a1` at `0x400032b6`, `a0` at
  `0x400032d6`; `d1` at `0x400031f8` (the loop back to `0x400031b6`) and `0x4000320e`;
- after the returns copy (`0x400034a4`): `d0` at `0x400034ac`; `d1` and `a1` at
  `0x400034b6`/`0x400034c0` or `0x40003510`/`0x40003512`; `a0` at `0x400034dc` or
  `0x40003544`.

The build refuses to apply unless both loops are stock 1.11's byte for byte, from their first
instruction to their branch back, and `a3`/`fp` are loaded with `memcpy`, which must be stock's.

## The gate step `usbcopy`

`scripts/emu_usbcopy.py` runs each loop on stock's code and on the build's, from the same
state: random bytes in the buffers and around them, the registers as stock sets them. It
covers 0, 1, 2, 7, 8 and 32 frames and a negative count, with buffers on 4- and 2-byte
boundaries, 40 random states each (1,120 runs). Every byte of the buffers and of the stack
from `sp` up must be identical, and so must `d2..d7`, `a2..a6` and `sp`.

`--break` is the negative control. It drops one long from each copy, and both facts must
fail.

## What it saves

The PR measured about 51 % fewer instructions in the copy and about 6.7 % across the frame,
on an older image. That number has not been measured on this build or on a unit.

## Owner's decision and the rollback rule (2026-12-10)

The owner chose "option 2": the copies ship in a **test build** (v0.96-t1 USBCOPY) and the
overbridge step accepts exactly their two jumps, only while `VERSION` carries a `-tN` and only
with the step `usbcopy` passing. They go into a release only after a tester confirms Overbridge
and USB audio streaming on a unit.

**Rollback rule (owner, 2026-12-10).** If any build carrying these copies shows a problem that
points at them, take this change back out to its previous form (stock's memcpy loops) before
looking anywhere else. That means: remove the `UC_LOOPS` edits and `usbcopy.S`, which is exactly
what commit `7e268bd7` did, and rebuild. Symptoms that point at them:

- USB audio to the computer, or Overbridge's streams, crackling, clicking, buzzing, dropping out,
  going silent, playing noise, or channels swapped or shifted (a track's audio on another's channel);
- the computer losing the Digitone's audio device, or Overbridge disconnecting, while streaming;
- audio coming back from the computer to the Digitone (USB input) glitching or arriving on the wrong
  channel;
- glitches that appear only while USB audio or Overbridge is active and go away with USB CONFIG
  set to another mode.

The instrument's own outputs, MIDI and the sequencer don't run this code, so a problem there
points elsewhere.
