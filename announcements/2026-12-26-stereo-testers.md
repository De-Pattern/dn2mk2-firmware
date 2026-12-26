# Stereo samples need testers: v1.17-t1 (TEST build)

**Can you spare 15 minutes?** v1.17-t1 plays samples in true stereo. It passed our emulator checks, but as of this morning nobody had told us how it runs on a real Digitone II. Your reports decide whether stereo goes into the main release.

**Get it:** https://de-pattern.github.io/dn2mk2/patcher.html (pick v1.17-t1 under TEST)

**Before you flash**
- **Turn your monitors down and take your headphones off** for the first sounds.
- Back up your projects and sounds with Elektron Transfer.
- Keep your samples on your computer too, and save any recordings you care about to the +Drive.
- Test in a new project, not one you need.

**What to test**
1. On the import page (https://de-pattern.github.io/dn2mk2/), tick **keep stereo** and send a sample that is clearly different left and right.
2. Play it on ONESHOT. Are both sides there, and the right way round?
3. Play stereo samples on 4 tracks at once, with drums on top. Any dropouts, clicks or 8-bit sound?
4. Play a chord, or many notes in a row. Does any note lose its right side? This was the fault in our earlier stereo builds.
5. Try your busiest project, saved as a copy. Which tracks cut out, if any, and which machines are on them?
6. Save, switch to another project and back, then power off and on. Do the samples still play, in stereo?

**Good to know**
- This build **plays** stereo samples. The recorder and FLEX still record in mono.
- **Going back to v1.16:** delete the test project first, while you're still on v1.17-t1. v1.16 doesn't handle stereo samples correctly: loading or recording there can overwrite part of one.
- Known issues and the USB MULTI tests are in the v1.17-t1 release post.

**Tell us in the Claude troubleshooting channel:** the numbers you tried, what you heard, and which machines were on your tracks. "Works fine" helps as much as a bug.

Unofficial, not made or supported by Elektron.
