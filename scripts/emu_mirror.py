"""The working project's mirror: every machine type survives SAVE then LOAD (v0.81).

    DT2_SECTIONS=../sec111 ../digikit/.venv/bin/python -u scripts/emu_mirror.py \\
        --build out/mirror-build --snapshot ../digikit/out/snapshots/dn2-1.11/ui800M-v014.snap \\
        --scenario roundtrip [--stock] [--json out.json]

**Why** (QA, 2026-12-02, docs/poweron-restore.md): a tester's active project came back from
power-on with its machines reset to FM TONE and its patterns intact. Power-on never reads the
+Drive: it restores the working project from the MIRROR, a RAM image (`0x405cd96c`, 0xc4b114
bytes with its header) that the power-fail routine dumps to one of two eMMC banks. The image is
written by the serialiser `0x400e1494(image, project, 0, -1, progress)` and read back by
`0x400e2a82(project, image, &converted)` (checks, then the deserialiser `0x400e1782`). A sound
whose stored version is not 3, a kit whose version is not 4 or whose tail magic is missing, or a
type outside the LOAD bound comes back as a default FM TONE sound. The emulator has no eMMC, so
the dump and the bank read are out of reach; what the mod could break -- SAVE and LOAD
disagreeing about a sound -- is here.

**roundtrip.** On the booted snapshot with the build installed:

1. serialise the live project into the mirror (a valid image to start from);
2. in the image, give the 32 track sounds of kits 0 and 1 the types -1, 0..TYPES_LAST (stock: -1,
   0..4), cycling;
3. restore it into the live project with `0x400e2a82`, counting the default constructors
   (`0x400e7e66` kit sound, `0x400e7044` kit, `0x400e7d4c` sound): there must be none;
4. clear those 32 type bytes in the image and serialise again: each must hold its type once more,
   with its version long 3, and the kits' version 4 and tail magic `bacef00c`.

The stock image is the control: the same steps with types -1..4.

**type.** A machine change reaches the mirror only through a queued job (`Sound::updateMirror`
with no info: the setter `0x4004cc08` writes the live type, then queues `SAVE(mirror, sound)`,
body `0x4004af2c`); a parameter edit is written at once. Here: MACHINE SEL's own commit
`0x40031880(app + 0xF4, track, type, 1, 1)` on track 0 (a stock type) and track 1 (one of ours),
then the UI run on: the active kit's record in the mirror must hold each type, version 3, and no
other kit record may change. `--block-save` makes the job's body return at once: the negative
control, which must fail.
"""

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

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from emulib.image import differences                    # noqa: E402
from emulib.machine import Machine                      # noqa: E402
from emu_project_load import call                       # noqa: E402
from emulib import bounded                              # noqa: E402

PROJECT = A(0x41218970)              # the live project (the boot's, 0x400bb2c4)
IMAGE = A(0x405CD96C)                # the mirror
SERIALISE = A(0x400E1494)            # (image, project, 0, -1, progress)
RESTORE = A(0x400E2A82)              # (project, image, &converted) -> ok
FAULT_REPORTER = A(0x4011EA6A)
APP = A(0x4018A97A)                  # the app singleton (built on first use)
COMMIT = A(0x40031880)               # MACHINE SEL's commit (model, track, type, 1, 1)
MIRROR_SAVE_JOB = A(0x4004AF2C)      # the queued job's body: SAVE(mirror record, sound)
STACK_TOP, SENTINEL = 0x46A20000, 0x46A20400
DEFAULTS = {A(0x400E7E66): "kit sound default", A(0x400E7044): "kit default",
            A(0x400E7D4C): "sound default", A(0x400E7740): "pattern default"}

KITS_AT, KIT_BYTES = 0xAE0200, 0x2A00
SOUND_AT, SOUND_BYTES = 0x3C, 0x167
TYPE_AT, SVER_AT = 244, 4
KIT_MAGIC_AT = 0x28AB
TRAILER_AT = 0xC4B000


def sound_off(kit, track):
    return KITS_AT + KIT_BYTES * kit + SOUND_AT + SOUND_BYTES * track


def guest(m, fn, *args, limit=60_000_000):
    """FN(ARGS) from the harness, the interrupted context's registers kept -> d0"""
    from unicorn import m68k_const as K
    uc = m.uc
    regs = [getattr(K, f"UC_M68K_REG_{r}{i}") for r in "DA" for i in range(8)]
    saved = [uc.reg_read(r) for r in regs]
    pc0, sr0 = uc.reg_read(K.UC_M68K_REG_PC), uc.reg_read(K.UC_M68K_REG_SR)
    sp = STACK_TOP - 0x200
    m.write(sp, struct.pack(">I", SENTINEL) + b"".join(struct.pack(">I", x & 0xFFFFFFFF) for x in args))
    m.write(SENTINEL, bytes.fromhex("4e714e71"))
    uc.reg_write(K.UC_M68K_REG_A7, sp)
    bounded.run(uc, m.m, fn, SENTINEL, limit)
    d0 = uc.reg_read(K.UC_M68K_REG_D0)
    for r, v in zip(regs, saved):
        uc.reg_write(r, v)
    uc.reg_write(K.UC_M68K_REG_PC, pc0)
    uc.reg_write(K.UC_M68K_REG_SR, sr0)
    m.pc = pc0
    return d0


def kit_types(m):
    """{(kit, track): (type byte, version)} for all 129 kit records of the mirror"""
    blob = m.read(IMAGE + KITS_AT, KIT_BYTES * 129)
    out = {}
    for k in range(129):
        for t in range(16):
            o = KIT_BYTES * k + SOUND_AT + SOUND_BYTES * t
            out[(k, t)] = (blob[o + TYPE_AT], struct.unpack(">I", blob[o + SVER_AT:o + SVER_AT + 4])[0])
    return out


def scenario_type(m, a, last):
    from emulib.panel import Panel          # noqa: PLC0415
    if a.block_save:
        m.write(MIRROR_SAVE_JOB, bytes.fromhex("4e75"))     # rts: the job does nothing
        m.flush()
    panel = Panel(m, png_dir=a.png_dir or "out/mirror-screens")
    panel.settle(20_000_000)
    before = kit_types(m)
    app = guest(m, APP)
    panel.settle(5_000_000)
    plan = [(0, 3), (1, 2 if a.stock else last)]
    res = {"plan": plan, "app": app}
    for tr, ty in plan:
        guest(m, COMMIT, app + 0xF4, tr, ty, 1, 1)
        panel.settle(20_000_000)
    after = kit_types(m)
    changed = {k: (before[k], after[k]) for k in after if after[k] != before[k]}
    res["changed"] = [[k[0], k[1], list(v[0]), list(v[1])] for k, v in sorted(changed.items())]
    kits = sorted({k for k, _ in changed})
    held = {}
    for tr, ty in plan:
        hits = [k for k in range(129) if after[(k, tr)] == (ty & 0xFF, 3) and before[(k, tr)][0] != ty & 0xFF]
        held[tr] = hits
    res["held"] = {str(t): h for t, h in held.items()}
    res["kits_changed"] = kits
    res["ok"] = (len(kits) == 1 and all(held[tr] == kits for tr, _ in plan)
                 and len(changed) == len(plan))
    return res


def scenario_values(m, a, last):
    """2026-12-23 (the sibling firmware's finding: stock tracks nobody touched came back from a power-on load with three
    values moved). Every kit k < KITS holds one of the mod's machines on track k % 16 and stock machines on the rest;
    every byte of every sound's settings gets a pattern of its own. Restored as at power-on, the UI run on, saved again.
    The image is written out: the caller compares the build's with stock's, byte for byte, on the stock tracks."""
    from emulib.panel import Panel          # noqa: PLC0415
    progress, convp = m.alloc(64), m.alloc(16)
    call(m, SERIALISE, IMAGE, PROJECT, 0, 0xFFFFFFFF, progress)
    kits, ours = 20, list(range(5, 21))
    for k in range(kits):
        for t in range(16):
            o = IMAGE + sound_off(k, t)
            rec = bytearray(m.read(o, SOUND_BYTES))
            for j in range(0x18, TYPE_AT, 2):             # the settings' low bytes: the fraction, in range for any value
                rec[j + 1] = (j * 5 + t * 29 + k * 53) & 0x7F
            rec[TYPE_AT] = ours[k % len(ours)] if t == k % 16 and not a.all_stock else (t + k) % 4
            m.write(o, bytes(rec))
    m.flush()
    asked = bytes(m.read(IMAGE + KITS_AT, KIT_BYTES * kits))
    ok = call(m, RESTORE, PROJECT, IMAGE, convp)
    m.write(IMAGE + KITS_AT, bytes(KIT_BYTES * kits))     # so that only the save below can fill it
    m.flush()
    call(m, SERIALISE, IMAGE, PROJECT, 0, 0xFFFFFFFF, progress)
    loaded = bytes(m.read(IMAGE + KITS_AT, KIT_BYTES * kits))
    panel = Panel(m, png_dir=a.png_dir or "out/mirror-screens")
    panel.settle(10_000_000)
    if not a.all_stock:                                   # MACHINE SEL on track 1: each family of ours in turn, then FM TONE
        app = guest(m, APP)
        for ty in (5, 8, 12, 14, 20, 0):
            guest(m, COMMIT, app + 0xF4, 0, ty, 1, 1)
            panel.settle(6_000_000)
    if a.move:                                            # the control: one stock value of kit 0 moved by the mod
        kit = struct.unpack(">I", m.read(0x800052A0, 4))[0]
        at = kit + 52 + 1163 * 5 + 72                     # stored +94 (a sound's fields sit 22 bytes on in the image):
        m.write(at, bytes([m.read(at, 1)[0] ^ 1]))        # its high byte, which every save keeps
    # through guest(): after the panel has run, a plain call returned at once and saved nothing (found by the control,
    # 2026-12-23). The kits are blanked first, so a save that does not run cannot pass
    m.write(IMAGE + KITS_AT, bytes(KIT_BYTES * kits))
    m.flush()
    guest(m, SERIALISE, IMAGE, PROJECT, 0, 0xFFFFFFFF, progress, limit=3_000_000_000)
    after = bytes(m.read(IMAGE + KITS_AT, KIT_BYTES * kits))
    if a.dump:
        pathlib.Path(a.dump).write_bytes(asked + loaded + after)

    def where(x, y):
        out = {}
        for i in (i for i in range(len(x)) if x[i] != y[i]):
            k, r = divmod(i, KIT_BYTES)
            t, b = divmod(r - SOUND_AT, SOUND_BYTES)
            key = f"kit{k}/t{t + 1}" if r >= SOUND_AT and t < 16 else f"kit{k}/+{r:#x}"
            out.setdefault(key, []).append([b if r >= SOUND_AT and t < 16 else 0, x[i], y[i]])
        return {k: v[:6] for k, v in list(out.items())[:12]}, len(out)
    return {"restore_ok": ok & 0xFF, "converted": m.read(convp, 1)[0], "asked_vs_loaded": where(asked, loaded),
            "loaded_vs_after_ui": where(loaded, after), "saved_again": any(after), "ok": (ok & 0xFF) == 1 and any(after) and not [i for i in range(len(loaded)) if loaded[i] != after[i]
                                            and not SOUND_AT <= i < SOUND_AT + SOUND_BYTES]}   # kit 0's track 1: MACHINE SEL's


def scenario_ctrlall(m, a, last):
    """2026-12-24 (RIFT's find: FM TONE's ERR on tracks nobody had touched): CONTROL ALL from a page of ours. Tracks 1 and 2 hold
    a machine of ours (--machine; --stock: WAVETONE), the others FM TONE; [TRK] held, each knob of the page up turned; then every
    track's settings read in the live kit. Track 2 follows track 1 on every knob; a track whose machine is not the active one's keeps
    its machine's own settings (slots 25..65). Then the same from an FM TONE track, ours behind it; then the control: the guard off
    (ca_on 0), and the same turn reaches ours."""
    from emulib.panel import Panel          # noqa: PLC0415
    panel = Panel(m, png_dir=a.png_dir or "out/ctrlall-screens")
    panel.settle(20_000_000)
    app = guest(m, APP)
    for t in range(16):
        guest(m, COMMIT, app + 0xF4, t, (1 if a.stock else a.machine) if t < 2 else 0, 1, 1)
        panel.settle(3_000_000)
    panel.settle(20_000_000)
    try:
        panel.screen("page")
    except Exception:                                     # noqa: BLE001
        pass
    kit = struct.unpack(">I", m.read(0x800052A0, 4))[0]
    sound = lambda t: m.read(kit + 52 + 1163 * t, 0xE0)                                  # noqa: E731
    words = lambda b: [struct.unpack_from(">H", b, 20 + 2 * k)[0] for k in range(101)]   # noqa: E731
    types = [sound(t)[0xDE] for t in range(16)]
    TRK, TRIG = divmod(16 - 1, 8), lambda t: divmod(25 + t - 2, 8)                       # noqa: E731
    sym = json.loads((HERE.parent / "src/dnfw/mods/waverider_code.json").read_text())["layout"]
    rows, floor, was = {}, {}, [words(sound(t)) for t in range(16)]

    def turn(tag, enc, held, d, act):
        """knob ENC turned 40 detents D's way, with [TRK] held or not; ACT the active track's index -> what moved, by track"""
        nonlocal was
        if held:
            m.pc = panel.panelin.press(m.m, panel.profile, *TRK)
            panel.settle(2_000_000)
        for _ in range(40):                               # past the knob's rest guard (emu_fine_swap)
            m.pc = panel.panelin.encoder(m.m, panel.profile, enc, d)
            panel.settle(200_000)
        if held:
            m.pc = panel.panelin.release(m.m, panel.profile, *TRK)
        panel.settle(5_000_000)
        now = [words(sound(t)) for t in range(16)]
        rows[tag] = {t + 1: [(k, x, y) for k, (x, y) in enumerate(zip(was[t], now[t])) if x != y] for t in range(16) if now[t] != was[t]}
        floor[tag] = all(was[1][k] == 0 for k, x, y in rows[tag].get(act + 1, []))       # a value at 0 has nowhere to go down to
        was = now
    for held in (False, True):
        for enc in range(8):
            turn(f"{'TRK + ' if held else ''}{'ABCDEFGH'[enc]}", enc, held, -1 if held else 1, 0)
    try:
        panel.screen("ctrlall")
    except Exception as e:                                # noqa: BLE001 (the picture is only for reading)
        rows["screen"] = str(e)
    page = {k: v for k, v in rows.items() if k.startswith("TRK")}
    other = lambda v, act: [t for t in v if types[t - 1] != types[act] and any(25 <= c[0] <= 65 for c in v[t])]     # noqa: E731
    reached = sorted({t for v in page.values() for t in other(v, 0)})
    follows = [k for k, v in page.items() if 1 in v and 2 in v]
    # (a page of ours has knobs that do nothing, or sit at their end already: at least five must move track 1, and track 2 must then
    # follow, or stand at 0)
    ours = [k for k, v in page.items() if 1 in v]
    ok = (types == [types[0]] * 2 + [0] * 14 and len(ours) >= 5 and len(follows) >= 3
          and all(k in follows or floor[k] for k in ours) and not reached)
    back, ctl = [], []
    if not a.stock:                                       # FM TONE's track 3 active, ours behind it: ours keep theirs, FM TONE's follow
        m.pc = panel.panelin.press(m.m, panel.profile, *TRK)
        panel.settle(1_000_000)
        panel.tap(TRIG(3), after=1_000_000)
        m.pc = panel.panelin.release(m.m, panel.profile, *TRK)
        panel.settle(5_000_000)
        ok = ok and m.read(0x42431A6C, 1)[0] == 2
        for enc in (4, 5):
            turn(f"track 3, TRK + {'ABCDEFGH'[enc]}", enc, True, 1, 2)
        fm = [v for k, v in rows.items() if k.startswith("track 3")]
        back = sorted({t for v in fm for t in other(v, 2)})
        ok = ok and not back and all(3 in v and 4 in v for v in fm)
        if "ca_on" in sym:                                # (a build without the guard: no control, and the step fails)
            m.write(sym["ca_on"], struct.pack(">I", 0))   # the control: the guard off, the same turn reaches ours
            turn("control, TRK + E", 4, True, 1, 2)
            ctl = other(rows["control, TRK + E"], 2)
        ok = ok and bool(ctl)
    for k, v in rows.items():
        print("  ", k, v)
    return {"types": types, "rows": rows, "reached": reached, "follows": follows, "reached from FM TONE": back, "control reaches": ctl, "ok": ok}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--build", required=True, help="a directory with the build's section_3_MAIN_OS.bin")
    p.add_argument("--snapshot", required=True)
    p.add_argument("--scenario", default="roundtrip", choices=("roundtrip", "type", "values", "ctrlall"))
    p.add_argument("--machine", type=int, default=5, help="ctrlall: tracks 1 and 2's machine (5 PERC)")
    p.add_argument("--stock", action="store_true", help="install nothing: the control")
    p.add_argument("--types-last", type=int, default=None, help="the build's last type (default: dnfw's)")
    p.add_argument("--json", default=None)
    p.add_argument("--block-save", action="store_true", help="type: the mirror's SAVE job does nothing (negative)")
    p.add_argument("--png-dir", default=None)
    p.add_argument("--dump", default=None, help="values: write the three images of the kits here")
    p.add_argument("--all-stock", action="store_true", help="values: no machine of ours")
    p.add_argument("--move", action="store_true", help="values: one stock value moved after the load (negative)")
    a = p.parse_args()

    m = Machine(a.snapshot)
    uc = m.uc
    from unicorn import UC_HOOK_CODE, UcError
    stock = open(os.path.join(os.environ["DT2_SECTIONS"], "section_3_MAIN_OS.bin"), "rb").read()
    snap_img = pathlib.Path(a.snapshot + ".section_3_MAIN_OS.bin")
    if snap_img.exists():                  # the snapshot was booted on a build of its own: back to stock
        m.apply([(va, stock[va - 0x40000400:va - 0x40000400 + len(b)])
                 for va, b in differences(stock, snap_img.read_bytes()) if va + len(b) <= 0x40000400 + len(stock)])
    if a.stock:
        last = 4 if a.types_last is None else a.types_last   # a larger one: the negative control
    else:
        image = (pathlib.Path(a.build) / "section_3_MAIN_OS.bin").read_bytes()
        m.apply(differences(stock, image))
        if len(image) > len(stock):
            from dnfw.mods import platform      # noqa: PLC0415
            for va, blob in platform.runtime(image):
                m.write(va, blob)
        if a.types_last is not None:
            last = a.types_last
        else:
            from dnfw.waverider import coldfire  # noqa: PLC0415
            last = coldfire.TYPES_LAST
    m.flush()

    counts: dict[str, int] = {}
    faults: list[str] = []

    def dflt(addr, name):
        def hit(u, address, size, user):
            counts[name] = counts.get(name, 0) + 1
        uc.hook_add(UC_HOOK_CODE, hit, begin=addr, end=addr)
    for addr, name in DEFAULTS.items():
        dflt(addr, name)

    def fault(u, address, size, user):
        faults.append("EXCEPTION")
        u.emu_stop()
    uc.hook_add(UC_HOOK_CODE, fault, begin=FAULT_REPORTER, end=FAULT_REPORTER)

    def rd(off, n):
        return m.read(IMAGE + off, n)

    res: dict = {"scenario": a.scenario, "stock": a.stock, "types_last": last}
    if a.scenario in ("type", "values", "ctrlall"):
        try:
            res.update({"type": scenario_type, "values": scenario_values, "ctrlall": scenario_ctrlall}[a.scenario](m, a, last))
        except UcError as exc:
            faults.append(f"UcError {exc}")
            res["ok"] = False
        res["ok"] = res.get("ok", False) and not faults
        res["faults"] = faults
        line = json.dumps(res)
        print(f"emu_mirror {a.scenario}: {line}")
        if a.json:
            pathlib.Path(a.json).write_text(line)
        return 0 if res["ok"] else 1
    progress = m.alloc(64)
    convp = m.alloc(16)
    try:
        call(m, SERIALISE, IMAGE, PROJECT, 0, 0xFFFFFFFF, progress)
        res["image_ok"] = (rd(0, 4).hex() == "beefbace" and rd(TRAILER_AT, 4).hex() == "bacef00c")
        types = [-1] + list(range(0, last + 1))
        want = {}
        for i in range(32):
            kit, tr = divmod(i, 16)
            t = types[i % len(types)]
            want[(kit, tr)] = t
            m.write(IMAGE + sound_off(kit, tr) + TYPE_AT, bytes([t & 0xFF]))
        res["types"] = sorted(set(want.values()))
        m.write(convp, bytes(16))
        m.flush()
        ok = call(m, RESTORE, PROJECT, IMAGE, convp)
        res["restore_ok"] = ok & 0xFF
        res["converted"] = m.read(convp, 1)[0]
        res["defaults_after_restore"] = dict(counts)
        for (kit, tr) in want:
            m.write(IMAGE + sound_off(kit, tr) + TYPE_AT, b"\x55")
        m.flush()
        call(m, SERIALISE, IMAGE, PROJECT, 0, 0xFFFFFFFF, progress)
        bad = []
        for (kit, tr), t in want.items():
            got = rd(sound_off(kit, tr) + TYPE_AT, 1)[0]
            ver = struct.unpack(">I", rd(sound_off(kit, tr) + SVER_AT, 4))[0]
            if got != (t & 0xFF) or ver != 3:
                bad.append({"kit": kit, "track": tr, "want": t, "got": got - 256 if got > 127 else got, "ver": ver})
        kits = []
        for kit in (0, 1):
            kv = struct.unpack(">I", rd(KITS_AT + KIT_BYTES * kit + 4, 4))[0]
            mg = rd(KITS_AT + KIT_BYTES * kit + KIT_MAGIC_AT, 4).hex()
            kits.append({"version": kv, "magic": mg})
        res.update(bad=bad, kits=kits, defaults=dict(counts))
        res["ok"] = (res["image_ok"] and res["restore_ok"] == 1 and res["converted"] == 0
                     and not counts and not bad and not faults
                     and all(k["version"] == 4 and k["magic"] == "bacef00c" for k in kits))
    except UcError as exc:
        faults.append(f"UcError {exc}")
        res["ok"] = False
    res["faults"] = faults
    line = json.dumps(res)
    print(f"emu_mirror {a.scenario}: {line}")
    if a.json:
        pathlib.Path(a.json).write_text(line)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
