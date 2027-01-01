"""Waverider's DSP half: every edit Milestone 5 makes to section 7 (the SHARC boot
stream), applied from committed artefacts. `docs/waverider-m5-dsp.md` has the
evidence for each.

    section7(stock) -> the modified boot stream
    section7_idle_only(stock) -> stock plus the idle-time stub alone (patch 4), for
                       measuring the stock engine with nothing of Waverider in it
    placements()    -> what goes where, for a report or a mod's extents

**What it does to DN2 1.11's section 7:**

1. **Adds boot blocks** in L1 block 1's free tail, byte `0x2dd600..0x2e7000`
   (Milestone 5c; M5 used L1 block 2, which silenced the instrument --
   `docs/waverider-dsp-silence.md`): `reader_m5.asm` (sw `0x16eb00`),
   `machine5_live.asm` (sw `0x16ed00`), a zeroed state block (save area, counters,
   16 reader blocks), the 129-entry increment table, the wavetable directory, and
   two original 16 x 512 int16 tables. Every payload is zero-padded to the next
   span, so the region is written end to end: each code span has >= 64 bytes of
   zeros (NOPs) after it and no byte of the region is left unwritten.
2. **Enters the type-5 loop**: the two instructions at sw `0x1c9448` (after the
   Swarmer render loop in `sw 0x1c8ef1`) become `JUMP 0x16f600` and a 16-bit NOP.
   `block_count.asm` there counts the block into reply word 2 and jumps to the loop
   at `0x16ed00`, which re-executes the two instructions before it jumps back to
   `0x1c944c`. (Until the block counter, the JUMP went straight to `0x16ed00`.)
3. **Lets a type-5 frame through**: the frame-nibble -> machine-type lookup
   `0x25d748[5]` becomes 5 (stock 0, FM Tone).
4. **Times the idle task** (`idle_load.asm`, sw `0x16f500`): the back edge of
   FreeRTOS's idle loop, `jump (pc,-0x10)` at sw `0xb88abb` in L2, becomes
   `JUMP 0x16f500`; the stub adds the idle task's own cycles to a running total in
   reply word 1 and jumps back to `0xb88aab`. The SHARC's load is then
   1 - idle / elapsed (`docs/sharc-load.md`).

**What it does not do, on purpose:**

- It does **not** raise `min(R2, 4)` at `0x1c294c` (Milestones 3-4 did). Measured:
  that clamp's input is the frame's per-track field at offset `84 + 2t`, not the
  machine type, which reaches the record through the lookup alone.
- It does **not** touch the per-type setup table `0x8052db90`: the dispatch indexes
  it only after `compu(type, 5)`, so type 5 already takes the no-setup arm that
  MIDI's entry `[4]` also points to (`0x1c90d4`).

Every stock byte it replaces is checked first, and every added span is checked to
lie outside every block of the stock stream (loaded or filled). This module is pure:
bytes in, bytes out.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import struct

from ..image import bootstream, sharc_object
from . import live

STOCK_SHA256 = "336e340aa0cdcd34e314cfa44849f709a3134f6bd4cd57dfc7e15702c83115e2"
LOAD_ALIAS = 0x28000000          # boot-stream load address = LOAD_ALIAS + DM byte address
CODE = pathlib.Path(__file__).with_name("sharc_code.json")

# L1 block 1's free tail (DM byte addresses). Block 1 is 0x2c0000..0x2f0000; the
# stock stream's last byte in it is 0x2dd52c, and the startup enables the DM cache,
# which is carved from the top of block 1 (16 KB at size code 0, the size the
# startup writes; see docs/waverider-dsp-silence.md). REGION ends 36 KB below the
# block's top, so it stays clear of a 16 KB or a 32 KB DM cache.
REGION = (0x2DD600, 0x2E7000)                # W5: tables to DDR; W2: + the scanner; PING: + its code, state, tables; SHFT: + state, tables; RESONATOR: + code, scratch, tables
STOCK_BLOCK1_END = 0x2DD52C
DM_CACHE_32K = 0x2E8000                      # the lowest byte a 32 KB DM cache would own
CODE_SPAN = 0x400                            # each code object is padded to this
STATE_DM, STATE_BYTES = 0x2DDE00, 0x380      # save area, PERC's scratch, idle_load's state
# PERC (v0.11, docs/perc.md): machine type 5, in Waverider's former place. Its code is
# too big for L1 (about 26 KB), so it runs from L2, above everything the stock stream
# loads (scripts/sharc_l2_ceiling.py: neither the engine's init nor any stock machine
# touches L2 above the image's end) and well below the startup's non-cacheable window
# 0x200fa000..0x200fdfff; the I-cache (enabled by the startup, docs/waverider-dsp-silence.md)
# serves it. Its voices' state and scratch stay in L1, its tables in DDR.
PERC_L2_LOAD = 0x200C0000
PERC_L2_SPAN = 0x24000                       # 144 KB (v0.59: FM+; 140 KB v0.24..v0.58, with P-I; 80 KB v0.17..v0.23)
PERC_SW = 0xB80000 + (PERC_L2_LOAD - 0x20000000) // 2       # 0xbe0000
L2_IMAGE_END = 0x2008823C                    # the stock stream's last L2 byte
L2_NOCACHE = 0x200FA000                      # the startup's non-cacheable L2 window starts here
PERC_SCRATCH_DM = 0x2DDE80                   # 55 words (dnfw.perc.machines.SC_WORDS)
PERC_STATE_DM, PERC_STATE_STRIDE = 0x2DE180, 128             # 16 voices x 32 words
PERC_TABLES_DDR = 0x81216000                 # dnfw.perc.machines.tables_bytes
WORST_DDR = 0x81218000                       # v1.06 (audit F27, F29): dnfw.perc.costs, each machine's worst block
# the Machinedrum machines (v0.17, docs/md.md): their tables (the sine, which the DSP fills
# itself, then the host's and DSP2's tables, read from the owner's MD firmware at build
# time), and 16 slots x 1 KB of words
MD_TABLES_DDR = 0x82000000
# v0.32: the voices' working state out of DDR into L2 (docs/others-dn2-research.md: on the
# unit a DDR access costs several times its instruction; L2 0x20088400..0x200B0000 is proven
# on units, by complex-ping's mods, and nothing of the stock's touches L2 above its image,
# scripts/sharc_l2_ceiling.py). The Machinedrum's 16 slots x 1 KB (the Monomachine voices
# keep theirs in the same slots), then the Monomachine's shared scratch (and the voice order
# in its tail). The P-I delay lines (128 KB, too big for the room) stay in DDR, at the
# address they always had, now loaded with zeros at power-on too.
# fresh-eyes, 2026-12-18 (MD_STATE_L1): the sixteen 1 KB slots out of L2 into L1, in the room PING's, GRAN's and
# SHFT's state left when they were removed (0x2e1400..0x2e5400, zeros: the shared tail's span is padded to
# REGION's end, so it loads as zeros as before). Addresses only: every instruction and value is the same.
# Every Machinedrum and Monomachine voice reads and writes its slot all through its block (TRX-CY about 3,500
# accesses a block, EFM-CY 3,200, TRX-CP 2,900: docs/fresh-eyes/machines/COST-PROFILE.md), and on the gate's
# clock an L2 access costs 3.6 and an L1 access nothing over its instruction (as v0.43 and v0.75 moved the
# render scratches). MD_STATE_L1 = 0 puts them back at 0x200a0000. The name MD_STATE_L2 is kept for its users.
MD_STATE_L1 = 1
MD_STATE_L2 = 0x2E1400 if MD_STATE_L1 else 0x200A0000
MNM_SCRATCH_L2 = 0x200A4000
MNM_SCRATCH_BYTES = 0x4000
# v0.36: the DPRO tables (DDRW's and DENS's busiest DDR reads, dnfw.mnm.core DP_TABLES: 976
# words), copied here from the Monomachine tables by the Digibank build, once
MNM_DT_L2 = MNM_SCRATCH_L2 + MNM_SCRATCH_BYTES        # 0x200A8000
MNM_DT_BYTES = 0x1000
# v0.37: the main mix, as the master mix call takes it, for the recorder's MAIN (sampler.machines.MAIN_TAP)
MAIN_TAP_L2 = MNM_DT_L2 + MNM_DT_BYTES                 # 0x200A9000
MAIN_TAP_BYTES = 0x200
MD_DELAY_DDR = 0x82200000                    # 16 slots x core.PI_DELAY_STRIDE
# the sample machines (v0.13, docs/sampler.md): code in L2 after PERC's span, voices and
# scratch in L1 (Waverider's former loop room), the sample pool in DDR from 64 MB in
SMP_L2_LOAD = 0x200B0000                     # v1.08: the stereo line's place (its test builds on units since v0.76-t5); PERC_L2_LOAD + PERC_L2_SPAN = 0x200e4000 v0.59..v1.07
SMP_L2_SPAN = 0x8000                         # v1.08: 32 KB, as the stereo line (the fast PCM reader; 24 KB v0.28..v1.07)
SMP_SW = 0xB80000 + (SMP_L2_LOAD - 0x20000000) // 2          # 0xbf2000 (v0.59; 0xbf1800 v0.24..v0.58; 0xbea000 v0.17..v0.23)
PVMIX_ROOM = 0x800                           # its place's size (t9: stereo + the stepped preview; 1.5 KB v0.85, 1 KB before)
PVMIX_L2_LOAD = 0x2009B400                   # v0.25: pvmix.asm (wr_pvmix), then click.asm; v1.17: the end of the stereo R pass's
#                                              code room (ST.CODE_L2 .. ST.DATA_L2; its code 2.3 KB shorter), so smp.asm has its 32 KB
PVMIX_SW = 0xB80000 + (PVMIX_L2_LOAD - 0x20000000) // 2
SMP_STATE_DM, SMP_STATE_STRIDE = 0x2DEF00, 128  # 16 voices x 128 bytes (v0.15)
SMP_SCRATCH_DM = 0x2DF700                    # after 16 x 128 bytes of state (v0.15)
SMP_STAGE_DM, SMP_STAGE_BYTES = 0x2E6900, 0x100   # the recorder's block, L and R (dnfw.sampler.machines.REC_STAGE; 32 floats at
#                                              SMP_SCRATCH_DM + 0x100 until stereo takes), after the P-I machines' scratch. Audit pass 35, F83:
#                                              634dbe2d had it at 0x2e0500, on the shared tail's code (ping.asm), which every block runs: a DSP
#                                              crash at power-on on a unit, unseen by the runner (it runs its own decoded copy). It has a span of
#                                              its own (spans() refuses an overlap), data_areas() holds the whole layout apart, and every SHARC
#                                              part fails on a write over our code (scripts/sharc_memmap.py)
SMP_LINK_DM = SMP_SCRATCH_DM + 0x180            # the fast link's scratch, then its packet buffer (v0.16)
SMP_POOL_DDR = 0x84000000                    # the pool's directory, then its frames
# v0.18: the DT2 reader's coefficients (dnfw.sampler.program.tables_bytes, from the owner's
# DT2 image) in DDR; each voice's decimator (12 words) in L1, where Waverider's loop was
# v0.86 (LEAN): the DT2 reader's coefficients (256 x 6 + 4 + 1 floats, 6,164 B) in L2, not DDR: every
# 96 kHz tick of every sample voice reads a row of six (and the decimator its four), 384+ DDR accesses
# a voice a block (docs/dsp-cost.md); in the L2 room proven on units, after the main tap
SMP_TABLES_L2 = 0x200A9400
SMP_TABLES_BYTES = 0x1C00
SMP_DEC_DM = SMP_LINK_DM + 0x500                        # 16 x 48 bytes, to 0x2e0080 (W2_RND_DM is 0x2e0100)
# W2's random table (dnfw.waverider.live.rnd_table): Waverider is gone (v0.11), but
# RESONATOR, CZ and GRAN read it here
W2_RND_DM = 0x2E0100                                         # 256 float32 in [0, 1)
# v0.50: the recorder's GAIN (dnfw.sampler.machines.REC_GAIN): a buffer take's dB index (0: none,
# the RECORDER's v0.49 scaling) and its factor, in the gap the decimators leave before W2_RND_DM
REC_GAIN_DM = SMP_DEC_DM + 16 * 48                         # 0x2e0080, 2 words
# PING (docs/ping.md): its code (entered from machine5_live's tail), 16 x 128 bytes
# of state, a few words of scratch, then its tables (dnfw.ping.live.tables_bytes).
# v0.45: PING removed. Only its code address stays in use (ping.asm, now the shared tail);
# PING_STATE_DM, PING_T_DM and PING_TABLES_DDR are no longer loaded or read by anything
# shipped, and are kept only for the retired generators (gen_ping/gran_asm's helpers).
PING_CODE_DM, PING_CODE_SPAN = 0x2E0500, 0x1800
PING_SW = PING_CODE_DM // 2                                  # 0x170280
PING_STATE_DM = PING_CODE_DM + PING_CODE_SPAN                # 0x2e1d00
PING_T_DM = PING_STATE_DM + 16 * 128                         # 0x2e2500: t, then scratch
# GRAN (v0.10): PING's and SHFT's tables moved to DDR, so GRAN's code takes theirs
# in L1 (0x2e2540, where PING's tables were) and its state SHFT's (0x2e4b00)
PING_TABLES_DDR = 0x81210000
GRAN_CODE_DM = PING_T_DM + 0x40                              # 0x2e2540
GRAN_SW = GRAN_CODE_DM // 2                                  # 0x1712a0
GRAN_SCRATCH_DM = 0x2E3A00                                   # 32 words, after GRAN's code
# SHFT (docs/shft.md): its code is in ping.asm; 16 x 256 bytes of state (zeros, so a
# fill block in the stream); its sine and pow2 tables (dnfw.shft.live) in DDR
SHFT_STATE_DM, SHFT_STATE_STRIDE = 0x2E3B00, 256             # after GRAN's code
SHFT_TABLES_DDR = 0x81212000
# GRAN (docs/gran.md, filter type 8): 16 x 128 bytes of state in L1, its tables and
# 16 ring buffers of 32768 float32 (128 KB a track, zeros: a fill block) in DDR
GRAN_STATE_DM, GRAN_STATE_STRIDE = SHFT_STATE_DM + 16 * SHFT_STATE_STRIDE, 128   # 0x2e4b00
# v0.43: the Monomachine machines' render scratch (dnfw.mnm.core.Layout: the decimator's input,
# SID's phases, the coefficients, the words, DPRO's buffers) out of L2 into L1 after GRAN's state:
# every Monomachine voice reads and writes it all through its block (SID about 7,000 accesses,
# DDRW 6,800, docs/dsp-cost.md), and an L1 access costs no more than its instruction. The
# bookkeeping (keys, costs, the voice order, rests, strikes) stays at MNM_SCRATCH_L2.
# 2026-12-19 (audit pass 19): the voice order's words (perc.program.ORD_DM: KEYS .. SMP_I, 0xd0 bytes), after the shared
# tail's code (ping.asm, 182 bytes at PING_CODE_DM) in its zero-padded span, so they load as zeros
ORD_DM = 0x2E0600
MNM_RENDER_DM = 0x2E5400
MNM_RENDER_BYTES = 0x1000                                    # to 0x2e6400 (core.RENDER_BYTES used)
# v0.75: the P-I machines' block scratch (dnfw.md.core.Layout.pi, PI_SCRATCH_WORDS floats), one
# for all voices, after the Monomachine's render scratch: out of each slot's delay area in DDR
# (PI-SD and PI-RS: about 1,800 DDR accesses a block, most of them these arrays)
# v1.14 (budget): DPRO's interpolator words in L1: the 160 a's in the render scratch's unused tail
# (0x2e60d0..0x2e6350), the 160 b's after the plate's words (0x2e6cc0..0x2e6f40)
DP_INTERP_L1 = True
DP_INTERP_DM = MNM_RENDER_DM + 0xCD0                         # 0x2e60d0 (core.RENDER_BYTES = 0xcd0)
DP_INTERP_B_DM = 0x2E6CC0
assert DP_INTERP_B_DM - DP_INTERP_DM == 0xBF0 and DP_INTERP_DM + 640 <= MNM_RENDER_DM + MNM_RENDER_BYTES
assert DP_INTERP_B_DM + 640 <= REGION[1]
# v1.14 (budget): the sample decimator's four coefficients, copied there once a voice block (sampler.program
# render): the 16 bytes after DPRO's a's in the render scratch's tail
SMP_DCOEF_L1 = True
SMP_DCOEF_DM = DP_INTERP_DM + 640                            # 0x2e6350..0x2e6360
assert SMP_DCOEF_DM + 16 <= MNM_RENDER_DM + MNM_RENDER_BYTES
PI_SCRATCH_DM = MNM_RENDER_DM + MNM_RENDER_BYTES             # 0x2e6400
PI_SCRATCH_BYTES = 0x500                                     # to 0x2e6900 (0x800 until 2026-12-27: PI-RC reaches 0x2e6888; md.core.PI_SCRATCH_WORDS)
assert PI_SCRATCH_DM + PI_SCRATCH_BYTES <= SMP_STAGE_DM
GRAN_TABLES_DDR = 0x81214000
GRAN_BUF_DDR, GRAN_BUF_STRIDE = 0x81400000, 0x20000
# v0.26: RESONATOR and CZ are gone (their types are the Monomachine machines', in PERC's
# voice: docs/mnm.md); their L1 code and scratch are zeros, their DDR the Monomachine's:
# its scratch (the decimator's buffers), then 16 slots' own state, 2 KB each

# its tables (from the owner's Monomachine OS) are decoded with the Machinedrum's, after
# the sine (dnfw.md.core.TABLE_LAYOUT["mnm"]), from what the ColdFire sends at power-on

DDR_FLOOR = 0x80600000                       # nothing of ours below this in DDR
IDLE_DM = 0x2DEA00                           # idle_load.asm
IDLE_SW = IDLE_DM // 2                       # 0x16f500
IDLE_STATE_DM = 0x2DE100                     # its save area and counters (state block tail)
COUNT_DM = 0x2DEC00                          # block_count.asm, after idle_load.asm
COUNT_SW = COUNT_DM // 2                     # 0x16f600: the entry JUMP's target, which goes on to PERC
EMARK_DM = 0x2DED00                          # entry_mark.asm: EMUCLK as the handler calls 0x1c2712
EMARK_SW = EMARK_DM // 2                     # 0x16f680
SLIP_DM = 0x2DED80                           # page_slip.asm (v1.06, audit F28): a skipped block flips the page too
SLIP_SW = SLIP_DM // 2                       # 0x16f6c0
L2_LOAD, L2_SW = 0x20000000, 0xB80000        # L2 code: load address 0x20000000 is sw 0xb80000

# stock sites
ENTRY_SW = 0x1C9448                          # i5=dm(-0x18,i6); r10=dm(-0x22,i6)
ENTRY_STOCK = bytes.fromhex("089ce80a089c5e05")
NOP16 = bytes.fromhex("0100")                # the firmware's own 16-bit NOP (sw 0x1c9447)
LOOKUP_DM = 0x25D748                         # frame nibble -> machine type, 8 words
LOOKUP_STOCK = (0, 1, 2, 3, 4, 0, 0, 0)
MACHINE6 = 6                                 # RESONATOR: lookup[6] = 6 (stock 0, FM Tone)
MACHINE7 = 7                                 # CZ: lookup[7] = 7 (stock 0, FM Tone)
# v0.13: the lookup moves to a 16-entry copy in our region (the frame field indexes it
# unmasked, sw 0x1c295d `R2 = DM(I5, M0)` after `I5 = 0x25d748` at sw 0x1c2958), so the
# machine types can grow past 8. The word before it is 0, as stock's is (0x25d744), so a
# frame value of -1 reads FM Tone as before. Types with no engine read 0 (FM Tone).
LOOKUP_SITE_SW = 0x1C2958                    # I5 = 0x25d748
LOOKUP_SITE_STOCK = bytes.fromhex("0f150025d748")   # parcels, MSW first
LOOKUP16_DM = 0x2DEE04                       # 16 words; 0x2dee00 is the [-1] guard (0)
from ..mnm import machines as _mnm_types    # noqa: E402
from ..sampler import machines as _smp_types
from ..smear.params import SMEAR_TYPE        # noqa: E402  (32; no numpy)
MACHINE_TYPES = max(16, max(_mnm_types.TYPES) + 1, max(_smp_types.TYPES) + 1, SMEAR_TYPE + 1)   # v0.26: 17 with a Monomachine machine at 16; v0.44: 18, BOUNCE at 17
SMP_ENGINE_SLOT = 5                          # the engine slot the sample machines borrow
SMP_TYPES = _smp_types.TYPES                 # ONESHOT WERP STRETCH REPITCH GRID SLICE (v0.19); v0.44 BOUNCE (17)
ENGINES = {5: "PERC", 8: "ONESHOT", 12: "GRID"}   # types with an engine of ours
MNM_TYPES = _mnm_types.TYPES                 # v0.26: the Monomachine machines (PERC's voice, so PERC's slot)

IDLE_SITE_SW = 0xB88ABB                      # prvIdleTask's back edge: jump (pc,-0x10)
IDLE_SITE_STOCK = bytes.fromhex("3e07ff00f0ff")
IDLE_RETURN_SW = 0xB88AAB                    # the loop's top: call prvCheckTasksWaitingTermination
CALL_SITE_SW = 0x1C9FB9                      # the handler's `r4 = 0x268438` before `cjump 0x1c2712`
CALL_SITE_STOCK = bytes.fromhex("040f26003884")
# v1.06 (audit F28): the audio task's skip, `IF NOT SZ JUMP (PC, 0xa)` to the JUMP back to its loop,
# becomes `IF NOT SZ JUMP SLIP_SW` (page_slip.asm), which flips the page word and goes back to the loop
SLIP_SITE_SW = 0x1C9FF1
SLIP_SITE_STOCK = bytes.fromhex("300700000a00")
# v0.25: the recorder's preview (dnfw.sampler.program.pvmix). The per-block driver's call of
# 0x1c9d3f (the main mix into the SPORT page): `CJUMP 0x1c9d3f (DB)` and its two delay-slot
# pushes, 18 bytes from sw 0x1c9fd2. The site becomes `JUMP PVMIX_SW`; wr_pvmix ends with
# these same three instructions (absolute: the call, its pushes and its return are stock's).
PVMIX_SITE_SW = 0x1C9FD2
# v1.17: the engine's call of the metronome's click player: `CJUMP 0x1ca84e (DB)` -> `CJUMP CLICK_SW (DB)` (its two pushes
# stay). click.asm gives the player our buffer for the main mix; it is the last 64 bytes of pvmix's room, zeros after it
CLICK_SITE_SW = 0x1C3093
CLICK_SITE_STOCK = bytes.fromhex("04181c004ea8f29fc09f1c009930089c700a")
CLICK_ROOM = 64
CLICK_SW = PVMIX_SW + (PVMIX_ROOM - CLICK_ROOM) // 2
PVMIX_SITE_STOCK = bytes.fromhex("04181c003f9dfe5f00814d18c09f1c00da9f")

# v0.91 (the owner, 2026-12-06: "port the master plate reverb"): plate.asm (wr_plt, docs/plate-reverb.md), Dattorro's
# plate in the stock reverb core's place. The core's call in the stock FX function (`CALL 0xb82d1a (DB)` and its two
# delay-slot pushes, 18 bytes at sw 0xb8370c) becomes `JUMP PLATE_SW`; wr_plt saves the registers it uses, renders a
# block from the stock input stage's 32 samples into the 64 the stock mix stage reads, puts them back and jumps on to
# sw 0xb83715, past the call. Its places, each in room nothing else of ours or stock's uses:
# - code: L2 after the DT2 reader's coefficients, in the room proven on units (to 0x200b0000); its saved registers
#   (29 words) at the room's end;
# - the five short lines (16 KB: the input diffusers and the A side's modulated allpass): L2 64 KB above the stock
#   image, below the Machinedrum's voices;
# - its 48 words: L1, the tail of REGION after the P-I scratch;
# - its state and the long lines (0x100 + 63,488 words): DDR, clear of the Machinedrum's (0x82000000..) and the pool
#   (0x84000000..). The state's first 256 bytes load as zeros, so every power-on starts a fresh instance (it clears
#   its lines 4,096 words a block, silent meanwhile: 17 blocks, 11 ms).
PLATE_L2_LOAD = SMP_TABLES_L2 + SMP_TABLES_BYTES        # 0x200ab000
PLATE_SW = 0xB80000 + (PLATE_L2_LOAD - 0x20000000) // 2    # 0xbd5800
# t9 (USB MULTI + stereo onto v0.94): the stereo R pass's code and data take 0x20098400..0x2009fd80 (their room since
# v0.84-t7), where v0.91 had put the short lines. The lines move to right after the code's 256 bytes of NOPs, to
# 0x200aff80, and the saved registers 128 bytes up, to 0x200afff4: all inside the room proven on units (to 0x200b0000)
PLATE_SAVE_L2 = 0x200AFF80                             # 29 words, to 0x200afff4
PLATE_LINES_L2, PLATE_LINES_BYTES = 0x200ABF80, 0x4000   # to 0x200aff80
PLATE_WORDS_DM = (0x2E6C00, 0x2E6CC0)                  # 48 words (REGION's tail: PI_SCRATCH ends 0x2e6c00)
# (audit pass 41, F96: the lines keep the model's offsets, the short ones' too, to 0x826d2100, and the clear's 17th
# whole chunk ends 8 KB later: all of it ours; this said 0x826ce100)
PLATE_DDR, PLATE_DDR_END = 0x82690000, 0x826D4100      # the state (0x100 B), the lines' offsets, the clear's last chunk
PLATE_SITE_SW = 0xB8370C
PLATE_SITE_STOCK = bytes.fromhex("0418b8001a2dfe5f0281d014c09fb8001437")
PLATE_RESUME_SW = 0xB83715
# stability audit F48, trial AB (pass 18): park.asm (wr_park). entry_mark.asm jumps to it instead of back to the call;
# it writes 4 (MIDI, no engine) into the frame's machine word of each stock voice that has been silent with its gate off
# for PARK_BLOCKS blocks, until its next trigger, then does the displaced load and jumps back to the call. Its code and
# state: L2 between the sample machines' span (v1.08: 0x200b0000..0x200b8000) and PERC's (0x200c0000), where nothing of
# ours or stock's is on main or the stereo line
PARK_L2_LOAD = SMP_L2_LOAD + SMP_L2_SPAN                # 0x200b8000
PARK_SW = 0xB80000 + (PARK_L2_LOAD - 0x20000000) // 2      # 0xbdc000
PARK_ROOM = 0x1000                                       # its code (about 3 KB), then its state
PARK_STATE_L2 = PARK_L2_LOAD + PARK_ROOM                 # 0x200b9000: zeros
PARK_STATE_BYTES = 0x300                                 # (v1.17: FM TONE's kept phases; 0x100 before)
PARK_TYPES = 0                                           # the last stock machine parked: FM TONE alone (v1.17; 3 before)
PARK_PHASE = True                                        # its oscillators' phases stepped on while it is parked
PARK_BLOCKS = 8                                          # quiet blocks before a voice is parked (5.3 ms; gen_park_asm)
# audit F70: and its page (frame slots 25..65) must have stood still for as long as stock's smoothing of it takes: a setting
# goes about 5 % of the way a block, so 192 blocks (128 ms) leave 5e-5 of the step (-85 dB of a change that was itself at most
# -36 dB of the note). A page that moves wakes a parked voice on that block
PARK_STILL = 192


# v1.17: fxrest.asm (docs/fx-rest.md): stock's three send effects rest while they are silent. The engine's three calls of
# them (CJUMP, its two pushes stay) and the plate's end come to it; its code and state follow park.asm's state in L2
FXR_L2_LOAD = PARK_STATE_L2 + PARK_STATE_BYTES           # 0x200b9300
FXR_SW = 0xB80000 + (FXR_L2_LOAD - 0x20000000) // 2


class DspError(ValueError):
    pass


def lookup16() -> bytes:
    """the relocated machine lookup: [-1] = 0, then type -> engine slot: the stock five
    and ours as themselves, the sample machines (8..12) to 5 -- PERC's slot, so the stock
    code takes the one path for them the runner and the instrument have proven (the
    record's +0x1b4 copy indexes 8-entry tables at sw 0x1c299f and in the render code; 8
    and above would read past them). PERC and the sample machines tell themselves apart by
    the frame's own type word; one whose machine has no renderer yet stays silent on that
    slot. Any other type reads 0 (FM Tone), as stock answers 5-7."""
    table = [t if t < 5 or t in ENGINES and t < 8 else
             SMP_ENGINE_SLOT if t in SMP_TYPES or t in MNM_TYPES or t == SMEAR_TYPE else 0 for t in range(MACHINE_TYPES)]
    return struct.pack(f"<{1 + MACHINE_TYPES}I", 0, *table)


def sw_to_load(sw: int) -> int:
    return LOAD_ALIAS + 2 * sw


def dm_to_load(dm: int) -> int:
    return LOAD_ALIAS + dm


def l2_sw_to_load(sw: int) -> int:
    return L2_LOAD + 2 * (sw - L2_SW)


def _code() -> dict:
    if not CODE.exists():
        raise DspError(f"{CODE.name} is missing: run scripts/gen_waverider_sharc.py")
    return json.loads(CODE.read_text(encoding="utf-8"))


def objects() -> dict[str, bytes]:
    """The committed SHARC objects: PERC, the entry JUMP, the stubs, the filters, the machines."""
    spec = _code()
    return {name: sharc_object.load_bytes(bytes.fromhex(spec[name]["object_parcels_be"]))
            for name in ("perc", "smp", "entry_jump", "idle_load", "idle_jump", "block_count",
                         "entry_mark", "emark_jump", "page_slip", "slip_jump", "lookup_ptr", "ping",
                         "pvmix", "pvmix_jump", "click", "click_jump", "plate", "plate_jump", "park", "fxrest", "smear")}


def pvmix_object() -> bytes:
    """wr_pvmix with its last three instructions (48-bit placeholders) replaced by the
    stock's own call of 0x1c9d3f and its delay-slot pushes (section7 checks the stock has
    exactly these at PVMIX_SITE_SW)"""
    code = objects()["pvmix"]
    site = PVMIX_SITE_STOCK
    from ..sampler.program import PVMIX_TAIL
    code, after = code[:-6], code[-6:]          # the JUMP back to the driver stays
    tail = code[-len(PVMIX_SITE_STOCK):]
    for k, w in enumerate(PVMIX_TAIL):
        c = tail[6 * k:6 * k + 6]               # `R0 = imm32` (17a): its low parcels the immediate
        if c[2:4] != (w >> 16).to_bytes(2, "little") or c[4:6] != (w & 0xFFFF).to_bytes(2, "little"):
            raise DspError(f"pvmix.asm's last instructions are not its placeholders ({tail.hex()})")
    return code[:-len(PVMIX_SITE_STOCK)] + site + after


# 2026-12-26 (the owner: "we can port smear if it will fit"): SMEAR, type 32 (dnfw.smear, docs/smear.md): smear.asm, from smp.asm's tail and on
# to ping.asm's. Its code in L2 after fxrest.asm's room, below PERC's; its scratch in the gap after the stereo R pass's
# data, below the Monomachine's; its voices' states in the DDR after the plate's; its tables over the link after the
# Machinedrum's and Monomachine's. Its transform is off (dnfw.smear.ddr.VOC_ON): no lanes, no transform tables
SMEAR_L2_LOAD = 0x200BA000
SMEAR_SW = 0xB80000 + (SMEAR_L2_LOAD - 0x20000000) // 2
SMEAR_ROOM = 0x2A00                          # 10.5 KB, to 0x200bca00
SMEAR_VB_L2, SMEAR_VB_ROOM = 0x2009F000, 0x2800          # the voice's layout (program.VLayout)
SMEAR_SCR_L2 = SMEAR_VB_L2 + SMEAR_VB_ROOM   # 0x200a1800: the stage's words (64 B)
SMEAR_MBOX = SMEAR_SCR_L2 + 0x80             # 16 mailboxes x 128 B, then the guard's 16 cost words
SMEAR_COST = SMEAR_MBOX + 16 * 128
SMEAR_STATE_DDR = 0x82700000                 # 16 x 512 B (each marked by its own magic word)
SMEAR_WIN_DDR = SMEAR_STATE_DDR + 0x4000     # the transform's (never touched while it is off)
SMEAR_TABLES_AT = 0x14000                    # in the link's table area: after the Machinedrum's and Monomachine's 76,200 B
SMEAR_VTABLES_DDR = SMP_POOL_DDR + _smp_types.TABLE_AREA + SMEAR_TABLES_AT


def smear_layout():
    from ..perc import program as PP
    from ..sampler import live as SL
    from ..smear import stage as SG
    lane = (SMEAR_WIN_DDR, SMEAR_WIN_DDR)
    S = SG.SLayout(SMEAR_SCR_L2, SMEAR_MBOX, SMEAR_STATE_DDR, SMEAR_VB_L2, SMEAR_WIN_DDR, SMEAR_VTABLES_DDR, SMEAR_WIN_DDR,
                   (lane, lane), PP.BUFFERS, pairs=SMEAR_WIN_DDR, ready=SMP_POOL_DDR + _smp_types.TABLE_READY, cost=SMEAR_COST,
                   smp_pos=SMP_STATE_DM, glue=SL.layout())
    if S.V.end > SMEAR_VB_L2 + SMEAR_VB_ROOM:
        raise DspError(f"SMEAR's voice layout ends at {S.V.end:#x}, past its room")
    return S


def link_tables(ours: bytes) -> bytes:
    """the tables the ColdFire sends at power-on: OURS (the Machinedrum's and Monomachine's), then SMEAR's at SMEAR_TABLES_AT"""
    from ..smear import ddr as SD
    if len(ours) > SMEAR_TABLES_AT:
        raise DspError(f"the Machinedrum's and Monomachine's tables ({len(ours):,} B) run into SMEAR's")
    return ours + bytes(SMEAR_TABLES_AT - len(ours)) + SD.table_bytes("vtables")


CODE_PAD = 64                                # NOPs (zeros) after each code object: the fetch runs past its end
CODE_L1 = (("idle_load", IDLE_DM), ("block_count", COUNT_DM), ("entry_mark", EMARK_DM), ("page_slip", SLIP_DM), ("ping", PING_CODE_DM))


def data_areas() -> list[tuple[str, int, int]]:
    """Every L1 area our code writes, [lo, hi), and our code there with its padding: (what, lo, hi). None may touch
    another (test_waverider_dsp). Audit F83: a data block put "in a span's zeros" was on the span's code."""
    from ..perc import program as PP
    from ..sampler import stereo as ST
    obj = objects()
    return [(f"code: {n}.asm and its padding", at, at + len(obj[n]) + CODE_PAD) for n, at in CODE_L1] + [
        ("the stereo reader's hot words and frames", ST.HOT2, ST.HOT2_END),
        ("save area, PERC's scratch, the guard's words, idle_load's state", STATE_DM, STATE_DM + STATE_BYTES),
        ("PERC's state", PERC_STATE_DM, PERC_STATE_DM + 16 * PERC_STATE_STRIDE),
        ("the machine lookup", LOOKUP16_DM - 4, LOOKUP16_DM - 4 + len(lookup16())),
        ("sample state", SMP_STATE_DM, SMP_STATE_DM + 16 * SMP_STATE_STRIDE),
        ("sample scratch", SMP_SCRATCH_DM, SMP_SCRATCH_DM + 0x100),
        ("the fast link", SMP_LINK_DM, SMP_LINK_DM + 0x500),
        ("decimators", SMP_DEC_DM, SMP_DEC_DM + 16 * 48),
        ("the recorder's GAIN, preview words, tick buffers", REC_GAIN_DM, 0x2E0500),
        ("the voice order", ORD_DM, ORD_DM + PP.SMP_I - PP.ORD_FIRST + 4),
        ("the stereo reader's words", ST.HOT, ST.HOT_END),
        ("Machinedrum slots", MD_STATE_L2, MD_STATE_L2 + 16 * _md_core().MD_STRIDE),
        ("Monomachine render scratch, DPRO's a's, the decimator's coefficients", MNM_RENDER_DM, MNM_RENDER_DM + MNM_RENDER_BYTES),
        ("P-I scratch", PI_SCRATCH_DM, PI_SCRATCH_DM + PI_SCRATCH_BYTES),
        ("the recorder's staging block", SMP_STAGE_DM, SMP_STAGE_DM + SMP_STAGE_BYTES),
        ("the plate's words", *PLATE_WORDS_DM),
        ("DPRO's b's", DP_INTERP_B_DM, DP_INTERP_B_DM + 640)]


def spans() -> list[tuple[str, int, bytes]]:
    """(what, load address, payload) of every block this adds, in stream order.

    Each payload is zero-padded up to the next span's start (the last to REGION's
    end), so the region is written end to end and every code object is followed by
    at least 64 bytes of zeros (a zero word is a NOP)."""
    obj = objects()
    raw = [
        ("the stereo reader's hot words, a block's frames and R's ticks (zeros; sampler.stereo.HOT2, sampler.program.FRAMES)", REGION[0], b""),
        ("state: save area, PERC scratch, idle_load's counters (zeros)", STATE_DM, bytes(STATE_BYTES)),
        ("PERC state: 16 voices x 128 bytes (zeros)", PERC_STATE_DM, bytes(16 * PERC_STATE_STRIDE)),
        ("idle_load.asm (wr_idle)", IDLE_DM, obj["idle_load"]),
        ("block_count.asm (wr_count)", COUNT_DM, obj["block_count"]),
        ("entry_mark.asm (wr_emark)", EMARK_DM, obj["entry_mark"]),
        ("page_slip.asm (wr_slip; v1.06)", SLIP_DM, obj["page_slip"]),
        ("machine lookup, 16 types ([-1] guard, then the table; v0.13)", LOOKUP16_DM - 4, lookup16()),
        ("sample machines' state: 16 voices x 128 bytes (zeros)", SMP_STATE_DM, bytes(16 * SMP_STATE_STRIDE)),
        ("sample machines' scratch (zeros)", SMP_SCRATCH_DM, bytes(0x100)),
        ("the fast link's scratch and packet buffer (zeros; v0.16)", SMP_LINK_DM, bytes(0x500)),
        ("sample machines' decimators: 16 voices x 48 bytes (zeros; v0.18)", SMP_DEC_DM, bytes(16 * 48)),
        ("the recorder's GAIN: index, factor (zeros; v0.50)", REC_GAIN_DM, bytes(8)),
        ("the stepped preview's words and stereo's pvw, then ANY's L1 copy and STCTR (zeros; v0.85, t9; F52)", REC_GAIN_DM + 16, bytes(32)),
        # v0.45: PING removed: ping.asm is the shared tail alone (still at PING_SW; every
        # machine of ours returns through it). PING's state span went with it; the stub pads
        # with zeros to REGION's end, so those bytes still load as zeros.
        ("ping.asm (wr_ping: the shared tail)", PING_CODE_DM, obj["ping"]),
        ("the recorder's staging block, 64 floats (zeros; audit F83)", SMP_STAGE_DM, bytes(SMP_STAGE_BYTES)),
    ]
    out = []
    for k, (what, at, payload) in enumerate(raw):
        end = raw[k + 1][1] if k + 1 < len(raw) else REGION[1]
        if len(payload) > end - at:
            raise DspError(f"{what} ({len(payload)} bytes) does not fit before {end:#x}")
        if "asm" in what and end - at - len(payload) < 64:
            raise DspError(f"{what} leaves fewer than 64 bytes of NOP padding")
        out.append((what, dm_to_load(at), payload + bytes(end - at - len(payload))))
    return out


def _shft_tables() -> bytes:
    from ..shft import live as shft_live
    return shft_live.tables_bytes()[0]


def _md_core():
    from ..md import core
    return core


def _perc_tables() -> bytes:
    from ..perc import machines as perc_machines
    return perc_machines.tables_bytes()[0]


def _exp2_shipped() -> int:
    from ..perc import machines as perc_machines
    return 4 * perc_machines.EXP2_SEEDS


def _exp2_bytes() -> int:
    from ..perc import machines as perc_machines
    return 4 * perc_machines.EXP2_N


def _worst() -> bytes:
    from ..perc import costs
    return costs.table_bytes()


def ddr_spans() -> list[tuple[str, int, bytes]]:
    """(what, load address, payload) of each DDR span (load address = address): the
    machines' and filters' state (zeros, so fill blocks) and tables."""
    return [
        # (v0.45: "PING tables" at PING_TABLES_DDR dropped with PING)
        # v0.31: PERC's amp modulation (AMD) reads SHFT's sine here (dnfw.perc.live.layout).
        # v0.28 dropped this span with SHFT, so AMD read whatever the DDR held: on the
        # instrument any AMD above 0 silenced everything until a reboot (users' reports on
        # v0.29 and v0.30). The sine only; test_waverider_dsp checks every table PERC reads
        # is loaded by a span.
        ("PERC's amp-modulation sine (SHFT's table, kept for AMD)", SHFT_TABLES_DDR, _perc_sine()),
        # v1.17: the 2^x table's first octave; PERC's first block makes the rest of it (perc.machines.exp2_fill)
        ("PERC tables: 2^x, its first octave", PERC_TABLES_DDR, _perc_tables()[:_exp2_shipped()]),
        ("PERC tables: tan", PERC_TABLES_DDR + _exp2_bytes(), _perc_tables()[_exp2_bytes():]),
        ("each PERC and Monomachine machine's worst block, cycles (v1.06; dnfw.perc.costs)", WORST_DDR, _worst()),
        ("Machinedrum sine and tables (zeros: the DSP decodes them; v0.24)", MD_TABLES_DDR,
         bytes(_md_core().TABLE_LAYOUT[_md_core().SHIPPED][0])),
        # v0.26: what ships (the host's pitch table and zpack) comes over the fast link from
        # the ColdFire at power-on (dnfw.mods.waverider's table chunk): not in this stream
        ("Machinedrum P-I delay lines: 16 slots x 8 KB (zeros; v0.32)", MD_DELAY_DDR,
         bytes(16 * _md_core().PI_DELAY_STRIDE)),
        ("sample pool: its empty directory's magic and count (v0.17: no test sounds; the +Drive's load in)",
         SMP_POOL_DDR, _smp_pool()[:8]),
        ("sample pool: the rest of its directory and names (zeros)", SMP_POOL_DDR + 8,
         bytes(len(_smp_pool()) - 8)),
        # v0.91: the plate's state header (its magic, the clearing counter ..): zeros, a fresh instance at power-on
        ("the plate reverb's state header (zeros; v0.91)", PLATE_DDR, bytes(0x100))]


def _perc_sine() -> bytes:
    from ..shft import live as SL
    data, at = SL.tables_bytes()
    # v1.17: one turn and its first point again, all that AMD reads (perc.machines.sin_: index to 255.999, and the
    # next); SHFT's quarter turn after it, for a cosine, went with SHFT
    return data[at["sin"]:at["sin"] + 4 * (SL.SIN_N + 1)]


def _smp_tables() -> bytes:
    from ..sampler import program as smp_program
    return smp_program.tables_bytes()


def _smp_pool() -> bytes:
    from ..sampler import live as smp_live
    # v0.17: the Machinedrum's tables needed the DSP image's room, and since v0.16 the
    # +Drive holds the owner's own samples: the build ships an empty pool (the runner puts
    # the test sounds in itself, as the ColdFire's loader would)
    return smp_live.pool_bytes([], SMP_POOL_DDR)


def l2_spans() -> list[tuple[str, int, bytes]]:
    """(what, load address, payload) of what goes in L2: PERC's code, then the sample
    machines', each zero-padded to its span (so at least 64 bytes of NOPs after it)."""
    obj = objects()
    out = []
    for what, name, at, span in (("perc.asm (wr_perc), in L2", "perc", PERC_L2_LOAD, PERC_L2_SPAN),
                                 ("smp.asm (wr_smp), in L2", "smp", SMP_L2_LOAD, SMP_L2_SPAN)):
        code = obj[name]
        if span - len(code) < 64:
            raise DspError(f"{name}.asm ({len(code)} bytes) leaves fewer than 64 bytes of its L2 span")
        out.append((what, at, code + bytes(span - len(code))))
    # v0.32: the voices' working state (zeros)
    if MD_STATE_L1:                             # in L1: zeros from the shared tail's padded span
        if not (PING_CODE_DM + len(obj["ping"]) + 64 <= MD_STATE_L2
                and MD_STATE_L2 + 16 * _md_core().MD_STRIDE <= MNM_RENDER_DM):
            raise DspError("the Machinedrum voices' slots do not fit between the shared tail and the Monomachine's render scratch")
    else:
        out.append(("Machinedrum voices: 16 slots x 1 KB, in L2 (zeros; v0.32)", MD_STATE_L2,
                    bytes(16 * _md_core().MD_STRIDE)))
    out.append(("Monomachine scratch and the voice order, in L2 (zeros; v0.32)", MNM_SCRATCH_L2,
                bytes(MNM_SCRATCH_BYTES)))
    out.append(("the DPRO tables' room in L2 (zeros, filled by the build; v0.36)", MNM_DT_L2,
                bytes(MNM_DT_BYTES)))
    out.append(("the main mix's tap for the recorder's MAIN, in L2 (zeros; v0.37)", MAIN_TAP_L2,
                bytes(MAIN_TAP_BYTES)))
    tb = _smp_tables()
    if len(tb) > SMP_TABLES_BYTES or SMP_TABLES_L2 < MAIN_TAP_L2 + MAIN_TAP_BYTES:
        raise DspError(f"the DT2 reader's coefficients ({len(tb)} B) do not fit their L2 room")
    out.append(("the DT2 sample reader's coefficients, in L2 (from the owner's DT2 image; v0.18; L2 since v0.86)",
                SMP_TABLES_L2, tb))
    # v0.91: the plate reverb's code and 256 bytes of NOPs (its saved registers, at the room's end, need no load:
    # it writes them before it reads them; the DSP's 1 MiB upload is the tighter limit)
    code = obj["plate"]
    if (PLATE_L2_LOAD < SMP_TABLES_L2 + SMP_TABLES_BYTES or PLATE_LINES_L2 - PLATE_L2_LOAD - len(code) < 256
            or PLATE_LINES_L2 + PLATE_LINES_BYTES > PLATE_SAVE_L2 or PLATE_SAVE_L2 + 4 * 29 > 0x200B0000):
        raise DspError(f"plate.asm ({len(code)} bytes) leaves fewer than 256 bytes of its L2 room")
    out.append(("plate.asm (wr_plt), in L2 (v0.91)", PLATE_L2_LOAD, code + bytes(256)))
    if _smp_types.STEREO:                       # stereo stage 3: the R pass's code and its data (zeros)
        from ..sampler import stereo as ST
        code = stereo_object()
        room = PVMIX_L2_LOAD - ST.CODE_L2
        if room - len(code) < 64:
            raise DspError(f"stereo.asm ({len(code)} bytes) leaves fewer than 64 bytes of its L2 room")
        pv, ck = pvmix_object(), obj["click"]
        if len(ck) > CLICK_ROOM - 48:
            raise DspError(f"click.asm ({len(ck)} bytes) leaves fewer than 48 bytes of its room")
        if PVMIX_L2_LOAD + PVMIX_ROOM != ST.DATA_L2 or PVMIX_ROOM - CLICK_ROOM - len(pv) < 64:
            raise DspError(f"pvmix.asm ({len(pv)} bytes) leaves fewer than 64 bytes of its room, or is not where it is thought")
        out.append(("stereo.asm (the R pass), then pvmix.asm and click.asm, in L2", ST.CODE_L2,
                    code + bytes(room - len(code)) + pv + bytes(PVMIX_ROOM - CLICK_ROOM - len(pv)) + ck + bytes(CLICK_ROOM - len(ck))))
        out.append(("the R pass's state, blocks and saves, in L2 (zeros)", ST.DATA_L2, bytes(ST.DATA_BYTES)))
        # t9: nothing of the plate's (code, lines, saves) inside the R pass's room
        for lo, hi in ((PLATE_L2_LOAD, PLATE_L2_LOAD + len(obj["plate"]) + 256),
                       (PLATE_LINES_L2, PLATE_LINES_L2 + PLATE_LINES_BYTES), (PLATE_SAVE_L2, PLATE_SAVE_L2 + 4 * 29)):
            if lo < ST.DATA_L2 + ST.DATA_BYTES and ST.CODE_L2 < hi:
                raise DspError(f"the plate's {lo:#x}..{hi:#x} overlaps the stereo R pass's room")
    else:
        # 2027-01-01: pvmix.asm and click.asm were sent inside the stereo span alone, so a build with SM.STEREO 0 called
        # click's address (CLICK_SITE_SW) with nothing of ours there: the DSP stopped in its first block
        pv, ck = pvmix_object(), obj["click"]
        if len(ck) > CLICK_ROOM - 48 or PVMIX_ROOM - CLICK_ROOM - len(pv) < 64:
            raise DspError(f"pvmix.asm ({len(pv)} bytes) or click.asm ({len(ck)} bytes) leaves too little of its room")
        # (click ends in a JUMP: 12 instructions' worth of loaded words must follow it, PRM 4-14; with stereo the R pass's
        # zeros do, here 128 bytes of our own)
        out.append(("pvmix.asm and click.asm, in L2, and 128 bytes of NOPs", PVMIX_L2_LOAD,
                    pv + bytes(PVMIX_ROOM - CLICK_ROOM - len(pv)) + ck + bytes(CLICK_ROOM - len(ck)) + bytes(128)))
    # audit F48, trial AB: park.asm's code, NOPs to its state, its state (zeros)
    code = obj["park"]
    if PARK_ROOM - len(code) < 64:
        raise DspError(f"park.asm ({len(code)} bytes) leaves fewer than 64 bytes of its L2 room")
    out.append(("park.asm (wr_park) and its state, in L2 (audit F48, trial AB)", PARK_L2_LOAD,
                code + bytes(PARK_ROOM - len(code)) + bytes(PARK_STATE_BYTES)))
    from . import fxrest as FX
    code = obj["fxrest"]
    if FX.LOAD != FXR_L2_LOAD or FX.ROOM - len(code) < 64:
        raise DspError(f"fxrest.asm ({len(code)} bytes) leaves fewer than 64 bytes of its L2 room, or is not where fxrest.py has it")
    out.append(("fxrest.asm (wr_fxrest) and its state, in L2 (v1.17)", FXR_L2_LOAD,
                code + bytes(FX.ROOM - len(code)) + FX.state_bytes()))
    code = obj["smear"]
    if SMEAR_ROOM - len(code) < 256 or SMEAR_L2_LOAD < FXR_L2_LOAD + 0x500 or SMEAR_L2_LOAD + SMEAR_ROOM > PERC_L2_LOAD:
        raise DspError(f"smear.asm ({len(code)} bytes) leaves fewer than 256 bytes of its L2 room")
    out.append(("smear.asm (wr_smr), in L2", SMEAR_L2_LOAD, code + bytes(256)))
    out.append(("SMEAR's stage words, mailboxes and costs, in L2 (zeros)", SMEAR_SCR_L2, bytes(SMEAR_COST + 128 - SMEAR_SCR_L2)))   # (.. and 16 words never written: the gate's control points the costs there)
    return out


def fxrest_jumps() -> list[tuple[int, bytes, bytes]]:
    """(site sw, the stock CJUMP there, ours) for each send effect"""
    from . import fxrest as FX
    out = []
    for e, j in zip(FX.EFFECTS, _code()["fxrest_jumps"], strict=True):
        stock = sharc_object.load_bytes(bytes.fromhex(f"180400{e.stock:06x}"))
        ours = sharc_object.load_bytes(bytes.fromhex(j["object_parcels_be"]))
        if int(j["at_sw"], 16) != e.site or len(ours) != len(stock):
            raise DspError(f"the {e.name}'s jump is not one CJUMP at sw {e.site:#x}")
        out.append((e.site, stock, ours))
    return out


def stereo_object() -> bytes:
    spec = _code()
    return sharc_object.load_bytes(bytes.fromhex(spec["stereo"]["object_parcels_be"]))


def stereo_jumps() -> list[tuple[int, bytes, bytes]]:
    """(call site sw, the stock CJUMP there, ours): each of the chain's stage calls (ST.SITES),
    pointed at its stage's wrapper in stereo.asm"""
    from ..sampler import stereo as ST
    spec = _code()
    out = []
    jumps = spec["stereo_jumps"]
    if len(jumps) != len(ST.SITES) + 5:
        raise DspError("the stereo jumps are not the stage calls, the four hooks and the comb's call")
    for (site, k), j in zip(ST.SITES, jumps, strict=False):
        target = ST.STAGES[k][1]
        stock = sharc_object.load_bytes(bytes.fromhex(f"180400{target:06x}"))
        ours = sharc_object.load_bytes(bytes.fromhex(j["object_parcels_be"]))
        if int(j["at_sw"], 16) != site or len(ours) != len(stock):
            raise DspError(f"the stereo jump for sw {site:#x} is not one CJUMP there")
        out.append((site, stock, ours))
    # stage 4: the sum hook displaces one 48-bit load (the hook performs it)
    for (site, stock_hex), j in zip(((ST.MID_SITE, "010f804f0000"), (ST.SUM_PRE_SITE, "040f3a418e06"),
                                     (ST.SUM_POST_SITE, "120f250068b7"), (ST.PAN_SITE, "221420000000")),
                                    jumps[len(ST.SITES):len(ST.SITES) + 4], strict=True):
        ours = sharc_object.load_bytes(bytes.fromhex(j["object_parcels_be"]))
        if int(j["at_sw"], 16) != site or len(ours) != 6:
            raise DspError(f"the stereo sum hook for sw {site:#x} is not one JUMP there")
        out.append((site, bytes.fromhex(stock_hex), ours))
    # v0.84-t7: the comb filters' call (sw 0x1c9c08) to their own wrapper
    j = jumps[len(ST.SITES) + 4]
    stock = sharc_object.load_bytes(bytes.fromhex(f"180400{ST.COMB_TARGET:06x}"))
    ours = sharc_object.load_bytes(bytes.fromhex(j["object_parcels_be"]))
    if int(j["at_sw"], 16) != ST.COMB_SITE or len(ours) != len(stock):
        raise DspError(f"the stereo jump for sw {ST.COMB_SITE:#x} is not one CJUMP there")
    out.append((ST.COMB_SITE, stock, ours))
    return out


def _check_l2(stock: bytes, span_list) -> None:
    blocks = [b for b in bootstream.walk(stock).blocks if b.count]
    for what, at, payload in span_list:
        lo, hi = at, at + len(payload)
        if lo < L2_IMAGE_END + 0x10000 or hi > L2_NOCACHE - 0x10000:
            raise DspError(f"{what} at {lo:#x}..{hi:#x} is outside {L2_IMAGE_END + 0x10000:#x}.."
                           f"{L2_NOCACHE - 0x10000:#x} (64 KB clear of the stock image and the "
                           "non-cacheable window)")
        for b in blocks:
            if b.target < hi and lo < b.target + b.count:
                raise DspError(f"{what} overlaps the stock block at {b.target:#x}")
    for b in blocks:
        if 0x20000000 <= b.target < 0x20100000 and b.target + b.count > L2_IMAGE_END:
            raise DspError(f"the stock block at {b.target:#x} ends past L2_IMAGE_END")


def _gran_tables() -> bytes:
    from ..grain import live as gran_live
    return gran_live.tables_bytes()[0]


def _check_ddr(stock: bytes, span_list) -> None:
    blocks = [b for b in bootstream.walk(stock).blocks if b.count]
    for what, at, payload in span_list:
        lo, hi = at, at + len(payload)
        if lo < DDR_FLOOR or hi > 0x88000000:
            raise DspError(f"{what} at {lo:#x} is outside {DDR_FLOOR:#x}..0x88000000")
        for b in blocks:
            if b.target < hi and lo < b.target + b.count:
                raise DspError(f"{what} overlaps the stock block at {b.target:#x}")
    ordered = sorted((at, at + len(p), w) for w, at, p in span_list)
    for (a0, a1, w0), (b0, b1, w1) in zip(ordered, ordered[1:]):
        if b0 < a1:
            raise DspError(f"{w0} and {w1} overlap")


def placements() -> list[dict]:
    out = [{"what": what, "load_address": f"{at:#010x}", "dm_byte": f"{at - LOAD_ALIAS:#08x}",
            "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
           for what, at, payload in spans() + ddr_spans() + l2_spans()]
    obj = objects()
    out += [{"what": f"patch: entry JUMP {COUNT_SW:#x} (the block counter, then PERC) + NOP at sw 0x1c9448",
             "load_address": f"{sw_to_load(ENTRY_SW):#010x}",
             "bytes": len(obj["entry_jump"]) + len(NOP16),
             "stock": ENTRY_STOCK.hex(), "new": (obj["entry_jump"] + NOP16).hex()},
            {"what": f"patch: the machine lookup's base at sw {LOOKUP_SITE_SW:#x}, I5 = 0x25d748 -> "
                     f"{LOOKUP16_DM:#x} (16 types)",
             "load_address": f"{sw_to_load(LOOKUP_SITE_SW):#010x}", "bytes": 6,
             "stock": sharc_object.load_bytes(LOOKUP_SITE_STOCK).hex(), "new": obj["lookup_ptr"].hex()},
            {"what": f"patch: the idle loop's back edge at sw {IDLE_SITE_SW:#x} -> JUMP {IDLE_SW:#x}",
             "load_address": f"{l2_sw_to_load(IDLE_SITE_SW):#010x}", "bytes": len(obj["idle_jump"]),
             "stock": IDLE_SITE_STOCK.hex(), "new": obj["idle_jump"].hex()},
            {"what": f"patch: the driver's call of 0x1c9d3f at sw {PVMIX_SITE_SW:#x} -> JUMP {PVMIX_SW:#x} "
                     "(the recorder's preview, then the same call)",
             "load_address": f"{sw_to_load(PVMIX_SITE_SW):#010x}", "bytes": len(PVMIX_SITE_STOCK),
             "stock": PVMIX_SITE_STOCK.hex(), "new": (obj["pvmix_jump"] + PVMIX_SITE_STOCK[6:]).hex()},
            {"what": f"patch: the engine's call of the click player at sw {CLICK_SITE_SW:#x}: CJUMP 0x1ca84e -> {CLICK_SW:#x} "
                     "(the same player, into our buffer; v1.17)",
             "load_address": f"{sw_to_load(CLICK_SITE_SW):#010x}", "bytes": len(CLICK_SITE_STOCK),
             "stock": CLICK_SITE_STOCK.hex(), "new": (obj["click_jump"] + CLICK_SITE_STOCK[6:]).hex()},
            {"what": f"patch: the stock reverb core's call at sw {PLATE_SITE_SW:#x} -> JUMP {PLATE_SW:#x} "
                     "(the plate reverb, then back past the call; v0.91)",
             "load_address": f"{l2_sw_to_load(PLATE_SITE_SW):#010x}", "bytes": len(PLATE_SITE_STOCK),
             "stock": PLATE_SITE_STOCK.hex(), "new": (obj["plate_jump"] + PLATE_SITE_STOCK[6:]).hex()}]
    return out


def _check_free(stock: bytes, span_list) -> None:
    blocks = [b for b in bootstream.walk(stock).blocks if b.count]
    for what, at, payload in span_list:
        lo, hi = at, at + len(payload)
        if not (dm_to_load(REGION[0]) <= lo and hi <= dm_to_load(REGION[1])):
            raise DspError(f"{what} at {lo:#x} leaves the block-1 region {REGION}")
        for b in blocks:
            if b.target < hi and lo < b.target + b.count:
                raise DspError(f"{what} at {lo:#x}+{len(payload):#x} overlaps the stock "
                               f"block at {b.target:#x}+{b.count:#x}")
    if not (STOCK_BLOCK1_END <= REGION[0] and REGION[1] <= DM_CACHE_32K):
        raise DspError(f"the region {REGION} is not between block 1's last stock byte and a 32 KB DM cache")
    ordered = sorted((at, at + len(p), w) for w, at, p in span_list)
    for (a0, a1, w0), (b0, b1, w1) in zip(ordered, ordered[1:]):
        if b0 < a1:
            raise DspError(f"{w0} and {w1} overlap")


IDLE_STATE_BYTES = 0x40                      # idle: saves, LAST, total, passes, BEFORE, AFTER; count: blocks, saves, MARK; MARK0


def idle_spans() -> list[tuple[str, int, bytes]]:
    """The idle stub's own blocks: its zeroed state, and its code padded to table 0."""
    code = objects()["idle_load"]
    end = COUNT_DM                           # block_count.asm follows (W5: tables are in DDR)
    if end - IDLE_DM - len(code) < 64:
        raise DspError("idle_load.asm leaves fewer than 64 bytes of NOP padding")
    return [("idle_load state (zeros)", dm_to_load(IDLE_STATE_DM), bytes(IDLE_STATE_BYTES)),
            ("idle_load.asm (wr_idle)", dm_to_load(IDLE_DM), code + bytes(end - IDLE_DM - len(code)))]


def _check_stock(stock: bytes) -> None:
    digest = hashlib.sha256(stock).hexdigest()
    if digest != STOCK_SHA256:
        raise DspError(f"section 7 sha256 {digest[:12]}... is not stock DN2 1.11's "
                       f"({STOCK_SHA256[:12]}...)")


def _check_idle_site(stock: bytes, obj: dict) -> None:
    if len(obj["idle_jump"]) != len(IDLE_SITE_STOCK):
        raise DspError(f"the idle JUMP is {len(obj['idle_jump'])} bytes, not {len(IDLE_SITE_STOCK)}")
    if bootstream.read_span(stock, l2_sw_to_load(IDLE_SITE_SW), len(IDLE_SITE_STOCK)) != IDLE_SITE_STOCK:
        raise DspError("sw 0xb88abb is not the stock idle loop's `jump (pc,-0x10)`")


# A run of zeros this long or longer inside a payload goes into the stream as a fill
# block (16 bytes, no payload) instead of as bytes. The stock stream does exactly this
# into the same L1 block (e.g. 36 bytes at 0x2dd328): the memory after boot is the
# same, byte for byte, and the stream is shorter -- the DSP upload budget is the
# stream's length (2026-10-14).
FILL_MIN = 36                                # v1.17 (was 64): a fill inside a payload costs two 16-byte headers


def _joined(span_list) -> list[tuple[int, bytes]]:
    """The spans in address order, each run that touches as one (v1.17). The loader writes the same bytes
    to the same places; one fill block then does for neighbours that are all zeros. Spans that do not touch
    are never joined: what lies between them stays unwritten."""
    out: list[tuple[int, bytes]] = []
    for at, payload in sorted((at, payload) for _, at, payload in span_list):
        if out and out[-1][0] + len(out[-1][1]) == at:
            out[-1] = (out[-1][0], out[-1][1] + payload)
        else:
            out.append((at, payload))
    return out


def _blocks(at: int, payload: bytes) -> bytes:
    """`payload` at load address `at`, as payload blocks with every 4-aligned run of
    at least FILL_MIN zero bytes as a fill block."""
    out, i, n, start = [], 0, len(payload), 0
    while i < n:
        if i % 4 == 0 and payload[i] == 0:
            j = i
            while j < n and payload[j] == 0:
                j += 1
            k = i + ((j - i) // 4) * 4           # whole words only
            if k - i >= FILL_MIN:
                if start < i:
                    out.append(bootstream.block(at + start, payload[start:i]))
                out.append(bootstream.block(at + i, flags=bootstream.FLAG_FILL, count=k - i))
                start = i = k
                continue
            i = max(j, i + 1)
        else:
            i += 1
    if start < n:
        out.append(bootstream.block(at + start, payload[start:]))
    return b"".join(out)


def _finish(out: bytearray) -> bytes:
    result = bytes(out)
    walked = bootstream.walk(result)
    if not walked.complete or walked.stopped_at != len(result):
        raise DspError(f"the result does not walk as a boot stream ({walked.reason})")
    return result


def section7_idle_only(stock: bytes) -> bytes:
    """Stock DN2 1.11's section 7 plus the idle-time stub and nothing else: the stock
    engine, measured. Refuses anything but stock."""
    _check_stock(stock)
    obj = objects()
    _check_idle_site(stock, obj)
    added = idle_spans()
    _check_free(stock, added)
    out = bytearray(bootstream.insert_before_final(
        stock, b"".join(bootstream.block(at, payload) for _, at, payload in added)))
    bootstream.write_span(out, l2_sw_to_load(IDLE_SITE_SW), obj["idle_jump"])
    return _finish(out)


def code_at(image: bytes, sw: int) -> bytes:
    """the six bytes the boot stream IMAGE loads at short-word address SW (b"" if it loads none there)"""
    at = l2_sw_to_load(sw) if sw >= L2_SW else sw_to_load(sw)
    try:
        return bootstream.read_span(image, at, 6)
    except Exception:                           # noqa: BLE001  (nothing loaded there)
        return b""


def _check_calls_land(image: bytes) -> None:
    """2027-01-01: each jump we patch into stock's code must reach code the image loads (click.asm was once left out of a
    build without stereo while its call stayed: the DSP stopped in its first block). An absolute JUMP or CJUMP's target
    is its low 24 bits"""
    obj = objects()
    sites = [(n, obj[n]) for n in sorted(obj) if n.endswith("_jump")]
    sites += [(f"sw {at:#x}", ours) for at, _s, ours in fxrest_jumps()]
    if _smp_types.STEREO:
        sites += [(f"sw {at:#x}", ours) for at, _s, ours in stereo_jumps()]
    for what, b in sites:
        sw = b[2] << 16 | b[5] << 8 | b[4]
        if not any(code_at(image, sw)):
            raise DspError(f"{what} jumps to sw {sw:#x}, where the image loads no code")


def section7(stock: bytes) -> bytes:
    """DN2 1.11's section 7 -> the mod's. Refuses anything else."""
    digest = hashlib.sha256(stock).hexdigest()
    if digest != STOCK_SHA256:
        raise DspError(f"section 7 sha256 {digest[:12]}... is not stock DN2 1.11's "
                       f"({STOCK_SHA256[:12]}...)")
    obj = objects()
    entry = obj["entry_jump"] + NOP16
    if len(entry) != len(ENTRY_STOCK):
        raise DspError(f"the entry patch is {len(entry)} bytes, not {len(ENTRY_STOCK)}")
    if bootstream.read_span(stock, sw_to_load(ENTRY_SW), len(ENTRY_STOCK)) != ENTRY_STOCK:
        raise DspError("sw 0x1c9448 is not the stock `i5=dm(-0x18,i6); r10=dm(-0x22,i6)`")
    if len(obj["idle_jump"]) != len(IDLE_SITE_STOCK):
        raise DspError(f"the idle JUMP is {len(obj['idle_jump'])} bytes, not {len(IDLE_SITE_STOCK)}")
    if bootstream.read_span(stock, l2_sw_to_load(IDLE_SITE_SW), len(IDLE_SITE_STOCK)) != IDLE_SITE_STOCK:
        raise DspError("sw 0xb88abb is not the stock idle loop's `jump (pc,-0x10)`")
    if bootstream.read_span(stock, sw_to_load(CALL_SITE_SW), len(CALL_SITE_STOCK)) != CALL_SITE_STOCK:
        raise DspError("sw 0x1c9fb9 is not the stock `r4 = 0x268438`")
    if bootstream.read_span(stock, sw_to_load(PVMIX_SITE_SW), len(PVMIX_SITE_STOCK)) != PVMIX_SITE_STOCK:
        raise DspError("sw 0x1c9fd2 is not the stock `CJUMP 0x1c9d3f (DB)` and its two pushes")
    if len(obj["pvmix_jump"]) != 6:
        raise DspError("the preview's JUMP is not one 48-bit instruction")
    if bootstream.read_span(stock, sw_to_load(CLICK_SITE_SW), len(CLICK_SITE_STOCK)) != CLICK_SITE_STOCK:
        raise DspError("sw 0x1c3093 is not the stock `CJUMP 0x1ca84e (DB)` and its two pushes")
    if len(obj["click_jump"]) != 6:
        raise DspError("the click's CJUMP is not one 48-bit instruction")
    if bootstream.read_span(stock, l2_sw_to_load(PLATE_SITE_SW), len(PLATE_SITE_STOCK)) != PLATE_SITE_STOCK:
        raise DspError(f"sw {PLATE_SITE_SW:#x} is not the stock reverb core's `CALL 0xb82d1a (DB)` and its pushes")
    if len(obj["plate_jump"]) != 6:
        raise DspError("the plate's JUMP is not one 48-bit instruction")
    if len(obj["emark_jump"]) != len(CALL_SITE_STOCK):
        raise DspError(f"the entry-mark JUMP is {len(obj['emark_jump'])} bytes, not {len(CALL_SITE_STOCK)}")
    if bootstream.read_span(stock, sw_to_load(SLIP_SITE_SW), len(SLIP_SITE_STOCK)) != SLIP_SITE_STOCK:
        raise DspError("sw 0x1c9ff1 is not the stock audio task's `IF NOT SZ JUMP (PC, 0xa)`")
    if len(obj["slip_jump"]) != len(SLIP_SITE_STOCK):
        raise DspError(f"the page-slip JUMP is {len(obj['slip_jump'])} bytes, not {len(SLIP_SITE_STOCK)}")
    for site, stock_j, _ours in fxrest_jumps():
        if bootstream.read_span(stock, sw_to_load(site), len(stock_j)) != stock_j:
            raise DspError(f"sw {site:#x} is not stock's call of a send effect")
    lookup = struct.unpack("<8I", bootstream.read_span(stock, dm_to_load(LOOKUP_DM), 32))
    if lookup != LOOKUP_STOCK:
        raise DspError(f"the machine lookup is {lookup}, not stock {LOOKUP_STOCK}")
    if bootstream.read_span(stock, sw_to_load(LOOKUP_SITE_SW), 6) != sharc_object.load_bytes(LOOKUP_SITE_STOCK):
        raise DspError("sw 0x1c2958 is not the stock `I5 = 0x25d748`")
    if len(obj["lookup_ptr"]) != 6:
        raise DspError("the lookup pointer patch is not one 48-bit instruction")
    added = spans()
    _check_free(stock, added)
    ddr = ddr_spans()
    _check_ddr(stock, ddr)
    l2 = l2_spans()
    _check_l2(stock, l2)

    out = bytearray(bootstream.insert_before_final(
        stock, b"".join(_blocks(at, payload) for at, payload in _joined(added + ddr + l2))))
    bootstream.write_span(out, sw_to_load(ENTRY_SW), entry)
    bootstream.write_span(out, sw_to_load(LOOKUP_SITE_SW), obj["lookup_ptr"])
    bootstream.write_span(out, l2_sw_to_load(IDLE_SITE_SW), obj["idle_jump"])
    bootstream.write_span(out, sw_to_load(CALL_SITE_SW), obj["emark_jump"])
    bootstream.write_span(out, sw_to_load(SLIP_SITE_SW), obj["slip_jump"])      # v1.06: audit F28
    bootstream.write_span(out, sw_to_load(PVMIX_SITE_SW), obj["pvmix_jump"])
    bootstream.write_span(out, sw_to_load(CLICK_SITE_SW), obj["click_jump"])    # v1.17: the metronome after the MAIN tap
    bootstream.write_span(out, l2_sw_to_load(PLATE_SITE_SW), obj["plate_jump"])    # v0.91: the plate reverb
    for site, _stock_j, ours in fxrest_jumps():                                  # v1.17: silent send effects rest
        bootstream.write_span(out, sw_to_load(site), ours)
    if _smp_types.STEREO:                       # stereo stage 3: the chain's stage calls -> the R pass
        for site, stock_call, ours in stereo_jumps():
            if bootstream.read_span(stock, sw_to_load(site), len(stock_call)) != stock_call:
                raise DspError(f"sw {site:#x} is not the stock stage call")
            bootstream.write_span(out, sw_to_load(site), ours)
    result = bytes(out)
    walked = bootstream.walk(result)
    if not walked.complete or walked.stopped_at != len(result):
        raise DspError(f"the result does not walk as a boot stream ({walked.reason})")
    _check_calls_land(result)
    return result
