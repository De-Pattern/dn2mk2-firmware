"""v0.91: the master plate reverb's model (dnfw.plate.live), the contract its DSP program (plate.asm) is held
to bit for bit by the SHARC runner's step `plate`. Here the model itself is pinned: its output digests at four
settings (taken when the program was ported, from the model it was generated from), a fresh instance's clearing
(silent while its lines clear), silence in giving silence out, and a non-finite or out-of-range input taken as 0."""
import hashlib

import numpy as np
import pytest

from dnfw.plate import live as L

GOLDEN = {((0, 0x6000, 0x4000, 0x4000), 1): "ad46b85b9256a8f1af3f4870f8bd2a8f35028d60879b9f24fba8f170a2b5ec1c",
          ((0x7F00,) * 4, 2): "cc61635da46b2c9974335ea37e0b5fd660a5c8a42a89b271fa7ec2ac4b8b26f6",
          ((0x400, 0x5000, 0x2000, 0x6000), 3): "8d99608b15a97d65b1ef934b3ffaa5a285cd8fde76232742a9f1cf727fa7f2c3",
          ((0, 0x7F00, 0x7F00, 0x7F00), 4): "ee0fcf855e45ce67446a27f1b7fba6de51c7b58aa6e57bbb32c6dabab7a87479"}
CLEAR_BLOCKS = -(-L.TOTAL // L.CHUNK)          # 16 (17 until 2026-12-30: audit F96)


def digest(words, seed, n=80):
    v, rs, h = L.Verb(), np.random.RandomState(seed), hashlib.sha256()
    for b in range(n):
        x = (rs.randn(32) * 0.3).astype(np.float32)
        # the digests are of an instance that cleared for 17 blocks: one that takes 16 starts a block later, and from
        # there every sample must be the same
        lo, ri = v.block(words, x) if b >= 17 - CLEAR_BLOCKS else (np.zeros(32, np.float32),) * 2
        h.update(lo.tobytes())
        h.update(ri.tobytes())
    return h.hexdigest()


@pytest.mark.parametrize("key", list(GOLDEN))
def test_the_model_is_the_ported_one(key):
    assert digest(*key) == GOLDEN[key]


def test_a_fresh_instance_is_silent_while_it_clears_then_sounds():
    v, rs = L.Verb(), np.random.RandomState(7)
    for b in range(CLEAR_BLOCKS):
        lo, ri = v.block((0, 0x6000, 0x4000, 0x4000), (rs.randn(32) * 0.3).astype(np.float32))
        assert not lo.any() and not ri.any(), b
    peak = 0.0
    for _ in range(60):
        lo, ri = v.block((0, 0x6000, 0x4000, 0x4000), (rs.randn(32) * 0.3).astype(np.float32))
        peak = max(peak, float(np.abs(lo).max()), float(np.abs(ri).max()))
    assert peak > 1e-3


def test_silence_in_silence_out():
    v = L.Verb()
    for _ in range(CLEAR_BLOCKS + 40):
        lo, ri = v.block((0x1000, 0x5000, 0x5000, 0x3000), np.zeros(32, np.float32))
        assert not lo.any() and not ri.any()


def test_a_bad_input_sample_is_taken_as_zero():
    a, b = L.Verb(), L.Verb()
    for _ in range(CLEAR_BLOCKS):
        a.block((0, 0x6000, 0x4000, 0x4000), np.zeros(32, np.float32))
        b.block((0, 0x6000, 0x4000, 0x4000), np.zeros(32, np.float32))
    x = np.full(32, 0.25, np.float32)
    y = x.copy()
    x[[3, 9, 17, 30]] = [np.nan, np.inf, -np.inf, 100.0]
    y[[3, 9, 17, 30]] = 0.0
    for _ in range(30):
        la, ra = a.block((0, 0x6000, 0x4000, 0x4000), x)
        lb, rb = b.block((0, 0x6000, 0x4000, 0x4000), y)
        assert la.tobytes() == lb.tobytes() and ra.tobytes() == rb.tobytes()
        assert np.isfinite(la).all() and np.isfinite(ra).all()
