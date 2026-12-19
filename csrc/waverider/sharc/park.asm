// park.asm -- stability audit F48, trial AB: park a silent stock voice (written by scripts/gen_park_asm.py).
//
// Our own code, assembled with selache's `selas` (GPL-3.0, used as a tool and never linked in).
//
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
// Registers: R4, R8 and R12 are the call's arguments; R4 is the displaced load, done at the end; R8 and R12 are only read.
// Everything else this uses is saved first and restored (R0-R3, R5-R7, R10, R11, R13-R15, I0, I4). M6 is 1 (the C runtime's).
// It runs after MARK0 is stamped, so the guard's frame accounting has its time.
//
// PLACEMENT IS FIXED: this code loads at PM sw 0xbdc000 (L2 0x200b8000); entry_mark.asm jumps here.
// State (L2, zeros at load; zeroed again by the code until MAGIC is set): 0x200b9000 MAGIC, 0x200b9004 GATE (bit t: held),
// 0x200b9008 PARKED (bit t), 0x200b900c voices parked this block, 0x200b9010 blocks run, 0x200b9040 AGE[16] (quiet blocks),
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
      DM(0x200b909c) = R10;
      DM(0x200b90a0) = R11;
      DM(0x200b90a4) = R13;
      DM(0x200b90a8) = R14;
      DM(0x200b90ac) = R15;
      R0 = I0;
      DM(0x200b90b0) = R0;
      R0 = I4;
      DM(0x200b90b4) = R0;
      R0 = DM(0x200b9000);
      R1 = 0x5041524b;
      COMP(R0, R1);
      IF EQ JUMP 0xbdc079;                 // -> wr_pa_ready.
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
      DM(0x200b9000) = R1;
.GLOBAL wr_pa_ready.;
wr_pa_ready.:
      R0 = DM(0x200b9010);
      R0 = R0 + 1;
      DM(0x200b9010) = R0;
      R0 = 0x2c0000;                   // R12 must be the frame source in L1 block 1, or nothing is done
      COMP(R12, R0);
      IF LT JUMP 0xbdc71d;                 // -> wr_pa_out.
      R0 = 0x2c2000;
      COMP(R12, R0);
      IF GE JUMP 0xbdc71d;                 // -> wr_pa_out.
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
      // voice 0
      R0 = 0x1;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc113;                 // -> wr_pa_0_clear.
      R2 = DM(37, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc113;                 // -> wr_pa_0_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc104;                 // -> wr_pa_0_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc116;                 // -> wr_pa_0_zero.
      R2 = DM(0x25566c);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc116;                 // -> wr_pa_0_zero.
      R2 = DM(0x254a60);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_0_peak.;
wr_pa_0_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc116;                 // -> wr_pa_0_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc0e5;                 // -> wr_pa_0_peak.
      R2 = DM(0x200b9040);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9040) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc11b;                 // -> wr_pa_0_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_0_write.;
wr_pa_0_write.:
      R11 = R11 + 1;
      R2 = DM(37, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(37, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc11b;                 // -> wr_pa_0_next.
.GLOBAL wr_pa_0_clear.;
wr_pa_0_clear.:
      R5 = 0xfffffffe;
      R13 = R13 AND R5;
.GLOBAL wr_pa_0_zero.;
wr_pa_0_zero.:
      R2 = 0x0;
      DM(0x200b9040) = R2;
.GLOBAL wr_pa_0_next.;
wr_pa_0_next.:
      // voice 1
      R0 = 0x2;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc179;                 // -> wr_pa_1_clear.
      R2 = DM(37, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc179;                 // -> wr_pa_1_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc169;                 // -> wr_pa_1_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc17c;                 // -> wr_pa_1_zero.
      R2 = DM(0x2558a0);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc17c;                 // -> wr_pa_1_zero.
      R2 = DM(0x254a64);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_1_peak.;
wr_pa_1_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc17c;                 // -> wr_pa_1_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc14a;                 // -> wr_pa_1_peak.
      R2 = DM(0x200b9044);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9044) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc181;                 // -> wr_pa_1_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_1_write.;
wr_pa_1_write.:
      R11 = R11 + 1;
      R2 = DM(37, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(37, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc181;                 // -> wr_pa_1_next.
.GLOBAL wr_pa_1_clear.;
wr_pa_1_clear.:
      R5 = 0xfffffffd;
      R13 = R13 AND R5;
.GLOBAL wr_pa_1_zero.;
wr_pa_1_zero.:
      R2 = 0x0;
      DM(0x200b9044) = R2;
.GLOBAL wr_pa_1_next.;
wr_pa_1_next.:
      // voice 2
      R0 = 0x4;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc1df;                 // -> wr_pa_2_clear.
      R2 = DM(38, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc1df;                 // -> wr_pa_2_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc1d0;                 // -> wr_pa_2_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc1e2;                 // -> wr_pa_2_zero.
      R2 = DM(0x255ad4);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc1e2;                 // -> wr_pa_2_zero.
      R2 = DM(0x254a68);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_2_peak.;
wr_pa_2_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc1e2;                 // -> wr_pa_2_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc1b1;                 // -> wr_pa_2_peak.
      R2 = DM(0x200b9048);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9048) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc1e7;                 // -> wr_pa_2_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_2_write.;
wr_pa_2_write.:
      R11 = R11 + 1;
      R2 = DM(38, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(38, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc1e7;                 // -> wr_pa_2_next.
.GLOBAL wr_pa_2_clear.;
wr_pa_2_clear.:
      R5 = 0xfffffffb;
      R13 = R13 AND R5;
.GLOBAL wr_pa_2_zero.;
wr_pa_2_zero.:
      R2 = 0x0;
      DM(0x200b9048) = R2;
.GLOBAL wr_pa_2_next.;
wr_pa_2_next.:
      // voice 3
      R0 = 0x8;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc245;                 // -> wr_pa_3_clear.
      R2 = DM(38, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc245;                 // -> wr_pa_3_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc235;                 // -> wr_pa_3_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc248;                 // -> wr_pa_3_zero.
      R2 = DM(0x255d08);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc248;                 // -> wr_pa_3_zero.
      R2 = DM(0x254a6c);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_3_peak.;
wr_pa_3_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc248;                 // -> wr_pa_3_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc216;                 // -> wr_pa_3_peak.
      R2 = DM(0x200b904c);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b904c) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc24d;                 // -> wr_pa_3_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_3_write.;
wr_pa_3_write.:
      R11 = R11 + 1;
      R2 = DM(38, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(38, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc24d;                 // -> wr_pa_3_next.
.GLOBAL wr_pa_3_clear.;
wr_pa_3_clear.:
      R5 = 0xfffffff7;
      R13 = R13 AND R5;
.GLOBAL wr_pa_3_zero.;
wr_pa_3_zero.:
      R2 = 0x0;
      DM(0x200b904c) = R2;
.GLOBAL wr_pa_3_next.;
wr_pa_3_next.:
      // voice 4
      R0 = 0x10;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc2ab;                 // -> wr_pa_4_clear.
      R2 = DM(39, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc2ab;                 // -> wr_pa_4_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc29c;                 // -> wr_pa_4_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc2ae;                 // -> wr_pa_4_zero.
      R2 = DM(0x255f3c);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc2ae;                 // -> wr_pa_4_zero.
      R2 = DM(0x254a70);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_4_peak.;
wr_pa_4_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc2ae;                 // -> wr_pa_4_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc27d;                 // -> wr_pa_4_peak.
      R2 = DM(0x200b9050);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9050) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc2b3;                 // -> wr_pa_4_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_4_write.;
wr_pa_4_write.:
      R11 = R11 + 1;
      R2 = DM(39, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(39, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc2b3;                 // -> wr_pa_4_next.
.GLOBAL wr_pa_4_clear.;
wr_pa_4_clear.:
      R5 = 0xffffffef;
      R13 = R13 AND R5;
.GLOBAL wr_pa_4_zero.;
wr_pa_4_zero.:
      R2 = 0x0;
      DM(0x200b9050) = R2;
.GLOBAL wr_pa_4_next.;
wr_pa_4_next.:
      // voice 5
      R0 = 0x20;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc311;                 // -> wr_pa_5_clear.
      R2 = DM(39, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc311;                 // -> wr_pa_5_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc301;                 // -> wr_pa_5_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc314;                 // -> wr_pa_5_zero.
      R2 = DM(0x256170);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc314;                 // -> wr_pa_5_zero.
      R2 = DM(0x254a74);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_5_peak.;
wr_pa_5_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc314;                 // -> wr_pa_5_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc2e2;                 // -> wr_pa_5_peak.
      R2 = DM(0x200b9054);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9054) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc319;                 // -> wr_pa_5_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_5_write.;
wr_pa_5_write.:
      R11 = R11 + 1;
      R2 = DM(39, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(39, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc319;                 // -> wr_pa_5_next.
.GLOBAL wr_pa_5_clear.;
wr_pa_5_clear.:
      R5 = 0xffffffdf;
      R13 = R13 AND R5;
.GLOBAL wr_pa_5_zero.;
wr_pa_5_zero.:
      R2 = 0x0;
      DM(0x200b9054) = R2;
.GLOBAL wr_pa_5_next.;
wr_pa_5_next.:
      // voice 6
      R0 = 0x40;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc377;                 // -> wr_pa_6_clear.
      R2 = DM(40, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc377;                 // -> wr_pa_6_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc368;                 // -> wr_pa_6_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc37a;                 // -> wr_pa_6_zero.
      R2 = DM(0x2563a4);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc37a;                 // -> wr_pa_6_zero.
      R2 = DM(0x254a78);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_6_peak.;
wr_pa_6_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc37a;                 // -> wr_pa_6_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc349;                 // -> wr_pa_6_peak.
      R2 = DM(0x200b9058);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9058) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc37f;                 // -> wr_pa_6_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_6_write.;
wr_pa_6_write.:
      R11 = R11 + 1;
      R2 = DM(40, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(40, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc37f;                 // -> wr_pa_6_next.
.GLOBAL wr_pa_6_clear.;
wr_pa_6_clear.:
      R5 = 0xffffffbf;
      R13 = R13 AND R5;
.GLOBAL wr_pa_6_zero.;
wr_pa_6_zero.:
      R2 = 0x0;
      DM(0x200b9058) = R2;
.GLOBAL wr_pa_6_next.;
wr_pa_6_next.:
      // voice 7
      R0 = 0x80;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc3dd;                 // -> wr_pa_7_clear.
      R2 = DM(40, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc3dd;                 // -> wr_pa_7_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc3cd;                 // -> wr_pa_7_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc3e0;                 // -> wr_pa_7_zero.
      R2 = DM(0x2565d8);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc3e0;                 // -> wr_pa_7_zero.
      R2 = DM(0x254a7c);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_7_peak.;
wr_pa_7_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc3e0;                 // -> wr_pa_7_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc3ae;                 // -> wr_pa_7_peak.
      R2 = DM(0x200b905c);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b905c) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc3e5;                 // -> wr_pa_7_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_7_write.;
wr_pa_7_write.:
      R11 = R11 + 1;
      R2 = DM(40, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(40, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc3e5;                 // -> wr_pa_7_next.
.GLOBAL wr_pa_7_clear.;
wr_pa_7_clear.:
      R5 = 0xffffff7f;
      R13 = R13 AND R5;
.GLOBAL wr_pa_7_zero.;
wr_pa_7_zero.:
      R2 = 0x0;
      DM(0x200b905c) = R2;
.GLOBAL wr_pa_7_next.;
wr_pa_7_next.:
      // voice 8
      R0 = 0x100;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc443;                 // -> wr_pa_8_clear.
      R2 = DM(41, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc443;                 // -> wr_pa_8_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc434;                 // -> wr_pa_8_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc446;                 // -> wr_pa_8_zero.
      R2 = DM(0x25680c);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc446;                 // -> wr_pa_8_zero.
      R2 = DM(0x254a80);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_8_peak.;
wr_pa_8_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc446;                 // -> wr_pa_8_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc415;                 // -> wr_pa_8_peak.
      R2 = DM(0x200b9060);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9060) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc44b;                 // -> wr_pa_8_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_8_write.;
wr_pa_8_write.:
      R11 = R11 + 1;
      R2 = DM(41, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(41, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc44b;                 // -> wr_pa_8_next.
.GLOBAL wr_pa_8_clear.;
wr_pa_8_clear.:
      R5 = 0xfffffeff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_8_zero.;
wr_pa_8_zero.:
      R2 = 0x0;
      DM(0x200b9060) = R2;
.GLOBAL wr_pa_8_next.;
wr_pa_8_next.:
      // voice 9
      R0 = 0x200;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc4a9;                 // -> wr_pa_9_clear.
      R2 = DM(41, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc4a9;                 // -> wr_pa_9_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc499;                 // -> wr_pa_9_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc4ac;                 // -> wr_pa_9_zero.
      R2 = DM(0x256a40);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc4ac;                 // -> wr_pa_9_zero.
      R2 = DM(0x254a84);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_9_peak.;
wr_pa_9_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc4ac;                 // -> wr_pa_9_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc47a;                 // -> wr_pa_9_peak.
      R2 = DM(0x200b9064);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9064) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc4b1;                 // -> wr_pa_9_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_9_write.;
wr_pa_9_write.:
      R11 = R11 + 1;
      R2 = DM(41, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(41, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc4b1;                 // -> wr_pa_9_next.
.GLOBAL wr_pa_9_clear.;
wr_pa_9_clear.:
      R5 = 0xfffffdff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_9_zero.;
wr_pa_9_zero.:
      R2 = 0x0;
      DM(0x200b9064) = R2;
.GLOBAL wr_pa_9_next.;
wr_pa_9_next.:
      // voice 10
      R0 = 0x400;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc50f;                 // -> wr_pa_10_clear.
      R2 = DM(42, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc50f;                 // -> wr_pa_10_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc500;                 // -> wr_pa_10_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc512;                 // -> wr_pa_10_zero.
      R2 = DM(0x256c74);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc512;                 // -> wr_pa_10_zero.
      R2 = DM(0x254a88);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_10_peak.;
wr_pa_10_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc512;                 // -> wr_pa_10_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc4e1;                 // -> wr_pa_10_peak.
      R2 = DM(0x200b9068);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9068) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc517;                 // -> wr_pa_10_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_10_write.;
wr_pa_10_write.:
      R11 = R11 + 1;
      R2 = DM(42, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(42, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc517;                 // -> wr_pa_10_next.
.GLOBAL wr_pa_10_clear.;
wr_pa_10_clear.:
      R5 = 0xfffffbff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_10_zero.;
wr_pa_10_zero.:
      R2 = 0x0;
      DM(0x200b9068) = R2;
.GLOBAL wr_pa_10_next.;
wr_pa_10_next.:
      // voice 11
      R0 = 0x800;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc575;                 // -> wr_pa_11_clear.
      R2 = DM(42, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc575;                 // -> wr_pa_11_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc565;                 // -> wr_pa_11_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc578;                 // -> wr_pa_11_zero.
      R2 = DM(0x256ea8);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc578;                 // -> wr_pa_11_zero.
      R2 = DM(0x254a8c);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_11_peak.;
wr_pa_11_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc578;                 // -> wr_pa_11_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc546;                 // -> wr_pa_11_peak.
      R2 = DM(0x200b906c);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b906c) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc57d;                 // -> wr_pa_11_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_11_write.;
wr_pa_11_write.:
      R11 = R11 + 1;
      R2 = DM(42, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(42, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc57d;                 // -> wr_pa_11_next.
.GLOBAL wr_pa_11_clear.;
wr_pa_11_clear.:
      R5 = 0xfffff7ff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_11_zero.;
wr_pa_11_zero.:
      R2 = 0x0;
      DM(0x200b906c) = R2;
.GLOBAL wr_pa_11_next.;
wr_pa_11_next.:
      // voice 12
      R0 = 0x1000;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc5db;                 // -> wr_pa_12_clear.
      R2 = DM(43, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc5db;                 // -> wr_pa_12_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc5cc;                 // -> wr_pa_12_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc5de;                 // -> wr_pa_12_zero.
      R2 = DM(0x2570dc);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc5de;                 // -> wr_pa_12_zero.
      R2 = DM(0x254a90);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_12_peak.;
wr_pa_12_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc5de;                 // -> wr_pa_12_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc5ad;                 // -> wr_pa_12_peak.
      R2 = DM(0x200b9070);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9070) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc5e3;                 // -> wr_pa_12_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_12_write.;
wr_pa_12_write.:
      R11 = R11 + 1;
      R2 = DM(43, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(43, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc5e3;                 // -> wr_pa_12_next.
.GLOBAL wr_pa_12_clear.;
wr_pa_12_clear.:
      R5 = 0xffffefff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_12_zero.;
wr_pa_12_zero.:
      R2 = 0x0;
      DM(0x200b9070) = R2;
.GLOBAL wr_pa_12_next.;
wr_pa_12_next.:
      // voice 13
      R0 = 0x2000;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc641;                 // -> wr_pa_13_clear.
      R2 = DM(43, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc641;                 // -> wr_pa_13_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc631;                 // -> wr_pa_13_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc644;                 // -> wr_pa_13_zero.
      R2 = DM(0x257310);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc644;                 // -> wr_pa_13_zero.
      R2 = DM(0x254a94);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_13_peak.;
wr_pa_13_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc644;                 // -> wr_pa_13_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc612;                 // -> wr_pa_13_peak.
      R2 = DM(0x200b9074);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9074) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc649;                 // -> wr_pa_13_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_13_write.;
wr_pa_13_write.:
      R11 = R11 + 1;
      R2 = DM(43, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(43, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc649;                 // -> wr_pa_13_next.
.GLOBAL wr_pa_13_clear.;
wr_pa_13_clear.:
      R5 = 0xffffdfff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_13_zero.;
wr_pa_13_zero.:
      R2 = 0x0;
      DM(0x200b9074) = R2;
.GLOBAL wr_pa_13_next.;
wr_pa_13_next.:
      // voice 14
      R0 = 0x4000;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc6a7;                 // -> wr_pa_14_clear.
      R2 = DM(44, I0);               // its frame machine word
      R3 = 0xffff;
      R2 = R2 AND R3;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc6a7;                 // -> wr_pa_14_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc698;                 // -> wr_pa_14_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc6aa;                 // -> wr_pa_14_zero.
      R2 = DM(0x257544);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc6aa;                 // -> wr_pa_14_zero.
      R2 = DM(0x254a98);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_14_peak.;
wr_pa_14_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc6aa;                 // -> wr_pa_14_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc679;                 // -> wr_pa_14_peak.
      R2 = DM(0x200b9078);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b9078) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc6af;                 // -> wr_pa_14_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_14_write.;
wr_pa_14_write.:
      R11 = R11 + 1;
      R2 = DM(44, I0);
      R5 = 0xffff0000;
      R2 = R2 AND R5;
      R5 = 0x4;
      R2 = R2 OR R5;
      DM(44, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc6af;                 // -> wr_pa_14_next.
.GLOBAL wr_pa_14_clear.;
wr_pa_14_clear.:
      R5 = 0xffffbfff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_14_zero.;
wr_pa_14_zero.:
      R2 = 0x0;
      DM(0x200b9078) = R2;
.GLOBAL wr_pa_14_next.;
wr_pa_14_next.:
      // voice 15
      R0 = 0x8000;
      R1 = R15 AND R0;
      IF NE JUMP 0xbdc70e;                 // -> wr_pa_15_clear.
      R2 = DM(44, I0);               // its frame machine word
      R2 = LSHIFT R2 BY -16;
      R3 = 0x3;
      COMP(R2, R3);
      IF GT JUMP 0xbdc70e;                 // -> wr_pa_15_clear.
      R1 = R13 AND R0;
      IF NE JUMP 0xbdc6fe;                 // -> wr_pa_15_write.
      R1 = R14 AND R0;
      IF NE JUMP 0xbdc712;                 // -> wr_pa_15_zero.
      R2 = DM(0x257778);   // what rendered last block
      COMP(R2, R3);
      IF GT JUMP 0xbdc712;                 // -> wr_pa_15_zero.
      R2 = DM(0x254a9c);
      I4 = R2;
      R5 = 0x0;                        // 0.0
      R2 = 0x37800000;                 // 2^-16
      R10 = 0x20;
.GLOBAL wr_pa_15_peak.;
wr_pa_15_peak.:
      R6 = DM(I4, M6);
      F7 = F5 - F6;
      F6 = MAX(F6, F7);                // |x|
      COMP(F6, F2);
      IF GE JUMP 0xbdc712;                 // -> wr_pa_15_zero.
      R10 = R10 - 1;
      IF NE JUMP 0xbdc6df;                 // -> wr_pa_15_peak.
      R2 = DM(0x200b907c);
      R2 = R2 + 1;
      R5 = 0xff;
      R2 = MIN(R2, R5);
      DM(0x200b907c) = R2;
      R5 = 0x8;
      COMP(R2, R5);
      IF LT JUMP 0xbdc717;                 // -> wr_pa_15_next.
      R13 = R13 OR R0;                 // parked from this block
.GLOBAL wr_pa_15_write.;
wr_pa_15_write.:
      R11 = R11 + 1;
      R2 = DM(44, I0);
      R5 = 0xffff;
      R2 = R2 AND R5;
      R5 = 0x40000;
      R2 = R2 OR R5;
      DM(44, I0) = R2;               // MIDI for the unpack
      JUMP 0xbdc717;                 // -> wr_pa_15_next.
.GLOBAL wr_pa_15_clear.;
wr_pa_15_clear.:
      R5 = 0xffff7fff;
      R13 = R13 AND R5;
.GLOBAL wr_pa_15_zero.;
wr_pa_15_zero.:
      R2 = 0x0;
      DM(0x200b907c) = R2;
.GLOBAL wr_pa_15_next.;
wr_pa_15_next.:
      DM(0x200b9008) = R13;
      DM(0x200b900c) = R11;
.GLOBAL wr_pa_out.;
wr_pa_out.:
      R0 = DM(0x200b90b0);
      I0 = R0;
      R0 = DM(0x200b90b4);
      I4 = R0;
      R0 = DM(0x200b9080);
      R1 = DM(0x200b9084);
      R2 = DM(0x200b9088);
      R3 = DM(0x200b908c);
      R5 = DM(0x200b9090);
      R6 = DM(0x200b9094);
      R7 = DM(0x200b9098);
      R10 = DM(0x200b909c);
      R11 = DM(0x200b90a0);
      R13 = DM(0x200b90a4);
      R14 = DM(0x200b90a8);
      R15 = DM(0x200b90ac);
      R4 = 0x268438;                   // the load entry_mark's JUMP displaced
      JUMP 0x1c9fbc;                   // back to the call
.wr_park..end:
