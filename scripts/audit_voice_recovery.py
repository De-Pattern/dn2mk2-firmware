"""Stability audit (docs/qa/STABILITY-AUDIT.md, F6): does a voice come back by itself after a bad moment? Host model
only (the same program as the DSP's, about 100 blocks a second), so a run can be seconds of audio, not 100 ms.

    pypy scripts/audit_voice_recovery.py poke  --machines VO-6,PI-RS --where md --value 64 [--notes 12 --every 150]
    pypy scripts/audit_voice_recovery.py abuse --machines all --seeds 8 [--abuse 48]

poke: at block 6 the chosen words are set to VALUE (delay: the slot's 2,048 delay words; md: the machine's 96 state
words), then the same note every EVERY blocks. abuse: nothing is poked; the voice is struck every block for ABUSE
blocks with all its knobs at random, then left to ring out and played as in the clean run. Both print each later
note's level (RMS over the note) against the same note of a run that had no bad moment.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from dnfw.md import core as MDK                         # noqa: E402
from dnfw.mnm import dpro, machines as MM               # noqa: E402
from dnfw.perc import live as PL, machines as PM, program as PP   # noqa: E402
from dnfw.perc.dsl import bits                          # noqa: E402


class Voice:
    def __init__(self, name: str):
        self.h = PL.Harness(0)
        self.k = PM.NAMES.index(name) if name in PM.NAMES else None
        if self.k is None:
            self.typ = next(t for t, j in PP.MNM_TYPES.items() if MM.NAMES[j] == name)
            self.h.words.update(dpro.bench_words(self.h.L.md.mnm))
            self.h.words[self.h.L.md.C["fill"]] = MDK.Z_N
            self.knobs = list(MM.DEFAULTS[name])
        else:
            self.knobs = [round(127 * x) for x in PL.defaults(name)]
        self.set(self.knobs)

    def set(self, knobs) -> None:
        if self.k is None:
            self.h.set_mnm(self.typ, knobs)
        else:
            self.h.set_controls(self.k, [x / 127.0 for x in knobs])

    def words(self, where: str) -> list[int]:
        md = self.h.L.md
        if where == "delay":
            return [md.delay + 4 * j for j in range(MDK.PI_DELAY_WORDS)]
        return [md.state + 4 * (MDK.S0 + j) for j in range(MDK.NS)]


def levels(v: Voice, first: int, notes: int, every: int, before=None) -> list[float]:
    """each note's RMS, from block FIRST on, a note every EVERY blocks; BEFORE(v, b): what happens in the blocks before"""
    for b in range(first):
        if before:
            before(v, b)
        else:
            v.h.block(60.0, b == 1)
    out = []
    for _ in range(notes):
        e = 0.0
        for b in range(every):
            y = v.h.block(60.0, b == 0)
            e += sum(x * x for x in y) if all(math.isfinite(x) for x in y) else float("inf")
        out.append(math.sqrt(e / (32 * every)))
    return out


def show(name: str, what: str, clean, got) -> str:
    db = [20 * math.log10(max(g, 1e-9) / max(c, 1e-9)) for c, g in zip(clean, got)]
    bad = [i for i, d in enumerate(db) if abs(d) > 3]
    back = next((i for i in range(len(db)) if all(abs(d) <= 3 for d in db[i:])), None)
    return (f"{name:10s} {what:24s} dB against the clean run, note by note: " + " ".join(f"{d:+.0f}" for d in db)
            + ("  right from the first" if not bad else f"  right from note {back + 1}" if back is not None else "  NOT BACK"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("poke", "abuse"))
    ap.add_argument("--machines", default="VO-6,PI-RS,PI-HH")
    ap.add_argument("--where", default="md", choices=("md", "delay"))
    ap.add_argument("--value", type=float, default=64.0)
    ap.add_argument("--notes", type=int, default=12)
    ap.add_argument("--every", type=int, default=150)
    ap.add_argument("--abuse", type=int, default=48)
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--rest", type=int, default=40, help="abuse: blocks left alone before the notes")
    a = ap.parse_args()
    names = [n for n in list(PM.NAMES) + [MM.NAMES[k] for k in PP.MNM_TYPES.values()]] if a.machines == "all" \
        else [MM.NAMES[k] for k in PP.MNM_TYPES.values()] if a.machines == "mnm" else a.machines.split(",")
    for n in names:
        if a.what == "poke":
            clean = levels(Voice(n), 40, a.notes, a.every)

            def bad(v, b):
                if b == 6:
                    for w in v.words(a.where):
                        v.h.mem.put(w, bits(a.value))
                v.h.block(60.0, b == 1)
            print(show(n, f"{a.where} = {a.value:g}", clean, levels(Voice(n), 40, a.notes, a.every, bad)), flush=True)
            continue
        clean = levels(Voice(n), a.abuse + a.rest, a.notes, a.every)
        for seed in range(1, a.seeds + 1):
            rng = random.Random(seed)

            def storm(v, b):
                if b < a.abuse:
                    v.set([rng.randrange(128) for _ in range(8)])
                    v.h.block(60.0, True)
                else:
                    v.set(v.knobs)
                    v.h.block(60.0, False)
            print(show(n, f"abuse, seed {seed}", clean, levels(Voice(n), a.abuse + a.rest, a.notes, a.every, storm)), flush=True)


if __name__ == "__main__":
    main()
