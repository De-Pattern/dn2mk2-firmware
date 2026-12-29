#!/usr/bin/env python3
"""Stability audit, pass 40 (F93): a resting delay never hears of a new tempo.

fxrest.asm (v1.17) wakes a resting send effect when one of its settings, or the word it calls the tempo (`FX.TEMPO`,
0x26C3B8), differs from the last block's. The sibling firmware's runner (2026-12-29) finds that word is not the tempo; pass
28 here saw it stay 0x3f7fd51f while the frame's tempo moved, and left it as a question. This measures the consequence on this
firmware, on the runner, in the gate step `fxrest`'s own set-up (its settings, its settled state, its burst):

- SETTLED: SETTLE blocks at 120 BPM, nothing sent, so stock's smoothing of the settings and of the delay time ends.
- NEVER: from SETTLED the effects never rest (R_NEED far); the frame's tempo moves 120 -> 90 at block MOVE; a burst into the
  delay's input at HIT (3 blocks); ECHO blocks after it. Stock's behaviour: the delay ran through the change.
- REST: the same frames, the effects resting from block 1 (as the gate's REST). Does the delay wake at MOVE? At HIT, its
  smoothed time; then its output against NEVER's.
- STILL: REST with the tempo standing at 120 (the control: against NEVER-STILL, the gate's own "plays what it would have").

Per block: which effects ran, the word at FX.TEMPO, the float at 0x2414DC (the sibling's tempo) and its two copies, the
delay's smoothed time (0x8045936C, the gate's TIME) and the word after it (0x80459370, the sibling's target).

    pypy scripts/audit_fxrest_tempo.py --digikit ../digikit-wt-sharcemu [--settle 300] [--move 4] [--hit 304] [--echo 90]
        [--to 90] [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import SP, dsp, fx, m1, m2, m4           # noqa: E402
from dnfw.waverider import fxrest as FX                          # noqa: E402

SET = {25: 0, 26: 0x2000, 27: 0, 28: 0x4000, 29: 0, 30: 0, 31: 0x7F00,                  # step_fxrest's settings
       32: 0x0100, 33: 0, 34: 0x4000, 35: 0x4000, 36: 0, 37: 0x7F00, 38: 0, 39: 0x7F00,
       41: 0, 42: 0x6000, 43: 0x4000, 44: 0x4000, 45: 0, 46: 0x7F00, 47: 0x7F00}
WATCH = {"fx_tempo": 0x26C3B8, "rec_tempo": FX.rec(1) + 4 * FX.R_TEMPO, "bpm": 0x2414DC, "bpm_b": 0x2554B4, "bpm_c": 0x257E80,
         "time": 0x8045936C, "target": 0x80459370}
FAR = 100_000


def f32(w):
    return None if w is None else round(struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0], 4)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, default=R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--settle", type=int, default=300)
    p.add_argument("--move", type=int, default=4)
    p.add_argument("--hit", type=int, default=304)
    p.add_argument("--echo", type=int, default=90)
    p.add_argument("--to", type=int, default=90, help="the new tempo, BPM")
    p.add_argument("--only", default="never,rest,still,neverstill")
    p.add_argument("--json", type=pathlib.Path)
    p.add_argument("--scan", action="store_true", help="NEVER: the L1 words that change from MOVE-1 to MOVE+3")
    p.add_argument("--probe", default="", help="ADDR,..: from power-on, 120 BPM; each word set to 90.0 from block 3 on, "
                   "before the effects run: does the delay's target follow it?")
    a = p.parse_args()
    import numpy as np                                          # noqa: PLC0415
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    E3 = FX.EFFECTS
    noise = [struct.unpack("<I", struct.pack("<f", float(x) * 0.01))[0] for x in np.random.RandomState(7).randn(192)]
    R.OUT.mkdir(parents=True, exist_ok=True)
    import tempfile                                             # noqa: PLC0415
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, m2mach, img, warm=True)

        def play(state, n, bpm_of, rest_at=None, hit=None, tag="", poke=None):
            rows, i7 = [], m2.word_reg(state, "I7")
            for b in range(n):
                fr = R.base_frame(sound, machines, t0=0)
                fr.put(SP.TEMPO_OFFSET, int(round(bpm_of(b) * 120)))
                f = bytearray(fr.to_bytes())
                for i, v in SET.items():
                    struct.pack_into("<H", f, R.PLATE_FRAME_PRE + 2 * (i - 41), v)
                row = {"b": b, "ran": set(), "out": None, "w": {}}

                def at_first(r, b=b):
                    for k, e in enumerate(E3):
                        on = hit is not None and hit <= b < hit + 3 and k == 1
                        for j in range(64):
                            m2.poke(r.state, e.inp + 4 * j, noise[64 * (b - hit) + j] if on else 0)
                        if b == 0:
                            m2.poke(r.state, FX.rec(k) + 4 * FX.R_NEED, FAR)
                        if b == rest_at:
                            m2.poke(r.state, FX.rec(k) + 4 * FX.R_AGE, FAR)
                    if poke and b >= poke[0]:                    # --probe: one word set before the effects run
                        m2.poke(r.state, poke[1], poke[2])
                hooks = {E3[0].site: at_first}
                for k, e in enumerate(E3):
                    hooks[e.stock] = lambda r, k=k, row=row: row["ran"].add(k)
                d = E3[1]

                def after_delay(r, row=row, d=d, b=b):
                    if row["out"] is None:
                        row["out"] = [m2.word(r.state, d.out + 4 * j) or 0 for j in range(64)]
                        row["w"] = {nm: m2.word(r.state, ad) for nm, ad in WATCH.items()}
                        if tag == "never" and a.scan and b in (a.move - 1, a.move + 3):
                            row["scan"] = {ad: m2.word(r.state, ad) for ad in range(0x240000, 0x280000, 4)}
                for q in range(7, 12):
                    hooks[d.site + q] = after_delay
                r = m4.unpack_call(state, bytes(f), i7=i7)
                res = fx.run(r, 8_000_000, R.fixups(hooks))
                if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
                    raise RuntimeError(f"{tag} block {b}: {res[0]} {getattr(res[1], 'pc_sw', None)}")
                state = r
                rows.append(row)
                if b % 50 == 0:
                    print(f"  {tag} block {b}/{n} ({time.perf_counter() - t0:.0f} s) ran {sorted(row['ran'])} "
                          + " ".join(f"{k}={row['w'].get(k) if k in ('fx_tempo', 'rec_tempo') else f32(row['w'].get(k))}"
                                     for k in WATCH), flush=True)
            return rows, state

        if a.probe:
            out = {}
            for ad in [int(x, 16) for x in a.probe.split(",")] + [None]:
                bits = struct.unpack("<I", struct.pack("<f", 90.0))[0]
                rows, _ = play(init, 6, lambda b: 120, tag=f"probe {ad and hex(ad)}",
                               poke=(3, ad, bits) if ad else None)
                out[hex(ad) if ad else "none"] = [(r["b"], f32(r["w"]["target"]), f32(r["w"]["bpm_b"]), f32(r["w"]["bpm_c"]))
                                                  for r in rows]
            print("PROBE", json.dumps(out, indent=1))
            return 0
        print("SETTLED: 120 BPM, nothing sent", flush=True)
        _, settled = play(init, a.settle, lambda b: 120, tag="settle")
        tgt = m2.word(settled.state, WATCH["target"])
        print(f"settled: time {f32(m2.word(settled.state, WATCH['time']))} target {f32(tgt)}: time set to the target", flush=True)
        m2.poke(settled.state, WATCH["time"], tgt)
        n = a.hit + a.echo
        moved = lambda b: a.to if b >= a.move else 120                      # noqa: E731
        runs = {}
        for name in a.only.split(","):
            print(name.upper(), flush=True)
            if name == "never":
                runs[name], _ = play(settled, n, moved, hit=a.hit, tag=name)
            elif name == "rest":
                runs[name], _ = play(settled, n, moved, rest_at=1, hit=a.hit, tag=name)
            elif name == "still":
                runs[name], _ = play(settled, n, lambda b: 120, rest_at=1, hit=a.hit, tag=name)
            elif name == "wander":                 # a followed clock: 120 and 120.05 BPM in turn, resting; no burst
                runs[name], _ = play(settled, a.move + 60, lambda b: 120 + (0.05 if b >= a.move and b % 2 else 0), rest_at=1,
                                     tag=name)
            elif name == "neverstill":
                runs[name], _ = play(settled, n, lambda b: 120, hit=a.hit, tag=name)

    def outs(rows):
        return np.array([w for r in rows for w in r["out"]], np.uint32).view(np.float32).astype(float)

    def first_loud(rows, after):
        for r in rows[after + 3:]:
            x = np.array(r["out"], np.uint32).view(np.float32)
            if float(np.max(np.abs(x))) > 1e-4:
                return r["b"]
        return None
    summary = {"args": vars(a) | {"image": str(a.image), "digikit": str(a.digikit), "json": str(a.json)}}
    for name, rows in runs.items():
        ran_delay = [r["b"] for r in rows if 1 in r["ran"]]
        if len(rows) <= a.hit:
            summary[name] = {"delay ran after MOVE": [r["b"] for r in rows if 1 in r["ran"] and r["b"] >= a.move][:12],
                             "frame tempo words seen": sorted({int(round((120 + (0.05 if r["b"] >= a.move and r["b"] % 2 else 0)) * 120))
                                                               for r in rows}),
                             "tempo float seen at 0x257E80": sorted({f32(r["w"]["bpm_c"]) for r in rows})}
            continue
        hb = rows[a.hit]["w"]
        summary[name] = {
            "delay ran in blocks (first 12)": ran_delay[:12], "delay ran, blocks": len(ran_delay),
            "delay ran between MOVE and HIT": [b for b in ran_delay if a.move <= b < a.hit][:6],
            "fx_tempo word, block 0 / MOVE+2 / HIT": [rows[0]["w"]["fx_tempo"], rows[a.move + 2]["w"]["fx_tempo"], hb["fx_tempo"]],
            "bpm float, block 0 / MOVE+2 / HIT": [f32(rows[0]["w"]["bpm"]), f32(rows[a.move + 2]["w"]["bpm"]), f32(hb["bpm"])],
            "time at HIT (smoothed)": f32(hb["time"]), "target at HIT": f32(hb["target"]),
            "time at HIT+10, +30, +60": [f32(rows[min(a.hit + k, n - 1)]["w"]["time"]) for k in (10, 30, 60)],
            "first loud output block after the burst": first_loud(rows, a.hit),
            "rms after the burst": float(np.sqrt(np.mean(outs(rows[a.hit:]) ** 2))),
        }
    pairs = (("never", "rest"), ("neverstill", "still"))
    for x, y in pairs:
        if x in runs and y in runs:
            d = outs(runs[x][a.hit:]) - outs(runs[y][a.hit:])
            ref = outs(runs[x][a.hit:])
            summary[f"{x} - {y}"] = {"max |diff| after the burst": float(np.max(np.abs(d))),
                                     "rms diff / rms": float(np.sqrt(np.mean(d * d)) / max(np.sqrt(np.mean(ref * ref)), 1e-12)),
                                     "same bit for bit": bool(np.all(d == 0))}
    if "never" in runs and a.scan:
        s0, s1 = runs["never"][a.move - 1].get("scan", {}), runs["never"][a.move + 3].get("scan", {})
        ch = {ad: (s0[ad], s1.get(ad)) for ad in s0 if s0[ad] != s1.get(ad)}
        summary["L1 words changed MOVE-1 -> MOVE+3"] = len(ch)
        summary["of them, floats in 1..1e6"] = {hex(ad): [f32(x), f32(y)] for ad, (x, y) in ch.items()
                                               if x is not None and y is not None and 1 <= abs(f32(x) or 0) <= 1e6
                                               and 1 <= abs(f32(y) or 0) <= 1e6}
        summary["of them, ints"] = {hex(ad): [x, y] for ad, (x, y) in list(ch.items())[:400]
                                    if x is not None and y is not None and x < 1 << 24 and y < 1 << 24}
    summary["seconds"] = round(time.perf_counter() - t0)
    print("SUMMARY", json.dumps(summary, indent=1, default=str))
    if a.json:
        a.json.write_text(json.dumps({"summary": summary, "rows": {k: [{"b": r["b"], "ran": sorted(r["ran"]),
                                      "w": r["w"], "out": r["out"] if r["b"] >= a.hit else None} for r in v]
                                      for k, v in runs.items()}}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
