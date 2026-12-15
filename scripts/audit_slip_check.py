"""Stability audit (docs/qa/STABILITY-AUDIT.md, F28): is a unit's output one page out, and does it lose blocks?
Host only, nothing here writes to a unit.

    python scripts/audit_slip_check.py wav RECORDING.wav      a recording of the fault (any sample rate, 2 s or more)
    python scripts/audit_slip_check.py lost 60                a unit on USB, v0.97 or later: blocks lost in 60 s
    python scripts/audit_slip_check.py selftest

wav: a slipped output page joins two pieces of audio 64 samples apart twice in every 32 samples, so the sound's
highest octaves jump 1,500 times a second, exactly. The test is the line at 1,500 Hz (and 3,000) in the level of the
recording above 6 kHz, against what lies beside it. Clean audio has no such line. Record ONE held, plain note (an FM
TONE sine or a saw, everything else muted): hats and noise fill the same octaves and hide it.

lost: the guard words' window 4 (SysEx 37) holds one block's start time (MARK0, the core's clock) and the count of
blocks our code has run (BLOCKS), together. Between two readings the clock says how many frames went by and the
count how many blocks ran; the difference is the blocks stock's audio task skipped. An odd number of them leaves
the output one page out.
"""
from __future__ import annotations

import math
import pathlib
import random
import sys
import time
import wave

FRAME = 1_000_000_000 / 1500            # the core's cycles in a frame (1 GHz, 1,500 frames a second)
MARK0, BLOCKS = 0x13C, 0x118


def lost_blocks(samples: list[tuple[int, int]]) -> int:
    """(MARK0, BLOCKS) readings in order, under 4 s apart -> the frames that had no block"""
    n = 0
    for (m0, b0), (m1, b1) in zip(samples, samples[1:]):
        n += round(((m1 - m0) & 0xFFFFFFFF) / FRAME) - ((b1 - b0) & 0xFFFFFFFF)
    return n


def read_unit(seconds: float) -> None:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import dn2diag as D                                      # noqa: PLC0415
    if sys.platform == "win32":
        import winmidi as midi                               # noqa: PLC0415
    else:
        import anymidi as midi                               # noqa: PLC0415
    port = midi.Port("Digitone II")
    link, rows, told = D.Link(port), [], 0
    end = time.time() + seconds
    try:
        while time.time() < end:
            words, _, ages = D.guard_words(link)
            if ages[4] < 1500 and (not rows or words[BLOCKS] != rows[-1][1]):
                rows.append((words[MARK0], words[BLOCKS]))
            n = lost_blocks(rows)
            if n != told:
                print(f"  {time.strftime('%H:%M:%S')}  blocks lost so far: {n}", flush=True)
                told = n
            time.sleep(0.1)
    finally:
        getattr(port, "close", lambda: None)()
    n = lost_blocks(rows)
    print(f"{len(rows)} readings over {seconds:.0f} s: {n} block(s) lost"
          + (f"; that is {'an odd number: the output page slipped' if n % 2 else 'an even number: the page is back in step'}"
             if n else ""))


def splice_lines(x, rate: float) -> list[tuple[float, float]]:
    """[(Hz, dB over what lies beside it)] for the 1,500 and 3,000 Hz lines in the level of X's top octaves"""
    import numpy as np                                       # noqa: PLC0415
    x = np.asarray(x, dtype=float)
    n = len(x)
    spec = np.fft.rfft(x * np.hanning(n))
    f = np.fft.rfftfreq(n, 1 / rate)
    spec[f < 6000] = 0
    level = np.fft.irfft(spec, n) ** 2
    env = np.abs(np.fft.rfft((level - level.mean()) * np.hanning(n)))
    out = []
    for hz in (1500.0, 3000.0):
        near = (abs(f - hz) <= max(hz * 2e-4, 2 * rate / n))             # the two clocks differ by up to 200 ppm
        beside = (abs(f - hz) < 60) & (abs(f - hz) > 5)
        out.append((hz, 20 * math.log10(env[near].max() / (np.median(env[beside]) + 1e-30))))
    return out


def verdict(lines) -> str:
    best = max(db for _, db in lines)                        # a splice in mid-page leaves only the 3,000 Hz line
    return ("the output is ONE PAGE OUT (F28)" if best > 30 else "unclear: record one held, plain note" if best > 22
            else "no slipped page heard")


def read_wav(path: str):
    import numpy as np                                       # noqa: PLC0415
    with wave.open(path) as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(min(n, 30 * rate))
    if width == 2:
        x = np.frombuffer(raw, "<i2").astype(float) / 32768
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        x = ((b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16) ^ 0x800000) - 0x800000
        x = x.astype(float) / 8388608
    else:
        raise SystemExit("a 16- or 24-bit PCM WAV, please")
    return x.reshape(-1, ch)[:, 0], rate


def slipped(x, end: float, block: int = 32):
    """X as the codec plays it when every block is written into the page being played, END of a frame in"""
    import numpy as np                                       # noqa: PLC0415
    k, y = round(block * end), np.array(x, dtype=float)
    for b in range(2, len(x) // block):
        y[b * block:b * block + k] = x[(b - 2) * block:(b - 2) * block + k]
    return y


def selftest() -> None:
    import numpy as np                                       # noqa: PLC0415
    rng = np.random.default_rng(1)
    t = np.arange(48000 * 4) / 48000
    tone = 0.5 * np.sin(2 * np.pi * 220 * t)
    saws = sum(0.2 * (2 * ((f * t) % 1) - 1) for f in (110.0, 164.81, 220.0, 329.63))
    hits = rng.standard_normal(len(t)) * np.exp(-((t * 4) % 1) * 12) * 0.5 + 0.4 * np.sin(2 * np.pi * 55 * t)
    bad = 0
    for name, x in (("a 220 Hz sine", tone), ("four saws", saws), ("hats over a bass", hits)):
        for end in (None,) if name.startswith("hats") else (None, 0.5, 0.65, 0.9):
            y = x if end is None else slipped(x, end)
            for rate in (48000, 44100):
                z = y if rate == 48000 else np.interp(np.arange(int(len(y) * 44100 / 48000 * 1.00005)) * 48000 / 44100
                                                      / 1.00005, np.arange(len(y)), y)      # its clock 50 ppm out
                z = np.round((z / max(abs(z)) * 0.7 + 1e-4 * rng.standard_normal(len(z))) * 32767) / 32767
                lines = splice_lines(z, rate)
                v = verdict(lines)
                ok = ("ONE PAGE OUT" in v) == (end is not None)
                bad += not ok
                print(f"  {'ok  ' if ok else 'WRONG'} {name:18s} {'clean' if end is None else f'slipped, block ends at {end}':32s}"
                      f" {rate} Hz: " + ", ".join(f"{hz:.0f} Hz {db:5.1f} dB" for hz, db in lines) + f": {v}")
    random.seed(1)
    for drop in (0, 1, 2, 7):
        m, b, rows, left = 123456789, 4294967000, [], drop
        for k in range(600):
            rows.append(((m + random.randrange(200_000)) & 0xFFFFFFFF, b & 0xFFFFFFFF))
            n = random.randrange(140, 170)
            s = 1 if left and k % 50 == 49 else 0
            left -= s
            m, b = m + round(n * FRAME * 1.00005), b + n - s
        got = lost_blocks(rows)
        bad += got != drop
        print(f"  {'ok  ' if got == drop else 'WRONG'} {drop} block(s) dropped in {len(rows)} readings: counted {got}")
    print("selftest:", "PASS" if not bad else f"FAIL ({bad})")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["selftest"]:
        selftest()
    elif a[:1] == ["wav"] and len(a) == 2:
        found = splice_lines(*read_wav(a[1]))
        print(", ".join(f"{hz:.0f} Hz line {db:.1f} dB over its surroundings" for hz, db in found) + ": " + verdict(found))
    elif a[:1] == ["lost"]:
        read_unit(float(a[1]) if len(a) > 1 else 60.0)
    else:
        print(__doc__)
