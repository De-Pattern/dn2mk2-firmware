"""v0.34: ask the unit what poisons a voice (docs/timing-model.md), over USB MIDI, read-only.

    python tools/dn2diag.py                      DIAG, then the four scans, in plain words
    python tools/dn2diag.py diag                 the guard's record, the DSP load, the counters
    python tools/dn2diag.py scan ADDR WORDS      non-finite words in any DSP memory range
    python tools/dn2diag.py watch [SECONDS]      the four scans again every two seconds
    python tools/dn2diag.py entries              every pool slot's entry, and whether the DSP will play it
    python tools/dn2diag.py guard [SECONDS]      v0.97: the DSP guard's own numbers (its limit, the stock's
                                                 time after ours, each slot's last cost), read while you play;
                                                 with SECONDS, again every second and the worst kept

The scans (each the DSP walking the range, 1,024 words a block, about 2 ms):

    voice 1's P-I delay lines   0x82200000  2048 words     voice 4's   0x82206000
    the 16 voices' L2 state     0x200a0000  4096 words     the PERC state  0x2de180  512

Run it right after a power-on, before any note is played, then after the note that kills
voice 1, then `watch` with nothing playing. A non-finite word before any note says the
memory is poisoned at boot (the fill did not land, or something wrote there); one that
appears while nothing plays says something on the unit writes there; one only after a note
says our own voice made it. Needs a v0.34 build (SysEx commands 24 and 25).
"""

from __future__ import annotations

import pathlib
import struct
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

from dn2samples import HELLO, Link  # noqa: E402

DIAG, SCAN, ENTRY, GUARDW = 24, 25, 27, 37
GUARD = 0x2DE000                                   # dnfw.perc.guard: the words GUARDW sends, 5 windows of 16
GUARD_NAMES = {0x00: "LIMIT", 0x04: "PREV", 0x08: "SKIPS", 0x0C: "START", 0x10: "PERIOD", 0x14: "COUNT",
               0x18: "SKIPMASK", 0x1C: "TAIL", 0x20: "PREV_AFTER", 0x24: "PREV_MARK", 0x28: "OURS_END",
               0x2C: "METER_NOW", 0x30: "METER_IDLE", 0x34: "SLIPS", 0xC0: "BLOWN_COUNT", 0xC4: "BLOWN_INFO",
               0xC8: "BLOWN_WHERE", 0xCC: "BLOWN_WORD", 0xD0: "BLOWN_MASK", 0xD4: "RESERVE", 0xD8: "LIMIT_PERC",
               0xDC: "STRUCK", 0xE0: "RES_I", 0x110: "IDLE_TOTAL", 0x118: "BLOCKS", 0x124: "MARK",
               0x12C: "AFTER", 0x13C: "MARK0"}
GUARD_NAMES.update({0x40 + 4 * t: f"COST_PERC[{t + 1}]" for t in range(16)})
GUARD_NAMES.update({0x80 + 4 * t: f"COST_SMP[{t + 1}]" for t in range(16)})
SCANS = (("voice 1's P-I delay lines (DDR)", 0x82200000, 2048),
         ("voice 4's P-I delay lines (DDR)", 0x82206000, 2048),
         ("the 16 voices' Machinedrum state (L2)", 0x200A0000, 4096),
         ("the 16 voices' PERC state (L1)", 0x2DE180, 512))


def u32s(p: bytes) -> list[int]:
    return list(struct.unpack(f">{len(p) // 4}I", p[:len(p) // 4 * 4]))


def diag(link: Link) -> dict:
    d = u32s(link.call(DIAG))
    keys = ("wipes", "info", "where", "mask", "since", "load", "load_peak", "skipped", "periods", "frames",
            "scan_count", "scan_first", "scan_done", "scan_seq")
    return dict(zip(keys, d))


def say_diag(d: dict) -> None:
    print(f"DSP load {d['load']} % (peak {d['load_peak'] / 10:.1f} %), {d['frames']:,} audio frames since power-on")
    if d["wipes"]:
        slot, mtype = d["info"] & 0xFF, d["info"] >> 8
        where = d["where"]
        w = ("its delay lines, word %d" % (where & 0x7FFF)) if where & 0x8000 and where != 0xFFFF else "not its delay lines (its own state, its input or the effects)"
        ago = "" if d["since"] == 0xFFFFFFFF else f", the last {d['since'] / 1500:.1f} s ago"
        print(f"the output guard wiped a voice {d['wipes']} time(s){ago}: last voice {slot + 1}, machine type {mtype}, "
              f"the NaN in {w}; voices ever wiped: {[t + 1 for t in range(16) if d['mask'] >> t & 1]}")
    else:
        print("the output guard has wiped no voice since power-on")
    if d["skipped"]:
        print(f"voices left out for DSP time at some point: {[t + 1 for t in range(16) if d['skipped'] >> t & 1]}")


def scan(link: Link, addr: int, words: int, timeout: float = 5.0) -> tuple[int, int]:
    """-> (non-finite words, the first one's index or -1)"""
    p = link.call(SCAN, struct.pack(">II", addr, words))
    seq = struct.unpack(">H", p[:2])[0]
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = diag(link)
        if d["scan_done"] == (seq & 0xFFFF) and d["scan_seq"] == seq:
            first = -1 if d["scan_first"] == 0xFFFFFFFF else d["scan_first"]
            return d["scan_count"], first
        time.sleep(0.05)
    raise TimeoutError("the scan did not finish (is the DSP's link up?)")


def say_scans(link: Link) -> None:
    for name, addr, words in SCANS:
        n, first = scan(link, addr, words)
        if n:
            print(f"  {name}: {n} non-finite word(s), the first at index {first} (address {addr + 4 * first:#010x})")
        else:
            print(f"  {name}: clean")


WORST_HIGH = {0x08, 0x1C, 0xC0, 0xD4, *(0x40 + 4 * t for t in range(16)), *(0x80 + 4 * t for t in range(16))}
WORST_LOW = {0x00, 0xD8}                         # LIMIT, LIMIT_PERC: their worst is their lowest


def guard_words(link: Link) -> tuple[dict[int, int], int, dict[int, int]]:
    """v0.97: the guard's 80 words as last heard -> ({offset: value}, the oldest window's age in periods,
    {window: its age in periods})"""
    words, oldest, ages = {}, 0, {}
    for w in range(5):
        # audit F22: v0.97..v1.01 report a window heard in the very period it is read as age 0xFFFFFFFF
        # (periods - (periods | 1)), the same as "never heard": ask again a few times before giving up
        for _ in range(8):
            p = link.call(GUARDW, bytes([w]))
            v = u32s(p)
            if v and v[0] != 0xFFFFFFFF:
                break
        if not v or v[0] == 0xFFFFFFFF:
            raise SystemExit("the DSP has sent no guard words yet (is a v0.97 build running, and the link up?)")
        oldest = max(oldest, v[0])
        ages[w] = v[0]
        for k, x in enumerate(v[1:17]):
            words[64 * w + 4 * k] = x
    return words, oldest, ages


def say_guard(words: dict[int, int], worst: dict[int, int] | None = None) -> None:
    for off in sorted(GUARD_NAMES):
        if off in words and (words[off] or (worst and worst.get(off))):
            extra = f"   (worst {worst[off]:,})" if worst and off in worst else ""
            print(f"  {GUARD + off:#08x} {GUARD_NAMES[off]:<16} {words[off]:>12,}{extra}")


def entry_verdict(e: bytes, pool: int) -> str:
    """the DSP's entry check (dnfw.sampler.program.entry_check), replayed: '' if it plays"""
    from dnfw.sampler import machines as SM  # noqa: PLC0415
    base, frames, rate, fmt = struct.unpack("<IIII", e)
    if not frames and not base:
        return "empty"
    off = base - pool
    if off < SM.DATA_OFFSET:
        return f"base {off:#x} is before the pool's data ({SM.DATA_OFFSET:#x}): plays as empty"
    if off >= SM.POOL_BYTES:
        return f"base {off:#x} is past the pool ({SM.POOL_BYTES:#x}): plays as empty"
    if frames <= 0 or frames > SM.POOL_BYTES // 4:
        return f"{frames} frames: plays as empty"
    if (fmt & 0xFF) > 1:
        return f"format {fmt & 0xFF}: plays as empty"
    end = off + frames * (2 if fmt & 0xFF else 4)
    if end > SM.POOL_BYTES:
        return f"ends at {end:#x}, past the pool: plays as empty"
    if SM.REC_OFFSET <= off < SM.REC_END:
        return "" if end <= SM.REC_END else f"a recording that runs past the recordings' area ({end:#x} > {SM.REC_END:#x})"
    return ""


def say_entries(link: Link) -> None:
    from dnfw.sampler import machines as SM  # noqa: PLC0415
    for k in range(SM.POOL_SLOTS):
        p = link.call(ENTRY, bytes([k]))
        e, name, pool = p[:16], p[16:24].split(b"\0")[0].decode("ascii", "replace"), struct.unpack(">I", p[24:28])[0]
        base, frames, rate, fmt = struct.unpack("<IIII", e)
        if not frames and not base:
            continue
        v = entry_verdict(e, pool)
        kind = "recording" if SM.REC_OFFSET <= base - pool < SM.REC_END else "sample"
        print(f"slot {k + 1:3d} {name:8s} {kind:9s} at {base - pool:#010x} {frames:9d} frames {rate:6d} Hz "
              f"{'int16' if fmt & 0xFF else 'float32'} slices {fmt >> 8 & 0xFF} flags {fmt >> 16:#x}: {v or 'plays'}")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    port_name = "Digitone II"
    if "--port" in args:
        k = args.index("--port")
        port_name = args[k + 1]
        del args[k:k + 2]
    if sys.platform == "win32":
        import winmidi  # noqa: PLC0415
        port = winmidi.Port(port_name)
    else:                                        # macOS, Linux: mido + python-rtmidi (tools/anymidi.py)
        import anymidi  # noqa: PLC0415
        port = anymidi.Port(port_name)
    try:
        link = Link(port)
        proto = struct.unpack(">H", link.call(HELLO)[:2])[0]
        if proto < 5:
            raise SystemExit(f"sample link {proto}: a v0.34 build is needed")
        cmd = args[0] if args else "all"
        if cmd == "diag":
            say_diag(diag(link))
        elif cmd == "scan":
            n, first = scan(link, int(args[1], 0), int(args[2], 0))
            print(f"{n} non-finite word(s)" + (f", the first at index {first}" if n else ""))
        elif cmd == "entries":
            if proto < 6:
                raise SystemExit("ENTRY needs a v0.35 build")
            say_entries(link)
        elif cmd == "guard":
            if proto < 11:
                raise SystemExit("GUARDW needs a v0.97 build")
            secs = float(args[1]) if len(args) > 1 else 0.0
            # the audit's passes 2 and 3 (2026-12-11, F4, F14): pairs from one frame share a window (MARK, MARK0 in
            # window 4; PREV, OURS_END and PERIOD in window 0). The idle packet is packed before this frame's end
            # mark, so PREV is this frame's start and OURS_END the last frame's end: our voices' end within their
            # frame is OURS_END - PREV + PERIOD. A value outside 0..PERIOD is dropped (and counted), as is a sample
            # whose window is older than the sampling interval. Sampled ten times a second, printed once a second.
            # A clock stamp's raw maximum means nothing; LIMIT's worst is its lowest
            STEP = 0.1                                   # seconds between samples
            stale_after = int(STEP * 1500) + 1           # periods (1,500 a second)
            worst: dict[int, int] = {}
            entry, ours = [], []
            dropped = {"stale": 0, "entry out of range": 0, "end out of range": 0}
            end = time.time() + secs
            last_print = 0.0
            while True:
                words, age, ages = guard_words(link)
                for off, x in words.items():
                    if off in WORST_HIGH:
                        worst[off] = max(worst.get(off, 0), x)
                    elif off in WORST_LOW:
                        worst[off] = min(worst.get(off, 0xFFFFFFFF), x)
                period = words[0x10]
                if secs and (ages[0] > stale_after or ages[4] > stale_after):
                    dropped["stale"] += 1
                else:
                    e = (words[0x124] - words[0x13C]) & 0xFFFFFFFF          # MARK - MARK0: this frame's entry time
                    o = (words[0x28] - words[0x04] + period) & 0xFFFFFFFF   # the last frame's end within its frame
                    if period and e <= period:
                        entry.append(e)
                    else:
                        dropped["entry out of range"] += 1
                    if period and o <= period:
                        ours.append(o)
                    else:
                        dropped["end out of range"] += 1
                    now = time.time()
                    if secs and now - last_print >= 1.0 and entry and ours:
                        last_print = now
                        print(f"  {time.strftime('%H:%M:%S')}  entry {entry[-1]:>9,}  ours ended {ours[-1]:>9,}  "
                              f"PERIOD {period:>9,}  LIMIT {words[0x00]:>9,}  TAIL {words[0x1C]:>9,}", flush=True)
                if time.time() >= end:
                    break
                time.sleep(STEP)
            print(f"the DSP's guard words (oldest window {age / 1500:.2f} s old):")
            say_guard(words, worst if secs else None)
            for name, xs in (("entry time (MARK - MARK0)", entry), ("our voices' end in their frame", ours)):
                if not xs:
                    print(f"  {name}: no sample in range")
                    continue
                lo, hi = min(xs), max(xs)
                third = (hi - lo) / 3 or 1
                bins = [sum(1 for x in xs if lo + k * third <= x < lo + (k + 1) * third + (1 if k == 2 else 0))
                        for k in range(3)]
                print(f"  {name}: lowest {lo:,}, highest {hi:,}, {len(xs)} samples; by thirds of the range {bins}")
            if any(dropped.values()):
                print(f"  dropped: {dropped}")
        elif cmd == "watch":
            end = time.time() + (float(args[1]) if len(args) > 1 else 60.0)
            while time.time() < end:
                print(time.strftime("%H:%M:%S"))
                say_scans(link)
                time.sleep(2.0)
        else:
            say_diag(diag(link))
            print("scans:")
            say_scans(link)
    finally:
        port.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
