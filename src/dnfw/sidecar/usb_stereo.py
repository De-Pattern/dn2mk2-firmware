"""Opt-in stereo-IN transport, guarded for OS 1.11.

The dispatch hooks apply to Overbridge IN only. Full IN retains the stock
implementation; the OUT starter and eight-lane consumer are untouched. USB mode
negotiation is explicit; each new integrated build still needs hardware qualification.
"""
import struct

ENTRIES = ('sc_usb_in_start', 'sc_usb_in_prime', 'sc_usb_in_frame', 'sc_usb_full_header')
HOOKS = (
    (0x40003036, 'sc_usb_in_start', '70012f0a45faff48'),
    (0x40002F84, 'sc_usb_in_prime', '4feffff448d70c04'),
    (0x40003118, 'sc_usb_in_frame', '4fefffd048d77cfc'),
    (0x40003318, 'sc_usb_full_header', '14bc000735400002'),
)
# Vendor-specific IN alt 2: Sidecar subclass, stereo protocol revision 1.
# Keep the existing alt number, endpoint and max packet size. Older hosts still
# choose the byte-identical full alt 3. New hosts require this marker AND DN2 ID.
STEREO_INTERFACE = 0x402FB2DD
STEREO_SUBCLASS = 0x53
STEREO_PROTOCOL = 1


def apply_hooks(content, symbols, edit):
    """Use the caller's overlap/source-guarded edit function; add no payload."""
    base = 0x40000400
    for address, symbol, old_hex in HOOKS:
        old = bytes.fromhex(old_hex)
        assert content[address-base:address-base+len(old)] == old, symbol
        new = b'\x4e\xf9'+struct.pack('>I', symbols[symbol])+b'\x4e\x71'
        edit(address, new, 'optional stereo IN: '+symbol, old)
    old = bytes.fromhex('0904010201ff00000007058303580001')
    assert content[STEREO_INTERFACE-base:STEREO_INTERFACE-base+len(old)] == old
    new = bytearray(old)
    new[6:8] = bytes((STEREO_SUBCLASS, STEREO_PROTOCOL))
    edit(STEREO_INTERFACE, bytes(new), 'advertise repaired stereo IN protocol', old)
    # Full alt 3 can carry explicit tagged short packets after a matching
    # session command; unchanged endpoint MPS supports either wire format.
    old = bytes.fromhex('0904010301ff00000007058303f40301')
    address = STEREO_INTERFACE+16
    assert content[address-base:address-base+len(old)] == old
    new = bytearray(old)
    new[6:8] = bytes((STEREO_SUBCLASS, 2))
    edit(address, bytes(new), 'advertise dynamic stereo/full IN protocol', old)
