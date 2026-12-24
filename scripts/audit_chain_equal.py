"""Stability audit pass 29: do sixteen struck stock voices come out of stock's chain as a unit's init would leave them?

`chain_init_repair` (dec01e15) copies voice 0's words of the chain's stages 1..3 to the other fifteen. Pass 29 compared the
repaired default snapshot with one built with AH's rule 1 at every site (DNFW_G12_WIDE=1), where stock's init loops step
right: stage 1's voice 0 (the copy's source) differs in 23 of its 24 words, stage 3 in 4 of 5, and the init's
out-of-range writes stay in stage 5 (voices 1, 3, 5, 7, 8, 9, 10) and 59 words around. This runs the same frames from a
snapshot (whichever the caller has put under the default name) and writes every track buffer after the chain, a block
each, to JSON, so the two starts can be compared under the same run-time rules.

    pypy scripts/audit_chain_equal.py OUT.json [--typ 1] [--blocks 12]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import fx, m1, m4                        # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=pathlib.Path)
    ap.add_argument("--typ", type=int, default=1)
    ap.add_argument("--blocks", type=int, default=12)
    ap.add_argument("--also", default="", help="BASE:STRIDE,...: tables whose voice 0 record is copied to the other 15 too")
    a = ap.parse_args()
    if a.also:
        old = R.chain_init_repair

        def wider(state):
            out = old(state)
            for spec in a.also.split(","):
                base, stride = (int(x, 16) for x in spec.split(":"))
                first = [R.m2.word(state, base + 4 * i) or 0 for i in range(stride // 4)]
                for v in range(1, 16):
                    for i, w in enumerate(first):
                        R.m2.poke(state, base + v * stride + 4 * i, w)
                out[spec] = 15
            print("repair:", out)
            return out
        R.chain_init_repair = wider
    image = R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip"
    digikit = R.ROOT.parent / "digikit-wt-sharcemu"
    dk = m1.Digikit(digikit)
    fx.bind(str(digikit / "tools"))
    m4.IMAGE = image
    stock = m1.dn2_section7(image)
    sound, machines = m4.init_sound(image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    others = {t: a.typ for t in range(1, 16)}

    def fr(b):
        f = R.base_frame(sound, machines, t0=a.typ, others=others, trigger=(b == 1), trigger_others=True)
        if a.typ != 1:
            for t in range(16):
                f.sound(t, machines.get(a.typ, {}))
        return f.to_bytes()
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        r = R.run_blocks(R.init_on(snap, mach, R.Image(dk, stock)), fr, a.blocks)
    a.out.write_text(json.dumps({"snap": snap.name, "ok": r["ok"], "buffers": r["buffers"]}))
    for b, bl in enumerate(r["buffers"]):
        print(b, " ".join(f"{max((abs(x) for x in bl[t] if x == x), default=0.0):.3g}" for t in range(16)))


if __name__ == "__main__":
    main()
