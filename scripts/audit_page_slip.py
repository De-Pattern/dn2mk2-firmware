"""Stability audit (docs/qa/STABILITY-AUDIT.md, F28): what stock's audio task does with a block it is late for,
and what that leaves behind.

The DSP's output is two pages of 32 frames. The codec's DMA plays them in turn, for ever, and posts one
notification to the audio task at the end of each. The task's loop (sw 0x1c9fe7) takes a notification, runs the
block only if the count it took is exactly 1, and the block's last act is to flip the page word DM(0x268a38), the
page the NEXT block will write. This script runs that loop, stock's own code, in the SHARC runner, with 1, 2 and 3
notifications waiting, and then with a list of block times; it compares the page the task writes with the page
the DMA is playing.

    pypy scripts/audit_page_slip.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu

The block itself runs stock's command 0 (silence the page, then the common exit that flips the page word), so the
whole handler from 0x1c9d6b to its return is the real one, without the engine. The time a block takes is given, not
measured: the runner has no clock. A measurement, not a gate step.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                      # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4   # noqa: E402

LOOP, AFTER = 0x1C9FE7, 0x1C9FFB        # the task's loop; the JUMP back to it
HANDLER = 0x1C9D6B                      # one block
PAGE = 0x268A38                         # the page the next block writes (0 / 1)
CUR_TCB = 0x2D0700                      # pxCurrentTCB
NOTIFIED, NSTATE = 0x50, 0x54           # its notification count and state
TCB = 0x2D0600 - 0x100                  # used only if the snapshot has no current task
ENTER, EXIT = 0xB8AFCA, 0xB8AFD7        # the critical section's two calls


def one_pass(runner, count: int):
    """One pass of the loop with COUNT notifications waiting -> (runner after, count left, page word, block ran)"""
    s = runner.state
    tcb = m2.word(s, CUR_TCB) or 0
    if not tcb:
        tcb = TCB
        m2.poke(s, CUR_TCB, tcb)
    m2.poke(s, tcb + NOTIFIED, count)
    ran = []
    f = R.fixups({HANDLER: lambda r: ran.append(1)})
    i7 = m2.word_reg(runner, "I7")
    r = runner.fresh_call(LOOP, regs={"I6": i7, "I7": i7 - 16, "MODE1": 0}, return_address=0x123456)
    res = fx.run(r, 20000, f, stop_at=[AFTER])
    if r.state.pc_sw != AFTER:
        raise SystemExit(f"the loop stopped at {r.state.pc_sw:#x}: {res[0]} {getattr(res[1], 'reason', '')}")
    return r, m2.word(r.state, tcb + NOTIFIED), m2.word(r.state, PAGE), bool(ran)


def timeline(runner, loads, quiet: int, fixed: bool = False):
    """Stock's loop against the DMA: LOADS, the time each block that runs takes (in frames), then QUIET blocks of
    0.65. -> rows (frame the block started in, page written, page the DMA plays as it ends, blocks skipped).
    FIXED: the page word flipped on a skipped pass too, as the suggested patch at 0x1c9ff1 would"""
    m2.poke(runner.state, PAGE, 0)
    now, taken, rows, todo = 1.0, 0, [], list(loads) + [0.65] * quiet     # the DMA ends page 0 at frame 1
    skipped = 0
    while todo:
        waiting = int(now + 1e-9) - taken                # notifications posted and not yet taken
        if waiting == 0:
            now = float(int(now + 1e-9) + 1)             # the task sleeps until the next one
            waiting = 1
        page = m2.word(runner.state, PAGE)
        runner, left, _, ran = one_pass(runner, waiting)
        taken = int(now + 1e-9) - left
        if not ran:
            skipped += 1
            if fixed:
                m2.poke(runner.state, PAGE, (m2.word(runner.state, PAGE) or 0) ^ 1)
            continue
        end = now + todo.pop(0)
        playing = int(end - 1e-9) % 2                    # frame n .. n + 1 plays page n mod 2 (0 was frame 0's)
        rows.append((round(now, 2), page, playing, skipped))
        now = end
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    img = R.Image(dk, stock)                             # stock's own section 7: no code of ours
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        runner = fx.sr.load_snapshot(str(snap), mach.memory)
    import dataclasses
    runner.data = img.memory
    runner.state = dataclasses.replace(runner.state, concrete=img.memory)
    print("one pass of stock's loop (sw 0x1c9fe7), by the notifications waiting:")
    for n in (1, 2, 3):
        m2.poke(runner.state, PAGE, 0)
        _, left, page, ran = one_pass(runner, n)
        print(f"  {n} waiting: block {'ran' if ran else 'SKIPPED'}, {left} left, page word 0 -> {page}")
    scenes = {"every block on time (0.65)": [],
              "one block of 1.5 frames": [1.5],
              "one block of 2.2 frames": [2.2],
              "one block of 3.2 frames": [3.2],
              "8 blocks of 1.10 in a row": [1.10] * 8,
              "12 blocks of 1.10 in a row": [1.10] * 12,
              "25 blocks of 1.10 in a row": [1.10] * 25,
              "two blocks of 2.2, ten blocks apart": [2.2] + [0.65] * 10 + [2.2]}
    for fixed in (False, True):
        print("\na run of blocks, then 12 of 0.65 frames (8 ms of normal load), "
              + ("the page word flipped on a skip too (the suggested fix):" if fixed else "as stock:"))
        for name, loads in scenes.items():
            rows = timeline(runner, loads, 12, fixed)
            tail = rows[-4:]
            bad = all(w == p for _, w, p, _ in tail)
            good = all(w != p for _, w, p, _ in tail)
            print(f"  {name:38s} skipped {rows[-1][3]}; afterwards each block writes the page "
                  + ("BEING PLAYED (slipped, and it stays)" if bad else "not being played (right)" if good
                     else f"mixed {tail}"))


if __name__ == "__main__":
    main()
