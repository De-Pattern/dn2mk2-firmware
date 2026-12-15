"""v0.98 (audit F15): the DIGIPRO build's cursor (L.DG) sits in render scratch nothing clears at load. A garbage
cursor must restart the build, never write outside the bank, and end with the same bank as a clean start."""
from dnfw.mnm import dpro, rom, bench, core as C
from dnfw.md import core as K
from dnfw.perc.dsl import Mem, Prog, bits


def test_garbage_cursor_rebuilds_inside_the_bank():
    L = bench.layout()
    ref = dpro.digibank_reference(L)
    tm = {L.tables + 4 * k: bits(v * C.Q23) for k, v in enumerate(rom.table_words())}
    tm[L.md.C["fill"]] = K.Z_N
    for n in ("w", "l", "j", "c"):
        tm[L.DG[n]] = 0xFFFFFFFF                       # the runner's `garbage` part: power-on all-ones
    mem = Mem(lambda a: tm.get(a, 0))
    p = Prog("run", mem=mem)
    n = 0
    while mem.get(L.DG["w"]) != 32 and n < 20000:
        dpro.build(p, L)
        n += 1
    assert mem.get(L.DG["w"]) == 32
    lo, hi = L.DIGI, L.DIGI + 4 * C.DIGI_WORDS
    ok = set(L.DG.values()) | set(L.W.values())
    if L.DT_AT is not None:
        ok |= {L.DT_AT + 4 * j for j in range(L.DT_WORDS)}
    stray = [a for a in mem.w if not lo <= a < hi and a not in ok]
    assert not stray, [hex(a) for a in stray[:8]]
    assert all((mem.get(L.DIGI + 4 * k) & 0xFFFFFF) == ref[k] for k in range(C.DIGI_WORDS))


def test_in_range_cursors_audit_f17():
    """v1.00 (audit F17): cursors inside the old bounds but past their pass's length restart the build too: no
    write outside the bank, and the bank comes out as a clean build's."""
    L = bench.layout()
    ref = dpro.digibank_reference(L)
    lo, hi = L.DIGI, L.DIGI + 4 * C.DIGI_WORDS
    ok = set(L.DG.values()) | set(L.W.values())
    if L.DT_AT is not None:
        ok |= {L.DT_AT + 4 * j for j in range(L.DT_WORDS)}
    for cur in ((31, 9, 2046, 1), (31, 8, 2046, 1), (31, 2, 2046, 1), (30, 9, 2047, 1)):
        tm = {L.tables + 4 * k: bits(v * C.Q23) for k, v in enumerate(rom.table_words())}
        tm[L.md.C["fill"]] = K.Z_N
        for n, v in zip(("w", "l", "j", "c"), cur):
            tm[L.DG[n]] = v
        mem = Mem(lambda a: tm.get(a, 0))
        p = Prog("run", mem=mem)
        n = 0
        while mem.get(L.DG["w"]) != 32 and n < 20000:
            dpro.build(p, L)
            n += 1
        assert mem.get(L.DG["w"]) == 32, cur
        stray = [a for a in mem.w if not lo <= a < hi and a not in ok]
        assert not stray, (cur, [hex(a) for a in stray[:8]])
        assert all((mem.get(L.DIGI + 4 * k) & 0xFFFFFF) == ref[k] for k in range(C.DIGI_WORDS)), cur
