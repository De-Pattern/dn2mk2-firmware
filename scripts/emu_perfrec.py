"""v1.21: a PERFORM macro's move recorded as parameter locks (csrc/sampler/perf.c pf_record; the owner, 2026-12-27: "recording
Perform moves into a pattern"), in the ColdFire emulator, the real UI and panel, LIVE RECORDING on (RECORD held + PLAY).

Macro A's target is track 4's AMP VOL (record 72, slot 90) with track 1 open. What stock's lock writer 0x4004f8fe is given:

1. turned from 0: locks on that track, that slot and no other; the last value the sound's own plus the macro's offset; a
   quarter second after the last turn the macro is back at 0 and nothing more is written;
2. turned from 30: the locks hold only what the move added; the macro goes back to 30;
3. another macro standing on the same cell is not counted (it sounds on playback by itself);
4. PERF MUTE on: nothing written, the macro stays where it was turned;
5. a target on a MIDI track: nothing written;
6. LIVE RECORDING left (PLAY goes on): nothing written, the macro stays where it was turned;
8. a move past the top of the parameter's range: the lock is its maximum.

--break nolive: the same turns with PLAY alone; fact 1 must fail (no lock)."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
LOCK, LIVE_ON, SEQ_OBJ = 0x4004F8FE, 0x40055DEC, 0x447683F0
NOW, KIT = 0x4058E8D4, 0x800052A0
TRK, SLOT, DEPTH, MIDI_TRK = 3, 90, 0x1F, 5
OWN = 0x2040                                    # the sound's AMP VOL for the test: 32 and a quarter
MACRO = 26                                      # sizeof(struct pf_macro): name 9, bip, val at 10


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True, help="a directory with the build's section_3_MAIN_OS.bin")
    p.add_argument("--snapshot", required=True)
    p.add_argument("--layout", default=str(ROOT / "src/dnfw/mods/waverider_code.json"))
    p.add_argument("--venv", default=str(ROOT.parent / "digikit/.venv/bin/python"))
    p.add_argument("--png-dir", required=True)
    p.add_argument("--break", dest="brk", choices=("nolive",), default=None)
    p.add_argument("--json", default=None)
    a = p.parse_args()
    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]
    work = pathlib.Path(a.png_dir)
    work.mkdir(parents=True, exist_ok=True)
    pf, pf_set = lay["pf"], lay["pf_set"]
    snd = lambda t: 0                                            # noqa: E731 (read through the kit pointer: see `kit`)
    del snd

    def set_macro(m, val, trk=TRK, depth=DEPTH):
        return f"call:{pf_set:#x}:{m}:{val}:0:{trk}:{SLOT}:{depth}"

    def later(by=0x4000):                        # the clock moved on by hand: the emulator's runs too slowly for a rest
        return f"addl:{NOW:#x}:{by}"             # (onto what it reads: set outright it could go back, a long rest to the recorder)

    steps = ["wait:6", "press:6", "wait:3", "tap:5", "wait:3", "release:6", "wait:6", f"mem:{lay['pf_ui']:#x}:4", set_macro(0, 0), "wait:2"]
    steps += ["tap:20", "wait:6"] if a.brk else ["press:19", "wait:3", "tap:20", "wait:3", "release:19", "wait:4"]
    marks = []

    def case(name, before, turns=None):
        # (100 of the clock's 1,500 a second pass after each turn, over the recorder's 90 between two locks on one step)
        turns = turns or ("spin:0:10", "seq:4", later(100), "spin:0:10", "seq:4")
        steps.extend([*before, later(100), "wait:2", f"call:{LIVE_ON:#x}:{SEQ_OBJ:#x}", *turns, later(100), "wait:6", f"mem:{pf + 10:#x}:1", later(), "wait:6",
                      f"mem:{pf + 10:#x}:1", "seq:2", "wait:2", f"argcount:{LOCK:#x}"])
        marks.append(name)
    # (AMP VOL starts at its maximum: put low, or every value would only show the ceiling)
    case("1", [f"sndpoke:{TRK}:{20 + 2 * SLOT}:{OWN:04x}"])
    case("2", [set_macro(0, 30)])
    case("3", [set_macro(0, 0), set_macro(1, 60)])
    case("4", [set_macro(1, 0, depth=0), set_macro(0, 0), f"poke:{lay['pf_mute']:#x}:00000001"])
    case("5", [f"poke:{lay['pf_mute']:#x}:00000000", set_macro(0, 0, trk=MIDI_TRK), f"sndpoke:{MIDI_TRK}:0xde:04"])
    case("8", [set_macro(0, 0, depth=63), f"sndpoke:{TRK}:{20 + 2 * SLOT}:7a20"])
    case("6", [set_macro(0, 0), "tap:19", "wait:4"])
    js = work / "perfrec.json"
    cmd = [a.venv, "-u", str(HERE / "emu_waverider_menu.py"), "--root", str(ROOT), "--build", a.build, "--snapshot", a.snapshot,
           "--isr-frame", "75000", "--args-at", hex(LOCK), "--png-dir", str(work), "--json", str(js), "--steps", ",".join(steps)]
    r = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
    if r.returncode != 0 or not js.exists():
        print("FAIL: the run did not finish: " + (r.stdout + r.stderr)[-900:])
        return 1
    j = json.loads(js.read_text())
    mem = [bytes.fromhex(v) for v in j["memory"].values()]
    own = OWN
    rows = [mem[1 + 3 * i:4 + 3 * i] for i in range(7)]
    rows = rows[:5] + [rows[6], rows[5]]                         # (run order 1 2 3 4 5 8 6)
    live = [x["d0"] & 0xFF for x in j["direct_calls"] if x["fn"] == f"{LIVE_ON:#x}"]
    # every lock written, in order, as (step, slot, value); cut into the cases by the count at each case's end
    writes = [(w[1], w[2], w[3] & 0xFFFF, w[0]) for w in j["args_log"][f"{LOCK:#x}"]]
    ends = [int.from_bytes(n, "big") for _, _, n in rows]
    begins = [0, ends[0], ends[1], ends[2], ends[3], ends[6], ends[4]]
    cuts = [writes[b:e] for b, e in zip(begins, ends)]
    val = [(m[0], e[0]) for m, e, _ in rows]
    off = lambda v: DEPTH * v * 256 // 127                       # noqa: E731
    # whole steps, the sound's own low byte, inside AMP VOL's 0..0x7f00
    lock_of = lambda o, base: max(0, min(127, (base >> 8) + ((o + 128) >> 8))) << 8 | (base & 0xFF)     # noqa: E731
    say = lambda i: f"turned to {val[i][0]}, then {val[i][1]}; {len(cuts[i])} lock(s) {[(s, hex(v)) for s, _, v, _ in cuts[i]][:6]}"  # noqa: E731
    only = lambda c: c and all(k == SLOT for _, k, _, _ in c) and len({pt for *_, pt in c}) == 1     # noqa: E731
    facts = {
        "0 PERFORM open; LIVE RECORDING on for 1 to 5, off for 6": (mem[0] == b"\0\0\0\x01" and live == [1, 1, 1, 1, 1, 1, 0], f"{live}"),
        "1 turned from 0: locks on its track and slot, the last the sound's own plus the offset; back at 0 after the rest":
            (only(cuts[0]) and val[0] == (20, 0) and cuts[0][-1][2] == lock_of(off(val[0][0]), own),
             say(0) + f"; the sound's own {own:#x}, want {lock_of(off(val[0][0]), own):#x}"),
        "2 turned from 30, over more than one step: the locks hold what the move added; back at 30":
            (only(cuts[1]) and val[1] == (50, 30) and cuts[1][-1][2] == lock_of(off(val[1][0]) - off(30), own)
             and len({s for s, *_ in cuts[1]}) > 1,           # (case 1 runs on PLAY's first step)
             say(1) + f"; want {lock_of(off(val[1][0]) - off(30), own):#x}"),
        "3 another macro on the same cell is not counted":
            (only(cuts[2]) and val[2] == (20, 0) and cuts[2][-1][2] == lock_of(off(val[2][0]), own), say(2)),
        "8 a move past the top of the range: the lock is the parameter's maximum, 0x7f00":
            (only(cuts[6]) and cuts[6][-1][2] == 0x7F00, say(6)),
        "4 PERF MUTE: nothing written, the macro stays": (not cuts[3] and val[3][0] == val[3][1] > 0, say(3)),
        "5 a MIDI track's target: nothing written": (not cuts[4], say(4)),
        "6 LIVE RECORDING left: nothing written, the macro stays": (not cuts[5] and val[5][0] == val[5][1] > 0, say(5)),
        "7 no fault": (not j["faults"] and not j["fault_reports"], ""),
    }
    ok = True
    for k, (good, why) in facts.items():
        print(f"{'PASS' if good else 'FAIL'}  {k}: {why}")
        ok &= bool(good)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({k: [bool(g), w] for k, (g, w) in facts.items()}, indent=1))
    print("each fact passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
