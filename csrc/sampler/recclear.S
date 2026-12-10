| v0.96: live recording's step clear in one setter call (Ericxgao, PR #6, item 1;
| docs/record-clear.md).
|
| Stock's group clear 0x40054850(obj, step, flag) calls the flag setter 0x40054690(obj,
| step, mask, value) five times: (1, flag), then (0x800, 0), (0x1000, 0), (0x2000, 0),
| (0x4000, 0). Each call ends the model's edit and notifies its views, and while the step's
| bit 0 is clear it runs the step's cleanup (0x4004fad6, 0x4004fcac, 0x4004f986), and
| 0x4004fcac itself clears bits 11..15 and the step's locks. So:
|
| - from the held-step maintenance caller (returns to 0x4005588a, flag 0): call 1 clears bit 0
|   and runs the cleanup, which clears bits 11..14; calls 2..5 repeat that cleanup on a word
|   with nothing left to clear. One call with the union 0x7801 ends in the same state.
| - from the recorded-note caller (returns to 0x4004523a, flag 1): call 1 sets bit 0 (with the
|   note's initialisation 0x400544d8 when it was clear); with bit 0 set the four clears run no
|   cleanup, so (1, 1) then (0x7800, 0) is the same.
|
| Every other caller, and any other flag from these two, runs stock's own body. The emulator
| step `recclear` records the same live take with and without this hook and compares the
| pattern's step words and locks.

        .data
        .balign 4
        .globl  rc_batched, rc_native
rc_batched:     .long   0                       | calls batched here (the emulator step reads it)
rc_native:      .long   0                       | calls handed back to stock's body

        .text
        .globl  rc_batch
rc_batch:
        move.l  (%sp), %d0
        cmpi.l  #0x4005588a, %d0                | held-step maintenance
        bne.s   1f
        tst.b   15(%sp)                         | its flag must be 0
        bne.w   9f
        bra.s   2f
1:      cmpi.l  #0x4004523a, %d0                | a recorded note's step
        bne.w   9f
        tst.b   15(%sp)                         | its flag must be set
        beq.w   9f
2:      addq.l  #1, rc_batched
        lea     -12(%sp), %sp
        movem.l %d2-%d4, (%sp)
        move.l  16(%sp), %d2                    | obj
        move.l  20(%sp), %d3                    | step
        move.b  27(%sp), %d4                    | flag
        move.l  %d2, -(%sp)
        jsr     0x4004f896                      | the track length, as stock's guard
        addq.l  #4, %sp
        cmp.l   %d3, %d0
        ble.s   5f
        tst.b   %d4
        beq.s   3f
        pea     1                               | (1, 1): bit 0 and the note's initialisation
        pea     1
        move.l  %d3, -(%sp)
        move.l  %d2, -(%sp)
        jsr     0x40054690
        lea     16(%sp), %sp
        clr.l   -(%sp)
        pea     0x7800
        bra.s   4f
3:      clr.l   -(%sp)
        pea     0x7801                          | 1 | 0x800 | 0x1000 | 0x2000 | 0x4000
4:      move.l  %d3, -(%sp)
        move.l  %d2, -(%sp)
        jsr     0x40054690
        lea     16(%sp), %sp
5:      movem.l (%sp), %d2-%d4
        lea     12(%sp), %sp
        rts
9:      addq.l  #1, rc_native
        lea     -16(%sp), %sp                   | stock's displaced prologue, then its body
        movem.l %d2-%d4/%a2, (%sp)
        jmp     0x40054858
