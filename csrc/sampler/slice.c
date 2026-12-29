/* v0.23: SLICE's own menus, as the Digitakt II's (its manual, 13.4 and the SLICE machine):
 *
 *   YES on a SLICE track's page   the SLICE menu: EDIT SLICE POINTS, CREATE SLICE GRID,
 *                                CREATE LINEAR LOCKS, CREATE RANDOM LOCKS (v0.25)
 *   YES on a GRID track's page    ALLOCATE SLICE: CREATE LINEAR / RANDOM LOCKS, NO cancels (v0.25)
 *   CREATE SLICE GRID            SLICES (E) 2..64 (FUNC + E: 2/4/8/16/32/64), TR.DET (H) off/on; YES makes them, NO cancels
 *                                (TR.DET: a slice at each transient, as many as SLICES at most)
 *   EDIT SLICE POINTS            the sample's waveform with its slices; LEFT/RIGHT pick one,
 *                                E START, H END, D LOOP, F ZOOM (FUNC + F: the height), G POS;
 *                                FUNC + YES adds a slice where the view is, FUNC + NO removes
 *                                the picked one; NO leaves, keeping the edit
 *
 * The slices are kept in the pool's slice area (link.c's smp_slices_set): on the +Drive,
 * and in the DSP at once; the SLICE machine plays them (dnfw.sampler.program.slice_bounds).
 * A sample's fine waveform and its transients come from reading it back from the +Drive
 * (link.c's smp_analyse), a chunk a UI pass.
 */
#include "wr_gen.h"
#include "slice_select.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#include "banks.h"                              /* v0.65: global slots, the banks */

#define SET_PIXEL ((void (*)(void *, int, int, int))0x40113B90)
#define LABEL_FONT 0x40291760u
#define LABEL_TEXT ((void (*)(void *, u32, int, int, int, int, const char *, const char *, ...))0x40115668u)
#define LABEL(c, x, y, fmt, ...) LABEL_TEXT((c), LABEL_FONT, (x), (y), 1, 0, 0, fmt, __VA_ARGS__)
#define FRAMES (*(volatile u32 *)0x4058E8D4u)
#define KIT (*(volatile u32 *)0x800052A0u)
#define ACTIVE_TRACK (*(volatile u8 *)0x42431A6Cu)
#define SOUND(t) (KIT + 52u + 1163u * (u32)(t))
#define SLICE_TYPE 13                           /* dnfw.sampler.machines.TYPE_OF["SLICE"] */
#define RECORD(id) ((const int *)(0x401F7F94u + 60u * (id)))
/* a record's value in a sound: the u16 at 20 + 2 x its slot (record + 4), the value in the
 * high byte, offset by the record's low (record + 8); as stock's setter 0x40037b74 stores it
 * (its values object at sound + 6: SAMP, slot 43, at sound + 0x6a, seen in the emulator) */
#define SOUND_VALUE(snd, id) ((int)(*(volatile u16 *)((snd) + 20u + 2u * (u32)RECORD(id)[1]) >> 8) - (RECORD(id)[2] >> 8))
#define KEYNOTES ((u32 (*)(u32, u32 *, u32))0x40034460u)   /* KEYBOARD: a trig key's notes */
#define VEC_FREE ((void (*)(u32))0x4001A0D2u)  /* operator delete as std::vector<int> frees (null: nothing) */
#define SLMAX 64

#define IT_KEY 0
#define IT_KNOB 1
#define IT_DROP 0xFF
#define F_PRESS 0x01
#define F_RELEASE 0x10
enum { K_YES = 10, K_UP = 11, K_NO = 12, K_LEFT = 13, K_DOWN = 14, K_RIGHT = 15, K_FUNC = 17,
       K_REC = 19, K_STOP = 21 };

extern u32 smp_slot_frames(int k, int *i16);
extern int smp_analyse_ui(int k);
extern int smp_analysis(int *pct);
extern int smp_analysis_slot(void);
extern void smp_analyse_cancel(void);
extern const u8 *smp_hires(void);
extern int smp_onsets(u32 *out, int most);
extern int smp_slices_get(int k, u32 *t);
extern int smp_slices_set(int k, const u32 *t, int n);
extern const u8 *smp_slices(int k, int *n);   /* v0.90: a slot's slice count, no read (link.c) */
extern int smp_area_ok(void);
extern const u8 *smp_frames_read(int k, u32 f0, u32 n);   /* v0.62: the sample's own frames (link.c) */
#define FINE_MAX 8192u

enum { S_OFF, S_MENU, S_GRID, S_WAIT, S_EDIT, S_ALLOC };   /* v0.25: ALLOC, GRID's ALLOCATE SLICE */
int slc_state __attribute__((section(".data"))) = S_OFF;
int slc_page_seen __attribute__((section(".data"))) = 0;   /* smp_page.c: 1 a SLICE page is up, 2 GRID's */
/* v0.42 (NiKo, v0.40: "CREATE RANDOM LOCKS ... stays over the other layers when I'm switching
 * to VOICES ... coming back every time I'm using the YES button, including on other tracks"):
 * slc_page_seen said which page was drawn LAST, and only a page key cleared it, so after
 * another page or track (TRACK + a trig, VOICES) YES still opened GRID's dialog, and an open
 * dialog stayed up over any page (its YES then locked the other track's trigs). Now a page
 * counts only when the screen last drawn drew it (wr_draws, as the playhead's redraw test),
 * and a dialog lets go when its page is not drawn or the active track is not its own. */
u32 slc_seen_draw __attribute__((section(".data"))) = 0xFFFFFFFFu;   /* wr_draws when a SLICE/GRID page was drawn */
u32 slc_open_track __attribute__((section(".data"))) = 0;            /* the track a menu opened on */
u32 slc_letgo __attribute__((section(".data"))) = 0;                  /* (count: the gate reads it) */

static int page_up(void)                        /* the screen last drawn drew a SLICE/GRID page */
{
    extern u32 wr_draws;
    return slc_seen_draw == wr_draws;
}
static int menu_sel __attribute__((section(".data"))) = 0;
int slc_stock_asked __attribute__((section(".data"), aligned(4))) = 0;   /* v0.29: FUNC + a key since the last YES/NO */
#define MENU_N 5                                /* v0.29: and CLEAR SLICE GRID (owner) */
int slc_grid_n __attribute__((section(".data"))) = 16;
u32 slc_grid_jumps __attribute__((section(".data"))) = 0;   /* v0.62: FUNC + E's jumps (the gate counts them) */
static int grid_tr __attribute__((section(".data"))) = 0;
static int slot __attribute__((section(".data"))) = -1;
u32 slc_nfr __attribute__((section(".data"))) = 0;
static int wait_for __attribute__((section(".data"))) = 0;   /* S_GRID or S_EDIT: what the analysis is for */
static int wait_go __attribute__((section(".data"))) = 0;    /* v0.40: 0 waiting to start the read, 1 reading */
static int wait_made __attribute__((section(".data"))) = 0;  /* v0.40: the grid made already (TR.DET OFF) */
static int wait_again __attribute__((section(".data"))) = 0; /* v0.40: reads started again after a failure */
int slc_fails __attribute__((section(".data"))) = 0;         /* v0.40: CANNOT READ IT shown (the gate counts) */
static int func __attribute__((section(".data"))) = 0;
static const char *msg __attribute__((section(".data"))) = 0;
static u32 msg_at __attribute__((section(".data"))) = 0;
/* the editor */
u32 slc_sl[3 * SLMAX] __attribute__((section(".data")));
int slc_ns __attribute__((section(".data"))) = 0;
int slc_cur __attribute__((section(".data"))) = 0;
static int zoom __attribute__((section(".data"))) = 0;      /* 0..zmax(): the view is frames >> zoom */
/* v0.62 (impbox: "finer zoom"): the zoom goes on until the view is 128 frames (v0.23..v0.61:
 * a 32nd of the sample at most); once the view is FINE_MAX frames or fewer, the sample's own
 * frames are read for it and drawn above and below the middle (the fine waveform's 1,024
 * columns are coarser than the screen there) */
static u32 fv_slot __attribute__((section(".data"))) = 0xFFFFFFFFu, fv_f0 __attribute__((section(".data"))) = 0;
u32 slc_fv_n __attribute__((section(".data"))) = 0;            /* the frames read for the view (0 none) */
int slc_fv_lo[126] __attribute__((section(".data")));
int slc_fv_hi[126] __attribute__((section(".data")));
#define fv_n slc_fv_n
#define fv_lo slc_fv_lo
#define fv_hi slc_fv_hi
u32 slc_fine_views __attribute__((section(".data"))) = 0;      /* (the gate counts) */
static int fine_was __attribute__((section(".data"))) = 0;
extern int smp_overlay_dirty;
/* v0.62 (impbox): the edit plays as it is made: two tenths of a second after the last change it
 * goes to the DSP (and the +Drive), so a trig or a key plays the slice as edited without YES */
static u32 live_at __attribute__((section(".data"))) = 0;
u32 slc_live_sends __attribute__((section(".data"))) = 0;
/* v0.62 (impbox): a slice played (a trig, the keyboard) is picked in the editor: the voices of
 * the editor's track, their notes as the frame last had them */
#define VOICE_TRACK ((volatile u32 *)0x80005308u)
#define CTL_FRAME ((volatile u16 *)0x80005E60u)
static u16 pl_note[16] __attribute__((section(".data")));
u32 slc_follows __attribute__((section(".data"))) = 0;
u32 slc_snaps __attribute__((section(".data"))) = 0;
static int vzoom __attribute__((section(".data"))) = 0;     /* 0..3: the height x 1, 2, 4, 8 */
u32 slc_view0 __attribute__((section(".data"))) = 0;        /* the view's first frame (v0.62: the gate reads it) */
#define view0 slc_view0
static int dirty __attribute__((section(".data"))) = 0;
static int pv_on __attribute__((section(".data"))) = 0;      /* FUNC + YES's preview playing */
static u32 pv_at __attribute__((section(".data"))) = 0;      /* v0.30: FRAMES when it started */
static int pv_loop __attribute__((section(".data"))) = 0;    /* v0.30: D: 0 once, 1 looping */
/* v0.40, the DT2's LINKED / UNLINKED END AND START POINTS (its manual, A.2.5 USING THE SLICE
 * EDITOR, 4: "By default, adjacent slices' end and start points are linked, meaning that by
 * moving the current slice's endpoint, you also move the next slice's start point. Use DATA
 * ENTRY knob A if you want to break this coupling"; the editor's screen, 1: its icon at the
 * top left). 1 linked (the DT2's default), 0 unlinked (v0.23..v0.39's only way); kept from
 * one opening of the editor to the next */
int slc_linked __attribute__((section(".data"))) = 1;

int slc_visible(void)
{
    return slc_state != S_OFF || (msg && FRAMES - msg_at < 2250u);
}

int slc_busy(void)                              /* a note is up (it goes after 1.5 s) */
{
    return msg && FRAMES - msg_at < 2250u;
}

static void note(const char *m)
{
    msg = m;
    msg_at = FRAMES;
}

static int track_slot(void)                     /* the active track's sample, if it is on SLICE */
{
    u32 t = ACTIVE_TRACK;
    if (!KIT || t > 15)
        return -2;
    volatile u8 *s = (volatile u8 *)SOUND(t);
    if ((signed char)s[0xDE] != SLICE_TYPE)
        return -2;
    /* SAMP 0 is OFF; v0.65: the global slot, in SAMP's bank (-1 OFF or a FLEX buffer) */
    return smp_word_g(*(volatile u16 *)(SOUND(t) + 20u + 2u * (u32)RECORD(SMP_SAMP_ID)[1]));
}

/* -- drawing --------------------------------------------------------------------------- */

static void on(void *c, int x, int y) { if (x >= 0 && x < 128 && y >= 0 && y < 64) SET_PIXEL(c, x, y, 1); }
static void off(void *c, int x, int y) { if (x >= 0 && x < 128 && y >= 0 && y < 64) SET_PIXEL(c, x, y, 0); }
static void hline(void *c, int x0, int x1, int y, int dot) { for (int x = x0; x <= x1; x++) if (!dot || !((x - x0) & 1)) on(c, x, y); }
static void vline(void *c, int x, int y0, int y1, int dot) { for (int y = y0; y <= y1; y++) if (!dot || !((y - y0) & 1)) on(c, x, y); }
static void clear(void *c, int x0, int y0, int x1, int y1) { for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) off(c, x, y); }
static void box(void *c, int x0, int y0, int x1, int y1)
{
    hline(c, x0 + 1, x1 - 1, y0, 0); hline(c, x0 + 1, x1 - 1, y1, 0);
    vline(c, x0, y0 + 1, y1 - 1, 0); vline(c, x1, y0 + 1, y1 - 1, 0);
}

static void popup(void *c, int x0, int y0, int x1, int y1)   /* a framed box over the page */
{
    clear(c, x0 - 1, y0 - 1, x1 + 1, y1 + 1);
    box(c, x0, y0, x1, y1);
}

static void secs(void *c, int x, int y, u32 f)
{
    u32 ms = f / 48u;
    LABEL(c, x, y, "%d.%d%dS", (int)(ms / 1000u), (int)(ms / 100u % 10u), (int)(ms / 10u % 10u));
}

/* -- v0.25: slices to the placed trigs, as the DT2's CREATE LINEAR / RANDOM LOCKS --------- */
/* The stock's own lock calls on the active track (the knob-and-held-trig path's: its
 * parameter set's vtable at 0x401db7fc, +0x40, +0x44, +0x48): a lock's value is the raw
 * value << 8, as setValue's; GET answers -1 for none. A track's trigs: its pattern track
 * (0x4003b2ea(0x4003efa8(owner), track)), its length (0x4004f896) and whether a step holds
 * a note trig (0x4004f0f4: a trig, and not a lock trig). Found in the emulator: a held
 * [TRIG] and a turned knob in GRID RECORDING reach 0x4003ceee through these. */
#define LOCK_GET ((int (*)(u32, u32, u32))0x40037C52u)            /* (this, id, step) */
#define LOCK_SET ((u32 (*)(u32, u32, u32, u32))0x40037CB6u)       /* (this, id, value << 8, step) */
#define LOCK_CLEAR ((u32 (*)(u32, u32, u32))0x40037D22u)          /* (this, id, step) */
#define UI_OWNER ((u32 (*)(void))0x4018A97Au)
#define PATTERN_OF ((u32 (*)(u32))0x4003EFA8u)
#define PTRACK ((u32 (*)(u32, u32))0x4003B2EAu)
#define PTRACK_LEN ((int (*)(u32))0x4004F896u)
#define PTRACK_NOTE ((u32 (*)(u32, u32))0x4004F0F4u)
#define GRID_TYPE 12
#define STEPS 128
static short lk_old[STEPS] __attribute__((section(".data")));       /* the SLICE locks before */
static int lk_kept __attribute__((section(".data"))) = 0;            /* lk_old holds them */
static u32 lk_rand __attribute__((section(".data"))) = 0x2545F491u;
int slc_alloc_n __attribute__((section(".data"))) = 0;               /* the trigs it locked */

static u32 ptrack(void)
{
    u32 owner = UI_OWNER();
    if (!owner || ACTIVE_TRACK > 15)
        return 0;
    u32 pat = PATTERN_OF(owner);
    return pat ? PTRACK(pat, ACTIVE_TRACK) : 0;
}

static int track_slices(void)                    /* the active track's slices: GRID's count, SLICE's own */
{
    u32 t = ACTIVE_TRACK;
    if (!KIT || t > 15)
        return 0;
    volatile u8 *s = (volatile u8 *)SOUND(t);
    if ((signed char)s[0xDE] == GRID_TYPE) {
        int gi = SOUND_VALUE(SOUND(t), SMP_GRID_ID) / 24;
        return smp_grids[gi > 4 ? 4 : gi];
    }
    int k = track_slot();
    if (k < 0)
        return 0;
    /* v0.90: the count alone (the slice area's entry, as smp_slices_get counts it), without
     * reading the table into a 768-byte buffer of its own; the rule below shares it */
    int n = 0;
    return smp_slices(k, &n) ? n : 0;
}

/* RANDOM 0: slice 1, 2, 3 .. on the note trigs in order (wrapping round the slices);
 * 1: a slice at random each. -> the trigs locked */
static int alloc_locks(int random)
{
    u32 tr = ptrack();
    int n = track_slices();
    if (!tr || n <= 0)
        return 0;
    if (n > 64)
        n = 64;                                 /* SLICE's top: slice 64 (v1.14: SLCE 127) */
    int len = PTRACK_LEN(tr);
    if (len > STEPS)
        len = STEPS;
    if (!lk_kept) {
        for (int k = 0; k < STEPS; k++)
            lk_old[k] = (short)(k < len ? LOCK_GET(0, SMP_SLICE_ID, (u32)k) : -1);
        lk_kept = 1;
    }
    int j = 0;
    lk_rand ^= FRAMES;
    for (int k = 0; k < len; k++) {
        if (!(PTRACK_NOTE(tr, (u32)k) & 0xFF))
            continue;
        int sl;
        if (random) {
            lk_rand ^= lk_rand << 13; lk_rand ^= lk_rand >> 17; lk_rand ^= lk_rand << 5;
            sl = (int)(lk_rand % (u32)n) + 1;
        } else
            sl = j % n + 1;
        LOCK_SET(0, SMP_SLICE_ID, (u32)smp_slice_raw(sl) << 8, (u32)k);
        j++;
    }
    slc_alloc_n = j;
    return j;
}

static void menu_draw(void *c)
{
    popup(c, 12, 1, 115, 61);
    static const char *items[MENU_N] = {"EDIT SLICE POINTS", "CREATE SLICE GRID", "CREATE LINEAR LOCKS",
                                        "CREATE RANDOM LOCKS", "CLEAR SLICE GRID"};
    for (int k = 0; k < MENU_N; k++) {
        int y = 51 - 9 * k;
        if (k == menu_sel)
            box(c, 15, y - 2, 112, y + 6);
        LABEL(c, 64, y, "%s", items[k]);
    }
    LABEL(c, 64, 4, "%s", "YES:OPEN  NO:CLOSE");
}

static void alloc_draw(void *c)                 /* GRID's, as the DT2 draws it */
{
    popup(c, 10, 12, 117, 54);
    static const char *items[2] = {"CREATE LINEAR LOCKS", "CREATE RANDOM LOCKS"};
    for (int k = 0; k < 2; k++) {
        int y = 43 - 10 * k;
        if (k == menu_sel)
            box(c, 13, y - 2, 114, y + 6);
        LABEL(c, 64, y, "%s", items[k]);
    }
    LABEL(c, 64, 17, "%s", "NO: EXIT");
}

static void grid_draw(void *c)
{
    popup(c, 10, 8, 117, 56);
    LABEL(c, 64, 47, "%s", "CREATE SLICE GRID");
    LABEL(c, 38, 37, "%s", "SLICES");
    LABEL(c, 38, 27, "%d", slc_grid_n);
    LABEL(c, 38, 19, "%s", "(E)");
    LABEL(c, 90, 37, "%s", "TR.DET");
    LABEL(c, 90, 27, "%s", grid_tr ? "ON" : "OFF");
    LABEL(c, 90, 19, "%s", "(H)");
    LABEL(c, 64, 10, "%s", "Y:CONFIRM  N:CANCEL");
}

static void wait_draw(void *c)
{
    int pct = 0;
    if (wait_go)                                /* (not another slot's read's) */
        smp_analysis(&pct);
    popup(c, 20, 20, 107, 44);
    LABEL(c, 64, 34, "%s", "READING THE SAMPLE");
    LABEL(c, 64, 25, "%d%%", pct > 100 ? 100 : pct);
}

static u32 view_n(void)
{
    u32 v = slc_nfr >> zoom;
    return v < 128u ? (slc_nfr < 128u ? slc_nfr : 128u) : v;
}

static int zmax(void)                           /* v0.62: the deepest zoom: a view of 128 frames */
{
    int z = 0;
    while (z < 16 && (slc_nfr >> (z + 1)) >= 128u)
        z++;
    return z;
}

/* v0.62: the view's own frames, read when they are few enough, each column's lowest and highest */
static int fine_ready(void)                     /* the cache is this view's */
{
    return slot >= 0 && fv_slot == (u32)slot && fv_f0 == view0 && fv_n == view_n();
}

static int fine_view(void)                      /* (the UI loop's edit_poll, never the draw) */
{
    u32 v = view_n();
    if (slot < 0 || v > FINE_MAX || v < 126u)
        return 0;
    if (fine_ready())
        return 1;
    const u8 *p = smp_frames_read(slot, view0, v);
    if (!p)
        return 0;
    for (u32 x = 0; x < 126u; x++) {
        u32 a = x * v / 126u, b = (x + 1u) * v / 126u;
        if (b <= a)
            b = a + 1u;
        int lo = 32767, hi = -32768;
        for (u32 i = a; i < b && i < v; i++) {
            int s16 = (short)(p[2u * i] | p[2u * i + 1u] << 8);
            if (s16 < lo) lo = s16;
            if (s16 > hi) hi = s16;
        }
        fv_lo[x] = lo;
        fv_hi[x] = hi;
    }
    fv_slot = (u32)slot;
    fv_f0 = view0;
    fv_n = v;
    slc_fine_views++;
    return 1;
}

/* v0.62 (impbox): FUNC + START / END: the point to the nearest zero crossing (a frame whose sign
 * differs from the one before), within 512 frames either way and inside [LO, HI] -> 1 moved */
static int snap_zero(u32 *pt, u32 lo, u32 hi)
{
    if (slot < 0)
        return 0;
    u32 f = *pt, a = f > 512u ? f - 512u : 0u, b = f + 512u < slc_nfr ? f + 512u : slc_nfr;
    if (b <= a + 1u)
        return 0;
    const u8 *p = smp_frames_read(slot, a, b - a);
    if (!p)
        return 0;
    u32 best = 0xFFFFFFFFu, bd = 0xFFFFFFFFu;
    int prev = (short)(p[0] | p[1] << 8);
    for (u32 i = 1; i < b - a; i++) {
        int cur = (short)(p[2u * i] | p[2u * i + 1u] << 8);
        if ((prev < 0) != (cur < 0)) {
            u32 at = a + i, d = at > f ? at - f : f - at;
            if (at >= lo && at <= hi && d < bd) {
                bd = d;
                best = at;
            }
        }
        prev = cur;
    }
    if (best == 0xFFFFFFFFu)
        return 0;
    *pt = best;
    slc_snaps++;
    return 1;
}

static int fx(u32 f)                            /* a frame's column in the view, or -1 */
{
    u32 v = view_n();
    if (f < view0 || f > view0 + v)
        return -1;
    return 1 + (int)((u32)((f - view0) >> 4) * 125u / ((v >> 4) + 1u));
}

static void edit_draw(void *c)
{
    clear(c, 0, 0, 127, 63);
    /* the top: < SLICE 01/08 > and the slice's length; LOOP on the right */
    /* v0.40: LINKED / UNLINKED (knob A), at the top left as the DT2's: two links joined,
     * or apart */
    box(c, 0, 57, 4, 61);
    if (slc_linked)
        box(c, 3, 57, 7, 61);
    else
        box(c, 5, 57, 9, 61);
    LABEL(c, 40, 57, "< SLICE %d%d/%d%d >", (slc_cur + 1) / 10, (slc_cur + 1) % 10, slc_ns / 10, slc_ns % 10);
    if (slc_ns)
        secs(c, 84, 57, slc_sl[3 * slc_cur + 1] - slc_sl[3 * slc_cur]);
    /* v0.30: D is the preview's play mode, drawn as the DT2's PLAY icons (owner): an arrow
     * to a bar, once; an arrow round a loop, looping */
    hline(c, 106, 116, 59, 0);
    on(c, 115, 58); on(c, 115, 60); on(c, 114, 57); on(c, 114, 61);
    if (pv_loop) {
        vline(c, 106, 56, 59, 0);
        hline(c, 106, 120, 56, 0);
        vline(c, 120, 56, 59, 0);
        hline(c, 117, 120, 59, 0);
    } else
        vline(c, 118, 56, 62, 0);
    hline(c, 0, 127, 54, 0);
    /* the waveform */
    /* v0.40: the waveform only when the read is this sample's, done (else HIRES may hold
     * another slot's: TRIM's, or a read that failed) */
    const u8 *hr = smp_analysis(0) == 2 && smp_analysis_slot() == slot ? smp_hires() : 0;
    int yc = 31, h = 20;
    u32 v = view_n();
    if (fine_ready()) {                         /* v0.62: the frames themselves, signed */
        for (int x = 1; x <= 126; x++) {
            int lo = (fv_lo[x - 1] * h << vzoom) / 32768, hi = (fv_hi[x - 1] * h << vzoom) / 32768;
            lo = lo < -h ? -h : lo > h ? h : lo;
            hi = hi < -h ? -h : hi > h ? h : hi;
            vline(c, x, yc + lo, yc + hi, 0);
        }
    } else
    for (int x = 1; x <= 126; x++) {
        u32 f0 = view0 + (u32)(x - 1) * (v / 126u);
        u32 col = slc_nfr ? (f0 >> 6) * 1024u / ((slc_nfr >> 6) + 1u) : 0;
        int a = (hr && col < 1024u ? hr[col] : 0) * h << vzoom;
        a /= 255;
        if (a > h) a = h;
        vline(c, x, yc - a, yc + a, 0);
    }
    /* the slices: each start a line with its number's box at the top; the picked one's
     * span lit, start and end solid; its loop point dotted */
    for (int k = 0; k < slc_ns; k++) {
        int xs = fx(slc_sl[3 * k]);
        if (xs >= 0) {
            vline(c, xs, yc - h - 1, yc + h + 1, k != slc_cur);
            if (k == slc_cur) {
                for (int yy = yc + h - 4; yy <= yc + h + 1; yy++)
                    hline(c, xs, xs + 5, yy, 0);
            }
        }
    }
    if (slc_ns) {
        int xe = fx(slc_sl[3 * slc_cur + 1]), xl = fx(slc_sl[3 * slc_cur + 2]);
        if (xe >= 0) {
            vline(c, xe, yc - h - 1, yc + h + 1, 0);
            hline(c, xe - 3, xe, yc - h - 1, 0);
        }
        if (xl >= 0)
            vline(c, xl, yc - h, yc + h, 1);
    }
    /* v0.30: where the preview is (owner: the track's playhead, drawn here before, drifted
     * with whatever the track was doing): the frames since it started, 32 a 1.5 kHz tick,
     * from the slice's start; wrapping round the slice when it loops, gone at its end */
    if (pv_on && slc_ns) {
        u32 *sl = &slc_sl[3 * slc_cur], len = sl[1] > sl[0] ? sl[1] - sl[0] : 1u;
        u32 run = (FRAMES - pv_at) * 32u;
        int xp = -1;
        if (pv_loop)
            run %= len;
        if (run < len)
            xp = fx(sl[0] + run);
        if (xp >= 2 && xp <= 125)
            for (int yy = yc - h - 1; yy <= yc + h + 1; yy++) {   /* cleared either side, so */
                off(c, xp - 1, yy);                              /* it reads over the wave */
                on(c, xp, yy);
                off(c, xp + 1, yy);
            }
    }
    hline(c, 0, 127, 9, 0);
    LABEL(c, 13, 1, "%s", "START");
    LABEL(c, 47, 1, "%s", "ZOOM");
    LABEL(c, 80, 1, "%s", "POS");
    LABEL(c, 113, 1, "%s", "END");
    if (msg && FRAMES - msg_at < 2250u) {
        popup(c, 24, 26, 103, 38);
        LABEL(c, 64, 29, "%s", msg);
    }
}

void slc_draw(void *c)
{
    if (slc_state == S_MENU)
        menu_draw(c);
    else if (slc_state == S_GRID)
        grid_draw(c);
    else if (slc_state == S_WAIT)
        wait_draw(c);
    else if (slc_state == S_EDIT)
        edit_draw(c);
    else if (slc_state == S_ALLOC)
        alloc_draw(c);
    if (slc_state != S_EDIT && msg && FRAMES - msg_at < 2250u) {
        popup(c, 20, 26, 107, 38);
        LABEL(c, 64, 29, "%s", msg);
    }
}

/* -- the work ---------------------------------------------------------------------------- */

static void from_starts(const u32 *st, int n)    /* each to the next start, the last to the end */
{
    slc_ns = n > SLMAX ? SLMAX : n;
    for (int k = 0; k < slc_ns; k++) {
        slc_sl[3 * k] = st[k];
        slc_sl[3 * k + 1] = k + 1 < slc_ns ? st[k + 1] : slc_nfr;
        slc_sl[3 * k + 2] = st[k];
    }
}

static void make_grid(void)
{
    u32 st[SLMAX];
    int n = slc_grid_n;
    if (grid_tr) {
        n = smp_onsets(st, slc_grid_n);
        if (n < 1) {
            st[0] = 0;
            n = 1;
        }
    } else {
        for (int k = 0; k < n; k++)
            st[k] = (u32)((slc_nfr / (u32)n) * (u32)k);
    }
    from_starts(st, n);
    if (smp_slices_set(slot, slc_sl, slc_ns) == 0)
        note(grid_tr ? "SLICED AT HITS" : "GRID MADE");
    else
        note("COULD NOT SAVE");
}

static void edit_open(void)
{
    slc_ns = smp_slices_get(slot, slc_sl);
    slc_cur = 0;
    zoom = 0;
    vzoom = 0;
    view0 = 0;
    dirty = 0;
    if (!slc_ns) {                                  /* none yet: one slice, the whole sample */
        u32 z = 0;
        from_starts(&z, 1);
        dirty = 1;
    }
    for (u32 v = 0; v < 16; v++)                /* v0.62: the notes sounding now are not "played" */
        pl_note[v] = CTL_FRAME[1u + v];
    fv_slot = 0xFFFFFFFFu;
    live_at = 0;
    slc_state = S_EDIT;
}

static void edit_close(void)
{
    if (dirty && smp_slices_set(slot, slc_sl, slc_ns) != 0)
        note("COULD NOT SAVE");
    slc_state = S_OFF;
}

static void follow_view(void)                   /* the picked slice's start in view */
{
    u32 v = view_n();
    u32 s = slc_sl[3 * slc_cur];
    if (s < view0 || s >= view0 + v)
        view0 = s > v / 4u ? s - v / 4u : 0u;
    if (view0 + v > slc_nfr)
        view0 = slc_nfr > v ? slc_nfr - v : 0u;
}

/* v0.40 (a user: "sometimes EDIT SLICE POINTS or CREATE SLICE GRID returns CANNOT READ IT
 * ... repeatedly selecting the option eventually works"; "the error appears, but the slices
 * are created on page 2 without the Slice Editor opening"): v0.23..v0.39 asked for the read
 * once and said CANNOT READ IT at its first refusal, and a refusal was usually only "not
 * now": the recorder's TRIM read of the last take still running (smp_analyse takes one read
 * at a time), a pool switch, the take still saving. CREATE SLICE GRID with TR.DET OFF made
 * the grid first and then asked: refused, the grid stood and the error showed. Now the menu
 * WAITS (NO leaves) until the read can start (link.c's smp_analyse_ui: ours first, and not
 * while the slot is not final), starts it again if something dropped it (a project switch,
 * or a failed read: three times), and says CANNOT READ IT only when the sample cannot be
 * read; a grid once made always opens the editor (its waveform blank if the read failed). */
static u32 wait_at __attribute__((section(".data"))) = 0;

static void wait_failed(void)
{
    if (wait_go)
        smp_analyse_cancel();
    if (wait_made) {                            /* the slices are made: their editor */
        edit_open();
        note("NO WAVEFORM");
        return;
    }
    if (wait_for == S_GRID && !grid_tr) {      /* even slices need no read: made, and edited */
        make_grid();
        edit_open();
        note("NO WAVEFORM");
        return;
    }
    note("CANNOT READ IT");
    slc_fails++;
    slc_state = S_OFF;
}

static void wait_try(void)                      /* start the read, if the slot can be read now */
{
    int r = smp_analyse_ui(slot);
    if (r > 0)
        return;                                 /* not now: waiting */
    if (r < 0) {
        wait_failed();
        return;
    }
    int i16;
    wait_go = 1;
    slc_nfr = smp_slot_frames(slot, &i16);      /* (a take saved meanwhile: its length) */
    if (wait_for == S_GRID && !grid_tr && !wait_made) {
        make_grid();                            /* even slices need no read: made now */
        wait_made = 1;
    }
}

static void start_analysis(int then)
{
    int i16;
    slc_nfr = smp_slot_frames(slot, &i16);
    if (!slc_nfr || !i16) {
        note("NO SAMPLE");
        slc_state = S_OFF;
        return;
    }
    wait_for = then;
    wait_go = 0;
    wait_made = 0;
    wait_again = 0;
    wait_at = 0;
    slc_state = S_WAIT;
    wait_try();
}

/* from the UI loop (page.c's wr_poll), every pass */
static void slice_preview(int on);

/* v0.62: the editor's live work, every UI pass */
static void edit_poll(void)
{
    if (fine_view() && !fine_was)
        smp_overlay_dirty = 1;                  /* drawn as soon as it is read */
    fine_was = fine_ready();
    /* the edit to the DSP (and the +Drive) once the knobs rest */
    if (dirty && live_at && (int)(FRAMES - live_at) > 300 && slot >= 0
        && smp_slices_set(slot, slc_sl, slc_ns) == 0) {
        dirty = 0;
        live_at = 0;
        slc_live_sends++;
    }
    /* a slice played on the editor's track, SLCE at NOTE: picked. (A voice whose note did not
     * change -- the same note again on the same voice -- is the same slice: nothing to pick) */
    u32 t = slc_open_track;
    if (!KIT || t > 15 || slc_ns < 1)
        return;
    u32 snd = SOUND(t);
    if (SOUND_VALUE(snd, SMP_SLICE_ID) >= 2)    /* SLCE a fixed slice: the notes pick nothing */
        return;
    for (u32 v = 0; v < 16; v++) {
        u16 w = CTL_FRAME[1u + v];
        if (VOICE_TRACK[v] != t) {
            pl_note[v] = w;
            continue;
        }
        if ((w >> 8) == (pl_note[v] >> 8))
            continue;
        pl_note[v] = w;
        int n = (int)((w + 128u) >> 8) - 24;    /* dnfw.sampler.program.slice_bounds: from C1 */
        int k = n % slc_ns;
        if (k < 0)
            k += slc_ns;
        if (k != slc_cur) {
            slc_cur = k;
            follow_view();
            slc_follows++;
        }
    }
}

void slc_poll(void)
{
    /* v0.42: a menu or dialog lets go when its page is gone or another track is active (as
     * leaving it with LEFT: CREATE RANDOM LOCKS keeps the locks it made); the editor saves
     * and closes on another track (as its YES / NO) */
    if (slc_state != S_OFF && ACTIVE_TRACK != slc_open_track) {
        if (slc_state == S_EDIT) {
            slice_preview(0);
            edit_close();
        } else {
            if (slc_state == S_WAIT && wait_go)
                smp_analyse_cancel();
            lk_kept = 0;
            slc_state = S_OFF;
        }
        slc_letgo++;
    } else if ((slc_state == S_ALLOC || slc_state == S_MENU || slc_state == S_GRID) && !page_up()) {
        lk_kept = 0;
        slc_state = S_OFF;
        slc_letgo++;
    }
    if (slc_state == S_EDIT)
        edit_poll();
    if (slc_state != S_WAIT) {
        wait_at = 0;
        return;
    }
    if (!wait_at)
        wait_at = FRAMES | 1u;
    /* v0.33: 2 minutes and still waiting or reading: give up. v0.40: SIGNED. v0.33..v0.39
     * compared FRAMES - (FRAMES | 1) unsigned in the pass that set it: with FRAMES even that
     * is 0xFFFFFFFF, "2 minutes" at once, and CANNOT READ IT on about every other try of any
     * sample longer than one 64 KB chunk (CREATE SLICE GRID, TR.DET OFF: its grid already
     * made, no editor) -- the user's report, reproduced in the emulator (gate: slice) */
    if ((int)(FRAMES - wait_at) > 180000) {
        wait_failed();
        return;
    }
    if (!wait_go) {
        wait_try();
        return;
    }
    int st = smp_analysis(0);
    if (st == 0 || smp_analysis_slot() != slot) {   /* dropped (a project switch): again */
        wait_go = 0;
        return;
    }
    if (st == 2) {
        if (wait_for == S_GRID && !wait_made)
            make_grid();                        /* TR.DET: at the hits the read found */
        edit_open();                            /* v0.26: on to the editor, as the DT2's */
    } else if (st < 0) {
        if (++wait_again < 3)
            wait_go = 0;                        /* the next pass starts it again */
        else
            wait_failed();
    }
}

static u32 step_of(void)                        /* a detent: a 128th of the view */
{
    /* v0.27: the same with FUNC held (owner: FUNC is held for FUNC + YES's preview between
     * every small move; v0.23..v0.26 moved a frame a detent with FUNC, which crawled) */
    u32 s = view_n() / 128u;
    return s ? s : 1u;
}

static void move(u32 *v, int d, u32 lo, u32 hi)
{
    u32 s = step_of() * (u32)(d < 0 ? -d : d);
    if (d < 0)
        *v = *v > lo + s ? *v - s : lo;
    else
        *v = *v + s < hi ? *v + s : hi;
}

static void edit_knob(int idx, int d)
{
    if (!slc_ns && idx != 6 && idx != 7)
        return;
    u32 *s = &slc_sl[3 * slc_cur], *e = s + 1, *l = s + 2;
    /* v0.40, LINKED: the neighbour that touches this slice (the previous one's end at this
     * start, the next one's start at this end) moves with it; each keeps a frame at least */
    u32 *pe = slc_linked && slc_cur > 0 && s[-2] == *s ? s - 2 : 0;           /* previous end */
    u32 *ns = slc_linked && slc_cur + 1 < slc_ns && s[3] == *e ? s + 3 : 0;   /* next start */
    switch (idx) {
    case 1:                                                       /* A: LINKED / UNLINKED (v0.40) */
        slc_linked = d < 0;
        return;
    case 4:                                                       /* D: the preview's mode (v0.30) */
        pv_loop = d > 0;
        note(pv_loop ? "PREVIEW LOOPS" : "PREVIEW ONCE");   /* v0.88 (Q-D-8): it is the preview's, not the trig's */
        (void)l;
        return;
    case 5:                                                       /* E START */
        move(s, d, pe ? s[-3] + 1u : 0u, *e - 1u);
        if (func)                               /* v0.62: FUNC: to the nearest zero crossing */
            snap_zero(s, pe ? s[-3] + 1u : 0u, *e - 1u);
        if (*l < *s) *l = *s;
        if (pe) {
            *pe = *s;
            if (s[-1] >= *pe) s[-1] = *pe - 1u;  /* its loop inside it */
        }
        break;
    case 6:                                                       /* F ZOOM; FUNC: the height */
        if (func)
            vzoom = vzoom + d < 0 ? 0 : vzoom + d > 3 ? 3 : vzoom + d;
        else
            zoom = zoom + d < 0 ? 0 : zoom + d > zmax() ? zmax() : zoom + d;
        follow_view();
        return;
    case 7: {                                                     /* G POS */
        if (func && slc_ns) {                   /* v0.26, FUNC + G: the whole slice moves, */
            u32 len = *e - *s, lo = *l - *s;    /* its length kept (the DT2's) */
            u32 st3 = view_n() / 128u ? view_n() / 128u : 1u;   /* (not FUNC's fine step) */
            u32 a = st3 * (u32)(d < 0 ? -d : d);
            if (d < 0)
                *s = *s > a ? *s - a : 0u;
            else
                *s = *s + a + len <= slc_nfr ? *s + a : slc_nfr - len;
            *e = *s + len;
            *l = *s + lo;
            follow_view();
            dirty = 1;
            return;
        }
        u32 v = view_n(), m = slc_nfr > v ? slc_nfr - v : 0u, st2 = v / 16u ? v / 16u : 1u;
        u32 a = st2 * (u32)(d < 0 ? -d : d);
        view0 = d < 0 ? (view0 > a ? view0 - a : 0u) : (view0 + a < m ? view0 + a : m);
        return;
    }
    case 8:                                                       /* H END */
        move(e, d, *s + 1u, ns ? ns[1] - 1u : slc_nfr);
        if (func)                               /* v0.62: FUNC: to the nearest zero crossing */
            snap_zero(e, *s + 1u, ns ? ns[1] - 1u : slc_nfr);
        if (*l >= *e) *l = *e - 1u;
        if (ns) {
            *ns = *e;
            if (ns[2] < *ns) ns[2] = *ns;       /* its loop inside it */
        }
        break;
    default: return;
    }
    dirty = 1;
    live_at = FRAMES | 1u;
}

/* v0.26: FUNC + YES plays the current slice while held (the recorder's preview, after the
 * engine's mix: rec.c's TRIM preview), as the DT2's slice editor previews it */
#define CMD_PREVIEW 9
extern u32 smp_command(u32 cmd, u32 src, u32 chan, u32 thres, u32 dest_frames);
/* (pv_on, pv_at, pv_loop: with the editor's state, above) */

static void slice_preview(int on)
{
    if (on && slc_ns && slot >= 0) {
        u32 *sl = &slc_sl[3 * slc_cur];
        smp_command(CMD_PREVIEW, (u32)slot, sl[0], sl[1], (u32)pv_loop);   /* v0.30: and its mode */
        pv_on = 1;
        pv_at = FRAMES;
    } else if (pv_on) {
        smp_command(CMD_PREVIEW, (u32)(slot < 0 ? 0 : slot), 0, 0, 0);
        pv_on = 0;
    }
}

/* the slice editor's keys, as the DT2's (its manual, A.2.5 USING THE SLICE EDITOR):
 * LEFT / RIGHT the previous / next slice; FUNC + RIGHT splits the current slice in two (the
 * others as they were); FUNC + LEFT removes it (the audio stays); FUNC + YES previews it
 * while held; YES or NO closes the editor. v0.25's FUNC + YES added a slice at the view's
 * middle, which could land out of sight, and FUNC + NO removed one. */
static void edit_key(u32 code, int chord)
{
    int fn = chord || func;
    if (code == K_RIGHT && fn) {                 /* split the current slice in two */
        if (slc_ns == 0 && slc_nfr > 1u) {        /* none yet: the whole sample is one */
            slc_sl[0] = 0;
            slc_sl[1] = slc_nfr;
            slc_sl[2] = 0;
            slc_ns = 1;
            slc_cur = 0;
        }
        if (slc_ns > 0 && slc_ns < SLMAX) {
            u32 *c = &slc_sl[3 * slc_cur];
            u32 st = c[0], en = c[1];
            if (en > st + 1u) {
                u32 mid = st + (en - st) / 2u;
                for (int k = slc_ns; k > slc_cur + 1; k--)     /* room after the current */
                    for (int w = 0; w < 3; w++)
                        slc_sl[3 * k + w] = slc_sl[3 * (k - 1) + w];
                c[1] = mid;
                if (c[2] >= mid)
                    c[2] = st;
                slc_sl[3 * (slc_cur + 1)] = mid;
                slc_sl[3 * (slc_cur + 1) + 1] = en;
                slc_sl[3 * (slc_cur + 1) + 2] = mid;
                slc_ns++;
                follow_view();
            }
        }
        dirty = 1;
    } else if (code == K_LEFT && fn) {           /* remove the current slice */
        if (slc_ns > 0) {
            for (int k = slc_cur; k + 1 < slc_ns; k++)
                for (int w = 0; w < 3; w++)
                    slc_sl[3 * k + w] = slc_sl[3 * (k + 1) + w];
            slc_ns--;
            if (slc_cur >= slc_ns)
                slc_cur = slc_ns > 0 ? slc_ns - 1 : 0;
            dirty = 1;
        }
    } else if (code == K_LEFT && slc_cur > 0) {
        slc_cur--;
        follow_view();
    } else if (code == K_RIGHT && slc_cur + 1 < slc_ns) {
        slc_cur++;
        follow_view();
    } else if (code == K_YES && fn) {
        slice_preview(1);
    } else if (code == K_YES || code == K_NO) {
        slice_preview(0);
        edit_close();
    }
}

/* the UI queue (rec.c's smp_ui_pop asks here first): -> 1 if the item was ours */
int slc_pop(u8 *it)
{
    u32 code = (u32)it[4] << 24 | (u32)it[5] << 16 | (u32)it[6] << 8 | it[7];
    u32 flags = (u32)it[8] << 24 | (u32)it[9] << 16 | (u32)it[10] << 8 | it[11];
    int press = it[0] == IT_KEY && (flags & F_PRESS) && !(flags & F_RELEASE);
    extern int smp_func_held;                   /* v0.25: rec.c keeps FUNC for all (the key */
    func = smp_func_held;                       /* items' bit 1 is not FUNC: see there) */
    if (it[0] == IT_KEY && code == K_FUNC)
        return 0;                               /* FUNC goes on to stock */
    if (slc_state == S_OFF) {
        extern int smp_lst_open, smp_fb_open;   /* v0.26: YES with the sample list or the */
        if (smp_lst_open || smp_fb_open)        /* browser up is theirs (keep the sample), */
            return 0;                           /* not the slice menus' */
        /* v0.29: FUNC + a key may put up a stock question over the page (FUNC + SETTINGS:
         * "SAVE ALL PATTERNS AND PROJ SETTINGS? Y/N", owner's photo): its YES or NO is the
         * question's, not the slice menus' */
        /* v0.33: only FUNC + a page or menu key (1..8: TRIG..MOD, PRESET, SETTINGS) can put up
         * such a question; v0.29..v0.32 took any FUNC combo (FUNC + an arrow, a [TRIG], ...),
         * and the next YES on a SLICE track was swallowed (the owner: YES did nothing) */
        if (press && func && code >= 1 && code <= 8)
            slc_stock_asked = 1;
        if (press && (code == K_YES || code == K_NO) && slc_stock_asked && !func) {
            slc_stock_asked = 0;
            return 0;
        }
        /* v0.30: YES with a [TRIG] held (TRIG + YES: stock's sound preview) is stock's. v0.33:
         * the [TRIG] keys only (25..40), not any key: MACHINE SEL (FUNC + SRC) takes its
         * keys' releases itself, so SRC stayed "held" and every later YES was stock's until
         * SRC was pressed again (the owner's dead SLICE and GRID menus; held_lo 0x404 in the
         * emulator after it) */
        extern int smp_trig_held(void);
        if (press && code == K_YES && (smp_trig_held() || ((int (*)(u32))0x4011F7E4u)(9)))     /* v1.22: nor with TEMPO held (9; stock's own answer) */
            return 0;
        /* YES on a SLICE track's page opens the menu */
        if (!page_up())
            slc_page_seen = 0;                  /* v0.42: another page or track is up */
        if (press && code == K_YES && slc_page_seen == 2 && !func) {   /* v0.25: GRID's ALLOCATE SLICE */
            menu_sel = 0;
            lk_kept = 0;
            slc_open_track = ACTIVE_TRACK;
            slc_state = S_ALLOC;
            return 1;
        }
        if (press && code == K_YES && slc_page_seen == 1 && !func) {
            slc_open_track = ACTIVE_TRACK;
            int k = track_slot();
            if (k == -2)
                return 0;
            slot = k;
            if (k < 0 || !smp_slot_frames(k, 0)) {
                note("NO SAMPLE ON SAMP");
                return 1;
            }
            if (!smp_area_ok()) {
                note("SLICE AREA IN USE");
                return 1;
            }
            menu_sel = 0;
            slc_state = S_MENU;
            return 1;
        }
        if (press && ((code >= 1 && code <= 8) || code == 16 || code == 23 || code == 24 || code == 50))
            slc_page_seen = 0;                  /* off the page: smp_page.c says when it is back */
        return 0;
    }
    if (slc_state == S_WAIT) {                  /* nothing while it reads, but NO leaves (v0.33: */
        /* v0.40 review: the transport (RECORD, PLAY, STOP: 19..21) is stock's while the menu
         * waits (up to 2 minutes), as it is under stock's own menus; v0.33..v0.40 swallowed it */
        if (it[0] == IT_KEY && code >= K_REC && code <= K_STOP)
            return 0;
        if (press && code == K_NO) {            /* a read that never ends must not hold every key) */
            if (wait_go)                        /* v0.40: (only ours: not TRIM's while waiting) */
                smp_analyse_cancel();
            slc_state = S_OFF;
            return 1;
        }
        return it[0] == IT_KEY || it[0] == IT_KNOB;
    }
    if (it[0] == IT_KNOB) {
        int d = (signed char)it[8];
        if (code < 1 || code > 9)
            return 0;
        if (slc_state == S_GRID) {
            if (code == 5 && func) {            /* v0.62 (Wolljamin): FUNC + E jumps */
                static const signed char stop[6] = {2, 4, 8, 16, 32, 64};   /* a detent a jump */
                int n = slc_grid_n, k;
                for (; d > 0; d--) {
                    for (k = 0; k < 5 && stop[k] <= n; k++)
                        ;
                    n = n >= 64 ? 64 : stop[k];
                }
                for (; d < 0; d++) {
                    for (k = 5; k > 0 && stop[k] >= n; k--)
                        ;
                    n = n <= 2 ? 2 : stop[k];
                }
                slc_grid_n = n;
                slc_grid_jumps++;
            } else if (code == 5)
                slc_grid_n = slc_grid_n + d < 2 ? 2 : slc_grid_n + d > 64 ? 64 : slc_grid_n + d;
            else if (code == 8)
                grid_tr = d > 0;
        } else if (slc_state == S_EDIT) {
            edit_knob((int)code, d);
        }
        return 1;
    }
    if (it[0] != IT_KEY)
        return 0;
    int ours = code == K_YES || code == K_NO || (code >= K_UP && code <= K_RIGHT) || (code >= 41 && code <= 48);
    if (!ours)
        return 0;
    if (!press) {
        if (code == K_YES && pv_on)             /* v0.26: the preview while held */
            slice_preview(0);
        return 1;
    }
    int chord = func;
    if (slc_state == S_ALLOC) {
        if (code == K_UP || code == K_DOWN)
            menu_sel ^= 1;
        else if (code == K_NO) {                /* v0.60 (impbox): NO exits, the locks kept, as the
                                                 * DT2's manual says ("Press [NO] to exit the menu");
                                                 * it put the old ones back, so RANDOM seemed to do nothing */
            lk_kept = 0;
            slc_state = S_OFF;
        } else if (code == K_YES) {
            int n = alloc_locks(menu_sel);
            if (!n)
                note("NO TRIGS TO LOCK");
            if (menu_sel == 0 || !n) {               /* LINEAR: done; RANDOM: again on YES */
                lk_kept = 0;
                slc_state = S_OFF;
            }
        } else if (code == K_LEFT) {                 /* kept, closed */
            lk_kept = 0;
            slc_state = S_OFF;
        }
    } else if (slc_state == S_MENU) {
        if (code == K_UP)
            menu_sel = (menu_sel + MENU_N - 1) % MENU_N;
        else if (code == K_DOWN)
            menu_sel = (menu_sel + 1) % MENU_N;
        else if (code == K_NO)
            slc_state = S_OFF;
        else if (code == K_YES && menu_sel == 0)
            start_analysis(S_EDIT);
        else if (code == K_YES && menu_sel == 1)
            slc_state = S_GRID;
        else if (code == K_YES && menu_sel == 4) {   /* v0.29: CLEAR SLICE GRID: none, it plays whole */
            note(smp_slices_set(slot, 0, 0) == 0 ? "SLICES CLEARED" : "NOTHING TO CLEAR");
            slc_state = S_OFF;
        } else if (code == K_YES) {                  /* v0.25: CREATE LINEAR / RANDOM LOCKS */
            lk_kept = 0;
            if (!alloc_locks(menu_sel == 3))
                note("NO TRIGS TO LOCK");
            lk_kept = 0;
            slc_state = S_OFF;
        }
    } else if (slc_state == S_GRID) {
        if (code == K_NO)
            slc_state = S_OFF;
        else if (code == K_YES) {
            /* the transients need the sample read; v0.40: even slices too wait for it to be
             * readable (made as its read starts, wait_try), then on to the editor */
            start_analysis(S_GRID);
        }
    } else if (slc_state == S_EDIT) {
        edit_key(code, chord);
    }
    return 1;
}

/* v0.23, the DT2's SLICES trig mode: in KEYBOARD mode, on a SLICE track whose SLCE is NOTE,
 * trig key K plays slice K + 1 (the note C1 + K, which SLCE's NOTE mode turns into slice K:
 * dnfw.sampler.program.slice_bounds), as one note. Everything else stock's: the call the
 * KeyboardView makes for a key's notes (0x40058be8, coldfire.py's KEYNOTES_SITE) comes here.
 * VEC is the stock vector (begin, end, capacity) of 32-bit notes; -> nonzero: notes given. */
/* v0.25: GRID too (its SLICE at NOTE), and more than 16 slices: KEYBOARD's octave (stock's,
 * [KEYBOARD] + [UP]/[DOWN], or [UP]/[DOWN] with U/D KEY MODE at KB OCT) moves the keys on
 * by 16 slices an octave, as the DT2's octave moves its notes on. The octave is read from
 * the note stock gives [TRIG 9] (the octave's lowest; KB_C0 at the middle octave). */
#define GRID_TYPE 12                            /* dnfw.sampler.machines.TYPE_OF["GRID"] */
#define KB_C0 60u
u32 slc_kb_c __attribute__((section(".data"))) = 0;
/* v0.90 (the owner, 2026-12-06: "map to trig keys sequentially (and across pages) when keyboard
 * mode is folded in a certain key" -- "c chromatic"): KEYBOARD's setup at MODE FOLDED, SCALE
 * CHROMATIC and ROOT C (stock lays that out as the plain, unfolded keyboard: a chromatic scale
 * has nothing to fold), on a SLICE track with slices or a GRID track, SLCE at NOTE: [TRIG] k plays
 * slice k, in order, and each KEYBOARD octave up from the middle one is the next 16 slices
 * (OCT +1: 17-32 ..). Keys past the last slice, and every key below the middle octave, are silent. Every other state: stock's notes, as
 * v0.48. Read through stock's own getters, as KEYNOTES (0x40034460) reads them itself: the
 * pattern (0x4018a97a), the active track's part of it (0x4003efa8), MODE (0x4003bc16: 1
 * FOLDED), SCALE (0x4003bdb2: -1 CHROMATIC), ROOT (0x4003bce2: 0 C), each the track's or the
 * pattern's as its PER TRACK switch says; the octave (0x40050564 of 0x4003f00c: 5 the
 * middle, its low byte). The notes stay those the engine already maps (24 + slice): a pattern
 * recorded this way plays the same slices unfolded. */
#define KB_PAT ((u32 (*)(void))0x4018A97Au)
#define KB_TRK ((u32 (*)(u32))0x4003EFA8u)
#define KB_MODE ((u32 (*)(u32))0x4003BC16u)
#define KB_SCALE ((u32 (*)(u32))0x4003BDB2u)
#define KB_ROOT ((u32 (*)(u32))0x4003BCE2u)
#define KB_OSRC ((u32 (*)(u32))0x4003F00Cu)
#define KB_OCT ((u32 (*)(u32))0x40050564u)
#define KB_FOLDED 1
#define KB_MID_OCT 5
u32 slc_fold_n __attribute__((section(".data"))) = 0;      /* keys answered by the rule (the gate counts) */

static int fold_slot(u32 k)                     /* key K's slice under the rule; -1 stock's notes */
{
    u32 t = ACTIVE_TRACK;
    if (!KIT || t > 15)
        return -1;
    u32 snd = SOUND(t);
    int ty = (signed char)((volatile u8 *)snd)[0xDE];
    if ((ty != SLICE_TYPE && ty != GRID_TYPE) || SOUND_VALUE(snd, SMP_SLICE_ID) != 0)
        return -1;
    u32 pat = KB_PAT(), trk = KB_TRK(pat);
    if ((signed char)KB_MODE(trk) != KB_FOLDED || (signed char)KB_SCALE(trk) != -1
        || (signed char)KB_ROOT(trk) != 0)
        return -1;
    int n = track_slices();                     /* GRID's count; SLICE's own (none: whole sample) */
    if (n <= 0)
        return -1;
    int o = (signed char)KB_OCT(KB_OSRC(pat)) - KB_MID_OCT;
    int idx = (int)k + 16 * o;
    slc_fold_n++;
    return o >= 0 && idx < n ? idx : 64;        /* 64: past the last slice, or below the middle octave: silent */
}

u32 slc_keynotes(u32 kbd, u32 *vec, u32 k)
{
    /* v0.48 (impbox; the owner: "keep the dt2 stock behavior for slices"): every key plays
     * its own note, as the DT2's KEYBOARD does with SLICE at NOTE ("slices play from C1 and
     * upwards, wrapping around after the last slice", its manual 8.5.2): the same slice as a
     * trig with that note (v0.26..v0.47 ranked the lit keys' notes instead, which put the
     * keyboard's C one slice off a C trig's, and on the last slice). The DSP turns the note
     * into its slice. Kept as the site's target (coldfire.py KEYNOTES_SITE): stock's call */
    slc_kb_c = k;
    int idx = k < 16u ? fold_slot(k) : -1;
    if (idx >= 0) {
        if (idx >= SLMAX || !vec || !vec[0] || vec[2] < vec[0] + 4u)
            return 0;                           /* past the last slice: silent (no notes) */
        *(u32 *)vec[0] = 24u + (u32)idx;        /* the DSP: (note - 24) mod n, so slice idx itself */
        vec[1] = vec[0] + 4u;
        return 1;
    }
    return KEYNOTES(kbd, vec, k);
}
