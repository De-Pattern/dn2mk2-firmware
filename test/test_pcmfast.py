"""v1.08 (kittito's fork, T20 + T25, docs/t20-retrigger.md there): the fast PCM reader. A forward mono int16 sample voice at
phase 0 whose step is exactly 1, 1/2, 1/4 or 1/8, with its whole read inside its window, makes the block's 64 oversampled
ticks in one pass (coefficient rows copied once, PCM words reused across phases). Anything else takes the old tick path.
v1.17: at any step up to RATE_MAX frames a 96 kHz tick (docs/stereo-cost.md).
Held bit for bit to the old path, voice, decimator and block, including a retrigger's second fade pass (his T25 test,
adapted). The control: a reader that rounds one tick differently is seen."""
from __future__ import annotations

import random

import pytest

from dnfw.sampler import live as SL
from dnfw.sampler import machines as SM
from dnfw.sampler import program as P


def _state(h):
    return tuple(h.mem.get(base + k) for base, size in
                 ((h.L.state, P.STATE_STRIDE), (h.L.dec, P.DEC_STRIDE), (SL.BUF, 128)) for k in range(0, size, 4))


def _pair(monkeypatch, rate, blocks=9, hits=(1, 5), name="ONESHOT", fast_fn=None):
    rng = random.Random(25)
    pcm = [rng.randint(-32768, 32767) / 32768 for _ in range(4096)]
    fast = SL.Harness(0, [pcm], [rate], [SM.FMT_I16])
    slow = SL.Harness(0, [pcm], [rate], [SM.FMT_I16])
    for h in fast, slow:
        h.defaults()
    batches, diffs = [], []
    real = fast_fn or P._batch_i16

    def observe(p, L):
        real(p, L)
        if p.r[8]:
            batches.append(1)
    for b in range(blocks):
        with monkeypatch.context() as m:
            m.setattr(P, "_batch_i16", observe)
            fast.block(SM.TYPE_OF[name], 60.0, b in hits)
        with monkeypatch.context() as m:
            m.setattr(P, "_batch_i16", lambda p, L: p.iconst(8, 0))
            slow.block(SM.TYPE_OF[name], 60.0, b in hits)
        diffs.append(_state(fast) != _state(slow))
    return fast, slow, batches, diffs


@pytest.mark.parametrize("rate", [0.25, 0.5, 1.0, 2.0])
def test_v108_fast_reader_is_the_old_path_bit_for_bit(monkeypatch, rate):
    fast, slow, batches, diffs = _pair(monkeypatch, rate)
    assert not any(diffs)
    assert batches                                     # the fast path did run
    assert fast.steps < slow.steps


@pytest.mark.parametrize("rate", [1.0594630943592953, 1 / 3, 0.9438743126816935, 1.7771, 3.71, 4.4])
def test_v117_any_pitch_up_to_the_limit_batches_the_same_words(monkeypatch, rate):
    """v1.17: until v1.16 these took the old path (`test_v108_other_pitches_never_batch`), a third dearer"""
    fast, slow, batches, diffs = _pair(monkeypatch, rate)
    assert batches and not any(diffs)
    assert fast.steps < slow.steps


def test_v117_over_the_limit_takes_the_old_path(monkeypatch):
    fast, slow, batches, diffs = _pair(monkeypatch, 2 * P.RATE_MAX + 0.5)        # (a rate is frames a 48 kHz sample)
    assert not batches and not any(diffs)


def test_v108_the_comparison_sees_a_wrong_tick(monkeypatch):
    """the control: a reader that floors one phase's tick one step lower in the scratch"""
    real = P._batch_i16

    def wrong(p, L):
        real(p, L)
        if p.r[8]:
            a = P.PHASE_TICKS + 4 * 7
            p.mem.put(a, (p.mem.get(a) ^ 0x00010000))
    _, _, batches, diffs = _pair(monkeypatch, 1.0, fast_fn=wrong)
    assert batches and any(diffs)
