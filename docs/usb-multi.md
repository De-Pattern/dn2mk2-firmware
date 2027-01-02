# USB MULTI/MIDI: every track over USB, class compliant (OS 1.11)

Owner, 2026-12-04: "lets bypass outbox and just do multi track out over usb via the usb out" (testers on
iPad/AUM setups asked for multitrack audio without Overbridge's driver).

## What users get

A fourth choice in SETTINGS > SYSTEM > USB CONFIG: **USB MULTI/MIDI**. With it the Digitone is a
class-compliant USB Audio Class 2.0 device (iPadOS, macOS, Windows 10+, Linux: no driver) with 42 inputs,
48 kHz, 24-bit:

| USB inputs | What |
|---|---|
| 1-32 | the 16 tracks, as stereo pairs (track n on 2n-1, 2n) |
| 33-34 | the main mix |
| 35-40 | the delay, reverb and chorus returns (L, R each) |
| 41-42 | the Digitone's audio inputs |

USB AUDIO/MIDI stays Elektron's stereo mode; USB MIDI and OVERBRIDGE are untouched. Audio from the computer
works as in USB AUDIO/MIDI. Saved as USB CONFIG 3: Elektron's own OS reads a saved 3 as USB MIDI at power-on,
so before going back to stock, pick one of Elektron's choices first (or pick one afterwards).

## Where it comes from

A port to OS 1.11 of naturarum's **usb-multi 0.4** for Digiwerk (OS 1.12), GPL-2.0-or-later:
github.com/naturarum/elekloader (branch `dn2-1.12`, `examples/usb-multi-dn2`), with its study in
github.com/naturarum/dn2-cfw `notes/USB01-class-compliant-multichannel.md`. It was run on units there (42
channels on macOS and iPhone/AUM, no sequencer lag from 0.2 on; 0.4 fixed two ring/rate bugs found after
crashes on 0.3). Used here under the GPL's "or any later version", combined with this repository's AGPL-3.0;
the files keep their SPDX line and credit.

How it works, in short: the DSP already sends all 42 output channels to the ColdFire every 32-sample block in
normal running (14 in the SSI0 TDM slots, 28 in its SPI reply); stock USB AUDIO mode picks two (USB OUT's
choice). With USB MULTI/MIDI the block handler's call to the stereo sender goes to `um_send`, which packs all 42
as 3-byte samples into 126-byte frames, 5 to 7 frames a packet, a ring of 15 x 882 bytes in on-chip SRAM
(`0x80009700`, inside Overbridge's mode-6-only ring), each packet a dTD on EP 0x83; the descriptors' channel
count, subslot size and packet size are written at run time (the stored image keeps Elektron's bytes).

## The OS 1.11 port

Every stock address in the 1.12 code was moved to 1.11 with `dnfw.osport` (the inverse of `A()`), and the stock
code at both was compared instruction by instruction (only relocated operands differ). Below `+0x48a86` the
addresses are the same in both OSes (the USB driver, the block handler); BSS is 4,096 bytes lower on 1.11; the
menu code and the settings setter moved by their runs.

| Site (1.11) | Stock | What |
|---|---|---|
| `0x400040e6` | `move.l #0x40380000,d0` | EP 0x83's dQH word -> `um_dqh` (56 or 882 bytes) |
| `0x40027772` | `jsr 0x40003d00` | the block's stereo frames -> `um_send` |
| `0x400279d4` | `jsr 0x40003d00` | the silent path -> `um_mute` |
| `0x4000655e` | `jsr 0x40003b32` | the stream's start -> `um_start` |
| `0x40006880` | last descriptor write, `rts` | -> `jmp um_desc` |
| `0x400cf0c8` | `bne` | -> `bgt`: a saved 3 starts mode 5 |
| `0x40104f40` | 3 instructions | the USB CFG menu's fourth item -> `um_menu_hook` |
| `0x40104a74` | `jsr 0x400bb634` | USB AUDIO/MIDI's box -> `um_cfg_get` |
| `0x40104b22` | `jmp 0x40006c16` | USB AUDIO/MIDI's choice -> `um_mode_set` |

Data: USB CONFIG `0x405cd898`; the sender's state `0x4058de78..0x4058dee8`; mode `0x4058e2a8`; rate words
`0x40287544..0x4028754c`; descriptors `0x402fb000..0x402fb4a5` (checked: 2, 2, 4, 32, 56, 0 on stock 1.11).

## What the gate checks

- `test/test_usbmulti.py` (unit step): the sender's host test (from naturarum's, addresses moved), plain and
  under ASan/UBSan: the start's silent packets, 1,600-odd packets at three rates, every frame and channel, the
  skip, mute and silent paths, the descriptor writes for each choice, the mode switch's restart, the menu item's
  construction, a stale ring index and wrong rates kept inside the ring; and the nine sites against 1.11's bytes.
- `overbridge`: none of the sites lies in Overbridge's path (mode 6).
- The rest of the gate as for every build.

**Not testable in the emulator:** it has no USB controller, so enumeration and the stream are the unit's.

## What only a unit can show

1. SETTINGS > SYSTEM > USB CONFIG lists USB MULTI/MIDI; picking it, the computer/iPad sees a 42-input device.
2. Each track on its pair; main, FX returns and inputs on theirs. A MIDI track's pair is silent.
3. A busy pattern with USB MULTI/MIDI streaming: no sequencer lag, no dropouts over a long run.
4. Switching between USB AUDIO/MIDI and USB MULTI/MIDI: the device leaves and comes back.
5. Transfer (firmware upgrade, sample import) in USB MIDI after using it.
