// plate.asm -- the master plate reverb in the stock reverb core's place (docs/plate-reverb.md).
// GENERATED from the model src/dnfw/plate/live.py (Dattorro's plate on the SHARC's arithmetic) for this
// firmware's layout (dnfw.waverider.dsp PLATE_*): L1 words 0x2e6c00..0x2e6cc0, the short lines in L2 at
// 0x200abf80 (t9: moved from 0x20098400, the stereo R pass's room; the saves from 0x200aff00, by hand), the state and long lines in DDR at 0x82690000, the saved registers at 0x200aff80.
// Do not edit by hand: test/test_plate_program.py holds this program to the model bit for bit.

.SECTION/PM seg_pmco;

.GLOBAL wr_plt.;
wr_plt.:
      DM(0x200aff80) = R0;
      DM(0x200aff84) = R1;
      DM(0x200aff88) = R2;
      DM(0x200aff8c) = R3;
      DM(0x200aff90) = R4;
      DM(0x200aff94) = R5;
      DM(0x200aff98) = R6;
      DM(0x200aff9c) = R7;
      DM(0x200affa0) = R8;
      DM(0x200affa4) = R9;
      DM(0x200affa8) = R10;
      DM(0x200affac) = R11;
      DM(0x200affb0) = R12;
      DM(0x200affb4) = R13;
      DM(0x200affb8) = R14;
      DM(0x200affbc) = R15;
      DM(0x200affc0) = I0;
      DM(0x200affc4) = I1;
      DM(0x200affc8) = I2;
      DM(0x200affcc) = I3;
      DM(0x200affd0) = I4;
      DM(0x200affd4) = I5;
      DM(0x200affd8) = I12;
      DM(0x200affdc) = M0;
      DM(0x200affe0) = M1;
      DM(0x200affe4) = M2;
      DM(0x200affe8) = M3;
      DM(0x200affec) = M4;
      DM(0x200afff0) = ASTAT;
      R0 = 0x2e6a50;
      I5 = R0;                          // the scratch's base + WIN words
      R0 = DM(-0x7d970000);
      R1 = 0x4d564221;
      COMP(R0, R1);
      IF EQ JUMP 0xbd5885;                   // -> wr_plt_else_1.
      R0 = R0 - R0;                     // 0
      DM(-0x7d970000) = R0;
      DM(-0x7d96fffc) = R0;
      DM(-0x7d96fff8) = R0;
      DM(-0x7d96fff4) = R0;
      DM(-0x7d96fff0) = R0;
      DM(-0x7d96ffec) = R0;
      DM(-0x7d96ffe8) = R0;
      DM(-0x7d96ffe4) = R0;
      R0 = 0x4d564221;
      DM(-0x7d970000) = R0;
.GLOBAL wr_plt_else_1.;
wr_plt_else_1.:
      R0 = DM(-0x7d96fffc);
      R1 = 0x10800;
      COMP(R0, R1);
      IF GE JUMP 0xbd58e5;                   // -> wr_plt_else_2.
      R0 = DM(-0x7d96fffc);
      R0 = PASS R0;
      IF NE JUMP 0xbd58a5;                   // -> wr_plt_else_3.
      R9 = 0x200abf80;
      I4 = R9;
      R5 = R5 - R5;                     // 0
      R10 = 0x1000;
.GLOBAL wr_plt_loop_4.;
wr_plt_loop_4.:
      DM(I4, M6) = F5;
      R11 = 0x1;
      R10 = R10 - R11;
      IF NE JUMP 0xbd589e;                   // -> wr_plt_loop_4.
.GLOBAL wr_plt_else_3.;
wr_plt_else_3.:
      R9 = DM(-0x7d96fffc);
      R9 = LSHIFT R9 BY 2;
      R12 = -0x7d96ff00;
      R9 = R9 + R12;
      I4 = R9;
      R5 = R5 - R5;                     // 0
      R10 = 0x1000;
.GLOBAL wr_plt_loop_5.;
wr_plt_loop_5.:
      DM(I4, M6) = F5;
      R11 = 0x1;
      R10 = R10 - R11;
      IF NE JUMP 0xbd58b4;                   // -> wr_plt_loop_5.
      R9 = DM(-0x7d96fffc);
      R12 = 0x1000;
      R9 = R9 + R12;
      DM(-0x7d96fffc) = R9;
      R9 = -0x7ffa7808;
      I4 = R9;
      R5 = R5 - R5;                     // 0
      R10 = 0x20;
.GLOBAL wr_plt_loop_6.;
wr_plt_loop_6.:
      DM(I4, M6) = F5;
      R11 = 0x1;
      R10 = R10 - R11;
      IF NE JUMP 0xbd58cc;                   // -> wr_plt_loop_6.
      R9 = -0x7ffa7788;
      I4 = R9;
      R5 = R5 - R5;                     // 0
      R10 = 0x20;
.GLOBAL wr_plt_loop_7.;
wr_plt_loop_7.:
      DM(I4, M6) = F5;
      R11 = 0x1;
      R10 = R10 - R11;
      IF NE JUMP 0xbd58db;                   // -> wr_plt_loop_7.
      JUMP 0xbd5e41;                         // -> wr_plt_fi_8.
.GLOBAL wr_plt_else_2.;
wr_plt_else_2.:
      R10 = R10 - R10;                  // 0
      R12 = 0x25cea6;
      R0 = R12 + R10;
      R12 = 0x2;
      R1 = R0 AND R12;
      R12 = -0x4;
      R0 = R0 AND R12;
      I1 = R0;
      R4 = DM(0, I1);
      R1 = PASS R1;
      IF EQ JUMP 0xbd58fd;                   // -> wr_plt_else_9.
      R4 = LSHIFT R4 BY -16;
.GLOBAL wr_plt_else_9.;
wr_plt_else_9.:
      R12 = 0xffff;
      R4 = R4 AND R12;
      R12 = R12 - R12;                  // 0
      F4 = FLOAT R4 BY R12;
      DM(147, I5) = R4;
      R10 = R10 - R10;                  // 0
      R12 = 0x25cea8;
      R0 = R12 + R10;
      R12 = 0x2;
      R1 = R0 AND R12;
      R12 = -0x4;
      R0 = R0 AND R12;
      I1 = R0;
      R4 = DM(0, I1);
      R1 = PASS R1;
      IF EQ JUMP 0xbd591f;                   // -> wr_plt_else_10.
      R4 = LSHIFT R4 BY -16;
.GLOBAL wr_plt_else_10.;
wr_plt_else_10.:
      R12 = 0xffff;
      R4 = R4 AND R12;
      R12 = R12 - R12;                  // 0
      F4 = FLOAT R4 BY R12;
      DM(122, I5) = R4;
      R10 = R10 - R10;                  // 0
      R12 = 0x25ceaa;
      R0 = R12 + R10;
      R12 = 0x2;
      R1 = R0 AND R12;
      R12 = -0x4;
      R0 = R0 AND R12;
      I1 = R0;
      R4 = DM(0, I1);
      R1 = PASS R1;
      IF EQ JUMP 0xbd5941;                   // -> wr_plt_else_11.
      R4 = LSHIFT R4 BY -16;
.GLOBAL wr_plt_else_11.;
wr_plt_else_11.:
      R12 = 0xffff;
      R4 = R4 AND R12;
      R12 = R12 - R12;                  // 0
      F4 = FLOAT R4 BY R12;
      DM(125, I5) = R4;
      R10 = R10 - R10;                  // 0
      R12 = 0x25ceac;
      R0 = R12 + R10;
      R12 = 0x2;
      R1 = R0 AND R12;
      R12 = -0x4;
      R0 = R0 AND R12;
      I1 = R0;
      R4 = DM(0, I1);
      R1 = PASS R1;
      IF EQ JUMP 0xbd5963;                   // -> wr_plt_else_12.
      R4 = LSHIFT R4 BY -16;
.GLOBAL wr_plt_else_12.;
wr_plt_else_12.:
      R12 = 0xffff;
      R4 = R4 AND R12;
      R12 = R12 - R12;                  // 0
      F4 = FLOAT R4 BY R12;
      DM(129, I5) = R4;
      R0 = DM(147, I5);
      R1 = 0x38010204;                  // 3.075787390116602e-05
      F0 = F0 * F1;
      DM(143, I5) = R0;
      R0 = DM(122, I5);
      F0 = F0 * F1;
      DM(116, I5) = R0;
      R0 = DM(125, I5);
      F0 = F0 * F1;
      DM(123, I5) = R0;
      R0 = DM(129, I5);
      F0 = F0 * F1;
      DM(126, I5) = R0;
      R0 = 0x3f800000;                  // 1.0
      R1 = DM(116, I5);
      F0 = F0 - F1;
      DM(149, I5) = R0;
      R1 = DM(149, I5);
      F0 = F0 * F1;
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 - F0;
      R1 = 0x3f5eb852;                  // 0.8700000047683716
      F0 = F1 * F0;
      R1 = 0x3dcccccd;                  // 0.10000000149011612
      F0 = F1 + F0;
      R1 = 0x3f7851ec;                  // 0.9700000286102295
      F0 = MIN(F0, F1);
      DM(128, I5) = R0;
      R0 = DM(143, I5);
      R1 = 0x46610001;                  // 14400.0009765625
      F0 = F0 * F1;
      R0 = TRUNC F0;
      DM(146, I5) = R0;
      R0 = DM(128, I5);
      R1 = 0x3e19999a;                  // 0.15000000596046448
      F0 = F0 + F1;
      R1 = 0x3e800000;                  // 0.25
      F0 = MAX(F0, F1);
      R1 = 0x3f000000;                  // 0.5
      F0 = MIN(F0, F1);
      DM(127, I5) = R0;
      R0 = DM(123, I5);
      R1 = 0x40a80000;                  // 5.25
      F0 = F0 * F1;
      I12 = 0xbd59dd;                        // return address - 1: wr_plt_ret_13. - 1
      JUMP 0xbd5e9b;                         // -> wr_plt_sub_o_exp2.
.GLOBAL wr_plt_ret_13.;
wr_plt_ret_13.:
      R1 = 0x43fa0000;                  // 500.0
      F0 = F1 * F0;
      R1 = 0x46a8c000;                  // 21600.0
      F0 = MIN(F0, F1);
      R1 = 0x3909421f;                  // 0.00013089970161672682
      F0 = F1 * F0;
      R1 = R1 - R1;                     // 0.0
      F0 = F1 - F0;
      R1 = 0x3fb8aa3b;                  // 1.4426950216293335
      F0 = F0 * F1;
      I12 = 0xbd59f9;                        // return address - 1: wr_plt_ret_14. - 1
      JUMP 0xbd5e9b;                         // -> wr_plt_sub_o_exp2.
.GLOBAL wr_plt_ret_14.;
wr_plt_ret_14.:
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 - F0;
      DM(113, I5) = R0;
      R0 = DM(-0x7d96fff4);
      DM(144, I5) = R0;
      R1 = 0x3a2ec33e;                  // 0.0006666666595265269
      F0 = F0 + F1;
      DM(145, I5) = R0;
      R1 = 0x3f800000;                  // 1.0
      COMP(F0, F1);
      IF LT JUMP 0xbd5a20;                   // -> wr_plt_else_15.
      R0 = DM(145, I5);
      R1 = 0x3f800000;                  // 1.0
      F0 = F0 - F1;
      DM(145, I5) = R0;
.GLOBAL wr_plt_else_15.;
wr_plt_else_15.:
      R0 = DM(144, I5);
      I12 = 0xbd5a28;                        // return address - 1: wr_plt_ret_16. - 1
      JUMP 0xbd5eeb;                         // -> wr_plt_sub_o_sint.
.GLOBAL wr_plt_ret_16.;
wr_plt_ret_16.:
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 + F0;
      R1 = 0x41ce71d6;                  // 25.805583953857422
      F0 = F1 * F0;
      DM(137, I5) = R0;
      R0 = DM(144, I5);
      R1 = 0x3e800000;                  // 0.25
      F0 = F0 + F1;
      I12 = 0xbd5a42;                        // return address - 1: wr_plt_ret_17. - 1
      JUMP 0xbd5eeb;                         // -> wr_plt_sub_o_sint.
.GLOBAL wr_plt_ret_17.;
wr_plt_ret_17.:
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 + F0;
      R1 = 0x41ce71d6;                  // 25.805583953857422
      F0 = F1 * F0;
      DM(138, I5) = R0;
      R0 = DM(145, I5);
      I12 = 0xbd5a58;                        // return address - 1: wr_plt_ret_18. - 1
      JUMP 0xbd5eeb;                         // -> wr_plt_sub_o_sint.
.GLOBAL wr_plt_ret_18.;
wr_plt_ret_18.:
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 + F0;
      R1 = 0x41ce71d6;                  // 25.805583953857422
      F0 = F1 * F0;
      R1 = DM(137, I5);
      F0 = F0 - F1;
      R1 = 0x3d000000;                  // 0.03125
      F0 = F0 * F1;
      DM(119, I5) = R0;
      R0 = DM(145, I5);
      R1 = 0x3e800000;                  // 0.25
      F0 = F0 + F1;
      I12 = 0xbd5a7a;                        // return address - 1: wr_plt_ret_19. - 1
      JUMP 0xbd5eeb;                         // -> wr_plt_sub_o_sint.
.GLOBAL wr_plt_ret_19.;
wr_plt_ret_19.:
      R1 = 0x3f800000;                  // 1.0
      F0 = F1 + F0;
      R1 = 0x41ce71d6;                  // 25.805583953857422
      F0 = F1 * F0;
      R1 = DM(138, I5);
      F0 = F0 - F1;
      R1 = 0x3d000000;                  // 0.03125
      F0 = F0 * F1;
      DM(120, I5) = R0;
      R0 = DM(-0x7d96fff8);
      DM(151, I5) = R0;
      R0 = -0x7ffa7888;
      DM(134, I5) = R0;
      R0 = -0x7ffa7808;
      DM(141, I5) = R0;
      R0 = -0x7ffa7788;
      DM(142, I5) = R0;
      R0 = DM(-0x7d96fff0);
      DM(132, I5) = R0;
      R0 = DM(-0x7d96ffec);
      DM(133, I5) = R0;
      R0 = DM(-0x7d96ffe8);
      DM(130, I5) = R0;
      R0 = DM(-0x7d96ffe4);
      DM(131, I5) = R0;
      R0 = 0x20;
      DM(114, I5) = R0;
.GLOBAL wr_plt_loop_20.;
wr_plt_loop_20.:
      R14 = DM(151, I5);
      R15 = LSHIFT R14 BY 2;
      R12 = DM(134, I5);
      I4 = R12;
      R0 = DM(0, I4);
      R12 = 0x7fffffff;
      R1 = R0 AND R12;
      R2 = 0x42800000;                  // 64.0
      COMP(F1, F2);
      IF GE JUMP 0xbd5ae1;                   // -> wr_plt_else_21.
      JUMP 0xbd5ae2;                         // -> wr_plt_fi_22.
.GLOBAL wr_plt_else_21.;
wr_plt_else_21.:
      R0 = R0 - R0;                     // 0.0
.GLOBAL wr_plt_fi_22.;
wr_plt_fi_22.:
      R13 = 0xffff;
      R9 = R15 AND R13;
      R12 = -0x7d93df00;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R0;
      R11 = DM(146, I5);
      R11 = PASS R11;
      IF LE JUMP 0xbd5b07;                   // -> wr_plt_else_23.
      R10 = LSHIFT R11 BY 2;
      R9 = R15 - R10;
      R13 = 0xffff;
      R9 = R9 AND R13;
      R12 = -0x7d93df00;
      R9 = R9 + R12;
      I1 = R9;
      R0 = DM(0, I1);
.GLOBAL wr_plt_else_23.;
wr_plt_else_23.:
      R6 = 0x3f400000;                  // 0.75
      R10 = 0x394;
      R9 = R15 - R10;
      R13 = 0x3ff;
      R9 = R9 AND R13;
      R12 = 0x200abf80;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R10 = 0x2b0;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = 0x200ac380;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R6 = 0x3f200000;                  // 0.625
      R10 = 0x98c;
      R9 = R15 - R10;
      R13 = 0xfff;
      R9 = R9 AND R13;
      R12 = 0x200ac780;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R10 = 0x6f8;
      R9 = R15 - R10;
      R13 = 0x7ff;
      R9 = R9 AND R13;
      R12 = 0x200ad780;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R4 = PASS R0;
      R10 = 0x43b;
      R12 = R12 - R12;                  // 0
      F5 = FLOAT R10 BY R12;
      R1 = DM(137, I5);
      F5 = F5 + F1;
      R1 = DM(128, I5);
      R2 = DM(131, I5);
      F1 = F1 * F2;
      F0 = F4 + F1;
      R7 = -0x40cccccd;                 // -0.699999988079071
      R11 = TRUNC F5;
      F6 = FLOAT R11 BY R12;
      F6 = F5 - F6;
      R10 = LSHIFT R11 BY 2;
      R9 = R15 - R10;
      R13 = 0x1fff;
      R9 = R9 AND R13;
      R12 = 0x200adf80;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      R10 = LSHIFT R11 BY 2;
      R9 = R15 - R10;
      R10 = 0x4;
      R9 = R9 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R2 = DM(0, I1);
      F2 = F2 - F1;
      F2 = F2 * F6;
      F1 = F1 + F2;
      F3 = F7 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F7 * F3;
      F0 = F1 + F3;
      R13 = 0x7fff;
      R9 = R15 AND R13;
      R12 = -0x7d96df00;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R0;
      R10 = 0x7038;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R0 = DM(0, I1);
      R1 = DM(132, I5);
      F2 = F0 - F1;
      R3 = DM(113, I5);
      F2 = F3 * F2;
      F1 = F1 + F2;
      DM(132, I5) = R1;
      F2 = F0 - F1;
      R3 = DM(126, I5);
      F2 = F3 * F2;
      F2 = F1 + F2;
      R3 = DM(128, I5);
      F0 = F2 * F3;
      R6 = DM(127, I5);
      R10 = 0x2d5c;
      R9 = R15 - R10;
      R13 = 0x3fff;
      R9 = R9 AND R13;
      R12 = -0x7d965f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R13 = 0x7fff;
      R9 = R15 AND R13;
      R12 = -0x7d961f00;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R0;
      R10 = 0x5dbc;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R0 = DM(0, I1);
      DM(139, I5) = R0;
      R10 = 0x5b8;
      R12 = R12 - R12;                  // 0
      F5 = FLOAT R10 BY R12;
      R1 = DM(138, I5);
      F5 = F5 + F1;
      R1 = DM(128, I5);
      R2 = DM(130, I5);
      F1 = F1 * F2;
      F0 = F4 + F1;
      R11 = TRUNC F5;
      F6 = FLOAT R11 BY R12;
      F6 = F5 - F6;
      R10 = LSHIFT R11 BY 2;
      R9 = R15 - R10;
      R13 = 0x1fff;
      R9 = R9 AND R13;
      R12 = -0x7d959f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      R10 = LSHIFT R11 BY 2;
      R9 = R15 - R10;
      R10 = 0x4;
      R9 = R9 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R2 = DM(0, I1);
      F2 = F2 - F1;
      F2 = F2 * F6;
      F1 = F1 + F2;
      F3 = F7 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F7 * F3;
      F0 = F1 + F3;
      R13 = 0x7fff;
      R9 = R15 AND R13;
      R12 = -0x7d957f00;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R0;
      R10 = 0x6a44;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R0 = DM(0, I1);
      R1 = DM(133, I5);
      F2 = F0 - F1;
      R3 = DM(113, I5);
      F2 = F3 * F2;
      F1 = F1 + F2;
      DM(133, I5) = R1;
      F2 = F0 - F1;
      R3 = DM(126, I5);
      F2 = F3 * F2;
      F2 = F1 + F2;
      R3 = DM(128, I5);
      F0 = F2 * F3;
      R6 = DM(127, I5);
      R10 = 0x42ec;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d94ff00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F3 = F6 * F1;
      F3 = F0 - F3;
      R9 = R15 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R3;
      F3 = F6 * F3;
      F0 = F1 + F3;
      R9 = R15 AND R13;
      R12 = -0x7d947f00;
      R9 = R9 + R12;
      I1 = R9;
      DM(0, I1) = R0;
      R10 = 0x4fb4;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R0 = DM(0, I1);
      DM(140, I5) = R0;
      R0 = DM(139, I5);
      DM(130, I5) = R0;
      R0 = DM(140, I5);
      DM(131, I5) = R0;
      R3 = 0x3f19999a;                  // 0.6000000238418579
      R2 = R2 - R2;                     // 0.0
      R10 = 0x6b4;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d957f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x4af0;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x3034;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d94ff00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x324c;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d947f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x3224;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d96df00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x4b4;
      R9 = R15 - R10;
      R13 = 0x3fff;
      R9 = R9 AND R13;
      R12 = -0x7d965f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x1adc;
      R9 = R15 - R10;
      R13 = 0x7fff;
      R9 = R9 AND R13;
      R12 = -0x7d961f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      F2 = F2 * F3;
      R12 = DM(141, I5);
      I4 = R12;
      DM(0, I4) = R2;
      R13 = DM(141, I5);
      R12 = 0x4;
      R13 = R12 + R13;
      DM(141, I5) = R13;
      R2 = R2 - R2;                     // 0.0
      R10 = 0x8e4;
      R9 = R15 - R10;
      R13 = 0x7fff;
      R9 = R9 AND R13;
      R12 = -0x7d96df00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x5b64;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x1ef0;
      R9 = R15 - R10;
      R13 = 0x3fff;
      R9 = R9 AND R13;
      R12 = -0x7d965f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x435c;
      R9 = R15 - R10;
      R13 = 0x7fff;
      R9 = R9 AND R13;
      R12 = -0x7d961f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 + F1;
      R10 = 0x3530;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d957f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x870;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d94ff00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      R10 = 0x30c;
      R9 = R15 - R10;
      R9 = R9 AND R13;
      R12 = -0x7d947f00;
      R9 = R9 + R12;
      I1 = R9;
      R1 = DM(0, I1);
      F2 = F2 - F1;
      F2 = F2 * F3;
      R12 = DM(142, I5);
      I4 = R12;
      DM(0, I4) = R2;
      R13 = DM(142, I5);
      R12 = 0x4;
      R13 = R12 + R13;
      DM(142, I5) = R13;
      R0 = DM(137, I5);
      R1 = DM(119, I5);
      F0 = F0 + F1;
      DM(137, I5) = R0;
      R0 = DM(138, I5);
      R1 = DM(120, I5);
      F0 = F0 + F1;
      DM(138, I5) = R0;
      R12 = 0x1;
      R9 = R14 + R12;
      R12 = 0xffffff;
      R9 = R9 AND R12;
      DM(151, I5) = R9;
      R13 = DM(134, I5);
      R12 = 0x4;
      R13 = R12 + R13;
      DM(134, I5) = R13;
      R0 = DM(114, I5);
      R12 = 0x1;
      R0 = R0 - R12;
      DM(114, I5) = R0;
      IF NE JUMP 0xbd5ac5;                   // -> wr_plt_loop_20.
      R0 = DM(132, I5);
      DM(-0x7d96fff0) = R0;
      R0 = DM(133, I5);
      DM(-0x7d96ffec) = R0;
      R0 = DM(130, I5);
      DM(-0x7d96ffe8) = R0;
      R0 = DM(131, I5);
      DM(-0x7d96ffe4) = R0;
      R0 = DM(145, I5);
      DM(-0x7d96fff4) = R0;
      R0 = DM(151, I5);
      DM(-0x7d96fff8) = R0;
.GLOBAL wr_plt_fi_8.;
wr_plt_fi_8.:
      R0 = DM(0x200aff80);
      R1 = DM(0x200aff84);
      R2 = DM(0x200aff88);
      R3 = DM(0x200aff8c);
      R4 = DM(0x200aff90);
      R5 = DM(0x200aff94);
      R6 = DM(0x200aff98);
      R7 = DM(0x200aff9c);
      R8 = DM(0x200affa0);
      R9 = DM(0x200affa4);
      R10 = DM(0x200affa8);
      R11 = DM(0x200affac);
      R12 = DM(0x200affb0);
      R13 = DM(0x200affb4);
      R14 = DM(0x200affb8);
      R15 = DM(0x200affbc);
      I0 = DM(0x200affc0);
      I1 = DM(0x200affc4);
      I2 = DM(0x200affc8);
      I3 = DM(0x200affcc);
      I4 = DM(0x200affd0);
      I5 = DM(0x200affd4);
      I12 = DM(0x200affd8);
      M0 = DM(0x200affdc);
      M1 = DM(0x200affe0);
      M2 = DM(0x200affe4);
      M3 = DM(0x200affe8);
      M4 = DM(0x200affec);
      ASTAT = DM(0x200afff0);
      JUMP 0xbdc980;                    // fxrest.asm (v1.17), which goes back to the FX function, after the stock core's call
.GLOBAL wr_plt_sub_o_exp2.;
wr_plt_sub_o_exp2.:
      F15 = PASS F0;
      R12 = -0x3d040000;                // -126.0
      COMP(F15, F12);
      IF GE JUMP 0xbd5ea8;                   // -> wr_plt_else_24.
      R15 = R15 - R15;                  // 0.0
      JUMP 0xbd5ee7;                         // -> wr_plt_fi_25.
.GLOBAL wr_plt_else_24.;
wr_plt_else_24.:
      R12 = 0x42fe0000;                 // 127.0
      F15 = MIN(F15, F12);
      R13 = TRUNC F15;
      R12 = R12 - R12;                  // 0
      F14 = FLOAT R13 BY R12;
      COMP(F15, F14);
      IF GE JUMP 0xbd5ebd;                   // -> wr_plt_else_26.
      R12 = 0x3f800000;                 // 1.0
      F14 = F14 - F12;
      R12 = 0x1;
      R13 = R13 - R12;
.GLOBAL wr_plt_else_26.;
wr_plt_else_26.:
      F15 = F15 - F14;
      R14 = 0x396566fb;                 // 0.00021877505059819669
      F14 = F14 * F15;
      R12 = 0x3aa25ea2;                 // 0.0012387821916490793
      F14 = F14 + F12;
      F14 = F14 * F15;
      R12 = 0x3c1eac13;                 // 0.009684580378234386
      F14 = F14 + F12;
      F14 = F14 * F15;
      R12 = 0x3d633f72;                 // 0.05548042804002762
      F14 = F14 + F12;
      F14 = F14 * F15;
      R12 = 0x3e75fefc;                 // 0.2402305006980896
      F14 = F14 + F12;
      F14 = F14 * F15;
      R12 = 0x3f317214;                 // 0.6931469440460205
      F14 = F14 + F12;
      F14 = F14 * F15;
      R12 = 0x3f800000;                 // 1.0
      F14 = F14 + F12;
      R12 = 0x7f;
      R13 = R13 + R12;
      R13 = LSHIFT R13 BY 23;
      F15 = F14 * F13;
.GLOBAL wr_plt_fi_25.;
wr_plt_fi_25.:
      F0 = PASS F15;
      JUMP (M14, I12);
.GLOBAL wr_plt_sub_o_sint.;
wr_plt_sub_o_sint.:
      F15 = PASS F0;
      R12 = 0x3f000000;                 // 0.5
      F14 = F15 + F12;
      R12 = TRUNC F14;
      R13 = R13 - R13;                  // 0
      F13 = FLOAT R12 BY R13;
      COMP(F14, F13);
      IF GE JUMP 0xbd5eff;                   // -> wr_plt_else_27.
      R12 = 0x3f800000;                 // 1.0
      F13 = F13 - F12;
.GLOBAL wr_plt_else_27.;
wr_plt_else_27.:
      F15 = F15 - F13;
      R12 = 0x3e800000;                 // 0.25
      COMP(F15, F12);
      IF LE JUMP 0xbd5f0f;                   // -> wr_plt_else_28.
      R12 = 0x3f000000;                 // 0.5
      F15 = F12 - F15;
      JUMP 0xbd5f1b;                         // -> wr_plt_fi_29.
.GLOBAL wr_plt_else_28.;
wr_plt_else_28.:
      R12 = -0x41800000;                // -0.25
      COMP(F15, F12);
      IF GE JUMP 0xbd5f1b;                   // -> wr_plt_else_30.
      R12 = -0x41000000;                // -0.5
      F15 = F12 - F15;
.GLOBAL wr_plt_else_30.;
wr_plt_else_30.:
.GLOBAL wr_plt_fi_29.;
wr_plt_fi_29.:
      R12 = 0x40c90fdb;                 // 6.2831854820251465
      F15 = F15 * F12;
      F14 = F15 * F15;
      R13 = -0x4d28cdd5;                // -2.5052107943679403e-08
      F13 = F13 * F14;
      R12 = 0x3638ef1d;                 // 2.7557318844628753e-06
      F13 = F13 + F12;
      F13 = F13 * F14;
      R12 = -0x46aff2ff;                // -0.00019841270113829523
      F13 = F13 + F12;
      F13 = F13 * F14;
      R12 = 0x3c088889;                 // 0.008333333767950535
      F13 = F13 + F12;
      F13 = F13 * F14;
      R12 = -0x41d55555;                // -0.1666666716337204
      F13 = F13 + F12;
      F14 = F15 * F14;
      F14 = F14 * F13;
      F15 = F15 + F14;
      F0 = PASS F15;
      JUMP (M14, I12);
.wr_plt..end:
      .type wr_plt.,STT_FUNC;
