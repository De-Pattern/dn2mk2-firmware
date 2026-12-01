#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "../csrc/runtime/record_arrival.h"
static void (*before_lock)(void);
static unsigned locked;
uint32_t dn_arrival_lock(void) {
    if(before_lock){void (*f)(void)=before_lock;before_lock=0;f();}
    assert(!locked);locked=1;return 0;
}
void dn_arrival_unlock(uint32_t saved){(void)saved;assert(locked);locked=0;}
static DnArrivalSnapshot sample(uint32_t clock) {
    DnArrivalSnapshot s={0};s.clock=clock;
    for(unsigned t=0;t<16;t++){s.position[t].step=t;s.position[t].micro=(int)t-8;s.position[t].pattern=7;}
    return s;
}
static void replace_during_take(void) {
    for(unsigned i=0;i<128;i++) {
        DnArrivalSnapshot s=sample(1000+i);
        assert(dn_arrival_store(25,1,i==127?100:1000+i,i==127?100:1000+i,3,&s));
    }
}
int main(void) {
    DnArrivalSnapshot a=sample(1000),b=sample(1100),out;
    dn_arrival_reset();
    assert(dn_arrival_store(25,1,100,100,3,&a));
    assert(dn_arrival_store(26,1,101,101,3,&b));
    assert(!dn_arrival_take(25,1,100,105,4,&out));
    assert(!dn_arrival_take(25,16,100,105,3,&out));
    assert(dn_arrival_take(26,1,101,105,3,&out) && out.clock==1100);
    assert(dn_arrival_take(25,1,100,105,3,&out) && !memcmp(&out,&a,sizeof out));
    assert(!dn_arrival_take(25,1,100,105,3,&out));
    assert(!dn_arrival_store(24,1,100,100,3,&a));
    assert(!dn_arrival_store(25,9,100,100,3,&a));
    const unsigned edge_flags[]={0,1,2,3,5,7,16,18};
    for(unsigned i=0;i<sizeof edge_flags/sizeof *edge_flags;i++) {
        assert(dn_arrival_store(25,edge_flags[i],200+i,200+i,3,&a));
        assert(dn_arrival_take(25,edge_flags[i],200+i,200+i,3,&out));
    }
    assert(!dn_arrival_store(25,1,100,99,3,&a));
    assert(dn_arrival_store(25,1,0xfffffff0u,10,3,&a));
    assert(dn_arrival_take(25,1,0xfffffff0u,20,3,&out));
    assert(dn_arrival_store(25,1,100,100,3,&a));
    assert(!dn_arrival_take(25,1,100,101+DN_ARRIVAL_MAX_AGE,3,&out));
    dn_arrival_reset();assert(dn_arrival_store(25,1,100,100,3,&a));
    /* No take/UI traffic: periodic expiry removes the record before a full
     * raw-timer wrap can make its old timestamp look recent again. */
    for(unsigned i=0;i<128;i++)dn_arrival_expire(101+DN_ARRIVAL_MAX_AGE);
    assert(!dn_arrival_take(25,1,100,100,3,&out));
    dn_arrival_reset();
    assert(dn_arrival_store(25,1,100,100,3,&a));
    assert(dn_arrival_store(25,1,100,100,3,&b));
    assert(!dn_arrival_take(25,1,100,100,3,&out));
    dn_arrival_reset();
    for(unsigned i=0;i<129;i++)assert(dn_arrival_store(25,1,100+i,100+i,3,&a));
    assert(!dn_arrival_take(25,1,100,229,3,&out));
    for(unsigned i=1;i<129;i++)assert(dn_arrival_take(25,1,100+i,229,3,&out));
    dn_arrival_reset();assert(dn_arrival_store(25,1,100,100,3,&a));
    before_lock=replace_during_take;
    assert(!dn_arrival_take(25,1,100,100,3,&out));
    assert(dn_arrival_take(25,1,100,100,3,&out) && out.clock==1127);
    /* A missed press snapshot must not yield a negative length by combining
     * a later processing-time start with an earlier arrival-time release. */
    a.clock=100;b.clock=150;
    assert(dn_arrival_start_clock(0,60,200,0)==200);
    assert(dn_arrival_end_clock(0,60,250,&b)==250);
    assert(dn_arrival_start_clock(0,60,200,&a)==100);
    assert(dn_arrival_end_clock(0,60,250,&b)==150);
    assert(dn_arrival_end_clock(1,60,250,&b)==250);
    assert(dn_arrival_end_clock(0,61,250,&b)==250);
    assert(dn_arrival_end_clock(0,60,250,0)==250);
    assert(dn_arrival_start_clock(0,60,200,0)==200);
    assert(dn_arrival_end_clock(0,60,250,&b)==250);
    assert(dn_arrival_start_clock(16,60,200,&a)==200);
    assert(dn_arrival_start_clock(0,128,200,&a)==200);
    dn_arrival_reset();assert(dn_arrival_end_clock(0,60,250,&b)==250);
    puts("Arrival handoff: identity, stagger, wrap, expiry, capacity, duplicate, preemption and duration fallback passed");
}
