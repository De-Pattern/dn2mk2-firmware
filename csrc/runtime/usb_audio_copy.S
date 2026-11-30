/* Optional fixed-stride USB audio copies, DN2 1.11. No format, queue, clock,
 * descriptor or sample-count change. Branch from the native inner-loop entry
 * and rejoin its original control/descriptor processing. These buffers are
 * word aligned, just as required by the native memcpy's word accesses.
 * No stack allocation, helper call, new state or asynchronous ownership. */
.text
.globl sc_usb_copy_full, sc_usb_copy_returns

#if DNFW_SC_AUDIO_COPY_COMPARE
.section .data
.align 2
.globl sc_usb_copy_fast
sc_usb_copy_fast: .long 1
.text
#endif

sc_usb_copy_full:
#if DNFW_SC_AUDIO_COPY_COMPARE
    tst.l sc_usb_copy_fast
    beq.w original_full_copy
#endif
    /* Native: d3 chunk frames, d6 packed source, d7 zero, a4 destination.
     * Stack +44 is the padded source at the already applied sample offset.
     * Preserve all live registers except original memcpy scratch a0/a1,d0/d1. */
    movea.l 44(%sp),%a0
    movea.l %d6,%a1
full_copy_next:
    cmp.l %d7,%d3
    ble.s full_copy_done
    .rept 14
    move.l (%a0)+,(%a4)+
    .endr
    lea 8(%a0),%a0
    .rept 21
    move.l (%a1)+,(%a4)+
    .endr
    addq.l #1,%d7
    bra.s full_copy_next
full_copy_done:
    move.l %a1,%d6
    jmp 0x400032ae

sc_usb_copy_returns:
#if DNFW_SC_AUDIO_COPY_COMPARE
    tst.l sc_usb_copy_fast
    beq.w original_returns_copy
#endif
    /* Native: d4 chunk frames, d5 zero, d6 destination, d7 source.
     * Copy eight 32-bit lanes into the lower half of each native 64-byte
     * frame. The upper eight lanes remain untouched. Rearm/error/marker
     * processing below the loop remains stock. */
    movea.l %d7,%a0
    movea.l %d6,%a1
returns_copy_next:
    cmp.l %d5,%d4
    ble.s returns_copy_done
    .rept 8
    move.l (%a0)+,(%a1)+
    .endr
    lea 32(%a1),%a1
    addq.l #1,%d5
    bra.s returns_copy_next
returns_copy_done:
    jmp 0x400034a4

#if DNFW_SC_AUDIO_COPY_COMPARE
/* Literal native algorithms for a stopped-only same-image comparison.
 * Rejoin after the loops so the selector is read once per chunk, not once
 * per sample. Format, state and completion handling stay shared. */
original_full_copy:
    move.l %d7,%d0
    lsl.l #6,%d0
    add.l 44(%sp),%d0
    cmp.l %d7,%d3
    ble.s original_full_done
    pea 56
    move.l %d0,-(%sp)
    move.l %a4,-(%sp)
    jsr (%a3)
    pea 84
    move.l %d6,-(%sp)
    pea 56(%a4)
    jsr (%a3)
    addi.l #84,%d6
    lea 140(%a4),%a4
    addq.l #1,%d7
    lea 24(%sp),%sp
    bra.s original_full_copy
original_full_done:
    jmp 0x400032ae

original_returns_copy:
    move.l %d5,%d0
    movea.l %d7,%a1
    lsl.l #5,%d0
    adda.l %d0,%a1
    move.l %d5,%d0
    lsl.l #6,%d0
    add.l %d6,%d0
    cmp.l %d5,%d4
    ble.s original_returns_done
    pea 32
    move.l %a1,-(%sp)
    move.l %d0,-(%sp)
    jsr (%a6)
    addq.l #1,%d5
    lea 12(%sp),%sp
    bra.s original_returns_copy
original_returns_done:
    jmp 0x400034a4
#endif
