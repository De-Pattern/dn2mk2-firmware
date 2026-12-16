"""Stability audit (docs/qa/STABILITY-AUDIT.md, F1 and F3): does a sample chord leave PERC and
Monomachine voices out, and where in the frame does the guard's limit sit?

It runs on scripts/emu_cushion.py's clock (the memory clock, the stock's tail handed to the guard
as idle_load would measure it), so TAIL and LIMIT behave as on the instrument's model. Per block
it records our entry time (MARK - MARK0), LIMIT, TAIL, the samples' RESERVE, LIMIT_PERC and each
PERC / Monomachine slot's strikes (a strike = one block left out for time).

Scenes (tracks 0-3 TRX-BD, the cheapest PERC voice; 4-5 SID 6581; 6-9 ONESHOT):
  quiet-samples   PERC and SID struck every 8 blocks; the samples never struck
  chord           the same, and the four ONESHOT voices struck together with them
  chord-offset    the samples struck four blocks after PERC (the chord meets ringing voices)

    pypy scripts/audit_reserve.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--blocks 40] [--entry-extra CYCLES] [--json out.json]

--entry-extra adds CYCLES to the clock from our entry on: the stock's time before our code as the
unit measured it (docs/sharc-load.md: 33.3 % of a frame) where the model has less.
A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import emu_cushion as EC                            # noqa: E402
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4, FR, PP, SM   # noqa: E402
from dnfw.perc import guard as G                    # noqa: E402

P = EC.P
PERC_T, MNM_T, SMP_T = (0, 1, 2, 3), (4, 5), (6, 7, 8, 9)
TRACKS = {**{t: EC.perc("TRX-BD") for t in PERC_T}, **{t: EC.mnm("SID 6581") for t in MNM_T},
          **{t: EC.smp("ONESHOT") for t in SMP_T}}
SCENES = {"quiet-samples": lambda b: set(PERC_T + MNM_T) if b % 8 == 1 else set(),
          "chord": lambda b: set(PERC_T + MNM_T + SMP_T) if b % 8 == 1 else set(),
          "chord-offset": lambda b: set(PERC_T + MNM_T) if b % 8 == 1 else (set(SMP_T) if b % 8 == 5 else set()),
          # F12 torture: every voice struck every 4 blocks for the first STORM blocks, then nothing:
          # the guard must stop leaving voices out once the storm's tails have rung down
          "storm": lambda b: set(PERC_T + MNM_T + SMP_T) if b < STORM and b % 4 == 1 else set()}
STORM = 200
# --tracks heavy (F12): the costliest of each family (docs/qa cost table): TRX-CY, VO-6, ONESHOT
HEAVY = {**{t: ("perc", "TRX-CY") for t in PERC_T}, **{t: ("mnm", "VO-6") for t in MNM_T},
         **{t: ("smp", "ONESHOT") for t in SMP_T}}
STRIKES = dsp.MNM_SCRATCH_L2 + PP.STRIKES_OFF
SWEEP = False        # --tracks sweep (F12): the Monomachine voices are DPRO-DENS, every knob swept 0..127..0 over 64 blocks
POKE = None          # (block, value): audit F19, the slots' peaks forced to VALUE before BLOCK
RELEASE = None       # audit F24 (pass 8): --entry-extra applies to blocks before RELEASE only


def frames(sound, machines, struck_of):
    def fb(b):
        struck = struck_of(b)
        t0, w0 = EC.words_of(TRACKS[0])
        f = R.base_frame(sound, machines, t0=t0, overrides=w0, trigger=0 in struck)
        for t in range(1, 16):
            typ, w = EC.words_of(TRACKS[t]) if t in TRACKS else (4, {})
            if SWEEP and t in MNM_T:
                v = (2 * b) % 128 if (b // 64) % 2 == 0 else 127 - (2 * b) % 128
                w = R.mnm_words(TRACKS[t][1], knobs=[v] * 8)
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for i, t in enumerate(sorted(TRACKS)):
            f.header(FR.NOTE, t, EC.NOTES[i % 4])
            if t in struck and t != 0:
                f.trigger(t)
        return f.to_bytes()
    return fb


def run(init, fb, blocks: int, counts, extra: int) -> list[dict]:
    """emu_cushion.run's clock, with more of the guard's words read each block."""
    sites = EC.clock_sites()
    blk = {"b": 0}
    after_total = [0]
    seen = {}

    ex = {"v": extra}

    def cycles(r):
        return int(getattr(r, "steps_n", 0) + EC.MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"])) + ex["v"]

    def base():
        return (blk["b"] + 1) * P

    def clock(reg):
        def at(r):
            r.state.uregs[fx.UREG_CODES[reg]] = fx.Const((base() + cycles(r)) & 0xFFFFFFFF)
        return at

    def at_perc(r):
        m2.poke(r.state, G.MARK0, base() & 0xFFFFFFFF)
        m2.poke(r.state, G.AFTER, after_total[0] & 0xFFFFFFFF)
        seen["entry"] = cycles(r)

    hooks = {dsp.PERC_SW: at_perc}
    for sw, reg in sites:
        hooks[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[sw], clock(reg)) if sw in hooks else clock(reg)
    state, rows = init, []
    i7 = m2.word_reg(init, "I7")             # every block on the same stack top (the runner's 0x120-a-block leak
    for b in range(blocks):                   # otherwise stops a run near block 357: QA's 2026-12-09 reply)
        blk["b"] = b
        ex["v"] = extra if RELEASE is None or b < RELEASE else 0
        f = R.fixups(hooks)
        r = m4.unpack_call(state, fb(b), i7=i7)
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        if POKE and b == POKE[0]:              # audit F19's scene: one block's cost forced high in every slot
            for t in PERC_T + MNM_T:
                m2.poke(r.state, dsp.MNM_SCRATCH_L2 + PP.GPEAKS_OFF + 4 * t, POKE[1])
        m2.poke(r.state, G.SKIPMASK, 0)          # (measurement only: this block's left-out slots alone)
        res = fx.run(r, 8_000_000, f)
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped: {res[0]} pc_sw={getattr(res[1], 'pc_sw', None)} {res[2:] if len(res) > 2 else ''}")
        end = int(res[2] + EC.MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"])) + ex["v"]

        def w(a):
            return m2.word(r.state, a) or 0
        mark = (w(G.MARK) - base()) & 0xFFFFFFFF
        after_total[0] += max(0, end - mark)
        rows.append({"b": b, "entry": seen.get("entry"), "load": round(end / P, 3), "limit": w(G.LIMIT),
                     "tail": w(G.TAIL), "reserve": w(G.RESERVE), "limit_perc": w(G.LIMIT_PERC),
                     "skips": w(G.SKIPS), "ours_end": (w(G.OURS_END) - base()) & 0xFFFFFFFF,
                     "strikes": [w(STRIKES + 4 * t) for t in PERC_T + MNM_T],
                     "skipmask": w(G.SKIPMASK),
                     "owed": w(dsp.MNM_SCRATCH_L2 + PP.OWED_OFF) if hasattr(PP, "OWED_OFF") else None,
                     "cost": [w(G.COST_PERC + 4 * t) for t in PERC_T + MNM_T],
                     "ages": ([w(dsp.MNM_SCRATCH_L2 + PP.OWED_AGES_OFF + 4 * t) for t in PERC_T + MNM_T]
                              if hasattr(PP, "OWED_AGES_OFF") else None),
                     "peaks": ([w(dsp.MNM_SCRATCH_L2 + PP.GPEAKS_OFF + 4 * t) for t in PERC_T + MNM_T]
                               if hasattr(PP, "GPEAKS_OFF") else None)})
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=40)
    ap.add_argument("--entry-extra", type=int, default=0)
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--tracks", choices=("cheap", "heavy", "sweep"), default="cheap")
    ap.add_argument("--storm", type=int, default=200, help="the storm scene's struck blocks")
    ap.add_argument("--release", type=int, help="audit F24: --entry-extra stops at this block")
    ap.add_argument("--poke", help="BLOCK,VALUE: every PERC/MNM slot's peak set to VALUE before BLOCK (audit F19)")
    a = ap.parse_args()
    global POKE, STORM, SWEEP, RELEASE
    RELEASE = a.release
    STORM = a.storm
    if a.tracks == "sweep":
        SWEEP = True
        for t in MNM_T:
            TRACKS[t] = EC.mnm("DPRO-DENS")
    if a.tracks == "heavy":
        for t, (k, n) in HEAVY.items():
            TRACKS[t] = {"perc": EC.perc, "mnm": EC.mnm, "smp": EC.smp}[k](n)
    if a.poke:
        POKE = tuple(int(x) for x in a.poke.split(","))
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, undo = R._count_memory()
    out = {}
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, m2mach, img, warm=True)
            for name in a.scenes.split(","):
                rows = run(init, frames(sound, machines, SCENES[name]), a.blocks, counts, a.entry_extra)
                out[name] = rows
                print(f"== {name} (entry-extra {a.entry_extra})")
                prev = 0
                for x in rows:
                    left = x["skips"] - prev
                    prev = x["skips"]
                    if x["b"] % 8 in (1, 2, 5, 6) or left:
                        print(f"  b{x['b']:3d} entry {x['entry']:7d} limit {x['limit']:7d} tail {x['tail']:7d} reserve "
                              f"{x['reserve']:7d} limit_perc {x['limit_perc']:7d} ours_end {x['ours_end']:7d} "
                              f"load {x['load']:.3f} left out {left:2d} strikes {x['strikes']}"
                              + (f" peaks {x['peaks']}" if x["peaks"] else ""))
                print(f"  total left out: {rows[-1]['skips']}; peak load {max(x['load'] for x in rows)}")
                over = [x["b"] for x in rows if x["load"] >= 1.0]
                outs = [x["b"] for i, x in enumerate(rows) if i and x["skips"] != rows[i - 1]["skips"]]
                print(f"  overruns (load >= 1.0): {len(over)} {over[:12]}; last block a voice was left out: "
                      f"{outs[-1] if outs else None}")
                # audit F21: a PERC/Monomachine note struck at block b is left out on its strike block when the
                # slot's strikes (zeroed by the note) end that block at 1 or more. Before v1.02 that note is lost.
                # From v1.02 it is owed (OWED's bit 16 + t at the block's end) until a block the voice runs: lost
                # only if it is still owed at the next strike or the run's end
                struck = [b for b in range(len(rows)) if SCENES[name](b) & set(PERC_T + MNM_T)]
                notes = lost = late = 0
                for i, b in enumerate(struck):
                    end = struck[i + 1] if i + 1 < len(struck) else len(rows)
                    for t in sorted(SCENES[name](b) & set(PERC_T + MNM_T)):
                        notes += 1
                        j = (PERC_T + MNM_T).index(t)
                        if rows[b]["strikes"][j] < 1:
                            continue
                        if rows[b]["owed"] is None:
                            lost += 1
                            continue
                        k = b
                        while k < end and rows[k]["owed"] >> (16 + t) & 1:
                            k += 1
                        if k >= end:
                            lost += 1
                        else:
                            late += 1
                print(f"  notes struck (PERC/Monomachine): {notes}; never sounded: {lost}; played a block or more late: {late}")
                sys.stdout.flush()
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
