"""Stability audit pass 26: how many tracks reach stock's amp stage in the SHARC runner when N tracks are struck at once.

The build session's hand-run `frame` check (2026-12-22) found that with 16 tracks struck the amp's input is 0 on most
tracks, untouched stock too, and called it a limit of the runner. This asks whether it is F57 (stock's chain reaching only
tracks 0, 4, 8 and 12 in the runner, trial AD) and F58 (tracks 7..15 reading another track's record, trial AH), by
running the same frames on a tree with and without those trials.

Each track gets one stock machine (--typ, 1 = WaveTone) or our PERC (--typ 5), tracks 0..N-1 struck on block 1;
--route sends each slot k to track k (frame word 0xa5a + 2k = k), as the ColdFire's frame does once voices are spread.
Per track: the peak after the machines (the type-5 loop's resume), at the amp stage's input (R12 = the track's buffer at
m3.AMP_STAGE) and at the end of the per-block call.

    cd <worktree> && ../pypy-venv/bin/python scripts/audit_amp16.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu [--tracks 16] [--typ 1] [--route] [--m5] [--blocks 8]
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R                                   # noqa: E402
import sharc_waverider_m3 as m3                                  # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4, V            # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=8)
    ap.add_argument("--typ", type=int, default=1)
    ap.add_argument("--tracks", type=int, default=16, help="tracks 0..N-1 carry the machine and are struck")
    ap.add_argument("--route", action="store_true")
    ap.add_argument("--m5", action="store_true", help="the mod's image (else stock's)")
    ap.add_argument("--warm", action="store_true", help="the warm init (tables whole), as the frame step now runs")
    ap.add_argument("--json", type=pathlib.Path)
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
            for k in range(16):
                f.put(0xA5A + 2 * k, k)
        return f.to_bytes()

    img = R.Image(dk, dsp.section7(stock) if a.m5 else stock)
    pin = collections.defaultdict(float)

    def amp(r):
        bufs = [m2.word(r.state, V.TRACK_BUFFERS + 4 * t) for t in range(16)]
        x = m2.word_reg(r, "R12")
        if x in bufs:
            t = bufs.index(x)
            pin[t] = max(pin[t], max(abs(v) for v in m2.floats(r.state, x, 32)))

    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=a.warm)
        run = R.run_blocks(init, fr, a.blocks, extra_hooks={m3.AMP_STAGE: amp})
    pk = lambda v: max((abs(x) for x in v), default=0.0)        # noqa: E731
    if not run["ok"]:
        print("run failed:", run.get("halt"))
        raise SystemExit(1)
    mach_pk = [round(max(pk(run["machine"][b][t]) for b in range(a.blocks)), 4) for t in range(16)]
    amp_pk = [round(pin[t], 4) for t in range(16)]
    end_pk = [round(max(pk(run["buffers"][b][t]) for b in range(a.blocks)), 4) for t in range(16)]
    res = {"image": "mod" if a.m5 else "stock", "typ": a.typ, "tracks": a.tracks, "route": a.route, "warm": a.warm,
           "after_machines": mach_pk, "amp_in": amp_pk, "end_of_chain": end_pk,
           "tracks_reaching": {"machines": [t for t in range(a.tracks) if mach_pk[t] > 1e-4],
                               "amp": [t for t in range(a.tracks) if amp_pk[t] > 1e-4],
                               "end": [t for t in range(a.tracks) if end_pk[t] > 1e-4]}}
    print(json.dumps(res))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
