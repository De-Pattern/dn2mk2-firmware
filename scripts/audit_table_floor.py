"""Stability audit (docs/qa/STABILITY-AUDIT.md, F27, F29, F30): the guard's reserve with each machine's own worst block
as the floor of its slot's peak, against the reserve as built. The rule is applied from OUTSIDE the program: before
each block, a PERC or Monomachine slot whose machine is not the one in its key word gets that key and the machine's
worst block as its peak, the block that resets the voice is not learned from (as today), and no slot's peak may be
under the machine's worst block. No DSP code is changed, so this is what the rule would do,
not a build of it (the rule's own cost, a table read at a machine change and a MAX a block, is not in the numbers).

    pypy scripts/audit_table_floor.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --run reserve --tracks heavy --scenes quiet-samples --blocks 40        (audit_reserve.py's options)
    pypy scripts/audit_table_floor.py ... --run locked --samples 6,8            (audit_locked_out.py's options)
"""
from __future__ import annotations

import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_locked_out as LO                            # noqa: E402
import audit_reserve as A                                # noqa: E402
from audit_reserve import PP, R, dsp, m2, m4              # noqa: E402
from dnfw.mnm import machines as MM                      # noqa: E402
from dnfw.perc import machines as PM                     # noqa: E402

# docs/qa/COST-TABLE-worst-block.md, "heaviest" (cycles): the machines the two scripts' scenes use
WORST = {"TRX-BD": 7759, "TRX-SD": 12910, "TRX-CY": 39254, "SID 6581": 12421, "VO-6": 40902}
KEYS, PEAKS = dsp.MNM_SCRATCH_L2 + PP.GKEYS_OFF, dsp.MNM_SCRATCH_L2 + PP.GPEAKS_OFF
TYPE_OFF = PM.frame_offset(PM.TYPE_REC[1])
real_call = m4.unpack_call
wrong, fresh = [], set()


def machine_of(frame: bytes, t: int):
    """-> (the guard's key for track T, its machine's name) as perc/program.py builds it, or None"""
    typ, = struct.unpack_from("<H", frame, 148 + 2 * t)
    knob = struct.unpack_from("<H", frame, TYPE_OFF + 146 * t)[0] >> 8
    if typ == PP.MACHINE_TYPE:
        return (typ << 8) + knob, PM.NAMES[min((knob * len(PM.NAMES)) >> 7, len(PM.NAMES) - 1)]
    if typ in PP.MNM_TYPES:
        return (typ << 8) + knob, MM.NAMES[PP.MNM_TYPES[typ]]
    return None


def call(state, frame, i7=None):
    r = real_call(state, frame, i7=i7)
    for t in range(16):
        m = machine_of(frame, t)
        if m is None:
            continue
        key, worst = m[0], WORST[m[1]]
        if (m2.word(r.state, KEYS + 4 * t) or 0) != key:
            m2.poke(r.state, KEYS + 4 * t, key)
            m2.poke(r.state, PEAKS + 4 * t, worst)
            wrong.append((t, key, m[1]))
            fresh.add(t)
        elif t in fresh:                                 # the block before held the voice's reset: not the machine's cost
            m2.poke(r.state, PEAKS + 4 * t, worst)
            fresh.discard(t)
        elif (m2.word(r.state, PEAKS + 4 * t) or 0) < worst:
            m2.poke(r.state, PEAKS + 4 * t, worst)
    return r


def main() -> None:
    args = sys.argv[1:]
    k = args.index("--run")
    which = args[k + 1]
    sys.argv = [sys.argv[0]] + args[:k] + args[k + 2:]
    m4.unpack_call = R.m4.unpack_call = A.m4.unpack_call = call
    (A if which == "reserve" else LO).main()
    # a key this script built wrongly would mismatch on every block: one change a slot (two with LO's) is right
    print(f"  (the rule set a slot's machine {len(wrong)} times: {sorted({n for _, _, n in wrong})})")


if __name__ == "__main__":
    main()
