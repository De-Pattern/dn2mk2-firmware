"""Recording/USB helpers for the full DN2MK2 integration.

Use the unused tail of the existing pages reservation. The main C renderer and
graphics reservations do not grow. The helpers are the same sources exercised
by the stock-plus-Sidecar candidate; no second implementation is maintained.
"""
from functools import lru_cache
from pathlib import Path

from ..patch import cbuild
from ..waverider import pages
from ..dt2 import record_clear
from . import usb_stereo, usb_audio_copy, machines

LOAD = pages.LOAD + 0x2000
END = pages.LOAD + 0x3000
ROOT = Path(__file__).resolve().parents[3]
ALIASES = ('sc_usb_try', 'sc_usb_in_alt', 'sc_usb_stereo_requested', 'sc_usb_stereo_active', 'sc_encode', 'sc_id_ok', 'sc_sound_identity', 'sc_sound_store', 'sc_sound_ui_identity')
ENTRIES = (*ALIASES, *usb_stereo.ENTRIES, *usb_audio_copy.ENTRIES,
           record_clear.ENTRY)


def enabled():
    return True


@lru_cache(maxsize=1)
def compiled():
    linked = cbuild.build([
        ROOT/'csrc/sidecar/sound_record.c', ROOT/'csrc/sidecar/usb.c', ROOT/'csrc/sidecar/wire.c', ROOT/'csrc/sidecar/usb_stereo.S',
        ROOT/'csrc/sidecar/usb_audio_copy.S', ROOT/'csrc/runtime/record_clear.S',
    ], base=LOAD, entries=list(ENTRIES), defines={
        'DNFW_SC_DYNAMIC_INPUT': 1, 'SC_TYPE': machines.TYPE,
        'DNFW_SC_AUDIO_COPY_FAST': 1,
    })
    assert not linked.bss and linked.end <= END, 'Helpers exceed existing pages reservation'
    return linked


def bindings():
    symbols = compiled().symbols
    return '\n'.join(f'.globl {name}\n.set {name}, {symbols[name]:#x}' for name in ALIASES)+'\n'


def append_and_patch(stock, chunk, layout, edit):
    linked = compiled()
    assert len(chunk) <= LOAD-pages.LOAD, 'Page code overlaps recording/USB helpers'
    for helper in (usb_stereo, usb_audio_copy, record_clear):
        helper.apply_hooks(stock, linked.symbols, edit)
    # Export helper entrypoints for composition checks.
    layout.update({name: address for name, address in linked.symbols.items()
                   if name.startswith(('sc_', 'dn_record_'))})
    return chunk + bytes(LOAD-pages.LOAD-len(chunk)) + linked.image
