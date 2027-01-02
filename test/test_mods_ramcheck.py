"""Every address above BSS a mod's bytes name is RAM the mod declares (`dnfw.mods.ramcheck`).

The platform compares declared RAM pairwise, so a declaration that misses a
range defeats it silently. On 2026-09-30 lfo4's LFO state arrays were missing
from its `ram()`, the boot screen's stamp was placed on them, and the first
flash of the three together raised V04 at 0x46700000.
"""

import pathlib
import re
import shutil
import struct
import subprocess

import pytest

from dnfw.mods import ramcheck

ROOT = pathlib.Path(__file__).resolve().parent.parent
STOCK_111 = ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip"


@pytest.fixture(scope="module")
def applied(tmp_path_factory):
    if not STOCK_111.exists():
        pytest.skip("Digitone II 1.11 is not in 00_Resources")
    from dnfw.cli.files import read_image
    from dnfw.cli.mods import REGISTRY, _apply_default
    from dnfw.firmware.load import load
    fw = load(read_image(STOCK_111))
    stock = fw.container.find(3).unpack()
    tmp = tmp_path_factory.mktemp("ramcheck")
    out = {}
    for mid, mod in REGISTRY.items():
        result = _apply_default(mod, fw, tmp)
        if 3 in result.payloads:
            out[mid] = (mod, result.payloads[3])
    return stock, out, tmp


def _facts(mod) -> dict:
    """the build's own record of a mod's CODE chunks (`ramcheck`'s docstring): what executes, what is the DSP's"""
    spans = getattr(mod, "code_ranges", dict)()
    return {"code": [r for v in spans.values() for r in v], "data": set(getattr(mod, "DATA_ONLY", {}))}


def test_every_mod_declares_the_ram_it_names(applied):
    stock, mods = applied[:2]
    bad = {}
    for mid, (mod, content) in mods.items():
        found = ramcheck.undeclared(stock, content, getattr(mod, "ram", list)(),
                                    getattr(mod, "NOT_RAM", ()), **_facts(mod))
        if found:
            bad[mid] = [f"0x{at:08x} names 0x{v:08x}" for at, v in found[:8]]
    assert not bad, bad


def test_it_would_have_caught_the_stamp_on_lfo4s_state(applied):
    """lfo4 without its state arrays declared, as it was when the stamp went there."""
    from dnfw.mods import lfo4
    stock, mods = applied[:2]
    _, content = mods["lfo4"]
    missing = [x for x in lfo4.ram() if not x.what.startswith("LFO state")]
    found = {v & ~0xFFF for _, v in ramcheck.undeclared(stock, content, missing)}
    assert 0x46700000 in found


def test_it_still_finds_inkeys_chunks_undeclared(applied):
    """F66 (audit pass 26): with arpscale's and degreetranspose's chunks left out of waverider's ram(), as they
    were from v0.70 to v1.16, the 23 calls into them from MAIN OS and the 4 variables in degreetranspose's chunk
    are found, under the rules that clear the false names"""
    from dnfw.mods import inkey, waverider
    stock, mods = applied[:2]
    _, content = mods["waverider"]
    mine = {load for load, _ in inkey.chunks()}
    missing = [x for x in waverider.ram() if x.start not in mine]
    found = ramcheck.undeclared(stock, content, missing, waverider.NOT_RAM, **_facts(waverider))
    assert len(found) == 27 and {v & ~0xFFFF for _, v in found} == {0x467A0000, 0x467B0000}


def test_takes_long_holds_every_long_operand_in_the_code_that_executes(applied):
    """Every 6-byte instruction objdump decodes in a recorded code range, with a 32-bit address or immediate
    in words 2-3, has an opcode `takes_long` accepts: else the code rule could drop a real address."""
    from dnfw.mods import platform, waverider
    from dnfw.patch import area
    tool = next(filter(None, map(shutil.which, ("m68k-linux-gnu-objdump", "m68k-elf-objdump"))), None)
    assert tool, "no m68k objdump: unchecked is not passing"
    _, content = applied[1]["waverider"]
    images = {}
    for cid, blob in platform.split(content)[1]:
        if cid == area.CODE:
            c = area.CodeChunk.unpack(blob)
            images[c.load] = c.image
    seen = 0
    for load, spans in waverider.code_ranges().items():
        for lo, hi in spans:
            img = images[load][lo - load:hi - load]
            f = pathlib.Path(applied[2]) / f"code_{lo:08x}.bin"
            f.write_bytes(img)
            out = subprocess.run([tool, "-D", "-b", "binary", "-m", "m68k:cfv4e", f"--adjust-vma={lo:#x}", str(f)],
                                 capture_output=True, text=True, check=True).stdout
            for m in re.finditer(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{4} )+)\s*(.*)$", out, re.M):
                a, words, text = int(m.group(1), 16), m.group(2).split(), m.group(3)
                if len(words) != 3:
                    continue
                v = int(words[1] + words[2], 16)
                if not re.search(rf"(?<![0-9a-fx])(0x0*{v:x}|#{v}|#{v - (1 << 32)})(?![0-9a-f])", text):
                    continue
                seen += 1
                assert ramcheck.takes_long(int(words[0], 16)), f"{a:#x}: {text}"
    assert seen > 1000, seen


def test_takes_long_by_encoding():
    yes = [0x4EB9, 0x4EF9, 0x49F9, 0x4879, 0x2039, 0x23C0, 0x13C0, 0x33C1, 0x203C, 0x2F3C, 0x4239, 0x4AB9, 0x4AFD, 0x51FB,
           0x52B9, 0x0680, 0x0C81, 0xB0B9, 0xD1FC, 0x2079]
    no = [0x4680, 0x4681, 0x4E75, 0x4E71, 0x2001, 0x4005, 0x46AD, 0x60FF, 0x61FF, 0x4A80, 0x2F00, 0xFF3C, 0x51FC]
    assert all(ramcheck.takes_long(x) for x in yes) and not any(ramcheck.takes_long(x) for x in no)


def test_a_jump_and_its_filler_are_not_an_address_but_the_jump_is():
    """v1.20: only the word at + 4 of our `jmp ADDRESS; nop` patches is left out; each one's target is still checked"""
    from dnfw.mods import waverider
    by = {e["va"]: bytes.fromhex(e["new"]) for e in waverider.SPEC["edits"]}
    assert waverider.NOT_RAM
    for at in waverider.NOT_RAM:
        b = by[at - 4]
        assert len(b) == 8 and b[:2] == b"\x4e\xf9" and b[6:] == b"\x4e\x71"
        assert at - 2 not in waverider.NOT_RAM                       # (the jump's own address)


def _patched(op: bytes, target: int, follow: bytes, stock_op=b"\x43\xf9"):
    """a stock of NOPs with one 6-byte instruction and FOLLOW after it, and the same with a mod's OP TARGET over it"""
    from dnfw.mods import platform
    at = 0x1000
    stock = bytearray(b"\x4e\x71" * 0x1000)
    stock[at:at + 6] = stock_op + bytes.fromhex("42c5a9c4")
    stock[at + 6:at + 6 + len(follow)] = follow
    content = bytearray(stock)
    content[at:at + 6] = op + struct.pack(">I", target)
    return bytes(stock), bytes(content), platform.BASE + at


@pytest.mark.parametrize("op", [b"\x4e\xf9", b"\x4e\xb9"])
def test_the_seam_after_our_jump_is_not_an_address(op):
    """2026-12-30: DIRECT JUMP's `jmp 0x46ae46a6` before stock's 0x4df9 read as 0x46a64df9"""
    from dnfw.mods import RAM, Extent
    ours = [Extent(RAM, 0x46AE0000, 0x8000, "ours")]
    stock, content, at = _patched(op, 0x46AE46A6, bytes.fromhex("4df942c5a9c8"))
    assert (at + 4, 0x46A64DF9) in ramcheck.named(stock, content)       # (the raw scan does see it)
    assert ramcheck.undeclared(stock, content, ours) == []


def test_the_seam_rule_hides_no_real_name():
    """its controls: an undeclared target, another instruction's operand, and a jump that is stock's own"""
    from dnfw.mods import RAM, Extent
    ours = [Extent(RAM, 0x46AE0000, 0x8000, "ours")]
    follow = bytes.fromhex("4df942c5a9c8")
    stock, content, at = _patched(b"\x4e\xf9", 0x46AE46A6, follow)
    assert (at + 2, 0x46AE46A6) in ramcheck.undeclared(stock, content, [])                 # nobody declared the target
    stock, content, at = _patched(b"\x43\xf9", 0x46AE46A6, follow)
    assert ramcheck.undeclared(stock, content, ours) == [(at + 4, 0x46A64DF9)]             # a lea, not a jump: as before
    stock, content, at = _patched(b"\x4e\xf9", 0x46AE46A6, follow, stock_op=b"\x4e\xf9")
    assert ramcheck.undeclared(stock, content, ours) == [(at + 4, 0x46A64DF9)]             # stock's own jump: as before
    stock, content, at = _patched(b"\x4e\xf9", 0x46AE46A6, follow)
    content, o = bytearray(content), 0x1000 + 6
    content[o:o + 6] = bytes.fromhex("207946a64df8")
    assert (at + 8, 0x46A64DF8) in ramcheck.undeclared(stock, bytes(content), ours)        # the next instruction's own address
