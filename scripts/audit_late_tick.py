"""Stability audit pass 32: v1.19's TICK_LEFT (stab/v119 1b699649, the sibling's F138) on the guard's band edges.

guard.entry takes the time to the next tick, min(P, 2P + 2,000 - reading), only for a reading inside PERIOD_MIN..PERIOD_MAX
(600,000..733,000). Outside it: a reading over 733,000 (a block more than 66,333 late) holds LIMIT to min(LIMIT, LATE_LIMIT
200,000) (trial L, F44) and keeps it; one under 600,000 (the block after one more than 66,667 late) keeps the last LIMIT.

This is scripts/audit_late_guard.py's clock (a block starts at its frame or when the one before it ended; two frames
waiting: one lost), sixteen TRX-CY voices struck every 4 blocks (more than fits: the guard leaves voices out on every block),
with two levers:
  --tail E      E cycles more of stock's work after our voices on every block, learned by TAIL as a unit's would be
                (docs/guard-cushion.md: a unit's tail is about 0.57 P in busy passages; the runner's own is small)
  --band LO,HI  the band's two constants patched in the PERC object (0 bytes: the sibling's trial BL is 333,334,1,000,000)
  --late-limit V  LATE_LIMIT (200,000) patched: a lower one stands in for a frame whose own LIMIT is over 200,000
One block (HIT_AT, 12) is made LONG so the next starts X late: --lates 20000,60000,80000,150000 (cycles).
Per block: how late it starts, LIMIT, PERIOD, voices left out, and how far its end is past the next tick (+ is late).

    pypy scripts/audit_late_tick.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        [--tail 300000] [--band 333334,1000000] [--lates 20000,60000,80000,150000] [--json out.json]

A measurement, not a gate step. Copy it into the tree's scripts/ (it imports that tree's runner).
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_late_guard as LG                            # noqa: E402
import audit_reserve as A                                # noqa: E402
from audit_reserve import EC, G, P, R, dsp, fx, m1, m2, m4   # noqa: E402


def run(init, fb, blocks: int, counts, lates: dict, tail_extra: int) -> list[dict]:
    """LG.run, with stock's tail TAIL_EXTRA longer on every block, and block b + 1 started LATES[b] late (block b made long)"""
    sites = EC.clock_sites()
    cur = {"start": 0.0, "extra": 0}
    after_total = [0]

    def cycles(r):
        return int(getattr(r, "steps_n", 0) + EC.MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"])) + cur["extra"]

    def clock(reg):
        def at(r):
            r.state.uregs[fx.UREG_CODES[reg]] = fx.Const((int(cur["start"]) + cycles(r)) & 0xFFFFFFFF)
        return at

    def at_perc(r):
        m2.poke(r.state, G.MARK0, int(cur["start"]) & 0xFFFFFFFF)
        m2.poke(r.state, G.AFTER, after_total[0] & 0xFFFFFFFF)
    hooks = {dsp.PERC_SW: at_perc}
    for sw, reg in sites:
        hooks[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[sw], clock(reg)) if sw in hooks else clock(reg)
    state, rows, i7 = init, [], m2.word_reg(init, "I7")
    now, taken, lost = float(P), 0, 0
    for b in range(blocks):
        waiting = math.floor(now / P + 1e-9) - taken
        if waiting == 0:
            now, waiting = float((taken + 1) * P), 1
        while waiting > 1:
            taken, waiting, lost = taken + 1, waiting - 1, lost + 1
        taken += 1
        cur["start"], cur["extra"] = now, 0
        late = now - taken * P
        r = m4.unpack_call(state, fb(b), i7=i7)
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        res = fx.run(r, 12_000_000, R.fixups(hooks))
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped")
        took = int(res[2] + EC.MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))

        def w(a):
            return m2.word(r.state, a) or 0
        ours_at = (w(G.MARK) - int(cur["start"])) & 0xFFFFFFFF
        tail = took - ours_at
        took += tail_extra
        after_total[0] += max(0, tail) + tail_extra
        if b in lates:                                   # this block runs long, so the next starts LATES[b] late
            took = max(took, int(taken * P + P + lates[b] - now))
        end = now + took
        rows.append({"b": b, "late": int(late), "took": took, "past": int(end - (taken + 1) * P), "period": w(G.PERIOD),
                     "limit": w(G.LIMIT), "limit_perc": w(G.LIMIT_PERC), "tail": w(G.TAIL), "skips": w(G.SKIPS),
                     "ours_end": (w(G.OURS_END) - int(cur["start"])) & 0xFFFFFFFF, "lost": lost})
        now = end
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--lates", default="20000,60000,80000,150000")
    ap.add_argument("--tail", type=int, default=0)
    ap.add_argument("--band", default="")
    ap.add_argument("--late-limit", type=int, default=0, help="LATE_LIMIT patched (stands in for a frame whose own LIMIT is higher)")
    ap.add_argument("--blocks", type=int, default=20)
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--soak", type=int, default=0, help="a soak of N blocks: a block made long at random (RATE), the next X late, X uniform to MAX")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rate", type=float, default=0.1)
    ap.add_argument("--max", type=int, default=300_000)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    real = dsp.objects
    if a.band or a.late_limit:
        import sharc_waverider_m3 as m3
        from dnfw.image import sharc_object
        from dnfw.perc import guard as _G
        work = pathlib.Path(tempfile.mkdtemp(dir=R.OUT))

        def enc(v):
            return sharc_object.load_bytes(m3._selas_line(f"R10 = {v:#x};", work)[0])
        swap = {}
        if a.band:
            lo, hi = (int(x) for x in a.band.split(","))
            swap = {enc(_G.PERIOD_MIN): enc(lo), enc(_G.PERIOD_MAX): enc(hi)}
        if a.late_limit:
            swap[enc(_G.LATE_LIMIT)] = enc(a.late_limit)

        def patched():
            o = dict(real())
            for x, y in swap.items():
                assert o["perc"].count(x) == 1, "a band constant is not in the PERC object once"
                o["perc"] = o["perc"].replace(x, y)
            return o
        dsp.objects = patched
    try:
        img = R.Image(dk, dsp.section7(stock))
    finally:
        dsp.objects = real
    counts, undo = R._count_memory()
    out = {"tail_extra": a.tail, "band": a.band or "as built", "late_limit": a.late_limit or 200_000, "cases": {}}
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            fb = LG.frames(sound, machines, 16)
            if a.soak:
                import random
                rng = random.Random(a.seed)
                lates = {b: rng.randrange(0, a.max) for b in range(4, a.soak - 1) if rng.random() < a.rate}
                init = R.init_on(snap, mach, img, warm=True)
                init._cache = {}
                rows = run(init, fb, a.soak, counts, lates, a.tail)
                own = [r for r in rows if r["b"] not in lates]      # the long blocks themselves are the injected lateness
                over = [r["past"] for r in own if r["past"] > 0]
                summary = {"blocks": a.soak, "seed": a.seed, "made_long": len(lates), "late_starts": sum(1 for r in rows if r["late"] > 2_000),
                           "late_over_66333": sum(1 for r in rows if r["late"] > 66_333),
                           "own_blocks_past_tick": len(over), "overrun_total": sum(over), "overrun_max": max(over, default=0),
                           "lost": rows[-1]["lost"], "left_out": rows[-1]["skips"] - rows[3]["skips"]}
                print(json.dumps(summary))
                out["soak"] = {"summary": summary, "lates": lates, "rows": rows}
                if a.json:
                    a.json.write_text(json.dumps(out, indent=1))
                return
            for x in [0] + [int(v) for v in a.lates.split(",")]:
                init = R.init_on(snap, mach, img, warm=True)
                init._cache = {}
                rows = run(init, fb, a.blocks, counts, {LG.HIT_AT: x} if x else {}, a.tail)
                out["cases"][x] = rows
                print(f"== band {out['band']}, LATE_LIMIT {out['late_limit']}, tail +{a.tail}: block {LG.HIT_AT + 1} starts {x} late")
                prev = rows[LG.HIT_AT - 2]["skips"]
                for r in rows[LG.HIT_AT - 1:LG.HIT_AT + 5]:
                    print(f"  b{r['b']:3d} late {r['late']:8d} PERIOD {r['period']:8d} LIMIT {r['limit']:7d} (PERC {r['limit_perc']:7d}) "
                          f"TAIL {r['tail']:7d} ours end {r['ours_end']:7d} took {r['took']:8d} past tick {r['past']:+8d} "
                          f"left out {r['skips'] - prev:2d} lost {r['lost']}")
                    prev = r["skips"]
                del init
                gc.collect()
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
