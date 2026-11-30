/* External-engine capture. No USB, allocation, logging or filesystem work in
 * the frame interrupt. Published queue cells are immutable until consumed.
 * ColdFire has one core: the producer interrupts the MIDI consumer, never vice
 * versa. Volatile aligned indices plus compiler barriers publish whole cells.
 */
#include "wr_gen.h"
#include "bridge.h"
#include "sound.h"
#include "ui.h"

#define D __attribute__((section(".data"), aligned(4)))
#define BARRIER() __asm__ volatile ("" ::: "memory")
#define NOTE(v) (1u + (v))
#define VELOCITY(v) (26u + (v))
#define LEVEL(v) (58u + (v))
#define MACHINE(v) (74u + (v))
#define SLOT(v, s) (84u + 73u * (v) + (s))
#define ON 17u
#define OFF 18u

static ScEvent queue[SC_QUEUE] D;
static ScEvent previous[SC_VOICES] D;
static sc_u8 valid[SC_VOICES] D;
/* Knob/smoothing snapshots are replaceable; note edges are not. Reuse the
 * capture cache as a per-voice mailbox, with a generation protecting a MIDI
 * task read interrupted by the frame producer. Published queue cells stay
 * immutable. Sequence numbers describe exported packets, not replaced states. */
static volatile sc_u32 state_gen[SC_VOICES] D, state_serial D;
static sc_u32 state_seen[SC_VOICES] D, state_cursor D;
static volatile sc_u32 state_done D;
static volatile sc_u32 head D, tail D, fault D, epoch D;
static volatile sc_u32 seen_epoch D;
static sc_u32 was_playing D;
/* Producer-owned policy; it is recomputed before each complete capture. */
static sc_u32 capture_at D, capture_clocked D;
static volatile sc_u32 capture_policy D;
enum { SC_CAPTURE_SKIP_STABLE = 2 };


static sc_u16 sequence D;
volatile sc_u32 sc_overflows D, sc_queued D, sc_exported D;
volatile sc_u32 sc_sent D, sc_retries D;
volatile sc_u32 sc_edit_mask D;
static volatile sc_u32 link_enabled D, midi_ready D, holding D;
static sc_u32 holding_flags D;
static sc_u32 holding_voice D;
static volatile sc_u32 state_at D, state_clocked D; /* MIDI writes, frame ISR reads */
static sc_u8 held_packet[SC_GENERIC_BYTES] D;
static volatile sc_u32 link_seen D, ack_pending D;
static sc_u32 link_token D, link_track D, link_returns D;
static sc_u8 native_owner[8] D; /* DSP voice + 1; zero means no owner */
static sc_u8 ack_packet[SC_PACKET_BYTES] D;
#define FRAMES (*(volatile sc_u32 *)0x4058E8D4u)
#define USB_UP (*(volatile sc_u32 *)0x446478D0u)
#define MIDI_EVENT ((volatile sc_u32 *)0x445EF3B8u)
#define EVENT_SIGNAL ((void (*)(volatile sc_u32 *))0x4000148Cu)
#define EVENT_WAIT ((void (*)(volatile sc_u32 *))0x4000141Au)
#define VSOUND(v) (*(const volatile sc_u8 *volatile *)(0x800052A8u + 4u * (v)))
/* Extra generic controls use existing SYN words. Their native UI record ranges
 * must be installed separately; this does not expose stock WaveTone ranges. */
static const sc_u8 extra_slots[5] = {25, 26, 27, 28, 29};

/* Events are four-byte aligned and sized. Alias-safe word loops avoid libc
 * while keeping copies in the 1500 Hz interrupt short. */
typedef sc_u32 event_word __attribute__((__may_alias__));
static void copy_event(ScEvent *dst, const ScEvent *src)
{
    event_word *d = (event_word *)dst;
    const event_word *s = (const event_word *)src;
    /* Fixed event size: preserve word order while removing the loop-control
     * work from note publication and continuous parameter snapshots. */
#pragma GCC unroll 20
    for (sc_u32 i = 0; i < sizeof *dst / 4; i++) d[i] = s[i];
}

static void clear_event(ScEvent *event)
{
    event_word *d = (event_word *)event;
    for (sc_u32 i = 0; i < sizeof *event / 4; i++) d[i] = 0;
}

static int same_identity(const sc_u8 *id, const ScEvent *b)
{
    /* Both IDs are word-aligned. Compare the complete canonical ID
     * in eight words instead of 32 byte iterations; saved sounds stay bytewise. */
    const event_word *x = (const event_word *)id;
    const event_word *y = (const event_word *)b->engine;
#pragma GCC unroll 8
    for (sc_u32 i = 0; i < sizeof b->engine / 4; i++)
        if (x[i] != y[i]) return 0;
    return 1;
}

/* Keep the expanded fixed-layout gather out of capture_frame so its register
 * pressure does not add spills to the native-only voice scan. */
static __attribute__((noinline)) int capture_params(ScEvent *e, const ScEvent *old,
                                                   const volatile sc_u16 *slots,
                                                   int generic)
{
    /* Gather and compare in one pass. A deferred second gather saved stable
     * stores but made edits to later controls more expensive. XOR retains all
     * fractional bits without a conditional branch for each parameter. */
    sc_u32 changed = 0;
#pragma GCC unroll 16
    for (sc_u32 p = 0; p < 16; p++) {
        sc_u16 value = p < 11u ? slots[sc_slots[p]] :
            generic ? slots[extra_slots[p - 11u]] : 0;
        e->params[p] = value;
        changed |= value ^ old->params[p];
    }
    return changed != 0;
}

static int push(ScEvent *e)
{
    sc_u32 h = head;
    if (h - tail >= SC_QUEUE) {
        sc_overflows++;
        BARRIER();
        fault = 1;
        return 0;
    }
    copy_event(&queue[h % SC_QUEUE], e);
    BARRIER();
    head = h + 1;
    sc_queued++;
    return 1;
}

static void remember(sc_u32 v, const ScEvent *e)
{
    state_gen[v]++;
    BARRIER();
    copy_event(&previous[v], e);
    valid[v] = 1;
    BARRIER();
    state_gen[v]++;
    state_serial++;
}

static int native_part(sc_u32 track)
{
    if (link_track == 16u) return track < 8u ? (int)track : -1;
    return track == link_track ? 0 : -1;
}

static int state_due(void)
{
    return !link_enabled || !state_clocked ||
           FRAMES - state_at >= SC_STATE_INTERVAL_FRAMES;
}

static sc_u32 sidecar_voices(const volatile sc_u16 *f)
{
    sc_u32 mask = 0;
    for (sc_u32 v = 0; v < SC_VOICES; v++)
        if (f[MACHINE(v)] == SC_TYPE) mask |= 1u << v;
    return mask;
}

static int has_sidecar_voices(const volatile sc_u16 *f)
{
    /* Inspect actual allocated frame types; saved sound types may differ. */
    const volatile sc_u16 *types = f + MACHINE(0);
    if ((sc_u32)types & 3u)
        return sidecar_voices(f) != 0;
    const volatile event_word *pairs = (const volatile event_word *)types;
    for (sc_u32 i = 0; i < SC_VOICES / 2; i++) {
        sc_u32 x = pairs[i] ^ ((SC_TYPE << 16) | SC_TYPE);
        /* Detect a zero in either 16-bit lane after matching the type.
         * Borrow across lanes can mark the upper lane too, but only when
         * the lower lane is already zero. This is an existence test, never
         * a voice mask. Frame types are stable during this control ISR. */
        if ((x - 0x00010001u) & ~x & 0x80008000u)
            return 1;
    }
    return 0;
}

static void suppress(volatile sc_u16 *f, sc_u32 voices)
{
    /* Type 21 maps to silent custom slot 5 in the matching DSP image. The raw
     * frame carries the routing word; source controls were captured above.
     * Never write this descriptor to the saved sound or modulated UI state. */
    for (sc_u32 v = 0; voices; v++, voices >>= 1) {
        if (!(voices & 1u))
            continue;
        int part = valid[v] ? native_part(previous[v].track) : -1;
        int native = !!link_returns; /* retain dry-lane interpretation on fault/expiry */
        int owned = native && link_enabled && !fault && part >= 0 && native_owner[part] == v + 1;
        f[SLOT(v, 25)] = SC_FRAME_TAG | (native ? SC_FRAME_NATIVE : 0) |
                         (owned ? (sc_u16)part : SC_FRAME_IDLE);
        if (owned) continue; /* native filter, AMP, pan and sends stay intact */
        f[ON] &= (sc_u16)~(1u << v);
        f[OFF] |= (sc_u16)(1u << v);
        f[LEVEL(v)] = 0;
        for (sc_u32 s = 86; s <= 88; s++)
            f[SLOT(v, s)] = 0;
    }
    /* The event is initialized by the MIDI task before its first wait. A
     * pending signal is sufficient; don't accumulate signals while it is busy. */
    if (midi_ready && link_enabled &&
        (fault || head != tail || (state_serial != state_done && state_due()) || holding || ack_pending || FRAMES - link_seen >= SC_LEASE_FRAMES) &&
        !MIDI_EVENT[0])
        EVENT_SIGNAL(MIDI_EVENT);
}

static __attribute__((noinline)) void capture_schedule(sc_u32 tick)
{
    sc_u32 policy = 0;
    if (link_enabled) {
        if (!capture_clocked || tick - capture_at >= SC_STATE_INTERVAL_FRAMES) {
            capture_at = tick; capture_clocked = 1;
        } else policy |= SC_CAPTURE_SKIP_STABLE;
    }
    capture_policy = policy;
}

static __attribute__((noinline)) void capture_frame(volatile sc_u16 *f, const volatile sc_u32 *tracks,
                sc_u32 tick, sc_u32 playing)
{
    if (fault) {
        suppress(f, sidecar_voices(f));
        return;
    }
    if (seen_epoch != epoch) {
        for (sc_u32 v = 0; v < SC_VOICES; v++) valid[v] = 0;
        for (sc_u32 p = 0; p < 8; p++) native_owner[p] = 0;
        seen_epoch = epoch;
        capture_clocked = 0;
    }
    if (was_playing && !playing) {
        ScEvent e;
        clear_event(&e);
        e.tick = tick;
        e.flags = SC_RESET;
        if (!push(&e)) { suppress(f, sidecar_voices(f)); return; }
        for (sc_u32 v = 0; v < SC_VOICES; v++) valid[v] = 0;
        for (sc_u32 p = 0; p < 8; p++) native_owner[p] = 0;
    }
    was_playing = playing;
    sc_u32 voices = 0;
    for (sc_u32 v = 0; v < SC_VOICES; v++) {
        ScEvent e;
        int sidecar = f[MACHINE(v)] == SC_TYPE;
        if (sidecar) voices |= 1u << v;
        /* A native allocation with no previous external voice has nothing to
         * capture or retire. Avoid track/part work at every audio interrupt.
         * Previously captured voices still take the KILL/ownership path below. */
        if (!sidecar && !valid[v]) continue;
        if (tracks[v] < 16u && (sc_edit_mask & (1u << tracks[v]))) continue;
        int external = sidecar && tracks[v] < 16u &&
            (!link_enabled || tracks[v] == link_track || (link_track == 16u && tracks[v] < 8u));
        int part = native_part(tracks[v]);
        /* Inspect stable controls/identity at the shared STATE cadence;
         * every note/release, routing and zero-level transition is immediate.
         * Same-type engine edits without an edge can wait at most five frames.
         */
        if ((capture_policy & SC_CAPTURE_SKIP_STABLE) && external && valid[v] &&
            previous[v].track == tracks[v] && !((f[ON] | f[OFF]) & (1u << v)) &&
            (!f[LEVEL(v)] == !previous[v].level)) continue;
        /* A stable obsolete allocation has no effect on the Pi until a note
         * edge reacquires it. Defer its identity and smoothed controls together.
         * Machine/track retirement and every ON/OFF still take the full path. */
        if (external && link_enabled && valid[v] && previous[v].track == tracks[v] &&
            part >= 0 && native_owner[part] && native_owner[part] != v + 1 &&
            !((f[ON] | f[OFF]) & (1u << v))) continue;
        const sc_u8 *identity;
        int generic = external ? sc_sound_capture_identity(tracks[v], VSOUND(v), &identity) : -1;
        external = external && generic >= 0;
        int same_engine = !valid[v] || !external || same_identity(identity, &previous[v]);
        if (valid[v] && (!external || previous[v].track != tracks[v] || !same_engine)) {
            int part = native_part(previous[v].track);
            if (part >= 0 && native_owner[part] == v + 1) native_owner[part] = 0;
            ScEvent old;
            copy_event(&old, &previous[v]);
            old.tick = tick;
            old.flags = SC_KILL;
            if (!push(&old)) break;
            valid[v] = 0;
        }
        if (!external) continue;
        sc_u32 flags = SC_STATE;
        if (f[ON] & (1u << v)) flags |= SC_ON;
        if (f[OFF] & (1u << v)) flags |= SC_OFF;
        sc_u16 level = f[LEVEL(v)];
        if (!level) flags |= SC_KILL;
        if (part >= 0) {
            if ((flags & SC_ON) || !native_owner[part]) native_owner[part] = (sc_u8)(v + 1);
            if ((flags & SC_KILL) && native_owner[part] == v + 1) native_owner[part] = 0;
        }
        /* The receiver uses note/velocity only on ON, and native returns apply
         * track level inside the DN2. Do not export their smoothing alone.
         * Zero-level transitions still carry mute/unmute state; every edge
         * below keeps the complete current note, velocity, level and controls. */
        int level_changed = link_enabled && link_returns ?
            (!level != !previous[v].level) : level != previous[v].level;
        int changed = !valid[v] || level_changed
            || generic != previous[v].reserved;
        changed |= capture_params(&e, &previous[v], &f[SLOT(v, 0)], generic);
        if (changed || (flags & (SC_ON | SC_OFF))) {
            e.sequence = 0; /* identity was validated above, even in stable frames */
            e.reserved = (sc_u8)generic;
            e.tick = tick;
            e.voice = (sc_u8)v;
            e.track = (sc_u8)tracks[v];
            e.flags = (sc_u8)flags;
            e.note = f[NOTE(v)];
            e.velocity = f[VELOCITY(v)];
            e.level = level;
            event_word *dst = (event_word *)e.engine;
            const event_word *src = (const event_word *)identity;
#pragma GCC unroll 8
            for (sc_u32 i = 0; i < sizeof e.engine / 4; i++) dst[i] = src[i];
            if (e.flags != SC_STATE && !push(&e)) break;
            remember(v, &e);
        }
    }
    /* Capture already inspected every machine in this frame. A queue fault
     * can stop that scan early, so only that path needs a complete rescan. */
    suppress(f, fault ? sidecar_voices(f) : voices);
}

void sc_capture(volatile sc_u16 *f, const volatile sc_u32 *tracks,
                sc_u32 tick, sc_u32 playing)
{
    /* Most native-only frames have no external allocation to capture or
     * retire. Check actual frame types and the entire aligned validity array
     * afresh; no assignment cache or skipped transition is involved. Keep
     * capture_frame's event buffers/register spills off this common stack.
     * Session changes, stop, faults and every live allocation use the full
     * path. Pending MIDI work/lease expiry still gets its normal wake check. */
    const event_word *live = (const event_word *)valid;
    if (!fault && seen_epoch == epoch && (!was_playing || playing) &&
        !(live[0] | live[1] | live[2] | live[3]) && !has_sidecar_voices(f)) {
        was_playing = playing;
        suppress(f, 0);
    } else {
        capture_schedule(tick);
        capture_frame(f, tracks, tick, playing);
    }
}

int sc_pop(ScEvent *e)
{
    if (fault) {
        /* Producer freezes while fault is set. Discard the damaged timeline,
         * request fresh snapshots and deliver a hard silence before restarting. */
        tail = head;
        epoch++;
        state_clocked = 0;
        clear_event(e);
        e->flags = SC_RESET;
        e->sequence = sequence++;
        BARRIER();
        fault = 0;
        return 1;
    }
    sc_u32 t = tail;
    if (t != head) {
        BARRIER();
        copy_event(e, &queue[t % SC_QUEUE]);
        BARRIER();
        tail = t + 1;
    } else {
        if (seen_epoch != epoch) return 0;
        if (!state_due()) return 0; /* retain the newest mailbox, never a backlog */
        sc_u32 serial = state_serial;
        for (sc_u32 i = 0; i < SC_VOICES; i++) {
            sc_u32 v = (state_cursor + i) & (SC_VOICES - 1);
            sc_u32 gen = state_gen[v];
            if (!valid[v] || (gen & 1u) || gen == state_seen[v]) continue;
            /* Native synth edits also smooth every old allocated voice. The Pi
             * accepts STATE only from the current monophonic owner; exporting
             * stale allocations wastes USB critical sections and UI time.
             * Only discard mailboxes: queued ON/OFF/KILL edges stay ordered. */
            int part = native_part(previous[v].track);
            if (link_enabled && part >= 0 && native_owner[part] != v + 1) {
                state_seen[v] = gen;
                continue;
            }
            BARRIER();
            copy_event(e, &previous[v]);
            BARRIER();
            if (gen != state_gen[v] || !valid[v]) continue;
            /* A note captured during this scan goes first, with its own full
             * parameter snapshot. Do not emit a later state ahead of it. */
            if (head != tail || seen_epoch != epoch) return 0;
            state_seen[v] = gen;
            if (e->flags != SC_STATE) continue;
            state_cursor = (v + 1) & (SC_VOICES - 1);
            if (link_enabled) { state_at = FRAMES; state_clocked = 1; }
            goto exported;
        }
        state_done = serial;
        return 0;
    }
exported:
    e->sequence = sequence++;
    sc_exported++;
    return 1;
}

void sc_set_link(sc_u32 enabled)
{
    /* Called only by the MIDI task after handshake (or to disconnect). */
    sc_u16 sr;
    __asm__ volatile ("move.w %%sr,%0\n\tmove.w #0x2700,%%sr" : "=d" (sr) :: "memory");
    link_enabled = !!enabled;
#if DNFW_SC_DYNAMIC_INPUT
    extern volatile sc_u32 sc_usb_in_alt, sc_usb_stereo_requested;
    if (sc_usb_in_alt == 3) sc_usb_stereo_requested = 0;
#endif
    state_clocked = 0;
    head = tail = holding = sequence = ack_pending = 0;
    link_seen = FRAMES;
    fault = !!enabled; /* first delivered event is RESET, then fresh snapshots */
    epoch++;
    __asm__ volatile ("move.w %0,%%sr" :: "d" (sr) : "memory");
    sc_ui_session(enabled ? link_token : 0);
    sc_catalog_session(enabled ? link_token : 0);
    sc_load_session(enabled ? link_token : 0);
}

int sc_rx(const sc_u8 *p, sc_u32 bytes, sc_u32 source)
{
    if ((source == 2 || source == 4) && link_enabled && FRAMES - link_seen < SC_LEASE_FRAMES &&
        p && bytes >= 6 && (p[4] == 2 || p[4] == 3) && p[5] == 4)
        return bytes >= 17 && p[14] == 2 ? sc_catalog_receive(p, bytes, FRAMES) :
               bytes >= 17 && p[14] == 3 ? sc_load_receive(p, bytes, FRAMES) : sc_ui_receive(p, bytes, FRAMES);
    /* Keep this separate from the sampler protocol. Reserved bytes are zero,
     * the nonce is nonzero and every interior byte is MIDI-safe. USB only. */
    if ((source != 2 && source != 4) || bytes != SC_PACKET_BYTES || !p ||
        p[0] != 0xF0 || p[1] != 0x7D || p[2] != 0x44 || p[3] != 0x32 ||
        p[4] != 1 || p[5] != 2 || p[49] != 0xF7 || p[11] > 16 || p[12] != 1 || p[13] > 1)
        return 0;
    for (sc_u32 i = 6; i < 49; i++)
        if ((p[i] & 0x80u) || (i >= 14 && p[i]
#if DNFW_SC_DYNAMIC_INPUT
            && !(i == 14 && (p[6] == 10 || p[6] == 11))
#endif
            )) return 0;
    sc_u32 token = ((sc_u32)p[7] << 21) | ((sc_u32)p[8] << 14) |
                   ((sc_u32)p[9] << 7) | p[10];
    if (!token) return 0;
    sc_u32 now = FRAMES;
    int same = link_enabled && now - link_seen < SC_LEASE_FRAMES &&
               token == link_token && p[11] == link_track && p[13] == link_returns;
    if (p[6] == 0) { /* HELLO: a fresh session discards the old timeline. */
        if (!same) {
            link_track = p[11]; link_token = token; link_returns = p[13];
            sc_set_link(1);
        }
    } else if ((p[6] == 2 || p[6] == 3) && same) {
        if (p[6] == 3) { sc_set_link(0); return 1; }
#if DNFW_SC_DYNAMIC_INPUT
    } else if ((p[6] == 10 || p[6] == 11) && same) {
        extern volatile sc_u32 sc_usb_in_alt, sc_usb_stereo_requested;
        /* Dynamic format requires full-alt endpoint capacity. Fixed stereo
         * clients retain their original format and cannot request full here. */
        if (sc_usb_in_alt != 3 || !p[14]) return 0;
        /* Packed generation+mode is atomically published at a packet boundary.
         * The header echoes it so old full packets cannot falsely satisfy a
         * new consumer's readiness barrier. ACK alone does not prove readiness. */
        sc_usb_stereo_requested = ((sc_u32)p[14] << 1) | (p[6] == 11);
#endif
    } else return 0;
    link_seen = now;
    for (sc_u32 i = 0; i < SC_PACKET_BYTES; i++) ack_packet[i] = p[i];
    ack_packet[6] = 1; /* ACK must be published before this session's events. */
    ack_pending = 1;
    return 1;
}

void sc_midi_wait(volatile sc_u32 *event)
{
    midi_ready = 1;
    EVENT_WAIT(event);
}
void sc_ui_wake(void)
{
    if (link_enabled && midi_ready && !MIDI_EVENT[0]) EVENT_SIGNAL(MIDI_EVENT);
}

static void discard_unsent_state(void)
{
    /* No bytes were submitted. Return this voice to the latest-value mailbox
     * and reuse the sequence; don't make a note wait behind stale controls. */
    state_seen[holding_voice] = state_gen[holding_voice] - 1;
    state_done = state_serial - 1;
    holding = 0;
    sequence--;
}

void sc_midi_poll(void)
{
    if (!link_enabled) return;
    if (!USB_UP || FRAMES - link_seen >= SC_LEASE_FRAMES) {
        sc_set_link(0);
        return;
    }
    if (ack_pending) {
        if (!sc_usb_try(ack_packet, SC_PACKET_BYTES)) { sc_retries++; return; }
        ack_pending = 0;
    }
    /* Runs once per MIDI queue pass, even with sustained incoming traffic.
     * Bound the work, retain an unsent packet, and leave USB pressure to retry
     * on the next wake. A new queue fault invalidates any held old event. */
    for (sc_u32 n = 0; n < 4; n++) {
        if (fault) holding = 0;
        if (!holding) {
            ScEvent event;
            if (!sc_pop(&event)) break;
            holding = sc_encode(&event, held_packet, sizeof held_packet);
            holding_flags = event.flags;
            holding_voice = event.voice;
            if (!holding) { fault = 1; break; }
        }
        /* A frame interrupt may have queued a note during state encoding. */
        if (holding_flags == SC_STATE && head != tail) {
            discard_unsent_state();
            continue;
        }
        if (!sc_usb_try(held_packet, holding)) {
            sc_retries++;
            if (holding_flags == SC_STATE) discard_unsent_state();
            break;
        }
        holding = 0;
        sc_sent++;
    }
    /* Hitting the per-pass budget does not mean the musical queue is empty.
     * Keep metadata behind the remaining edges of a simultaneous burst. */
    if (!holding && !fault && head == tail) {
        sc_u8 request[52];
        sc_u32 bytes=sc_load_request(link_token,FRAMES,request);
        if(!bytes) bytes=sc_catalog_request(link_token,FRAMES,request);
        if(!bytes) bytes=sc_ui_request(link_token,FRAMES,request);
        /* A producer may interrupt metadata construction. Leave the request
         * to its existing timeout retry if a new note arrived meanwhile. */
        if(bytes && !fault && head == tail) sc_usb_try(request,bytes);
    }
}
