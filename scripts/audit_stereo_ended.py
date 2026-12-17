"""Audit, pass 14 (host only), F46: what a sample voice costs a block while it rings, and after its sample has ended by itself.

    python scripts/audit_stereo_ended.py --tree TREE        (a tree of the stereo line)

est cycles on the gate's clock: instructions + 0.9 x (4 x L2 + 10 x DDR accesses), jumps left out, as audit_stereo_cost.py
counts without its jumps. A one-shot of 900 frames at 0.91 of its rate, off the fast reader.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import sys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    a = ap.parse_args()
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.sampler import live as SL
    from dnfw.sampler import machines as SM
    from dnfw.sampler import program as P
    for stereo in (False, True):
        left = [0.5 * math.sin(k / 9) for k in range(900)]
        h = SL.Harness(0, samples=[[(x, -x) for x in left] if stereo else left], rates=[0.91],
                       fmts=[SM.FMT_I16S if stereo else SM.FMT_I16])
        h.stereo, h.t = True, 0
        h.defaults()
        h.set(SM.SAMP_REC, 1)
        h.set(SM.PLAY_REC, 0)                                 # one shot
        on, seen, get, put = h.L.state + 4 * P.V["on"], [0, 0], h.mem.get, h.mem.put

        def see(x):
            x &= 0xFFFFFFFF
            seen[0] += 0x20000000 <= x < 0x20200000
            seen[1] += x >= 0x80000000
        h.mem.get = lambda x: (see(x), get(x))[1]
        h.mem.put = lambda x, v: (see(x), put(x, v))[1]
        rows = []
        for b in range(40):
            s0, seen[:] = h.steps, [0, 0]
            h.block(SM.TYPE_OF["ONESHOT"], 60.0, b == 0)
            rows.append((round(h.steps - s0 + 0.9 * (4 * seen[0] + 10 * seen[1])), get(on)))
        assert rows[5][1] and not rows[-1][1]
        print(f"{pathlib.Path(a.tree).name}: {'stereo' if stereo else 'mono  '} ringing {rows[5][0]:6,}, ended {rows[-1][0]:6,} a block")


if __name__ == "__main__":
    main()
