"""OS 1.11 recording-maintenance batching with guarded native callers.

Independent of Sidecar's protocol and synthesis. The entry guard and caller
check deliberately pin this to the audited OS; porting requires revalidation.
"""
import struct

ENTRY = 'dn_record_clear_batch'
SELECTOR = 'dn_record_clear_fast'
SITE = 0x40054850
STOCK = bytes.fromhex('4feffff048d7041c')
CALLER = 0x40055886
CALLER_STOCK = bytes.fromhex('4ebaefc84fef000c')
NOTE_CALLER = 0x40045234
NOTE_CALLER_STOCK = bytes.fromhex('4eb9400548504fef000c')


def apply_hooks(content, symbols, edit):
    for address, expected in ((SITE, STOCK), (CALLER, CALLER_STOCK), (NOTE_CALLER, NOTE_CALLER_STOCK)):
        assert content[address-0x40000400:address-0x40000400+len(expected)] == expected, \
            'Unsupported recording-clear implementation'
    patch = b'\x4e\xf9' + struct.pack('>I', symbols[ENTRY]) + b'\x4e\x71'
    edit(SITE, patch, 'batch native held-step flag clearing', STOCK)
