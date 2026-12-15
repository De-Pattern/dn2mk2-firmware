"""v0.96: live recording's step clear in one setter call (csrc/sampler/recclear.S,
docs/record-clear.md; Ericxgao, PR #6 item 1) against stock's five calls, in the emulator.

The same live recording runs twice from the same snapshot: on the build (the hook at
0x40054850) and on its control (the same build with those 8 bytes put back to stock).
REC + PLAY with KEYBOARD on, then 7 trig keys held together and let go, four times, the
sequencer ticking and the audio interrupt firing at its rate (--isr-frame). Then:

1. the hook ran: rc_batched > 0 calls batched, and rc_native > 0 handed back to stock (the
   step clear's other callers);
2. the setter ran fewer times than on the control, and the step clear as often;
3. the pattern and project memory are identical, byte for byte: every mapped byte in
   0x41000000..0x42000000 (the patterns, the step words the setter writes, their locks) and
   0x80000000..0x80100000 (the kit), and nothing faulted on either run.

What may differ, and is not compared: stacks, the message queue's counters and the views'
heap objects (the hook sends four fewer notifications a call), the scheduler's tick times,
our counters. `--break` puts a wrong mask in the batch (0x7800 for 0x7801: bit 0, the step's
trig, is not cleared): the run must FAIL on fact 3 (the negative control).

Usage: emu_recclear.py --build DIR --snapshot SNAP [--break] [--json OUT]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SITE, STOCK = 0x40054850, bytes.fromhex("4feffff048d7041c")
SETTER = 0x40054690
BASE = 0x40000400
COMPARED = ((0x41000000, 0x42000000, "the patterns: step words, locks, notes"),
            (0x80000000, 0x80100000, "the kit"))
KEYS = ",".join([f"press:{k}" for k in range(25, 32)] + ["seq:2"]
                + [f"release:{k}" for k in range(25, 32)] + ["seq:2"])


def load_dump(path: pathlib.Path) -> dict[int, bytes]:
    out = {}
    with open(path, "rb") as fh:
        while True:
            head = fh.read(8)
            if not head:
                break
            lo, n = struct.unpack(">II", head)
            out[lo] = fh.read(n)
    return out


def span(mem: dict[int, bytes], lo: int, hi: int) -> bytes:
    """the mapped bytes in lo..hi, each region with its base (unmapped pages left out)"""
    parts = []
    for base in sorted(mem):
        data = mem[base]
        a, b = max(lo, base), min(hi, base + len(data))
        if a < b:
            parts.append(struct.pack(">I", a) + data[a - base:b - base])
    return b"".join(parts)


def first_diff(x: dict[int, bytes], y: dict[int, bytes], lo: int, hi: int):
    for base in sorted(x):
        if base not in y:
            return base
        a, b = max(lo, base), min(hi, base + len(x[base]))
        if a >= b:
            continue
        p, q = x[base][a - base:b - base], y[base][a - base:b - base]
        if p != q:
            k = next(i for i in range(len(p)) if p[i] != q[i])
            return a + k
    return None


def layout(sec3: bytes) -> dict[str, int]:
    """rc_batch from the build's jmp at 0x40054850; rc_batched and the batch's 0x7801 word in the
    page code's chunk (this tree's waverider_code.json, which the gate's rebuild step ties to the build)"""
    spec = json.loads((ROOT / "src/dnfw/mods/waverider_code.json").read_text())
    entry = struct.unpack(">I", sec3[SITE - BASE + 2:SITE - BASE + 6])[0]
    edit = next(e for e in spec["edits"] if e["va"] == SITE)
    if struct.unpack(">I", bytes.fromhex(edit["new"])[2:6])[0] != entry:
        raise SystemExit("FAIL: the build's hook is not this tree's")
    load, code = spec["c_chunk"]["load"], bytes.fromhex(spec["c_chunk"]["code"])
    o = entry - load
    at = code.index(bytes.fromhex("52b9"), o)                   # addq.l #1, rc_batched
    mask = code.index(bytes.fromhex("48787801"), o)             # pea 0x7801
    if mask - o > 0x80:
        raise SystemExit("FAIL: the batch's mask is not where rc_batch is")
    return {"rc_batched": struct.unpack(">I", code[at + 2:at + 6])[0], "rc_mask": load + mask + 2}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True, help="a directory with the build's section_3_MAIN_OS.bin")
    p.add_argument("--snapshot", required=True)
    p.add_argument("--venv", default=str(ROOT.parent / "digikit/.venv/bin/python"))
    p.add_argument("--break", dest="brk", action="store_true")
    p.add_argument("--json", default=None)
    a = p.parse_args()

    sec3 = (pathlib.Path(a.build) / "section_3_MAIN_OS.bin").read_bytes()
    if sec3[SITE - BASE:SITE - BASE + 2] != b"\x4e\xf9":
        print("FAIL: the build has no hook at 0x40054850")
        return 1
    lay = layout(sec3)
    counters = lay["rc_batched"]
    work = pathlib.Path(tempfile.mkdtemp(prefix="recclear-"))
    hooked, control = bytearray(sec3), bytearray(sec3)
    control[SITE - BASE:SITE - BASE + 8] = STOCK
    runs = {}
    for name, image in (("hooked", hooked), ("control", control)):
        d = work / name
        d.mkdir()
        (d / "section_3_MAIN_OS.bin").write_bytes(bytes(image))
        steps = ["wait:6", "tap:18", "wait:4", "press:19", "wait:2", "tap:20", "wait:2", "release:19",
                 "wait:4", KEYS, KEYS, KEYS, KEYS, f"mem:{counters:#x}:8", f"ramdump:{name}"]
        if a.brk and name == "hooked":
            steps.insert(0, f"poke:{lay['rc_mask']:#x}:7800")      # `pea 0x7801` -> `pea 0x7800`
        cmd = [a.venv, "-u", str(HERE / "emu_waverider_menu.py"), "--root", str(ROOT), "--build", str(d),
               "--snapshot", a.snapshot, "--steps", ",".join(steps), "--count", hex(SITE),
               "--count", hex(SETTER), "--isr-frame", "75000", "--png-dir", str(work),
               "--json", str(work / f"{name}.json")]
        r = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
        if r.returncode != 0 or not (work / f"{name}.json").exists():
            print(f"FAIL: the {name} run did not finish: {(r.stdout + r.stderr)[-800:]}")
            return 1
        runs[name] = json.loads((work / f"{name}.json").read_text())

    facts: dict[str, tuple[bool, str]] = {}
    h, c = runs["hooked"], runs["control"]
    mem = bytes.fromhex(next(iter(h["memory"].values())))
    batched, native = struct.unpack(">II", mem)
    facts["1 the hook ran: calls batched, the others handed back to stock"] = (
        batched > 0 and native > 0, f"{batched} batched, {native} to stock")
    hs, cs = h["counts"], c["counts"]
    facts["2 the step clear as often, the setter fewer times than stock's"] = (
        hs[hex(SITE)] == cs[hex(SITE)] and hs[hex(SETTER)] < cs[hex(SETTER)],
        f"step clear {hs[hex(SITE)]} / {cs[hex(SITE)]}, setter {hs[hex(SETTER)]} / {cs[hex(SETTER)]}")
    dh, dc = load_dump(work / "hooked.ram"), load_dump(work / "control.ram")
    bad = []
    for lo, hi, what in COMPARED:
        at = first_diff(dc, dh, lo, hi)
        if at is not None:
            bad.append(f"{what}: first difference at {at:#x}")
    nofault = not h["faults"] and not c["faults"] and not h["fault_reports"] and not c["fault_reports"]
    facts["3 the patterns and the kit identical to stock's, byte for byte; no fault"] = (
        not bad and nofault, "; ".join(bad) or ("identical" if nofault else "a fault"))
    ok = True
    for k, (good, why) in facts.items():
        print(f"{'PASS' if good else 'FAIL'}  {k}: {why}")
        ok &= good
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({k: [g, w] for k, (g, w) in facts.items()}, indent=1))
    print("each fact passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
