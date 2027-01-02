"""What emu_recclear.py's live comparison may let pass, and what it must not (2026-12-29)."""
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("emu_recclear", pathlib.Path(__file__).parents[1] / "scripts/emu_recclear.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
MIRROR, FRAME = 0x80007458, 0x8000674A


def mem(**words):
    m = bytearray(0x10000)
    for at, v in words.items():
        at = int(at[1:], 16) - 0x80000000
        m[at:at + 2] = v.to_bytes(2, "big")
    return {0x80000000: bytes(m)}


def test_a_value_stock_moves_is_allowed_and_only_that_value():
    early, end = mem(x80007458=0x2F00, x8000674a=0x2A80), mem(x80007458=0x337F, x8000674a=0x337F)
    assert all(R.is_stock_moved(early, end, at) for at in (MIRROR, MIRROR + 1, FRAME, FRAME + 1))
    assert not any(R.is_stock_moved(early, end, at) for at in (MIRROR - 1, MIRROR + 2, FRAME - 1, FRAME + 2))


def test_a_value_stock_holds_still_is_a_difference():
    same = mem(x80007458=0x337F)
    assert not R.is_stock_moved(same, same, MIRROR)


def test_nothing_outside_the_outputs_is_ever_allowed():
    # the reply buffer, the bytes just past each area, the kit's own words, and a pattern address
    early, end = mem(), {0x80000000: b"\xff" * 0x10000}
    for at in (0x800053A4, 0x80005E5F, 0x800068E0, 0x800075A6, 0x80008000):
        assert not R.is_stock_moved(early, end, at)
    assert not R.is_stock_moved({0x41000000: b"\0" * 64}, {0x41000000: b"\1" * 64}, 0x41000010)


def _take(rows):
    """rows: period -> (step clears ours, stock's, fact 3, no fault)"""
    seen = []

    def take(clock):
        ours, stock, same, nofault = rows[clock]
        seen.append(clock)
        return ({"1 ran": (True, ""), "2 as often": (ours == stock, ""), "0 mode": (True, ""), "3 same": (same and nofault, "")},
                ours, stock, nofault)
    return take, seen


def test_the_first_period_with_as_many_clears_is_judged_and_no_later_one():
    take, seen = _take({1: (3, 4, False, True), 2: (4, 4, False, True), 3: (4, 4, True, True)})
    clock, facts = R.judged(take, (1, 2, 3))
    assert clock == 2 and seen == [1, 2] and facts["3 same"][0] is False      # takes that can be compared and differ: a failure, not another try


def test_no_period_to_compare_fails_fact_2_and_says_nothing_of_fact_3():
    take, seen = _take({1: (3, 4, False, True), 2: (3, 4, False, True)})
    clock, facts = R.judged(take, (1, 2))
    assert clock is None and seen == [1, 2] and facts["2 as often"][0] is False and "3 same" not in facts


def test_a_fault_is_judged_where_it_happens():
    take, seen = _take({1: (3, 4, False, False), 2: (4, 4, True, True)})
    clock, facts = R.judged(take, (1, 2))
    assert clock == 1 and seen == [1] and facts["3 same"][0] is False


def test_one_period_is_judged_as_it_is():
    take, _ = _take({1: (3, 4, False, True)})
    assert R.judged(take, (1,))[1]["3 same"][0] is False
