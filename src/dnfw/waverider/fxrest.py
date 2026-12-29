"""v1.17: the send effects at rest (docs/fx-rest.md): the places and constants fxrest.asm (scripts/gen_fxrest_asm.py),
dnfw.waverider.dsp and dnfw.perc.guard share. The addresses are stock OS 1.11's, read in the SHARC runner 2026-12-23."""
from __future__ import annotations

import dataclasses
import struct


@dataclasses.dataclass(frozen=True)
class Effect:
    name: str
    site: int              # sw of the engine's CJUMP to it
    stock: int             # sw it calls
    inp: int               # its input, 64 floats (L then R)
    out: int               # its output, 64 floats: rest fills them with zeros
    heard: int             # 64 floats that say whether it is silent, as it ends (the reverb: the plate's, not yet mixed)
    count: int             # its settings' words, at its argument R8
    need: int              # silent blocks before it rests: more than its longest line
    sends: int             # the 16 tracks' send targets


# the chorus's lines are 1,280 samples (40 blocks), the delay's 524,288 (16,384), the plate's 16,384 of pre-delay and
# about 24,000 round its tank (1,262). A setting that moves takes an effect's count back to a quarter of NEED: 1 s more
# (the delay 8 s), for stock's own smoothing (its delay time glides with a time constant of about 0.25 s)
CHORUS = Effect("chorus", 0x1C1BE1, 0xB84D5C, 0x25B568, 0x25B668, 0x25B668, 5, 2_048, 0x257A24)
DELAY = Effect("delay", 0x1C1C58, 0xB8482C, 0x25AF68, 0x25B068, 0x25B068, 7, 16_640, 0x2579D8)
REVERB = Effect("reverb", 0x1C1D11, 0xB836BC, 0x25B268, 0x25B368, 0x800587F8, 7, 2_048, 0x25798C)
EFFECTS = (CHORUS, DELAY, REVERB)          # the order the engine calls them in
CHORUS_TO_DELAY, CHORUS_TO_REVERB, DELAY_TO_REVERB = 0x257A6C, 0x257A70, 0x257A20     # sends between them
INPUT_SENDS = (0x257A8C, 6)                # the external inputs' sends: three pairs
TEMPO = 0x257E80                           # the frame's tempo, a float in BPM, where stock's delay itself reads it (sw 0xb84849; written each block at
#                                            sw 0x1c302a): 120 -> 90 moves the delay's time (0x80459370) from 1,500 to 2,000 frames and none of its seven
#                                            settings. v1.17..v1.21 watched 0x26C3B8, the first entry of a table nothing writes: a delay at rest missed a
#                                            new tempo and its next echo slid (the sibling firmware's finding, 2026-12-29; its 0x2414DC holds 440.0 here)
TEMPO_STEP = 13                            # counted as a moved setting from 2^13 of the float's 2^23 on (0.05 to 0.1 %): a followed clock's wander is not
# 2^-25: the engine's tracks run at 1/46 of full scale (x 14.125 x 3.2768 to the outputs), so this is -117 dBFS
QUIET_EXP = -25
QUIET_BITS = struct.unpack("<I", struct.pack("<f", 2.0 ** QUIET_EXP))[0]

ROOM = 0x400                               # the code, then the state (zeros but for the records' constants)
STATE_BYTES = 0x100
LOAD = 0x200B9300                          # dsp.PARK_STATE_L2 + dsp.PARK_STATE_BYTES
STATE = LOAD + ROOM
SAVE_R4, SAVE_R8, SAVE_R12, SAVE_I0 = (STATE + 4 * k for k in range(4))
THIS, RAN, T0, SPENT = (STATE + 0x10 + 4 * k for k in range(4))
TAILX, SPENT_LAST, EXP2_READY = STATE + 0x20, STATE + 0x24, STATE + 0x28     # dnfw.perc.guard's
REC0, REC_BYTES = STATE + 0x40, 0x40
R_AGE, R_COST, R_NEED, R_IN, R_OUT, R_COUNT, R_TEMPO, R_HEARD, R_SET = range(9)      # a record's words


def rec(k: int) -> int:
    return REC0 + REC_BYTES * k


def state_bytes() -> bytes:
    """The state as it loads: zeros, and each record's constants."""
    out = bytearray(STATE_BYTES)
    for k, e in enumerate(EFFECTS):
        at = rec(k) - STATE
        for w, v in ((R_NEED, e.need), (R_IN, e.inp), (R_OUT, e.out), (R_COUNT, e.count), (R_HEARD, e.heard)):
            struct.pack_into("<I", out, at + 4 * w, v)
    return bytes(out)
