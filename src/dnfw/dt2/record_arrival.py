"""OS 1.11 arrival-position handoff, independent of external audio engines."""
from pathlib import Path

LOAD = 0x46890000
SPAN = 0x10000
SOURCES = (
    'csrc/runtime/record_arrival.c',
    'csrc/runtime/record_arrival_queue.c',
    'csrc/runtime/record_arrival_clock.S',
    'csrc/runtime/record_arrival_panel.S',
    'csrc/runtime/record_arrival_writers.S',
    'csrc/runtime/record_arrival_lifecycle.S',
)
# address, symbol, original bytes, replacement operation. LEA retains the
# native decoder's indirect send call; the conditional loop exit is a tail jump.
HOOKS = (
    (0x40027b82, 'dn_arrival_periodic_hook', '52b94058e8d4', '4eb9'),
    (0x4011f9d6, 'dn_arrival_panel_stamp_hook', '2239fc07000c', '4eb9'),
    (0x4011f9dc, 'dn_arrival_panel_send', '49f940001896', '49f9'),
    (0x4002f20c, 'dn_arrival_dispatch', '4eb94002c5c8', '4eb9'),
    (0x40121dc4, 'dn_arrival_position', '4eb9400dab32', '4eb9'),
    (0x4012193a, 'dn_arrival_position', '4eb9400dab32', '4eb9'),
    (0x40121e36, 'dn_arrival_clock_on', '203980005398', '4eb9'),
    (0x401218a0, 'dn_arrival_clock_off', '283980005398', '4eb9'),
    (0x400da1c2, 'dn_arrival_current_begin', '243c44648484', '4eb9'),
    (0x400da234, 'dn_arrival_current_end', '23d044648480', '4eb9'),
    (0x400da912, 'dn_arrival_next_begin', '49f944648440', '4eb9'),
    (0x400da96c, 'dn_arrival_next_test', 'ba8366ba6000f8e8', '4ef9'),
    (0x400d7a68, 'dn_arrival_restart_hook', '23d044648480', '4eb9'),
    (0x400d8340, 'dn_arrival_restart_hook', '23d044648480', '4eb9'),
)

ROOT = Path(__file__).resolve().parents[3]


def compile_module(layout):
    from ..patch import cbuild
    defines = {'DN_ARRIVAL_PROJECT_' + name: layout['smp_pj_' + name.lower()]
               for name in ('BEGINS', 'ENDS', 'LOADS', 'NEWS')}
    linked = cbuild.build([ROOT / source for source in SOURCES], base=LOAD,
                         include=[ROOT / 'csrc/runtime'], defines=defines,
                         entries=[hook[1] for hook in HOOKS])
    assert not linked.bss and linked.end <= LOAD + SPAN, 'Arrival module exceeds reservation'
    return linked


def apply_hooks(stock, symbols, edit):
    # Check every expected instruction before asking the composer to change any.
    for address, symbol, expected, opcode in HOOKS:
        old = bytes.fromhex(expected)
        assert stock[address - 0x40000400:address - 0x40000400 + len(old)] == old, symbol
    for address, symbol, expected, opcode in HOOKS:
        old = bytes.fromhex(expected)
        new = bytes.fromhex(opcode) + symbols[symbol].to_bytes(4, 'big')
        new += bytes.fromhex('4e71') * ((len(old) - 6) // 2)
        edit(address, new, 'recording arrival: ' + symbol, old)


def compose(stock, layout, edit):
    linked = compile_module(layout)
    apply_hooks(stock, linked.symbols, edit)
    layout.update({name: address for name, address in linked.symbols.items()
                   if name.startswith('dn_arrival_')})
    return {'load': LOAD, 'code': linked.image}
