"""Stability audit pass 23: which header words of the ColdFire's own frame the runner's test frames leave out, and what
the stock machines do with them.

The ColdFire emulator's frame around a key on track 1 (emu_waverider_menu.py `frame:`) differs from
dnfw.waverider.frame.init_frame in its header:

    offset 0          3
    offset 52 + 2 t   the note's velocity (0x6400 = 100); init_frame: 0
    offset 84 + 2 t   3; init_frame: 0
    offset 212, 216   0xffff, 0x25f8
    note on           masks 34 and 38 only; init_frame sets 36 and 40 too, which the ColdFire sets at the RELEASE

Each stock machine on tracks 0..13, struck on block 1, with none, one or all of these: each track buffer's peak where
stock's renders have written it and at the end of the block.

    ../pypy-venv/bin/python scripts/audit_frame_header.py --image ../Digitone_II_OS1.11.syx \\
        --digikit ../digikit-wt-sharcemu [--typ 0,2,3] [--set none,vel,on,all] [--blocks 6] [--release 4]
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import FR, dsp, fx, m1, m4               # noqa: E402
from audit_chain_tracks import db                                # noqa: E402

VEL, V84 = 52, 84


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--typ", default="0,1,2,3")
    ap.add_argument("--set", default="none,vel,all")
    ap.add_argument("--release", type=int, default=0, help="with 'on' or 'all': the block the notes are released on")
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    img = R.Image(dk, stock)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        for typ in (int(x) for x in a.typ.split(",")):
            for name in a.set.split(","):
                def fr(b, typ=typ, name=name):
                    f = R.base_frame(sound, machines, t0=typ, others={t: typ for t in range(1, 14)})
                    if typ != 1:                         # track 0 on its own machine's defaults, not WaveTone's
                        f.sound(0, machines.get(typ, {}))
                    on = name in ("on", "all")
                    for t in range(14):
                        if b == 1:
                            f.trigger(t, (34, 38) if on else FR.TRIG_MASKS)
                        if on and a.release and b == a.release:
                            f.trigger(t, (36, 40))
                        if name in ("vel", "all"):
                            f.put(VEL + 2 * t, 0x6400)
                        if name in ("v84", "all"):
                            f.put(V84 + 2 * t, 3)
                    if name == "all":
                        f.put(0, 3), f.put(212, 0xFFFF), f.put(216, 0x25F8)
                    return f.to_bytes()
                r = R.run_blocks(R.init_on(snap, mach, img), fr, a.blocks)
                print(f"== type {typ}, header words: {name} (ok {r['ok']})" + ("" if r["ok"] else f" halted at block {r.get('blocks')}: {str(r.get('halt'))[:300]}"))
                for b, bl in enumerate(r["buffers"]):
                    nan = sum(x != x for t in range(14) for x in bl[t])
                    print(f"  block {b}: " + " ".join(f"{db(max((abs(x) for x in bl[t] if x == x), default=0.0)).strip()}" for t in range(14)) + (f"  NaN {nan}" if nan else ""), flush=True)


if __name__ == "__main__":
    main()
