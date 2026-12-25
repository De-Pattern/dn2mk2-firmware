"""Stability audit pass 31: PARK's sum at stab/park-swap 55a7a6fe (stab/v118 0d3ac60d), modelled exactly, checked against
park.asm in the runner, and swept for what it can miss.

park.asm takes, for each voice it may park (FM TONE), one 32-bit sum a block and wakes the voice when it differs from the last
block's (F70; F72 added MASTER TUNE and the track's NOTE word; the sibling firmware's F128 and F132 the turn and the plain sum
shifted up by 8). This file is that sum, instruction for instruction (scripts/gen_park_asm.py, wr_pa_voice .. wr_ps_summed):

    R3 = MASTER TUNE (frame 0xa58, low half) | the track's NOTE word (header 2 + 2t) << 16      # "the plain sum"
    t odd:  R5 = R3; 20 words from 218 + 146t, each: R5 = rotl(R5, 1) + w, R3 += w;
            then the low half of the next word (slot 65) << 16, the same way
    t even: R5 = 2 R3 + slot 25 (the high half of the word at 216 + 146t), R3 += slot 25;
            20 words from 220 + 146t, each: R5 = rotl(R5, 1) + w, R3 += w
    sum = R5 + (R3 << 8)                                                                         (all mod 2^32)

Modes:
    python3 scripts/audit_psum.py sweep [--seed N]          # pure: what each of four sums misses (no runner)
    python3 scripts/audit_psum.py blind --track T --slot S  # pure: the values of S that leave the sum standing, on the
                                                            #   frame step park runs (needs the image for the sound)
    pypy scripts/audit_psum.py runner --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--n 40]
                                                            # the model against park.asm's PSUM words, block by block
The four sums compared by sweep: plain (v1.17-t1: the page, plain), turned (2ca6a8b9: the page, turned a bit a word), both
(55a7a6fe: as above), pair (the same two sums as 55a7a6fe's, kept as two words and each compared).
"""
from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import sys

import numpy as np

U = np.uint64
M = U(0xFFFFFFFF)
SLOTS = list(range(25, 66))
MT_AT = 0xA58


def rotl(x):
    return ((x << U(1)) | (x >> U(31))) & M


def sums(page, mt, note, odd, outside=True):
    """-> (plain, turned), uint64 arrays. PAGE: slot -> value (int or array); MT, NOTE: the 16-bit words."""
    g = lambda v: np.asarray(v, dtype=U)                                     # noqa: E731
    r3 = ((g(mt) & U(0xFFFF)) | ((g(note) & U(0xFFFF)) << U(16))) if outside else g(0)
    plain = r3.copy()
    if odd:
        r5 = r3.copy()
        for i in range(20):
            w = g(page[25 + 2 * i]) | (g(page[26 + 2 * i]) << U(16))
            r5 = (rotl(r5) + w) & M
            plain = (plain + w) & M
        w = g(page[65]) << U(16)
        r5 = (rotl(r5) + w) & M
        plain = (plain + w) & M
    else:
        s25 = g(page[25])
        r5 = (((r3 + r3) & M) + s25) & M
        plain = (plain + s25) & M
        for i in range(20):
            w = g(page[26 + 2 * i]) | (g(page[27 + 2 * i]) << U(16))
            r5 = (rotl(r5) + w) & M
            plain = (plain + w) & M
    return plain, r5


def key(variant, page, mt, note, odd):
    if variant == "plain":
        return sums(page, mt, note, odd, outside=False)[0]
    if variant == "turned":
        return sums(page, mt, note, odd, outside=False)[1]
    p, t = sums(page, mt, note, odd)
    if variant == "both":
        return (((p << U(8)) & M) + t) & M
    if variant == "pair":
        return (p << U(32)) | t
    raise ValueError(variant)


VARIANTS = ("plain", "turned", "both", "pair")


# -- from a frame ------------------------------------------------------------------------------------------------------

def frame_inputs(fr: bytes, t: int):
    h = lambda off: fr[off] | fr[off + 1] << 8                               # noqa: E731
    page = {s: h(218 + 146 * t + 2 * (s - 25)) for s in SLOTS}
    return page, h(MT_AT), h(2 + 2 * t)


def psum_frame(fr: bytes, t: int) -> int:
    page, mt, note = frame_inputs(fr, t)
    return int(key("both", page, mt, note, t & 1))


def psum_words(fr: bytes, t: int) -> int:
    """The same sum straight from the frame's 32-bit words, as park.asm loads them (a second reading, to catch a slip in
    the slot arithmetic above)."""
    w = lambda off: int.from_bytes(fr[off:off + 4], "little")                # noqa: E731
    r3 = w(MT_AT) & 0xFFFF
    r3 |= ((w(2 + 2 * t) & 0xFFFF) << 16) if t & 1 else (w(2 * t) & 0xFFFF0000)
    p = 218 + 146 * t
    rot = lambda x: ((x << 1) | (x >> 31)) & 0xFFFFFFFF                      # noqa: E731
    if t & 1:
        r5 = r3
        for k in range(20):
            x = w(p + 4 * k)
            r5, r3 = (rot(r5) + x) & 0xFFFFFFFF, (r3 + x) & 0xFFFFFFFF
        x = (w(p + 80) << 16) & 0xFFFFFFFF
        r5, r3 = (rot(r5) + x) & 0xFFFFFFFF, (r3 + x) & 0xFFFFFFFF
    else:
        s25 = w(p - 2) >> 16
        r5 = (2 * r3 + s25) & 0xFFFFFFFF
        r3 = (r3 + s25) & 0xFFFFFFFF
        for k in range(20):
            x = w(p + 2 + 4 * k)
            r5, r3 = (rot(r5) + x) & 0xFFFFFFFF, (r3 + x) & 0xFFFFFFFF
    return (r5 + (r3 << 8)) & 0xFFFFFFFF


# -- sweep -------------------------------------------------------------------------------------------------------------

def sweep(seed: int) -> dict:
    rng = np.random.default_rng(seed)
    c = np.arange(128, dtype=U) << U(8)
    A, B = [x.ravel() for x in np.meshgrid(c, c)]
    rows = {v: {} for v in VARIANTS}

    def add(v, k, miss, n):
        m0, n0 = rows[v].get(k, (0, 0))
        rows[v][k] = (m0 + miss, n0 + n)
    worst = {v: {} for v in VARIANTS}
    for trial in range(2):
        for odd in (0, 1):
            base = {s: int(rng.integers(0, 128)) << 8 for s in SLOTS}
            for v in VARIANTS:
                k0 = key(v, base, 4400, 0x3C00, odd)
                allv = np.arange(65536, dtype=U)
                for s in SLOTS:
                    p = dict(base)
                    p[s] = allv
                    add(v, "one setting, any of 65,536 values", int(np.count_nonzero((key(v, p, 4400, 0x3C00, odd) == k0)
                                                                                     & (allv != base[s]))), 65535)
                mt = np.arange(3800, 5001, dtype=U)
                add(v, "MASTER TUNE, 380.0 to 500.0 Hz", int(np.count_nonzero((key(v, base, mt, 0x3C00, odd) == k0)
                                                                              & (mt != 4400))), len(mt) - 1)
                nt = np.arange(128, dtype=U) << U(8)
                add(v, "NOTE word, every whole note", int(np.count_nonzero((key(v, base, 4400, nt, odd) == k0)
                                                                          & (nt != 0x3C00))), len(nt) - 1)
                for a, b in itertools.combinations(SLOTS, 2):
                    p = dict(base)
                    p[a], p[b] = A, B
                    m = int(np.count_nonzero((key(v, p, 4400, 0x3C00, odd) == k0) & ~((A == base[a]) & (B == base[b]))))
                    add(v, "two settings moved on one block, whole values", m, len(A) - 1)
                    if m:
                        nm = f"{'odd' if odd else 'even'} {a},{b}"
                        worst[v][nm] = worst[v].get(nm, 0) + m
                    keep = A != B
                    p0, p1 = dict(base), dict(base)
                    p0[a], p0[b], p1[a], p1[b] = A[keep], B[keep], B[keep], A[keep]
                    add(v, "two settings exchanged, whole values",
                        int(np.count_nonzero(key(v, p0, 4400, 0x3C00, odd) == key(v, p1, 4400, 0x3C00, odd))), int(keep.sum()))
    out = {v: {k: {"missed": m, "of": n, "rate": m / n} for k, (m, n) in r.items()} for v, r in rows.items()}
    for v in VARIANTS:
        out[v]["worst two-moved pairs (missed of 16,383 per trial, 2 trials)"] = dict(sorted(worst[v].items(),
                                                                                           key=lambda kv: -kv[1])[:8])
    # several settings moved together (a sound changed for a near copy): K random settings, whole values
    N = 200000
    for kk in (3, 4, 6, 41):
        for v in ("both", "pair"):
            miss = 0
            for odd in (0, 1):
                base = {s: rng.integers(0, 128, N).astype(U) << U(8) for s in SLOTS}
                new = {s: base[s].copy() for s in SLOTS}
                pick = np.argsort(rng.random((N, 41)), axis=1)[:, :kk]
                for j in range(kk):
                    for i, s in enumerate(SLOTS):
                        sel = pick[:, j] == i
                        new[s][sel] = rng.integers(0, 128, int(sel.sum())).astype(U) << U(8)
                changed = np.zeros(N, bool)
                for s in SLOTS:
                    changed |= new[s] != base[s]
                miss += int(np.count_nonzero((key(v, base, 4400, 0x3C00, odd) == key(v, new, 4400, 0x3C00, odd)) & changed))
            out[v][f"{kk} settings moved together, whole values"] = {"missed": miss, "of": 2 * N, "rate": miss / (2 * N)}
    return out


def blind(page, mt, note, odd, slot):
    """The values of SLOT (0..0xffff) other than its own that leave the 55a7a6fe sum standing on this page."""
    k0 = int(key("both", page, mt, note, odd))
    allv = np.arange(65536, dtype=U)
    p = dict(page)
    p[slot] = allv
    hit = np.nonzero((key("both", p, mt, note, odd) == k0) & (allv != page[slot]))[0]
    return [int(x) for x in hit]


def blind_pairs(page, mt, note, odd, a, b):
    c = np.arange(128, dtype=U) << U(8)
    A, B = [x.ravel() for x in np.meshgrid(c, c)]
    k0 = int(key("both", page, mt, note, odd))
    p = dict(page)
    p[a], p[b] = A, B
    hit = np.nonzero((key("both", p, mt, note, odd) == k0) & ~((A == page[a]) & (B == page[b])))[0]
    return [(int(A[i]), int(B[i])) for i in hit]


# -- the runner --------------------------------------------------------------------------------------------------------

def runner(a) -> int:
    HERE = pathlib.Path(__file__).resolve().parent
    sys.path.insert(0, str(HERE))
    import random
    import tempfile
    import sharc_waverider_m5 as R
    from sharc_waverider_m5 import dsp, fx, m1, m2, m4
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    PSUM = dsp.PARK_STATE_L2 + 0x280
    rnd = random.Random(a.seed)
    tracks = (0, 1, 6, 15)
    frames = []
    for b in range(a.n):
        f = R.base_frame(sound, machines, t0=0, trigger=False)
        for t in tracks[1:]:
            f.header(R.FR.MACHINE, t, 0)
            f.sound(t, machines.get(0, {}))
        if b >= 2:                                                   # blocks 0, 1: the sound as it is; then every word at random
            for t in tracks:
                for s in SLOTS:
                    f.param(t, s, rnd.randrange(0x10000) if b % 3 else rnd.randrange(128) << 8)
                f.header(R.FR.NOTE, t, rnd.randrange(0x10000))
            f.put(R.FR.MASTER_TUNE, rnd.randrange(0x10000))
        frames.append(f.to_bytes())
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    rows, bad = [], 0
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        state = R.init_on(snap, mach, img, warm=True)
        i7 = m2.word_reg(state, "I7")
        m4.PARK = True
        for b, fr in enumerate(frames):
            r = m4.unpack_call(state, fr, i7=i7)
            res = fx.run(r, 8_000_000, m4.fixups())
            if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
                raise SystemExit(f"block {b}: the run stopped: {res[0]}")
            got = {t: m2.word(r.state, PSUM + 4 * t) or 0 for t in tracks}
            want = {t: psum_frame(fr, t) for t in tracks}
            alt = {t: psum_words(fr, t) for t in tracks}
            ok = all(got[t] == want[t] == alt[t] for t in tracks)
            bad += not ok
            rows.append({"b": b, "ok": ok, **{f"t{t}": [hex(got[t]), hex(want[t])] for t in tracks}})
            print(json.dumps(rows[-1]), flush=True)
            state = r
    print(f"{a.n - bad} of {a.n} blocks: park.asm's PSUM word is the model's on tracks {tracks}")
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("sweep", "blind", "runner"))
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--image", type=pathlib.Path)
    ap.add_argument("--digikit", type=pathlib.Path)
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--track", type=int, default=1)
    ap.add_argument("--slot", type=int, default=50)
    ap.add_argument("--pair", default="", help="two slots, e.g. 50,52: the whole-value pairs that leave the sum standing")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    if a.mode == "sweep":
        out = sweep(a.seed)
        for v, r in out.items():
            print(v)
            for k, x in r.items():
                print(f"  {k}: " + (f"{x['missed']} of {x['of']} ({x['rate']:.1e})" if "rate" in x else json.dumps(x)))
        if a.json:
            a.json.write_text(json.dumps(out, indent=1))
        return 0
    if a.mode == "runner":
        return runner(a)
    HERE = pathlib.Path(__file__).resolve().parent
    sys.path.insert(0, str(HERE))
    import sharc_waverider_m5 as R
    from sharc_waverider_m5 import m4
    m4.IMAGE = a.image
    sound, machines = m4.init_sound(a.image)
    t = a.track
    f = R.base_frame(sound, machines, t0=0 if t == 0 else 4, trigger=False)
    if t:
        f.header(R.FR.MACHINE, t, 0)
    f.sound(t, machines.get(0, {}))
    f.param(t, 85, 2 << 8)
    f.param(t, 33, 0x100)
    fr = f.to_bytes()
    page, mt, note = frame_inputs(fr, t)
    print(f"track {t}: sum {psum_frame(fr, t):#010x} (from the words: {psum_words(fr, t):#010x}); slot {a.slot} is "
          f"{page[a.slot]:#06x}")
    print(f"  values of slot {a.slot} that leave it standing: {[hex(x) for x in blind(page, mt, note, t & 1, a.slot)]}")
    if a.pair:
        s1, s2 = (int(x) for x in a.pair.split(","))
        print(f"  whole-value pairs of {s1},{s2} that leave it standing: "
              f"{[(hex(x), hex(y)) for x, y in blind_pairs(page, mt, note, t & 1, s1, s2)]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
