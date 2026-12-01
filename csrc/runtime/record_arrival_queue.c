/* OS 1.11 panel-arrival adapter. See docs/record-arrival.md for scope
 * and hardware evidence; this does not accelerate audible note dispatch. */
#include "record_arrival.h"
#define DATA __attribute__((section(".data"),aligned(4)))
#define WORD(a) (*(volatile uint32_t *)(a))
#define TIMER WORD(0xfc07000c)
#define CLOCK WORD(0x80005398)
#define TASK WORD(0x4664acdc)
#define POSITION ((void (*)(uint32_t,uint32_t,void *))0x400dab32)
#define DISPATCH ((uint32_t (*)(void *,void *))0x4002c5c8)
#define SEND ((uint32_t (*)(void *,void *))0x40001896)
static DnArrivalSnapshot packet DATA;
static uint32_t packet_stamp DATA,packet_epoch DATA,packet_valid DATA;
volatile uint32_t dn_arrival_native_epoch DATA=1;
/* Written by the two native cached-position publication loops. The version
 * detects a complete update during capture, including an unchanged final value. */
volatile uint32_t dn_arrival_context_busy DATA,dn_arrival_context_version DATA;
volatile uint32_t dn_arrival_captures DATA,dn_arrival_stored DATA,dn_arrival_applied DATA;
typedef struct Scope {
    const DnArrivalSnapshot *snapshot;
    uint32_t task,ipl,epoch;
} Scope;
static Scope *scope DATA;
static uint32_t ipl(void) {
    uint32_t result;
    __asm__ volatile("move.w %%sr,%0" : "=d"(result));
    return result&0x0700u;
}
static int pattern_pointer(uint32_t p) {
    if(p&1u)return 0;
    return p>=0x40000400u && p<=0x46600000u-122478u;
}
/* Exact small identity, not a hash: project operations, owner, kit, pattern,
 * transport and recording state. Scale/swing are checked at capture/dispatch;
 * the independent service reads only the cheap identity fields. */
enum { SCENE_FAST=11, SCENE_WORDS=16 };
static uint32_t scene[SCENE_WORDS] DATA,scene_known DATA,config_known DATA;
uint32_t dn_arrival_scene_sync(uint32_t full) {
    uint32_t saved=dn_arrival_lock(),next[SCENE_WORDS];
    if(dn_arrival_context_busy){dn_arrival_unlock(saved);return 0;}
    next[0]=WORD(DN_ARRIVAL_PROJECT_BEGINS);next[1]=WORD(DN_ARRIVAL_PROJECT_ENDS);
    next[2]=WORD(DN_ARRIVAL_PROJECT_LOADS);next[3]=WORD(DN_ARRIVAL_PROJECT_NEWS);
    next[4]=WORD(0x446478d0);next[5]=WORD(0x800052a0);next[6]=WORD(0x42c5a9a0);
    next[7]=WORD(0x42c5a994);next[8]=WORD(0x42c5a918);next[9]=WORD(0x446478c8);
    next[10]=next[9]?*(volatile unsigned char *)(next[9]+0x271u):0;
    int changed=!scene_known;
    for(unsigned i=0;i<SCENE_FAST;i++)if(next[i]!=scene[i])changed=1;
    int ready=next[0]==next[1] && next[4] && next[5] && pattern_pointer(next[6]);
    if(changed)config_known=0;
    unsigned words=SCENE_FAST;
    if(full && ready) {
        volatile unsigned char *p=(volatile unsigned char *)next[6];
        next[11]=((uint32_t)p[122200]<<16)|((uint32_t)p[122201]<<8)|p[122202];
        for(unsigned group=0;group<4;group++) {
            uint32_t scales=0;
            for(unsigned i=0;i<4;i++)scales=(scales<<8)|p[(group*4+i)*0x6a5+0x48f];
            next[12+group]=scales;
        }
        for(unsigned i=SCENE_FAST;i<SCENE_WORDS;i++)if(next[i]!=scene[i])changed=1;
        if(!config_known)changed=1;
        config_known=1;words=SCENE_WORDS;
    }
    if(changed) {
        for(unsigned i=0;i<words;i++)scene[i]=next[i];
        scene_known=1;
        dn_arrival_native_epoch++;if(!dn_arrival_native_epoch)dn_arrival_native_epoch=1;
        dn_arrival_reset_starts();
    }
    uint32_t epoch=ready?dn_arrival_native_epoch:0;
    dn_arrival_unlock(saved);return epoch;
}
void dn_arrival_service(void) {
    dn_arrival_expire(TIMER);
    if(scene_known)(void)dn_arrival_scene_sync(0);
}
void dn_arrival_restart_state(void) {
    /* Both native start/restart anchor stores already execute at IPL7. */
    dn_arrival_native_epoch++;if(!dn_arrival_native_epoch)dn_arrival_native_epoch=1;
    dn_arrival_reset_starts();
}
const DnArrivalSnapshot *dn_arrival_effective(void) {
    Scope *s=scope;
    if(!s || s->task!=TASK || s->ipl!=ipl() || s->epoch!=dn_arrival_native_epoch)return 0;
    return dn_arrival_scene_sync(0)==s->epoch?s->snapshot:0;
}
/* Capture once per changed panel message, before its individual key edges queue. */
uint32_t dn_arrival_capture_packet(uint32_t stamp) {
    packet_valid=0;
    uint32_t clock=CLOCK,epoch=dn_arrival_scene_sync(1);
    if(!epoch)return stamp;
    uint32_t version=dn_arrival_context_version;
    if(dn_arrival_context_busy)return stamp;
    uint32_t model=WORD(0x446478c8);
    if(!model || !(((uint32_t (*)(uint32_t))0x40055dec)(model)&255u))return stamp;
    /* Native context includes current/next step, phase, pattern pointers and
     * anchor. Comparing before/after detects a completed tick during capture.
     * The writer hooks also reject an interrupted publication, or a complete
     * publication whose final bytes happen to equal the previous context. */
    uint32_t before[45];
    for(unsigned i=0;i<45;i++)before[i]=WORD(0x446483d0u+4u*i);
    for(unsigned t=0;t<16;t++) {
        uint32_t p=before[12+t],next=before[28+t];
        if(!pattern_pointer(p) || !pattern_pointer(next))return stamp;
        volatile unsigned char *data=(volatile unsigned char *)p;
        unsigned scale=data[122201]==1?data[0x6a5*t+0x48f]:data[122202];
        if(scale>=7)return stamp;
    }
    uint32_t kit=WORD(0x800052a0),swing=((uint32_t (*)(void))0x400d7cd0)();
    packet.clock=clock;
    for(unsigned t=0;t<16;t++)POSITION(clock,t,&packet.position[t]);
    for(unsigned i=0;i<45;i++)if(before[i]!=WORD(0x446483d0u+4u*i))return stamp;
    if(dn_arrival_context_busy || version!=dn_arrival_context_version ||
       clock!=CLOCK || epoch!=dn_arrival_native_epoch || kit!=WORD(0x800052a0) ||
       swing!=((uint32_t (*)(void))0x400d7cd0)())return stamp;
    packet_stamp=stamp;packet_epoch=epoch;packet_valid=1;dn_arrival_captures++;
    return stamp;
}
uint32_t dn_arrival_panel_stamp(uint32_t channel,uint32_t mask) {
    uint32_t stamp=TIMER;
    packet_valid=0;
    /* Only the two physical TRIG rows can produce eligible edges. Ordinary
     * navigation and unchanged panel-state messages do no position work. */
    if((channel!=3u && channel!=4u) ||
       !(((volatile unsigned char *)0x445a1e30)[channel]^(mask&255u)))return stamp;
    return dn_arrival_capture_packet(stamp);
}
uint32_t dn_arrival_panel_send(void *queue,void *item) {
    uint32_t *raw=item;
    if((uint32_t)queue==0x4059d214u && *(unsigned char *)item==0 && packet_valid &&
       raw[3]==packet_stamp && packet_epoch==dn_arrival_native_epoch) {
        dn_arrival_stored+=dn_arrival_store(raw[1],raw[2],raw[3],TIMER,packet_epoch,&packet);
    }
    return SEND(queue,item);
}
uint32_t dn_arrival_dispatch(void *ui,void *event) {
    uint32_t *words=event;
    Scope local={0,TASK,ipl(),dn_arrival_scene_sync(1)};
    DnArrivalSnapshot snapshot;
    Scope *previous=scope;
    scope=&local;
    if(local.epoch && dn_arrival_take(words[3],words[4],words[2],TIMER,local.epoch,&snapshot)) {
        local.snapshot=&snapshot;dn_arrival_applied++;
    }
    uint32_t result=DISPATCH(ui,event);
    scope=previous;
    return result;
}
uint32_t dn_arrival_on(uint32_t track,uint32_t note,uint32_t now) {
    return dn_arrival_start_clock(track,note,now,dn_arrival_effective());
}
uint32_t dn_arrival_off(uint32_t track,uint32_t note,uint32_t now) {
    return dn_arrival_end_clock(track,note,now,dn_arrival_effective());
}
void dn_arrival_position(uint32_t clock,uint32_t track,void *out) {
    const DnArrivalSnapshot *s=dn_arrival_effective();
    if(s && track<16)*(DnArrivalPosition *)out=s->position[track];
    else POSITION(clock,track,out);
}
