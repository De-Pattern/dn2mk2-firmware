"""USB MULTI/MIDI (csrc/usbmulti, docs/usb-multi.md): the sender, the descriptors, the mode switch and the
menu item, on the host with the stock OS's state and calls stood in (test/um_host_test.c, from naturarum's
usb-multi host test, GPL-2.0-or-later), built plain and under ASan/UBSan (a write past the ring fails);
and the nine sites against stock 1.11's bytes."""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import tempfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "test" / "um_host_test.c"
CC = shutil.which("gcc") or shutil.which("cc")


def _run(flags: list[str]) -> str:
    with tempfile.TemporaryDirectory(prefix="um_") as d:
        exe = pathlib.Path(d) / "um"
        subprocess.run([CC, *flags, "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(SRC)], check=True,
                       capture_output=True, text=True)
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
        return r.stdout


@pytest.mark.skipif(CC is None, reason="no host C compiler")
def test_um_host():
    out = _run(["-O2"])
    assert "usb-multi: all passed" in out and "FAIL" not in out, out[-2000:]


@pytest.mark.skipif(CC is None, reason="no host C compiler")
def test_um_host_sanitized():
    out = _run(["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"])
    assert "usb-multi: all passed" in out and "FAIL" not in out, out[-2000:]


def test_um_sites_on_stock_111():
    """each site's stock bytes, as the composer checks them, are stock 1.11's; the built code holds a call to
    the right symbol at each (src/dnfw/mods/waverider_code.json)"""
    from dnfw.waverider.coldfire import UM_SITES
    code = json.loads((ROOT / "src" / "dnfw" / "mods" / "waverider_code.json").read_text())
    by_va = {e["va"]: e for e in code["edits"]}
    assert len(UM_SITES) == 9
    from dnfw.sampler import machines as SM
    if not SM.USB_MULTI:                        # a build without it: no edit touches a byte of any of the nine sites
        for va, stock, *_ in UM_SITES:
            end = va + len(stock) // 2
            hit = [hex(e["va"]) for e in code["edits"] if e["va"] < end and e["va"] + len(e["new"]) // 2 > va]
            assert not hit, f"{va:#x}: {hit}"
        return
    for va, stock, kind, sym, _ in UM_SITES:
        e = by_va.get(va)
        assert e is not None, f"{va:#x}: no edit"
        assert e["stock"] == stock, f"{va:#x}: stock {e["stock"]} != {stock}"
        if kind == "bytes":
            assert e["new"] == sym
        else:
            op = "4eb9" if kind == "jsr" else "4ef9"
            assert e["new"].startswith(op) and int(e["new"][4:12], 16) == code["layout"].get(sym, int(e["new"][4:12], 16))


def test_um_dsp_buffers_are_stock_111s():
    """fresh-eyes, 2026-12-18: the DSP buffers um.c reads are the ones stock 1.11's own block handler reads. They
    are DDR addresses, which dnfw.osport does not move, and 1.12's are 0x8000 higher: um.c had 1.12's SSI0 and
    TXHALF, so USB 1-12 (tracks 1-6) and 33-34 (the main mix) carried other memory (the testers' squeal)."""
    import re
    stock = ROOT.parent / "sec111" / "section_3_MAIN_OS.bin"
    if not stock.exists():
        pytest.skip("stock 1.11's MAIN OS section is not beside the tree")
    img = stock.read_bytes()
    src = (ROOT / "csrc" / "usbmulti" / "um.c").read_text()

    def d(name):
        return int(re.search(rf"#define\s+{name}\s+(?:W\()?(0x[0-9a-fA-F]+)", src).group(1), 16)

    def at(va):
        return int.from_bytes(img[va - 0x40000400:va - 0x40000400 + 4], "big")

    assert at(0x400253e2 + 2) == d("SSI0")      # the channel reader: lea SSI0,%a0
    assert at(0x40025e44 + 2) == d("TXHALF")    # the block handler: cmpi.l #TXHALF,%d0
    assert at(0x40025e3e + 2) == d("TXPOS")     # move.l TXPOS,%d0
    for old in ("4e6e7100", "4e6e8900"):        # 1.12's are nowhere in 1.11
        assert bytes.fromhex(old) not in img
