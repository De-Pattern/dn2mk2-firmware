"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 16, F51): does a note owed on one machine sound on the next?

Since v1.02 (F21) a PERC or Monomachine note left out on its strike block is owed: PERC's entry ORs the owed bits into
TRIG_EFF, and every object that reads TRIG_EFF sees a trigger for that track. Since v1.10 (trial W, F40) the sample
machines' notes are owed the same way, and the sample voices read TRIG_EFF too. Nothing masks an owed bit by the track's
machine. So a sample note left out at block S, with the track's machine changed to a PERC one at S + 1 (no note), may
strike the PERC machine: a note nobody played. This scene asks the runner.

The scene is audit_guard_scenes.py's F40 case ("steady count=1 after=TRX-BD samples=8 again=24": eight ringing ONESHOT
tracks 5..12 struck again at block 25, a TRX-BD on track 1), and from block --at the tracks --tracks (1-based) become
--to, with no note on them. Per block from 23: the owed word, the sample notes left out, and for each changed track the
peak of its track buffer as PERC leaves it (at the sample machines' entry) and its PERC cost word. A changed track with sound there played a note
that its frame never struck.

    pypy scripts/audit_owed_change.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --tracks 11,12 [--at 26] [--to TRX-BD] [--blocks 40] [--case "steady count=1 after=TRX-BD samples=8 again=24"]

Run it from a tree's scripts (it imports that tree's audit_guard_scenes.py). A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_guard_scenes as S                                   # noqa: E402
import audit_reserve as A                                        # noqa: E402
from audit_reserve import EC, PP, R, dsp, fx, m1, m2, m4         # noqa: E402

BUFS = []                                                        # each block, at the sample machines' entry (PERC's tail):
WATCH = ()                                                       # {track: peak of its buffer}, as PERC left it


def peaks(st):
    row = {}
    for t in WATCH:
        p = m2.word(st, PP.BUFFERS + 4 * t) or 0
        peak = 0.0
        for k in range(32):
            w = m2.word(st, p + 4 * k) or 0
            x = struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]
            if x == x:
                peak = max(peak, abs(x))
        row[t + 1] = round(peak, 5)
    return row


def keep(state, frame, i7=None):
    BUFS.append(None)                                            # this block's row, filled at SMP_SW
    return S.keep_smp(state, frame, i7=i7)


real_fixups = R.fixups


def fixups(hooks):
    h = dict(hooks)
    prev = h.get(dsp.SMP_SW)

    def at_smp(r):
        if prev:
            prev(r)
        if BUFS and BUFS[-1] is None:
            BUFS[-1] = peaks(r.state)
    h[dsp.SMP_SW] = at_smp
    return real_fixups(h)


R.fixups = fixups


def main() -> None:
    global WATCH
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--case", default="steady count=1 after=TRX-BD samples=8 again=24")
    ap.add_argument("--tracks", default="11,12", help="1-based tracks whose machine changes at --at")
    ap.add_argument("--at", type=int, default=26)
    ap.add_argument("--to", default="TRX-BD")
    ap.add_argument("--blocks", type=int, default=40)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    chg = tuple(int(x) - 1 for x in a.tracks.split(",") if x)
    m4.unpack_call = keep
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, undo = R._count_memory()
    c = S.case(a.case, argparse.Namespace(blocks=a.blocks, quiet=True))
    tr, ring, kinds0, struck = S.scene(c)
    WATCH = chg + tuple(t for t in (tr[:1] + ring[:1]) if t not in chg)   # a PERC track and a ringing sample beside them
    to = (EC.perc if a.to in EC.PM.NAMES else EC.mnm)(a.to)

    def kinds(b):
        out = kinds0(b)
        if b >= a.at:
            out.update({t: (to, None) for t in chg})
        return out
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            A.PERC_T, A.MNM_T = tuple(tr) + chg, ()
            for L in (S.SMP_COSTS, S.SMP_ON, S.SMP_POS, S.SLOTS_USED, S.VDONE, BUFS):
                L.clear()
            rows = A.run(init, S.frames(sound, machines, kinds, struck), a.blocks, counts, c.extra)
    finally:
        undo()
    S.mark_left(rows, tr, ring)
    print(f"== {c.text}; tracks {a.tracks} become {a.to} at block {a.at}, no note ({HERE.parent.name})")
    k0 = len(tr)
    out = []
    for i, x in enumerate(rows):
        if x["b"] < a.at - 3:
            continue
        owed = x.get("owed") or 0
        bits = [t + 1 for t in range(16) if owed >> (16 + t) & 1]
        buf = BUFS[i] if i < len(BUFS) else {}
        cost = {t + 1: x["cost"][k0 + j] for j, t in enumerate(chg)}
        line = {"b": x["b"], "struck": sorted(t + 1 for t in struck(x["b"])), "samples left out": [t + 1 for t in ring if t in x["left"]],
                "owed after": bits, "peak after PERC (changed tracks; track 1 TRX-BD; a ringing sample)": buf, "their PERC cost word": cost, "load": x["load"]}
        out.append(line)
        print("  " + json.dumps(line))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
