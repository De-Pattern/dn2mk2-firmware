/* STEREO DIAGNOSTIC (branch stereo-diag; the owner's unit only, never released).
 *
 * A tester on v0.76-t4: a stereo sample on voices 9-16 plays its left channel only, on the main
 * out and on the track outputs, and alone on a high voice it plays the mono mix. The emulator
 * cannot show why: its sum table holds voices 0..7 only. The DSP's stereo code (stereo.py _diag)
 * copies, every block, what stock's sum and our hooks read into the pool's DIAG area; this file
 * fetches it over the TDM link back (link.c smp_diag_fetch) while FUNC is held and draws it over
 * the screen. Each new hold of FUNC shows the next page. It changes nothing in the sound.
 *
 * The DIAG area (stereo.py DIAG_WORDS, 230 words from pool byte REC_END - 0x101000):
 *   w0 a block count             w1..8 the sum's track entries (16 x 16 bits)
 *   w9..12 its fade bytes (16)   w13..28 its block pointers (0x257ea8)
 *   w29..44 the pan stage's block pointers (0x254a60)
 *   w45 ANY   w46..49 VOICE[slot]   w50..53 LADDR[slot][0]   w54..57 MONO[slot]
 *   w186..189 RBLK[slot]'s held peak (x x x 1e10)   w198 + 2 v voice v's stereo buffer L side's,
 *   w199 + 2 v its R side's */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define D __attribute__((section(".data")))

#define NOW (*(volatile u32 *)0x4058E8D4u)        /* the UI's clock, 1.5 kHz */
#define SET_PIXEL ((void (*)(void *, int, int, int))0x40113B90)
#define TEXT      ((void (*)(void *, u32, int, int, int, const char *, ...))0x4011545C)
#define FONT      0x44507ED8u
#define LEFT 0

#ifndef REC_END
#error "REC_END comes from the build (dnfw.sampler.machines)"
#endif
#define DG_WOFF ((REC_END - 0x101000u) / 4u)      /* stereo.py _diag_off(): BANK_AREA - 0x1000 */
#define DG_N 230u
#define DG_PAGES 6
#define DG_HOLD 900u                             /* FUNC held 0.6 s before the page shows */
#define DG_EVERY 450u                            /* a fetch every 0.3 s while it shows */

extern int smp_func_held, smp_overlay_dirty;
extern int smp_diag_fetch(volatile u8 *dst, u32 woff, u32 n);
extern int smp_diag_whole(volatile u8 *dst, u32 n);
extern void smp_diag_release(volatile u8 *dst);

static volatile u32 dg_rx[DG_N] D;               /* the words as they come in */
static u32 dg_show[DG_N] D;                      /* the last whole fetch */
static int dg_have D = 0, dg_page D = -1, dg_held D = 0, dg_up D = 0, dg_asked D = 0;
static u32 dg_since D = 0, dg_at D = 0;
u32 dg_fetches D = 0, dg_wholes D = 0;

static u32 w(int k) { return k >= 0 && k < (int)DG_N ? dg_show[k] : 0u; }
static u32 h16(int k) { return (w(1 + k / 2) >> (16 * (k & 1))) & 0xFFFFu; }       /* track entry k */
/* a held peak for the screen (x x x 1e10): as it is below 100000, then thousands (k), then millions (M) */
static int pk(int k) { u32 v = w(k); return v < 100000u ? (int)v : v < 100000000u ? (int)(v / 1000u) : (int)(v / 1000000u); }
static const char *pkk(int k) { u32 v = w(k); return v < 100000u ? "" : v < 100000000u ? "k" : "M"; }
static u32 b8(int k) { return (w(9 + k / 4) >> (8 * (k & 3))) & 0xFFu; }          /* fade byte k */

int dg_visible(void) { return dg_up; }

/* 0.84-t7: off in builds for testers. A tester on t5 met it: FUNC held 0.6 s blacked out the
 * screen with "DIAG 3/6 WAITING ASK 0 GOT 0", and its fetches take the link back while it shows.
 * Build with -DDG_ENABLE=1 for the owner's unit only. */
#ifndef DG_ENABLE
#define DG_ENABLE 0
#endif

void dg_poll(void)
{
    if (!DG_ENABLE)
        return;
    if (!smp_func_held) {
        if (dg_held) {
            dg_held = 0;
            if (dg_up) {
                dg_up = 0;
                smp_overlay_dirty = 1;
            }
            smp_diag_release((volatile u8 *)dg_rx);
            dg_asked = 0;
        }
        return;
    }
    if (!dg_held) {                              /* a new hold: the next page */
        dg_held = 1;
        dg_since = NOW;
        dg_page = (dg_page + 1) % DG_PAGES;
    }
    if (!dg_up && NOW - dg_since >= DG_HOLD) {
        dg_up = 1;
        smp_overlay_dirty = 1;
    }
    if (!dg_up)
        return;
    if (dg_asked && smp_diag_whole((volatile u8 *)dg_rx, DG_N)) {
        for (u32 k = 0; k < DG_N; k++)
            dg_show[k] = dg_rx[k];
        dg_have = 1;
        dg_asked = 0;
        dg_wholes++;
        smp_overlay_dirty = 1;
    }
    if (NOW - dg_at >= DG_EVERY && smp_diag_fetch((volatile u8 *)dg_rx, DG_WOFF, DG_N)) {
        dg_asked = 1;
        dg_at = NOW;
        dg_fetches++;
    }
}

/* lines from the top, 8 pixels apart (TEXT's y counts from the bottom) */
#define Y(r) (55 - 9 * (r))
#define Y7(r) (57 - 7 * (r))           /* nine lines, for the buffer pages */

void dg_draw(void *c)
{
    for (int y = 0; y < 64; y++)
        for (int x = 0; x < 128; x++)
            SET_PIXEL(c, x, y, 0);
    if (!dg_have) {
        TEXT(c, FONT, 2, Y(0), LEFT, "DIAG %d/6: WAITING", dg_page + 1);
        TEXT(c, FONT, 2, Y(2), LEFT, "ASKED %d GOT %d", (int)dg_fetches, (int)dg_wholes);
        return;
    }
    switch (dg_page) {
    case 0:                                      /* the sum's tables: track and fade per pass */
        TEXT(c, FONT, 2, Y7(0), LEFT, "1 SUM TRK FADE #%d", (int)(w(0) & 0xFFFF));
        for (int r = 0; r < 4; r++) {
            TEXT(c, FONT, 2, Y7(1 + r), LEFT, "T%d: %x %x %x %x", 4 * r, h16(4 * r), h16(4 * r + 1),
                 h16(4 * r + 2), h16(4 * r + 3));
            TEXT(c, FONT, 2, Y7(5 + r), LEFT, "F%d: %x %x %x %x", 4 * r, b8(4 * r), b8(4 * r + 1),
                 b8(4 * r + 2), b8(4 * r + 3));
        }
        break;
    case 1:                                      /* the sum's block pointers (low 16 bits) */
    case 2:                                      /* the pan stage's */
    {
        int b = dg_page == 1 ? 13 : 29;
        TEXT(c, FONT, 2, Y(0), LEFT, dg_page == 1 ? "2 SUM BLOCKS 257EA8" : "3 PAN BLOCKS 254A60");
        for (int r = 0; r < 4; r++)
            TEXT(c, FONT, 2, Y(1 + r), LEFT, "%d: %x %x %x %x", 4 * r,
                 w(b + 4 * r) & 0xFFFF, w(b + 4 * r + 1) & 0xFFFF, w(b + 4 * r + 2) & 0xFFFF,
                 w(b + 4 * r + 3) & 0xFFFF);
        TEXT(c, FONT, 2, Y(5), LEFT, "HI %x %x", w(b) >> 16, w(b + 15) >> 16);
        break;
    }
    case 3:                                      /* the stereo slots */
        TEXT(c, FONT, 2, Y(0), LEFT, "4 SLOTS ANY %d #%d", (int)w(45), (int)(w(0) & 0xFFFF));
        for (int sl = 0; sl < 4; sl++)
            TEXT(c, FONT, 2, Y(1 + sl), LEFT, "S%d V%d %s M%d R%d%s", sl, (int)w(46 + sl) + 1,
                 w(50 + sl) ? "ON " : "off", (int)w(54 + sl), pk(186 + sl), pkk(186 + sl));
        break;
    default:                                     /* every voice's stereo buffer, L and R */
    {
        int v0 = dg_page == 4 ? 0 : 8;
        TEXT(c, FONT, 2, Y7(0), LEFT, "%d BUF L R V%d-%d", dg_page + 1, v0 + 1, v0 + 8);
        for (int r = 0; r < 8; r++) {
            int v = v0 + r;
            TEXT(c, FONT, 2, Y7(1 + r), LEFT, "V%d", v + 1);
            TEXT(c, FONT, 24, Y7(1 + r), LEFT, "L %d%s", pk(198 + 2 * v), pkk(198 + 2 * v));
            TEXT(c, FONT, 76, Y7(1 + r), LEFT, "R %d%s", pk(199 + 2 * v), pkk(199 + 2 * v));
        }
        break;
    }
    }
}
