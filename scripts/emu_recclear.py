"""v0.96: live recording's step clear in one setter call (csrc/sampler/recclear.S,
docs/record-clear.md; Ericxgao, PR #6 item 1) against stock's five calls, in the emulator.

The same live recording runs twice from the same snapshot: on the build (the hook at
0x40054850) and on its control (the same build with those 8 bytes put back to stock).
REC + PLAY with KEYBOARD on, then 7 trig keys held together and let go, four times, the
sequencer ticking and the audio interrupt firing at its rate (--isr-frame). Then:

1. the hook ran: rc_batched > 0 calls batched, and rc_native > 0 handed back to stock (the
   step clear's other callers);
2. the setter ran fewer times than on the control, and the step clear as often;
3. the pattern and project memory are identical, byte for byte: every mapped byte in
   0x41000000..0x42000000 (the patterns, the step words the setter writes, their locks) and
   0x80000000..0x80100000 (the kit), and nothing faulted on either run.

What may differ, and is not compared: stacks, the message queue's counters and the views'
heap objects (the hook sends four fewer notifications a call), the scheduler's tick times,
our counters. `--break` puts a wrong mask in the batch (0x7800 for 0x7801: bit 0, the step's
trig, is not cleared): the run must FAIL on fact 3 (the negative control).

Usage: emu_recclear.py --build DIR --snapshot SNAP [--break] [--json OUT]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SITE, STOCK = 0x40054850, bytes.fromhex("4feffff048d7041c")
SETTER = 0x40054690
LIVE_ON, SEQ_OBJ = 0x40055DEC, 0x447683F0     # stock: LIVE RECORDING on and playing? of its sequencer object (this snapshot's)
BASE = 0x40000400
# The audio interrupt's period in instructions. A live take follows it: a chord played across a step's edge is kept or
# lost by a tick, on stock too (docs/record-clear.md, 2027-01-01). Ours runs fewer instructions than stock, so at one
# period the two takes can fall on either side. live: the first period at which both clear as many steps is the one
# judged, by every fact; none of them, and fact 2 fails (fact 3 is not judged then).
CLOCKS = (75000, 74700, 75300, 75600)
COMPARED = ((0x41000000, 0x42000000, "the patterns: step words, locks, notes"),
            (0x80000000, 0x80100000, "the kit"))
# What the ColdFire works out again every frame from the kit, its smoothing and its LFOs: the frame it sends the DSP and
# the smoothed copy of the parameters the frame is built from (docs/waverider-feasibility.md). Not saved, not recorded.
OUTPUTS = ((0x80005E60, 0x80005E60 + 0xA80), (0x800068E4, 0x800068E4 + 34 + 202 * 16))
KEYS = ",".join([f"press:{k}" for k in range(25, 32)] + ["seq:2"]
                + [f"release:{k}" for k in range(25, 32)] + ["seq:2"])


def load_dump(path: pathlib.Path) -> dict[int, bytes]:
    out = {}
    with open(path, "rb") as fh:
        while True:
            head = fh.read(8)
            if not head:
                break
            lo, n = struct.unpack(">II", head)
            out[lo] = fh.read(n)
    return out


def span(mem: dict[int, bytes], lo: int, hi: int) -> bytes:
    """the mapped bytes in lo..hi, each region with its base (unmapped pages left out)"""
    parts = []
    for base in sorted(mem):
        data = mem[base]
        a, b = max(lo, base), min(hi, base + len(data))
        if a < b:
            parts.append(struct.pack(">I", a) + data[a - base:b - base])
    return b"".join(parts)


def first_diff(x: dict[int, bytes], y: dict[int, bytes], lo: int, hi: int):
    for base in sorted(x):
        if base not in y:
            return base
        a, b = max(lo, base), min(hi, base + len(x[base]))
        if a >= b:
            continue
        p, q = x[base][a - base:b - base], y[base][a - base:b - base]
        if p != q:
            k = next(i for i in range(len(p)) if p[i] != q[i])
            return a + k
    return None


def layout(sec3: bytes) -> dict[str, int]:
    """rc_batch from the build's jmp at 0x40054850; rc_batched and the batch's 0x7801 word in the
    page code's chunk (this tree's waverider_code.json, which the gate's rebuild step ties to the build)"""
    spec = json.loads((ROOT / "src/dnfw/mods/waverider_code.json").read_text())
    entry = struct.unpack(">I", sec3[SITE - BASE + 2:SITE - BASE + 6])[0]
    edit = next(e for e in spec["edits"] if e["va"] == SITE)
    if struct.unpack(">I", bytes.fromhex(edit["new"])[2:6])[0] != entry:
        raise SystemExit("FAIL: the build's hook is not this tree's")
    load, code = spec["c_chunk"]["load"], bytes.fromhex(spec["c_chunk"]["code"])
    o = entry - load
    at = code.index(bytes.fromhex("52b9"), o)                   # addq.l #1, rc_batched
    mask = code.index(bytes.fromhex("48787801"), o)             # pea 0x7801
    if mask - o > 0x80:
        raise SystemExit("FAIL: the batch's mask is not where rc_batch is")
    return {"rc_batched": struct.unpack(">I", code[at + 2:at + 6])[0], "rc_mask": load + mask + 2,
            # the recorded note's own first call, setter(obj, step, 1, 1): its mask, the second `pea 1`
            "rc_note_mask": load + code.index(bytes.fromhex("4878000148780001"), o) + 6}


def span_diffs(x: dict[int, bytes], y: dict[int, bytes], lo: int, hi: int) -> list[tuple[int, int, int]]:
    """every byte that differs: (address, x's, y's)"""
    out = []
    for base in sorted(x):
        if base not in y:
            continue
        a, b = max(lo, base), min(hi, base + len(x[base]))
        if a < b:
            p, q = x[base][a - base:b - base], y[base][a - base:b - base]
            if p != q:
                out += [(a + i, p[i], q[i]) for i in range(len(p)) if p[i] != q[i]]
    return out


def is_micro(mem: dict[int, bytes], at: int, p: int, q: int) -> bool:
    """a recorded note's micro-timing, one tick apart: the sixth byte of its record in the pattern (step u16, note, velocity,
    length, micro-timing), whose other five bytes read as such"""
    base = max(b for b in mem if b <= at)
    rec = mem[base][at - 5 - base:at - base]
    s8 = lambda v: v - 256 if v > 127 else v                    # noqa: E731
    return (len(rec) == 5 and int.from_bytes(rec[:2], "big") < 128 and rec[2] < 128 and 0 < rec[3] < 128
            and abs(s8(p) - s8(q)) == 1)


def is_stock_moved(early: dict[int, bytes], end: dict[int, bytes], at: int) -> bool:
    """a byte of OUTPUTS that the control itself moved between the take's start and its end, or the other byte of a 16-bit
    value it moved: an LFO's or the smoother's, at another phase in a take of a different length (2026-12-29: track 15's
    slot 35 steps 2f00, 337f, 2a80 on stock alone). Everywhere else, and for a value stock holds still, no"""
    if not any(lo <= at < hi for lo, hi in OUTPUTS):
        return False
    word = at & ~1
    try:
        return span(early, word, word + 2) != span(end, word, word + 2)
    except (KeyError, ValueError):
        return False


def judged(take, clocks) -> tuple[int | None, dict[str, tuple[bool, str]]]:
    """(the period judged, its facts): the first period at which both takes clear as many steps. A fault is a fault at any period: judged
    there, and fails. With no such period fact 2 fails and fact 3 is left out: nothing was compared, and a control must not
    count it as failed. One period: its facts as they are"""
    for clock in clocks:
        facts, n_ours, n_stock, nofault = take(clock)
        if len(clocks) == 1 or n_ours == n_stock or not nofault:
            return clock, facts
        print(f"not compared  clock {clock}: step clears {n_ours} / {n_stock}, the takes crossed a step's edge differently", flush=True)
    return None, {k: v for k, v in facts.items() if k[0] in "02"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True, help="a directory with the build's section_3_MAIN_OS.bin")
    p.add_argument("--snapshot", required=True)
    p.add_argument("--venv", default=str(ROOT.parent / "digikit/.venv/bin/python"))
    p.add_argument("--break", dest="brk", action="store_true")
    p.add_argument("--json", default=None)
    p.add_argument("--take", choices=("grid", "live"), default="grid",
                   help="grid: GRID RECORDING with keyboard notes (what this check ran until 2026-12-27, thinking it live: the "
                        "harness let RECORD go when PLAY was pressed); live: RECORD held + PLAY, real LIVE RECORDING")
    p.add_argument("--stock-twice", action="store_true",
                   help="live: stock against itself, the audio interrupt 1%% apart: what timing alone changes")
    a = p.parse_args()

    sec3 = (pathlib.Path(a.build) / "section_3_MAIN_OS.bin").read_bytes()
    if sec3[SITE - BASE:SITE - BASE + 2] != b"\x4e\xf9":
        print("FAIL: the build has no hook at 0x40054850")
        return 1
    lay = layout(sec3)
    counters = lay["rc_batched"]
    work = pathlib.Path(tempfile.mkdtemp(prefix="recclear-"))
    hooked, control = bytearray(sec3), bytearray(sec3)
    if a.stock_twice:
        hooked[SITE - BASE:SITE - BASE + 8] = STOCK
    control[SITE - BASE:SITE - BASE + 8] = STOCK
    have: dict[str, int] = {}                                   # the period stock's run on disk was made at

    def take(clock: int, brk: bool = False):
        """both runs with the audio interrupt every `clock` instructions: the facts, and each run's step clears"""
        runs = {}
        for name, image in (("hooked", hooked), ("control", control)):
            if name == "control" and have.get(name) == clock:
                runs[name] = json.loads((work / f"{name}.json").read_text())
                continue
            d = work / name
            d.mkdir(exist_ok=True)
            (work / f"{name}.json").unlink(missing_ok=True)      # the last period's
            (d / "section_3_MAIN_OS.bin").write_bytes(bytes(image))
            start = (["press:19", "wait:3", "tap:20", "wait:3", "release:19"] if a.take == "live"
                     else ["tap:19", "wait:2", "tap:20", "wait:2"])
            early = ["ramdump:early"] if a.take == "live" and name == "control" else []
            steps = ["wait:6", "tap:18", "wait:4", *early, *start,
                     "wait:4", f"call:{LIVE_ON:#x}:{SEQ_OBJ:#x}", KEYS, KEYS, KEYS, KEYS, f"mem:{counters:#x}:8", f"ramdump:{name}"]
            if brk and name == "hooked":
                # grid: `pea 0x7801` -> `pea 0x7800` (held-step maintenance's batch); live: the recorded note's trig bit not set
                steps.insert(0, f"poke:{lay['rc_note_mask']:#x}:0002" if a.take == "live" else f"poke:{lay['rc_mask']:#x}:7800")
            cmd = [a.venv, "-u", str(HERE / "emu_waverider_menu.py"), "--root", str(ROOT), "--build", str(d),
                   "--snapshot", a.snapshot, "--steps", ",".join(steps), "--count", hex(SITE),
                   "--count", hex(SETTER), "--isr-frame", str(clock + clock // 100 if a.stock_twice and name == "hooked" else clock), "--png-dir", str(work),
                   "--json", str(work / f"{name}.json")]
            r = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
            if r.returncode != 0 or not (work / f"{name}.json").exists():
                raise SystemExit(f"FAIL: the {name} run did not finish: {(r.stdout + r.stderr)[-800:]}")
            runs[name] = json.loads((work / f"{name}.json").read_text())
            have[name] = clock

        facts: dict[str, tuple[bool, str]] = {}
        h, c = runs["hooked"], runs["control"]
        mem = bytes.fromhex(next(iter(h["memory"].values())))
        batched, native = struct.unpack(">II", mem)
        facts["1 the hook ran: calls batched, the others handed back to stock"] = (
            batched > 0 and native > 0, f"{batched} batched, {native} to stock")
        hs, cs = h["counts"], c["counts"]
        facts["2 the step clear as often, the setter fewer times than stock's"] = (
            hs[hex(SITE)] == cs[hex(SITE)] and hs[hex(SETTER)] < cs[hex(SETTER)],
            f"step clear {hs[hex(SITE)]} / {cs[hex(SITE)]}, setter {hs[hex(SETTER)]} / {cs[hex(SETTER)]}")
        live = [next(x["d0"] for x in run_["direct_calls"] if x["fn"] == f"{LIVE_ON:#x}") & 0xFF for run_ in (h, c)]
        facts["0 the recording mode asked for"] = (live == ([1, 1] if a.take == "live" else [0, 0]), f"LIVE RECORDING on: {live}")
        dh, dc = load_dump(work / "hooked.ram"), load_dump(work / "control.ram")
        bad = []
        for lo, hi, what in COMPARED:
            at = first_diff(dc, dh, lo, hi)
            if at is not None:
                bad.append(f"{what}: first difference at {at:#x}")
        nofault = not h["faults"] and not c["faults"] and not h["fault_reports"] and not c["fault_reports"]
        facts["3 the patterns and the kit identical to stock's, byte for byte; no fault"] = (
            not bad and nofault, "; ".join(bad) or ("identical" if nofault else "a fault"))
        if a.take == "live":
            # the two images run a different number of instructions, so a note can fall in the next tick: its micro-timing may be
            # one tick apart, nothing else (--stock-twice: stock against itself with the clock 1% apart does the same)
            d_ = [(at, p_, q_) for lo, hi, _ in COMPARED for at, p_, q_ in span_diffs(dc, dh, lo, hi)]
            de = load_dump(work / "early.ram")
            moved = [at for at, _, _ in d_ if is_stock_moved(de, dc, at)]
            other = [f"{at:#x}: {p_} -> {q_}" for at, p_, q_ in d_ if at not in moved and not is_micro(dc, at, p_, q_)]
            facts["3 the patterns and the kit identical to stock's, byte for byte; no fault"] = (
                not other and nofault, f"{len(d_) - len(moved)} note(s) one tick apart in micro-timing, "
                f"{len(moved)} byte(s) of the DSP frame and its smoothed copy that stock moves by itself, nothing else" if not other and nofault
                else f"{len(other)} other byte(s): {other[:4]}" if other else "a fault")
            facts["1 the hook ran: calls batched, the others handed back to stock"] = (
                batched > 0 or a.stock_twice, f"{batched} batched, {native} to stock")
            if a.stock_twice:
                del facts["2 the step clear as often, the setter fewer times than stock's"]
        return facts, hs[hex(SITE)], cs[hex(SITE)], nofault

    if a.brk and a.take == "live":
        # the control at a period where the build as it is agrees with stock in every fact: what differs then is the break's
        # doing, not the clock's (the break itself changes how often a step is cleared: 28 against 4)
        clock, facts = judged(take, CLOCKS)
        if clock is None or not all(good for good, _ in facts.values()):
            print("NO CONTROL: no period at which the build unbroken agrees with stock")
            return 1
        print(f"the control's period: {clock}, where the build unbroken agrees with stock", flush=True)
        facts = take(clock, True)[0]
    else:
        _, facts = judged(lambda clock: take(clock, a.brk), CLOCKS if a.take == "live" and not a.stock_twice else CLOCKS[:1])
    ok = True
    for k, (good, why) in facts.items():
        print(f"{'PASS' if good else 'FAIL'}  {k}: {why}")
        ok &= good
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({k: [g, w] for k, (g, w) in facts.items()}, indent=1))
    print("each fact passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
