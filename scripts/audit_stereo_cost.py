"""Audit, pass 13 (host only): what a sample voice costs on each block of a note, mono and stereo, on the gate's clock.

    python scripts/audit_stereo_cost.py --tree ../int-stereo-wt [--json OUT]

No emulator. The sampler's generator in its run mode executes every instruction it would emit, at the DSP's real
addresses (dnfw.perc.dsl.Prog), so both halves of the gate's memory clock can be counted on the host:
est = instructions + 0.9 x (4 x L2 + 10 x DDR accesses) (sharc_waverider_m5._count_memory). This is how the bench
measured "a stereo voice costs 2.7 x a mono one" (plans/STEREO-USBMULTI-MERGE.md); that was the steady block, in
instructions and without the jumps. Here: the note's first block, the steady one, the note struck again while the last one rings, and a sample
lock that changes the sample under a ringing note. A tree without STEREO prints its mono rows only.
Check: the runner's own cost words for ringing ONESHOTs on v1.07 (docs/qa/data/loader-scenes-2026-12-16.txt) are 8,487 on the
fast reader and 16,970 to 17,100 off it; this gives v1.09 the rows below, less the scheduling and the output guard round each voice.
Needs the stock files beside the tree, as the unit tests do.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default=str(HERE.parent), help="the firmware tree to read (its src/)")
    ap.add_argument("--json")
    a = ap.parse_args()
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.sampler import live as SL
    from dnfw.sampler import machines as SM
    from dnfw.sampler import program as P
    from dnfw.perc import machines as PM
    from dnfw.perc import dsl
    # run mode does not count jumps: one for each branch (two when a THEN jumps over its ELSE), one a loop's turn, two a call
    branch, down, call = dsl.Prog._branch, dsl.Prog._step_down, dsl.Prog.call

    def branch1(self, test, cond, then, else_):
        if self.run:
            took = test()
            self.steps += 2 if took and else_ else 1
            return branch(self, lambda: took, cond, then, else_)
        return branch(self, test, cond, then, else_)

    def down1(self, reg, one):
        self.steps += self.run
        return down(self, reg, one)

    def call1(self, name, body):
        self.steps += 2 * self.run
        return call(self, name, body)
    dsl.Prog._branch, dsl.Prog._step_down, dsl.Prog.call = branch1, down1, call1
    stereo_tree = bool(getattr(SM, "STEREO", 0))
    if stereo_tree:
        from dnfw.sampler import stereo as ST
    n = 30000
    pairs = [((((k * 37) % 4001 - 2000) * 7) / 32768, (-(((k * 11) % 3001) - 1500) * 9) / 32768) for k in range(n)]
    left = [x for x, _ in pairs]
    mono, st = SM.FMT_I16, getattr(SM, "FMT_I16S", None)

    class Count:
        """the harness's memory, each access counted by region while ON"""

        def __init__(self, mem):
            self.mem, self.on, self.l2, self.ddr = mem, False, 0, 0
            self.get0, self.put0 = mem.get, mem.put
            mem.get, mem.put = self.get, self.put

        def see(self, x):
            x &= 0xFFFFFFFF
            if self.on:
                if x >= 0x80000000:
                    self.ddr += 1
                elif 0x20000000 <= x < 0x20200000:
                    self.l2 += 1

        def get(self, x):
            self.see(x)
            return self.get0(x)

        def put(self, x, v):
            self.see(x)
            return self.put0(x, v)

    def harness(samples, fmts, note=60.0, play=127, full=False):
        h = SL.Harness(0, samples=samples, rates=[1.0] * len(samples), fmts=fmts)
        h.stereo = stereo_tree                              # through stereo_voice, as that line's program does
        h.defaults()
        h.set(SM.PLAY_REC, play)
        at = (PM.FRAME + P.TEMPO_OFFSET) & ~3                # as the unit tests do: Harness.tempo() writes over the half-word
        h.mem.put(at, (h.mem.get(at) & 0xFFFF0000) | 120 * 120)     # beside it, and the note plays 60 semitones down
        if full:                                            # the four slots taken by other voices
            for s in range(ST.SLOTS):
                h.mem.put(ST.laddr(s, 0), 0x250020 + 0x14 * (8 + s))
                h.mem.put(ST.VOICE + 4 * s, 8 + s)
            h.mem.put(ST.ANY, ST.SLOTS)
        return h, Count(h.mem)

    def block(h, c, mtype, note, hit):
        s0 = h.steps
        c.l2 = c.ddr = 0
        # the harness writes the frame and clears the block around the voice through the same memory: counted apart
        if stereo_tree and hasattr(ST, "EXPECT"):            # trial X: perc_limit (PERC's entry) has said if the note is stereo
            q = dsl.Prog("run", mem=h.mem, fast=True)
            q.iconst(9, h.t)
            q.st(h.L.C["t"], 9)
            P.note_is_stereo(q, h.L)
            h.mem.put(ST.EXPECT + 4 * h.t, ST.EX_FIRST | 1 if hit and q.r[0] else 0)
        c.on = True
        h.block(mtype, note, hit)
        c.on = False
        ins = h.steps - s0
        return ins, c.l2, c.ddr, round(ins + 0.9 * (4 * c.l2 + 10 * c.ddr))

    def row(x):
        return f"{x[3]:8,} ({x[0]:6,} ins, {x[1]:5,} L2, {x[2]:4,} DDR)"
    out = {}
    print(f"tree {pathlib.Path(a.tree).name}; est cycles a block on the gate's clock")
    kinds = [("mono", left, mono, False)]
    if stereo_tree:
        kinds += [("stereo", pairs, st, False), ("stereo, no slot", pairs, st, True)]
    for name, note, play in (("ONESHOT", 60.0, 127), ("ONESHOT", 72.0, 127), ("ONESHOT", 67.0, 127), ("ONESHOT", 55.0, 40), ("REPITCH", 60.0, 127),
                             ("STRETCH", 60.0, 127), ("WERP", 60.0, 127), ("GRID", 60.0, 127)):
        res = {}
        for kind, smp, fmt, full in kinds:
            h, c = harness([smp], [fmt], note, play, full)
            r = [block(h, c, SM.TYPE_OF[name], note, b in (0, 12)) for b in range(16)]
            steady = sorted(r[4:11], key=lambda x: x[3])[3]
            res[kind] = {"first": r[0], "steady": steady, "again": r[12], "after": r[13]}
            print(f"  {name:8s} {note:.0f}/{play:3d} {kind:16s} first {row(r[0])}  steady {row(steady)}  struck again {row(r[12])}")
        out[f"{name} {note:.0f} {play}"] = res
    print("a sample lock on ONESHOT: the note at block 12 brings another sample while the last one rings")
    locks = [("mono to mono", (2, 3))]
    if stereo_tree:
        locks += [("mono to stereo", (2, 1)), ("stereo to mono", (1, 2)), ("stereo to stereo", (1, 4))]
    for label, order in locks:
        smps, fm = [pairs if stereo_tree else left, left, left[7:], pairs[5:] if stereo_tree else left[5:]], [st or mono, mono, mono, st or mono]
        h, c = harness(smps, fm)
        r = []
        for b in range(16):
            h.set(SM.SAMP_REC, order[0] if b < 12 else order[1])
            r.append(block(h, c, SM.TYPE_OF["ONESHOT"], 60.0, b in (0, 12)))
        print(f"  {label:17s} before {row(r[11])}  the note {row(r[12])}  after {row(r[13])}")
        out["lock: " + label] = {"before": r[11], "note": r[12], "after": r[13]}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
