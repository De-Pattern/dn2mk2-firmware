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


# audit F55: a held note never rests through a dip in its chain (VOL at 0, a volume LFO's trough, a trigless VOL lock)
def _count_after(mtype, held, start, blocks=1, gate=0, level=0.0, strikes=0, vol=110):
    """slot 2's quiet count after PERC's entry has run BLOCKS times, its track buffer at LEVEL"""
    from dnfw.perc import live as PL
    L = PL.layout()
    u, buf, scr = 2, 0x00300000, L.md.mnm.scratch
    words = {PP.HELD: held << u, PP.BUFFERS + 4 * u: buf, scr + PP.RESTS_OFF + 4 * u: start & 0xFFFFFFFF,
             scr + PP.GATE_OFF + 4 * u: gate, scr + PP.STRIKES_OFF + 4 * u: strikes, scr + PP.TRIG_EFF_OFF: 0}
    for k in range(32):
        words[buf + 4 * k] = bits(level)
    orig = PP.half

    def half(p, r, base, i):                    # the frame's machine word for slot 2; the others are stock's; and its VOL
        if base != 148:
            assert base == PP.FR.slot_offset(0, 90) and p.r[i] == 146 * u
            return p.iconst(r, vol << 8)
        p.iconst(r, mtype if half.n == u else 0)
        half.n += 1
    PP.half = half
    try:
        for _ in range(blocks):
            half.n = 0
            words = {a: v for a, v in words.items()}
            mem = _run(lambda p: PP.mnm_ages(p, L), words)
            c = mem.get(scr + PP.RESTS_OFF + 4 * u)
            words[scr + PP.RESTS_OFF + 4 * u] = c
    finally:
        PP.half = orig
    return c - (1 << 32) if c >> 31 else c


def test_a_held_sample_does_not_count_and_a_released_one_does():
    from dnfw.sampler import machines as SM
    ty = SM.TYPES[0]
    for vol in (0, 110):
        assert _count_after(ty, held=1, start=10, blocks=70, vol=vol) == 10
        assert _count_after(ty, held=0, start=10, blocks=54, vol=vol) == 64


def test_a_held_mnm_voice_waits_through_a_vol_dip_and_rests_once_its_amp_has_closed():
    ty = next(iter(PP.MNM_TYPES))
    assert _count_after(ty, held=1, start=10, blocks=70, vol=0) == 10
    assert _count_after(ty, held=1, start=10, blocks=54, vol=110) == 64      # v0.29's rest, as the runner's step 8 holds it
    assert _count_after(ty, held=0, start=10, blocks=54, vol=0) == 64


def test_a_held_late_onset_keeps_its_wait():
    """F62: a VO-6 note that has not sounded waits from below 0; a VOL dip must not start it at 0"""
    ty = next(iter(PP.MNM_TYPES))
    start = PP.MNM_QUIET_BLOCKS - PP.MNM_PRE_BLOCKS
    assert start < 0 and _count_after(ty, held=1, start=start, blocks=9, vol=0) == start


def test_drums_rest_as_before_and_a_stolen_voice_stays_out():
    assert _count_after(PP.MACHINE_TYPE, held=1, start=10, blocks=54) == 64
    ty = next(iter(PP.MNM_TYPES))
    assert _count_after(ty, held=1, start=64, strikes=PP.STEAL_STRIKES, level=0.5) == 64
