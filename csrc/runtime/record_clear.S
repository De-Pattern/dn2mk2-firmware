/* OS 1.11 recording maintenance clears five flags of one step. Stock calls
 * its generic flag setter five times, and each call clears locks, publishes
 * the note pool and notifies the same models. On the clear-only maintenance
 * path the setter accepts the union mask and does that work once.
 *
 * On native recording note creation, retain the first enable/initialization
 * setter, then combine its four following clears. The recorded note's final
 * publication remains in the native caller. All other callers stay original.
 * No persistent cache, allocation, interrupt masking or deferred publication.
 * The named selector exists only in comparison builds; change it when idle.
 */
#if DNFW_RECORD_CLEAR_COMPARE
.data
.balign 4
.globl dn_record_clear_fast
dn_record_clear_fast: .long 1
#endif
.text
.globl dn_record_clear_batch
dn_record_clear_batch:
#if DNFW_RECORD_CLEAR_COMPARE
    tst.l dn_record_clear_fast
    beq.w native_group
#endif
    move.l (%sp),%d0
    cmpi.l #0x4005588a,%d0  /* return to native held-step maintenance */
    bne.s record_on
    tst.b 15(%sp)
    bne.w native_group
    bra.s batch
record_on:
    cmpi.l #0x4004523a,%d0  /* native new-recorded-step caller */
    bne.w native_group
    tst.b 15(%sp)
    beq.w native_group
batch:
    lea -12(%sp),%sp
    movem.l %d2-%d4,(%sp)
    move.l 16(%sp),%d2
    move.l 20(%sp),%d3
    move.b 27(%sp),%d4
    move.l %d2,-(%sp)
    jsr 0x4004f896         /* preserve group-level track-length guard */
    addq.l #4,%sp
    cmp.l %d3,%d0
    ble.s done
    tst.b %d4
    beq.s clear_all
    pea 1
    pea 1
    move.l %d3,-(%sp)
    move.l %d2,-(%sp)
    jsr 0x40054690         /* native initialization must run before clears */
    lea 16(%sp),%sp
    clr.l -(%sp)
    pea 0x7800
    bra.s clear_flags
clear_all:
    clr.l -(%sp)
    pea 0x7801            /* 1 | 0x800 | 0x1000 | 0x2000 | 0x4000 */
clear_flags:
    move.l %d3,-(%sp)
    move.l %d2,-(%sp)
    jsr 0x40054690         /* native flag setter; retains lock/note cleanup */
    lea 16(%sp),%sp
done:
    movem.l (%sp),%d2-%d4
    lea 12(%sp),%sp
    rts
native_group:
    lea -16(%sp),%sp       /* displaced native prologue */
    movem.l %d2-%d4/%a2,(%sp)
    jmp 0x40054858
