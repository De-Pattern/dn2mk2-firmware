/* v0.69: PERFORM, the Analog Four MKII's performance macros (owner, 2026-11-21; docs/perform.md,
 * the A4 MKII manual 9.3).
 *
 * Eight macros, one on each encoder. Each moves up to five parameters, on any track, by its own
 * depth: an OFFSET on top of what the track already plays (the sound, its locks, its LFOs). The
 * sound itself never changes: the offset is added to the modulated parameter mirror after
 * stock's modulation (link.c smp_mod_apply, the audio interrupt), and taken off again when the
 * macro returns to 0, PERF MUTE is on, or a target is changed.
 *
 * - [MOD] + [FX]: PERFORM (again, or NO: closed). A..H turn the macros; a pushed encoder (or
 *   YES on the last one turned) opens its MODULATION SETUP; FUNC + a pushed encoder puts that
 *   macro back to 0; FUNC + YES: PERF MUTE.
 * - MODULATION SETUP: five targets. A..E their DEPTH; LEFT / RIGHT the selected target; F its
 *   track, G its parameter (the track's LFO destinations, named as the LFO page names them);
 *   H the macro's value (a preview); H pushed: BIPOLAR (-64..+63) or not (0..127); YES: the
 *   macro's name (the stock NAME screen); FUNC + NO: the macro cleared; NO: back.
 * - Per project: a record in the +Drive's free range 0x6E0500..0x6E05FF (two copies a
 *   project, the newer wins, as microtuning's), written two seconds after the last change. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef signed char s8;

#define D __attribute__((section(".data")))

#define UI_TRACK (*(volatile u8 *)0x42431A6Cu)
#define NOW (*(volatile u32 *)0x4058E8D4u)
#define ACTIVE_PROJECT (*(volatile signed char *)0x405CD899u)
#define BLK_READ  ((int (*)(u32, u32, void *))0x4012C59Au)
#define BLK_WRITE ((int (*)(u32, u32, const void *))0x4012C780u)
#define BLK_READY (*(volatile u32 *)0x4461B68Cu)
#define BLK_SECTORS (*(volatile u32 *)0x4461B6B0u)

#define SET_PIXEL ((void (*)(void *, int, int, int))0x40113B90)
#define TEXT      ((void (*)(void *, u32, int, int, int, const char *, ...))0x4011545C)
#define FONT      0x44507ED8u
#define TITLE_FONT 0x44507EF8u                          /* MACHINE SEL's title (0x4005b820) */
#define LABEL_FONT 0x40291760u
#define LABEL_TEXT ((void (*)(void *, u32, int, int, int, int, const char *, const char *, ...))0x40115668u)
#define LABEL(c, x, y, fmt, ...) LABEL_TEXT((c), LABEL_FONT, (x), (y), 1, 0, 0, fmt, __VA_ARGS__)
#define CENTRED 2

/* the modulated parameter mirror, a voice slot's 101 u16 cells (value << 8 | fine) */
#define MIRROR_CELL(b, s) ((volatile u16 *)(0x800068E4u + 34u + 202u * (u32)(b) + 2u * (u32)(s)))
#define VOICE_SOUND(b) (*(u8 *volatile *)(0x800052A8u + 4u * (u32)(b)))

/* a track's parameter set and its destinations (as the LFO page's DEST: 0x400c2530) */
#define UI_A ((u32 (*)(void))0x4018A97Au)
#define UI_B ((u32 (*)(u32))0x4003E41Au)
#define PSET ((u32 (*)(u32, int))0x400312FEu)     /* (stock returns in d0: never a pointer type here) */
#define REC_GROUP ((int (*)(int))0x400DBCE8u)
#define GROUP_NAME ((u32 (*)(int))0x400DC3F0u)
#define PARAM_TABLE 0x401F7F94u
#define NSLOTS 101
extern u32 wr_lfo_mask_on(u32 trk, u32 rec);      /* page.c: by the track's own machine, not the active one's */
extern const char *wr_short_on(u32 trk, u32 rec);
extern int smp_pos_hi(int type, u32 id, int hi);        /* fmt.c: likewise the top of its range */

#define PF_AT 0x6E0500u
#define PF_END (PF_AT + 256u)
_Static_assert(PF_AT >= 0x6E0500u && PF_END <= 0x6E0600u, "the free range between the tunings and the bank lists");
#define PF_MAGIC 0x444E3250u                            /* 'DN2P' */
#define PF_VERSION 1u
#define PF_CHECK_AT 508u
#define PF_N 8
#define PF_T 5
#define PF_NAME 8
#define NO_TRK 0xFF

#define IT_KEY 0
#define IT_KNOB 1
#define F_PRESS 0x01
#define F_REPEAT 0x08
#define F_RELEASE 0x10
enum { K_FX = 5, K_MOD = 6, K_YES = 10, K_UP = 11, K_NO = 12, K_LEFT = 13, K_DOWN = 14, K_RIGHT = 15,
       K_FUNC = 17, K_ENC_A = 41, K_ENC_H = 48 };

#include "banks.h"
extern int smp_er_lock;
extern int smp_overlay_dirty;
extern int smp_func_held;
extern u32 smp_held_lo;
extern volatile u32 smp_pj_loads, smp_pj_news, smp_pj_last;
extern volatile int smp_pj_slot, smp_pj_newslot;
extern int rec_running(void);
extern void smp_knob(void *c, int x, int y, int v, int top, int dotted);   /* smp_page.c: the DT2's knob */
extern int smp_name_screen(const char *title, const char *text, int max, void (*done)(const char *));

/* -- the state ----------------------------------------------------------------------------- */

struct pf_target { u8 trk, slot; s8 depth; } __attribute__((packed));
struct pf_macro { char name[PF_NAME + 1]; u8 bip; s8 val; struct pf_target t[PF_T]; } __attribute__((packed));
_Static_assert(sizeof(struct pf_macro) == 26, "a macro: 26 bytes (scripts/emu_perform.py, ship_gate.py perform)");
struct pf_macro pf[PF_N] D;
/* v1.02 (the owner, 2026-12-13: "take perform out if we have to ... no crashing or exception errors"): two
 * testers hit an EXCEPTION in MODULATION SETUP on v0.96 that the emulator has not reproduced, so PERFORM is
 * switched off: [MOD] + [FX] opens nothing of ours (stock's own keys, as before v0.69), no macro offset reaches
 * a sound, and each project's macros record is still read and written as it was, so nothing is lost and
 * PERFORM can come back by setting PF_ON. The gate's perform and performrec steps check the off state. */
#define PF_ON 1                                 /* v1.14: back (the owner, 2026-12-20), with SETUP's names checked */
#if !PF_ON
u32 pf_off __attribute__((section(".data"), used)) = 1;   /* (the gate reads it: off) */
#endif
int pf_mute D = 0;
int pf_ui D = 0;                                /* 0 closed, 1 PERFORM, 2 MODULATION SETUP */
int pf_sel D = 0;                               /* the macro last turned / being set up */
int pf_col D = 0;                               /* SETUP's target */
int pf_owner D = -2;
u32 pf_opens D = 0, pf_frames D = 0, pf_writes D = 0, pf_reads D = 0, pf_bad D = 0;

/* what the interrupt applies: a list of (track, slot, offset), published as a pair of tables.
 * v0.76 (D4, 2026-11-25: a macro move jumped and zippered): the offset is in the cell's own
 * units (1/256 of a step, the cell's fine byte), not whole steps, and the interrupt glides the
 * applied offset to it (SLEW, below) instead of jumping: stock's smoother is before us, so a
 * move needs a smoother of its own */
struct pf_apply { u8 trk, slot; short pad; int off; int pad2; };   /* 12 bytes: an 8-byte stride is a
                                                                   * scaled index of 8, which the V4e lacks */
struct pf_pub { int n; struct pf_apply a[PF_N * PF_T]; };
struct pf_pub pf_tab[2] D;
volatile int pf_tsel D = 0;
volatile u32 pf_gen D = 0;                      /* each publish: the interrupt re-reads on a change */
/* the interrupt's own: what it last wrote into each cell, and what was there before it */
static u16 wrote[PF_N * PF_T][16] D;            /* v0.70: per voice (the mirror's blocks are voices) */
static u16 base[PF_N * PF_T][16] D;
static u16 held[PF_N * PF_T] D;                 /* bit v: voice v's cell holds our offset now */
static struct pf_apply live[PF_N * PF_T] D;
static int cur[PF_N * PF_T] D;                  /* v0.76: the offset applied now, gliding to live[i].off */
static int ncur[PF_N * PF_T] D;
/* the glide: each frame an eighth of the way left (at least what is left under 8: 1/32 of a
 * step), so a jump of a whole range settles in about 50 frames (some 35 ms) with no steps in it */
#define SLEW 8
static int glide(int c, int target)
{
    int d = target - c, st = d / SLEW;
    return c + (st ? st : d);
}
static int nlive D = 0;
static u32 seen_gen D = 0xFFFFFFFFu;

static int dirty D = 0;
static u32 dirty_at D = 0;
static u32 seen_loads D = 0, seen_news D = 0;
static u32 owner_seq D = 0;
static int owner_copy D = 1;
static u8 rec[512] D = {0};

/* v1.21 (the owner, 2026-12-27: "recording Perform moves into a pattern"): in LIVE RECORDING a macro turned on PERFORM is
 * written as ordinary parameter locks on its targets, by stock's own routine for a knob turned then (plans in the bench,
 * PERFORM-RECORDING.md). A lock holds the sound's own value plus what the move has added since the macro was taken hold of:
 * where it stood before (from) still sounds on playback, and other macros too. Once it has not been turned for REC_REST the
 * macro goes back to where it stood, so what is heard next is what the pattern plays, never the move twice. */
#define LIVE_LOCK ((u32 (*)(u32, u32, u32, u32))0x4003F1AEu)     /* (owner, track, record id, value << 8 | fine): the step now playing */
#define LIVE_ON   ((u32 (*)(u32))0x40055DECu)                    /* plays with LIVE RECORDING on (a byte) */
#define SEQ_OBJ   ((u32 (*)(void))0x4018AFC4u)
#define REC_SLOT  ((int (*)(u32))0x400DBCC4u)                    /* a record id's parameter slot */
#define TRACK_STEP(t) (*(volatile u8 *)(0x42C5A984u + (u32)(t)))
#define KIT_NOW   (*(volatile u32 *)0x800052A0u)
#define SOUND_AT(t) (KIT_NOW + 52u + 1163u * (u32)(t))
#define REC_REST  375u                                          /* a quarter second: about two steps at 120 */
#define REC_AGAIN 90u                                           /* the same step again at most every 60 ms */
static u8 h_on[PF_N] D = {0};                   /* a macro in hand: turned while recording (parallel arrays: no 8-byte stride) */
static s8 h_from[PF_N] D = {0};
static u32 h_at[PF_N] D = {0};
static u8 rl_step[PF_N][PF_T] D = {{0}};
static u16 rl_val[PF_N][PF_T] D = {{0}};
static u32 rl_at[PF_N][PF_T] D = {{0}};
static int rl_next D = 0;
u32 pf_locks D = 0;                             /* (the gate's: locks written) */

static int live_on(void) { return (LIVE_ON(SEQ_OBJ()) & 0xFFu) != 0; }

static int clamp(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
static int inited D = 0;

static void reset(void)
{
    inited = 1;
    for (int m = 0; m < PF_N; m++) {
        h_on[m] = 0;
        for (int k = 0; k <= PF_NAME; k++)
            pf[m].name[k] = 0;
        pf[m].bip = 0;
        pf[m].val = 0;
        for (int k = 0; k < PF_T; k++) {
            pf[m].t[k].trk = NO_TRK;
            pf[m].t[k].slot = 0;
            pf[m].t[k].depth = 0;
        }
    }
    pf_mute = 0;
}

/* the macros' offsets into the idle table, then flip (the interrupt takes it at its next frame) */
void pf_publish(void)
{
    struct pf_pub *p = &pf_tab[pf_tsel ^ 1];
    int n = 0;
    for (int m = 0; PF_ON && m < PF_N; m++)
        for (int k = 0; k < PF_T; k++) {
            const struct pf_target *t = &pf[m].t[k];
            if (t->trk >= 16 || t->slot >= NSLOTS || !t->depth)
                continue;
            int off = pf_mute ? 0 : pf[m].bip ? t->depth * pf[m].val * 256 / 64 : t->depth * pf[m].val * 256 / 127;
            int j = 0;                          /* one entry a cell: two macros on one add */
            while (j < n && !(p->a[j].trk == t->trk && p->a[j].slot == t->slot))
                j++;
            if (j == n) {
                p->a[n].trk = t->trk;
                p->a[n].slot = t->slot;
                p->a[n].pad = 0;
                p->a[n].pad2 = 0;
                p->a[n].off = 0;
                n++;
            }
            p->a[j].off += off;
        }
    p->n = n;
    pf_tsel ^= 1;
    pf_gen++;                                   /* (two publishes between frames: still seen) */
}

void pf_mark(void)                              /* (a change to be written; the gate's too) */
{
    dirty = 1;
    dirty_at = NOW;
}

static void changed(void)
{
    pf_publish();
    dirty = 1;
    dirty_at = NOW;
    smp_overlay_dirty = 1;
}

/* the audio interrupt, after stock's modulation (link.c smp_mod_apply): each cell a macro moves
 * gets its offset on top of what stock put there. The mirror's blocks are VOICES (202 bytes a
 * voice; link.c MIRROR_CELL: the sound on voice b at 0x800052A8 + 4 b), and with the DN2's voice
 * allocation a track's notes play on any of them: so a target on track t moves the cell of every
 * voice the ColdFire's voice -> track table (0x80005308, link.c SLOT_TRACK) gives to t, and puts
 * back the cell of a voice that has gone to another track. (v0.69 took block t for track t:
 * right only while voice t played track t, so a macro moved the wrong track or nothing, and
 * worked "on some trigs" -- Dubmaster, 2026-11-22. The emulator's tracks each sat on their own
 * voice.) A cell stock has not rewritten since (it still holds what we wrote) gets the offset on
 * top of what was there before us, so it never piles up. */
#define VOICE_TRACK ((volatile u32 *)0x80005308u)

static void put_back_voice(int i, int v)
{
    if (held[i] >> v & 1u) {
        volatile u16 *cell = MIRROR_CELL(v, live[i].slot);
        if (*cell == wrote[i][v])
            *cell = base[i][v];
        held[i] &= (u16)~(1u << v);
    }
}

static void put_back(int i)
{
    u32 h = held[i];
    for (int v = 0; h; v++, h >>= 1)
        if (h & 1u)
            put_back_voice(i, v);
}

/* audit F60: this ran sixteen voices a target every frame, targets at rest included: 17,500 instructions a frame
 * for forty targets with every macro at 0, on top of an interrupt of about 40,300. Now each track's voices are
 * found once a frame and a target walks only its own (and those it still holds): the same cells, the same values */
static __attribute__((noinline)) void pf_apply_active(void)
{
    int s = pf_tsel;
    u32 g = pf_gen;
    if (g != seen_gen) {                       /* a new table: cells no longer moved as they were */
        const struct pf_pub *p = &pf_tab[s];
        int same = p->n == nlive;
        for (int i = 0; same && i < nlive; i++)
            same = p->a[i].trk == live[i].trk && p->a[i].slot == live[i].slot;
        if (same)                              /* a macro turned: the same cells, new offsets */
            for (int i = 0; i < nlive; i++)
                live[i].off = p->a[i].off;
        else {
            for (int i = 0; i < p->n; i++) {     /* a cell still moved keeps its glide */
                ncur[i] = 0;
                for (int j = 0; j < nlive; j++)
                    if (live[j].trk == p->a[i].trk && live[j].slot == p->a[i].slot) {
                        ncur[i] = cur[j];
                        break;
                    }
            }
            for (int i = 0; i < nlive; i++)
                put_back(i);
            nlive = p->n;
            for (int i = 0; i < nlive; i++) {
                live[i].trk = p->a[i].trk;      /* (field by field: a 12-byte copy is a memcpy call) */
                live[i].slot = p->a[i].slot;
                live[i].off = p->a[i].off;
                cur[i] = ncur[i];
            }
        }
        seen_gen = g;
    }
    if (!nlive)
        return;
    u16 of[16];                                 /* each track's voices, a bit each */
    for (int t = 0; t < 16; t++)
        of[t] = 0;
    for (int v = 0; v < 16; v++) {
        u32 t = VOICE_TRACK[v];
        if (t < 16u && VOICE_SOUND(v))
            of[t] |= (u16)(1u << v);
    }
    for (int i = 0; i < nlive; i++) {
        int off = cur[i];
        if (off != live[i].off)
            off = cur[i] = glide(off, live[i].off);
        u32 mine = off ? of[live[i].trk & 15] : 0, gone = held[i] & ~mine;
        for (int v = 0; gone; v++, gone >>= 1)
            if (gone & 1u)
                put_back_voice(i, v);
        volatile u16 *cell = MIRROR_CELL(0, live[i].slot);
        for (int v = 0; mine; v++, mine >>= 1, cell += 101) {
            if (!(mine & 1u))
                continue;
            u16 now = *cell;
            u16 was = (held[i] >> v & 1u) && now == wrote[i][v] ? base[i][v] : now;
            int nv = clamp((int)was + off, 0, 0x7FFF);
            *cell = (u16)nv;
            base[i][v] = was;
            wrote[i][v] = (u16)nv;
            held[i] |= (u16)(1u << v);
            pf_frames++;
        }
    }
}

void pf_apply(void)
{
    /* A new publication must retire old offsets even when its target list is empty.
     * Keep the active body's register saves out of an unchanged, empty frame. */
    if (pf_gen != seen_gen || nlive)
        pf_apply_active();
}

/* -- the record ---------------------------------------------------------------------------- */

static u32 csum(const u8 *p, u32 n)
{
    u32 a = 1, b = 0;
    for (u32 k = 0; k < n; k++) {
        a += p[k];
        b += a;
    }
    return b << 16 ^ a;
}
static u32 be32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
static void put32(u8 *p, u32 v) { p[0] = (u8)(v >> 24); p[1] = (u8)(v >> 16); p[2] = (u8)(v >> 8); p[3] = (u8)v; }
static u32 sector_of(int p, int c) { return PF_AT + 2u * (u32)p + (u32)c; }
static int ready(void) { return BLK_READY && BLK_SECTORS >= PF_END; }
#define M_AT(m) (20 + 28 * (m))                 /* a macro: its name (8), BIPOLAR, value, 5 x (trk, slot, depth) */

static u32 copy_read(int p, int c)
{
    u32 s = sector_of(p, c);
    if (!ready() || s < PF_AT || s >= PF_END || BLK_READ(s, 512u, rec))
        return 0;
    pf_reads++;
    if (be32(rec) != PF_MAGIC || be32(rec + 4) != PF_VERSION || be32(rec + 8) != (u32)p
        || be32(rec + PF_CHECK_AT) != (csum(rec, PF_CHECK_AT) ^ 0x50455246u)) {
        if (be32(rec) == PF_MAGIC)
            pf_bad++;
        return 0;
    }
    for (int m = 0; m < PF_N; m++) {
        const u8 *q = rec + M_AT(m);
        for (int k = 0; k < PF_NAME; k++)
            if (q[k] && (q[k] < ' ' || q[k] > '~'))
                return 0;
        if (q[8] > 1 || (q[8] ? ((s8)q[9] < -64 || (s8)q[9] > 63) : (s8)q[9] < 0))
            return 0;
        for (int k = 0; k < PF_T; k++) {
            const u8 *t = q + 10 + 3 * k;
            if ((t[0] >= 16 && t[0] != NO_TRK) || t[1] >= NSLOTS || (s8)t[2] < -64 || (s8)t[2] > 63)
                return 0;
        }
    }
    return be32(rec + 12);
}

static int load(int p, int apply)
{
    u32 s0 = copy_read(p, 0), s1 = copy_read(p, 1), best = s0;
    int c = 0;
    if (s1 > best) {
        best = s1;
        c = 1;
    }
    owner_seq = best;
    owner_copy = best ? c : 1;
    if (!best || !apply)
        return best != 0;
    if (c == 0)
        copy_read(p, 0);
    pf_mute = rec[16] & 1;
    for (int m = 0; m < PF_N; m++) {
        const u8 *q = rec + M_AT(m);
        for (int k = 0; k < PF_NAME; k++)
            pf[m].name[k] = (char)q[k];
        pf[m].name[PF_NAME] = 0;
        pf[m].bip = q[8];
        pf[m].val = (s8)q[9];
        for (int k = 0; k < PF_T; k++) {
            pf[m].t[k].trk = q[10 + 3 * k];
            pf[m].t[k].slot = q[11 + 3 * k];
            pf[m].t[k].depth = (s8)q[12 + 3 * k];
        }
    }
    pf_publish();
    return 1;
}

static int store(int p)
{
    if (p < 0 || p > 127 || smp_er_lock || !ready())
        return -1;
    for (u32 k = 0; k < 512u; k++)
        rec[k] = 0;
    put32(rec, PF_MAGIC);
    put32(rec + 4, PF_VERSION);
    put32(rec + 8, (u32)p);
    put32(rec + 12, owner_seq + 1u);
    rec[16] = (u8)(pf_mute & 1);
    for (int m = 0; m < PF_N; m++) {
        u8 *q = rec + M_AT(m);
        for (int k = 0; k < PF_NAME; k++)
            q[k] = (u8)pf[m].name[k];
        q[8] = pf[m].bip;
        q[9] = (u8)pf[m].val;
        for (int k = 0; k < PF_T; k++) {
            q[10 + 3 * k] = pf[m].t[k].trk;
            q[11 + 3 * k] = pf[m].t[k].slot;
            q[12 + 3 * k] = (u8)pf[m].t[k].depth;
        }
    }
    put32(rec + PF_CHECK_AT, csum(rec, PF_CHECK_AT) ^ 0x50455246u);
    int c = owner_copy ^ 1;
    u32 s = sector_of(p, c);
    if (s < PF_AT || s >= PF_END || BLK_WRITE(s, 512u, rec))
        return -1;
    owner_seq++;
    owner_copy = c;
    pf_writes++;
    return 0;
}

static int is_default(void)
{
    if (pf_mute)
        return 0;
    for (int m = 0; m < PF_N; m++) {
        if (pf[m].name[0] || pf[m].bip || pf[m].val)
            return 0;
        for (int k = 0; k < PF_T; k++)
            if (pf[m].t[k].trk != NO_TRK)
                return 0;
    }
    return 1;
}

static int active(void)
{
    int a = ACTIVE_PROJECT;
    return a >= 0 && a < 128 ? a : -1;
}

/* the UI loop (rec_poll): follow the project, write a change once it has settled */
static void pf_record(void);
void pf_poll(void)
{
    pf_record();                                /* (needs no +Drive) */
    if (!ready())
        return;
    if (pf_owner == -2) {
        seen_loads = smp_pj_loads;
        seen_news = smp_pj_news;
        pf_owner = active();
        reset();
        if (pf_owner >= 0)
            load(pf_owner, 1);
        pf_publish();
        return;
    }
    u32 L = smp_pj_loads, N = smp_pj_news;
    if (L != seen_loads || N != seen_news) {
        seen_loads = L;
        seen_news = N;
        if (dirty && pf_owner >= 0)
            store(pf_owner);
        dirty = 0;
        int isnew = smp_pj_last == 2;
        int s = isnew ? smp_pj_newslot : smp_pj_slot;
        pf_owner = s >= 0 && s < 128 ? s : -1;
        reset();
        if (pf_owner >= 0) {
            int found = load(pf_owner, !isnew);
            if (isnew && found) {
                dirty = 1;
                dirty_at = NOW;
            }
        }
        pf_publish();
        pf_ui = 0;
        smp_overlay_dirty = 1;
        return;
    }
    int act = active();
    if (act != pf_owner) {
        pf_owner = act;
        if (act >= 0 && (load(act, 0) || !is_default())) {
            dirty = 1;
            dirty_at = NOW;
        }
    }
    if (dirty && pf_owner >= 0 && NOW - dirty_at > 3000u && !rec_running()) {
        if (store(pf_owner) == 0)
            dirty = 0;
        else
            dirty_at = NOW;
    }
}

/* -- names --------------------------------------------------------------------------------- */

static void *pset(int t) { return (void *)PSET(UI_B(UI_A()), t); }

/* v1.14 (Q-D-20/21: two EXCEPTIONs in MODULATION SETUP, one with the screen full of random letters,
 * neither reproduced): nothing this screen reads from another track's parameter set is trusted. A set
 * is called through its vtable only when the set, the vtable and the function are where the OS keeps
 * them; a name is shown only when it is a short, NUL-ended, printable string in RAM, else "--".
 * The cause of both (audit F59): the set's name function (vtable +0x58) returns a std::string by value,
 * through the address the caller puts in %a0 (stock's LFO page: 0x400c2626), which a C call cannot give.
 * Called as a C function, %a0 was the function's own address: it wrote the new string's pointer over its
 * first instruction (0x40036a06) and answered that address, so SETUP drew the pointer's bytes ("random
 * letters") and the next call ran them. Only a MIDI track's CC values (records 168..183, VAL1..VAL16) asked
 * it. Never call it from C: every record is named by the record's own name. */
#define IN_RAM(a) ((u32)(a) >= 0x40000000u && (u32)(a) < 0x48000000u)
static int code_ok(u32 f)
{
    return !(f & 1u) && ((f >= 0x40000400u && f < 0x40320000u) || (f >= 0x46700000u && f < 0x46B00000u));
}
u32 pf_refused D = 0;                           /* (the gate's: calls and names refused) */
static void *vfn(void *set, u32 off)
{
    if (!set || ((u32)set & 1u) || !IN_RAM(set)) {
        pf_refused++;
        return 0;
    }
    u32 vt = *(volatile u32 *)set;
    if ((vt & 1u) || !IN_RAM(vt)) {
        pf_refused++;
        return 0;
    }
    u32 f = *(volatile u32 *)(vt + off);
    if (!code_ok(f)) {
        pf_refused++;
        return 0;
    }
    return (void *)f;
}

static int slot_rid(void *set, int slot)
{
    if (slot < 0 || slot >= NSLOTS)
        return 0;
    int (*f)(void *, int) = (int (*)(void *, int))vfn(set, 0x50);
    return f ? f(set, slot) : 0;
}

/* a name shown: at most N printable characters of a NUL-ended string of at most 24, in RAM; else "--" */
static void safe_name(const char *p, char *o, int n)
{
    o[0] = '-';
    o[1] = '-';
    o[2] = 0;
    if (!p || !IN_RAM(p) || !IN_RAM(p + 24))
        goto refused;
    int len = 0;
    while (len < 24 && p[len])
        if (p[len] < ' ' || p[len] > '~')
            goto refused;
        else
            len++;
    if (len >= 24)
        goto refused;
    int k = 0;
    for (; k < n && k < len; k++)
        o[k] = p[k];
    o[k] = 0;
    if (!k) {
        o[0] = 0;                               /* an empty name stays empty */
    }
    return;
refused:
    pf_refused++;
}

u32 pf_dbg[4] D = {0};                          /* (the gate's: the set, a slot, its record, its mask) */
static int dest_ok(int trk, void *set, int slot)
{
    int rid = slot_rid(set, slot);
    pf_dbg[0] = (u32)set;
    pf_dbg[1] = (u32)slot;
    pf_dbg[2] = (u32)rid;
    pf_dbg[3] = rid > 0 && rid < 321 ? wr_lfo_mask_on((u32)trk, (u32)rid) : 0xFFFFFFFFu;
    return rid > 0 && rid < 321 && (wr_lfo_mask_on((u32)trk, (u32)rid) & 0x200u);
}

/* the target's two lines, as the LFO page's DEST names them (G and N: 5 bytes each) */
static void dest_names(int trk, int slot, char *g, char *n)
{
    g[0] = 0;
    n[0] = '-';
    n[1] = '-';
    n[2] = 0;
    if (trk < 0 || trk >= 16 || slot < 0 || slot >= NSLOTS)
        return;
    void *set = pset(trk);
    int rid = slot_rid(set, slot);
    if (rid <= 0 || rid >= 321)
        return;
    safe_name(rid == 19 ? (const char *)0x40218572u : (const char *)GROUP_NAME(REC_GROUP(rid)), g, 4);
    if (g[0] == '-' && g[1] == '-')
        g[0] = 0;
    if (rid >= 177 && rid <= 183) {             /* VAL10..VAL16: four characters would all read VAL1 */
        n[0] = 'V';
        n[1] = 'L';
        n[2] = '1';
        n[3] = (char)('0' + rid - 177);
        n[4] = 0;
        return;
    }
    safe_name(wr_short_on((u32)trk, (u32)rid), n, 4);
    if (!n[0]) {
        n[0] = '-';
        n[1] = '-';
        n[2] = 0;
    }
}

/* the next of the track's destinations from SLOT in direction D (wrapping); SLOT itself if none */
static int dest_step(int trk, int slot, int d)
{
    void *set = pset(trk);
    if (!set)
        return slot;
    for (int k = 1; k <= NSLOTS; k++) {
        int s = ((slot + d * k) % NSLOTS + NSLOTS) % NSLOTS;
        if (dest_ok(trk, set, s))
            return s;
    }
    return slot;
}

static void letter_name(int m, char *o)          /* the macro's name, or its letter */
{
    if (pf[m].name[0]) {
        int k = 0;
        for (; k < PF_NAME && pf[m].name[k]; k++)
            o[k] = pf[m].name[k];
        while (k > 0 && o[k - 1] == ' ')
            k--;
        o[k] = 0;
        if (k)
            return;
    }
    o[0] = (char)('A' + m);
    o[1] = 0;
}

/* -- the screens (y counts from the bottom, as the panel's) -------------------------------- */

static void px(void *c, int x, int y, int on) { if (x >= 0 && x < 128 && y >= 0 && y < 64) SET_PIXEL(c, x, y, on); }
static void fillv(void *c, int x0, int y0, int x1, int y1, int on)
{
    for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
            px(c, x, y, on);
}
static void rbox(void *c, int x0, int y0, int x1, int y1, int dotted)   /* corners cut, as the DT2's */
{
    for (int x = x0 + 1; x < x1; x++)
        if (!dotted || !((x - x0) & 1)) { px(c, x, y0, 1); px(c, x, y1, 1); }
    for (int y = y0 + 1; y < y1; y++)
        if (!dotted || !((y - y0) & 1)) { px(c, x0, y, 1); px(c, x1, y, 1); }
}
static void invert(void *c, int x0, int y0, int x1, int y1)
{
    const int *cv = (const int *)c;
    u32 *bits = (u32 *)cv[4];
    for (int x = x0; x <= x1; x++)
        for (int y = y0; y <= y1; y++)
            if (x >= 0 && y >= 0 && x < cv[1] && y < cv[2])
                bits[x * cv[3] + (y >> 5)] ^= 0x80000000u >> (y & 31);
}

#define CELL_X(k) (21 + 26 * (k))               /* the stock pages' cells, as smp_page.c */
#define TOP_Y 34
#define BOT_Y 7

/* the title bar, as stock's: its text drawn, then the bar inverted round it (black on white) */
static void title(void *c, const char *left, const char *right)
{
    TEXT(c, TITLE_FONT, 2, 56, 0, "%s", left);
    if (right && right[0])
        LABEL(c, 104, 57, "%s", right);
    invert(c, 0, 55, 127, 63);
}

static void draw_page(void *c)
{
    char nm[PF_NAME + 2];
    letter_name(pf_sel, nm);
    char right[24];
    int v = pf[pf_sel].val;
    {   /* "B:BIG DROP", or "B" unnamed */
        int k = 0;
        right[k++] = (char)('A' + pf_sel);
        if (pf[pf_sel].name[0]) {
            right[k++] = ':';
            for (int j = 0; nm[j] && k < 11; j++)
                right[k++] = nm[j];
        }
        right[k] = 0;
    }
    title(c, pf_mute ? "PERFORM  MUTED" : "PERFORM", right);
    /* the left column: the selected macro's value, as stock's LEV fader */
    rbox(c, 1, 8, 15, 50, 0);
    LABEL(c, 8, 44, "%c", 'A' + pf_sel);
    {
        int h = pf[pf_sel].bip ? (v + 64) * 30 / 127 : v * 30 / 127;
        if (pf[pf_sel].bip) {
            int mid = 10 + 15;
            fillv(c, 4, mid, 12, mid, 1);
            if (v > 0)
                fillv(c, 6, mid, 10, mid + v * 15 / 64, 1);
            else if (v < 0)
                fillv(c, 6, mid + v * 15 / 64, 10, mid, 1);
        } else if (h > 0)
            fillv(c, 5, 10, 11, 10 + h, 1);
    }
    LABEL(c, 8, 1, "%d", v);
    for (int m = 0; m < PF_N; m++) {
        int x = CELL_X(m & 3), y = m < 4 ? TOP_Y : BOT_Y;
        int top = pf[m].bip ? 127 : 127, val = pf[m].bip ? pf[m].val + 64 : pf[m].val;
        int used = 0;
        for (int k = 0; k < PF_T; k++)
            used |= pf[m].t[k].trk != NO_TRK;
        smp_knob(c, x, y, val, top, !used || pf_mute);   /* dotted: nothing assigned, or muted */
        letter_name(m, nm);
        LABEL(c, x + 12, y - 7, "%.4s", nm);
        if (m == pf_sel)
            invert(c, x - 1, y - 8, x + 24, y + 19);
    }
}

static void draw_setup(void *c)
{
    char nm[PF_NAME + 2];
    struct pf_macro *M = &pf[pf_sel];
    letter_name(pf_sel, nm);
    char t[20];
    {
        int k = 0;
        t[k++] = (char)('A' + pf_sel);
        if (M->name[0]) {
            t[k++] = ':';
            for (int j = 0; nm[j] && k < 9; j++)
                t[k++] = nm[j];
        }
        t[k] = 0;
    }
    title(c, "MODULATION SETUP", t);
    /* the left column: BIPOLAR or not, and the macro's value as a bar (the A4's) */
    LABEL(c, 7, 46, "%s", M->bip ? "+-" : "0+");
    rbox(c, 1, 8, 13, 42, 0);
    {
        int v = M->val;
        if (M->bip) {
            int mid = 25;
            fillv(c, 3, mid, 11, mid, 1);
            if (v > 0) fillv(c, 4, mid, 10, mid + v * 15 / 64, 1);
            else if (v < 0) fillv(c, 4, mid + v * 15 / 64, 10, mid, 1);
        } else if (v > 0)
            fillv(c, 4, 10, 10, 10 + v * 30 / 127, 1);
        LABEL(c, 7, 1, "%d", v);
    }
    /* five columns: the track, the parameter's two lines, its depth's knob and number */
    for (int k = 0; k < PF_T; k++) {
        int x0 = 17 + 22 * k, cx = x0 + 11;
        const struct pf_target *tg = &M->t[k];
        if (k)
            for (int y = 2; y < 53; y += 2)
                px(c, x0, y, 1);                /* the dotted dividers */
        char g[6], n[6];
        if (tg->trk >= 16) {
            LABEL(c, cx, 46, "%s", "--");
        } else {
            LABEL(c, cx, 46, "T%d", tg->trk + 1);
            dest_names(tg->trk, tg->slot, g, n);
            LABEL(c, cx, 38, "%s", g);
            LABEL(c, cx, 31, "%s", n);
            smp_knob(c, cx - 12, 9, tg->depth + 64, 127, 0);
            LABEL(c, cx, 1, "%d", tg->depth);
        }
        if (k == pf_col)
            invert(c, x0 + 1, 44, x0 + 21, 52);
    }
}

static void init(void)
{
    if (!inited) {                              /* (before the +Drive is up: eight empty macros) */
        reset();
        pf_publish();
    }
}

void pf_draw(void *c)
{
    init();
    if (pf_sel < 0 || pf_sel >= PF_N)           /* v1.14: never an index outside the tables */
        pf_sel = 0;
    if (pf_col < 0 || pf_col >= PF_T)
        pf_col = 0;
    fillv(c, 0, 0, 127, 63, 0);
    if (pf_ui == 2)
        draw_setup(c);
    else
        draw_page(c);
}

int pf_visible(void) { return pf_ui != 0; }

/* -- the keys and knobs (smp_ui_pop) ------------------------------------------------------- */

static u32 eaten D = 0;
static u32 eaten_hi D = 0;                      /* the encoders' pushes, codes 41..48 */
static int f_acc D = 0, g_acc D = 0;

static void named(const char *n)
{
    struct pf_macro *M = &pf[pf_sel];
    int k = 0;
    for (; k < PF_NAME && n && n[k]; k++)       /* v1.14: printable only (the record refuses others) */
        M->name[k] = n[k] >= ' ' && n[k] <= '~' ? n[k] : ' ';
    while (k > 0 && M->name[k - 1] == ' ')
        k--;
    for (; k <= PF_NAME; k++)
        M->name[k] = 0;
    changed();
}

static void open_setup(int m)
{
    pf_sel = m;
    pf_col = 0;
    pf_ui = 2;
    smp_overlay_dirty = 1;
}

static void knob(int k, int d)
{
    if (pf_sel < 0 || pf_sel >= PF_N || pf_col < 0 || pf_col >= PF_T)
        return;
    struct pf_macro *M = &pf[pf_sel];
    if (pf_ui == 1) {                           /* A..H: the macros */
        if (k < 1 || k > 8)
            return;
        struct pf_macro *X = &pf[k - 1];
        pf_sel = k - 1;
        if (!pf_mute && live_on()) {
            if (!h_on[k - 1]) {
                h_on[k - 1] = 1;
                h_from[k - 1] = X->val;
                for (int j = 0; j < PF_T; j++)
                    rl_step[k - 1][j] = 0xFF;
            }
            h_at[k - 1] = NOW;
        }
        X->val = (s8)(X->bip ? clamp(X->val + d, -64, 63) : clamp(X->val + d, 0, 127));
        changed();
        return;
    }
    struct pf_target *t = &M->t[pf_col];
    if (k >= 1 && k <= 5) {                     /* A..E: the five depths */
        struct pf_target *u = &M->t[k - 1];
        if (u->trk == NO_TRK)
            return;
        u->depth = (s8)clamp(u->depth + d, -64, 63);
    } else if (k == 6) {                        /* F: the selected target's track (two detents a step) */
        f_acc += d;
        if (f_acc > -2 && f_acc < 2)
            return;
        int step = f_acc > 0 ? 1 : -1;
        f_acc = 0;
        int tr = t->trk == NO_TRK ? (step > 0 ? 0 : -1) : t->trk + step;
        if (tr < 0 || tr > 15) {
            t->trk = NO_TRK;
            t->depth = 0;
        } else {
            t->trk = (u8)tr;
            void *set = pset(tr);
            if (!set || !dest_ok(tr, set, t->slot))
                t->slot = (u8)dest_step(tr, t->slot, 1);
        }
    } else if (k == 7) {                        /* G: its parameter */
        if (t->trk == NO_TRK)
            return;
        g_acc += d;
        if (g_acc > -2 && g_acc < 2)
            return;
        int step = g_acc > 0 ? 1 : -1;
        g_acc = 0;
        t->slot = (u8)dest_step(t->trk, t->slot, step);
    } else if (k == 8) {                        /* H: the macro's value (a preview) */
        M->val = (s8)(M->bip ? clamp(M->val + d, -64, 63) : clamp(M->val + d, 0, 127));
    } else
        return;
    changed();
}

static int off_of(const struct pf_macro *M, int depth, int val)      /* pf_publish's, in 1/256 of a step */
{
    return M->bip ? depth * val * 256 / 64 : depth * val * 256 / 127;
}

/* the UI loop, each pass: at most one lock (stock's routine takes about 200,000 instructions) */
static void pf_record(void)
{
    u32 any = 0;
    for (int m = 0; m < PF_N; m++)
        any |= h_on[m];
    if (!any)
        return;
    int on = !pf_mute && live_on();
    for (int m = 0; m < PF_N; m++)
        if (h_on[m] && (!on || NOW - h_at[m] > REC_REST)) {
            h_on[m] = 0;
            if (pf[m].val != h_from[m]) {
                pf[m].val = h_from[m];
                changed();
            }
        }
    if (!on || !KIT_NOW)
        return;
    for (int n = 0; n < PF_N * PF_T; n++) {
        int i = rl_next;
        rl_next = i + 1 < PF_N * PF_T ? i + 1 : 0;
        int m = i / PF_T, k = i % PF_T;
        const struct pf_macro *M = &pf[m];
        const struct pf_target *t = &M->t[k];
        if (!h_on[m] || t->trk >= 16 || t->slot >= NSLOTS || !t->depth)
            continue;
        if (*(volatile signed char *)(SOUND_AT(t->trk) + 0xDEu) == 4)       /* a MIDI track: not recorded */
            continue;
        int was = *(volatile u16 *)(SOUND_AT(t->trk) + 20u + 2u * t->slot);
        int sum = 0;                            /* every macro in hand on this cell, once */
        int first = 1;
        for (int a = 0; a < PF_N; a++)
            for (int b = 0; h_on[a] && b < PF_T; b++)
                if (pf[a].t[b].trk == t->trk && pf[a].t[b].slot == t->slot) {
                    sum += off_of(&pf[a], pf[a].t[b].depth, pf[a].val) - off_of(&pf[a], pf[a].t[b].depth, h_from[a]);
                    if (a * PF_T + b < i && pf[a].t[b].depth)
                        first = 0;
                }
        if (!first)
            continue;
        void *set = pset(t->trk);
        if (!set || !dest_ok(t->trk, set, t->slot))
            continue;
        int rid = slot_rid(set, t->slot);
        if (rid <= 0 || rid > 320 || REC_SLOT((u32)rid) != t->slot)
            continue;
        /* in whole steps, as the knob turns, and never outside the parameter's own range (its record's minimum and
         * maximum, value << 8): a lock out of range would be stored. The low byte stays the sound's own: a sample
         * track's SAMP keeps its bank there; elsewhere it is the fine part, dropped where it would pass the maximum */
        const volatile int *R = (const volatile int *)(PARAM_TABLE + 60u * (u32)rid);
        int ty = *(volatile signed char *)(SOUND_AT(t->trk) + 0xDEu);
        int top = smp_pos_hi(ty, (u32)rid, R[3]), lo = R[2] >> 8, hi = top >> 8;
        if (hi <= lo)
            continue;
        int whole = clamp((was >> 8) + ((sum + 128) >> 8), lo, hi);
        u16 v = (u16)(whole << 8 | (was & 0xFF));
        if ((int)v > top && !(t->slot == 43 && smp_type_samples(ty)))
            v = (u16)(whole << 8);
        if (rl_step[m][k] == 0xFF && whole == was >> 8)      /* (Q-D-63) the move is not yet a whole step: no lock that says nothing */
            continue;
        u8 st = TRACK_STEP(t->trk);
        if (st == rl_step[m][k] && (v == rl_val[m][k] || NOW - rl_at[m][k] < REC_AGAIN))
            continue;
        rl_step[m][k] = st;
        rl_val[m][k] = v;
        rl_at[m][k] = NOW;
        LIVE_LOCK(UI_A(), t->trk, (u32)rid, v);
        pf_locks++;
        return;
    }
}

static int held_both(u32 code)
{
    u32 other = code == K_FX ? K_MOD : K_FX;
    return (smp_held_lo >> other & 1u) != 0;
}

int pf_pop(u8 *it)                              /* 1: the item was ours */
{
    u32 code = (u32)it[4] << 24 | (u32)it[5] << 16 | (u32)it[6] << 8 | it[7];
    u32 flags = (u32)it[8] << 24 | (u32)it[9] << 16 | (u32)it[10] << 8 | it[11];
    int down = (flags & F_PRESS) && !(flags & F_RELEASE);
    int fresh = down && !(flags & F_REPEAT);
    init();
    if (it[0] == IT_KEY && code < 32 && code != K_FUNC && (eaten >> code & 1u)) {
        if (!down)
            eaten &= ~(1u << code);
        return 1;
    }
    if (it[0] == IT_KEY && code >= K_ENC_A && code <= K_ENC_H && (eaten_hi >> (code - K_ENC_A) & 1u)) {
        if (!down)
            eaten_hi &= ~(1u << (code - K_ENC_A));
        return 1;
    }
    if (!PF_ON) {                               /* v1.02: off; nothing of ours is ever up */
        pf_ui = 0;
        return 0;
    }
    /* [MOD] + [FX] (either held, the other pressed): PERFORM, or closed if it is up */
    if (it[0] == IT_KEY && (code == K_FX || code == K_MOD) && fresh && held_both(code)) {
        eaten |= 1u << code;
        if (pf_ui)
            pf_ui = 0;
        else {
            pf_ui = 1;
            pf_opens++;
        }
        smp_overlay_dirty = 1;
        return 1;
    }
    if (!pf_ui)
        return 0;
    if (it[0] == IT_KEY && (code == K_MOD || code == K_FX)) {
        if (fresh)                              /* [MOD] or [FX] alone while it is up: kept, it may */
            eaten |= 1u << code;                /* be the start of [MOD] + [FX] (which closes it) */
        return 1;
    }
    if (it[0] == IT_KEY && down && code >= 1 && code <= 8) {
        pf_ui = 0;                              /* another page key: stock's, and ours closes */
        smp_overlay_dirty = 1;
        return 0;
    }
    if (it[0] == IT_KNOB) {
        knob((int)code, (signed char)it[8]);
        return 1;
    }
    if (it[0] != IT_KEY || code == K_FUNC)
        return 0;
    if (code >= K_ENC_A && code <= K_ENC_H) {   /* an encoder pushed */
        if (fresh) {
            eaten_hi |= 1u << (code - K_ENC_A);
            int k = (int)(code - K_ENC_A);
            if (pf_ui == 1) {
                if (smp_func_held) {            /* FUNC + push: that macro back to 0 */
                    pf[k].val = 0;
                    h_on[k] = 0;
                    pf_sel = k;
                    changed();
                } else
                    open_setup(k);
            } else if (k == 7) {                /* SETUP, H pushed: BIPOLAR */
                struct pf_macro *M = &pf[pf_sel];
                M->bip ^= 1;
                M->val = (s8)(M->bip ? clamp(M->val - 64, -64, 63) : clamp(M->val + 64, 0, 127));
                changed();
            } else if (k < PF_T) {
                pf_col = k;
                smp_overlay_dirty = 1;
            }
        }
        return 1;
    }
    if (code == K_YES || code == K_NO || (code >= K_UP && code <= K_RIGHT)) {
        if (fresh) {
            eaten |= 1u << code;
            if (pf_ui == 1) {
                if (code == K_NO)
                    pf_ui = 0;
                else if (code == K_YES && smp_func_held) {
                    pf_mute ^= 1;               /* FUNC + YES: PERF MUTE */
                    changed();
                } else if (code == K_YES)
                    open_setup(pf_sel);
                else if (code == K_LEFT || code == K_RIGHT)
                    pf_sel = (pf_sel + (code == K_RIGHT ? 1 : PF_N - 1)) % PF_N;
                else if (code == K_UP || code == K_DOWN)
                    pf_sel = (pf_sel + 4) % PF_N;
            } else {
                if (code == K_NO && smp_func_held) {   /* FUNC + NO: the macro cleared */
                    struct pf_macro *M = &pf[pf_sel];
                    for (int k = 0; k < PF_T; k++) {
                        M->t[k].trk = NO_TRK;
                        M->t[k].slot = 0;
                        M->t[k].depth = 0;
                    }
                    M->val = 0;
                    h_on[pf_sel] = 0;
                    changed();
                } else if (code == K_NO)
                    pf_ui = 1;
                else if (code == K_YES) {
                    char nm[PF_NAME + 2];
                    int k = 0;
                    for (; k < PF_NAME && pf[pf_sel].name[k]; k++)
                        nm[k] = pf[pf_sel].name[k];
                    nm[k] = 0;
                    smp_name_screen("MACRO NAME", nm, PF_NAME, named);
                } else if (code == K_LEFT || code == K_RIGHT)
                    pf_col = clamp(pf_col + (code == K_RIGHT ? 1 : -1), 0, PF_T - 1);
            }
            smp_overlay_dirty = 1;
        }
        return 1;
    }
    return 0;                                   /* the [TRIG] keys, the keyboard: stock plays them */
}

/* the gate's: a macro set directly */
void pf_set(int m, int val, int bip, int trk, int slot, int depth)
{
    if (m < 0 || m >= PF_N)
        return;
    pf[m].bip = (u8)(bip ? 1 : 0);
    pf[m].val = (s8)(bip ? clamp(val, -64, 63) : clamp(val, 0, 127));
    pf[m].t[0].trk = (u8)(trk < 0 || trk > 15 ? NO_TRK : trk);
    pf[m].t[0].slot = (u8)clamp(slot, 0, NSLOTS - 1);
    pf[m].t[0].depth = (s8)clamp(depth, -64, 63);
    changed();
}
