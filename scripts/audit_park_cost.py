"""Stability audit pass 29: park.asm's own instructions a block (v1.17's loop), the time it adds between stock's choice of
the receive page (sw 0x1ca020) and stock's copy of it (in sw 0x1c2712), with sixteen FM TONE voices: all struck on block 1,
released on block 5 (release knob 2), then quiet, so every voice is read while it may park, then parked.

    pypy scripts/audit_park_cost.py [--blocks 30] [--still-at 6]
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4               # noqa: E402

S = dsp.PARK_STATE_L2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", type=int, default=30)
    ap.add_argument("--still-at", type=int, default=-1, help="(pass 31) at this block every voice's page counts as still for "
                    "PARK_STILL blocks, so the sixteen are read and parked within the run")
    a = ap.parse_args()
    image = R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip"
    digikit = R.ROOT.parent / "digikit-wt-sharcemu"
    dk = m1.Digikit(digikit)
    fx.bind(str(digikit / "tools"))
    m4.IMAGE = image
    stock = m1.dn2_section7(image)
    sound, machines = m4.init_sound(image)
    R.OUT.mkdir(parents=True, exist_ok=True)

    def fb(b):
        f = R.base_frame(sound, machines, t0=0, others={t: 0 for t in range(1, 16)}, trigger=False)
        for t in range(16):
            f.sound(t, machines.get(0, {}))
            f.param(t, 85, 2 << 8)
            if b == 1:
                f.trigger(t, masks=(34, 38))
            elif b == 5:
                f.trigger(t, masks=(36, 40))
        return f.to_bytes()
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        state = R.init_on(snap, mach, R.Image(dk, dsp.section7(stock)), warm=True)
        i7 = m2.word_reg(state, "I7")
        m4.PARK = True
        worst = 0
        for b in range(a.blocks):
            m4.PARK_LAST.clear()
            if b == a.still_at:
                for t in range(16):
                    m2.poke(state.state, S + 0x2C0 + 4 * t, 0)      # STILL (since F70)
            r = m4.unpack_call(state, fb(b), i7=i7)
            n = m4.PARK_LAST.get("instructions", 0)
            res = fx.run(r, 8_000_000, m4.fixups())
            if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
                raise SystemExit(f"block {b}: {res[0]}")
            mask = m2.word(r.state, S + 8) or 0
            worst = max(worst, n)
            print(f"block {b}: park.asm {n} instructions; parked {bin(mask).count('1')} voices; the block {res[2]}", flush=True)
            state = r
        print(f"worst park.asm block: {worst} instructions")


if __name__ == "__main__":
    main()
