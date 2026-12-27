"""Stability audit pass 35: does the recorder's staging block (SMP_STAGE_DM, 0x2e0500 since 634dbe2d) write over the shared
tail's code (ping.asm at PING_CODE_DM, the same 0x2e0500, entered at PING_SW = 0x170280 by every block)?

Runs the gate's step strec (sharc_waverider_m5.step_strec: takes recorded in stereo and mono, then played) with a hook at
ping's entry (dsp.PING_SW) and one at the sample machines' (dsp.SMP_SW) that read the words at PING_CODE_DM .. + its object's
length, and prints each block where they differ from the object as built, how many words differ, and the first few.

    pypy scripts/audit_stage_code.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu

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


def main() -> None:
    code = dsp.objects()["ping"]
    n = (len(code) + 3) // 4
    want = list(struct.unpack(f"<{n}I", code + bytes(4 * n - len(code))))
    real = R.fixups
    k = {"calls": 0}

    def look(where):
        def at(r):
            got = [(m2.word(r.state, dsp.PING_CODE_DM + 4 * i) or 0) & 0xFFFFFFFF for i in range(n)]
            bad = [i for i in range(n) if got[i] != want[i]]
            SEEN.append((k["calls"], where, len(bad)))
            if bad:
                print(f"   call {k['calls']} at {where}: {len(bad)} of {n} words of ping's code differ; first "
                      + ", ".join(f"+{4 * i:#x}: {got[i]:#010x} (built {want[i]:#010x})" for i in bad[:4]), flush=True)
        return at

    def fixups(hooks=None):
        k["calls"] += 1
        h = dict(hooks or {})
        for sw, where in ((dsp.SMP_SW, "smp entry"), (dsp.PING_SW, "ping entry")):
            h[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(h[sw], look(where)) if sw in h else look(where)
        return real(h)
    R.fixups = fixups
    print(f"ping.asm: {len(code)} bytes at {dsp.PING_CODE_DM:#x} (sw {dsp.PING_SW:#x}); the staging block at "
          f"{dsp.SMP_STAGE_DM:#x}, 0x100 bytes", flush=True)
    try:
        R.main(sys.argv[1:] + ["--steps", "strec"])
    finally:
        R.fixups = real
    hit = [s for s in SEEN if s[2]]
    print(f"looked {len(SEEN)} times; ping's code changed at {len(hit)} of them")


if __name__ == "__main__":
    main()
