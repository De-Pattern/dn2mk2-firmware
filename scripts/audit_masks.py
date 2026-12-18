"""Stability audit pass 18 (F48 trial): what each of the frame's trigger masks 34/36/38/40 does to a stock voice (FM TONE,
default sound, short release): a note with the ON masks at block 1, then the OFF masks at block OFF; per block peak after the amp."""
from __future__ import annotations
import argparse, pathlib, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m4                   # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--cases", default="34,38/36,40 34,38/36 34,38/40 34,38/- 34/36,40 38/36,40")
    ap.add_argument("--typ", type=int, default=0)
    ap.add_argument("--blocks", type=int, default=20)
    ap.add_argument("--off", type=int, default=5)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit); fx.bind(str(a.digikit / "tools")); m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image); sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock)); R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        for case in a.cases.split():
            on, off = case.split("/")
            on = tuple(int(x) for x in on.split(",")) if on != "-" else ()
            off = tuple(int(x) for x in off.split(",")) if off != "-" else ()
            def fb(b):
                f = R.base_frame(sound, machines, t0=a.typ, trigger=False)
                f.sound(0, machines.get(a.typ, {}))
                f.param(0, 85, 2 << 8)
                if b == 1 and on:
                    f.trigger(0, masks=on)
                elif b == a.off and off:
                    f.trigger(0, masks=off)
                return f.to_bytes()
            got = m4.run_blocks(init, a.blocks, fb)["amp_out"]
            pk = [max((abs(x) for x in got[32 * b:32 * b + 32]), default=0.0) for b in range(a.blocks)]
            print(f"on {on} off@{a.off} {off}: " + " ".join(f"{p:.1e}" for p in pk), flush=True)

if __name__ == "__main__":
    main()
