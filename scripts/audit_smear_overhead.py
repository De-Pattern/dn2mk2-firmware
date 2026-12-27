"""Stability audit pass 35: what SMEAR's stage spends beyond its voices' cost words (feat/smear c8c11247).

Since c8c11247 our end mark is at smear.asm's tail, so the whole stage is our voices' time, and PERC's reserve holds a
sounding SMEAR voice at its last cost x 1.25 (at least 32,000 struck, 12,000 ringing) + SMP_WRAP_RES (250). This runs
scripts/audit_guard_scenes.py's cases with the clock read at SMEAR's entry (dsp.SMEAR_SW) and at ping's (dsp.PING_SW), and
prints per block: the stage's time, the cost words of the SMEAR voices that ran, and the rest (the stage's own time: its
glue, its mono rule, its track loop, the copies to the track buffers).

    pypy scripts/audit_smear_overhead.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \\
        --cases "steady count=4 after=TRX-CY samples=4 smear=1;steady count=4 after=TRX-CY samples=0 smear=4" --blocks 12

A measurement, not a gate step.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_guard_scenes as S                            # noqa: E402
import audit_reserve as A                                 # noqa: E402
from audit_reserve import EC, R, dsp, m2                  # noqa: E402

STAMPS: list[dict] = []
COUNTS: dict = {}


def main() -> None:
    real_fixups, real_run, real_count = R.fixups, A.run, R._count_memory

    def count_memory():
        c, undo = real_count()
        COUNTS["c"] = c
        return c, undo

    def fixups(hooks=None):
        h = dict(hooks or {})
        mine = {}
        STAMPS.append(mine)

        def stamp(name):
            def at(r):
                c = COUNTS["c"]
                mine[name] = int(getattr(r, "steps_n", 0) + EC.MEM_SCALE * (4 * c["L2"] + 10 * c["DDR"]))
            return at
        def routes(r):                                    # the voice -> track map as SMEAR's mono rule reads it (TRK_ROUTE)
            from dnfw.sampler import machines as SMm
            mine["route"] = [((m2.word(r.state, SMm.TRK_ROUTE + 4 * (v // 2)) or 0) >> (16 * (v % 2))) & 0xFFFF for v in range(16)]
        h[dsp.SMEAR_SW] = (lambda f0: lambda r: (f0(r), routes(r)))(h[dsp.SMEAR_SW]) if dsp.SMEAR_SW in h else routes
        for sw, name in ((dsp.SMP_SW, "smp"), (dsp.SMEAR_SW, "smear"), (dsp.PING_SW, "ping")):
            h[sw] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(h[sw], stamp(name)) if sw in h else stamp(name)
        return real_fixups(h)

    def run(init, fb, blocks, counts, extra):
        STAMPS.clear()
        rows = real_run(init, fb, blocks, counts, extra)
        smr = list(S.SMR)
        print(f"   block: stage, SMEAR cost words (ran), stage less them; samples' part; our end vs LIMIT")
        rest = []
        for b, (row, st) in enumerate(zip(rows, STAMPS, strict=False)):
            stage = st.get("ping", 0) - st.get("smear", 0)
            # SMR[k]: the words at block k's start, so block b's cost word is SMR[b + 1]'s; a voice left out eases its word by a quarter
            ran = {}
            if b + 1 < len(smr):
                for t in range(16):
                    c, latched = smr[b + 1][t]
                    c0 = smr[b][t][0]
                    if c and latched and c != c0 - (c0 >> 2):
                        ran[t] = c
            own = stage - sum(ran.values())
            if b >= 2:
                rest.append(own)
            print(f"   b{b:2d}: {stage:7,} {sum(ran.values()):7,} ({len(ran)}) {own:6,}; smp {st.get('smear', 0) - st.get('smp', 0):7,};"
                  f" end {row['ours_end']:7,} LIMIT {row['limit']:7,} ({row['limit'] - row['ours_end']:+,})"
                  + f" | PERC end {st.get('smp', 0):7,} LIMIT_PERC {row['limit_perc']:7,} ({row['limit_perc'] - st.get('smp', 0):+,}) RESERVE {row['reserve']:6,}"
                  + f" at SMEAR {st.get('smear', 0):7,} left {row['limit'] - st.get('smear', 0):+,}", flush=True)
        if rest:
            print(f"   the stage's own time from block 2: {min(rest):,} .. {max(rest):,}", flush=True)
        return rows
    R.fixups, A.run, R._count_memory = fixups, run, count_memory
    try:
        S.main()
    finally:
        R.fixups, A.run, R._count_memory = real_fixups, real_run, real_count


if __name__ == "__main__":
    main()
