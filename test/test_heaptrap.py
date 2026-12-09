"""The two checks for the USB MULTI power-on crash's kind (dc01bed, brought to main for v0.93), with their
negative controls: each must fail on the mistake it exists for.

- `symbols`: ship_gate.py's regular expression for a stock routine cast to a function returning a pointer.
  It must find the lines that crashed (16416b9's um.c `NEW`, the old dn2_memset/dn2_memcpy) and find nothing
  in today's csrc.
- HEAPTRAP (scripts/emulib/heaptrap.py): driven here through a stand-in for Unicorn, so every rule is shown to
  fire (a free inside the allocator's state, a double free, an unaligned free) and a clean malloc/free pair is
  shown not to.
"""
from __future__ import annotations

import ast
import pathlib
import re
import struct
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _rx(name):
    tree = ast.parse((ROOT / "scripts/ship_gate.py").read_text())
    src = (ROOT / "scripts/ship_gate.py").read_text()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return eval(ast.get_source_segment(src, node.value), {"re": re})  # noqa: S307 (our own source)
    raise AssertionError(f"{name} is gone from ship_gate.py: the symbols check cannot run")


def _ptr_ret():
    tree = ast.parse((ROOT / "scripts/ship_gate.py").read_text())
    src = (ROOT / "scripts/ship_gate.py").read_text()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ptr_ret" for t in node.targets):
            return eval(ast.get_source_segment(src, node.value), {"re": re})  # noqa: S307 (our own source)
    raise AssertionError("ptr_ret is gone from ship_gate.py: the symbols check cannot run")


CRASHED = [  # 16416b9 (the crash) and the header before dc01bed: each must be found
    "#define NEW     ((void *(*)(u32))0x40120264)                 /* operator new */",
    "    return ((void *(*)(void *, int, u32))DN2_MEMSET)(dst, c, n);",
    "    return ((void *(*)(void *, const void *, u32))DN2_MEMCPY)(dst, src, n);",
]
FINE = [  # the fixed forms: must not be found
    "#define NEW     ((u32 (*)(u32))0x40120264)",
    "    ((void (*)(void *, int, u32))DN2_MEMSET)(dst, c, n);",
]


WIDER = [  # v0.95 (RIFT v0.54, 2Y-C1): the spellings the first regex missed; each must be found
    "((void *(*)(void *,\n      u32))DN2_MEMSET)",                 # a cast split over lines (whitespace folded)
    "((void *(*)(void (*)(void), u32))0x40120264)",                # a function pointer among the arguments
    "((void *(*)(u32))stock_new_addr)",                             # a lower-case address name
]


@pytest.mark.parametrize("text", WIDER)
def test_symbols_regex_finds_the_wider_spellings(text):
    assert _ptr_ret().search(re.sub(r"\s+", " ", text)), text


def test_symbols_typedef_found_and_fixed_form_passes():
    rx = _rx("ptr_tdef")
    assert rx.search("typedef void *(*new_fn)(u32);")
    assert not rx.search("typedef u32 (*new_fn)(u32);")


@pytest.mark.parametrize("line", CRASHED)
def test_symbols_regex_finds_the_crash(line):
    assert _ptr_ret().search(line), line


@pytest.mark.parametrize("line", FINE)
def test_symbols_regex_passes_the_fix(line):
    assert not _ptr_ret().search(line), line


def test_csrc_has_no_pointer_returning_stock_routine():
    rx, td = _ptr_ret(), _rx("ptr_tdef")
    bad = [str(f.relative_to(ROOT)) for f in sorted((ROOT / "csrc").rglob("*")) if f.suffix in (".c", ".h")
           for text in (re.sub(r"\s+", " ", f.read_text(errors="replace")),) if rx.search(text) or td.search(text)]
    assert bad == []


class FakeUc:
    """Just what heaptrap.install uses: hook_add, reg_read (d0, a7), mem_read."""

    def __init__(self):
        self.hooks = {}
        self.regs = {}
        self.mem = {}

    def hook_add(self, kind, cb, begin=1, end=0, *a):
        self.hooks[begin] = cb

    def reg_read(self, r):
        return self.regs.get(r, 0)

    def mem_read(self, addr, n):
        return bytes(self.mem.get(addr + i, 0) for i in range(n))

    def call(self, addr):
        self.hooks[addr](self, addr, 2, None)


@pytest.fixture
def trap(monkeypatch):
    from emulib import heaptrap
    from unicorn import m68k_const as K
    exits, ends = [], []
    monkeypatch.setattr(heaptrap.atexit, "register", ends.append)
    monkeypatch.setattr(heaptrap.os, "_exit", exits.append)
    uc = FakeUc()
    heaptrap.install(uc)
    A = heaptrap.A

    def malloc(p):
        uc.regs[K.UC_M68K_REG_D0] = p
        uc.call(A(heaptrap.MALLOC_RTS))

    def free(p):
        sp = 0x40500000
        uc.regs[K.UC_M68K_REG_A7] = sp
        for i, b in enumerate(struct.pack(">I", p)):
            uc.mem[sp + 4 + i] = b
        uc.call(A(heaptrap.FREE))

    def verdict():
        for f in ends:
            f()
        return exits

    return malloc, free, verdict, heaptrap


def test_heaptrap_clean_pair_passes(trap, capsys):
    malloc, free, verdict, _ = trap
    malloc(0x42000010)
    free(0x42000010)
    malloc(0x42000010)          # the same block handed out again may be freed again
    free(0x42000010)
    assert verdict() == []
    assert "HEAPTRAP FAIL" not in capsys.readouterr().out


@pytest.mark.parametrize("case", ["state", "double", "unaligned"])
def test_heaptrap_fails_each_rule(trap, capsys, case):
    malloc, free, verdict, ht = trap
    if case == "state":
        free(ht.STATE_LO)       # 16416b9: the item built on the heap's own control block
    elif case == "double":
        malloc(0x42000020)
        free(0x42000020)
        free(0x42000020)
    else:
        free(0x42000031)
    assert verdict() == [ht.EXIT]
    assert "HEAPTRAP FAIL" in capsys.readouterr().out
