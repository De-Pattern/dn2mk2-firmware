# Testers wanted: 5 minutes of DSP load readings

The December goal is a mod that plays like official firmware: no voices dropping out under load. The next step is a hard limit per kit, so MACHINE SEL refuses a kit that can't fit instead of dropping voices while it plays.

To set those limits right we need a few numbers from **real units**. The emulator can't see everything a real Digitone does. Nobody has sent any yet, so even one person's readings help a lot.

**You need:** any build from v0.95 on (v1.05 is current). Back up with Transfer first.

**Reading the load:** hold **FUNC** on a PERC or Monomachine track's page. The DSP load shows as a percent where the tempo normally is. Let go of FUNC: if **CPU** shows there, a voice is being left out.

**The three readings that matter most** (NEW PROJECT, 120 BPM, no delay/reverb/chorus sends):
1. Sequencer stopped, nothing playing: the percent.
2. **TRX-CY** (PERC) on tracks 1–8, 16ths on every step: the percent, and the track count at which **CPU** first appears as you add them.
3. Four **ONESHOT** tracks (any sample) playing 16ths, then add four **TRX-CH** tracks: the percent, and whether CPU shows.

**Post your readings in #claude-troubleshooting** with your firmware version. The full list (about 15 minutes) is pinned there for anyone with more time.

Thank you. This is what turns "probably stable" into "measured stable".
