"""Stability audit, pass 20 (F54): does a held voice that its chain silences for 43 ms mid-note come back?

    pypy scripts/audit_rest_dip.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        [--machine FM+STAT] [--blocks 90] [--dip 3,72] [--attack] [--json out.json]

PERC's entry (perc.program.mnm_ages) counts, for every slot of ours, the blocks its track buffer (after the chain,
the AMP's volume included) stays under MNM_QUIET_LEVEL (-96 dB); at MNM_QUIET_BLOCKS (64) the voice rests
(budget(): silent, not rendered) until its next note. Nothing in that count asks why the chain is silent.

Runs, one voice on track 0 (a Monomachine machine at its defaults, AMP sustain at the top), a note on block 1 only:
  steady: nothing else;
  dip:    the track's VOL (frame slot 90) at 0 on blocks DIP[0]..DIP[1]-1 (a trigless lock, an LFO trough, a fade-in
          from 0), then back to the frame's own value;
  attack: (--attack) AMP attack at the top (slot 81 = 0x7f00), no dip.
Per block: track 0's peak after the chain and slot 0's rest count at PERC's entry. A measurement only, not a gate step.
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

VOL_SLOT, ATTACK_SLOT, SUSTAIN_SLOT = 90, 81, 84


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--machine", default="FM+STAT")
    p.add_argument("--blocks", type=int, default=90)
    p.add_argument("--dip", default="3,72")
    p.add_argument("--attack", action="store_true")
    p.add_argument("--dip-only", action="store_true")
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args(argv)
    from dnfw.mnm import machines as MMx
    from dnfw.perc import program as PP
    k = MMx.NAMES.index(a.machine)
    d0, d1 = (int(x) for x in a.dip.split(","))
    with tempfile.TemporaryDirectory() as tmp:
        init, sound, machines = A.setup(a.image, a.digikit, pathlib.Path(tmp))
    rests_at = R.PERC_L.md.mnm.scratch + PP.RESTS_OFF

    def frames(dip, attack):
        def fb(b):
            f = R.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
            for slot, w in R.mnm_words(k).items():
                f.param(0, slot, w)
            f.param(0, SUSTAIN_SLOT, 0x7F00)
            if attack:
                f.param(0, ATTACK_SLOT, 0x7F00)
            if dip and dip[0] <= b < dip[1]:
                f.param(0, VOL_SLOT, 0)
            return f.to_bytes()
        return fb

    runs = ([] if a.dip_only else [("steady", None, False)]) + [("dip", (d0, d1), False)] + ([("attack", None, True)] if a.attack else [])
    out = {}
    for label, dip, attack in runs:
        rest = []
        hooks = {dsp.PERC_SW: lambda r, rest=rest: rest.append(m2.word(r.state, rests_at) or 0)}
        rr = R.run_blocks(init, frames(dip, attack), a.blocks, extra_hooks=hooks)
        peaks = [max((abs(x) for x in blk[0]), default=0.0) for blk in rr["buffers"]]
        def chunks(xs):                         # amp_in/amp_out: one flat list, 32 samples a block
            return [xs[i:i + 32] for i in range(0, len(xs), 32)]
        taps = {"machine (track 0, before the chain)": [max((abs(x) for x in (blk[0] if blk else [])), default=0.0)
                                                         for blk in rr.get("machine", [])],
                "amp_in": [max(map(abs, c), default=0.0) for c in chunks(rr.get("amp_in", []))],
                "amp_out": [max(map(abs, c), default=0.0) for c in chunks(rr.get("amp_out", []))]}
        out[label] = {"ok": rr["ok"], "halt": rr.get("halt"), "peak": peaks, "rest_at_entry": rest, "taps": taps}
        for k, v in taps.items():
            print(f"        {k} blocks {max(0, d1 - 8)}..{min(len(v), d1 + 6) - 1}: "
                  + " ".join(f"{x:.1e}" for x in v[max(0, d1 - 8):d1 + 6]), flush=True)
        tail = peaks[-10:]
        print(f"{label:7s} ok={rr['ok']} peak blocks 0..{len(peaks) - 1}: "
              + " ".join(f"{x:.1e}" for x in peaks), flush=True)
        print(f"        rest count at PERC's entry: {rest}", flush=True)
        print(f"        last 10 blocks' peak max {max(tail):.3e}", flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
