"""Stability audit pass 30: what PARK's still-page rule (F70's fix, 23af18ec) does not see.

The rule sums frame parameters 25..65 of a voice's track slot every block; a parked voice whose sum moves is woken, and
one whose sum moved is not parked for dsp.PARK_STILL blocks. Asked (reply to passes 28-29): is there a word outside 25..65
that FM TONE smooths while silent? So, as step park's moved-setting case does it (FM TONE, PHASE RESET on, a note at 1,
its release at OFF, the page counted as still from block 2, the next note at SECOND), one thing (or, with multi:, several) moved at block MOVE while
the voice is parked, and kept:

- each parameter of the slot outside the page (66..92, 95..99: filter, amp, FX pages);
- the header's LEVEL and FILTER (type) arrays for the track, and the frame's MASTER TUNE;
- controls: the page's own first and last parameters (25, 65), which must wake it;
- two page parameters moved on the same block by equal and opposite steps (the sum does not move).

Each case is run with park.asm and without; reported: the parked blocks, the next note's most different sample against
its peak, and the strike block in each run. --track picks the voice (an odd track's page starts in a word's low half).

    pypy scripts/audit_park_outside.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        [--track 0] [--cases outside,header,edges,pair,page:26+50] [--move 28] [--second 44] [--blocks 48] [--json out.json]

With --move 10 --second 236 --blocks 240 the move falls before the voice may park, and it parks only 192 + 8 blocks
later: whether stock's own smoothing has settled by then (dsp.PARK_STILL) is what the next note shows.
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

FR = R.FR
OUTSIDE = [s for s in range(66, 100) if s not in (93, 94)]


def frames(sound, machines, a, moves):
    t = a.track

    def fb(b):
        f = R.base_frame(sound, machines, t0=0 if t == 0 else 4, trigger=False)
        if t:
            f.header(FR.MACHINE, t, 0)
        f.sound(t, machines.get(0, {}))
        f.param(t, 85, a.release << 8)
        f.param(t, 33, a.phrt)
        if b >= a.move:
            for kind, idx, value in moves:
                if kind == "param":
                    f.param(t, idx, value)
                elif kind == "header":
                    f.header(idx, t, value)
                else:
                    f.put(idx, value)
        if b in (1, a.second):
            f.trigger(t, masks=(34, 38))
        elif b == a.off:
            f.trigger(t, masks=(36, 40))
        return f.to_bytes()
    return fb


def away(v: int) -> int:
    return 0x6000 if (v & 0xFFFF) < 0x4000 else 0x2000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--track", type=int, default=0)
    ap.add_argument("--cases", default="edges,pair,header,outside")
    ap.add_argument("--slots", default="", help="only these outside slots")
    ap.add_argument("--json", type=pathlib.Path)
    for k, v in (("off", 5), ("second", 44), ("blocks", 48), ("release", 2), ("move", 28), ("phrt", 0x100)):
        ap.add_argument(f"--{k}", type=int, default=v)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    page = machines.get(0, {})
    f0 = frames(sound, machines, a, [])(0)                       # the track's values as the frames carry them
    word = lambda off: f0[off] | f0[off + 1] << 8                # noqa: E731
    val = lambda s: word(FR.slot_offset(a.track, s))             # noqa: E731

    class _B:
        get = staticmethod(word)
    base = _B()
    want = a.cases.split(",")
    cases = [("none", [])]
    if "edges" in want:
        cases += [(f"page {s}", [("param", s, away(val(s)))]) for s in (25, 65)]
    if "pair" in want:
        for s1, s2 in ((26, 50), (26, 52)):
            v1, v2 = val(s1), val(s2)
            d = 0x1000 if v1 + 0x1000 <= 0xFFFF and v2 >= 0x1000 else -0x1000
            cases.append((f"pair {s1} {d:+#x}, {s2} {-d:+#x}", [("param", s1, v1 + d), ("param", s2, v2 - d)]))
    if "header" in want:
        lv = base.get(FR.header_offset(FR.LEVEL, a.track))
        cases += [("LEVEL", [("header", FR.LEVEL, away(lv))]),
                  ("FILTER type", [("header", FR.FILTER, 3 if base.get(FR.header_offset(FR.FILTER, a.track)) != 3 else 1)]),
                  ("MASTER TUNE 432.0", [("put", FR.MASTER_TUNE, 4320)])]
    for w in want:
        if w.startswith("hdr:"):                                 # a header array's word for the track (offset + 2t), e.g. hdr:2+52+84
            cases += [(f"header {x} + 2t", [("header", int(x), away(word(int(x) + 2 * a.track)))]) for x in w[4:].split("+")]
        if w.startswith("word:"):                                # a frame-wide word, e.g. word:0+212+216
            cases += [(f"frame word {x}", [("put", int(x), away(word(int(x))))]) for x in w[5:].split("+")]
        if w.startswith("wordset:"):                             # a frame-wide word to a given value, e.g. wordset:2648=4320
            x, v = w[8:].split("=")
            cases.append((f"frame word {x} to {v}", [("put", int(x), int(v, 0))]))
        if w.startswith("set:"):                                 # one parameter to a given value, e.g. set:96=0x2000
            x, v = w[4:].split("=")
            cases.append((f"slot {x} to {v}", [("param", int(x), int(v, 0))]))
        if w.startswith("multi:"):                               # (pass 31) several parameters set on the same block, e.g. multi:26=0x1400+57=0x3f00
            mv = [(int(x), int(v, 0)) for x, v in (y.split("=") for y in w[6:].split("+"))]
            cases.append(("slots " + ", ".join(f"{x} to {v:#x}" for x, v in mv), [("param", x, v) for x, v in mv]))
        if w.startswith("page:"):                                # page parameters, each moved alone (e.g. page:26,50)
            cases += [(f"page {x}", [("param", int(x), away(val(int(x))))]) for x in w[5:].split("+")]
    if "outside" in want:
        slots = [int(x) for x in a.slots.split(",")] if a.slots else OUTSIDE
        cases += [(f"slot {s}", [("param", s, away(val(s)))]) for s in slots]
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    out = []
    pk = lambda rows, b: max(abs(x) for x in rows[b]["out"])                                           # noqa: E731
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        for name, moves in cases:
            got = {}
            for on in (False, True):
                m4.PARK = on
                got[on] = PT.run(init, frames(sound, machines, a, moves), a.blocks, counts, a.track, still_at=2)
            m4.PARK = True
            no, yes = got[False], got[True]
            parked = [r["b"] for r in yes if r["mask"] >> a.track & 1]
            diff = max(max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"])) for b in range(a.second, a.blocks))
            loud = max(pk(no, b) for b in range(a.second, a.blocks))
            strike = [next((b for b in range(a.second, a.blocks) if pk(rows, b) > 1e-6), None) for rows in (no, yes)]
            woke = None
            if parked and a.move in range(parked[0], a.second):
                woke = parked[-1] == a.move - 1
            row = {"track": a.track, "case": name, "moves": [[k, i, v] for k, i, v in moves],
                   "parked": [parked[0], parked[-1]] if parked else None, "woken at the move": woke,
                   "peak": loud, "diff": diff, "rel": diff / loud if loud else None, "strike": strike,
                   "per block from SECOND": [max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"]))
                                             for b in range(a.second, min(a.blocks, a.second + 12))]}
            out.append(row)
            print(json.dumps(row), flush=True)
            if a.json:
                a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
