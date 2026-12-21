"""Audit (pass 23): what PERFORM adds to the audio interrupt, in ColdFire instructions a frame.

    PYTHONPATH=src:test python -m pytest -q -s test/audit_perform_cost.py

The harness of test_interrupt_fastpaths.py (perf.c compiled, run alone). Compare with docs/timing-model.md: the
stock interrupt runs about 40,300 instructions a frame, 47,600 with sample machines on all sixteen tracks; on a
unit it averages about 55 % of the frame and peaks at 75-83 %."""
from test_interrupt_fastpaths import OUT, OWNER, SOUND, VSOUND, linked, m   # noqa: F401


def setup(m, targets, val, voice_track, depth=20):
    """TARGETS (track, slot) x N over the eight macros, five each"""
    for v in range(16):
        m.put(OWNER + 4 * v, voice_track(v))
        m.put(VSOUND + 4 * v, SOUND)
    b = bytearray()
    for k in range(8):
        mac = bytearray(26)
        mac[10] = val
        for j in range(5):
            i = 5 * k + j
            mac[11 + 3 * j:14 + 3 * j] = bytes((targets[i][0], targets[i][1], depth)) if i < len(targets) else b"\xff\0\0"
        b += mac
    m.write(m.syms["pf"], bytes(b))
    m.call("pf_publish")
    m.call("pf_apply")
    first = m.instructions
    worst = 0
    for _ in range(80):
        m.call("pf_apply")
        worst = max(worst, m.instructions)
    return first, worst, m.instructions


def test_cost(m):
    m.call("pf_apply"); m.call("pf_apply")
    print(f"\nno target: {m.instructions} instructions a frame")
    own = lambda v: v                             # noqa: E731  one voice a track
    one = lambda v: 0                             # noqa: E731  sixteen voices on track 1
    rows = [("1 target, macro at 0", [(0, 67)], 0, own), ("1 target, macro at 100", [(0, 67)], 100, own),
            ("8 targets (one a macro), at 100", [(t, 67) for t in range(8)], 100, own),
            ("40 targets over 16 tracks, all macros at 0", [(i % 16, 60 + i // 16) for i in range(40)], 0, own),
            ("40 targets over 16 tracks, at 100", [(i % 16, 60 + i // 16) for i in range(40)], 100, own),
            ("40 targets on one track that has all 16 voices, at 100", [(0, 40 + i) for i in range(40)], 100, one)]
    for name, t, val, vt in rows:
        f, w, s = setup(m, t, val, vt)
        print(f"{name}: first frame {f}, gliding {w}, settled {s} instructions; {100 * w / 40300:.0f} % of the stock interrupt")
