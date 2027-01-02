"""v0.95 (owner, 2026-12-09): the frame guard's cushion measured on our build. Busy passages run in the SHARC runner
on a moving clock, as the unit times them, and the per-block load, the frame overruns and the voices left out are
reported. Run it on two trees, one with the cushion at P/8 (guard.tail_limit, ours) and one at 3P/32 (kittito's
0.648-t11), and compare.

    python scripts/emu_cushion.py [--blocks 96] [--only A,B] [--json OUT]

The clock (after kittito's scripts/emu_fx_load.py, his MnM FX fork, AGPL-3.0, re-derived for our runner): every read
of EMUCLK in our code (block_count's MARK, the guard's reads, our end mark) gets the block's start plus the block's
cost so far on the runner's memory clock (cycles = instructions + 0.9 x (4 x L2 + 10 x DDR) accesses: step 3s's,
calibrated on the unit's silent frame, docs/timing-model.md). The stock's tail after our voices is handed to the guard
each block as idle_load would measure it on the unit (AFTER: the block's end less our entry, summed), so the guard's
TAIL and LIMIT work as on the instrument. The block's end on the same clock is its load (of P = 666,667 cycles); a
load over 1.0 is a frame overrun (on the unit: a missed deadline, an audible glitch).

A measurement, never a verdict: the memory clock is a model of the unit, calibrated on one frame. The unit's own meter
(FUNC held on a PERC or Monomachine page) is the measure.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import sharc_waverider_m5 as R                     # noqa: E402
from sharc_waverider_m5 import fx, m1, m3, m4, m2, dsp, FR, SM   # noqa: E402
from dnfw.perc import guard as G                   # noqa: E402
from dnfw.perc import program as PP                # noqa: E402
from dnfw.perc import machines as PM               # noqa: E402
from dnfw.mnm import machines as MMx               # noqa: E402

P = 666_667
MEM_SCALE = float(os.environ.get("DNFW_MEM_SCALE", "0.9"))
FM = 0                                             # FM Tone
NOTES = (0x3C00, 0x4000, 0x4300, 0x4800)


def perc(k):
    return ("perc", PM.NAMES.index(k))


def mnm(k):
    return ("mnm", MMx.NAMES.index(k))


def smp(k):
    return ("smp", k)


# name -> (what, {track: kind}, note every N blocks (0: a new note on the next PERC voice each block))
CONFIGS = {
    "A": ("8 FM Tone + 4 PERC + 4 Monomachine (VO-6), all struck together every 8 blocks",
          {**{t: ("fm", 0) for t in range(8, 16)}, **{t: perc("EFM-SD") for t in range(4, 8)},
           **{t: mnm("VO-6") for t in range(4)}}, 8),
    "B": ("8 FM Tone + 4 ONESHOT (a chord) + 4 PERC, all struck together every 8 blocks",
          {**{t: ("fm", 0) for t in range(8, 16)}, **{t: smp("ONESHOT") for t in range(4)},
           **{t: perc("TRX-SD") for t in range(4, 8)}}, 8),
    "C": ("4 Monomachine (SID, DPRO-WAVE, VO-6, FM+DYN) + 4 ONESHOT + 8 FM Tone, struck every 4 blocks",
          {0: mnm("SID 6581"), 1: mnm("DPRO-WAVE"), 2: mnm("VO-6"), 3: mnm("FM+DYN"),
           **{t: smp("ONESHOT") for t in range(4, 8)}, **{t: ("fm", 0) for t in range(8, 16)}}, 4),
    "E": ("8 FM Tone + 4 PERC + 4 Monomachine: quiet until block 8, then all struck at once (set DNFW_CUSHION_RESET_AT=8:"
          " the guard's TAIL as after a long quiet stretch)",
          {**{t: ("fm", 0) for t in range(8, 16)}, **{t: perc("EFM-SD") for t in range(4, 8)},
           **{t: mnm("VO-6") for t in range(4)}}, -8),
    "D": ("16 PERC (EFM-SD), a new note on the next voice every block (the stress step's scenario A)",
          {t: perc("EFM-SD") for t in range(16)}, 0),
}


def words_of(kind):
    k, a = kind
    if k == "perc":
        return PP.MACHINE_TYPE, R.perc_words(a)
    if k == "mnm":
        return MMx.TYPES[a], R.mnm_words(a)
    if k == "smear":
        return R.dsp.SMEAR_TYPE, R.smear_words(dict(a))
    if k == "smp":
        return SM.TYPE_OF[a], R.smp_words({SM.SAMP_REC: 4})
    return FM, {}


def frames_for(sound, machines, tracks: dict, every: int):
    def fb(b):
        if every < 0:                        # E: one hit at block -every, nothing before
            struck = set(tracks) if b == -every else set()
        else:
            struck = set(tracks) if every and b % every == 1 else ({b % 16} if not every else set())
        t0, w0 = words_of(tracks.get(0, ("fm", 0)))
        f = R.base_frame(sound, machines, t0=t0, overrides=w0, trigger=0 in struck)
        for t in range(1, 16):
            typ, w = words_of(tracks[t]) if t in tracks else (4, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for i, t in enumerate(sorted(tracks)):
            f.header(FR.NOTE, t, NOTES[i % 4])
            if t in struck and t != 0:
                f.trigger(t)
        return f.to_bytes()
    return fb


def clock_sites() -> list[tuple[int, str]]:
    """every `Rn = EMUCLK;` in our per-block code: (the sw of the next instruction, Rn)"""
    out = []
    for name in ("block_count", "perc", "smp", "smear", "ping", "fxrest"):   # (2026-12-26: SMEAR's guard reads the clock too)
        spec = json.loads((R.SHARC / f"{name}.json").read_text(encoding="utf-8"))
        src = [ln.split("//", 1)[0].strip() for ln in (R.SHARC / f"{name}.asm").read_text().splitlines()]
        src = [c for c in src if c and not c.startswith(".") and not c.endswith(":")]
        offs = spec["instruction_offsets"]
        if len(offs) != len(src):
            raise SystemExit(f"{name}: {len(offs)} offsets, {len(src)} instructions")
        base = int(spec["load_sw"], 0) if isinstance(spec["load_sw"], str) else spec["load_sw"]
        for k, c in enumerate(src):
            m = re.fullmatch(r"R(\d+) = EMUCLK;", c)
            if m:
                out.append((base + offs[k + 1] // 2, f"R{m.group(1)}"))
    return out


def run(init, fb, blocks: int, counts) -> dict:
    sites = clock_sites()
    blk = {"b": 0}
    after_total = [0]

    def cycles(r):
        return int(getattr(r, "steps_n", 0) + MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))

    def base():
        return (blk["b"] + 1) * P

    def clock(reg):
        def at(r):
            r.state.uregs[fx.UREG_CODES[reg]] = fx.Const((base() + cycles(r)) & 0xFFFFFFFF)
        return at

    reset_at = int(os.environ.get("DNFW_CUSHION_RESET_AT", "-1"))

    def at_perc(r):
        m2.poke(r.state, G.MARK0, base() & 0xFFFFFFFF)
        m2.poke(r.state, G.AFTER, after_total[0] & 0xFFFFFFFF)
        if blk["b"] == reset_at:             # a long quiet stretch: TAIL eased away (1/4096 a frame), as on the unit
            m2.poke(r.state, G.TAIL, 0)

    hooks = {dsp.PERC_SW: at_perc}
    for sw, reg in sites:
        hooks[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[sw], clock(reg)) if sw in hooks else clock(reg)
    state, rows = init, []
    for b in range(blocks):
        blk["b"] = b
        f = R.fixups(hooks)
        r = m4.unpack_call(state, fb(b))
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        res = fx.run(r, 8_000_000, f)
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            why = f"{res[1].reason} at {res[1].pc_sw:#x}" if res[0] == "halt" else f"{res[0]} at {res[1]:#x}"
            return {"ok": False, "blocks": b, "halt": why, "rows": rows}
        end = int(res[2] + MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))
        w = {k: m2.word(r.state, a) or 0 for k, a in (("mark", G.MARK), ("skips", G.SKIPS), ("limit", G.LIMIT),
                                                       ("tail", G.TAIL), ("ours_end", G.OURS_END))}
        mark = (w["mark"] - base()) & 0xFFFFFFFF
        after_total[0] += max(0, end - mark)
        rows.append({"b": b, "load": round(end / P, 4), "skips": w["skips"], "limit": w["limit"], "tail": w["tail"],
                     "ours_end": ((w["ours_end"] - base()) & 0xFFFFFFFF) / P})
        state = r
    return {"ok": True, "rows": rows}


def summary(rr: dict) -> dict:
    rows = rr["rows"]
    if not rows:
        return {"ok": False}
    loads = [x["load"] for x in rows]
    return {"ok": rr["ok"], "blocks": len(rows), "peak_load": max(loads), "mean_load": round(sum(loads) / len(loads), 4),
            "overruns": sum(1 for x in loads if x > 1.0), "over_0_95": sum(1 for x in loads if x > 0.95),
            "overrun_blocks": [x["b"] for x in rows if x["load"] > 1.0],
            "peak_load_after_block_3": max(loads[3:], default=None),
            "first_blocks": [(x["load"], round(x["limit"] / P, 3), round(x["tail"] / P, 3)) for x in rows[:4]],
            "voices_left_out": rows[-1]["skips"], "last_tail_over_P": round(rows[-1]["tail"] / P, 4),
            "last_limit_over_P": round(rows[-1]["limit"] / P, 4),
            "ours_end_peak_over_P": round(max(x["ours_end"] for x in rows), 4), "halt": rr.get("halt")}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, default=R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")
    p.add_argument("--digikit", type=pathlib.Path,
                   default=pathlib.Path(os.environ.get("DNFW_DIGIKIT_SHARC", R.ROOT.parent / "digikit-wt-sharcemu")))
    p.add_argument("--blocks", type=int, default=96)
    p.add_argument("--only", default="")
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args(argv)
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {"section7_sha256": img.sha, "cushion_source": G.tail_limit.__doc__.splitlines()[0], "configs": {}}
    counts, undo = R._count_memory()
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, m2mach, img, warm=True)
            for name, (what, tracks, every) in CONFIGS.items():
                if a.only and name not in a.only.split(","):
                    continue
                t0 = time.perf_counter()
                rr = run(init, frames_for(sound, machines, tracks, every), a.blocks, counts)
                s = summary(rr)
                s["what"], s["seconds"] = what, round(time.perf_counter() - t0)
                out["configs"][name] = s
                print(f"{name}: {json.dumps(s)}", flush=True)
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
