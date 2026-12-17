"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 15): what a stock voice's next note loses if its slot is parked, given
a machine type no engine renders, while the voice is silent (the proposal beside F47).

Slots 0 to 3 play FM TONE, WAVETONE, FM DRUM and SWARMER on their default sounds with a short release: a note at block 1, its
gate off at block 8, the next note at block SECOND. In the control the slots keep their types. Parked: type 4 (no engine) from block PARK to the block before
the next note. Other: another stock machine there, as when stock itself hands the voice to another track in between. The
track buffers after the amp (DM 0x254a60 + 4 t) are compared from the second note on.

    pypy scripts/audit_park.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--park 30 --second 50 --blocks 70]
"""
from __future__ import annotations

import argparse
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import FR, dsp, fx, m1, m2, m4           # noqa: E402

BUFS = 0x254A60
NAMES = ("FM TONE", "WAVETONE", "FM DRUM", "SWARMER")


def frames(sound, machines, a, mode):
    def fb(b):
        f = R.base_frame(sound, machines, t0=4, trigger=False)
        for t in range(4):
            gap = a.park <= b < a.second
            typ = t if not gap or mode == "kept" else 4 if mode == "parked" else (t + 1) % 4
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}))
            f.param(t, 85, a.release << 8)
            f.header(FR.NOTE, t, 0x3C00)
            if b in (1, a.second):
                f.trigger(t, masks=(34, 38))
            elif b == 8:
                f.trigger(t, masks=(36, 40))
        return f.to_bytes()
    return fb


def floats(state, at, n=32):
    return [struct.unpack("<f", struct.pack("<I", m2.word(state, at + 4 * k) or 0))[0] for k in range(n)]


def run(init, fb, blocks):
    state, rows, i7 = init, [], m2.word_reg(init, "I7")
    for b in range(blocks):
        r = m4.unpack_call(state, fb(b), i7=i7)
        res = fx.run(r, 8_000_000, R.fixups({}))
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped")
        rows.append([floats(r.state, m2.word(r.state, BUFS + 4 * t)) for t in range(4)])
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--park", type=int, default=30)
    ap.add_argument("--second", type=int, default=50)
    ap.add_argument("--blocks", type=int, default=70)
    ap.add_argument("--release", type=int, default=2)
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
        got = {m: run(init, frames(sound, machines, a, m), a.blocks) for m in ("kept", "parked", "other")}
    pk = lambda m, t, lo, hi: max(abs(x) for b in range(lo, hi) for x in got[m][b][t])     # noqa: E731
    for t in range(4):
        print(f"{NAMES[t]}: first note's peak {pk('kept', t, 1, 12):.4f}; just before the park {pk('kept', t, a.park - 2, a.park):.2e}; "
              f"second note's peak {pk('kept', t, a.second, a.blocks):.4f}")
        for m in ("parked", "other"):
            d = [max(abs(x - y) for x, y in zip(got["kept"][b][t], got[m][b][t])) for b in range(a.blocks)]
            first = next((b for b in range(a.blocks) if d[b]), None)
            print(f"   {m}: peak in the gap {pk(m, t, a.park, a.second):.2e}, from the second note on: the most different "
                  f"{max(d[a.second:]):.4f} (peak {pk(m, t, a.second, a.blocks):.4f}), first different block {first}")


if __name__ == "__main__":
    main()
