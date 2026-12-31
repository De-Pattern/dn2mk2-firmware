"""PERC's whole DSP program: the type-5 loop (in Waverider's former place), one voice a
slot, the machines (dnfw.perc.machines), written once for both backends (dnfw.perc.dsl).

`voice(p, L, t)` is one slot's block -- what run mode executes as the model, and what the
SHARC runner holds the assembled code to. `program(L, ...)` adds the loop around it: the
register save the per-track chain expects (PING's tail restores it), the 16 slots, and the
jump on to RESONATOR's entry.
"""

from __future__ import annotations

import math

from ..waverider import frame as FR
from . import machines as M
from .dsl import Prog
from ..md import voice as MDV
from ..md import core as MDK

MD_LEVEL = 1.4                            # the Machinedrum's full scale on a DN2 track: v0.22 +6 dB (0.7 in v0.17..v0.21),
                                          # its default hits as loud as WaveTone's and FM Tone's default notes

SAVE = 0x2DDE00                          # the save area PING's tail restores from
SAVE_REGS = [f"R{k}" for k in range(16)] + ["I0", "I1", "I2", "I3", "I4", "I5", "I12",
                                            "M0", "M1", "M2", "M3", "M4"]
NOTE_CELLS = 0x254B14
TRIG_WORD = 0x25C4AC
BUFFERS = 0x254A60
RECORDS, RECORD_STRIDE = 0x2554B8, 0x234
MACHINE_TYPE = 5
# v0.26: the Monomachine's synth machines (docs/mnm.md), each its own machine type, in PERC's
# voice: type -> index in dnfw.mnm.machines.MACHINES
from ..mnm import machines as _mnm_types   # noqa: E402
MNM_TYPES = {t: k for k, t in enumerate(_mnm_types.TYPES)}   # 6, 7 (CZ's and RESONATOR's until v0.25), 14..
MNM_LEVEL = 0.25                         # a Monomachine machine's full scale on a DN2 track
# v0.27: each machine's own (owner: MNM-1 was quiet). 0.25 put SID's default sound at a peak
# of 0.046 on its track's buffer, DPRO Wave's 0.022, DDRW's 0.26, DENS's 0.13, VO-6's 0.015,
# where the Machinedrum machines peak at 1.0..1.4 (the model, 2026-10-27); each now peaks
# about 1.0 at its defaults. MODULES order (SID, WAVE, DDRW, DENS, VO-6).
MNM_LEVELS = (5.4, 11.5, 0.95, 2.0, 16.5)
# v0.26: the DSP's room for the Monomachine voices. They never go quiet (as on the
# Monomachine, a voice plays until the next note), and one costs as much as two to ten of
# the Machinedrum's, so each block they are rendered in track order while their cost (the
# instructions a DN2 block takes, measured in the model at the most each can take,
# test_perc_live) fits MNM_BUDGET; a track past it plays silence that block. About half of
# what the SHARC has free beside the stock engines (docs/sharc-load.md: ~250,000 cycles).
MNM_COST = {"SID 6581": 60_000, "DPRO-WAVE": 34_000, "DPRO-DDRW": 78_000, "DPRO-DENS": 70_000,
            "VO-6": 75_000,
            # v0.59: FM+ (the model's steps a DN2 block: STAT ~8,100, PAR ~12,100, DYN ~8,200)
            "FM+STAT": 30_000, "FM+PAR": 40_000, "FM+DYN": 30_000}
# v0.36: no longer the limit (the owner and misterairplane: two voices at most on a Monomachine
# track). 150,000 fitted 2 SID / VO-6 / DENS and 1 DDRW whatever the DSP's real time; it came
# before the frame guard (v0.27), which measures the frame and leaves out (v0.36: steals) the
# oldest voices that do not fit. Kept as a ceiling far above what sixteen voices can reach.
MNM_BUDGET = 1_000_000
# v0.29: which Monomachine voices get the budget: the newest first (the owner, 2026-10-28:
# with the DN2's dynamic voice allocation each note lands on a new voice; the older ones,
# which never go quiet, kept the budget in slot order, so most new notes were silent --
# CZ's v0.10 bug again, docs/cz.md). At PERC's entry every slot gets a key, its age in
# blocks (0 the block it is triggered) times 16 plus the slot, or NONE for a slot not on a
# Monomachine machine; a voice plays if the costs of the voices with smaller keys, and its
# own, fit the budget. In the Monomachine scratch's free tail (dnfw.mnm.core uses < 4 KB).
MNM_KEYS_OFF, MNM_COSTS_OFF = 0x3000, 0x3040
# v0.29: and every voice of ours (PERC, the Monomachine's, the sample machines') is rendered
# newest first: the owner's PERC test (TRX-CY, dynamic allocation) heard voices 1-8 and
# then silence -- the ringing older voices took the frame in slot order and the guard
# skipped every newer one. ORDER: the slots by key, the newest first (the ones not ours
# last); PERC's loop and the sample machines' loop walk it (their own index words).
ORDER_OFF, RANK_U, RANK_N, PERC_I, SMP_I = 0x3080, 0x30C0, 0x30C4, 0x30C8, 0x30CC
# v0.29: a Monomachine voice rests once its sound has died away after the AMP envelope (the
# owner: two Monomachine tracks sounding, a third stayed silent -- the budget held by voices
# whose notes had ended long before). At PERC's entry a type-5 track's buffer still holds
# its last block as the chain left it, after AMP (measured in the runner); QUIET_BLOCKS
# blocks under QUIET_LEVEL there, no note, and the voice rests: no cost, silent, until its
# next note. QUIET counts each slot's blocks at RESTS_OFF.
RESTS_OFF = 0x3100
# v0.36: the frame guard's strikes against each slot since its note: a voice left out a second
# time in one note is stolen (rests until its next note); once is a one-block gap (a note's
# first blocks cost the most: DDRW's chord lost three of its four voices to the attack alone)
STRIKES_OFF = 0x3140
# v0.91 (a tester's report, QA's items 3 and 4): the third strike, not the second, and only within
# FORGIVE blocks run in a row (perc.guard); each block left out fades from the voice's last sample
STEAL_STRIKES = 3
GKEYS_OFF, GPEAKS_OFF, GKEY_NOW_OFF = 0x3240, 0x3280, 0x32C0   # audit proposal (F3): each slot's machine key and its
#                                              highest cost with it (perc.guard.around's KEYS, PEAKS), and this slot's key now
OWED_AGES_OFF = 0x32E0                       # v1.03 (audit F24): each slot's owed note's age (16 words, ..+0x3320)
# v1.14 (kittito's 0.648-t3, shared): a sample voice's hold on its quiet count, a word a slot (..+0x3400): 1 when its
# own last block (before the chain) peaked under dnfw.sampler.program.QUIET_PRE, written by the sample machines every
# block, 0 for every other slot. So the count grows only while the voice itself sounds and its chain (its AMP) has
# silenced it: a sample's own silent stretch (a gap in a loop, leading silence) never rests it
GATE_OFF = 0x33C0
HELD = 0x200B9004                            # the park's mask (park.asm, F48): bit t = slot t's note is held
OWED_KEYS_OFF = 0x3380                       # audit trial AA (F51): each slot's owed note's machine (16 words, ..+0x33C0)
TRIG_EFF_OFF, OWED_OFF = 0x32D0, 0x32D4      # v1.02 (audit F21): this block's trigger word | the notes owed, and
#                                              the notes left out on their strike block (bit 16 + t), owed to the next
LASTS_OFF = 0x3180                          # perc.guard's LASTS, AT (+0x40), RUN (+0x80): 0x3180..0x3240
MNM_QUIET_LEVEL = 2.0 ** -16                # -96 dB: an AMP envelope's tail and a filter's are under it
MNM_QUIET_BLOCKS = 64                      # 43 ms
# audit F62 (trial AI): a note that has not yet sounded rests only after MNM_PRE_BLOCKS blocks (85 ms) under the
# level (VO-6's later consonants begin 41 to 68 blocks after the strike): the strike sets the count to
# MNM_QUIET_BLOCKS - MNM_PRE_BLOCKS, and a loud block puts it at 0
MNM_PRE_BLOCKS = 128
MNM_SCRATCH = 0x200A4000                   # dsp.MNM_SCRATCH_L2 (v0.32: L2; test_waverider_dsp holds them equal)
# 2026-12-19 (audit pass 19): the voice order's words (KEYS, COSTS, ORDER, RANK_U, RANK_N, PERC_I, SMP_I: 0xd0 bytes)
# in L1, in the zero-loaded room after the shared tail's code (dsp.ORD_DM), not the Monomachine scratch in L2: about
# 450 L2 accesses a block on every kit (mnm_ages' sort reads all 16 keys for each slot). ORD_L1 = False: back in L2
ORD_L1 = True
ORD_DM = 0x2E0600                          # dsp.ORD_DM: 0x2e0600..0x2e06d0
ORD_FIRST, ORD_END = MNM_KEYS_OFF, SMP_I + 4


def ordw(L, off: int) -> int:
    """the address of the voice order's word at Monomachine-scratch offset OFF (MNM_KEYS_OFF..SMP_I)"""
    assert ORD_FIRST <= off < ORD_END
    return ORD_DM + off - ORD_FIRST if ORD_L1 else L.md.mnm.scratch + off


ORDER = (ORD_DM + ORDER_OFF - ORD_FIRST) if ORD_L1 else MNM_SCRATCH + ORDER_OFF
SMP_I_ADDR = (ORD_DM + SMP_I - ORD_FIRST) if ORD_L1 else MNM_SCRATCH + SMP_I
MNM_AGE_TOP = (1 << 26) - 1
MNM_NONE = 0x7FFFFFF0
SEED = 0x2545F491
OFF_LEVEL = 0.0002


def t146(p: Prog, d: int, t: int) -> None:
    """Rd = 146 Rt. Clobbers R12, R13."""
    p.lsh(12, t, 7)
    p.lsh(13, t, 4)
    p.iop(12, 12, "+", 13)
    p.lsh(13, t, 1)
    p.iop(d, 12, "+", 13)


# v0.96 (Q-D-5): SETTINGS > SYSTEM > MASTER TUNE reaches the DSP as the frame's word at 2648 (track 0's entry
# of the a3@(2648) array), in tenths of a hertz: 440.0 = 4400 (measured in the ColdFire emulator: 439.9 = 4399,
# 439.7 = 4397; stock's unpack turns it into a float 440.0 in every track record). 0, as in the runner's frames,
# leaves the pitch alone.
MASTER_TUNE_WORD = M.FRAME + 2648        # its low half (the offset is a multiple of 4)
MASTER_TUNE_REF = 4400
MASTER_TUNE_RANGE = (3800, 5000)         # clamped to 380..500 Hz (+-2.6 semitones): the series below stays exact
_LN_TERMS = 12


def master_tune_semitones(w: int) -> float:
    """The offset MASTER_TUNE adds, in semitones (the model's reference for the gate step)"""
    if not w:
        return 0.0
    w = max(MASTER_TUNE_RANGE[0], min(MASTER_TUNE_RANGE[1], w))
    return 12.0 * math.log2(w / MASTER_TUNE_REF)


def master_tune(p: Prog, d: int) -> None:
    """Fd += 12 log2(w / 4400), w the master tune word (nothing when it is 0). ln(1 + x), x = (w - 4400)/4400 in
    [-0.137, 0.137], by its series to x^12 (the next term is under 1e-11). Clobbers R10..R13."""
    p.ld(10, MASTER_TUNE_WORD)
    p.iconst(12, 0xFFFF)
    p.iop(10, 10, "AND", 12)

    def apply():
        p.iconst(12, MASTER_TUNE_RANGE[0])
        p.iop(10, 10, "MAX", 12)
        p.iconst(12, MASTER_TUNE_RANGE[1])
        p.iop(10, 10, "MIN", 12)
        p.iconst(12, MASTER_TUNE_REF)
        p.iop(10, 10, "-", 12)
        p.iconst(13, 0)
        p.float_(10, 10, 13)                       # w - 4400, exact
        p.fconst(12, 1.0 / MASTER_TUNE_REF)
        p.fop(10, 10, "*", 12)                     # x
        k = _LN_TERMS
        p.fconst(11, (-1) ** (k + 1) / k)
        for k in range(_LN_TERMS - 1, 0, -1):      # Horner: s = c_k + x s
            p.fop(11, 11, "*", 10)
            p.fconst(12, (-1) ** (k + 1) / k)
            p.fop(11, 11, "+", 12)
        p.fop(11, 11, "*", 10)                     # ln(1 + x)
        p.fconst(12, 12.0 / math.log(2.0))
        p.fop(11, 11, "*", 12)
        p.fop(d, d, "+", 11)
    p.ifz(10, "NE", apply)


def half(p: Prog, d: int, off: int, k146: int) -> None:
    """Rd = the frame copy's 16-bit word at offset OFF for this slot (Rk146 = 146 t).
    Clobbers R0, R1, R12, I1."""
    p.iconst(12, M.FRAME + off)
    p.iop(0, 12, "+", k146)
    p.iconst(12, 2)
    p.iop(1, 0, "AND", 12)
    p.iconst(12, -4)
    p.iop(0, 0, "AND", 12)
    p.seti(1, 0)
    p.ldi(d, 0, 1)
    p.ifz(1, "NE", lambda: p.lsh(d, d, -16))
    p.iconst(12, 0xFFFF)
    p.iop(d, d, "AND", 12)


def raw_type(p: Prog, d: int) -> None:
    """Rd = this slot's machine type as the ColdFire sent it: the frame's header word at
    148 + 2 t (v0.13). The record's copy (+0x1b4) is the lookup's answer, which is 5 for
    PERC and for every sample machine (types 8..12 borrow PERC's engine slot, the one
    path through the stock code the runner and the instrument have proven), so the frame
    word tells them apart. Needs C['t'] in R9; clobbers R0, R1, R10, R12, I1."""
    p.iop(10, 9, "+", 9)
    half(p, d, 148, 10)


def owed_key(p: Prog) -> None:
    """audit trial AA (F51): R8 = this slot's machine, as an owed note keeps it: the frame's type word << 8, and for PERC
    its TYPE as well (TRX-BD and TRX-SD are two machines; each Monomachine and sample machine has a type word of its own).
    A note left out on its strike block is owed with its key (perc.guard.around's OWED_KEYS); PERC's entry drops it if
    the track's key differs on the next block, so a note owed on one machine is never struck on the next. The PERC
    half is the high byte of GKEY_NOW's. Needs C['t'] in R9 (kept); clobbers R0, R1, R4, R10, R12, R13, I1."""
    raw_type(p, 4)
    p.lsh(8, 4, 8)
    p.iconst(12, MACHINE_TYPE)

    def perc():
        t146(p, 10, 9)
        half(p, 4, M.frame_offset(M.TYPE_REC[1]), 10)
        p.lsh(4, 4, -8)
        p.iop(8, 8, "+", 4)
    p.if_(4, "EQ", 12, perc, kind="i")


def drop_changed_owed(p: Prog, L: M.Layout) -> None:
    """audit trial AA (F51): before TRIG_EFF is built, each owed note whose track's machine is no longer the one it was
    owed on (owed_key against OWED_KEYS[t]) is dropped from OWED, as a note left out was before v1.02. Run only on a
    block that has an owed note. Clobbers R0, R1, R4, R8 to R13, I1, I4; PERC_I (the slot loop sets it after)."""
    owed = L.md.mnm.scratch + OWED_OFF

    def one():
        p.ld(9, ordw(L, PERC_I))
        p.dec(9)                               # t: 15 down to 0
        p.iconst(10, 1 << 16)
        _shift_by(p, 10, 9)
        p.ld(11, owed)
        p.iop(11, 11, "AND", 10)

        def check():
            p.call("owed_key", lambda: owed_key(p))
            p.lsh(11, 9, 2)
            p.iconst(12, L.md.mnm.scratch + OWED_KEYS_OFF)
            p.iop(11, 12, "+", 11)
            p.seti(4, 11)
            p.ldi(11, 0, 4, "the machine it was owed on")

            def drop():
                p.iconst(10, 1 << 16)
                _shift_by(p, 10, 9)
                p.ld(11, owed)
                p.iop(11, 11, "-", 10)         # the bit is set: take it away
                p.st(owed, 11)
            p.if_(8, "NE", 11, drop, kind="i")
        p.ifz(11, "NE", check)
    p.loop(ordw(L, PERC_I), 16, one)


VOL_LOW = 8 << 8                              # AMP VOL under 8 of 127: (8/128)^2 is -48 dB, a voice may be under -96 there


def quiet_count(p: Prog) -> None:
    """A block the chain left silent: R0, the slot's quiet count, one more -- or as it was, when the silence is not the
    note's end (audit F55): the note is held and it is a sample (once ended it cannot come back), or a Monomachine voice
    whose VOL is turned down now (a knob, a lock, an LFO's trough: it comes back with VOL). A held Monomachine voice its own
    AMP has closed rests as since v0.29; a Machinedrum voice always. It stands still, never back to 0: VO-6's late
    consonants wait below 0 (F62). R2 the type, R4 the Monomachine cost (0: not one), R10 146 t, R13 the slot's bit.
    Clobbers R1, R5, R9, R12, I1."""
    def grow():
        p.iconst(12, 1)
        p.iop(0, 12, "+", 0)

    def mnm():
        p.ipass(9, 0)
        half(p, 5, FR.slot_offset(0, 90), 10)
        p.ipass(0, 9)
        p.iconst(12, VOL_LOW)
        p.if_(5, "GE", 12, grow, kind="i")

    def held():
        p.ipass(12, 4)
        p.ifz(12, "NE", mnm)

    def ours():
        p.ld(12, HELD)
        p.iop(12, 12, "AND", 13)
        p.ifz(12, "EQ", grow, held)
    p.iconst(12, MACHINE_TYPE)
    p.if_(2, "EQ", 12, grow, ours, kind="i")


def mnm_ages(p: Prog, L: M.Layout) -> None:
    """v0.29: every slot's key and Monomachine cost for this block (MNM_KEYS_OFF), and the
    slots in key order (ORDER_OFF). Clobbers R0-R14, I1."""
    from ..mnm import machines as MNM
    from ..sampler import machines as SMx
    from ..smear.params import SMEAR_TYPE
    keys = ordw(L, MNM_KEYS_OFF)
    costs = ordw(L, MNM_COSTS_OFF)
    p.ld(3, L.md.mnm.scratch + TRIG_EFF_OFF)   # v1.02 (audit F21): the frame's triggers and the notes owed
    p.lsh(3, 3, -16)                           # the slots' note triggers
    for u in range(16):
        p.iconst(10, 2 * u)
        half(p, 2, 148, 10)                    # the slot's machine type, as raw_type
        p.iconst(4, 0)
        p.iconst(14, 0)                        # R14: ours (PERC, Monomachine, a sample machine)
        for typ, k in MNM_TYPES.items():
            p.iconst(12, typ)
            p.if_(2, "EQ", 12, lambda c=MNM_COST[MNM.NAMES[k]]: (p.iconst(4, c), p.iconst(14, 1)), kind="i")
        for typ in (MACHINE_TYPE, *SMx.TYPES, SMEAR_TYPE):      # v0.44: 8..13 and BOUNCE's 17
            p.iconst(12, typ)
            p.if_(2, "EQ", 12, lambda: p.iconst(14, 1), kind="i")
        p.st(costs + 4 * u, 4)

        def mnm(u=u):
            rests = L.md.mnm.scratch + RESTS_OFF
            p.iconst(12, 1 << u)
            p.iop(12, 3, "AND", 12)

            def struck():
                p.iconst(0, MNM_QUIET_BLOCKS - MNM_PRE_BLOCKS)   # audit F62 (trial AI): not yet sounded
                p.st(rests + 4 * u, 0)
                p.iconst(0, 0)
                p.st(L.md.mnm.scratch + STRIKES_OFF + 4 * u, 0)    # v0.36: a new note, no strikes
                p.st(L.md.mnm.scratch + GATE_OFF + 4 * u, 0)       # nor a sample's mark, if the slot was one's

            def listen():                      # the block the chain left in its buffer
                p.ld(0, BUFFERS + 4 * u)
                p.seti(4, 0)
                p.fconst(7, 0.0)

                def peak():
                    p.ldpost(6, 4)
                    p.fop(7, 7, "MAX", 6)
                    p.fconst(13, 0.0)
                    p.fop(6, 13, "-", 6)
                    p.fop(7, 7, "MAX", 6)
                p.loop_r(10, 32, peak)         # v0.95 (kittito's v0.649 B8): the count in R10 (free here), not an L2 word
                p.ld(0, rests + 4 * u)
                p.fconst(12, MNM_QUIET_LEVEL)

                def loud(u=u):                 # sounding: not resting, unless stolen (v0.91: the steal's
                    p.iconst(0, 0)             # own block may be a fade, perc.guard._fade; a voice at
                    p.ld(12, L.md.mnm.scratch + STRIKES_OFF + 4 * u)   # STEAL_STRIKES rests until its note)
                    p.iconst(13, STEAL_STRIKES)
                    p.if_(12, "GE", 13, lambda: p.ld(0, rests + 4 * u), kind="i")
                def quiet(u=u):
                    p.ld(11, L.md.mnm.scratch + GATE_OFF + 4 * u)      # a sample whose own block is quiet starts over

                    def count():
                        p.iconst(13, 1 << u)
                        p.iconst(10, 146 * u)
                        p.call("quiet_count", lambda: quiet_count(p))
                    p.ifz(11, "NE", loud, count)
                p.if_(7, "LT", 12, quiet, loud)
                p.st(rests + 4 * u, 0)
            p.ifz(12, "NE", struck, listen)
            p.ld(0, rests + 4 * u)
            p.iconst(12, MNM_QUIET_BLOCKS)
            p.if_(0, "GE", 12, lambda: (p.iconst(4, 0), p.st(costs + 4 * u, 4)), kind="i")   # resting: free
            p.ld(13, keys + 4 * u)
            p.lsh(13, 13, -4)                  # its age last block
            p.iconst(12, MNM_AGE_TOP)
            p.if_(13, "LT", 12, lambda: (p.iconst(12, 1), p.iop(13, 13, "+", 12)), kind="i")
            p.iconst(12, 1 << u)
            p.iop(12, 3, "AND", 12)
            p.ifz(12, "NE", lambda: p.iconst(13, 0))    # a note this block: the newest
            p.lsh(13, 13, 4)
            p.iconst(12, u)
            p.iop(13, 13, "OR", 12)
            p.st(keys + 4 * u, 13)

        def none(u=u):
            p.iconst(5, MNM_NONE | u)
            p.st(keys + 4 * u, 5)
        p.ifz(14, "NE", mnm, none)
    # the slots in key order: slot u goes to place (how many keys are smaller)
    order = ordw(L, ORDER_OFF)
    # v0.95 (kittito's v0.649 B3): u in R9 and the count in R10 (not L2 words, two accesses each a slot), each
    # compare a conditional increment (no branch); the same ORDER, and RANK_U and RANK_N as the loop left them
    p.iconst(9, 0)

    def place():
        p.lsh(12, 9, 2)
        p.iconst(11, keys)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.ldi(6, 0, 1)                         # slot u's key
        p.iconst(8, 0)
        for v in range(16):
            p.ld(7, keys + 4 * v)
            p.if_inc(7, "LT", 6, 8)
        p.lsh(12, 8, 2)
        p.iconst(11, order)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.sti(0, 1, 9)                         # ORDER[place] = u
        p.inc(9)
    p.loop_r(10, 16, place)
    p.st(ordw(L, RANK_U), 9)
    p.iconst(0, 0)
    p.st(ordw(L, RANK_N), 0)


def order_slot(p: Prog, idx: int) -> None:
    """v0.29: C['t'] (the caller's) = ORDER[the index word IDX]; R9 = it. Clobbers R0, R12, I1."""
    p.ld(0, idx)
    p.lsh(12, 0, 2)
    p.iconst(9, ORDER)
    p.iop(12, 9, "+", 12)
    p.seti(1, 12)
    p.ldi(9, 0, 1)


def voice(p: Prog, L: M.Layout, t: int | None = None) -> None:
    """One slot's block. In run mode T is the slot (also stored at C['t']); in emit mode
    the slot is read from C['t']."""
    C = L.C
    if p.run:
        p.iconst(9, t)
        p.st(C["t"], 9)
    # v0.26: which Monomachine machine (index + 1), 0 for PERC, from the frame's type word
    p.ld(9, C["t"], "t")
    raw_type(p, 2)
    p.iconst(0, 0)
    for typ, k in MNM_TYPES.items():
        p.iconst(12, typ)
        p.if_(2, "EQ", 12, lambda k=k: p.iconst(0, k + 1), kind="i")
    p.st(C["mnm"], 0)
    p.ld(9, C["t"], "t")
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12, "this slot's state")
    p.st(C["sbase"], 12)
    # the trigger (v1.02, audit F21: and a note owed from a block it was left out on)
    p.ld(0, MNM_SCRATCH + TRIG_EFF_OFF)
    p.lsh(0, 0, -16)
    p.iconst(1, 1)
    p.ld(9, C["t"])
    _shift_by(p, 1, 9)
    p.iop(0, 0, "AND", 1)
    p.st(C["trig"], 0)
    # v1.07 (owner's M3: a resting PERC voice still cost about 3,400 cycles a block, measured
    # 2026-12-15): resting, not struck, started, AM off and its effects' tails ended, the voice
    # would write a block of zeros and change no state word (md_rest silences it, its effects run
    # on zeros from zero states, the output guard passes zeros). So it does only that.
    rest_fast(p, L)
    p.ld(0, C["tmp"])

    def full():
        # TYPE and the eight parameters from the frame
        p.ld(9, C["t"])
        t146(p, 10, 9)
        half(p, 4, M.frame_offset(M.TYPE_REC[1]), 10)
        p.lsh(4, 4, -8)
        p.iconst(12, 127)
        p.iop(4, 4, "MIN", 12)
        p.iconst(12, 0)
        p.float_(4, 4, 12)
        p.fconst(12, MDV.N / 128.0)               # 0..127 over the machines (v0.17)
        p.fop(4, 4, "*", 12)
        p.trunc(4, 4)
        p.ld(5, C["mnm"])                         # v0.26: a Monomachine machine's type picks it
        p.ifz(5, "NE", lambda: (p.iconst(12, MDV.N - 1), p.iop(4, 12, "+", 5)))
        p.st(C["type"], 4)
        for k, (_rid, slot, lo, top) in enumerate(M.PARAMS + M.FX_PARAMS):
            half(p, 4, M.frame_offset(slot), 10)
            p.lsh(4, 4, -8)
            p.iconst(12, -lo)
            p.iop(4, 12, "+", 4)
            p.iconst(12, 0)
            p.iop(4, 4, "MAX", 12)
            p.iconst(12, top)
            p.iop(4, 4, "MIN", 12)
            p.iconst(12, 0)
            p.float_(5, 4, 12)
            p.fconst(12, 1.0 / top)
            p.fop(5, 5, "*", 12)
            p.st(C[f"p{k}" if k < 8 else f"q{k - 8}"], 5)
        # the Machinedrum machine (v0.17, docs/md.md): its slot's words at I3
        p.ld(9, C["t"])
        p.lsh(12, 9, 10)
        p.iconst(11, L.md.state)
        p.iop(12, 11, "+", 12)
        p.seti(3, 12, "this slot's Machinedrum words")
        p.st(L.md.C["mdb"], 12)
        # the slot's buffer
        p.ld(9, C["t"])
        p.lsh(12, 9, 2)
        p.iconst(11, BUFFERS)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.ldi(0, 0, 1)
        p.seti(4, 0, "the slot's buffer")
        p.st(C["buf"], 0)
        # a slot that has just become PERC starts clean, playing nothing until its first note
        M.v(p, 0, "on")

        def fresh():
            MDV.reset(p, L.md)
            p.iconst(0, 1)
            M.vs(p, "on", 0)
        p.ifz(0, "EQ", fresh)
        # the level, and for a Monomachine machine the note (float semitones, as RESONATOR reads it)
        p.fconst(0, MD_LEVEL)
        p.st(C["lev"], 0)
        p.ld(0, C["mnm"])

        def mnm_note():
            from ..mnm import core as MNC
            for k, lev in enumerate(MNM_LEVELS):    # v0.27: the machine's own level
                p.iconst(12, k + 1)
                p.if_(0, "EQ", 12, lambda lev=lev: (p.fconst(1, lev), p.st(C["lev"], 1)), kind="i")
            p.ld(9, C["t"])
            p.lsh(12, 9, 2)
            p.iconst(11, NOTE_CELLS)
            p.iop(12, 11, "+", 12)
            p.seti(1, 12)
            p.ldi(8, 0, 1)
            p.lsh(12, 8, -23)
            p.iconst(13, 0xFF)
            p.iop(12, 12, "AND", 13)
            p.if_(12, "EQ", 13, lambda: p.iconst(8, 0), kind="i")    # NaN, infinite: 0
            master_tune(p, 8)
            p.ifz(8, "LT", lambda: p.iconst(8, 0))                    # negative: 0
            MNC.vws(p, "pitch", 8)
        p.ifz(0, "NE", mnm_note)
        # v0.26: a Monomachine voice only while the block's Monomachine cost fits MNM_BUDGET
        p.iconst(0, 0)
        p.st(C["mskip"], 0)
        p.ld(0, C["mnm"])

        def budget():
            # v0.29: the newer voices' costs first (mnm_ages), then this one's
            keys = ordw(L, MNM_KEYS_OFF)
            p.ld(8, C["t"])
            p.lsh(12, 8, 2)
            p.iconst(11, keys)
            p.iop(12, 11, "+", 12)
            p.seti(1, 12)
            p.ldi(6, 0, 1)                         # this slot's key
            p.ldi(1, (MNM_COSTS_OFF - MNM_KEYS_OFF) // 4, 1)   # and its cost
            p.iconst(8, 0)
            for u in range(16):
                p.ld(7, keys + 4 * u)
                p.if_(7, "LT", 6, lambda u=u: (p.ld(5, ordw(L, MNM_COSTS_OFF) + 4 * u),
                                               p.iop(8, 8, "+", 5)), kind="i")
            p.iop(8, 8, "+", 1)
            if ORD_L1:                             # 2026-12-19: the keys are in L1, the rests still in L2
                p.ld(13, C["t"])
                p.lsh(13, 13, 2)
                p.iconst(12, L.md.mnm.scratch + RESTS_OFF)
                p.iop(13, 12, "+", 13)
                p.seti(1, 13)
                p.ldi(5, 0, 1)                     # v0.29: resting (its sound died away)
            else:
                p.ldi(5, (RESTS_OFF - MNM_KEYS_OFF) // 4, 1)    # v0.29: resting (its sound died away)
            p.iconst(12, MNM_QUIET_BLOCKS)
            p.if_(5, "GE", 12, lambda: p.iconst(8, MNM_BUDGET + 1), kind="i")
            p.iconst(12, MNM_BUDGET)
            p.if_(8, "GT", 12, lambda: (p.iconst(0, 1), p.st(C["mskip"], 0)),
                  lambda: p.st(C["mcost"], 8), kind="i")
        p.ifz(0, "NE", budget)

        def md_rest():
            # v0.31: a Machinedrum voice rests too once its sound has died away after the AMP
            # (depaffect: eight PERC tracks with dynamic allocation stopped all audio; each note
            # takes another voice, and the old ones went on costing a full render each block)
            p.ld(8, C["t"])
            p.lsh(12, 8, 2)
            p.iconst(11, L.md.mnm.scratch + RESTS_OFF)
            p.iop(12, 11, "+", 12)
            p.seti(1, 12)
            p.ldi(5, 0, 1)
            p.iconst(12, MNM_QUIET_BLOCKS)
            p.if_(5, "GE", 12, lambda: (p.iconst(0, 1), p.st(C["mskip"], 0)), kind="i")
        p.ld(0, C["mnm"])
        p.ifz(0, "EQ", md_rest)

        def render():
            p.ld(2, C["trig"])
            p.ld(5, C["type"])
            MDV.block(p, L.md, [C[f"p{k}"] for k in range(8)], 2, 5, level_word=C["lev"])

        def silence():                            # past the budget: this block is silent
            p.ld(0, C["buf"])
            p.seti(4, 0)
            p.fconst(1, 0.0)
            p.loop(C["tmp"], 32, lambda: p.stpost(4, 1))
        p.ld(0, C["mskip"])
        p.ifz(0, "NE", silence, render)
        p.ld(12, C["sbase"])
        p.seti(2, 12, "this slot's state, again")
        p.ld(0, C["mnm"])
        p.ifz(0, "EQ", lambda: fx(p, L))          # the Machinedrum's track effects: PERC's only
        out_guard(p, L)

    def fast():
        p.ld(0, C["buf"])
        p.seti(4, 0)
        p.fconst(1, 0.0)
        p.loop(C["tmp"], 32, lambda: p.stpost(4, 1))
    p.ifz(0, "EQ", full, fast)


def rest_fast(p: Prog, L: M.Layout) -> None:
    """C['tmp'] = 1 when this slot's block can be the fast rest (see voice), else 0; C['buf'] and I2
    set to the slot's buffer and state either way. Uses R0, R1, R4, R5, R9-R13, I1, I2, I4."""
    C = L.C
    p.iconst(0, 0)
    p.st(C["tmp"], 0)
    p.ld(9, C["t"])
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12, "this slot's state")
    p.ld(9, C["t"])
    p.lsh(12, 9, 2)
    p.iconst(11, BUFFERS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(0, 0, 1)
    p.st(C["buf"], 0)
    p.ld(0, C["mnm"])
    p.ld(1, C["trig"])
    p.iop(0, 0, "OR", 1)

    def perc_unstruck():
        p.ld(9, C["t"])
        p.lsh(12, 9, 2)
        p.iconst(11, L.md.mnm.scratch + RESTS_OFF)
        p.iop(12, 11, "+", 12)
        p.seti(1, 12)
        p.ldi(5, 0, 1)
        p.iconst(12, MNM_QUIET_BLOCKS)

        def resting():
            M.v(p, 0, "on")

            def started():
                p.ld(9, C["t"])
                t146(p, 10, 9)
                half(p, 4, M.frame_offset(M.FX_PARAMS[0][1]), 10)
                p.lsh(4, 4, -8)
                p.iconst(12, M.FX_PARAMS[0][2])
                p.if_(4, "LE", 12, tails, kind="i")      # AM depth 0: off

            def tails():
                p.iconst(0, 0)
                p.iconst(12, 0x7F800000)
                for w in FX_STATE:
                    M.v(p, 1, w)
                    p.iop(1, 1, "AND", 12)
                    p.iop(0, 0, "MAX", 1)
                p.iconst(12, TAIL_EXP << 23)

                def ended():
                    p.iconst(1, 0)
                    for w in FX_STATE:
                        M.vs(p, w, 1)
                    p.iconst(1, 1)
                    p.st(C["tmp"], 1)
                p.if_(0, "LT", 12, ended, kind="i")
            p.ifz(0, "NE", started)
        p.if_(5, "GE", 12, resting, kind="i")
    p.ifz(0, "EQ", perc_unstruck)


FX_STATE = ("f3a", "f3b", "f4a", "f4b", "f5a", "f5b")   # the EQ's, high pass's and low pass's integrators
TAIL_EXP = 27                                  # exponent field 27: 2^-100; below it a tail has ended


OUT_LIMIT = 8.0                                # v0.33: our voices' samples, at most (+- 18 dBFS)


def out_guard(p: Prog, L: M.Layout) -> None:
    """v0.33 (Moog, CAT: a PERC track burst into white noise, then all audio went silent until
    a restart -- the signature of a voice blowing up: a resonant filter or a feedback state
    running away to infinity, then NaN, which the stock chain carries into the delay and
    reverb, where it stays). Every sample of the block our voice wrote is held to
    +-OUT_LIMIT; and if one is not finite (infinite or NaN: its exponent all ones), the whole
    block is zeroed and the voice's state cleared (its 'on' word with it: the next block starts
    it fresh, as a new machine), so nothing non-finite ever leaves our code. Uses R0, R12,
    R13, F0, F12, I2, I4 and fxy (a flag, free after the effects)."""
    C = L.C
    p.ld(0, C["buf"])
    p.seti(4, 0, "the slot's buffer, the guard")
    # v0.95 (kittito's v0.649 B4): the constants in registers for the block, the count in R15, and the
    # exponents' largest kept as it goes (R14) instead of a branch a sample: fxy is 1 exactly when some
    # sample's exponent byte is 0xFF, as before; every sample clamped as before, in the same order.
    # Also uses R5-R7, R14, R15 (nothing after the voice reads them: the caller loads its own)
    p.iconst(7, 0xFF)
    p.fconst(5, OUT_LIMIT)
    p.fconst(6, -OUT_LIMIT)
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
    p.iconst(0, 0)
    p.if_(14, "EQ", 7, lambda: p.iconst(0, 1), kind="i")
    p.st(C["fxy"], 0)
    p.iconst(0, 0)
    p.st(C["tmp"], 0, "v0.95: the word the guard's loop counted in, as that loop left it")

    def blown():
        # v0.34: the record first (docs/timing-model.md; the owner's O13: P-I machines silent
        # on the same voices every time). Which slot and machine, and the first non-finite
        # word in the voice's P-I delay lines; none: the poison was in the voice's own state
        # (the filters', zeroed here), its input, or the effects
        from . import guard as G
        p.comment("v0.34: the guard's record: count, slot | type << 8, the mask")
        p.ld(1, G.BLOWN_COUNT)
        p.iconst(12, 1)
        p.iop(1, 12, "+", 1)
        p.st(G.BLOWN_COUNT, 1)
        p.ld(1, C["type"])
        p.lsh(1, 1, 8)
        p.ld(12, C["t"])
        p.iop(1, 1, "OR", 12)
        p.st(G.BLOWN_INFO, 1)
        p.iconst(1, 1)
        p.ld(12, C["t"])
        _shift_by(p, 1, 12)                   # 1 << t
        p.ld(12, G.BLOWN_MASK)
        p.iop(1, 1, "OR", 12)
        p.st(G.BLOWN_MASK, 1)
        p.iconst(1, G.WHERE_NONE)
        p.st(G.BLOWN_WHERE, 1)
        p.iconst(1, 0)
        p.st(C["fxy"], 1, "the scan's index")

        def scan(n: int, tag: int):
            """I5 walks N words; the first non-finite one's index | TAG and bits are kept"""
            def word():
                p.ldpost(1, 5)
                p.lsh(12, 1, -23)
                p.iconst(13, 0xFF)
                p.iop(12, 12, "AND", 13)

                def first():
                    p.ld(13, G.BLOWN_WHERE)
                    p.iconst(12, G.WHERE_NONE)

                    def keep():
                        p.st(G.BLOWN_WORD, 1)
                        p.ld(13, C["fxy"])
                        p.iconst(12, tag)
                        p.iop(13, 13, "OR", 12)
                        p.st(G.BLOWN_WHERE, 13)
                    p.if_(13, "EQ", 12, keep, kind="i")
                p.if_(12, "EQ", 13, first, kind="i")
                p.ld(13, C["fxy"])
                p.iconst(12, 1)
                p.iop(13, 12, "+", 13)
                p.st(C["fxy"], 13)
            p.loop(C["tmp"], n, word)
        # (the delay lines only: the voice's stream holds the tainted output itself, and
        # its machine words hold integers, -1 among them, whose bits are the core's NaN)
        MDK.delay_base(p, L.md, 1)
        p.seti(5, 1, "the P-I delay lines")
        scan(MDK.PI_DELAY_WORDS, G.WHERE_DELAY)
        # then the wipe: the block silent and the voice's state zeroed, so the next block
        # starts it fresh (reset: its words and delay lines cleared). v0.33 stored R0 here,
        # which loop() uses as its counter: the state got 32, 31 .. 1 instead of zeros, its
        # 'on' word with them, so the voice never reset and stayed silent until a power-on
        p.ld(0, C["buf"])
        p.seti(4, 0)
        p.fconst(1, 0.0)
        p.loop(C["tmp"], 32, lambda: p.stpost(4, 1))
        p.ld(12, C["sbase"])
        p.seti(2, 12, "this slot's state, cleared")
        p.iconst(1, 0)
        p.loop(C["tmp"], 32, lambda: p.stpost(2, 1))
    p.ld(0, C["fxy"])
    p.ifz(0, "NE", blown)


# 2026-12-23 (the budget): the track effects as a loop each over the block, their state and coefficients in registers. They
# stand in series and each reads only its own state, so block by block is sample by sample; the filter's operations are
# machines._svf_tick_body's in its order, so the words are the same bit for bit. Every PERC voice pays for these alike.
# FX_LOOPS = False: the one loop with a test for each effect at every sample.
FX_LOOPS = True


def _fx_svf(p: Prog, L: M.Layout, which: int, kind: str) -> None:
    """filter f{which} through the block. KIND: 'eq' (x + eqm band), 'hp', 'lp'"""
    C, a, b = L.C, f"f{which}a", f"f{which}b"
    p.ld(0, C["buf"])
    p.seti(4, 0, "the slot's buffer, again")
    for d, k in ((4, "a1"), (5, "a2"), (6, "a3")):
        p.ld(d, C[f"s{which}{k}"])
    if kind != "lp":
        p.ld(7, C["eqm"] if kind == "eq" else C[f"s{which}k"])
    M.v(p, 1, a)                                # ic1
    M.v(p, 12, b)                               # ic2

    def sample():
        p.ldi(8, 0, 4)                          # x
        p.fop(9, 1, "*", 5)                     # a2 ic1
        p.fop(3, 8, "-", 12)                    # v3 = x - ic2
        p.fop(10, 1, "*", 4)                    # a1 ic1
        p.fop(9, 9, "+", 12)
        p.fop(13, 3, "*", 5)                    # a2 v3
        p.fop(14, 3, "*", 6)                    # a3 v3
        p.fop(10, 10, "+", 13)                  # v1
        p.fop(9, 9, "+", 14)                    # v2
        p.fop(11, 10, "+", 10)
        p.fop(1, 11, "-", 1)                    # ic1 = 2 v1 - ic1
        p.fop(11, 9, "+", 9)
        p.fop(12, 11, "-", 12)                  # ic2 = 2 v2 - ic2
        if kind == "lp":
            p.stpost(4, 9)
            return
        p.fop(13, 10, "*", 7)
        p.fop(8, 8, "+" if kind == "eq" else "-", 13)
        if kind == "hp":
            p.fop(8, 8, "-", 9)                 # x - k v1 - v2
        p.stpost(4, 8)
    p.loop_r(0, 16, lambda: (sample(), sample()))
    M.vs(p, a, 1)
    M.vs(p, b, 12)


def _fx_am(p: Prog, L: M.Layout) -> None:
    """x (1 - amd (0.5 - 0.5 sin(2 pi amph))), SHFT's sine table, linear between its entries"""
    C = L.C
    p.ld(0, C["buf"])
    p.seti(4, 0, "the slot's buffer, again")
    M.v(p, 8, "amph")
    p.ld(12, C["amdt"])
    p.ld(6, C["amd"])
    p.fconst(4, 256.0)
    p.fconst(5, 256.0 - 0.001)
    p.fconst(7, 0.5)
    p.iconst(9, L.sin)
    p.fconst(10, 1.0)
    p.iconst(13, 0)

    def sample():
        p.fop(8, 8, "+", 12)
        p.trunc(0, 8)                           # (the phase is never negative: M.frac's branch is for one that is)
        p.float_(1, 0, 13)
        p.fop(8, 8, "-", 1)
        p.fop(2, 8, "*", 4)
        p.fop(2, 2, "MAX", 13)
        p.fop(2, 2, "MIN", 5)
        p.trunc(0, 2)
        p.float_(1, 0, 13)
        p.fop(1, 2, "-", 1)
        p.lsh(0, 0, 2)
        p.iop(0, 9, "+", 0)
        p.seti(1, 0)
        p.ldi(2, 0, 1)
        p.ldi(3, 1, 1)
        p.fop(3, 3, "-", 2)
        p.fop(3, 1, "*", 3)
        p.fop(3, 2, "+", 3)
        p.fop(3, 3, "*", 7)
        p.fop(3, 7, "-", 3)
        p.fop(3, 6, "*", 3)
        p.fop(3, 10, "-", 3)
        p.ldi(0, 0, 4)
        p.fop(0, 0, "*", 3)
        p.stpost(4, 0)
    p.loop_r(11, 32, sample)
    M.vs(p, "amph", 8)


def fx(p: Prog, L: M.Layout) -> None:
    """The Machinedrum's track effects on the block the machine just wrote (rv_perc.c
    perc_render): amplitude modulation, a one-band peaking EQ, a high pass and a low pass
    (the band filter). Each runs only when its control turns it on; at the records'
    defaults none does and the block is left as it is. Linear, so run after the machine's
    trim rather than before it."""
    C = L.C
    one = 12

    def q(d, k):
        p.ld(d, C[f"q{k}"])

    # AM: depth, and the phase step a sample (0.1 Hz .. 2.3 kHz)
    q(4, 0)
    p.st(C["amd"], 4)
    p.iconst(5, 0)
    p.st(C["fxam"], 5)
    p.fconst(6, 0.0)
    p.if_(4, "GT", 6, lambda: (p.iconst(5, 1), p.st(C["fxam"], 5)))
    q(8, 1)
    p.fconst(one, 14.5)
    p.fop(8, 8, "*", one)
    M.exp2(p, L, 8, 8)
    p.fconst(one, 0.1 * M.DT)
    p.fop(8, 8, "*", one)
    p.st(C["amdt"], 8)
    # EQ: gain in dB, (EQG - 0.5) x 36: +-18, 0 at the record's default
    q(4, 3)
    p.fconst(one, 0.5)
    p.fop(4, 4, "-", one)
    p.fconst(one, 36.0)
    p.fop(4, 4, "*", one)
    p.st(C["tmp"], 4)
    p.iconst(5, 0)
    p.st(C["fxeq"], 5)

    def eq_on():
        p.iconst(5, 1)
        p.st(C["fxeq"], 5)
        p.ld(4, C["tmp"])
        p.fconst(one, 0.1661)
        p.fop(4, 4, "*", one)
        M.exp2(p, L, 9, 4)
        p.fconst(one, 1.0)
        p.fop(9, 9, "-", one)
        p.st(C["eqm"], 9)                   # 2^(eqg 0.1661) - 1
        q(8, 2)
        p.fconst(one, 8.9)
        p.fop(8, 8, "*", one)
        M.exp2(p, L, 8, 8)
        p.fconst(one, 40.0)
        p.fop(8, 8, "*", one)                # 40 .. 19 kHz
        M.svf_set(p, L, 3, 8, qc=1.2)
        p.ld(9, C["eqm"])
        p.ld(10, C["s3k"])
        p.fop(9, 9, "*", 10)
        p.st(C["eqm"], 9)                   # eq.k (2^(eqg 0.1661) - 1)
    p.fconst(one, 0.2)
    p.if_(4, "GT", one, eq_on, lambda: (p.fconst(one, -0.2), p.if_(4, "LT", one, eq_on)))
    # the band filter: base FLTF, width FLTW, q 0.5 + FLTQ^2 x 12 / 16129 (0..127 each)
    q(4, 4)
    p.fconst(one, 127.0)
    p.fop(4, 4, "*", one)
    p.st(C["y"], 4)                          # e13
    q(5, 5)
    p.fop(5, 5, "*", one)
    p.st(C["ns"], 5)                         # e14
    q(6, 6)
    p.fop(6, 6, "*", one)
    p.fop(6, 6, "*", 6)
    p.fconst(one, 12.0 / 16129.0)
    p.fop(6, 6, "*", one)
    p.fconst(one, 0.5)
    p.fop(6, 6, "+", one)
    p.st(C["tmp2"], 6)                       # fq
    p.iconst(7, 0)
    p.st(C["fxhp"], 7)
    p.st(C["fxlp"], 7)

    def hp_on():
        p.iconst(7, 1)
        p.st(C["fxhp"], 7)
        p.ld(8, C["y"])
        p.fconst(one, 10.0 / 127.0)
        p.fop(8, 8, "*", one)
        M.exp2(p, L, 8, 8)
        p.fconst(one, 20.0)
        p.fop(8, 8, "*", one)
        p.ld(6, C["tmp2"])
        M.svf_set(p, L, 4, 8, q=6)
    p.ld(4, C["y"])
    p.fconst(one, 0.5)
    p.if_(4, "GE", one, hp_on)

    def lp_on():
        p.iconst(7, 1)
        p.st(C["fxlp"], 7)
        p.ld(8, C["y"])
        p.ld(5, C["ns"])
        p.fop(8, 8, "+", 5)
        p.fconst(one, 127.0)
        p.fop(8, 8, "MIN", one)
        p.fconst(9, 0.0)
        p.fop(8, 8, "MAX", 9)
        p.fconst(one, 10.0 / 127.0)
        p.fop(8, 8, "*", one)
        M.exp2(p, L, 8, 8)
        p.fconst(one, 20.0)
        p.fop(8, 8, "*", one)
        p.ld(6, C["tmp2"])
        M.svf_set(p, L, 5, 8, q=6)
    p.ld(5, C["ns"])
    p.fconst(one, 126.5)
    p.if_(5, "LE", one, lp_on)
    if FX_LOOPS:
        for flag, body in (("fxam", lambda: _fx_am(p, L)), ("fxeq", lambda: _fx_svf(p, L, 3, "eq")),
                           ("fxhp", lambda: _fx_svf(p, L, 4, "hp")), ("fxlp", lambda: _fx_svf(p, L, 5, "lp"))):
            p.ld(5, C[flag])
            p.ifz(5, "NE", body)
        return
    # anything on? then once more through the block
    p.ld(0, C["fxam"])
    p.ld(1, C["fxeq"])
    p.iop(0, 0, "OR", 1)
    p.ld(1, C["fxhp"])
    p.iop(0, 0, "OR", 1)
    p.ld(1, C["fxlp"])
    p.iop(0, 0, "OR", 1)

    def run():
        p.ld(0, C["buf"])
        p.seti(4, 0, "the slot's buffer, again")

        def sample():
            p.ldi(0, 0, 4)
            p.st(C["fxy"], 0)

            def am():
                M.v(p, 13, "amph")
                p.ld(12, C["amdt"])
                p.fop(13, 13, "+", 12)
                M.frac(p, 13)
                M.vs(p, "amph", 13)
                M.sin_(p, L, 9, 13)
                p.fconst(12, 0.5)
                p.fop(9, 9, "*", 12)
                p.fop(9, 12, "-", 9)            # 0.5 - 0.5 sin
                p.ld(10, C["amd"])
                p.fop(9, 10, "*", 9)
                p.fconst(12, 1.0)
                p.fop(9, 12, "-", 9)
                p.ld(0, C["fxy"])
                p.fop(0, 0, "*", 9)
                p.st(C["fxy"], 0)
            p.ld(5, C["fxam"])
            p.ifz(5, "NE", am)

            def eq():
                p.ld(0, C["fxy"])
                M.svf_tick(p, L, 3)
                p.ld(12, C["eqm"])
                p.fop(2, 2, "*", 12)
                p.ld(0, C["fxy"])
                p.fop(0, 0, "+", 2)
                p.st(C["fxy"], 0)
            p.ld(5, C["fxeq"])
            p.ifz(5, "NE", eq)

            def hp():
                p.ld(0, C["fxy"])
                M.svf_tick(p, L, 4, hp=True)
                p.st(C["fxy"], 3)
            p.ld(5, C["fxhp"])
            p.ifz(5, "NE", hp)

            def lp():
                p.ld(0, C["fxy"])
                M.svf_tick(p, L, 5)
                p.st(C["fxy"], 1)
            p.ld(5, C["fxlp"])
            p.ifz(5, "NE", lp)
            p.ld(0, C["fxy"])
            p.stpost(4, 0)
        M.samples(p, L, sample)
    p.ifz(0, "NE", run)


def _shift_by(p: Prog, d: int, s: int) -> None:
    """Rd = LSHIFT Rd BY Rs."""
    p.e(f"R{d} = LSHIFT R{d} BY R{s};")
    if p.run:
        n = p.r[s] & 0xFF
        assert n < 32
        p.setR(d, p.r[d] << n)


def stereo_args() -> dict:
    """audit trial X (F41): perc_limit's extra arguments on a build with stereo samples"""
    from ..sampler import machines as SMx
    if not SMx.STEREO:
        return {}
    from ..sampler import stereo as ST

    def begin(p):
        p.ld(8, ST.ANY)
        p.st(ST.STNEXT, 8)
        p.ld(8, ST.STOWN)                      # v1.23 (Q-D-64): the notes owed a slot, for so many blocks

        def older():
            p.iconst(9, 1)
            p.iop(8, 8, "-", 9)
            p.st(ST.STOWN, 8)
            p.ifz(8, "EQ", lambda: p.st(ST.STOW, 8))
        p.ifz(8, "NE", older)
    stereo_expect.begin = begin
    return {"special": stereo_expect, "special_at": ST.EXPECT}


class Chain:
    """audit trial R (F42): what the stereo slots add to stock's work after our voices, for perc.guard.entry. Emit only"""
    @staticmethod
    def cost(p: Prog, d: int, tmp: int) -> None:
        """Rd = the slots in use x CHAIN_SLOT. Uses R9, R<TMP>"""
        from ..sampler import stereo as ST
        p.ld(tmp, ST.ANY)
        p.iconst(d, 0)
        for k in ST.CHAIN_SLOT_SHIFTS:
            p.lsh(9, tmp, k)
            p.iop(d, 9, "+", d)

    @staticmethod
    def limit(p: Prog, limit: int, tail: int) -> None:
        """R13 P on entry: LIMIT at most P - TAIL - P/32 - the slots' cost (at least P/8), and STREF: how many of the slots
        there is no time for, at SLOT_NEEDS each. Clobbers R8..R12"""
        from ..sampler import stereo as ST
        from .guard import FRAME, MARK as G_MARK, MARK0 as G_MARK0
        p.ld(8, tail)
        p.iop(8, 13, "-", 8)
        p.lsh(10, 13, -5)
        p.iop(10, 8, "-", 10)                  # R10: what our voices, our entry and the slots have
        Chain.cost(p, 12, 11)

        def in_use():
            p.iop(8, 10, "-", 12)
            p.lsh(9, 13, -3)
            p.iop(8, 8, "MAX", 9)
            p.ld(9, limit)
            p.iop(8, 8, "MIN", 9)
            p.st(limit, 8)
        p.ifz(12, "NE", in_use)
        # audit pass 15 (F47): our entry as it is this block, not 20,000. Every voice that last played a stock machine
        # puts 12,620 cycles before it, so it is 20,000 to 222,000 on a unit. And room for the drums, which give way
        # to the samples: without it the slots took all there was and a TRX-BD beside four stereo voices never ran
        # audit pass 32 (F76): a slot is promised for a whole note, so from a whole frame, not from what is left of a late
        # block's (R13 since v1.19's TICK_LEFT): a stereo note struck on one late block stayed mono until its next trig
        p.ld(8, tail)
        p.iconst(10, FRAME - (FRAME >> 5))
        p.iop(10, 10, "-", 8)
        p.ld(9, G_MARK)
        p.ld(8, G_MARK0)
        p.iop(9, 9, "-", 8)
        p.iconst(8, ST.DRUM_ROOM)
        p.iop(9, 9, "+", 8)
        p.iconst(8, ST.SLOTS)
        p.iconst(12, ST.SLOT_NEEDS)
        p.iconst(11, 1)
        for _ in range(ST.SLOTS):              # (IF GE on the comparison before: no branch)
            p.iop(9, 9, "+", 12)
            p.e("COMP(R10, R9);")
            p.e("IF GE R8 = R8 - R11;")
        p.st(ST.STREF, 8)


def stereo_expect(p: Prog, res_i: int) -> None:
    """audit trial X (F41), for perc.guard.perc_limit, a sample slot that sounds or is struck: R13 = what it will cost when
    it is stereo, and EXPECT[t] the same for the samples' own admission (bit 0: the note struck now is stereo). The guard's
    own rule guesses from the last block: 30,000 for a note from silence (a stereo one costs 44,500), x 2.125 of a mono
    voice's 16,000 for a lock that brings a stereo sample (76,300), and at most 30,000 for a ringing voice (37,900).
    In: RES_I - 1 the slot, R10 not 0: struck this block, R13 the rule's figure. Keeps R3. Clobbers R0, R1, R2, R4..R12,
    I1, I4."""
    from ..sampler import live as SL
    from ..sampler import machines as SMx
    from ..sampler import program as SP
    from ..sampler import stereo as ST
    from . import guard as G
    L = SL.layout()
    C = L.C
    p.st(ST.EX_KEEP, 13)
    p.ld(9, res_i)
    p.iconst(12, -1)
    p.iop(9, 12, "+", 9)
    p.st(C["t"], 9)                            # the samples' own slot word (they run later and set it themselves)
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12, "the voice's state")
    p.ldi(5, SP.V["on"], 4)
    p.ldi(6, SP.V["fmt"], 4)
    p.lsh(12, 9, 2)
    p.iconst(11, G.COST_SMP)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12)
    p.ldi(7, 0, 4, "its last cost")
    p.iconst(2, 0)                             # R2: the figure, 0 for the guard's own

    def struck():
        # a note owed from the block before (audit trial W): the old one is silent already, so it is not rendered
        p.ld(4, TRIG_WORD)
        p.iconst(11, 1 << 16)
        _shift_by(p, 11, 9)
        p.iop(4, 4, "AND", 11)
        p.ifz(4, "EQ", lambda: p.iconst(5, 0))
        p.iconst(11, 1)                        # v1.23 (Q-D-64): a new note is owed nothing yet
        _shift_by(p, 11, 9)
        p.iconst(12, -1)
        p.iop(11, 12, "-", 11)
        p.ld(4, ST.STOW)
        p.iop(4, 4, "AND", 11)
        p.st(ST.STOW, 4)
        SP._slot_of_t(p, L)                    # STSL (R0, R1, R9, R12)
        SP.note_is_stereo(p, L)                # R0 (keeps R2, R3, R5..R8)

        def stereo():
            p.iconst(2, ST.EX_FIRST)
            p.ifz(5, "NE", lambda: p.iconst(2, ST.EX_AGAIN))

            def new():                         # no slot yet: one is promised (bit 0) if there is one, and time for it
                p.ld(9, ST.STNEXT)
                p.ld(12, ST.STREF)
                p.iop(8, 9, "+", 12)
                p.iconst(12, ST.SLOTS)

                def promised():                # its renders, and its side of the chain after our voices
                    p.iconst(12, sum(1 << k for k in ST.CHAIN_SLOT_SHIFTS) + 1)
                    p.iop(2, 12, "+", 2)
                    p.iconst(12, 1)
                    p.iop(9, 9, "+", 12)
                    p.st(ST.STNEXT, 9)

                def mix():                     # L and R in one, until a slot is free (v1.23) or its next note
                    p.ld(9, C["t"])
                    p.iconst(11, 1)
                    _shift_by(p, 11, 9)
                    p.ld(4, ST.STOW)
                    p.iop(4, 4, "OR", 11)
                    p.st(ST.STOW, 4)
                    p.iconst(12, ST.STOW_BLOCKS)
                    p.st(ST.STOWN, 12)
                    p.iconst(2, ST.EX_MIX_FIRST)
                    p.ifz(5, "NE", lambda: p.iconst(2, ST.EX_MIX_AGAIN))
                p.if_(8, "LT", 12, promised, mix, kind="i")
            p.ld(4, ST.STSL)
            p.ifz(4, "LT", new)

        def mono():                            # a mono note on a stereo voice: its two passes fade, and one new
            def was():
                p.iconst(2, G.SMP_FLOOR)
                p.ifz(5, "NE", lambda: p.iconst(2, ST.EX_MONO_AFTER))
            p.ld(4, ST.STSL)
            p.ifz(4, "GE", was)
        p.ifz(0, "NE", stereo, mono)
        p.ifz(2, "NE", lambda: p.st(ST.EX_KEEP, 2))

    def ringing():
        def stereo():                          # steady from block to block (its strike block costs twice that): the
            p.ipass(2, 7)                      # reserve a sixteenth more, its own admission EX_SLACK less, so that a PERC
            p.iconst(12, ST.EX_RING_MAX)       # voice that costs more than it was let in at does not shut it out (LIMIT
            p.iop(2, 2, "MIN", 12)             # with slots in use keeps P/32, 20,833, clear)
            p.lsh(12, 2, -4)
            p.iop(12, 12, "+", 2)
            p.iconst(8, G.SMP_IDLE_FLOOR)
            p.iop(12, 12, "MAX", 8)
            p.st(ST.EX_KEEP, 12)
            p.iconst(12, -ST.EX_SLACK)
            p.iop(2, 12, "+", 2)
            p.iop(2, 2, "MAX", 8)
            p.iconst(12, -2)
            p.iop(2, 2, "AND", 12)
        p.iconst(12, SMx.FMT_I16S)
        p.if_(6, "EQ", 12, stereo, kind="i")
    p.ifz(10, "NE", struck, ringing)
    p.ld(13, ST.EX_KEEP)

    def use():
        p.ld(9, C["t"])
        p.lsh(12, 9, 2)
        p.iconst(11, ST.EXPECT)
        p.iop(12, 11, "+", 12)
        p.seti(4, 12)
        p.sti(0, 4, 2)
    p.ifz(2, "NE", use)


def program(L: M.Layout, rings_sw: int, prefix: str = "pk") -> str:
    """perc.asm: entered by the block counter's JUMP (in machine5_live's former place)."""
    p = Prog("emit", prefix=prefix, fast=True)
    p.spill = L.md.C["ash"]
    p.raw("// perc.asm -- PERC, machine type 5 (docs/perc.md): the owner's Ravel PERC machines")
    p.raw("// (TRX, EFM, GND) on the DN2's DSP. GENERATED by scripts/gen_perc_asm.py from")
    p.raw("// dnfw.perc (one program for this text and its model); do not edit by hand.")
    p.raw("")
    p.raw(".SECTION/PM seg_pmco;")
    p.raw("")
    p.raw(".GLOBAL wr_perc.;")
    p.raw("wr_perc.:")
    for k, r in enumerate(SAVE_REGS):
        p.e(f"DM({SAVE + 4 * k:#x}) = {r};")
    from ..waverider import fxrest as FX
    M.exp2_fill(p, L, FX.EXP2_READY)
    from ..md import core as MDK
    MDK.table_fill(p, L.md)                    # the Machinedrum's sine and tables, 1024 words a block until whole (v0.24: zpack)
    from ..mnm import dpro as MNP
    MNP.build(p, L.md.mnm)                     # v0.26: then DENS's and DDRW's Digibank stand-in, 8 words a block
    p.iconst(0, 0)
    p.st(L.C["mcost"], 0)                      # v0.26: no Monomachine voice rendered yet this block
    p.ld(1, L.md.mnm.scratch + OWED_OFF)       # audit trial AA (F51): a note owed on a machine the track has left is
    p.ifz(1, "NE", lambda: drop_changed_owed(p, L))   # dropped (only on a block with an owed note)
    p.ld(0, TRIG_WORD)                         # v1.02 (audit F21): this block's triggers, and the notes owed
    p.ld(1, L.md.mnm.scratch + OWED_OFF)       # from voices left out on their strike block: a note to the
    p.iop(0, 0, "OR", 1)                       # ages (a new note: no strikes, not resting) and to the voice
    p.st(L.md.mnm.scratch + TRIG_EFF_OFF, 0)
    p.iconst(1, 0)
    p.st(L.md.mnm.scratch + OWED_OFF, 1)
    mnm_ages(p, L)                             # v0.29: the newest Monomachine voices first
    from . import guard as G
    from ..sampler import machines as SMx0
    G.entry(p, Chain if SMx0.STEREO else None)   # v0.27: the frame's length and the time our voices have
    from ..sampler import machines as SMx2
    from ..smear.params import MB_LATCH as SMEAR_LATCH, SMEAR_TYPE, SMR_FLOOR, SMR_IDLE_FLOOR
    from ..sampler.program import V as SV
    from ..waverider import dsp as DSPx
    G.perc_limit(p, [SMx2.TYPE_OF[n] for n in SMx2.ENGINED], DSPx.SMP_STATE_DM, DSPx.SMP_STATE_STRIDE,
                 SV["on"], L.md.mnm.scratch + TRIG_EFF_OFF, lambda p, d, k: half(p, d, 148, k),   # (audit trial V, F40: an owed sample note too)
                 smear=(SMEAR_TYPE, DSPx.SMEAR_MBOX + 4 * SMEAR_LATCH, DSPx.SMEAR_COST, SMR_FLOOR, SMR_IDLE_FLOOR),
                 **stereo_args())   # v0.49: the samples' time first
    p.iconst(0, 0)
    p.st(ordw(L, PERC_I), 0)
    top = p.label("slot")
    nxt = p.label("next")
    p.place(top)
    order_slot(p, ordw(L, PERC_I))   # v0.29: the newest first
    p.st(L.C["t"], 9)
    p.lsh(12, 9, 9)
    p.lsh(13, 9, 5)
    p.iop(12, 12, "+", 13)
    p.lsh(13, 9, 4)
    p.iop(12, 12, "+", 13)
    p.lsh(13, 9, 2)
    p.iop(12, 12, "+", 13)
    p.iconst(11, RECORDS)
    p.iop(12, 11, "+", 12)
    p.seti(4, 12, "record: 0x2554b8 + 0x234 t")
    raw_type(p, 2)
    for typ in MNM_TYPES:                     # v0.26: a Monomachine machine is PERC's voice too
        p.iconst(12, typ)
        p.if_(2, "EQ", 12, lambda: p.iconst(2, MACHINE_TYPE), kind="i")
    p.ipass(0, 2)
    p.iconst(12, MACHINE_TYPE)
    p.e("COMP(R0, R12);")
    other = p.label("other")
    p.jump("NE", other)
    p.ld(0, L.md.C["fill"])                   # v0.26: silent until the tables (sent by the
    p.iconst(12, MDK.Z_N)                     # ColdFire at power-on) are decoded
    p.e("COMP(R0, R12);")
    p.jump("LT", other)
    # audit proposal (F3): this slot's machine as a key, the frame's type word and PERC's TYPE
    p.ld(9, L.C["t"])
    raw_type(p, 8)
    p.lsh(8, 8, 8)
    p.st(L.md.mnm.scratch + GKEY_NOW_OFF, 8)
    p.ld(9, L.C["t"])
    t146(p, 10, 9)
    half(p, 4, M.frame_offset(M.TYPE_REC[1]), 10)
    p.lsh(4, 4, -8)
    p.ld(8, L.md.mnm.scratch + GKEY_NOW_OFF)
    p.iop(8, 8, "+", 4)
    p.st(L.md.mnm.scratch + GKEY_NOW_OFF, 8)
    # audit trial C (F32): a voice changes machine on a note only, so a block that strikes none, in a voice that is
    # started, is expected as the machine it is still playing: the key stays KEYS[t]'s until the note
    p.ld(8, L.md.mnm.scratch + TRIG_EFF_OFF)
    p.lsh(8, 8, -16)
    p.ld(9, L.C["t"])
    p.iconst(10, 1)
    p.e("R10 = LSHIFT R10 BY R9;")
    p.iop(8, 8, "AND", 10)

    def unstruck():
        p.ld(9, L.C["t"])
        p.lsh(12, 9, 7)
        p.iconst(11, L.state)
        p.iop(12, 11, "+", 12)
        p.seti(5, 12)
        p.ldi(10, M.V["on"], 5, "started")

        def started():
            p.ld(9, L.C["t"])
            p.lsh(12, 9, 2)
            p.iconst(11, L.md.mnm.scratch + GKEYS_OFF)
            p.iop(12, 11, "+", 12)
            p.seti(5, 12)
            p.ldi(10, 0, 5)
            p.iconst(11, 0xFFFF)
            p.iop(10, 10, "AND", 11)
            p.st(L.md.mnm.scratch + GKEY_NOW_OFF, 10)
        p.ifz(10, "NE", started)
    p.ifz(8, "EQ", unstruck)
    G.around(p, L.C["t"], G.COST_PERC, BUFFERS, lambda: voice(p, L),   # v0.27: if it fits in the frame
             rests=L.md.mnm.scratch + RESTS_OFF, rest_blocks=MNM_QUIET_BLOCKS,   # v0.36: else, the third (v0.91)
             strikes=L.md.mnm.scratch + STRIKES_OFF, steal_at=STEAL_STRIKES,       # time in a note, stolen
             limit=G.LIMIT_PERC,                                                    # v0.49: after the samples' share
             lasts=L.md.mnm.scratch + LASTS_OFF,                                    # v0.91: a left-out block fades
             trig=L.md.mnm.scratch + TRIG_EFF_OFF,                                  # v0.94: and fades back in
             owed=L.md.mnm.scratch + OWED_OFF,                                      # v1.02 (audit F21): a note left out is owed
             owed_ages=L.md.mnm.scratch + OWED_AGES_OFF, frame_trig=TRIG_WORD,      # v1.03 (audit F24): for OWED_LIFE blocks
             owed_keys=L.md.mnm.scratch + OWED_KEYS_OFF,                            # audit trial AA (F51): on its machine
             owed_key=lambda: p.call("owed_key", lambda: owed_key(p)),
             idle_floor=G.PERC_IDLE_FLOOR,                                          # audit proposal (F3)
             keys=L.md.mnm.scratch + GKEYS_OFF, peaks=L.md.mnm.scratch + GPEAKS_OFF,
             key_word=L.md.mnm.scratch + GKEY_NOW_OFF)
    p.jump("", nxt)
    # not PERC: its voice is silenced, so a track that comes back to PERC starts clean
    # (v0.12: v0.11 resumed what it had left ringing)
    p.place(other)
    p.ld(9, L.C["t"])
    p.lsh(12, 9, 7)
    p.iconst(11, L.state)
    p.iop(12, 11, "+", 12)
    p.seti(2, 12)
    p.iconst(0, 0)
    M.vs(p, "on", 0)
    p.lsh(12, 9, 2)                            # audit trial C (F32): and no machine: coming back costs the reset
    p.iconst(11, L.md.mnm.scratch + GKEYS_OFF)
    p.iop(12, 11, "+", 12)
    p.seti(5, 12)
    p.sti(0, 5, 0)
    p.place(nxt)
    p.ld(0, ordw(L, PERC_I))
    p.iconst(12, 1)
    p.iop(0, 12, "+", 0)
    p.st(ordw(L, PERC_I), 0)
    p.iconst(12, 16)
    p.e("COMP(R0, R12);")
    p.jump("LT", top)
    p.e(f"JUMP {rings_sw:#x};", "smp.asm's wr_smp, then PING (which restores)")
    p.emit_subs()
    p.raw(".wr_perc..end:")
    p.raw("      .type wr_perc.,STT_FUNC;")
    return p.text()


def run_voice(L: M.Layout, read, t: int, mem=None):
    """The model: one slot's block, on memory READ (and MEM's earlier writes, carried
    across blocks). -> (Prog, its memory)."""
    from .dsl import Mem
    mem = mem or Mem(read)
    p = Prog("run", mem=mem, fast=True)
    p.spill = L.md.C["ash"]
    voice(p, L, t)
    return p, mem
