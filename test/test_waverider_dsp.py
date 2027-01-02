"""dnfw.waverider.dsp / live / harmonics: Milestone 5's section-7 builder and its contract.

The runner gate is scripts/sharc_waverider_m5.py; these need no runner, no WSL and
no firmware beyond the DN2 1.11 image (skipped cleanly when it is absent).
"""

from __future__ import annotations

import cmath
import hashlib
import json
import math
import pathlib
import re
import struct

import pytest

from dnfw.image import bootstream, sharc_object
from dnfw.waverider import dsp

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMAGE = ROOT / "00_Resources" / "00_Firmware" / "Digitone_II_OS1.11_dist.zip"
SHARC = ROOT / "csrc" / "waverider" / "sharc"


@pytest.fixture(scope="module")
def stock7() -> bytes:
    if not IMAGE.exists():
        pytest.skip(f"{IMAGE.name} not present")
    from dnfw.cli.files import read_image
    from dnfw.firmware.load import load
    sec = load(read_image(IMAGE)).container.find(7)
    return sec.unpack() or sec.raw_payload


@pytest.fixture(scope="module")
def built(stock7) -> bytes:
    return dsp.section7(stock7)


# -- the committed objects -----------------------------------------------------------------

def test_committed_objects_match_their_sources():
    spec = json.loads(dsp.CODE.read_text(encoding="utf-8"))
    for key, name in (("perc", "perc"), ("idle_load", "idle_load"), ("block_count", "block_count"),
                      ("entry_mark", "entry_mark"), ("ping", "ping")):   # (v0.26: RESONATOR and CZ gone; v0.27: GRAN)
        src = (SHARC / f"{name}.asm").read_bytes().replace(b"\r\n", b"\n")
        assert spec[key]["source_sha256"] == hashlib.sha256(src).hexdigest(), name
        csrc = json.loads((SHARC / f"{name}.json").read_text(encoding="utf-8"))
        assert csrc["object_parcels_be"] == spec[key]["object_parcels_be"], name
    assert spec["entry_jump"]["source"] == "JUMP 0x16f600;"
    assert spec["idle_jump"]["source"] == "JUMP 0x16f500;" and spec["idle_jump"]["at_sw"] == "0xb88abb"


def test_our_sources_avoid_dag1_m0_m3_in_memory_accesses():
    """No DM(..M0..M3..) access and no pre-modify read outside a DO loop (the two
    forms selas and selmap disagree on; docs/waverider-m5-dsp.md)."""
    import re
    for name in ("perc", "idle_load", "block_count", "entry_mark"):
        in_loop = False
        for line in (SHARC / f"{name}.asm").read_text().splitlines():
            code = line.split("//", 1)[0].strip().upper()
            if "DO " in code and "UNTIL" in code:
                in_loop = True
            assert not re.search(r"DM\s*\([^)]*\bM[0-3]\b", code), (name, line)
            # the one exception is the firmware's own return idiom, byte for byte
            # its `i12=dm(m7,i6)` (3b fe4d3f0e)
            if re.search(r"DM\s*\(\s*M\d+\s*,", code) and code != "I12 = DM(M7, I6);":
                assert in_loop, (name, line)
            if code.startswith(".WR5_LOOP_END"):
                in_loop = False


# -- the builder ------------------------------------------------------------------------------

def test_refuses_anything_but_stock(stock7):
    with pytest.raises(dsp.DspError):
        dsp.section7(stock7[:100] + bytes([stock7[100] ^ 1]) + stock7[101:])


def test_is_deterministic_and_walks(stock7, built):
    assert dsp.section7(stock7) == built
    w = bootstream.walk(built)
    assert w.complete and w.stopped_at == len(built)


def test_every_added_span_is_in_block_1s_free_tail_and_outside_every_stock_block(stock7):
    # Milestone 5c: M5's L1 block 2 silenced the instrument (docs/waverider-dsp-silence.md)
    stock_blocks = [b for b in bootstream.walk(stock7).blocks if b.count]
    for what, at, payload in dsp.spans():
        lo, hi = at - dsp.LOAD_ALIAS, at - dsp.LOAD_ALIAS + len(payload)
        assert 0x2DD52C <= lo and hi <= 0x2E8000, what          # above stock, below a 32 KB DM cache
        assert not (0x300000 <= lo < 0x320000), what            # nothing left in block 2
        for b in stock_blocks:
            assert not (b.target < at + len(payload) and at < b.target + b.count), what


def test_loaded_image_holds_our_bytes(built):
    for what, at, payload in dsp.spans():
        assert bootstream.read_span(built, at, len(payload)) == payload, what


def test_the_six_patches_and_nothing_else_in_the_stock_blocks(stock7, built):
    entry = bootstream.read_span(built, dsp.sw_to_load(dsp.ENTRY_SW), 8)
    assert entry == bytes.fromhex("3e06160000f60100")          # jump 0x16f600 (the block counter) ; nop
    # v0.13: the stock 8-entry lookup stays stock; its base pointer (sw 0x1c2958) moves to
    # a 16-entry copy with the same [-1] guard
    assert struct.unpack("<8I", bootstream.read_span(built, dsp.dm_to_load(dsp.LOOKUP_DM), 32)) == dsp.LOOKUP_STOCK
    n = dsp.MACHINE_TYPES                                        # 16 (v0.26: 17 with a type 16)
    lookup = struct.unpack(f"<{n + 1}I", bootstream.read_span(built, dsp.dm_to_load(dsp.LOOKUP16_DM - 4), 4 * n + 4))
    assert lookup[0] == struct.unpack("<I", bootstream.read_span(stock7, dsp.dm_to_load(dsp.LOOKUP_DM - 4), 4))[0] == 0
    assert lookup[1:7] == (0, 1, 2, 3, 4, 5)
    # the sample machines (8..13) and the Monomachine's (6, 7, 14..) borrow PERC's engine
    # slot; nothing reads past slot 7
    assert dsp.SMP_ENGINE_SLOT == 5
    assert all(lookup[1 + t] == 5 for t in (*dsp.SMP_TYPES, *dsp.MNM_TYPES, dsp.SMEAR_TYPE))
    assert dsp.SMEAR_TYPE == 32 and lookup[1 + 21:1 + 32] == (0,) * 11      # 21..31: no machine here, FM Tone
    assert all(v in (0, k) for k, v in enumerate(lookup[1:])
               if k not in dsp.SMP_TYPES and k not in dsp.MNM_TYPES and k != dsp.SMEAR_TYPE) and max(lookup) <= 7
    assert bootstream.read_span(built, dsp.sw_to_load(dsp.LOOKUP_SITE_SW), 6) == dsp.objects()["lookup_ptr"]
    # the idle loop's back edge, jump (pc,-0x10) at sw 0xb88abb in L2, becomes JUMP 0x16f500
    site = dsp.l2_sw_to_load(dsp.IDLE_SITE_SW)
    assert bootstream.read_span(stock7, site, 6) == bytes.fromhex("3e07ff00f0ff")
    assert bootstream.read_span(built, site, 6) == bytes.fromhex("3e061600" "00f5")
    # the handler's call of the per-block routine: r4 = 0x268438 becomes JUMP 0x16f680
    call = dsp.sw_to_load(dsp.CALL_SITE_SW)
    assert bootstream.read_span(stock7, call, 6) == dsp.CALL_SITE_STOCK
    assert bootstream.read_span(built, call, 6) == dsp.objects()["emark_jump"]
    # the clamp min(R2, 4) stays stock: its R0 = 0x4 parcel pair at sw 0x1c294a
    clamp = dsp.sw_to_load(0x1C294A)
    assert bootstream.read_span(built, clamp, 4) == bootstream.read_span(stock7, clamp, 4) \
        == bytes.fromhex("800f0400")
    # the per-type setup table is not touched
    assert bootstream.read_span(built, 0x8052DB90, 24) == bootstream.read_span(stock7, 0x8052DB90, 24)
    # every stock block's payload differs from stock only at the two patches
    final = bootstream.walk(stock7).final
    head = built[:final.offset]
    diff = [k for k in range(final.offset) if head[k] != stock7[k]]
    entry_off = bootstream.spans(stock7, dsp.sw_to_load(dsp.ENTRY_SW), 8)[0][0]
    look_off = bootstream.spans(stock7, dsp.sw_to_load(dsp.LOOKUP_SITE_SW), 6)[0][0]
    idle_off = bootstream.spans(stock7, dsp.l2_sw_to_load(dsp.IDLE_SITE_SW), 6)[0][0]
    call_off = bootstream.spans(stock7, dsp.sw_to_load(dsp.CALL_SITE_SW), 6)[0][0]
    # v0.25: the driver's call of 0x1c9d3f becomes JUMP wr_pvmix (its two delay slots stay)
    pv = dsp.sw_to_load(dsp.PVMIX_SITE_SW)
    assert bootstream.read_span(stock7, pv, 18) == dsp.PVMIX_SITE_STOCK
    assert bootstream.read_span(built, pv, 18) == dsp.objects()["pvmix_jump"] + dsp.PVMIX_SITE_STOCK[6:]
    pv_off = bootstream.spans(stock7, pv, 6)[0][0]
    # v0.91: the stock reverb core's call becomes JUMP wr_plt (the plate; its two delay slots stay, never reached)
    # v1.17: the engine's call of the click player goes to ours (its two pushes stay), into the buffer after the tap
    ck = dsp.sw_to_load(dsp.CLICK_SITE_SW)
    assert bootstream.read_span(stock7, ck, 18) == dsp.CLICK_SITE_STOCK
    assert bootstream.read_span(built, ck, 18) == dsp.objects()["click_jump"] + dsp.CLICK_SITE_STOCK[6:]
    from dnfw.sampler import machines as SM
    assert SM.MAIN_TAP + 0x100 == SM.CLICK_BUF == dsp.MAIN_TAP_L2 + dsp.MAIN_TAP_BYTES - 0x100
    ck_off = bootstream.spans(stock7, ck, 6)[0][0]
    pl = dsp.l2_sw_to_load(dsp.PLATE_SITE_SW)
    assert bootstream.read_span(stock7, pl, 18) == dsp.PLATE_SITE_STOCK
    assert bootstream.read_span(built, pl, 18) == dsp.objects()["plate_jump"] + dsp.PLATE_SITE_STOCK[6:]
    assert len(dsp.objects()["plate_jump"]) == 6
    pl_off = bootstream.spans(stock7, pl, 6)[0][0]
    # v1.05 (audit F28): the audio task's skip, IF NOT SZ JUMP (PC, 0xa), becomes IF NOT SZ JUMP wr_slip
    sl = dsp.sw_to_load(dsp.SLIP_SITE_SW)
    assert bootstream.read_span(stock7, sl, 6) == dsp.SLIP_SITE_STOCK
    assert bootstream.read_span(built, sl, 6) == dsp.objects()["slip_jump"] == bytes.fromhex("3006 1600 c0f6".replace(" ", ""))
    sl_off = bootstream.spans(stock7, sl, 6)[0][0]
    allowed = (set(range(entry_off, entry_off + 8)) | set(range(look_off, look_off + 6))
               | set(range(idle_off, idle_off + 6)) | set(range(call_off, call_off + 6))
               | set(range(pv_off, pv_off + 6)) | set(range(pl_off, pl_off + 6))
               | set(range(sl_off, sl_off + 6)) | set(range(ck_off, ck_off + 6)))
    for site, _stock_b, _ours in dsp.fxrest_jumps():      # v1.17: the three send effects' calls (their bytes: the test below)
        off = bootstream.spans(stock7, dsp.sw_to_load(site), 6)[0][0]
        allowed |= set(range(off, off + 6))
    from dnfw.sampler import machines as SMT
    if SMT.STEREO:                              # stereo: each stage call and the three sum hooks
        for site, stock_b, ours in dsp.stereo_jumps():
            at = dsp.sw_to_load(site)
            assert bootstream.read_span(stock7, at, 6) == stock_b
            assert bootstream.read_span(built, at, 6) == ours
            off = bootstream.spans(stock7, at, 6)[0][0]
            allowed |= set(range(off, off + 6))
    assert diff and set(diff) <= allowed


def test_ddr_spans_are_clear_of_the_stock_image_and_the_engine():
    from dnfw.md import core as MDK
    from dnfw.perc import machines as PM
    ddr = dsp.ddr_spans()
    # the Monomachine's scratch and state (zeros; v0.26: RESONATOR's and CZ's state and
    # tables went), PING's and PERC's tables (v0.27: SHFT's and GRAN's, GRAN's buffers went);
    # Waverider's wavetables went in v0.11. v0.26: the Machinedrum's shipped tables (the
    # host's pitch table, zpack) are not in the image: the ColdFire sends them at power-on.
    # v0.45: PING's tables went with PING
    assert [a for _, a, _ in ddr] == [dsp.SHFT_TABLES_DDR,                      # v0.31: AMD's sine
                                      dsp.PERC_TABLES_DDR,                      # v1.17: 2^x, its first octave; then tan
                                      dsp.PERC_TABLES_DDR + 4 * PM.EXP2_N,
                                      dsp.WORST_DDR,                            # v1.06: the machines' worst blocks
                                      dsp.MD_TABLES_DDR,
                                      dsp.MD_DELAY_DDR,                         # v0.32: P-I's lines, zeroed
                                      dsp.SMP_POOL_DDR, dsp.SMP_POOL_DDR + 8,   # v0.17: the MD's
                                      dsp.PLATE_DDR]                            # v0.91: the plate's state header
    assert not any(ddr[-1][2]) and not any(ddr[-2][2])   # the plate's header; the pool's rest
    assert not any(ddr[4][2]) and not any(ddr[5][2])      # the MD's tables (the DSP fills them), P-I's lines
    assert dsp.MD_TABLES_DDR + len(ddr[4][2]) <= dsp.MD_DELAY_DDR
    # v1.06 (audit F27, F29): the worst-block table, after PERC's tables and before the MD's
    from dnfw.perc import costs as PC
    assert ddr[3][2] == PC.table_bytes() and ddr[2][1] + len(ddr[2][2]) <= dsp.WORST_DDR
    assert dsp.WORST_DDR + 4 * PC.WORDS <= dsp.MD_TABLES_DDR
    # v0.32: the voices' working state in L2 (zeros), inside the room proven on units
    from dnfw.perc import live as PL
    L = PL.layout()
    l2 = {a: p for _, a, p in dsp.l2_spans()}
    assert L.md.state == dsp.MD_STATE_L2 and L.md.mnm.scratch == dsp.MNM_SCRATCH_L2
    assert L.md.delay == dsp.MD_DELAY_DDR                 # not state + 1 MB: L2 has no room for it
    if dsp.MD_STATE_L1:                        # fresh-eyes: the slots in L1, zeros in the shared tail's padded span
        l1 = {n: (a, p) for n, a, p in dsp.spans()}
        ta, tp = l1["ping.asm (wr_ping: the shared tail)"]
        lo = dsp.dm_to_load(dsp.MD_STATE_L2) - ta
        assert 0 < lo and lo + 16 * MDK.MD_STRIDE <= len(tp) and not any(tp[lo:lo + 16 * MDK.MD_STRIDE])
        assert dsp.MD_STATE_L2 + 16 * MDK.MD_STRIDE <= dsp.MNM_RENDER_DM and dsp.MD_STATE_L2 not in l2
        assert any(tp[:lo]) and not any(tp[lo - 64:lo])       # the tail's code ends well below them
    else:
        assert not any(l2[dsp.MD_STATE_L2]) and len(l2[dsp.MD_STATE_L2]) == 16 * MDK.MD_STRIDE
        assert dsp.MD_STATE_L2 + 16 * MDK.MD_STRIDE <= dsp.MNM_SCRATCH_L2 and 0x20088400 <= dsp.MD_STATE_L2
    assert not any(l2[dsp.MNM_SCRATCH_L2]) and dsp.MNM_SCRATCH_L2 + dsp.MNM_SCRATCH_BYTES <= 0x200B0000
    # v0.43: the Monomachine render scratch in L1, after GRAN's state, inside the region (zeros
    # at boot: the region's tail is padding), its bookkeeping still in L2
    from dnfw.mnm import core as MNC
    m = L.md.mnm
    assert m.render == dsp.MNM_RENDER_DM and m.IN == dsp.MNM_RENDER_DM and m.scratch == dsp.MNM_SCRATCH_L2
    assert dsp.GRAN_STATE_DM + 16 * dsp.GRAN_STATE_STRIDE <= dsp.MNM_RENDER_DM
    assert MNC.RENDER_BYTES <= dsp.MNM_RENDER_BYTES and dsp.MNM_RENDER_DM + dsp.MNM_RENDER_BYTES <= dsp.REGION[1]
    assert all(dsp.MNM_RENDER_DM <= a < dsp.MNM_RENDER_DM + MNC.RENDER_BYTES
               for a in (m.IN, m.XB, m.YB, m.COEF, m.BUF, m.MIX, m.W1, m.W2, *m.W.values(), *m.DG.values()))
    tail = [(a, len(pl)) for _, a, pl in dsp.spans()]
    assert any(a <= dsp.dm_to_load(dsp.MNM_RENDER_DM) and dsp.dm_to_load(dsp.MNM_RENDER_DM + dsp.MNM_RENDER_BYTES) <= a + n
               for a, n in tail)
    # v0.75: the P-I machines' block scratch in L1, after the Monomachine's render scratch, inside
    # the region (zeros at boot, as that is); the delay lines still in DDR
    assert L.md.pi == dsp.PI_SCRATCH_DM == dsp.MNM_RENDER_DM + dsp.MNM_RENDER_BYTES
    assert 4 * MDK.PI_SCRATCH_WORDS <= dsp.PI_SCRATCH_BYTES and dsp.PI_SCRATCH_DM + dsp.PI_SCRATCH_BYTES <= dsp.REGION[1]
    assert L.md.delay == dsp.MD_DELAY_DDR
    assert any(a <= dsp.dm_to_load(dsp.PI_SCRATCH_DM) and dsp.dm_to_load(dsp.PI_SCRATCH_DM + dsp.PI_SCRATCH_BYTES) <= a + n
               for a, n in tail)
    # v0.17: the sample pool's directory begins with its magic, and holds nothing (the
    # +Drive's samples are loaded in; the test sounds are gone)
    assert struct.unpack_from("<II", ddr[-3][2]) == (0x31504D53, 0)
    # the stock stream loads DDR to 0x8052fbe0 and init writes up to 0x80530be8
    # (scripts/sharc_ddr_ceiling.py); ours start 16 MB in
    assert min(a for _, a, _ in ddr) >= dsp.DDR_FLOOR > 0x80530BE8


def test_perc_code_is_in_l2_above_the_stock_image_and_below_the_uncached_window(stock7, built):
    # scripts/sharc_l2_ceiling.py (2026-10-20, a fresh engine init and every stock machine):
    # nothing reads or writes L2 above the image's end, 0x2008823c
    # v0.13: the sample machines' code follows PERC's span
    spans = dsp.l2_spans()
    data = spans[2:]                             # v0.32: the voices' state, zeros, below the code
    spans = spans[:2]
    assert [(at, len(pl)) for _, at, pl in spans] == [(dsp.PERC_L2_LOAD, dsp.PERC_L2_SPAN),
                                                      (dsp.SMP_L2_LOAD, dsp.SMP_L2_SPAN)]
    for _w, at, payload in data:
        assert dsp.L2_IMAGE_END + 0x10000 <= at and at + len(payload) <= dsp.PERC_L2_LOAD
        assert bootstream.read_span(built, at, len(payload)) == payload
    assert dsp.SMP_L2_LOAD == 0x200B0000 and dsp.SMP_L2_LOAD + dsp.SMP_L2_SPAN <= dsp.PERC_L2_LOAD   # v1.08: the stereo line's place
    for _w, at, payload in data:                 # v1.08: no data span inside the sample machines' code
        assert at + len(payload) <= dsp.SMP_L2_LOAD or at >= dsp.SMP_L2_LOAD + dsp.SMP_L2_SPAN
    for (what, at, payload), name in zip(spans, ("perc", "smp")):
        code = dsp.objects()[name]
        payload_code = payload
        assert payload_code[:len(code)] == code and not any(payload_code[len(code):])
        assert len(payload_code) - len(code) >= 64
        assert dsp.L2_IMAGE_END + 0x10000 <= at and at + len(payload) <= dsp.L2_NOCACHE - 0x10000
        assert bootstream.read_span(built, at, len(payload)) == payload
    for b in bootstream.walk(stock7).blocks:
        if b.count and 0x20000000 <= b.target < 0x20100000:
            assert b.target + b.count <= dsp.L2_IMAGE_END
    assert dsp.PERC_SW == 0xBE0000 and dsp.l2_sw_to_load(dsp.PERC_SW) == dsp.PERC_L2_LOAD
    assert dsp.SMP_SW == 0xBD8000 and dsp.l2_sw_to_load(dsp.SMP_SW) == dsp.SMP_L2_LOAD   # v1.08 (0xbf2000 v0.59..v1.07, 0xbf1800 before)


def test_the_region_is_written_end_to_end_and_code_is_nop_padded():
    sp = dsp.spans()
    at = [a - dsp.LOAD_ALIAS for _, a, _ in sp]
    ends = [a - dsp.LOAD_ALIAS + len(p) for _, a, p in sp]
    assert at[0] == dsp.REGION[0] and ends[-1] == dsp.REGION[1]
    assert all(e == a for e, a in zip(ends, at[1:]))           # no unwritten gap
    obj = dsp.objects()
    code_spans = [x for x in sp if "asm" in x[0]]
    assert len(code_spans) == 5       # (the type lookup is data, not code; v0.26: RESONATOR, CZ gone; v0.27: GRAN; v1.05: page_slip)
    # v0.11: Waverider's reader, loop and osc 2 are gone (their room is zeros); PERC is in L2
    for (what, _, payload), code in zip(code_spans, (obj["idle_load"], obj["block_count"], obj["entry_mark"],
                                                     obj["page_slip"], obj["ping"])):
        assert payload[:len(code)] == code
        assert len(payload) - len(code) >= 64 and not any(payload[len(code):]), what


def test_the_idle_only_stream_is_stock_but_the_stub(stock7):
    """section7_idle_only: the stock engine with the idle stub and nothing of Waverider."""
    built = dsp.section7_idle_only(stock7)
    w = bootstream.walk(built)
    assert w.complete and w.stopped_at == len(built)
    site = dsp.l2_sw_to_load(dsp.IDLE_SITE_SW)
    assert bootstream.read_span(built, site, 6) == bytes.fromhex("3e061600" "00f5")
    # idle-only: the handler's call of the per-block routine stays stock
    assert bootstream.read_span(built, dsp.sw_to_load(dsp.CALL_SITE_SW), 6) == dsp.CALL_SITE_STOCK
    code = dsp.objects()["idle_load"]
    assert bootstream.read_span(built, dsp.dm_to_load(dsp.IDLE_DM), len(code)) == code
    assert bootstream.read_span(built, dsp.dm_to_load(dsp.IDLE_STATE_DM), 0x20) == bytes(0x20)
    # none of Waverider: the entry and the lookup stay stock
    assert bootstream.read_span(built, dsp.sw_to_load(dsp.ENTRY_SW), 8) == dsp.ENTRY_STOCK
    lookup = struct.unpack("<8I", bootstream.read_span(built, dsp.dm_to_load(dsp.LOOKUP_DM), 32))
    assert lookup == dsp.LOOKUP_STOCK
    final = bootstream.walk(stock7).final
    diff = [k for k in range(final.offset) if built[k] != stock7[k]]
    idle_off = bootstream.spans(stock7, site, 6)[0][0]
    assert diff and set(diff) <= set(range(idle_off, idle_off + 6))


def test_the_idle_stub_is_placed_and_returns_where_its_source_says():
    """idle_load.asm: its skip lands on wr_idle_out, it returns to the idle loop's top,
    and its variables sit in the state block's free tail, clear of the render loop's."""
    spec = json.loads((SHARC / "idle_load.json").read_text(encoding="utf-8"))
    assert int(spec["load_sw"], 16) == dsp.IDLE_SW == 0x16F500
    be = bytes.fromhex(spec["object_parcels_be"])
    offs = spec["instruction_offsets"]
    src = [ln.split("//", 1)[0].strip() for ln in (SHARC / "idle_load.asm").read_text().splitlines()]
    src = [c for c in src if c and not c.startswith(".") and not c.endswith(":")]
    at = {c: dsp.IDLE_SW + o // 2 for c, o in zip(src, offs)}
    assert at["R8 = DM(0x2de100);"] == 0x16F57B                   # wr_idle_out.
    assert at["R8 = DM(0x2de10c);"] == 0x16F55A                   # wr_idle_after.
    assert be[offs[src.index("IF GE JUMP 0x16f53d;")]:][:6].hex() == "06220016f53d"
    assert at["R11 = DM(0x2de13c);"] == 0x16F53D                  # wr_idle_busy.
    assert be[offs[-1]:].hex() == "063e00b88aab" and dsp.IDLE_RETURN_SW == 0xB88AAB
    # its DM: 0x2de100..0x2de13f, inside the state block, after PERC's scratch, before PERC's state
    from dnfw.perc import machines as PM
    assert dsp.PERC_SCRATCH_DM + 4 * len(PM.SC_WORDS) <= dsp.IDLE_STATE_DM
    assert dsp.IDLE_STATE_DM + dsp.IDLE_STATE_BYTES <= dsp.STATE_DM + dsp.STATE_BYTES == dsp.PERC_STATE_DM
    stores = {c for c in src if c.startswith("DM(")}
    assert stores <= {"DM(0x2de100) = R8;", "DM(0x2de104) = R9;", "DM(0x2de108) = R10;", "DM(0x2de134) = R11;",
                      "DM(0x2de114) = R9;", "DM(0x2de10c) = R8;", "DM(0x2de110) = R9;",
                      "DM(0x2de128) = R9;", "DM(0x2de12c) = R9;",
                      "DM(0x2c49d4) = R9;", "DM(0x2c59d4) = R9;", "DM(0x2c49dc) = R9;", "DM(0x2c59dc) = R9;",
                      "DM(0x2c49e0) = R9;", "DM(0x2c59e0) = R9;"}


def test_the_block_counter_goes_on_to_perc():
    spec = json.loads((SHARC / "block_count.json").read_text(encoding="utf-8"))
    assert int(spec["load_sw"], 16) == dsp.COUNT_SW == 0x16F600
    be = bytes.fromhex(spec["object_parcels_be"])
    assert be[spec["instruction_offsets"][-1]:].hex() == "063e00be0000"   # JUMP 0xbe0000, PERC in L2 (v0.11)
    src = [ln.split("//", 1)[0].strip() for ln in (SHARC / "block_count.asm").read_text().splitlines()]
    stores = {c for c in src if c.startswith("DM(")}
    assert stores == {"DM(0x2de11c) = R8;", "DM(0x2de120) = R9;", "DM(0x2de118) = R8;",
                      "DM(0x2c49d8) = R8;", "DM(0x2c59d8) = R8;", "DM(0x2de124) = R8;"}
    assert dsp.IDLE_STATE_DM + dsp.IDLE_STATE_BYTES >= 0x2DE124 and dsp.IDLE_STATE_DM + dsp.IDLE_STATE_BYTES <= dsp.PERC_STATE_DM


def test_the_entry_mark_does_the_displaced_load_and_returns_to_the_call():
    # audit F48, trial AB: entry_mark jumps on to park.asm, which does the displaced load and jumps back to the cjump
    spec = json.loads((SHARC / "entry_mark.json").read_text(encoding="utf-8"))
    assert int(spec["load_sw"], 16) == dsp.EMARK_SW == 0x16F680
    be = bytes.fromhex(spec["object_parcels_be"])
    offs = spec["instruction_offsets"]
    src = [ln.split("//", 1)[0].strip() for ln in (SHARC / "entry_mark.asm").read_text().splitlines()]
    assert f"JUMP {dsp.PARK_SW:#x};" in src and len(be) - offs[-1] == 6
    assert {c for c in src if c.startswith("DM(")} == {"DM(0x2de138) = R9;", "DM(0x2de13c) = R9;"}
    assert dsp.IDLE_STATE_DM + dsp.IDLE_STATE_BYTES >= 0x2DE140
    park = json.loads((SHARC / "park.json").read_text(encoding="utf-8"))
    assert int(park["load_sw"], 16) == dsp.PARK_SW
    pbe = bytes.fromhex(park["object_parcels_be"])
    po = park["instruction_offsets"]
    assert pbe[po[-1]:].hex() == "063e001c9fbc"                     # JUMP 0x1c9fbc, the cjump
    assert sharc_object.load_bytes(pbe[po[-2]:po[-1]]) == dsp.CALL_SITE_STOCK  # r4 = 0x268438, as stock


def test_park_saves_what_it_writes_and_writes_only_its_state_and_the_frame_words():
    # audit F48, trial AB: R4 (the displaced load) aside, every register park.asm writes is saved first and restored;
    # its stores go to its own L2 state or, through I0 (R12, the frame source), to the frame's machine words 37..44
    import re
    lines = _code_lines("park")
    saved = {m.group(1) for ln in lines for m in [re.match(r"DM\(0x[0-9a-f]+\) = (R\d+);", ln)] if m}
    written = {m.group(1) for ln in lines for m in [re.match(r"([RFI]\d+) =", ln)] if m}
    written = {("R" + w[1:]) if w[0] == "F" else w for w in written} - {"R4"}
    assert written - {"I0", "I4"} <= saved and {"I0", "I4"} <= written
    assert "R12 =" not in " ".join(lines)
    lo, hi = dsp.PARK_STATE_L2, dsp.PARK_STATE_L2 + dsp.PARK_STATE_BYTES
    for ln in lines:
        m = re.match(r"DM\((0x[0-9a-f]+)\) =", ln)
        if m:
            assert lo <= int(m.group(1), 16) < hi, ln
    assert dsp.PARK_L2_LOAD >= dsp.SMP_L2_LOAD + dsp.SMP_L2_SPAN and dsp.PARK_STATE_L2 + dsp.PARK_STATE_BYTES <= dsp.FXR_L2_LOAD <= dsp.PERC_L2_LOAD


def _code_lines(name):
    lines = [ln.split("//", 1)[0].strip() for ln in (SHARC / f"{name}.asm").read_text().splitlines()]
    return [ln for ln in lines if ln and not ln.startswith(".") and not ln.endswith(":")]


def test_smear_hands_on_to_ping_and_writes_only_saved_registers():
    """2026-12-26: PERC -> the sample machines -> SMEAR -> PING. SMEAR post-modifies I0, I3 and I5, so it makes their L
    registers 0 (no circular buffer) and puts back what it found; every other register it writes is saved by PERC"""
    import re
    lines = _code_lines("smear")
    assert [ln for ln in lines if ln.startswith("JUMP 0xb") or ln.startswith("JUMP 0x1")].count(f"JUMP {dsp.PING_SW:#x};") == 1
    at = dsp.smear_layout().LSAVE
    for k, r in enumerate(("L0", "L3", "L5")):
        assert lines[2 * k:2 * k + 2] == [f"DM({at + 4 * k:#x}) = {r};", f"{r} = 0;"]
        assert lines.count(f"{r} = DM({at + 4 * k:#x});") == 1
    end = lines.index(f"JUMP {dsp.PING_SW:#x};")
    # and the guard's mark of our voices' end, SMEAR being the last (never in smp.asm as well: its time would be the stock's)
    from dnfw.perc import guard as G
    mark = f"DM({G.OURS_END:#x}) ="
    marks = [k for k, ln in enumerate(lines) if ln.startswith(mark)]
    assert marks and marks[-1] < end and not any(ln.startswith(mark) for ln in _code_lines("smp"))
    end = max(k for k, ln in enumerate(lines) if ln == f"L5 = DM({at + 8:#x});") + 1
    assert lines[end - 3:end] == [f"{r} = DM({at + 4 * k:#x});" for k, r in enumerate(("L0", "L3", "L5"))]
    for ln in lines:
        m = re.match(r"(I|M|L|B)(\d+) =", ln)
        if m:
            assert f"{m.group(1)}{m.group(2)}" in ("I0", "I1", "I2", "I3", "I4", "I5", "I12", "L0", "L3", "L5"), ln
        assert not re.search(r"\b(R1[6-9]|R[2-9]\d|F1[6-9]|USTAT|MODE1|MODE2|LCNTR)\b", ln), ln
    assert not any(re.search(r"\bCALL\b|\bDO\b|\bRTS\b", ln) for ln in lines)


def test_smp_hands_on_to_smear_and_writes_only_saved_registers():
    # v0.13: PERC -> the sample machines -> (2026-12-26) SMEAR -> (v0.26) PING, whose tail restores what PERC saved
    lines = _code_lines("smp")
    assert f"JUMP {dsp.SMEAR_SW:#x};" in lines and f"JUMP {dsp.PING_SW:#x};" not in lines
    import re
    for ln in lines:
        m = re.match(r"(I|M|L|B)(\d+) =", ln)
        if m:
            # v0.18: I0 (the DT2 decimator's coefficients), I3 (its interpolator's row) and I5
            # (its state): saved by PERC; used only pre-modified, DM(k, In), which no circular
            # buffer (L) touches
            assert f"{m.group(1)}{m.group(2)}" in ("I0", "I1", "I2", "I3", "I4", "I5", "I12"), ln
        assert not re.search(r"\b(R1[6-9]|R[2-9]\d|F1[6-9]|USTAT|MODE1|MODE2|LCNTR)\b", ln), ln
        assert not re.search(r"DM\(I[035], M", ln), ln
    assert not any(re.search(r"\bCALL\b|\bDO\b|\bRTS\b", ln) for ln in lines)


def test_perc_saves_what_ping_restores_and_hands_on_to_resonator():
    lines = _code_lines("perc")
    regs = [f"R{k}" for k in range(16)] + ["I0", "I1", "I2", "I3", "I4", "I5", "I12", "M0", "M1", "M2", "M3", "M4"]
    assert lines[:len(regs)] == [f"DM({0x2DDE00 + 4 * k:#x}) = {r};" for k, r in enumerate(regs)]
    assert f"JUMP {dsp.SMP_SW:#x};" in lines
    # only the registers saved there are written (and no M, L, B or DAG2 other than I12)
    import re
    for ln in lines:
        m = re.match(r"(I|M|L|B)(\d+) =", ln)
        if m:
            # v0.17: I3 (a slot's Machinedrum words) and I5 (a machine's output), both saved
            # (v0.24: and I0, the P-I machines', saved with the rest)
            assert f"{m.group(1)}{m.group(2)}" in ("I0", "I1", "I2", "I3", "I4", "I5", "I12"), ln
    assert not any(re.search(r"\bCALL\b|\bDO\b|\bRTS\b", ln) for ln in lines)


def test_no_source_is_left_with_its_branch_targets_unresolved():
    # v0.28: ping.asm regenerated without scripts/sharc_resolve_jumps.py assembled with
    # JUMP 0x0 throughout (the SHARC runner caught it); every shipped source is resolved
    import re
    for name in ("perc", "smp", "smear", "ping", "block_count", "pvmix", "entry_mark", "idle_load"):
        src = (SHARC / f"{name}.asm").read_text(encoding="utf-8")
        assert not re.search(r"JUMP\s+0x0;|=\s*0x0;\s*// return address", src), name


def test_every_branch_to_a_label_lands_inside_its_own_code():
    # v0.28: the sample span grew, pvmix moved, and its jumps still named the old place
    # (the gate's runner caught it): a `JUMP 0x.. // -> label.` lands in its own object
    import json
    import re
    for name in ("perc", "smp", "smear", "ping", "pvmix", "block_count"):
        spec = json.loads((SHARC / f"{name}.json").read_text(encoding="utf-8"))
        lo = int(spec["load_sw"], 16) if isinstance(spec["load_sw"], str) else spec["load_sw"]
        hi = lo + len(bytes.fromhex(spec["object_parcels_be"])) // 2
        src = (SHARC / f"{name}.asm").read_text(encoding="utf-8")
        for m in re.finditer(r"JUMP\s+(0x[0-9a-fA-F]+);\s*//\s*->\s*\w+\.", src):
            assert lo <= int(m.group(1), 16) < hi, (name, m.group(0))


def test_the_voice_order_lives_in_the_monomachine_scratch_tail():
    # v0.29: the slots' keys, costs and order (dnfw.perc.program) in the Monomachine
    # scratch's free tail, past what dnfw.mnm.core uses, inside the scratch span
    from dnfw.perc import program as PP
    from dnfw.perc import live as PL
    L = PL.layout()
    assert PP.MNM_SCRATCH == dsp.MNM_SCRATCH_L2 == L.md.mnm.scratch
    used = max(L.md.mnm.DG.values()) + 4
    assert used <= PP.MNM_SCRATCH + PP.MNM_KEYS_OFF
    assert PP.MNM_SCRATCH + PP.SMP_I + 4 <= dsp.MNM_SCRATCH_L2 + dsp.MNM_SCRATCH_BYTES


def test_the_voice_order_words_in_l1_sit_after_the_shared_tail_and_load_as_zeros():
    """2026-12-19 (audit pass 19): KEYS .. SMP_I at dsp.ORD_DM, past the shared tail's code (ping.asm) and inside its
    zero-padded span, before the next thing of ours; every address the program uses for them is in that range"""
    from dnfw.perc import program as PP
    from dnfw.perc import live as PL
    assert PP.ORD_L1 and PP.ORD_DM == dsp.ORD_DM
    spans = {what: (at, at + len(b)) for what, at, b in dsp.spans()}
    tail = [v for k, v in spans.items() if k.startswith("ping.asm")][0]
    lo, hi = dsp.dm_to_load(PP.ORD_DM), dsp.dm_to_load(PP.ORD_DM + PP.ORD_END - PP.ORD_FIRST)
    assert tail[0] <= lo and hi <= tail[1]
    assert PP.ORD_DM + PP.ORD_END - PP.ORD_FIRST <= 0x2E0800          # the room before fresh-eyes' ST_L1 (stereo line)
    L = PL.layout()
    for off in (PP.MNM_KEYS_OFF, PP.MNM_COSTS_OFF, PP.ORDER_OFF, PP.RANK_U, PP.RANK_N, PP.PERC_I, PP.SMP_I):
        assert PP.ORD_DM <= PP.ordw(L, off) < PP.ORD_DM + 0xD0
    assert PP.ORDER == PP.ordw(L, PP.ORDER_OFF) and PP.SMP_I_ADDR == PP.ordw(L, PP.SMP_I)


def test_every_table_perc_reads_is_loaded_by_a_span():
    """v0.31: v0.28 dropped SHFT's tables, and with them the sine PERC's amp modulation
    reads (L.sin): AMD then read whatever the DDR held, and on the instrument any AMD above
    0 silenced everything until a reboot. Every table PERC's program reads must lie inside
    a span the image loads, byte for byte the model's."""
    from dnfw.perc import live as PL, machines as PM
    from dnfw.shft import live as SL
    L = PL.layout()
    spans = [(a, a + len(b), b) for _, a, b in dsp.ddr_spans()]

    def loaded(lo, data):
        for a, z, b in spans:
            if a <= lo and lo + len(data) <= z:
                return b[lo - a:lo - a + len(data)] == data
        return False
    sdata, at = SL.tables_bytes()
    assert loaded(L.sin, sdata[at["sin"]:at["sin"] + 4 * (SL.SIN_N + 1)]), "PERC's sine (AMD) is not loaded"
    pdata, _ = PM.tables_bytes()
    # v1.17: 2^x ships as its first octave, and PERC's first block doubles it up to the whole table (test below)
    n = 4 * PM.EXP2_N
    assert loaded(L.tables, pdata[:4 * PM.EXP2_SEEDS]) and loaded(L.tables + n, pdata[n:]), "PERC's tables are not loaded"


def _table_run(ready_at_start, broken, send_at, blocks, cleared=0):
    """table_fill over BLOCKS blocks: zpack as BROKEN (from before the restart) until the ColdFire's own arrives at block
    SEND_AT, with its ready word -> the decoded words"""
    import struct
    from dnfw.md import core as K
    from dnfw.perc import live as PL
    from dnfw.perc.dsl import Mem, Prog
    from dnfw.sampler import machines as SM
    L = PL.layout().md
    data, base = K.tables_bytes(), L.T[K.SHIPPED]
    m = {base + k: struct.unpack_from("<I", data, k)[0] for k in range(0, len(data), 4)}
    good = dict(m)
    if broken:
        m[L.T["zpack"] + 40] ^= 1 << 20         # one bit, early in the packed differences
    m[L.ready] = ready_at_start
    m[L.C["rdy"]] = cleared
    mem = Mem(lambda a: m.get(a, 0))
    p = Prog("run", mem=mem)
    for n in range(blocks):
        if n == send_at:
            for a, v in good.items():
                mem.put(a, v)
            mem.put(L.ready, SM.TABLE_MAGIC)
        K.table_fill(p, L)
    return {a: v for a, v in mem.w.items() if L.tables <= a < L.T[K.SHIPPED]}


def test_a_ready_word_left_from_before_a_restart_is_cleared():
    """GitHub issue 11 (2026-12-30): DDR can outlive a restart. The DSP's first block clears the tables' ready word, so it
    decodes only what the ColdFire has sent this time; with the word left standing (control) it decodes the old zpack,
    and one wrong bit there stays wrong in the words after it, the good tables' arrival notwithstanding."""
    from dnfw.md import core as K
    from dnfw.perc import live as PL
    from dnfw.sampler import machines as SM
    L = PL.layout().md
    lo, hi = dsp.STATE_DM, dsp.STATE_DM + dsp.STATE_BYTES
    assert lo <= L.C["rdy"] < hi, "its own flag loads as zero with the scratch"
    n = K.Z_N // K.Z_PER_BLOCK
    want = _table_run(SM.TABLE_MAGIC, False, -1, n, cleared=1)
    assert len(want) >= K.Z_N
    assert _table_run(SM.TABLE_MAGIC, True, 5, n + 5) == want
    bad = _table_run(SM.TABLE_MAGIC, True, n, n + 5, cleared=1)
    assert sum(bad[a] != want[a] for a in want) > 100, "the control: a stale word decodes the old tables"


def test_v117_the_send_effects_calls_and_their_wrapper(stock7):
    """fxrest.asm: at stock's three calls (their bytes checked), in L2 clear of everything, its records as it loads, every
    register but the C runtime's scratch saved, every effect jumped to with its arguments"""
    from dnfw.waverider import dsp, fxrest as FX
    jumps = dsp.fxrest_jumps()
    assert [j[0] for j in jumps] == [0x1C1BE1, 0x1C1C58, 0x1C1D11]
    for (_site, sj, ours), e in zip(jumps, FX.EFFECTS):
        assert len(sj) == len(ours) == 6 and sj != ours
    out = dsp.section7(stock7)
    for site, sj, ours in jumps:
        assert bootstream.read_span(stock7, dsp.sw_to_load(site), 6) == sj
        assert bootstream.read_span(out, dsp.sw_to_load(site), 6) == ours
    spans = {w: (a, p) for w, a, p in dsp.l2_spans()}
    (at, payload), = [v for w, v in spans.items() if w.startswith("fxrest.asm")]
    assert at == dsp.FXR_L2_LOAD == FX.LOAD == dsp.PARK_STATE_L2 + dsp.PARK_STATE_BYTES and at + len(payload) <= dsp.PERC_L2_LOAD
    state = payload[FX.ROOM:]
    for k, e in enumerate(FX.EFFECTS):
        w = struct.unpack_from("<16I", state, FX.rec(k) - FX.STATE)
        assert w[FX.R_AGE] == w[FX.R_COST] == 0 and w[FX.R_NEED] == e.need and w[FX.R_IN] == e.inp
        assert w[FX.R_OUT] == e.out and w[FX.R_COUNT] == e.count and w[FX.R_HEARD] == e.heard
        assert FX.R_SET + e.count <= 16
    lines = _code_lines("fxrest")
    written = {m.group(1) for ln in lines for m in [re.match(r"\s*[RF](\d+) = ", ln)] if m}
    assert written <= {"0", "1", "2", "4", "8", "12"}, written
    assert {m.group(0) for ln in lines for m in [re.match(r"I\d+ = ", ln.strip())] if m} <= {"I0 = ", "I4 = ", "I12 = "}
    for e in FX.EFFECTS:
        assert any(f"JUMP {e.stock:#x};" in ln for ln in lines)
    assert f"JUMP {dsp.FXR_SW:#x};" in _code_lines("plate")          # (plate.asm is written by hand: its way out is wr_fxrest)
    # each longer than what it could still play: the delay's line, the plate's pre-delay and tank, in blocks
    assert FX.DELAY.need > 524288 // 32 and FX.REVERB.need > (16384 + 24000) // 32 and FX.CHORUS.need > 1280 // 32


def test_v117_the_2x_table_is_exact_doublings_of_what_ships():
    from dnfw.perc import machines as PM
    t = PM.table_exp2()
    assert len(t) == PM.EXP2_N and all(t[k + PM.EXP2_SEEDS] == 2 * t[k] for k in range(PM.EXP2_N - PM.EXP2_SEEDS))


def test_v117_touching_spans_are_joined_and_nothing_else():
    """_joined: the same bytes at the same addresses, one run where spans touch, a gap never filled"""
    from dnfw.waverider import dsp
    got = dsp._joined([("c", 0x30, b"cc"), ("a", 0x10, b"aa" * 4), ("b", 0x18, bytes(8)), ("d", 0x34, b"d")])
    assert got == [(0x10, b"a" * 8 + bytes(8)), (0x30, b"cc"), (0x34, b"d")]
    spans = dsp.spans() + dsp.ddr_spans() + dsp.l2_spans()
    joined = dsp._joined(spans)
    mem = {at + k: v for at, p in joined for k, v in enumerate(p) if v}
    assert sum(len(p) for _, p in joined) == sum(len(p) for _, _, p in spans)
    assert mem == {at + k: v for _, at, p in spans for k, v in enumerate(p) if v}


def test_v037_the_recorders_main_tap_is_one_place():
    """the tap pvmix fills and the recorder's MAIN reads: one address, in the DSP's map,
    in proven L2, past the DPRO tables' room"""
    from dnfw.sampler import machines as SM
    from dnfw.waverider import dsp
    assert SM.MAIN_TAP == dsp.MAIN_TAP_L2 == dsp.MNM_DT_L2 + dsp.MNM_DT_BYTES
    assert 0x20088400 <= dsp.MAIN_TAP_L2 and dsp.MAIN_TAP_L2 + dsp.MAIN_TAP_BYTES <= 0x200B0000


def test_the_plate_reverb_places_overlap_nothing():
    """v0.91: the plate's L1 words, L2 code, saved registers and short lines, and DDR state and long lines lie in
    room nothing else of ours uses, and the program uses exactly those (its sizes from the model)"""
    from dnfw.plate import live as PLV
    w0, w1 = dsp.PLATE_WORDS_DM
    assert dsp.PI_SCRATCH_DM + dsp.PI_SCRATCH_BYTES <= w0 and w1 <= dsp.REGION[1]
    code = dsp.objects()["plate"]
    assert dsp.SMP_TABLES_L2 + dsp.SMP_TABLES_BYTES <= dsp.PLATE_L2_LOAD
    assert dsp.PLATE_L2_LOAD + len(code) + 256 <= dsp.PLATE_SAVE_L2 and dsp.PLATE_SAVE_L2 + 4 * 29 <= 0x200B0000
    # t9: the short lines moved from 0x20098400 (now the stereo R pass's room) to between the plate's code (and its
    # 256 bytes of NOPs) and its saved registers; they must clear the code, the registers, the stereo room and
    # every other L2 span of ours
    from dnfw.sampler import stereo as ST
    lo, hi = dsp.PLATE_LINES_L2, dsp.PLATE_LINES_L2 + dsp.PLATE_LINES_BYTES
    assert dsp.L2_IMAGE_END + 0x10000 <= lo
    assert dsp.PLATE_L2_LOAD + len(code) + 256 <= lo and hi <= dsp.PLATE_SAVE_L2
    assert hi <= ST.CODE_L2 or lo >= ST.DATA_L2 + ST.DATA_BYTES
    for w, at, p in dsp.l2_spans():
        if "plate" not in w:
            assert at + len(p) <= lo or at >= hi, w
    short = ("i0", "i1", "i2", "i3", "a_ap")
    assert sum(PLV.SIZE[n] for n in short) * 4 == dsp.PLATE_LINES_BYTES
    long_words = PLV.TOTAL - sum(PLV.SIZE[n] for n in short)
    # F96: the lines keep the model's offsets, and the clear at the start runs in whole chunks: all it writes is the plate's
    cleared = -(-PLV.TOTAL // PLV.CHUNK) * PLV.CHUNK
    assert long_words < PLV.TOTAL <= cleared
    assert dsp.PLATE_DDR + 0x100 + 4 * cleared == dsp.PLATE_DDR_END, "the clear runs past the plate's memory"
    from dnfw.md import core as MDK
    md_end = dsp.MD_DELAY_DDR + 16 * MDK.PI_DELAY_STRIDE
    assert md_end <= dsp.PLATE_DDR and dsp.PLATE_DDR_END <= dsp.SMP_POOL_DDR
    others = [(at, at + len(p)) for w, at, p in dsp.ddr_spans() if "plate" not in w]
    assert all(b <= dsp.PLATE_DDR or a >= dsp.PLATE_DDR_END for a, b in others)
    assert dsp.PLATE_DDR_END <= dsp.SMEAR_STATE_DDR
    # the program addresses only these (and the stock frame, input and mix buffers)
    import re
    text = (dsp.CODE.parent.parent.parent.parent / "csrc/waverider/sharc/plate.asm").read_text()
    assert f"{dsp.PLATE_SAVE_L2:#x}" in text and f"{dsp.PLATE_LINES_L2:#x}" in text


def test_v091_a_sample_voice_is_reserved_at_its_own_floor():
    """v0.91 (a tester: PERC went silent while a ONESHOT track played chords): each sample voice sounding is held
    back from PERC's time at max(1.5 x its last cost, SMP_FLOOR), not FLOOR; the sample voices' own check uses
    the same floor; PERC's and the Monomachine's voices keep FLOOR"""
    from dnfw.perc import guard as G
    assert G.SMP_FLOOR == 30_000 < G.FLOOR == 60_000
    smp = "\n".join(_code_lines("smp"))
    perc = "\n".join(_code_lines("perc"))
    assert f"{G.SMP_FLOOR:#x}" in smp and f"{G.SMP_FLOOR:#x}" in perc      # the sample check; the reserve
    assert f"{G.FLOOR:#x}" in perc                                         # PERC's own check
    # a chord of four ONESHOT voices measured at 20,000 cycles each now holds back 120,000, not 240,000
    held = lambda cost, floor: 4 * max(cost + cost // 2, floor)          # noqa: E731
    assert held(20_000, G.SMP_FLOOR) == 120_000 and held(20_000, G.FLOOR) == 240_000


def test_the_stereo_pass_and_the_batch_reader_have_their_l1_words_to_themselves():
    """v1.17: the R pass's working words (ST.HOT, ST.HOT2) and the sample reader's (its frames, R's ticks, its keys) lie in
    L1 that loads as zeros, clear of each other and of the voice order's words and the Machinedrum slots, and only the
    programs that own them name an address in them"""
    import re
    from dnfw.sampler import program as SP
    from dnfw.sampler import stereo as ST
    ours = [("HOT", ST.HOT, ST.HOT_END), ("two starts", ST.SNAP_PRE, ST.SNAP_POST + 4 * 48),
            ("frames", SP.FRAMES, SP.FRAMES + 8 * SP.FRAMES_N), ("R's ticks", SP.RTICKS, SP.RTICKS + 256),
            ("keys", SP.FRAMES_KEY, SP.RT_KEYS + 32), ("the batch's words", SP.PHASE_FLAG, SP.B_FROM + 4),
            ("R's old ticks", SP.RTICKS_OLD, SP.RTICKS_OLD + 256)]
    s = sorted(ours, key=lambda x: x[1])
    assert all(a[2] <= b[1] for a, b in zip(s, s[1:])), s
    mem = {}
    for _w, at, payload in dsp.spans():
        mem.update((at + k, x) for k, x in enumerate(payload) if x)
    for what, lo, hi in ours:
        assert dsp.REGION[0] <= lo and hi <= dsp.REGION[1]
        assert not any(dsp.dm_to_load(a) in mem for a in range(lo, hi)), what
    assert ST.HOT >= dsp.ORD_DM + 0xD0 and ST.HOT_END <= dsp.MD_STATE_L2
    assert ST.HOT2_END <= dsp.STATE_DM and SP.PHASE_FLAG >= SP.PHASE_END and SP.RTICKS_OLD + 256 <= dsp.PING_CODE_DM
    root = dsp.CODE.parent.parent.parent.parent / "csrc/waverider/sharc"
    for f in sorted(root.glob("*.asm")):
        if f.stem in ("smp", "stereo") or not (dsp.objects().get(f.stem) if f.stem in dsp.objects() else None):
            continue
        named = {int(x, 16) for x in re.findall(r"0x2[de][0-9a-f]{4}\b", f.read_text())}
        for what, lo, hi in ours:
            hit = {hex(a) for a in named if lo <= a < hi}
            if f.stem == "perc" and what == "HOT":
                hit = {h for h in hit if int(h, 16) >= ST.SAVE_IN and not ST.LADDR <= int(h, 16) < ST.LADDR + 16}   # (the guard's: the control words, the slots in use)
            if f.stem == "smear" and what == "HOT":
                # v1.23 (audit F99): SMEAR asks sampler.program.bank_count too, which reads the banks that are off: that one word,
                # read and never written
                assert not re.search(rf"DM\(\s*{ST.BKOFF:#x}\s*\)\s*=[^=]", f.read_text()), "smear.asm writes ST.BKOFF"
                hit -= {hex(ST.BKOFF)}
            assert not hit, (f.name, what, hit)


def test_no_data_area_touches_our_code_or_another():
    """audit pass 35, F83: the recorder's staging block lay on the shared tail's code"""
    areas = sorted(dsp.data_areas(), key=lambda a: a[1])
    for (w0, lo0, hi0), (w1, lo1, _hi1) in zip(areas, areas[1:]):
        assert lo0 < hi0 <= lo1, f"{w0} ({lo0:#x}..{hi0:#x}) runs into {w1} ({lo1:#x})"
    assert dsp.REGION[0] <= areas[0][1] and areas[-1][2] <= dsp.REGION[1]
    from dnfw.sampler import machines as SM
    from dnfw.md import pi_bd, pi_rc, pi_sd
    assert SM.REC_STAGE == dsp.SMP_STAGE_DM and 4 * 64 <= dsp.SMP_STAGE_BYTES
    # what each P-I machine reaches of the shared scratch, in words (its arrays' ends)
    most = max(pi_rc.NZ + 34 - pi_rc.XB, pi_bd.SCR_MUL + 24 - pi_bd.SCR_H, pi_sd.COEF + 32)
    assert most <= core_pi_words() and 4 * core_pi_words() <= dsp.PI_SCRATCH_BYTES


def core_pi_words():
    from dnfw.md import core
    return core.PI_SCRATCH_WORDS


def test_a_write_over_our_code_is_seen(monkeypatch):
    """scripts/sharc_memmap.py's rule (audit F83): the old staging place is on ping.asm; the new one is on nothing"""
    import importlib
    import pathlib
    import sys
    monkeypatch.syspath_prepend(str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
    M = importlib.import_module("sharc_memmap")
    monkeypatch.setattr(M, "CODE_BYTES", M.code_bytes())
    assert M.on_code(0x2E0500, 4) == M.on_code(0x2E0500 + len(dsp.objects()["ping"]) + 60, 4) == "ping"
    assert M.on_code(dsp.PERC_L2_LOAD, 4) == "perc" and M.on_code(dsp.SMP_L2_LOAD, 4) == "smp"
    for _what, lo, hi in dsp.data_areas():
        if not _what.startswith("code"):
            assert all(M.on_code(a, 4) is None for a in range(lo, hi, 4)), _what
    del sys.modules["sharc_memmap"]
