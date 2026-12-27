"""Stability audit pass 35: where the time goes since our end mark moved after SMEAR (feat/smear c8c11247).

The build session's question (REPLY pass 34): with SMEAR's stage after the samples, F77's gate case at 8 TRX-CY ended no
note under its control (trial AP undone), where on stab/v120 as built it ended track 4 at block 9. Why?

The scene is the gate's (sharc_waverider_m5._reserve_ring): four looping stereo ONESHOT notes on tracks 0..3 (the pool's
fifth slot) struck at block 3, N TRX-CY after them struck every 4 blocks, the rest no machine of ours, on the runner's clock
with real start times (scripts/audit_late_guard.run). Per block: LIMIT, TAIL, the clock (cycles after MARK0) at the sample
part's entry, at SMEAR's entry (if the tree has it) and at ping's (the shared tail), OURS_END, and which stereo notes still
sound. --control: trial AP undone, as the gate case's control does it (the two terms 0 and the 12,000 floor back, in perc
and smp), on a tree that has AP.

    pypy scripts/audit_smear_mark.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu --perc 8 [--control]

Run it from each tree (it imports that tree's runner). A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import gc
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_late_guard as LG                            # noqa: E402
import sharc_waverider_m5 as M5                          # noqa: E402
from audit_reserve import EC, FR, G, R, SM, dsp, m1, m2, m4   # noqa: E402
from dnfw.sampler.program import V as SV                 # noqa: E402


def control_objects(real, full: bool = False):
    """trial AP undone, as sharc_waverider_m5._reserve_ring's control; FULL: and the stereo voices' own floor too (perc.asm's
    second load of SMP_IDLE_FLOOR, `R8 = 0x1f40;` in perc.program's stereo figure, which that control leaves at 8,000)"""
    work = pathlib.Path(tempfile.mkdtemp(dir=R.OUT))
    ins = lambda line: M5.sharc_object.load_bytes(M5.m3._selas_line(line, work)[0])     # noqa: E731
    swap = {ins(f"R12 = {G.SMP_WRAP_RES:#x};") + ins("R13 = R13 + R12;"): ins("R12 = 0x0;") + ins("R13 = R13 + R12;"),
            ins(f"R11 = {G.SMP_ENTRY_RES:#x};") + ins("R10 = PASS R10;"): ins("R11 = 0x0;") + ins("R10 = PASS R10;")}
    floors = {"perc": (ins(f"R12 = {G.SMP_IDLE_FLOOR:#x};"), ins("R12 = 0x2ee0;")),
              "smp": (ins(f"R10 = {G.SMP_IDLE_FLOOR:#x};"), ins("R10 = 0x2ee0;"))}
    if full:
        floors["perc2"] = (ins(f"R8 = {G.SMP_IDLE_FLOOR:#x};"), ins("R8 = 0x2ee0;"))

    def zero():
        o = dict(real())
        for a_, z_ in swap.items():
            assert o["perc"].count(a_) >= 1
            o["perc"] = o["perc"].replace(a_, z_)
        for n_, (a_, z_) in floors.items():
            n_ = n_.rstrip("2")
            assert o[n_].count(a_) == 1, (n_, o[n_].count(a_))
            o[n_] = o[n_].replace(a_, z_)
        return o
    return zero


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--perc", type=int, default=8)
    ap.add_argument("--blocks", type=int, default=26)
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--full", action="store_true", help="with --control: the stereo voices' floor back to 12,000 too")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    M5.fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    real = dsp.objects
    if a.control:
        dsp.objects = control_objects(real, a.full)
    try:
        img = R.Image(dk, dsp.section7(stock))
    finally:
        dsp.objects = real
    one, trx, strike, nst, nperc = SM.TYPE_OF["ONESHOT"], EC.perc("TRX-CY"), 3, 4, a.perc
    ssw = R.smp_words({SM.SAMP_REC: 5, SM.PLAY_REC: 64})

    def fb(b):
        f = R.base_frame(sound, machines, t0=one, overrides=ssw, trigger=b == strike)
        for t in range(1, 16):
            typ, w = (one, ssw) if t < nst else (EC.words_of(trx) if t < nst + nperc else (4, {}))
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
            f.header(FR.NOTE, t, 0x3C00 if t < nst else EC.NOTES[t % 4])
            if (t < nst and b == strike) or (nst <= t < nst + nperc and b % 4 == 1):
                f.trigger(t)
        return f.to_bytes()

    counts, undo = R._count_memory()
    marks: dict[str, int] = {}
    smear_sw = getattr(dsp, "SMEAR_SW", None)
    sites = {dsp.SMP_SW: "at_smp", dsp.PING_SW: "at_ping", **({smear_sw: "at_smear"} if smear_sw else {})}

    def stamp(name):
        def at(r):
            marks[name] = int(getattr(r, "steps_n", 0) + EC.MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))
        return at
    real_fixups, real_call = R.fixups, m4.unpack_call

    def fixups(hooks=None):
        h = dict(hooks or {})
        for sw, name in sites.items():
            h[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(h[sw], stamp(name)) if sw in h else stamp(name)
        return real_fixups(h)
    per_block, last = [], []

    def call(state, frame, i7=None):
        if last:
            per_block.append(snap_words(last[0].state))
        marks.clear()
        r_ = real_call(state, frame, i7=i7)
        last[:] = [r_]
        return r_

    def snap_words(st):
        w = lambda x: m2.word(st, x) or 0                 # noqa: E731
        return {**dict(marks), "tail": w(G.TAIL), "limit_w": w(G.LIMIT), "limit_perc": w(G.LIMIT_PERC), "reserve": w(G.RESERVE),
                "ours_end": (w(G.OURS_END) - w(G.MARK0)) & 0xFFFFFFFF,
                "on": [1 if w(dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["on"]) else 0 for t in range(nst)]}
    R.fixups, m4.unpack_call = fixups, call
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            init._cache = {}
            M5_stereo_pool(init.state)
            rows = LG.run(init, fb, a.blocks, counts, 0.0, False)
            per_block.append(snap_words(last[0].state))
    finally:
        R.fixups, m4.unpack_call = real_fixups, real_call
        undo()
    out = []
    ended = {}
    for b, (row, w) in enumerate(zip(rows, per_block, strict=True)):
        if b > strike:
            for t, on in enumerate(w["on"]):
                if not on and t not in ended:
                    ended[t] = b
        smp_t = (w.get("at_smear", w.get("at_ping", 0)) - w.get("at_smp", 0)) if "at_smp" in w else None
        smr_t = (w["at_ping"] - w["at_smear"]) if "at_smear" in w and "at_ping" in w else None
        out.append({"b": b, "limit": row["limit"], "tail": w["tail"], "skips": row["skips"], "lost": row["lost"],
                    "at_smp": w.get("at_smp"), "smp_time": smp_t, "smear_time": smr_t, "ours_end": w["ours_end"],
                    "limit_minus_end": row["limit"] - w["ours_end"], "on": w["on"]})
        print(f"b{b:2d} LIMIT {row['limit']:7,} TAIL {w['tail']:7,} at_smp {w.get('at_smp', 0):7,} smp {smp_t or 0:6,} "
              f"smear {smr_t if smr_t is not None else '-':>6} end {w['ours_end']:7,} (LIMIT-end {row['limit'] - w['ours_end']:7,}) "
              f"skips {row['skips']:3d} on {w['on']}", flush=True)
    print(f"ended: {ended}; PERC left out from the strike: {rows[-1]['skips'] - rows[strike + 1]['skips']}; lost {rows[-1]['lost']}")
    if a.json:
        a.json.write_text(json.dumps({"perc": nperc, "control": a.control, "full": a.full, "ended": ended, "rows": out}, indent=1))
    gc.collect()


def M5_stereo_pool(state) -> None:
    """the pool's fifth slot: BEAT on the left, the same a quarter later on the right (as the gate case)"""
    import struct
    from dnfw.sampler import live as SL
    pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
    at_ = dsp.SMP_POOL_DDR + 0x100000
    for k, x in enumerate(pcm):
        m2.poke(state, at_ + 4 * k, (x & 0xFFFF) | (pcm[(k + len(pcm) // 4) % len(pcm)] & 0xFFFF) << 16)
    rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
    for k, w in enumerate((at_, len(pcm), rate, SM.FMT_I16S)):
        m2.poke(state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
    m2.poke(state, dsp.SMP_POOL_DDR + 4, 5)


if __name__ == "__main__":
    main()
