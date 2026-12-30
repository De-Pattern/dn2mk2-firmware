"""Stability audit, pass 42: the tables' ready word left from before a restart, on the assembled code, start to end.

`fix/ready0` (GitHub issue 11): table_fill's first block clears TABLE_READY (its flag `rdy` loads as zero), so the DSP decodes only
what the ColdFire sends this session. The `voice` part's `stale_ready` run checks two blocks (the word cleared, nothing decoded);
the model test checks the whole sequence. This runs the whole sequence on the assembled code, from the runner's cold start:

  R0   reference: the tables as the bench leaves them (READY set, `rdy` 1), decoded from block 0
  R1   a restart: `rdy` 0, READY holding the magic from before, one bit of zpack flipped (decayed, or another build's); at block
       SEND the ColdFire's own zpack and READY arrive: the decoded words against R0's
  R1c  control: the same with `rdy` 1 (no clear: the code before the fix): the decoded words against R0's

    pypy scripts/audit_ready_restart.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--send 5]

A measurement, not a gate step.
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
import audit_cost_blocks as ACB                     # noqa: E402
from dnfw.waverider import dsp                      # noqa: E402

m1, m2, m3, m4, SM, fx = R.m1, R.m2, R.m3, R.m4, R.SM, R.fx


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--send", type=int, default=5)
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    from dnfw.md import core as MDK                     # noqa: PLC0415
    from dnfw.perc import live as PL                    # noqa: PLC0415
    L = PL.layout().md
    n_fill = -(-MDK.Z_N // MDK.Z_PER_BLOCK)
    bit_at = L.T["zpack"] + 40
    R.OUT.mkdir(parents=True, exist_ok=True)
    out = {"Z_N": MDK.Z_N, "blocks_to_fill": n_fill, "send": a.send}
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        dk = m1.Digikit(a.digikit)
        fx.bind(str(a.digikit / "tools"))
        m4.IMAGE = a.image
        stock = m1.dn2_section7(a.image)
        sound, machines = m4.init_sound(a.image)
        m5 = R.Image(dk, dsp.section7(stock))
        snap, m2mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        cold = R.init_on(snap, m2mach, R.Image(dk, m5.stream))
        good = m2.word(cold.state, bit_at)

        def frames(b):
            return R.base_frame(sound, machines, trigger=False).to_bytes()

        def run(label, rdy0, restart, blocks):
            seen = {"b": 0, "ready": [], "fill": [], "rdy": []}

            def dispatch(r):
                st, b = r.state, seen["b"]
                if restart and b == 0:
                    m2.poke(st, L.C["rdy"], rdy0)
                    m2.poke(st, L.ready, SM.TABLE_MAGIC)
                    m2.poke(st, bit_at, good ^ (1 << 20))
                if restart and b == a.send:
                    m2.poke(st, bit_at, good)
                    m2.poke(st, L.ready, SM.TABLE_MAGIC)

            def after(r):
                st = r.state
                seen["ready"].append(m2.word(st, L.ready) or 0)
                seen["fill"].append(m2.word(st, L.C["fill"]) or 0)
                seen["rdy"].append(m2.word(st, L.C["rdy"]) or 0)
                seen["b"] += 1
                seen["state"] = st
            rr = R.run_blocks(cold, frames, blocks, extra_hooks={m3.DISPATCH: dispatch, dsp.PING_SW: after})
            st = seen.pop("state")
            words = [m2.word(st, L.tables + 4 * k) or 0 for k in range(MDK.Z_N)]
            res = {"ok": rr["ok"], "halt": rr.get("halt"), "ready_magic_by_block": [x == SM.TABLE_MAGIC for x in seen["ready"]],
                   "fill_by_block": seen["fill"], "rdy_by_block": seen["rdy"]}
            print(f"  {label}: ok {res['ok']} fill {res['fill_by_block']}", flush=True)
            print(f"     READY magic {['M' if x else '.' for x in res['ready_magic_by_block']]}", flush=True)
            return res, words

        r0, w0 = run("R0 reference", 1, False, n_fill + 8)
        r1, w1 = run("R1 restart, the fix", 0, True, a.send + n_fill + 8)
        r1c, w1c = run("R1c control, no clear", 1, True, a.send + n_fill + 8)
        r0["whole"] = r0["fill_by_block"][-1] == MDK.Z_N
        r1["wrong_words_against_R0"] = sum(x != y for x, y in zip(w1, w0))
        r1c["wrong_words_against_R0"] = sum(x != y for x, y in zip(w1c, w0))
        r1["first_decode_block"] = next((k for k, f in enumerate(r1["fill_by_block"]) if f), None)
        r1c["first_decode_block"] = next((k for k, f in enumerate(r1c["fill_by_block"]) if f), None)
        out.update({"R0": r0, "R1": r1, "R1c": r1c})
        out["verdict"] = {"R1 exact": r1["wrong_words_against_R0"] == 0 and r1["fill_by_block"][-1] == MDK.Z_N,
                          "R1 decodes nothing before SEND": all(f == 0 for f in r1["fill_by_block"][:a.send]),
                          "R1 READY cleared in block 0": not r1["ready_magic_by_block"][0],
                          "R1c (control) wrong": r1c["wrong_words_against_R0"] > 0}
        print(f"  wrong words: R1 {r1['wrong_words_against_R0']}, R1c {r1c['wrong_words_against_R0']}; {out['verdict']}", flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
