.text
.globl dn_arrival_panel_stamp_hook
dn_arrival_panel_stamp_hook:
    lea -12(%sp),%sp
    movem.l %d0/%a0-%a1,(%sp)
    move.l %d5,-(%sp)
    move.l %d2,-(%sp)
    jsr dn_arrival_panel_stamp
    lea 8(%sp),%sp
    move.l %d0,%d1
    movem.l (%sp),%d0/%a0-%a1
    lea 12(%sp),%sp
    rts
