"""v0.90 gate step `slices-fold`: the owner's rule for the slice keys (2026-12-06).

On a SLICE track with slices, or a GRID track, its SLCE at NOTE, with KEYBOARD's setup at MODE
FOLDED, SCALE CHROMATIC and ROOT C, [TRIG] k plays slice k in order, each KEYBOARD octave above
the middle one the next 16 slices, and keys past the last slice are silent. In every other state
the keys get stock's own notes. `slc_keynotes` (csrc/sampler/slice.c) is what the KeyboardView
calls for a key's notes (coldfire.py KEYNOTES_SITE); this step calls it directly in the
emulator, on the snapshot's project with the settings poked, against a vector of its own:

1. GRID with 4, 8, 16, 32 and 64 slices, the middle octave: key k gives the one note 24 + k
   (the engine's slice k: (note - 24) mod n, program.slice_bounds) for k < n, and no note past
   the last slice.
2. SLICE with 5, 7 and 40 slices (the slot's directory entry poked), the same; with 40, the
   octave above (page 2) key 1 is slice 17 and two above (page 3) key 8 is slice 40, key 9 none.
3. GRID 64 across octaves: each octave above the middle is 16 slices on; below it, the first 16.
4. The controls, each against stock's own KEYNOTES (0x40034460) called with the same arguments,
   all 16 keys, return value and notes byte for byte, and the rule's counter unmoved: MODE
   NORMAL; FOLDED with another scale; FOLDED CHROMATIC with ROOT D; GRID with SLCE at a slice;
   SLICE with no slices; an FM track (type 0) and a ONESHOT track in the rule's state.

The octave byte is the track's part of the pattern (+1169), found in a first run as stock's own
getter (0x40050564) reads it. Prints `slices-fold: {...}` and exits 0 only when every fact holds.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

KIT = 0x4210C08C            # 1.11, as emu_fuzz_ui.py
PROJ = 0x412366CC           # the snapshot's pattern settings: +29 SCALE, +30 MODE, +31 ROOT, +33 per track
SOUND = 1163
TYPE, SLCE, GRIDV, SAMP = 0xDE, 108, 72, 106
KEYNOTES = 0x40034460
OCT_READ = 0x40050588       # stock's octave getter at its byte read (a0 the track's part)
GRIDS = {4: 0x00, 8: 0x18, 16: 0x30, 32: 0x48, 64: 0x60}
SLOT = 5                    # the SLICE case's slot (bank 0)


def run(a, steps, tag, extra=()):
    js = a.work / f"{tag}.json"
    sf = a.work / f"{tag}.steps"
    sf.write_text(",".join(steps))
    cmd = [a.python, "-u", str(HERE / "emu_waverider_menu.py"), "--root", a.root, "--build", a.build,
           "--snapshot", a.snapshot, "--steps", f"@{sf}", "--json", str(js), *extra]
    r = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
    if r.returncode or not js.exists():
        raise SystemExit(f"slices-fold: the emulator failed ({tag}): {(r.stdout + r.stderr)[-1500:]}")
    return json.loads(js.read_text()), r.stdout


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--build", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--syms", required=True, help="json: slc_keynotes, slc_fold_n, slc_sl, smp_dir_ok")
    p.add_argument("--work", required=True)
    p.add_argument("--python", default=sys.executable)
    a = p.parse_args()
    a.work = pathlib.Path(a.work)
    a.work.mkdir(parents=True, exist_ok=True)
    from dnfw.sampler import machines as SM    # noqa: PLC0415
    s = json.loads(pathlib.Path(a.syms).read_text())
    fn, cnt, scratch, dirok = s["slc_keynotes"], s["slc_fold_n"], s["slc_sl"], s["smp_dir_ok"]
    vec, buf, kbd = scratch, scratch + 16, scratch + 0x100
    entry = SM.MIRROR + 8 + 16 * SLOT

    def snd(t, off, data):
        return f"poke:{KIT + 52 + SOUND * t + off:#x}:{data}"

    def track(ty, slce=0, grid=0x60, slot=SLOT):
        return [x for t in range(16) for x in (snd(t, TYPE, f"{ty:02x}"), snd(t, SLCE, f"{slce:02x}00"),
                                                snd(t, GRIDV, f"{grid:02x}00"), snd(t, SAMP, f"{slot + 1:02x}00"))]

    def kb(mode=1, scale=0xFF, root=0):
        return [f"poke:{PROJ + 33:#x}:00", f"poke:{PROJ + 29:#x}:{scale:02x}",
                f"poke:{PROJ + 30:#x}:{mode:02x}", f"poke:{PROJ + 31:#x}:{root:02x}"]

    base = ["wait:2", f"poke:{dirok:#x}:00000001"] + track(SM.TYPE_OF["GRID"]) + kb()
    # run 1: where stock keeps the active track's octave
    r1, _ = run(a, base + [f"poke:{vec:#x}:{buf:08x}{buf:08x}{buf + 64:08x}", f"call:{fn:#x}:0:{vec:#x}:0"],
                "find", ["--regs-at", f"{OCT_READ:#x}"])
    seen = r1["regs_at"].get(f"{OCT_READ:#x}", [])
    if not seen:
        raise SystemExit("slices-fold: stock's octave getter was never reached")
    octb = int(seen[-1]["A0"], 16) + 1169

    steps, plan = list(base), []

    def key(k, how, label):
        nonlocal steps
        f = fn if how == "mod" else KEYNOTES
        steps += [f"poke:{kbd:#x}:{'00' * 64}", f"poke:{vec:#x}:{buf:08x}{buf:08x}{buf + 64:08x}",
                  f"poke:{buf:#x}:{'00' * 64}", f"call:{f:#x}:{kbd if how == 'stock' else 0:#x}:{vec:#x}:{k}",
                  f"mem:{vec:#x}:80", f"mem:{cnt:#x}:4"]
        plan.append((label, how, k))

    def octave(o):
        steps.append(f"poke:{octb:#x}:{o:02x}")

    # 1. GRID n, middle octave
    for n, g in GRIDS.items():
        steps.extend(track(SM.TYPE_OF["GRID"], grid=g))
        octave(5)
        for k in range(16):
            key(k, "mod", ("grid", n, 5))
    # 2. SLICE n (the slot's entry: its slice count at +13, made on the instrument at +14 bit 0)
    for n in (5, 7, 40):
        steps.extend(track(SM.TYPE_OF["SLICE"]) + [f"poke:{entry + 13:#x}:{n:02x}"])
        for o in ((5, 6, 7) if n == 40 else (5,)):
            octave(o)
            for k in range(16):
                key(k, "mod", ("slice", n, o))
    # 3. GRID 64 across octaves
    steps.extend(track(SM.TYPE_OF["GRID"], grid=0x60))
    for o in (6, 7, 8, 9, 4, 0):
        octave(o)
        for k in (0, 7, 15):
            key(k, "mod", ("grid", 64, o))
    octave(5)
    # 4. controls: ours against stock's, the same arguments
    controls = [("NORMAL", track(SM.TYPE_OF["GRID"]) + kb(mode=0)),
                ("FOLDED, scale 1", kb(mode=1, scale=1)),
                ("FOLDED CHROMATIC, root D", kb(mode=1, scale=0xFF, root=2)),
                ("GRID, SLCE at a slice", kb() + track(SM.TYPE_OF["GRID"], slce=6)),
                ("SLICE, no slices", track(SM.TYPE_OF["SLICE"]) + [f"poke:{entry + 13:#x}:00"]),
                ("FM track", track(0)),
                ("ONESHOT track", track(SM.TYPE_OF["ONESHOT"]))]
    for name, setup in controls:
        steps.extend(setup)
        for k in range(16):
            key(k, "mod", ("control", name))
            key(k, "stock", ("control", name))

    r2, out = run(a, steps, "keys")
    mem = r2["memory"]
    keys_ = [k for k in mem if k.startswith(f"{vec:#x}")]
    cnts = [k for k in mem if k.startswith(f"{cnt:#x}")]
    if len(keys_) != len(plan) or len(cnts) != len(plan):
        raise SystemExit(f"slices-fold: {len(keys_)} reads for {len(plan)} keys")
    import struct    # noqa: PLC0415
    got = []
    for i, (label, how, k) in enumerate(plan):
        raw = bytes.fromhex(mem[keys_[i]])
        b0, e0, _c = struct.unpack_from(">3I", raw, 0)
        notes = list(struct.unpack_from(f">{(e0 - b0) // 4}I", raw, 16)) if b0 == buf and e0 >= b0 and e0 - b0 <= 64 else ["moved"]
        got.append({"label": label, "how": how, "k": k, "notes": notes, "raw": raw.hex(),
                    "count": int(mem[cnts[i]], 16)})

    facts, bad = {}, []
    # the rule's cases
    for g in got:
        lab = g["label"]
        if lab[0] in ("grid", "slice"):
            n, o = lab[1], lab[2]
            idx = g["k"] + 16 * max(0, o - 5)
            want = [24 + idx] if idx < n else []
            if g["notes"] != want:
                bad.append(f"{lab} key {g['k'] + 1}: {g['notes']} (want {want})")
    facts["the rule: key k is slice k + 16 an octave, none past the last"] = not bad
    s40 = {(g["label"][2], g["k"]): g["notes"] for g in got if g["label"][:2] == ("slice", 40)}
    facts["40 slices: page 2 key 1 slice 17, page 3 key 8 slice 40, key 9 none"] = (
        s40.get((6, 0)) == [24 + 16] and s40.get((7, 7)) == [24 + 39] and s40.get((7, 8)) == [])
    # the controls: identical to stock's, the counter unmoved
    ctl_bad = []
    ctl = [g for g in got if g["label"][0] == "control"]
    for i in range(0, len(ctl), 2):
        m, st = ctl[i], ctl[i + 1]
        if m["raw"] != st["raw"]:
            ctl_bad.append(f"{m['label'][1]} key {m['k'] + 1}: ours {m['notes']} stock {st['notes']}")
    facts["every control: the keys' notes byte for byte stock's"] = not ctl_bad
    first_ctl = next(i for i, g in enumerate(got) if g["label"][0] == "control")
    facts["every control: the rule never answered"] = len({g["count"] for g in got[first_ctl - 1:]}) == 1
    facts["the controls gave notes at all (stock ran)"] = any(g["notes"] for g in ctl if g["how"] == "stock")
    ok = all(facts.values())
    print("slices-fold: " + json.dumps({"ok": ok, "facts": facts, "octave_byte": hex(octb),
                                        "rule_misses": bad[:12], "control_misses": ctl_bad[:12],
                                        "keys": len(plan)}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
