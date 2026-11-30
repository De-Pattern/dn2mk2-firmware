"""Fixed-stride USB sample copies with guarded OS 1.11 hooks."""
import struct

ENTRIES = ('sc_usb_copy_full', 'sc_usb_copy_returns')
HOOKS = (
    (0x40003264, 'sc_usb_copy_full', '2007ed88d0af002c'),
    (0x40003480, 'sc_usb_copy_returns', '20052247eb88'),
)


def apply_hooks(content, symbols, edit):
    for address, symbol, old_hex in HOOKS:
        old=bytes.fromhex(old_hex)
        assert content[address-0x40000400:address-0x40000400+len(old)]==old,symbol
        new=b'\x4e\xf9'+struct.pack('>I',symbols[symbol])
        new+=b'\x4e\x71'*((len(old)-len(new))//2)
        edit(address,new,'fixed-stride USB audio copy: '+symbol,old)
