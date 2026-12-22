"""Stability audit pass 21 (F57): which track buffers carry anything after stock's per-track chain, in the SHARC runner.

Stock WaveTone (or --typ) on tracks 0..13 of the init sound, every track struck on block 1, the other tracks MIDI: each
track buffer's peak at the end of the per-block call (after the whole chain, what `run_blocks` records as `buffers` and
`buffer_bits`, what PERC's entry reads for the quiet count and what F48's park reads). Run on the stock image (no code
of ours) and, with --m5, on the mod's image too.

    cd <worktree> && ../pypy-venv/bin/python scripts/audit_chain_tracks.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu [--blocks 6] [--typ 1] [--m5]

Pass 21 on the bench's engine-init snapshot: only tracks 0, 4, 8 and 12 carry anything; the other ten are exactly 0.0
on every block, on both images. With trial AD's first part (sw 0x1c8cb8) and the snapshot rebuilt under it: tracks 0, 2,
4 .. 12. With both parts (`docs/qa/data/f57-trial-AD.patch`): every track, 0 .. 13.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m4                   # noqa: E402


def db(x: float) -> str:
    return f"{20 * math.log10(x):6.1f}" if x > 0 else "  -inf"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--typ", type=int, default=1, help="the stock machine type on every track (1: WaveTone)")
    ap.add_argument("--tracks", type=int, default=14)
    ap.add_argument("--m5", action="store_true", help="also run the mod's image on the same frames")
    ap.add_argument("--route", action="store_true", help="pass 25: each track to its own slot (frame 0xa5a + 2t = t, as the ColdFire sends)")
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    others = {t: a.typ for t in range(1, a.tracks)}

    def fr(b):
        f = R.base_frame(sound, machines, t0=a.typ, others=others, trigger=(b == 1), trigger_others=True)
        if a.route:
            for t in range(16):
                f.put(0xA5A + 2 * t, t)
        return f.to_bytes()
    images = [("stock image", R.Image(dk, stock))] + ([("mod image", R.Image(dk, dsp.section7(stock)))] if a.m5 else [])
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        for name, img in images:
            r = R.run_blocks(R.init_on(snap, mach, img), fr, a.blocks)
            print(f"== {name}: type {a.typ} on tracks 0..{a.tracks - 1}, all struck on block 1 (ok {r['ok']})")
            live = set()
            for b, bl in enumerate(r["buffers"]):
                pk = [max((abs(x) for x in bl[t] if x == x), default=0.0) for t in range(a.tracks)]
                live |= {t for t, x in enumerate(pk) if x > 0}
                print(f"  block {b}: " + " ".join(f"t{t}:{db(x)}" for t, x in enumerate(pk)))
            print(f"  tracks with anything after the chain: {sorted(live)}; silent: "
                  f"{sorted(set(range(a.tracks)) - live)}")


if __name__ == "__main__":
    main()
