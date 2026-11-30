/* Bounded recording timing handoff. No device reads, allocation or callbacks.
 * The platform adapter supplies coherent native positions and short critical
 * sections. This module is not enabled in a firmware image on its own. */
#ifndef DN_RECORD_ARRIVAL_H
#define DN_RECORD_ARRIVAL_H
#include <stdint.h>

enum { DN_ARRIVAL_TRACKS=16, DN_ARRIVAL_NOTES=128, DN_ARRIVAL_CAPACITY=128 };
#define DN_ARRIVAL_MAX_AGE (132000u * 250u)
typedef struct { uint8_t step; int8_t micro; uint8_t pattern; } DnArrivalPosition;
typedef struct {
    uint32_t clock;
    DnArrivalPosition position[DN_ARRIVAL_TRACKS];
} DnArrivalSnapshot;

/* Only protects index publication/retirement, never native position calculation
 * or a cache scan. The adapter must also scope snapshots to foreground dispatch. */
uint32_t dn_arrival_lock(void);
void dn_arrival_unlock(uint32_t saved);

int dn_arrival_store(uint32_t code,uint32_t flags,uint32_t stamp,
                     uint32_t now,uint32_t epoch,const DnArrivalSnapshot *snapshot);
int dn_arrival_take(uint32_t code,uint32_t flags,uint32_t stamp,
                    uint32_t now,uint32_t epoch,DnArrivalSnapshot *snapshot);
void dn_arrival_reset(void);
/* Lifecycle adapter serializes this small per-note reset against note writers. */
void dn_arrival_reset_starts(void);
/* Mandatory independent service: call at least once per millisecond while
 * active, including idle UI. Visits one record; prevents old raw timestamps
 * becoming plausible again after a complete hardware-timer wrap. */
void dn_arrival_expire(uint32_t now);
uint32_t dn_arrival_start_clock(uint32_t track,uint32_t note,uint32_t now,
                                const DnArrivalSnapshot *snapshot);
uint32_t dn_arrival_end_clock(uint32_t track,uint32_t note,uint32_t now,
                              const DnArrivalSnapshot *snapshot);
#endif
