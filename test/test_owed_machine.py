"""audit trial AA (F51): a note owed on one machine is never struck on the next.

A voice left out on its strike block owes its note to the next block (v1.02, F21; the sample machines since v1.10, F40),
and the owed word carries no machine. perc.guard.around now keeps each owed note's machine (perc.program.owed_key) at
OWED_KEYS[t], and PERC's entry drops an owed note whose track's machine is another by then. Run here in the model
(dnfw.perc.dsl's run mode): the same calls that emit the DSP's code."""
from __future__ import annotations

import pytest

from dnfw.perc import live as PL
from dnfw.perc import machines as M
from dnfw.perc import program as PP
from dnfw.perc.dsl import Mem, Prog
from dnfw.sampler import machines as SM

L = PL.layout()
OWED = L.md.mnm.scratch + PP.OWED_OFF
KEYS = L.md.mnm.scratch + PP.OWED_KEYS_OFF
PERC = PP.MACHINE_TYPE
MNM_A, MNM_B = sorted(PP.MNM_TYPES)[:2]
SMP = SM.TYPES[0]


def _half(mem: Mem, at: int, v: int) -> None:
    w = mem.get(at & ~3)
    mem.put(at & ~3, (w & 0xFFFF) | (v << 16) if at & 2 else (w & 0xFFFF0000) | v)


def _machine(mem: Mem, t: int, typ: int, perc_type: int = 0) -> None:
    """track T's frame: its type word (148 + 2t) and PERC's TYPE record (DRIF, its high byte the machine)"""
    _half(mem, M.FRAME + 148 + 2 * t, typ)
    _half(mem, M.FRAME + M.frame_offset(M.TYPE_REC[1]) + 146 * t, perc_type)


def _key(mem: Mem, t: int) -> int:
    p = Prog("run", mem=mem)
    p.setR(9, t)
    PP.owed_key(p)
    assert p.r[9] == t, "owed_key keeps R9"
    return p.r[8]


# (owed on, now): (type word, PERC TYPE high byte)
CASES = {
    "PERC TRX-BD, still": ((PERC, 0), (PERC, 0), True),
    "PERC TRX-BD to TRX-SD": ((PERC, 0), (PERC, 1), False),
    "a sample machine to PERC (F51 as measured)": ((SMP, 0), (PERC, 0), False),
    "PERC to a sample machine": ((PERC, 0), (SMP, 0), False),
    "PERC to a Monomachine machine": ((PERC, 0), (MNM_A, 0), False),
    "a Monomachine machine to PERC": ((MNM_A, 0), (PERC, 0), False),
    "a Monomachine machine to another": ((MNM_A, 0), (MNM_B, 0), False),
    "a sample machine, still, its DRIF slot moved": ((SMP, 0x10), (SMP, 0x22), True),
    "a Monomachine machine, still, its DRIF slot moved": ((MNM_B, 0x05), (MNM_B, 0x40), True),
}


@pytest.mark.parametrize("name", list(CASES))
def test_an_owed_note_is_kept_only_on_its_machine(name):
    (t0, d0), (t1, d1), kept = CASES[name]
    mem = Mem()
    tracks = (2, 7, 15)                            # three owed tracks, the same change on each
    for t in range(16):
        _machine(mem, t, PERC)
    for t in tracks:
        _machine(mem, t, t0, d0 << 8)
        mem.put(KEYS + 4 * t, _key(mem, t))        # as owe() records it on the strike block
    other = 5                                      # an owed note whose track keeps its machine
    mem.put(KEYS + 4 * other, _key(mem, other))
    owed = (sum(1 << t for t in tracks) | 1 << other) << 16
    mem.put(OWED, owed)
    for t in tracks:
        _machine(mem, t, t1, d1 << 8)              # the next block's frame
    p = Prog("run", mem=mem)
    PP.drop_changed_owed(p, L)
    want = owed if kept else 1 << (16 + other)
    assert mem.get(OWED) == want, f"{name}: OWED {mem.get(OWED):#x}, want {want:#x}"


def test_owed_key_is_one_subroutine_called_from_the_entry_and_owe():
    """one copy of owed_key in PERC's program, called twice (the entry's check, owe()); the sample program has its own"""
    text = PP.program(L, 0xBD8000)
    assert text.count(".GLOBAL wr_pk_sub_owed_key.;") == 1
    assert text.count("// -> wr_pk_sub_owed_key.") == 2
