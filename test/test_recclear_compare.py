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
