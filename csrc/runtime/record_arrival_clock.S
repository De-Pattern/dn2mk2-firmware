.text
.globl dn_arrival_lock
dn_arrival_lock:
    moveq #0,%d0
    move.w %sr,%d0
    move.w #0x2700,%sr
    rts
.globl dn_arrival_unlock
dn_arrival_unlock:
    move.l 4(%sp),%d0
    move.w %d0,%sr
    rts
.globl dn_arrival_clock_on
dn_arrival_clock_on:
    lea -12(%sp),%sp
    movem.l %d1/%a0-%a1,(%sp)
    move.l 0x80005398,-(%sp)
    move.l %d3,-(%sp)
    move.l %d2,-(%sp)
    jsr dn_arrival_on
    lea 12(%sp),%sp
    movem.l (%sp),%d1/%a0-%a1
    lea 12(%sp),%sp
    rts
.globl dn_arrival_clock_off
dn_arrival_clock_off:
    lea -16(%sp),%sp
    movem.l %d0-%d1/%a0-%a1,(%sp)
    move.l 0x80005398,-(%sp)
    move.l %d3,-(%sp)
    move.l %d2,-(%sp)
    jsr dn_arrival_off
    move.l %d0,%d4
    lea 12(%sp),%sp
    movem.l (%sp),%d0-%d1/%a0-%a1
    lea 16(%sp),%sp
    rts
