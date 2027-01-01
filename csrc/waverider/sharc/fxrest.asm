// fxrest.asm -- a silent send effect rests (written by scripts/gen_fxrest_asm.py).
//
// Our own code, assembled with selache's `selas` (GPL-3.0, used as a tool and never linked in).
//
//
// Stock runs its three send effects (chorus, delay, reverb: the reverb's core is our plate) on every frame, whether or not
// anything is sent to them: about 170,000 of a frame's 666,667 cycles on the runner's clock. The engine's three calls of them
// (in sw 0x1c1738) come here instead. An effect rests once its input and its output have both been under QUIET for longer than
// its longest line, so nothing it could still play is left in it; at rest its output is zeros and it is not run. An input at
// QUIET or over wakes it in that same block, before it is called, so no note's send is late or cut. A changed setting (or
// tempo) makes a resting effect run three quarters of that long again, so stock's own smoothing of the setting ends in silence.
//
// It also measures what each effect costs (EMUCLK from its call to the next effect's call; the reverb's to the plate's end), for
// the guard: dnfw.perc.guard.fx_expect holds that much time back for every effect that runs or that a send could wake.
//
// Entered by CJUMP as the effects are (its two pushes in stock's delay slots), so R4, R8 and R12 are the arguments and the C
// runtime's scratch registers (R0-R2, R4, R8, R12, I4) are free; I0 is saved. M6 is 1. An effect that runs is jumped to with
// everything as stock left it, and returns to stock's caller itself.
//
// PLACEMENT IS FIXED: this code loads at PM sw 0xbdc980 (L2 0x200b9300).

.SECTION/PM seg_pmco;

.GLOBAL wr_fxrest.;
wr_fxrest.:
      // the plate's end (plate.asm jumps here, stock's scratch registers free): the reverb's time and output
      R0 = 0x0;
      DM(0x200b9710) = R0;
      JUMP 0xbdc9b5;                 // -> wr_fx_close.
.GLOBAL wr_fx_chorus.;
wr_fx_chorus.:
      DM(0x200b9700) = R4;
      DM(0x200b9704) = R8;
      DM(0x200b9708) = R12;
      R0 = 0x200b9740;            // the chorus's record
      JUMP 0xbdc9b2;                 // -> wr_fx_common.
.GLOBAL wr_fx_delay.;
wr_fx_delay.:
      DM(0x200b9700) = R4;
      DM(0x200b9704) = R8;
      DM(0x200b9708) = R12;
      R0 = 0x200b9780;            // the delay's record
      JUMP 0xbdc9b2;                 // -> wr_fx_common.
.GLOBAL wr_fx_reverb.;
wr_fx_reverb.:
      DM(0x200b9700) = R4;
      DM(0x200b9704) = R8;
      DM(0x200b9708) = R12;
      R0 = 0x200b97c0;            // the reverb's record
.GLOBAL wr_fx_common.;
wr_fx_common.:
      DM(0x200b9710) = R0;
.GLOBAL wr_fx_close.;
wr_fx_close.:
      R0 = I0;
      DM(0x200b970c) = R0;
      // the effect that ran before this one: what it took, and whether it was silent
      R0 = DM(0x200b9714);
      R0 = PASS R0;
      IF EQ JUMP 0xbdca03;                 // -> wr_fx_open.
      I4 = R0;
      R0 = 0x0;
      DM(0x200b9714) = R0;
      R4 = EMUCLK;
      R0 = DM(0x200b9718);
      R4 = R4 - R0;
      R0 = DM(0x200b971c);
      R0 = R0 + R4;
      DM(0x200b971c) = R0;             // this frame's, for the guard
      R0 = DM(1, I4);
      R1 = LSHIFT R0 BY -12;
      R0 = R0 - R1;                    // its highest, eased by 1/4096 a block it runs
      R0 = MAX(R0, R4);
      DM(1, I4) = R0;
      R0 = DM(7, I4);
      I0 = R0;
      R0 = 0x0;                        // 0.0
      R1 = 0x33000000;                 // 2^-25
      R12 = 0x40;
.GLOBAL wr_fx_oscan.;
wr_fx_oscan.:
      R4 = DM(I0, M6);
      F8 = F0 - F4;
      F4 = MAX(F4, F8);                // |x|
      COMP(F4, F1);
      IF GE JUMP 0xbdc9ff;                 // -> wr_fx_oloud.
      R12 = R12 - 1;
      IF NE JUMP 0xbdc9ea;                 // -> wr_fx_oscan.
      R0 = DM(0, I4);
      R0 = R0 + 1;                     // one more silent block
      DM(0, I4) = R0;
      JUMP 0xbdca03;                 // -> wr_fx_open.
.GLOBAL wr_fx_oloud.;
wr_fx_oloud.:
      R0 = 0x0;
      DM(0, I4) = R0;
.GLOBAL wr_fx_open.;
wr_fx_open.:
      R0 = DM(0x200b9710);
      R0 = PASS R0;
      IF EQ JUMP 0xbdcaec;                 // -> wr_fx_plate_back.
      // this one: its input
      I4 = R0;
      R0 = DM(3, I4);
      I0 = R0;
      R0 = 0x0;                        // 0.0
      R1 = 0x33000000;                 // 2^-25
      R12 = 0x40;
.GLOBAL wr_fx_iscan.;
wr_fx_iscan.:
      R4 = DM(I0, M6);
      F8 = F0 - F4;
      F4 = MAX(F4, F8);                // |x|
      COMP(F4, F1);
      IF GE JUMP 0xbdca85;                 // -> wr_fx_iloud.
      R12 = R12 - 1;
      IF NE JUMP 0xbdca17;                 // -> wr_fx_iscan.
      // its settings against the last block's (a record's words from R_SET on), then the tempo
      R0 = DM(0x200b9704);
      I0 = R0;
      R12 = DM(5, I4);
      R1 = DM(0x257e80);
      R2 = DM(6, I4);
      R2 = R1 - R2;
      R2 = ABS R2;
      R2 = LSHIFT R2 BY -13;              // under 2^-10 of it: a followed clock's wander, against the last that counted
      IF SZ JUMP 0xbdca3c;                 // -> wr_fx_tempo.
      DM(6, I4) = R1;
.GLOBAL wr_fx_tempo.;
wr_fx_tempo.:
      R0 = I4;                         // the record
      R1 = 0x20;
      R0 = R0 + R1;
      I4 = R0;
.GLOBAL wr_fx_set.;
wr_fx_set.:
      R0 = DM(I0, M6);
      R1 = DM(0, I4);
      DM(I4, M6) = R0;
      R1 = R0 XOR R1;
      R2 = R2 OR R1;
      R12 = R12 - 1;
      IF NE JUMP 0xbdca43;                 // -> wr_fx_set.
      R0 = DM(0x200b9710);
      I4 = R0;
      R1 = DM(0, I4);
      R12 = DM(2, I4);
      R2 = PASS R2;
      IF EQ JUMP 0xbdca69;                 // -> wr_fx_same.
      R0 = LSHIFT R12 BY -2;
      R0 = MIN(R1, R0);                // a setting moved: three quarters of its rest's wait again
      DM(0, I4) = R0;
      COMP(R1, R12);                   // audit trial AL (F68): one at rest rests this block too, so the guard,
      IF LT JUMP 0xbdcac2;                 // -> wr_fx_run.
      JUMP 0xbdca6d;                 // -> wr_fx_rest.
.GLOBAL wr_fx_same.;
wr_fx_same.:
      COMP(R1, R12);
      IF LT JUMP 0xbdcac2;                 // -> wr_fx_run.
.GLOBAL wr_fx_rest.;
wr_fx_rest.:
      // at rest: 64 zeros out, and back to stock's caller
      R0 = DM(4, I4);
      I0 = R0;
      R0 = 0x0;
      R12 = 0x40;
.GLOBAL wr_fx_zero.;
wr_fx_zero.:
      DM(I0, M6) = R0;
      R12 = R12 - 1;
      IF NE JUMP 0xbdca75;                 // -> wr_fx_zero.
      R0 = DM(0x200b970c);
      I0 = R0;
      I12 = DM(M7, I6);
      JUMP (M14, I12) (DB);
      RFRAME;
      NOP;
.GLOBAL wr_fx_iloud.;
wr_fx_iloud.:
      R0 = 0x0;
      DM(0, I4) = R0;
      // v1.23 (auditor's F97): a sample that is no number (an exponent of all ones) would stay in the effect's own lines and
      // silence all three until power-off: such words (and any of 2^20 or more) are made 0 here, before the effect reads them (0 x NaN is NaN, so
      // they come in with every send at 0 too). The largest |bits| first, four a turn; the words one by one only if need be
      R0 = DM(3, I4);
      I0 = R0;
      R1 = 0x7fffffff;
      R2 = 0x0;
      R12 = 0x10;
.GLOBAL wr_fx_nscan.;
wr_fx_nscan.:
      R4 = DM(I0, M6);
      R4 = R4 AND R1;
      R2 = MAX(R2, R4);
      R4 = DM(I0, M6);
      R4 = R4 AND R1;
      R2 = MAX(R2, R4);
      R4 = DM(I0, M6);
      R4 = R4 AND R1;
      R2 = MAX(R2, R4);
      R4 = DM(I0, M6);
      R4 = R4 AND R1;
      R2 = MAX(R2, R4);
      R12 = R12 - 1;
      IF NE JUMP 0xbdca94;                 // -> wr_fx_nscan.
      // v1.23 (auditor's F100): 2^20 and up too: a finite 3e38 breaks the chorus eight blocks later. Sixteen tracks sum to about 130
      R8 = 0x49800000;
      COMP(R2, R8);
      IF LT JUMP 0xbdcac2;                 // -> wr_fx_run.
      I0 = R0;
      R0 = 0x0;
      R12 = 0x40;
.GLOBAL wr_fx_nfix.;
wr_fx_nfix.:
      R2 = DM(0, I0);
      R4 = R2 AND R1;
      COMP(R4, R8);
      IF GE R2 = R2 - R2;              // 0 (a conditional compute, as the guard's; `IF GE R2 = R0` assembles as an empty compute and a move)
      DM(I0, M6) = R2;
      R12 = R12 - 1;
      IF NE JUMP 0xbdcab5;                 // -> wr_fx_nfix.
.GLOBAL wr_fx_run.;
wr_fx_run.:
      R0 = DM(0x200b9710);
      DM(0x200b9714) = R0;
      R1 = DM(0x200b970c);
      I0 = R1;
      R4 = DM(0x200b9700);
      R8 = DM(0x200b9704);
      R12 = DM(0x200b9708);
      R1 = EMUCLK;
      DM(0x200b9718) = R1;
      R1 = 0x200b9740;
      COMP(R0, R1);
      IF EQ JUMP 0xb84d5c;             // stock's chorus
      R1 = 0x200b9780;
      COMP(R0, R1);
      IF EQ JUMP 0xb8482c;             // stock's delay
      JUMP 0xb836bc;             // stock's reverb
.GLOBAL wr_fx_plate_back.;
wr_fx_plate_back.:
      R0 = DM(0x200b970c);
      I0 = R0;
      JUMP 0xb83715;                    // the FX function, after the stock core's call
.wr_fxrest..end:
