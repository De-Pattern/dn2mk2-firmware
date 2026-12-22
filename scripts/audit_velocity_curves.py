"""Stability audit pass 25: the five velocity curves header word 84 + 2t picks (the track's VELOCITY TO VOL).

The ColdFire sends `sound + 0xE0` (SETUP > TRACK, VELOCITY TO VOL: OFF, LOG, LIN, EXP, EXP 2) at frame header
`84 + 2t`; the DSP clamps it to 0..4 at sw 0x1c294c and reads one of five 128-float records, 512 bytes apart, at
0x8045a6c8. This prints each record at a few velocities, read from the runner's engine-init state.

    cd <worktree> && ../pypy-venv/bin/python scripts/audit_velocity_curves.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu

Pass 25 (v1.16's tree): 0 is 1.0 everywhere; 2 is v / 127; at velocity 100 the five give 0, -0.12, -2.08, -9.10 and
-8.57 dB. EXP's -9.10 dB is exactly F61's drop for WaveTone with the ColdFire's header words (-28.1 against -19.0).
"""
from __future__ import annotations

import argparse
import math
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1                       # noqa: E402

BASE, STRIDE, N = 0x8045A6C8, 512, 128
NAMES = ("OFF", "LOG", "LIN", "EXP", "EXP 2")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    a = ap.parse_args()
    fx.bind(str(a.digikit.resolve() / "tools"))
    dk = m1.Digikit(a.digikit.resolve())
    stock = m1.dn2_section7(a.image)
    img = R.Image(dk, dsp.section7(stock))
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        st = R.init_on(snap, mach, img).state

    def f(addr):
        v = R.m2.word(st, addr) or 0
        return struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
    for r, name in enumerate(NAMES):
        c = [f(BASE + STRIDE * r + 4 * k) for k in range(N)]
        mono = all(c[k] <= c[k + 1] for k in range(N - 1))
        at = {v: round(c[v], 5) for v in (0, 1, 16, 32, 64, 96, 100, 127)}
        db = 20 * math.log10(c[100]) if c[100] > 0 else float("-inf")
        print(f"{r} {name:5s} monotonic {mono}  {at}  velocity 100: {db:.2f} dB")


if __name__ == "__main__":
    main()
