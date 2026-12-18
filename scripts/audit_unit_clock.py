"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 15, F47): audit_guard_scenes.py's scenes on a clock fitted to the unit's
own split of the frame, with the slots the scene does not use on a stock machine as a unit has them, and not on MIDI.

The gate's clock (instructions + 0.9 x (4 L2 + 10 DDR)) was fitted to one number, the unit's silent frame of 416,000 cycles,
on a runner frame with no stock engine in it: the unit's frame had sixteen. This one is fitted to the unit's three parts
(docs/sharc-load.md, 2026-10-01: before our entry 33.3 % of a frame with sixteen slots on a stock machine and 10.6 % with most on
ours, after it 29.2 %) and to 12,620 cycles a stock slot (a unit's reading of 2026-12-16):
    before our end   BASE + instructions + 3.6 L2 + PRE DDR        BASE 3,600, PRE 3.76
    after it                instructions + 3.6 L2 + POST DDR       POST 2.4
(3.6 a L2 access is the gate's own, kept: no unit figure for it here.)

    pypy scripts/audit_unit_clock.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --cases "steady after=TRX-CH samples=4" [--clock unit|gate] [--fill 0] [--park 0] [--blocks 48] [--quiet]
--fill TYPE: the machine type of the slots the scene leaves free (0 FM Tone; 4 MIDI, as the gate's scenes)
--tail CYCLES: more time after our voices (a unit's tail with more in it: the plate, full chains)
Everything else as audit_guard_scenes.py.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_guard_scenes as S                                                # noqa: E402
from audit_reserve import EC, FR, G, PP, R, dsp, fx, m2, m4                   # noqa: E402

A, P = S.A, EC.P
BASE, L2, PRE, POST = 3_600, 3.6, 3.76, 2.4
FILL, TAIL_EXTRA = 0, 0
MORE = None                                                      # (state, row) -> None: more words read at each block's end


def run(init, fb, blocks, counts, extra):
    """audit_reserve.run with the fitted clock (the same rows)"""
    sites = EC.clock_sites()
    blk, after_total, seen, last = {"b": 0}, [0], {}, {}

    pex = {"v": 0}                                               # pass 18: park.asm's cost this block (trial AB), before the call

    def now(r):
        n = int(getattr(r, "steps_n", 0))
        last["at"] = (n, counts["L2"], counts["DDR"])
        return int(BASE + n + L2 * counts["L2"] + PRE * counts["DDR"]) + extra + pex["v"]

    def base():
        return (blk["b"] + 1) * P

    def clock(reg):
        def at(r):
            r.state.uregs[fx.UREG_CODES[reg]] = fx.Const((base() + now(r)) & 0xFFFFFFFF)
        return at

    def at_perc(r):
        m2.poke(r.state, G.MARK0, base() & 0xFFFFFFFF)
        m2.poke(r.state, G.AFTER, after_total[0] & 0xFFFFFFFF)
        seen["entry"] = now(r)

    hooks = {dsp.PERC_SW: at_perc}
    for sw, reg in sites:
        hooks[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[sw], clock(reg)) if sw in hooks else clock(reg)
    state, rows = init, []
    i7 = m2.word_reg(init, "I7")
    for b in range(blocks):
        blk["b"] = b
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        last_park = getattr(m4, "PARK_LAST", {})                 # trial AB's runner only
        last_park.clear()
        r = m4.unpack_call(state, fb(b), i7=i7)
        pex["v"] = int(last_park.get("instructions", 0) + L2 * counts["L2"] + PRE * counts["DDR"]) if last_park else 0
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        m2.poke(r.state, G.SKIPMASK, 0)
        res = fx.run(r, 8_000_000, R.fixups(hooks))
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped: {res[0]} pc_sw={getattr(res[1], 'pc_sw', None)}")
        n, l2, ddr = last["at"]                                   # the last clock read: our end
        end = int(BASE + n + L2 * l2 + PRE * ddr + (int(res[2]) - n) + L2 * (counts["L2"] - l2)
                  + POST * (counts["DDR"] - ddr)) + extra + TAIL_EXTRA + pex["v"]

        def w(a):
            return m2.word(r.state, a) or 0
        mark = (w(G.MARK) - base()) & 0xFFFFFFFF
        after_total[0] += max(0, end - mark)
        slots = A.PERC_T + A.MNM_T
        rows.append({"b": b, "entry": seen.get("entry"), "park_cost": pex["v"], "load": round(end / P, 3), "limit": w(G.LIMIT), "tail": w(G.TAIL),
                     "reserve": w(G.RESERVE), "limit_perc": w(G.LIMIT_PERC), "skips": w(G.SKIPS),
                     "ours_end": (w(G.OURS_END) - base()) & 0xFFFFFFFF, "skipmask": w(G.SKIPMASK),
                     "cost": [w(G.COST_PERC + 4 * t) for t in slots],
                     "peaks": [w(dsp.MNM_SCRATCH_L2 + PP.GPEAKS_OFF + 4 * t) for t in slots]})
        if MORE:
            MORE(r.state, rows[-1])
        state = r
    return rows


def fill(real):
    """the frames with the free slots on machine type FILL"""
    def frames(sound, machines, kinds, struck, *a, **k):
        fb = real(sound, machines, kinds, struck, *a, **k)

        def at(b):
            f = FR.Frame(bytearray(fb(b)))
            for t in range(16):
                if t not in kinds(b):
                    f.header(FR.MACHINE, t, FILL)
                    f.sound(t, machines.get(FILL, {}))
            return f.to_bytes()
        return at
    return frames


def take(name, default):
    if name in sys.argv:
        i = sys.argv.index(name)
        v = sys.argv[i + 1]
        del sys.argv[i:i + 2]
        return v
    return default


if __name__ == "__main__":
    which = take("--clock", "unit")
    FILL = int(take("--fill", 0))
    TAIL_EXTRA = int(take("--tail", 0))
    if which == "unit":
        A.run = run
    S.frames = fill(S.frames)
    print(f"clock {which}, free slots on type {FILL}" + (f", tail + {TAIL_EXTRA}" if TAIL_EXTRA else ""))
    S.main()
