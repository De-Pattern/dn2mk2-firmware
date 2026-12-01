#include "record_arrival.h"
#define DATA __attribute__((section(".data"),aligned(4)))
#define BARRIER() __asm__ volatile("" ::: "memory")
typedef struct {
    volatile uint32_t version;
    uint32_t code,flags,stamp,epoch;
    DnArrivalSnapshot snapshot;
} Entry;
static Entry entries[DN_ARRIVAL_CAPACITY] DATA;
static uint32_t cursor DATA;
static uint32_t expiry_cursor DATA;
static uint32_t publication DATA;
static volatile uint32_t live[DN_ARRIVAL_CAPACITY/32] DATA;
static uint32_t arrival_starts[DN_ARRIVAL_TRACKS][DN_ARRIVAL_NOTES/32] DATA;

static int key_ok(uint32_t code,uint32_t flags) {
    /* Native TRIG edges: plain/FUNC press, quick second press, and release.
     * Most keys in a multi-key release carry 0/2, not 16/18: the latter mark
     * release of the decoder's most recent key. Auto-repeat/hold events remain
     * native; they have no fresh panel edge to preserve. */
    return code>=25u && code<=40u && (flags<=3u || flags==5u || flags==7u ||
                                     flags==16u || flags==18u);
}
static int fresh(uint32_t stamp,uint32_t now) {
    return (uint32_t)(now-stamp)<=DN_ARRIVAL_MAX_AGE;
}
static void copy(DnArrivalSnapshot *to,const DnArrivalSnapshot *from) {
    to->clock=from->clock;
    for(unsigned i=0;i<DN_ARRIVAL_TRACKS;i++)to->position[i]=from->position[i];
}

int dn_arrival_store(uint32_t code,uint32_t flags,uint32_t stamp,
                     uint32_t now,uint32_t epoch,const DnArrivalSnapshot *snapshot) {
    if(!snapshot || !key_ok(code,flags) || !fresh(stamp,now))return 0;
    uint32_t saved=dn_arrival_lock();
    unsigned index=cursor;
    Entry *entry=&entries[index];
    cursor=(cursor+1u)%DN_ARRIVAL_CAPACITY;
    if(entry->version&1u){dn_arrival_unlock(saved);return 0;}
    publication+=2u;if(!publication)publication=2u;
    uint32_t writing=publication-1u;
    entry->version=writing;
    live[index/32u]&=~(1u<<(index&31u));
    dn_arrival_unlock(saved);
    entry->code=code;entry->flags=flags;entry->stamp=stamp;entry->epoch=epoch;
    copy(&entry->snapshot,snapshot);
    BARRIER();saved=dn_arrival_lock();
    entry->version=writing+1u;
    live[index/32u]|=1u<<(index&31u);
    dn_arrival_unlock(saved);
    return 1;
}

int dn_arrival_take(uint32_t code,uint32_t flags,uint32_t stamp,
                    uint32_t now,uint32_t epoch,DnArrivalSnapshot *snapshot) {
    if(!snapshot || !key_ok(code,flags) || !fresh(stamp,now))return 0;
    Entry *found=0;uint32_t found_version=0;unsigned found_index=0;
    /* Visit occupied records, not every historical slot on every key. */
    for(unsigned word=0;word<DN_ARRIVAL_CAPACITY/32u;word++) {
      uint32_t bits=live[word];
      while(bits) {
        uint32_t bit=bits&-bits;
        unsigned i=32u*word+31u-(unsigned)__builtin_clz(bit);
        bits&=~bit;
        Entry *entry=&entries[i];uint32_t version=entry->version;
        if(!version || (version&1u))continue;
        BARRIER();
        if(!fresh(entry->stamp,now)) {
            uint32_t saved=dn_arrival_lock();
            if(entry->version==version){entry->version=0;live[word]&=~bit;}
            dn_arrival_unlock(saved);continue;
        }
        if(entry->code!=code || entry->flags!=flags || entry->stamp!=stamp || entry->epoch!=epoch)continue;
        BARRIER();if(entry->version!=version)continue;
        /* An ambiguous duplicate is never silently assigned to either event. */
        if(found)return 0;
        found=entry;found_version=version;found_index=i;
      }
    }
    if(!found)return 0;
    copy(snapshot,&found->snapshot);BARRIER();
    uint32_t saved=dn_arrival_lock();
    int matched=found->version==found_version;
    if(matched){found->version=0;live[found_index/32u]&=~(1u<<(found_index&31u));}
    dn_arrival_unlock(saved);
    return matched;
}

void dn_arrival_reset(void) {
    /* Adapter calls at a stopped lifecycle boundary, with producers excluded. */
    for(unsigned i=0;i<DN_ARRIVAL_CAPACITY;i++)entries[i].version=0;
    for(unsigned i=0;i<DN_ARRIVAL_CAPACITY/32u;i++)live[i]=0;
    dn_arrival_reset_starts();
    cursor=expiry_cursor=0;
}

void dn_arrival_reset_starts(void) {
    for(unsigned t=0;t<DN_ARRIVAL_TRACKS;t++)
        for(unsigned n=0;n<DN_ARRIVAL_NOTES/32;n++)arrival_starts[t][n]=0;
}

void dn_arrival_expire(uint32_t now) {
    unsigned index=expiry_cursor;
    expiry_cursor=(expiry_cursor+1u)%DN_ARRIVAL_CAPACITY;
    Entry *entry=&entries[index];uint32_t version=entry->version;
    if(!version || (version&1u))return;
    BARRIER();if(fresh(entry->stamp,now))return;
    uint32_t saved=dn_arrival_lock();
    if(entry->version==version) {
        entry->version=0;live[index/32u]&=~(1u<<(index&31u));
    }
    dn_arrival_unlock(saved);
}

uint32_t dn_arrival_start_clock(uint32_t track,uint32_t note,uint32_t now,
                                const DnArrivalSnapshot *snapshot) {
    if(track>=DN_ARRIVAL_TRACKS || note>=DN_ARRIVAL_NOTES)return now;
    uint32_t bit=1u<<(note&31u),saved=dn_arrival_lock();
    uint32_t *word=&arrival_starts[track][note/32u];
    if(snapshot)*word|=bit;else *word&=~bit;
    dn_arrival_unlock(saved);
    return snapshot?snapshot->clock:now;
}

uint32_t dn_arrival_end_clock(uint32_t track,uint32_t note,uint32_t now,
                              const DnArrivalSnapshot *snapshot) {
    if(track>=DN_ARRIVAL_TRACKS || note>=DN_ARRIVAL_NOTES || !snapshot)return now;
    /* A processing-time start must never be paired with an earlier arrival-time
     * release. Every native start write updates this bit, including MIDI starts.
     * Native overlapping-key counters decide when that start is rewritten. */
    return (arrival_starts[track][note/32u]&(1u<<(note&31u)))?snapshot->clock:now;
}
