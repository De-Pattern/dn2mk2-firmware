"""Stability audit pass 29: a setting moved while an FM TONE voice is parked (v1.17's park.asm, the loop that keeps its
phases moving). Does the next note still match the never-parked one?

While parked, the frame the unpack reads says MIDI (4) for the voice, so stock neither renders it nor (perhaps) takes its
machine page into the voice's own state. A unit's voice never parked takes every change of its page on the block it
arrives. So: one FM TONE voice on track 0 (step park's sound: release knob 2, a note at block 1, its release at OFF, the
next note at SECOND), and one slot of its machine page (or of the sound) moved to another value at block MOVE, while it
is parked, and kept there. Run with park.asm and without, as step park does; report, from SECOND on, the most a sample of
the voice's block after the chain differs, against the note's peak, and the block each run first sounds in.

The control: the same move made at block 3 (the first note, before any park): it must not differ.

    pypy scripts/audit_park_moved.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        [--slots 25,26,...] [--move 24] [--phrt 0,256] [--control]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m4                   # noqa: E402
import audit_park_trial as PT                                     # noqa: E402


def frames(sound, machines, a, slot, value, move):
    def fb(b):
        f = R.base_frame(sound, machines, t0=0, trigger=False)
        f.sound(0, machines.get(0, {}))
        f.param(0, 85, a.release << 8)
        f.param(0, 33, a.phrt)
        if slot is not None and b >= move:
            f.param(0, slot, value)
        if b in (1, a.second):
            f.trigger(0, masks=(34, 38))
        elif b == a.off:
            f.trigger(0, masks=(36, 40))
        return f.to_bytes()
    return fb


def moved(v: int) -> int:
    return 0x6000 if (v & 0xFFFF) < 0x4000 else 0x2000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, default=R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")
    ap.add_argument("--digikit", type=pathlib.Path, default=R.ROOT.parent / "digikit-wt-sharcemu")
    ap.add_argument("--slots", default="")
    ap.add_argument("--move", type=int, default=24)
    ap.add_argument("--phrt", default="0,256")
    ap.add_argument("--control", action="store_true", help="also each move at block 3, before any park")
    ap.add_argument("--json", type=pathlib.Path)
    for k, v in (("off", 5), ("second", 44), ("blocks", 52), ("release", 2)):
        ap.add_argument(f"--{k}", type=int, default=v)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    page = machines.get(0, {})
    slots = [int(x) for x in a.slots.split(",")] if a.slots else sorted(s for s in page if s != 33)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    out = []
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        pk = lambda rows, b: max(abs(x) for x in rows[b]["out"])                                       # noqa: E731
        for phrt in (int(x) for x in a.phrt.split(",")):
            a.phrt = phrt
            cases = [(None, None, None)] + [(s, moved(page.get(s, 0)), a.move) for s in slots]
            if a.control:
                cases += [(s, moved(page.get(s, 0)), 3) for s in slots]
            for slot, value, mv in cases:
                got = {}
                for on in (False, True):
                    m4.PARK = on
                    got[on] = PT.run(init, frames(sound, machines, a, slot, value, mv), a.blocks, counts)
                m4.PARK = True
                no, yes = got[False], got[True]
                parked = [r["b"] for r in yes if r["mask"] & 1]
                diff = max(max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"])) for b in range(a.second, a.blocks))
                loud = max(pk(no, b) for b in range(a.second, a.blocks))
                strike = [next((b for b in range(a.second, a.blocks) if pk(rows, b) > 1e-6), None) for rows in (no, yes)]
                first = None
                for b in range(a.second, a.blocks):
                    if max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"])) > 1e-6 * max(loud, 1e-30):
                        first = b
                        break
                row = {"phrt": phrt, "slot": slot, "from": page.get(slot) if slot is not None else None, "to": value,
                       "move": mv, "parked": [parked[0], parked[-1]] if parked else None, "peak": loud, "diff": diff,
                       "rel": diff / loud if loud else None, "strike": strike, "first block over 1e-6": first}
                out.append(row)
                print(json.dumps(row), flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
