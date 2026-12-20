"""Stability audit pass 21 (the build session's addendum of 2026-12-19 17:20 ET on `exp/smprest`): what stock's chain
leaves of each ringing sample in the gate's F36 scene, block by block, and whether the frames' trigger is what ends them.

The gate's `scenes` step strikes a sample track by setting all four trigger masks of the frame (frame bytes 34, 36, 38,
40: `frame.Frame.trigger`) on the strike block and none after. Mask 34 is the note; mask 36 alone releases stock's amp
(pass 18, F48's park). This runs one of the gate's own scene cases and logs, at every block's start (the state after the
last block's chain), for each sample track:

  post  the peak of its track buffer as the chain left it (what PERC's entry reads for the quiet count: perc.program.mnm_ages)
  rest  its quiet count (MNM_SCRATCH + RESTS_OFF + 4t), and GATE (MNM_SCRATCH + GATE_OFF + 4t, `exp/smprest` only:
        1 when the voice's own block, before the chain, peaked under -60 dB)
  on    its sample voice's `on` word

--held 1 sets the strike's masks 34, 38 and 40 for the sample tracks but not 36, so their notes are held through the scene
(as a trig longer than the scene, which a unit's 1/16 trig at 120 BPM, 187 blocks, almost is). Our other tracks keep the
scene's trigger. --release-at B (with --held 1) sends mask 36 alone on block B: a trig's end.

    cd <worktree> && ../pypy-venv/bin/python scripts/audit_smprest_chain.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu --held 0 [--case "steady after=TRX-CH samples=6 load=1 change=10"] [--blocks 235]

Prints the F36 result as the gate computes it (`ended`: `on` 1 at block CHANGE and 0 at the end; sample voice-blocks
left out) and one line a track every --every blocks. Data: --json.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_guard_scenes as S                                   # noqa: E402
import audit_reserve as A                                        # noqa: E402
from audit_reserve import FR, PP, R, dsp, m1, m2, m4             # noqa: E402
from dnfw.sampler.program import V as SV                         # noqa: E402

RING, HELD, RELEASE_AT, LOG, BLOCK_NO = (), False, None, [], [0]
GATE_OFF = getattr(PP, "GATE_OFF", None)
SCR = PP.MNM_SCRATCH
_orig_trigger = FR.Frame.trigger
_orig_frames = S.frames


def _trigger(self, track, masks=FR.TRIG_MASKS, on=True):
    if HELD and track in RING and on:
        masks = tuple(m for m in masks if m != 36)
    return _orig_trigger(self, track, masks, on)


FR.Frame.trigger = _trigger


def _frames(*args, **kw):
    fb = _orig_frames(*args, **kw)

    def wrapped(b):
        data = fb(b)
        if HELD and RELEASE_AT is not None and b == RELEASE_AT:
            f = FR.Frame()
            f.data[:] = data
            for t in RING:
                _orig_trigger(f, t, masks=(36,))
            data = f.to_bytes()
        return data
    return wrapped


def nans(st, t) -> int:
    """how many of track T's 32 buffer words are NaN or infinite (S._peak skips them, so a NaN block reads as 0)"""
    q, n = m2.word(st, PP.BUFFERS + 4 * t) or 0, 0
    for k in range(32):
        w = (m2.word(st, q + 4 * k) or 0) & 0x7F800000
        n += w == 0x7F800000
    return n


def db(x: float) -> float:
    return 20 * math.log10(x) if x > 0 else -999.0


_keep = S.keep_smp


def logging_keep(state, frame, i7=None):
    st = getattr(state, "state", state)
    row = {}
    for t in RING:
        row[t] = {"post": S._peak(st, t), "nan": nans(st, t),
                  "rest": m2.word(st, SCR + PP.RESTS_OFF + 4 * t) or 0,
                  "gate": (m2.word(st, SCR + GATE_OFF + 4 * t) or 0) if GATE_OFF is not None else None,
                  "on": m2.word(st, dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["on"]) or 0}
    LOG.append(row)
    return _keep(state, frame, i7=i7)


def main() -> None:
    global RING, HELD, RELEASE_AT
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--case", default="steady after=TRX-CH samples=6 load=1 change=10")
    ap.add_argument("--blocks", type=int, default=235)
    ap.add_argument("--held", type=int, default=0)
    ap.add_argument("--release-at", type=int, default=None)
    ap.add_argument("--every", type=int, default=10)
    ap.add_argument("--same-note", type=int, default=0, help="1: every track's trig note 60 (frames(same_note=True), as the "
                    "loops scene); 0: the scene's notes 60, 64, 67, 72 by track order")
    ap.add_argument("--load", type=int, default=0, help="1: run the loader's packets as audit_guard_scenes.py's main does "
                    "(S.LOAD = CHANGE); 0 (default): as the gate's scenes step runs the case, which never sets S.LOAD")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    HELD, RELEASE_AT = bool(a.held), a.release_at
    m4.unpack_call = logging_keep
    S.frames = _frames
    dk = m1.Digikit(a.digikit)
    S.fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, undo = R._count_memory()
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            c = S.case(a.case, argparse.Namespace(blocks=a.blocks, quiet=True))
            tr, ring, kinds, struck = S.scene(c)
            RING = ring
            A.PERC_T, A.MNM_T = tr, ()
            for x in (S.SMP_COSTS, S.SMP_ON, S.SMP_POS, S.BUFS, S.VDONE, S.SLOTS_USED, LOG):
                x.clear()
            S.WATCH = ()
            S.VERIFY = (c.change, c.verify) if c.verify else None
            S.REC = None
            S.LINK = c.change if c.link else None
            S.LOAD = c.change if (c.load and a.load) else None
            rows = A.run(init, S.frames(sound, machines, kinds, struck, c.scene == "loops" or bool(a.same_note)), c.blocks, counts, c.extra)
            res = S.report(rows, tr, ring, struck, c)
    finally:
        undo()
    first, last = S.SMP_ON[c.change], S.SMP_ON[-1]
    ended = [t + 1 for t in ring if first[t] and not last[t]]
    print(f"== {a.case} held={int(HELD)} release_at={RELEASE_AT} load={a.load} same_note={a.same_note} ({HERE.parent.name}, GATE {'yes' if GATE_OFF else 'no'})")
    print(f"   F36: ended {ended}, sample voice-blocks left out {res['sample voice-blocks left out']}; loader "
          f"{'on' if S.LOAD is not None else 'off (as the gate)'}: link good/bad {S.LINK_SEEN}, VERIFY done word {S.VDONE[-1] if S.VDONE else None}")
    for k, v in res["tracks"].items():
        print(f"   track {k}: " + ", ".join(f"{q} {w}" for q, w in v.items()))
    firsts = {}
    for t in ring:
        under = [b for b, row in enumerate(LOG) if b > 2 and row[t]["post"] < 2.0 ** -16]
        firsts[t + 1] = {"post under -96 dB from block": under[0] if under else None,
                         "count first 64 at block": next((b for b, row in enumerate(LOG) if row[t]["rest"] >= 64), None),
                         "on 0 from block": next((b for b, row in enumerate(LOG) if b > 2 and not row[t]["on"]), None),
                         "post peak blocks 2..12 (dB)": round(db(max(LOG[b][t]["post"] for b in range(2, min(13, len(LOG))))), 1)}
        print(f"   track {t + 1}: " + ", ".join(f"{q} {w}" for q, w in firsts[t + 1].items()))
    for b in range(0, len(LOG), a.every):
        print(f"   b{b:3d} " + "  ".join(f"t{t + 1}:{db(LOG[b][t]['post']):7.1f} r{LOG[b][t]['rest']:3d}"
                                       + (f" g{LOG[b][t]['gate']}" if GATE_OFF is not None else "") + f" on{int(bool(LOG[b][t]['on']))}" + (f" NaN{LOG[b][t]['nan']}" if LOG[b][t]['nan'] else "")
                                       for t in ring))
    if a.json:
        a.json.write_text(json.dumps({"case": a.case, "held": HELD, "release_at": RELEASE_AT, "ended": ended,
                                      "left out": res["sample voice-blocks left out"], "firsts": firsts,
                                      "log": [{str(t + 1): v for t, v in zip(ring, (row[t] for t in ring))} for row in LOG]},
                                     indent=0))


if __name__ == "__main__":
    main()
