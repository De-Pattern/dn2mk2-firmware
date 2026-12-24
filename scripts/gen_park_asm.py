"""Stability audit F48, trial AB (pass 18): write csrc/waverider/sharc/park.asm, which parks a silent stock voice.

    python scripts/gen_park_asm.py            # writes park.asm, then resolves its jump targets with selas

A stock voice (frame machine 0..3: FM TONE, WAVETONE, FM DRUM, SWARMER) costs stock's render on every block, sounding or not,
until a note of another machine takes it (F4, F47: 12,620 cycles a block on a unit). wr_park runs where entry_mark.asm
already runs, in the handler just before it calls the per-block routine sw 0x1c2712 (which copies the frame from R12 and
unpacks it), and writes 4 (MIDI: no engine renders it) into the frame's machine word of each parked voice. So the frame
the unpack reads says MIDI for it, and the next note on it (any trigger bit) gives it back its own machine on the very
block of the note, as when stock itself hands a voice from one machine to another.

A voice is parked when, all of these at once:
- the frame's machine for it is a stock engine (0..3), now;
- no trigger bit for it in this frame (the four masks at frame bytes 34, 36, 38, 40);
- its gate is off: the gate goes on with a note bit (mask 34) and off with a release bit (mask 36; the runner, pass 18:
  36 alone releases the amp, 40 alone does not); a frame with both leaves it on;
- the block the chain left in its track buffer (the 32 floats after its amp, read before this block's unpack) has been
  under 2^-16 (-96 dB, the Monomachine's rest level) for PARK_BLOCKS blocks in a row, with the gate off throughout
  (8 blocks, 5.3 ms: a sub-bass tail dips under 2^-16 for a block near a zero crossing; for 8 blocks only an 8 Hz tail
  under -78 dB, or a 20 Hz one under -87 dB, does).
A voice's buffer is read only while it may be parked (a stock engine last block, gate off, not parked), and only up to
its first sample at 2^-16 or over. A parked voice stays parked, its machine word rewritten every block, until a trigger bit for it, or a frame machine that
is not a stock engine. The unpark leaves the frame alone: that block's unpack sees the voice's own machine.

Registers: R4, R8 and R12 are the call's arguments; R4 is the displaced load, done at the end; R8 and R12 are only read.
Everything else this uses is saved first and restored (R0-R3, R5-R7, R10, R11, R13-R15, I0, I4). M6 is 1 (the C runtime's).
It runs after MARK0 is stamped, so the guard's frame accounting has its time.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from dnfw.waverider import dsp  # noqa: E402

OUT = ROOT / "csrc" / "waverider" / "sharc" / "park.asm"
REC, REC_STRIDE, REC_TYPE = 0x2554B8, 0x234, 0x1B4     # the track records, their machine type (sharc-voice-path.md)
BUFFERS = 0x254A60                                     # the 16 track buffer pointers (32 floats each)
QUIET = 0x37800000                                     # 2^-16
MAGIC = 0x5041524B                                     # "PARK": the state has been zeroed
SAVED = ("R0", "R1", "R2", "R3", "R5", "R6", "R7", "R10", "R11", "R13", "R14", "R15")


RX_LO, RX_HI = 0x2C29D0, 0x2C39D0 + 0x1000    # stock's receive pages (docs/link-research.md)


def emit() -> str:
    S = dsp.PARK_STATE_L2
    MAG, GATE, MASK, NPARK, BLOCKS = S, S + 4, S + 8, S + 12, S + 16
    AGE, SAVE = S + 0x40, S + 0x80
    o = []
    a = o.append
    lab = lambda n: (a(f".GLOBAL {n}.;"), a(f"{n}.:"))                    # noqa: E731
    jmp = lambda cond, n: a(f"      {cond + ' ' if cond else ''}JUMP 0x0;                 // -> {n}.")   # noqa: E731
    a("// park.asm -- stability audit F48, trial AB: park a silent stock voice (written by scripts/gen_park_asm.py).")
    a("//")
    a("// Our own code, assembled with selache's `selas` (GPL-3.0, used as a tool and never linked in).")
    a("//")
    for line in __doc__.strip().splitlines()[3:]:
        a(("// " + line).rstrip())
    a("//")
    a(f"// PLACEMENT IS FIXED: this code loads at PM sw {dsp.PARK_SW:#x} (L2 {dsp.PARK_L2_LOAD:#x}); entry_mark.asm jumps here.")
    a(f"// State (L2, zeros at load; zeroed again by the code until MAGIC is set): {MAG:#x} MAGIC, {GATE:#x} GATE (bit t: held),")
    a(f"// {MASK:#x} PARKED (bit t), {NPARK:#x} voices parked this block, {BLOCKS:#x} blocks run, {AGE:#x} AGE[16] (quiet blocks),")
    a(f"// {SAVE:#x} the saved registers. PARK_BLOCKS = {dsp.PARK_BLOCKS}.")
    a("")
    a(".SECTION/PM seg_pmco;")
    a("")
    lab("wr_park")
    for k, r in enumerate(SAVED):
        a(f"      DM({SAVE + 4 * k:#x}) = {r};")
    a("      R0 = I0;")
    a(f"      DM({SAVE + 4 * len(SAVED):#x}) = R0;")
    a("      R0 = I4;")
    a(f"      DM({SAVE + 4 * len(SAVED) + 4:#x}) = R0;")
    a(f"      R0 = DM({MAG:#x});")
    a(f"      R1 = {MAGIC:#x};")
    a("      COMP(R0, R1);")
    jmp("IF EQ", "wr_pa_ready")
    a("      R0 = 0x0;")
    for w in (GATE, MASK, NPARK, BLOCKS, *(AGE + 4 * t for t in range(16))):
        a(f"      DM({w:#x}) = R0;")
    a(f"      DM({MAG:#x}) = R1;")
    lab("wr_pa_ready")
    a(f"      R0 = DM({BLOCKS:#x});")
    a("      R0 = R0 + 1;")
    a(f"      DM({BLOCKS:#x}) = R0;")
    # v1.17: stock's two receive pages (0x2c29d0 and 0x2c39d0, sw 0x1ca020), and nothing else. Until v1.16 the bounds were
    # 0x2c0000 and 0x2c2000, from the place the runner put the frame (0x2c0478): on a unit nothing was ever parked
    a(f"      R0 = {RX_LO:#x};                   // R12 must be one of stock's receive pages, or nothing is done")
    a("      COMP(R12, R0);")
    jmp("IF LT", "wr_pa_out")
    a(f"      R0 = {RX_HI:#x};")
    a("      COMP(R12, R0);")
    jmp("IF GE", "wr_pa_out")
    a("      I0 = R12;")
    a("      R1 = DM(8, I0);                  // frame bytes 32..35: mask 34 in the high half")
    a("      R1 = LSHIFT R1 BY -16;           // note bits")
    a("      R2 = DM(9, I0);                  // bytes 36..39: mask 36 low, mask 38 high")
    a("      R3 = DM(10, I0);                 // bytes 40..43: mask 40 low")
    a("      R0 = 0xffff;")
    a("      R5 = R2 AND R0;                  // release bits")
    a("      R6 = LSHIFT R2 BY -16;")
    a("      R3 = R3 AND R0;")
    a("      R15 = R1 OR R5;")
    a("      R15 = R15 OR R6;")
    a("      R15 = R15 OR R3;                 // any trigger bit")
    a("      R7 = R5 XOR R0;                  // not released")
    a(f"      R14 = DM({GATE:#x});")
    a("      R14 = R14 AND R7;")
    a("      R14 = R14 OR R1;                 // held: a note bit wins over a release in the same frame")
    a(f"      DM({GATE:#x}) = R14;")
    a(f"      R13 = DM({MASK:#x});")
    a("      R11 = 0x0;")
    for t in range(16):
        bit, wi, odd = 1 << t, 37 + t // 2, t & 1
        n = f"wr_pa_{t}"
        a(f"      // voice {t}")
        a(f"      R0 = {bit:#x};")
        a("      R1 = R15 AND R0;")
        jmp("IF NE", f"{n}_clear")                     # a trigger: unpark, start counting again
        a(f"      R2 = DM({wi}, I0);               // its frame machine word")
        if odd:
            a("      R2 = LSHIFT R2 BY -16;")
        else:
            a("      R3 = 0xffff;")
            a("      R2 = R2 AND R3;")
        a("      R3 = 0x3;")
        a("      COMP(R2, R3);")
        jmp("IF GT", f"{n}_clear")                     # not a stock engine
        a("      R1 = R13 AND R0;")
        jmp("IF NE", f"{n}_write")                     # parked: stays parked
        a("      R1 = R14 AND R0;")
        jmp("IF NE", f"{n}_zero")                      # held
        a(f"      R2 = DM({REC + REC_STRIDE * t + REC_TYPE:#x});   // what rendered last block")
        a("      COMP(R2, R3);")
        jmp("IF GT", f"{n}_zero")
        a(f"      R2 = DM({BUFFERS + 4 * t:#x});")
        a("      I4 = R2;")
        a("      R5 = 0x0;                        // 0.0")
        a(f"      R2 = {QUIET:#x};                 // 2^-16")
        a("      R10 = 0x20;")
        lab(f"{n}_peak")
        a("      R6 = DM(I4, M6);")
        a("      F7 = F5 - F6;")
        a("      F6 = MAX(F6, F7);                // |x|")
        a("      COMP(F6, F2);")
        jmp("IF GE", f"{n}_zero")                      # a sample at 2^-16 or over: not quiet, and the rest unread
        a("      R10 = R10 - 1;")
        jmp("IF NE", f"{n}_peak")
        a(f"      R2 = DM({AGE + 4 * t:#x});")
        a("      R2 = R2 + 1;")
        a("      R5 = 0xff;")
        a("      R2 = MIN(R2, R5);")
        a(f"      DM({AGE + 4 * t:#x}) = R2;")
        a(f"      R5 = {dsp.PARK_BLOCKS:#x};")
        a("      COMP(R2, R5);")
        jmp("IF LT", f"{n}_next")
        a("      R13 = R13 OR R0;                 // parked from this block")
        lab(f"{n}_write")
        a("      R11 = R11 + 1;")
        a(f"      R2 = DM({wi}, I0);")
        if odd:
            a("      R5 = 0xffff;")
            a("      R2 = R2 AND R5;")
            a("      R5 = 0x40000;")
        else:
            a("      R5 = 0xffff0000;")
            a("      R2 = R2 AND R5;")
            a("      R5 = 0x4;")
        a("      R2 = R2 OR R5;")
        a(f"      DM({wi}, I0) = R2;               // MIDI for the unpack")
        jmp("", f"{n}_next")
        lab(f"{n}_clear")
        a(f"      R5 = {0xFFFFFFFF ^ bit:#x};")
        a("      R13 = R13 AND R5;")
        lab(f"{n}_zero")
        a("      R2 = 0x0;")
        a(f"      DM({AGE + 4 * t:#x}) = R2;")
        lab(f"{n}_next")
    a(f"      DM({MASK:#x}) = R13;")
    a(f"      DM({NPARK:#x}) = R11;")
    lab("wr_pa_out")
    a(f"      R0 = DM({SAVE + 4 * len(SAVED):#x});")
    a("      I0 = R0;")
    a(f"      R0 = DM({SAVE + 4 * len(SAVED) + 4:#x});")
    a("      I4 = R0;")
    for k, r in enumerate(SAVED):
        a(f"      {r} = DM({SAVE + 4 * k:#x});")
    a("      R4 = 0x268438;                   // the load entry_mark's JUMP displaced")
    a("      JUMP 0x1c9fbc;                   // back to the call")
    a(".wr_park..end:")
    return "\n".join(o) + "\n"


def main() -> int:
    import sharc_resolve_jumps as rj
    src = emit()
    with tempfile.TemporaryDirectory() as tmp:
        out, be, offs = rj.resolve(src, dsp.PARK_SW, pathlib.Path(tmp))
    OUT.write_text(out, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(offs)} instructions, {len(be)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
