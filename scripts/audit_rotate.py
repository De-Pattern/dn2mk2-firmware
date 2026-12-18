"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 15): a kit played as the unit plays it, every note on the next voice.

Every guard scene in the gate gives a track a voice of its own, so a slot never changes machine but in the two scenes about
that. With stock's voice allocation a note takes the next free voice, whatever that voice played last (seen on the ColdFire,
stock's OS: one track's notes took voices 1, 2, 3, ..., each keeping its last note's machine), so in a mixed kit nearly every
note brings another machine to its slot, and the slots of stock notes go on costing their engine.

    pypy scripts/audit_rotate.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --kits "TRX-BD:24 TRX-SD:24:12 TRX-CH:12 fm:24 fm:24:12 ONESHOT:24" [--blocks 120] [--clock unit|gate] [--park BLOCKS]
A kit: tracks of NAME:EVERY[:OFFSET[:LEN]], blocks; NAME a PERC or Monomachine machine (VO-6, DPRO-DENS: spaces as _), ONESHOT, or
fm, drum, wave, swarm. LEN (default EVERY / 2): the gate. The free voices start on FM TONE, as after power-on.
--park N: a stock voice whose gate has been off for N blocks is sent as type 4, which no engine renders, until its next note
(the proposal: a real one would also ask that the voice has gone silent).

For each note of ours: the blocks from its strike to the block its voice ran (0: at once), or LOST after 8 (PERC and Monomachine: the
owed word; a sample voice: on, and its position at its start). Then the voice-blocks left out of notes that had begun.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_unit_clock as U                                                  # noqa: E402
from audit_unit_clock import A, S                                             # noqa: E402
from audit_reserve import EC, FR, PP, R, dsp, fx, m1, m2, m4                  # noqa: E402
from dnfw.sampler.program import V as SV                                      # noqa: E402

STOCK = {"fm": 0, "wave": 1, "drum": 2, "swarm": 3}
OWED = dsp.MNM_SCRATCH_L2 + PP.OWED_OFF
STRIKES = dsp.MNM_SCRATCH_L2 + PP.STRIKES_OFF


def parse(kit: str):
    out = []
    for w in kit.split():
        name, *n = w.split(":")
        every, off, ln = (int(n[0]), int(n[1]) if len(n) > 1 else 0, int(n[2]) if len(n) > 2 else int(n[0]) // 2)
        name = name.replace("_", " ")
        kind = ("fm", STOCK[name]) if name in STOCK else EC.smp(name) if name in ("ONESHOT", "WERP", "SLICE", "GRID") else \
            (EC.perc if name in EC.PM.NAMES else EC.mnm)(name)
        out.append({"name": name, "kind": kind, "every": every, "off": off, "len": ln, "ours": name not in STOCK})
    return out


LOCK = False                                                     # pass 18: our tracks on one voice each (VOICES 1, v1.11)
STOCK_RELEASE = None                                             # pass 18: the stock voices' AMP release knob (default: the sound's)


def play(tracks, blocks):
    """-> (notes, per block: the voice states). Stock's way: the next voice round whose gate is off, else the oldest.
    LOCK: each track of ours keeps one voice of its own (15, 14, ...), the others share the rest"""
    voices = [{"track": None, "until": -1, "at": -1} for _ in range(16)]
    locked = {k: 15 - i for i, k in enumerate(k for k, t in enumerate(tracks) if t["ours"])} if LOCK else {}
    last, notes, states = -1, [], []
    for b in range(blocks):
        off = {v for v, x in enumerate(voices) if x["until"] == b}
        hit = {}
        for k, t in enumerate(tracks):
            if b >= 2 and (b - 2 - t["off"]) >= 0 and (b - 2 - t["off"]) % t["every"] == 0:
                if k in locked:
                    v = locked[k]
                    voices[v] = {"track": k, "until": b + t["len"], "at": b}
                    hit[v] = k
                    notes.append({"b": b, "track": k, "voice": v, "n": sum(1 for x in notes if x["track"] == k)})
                    continue
                ring = [(last + 1 + i) % 16 for i in range(16) if (last + 1 + i) % 16 not in locked.values()]
                free = [v for v in ring if voices[v]["until"] <= b and v not in hit]
                v = free[0] if free else min((v for v in ring if v not in hit), key=lambda v: voices[v]["at"])
                last = v
                voices[v] = {"track": k, "until": b + t["len"], "at": b}
                hit[v] = k
                notes.append({"b": b, "track": k, "voice": v, "n": sum(1 for x in notes if x["track"] == k)})
        states.append({"tracks": [x["track"] for x in voices], "hit": hit, "off": off - set(hit),
                       "idle": [b - x["until"] if x["until"] <= b else -1 for x in voices]})
    return notes, states


def frames(sound, machines, tracks, states, park):
    def fb(b):
        st = states[b]
        f = R.base_frame(sound, machines, t0=0, trigger=False)
        for v in range(16):
            k = st["tracks"][v]
            kind = None if k is None else tracks[k]["kind"]
            typ, w = (0, {}) if kind is None else (kind[1], {}) if kind[0] == "fm" else EC.words_of(kind)
            if park and typ < 4 and st["idle"][v] >= park:
                typ = 4
            f.header(FR.MACHINE, v, typ)
            f.sound(v, machines.get(typ, {}) if typ in machines else {})
            for s, x in w.items():
                f.param(v, s, x)
            if STOCK_RELEASE is not None and typ < 4:                    # pass 18: a shorter release for the stock tracks
                f.param(v, 85, STOCK_RELEASE << 8)
            f.header(FR.NOTE, v, EC.NOTES[(k or 0) % 4])
            if v in st["hit"]:
                f.trigger(v, masks=(34, 38))
            elif v in st["off"]:
                f.trigger(v, masks=(36, 40))
        return f.to_bytes()
    return fb


def more(state, row):
    w = lambda a: m2.word(state, a) or 0                                      # noqa: E731
    row["owed"] = w(OWED) >> 16
    row["strikes"] = [w(STRIKES + 4 * v) for v in range(16)]
    row["on"] = [bool(w(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * v + 4 * SV["on"])) for v in range(16)]
    row["pos"] = [w(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * v + 4 * SV["pos"]) for v in range(16)]
    row["smp"] = [w(U.G.COST_SMP + 4 * v) for v in range(16)]
    row["parked"] = w(dsp.PARK_STATE_L2 + 12) if hasattr(dsp, "PARK_STATE_L2") else 0      # pass 18: trial AB's count


def report(rows, tracks, notes, states, quiet):
    s32 = lambda x: x - (1 << 32) if x & 0x80000000 else x                    # noqa: E731
    eased = lambda now, was: was and now == was - (was >> 2)                  # noqa: E731
    out = collections.defaultdict(list)
    late = {}
    for n in notes:
        t, v, b = tracks[n["track"]], n["voice"], n["b"]
        if not t["ours"] or b + 8 >= len(rows):
            continue
        d = None
        for c in range(b, b + 9):
            x, was = rows[c], rows[c - 1]
            if c > b and v in states[c]["hit"]:
                break
            if t["kind"][0] == "smp":
                ok = x["on"][v] and (not was["on"][v] or s32(x["pos"][v]) < s32(was["pos"][v]) or states[b - 1]["tracks"][v] != n["track"])
                ok = ok and not eased(x["smp"][v], was["smp"][v])
            else:
                ok = not x["owed"] >> v & 1 and c - b < 8
            if ok:
                d = c - b
                break
        out[n["track"]].append("LOST" if d is None else d)
        late[(v, b)] = 99 if d is None else d
    left = collections.Counter()
    for c in range(1, len(rows)):
        for v in range(16):
            k = states[c]["tracks"][v]
            if k is None or not tracks[k]["ours"]:
                continue
            b = max(n["b"] for n in notes if n["voice"] == v and n["b"] <= c)
            key = "smp" if tracks[k]["kind"][0] == "smp" else "cost"
            if c > b + late.get((v, b), 0) and eased(rows[c][key][v], rows[c - 1][key][v]):
                left[k] += 1
    stock = [sum(1 for k in st["tracks"] if k is None or not tracks[k]["ours"]) for st in states]
    if not quiet:
        for x in rows:
            c = x["b"]
            print(f"  b{c:3d} load {x['load']:.3f} entry {x['entry']:6d} limit {x['limit']:6d} for ours {x['limit_perc']:6d} our end {x['ours_end']:6d} "
                  f"({x['ours_end'] - x['limit']:+7d}) stock slots {stock[c]:2d} struck {sorted(states[c]['hit'].items())} owed {x['owed']:#06x}")
    for k, t in enumerate(tracks):
        if t["ours"]:
            print(f"  {t['name']:9s} notes {len(out[k]):2d}: blocks late {out[k]}; voice-blocks left out later {left[k]}")
    w = rows[16:]
    res = {"late": sum(1 for v in out.values() for x in v if x not in (0, "LOST")), "lost": sum(1 for v in out.values() for x in v if x == "LOST"),
           "notes": sum(len(v) for v in out.values()), "left out later": sum(left.values()),
           "entry": (min(x["entry"] for x in w), max(x["entry"] for x in w)), "limit": (min(x["limit"] for x in w), max(x["limit"] for x in w)),
           "worst past LIMIT": max((x["ours_end"] - x["limit"], x["b"]) for x in w), "peak load": max(x["load"] for x in w),
           "blocks over a frame": sum(1 for x in w if x["load"] >= 1),
           "stock slots": (min(stock[16:]), round(sum(stock[16:]) / len(stock[16:]), 1), max(stock[16:])),
           "park.asm a block": (min(x.get("park_cost", 0) for x in w), max(x.get("park_cost", 0) for x in w)),
           "parked voices": (min(x.get("parked", 0) for x in w), round(sum(x.get("parked", 0) for x in w) / len(w), 1), max(x.get("parked", 0) for x in w))}
    print("  " + ", ".join(f"{k} {v}" for k, v in res.items()), flush=True)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--kits", required=True, help="kits, ; between them")
    ap.add_argument("--blocks", type=int, default=120)
    ap.add_argument("--clock", default="unit", choices=("unit", "gate"))
    ap.add_argument("--park", type=int, default=0)
    ap.add_argument("--tail", type=int, default=0)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--lock", action="store_true", help="our tracks on one voice each (v1.11's VOICES 1)")
    ap.add_argument("--nopark", action="store_true", help="the runner skips park.asm (trial AB off)")
    ap.add_argument("--stock-release", type=int, default=None, help="the stock voices' AMP release knob")
    a = ap.parse_args()
    global LOCK, STOCK_RELEASE
    LOCK, STOCK_RELEASE = a.lock, a.stock_release
    m4.PARK = not a.nopark
    if a.clock == "gate":
        U.BASE, U.PRE, U.POST = 0, 9.0, 9.0
    U.TAIL_EXTRA, U.MORE = a.tail, more
    A.PERC_T, A.MNM_T = tuple(range(16)), ()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, undo = R._count_memory()
    got = {}
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            for kit in a.kits.split(";"):
                tracks = parse(kit)
                notes, states = play(tracks, a.blocks)
                rows = U.run(init, frames(sound, machines, tracks, states, a.park), a.blocks, counts, 0)
                print(f"== {kit.strip()} (clock {a.clock}" + (f", park {a.park}" if a.park else "") + (", locked" if a.lock else ", DYN") + (f", stock release {a.stock_release}" if a.stock_release is not None else "") + (", park.asm off" if a.nopark or not m2.word(init.state, dsp.PARK_L2_LOAD) else ", park.asm on") + (f", tail + {a.tail}" if a.tail else "") + f", {HERE.parent.name})")
                got[kit.strip()] = {"summary": report(rows, tracks, notes, states, a.quiet), "rows": rows}
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(got, indent=1))


if __name__ == "__main__":
    main()
