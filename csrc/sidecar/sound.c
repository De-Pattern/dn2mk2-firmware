#include "wr_gen.h"
#include "sound.h"

/* Called for every identity word in the frame interrupt. Keep odd-address
 * sound reads bytewise, without a function call for each two-byte read. */
static inline __attribute__((always_inline)) sc_u16 word(const volatile sc_u8 *s, sc_u32 slot)
{
    s += 20 + 2 * slot;
    return ((sc_u16)s[0] << 8) | s[1];
}
/* Aligned reads cover the identity's two small spans. Masks exclude every
 * non-identity byte, including controls sharing the boundary words. The source
 * is a stable RAM sound during this non-nesting frame interrupt, not MMIO.
 * All reads remain within sound bytes 80..155 for any source alignment. */
typedef sc_u32 identity_word __attribute__((__may_alias__));
static const sc_u32 identity_masks[4][15] = {
    {0x0000FFFFu, 0x0000FFFFu, 0xFFFF0000u, 0x0000FFFFu, 0x0000FFFFu, 0x00000000u, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFF0000u, 0x00000000u},
    {0x000000FFu, 0xFF0000FFu, 0xFFFFFF00u, 0x000000FFu, 0xFF0000FFu, 0xFF000000u, 0x00FFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFF00u, 0x00000000u},
    {0xFFFF0000u, 0xFFFFFFFFu, 0x00000000u, 0xFFFF0000u, 0xFFFF0000u, 0x00000000u, 0x0000FFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0x00000000u},
    {0x00FFFF00u, 0x00FFFFFFu, 0xFF000000u, 0x00FFFF00u, 0x00FFFF00u, 0x00000000u, 0x000000FFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFF000000u}
};

/* A sound-lock object may have a different byte alignment from the preceding
 * allocation. Shift the retained, masked snapshot instead of rerunning its CRC
 * for an unchanged identity. Vacated bytes are zero; excluded bytes never enter
 * this snapshot. The subsequent comparison still reads every identity field. */
static __attribute__((noinline)) void identity_realign(sc_u32 *words, sc_u32 count,
                                                       sc_u32 old_skip, sc_u32 new_skip)
{
    if (new_skip > old_skip) {
        sc_u32 shift = 8u * (new_skip - old_skip), carry = 0;
        for (sc_u32 i = 0; i < count; i++) {
            sc_u32 value = words[i];
            words[i] = (carry << (32u - shift)) | (value >> shift);
            carry = value;
        }
    } else if (new_skip < old_skip) {
        sc_u32 shift = 8u * (old_skip - new_skip);
        for (sc_u32 i = 0; i + 1 < count; i++)
            words[i] = (words[i] << shift) | (words[i + 1] >> (32u - shift));
        words[count - 1] <<= shift;
    }
}

int sc_sound_capture_identity(sc_u32 track, const volatile sc_u8 *s, const sc_u8 **id)
{
    static struct {
        sc_u32 words[15];
        sc_u8 id[32], seen, valid, alignment;
    } __attribute__((aligned(4))) cache[16] __attribute__((section(".data"), aligned(4)));
    if (track >= 16 || !s || !id || s[0xde] != SC_TYPE) return -1;
    if (word(s, 33) != 0x5343 && word(s, 34) != 0x4932) {
        static const sc_u8 legacy[32] __attribute__((aligned(4))) = "mega.perkons";
        *id = legacy;
        return 0;
    }
    sc_u32 alignment = (sc_u32)s & 3u;
    const sc_u32 *masks = identity_masks[alignment];
    const volatile identity_word *first = (const volatile identity_word *)(((sc_u32)s + 82u) & ~3u);
    const volatile identity_word *tail = (const volatile identity_word *)(((sc_u32)s + 120u) & ~3u);
    if (cache[track].seen && cache[track].alignment != alignment) {
        identity_realign(cache[track].words, 6,
                         (cache[track].alignment + 82u) & 3u, (alignment + 82u) & 3u);
        identity_realign(cache[track].words + 6, 9, cache[track].alignment, alignment);
        cache[track].alignment = (sc_u8)alignment;
    }
    int changed = !cache[track].seen;
#pragma GCC unroll 15
    for (sc_u32 i = 0; i < 15; i++) {
        sc_u32 value = (i < 6 ? first[i] : tail[i - 6]) & masks[i];
        if (cache[track].words[i] != value) { changed = 1; break; }
    }
    if (changed) {
        for (sc_u32 i = 0; i < 15; i++)
            cache[track].words[i] = (i < 6 ? first[i] : tail[i - 6]) & masks[i];
        cache[track].valid = sc_sound_identity(s, cache[track].id) == 1;
        cache[track].alignment = (sc_u8)alignment;
        cache[track].seen = 1;
    }
    if (!cache[track].valid) return -1;
    *id = cache[track].id;
    return 1;
}
