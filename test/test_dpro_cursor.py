"""v0.98 (audit F15): the DIGIPRO build's cursor (L.DG) sits in render scratch nothing clears at load. A garbage
cursor must restart the build, never write outside the bank, and end with the same bank as a clean start."""
from dnfw.mnm import dpro, rom, bench, core as C
from dnfw.md import core as K
from dnfw.perc.dsl import Mem, Prog, bits


def _floats(L):
    """2026-12-29: the bank's second form, floats and partners (dpro.DIGIF): its place, and what it must hold"""
    return (L.DIGIF, L.DIGIF + 2 * C.DIGIF_PARTNER), dpro.float_words(L)


def _right_floats(L, mem):
    (_lo, _hi), want = _floats(L)
    return all((mem.get(a) & 0xFFFFFFFF) == (v & 0xFFFFFFFF) for a, v in want.items())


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
    f0, f1 = _floats(L)[0]
    stray = [a for a in mem.w if not lo <= a < hi and not f0 <= a < f1 and a not in ok]
    assert not stray, [hex(a) for a in stray[:8]]
    assert all((mem.get(L.DIGI + 4 * k) & 0xFFFFFF) == ref[k] for k in range(C.DIGI_WORDS))
    assert _right_floats(L, mem)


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
        f0, f1 = _floats(L)[0]
        stray = [a for a in mem.w if not lo <= a < hi and not f0 <= a < f1 and a not in ok]
        assert not stray, (cur, [hex(a) for a in stray[:8]])
        assert all((mem.get(L.DIGI + 4 * k) & 0xFFFFFF) == ref[k] for k in range(C.DIGI_WORDS)), cur
        assert _right_floats(L, mem), cur


def _l1_layout():
    from dnfw.perc import machines as PM
    perc = PM.Layout(state=0x000A0000, scratch=bench.PERC_SCRATCH, tables=bench.PERC_TABLES, sin=0,
                     md_state=bench.STATE, md_tables=0x00600000, mnm_scratch=bench.SCRATCH, mnm_tables=bench.TABLES,
                     mnm_dt=0x01000000, mnm_interp=0x01010000)
    perc.md.delay = bench.MD_DELAY
    return perc.md.mnm


def test_interp_words_in_l1_play_the_same_samples(monkeypatch):
    """v1.14 (budget): DPRO's interpolator words split to L1 (a's, then b's INTERP_B_OFF on) give the
    same samples bit for bit as reading the (a, b) pairs from the tables' copy (DENS and DDRW)"""
    import pytest, struct
    from dnfw.mnm import dens, ddrw
    try:
        cases = {n: bench.golden(n)["cases"][:3] for n in ("DENS", "DDRW")}
    except FileNotFoundError:
        pytest.skip("no Monomachine goldens here")
    for name, M in (("DENS", dens), ("DDRW", ddrw)):
        base = [bench.run_case(M, c)[0] for c in cases[name]]
        bench._TM.clear()
        monkeypatch.setattr(bench, "layout", _l1_layout)
        L = bench.layout()
        assert L.INTERP_L1 == 0x01010000 and L.DT_AT == 0x01000000
        l1 = [bench.run_case(M, c)[0] for c in cases[name]]
        bench._TM.clear()
        monkeypatch.undo()
        for a, b in zip(base, l1):
            assert struct.pack(f"<{len(a)}f", *a) == struct.pack(f"<{len(b)}f", *b)


def test_interp_l1_runs_are_where_dsp_says():
    from dnfw.waverider import dsp
    assert dsp.DP_INTERP_L1
    assert dsp.DP_INTERP_DM == dsp.MNM_RENDER_DM + C.RENDER_BYTES
    assert dsp.DP_INTERP_B_DM == dsp.DP_INTERP_DM + C.INTERP_B_OFF
    assert dsp.DP_INTERP_DM + 4 * C.INTERP_PAIRS <= dsp.MNM_RENDER_DM + dsp.MNM_RENDER_BYTES
    assert dsp.PLATE_WORDS_DM[1] <= dsp.DP_INTERP_B_DM and dsp.DP_INTERP_B_DM + 4 * C.INTERP_PAIRS <= dsp.REGION[1]
