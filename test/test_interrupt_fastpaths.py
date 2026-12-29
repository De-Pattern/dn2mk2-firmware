"""Small compiled ColdFire checks; no firmware or boot snapshot required.

Runs the real slide/PERFORM/tuning C with stock calls stubbed and one synthetic
slide-capable slot. These checks cover state transitions, not the stock smoother
or a complete interrupt. The existing release gates remain authoritative there.
"""
import os
import random
import struct
import subprocess
from pathlib import Path

import pytest

from dnfw import slides as SL
from dnfw.patch import cbuild
from dnfw.sampler import machines as SM
from dnfw.smear.params import SMEAR_TYPE
from dnfw.waverider import tunings

ROOT = Path(__file__).resolve().parents[1]
# the gate's negative control (ship_gate.py step fastpaths) compiles a mutated copy of csrc
CSRC = Path(os.environ.get("FASTPATHS_CSRC", ROOT / "csrc"))
BASE, RAM, STOP, STACK = 0x46000000, 0x46100000, 0x461F0000, 0x461E0000
TABLE, LIST, SOUND, FRAME = RAM, RAM + 0x6000, RAM + 0x7000, RAM + 0x8000
OWNER, VSOUND = 0x80005308, 0x800052A8
SRC, STATE, OUT = 0x80003AF0, 0x8000DE60, 0x800068E4
SLOT = 67


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    pytest.importorskip("unicorn")
    if not cbuild.available():
        pytest.skip("ColdFire GCC required")
    tmp = tmp_path_factory.mktemp("interrupt-fastpaths")
    # Only FILTER FREQ is continuous in this fixture; no firmware tables needed.
    h = tunings.c_header() + "\n#ifdef SLIDE_C\n"
    for name, val in {"SL_ID_SLD": SL.ID_SLD, "SL_ID_SLEN": SL.ID_SLEN,
                      "SL_ID_REC": SL.ID_REC, "SL_RAM_SLD": SL.RAM_SLD,
                      "SL_RAM_SLEN": SL.RAM_SLEN, "SL_RAM_REC": SL.RAM_REC,
                      "SL_TAG": SL.RAM_TAG, "SL_EXT": SL.EXT_OFFSET,
                      "SL_NLEN": len(SL.SLEN_UNITS), "SL_NXT": SL.SLEN_NXT,
                      "SL_LEN_DEFAULT": SL.SLEN_DEFAULT,
                      "SL_PERC_TYPE": 7, "SL_PERC_TYPE_SLOT": 25, "SL_PERC_N": 1}.items():
        h += f"#define {name} {val}\n"
    h += "static const unsigned int sl_shared[4] = {0, 0, 8, 0};\n"
    h += "static const unsigned int sl_machine[4][4] = {{0}}, sl_samp[7][4] = {{0}}, sl_perc_fx[4] = {0};\n"
    h += "static const unsigned char sl_perc_bits[1] = {0}, sl_perc_slot[8] = {0};\n"
    h += "static const unsigned short sl_units[] = {" + ",".join(map(str, SL.SLEN_UNITS)) + "};\n"
    h += 'static const char *const sl_len_text[16] = {"fixture"};\n#endif\n'
    (tmp / "wr_gen.h").write_text(h)
    stub = tmp / "stock.c"
    stub.write_text("void sl_build_stock(void) {}\nvoid sl_apply_stock(void) {}\n")
    # Bound compiler processes and keep Windows consoles hidden, including helpers.
    tool = cbuild.require_toolchain()
    original = cbuild.CToolchain.run
    def run(self, argv, arguments):
        return subprocess.run([*argv, *arguments], capture_output=True, text=True,
                              errors="replace", stdin=subprocess.DEVNULL, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    cbuild.CToolchain.run = run
    try:
        return cbuild.build([CSRC / "slides/slide.c", CSRC / "sampler/perf.c",
                             CSRC / "sampler/tune.c", stub], base=BASE,
                            include=[tmp], toolchain=tool,
                            # v0.93: the slides' per-voice state lives in the pool's mirror (slide.c)
                            defines={"SMP_MIRROR": hex(SM.MIRROR), "SMP_MIRROR_BYTES": hex(SM.MIRROR_BYTES),
                                     # v1.21: perf.c asks banks.h which machines play a sample (PERFORM's recording);
                                     # the values are the build's own (dnfw.waverider.cpage)
                                     "SMEAR_TYPE": SMEAR_TYPE, "POOL_SLOTS": SM.POOL_SLOTS, "BANK_N": int(SM.BANK_N),
                                     **{k: hex(getattr(SM, k)) + "u" for k in ("BANK_AREA", "BANK_PAGE", "BANK_RAM", "TABLE_AREA")}},
                            entries=["sl_build", "sl_apply", "sl_pre", "sl_smooth", "sl_lock_get",
                                     "sl_ticks", "pf_apply", "pf_publish", "pf", "pf_mute", "pf_frames",
                                     "tn_retune", "tn_publish", "tn_cur", "tn_root", "tn_mask", "tn_frames"])
    finally:
        cbuild.CToolchain.run = original


class Machine:
    def __init__(self, linked):
        uc = pytest.importorskip("unicorn")
        from unicorn import m68k_const as reg
        self.reg, self.syms = reg, linked.symbols
        self.cpu = uc.Uc(uc.UC_ARCH_M68K, uc.UC_MODE_BIG_ENDIAN)
        self.cpu.ctl_set_cpu_model(reg.UC_CPU_M68K_CFV4E)
        for at, size in ((BASE, 0x200000), (0x80000000, 0x20000),
                         (0x400D0000, 0x10000), (0x40580000, 0x10000),
                         (0x42C50000, 0x10000),
                         (SM.MIRROR + 0x440000, 0x10000)):   # v0.93: sl_v and sl_cap in the mirror
            self.cpu.mem_map(at, size)
        self.cpu.mem_write(BASE, linked.image)
        # Stock smoother is a no-op returning 37. We verify it is still called.
        self.cpu.mem_write(0x400DB12A, bytes.fromhex("70254e75"))
        self.instructions = 0
        self.smoother_calls = 0
        def count(cpu, address, size, user):
            self.instructions += 1
            self.smoother_calls += address == 0x400DB12A
        self.hook = self.cpu.hook_add(uc.UC_HOOK_CODE, count)

    def write(self, at, data):
        self.cpu.mem_write(at, data)

    def put(self, at, value, fmt="I"):
        self.write(self.syms.get(at, at), struct.pack(">" + fmt, value))

    def get(self, at, fmt="I"):
        return struct.unpack(">" + fmt, self.cpu.mem_read(self.syms.get(at, at), struct.calcsize(fmt)))[0]

    def call(self, name, *args):
        self.write(STACK, struct.pack(">" + "I" * (1 + len(args)), STOP, *(a & 0xFFFFFFFF for a in args)))
        self.cpu.reg_write(self.reg.UC_M68K_REG_SR, 0x2000)
        self.cpu.reg_write(self.reg.UC_M68K_REG_A7, STACK)
        self.instructions = 0
        self.cpu.emu_start(self.syms[name], STOP, timeout=2_000_000, count=200_000)
        assert self.cpu.reg_read(self.reg.UC_M68K_REG_PC) == STOP
        return self.cpu.reg_read(self.reg.UC_M68K_REG_D0)


@pytest.fixture
def m(linked):
    machine = Machine(linked)
    try:
        yield machine
    finally:
        machine.cpu.hook_del(machine.hook)


def test_lock_builder_matches_first_record_semantics(m):
    rnd = random.Random(702)
    heads = (SL.RAM_SLD, SL.RAM_SLEN, SL.RAM_REC)
    for case in range(100):
        track, step = case % 16, (0, 1, 63, 127)[case % 4]
        data = bytearray(b"\xff" * (80 * 258))
        for rec in range(80):
            head = rnd.choice((*heads, 0xFF, 0x33))
            tag = SL.RAM_TAG | rnd.randrange(16)
            data[rec * 258:rec * 258 + 2] = bytes((head, tag))
            struct.pack_into(">H", data, rec * 258 + 2 + 2 * step, rnd.choice((0xFFFF, 0, 1, 2, 14)))
        # Duplicate of first matching record must not override its sentinel value.
        data[0:2] = data[258:260] = bytes((heads[case % 3], SL.RAM_TAG | track))
        struct.pack_into(">H", data, 2 + 2 * step, 0xFFFF)
        struct.pack_into(">H", data, 260 + 2 * step, 1)
        m.write(TABLE, bytes(data))
        expected = [m.call("sl_lock_get", TABLE, track, step, k) for k in range(3)]
        m.call("sl_build", track, LIST, TABLE, SOUND, step, 0, 0)
        assert [m.get(LIST + SL.EXT_OFFSET + off, "H") for off in (4, 6, 12)] == expected
        assert m.get(LIST + SL.EXT_OFFSET) == 0x534C0000 | track << 8 | step
    m.call("sl_build", 0, LIST, 0, SOUND, 127, 0, 0)
    assert [m.get(LIST + SL.EXT_OFFSET + off, "H") for off in (4, 6, 12)] == [0xFFFF] * 3
    m.write(LIST, b"\xa5" * 1636)
    for track, step in ((-1, 0), (16, 0), (0, -1), (0, 128)):
        m.call("sl_build", track, LIST, TABLE, SOUND, step, 0, 0)
        assert bytes(m.cpu.mem_read(LIST, 1636)) == b"\xa5" * 1636


def cell(base, voice=0):
    return base + 2 * (17 + 101 * voice + SLOT)


def start_slide(m, voice=0):
    m.put(OWNER + voice * 4, voice)
    m.put(VSOUND + voice * 4, SOUND)
    m.put(STATE + 4 * (17 + 101 * voice + SLOT), 1000 << 16)
    m.call("sl_pre", voice, voice)
    m.put(0x4058E8D4, m.get(0x4058E8D4) + 1)
    m.call("sl_pre", voice, voice)
    m.put(cell(SRC, voice), 2000, "H")
    m.put(LIST + 8, 1)
    m.put(LIST + 20, SLOT, "H")
    m.put(LIST + SL.EXT_OFFSET, 0x534C0000 | voice << 8)
    m.put(LIST + SL.EXT_OFFSET + 4, 1, "H")
    m.put(LIST + SL.EXT_OFFSET + 6, 0, "H")
    m.call("sl_apply", voice, LIST, OUT)


@pytest.mark.parametrize("ending", ["complete", "source", "pre", "apply"])
def test_slide_activity_lifecycle(m, ending):
    assert m.call("sl_smooth", SRC) == 37
    idle_work = m.instructions
    start_slide(m)
    start_slide(m, 1)
    m.call("sl_smooth", SRC)
    assert 1000 < m.get(cell(OUT), "H") < 2000
    cancelled_value = m.get(cell(OUT), "H")
    if ending == "source":
        m.put(cell(SRC), 3000, "H")
    elif ending == "pre":
        m.call("sl_pre", 0, 0)
    elif ending == "apply":
        m.put(LIST + 8, 0)
        m.call("sl_apply", 0, LIST, OUT)
    for _ in range(60):
        m.call("sl_smooth", SRC)
    assert m.get(cell(OUT, 1), "H") == 2000  # cancelling v0 never stops v1
    if ending == "complete":
        assert m.get(cell(OUT), "H") == 2000
    else:
        assert m.get(cell(OUT), "H") == cancelled_value
    m.call("sl_smooth", SRC)
    assert m.instructions == idle_work
    assert m.get("sl_ticks") == m.smoother_calls
    start_slide(m)
    m.call("sl_smooth", SRC)
    assert 1000 < m.get(cell(OUT), "H") < 2000  # reactivation after idle


def test_perform_publication_retires_offsets_and_tracks_new_owners(m):
    m.put(OWNER, 0)
    m.put(VSOUND, SOUND)
    m.put(cell(OUT), 1000, "H")
    m.call("pf_apply")  # first publication is consumed even at boot
    m.call("pf_apply")
    idle_work = m.instructions
    macro = bytearray(26)
    macro[10] = 127
    macro[11:14] = bytes((0, SLOT, 4))
    m.write(m.syms["pf"], bytes(macro))
    m.call("pf_publish")
    for _ in range(100):
        m.call("pf_apply")
    if "pf_off" in m.syms and m.get("pf_off") == 1:   # v1.02: PERFORM switched off: no offset is ever applied, and the idle path stays idle
        assert m.get(cell(OUT), "H") == 1000
        m.call("pf_apply")
        assert m.instructions == idle_work
        return
    assert m.get(cell(OUT), "H") == 2024
    m.put(OWNER, 1)
    m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 1000
    m.put(OWNER, 0)
    m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 2024
    m.put("pf_mute", 1)
    m.call("pf_publish")
    for _ in range(100):
        m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 1000
    m.put("pf_mute", 0)
    m.call("pf_publish")
    for _ in range(100):
        m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 2024
    m.write(m.syms["pf"], bytes(26))
    m.call("pf_publish")
    m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 1000
    m.call("pf_apply")
    assert m.instructions == idle_work
    # Two publications between frames must not be lost when the selector flips back.
    m.write(m.syms["pf"], bytes(macro))
    m.call("pf_publish")
    m.call("pf_publish")
    for _ in range(100):
        m.call("pf_apply")
    assert m.get(cell(OUT), "H") == 2024


@pytest.mark.parametrize("kind", [0, 12, 13])
def test_tuning_publication_off_on_off_and_sample_exclusions(m, kind):
    m.put(0x800052A0, SOUND)
    m.put(SOUND + 52 + 0xDE, kind, "b")
    for v in range(16):
        m.put(OWNER + 4 * v, v)
        m.put(FRAME + 2 + 2 * v, 64 << 8, "H")
    original = bytes(m.cpu.mem_read(FRAME, 128))
    m.call("tn_retune", FRAME)
    idle_work = m.instructions
    m.put("tn_cur", 1)
    m.put("tn_root", 0)
    m.put("tn_mask", 1)
    m.call("tn_publish")
    m.call("tn_retune", FRAME)
    # C integer division truncates towards zero.
    t = tunings.table()[1][2][4]
    offset = (abs(t) * 256 + 500) // 1000 * (-1 if t < 0 else 1)
    assert m.get(FRAME + 2, "H") == (64 << 8) + (offset if kind == 0 else 0)
    assert bytes(m.cpu.mem_read(FRAME + 4, 124)) == original[4:]
    m.put("tn_mask", 0)
    m.call("tn_publish")
    m.write(FRAME, original)
    m.call("tn_retune", FRAME)
    assert bytes(m.cpu.mem_read(FRAME, 128)) == original
    assert m.instructions == idle_work
