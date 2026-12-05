"""The allocator guard, in every emulator step (2026-12-05; QA-REPLY-usbmulti-boot-crash).

USB MULTI/MIDI's menu item read operator new's result from a0 instead of d0: a0 held the heap's own
control structure (0x4029EBA0), so the item was built on it and it was freed four times, at every
power-on. The gate's power-on step caught it only because the wreck happened to fault. With
DNFW_HEAPTRAP=1 (the gate sets it for every emulator step) this records every block malloc returns
(d0 at its one rts, 0x401201BA) and checks every free (0x401201EE, its argument at 4(sp)):
- a free inside the allocator's own state (0x4029EBA0..0x4029EBC0),
- a free of a block already freed and not returned again since (a double free),
- a free of an address that is not word-aligned,
each recorded with its PC's callers; when the process ends, any of them prints `HEAPTRAP FAIL ...`
and the process exits 98, failing the step. Blocks allocated before the step's snapshot are not
known, so a free of one of those is not a failure unless it breaks one of the rules above."""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[2] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import atexit
import json
import os
import struct
import sys

MALLOC_RTS = 0x401201BA
FREE = 0x401201EE
STATE_LO, STATE_HI = 0x4029EBA0, 0x4029EBC0
EXIT = 98


def install(uc) -> None:
    from unicorn import UC_HOOK_CODE
    from unicorn import m68k_const as K
    live: set[int] = set()
    freed: set[int] = set()
    bad = {"n": 0, "first": [], "mallocs": 0, "frees": 0}
    lo, hi = A(STATE_LO), A(STATE_HI)

    def callers(sp: int) -> list[str]:
        try:
            words = struct.unpack(">32I", bytes(uc.mem_read(sp, 128)))
        except Exception:                       # noqa: BLE001
            return []
        return [f"{v:#010x}" for v in words if 0x40000400 <= v < A(0x40220000) or 0x46700000 <= v < 0x46B00000][:6]

    def on_malloc(uc, address, size, user):
        p = uc.reg_read(K.UC_M68K_REG_D0) & 0xFFFFFFFF
        bad["mallocs"] += 1
        if p:
            live.add(p)
            freed.discard(p)

    def on_free(uc, address, size, user):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        p = struct.unpack(">I", bytes(uc.mem_read(sp + 4, 4)))[0]
        bad["frees"] += 1
        if p == 0:
            return
        why = None
        if lo <= p < hi:
            why = "inside the allocator's own state"
        elif p in freed:
            why = "already freed"
        elif p & 3:
            why = "not word-aligned"
        if why:
            bad["n"] += 1
            if len(bad["first"]) < 8:
                bad["first"].append({"free": f"{p:#010x}", "why": why, "callers": callers(sp)})
            return
        freed.add(p)
        live.discard(p)

    uc.hook_add(UC_HOOK_CODE, on_malloc, begin=A(MALLOC_RTS), end=A(MALLOC_RTS))
    uc.hook_add(UC_HOOK_CODE, on_free, begin=A(FREE), end=A(FREE))

    def at_exit():
        if bad["n"]:
            sys.stdout.flush()
            print(f"HEAPTRAP FAIL: {bad['n']} bad free(s) of {bad['frees']} ({bad['mallocs']} mallocs seen): "
                  f"{json.dumps(bad['first'])}", flush=True)
            sys.stderr.flush()
            os._exit(EXIT)

    atexit.register(at_exit)
