/* Stock 1.11 USB admission. MIDI task only; no unbounded resource waits.
 * Format into private task-stack storage before masking interrupts. Only the
 * admitted DMA-buffer copy and stock descriptor publication need exclusion:
 * another producer must not take that descriptor or change the ring meanwhile.
 * Stock endpoint submission includes a bounded 1000-attempt tripwire loop;
 * this critical section's worst hardware cost still requires measurement.
 */
#include "bridge.h"
#define WORD(a) (*(volatile sc_u32 *)(a))
#define TRY_LOCK ((int (*)(void *))0x40001680u)
#define UNLOCK ((void (*)(void *))0x400016D2u)
#define SUBMIT ((void (*)(sc_u32, const void *, sc_u32))0x400045D6u)
#define USB_LOCK ((void *)0x4664ADE4u)
#define USB_RING ((volatile sc_u32 *)0x4E6C4000u)

int sc_usb_try(const sc_u8 *packet, sc_u32 bytes)
{
    sc_u16 sr;
    __asm__ volatile ("move.w %%sr,%0" : "=d" (sr));
    if ((sr & 0x0700u) || WORD(0x4664ACDCu) != 0x445E6764u || !packet)
        return 0; /* not ordinary MIDI-task context */
    /* A busy ring can only reject this attempt. A completion racing this hint
     * delays a retry, never admits a write: repeat the real check under the
     * mutex and interrupt mask below. Don't reformat a retained note packet
     * on every task wake while its predecessor still owns the DMA buffer. */
    if (WORD(0x4058E224u)) return 0;
    if ((bytes != SC_PACKET_BYTES && bytes != SC_GENERIC_BYTES && bytes != 52) ||
        packet[0] != 0xF0 || packet[bytes - 1] != 0xF7)
        return 0;
    for (sc_u32 i = 1; i < bytes - 1; i++)
        if (packet[i] & 0x80u) return 0;

    /* These complete SysEx packets contain no interleaved realtime bytes.
     * Keep the exact stock cable-zero USB-MIDI encoding, including end CIN
     * and zero padding. No shared USB state is accessed during formatting. */
    sc_u32 words[(SC_GENERIC_BYTES + 2u) / 3u];
    sc_u32 count = 0, at = 0;
    while (bytes - at > 3u) {
        words[count++] = (4u << 24) | ((sc_u32)packet[at] << 16) |
                         ((sc_u32)packet[at + 1u] << 8) | packet[at + 2u];
        at += 3u;
    }
    sc_u32 left = bytes - at;
    words[count++] = ((4u + left) << 24) | ((sc_u32)packet[at] << 16) |
                     (left > 1u ? (sc_u32)packet[at + 1u] << 8 : 0u) |
                     (left > 2u ? packet[at + 2u] : 0u);
    const sc_u32 usb_bytes = count * 4u;
    if (!TRY_LOCK(USB_LOCK)) return 0;
    __asm__ volatile ("move.w #0x2700,%%sr" ::: "memory");
    int sent = 0;
    const sc_u32 descriptor = WORD(0x4058E364u);
    if (WORD(0x446478D0u) && WORD(0x4058E220u) == 1u && WORD(0xFC0B01C4u) &&
        !(WORD(0x4664AF0Cu) & (1u << 5)) &&
        WORD(0x4058E224u) == 0 && WORD(0x4058E210u) != 0xF0u &&
        descriptor && !(WORD(descriptor + 4u) & 0x80u)) {
        /* Zero outstanding bytes: no DMA owns this ring. Publish one complete
         * 68/72/132-byte transfer at its start, using the stock writer's own
         * submit helper and long-message completion/byte accounting. Keeping
         * admission through submission masked preserves the allocator contract.
         * The packet formatter itself no longer delays any interrupt. */
        for (sc_u32 i = 0; i < count; i++) USB_RING[i] = words[i];
        WORD(0x4058E228u) = usb_bytes;
        WORD(0x4058E210u) = 0;
        SUBMIT(usb_bytes, (const void *)USB_RING, 0);
        sent = WORD(0x4058E224u) == usb_bytes;
    }
    __asm__ volatile ("move.w %0,%%sr" :: "d" (sr) : "memory");
    UNLOCK(USB_LOCK);
    return sent;
}
