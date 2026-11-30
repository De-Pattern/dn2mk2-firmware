"""Production helper guards and recording-call semantics; no device I/O.

The flag setter is observed here, not emulated as an entire project model.
USB packet/state differential checks live in scripts/check_usb_*.py.
"""
import struct

import pytest

from pathlib import Path
import os
from dnfw.dt2 import runtime_helpers
from dnfw.cli.files import read_image
from dnfw.firmware.load import load
from dnfw.patch import cbuild

@pytest.fixture(scope="module")
def compiled_runtime():
    path = os.environ.get("DNFW_STOCK_111")
    if not path or not cbuild.available():
        pytest.skip("stock 1.11 and ColdFire compiler required")
    stock = load(read_image(Path(path))).container.find(3).unpack()
    linked = runtime_helpers.compiled()
    content = bytearray(stock)
    def edit(at, new, why, old):
        start = at - 0x40000400
        assert content[start:start+len(old)] == old, why
        content[start:start+len(new)] = new
    for helper in (record_clear, usb_audio_copy):
        helper.apply_hooks(stock, linked.symbols, edit)
    return stock, dict(content=bytes(content), layout=linked.symbols,
                      chunk=dict(load=linked.base, code=linked.image))

from dnfw.dt2 import record_clear
from dnfw.dt2 import usb_audio_copy


@pytest.mark.parametrize('helper', [record_clear, usb_audio_copy])
def test_helper_source_guards_reject_changed_os(compiled_runtime, helper):
    stock, built = compiled_runtime
    edits = []
    helper.apply_hooks(stock, built['layout'], lambda *args: edits.append(args))
    assert edits
    addresses = [entry[0] for entry in edits]
    if helper is record_clear:
        addresses += [record_clear.CALLER, record_clear.NOTE_CALLER]
    for address in addresses:
        changed = bytearray(stock)
        changed[address - 0x40000400] ^= 1
        with pytest.raises(AssertionError):
            helper.apply_hooks(bytes(changed), built['layout'], lambda *args: None)


@pytest.mark.parametrize('caller,enabled,step,expected', [
    (record_clear.CALLER + 4, 0, 4, [(0x7801, 0)]),
    (record_clear.NOTE_CALLER + 6, 1, 4, [(1, 1), (0x7800, 0)]),
    (record_clear.CALLER + 4, 0, 64, []),
    (record_clear.NOTE_CALLER + 6, 1, 64, []),
    (record_clear.CALLER + 4, 1, 4, None),
    (record_clear.NOTE_CALLER + 6, 0, 4, None),
    (0x46a08000, 0, 4, None),
])
def test_record_batch_retains_initialization_and_native_fallback(
        compiled_runtime, caller, enabled, step, expected):
    uc = pytest.importorskip('unicorn')
    from unicorn import m68k_const as reg
    _, built = compiled_runtime
    cpu = uc.Uc(uc.UC_ARCH_M68K, uc.UC_MODE_BIG_ENDIAN)
    cpu.ctl_set_cpu_model(reg.UC_CPU_M68K_CFV4E)
    cpu.mem_map(0x40000000, 0x400000)
    cpu.mem_write(0x40000400, built['content'])
    chunk = built['chunk']
    cpu.mem_map(chunk['load'], 0x3000)
    cpu.mem_write(chunk['load'], chunk['code'])
    cpu.mem_map(0x46a00000, 0x10000)
    sp = 0x46a04000
    cpu.mem_write(sp, struct.pack('>4I', caller, 3, step, enabled))
    cpu.reg_write(reg.UC_M68K_REG_SR, 0x2000)
    cpu.reg_write(reg.UC_M68K_REG_A7, sp)
    calls, fallback = [], []

    def observe(cpu, address, size, _):
        current_sp = cpu.reg_read(reg.UC_M68K_REG_A7)
        if address == record_clear.SITE + 8:
            fallback.append(address)
            cpu.emu_stop()
        elif address in (0x4004f896, 0x40054690):
            words = struct.unpack('>5I', cpu.mem_read(current_sp, 20))
            if address == 0x40054690:
                assert words[1:3] == (3, step)
                calls.append(words[3:5])
            cpu.reg_write(reg.UC_M68K_REG_D0, 64 if address == 0x4004f896 else 0)
            cpu.reg_write(reg.UC_M68K_REG_A7, current_sp + 4)
            cpu.reg_write(reg.UC_M68K_REG_PC, words[0])

    cpu.hook_add(uc.UC_HOOK_CODE, observe)
    cpu.emu_start(built['layout'][record_clear.ENTRY], caller, count=2000)
    if expected is None:
        assert fallback and not calls
        assert cpu.reg_read(reg.UC_M68K_REG_A7) == sp - 16
    else:
        assert not fallback and calls == expected
        assert cpu.reg_read(reg.UC_M68K_REG_PC) == caller
        assert cpu.reg_read(reg.UC_M68K_REG_A7) == sp + 4
