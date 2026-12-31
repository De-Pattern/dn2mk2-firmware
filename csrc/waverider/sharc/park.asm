// park.asm -- stability audit F48, trial AB: park a silent stock voice (written by scripts/gen_park_asm.py).
//
// Our own code, assembled with selache's `selas` (GPL-3.0, used as a tool and never linked in).
//
//     python scripts/gen_park_asm.py            # writes park.asm, then resolves its jump targets with selas
//
// v1.17: FM TONE alone is parked (dsp.PARK_TYPES), its oscillators' phases kept moving; one loop for the sixteen copies; and
// the frame's address is a unit's. Until then nothing was parked on any unit: R12 had to be under 0x2c2000, where the runner
// put the frame, and stock passes its receive pages, 0x2c29d0 and 0x2c39d0 (step park runs stock's whole handler to see it).
//
// A stock voice (frame machine 0..3: FM TONE, WAVETONE, FM DRUM, SWARMER) costs stock's render on every block, sounding or not,
// until a note of another machine takes it (F4, F47: 12,620 cycles a block on a unit). wr_park runs where entry_mark.asm
// already runs, in the handler just before it calls the per-block routine sw 0x1c2712 (which copies the frame from R12 and
// unpacks it), and writes 4 (MIDI: no engine renders it) into the frame's machine word of each parked voice. So the frame
// the unpack reads says MIDI for it, and the next note on it (any trigger bit) gives it back its own machine on the very
// block of the note, as when stock itself hands a voice from one machine to another.
//
// A voice is parked when, all of these at once:
// - the frame's machine for it is a stock engine (0..3), now;
// - no trigger bit for it in this frame (the four masks at frame bytes 34, 36, 38, 40);
// - its gate is off: the gate goes on with a note bit (mask 34) and off with a release bit (mask 36; the runner, pass 18:
//   36 alone releases the amp, 40 alone does not); a frame with both leaves it on;
// - the block the chain left in its track buffer (the 32 floats after its amp, read before this block's unpack) has been
//   under 2^-16 (-96 dB, the Monomachine's rest level) for PARK_BLOCKS blocks in a row, with the gate off throughout
//   (8 blocks, 5.3 ms: a sub-bass tail dips under 2^-16 for a block near a zero crossing; for 8 blocks only an 8 Hz tail
//   under -78 dB, or a 20 Hz one under -87 dB, does).
// A voice's buffer is read only while it may be parked (a stock engine last block, gate off, not parked), and only up to
// its first sample at 2^-16 or over. A parked voice stays parked, its machine word rewritten every block, until a trigger bit for it, or a frame machine that
// is not a stock engine. The unpark leaves the frame alone: that block's unpack sees the voice's own machine.
//
// Its page must stand still (audit F70, 2026-12-24). Stock takes a silent voice's settings on every block and smooths them; a
// parked voice's unpack sees MIDI, so a knob, an LFO or a new kit's value reached the next note as a glide from the old one. So the
// sum of the voice's page (frame slots 25..65, 41 half words), of its NOTE word and of MASTER TUNE (audit F72: stock smooths both
// into a silent voice's pitch) is taken every block, turned by a bit a word, and the plain sum beside it (F128, F132, F73: no two
// settings that trade values, nor one fine value, leave both standing): when either differs from the last block's, the
// voice must be still for dsp.PARK_STILL blocks before it may be parked, and a parked one is woken on that very block, as a
// trigger wakes it. A voice whose page always moves (an LFO on it) is never parked: it costs what it does on stock.
//
// FM TONE's phases (dsp.PARK_PHASE, 2026-12-23): stock steps its four oscillators' phases (24 bits, voice + 0x14, + 0x98, + 0x11c,
// + 0x1a0) on every block, sounding or not, and a note restarts them only as PHASE RESET (slot 33) says. So the phases are kept on
// the quiet block before a park, their step over that block is measured as it parks (stock still renders the voice in the block
// that parks it), and each later parked block adds it: with PHASE
// RESET off the next note finds them where stock would have left them, for a voice whose pitch stood still. And stock restarts a
// voice whose machine differs from the last frame's (its copy at 0x25c48c, + 148 + 2t), so on the note that ends a park that copy
// is given the voice's machine back, if it is still the one it was parked on.
//
// Registers: R4, R8 and R12 are the call's arguments; R4 is the displaced load, done at the end; R12 is only read.
// Everything else this uses is saved first and restored (R0-R3, R5-R11, R13-R15, I0, I4). M6 is 1 (the C runtime's).
// It runs after MARK0 is stamped, so the guard's frame accounting has its time.
//
// PLACEMENT IS FIXED: this code loads at PM sw 0xbdc000 (L2 0x200b8000); entry_mark.asm jumps here.
// State (L2, zeros at load; zeroed again by the code until MAGIC is set): 0x200b9000 MAGIC, 0x200b9004 GATE (bit t: held),
// 0x200b9008 PARKED (bit t), 0x200b900c voices parked this block, 0x200b9010 blocks run, 0x200b9040 AGE[16] (quiet blocks),
// 0x200b9100 FM TONE's phases kept (1) or their steps known (2), a word a voice; 0x200b9140 the four, a voice; 0x200b9240 its machine.
// 0x200b9080 the saved registers. PARK_BLOCKS = 8.

.SECTION/PM seg_pmco;

.GLOBAL wr_park.;
wr_park.:
      DM(0x200b9080) = R0;
      DM(0x200b9084) = R1;
      DM(0x200b9088) = R2;
      DM(0x200b908c) = R3;
      DM(0x200b9090) = R5;
      DM(0x200b9094) = R6;
      DM(0x200b9098) = R7;
      DM(0x200b909c) = R8;
      DM(0x200b90a0) = R9;
      DM(0x200b90a4) = R10;
      DM(0x200b90a8) = R11;
      DM(0x200b90ac) = R13;
      DM(0x200b90b0) = R14;
      DM(0x200b90b4) = R15;
      R0 = I0;
      DM(0x200b90b8) = R0;
      R0 = I4;
      DM(0x200b90bc) = R0;
      R0 = DM(0x200b9000);
      R1 = 0x5041524b;
      COMP(R0, R1);
      IF EQ JUMP 0xbdc13f;                 // -> wr_pa_ready.
      R0 = 0x0;
      DM(0x200b9004) = R0;
      DM(0x200b9008) = R0;
      DM(0x200b900c) = R0;
      DM(0x200b9010) = R0;
      DM(0x200b9040) = R0;
      DM(0x200b9044) = R0;
      DM(0x200b9048) = R0;
      DM(0x200b904c) = R0;
      DM(0x200b9050) = R0;
      DM(0x200b9054) = R0;
      DM(0x200b9058) = R0;
      DM(0x200b905c) = R0;
      DM(0x200b9060) = R0;
      DM(0x200b9064) = R0;
      DM(0x200b9068) = R0;
      DM(0x200b906c) = R0;
      DM(0x200b9070) = R0;
      DM(0x200b9074) = R0;
      DM(0x200b9078) = R0;
      DM(0x200b907c) = R0;
      DM(0x200b9280) = R0;
      DM(0x200b9284) = R0;
      DM(0x200b9288) = R0;
      DM(0x200b928c) = R0;
      DM(0x200b9290) = R0;
      DM(0x200b9294) = R0;
      DM(0x200b9298) = R0;
      DM(0x200b929c) = R0;
      DM(0x200b92a0) = R0;
      DM(0x200b92a4) = R0;
      DM(0x200b92a8) = R0;
      DM(0x200b92ac) = R0;
      DM(0x200b92b0) = R0;
      DM(0x200b92b4) = R0;
      DM(0x200b92b8) = R0;
      DM(0x200b92bc) = R0;
      DM(0x200b90c0) = R0;
      DM(0x200b90c4) = R0;
      DM(0x200b90c8) = R0;
      DM(0x200b90cc) = R0;
      DM(0x200b90d0) = R0;
      DM(0x200b90d4) = R0;
      DM(0x200b90d8) = R0;
      DM(0x200b90dc) = R0;
      DM(0x200b90e0) = R0;
      DM(0x200b90e4) = R0;
      DM(0x200b90e8) = R0;
      DM(0x200b90ec) = R0;
      DM(0x200b90f0) = R0;
      DM(0x200b90f4) = R0;
      DM(0x200b90f8) = R0;
      DM(0x200b90fc) = R0;
      DM(0x200b92c0) = R0;
      DM(0x200b92c4) = R0;
      DM(0x200b92c8) = R0;
      DM(0x200b92cc) = R0;
      DM(0x200b92d0) = R0;
      DM(0x200b92d4) = R0;
      DM(0x200b92d8) = R0;
      DM(0x200b92dc) = R0;
      DM(0x200b92e0) = R0;
      DM(0x200b92e4) = R0;
      DM(0x200b92e8) = R0;
      DM(0x200b92ec) = R0;
      DM(0x200b92f0) = R0;
      DM(0x200b92f4) = R0;
      DM(0x200b92f8) = R0;
      DM(0x200b92fc) = R0;
      DM(0x200b9100) = R0;
      DM(0x200b9104) = R0;
      DM(0x200b9108) = R0;
      DM(0x200b910c) = R0;
      DM(0x200b9110) = R0;
      DM(0x200b9114) = R0;
      DM(0x200b9118) = R0;
      DM(0x200b911c) = R0;
      DM(0x200b9120) = R0;
      DM(0x200b9124) = R0;
      DM(0x200b9128) = R0;
      DM(0x200b912c) = R0;
      DM(0x200b9130) = R0;
      DM(0x200b9134) = R0;
      DM(0x200b9138) = R0;
      DM(0x200b913c) = R0;
      DM(0x200b9000) = R1;
.GLOBAL wr_pa_ready.;
wr_pa_ready.:
      R0 = DM(0x200b9010);
      R0 = R0 + 1;
      DM(0x200b9010) = R0;
      R0 = 0x2c29d0;                   // R12 must be one of stock's receive pages, or nothing is done
      COMP(R12, R0);
      IF LT JUMP 0xbdc3e4;                 // -> wr_pa_out.
      R0 = 0x2c49d0;
      COMP(R12, R0);
      IF GE JUMP 0xbdc3e4;                 // -> wr_pa_out.
      I0 = R12;
      R1 = DM(8, I0);                  // frame bytes 32..35: mask 34 in the high half
      R1 = LSHIFT R1 BY -16;           // note bits
      R2 = DM(9, I0);                  // bytes 36..39: mask 36 low, mask 38 high
      R3 = DM(10, I0);                 // bytes 40..43: mask 40 low
      R0 = 0xffff;
      R5 = R2 AND R0;                  // release bits
      R6 = LSHIFT R2 BY -16;
      R3 = R3 AND R0;
      R15 = R1 OR R5;
      R15 = R15 OR R6;
      R15 = R15 OR R3;                 // any trigger bit
      R7 = R5 XOR R0;                  // not released
      R14 = DM(0x200b9004);
      R14 = R14 AND R7;
      R14 = R14 OR R1;                 // held: a note bit wins over a release in the same frame
      DM(0x200b9004) = R14;
      R13 = DM(0x200b9008);
      R11 = 0x0;
      R0 = 0x1;                        // bit t
      R8 = 0x200b9040;                 // AGE + 4t
      R9 = 0x25566c;                   // record t's machine type
.GLOBAL wr_pa_voice.;
wr_pa_voice.:
      R5 = 0x200b9040;
      R7 = R8 - R5;                    // 4t
      R5 = LSHIFT R7 BY -3;
      R5 = LSHIFT R5 BY 2;
      R5 = R5 + R12;
      R2 = 0x94;
      R5 = R5 + R2;
      I0 = R5;                         // its frame machine word: R12 + 148 + 2t, in a 32-bit word
      R2 = DM(0, I0);
      R5 = 0x4;
      R7 = R7 AND R5;                  // t odd: the high half
      IF EQ JUMP 0xbdc1a2;                 // -> wr_pa_even.
      R2 = LSHIFT R2 BY -16;
      JUMP 0xbdc1a6;                 // -> wr_pa_type.
.GLOBAL wr_pa_even.;
wr_pa_even.:
      R3 = 0xffff;
      R2 = R2 AND R3;
.GLOBAL wr_pa_type.;
wr_pa_type.:
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc2dc;                 // -> wr_pa_clear.
      R3 = 0x0;                        // the last machine that is parked
      COMP(R2, R3);
      IF GT JUMP 0xbdc2dc;                 // -> wr_pa_clear.
      R5 = 0x200b9040;
      R5 = R8 - R5;                    // 4t
      R6 = LSHIFT R5 BY 5;
      R10 = LSHIFT R5 BY 2;
      R6 = R6 + R10;
      R10 = LSHIFT R5 BY -1;
      R6 = R6 + R10;                   // 146t
      R6 = R6 + R12;
      R5 = 0xa58;
      R5 = R5 + R12;
      I4 = R5;
      R3 = DM(0, I4);                  // MASTER TUNE
      R5 = 0xffff;
      R3 = R3 AND R5;
      R5 = R8;
      R10 = 0x200b9040;
      R5 = R5 - R10;                   // 4t
      R5 = LSHIFT R5 BY -1;
      R5 = R5 + R12;
      R7 = PASS R7;
      IF EQ JUMP 0xbdc1e8;                 // -> wr_ps_neven.
      R10 = 0x2;
      R5 = R10 + R5;
      I4 = R5;
      R1 = DM(0, I4);
      R1 = LSHIFT R1 BY 16;
      JUMP 0xbdc1f0;                 // -> wr_ps_note.
.GLOBAL wr_ps_neven.;
wr_ps_neven.:
      I4 = R5;
      R1 = DM(0, I4);
      R5 = 0xffff0000;
      R1 = R1 AND R5;
.GLOBAL wr_ps_note.;
wr_ps_note.:
      R3 = R3 OR R1;                   // the plain sum
      R7 = PASS R7;
      IF EQ JUMP 0xbdc1fe;                 // -> wr_ps_even.
      R5 = 0xda;
      R6 = R6 + R5;
      I4 = R6;
      R5 = R3;                         // the turned sum
      JUMP 0xbdc20d;                 // -> wr_ps_words.
.GLOBAL wr_ps_even.;
wr_ps_even.:
      R5 = 0xd8;
      R6 = R6 + R5;
      I4 = R6;
      R10 = R3 + R3;                   // turned once before slot 25, which shares MASTER TUNE's half
      R5 = DM(I4, M6);
      R5 = LSHIFT R5 BY -16;
      R3 = R5 + R3;
      R5 = R10 + R5;
.GLOBAL wr_ps_words.;
wr_ps_words.:
      R10 = 0x14;
.GLOBAL wr_ps_word.;
wr_ps_word.:
      R1 = LSHIFT R5 BY -31;
      R5 = LSHIFT R5 BY 1;
      R5 = R1 + R5;
      R6 = DM(I4, M6);
      R5 = R6 + R5;
      R3 = R6 + R3;
      R10 = R10 - 1;
      IF NE JUMP 0xbdc20f;                 // -> wr_ps_word.
      R7 = PASS R7;
      IF EQ JUMP 0xbdc235;                 // -> wr_ps_summed.
      R1 = LSHIFT R5 BY -31;
      R5 = LSHIFT R5 BY 1;
      R5 = R1 + R5;
      R6 = DM(0, I4);
      R6 = LSHIFT R6 BY 16;
      R5 = R6 + R5;
      R3 = R6 + R3;
.GLOBAL wr_ps_summed.;
wr_ps_summed.:
      R6 = 0x80;
      R6 = R6 + R8;
      I4 = R6;
      R10 = DM(0, I4);
      DM(0, I4) = R3;
      R1 = R3 XOR R10;                 // not 0: the plain sum moved
      R3 = 0x0;                        // the last machine that is parked, again
      R6 = 0x240;
      R6 = R6 + R8;
      I4 = R6;
      R10 = DM(0, I4);
      DM(0, I4) = R5;
      R6 = DM(16, I4);                 // STILL
      R10 = R5 XOR R10;
      R10 = R10 OR R1;                 // 0: neither sum moved
      IF EQ JUMP 0xbdc255;                 // -> wr_ps_same.
      R6 = 0xc1;                     // it moved: still for so many blocks from here
.GLOBAL wr_ps_same.;
wr_ps_same.:
      R6 = PASS R6;
      IF EQ JUMP 0xbdc25c;                 // -> wr_ps_kept.
      R6 = R6 - 1;
      DM(16, I4) = R6;
.GLOBAL wr_ps_kept.;
wr_ps_kept.:
      R1 = R13 AND R0;
      IF EQ JUMP 0xbdc268;                 // -> wr_pa_awake.
      R6 = PASS R6;
      IF NE JUMP 0xbdc2dc;                 // -> wr_pa_clear.
      JUMP 0xbdc2bf;                 // -> wr_pa_write.
.GLOBAL wr_pa_awake.;
wr_pa_awake.:
      R6 = PASS R6;
      IF NE JUMP 0xbdc30d;                 // -> wr_pa_zero.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc30d;                 // -> wr_pa_zero.
      I4 = R9;
      R2 = DM(0, I4);                  // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc30d;                 // -> wr_pa_zero.
      R5 = 0xe019ba20;
      R5 = R5 + R8;
      I4 = R5;
      R2 = DM(0, I4);
      I4 = R2;                         // its track buffer
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_peak.;
wr_pa_peak.:
      R6 = DM(I4, M6);
      F3 = F5 - F6;
      F6 = MAX(F6, F3);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc30d;                 // -> wr_pa_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc28a;                 // -> wr_pa_peak.
      I4 = R8;
      R2 = DM(0, I4);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0, I4) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc313;                 // -> wr_pa_next.
      R13 = R13 OR R0;                 // parked from this block
      R2 = DM(0, I0);                  // its machine, kept: the frame word's half
      R5 = 0x0;
      COMP(R7, R5);
      IF EQ JUMP 0xbdc2b4;                 // -> wr_pa_keven.
      R2 = LSHIFT R2 BY -16;
.GLOBAL wr_pa_keven.;
wr_pa_keven.:
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x200;
      R5 = R5 + R8;
      I4 = R5;
      DM(0, I4) = R2;
.GLOBAL wr_pa_write.;
wr_pa_write.:
      R11 = R11 + 1;
      R2 = DM(0, I0);
      R7 = PASS R7;
      IF EQ JUMP 0xbdc2d0;                 // -> wr_pa_wreven.
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      JUMP 0xbdc2d6;                 // -> wr_pa_wr.
.GLOBAL wr_pa_wreven.;
wr_pa_wreven.:
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
.GLOBAL wr_pa_wr.;
wr_pa_wr.:
      R2 = R2 OR R5;
      DM(0, I0) = R2;                  // MIDI for the unpack
      JUMP 0xbdc313;                 // -> wr_pa_next.
.GLOBAL wr_pa_clear.;
wr_pa_clear.:
      R5 = R13 AND R0;
      IF EQ JUMP 0xbdc30d;                 // -> wr_pa_zero.
      R13 = R13 XOR R5;
      R5 = 0x200;
      R5 = R5 + R8;
      I4 = R5;
      R5 = DM(0, I4);                  // the machine it was parked on
      COMP(R2, R5);
      IF NE JUMP 0xbdc30d;                 // -> wr_pa_zero.
      R5 = I0;
      R5 = R5 - R12;
      R3 = 0x25c48c;
      R5 = R5 + R3;
      I4 = R5;                         // the same word in stock's copy of the last frame
      R3 = DM(0, I4);
      R7 = PASS R7;
      IF EQ JUMP 0xbdc306;                 // -> wr_pa_ceven.
      R5 = 0xffff;
      R3 = R3 AND R5;
      R2 = LSHIFT R2 BY 16;
      JUMP 0xbdc30a;                 // -> wr_pa_cwr.
.GLOBAL wr_pa_ceven.;
wr_pa_ceven.:
      R5 = 0xffff0000;
      R3 = R3 AND R5;
.GLOBAL wr_pa_cwr.;
wr_pa_cwr.:
      R3 = R3 OR R2;
      DM(0, I4) = R3;
.GLOBAL wr_pa_zero.;
wr_pa_zero.:
      R2 = 0x0;
      I4 = R8;
      DM(0, I4) = R2;
.GLOBAL wr_pa_next.;
wr_pa_next.:
      R5 = 0x4;
      R8 = R8 + R5;
      R5 = 0x234;
      R9 = R9 + R5;
      R0 = LSHIFT R0 BY 1;
      R5 = 0x10000;
      COMP(R0, R5);
      IF NE JUMP 0xbdc183;                 // -> wr_pa_voice.
      DM(0x200b9008) = R13;
      DM(0x200b900c) = R11;
      // FM TONE's phases, a parked voice's stepped on
      R11 = 0x0;                       // 4t
      R14 = 0x24137c;
      R15 = 0x200b9140;
      R7 = 0x25566c;
      R10 = 0x10;
.GLOBAL wr_pp_voice.;
wr_pp_voice.:
      R5 = 0x200b9100;
      R5 = R5 + R11;
      I4 = R5;
      R2 = R13;
      R13 = LSHIFT R13 BY -1;
      R1 = 0x1;
      R1 = R2 AND R1;
      IF NE JUMP 0xbdc37c;                 // -> wr_pp_parked.
      R0 = 0x0;
      DM(0, I4) = R0;
      R5 = 0x200b9040;
      R5 = R5 + R11;
      I0 = R5;
      R2 = DM(0, I0);
      R5 = 0x7;                        // the block before it may park
      COMP(R2, R5);
      IF NE JUMP 0xbdc3d4;                 // -> wr_pp_next.
      I0 = R7;
      R2 = DM(0, I0);                  // what rendered last block: FM TONE is 0
      R2 = PASS R2;
      IF NE JUMP 0xbdc3d4;                 // -> wr_pp_next.
      R0 = 0x1;
      DM(0, I4) = R0;
      I0 = R14;
      I4 = R15;
      R2 = DM(-50, I0);
      DM(0, I4) = R2;
      R2 = DM(-17, I0);
      DM(1, I4) = R2;
      R2 = DM(16, I0);
      DM(2, I4) = R2;
      R2 = DM(49, I0);
      DM(3, I4) = R2;
      JUMP 0xbdc3d4;                 // -> wr_pp_next.
.GLOBAL wr_pp_parked.;
wr_pp_parked.:
      R2 = DM(0, I4);
      R2 = PASS R2;
      IF EQ JUMP 0xbdc3d4;                 // -> wr_pp_next.
      R0 = 0x2;
      DM(0, I4) = R0;
      I0 = R14;
      I4 = R15;
      R5 = 0xffffff;
      COMP(R2, R0);
      IF EQ JUMP 0xbdc3b4;                 // -> wr_pp_add.
      R2 = DM(-50, I0);
      R3 = DM(0, I4);
      R2 = R2 - R3;
      R2 = R2 AND R5;
      DM(0, I4) = R2;                // its step over one block
      R2 = DM(-17, I0);
      R3 = DM(1, I4);
      R2 = R2 - R3;
      R2 = R2 AND R5;
      DM(1, I4) = R2;                // its step over one block
      R2 = DM(16, I0);
      R3 = DM(2, I4);
      R2 = R2 - R3;
      R2 = R2 AND R5;
      DM(2, I4) = R2;                // its step over one block
      R2 = DM(49, I0);
      R3 = DM(3, I4);
      R2 = R2 - R3;
      R2 = R2 AND R5;
      DM(3, I4) = R2;                // its step over one block
      JUMP 0xbdc3d4;                 // -> wr_pp_next.
.GLOBAL wr_pp_add.;
wr_pp_add.:
      R2 = DM(-50, I0);
      R3 = DM(0, I4);
      R2 = R2 + R3;
      R2 = R2 AND R5;
      DM(-50, I0) = R2;
      R2 = DM(-17, I0);
      R3 = DM(1, I4);
      R2 = R2 + R3;
      R2 = R2 AND R5;
      DM(-17, I0) = R2;
      R2 = DM(16, I0);
      R3 = DM(2, I4);
      R2 = R2 + R3;
      R2 = R2 AND R5;
      DM(16, I0) = R2;
      R2 = DM(49, I0);
      R3 = DM(3, I4);
      R2 = R2 + R3;
      R2 = R2 AND R5;
      DM(49, I0) = R2;
.GLOBAL wr_pp_next.;
wr_pp_next.:
      R0 = 0x4;
      R11 = R11 + R0;
      R0 = 0x240;
      R14 = R14 + R0;
      R0 = 0x10;
      R15 = R15 + R0;
      R0 = 0x234;
      R7 = R7 + R0;
      R10 = R10 - 1;
      IF NE JUMP 0xbdc336;                 // -> wr_pp_voice.
.GLOBAL wr_pa_out.;
wr_pa_out.:
      R0 = DM(0x200b90b8);
      I0 = R0;
      R0 = DM(0x200b90bc);
      I4 = R0;
      R0 = DM(0x200b9080);
      R1 = DM(0x200b9084);
      R2 = DM(0x200b9088);
      R3 = DM(0x200b908c);
      R5 = DM(0x200b9090);
      R6 = DM(0x200b9094);
      R7 = DM(0x200b9098);
      R8 = DM(0x200b909c);
      R9 = DM(0x200b90a0);
      R10 = DM(0x200b90a4);
      R11 = DM(0x200b90a8);
      R13 = DM(0x200b90ac);
      R14 = DM(0x200b90b0);
      R15 = DM(0x200b90b4);
      R4 = 0x268438;                   // the load entry_mark's JUMP displaced
      JUMP 0x1c9fbc;                   // back to the call
.wr_park..end:
