"""The exception trap, in every emulator step (2027-01-01; audit pass 46, F102).

A CPU exception raised by our code in the emulator runs stock's default handler, which prints its fault over the UART
(FAULT_PRINTER) and may, by luck, come back: the step then passed, the fault in no verdict. The harness itself raised one
a period (it entered the audio interrupt with no exception frame), so nobody could read the reports.

With DNFW_EXCTRAP=1 (the gate sets it for every emulator step) every entry of the fault printer is recorded with the
exception's vector, its PC and the callers; so is a page first touched by an instruction fetch where nothing was mapped
(a jump into nowhere: digikit maps it and goes on). When the process ends, any of them prints `EXCTRAP FAIL ...` and the
process exits 96, failing the step whatever it found. BITREV (an instruction the emulator lacks) is emulated before the
printer runs (emulib/machine.py), so it is not counted. Its control: scripts/emu_exctrap_control.py."""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[2] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import atexit
import json
import os
import struct
import sys

FAULT_PRINTER = 0x4011EA6A                      # stock's: V%02x M%x P%08x, its argument the exception frame
EXIT = 96


def install(uc, m=None) -> None:
    """UC the machine's Unicorn; M digikit's machine, whose `faults` are its first touches of unmapped pages"""
    from unicorn import UC_HOOK_CODE
    from unicorn import m68k_const as K
    seen = {"n": 0, "first": []}

    def printer(uc, address, size, user):
        seen["n"] += 1
        if len(seen["first"]) >= 8:
            return
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        try:
            words = struct.unpack(">24I", bytes(uc.mem_read(sp, 96)))
            fv, _sr, pc = struct.unpack(">HHI", bytes(uc.mem_read(words[1], 8)))
            past = struct.unpack(">24I", bytes(uc.mem_read(words[1] + 8, 96)))
        except Exception:                       # noqa: BLE001
            seen["first"].append({"vector": None, "pc": None, "sp": f"{sp:#010x}"})
            return
        callers = [f"{v:#010x}" for v in past if 0x40000400 <= v < A(0x40220000) or 0x46700000 <= v < 0x46B00000][:6]
        seen["first"].append({"vector": (fv >> 2) & 0xFF, "pc": f"{pc:#010x}", "callers": callers})

    uc.hook_add(UC_HOOK_CODE, printer, begin=A(FAULT_PRINTER), end=A(FAULT_PRINTER))

    def at_exit():
        lost = [{k: (f"{v:#x}" if isinstance(v, int) else str(v)) for k, v in r.items()}
                for r in (getattr(m, "faults", None) or []) if any("fetch" in str(k) for k in r.get("kinds", {}))]
        if seen["n"] or lost:
            sys.stdout.flush()
            print(f"EXCTRAP FAIL: {seen['n']} CPU exception(s): {json.dumps(seen['first'])}; "
                  f"{len(lost)} fetch(es) from an unmapped page: {json.dumps(lost[:4])}", flush=True)
            sys.stderr.flush()
            os._exit(EXIT)

    atexit.register(at_exit)
