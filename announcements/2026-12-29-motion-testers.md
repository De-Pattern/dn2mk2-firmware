# Testers wanted: v1.21-t1 MOTION (TEST build)

**Can you spare about 25 minutes?** MOTION passed all of our emulator checks, but nobody has told us yet how it runs on a real Digitone II. Even one of these tests helps.

**Get it:** https://de-pattern.github.io/dn2mk2/patcher.html (pick v1.21-t1 under TEST)

**Before you flash**
- Back up your projects and sounds with Elektron Transfer.
- Turn your monitors down for the first sounds.
- Test in a new project, not one you need.

**What to test**
1. **DSP load.** Put PERC on track 1 and hold **FUNC** on its page: the load shows as a percent. Read it about 12 seconds after each change: nothing playing, PERC on four steps, a ONESHOT on track 2 playing one note as well, then that ONESHOT playing a four-note chord. Send all four numbers.
2. **PERFORM recording.** Hold **MOD** and press **FX**, and set up a macro on two tracks. Press REC + PLAY, turn it for a bar, then let go. Does the pattern play the move back on both tracks?
3. **Recorder.** Set Q.REC on a FLEX track. Go to a normal track, open RECORDER and press YES while the sequencer plays. Does it start right away?
4. **Quiet recording.** Record something quiet and save it to a slot. Does it come back louder, and does TRIM show a waveform?
5. **Recording during a load.** Load several long samples with LOAD TO PROJECT and record straight away. Are your recording and every sample there afterwards?
6. **Stereo.** Set CHAN to STEREO, record something clearly different left and right, and save it. Power off and on, then play it on ONESHOT. Are both sides there?
7. **SMEAR.** Load a sample you know and turn every knob on both pages. Any clicks, or knobs that do nothing?

**Got a busy kit that used to drop voices?** Save a copy of the project, try it here, and tell us if it's better, the same or worse, and which machines are in it.

**Good to know**
- Known issues are in the v1.21-t1 release post.
- **Going back to v1.16:** delete the test project first, while you're still on v1.21-t1. v1.16 doesn't handle stereo samples correctly.

**Post your results in <#1565644483570307113>:** the test numbers and what happened. "Works fine" helps as much as a bug.

Unofficial, not made or supported by Elektron.
