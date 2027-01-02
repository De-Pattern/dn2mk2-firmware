"""v0.27: the frame-time guard (docs/sharc-load.md, "The frame-time guard").

The owner's v0.26 report: two PERC tracks p-locked with a sample track and an FM track
gave a loud click and then no audio at all until a reboot. Each of our voices runs inside
the SHARC's per-frame work (the per-block routine, after the stock machines), and an
exact Machinedrum voice costs up to about 40,000 instructions a block. If the frame's
work runs past the frame, the audio stops.

So before each of our voices the loop asks the core's cycle counter how far into the
frame it is, and plays the voice only if its expected cost still fits under a limit;
a voice that does not fit is silent for that block (its buffer zeroed, its state kept)
and counted. The time a frame has is measured: entry_mark.asm stores EMUCLK as the
handler calls the per-block routine (MARK0), once a frame, so the difference between
two frames' MARK0 is the frame's length in cycles; the limit is about 0.6 of it (the
stock work after our voices, the effects and the mix, took about 0.29 of a frame on the
instrument, docs/sharc-load.md). Each voice's own cost is measured too, around its
render, and the next block expects one and a half times it (at least FLOOR).

Emit only: the DSP code, not the model. The runner's EMUCLK does not move, so there the
guard always plays the voice (and the checks hold every voice to the model as before);
the runner's guard step feeds the clock to make it skip.
"""

from __future__ import annotations

MARK0 = 0x2DE13C                 # entry_mark.asm: EMUCLK as the handler calls the per-block routine
GUARD = 0x2DE000                 # free words between PERC's scratch (to 0x2ddfc8) and idle_load's state (0x2de100)
LIMIT = GUARD + 0x00             # cycles after MARK0 by which our voices must be done
PREV = GUARD + 0x04              # the last frame's MARK0
SKIPS = GUARD + 0x08             # voices left silent, cumulative
START = GUARD + 0x0C             # EMUCLK as the current voice began
PERIOD = GUARD + 0x10            # the last frame's length, cycles
COUNT = GUARD + 0x14             # the zeroing loop's counter
SKIPMASK = GUARD + 0x18          # v0.30: the slots skipped since the ColdFire last heard (bit t), sent and cleared by smp's idle packet
# v0.32: the limit from what the stock does after our voices, measured (the owner's dropouts
# with many voices: the fixed 0.6 of a frame assumed the stock's tail -- the voice chain,
# FX, mix -- took 0.29 of it, as measured with few voices; with sixteen it takes more)
TAIL = GUARD + 0x1C              # the stock's tail after our voices, less its send effects (v1.17), cycles, held at its peak
PREV_AFTER = GUARD + 0x20        # idle_load's AFTER total at the last entry
PREV_MARK = GUARD + 0x24         # MARK (our entry, block_count.asm) at the last entry
OURS_END = GUARD + 0x28          # EMUCLK as our voices finished (smp.asm's tail)
METER_NOW = GUARD + 0x2C         # v0.32, the load meter: EMUCLK and the idle total at the
METER_IDLE = GUARD + 0x30        # last idle packet (dnfw.sampler.program)
SLIPS = GUARD + 0x34            # v1.06 (audit F28): page_slip.asm, the audio task's skipped passes, cumulative
AFTER = 0x2DE12C                 # idle_load.asm: AFTER, cumulative (MARK to the busy stretch's end)
MARK = 0x2DE124                  # block_count.asm: EMUCLK at our entry
IDLE_TOTAL = 0x2DE110            # idle_load.asm: the idle task's cycles, cumulative
COST_PERC = GUARD + 0x40         # 16 words: each PERC slot's last cost, cycles
COST_SMP = GUARD + 0x80          # 16 words: each sample slot's
# v0.34: the output guard's record (docs/timing-model.md): which voice went non-finite and
# where its memory first held a non-finite word, so the unit can say what poisons a voice
BLOWN_COUNT = GUARD + 0xC0       # voices wiped, cumulative
BLOWN_INFO = GUARD + 0xC4        # the last: slot | machine type << 8
BLOWN_WHERE = GUARD + 0xC8       # the last: WHERE_NONE, or the first non-finite word's index
BLOWN_WORD = GUARD + 0xCC        # that word's bits
BLOWN_MASK = GUARD + 0xD0        # bit t: slot t wiped since the ColdFire last heard (sent, then cleared)
# v0.49 (NiKo's report: an ONESHOT kick crunchy at ~85 % beside SID and three PERC voices): the
# sample voices' time is held back from PERC's, and a sample voice left out twice in a note stops
RESERVE = GUARD + 0xD4           # the sample voices' expected cost this block (sounding or triggered)
LIMIT_PERC = GUARD + 0xD8        # LIMIT less RESERVE: PERC's and the Monomachine's limit
STRUCK = GUARD + 0xDC            # bit t: sample slot t left out once in its current note
RES_I = GUARD + 0xE0             # perc_limit's loop counter
END = GUARD + 0xE4
WHERE_NONE = 0xFFFF              # the voice's delay lines held nothing non-finite (its state, input or effects did)
WHERE_DELAY = 0x8000             # | the first non-finite delay-line word's index (0..2047)
WHERE_SMP = 0x4000               # v1.05: a sample voice's block (it has no delay lines)
LIMIT_DEFAULT = 400_000          # until a frame has been measured: 0.6 of 666,667 (1 GHz, 1,500 frames a second)
FLOOR = 60_000                   # what a voice is expected to cost at least
# v1.06 (audit F27, F29): a block that brings another machine also resets the voice: about 35,500 cycles whatever
# the machine (the audit, pass 10). Expected on such a block: its worst block x 1.25 + RESET_COST
RESET_COST = 36_000
CHANGE_COST = 4_000              # audit trial D (F32): leaving a machine without delay lines (measured: 2,300 for TRX-BD to TRX-SD)
RECS_OFF = 0x100                 # audit trial B: each slot's own record, bytes after KEYS[t] (0x3340..0x3380)
PENDING = 0x40000000             # a key's flag: this machine change was left out (audit F29); keys are < 0x10000
# v0.91 (a tester's report: a PERC track went silent within a few notes while a ONESHOT track played
# chords; with TONE in PERC's place it did not, the stock machines are not guarded): a sample voice
# costs about 17,500 cycles a block by the cost model (docs/dsp-cost.md, v0.86 LEAN), but each one
# sounding was held back from PERC's time at FLOOR, 60,000, three and a half times that. A chord of
# four held 240,000 (the cap is 3/4 of the limit), and PERC's voices, which give way first, were left
# out and stolen. A sample voice's floor is SMP_FLOOR, about 1.7 x its measured cost; its own last cost
# x 1.5 still rules whenever it is higher, as before
SMP_FLOOR = 30_000
# v0.91, from QA's reading of the same report: the reserve is a prediction, and for a sample voice
# that is already sounding the last block's cost is the best one there is (a sample voice's cost is
# steady from block to block). Such a voice reserves its last cost x 1.25, at least SMP_IDLE_FLOOR;
# only a voice struck this block (whose last cost says nothing of the new note) reserves
# max(x 1.5, SMP_FLOOR). Ten ringing ONESHOT voices then hold about what they cost, not the cap
SMP_IDLE_FLOOR = 8_000            # audit trial AP (F79): 12,000 until now (a ringing ONESHOT costs 6,800 since the batch reader)
# audit trial AN (F77): what the sample part spends that no voice's cost word holds, held in RESERVE: its entry, once
# (measured in v1.20's runner, 1 to 4 ringing voices, no PERC: 3,670 mono, 3,840 stereo-format) and each voice's
# guard and wrappers (120 mono, 150 stereo-format), with a margin
SMP_ENTRY_RES, SMP_WRAP_RES = 4_000, 250
# audit trial AQ (F81): what SMEAR's stage spends beyond a sounding voice's cost word, most of it before that voice's
# admission: its glue, its one-voice rule and track loop over the sixteen tracks (2,318 with no SMEAR voice at all), the
# voice's own glue and copies (2,150 more), measured 4,468 with one voice (audit pass 35); held for each sounding voice
SMR_WRAP_RES = 4_800
# audit proposal (F3): a PERC or Monomachine voice not struck this block. Its last cost x 1.5 rules when
# higher; 12,000 covers a voice coming back from a rest block or a knob moved under a cheap machine
PERC_IDLE_FLOOR = 12_000
# v0.91 (a tester's report: a PERC track muted while a ONESHOT track played chords; QA's items 3 and 4):
# a PERC voice left out by the guard fades from its last sample to 0 over that block, instead of a step
# to 0 (a click), and is stolen only at its third strike in a note, not its second; its strikes are
# forgiven after FORGIVE blocks run in a row, so a long hit survives a few bad moments far apart. LASTS (16 words)
# each slot's last sample, AT the block it last ran (block_count.asm's count, BLOCKS), RUN how many in a
# row: three tables 0x40 apart, zeros at load. A left-out block fades only when the slot ran the block
# before (else LASTS is an earlier note's: silence), and only once (a second block left out is silent)
BLOCKS = 0x2DE118                 # block_count.asm: the blocks counted, at our entry
FORGIVE = 64                      # 43 ms
AT_OFF, RUN_OFF = 0x40, 0x80      # AT and RUN after LASTS
# audit F30 (pass 10): MARK0 is stamped when a block STARTS, so after a late block the difference is that
# block's own length, and LIMIT went UP just when it should go down (one 1.5-frame block took LIMIT from
# 198,315 to 490,074 and made two more blocks run over). The frame does not vary (1 GHz / 1,500 = 666,667):
# a reading outside 0.9..1.1 of it is a late frame, not a new frame length, and the last LIMIT stands (gkeep)
# v1.19 (audit pass 32, F75, trial AM): 0.5..1.5 of it. TICK_LEFT turns a longer reading into less time, never more, so a
# block up to half a frame late is given what is left of its frame, and the on-time one after it a whole frame. Past 1.5
# (a pass stock skipped reads 2) the last LIMIT stands, at most LATE_LIMIT, as before
PERIOD_MIN, PERIOD_MAX = 333_334, 1_000_000
# audit trial L (F44): a frame over PERIOD_MAX is not measured, so while every block runs that late the last LIMIT
# stands; if that is LIMIT_DEFAULT (nothing measured yet) it stands for good and every block is late. A late frame
# holds LIMIT to about what a measured one gives at most
LATE_LIMIT = 200_000
# v1.19 (the sibling firmware's auditor, F138): a block up to a tenth of a frame late still passed that band. Its reading
# is long, so LIMIT went up in the block with the least time left; and the next block, on time, read a short frame and
# left voices out. The sample clock's frame is always FRAME cycles, so a reading only says how late this block began:
# it has until the next tick, FRAME - (reading - FRAME), and a block on time has a whole frame (TICK_SLACK for jitter)
FRAME, TICK_SLACK = 666_667, 2_000
TICK_LEFT = 2 * FRAME + TICK_SLACK


def entry(p, chain=None) -> None:
    """Once a frame, at PERC's entry: the frame's length, and the limit from it."""
    p.comment("v0.27: the frame's length (MARK0 - the last MARK0) and the limit, 0.6 of it")
    keep = p.label("gkeep")
    ok = p.label("gok")
    fx_spent(p)
    p.ld(8, MARK0)
    p.ld(9, PREV)
    p.st(PREV, 8)
    p.e("R9 = R8 - R9;", "the frame's length")
    p.iconst(10, PERIOD_MIN)
    p.e("COMP(R9, R10);")
    p.jump("LT", keep)
    p.iconst(10, PERIOD_MAX)
    p.e("COMP(R9, R10);")
    fine = p.label("gfine")
    p.jump("LE", fine)
    p.ld(8, LIMIT)
    p.iconst(10, LATE_LIMIT)
    p.iop(8, 8, "MIN", 10)                     # (0, nothing at all yet: the default below)
    p.st(LIMIT, 8)
    p.jump("", keep)
    p.place(fine)
    p.iconst(10, TICK_LEFT)
    p.e("R9 = R10 - R9;", "v1.19: the time to the next tick,")
    p.iconst(10, FRAME)
    p.iop(9, 9, "MIN", 10)                     # a frame at most
    p.st(PERIOD, 9)
    p.lsh(8, 9, -1)                            # 1/2 + 1/16 + 1/32 + 1/128 = 0.6016
    p.lsh(10, 9, -4)
    p.iop(8, 8, "+", 10)
    p.lsh(10, 9, -5)
    p.iop(8, 8, "+", 10)
    p.lsh(10, 9, -7)
    p.iop(8, 8, "+", 10)
    p.st(LIMIT, 8)
    tail_limit(p, chain)
    p.place(keep)
    p.ld(8, LIMIT)
    p.e("R8 = PASS R8;")
    p.jump("NE", ok)
    p.iconst(8, LIMIT_DEFAULT)
    p.st(LIMIT, 8)
    p.place(ok)


def fx_spent(p) -> None:
    """v1.17: what the send effects took in the last frame (fxrest.asm's count), read once a frame whatever its length."""
    from ..waverider import fxrest as FX
    p.comment("v1.17: the send effects' time in the last frame")
    p.ld(8, FX.SPENT)
    p.st(FX.SPENT_LAST, 8)
    p.iconst(8, 0)
    p.st(FX.SPENT, 8)


def fx_expect(p) -> None:
    """v1.17: R8 (TAIL, the stock's tail without its send effects) += the highest cost of every send effect that may run this
    frame (docs/fx-rest.md): one that is not resting, or that a send could wake: a track's or an external input's send that is
    not 0, or one from an effect that may run. The sends are the ones this very frame uses (stock works them out before our
    voices run), so an effect left out here cannot wake in it. Emit only. Clobbers R2, R3, R9-R12, I4."""
    from ..waverider import fxrest as FX
    p.comment("v1.17: and the send effects that may run this frame")
    at, n = FX.INPUT_SENDS
    p.iconst(12, at)
    p.seti(4, 12)
    p.ldpost(9, 4)
    for _ in range(n - 1):
        p.ldpost(12, 4)
        p.iop(9, 9, "OR", 12)                  # R9: any external input's send
    p.iconst(2, 0)                             # R2: a send to the delay from the chorus; R3: to the reverb from either
    p.iconst(3, 0)
    for k, e in enumerate(FX.EFFECTS):
        r = FX.rec(k)
        p.ipass(10, 9)
        p.iconst(12, e.sends)
        p.seti(4, 12)

        def any_send():
            p.ldpost(12, 4)
            p.iop(10, 10, "OR", 12)
        p.loop_r(11, 16, any_send)
        if k:
            p.iop(10, 10, "OR", 2 if k == 1 else 3)
        p.ld(11, r + 4 * FX.R_AGE)
        p.ld(12, r + 4 * FX.R_NEED)
        p.if_(11, "LT", 12, lambda: p.iconst(10, 1), kind="i")

        def may_run(k=k, r=r):
            p.ld(12, r + 4 * FX.R_COST)
            p.iop(8, 8, "+", 12)
            if k == 0:
                p.ld(2, FX.CHORUS_TO_DELAY)
                p.ld(3, FX.CHORUS_TO_REVERB)
            elif k == 1:
                p.ld(12, FX.DELAY_TO_REVERB)
                p.iop(3, 3, "OR", 12)
        p.ifz(10, "NE", may_run)


def tail_limit(p, chain=None) -> None:
    """v0.32: LIMIT = min(0.6 P, max(P - TAIL - P/8, P/4)), P the frame's length (R9 on entry).
    TAIL: the last frame's busy stretch after our entry (idle_load's AFTER moved on: the idle
    task ran since) less our own time then (OURS_END - PREV_MARK), held at its peak and eased
    by 1/4096 a frame; a reading that is not between 0 and 0.7 P is not taken. With no reading
    (the runner, or no idle time at all) TAIL stays 0 and the limit 0.6 P, as before.
    Emit only (as the rest of the guard). Clobbers R8, R10-R13."""
    from ..waverider import fxrest as FX
    p.comment("v0.32: the stock's tail after our voices, measured, sets the limit")
    no = p.label("tno")
    done = p.label("tdone")
    p.e("R13 = PASS R9;", "P")
    p.ld(8, AFTER)
    p.ld(10, PREV_AFTER)
    p.st(PREV_AFTER, 8)
    p.e("R8 = R8 - R10;", "AFTER's move: the last stretch from our entry")
    p.jump("EQ", no)
    p.ld(10, OURS_END)
    p.ld(11, PREV_MARK)
    p.e("R10 = R10 - R11;", "our own time then")
    p.e("R8 = R8 - R10;", "the stock's tail")
    p.jump("LE", no)
    if chain is not None:
        # audit trial R (F42): less the second pass of the stereo slots it ran: TAIL is the tail without them. Before,
        # four slots made a tail over 0.6875 P, so the reading was not taken and LIMIT knew nothing of them
        chain.cost(p, 12, 11)                  # R12 = what the slots in use cost (the last block's: they end in our own code)
        p.iop(8, 8, "-", 12)
        p.e("R8 = PASS R8;")
        p.jump("LE", no)
    p.ld(12, FX.SPENT_LAST)
    p.iop(8, 8, "-", 12)                       # v1.17: and less the send effects: TAIL is the tail without them
    p.e("R8 = PASS R8;")
    p.jump("LE", no)
    p.lsh(10, 13, -1)                          # 0.7 P = P/2 + P/8 + P/16 (0.6875)
    p.lsh(11, 13, -3)
    p.iop(10, 10, "+", 11)
    p.lsh(11, 13, -4)
    p.iop(10, 10, "+", 11)
    p.e("COMP(R8, R10);")
    p.jump("GE", no)
    p.ld(10, TAIL)
    p.iop(8, 8, "MAX", 10)
    p.st(TAIL, 8)
    p.place(no)
    p.ld(8, TAIL)
    p.lsh(10, 8, -12)
    p.e("R8 = R8 - R10;", "eased by 1/4096 (about 3 s)")
    p.st(TAIL, 8)
    fx_expect(p)                               # R8 += the send effects that may run
    p.st(FX.TAILX, 8)
    p.ld(10, MARK)
    p.st(PREV_MARK, 10)
    p.e("R10 = R13 - R8;", "P - TAIL")
    p.lsh(11, 13, -3)
    p.e("R10 = R10 - R11;", "less P/8")
    p.lsh(11, 13, -2)
    p.e("COMP(R10, R11);")
    p.jump("GE", done)
    p.e("R10 = PASS R11;", "at least P/4")
    p.place(done)
    keep = p.label("tkeep")
    p.ld(8, LIMIT)
    p.e("COMP(R10, R8);")
    p.jump("GE", keep)
    p.st(LIMIT, 10)
    p.place(keep)
    if chain is not None:
        chain.limit(p, LIMIT, FX.TAILX)        # R13: P


def meter(p, dst: int) -> None:
    """v0.32, the load meter: DST = the DSP's load since the last call, in permille: 1000 -
    1000 x (idle cycles / cycles), idle_load's total against EMUCLK, held to 0..1000; 0 when no
    time passed (the runner's clock does not move) or more than 2^31 cycles (over two
    seconds). Emit only (the runner's model never builds the idle packet). Clobbers R8,
    R10-R13."""
    from .machines import _recip_inline
    if p.run:                                  # the model (dnfw.sampler.live's packets): no clock, 0
        p.iconst(8, 0)
        p.st(dst, 8)
        return
    p.comment("v0.32: the DSP's load since the last idle packet, permille")
    zero = p.label("mzero")
    done = p.label("mdone")
    p.e("R8 = EMUCLK;")
    p.ld(10, METER_NOW)
    p.st(METER_NOW, 8)
    p.e("R8 = R8 - R10;", "cycles since")
    p.jump("LE", zero)
    p.ld(11, IDLE_TOTAL)
    p.ld(10, METER_IDLE)
    p.st(METER_IDLE, 11)
    p.e("R11 = R11 - R10;", "idle cycles since")
    p.iconst(12, 0)
    p.float_(8, 8, 12)
    p.float_(11, 11, 12)
    _recip_inline(p, 10, 8, 13)                # F10 = 1 / cycles (clobbers R12, R13)
    p.fop(11, 11, "*", 10)                     # idle share
    p.fconst(12, 1000.0)
    p.fop(11, 11, "*", 12)
    p.fop(11, 12, "-", 11)                     # 1000 - 1000 x idle share
    p.fconst(12, 0.0)
    p.fop(11, 11, "MAX", 12)
    p.fconst(12, 1000.0)
    p.fop(11, 11, "MIN", 12)
    p.trunc(8, 11)
    p.st(dst, 8)
    p.jump("", done)
    p.place(zero)
    p.iconst(8, 0)
    p.st(dst, 8)
    p.place(done)


def end_mark(p) -> None:
    """v0.32: OURS_END = EMUCLK, as our voices finish (smp.asm's tail). Clobbers R8."""
    p.e("R8 = EMUCLK;", "v0.32: our voices are done")
    p.st(OURS_END, 8)


def perc_limit(p, smp_types, smp_state: int, smp_stride: int, on_word: int, trig_word: int,
               frame_type, special=None, special_at: int | None = None, smear=None) -> None:
    """v0.49, once a frame after entry(): RESERVE = the expected cost of every sample voice that
    is sounding (its state's ON word) or triggered this block (v0.91: struck this block, its last
    cost x 1.5, at least SMP_FLOOR; ringing on, x 1.25, at least SMP_IDLE_FLOOR), at most 3/4 of
    LIMIT; LIMIT_PERC = LIMIT - RESERVE.
    PERC's and the Monomachine's voices then give way first, and a sample voice (cheap) is not
    starved by them. A sample slot's new note clears its STRUCK bit. FRAME_TYPE(p, d, k2):
    Rd = slot t's machine type from the frame, Rk2 = 2 t. Clobbers R0-R14, I1, I4.
    SMEAR (2026-12-26) = (its type, slot 0's latched-frames word, slot 0's cost word, its floor on a struck block, its
    floor ringing on): its voices are held for as the samples' are, at their last cost x 1.25 (measured: steady to 6,400
    cycles from block to block, and a note over dense grains costs what the grains did)."""
    p.comment("v0.49: the sample voices' time held back from PERC's")
    if special is not None and hasattr(special, "begin"):
        special.begin(p)
    p.ld(3, trig_word)
    p.lsh(3, 3, -16)                           # R3: this block's note triggers, bit t
    p.ld(8, STRUCK)                            # a new note: no strikes
    # audit trial E (F33): a strike is forgiven, as PERC's are: all of them every 64 blocks (43 ms)
    p.ld(9, BLOCKS)
    p.iconst(10, FORGIVE - 1)
    p.iop(9, 9, "AND", 10)
    p.ifz(9, "EQ", lambda: p.iconst(8, 0))
    p.iop(9, 8, "AND", 3)
    p.e("R8 = R8 - R9;")
    if p.run:
        p.setR(8, p.r[8] - p.r[9])
    p.st(STRUCK, 8)
    p.iconst(0, 0)
    p.st(RESERVE, 0)

    def body():
        p.ld(9, RES_I)
        p.iconst(12, 1)
        p.e("R9 = R9 - R12;", "t")
        if p.run:
            p.setR(9, p.r[9] - 1)
        p.iop(10, 9, "+", 9)
        frame_type(p, 2, 10)                   # R2: slot t's machine type
        p.iconst(14, 0)
        for ty in smp_types:
            p.iconst(12, ty)
            p.if_(2, "EQ", 12, lambda: p.iconst(14, 1), kind="i")

        def smear_one():
            _ty, latched, costs, floor, idle = smear
            p.ld(9, RES_I)
            p.iconst(12, 1)
            p.iop(9, 9, "-", 12)
            p.lsh(12, 9, 7)                    # 128 bytes a mailbox
            p.iconst(11, latched)
            p.iop(12, 11, "+", 12)
            p.seti(4, 12)
            p.ldi(5, 0, 4, "sounding: the frames its note latched")
            p.iconst(10, 1)
            p.e("R10 = LSHIFT R10 BY R9;")
            if p.run:
                p.setR(10, 1 << (p.r[9] & 31))
            p.iop(10, 10, "AND", 3)            # struck this block
            p.iop(5, 5, "OR", 10)

            def hold():
                p.lsh(12, 9, 2)
                p.iconst(11, costs)
                p.iop(12, 11, "+", 12)
                p.seti(4, 12)
                p.ldi(13, 0, 4, "its last cost")
                p.lsh(12, 13, -2)
                p.iop(13, 13, "+", 12)
                p.iconst(12, idle)
                p.ifz(10, "NE", lambda: p.iconst(12, floor))
                p.iop(13, 13, "MAX", 12)
                p.iconst(12, SMR_WRAP_RES)      # audit trial AQ (F81): the stage's own time, not the samples' 250
                p.iop(13, 13, "+", 12)
                p.ld(8, RESERVE)
                p.iop(8, 8, "+", 13)
                p.st(RESERVE, 8)
            p.ifz(5, "NE", hold)
        if smear is not None:
            p.iconst(12, smear[0])
            p.if_(2, "EQ", 12, smear_one, kind="i")    # (R14 is 0 for it, and stays 0)

        def sample():
            p.ld(9, RES_I)
            p.iconst(12, 1)
            p.e("R9 = R9 - R12;")
            if p.run:
                p.setR(9, p.r[9] - 1)
            p.iconst(10, 1)
            p.e("R10 = LSHIFT R10 BY R9;")
            if p.run:
                p.setR(10, 1 << (p.r[9] & 31))
            p.iop(10, 10, "AND", 3)            # triggered this block
            p.lsh(12, 9, {128: 7}[smp_stride])
            p.iconst(11, smp_state)
            p.iop(12, 11, "+", 12)
            p.seti(4, 12)
            p.ldi(5, on_word, 4, "sounding")
            p.iop(5, 5, "OR", 10)
            if special is not None:            # audit trial X (F41): this slot's own figure, if it has one (a stereo voice)
                p.lsh(12, 9, 2)
                p.iconst(11, special_at)
                p.iop(12, 11, "+", 12)
                p.seti(4, 12)
                p.iconst(12, 0)
                p.sti(0, 4, 12)

            def expect():
                p.lsh(12, 9, 2)
                p.iconst(11, COST_SMP)
                p.iop(12, 11, "+", 12)
                p.seti(4, 12)
                p.ldi(13, 0, 4, "its last cost")

                def struck_now():               # its last cost says nothing of the new note
                    # audit proposal (F3): x 2.125, not x 1.5. A voice struck while it still rings runs
                    # the old note and the new one for a block (measured: 32,700 against 16,400 steady),
                    # so x 1.5 and the floor (30,000) fell short, and with PERC no longer left out for
                    # nothing the fourth voice of a chord ran out of frame
                    p.lsh(12, 13, 1)
                    p.lsh(13, 13, -3)
                    p.iop(13, 12, "+", 13)     # x 2.125
                    p.iconst(12, SMP_FLOOR)    # v0.91: a sample voice's floor

                def ringing():                  # v0.91: steady, so its last cost x 1.25
                    p.lsh(12, 13, -2)
                    p.iop(13, 13, "+", 12)
                    # audit proposal (F3): at most SMP_FLOOR. A voice struck while it still rang costs
                    # about twice its steady cost for that one block (the old note and the new one
                    # crossfading); x 1.25 of that held 163,554 for four voices the block after, when
                    # they were back to 20,000 each, and PERC was left out a second block
                    p.iconst(12, SMP_FLOOR)
                    p.iop(13, 13, "MIN", 12)
                    p.iconst(12, SMP_IDLE_FLOOR)
                p.ifz(10, "NE", struck_now, ringing)
                p.iop(13, 13, "MAX", 12)
                if special is not None:
                    special(p, RES_I)          # R10 (not 0: struck), R13 (the figure so far, may be replaced); keeps R3
                # audit trial AN (F77): and its guard and wrappers, which its cost word does not hold
                p.iconst(12, SMP_WRAP_RES)
                p.iop(13, 13, "+", 12)
                p.ld(8, RESERVE)
                p.iop(8, 8, "+", 13)
                p.st(RESERVE, 8)
            p.ifz(5, "NE", expect)
        p.ifz(14, "NE", sample)
    p.loop(RES_I, 16, body)
    p.ld(8, LIMIT)
    p.lsh(9, 8, -1)
    p.lsh(10, 8, -2)
    p.iop(9, 9, "+", 10)                       # 3/4 LIMIT
    p.ld(10, RESERVE)
    # audit trial AN (F77): the sample part's own entry, once, when a sample voice sounds or is struck
    p.iconst(11, SMP_ENTRY_RES)

    def entry_res():
        p.iop(10, 10, "+", 11)
        p.st(RESERVE, 10)
    p.ifz(10, "NE", entry_res)
    p.iop(10, 10, "MIN", 9)
    p.e("R8 = R8 - R10;")
    if p.run:
        p.setR(8, p.r[8] - p.r[10])
    p.st(LIMIT_PERC, 8)


OWED_LIFE = 8    # v1.03 (audit F24): blocks an owed note may wait (5 ms), then it is dropped as before v1.02

def worst_of(p, key_word, d: int, ireg: int, raw: bool = False, key_at: int | None = None) -> None:
    """v1.06 (audit F27, F29): Rd = the worst block of the machine in KEY_WORD's key (dnfw.perc.costs). Uses R12,
    R13 and I<IREG>: never I4 before the voice runs (the PERC slot loop's I4 is the track's record, which the voice
    reads; the first build of this used I4 there and the voices read the table's address as their record). The key is (frame type << 8) + PERC's TYPE knob: PERC (MACHINE_TYPE) is indexed by the knob, any
    other type at MNM_BASE + type; the index is clamped to the table, whose unused words hold FLOOR"""
    from . import costs as C
    from . import program as PP
    from ..waverider import dsp as D
    if key_at is None:
        p.ld(12, key_word)
    else:
        p.ldi(12, 0, key_at)                  # audit trial D: the key of the machine the slot still plays
    p.lsh(13, 12, -8)
    p.iconst(d, PP.MACHINE_TYPE)

    def perc():
        p.iconst(d, 0xFF)
        p.iop(12, 12, "AND", d)

    def other():
        p.iconst(d, C.MNM_BASE)
        p.iop(12, 13, "+", d)
    p.if_(13, "EQ", d, perc, other, kind="i")
    p.iconst(d, C.WORDS - 1)
    p.iop(12, 12, "MIN", d)
    p.lsh(12, 12, 2)
    p.iconst(d, D.WORST_DDR)
    p.iop(12, d, "+", 12)
    p.seti(ireg, 12)
    p.ldi(d, 0, ireg, "the machine's worst block")
    if not raw:
        p.iconst(12, C.LINES - 1)
        p.iop(d, d, "AND", 12)


def change_cost(p, d: int, key_at: int, ireg: int) -> None:
    """audit trial D (F32): Rd = what a machine change adds to the note's block: RESET_COST when the machine the slot
    leaves (the key at I<KEY_AT>) keeps delay lines, or nothing is known of it; else CHANGE_COST. Uses R12, R13"""
    from . import costs as C
    worst_of(p, None, d, ireg, raw=True, key_at=key_at)
    p.iconst(12, C.LINES)
    p.iop(12, d, "AND", 12)
    p.iconst(d, CHANGE_COST)
    p.ifz(12, "NE", lambda: p.iconst(d, RESET_COST))


def around(p, t_word: int, cost: int, buffers: int, voice, rests: int | None = None,
           rest_blocks: int = 0, strikes: int | None = None, steal_at: int = 1,
           limit: int = LIMIT, struck: int | None = None, stop=None, floor: int = FLOOR,
           lasts: int | None = None, trig: int | None = None, idle_floor: int | None = None,
           keys: int | None = None, peaks: int | None = None, key_word: int | None = None,
           owed: int | None = None, owed_ages: int | None = None, frame_trig: int | None = None,
           special_at: int | None = None, owed_keys: int | None = None, owed_key=None, grow: int = 1) -> None:
    """
    GROW (2026-12-26, SMEAR): the margin over the slot's last cost, 1 / 2^GROW of it: a half, as ever, unless given.

    audit trial AA (F51): OWED_KEYS given (with OWED_KEY(), which leaves the slot's machine key in R8 from the slot in
    R9), a note owed also keeps the machine it was owed on, at OWED_KEYS[t]; PERC's entry drops it if the track's
    machine is another by the next block. Before, one owed bit carried no machine, so a sample note left out and the
    track turned into PERC (or PERC into a Monomachine or sample machine) struck the new machine: a note nobody played.

    v1.02 (audit F21): OWED given (with TRIG, the block's effective trigger word), a voice left out on a block
    its trigger is set keeps the note owed: OWED's bit 16 + t is set, and the next block's TRIG has it again
    (perc.program builds TRIG = the frame's trigger word | OWED at PERC's entry, then clears OWED). Before, the
    trigger was in that one frame only, so a note whose strike block was left out never sounded.

    A call with `keys` must also give `rests` or `struck` (audit pass 5): the skip path leaves I5 on the cost
    word only through those; with neither it would ease KEYS[t] in place of the cost. No call does that today.
    VOICE() if it fits, else the slot's buffer zeroed and the skip counted. T_WORD:
    the scratch word holding the slot; COST: the slots' cost words; BUFFERS: the track
    buffers' pointers (0x254a60). v0.36: RESTS (the slots' rest counters) given, a voice
    left out (with STRIKES, the slots' strike counters: left out STEAL_AT times in one note) is stolen: its counter set to REST_BLOCKS, so it rests (silent, free) until
    its next note, as a synth steals its oldest voice. Before, it was tried again the next
    block and, with time short, flickered in and out (DDRW's four-note chord: one block
    two voices, the next one). v0.49: LIMIT the limit word (PERC's: LIMIT_PERC); STRUCK and
    STOP (a sample voice): left out a second time in one note (STRUCK's bit t set by the
    first), STOP() ends the voice until its next note, instead of a crunchy flicker. v0.91: LASTS
    (with STRIKES) the slots' last samples, then AT and RUN: a block the voice runs keeps its last
    sample and counts the run, FORGIVE in a row clearing its strikes; a block left out fades from
    the last sample when the voice ran the block before. v0.94: TRIG (with LASTS) the block's trigger word: a
    voice that runs after a block it did not run, its note not struck this block, fades in over this block
    ((j + 1) / 32), so a left-out block is a dip, not a fade out then a step back in (RIFT v0.53's YT-1)."""
    skip = p.label("gskip")
    done = p.label("gdone")
    p.e("R8 = EMUCLK;")
    p.st(START, 8)
    p.ld(9, MARK0)
    p.e("R8 = R8 - R9;", "how far into the frame")
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(10, cost)
    p.iop(9, 10, "+", 9)
    p.seti(5, 9)
    p.ldi(9, 0, 5, "this slot's last cost")
    p.lsh(10, 9, -grow)
    p.iop(9, 9, "+", 10)                       # x 1.5 (GROW 1)
    p.iconst(10, floor)                        # v0.91: FLOOR, or a sample voice's SMP_FLOOR
    if idle_floor is not None and trig is not None:
        # audit proposal (docs/qa/STABILITY-AUDIT.md, F3): a voice whose note is not struck this block
        # (bit 16 + t of TRIG clear) is expected at its last cost x 1.5, at least IDLE_FLOOR, not FLOOR:
        # FLOOR stands for a note that may bring another machine, and only a note can
        p.ld(11, trig)
        p.lsh(11, 11, -16)
        p.ld(12, t_word)
        p.iconst(13, 1)
        p.e("R13 = LSHIFT R13 BY R12;")
        if p.run:
            p.setR(13, 1 << (p.r[12] & 31))
        p.iop(11, 11, "AND", 13)
        if keys is not None:
            # audit proposal (F3): and a struck voice whose machine is the one it last ran (KEYS[t] is
            # KEY_WORD's key: the frame's machine type and PERC's TYPE) is expected at the most that
            # machine has cost in this slot (PEAKS[t]) x 1.25, at least IDLE_FLOOR. Only a note that
            # brings another machine keeps FLOOR: nothing is known of its cost
            def struck_floor():
                # v1.06 (audit F27, F29): never under the machine's worst block (dnfw.perc.costs), x 1.25, and
                # never under the most it has cost in this slot when the slot last ran this machine. Before, a
                # machine the slot had not run was expected at FLOOR (60,000: with six samples ringing that
                # never fitted, F29), and a peak learned from a block that rendered no chunk let the next
                # block run 32,000 cycles past LIMIT (F27)
                worst_of(p, key_word, 10, 5)       # I5: set to KEYS[t] next
                p.ld(12, t_word)
                p.lsh(12, 12, 2)
                p.iconst(13, keys)
                p.iop(12, 13, "+", 12)
                p.seti(5, 12)
                p.ldi(13, 0, 5, "the machine it last ran")
                p.ld(12, key_word)

                def same():
                    p.ldi(10, (peaks - keys) // 4, 5, "audit trial B (F31): its highest cost here, seeded at the worst block")
                    p.lsh(13, 10, -2)
                    p.iop(10, 10, "+", 13)     # x 1.25
                    p.ldi(13, RECS_OFF // 4, 5, "audit trial B (F31): never under what it has itself cost here")
                    p.iop(10, 10, "MAX", 13)

                def other():
                    # another machine: this block also resets the voice (change_cost)
                    change_cost(p, 11, 5, 5)   # I5 is KEYS[t]: the machine it leaves
                    worst_of(p, key_word, 10, 5)
                    p.lsh(13, 10, -2)
                    p.iop(10, 10, "+", 13)     # x 1.25
                    p.iop(10, 10, "+", 11)

                def pending():
                    # audit F29: a machine change left out before: KEYS[t] holds the key with PENDING set and
                    # PEAKS[t] that expectation, eased by a quarter each block left out, so the voice starts
                    # after a few blocks instead of never (with six samples ringing the full figure never fits)
                    p.ldi(10, (peaks - keys) // 4, 5, "the change's expectation, eased")

                def not_same():
                    p.iconst(10, PENDING)
                    p.iop(12, 12, "OR", 10)
                    p.ldi(13, 0, 5)            # the stored key again (R13 was compared)
                    p.if_(12, "EQ", 13, pending, other, kind="i")   # I5: KEYS[t] no longer needed
                p.if_(12, "EQ", 13, same, not_same, kind="i")
                p.iconst(13, idle_floor)
                p.iop(10, 10, "MAX", 13)
            struck_floor()
        else:
            p.ifz(11, "EQ", lambda: p.iconst(10, idle_floor))
    p.iop(9, 9, "MAX", 10)
    if special_at is not None:
        assert struck is not None              # the skip path sets I5 on the cost word again
        p.comment("audit trial X (F41): a stereo voice: what perc_limit expects of it (dnfw.sampler.stereo.EXPECT)")
        p.ld(10, t_word)
        p.lsh(10, 10, 2)
        p.iconst(11, special_at)
        p.iop(10, 11, "+", 10)
        p.seti(5, 10)
        p.ldi(10, 0, 5)
        p.ifz(10, "NE", lambda: p.ipass(9, 10))
    p.iop(8, 8, "+", 9)
    p.ld(10, limit)
    p.e("COMP(R8, R10);")
    p.jump("GT", skip)
    voice()
    p.e("R8 = EMUCLK;")
    p.ld(9, START)
    p.e("R8 = R8 - R9;", "what the voice cost")
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(10, cost)
    p.iop(9, 10, "+", 9)
    p.seti(5, 9)
    p.sti(0, 5, 8)
    if keys is not None:
        p.comment("audit proposal (F3): the slot's machine and the most it has cost here")
        p.ld(12, t_word)
        p.lsh(12, 12, 2)
        p.iconst(13, keys)
        p.iop(12, 13, "+", 12)
        p.seti(5, 12)
        p.ldi(13, 0, 5)
        p.ld(12, key_word)
        p.sti(0, 5, 12)
        p.ldi(10, (peaks - keys) // 4, 5)
        # v0.99 (audit F19): the peak falls by 1/1024 a block the voice runs (half in about 0.5 s), so a knob
        # swept to its costly end and back, one block an interrupt landed in, or a reload with the same machine
        # does not keep the slot's reserve up for the rest of the session
        p.lsh(11, 10, -10)
        p.iop(10, 10, "-", 11)
        p.iop(10, 10, "MAX", 8)
        # another machine: nothing known yet (this block's cost holds the voice's reset, not the machine's).
        # v1.05 (audit F27): the peak started at FLOOR, not 0. From 0 it was learned on the slot's next
        # block, which for a Machinedrum or Monomachine voice is always a block that renders no chunk
        # (about a tenth of the machine's cost), so the block after that was admitted on IDLE_FLOOR and
        # ran up to 32,000 cycles past LIMIT after every load or machine change. From FLOOR it falls to
        # the machine's real level at 1/1024 a block (about half a second)
        # v1.06 (audit F27): another machine: its peak starts at the machine's worst block (dnfw.perc.costs),
        # not FLOOR, and this block (the voice's reset) is not learned from
        p.ldi(9, RECS_OFF // 4, 5)                  # audit trial B: the slot's own record, falling by 1/64 a block it runs
        p.lsh(11, 9, -6)
        p.iop(9, 9, "-", 11)
        p.iop(9, 9, "MAX", 8)
        p.if_(12, "NE", 13, lambda: p.iconst(9, 0), kind="i")     # another machine: nothing known of it yet
        p.sti(RECS_OFF // 4, 5, 9)
        def changed():                              # I4: the voice has run; I5 is KEYS[t]
            worst_of(p, key_word, 10, 4)
            # audit trial D (F32): nor does the cost word keep the reset (x 1.5, it shut the note out for the next
            # three blocks, and the third strike stole it)
            p.ld(9, t_word)
            p.lsh(9, 9, 2)
            p.iconst(11, cost)
            p.iop(9, 11, "+", 9)
            p.seti(4, 9)
            p.lsh(9, 10, -1)
            p.sti(0, 4, 9)
        p.if_(12, "NE", 13, changed, kind="i")
        p.sti((peaks - keys) // 4, 5, 10)
    if lasts is not None and strikes is not None:
        if trig is not None:
            _fade_in(p, t_word, buffers, lasts, trig)
        _keep_last(p, t_word, buffers, strikes, lasts)
    p.jump("", done)
    p.place(skip)
    p.comment("no time left in this frame: the voice is silent this block (its state kept),")
    p.comment("and its expected cost eased by a quarter, so it is tried again")
    if owed is not None and trig is not None:
        assert owed_ages is not None and frame_trig is not None
        assert (owed_keys is None) == (owed_key is None)
        p.comment("v1.02 (audit F21): a note struck this block and left out is owed to the next")
        p.ld(9, t_word)
        p.iconst(10, 1 << 16)
        p.e("R10 = LSHIFT R10 BY R9;")
        if p.run:
            p.setR(10, (1 << 16) << (p.r[9] & 31) & 0xFFFFFFFF)
        p.ld(8, trig)
        p.iop(11, 8, "AND", 10)

        def owe():
            # v1.03 (audit F24): an owed note lives OWED_LIFE blocks after its own, then is dropped as before
            # v1.02 (its age, per slot, at OWED_AGES: 1 on the frame's own trigger, one more each block owed)
            p.iconst(9, owed_ages)
            p.ld(8, t_word)
            p.lsh(8, 8, 2)
            p.iop(9, 9, "+", 8)
            p.seti(4, 9)
            p.ldi(9, 0, 4)                       # the slot's age so far
            p.iconst(8, 1)
            p.iop(9, 9, "+", 8)                  # one block more
            p.ld(8, frame_trig)
            p.iop(8, 8, "AND", 10)

            def fresh():
                p.iconst(9, 1)                   # the frame's own trigger: a new note, age 1
            p.ifz(8, "NE", fresh)
            p.iconst(8, OWED_LIFE + 1)
            p.iop(8, 9, "-", 8)

            def keep():
                p.sti(0, 4, 9)
                p.ld(8, owed)
                p.iop(8, 8, "OR", 10)
                p.st(owed, 8)
                if owed_keys is not None:      # audit trial AA (F51): and the machine it is owed on
                    p.ld(9, t_word)
                    owed_key()
                    p.ld(9, t_word)
                    p.lsh(9, 9, 2)
                    p.iconst(10, owed_keys)
                    p.iop(9, 10, "+", 9)
                    p.seti(4, 9)
                    p.sti(0, 4, 8)

            def drop():
                p.iconst(9, 0)
                p.sti(0, 4, 9)
            p.ifz(8, "LT", keep, drop)
        p.ifz(11, "NE", owe)
    if keys is not None:
        # v0.99 (audit F19, measured 2026-12-12): the slot's peak eases by a quarter too. A voice left out does
        # not run, so the 1/1024 fall above never came: a peak forced to 200,000 kept all six slots out for
        # 1,560 blocks (every block of the run), each new note stolen again at its first block
        p.ld(9, t_word)
        p.lsh(9, 9, 2)
        p.iconst(10, keys)
        p.iop(9, 10, "+", 9)
        p.seti(4, 9)
        # v1.06 (audit F29): a machine change left out: KEYS[t] keeps the new key with PENDING set, and PEAKS[t]
        # the change's expectation (worst x 1.25 + RESET_COST), which the ease below brings down block by block.
        # The run path still sees another machine (PENDING makes the key differ): its peak starts at the worst
        # block and the reset block is not learned from
        p.ldi(11, 0, 4)
        p.ld(12, key_word)
        p.iconst(13, PENDING)
        p.iop(12, 12, "OR", 13)

        def seed():
            change_cost(p, 11, 4, 5)           # before KEYS[t] is written: the machine it leaves
            p.ld(12, key_word)
            p.iconst(13, PENDING)
            p.iop(12, 12, "OR", 13)
            p.sti(0, 4, 12)
            worst_of(p, key_word, 10, 5)
            p.lsh(13, 10, -2)
            p.iop(10, 10, "+", 13)
            p.iop(10, 10, "+", 11)
            p.sti((peaks - keys) // 4, 4, 10)
        p.ld(13, key_word)
        p.if_(11, "NE", 12, lambda: p.if_(11, "NE", 13, seed, kind="i"), kind="i")
        p.ldi(10, (peaks - keys) // 4, 4)
        p.lsh(9, 10, -2)
        p.iop(10, 10, "-", 9)
        p.sti((peaks - keys) // 4, 4, 10)
        p.ldi(10, RECS_OFF // 4, 4)                 # audit trial B: the record by 1/64 a block left out
        p.lsh(9, 10, -6)
        p.iop(10, 10, "-", 9)
        p.sti(RECS_OFF // 4, 4, 10)
    if rests is not None:
        def steal():
            p.ld(9, t_word)
            p.lsh(9, 9, 2)
            p.iconst(10, rests)
            p.iop(9, 10, "+", 9)
            p.seti(4, 9)
            p.iconst(9, rest_blocks)
            p.sti(0, 4, 9)
        if strikes is None:
            p.comment("v0.36: stolen: it rests until its next note")
            steal()
        else:
            p.comment("v0.36: a strike; at STEAL_AT strikes in one note, stolen: it rests until its next note")
            p.ld(9, t_word)
            p.lsh(9, 9, 2)
            p.iconst(10, strikes)
            p.iop(9, 10, "+", 9)
            p.seti(4, 9)
            p.ldi(9, 0, 4)
            p.iconst(10, 1)
            p.iop(9, 10, "+", 9)
            p.sti(0, 4, 9)
            p.iconst(10, steal_at)
            p.if_(9, "GE", 10, steal, kind="i")
        p.ld(9, t_word)                        # I5 again: the slot's cost word
        p.lsh(9, 9, 2)
        p.iconst(10, cost)
        p.iop(9, 10, "+", 9)
        p.seti(5, 9)
    if struck is not None:
        p.comment("v0.49: a sample voice left out a second time in this note stops until its next")
        p.ld(9, t_word)
        p.iconst(10, 1)
        p.e("R10 = LSHIFT R10 BY R9;")
        if p.run:
            p.setR(10, 1 << (p.r[9] & 31))
        p.ld(8, struck)
        p.iop(11, 8, "AND", 10)
        p.ifz(11, "NE", stop, lambda: (p.iop(8, 8, "OR", 10), p.st(struck, 8)))
        p.ld(9, t_word)                        # I5 again: the slot's cost word
        p.lsh(9, 9, 2)
        p.iconst(10, cost)
        p.iop(9, 10, "+", 9)
        p.seti(5, 9)
    p.ldi(9, 0, 5)                             # I5: the slot's cost word, still
    p.lsh(10, 9, -2)
    p.e("R9 = R9 - R10;")
    p.sti(0, 5, 9)
    p.ld(8, SKIPS)
    p.iconst(9, 1)
    p.iop(8, 8, "+", 9)
    p.st(SKIPS, 8)
    p.ld(9, t_word)                            # v0.30: and which slot, for the page's CPU flag
    p.iconst(10, 1)
    p.e("R10 = LSHIFT R10 BY R9;")
    if p.run:
        p.setR(10, 1 << (p.r[9] & 31))
    p.ld(8, SKIPMASK)
    p.iop(8, 8, "OR", 10)
    p.st(SKIPMASK, 8)
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(10, buffers)
    p.iop(9, 10, "+", 9)
    p.seti(5, 9)
    p.ldi(9, 0, 5)
    # I4, not I5: I5 is the DT2 decimator's, used only pre-modified (its L5 may be a
    # circular length on the unit, which a post-modify would wrap into stock memory)
    p.seti(4, 9, "the slot's buffer")
    if lasts is not None and strikes is not None:
        _fade(p, t_word, lasts)
    else:
        p.iconst(8, 0)
        p.loop(COUNT, 8, lambda: [p.stpost(4, 8) for _ in range(4)])
    p.place(done)


def _fade_in(p, t_word: int, buffers: int, lasts: int, trig: int) -> None:
    """v0.94 (RIFT v0.53, YT-1): a block the voice ran after a block it did not (AT[t] + 1 != BLOCKS), its
    note not struck this block (bit 16 + t of TRIG clear): its buffer fades in, sample j x (j + 1) / 32, so
    it comes back from the fade out's 0 without a step. A note struck this block keeps its attack as it is.
    Read before _keep_last moves AT. Clobbers R8-R13, I4, I5."""
    p.comment("v0.94: back after a left-out block, not struck now: a fade in over this block")
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(10, lasts + AT_OFF)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.ldi(8, 0, 5, "the block it last ran")
    p.iconst(12, 1)
    p.iop(8, 8, "+", 12)
    p.ld(11, BLOCKS)
    p.iconst(10, 0)
    p.if_(8, "NE", 11, lambda: p.iconst(10, 1), kind="i")      # a gap
    p.ld(11, trig)
    p.lsh(11, 11, -16)
    p.ld(12, t_word)
    p.iconst(13, 1)
    p.e("R13 = LSHIFT R13 BY R12;")
    if p.run:
        p.setR(13, 1 << (p.r[12] & 31))
    p.iop(11, 11, "AND", 13)
    p.ifz(11, "NE", lambda: p.iconst(10, 0))                    # struck now: its attack as it is

    def fade():
        p.ld(9, t_word)
        p.lsh(9, 9, 2)
        p.iconst(10, buffers)
        p.iop(10, 10, "+", 9)
        p.seti(5, 10)
        p.ldi(11, 0, 5)
        p.seti(4, 11, "the slot's buffer")
        p.fconst(12, 1.0 / 32.0)
        p.fpass(9, 12, "(j + 1) / 32")

        def one():
            p.ldi(8, 0, 4)
            p.e("F8 = F8 * F9;")
            p.e("F9 = F9 + F12;")
            p.stpost(4, 8)
        p.loop(COUNT, 8, lambda: [one() for _ in range(4)], one=13)
    p.ifz(10, "NE", fade)


def _keep_last(p, t_word: int, buffers: int, strikes: int, lasts: int) -> None:
    """v0.91, a block the voice ran: LASTS[t] its buffer's last sample, AT[t] this block, RUN[t] one
    more (1 after a gap); FORGIVE in a row clear its strikes. Clobbers R8-R13, I5."""
    p.comment("v0.91: the voice's last sample, for a fade if it is left out later; its run in a row")
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(10, buffers)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.ldi(11, 0, 5)                            # the slot's buffer
    p.seti(5, 11)
    p.ldi(8, 31, 5, "its last sample")
    p.iconst(10, lasts)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.sti(0, 5, 8)
    p.ld(11, BLOCKS)                           # now
    p.iconst(10, lasts + AT_OFF)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.ldi(8, 0, 5)                             # the block it last ran
    p.sti(0, 5, 11)
    p.iconst(12, 1)
    p.iop(8, 8, "+", 12)
    p.iconst(10, lasts + RUN_OFF)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.ldi(13, 0, 5)
    p.iop(13, 13, "+", 12)                     # in a row: one more
    p.if_(8, "NE", 11, lambda: p.iconst(13, 1), kind="i")   # after a gap: the first
    p.sti(0, 5, 13)

    def clear():
        p.iconst(10, strikes)
        p.iop(10, 10, "+", 9)
        p.seti(5, 10)
        p.iconst(8, 0)
        p.sti(0, 5, 8)
    p.iconst(12, FORGIVE)
    p.if_(13, "GE", 12, clear, kind="i")


def _fade(p, t_word: int, lasts: int) -> None:
    """v0.91, a block left out, I4 the slot's buffer: a ramp from LASTS[t] to 0 over the block when
    the voice ran the block before (AT[t] + 1 = BLOCKS), else zeros; LASTS[t] then 0 (a second block
    left out is silent). A last sample not finite, or 2 or more in size, starts from 0. Clobbers
    R8-R12, I5."""
    p.comment("v0.91: a fade from the voice's last sample to 0 over this block")
    p.ld(9, t_word)
    p.lsh(9, 9, 2)
    p.iconst(12, lasts)
    p.iop(9, 12, "+", 9)
    p.seti(5, 9)
    p.ldi(8, 0, 5, "its last sample")
    p.iconst(12, 0)
    p.sti(0, 5, 12)                            # once
    p.iconst(10, AT_OFF)
    p.iop(10, 10, "+", 9)
    p.seti(5, 10)
    p.ldi(10, 0, 5, "the block it last ran")
    p.iconst(12, 1)
    p.iop(10, 10, "+", 12)
    p.ld(11, BLOCKS)
    p.if_(10, "NE", 11, lambda: p.iconst(8, 0), kind="i")
    p.iconst(12, 0x7FFFFFFF)
    p.e("R9 = R8 AND R12;")
    p.iconst(12, 0x40000000)
    p.e("COMP(R9, R12);", "|x| >= 2, inf or NaN: from 0")
    p.e("IF GE R8 = R8 XOR R8;")
    p.fconst(12, 1.0 / 32.0)
    p.e("F9 = F8 * F12;", "a 32nd a sample")
    p.loop(COUNT, 8, lambda: [(p.e("F8 = F8 - F9;"), p.stpost(4, 8)) for _ in range(4)])
