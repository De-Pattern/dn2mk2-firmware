"""Stability audit F48, trial AB (pass 18); v1.17: the sibling firmware's rewrite of it (2026-12-23): write
csrc/waverider/sharc/park.asm, which parks a silent stock voice.

    python scripts/gen_park_asm.py            # writes park.asm, then resolves its jump targets with selas

v1.17: FM TONE alone is parked (dsp.PARK_TYPES), its oscillators' phases kept moving; one loop for the sixteen copies; and
the frame's address is a unit's. Until then nothing was parked on any unit: R12 had to be under 0x2c2000, where the runner
put the frame, and stock passes its receive pages, 0x2c29d0 and 0x2c39d0 (step park runs stock's whole handler to see it).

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

Its page must stand still (audit F70, 2026-12-24). Stock takes a silent voice's settings on every block and smooths them; a
parked voice's unpack sees MIDI, so a knob, an LFO or a new kit's value reached the next note as a glide from the old one. So the
sum of the voice's page (frame slots 25..65, 41 half words), of its NOTE word and of MASTER TUNE (audit F72: stock smooths both
into a silent voice's pitch) is taken every block, turned by a bit a word, and the plain sum beside it (F128, F132, F73: no two
settings that trade values, nor one fine value, leave both standing): when either differs from the last block's, the
voice must be still for dsp.PARK_STILL blocks before it may be parked, and a parked one is woken on that very block, as a
trigger wakes it. A voice whose page always moves (an LFO on it) is never parked: it costs what it does on stock.

FM TONE's phases (dsp.PARK_PHASE, 2026-12-23): stock steps its four oscillators' phases (24 bits, voice + 0x14, + 0x98, + 0x11c,
+ 0x1a0) on every block, sounding or not, and a note restarts them only as PHASE RESET (slot 33) says. So the phases are kept on
the quiet block before a park, their step over that block is measured as it parks (stock still renders the voice in the block
that parks it), and each later parked block adds it: with PHASE
RESET off the next note finds them where stock would have left them, for a voice whose pitch stood still. And stock restarts a
voice whose machine differs from the last frame's (its copy at 0x25c48c, + 148 + 2t), so on the note that ends a park that copy
is given the voice's machine back, if it is still the one it was parked on.

Registers: R4, R8 and R12 are the call's arguments; R4 is the displaced load, done at the end; R12 is only read.
Everything else this uses is saved first and restored (R0-R3, R5-R11, R13-R15, I0, I4). M6 is 1 (the C runtime's).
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
FM_VOICES, FM_STRIDE, FM_PHASE = 0x2412A0, 0x240, 0x14  # FM TONE's voices; its first oscillator's phase (the others + 0x84 each)
FRAME_COPY = 0x25C48C                                  # stock's copy of the last frame (0x1c2877)
RX_LO, RX_HI = 0x2C29D0, 0x2C39D0 + 0x1000              # stock's two receive pages (sw 0x1ca020)
QUIET = 0x37800000                                     # 2^-16
MAGIC = 0x5041524B                                     # "PARK": the state has been zeroed
SAVED = ("R0", "R1", "R2", "R3", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R13", "R14", "R15")


def emit() -> str:
    S = dsp.PARK_STATE_L2
    MAG, GATE, MASK, NPARK, BLOCKS = S, S + 4, S + 8, S + 12, S + 16
    AGE, SAVE = S + 0x40, S + 0x80
    PSUM, STILL = S + 0x280, S + 0x2C0                                   # audit F70: a voice's page sum; blocks it must yet be still
    PLAIN = S + 0xC0                                                     # audit F73: its plain sum, a word of its own
    PST, PPH, PTY = S + 0x100, S + 0x140, S + 0x240                      # PARK_PHASE: 0 none, 1 phases kept, 2 steps known; 4 words a voice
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
    if dsp.PARK_PHASE:
        a(f"// {PST:#x} FM TONE's phases kept (1) or their steps known (2), a word a voice; {PPH:#x} the four, a voice; {PTY:#x} its machine.")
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
    for w in (GATE, MASK, NPARK, BLOCKS, *(AGE + 4 * t for t in range(16)), *(PSUM + 4 * t for t in range(16)), *(PLAIN + 4 * t for t in range(16)), *(STILL + 4 * t for t in range(16)),
              *((PST + 4 * t for t in range(16)) if dsp.PARK_PHASE else ())):
        a(f"      DM({w:#x}) = R0;")
    a(f"      DM({MAG:#x}) = R1;")
    lab("wr_pa_ready")
    a(f"      R0 = DM({BLOCKS:#x});")
    a("      R0 = R0 + 1;")
    a(f"      DM({BLOCKS:#x}) = R0;")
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
    # the sixteen voices, a loop (2026-12-23; written out sixteen times until then: 3 KB of the DSP's image)
    a("      R0 = 0x1;                        // bit t")
    a(f"      R8 = {AGE:#x};                 // AGE + 4t")
    a(f"      R9 = {REC + REC_TYPE:#x};                   // record t's machine type")
    lab("wr_pa_voice")
    a(f"      R5 = {AGE:#x};")
    a("      R7 = R8 - R5;                    // 4t")
    a("      R5 = LSHIFT R7 BY -3;")
    a("      R5 = LSHIFT R5 BY 2;")
    a("      R5 = R5 + R12;")
    a("      R2 = 0x94;")
    a("      R5 = R5 + R2;")
    a("      I0 = R5;                         // its frame machine word: R12 + 148 + 2t, in a 32-bit word")
    a("      R2 = DM(0, I0);")
    a("      R5 = 0x4;")
    a("      R7 = R7 AND R5;                  // t odd: the high half")
    jmp("IF EQ", "wr_pa_even")
    a("      R2 = LSHIFT R2 BY -16;")
    jmp("", "wr_pa_type")
    lab("wr_pa_even")
    a("      R3 = 0xffff;")
    a("      R2 = R2 AND R3;")
    lab("wr_pa_type")
    a("      R1 = R15 AND R0;")
    jmp("IF NE", "wr_pa_clear")                        # a trigger: unpark, start counting again
    a(f"      R3 = {dsp.PARK_TYPES:#x};                        // the last machine that is parked")
    a("      COMP(R2, R3);")
    jmp("IF GT", "wr_pa_clear")                        # not a stock engine
    # its page's sum (audit F70): slots 25..65 at R12 + 218 + 146t, 41 half words: 20 words and a half one, at the low end for
    # t even (in the high half of the word at 216 + 146t) and at the high end for t odd (in the low half)
    a(f"      R5 = {AGE:#x};")
    a("      R5 = R8 - R5;                    // 4t")
    a("      R6 = LSHIFT R5 BY 5;")
    a("      R10 = LSHIFT R5 BY 2;")
    a("      R6 = R6 + R10;")
    a("      R10 = LSHIFT R5 BY -1;")
    a("      R6 = R6 + R10;                   // 146t")
    a("      R6 = R6 + R12;")
    # The adds here are written with the other operand first: the assembler then gives them 32 bits. Written R5 = R5 + R6 they
    # take 16, and the emulator can read two such in a row as one instruction (scripts/check_widths.py).
    # two words outside the page that stock smooths into a silent voice's pitch (audit F72): MASTER TUNE, one for every voice
    # (the low half of its word), and the track's NOTE word, header 2 + 2t: t odd the low half of the word there, t even the
    # high half of the word before. The sum starts from them, the note in the high half.
    a(f"      R5 = {0xA58:#x};")
    a("      R5 = R5 + R12;")
    a("      I4 = R5;")
    a("      R3 = DM(0, I4);                  // MASTER TUNE")
    a("      R5 = 0xffff;")
    a("      R3 = R3 AND R5;")
    a("      R5 = R8;")
    a(f"      R10 = {AGE:#x};")
    a("      R5 = R5 - R10;                   // 4t")
    a("      R5 = LSHIFT R5 BY -1;")
    a("      R5 = R5 + R12;")
    a("      R7 = PASS R7;")
    jmp("IF EQ", "wr_ps_neven")
    a("      R10 = 0x2;")
    a("      R5 = R10 + R5;")
    a("      I4 = R5;")
    a("      R1 = DM(0, I4);")
    a("      R1 = LSHIFT R1 BY 16;")
    jmp("", "wr_ps_note")
    lab("wr_ps_neven")
    a("      I4 = R5;")
    a("      R1 = DM(0, I4);")
    a("      R5 = 0xffff0000;")
    a("      R1 = R1 AND R5;")
    lab("wr_ps_note")
    a("      R3 = R3 OR R1;                   // the plain sum")
    a("      R7 = PASS R7;")
    jmp("IF EQ", "wr_ps_even")
    a(f"      R5 = {218:#x};")
    a("      R6 = R6 + R5;")
    a("      I4 = R6;")
    a("      R5 = R3;                         // the turned sum")
    jmp("", "wr_ps_words")
    lab("wr_ps_even")
    a(f"      R5 = {216:#x};")
    a("      R6 = R6 + R5;")
    a("      I4 = R6;")
    a("      R10 = R3 + R3;                   // turned once before slot 25, which shares MASTER TUNE's half")
    a("      R5 = DM(I4, M6);")
    a("      R5 = LSHIFT R5 BY -16;")
    a("      R3 = R5 + R3;")
    a("      R5 = R10 + R5;")
    lab("wr_ps_words")
    a("      R10 = 0x14;")
    lab("wr_ps_word")
    # the running sum turned by one bit before each word (the sibling's F128): a plain sum is blind to two settings an even number
    # of slots apart that trade values on one block. ROT is not used: the emulator and selas each refuse one of its forms.
    a("      R1 = LSHIFT R5 BY -31;")
    a("      R5 = LSHIFT R5 BY 1;")
    a("      R5 = R1 + R5;")
    a("      R6 = DM(I4, M6);")
    a("      R5 = R6 + R5;")
    a("      R3 = R6 + R3;")
    a("      R10 = R10 - 1;")
    jmp("IF NE", "wr_ps_word")
    a("      R7 = PASS R7;")
    jmp("IF EQ", "wr_ps_summed")
    a("      R1 = LSHIFT R5 BY -31;")
    a("      R5 = LSHIFT R5 BY 1;")
    a("      R5 = R1 + R5;")
    a("      R6 = DM(0, I4);")
    a("      R6 = LSHIFT R6 BY 16;")
    a("      R5 = R6 + R5;")
    a("      R3 = R6 + R3;")
    lab("wr_ps_summed")
    # the plain sum too, a word of its own (the sibling's F132: after twenty turns nine pairs of slots stand on the same bit again;
    # audit F73: added into the turned one, shifted up by 8, one fine value of one slot or two settings at once could cancel out)
    a(f"      R6 = {PLAIN - AGE:#x};")
    a("      R6 = R6 + R8;")
    a("      I4 = R6;")
    a("      R10 = DM(0, I4);")
    a("      DM(0, I4) = R3;")
    a("      R1 = R3 XOR R10;                 // not 0: the plain sum moved")
    a(f"      R3 = {dsp.PARK_TYPES:#x};                        // the last machine that is parked, again")
    a(f"      R6 = {PSUM - AGE:#x};")
    a("      R6 = R6 + R8;")
    a("      I4 = R6;")
    a("      R10 = DM(0, I4);")
    a("      DM(0, I4) = R5;")
    a("      R6 = DM(16, I4);                 // STILL")
    a("      R10 = R5 XOR R10;")
    a("      R10 = R10 OR R1;                 // 0: neither sum moved")
    jmp("IF EQ", "wr_ps_same")
    a(f"      R6 = {dsp.PARK_STILL + 1:#x};                     // it moved: still for so many blocks from here")
    lab("wr_ps_same")
    a("      R6 = PASS R6;")
    jmp("IF EQ", "wr_ps_kept")
    a("      R6 = R6 - 1;")
    a("      DM(16, I4) = R6;")
    lab("wr_ps_kept")
    a("      R1 = R13 AND R0;")
    jmp("IF EQ", "wr_pa_awake")
    a("      R6 = PASS R6;")
    jmp("IF NE", "wr_pa_clear")                        # parked, and its page moved: woken
    jmp("", "wr_pa_write")                             # parked: stays parked
    lab("wr_pa_awake")
    a("      R6 = PASS R6;")
    jmp("IF NE", "wr_pa_zero")                         # not still for long enough
    a("      R1 = R14 AND R0;")
    jmp("IF NE", "wr_pa_zero")                         # held
    a("      I4 = R9;")
    a("      R2 = DM(0, I4);                  // what rendered last block")
    a("      COMP(R2, R3);")
    jmp("IF GT", "wr_pa_zero")
    a(f"      R5 = {(BUFFERS - AGE) & 0xFFFFFFFF:#x};")
    a("      R5 = R5 + R8;")
    a("      I4 = R5;")
    a("      R2 = DM(0, I4);")
    a("      I4 = R2;                         // its track buffer")
    a("      R5 = 0x0;                        // 0.0")
    a(f"      R2 = {QUIET:#x};                 // 2^-16")
    a("      R10 = 0x20;")
    lab("wr_pa_peak")
    a("      R6 = DM(I4, M6);")
    a("      F3 = F5 - F6;")
    a("      F6 = MAX(F6, F3);                // |x|")
    a("      COMP(F6, F2);")
    jmp("IF GE", "wr_pa_zero")                         # a sample at 2^-16 or over: not quiet, and the rest unread
    a("      R10 = R10 - 1;")
    jmp("IF NE", "wr_pa_peak")
    a("      I4 = R8;")
    a("      R2 = DM(0, I4);")
    a("      R2 = R2 + 1;")
    a("      R5 = 0xff;")
    a("      R2 = MIN(R2, R5);")
    a("      DM(0, I4) = R2;")
    a(f"      R5 = {dsp.PARK_BLOCKS:#x};")
    a("      COMP(R2, R5);")
    jmp("IF LT", "wr_pa_next")
    a("      R13 = R13 OR R0;                 // parked from this block")
    if dsp.PARK_PHASE:
        a("      R2 = DM(0, I0);                  // its machine, kept: the frame word's half")
        a("      R5 = 0x0;")
        a("      COMP(R7, R5);")
        jmp("IF EQ", "wr_pa_keven")
        a("      R2 = LSHIFT R2 BY -16;")
        lab("wr_pa_keven")
        a("      R5 = 0xffff;")
        a("      R2 = R2 AND R5;")
        a(f"      R5 = {PTY - AGE:#x};")
        a("      R5 = R5 + R8;")
        a("      I4 = R5;")
        a("      DM(0, I4) = R2;")
    lab("wr_pa_write")
    a("      R11 = R11 + 1;")
    a("      R2 = DM(0, I0);")
    a("      R7 = PASS R7;")
    jmp("IF EQ", "wr_pa_wreven")
    a("      R5 = 0xffff;")
    a("      R2 = R2 AND R5;")
    a("      R5 = 0x40000;")
    jmp("", "wr_pa_wr")
    lab("wr_pa_wreven")
    a("      R5 = 0xffff0000;")
    a("      R2 = R2 AND R5;")
    a("      R5 = 0x4;")
    lab("wr_pa_wr")
    a("      R2 = R2 OR R5;")
    a("      DM(0, I0) = R2;                  // MIDI for the unpack")
    jmp("", "wr_pa_next")
    lab("wr_pa_clear")
    a("      R5 = R13 AND R0;")
    if dsp.PARK_PHASE:                                   # stock compares the frame's machine with its copy of the last frame's and
        jmp("IF EQ", "wr_pa_zero")                       # restarts the voice (its phases too) when they differ: 4 stands there now
    a("      R13 = R13 XOR R5;")
    if dsp.PARK_PHASE:
        a(f"      R5 = {PTY - AGE:#x};")
        a("      R5 = R5 + R8;")
        a("      I4 = R5;")
        a("      R5 = DM(0, I4);                  // the machine it was parked on")
        a("      COMP(R2, R5);")
        jmp("IF NE", "wr_pa_zero")                       # another machine since: stock's own start, as unparked
        a("      R5 = I0;")
        a("      R5 = R5 - R12;")
        a(f"      R3 = {FRAME_COPY:#x};")
        a("      R5 = R5 + R3;")
        a("      I4 = R5;                         // the same word in stock's copy of the last frame")
        a("      R3 = DM(0, I4);")
        a("      R7 = PASS R7;")
        jmp("IF EQ", "wr_pa_ceven")
        a("      R5 = 0xffff;")
        a("      R3 = R3 AND R5;")
        a("      R2 = LSHIFT R2 BY 16;")
        jmp("", "wr_pa_cwr")
        lab("wr_pa_ceven")
        a("      R5 = 0xffff0000;")
        a("      R3 = R3 AND R5;")
        lab("wr_pa_cwr")
        a("      R3 = R3 OR R2;")
        a("      DM(0, I4) = R3;")
    lab("wr_pa_zero")
    a("      R2 = 0x0;")
    a("      I4 = R8;")
    a("      DM(0, I4) = R2;")
    lab("wr_pa_next")
    a("      R5 = 0x4;")
    a("      R8 = R8 + R5;")
    a(f"      R5 = {REC_STRIDE:#x};")
    a("      R9 = R9 + R5;")
    a("      R0 = LSHIFT R0 BY 1;")
    a("      R5 = 0x10000;")
    a("      COMP(R0, R5);")
    jmp("IF NE", "wr_pa_voice")
    a(f"      DM({MASK:#x}) = R13;")
    a(f"      DM({NPARK:#x}) = R11;")
    if dsp.PARK_PHASE:
        offs = [FM_PHASE + 0x84 * k - 0xDC for k in range(4)]            # from the voice + 0xdc, in words: -50, -17, 16, 49
        a("      // FM TONE's phases, a parked voice's stepped on")
        a("      R11 = 0x0;                       // 4t")
        a(f"      R14 = {FM_VOICES + 0xDC:#x};")
        a(f"      R15 = {PPH:#x};")
        a(f"      R7 = {REC + REC_TYPE:#x};")
        a("      R10 = 0x10;")
        lab("wr_pp_voice")
        a(f"      R5 = {PST:#x};")
        a("      R5 = R5 + R11;")
        a("      I4 = R5;")
        a("      R2 = R13;")
        a("      R13 = LSHIFT R13 BY -1;")
        a("      R1 = 0x1;")
        a("      R1 = R2 AND R1;")
        jmp("IF NE", "wr_pp_parked")
        a("      R0 = 0x0;")
        a("      DM(0, I4) = R0;")
        a(f"      R5 = {AGE:#x};")
        a("      R5 = R5 + R11;")
        a("      I0 = R5;")
        a("      R2 = DM(0, I0);")
        a(f"      R5 = {dsp.PARK_BLOCKS - 1:#x};                        // the block before it may park")
        a("      COMP(R2, R5);")
        jmp("IF NE", "wr_pp_next")
        a("      I0 = R7;")
        a("      R2 = DM(0, I0);                  // what rendered last block: FM TONE is 0")
        a("      R2 = PASS R2;")
        jmp("IF NE", "wr_pp_next")
        a("      R0 = 0x1;")
        a("      DM(0, I4) = R0;")
        a("      I0 = R14;")
        a("      I4 = R15;")
        for k, o4 in enumerate(offs):
            a(f"      R2 = DM({o4 // 4}, I0);")
            a(f"      DM({k}, I4) = R2;")
        jmp("", "wr_pp_next")
        lab("wr_pp_parked")
        a("      R2 = DM(0, I4);")
        a("      R2 = PASS R2;")
        jmp("IF EQ", "wr_pp_next")
        a("      R0 = 0x2;")
        a("      DM(0, I4) = R0;")
        a("      I0 = R14;")
        a("      I4 = R15;")
        a("      R5 = 0xffffff;")
        a("      COMP(R2, R0);")
        jmp("IF EQ", "wr_pp_add")
        for k, o4 in enumerate(offs):
            a(f"      R2 = DM({o4 // 4}, I0);")
            a(f"      R3 = DM({k}, I4);")
            a("      R2 = R2 - R3;")
            a("      R2 = R2 AND R5;")
            a(f"      DM({k}, I4) = R2;                // its step over one block")
        jmp("", "wr_pp_next")                            # stock still renders the voice in the block that parks it: no step
        lab("wr_pp_add")
        for k, o4 in enumerate(offs):
            a(f"      R2 = DM({o4 // 4}, I0);")
            a(f"      R3 = DM({k}, I4);")
            a("      R2 = R2 + R3;")
            a("      R2 = R2 AND R5;")
            a(f"      DM({o4 // 4}, I0) = R2;")
        lab("wr_pp_next")
        a("      R0 = 0x4;")
        a("      R11 = R11 + R0;")
        a(f"      R0 = {FM_STRIDE:#x};")
        a("      R14 = R14 + R0;")
        a("      R0 = 0x10;")
        a("      R15 = R15 + R0;")
        a(f"      R0 = {REC_STRIDE:#x};")
        a("      R7 = R7 + R0;")
        a("      R10 = R10 - 1;")
        jmp("IF NE", "wr_pp_voice")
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
