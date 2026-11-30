"""Sidecar input negotiation guards; general recording/copy checks are separate."""
import pytest
from .test_sidecar_pages import compiled_runtime
from dnfw.sidecar import usb_stereo

def test_stereo_source_guards_reject_changed_os(compiled_runtime):
    stock, built = compiled_runtime
    edits = []
    usb_stereo.apply_hooks(stock, built['layout'], lambda *args: edits.append(args))
    assert edits
    for address, *_ in edits:
        changed = bytearray(stock)
        changed[address - 0x40000400] ^= 1
        with pytest.raises(AssertionError):
            usb_stereo.apply_hooks(bytes(changed), built['layout'], lambda *args: None)
