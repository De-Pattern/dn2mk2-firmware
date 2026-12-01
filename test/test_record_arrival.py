"""Focused arrival-cache, native-hook and packaging checks. No device access."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

import pytest

from dnfw.dt2 import record_arrival as arrival
from dnfw.patch import cbuild

ROOT = Path(__file__).resolve().parents[1]


def test_cache_identity_capacity_expiry_and_duration(tmp_path):
    compiler = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    if not compiler:
        pytest.skip('host C compiler required')
    exe = tmp_path / ('arrival.exe' if os.name == 'nt' else 'arrival')
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    subprocess.run([compiler, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    str(ROOT/'test/record_arrival_test.c'),
                    str(ROOT/'csrc/runtime/record_arrival.c'), '-o', str(exe)],
                   check=True, capture_output=True, timeout=60, creationflags=flags)
    result = subprocess.run([str(exe)], check=True, capture_output=True,
                            timeout=10, creationflags=flags)
    assert b'duration fallback passed' in result.stdout


@pytest.fixture(scope='module')
def compiled():
    if not cbuild.available():
        pytest.skip('ColdFire compiler required')
    spec = json.loads((ROOT/'src/dnfw/mods/waverider_code.json').read_text())
    return spec, arrival.compile_module(spec['layout'])


def test_packaged_module_matches_sources_and_has_no_selector(compiled):
    spec, linked = compiled
    assert not linked.bss
    assert linked.end <= arrival.LOAD + arrival.SPAN
    assert spec['arrival_chunk'] == {'load': linked.base, 'code': linked.image.hex()}
    assert 'dn_arrival_set_enabled' not in linked.symbols
    assert 'dn_arrival_enabled' not in linked.symbols
    for name in ('chunk', 'c_chunk', 'machines_chunk'):
        other = spec[name]
        end = other['load'] + len(bytes.fromhex(other['code']))
        assert linked.end <= other['load'] or linked.base >= end


def test_hook_guards_and_packaged_operands(compiled):
    from dnfw.cli.files import read_image
    from dnfw.firmware.load import load
    path = os.environ.get('DNFW_STOCK_111')
    if not path:
        pytest.skip('stock 1.11 required')
    stock = load(read_image(Path(path))).container.find(3).unpack()
    spec, linked = compiled
    edits = []
    arrival.apply_hooks(stock, linked.symbols, lambda *args: edits.append(args))
    by_address = {entry['va']: entry for entry in spec['edits']}
    for address, new, _, old in edits:
        assert by_address[address]['new'] == new.hex()
        assert by_address[address]['stock'] == old.hex()
        changed = bytearray(stock)
        changed[address - 0x40000400] ^= 1
        partial = []
        with pytest.raises(AssertionError):
            arrival.apply_hooks(bytes(changed), linked.symbols, lambda *args: partial.append(args))
        assert not partial


@pytest.mark.parametrize('frame', [0, 0x7fffffff, 0xffffffff])
def test_periodic_hook_preserves_native_frame_increment_and_registers(compiled, frame):
    uc = pytest.importorskip('unicorn')
    from unicorn import m68k_const as reg
    _, linked = compiled
    cpu = uc.Uc(uc.UC_ARCH_M68K, uc.UC_MODE_BIG_ENDIAN)
    for base, size in ((arrival.LOAD, arrival.SPAN), (0x4058e000, 0x1000),
                       (0xfc070000, 0x1000), (0x46000000, 0x10000)):
        cpu.mem_map(base, size)
    cpu.mem_write(linked.base, linked.image)
    stop, stack = 0x46000000, 0x4600f000
    cpu.mem_write(stop, b'\x4e\x71')
    cpu.mem_write(0x4058e8d4, struct.pack('>I', frame))
    cpu.mem_write(stack, struct.pack('>I', stop))
    cpu.reg_write(reg.UC_M68K_REG_SR, 0x2700)
    registers = [getattr(reg, 'UC_M68K_REG_' + n) for n in
                 ('D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6')]
    for i, register in enumerate(registers):
        cpu.reg_write(register, 0x12340000 + i)
    cpu.reg_write(reg.UC_M68K_REG_A7, stack)
    cpu.emu_start(linked.symbols['dn_arrival_periodic_hook'], stop, count=10000)
    assert cpu.reg_read(reg.UC_M68K_REG_PC) == stop
    assert cpu.reg_read(reg.UC_M68K_REG_A7) == stack + 4
    assert [cpu.reg_read(r) for r in registers] == [0x12340000 + i for i in range(len(registers))]
    assert struct.unpack('>I', bytes(cpu.mem_read(0x4058e8d4, 4)))[0] == (frame + 1) & 0xffffffff
    observed_sr = cpu.reg_read(reg.UC_M68K_REG_SR)
    # Compare flags with the actual displaced native instruction, including X.
    cpu.mem_write(stop + 0x20, bytes.fromhex('52b94058e8d4'))
    cpu.mem_write(0x4058e8d4, struct.pack('>I', frame))
    cpu.reg_write(reg.UC_M68K_REG_SR, 0x2700)
    cpu.emu_start(stop + 0x20, stop + 0x26, count=1)
    assert cpu.reg_read(reg.UC_M68K_REG_SR) == observed_sr
