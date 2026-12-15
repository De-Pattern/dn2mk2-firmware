"""Stability audit (docs/qa/STABILITY-AUDIT.md, F6 and Q-D-17): what a voice does with a large but
FINITE value in its state. The output guard (dnfw.perc.program.out_guard) wipes a voice only on a
non-finite sample; this asks whether anything else brings a voice back: time, or its next note.

One PERC voice on track 0, its machine never changing. A note at block 1; at block POKE the chosen
words are overwritten with VALUE (a float); further notes at the blocks given. Per block: the peak
of the voice's buffer as our code left it, and the guard's wipe count. A control run without the
poke gives the clean peaks.

    pypy scripts/audit_runaway.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --machines PI-HH,TRX-BD [--where delay|md|state] [--value 1e6] [--blocks 40] [--json out.json]

where: delay = the slot's 2,048 P-I delay-line words; md = the machine's 96 state words (S);
state = the 32 PERC state words past `on` (the track effects' filters among them).
A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4, PM, PP, V   # noqa: E402
from dnfw.md import core as MDK                    # noqa: E402
from dnfw.perc import guard as G                    # noqa: E402

NOTES_AT = (1, 16, 28)


def f32(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def targets(where: str) -> list[int]:
    if where == "delay":
        return [dsp.MD_DELAY_DDR + 4 * i for i in range(MDK.PI_DELAY_WORDS)]
    if where == "md":
        return [dsp.MD_STATE_L2 + 4 * (MDK.S0 + i) for i in range(MDK.NS)]
    return [dsp.PERC_STATE_DM + 4 * i for i in range(1, 32)]


def run(init, fb, blocks: int, poke_at: int | None, addrs: list[int], value: float) -> list[dict]:
    blk = {"b": 0}
    rows = []
    tap = {}

    def at_perc(r):
        if blk["b"] == poke_at:
            for a in addrs:
                m2.poke(r.state, a, f32(value))

    def at_ping(r):
        buf = m2.word(r.state, PP.BUFFERS) or 0
        tap["out"] = [V.bits_f32(m2.word(r.state, buf + 4 * i) or 0) for i in range(32)]
    state = init
    i7 = m2.word_reg(init, "I7")             # every block on the same stack top: a run past about 350 blocks needs it
    for b in range(blocks):
        blk["b"] = b
        f = R.fixups({dsp.PERC_SW: at_perc, dsp.PING_SW: at_ping})
        r = m4.unpack_call(state, fb(b), i7=i7)
        res = fx.run(r, 8_000_000, f)
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            raise SystemExit(f"block {b}: the run stopped")
        out = tap.get("out", [0.0] * 32)
        finite = all(x == x and abs(x) != float("inf") for x in out)
        rows.append({"b": b, "peak": max(abs(x) for x in out) if finite else None,
                     "blown": m2.word(r.state, G.BLOWN_COUNT) or 0})
        state = r
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--machines", default="PI-HH,TRX-BD")
    ap.add_argument("--where", default="delay", choices=("delay", "md", "state"))
    ap.add_argument("--value", type=float, default=1e6)
    ap.add_argument("--poke", type=int, default=6)
    ap.add_argument("--blocks", type=int, default=40)
    ap.add_argument("--abuse", type=int, default=0, help="no poke: strike every block until this block, knobs moving")
    ap.add_argument("--abuse-knobs", default="random", choices=("random", "top"))
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--notes", default="1,16,28")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    global NOTES_AT
    NOTES_AT = tuple(int(x) for x in a.notes.split(","))
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, m2mach, img, warm=True)
        for name in a.machines.split(","):
            from dnfw.mnm import machines as MM           # noqa: PLC0415
            k = PM.NAMES.index(name) if name in PM.NAMES else None
            typ = None if k is not None else next(t for t, j in PP.MNM_TYPES.items() if MM.NAMES[j] == name)

            def fb(b, k=k, typ=typ):
                if typ is not None:                       # a Monomachine machine (VO-6 uses the P-I delay area too)
                    return R.base_frame(sound, machines, t0=typ, overrides=R.mnm_words(PP.MNM_TYPES[typ]),
                                        trigger=b in NOTES_AT).to_bytes()
                return R.base_frame(sound, machines, overrides=R.perc_words(k), trigger=b in NOTES_AT).to_bytes()
            clean = run(init, fb, a.blocks, None, [], 0.0)
            if a.abuse:
                # no poke: the voice struck every block until block ABUSE with its knobs and track effects
                # at random (seeded) or all at the top, then left alone and played as in the clean run
                import random
                tail = slice(a.blocks - 10, a.blocks)
                cm = sum(x["peak"] or 0 for x in clean[tail]) / 10
                out[name] = {"clean": clean, "seeds": {}}
                print(f"== {name}: struck every block to block {a.abuse}, knobs {a.abuse_knobs}; notes at {NOTES_AT}; "
                      f"clean mean peak of the last 10 blocks {cm:.3f}")
                for seed in (int(x) for x in a.seeds.split(",")):
                    rng = random.Random(seed)
                    sets = [([rng.random() for _ in range(8)], [rng.random() for _ in range(7)])
                            if a.abuse_knobs == "random" else ([1.0] * 8, [1.0] * 7) for _ in range(a.abuse)]

                    def fb2(b, k=k, sets=sets):
                        if 1 <= b < a.abuse:
                            pp, fxv = sets[b]
                            return R.base_frame(sound, machines, overrides=R.perc_words(k, pp, fxv), trigger=True).to_bytes()
                        return fb(b)
                    hit = run(init, fb2, a.blocks, None, [], 0.0)
                    out[name]["seeds"][seed] = hit
                    pk = [x["peak"] for x in hit]
                    hm = sum(x or 0 for x in pk[tail]) / 10
                    print(f"   seed {seed:3d}: highest peak {max(x for x in pk if x is not None):6.3g}; blocks at the clamp "
                          f"{sum(1 for x in pk if x is not None and x >= 7.99)}; non-finite blocks {sum(1 for x in pk if x is None)}; "
                          f"wipes {hit[-1]['blown']}; last-10 mean peak {hm:.3f} ({hm / max(cm, 1e-9):.2f} x clean)")
                    sys.stdout.flush()
                continue
            hit = run(init, fb, a.blocks, a.poke, targets(a.where), a.value)
            out[name] = {"clean": clean, "poked": hit}

            def show(rows):
                return " ".join("NaN" if x["peak"] is None else f"{x['peak']:.3g}" for x in rows)
            print(f"== {name}: {a.where} words set to {a.value:g} at block {a.poke}; notes at {NOTES_AT}")
            back = next((b for b in range(a.poke, a.blocks - 9)
                         if all(x["peak"] is not None and abs(x["peak"] - y["peak"]) <= 0.02
                                for x, y in zip(hit[b:b + 10], clean[b:b + 10]))), None)
            print(f"   back to the clean run (ten blocks within 0.02 of its peaks) from block {back}")
            print(f"   clean peaks: {show(clean)}")
            print(f"   poked peaks: {show(hit)}")
            print(f"   wipes recorded: {hit[-1]['blown']} (clean {clean[-1]['blown']}); blocks at the +-8 clamp: "
                  f"{sum(1 for x in hit if x['peak'] is not None and x['peak'] >= 7.99)}; "
                  f"last block poked/clean: {hit[-1]['peak']} / {clean[-1]['peak']}")
            sys.stdout.flush()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
