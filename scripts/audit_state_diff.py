"""Stability audit (docs/qa/STABILITY-AUDIT.md, F5): what a voice keeps from one note to the next
when its machine never changes.

Two runs of one PERC voice on track 0, the machine type the same in every block:
  X: a first note at block 1 (--first: defaults; top, every knob at its top with the track effects
     on; zero, every knob at 0 with the effects on, the note that dies soonest), then quiet, then the probe note at block PROBE at the machine's defaults;
  Y: quiet, then the same probe note at block PROBE.
Compared: the voice's output from the probe on, sample for sample, and at the end every word of
the voice (its 32 state words, its 256 Machinedrum words, its 2,048 delay-line words).

A word that differs is state the first note left behind. Whether that is the Machinedrum's own
behaviour (its second hit) or something to reset is the build session's call: this only lists it.
A measurement, not a gate step.

    pypy scripts/audit_state_diff.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --machines TRX-BD,TRX-CH [--first top] [--probe 48] [--tail 6] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2, PM         # noqa: E402
from audit_cost_blocks import setup                # noqa: E402
from dnfw.md import core as MDK                    # noqa: E402
from dnfw.perc import live as PL                   # noqa: E402
from dnfw.perc import machines as PMM              # noqa: E402

REGIONS = (("state", dsp.PERC_STATE_DM, 32), ("md", dsp.MD_STATE_L2, MDK.MD_WORDS),
           ("delay", dsp.MD_DELAY_DDR, MDK.PI_DELAY_WORDS))
MD_NAMES = {v: k for k, v in MDK.VW.items()}
ST_NAMES = {v: k for k, v in PMM.V.items()}


def md_name(i: int) -> str:
    if i in MD_NAMES:
        return MD_NAMES[i]
    if i < MDK.S0:
        return f"W[{i}]"
    if i < MDK.B0:
        return f"S[{i - MDK.S0}]"
    if i < MDK.B0 + MDK.NB:
        return f"B[{i - MDK.B0}]"
    return f"inp[{i - MDK.INP0}]" if MDK.INP0 <= i < MDK.INP0 + 8 else f"md[{i}]"


def run(init, sound, machines, k: int, first: str | None, probe: int, tail: int):
    top = [1.0] * 8
    fxon = [1.0] * len(PL.FX_OFF)

    def fb(b):
        early = first is not None and b < probe - 2
        pp, fxv = (None, None)
        if early and first == "top":
            pp, fxv = top, fxon
        elif early and first == "zero":              # the shortest note, the track effects on: silent by the probe
            pp, fxv = [0.0] * 8, fxon
        trig = b == probe or (first is not None and b == 1)
        return R.base_frame(sound, machines, overrides=R.perc_words(k, pp, fxv), trigger=trig).to_bytes()
    rr = R.run_blocks(init, fb, probe + tail)
    if not rr["ok"]:
        raise SystemExit(f"run failed: {rr.get('error')}")
    audio = [blk[0]["out"] if 0 in blk else [0.0] * 32 for blk in rr["perc"]]
    st = rr["state"].state
    words = {name: [m2.word(st, base + 4 * i) or 0 for i in range(n)] for name, base, n in REGIONS}
    return audio, words


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--machines", default="TRX-BD,TRX-CH")
    ap.add_argument("--first", default="top", choices=("defaults", "top", "zero"))
    ap.add_argument("--probe", type=int, default=48)
    ap.add_argument("--tail", type=int, default=6)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        init, sound, machines = setup(a.image, a.digikit, pathlib.Path(tmp))
        for name in a.machines.split(","):
            k = PM.NAMES.index(name)
            ax, wx = run(init, sound, machines, k, a.first, a.probe, a.tail)
            ay, wy = run(init, sound, machines, k, None, a.probe, a.tail)
            before = max((abs(s) for blk in ax[a.probe - 4:a.probe] for s in blk), default=0.0)
            diffs = [max(abs(p - q) for p, q in zip(bx, by)) for bx, by in zip(ax[a.probe:], ay[a.probe:])]
            peak = max((abs(s) for blk in ay[a.probe:] for s in blk), default=0.0)
            wd = {r: [i for i, (p, q) in enumerate(zip(wx[r], wy[r])) if p != q] for r in wx}
            named = ([f"state.{ST_NAMES.get(i, i)}" for i in wd["state"]]
                     + [md_name(i) for i in wd["md"] if not (MDK.B0 <= i < MDK.B0 + MDK.NB)])
            stream = sum(1 for i in wd["md"] if MDK.B0 <= i < MDK.B0 + MDK.NB)
            out[name] = {"first": a.first, "x_level_before_probe": before, "probe_peak": peak,
                         "audio_max_diff_by_block": diffs, "words_differing": {r: len(v) for r, v in wd.items()},
                         "named": named, "stream_words": stream, "delay_first": wd["delay"][:8]}
            print(f"{name:8s} first={a.first}: X's level just before the probe {before:.2e}; probe peak {peak:.3f}; "
                  f"audio max diff by block {[f'{d:.2e}' for d in diffs]}")
            print(f"{'':8s} words differing: state {len(wd['state'])}, md {len(wd['md'])} "
                  f"(stream {stream}), delay {len(wd['delay'])}; {named[:24]}")
            sys.stdout.flush()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
