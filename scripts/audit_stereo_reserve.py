"""Audit, pass 13 (host only): does v1.09's guard leave room for stereo sample voices?

    python scripts/audit_stereo_reserve.py --tree TREE_WITH_V1.09_GUARD --costs cost_stereo.json [cost_stereoU.json ...]

The time held back (RESERVE, LIMIT_PERC) is the guard's own code, perc_limit, run on the host model. Admission is
guard.around's rule for a sample voice, written out: it runs if elapsed + max(last cost x 1.5, floor) fits LIMIT; left
out, its cost word eases by a quarter and it takes a strike, and a second strike in 64 blocks ends it; a note left out on
its own block is lost (the frame's trigger comes once). Costs are audit_stereo_cost.py's, on the gate's clock. PERC is N
voices of 20,000 (TRX-CH), each admitted at x 1.25 against LIMIT_PERC. Two windows: the runner's (LIMIT 197,000, our entry
at 18,000) and the one worked out for a unit (about 164,000 cycles). A block past LIMIT by more than 83,333 runs over
the frame if stock's tail is at its peak.

--proposal: the reserve and the floor by format (the numbers a stereo voice really costs), to compare.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
EIGHTH = 666_667 // 8


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--costs", nargs="+", required=True)
    ap.add_argument("--blocks", type=int, default=64)
    ap.add_argument("--proposal", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.perc import guard as G
    from dnfw.perc.dsl import Mem, Prog
    from dnfw.sampler import machines as SM
    from dnfw.sampler.program import V
    from dnfw.waverider import dsp
    ONE = SM.TYPE_OF["ONESHOT"]
    TRIG = 0x2DE0F0

    def reserve(on, cost, trig, struck, block, limit):
        """the guard's own perc_limit on these words -> (RESERVE, LIMIT_PERC, STRUCK)"""
        mem = Mem()
        mem.put(G.LIMIT, limit)
        mem.put(G.STRUCK, struck)
        mem.put(G.BLOCKS, block)
        mem.put(TRIG, trig << 16)
        for t in range(16):
            mem.put(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * V["on"], int(on[t]))
            mem.put(G.COST_SMP + 4 * t, cost[t])
        p = Prog("run", mem=mem, fast=True)

        def kind(p, d, k2):
            p.setR(d, ONE if p.r[k2] // 2 < 8 else 0)
        G.perc_limit(p, [ONE], dsp.SMP_STATE_DM, dsp.SMP_STATE_STRIDE, V["on"], TRIG, kind)
        return mem.get(G.RESERVE), mem.get(G.LIMIT_PERC), mem.get(G.STRUCK)

    for cf in a.costs:
        C = json.loads(pathlib.Path(cf).read_text())
        one, lock = C["ONESHOT 67 127"], C["lock: mono to stereo"]
        est = lambda r: r[3]                                           # noqa: E731
        M, ST1, STS, STA = est(one["mono"]["steady"]), est(one["stereo"]["first"]), est(one["stereo"]["steady"]), est(one["stereo"]["again"])
        LOCK = est(lock["note"])
        print(f"\n== {pathlib.Path(cf).stem}: mono {M:,} steady; stereo {ST1:,} first, {STS:,} steady, {STA:,} struck again; mono to stereo {LOCK:,}"
              + ("  (with the proposal's reserve)" if a.proposal else ""))
        for wname, limit, entry in (("runner", 197_000, 18_000), ("unit", 182_000, 18_000)):
            for scene, n, perc in (("ring", 2, 4), ("ring", 3, 0), ("ring", 3, 4), ("ring", 4, 0), ("ring", 4, 4),
                                   ("chord", 2, 4), ("chord", 3, 0), ("chord", 4, 0), ("lock", 1, 8), ("lock", 2, 8)):
                # ring: N stereo voices, one struck every 8 blocks, then left ringing; chord: all struck at once, every 24
                # blocks; lock: N tracks whose mono sample rings when a note brings a stereo one (and back), every 12 blocks
                on, cost, kind = [False] * 16, [1600] * 16, ["mono"] * 16
                struck, worst, lost, ended, notes, perc_out, pmin = 0, (-10 ** 9, 0), 0, 0, 0, 0, perc
                for b in range(1, a.blocks):
                    trig, want = 0, {}
                    for t in range(n):
                        hit = b == 1 + 8 * t if scene == "ring" else b % 24 == 1 if scene == "chord" else b % 12 == 1
                        if hit:
                            trig |= 1 << t
                            want[t] = "mono" if scene == "lock" and (b // 12) % 2 == 0 else "stereo"
                    notes += len(want)
                    res, lp, struck = reserve(on, cost, trig, struck, b, limit)
                    if a.proposal:
                        res = 0
                        for t in range(n):
                            if t in want:
                                res += (LOCK if want[t] == "stereo" and on[t] and kind[t] == "mono" else STA if on[t] and "stereo" in (kind[t], want[t]) else
                                        ST1 if want[t] == "stereo" else 2 * M)
                            elif on[t]:
                                res += STS if kind[t] == "stereo" else M
                        lp = limit - min(res, limit * 3 // 4)
                    now = entry
                    ran = 0
                    for _ in range(perc):
                        if now + 25_000 <= lp:
                            now += 20_000
                            ran += 1
                        else:
                            now += 400
                    perc_out += perc - ran
                    for t in range(n):
                        hit = t in want
                        if not hit and not on[t]:
                            now += 1600
                            cost[t] = 1600
                            continue
                        true = ((LOCK if want[t] == "stereo" and kind[t] == "mono" else STA if want[t] == "stereo" else M * 2) if on[t] else
                                (ST1 if want[t] == "stereo" else M)) if hit else STS if kind[t] == "stereo" else M
                        exp = max(cost[t] * 3 // 2, G.SMP_FLOOR if hit else G.SMP_IDLE_FLOOR)
                        if a.proposal:
                            exp = true                                 # the format known, and no margin on a steady voice
                        if now + exp > limit:
                            cost[t] -= cost[t] // 4
                            now += 400
                            lost += hit
                            if struck >> t & 1:
                                ended += on[t]
                                on[t] = False
                            struck |= 1 << t
                            continue
                        now += true
                        cost[t] = true
                        if hit:
                            on[t], kind[t] = True, want[t]
                    worst = max(worst, (now - limit, b))
                left = sum(on[:n])
                flag = "  OVER THE FRAME with the tail at its peak" if worst[0] > EIGHTH else ""
                print(f"  {wname:6s} {scene:5s} {n} stereo, {perc} PERC: notes lost {lost:2d} of {notes:2d}, voices ended {ended:2d}, sounding at the end {left}; "
                      f"PERC left out {100 * perc_out // max(1, perc * (a.blocks - 1)):3d} %; worst past LIMIT {worst[0]:8,}{flag}")


if __name__ == "__main__":
    main()
