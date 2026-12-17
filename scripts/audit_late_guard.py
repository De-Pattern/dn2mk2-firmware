"""Stability audit (docs/qa/STABILITY-AUDIT.md, F28, F30): what the guard does when a block runs late.

The guard takes the frame's length as MARK0 less the last MARK0 (guard.entry). MARK0 is when the block STARTED. When
the DSP is behind, the next block starts as soon as the last one ends, so that difference is the last block's own
length, not the frame's: after a block of 1.5 frames the guard believes a frame is 1.5 frames long and raises LIMIT.

This runs audit_reserve.py's clock with real start times: a block starts at its frame or, if later, when the block
before it ended; with two frames waiting one is lost (stock's loop, scripts/audit_page_slip.py). Sixteen TRX-CY
voices struck every 4 blocks (more than fits: the guard is leaving voices out on every block). At block HIT the stock's
part is made longer, once, so that the block takes the given number of frames.

    pypy scripts/audit_late_guard.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu --hit 1.3,1.5

Two guards: as built, and the same with the last MARK0 set one true frame back before each block (the length is then
always the true one). Needs a tree with audit_reserve.py. A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_reserve as A                                # noqa: E402
from audit_reserve import EC, FR, G, P, R, dsp, fx, m1, m2, m4   # noqa: E402

HIT_AT = 12


def frames(sound, machines, voices: int):
    kinds = {t: EC.perc("TRX-CY") for t in range(voices)}

    def fb(b):
        hit = b % 4 == 1
        t0, w0 = EC.words_of(kinds[0])
        f = R.base_frame(sound, machines, t0=t0, overrides=w0, trigger=hit)
        for t in range(1, 16):
            typ, w = EC.words_of(kinds[t]) if t in kinds else (4, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
            f.header(FR.NOTE, t, EC.NOTES[t % 4])
            if hit and t in kinds:
                f.trigger(t)
        return f.to_bytes()
    return fb


def run(init, fb, blocks: int, counts, hit: float, true_period: bool) -> list[dict]:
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
        if true_period:
            m2.poke(r.state, G.PREV, (int(cur["start"]) - P) & 0xFFFFFFFF)
    hooks = {dsp.PERC_SW: at_perc}
    for sw, reg in sites:
        hooks[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[sw], clock(reg)) if sw in hooks else clock(reg)
    state, rows, i7 = init, [], m2.word_reg(init, "I7")
    now, taken, lost = float(P), 0, 0                    # frame k is posted at k x P; block b runs for one of them
    for b in range(blocks):
        waiting = math.floor(now / P + 1e-9) - taken
        idle = waiting == 0
        if idle:
            now, waiting = float((taken + 1) * P), 1
        while waiting > 1:                               # stock's loop: a count over 1 is taken and its block not run
            taken, waiting, lost = taken + 1, waiting - 1, lost + 1
        taken += 1
        cur["start"], cur["extra"] = now, 0
        late = now / P - taken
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
        tail = took - ((w(G.MARK) - int(cur["start"])) & 0xFFFFFFFF)
        if b == HIT_AT:                                  # the long block: its extra time after our voices, not learned as TAIL
            took = max(took, int(hit * P))
        else:
            after_total[0] += max(0, tail)
        rows.append({"b": b, "late": late, "took": took / P, "period": w(G.PERIOD) / P, "limit": w(G.LIMIT),
                     "skips": w(G.SKIPS), "lost": lost})
        now += took
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--hit", default="1.3,1.5")
    ap.add_argument("--blocks", type=int, default=30)
    ap.add_argument("--voices", type=int, default=16)
    ap.add_argument("--link", action="store_true", help="pass 12: the loader at work from block 4 on (a packet and a VERIFY every block)")
    ap.add_argument("--built-only", action="store_true")
    ap.add_argument("--first", action="store_true", help="pass 14: every block from the first one on, not from two before the long one")
    a = ap.parse_args()
    if a.link:
        import audit_guard_scenes as S
        S.LINK, S.VERIFY = 4, (4, 60_000)
        m4.unpack_call = S.keep_smp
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
            fb = frames(sound, machines, a.voices)
            for hit in (float(x) for x in a.hit.split(",")):
                for true_period in (False,) if a.built_only else (False, True):
                    if a.link:
                        S.SMP_COSTS.clear()
                    rows = run(init, fb, a.blocks, counts, hit, true_period)
                    print(f"== {'the loader at work; ' if a.link else ''}one block of {hit} frames at block {HIT_AT}; the guard's frame length "
                          + ("held at the true one" if true_period else "as built"))
                    prev = 0 if a.first else rows[HIT_AT - 3]["skips"]
                    for x in rows if a.first else rows[HIT_AT - 2:]:
                        print(f"  b{x['b']:3d} starts {x['late']:5.2f} frames late, takes {x['took']:.3f}; PERIOD {x['period']:.3f} "
                              f"LIMIT {x['limit']:7d}; left out {x['skips'] - prev:2d}; frames lost {x['lost']}")
                        prev = x["skips"]
                    after = rows[HIT_AT + 1:]
                    print(f"  worst lateness {max(x['late'] for x in after):.2f}; blocks over a frame after the long one "
                          f"{sum(x['took'] > 1 for x in after)}; frames lost {rows[-1]['lost']}"
                          + (": the output page has slipped" if rows[-1]["lost"] % 2 else ""))
                    sys.stdout.flush()
    finally:
        undo()


if __name__ == "__main__":
    main()
