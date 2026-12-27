"""SMEAR's own reading of the frame (DN2 mk2, 2026-12-26). The sibling's sampler program fills SMEAR's mailboxes; here
smear.asm does it itself, right after smp.asm, so not a byte of the sample machines' code changes for it.

Each block, for every voice whose machine is SMEAR's: the pitch (the note and TUNE, as every sample machine's: the whole
TUNE word) x the slot's rate, the thirteen knobs; at a note (the frame's trigger or a note owed) the slot SAMP names, read and
checked as the sample machines read it (banks A..D, the FLEX buffers). What a note latched stays in the voice's mailbox:
MB_LATCH its frames, 0 with no note, an empty slot, or another machine since. The sample machines' scratch words (C) are free
here: their program is over for this block."""
from __future__ import annotations

from ..perc import machines as PM
from ..perc import program as PP
from ..perc.dsl import Prog, s32
from ..sampler import machines as SM
from ..sampler import program as SP
from . import params as SPA

from .params import MB_LATCH                # noqa: E402  (28: the mailbox's words 20..31 are spare)


def knob(p: Prog, d: int, name: str) -> None:
    """Rd = knob NAME as the voice reads it, 0..127. R10 = 146 t. Clobbers R0, R1, R12, I1."""
    rec = SPA.KNOB_RECORDS[name]
    slot, lo, top = SPA.RECORDS.get(rec) or SM.RECORDS[rec]
    top = SPA.TOPS.get(name, top)
    PP.half(p, d, PM.frame_offset(slot), 10)
    p.lsh(d, d, -8)
    if lo:
        p.iconst(12, -lo)
        p.iop(d, 12, "+", d)
    if top != 127:
        p.iconst(12, 0)
        p.float_(d, d, 12)
        p.fconst(12, 127.0 / top)
        p.fop(d, d, "*", 12)
        p.trunc(d, d)
    p.iconst(12, 0)
    p.iop(d, d, "MAX", 12)
    p.iconst(12, 127)
    p.iop(d, d, "MIN", 12)


def _mailbox(p: Prog, S) -> None:
    """I5 = voice T's mailbox. Clobbers R9, R12."""
    p.ld(9, S.T)
    p.lsh(9, 9, 7)
    p.iconst(12, S.MBOX)
    p.iop(9, 12, "+", 9)
    p.seti(5, 9, "the voice's mailbox")


def latch(p: Prog, S, L) -> None:
    """a note: the slot SAMP names -> MB_RATE, MB_BASE, MB_LATCH, MB_FMT"""
    from . import stage as SG
    C = L.C
    _mailbox(p, S)
    p.iconst(0, 0)
    p.sti(MB_LATCH, 5, 0)
    p.ld(9, S.T)
    PP.t146(p, 10, 9)
    SP.ctl(p, 4, SM.SAMP_REC, 10)
    p.iconst(12, -1)
    p.iop(4, 12, "+", 4)                       # SAMP 0 is OFF
    p.st(C["samp"], 4)
    p.ld(0, L.pool)
    p.iconst(12, SM.POOL_MAGIC)

    def found():
        SP.bank_page(p, L)                     # C['tmp']: SAMP's bank's page
        p.ld(0, L.pool + 4)
        p.ld(4, C["samp"])
        p.iconst(12, SM.REC_FIRST)
        p.if_(4, "GE", 12, lambda: p.iconst(0, SM.BUF_SLOT0 + SM.BUF_HALVES), kind="i")
        SP.bank_count(p, L)
        p.ld(4, C["samp"])
        p.e("COMP(R4, R0);")

        def have():
            p.ld(4, C["samp"])
            p.iconst(12, SM.BUF_SLOT0)

            def pool_entry():
                p.lsh(4, 4, 4)
                p.iconst(12, L.pool + 8)
                p.iop(4, 12, "+", 4)
                p.ld(12, C["tmp"])
                p.iop(4, 12, "+", 4)
                p.seti(1, 4)
                p.ldi(5, 0, 1)
                p.ldi(6, 1, 1)
                p.ldi(7, 2, 1)
                p.ldi(8, 3, 1)

            def buf_entry():                   # address, frames, steps and marks; rate 1
                p.iconst(12, -SM.BUF_SLOT0)
                p.iop(4, 12, "+", 4)
                p.lsh(5, 4, 3)
                p.lsh(4, 4, 2)
                p.ipass(12, 5)
                p.iop(4, 12, "+", 4)
                p.iconst(12, L.pool + SM.BUF_DIR)
                p.iop(4, 12, "+", 4)
                p.seti(1, 4)
                p.ldi(5, 0, 1)
                p.ldi(6, 1, 1)
                p.ldi(7, 2, 1)
                p.iconst(8, SM.FMT_I16)
                p.iconst(12, SM.BUF_STEREO)
                p.iop(7, 7, "AND", 12)
                p.ifz(7, "NE", lambda: p.iconst(8, SM.FMT_I16S))
                p.fconst(7, 1.0)
            p.if_(4, "GE", 12, buf_entry, pool_entry, kind="i")
            SP.entry_check(p, L)               # not in the pool: frames 0
            _mailbox(p, S)
            p.sti(SG.MB_RATE, 5, 7)
            p.sti(SG.MB_BASE, 5, 5)
            p.sti(MB_LATCH, 5, 6)
            p.iconst(12, 0xFF)
            p.iop(8, 8, "AND", 12)
            p.sti(SG.MB_FMT, 5, 8)

        def inrange():
            p.ld(4, C["samp"])
            p.ifz(4, "GE", have)
        p._branch(lambda: s32(p.r[4]) < s32(p.r[0]), "LT", inrange, None)
    p.e("COMP(R0, R12);")
    p._branch(lambda: p.r[0] == p.r[12], "EQ", found, None)


def _pitch(p: Prog, S, L) -> None:
    """F9 = 2^((note - 60 + TUNE) / 12), as sampler.program.voice has it. R10 = 146 t."""
    slot = SM.RECORDS[SM.TUNE_REC][0]
    PP.half(p, 4, PM.frame_offset(slot), 10)
    p.iconst(12, 4 << 8)
    p.iop(4, 4, "MAX", 12)
    p.iconst(12, 124 << 8)
    p.iop(4, 4, "MIN", 12)
    p.iconst(12, -(64 << 8))
    p.iop(4, 12, "+", 4)
    SP.tofloat(p, 5, 4, 1.0 / (12.0 * 256.0))
    p.ld(9, S.T)
    p.lsh(12, 9, 2)
    p.iconst(11, PP.NOTE_CELLS)
    p.iop(12, 11, "+", 12)
    p.seti(1, 12)
    p.ldi(8, 0, 1)
    p.lsh(12, 8, -23)
    p.iconst(13, 0xFF)
    p.iop(12, 12, "AND", 13)
    p.if_(12, "EQ", 13, lambda: p.iconst(8, 0), kind="i")      # not a number: note 0
    p.ifz(8, "LT", lambda: p.iconst(8, 0))
    p.fconst(12, 60.0)
    p.fop(8, 8, "-", 12)
    p.fconst(12, 1.0 / 12.0)
    p.fop(8, 8, "*", 12)
    p.fop(8, 8, "+", 5)
    PM.exp2(p, L, 9, 8)


def glue(p: Prog, S, L) -> None:
    """voice T: its mailbox for this block, or none when its machine is another"""
    from . import stage as SG

    def ours():
        p.ld(0, PP.MNM_SCRATCH + PP.TRIG_EFF_OFF)              # the frame's triggers and the notes owed
        p.lsh(0, 0, -16)
        p.iconst(1, 1)
        p.ld(9, S.T)
        PP._shift_by(p, 1, 9)
        p.iop(0, 0, "AND", 1)
        p.ifz(0, "NE", lambda: p.iconst(0, 1))
        p.st(L.C["trig"], 0)
        p.ifz(0, "NE", lambda: latch(p, S, L))
        p.ld(9, S.T)
        PP.t146(p, 10, 9)
        _pitch(p, S, L)
        _mailbox_keep(p, S)
        p.ldi(4, SG.MB_RATE, 5)
        p.fop(8, 8, "*", 4)
        p.sti(SG.MB_TR, 5, 8)
        p.ld(0, L.C["trig"])
        p.sti(SG.MB_TRIG, 5, 0)
        p.ldi(0, MB_LATCH, 5)
        p.sti(SG.MB_FRAMES, 5, 0)
        for k, name in enumerate(SG.LV.CONTROLS):
            if name in ("TUNE", "SAMP"):       # (TUNE is in TR, the slot latched: the voice reads neither)
                continue
            knob(p, 4, name)
            p.sti(SG.MB_KN + k, 5, 4)
        p.iconst(0, SG.MB_MAGIC)
        p.sti(SG.MB_ON, 5, 0)

    def other():
        _mailbox(p, S)
        p.iconst(0, 0)
        p.sti(SG.MB_ON, 5, 0)
        p.sti(MB_LATCH, 5, 0)                  # another machine since: its note is over
    p.ld(9, S.T)
    PP.raw_type(p, 2)
    p.iconst(12, SPA.SMEAR_TYPE)
    p.if_(2, "EQ", 12, ours, other, kind="i")


def _mailbox_keep(p: Prog, S) -> None:
    """_mailbox with F9 (the pitch) moved to F8 first, R10 = 146 t again"""
    p.fpass(8, 9)
    p.ld(9, S.T)
    PP.t146(p, 10, 9)
    _mailbox(p, S)
