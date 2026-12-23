"""Stability audit, pass 28 (F68's second half): does the guard read the sends the effects' inputs are made from in that block?

dnfw.perc.guard.fx_expect leaves a resting effect out of the voices' time when every send to it reads 0 at our entry
("stock works them out before our voices run, so an effect left out here cannot wake in it"). Measured here, on the runner:

1. which frame slots (86, 87, 88 of a track) move which send word (chorus 0x257a24, delay 0x2579d8, reverb 0x25798c, +4t);
2. block by block, with a track's send moved from 0 to X, and then from X to 0 on the block a note strikes on that track
   (the effects at rest after two silent blocks, as audit_lost_notes --rested): the send word at our entry (what the guard
   reads), the effect's input at the engine's first effect call (peak |x|), whether it ran, and what the guard held back.

    pypy scripts/audit_fx_sendtime.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--json OUT]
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
from dnfw.waverider import fxrest as FX                          # noqa: E402

T = 3                                     # the track whose send moves (TRX-CY, ours)
KIT = "TRX-BD TRX-SD TRX-CH TRX-CY".split()


def f32(bits):
    return struct.unpack("<f", struct.pack("<I", bits & 0xFFFFFFFF))[0]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--slot", type=int, default=None, help="the send's frame slot (else 86, 87 and 88 are tried first)")
    p.add_argument("--value", type=int, default=0x6000)
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args()
    kind = [EC.perc(n) for n in KIT]
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    words = [S.words(k, None) for k in kind]

    def frame(b, sends, strike):
        f = R.base_frame(sound, machines, t0=words[0][0], overrides=words[0][1], trigger=False)
        for t in range(1, 16):
            typ, w = words[t] if t < len(KIT) else (1, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for t in range(16):
            f.header(FR.NOTE, t, EC.NOTES[t % 4])
            for slot in (86, 87, 88):
                f.param(t, slot, sends(b, t, slot))
        if strike(b):
            f.trigger(T)
        return f.to_bytes()

    rows: list[dict] = []
    real = R.fixups

    def fixups(hooks=None):
        h = dict(hooks or {})
        row = {"ran": set(), "entry": {}, "inp": {}}
        rows.append(row)

        def at_entry(r, f0=h.get(dsp.PERC_SW)):
            for k, e in enumerate(FX.EFFECTS):
                row["entry"][e.name] = [m2.word(r.state, e.sends + 4 * t) or 0 for t in range(16)]
            row["entry"]["between"] = [m2.word(r.state, x) or 0 for x in (FX.CHORUS_TO_DELAY, FX.CHORUS_TO_REVERB, FX.DELAY_TO_REVERB)]
            if f0:
                f0(r)
        h[dsp.PERC_SW] = at_entry
        for k, e in enumerate(FX.EFFECTS):
            def at_call(r, e=e, f0=h.get(e.site)):
                row["inp"][e.name] = max(abs(f32(m2.word(r.state, e.inp + 4 * j) or 0)) for j in range(64))
                row.setdefault("at_call", {})[e.name] = [m2.word(r.state, e.sends + 4 * t) or 0 for t in range(16)]
                if f0:
                    f0(r)
            h[e.site] = at_call
            f1 = h.get(e.stock)
            h[e.stock] = (lambda k, f1: lambda r: (row["ran"].add(k), f1(r) if f1 else None))(k, f1)
        prev = h.get(dsp.PING_SW)

        def at_end(r):
            if prev:
                prev(r)
            row["held"] = (m2.word(r.state, FX.TAILX) or 0) - (m2.word(r.state, G.TAIL) or 0)
        h[dsp.PING_SW] = at_end
        return real(h)
    R.fixups = fixups
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    result = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        img = R.Image(dk, dsp.section7(stock))

        def scene(name, sends, strike, blocks):
            init = R.init_on(snap, mach, img, warm=True)
            for k in range(3):
                m2.poke(init.state, FX.rec(k) + 4 * FX.R_NEED, 2)
            init._cache = {}
            rows.clear()
            A.run(init, lambda b: frame(b, sends, strike), blocks, counts, 0)
            out = []
            for b, row in enumerate(rows):
                x = {"b": b, "ran": sorted(row["ran"]), "held": row.get("held"),
                     "entry_send_t": {n: hex(row["entry"][n][T]) for n in ("chorus", "delay", "reverb")},
                     "call_send_t": {n: hex(v[T]) for n, v in row.get("at_call", {}).items()},
                     "inp": {n: round(v, 7) for n, v in row["inp"].items()}}
                out.append(x)
                print(name, json.dumps(x), flush=True)
            result[name] = out
        # 1. which slot moves which word: each slot set on track T from block 3
        for slot in (86, 87, 88):
            scene(f"slot {slot}", lambda b, t, s, slot=slot: a.value if (t == T and s == slot and b >= 3) else 0,
                  lambda b: False, 6)
        slot = a.slot or 86
        # 2. 0 -> X on the strike block, the track silent before
        scene("send 0 to X on the strike", lambda b, t, s: a.value if (t == T and s == slot and b >= 8) else 0,
              lambda b: b == 8, 14)
        # 3. X -> 0 on the strike block, the track silent for six blocks before (the effects at rest despite the send)
        scene("send X to 0 on the strike", lambda b, t, s: a.value if (t == T and s == slot and b < 8) else 0,
              lambda b: b == 8, 14)
    if a.json:
        a.json.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
