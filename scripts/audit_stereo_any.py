"""Audit, pass 13 (host only): the stereo line's count of slots in use (ANY) against the slots that are in use.

    python scripts/audit_stereo_any.py --tree ../int-stereo-wt

A stereo ONESHOT rings (one slot, ANY 1); the next note on the track brings what each row says; then a stereo note again.
ANY 0 with a slot in use: every wrapper of stock's voice chain jumps straight on (stereo.py), so R gets no filter, no
amp envelope, and the sum takes the voice for mono.
"""
from __future__ import annotations

import argparse
import pathlib
import sys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    a = ap.parse_args()
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.sampler import live as SL
    from dnfw.sampler import machines as SM
    from dnfw.sampler import stereo as ST
    n = 4000
    st = [((k * 37 % 4001 - 2000) / 2100, (k * 11 % 3001 - 1500) / 1600) for k in range(n)]
    mono = [x for x, _ in st]
    bad = 0
    print(pathlib.Path(a.tree).name)
    for what, samp, entry in (("another stereo sample", 2, None), ("a mono sample", 3, None), ("SAMP OFF", 0, None),
                              ("a slot past the pool's count", 9, None), ("a slot whose entry is zeros (unloaded, or not loaded yet)", 4, "zeros"),
                              ("a stereo entry that is not in the pool", 4, "outside"), ("a mono sample of 20 frames", 6, None)):
        h = SL.Harness(0, samples=[st, st[9:], mono, st, [0.1] * 8, [0.1] * 20], rates=[1.0] * 6,
                       fmts=[SM.FMT_I16S, SM.FMT_I16S, SM.FMT_I16, SM.FMT_I16S, SM.FMT_I16, SM.FMT_I16])
        h.stereo = True
        h.defaults()
        if entry == "outside":
            h.mem.put(h.L.pool + 8 + 16 * 3 + 4, 0x7FFFFFFF)
        elif entry:
            for k in range(4):
                h.mem.put(h.L.pool + 8 + 16 * 3 + 4 * k, 0)
        seen = []
        for rep in range(3):
            for s in (1, samp):
                h.set(SM.SAMP_REC, s)
                for b in range(3):
                    h.block(SM.TYPE_OF["ONESHOT"], 60.0, b == 0)
                used = sum(bool(h.mem.get(ST.laddr(k, 0))) for k in range(ST.SLOTS))
                any_ = h.mem.get(ST.ANY)
                any_ -= (any_ >> 31) << 32
                seen.append((used, any_))
        wrong = [x for x in seen if x[0] != x[1]]
        bad += bool(wrong)
        print(f"  a stereo note, then {what:58s} (slots in use, ANY) after each note: {seen}{'   WRONG' if wrong else ''}")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
