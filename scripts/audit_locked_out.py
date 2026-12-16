"""Stability audit (docs/qa/STABILITY-AUDIT.md, F29): can samples that keep ringing hold a PERC or Monomachine track
silent for good? The guard expects a voice whose machine is new to its slot at FLOOR (60,000 cycles) until it has run
once. If the samples' share leaves less than that, it never runs, so nothing is ever learned of it.

N ONESHOT voices struck once at block 1 and left to ring; tracks 1 to 4 a cheap PERC machine, struck every 8 blocks,
whose machine changes at block CHANGE. audit_reserve.py's clock (needs a tree that has its pass 8 patch).

    pypy scripts/audit_locked_out.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--samples 4,6,8]
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_reserve as A                                # noqa: E402
from audit_reserve import EC, FR, R, dsp, fx, m1, m4      # noqa: E402

PERC = (0, 1, 2, 3)


def frames(sound, machines, n: int, change: int, before: str, after: str):
    def fb(b):
        kinds = {t: EC.perc(after if b >= change else before) for t in PERC}
        kinds.update({4 + k: EC.smp("ONESHOT") for k in range(n)})
        hit = b % 8 == 1
        t0, w0 = EC.words_of(kinds[0])
        f = R.base_frame(sound, machines, t0=t0, overrides=w0, trigger=hit)
        for t in range(1, 16):
            typ, w = EC.words_of(kinds[t]) if t in kinds else (4, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for i, t in enumerate(sorted(kinds)):
            f.header(FR.NOTE, t, EC.NOTES[i % 4])
            if t and ((t in PERC and hit) or (t not in PERC and b == 1)):
                f.trigger(t)
        return f.to_bytes()
    return fb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--samples", default="4,6,8")
    ap.add_argument("--blocks", type=int, default=60)
    ap.add_argument("--change", type=int, default=12)
    ap.add_argument("--before", default="TRX-BD")
    ap.add_argument("--after", default="TRX-SD")
    a = ap.parse_args()
    A.MNM_T = ()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    counts, undo = R._count_memory()
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            for n in (int(x) for x in a.samples.split(",")):
                rows = A.run(init, frames(sound, machines, n, a.change, a.before, a.after), a.blocks, counts, 0)
                # a slot's cost word is the block's own cost when it ran, its last cost eased by a quarter when it did not
                ran = {t: [x["b"] for i, x in enumerate(rows)
                           if not i or x["cost"][t] != rows[i - 1]["cost"][t] - (rows[i - 1]["cost"][t] >> 2)] for t in PERC}
                print(f"== {n} samples ringing; PERC tracks {a.before}, {a.after} from block {a.change}")
                for x in rows:
                    if x["b"] in (2, a.change - 2, a.change - 1, a.change, a.change + 1) or x["b"] % 8 in (1, 2):
                        left = [t + 1 for t in PERC if x["b"] not in ran[t]]
                        print(f"  b{x['b']:3d} load {x['load']:.3f} entry {x['entry']:6d} reserve {x['reserve']:7d} limit_perc "
                              f"{x['limit_perc']:7d} PERC tracks left out {left or 'none'} peaks {x['peaks']}")
                for t in PERC:
                    after = [b for b in ran[t] if b >= a.change]
                    print(f"  track {t + 1}: ran {len([b for b in ran[t] if b < a.change])} of {a.change} blocks before the "
                          f"change, {len(after)} of {a.blocks - a.change} after" + (f", first at block {after[0]}" if after else
                                                                                     ": NEVER RAN AGAIN"))
                sys.stdout.flush()
    finally:
        undo()


if __name__ == "__main__":
    main()
