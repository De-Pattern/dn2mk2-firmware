"""The Digitakt II's sample machines on the DN2 (docs/sampler.md): what they are and
where their controls sit.

The machines are the DT2's own -- ONESHOT, WERP, STRETCH, REPITCH, GRID, in the DT2's
MACHINE SEL order (DT2 1.17 MAIN OS, the list at 0x4020ef78) -- as machine types 8..12
of the DN2. Their controls and ranges are read from the DT2's parameter descriptors
(0x401eb76c.., docs/dt2-port-map.md); the DSP code is our own (dnfw.sampler.program),
since the DT2's is built around its own engine.

Like every machine of ours, a sample machine's controls are WaveTone records: their
values travel in the frame like any machine parameter, and are p-lockable, LFO
destinations, and saved with the sound. Each control is placed on a record whose range
and default suit it (a DT2 default of "full" on a record whose default is its top).
"""

from __future__ import annotations

FIRST_TYPE = 8
# types 8..13 (v0.19: SLICE); v0.44: BOUNCE, type 17 (14..16 are the Monomachine's): to the DSP
# it is STRETCH on its track's recorder buffer (BUF_*, below); the ColdFire's own machine
# v0.49 FLEX (docs/flex-design.md) takes BOUNCE's type 17: every table already covers it (v0.44's
# freeze was a new type a table missed), and an old project's BOUNCE track opens as a FLEX track
# (the same records: BUF, SRC, R.LEN; recorder trigs in the lock store's record 202)
NAMES = ("ONESHOT", "WERP", "STRETCH", "REPITCH", "GRID", "SLICE", "FLEX")
SHORT = ("ONE", "WRP", "STRE", "RPI", "GRD", "SLC", "FLX")
BOUNCE_TYPE = 17
FLEX_TYPE = BOUNCE_TYPE
# v0.45 (owner, 2026-11-08): listed again: v0.44's freeze on picking it (wr_label, pages.py) is
# fixed, and the gate's `machines` step picks every row of the real list. False hides it
# (still built: its type, pages and DSP path stay, so a project that holds it loads)
# v0.47 (owner, 2026-11-09): hidden again, to be redesigned ("pull it out for now, without
# breaking or affecting anything else"): only MACHINE SEL's row goes; a project holding a
# BOUNCE track loads and plays as on v0.46 (the gate's `machines` power-on still boots one)
BOUNCE_LISTED = True                      # v0.49: FLEX, listed (the name kept for the tables that read it)
TYPE_OF = {n: FIRST_TYPE + k for k, n in enumerate(NAMES[:6])} | {"FLEX": FLEX_TYPE, "BOUNCE": FLEX_TYPE}
TYPES = tuple(TYPE_OF[n] for n in NAMES)  # in NAMES' order
ENGINED = NAMES                           # the machines this build renders (v0.15: all five)

# record id -> (frame slot, low, top): value = clamp((word >> 8) - low, 0, top)
RECORDS = {238: (25, 4, 120), 254: (41, 0, 127), 256: (43, 0, 144), 239: (26, 0, 120),   # v0.44: SAMP to 144 (BOUNCE's buffers, below); the knob stays 0..127
           258: (45, 0, 127), 257: (44, 0, 127), 241: (30, 0, 127), 260: (47, 0, 127),
           # v0.15, the time machines: BARS on PD1 (0..100, default 50: 1 bar), SEG on TUN2
           # (default 60: 16 segments), MODE on DEC (default 127: FWD)
           240: (29, 0, 100), 242: (31, 4, 120), 255: (42, 0, 127),
           # the recorder (page 3, v0.15): ARM on TBL1 (0/1), DEST on MOD (0..3), THRES on
           # WAV2, SRC on DRIF, R.LEN on ATK, CHAN on TYPE (0..2), R.STRT on TBL2 -- all default 0
           247: (27, 0, 1), 248: (37, 0, 3), 243: (32, 0, 120), 252: (38, 0, 127), 253: (40, 0, 127),
           259: (46, 0, 2), 251: (33, 0, 1),
           244: (35, 0, 7),                  # v0.44 BOUNCE's BUF: buffer 1..8 (PERC's slot 35, free here)
           # 2026-12-26 SMEAR's own (dnfw.smear.params.RECORDS): SPRY, PRND, WIN, FRZ
           245: (36, 0, 127), 261: (48, 0, 127), 262: (49, 0, 127), 246: (28, 0, 100)}

# the eight controls each machine shows, in page order A..H: (record, short, long)
# 2026-12-26: SMEAR (dnfw.smear): page 1, then a page 2 of its own (another sample machine's is page 1 over the waveform)
SMEAR_PAGE = ((238, "TUNE", "Tune"), (254, "SPD", "Speed"), (255, "BLND", "Blend"), (256, "SAMP", "Sample Slot"),
              (239, "STRT", "Start"), (258, "SIZE", "Loop Size"), (257, "DENS", "Grain Density"), (241, "LEV", "Sample Level"))
SMEAR_PAGE2 = ((260, "OVLP", "Grain Overlap"), (245, "SPRY", "Grain Spray"), (261, "PRND", "Pitch Random"), (262, "WIN", "Grain Window"),
               (239, "STRT", "Start"), (258, "SIZE", "Loop Size"), (257, "DENS", "Grain Density"), (246, "FRZ", "Freeze"))
PAGES = {        # v0.15: the DT2's own SRC layout -- A TUNE, B PLAY, C (empty), D SAMP on top
    "ONESHOT": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
                (256, "SAMP", "Sample Slot"), (239, "STRT", "Start"), (258, "LEN", "Length"),
                (257, "LOOP", "Loop Pos"), (241, "LEV", "Sample Level")),
    "WERP": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
             (256, "SAMP", "Sample Slot"), (242, "SEG", "Segment Size"), (255, "MODE", "Segment Mode"),
             (240, "BARS", "Bars"), (241, "LEV", "Sample Level")),
    "STRETCH": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
                (256, "SAMP", "Sample Slot"), (239, "STRT", "Start"), (258, "LEN", "Length"),
                (240, "BARS", "Bars"), (241, "LEV", "Sample Level")),
    # v0.49 FLEX: ONESHOT's page with the slot's place taken by BUF (which buffer, 1..8)
    "FLEX": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
             (244, "BUF", "Buffer"), (239, "STRT", "Start"), (258, "LEN", "Length"),
             (257, "LOOP", "Loop Pos"), (241, "LEV", "Sample Level")),
    "REPITCH": ((0, "-", "Unused"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
                (256, "SAMP", "Sample Slot"), (239, "STRT", "Start"), (258, "LEN", "Length"),
                (240, "BARS", "Bars"), (241, "LEV", "Sample Level")),
    "GRID": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
             (256, "SAMP", "Sample Slot"), (257, "SLCE", "Slice Select"), (260, "LEN", "Slice Length"),
             (239, "GRID", "Slice Grid"), (241, "LEV", "Sample Level")),
    # v0.19, the DT2's SLICE (OS 1.15+): the sample's own slices (dn2samples.py makes them)
    "SLICE": ((238, "TUNE", "Tune"), (254, "PLAY", "Play Mode"), (0, "-", "Unused"),
              (256, "SAMP", "Sample Slot"), (257, "SLCE", "Slice Select"), (260, "LEN", "Slice Length"),
              (0, "-", "Unused"), (241, "LEV", "Sample Level")),
    "SMEAR": SMEAR_PAGE,
}
# how page.c draws each control (v0.15, after the DT2's widgets)
WIDGETS = {238: "bipolar", 254: "play", 260: "knob", 256: "samp", 239: "knob", 258: "knob",
           257: "knob", 241: "fader", 242: "seg", 255: "play", 240: "bars",
           244: "knob"}                           # v0.44 BOUNCE: BUF 1..8 as a knob
# what each control's value means here
TUNE_REC, PLAY_REC, SAMP_REC, LEV_REC = 238, 254, 256, 241
BUF_REC = 244                              # v0.44 BOUNCE: its buffer (0..7 -> BUF 1..8)
STRT_REC, LEN_REC, LOOP_REC = 239, 258, 257
GRID_REC, SLICE_REC, SLEN_REC = 239, 257, 260
BARS_REC, SEG_REC, MODE_REC = 240, 242, 255
CFAD_REC = 260                                     # ONESHOT's crossfade (v0.14; off the page from v0.15,
                                                   # whose C is the DT2's empty box; GRID's LEN is the same record)
# v0.18, the DT2's own (its OS 1.17 descriptors and formatters, dt2-coldfire-werp.md):
# BARS 1, 2, 4, 8 (default 4); WERP's SEG a segment's length, 1/32, 1/16, 1/8 of a bar
# (default 1/16), so the sample is (32 >> SEG) << BARS segments. The thresholds put
# the records' defaults (BARS 50, SEG 60) on the DT2's. Seven thresholds each, as the
# ColdFire's tables have room for, the unused ones past any value (255).
BARS = (1, 2, 4, 8)                                # BARS 0..100 in four: 0..12, 13..37, 38..62, 63..
BARS_STEPS = (13, 38, 63, 255, 255, 255, 255)
SEGS = (32, 16, 8)                                 # 1/32, 1/16, 1/8 of a bar: SEG 0..120 in three
SEG_STEPS = (40, 80, 255, 255, 255, 255, 255)
PLAY_MODES = ("REV", "REVL", "FWDL", "FWD")        # PLAY 0..127 in four, FWD at its default (top)
GRIDS = (4, 8, 16, 32, 64)                         # GRID 0..120 in five
LEV_UNITY = 100                                    # LEV 100 plays the sample at its level

# -- the sample pool, in the DSP's DDR (docs/sampler.md) -------------------------------------
POOL_MAGIC = 0x31504D53                    # 'SMP1'
POOL_SLOTS = 128
ENTRY_WORDS = 4                            # data address, frames, rate (float), format
FMT_F32, FMT_I16 = 0, 1
FMT_I16S = 2                               # stereo: int16 L R interleaved (docs/stereo-assessment.md)
STEREO = 0                                 # 0: a build without stereo (it refuses format 2)
USB_MULTI = 0                              # 0: USB CONFIG keeps stock's three choices (coldfire.py leaves UM_SITES stock)
MAX_SLICES = 64                            # v0.19, SLICE: the format word's bits 8..15, the DT2's 64
NAMES_OFFSET = 8 + POOL_SLOTS * ENTRY_WORDS * 4      # 2056: the names, which only the ColdFire reads
NAME_BYTES = 8                             # seven characters and a NUL
DATA_OFFSET = 0x1000                       # the frames start here (the header is 3,080 bytes)

# -- the sample link (docs/sampler.md) ---------------------------------------------------------
# v0.14..v0.19 also sent packets in the frame's words 2650 + 2k: those are the DSP's
# per-track routing (docs/link-research.md, "Who sets the two tables"), not spare, and
# writing them made the stock voices buzz. v0.20 sends everything over the TDM link.
LINK_SEED = 0x1D0F
LINK_WORDS = 6                             # 24 bytes of pool a packet
POOL_BYTES = 400 << 20                     # the pool's extent in DSP DDR: 400 MB from SMP_POOL_DDR (v0.22; 128 MB v0.16..v0.21)
RAM_PROVEN = 128 << 20                     # what ran on the instrument before v0.22: the pool loads past it only
                                           # once the DSP's RAM check (CMD_PROBE) has passed this power-on
POOL_WORDS = POOL_BYTES // 4
MIRROR = 0x46B00000                        # the ColdFire's copy of the pool (RAM above BSS)
MIRROR_BYTES = 0x00500000                  # 5 MB, to 0x47000000 (nothing of anyone's above it)

# -- the recorder (docs/sampler.md) ---------------------------------------------------------
# v0.15: the recorder is driven by the ColdFire (its RECORDER page, YES, ARM), through a
# command block in the pool that the sample link writes; it is not a sound parameter,
# so nothing about it is saved with a sound. Its settings are on the page's records:
REC_FIRST = 123                            # slots 123..126 (SAMP 124..127) are the DSP's own
REC_SLOTS = 4
USER_SLOTS = 122                           # what the host tool may fill (SAMP 1..122)
REC_OFFSET = 96 << 20                      # their frames: 96..128 MB into the pool (v0.16)
REC_SLOT_SHIFT = 23                        # 8 MB a slot
REC_FRAMES = 66 * 48000                    # the DT2's maximum: 66 s of int16 at 48 kHz (v0.16)
# v0.22: the recordings' area is the pool's last 32 MB, shared: a recording goes where the
# ColdFire finds room (link.c's smp_rec_place), at REC_OFFSET + 512 u, into any slot
REC_END = 128 << 20                        # v0.22: the recordings' area stays 96..128 MB (proven RAM)
# v0.23: the slices made on the instrument, a table of SLICE_MAX (start, end, loop) per
# slot, in the recordings' area's last 128 KB (proven RAM; loaded at power-on like the rest)
SLICE_TABLE_BYTES = 768                    # 64 x 12
SLICE_AREA = REC_END - (128 << 10)
# v0.26: the tables the ColdFire sends at power-on (the Machinedrum's and the Monomachine's,
# from the owner's firmware files: dnfw.md.core.tables_bytes), in the 512 KB before the slice
# area; READY (that range's last 512 bytes) holds TABLE_MAGIC once every chunk checked out
TABLE_ROOM = 512 << 10
TABLE_AREA = SLICE_AREA - TABLE_ROOM
TABLE_READY = SLICE_AREA - 512
TABLE_MAGIC = 0x4D4E5442                   # "BTNM" in memory
TABLE_LOAD = 0x47000000                    # their bytes in the ColdFire's RAM (a CODE chunk): magic, length, data
# v0.65 PROJECT RAM banks (docs/banks.md): banks B..D's directory pages, each one of bank A's own
# format (magic BANK_MAGIC, count, POOL_SLOTS entries, names, library ids) with its meta block at
# + BANK_META and its slice area at + BANK_SLICES, in the recordings' area below the tables. SAMP's
# value carries its bank in the low byte: BANK_TAGS[b], read back as (low + 0x20) >> 6 (at most 3)
BANK_N = 4
BANK_PAGE = 0x20000                         # 128 KB a bank
BANK_AREA = TABLE_AREA - (BANK_N - 1) * BANK_PAGE
BANK_MAGIC = 0x42504D53                     # 'SMPB'
BANK_META = 0x1000
BANK_SLICES = 0x3000
BANK_TAGS = (0x00, 0x40, 0x80, 0xC0)
BANK_SLOTS = 127                            # SAMP 1..127 in each bank (bank A's 124..127 the recorder's)
BANK_RAM = 0x47100000                       # the ColdFire's copies of banks B..D's pages (3 x BANK_PAGE), then
                                            # their slots' overviews, slice columns and sums (link.c, banks.h)
BANK_RAM_BYTES = 0x210000                   # link.c's 0x80000, then pools.c's (the bank lists' staging,
                                            # the sums a load must meet, each list's bank entries, the reserved extents)
assert TABLE_LOAD + TABLE_ROOM <= BANK_RAM and BANK_RAM + BANK_RAM_BYTES <= 0x47800000   # below the stack's 8 MB
assert BANK_SLICES + POOL_SLOTS * SLICE_TABLE_BYTES <= BANK_PAGE and BANK_META + 0x2000 <= BANK_SLICES
REC_BYTES = BANK_AREA - REC_OFFSET         # v0.23: the recordings' area ends at the slice area (v0.26: the tables; v0.65: the banks)


def bank_of(word: int) -> int:
    """the bank (0 A .. 3 D) of a SAMP value's whole word, as the DSP reads it"""
    return min(3, ((word & 0xFF) + 0x20) >> 6)
USER_HOLE = (REC_OFFSET, REC_END)           # yours: 0..96 MB, then 128..400 MB (dn2samples.py skips the hole)
HOLE_BYTES = REC_END - REC_OFFSET              # what a send skips: the recordings and the slice area
USER_BYTES = POOL_BYTES - HOLE_BYTES - DATA_OFFSET
REC_UNIT = 512
REC_MIN_BYTES = 0x10000                    # the least room a recording starts in
IN_BUF = 0x268538                          # the engine's input block: L 32 floats, R at +0x80
MIX_BUF = 0x268438                         # the main mix: filled after our code runs, by the master mix's caller
# v0.37 (the owner: resampling MAIN L+R recorded an empty sample): MIX_BUF is empty while our
# code runs (the runner, 2026-11-01: 0.0 every block with an FM track sounding); it is whole
# only at the master mix call, where wr_pvmix runs. pvmix copies it here first (before the
# preview goes in, so a preview is never recorded) and the recorder's MAIN reads this: the
# block before, L 32 floats then R 32 (dnfw.waverider.dsp.MAIN_TAP_L2)
MAIN_TAP = 0x200A9000
# v1.17 (a tester of the sibling firmware, 2026-12-22: the metronome in takes, and starting THRES): stock's click player
# (sw 0x1ca84e, called at 0x1c3093 with the main mix in R4, the frame's words +0xa54 (which sound) and +0xa56 (volume))
# adds the click to the main mix before the tap. It now adds it to these 64 floats (L 32, R 32; zeros at load), and pvmix
# adds them to the mix after the tap: in no take, no meter and no THRES, heard as before
CLICK_BUF = MAIN_TAP + 0x100
CLICK_MUTE = 0x25CF08                      # the frame's +0xa7c/+0xa7e: its high half not 0: stock's master stage mutes the mix
CLICK_MAX = 1 - 2.0 ** -24                 # the sum's ceiling: stock's own mix ends under 0.68, a click at full volume is 0.5
TRK_BUF = 0x259F68                         # track t's audio, panned, the last block's: L at
TRK_STRIDE = 0x100                         # + 0x100 k, R at + 0x80 (Overbridge's per-track source B),
TRK_ROUTE = 0x257898                       # k = the s16 at TRK_ROUTE + 2t (the ColdFire's slot map)
TRK_GAIN = 11.627                          # 0x1c244d's gain into that buffer, between triggers
REC_STAGE = 0x2E6900                       # 64 floats of the block being recorded, L R a frame, or 32 mono (dnfw.waverider.dsp)
CHAN_STEREO = 3                            # the recorder's channel word: 0 L+R, 1 L, 2 R, 3 both kept (a format 2 take; stereo builds)
CHAN_MAX = 3 if STEREO else 2
REC_GAIN = 0x2E0080                        # v0.50: a FLEX take's GAIN index (0 none) and factor (dnfw.waverider.dsp)
# v0.59 MON (the RECORDER's C): the command's channel word's bit MON_BIT, kept here by every
# recorder command (REC_GAIN's gap); with it, SRC IN and the recorder armed or recording, pvmix
# adds the input (IN_BUF, L and R) to the main mix at unity, after the MAIN tap
REC_MON = REC_GAIN + 8
PV_DM = REC_GAIN + 16                       # v0.85: the stepped preview's five words (program.PV_WORDS), to 0x2e00a4
MON_BIT = 30
# v0.50 (impbox: FLEX takes far quieter than their source): measured on the SHARC runner
# (2026-11-12, step 3f flexlevel: track 0 ONESHOT looping at its defaults, each track routed to
# its own slot, RMS past the amp envelope's attack). A take of TRK1 made with the RECORDER's
# scaling (/ TRK_GAIN), played on the same machine at its defaults, renders at 0.0725 RMS where
# its source rendered 0.1696, and comes out of the amp 6.0 dB under the source. A FLEX take of a
# track is scaled by that render ratio, so it reaches the track's chain at its source's level and
# comes out as loud (the chain is not quite linear: matching the output by a fixed factor, x 2.0,
# came out 1.8 dB short; a first estimate, x 12.44 from the chain's -21.9 dB, clipped). Not
# measured on hardware: the runner does not model everything after the per-track buffer; GAIN's
# range (-24..+38 dB) covers either way
TRK_UNITY = 0.1696 / 0.0725                # 2.339 (+7.4 dB): x the 1 / TRK_GAIN the RECORDER keeps
# v0.63 (the owner, measured on his unit 2026-11-19: "the number for flex gain is +24"): on the
# DN2 itself a v0.62 take of a single track at GAIN 0 played 24 dB under its source; GAIN +24 made
# it match by ear. The loss is in stages the SHARC runner does not model (on the runner the same
# take came out at its source's level, and a synth track's 7 dB over: scratch probe, bench STATE
# 2026-11-19 09:30), so it is the unit's number, not the runner's. A FLEX take of a track is made
# TRK_HW_DB louder on top of TRK_UNITY: GAIN 0 is what was +24; GAIN -24 is v0.50..v0.62's unity
# v0.65 (NiKo, measured on v0.63 itself through Ableton over USB, every level at 127: a FLEX take
# of a track matched its source at GAIN -12; the owner: his +24 was read on another firmware):
# 12 dB, not 24. GAIN 0 is now v0.62's +12
# v0.68 (the owner, on v0.67 itself, pattern volume 100, compressor off, 2026-11-21: a track's
# take needs +12 more, as his own +24 of v0.63 said; he does not trust the v0.65 numbers): 24 again
# v0.71 (the owner, 2026-11-22: "the last flex gain adjustment we did was wrong", NiKo's numbers
# instead): NiKo on v0.67 (TRK_HW_DB 12), a slate tone peaking at -24 dBFS over USB into Ableton,
# needed GAIN -6 on a track's take to peak at -24 too. So 12 - 6 = 6. (Applied when the take is
# made: takes recorded on v0.68..v0.70 stay 18 dB hot; GAIN -18 brings one back)
TRK_HW_DB = 6
# v0.75: a FLEX take of a track follows the source track's LEVEL, (LEVEL / TRK_LEVEL_UNITY)^2
# (stock's own law after the track buffer; NiKo: "a src track at level 100 will be at unity
# gain when recording with gain 0"): TRK_HW_DB holds at LEVEL 100
TRK_LEVEL_UNITY = 100
# v0.66 (owner, 2026-11-20; Error Kit): a FLEX take of MAIN or IN played far too quiet, and
# GAIN raised to make up for it clipped (the gain is applied before the recorder's int16
# clamp). Now such a take is recorded as it is, marked (bit 15 of its buffer entry's steps
# word), and a voice playing a marked take adds MAIN_PLAY_DB. One constant: raise it if MAIN
# is still short on the unit (the owner heard close to +24). TRK takes are unchanged.
# v0.68 (the owner, on v0.67, the same setup): MAIN and IN need +12 more: 24
# v0.71 (NiKo's numbers, as TRK_HW_DB's): on v0.67 (12) a MAIN take needed GAIN -8 to peak at its
# source's -24 dBFS: 12 - 8 = 4. (Applied when a marked take plays: v0.68..v0.70's takes follow)
MAIN_PLAY_DB = 4
MAIN_MARK = 0x8000
BUF_STEREO = 1 << 16                       # the same word's bit 16: the take is stereo, a frame a word (L low, R high)
GAIN_ZERO = 25                             # the index of 0 dB: 1..63 is -24..+38 dB
CMD_OFFSET = 0xF00                         # the command block in the pool's directory page:
CMD_WORDS = 6                              #   seq, cmd, src, chan, thres (0..32767), dest << 24 | frames
CMD_NONE, CMD_ARM, CMD_NOW, CMD_STOP, CMD_MONITOR, CMD_ARM_PLAY, CMD_SEND, CMD_VERIFY = 0, 1, 2, 3, 4, 5, 6, 7
CMD_PROBE = 8
# PREVIEW (v0.25): the recorder's FUNC + YES. src = the slot, chan = the first frame, thres =
# the end frame: the DSP adds frames [first, end) of the slot (int16, mono) to the main mix,
# after the engine has made it (dnfw.sampler.program.pvmix, at the driver's call of
# 0x1c9d3f); first >= end stops it. The status word's bit 4 says one is playing.
CMD_PREVIEW = 9
# SCAN (v0.34, docs/timing-model.md): src = a DM byte address (anywhere: L1, L2, DDR), chan =
# words. The DSP walks the range VERIFY_CHUNK words a block and counts the words whose
# exponent is all ones (NaN, infinity: what poisons a voice), keeping the first one's index;
# VERIFY's status halves carry the count (vsum) and that index (vsum2, 0xFFFFFFFF none), and
# vdone the command's sequence when the range is done. So the unit itself can say whether a
# voice's memory (its P-I delay lines, its L2 slot) holds a NaN before any note plays, and
# whether one appears while nothing plays (something else writing there).
CMD_SCAN = 10
# BANKS (v1.23, audit F99): src = the banks that are off on the ColdFire (bit 0 bank B .. bit 2 bank D). Sent only when that
# changes; never sent, every bank is on, as before
CMD_BANKS = 11
SCAN_NONE = 0xFFFFFFFF
# PROBE (v0.22): is all of the 512 MB part there? PROBE_BYTES at PROBE_LO and at PROBE_LO +
# 256 MB (PROBE_HI) are filled with two patterns, then both read back (more than the DSP's
# data cache holds, so the reads come from the RAM). A 256 MB part would put the second
# fill on top of the first: the check fails, and the pool stays in its proven 128 MB. Both
# areas are the pool's own and unloaded while the check runs. Status half 4: 0 never run,
# 3 running, 1 passed, 2 failed.
PROBE_LO = 0x08F00000                      # bytes into the pool (143 MB)
PROBE_HI = PROBE_LO + (256 << 20)          # 399 MB in: 0x9CF00000, under the pool's end
PROBE_BYTES = 256 << 10
PROBE_STEP = 256                           # words a block
PROBE_PAT = (0x5A5A0000, 0x3C3C0000)       # word i holds i + this, low area then high
# VERIFY (v0.16): the sum of the pool's words [src, src + chan), to the status when done
# SEND (v0.16): the pool's words [src, src + chan) back to the ColdFire over the TDM link
# ARM waits for the threshold; ARM_PLAY (R.STRT PLAY) for the first note any track plays
# the DSP's status, in the 32 bytes of the SPI reply that stock leaves unwritten
# (0xa9c..0xabb), written into both reply pages each block: 16 halves, the last a check
REPLY_PAGES = (0x2C49D0, 0x2C59D0)
REPLY_TAIL = 0xA9C
STATUS_MAGIC = 0x5A00                      # | state (0 idle, 1 armed, 2 recording, 3 done)
# the RECORDER page (SYN page 3 of a sample machine), laid out as the DT2's: A SRC, B CHAN,
# C RECORD NOW (YES), D THRES, E DEST (the DT2 has MON here), F R.LEN, G R.STRT, H ARM
RSRC_REC, RCHAN_REC, RTHR_REC, RDST_REC, RLEN_REC, RSTRT_REC, ARM_REC = 252, 259, 243, 248, 253, 251, 247
REC_PAGE = ((252, "SRC", "Rec Source"), (259, "CHAN", "Rec Channel"), (0, "-", "Record Now"),
            (243, "THRES", "Rec Threshold"), (248, "DEST", "Rec Slot"), (253, "R.LEN", "Rec Length"),
            (251, "R.STRT", "Rec Start"), (247, "ARM", "Arm"))
# v0.22, the RECORDER's SRC (rec.c): the input's channels as choices of their own, as the
# DT2's; the DSP still takes a source (0 the input, 1 MAIN, 2 + t) and a channel
# v0.33: SRC and CHAN apart, as the DT2's newer OS (the owner): SRC IN, MAIN, TRK1..16 (the
# DSP's source numbers: 0, 1, 2 + t); CHAN MONO L+R, MONO L, MONO R for any of them (the DSP
# records one channel; the DT2's STEREO L R is not here). Choice k of SRC is source k.
SRC_NAMES = ("IN", "MAIN") + tuple(f"TRK{t}" for t in range(1, 17))
CHAN_NAMES = ("L+R", "L", "R") + (("STEREO",) if STEREO else ())    # STEREO (3): both sides kept, a format 2 take
RLEN_MAX = 0                               # R.LEN 0 is MAX, 1..127 steps of the sequencer

# -- one detent a choice (v0.15) -------------------------------------------------------------
# A control with a few choices sits on a 0..127 (or 0..100, 0..120) record, so the encoder
# swept many values to reach the next choice. The ColdFire's setter now moves such a
# control one choice a detent (csrc/sampler/fmt.c, smp_quant): (machines, frame slot,
# zone starts in the record's raw coarse units -- or a step -- and the value each choice is
# set to). The DSP's own reading of each control is unchanged: every value set is inside
# the zone the DSP reads it as (test_sampler checks it).
ALL = tuple(NAMES)


def _zones(n, span):                           # v * n // span: the first v of each zone
    return tuple(-(-span * k // n) for k in range(1, n))


QUANT = (
    # (machines, record, zone starts (raw), the value set for each choice (raw))
    (ALL, PLAY_REC, (32, 64, 96), (0, 32, 64, 127)),
    (("WERP",), MODE_REC, (32, 64, 96), (0, 32, 64, 127)),
    (("WERP", "STRETCH", "REPITCH"), BARS_REC, BARS_STEPS[:3], (0, 25, 50, 75)),
    (("WERP",), SEG_REC, tuple(4 + x for x in SEG_STEPS[:2]), (24, 64, 104)),
    (("GRID",), GRID_REC, (24, 48, 72, 96), (0, 24, 48, 72, 96)),
    # 2026-12-26 SMEAR (dnfw.smear.live.WIN_NAMES by k * 7 >> 7; FRZ on from dnfw.smear.params.FRZ_ON_RAW)
    (("SMEAR",), 262, tuple(-(-128 * k // 7) for k in range(1, 7)), tuple(-(-128 * k // 7) + 9 for k in range(7))),
    (("SMEAR",), 246, (51,), (0, 100)),
    # (v0.15..v0.21 had the recorder's SRC here: v0.22's recorder is a screen of its own)
)
QUANT_STEP = (                                  # (machines, record, raw coarse a choice)
    (("GRID", "SLICE"), SLICE_REC, 2),
    (("GRID", "SLICE"), SLEN_REC, 2),
)


# -- the fast link (v0.16, docs/link-research.md) ---------------------------------------------
# The SSI0 TDM link between the ColdFire and the DSP carries 16 slots a frame, 32 frames a
# block; stock writes ColdFire -> DSP slots 0..7 at most and reads 0..7, and DSP -> ColdFire
# slots 0..13. Ours: slots 8..15 ColdFire -> DSP (a 512-byte packet a block, 124 words of
# pool), slots 14..15 DSP -> ColdFire (a 128-byte packet a block, 29 words). Each slot
# carries 16 bits under a tag byte, so either justification of the 24 bits on the wire
# decodes: the DSP sees TAG << 24 | v << 8 or TAG << 16 | v.
TDM_RX = 0x2C18E8                           # the DSP's receive ring: two pages of 0x800
TDM_TX = 0x2C08E8                           # its transmit ring
TDM_PAGE = 0x268A38                         # the page this block (0 / 1), stable in the engine
TDM_TAG = 0xA5
RX_MAGIC, TX_MAGIC = 0x5A32, 0x5A33
# v0.25, the DT2-style sample list: long names and folders (the import tool's), in a
# block of the image the directory page points at (bytes META_PTR.. of the page: magic,
# its offset into the image (512-aligned), its bytes). The block: META_MAGIC, version,
# the folders' count, META_FOLDERS x META_FOLDER_BYTES folder names, then POOL_SLOTS
# records of META_SLOT_BYTES: the slot's folder (0xFF none), three zeros, its long name.
META_PTR = 0xC08                            # after the names (0x808 + 128 x 8 = 0xC08)
META_PTR_MAGIC = 0x52544D53                 # 'SMTR'
META_MAGIC = 0x54454D53                     # 'SMET'
META_FOLDERS, META_FOLDER_BYTES = 64, 32
META_SLOT_BYTES, META_NAME_BYTES = 40, 36
META_BYTES = 12 + META_FOLDERS * META_FOLDER_BYTES + 128 * META_SLOT_BYTES     # 7,180
# v0.39: which +Drive library sample each slot was loaded from (LOAD TO PROJECT, link.c's
# lp_poll): REC_FIRST words in the directory page after META_PTR's three, before the command
# block: the library entry's frames' adler-32 (its index entry's +16) mixed with the slot's
# pool address; 0 none (every pool the host tools make, every recording). The browser takes
# a library sample to be in a slot only by this (smp_lib_slot_of): a pack's samples of one
# length whose 35-character names are one (v0.38: all shown in one slot, all previewed as it)
LIBID_OFFSET = 0xC20
# v0.44 BOUNCE: the buffer directory, in the directory page after the library ids (0xC20 +
# 123 x 4 = 0xE0C) and before the command block (0xF00): BUF_N buffers of two halves each,
# BUF_ENTRY bytes a half: the take's address, its frames (the DSP's recorder keeps both
# current, as a slot's entry), its length in steps (the ColdFire's R.LEN; STRETCH fits the
# take to that many steps at the tempo now). A voice reaches half h of buffer b as SAMP
# BUF_SAMP0 + 2 b + h (the ColdFire's rt_map writes that into a BOUNCE track's SAMP word; the
# knob never goes past 127); no count, no names, no slices, rate 1, int16.
BUF_N = 8
BUF_HALVES = 2 * BUF_N
BUF_ENTRY = 12
BUF_DIR = 0xE10                             # .. 0xECF
BUF_SLOT0 = 128                             # the slot index of half 0 of buffer 0
BUF_SAMP0 = BUF_SLOT0 + 1                   # its SAMP value (SAMP 0 is OFF: slot = SAMP - 1)
assert BUF_DIR + BUF_HALVES * BUF_ENTRY <= CMD_OFFSET and BUF_DIR >= LIBID_OFFSET + 4 * REC_FIRST
POS_MAGIC = 0x5A34                          # v0.25: idle, the voices' play positions (tdm_tx)
POS_NONE = 0xFFFF                           #   a track that plays nothing
POS_ONE = 0xFFFE                            #   a position: its fraction of the sample, x this
RX_UNITS, RX_WORDS = 256, 124               # 8 slots x 32 frames; words of pool a packet
TX_UNITS, TX_WORDS = 64, 29                 # 2 slots x 32 frames
LINK_DM = 0x2DF880                          # the link's scratch (dnfw.waverider.dsp)
LINK_BUF = 0x2DF980                         # a packet's 256 units, decoded
LINK_WORDS = ("u", "v", "w", "sum", "bad", "good", "lseq", "nbad", "sbusy", "spos", "send",
              "sseq", "cnt", "off", "a", "pg",
              "vpos", "vend", "vsum", "vsum2", "vdone", "vseq",       # VERIFY: the running sum of a word range
              "vmode", "vstart",                                      # v0.34 SCAN: 1 while scanning; the range's first address
              "dwin")                                                 # v0.97: the guard words' window the idle packet sends next
# v0.97 (December stability plan; the audit's ask): the idle packet's units 23..55 carry a window
# of the guard's words (dnfw.perc.guard GUARD .. GUARD + 0x140, 80 words), GUARD_WIN_WORDS a
# packet: unit 23 the window (0 .. GUARD_WINS - 1), then each word low half, high half. The
# ColdFire keeps the latest of each window (link.c smp_gwin) for SysEx 37 GUARDW, read only.
GUARD_WIN_WORDS = 16
GUARD_WINS = 5
VERIFY_CHUNK = 256                           # audit trial G (F34): 1024 until now

# v0.33: SLCE at NOTE picks slice (note - SLICE_NOTE_BASE) mod the slices: from C1 (MIDI 24),
# as the DT2's manual ("slices play from C1 and upwards, wrapping around after the last
# slice"). v0.18..v0.32 counted from C0, so a C5 trig (72) played slice 5 of 8 where the DT2
# plays slice 1 (blskk's report, v0.32)
SLICE_NOTE_BASE = 24
