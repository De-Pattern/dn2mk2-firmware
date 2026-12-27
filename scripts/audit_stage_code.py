"""Stability audit pass 35: does the recorder's staging block (SMP_STAGE_DM, 0x2e0500 since 634dbe2d) write over the shared
tail's code (ping.asm at PING_CODE_DM, the same 0x2e0500, entered at PING_SW = 0x170280 by every block)?

Runs the gate's step strec (sharc_waverider_m5.step_strec: takes recorded in stereo and mono, then played) with a hook at
ping's entry (dsp.PING_SW) and one at the sample machines' (dsp.SMP_SW) that read the words at PING_CODE_DM .. + its object's
length, and prints each block where they differ from the object as built, how many words differ, and the first few.

Pass 36 (F83's fix, 29372929: the staging block at 0x2e6900): every L1 code object of ours (dsp.CODE_L1, where the tree has
it: idle_load, block_count, entry_mark, page_slip, ping) and its 64 bytes of padding are read back, not only ping's code.
`--steps` picks other runner steps (default strec).

    pypy scripts/audit_stage_code.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--steps strec,smp]

A measurement, not a gate step.
"""
from __future__ import annotations

import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                            # noqa: E402
from sharc_waverider_m5 import dsp, m2                    # noqa: E402

SEEN: list[tuple] = []
PAD = 64


def objects_l1() -> list[tuple[str, int, list[int]]]:
    obj = dsp.objects()
    l1 = getattr(dsp, "CODE_L1", (("ping", dsp.PING_CODE_DM),))
    out = []
    for name, at in l1:
        code = obj[name] + bytes(PAD)                   # the object, then the zeros (NOPs) spans() puts after it
        n = (len(code) + 3) // 4
        out.append((name, at, list(struct.unpack(f"<{n}I", code + bytes(4 * n - len(code))))))
    return out


def main() -> None:
    argv = sys.argv[1:]
    steps = "strec"
    if "--steps" in argv:
        k = argv.index("--steps")
        steps = argv[k + 1]
        del argv[k:k + 2]
    objs = objects_l1()
    real = R.fixups
    k = {"calls": 0}

    def look(where):
        def at(r):
            for name, base, want in objs:
                got = [(m2.word(r.state, base + 4 * i) or 0) & 0xFFFFFFFF for i in range(len(want))]
                bad = [i for i in range(len(want)) if got[i] != want[i]]
                SEEN.append((k["calls"], where, name, len(bad)))
                if bad:
                    print(f"   call {k['calls']} at {where}: {len(bad)} of {len(want)} words of {name}'s code and padding differ; first "
                          + ", ".join(f"+{4 * i:#x}: {got[i]:#010x} (built {want[i]:#010x})" for i in bad[:4]), flush=True)
        return at

    def fixups(hooks=None):
        k["calls"] += 1
        h = dict(hooks or {})
        for sw, where in ((dsp.SMP_SW, "smp entry"), (dsp.PING_SW, "ping entry")):
            h[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(h[sw], look(where)) if sw in h else look(where)
        return real(h)
    R.fixups = fixups
    print("L1 code objects read back: " + ", ".join(f"{n} {b:#x}..{b + 4 * len(w):#x}" for n, b, w in objs)
          + f"; the staging block at {dsp.SMP_STAGE_DM:#x}, 0x100 bytes; steps {steps}", flush=True)
    try:
        R.main(argv + ["--steps", steps])
    finally:
        R.fixups = real
    hit = [s for s in SEEN if s[3]]
    print(f"looked {len(SEEN)} times (object x hook); code or padding changed at {len(hit)} of them"
          + (f": {sorted({s[2] for s in hit})}" if hit else ""))


if __name__ == "__main__":
    main()
