"""v1.20: SAMP's knob as the Digitakt II's (csrc/sampler/fmt.c samp_knob; docs/sampler.md).

The DT2 (OS 1.17) gives SAMP a value type of its own: runtime entry {1, 4, 0, type}, the type's
28 bytes {0, 0, 0, -, 1, 4, 1, 1, 4, 4}: four counts a sample, and the knob's rest (+48, 3 off a count,
moving again at 24) after each step: about 12 to 20 slow counts a sample.
On the ColdFire emulator, encoder D turned as a hand does it, track 2 a ONESHOT:

  1. WaveTone active: SAMP's record and entry are stock's, every byte.
  2. ONESHOT active: the DT2's words (but the one byte that makes the step whole choices).
  3. One count: SAMP stays. 40 slow counts: 1 to 4 samples, both ways (v1.19: 12 to 28).
  4. From 127: on to the FLEX buffers, after every bank's 127; from B001 left: it stays.
  5. WaveTone active again: every byte of the record and the entry back.

Control: a build before v1.20 fails 2, 3 and 4.
Usage: emu_samp_knob.py --build BUILD.syx [--json OUT]"""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import argparse
import json
import os
import pathlib
import struct
import sys
_OSV = __import__("os").environ.get("DN2_OS", "1.11")   # v0.73: the stock OS this run is for

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

SNAP = str(HERE.parent.parent / f"digikit/out/snapshots/dn2-{_OSV}/ui800M-v014.snap")
KIT, STRIDE = 0x800052A0, 1163
UI_TRACK = A(0x42431A6C)
REC = lambda i: A(0x401F7F94) + 60 * i            # noqa: E731
ENT = lambda i: A(0x4243325C) + 68 * i            # noqa: E731
IDS = (239, 258, 257)                           # STRT, LEN, LOOP
SLOTS = {239: 26, 258: 45, 257: 44}
FREQ = 36
ONESHOT, WERP, STRETCH, REPITCH, GRID, SLICE, BOUNCE = 8, 9, 10, 11, 12, 13, 17
MASK = {ONESHOT: 7, STRETCH: 3, REPITCH: 3, BOUNCE: 3}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--json", default=None)
    p.add_argument("--snapshot", default=SNAP)
    p.add_argument("--layout", default=str(HERE.parent / "src/dnfw/mods/waverider_code.json"),
                   help="the build's layout (its smp_machine_commit)")
    p.add_argument("--break", dest="brk", action="store_true",
                   help="negative control: stock's entry put back on ONESHOT (fails 3)")
    a = p.parse_args()
    from emu_encoder_trace import guest
    from emulib.image import differences
    from emulib.machine import Machine
    from emulib.panel import Panel
    from dnfw.cli.files import read_image
    from dnfw.firmware.load import load
    from dnfw.mods import platform
    from dnfw.sampler import machines as SMx
    from unicorn import UC_PROT_ALL, UcError
    m = Machine(a.snapshot)
    stock = open(pathlib.Path(os.environ.get("DT2_SECTIONS", HERE.parent.parent / "sec111")) / "section_3_MAIN_OS.bin", "rb").read()
    m.apply([(va, stock[va - 0x40000400:va - 0x40000400 + len(b)])
             for va, b in differences(stock, open(a.snapshot + ".section_3_MAIN_OS.bin", "rb").read())
             if va + len(b) <= 0x40000400 + len(stock)])
    sec3 = load(read_image(pathlib.Path(a.build))).container.find(3).unpack()
    m.apply(differences(stock, sec3))
    for va, blob in platform.runtime(sec3):
        m.write(va, blob)
    for pg in [*range(SMx.MIRROR, SMx.MIRROR + 0x500000, 0x100000),   # (v0.65: and the banks' RAM)
            *range(SMx.BANK_RAM, SMx.BANK_RAM + SMx.BANK_RAM_BYTES + 0xFFFFF & ~0xFFFFF, 0x100000)]:
        try:
            m.uc.mem_map(pg, 0x100000, UC_PROT_ALL)
        except UcError:
            pass
    m.flush()
    panel = Panel(m, png_dir=str(pathlib.Path(a.json or "out/samp_knob").with_suffix("")) + "_png")
    names = {}
    for code in range(1, 64):
        n = panel.panelin.control_name(m.m, panel.profile, code)
        if n:
            names[n.upper()] = code
    trk = names.get("TRK") or names.get("TRACK")
    if trk is None:
        print("FAIL: no TRK key in the firmware's button names:", sorted(names))
        return 1
    TRK = divmod(trk - 1, 8)
    TRIG = lambda t: divmod(25 + t - 2, 8)          # noqa: E731  [TRIG t]: codes 25..40 (rec.c K_TRIG1), code = ch*8+bit+1
    results, report = [], {"steps": []}

    def check(name, ok, detail=""):
        results.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail else ""), flush=True)

    def rec_bytes(i):
        return bytes(m.read(REC(i), 60)) + bytes(m.read(ENT(i), 68))

    def words(i):
        r = struct.unpack(">15i", bytes(m.read(REC(i), 60)))
        t = struct.unpack(">4I", bytes(m.read(ENT(i) + 4, 16)))
        return {"range": r[3], "default": r[4], "flag": r[5], "fmt": r[13] & 0xFFFFFFFF, "type": list(t)}

    def snd(t):
        return m.long(KIT) + 52 + STRIDE * t

    def val(t, rid):
        return struct.unpack(">H", bytes(m.read(snd(t) + 0x14 + 2 * SLOTS[rid], 2)))[0]

    def mtype(t):
        return struct.unpack(">b", bytes(m.read(snd(t) + 0xDE, 1)))[0]

    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]

    def commit(t, ty):                               # MACHINE SEL's commit as the UI makes it: through
        owner = guest(m, A(0x4018A97A))                 # its call at 0x4005bba0, which the mod points at
        guest(m, lay["smp_machine_commit"], owner + 0xF4, t, ty, 1, 1)   # smp_machine_commit (rec.c)
        panel.settle(5_000_000)

    def select(t):
        m.pc = panel.panelin.press(m.m, panel.profile, *TRK)
        panel.settle(1_000_000)
        panel.tap(TRIG(t + 1), after=1_000_000)
        m.pc = panel.panelin.release(m.m, panel.profile, *TRK)
        panel.settle(5_000_000)

    def turn(enc, n, gap=1_000_000):
        for _ in range(n):
            m.pc = panel.panelin.encoder(m.m, panel.profile, enc, 1)
            panel.settle(gap)
        panel.settle(5_000_000)

    SAMP = 256

    def samp():
        return struct.unpack(">H", bytes(m.read(snd(1) + 0x14 + 2 * 43, 2)))[0]

    def put(w):
        m.write(snd(1) + 0x14 + 2 * 43, struct.pack(">H", w))

    def counts(n, d=1, gap=200_000):
        seen = []
        for _ in range(n):
            m.pc = panel.panelin.encoder(m.m, panel.profile, 3, d)
            panel.settle(gap)
            seen.append(samp())
        return seen

    def rest():                                         # stock's rest counter runs out
        panel.settle(60_000_000)                        # (and the turns still queued are taken)

    panel.settle(5_000_000)
    base = rec_bytes(SAMP)
    check("1. track 1 is not a sample machine", mtype(0) < 4, f"type {mtype(0)}")
    commit(1, ONESHOT)
    check("1. WaveTone active: SAMP's entry untouched", rec_bytes(SAMP) == base)
    select(1)
    w = words(SAMP)["type"]
    ty = bytes(m.read(w[3], 28))
    report["entry"], report["type"] = [hex(x) for x in w], ty.hex()
    check("2. ONESHOT: the DT2's entry and type", w[:3] == [1, 4, 0] and ty[0] == 0 and ty[1] == 1
          and struct.unpack(">6i", ty[4:]) == (1, 4, 1, 1, 4, 4), f"{report['entry']} {ty.hex()}")
    if a.brk:
        m.write(ENT(SAMP), base[60:])
    panel.tap((0, 1))                                   # SYN: the machine page
    for d, name in ((1, "right"), (-1, "left")):
        rest()
        put(0x1400)
        counts(1, d, 4_000_000)
        one = samp()
        rest()
        counts(40, d)
        panel.settle(20_000_000)
        n = d * ((samp() - 0x1400) >> 8)
        report[f"slow40 {name}"] = n
        check(f"3. {name}: one count stays, 40 slow counts move 1..4 samples", one == 0x1400 and 1 <= n <= 4,
              f"{one:#x}, {n} samples")
    rest()
    put(0x7F00)
    counts(40, 1)
    panel.settle(20_000_000)
    check("4. from 127, 40 slow counts: on to the FLEX buffers", 0x81 <= samp() >> 8 <= 0x88, f"{samp():#x}")
    rest()
    put(0x0140)
    counts(40, -1)
    panel.settle(20_000_000)
    check("4. from B001, left: it stays, the bank's start", samp() == 0x0140, f"{samp():#x}")
    put(0x1400)
    select(0)
    check("5. WaveTone active: every byte back", rec_bytes(SAMP) == base)
    faults = getattr(m.m, "faults", [])
    check("no faults", not faults, str(faults[:3]))
    failed = [n for n, ok in results if not ok]
    report["results"] = results
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(report, indent=1, default=str))
    print(f"{len(results) - len(failed)}/{len(results)} passed", flush=True)
    return len(failed)


if __name__ == "__main__":
    raise SystemExit(main())
