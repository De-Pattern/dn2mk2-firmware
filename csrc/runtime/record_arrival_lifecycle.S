.text
.macro saved_call target
    lea -20(%sp),%sp
    movem.l %d0-%d1/%a0-%a1,(%sp)
    move.w %sr,%d0
    move.l %d0,16(%sp)
    jsr \target
    move.l 16(%sp),%d0
    move.w %d0,%ccr
    movem.l (%sp),%d0-%d1/%a0-%a1
    lea 20(%sp),%sp
.endm
.globl dn_arrival_periodic_hook
dn_arrival_periodic_hook:
    saved_call dn_arrival_service
    | Replay the displaced native frame increment, including its CCR.
    addq.l #1,0x4058e8d4
    rts
.globl dn_arrival_restart_hook
dn_arrival_restart_hook:
    move.l (%a0),0x44648480
    saved_call dn_arrival_restart_state
    rts
