"""Stability audit, pass 24 (Q-D-36, F62): a Monomachine note whose own onset is silent for 64 blocks never sounds.

    pypy scripts/audit_mnm_onset_runner.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--machine VO-6] [--blocks 110] [--cons 0,60,78] [--json out.json]

PERC's entry (perc.program.mnm_ages) counts, for every slot of ours, the blocks its track buffer (after the chain)
stays under MNM_QUIET_LEVEL (-96 dB); at MNM_QUIET_BLOCKS (64) the voice rests (budget(): silent, not rendered)
until its next note. The strike block resets the count, and nothing else does: a note whose own sound begins after
64 blocks (VO-6's consonant rows 6, 8, 9 and 10 begin at block 68 in the host model, as the Monomachine's do) rests
before it begins.

Runs, one voice on track 0 (VO-6 at its defaults but CONS, AMP sustain at the top), a note on block 1 only, one run a
CONS value. Per block: track 0's peak after the chain, before the chain (the machine tap) and slot 0's rest count at
PERC's entry. --hold-quiet: the voice's own count (dnfw.md.voice QUIET_BLOCKS 32, under 2^-21) held at 0, to see the note it ends.
A measurement only, not a gate step.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_cost_blocks as A                       # noqa: E402
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, m2               # noqa: E402

SUSTAIN_SLOT = 84


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--machine", default="VO-6")
    p.add_argument("--blocks", type=int, default=110)
    p.add_argument("--cons", default="0,60,78")
    p.add_argument("--knob", type=int, default=4, help="which of the eight knobs the values go to (4: CONS)")
    p.add_argument("--hold-quiet", action="store_true",
                   help="poke slot 0's own quiet count (dnfw.md.voice, VW quiet) to 0 at PERC's entry every block")
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args(argv)
    from dnfw.md import core as MK
    from dnfw.mnm import machines as MMx
    from dnfw.perc import program as PP
    k = MMx.NAMES.index(a.machine)
    with tempfile.TemporaryDirectory() as tmp:
        init, sound, machines = A.setup(a.image, a.digikit, pathlib.Path(tmp))
    rests_at = R.PERC_L.md.mnm.scratch + PP.RESTS_OFF

    def frames(knobs):
        def fb(b):
            f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
            for slot, w in R.mnm_words(k, knobs).items():
                f.param(0, slot, w)
            f.param(0, SUSTAIN_SLOT, 0x7F00)
            return f.to_bytes()
        return fb

    out = {}
    for v in (int(x) for x in a.cons.split(",")):
        knobs = list(MMx.DEFAULTS[a.machine])
        knobs[a.knob] = v
        rest = []
        quiet_at = R.PERC_L.md.state + 4 * MK.VW["quiet"]
        vq = []

        def at_entry(r, rest=rest, vq=vq):
            rest.append(m2.word(r.state, rests_at) or 0)
            vq.append(m2.word(r.state, quiet_at) or 0)
            if a.hold_quiet:
                m2.poke(r.state, quiet_at, 0)
        hooks = {dsp.PERC_SW: at_entry}
        rr = R.run_blocks(init, frames(knobs), a.blocks, extra_hooks=hooks)
        peaks = [max((abs(x) for x in blk[0]), default=0.0) for blk in rr["buffers"]]
        mach = [max((abs(x) for x in (blk[0] if blk else [])), default=0.0) for blk in rr.get("machine", [])]
        first = next((b for b, x in enumerate(peaks) if x >= PP.MNM_QUIET_LEVEL), None)
        firstm = next((b for b, x in enumerate(mach) if x >= PP.MNM_QUIET_LEVEL), None)
        pv = [blk.get(0, {}) for blk in rr["perc"]]
        om = [x.get("out_mismatches") for x in pv]
        sm = [x.get("state_mismatches") for x in pv]
        mo = [max((abs(y) for y in x.get("model_out", [])), default=0.0) for x in pv]
        firstmo = next((b for b, x in enumerate(mo) if x >= PP.MNM_QUIET_LEVEL), None)
        out[v] = {"knobs": knobs, "ok": rr["ok"], "halt": rr.get("halt"), "peak": peaks, "machine": mach,
                  "rest_at_entry": rest, "first_loud": first, "first_loud_machine": firstm,
                  "out_mismatches": om, "state_mismatches": sm, "model_out_peak": mo, "first_loud_model": firstmo,
                  "state": [x.get("state") for x in pv]}
        print(f"knob {a.knob} = {v}: ok={rr['ok']} first block over -96 dB after the chain: {first}; "
              f"at the machine tap: {firstm}; the model on the DSP's memory: {firstmo}; "
              f"blocks with output/state mismatches: {sum(1 for x in om if x)}/{sum(1 for x in sm if x)}; peak after block 1: {max(peaks[1:], default=0):.3e}", flush=True)
        print("    after the chain: " + " ".join(f"{x:.0e}" for x in peaks), flush=True)
        print(f"    rest count at PERC's entry: {rest}", flush=True)
        print(f"    the voice's own quiet count (dnfw.md.voice) at PERC's entry: {vq}", flush=True)
        out[v]["voice_quiet"] = vq
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
