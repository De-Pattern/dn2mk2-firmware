/* The sample machines' controls as the DT2 handles them (v0.15, docs/sampler.md):
 *
 *   smp_quant   one detent a choice. A control with a few choices (PLAY, MODE, BARS,
 *               SEG, GRID, SLCE, the recorder's SRC) sits on a record of 0..127 or so;
 *               the stock setter (0x40037b74) now asks smp_quant before it writes the
 *               value, and a small turn moves to the next choice instead of the next
 *               value. Only for a sound whose machine is one of ours, only these slots.
 *   smp_formats the value the header shows when a control moves: the choice's name
 *               (FWD, 1/4, 1/16, a sample's name, IN, TRK3, MONO L, ON ...) instead of
 *               WaveTone's (Prim., Harm., a number). The records' formatters are swapped
 *               while a sample machine's track is the active one, as wr_names swaps their
 *               names, and put back otherwise.
 */
#include "wr_gen.h"
#include "slice_select.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define SEG_DETENTS 3                           /* v0.25: WERP's SEG, detents a choice */
#define CHOICE_DETENTS 4                        /* v0.26: PLAY, MODE, BARS, GRID */
#define FRZ_COUNTS 4                            /* SMEAR's FRZ: the knob's own counts */
#define PLAY_DETENTS 2                          /* v0.53 (owner: PLAY's four took too much turning, above all
                                                 * locking a trig): FWD .. RLOOP in 6 detents, not 12 */
#define SOUND_TYPE 0xDE                         /* the sound's machine type byte */
#define SOUND_VALUES 0x14                       /* its values, a 16-bit word a slot */
#define MNM_TUNE_J 7                            /* TUNE: knob H on every Monomachine machine */
#define MNM_TUNE_REC 240u                       /* its record (perc_param_ids[7]) */
#define RECORD_FMT(id) (*(void **)(0x401F7F94u + 60u * (id) + 0x34u))
#define RECORD_LO(id) (((const int *)(0x401F7F94u + 60u * (id)))[2] >> 8)

extern int smp_count(void);
extern const char *smp_name(int k);

static int zone_of(const struct smp_q *q, int c)
{
    int z = 0;
    while (z < q->n - 1 && c >= q->th[z])
        z++;
    return z;
}

/* v0.27: the Monomachine machines' choices (waves, switches, consonants, PCH's steps) as the
 * sample machines' (owner: "remember the detents ... on the ones with choices"): a short list
 * (8 or fewer) four detents a choice, a long one (the 32/64 waves, the 21 consonants, PCH's 33
 * steps) one detent a choice; a knob as it is. The choice is the page's (page.c mnm_text):
 * knob = the value over its record's span x 127, rounded; choice = knob x n / 128, or PCH's
 * table. A choice is written as the middle of its knob range. */
static int mnm_kn(int j, int v)
{
    int top = mnm_top[j];
    v -= mnm_lo[j];
    v = v < 0 ? 0 : v > top ? top : v;
    return (v * 254 + top) / (2 * top);
}

static int mnm_ch(int n, int k)
{
    return mnm_choice(n, k);                    /* v0.60: wr_gen.h's (PCH, FM+'s listed) */
}

static int mnm_rep(int j, int n, int c)        /* the value (coarse) in the middle of choice C */
{
    int a = -1, b = -1;
    for (int k = 0; k < 128; k++)
        if (mnm_ch(n, k) == c) {
            if (a < 0)
                a = k;
            b = k;
        }
    if (a < 0)
        a = b = 0;
    int k = (a + b) / 2, top = mnm_top[j];
    return mnm_lo[j] + (k * 2 * top + 127) / 254;
}

/* v0.47: the Monomachine's TUNE (owner: FUNC + turn did not snap; the header said 0%..100%).
 * TUNE is the Monomachine's knob 0..127, 64 in tune, 32 a semitone (dnfw.mnm.machines: F =
 * note x 2048 / 12 + TUNE x 683 / 128): -2..+2 semitones. Its record spans 0..100, and the
 * knob is that x 127 / 100, rounded (page.c mnm_knob, the DSP's), so not every knob is there:
 * a value is written as the record value whose knob is nearest (perc.live.knob_word). FUNC +
 * turn moves to the next semitone the knob's way: 0, 32, 64, 96, 127. */
static int mnm_val_for(int j, int k, int t, int dir)
{
    /* the record's coarse value whose knob is past K the knob's way and nearest T (a tie: the
     * one further that way), so a click always moves */
    int top = mnm_top[j], best = -1, bd = 1000;
    for (int v = 0; v <= top; v++) {
        int kv = (v * 254 + top) / (2 * top);
        if (dir > 0 ? kv <= k : kv >= k)
            continue;
        int d = kv - t;
        if (d < 0) d = -d;
        if (d < bd || (d == bd && dir > 0)) { bd = d; best = v; }
    }
    return best < 0 ? -1 : mnm_lo[j] + best;
}

static int mnm_tune_step(int old, int dir)
{
    int k = mnm_kn(MNM_TUNE_J, old >> 8), t;
    if (dir > 0)
        t = k >= 127 ? 127 : (k / 32 + 1) * 32;
    else
        t = k <= 0 ? 0 : ((k - 1) / 32) * 32;
    if (t > 127) t = 127;
    int v = mnm_val_for(MNM_TUNE_J, k, t, dir);
    return v < 0 ? old : v << 8;                /* at the end already: as it is */
}

/* v0.66 (owner, 2026-11-20: "i would like it to jump when func is held"): FUNC + turn on FM+
 * DYN's continuous frequencies jumps to the next whole ratio the knob's way, as TUNE jumps a
 * semitone; a plain turn stays continuous (the Monomachine's: "set continuously"). The ratio
 * is the page's (mnm_cont_text): 1FRQ (LIN2) 2 k / 128, 2FRQ (SQR4) 4 (k / 128)^2, so the
 * whole ratios sit at knob 0, 64, 127 (LIN2) and 0, 64, 91, 111, 127 (SQR4: 2.02 and 3.00,
 * the nearest the knob's 128 steps reach). */
static const unsigned char frq_lin2[] = {0, 64, 127};
static const unsigned char frq_sqr4[] = {0, 64, 91, 111, 127};
int mnm_frq_target(int n, int k, int dir)       /* the whole ratio's knob past K, or K */
{
    const unsigned char *w = n == MNM_LIN2 ? frq_lin2 : frq_sqr4;
    int c = n == MNM_LIN2 ? (int)sizeof frq_lin2 : (int)sizeof frq_sqr4;
    if (dir > 0) {
        for (int i = 0; i < c; i++)
            if (w[i] > k)
                return w[i];
    } else
        for (int i = c - 1; i >= 0; i--)
            if (w[i] < k)
                return w[i];
    return k;
}

static int mnm_frq_step(int j, int n, int old, int dir)
{
    int k = mnm_kn(j, old >> 8), t = mnm_frq_target(n, k, dir);
    if (t == k)
        return old;                             /* at the end already: as it is */
    int v = mnm_val_for(j, k, t, dir);
    return v < 0 ? old : v << 8;
}

static int fq_click __attribute__((section(".data"))) = 0;      /* v0.32: a FUNC click (+1/-1), else 0 */

static int mnm_quant(int mi, int slot, int old, int value)
{
    int j = 0;
    while (j < 8 && mnm_slot[j] != slot)
        j++;
    if (j == 8 || !mnm_choices[mi][j] || mnm_cont(mnm_choices[mi][j]))
        return value;                           /* not one of the eight, or a knob (v0.60: DYN's FRQs too) */
    int n = mnm_choices[mi][j], count = mnm_count(n);
    int oc = old >> 8, nc = (value >> 8) & 0xFF, d = nc - oc;
    if (nc == oc)
        return value;
    int c;
    if (d >= -8 && d <= 8) {
        static int m_acc __attribute__((section(".data"))) = 0;
        static u32 m_at __attribute__((section(".data"))) = 0;
        static int m_slot __attribute__((section(".data"))) = -1;
        int need = fq_click ? 1 : count <= 8 ? 4 : 1;   /* v0.32: FUNC: one a click */
        u32 now = *(volatile u32 *)0x4058E8D4u;
        int dir = d > 0 ? 1 : -1;
        if (now - m_at > 3000u || (m_acc > 0) != (dir > 0) || m_slot != slot)   /* 2 s */
            m_acc = 0;
        m_at = now;
        m_slot = slot;
        m_acc += dir;
        if (m_acc > -need && m_acc < need)
            return old;                         /* not yet: the choice stays */
        m_acc = 0;
        c = mnm_ch(n, mnm_kn(j, oc)) + dir;
    } else {
        c = mnm_ch(n, mnm_kn(j, nc));          /* a jump: the choice it lands in */
    }
    if (c < 0) c = 0;
    if (c > count - 1) c = count - 1;
    return mnm_rep(j, n, c) << 8;
}

/* v0.32: FUNC + turn on our machines' controls (a tester's list, v0.30; the owner: a
 * control that jumps with FUNC should go on jumping to its next value, one that does not
 * should not move). Stock gives some parameter records a FUNC jump (WaveTone's TUNE by
 * octaves, its waves). Our controls sit on stock records, and on most of the ones that
 * carry a jump the stock jump lands on one fixed value and stays there (TUNE at 50, BR1 SU
 * at 0, PLAY MODE at 0 ...). So, with FUNC held, a fresh knob turn and a track on one of
 * our machines, each control is one of:
 *   KEEP    stock's jump is right for it: the sample machines' TUNE and PERC's first
 *           control (record 238: by octaves), PERC's TYPE;
 *   CHOICE  a control of choices (waves, modes, voice types, SEG, BARS, PCH): the next
 *           choice the way the knob turned, one a click;
 *   NONE    anything else: it does not move, as a stock control with no jump.
 * The knob comes from the UI item (rec.c smp_ui_pop: smp_knob_d, smp_knob_at). */
extern int smp_func_held;
extern int smp_knob_d;
extern u32 smp_knob_at;
#define KNOB_FRESH 150u                         /* 100 ms: the turn this write comes from */
enum { F_OFF, F_KEEP, F_CHOICE, F_NONE, F_TUNE, F_FRQ };
#define OWN_REC_FIRST 238u                      /* our records (dnfw.perc / dnfw.sampler machines) */
#define OWN_REC_LAST 260u

static int func_kind(u8 *s, int slot, u32 id)
{
    if (!smp_func_held || !smp_knob_d || *(volatile u32 *)0x4058E8D4u - smp_knob_at > KNOB_FRESH)
        return F_OFF;
    int ty = (signed char)s[SOUND_TYPE];
    /* v0.33: only our machines' own controls, records 238..260 (PERC's, the Monomachine's
     * and the sample machines' pages); LFO, filter, amp and FX keep stock's FUNC jumps (the
     * owner and a tester: LFO DEPTH and SPEED snapped to nothing on our tracks in v0.32) */
    if (id < OWN_REC_FIRST || id > OWN_REC_LAST)
        return F_OFF;
    if (ty == 5)                                /* PERC */
        return slot == PERC_PTCH_SLOT || slot == PERC_TYPE_SLOT ? F_KEEP : F_NONE;
    int mi = mnm_index(ty - 4);
    if (mi >= 0) {
        for (int j = 0; j < 8; j++)
            if (mnm_slot[j] == slot) {
                if (j == MNM_TUNE_J && mnm_labels[mi][j][0] == 'T' && mnm_labels[mi][j][1] == 'U')
                    return F_TUNE;              /* v0.47: by semitones (the owner) */
                if (mnm_choices[mi][j] && mnm_cont(mnm_choices[mi][j]))
                    return F_FRQ;               /* v0.66: FM+ DYN's 1FRQ / 2FRQ by whole ratios */
                return mnm_choices[mi][j] ? F_CHOICE : F_NONE;
            }
        return F_NONE;
    }
    int type = SMP_IDX(ty - 4);                 /* v0.44: the sample row (BOUNCE's is 6, type 17) */
    if (type < 0)
        return F_OFF;                           /* a stock machine: stock's */
    if (slot == SMP_TUNE_SLOT)
        return F_KEEP;
    for (int k = 0; k < SMP_NQ; k++)
        if (smp_q[k].slot == slot && (smp_q[k].types & (1 << type)))
            return F_CHOICE;
    for (int k = 0; k < SMP_NQS; k++)
        if (smp_qs[k].slot == slot && (smp_qs[k].types & (1 << type)))
            return F_CHOICE;
    return F_NONE;
}

/* from the setter's write (hooks.S, smp_quant_hook): S = the sound, SLOT, VALUE the
 * value about to be written (coarse << 8 | fine), ID its record -> the value to write */
/* 2026-12-25: CONTROL ALL turns the same knob on every track (pages.py wr_page), each held to its record's range; but STRT, LEN and
 * LOOP's records have the ACTIVE machine's range (smp_fine below), 127.99 from a machine without the fine controls, and a track
 * that has them stops at 120.00 */
int smp_fine_mask(int kind);
#define POS_RANGE 0x7800
static int pos_held(const u8 *s, u32 id, int value)
{
    int bit = id == SMP_STRT_ID ? 1 : id == SMP_LEN_ID ? 2 : id == SMP_LOOP_ID ? 4 : 0;
    return bit && value > POS_RANGE && (smp_fine_mask((signed char)s[SOUND_TYPE] - 4) & bit) ? POS_RANGE : value;
}

int smp_samp_direct __attribute__((section(".data"))) = 0;   /* v0.55: smp_set_samp's own write */
int smp_quant(u8 *s, int slot, int value, u32 id)
{
    if (smp_samp_direct && slot == SMP_SAMP_SLOT) {     /* v0.55: smp_set_samp's own write */
        extern u32 smp_samp_turned;
        smp_samp_turned = *(volatile u32 *)0x4058E8D4u;    /* (as below, for every SAMP write) */
        if (smp_samp_direct & 0x10000)                     /* v0.65: a whole word (its bank) */
            return smp_samp_direct & 0xFFFF;
        return smp_samp_direct > 0 ? smp_samp_direct << 8 : value;
    }
    value = pos_held(s, id, value);
    int fk = func_kind(s, slot, id);
    int old0 = *(volatile u16 *)(s + SOUND_VALUES + 2 * slot);
    if (fk == F_NONE)
        return old0;
    if (fk == F_TUNE)
        return mnm_tune_step(old0, smp_knob_d > 0 ? 1 : -1);
    if (fk == F_FRQ) {                          /* v0.66: FM+ DYN's 1FRQ / 2FRQ */
        int mi = mnm_index((signed char)s[SOUND_TYPE] - 4), j = 0;
        while (j < 8 && mnm_slot[j] != slot)
            j++;
        if (mi < 0 || j == 8)
            return old0;
        return mnm_frq_step(j, mnm_choices[mi][j], old0, smp_knob_d > 0 ? 1 : -1);
    }
    if (fk == F_CHOICE) {                       /* one choice a click, the knob's way: a */
        fq_click = smp_knob_d > 0 ? 1 : -1;     /* detent's worth past the old value, */
        int oc0 = old0 >> 8;                    /* each table's own step below */
        if ((oc0 == 0 && fq_click < 0) || (oc0 == 255 && fq_click > 0)) {
            fq_click = 0;
            return old0;                        /* at the end already */
        }
        value = (oc0 + fq_click) << 8;
    } else
        fq_click = 0;
    if (id == SMP_BUF_ID && (signed char)s[SOUND_TYPE] == SMP_BOUNCE_KIND + 4) {
        /* v0.54 (owner: BUF's detents are right, but the knob should not be seen moving
         * through them until the next buffer): FLEX's BUF holds one value a buffer, the one
         * rec.c buf_turn writes (lo + ceil(b x span / 8)), and moves a buffer every
         * CHOICE_DETENTS detents; in between the value, and the knob drawn from it, stay */
        extern unsigned int rt_buf_value(unsigned int v);
        static int b_acc __attribute__((section(".data"))) = 0;
        static u32 b_at __attribute__((section(".data"))) = 0;
        int old = *(volatile u16 *)(s + SOUND_VALUES + 2 * slot);
        int oc = old >> 8, nc = (value >> 8) & 0xFF, d = nc - oc;
        const int *rw = (const int *)(0x401F7F94u + 60u * SMP_BUF_ID);
        int lo = rw[2] >> 8, span = (rw[3] >> 8) - lo + 1;
        if (span < 8)
            span = 8;
        int b = (int)rt_buf_value((unsigned int)oc);
        if (d == 0)
            return old;                         /* a fine move: nothing to show */
        if (d >= -8 && d <= 8) {
            u32 now = *(volatile u32 *)0x4058E8D4u;
            int dir = d > 0 ? 1 : -1;
            if (now - b_at > 3000u || (b_acc > 0) != (dir > 0))     /* 2 s, or a turn back */
                b_acc = 0;
            b_at = now;
            b_acc += dir;
            if (b_acc > -CHOICE_DETENTS && b_acc < CHOICE_DETENTS)
                return (lo + (b * span + 7) / 8) << 8;              /* not yet: on its own value */
            b_acc = 0;
            b += dir;
        } else
            b = (int)rt_buf_value((unsigned int)nc);                /* a jump: where it landed */
        b = b < 0 ? 0 : b > 7 ? 7 : b;
        return (lo + (b * span + 7) / 8) << 8;
    }
    int mi = mnm_index((signed char)s[SOUND_TYPE] - 4);     /* v0.27: is_wr's kind */
    if (mi >= 0)
        return mnm_quant(mi, slot, *(volatile u16 *)(s + SOUND_VALUES + 2 * slot), value);
    int type = SMP_IDX((signed char)s[SOUND_TYPE] - 4);   /* v0.44: BOUNCE's row too */
    if (type < 0)
        return value;
    if (slot == SMP_SAMP_SLOT) {                /* v0.27: SAMP turned by hand (smp_page.c's list) */
        extern u32 smp_samp_turned;
        smp_samp_turned = *(volatile u32 *)0x4058E8D4u;
    }
    if (slot == SMP_SAMP_SLOT && SMP_PLAYS_SAMP(type) && smp_knob_d
        && *(volatile u32 *)0x4058E8D4u - smp_knob_at <= KNOB_FRESH) {
        /* v0.55: past SAMP 127 the list goes on to the eight FLEX buffers, turned by the knob's
         * own steps. v0.65 (docs/banks.md): one run of rows, OFF, A001..A127, B001.., C.., D..,
         * then the FLEX buffers (smp_page.c smp_row_step: banks not in use skipped); the word
         * written carries the row's bank in its low byte */
        extern int smp_word_row(unsigned int w), smp_row_turn(int r, int n);
        extern unsigned int smp_row_word(int r);
        int old = *(volatile u16 *)(s + SOUND_VALUES + 2 * slot);
        /* v1.20: the steps stock made of the counts (samp_knob below), not the counts themselves */
        int n = ((value >> 8) & 0xFF) - (old >> 8);
        if (n < 0) n = -n;
        if (old >= 0x7F00 || !n)                /* (stock holds its value to 127: the FLEX buffers are past it) */
            n = (old >= 0x7F00);
        if (smp_knob_d < 0) n = -n;
        return n ? (int)smp_row_word(smp_row_turn(smp_word_row((unsigned int)old), n)) : old;
    }
    /* (v0.65: any other write -- a MIDI CC, a sound or kit loaded -- is written as it comes: a CC
     * names a slot of bank A, as before; a loaded sound keeps the bank it was saved with) */
    int old = *(volatile u16 *)(s + SOUND_VALUES + 2 * slot);
    int oc = old >> 8, nc = (value >> 8) & 0xFF, d = nc - oc;
    for (int k = 0; k < SMP_NQ; k++) {
        const struct smp_q *q = &smp_q[k];
        if (q->slot != slot || !(q->types & (1 << type)))
            continue;
        /* 2026-12-26: SMEAR's FRZ sits on a record whose knob moves in fractions, about twenty turns to a whole step: each
         * write of the knob's counts for it, a fraction too, FRZ_COUNTS of them a choice (83 counts before, PLAY's 11) */
        int frac = nc == oc && id == SMR_FRZ_ID && value != old;
        if (nc == oc && !frac)
            return value;                       /* a fine move: as it is */
        if (frac)
            d = value > old ? 1 : -1;
        int zo = zone_of(q, oc), z = zone_of(q, nc);
        if (d >= -8 && d <= 8) {
            /* a few detents a choice: v0.25, WERP's SEG three (owner: one detent each made
             * the middle choice easy to skip, and left the knob most of its turn with
             * nothing to do); v0.26, PLAY, MODE, BARS and GRID four (owner: their choices
             * sat in a sliver of the turn). A pause or a turn back starts the count again */
            static int q_acc __attribute__((section(".data"))) = 0;
            static u32 q_at __attribute__((section(".data"))) = 0;
            static int q_slot __attribute__((section(".data"))) = -1;
            int need = fq_click ? 1 : slot == SMP_SEG_SLOT ? SEG_DETENTS
                     : id == SMR_FRZ_ID ? FRZ_COUNTS
                     : id == SMP_PLAY_REC || id == SMR_WIN_ID ? PLAY_DETENTS : CHOICE_DETENTS;
            u32 now = *(volatile u32 *)0x4058E8D4u;
            int dir = d > 0 ? 1 : -1;
            if (now - q_at > 3000u || (q_acc > 0) != (dir > 0) || q_slot != slot)   /* 2 s */
                q_acc = 0;
            q_at = now;
            q_slot = slot;
            q_acc += dir;
            if (q_acc > -need && q_acc < need)
                return old;                     /* not yet: the choice stays */
            q_acc = 0;
        }
        if (d >= -8 && d <= 8) {                /* a detent (or a pushed one): the next choice */
            z = zo + (d > 0 ? 1 : -1);
            if (z < 0) z = 0;
            if (z > q->n - 1) z = q->n - 1;
        }
        return q->rep[z] << 8;
    }
    for (int k = 0; k < SMP_NQS; k++) {
        const struct smp_qs *q = &smp_qs[k];
        if (q->slot != slot || !(q->types & (1 << type)))
            continue;
        if (nc == oc)
            return value;
        if (id == SMP_SLICE_ID) {               /* v1.14: SLCE's last choice is 127 (slice 64), not 126 */
            int choice = smp_slice_number(nc);
            if (d >= -8 && d <= 8)
                choice = smp_slice_number(oc) + (d > 0 ? 1 : -1);
            return smp_slice_raw(choice < 0 ? 0 : choice) << 8;
        }
        int c = nc;
        if (d >= -8 && d <= 8)
            c = oc + (d > 0 ? q->step : -q->step);
        c = q->lo + (c - q->lo) / q->step * q->step;
        if (c < q->lo) c = q->lo;
        if (c > q->hi) c = q->hi - (q->hi - q->lo) % q->step;
        return c << 8;
    }
    return value;
}

/* -- the header's text -------------------------------------------------------------------- */

static void put(char *buf, const char *s, int max)
{
    int k = 0;
    while (k < max && s[k]) {
        buf[k] = s[k];
        k++;
    }
    buf[k] = 0;
}

static void put_num(char *buf, int v)
{
    char t[8];
    int n = 0, neg = v < 0;
    if (neg) v = -v;
    do {
        t[n++] = '0' + v % 10;
        v /= 10;
    } while (v && n < 6);
    int k = 0;
    if (neg) buf[k++] = '-';
    while (n)
        buf[k++] = t[--n];
    buf[k] = 0;
}

static int coarse(int v, u32 id)
{
    return ((v >> 8) & 0xFF) - RECORD_LO(id);
}

static int steps_at(int v, const unsigned char *steps)
{
    int k = 0;
    while (k < 7 && v >= steps[k])
        k++;
    return k;
}

static void f_play(int v, char *buf)
{
    static const char *n[4] = {"REV", "REV LOOP", "FWD LOOP", "FWD"};
    int c = coarse(v, SMP_PLAY_REC) >> 5;
    put(buf, n[c > 3 ? 3 : c], 9);
}

static void f_mode(int v, char *buf)
{
    static const char *n[4] = {"REV", "REV LOOP", "FWD LOOP", "FWD"};
    int c = coarse(v, SMP_MODE_REC) >> 5;
    put(buf, n[c > 3 ? 3 : c], 9);
}

static void f_bars(int v, char *buf)
{
    put(buf, smp_bars[steps_at(coarse(v, SMP_BARS_REC), smp_bars_steps)], 4);
}

static void f_seg(int v, char *buf)
{
    int n = 32 >> steps_at(coarse(v, SMP_SEG_REC), smp_seg_steps);   /* v0.18: 1/32, 1/16, 1/8 (the DT2's) */
    if (n == 1) {
        put(buf, "1", 2);
        return;
    }
    buf[0] = '1';
    buf[1] = '/';
    put_num(buf + 2, n);
}

static void f_grid(int v, char *buf)
{
    int g = coarse(v, SMP_GRID_REC) / 24;
    put_num(buf, smp_grids[g > 4 ? 4 : g]);
}

static void f_samp(int v, char *buf)
{
    int s = coarse(v, SMP_SAMP_REC);
    if (s <= 0) {
        put(buf, "OFF", 4);
        return;
    }
    int n = smp_count();
    if (n >= 0 && s <= n) {                     /* your samples: their names */
        const char *nm = smp_name(s - 1);
        if (nm[0]) {
            put(buf, nm, 7);
            return;
        }
    }
    put_num(buf, s);                            /* nothing there (v0.20: no test sounds) */
}

static void f_slce(int v, char *buf)            /* GRID's SLCE: NOTE, then 1..64 (v1.14: 127 is 64) */
{
    int s = smp_slice_number(coarse(v, SMP_SLICE_ID));
    if (s <= 0)
        put(buf, "NOTE", 4);
    else
        put_num(buf, s);
}

static void f_slen(int v, char *buf)            /* GRID's LEN: how many slices, 1..64 */
{
    put_num(buf, (coarse(v, SMP_SLEN_ID) >> 1) + 1);
}

static void f_buf(int v, char *buf)             /* v0.49 FLEX's BUF: 01..08, an eighth of the knob each */
{
    extern unsigned int rt_buf_value(unsigned int v);
    unsigned int b = rt_buf_value((unsigned int)(v >> 8) & 0xFFu) + 1u;
    buf[0] = '0';
    buf[1] = (char)('0' + b);
    buf[2] = 0;
}

/* v0.47: the Monomachine's TUNE as a signed knob, -64..+63 (0 in tune, 32 a semitone),
 * not stock's percentage of the record it sits on */
static void f_mtune(int v, char *buf)
{
    int k = mnm_kn(MNM_TUNE_J, (v >> 8) & 0xFF) - 64;
    if (k > 0) {
        buf[0] = '+';
        put_num(buf + 1, k);
    } else
        put_num(buf, k);
}

/* the records whose text is ours on a sample machine's track; 239, SLCE's and LEN's
 * records only on GRID's (ONESHOT's STRT, LOOP and CFAD are the same records) */
static const u16 fmt_ids[] = {SMP_PLAY_REC, SMP_MODE_REC, SMP_BARS_REC, SMP_SEG_REC, SMP_GRID_REC,
                              SMP_SAMP_REC, SMP_SLICE_ID, SMP_SLEN_ID, SMP_BUF_ID, MNM_TUNE_REC};
static void (*const fmt_fns[])(int, char *) = {f_play, f_mode, f_bars, f_seg, f_grid, f_samp,
                                               f_slce, f_slen, f_buf, f_mtune};   /* (v0.22: the recorder's are a screen's now) */
#define NFMT (int)(sizeof fmt_ids / sizeof fmt_ids[0])
static void *stock_fmt[NFMT] __attribute__((section(".data")));
static int fmt_saved __attribute__((section(".data"))) = 0;

void smp_fine(int kind);

/* from wr_names, when the active track's machine changes: KIND as is_wr answers it
 * (SMP_KIND0.. for the sample machines) */
/* 2026-12-26 SMEAR (dnfw.smear.live._speed): SPD, -4.00..+4.00 (64 frozen; halves within 0.05);
 * WIN, the grain window's name (live.WIN_NAMES, k * 7 >> 7) */
static void f_spd(int v, char *buf)
{
    int k = coarse(v, SMR_SPD_ID), x = (k - 64) * 400, h = x / 63;   /* x: hundredths x 63 */
    if (h < -400) h = -400, x = -400 * 63;     /* -4.00 at 0 and 1, as +4.00 at 127 */
    int m = (h >= 0 ? h + 25 : h - 25) / 50 * 50;   /* within 0.05 of a half: that half (2.03 -> 2.00), */
    if (x - 63 * m < 315 && 63 * m - x < 315)  /* exactly as _speed: |x / 63 - m| < 5 hundredths */
        h = m;
    if (k == 64) {
        put(buf, "FRZ", 4);
        return;
    }
    int a = h < 0 ? -h : h;
    buf[0] = h < 0 ? '-' : '+';
    buf[1] = (char)('0' + a / 100);
    buf[2] = '.';
    buf[3] = (char)('0' + a / 10 % 10);
    buf[4] = (char)('0' + a % 10);
    buf[5] = 0;
}

static void f_win(int v, char *buf)
{
    static const char *n[7] = {"GAUS", "BHAR", "EXPO", "TRI", "RAMP", "SINC", "RECT"};
    int k = coarse(v, SMR_WIN_ID) * 7 >> 7;
    put(buf, n[k > 6 ? 6 : k], 5);
}

static void f_frz(int v, char *buf)             /* SMEAR's FRZ: OFF, ON (its raw 0..100, ON from SMR_FRZ_ON) */
{
    put(buf, ((v >> 8) & 0xFF) >= SMR_FRZ_ON ? "ON" : "OFF", 4);
}

void smp_formats(int kind)
{
    if (!fmt_saved) {
        for (int k = 0; k < NFMT; k++)
            stock_fmt[k] = RECORD_FMT(fmt_ids[k]);
        fmt_saved = 1;
    }
    int smp = SMP_IDX(kind) >= 0;   /* (v0.26: 10.. the Monomachine's; v0.44: 13 BOUNCE) */
    for (int k = 0; k < NFMT; k++) {
        void *f = stock_fmt[k];
        if (fmt_ids[k] == MNM_TUNE_REC) {       /* v0.47: on a Monomachine machine's track only */
            RECORD_FMT(fmt_ids[k]) = mnm_index(kind) >= 0 ? (void *)fmt_fns[k] : f;
            continue;
        }
        int grid_only = fmt_ids[k] == SMP_GRID_REC;
        int slices = fmt_ids[k] == SMP_SLICE_ID || fmt_ids[k] == SMP_SLEN_ID;  /* GRID's, SLICE's */
        if (smp && (!grid_only || kind == SMP_GRID_KIND)
            && (!slices || kind == SMP_GRID_KIND || kind == SMP_SLICE_KIND)
            && (fmt_ids[k] != SMP_MODE_REC || kind == SMP_WERP_KIND)
            && (fmt_ids[k] != SMP_BUF_ID || kind == SMP_BOUNCE_KIND)      /* v0.46: 244 is stock's elsewhere */
            && !(kind == SMP_SMEAR_KIND && (fmt_ids[k] == SMP_PLAY_REC || fmt_ids[k] == SMP_BARS_REC || fmt_ids[k] == SMP_SEG_REC)))   /* SMEAR's are its own */
            f = (void *)fmt_fns[k];
        RECORD_FMT(fmt_ids[k]) = f;
    }
    smp_fine(kind);
    /* SMEAR's SPD, WIN and FRZ in words; stock's formatters back on any other track */
    static const u16 smr_f_ids[3] = {SMR_SPD_ID, SMR_WIN_ID, SMR_FRZ_ID};
    static void *smr_f_was[3] __attribute__((section(".data")));
    static int smr_f_on __attribute__((section(".data"))) = 0;
    if (kind == SMP_SMEAR_KIND) {
        void *f[3] = {(void *)f_spd, (void *)f_win, (void *)f_frz};
        for (int j = 0; j < 3; j++) {
            if (!smr_f_on)
                smr_f_was[j] = RECORD_FMT(smr_f_ids[j]);
            RECORD_FMT(smr_f_ids[j]) = f[j];
        }
        smr_f_on = 1;
    } else if (smr_f_on) {
        for (int j = 1; j < 3; j++)             /* (SPD's record is PLAY's: the loop above has put it right) */
            RECORD_FMT(smr_f_ids[j]) = smr_f_was[j];
        smr_f_on = 0;
    }
}

/* v0.48 (impbox, the owner: "exact dt2"): STRT, LEN and LOOP as the DT2's own controls.
 * Its 1.17 OS gives them fine-resolution records (range 0x7800 = 120.00, LEN's default
 * 120.00, the fine flag set), so the knob moves in 1/256 and the screen shows 0.00..120.00.
 * The DN2's own fine controls (FREQ, record 36) are the reference: while the active track is
 * ONESHOT (all three), STRETCH, REPITCH or BOUNCE (STRT and LEN), records 239/258/257 get
 * that range, default and flag, FREQ's value type (the 4 words at +4 of its runtime entry,
 * which the knob step 0x4011336e reads: 1/256 a count, push for whole steps) and FREQ's
 * two-decimal formatter (0x400e2ef6, generic); otherwise the stock words go back, so
 * WaveTone, GRID and SLICE see exactly what they had. To pull this out: drop the call above
 * (the records are never touched) and ctl_pos in dnfw.sampler.program (back to ctl). */
#define FINE_REF 36u                            /* FREQ: stock's fine unipolar control */
#define REC_W(id) ((int *)(0x401F7F94u + 60u * (id)))
#define ENTRY_TYPE(id) ((u32 *)(0x4243325Cu + 68u * (id) + 4u))   /* the value type, 4 words */
static const u16 pos_ids[3] = {SMP_STRT_ID, SMP_LEN_ID, SMP_LOOP_ID};
static int pos_rec[3][3] __attribute__((section(".data")));   /* stock range, default, flag */
static u32 pos_type[3][4] __attribute__((section(".data")));
static void *pos_fmt[3] __attribute__((section(".data")));
static int pos_saved __attribute__((section(".data"))) = 0;
int smp_fine_on __attribute__((section(".data"))) = 0;   /* which of the three are fine now (bits) */

int smp_fine_mask(int kind)
{
    if (kind == SMP_KIND0)
        return 7;                               /* ONESHOT: STRT, LEN, LOOP */
    if (kind == SMP_STRETCH_KIND || kind == SMP_REPITCH_KIND || kind == SMP_BOUNCE_KIND || kind == SMP_SMEAR_KIND)
        return 3;                               /* STRT, LEN */
    return 0;
}

/* v1.20 (a tester: SAMP's knob too sensitive; the owner, 2026-12-26: "check exactly how digitakt 2 handles
 * the sample knob and emulate that"): the DT2's SAMP has a value type of its own (OS 1.17: its runtime entry's
 * 4 words 0x4020A378 = {1, 4, 0, type}, the type's 28 bytes written by 0x400C177C): four counts a sample,
 * four samples a step with the knob pushed, and a rest after each step (its first byte 0: +48 on the rest
 * counter, 3 off a count, moving again at 24), so about 12 to 20 slow counts a sample. The routine
 * that turns counts into steps is the same code in both (DT2 0x40111CDA, here 0x4011336E). Until now SAMP
 * moved a row a count. One byte differs from the DT2's: the second is 1 (the step in whole choices, << 8), as
 * SAMP's number is in the word's high byte here and its low byte the bank */
static const struct { u8 rest_off, coarse, coarse_push, pad; int turn[3], push[3]; } samp_step
    __attribute__((aligned(4))) = {0, 1, 0, 0, {1, 4, 1}, {1, 4, 4}};
static u32 samp_type[4] __attribute__((section(".data")));
static int samp_state __attribute__((section(".data"))) = 0;   /* bit 0: stock's words kept; bit 1: ours in */

static void samp_knob(int on)
{
    u32 *e = ENTRY_TYPE(SMP_SAMP_REC);
    if (on && !(samp_state & 2)) {
        for (int j = 0; j < 4; j++)
            samp_type[j] = e[j];
        e[0] = 1;                               /* the counts' factor, and with the knob pushed */
        e[1] = 4;
        e[2] = 0;
        e[3] = (u32)&samp_step;
        samp_state = 3;
    } else if (!on && (samp_state & 2)) {
        for (int j = 0; j < 4; j++)
            e[j] = samp_type[j];
        samp_state = 1;
    }
}

void smp_fine(int kind)
{
    samp_knob(SMP_PLAYS_SAMP(SMP_IDX(kind)));
    if (!pos_saved) {
        for (int k = 0; k < 3; k++) {
            int *r = REC_W(pos_ids[k]);
            pos_rec[k][0] = r[3];
            pos_rec[k][1] = r[4];
            pos_rec[k][2] = r[5];
            for (int j = 0; j < 4; j++)
                pos_type[k][j] = ENTRY_TYPE(pos_ids[k])[j];
            pos_fmt[k] = RECORD_FMT(pos_ids[k]);
        }
        pos_saved = 1;
    }
    int mask = smp_fine_mask(kind);
    for (int k = 0; k < 3; k++) {
        u32 id = pos_ids[k];
        int *r = REC_W(id);
        if (mask & (1 << k)) {
            r[3] = POS_RANGE;
            r[4] = id == SMP_LEN_ID ? POS_RANGE : 0;
            r[5] = REC_W(FINE_REF)[5];
            for (int j = 0; j < 4; j++)
                ENTRY_TYPE(id)[j] = ENTRY_TYPE(FINE_REF)[j];
            RECORD_FMT(id) = RECORD_FMT(FINE_REF);
        } else if (smp_fine_on & (1 << k)) {
            r[3] = pos_rec[k][0];
            r[4] = pos_rec[k][1];
            r[5] = pos_rec[k][2];
            for (int j = 0; j < 4; j++)
                ENTRY_TYPE(id)[j] = pos_type[k][j];
            if (RECORD_FMT(id) == RECORD_FMT(FINE_REF))
                RECORD_FMT(id) = pos_fmt[k];    /* (smp_formats has set GRID's/SLICE's own) */
        }
    }
    smp_fine_on = mask;
}

/* v1.23: the top of record ID's range on a track whose machine has type TYPE (the record itself holds the ACTIVE machine's): HI as
 * read, but for STRT, LEN and LOOP */
int smp_pos_hi(int type, u32 id, int hi)
{
    for (int k = 0; k < 3; k++)
        if (pos_ids[k] == id)
            return smp_fine_mask(type - 4) & (1 << k) ? POS_RANGE : pos_saved ? pos_rec[k][0] : hi;
    return hi;
}
