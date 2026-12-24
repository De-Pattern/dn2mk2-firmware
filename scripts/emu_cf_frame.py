"""The firmware's own frames for the SHARC runner's step `frame` (2026-12-23).

The runner makes the frames of every other step itself (dnfw.waverider.frame), so a disagreement between that model and
what the ColdFire really sends would pass them all. Here the booted firmware builds them: track 1 set to each of MACHINES
with its own defaults (poked into the live kit, copied by the OS's kit sync), [TRIG 1] pressed, and the frame its audio
handler builds read as it is sent: one struck (sN), one held after it (hN). Every voice carries the active track's machine.

`steps()` is the menu harness's step list, `sequence()` the order the runner is given them in."""
from __future__ import annotations

from dnfw.perc import live as PL
from dnfw.perc import machines as PM
from dnfw.waverider import frame as FR

KIT = 0x4210C08C                                # the snapshot's live kit ([0x800052a0])
MACHINES = ("TRX-BD", "PI-SD", "EFM-CY", "GND-SN")  # one of each family
LFO = (35, 43, 44)                             # the snapshot's sound has LFOs on these: they move, as on a unit
KEY = 25                                        # [TRIG 1]


def type_word(k: int) -> int:
    n = (k * 128 + 127) // PM.N
    while (n * PM.N) >> 7 != k:
        n -= 1
    return n << 8


def machines() -> list[str]:
    return [m for m in MACHINES if m in PM.NAMES]


def steps() -> list[str]:
    snd, out = KIT + 52, ["wait:3"]
    for i, m in enumerate(machines()):
        w = {PM.TYPE_REC[1]: type_word(PM.NAMES.index(m))}
        for (_rec, slot, lo, top), x in zip(PM.PARAMS + PM.FX_PARAMS, list(PL.defaults(m)) + list(PL.FX_OFF)):
            w[slot] = PL.word_of(x, top, lo)
        out += [f"poke:{snd + 0xDE:#x}:05"] + [f"poke:{snd + 20 + 2 * s:#x}:{v:04x}" for s, v in sorted(w.items())]
        out += ["sync", "wait:4", f"press:{KEY}", "wait:4", f"frame:s{i}", "wait:2", f"frame:h{i}", f"release:{KEY}", "wait:4"]
    return out


def sequence(held: int = 3) -> list[str]:
    return [n for i in range(len(machines())) for n in (f"s{i}", *([f"h{i}"] * held))]


def wrong(where) -> list[str]:
    """what the frames in WHERE (sN/hN.frame_be.bin) have that the kit does not"""
    import pathlib
    import struct
    out, at = [], lambda b, o: struct.unpack_from(">H", b, o)[0]        # noqa: E731
    for i, m in enumerate(machines()):
        for n in (f"s{i}", f"h{i}"):
            b = (pathlib.Path(where) / f"{n}.frame_be.bin").read_bytes()
            trig = at(b, FR.TRIG_NOTE)
            if n[0] == "s" and trig.bit_count() != 1 or n[0] == "h" and trig:
                out.append(f"{n}: trig word {trig:#06x}")
            for v in range(16):
                if at(b, 148 + 2 * v) != 5:
                    out.append(f"{n}: voice {v + 1} is type {at(b, 148 + 2 * v)}")
                got = at(b, FR.slot_offset(v, PM.TYPE_REC[1])) * PM.N >> 15
                if got != PM.NAMES.index(m):
                    out.append(f"{n}: voice {v + 1} is {PM.NAMES[got]}, the kit says {m}")
                for (_rec, slot, lo, top), x in list(zip(PM.PARAMS, PL.defaults(m)))[1:]:      # (the first is pitch: the note is in it)
                    want = PL.word_of(x, top, lo)
                    if slot not in LFO and abs(at(b, FR.slot_offset(v, slot)) - want) > 1:     # (the smoother's last place)
                        out.append(f"{n}: voice {v + 1} slot {slot} is {at(b, FR.slot_offset(v, slot)):#06x}, the kit says {want:#06x}")
    return out


if __name__ == "__main__":
    print(",".join(steps()))
