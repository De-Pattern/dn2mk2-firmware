/* Optional DN2 1.11 Overbridge stereo-IN format. OUT remains stock eight-lane.
 * Narrow input requires explicit host negotiation; full input is the default.
 * Keep the native descriptor and packet rings, completion callback, counters,
 * startup compensation and sample-skip semantics. Only logical IN payloads
 * shrink; SRAM packet slots retain their original 1012-byte stride.
 *
 * Hook entrypoints by JMP, never JSR: arguments retain the stock stack ABI.
 * Full mode replays the displaced prologue and rejoins the original routine.
 */
.set PACKET_SLOT_BYTES, 1012
.set STEREO_FRAME_BYTES, 8
.set STEREO_PACKET_BYTES, 88
/* GNU m68k assembly treats an unquoted | as a comment delimiter. Use + for
 * these disjoint fields so the hardware ACTIVE bit reaches the descriptor. */
.set STEREO_TOKEN, (STEREO_PACKET_BYTES << 16) + 128
.set ALLOC_DESCRIPTOR, 0x40002c7c
.set SUBMIT_PACKET, 0x40005a86
.set COPY_BYTES, 0x40134490
.set ZERO_BYTES, 0x40133ebc

.section .data
.align 2
.globl sc_usb_stereo_active, sc_usb_stereo_requested, sc_usb_in_alt
sc_usb_stereo_active: .long 0
sc_usb_stereo_requested: .long 0
sc_usb_in_alt: .long 0

.text
.globl sc_usb_in_start, sc_usb_in_prime, sc_usb_in_frame
sc_usb_in_start:
    move.l 4(%sp),%d0
    move.l %d0,sc_usb_in_alt
    cmpi.l #2,%d0
    seq %d0
    andi.l #1,%d0
    move.l %d0,sc_usb_stereo_active
    move.l %d0,sc_usb_stereo_requested
    /* Replay native prologue. Native's eleven calls enter our prime dispatch. */
    moveq #1,%d0
    move.l %a2,-(%sp)
    lea 0x40002f84,%a2
    jmp 0x4000303e

sc_usb_in_prime:
    tst.l sc_usb_stereo_active
    bne.w stereo_prime
    lea -12(%sp),%sp
    movem.l %d2/%a2-%a3,(%sp)
    jmp 0x40002f8c

sc_usb_in_frame:
    /* A request may arrive with a partly built packet. Finish that format
     * first; the next empty boundary is at most seven 32-sample callbacks
     * away. No endpoint restart, counter reset or extra priming packets. */
    move.l %d0,-(%sp)
    move.l sc_usb_stereo_requested,%d0
    cmp.l sc_usb_stereo_active,%d0
    beq.s format_unchanged
    tst.l 0x40305024
    bne.s format_unchanged
    move.l %d0,sc_usb_stereo_active
format_unchanged:
    move.l sc_usb_stereo_active,%d0
    btst #0,%d0
    bne.s format_stereo
    move.l (%sp)+,%d0
    lea -48(%sp),%sp
    movem.l %d2-%d7/%a2-%a6,(%sp)
    jmp 0x40003120
format_stereo:
    move.l (%sp)+,%d0
    bra.w stereo_frame

stereo_prime:
    lea -12(%sp),%sp
    movem.l %d2/%a2-%a3,(%sp)
    jsr ALLOC_DESCRIPTOR
    moveq #15,%d2
    movea.l %d0,%a2
    move.l 0x40305038,%d0
    move.l %d0,%d1
    addq.l #1,%d1
    cmp.l %d1,%d2
    bcs.s prime_wrap
    move.l %d1,0x40305038
    bra.s prime_slot
prime_wrap:
    clr.l 0x40305038
prime_slot:
    move.l #PACKET_SLOT_BYTES,%d1
    muls.l %d0,%d1
    pea STEREO_PACKET_BYTES
    move.l #STEREO_TOKEN,%d2
    movea.l %d1,%a3
    adda.l #0x80008c00,%a3
    move.l %a3,-(%sp)
    jsr ZERO_BYTES
    move.b #7,(%a3)
    move.l 0x40305290,%d0
    addq.l #7,%d0
    move.l %d0,0x40305290
    move.w %d0,2(%a3)
    move.l %a3,%d0
    addi.l #4096,%d0
    andi.l #-4096,%d0
    move.l #0x40002cb8,%d1
    move.l %a3,8(%a2)
    move.l %d0,12(%a2)
    move.l #STEREO_PACKET_BYTES,%d0
    move.l %d2,4(%a2)
    move.l #0xdead0001,(%a2)
    move.l %d0,32(%a2)
    move.l %d1,36(%a2)
    move.l %a2,-(%sp)
    pea 7
    jsr SUBMIT_PACKET
.globl sc_usb_stereo_prime_submitted
sc_usb_stereo_prime_submitted:
    movem.l 16(%sp),%d2/%a2-%a3
    lea 28(%sp),%sp
    rts

stereo_frame:
    lea -48(%sp),%sp
    movem.l %d2-%d7/%a2-%a6,(%sp)
    move.l 64(%sp),%d4
    tst.l 0x4030529c
    beq.w frame_return
    tst.l 0x40305284
    beq.s frame_payload
    clr.l 0x40305284
    clr.l 0x40305024
frame_payload:
    tst.l 0x40305298
    bne.s frame_startup
    addq.l #1,0x40305258
    bra.s frame_no_pad
frame_startup:
    tst.l 0x4030525c
    beq.s frame_no_pad
    move.l 0x4664af48,%d2
    clr.l 0x4030525c
    sub.l 0x40305268,%d2
    sub.l 0x40305258,%d2
    lsl.l #5,%d2
    addi.l #-32,%d2
    move.l %d2,%d0
    not.l %d0
    add.l %d0,%d0
    subx.l %d0,%d0
    and.l %d0,%d2
    bra.s frame_skip
frame_no_pad:
    clr.l %d2
frame_skip:
    move.l 0x40305278,%d0
    ble.s frame_no_skip
    move.l %d4,%d5
    cmp.l %d4,%d0
    bge.s frame_drop
    move.l %d0,%d5
frame_drop:
    sub.l %d5,%d0
    sub.l %d5,%d4
    move.l %d0,0x40305278
    bra.s frame_begin
frame_no_skip:
    clr.l %d5
frame_begin:
    lea COPY_BYTES,%a3
    lea ALLOC_DESCRIPTOR,%a5
    lea SUBMIT_PACKET,%a6
frame_next:
    tst.l %d4
    ble.w frame_finish
frame_padding:
    tst.l %d2
    ble.s frame_samples
    moveq #7,%d0
    sub.l 0x40305024,%d0
    move.l %d2,%d3
    cmp.l %d2,%d0
    bge.s frame_chunk
    bra.s frame_capacity
frame_samples:
    moveq #7,%d0
    sub.l 0x40305024,%d0
    move.l %d4,%d3
    cmp.l %d4,%d0
    bge.s frame_chunk
frame_capacity:
    move.l %d0,%d3
frame_chunk:
    tst.l 0x40305024
    beq.s frame_new_slot
    tst.l 0x40305020
    bne.s frame_buffer
frame_new_slot:
    move.l 0x40305038,%d0
    moveq #15,%d6
    move.l %d0,%d1
    addq.l #1,%d1
    cmp.l %d1,%d6
    bcs.s frame_wrap
    move.l %d1,0x40305038
    bra.s frame_slot
frame_wrap:
    clr.l 0x40305038
frame_slot:
    move.l #PACKET_SLOT_BYTES,%d1
    muls.l %d1,%d0
    addi.l #0x80008c00,%d0
    move.l %d0,0x40305020
frame_buffer:
    move.l 0x40305024,%d0
    move.l #STEREO_FRAME_BYTES,%d6
    movea.l 0x40305020,%a2
    muls.l %d6,%d0
    lea 32(%a2,%d0.l),%a4
    tst.l 0x40305298
    beq.s frame_silence
    tst.l %d2
    bgt.s frame_silence
    move.l %d5,%d7
    lsl.l #6,%d7
    add.l 52(%sp),%d7
    move.l %d7,44(%sp)
    clr.l %d7
#if DNFW_SC_AUDIO_COPY_FAST
#if DNFW_SC_AUDIO_COPY_COMPARE
    tst.l sc_usb_copy_fast
    beq.s frame_copy_original
#endif
    movea.l 44(%sp),%a0
frame_copy:
    cmp.l %d7,%d3
    ble.s frame_control
    move.l (%a0)+,(%a4)+
    move.l (%a0)+,(%a4)+
    lea 56(%a0),%a0
    addq.l #1,%d7
    bra.s frame_copy
#endif
#if !DNFW_SC_AUDIO_COPY_FAST || DNFW_SC_AUDIO_COPY_COMPARE
frame_copy_original:
    move.l %d7,%d0
    lsl.l #6,%d0
    add.l 44(%sp),%d0
    cmp.l %d7,%d3
    ble.s frame_control
    pea STEREO_FRAME_BYTES
    move.l %d0,-(%sp)
    move.l %a4,-(%sp)
    jsr (%a3)
    lea STEREO_FRAME_BYTES(%a4),%a4
    addq.l #1,%d7
    lea 12(%sp),%sp
    bra.s frame_copy_original
#endif
frame_silence:
    move.l #STEREO_FRAME_BYTES,%d0
    muls.l %d3,%d0
    move.l %d0,-(%sp)
    move.l %a4,-(%sp)
    jsr ZERO_BYTES
    addq.l #8,%sp
frame_control:
    move.l 0x40305024,%d0
    addq.l #1,%d0
    lea 0(%a2,%d0.l*4),%a1
    tst.l 0x40305298
    beq.s frame_no_flags
    tst.l 60(%sp)
    bne.s frame_flags
frame_no_flags:
    move.l %d3,%d0
    bra.s frame_clear_flags
frame_flags:
    tst.l %d2
    bgt.s frame_no_flags
    movea.l 60(%sp),%a4
    move.l %d3,%d0
    lea 0(%a4,%d5.l*4),%a0
frame_copy_flag:
    subq.l #1,%d0
    bmi.s frame_consumed
    move.l (%a0)+,(%a1)+
    bra.s frame_copy_flag
frame_clear_flags:
    subq.l #1,%d0
    bmi.s frame_pad_consumed
    clr.l (%a1)+
    bra.s frame_clear_flags
frame_pad_consumed:
    tst.l %d2
    ble.s frame_consumed
    sub.l %d3,%d2
    bra.s frame_advance
frame_consumed:
    add.l %d3,%d5
    sub.l %d3,%d4
frame_advance:
    add.l 0x40305024,%d3
    moveq #7,%d0
    move.l %d3,0x40305024
    cmp.l %d3,%d0
    bne.w frame_next
    move.l #STEREO_PACKET_BYTES,%d6
    move.l 0x40305290,%d0
    addq.l #7,%d0
    move.b #7,(%a2)
    /* Dynamic packets have an explicit tag, not an inferred short transfer.
     * Native full packets clear it in the shared submit hook below. */
    move.l sc_usb_in_alt,%d1
    cmpi.l #3,%d1
    bne.s fixed_stereo_header
    move.l sc_usb_stereo_active,%d1
    move.b %d1,1(%a2)
    bra.s stereo_header_done
fixed_stereo_header:
    clr.b 1(%a2)
stereo_header_done:
    move.w %d0,2(%a2)
    move.l %d0,0x40305290
    jsr (%a5)
    move.l #STEREO_TOKEN,%d1
    movea.l %d0,%a1
    move.l %a2,%d0
    addi.l #4096,%d0
    andi.l #-4096,%d0
    move.l %a2,8(%a1)
    move.l %d0,12(%a1)
    move.l %d1,4(%a1)
    move.l %d6,32(%a1)
    clr.l 36(%a1)
    move.l %a1,-(%sp)
    pea 7
    jsr (%a6)
.globl sc_usb_stereo_frame_submitted
sc_usb_stereo_frame_submitted:
    clr.l 0x40305024
    addq.l #8,%sp
    bra.w frame_next
frame_finish:
    tst.l %d2
    bgt.w frame_padding
frame_return:
    movem.l (%sp),%d2-%d7/%a2-%a6
    lea 48(%sp),%sp
    rts

/* Full mode overwrites the tag on every completed packet, including SRAM
 * slots last used by stereo. This replaces the original MOVE.B #7,(A2). */
.globl sc_usb_full_header
sc_usb_full_header:
    move.w #0x0700,(%a2)
    move.l %d1,-(%sp)
    move.l sc_usb_stereo_active,%d1
    move.b %d1,1(%a2)
    move.l (%sp)+,%d1
    move.w %d0,2(%a2)
    jmp 0x40003320
