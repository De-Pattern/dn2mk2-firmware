/* Exact DN2 1.11 cached-position writer boundaries. No interrupt masking.
 * Start/restart initialization already runs under native IPL7. These cover
 * the two unmasked publication loops in the native sequencer tick. */
.text
.macro preserve_cc_begin
    lea -4(%sp),%sp
    movem.l %d0,(%sp)
    move.w %sr,%d0
.endm
.macro preserve_cc_end
    move.w %d0,%ccr
    movem.l (%sp),%d0
    lea 4(%sp),%sp
.endm
.globl dn_arrival_current_begin
dn_arrival_current_begin:
    preserve_cc_begin
    addq.l #1,dn_arrival_context_busy
    addq.l #1,dn_arrival_context_version
    preserve_cc_end
    move.l #0x44648484,%d2
    rts
.globl dn_arrival_current_end
dn_arrival_current_end:
    move.l (%a0),0x44648480
    preserve_cc_begin
    addq.l #1,dn_arrival_context_version
    subq.l #1,dn_arrival_context_busy
    preserve_cc_end
    rts
.globl dn_arrival_next_begin
dn_arrival_next_begin:
    preserve_cc_begin
    addq.l #1,dn_arrival_context_busy
    addq.l #1,dn_arrival_context_version
    preserve_cc_end
    lea 0x44648440,%a4
    rts
.globl dn_arrival_next_test
dn_arrival_next_test:
    cmp.l %d3,%d5
    bne.s 1f
    preserve_cc_begin
    addq.l #1,dn_arrival_context_version
    subq.l #1,dn_arrival_context_busy
    preserve_cc_end
    jmp 0x400da25a
1:  jmp 0x400da92a
