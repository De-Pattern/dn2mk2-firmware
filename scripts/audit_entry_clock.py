"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 15: F4 explained, F47): what stock's engines cost before our voices
start, by how many of the sixteen voice slots carry a stock machine, and what that makes of the runner's memory clock.

A slot keeps the machine type of the last note it played, and the DSP renders every slot of a stock type on every block,
sounding or not. The gate's scenes and its calibration frame (step 3c, `whole_block`) leave the slots they do not use on
MIDI (type 4), which no engine renders; a unit has them on a stock type from power-on until a note of ours takes them.

Per case, the per-block routine split where the unit's marks split it (docs/sharc-load.md): B, from its entry to our code;
ours; C, from our end to the routine's end. For each: instructions and the L2 and DDR accesses, the median of the blocks
from --from on. Nothing is struck unless the case says so.

    pypy scripts/audit_entry_clock.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --cases "midi; fm=16; fm=8; fm=1" [--blocks 6] [--from 3] [--json out.json]
A case: how many slots carry what, from slot 0 up: fm, drum, wave, swarm (types 0 to 3), perc (TRX-BD), smp (ONESHOT); the
rest MIDI. "note" strikes every slot at block 1.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import emu_cushion as EC                                         # noqa: E402
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import FR, dsp, fx, m1, m2, m4           # noqa: E402

STOCK = {"fm": 0, "wave": 1, "drum": 2, "swarm": 3}
KEYS = ("instructions", "L2", "DDR")


def slots(text: str):
    out, note = [], False
    for w in text.split():
        if w == "note":
            note = True
        elif w != "midi":
            k, n = w.split("=")
            kind = ("stock", STOCK[k]) if k in STOCK else EC.perc("TRX-BD") if k == "perc" else EC.smp("ONESHOT")
            out += [kind] * int(n)
    assert len(out) <= 16
    return out + [("stock", 4)] * (16 - len(out)), note


def frames(sound, machines, kinds, note):
    def fb(b):
        f = R.base_frame(sound, machines, t0=4, trigger=False)
        for t, k in enumerate(kinds):
            typ, w = (k[1], {}) if k[0] == "stock" else EC.words_of(k)
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for s, x in w.items():
                f.param(t, s, x)
            f.header(FR.NOTE, t, EC.NOTES[t % 4])
            if note and b == 1 and typ != 4:
                f.trigger(t)
        return f.to_bytes()
    return fb


def run(init, fb, blocks: int, counts):
    """-> a row a block: {"B", "ours", "C"} of (instructions, L2, DDR)"""
    at = {}

    def mark(name):
        def h(r):
            at[name] = (int(getattr(r, "steps_n", 0)), counts["L2"], counts["DDR"])
        return h
    hooks = {sw: mark("ours_end") for sw, _ in EC.clock_sites()}      # the last read of the clock is our end (smp's tail)
    hooks[dsp.PERC_SW] = mark("entry")
    state, rows = init, []
    i7 = m2.word_reg(init, "I7")
    for b in range(blocks):
        at.clear()
        r = m4.unpack_call(state, fb(b), i7=i7)
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        res = fx.run(r, 8_000_000, R.fixups(hooks))
        counts["on"] = False
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped: {res[0]} {getattr(res[1], 'pc_sw', None)}")
        end = (int(res[2]), counts["L2"], counts["DDR"])
        e, o = at["entry"], at["ours_end"]
        rows.append({"B": e, "ours": tuple(y - x for x, y in zip(e, o)), "C": tuple(y - x for x, y in zip(o, end))})
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--from", dest="first", type=int, default=3)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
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
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            for text in a.cases.split(";"):
                text = text.strip()
                kinds, note = slots(text)
                rows = run(init, frames(sound, machines, kinds, note), a.blocks, counts)
                med = {p: tuple(round(statistics.median(x[p][i] for x in rows[a.first:])) for i in range(3)) for p in ("B", "ours", "C")}
                out[text] = {"median": med, "rows": rows}
                print(f"{text:24s} " + "  ".join(f"{p} {v[0]:7d} instr {v[1]:6d} L2 {v[2]:6d} DDR" for p, v in med.items()), flush=True)
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
