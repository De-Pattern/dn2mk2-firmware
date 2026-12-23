"""Stability audit, pass 28 (F68): a resting send effect that a moved setting or the tempo wakes runs in that same block, and
the guard, which counts only the sends, held nothing back for it.

fxrest.asm (v1.17) wakes a resting effect in the block its input reaches the floor (counted: the guard counts every effect a
send could wake), and also in the block its settings or the tempo word differ from the last block's (`wr_fx_set`: R_AGE set to
a quarter of R_NEED, so it runs). dnfw.perc.guard.fx_expect counts an effect only if it is not resting or a send to it is not 0.
So a moved setting, or tempo, with no send set, runs an effect the voices' LIMIT did not leave time for.

The memory clock of scripts/audit_reserve.py (the lost-notes tool's), a heavy kit with no sends; the effects at rest after two
silent blocks (as audit_lost_notes --rested); at block MOVE the frame moves one setting of each effect, or the tempo.
Per block: which effects ran (stock's entry hooked), what the guard held back for them (TAILX - TAIL), LIMIT, our end and the
block's load (its end over a frame). A control runs the same with the effects never resting.

    pypy scripts/audit_fx_wake.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--kit heavy] [--move settings|tempo|none] [--never] [--blocks 40] [--at 20] [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import audit_guard_scenes as S                                   # noqa: E402
import audit_reserve as A                                        # noqa: E402
from audit_reserve import EC, FR, G, R, dsp, fx, m1, m2, m4      # noqa: E402
from dnfw.sampler import program as SP                           # noqa: E402
from dnfw.waverider import fxrest as FX                          # noqa: E402

KITS = {"heavy": "TRX-CY EFM-CY EFM-CB PI-SD PI-RS PI-MT DPRO-DENS DPRO-DENS VO-6 REPITCH REPITCH STRETCH",
        "heavier": "TRX-CY EFM-CY EFM-CB PI-SD PI-RS PI-MT DPRO-DENS DPRO-DENS VO-6 VO-6 DPRO-DENS TRX-CY"}
# the steps of the heavy kit's lost-notes pattern, all struck together on every STEP blocks (a downbeat)
SET = {25: 0, 26: 0x2000, 27: 0, 28: 0x4000, 29: 0, 30: 0, 31: 0x7F00,                  # step_fxrest's settings
       32: 0x0100, 33: 0, 34: 0x4000, 35: 0x4000, 36: 0, 37: 0x7F00, 38: 0, 39: 0x7F00,
       41: 0, 42: 0x6000, 43: 0x4000, 44: 0x4000, 45: 0, 46: 0x7F00, 47: 0x7F00}
MOVED = {26: 0x3000, 34: 0x5000, 42: 0x6800}                                             # one of each effect's


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--kit", default="heavy")
    p.add_argument("--move", default="settings", choices=("settings", "tempo", "none"))
    p.add_argument("--never", action="store_true", help="the control: the effects never rest")
    p.add_argument("--blocks", type=int, default=40)
    p.add_argument("--at", type=int, default=20, help="the block whose frame moves the setting or the tempo")
    p.add_argument("--step", type=int, default=6, help="every track struck on every STEP blocks")
    p.add_argument("--strike-at", type=int, nargs="*", default=None, help="strike every track on these blocks only (else every STEP)")
    p.add_argument("--entry-extra", type=int, default=0, help="cycles added to the clock from our entry on (audit_reserve's): "
                   "stock's time before our code nearer the unit's measured share (docs/sharc-load.md) than the model's")
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args()
    names = KITS.get(a.kit, a.kit).split()
    kind = [(EC.perc if n in EC.PM.NAMES else EC.smp if n in S.SM.NAMES else EC.mnm)(n) for n in names]
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    words = [S.words(k, None) for k in kind]

    def struck(b):
        if a.strike_at is not None:
            return set(range(len(names))) if b in a.strike_at else set()
        return set(range(len(names))) if b >= 1 and (b - 1) % a.step == 0 else set()

    def fb(b):
        hit = struck(b)
        f = R.base_frame(sound, machines, t0=words[0][0], overrides=words[0][1], trigger=0 in hit)
        for t in range(1, 16):
            typ, w = words[t] if t < len(names) else (1, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for t in range(16):
            f.header(FR.NOTE, t, EC.NOTES[t % 4])
            if t and (t in hit or (t >= len(names) and b == 1)):
                f.trigger(t)
        f.put(SP.TEMPO_OFFSET, (130 if a.move == "tempo" and b >= a.at else 120) * 120)
        out = bytearray(f.to_bytes())
        for i, v in SET.items():
            if a.move == "settings" and b >= a.at and i in MOVED:
                v = MOVED[i]
            struct.pack_into("<H", out, R.PLATE_FRAME_PRE + 2 * (i - 41), v)
        return bytes(out)

    ran: list[set] = []
    held: list[dict] = []
    real = R.fixups

    def fixups(hooks=None):
        h = dict(hooks or {})
        row = {"ran": set()}
        ran.append(row["ran"])
        for k, e in enumerate(FX.EFFECTS):
            f0 = h.get(e.stock)
            h[e.stock] = (lambda k, f0: lambda r: (row["ran"].add(k), f0(r) if f0 else None))(k, f0)
        prev = h.get(dsp.PING_SW)

        def at(r):
            if prev:
                prev(r)
            w = lambda x: m2.word(r.state, x) or 0                     # noqa: E731
            held.append({"tailx": w(FX.TAILX), "tail": w(G.TAIL), "tempo": w(FX.TEMPO),
                         "age": [w(FX.rec(k) + 4 * FX.R_AGE) for k in range(3)],
                         "cost": [w(FX.rec(k) + 4 * FX.R_COST) for k in range(3)]})
        h[dsp.PING_SW] = at
        return real(h)
    R.fixups = fixups
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        img = R.Image(dk, dsp.section7(stock))
        init = R.init_on(snap, mach, img, warm=True)
        for k in range(3):                            # (as audit_lost_notes --rested: a wait of two silent blocks)
            m2.poke(init.state, FX.rec(k) + 4 * FX.R_NEED, 10 ** 9 if a.never else 2)
        init._cache = {}
        rows = A.run(init, fb, a.blocks, counts, a.entry_extra)
    out = []
    for b, r in enumerate(rows):
        h = held[b] if b < len(held) else {}
        x = {"b": b, "ran": sorted(ran[b]) if b < len(ran) else None, "held": (h.get("tailx", 0) - h.get("tail", 0)),
             "limit": r["limit"], "entry": r["entry"], "ours_end": r["ours_end"], "load": r["load"],
             "left_out": bin(r["skipmask"]).count("1"), "tempo": h.get("tempo"), "age": h.get("age"), "cost": h.get("cost")}
        out.append(x)
        print(json.dumps(x), flush=True)
    late = [x for x in out[2:] if x["load"] > 1.0]
    print("TOTAL", json.dumps({"kit": a.kit, "move": a.move, "never": a.never, "at": a.at, "entry_extra": a.entry_extra,
                               "worst_load_after_start": max(x["load"] for x in out[2:]),
                               "blocks_over_a_frame": [x["b"] for x in late],
                               "unbudgeted_runs": [(x["b"], x["ran"], x["held"]) for x in out[2:] if x["ran"] and x["held"] == 0]}))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
