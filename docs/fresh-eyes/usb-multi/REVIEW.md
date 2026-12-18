# USB MULTI/MIDI: review of the sender (2026-12-18)

Read against naturarum's usb-multi 0.4 (still upstream's newest: `elekloader` `dn2-1.12`, one commit
on `examples/usb-multi-dn2`) and against stock 1.11's disassembly. Nothing here was run on a unit, and
the emulator has no USB controller.

## Fixed in this repository

**The squeal on the track outputs (testers on v0.84-t8, AUM).** `um.c` read the DSP's SSI block from
`0x4e6e7100` and tested the DMA's half against `0x4e6e8900`. Those are OS 1.12's. Stock 1.11 uses
`0x4e6df100` (`lea` at `0x400253e2`) and `0x4e6e0900` (`cmpi` at `0x40025e44`); `docs/link-research.md`
and `docs/usbprobe.md` say the same, and 1.12's two values occur nowhere in the 1.11 image. They are
DDR addresses, which `dnfw.osport` does not move, and the host test stands in its own buffers, so
no check could see it.

Effect on a unit: USB 1-12 (tracks 1 to 6) and 33-34 (the main mix) carried whatever lies at
`0x4e6e7900` (inside another 32 KB DMA buffer), the same 2 KB every block: a tone at the block rate
(1.5 kHz) with harmonics, whatever was playing. USB 13-32 and 35-42 come from the SPI reply and were
right. This fits "squeal on the track outputs".

Check added: `test/test_usbmulti.py::test_um_dsp_buffers_are_stock_111s` reads the three addresses
out of stock 1.11's MAIN OS and compares them with `um.c`'s (it fails on the old values).

Confirm on a unit (the main session's test build): record all 42 inputs; tracks 1 to 6 and the main
mix now carry their sound.

## Not fixed: proposed, needs a unit first

`proposed-um.diff` and `proposed-test.diff` (made against the tree before the address fix; hunk 1 of
the first is that fix). The host test with them passes plain and under ASan/UBSan, and its new cases
fail on today's code. They were not applied because they rest on two things only a unit can show:
that the USB controller clears a dTD's Active bit in memory when the packet goes out, and that a
packet not taken in its microframe waits for the next IN token.

- **The handler's own half.** `um_run` reads the DMA's position again at the end of the block
  handler; stock latches the half at its entry (`-56(%fp)`). A sender reached more than a block late
  would take tracks 1 to 6 and the main mix from another block than tracks 7 to 16 (clicks).
- **Nothing brings the packet queue back to its place.** Every microframe the host misses adds one
  waiting packet for good; about five misses and the newest packet overwrites one still waiting in the
  15-slot ring: scrambled audio on all 42 inputs at the block rate until the stream restarts. Likely on
  hubs and iPads. The proposal counts the waiting packets and holds the depth between 3 and 7 by
  sending 7-frame or 5-frame packets, never primes when 14 wait, and clears the pool at a start.
  +196 bytes of code, no new patched site.

## No cause found by reading

- **Freeze when switching USB CONFIG.** `um_mode_set`'s restart is stock's own (the stream is stopped
  and EP3 flushed before the descriptors and the dQH change). Suspects: stock's unbounded waits
  (`while (ENDPTFLUSH & bit)` at `0x40004394`, `0x400043a0`, `0x40006dda`) now reached on a switch between
  the two audio modes with a host streaming; or the host caching the device's old channel layout
  (same VID/PID/bcdDevice for 2 and 42 channels) and resetting it over and over. To tell: does audio
  go on during the freeze, and does stock 1.11 freeze going from USB AUDIO/MIDI to USB MIDI while a
  host streams?
- **Crash when Logic changes its audio device.** Alt setting 0 and 1 go through stock's stop and our
  start, field for field stock's with our sizes; `um_run` is memory-safe by reading and under ASan.
  A start with no stop before it adds 11 packets to a live queue (scramble, not a crash; the queue
  proposal clears it). Both stop and start arm stock's 50-tick timer, which sends message 0x26 to the
  rest of the OS: what handles it in this build was not followed. The fault's PC from a unit would
  settle it.
- **Power-on with USB CONFIG 3 saved** (fixed in `ba9598a9`): the fix is sound (`operator new`'s
  result read from d0); the power-on path uses no allocator.

## Smaller notes on the nine sites

- `0x40104a74`: only USB AUDIO/MIDI's own check box sees CONFIG 3; other readers of the setting see
  it as 2 (any other screen naming USB CONFIG says USB AUDIO/MIDI). Cosmetic.
- `0x400cf0c8` (`bne` to `bgt`): a corrupt saved value 4..127 now starts the stereo mode instead of
  USB MIDI. Harmless.
- The sender runs in the block interrupt: 14 DDR reads a frame and 126 byte stores, unmeasured on
  this build with 16 voices.
