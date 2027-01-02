"""EXCTRAP (scripts/emulib/exctrap.py; audit pass 46, F102), driven through a stand-in for Unicorn: a CPU exception, or a
fetch from an unmapped page, fails the process; a run with neither, or with unmapped reads and writes alone, does not."""
import pathlib
import struct
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
pytest.importorskip("unicorn")


class FakeUc:
    def __init__(self):
        self.hooks, self.regs, self.mem = {}, {}, {}

    def hook_add(self, kind, cb, begin=1, end=0, *a):
        self.hooks[begin] = cb

    def reg_read(self, r):
        return self.regs.get(r, 0)

    def mem_read(self, addr, n):
        return bytes(self.mem.get(addr + i, 0) for i in range(n))

    def put(self, addr, data):
        self.mem.update({addr + i: b for i, b in enumerate(data)})


@pytest.fixture
def trap(monkeypatch):
    from emulib import exctrap
    exits, ends = [], []
    monkeypatch.setattr(exctrap.atexit, "register", ends.append)
    monkeypatch.setattr(exctrap.os, "_exit", exits.append)
    uc, m = FakeUc(), types.SimpleNamespace(faults=[])
    exctrap.install(uc, m)

    def verdict():
        for f in ends:
            f()
        return exits
    return uc, m, verdict, exctrap


def test_no_exception_passes(trap, capsys):
    uc, m, verdict, _ = trap
    m.faults.append({"page": 0xFC000000, "kinds": {"read-unmapped": 3, "write-unmapped": 1}, "first_pc": 0x40001000})
    assert verdict() == []
    assert "EXCTRAP FAIL" not in capsys.readouterr().out


def test_an_exception_fails_with_its_vector_and_pc(trap, capsys):
    from unicorn import m68k_const as K
    uc, _m, verdict, X = trap
    sp, frame = 0x40500000, 0x40500100
    uc.regs[K.UC_M68K_REG_A7] = sp
    uc.put(sp, struct.pack(">II", 0x40001270, frame))
    uc.put(frame, struct.pack(">HHI", 0x4000 | (4 << 2), 0x2000, 0x46812345))
    uc.hooks[X.A(X.FAULT_PRINTER)](uc, X.A(X.FAULT_PRINTER), 2, None)
    assert verdict() == [X.EXIT]
    out = capsys.readouterr().out
    assert out.startswith("EXCTRAP FAIL: 1 CPU exception(s)") and '"vector": 4' in out and "0x46812345" in out


def test_a_fetch_from_nowhere_fails(trap, capsys):
    _uc, m, verdict, X = trap
    m.faults.append({"page": 0x12300000, "kinds": {"fetch-unmapped": 1}, "first_pc": 0x12345678})
    assert verdict() == [X.EXIT]
    assert "1 fetch(es) from an unmapped page" in capsys.readouterr().out


def test_the_gate_sets_the_trap_and_reads_its_line():
    src = (ROOT / "scripts/ship_gate.py").read_text()
    assert '"DNFW_EXCTRAP": "1"' in src and '"EXCTRAP FAIL"' in src
    for f in ("scripts/emulib/machine.py", "scripts/emu_machine_boot.py"):
        assert 'DNFW_EXCTRAP") == "1"' in (ROOT / f).read_text(), f
