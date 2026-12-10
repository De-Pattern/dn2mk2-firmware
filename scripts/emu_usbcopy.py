"""v0.96: USB audio's two fixed-stride copies inline (csrc/sampler/usbcopy.S,
docs/usb-copy.md; Ericxgao, PR #6 item 2) against stock's memcpy loops, instruction by
instruction in the emulator's CPU (unicorn, ColdFire V4e).

Stock's USB audio code copies each frame with calls to its memcpy (0x40134490):

  full    0x40003264..0x400032ae  d3 frames: 56 B from the padded source (stride 64, its start
                                  at sp+44) and 84 B from the packed source (d6) into one
                                  140-byte frame at a4
  returns 0x40003480..0x400034a4  d4 frames: 32 B from d7 (stride 32) into the lower half of
                                  each 64-byte frame at d6

The build jumps from each loop's start to its own copy and back to the loop's end. Each case
runs both from the same state: random bytes in the buffers and around them, the registers
as stock sets them. Then the bytes of every buffer (and 64 around each) must be identical,
and d2..d7, a2..a6 and sp. a0, a1, d0 and d1 are memcpy's scratch: after each loop's end
stock writes each before reading it (docs/usb-copy.md lists where).

Cases: 0, 1, 2, 7, 8 and 32 frames, and a negative count; buffers on 4- and 2-byte
boundaries; 40 random states each. `--break` drops one long from each copy (the negative
control: both facts must FAIL).

Usage: emu_usbcopy.py --build SECTION_3.bin --stock SECTION_3.bin [--break]
"""

from __future__ import annotations

import argparse
import json
import pathlib
import random
import struct
import sys

from unicorn import Uc, UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, UcError
from unicorn import m68k_const as K

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = 0x40000400
MEMCPY = 0x40134490
LOOPS = {"full": (0x40003264, 0x400032ae), "returns": (0x40003480, 0x400034a4)}
SCRATCH, SCRATCH_LEN = 0x48000000, 0x00100000         # clear of the page code (0x46ac0000..)
STACK = SCRATCH + 0xF0000
D = [getattr(K, f"UC_M68K_REG_D{i}") for i in range(8)]
A = [getattr(K, f"UC_M68K_REG_A{i}") for i in range(8)]
KEPT = [("d", i) for i in range(2, 8)] + [("a", i) for i in range(2, 8)]


def cpu(image: bytes, chunk: tuple[int, bytes] | None) -> Uc:
    uc = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
    uc.ctl_set_cpu_model(K.UC_CPU_M68K_CFV4E)
    size = (len(image) + 0x400 + 0xFFFFF) & ~0xFFFFF
    uc.mem_map(0x40000000, size)
    uc.mem_write(BASE, image)
    uc.mem_map(SCRATCH, SCRATCH_LEN)
    if chunk is not None:
        lo = chunk[0] & ~0xFFFF
        if not (SCRATCH <= lo < SCRATCH + SCRATCH_LEN):
            uc.mem_map(lo, (chunk[0] - lo + len(chunk[1]) + 0xFFFF) & ~0xFFFF)
        uc.mem_write(chunk[0], chunk[1])
    return uc


def case(rng: random.Random, which: str, frames: int, align: int) -> dict:
    """registers and buffers for one run of one loop"""
    mem = bytes(rng.getrandbits(8) for _ in range(0x20000))
    s = {"mem": mem, "regs": {f"d{i}": rng.getrandbits(32) for i in range(8)}}
    s["regs"].update({f"a{i}": rng.getrandbits(32) & ~1 for i in range(7)})
    sp = STACK
    s["regs"]["a7"] = sp
    buf = SCRATCH + 0x1000 + align
    if which == "full":
        s["regs"]["d3"] = frames                    # frames
        s["regs"]["d7"] = 0
        s["regs"]["d6"] = buf + 0x8000              # the packed source, 84 B a frame
        s["regs"]["a4"] = buf + 0x10000             # the destination, 140 B a frame
        s["regs"]["a3"] = MEMCPY
        s["stack"] = {44: buf}                      # the padded source, stride 64
    else:
        s["regs"]["d4"] = frames
        s["regs"]["d5"] = 0
        s["regs"]["d7"] = buf                       # the source, stride 32
        s["regs"]["d6"] = buf + 0x10000             # the destination, stride 64
        s["regs"]["a6"] = MEMCPY
        s["stack"] = {}
    return s


def run(uc: Uc, which: str, s: dict) -> tuple[bytes, dict]:
    start, end = LOOPS[which]
    uc.reg_write(K.UC_M68K_REG_SR, 0x2700)         # first: SR's S bit picks the stack pointer A7 is
    uc.mem_write(SCRATCH, s["mem"])
    uc.mem_write(SCRATCH + 0x20000, bytes(SCRATCH_LEN - 0x20000))
    for k, v in s["regs"].items():
        uc.reg_write((D if k[0] == "d" else A)[int(k[1])], v & 0xFFFFFFFF)
    for off, v in s["stack"].items():
        uc.mem_write(s["regs"]["a7"] + off, struct.pack(">I", v))
    uc.emu_start(start, end, count=2_000_000)
    if uc.reg_read(K.UC_M68K_REG_PC) != end:
        raise RuntimeError(f"{which}: stopped at {uc.reg_read(K.UC_M68K_REG_PC):#x}, not {end:#x}")
    regs = {f"{r}{i}": uc.reg_read((D if r == "d" else A)[i]) & 0xFFFFFFFF for r, i in KEPT}
    # the stack from sp up (below it lie memcpy's dead arguments)
    return bytes(uc.mem_read(SCRATCH, 0x20000)) + bytes(uc.mem_read(STACK, 0x100)), regs


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True, help="the build's section_3_MAIN_OS.bin")
    p.add_argument("--stock", required=True, help="stock 1.11's section_3_MAIN_OS.bin")
    p.add_argument("--break", dest="brk", action="store_true")
    p.add_argument("--json", default=None)
    a = p.parse_args()
    stock = pathlib.Path(a.stock).read_bytes()
    build = pathlib.Path(a.build).read_bytes()
    spec = json.loads((ROOT / "src/dnfw/mods/waverider_code.json").read_text())
    chunk_load, chunk = spec["c_chunk"]["load"], bytearray(bytes.fromhex(spec["c_chunk"]["code"]))
    entries = {}
    for which, (start, _end) in LOOPS.items():
        if build[start - BASE:start - BASE + 2] != b"\x4e\xf9":
            print(f"FAIL: the build has no jump at {start:#x} ({which})")
            return 1
        entries[which] = struct.unpack(">I", build[start - BASE + 2:start - BASE + 6])[0]
        edit = next((e for e in spec["edits"] if e["va"] == start), None)
        if edit is None or struct.unpack(">I", bytes.fromhex(edit["new"])[2:6])[0] != entries[which]:
            print(f"FAIL: the build's jump at {start:#x} is not this tree's")
            return 1
    if a.brk:
        o = entries["full"] - chunk_load
        at = chunk.index(bytes.fromhex("28d8"), o)  # the first move.l (%a0)+,(%a4)+
        chunk[at:at + 2] = bytes.fromhex("4e71")
        o = entries["returns"] - chunk_load
        at = chunk.index(bytes.fromhex("22d8"), o)  # the first move.l (%a0)+,(%a1)+
        chunk[at:at + 2] = bytes.fromhex("4e71")
    ref, new = cpu(stock, None), cpu(build, (chunk_load, bytes(chunk)))
    rng = random.Random(0x5B0C)
    facts, n = {}, 0
    for which in LOOPS:
        bad = []
        for frames in (0, 1, 2, 7, 8, 32, -3):
            for align in (0, 2):
                for _ in range(40):
                    s = case(rng, which, frames, align)
                    try:
                        m0, r0 = run(ref, which, s)
                        m1, r1 = run(new, which, s)
                    except (UcError, RuntimeError) as e:
                        bad.append(f"{frames} frames, +{align}: {e}")
                        break
                    n += 1
                    if m0 != m1:
                        k = next(i for i in range(len(m0)) if m0[i] != m1[i])
                        bad.append(f"{frames} frames, +{align}: memory differs at +{k:#x}")
                        break
                    if r0 != r1:
                        diff = [k for k in r0 if r0[k] != r1[k]]
                        bad.append(f"{frames} frames, +{align}: {', '.join(diff)} differ")
                        break
        facts[f"the {which} copy: memory and registers as stock's memcpy loop leaves them"] = (
            not bad, "; ".join(bad[:3]) or "0..32 frames and a negative count, 4- and 2-byte buffers")
    ok = True
    for k, (good, why) in facts.items():
        print(f"{'PASS' if good else 'FAIL'}  {k}: {why}")
        ok &= good
    print(f"{n} runs")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({k: [g, w] for k, (g, w) in facts.items()}, indent=1))
    print("each fact passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
