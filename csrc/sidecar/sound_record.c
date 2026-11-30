/* Persistent identity codec; placed with bounded transport helpers. */
#include "sound.h"

/* Called for every identity word in the frame interrupt. Keep odd-address
 * sound reads bytewise, without a function call for each two-byte read. */
static inline __attribute__((always_inline)) sc_u16 word(const volatile sc_u8 *s, sc_u32 slot)
{
    s += 20 + 2 * slot;
    return ((sc_u16)s[0] << 8) | s[1];
}
static void put(volatile sc_u8 *s, sc_u32 slot, sc_u16 value)
{
    s += 20 + 2 * slot;
    s[0] = (sc_u8)(value >> 8); s[1] = (sc_u8)value;
}
static sc_u32 id_slot(sc_u32 i) { return i ? 49 + i : 31; }

/* CRC-15/CAN over schema then all 32 canonical ID bytes. The stored word stays
 * inside the converter's proven 15-bit domain. This is corruption detection,
 * not authentication or an alternative to the full persistent ID. */
static sc_u16 checksum(const sc_u8 *id)
{
    /* CRC-15/CAN, four bits per lookup. Each entry is its index shifted by
     * eleven, advanced four times with polynomial 0x4599. The 32-byte table
     * replaces the inner bit loop without changing saved-sound checksums. */
    static const sc_u16 nibble[16] = {
        0x0000u, 0x4599u, 0x4eabu, 0x0b32u,
        0x58cfu, 0x1d56u, 0x1664u, 0x53fdu,
        0x7407u, 0x319eu, 0x3aacu, 0x7f35u,
        0x2cc8u, 0x6951u, 0x6263u, 0x27fau
    };
    sc_u16 crc = 0;
    for (sc_u32 i = 0; i < 33; i++) {
        crc ^= (sc_u16)(i ? id[i - 1] : 1) << 7;
        crc = (sc_u16)(((crc << 4) ^ nibble[crc >> 11]) & 0x7fff);
        crc = (sc_u16)(((crc << 4) ^ nibble[crc >> 11]) & 0x7fff);
    }
    return crc;
}

int sc_sound_identity(const volatile sc_u8 *s, sc_u8 *id)
{
    if (!s || !id || s[0xde] != SC_TYPE) return -1;
    sc_u16 a = word(s, 33), b = word(s, 34);
    sc_u8 tmp[32];
    if (a != 0x5343 && b != 0x4932) {
        static const sc_u8 legacy[32] = "mega.perkons";
        for (sc_u32 i = 0; i < 32; i++) id[i] = legacy[i];
        return 0;
    }
    if (a != 0x5343 || b != 0x4932 || word(s, 37) != 1) return -1;
    for (sc_u32 i = 0; i < 16; i++) {
        sc_u16 w = word(s, id_slot(i));
        tmp[2 * i] = (sc_u8)(w >> 8); tmp[2 * i + 1] = (sc_u8)w;
    }
    if (!sc_id_ok(tmp) || checksum(tmp) != word(s, 39)) return -1;
    for (sc_u32 i = 0; i < 32; i++) id[i] = tmp[i];
    return 1;
}

int sc_sound_store(volatile sc_u8 *s, const sc_u8 *id)
{
    if (!s || s[0xde] != SC_TYPE || !sc_id_ok(id)) return 0;
    sc_u8 tmp[32];
    for (sc_u32 i = 0; i < 32; i++) tmp[i] = id[i];
    sc_u16 crc = checksum(tmp), sr;
    __asm__ volatile ("move.w %%sr,%0\n\tmove.w #0x2700,%%sr" : "=d" (sr) :: "memory");
    for (sc_u32 i = 0; i < 16; i++)
        put(s, id_slot(i), ((sc_u16)tmp[2 * i] << 8) | tmp[2 * i + 1]);
    put(s, 37, 1); put(s, 39, crc);
    put(s, 33, 0x5343); put(s, 34, 0x4932);
    __asm__ volatile ("move.w %0,%%sr" :: "d" (sr) : "memory");
    return 1;
}

int sc_sound_ui_identity(const volatile sc_u8 *s, sc_u8 *id)
{
    /* UI task only. Keep this cache separate from the interrupt's track bank:
     * capture can interrupt a UI read and may be playing a sound-locked ID.
     * Compare the complete persistent identity on every call, including schema
     * and checksum. Pointer equality alone cannot detect an in-place edit. */
    static struct {
        sc_u16 words[20];
        sc_u8 id[32];
        int seen, result;
    } cache __attribute__((section(".data"), aligned(4)));
    static const sc_u8 slots[20] = {31, 50, 51, 52, 53, 54, 55, 56, 57, 58,
                                    59, 60, 61, 62, 63, 64, 33, 34, 37, 39};
    if (!s || !id || s[0xde] != SC_TYPE) return -1;
    int changed = !cache.seen;
    for (sc_u32 i = 0; i < 20; i++) {
        if (cache.words[i] != word(s, slots[i])) { changed = 1; break; }
    }
    if (changed) {
        for (sc_u32 i = 0; i < 20; i++) cache.words[i] = word(s, slots[i]);
        cache.result = sc_sound_identity(s, cache.id);
        cache.seen = 1;
    }
    if (cache.result >= 0)
        for (sc_u32 i = 0; i < 32; i++) id[i] = cache.id[i];
    return cache.result;
}
