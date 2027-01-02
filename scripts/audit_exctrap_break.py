"""Audit pass 47: try to break EXCTRAP (emulib/exctrap.py, the build session's answer to F102).

Each case runs in a process of its own, as a gate step does, with the gate's EMU_ENV (LOWTRAP, HEAPTRAP, EXCTRAP): the
snapshot restored through emulib.machine.Machine (the class every ColdFire gate step uses), a few instructions of ours
written into RAM, called the way guest_call calls (a jsr frame whose return is a sentinel), then the process ends
normally. Reported per case: how the call ended (at the sentinel, or stopped early), digikit's halt_vec, the printer's
entries, the new first-touch records, and the process's exit code and trap line (what the gate judges).

    DT2_SECTIONS=../sec111 ../digikit/.venv/bin/python -u audit_exctrap_break.py --root ROOT [--case NAME] [--json OUT]

No case is firmware code: each is what a wild pointer, a jump through a bad pointer or a stray instruction in our
code would run. The vector table dump (--case table) reads the snapshot's VBR table (0x40000000).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import struct
import subprocess
import sys

CODE = 0x46A30000          # RAM on the unit (below SMP_MIRROR's end, above the harness's scratch)
SENT = 0x46A2F000
STACK = 0x46A2E000
PRINTER = 0x4011EA6A       # stock's fault printer (1.11)

def w(*hx):
    return bytes.fromhex("".join(hx))

RTS = "4e75"
CASES = {
    # name: (code, what the unit does)
    "illegal":        (w("4afc", RTS), "ILLEGAL: vector 4"),
    "div0":           (w("7200", "4c410000", RTS), "divu.l by zero: vector 5"),
    "linea":          (w("a000", RTS), "line-A: vector 10"),
    "linef":          (w("ffff", RTS), "line-F: vector 11"),
    "odd_pc":         (w("4ef9", f"{CODE + 0x101:08x}"), "a jump to an odd address: address error, vector 3"),
    "fetch_unmapped": (w("4ef9", "50000000"), "a jump to a page nothing mapped"),
    "fetch_after_read": (w("20395010 0000".replace(" ", ""), "4ef9", "50100000"),
                         "a read of a page outside RAM, then a jump into it"),
    "fetch_after_write": (w("33fc4e75", "50200000", "4ef9", "50200000"),
                          "a word written outside RAM (an rts), then a jump into it"),
    "write_low":      (w("23c0", "00000100", RTS), "a write below 0x40000000 (the v0.44 freeze's region)"),
    "read_low":       (w("2039", "00000100", RTS), "a read below 0x40000000 (LOWTRAP's case, the control)"),
    "write_high":     (w("23c0", "50300000", RTS), "a write above the unit's RAM"),
    "read_high":      (w("2039", "50400000", RTS), "a read above the unit's RAM"),
    "halt":           (w("4ac8", RTS), "HALT (the CPU stops on the unit, or an illegal instruction when not enabled)"),
    "stop":           (w("4e722000", RTS), "STOP #0x2000 (waits for an interrupt)"),
    "priv":           (w("46fc0000", "46fc2000", RTS), "move to SR in user mode: privilege violation, vector 8"),
}
for n in range(16):
    CASES[f"trap{n}"] = (w(f"{0x4e40 | n:04x}", RTS), f"TRAP #{n}: vector {32 + n}")


def child(a) -> int:
    root = pathlib.Path(a.root)
    sys.path[:0] = [str(root / "scripts"), str(root / "src")]
    from emulib.machine import Machine
    from unicorn import UC_HOOK_CODE
    from unicorn import m68k_const as K
    m = Machine(a.snapshot)
    uc = m.uc
    if a.case == "table":
        rows = [struct.unpack(">I", m.read(0x40000000 + 4 * v, 4))[0] for v in range(256)]
        bad = {v: f"{h:#010x}" for v, h in enumerate(rows) if h == 0 or h >= 0x48000000}
        hist = {}
        for v, h in enumerate(rows):
            hist.setdefault(f"{h:#010x}", []).append(v)
        halt_vec_word = struct.unpack(">I", m.read(0x40000000 + 4 * 0x101, 4))[0]
        print("TABLE " + json.dumps({"no_handler": bad, "handlers": hist,
                                     "vbr_plus_0x404 (digikit's vector for EXCP_HALT_INSN 0x101)": f"{halt_vec_word:#010x}"}))
        return 0
    code, _ = CASES[a.case]
    hits = {"printer": 0, "first": []}

    def printer(uc_, address, size, user):
        hits["printer"] += 1
        sp = uc_.reg_read(K.UC_M68K_REG_A7)
        try:
            frame = struct.unpack(">I", bytes(uc_.mem_read(sp + 4, 4)))[0]
            fv, _sr, pc = struct.unpack(">HHI", bytes(uc_.mem_read(frame, 8)))
            hits["first"].append({"vector": (fv >> 2) & 0xFF, "pc": f"{pc:#010x}"})
        except Exception:                       # noqa: BLE001
            pass
        uc_.emu_stop()                          # the case ends at the printer: what follows is stock's handler
    uc.hook_add(UC_HOOK_CODE, printer, begin=PRINTER, end=PRINTER)
    blocks = {"n": 0, "last": None}
    from unicorn import UC_HOOK_BLOCK

    def blk(uc_, address, size, user):
        blocks["n"] += 1
        blocks["last"] = address
        if blocks["n"] > 200_000:
            uc_.emu_stop()
    uc.hook_add(UC_HOOK_BLOCK, blk)
    f0 = len(getattr(m.m, "faults", []))
    m.write(CODE, code + bytes(16))
    m.write(SENT, w("4e714e71"))
    m.write(STACK, struct.pack(">I", SENT) + bytes(12))
    m.flush()
    uc.reg_write(K.UC_M68K_REG_A7, STACK)
    m.m.halt_vec = None
    err = None
    try:
        uc.emu_start(CODE, SENT, count=2_000_000)
    except Exception as e:                      # noqa: BLE001
        err = repr(e)
    pc = uc.reg_read(K.UC_M68K_REG_PC)
    new = [{"page": f"{r['page']:#x}", "first_pc": f"{r['first_pc']:#x}", "kinds": dict(r["kinds"])}
           for r in getattr(m.m, "faults", [])[f0:]]
    print("CASE " + json.dumps({"case": a.case, "end_pc": f"{pc:#010x}", "at_sentinel": pc == SENT,
                                "halt_vec": m.m.halt_vec, "uc_error": err, "printer": hits["printer"],
                                "exceptions": hits["first"], "blocks": blocks["n"], "last_block": f"{blocks['last'] or 0:#010x}",
                                "first_touches": new}), flush=True)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--snapshot", default=None)
    p.add_argument("--case", default=None)
    p.add_argument("--json", default=None)
    a = p.parse_args()
    root = pathlib.Path(a.root).resolve()
    a.snapshot = a.snapshot or str(root.parent / "digikit/out/snapshots/dn2-1.11/ui800M-v014.snap")
    if a.case:
        return child(a)
    env = {**os.environ, "DT2_MAIN_IMG": str(pathlib.Path(os.environ["DT2_SECTIONS"]).resolve() / "section_3_MAIN_OS.bin"),
           "DNFW_EMU_FLAGS": '{"weakptr": false}', "DNFW_LOWTRAP": "1", "DNFW_HEAPTRAP": "1", "DNFW_EXCTRAP": "1"}
    out = {}
    for name in ["table", *CASES]:
        r = subprocess.run([sys.executable, "-u", __file__, "--root", str(root), "--snapshot", a.snapshot, "--case", name],
                           capture_output=True, text=True, env=env, cwd=root, timeout=900)
        rec = {"rc": r.returncode}
        for ln in r.stdout.splitlines():
            if ln.startswith(("CASE ", "TABLE ")):
                rec.update(json.loads(ln.split(" ", 1)[1]))
            elif ln.startswith(("EXCTRAP FAIL", "LOWTRAP FAIL", "HEAPTRAP FAIL")):
                rec.setdefault("trap_lines", []).append(ln[:400])
        if r.returncode not in (0, 96, 97, 98):
            rec["tail"] = (r.stdout + r.stderr)[-1200:]
        if name != "table":
            rec["unit"] = CASES[name][1]
            rec["gate_fails_it"] = r.returncode != 0
        out[name] = rec
        brief = {k: rec.get(k) for k in ("rc", "at_sentinel", "halt_vec", "printer", "exceptions", "first_touches", "uc_error")}
        print(name, json.dumps(brief)[:600], flush=True)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
