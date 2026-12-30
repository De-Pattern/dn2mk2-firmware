"""Stability audit, pass 41: the Digibank's float form (dpro.DIGIF, `fix/pass38` 6cddce99) as the ASSEMBLED code builds it.

The runner's parts start warm: the bench pokes both banks, built, from the Python reference (dpro.bench_words: the int
bank by `build` in run mode, the floats by `float_words` from it), and the unit tests run `build` in run mode. Nothing runs
the assembled build to its end (about 8,200 blocks). Here the assembled code builds a few hundred outputs from cursors
chosen to cover every kind of output: level 0 (main0), level 1 (mainl, no partner), levels 2..8 (mainl and a partner),
pass 9 (a partner only, then done). Before the first block the float bank of the wave being built is poisoned (a NaN
pattern); after the blocks, every word the outputs should have written must hold float_words' value, every other word of
both banks must be as before (the int bank: digibank_reference, bit for bit), and the cursor must be where 8 outputs a
block put it.

    pypy scripts/audit_digif_build.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--blocks 6]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2, PL          # noqa: E402
import audit_cost_blocks as ACB                     # noqa: E402
from dnfw.mnm import dpro, core as C                # noqa: E402

POISON = 0x7FBADBAD


def outputs(w, l, j, n, ref, want_f, L):
    """what N outputs from cursor (w, l, j) leave in DIGI and DIGIF (absolute byte address -> word), and the cursor after
    them, by the build's own rules (dpro._build_one): a level word is written with its low byte 0 (its partner byte comes
    two passes later), a partner write leaves the finer level's two words as the finished bank holds them; each write's
    float beside it (_mirror) is that word as a Q23 fraction; a partner's float is float_words'"""
    from dnfw.perc.dsl import bits

    def s(v, nb):
        return v - (1 << nb) if v >> (nb - 1) else v
    ei, ef = {}, {}

    def main_w(k):
        v = ref[k] & 0xFFFF00
        ei[L.DIGI + 4 * k] = v
        ef[L.DIGIF + 4 * k] = bits(s(v, 24) / 8388608.0) & 0xFFFFFFFF

    def fin_w(k):
        ei[L.DIGI + 4 * k] = ref[k]
        ef[L.DIGIF + 4 * k] = want_f[L.DIGIF + 4 * k] & 0xFFFFFFFF
    for _ in range(n):
        if w >= 32:
            break
        N = 1024 >> max(l - 1, 0)
        base = 2048 * w
        if l == 0:
            main_w(base + j)
        else:
            if j % 2 == 0 and l < 9:
                main_w(base + (2048 - N) + j // 2)
            if l >= 2:
                a = L.DIGIF + C.DIGIF_PARTNER + 4 * (base + 2048 - 2 * N + j)
                ef[a] = want_f[a] & 0xFFFFFFFF
                fin_w(base + 2048 - 4 * N + 2 * j)
                fin_w(base + 2048 - 4 * N + 2 * j + 1)
        j += 1
        if j >= N:
            j, l = 0, l + 1
            if l >= 10:
                l, w = 0, w + 1
    return ei, ef, (w, l, j)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    L = PL.layout().md.mnm
    ref = dpro.digibank_reference(L)
    want_f = dpro.float_words(L)
    cursors = [(0, 0, 0), (3, 0, 1000), (5, 1, 0), (5, 1, 501), (7, 2, 100), (9, 3, 250), (12, 8, 2), (2, 7, 0), (20, 5, 60),
               (31, 9, 0), (30, 4, 120)]
    R.OUT.mkdir(parents=True, exist_ok=True)
    res, bad = {}, []
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = ACB.setup(a.image, a.digikit, pathlib.Path(tmp))
        for (w, l, j) in cursors:
            ei, ef, after = outputs(w, l, j, 8 * a.blocks, ref, want_f, L)
            waves = sorted({w} | {((ad - L.DIGIF) % C.DIGIF_PARTNER) // 8192 for ad in ef})
            wave_f = [L.DIGIF + off + 4 * (2048 * ww + k) for ww in waves for off in (0, C.DIGIF_PARTNER) for k in range(2048)]
            done = {"n": 0}

            def poke(r, w=w, l=l, j=j, wave_f=wave_f, done=done):
                if done["n"]:
                    return
                done["n"] = 1
                for name, v in zip(("w", "l", "j", "c"), (w, l, j, 1)):
                    m2.poke(r.state, L.DG[name], v)
                for ad in wave_f:
                    m2.poke(r.state, ad, POISON)
            rr = R.run_blocks(init, lambda b: R.base_frame(sound, machines, trigger=False).to_bytes(), a.blocks,
                              extra_hooks={dsp.PERC_SW: poke})
            st = rr["state"].state
            got_cur = tuple(m2.word(st, L.DG[n]) for n in ("w", "l", "j"))
            # the int bank: the words the outputs write as outputs() says, every other word as the reference
            int_bad = []
            for k in range(C.DIGI_WORDS):
                ad = L.DIGI + 4 * k
                if (m2.word(st, ad) or 0) != ei.get(ad, ref[k]):
                    int_bad.append((hex(ad), hex(m2.word(st, ad) or 0), hex(ei.get(ad, ref[k]))))
            # the float bank of this wave: written words = float_words, the rest still poison (partners of level 0 and
            # the tail no output reaches); other waves' floats as poked (spot check: the waves beside it)
            f_bad, f_written, f_stray = [], 0, []
            for ad in wave_f:
                v = m2.word(st, ad) or 0
                if ad in ef:
                    f_written += 1
                    exp = ef[ad]
                    if v != exp:
                        f_bad.append((hex(ad), hex(v), hex(exp)))
                elif v != POISON:
                    f_stray.append((hex(ad), hex(v)))
            others = [ww for ww in (waves[0] - 1, waves[-1] + 1) if 0 <= ww < 32]
            o_bad = []
            for ww in others:
                for k in range(0, 2048, 7):
                    for ad in (L.DIGIF + 4 * (2048 * ww + k), L.DIGIF + C.DIGIF_PARTNER + 4 * (2048 * ww + k)):
                        if (m2.word(st, ad) or 0) != (want_f.get(ad, 0) & 0xFFFFFFFF):
                            o_bad.append(hex(ad))
            ok = (rr["ok"] and got_cur == after and not int_bad and not f_bad and not f_stray and not o_bad
                  and f_written == len(ef))
            key = f"w{w}_l{l}_j{j}"
            res[key] = {"ok": ok, "cursor_after": got_cur, "cursor_want": after, "floats_due": len(ef), "ints_due": len(ei),
                        "floats_checked": f_written, "float_wrong": f_bad[:6], "float_stray": f_stray[:6],
                        "int_wrong": int_bad[:6], "int_wrong_n": len(int_bad), "other_waves_wrong": o_bad[:6]}
            print(key, "OK" if ok else "FAIL", {k: v for k, v in res[key].items() if k != "ok"}, flush=True)
            if not ok:
                bad.append(key)
    out = {"ok": not bad, "failing": bad, "runs": res, "blocks": a.blocks}
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    print("PASS" if not bad else f"FAIL {bad}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
