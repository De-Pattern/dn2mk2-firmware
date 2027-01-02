"""Every address above BSS a mod's bytes name must be RAM the mod declares.

The RAM above BSS (`0x466b74d0`..`0x48000000`) belongs to no one: the firmware
never addresses it, so every mod that uses it picks its addresses by hand and
declares them (`ram()`), and the platform compares the declarations. A
declaration that misses a range is invisible to that comparison. On 2026-09-30
lfo4's LFO state arrays at `0x46700000` were written by its edits but not
declared, the boot screen's stamp was placed on top of them, and the instrument
raised V04 at `0x46700000`.

So this reads the bytes instead of trusting the list. It applies the mod alone
to stock, takes every changed run of MAIN OS and every `CODE` chunk image, and
finds each word-aligned 32-bit value in that window. A value is accounted for
when it falls inside the mod's own `ram()` or inside the platform's data window.
Two idioms name an address just outside a range without using it: a base
minus a field offset (lfo4's table accessors hold `0x468fffcc`, the relocated
table less 52, as stock holds its own table less 52) and an end pointer a loop
compares against. So a value within `SLACK` bytes of a declared range counts as
that range's. The scan stops at `0x47000000`: nothing is placed above it, and
the stack descends from `0x48000000`.

What is left is reported: a missing declaration, or bytes that only look like an
address (two instructions, ASCII). A mod lists the second kind in `NOT_RAM`,
each with the place it was disassembled at, so the next change to the mod is
checked afresh rather than waved through.

A mod whose CODE chunks are rebuilt (compiled C) cannot keep such a list: its
places move with every rebuild (the audit's F66, pass 27). So inside its CODE
chunks three kinds of bytes are told apart by what they are, from facts the
build records, not from places:

- **Code** (`code`: the ranges the ship gate's ColdFire step checks as
  instructions). A ColdFire instruction is at most three words, and a 32-bit
  address or immediate always fills words 2-3 of a 6-byte one. So a value at
  `at` can be an instruction's operand only when the word at `at - 2` is an
  opcode that takes one (`takes_long`, measured from the disassembler). Any
  other value there is opcode bytes (`not.l %d0` is 0x4680), whatever the
  stream's alignment, so no disassembler's sync is trusted.
- **The DSP's data** (`data`: chunks the ColdFire sends on as bytes and never
  reads a word of, as the ship gate's `DATA_ONLY`): skipped.
- **Other data**: a value read across the seam of two values that both fall in
  declared RAM (a pointer table at 2 mod 4, read 2 bytes on) is not one; nor are
  four printable characters followed by a NUL or a fifth (a name). An odd
  pointer whose four bytes are all printable, followed by a NUL, would be read
  as text: no address any mod declares has that form today.

Outside CODE chunks (the mod's changed runs of MAIN OS) one kind of bytes is told apart: the seam
after a jump of ours. A patch `jmp ADDRESS` or `jsr ADDRESS` is 6 bytes, so the 32 bits read at
its + 4 are the address's low half and the next instruction's opcode (2026-12-30: 0x46ae46a6 and
stock's 0x4df9 read as 0x46a64df9, by where that build's code happened to end). It is left out only
when the opcode at + 0 is the mod's own (stock's word there differs) and the address at + 2 is in
declared RAM; an undeclared target is still reported, at + 2, and so is the seam then.

One subject: that comparison. Applying the mod is the caller's business.
"""

from __future__ import annotations

import functools
import pathlib
import re
import shutil
import struct
import subprocess
import tempfile

from . import RAM, ModError, platform
from ..patch import area

LO, HI = 0x466B74D0, 0x47000000
SLACK = 64


def _words(data: bytes, base: int) -> list[tuple[int, int]]:
    """(address of the word, its value) for every value in the window."""
    out = []
    for at in range(0, len(data) - 3, 2):
        v = struct.unpack_from(">I", data, at)[0]
        if LO <= v < HI:
            out.append((base + at, v))
    return out


def named(stock: bytes, content: bytes) -> list[tuple[int, int]]:
    """Addresses above BSS that CONTENT names and STOCK does not."""
    found = []
    n = len(stock)
    i = 0
    while i < n:
        if stock[i] == content[i]:
            i += 1
            continue
        j = i
        while j < n and stock[j] != content[j]:
            j += 1
        lo, hi = max(0, i - 3) & ~1, min(n, j + 3)        # a word straddling the run
        found += [(platform.BASE + a, v) for a, v in _words(bytes(content[lo:hi]), lo)
                  if not (LO <= struct.unpack_from(">I", stock, a)[0] < HI)]
        i = j
    if len(content) > platform.STOCK_LENGTH:
        for cid, data in platform.split(content)[1]:
            if cid == area.CODE:
                code = area.CodeChunk.unpack(data)
                found += _words(code.image, code.load)
    return sorted(set(found))


OBJDUMP_NAMES = ("m68k-linux-gnu-objdump", "m68k-elf-objdump", "m68k-none-elf-objdump")
_MARK = 0x46801234                  # a value in the window, as each probe's words 2-3


@functools.lru_cache(maxsize=None)
def long_opcodes() -> frozenset[int]:
    """Every opcode word the ColdFire disassembler decodes as a 6-byte instruction whose words 2-3
    are one 32-bit address or immediate: all 65,536 probed, each followed by `_MARK` and five NOPs.

    The same decoder (binutils, -m m68k:cfv4e) the ship gate's ColdFire step reads and our C is
    assembled with. Where it is looser than the CPU (it takes ORI.L #imm with any mode bits as
    `,Dn`), the set only grows: a false name may stay, a real one is never dropped. A rule written
    by hand missed two (SWBEG.L 0x4AFD and TPF.L 0x51FB, audit pass 27), so the set is measured.
    No disassembler: refused, since an unchecked check is not passing."""
    tool = next(filter(None, map(shutil.which, OBJDUMP_NAMES)), None)
    if tool is None:
        raise ModError(f"ramcheck needs an m68k objdump ({', '.join(OBJDUMP_NAMES)}): none found")
    probe = b"".join(struct.pack(">HI", op, _MARK) + b"\x4e\x71" * 5 for op in range(0x10000))
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "probe.bin"
        f.write_bytes(probe)
        out = subprocess.run([tool, "-D", "-b", "binary", "-m", "m68k:cfv4e", str(f)],
                             capture_output=True, text=True, check=True).stdout
    mark = re.compile(rf"(?<![0-9a-fx])(0x0*{_MARK:x}|#{_MARK})(?![0-9a-f])")
    seen, longs = 0, set()
    for m in re.finditer(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{4} )+)\s*(.*)$", out, re.M):
        at = int(m.group(1), 16)
        if at % 16:
            continue
        seen += 1
        if len(m.group(2).split()) == 3 and mark.search(m.group(3)):
            longs.add(at // 16)
    if seen != 0x10000:
        raise ModError(f"the opcode probe lost its alignment ({seen} of 65536 decoded at their place)")
    return frozenset(longs)


def takes_long(op: int) -> bool:
    """Can OP begin a 6-byte instruction whose words 2-3 are a 32-bit address or immediate?"""
    return op in long_opcodes()


def _text(b: bytes) -> bool:
    return (len(b) >= 5 and all(0x20 <= c < 0x7F for c in b[:4])
            and (b[4] == 0 or 0x20 <= b[4] < 0x7F))


def undeclared(stock: bytes, content: bytes, ram, not_ram=(), code=(), data=()) -> list[tuple[int, int]]:
    """(where, value) for each named address no declared range holds.

    NOT_RAM: the places (`where`) a mod has shown not to hold an address.
    CODE: [(lo, hi)] the instruction ranges of its CODE chunks (the module's docstring).
    DATA: the load addresses of its CODE chunks that are the DSP's data, never read as words."""
    ranges = [(x.start, x.end) for x in list(ram) + platform.ram() if x.section == RAM]
    skip = set(not_ram)

    def held(v: int) -> bool:
        return any(lo - SLACK <= v < hi + SLACK for lo, hi in ranges)

    def after_our_jump(at: int) -> bool:
        """True when AT, in MAIN OS, is the seam after a jmp / jsr the mod put there, to RAM it declares"""
        o = at - platform.BASE - 4
        if not 0 <= o <= len(stock) - 8:
            return False
        op = bytes(content[o:o + 2])
        return (op in (b"\x4e\xf9", b"\x4e\xb9") and bytes(stock[o:o + 2]) != op
                and held(struct.unpack_from(">I", content, o + 2)[0]))

    chunks = []
    if len(content) > platform.STOCK_LENGTH:
        for cid, blob in platform.split(content)[1]:
            if cid == area.CODE:
                c = area.CodeChunk.unpack(blob)
                chunks.append((c.load, c.image))

    def why_not(at: int) -> bool:
        """True when the bytes at AT, inside a CODE chunk, are shown not to be an address"""
        for load, img in chunks:
            if load <= at < load + len(img):
                break
        else:
            return after_our_jump(at)                   # a changed run of MAIN OS
        if load in data:
            return True
        o = at - load
        if any(lo <= at - 2 and at + 4 <= hi for lo, hi in code):
            return not takes_long(struct.unpack_from(">H", img, o - 2)[0])
        word = lambda k: struct.unpack_from(">I", img, k)[0] if 0 <= k <= len(img) - 4 else None
        a, b = word(o - 2), word(o + 2)
        if a is not None and b is not None and LO <= a < HI and LO <= b < HI and held(a) and held(b):
            return True
        return _text(img[o:o + 5])

    return [(at, v) for at, v in named(stock, content)
            if at not in skip and not held(v) and not why_not(at)]
