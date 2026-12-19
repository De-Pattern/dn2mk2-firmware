"""v1.14 (kittito's 0.648-t3, shared): a sample voice rests once silent after its AMP (perc.program GATE_OFF,
sampler.program quiet_gate / quiet_retire)."""
from __future__ import annotations

from dnfw.perc import program as PP
from dnfw.perc.dsl import Mem, Prog, bits
from dnfw.sampler import live as SL
from dnfw.sampler import program as P


def _run(fn, words):
    mem = Mem(lambda a: words.get(a, 0))
    for a, v in words.items():
        mem.put(a, v)
    p = Prog("run", mem=mem)
    fn(p)
    return mem


def test_a_count_at_64_ends_the_voice_and_63_does_not():
    L = SL.layout()
    t = 5
    state = L.state + P.STATE_STRIDE * t
    for count, on in ((63, 1), (64, 0), (200, 0)):
        words = {L.C["t"]: t, state + 4 * P.V["on"]: 1, state + 4 * P.V["walive"]: 1,
                 PP.MNM_SCRATCH + PP.RESTS_OFF + 4 * t: count}
        mem = _run(lambda p: (P._state_of_t(p, L), P.quiet_retire(p, L)), words)
        assert mem.get(state + 4 * P.V["on"]) == on and mem.get(state + 4 * P.V["walive"]) == on, count


def test_the_gate_holds_the_count_while_the_voice_itself_is_quiet():
    L = SL.layout()
    t = 3
    buf = 0x00300000
    for peak, gate in ((0.0, 1), (2.0 ** -11, 1), (-(2.0 ** -9), 0), (0.5, 0)):
        words = {L.C["t"]: t, PP.BUFFERS + 4 * t: buf}
        for k in range(32):
            words[buf + 4 * k] = bits(peak if k == 8 else 0.0)
        mem = _run(lambda p: P.quiet_gate(p, L), words)
        assert mem.get(PP.MNM_SCRATCH + PP.GATE_OFF + 4 * t) == gate, peak


def test_the_gate_words_sit_in_free_scratch():
    assert PP.GATE_OFF + 4 * 16 <= 0x3400
    for off, n in ((PP.OWED_KEYS_OFF, 16), (PP.RESTS_OFF, 16), (PP.STRIKES_OFF, 16)):
        assert off + 4 * n <= PP.GATE_OFF or PP.GATE_OFF + 64 <= off
