"""OS 1.11 recording and USB-copy helpers, independent of external engines.

Reserve 512 bytes inside the existing page allocation. Optional adapters may
use the subsequent tail without depending on these helpers or replacing them.
"""
from functools import lru_cache
from pathlib import Path

from ..patch import cbuild
from ..waverider import pages
from . import record_clear, usb_audio_copy

LOAD = pages.LOAD + 0x2000
END = pages.LOAD + 0x2200
ROOT = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def compiled():
    linked = cbuild.build(
        [ROOT/'csrc/runtime/record_clear.S', ROOT/'csrc/runtime/usb_audio_copy.S'],
        base=LOAD, entries=[record_clear.ENTRY, *usb_audio_copy.ENTRIES])
    assert not linked.bss and linked.end <= END, 'Common helpers exceed reservation'
    return linked


def append_and_patch(stock, chunk, layout, edit):
    linked = compiled()
    assert len(chunk) <= LOAD - pages.LOAD, 'Page code overlaps common helpers'
    for helper in (record_clear, usb_audio_copy):
        helper.apply_hooks(stock, linked.symbols, edit)
    layout.update({name: address for name, address in linked.symbols.items()
                   if name.startswith(('dn_record_', 'sc_usb_copy_'))})
    return chunk + bytes(LOAD - pages.LOAD - len(chunk)) + linked.image
