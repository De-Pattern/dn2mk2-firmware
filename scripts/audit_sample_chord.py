"""Audit, pass 13 (host only): N mono sample tracks struck on the same block, again and again: whose note is lost?

    python scripts/audit_sample_chord.py --tree TREE [--costs cost_v109.json]

As audit_stereo_reserve.py: RESERVE and LIMIT_PERC from the guard's own perc_limit on the host model, admission by
guard.around's rule for a sample voice, costs on the gate's clock. A voice struck while its last note rings renders both for
that block (the DT2's retrigger: the old note fades out, the new one starts). A note left out on its own block is
lost: voice() reads the frame's trigger word, which has the bit for one block, and samples are never owed a note (audit
F21 gave that to PERC and the Monomachine). The old note goes on after a block of silence.

Each row: notes lost at each of the four strikes, by the number of tracks; "ended N" a ringing note stopped by the guard.
ONE VOICE A TRACK is SLICE since v0.78, and any track whose VOICES is set to 1; A FRESH VOICE EACH NOTE is dynamic
allocation with voices to spare (the old one goes on rendering in its slot until its sample ends or the guard ends it).

--owed: the same with the note kept for the next block, as PERC's are.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--costs", required=True)
    ap.add_argument("--owed", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.perc import guard as G
    from dnfw.perc.dsl import Mem, Prog
    from dnfw.sampler import machines as SM
    from dnfw.sampler.program import V
    from dnfw.waverider import dsp
    ONE, TRIG = SM.TYPE_OF["ONESHOT"], 0x2DE0F0
    C = json.loads(pathlib.Path(a.costs).read_text())

    def reserve(on, cost, trig, struck, block, limit):
        mem = Mem()
        for at, v in ((G.LIMIT, limit), (G.STRUCK, struck), (G.BLOCKS, block), (TRIG, trig << 16)):
            mem.put(at, v)
        for t in range(16):
            mem.put(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * V["on"], int(on[t]))
            mem.put(G.COST_SMP + 4 * t, cost[t])
        p = Prog("run", mem=mem, fast=True)
        G.perc_limit(p, [ONE], dsp.SMP_STATE_DM, dsp.SMP_STATE_STRIDE, V["on"], TRIG, lambda p, d, k2: p.setR(d, ONE))
        return mem.get(G.RESERVE), mem.get(G.LIMIT_PERC), mem.get(G.STRUCK)
    def play(n, r, limit, perc, rotate):
        """N tracks struck on blocks 1, 25, 49, 73 -> (notes lost at each strike, the latest an owed note came, ringing voices
        ended that were a track's newest). ROTATE: each track has two voices and a note takes the one it did not use last
        (dynamic allocation with room); else one voice a track"""
        first, steady, again = (r[k][3] for k in ("first", "steady", "again"))
        on, cost, struck, owed, late = [False] * 16, [1600] * 16, 0, {}, 0
        born, lost, ended = [0] * 16, [], 0
        for b in range(1, 97):
            new = {t + (8 * (b // 24 % 2) if rotate else 0) for t in range(n)} if b % 24 == 1 else set()
            hits = new | set(owed)
            owed_now, owed = owed, {}
            res, lp, struck = reserve(on, cost, sum(1 << t for t in hits), struck, b, limit)
            now = 18_000
            for _ in range(perc):                           # TRX-CH, 20,000 each, admitted at x 1.25
                now += 20_000 if now + 25_000 <= lp else 400
            now += 16 * 100
            for t in hits:
                born[t] = b
            for t in sorted(range(16), key=lambda t: (-born[t], t)):        # the newest first (perc.program.order_slot)
                hit = t in hits
                if not hit and not on[t]:
                    if t < n:
                        now, cost[t] = now + 1600, 1600
                    continue
                true = (again if on[t] else first) if hit else steady
                if now + max(cost[t] * 3 // 2, G.SMP_FLOOR if hit else G.SMP_IDLE_FLOOR) > limit:
                    cost[t] -= cost[t] // 4
                    now += 400
                    if hit:
                        age = owed_now.get(t, 0) + 1
                        if a.owed and age <= G.OWED_LIFE:
                            owed[t] = age
                            late = max(late, age)
                        else:
                            lost.append(b)
                    if struck >> t & 1:
                        newest = not rotate or born[t] > born[(t + 8) % 16]
                        ended += on[t] and newest
                        on[t] = False
                    struck |= 1 << t
                    continue
                now, cost[t] = now + true, true
                on[t] = on[t] or hit
        return [sum(b <= x < b + 24 for x in lost) for b in (1, 25, 49, 73)], late, ended
    for pitch, key in (("off the fast reader", "ONESHOT 67 127"), ("on the fast reader", "ONESHOT 60 127")):
        r = C[key]["mono"]
        print(f"\n{pitch}: first {r['first'][3]:,}, steady {r['steady'][3]:,}, struck again while ringing {r['again'][3]:,}")
        for how, rotate in (("one voice a track", False), ("a fresh voice each note", True)):
            for perc in (0, 4):
                for wname, limit in (("runner", 197_000), ("unit", 182_000)):
                    cells = []
                    for n in range(4, 9 if rotate else 13):
                        per, late, ended = play(n, r, limit, perc, rotate)
                        cells.append(f"{n}: {'/'.join(map(str, per))}" + (f" late {late}" if late else "") + (f" ended {ended}" if ended else ""))
                    print(f"  {how:24s} {perc} PERC {wname:6s} " + "; ".join(cells))


if __name__ == "__main__":
    main()
