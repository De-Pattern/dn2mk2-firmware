"""v1.21: the P-I drums' faster loops (FAST, core.RES4) and the TRX filters' (trx2.MOVES) against the code before, in the model: the same inputs, hits and
blocks on both, every output word and every state word compared. Needs the owner's Machinedrum OS (dnfw.md.rom), as test_md.
Usage: PYTHONPATH=src python3 scripts/pi_exact.py [cases] [machine...]. --break: one coefficient's sign turned, which must be seen."""
import random
import sys

sys.path[:0] = ["src"]
from dnfw.md import bench as B, core as K, machines as MM, pi_bd, pi_sd, trx2  # noqa: E402

cases = next((int(a) for a in sys.argv[1:] if a.isdigit()), 12)
brk = "--break" in sys.argv
bad = 0
NAMES = [a for a in sys.argv[1:] if a in MM.NAMES] or ["PI-SD", "PI-RS", "PI-MT", "PI-BD", "TRX-CY", "TRX-SD", "TRX-MA", "TRX-S2", "TRX-CH", "TRX-OH"]
for name in NAMES:
    M = MM.MACHINES[MM.NAMES.index(name)]
    steps = {True: 0, False: 0}
    peak = {True: 0, False: 0}
    words = diff = 0
    for c in range(cases):
        rnd = random.Random(1000 + c)
        ev, blocks = {}, 260                                  # 8,320 samples: each 512-sample line wraps sixteen times
        for b in range(blocks):
            if b == 0 or rnd.random() < .04:
                ev[b] = ([rnd.choice((0, 16383, rnd.randrange(16384))) for _ in range(8)], b == 0 or rnd.random() < .7)
        out = {}
        for fast in (True, False):
            pi_sd.FAST = K.RES4 = pi_bd.FAST = trx2.MOVES = fast
            b = B.Bench(M)
            rows = []
            for k in range(blocks):
                if k in ev:
                    x = b.block(*ev[k])
                else:
                    x = b.block()
                if brk and fast and k == 100:
                    x = [-v for v in x]
                st = [b.mem.get(b.L.state + 4 * (K.S0 + q)) for q in range(57)]
                rows.append(([v for v in x], st))
                steps[fast] += b.steps
                peak[fast] = max(peak[fast], b.steps)
            out[fast] = rows
        for (x, sx), (y, sy) in zip(out[True], out[False]):
            words += len(x) + len(sx)
            diff += sum(p != q for p, q in zip(x, y)) + sum(p != q for p, q in zip(sx, sy))
    n = cases * blocks
    print(f"{name}: {words:,} words compared, {diff} differ; instructions a block {steps[False] / n:,.0f} -> {steps[True] / n:,.0f} "
          f"(most {peak[False]:,} -> {peak[True]:,})")
    bad += diff
print("IDENTICAL" if not bad else "DIFFERENT")
sys.exit(1 if bad else 0)
