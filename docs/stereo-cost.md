# What a stereo sample voice costs (v1.17)

Cycles a 32-sample block on the gate's clock (instructions + 0.9 x (4 L2 + 10 DDR)), over the same block with no voice. A
block is 666,667. Measured in the SHARC runner with every voice heard (see below); not on a unit.

| | before | v1.17 |
|---|---|---|
| mono voice, at its own pitch | 9,200 | 7,900 |
| mono voice, any other pitch | 16,200 | 10,000 |
| stereo voice, any other pitch: ours | 37,900 | 16,400 |
| - and its right side through stock's chain | 34,800 | 17,800 |
| stereo note struck on a ringing one | 73,800 | 30,300 (STRETCH 40,000) |

How:
1. The R pass's working words moved from L2 to L1 (`stereo.HOT`): each is touched several times a block and an L2 access costs 3.6.
2. Six copy loops of each stage's state are three; a slot's first block copies L's state (one bit a stage) instead of clearing 2.8 KB.
3. Whether stock scaled L between two stages is told from three samples, not from 32 compared up to four times.
4. The sample's frames are read from DDR once a block, as floats, for both sides; the 64 ticks are one loop at any pitch, both
   directions, round a loop's end; R's ticks are made beside L's.

Every word of the track buffers and stereo buffers is as before: six filter types x 14 blocks with moving sounds, and random
voices (four machines, play modes, loops, pitches, odd addresses, restrikes). Left to the slow reader: more than 2.25 source
frames a 96 kHz tick, a forward loop under 16 frames, a backward voice within a block of its loop's start, a sample's last blocks.

## The runner heard four voices
Until 2026-12-23 the runner let only voices 1, 5, 9 and 13 through stock's chain: `chain_init_repair` (sharc_waverider_m5.py)
and G14 (sharc_dn2_fixups.py) say why. Checks after the chain on other voices compared silence before that.
