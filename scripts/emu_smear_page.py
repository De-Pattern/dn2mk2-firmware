"""2026-12-26: SMEAR's track (type 32) on the ColdFire emulator (csrc/sampler: fmt.c, smp_page.c, rec.c; pages.py).

  1. Track 2 becomes SMEAR as MACHINE SEL does it: its eleven controls at its own defaults (dnfw.smear.params), not WaveTone's.
  2. Page 1's names and SPD's words; page 2's names; WIN and FRZ in words.
  3. WIN's knob gives its seven windows, one after another, none skipped; FRZ's two; STRT stops at 120.00.
  4. SMEAR to ONESHOT and back: the sample stays; the rest starts at each machine's own.
  5. Another track active: the records' names and formatters are stock's again, every byte.

--break: the machine changed by stock's own commit, so 1 must fail.
Usage: emu_smear_page.py --build BUILD.syx [--json OUT]   (its screens beside OUT)"""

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
                   help="negative control: stock's own commit (fails 1)")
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
    panel = Panel(m, png_dir=str(pathlib.Path(a.json or "out/smear_page").with_suffix("")) + "_png")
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

    from dnfw.smear.params import DEFAULTS, KNOB_RECORDS as K, RECORDS as SR, TOPS
    SMEAR, STOCK_COMMIT = 32, A(0x40031880)
    slot_of = {n: (SR.get(r) or SMx.RECORDS[r]) for n, r in K.items()}

    def word(n, t=1):
        return struct.unpack(">H", bytes(m.read(snd(t) + 0x14 + 2 * slot_of[n][0], 2)))[0]

    def cstr(p):
        return bytes(m.read(p, 24)).split(b"\0")[0].decode("latin-1") if p else ""

    def names_of(rid):
        long_, short = (struct.unpack(">I", bytes(m.read(REC(rid) + o, 4)))[0] for o in (0x28, 0x30))
        return cstr(long_), cstr(short)

    def text(rid, v):                                   # the record's own formatter on value V
        buf = 0x46A28000
        m.write(buf, bytes(32))
        guest(m, struct.unpack(">I", bytes(m.read(REC(rid) + 52, 4)))[0], v, buf)
        return cstr(buf)
    IDS_ = sorted(set(K.values()))
    panel.settle(5_000_000)
    base = {r: rec_bytes(r) for r in IDS_}
    if a.brk:
        owner = guest(m, A(0x4018A97A))
        guest(m, STOCK_COMMIT, owner + 0xF4, 1, SMEAR, 1, 1)
        panel.settle(5_000_000)
    else:
        commit(1, SMEAR)
    want = {n: round(DEFAULTS[n] * TOPS.get(n, slot_of[n][2]) / 127) + slot_of[n][1] for n in K if n not in ("TUNE", "SAMP")}
    want["WIN"] = 9                                     # (the setter puts a window's own value: 9, GAUS, for the default's 3)
    got = {n: word(n) >> 8 for n in want}
    check("1. track 2 is SMEAR, at its own defaults", mtype(1) == SMEAR and got == want, f"type {mtype(1)}, {got}, want {want}")
    put = lambda n, w, t=1: m.write(snd(t) + 0x14 + 2 * slot_of[n][0], struct.pack(">H", w))   # noqa: E731
    put("SAMP", 0x0100)
    select(1)
    panel.settle(10_000_000)
    panel.screen("smear_page1")                         # (the SYN page is up already)
    from dnfw.sampler import machines as SMm
    want = {r: (lo, sh) for r, sh, lo in (*SMm.SMEAR_PAGE, *SMm.SMEAR_PAGE2)}
    got = {r: names_of(r) for r in want}
    check("2. every control carries SMEAR's names", got == want, str({r: (got[r], want[r]) for r in want if got[r] != want[r]}))
    spd = [text(254, v << 8) for v in (0, 32, 64, 80, 96, 127)]
    check("2. SPD in words: -4.00, .., FRZ in the middle, .., +4.00", spd[0] == "-4.00" and spd[2] == "FRZ" and spd[-1] == "+4.00"
          and len(set(spd)) == 6, str(spd))
    win = [text(262, (-(-128 * k // 7) + 9) << 8) for k in range(7)]
    check("2. WIN and FRZ in words", win == ["GAUS", "BHAR", "EXPO", "TRI", "RAMP", "SINC", "RECT"]
          and (text(246, 0), text(246, 100 << 8)) == ("OFF", "ON"), str(win))
    panel.tap((0, 1))                                   # SYN: page 2
    panel.settle(10_000_000)
    panel.screen("smear_page2")

    def steps(enc, n, choice, top, most=400):           # turned up count by count: the choices seen, and the counts they took
        seen, at = [choice()], [0]
        for k in range(1, most + 1):
            m.pc = panel.panelin.encoder(m.m, panel.profile, enc, 1)
            panel.settle(1_000_000)
            c = choice()
            if c != seen[-1]:
                seen.append(c)
                at.append(k)
            if c == top:
                break
        return seen, at
    win, wat = steps(3, 7, lambda: min(6, word("WIN") * 7 >> 15), 6)              # D
    check("3. WIN's knob: its seven windows in turn", win == list(range(7)), f"{win} after {wat} counts")
    frz, fat = steps(7, 2, lambda: int(word("FRZ") >> 8 >= 51), 1)                # H
    panel.screen("smear_page2_frz")
    check("3. FRZ's knob turned up: on", frz == [0, 1], f"after {fat[1:]} counts")
    put("STRT", 0x7700)
    turn(4, 40)                                         # E: STRT
    check("3. STRT stops at 120.00", word("STRT") <= 0x7800, f"{word('STRT'):#x}")
    commit(1, ONESHOT)
    keep = word("SAMP")
    panel.settle(5_000_000)
    slot_of["PLAY"] = SMx.RECORDS[SMx.PLAY_REC]
    put("PLAY", 0)
    play, pat = steps(1, 4, lambda: word("PLAY") >> 13, 3)                        # B on ONESHOT, the reference
    good = play == [0, 1, 2, 3] and win[-1] == 6 and len(fat) == 2
    check("3. WIN and FRZ turn as ONESHOT's PLAY does: no more than half as many counts again, for the first choice and for all",
          good and wat[-1] / 6 <= 1.5 * pat[-1] / 3 and max(wat[1], fat[1]) <= 1.5 * pat[1], f"WIN {wat}, FRZ {fat}, PLAY {pat}")
    commit(1, SMEAR)
    check("4. SMEAR to ONESHOT and back: SAMP stays, FRZ off again", keep == 0x0100 and word("SAMP") == 0x0100 and word("FRZ") >> 8 == 0 and mtype(1) == SMEAR,
          f"SAMP {keep:#x} then {word('SAMP'):#x}, FRZ {word('FRZ'):#x}")
    # 6. 2026-12-27: SMEAR plays a sample by SAMP, so every list of the machines that do holds it (banks.h smp_type_samples;
    # the slots in use: the gate's `unused` step; the loading order: `pools`). A slot never glides; a FLEX buffer's code
    # becomes what the buffer plays (OFF while it is empty); an LFO keeps the bank
    G = lambda n, *x: guest(m, lay[n], *x)          # noqa: E731
    VS, CELL, TGT = 0x800052A8, 0x800068E4 + 34 + 2 * 43, 0x80003AF0 + 34 + 2 * 43
    kept = [(p_, bytes(m.read(p_, n_))) for p_, n_ in ((VS, 64), (0x800068E4, 202 * 16 + 34), (0x80003AF0, 202 * 16 + 34))]
    m.write(VS, struct.pack(">16I", snd(1), *[0] * 15))

    def heard(target, mirror, fn="smp_mod_apply", *x):
        m.write(TGT, struct.pack(">H", target))
        m.write(CELL, struct.pack(">H", mirror))
        G(fn, *x)
        return struct.unpack(">H", bytes(m.read(CELL, 2)))[0]
    glide, flex, bank = heard(0x0700, 0x0300, "smp_mod_apply", 0x800068E4), heard(0x8100, 0x8100, "smp_mod_apply", 0x800068E4), heard(0x0740, 0x0812, "smp_lfo_fix")
    for p_, b_ in kept:
        m.write(p_, b_)
    check("6. SMEAR's SAMP: no glide between slots, an empty FLEX buffer is OFF, an LFO keeps the bank",
          (glide, flex >> 8, bank) == (0x0700, 0, 0x0840), f"{glide:#x} {flex:#x} {bank:#x}")
    select(0)
    panel.settle(10_000_000)
    bad = [r for r in IDS_ if rec_bytes(r) != base[r]]
    check("5. a WaveTone track active: every record back, every byte", not bad, str(bad))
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
