"""v0.28: a SLICE note whose slice (SLCE, or the note) reaches the DSP a block after its
trigger is taken again with the right slice (dnfw.sampler.program.relatch; a user's report:
"when I trigger the next slice, sometimes a small section of the slice before plays")."""

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dnfw.sampler import live as SL, machines as SM            # noqa: E402

T = SM.TYPE_OF["SLICE"]


def _run(when: int | None, blocks: int = 40):
    beat = len(SL.test_samples()[3])
    sl = [(), (), (), [(beat * k // 16, beat * (k + 1) // 16, beat * k // 16) for k in range(16)]]
    h = SL.Harness(0, slices=sl)
    h.defaults()
    h.set(SM.SAMP_REC, 4)
    h.set(SM.SLICE_REC, 2 * 3)
    out = []
    for b in range(blocks):
        if when is not None and b == when:
            h.set(SM.SLICE_REC, 2 * 9)
        out.append(h.block(T, trig=b in (0, 6)))
    return out


def test_a_slice_lock_a_block_late_is_taken():
    on, late = _run(6), _run(7)
    assert all(on[b] == late[b + 1] for b in range(8, 13))


def test_a_note_a_few_blocks_late_is_taken():
    # the key's note (here SLCE) four blocks after its trigger (KEYBOARD's first press)
    on, late = _run(6), _run(10)
    assert all(on[b] == late[b + 4] for b in range(12, 30))


def test_a_change_long_after_the_note_is_not_a_note():
    # SLCE turned 16 ms and more after the note: the note goes on with its slice (as before)
    base, turned = _run(None), _run(6 + 24 + 2)
    assert base == turned


def _lfo(stop: int | None, blocks: int = 80):
    """a note at block 6, then SLCE moved a step every block (an LFO on SLICE SELECT), held from STOP on"""
    beat = len(SL.test_samples()[3])
    sl = [(), (), (), [(beat * k // 16, beat * (k + 1) // 16, beat * k // 16) for k in range(16)]]
    h = SL.Harness(0, slices=sl)
    h.defaults()
    h.set(SM.SAMP_REC, 4)
    h.set(SM.SLICE_REC, 2 * 3)
    out = []
    for b in range(blocks):
        if b > 6 and (stop is None or b < stop):
            h.set(SM.SLICE_REC, 2 * (3 + (b % 8)))
        out.append(h.block(T, trig=b in (0, 6)))
    return out


def test_a_modulated_slce_does_not_retrigger_past_the_window():
    # Q-D-23 (v0.96): an LFO on SLICE SELECT moved SLCE every block; each move inside the
    # re-latch window took the note again and restarted the window, so the note restarted
    # for as long as the LFO ran. The window is the note's first RELATCH_BLOCKS blocks only.
    from dnfw.sampler import program as SP
    stop = 6 + SP.RELATCH_BLOCKS + 1
    moving, held = _lfo(None), _lfo(stop)
    assert moving[stop + 1:] == held[stop + 1:]
