"""Stability audit, pass 43: where SMEAR's unguarded NaN goes after the track (F97's reach): stock's send effects.

Pass 42 (F97) measured SMEAR's NaN to the track's buffer and stock's amp stage, and left the send effects unmeasured: v0.33's
incident (a NaN in a feedback state of the send effects silenced every track until a restart) is why PERC's and the sample voices'
output guards exist. The effects' settings are in the frame as the runner's own `fxrest` step's SET. NOTE (measured here): the
words at each effect's `sends` (dnfw.waverider.fxrest) are the targets the guard reads, not stock's audio gains: poked to 0.5 at
PERC's entry, or at sw 0x1c1832 where stock's send mix reads them, or at the pan stage's end (sw 0x1c9b33) (--send-at), a clean SMEAR note still reaches none of the
effects' inputs (exactly 0: DN); nor do frame indices 86..88 at 0x7F00 (--frame-sends) or the 16 voices' words at 0x254DB4 /
0x254F74 / 0x254BF4 + 0x1C v (--gain-poke): probes, no effect. (scripts/audit_send_probe.py: the inputs are written by the loop at
sw 0x1c1884..0x1c18a9, 15 passes a block, from per-voice buffers at 0x257eec, 0x257f6c, 0x257fe8, ...) Every scene here is
therefore one with track 0's sends at 0, as the default sound has them. The runner hears the send effects since v1.17
(`sharc_dn2_fixups.G12_FX_SITES`); it does not run the master mix, so what reaches the outputs is read at each effect's output.

The runner's warm start, settled first for SETTLE blocks with no note (stock's smoothing of the delay's time: 18,645 frames at
the warm start, 8,457 after 300 blocks, still gliding), then each scene from that state. SMEAR on track 0 plays slot 40 (SAMP 41), float32,
6,000 frames, its words 40..71 NaN, made clean at block CLEAN, a new note at CLEAN + 4 (stock's track stage clears at a note):

  D1  SMEAR PLAY (BLND 0): each effect's input and output, non-finite samples a block, to the run's end; the delay's two lines'
      non-finite words at the end (and at CLEAN)
  D2  the same, the delay's FEEDBACK 0
  D0  control: ONESHOT (the sample machine, its output guard) on the same words, the same sends
  DN  control: SMEAR on clean words, the same sends (the effects finite, the echo heard)
  D3  D1, the guard's targets at 0 too (D1 is already a scene with no send in audio terms; see the NOTE)
  D1r, D0r  D1 and D0 on words of 1e30 (a finite runaway): with the sends at 0 they show nothing of the effects; not run in pass 43

    pypy scripts/audit_smear_sends.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--only D1,D0] [--json out]

A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import struct
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
import audit_cost_blocks as ACB                     # noqa: E402
from dnfw.waverider import dsp                      # noqa: E402
from dnfw.waverider import fxrest as FX             # noqa: E402

m2, m3, SM, FR, V = R.m2, R.m3, R.SM, R.FR, R.V
NAN = 0x7FC00000
HALF = 0x3F000000
LINE, LINE_N, TIME = (0x80059230, 0x80259230), 524_288, 0x8045936C      # the delay's two lines and its smoothed time (step_fxrest)
SET = {25: 0, 26: 0x2000, 27: 0, 28: 0x4000, 29: 0, 30: 0, 31: 0x7F00,                  # chorus, depth 0 (step_fxrest's SET)
       32: 0x0100, 33: 0, 34: 0x4000, 35: 0x4000, 36: 0, 37: 0x7F00, 38: 0, 39: 0x7F00,  # delay, a short time
       41: 0, 42: 0x6000, 43: 0x4000, 44: 0x4000, 45: 0, 46: 0x7F00, 47: 0x7F00}         # reverb
E3 = FX.EFFECTS
SEND_AT: list = []                         # --send-at PC: poke track 0's send words there too (stock's send mix)
GAIN_POKE: list = []                       # --gain-poke: addresses poked to 0.5 at PERC's entry (a probe)
FRAME_SENDS: dict = {}                     # --frame-sends: track 0's parameter index -> word
PLATE_IN = 0x80058778                      # docs/plate-reverb.md: wr_plt reads the stock input stage's 32 mono samples here


def f2w(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def finite_w(w: int) -> bool:
    return ((w >> 23) & 0xFF) != 0xFF


def line_scan(st) -> dict:
    bad, big, peak = 0, 0, 0.0
    for base in LINE:
        for i in range(LINE_N):
            w = m2.word(st, base + 4 * i) or 0
            if not finite_w(w):
                bad += 1
            else:
                x = abs(V.bits_f32(w))
                peak = max(peak, x)
                big += x > 1.0
    return {"nonfinite": bad, "over_1": big, "peak": peak}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=160)
    ap.add_argument("--settle", type=int, default=300)
    ap.add_argument("--clean", type=int, default=20)
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--only", default="D1,D2,D0,DN")
    ap.add_argument("--frame-sends", default="", help="IDX=WORD,... track 0's parameters in the frame (its sends)")
    ap.add_argument("--gain-poke", default="")
    ap.add_argument("--send-at", default="")
    ap.add_argument("--no-scan", action="store_true", help="skip the delay lines' scans (2 x 524,288 words)")
    a = ap.parse_args()
    SEND_AT.extend(int(x, 0) for x in filter(None, a.send_at.split(",")))
    GAIN_POKE.extend(int(x, 0) for x in filter(None, a.gain_poke.split(",")))
    for kv in filter(None, a.frame_sends.split(",")):
        k, v = kv.split("=")
        FRAME_SENDS[int(k)] = int(v, 0)
    from dnfw.smear import params as SPA      # noqa: PLC0415
    P0 = dsp.SMP_POOL_DDR
    ONE = SM.TYPE_OF["ONESHOT"]
    at_st = P0 + SM.REC_OFFSET + 0x40000
    entry = P0 + 8 + 16 * 40
    bad = range(40, 72)
    out = {"settle": a.settle, "blocks": a.blocks, "clean": a.clean}
    R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = ACB.setup(a.image, a.digikit, pathlib.Path(tmp))

        def frame(b, kn, kind, trigs, setx):
            if kind == SPA.SMEAR_TYPE:
                words = R.smear_words(kn)
            else:
                words = R.smp_words({SM.SAMP_REC: kn.get("SAMP", 41)})
            f = R.base_frame(sound, machines, t0=kind, trigger=False, overrides=words)
            f.header(FR.MACHINE, 0, kind)
            f.header(FR.NOTE, 0, 0x3C00)
            for slot, w in words.items():
                f.param(0, slot, w)
            if b in trigs:
                f.trigger(0, masks=(34,))
            fb = bytearray(f.to_bytes())
            for idx in FRAME_SENDS:                  # the track's own sends, in the frame (when asked)
                f.param(0, idx, FRAME_SENDS[idx])
            for i, v in setx.items():
                struct.pack_into("<H", fb, R.PLATE_FRAME_PRE + 2 * (i - 41), v)
            return bytes(fb)

        def run(start, n, kn, kind, trigs, setx, words_bad=range(0), clean_at=None, sends=(0, 1, 2), label="", scan_at=(), bad_w=NAN):
            pv = {"b": -1}
            rows = []
            scans = {}

            def dispatch(r):
                pv["b"] += 1
                b = pv["b"]
                st = r.state
                rows.append({"inp": [0, 0, 0], "out": [0, 0, 0], "out_peak": [0.0, 0.0, 0.0], "ran": [], "buf_bad": 0})
                for k in range(8):
                    m2.poke(st, SM.TRK_ROUTE + 4 * k, (2 * k) | (2 * k + 1) << 16)
                if b == 0:
                    for i in range(6000):
                        x = 0.25 * math.sin(i / 9) + 0.12 * math.sin(i / 23 + 1)
                        m2.poke(st, at_st + 4 * i, bad_w if i in words_bad else f2w(x))
                    for k, w in enumerate((at_st, 6000, 0x3F800000, SM.FMT_F32)):
                        m2.poke(st, entry + 4 * k, w)
                    m2.poke(st, P0 + 4, 127)
                if clean_at is not None and b == clean_at:
                    for i in words_bad:
                        x = 0.25 * math.sin(i / 9) + 0.12 * math.sin(i / 23 + 1)
                        m2.poke(st, at_st + 4 * i, f2w(x))

            def at_perc(r):
                for k, e in enumerate(E3):
                    m2.poke(r.state, e.sends, HALF if k in sends else 0)       # track 0's send to each
                for base in GAIN_POKE:                       # --gain-poke: voice 0's word at each base (a probe)
                    m2.poke(r.state, base, HALF)

            def after(r):
                buf = m2.word(r.state, R.PP.BUFFERS) or 0
                rows[-1]["buf_bad"] = sum(not finite_w(m2.word(r.state, buf + 4 * k) or 0) for k in range(R.BLOCK))

            hooks = {m3.DISPATCH: dispatch, dsp.PERC_SW: at_perc, dsp.PING_SW: after}
            if SEND_AT:                                      # --send-at: the sends poked where stock's send mix reads them
                hooks[SEND_AT[0]] = lambda r: [m2.poke(r.state, e.sends, HALF if k in sends else 0) for k, e in enumerate(E3)]
            for k, e in enumerate(E3):
                def at_call(r, k=k, e=e):
                    ws = [m2.word(r.state, e.inp + 4 * j) or 0 for j in range(64)]
                    rows[-1]["inp"][k] = sum(not finite_w(w) for w in ws)
                    rows[-1].setdefault("inp_peak", [0.0, 0.0, 0.0])[k] = max((abs(V.bits_f32(w)) for w in ws if finite_w(w)), default=0.0)
                    rows[-1].setdefault("send0", [0, 0, 0])[k] = m2.word(r.state, e.sends) or 0
                hooks[e.site] = at_call
                hooks[e.stock] = lambda r, k=k: rows[-1]["ran"].append(k)
                for q in range(7, 12):
                    def at_out(r, k=k, e=e):
                        row = rows[-1]
                        if ("o%d" % k) in row:
                            return
                        ws = [m2.word(r.state, e.out + 4 * j) or 0 for j in range(64)]
                        row["o%d" % k] = 1
                        row["out"][k] = sum(not finite_w(w) for w in ws)
                        row["out_peak"][k] = max((abs(V.bits_f32(w)) for w in ws if finite_w(w)), default=0.0)
                        hw = [m2.word(r.state, e.heard + 4 * j) or 0 for j in range(64)]
                        row.setdefault("heard", [0, 0, 0])[k] = sum(not finite_w(w) for w in hw)
                        if k == 2:                       # the plate's own input (the stock input stage's 32 mono samples)
                            pw = [m2.word(r.state, PLATE_IN + 4 * j) or 0 for j in range(32)]
                            row["plate_in"] = sum(not finite_w(w) for w in pw)
                    hooks[e.site + q] = at_out
            t0 = time.time()
            rr = R.run_blocks(start, lambda b: frame(b, kn, kind, trigs, setx), n, extra_hooks=hooks)
            amp = rr.get("amp_out", [])
            res = {"ok": rr["ok"], "halt": rr.get("halt"), "blocks": len(rows), "wall_s": round(time.time() - t0, 1),
                   "smear_or_voice_buffer_nonfinite_blocks": [b for b, x in enumerate(rows) if x["buf_bad"]],
                   "amp_out_nonfinite_blocks": sorted({k // R.BLOCK for k, x in enumerate(amp) if not math.isfinite(x)}),
                   "amp_out_peak": max((abs(x) for x in amp if math.isfinite(x)), default=0.0),
                   "amp_out_peaks_last": [round(max((abs(x) for x in amp[R.BLOCK * k:R.BLOCK * (k + 1)] if math.isfinite(x)), default=0.0), 5)
                                          for k in range(max(0, len(amp) // R.BLOCK - 4), len(amp) // R.BLOCK)],
                   "effects": {}}
            for k, e in enumerate(E3):
                res["effects"][e.name] = {
                    "input_nonfinite_blocks": [b for b, x in enumerate(rows) if x["inp"][k]],
                    "output_nonfinite_blocks": [b for b, x in enumerate(rows) if x["out"][k]],
                    "output_nonfinite_samples": sum(x["out"][k] for x in rows),
                    "output_peaks": [round(x["out_peak"][k], 5) for x in rows],
                    "input_peaks": [round(x.get("inp_peak", [0.0] * 3)[k], 5) for x in rows],
                    "track0_send_word": [hex(x.get("send0", [0] * 3)[k]) for x in rows][-1:],
                    "ran_blocks": sum(1 for x in rows if k in x["ran"]),
                    "heard_nonfinite_blocks": [b for b, x in enumerate(rows) if x.get("heard", [0, 0, 0])[k]]}
            res["plate_input_nonfinite_blocks"] = [b for b, x in enumerate(rows) if x.get("plate_in")]
            if rr["ok"]:
                res["delay_time_frames_at_end"] = V.bits_f32(m2.word(rr["state"].state, TIME) or 0)
                if not a.no_scan:
                    res["delay_lines_at_end"] = line_scan(rr["state"].state)
            print(f"  {label}: ok {res['ok']} {res['blocks']} blocks {res['wall_s']} s; voice buffer non-finite "
                  f"{compact(res['smear_or_voice_buffer_nonfinite_blocks'])}; amp out non-finite {compact(res['amp_out_nonfinite_blocks'])}, its finite peak {res['amp_out_peak']:.4g}, last {res['amp_out_peaks_last']}",
                  flush=True)
            for name, v in res["effects"].items():
                print(f"     {name}: input non-finite {compact(v['input_nonfinite_blocks'])}; output non-finite "
                      f"{compact(v['output_nonfinite_blocks'])} ({v['output_nonfinite_samples']} samples); ran {v['ran_blocks']}; "
                      f"last peaks {v['output_peaks'][-4:]} (input {v['input_peaks'][-4:]}, track 0's send word {v['track0_send_word']}); its 'heard' words non-finite {compact(v['heard_nonfinite_blocks'])}", flush=True)
            print(f"     the plate's input non-finite {compact(res['plate_input_nonfinite_blocks'])}", flush=True)
            if "delay_lines_at_end" in res:
                print(f"     delay lines at the end: {res['delay_lines_at_end']}; its time {res['delay_time_frames_at_end']:.1f} frames",
                      flush=True)
            return res, rr

        # the settled start: no note, the settings as SET, SETTLE blocks (stock's smoothing of the delay time ends)
        t0 = time.time()
        st = R.run_blocks(init, lambda b: frame(b, dict(BLND=0, SPD=80, SAMP=41), SPA.SMEAR_TYPE, (), SET), a.settle)
        if not st["ok"]:
            raise SystemExit(f"settle failed: {st.get('halt')}")
        settled = st["state"]
        out["settled_delay_time_frames"] = V.bits_f32(m2.word(settled.state, TIME) or 0)
        print(f"settled ({a.settle} blocks, {time.time() - t0:.0f} s): the delay's time {out['settled_delay_time_frames']:.1f} frames",
              flush=True)
        if not a.no_scan:
            out["settled_delay_lines"] = line_scan(settled.state)
            print(f"  the settled delay lines: {out['settled_delay_lines']}", flush=True)
        n, c = a.blocks, a.clean
        play = dict(BLND=0, SPD=80, SAMP=41)
        only = set(a.only.split(","))
        if "D1" in only:
            out["D1 SMEAR PLAY on NaN words, sends 0.5 to all three"], _ = run(
                settled, n, play, SPA.SMEAR_TYPE, (1, c + 4), SET, words_bad=bad, clean_at=c, label="D1 SMEAR PLAY, NaN words")
        if "D2" in only:
            s2 = dict(SET)
            s2[35] = 0
            out["D2 the same, the delay's FEEDBACK 0"], _ = run(
                settled, n, play, SPA.SMEAR_TYPE, (1, c + 4), s2, words_bad=bad, clean_at=c, label="D2 FEEDBACK 0")
        if "D0" in only:
            out["D0 control: ONESHOT on the same NaN words, the same sends"], _ = run(
                settled, n, dict(SAMP=41), ONE, (1, c + 4), SET, words_bad=bad, clean_at=c, label="D0 ONESHOT, NaN words")
        if "D3" in only:
            out["D3 D1 with no send at all"], _ = run(
                settled, n, play, SPA.SMEAR_TYPE, (1, c + 4), SET, words_bad=bad, clean_at=c, sends=(), label="D3 no sends")
        if "D1r" in only:
            out["D1r SMEAR PLAY on 1e30 words, sends 0.5 to all three"], _ = run(
                settled, n, play, SPA.SMEAR_TYPE, (1, c + 4), SET, words_bad=bad, clean_at=c, bad_w=f2w(1e30), label="D1r 1e30 words")
        if "D0r" in only:
            out["D0r control: ONESHOT on 1e30 words, the same sends"], _ = run(
                settled, n, dict(SAMP=41), ONE, (1, c + 4), SET, words_bad=bad, clean_at=c, bad_w=f2w(1e30), label="D0r ONESHOT 1e30")
        if "DN" in only:
            out["DN control: SMEAR PLAY on clean words, the same sends"], _ = run(
                settled, n, play, SPA.SMEAR_TYPE, (1, c + 4), SET, label="DN SMEAR PLAY, clean")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1, default=str))
    return 0


def compact(xs: list[int]) -> str:
    if not xs:
        return "none"
    runs, s, p = [], xs[0], xs[0]
    for x in xs[1:]:
        if x != p + 1:
            runs.append((s, p))
            s = x
        p = x
    runs.append((s, p))
    return ", ".join(f"{u}" if u == v else f"{u}..{v}" for u, v in runs)


if __name__ == "__main__":
    raise SystemExit(main())
