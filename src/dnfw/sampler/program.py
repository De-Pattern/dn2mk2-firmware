"""The sample machines' DSP program (docs/sampler.md), in PERC's two-backend DSL
(dnfw.perc.dsl): the same calls are the SHARC assembly and its exact model.

Entered from PERC's tail; loops the 16 slots and renders every track whose machine type
is a sample machine with an engine, then jumps on to RESONATOR (and so to CZ and PING,
whose tail restores the registers PERC saved).

A voice plays one pool slot (dnfw.sampler.machines.POOL_*): float32 mono frames in DDR,
read with linear interpolation at an integer position plus a fraction, forward or
backward, once or looping. A note latches the machine, the slot and the region; the
pitch (the note, TUNE, the slot's own rate) and the level follow the knobs every block.
"""

from __future__ import annotations

from ..perc import machines as PM
from ..perc import program as PP
from ..perc.dsl import Prog, s32
from . import machines as SM

V = dict(on=0, mach=1, pos=2, frac=3, lo=4, hi=5, loop=6, mode=7, base=8, frames=9, rate=10,
         last=11, low=12, fmt=13,
         # v0.15, the time machines: STRETCH's source position and two grains (phase,
         # position); WERP's segment, its sample count, and the position in it
         spos=14, ph0=15, gp0=16, ph1=17, gp1=18, seg=19, wacc=20, rel=21,
         # v0.18: the block's end fade (the DT2's: a voice that ends inside a block fades
         # over it), and STRETCH's jump (source frames, signed by the play direction)
         fade=22, fg=23, dg=24, jj=25,
         fixed=26,                       # GRID's NOTE mode: the note picks the slice, not the pitch
         walive=27,                      # WERP: its run of segments goes on (V['on'] is its segment)
         fin=28, fig=29,                 # the note's first block fades in (the DT2's 0x17c), its gain
         nsl=30,                         # v0.19: the sample's slices (its entry's format word, bits 8..15)
         sla=31)                         # v0.23: its slice table's address when edited on the instrument (0: after its frames)
STATE_WORDS = 16
STATE_STRIDE = 128                       # v0.15: 32 words (the time machines)
SC_WORDS = ("t", "count", "tr", "trig", "sbase", "type", "rate", "kill",
            "tune", "play", "samp", "a", "b", "c", "lev", "x", "y", "n", "tmp",
            "pph", "pix", "pbad", "pres", "pcnt",   # v0.22: the RAM check (probe); before, v0.14..v0.19's mailbox
            # v0.25: the recorder's preview (pvmix): its next word's address, the words left,
            # the loop's count and its save area (R0..R3, R12, R13, I1, ASTAT)
            "pva", "pvn", "pvk", "pvs0", "pvs1", "pvs2", "pvs3", "pvs12", "pvs13", "pvsi", "pvsa",
            "pvl0", "pvln",                 # v0.30: the preview's start and length, the latter + LOOP_BIT to loop
            "sr", "dir", "add", "smode", "nseg", "nin", "nout", "acc", "pass", "lp",   # v0.15; v0.18 kill, add, pass, lp
            "xfn", "xfa", "xfi", "xfs",                # CFAD: its length, where it starts, 1/length, the shift
            # the recorder: its state (0 idle, 1 armed, 2 recording, 3 full), slot entry,
            # frames so far, their limit, source, threshold, its frames' base, the track
            "rst", "rent", "rpos", "rmax", "rsrc", "rthr", "rbase", "rchan", "rpk",
            "rseq", "rmode",
            "tr0", "note", "segnext")                  # v0.18: TUNE's transposition alone; the note; WERP's boundary                           # v0.15: the last command's sequence; armed on 0 THRES, 1 PLAY
# v0.85 the stepped preview's words; t9 (stereo): pvw, the preview's words a block (16: two frames a word; 32: a
# stereo slot's, one), kept from block to block. All past the scratch, at SM.PV_DM (0x2e0090..0x2e00a8). t8 put pvw
# (and segnext) on REC_MON's word: WERP's boundary then overwrote the RECORDER's MON setting while it played
PV_WORDS = ("pvstep", "pvpos", "pvfr", "pvcnt", "pvbase", "pvw")
GRAIN = 2048                              # STRETCH's grain, output samples (43 ms); two, half apart
TEMPO_OFFSET = 216                        # the frame's tempo word: BPM x 120 (docs/modulation-display.md)


class Layout:
    def __init__(self, state: int, scratch: int, pool: int, exp2: int, tables: int = 0, dec: int = 0,
                 dcoef: int | None = None):
        self.state, self.pool, self.exp2, self.dec = state, pool, exp2, dec
        # v1.14 (budget; kittito's 0.648-t3 A1-lite): the decimator's four coefficients copied to L1 (DCOEF) once
        # a voice block, so its 8 reads a sample are L1's, not L2's (~256 L2 reads a sample voice's block)
        self.DCOEF = dcoef
        self.C = {w: scratch + 4 * k for k, w in enumerate(SC_WORDS)}
        # v0.85: the preview at the sample's rate: its step (16.16 frames a frame), the frame it
        # is on and the fraction, its frames, the window's first word. Not in the scratch (its
        # 64 words are full): in the gap after REC_MON, before W2_RND_DM (dnfw.waverider.dsp)
        self.C.update({w: SM.PV_DM + 4 * k for k, w in enumerate(PV_WORDS)})
        # PM.exp2 reads the table through L.T; v0.18: the DT2 reader's tables (tables_bytes)
        self.T = {"exp2": exp2, "poly": tables, "decim": tables + 4 * POLY_ROWS * POLY_TAPS,
                  "gain": tables + 4 * POLY_ROWS * POLY_TAPS + 16}


# -- v0.18: the DT2's sample reader (docs/sampler.md) -------------------------------------
# its 6-tap, 256-phase interpolator at 96 kHz and its 2:1 all-pass decimator, with the
# coefficients read from the owner's DT2 image at build time (dnfw.dt2.rom)
POLY_ROWS, POLY_TAPS = 256, 6
DEC_WORDS = 12                            # a voice's decimator: 4 even inputs, 4 outputs, 4 odd
DEC_STRIDE = 4 * DEC_WORDS


def tables_bytes() -> bytes:
    """the interpolator's 256 x 6 coefficients, then the decimator's four, as float32;
    then the gain that makes LEV 100 play a sample at its own level (the interpolator's
    rows sum to about 0.4045, -7.9 dB, which the DT2 makes up after it)"""
    import struct
    from ..dt2 import rom
    rows = rom.polyphase()
    g = sum(sum(r) for r in rows) / len(rows)
    return struct.pack(f"<{POLY_ROWS * POLY_TAPS}f", *(c for r in rows for c in r)) + \
        struct.pack("<4f", *rom.decimator()) + struct.pack("<f", 1.0 / g)


def v(p: Prog, d: int, w: str) -> None:
    p.ldi(d, V[w], 2, w)


def vs(p: Prog, w: str, s: int) -> None:
    p.sti(V[w], 2, s, w)


def ctl(p: Prog, d: int, rec: int, k146: int) -> None:
    """Rd = the control on record REC as an integer 0..top. Clobbers R0, R1, R12, I1."""
    slot, lo, top = SM.RECORDS[rec]
    PP.half(p, d, PM.frame_offset(slot), k146)
    p.lsh(d, d, -8)
    p.iconst(12, -lo)
    p.iop(d, 12, "+", d)
    p.iconst(12, 0)
    p.iop(d, d, "MAX", 12)
    p.iconst(12, top)
    p.iop(d, d, "MIN", 12)


# v0.28 (a user's report: "when I trigger the next slice, sometimes a small section of the
# slice before plays"): SLICE and GRID take their slice when the note comes (SLCE, or the
# note itself in NOTE mode). If the step's SLCE lock or its note reaches the DSP a block
# after the trigger, the note latches the slice before and plays it. So for the note's
# first RELATCH_BLOCKS blocks, a change of SLCE or of the note is taken as the note again
# (C['trig'] = 1: the old start fades over the block, the right slice starts). Each slot:
# SLCE, the note cell's word, the blocks since its note (in the room W2's random table
# had, which v0.28 left free). The owner's account of it (2026-10-27): in KEYBOARD mode,
# the first press of a new key plays the slice before "real quick", then its own; later
# presses of that key are right: the key's note reaches the DSP after its trigger. 24
# blocks (16 ms) covers that; a turn of SLCE that soon after a note means that note.
RELATCH = 0x2E0100
RELATCH_BLOCKS = 24


def relatch(p: Prog, L: Layout) -> None:
    C = L.C
    p.ld(9, C["t"])
    p.lsh(12, 9, 4)
    p.iconst(11, RELATCH)
    p.iop(12, 11, "+", 12)
    p.seti(5, 12, "this slot's latch words")
    PP.t146(p, 10, 9)
    ctl(p, 6, SM.SLICE_REC, 10)              # SLCE now (R6)
    p.ld(9, C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.NOTE_CELLS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(7, 0, 1)                           # the note cell's word now (R7)
    p.ld(0, C["trig"])

    def remember():
        p.sti(0, 5, 6)
        p.sti(1, 5, 7)
        p.iconst(8, 0)
        p.sti(2, 5, 8)

    def young():                             # no note this block: within its first blocks?
        p.ldi(8, 2, 5)
        p.iconst(12, RELATCH_BLOCKS)

        def check():
            p.iconst(12, 1)
            p.iop(8, 12, "+", 8)
            p.sti(2, 5, 8)
            p.ld(0, C["type"])               # SLICE or GRID now, and its note still on
            p.iconst(1, 0)
            p.iconst(12, SM.TYPE_OF["SLICE"])
            p.if_(0, "EQ", 12, lambda: p.iconst(1, 1), kind="i")
            p.iconst(12, SM.TYPE_OF["GRID"])
            p.if_(0, "EQ", 12, lambda: p.iconst(1, 1), kind="i")

            def sliced():
                v(p, 0, "on")

                def on():
                    p.ldi(0, 0, 5)
                    p.ldi(1, 1, 5)
                    p.e("R0 = R0 - R6;")
                    p.e("R1 = R1 - R7;")
                    if p.run:
                        p.r[0] = (p.r[0] - p.r[6]) & 0xFFFFFFFF
                        p.r[1] = (p.r[1] - p.r[7]) & 0xFFFFFFFF
                    p.iop(0, 0, "OR", 1)

                    def again():                 # v1.01 (Q-D-23): the note again, but its window stays
                        p.iconst(0, 1)           # the first note's: an LFO on SLCE moved it every block and
                        p.st(C["trig"], 0)       # each move restarted the window, so the note restarted
                        p.sti(0, 5, 6)           # for as long as the LFO ran
                        p.sti(1, 5, 7)
                    p.ifz(0, "NE", again)
                p.ifz(0, "NE", on)
            p.ifz(1, "NE", sliced)
        p.if_(8, "LT", 12, check, kind="i")
    p.ifz(0, "NE", remember, young)


def tofloat(p: Prog, d: int, a: int, scale: float = 1.0) -> None:
    """Fd = float(Ra) * scale. Clobbers R12."""
    p.iconst(12, 0)
    p.float_(d, a, 12)
    if scale != 1.0:
        p.fconst(12, scale)
        p.fop(d, d, "*", 12)


def voice(p: Prog, L: Layout, t: int | None = None) -> None:
    C = L.C
    if p.run and t is not None:               # (stereo_voice's model: C["t"] set already)
        p.iconst(9, t)
        p.st(C["t"], 9)
    p.ld(9, C["t"])
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12, "this slot's state")
    # the trigger bit (audit trial V, F40: PERC's word of this block, the frame's triggers and the notes owed)
    p.ld(0, PP.MNM_SCRATCH + PP.TRIG_EFF_OFF)
    p.lsh(0, 0, -16)
    p.iconst(1, 1)
    p.ld(9, C["t"])
    PP._shift_by(p, 1, 9)
    p.iop(0, 0, "AND", 1)
    p.st(C["trig"], 0)
    relatch(p, L)                            # v0.28: a SLICE/GRID note whose slice came a block late
    # the controls this block
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    # v0.51 (impbox: "sample tune is truncated to int though shows decimal places .. -0.01 plays one
    # semitone lower, 0.5 plays the same as 0.0"; a 0.01-deep TUNE LFO stepped a semitone at a time):
    # the whole word, its low byte the semitone's fraction in 1/256 (what the screen shows and the
    # LFO moves), not the word >> 8 that floored it. 0x4000 is 0 (record 238: value 64 - lo 4 = 60)
    slot = SM.RECORDS[SM.TUNE_REC][0]
    PP.half(p, 4, PM.frame_offset(slot), 10)
    p.iconst(12, 4 << 8)
    p.iop(4, 4, "MAX", 12)
    p.iconst(12, 124 << 8)
    p.iop(4, 4, "MIN", 12)
    p.iconst(12, -(64 << 8))
    p.iop(4, 12, "+", 4)                     # semitones x 256, -60.00..+60.00
    tofloat(p, 5, 4, 1.0 / (12.0 * 256.0))
    p.st(C["tune"], 5)
    ctl(p, 4, SM.LEV_REC, 10)
    tofloat(p, 5, 4, 1.0 / SM.LEV_UNITY)
    p.st(C["lev"], 5)
    # the note, as PERC reads it: tr = 2^((note - 60) / 12 + tune / 12)
    p.ld(9, C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.NOTE_CELLS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(8, 0, 1)
    p.lsh(12, 8, -23)
    p.iconst(13, 0xFF)
    p.iop(12, 12, "AND", 13)
    p.if_(12, "EQ", 13, lambda: p.iconst(8, 0), kind="i")
    p.ifz(8, "LT", lambda: p.iconst(8, 0))
    p.st(C["note"], 8)
    p.fconst(12, 60.0)
    p.fop(8, 8, "-", 12)
    p.fconst(12, 1.0 / 12.0)
    p.fop(8, 8, "*", 12)
    p.ld(5, C["tune"])
    p.fop(8, 8, "+", 5)
    PM.exp2(p, L, 9, 8)
    p.st(C["tr"], 9)
    p.ld(8, C["tune"])                       # v0.18: TUNE alone (GRID's NOTE mode)
    PM.exp2(p, L, 9, 8)
    p.st(C["tr0"], 9)
    # v0.18: a note while the voice sounds: the old note is rendered first, fading out over
    # the block, and the new one is added to it (the DT2 gives a retrigger a second voice,
    # and fades the first): two passes, the first only for that
    p.iconst(0, 0)
    p.st(C["kill"], 0)
    p.st(C["add"], 0)
    p.st(C["pass"], 0)
    p.st(C["segnext"], 0)
    p.ld(0, C["trig"])

    def again():                             # (audit trial W, F40) only a note struck this block fades the old one out: an owed
        p.ld(0, PP.MNM_SCRATCH + PP.TRIG_EFF_OFF)      # note's slot was left out, so the old note is silent already
        p.ld(1, PP.TRIG_WORD)
        p.iop(0, 0, "-", 1)                  # the notes owed (EFF is the frame's triggers and them)
        p.iconst(1, 1 << 16)
        p.ld(9, C["t"])
        PP._shift_by(p, 1, 9)
        p.iop(0, 0, "AND", 1)
        p.ifz(0, "EQ", lambda: (p.iconst(0, 1), p.st(C["kill"], 0)))
    p.ifz(0, "NE", lambda: (v(p, 0, "on"), p.ifz(0, "NE", again)),
          lambda: werp_clock(p, L))

    def a_pass():
        p.ld(0, C["pass"])
        p.ld(1, C["kill"])
        p.iop(0, 0, "OR", 1)
        p.ifz(0, "NE", lambda: (v(p, 0, "on"), p.ifz(0, "NE", sounding, lambda: silence(p, L))))
        p.ld(0, C["pass"])

        def first():                          # a note: latch the machine, the slot and the region
            p.ld(0, C["trig"])

            p.ifz(0, "NE", lambda: start(p, L))
            p.ld(0, C["segnext"])                 # WERP: the next segment starts (a note of its own)
            p.ifz(0, "NE", lambda: werp_next(p, L))
            p.ld(0, C["kill"])
            p.st(C["add"], 0)
            p.iconst(0, 0)
            p.st(C["kill"], 0)
        p.ifz(0, "EQ", first)
        p.iconst(0, 1)
        p.st(C["pass"], 0)

    def sounding():
        live(p, L)
        v(p, 0, "on")
        p.ifz(0, "NE", sounding_on, lambda: silence(p, L))

    def sounding_on():
        p.ld(4, C["tr"])
        v(p, 0, "fixed")
        p.ifz(0, "NE", lambda: p.ld(4, C["tr0"]))
        v(p, 5, "rate")
        p.fop(4, 4, "*", 5)
        p.st(C["rate"], 4)
        # the time machines (WERP 9, STRETCH 10, REPITCH 11) take the tempo
        v(p, 0, "mach")
        p.iconst(12, SM.TYPE_OF["WERP"])

        def maybe_timed():
            p.iconst(12, SM.TYPE_OF["REPITCH"])
            p.if_(0, "LE", 12, lambda: tempo(p, L), kind="i")
        p.if_(0, "GE", 12, maybe_timed, kind="i")
        v(p, 0, "mach")
        p.iconst(12, SM.TYPE_OF["REPITCH"])
        # REPITCH: the region in BARS, no TUNE, no note (as the DT2's)
        p.if_(0, "EQ", 12, lambda: (p.ld(4, C["sr"]), p.st(C["rate"], 4)), kind="i")
        v(p, 0, "mach")
        p.iconst(12, SM.TYPE_OF["WERP"])
        p.e("COMP(R0, R12);")

        def not_werp():
            p.iconst(12, SM.TYPE_OF["STRETCH"])
            p.e("COMP(R0, R12);")
            p._branch(lambda: p.r[0] == p.r[12], "EQ", lambda: render_stretch(p, L), lambda: render(p, L))
        p._branch(lambda: p.r[0] == p.r[12], "EQ", lambda: render(p, L), not_werp)
    p.loop(C["lp"], 2, a_pass)


def out_guard(p: Prog, L: Layout) -> None:
    """v1.05 (Q-D-28: after a sample preview or a sample load, every track hissing and "8-bit"
    until a reboot; the handoff of 2026-12-15, M1): the sample voices had no output guard. A
    float32 slot, or an int16 slot whose format word reads 0 for a moment while the link
    rewrites its entry, plays its words as float32, and some int16 pairs are NaN or 1e30 as
    float bits. Unguarded, one such block reaches stock's delay, reverb and master chain, whose
    feedback keeps it until the DSP is reloaded. As PERC's (dnfw.perc.program.out_guard): every
    sample of the slot's block held to +-OUT_LIMIT; a non-finite one zeroes the block, ends the
    voice (its next note starts it fresh) and is recorded in the guard's BLOWN words. A clean
    block is unchanged, bit for bit. Uses R0, R5..R7, R9, R11..R15, F0, I1, I2, I4."""
    from ..perc import guard as G
    C = L.C
    buffer(p, L)
    p.iconst(7, 0xFF)
    p.fconst(5, PP.OUT_LIMIT)
    p.fconst(6, -PP.OUT_LIMIT)
    p.iconst(14, 0)

    def sample():
        p.ldi(0, 0, 4)
        p.lsh(12, 0, -23)
        p.iop(12, 12, "AND", 7)
        p.iop(14, 14, "MAX", 12)
        p.fop(0, 0, "MIN", 5)
        p.fop(0, 0, "MAX", 6)
        p.stpost(4, 0)
    p.loop_r(15, 32, sample)

    def blown():
        p.ld(0, G.BLOWN_COUNT)
        p.iconst(12, 1)
        p.iop(0, 12, "+", 0)
        p.st(G.BLOWN_COUNT, 0)
        p.ld(0, C["type"])
        p.lsh(0, 0, 8)
        p.ld(12, C["t"])
        p.iop(0, 0, "OR", 12)
        p.st(G.BLOWN_INFO, 0)
        p.iconst(0, 1)
        p.ld(12, C["t"])
        PP._shift_by(p, 0, 12)
        p.ld(12, G.BLOWN_MASK)
        p.iop(0, 0, "OR", 12)
        p.st(G.BLOWN_MASK, 0)
        p.iconst(0, G.WHERE_SMP)
        p.st(G.BLOWN_WHERE, 0)
        buffer(p, L)
        p.iconst(6, 0)
        p.loop_r(15, 32, lambda: p.stpost(4, 6))
        p.ld(9, C["t"])
        p.lsh(12, 9, 7)
        p.iconst(11, L.state)
        p.iop(12, 11, "+", 12)
        p.seti(2, 12)
        p.iconst(0, 0)
        vs(p, "on", 0)
    p.if_(14, "EQ", 7, blown, kind="i")


def out(p: Prog, L: Layout, x: int) -> None:
    """the next sample of the slot's buffer (I4) = Fx, or + Fx when C['add'] (a retrigger's
    second pass, v0.18). Clobbers R13."""
    p.ld(13, L.C["add"])
    p.ifz(13, "NE", lambda: (p.ldi(13, 0, 4), p.fop(x, x, "+", 13)))
    p.stpost(4, x)


def silence(p: Prog, L: Layout) -> None:
    """32 zeros (nothing, on a retrigger's second pass: the old note's fade is there)"""
    p.ld(0, L.C["add"])

    def zeros():
        buffer(p, L)
        p.iconst(6, 0)
        p.loop(L.C["count"], 32, lambda: p.stpost(4, 6))
    p.ifz(0, "EQ", zeros)


def buffer(p: Prog, L: Layout) -> None:
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.BUFFERS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(0, 0, 1)
    p.seti(4, 0, "the slot's buffer")
    if SM.STEREO:                             # stage 2b: R's run writes R's block
        p.ld(12, ST.STBUF)
        p.ifz(12, "NE", lambda: p.seti(4, 12, "R's block"))


def start(p: Prog, L: Layout) -> None:
    """A note: the machine from the record, the pool slot from SAMP, the region and the
    play mode from the machine's controls. A slot the pool does not hold leaves the
    voice off."""
    C = L.C
    dec_reset(p, L)
    p.iconst(0, 0)
    vs(p, "on", 0)
    vs(p, "fixed", 0)
    p.ld(0, C["type"])
    # v0.49: FLEX is ONESHOT on its buffer (the ColdFire writes the buffer's SAMP; v0.44..v0.47
    # BOUNCE was STRETCH, fitted to the take's steps)
    p.iconst(12, SM.TYPE_OF["FLEX"])
    p.if_(0, "EQ", 12, lambda: p.iconst(0, SM.TYPE_OF["ONESHOT"]), kind="i")
    vs(p, "mach", 0)
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    ctl(p, 4, SM.SAMP_REC, 10)               # 0..127; v0.44: to 144 (a buffer half)
    p.st(C["samp"], 4)
    ctl(p, 4, SM.PLAY_REC, 10)               # 0..127 -> 0..3
    p.lsh(4, 4, -5)
    vs(p, "mode", 4)
    # the pool: its magic, its count, the slot's entry
    p.ld(0, L.pool)
    p.iconst(12, SM.POOL_MAGIC)

    def found():
        bank_page(p, L)                      # v0.65: C['tmp'], SAMP's bank's page
        p.ld(0, L.pool + 4)                  # count
        p.ld(4, C["samp"])
        p.iconst(12, -1)
        p.iop(4, 12, "+", 4)                 # SAMP 0 is OFF: slot = SAMP - 1
        p.st(C["samp"], 4)
        # the recorder's slots are the DSP's own, whatever count the pool has; v0.44: so are
        # BOUNCE's buffer halves (slots BUF_SLOT0..: the buffer directory, SM.BUF_DIR)
        p.iconst(12, SM.REC_FIRST)
        p.if_(4, "GE", 12, lambda: p.iconst(0, SM.BUF_SLOT0 + SM.BUF_HALVES), kind="i")
        bank_count(p, L)                     # v0.65: banks B..D: their page's count
        p.ld(4, C["samp"])
        p.e("COMP(R4, R0);")

        def have():
            p.ld(4, C["samp"])
            p.iconst(13, 0)                  # R13: a buffer half's steps (0: a pool slot)
            p.iconst(12, SM.BUF_SLOT0)

            def pool_entry():
                p.lsh(4, 4, 4)               # 16 bytes an entry
                p.iconst(12, L.pool + 8)
                p.iop(4, 12, "+", 4)
                p.ld(12, C["tmp"])           # v0.65: in its bank's page (0: bank A's)
                p.iop(4, 12, "+", 4)
                p.seti(1, 4)
                p.ldi(5, 0, 1)
                p.ldi(6, 1, 1)
                p.ldi(7, 2, 1)
                p.ldi(8, 3, 1)               # the format: 0 float32, 1 int16 (v0.14)

            def buf_entry():                 # v0.44: address, frames, steps; rate 1, int16
                p.iconst(12, -SM.BUF_SLOT0)
                p.iop(4, 12, "+", 4)
                p.lsh(5, 4, 3)
                p.lsh(4, 4, 2)
                p.ipass(12, 5)
                p.iop(4, 12, "+", 4)         # x 12
                p.iconst(12, L.pool + SM.BUF_DIR)
                p.iop(4, 12, "+", 4)
                p.seti(1, 4)
                p.ldi(5, 0, 1)
                p.ldi(6, 1, 1)
                p.ldi(13, 2, 1)
                p.iconst(12, SM.MAIN_MARK)
                p.iop(11, 13, "AND", 12)     # v0.66: a MAIN / IN take's mark, kept apart
                p.iconst(12, 0x7FFF)
                p.iop(13, 13, "AND", 12)
                p.iconst(12, 1)
                p.iop(13, 13, "MAX", 12)     # 1..32767 steps (0 would divide by it)
                p.iop(13, 13, "OR", 11)      # the mark back (tempo() masks the steps to 0x7FFF)
                p.iconst(8, SM.FMT_I16)
                if SM.STEREO:                # a stereo take (the mark is read from the entry again: R13 has lost it)
                    p.ldi(7, 2, 1)
                    p.iconst(12, SM.BUF_STEREO)
                    p.iop(7, 7, "AND", 12)
                    p.ifz(7, "NE", lambda: p.iconst(8, SM.FMT_I16S))
                p.fconst(7, 1.0)
            p.if_(4, "GE", 12, buf_entry, pool_entry, kind="i")
            vs(p, "base", 5)
            vs(p, "frames", 6)
            vs(p, "rate", 7)
            p.st(C["x"], 13)                 # the steps, for below (entry_check clobbers R9..R13)
            entry_check(p, L)                # v0.33: an entry that does not lie in the pool plays as empty
            vs(p, "base", 5)
            vs(p, "frames", 6)
            p.lsh(9, 8, -8)                  # v0.19: bits 8..15 the slices it has
            p.iconst(12, 0xFF)
            p.iop(9, 9, "AND", 12)
            vs(p, "nsl", 9)
            # v0.23: bit 16, the slices were made on the instrument: their table is the
            # slot's in the slice area (SM.SLICE_AREA + SM.SLICE_TABLE_BYTES slot)
            p.lsh(9, 8, -16)
            p.iconst(12, 1)
            p.iop(9, 9, "AND", 12)

            def area():
                p.ld(4, C["samp"])
                p.lsh(5, 4, 9)
                p.lsh(4, 4, 8)
                p.ipass(12, 5)
                p.iop(4, 12, "+", 4)          # slot x 768
                p.iconst(12, L.pool + SM.SLICE_AREA)
                p.iop(9, 12, "+", 4)
                p.ld(4, C["tmp"])             # v0.65: banks B..D: their page's own slice area
                p.ifz(4, "NE", lambda: (p.iconst(12, SM.BANK_SLICES - SM.SLICE_AREA), p.iop(4, 12, "+", 4),
                                        p.iop(9, 9, "+", 4)))
            p.ifz(9, "NE", area)
            # v0.44: a BOUNCE take (steps in C['x']) has no slices; its steps go in 'sla',
            # tagged negative, for tempo(): STRETCH fits the take to them. (v1.23, RIFT's find: the
            # slice area's address is in DDR and negative too: a take is 'sla' < 0 AND no slices; slice_bounds reads 'sla' only with slices, which a take never has)
            p.ld(13, C["x"])
            p.ifz(13, "NE", lambda: (p.iconst(12, -0x80000000), p.iop(9, 13, "OR", 12), p.iconst(12, 0), vs(p, "nsl", 12)))
            vs(p, "sla", 9)
            p.iconst(12, 0xFF)
            p.iop(8, 8, "AND", 12)
            vs(p, "fmt", 8)
            region(p, L)
        def inrange():
            p.ld(4, C["samp"])
            p.ifz(4, "GE", have)             # and not OFF (-1)
        p._branch(lambda: s32(p.r[4]) < s32(p.r[0]), "LT", inrange, None)
    p.e("COMP(R0, R12);")
    p._branch(lambda: p.r[0] == p.r[12], "EQ", found, None)


def bank_page(p: Prog, L: Layout) -> None:
    """v0.65 PROJECT RAM banks (docs/banks.md): C['tmp'] = the offset into the pool of the
    directory page of SAMP's bank: 0 for bank A, SM.BANK_AREA + (b - 1) x SM.BANK_PAGE for
    B..D. The bank is the word's low byte, (low + 0x20) >> 6 at most 3 (SM.bank_of). R10 the
    track's frame base, as start() set it. Clobbers R0, R1, R4, R12, I1."""
    slot, lo, top = SM.RECORDS[SM.SAMP_REC]
    PP.half(p, 4, PM.frame_offset(slot), 10)
    p.iconst(12, 0xFF)
    p.iop(4, 4, "AND", 12)
    p.iconst(12, 0x20)
    p.iop(4, 12, "+", 4)
    p.lsh(4, 4, -6)
    p.iconst(12, 3)
    p.iop(4, 4, "MIN", 12)
    p.iconst(12, 0)
    p.st(L.C["tmp"], 12)

    def other():
        p.iconst(12, -1)
        p.iop(4, 12, "+", 4)
        p.lsh(4, 4, 17)                         # x 128 KB (SM.BANK_PAGE)
        p.iconst(12, SM.BANK_AREA)
        p.iop(4, 12, "+", 4)
        p.st(L.C["tmp"], 4)
    p.ifz(4, "NE", other)


def bank_count(p: Prog, L: Layout) -> None:
    """v0.65: for banks B..D (C['tmp'] not 0) R0 = their page's count, or -1 (nothing plays)
    when the page has not its magic, or the ColdFire has the bank off (v1.23, audit F99: a page it does not count live is never
    blanked, so DDR's old one played); bank A's R0 is left as it is. Clobbers R4, R12, I1."""
    def page():
        p.iconst(12, L.pool)
        p.iop(4, 12, "+", 4)
        p.seti(1, 4)
        p.ldi(0, 0, 1)
        p.iconst(12, SM.BANK_MAGIC)
        p.e("COMP(R0, R12);")
        p._branch(lambda: p.r[0] == p.r[12], "EQ", lambda: p.ldi(0, 1, 1), lambda: p.iconst(0, -1))
        p.ld(4, L.C["tmp"])
        p.iconst(12, -SM.BANK_AREA)
        p.iop(12, 12, "+", 4)
        p.lsh(12, 12, -17)                      # b - 1
        p.iconst(4, 1)
        p.e("R4 = LSHIFT R4 BY R12;")
        if p.run:
            p.setR(4, p.r[4] << (p.r[12] & 31))
        p.ld(12, ST.BKOFF)
        p.iop(4, 4, "AND", 12)
        p.ifz(4, "NE", lambda: p.iconst(0, -1))
    p.ld(4, L.C["tmp"])
    p.ifz(4, "NE", page)


def entry_check(p: Prog, L: Layout) -> None:
    """v0.33 (the freeze and silence reports): a slot's entry is trusted only if its frames lie
    inside the pool: base at least DATA_OFFSET in, 1 .. POOL_BYTES/4 frames, int16 or float32,
    and its end within POOL_BYTES. Anything else (an entry half-written by the link, a stale
    one, garbage) plays as an empty slot (base 0, frames 0) instead of reading DDR at an
    arbitrary address -- which on the unit can return NaN (one NaN in a feedback state, the
    send FX, silences everything until a restart) or worse. R5 base, R6 frames, R8 the format
    word (all three cleared when it is not trusted); clobbers R9..R13."""
    p.iconst(13, 0)                           # bad
    bad = lambda: p.iconst(13, 1)             # noqa: E731
    p.iconst(12, L.pool)
    p.iop(10, 5, "-", 12)                     # base's offset into the pool (signed: below it < 0)
    p.iconst(12, SM.DATA_OFFSET)
    p.if_(10, "LT", 12, bad, kind="i")
    p.iconst(12, SM.POOL_BYTES)
    p.if_(10, "GE", 12, bad, kind="i")
    p.ifz(6, "LE", bad)
    p.iconst(12, SM.POOL_BYTES // 4)
    p.if_(6, "GT", 12, bad, kind="i")
    p.lsh(11, 6, 1)                           # int16: 2 bytes a frame
    p.iconst(12, 0xFF)
    p.iop(9, 8, "AND", 12)
    p.ifz(9, "EQ", lambda: p.lsh(11, 11, 1))  # float32: 4
    p.iconst(12, SM.FMT_I16S)
    p.if_(9, "EQ", 12, lambda: p.lsh(11, 11, 1), kind="i")   # stereo (int16 L R): 4
    p.iconst(12, SM.FMT_I16S if SM.STEREO else SM.FMT_I16)
    p.if_(9, "GT", 12, bad, kind="i")
    p.iop(11, 10, "+", 11)                    # its end's offset
    p.iconst(12, SM.POOL_BYTES)
    p.if_(11, "GT", 12, bad, kind="i")
    # (the format word too: its slice count and area bit are as untrusted as the rest, and a
    # SLICE track would read its slice table from base + ... = near 0; the independent review)
    p.ifz(13, "NE", lambda: (p.iconst(5, 0), p.iconst(6, 0), p.iconst(8, 0)))


MIN_REGION = 32                                # v0.22: the shortest ONESHOT region, frames


POS_TOP = 120 << 8                       # v0.48: STRT, LEN, LOOP as the DT2's: 0.00..120.00, 1/256 a step


def ctl_pos(p: Prog, d: int, rec: int, k146: int) -> None:
    """v0.48 (impbox, the owner: the DT2's resolution): Rd = the position control on REC as its
    whole 16-bit word, 0..POS_TOP (120.00 in 1/256), for STRT, LEN and LOOP only: the DT2's own
    records for them are fine-resolution (records 0x401eb844.. in its 1.17 OS: range 0x7800,
    the fine flag set), and the ColdFire gives ours the same (fmt.c smp_fine), so a step under
    a whole number reaches playback. v0.15..v0.47 read them through ctl() (the word >> 8: 121
    places across a sample). A word over POS_TOP (an older project's LEN at 127) is 120.00.
    Clobbers R0, R1, R12, I1."""
    slot, lo, top = SM.RECORDS[rec]
    assert lo == 0, rec
    PP.half(p, d, PM.frame_offset(slot), k146)
    p.iconst(12, 0)
    p.iop(d, d, "MAX", 12)
    p.iconst(12, POS_TOP)
    p.iop(d, d, "MIN", 12)


def oneshot_bounds(p: Prog, L: Layout) -> None:
    """lo, hi and loop from STRT, LEN and LOOP (R10: the track's frame slot base, F13: the
    sample's frames). Clobbers R4..R7, R12, R14, R15, I1."""
    ctl_pos(p, 4, SM.STRT_REC, 10)       # v0.48: 0..120.00 in 1/256 (was 0..120 whole)
    tofloat(p, 14, 4, 1.0 / POS_TOP)
    p.fop(14, 14, "*", 13)               # lo = STRT frames
    ctl_pos(p, 4, SM.LEN_REC, 10)        # v0.48: 0..120.00 (was 0..127 whole, as WDTH's record)
    tofloat(p, 15, 4, 1.0 / POS_TOP)
    p.fop(15, 15, "*", 13)
    # v0.22: never an empty region (an empty one ended the note, and a held note stayed
    # silent when the knob came back): at least MIN_REGION frames, or a 508th of the
    # sample (LEN 0: a quarter of LEN 1's), so LEN at its lowest loops a short stretch as
    # fast as it goes (the owner's "markers touching"); STRT at its end keeps that much
    p.fconst(12, 1.0 / 508.0)
    p.fop(12, 12, "*", 13)
    p.fconst(7, float(MIN_REGION))
    p.fop(12, 12, "MAX", 7)
    p.fop(12, 12, "MIN", 13)              # a sample shorter than that: all of it
    p.fop(15, 15, "MAX", 12)
    p.fop(7, 13, "-", 12)
    p.fop(14, 14, "MIN", 7)              # lo <= frames - that
    p.fop(15, 15, "+", 14)               # hi = lo + LEN frames
    p.trunc(4, 14)
    p.trunc(5, 15)
    v(p, 6, "frames")
    p.iop(5, 5, "MIN", 6)
    vs(p, "lo", 4)
    vs(p, "hi", 5)
    ctl_pos(p, 7, SM.LOOP_REC, 10)       # v0.48: 0..120.00: the loop point, in the whole sample
    tofloat(p, 7, 7, 1.0 / POS_TOP)
    p.fop(7, 7, "*", 13)
    p.trunc(6, 7)
    v(p, 4, "lo")
    v(p, 5, "hi")
    p.iop(6, 6, "MAX", 4)                # kept inside lo .. hi - 1
    p.iconst(12, -1)
    p.iop(12, 12, "+", 5)
    p.iop(6, 6, "MIN", 12)
    vs(p, "loop", 6)
    v(p, 0, "mach")                       # v0.18: STRETCH has no LOOP: it loops at STRT (the DT2's)
    p.iconst(12, SM.TYPE_OF["STRETCH"])
    p.if_(0, "EQ", 12, lambda: (v(p, 4, "lo"), vs(p, "loop", 4)), kind="i")


SLICE_WORDS = 3                                # a slice: start, end, loop (frames), after the frames


def slice_selection(p: Prog, d: int = 4) -> None:
    """v1.14 (kittito's 0.648, shared): Rd = SLCE's slice from its raw 0..127 (R10 the track's sound): 0 NOTE,
    even detents 1..63, and 127 slice 64 (csrc/sampler/slice_select.h). Clobbers R12."""
    ctl(p, d, SM.SLICE_REC, 10)
    p.iconst(12, 127)
    p.if_(d, "EQ", 12, lambda: p.iconst(d, 128), kind="i")
    p.lsh(d, d, -1)


def slice_bounds(p: Prog, L: Layout) -> None:
    """v0.19, SLICE (the DT2's, its type 5 handler): lo, hi, loop from the sample's own slice
    table (V['nsl'] slices of start, end, loop in frames, after its frames, on a word:
    dn2samples.py writes it). SLCE (0..127 -> 0..64, v1.14): 0 NOTE, the note picks the slice
    from C1 up, wrapping after the last, and the sample keeps its pitch; else slice SLCE,
    past the last held at it. LEN (0..127 -> 1..64) slices play on from it. No slices: the
    region is the whole sample (v0.23; v0.19..v0.22: empty, nothing played). Clobbers
    R0-R15, I1."""
    C = L.C
    p.iconst(4, 0)
    vs(p, "lo", 4)
    vs(p, "loop", 4)
    v(p, 5, "frames")
    vs(p, "hi", 5)
    v(p, 6, "nsl")

    def some():
        slice_selection(p)                     # 0..127 -> 0..64 (v1.14)
        v(p, 6, "nsl")

        def by_note():                         # (note - 24) mod nsl: from C1, as the DT2 (v0.33; C0 before)
            p.iconst(0, 1)
            vs(p, "fixed", 0)
            p.ld(5, C["note"])
            p.trunc(4, 5)
            p.iconst(12, -SM.SLICE_NOTE_BASE)
            p.iop(4, 12, "+", 4)
            tofloat(p, 2, 4)
            tofloat(p, 3, 6)
            PM._recip_inline(p, 5, 3, 13)
            p.fop(2, 2, "*", 5)
            p.trunc(7, 2)                      # toward 0; then one step either way
            tofloat(p, 2, 7)
            p.fop(2, 2, "*", 3)
            p.trunc(7, 2)                      # q nsl
            p.ipass(12, 4)
            p.iop(4, 12, "-", 7)
            v(p, 6, "nsl")
            p.iconst(12, 0)
            p.if_(4, "LT", 12, lambda: (p.ipass(12, 4), p.iop(4, 12, "+", 6)), kind="i")
            p.if_(4, "GE", 6, lambda: (p.ipass(12, 4), p.iop(4, 12, "-", 6)), kind="i")
            p.if_(4, "LT", 12, lambda: (p.ipass(12, 4), p.iop(4, 12, "+", 6)), kind="i")

        def by_knob():                         # min(s, nsl) - 1
            p.iop(4, 4, "MIN", 6)
            p.iconst(12, -1)
            p.iop(4, 12, "+", 4)
        p.ifz(4, "EQ", by_note, by_knob)
        p.st(C["a"], 4)                        # k
        p.ld(9, C["t"])
        PP.t146(p, 10, 9)
        ctl(p, 5, SM.SLEN_REC, 10)             # 0..127 -> 1..64 slices
        p.lsh(5, 5, -1)
        p.ld(4, C["a"])
        p.ipass(12, 4)
        p.iop(5, 12, "+", 5)                   # k + len - 1
        v(p, 6, "nsl")
        p.iconst(12, -1)
        p.iop(12, 12, "+", 6)
        p.iop(5, 5, "MIN", 12)
        p.st(C["b"], 5)                        # the last slice
        # the table: after the frames (2 or 4 bytes each), on a word
        v(p, 6, "frames")
        v(p, 8, "fmt")
        p.lsh(7, 6, 2)
        p.iconst(12, SM.FMT_I16)
        p.if_(8, "EQ", 12, lambda: p.lsh(7, 6, 1), kind="i")   # int16 mono 2 bytes; float32, stereo 4
        p.iconst(12, 3)
        p.iop(7, 12, "+", 7)
        p.iconst(12, -4)
        p.iop(7, 7, "AND", 12)
        v(p, 9, "base")
        p.iop(7, 9, "+", 7)
        v(p, 9, "sla")                         # v0.23: or the slice area's
        p.ifz(9, "NE", lambda: p.ipass(7, 9))
        p.st(C["c"], 7)                        # the table's address
        # slice k's start and loop, the last's end: k 12 bytes in = (k << 3) + (k << 2)
        def entry(word, kname):
            p.ld(4, C[kname])
            p.lsh(5, 4, 3)
            p.lsh(4, 4, 2)
            p.ipass(12, 5)
            p.iop(4, 12, "+", 4)
            p.ld(5, C["c"])
            p.ipass(12, 5)
            p.iop(4, 12, "+", 4)
            p.seti(1, 4)
            p.ldi(0, word, 1)
        entry(0, "a")
        p.iconst(12, 0)
        p.iop(0, 0, "MAX", 12)
        v(p, 6, "frames")
        p.iop(0, 0, "MIN", 6)
        vs(p, "lo", 0)
        entry(1, "b")
        v(p, 6, "frames")
        p.iop(0, 0, "MIN", 6)
        vs(p, "hi", 0)
        entry(2, "a")
        v(p, 4, "lo")
        v(p, 5, "hi")
        p.iop(0, 0, "MAX", 4)
        p.iconst(12, -1)
        p.iop(12, 12, "+", 5)
        p.iop(0, 0, "MIN", 12)
        vs(p, "loop", 0)
    p.ifz(6, "GT", some)


def live(p: Prog, L: Layout) -> None:
    """v0.15: ONESHOT, STRETCH and REPITCH follow STRT, LEN, LOOP and PLAY while the note
    sounds, as the DT2's do (GRID's slice and WERP's segments are taken at the note). The
    position stays where it is unless the region moved past it: then it is put at the
    region's start (forward) or end (backward); a region with nothing in it ends the note."""
    C = L.C
    v(p, 0, "mach")
    p.iconst(12, SM.TYPE_OF["GRID"])
    p.e("COMP(R0, R12);")

    def follow():
        p.ld(9, C["t"])
        PP.t146(p, 10, 9)
        v(p, 6, "frames")
        tofloat(p, 13, 6)
        oneshot_bounds(p, L)
        p.ld(9, C["t"])
        PP.t146(p, 10, 9)
        ctl(p, 4, SM.PLAY_REC, 10)
        p.lsh(4, 4, -5)
        vs(p, "mode", 4)
        v(p, 4, "lo")
        vs(p, "low", 4)
        v(p, 0, "mode")
        p.iconst(12, 1)
        p.if_(0, "EQ", 12, lambda: (v(p, 4, "loop"), vs(p, "low", 4)), kind="i")
        v(p, 4, "lo")
        v(p, 5, "hi")
        p.e("COMP(R4, R5);")

        # v0.49 (impbox, the owner: "the start indicator should move with the start knob, but
        # the sample playhead ... should accurately show where the playhead is"): the position
        # is never moved here. A note keeps reading where it is; the new STRT/LEN/LOOP take
        # effect at the next trig or the next loop pass (the wrap reads them), and a region
        # whose end has passed the position ends or wraps it as it would anyway. Before, the
        # position jumped to the region's start when STRT moved past it. (Safe: the position
        # is inside the slot, 0..frames, from the note's start, and the region never leaves it.)
        def empty():
            p.iconst(0, 0)
            vs(p, "on", 0)
        p._branch(lambda: s32(p.r[4]) - s32(p.r[5]) >= 0, "GE", empty, None)

    def not_grid():
        p.iconst(12, SM.TYPE_OF["WERP"])
        p.e("COMP(R0, R12);")

        def not_werp():                      # v0.19: SLICE takes its slices at the note too
            p.iconst(12, SM.TYPE_OF["SLICE"])
            p.e("COMP(R0, R12);")
            p._branch(lambda: p.r[0] != p.r[12], "NE", follow, None)
        p._branch(lambda: p.r[0] != p.r[12], "NE", not_werp, None)
    p._branch(lambda: p.r[0] != p.r[12], "NE", not_grid, None)


def region(p: Prog, L: Layout) -> None:
    """lo, hi (exclusive), loop and the start position for the latched machine, then on."""
    C = L.C
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    v(p, 6, "frames")
    tofloat(p, 13, 6)                        # F13 = frames
    p.ld(0, C["type"])
    p.iconst(12, SM.TYPE_OF["GRID"])
    p.e("COMP(R0, R12);")

    def grid():
        ctl(p, 4, SM.GRID_REC, 10)           # 0..120 -> 0..4
        # g = min(v // 24, 4) by repeated compare: (v >= 24) + (v >= 48) + ...
        p.iconst(5, 0)
        for k in (24, 48, 72, 96):
            p.iconst(12, k)
            p.if_(4, "GE", 12, lambda: (p.iconst(12, 1), p.iop(5, 12, "+", 5)), kind="i")
        p.iconst(6, 4)
        PP._shift_by(p, 6, 5)                # n = 4 << g
        p.iconst(12, -2)
        p.iop(7, 12, "-", 5)                 # -(2 + g)
        p.ld(9, C["t"])
        PP.t146(p, 10, 9)
        slice_selection(p)                   # 0..127 -> 0 NOTE, 1..64 the cell (v1.14: 127 is 64)
        p.iconst(0, 0)
        vs(p, "fixed", 0)

        def by_note():                       # NOTE: (note - 24) mod n picks it (from C1, as the DT2; v0.33), the pitch stays
            p.iconst(0, 1)
            vs(p, "fixed", 0)
            p.ld(5, C["note"])
            p.trunc(4, 5)
            p.iconst(12, -SM.SLICE_NOTE_BASE)
            p.iop(4, 12, "+", 4)
            p.iconst(12, -1)
            p.iop(12, 12, "+", 6)            # n - 1 (n is a power of two)
            p.iop(4, 4, "AND", 12)

        def by_knob():                       # min(n, s) - 1
            p.iop(4, 4, "MIN", 6)
            p.iconst(12, -1)
            p.iop(4, 12, "+", 4)
        p.ifz(4, "EQ", by_note, by_knob)    # R4 the cell s (0..n-1), R6 n, R7 -(2 + g)
        ctl(p, 5, SM.SLEN_REC, 10)           # 0..127 -> slices 1..64
        p.lsh(5, 5, -1)                      # LEN - 1
        p.iconst(12, 1)
        p.iop(12, 12, "+", 4)
        p.iop(5, 12, "+", 5)                 # the end cell, exclusive
        p.iop(5, 5, "MIN", 6)                # .. at most n
        # v1.14 (kittito's 0.648, shared): the bounds exact in integers, floor(k frames / n) for k = s and the end
        # cell, as k q + floor(k r / n) with q, r = frames // n, frames % n (n a power of two). Before, float32
        # products (lo = s x frames / n, hi = lo + len x frames / n) could put a cell's end a frame off the next
        # cell's start (a frame skipped or played twice across cells) and lose frames past 2^24.
        from ..md import core as MDK
        p.iconst(12, -1)
        p.iop(12, 12, "+", 6)                # n - 1
        v(p, 9, "frames")
        p.iop(8, 9, "AND", 12)               # r
        MDK._shift_r(p, 9, 9, 7)             # q
        for k in (4, 5):
            p.mul_ssi(12, k, 8)
            MDK._shift_r(p, 12, 12, 7)       # floor(k r / n)
            p.mul_ssi(k, k, 9)               # k q
            p.iop(k, 12, "+", k)
        vs(p, "lo", 4)
        vs(p, "loop", 4)
        vs(p, "hi", 5)

    def oneshot():
        oneshot_bounds(p, L)

    def slice_():                             # v0.19: the sample's own slices
        slice_bounds(p, L)

    def whole():                              # WERP: the whole sample, segment by segment
        p.iconst(4, 0)
        vs(p, "lo", 4)
        vs(p, "loop", 4)
        v(p, 5, "frames")
        vs(p, "hi", 5)

    def not_grid():
        p.ld(0, C["type"])
        p.iconst(12, SM.TYPE_OF["WERP"])
        p.e("COMP(R0, R12);")
        def not_werp():
            p.ld(0, C["type"])
            p.iconst(12, SM.TYPE_OF["SLICE"])
            p.e("COMP(R0, R12);")
            p._branch(lambda: p.r[0] == p.r[12], "EQ", slice_, oneshot)
        p._branch(lambda: p.r[0] == p.r[12], "EQ", whole, not_werp)
    p._branch(lambda: p.r[0] == p.r[12], "EQ", grid, not_grid)
    # an empty region plays nothing
    v(p, 4, "lo")
    v(p, 5, "hi")
    p.e("COMP(R4, R5);")

    def go():
        v(p, 0, "mode")
        p.iconst(12, 2)
        p.e("COMP(R0, R12);")

        def fwd():
            v(p, 4, "lo")
            vs(p, "pos", 4)

        def rev():
            v(p, 5, "hi")
            p.iconst(12, -1)
            p.iop(5, 12, "+", 5)
            vs(p, "pos", 5)
        p._branch(lambda: s32(p.r[0]) - s32(p.r[12]) >= 0, "GE", fwd, rev)
        # the backward floor: LOOP in REVERSE LOOP (it loops between LEN's end and LOOP),
        # the region's start otherwise
        v(p, 4, "lo")
        vs(p, "low", 4)
        v(p, 0, "mode")
        p.iconst(12, 1)
        p.e("COMP(R0, R12);")
        p._branch(lambda: p.r[0] == p.r[12], "EQ", lambda: (v(p, 4, "loop"), vs(p, "low", 4)), None)
        p.fconst(0, 0.0)
        vs(p, "frac", 0)
        # the time machines start here (v0.18): STRETCH's grain counter at 0, its new head
        # silent and its second head whole (the DT2 fades a note in from the second head);
        # WERP before its first segment, which the note's block starts (`werp_next`)
        p.fconst(0, 0.0)
        vs(p, "gp0", 0)
        p.fconst(0, 1.0)
        vs(p, "gp1", 0)
        p.iconst(0, 0)
        vs(p, "ph0", 0)
        vs(p, "wacc", 0)
        p.iconst(0, -1)
        vs(p, "seg", 0)
        p.iconst(0, 1)
        vs(p, "on", 0)
        p.ld(0, C["type"])
        p.iconst(12, SM.TYPE_OF["WERP"])
        p.if_(0, "EQ", 12, lambda: (p.iconst(0, 1), vs(p, "walive", 0), p.st(C["segnext"], 0),
                                    p.iconst(0, 0), vs(p, "on", 0)), kind="i")
        # the first block fades in -- but for ONESHOT from STRT 0, whose attack stays (the
        # DT2's ColdFire sends the declick flag, frame +0x73c, 0 only then)
        p.fconst(0, 0.0)
        vs(p, "fig", 0)
        p.iconst(0, 1)
        vs(p, "fin", 0)
        p.ld(0, C["type"])
        p.iconst(12, SM.TYPE_OF["ONESHOT"])

        def oneshot():
            p.ld(9, C["t"])
            PP.t146(p, 10, 9)
            ctl_pos(p, 4, SM.STRT_REC, 10)   # v0.48: 0 only at 0.00 (a fraction is a start past 0)
            p.ifz(4, "EQ", lambda: (p.iconst(0, 0), vs(p, "fin", 0)))
        p.if_(0, "EQ", 12, oneshot, kind="i")
    p._branch(lambda: s32(p.r[4]) - s32(p.r[5]) < 0, "LT", go, None)


def fetch(p: Prog, d: int, k: int) -> None:
    """Fd = the latched sample's frame Rk (R10 = its base): a float32, or (fmt 1) an
    int16 / 32768, read as the half of its 32-bit word. Clobbers R8, R12, R13, I1."""
    v(p, 8, "fmt")

    def f32():
        p.lsh(12, k, 2)
        p.ipass(13, 10)
        p.iop(12, 13, "+", 12)
        p.seti(1, 12)
        p.ldi(d, 0, 1)

    def i16():
        p.lsh(12, k, 1)
        p.ipass(13, 10)
        p.iop(13, 13, "+", 12)           # the frame's byte address
        p.iconst(12, -4)
        p.iop(12, 13, "AND", 12)
        p.seti(1, 12)
        p.ldi(d, 0, 1)                   # its 32-bit word
        p.iconst(12, 2)
        p.iop(13, 13, "AND", 12)
        p.ifz(13, "EQ", lambda: p.lsh(d, d, 16))    # the low half to the top
        p.iconst(12, 0xFFFF0000 - (1 << 32))
        p.iop(d, d, "AND", 12)           # the half alone, on top: a signed 32-bit value
        p.iconst(12, -31)
        p.float_(d, d, 12)               # / 2^31 = the int16 / 32768 (no ASHIFT: the runner lacks it)

    def i16s():                          # stereo: frame k's word, L its low half, R its high
        p.lsh(12, k, 2)
        p.ipass(13, 10)
        p.iop(12, 13, "+", 12)
        p.seti(1, 12)
        p.ldi(d, 0, 1)
        p.iconst(12, 0xFFFF0000 - (1 << 32))
        p.iop(13, d, "AND", 12)          # R on top
        p.lsh(d, d, 16)                  # L on top
        p.iconst(12, -32)
        p.float_(d, d, 12)               # L / 65536
        p.float_(13, 13, 12)             # R / 65536
        p.fop(8, d, "+", 13)             # (L + R) / 2, exact
        p.ld(12, ST.STW_L)               # stage 2b: + WL L + WR R (0 0: the mix; 1 -1: L; -1 1: R)
        p.fop(d, d, "*", 12)
        p.fop(8, 8, "+", d)
        p.ld(12, ST.STW_R)
        p.fop(13, 13, "*", 12)
        p.fop(d, 8, "+", 13)             # every step exact (17-bit values)

    def nonzero():
        p.iconst(12, SM.FMT_I16S)
        p.if_(8, "EQ", 12, i16s, i16, kind="i")
    p.ifz(8, "NE", nonzero if SM.STEREO else i16, f32)


def window(p: Prog, L: Layout) -> None:
    """C['b'], C['c']: the interpolator's tap window, [loop, hi) in the loop modes and
    [lo, hi) otherwise (the DT2's circular buffer over [w64, w68)). Clobbers R0, R4, R12."""
    C = L.C
    v(p, 4, "lo")
    v(p, 0, "mode")
    p.iconst(12, 1)
    p.if_(0, "EQ", 12, lambda: v(p, 4, "loop"), kind="i")
    p.iconst(12, 2)
    p.if_(0, "EQ", 12, lambda: v(p, 4, "loop"), kind="i")
    p.st(C["b"], 4)
    v(p, 4, "hi")
    p.st(C["c"], 4)


def tick(p: Prog, L: Layout, word: str) -> None:
    """One 96 kHz sample of the DT2's reader into C[word]: the six taps from pos (forward:
    s[pos..pos+5]; backward: s[pos-5..pos]) wrapping inside the window, against the
    coefficient row floor(frac 256). One copy of the code (a leaf subroutine).
    Clobbers R0-R3, R5-R15, I1, I3, I12."""
    p.call("tick", lambda: _tick(p, L))
    p.st(L.C[word], 7)


def _tick(p: Prog, L: Layout) -> None:
    C = L.C
    v(p, 2, "frac")
    p.fconst(12, 256.0)
    p.fop(2, 2, "*", 12)
    p.trunc(3, 2)
    p.iconst(12, POLY_ROWS - 1)
    p.iop(3, 3, "MIN", 12)
    p.iconst(12, 0)
    p.iop(3, 3, "MAX", 12)
    p.lsh(5, 3, 4)
    p.lsh(3, 3, 3)
    p.ipass(12, 5)
    p.iop(3, 12, "+", 3)                     # row * 24 bytes
    p.iconst(12, L.T["poly"])
    p.iop(3, 12, "+", 3)
    p.seti(3, 3)
    p.fconst(7, 0.0)
    v(p, 9, "pos")
    v(p, 10, "base")
    p.ld(14, C["b"])
    p.ld(15, C["c"])
    p.ipass(12, 15)
    p.iop(6, 12, "-", 14)                    # the window's length
    v(p, 0, "mode")
    p.iconst(12, 2)

    def fwd():
        for k in range(POLY_TAPS):
            fetch(p, 0, 9)
            p.ldi(1, k, 3)
            p.fop(0, 0, "*", 1)
            p.fop(7, 7, "+", 0)
            if k < POLY_TAPS - 1:
                p.iconst(12, 1)
                p.iop(9, 12, "+", 9)
                p.if_(9, "GE", 15, lambda: p.iop(9, 9, "-", 6), kind="i")

    def rev():
        for k in range(POLY_TAPS):
            fetch(p, 0, 9)
            p.ldi(1, POLY_TAPS - 1 - k, 3)
            p.fop(0, 0, "*", 1)
            p.fop(7, 7, "+", 0)
            if k < POLY_TAPS - 1:
                p.iconst(12, -1)
                p.iop(9, 12, "+", 9)
                p.if_(9, "LT", 14, lambda: (p.ipass(12, 9), p.iop(9, 12, "+", 6)), kind="i")
    def slow():                              # the taps wrap at the window's edge
        v(p, 0, "mode")
        p.iconst(12, 2)
        p.if_(0, "GE", 12, fwd, rev, kind="i")

    # v0.18: where the six taps lie inside the window, s[st .. st + 5] (st = pos forward,
    # pos - 5 backward: both are the row against six frames in order) are read in a row
    p.iconst(11, 0)
    p.if_(0, "LT", 12, lambda: p.iconst(11, -(POLY_TAPS - 1)), kind="i")
    p.iop(11, 11, "+", 9)                    # st
    p.iconst(13, 0)                          # inside: st >= lo and st + 5 < hi
    p.if_(11, "LT", 14, lambda: p.iconst(13, 1), kind="i")
    p.iconst(12, POLY_TAPS - 1)
    p.iop(12, 12, "+", 11)
    p.if_(12, "GE", 15, lambda: p.iconst(13, 1), kind="i")

    def fast():
        v(p, 8, "fmt")

        def f32():
            p.lsh(12, 11, 2)
            p.iop(12, 10, "+", 12)
            p.seti(1, 12)
            for k in range(POLY_TAPS):
                p.ldpost(5, 1)
                p.ldi(6, k, 3)
                p.fop(5, 5, "*", 6)
                p.fop(7, 7, "+", 5)

        def i16():
            p.lsh(12, 11, 1)
            p.iop(12, 10, "+", 12)           # s[st]'s byte address
            p.iconst(13, 2)
            p.iop(13, 12, "AND", 13)         # 2: it is a word's upper half
            p.iconst(14, -4)
            p.iop(12, 12, "AND", 14)
            p.seti(1, 12)
            for r in range(4):
                p.ldpost(r, 1)               # four words: eight frames from the aligned one
            p.iconst(8, -31)
            p.iconst(14, 0xFFFF0000 - (1 << 32))

            def taps(halves):
                for k, (w, upper) in enumerate(halves):
                    if upper:
                        p.iop(5, w, "AND", 14)
                    else:
                        p.lsh(5, w, 16)
                    p.float_(5, 5, 8)        # the frame / 32768
                    p.ldi(6, k, 3)
                    p.fop(5, 5, "*", 6)
                    p.fop(7, 7, "+", 5)
            even = [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)]
            odd = [(0, 1), (1, 0), (1, 1), (2, 0), (2, 1), (3, 0)]
            p.ifz(13, "EQ", lambda: taps(even), lambda: taps(odd))

        def i16s():                      # stereo: a word a frame, (L + R) / 2 each tap, or one channel
            p.lsh(12, 11, 2)
            p.iop(12, 10, "+", 12)
            p.seti(1, 12)
            p.iconst(8, -32)
            p.iconst(14, 0xFFFF0000 - (1 << 32))

            def mix():
                for k in range(POLY_TAPS):
                    p.ldpost(5, 1)
                    p.iop(6, 5, "AND", 14)   # R on top
                    p.lsh(5, 5, 16)          # L on top
                    p.float_(5, 5, 8)
                    p.float_(6, 6, 8)
                    p.fop(5, 5, "+", 6)      # (L + R) / 2
                    p.ldi(6, k, 3)
                    p.fop(5, 5, "*", 6)
                    p.fop(7, 7, "+", 5)

            def one(left):
                # audit trial U: L (or R) / 32768, what the weights 1 -1 (-1 1) make of the mix, bit for bit
                p.iconst(8, -31)
                for k in range(POLY_TAPS):
                    p.ldpost(5, 1)
                    if left:
                        p.lsh(5, 5, 16)
                    else:
                        p.iop(5, 5, "AND", 14)
                    p.float_(5, 5, 8)
                    p.ldi(6, k, 3)
                    p.fop(5, 5, "*", 6)
                    p.fop(7, 7, "+", 5)
            p.ld(0, ST.STW_L)            # stage 2b: the pass (0 the mix; 1.0 L; -1.0 R), read as an integer's sign
            p.ifz(0, "EQ", mix, lambda: p.ifz(0, "GT", lambda: one(True), lambda: one(False)))

        def nonzero():
            p.iconst(12, SM.FMT_I16S)
            p.if_(8, "EQ", 12, i16s, i16, kind="i")
        p.ifz(8, "NE", nonzero if SM.STEREO else i16, f32)
    p.ifz(13, "EQ", fast, slow)
    # the DT2's MAC keeps the sum's whole 16-bit steps, toward -inf: floor(32768 y) / 32768
    _floor16(p, 0, 1)


# Temporary storage for a single render, between the 16 relatch records and
# the shared tail. The sampler runs one voice and one channel at a time.
PHASE_ROWS = RELATCH + 16 * 16
PHASE_TICKS = PHASE_ROWS + 8 * POLY_TAPS * 4
PHASE_END = PHASE_TICKS + 64 * 4
PHASE_FLAG = PHASE_END                    # v1.08: while this render reads ready ticks, where they are, else 0
# v1.17: the batch's own words, after the flag (zeros at power-on, dnfw.waverider.dsp)
B_K, B_N1, B_ADDR, B_COUNT, B_DEST, B_ADV, B_OFF, B_KEYS, B_FRAMES, B_FROM = (PHASE_FLAG + 4 + 4 * k for k in range(10))
RTICKS_OLD = 0x2E0400                     # R's 64 ticks for a retrigger's first pass (the old note fading), to 0x2e0500
FRAMES = 0x2DD780                         # a block's frames as floats, L then R, in the region's first 2 KB, after the
FRAMES_N = 160                            # stereo voice's two starts (ST.HOT2); the first at FRAMES + 8
RTICKS = FRAMES + FRAMES_N * 8            # R's 64 ticks at any rate, made beside L's
FRAMES_KEY = RTICKS + 64 * 4              # the pool address the frames came from, and how many
RT_KEYS = FRAMES_KEY + 8                  # RTICKS' and RTICKS_OLD's, four words each: that address, the fraction and the rate
#                                           they started from, and where the ticks are
RATE_MAX = 2.25                           # frames a 96 kHz sample
assert int(64 * RATE_MAX) + 3 + POLY_TAPS - 1 + 1 + 7 <= FRAMES_N and RT_KEYS + 32 <= 0x2DDE00
assert B_FROM + 4 <= RTICKS_OLD and RTICKS_OLD + 256 <= 0x2E0500


def _batch_i16(p: Prog, L: Layout) -> None:
    """One block's 64 ticks of an int16 voice (one channel of a stereo sample), or leave it to tick(): R8 returns
    where the ticks are, 0 for none. As _tick and advance make them one by one, bit for bit:
    - v1.08 (kittito's reader): at the exact binary steps from phase zero, six samples serve all of a position's phases;
    - v1.17: any other pitch up to RATE_MAX, a tick at a time (any_ticks), a stereo sample's two sides in one go;
    - v1.17: the frames come from the pool (DDR) once a block, as floats in L1. A forward loop is read round its end, so its
      frames lie in a row like any others; a backward voice's lie in order and the ticks walk down them. Left to tick():
      a backward voice near its loop's start, a forward loop under 16 frames, the last blocks of a sample that ends.
    The retrigger's two passes still have their own voice and fade state. Keeps I2 (voice) and I4 (output). Only I1
    streams: the caller can leave circular lengths on I0, I3 and I5, so they use fixed displacements only."""
    C = L.C
    p.iconst(8, 0)
    v(p, 0, "frac")
    v(p, 1, "fmt")
    p.iconst(12, SM.FMT_I16)
    p.iop(1, 1, "-", 12)
    if SM.STEREO:                             # audit trial Y (F41): a pass of one channel of a stereo sample too
        p.st(ST.STCTR, 1)                     # 0 an int16 mono sample, 1 (FMT_I16S - FMT_I16) a stereo one

        def one_channel():
            p.ld(9, ST.STW_L)                 # 1.0 L, -1.0 R; 0 the mix (the slow reader's)
            p.ifz(9, "NE", lambda: p.iconst(1, 0))
        p.iconst(12, SM.FMT_I16S - SM.FMT_I16)
        p.if_(1, "EQ", 12, one_channel, kind="i")
    v(p, 7, "mode")
    v(p, 9, "on")
    p.ifz(9, "EQ", lambda: p.iconst(1, 1))    # R1: 0 a playing int16 voice, one channel; R0 its frac, R7 its mode

    def candidate():
        p.ld(2, C["rate"])
        p.iconst(11, 0)                       # source positions the block may read a tap row from (0: none)
        p.iconst(14, 0)                       # ticks per source position (0: any rate, below)

        def on_a_frame():
            for phases in (1, 2, 4, 8):
                p.fconst(12, 1.0 / phases)

                def matches(phases=phases):
                    p.iconst(11, 64 // phases)          # source positions
                    p.iconst(14, phases)               # ticks per source position
                    p.iconst(13, 24 * (256 // phases)) # bytes between coefficient rows
                p.if_(2, "EQ", 12, matches, kind="i")
        p.iconst(12, 2)
        p.if_(7, "GE", 12, lambda: p.ifz(0, "EQ", on_a_frame), kind="i")

        def any_rate():
            def fits():
                p.fconst(12, 64.0)
                p.fop(3, 2, "*", 12)
                p.trunc(11, 3)
                p.iconst(12, 3)               # (the fraction it starts from, and 64 roundings: two more at most)
                p.iop(11, 12, "+", 11)
            p.fconst(12, RATE_MAX)
            p.ifz(2, "GT", lambda: p.if_(2, "LT", 12, fits))
        p.ifz(11, "EQ", any_rate)

        def inside():                         # R3: the frames the taps read; R9: the first of them; R6: how many in a row
            v(p, 9, "pos")
            p.iconst(12, POLY_TAPS - 1)
            p.iop(3, 12, "+", 11)
            p.ld(10, C["c"])
            p.iop(6, 10, "-", 9)              # frames before the end
            p.ifz(6, "LE", lambda: p.iconst(11, 0))

            def forward():                    # to the end, or round a loop of 16 frames or more
                def past():
                    p.iconst(12, 2)

                    def loop():
                        p.ld(12, C["b"])
                        p.iop(10, 10, "-", 12)
                        p.iconst(12, 16)
                        p.if_(10, "LT", 12, lambda: p.iconst(11, 0), kind="i")
                    p.if_(7, "EQ", 12, loop, lambda: p.iconst(11, 0), kind="i")
                p.if_(3, "GT", 6, past, kind="i")

            def backward():                   # v1.17: the frames up to pos, in order; the ticks walk down them
                p.ipass(6, 3)
                p.iop(9, 9, "-", 3)
                p.iconst(12, 1)
                p.iop(9, 12, "+", 9)
                p.ld(10, C["b"])
                p.if_(9, "LT", 10, lambda: p.iconst(11, 0), kind="i")
            p.iconst(12, 2)
            p.if_(7, "GE", 12, forward, backward, kind="i")
            p.st(B_N1, 6)
            p.st(B_K, 3)
            p.st(B_FRAMES, 3)
            p.ifz(11, "NE", produce)
        p.ifz(11, "NE", inside)

    def produce():
        p.st(B_ADV, 11)                       # (the exact ratios' advance: any_ticks writes its own)
        address(8, 9)
        if not SM.STEREO:
            fill()
            return
        p.iconst(9, RT_KEYS)                  # which of R's two tick buffers: a retrigger renders the old note, then the new
        p.ld(12, C["kill"])
        p.ifz(12, "NE", lambda: p.iconst(9, RT_KEYS + 16))
        p.st(B_KEYS, 9)

        def r_made():                         # R's pass at any rate: L's made its ticks beside its own, from the same start
            p.seti(3, 9)
            p.ldi(12, 0, 3)

            def same_frames():
                p.ldi(12, 1, 3)

                def same_frac():
                    p.ldi(12, 2, 3)
                    p.if_(2, "EQ", 12, lambda: p.iconst(11, 0), kind="i")
                p.if_(0, "EQ", 12, same_frac, kind="i")
            p.if_(8, "EQ", 12, same_frames, kind="i")
        p.ld(12, ST.STW_L)
        p.ifz(12, "LT", lambda: p.ifz(14, "EQ", r_made))

        def made():
            p.ld(9, B_KEYS)
            p.seti(3, 9)
            p.ldi(8, 3, 3)
        p.ifz(11, "NE", fill, made)

    def address(d, k):                        # Rd = the pool address of frame Rk (R12)
        p.lsh(d, k, 1)
        if SM.STEREO:                         # a stereo sample's frame is a word
            p.ld(12, ST.STCTR)
            p.ifz(12, "NE", lambda: p.lsh(d, d, 1))
        v(p, 12, "base")
        p.iop(d, d, "+", 12)

    def fill():
        def exact_rows():
            p.iconst(10, L.T["poly"])
            p.iconst(12, PHASE_ROWS)
            p.seti(1, 12)
            p.ipass(15, 14)

            def copy_row():
                p.seti(3, 10)
                for k in range(POLY_TAPS):
                    p.ldi(0, k, 3)
                    p.stpost(1, 0)
                p.iop(10, 10, "+", 13)
            p.loop_r(15, None, copy_row)
        p.ifz(14, "NE", exact_rows)

        def mono():
            """B_COUNT frames from B_ADDR to B_DEST, each twice, in eights from the aligned word: the frame before B_DEST,
            which an odd address writes over, is put back"""
            p.ld(8, B_ADDR)
            p.ld(9, B_DEST)
            p.iconst(12, -8)
            p.iop(12, 12, "+", 9)
            p.seti(3, 12)
            p.ldi(2, 0, 3)
            p.iconst(12, 2)
            p.iop(12, 8, "AND", 12)
            p.lsh(12, 12, 2)
            p.iop(9, 9, "-", 12)              # an odd first frame: a frame lower
            p.seti(1, 9)
            p.iconst(12, -4)
            p.iop(9, 8, "AND", 12)
            p.ld(15, B_COUNT)
            p.iconst(12, 1 + 7)
            p.iop(15, 12, "+", 15)
            p.lsh(15, 15, -3)

            def eight():
                p.seti(0, 9)
                for k in range(4):
                    p.ldi(0, k, 0)
                    p.lsh(1, 0, 16)
                    p.float_(1, 1, 12)
                    p.stpost(1, 1)
                    p.stpost(1, 1)
                    p.iop(0, 0, "AND", 10)
                    p.float_(0, 0, 12)
                    p.stpost(1, 0)
                    p.stpost(1, 0)
                p.iconst(7, 16)
                p.iop(9, 9, "+", 7)
            p.iconst(12, -31)
            p.loop_r(15, None, eight, one=7)
            p.sti(0, 3, 2)
            p.sti(1, 3, 2)

        def stereo():
            p.ld(9, B_DEST)
            p.seti(1, 9)
            p.ld(9, B_ADDR)
            p.ld(15, B_COUNT)
            p.iconst(12, 3)
            p.iop(15, 12, "+", 15)
            p.lsh(15, 15, -2)

            def four():
                p.seti(0, 9)
                for k in range(4):
                    p.ldi(0, k, 0)
                    p.lsh(1, 0, 16)
                    p.float_(1, 1, 12)
                    p.stpost(1, 1)
                    p.iop(0, 0, "AND", 10)
                    p.float_(0, 0, 12)
                    p.stpost(1, 0)
                p.iconst(7, 16)
                p.iop(9, 9, "+", 7)
            p.iconst(12, -31)
            p.loop_r(15, None, four, one=7)

        def read():
            p.st(B_ADDR, 8)
            p.iconst(12, FRAMES + 8)
            p.st(B_DEST, 12)
            p.iconst(10, -65536)

            def piece():                      # to the end of what lies in a row, then from the loop's start again
                p.ld(3, B_K)
                p.ld(12, B_N1)
                p.iop(3, 3, "MIN", 12)
                p.st(B_COUNT, 3)
                if SM.STEREO:
                    p.ld(12, ST.STCTR)
                    p.ifz(12, "EQ", mono, stereo)
                else:
                    mono()
                p.ld(9, C["b"])
                p.ld(12, C["c"])
                p.iop(12, 12, "-", 9)
                p.st(B_N1, 12)
                address(8, 9)
                p.st(B_ADDR, 8)
                p.ld(9, B_COUNT)
                p.lsh(12, 9, 3)
                p.ld(8, B_DEST)
                p.iop(12, 12, "+", 8)
                p.st(B_DEST, 12)
                p.ld(8, B_K)
                p.iop(8, 8, "-", 9)
                p.st(B_K, 8)
            piece_top(p, piece, B_K)
        if SM.STEREO:
            def r_frames():                   # R's pass, exact ratio: L's read these very frames for both
                p.ld(9, FRAMES_KEY)
                p.ld(12, FRAMES_KEY + 4)
                p.ld(3, B_K)
                p.if_(12, "LT", 3, lambda: p.iconst(9, 0), kind="i")

                def fresh():
                    p.st(FRAMES_KEY, 8)
                    p.st(FRAMES_KEY + 4, 3)
                    read()
                p.if_(9, "NE", 8, fresh, kind="i")
            r_frames()
        else:
            read()

        def position():
            p.seti(0, 8)
            for k in range(POLY_TAPS):
                p.ldi(k, 2 * k, 0)
            p.iconst(12, 8)
            p.iop(8, 8, "+", 12)
            p.iconst(13, PHASE_ROWS)
            p.ipass(15, 14)

            def phase():
                p.seti(3, 13)
                p.fconst(7, 0.0)
                for k in range(POLY_TAPS):
                    p.ldi(6, k, 3)
                    p.fop(6, k, "*", 6)
                    p.fop(7, 7, "+", 6)
                p.iconst(12, 4 * POLY_TAPS)
                p.iop(13, 13, "+", 12)
                # Keep all six source registers live for the next phase.
                _floor16(p, 9, 10)
                p.stpost(1, 7)
            p.loop_r(15, None, phase)

        def exact():
            p.iconst(8, FRAMES + 8)
            if SM.STEREO:
                p.ld(9, ST.STW_L)
                p.lsh(9, 9, -31)              # this pass's channel: 0 L, 1 R
                p.lsh(9, 9, 2)
                p.ld(12, ST.STCTR)
                p.ifz(12, "NE", lambda: p.iop(8, 8, "+", 9))
            p.loop_r(11, None, position)
            p.iconst(8, PHASE_TICKS)

        def any_ticks():
            """64 ticks as _tick and advance make them one by one: the row floor(frac 256), six taps in order, floor16,
            frac += rate. Stereo: both sides, R's into its own buffer, with what they started from."""
            v(p, 2, "frac")
            p.iconst(8, FRAMES + 8)
            p.iconst(11, 8)

            def back():                       # its first six taps are the last six frames
                p.ld(9, B_FRAMES)
                p.lsh(9, 9, 3)
                p.iconst(12, FRAMES + 8 - 8 * POLY_TAPS)
                p.iop(8, 12, "+", 9)
                p.iconst(11, -8)
            v(p, 9, "mode")
            p.iconst(12, 2)
            p.if_(9, "LT", 12, back, kind="i")
            p.st(B_FROM, 8)

            def ticks(both):
                def tick1():
                    p.fconst(12, 256.0)
                    p.fop(3, 2, "*", 12)
                    p.trunc(3, 3)
                    p.iconst(12, POLY_ROWS - 1)
                    p.iop(3, 3, "MIN", 12)
                    p.lsh(12, 3, 4)
                    p.lsh(3, 3, 3)
                    p.iop(3, 12, "+", 3)       # row * 24 bytes
                    p.iconst(12, L.T["poly"])
                    p.iop(3, 12, "+", 3)
                    p.seti(3, 3)
                    p.seti(0, 8)
                    for k in range(POLY_TAPS):
                        p.ldi(5, k, 3)
                        p.ldi(6, 2 * k, 0)
                        p.fop(6, 6, "*", 5)
                        p.fpass(7, 6) if not k else p.fop(7, 7, "+", 6)
                        if both:
                            p.ldi(6, 2 * k + 1, 0)
                            p.fop(6, 6, "*", 5)
                            p.fpass(13, 6) if not k else p.fop(13, 13, "+", 6)
                    _floor16(p, 9, 10)
                    p.stpost(1, 7)
                    if both:
                        p.fpass(7, 13)
                        _floor16(p, 9, 10)
                        p.seti(5, 14)          # (I5 is never post-modified: its L register is stock's)
                        p.sti(0, 5, 7)
                        p.iop(14, 14, "+", 1)
                    p.fop(2, 2, "+", 4)
                    p.trunc(5, 2)              # whole frames
                    p.iconst(12, 0)
                    p.float_(6, 5, 12)
                    p.fop(2, 2, "-", 6)
                    p.mul_ssi(5, 5, 11)        # 8 bytes a frame, down for a backward voice
                    p.iop(8, 8, "+", 5)
                p.ld(8, B_FROM)
                p.ld(4, C["rate"])
                p.iconst(15, 64)
                p.loop_r(15, None, tick1)

            def stereo_ticks():
                p.ld(9, B_KEYS)
                p.seti(3, 9)
                p.ld(12, FRAMES_KEY)
                p.sti(0, 3, 12)
                p.sti(1, 3, 2)
                p.ld(12, C["rate"])
                p.sti(2, 3, 12)
                p.iconst(12, RTICKS)
                p.iconst(10, RT_KEYS)
                p.if_(9, "NE", 10, lambda: p.iconst(12, RTICKS_OLD), kind="i")
                p.sti(3, 3, 12)
                p.st(B_OFF, 12)
                p.ipass(14, 12)                # (I5, the decimator's pointer, is set after this, render)
                p.iconst(1, 4)
                ticks(True)
            if SM.STEREO:
                p.ld(12, ST.STCTR)
                p.ifz(12, "EQ", lambda: ticks(False), stereo_ticks)
            else:
                ticks(False)
            vs(p, "frac", 2)
            p.ld(12, B_FROM)
            p.iop(9, 8, "-", 12)
            p.ifz(9, "LT", lambda: p.iop(9, 12, "-", 8))
            p.lsh(9, 9, -3)
            p.st(B_ADV, 9)                    # whole frames gone by, either way
            p.iconst(8, PHASE_TICKS)
            if SM.STEREO:                      # (R's own pass, when L's ticks were not its own: the side it is)
                def r_side():
                    p.ld(9, ST.STW_L)
                    p.ifz(9, "LT", lambda: p.ld(8, B_OFF))
                p.ld(12, ST.STCTR)
                p.ifz(12, "NE", r_side)
        p.iconst(12, PHASE_TICKS)
        p.seti(1, 12)
        p.ifz(14, "NE", exact, any_ticks)
        v(p, 9, "pos")
        p.ld(3, B_ADV)

        def on():                             # as advance's, once for each time round: pos = loop + (pos - hi)
            p.iop(9, 9, "+", 3)
            p.ld(10, C["c"])
            p.ld(12, C["b"])
            p.iop(5, 10, "-", 12)

            def round_():
                p.iop(9, 9, "-", 5)
            p.iop(6, 9, "-", 10)
            p.ifz(6, "GE", lambda: again_ge(p, round_, 9, 10))
        p.iconst(12, 2)
        v(p, 7, "mode")
        p.if_(7, "GE", 12, on, lambda: p.iop(9, 9, "-", 3), kind="i")
        vs(p, "pos", 9)
    p.ifz(1, "EQ", candidate)


def again_ge(p: Prog, body, a: int, b: int) -> None:
    """BODY, again while Ra >= Rb"""
    top = p.label("ag")
    p.place(top)
    if p.run:
        while True:
            body()
            if s32(p.r[a]) < s32(p.r[b]):
                return
    body()
    p.e(f"COMP(R{a}, R{b});")
    p.jump("GE", top)


def piece_top(p: Prog, body, count: int) -> None:
    """BODY, again while the word at COUNT is over 0"""
    top = p.label("pc")
    p.place(top)
    if p.run:
        while True:
            body()
            if s32(p.mem.get(count)) <= 0:
                return
    body()
    p.ld(8, count)
    p.e("R8 = PASS R8;")
    p.jump("GT", top)


def _floor16(p: Prog, i: int, f: int) -> None:
    """The DT2's floor(32768 y) / 32768, in F7, with two caller-supplied temporaries."""
    p.fconst(12, 32768.0)
    p.fop(7, 7, "*", 12)
    p.trunc(i, 7)
    p.iconst(12, 0)
    p.float_(f, i, 12)
    p.if_(7, "LT", f, lambda: (p.iconst(12, -1), p.iop(i, 12, "+", i)))
    p.iconst(12, -15)
    p.float_(7, i, 12)


def decimate(p: Prog, L: Layout, ye: str, yo: str, d: int) -> None:
    """(one copy: a leaf subroutine, F0 its output) -- see _decimate"""
    p.call(f"decim_{ye}_{yo}", lambda: _decimate(p, L, ye, yo, 0))
    if d != 0:
        p.fpass(d, 0)


def _decimate(p: Prog, L: Layout, ye: str, yo: str, d: int) -> None:
    """Fd = the DT2's 2:1 decimator's next output from the 96 kHz pair C[ye], C[yo]: half
    the sum of a fourth-order all-pass of the even samples and the odd ones four outputs
    late (its 0xb80000), in its order of operations. The voice's twelve words at I5: the
    even inputs e1..e4, the all-pass's outputs h1..h4, the odd ring r0..r3.
    Clobbers R0-R3, R5-R7, R12, I0."""
    C = L.C
    p.iconst(12, L.T["decim"] if L.DCOEF is None else L.DCOEF)
    p.seti(0, 12)                            # c0..c3 at DM(k, I0)
    p.ld(0, C[ye])
    p.ldi(1, 3, 0)
    p.fop(2, 0, "*", 1)                      # xe c3
    for e, k, first in ((0, 2, True), (1, 1, False), (2, 0, False)):
        p.ldi(5, e, 5)                       # e1, e2, e3
        p.ldi(1, k, 0)
        p.fop(5, 5, "*", 1)
        if first:
            p.fop(2, 2, "+", 5)
        else:
            p.fop(2, 5, "+", 2)
    p.ldi(5, 3, 5)                           # + e4
    p.fop(2, 5, "+", 2)
    for h, k in ((4, 0), (5, 1), (6, 2), (7, 3)):
        p.ldi(5, h, 5)                       # - h1 c0 .. - h4 c3
        p.ldi(1, k, 0)
        p.fop(5, 5, "*", 1)
        p.fop(2, 2, "-", 5)
    p.ldi(6, 11, 5)                          # the odd sample four outputs back
    for a, b in ((3, 2), (2, 1), (1, 0), (7, 6), (6, 5), (5, 4), (11, 10), (10, 9), (9, 8)):
        p.ldi(5, b, 5)
        p.sti(a, 5, 5)
    p.sti(0, 5, 0)                           # e1 = xe
    p.sti(4, 5, 2)                           # h1 = the all-pass's output
    p.ld(7, C[yo])
    p.sti(8, 5, 7)                           # r0 = xo
    p.fop(2, 2, "+", 6)
    p.fconst(12, 0.5)
    p.fop(d, 2, "*", 12)


def dec_reset(p: Prog, L: Layout) -> None:
    """the voice's decimator cleared (the DT2 resets it at each note). Clobbers R0, R5,
    R6, R12, I5."""
    dec_at(p, L)
    p.iconst(0, 0)
    for k in range(DEC_WORDS):
        p.sti(k, 5, 0)


def dec_at(p: Prog, L: Layout) -> None:
    """I5 = this voice's decimator words: dec + t (32 + 16). Clobbers R5, R6, R9, R12."""
    p.ld(9, L.C["t"])
    p.lsh(5, 9, 5)
    p.lsh(6, 9, 4)
    p.ipass(12, 5)
    p.iop(5, 12, "+", 6)
    p.iconst(12, L.dec)
    p.iop(5, 12, "+", 5)
    p.seti(5, 5)


def main_makeup(p: Prog, L: Layout, f: int) -> None:
    """v0.66: Ff x 10^(MAIN_PLAY_DB / 20) when the voice plays a FLEX take of MAIN or IN ('sla'
    negative and no slices, a take; MAIN_MARK set by the recorder). Clobbers R9, R12, F12."""
    v(p, 9, "sla")
    v(p, 12, "nsl")
    p.ifz(12, "NE", lambda: p.iconst(9, 0))   # a slice table's address, not a take

    def take():
        p.iconst(12, SM.MAIN_MARK)
        p.iop(9, 9, "AND", 12)
        p.ifz(9, "NE", lambda: (p.fconst(12, 10.0 ** (SM.MAIN_PLAY_DB / 20.0)), p.fop(f, f, "*", 12)))
    p.ifz(9, "LT", take)


def render(p: Prog, L: Layout) -> None:
    """ONESHOT, REPITCH and GRID (v0.18): the DT2's reader. Each output sample is two
    96 kHz samples of the six-tap interpolator (`tick`), stepping half the block's rate,
    through the 2:1 decimator; a voice that ends inside the next two blocks fades out
    over this one and ends (`end_fade`)."""
    C = L.C
    buffer(p, L)
    v(p, 0, "on")

    def setup():
        end_fade(p, L, 64)
        window(p, L)
        p.ld(0, C["rate"])
        p.fconst(12, 0.5)
        p.fop(0, 0, "*", 12)
        p.st(C["rate"], 0)                    # frames a 96 kHz sample
    p.ifz(0, "NE", setup)
    p.iconst(12, L.T["gain"])
    p.seti(0, 12)
    p.ldi(1, 0, 0)
    p.ld(0, C["lev"])
    p.fop(0, 0, "*", 1)
    main_makeup(p, L, 0)                      # v0.66: a MAIN / IN take's +MAIN_PLAY_DB
    p.st(C["tmp"], 0)                         # LEV with the make-up (C['lev'] stays: a retrigger renders twice)
    if L.DCOEF is not None:                   # v1.14: the decimator's c0..c3 to L1 for this block (R0 only)
        for k in range(4):
            p.ld(0, L.T["decim"] + 4 * k)
            p.st(L.DCOEF + 4 * k, 0)

    def ordinary_pair():
        for word in ("x", "y"):
            v(p, 0, "on")

            def play(word=word):
                tick(p, L, word)
                advance(p, L)

            p.ifz(0, "NE", play, lambda word=word: (p.fconst(0, 0.0), p.st(C[word], 0)))

    def sample():
        def batch():
            for word in ("x", "y"):
                p.ldpost(0, 1)
                p.st(C[word], 0)
        p.ld(0, PHASE_FLAG)                   # one loop for both readers (smp.asm's 24 KB room)
        p.ifz(0, "NE", batch, ordinary_pair)
        decimate(p, L, "x", "y", 0)
        p.ld(3, C["tmp"])
        p.fop(0, 0, "*", 3)
        faded(p, L, 0)
        v(p, 5, "fin")

        def fade_in():                       # 0, 1/31, .. 1 over the note's first block
            v(p, 6, "fig")
            p.fop(0, 0, "*", 6)
            p.fconst(12, 1.0 / 31.0)
            p.fop(6, 6, "+", 12)
            p.fconst(12, 1.0)
            p.fop(6, 6, "MIN", 12)
            vs(p, "fig", 6)
        p.ifz(5, "NE", fade_in)
        out(p, L, 0)
    p.call("batch_i16", lambda: _batch_i16(p, L))   # v1.08: kittito's T20/T25 fast PCM reader
    p.st(PHASE_FLAG, 8)
    dec_at(p, L)                              # (I5: the batch uses it; keeps R8, I1)
    p.seti(1, 8)                             # decimate, faded and out preserve I1
    p.loop(C["count"], 32, sample)
    p.iconst(0, 0)
    vs(p, "fin", 0)
    v(p, 0, "fade")
    p.ifz(0, "NE", lambda: (p.iconst(0, 0), vs(p, "on", 0)))


def advance(p: Prog, L: Layout) -> None:
    """frac += rate; pos moves by its whole part in the play direction; at the region's
    end the voice loops (from loop forward, or from hi - 1 back to loop backward) or stops."""
    C = L.C
    v(p, 2, "frac")
    p.ld(3, C["rate"])
    p.fop(2, 2, "+", 3)
    p.trunc(5, 2)                            # whole frames
    p.iconst(12, 0)
    p.float_(6, 5, 12)
    p.fop(2, 2, "-", 6)
    vs(p, "frac", 2)
    v(p, 9, "pos")
    v(p, 7, "mode")
    p.iconst(12, 2)
    p.e("COMP(R7, R12);")

    def fwd():
        p.ipass(12, 9)
        p.iop(9, 12, "+", 5)
        v(p, 10, "hi")
        p.e("COMP(R9, R10);")

        def end():
            v(p, 7, "mode")
            p.iconst(12, 2)
            p.e("COMP(R7, R12);")

            def loop():                       # pos = loop + (pos - hi), kept inside
                p.ipass(12, 9)
                p.iop(9, 12, "-", 10)
                v(p, 11, "loop")
                p.ipass(12, 11)
                p.iop(9, 12, "+", 9)
                p.iconst(12, -1)
                p.iop(12, 12, "+", 10)
                p.iop(9, 9, "MIN", 12)
                vs(p, "pos", 9)

            def stop():
                p.iconst(0, 0)
                vs(p, "on", 0)
            p._branch(lambda: p.r[7] == p.r[12], "EQ", loop, stop)
        p._branch(lambda: s32(p.r[9]) - s32(p.r[10]) >= 0, "GE", end,
                  lambda: vs(p, "pos", 9))

    def rev():
        p.ipass(12, 9)
        p.iop(9, 12, "-", 5)
        v(p, 10, "low")
        p.e("COMP(R9, R10);")

        def end():
            v(p, 7, "mode")
            p.iconst(12, 1)
            p.e("COMP(R7, R12);")

            def loop():                       # back to hi - 1 less what overshot
                p.ipass(12, 10)
                p.iop(9, 12, "-", 9)          # overshoot = low - pos
                v(p, 11, "hi")
                p.iconst(12, -1)
                p.iop(12, 12, "+", 11)
                p.iop(9, 12, "-", 9)
                p.iop(9, 9, "MAX", 10)        # never below the floor
                vs(p, "pos", 9)

            def stop():
                p.iconst(0, 0)
                vs(p, "on", 0)
            p._branch(lambda: p.r[7] == p.r[12], "EQ", loop, stop)
        p._branch(lambda: s32(p.r[9]) - s32(p.r[10]) < 0, "LT", end,
                  lambda: vs(p, "pos", 9))
    p._branch(lambda: s32(p.r[7]) - s32(p.r[12]) >= 0, "GE", fwd, rev)


def tempo(p: Prog, L: Layout) -> None:
    """C['sr'] = the region's frames over BARS at the tempo, in output samples: the
    source frames a sample. BARS (0..100) picks 1, 2, 4 or 8 bars; the tempo is the frame's
    word at 216, BPM x 120 (120 BPM if it reads 0). Also C['dir'] (+1 or -1, PLAY), C['play']
    and, for WERP, C['nseg'], C['smode'], and the DT2's segment clock: C['nin'] its step a
    block ((BPM x 120 x 16) >> BARS) and C['nout'] a segment's length (691,200,000 >>
    log2(nseg)). One copy (a leaf subroutine). Clobbers R0-R15, I1, I12."""
    p.call("tempo", lambda: _tempo(p, L))


def _tempo(p: Prog, L: Layout) -> None:
    C = L.C
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    ctl(p, 4, SM.BARS_REC, 10)               # 0..100 -> 0..3: 1, 2, 4, 8 bars (v0.18, the DT2's)
    p.iconst(5, 0)
    for k in SM.BARS_STEPS[:len(SM.BARS) - 1]:
        p.iconst(12, k)
        p.if_(4, "GE", 12, lambda: (p.iconst(12, 1), p.iop(5, 12, "+", 5)), kind="i")
    p.st(C["b"], 5)                          # BARS' index (WERP's segments, below)
    p.iconst(8, 1)
    p.float_(8, 8, 5)                        # bars = 2^idx
    p.fconst(12, 4 * 60 * 48000 * 120.0)
    p.fop(8, 8, "*", 12)                     # bars x 1.3824e9
    # v0.44 BOUNCE: a take (sla negative: its steps in the low bits) lasts its steps at the
    # tempo, not BARS: steps x 60 x 48000 x 120 / 4
    v(p, 11, "sla")
    v(p, 12, "nsl")
    p.ifz(12, "NE", lambda: p.iconst(11, 0))  # a slice table's address, not a take

    def steps():
        p.iconst(12, 0x7FFF)
        p.iop(11, 11, "AND", 12)
        tofloat(p, 8, 11)
        p.fconst(12, 60 * 48000 * 120.0 / 4)
        p.fop(8, 8, "*", 12)
    p.ifz(11, "LT", steps)
    p.iconst(10, 0)
    PP.half(p, 6, TEMPO_OFFSET, 10)
    p.ifz(6, "EQ", lambda: p.iconst(6, 120 * 120))
    tofloat(p, 7, 6)
    p.st(C["nin"], 6)                        # BPM x 120, for WERP's clock below
    PM._recip_inline(p, 9, 7, 13)
    p.fop(8, 8, "*", 9)                      # the output samples BARS lasts
    PM._recip_inline(p, 9, 8, 13)
    v(p, 4, "hi")
    v(p, 5, "lo")
    v(p, 0, "mach")                          # v0.18: WERP's lo..hi is its segment: the whole sample
    p.iconst(12, SM.TYPE_OF["WERP"])
    p.if_(0, "EQ", 12, lambda: (v(p, 4, "frames"), p.iconst(5, 0)), kind="i")
    p.ipass(12, 4)
    p.iop(4, 12, "-", 5)
    tofloat(p, 6, 4)
    p.fop(6, 6, "*", 9)
    p.st(C["sr"], 6)
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    ctl(p, 0, SM.PLAY_REC, 10)               # PLAY (v0.18: from the record; WERP's V['mode'] is its segment's)
    p.lsh(0, 0, -5)
    p.st(C["play"], 0)
    p.iconst(1, 1)
    p.iconst(12, 2)
    p.if_(0, "LT", 12, lambda: p.iconst(1, -1), kind="i")
    p.st(C["dir"], 1)
    # WERP (v0.18, the DT2's): SEG (0..120) -> a segment of 1/32, 1/16 or 1/8 bar, so
    # (32 >> SEG) << BARS segments: 2^(5 - SEG + BARS); MODE (0..127) -> 0..3
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    ctl(p, 4, SM.SEG_REC, 10)
    p.ld(5, C["b"])
    p.iconst(12, 5)
    p.iop(5, 12, "+", 5)
    for k in SM.SEG_STEPS[:len(SM.SEGS) - 1]:
        p.iconst(12, k)
        p.if_(4, "GE", 12, lambda: (p.iconst(12, -1), p.iop(5, 12, "+", 5)), kind="i")
    p.iconst(6, 1)
    PP._shift_by(p, 6, 5)                    # nseg = 2^(5 - SEG + BARS)
    p.st(C["nseg"], 6)
    # the DT2's segment clock (its ColdFire, each frame): the step (BPM x 120 x 16) >> BARS,
    # a segment 691,200,000 >> log2(nseg); a boundary when the sum reaches it
    p.iconst(6, 691200000 >> 3)                # log2(nseg) is 3 (1/8, 1 bar) .. 8 (1/32, 8 bars)
    for k in (4, 5, 6, 7, 8):
        p.iconst(12, k)
        p.if_(5, "GE", 12, lambda: p.lsh(6, 6, -1), kind="i")
    p.st(C["nout"], 6)
    p.ld(6, C["nin"])
    p.lsh(6, 6, 4)
    p.ld(4, C["b"])
    for k in (1, 2, 3):
        p.iconst(12, k)
        p.if_(4, "GE", 12, lambda: p.lsh(6, 6, -1), kind="i")
    p.st(C["nin"], 6)
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    ctl(p, 4, SM.MODE_REC, 10)
    p.lsh(4, 4, -5)
    p.st(C["smode"], 4)


def read_at(p: Prog, L: Layout, d: int, x: int) -> None:
    """Fd = the latched sample at frame position Fx (float), linear, held inside
    0 .. frames - 1. Clobbers R0-R13, I1."""
    C = L.C
    p.fpass(11, x)
    p.trunc(9, 11)
    p.iconst(12, 0)
    p.iop(9, 9, "MAX", 12)
    v(p, 6, "frames")
    p.iconst(12, -2)
    p.iop(12, 12, "+", 6)
    p.iconst(13, 0)
    p.iop(12, 12, "MAX", 13)
    p.iop(9, 9, "MIN", 12)                   # i in 0 .. frames - 2
    tofloat(p, 2, 9)
    p.fop(2, 11, "-", 2)                     # frac (may leave 0..1 at the ends: held)
    p.fconst(12, 0.0)
    p.fop(2, 2, "MAX", 12)
    p.fconst(12, 1.0)
    p.fop(2, 2, "MIN", 12)
    p.st(C["x"], 2)
    v(p, 10, "base")
    fetch(p, 3, 9)
    p.iconst(12, 1)
    p.iop(11, 12, "+", 9)
    v(p, 10, "base")
    fetch(p, 4, 11)
    p.ld(2, C["x"])
    p.fop(4, 4, "-", 3)
    p.fop(4, 4, "*", 2)
    p.fop(d, 3, "+", 4)


GRAIN_XF = 128                            # STRETCH's crossfade after a jump, output samples
T_MIN, T_MAX = 0.125, 4.0                 # STRETCH's time rate, clamped (the DT2's 0x3e000000 .. 0x40800000)


def read2(p: Prog, L: Layout, d: int, i: int, f: int) -> None:
    """Fd = s[Ri] (1 - Ff) + s[Ri + 1] Ff, the next frame held at the sample's end: the
    DT2 STRETCH's two-tap read (one copy: a leaf subroutine on R9, F3 -> F4). Ri inside
    0 .. frames - 1. Clobbers R0-R3, R6, R8-R13, I1, I12; keeps Ri in C['x'], Ff in C['y']."""
    assert (d, i, f) == (4, 9, 3)
    p.call("read2", lambda: _read2(p, L, d, i, f))


def _read2(p: Prog, L: Layout, d: int, i: int, f: int) -> None:
    C = L.C
    p.st(C["x"], i)
    p.st(C["y"], f)
    v(p, 10, "base")
    fetch(p, 0, i)
    p.ld(9, C["x"])
    p.iconst(12, 1)
    p.iop(11, 12, "+", 9)
    v(p, 6, "frames")
    p.iconst(12, -1)
    p.iop(12, 12, "+", 6)
    p.iop(11, 11, "MIN", 12)
    v(p, 10, "base")
    fetch(p, 1, 11)
    p.ld(2, C["y"])
    p.fop(1, 1, "-", 0)
    p.fop(1, 1, "*", 2)
    p.fop(d, 0, "+", 1)


def end_fade(p: Prog, L: Layout, ahead: int = 64) -> None:
    """V['fade'] = 1 when the voice, not looping, passes its region's end within AHEAD
    output samples (the DT2's look-ahead, two blocks: such a block is faded 1 -> 0 and the
    voice ends after it); V['fg'] = 1, the block's first gain. Rate in C['rate'] (frames
    an output sample, > 0). Clobbers R0-R7, R12."""
    C = L.C
    p.iconst(0, 0)
    vs(p, "fade", 0)
    p.fconst(0, 1.0)
    vs(p, "fg", 0)
    v(p, 7, "mode")
    p.iconst(12, 3)

    def once():                                # FWD: pos + 32 rate >= hi
        v(p, 4, "pos")
        tofloat(p, 4, 4)
        v(p, 5, "frac")
        p.fop(4, 4, "+", 5)
        p.ld(5, C["rate"])
        p.fconst(12, float(ahead))
        p.fop(5, 5, "*", 12)
        p.fop(4, 4, "+", 5)
        v(p, 6, "hi")
        tofloat(p, 6, 6)
        p.if_(4, "GE", 6, lambda: (p.iconst(0, 1), vs(p, "fade", 0)))

    def rev_once():                            # REV: pos - 32 rate < low
        v(p, 4, "pos")
        tofloat(p, 4, 4)
        v(p, 5, "frac")
        p.fop(4, 4, "+", 5)
        p.ld(5, C["rate"])
        p.fconst(12, float(ahead))
        p.fop(5, 5, "*", 12)
        p.fop(4, 4, "-", 5)
        v(p, 6, "low")
        tofloat(p, 6, 6)
        p.if_(4, "LT", 6, lambda: (p.iconst(0, 1), vs(p, "fade", 0)))
    p.if_(7, "EQ", 12, once, kind="i")
    p.ifz(7, "EQ", rev_once)
    p.ld(0, C["kill"])                        # a retrigger's first pass: the old note fades out
    p.ifz(0, "NE", lambda: (p.iconst(0, 1), vs(p, "fade", 0)))


def faded(p: Prog, L: Layout, x: int) -> None:
    """Fx *= V['fg'], which steps 1 -> 0 over the block when V['fade'] is set (1/31 a
    sample, as the DT2's). Clobbers R5, R6, R12."""
    v(p, 5, "fade")

    def ramp():
        v(p, 6, "fg")
        p.fop(x, x, "*", 6)
        p.fconst(12, 1.0 / 31.0)
        p.fop(6, 6, "-", 12)
        p.fconst(12, 0.0)
        p.fop(6, 6, "MAX", 12)
        vs(p, "fg", 6)
    p.ifz(5, "NE", ramp)


def render_stretch(p: Prog, L: Layout) -> None:
    """STRETCH as the DT2's (its reader at 0x1c5576, docs/sampler.md): one read head moves
    at the note's pitch (C['rate'] frames a sample); every 2048 samples it jumps by
    (T - rate) 2048 frames, T the time rate that makes the region last BARS (C['sr'],
    clamped to 1/8 .. 4), so that on average it moves at T; for 128 samples after a jump
    the old head (where the head would have been) crossfades linearly into the new one.
    Two-tap linear reads, the old head with the new one's fraction. The region loops at
    its own start (the DT2's STRETCH has no LOOP)."""
    C = L.C
    buffer(p, L)
    p.ld(0, C["lev"])                         # v0.66: LEV, a MAIN / IN take's made up (C['lev'] stays)
    main_makeup(p, L, 0)
    p.st(C["tmp"], 0)
    # the jump this block: (T - rate) 2048, by the play direction
    p.ld(0, C["sr"])
    p.fconst(12, T_MIN)
    p.fop(0, 0, "MAX", 12)
    p.fconst(12, T_MAX)
    p.fop(0, 0, "MIN", 12)
    p.ld(1, C["rate"])
    p.fop(0, 0, "-", 1)
    p.fconst(12, float(GRAIN))
    p.fop(0, 0, "*", 12)
    p.ld(9, C["dir"])
    p.ifz(9, "LT", lambda: (p.fconst(12, 0.0), p.fop(0, 12, "-", 0)))
    vs(p, "jj", 0)
    v(p, 0, "on")

    def grain():
        v(p, 4, "ph0")                          # the grain counter
        p.iconst(12, GRAIN)

        def jump():
            p.iconst(12, -GRAIN)
            p.iop(4, 12, "+", 4)
            vs(p, "ph0", 4)
            v(p, 2, "jj")                       # pos + frac += jj, then into [low, hi)
            v(p, 1, "frac")
            p.fop(2, 2, "+", 1)
            p.fpass(3, 2)
            PM.frac(p, 2)                       # F2: the new fraction (R0, R1, R12)
            vs(p, "frac", 2)
            p.fop(2, 3, "-", 2)                 # whole frames moved
            p.fconst(12, 0.5)
            p.ifz(2, "LT", lambda: p.fconst(12, -0.5), kind="f")
            p.fop(2, 2, "+", 12)
            p.trunc(2, 2)
            v(p, 9, "pos")
            p.iop(9, 9, "+", 2)
            v(p, 10, "hi")
            v(p, 11, "low")
            p.ipass(12, 10)
            p.iop(12, 12, "-", 11)              # the span
            v(p, 7, "mode")                     # PLAY 1, 2 are the loops: (mode + 1) & 2
            p.iconst(13, 1)
            p.iop(13, 13, "+", 7)
            p.iconst(14, 2)
            p.iop(13, 13, "AND", 14)
            p.st(C["a"], 13)

            def over():
                p.iop(9, 9, "-", 12)
                p.ld(13, C["a"])
                p.ifz(13, "EQ", lambda: (p.iconst(0, 0), vs(p, "on", 0)))

            def under():
                p.iop(9, 9, "+", 12)
                p.ld(13, C["a"])
                p.ifz(13, "EQ", lambda: (p.iconst(0, 0), vs(p, "on", 0)))
            p.if_(9, "GE", 10, over, kind="i")
            p.if_(9, "LT", 11, under, kind="i")
            p.iop(9, 9, "MAX", 11)
            p.iconst(12, -1)
            p.iop(12, 12, "+", 10)
            p.iop(9, 9, "MIN", 12)
            vs(p, "pos", 9)
            p.fconst(0, 0.0)
            vs(p, "gp0", 0)                     # the new head's gain
            p.fconst(0, 1.0)
            vs(p, "gp1", 0)                     # the old head's
        p.if_(4, "GE", 12, jump, kind="i")
        v(p, 4, "ph0")
        p.iconst(12, GRAIN_XF)

        def ramping():
            p.fconst(0, 1.0 / (GRAIN_XF - 1))
            vs(p, "dg", 0)

        def steady():
            p.fconst(0, 0.0)
            vs(p, "dg", 0)
            vs(p, "gp1", 0)
            p.fconst(0, 1.0)
            vs(p, "gp0", 0)
        p.if_(4, "LT", 12, ramping, steady, kind="i")
        v(p, 4, "ph0")
        p.iconst(12, 32)
        p.iop(4, 12, "+", 4)
        vs(p, "ph0", 4)
        end_fade(p, L)
    p.ifz(0, "NE", grain)

    def sample():
        v(p, 0, "on")

        def play():
            v(p, 9, "pos")
            v(p, 3, "frac")
            read2(p, L, 4, 9, 3)                # the head
            v(p, 0, "gp0")
            p.fop(4, 4, "*", 0)
            p.st(C["acc"], 4)
            # the old head: floor(pos + frac - jj), the head's fraction; into 0 .. frames - 1
            v(p, 0, "frac")
            v(p, 1, "jj")
            p.fop(0, 0, "-", 1)
            p.fpass(2, 0)
            PM.frac(p, 2)                       # F2 = x - floor(x) (R0, R1, R12)
            v(p, 0, "frac")
            v(p, 1, "jj")
            p.fop(0, 0, "-", 1)
            p.fop(0, 0, "-", 2)                 # floor(x), whole
            p.fconst(12, 0.5)
            p.ifz(0, "LT", lambda: p.fconst(12, -0.5), kind="f")
            p.fop(0, 0, "+", 12)
            p.trunc(0, 0)
            v(p, 9, "pos")
            p.iop(9, 9, "+", 0)
            v(p, 6, "frames")
            p.iconst(12, 0)
            p.if_(9, "LT", 12, lambda: p.iop(9, 9, "+", 6), kind="i")
            p.if_(9, "GE", 6, lambda: p.iop(9, 9, "-", 6), kind="i")
            p.iconst(12, 0)
            p.iop(9, 9, "MAX", 12)
            p.iconst(12, -1)
            p.iop(12, 12, "+", 6)
            p.iop(9, 9, "MIN", 12)
            v(p, 3, "frac")
            read2(p, L, 4, 9, 3)
            v(p, 0, "gp1")
            p.fop(4, 4, "*", 0)
            p.ld(5, C["acc"])
            p.fop(4, 4, "+", 5)
            # the gains move on every sample (held inside 0 .. 1)
            v(p, 0, "gp0")
            v(p, 1, "dg")
            p.fop(0, 0, "+", 1)
            p.fconst(12, 1.0)
            p.fop(0, 0, "MIN", 12)
            vs(p, "gp0", 0)
            v(p, 0, "gp1")
            p.fop(0, 0, "-", 1)
            p.fconst(12, 0.0)
            p.fop(0, 0, "MAX", 12)
            vs(p, "gp1", 0)
            p.ld(3, C["tmp"])                 # v0.66: LEV with a take's make-up
            p.fop(4, 4, "*", 3)
            faded(p, L, 4)
            out(p, L, 4)
            advance(p, L)

        def rest():
            p.iconst(6, 0)
            out(p, L, 6)
        p.ifz(0, "NE", play, rest)
    p.loop(C["count"], 32, sample)
    v(p, 0, "fade")
    p.ifz(0, "NE", lambda: (p.iconst(0, 0), vs(p, "on", 0)))


def werp_clock(p: Prog, L: Layout) -> None:
    """WERP's segment clock (v0.18, the DT2's ColdFire, a block at a time): while its run of
    segments goes on, add the block's step; when the sum reaches a segment's length, take it
    off and start the next segment this block (C['segnext']), the one sounding fading out
    under it (C['kill']), as the DT2's retrigger does. Clobbers R0-R15, I1, I12."""
    C = L.C
    v(p, 0, "mach")
    p.iconst(12, SM.TYPE_OF["WERP"])

    def werp():
        v(p, 0, "walive")

        def run():
            tempo(p, L)
            v(p, 4, "wacc")
            p.ld(5, C["nin"])
            p.ipass(12, 4)
            p.iop(4, 12, "+", 5)
            p.ld(6, C["nout"])

            def boundary():
                p.iop(4, 4, "-", 6)
                p.iconst(0, 1)
                p.st(C["segnext"], 0)
                v(p, 0, "on")
                p.st(C["kill"], 0)
            p.if_(4, "GE", 6, boundary, kind="i")
            vs(p, "wacc", 4)
        p.ifz(0, "NE", run)
    p.if_(0, "EQ", 12, werp, kind="i")


def werp_next(p: Prog, L: Layout) -> None:
    """WERP's next segment, as the DT2 plays one (dt2-coldfire-werp.md): in PLAY's
    direction (REV, REV LOOP from the last); past the end the loop modes start again and
    the others end the run. The segment k of n is the region [k/n, (k+1)/n) of the sample,
    played as a note in MODE from its start (FWD, FWD LOOP) or its end, through a fresh
    decimator. Clobbers R0-R15, I1, I5, I12."""
    C = L.C
    p.iconst(0, 0)
    p.st(C["segnext"], 0)
    tempo(p, L)
    p.ld(9, C["dir"])
    v(p, 7, "seg")
    p.ld(6, C["nseg"])

    def first():                               # -1: the first segment of the direction
        p.iconst(7, 0)
        p.ifz(9, "LT", lambda: (p.iconst(12, -1), p.iop(7, 12, "+", 6)))

    def step():
        p.ipass(12, 7)
        p.iop(7, 12, "+", 9)
    p.ifz(7, "LT", first, step)
    p.iconst(8, 0)
    p.if_(7, "GE", 6, lambda: p.iconst(8, 1), kind="i")
    p.ifz(7, "LT", lambda: p.iconst(8, 1))
    p.iconst(0, 1)
    p.st(C["a"], 0)                            # the run goes on

    def wrap():
        p.ld(0, C["play"])
        p.iconst(12, 1)

        def again():
            p.iconst(7, 0)
            p.ifz(9, "LT", lambda: (p.iconst(12, -1), p.iop(7, 12, "+", 6)))

        def end():                             # FWD, REV: the run is over
            p.iconst(0, 0)
            p.st(C["a"], 0)
            vs(p, "walive", 0)
            p.iconst(7, 0)
        p.if_(0, "EQ", 12, again,
              lambda: (p.iconst(12, 2), p.if_(0, "EQ", 12, again, end, kind="i")), kind="i")
    p.ifz(8, "NE", wrap)

    def segment():
        vs(p, "seg", 7)
        p.ld(6, C["nseg"])
        tofloat(p, 3, 6)
        PM._recip_inline(p, 2, 3, 13)          # 1 / n (exact: n is a power of two)
        v(p, 6, "frames")
        tofloat(p, 4, 6)
        p.fop(4, 4, "*", 2)                    # frames / n
        tofloat(p, 3, 7)
        p.fop(3, 3, "*", 4)                    # k frames / n
        p.fop(5, 3, "+", 4)                    # (k + 1) frames / n
        p.trunc(4, 3)                          # lo
        p.trunc(5, 5)                          # hi
        v(p, 6, "frames")
        p.iop(5, 5, "MIN", 6)
        p.iconst(12, 1)
        p.iop(12, 12, "+", 4)
        p.iop(5, 5, "MAX", 12)                 # at least a frame
        p.iop(5, 5, "MIN", 6)
        vs(p, "lo", 4)
        vs(p, "loop", 4)
        vs(p, "low", 4)
        vs(p, "hi", 5)
        p.ld(0, C["smode"])
        vs(p, "mode", 0)
        p.iconst(12, 2)
        p.if_(0, "LT", 12, lambda: (p.iconst(12, -1), p.iop(4, 12, "+", 5)), kind="i")
        vs(p, "pos", 4)
        p.fconst(0, 0.0)
        vs(p, "frac", 0)
        p.iconst(0, 1)
        vs(p, "on", 0)
        vs(p, "fin", 0)                        # a segment's first block fades in (+0x73c is 1)
        p.fconst(0, 0.0)
        vs(p, "fig", 0)
        dec_reset(p, L)
    p.ld(0, C["a"])
    p.ifz(0, "NE", segment)


# v0.38, THRES 0 (blskk on v0.37: "it registers 0 threshold as an actual threshold, so
# whenever you arm the sampler it automatically catches everything"; v0.30's fixed -60 dB
# floor was not enough on his unit). The DT2 starts "when the incoming audio exceeds the
# threshold" and asks for THR "just above the background noise" (its manual, Sampling);
# at 0 it would start on any noise. Ours at 0 waits for sound above the source's own noise
# instead (docs/sampler.md, "THRES 0"):
REC_AUTO_BELOW = 64                       # a threshold word under this is THRES 0 (the ColdFire's floor, 33)
REC_AUTO_FLOOR = 33.0 / 32767.0           # never under -60 dB (v0.30's floor)
REC_AUTO_MARGIN = 4.0                     # 12 dB over the quietest recent block's peak
REC_AUTO_RISE = 1.0005                    # how fast the floor creeps up: +6.5 dB a second at 1500 blocks
REC_AUTO_EPS = 1e-6                       # ... and from nothing
# v0.39 (the owner on v0.38: "THRES 0 still triggers"): a 32-frame block is 0.7 ms, a 50 Hz
# hum's or a reverb tail's cycle 20 ms and more. Its quietest blocks are its zero crossings,
# a tenth of its crest, so v0.38's floor (dropping AT ONCE to the quietest block) sat at its
# crossings and the next crest started the take. Now the floor is learnt over the first
# REC_AUTO_LEARN blocks after ARM (their loudest block: a whole cycle down to 31 Hz; nothing
# starts while it learns), and then falls by REC_AUTO_FALL a block at most (-26 dB a second:
# a quieter source is followed within a second or so, a hum's crossing moves it a few
# hundredths of a dB). rmode counts the blocks learnt: 2 .. 2 + REC_AUTO_LEARN.
REC_AUTO_LEARN = 48                       # 32 ms
REC_AUTO_FALL = 0.998
# v0.39: the commands whose words 2..4 are the recorder's source, channel and threshold
# (ARM, NOW, STOP, MONITOR, ARM_PLAY: consecutive); every other command's are the link's
REC_SETTING_CMDS = (SM.CMD_ARM, SM.CMD_NOW, SM.CMD_STOP, SM.CMD_MONITOR, SM.CMD_ARM_PLAY)
assert REC_SETTING_CMDS == tuple(range(REC_SETTING_CMDS[0], REC_SETTING_CMDS[-1] + 1))


def recorder(p: Prog, L: Layout) -> None:
    """The recorder (docs/sampler.md, v0.15). The ColdFire drives it with commands it writes,
    through the sample link, into the pool's command block (SM.CMD_OFFSET): sequence,
    command, source, channel, threshold, and dest << 24 | frames. A new sequence acts:
    ARM empties the slot and waits for the block's peak to exceed the threshold (v0.38: THRES 0,
    for one above the source's noise: REC_AUTO_*); NOW
    empties it and records at once; STOP ends a recording (or cancels an arm); every
    command sets the source and channel the peak is measured on (MONITOR only that).
    Sources: IN (the codec's input as the engine converts it, 0x268538), MAIN (v0.37: the
    previous block's whole mix, as pvmix copies it to SM.MAIN_TAP at the master mix call;
    MIX_BUF itself is empty while this runs), TRK1..16 (track t's audio, panned, the last block's: the
    buffer Overbridge sends, SM.TRK_BUF + 0x100 t); channels MONO L+R, L, R. Recording
    appends 32 frames a block as int16 to the slot (SAMP 124..127, 2 MB each) and keeps
    its directory entry current, so it plays at once; it stops at the frame count. Each
    block the state, the command echoed, the frames so far and the peak go to the
    ColdFire in the SPI reply's unused tail (SM.REPLY_TAIL), in both reply pages."""
    C = L.C
    cmd = L.pool + SM.CMD_OFFSET
    p.ld(0, cmd)                              # the command's sequence
    p.ld(1, C["rseq"])

    def settings():
        p.ld(4, cmd + 8)                      # source: 0 IN, 1 MAIN, 2 + t a track
        p.iconst(12, 0xFF)                    # (v0.75: bits 8..15 the source track's LEVEL)
        p.iop(4, 4, "AND", 12)
        p.iconst(12, 0)
        p.iop(4, 4, "MAX", 12)
        p.iconst(12, 17)
        p.iop(4, 4, "MIN", 12)
        p.st(C["rsrc"], 4)
        p.ld(4, cmd + 12)                     # channel: 0 L+R, 1 L, 2 R (bits 0..1; v0.22: the
        p.iconst(12, 3)                       # recording's place in bits 8..23)
        p.iop(4, 4, "AND", 12)
        p.iconst(12, SM.CHAN_MAX)
        p.iop(4, 4, "MIN", 12)
        if SM.STEREO:
            # a take (armed or running) keeps the kind it began as: its entry's format and its room were made for it, and
            # a CHAN turned to or from STEREO under it (MONITOR) would write 4 bytes a frame into room for 2
            p.ld(6, C["rst"])
            p.ld(7, cmd + 4)

            def under_way():
                p.ld(8, C["rchan"])
                p.iconst(12, SM.CHAN_STEREO)
                p.iconst(9, 0)
                p.if_(8, "EQ", 12, lambda: p.iconst(9, 1), kind="i")
                p.if_(4, "EQ", 12, lambda: (p.iconst(13, 1), p.iop(9, 9, "+", 13)), kind="i")
                p.iconst(12, 1)
                p.if_(9, "EQ", 12, lambda: p.ipass(4, 8), kind="i")      # one of the two is stereo, not both: as it was
            p.iconst(12, 0)
            p.iconst(13, 3)
            p.if_(6, "GT", 12, lambda: p.if_(6, "LT", 13, lambda: (
                p.iconst(12, SM.CMD_MONITOR), p.if_(7, "EQ", 12, under_way, kind="i")), kind="i"), kind="i")
        p.st(C["rchan"], 4)
        p.ld(4, cmd + 16)                     # the threshold, 0..32767 for a peak 0..1
        tofloat(p, 5, 4, 1.0 / 32767.0)
        p.st(C["rthr"], 5)
        # v0.50: a FLEX take's GAIN, the channel word's bits 24..29: 0 none (the RECORDER: v0.49's
        # scaling, exactly), 1..63 GAIN_ZERO - 24 .. + 38 dB, its factor made here once:
        # 10^((g - GAIN_ZERO) / 20) as a product over g's bits
        p.ld(4, cmd + 12)
        p.lsh(4, 4, -24)
        p.iconst(12, 0x3F)
        p.iop(4, 4, "AND", 12)
        p.st(SM.REC_GAIN, 4)
        p.fconst(5, 10.0 ** (-SM.GAIN_ZERO / 20.0))
        for bit in range(6):
            p.iconst(12, 1 << bit)
            p.iop(6, 4, "AND", 12)
            p.ifz(6, "NE", lambda bit=bit: (p.fconst(12, 10.0 ** ((1 << bit) / 20.0)), p.fop(5, 5, "*", 12)))
        p.st(SM.REC_GAIN + 4, 5)
        # v0.75 (NiKo, 2026-11-25: "FLEX is recording pre-level of the track"): a track's
        # buffer (TRK_BUF) is the track before its LEVEL, which stock applies after it as
        # (LEVEL / 127)^2 (measured on the SHARC runner, 2026-11-25: LEVEL 127, 100, 64, 20
        # leave TRK_BUF the same and scale the track's stereo buffer by the square). A FLEX
        # take of a track is scaled by (LEVEL / 100)^2, LEVEL the source track's as the
        # ColdFire's frame had it before MUTE SRC (src word bits 8..14, bit 15 set): at 100,
        # GAIN 0 is as before (the unity NiKo set TRK_HW_DB by); a quieter track's take is
        # as much quieter as the track sounds. Without bit 15 (the RECORDER, IN, MAIN) x 1.
        p.ld(4, cmd + 8)
        p.lsh(6, 4, -8)
        p.iconst(12, 0x80)
        p.iop(7, 6, "AND", 12)
        p.iconst(12, 0x7F)
        p.iop(6, 6, "AND", 12)

        def level():
            tofloat(p, 9, 6, 1.0 / SM.TRK_LEVEL_UNITY)
            p.fop(9, 9, "*", 9)
            p.ld(5, SM.REC_GAIN + 4)
            p.fop(5, 5, "*", 9)
            p.st(SM.REC_GAIN + 4, 5)
        p.ifz(7, "NE", level)
        # v0.59 MON: bit MON_BIT of the channel word (the RECORDER's C; FLEX REC sends 0)
        p.ld(4, cmd + 12)
        p.lsh(4, 4, -SM.MON_BIT)
        p.iconst(12, 1)
        p.iop(4, 4, "AND", 12)
        p.st(SM.REC_MON, 4)

    def new_command():
        p.ld(0, cmd)
        p.st(C["rseq"], 0)
        # v0.39: only the recorder's own commands (ARM .. ARM_PLAY: REC_SETTING_CMDS) carry
        # its source, channel and threshold. Words 2..4 of the link's (SEND, VERIFY, PROBE,
        # PREVIEW, SCAN) are offsets and counts: taken as settings (v0.15..v0.38) they moved
        # a running take to IN, R, threshold 0 -- since v0.38's count fix at every take's
        # start (K_HEAD's VERIFY), so a take kept its first blocks and then IN's silence,
        # and an armed one started on the input's hiss (paQ, the owner on v0.38)
        p.ld(2, cmd + 4)
        p.iconst(12, REC_SETTING_CMDS[0])
        p.if_(2, "GE", 12, lambda: (p.iconst(12, REC_SETTING_CMDS[-1]),
                                    p.if_(2, "LE", 12, settings, kind="i")), kind="i")
        p.ld(2, cmd + 4)                      # the command

        def start(state):
            def body():                       # the slot, emptied
                # v0.22: where the frames go, in the recordings' area: REC_OFFSET + 512 u,
                # u = bits 8..23 of the channel word (the ColdFire's allocation); and
                # never past the pool's end
                p.ld(6, cmd + 12)
                p.lsh(6, 6, -8)
                p.iconst(12, 0xFFFF)
                p.iop(6, 6, "AND", 12)
                p.iconst(12, (SM.REC_BYTES - SM.REC_MIN_BYTES) // SM.REC_UNIT)
                p.iop(6, 6, "MIN", 12)
                p.lsh(6, 6, 9)                # x 512 bytes
                p.st(C["tmp"], 6)             # the offset into the area
                p.iconst(12, SM.REC_BYTES)
                p.ipass(13, 6)
                p.iop(7, 12, "-", 13)         # the room left, bytes
                p.lsh(7, 7, -1)               # .. as int16 frames
                if SM.STEREO:                 # a stereo take: 4 bytes a frame
                    p.ld(8, C["rchan"])
                    p.iconst(12, SM.CHAN_STEREO)
                    p.if_(8, "EQ", 12, lambda: p.lsh(7, 7, -1), kind="i")
                p.ld(4, cmd + 20)
                p.iconst(12, 0x00FFFFFF)
                p.iop(8, 4, "AND", 12)        # frames: 32 .. the room, the DT2's 66 s at most
                p.iconst(12, 32)
                p.iop(8, 8, "MAX", 12)
                p.iconst(12, SM.REC_FRAMES)
                p.iop(8, 8, "MIN", 12)
                p.iop(8, 8, "MIN", 7)
                p.st(C["rmax"], 8)
                p.ld(6, C["tmp"])
                p.iconst(13, L.pool + SM.REC_OFFSET)
                p.iop(6, 13, "+", 6)
                p.st(C["rbase"], 6)
                p.lsh(5, 4, -24)              # dest: the slot, 0 .. POOL_SLOTS - 2 (SAMP 1..),
                p.iconst(12, SM.BUF_SLOT0)    # or v0.44 a buffer half BUF_SLOT0.. (its entry in
                                              # the buffer directory: address, frames, steps)

                def pool_dest():
                    p.iconst(12, SM.POOL_SLOTS - 2)
                    p.iop(5, 5, "MIN", 12)
                    p.lsh(5, 5, 4)
                    p.iconst(13, L.pool + 8)
                    p.iop(5, 13, "+", 5)
                    p.st(C["rent"], 5)
                    p.seti(1, 5)
                    p.sti(0, 1, 6)            # address
                    p.iconst(7, 0)
                    p.sti(1, 1, 7)            # frames: none yet
                    p.fconst(7, 1.0)
                    p.sti(2, 1, 7)            # rate 1
                    p.iconst(7, SM.FMT_I16)
                    if SM.STEREO:
                        p.ld(8, C["rchan"])
                        p.iconst(12, SM.CHAN_STEREO)
                        p.if_(8, "EQ", 12, lambda: p.iconst(7, SM.FMT_I16S), kind="i")
                    p.sti(3, 1, 7)

                def buf_dest():
                    p.iconst(12, SM.BUF_SLOT0 + SM.BUF_HALVES - 1)
                    p.iop(5, 5, "MIN", 12)
                    p.iconst(12, -SM.BUF_SLOT0)
                    p.iop(5, 12, "+", 5)
                    p.lsh(7, 5, 3)
                    p.lsh(5, 5, 2)
                    p.ipass(12, 7)
                    p.iop(5, 12, "+", 5)      # x 12
                    p.iconst(13, L.pool + SM.BUF_DIR)
                    p.iop(5, 13, "+", 5)
                    p.st(C["rent"], 5)
                    p.seti(1, 5)
                    p.sti(0, 1, 6)            # address
                    p.iconst(7, 0)
                    p.sti(1, 1, 7)            # frames: none yet
                    p.ld(7, cmd + 16)         # the take's steps: the threshold word's bits 16..30
                    p.lsh(7, 7, -16)
                    p.iconst(12, 0x7FFF)
                    p.iop(7, 7, "AND", 12)

                    def main_take():          # v0.66: a FLEX take (GAIN set) of IN or MAIN: marked,
                        p.ld(8, SM.REC_GAIN)  # made up on playback (main_makeup), never before the clamp
                        p.ifz(8, "NE", lambda: (p.iconst(12, SM.MAIN_MARK), p.iop(7, 7, "OR", 12)))
                    p.ld(8, C["rsrc"])        # 0 IN, 1 MAIN, 2 + t a track
                    p.iconst(12, 2)
                    p.if_(8, "LT", 12, main_take, kind="i")
                    if SM.STEREO:
                        p.ld(8, C["rchan"])
                        p.iconst(12, SM.CHAN_STEREO)
                        p.if_(8, "EQ", 12, lambda: (p.iconst(12, SM.BUF_STEREO), p.iop(7, 7, "OR", 12)), kind="i")
                    p.sti(2, 1, 7)
                p.if_(5, "GE", 12, buf_dest, pool_dest, kind="i")
                p.iconst(7, 0)
                p.st(C["rpos"], 7)
                p.iconst(7, state)
                p.st(C["rst"], 7)
            return body
        p.iconst(12, SM.CMD_ARM)

        def arm():
            start(1)()
            p.iconst(7, 0)
            p.st(C["rmode"], 7)
            # v0.38: THRES 0 (the ColdFire sends its floor, 33, under REC_AUTO_BELOW) arms on
            # the first sound above the source's own noise (rmode 2, armed() below): rthr
            # becomes that noise's level x REC_AUTO_MARGIN, learnt from the blocks after ARM;
            # 1.0 for the first block, so it never starts on the block it learns from
            p.ld(4, cmd + 16)
            p.iconst(12, REC_AUTO_BELOW)
            # (v0.39: 0.0, the loudest block's level gathered over REC_AUTO_LEARN blocks)
            p.if_(4, "LT", 12, lambda: (p.iconst(7, 2), p.st(C["rmode"], 7),
                                        p.fconst(5, 0.0), p.st(C["rthr"], 5)), kind="i")
        p.if_(2, "EQ", 12, arm, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_ARM_PLAY)
        p.if_(2, "EQ", 12, lambda: (start(1)(), p.iconst(7, 1), p.st(C["rmode"], 7)), kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_NOW)
        p.if_(2, "EQ", 12, start(2), kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_STOP)

        def stop():
            p.ld(3, C["rst"])
            p.iconst(12, 1)
            p.if_(3, "EQ", 12, lambda: (p.iconst(7, 0), p.st(C["rst"], 7)), kind="i")
            p.ld(3, C["rst"])
            p.iconst(12, 2)
            p.if_(3, "EQ", 12, lambda: (p.iconst(7, 3), p.st(C["rst"], 7)), kind="i")
        p.if_(2, "EQ", 12, stop, kind="i")

        # v0.48 (Error Kit: THRES changed while armed did nothing until re-armed): MONITOR,
        # which the ColdFire now sends when THRES moves while armed, has set rthr from its
        # threshold word (settings(), above); an armed take on a threshold (rmode 0, or 2..:
        # THRES 0's learning) takes the new one's rule as ARM sets it: under REC_AUTO_BELOW,
        # THRES 0 (learn the noise again from 0.0), else that level. R.STRT PLAY (rmode 1)
        # is left as it is
        def retune():
            p.ld(3, C["rst"])
            p.iconst(12, 1)

            def armed_now():
                p.ld(7, C["rmode"])
                p.iconst(12, 1)

                def rule():
                    p.ld(4, cmd + 16)
                    p.iconst(12, REC_AUTO_BELOW)
                    p.if_(4, "LT", 12, lambda: (p.iconst(7, 2), p.st(C["rmode"], 7),
                                                p.fconst(5, 0.0), p.st(C["rthr"], 5)),
                          lambda: (p.iconst(7, 0), p.st(C["rmode"], 7)), kind="i")
                p.if_(7, "NE", 12, rule, kind="i")
            p.if_(3, "EQ", 12, armed_now, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_MONITOR)
        p.if_(2, "EQ", 12, retune, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_SEND)

        def send():                           # v0.16: pool words back over the TDM link
            K = LK
            p.ld(4, cmd + 8)
            p.st(K["spos"], 4)
            p.ld(5, cmd + 12)
            p.ipass(12, 4)
            p.iop(5, 12, "+", 5)
            p.iconst(12, SM.POOL_WORDS)
            p.iop(5, 5, "MIN", 12)
            p.st(K["send"], 5)
            p.iconst(6, 1)
            p.st(K["sbusy"], 6)
        p.if_(2, "EQ", 12, send, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_VERIFY)

        def verify():                         # v0.16: a word range's sums, a chunk a block
            K = LK
            p.ld(4, cmd + 8)
            p.st(K["vpos"], 4)
            p.ld(5, cmd + 12)
            p.ipass(12, 4)
            p.iop(5, 12, "+", 5)
            p.iconst(12, SM.POOL_WORDS)
            p.iop(5, 5, "MIN", 12)
            p.st(K["vend"], 5)
            p.iconst(6, 0)
            p.st(K["vsum"], 6)
            p.st(K["vsum2"], 6)
            p.st(K["vdone"], 6)
            p.st(K["vmode"], 6)
            p.ld(6, cmd)                      # its own sequence, for vdone
            p.st(K["vseq"], 6)
        p.if_(2, "EQ", 12, verify, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_SCAN)

        def scan():                           # v0.34: non-finite words in [src, src + 4 chan)
            K = LK
            p.ld(4, cmd + 8)                  # the address itself (any memory), 4-aligned
            p.iconst(12, -4)
            p.iop(4, 4, "AND", 12)
            p.st(K["vpos"], 4)
            p.st(K["vstart"], 4)
            p.ld(5, cmd + 12)
            p.iconst(12, 0)
            p.iop(5, 5, "MAX", 12)
            p.iconst(12, 1 << 20)             # at most 4 MB a scan
            p.iop(5, 5, "MIN", 12)
            p.lsh(5, 5, 2)
            p.ipass(12, 4)
            p.iop(5, 12, "+", 5)
            p.st(K["vend"], 5)
            p.iconst(6, 0)
            p.st(K["vsum"], 6)
            p.st(K["vdone"], 6)
            p.iconst(6, SM.SCAN_NONE)
            p.st(K["vsum2"], 6)
            p.iconst(6, 1)
            p.st(K["vmode"], 6)
            p.ld(6, cmd)
            p.st(K["vseq"], 6)
        p.if_(2, "EQ", 12, scan, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_BANKS)
        p.if_(2, "EQ", 12, lambda: (p.ld(4, cmd + 8), p.st(ST.BKOFF, 4)), kind="i")     # v1.23 (audit F99)
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_PROBE)

        def probe_start():                    # v0.22: the RAM check, from its first word
            p.iconst(6, 1)
            p.st(C["pph"], 6)
            p.iconst(6, 0)
            p.st(C["pix"], 6)
            p.st(C["pbad"], 6)
            p.iconst(6, 3)
            p.st(C["pres"], 6)
        p.if_(2, "EQ", 12, probe_start, kind="i")
        p.ld(2, cmd + 4)
        p.iconst(12, SM.CMD_PREVIEW)

        def preview():                        # v0.25: frames [first, end) of the slot, to pvmix
            p.ld(5, cmd + 8)

            def of_slot():
                # v1.04 (Q-D-28, audit F26): the ColdFire sends a slot of any bank (bank x 128 + slot:
                # fb_preview, the slice editor). v0.65..v1.03 clamped it to 127 and read bank A's
                # page, so banks B..D previewed bank A's slot 127, and the entry went to the mixer
                # unchecked. Now the slot's own bank page (its magic checked, as bank_count does)
                # and entry_check: a stale, half-written or garbage entry previews nothing instead
                # of reading DDR at an arbitrary address
                p.iconst(12, 0)
                p.iop(5, 5, "MAX", 12)
                p.iconst(12, 4 * SM.POOL_SLOTS - 1)
                p.iop(5, 5, "MIN", 12)
                p.lsh(4, 5, -7)               # the bank, 0..3
                p.iconst(12, SM.POOL_SLOTS - 1)
                p.iop(5, 5, "AND", 12)        # the slot in it
                p.lsh(5, 5, 4)
                p.iconst(12, 0)
                p.st(C["tmp"], 12)            # the page's offset into the pool: 0, bank A's

                def other_bank():
                    p.iconst(12, -1)
                    p.iop(4, 12, "+", 4)
                    p.lsh(4, 4, 17)           # x 128 KB (SM.BANK_PAGE)
                    p.iconst(12, SM.BANK_AREA)
                    p.iop(4, 12, "+", 4)
                    p.st(C["tmp"], 4)
                p.ifz(4, "NE", other_bank)
                p.ld(4, C["tmp"])
                p.iconst(13, L.pool)
                p.iop(13, 13, "+", 4)
                p.seti(1, 13)
                p.ldi(12, 0, 1)               # the page's first word: banks B..D, their magic
                p.iconst(4, SM.BANK_MAGIC)
                p.iop(12, 12, "-", 4)
                p.st(C["pvpos"], 12)          # (pvpos as scratch: it is set to 0 below)
                p.iop(5, 13, "+", 5)
                p.iconst(12, 8)
                p.iop(5, 12, "+", 5)          # the entry: pool + page + 8 + 16 x slot
                p.seti(1, 5)
                p.ldi(12, 2, 1)               # v0.85: its rate (rate / 48000, a float, as ONESHOT reads it)
                p.st(C["pvstep"], 12)
                p.ldi(8, 3, 1)                # its format word
                p.ldi(6, 1, 1)                # its frames
                p.ldi(5, 0, 1)                # their address
                p.ld(4, C["tmp"])

                def other_magic():
                    p.ld(12, C["pvpos"])
                    p.ifz(12, "NE", lambda: p.iconst(6, 0))   # no page: no frames (entry_check: bad)
                p.ifz(4, "NE", other_magic)
                entry_check(p, L)             # bad: base, frames and format all 0
                p.ipass(7, 6)                 # their count (0 when the entry is not trusted)
                p.ipass(6, 5)                 # their address
                p.ld(12, C["pvstep"])
                p.iconst(13, 16)
                p.fix_by(12, 12, 13)          # 16.16
                p.st(C["pvstep"], 12)
                p.ld(8, cmd + 12)             # first
                p.ld(9, cmd + 16)             # end
                if SM.STEREO:
                    p.ldi(5, 3, 1)            # stereo: the slot's format (its word's low byte)
                    p.iconst(12, 0xFF)
                    p.iop(5, 5, "AND", 12)

            def at_offset():                  # v0.33: +DRIVE's preview, sent to a free stretch
                p.ld(6, cmd + 12)             # of the pool: its offset, its frames; from 0
                p.iconst(12, SM.DATA_OFFSET)
                p.iop(6, 6, "MAX", 12)
                p.iconst(12, SM.POOL_BYTES - PREVIEW_BYTES)
                p.iop(6, 6, "MIN", 12)
                p.iconst(12, -2)
                p.iop(6, 6, "AND", 12)
                p.iconst(13, L.pool)
                p.iop(6, 13, "+", 6)
                p.ld(7, cmd + 16)
                p.iconst(12, PREVIEW_BYTES // 2)
                p.iop(7, 7, "MIN", 12)
                p.iconst(12, 0)
                p.iop(7, 7, "MAX", 12)
                p.iconst(8, 0)                # the window: [0, count)
                p.ipass(9, 7)
                p.ld(12, cmd + 20)            # v0.85: its rate in the last word's bits 8..31 (8.16)
                p.lsh(12, 12, -8)             # (0: an older ColdFire, the rate as before)
                p.st(C["pvstep"], 12)
                if SM.STEREO:
                    p.iconst(5, SM.FMT_I16)   # (the ColdFire sends a stereo sample's preview mixed down)
            p.iconst(12, PREVIEW_AT)
            p.if_(5, "EQ", 12, at_offset, of_slot, kind="i")
            p.iconst(12, -2)                  # first, on a word
            p.iop(8, 8, "AND", 12)
            p.iop(9, 9, "MIN", 7)             # end, at most the count
            p.iop(9, 9, "-", 8)
            p.iconst(12, 0)
            p.iop(9, 9, "MAX", 12)            # none if end <= first
            if SM.STEREO:
                def mono_words():
                    p.lsh(9, 9, -1)           # words, two frames each
                    p.lsh(8, 8, 1)
                    p.iconst(5, 16)

                def stereo_words():           # a stereo slot: a frame a word (L low, R high)
                    p.lsh(8, 8, 2)
                    p.iconst(5, 32)
                p.iconst(12, SM.FMT_I16S)
                p.if_(5, "EQ", 12, stereo_words, mono_words, kind="i")
                p.st(C["pvw"], 5)
            else:
                p.lsh(9, 9, -1)               # words, two frames each
                p.lsh(8, 8, 1)
            p.iop(6, 8, "+", 6)
            p.st(C["pva"], 6)
            p.st(C["pvn"], 9)
            p.st(C["pvl0"], 6)                # v0.30: where it starts again if it loops
            # v0.85: the stepped mixer's window: its first word, its frames, from frame 0. A
            # step of 0 or more than 4 (a rate past 192 kHz, or no rate) is 1.0: word for word
            p.st(C["pvbase"], 6)
            p.lsh(12, 9, 1)
            p.st(C["pvcnt"], 12)
            if SM.STEREO:                     # t9: a stereo slot's frames are its words (a frame a word)
                p.ld(12, C["pvw"])
                p.iconst(13, 32)
                p.if_(12, "EQ", 13, lambda: p.st(C["pvcnt"], 9), kind="i")
            p.iconst(12, 0)
            p.st(C["pvpos"], 12)
            p.st(C["pvfr"], 12)
            p.ld(12, C["pvstep"])
            p.iconst(13, 4 << 16)

            def unit_step():
                p.iconst(12, 1 << 16)
                p.st(C["pvstep"], 12)
            p.if_(12, "GT", 13, unit_step, kind="i")
            p.ld(12, C["pvstep"])
            p.ifz(12, "LE", unit_step)
            p.ld(8, cmd + 20)                 # (the command's last word: bit 0, loop; v0.85: only bit 0)
            p.iconst(12, 1)
            p.iop(8, 8, "AND", 12)
            p.ifz(8, "NE", lambda: (p.iconst(12, PV_LOOP), p.iop(9, 9, "OR", 12)))
            p.st(C["pvln"], 9)
        p.if_(2, "EQ", 12, preview, kind="i")
    p.e("COMP(R0, R1);")
    p._branch(lambda: p.r[0] != p.r[1], "NE", new_command, None)

    # the source's block, mono, staged as floats; and its peak (for the meter)
    p.fconst(0, 0.0)
    p.st(C["rpk"], 0)
    p.ld(8, C["rsrc"])                        # its L (R at + 0x80)
    p.iconst(9, SM.IN_BUF)
    p.iconst(12, 1)
    p.if_(8, "EQ", 12, lambda: p.iconst(9, SM.MAIN_TAP), kind="i")    # v0.37: the tap, not MIX_BUF
    p.iconst(12, 2)

    def track():
        # v0.22: track t's audio is bucket t of the buffer 0x1c244d fills. The routing
        # halves (TRK_ROUTE + 2v) say which TRACK each DSP voice v plays: 0x1c244d sums
        # voice v into bucket route[v]. v0.15..v0.21 read bucket route[t], which is track
        # t's bucket only while voice t belongs to track t (the owner's v0.21 report: a
        # silent track's meter moved, recordings of a track were another's or silence).
        p.ld(8, C["rsrc"])
        p.iconst(12, -2)
        p.iop(8, 12, "+", 8)                  # t
        p.iconst(12, 15)
        p.iop(8, 8, "MIN", 12)
        p.lsh(10, 8, 8)                       # 0x100 a bucket
        p.iconst(12, SM.TRK_BUF)
        p.iop(9, 12, "+", 10)
    p.if_(8, "GE", 12, track, kind="i")
    # v0.87 (the idle overhead, docs/dsp-cost.md): what the frames share is settled once a block,
    # not each frame: the two reads' places (CHAN: L and R, L twice or R twice), and three factors,
    # each the old step's constant or 1.0 where the old step was skipped (x 1.0 is exact): a track's
    # 1/TRK_GAIN, GAIN's word, a track's unity. The same sums and products in the same order.
    p.ld(8, C["rchan"])
    p.ipass(10, 9)                            # the first read: L, or R for CHAN 2
    p.iconst(12, 0x80)
    p.iop(11, 12, "+", 9)                     # the second: R, or L for CHAN 1
    p.iconst(12, 2)
    p.if_(8, "EQ", 12, lambda: p.ipass(10, 11), kind="i")
    p.iconst(12, 1)
    p.if_(8, "EQ", 12, lambda: p.ipass(11, 9), kind="i")
    p.seti(1, 10)
    p.seti(2, 11)
    p.fconst(13, 1.0)
    p.fconst(14, 1.0)
    p.fconst(7, 1.0)
    p.ld(8, C["rsrc"])
    p.iconst(12, 2)
    p.if_(8, "GE", 12, lambda: p.fconst(13, 1.0 / SM.TRK_GAIN), kind="i")   # a track's slot carries it x TRK_GAIN

    def gained():                             # v0.50: a FLEX take's GAIN (settings()), and a track's
        p.ld(14, SM.REC_GAIN + 4)             # unity: x TRK_UNITY, the sample voice's -21.9 dB
        p.ld(8, C["rsrc"])                    # at its defaults made up; v0.63: + TRK_HW_DB (the unit's)
        p.iconst(12, 2)
        p.if_(8, "GE", 12, lambda: p.fconst(7, SM.TRK_UNITY * 10.0 ** (SM.TRK_HW_DB / 20.0)), kind="i")
    p.ld(8, SM.REC_GAIN)
    p.ifz(8, "NE", gained)
    p.iconst(12, SM.REC_STAGE)
    p.seti(4, 12)                             # I4, not I3: I0, I3 and I5 are used pre-modified only (a stock
    p.fconst(5, 0.0)                          # circular buffer may hold L3); the block's peak

    def frame():
        p.ldpost(3, 1)
        p.ldpost(4, 2)
        p.fop(3, 3, "+", 4)
        p.fconst(12, 0.5)
        p.fop(3, 3, "*", 12)                  # mono
        p.fop(3, 3, "*", 13)
        p.fop(3, 3, "*", 14)
        p.fop(3, 3, "*", 7)
        p.fconst(12, 0.999969)
        p.fop(3, 3, "MIN", 12)
        p.fconst(12, -1.0)
        p.fop(3, 3, "MAX", 12)
        p.fconst(12, 0.0)
        p.fop(6, 12, "-", 3)
        p.fop(6, 6, "MAX", 3)
        p.fop(5, 5, "MAX", 6)
        p.stpost(4, 3)                        # staged as floats

    def both():                               # CHAN STEREO: the same factors and limits, each side on its own
        for _ in range(2):
            p.ldpost(3, 1 + _)
            p.fop(3, 3, "*", 13)
            p.fop(3, 3, "*", 14)
            p.fop(3, 3, "*", 7)
            p.fconst(12, 0.999969)
            p.fop(3, 3, "MIN", 12)
            p.fconst(12, -1.0)
            p.fop(3, 3, "MAX", 12)
            p.fconst(12, 0.0)
            p.fop(6, 12, "-", 3)
            p.fop(6, 6, "MAX", 3)
            p.fop(5, 5, "MAX", 6)
            p.stpost(4, 3)
    mono_block = lambda: p.loop_r(2, 32, frame, one=12)   # noqa: E731
    if SM.STEREO:
        p.ld(8, C["rchan"])
        p.iconst(12, SM.CHAN_STEREO)
        p.if_(8, "EQ", 12, lambda: p.loop_r(2, 32, both, one=12), mono_block, kind="i")
    else:
        mono_block()
    p.st(C["rpk"], 5)

    p.ld(1, C["rst"])
    p.iconst(12, 1)

    def armed():
        p.ld(7, C["rmode"])

        def on_thres():                       # the peak exceeds the threshold: record (v0.38:
            p.ld(5, C["rpk"])                 # "exceeds", the DT2 manual's word; was reaches)
            p.ld(6, C["rthr"])
            p.if_(5, "GT", 6, lambda: (p.iconst(0, 2), p.st(C["rst"], 0)))

        def on_auto():                        # v0.38, THRES 0: the first sound above the noise
            # v0.39: learning (rmode 2 .. 2 + REC_AUTO_LEARN - 1): rthr gathers the loudest
            # block x REC_AUTO_MARGIN, and nothing starts
            def learn():
                p.ld(5, C["rpk"])
                p.fconst(12, REC_AUTO_MARGIN)
                p.fop(5, 5, "*", 12)
                p.ld(6, C["rthr"])
                p.fop(6, 6, "MAX", 5)
                p.fconst(12, REC_AUTO_FLOOR)
                p.fop(6, 6, "MAX", 12)        # never under the -60 dB floor (v0.30)
                p.st(C["rthr"], 6)
                p.ld(7, C["rmode"])
                p.iconst(12, 1)
                p.iop(7, 12, "+", 7)
                p.st(C["rmode"], 7)

            # learnt: the peak exceeds it, the take starts; else it follows the noise: up by
            # REC_AUTO_RISE a block at most, down by REC_AUTO_FALL a block at most, toward
            # REC_AUTO_MARGIN x this block's peak; never under the -60 dB floor
            def follow():
                on_thres()
                p.ld(5, C["rpk"])
                p.fconst(12, REC_AUTO_MARGIN)
                p.fop(5, 5, "*", 12)
                p.ld(6, C["rthr"])
                p.fconst(12, REC_AUTO_FALL)
                p.fop(8, 6, "*", 12)
                p.fop(5, 5, "MAX", 8)         # not lower than a block's fall
                p.fconst(12, REC_AUTO_RISE)
                p.fop(6, 6, "*", 12)
                p.fconst(12, REC_AUTO_EPS)
                p.fop(6, 6, "+", 12)
                p.fop(6, 6, "MIN", 5)         # not higher than a block's rise
                p.fconst(12, REC_AUTO_FLOOR)
                p.fop(6, 6, "MAX", 12)
                p.st(C["rthr"], 6)
            p.ld(7, C["rmode"])
            p.iconst(12, 2 + REC_AUTO_LEARN)
            p.if_(7, "LT", 12, learn, follow, kind="i")

        def on_play():                        # R.STRT PLAY: the first note any track plays
            p.ld(5, PP.TRIG_WORD)
            p.lsh(5, 5, -16)
            p.ifz(5, "NE", lambda: (p.iconst(0, 2), p.st(C["rst"], 0)))
        p.iconst(12, 2)
        p.if_(7, "GE", 12, on_auto, lambda: p.ifz(7, "EQ", on_thres, on_play), kind="i")
    p.if_(1, "EQ", 12, armed, kind="i")
    p.ld(1, C["rst"])
    p.iconst(12, 2)

    def record():                             # 32 frames as int16, two a word
        p.ld(5, C["rpos"])
        p.lsh(5, 5, 1)
        if SM.STEREO:                         # stereo: a frame a word (L low, R high), so 32 of the same words
            p.ld(8, C["rchan"])
            p.iconst(12, SM.CHAN_STEREO)
            p.if_(8, "EQ", 12, lambda: p.lsh(5, 5, 1), kind="i")
        p.ld(6, C["rbase"])
        p.ipass(12, 6)
        p.iop(5, 12, "+", 5)
        p.seti(4, 5)
        p.iconst(6, 0)
        p.st(C["x"], 6)

        def pair():
            p.ld(6, C["x"])
            p.lsh(7, 6, 3)
            p.iconst(12, SM.REC_STAGE)
            p.iop(7, 12, "+", 7)
            p.seti(1, 7)
            p.ldi(3, 0, 1)
            p.ldi(4, 1, 1)
            p.fconst(12, 32768.0)
            p.fop(3, 3, "*", 12)
            p.fop(4, 4, "*", 12)
            p.trunc(8, 3)
            p.trunc(9, 4)
            p.iconst(12, 0xFFFF)
            p.iop(8, 8, "AND", 12)
            p.lsh(9, 9, 16)
            p.ipass(12, 9)
            p.iop(8, 12, "+", 8)
            p.stpost(4, 8)
            p.iconst(12, 1)
            p.iop(6, 12, "+", 6)
            p.st(C["x"], 6)
        p.loop(C["n"], 16, pair)
        if SM.STEREO:                         # (one copy of the loop's shape, run again for the other half)
            p.ld(8, C["rchan"])
            p.iconst(12, SM.CHAN_STEREO)
            p.if_(8, "EQ", 12, lambda: p.loop(C["n"], 16, pair), kind="i")
        p.ld(5, C["rpos"])
        p.iconst(12, 32)
        p.iop(5, 12, "+", 5)
        p.st(C["rpos"], 5)
        p.ld(6, C["rent"])
        p.seti(1, 6)
        p.sti(1, 1, 5)                        # the slot plays what is there
        p.ld(6, C["rmax"])
        p.if_(5, "GE", 6, lambda: (p.iconst(0, 3), p.st(C["rst"], 0)), kind="i")
    p.if_(1, "EQ", 12, record, kind="i")
    status(p, L)


LK = {w: SM.LINK_DM + 4 * k for k, w in enumerate(SM.LINK_WORDS)}


def tdm_rx(p: Prog, L: Layout) -> None:
    """The fast link in (v0.16, dnfw.sampler.machines): the ColdFire's packet in slots 8..15
    of the TDM receive page the engine read this block. 256 units of 16 bits, each under
    the tag byte in either justification: MAGIC, sequence, a word offset (low, high), 248
    units of data (124 words, low half first), the count of words, two spare, a check
    (0x1D0F + the 255 before it). A packet that checks out, whose words lie in the pool,
    either clear of the command block or within it from its start (v0.20: the commands
    come this way too; the frame's words are the DSP's routing, never ours), is written;
    anything else -- stock's zeros included -- writes nothing."""
    K = LK
    p.ld(0, SM.TDM_PAGE)
    p.iconst(12, 1)
    p.iop(0, 0, "AND", 12)
    p.lsh(0, 0, 11)
    p.iconst(12, SM.TDM_RX + 32)              # slot 8 of frame 0
    p.iop(0, 12, "+", 0)
    p.st(K["pg"], 0)

    # audit trial T (F36): the packet's 256 units in registers, about 8 instructions each where there were 45. The first
    # unit, our MAGIC under its tag, says which way the 24 bits lie; a packet is read that way whole, as the ColdFire reads ours
    def units(high):
        # every unit into the buffer, and the sum of them all
        p.ld(8, K["pg"])                      # R8: the row (slot 8 of frame r)
        p.iconst(12, SM.LINK_BUF)
        p.seti(2, 12)
        p.iconst(15, 0xFFFF)
        p.iconst(14, SM.TDM_TAG)
        p.iconst(13, 0xFF)
        p.iconst(10, 64)
        p.iconst(11, 0)                       # R11: not 0 when a unit has no tag
        p.iconst(9, SM.LINK_SEED)

        def row():
            p.seti(1, 8)
            for k in range(8):
                p.ldi(1, k, 1)
                if high:
                    p.lsh(2, 1, -24)
                    p.lsh(1, 1, -8)
                else:
                    p.lsh(2, 1, -16)
                    p.iop(2, 2, "AND", 13)
                p.iop(2, 2, "-", 14)
                p.iop(11, 11, "OR", 2)
                p.iop(1, 1, "AND", 15)
                p.iop(9, 9, "+", 1)
                p.stpost(2, 1)
            p.iop(8, 8, "+", 10)
        p.loop_r(7, SM.RX_UNITS // 8, row)
        p.st(K["sum"], 9)
        p.st(K["bad"], 11)

    def check():
        p.ld(0, K["bad"])

        def tagged():
            p.ld(5, K["sum"])
            p.ld(6, SM.LINK_BUF + 4 * 255)
            p.iop(5, 5, "-", 6)                # the sum of the 255 before the check
            p.iconst(12, 0xFFFF)
            p.iop(5, 5, "AND", 12)
            p.e("COMP(R5, R6);")

            def checked():
                p.ld(7, SM.LINK_BUF + 4 * 252)    # count
                p.iconst(12, SM.RX_WORDS)
                p.e("COMP(R7, R12);")

                def counted():
                    p.ld(8, SM.LINK_BUF + 4 * 3)  # the offset, words
                    p.lsh(8, 8, 16)
                    p.ld(9, SM.LINK_BUF + 4 * 2)
                    p.ipass(12, 8)
                    p.iop(8, 12, "+", 9)
                    p.st(K["off"], 8)
                    # audit pass 36, F85 (trial AS): the offset itself in the pool, unsigned. The tests below are signed and never
                    # compared it with 0, so an offset with bit 31 set passed the first one (its end < 0) and pool + 4 x offset
                    # wrapped: 0x9f0b8140 lands on ping.asm's code in L1 (0x2e0500). POOL_WORDS < 2^27: anything with a bit at
                    # 27 or above writes nothing
                    assert SM.POOL_WORDS <= 1 << 27
                    p.lsh(12, 8, -27)

                    def inside():
                        p.ld(7, SM.LINK_BUF + 4 * 252)
                        p.ipass(12, 8)
                        p.iop(9, 12, "+", 7)          # its end
                        # anywhere in the pool: wholly before the command block, wholly after
                        # it, or (v0.20, the recorder's commands) starting at it and ending
                        # within it; nothing that runs over it from one side
                        lo = SM.CMD_OFFSET // 4
                        hi = SM.CMD_OFFSET // 4 + 6
                        top = SM.POOL_WORDS
                        p.iconst(12, lo)
                        p.e("COMP(R9, R12);")

                        def write():
                            p.ld(8, K["off"])
                            p.lsh(8, 8, 2)
                            p.iconst(12, L.pool)
                            p.iop(8, 12, "+", 8)
                            p.seti(4, 8)
                            p.iconst(12, SM.LINK_BUF + 16)
                            p.seti(1, 12)
                            p.ld(7, SM.LINK_BUF + 4 * 252)

                            def word():
                                p.ldpost(5, 1)
                                p.ldpost(6, 1)
                                p.lsh(6, 6, 16)
                                p.iop(5, 5, "OR", 6)
                                p.stpost(4, 5)
                            p.ifz(7, "GT", lambda: p.loop_r(7, None, word))
                            p.ld(0, K["good"])
                            p.iconst(12, 1)
                            p.iop(0, 12, "+", 0)
                            p.st(K["good"], 0)
                            p.ld(0, SM.LINK_BUF + 4)
                            p.st(K["lseq"], 0)

                        def above():
                            p.ld(8, K["off"])
                            p.iconst(12, hi)
                            p.e("COMP(R8, R12);")

                            def below_top():
                                p.iconst(12, top)
                                p.e("COMP(R9, R12);")
                                p._branch(lambda: s32(p.r[9]) <= s32(p.r[12]), "LE", write, None)

                            def command():            # v0.20: exactly the command block's words
                                p.iconst(12, lo)
                                p.e("COMP(R8, R12);")

                                def at_lo():
                                    p.iconst(12, hi)
                                    p.e("COMP(R9, R12);")
                                    p._branch(lambda: s32(p.r[9]) <= s32(p.r[12]), "LE", write, None)
                                p._branch(lambda: p.r[8] == p.r[12], "EQ", at_lo, None)
                            p._branch(lambda: s32(p.r[8]) >= s32(p.r[12]), "GE", below_top, command)
                        p._branch(lambda: s32(p.r[9]) <= s32(p.r[12]), "LE", write, above)
                    p.ifz(12, "EQ", inside)
                p._branch(lambda: s32(p.r[7]) <= s32(p.r[12]), "LE", counted, None)

            def failed():
                p.ld(0, K["nbad"])
                p.iconst(12, 1)
                p.iop(0, 12, "+", 0)
                p.st(K["nbad"], 0)
            p._branch(lambda: p.r[5] == p.r[6], "EQ", checked, failed)
        p.ifz(0, "EQ", tagged)
    # the first unit decides: our MAGIC (stock's zeros are not tagged)
    p.iconst(3, 1)
    p.st(K["bad"], 3)                         # no packet of ours until its units are read
    p.seti(1, 0)
    p.ldi(1, 0, 1)
    p.lsh(2, 1, -8)
    p.iconst(12, SM.TDM_TAG << 16 | SM.RX_MAGIC)

    def low():
        p.iconst(3, 0xFFFFFF)
        p.iop(2, 1, "AND", 3)
        p.iconst(12, SM.TDM_TAG << 16 | SM.RX_MAGIC)
        p.if_(2, "EQ", 12, lambda: units(False), kind="i")
    p.if_(2, "EQ", 12, lambda: units(True), low, kind="i")
    check()


def probe(p: Prog, L: Layout) -> None:
    """v0.22, the RAM check (CMD_PROBE, dnfw.sampler.machines.PROBE_*): PROBE_STEP words a
    block of four phases -- fill the low area, fill the high one, check the low, check the
    high -- then pres = 1 (every word as written) or 2. A phase or index out of range (the
    words as the DSP's memory holds them before any check) stops it, writing nothing."""
    C = L.C
    n = SM.PROBE_BYTES // 4
    p.ld(0, C["pph"])

    def stop():                               # out of range: stop, writing nothing
        p.iconst(6, 0)
        p.st(C["pph"], 6)

    def work():
        for ph, base, pat, check in ((1, SM.PROBE_LO, SM.PROBE_PAT[0], False),
                                     (2, SM.PROBE_HI, SM.PROBE_PAT[1], False),
                                     (3, SM.PROBE_LO, SM.PROBE_PAT[0], True),
                                     (4, SM.PROBE_HI, SM.PROBE_PAT[1], True)):
            def phase(base=base, pat=pat, check=check):
                p.ld(8, C["pix"])
                p.lsh(6, 8, 2)
                p.iconst(12, L.pool + base)
                p.iop(6, 12, "+", 6)
                p.seti(4, 6)

                def word():
                    p.ld(8, C["pix"])
                    p.iconst(9, pat)
                    p.iop(7, 8, "+", 9)               # word i: i + the pattern
                    if check:
                        p.ldpost(5, 4)

                        def wrong():
                            p.ld(10, C["pbad"])
                            p.iconst(11, 1)
                            p.iop(10, 10, "+", 11)
                            p.st(C["pbad"], 10)
                        p.if_(5, "NE", 7, wrong, kind="i")
                    else:
                        p.stpost(4, 7)
                    p.ld(8, C["pix"])
                    p.iconst(9, 1)
                    p.iop(8, 8, "+", 9)
                    p.st(C["pix"], 8)
                p.loop(C["pcnt"], SM.PROBE_STEP, word)
            p.ld(0, C["pph"])
            p.iconst(12, ph)
            p.if_(0, "EQ", 12, phase, kind="i")
        # the phase's end: on to the next; after the fourth, the verdict
        p.ld(8, C["pix"])
        p.iconst(12, n)

        def next_phase():
            p.iconst(6, 0)
            p.st(C["pix"], 6)
            p.ld(8, C["pph"])
            p.iconst(9, 1)
            p.iop(8, 8, "+", 9)
            p.st(C["pph"], 8)
            p.iconst(12, 5)

            def verdict():
                p.iconst(6, 0)
                p.st(C["pph"], 6)
                p.ld(5, C["pbad"])
                p.iconst(6, 1)
                p.ifz(5, "NE", lambda: p.iconst(6, 2))
                p.st(C["pres"], 6)
            p.if_(8, "EQ", 12, verdict, kind="i")
        p.if_(8, "GE", 12, next_phase, kind="i")

    def running():
        p.ld(8, C["pix"])
        p.iconst(12, 0)

        def nonneg():
            p.iconst(13, n - SM.PROBE_STEP)

            def below():
                p.ld(0, C["pph"])
                p.iconst(12, 4)
                p.if_(0, "LE", 12, work, stop, kind="i")
            p.if_(8, "LE", 13, below, stop, kind="i")
        p.if_(8, "GE", 12, nonneg, stop, kind="i")
    p.ifz(0, "NE", running)


def tdm_tx(p: Prog, L: Layout) -> None:
    """The fast link out (v0.16): while a SEND is running, the next 29 pool words in slots
    14..15 of the TDM transmit page this block (64 units: MAGIC, sequence, the word
    offset, 58 units of data, the count, a check), each as TAG << 24 | v << 8. v0.25:
    idle, the voices' play positions instead (POS_MAGIC, then a unit a track: POS_NONE, or
    the position as a fraction of the sample x POS_ONE; zeros; the check), which the
    ColdFire draws as the sample pages' playhead."""
    K = LK
    p.ld(0, SM.TDM_PAGE)
    p.iconst(12, 1)
    p.iop(0, 0, "AND", 12)
    p.lsh(0, 0, 11)
    p.iconst(12, SM.TDM_TX + 56)              # slot 14 of frame 0
    p.iop(0, 12, "+", 0)
    p.st(K["pg"], 0)
    p.ld(0, K["sbusy"])

    def idle():                               # v0.25: the play positions
        p.iconst(6, SM.POS_MAGIC)
        p.st(SM.LINK_BUF, 6)
        p.iconst(0, 0)
        p.st(K["u"], 0)

        def track():
            p.ld(0, K["u"])
            p.lsh(1, 0, 7)                    # the track's state: state + 128 t
            p.iconst(12, L.state)
            p.iop(1, 12, "+", 1)
            p.seti(1, 1)
            p.iconst(5, SM.POS_NONE)
            p.ldi(2, V["on"], 1)
            p.ldi(3, V["frames"], 1)

            def playing():
                p.ldi(4, V["pos"], 1)
                p.iconst(12, 0)
                p.float_(3, 3, 12)
                p.float_(4, 4, 12)
                PM._recip_inline(p, 6, 3, 7)  # F6 = 1 / frames
                p.fop(4, 4, "*", 6)
                p.fconst(12, float(SM.POS_ONE))
                p.fop(4, 4, "*", 12)
                p.fconst(12, 0.0)
                p.fop(4, 4, "MAX", 12)
                p.fconst(12, float(SM.POS_ONE))
                p.fop(4, 4, "MIN", 12)
                p.trunc(5, 4)
            p.ifz(2, "NE", lambda: p.ifz(3, "GT", playing))
            p.ld(0, K["u"])
            p.lsh(1, 0, 2)
            p.iconst(12, SM.LINK_BUF + 4)
            p.iop(1, 12, "+", 1)
            p.seti(1, 1)
            p.sti(0, 1, 5)
            p.iconst(12, 1)
            p.iop(0, 12, "+", 0)
            p.st(K["u"], 0)
        p.loop(K["v"], 16, track)
        from ..perc import guard as G          # v0.30: unit 17, the slots the guard skipped since
        p.ld(6, G.SKIPMASK)                    # the last packet (the pages' CPU flag); then cleared
        p.iconst(12, 0xFFFF)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4 * 17, 6)
        p.iconst(6, 0)
        p.st(G.SKIPMASK, 6)
        G.meter(p, SM.LINK_BUF + 4 * 18)       # v0.32: unit 18, the DSP's load (permille)
        # v0.34: units 19..22, the output guard's record (docs/timing-model.md): the slots
        # wiped since the last packet (then cleared), the last one's slot | type << 8,
        # where its memory first held a non-finite word, and the count
        p.ld(6, G.BLOWN_MASK)
        p.iconst(12, 0xFFFF)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4 * 19, 6)
        p.iconst(6, 0)
        p.st(G.BLOWN_MASK, 6)
        p.ld(6, G.BLOWN_INFO)
        p.iconst(12, 0xFFFF)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4 * 20, 6)
        p.ld(6, G.BLOWN_WHERE)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4 * 21, 6)
        p.ld(6, G.BLOWN_COUNT)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4 * 22, 6)
        # v0.97 (December stability plan): units 23..55, a window of the guard's words, read only
        # (machines.GUARD_WIN_WORDS): unit 23 the window w, then GUARD + 64 w's 16 words, each low
        # half then high half. w is LINK's dwin masked and held under GUARD_WINS, so a word never
        # set (the link's scratch is not cleared at load) can only pick window 0
        p.ld(4, K["dwin"])
        p.iconst(12, 7)
        p.iop(4, 4, "AND", 12)
        p.iconst(12, SM.GUARD_WINS)

        def first():
            p.iconst(4, 0)
        p.if_(4, "GE", 12, first, kind="i")
        p.st(SM.LINK_BUF + 4 * 23, 4)
        p.lsh(5, 4, 6)                         # 16 words x 4 bytes a window
        p.iconst(12, G.GUARD)
        p.iop(5, 12, "+", 5)
        p.seti(2, 5)
        p.iconst(1, SM.LINK_BUF + 4 * 24)
        p.seti(1, 1)
        p.iconst(7, 0xFFFF)

        def gword():
            p.ldpost(6, 2)
            p.iop(3, 6, "AND", 7)
            p.stpost(1, 3)
            p.lsh(3, 6, -16)
            p.stpost(1, 3)
        p.loop_r(9, SM.GUARD_WIN_WORDS, gword, one=12)
        p.iconst(12, 1)
        p.iop(4, 12, "+", 4)
        p.iconst(12, SM.GUARD_WINS)

        def wrap():
            p.iconst(4, 0)
        p.if_(4, "GE", 12, wrap, kind="i")
        p.st(K["dwin"], 4)
        p.iconst(6, 0)                         # units 56..62: zeros

        def zero():
            p.stpost(1, 6)
        p.loop_r(9, SM.TX_UNITS - 1 - 24 - 2 * SM.GUARD_WIN_WORDS, zero, one=12)
        _tx_out(p, K)

    def busy():
        # the units: build into the buffer, then write them out tagged
        p.ld(4, K["spos"])
        p.ld(5, K["send"])
        p.ipass(12, 5)
        p.iop(5, 12, "-", 4)                  # what is left
        p.iconst(12, SM.TX_WORDS)
        p.iop(5, 5, "MIN", 12)
        p.st(K["cnt"], 5)
        p.iconst(6, SM.TX_MAGIC)
        p.st(SM.LINK_BUF, 6)
        p.ld(6, K["sseq"])
        p.iconst(12, 0xFFFF)
        p.iop(6, 6, "AND", 12)
        p.st(SM.LINK_BUF + 4, 6)
        p.iop(7, 4, "AND", 12)
        p.st(SM.LINK_BUF + 8, 7)
        p.lsh(7, 4, -16)
        p.st(SM.LINK_BUF + 12, 7)
        p.st(SM.LINK_BUF + 4 * 62, 5)
        p.lsh(8, 4, 2)                        # the words, from pool + 4 spos
        p.iconst(12, L.pool)
        p.iop(8, 12, "+", 8)
        p.st(K["a"], 8)
        p.iconst(0, 0)
        p.st(K["u"], 0)

        def word():
            p.ld(0, K["u"])
            p.ld(8, K["a"])
            p.seti(1, 8)
            p.ldi(5, 0, 1)
            p.ld(7, K["cnt"])
            p.e("COMP(R0, R7);")
            p._branch(lambda: s32(p.r[0]) >= s32(p.r[7]), "GE", lambda: p.iconst(5, 0), None)
            p.lsh(1, 0, 3)
            p.iconst(12, SM.LINK_BUF + 16)
            p.iop(1, 12, "+", 1)
            p.seti(1, 1)
            p.iconst(12, 0xFFFF)
            p.iop(6, 5, "AND", 12)
            p.sti(0, 1, 6)
            p.lsh(6, 5, -16)
            p.sti(1, 1, 6)
            p.ld(8, K["a"])
            p.iconst(12, 4)
            p.iop(8, 12, "+", 8)
            p.st(K["a"], 8)
            p.iconst(12, 1)
            p.iop(0, 12, "+", 0)
            p.st(K["u"], 0)
        p.loop(K["v"], SM.TX_WORDS, word)
        _tx_out(p, K)
        # on
        p.ld(4, K["spos"])
        p.ld(5, K["cnt"])
        p.ipass(12, 4)
        p.iop(4, 12, "+", 5)
        p.st(K["spos"], 4)
        p.ld(6, K["sseq"])
        p.iconst(12, 1)
        p.iop(6, 12, "+", 6)
        p.st(K["sseq"], 6)
        p.ld(5, K["send"])
        p.e("COMP(R4, R5);")
        p._branch(lambda: s32(p.r[4]) >= s32(p.r[5]), "GE",
                  lambda: (p.iconst(6, 0), p.st(K["sbusy"], 6)), None)
    p.ifz(0, "EQ", idle, busy)


def _tx_out(p: Prog, K) -> None:
    """LINK_BUF's 64 units: unit 63 the check of the first 63, then each out tagged, unit i
    at frame i >> 1, slot 14 + (i & 1), in this block's page (K['pg']).
    v0.87 (the idle overhead, docs/dsp-cost.md): register counts and post-modified pointers in
    place of the scratch-word loops (the same units, the same order, the same check): 3,300 -> ~900
    instructions a block, every block, sounding or not."""
    p.iconst(5, SM.LINK_SEED)                 # the check
    p.iconst(1, SM.LINK_BUF)
    p.seti(1, 1)

    def sumup():
        p.ldpost(2, 1)
        p.ipass(12, 5)
        p.iop(5, 12, "+", 2)
    p.loop_r(9, SM.TX_UNITS - 1, sumup, one=12)
    p.iconst(12, 0xFFFF)
    p.iop(5, 5, "AND", 12)
    p.st(SM.LINK_BUF + 4 * 63, 5)
    # out: a frame at a time, its two units (slots 14 and 15), tagged
    p.iconst(1, SM.LINK_BUF)
    p.seti(1, 1)
    p.ld(4, K["pg"])
    p.iconst(7, SM.TDM_TAG << 24)

    def frame():
        p.seti(3, 4)
        p.ldpost(2, 1)
        p.lsh(2, 2, 8)
        p.ipass(12, 7)
        p.iop(2, 12, "+", 2)
        p.sti(0, 3, 2)
        p.ldpost(2, 1)
        p.lsh(2, 2, 8)
        p.ipass(12, 7)
        p.iop(2, 12, "+", 2)
        p.sti(1, 3, 2)
        p.iconst(12, 64)
        p.iop(4, 12, "+", 4)
    p.loop_r(9, SM.TX_UNITS // 2, frame, one=12)


def verify_step(p: Prog, L: Layout) -> None:
    """VERIFY's work this block: up to VERIFY_CHUNK words of [vpos, vend) into two sums
    (a += w, b += a, mod 2^32); at the end, vdone = the command's sequence. v0.34, SCAN
    (vmode 1): vpos and vend are byte addresses; vsum counts the words whose exponent is
    all ones, vsum2 keeps the first one's index."""
    K, C = LK, L.C
    p.ld(4, K["vpos"])
    p.ld(5, K["vend"])
    p.e("COMP(R4, R5);")

    def work():
        p.ld(0, K["vmode"])

        def verify_words():
            p.lsh(6, 4, 2)
            p.iconst(12, L.pool)
            p.iop(6, 12, "+", 6)
            p.seti(4, 6)

            # audit trial T (F36): the count first, then the place and both sums in registers (5 instructions a word, not 20)
            p.ld(9, K["vend"])
            p.iop(9, 9, "-", 4)                  # what is left (vpos < vend here)
            p.iconst(12, SM.VERIFY_CHUNK)
            from ..perc import guard as G
            p.ld(6, G.RESERVE)                   # (F37) no sample voice sounding: four times that, as before v1.07, so that
            p.ifz(6, "EQ", lambda: p.iconst(12, 4 * SM.VERIFY_CHUNK))        # a load at power-on takes no longer than it did
            p.iop(9, 9, "MIN", 12)
            p.ipass(7, 9)
            p.iop(9, 9, "+", 4)
            p.st(K["vpos"], 9)
            p.ld(8, K["vsum"])
            p.ld(9, K["vsum2"])

            def word():
                p.ldpost(6, 4)
                p.iop(8, 8, "+", 6)
                p.iop(9, 9, "+", 8)
            p.loop_r(7, None, word)
            p.st(K["vsum"], 8)
            p.st(K["vsum2"], 9)

        def scan_words():
            p.seti(4, 4)                      # vpos is the address

            def word():
                p.ld(4, K["vpos"])
                p.ld(5, K["vend"])
                p.e("COMP(R4, R5);")

                def look():
                    p.ldpost(6, 4)
                    p.lsh(7, 6, -23)
                    p.iconst(12, 0xFF)
                    p.iop(7, 7, "AND", 12)

                    def bad():
                        p.ld(8, K["vsum"])
                        p.iconst(12, 1)
                        p.iop(8, 12, "+", 8)
                        p.st(K["vsum"], 8)
                        p.ld(8, K["vsum2"])
                        p.iconst(12, SM.SCAN_NONE)

                        def first():
                            p.ld(8, K["vstart"])
                            p.ld(4, K["vpos"])
                            p.iop(8, 4, "-", 8)       # the word's offset
                            p.lsh(8, 8, -2)
                            p.st(K["vsum2"], 8)
                        p.if_(8, "EQ", 12, first, kind="i")
                    p.if_(7, "EQ", 12, bad, kind="i")
                    p.ld(4, K["vpos"])
                    p.iconst(12, 4)
                    p.iop(4, 12, "+", 4)
                    p.st(K["vpos"], 4)
                p._branch(lambda: s32(p.r[4]) < s32(p.r[5]), "LT", look, None)
            p.loop(K["v"], SM.VERIFY_CHUNK, word)
        p.ifz(0, "NE", scan_words, verify_words)
        p.ld(4, K["vpos"])
        p.ld(5, K["vend"])
        p.e("COMP(R4, R5);")
        p._branch(lambda: s32(p.r[4]) >= s32(p.r[5]), "GE",
                  lambda: (p.ld(6, K["vseq"]), p.st(K["vdone"], 6)), None)
    p._branch(lambda: s32(p.r[4]) < s32(p.r[5]), "LT", work, None)


def status(p: Prog, L: Layout) -> None:
    """The recorder's and the fast link's state to the ColdFire: 16 halves in the SPI
    reply's tail, a 32-bit store putting its low half first (docs/sampler.md):
    STATUS_MAGIC | state, the last command's sequence, frames / 32, the peak x 32767,
    the link's packet count; v0.16: TDM packets in (good), the last one's sequence, TDM
    packets out, a SEND running, TDM packets refused; five zeros; a check (0x1D0F + the
    fifteen, 16 bits). Into both reply pages."""
    C, K = L.C, LK
    h = []
    for k, (addr, scale) in enumerate(((C["rst"], None), (C["rseq"], None), (C["rpos"], -6),
                                       (C["rpk"], "peak"), (C["pres"], None), (K["good"], None),
                                       (K["lseq"], None), (K["sseq"], None), (K["sbusy"], None),
                                       (K["nbad"], None), (K["vsum"], None), (K["vsum"], -16),
                                       (K["vsum2"], None), (K["vsum2"], -16), (K["vdone"], None))):
        p.ld(0, addr)
        if scale == "peak":
            p.fconst(12, 32767.0)
            p.fop(0, 0, "*", 12)
            p.trunc(0, 0)
        elif scale is not None:
            p.lsh(0, 0, scale)
        if k == 0:
            p.iconst(12, SM.STATUS_MAGIC)
            p.iop(0, 12, "+", 0)
            p.ld(1, C["pvn"])                     # v0.25: + 16 while a preview plays
            p.iconst(12, 0)
            p.iop(1, 1, "MAX", 12)
            p.iconst(12, 1)
            p.iop(1, 1, "MIN", 12)
            p.lsh(1, 1, 4)
            p.ipass(12, 0)
            p.iop(0, 12, "+", 1)
        p.iconst(12, 0xFFFF)
        p.iop(0, 0, "AND", 12)
        p.st(SM.LINK_BUF + 0x300 + 4 * k, 0)      # staged halves (the buffer's spare end)
        h.append(SM.LINK_BUF + 0x300 + 4 * k)
    p.iconst(5, SM.LINK_SEED)
    for a in h:
        p.ld(0, a)
        p.ipass(12, 5)
        p.iop(5, 12, "+", 0)
    p.iconst(12, 0xFFFF)
    p.iop(5, 5, "AND", 12)                      # h15
    words = []
    for k in range(8):
        lo = h[2 * k] if 2 * k < len(h) else None
        hi = h[2 * k + 1] if 2 * k + 1 < len(h) else None
        words.append((lo, hi))
    for page in SM.REPLY_PAGES:
        a = page + SM.REPLY_TAIL
        for k, (lo, hi) in enumerate(words):
            if k == 7:                            # h14, then h15 = the check
                p.ld(6, lo)
                p.lsh(7, 5, 16)
                p.ipass(12, 7)
                p.iop(6, 12, "+", 6)
            else:
                p.iconst(6, 0)
                if lo is not None:
                    p.ld(6, lo)
                if hi is not None:
                    p.ld(7, hi)
                    p.lsh(7, 7, 16)
                    p.ipass(12, 7)
                    p.iop(6, 12, "+", 6)
            p.st(a + 4 * k, 6)


def run_recorder(L: Layout, mem):
    """the block's front, as the DSP runs it before the voices: the fast link in, the
    recorder (and its status), the fast link out"""
    p = Prog("run", mem=mem, fast=True)
    tdm_rx(p, L)
    verify_step(p, L)
    recorder(p, L)
    probe(p, L)
    tdm_tx(p, L)
    return p


def program(L: Layout, next_sw: int, prefix: str = "sm") -> str:
    """smp.asm: entered by PERC's tail; on to NEXT_SW (RESONATOR) when done."""
    p = Prog("emit", prefix=prefix, fast=True)
    p.raw("// smp.asm -- the Digitakt II's sample machines on the DN2 (docs/sampler.md).")
    p.raw("// GENERATED by scripts/gen_smp_asm.py from dnfw.sampler (one program for this")
    p.raw("// text and its model); do not edit by hand.")
    p.raw("")
    p.raw(".SECTION/PM seg_pmco;")
    p.raw("")
    p.raw(".GLOBAL wr_smp.;")
    p.raw("wr_smp.:")
    tdm_rx(p, L)
    verify_step(p, L)
    recorder(p, L)
    probe(p, L)
    tdm_tx(p, L)
    stereo_rblk_clear(p)
    p.iconst(0, 0)
    p.st(PP.SMP_I_ADDR, 0)
    top = p.label("slot")
    nxt = p.label("next")
    p.place(top)
    PP.order_slot(p, PP.SMP_I_ADDR)  # v0.29: the newest first (PERC's entry ordered them)
    p.st(L.C["t"], 9)
    p.lsh(12, 9, 9)
    p.lsh(13, 9, 5)
    p.iop(12, 12, "+", 13)
    p.lsh(13, 9, 4)
    p.iop(12, 12, "+", 13)
    p.lsh(13, 9, 2)
    p.iop(12, 12, "+", 13)
    p.iconst(11, PP.RECORDS)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12, "record: 0x2554b8 + 0x234 t")
    PP.raw_type(p, 2)                        # the frame's type: the record's is 5 for us all
    p.ipass(0, 2)
    p.st(L.C["type"], 0)
    other = p.label("other")
    ours = [SM.TYPE_OF[n] for n in SM.ENGINED]
    body = p.label("body")
    for ty in ours:
        p.iconst(12, ty)
        p.e("COMP(R0, R12);")
        p.jump("EQ", body)
    # a sample machine with no renderer yet: its engine slot (PERC's) writes nothing, so
    # the buffer is cleared here rather than left holding an old block (v0.44: the types
    # are no longer one run, 8..13 and BOUNCE's 17, so each is named; every one is engined)
    for ty in SM.TYPES:
        if ty not in ours:
            p.iconst(12, ty)
            p.e("COMP(R0, R12);")
            p.jump("EQ", mute := p.label("mute"))
    p.jump("", other)
    p.place(body)
    from ..perc import guard as G
    def stop():                              # v0.49: left out twice in a note: ended until the next
        p.ld(9, L.C["t"])
        p.lsh(12, 9, 7)
        p.iconst(11, L.state)
        p.iop(12, 11, "+", 12)
        p.seti(2, 12)
        p.iconst(0, 0)
        vs(p, "on", 0)
    _state_of_t(p, L)
    quiet_retire(p, L)                       # v1.14: silent 43 ms after its AMP: ended, as a played-out one
    G.around(p, L.C["t"], G.COST_SMP, PP.BUFFERS, lambda: (stereo_voice(p, L), out_guard(p, L)),   # v0.27: if it fits in the frame; v1.05 guarded (L here, R in stereo_voice: r_guard)
             struck=G.STRUCK, stop=stop, floor=G.SMP_FLOOR,
             **({"special_at": ST.EXPECT} if SM.STEREO else {}),     # audit trial X (F41)
             trig=PP.MNM_SCRATCH + PP.TRIG_EFF_OFF, idle_floor=G.SMP_IDLE_FLOOR,   # audit trial E (F33): ringing on, not 30,000
             owed=PP.MNM_SCRATCH + PP.OWED_OFF, owed_ages=PP.MNM_SCRATCH + PP.OWED_AGES_OFF, frame_trig=PP.TRIG_WORD,   # audit trial V (F40)
             owed_keys=PP.MNM_SCRATCH + PP.OWED_KEYS_OFF, owed_key=lambda: p.call("owed_key", lambda: PP.owed_key(p)))   # audit trial AA (F51)
    quiet_gate(p, L)                         # v1.14: this block's own level, for the quiet count
    p.jump("", nxt)
    if any(ty not in ours for ty in SM.TYPES):
        p.place(mute)
        silence(p, L)
        stereo_free_t(p, L)
    p.place(other)                           # not a sample machine: its voice off
    stereo_free_t(p, L)
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12)
    p.iconst(0, 0)
    vs(p, "on", 0)
    _gate_at(p, L)                           # v1.14: no hold on another machine's quiet count
    p.sti(0, 1, 0)
    p.place(nxt)
    p.ld(0, PP.SMP_I_ADDR)
    p.iconst(12, 1)
    p.iop(0, 12, "+", 0)
    p.st(PP.SMP_I_ADDR, 0)
    p.iconst(12, 16)
    p.e("COMP(R0, R12);")
    p.jump("LT", top)
    # (v0.32's end mark, our voices' time for the guard's limit, is smear.asm's since 2026-12-26: SMEAR runs after this)
    p.e(f"JUMP {next_sw:#x};", "smear.asm's wr_smr, then ping.asm's wr_ping (which restores)")
    p.emit_subs()
    p.raw(".wr_smp..end:")
    p.raw("      .type wr_smp.,STT_FUNC;")
    return p.text()


def run_stereo_voice(L: Layout, t: int, mtype: int, mem):
    """stereo stage 2b: the model of stereo_voice for slot T (run mode)"""
    p = Prog("run", mem=mem)
    p.iconst(0, mtype)
    p.st(L.C["type"], 0)
    p.iconst(9, t)
    p.st(L.C["t"], 9)
    stereo_voice(p, L)
    return p, mem


# v1.14 (kittito's 0.648-t3, "sample voices rest once silent after their AMP", shared and re-derived): the
# Machinedrum's and the Monomachine's voices rest after MNM_QUIET_BLOCKS (64 blocks, 43 ms) under -96 dB after the
# chain (v0.29/v0.31); a sample voice never did, so a looping sample, a STRETCH voice or a long one-shot kept
# rendering at full cost after its AMP had closed. PERC's entry (perc.program.mnm_ages) counts every owned slot's
# quiet blocks; for a sample slot a block counts only when the voice's own output that block reached QUIET_PRE
# (GATE 0), so only its chain (its AMP's release) silenced it. At 64 the voice ends as a played-out ONESHOT does
# (on 0; WERP's walive 0) until its next note, which clears the count first (never ending a new note).
QUIET_PRE = 2.0 ** -10                        # -60 dB: the voice's own block, every fourth sample's peak


def _state_of_t(p: Prog, L: Layout) -> None:
    """I2 = slot t's voice state, R9 = t. Clobbers R11, R12."""
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12)


def _gate_at(p: Prog, L: Layout) -> None:
    """I1 = slot t's GATE word. Clobbers R9, R11, R12."""
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.MNM_SCRATCH + PP.GATE_OFF)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)


def quiet_retire(p: Prog, L: Layout) -> None:
    """With I2 at slot t's state and R9 = t: if the slot's quiet count (PERC's entry, this block) has reached
    MNM_QUIET_BLOCKS, the voice ends (on, walive 0). Clobbers R0, R11, R12, I1."""
    p.lsh(12, 9, 2)
    p.iconst(11, PP.MNM_SCRATCH + PP.RESTS_OFF)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(0, 0, 1, "its quiet count")
    p.iconst(12, PP.MNM_QUIET_BLOCKS)
    p.if_(0, "GE", 12, lambda: (p.iconst(0, 0), vs(p, "on", 0), vs(p, "walive", 0)), kind="i")


def quiet_gate(p: Prog, L: Layout) -> None:
    """After the voice's block: GATE[t] = 1 if its own output (every fourth sample of the track buffer, before
    the chain) peaked under QUIET_PRE, else 0. Clobbers R0, R6, R7, R9, R11-R13, I1, I4."""
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.BUFFERS)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12)
    p.ldi(0, 0, 4)
    p.seti(4, 0, "the track's buffer")
    p.fconst(7, 0.0)
    p.fconst(13, 0.0)
    for k in range(0, 32, 4):
        p.ldi(6, k, 4)
        p.fop(7, 7, "MAX", 6)
        p.fop(6, 13, "-", 6)
        p.fop(7, 7, "MAX", 6)
    p.iconst(0, 0)
    p.fconst(12, QUIET_PRE)
    p.if_(7, "LT", 12, lambda: p.iconst(0, 1))
    _gate_at(p, L)
    p.sti(0, 1, 0)


def run_voice(L: Layout, read, t: int, mtype: int, mem=None):
    from ..perc.dsl import Mem
    mem = mem or Mem(read)
    p = Prog("run", mem=mem, fast=True)
    p.iconst(0, mtype)
    p.st(L.C["type"], 0)
    voice(p, L, t)
    out_guard(p, L)                          # v1.05: as the program runs it, after the voice
    return p, mem


# -- v0.25: the recorder's preview, after the engine's mix -----------------------------------
# The per-block driver calls 0x1c9d3f (the master mix at MIX_BUF into the SPORT page) at
# sw 0x1c9fd2 with `CJUMP 0x1c9d3f (DB)` and its two delay-slot instructions (the C call's
# pushes). The build puts `JUMP wr_pvmix` there (dnfw.waverider.dsp.PVMIX_SITE_SW);
# wr_pvmix adds the preview's next 32 frames to both sides of the mix, then performs the
# displaced call itself: its last three instructions are the stock's own, copied in by the
# build over PVMIX_TAIL (dsp.pvmix_object), so the call, its pushes and its return are the
# stock's. Every register it uses is saved first and restored after (the flags die at the call: v1.21).
PVMIX_TAIL = (0x5A5A0001, 0x5A5A0002, 0x5A5A0003)    # `R0 = TAIL[k];`: 48-bit placeholders
PVMIX_SAVE = (0, 1, 2, 3, 12, 13)


PV_LOOP = 1 << 30                           # v0.30: pvln's loop bit
PREVIEW_AT = 0xFFFF                         # v0.33: CMD_PREVIEW's slot word for +DRIVE's preview
PREVIEW_BYTES = 10 * 48000 * 2              # its longest: the DT2's ten seconds, int16 mono


def pvmix(p: Prog, L: Layout) -> None:
    """MIX_BUF += frames [pva, pva + 2 min(pvn, 16)) of the preview (int16 pairs, the low
    half first) at a quarter level (v0.47; half from v0.37), on L and R alike; pva and pvn move on. Uses R0..R3,
    R12, R13, I1."""
    C = L.C
    # v0.37: first the whole mix, as the master mix call takes it, to the recorder's MAIN tap
    # (sampler.machines.MAIN_TAP), before the preview goes in
    p.iconst(1, 0)
    p.st(C["pvk"], 1)

    def tap_word():                           # MAIN_TAP[k] = MIX_BUF[k], k = pvk, then pvk + 1
        p.ld(1, C["pvk"])
        p.lsh(12, 1, 2)
        p.iconst(13, SM.MIX_BUF)
        p.iop(13, 13, "+", 12)
        p.seti(1, 13)
        p.ldi(2, 0, 1)
        p.iconst(13, SM.MAIN_TAP)
        p.iop(13, 13, "+", 12)
        p.seti(1, 13)
        p.sti(0, 1, 2)
        p.iconst(12, 1)
        p.iop(1, 12, "+", 1)
        p.st(C["pvk"], 1)
    _loop16(p, C, tap_word, 64)
    click(p, L)
    mon(p, L)
    p.ld(0, C["pvn"])
    p.iconst(12, 0)

    def some():
        if SM.STEREO:                         # the words a block: 32 for a stereo slot, else 16 (whatever
            p.ld(0, C["pvw"])                 # the word held: only the preview command sets it)
            p.iconst(12, 32)
            p.if_(0, "NE", 12, lambda: (p.iconst(0, 16), p.st(C["pvw"], 0)), kind="i")
        p.iconst(0, 0)
        p.st(C["pvk"], 0)

        def word():
            p.ld(1, C["pvk"])
            p.ld(2, C["pvn"])

            def one():
                p.lsh(12, 1, 2)
                p.ld(13, C["pva"])
                p.iop(13, 13, "+", 12)
                p.seti(1, 13)
                p.ldi(2, 0, 1)                # two frames
                p.lsh(3, 2, 16)               # the first (low half) on top
                p.iconst(12, 0xFFFF0000 - (1 << 32))
                p.iop(2, 2, "AND", 12)        # the second, on top
                # v0.37: at half (-6 dB): int16 / 65536. At full scale the preview sat ~6 dB
                # over a sample track at its default VOL and LEVEL ((0.78)^2 x 0.79 = 0.48),
                # which the preview skips (\x0x/, paQ: "really high", "at least 6dB").
                # v0.47: a quarter (-12 dB): int16 / 131072. v0.40 normalised every take to full
                # scale (it was -6 dBFS since v0.30), which put TRIM's preview of a take 6 dB
                # over where it sat from v0.37 to v0.39 (the owner: "too loud again", "blown
                # out"; L2: the +DRIVE preview "roughly 12 dB louder" than the sample on a
                # track). A take's preview peaks at -12 dBFS again, as on v0.37..v0.39
                p.iconst(12, -33)
                p.float_(3, 3, 12)            # int16 / 131072
                p.float_(2, 2, 12)
                p.lsh(12, 1, 3)
                p.iconst(13, SM.MIX_BUF)
                p.iop(13, 13, "+", 12)        # frames 2k and 2k + 1, L; R at + 32 words
                p.seti(1, 13)
                for k, x in ((0, 3), (1, 2), (32, 3), (33, 2)):
                    p.ldi(0, k, 1)
                    p.fop(0, 0, "+", x)
                    p.sti(k, 1, 0)
                p.ld(1, C["pvk"])

            def one_st():                     # stereo: a stereo slot's frame, L to the L side, R to the R
                p.lsh(12, 1, 2)
                p.ld(13, C["pva"])
                p.iop(13, 13, "+", 12)
                p.seti(1, 13)
                p.ldi(2, 0, 1)                # one frame
                p.lsh(3, 2, 16)               # L (the low half) on top
                p.iconst(12, 0xFFFF0000 - (1 << 32))
                p.iop(2, 2, "AND", 12)        # R, on top
                p.iconst(12, -33)
                p.float_(3, 3, 12)            # int16 / 131072, as a mono preview's
                p.float_(2, 2, 12)
                p.lsh(12, 1, 2)
                p.iconst(13, SM.MIX_BUF)
                p.iop(13, 13, "+", 12)        # frame k: L, and R at + 32 words
                p.seti(1, 13)
                for k, x in ((0, 3), (32, 2)):
                    p.ldi(0, k, 1)
                    p.fop(0, 0, "+", x)
                    p.sti(k, 1, 0)
                p.ld(1, C["pvk"])
            if SM.STEREO:
                def pick():
                    p.ld(0, C["pvw"])
                    p.iconst(12, 32)
                    p.if_(0, "EQ", 12, one_st, one, kind="i")
                p.if_(1, "LT", 2, pick, kind="i")
            else:
                p.if_(1, "LT", 2, one, kind="i")
            p.iconst(12, 1)
            p.ipass(13, 1)
            p.iop(1, 13, "+", 12)
            p.st(C["pvk"], 1)
        if SM.STEREO:
            _loopw(p, C, word)
        else:
            _loop16(p, C, word)
        p.ld(0, C["pvn"])                     # on: 16 words (stereo: 32), or what was left
        if SM.STEREO:
            p.ld(12, C["pvw"])
        else:
            p.iconst(12, 16)
        p.iop(1, 0, "MIN", 12)
        p.iop(0, 0, "-", 1)
        p.st(C["pvn"], 0)
        p.lsh(1, 1, 2)
        p.ld(13, C["pva"])
        p.iop(13, 13, "+", 1)
        p.st(C["pva"], 13)
        # v0.30: at its end, a looping preview starts again (the slice editor's D)
        p.ld(0, C["pvn"])

        def again():
            p.ld(1, C["pvln"])
            p.iconst(12, PV_LOOP)
            p.iop(2, 1, "AND", 12)

            def loop():
                p.iconst(12, PV_LOOP - 1)
                p.iop(1, 1, "AND", 12)
                p.st(C["pvn"], 1)
                p.ld(13, C["pvl0"])
                p.st(C["pva"], 13)
            p.ifz(2, "NE", loop)
        p.ifz(0, "EQ", again)

    # v0.85 (a tester: a +DRIVE preview "around 1 semitone higher" than the sample on a ONESHOT
    # track): a sample not at 48 kHz steps through its frames at its rate, as ONESHOT does: per
    # output frame, the frame at pvpos and the next, apart by the fraction pvfr / 65536,
    # linearly; at the window's end it stops, or a looping preview wraps. 48 kHz (a step of
    # exactly 1.0) is the word-for-word mixer above, unchanged
    def stepped():
        p.iconst(0, 0)
        p.st(C["pvk"], 0)

        def frame():
            p.ld(0, C["pvn"])

            def live():
                p.ld(1, C["pvpos"])
                p.ld(2, C["pvcnt"])

                def at_end():                 # a loop wraps; else it stops
                    p.ld(3, C["pvln"])
                    p.iconst(12, PV_LOOP)
                    p.iop(3, 3, "AND", 12)

                    def wrap():
                        p.ld(1, C["pvpos"])
                        p.ld(2, C["pvcnt"])
                        p.iop(1, 1, "-", 2)
                        p.st(C["pvpos"], 1)

                    def stop():
                        p.iconst(0, 0)
                        p.st(C["pvn"], 0)
                    p.ifz(3, "NE", wrap, stop)
                p.if_(1, "GE", 2, at_end, kind="i")
                p.ld(0, C["pvn"])

                def mixin_mono():
                    for which in (0, 1):      # the frame at pvpos (R3), then the next (R2)
                        p.ld(1, C["pvpos"])
                        if which:
                            p.iconst(12, 1)
                            p.iop(1, 12, "+", 1)
                            p.ld(2, C["pvcnt"])
                            p.iconst(12, 1)
                            p.iop(12, 2, "-", 12)
                            p.iop(1, 1, "MIN", 12)    # the last frame holds
                        p.lsh(12, 1, -1)              # its word,
                        p.lsh(12, 12, 2)              # four bytes each
                        p.ld(13, C["pvbase"])
                        p.iop(13, 13, "+", 12)
                        p.seti(1, 13)
                        p.ldi(13, 0, 1)
                        p.iconst(12, 1)
                        p.iop(12, 1, "AND", 12)       # odd: the high half; even: the low, on top
                        p.ipass(1, 13)

                        def low():
                            p.lsh(1, 13, 16)

                        def high():
                            p.iconst(12, 0xFFFF0000 - (1 << 32))
                            p.iop(1, 13, "AND", 12)
                        p.ifz(12, "EQ", low, high)
                        p.iconst(12, -33)             # int16 / 131072, the word mixer's level
                        p.float_(3 - which, 1, 12)
                    p.fop(2, 2, "-", 3)               # (next - this) x fraction + this
                    p.ld(1, C["pvfr"])
                    p.iconst(12, -16)
                    p.float_(1, 1, 12)
                    p.fop(2, 2, "*", 1)
                    p.fop(3, 3, "+", 2)
                    p.ld(1, C["pvk"])
                    p.lsh(12, 1, 2)
                    p.iconst(13, SM.MIX_BUF)
                    p.iop(13, 13, "+", 12)
                    p.seti(1, 13)
                    for k in (0, 32):
                        p.ldi(0, k, 1)
                        p.fop(0, 0, "+", 3)
                        p.sti(k, 1, 0)

                def mixin_stereo():           # t9: a stereo slot: frame f is word f, L its low half, R its high;
                    for side in (0, 1):       # each side interpolated alone, into its own side of the mix
                        for which in (0, 1):
                            p.ld(1, C["pvpos"])
                            if which:
                                p.iconst(12, 1)
                                p.iop(1, 12, "+", 1)
                                p.ld(2, C["pvcnt"])
                                p.iconst(12, 1)
                                p.iop(12, 2, "-", 12)
                                p.iop(1, 1, "MIN", 12)    # the last frame holds
                            p.lsh(12, 1, 2)               # its word, four bytes each
                            p.ld(13, C["pvbase"])
                            p.iop(13, 13, "+", 12)
                            p.seti(1, 13)
                            p.ldi(13, 0, 1)
                            if side:
                                p.iconst(12, 0xFFFF0000 - (1 << 32))
                                p.iop(1, 13, "AND", 12)   # R: the high half, on top
                            else:
                                p.lsh(1, 13, 16)          # L: the low half, on top
                            p.iconst(12, -33)             # int16 / 131072, the word mixer's level
                            p.float_(3 - which, 1, 12)
                        p.fop(2, 2, "-", 3)
                        p.ld(1, C["pvfr"])
                        p.iconst(12, -16)
                        p.float_(1, 1, 12)
                        p.fop(2, 2, "*", 1)
                        p.fop(3, 3, "+", 2)
                        p.ld(1, C["pvk"])
                        p.lsh(12, 1, 2)
                        p.iconst(13, SM.MIX_BUF + 128 * side)
                        p.iop(13, 13, "+", 12)
                        p.seti(1, 13)
                        p.ldi(0, 0, 1)
                        p.fop(0, 0, "+", 3)
                        p.sti(0, 1, 0)

                def mixin():
                    if SM.STEREO:
                        p.ld(0, C["pvw"])
                        p.iconst(12, 32)
                        p.if_(0, "EQ", 12, mixin_stereo, mixin_mono, kind="i")
                    else:
                        mixin_mono()
                    p.ld(1, C["pvfr"])                # on by the step
                    p.ld(2, C["pvstep"])
                    p.iconst(12, 0xFFFF)
                    p.iop(13, 2, "AND", 12)
                    p.iop(1, 13, "+", 1)
                    p.lsh(13, 1, -16)                 # the fraction's carry
                    p.iop(1, 1, "AND", 12)
                    p.st(C["pvfr"], 1)
                    p.lsh(2, 2, -16)
                    p.iop(2, 13, "+", 2)
                    p.ld(1, C["pvpos"])
                    p.ipass(13, 2)
                    p.iop(1, 13, "+", 1)
                    p.st(C["pvpos"], 1)
                p.ifz(0, "GT", mixin)
            p.ifz(0, "GT", live)
            p.ld(1, C["pvk"])
            p.iconst(12, 1)
            p.iop(1, 12, "+", 1)
            p.st(C["pvk"], 1)
        _loop16(p, C, frame, 32)
        p.ld(0, C["pvn"])                     # still on: pvn the words left (at least 1)

        def left():
            p.ld(1, C["pvcnt"])
            p.ld(2, C["pvpos"])
            p.iop(1, 1, "-", 2)
            if SM.STEREO:                     # t9: a stereo slot's words are its frames
                p.ld(2, C["pvw"])
                p.iconst(12, 32)
                p.if_(2, "NE", 12, lambda: p.lsh(1, 1, -1), kind="i")
            else:
                p.lsh(1, 1, -1)
            p.iconst(12, 1)
            p.iop(1, 1, "MAX", 12)
            p.st(C["pvn"], 1)
        p.ifz(0, "GT", left)

    def which():
        p.ld(1, C["pvstep"])
        p.iconst(12, 1 << 16)
        p.if_(1, "EQ", 12, some, stepped, kind="i")
    p.if_(0, "GT", 12, which, kind="i")


def click(p: Prog, L: Layout) -> None:
    """v1.17: MIX_BUF += CLICK_BUF (stock's metronome, sent there by wr_click: machines.CLICK_BUF), after the
    MAIN tap, within +-CLICK_MAX; then CLICK_BUF = 0. The master stage's gain for a small signal is 1.42857 x 0.7 = 1,
    so the level is stock's; muted where stock mutes its mix (CLICK_MUTE). Only in a block with a click: both its
    sounds' samples 0 and 32, a block's first, are not 0. Uses R0..R3, R12, R13, I1, pvk."""
    C = L.C

    def live():
        p.iconst(1, 0)
        p.st(C["pvk"], 1)

        def word():
            p.ld(1, C["pvk"])
            p.lsh(12, 1, 2)
            p.iconst(13, SM.CLICK_BUF)
            p.iop(13, 13, "+", 12)
            p.seti(1, 13)
            p.ldi(2, 0, 1)
            p.iconst(3, 0)
            p.sti(0, 1, 3)
            p.ld(0, SM.CLICK_MUTE)
            p.lsh(0, 0, -16)

            def add():
                p.iconst(13, SM.MIX_BUF)
                p.iop(13, 13, "+", 12)
                p.seti(1, 13)
                p.ldi(3, 0, 1)
                p.fop(3, 3, "+", 2)
                p.fconst(2, SM.CLICK_MAX)
                p.fop(3, 3, "MIN", 2)
                p.fconst(2, -SM.CLICK_MAX)
                p.fop(3, 3, "MAX", 2)
                p.sti(0, 1, 3)
            p.ifz(0, "EQ", add)
            p.iconst(12, 1)
            p.iop(1, 12, "+", 1)
            p.st(C["pvk"], 1)
        _loop16(p, C, word, 64)
    p.ld(0, SM.CLICK_BUF)
    p.ifz(0, "NE", live)


def mon(p: Prog, L: Layout) -> None:
    """v0.59 MON: with REC_MON on, SRC IN (rsrc 0) and the recorder armed or recording (rst 1,
    2), MIX_BUF[k] += IN_BUF[k] for the block's 32 frames, L and R (both laid out as 32 floats
    then 32): the input heard at unity, as it is recorded. Uses R0..R3, R12, R13, I1, pvk."""
    C = L.C

    def live():
        p.iconst(1, 0)
        p.st(C["pvk"], 1)

        def word():
            p.ld(1, C["pvk"])
            p.lsh(12, 1, 2)
            p.iconst(13, SM.IN_BUF)
            p.iop(13, 13, "+", 12)
            p.seti(1, 13)
            p.ldi(2, 0, 1)
            p.iconst(13, SM.MIX_BUF)
            p.iop(13, 13, "+", 12)
            p.seti(1, 13)
            p.ldi(3, 0, 1)
            p.fop(3, 3, "+", 2)
            p.sti(0, 1, 3)
            p.iconst(12, 1)
            p.iop(1, 12, "+", 1)
            p.st(C["pvk"], 1)
        _loop16(p, C, word, 64)

    def armed_or_recording():
        p.ld(0, C["rst"])
        p.iconst(12, 1)
        p.if_(0, "GE", 12, lambda: (p.iconst(12, 2), p.if_(0, "LE", 12, live, kind="i")), kind="i")

    def src_in():
        p.ld(0, C["rsrc"])
        p.ifz(0, "EQ", armed_or_recording)
    p.ld(0, SM.REC_MON)
    p.ifz(0, "NE", src_in)


def _loopw(p: Prog, C, body) -> None:
    """stereo: as _loop16, for pvw times (the preview's words a block: 16 or 32)"""
    top = p.label("pv")
    p.place(top)
    if p.run:
        while True:
            body()
            if p.mem.get(C["pvk"]) >= p.mem.get(C["pvw"]):
                return
    body()
    p.ld(0, C["pvk"])
    p.ld(12, C["pvw"])
    p.e("COMP(R0, R12);")
    p.jump("LT", top)


def _loop16(p: Prog, C, body, n: int = 16) -> None:
    """for n (16) times body(); the count in pvk (body() counts it up from 0)"""
    top = p.label("pv")
    p.place(top)
    if p.run:
        while True:
            body()
            if p.mem.get(C["pvk"]) >= n:
                return
    body()
    p.ld(0, C["pvk"])
    p.iconst(12, n)
    p.e("COMP(R0, R12);")
    p.jump("LT", top)


def pvmix_program(L: Layout, prefix: str = "pv") -> str:
    """pvmix.asm: the driver's JUMP at PVMIX_SITE_SW comes here; on to the stock call."""
    C = L.C
    p = Prog("emit", prefix=prefix, fast=True)
    p.raw("// pvmix.asm -- the recorder's preview, added to the main mix after the engine")
    p.raw("// (docs/sampler.md, v0.25). GENERATED by scripts/gen_smp_asm.py from")
    p.raw("// dnfw.sampler.program.pvmix; do not edit by hand.")
    p.raw("")
    p.raw(".SECTION/PM seg_pmco;")
    p.raw("")
    p.raw(".GLOBAL wr_pvmix.;")
    p.raw("wr_pvmix.:")
    for r in PVMIX_SAVE:
        p.st(C[f"pvs{r}"], r)
    p.e(f"DM({C['pvsi']:#x}) = I1;")
    pvmix(p, L)
    p.e(f"I1 = DM({C['pvsi']:#x});")
    for r in PVMIX_SAVE:
        p.ld(r, C[f"pvs{r}"])
    for w in PVMIX_TAIL:                      # the stock call, copied in by the build
        p.e(f"R0 = {w:#x};", "placeholder: the stock instruction")
    # the call returns here when it returns through the PC stack (a CJUMP's return
    # address is the instruction after its delay slots): on as stock, after them
    p.e("JUMP 0x1c9fdb;", "the driver, after its call of 0x1c9d3f")
    p.emit_subs()
    p.raw(".wr_pvmix..end:")
    p.raw("      .type wr_pvmix.,STT_FUNC;")
    return p.text()


def pvmix_run(L: Layout, mem) -> Prog:
    p = Prog("run", mem=mem, fast=True)
    pvmix(p, L)
    return p


# -- stereo stage 2b: a stereo voice rendered twice (docs/stereo-assessment.md) --------------
from . import stereo as ST                    # noqa: E402

VOICE_WORDS, RELATCH_WORDS = 32, 4


def _addr(p: Prog, L: Layout, i: int, base: int, shift: int) -> None:
    """I<i> = BASE + t << SHIFT. Clobbers R9, R11, R12."""
    p.ld(9, L.C["t"])
    p.lsh(12, 9, shift)
    p.iconst(11, base)
    p.iop(12, 11, "+", 12)
    p.seti(i, 12)


def _copy_words(p: Prog, n: int) -> None:
    """N words from I1 on to I2 on (I1 I2 move on; never I0 I3 I5 post-modified: their L
    registers are stock's). Clobbers R0, R7, R12."""
    # audit trial U: the count in R7 (STCTR was an L2 word then, two accesses for each word copied)
    p.loop_r(7, n, lambda: (p.ldpost(0, 1), p.stpost(2, 0)))


def _own(p: Prog, L: Layout, snap: int, back: bool) -> None:
    """the voice's own words (its state, its decimator, its relatch words) to SNAP, or back
    from it (BACK). Clobbers R0, R9, R11, R12, I1, I2."""
    parts = ((L.state, 7, VOICE_WORDS), (L.dec, None, DEC_WORDS), (RELATCH, 4, RELATCH_WORDS))
    at = snap
    for base, shift, n in parts:
        if shift is None:                         # the decimator: t x 48
            p.ld(9, L.C["t"])
            p.iconst(12, DEC_STRIDE)
            p.mul_ssi(12, 9, 12)
            p.iconst(11, base)
            p.iop(12, 11, "+", 12)
            p.seti(1 if not back else 2, 12)
        else:
            _addr(p, L, 1 if not back else 2, base, shift)
        p.iconst(12, at)
        p.seti(2 if not back else 1, 12)
        _copy_words(p, n)
        at += 4 * n


def _dec_with(p: Prog, L: Layout, to_rdec: bool) -> None:
    """the voice's decimator words to or from its slot's RDEC. Clobbers R0, R9, R11, R12, I1, I2."""
    p.ld(9, L.C["t"])
    p.iconst(12, DEC_STRIDE)
    p.mul_ssi(12, 9, 12)
    p.iconst(11, L.dec)
    p.iop(12, 11, "+", 12)
    p.seti(1 if to_rdec else 2, 12)
    p.ld(9, ST.STSL)
    p.iconst(12, DEC_STRIDE)
    p.mul_ssi(12, 9, 12)
    p.iconst(11, ST.RDEC)
    p.iop(12, 11, "+", 12)
    p.seti(2 if to_rdec else 1, 12)
    _copy_words(p, DEC_WORDS)


def _weights(p: Prog, wl: float, wr: float) -> None:
    p.fconst(0, wl)
    p.st(ST.STW_L, 0)
    p.fconst(0, wr)
    p.st(ST.STW_R, 0)


def _slot_of_t(p: Prog, L: Layout) -> None:
    """STSL = the stereo slot playing voice t, else -1. Clobbers R0, R1, R9, R12."""
    p.iconst(0, -1)
    p.st(ST.STSL, 0)
    p.ld(9, L.C["t"])
    for sl in range(ST.SLOTS):
        def mine(sl=sl):
            p.ld(1, ST.VOICE + 4 * sl)
            p.if_(1, "EQ", 9, lambda: (p.iconst(0, sl), p.st(ST.STSL, 0)), kind="i")
        p.ld(0, ST.laddr(sl, 0))
        p.ifz(0, "NE", mine)


def _slot_words(p: Prog, i: int) -> None:
    """I<i> = slot STSL's word of ST.LADDR ([stage][slot]) for stage 5 (so every stage is a short offset away).
    Clobbers R9, R11, R12."""
    p.ld(9, ST.STSL)
    p.lsh(12, 9, 2)
    p.iconst(11, ST.LADDR + 4 * ST.SLOTS * 5)
    p.iop(12, 11, "+", 12)
    p.seti(i, 12)


def _assign(p: Prog, L: Layout) -> None:
    """a free slot for voice t (STSL; -1 at the cap): its chain states and voice, R's
    decimator from L's, ANY + 1. Clobbers R0..R2, R7, R9, R11, R12, I1, I2."""
    for sl in range(ST.SLOTS):                     # structured (the run model takes no jumps)
        def free_here(sl=sl):
            p.ld(0, ST.STSL)
            p.ifz(0, "LT", lambda: (p.iconst(0, sl), p.st(ST.STSL, 0)))
        p.ld(0, ST.laddr(sl, 0))
        p.ifz(0, "EQ", free_here)

    def take():                                    # v1.17: one copy, by STSL (one a slot before)
        p.ld(9, L.C["t"])
        _slot_words(p, 1)
        p.ld(9, L.C["t"])
        for k, (base, stride) in enumerate([(st[2], st[3]) for st in ST.STAGES] + [(ST.COMB_BASE, ST.COMB_STRIDE)]):
            p.iconst(12, stride)                   # the voice's state for every stage: what the wrappers know it by
            p.mul_ssi(1, 9, 12)
            p.iconst(12, base)
            p.iop(1, 12, "+", 1)
            p.sti(ST.SLOTS * (k - 5), 1, 1)
        for base, val in ((ST.VOICE, None), (ST.NEWK, (1 << (len(ST.STAGES) + 1)) - 1)):
            p.ld(9, ST.STSL)
            p.lsh(12, 9, 2)
            p.iconst(11, base)
            p.iop(12, 11, "+", 12)
            p.seti(1, 12)
            if val is None:
                p.ld(0, L.C["t"])
            else:                                  # no stage has run in this slot: R's state starts as L's (v0.76-t5; v1.17
                p.iconst(0, val)                   # by these bits, not by zeroing 2.8 KB at every stereo note)
            p.sti(0, 1, 0)
        p.ld(0, ST.ANY)
        p.iconst(12, 1)
        p.iop(0, 12, "+", 0)
        p.st(ST.ANY, 0)
        p.st(ST.ANY_L1, 0)                         # audit F52: the wrappers' L1 copy
        p.iconst(12, ST.SNAP_PRE + 4 * VOICE_WORDS)   # R's decimator starts as L's did
        p.seti(1, 12)
        p.ld(9, ST.STSL)
        p.iconst(12, DEC_STRIDE)
        p.mul_ssi(12, 9, 12)
        p.iconst(11, ST.RDEC)
        p.iop(12, 11, "+", 12)
        p.seti(2, 12)
        _copy_words(p, DEC_WORDS)
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", take)


def note_is_stereo(p: Prog, L: Layout) -> None:
    """audit trial X (F41): R0 = 1 when the SAMP of slot C['t'] names a pool entry whose format is stereo, else 0. Only a
    guess: start() still reads and checks the entry. Clobbers R1, R4, R9..R13, I1 and C['tmp']; keeps R2, R3, R5..R8."""
    C = L.C
    p.ld(9, C["t"])
    PP.t146(p, 10, 9)
    bank_page(p, L)                           # C['tmp']
    ctl(p, 4, SM.SAMP_REC, 10)
    p.iconst(12, -1)
    p.iop(4, 12, "+", 4)                      # the slot; SAMP 0 is OFF
    p.iconst(0, 0)

    def entry():
        p.lsh(4, 4, 4)
        p.iconst(12, L.pool + 8)
        p.iop(4, 12, "+", 4)
        p.ld(12, C["tmp"])
        p.iop(4, 12, "+", 4)
        p.seti(1, 4)
        p.ldi(1, 3, 1)
        p.iconst(12, 0xFF)
        p.iop(1, 1, "AND", 12)
        p.iconst(12, SM.FMT_I16S)
        p.if_(1, "EQ", 12, lambda: p.iconst(0, 1), kind="i")
    def buffer():                             # a FLEX take: stereo by its own mark (start's buf_entry reads the same word)
        p.iconst(12, -SM.BUF_SLOT0)
        p.iop(4, 12, "+", 4)
        p.iconst(12, SM.BUF_HALVES)

        def half():
            p.lsh(1, 4, 3)
            p.lsh(4, 4, 2)
            p.ipass(12, 1)
            p.iop(4, 12, "+", 4)              # x 12
            p.iconst(12, L.pool + SM.BUF_DIR)
            p.iop(4, 12, "+", 4)
            p.seti(1, 4)
            p.ldi(1, 2, 1)
            p.iconst(12, SM.BUF_STEREO)
            p.iop(1, 1, "AND", 12)
            p.ifz(1, "NE", lambda: p.iconst(0, 1))
        p.if_(4, "LT", 12, half, kind="i")
    p.iconst(12, SM.BUF_SLOT0)
    p.ifz(4, "GE", lambda: p.if_(4, "LT", 12, entry, buffer, kind="i"))


def _free(p: Prog) -> None:
    """slot STSL (>= 0) free: its chain states 0, ANY - 1, STSL -1. Clobbers R0, R1, R9, R11, R12, I1."""
    _slot_words(p, 1)
    p.iconst(0, 0)
    for k in range(len(ST.STAGES) + 1):
        p.sti(ST.SLOTS * (k - 5), 1, 0)
    p.ld(0, ST.ANY)
    p.iconst(12, 1)
    p.iop(0, 0, "-", 12)
    p.st(ST.ANY, 0)
    p.st(ST.ANY_L1, 0)                             # audit F52: the wrappers' L1 copy
    # audit F39: freed once. after_first() frees the slot of a note that turned out mono, and ended() came after it
    # for a note that does not sound (a slot whose entry is zeros): ANY went down twice, for good
    p.iconst(0, -1)
    p.st(ST.STSL, 0)


def stereo_rblk_clear(p: Prog) -> None:
    """stereo: every slot's R block zeroed at the block's start, while any slot is in use, so
    a voice the guard leaves out (its L block zeroed, ...guard.around) has a silent R too, not
    its last block again. Clobbers R0, R12, I2."""
    if not SM.STEREO:
        return

    def clear():
        p.iconst(12, ST.RBLK)
        p.seti(2, 12)
        p.iconst(0, 0)
        p.loop_r(7, ST.SLOTS * 8, lambda: [p.stpost(2, 0) for _ in range(4)])
    p.ld(0, ST.ANY)
    p.ifz(0, "NE", clear)


def stereo_free_t(p: Prog, L: Layout) -> None:
    """voice t is no sample machine now: its stereo slot, if any, free"""
    if not SM.STEREO:
        return
    _slot_of_t(p, L)
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", lambda: _free(p))


def r_guard(p: Prog) -> None:
    """int/stereo-usb (the stereo line on v1.05): the R block a stereo voice just rendered (RBLK[STSL]) held to
    +-OUT_LIMIT, as out_guard holds the voice's own (L) block; a non-finite sample zeroes the whole R block. A clean
    block is unchanged, bit for bit. Uses R0, R5..R7, R9, R11, R12, R14, R15, F0, I4."""
    p.ld(9, ST.STSL)
    p.lsh(12, 9, 7)
    p.iconst(11, ST.RBLK)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12)
    p.iconst(7, 0xFF)
    p.fconst(5, PP.OUT_LIMIT)
    p.fconst(6, -PP.OUT_LIMIT)
    p.iconst(14, 0)

    def sample():
        p.ldi(0, 0, 4)
        p.lsh(12, 0, -23)
        p.iop(12, 12, "AND", 7)
        p.iop(14, 14, "MAX", 12)
        p.fop(0, 0, "MIN", 5)
        p.fop(0, 0, "MAX", 6)
        p.stpost(4, 0)
    p.loop_r(15, 32, sample)

    def blown():
        p.ld(9, ST.STSL)
        p.lsh(12, 9, 7)
        p.iconst(11, ST.RBLK)
        p.iop(12, 11, "+", 12)
        p.seti(4, 12)
        p.iconst(0, 0)
        p.loop_r(15, 32, lambda: p.stpost(4, 0))
    p.if_(14, "EQ", 7, blown, kind="i")


def _owed_bit(p: Prog, L: Layout) -> None:
    """v1.23: R0 = ST.STOW's bit t (0: not owed). Clobbers R9, R11."""
    p.ld(9, L.C["t"])
    p.iconst(11, 1)
    p.e("R11 = LSHIFT R11 BY R9;")
    if p.run:
        p.setR(11, p.r[11] << (p.r[9] & 31))
    p.ld(0, ST.STOW)
    p.iop(0, 0, "AND", 11)


def _quiet_slot(p: Prog, L: Layout) -> None:
    """v1.23 (Q-D-64): voice t has slot STSL and notes are owed one: its slot is free once its chain has silenced it for
    ST.STOW_REST blocks (its quiet count, which stands still while the note is held). The voice goes on, as the mix, unheard:
    only 64 blocks end it, as ever. Clobbers R0, R1, R9, R11, R12, I1."""
    def owed():
        p.ld(9, L.C["t"])
        p.lsh(12, 9, 2)
        p.iconst(11, PP.MNM_SCRATCH + PP.RESTS_OFF)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.ldi(0, 0, 1, "its quiet count")
        p.iconst(12, ST.STOW_REST)
        p.if_(0, "GE", 12, lambda: _free(p), kind="i")
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", lambda: (p.ld(0, ST.STOW), p.ifz(0, "NE", owed)))


def _claim(p: Prog, L: Layout, take) -> None:
    """v1.23 (Q-D-64): voice t has no slot. If its note is owed one, it sounds, its sample is stereo, a slot is neither in use
    nor promised, and the frame has time for it now: TAKE(). Never a reason to leave the voice out: without the time it stays
    the mix this block, and asks again. Clobbers R0, R1, R8..R12, I2."""
    from ..perc import guard as G

    def owed():
        p.ld(9, L.C["t"])
        p.lsh(12, 9, 7)
        p.iconst(11, L.state)
        p.iop(12, 11, "+", 12)
        p.seti(2, 12)
        v(p, 0, "on")
        v(p, 1, "fmt")
        p.iconst(12, SM.FMT_I16S)
        p.if_(1, "NE", 12, lambda: p.iconst(0, 0), kind="i")

        def sounds():
            p.ld(9, ST.STNEXT)
            p.ld(12, ST.STREF)
            p.iop(8, 9, "+", 12)
            p.ld(1, ST.ANY)
            p.iop(8, 8, "MAX", 1)
            p.iconst(12, ST.SLOTS)

            def free():
                p.e("R8 = EMUCLK;")
                p.ld(12, G.MARK0)
                p.e("R8 = R8 - R12;", "how far into the frame")
                if p.run:                         # (the model keeps no clock: there is always time)
                    p.setR(8, -(1 << 24))
                p.iconst(12, ST.STOW_COST)
                p.iop(8, 8, "+", 12)
                p.ld(12, G.LIMIT)
                p.if_(8, "LE", 12, take, kind="i")
            p.if_(8, "LT", 12, free, kind="i")
        p.ifz(0, "NE", sounds)
    _owed_bit(p, L)
    p.ifz(0, "NE", owed)


def _cross_in(p: Prog, L: Layout) -> None:
    """v1.23 (Q-D-64): the block a voice took a slot in mid note: its L block and its R block (RBLK[STSL]) fade from their mean,
    which is what it played until now, to themselves: L = m + g d, R = m - g d, m = (L + R) / 2, d = (L - R) / 2, g = 1/32
    .. 1. Clobbers R0, R9, R11, R12, R15, F1..F8, I1, I4."""
    p.ld(9, ST.STSL)
    p.lsh(12, 9, 7)
    p.iconst(11, ST.RBLK)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12)
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, PP.BUFFERS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(0, 0, 1)
    p.seti(1, 0)
    p.fconst(4, 0.5)
    p.fconst(5, 0.0)
    p.fconst(6, 1.0 / 32.0)

    def sample():
        p.fop(5, 5, "+", 6)
        p.ldi(1, 0, 1)
        p.ldi(2, 0, 4)
        p.fop(3, 1, "+", 2)
        p.fop(3, 3, "*", 4)                       # the mean
        p.fop(7, 1, "-", 2)
        p.fop(7, 7, "*", 4)
        p.fop(7, 7, "*", 5)
        p.fop(8, 3, "+", 7)
        p.stpost(1, 8)
        p.fop(8, 3, "-", 7)
        p.stpost(4, 8)
    p.loop_r(15, 32, sample)
    p.iconst(0, 0)
    p.st(ST.STXF, 0)


def stereo_voice(p: Prog, L: Layout) -> None:
    """voice(), and for a stereo sample (format 2) with a slot (at most ST.SLOTS): L from the
    left channel into the voice's block, then R from the right into RBLK[slot], from the same
    starting words, R with its own decimator; then the voice's words as L's run left them.
    Past the cap, or a mono sample: one run, the mix (stage 2a). A voice that stops playing a
    stereo sample frees its slot."""
    if not SM.STEREO:
        voice(p, L)
        return
    C = L.C
    _slot_of_t(p, L)

    # the voice's words before its run, for a second run from the same start (L again, R). Only a
    # voice that can need one copies them (v0.76-t1: the 48-word copy on every sample voice every
    # block cost eleven ONESHOTs their place under the guardrail's limit): one with a stereo slot,
    # one whose note starts this block (its sample's format is not known yet), or one playing a
    # stereo sample (past the cap it may claim a slot). A mono voice playing on: none of them
    def snap():
        _own(p, L, ST.SNAP_PRE, back=False)

    def no_slot():                                # audit trials U, X, R: a note promised a slot (perc_limit: its sample is
        p.ld(9, C["t"])                           # stereo and there is time) takes it now, so its first pass is L's
        p.lsh(12, 9, 2)
        p.iconst(11, ST.EXPECT)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.ldi(0, 0, 1)
        p.iconst(12, 1)
        p.iop(0, 0, "AND", 12)
        p.ifz(0, "NE", lambda: (snap(), _assign(p, L)),
              lambda: _claim(p, L, taken))

    def taken():                                  # v1.23 (Q-D-64): in mid note
        snap()
        _assign(p, L)

        def got():
            p.iconst(0, 1)
            p.st(ST.STXF, 0)
            p.ld(9, ST.STNEXT)
            p.iconst(12, 1)
            p.iop(9, 12, "+", 9)
            p.st(ST.STNEXT, 9)
            _owed_bit(p, L)                       # R11: the bit
            p.iconst(12, -1)
            p.iop(11, 12, "-", 11)
            p.ld(0, ST.STOW)
            p.iop(0, 0, "AND", 11)
            p.st(ST.STOW, 0)
        p.ld(0, ST.STSL)
        p.ifz(0, "GE", got)
    p.iconst(0, 0)
    p.st(ST.STXF, 0)
    _quiet_slot(p, L)
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", snap, no_slot)
    _weights(p, 0.0, 0.0)
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", lambda: _weights(p, 1.0, -1.0))    # a slot: L from the left channel
    p.iconst(0, 0)
    p.st(ST.STPASS, 0)
    p.st(FRAMES_KEY, 0)                           # v1.17: no frames read yet this block, no ticks made for R
    p.st(RT_KEYS, 0)
    p.st(RT_KEYS + 16, 0)

    def state_i2():
        p.ld(9, C["t"])
        p.lsh(12, 9, 7)
        p.iconst(11, L.state)
        p.iop(12, 11, "+", 12)
        p.seti(2, 12)

    def setp(k):
        p.iconst(0, k)
        p.st(ST.STPASS, 0)

    def after_first():                            # pass 0 ran: what next (3, 4 or 5)
        def stereo():
            setp(3)                               # no slot: the mix it read stands
            p.ld(0, ST.STSL)
            p.ifz(0, "GE", lambda: setp(4))       # L ran: R next

        def mono():
            setp(3)
            p.ld(0, ST.STSL)
            p.ifz(0, "GE", lambda: _free(p))
        v(p, 0, "fmt")
        p.iconst(12, SM.FMT_I16S)
        p.if_(0, "EQ", 12, stereo, mono, kind="i")

    def r_done():                                 # pass 2 (R) ran
        r_guard(p)                                # v1.05 on the stereo line: R's block guarded as L's is
        p.ld(0, ST.STXF)
        p.ifz(0, "NE", lambda: _cross_in(p, L))   # v1.23
        state_i2()
        _dec_with(p, L, True)                     # R's decimator kept
        _own(p, L, ST.SNAP_POST, back=True)       # the voice as L's run left it
        p.iconst(0, 0)
        p.st(ST.STBUF, 0)
        setp(3)

    def after():
        state_i2()

        def not_r():
            p.ld(0, ST.STPASS)
            p.ifz(0, "EQ", after_first)
            p.ld(0, ST.STPASS)
            p.iconst(12, 4)

            def r_setup():
                _own(p, L, ST.SNAP_POST, back=False)  # L's run's words
                _own(p, L, ST.SNAP_PRE, back=True)    # R starts where L did
                _dec_with(p, L, False)                # with its own decimator
                _weights(p, -1.0, 1.0)
                p.ld(9, ST.STSL)
                p.lsh(12, 9, 7)
                p.iconst(11, ST.RBLK)
                p.iop(12, 11, "+", 12)
                p.st(ST.STBUF, 12)
                setp(2)
            p.if_(0, "EQ", 12, r_setup, kind="i")
        p.ld(0, ST.STPASS)
        p.iconst(12, 2)
        p.if_(0, "EQ", 12, r_done, not_r, kind="i")

    # one copy of voice(): at most three passes through it (L, L again, R)
    top = p.label("stp")
    p.place(top)
    if p.run:
        while True:
            voice(p, L)
            after()
            if p.mem.get(ST.STPASS) == 3:
                break
    else:
        voice(p, L)
        after()
        p.ld(0, ST.STPASS)
        p.iconst(12, 3)
        p.e("COMP(R0, R12);")
        p.jump("NE", top)
    _weights(p, 0.0, 0.0)
    # v0.76-t2 (a tester on v0.76-t1: stereo at first, then every sample mono): a slot was freed
    # only when its voice changed to a mono sample or left the sample machines, so a stereo note
    # that ended kept its slot, and with the voices rotating, four ended notes held all four
    # slots. A voice whose sample stopped playing (its on word 0) frees its slot now
    def ended():
        state_i2()
        v(p, 0, "on")

        def silent():                             # (audit trial R: WERP between two segments of a run keeps its slot: the
            v(p, 1, "mach")                       # next one starts without a note, so nothing would promise it another)
            p.iconst(12, SM.TYPE_OF["WERP"])
            p.iconst(0, 0)
            p.if_(1, "EQ", 12, lambda: v(p, 0, "walive"), kind="i")
            p.ifz(0, "EQ", lambda: _free(p))
        p.ifz(0, "EQ", silent)
    p.ld(0, ST.STSL)
    p.ifz(0, "GE", ended)
