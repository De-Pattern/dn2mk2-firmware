"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 15): what a stock voice's next note loses if the voice is parked, given a
machine type no engine renders, while it is silent (the proposal beside F48).

Voice 1 plays a stock machine's default sound with a short release: a note at block 1, its gate off at block OFF, the next
note at block SECOND. Kept: the type stays. Parked: type 4 (no engine) from block PARK to the block before the next note.
Other: another stock machine there, as when stock itself hands the voice to another track and back. The voice's block after
the amp is compared from the second note on. (Main's runner: the stereo line's corrected one does not play stock's engines,
F49.)

    pypy scripts/audit_park.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--types 0,1] [--modes kept,parked,other]
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import FR, dsp, fx, m1, m2, m4           # noqa: E402

NAMES = ("FM TONE", "WAVETONE", "FM DRUM", "SWARMER")


def frames(sound, machines, a, typ, mode):
    def fb(b):
        gap = a.park <= b < a.second
        now = typ if not gap or mode == "kept" else 4 if mode == "parked" else (typ + 1) % 4
        f = R.base_frame(sound, machines, t0=now, trigger=False)
        f.sound(0, machines.get(now, {}))
        f.param(0, 85, a.release << 8)
        if b in (1, a.second):
            f.trigger(0, masks=(34, 38))
        elif b == a.off:
            f.trigger(0, masks=(36, 40))
        return f.to_bytes()
    return fb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--types", default="0,1")
    ap.add_argument("--modes", default="kept,parked,other")
    for k, v in (("off", 8), ("park", 28), ("second", 40), ("blocks", 52), ("release", 2)):
        ap.add_argument(f"--{k}", type=int, default=v)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        for typ in (int(x) for x in a.types.split(",")):
            got = {m: m4.run_blocks(init, a.blocks, frames(sound, machines, a, typ, m))["amp_out"] for m in a.modes.split(",")}
            pk = lambda m, lo, hi: max((abs(x) for x in got[m][32 * lo:32 * hi]), default=0.0)      # noqa: E731
            print(f"{NAMES[typ]}: first note's peak {pk('kept', 1, a.off):.4f}; the two blocks before the park {pk('kept', a.park - 2, a.park):.2e}; "
                  f"second note's peak {pk('kept', a.second, a.blocks):.4f}", flush=True)
            for m in list(got)[1:]:
                d = [max(abs(x - y) for x, y in zip(got["kept"][32 * b:32 * b + 32], got[m][32 * b:32 * b + 32])) for b in range(a.blocks)]
                print(f"   {m}: peak in the gap {pk(m, a.park, a.second):.2e}; second note's peak {pk(m, a.second, a.blocks):.4f}, the most it differs "
                      f"{max(d[a.second:]):.4f}; first different block {next((b for b in range(a.blocks) if d[b]), None)}", flush=True)


if __name__ == "__main__":
    main()
