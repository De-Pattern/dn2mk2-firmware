"""v1.21: FM+'s faster loops (dnfw.mnm.fm.FAST) against the ones before, in the model, over the golden cases' notes and
increments, and each once more with its knobs changed at random mid-note: every output word compared. Usage: fm_exact.py
[cases] [--break] (a word changed, which must be seen)."""
import random
import struct
import sys

sys.path[:0] = ["src"]
from dnfw.mnm import bench as B, fm                              # noqa: E402

n = next((int(a) for a in sys.argv[1:] if a.isdigit()), 99)
bad = 0
for name, M in (("FMSTAT", fm.Stat), ("FMPAR", fm.Par), ("FMDYN", fm.Dyn)):
    words = diff = blocks = 0
    steps = {False: 0, True: 0}
    for c in B.golden(name)["cases"][:n]:
        rnd = random.Random(c["name"])
        for turn in (0, 1):
            ev = {e[0]: list(e) for e in c["events"]}
            if turn:
                for blk in sorted(rnd.sample(range(1, c["nblocks"]), 4)):
                    ev[blk] = [blk, [rnd.randrange(128) for _ in range(8)], None, rnd.random() < .3]
            out = {}
            for fast in (False, True):
                fm.FAST = fast
                b, o = B.Bench(M), []
                for k in range(c["nblocks"]):
                    a = (ev[k][1], ev[k][3]) if k in ev else ()
                    o += b.block(c["A"][k], c["F"][k], *a)
                    steps[fast] += b.steps
                out[fast] = o
            if "--break" in sys.argv:
                out[True][5] += 1e-6
            blocks += c["nblocks"]
            words += len(out[True])
            diff += sum(struct.pack("<f", x) != struct.pack("<f", y) for x, y in zip(out[False], out[True]))
    print(f"{name}: {words:,} words, {diff} differ; instructions a half block {steps[False] // blocks:,} -> {steps[True] // blocks:,}", flush=True)
    bad += diff
print("IDENTICAL" if not bad else "DIFFERENT")
sys.exit(1 if bad else 0)
