| v0.96: USB audio's two fixed-stride copies inline (Ericxgao, PR #6, item 2; docs/usb-copy.md).
|
| Stock's USB audio code copies each frame with calls to its memcpy (0x40134490). These copy
| the same bytes with long moves and rejoin stock at each loop's end. No format, queue,
| clock, descriptor or sample count changes. The emulator step `usbcopy` runs both against
| stock's loops from the same random states.

        .text
        .globl  uc_copy_full, uc_copy_returns

| Stock 0x40003264..0x400032ae: d3 frames; d7 = 0; d6 the packed source (84 B a frame);
| a4 the destination (140 B a frame); sp+44 the padded source (56 B used of each 64).
| Leaves d7 = d3, d6 and a4 past the copied frames, as stock's loop does; a0, a1 are
| memcpy's scratch (stock writes both after the loop before reading them).
uc_copy_full:
        movea.l 44(%sp), %a0
        movea.l %d6, %a1
1:      cmp.l   %d7, %d3
        ble.s   2f
        .rept 14
        move.l  (%a0)+, (%a4)+
        .endr
        lea     8(%a0), %a0
        .rept 21
        move.l  (%a1)+, (%a4)+
        .endr
        addq.l  #1, %d7
        bra.s   1b
2:      move.l  %a1, %d6
        jmp     0x400032ae

| Stock 0x40003480..0x400034a4: d4 frames; d5 = 0; d7 the source (32 B a frame); d6 the
| destination (64 B a frame, the lower 32 written). Leaves d5 = d4; a0, a1, d0 scratch.
uc_copy_returns:
        movea.l %d7, %a0
        movea.l %d6, %a1
1:      cmp.l   %d5, %d4
        ble.s   2f
        .rept 8
        move.l  (%a0)+, (%a1)+
        .endr
        lea     32(%a1), %a1
        addq.l  #1, %d5
        bra.s   1b
2:      jmp     0x400034a4
