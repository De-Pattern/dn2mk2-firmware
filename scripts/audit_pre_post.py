"""pass 22 probe: each track's peak before the chain (after the machines, r['machine']) and after it (r['buffers'])."""
from __future__ import annotations
import argparse, math, pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import dsp, fx, m1, m4

def db(x):
    return f"{20 * math.log10(x):6.1f}" if x > 0 else "  -inf"

ap = argparse.ArgumentParser()
ap.add_argument("--image", type=pathlib.Path, required=True)
ap.add_argument("--digikit", type=pathlib.Path, required=True)
ap.add_argument("--blocks", type=int, default=5)
ap.add_argument("--typ", type=int, default=1)
ap.add_argument("--tracks", type=int, default=14)
a = ap.parse_args()
dk = m1.Digikit(a.digikit); fx.bind(str(a.digikit / "tools")); m4.IMAGE = a.image
stock = m1.dn2_section7(a.image)
sound, machines = m4.init_sound(a.image)
others = {t: a.typ for t in range(1, a.tracks)}
def fr(b):
    return R.base_frame(sound, machines, t0=a.typ, others=others, trigger=(b == 1), trigger_others=True).to_bytes()
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
    r = R.run_blocks(R.init_on(snap, mach, R.Image(dk, stock)), fr, a.blocks)
    for key in ("machine", "buffers"):
        print(f"== typ {a.typ}: {key}")
        for b, bl in enumerate(r[key]):
            pk = [max((abs(x) for x in bl[t] if x == x), default=0.0) for t in range(a.tracks)]
            nan = [sum(1 for x in bl[t] if x != x) for t in range(a.tracks)]
            print(f"  b{b}: " + " ".join(db(x) + ("n" if n else " ") for x, n in zip(pk, nan)))
