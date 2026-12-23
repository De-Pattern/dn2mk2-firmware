"""How many of a busy kit's notes a player hears (2026-12-23; the sibling firmware's scoreboard, for our machines).

Twelve tracks of ours on machines of every family and four stock voices sounding, struck in a pattern. Run twice: on the
stress step's memory clock, with the guard as it is; and with the clock standing still, so the guard never lacks time: the
reference, how long each note sounds by itself. A note is LOST if it sounds on fewer than 8 blocks (5.3 ms: a tick), or under half
of what the reference has when that is less; LATE if it starts more than 2 blocks after the reference's.
A track sounds on a block if its buffer, after our machines and before stock's chain, peaks over 1e-4.

    pypy scripts/audit_lost_notes.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu --kit mixed|light|heavy
        [--blocks 200] [--step 12] [--json OUT]
"""
from __future__ import annotations

import argparse, json, pathlib, sys, tempfile  # noqa: E401

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import audit_guard_scenes as S                                   # noqa: E402
import audit_reserve as A                                        # noqa: E402
from audit_reserve import EC, FR, G, R, dsp, fx, m1, m2, m4      # noqa: E402

KITS = {"mixed": "TRX-BD TRX-SD TRX-CH TRX-CY EFM-RS PI-ML DPRO-DENS VO-6 FM+PAR ONESHOT REPITCH GRID",
        "light": "TRX-BD TRX-SD TRX-CH TRX-RS GND-SN TRX-XT FM+STAT DPRO-WAVE ONESHOT ONESHOT GRID SLICE",
        "heavy": "TRX-CY EFM-CY EFM-CB PI-SD PI-RS PI-MT DPRO-DENS DPRO-DENS VO-6 REPITCH REPITCH STRETCH"}
# the steps each track plays, of 16
PATTERN = ["x...x...x...x...", "....x.......x...", "x.x.x.x.x.x.x.x.", "x.......x.......", "..x...x...x...x.", "...x......x..x..",
           "x...............", "x.......x.......", "..x..x..x..x..x.", "x...x...x...x...", "..x.....x.....x.", "x.x...x...x.x..."]
FLOOR, TICK = 1e-4, 8


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--kit", default="mixed")
    p.add_argument("--blocks", type=int, default=200)
    p.add_argument("--step", type=int, default=12, help="blocks a sixteenth (187 at 120 BPM; short here: denser than music)")
    p.add_argument("--rested", action="store_true", help="the send effects at rest from the start, as after 11 s without a send (v1.17)")
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args()
    names = KITS.get(a.kit, a.kit).split()
    kind = [(EC.perc if n in EC.PM.NAMES else EC.smp if n in S.SM.NAMES else EC.mnm)(n) for n in names]

    def struck(b):
        if b < 1 or (b - 1) % a.step:
            return set()
        k = (b - 1) // a.step % 16
        return {t for t in range(len(names)) if PATTERN[t][k] == "x"}
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    words = [S.words(k, None) for k in kind]

    def fb(b):
        hit = struck(b)
        f = R.base_frame(sound, machines, t0=words[0][0], overrides=words[0][1], trigger=0 in hit)
        for t in range(1, 16):
            typ, w = words[t] if t < len(names) else (1, {})             # tracks past ours: WAVETONE, held
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for t in range(16):
            f.header(FR.NOTE, t, EC.NOTES[t % 4])
            if t and (t in hit or (t >= len(names) and b == 1)):
                f.trigger(t)
        return f.to_bytes()
    peaks: list[dict] = []
    real = R.fixups

    def fixups(hooks=None):
        h = dict(hooks or {})
        prev = h.get(dsp.PING_SW)

        def at(r):
            if prev:
                prev(r)
            peaks.append({t: S._peak(r.state, t) for t in range(len(names))})
        h[dsp.PING_SW] = at
        return real(h)
    R.fixups = fixups
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, _undo = R._count_memory()
    got = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        img = R.Image(dk, dsp.section7(stock))
        for label in ("free", "guarded"):
            init = R.init_on(snap, mach, img, warm=True)
            if a.rested:
                from dnfw.waverider import fxrest as FX
                for k in range(3):                                       # (a wait of two silent blocks: a run is far shorter than the real one)
                    m2.poke(init.state, FX.rec(k) + 4 * FX.R_NEED, 2)
            init._cache = {}
            scale = EC.MEM_SCALE
            peaks.clear()
            if label == "free":
                sites = EC.clock_sites
                EC.clock_sites = lambda: []                              # EMUCLK reads what it was: no time passes
                rows = []
                state, i7 = init, m2.word_reg(init, "I7")
                still = [(sw, reg) for sw, reg in sites()]
                hooks = {}
                for sw, reg in still:
                    hooks[sw] = (lambda reg: lambda r: r.state.uregs.__setitem__(fx.UREG_CODES[reg], fx.Const(EC.P)))(reg)

                def at_perc(r):
                    m2.poke(r.state, G.MARK0, EC.P)
                    m2.poke(r.state, G.AFTER, 0)
                f0 = hooks.get(dsp.PERC_SW)
                hooks[dsp.PERC_SW] = (lambda r: (at_perc(r), f0(r) if f0 else None))
                for b in range(a.blocks):
                    r = m4.unpack_call(state, fb(b), i7=i7)
                    res = fx.run(r, 8_000_000, R.fixups(hooks))
                    assert res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN, b
                    state = r
                EC.clock_sites = sites
            else:
                rows = A.run(init, fb, a.blocks, counts, 0)
            assert len(peaks) == a.blocks, (len(peaks), a.blocks)
            got[label] = [dict(x) for x in peaks]
            EC.MEM_SCALE = scale
    out, tot = {}, {"notes": 0, "lost": 0, "late": 0}
    for t, n in enumerate(names):
        hits = [b for b in range(a.blocks) if t in struck(b)]
        lost, late, notes = [], [], 0
        for i, b in enumerate(hits):
            end = min(hits[i + 1] if i + 1 < len(hits) else a.blocks, b + 40)
            ref = [c for c in range(b, end) if got["free"][c][t] > FLOOR]
            if end - b < TICK or not ref:
                continue
            own = [c for c in range(b, end) if got["guarded"][c][t] > FLOOR]
            notes += 1
            if len(own) < min(TICK, max(1, len(ref) / 2)):
                lost.append(b)
            elif own[0] - ref[0] > 2:
                late.append(b)
        out[f"{t + 1} {n}"] = {"notes": notes, "lost": len(lost), "late": len(late), "where": lost[:12]}
        tot = {"notes": tot["notes"] + notes, "lost": tot["lost"] + len(lost), "late": tot["late"] + len(late)}
        print(f"  {t + 1:2d} {n:10s} notes {notes:3d}  lost {len(lost):3d}  late {len(late):3d}", flush=True)
    first, rows = rows[0]["load"], rows[1:]                                # the first frame after start-up builds tables: apart
    load = [r["load"] for r in rows]
    over = max(r["ours_end"] - r["limit"] for r in rows)
    tot.update(kit=a.kit, first_frame_load=first, worst_load=max(load), mean_load=round(sum(load) / len(load), 3), worst_past_limit=over,
               voice_blocks_left_out=sum(bin(r["skipmask"]).count("1") for r in rows))
    P = EC.P                                                             # where a frame's time goes, in thousands of cycles
    part = {"stock_before": [r["entry"] for r in rows], "ours": [r["ours_end"] - r["entry"] for r in rows],
            "stock_after": [r["load"] * P - r["ours_end"] for r in rows]}
    tot["kcycles"] = {k: [round(sum(v) / len(v) / 1000, 1), round(max(v) / 1000, 1)] for k, v in part.items()} | {"frame": P // 1000}
    tot["limit"] = [min(r["limit"] for r in rows), max(r["limit"] for r in rows)]
    print("TOTAL", json.dumps(tot))
    if a.json:
        a.json.write_text(json.dumps({"total": tot, "tracks": out}, indent=1))


if __name__ == "__main__":
    main()
