"""Stability audit (docs/qa/STABILITY-AUDIT.md, F31): a trial of a floor that is the slot's OWN record instead of the
machine's worst block, applied from OUTSIDE the program (no DSP code changed; run it on v1.05's tree, whose guard
expects a voice at its slot's peak x 1.25 with no table):

  - a machine new to its slot: its key is written and its peak starts at the machine's worst block (dnfw.perc.costs of
    v1.06, "heaviest") plus the reset; the block after the reset block, the peak is set to the worst block;
  - left out: the peak eases by a quarter a block, as built;
  - never expected under RECORD: the most this slot has cost in the last RECORD_BLOCKS blocks it ran with this machine
    (the block that resets the voice not counted).

    pypy scripts/audit_own_record.py --run scenes  ... (audit_guard_scenes.py's options)
    pypy scripts/audit_own_record.py --run reserve ... (audit_reserve.py's options)
"""
from __future__ import annotations

import collections
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_guard_scenes as GS                           # noqa: E402
import audit_reserve as A                                 # noqa: E402
import audit_table_floor as TF                            # noqa: E402
from audit_reserve import G, R, m2, m4                    # noqa: E402

RECORD_BLOCKS, RESET = 24, 36_000
TABLE = HERE.parent.parent / "floor-wt/src/dnfw/perc/costs.py"
WORST = {k: int(v) for k, v in re.findall(r'"([^"]+)": (\d+)', TABLE.read_text().split("PERC_KNOBS")[0])}
real_call = m4.unpack_call
slots: dict[int, dict] = {}


def call(state, frame, i7=None):
    st = getattr(state, "state", state)
    if not hasattr(state, "_cache") or state is call.init:          # a new case starts from the same state
        slots.clear()
    r = (GS.keep_smp if call.scenes else real_call)(state, frame, i7=i7)
    for t in range(16):
        m = TF.machine_of(frame, t)
        if m is None:
            continue
        key, name = m
        cost = m2.word(st, G.COST_PERC + 4 * t) or 0
        s = slots.get(t)
        if s is None or s["key"] != key:
            slots[t] = {"key": key, "cost": cost, "rec": collections.deque(maxlen=RECORD_BLOCKS), "new": True}
            m2.poke(r.state, TF.KEYS + 4 * t, key)
            m2.poke(r.state, TF.PEAKS + 4 * t, (WORST[name] * 5 // 4 + RESET) * 4 // 5)
            continue
        ran = cost != s["cost"] - (s["cost"] >> 2)
        s["cost"] = cost
        if ran and s["new"]:                                        # the block that reset the voice
            s["new"] = False
            m2.poke(r.state, TF.PEAKS + 4 * t, WORST[name])
            if call.fix_cost:                                       # ... and its cost word says the reset, not the voice
                m2.poke(r.state, G.COST_PERC + 4 * t, min(cost, WORST[name]))
                s["cost"] = min(cost, WORST[name])
        elif ran:
            s["rec"].append(cost)
        if s["rec"]:
            floor = max(s["rec"]) * 4 // 5
            if (m2.word(r.state, TF.PEAKS + 4 * t) or 0) < floor:
                m2.poke(r.state, TF.PEAKS + 4 * t, floor)
    return r


call.init, call.scenes, call.fix_cost = None, False, False


def main() -> None:
    args = sys.argv[1:]
    k = args.index("--run")
    call.scenes = args[k + 1] == "scenes"
    args = args[:k] + args[k + 2:]
    if "--fix-cost" in args:
        call.fix_cost = True
        args.remove("--fix-cost")
    sys.argv = [sys.argv[0]] + args
    real_init, real_run = R.init_on, A.run

    def init_on(*a, **kw):
        call.init = real_init(*a, **kw)
        return call.init

    def run(*a, **kw):
        slots.clear()
        return real_run(*a, **kw)
    R.init_on, A.run = init_on, run
    m4.unpack_call = call
    if call.scenes:
        GS.HOOK = call
    (GS if call.scenes else A).main()


if __name__ == "__main__":
    main()
