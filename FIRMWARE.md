# Firmware versions

Every build of this mod, newest first, with what it adds and what to test after
flashing it. Each build **contains everything before it**, so you only ever flash the
newest one. All builds are on stock Digitone II **OS 1.11**.

**Download:** the `.syx` files are on the **`builds`** branch, one folder per
version (`builds/vX.Y-NAME/`), each beside its gate record (`.gate.json`). On GitHub,
switch the branch selector from `main` to `builds`, open the version's folder, click
the `.syx`, then **Download raw file**. They are kept off `main` so that the code
branch never holds Elektron firmware (see the note at the end).

**v0.4 to v0.7 are withdrawn (2026-10-18).** Their images are larger than the 2 MiB the
OS's USB upgrade receives into, and the receiver does not check: the transfer stalls at
the very end (nothing is written to flash; a power cycle clears it). Their sections
below are kept for the record; the files are gone from `builds`. Every build from v0.8
on is checked against that limit by the gate (`docs/usb-upgrade-limit.md`).

**Only flash a file whose sha256 matches its gate record** (`CLEARED TO FLASH` from
`scripts/ship_gate.py`; CLAUDE.md). The sha256 is listed below and in the
`.gate.json` beside it. On Windows: `certutil -hashfile FILE SHA256`.

Every flash, every version:

1. **Back up the +Drive** with Elektron Transfer.
2. **Low volume.** Flash over USB as usual; keep the proven DIN recovery cable at hand.
3. Run the **regression check** (about 10 minutes, `docs/SAFETY.md`): boots with no
   `EXCEPTION`; one track each of FM Tone, FM Drum, WaveTone, Swarmer and a MIDI track
   all play as before; chorus, delay, reverb, master overdrive and compressor;
   pattern change, song mode, a p-lock, an LFO on a stock machine; SAVE PROJECT,
   power-cycle, reload.
4. Then the version's own tests, below. If anything is off: recovery to stock 1.11,
   then tell Claude what you saw.

| version | date | adds | download | gated |
|---|---|---|---|---|
| v1.24 | 2027-01-02 | **The 2.0 candidate: every test build since v1.16 in one release, without stereo and USB MULTI.** SMEAR; PERFORM moves recorded into the pattern; lighter machines; recordings no longer lost beside a load; the sample knob as the Digitakt II's; 250 folders | `builds/v1.24-LONGPLAY/` | yes |
| v1.23-t1 (TEST) | 2027-01-01 | TEST build on v1.22-t1: **stereo chords stay stereo**; samples sliced on the unit play at the right speed in REPITCH and STRETCH; right names in PERFORM setup; chorus, delay and reverb guarded on every machine. v1.16 stays the latest release | `builds/test/v1.23-t1-WIDE/` | yes |
| v1.22-t1 (TEST) | 2026-12-31 | TEST build on v1.21-t1: **machines no longer start on old tables** after an update's restart; SMEAR's output guarded; a silent delay follows tempo changes; clearer messages when a recording can't be saved; lighter DPRO ENS. v1.16 stays the latest release | `builds/test/v1.22-t1-STEADY/` | yes |
| v1.21-t1 (TEST) | 2026-12-29 | TEST build on v1.20-t1: **PERFORM moves record into the pattern**; DPRO WAVE, SID, FM+ and P-I lighter with the same sound; RECORDER no longer stuck on WAITING; recordings no longer lost beside a load. v1.16 stays the latest release | `builds/test/v1.21-t1-MOTION/` | yes |
| v1.20-t1 (TEST) | 2026-12-27 | TEST build on v1.19-t1: **SMEAR**, a tape and grain sample machine; **stereo recording**; the sample knob as the Digitakt II's, with FLEX at the end of every bank; 250 library folders. v1.16 stays the latest release | `builds/test/v1.20-t1-SMEAR/` | yes |
| v1.19-t1 (TEST) | 2026-12-26 | TEST build on v1.17-t1: **lighter PERC machines**, PI-RC as the Machinedrum's, CONTROL ALL from the mod's pages, and a late block no longer passes its lateness on. v1.16 stays the latest release | `builds/test/v1.19-t1-LIGHTDRUMS/` | yes |
| v1.17-t1 (TEST) | 2026-12-25 | TEST build: **stereo samples and USB MULTI on v1.16**, and lighter PERC, Monomachine and sample voices. v1.16 stays the latest release | `builds/test/v1.17-t1-STEREOUSB/` | yes |
| v1.16 | 2026-12-23 | **MnM VO-6's late consonants sound** (audit F62), a track gets its VOICES back when it leaves a one-voice machine (audit F63) | `builds/v1.16-VOWELS/` | yes |
| v1.15 | 2026-12-22 | **MODULATION SETUP's crash fixed** (a MIDI track's VAL1..VAL16 as a target overwrote a stock function: audit F59), PERFORM's interrupt work cut to about a tenth at rest | `builds/v1.15-MACROS/` | yes |
| v1.14 | 2026-12-21 | **PERFORM back** ([MOD] + [FX] macros on again; MODULATION SETUP hardened: names and machine-parameter lookups it cannot trust are refused, never followed) | `builds/v1.14-PERFORM/` | yes |
| v1.13 | 2026-12-20 | **Lighter** (TRX, EFM and P-I about half the DSP time at their heaviest, DENS/DDRW and the sample decimator lighter, every sound bit-identical; GRID cell 64 and SLICE slice 64 playable; GRID cells meet exactly) | `builds/v1.13-LIGHTER/` | yes |
| v1.12 | 2026-12-20 | **Park** (a silent stock voice parked until its next trigger; VO-6 about a quarter lighter) | `builds/v1.12-PARK/` | yes |
| v1.11 | 2026-12-19 | **Switch** (an owed note is dropped when its track's machine changed, not played on the new machine) | `builds/v1.11-SWITCH/` | yes |
| v1.10 | 2026-12-18 | **Owed** (under heavy load a sample note that can't fit its block starts one block late instead of being lost) | `builds/v1.10-OWED/` | yes |
| v1.09 | 2026-12-16 | **Link** (loading or previewing a sample while playing no longer cuts off ringing samples; held loops survive busy moments; a machine change no longer costs the other tracks; faster sample reading) | `builds/v1.09-LINK/` | yes |
| v1.06 | 2026-12-16 | **OwnCost** (each machine's worst-case DSP cost is built in as a first guess and each track keeps its own record, so no dropouts on a changed machine's first notes and no heavy machine locked out beside ringing samples) | `builds/v1.06-OWNCOST/` | yes |
| v1.05 | 2026-12-15 | **PageFlip** (a skipped block moves the output to the right buffer, so a late block can no longer leave every track distorted until a power cycle; every sample voice gets the output guard; the load guard ignores a late block's timing; less overload after a machine change) | `builds/v1.05-PAGEFLIP/` | yes |
| v1.04 | 2026-12-15 | **Preview** (FUNC + YES on a sample in bank B, C or D previews its own slot; a slot entry that does not check out previews nothing) | `builds/v1.04-PREVIEW/` | yes |
| v1.03 | 2026-12-15 | **Owedlife** (a note carried past a left-out block waits at most 8 blocks, so no burst of old hits after a long overload) | `builds/v1.03-OWEDLIFE/` | yes |
| v1.02 | 2026-12-14 | **Owed** (a PERC/Monomachine note left out on its strike block is played a block later instead of lost; GUARDW age fix; PERFORM switched off) | `builds/v1.02-OWED/` | yes |
| v1.01 | 2026-12-14 | **Relatch** (an LFO on SLICE SELECT no longer restarts the note; the guard readout copies one block's words) | `builds/v1.01-RELATCH/` | yes |
| v1.00 | 2026-12-13 | **Hardening** (the DIGIPRO build restarts from a cursor that looks valid but would write past its table; a gate check that every DSP word the firmware assumes starts at zero is loaded as zero) | `builds/v1.00-HARDENING/` | yes |
| v0.99 | 2026-12-13 | **Chords** (fewer PERC/Monomachine voices left out beside sample chords: each voice planned at what its machine has cost in that slot, each sample voice at what it costs; a slot's peak falls back by itself; every machine-page setting at its MIDI extremes checked in every gate) | `builds/v0.99-CHORDS/` | yes |
| v0.98 | 2026-12-12 | **Cursor** (DPRO-WAVE, DPRO-DDRW and DPRO-DENS restart their background wavetable build when its saved place makes no sense (hardening: the DSP load zeroes it at power-on, so this guards against damage while running), instead of writing outside their table; they play only once the build has finished; from a clean start the same tables as before) | `builds/v0.98-CURSOR/` | yes |
| v0.97 | 2026-12-12 | **GuardW** (no sound change: a read-only USB readout of the DSP's guard numbers for `tools/dn2diag.py guard`, so the coming voice limits can be set from real units; every gate now checks which DSP memory our code touches against a reviewed map) | `builds/v0.97-GUARDW/` | yes |
| v0.96 | 2026-12-11 | **RecClear** (the Monomachine machines follow SETTINGS > SYSTEM > MASTER TUNE; live recording clears each recorded step with one call instead of five, the pattern byte for byte the same, from Ericxgao's PR #6; the gate gains the idle fast paths' tests and a pitch check of every Monomachine machine at 440/432/439.9) | `builds/v0.96-RECCLEAR/` | yes |
| v0.95 | 2026-12-10 | **Speed** (the DSP does the same work in fewer steps: PERC's and the sample machines' loops, the output guard and the Monomachine voice ranking; every sound bit-identical to v0.94; the DSP program about 3 KB smaller; the gate's heap guard gets its own control) | `builds/v0.95-SPEED/` | yes |
| v0.94 | 2026-12-09 | **FadeIn** (a PERC voice left out for a block by the frame guard fades back in on its next block instead of starting with a click; a note struck there keeps its attack) | `builds/v0.94-FADEIN/` | yes |
| v0.93 | 2026-12-09 | **Room** (no sound change: 11.5 KB more room for new features in the page code, and two new safety checks in every gate run against the kind of crash USB MULTI's test build hit) | `builds/v0.93-ROOM/` | yes |
| v0.92 | 2026-12-09 | **Pool** (POOL FULL in a new project fixed: when the shared sample pool is full, a load can use the room of other projects' library samples, and those samples come back from the +Drive library when their project opens; every slot is read twice before it counts as changed) | `builds/v0.92-POOL/` | yes |
| v0.91 | 2026-12-08 | **Plate** (the master reverb's core is now a stereo plate: every project's reverb sounds different; the sample voices' DSP reserve as measured, so fewer voices are left out; a PERC voice left out fades instead of clicking and is stolen only at its third miss) | `builds/v0.91-PLATE/` | yes |
| v0.90 | 2026-12-08 | **Slices** (KEYBOARD folded in C chromatic plays a SLICE or GRID track's slices in order across the trig keys, 16 an octave up; v0.89 IDLE: the DSP's idle overhead down a fifth, the slice editor names its preview mode) | `builds/v0.90-SLICES/` | yes |
| v0.88 | 2026-12-07 | **RecFix** (the recorder's space is the open project's: no more NO ROOM in an empty project; NO ROOM says what holds the space; NO FREE SLOT only when no slot is free) | `builds/v0.88-RECFIX/` | yes |
| v0.87 | 2026-12-06 | **FlexFix** (FLEX recorder trigs: a trig restarts its own running take; a manual recording is never re-saved by a buffer take; no more trigs refused NO ROOM while the buffers are re-planned; one-shot and pattern-change fixes) | `builds/v0.87-FLEXFIX/` | yes |
| v0.86 | 2026-12-05 | **Lean** (sample voices ~40 % lighter on the DSP; FLEX recorder trigs as on the Octatrack: one-shots spent for the whole track, a trig while recording restarts the take) | `builds/v0.86-LEAN/` | yes |
| v0.85 | 2026-12-04 | **Truepitch** (previews in the +DRIVE browser and the slice editor at the sample's own pitch, not a little sharp for 44.1 kHz samples; a quicker +DRIVE browser) | `builds/v0.85-TRUEPITCH/` | yes |
| v0.84 | 2026-12-04 | **Load all** (LOAD TO PROJECT loads every ticked sample, not just 16; POOL FULL said when the pool can't take more) | `builds/v0.84-LOADALL/` | yes |
| v0.83 | 2026-12-03 | **Export** (Sample Import saves the active project's samples to a .zip of WAVs with their names, folders and slices, and puts them back from it; whole long sample and folder names on the page) | `builds/v0.83-EXPORT/` | yes |
| v0.81 | 2026-12-03 | **Bootcheck** (a read-only record of what power-on restored, shown with PTN held + FUNC + NO; the gate now checks every machine type through the Digitone's own save and restore of the working project) | `builds/v0.81-BOOTCHECK/` | yes |
| v0.80 | 2026-12-02 | **Preview** (AUTO-PREVIEW in the +DRIVE browser's action menu, as the DT2's; SLCE / LEN read-outs "Slice Select=7" / "Slice Length=1" in the title bar; the KB Octave and every stock pop-up now shown over the mod's pages) | `builds/v0.80-PREVIEW/` | yes |
| v0.79 | 2026-12-01 | **Moves** (move samples and folders, sub-folders too, on the +Drive from Sample Import; no mod screen over a stock question, progress or message; lighter idle frames, oksami) | `builds/v0.79-MOVES/` | yes |
| v0.78 | 2026-11-30 | **One voice** (PERC, SLICE and Monomachine tracks start on one voice; raise VOICES by hand) | `builds/v0.78-ONEVOICE/` | yes |
| v0.77 | 2026-11-29 | **Lighter** (less work every audio frame on the ColdFire when slides, MUTE SRC or sample voices aren't in use; one scan of the sample voices a frame) | `builds/v0.77-LIGHTER/` | yes |
| v0.76-t4 (TEST) | 2026-12-01 | TEST build: **stereo on voices 9-16** -- NOT fixed on the unit: voices 9-16 still play L only (a tester, 2026-12-01; being measured). (t4 changed t3's sum hook: the stereo code read the wrong voice's track and fade, so stereo could still go mono or come out on another track as voices were stolen and reused). v0.76 otherwise unchanged; v0.76 stays the latest release here (v0.78 is out on the release line) | `builds/test/v0.76-t4-STEREO/` | yes |
| v0.76-t3 (TEST) | 2026-11-30 | TEST build: **stereo on every voice** (fixes t2: on voices 9-16 a stereo sample went mono, and another track's sound could be lost until a power cycle). v0.76 otherwise unchanged; v0.76 stays the latest release here (v0.77 is out on the release line) | `builds/test/v0.76-t3-STEREO/` | yes |
| v0.76-t2 (TEST) | 2026-11-29 | TEST build: **stereo samples stay stereo** (fixes t1: after a while stereo samples played in mono; a stereo note's slot was never freed). v0.76 otherwise unchanged; v0.76 stays the latest release | `builds/test/v0.76-t2-STEREO/` | yes |
| v0.76-t1 (TEST) | 2026-11-28 | TEST build: **true stereo samples** (the second try; v0.54-t1 was pulled). v0.76 otherwise unchanged; v0.76 stays the latest release | `builds/test/v0.76-t1-STEREO/` | yes |
| v0.76 | 2026-11-26 | **FLEX takes on their step** (they started a sixth of a step late: Dubmaster's 41 ms at 60 BPM, 18 at 120; now within ~2 ms) and **PERFORM macros that glide** (fine offsets moved smoothly, no zipper; D4) | `builds/v0.76-FLOW/` | yes |
| v0.75 | 2026-11-25 | **Lighter P-I machines** (their block memory in the DSP's fast L1, bit-identical: PI-SD/PI-RS -47 %, PI-CC/RC/HH -36 %) and **FLEX takes of a track follow its LEVEL** (NiKo: they were recorded before it) | `builds/v0.75-PILEVEL/` | yes |
| v0.74 | 2026-11-25 | **Live recording no longer drags the sequencer** (REC + PLAY with 6-7 keys: each recorded key cleared its step's slide locks in three passes; now one) | `builds/v0.74-LIVEREC/` | yes |
| ~~v0.73-t1 (TEST)~~ PULLED | 2026-11-25 | **pulled (2026-11-25): crashed at start-up on a unit.** TEST build: the mod on OS 1.12, for Outbox 8 (main outputs through it, FUNC + UP/DOWN in its menus); v0.72 otherwise unchanged | `builds/test/v0.73-t1-OS112/` | yes |
| v0.72 | 2026-11-23 | **Lighter Machinedrum/Monomachine engines**, part one: EFM, TRX and VO-6 use the DSP's float multiply where the 56300's exact arithmetic made no audible difference (EFM-CY -26 %, TRX-S2 -16 %, VO-6 -14 %) | `builds/v0.72-LIGHTER/` | yes |
| v0.71 | 2026-11-23 | **FLEX levels** to NiKo's measurements: a track's take +6 dB, MAIN/IN takes +4 dB (v0.68's +24 was 18-20 dB too hot) | `builds/v0.71-LEVELS/` | yes |
| v0.70 | 2026-11-22 | **arp scale lock** (ARP OFS IN SCALE: arp offsets in degrees of the track's scale) and **in-key transpose** ([KEYBOARD] + [FUNC] + [+]/[-] by degrees), w-winter's mods from upstream; **PERFORM fix**: macros move every voice playing their track | `builds/v0.70-INKEY/` | yes |
| v0.69 | 2026-11-21 | **PERFORM**: eight Analog Four MKII-style macros ([MOD] + [FX]), each offsetting up to five parameters on any tracks, saved per project, PERF MUTE; **DSP limit**: MACHINE SEL refuses a machine that would take the kit past what the DSP can run | `builds/v0.69-PERFORM/` | yes |
| v0.68 | 2026-11-21 | **machine icons**: MACHINE SEL's left pane shows the mod machine under the cursor, its icon and name (the owner's sheet); **FLEX takes 12 dB louder** (a track's and MAIN/IN's, +24 dB) | `builds/v0.68-ICONS/` | yes |
| v0.67 | 2026-11-21 | **the arpeggiator on MIDI tracks**: the ARPEGGIATOR menu on a MIDI track, its notes sent over MIDI one per arp step with N.LEN (upstream's midiarp, Angel Linares) | `builds/v0.67-MIDIARP/` | yes |
| v0.66 | 2026-11-20 | **slides to the next trig**: SLEN NXT (the default) lasts until the track's next trig; FM+ DYN FUNC + turn jumps 1FRQ/2FRQ to whole ratios; FLEX takes of MAIN and IN recorded as they are, +12 dB on playback | `builds/v0.66-NXT/` | yes |
| v0.65 | 2026-11-20 | **PROJECT RAM banks**: four banks A–D (508 slots), the DT2's bank box, FUNC + UP/DOWN jumps a bank; FLEX takes of a track at unity with GAIN 0 (12 dB, not 24); about 87 KB more room (optimal packer) | `builds/v0.65-BANKS/` | yes |
| v0.64 | 2026-11-20 | **keyboard HOLD**: PTN + KEYBOARD sustains every track (held notes latch, MIDI in, arp); start-up animation at half rate | `builds/v0.64-HOLD/` | yes |
| v0.63 | 2026-11-19 | **FLEX level**: a FLEX take of a track plays at the level heard (+24 dB built in; GAIN 0 = old +24); a FLEX save never normalises | `builds/v0.63-FLEXLEVEL/` | yes |
| v0.62 | 2026-11-19 | **slice editor**: edits play live, playing a slice selects it, zoom to 128 frames, FUNC + START/END snaps to zero crossings; CREATE SLICE GRID FUNC + E jumps 2..64 | `builds/v0.62-SLICE/` | yes |
| v0.61 | 2026-11-19 | **microtuning**: KB SETUP's H is TUNE; a tuning per project (11 factory, 8 USER), switched per track; TUNING and EDIT pages | `builds/v0.61-MICROTUNING/` | yes |
| v0.60 | 2026-11-18 | fixes: **FM+** pages (knobs on the right parameters, the frequency bars drawn); **GRID** ALLOCATE SLICE RANDOM keeps its locks on NO | `builds/v0.60-FIXES/` | yes |
| v0.59 | 2026-11-18 | the Monomachine's **FM+ STAT / PAR / DYN** machines; **MON** on the RECORDER (hear the input while armed or recording) | `builds/v0.59-FMPLUS/` | yes |
| ~~v0.58~~ PULLED | 2026-11-17 | two microtonal scales in KB SETUP: **Poole Rod12** and **Poole12 Min** after Locr. bb3 bb7, each note tuned by its cents above ROOT | `builds/v0.58-SCALES/` | yes |
| **v0.57** | 2026-11-16 | FLEX **MUTE SRC** mutes the source only while the FLEX track plays (no more stuck tracks); REC 1/2 names gone; F bank letter for buffers | `builds/v0.57-FLEXMUTE/` | yes |
| v0.56 | 2026-11-15 | DDRW: **TIME** glides between waves (up to ~2 s), **BR1/BR2** heard across the whole knob; the patcher builds test builds | `builds/v0.56-DDRW/` | yes |
| v0.55 | 2026-11-15 | the 8 **FLEX buffers in every sample machine**: SAMP past 127 to B1..B8 (knob, list, p-locks), a track on Bn plays that buffer's take; MUTE SRC waits for the first take (no gap) | `builds/v0.55-FLEXPOOL/` | yes |
| v0.54 | 2026-11-15 | our names on the Digitone's **own NAME screen**: a recording's FILE NAME, the browser's RENAME and CREATE FOLDER open stock's naming screen (its keys, FUNC + ARROW edit grid, SETTINGS: RANDOM, copy/paste name) | `builds/v0.54-NAME/` | yes |
| v0.53 | 2026-11-13 | FLEX polish: FLEX REC's page LEDs follow its page (NiKo); a switch to FLEX sets trig LEN to INF; BUF snaps buffer to buffer, a p-locked BUF shows its number, and BUF locks pick the buffer a trig plays (NiKo); PLAY two detents a mode; FUNC + turn moves R.LEN a bar | `builds/v0.53-PAGES/` | yes |
| v0.52 | 2026-11-12 | FLEX MUTE SRC: REC SETUP's knob H takes the SRC track out of the mix (its level and FX sends) while FLEX still records it; the RECORDER's R.LEN counts steps at the pattern's scale (impbox) | `builds/v0.52-MUTE/` | yes |
| v0.51 | 2026-11-12 | lighter Monomachine and Machinedrum machines, not bit for bit (SID -64 %, DDRW -43 %, DENS -40 %, VO-6 -9 %, TRX-CY -33 %, TRX-MA -26 %), so more voices before the guard drops one; FLEX REC's settings per track, saved with the kit; CLEAR BUF (FUNC + NO); REC SETUP's state in the left column; sample TUNE plays its fine values and is drawn as WaveTone's ruler | `builds/v0.51-LIGHTER/` | yes |
| v0.50 | 2026-11-12 | FLEX takes of a track at the track's level (v0.49's were very quiet); GAIN on REC SETUP (G, -24..+38 dB) with a level meter on H; BUF fixed (the take was read 14 slots off) and C BUF on REC SETUP; impbox's fixes: TUNE rounds, SMP readable with TRK held, page-2 locks shown, E/F pushed clear SLD/SLEN; gate: SHARC step flexlevel, the link steps ~20x faster | `builds/v0.50-LEVEL/` | yes |
| v0.49 | 2026-11-11 | FLEX, the live-buffer machine that replaces BOUNCE: recorder trigs on steps ([TRIG] a one-shot, FUNC + [TRIG] every pass) record a track, IN or MAIN into one of 8 buffers for R.LEN steps, and the FLEX track plays the take with its own notes (ONESHOT's page, BUF 01..08); FLEX REC's two pages (REC TRIGS, REC SETUP); Q.REC; old BOUNCE tracks open as FLEX; the DSP guard gives sample voices their time first and stops a dropped one cleanly; STRT/LEN/LOOP turned mid-note no longer move the playhead | `builds/v0.49-FLEX/` | yes |
| v0.48 | 2026-11-10 | STRT/LEN/LOOP as the DT2's fine controls (0.00..120.00, the stock fine knob, push + turn whole steps; the DSP plays from that exact place); THRES fixed (the meter's scale, live while armed); KEYBOARD kept through grid recording; turned values shown on the sample pages; SLICE's keys as the DT2's; the RECORDER's text inside its boxes; BOUNCE's code out (old projects load, the track silent); gate: the first step on both processors together (THRES), fineswap, fineknob | `builds/v0.48-FINE/` | yes |
| v0.47 | 2026-11-09 | the Monomachine's TUNE reads -64..+63 (0 in tune), FUNC + turn a semitone at a time; the TRIM preview 6 dB quieter (back at v0.37..v0.39's level); the RECORDER's INTO box smaller; BOUNCE out of MACHINE SEL (old BOUNCE tracks still load); gate: its reuse cache refuses passes from another worktree | `builds/v0.47-TUNED/` | yes |
| v0.46 | 2026-11-09 | recordings (RECORD NOW, a BOUNCE take saved with FUNC + YES) also copied into +DRIVE > RECORDED under their own name; FILE NAME up to 35 characters, RENAME long names, a new folder up to 30; BOUNCE's BUF reads 1..8; gate: the copy with a power cut after every step, a full +Drive, a send mid-copy | `builds/v0.46-KEEPER/` | yes |
| v0.45 | 2026-11-08 | BOUNCE fixed (v0.44 froze the unit on MACHINE SEL → BOUNCE and at power-on with a BOUNCE track) and back in MACHINE SEL; the +Drive library holds 16,384 samples; SELECT UNUSED in PROJECT RAM; recorder trigs on the [TRIG] LEDs while the BOUNCE REC panel is open; SAMP past the last loaded sample no longer plays the last one; PING removed; gate: every machine through MACHINE SEL's real list and a power-on with ours on the tracks, a wild-read trap in every emulator step | `builds/v0.45-ROOMIER/` | yes |
| v0.44 | 2026-11-07 | **withdrawn (2026-11-08): BOUNCE froze the unit.** Use v0.45. BOUNCE, the seventh sample machine: Octatrack-style recorder trigs placed with [TRIG] (FUNC + [TRIG] a one-shot) record into the track's own buffer (8 buffers, two halves each), play the take fitted to its steps at any tempo, switch at Q.PLAY; Q.REC; FUNC + YES saves the take to the pool and +Drive; YES YES re-arms one-shots; v0.41's REC trigs, ARM knobs and REC TRIGS page gone; the CHAN icon on every RECORDER; FILE NAME UP/DOWN scroll characters | `builds/v0.44-BOUNCE/` | yes |
| v0.43 | 2026-11-07 | 128 +Drive library folders (folders inside folders past 64; an older library as it was); the Monomachine voices 25-36 % lighter (their render scratch in L1, bit-exact); the gate's boot steps faster | `builds/v0.43-ROOM/` | yes |
| v0.42 | 2026-11-06 | Monomachine machines re-coded, bit for bit, lighter on the DSP (DDRW -27%, SID -25%, DENS -21%, VO-6 -18%, WAVE -15%); DDRW's bit reduction exact (all 366 Monomachine references match); Machinedrum voices start clean on a machine change (the PI-HH clicks and loud spikes); the Machinedrum sample reader re-coded, identical; GRID/SLICE menus let go of other pages and tracks; a REC trig that records nothing says why; the Monomachine reference check back in the gate in full | `builds/v0.42-LEAN/` | yes |
| v0.41 | 2026-11-06 | REC trigs (FUNC + VOICE, hold a step, H: REC 1 / REC 2), armed per track OFF / ONCE / ON; two looping buffers REC 1 and REC 2 (SAMP 124, 125) that keep playing while they re-record; QPLAY (a take heard from the next boundary) and QREC (RECORD NOW waits for the boundary); the REC TRIGS page; slides on our own machines' controls; SLEN four detents; NORMALIZING no longer sticks; no SLICE menu over a project save; a long recording can't run into the next; gate: rectrig, own-machine slides, Overbridge's code untouched | `builds/v0.41-LOOP/` | yes |
| v0.40 | 2026-11-06 | Folders inside folders on the +Drive (six levels, browser and import page); SLICE no longer says CANNOT READ IT (a signed time compare), its menus wait and retry, LINKED/UNLINKED start and end; SAMP/SLCE p-locks play exactly what is locked; slides survive copy, paste and undo; the TRIM preview's and sample pages' playheads follow at once; recordings normalised to full scale as the DT2; ERASE MOD DATA waits, retries, resumes; the +DRIVE knob ignores jitter; RECORDER SRC/CHAN four detents; DIRECT JUMP on the next step every time; gate: nested folders, SLICE under link traffic, slide paste sites, normalising; the Monomachine reference cases replaced once by a byte-identity proof (owner) | `builds/v0.40-NEST/` | yes |
| v0.39 | 2026-11-03 | Parameter slides (SLD/SLEN, TRIG page 2); resampling records the whole take (it kept ~2 ms, then the empty input); THRES 0 learns its floor; +DRIVE look-alike samples matched by identity (">A003" on every row); +DRIVE held arrows, FUNC page, pushed-knob page; long names head...tail and scrolling; ERASE MOD DATA; s!Rwa²'s own start-up animation; the mod's version on screen; gate: whole-take recordings with realistic inputs, look-alike library samples, +DRIVE keys, erase | `builds/v0.39-SLIDE/` | yes |
| v0.38 | 2026-11-02 | Direct Jump (PTN + YES/NO); per-project sample pools; new samples and recordings play at once (silent until a restart since v0.33); THRES 0 waits for real sound; a SLICE/GRID KEYBOARD chord-memory crash; gate: 22 live adds + 3 recordings must play, MAIN recording, sample chords, the arp/chord-memory fuzz | `builds/v0.38-JUMP/` | yes |
| v0.37 | 2026-11-01 | A start-up animation (a redraw based on s!Rwa²'s design) (59 frames, every one checked in the gate); DDRW lighter (3 voices, same sound); resampling MAIN records the main mix (it gave an empty sample); the sample preview 6 dB down; polyphonic sample playback checked (chords on ONESHOT, WERP, SLICE) | `builds/v0.37-INTRO/` | yes |
| v0.36 | 2026-11-01 | More Monomachine voices: SID, VO-6 and DENS from 2 to 4 at once, DDRW from 1 to 2 (the v0.26 fixed budget gone; the DSP-time guard decides); a voice that doesn't fit is stolen cleanly (silent until its next note) instead of chopping in and out; DDRW/DENS's busiest tables in fast memory; a four-note chord test per Monomachine machine in the gate | `builds/v0.36-VOICES/` | yes |
| v0.35 | 2026-11-01 | The bug sweep: MACHINE SEL's empty FLTR column after choosing a machine low in the list (v0.33), the +DRIVE preview retriggering while held, SYN held shows our pages' values, LOAD TO PROJ skipping same-length samples, deleted folders left in the list (and the import page can delete folders), PERC's names on another track's LFO page (B10); `dn2diag.py entries`; a new gate step that checks the drawn MACHINE SEL columns and SYN pages | `builds/v0.35-SWEEP/` | yes |
| v0.34 | 2026-10-31 | The P-I voices that stayed dead (v0.33's guard never reset a wiped voice): fixed, and the guard now says which voice and whether its delay lines held the NaN (FUNC held: `V1D`/`V1X`; SysEx DIAG); SCAN reads any DSP memory for NaN (`tools/dn2diag.py`); the model's NaN as the core's; the gate: the audio interrupt at its real rate preempting our code (fuzz), the guard's wipe (runner 3w), the DSP's memory-cost clock | `builds/v0.34-TIMING/` | yes |
| v0.33 | 2026-10-30 | The freeze hunt: a guard against all audio cutting out (a runaway voice), keys and menus that went dead (SLICE/GRID's YES after MACHINE SEL, keys whose release went elsewhere, the sample list left open on another track), stray DSP reads from a bad sample entry, a garbage-state and worst-case DSP stress test, a UI fuzz in the gate; +DRIVE preview (FUNC + YES), MOVE SELECTED, NEW FOLDER; PROJECT RAM ticks with YES; the recorder: no DEST, SRC/CHAN apart, TRIM zoom; slices from C1; SID on TRI; FUNC + NO backspace; LFO FUNC snaps back | `builds/v0.33-STEADY/` | yes |
| v0.32 | 2026-10-29 | The DSP-time fix: the Machinedrum and Monomachine voices' working state in the DSP's fast internal memory, a CPU guard that measures the stock's share, a DSP load meter (FUNC held on PERC/Monomachine pages); FUNC + turn on our controls | `builds/v0.32-DSP/` | yes |
| v0.31 | 2026-10-29 | The +Drive library (about 20 GB, folders; LOAD TO PROJECT / LOAD TO TRK in the browser's +DRIVE), sent from the import tool or dn2samples.py; the kit's samples load first at power-on (LOADING n%); a finished Machinedrum voice frees its DSP time; the browser's NO / NO held / page keys | `builds/v0.31-DRIVE/` | yes |
| v0.30.1 | 2026-10-29 | Hotfix on v0.30: PERC's AMD no longer silences everything until a reboot (the sine it reads is loaded again) | `builds/v0.30.1-AMDFIX/` | yes |
| v0.30 | 2026-10-28 | Stock Y/N questions (the OS update, the save) answered on every page; TRIG + YES is stock's; MACHINE SEL keeps SAMP between sample machines; the slice marker follows the track's voice; LFO depth on SAMP/SLCE; recorder THRES and ARM; gentler normalize; held arrows scroll the lists; the slice editor's preview; CPU on screen | `builds/v0.30-FIXES/` | yes |
| v0.29 | 2026-10-28 | Voices play newest first (PERC past 8 voices, Monomachine dead notes under dynamic allocation); a finished Monomachine voice frees its DSP time (the third track silent); multi-select and SELECT ALL/DELETE in the folder browser; CLEAR SLICE GRID; YES answers the save question on a SLICE/GRID page | `builds/v0.29-VOICES/` | yes |
| v0.28 | 2026-10-28 | The Monomachine machines drawn as the Monomachine's (animated controls), their choice knobs with detents, each machine its own level; SHIFT and GRAN removed; KEYBOARD's first press of a new slice plays only that slice | `builds/v0.28-MNM/` | yes |
| v0.27 | 2026-10-27 | v0.26 and MNM-1 merged into one line (the five Monomachine machines, without CZ/RESONATOR); the DSP frame-time guard against the audio dropout; TRACK + PLAY no longer opens the sample list; FILE NAME arrows repeat; slice editor moves with FUNC held; the playing slice marked; p-locked controls lit | `builds/v0.27-GUARD/` | yes |
| v0.26 | 2026-10-26 | The slice editor as the DT2's (FUNC + RIGHT splits, FUNC + LEFT removes, FUNC + YES previews, FUNC + G moves, playhead); KEYBOARD plays slices in order; no pop-ups (sample list, slice menus); PLAY/MODE/BARS/GRID four detents a choice; browser NO closes; name screen FUNC + PLAY clears, grid wraps, cursor moves on | `builds/v0.26-SLICES/` | yes |
| MNM-1 | 2026-10-26 | **A separate line**: v0.25 without CZ/RESONATOR, plus the Monomachine's SID 6581, DPRO Wave, DPRO Ddrw, DPRO Dens and VO-6 | `builds/MNM-1-MONOMACHINE/` | yes |
| v0.25 | 2026-10-26 | The playhead on the waveform; the DT2's sample list and +Drive-style folder browser (SAMPLE ACTION: load, rename, delete); the recorder as the DT2's (RECORDING, NORMALIZING, TRIM with preview, FILE NAME, ASSIGN); GRID/SLICE slice locks; KEYBOARD's next 16 slices; an LFO on SAMP steps through your samples; the in-browser patcher | `builds/v0.25-BROWSER/` | yes |
| v0.24 | 2026-10-25 | The Machinedrum's nine P-I machines on PERC (PI-BD, SD, MT, ML, MA, RS, RC, CC, HH) from your MD firmware, +6 dB; the first hit after choosing an MD machine is now the MD's own | `builds/v0.24-PI/` | yes |
| v0.23 | 2026-10-24 | SLICE's own menus (YES: EDIT SLICE POINTS, CREATE SLICE GRID with SLICES 2-64 and TR.DET), the slice editor, SLICES on the trig keys (KEYBOARD, SLCE NOTE); a sample with no slices plays whole | `builds/v0.23-SLICE/` | yes |
| v0.22 | 2026-10-24 | The RECORDER is its own screen (FUNC + VOICE) with the DT2's TRIM, NAME and ASSIGN steps; recordings to any slot; 400 MB for samples (after a RAM check at power-on); MD machines +6 dB; a browser import tool; ONESHOT never goes silent at LEN 0 | `builds/v0.22-RECORDER/` | yes |
| v0.21 | 2026-10-23 | RESONATOR and CZ PHASE page 1 in the Elektron style: knobs for continuous controls, choices (WAVE, SEL, OCT, MOD, KF, SUS) by name in a box | `builds/v0.21-KNOBS/` | yes |
| v0.20 | 2026-10-23 | Fixes: the buzz on WaveTone/FM after a sample or PERC track (the link no longer touches the DSP's per-track routing), the RECORDER's flashing, SLICE's pages, the sample list; PERC drawn as the Machinedrum's screen; sample pages in the DT2's own geometry | `builds/v0.20-FIXES/` | yes |
| v0.19 | 2026-10-23 | SLICE, the Digitakt II's sixth sample machine: your WAV's cue points (or a grid, or its hits) as up to 64 slices, SLCE / LEN / NOTE mode, slices marked on the waveform | `builds/v0.19-SLICE/` | yes |
| v0.18 | 2026-10-23 | The Digitakt II's own sample engine: its interpolator and decimator, its STRETCH, WERP's clock, GRID NOTE mode, BARS 1-8 and SEG 1/32-1/8, no clicks at starts, ends and retriggers | `builds/v0.18-DT2-ENGINE/` | yes |
| v0.17 | 2026-10-22 | PERC is the Machinedrum: its 25 TRX/EFM/GND machines from the MD's own firmware (every reference case matches), TYPE p-lockable as before | `builds/v0.17-MACHINEDRUM/` | yes |
| v0.16 | 2026-10-22 | 96 MB of your samples on the +Drive, loaded at power-on over a fast checked link; recordings kept after power-off; the SAMP name list; waveforms for every slot | `builds/v0.16-DRIVE/` | yes |
| v0.15 | 2026-10-22 | DT2 SRC pages (knobs, waveform, RECORDER), one encoder click a choice, value names in the header, loops follow the knobs live; RECORDER: SRC IN/MAIN/TRK1-16, CHAN, YES records, ARM, R.LEN, R.STRT | `builds/v0.15-RECORDER/` | yes |
| v0.14 | 2026-10-22 | Sampling: page 2 of every sample machine records IN / IN L / IN R / MAIN into SAMP 124-127 (threshold, length); ONESHOT's CFAD heard | `builds/v0.14-SAMPLING/` | yes |
| v0.13 | 2026-10-22 | The Digitakt II's sample machines (ONESHOT, WERP, STRETCH, REPITCH, GRID) with DT2-style pages; four test sounds; your WAVs over USB, kept on the +Drive | `builds/v0.13-SAMPLER/` | yes |
| v0.12 | 2026-10-21 | PERC: labels follow TYPE; page 1 the machine's 8 parameters; page 2 TYPE + Machinedrum effects (AMD AMF EQF EQG FLTF FLTW FLTQ); no stray ring | `builds/v0.12-PERC-FX/` | yes |
| v0.11 | 2026-10-20 | PERC: your 24 Ravel drum machines (TRX/EFM/GND) as a machine, TYPE + 8 named parameters; Waverider removed | `builds/v0.11-PERC/` | yes |
| v0.10 | 2026-10-20 | No more dead notes on RESONATOR/CZ (voice stealing); PING/SHFT TYPE by name; Waverider osc 2 (page 2); GRAN granular filter type | `builds/v0.10-GRAN/` | yes |
| v0.9 | 2026-10-19 | CZ's release: the DCW envelope runs on past its sustain step at note-off, as on a real CZ | `builds/v0.9-CZ-release/` | yes |
| v0.8 | 2026-10-18 | Everything in v0.7 (CZ PHASE, RESONATOR, SHIFT, PING, Waverider), sized to fit the USB upgrade: Waverider has 9 tables (BITS, PHAS out) | `builds/v0.8-CZ/` | yes |
| v0.7 | 2026-10-18 | CZ PHASE machine (Casio CZ phase distortion), 8-step DCW envelope on pages 2–3, up to 6 voices | **withdrawn**: too big for the USB upgrade (`docs/usb-upgrade-limit.md`) | yes, but over 2 MiB |
| v0.6 | 2026-10-18 | RESONATOR machine (Rings-style modal resonator), up to 4 voices | **withdrawn**: too big for the USB upgrade (`docs/usb-upgrade-limit.md`) | yes, but over 2 MiB |
| v0.5 | 2026-10-18 | SHIFT filter type (frequency shifter) beside PING; DSP memory packed tighter | **withdrawn**: too big for the USB upgrade (`docs/usb-upgrade-limit.md`) | yes, but over 2 MiB |
| v0.4 | 2026-10-13 | PING filter type (SVF / LADR / VCFQ / LPG) on the FLTR page, any machine | **withdrawn**: too big for the USB upgrade (`docs/usb-upgrade-limit.md`) | yes, but over 2 MiB |
| v0.3 | 2026-10-11 | Waverider W2: all page-1 controls, built-in scanner, its names in the LFO lists | `builds/v0.3-Waverider-W2/` | yes |
| v0.2 | 2026-10-11 | Waverider W5: 11 tables, POS glide, display that follows the sound | none (superseded) | before the gate |
| v0.1 | 2026-10-06 | Waverider: a wavetable machine in MACHINE SEL | none (superseded) | before the gate |

---

## v1.24 — LONGPLAY (the 2.0 candidate)

`DN2mod_v1.24_LONGPLAY_OS1.11.syx` (on `builds` under `v1.24-LONGPLAY/`)
sha256 `de0f71c024fe6dd7fe1406be0443b5d4413802d46f38d0268f073e64d1f99fc2`
Gate: CLEARED TO FLASH, 2027-01-02 07:31 ET, run in the build session (97 gates; the slow steps passed one at a time with
`--only`, then reused by the full run under exact reuse). Source: commit `03324b4d` (branch `rel/mono`).
Emulators only; no unit has run it.

**After flashing, switch the Digitone off for a minute, then on.** Speakers low for the first notes.

**Adds, since v1.16**

- **SMEAR**, a new machine: loops a sample like tape, breaks it into grains, or both
- **PERFORM moves record into the pattern** as parameter locks, on every track they reach
- **lighter machines, so more play together.** the DSP plans over a third less time for one of each than in v1.16
- **PI-RC now matches the Machinedrum**, so it sounds a little different
- **the sample knob turns like the Digitakt II's**, with FLEX at the end of every bank
- **250 sample folders**, up from 128
- **CONTROL ALL** works from our machine pages
- FUNC + D on FLEX R.LEN steps 16, 32, 48 up to 128, then MAX

**Fixed**

- PERC and Monomachine machines silent, clicking or very loud after an update
- recordings lost or cut when made while samples load
- RECORDER stuck on WAITING after FLEX REC
- samples sliced on the Digitone at the wrong speed in REPITCH and STRETCH
- the metronome in your recordings
- a damaged sample silencing chorus, delay and reverb
- new here: a sample that fails to load is tried again, and a new recording can be sliced straight away

**Not in it:** stereo samples, stereo recording and USB MULTI. They stay in test builds (v1.23-t1).

**Tests**

16 tracks, VOICES at 1 unless it says otherwise, 30 minutes each. one is plenty
1. **drums:** PERC on all 16, a different TYPE on each, with TRX-CY, PI-SD, PI-CC and EFM-CY
2. **a bit of everything:** 4 stock machines, 4 PERC, 4 Monomachine, 4 sample tracks
3. **a normal song:** 3 ONESHOTs, a sliced break, FM TONE, DPRO WAVE, FM+, PERC on four beats, and a ONESHOT playing four-note chords
4. **the heavy ones:** DPRO DENS, DPRO DDRW, VO-6 and SMEAR, with 12 ordinary tracks
5. **two hours of normal use:** change patterns, save, load, record
6. **or just use it** for five days

**Known issues**

- nobody has run this build on a real Digitone yet
- **stereo samples from a test build are silent here.** they're kept, not deleted. import them again with "keep stereo" off, or stay on v1.23-t1
- coming from v1.23-t1 with USB MULTI on: choose your USB CONFIG again
- in the slice editor, LEN and ZOOM share a knob: check LEN if a slice plays short
- a PERFORM knob turned very slowly may not record
- a pattern holds locks for 80 parameters in all, and PERFORM moves on MIDI tracks aren't recorded
- SMEAR with DENS and OVLP near the top is heavy
- going back to v1.16: SMEAR tracks open as FM TONE there
- on v1.16 and older, samples in folders past 128 show under INCOMING; they come back to their folders here
- in GRID, turning the slice knob while a note plays changes the next note, by design

**Not proven by the gate**

- Everything on hardware.
- The harness can read a call that never returns as returned, and does not see a store below 0x40000000 (audit F103, F104: no
  fault known). The same file goes through a stricter harness before 2.0.

## v1.23-t1 — WIDE (TEST build)

File `DN2mod_v1.23-t1_WIDE_OS1.11.syx`, sha256 `f46d9fba657c74fe77bf54bbc160f7758249e60985dfa846db1d4d643fe01019`.
Gate: CLEARED TO FLASH 2027-01-01 11:53 ET. Source: branch `rel/v123`, `da44256d`.
Built on v1.22-t1: go back to v1.16 VOWELS if anything goes wrong.
Emulators only; no unit has run it.

**After flashing, switch the Digitone off for a minute, then on.** Speakers low for the first notes.

**Adds**

- **stereo chords stay stereo.** when a new stereo chord started just as the old one ended, some of it could play in mono until the next note. now it's stereo within a few milliseconds
- **samples sliced on the Digitone play at the right speed in REPITCH and STRETCH**
- **PERFORM setup shows the right parameter names** for any track, not only the selected one. and a recorded move no longer writes locks for a turn too small to change anything
- **FUNC + D on FLEX R.LEN** steps 16, 32, 48 up to 128, then MAX
- **chorus, delay and reverb are protected** from a damaged sound on any machine, not only SMEAR
- **a recording that couldn't be saved is no longer listed** as if it had been, after a power-off
- small: a very fine knob move on a resting FM TONE track is always heard, and a sample bank that is switched off can't play old audio

**Tests**

1. a stereo sample, a four-note chord, trig length 16 on a 16-step pattern, VOICES on DYN: does it sound the same every time round?
2. the same with drums and another chord on top: does anything drop out?
3. slice a sample on the Digitone, play it in REPITCH and in STRETCH: right speed?
4. PERFORM setup, looking at a track you haven't selected: right parameter names?
5. FUNC + D on R.LEN in FLEX REC, up and down: 16, 32, 48 up to 128, then MAX?
6. an old project of yours, played for half an hour: anything drop out, freeze or sound different?

**Known issues**

- nobody has run this build on a real Digitone yet
- only four stereo notes sound at once: a fifth plays in mono until one is free
- if you slice a new recording straight after making it, the screen can say NOT COPIED TO RECORDED. the recording is still in your project. wait a few seconds before slicing
- a pattern holds locks for 80 parameters in all, and PERFORM moves on MIDI tracks aren't recorded
- SMEAR plays stereo samples in mono, and USB MULTI is still unconfirmed on a unit (speakers down first)
- everything else listed for v1.22-t1 that isn't fixed above

## v1.22-t1 — STEADY (TEST build)

File `DN2mod_v1.22-t1_STEADY_OS1.11.syx`, sha256 `1992643f58fab954987ecfa48976843c179d6f0b9b5955b2bc976ab938dcc490`.
Gate: CLEARED TO FLASH 2026-12-31 13:47 ET. Source: branch `rel/v122`, `c85d4f58`.
Built on v1.21-t1: go back to v1.16 VOWELS if anything goes wrong.
Emulators only; no unit has run it.

**After flashing, switch the Digitone off for a minute, then on.** Right after an update it restarts without losing power; on every build before this one that could leave PERC and Monomachine machines silent, clicking or with a loud burst on each hit. This build has a fix, not confirmed on a unit.

**Adds**

- **machines no longer start on old tables** left in memory by a restart (the fault above)
- **a damaged sample in SMEAR can't silence the effects any more.** SMEAR's output is now guarded, and it starts clean at every power-on
- **a delay that has gone quiet follows tempo changes.** its next echo used to start at the old time and slide to the new one
- **clearer messages when a recording can't be saved.** FLEX REC says when bank A is full instead of NOTHING TO SAVE, and a recording that can't be copied into RECORDED on the +Drive now says so
- **a lighter DPRO ENS**: about a fifth fewer cycles at its heaviest in our software model, same sound. DDRW is slightly lighter

**Tests**

1. flash, switch off for a minute, switch on. speakers low for the first notes. do PERC and the Monomachine machines sound right?
2. only if you're happy to flash twice: send the same build again and play straight away, without the minute off, speakers low. still right?
3. put a delay on a track, let it go silent for 15 seconds, change the tempo, play a note: are the echoes in time from the first one?
4. fill bank A, record a FLEX take, press FUNC + YES: what does the screen say?
5. DPRO ENS with a chord, beside other tracks: does it sound as it did, and does anything drop out?
6. SMEAR on a few of your samples, with chorus, delay and reverb on: do the effects keep going?
7. an old project of yours, played for half an hour: anything drop out, freeze or sound different?

**Good to know**

- the load meter reads about 32% with nothing playing (one tester's unit, v1.21-t1). that's normal
- SMEAR's GRAIN SPRAY and PITCH RANDOM only do something with BLEND right of noon
- a stereo sample previews in mono from the +Drive, and its waveform shows one channel. it still plays in stereo
- on v1.16, don't record while LOAD TO PROJECT is running: the loaded sample can replace your take. test builds from v1.21-t1 on don't have this

**Known issues**

- nobody has run this build on a real Digitone yet
- PERFORM setup shows the wrong parameter names for a track that isn't the selected one: select the track first. fixed for the next build
- the first PERFORM move you record may write locks that don't change anything: delete them and record it again
- a sample sliced on the Digitone plays far too slowly in REPITCH and at the wrong speed in STRETCH (v1.16 too). ONESHOT and GRID are fine, or use an unsliced copy. fixed for the next build
- a held four-note stereo chord can sound different every second time round with VOICES on DYN: lock VOICES to 4, or keep the trig length under 16
- a pattern holds locks for 80 parameters in all, and PERFORM moves on MIDI tracks aren't recorded
- SMEAR plays stereo samples in mono, USB MULTI is still unconfirmed on a unit (speakers down first), and only four stereo notes sound at once
- everything else listed for v1.21-t1 that isn't fixed above

## v1.21-t1 — MOTION (TEST build)

File `DN2mod_v1.21-t1_MOTION_OS1.11.syx`, sha256 `cf5932726c262bc911e2a12b6ca05e2e1904dc4879f2d81a684c2ed458b6ad10`.
Gate: CLEARED TO FLASH 2026-12-29 19:54 ET. Source: branch `rel/v121`, `6b20a090`.
Built on v1.20-t1 (SMEAR, stereo samples and recording, and USB MULTI are in it): go back to v1.16 VOWELS if anything goes wrong.
Emulators only; no unit has run it.

**Adds**

- **PERFORM moves record into the pattern.** turn a macro while live recording and the move is written as parameter locks, on every track it reaches. stop turning and the macro goes back to where it was, so the pattern plays your move from then on
- **much lighter machines, same sound.** DPRO WAVE takes less than half the DSP instructions it did, SID about 40% fewer, the three FM+ machines about a quarter fewer, P-I snare and rimshot 23% fewer, P-I kick and tom about 11% fewer. coming from v1.16, the bigger change on the load meter is that chorus, delay and reverb rest when nothing is sent to them (in the test builds since v1.17-t1; the delay takes about 11 seconds of silence)
- **RECORDER no longer gets stuck on WAITING.** after you'd used FLEX REC, the normal RECORDER could keep that track's Q.REC and never record. it now keeps its own settings and starts when you press YES
- **a new recording plays at full level straight away.** on v1.19-t1 and v1.20-t1 the saved copy was normalised, but the one you heard stayed as recorded and TRIM showed no waveform until the project was loaded again. your saved recordings are fine
- **a recording can't be lost while samples load.** a take saved while LOAD TO PROJECT was still copying could be replaced by the loaded sample, and the screen still said SAVED. this one is in v1.16 and every test build since. they never share a slot now
- **a save that fails says so.** RECORDING NOT SAVED instead of SAVED. a send from your computer that stops halfway no longer blocks recordings and loads until a restart, and a take you close before naming still goes into RECORDED
- a FLEX take with Q.REC on PLEN no longer waits forever when the pattern's master length is INF
- keyboard HOLD (PTN + KEYBOARD) no longer switches itself back off as you let go of the keys

**Tests**

1. hold MOD, press FX, set up a macro on two tracks. press REC + PLAY and turn it for a bar, then let go. does the pattern play the move back, on both tracks?
2. the same with a macro that moves a DPRO WAVE or P-I track
3. a kit of yours that used to drop voices, with WAVE, SID, FM+ or P-I in it: better, the same or worse? which tracks cut out?
4. do WAVE, SID and FM+ still sound like they did? old patterns are the best test
5. set Q.REC on a FLEX track, go to a normal track, open RECORDER and press YES with the sequencer playing: does it record right away?
6. keyboard HOLD on and off a few times
7. record something quiet and save it to a slot: does it come back louder, and does TRIM show its waveform?
8. pick several long samples in +DRIVE, LOAD TO PROJECT, and record something straight away while they load. are the take and every sample there afterwards?

**Known issues**

- nobody has run this build on a real Digitone yet
- SMEAR on a damaged sample can silence the send effects, and possibly all sound, until you switch off and on (seen in our software model, not reported by anyone). if it happens, take that sample off the track first. v1.20-t1 has it too; a fix is being tested for the next build
- a delay that has been silent for about 11 seconds misses a tempo change: its next echo starts at the old time and slides to the new one. this is in every test build since v1.17-t1. a fix is being tested for the build after this one
- a pattern holds locks for 80 parameters in all: when they're used up, a recorded move stops being written
- PERFORM moves on MIDI tracks aren't recorded
- a few rare cases remain, with fixes being tested for the next build: a finished recording that can't be copied into RECORDED isn't always reported, and FLEX says NOTHING TO SAVE when bank A is full (free a slot, then FUNC + YES)
- the rest of v1.20-t1's list: SMEAR plays stereo samples in mono, USB MULTI is still unconfirmed on a unit (speakers down first), and only four stereo notes sound at once
- a slot list the +Drive refuses to write is not tried again until the next change to it
- a machine's own starting values can be missed when FUNC is held just after a knob was turned, and TEMPO + YES on a SLICE page does not do what stock does
- the load guard expects too little of DPRO DDRW at one note in each octave, where it blends two versions of its wave
- everything else listed for v1.20-t1

## v1.20-t1 — SMEAR (TEST build)

File `DN2mod_v1.20-t1_SMEAR_OS1.11.syx`, sha256 `9e480138477617b808e32dd147ca70cf43590af46b3b77315c26b4bec4e8a01c`.
Gate: CLEARED TO FLASH 2026-12-27 18:48 ET. Source: branch `stab/v120`, `2603c11f` (built from `9685453e`; only test scripts differ).
Built on v1.19-t1 (stereo samples, USB MULTI and the lighter drums are in it): go back to v1.16 VOWELS if anything goes wrong.
Emulators only; no unit has run it.

**Adds**

- **SMEAR, a new machine.** it loops a sample like tape, breaks it into clouds of grains, or blends the two. SPD reads forwards, backwards or stands still, FRZ holds the spot. two pages of knobs, one voice a track. its time stretch is after heavylight's Capicola
- **stereo recording.** set CHAN to STEREO on RECORDER or FLEX REC and the take keeps both sides. it uses twice the memory of a mono take
- **the sample knob turns like the Digitakt II's.** a slow turn goes one sample at a time, a fast one skips ahead. it stays in the bank you're in, and the FLEX buffers sit at the end of every bank
- **250 folders in the sample library,** up from 128. the samples you already have stay where they are
- **your tracks' samples load first,** even when you change kits or bring a track back while the pool is still loading
- **steadier under load.** a drum hit beside ringing samples is dropped less often, and a long stereo sample no longer stops early when the drums ask for too much
- the ST mark in the sample browser no longer sits on top of the slot number (thanks mike_Wazowski)

**Tests**

1. SMEAR on one track with a sample you know: turn each knob on both pages. any clicks, dropouts, or a knob that does nothing?
2. add SMEAR to a busy kit. which tracks cut out, if any, and on which machines?
3. record something clearly different left and right with CHAN on STEREO, save it, and play it on ONESHOT: both sides there, the right way round? still there after a power off and on?
4. the same with a FLEX track recording into a buffer
5. SAMP's knob, slow and fast: does it land where you want? scroll past the end of a bank into the FLEX buffers
6. your sample library: are all your folders and samples still there?

**Known issues**

- nobody has run this build on a real Digitone yet
- SMEAR plays a stereo sample in mono, as the mix of its two sides
- SMEAR with DENS and OVLP near the top is heavy: beside several PERC cymbals, some of their hits are lost
- parameter SLIDE doesn't move SMEAR's own knobs yet
- on an older build a SMEAR track opens as FM TONE, and CHAN set to STEREO reads as R
- on an older build, samples in folders past 128 show under INCOMING. they come back to their folders on this one
- the rest of v1.19-t1's list: USB MULTI is still unconfirmed on a unit (speakers down first), and only four stereo notes sound at once
- a stereo take saved, powered off and loaded back is exact in the emulator (checked after the gate, on this file); test 3 covers it on a unit
- everything else listed for v1.19-t1, except the long stereo sample that stopped early, which is fixed here

## v1.19-t1 — LIGHT DRUMS (TEST build)

File `DN2mod_v1.19-t1_LIGHTDRUMS_OS1.11.syx`, sha256 `f23304eeb96d88f3402afedec8356346cbd2919ee7e8cd27c7f50591f400c4d2`.
Gate: CLEARED TO FLASH 2026-12-26 17:02 ET. Source: branch `stab/v119`, `f1c8c6e9`. Built on v1.17-t1 (stereo samples and USB MULTI are
in it): go back to v1.16 VOWELS if anything goes wrong. Emulators only; no unit has run it.
v1.18-t1 was never published: this build holds all of it.

**Adds**

- **lighter machines.** with one of each machine, the DSP plans about 12 % less time than in v1.17-t1 and about 39 % less than in v1.16. EFM-BD, EFM-CP and PI-ML dropped the most
- **PI-RC matches the Machinedrum**: its sound was off before, so patterns that use it sound a little different. eight other TRX and P-I drums round exactly as the Machinedrum does; the difference is far below hearing
- **CONTROL ALL** ([TRK] held while turning a knob) from the mod's pages works as on stock pages: the same knob on every track, by that track's own machine
- a take saved while the project's samples are still loading keeps its end, and a slot emptied while it loads no longer loads on over a take recorded in its place
- **a block that starts late no longer passes its lateness on.** the load guard now counts only the time that is really left, so one overloaded moment does less to the next. a stereo note played at such a moment stays stereo
- a voice resting on its silence also wakes for MASTER TUNE, its track's note setting, and two settings that trade values

**Tests**

1. your busiest kit: which tracks cut out, if any, and which machines are they? better than v1.16 or v1.17-t1?
2. PERC drums you know well, above all EFM and P-I: does any sound wrong? (PI-RC is meant to be different)
3. save your project first. hold [TRK] and turn a knob on a PERC page with other machines on the other tracks: the same knob moves on each, and each still sounds right
4. load a project with many samples, start a recording straight away and save it: the take is complete, with no silence at its end
5. v1.17-t1's list, above all USB MULTI (speakers down first): which channels are right, which squeal if any, and the computer and DAW

**Known issues**

- nobody has run this build on a real Digitone yet
- USB MULTI: squealing channels and a freeze when changing USB CONFIG were reported on v0.84-t8. one cause of the squeal is fixed since v1.17-t1; the freeze's cause is not found, so save first
- CONTROL ALL moves every track unless you limit it in SETUP. a project saved after an unwanted turn keeps the changed settings
- a long or looping stereo sample can stop early when the drums ask for more DSP time than there is. found in our emulator, fix planned for the next build. v1.17-t1 has it too
- going back to v1.16 with a project that holds stereo samples: v1.16 counts them at half their size, so loading or recording samples there can overwrite part of them. keep a backup of those samples, and don't load or record new ones in v1.16 until you're back on a stereo build. v1.17-t1 has the same limit
- only four stereo notes can sound at once. any past that play in mono, though the sample is still marked ST. a long sample that's still ringing counts too. v1.17-t1 has the same limit, and its notes should have said so
- on v1.17-t1 a tester had a new stereo file play in mono until a restart. we have not found the cause yet; restarting brought the stereo back
- this is a 1.11 build
- DPRO-DENS costs half as much again on D notes; VO-6 costs more above C7
- everything listed for v1.16

## v1.17-t1 — STEREO + USB MULTI (TEST build)

File `DN2mod_v1.17-t1_STEREOUSB_OS1.11.syx`, sha256 `0d6ae7bd14ab1d8d6c469bfaa678c43e969d1ad0214a10baa04a038398335ea9`.
Gate: CLEARED TO FLASH 2026-12-25 07:21 ET. Source: branch `stab/v117`, `d8c6b0ea` (the build's own code is `47b1730d`'s; the
commit after it is the reviewed memory map). Built on v1.16 VOWELS: go back to v1.16 if anything goes wrong. Emulators only; no
unit has run it.

**Adds**

- **stereo samples** on every sample machine. a stereo voice now costs the DSP about half of what it did in the last stereo test build
- **USB MULTI**: every track and the inputs over plain USB audio, no driver and no Overbridge. a wrong address that garbled channels 1-12 and 33-34 is corrected. we need you to tell us if the squeal from v0.84-t8 is gone on every channel
- **more machines playing together.** PERC, Monomachine and sample voices are lighter, with the same sound: the DSP now plans about 30 % less time for them than in v1.16. sample voices and the send effects cost almost nothing while silent
- a stereo sample loaded from +DRIVE no longer loses its second half when you switch project and come back
- the metronome is no longer recorded into takes, and no longer starts a THRES recording
- quiet FM TONE voices now rest until their next note. this was meant to work since v1.12 but never switched on, so it is new on your Digitone

**Tests**

1. load a stereo sample (import page: "keep stereo") on ONESHOT, 4 tracks at once, with drums on top: both sides on every track, no 8-bit sound, no dropouts
2. the same with your busiest kit: tell us which tracks cut out, if any, and which machines they are
3. turn your speakers down first. USB CONFIG to USB MULTI, record all channels into your DAW for a few minutes: tracks 1-16 are on USB 1-32, the main mix on 33-34, delay/reverb/chorus on 35-40, the inputs on 41-42. tell us which channels are right and which squeal, if any, and whether it is macOS, Windows, iPad or Linux
4. save your project first. with the computer connected, change USB CONFIG from USB MULTI to USB AUDIO, then change the audio device in your DAW: does the Digitone freeze?
5. stock FM TONE: play a note after 10 seconds of silence, turn a knob or let an LFO move a setting between notes, hold long notes, use parameter locks without a trig: it should sound like v1.16
6. save a project with stereo samples, switch to another project and back, then power off and on: the samples still play, in stereo
7. metronome on, record MAIN: no click in the take

**Known issues**

- nobody has run this on a real Digitone yet
- v0.84-t8 could freeze when changing USB CONFIG or the DAW's audio device. we have not found the cause, so it may still happen
- CONTROL ALL ([TRK] held while turning a knob) works as usual between tracks on the same machine. turned from one of the mod's machine pages, it can move the wrong knob, or set an odd value, on tracks that use a different machine. until that's fixed, use it from the mod's pages only when the other tracks are on the same machine, or pick which tracks it reaches in SETUP. choosing the machine again on a changed track puts its settings back to their defaults. v1.16 most likely does it too
- a take you record while a project's samples are still loading can be saved with silence at its end. unloading a slot during that time and recording right away can also spoil the take. until the next build, give a project a moment to load before you record
- this is a 1.11 build
- DPRO-DENS costs half as much again on D notes; VO-6 costs more above C7
- everything listed for v1.16

## v1.16 — VOWELS (VO-6's late consonants, VOICES given back)

`DN2mod_v1.16_VOWELS_OS1.11.syx` (on `builds` under `v1.16-VOWELS/`)
sha256 `de031df44a9d7a08bc7d8e0e822d4fce951a5393c51f0ae72dd306a363a3712a`
Gate: CLEARED TO FLASH, 2026-12-23, run in the build session (86 gates; the slow steps passed in batches with
`--only`, then reused by the full run under exact reuse). Source: commit `7d508f08` (branch `fix/voices-back`).

**What changes** (v1.15 underneath):
- **MnM VO-6, CONS 37-42, 49-67 and 74-79** (audit F62). These consonants begin their vowel 41 to 68 blocks after
  the strike, as the Monomachine's do; the rest rule ended a voice after 32 silent blocks (64 for the AMP tail),
  before the vowel. A note that has not sounded yet now rests only after 128 silent blocks (85 ms); once it has
  sounded, the old counts hold.
- **VOICES given back** (Q-D-35, audit F63). PERC, SLICE and the Monomachine machines set a track to one voice; the
  value it had is kept and given back when the track goes to any other kind of machine, if it is still on that 1,
  on the pattern it came from, and with no project loaded or made since. It is kept in working memory only.
- Gate: `voices1` checks the value given back, nothing kept, another pattern and another project. The SHARC runner's
  `voice` rest case hushes after the note is heard (audit F64: a fault in the test, not in the build).

**Tests**
1. MnM VO-6, CONS 60 (then 40 and 77), a trig per beat: every trig sounds.
2. FM TONE on 3 VOICES, to PERC (1), back to FM TONE: 3 again.
3. VOICES set to 2 by hand on a PERC track, then FM TONE: stays 2.

**Known issues**
- Everything listed for v1.13.
- A track already left on one voice by an earlier build stays there; raise VOICES by hand once.

**Not proven by the gate**
- Everything on hardware.
- The gate's "stock machines bit-identical" step compared only silence on the stock tracks (audit F67; earlier releases
  very likely had the same). Checked by hand on this file instead: WaveTone, FM TONE and SWARMER sound and are
  bit-identical to stock after the machines and at the end of the chain, on 4 and on 15 tracks, with PERC or ONESHOT
  on track 1 or neither. FM DRUM makes no sound in the simulator, on stock either, so it is not compared; the bytes of
  Elektron's own DSP code are the same as in v1.15.

## v1.15 — MACROS (MODULATION SETUP's crash fixed, PERFORM lighter)

`DN2mod_v1.15_MACROS_OS1.11.syx` (on `builds` under `v1.15-MACROS/`)
sha256 `d64899a3b1fb2d35694863d57dff43f083c1d5b39088c6dc54da99cdd9f8b121`
Gate: CLEARED TO FLASH, 2026-12-22, run in the build session (86 gates; the slow steps passed in batches with
`--only`, then reused by the full run under exact reuse). Source: commit `86d0076e` (branch `stab/v115-af`).

**What changes** (v1.14 underneath):
- **MODULATION SETUP's crash** (audit F59). A MIDI track's CC values take their names from a stock function that
  returns a string object; SETUP called it as if it returned a pointer, and it wrote over its own first
  instruction. The next draw ran that and gave EXCEPTION (vector 4). Reached by setting a target to VAL1..VAL16 on
  the active track when that track is MIDI (one step left on G from the first slot lands on VAL16). SETUP now takes
  those names from the parameter table and never calls the function. It fits the two v0.96 reports; that it was
  the cause of both is not proven.
- **PERFORM in the audio interrupt** (audit F60): with 40 targets, 17,505 instructions a frame down to 1,840 with
  every macro at 0, and 22,985 down to 6,480 with every macro at 100 (emulator).
- Gate step `performwalk` also walks MIDI tracks (VAL16 to VAL1 on the active track, the CC values on another) and
  checks that the stock function is untouched. Negative control: v1.14 fails exactly those three checks.

**Tests**
1. On a MIDI track, [MOD] + [FX], MODULATION SETUP: turn G through VAL16 to VAL1. Names drawn, no EXCEPTION.
2. One macro with targets on synth tracks and a MIDI track's CC values, turned while a pattern plays.
3. A project with macros saved on v1.14 or earlier: they load and work.

**Known issues**
- Everything listed for v1.13.
- MnM VO-6 with CONS 37-42, 49-67 or 74-79: a note may not sound (audit F62; in every release with VO-6). Fix in v1.16.
- A track moved from PERC, SLICE or a Monomachine machine to a stock machine stays on one voice; raise VOICES by
  hand. Fix in v1.16.

**Not proven by the gate**
- Everything on hardware.

## v1.14 — PERFORM (PERFORM back, MODULATION SETUP hardened)

`DN2mod_v1.14_PERFORM_OS1.11.syx` (on `builds` under `v1.14-PERFORM/`)
sha256 `c7b697ec630435b41da2d647d9ee8f4b4297d00b7ebea825ccbfe6f5b4d5906b`
Gate: CLEARED TO FLASH, 2026-12-21, run in the build session (85 gates; the slow steps passed in batches with
`--only`, then reused by the full run under exact reuse). Source: commit `82304f71` (branch `stab/perform-back`).

**What changes** (v1.13 underneath):
- **PERFORM is back on** (off since v1.02): [MOD] + [FX], the eight macros, MODULATION SETUP, PERF MUTE. Each
  project's macros, kept while it was off, come back as they were saved.
- **MODULATION SETUP hardened** (the two EXCEPTION reports on v0.96, one with the screen full of random
  letters). The crash never reproduced in the emulator, on the old code or the new, so its exact cause is not
  proven; the fix removes every unchecked step it could have come from. Every parameter and group name is
  checked before it is drawn (printable, ended within its length, in RAM), and drawn as `--` otherwise. A
  machine's own parameter-name function is called only for the track on screen, and only after its table and
  function are checked to be real code. A track or parameter number out of range is ignored rather than used.
- New gate step `performwalk`: MODULATION SETUP walked across all 16 tracks of a kit mixing stock and custom
  machines, then again with every name pointer deliberately broken: no fault, and the broken names refused.
  A random SETUP fuzz on the same kit (two seeds) also ran clean.

**Tests**
1. [MOD] + [FX]: PERFORM opens. Turn a macro: its targets move, as on v0.99.
2. MODULATION SETUP: give one macro targets on tracks with different machines (stock FM TONE, PERC, ONESHOT,
   a Monomachine or MD track). Turn F through all 16 tracks and G through the parameters on each: names drawn,
   no EXCEPTION, no random letters.
3. A project saved with macros before v1.02: load it; the macros are there and work.
4. NAME a macro; PERF MUTE on and off.

**Known issues**
- **MODULATION SETUP still crashes on a MIDI track's CC values** (audit F59, found after release): a target set to VAL1..VAL16
  on the active track, when that track is MIDI, overwrites a stock function and the next draw gives the EXCEPTION. Avoid
  those targets; a power cycle clears it. Fixed in v1.15.
- Everything listed for v1.13.
- A name SETUP cannot check shows as `--`. If you see `--` where a real name should be, tell us the machine and
  parameter.

**Not proven by the gate**
- Everything on hardware, and the original EXCEPTION's exact cause.

## v1.13 — LIGHTER (drum machines and DENS lighter on the DSP)

`DN2mod_v1.13_LIGHTER_OS1.11.syx` (on `builds` under `v1.13-LIGHTER/`)
sha256 `24c3a354344c3f0a0e6c7228c365ce7136c8749f0abeb0dead94b0fda369423a`
Gate: CLEARED TO FLASH, 2026-12-20, run in the build session (85 gates; the slow steps passed one by one with
`--only`, then reused by the full run under exact reuse). Source: commit `173ba8fa` (branch `exp/v114-dens`).

**What changes** (v1.12 underneath):
- **TRX, EFM and P-I take about half the DSP time at their heaviest.** Their working memory sits in the DSP's
  fast L1 and their arithmetic is recoded: TRX-CY 39,000 -> 18,000 cycles, TRX-CP 37,000 -> 12,000, EFM-CY
  35,000 -> 17,000, PI-ML 30,000 -> 15,000. Every sample bit-identical to v1.12.
- **DENS and DDRW lighter**: wave tables read from L1 (DENS 35,000 -> 29,000, DDRW 20,000 -> 17,000), same sound.
- **The sample decimator reads its coefficients from L1**, same sound.
- **GRID's cell 64 and SLICE's slice 64 are playable** (SLCE 127); **GRID's cells meet exactly** (no frame dropped or
  repeated at a boundary; the overview highlights the cell that plays). From kittito's fork (shared).
- Gate: the scenes step's load cases really run the loader now (audit F56), with checks that packets were taken
  and VERIFY answered.

**Tests**
1. Your usual kits, especially with TRX, EFM, P-I, DENS and DDRW: everything sounds as on v1.12.
2. Busy kits that used to drop or steal voices: fewer dropouts.
3. GRID at 64 cells: SLCE at the top plays cell 64; SLCE locked to different cells on a few steps plays them back.
4. SLICE with 64 slices: SLCE at the top plays slice 64.

**Known issues**
- Everything listed for v1.12. PERFORM is still switched off (it is back in v1.14).

**Not proven by the gate**
- Everything on hardware.

## v1.12 — PARK (silent stock voices parked; VO-6 lighter)

`DN2mod_v1.12_PARK_OS1.11.syx` (on `builds` under `v1.12-PARK/`)
sha256 `ebc976c3ada1cc38f7b6b23a2c0bd2591a4871ceb34b87793fbb89e843fd3ea4`
Gate: CLEARED TO FLASH, 2026-12-19 on the laptop runner (run 50501069140, every step, 85 gates). Source: commit `0e2877bb`
(branch `stab/v112b`).

**What changes** (v1.11 underneath):
- **A silent stock voice is parked until its next trigger** (audit F48, the auditor's trial AB). An FM TONE, WAVETONE,
  FM DRUM or SWARMER voice that has gone quiet is skipped until its track is triggered again, which gives back about 12,000 DSP
  cycles a block per parked voice to the other tracks. Its next note is the same as an unparked voice's (to 1e-30) and
  starts on the same block; a held note is never parked. New gate step `park`.
- **VO-6 about a quarter lighter.** Its formant ramps, consonant filter and voiced/unvoiced crossfade run in float
  instead of the Monomachine DSP's exact arithmetic: worst block 40,889 -> 30,577 cycles. In every golden case the
  difference from v1.11 sits about 47 dB under the signal.
- The DSP bench's table cache is keyed correctly (a test-order effect found by the fresh-eyes pass; tests only).

**Tests**
1. Your usual kits: everything sounds as on v1.11.
2. Stock FM TONE, WAVETONE and FM DRUM tracks that rest between notes: each next note starts on time and sounds the same.
3. Slow attacks and held notes on stock machines: nothing cuts out.
4. VO-6: it sounds as before.

**Known issues**
- Everything listed for v1.11.
- Not checked yet: a slide into a parked voice, and SWARMER's parking.

**Not proven by the gate**
- Everything on hardware.

## v1.11 — SWITCH (owed notes and machine changes)

`DN2mod_v1.11_SWITCH_OS1.11.syx` (on `builds` under `v1.11-SWITCH/`)
sha256 `30658bfa9a6c821d228d6add59de3737ea40644761534e21fa9e67a51d9caf9c`
Gate: CLEARED TO FLASH, 2026-12-19 on the laptop runner (run 50435667821, every step). Source: commit `ee47279b`
(branch `stab/v111`).

**What changes** (v1.10 underneath):
- **An owed note is not played on the track's next machine** (audit F51, the auditor's trial AA). A note owed records
  the machine it was owed on (the frame's type, and PERC's TYPE); PERC's entry drops it when the track's machine is
  another by the next block. In the gate's three new scenes (sample tracks becoming TRX-BD, TRX-BD tracks becoming
  ONESHOT and DPRO-DENS) v1.10 struck the new machine and v1.11 stays silent.

**Tests**
1. Your usual kits: everything sounds as on v1.10.
2. A pattern change that turns busy drum tracks into sample tracks mid-bar: no stray drum hit on the new machine.

**Known issues**
- Everything listed for v1.10 except the owed note on the next machine.

**Not proven by the gate**
- Everything on hardware.

## v1.10 — OWED (sample notes under heavy load)

`DN2mod_v1.10_OWED_OS1.11.syx` (on `builds` under `v1.10-OWED/`)
sha256 `2d72edeb5ee67e8b786d44325abfb82a4034ad618b7d743835d0e5e915ec2fb6`
Gate: CLEARED TO FLASH, 2026-12-18 on the laptop runner (run 50205268486, every step). Source: commit `7b64045f`
(branch `stab/owednotes`).

**What changes** (v1.09 underneath):
- **A sample note left out on its strike block is owed, not lost** (audit F40, the auditor's trial W). Under a heavy
  load, a sample note struck on a voice that still sounds costs two renders, and the guard could leave it out; its
  trigger was in that one frame only, so the track went on with its old note. The samples now use PERC's owed notes:
  the note starts one block later (0.7 ms). The old note is not rendered again under it (no click).
- In the auditor's scene (eight sample tracks struck again beside a TRX-BD) v1.09 lost tracks 11 and 12 at every
  strike; v1.10 starts them one block late.
- New `scenes` case for it (F40), with v1.09 as its negative control.

**Tests**
1. Your usual kits, sample kits included: everything sounds as on v1.09.
2. Many sample tracks playing at once with long samples, struck together on the same step: every new note plays.

**Known issues**
- Everything listed for v1.09 except lost sample notes.
- An owed note plays on whatever machine the track has next (audit F51): if a track's machine is changed within
  5 ms after a note it couldn't fit, the new machine plays that note. Only reachable with a hand change in that 5 ms,
  or a retrig or late micro-timed trig in the last 5 ms before a pattern change that brings another machine.

**Not proven by the gate**
- Everything on hardware.

## v1.09 — LINK (loading while playing, loops, machine changes)

`DN2mod_v1.09_LINK_OS1.11.syx` (on `builds` under `v1.09-LINK/`)
sha256 `3ffb81bc7f39c84bf4c70573172a2eb897e11903f63cd0a49f8491efefae3e63`
Gate: CLEARED TO FLASH, 2026-12-16 on the laptop runner (run 49770220919, every step). Source: commit `0b7fee09`
(branch `stab/linkregs`).

v1.07 and v1.08 were never published: v1.07 LIGHTER cleared its gate but carried v1.06 FLOOR's lock-out and was held;
v1.07 STEADY and v1.08 CHANGE were superseded before their gate runs and cancelled. Everything in them is here.

**What changes** (v1.06 underneath):
- **Loading or previewing a sample while a pattern plays no longer cuts off ringing samples** (audit F34, F36). The
  sample link's receiver and the loaded-sample check ran in large pieces the load guard did not see; they now run in
  registers (a link packet 12,790 instructions to 2,956) and the check in 256-word pieces. With the loader's real
  sequence beside six and eight ringing samples, no sample is cut off or left out (v1.05, the last release measured: all six cut off in the gate's load scene).
- **Held and looped samples survive busy moments** (audit F33): a sample voice was stopped by its second left-out block,
  however far apart the two were; strikes are now forgiven every 64 blocks, as PERC's already were.
- **A machine change is charged when the next note plays** (audit F32), not when TYPE changes: ringing PERC tracks no
  longer lose 1 to 3 blocks for a reset that hasn't happened. The full reset is charged only when the machine left
  behind keeps delay lines (P-I, VO-6); otherwise 4,000 cycles.
- **Faster sample reading** (pcmfast; the fast PCM reader is adapted from kittito's MNMFX fork): a 48 kHz mono
  sample played forward at its own pitch, an octave up, or one or two octaves down costs about 8,900 cycles a block
  instead of 16,000; other pitches and 44.1 kHz samples cost the same as before.
- New gate part `scenes`: one VO-6 beside six samples (F31), a load beside six samples (F34), eight loops wrapping
  together (F33), a machine change with no note (F32) and the loader's real sequence beside six and eight samples
  (F36). Every case has a negative control that fails it (v1.05, v1.06 or v1.08).

**Tests**
1. Your usual kits, sample kits included: everything sounds as on v1.06.
2. Play a pattern with several long ONESHOT samples ringing and load or preview another sample: nothing ringing stops.
3. Loop several short samples together beside a busy PERC pattern: the loops keep going.
4. Change a PERC track's machine (or p-lock TYPE) while other PERC tracks ring: they don't drop out.

**Known issues**
- Everything listed for v1.06 except the three fixed above.
- A loop shorter than about 12 ms can still lose a block at some wraps under heavy load.
- Under a heavy load, a sample note whose voice is still ringing can be lost when it can't be fitted on its own block
  (audit F40; mostly with eight sample tracks struck together; a fix is being tested).

**Not proven by the gate**
- Everything on hardware.

## v1.06 — OWNCOST (machine costs known from the first note; each track learns its own)

`DN2mod_v1.06_OWNCOST_OS1.11.syx` (on `builds` under `v1.06-OWNCOST/`)
sha256 `4f2b98ce1470dad3f3447b59b5d954bb01ae1ac0c9ff075c256e1bdf024b4db7`
Gate: CLEARED TO FLASH, 2026-12-16 on the laptop runner (run 49680819413, every step). Source: commit `1df2edcd`
(branch `stab/ownrecord`).

**What changes** (v1.05 underneath):
- **The load guard knows every PERC and Monomachine machine's worst block** (measured in the emulator, a table of
  128 knob positions and the Monomachine types), so a changed machine's first notes are expected at what they can
  really cost, not learned after an overload (audit F27, F29).
- **Each track keeps its own record of what its machine costs** (audit F31, the auditor's trial B): the table is only
  the first guess; the record falls 1/64 a block, so a heavy machine beside ringing samples is not locked out. v1.06's
  first build (FLOOR, never published) kept the table's figure for good and locked DPRO-DENS, VO-6 and TRX-CY out.
- **A machine change with samples ringing no longer silences the changed track** (audit F29).
- New gate part `lockout`: four TRX-CY tracks beside six ringing samples must come back within 8 blocks and run at
  least 1 block in 6. Its negative control is the FLOOR build (1 block, then never).

**Tests**
1. Your usual kits, sample kits included: everything sounds as on v1.05.
2. Load a heavy project and play straight away: the first bars are as clean as the rest.
3. Hold long ONESHOT samples, then change a PERC track's machine (or p-lock its TYPE): the track plays.
4. Play DPRO-DENS, VO-6 or TRX-CY beside several ringing samples: they keep playing.

**Known issues**
- Everything listed for v1.05.
- Loading or previewing a sample while a pattern plays can cut off ringing samples (audit F34/F36; a fix is gating).
- A machine change can drop a block or three of ringing PERC tracks (audit F32; a fix is gating).

**Not proven by the gate**
- Everything on hardware.

## v1.05 — PAGEFLIP (a skipped block flips the output page; sample voices guarded)

`DN2mod_v1.05_PAGEFLIP_OS1.11.syx` (on `builds` under `v1.05-PAGEFLIP/`)
sha256 `d96eebb7dd8f7e3bc33e928da04f98ca6837a694cd51e9cabcb7479929ae1a1a`
Gate: CLEARED TO FLASH, 2026-12-15 on the laptop runner (run 49474026240, every step). Source: commit `e542d8e7`
(branch `stab/pirun`).

**What changes** (v1.04 underneath):
- **A late block can no longer leave the whole output damaged** (stability audit F28, Q-D-28): the audio engine plays
  from two alternating output pages; when the DSP fell a whole block behind, stock's audio task skipped the block
  without flipping the page, and from then on every block was written into the page being played: every track,
  stock machines included, torn and distorted until a power cycle. A small patch at the skip (`page_slip.asm`,
  counted in guard word SLIPS) now flips the page as a block that ran would. New gate part `pageslip`: stock slips
  under 1.10 and 2.2 frames, the build never does.
- **Every sample voice has an output guard**: samples clamped to +-8.0, and a block with a non-finite sample
  silenced, as PERC and Monomachine voices have had since v0.33.
- **The load guard ignores a block length outside 600,000..733,000 cycles** (audit F30): a late block no longer
  raises its limit.
- **A machine change starts its cost estimate high** (audit F27 seed): less overload on a changed track's first block.

**Tests**
1. Your usual kits, sample kits included: everything sounds as on v1.04.
2. Push a heavy kit until the load shows CPU, then stop it: every track sounds clean again straight away.
3. Preview samples in each bank, then play: every track still sounds clean.
4. Change a track's machine while a busy pattern plays: no burst of dropouts on its first notes.

**Known issues**
- Everything listed for v1.04.
- A PERC or Monomachine track whose machine changes while six or more ONESHOT voices ring can stay silent until
  they stop (audit F29; fixed in v1.06).

**Not proven by the gate**
- Everything on hardware.

## v1.04 — PREVIEW (sample preview reads its own bank and checks the entry)

`DN2mod_v1.04_PREVIEW_OS1.11.syx` (on `builds` under `v1.04-PREVIEW/`)
sha256 `98d3d9dbff4fb91a9a2f4131958eac72fac3a82d6d84e40de54505b363010db8`
Gate: CLEARED TO FLASH, 2026-12-15 on the laptop runner (run 49424165893, every step). Source: commit `cf43c3c9`
(branch `stab/q28`).

**What changes** (v1.03 underneath):
- **Previewing a sample from bank B, C or D** (Q-D-28): the preview took bank A's last slot (127) for any sample in
  banks B to D, and played that slot's entry without the check normal playback makes, so a stale or garbage entry
  could read sample memory at a random address. The preview now reads the slot's own bank and runs the same entry
  check: an entry that does not check out previews nothing. A sampler unit test fails on v1.03 and passes here.

**Tests**
1. FUNC + YES on samples in each of banks A, B, C and D: each previews its own sound.
2. After previewing, every track still sounds clean, stock machines included.
3. The +Drive library browser's preview, the same.

**Known issues**
- Everything listed for v1.03.

**Not proven by the gate**
- Everything on hardware.

## v1.03 — OWEDLIFE (a carried note waits at most 8 blocks)

`DN2mod_v1.03_OWEDLIFE_OS1.11.syx` (on `builds` under `v1.03-OWEDLIFE/`)
sha256 `e261c372d15794a84f2724a761e2c1c79ca2192ee2d0deb1c42c3c81bb957c7e`
Gate: CLEARED TO FLASH, 2026-12-15 on the laptop runner (run 49237326810, every step). Source: commit `decfc194`
(branch `stab/f24`).

**What changes** (v1.02 underneath):
- **A late note can't arrive long after its time** (stability audit F24): v1.02 carries a note the guard left out
  on its strike block to the next block. Under a long overload such a note could wait as long as the overload
  lasted, and every waiting note then sounded together. Each owed note now has an age (OWED_AGES, MNM scratch
  +0x32E0..); past 8 blocks (about 5 ms) it is dropped, as before v1.02. In busy patterns notes wait 1-3 blocks.

**Tests**
1. A busy PERC pattern beside sample chords: every hit sounds.
2. Push a kit past its limit, then thin it out: no burst of old hits when the load drops.

**Known issues**
- Everything listed for v1.02.

**Not proven by the gate**
- Everything on hardware.

## v1.02 — OWED (notes no longer lost under load; PERFORM switched off)

`DN2mod_v1.02_OWED_OS1.11.syx` (on `builds` under `v1.02-OWED/`)
sha256 `87d794ac544a84a13004af295ee799eace73f58a353355a871394c94039c2bb3`
Gate: CLEARED TO FLASH, 2026-12-14 on the laptop runner (run 49217849330, every step). The DSP memory map was
recorded on all 17 gate SHARC parts first: the only new memory is PERC's two words at MNM scratch +0x32D0/+0x32D4,
reviewed into the footprint. Gate changes: the perform, performrec and fastpaths steps check PERFORM's off state
(the fastpaths control: pf_publish publishing while off must fail the test). Source: commit `be5f6f37`
(branch `stab/f21`).

**What changes** (v1.01 underneath):
- **Notes that never played** (stability audit F21): a PERC or Monomachine voice the guard left out on the block
  its note started lost that note (the trigger is in one frame only). PERC's entry now builds this block's
  triggers OR the notes owed; a voice left out on a struck block owes its note to the next block. In the
  runner's heaviest scenes, 75-80 % of struck notes were lost on v1.01; on v1.02 none, played 1-3 blocks
  (0.7-2 ms) late. No overruns; peak load unchanged.
- **GUARDW** (audit F22): a window heard in the period it is read reports age 0, not "never".
  `tools/dn2diag.py guard` also asks again (for v0.97-v1.01 units).
- **PERFORM switched off** (owner, 2026-12-13): two EXCEPTION reports in MODULATION SETUP on v0.96 that the
  emulator could not reproduce. [MOD] + [FX] opens nothing of ours; no macro offset is applied (a project saved
  with a macro turned plays as with it at zero); each project's macros record is kept and comes back with PERFORM.

**Tests**
1. A busy PERC pattern beside sample chords: every hit sounds.
2. Monomachine voices in a busy kit: every note starts.
3. [MOD] + [FX]: nothing of ours opens; projects with macros load and play.
4. `dn2diag.py guard 60` runs its full minute.

**Not proven by the gate**
- Everything on hardware.

**Known issues**
- Very heavy kits still leave voice time out (now late notes, not lost ones); strict kit limits come next.
- Under a long overload an owed note can wait as long as the overload lasts (fixed in v1.03).
- Q-D-28 (a sample preview on v0.99 leaving every track hissing) and Q-D-17 (tracks distorted after heavy MIDI
  CC traffic) are being investigated.

## v1.01 — RELATCH (the slice re-latch window; the guard readout's copy)

`DN2mod_v1.01_RELATCH_OS1.11.syx` (on `builds` under `v1.01-RELATCH/`)
sha256 `cefb2fc1640e5c9661a65775c250ecf2fc8112fabfa47d9213fd574b7b9a7902`
Gate: CLEARED TO FLASH, 2026-12-14 on the laptop runner (run 49196930286, every step; a first run was dropped
by the runner mid-gate with no verdict). New unit test in the gate: `test_sampler_relatch.py`'s modulated-SLCE
case (fails on v1.00). Source: commit `99ecc6e4` (branch `stab/qd23`).

**What changes** (v1.00 underneath):
- **GRID and SLICE**: a change of SLICE SELECT in a note's first 24 blocks still takes the note again (a step
  lock arriving a block late plays the locked slice), but the window is now the note's own and isn't restarted
  by each change. Before, an LFO on SLICE SELECT restarted the note every block for as long as it ran, and
  stuck at whatever value held still for 24 blocks.
- **GUARDW** (`dn2diag.py guard`): the reply copies the DSP's words again if they changed mid-copy, so one
  reading can't mix two audio blocks.
- By design, unchanged: turning SLICE SELECT mid-note changes the display, not the sound; the slice is chosen
  at the note.

**Tests**
1. GRID or SLICE with an LFO on SLICE SELECT: each note plays its slice through; new notes follow the LFO.
2. A step lock on SLICE SELECT on a fast pattern plays the locked slice.

**Not proven by the gate**
- Everything on hardware.

**Known issues**
- Everything listed for v1.00. PERFORM's MODULATION SETUP exception (v0.96 reports) is still open here; PERFORM
  is switched off from v1.02.

## v1.00 — HARDENING (the DIGIPRO cursor bound and the zero-at-load check)

`DN2mod_v1.00_HARDENING_OS1.11.syx` (on `builds` under `v1.00-HARDENING/`)
sha256 `e4f543da30c3fd19281a255b3d23e1ce1117db95475655225134038789721f0d`
Gate: CLEARED TO FLASH, 2026-12-13 on the laptop runner (run 49119215385, every step). New unit tests in the gate:
`test_dpro_cursor.py`'s in-range sweep (stability audit F17) and `test_zero_at_load.py` (audit F18: every DSP word
the firmware assumes is zero at power-on is loaded as zero: the DIGIPRO cursor, the table fill, the guard's words,
the slots' rests/strikes/fades/peaks, the fast link's packet; its controls, a word outside the loaded region and a
word of code, fail). Source: commit `e16353c7` (branch `stab/f17`).

**What changes** (v0.99 underneath):
- **DPRO-WAVE, DPRO-DDRW and DPRO-DENS** (audit F17): a wavetable-build cursor whose pass index is inside the
  range check but past its own pass's length now restarts the build, so the build can never write outside its
  table. Bit-exact to v0.99 from a clean start.
- Nothing else plays differently.

**Tests**
1. Power on, load a project with DPRO-WAVE, DPRO-DDRW and DPRO-DENS tracks: they sound as on v0.99 from the first
   note.
2. The regression check above.

**Not proven by the gate**
- Everything on hardware.

**Known issues**
- Very heavy kits can still drop voices; strict DSP limits come with unit readings.
- The PERFORM macro-setup crash reported on v0.96 hasn't reproduced in the emulator with any custom machine.
- Everything listed for v0.99.

## v0.99 — CHORDS (the guard plans each voice at its own cost)

`DN2mod_v0.99_CHORDS_OS1.11.syx` (on `builds` under `v0.99-CHORDS/`)
sha256 `e816672c04a88b568a11f0839284baf79e65b11ceeb67cc34b524aa3696fec8d`
Gate: CLEARED TO FLASH, 2026-12-13 on the laptop runner (run 49051700341, every step). New SHARC part:
`slotedge` (every slot 25..64 of our machines' page at 0, 0x7F00, 0x8000 and 0xFFFF, as MIDI CCs/NRPNs can leave
it, for every Machinedrum and Monomachine machine: finite, under 8.0, clean after the defaults, and every word past
a slot's top plays exactly as the top; its control, PERC's parameter clamp removed, fails the last check). The DSP
memory check's footprint adds the guard's new per-slot words and the drum tables' reads now that more voices play.
Source: commit `9e8a3d21` (branch `stab/f3`).

**What changes** (v0.98 underneath):
- **The frame guard's expectations** (stability audit F3, F19). A PERC or Monomachine voice is expected at the most
  its machine has cost in that slot x 1.25 (or its last block x 1.5, at least 12,000; FLOOR while the slot's peak
  is unknown or a note brings another machine), not a flat 60,000. A sample voice reserves its last cost x 1.25
  while ringing (at most SMP_FLOOR) and x 2.125 on its strike block (at least SMP_FLOOR). The slot's peak falls by
  1/1024 a block the voice runs and by a quarter a block it is left out, so a costly moment (a knob swept and back,
  one slow block, a reload) doesn't hold the reserve up.
- In the emulator's chord scene (ONESHOT chords beside PERC and Monomachine voices), voices left out per 8 blocks
  over blocks 200 to 400: 0.44, against 7.92 on v0.98. Sample voices are still never left out for PERC (stress G).
  Every slot's peak forced to 200,000: back to normal in about 16 blocks, nothing past the guard's limit.

**Tests**
1. A busy pattern with ONESHOT chords beside PERC (hats) and a Monomachine track: fewer dropouts and clicks than
   v0.98.
2. A costly knob on a PERC or DPRO-DENS track swept to its end and back while a busy pattern plays: it settles back
   within about a second.
3. FM Tone, FM Drum, WaveTone, Swarmer, PERC, the Monomachine machines, a sample track and a MIDI track play as
   before; SAVE PROJECT, power off and on, reload.

**Not proven by the gate**
- Everything on hardware, including the unit's slower stock state (the strict kit limits wait for unit readings).

**Known issues**
- Very heavy kits can still drop voices; strict DSP limits come with unit readings.
- Everything listed for v0.98.

## v0.98 — CURSOR (the DIGIPRO build's place checked)

`DN2mod_v0.98_CURSOR_OS1.11.syx` (on `builds` under `v0.98-CURSOR/`)
sha256 `aca63f5183f2553e059a8c4218566d777e4f3ebbd1d8d6dd2b0e9c298dff6594`
Gate: CLEARED TO FLASH, 2026-12-12 on the laptop runner (run 48962273899, every step). The unit step runs the new
`test/test_dpro_cursor.py` (a cursor of all ones rebuilds inside the bank, to the same words; the code before the fix
fails it: it writes from 0x444000 on and never finishes). The DSP memory check's footprint no longer holds the two
spans below the bank the old build wrote in the runner's power-on-garbage part, so the gate fails if they return.
Source: commit `165147fa` (branch `stab/f15`).

**What changes** (v0.97 underneath):
- The DIGIPRO machines build their wavetable bank in the background after power-on and keep their place (wave,
  pass, sample, copy flag) in DSP scratch. **Correction (audit F18, 2026-12-12):** the DSP load writes that
  scratch as zeros at every power-on, so on a unit the place starts clean and earlier versions did not write
  outside the table at power-on; this release guards against a place damaged while running. A place outside wave 0..32, pass 0..9,
  sample 0..2047 or a copy flag other than 0/1 now restarts the build from the beginning, the DPRO tables' copy
  included; the machines play only at exactly "done" (wave 32). Found by the stability audit (F15).

**Tests**
1. DPRO-WAVE, DPRO-DDRW and DPRO-DENS right after power-on: silent for a moment while the bank builds, as before,
   then as on v0.97.
2. FM Tone, FM Drum, WaveTone, Swarmer, PERC, the other Monomachine machines, a sample track and a MIDI track play
   as before; SAVE PROJECT, power off and on, reload.

**Not proven by the gate**
- Everything on hardware.

**Known issues**
- Everything listed for v0.97.

## v0.97 — GUARDW (a read-only load readout; the DSP memory check)

`DN2mod_v0.97_GUARDW_OS1.11.syx` (on `builds` under `v0.97-GUARDW/`)
sha256 `0548ba57df2b44f33558d09e3ef1389d29cb1e1ad11d19ab3589248cf744edb9`
Gate: CLEARED TO FLASH, 2026-12-12 on the laptop runner (run 48916941061, every step). New step: `memmap` (every
SHARC part of the gate runs under a recorder of DSP data accesses; the build fails if our code shares memory with
stock outside `docs/memmap.json`'s reviewed list, or touches memory outside its own spans in
`docs/memmap-footprint.json`; its control, one reviewed span removed, fails). The SHARC runner's `tdm` checks the
new readout window by window (its control, the windows read four bytes off, fails). Source: commit `68ff9510`
(branch `stab/guardw`).

**What changes** (v0.96 underneath; nothing you can hear changes):
- **Guard readout.** The DSP sends its frame guard's 80 words (the time limit, the stock engine's entry time, our
  voices' end, each track's cost, the per-track misses) to the ColdFire in five windows of 16, in the idle packet's
  unused units. The ColdFire keeps the latest copy and answers SysEx command 37 with it. Nothing on the unit is
  written. `tools/dn2diag.py guard [SECONDS]` reads it from a computer and prints the numbers, with the worst seen
  over the run.
- **The memory check** above, in every gate run from now on.

**Tests**
1. FM Tone, FM Drum, WaveTone, Swarmer, PERC, a Monomachine machine, a sample track and a MIDI track play as on
   v0.96; SAVE PROJECT, power off and on, reload.
2. Overbridge / USB audio and the +DRIVE sample transfers as before (the readout uses the same link).
3. Optional, with a computer: `python tools/dn2diag.py guard 60` while a busy pattern plays prints the guard's
   numbers; the unit plays on unchanged.

**Not proven by the gate**
- Everything on hardware, including the readout's numbers on a real unit (the point of it).

**Known issues**
- Everything listed for v0.96.

## v0.96 — RECCLEAR (master tune for the Monomachine machines; lighter live recording)

`DN2mod_v0.96_RECCLEAR_OS1.11.syx` (on `builds` under `v0.96-RECCLEAR/`)
sha256 `d33c2b106fb23c5a296ec052e0968ae0e1abffe589fbcdfe9534a6fc0f8c25ff`
Gate: CLEARED TO FLASH, 2026-12-11 on the laptop runner (run 48625495897, every step). New steps: `recclear` (the same
live take recorded with and without the change, patterns and kit byte for byte equal; its control pokes a wrong mask
and fails), `fastpaths` (v0.79's idle fast paths' own tests, never in the gate before; its control breaks the
publication test) and the SHARC runner's `mtune` (below; its control, the pre-fix DSP code, fails it for every
machine). Source: commit `95294810` (branch `pr6-port`).

**What changes** (v0.95 underneath):
- **MASTER TUNE.** The Digitone sends SETTINGS > SYSTEM > MASTER TUNE to the DSP as one word, tenths of a hertz
  (440.0 = 4400; measured in the ColdFire emulator). The Monomachine machines (SID 6581, DPRO-WAVE, DPRO-DDRW,
  DPRO-DENS, VO-6, FM+STAT, FM+PAR, FM+DYN) now add 12 log2(word / 4400) semitones to their note, as the stock
  machines follow it: at 432.0 a note plays 31.8 cents lower. The ColdFire does not fold the tune into the note
  itself (the note word is the same at 440.0 and 435.0), so nothing is tuned twice. PERC's Machinedrum drums don't
  use the played note and are unchanged; the sample machines play samples at their own pitch as before.
- **Live recording.** Each recorded step was cleared with five calls into stock's lock-clearing code, four of them
  repeating the first one's work; now one call with the same result (Ericxgao's pull request #6, ported).

**Tests**
1. MASTER TUNE at 432.0: a Monomachine track and an FM Tone track on the same note are in tune with each other;
   back at 440.0 both move back together.
2. REC + PLAY with the sequencer running, chords of 4 to 7 trig keys (KEYBOARD on or off): every note lands as on v0.95.
3. Grid recording and erasing trigs while recording: as before.
4. FM Tone, FM Drum, WaveTone, Swarmer and a MIDI track as before; SAVE PROJECT, power off and on, reload.

**Not proven by the gate**
- Everything on hardware. The stock FM machines' own response to the word was not measured in the runner (its
  pitch measure was inconclusive on an FM tone); test 1 checks the two agree on a unit.

**Known issues**
- Everything listed for v0.95. Q-D-17 (distortion that stays until a reboot after a busy pattern): not reproduced in
  the emulator; nothing of ours outlasts a heavy load and a reload, and the DSP memory map finds no unintended
  overlap with stock (docs/memmap.json).

## v0.95 — SPEED (the same sound in fewer DSP steps)

`DN2mod_v0.95_SPEED_OS1.11.syx` (on `builds` under `v0.95-SPEED/`)
sha256 `b0586f57f9c3bc51ae829b2a7e08816de682e422c92e54852664eb7a8a12b1ea`
Gate: CLEARED TO FLASH, 2026-12-10 on the laptop runner (every step; the SHARC runner compares the output with v0.94's,
sample for sample; a new step, heaptrap, proves the heap guard of every emulator step can fail). Source: commit
`61cdfd2c` (branch `speed`).

**What changes** (v0.94 underneath; nothing you can hear changes):
- PERC's and the sample machines' loops count down in a register instead of memory, the output guard keeps its
  constants in registers, and the Monomachine voice ranking does without a test and branch per sample. The DSP
  program is about 3 KB smaller. Re-derived from kittito's fork's speed-up notes; every sound is bit-identical to v0.94.
- The ColdFire's symbol check now also catches a stock routine declared as returning a pointer.

**Tests**
1. A busy pattern you know (PERC, Monomachine and sample tracks, the reverb): sounds exactly as on v0.94; with FUNC
   held on a PERC or Monomachine page the load reads the same or a little lower.
2. FM Tone, FM Drum, WaveTone, Swarmer and a MIDI track as before; SAVE PROJECT, power off and on, reload.

**Not proven by the gate**
- Everything on hardware, as always.

**Known issues**
- Everything listed for v0.94. Under investigation: PERC and Monomachine voices glitching beside a busy PERC hat
  pattern and/or a busy ONESHOT, with distortion that stays until a reboot (reported on v0.94, Q-D-17).

## v0.94 — FADEIN (a PERC voice left out comes back without a click)

`DN2mod_v0.94_FADEIN_OS1.11.syx` (on `builds` under `v0.94-FADEIN/`)
sha256 `32fa19c59cc47cbb196592433530980be3b524d264b5fb243407a4d5aa10a968`
Gate: CLEARED TO FLASH, 2026-12-09 on the laptop runner (every step; the SHARC runner's guard step gains the fade-in
check: blocks 4 and 6 of the ALT case are the model's block faded in, exactly, block 2 untouched; its control, v0.93's
DSP code, fails it). Source: commit `0a91cbfe` (branch `v094`).

**What changes** (v0.93 underneath):
- Since v0.91 a PERC voice the frame guard leaves out for a block fades out instead of cutting. Now, when it plays
  again on its next block and no note was struck there, its first block **fades in** (sample j x (j + 1) / 32),
  so it comes back from silence without a step. A note struck on that block keeps its attack as it is.

**Tests**
1. A busy pattern (several PERC tracks, FM tracks, the reverb): fewer clicks on PERC voices when the CPU is high,
   and no new ones.
2. A single PERC track alone: as on v0.93.
3. The regression check above.

**Not proven by the gate**
- Everything on hardware, as always.

**Known issues**
- Everything listed for v0.93.

## v0.93 — ROOM (room for new features, two more safety checks)

`DN2mod_v0.93_ROOM_OS1.11.syx` (on `builds` under `v0.93-ROOM/`)
sha256 `26ba82906a48dced2b0d99cfdced1f8d7b5f2a1390b7f24155804186b2d43b34`
Gate: CLEARED TO FLASH, 2026-12-09 on the laptop runner (every step; slides gains a power-on-garbage check with its
control; every emulator step now traps a bad free; the UI fuzz maps the pool's mirror RAM whole, as the other
emulator steps do). Source: commit `96f49454` (branch `heaptrap`).

**What changes** (v0.92 underneath; nothing you can hear changes):
- **Room for new features.** The page code was down to its last 1,440 bytes. The parameter slides' working
  memory (11.5 KB) moved to spare RAM, so 13,056 bytes are free for what comes next.
- **Two more safety checks in every gate run**, against the kind of crash the USB MULTI test build hit at power-on:
  every emulator step stops on a bad free of memory, and no routine the mod calls is treated as returning a
  pointer where it returns a number.

**Tests**
1. The regression check above (it covers everything this version touches).
2. Parameter slides: a slide trig on an FM Tone track and on a sample track glides as on v0.92, also right after
   power-on, before anything else is played.
3. Power off and on a few times: every boot is clean and the first slides after it behave.

**Not proven by the gate**
- Everything on hardware, as always.

**Known issues**
- Everything listed for v0.92.

## v0.92 — POOL (POOL FULL in a new project, fixed)

`DN2mod_v0.92_POOL_OS1.11.syx` (on `builds` under `v0.92-POOL/`)
sha256 `c7934bcb5d8eec2a96edc30ea4d68693af6eacae9205e3d7135733649794e189`
Gate: CLEARED TO FLASH, 2026-12-09 on the laptop runner (every step; pools gains 14a, another project's library
samples over the whole pool give room only when the library holds their copy, with three controls; 14b, a project's
sample whose room was taken comes back from the library at a new address, byte for byte, and plays; 14c, one bad
read of a slot is read again, not marked, not moved). Source: commit `7faf9e1b` (branch `pool-room`).

**Fix** (v0.91 underneath; everything else as v0.91):
- **POOL FULL from LOAD TO PROJECT in a new, empty project.** The sample pool (the memory your projects' samples
  play from) is shared by all projects, and every project that ever loaded samples kept its share of it for good,
  deleted projects too. After enough projects, nothing was left for anyone. Now, **only when the pool is
  otherwise full**, a load may use room held by another project's samples, and only samples the +Drive library
  still holds a copy of. Recordings, samples with no library copy, and slice tables keep their room.
- **Nothing is lost.** When you open that other project again, each sample whose room was used is found changed,
  and it **comes back from the +Drive library** by itself: the title bar says **SAMPLES COMING BACK** while it
  does. Until it is back the slot is silent, never another project's sound.
- Every slot is **read twice** before it counts as changed, so one bad read never moves a sample.

**Tests**
1. The tester's case: in a new project, LOAD TO PROJECT a few samples from the +Drive library: they load (no
   POOL FULL), unless this project alone has filled the pool.
2. Open an older project whose samples you have not touched: everything plays as before.
3. Fill the pool from one project, then open an older project that used library samples: SAMPLES COMING BACK
   shows, and its samples play again after a moment.
4. A sample deleted from the +Drive library since: its slot shows as not loaded; the other slots play.
5. Recordings (the RECORDER's takes) are never given away: they play as before in their own project.
6. Power off and on in the middle of SAMPLES COMING BACK: the project loads, and the rest come back.

**Not proven by the gate**
- Everything on hardware: the pool's give-back and the samples' return are proven in the emulators.

**Known issues**
- A sample that is no longer in the +Drive library cannot come back once its room was used. Keep the samples
  your projects use in the library.
- Everything listed for v0.91.

## v0.91 — PLATE (a plate reverb, and fewer voices left out)

`DN2mod_v0.91_PLATE_OS1.11.syx` (on `builds` under `v0.91-PLATE/`)
sha256 `0b29d001233699e022e1fe7dd6bf789ac1938158aa37446be0f3769e170d8437`
Gate: CLEARED TO FLASH, 2026-12-08 on the laptop runner (every step, incl. the SHARC runner's new plate step: the
plate bit-exact to its model every block, silence in gives silence out, a negative control, its cost beside the
stock core's; and the guard's fade and third-strike cases). Source: commit `b8931fdd` (branch `perc-fade`).

**New** (v0.90 underneath; everything else as v0.90):
- **A plate reverb.** The master reverb's core is now Dattorro's plate, in stereo. The REVERB page, the sends,
  the input filters, MIX VOL and the routing are stock's. PRE is the pre-delay (0 to 0.3 s); DEC the decay, from
  a short room to a long plate (DEC 64 about 4 s, 96 about 12 s, 127 about 32 s); FREQ and GAIN a high shelf in
  the tank (FREQ its corner, GAIN how much of the highs stays). **Every saved project's reverb sounds
  different**: the stock reverb is gone. It costs the DSP about a third less than the stock core did.
- **Fewer sample voices left out.** The DSP guard reserved far more time for each sample voice than it
  needs (its last cost x 1.5, never under 60,000 cycles); it now reserves its last cost x 1.25 while it rings, and
  x 1.5 (at least 30,000) only on the block it is struck, so busy projects keep more voices.
- **A PERC voice left out fades** (PERC is the Machinedrum; the Monomachine machines run the same way). When the
  DSP has no time for a PERC voice in a block, the voice now ramps down from where it was instead of stopping
  dead, and it is only stolen (rested until its next note) at its third miss in a note, not its second. A miss
  is forgiven after 64 blocks (43 ms) in a row without one.

**Tests**
1. A project with reverb sends: the reverb is a plate. Turn DEC from low to high: a short room up to a long tail.
2. PRE adds a gap before the tail; FREQ and GAIN darken or brighten the tail.
3. Turn the reverb send off mid-tail and back: no click, no stuck tail.
4. Power-on: the first notes play with no reverb burst or noise.
5. A busy project (sample tracks playing chords, PERC tracks, Monomachine): fewer dropped notes than on v0.90; a
   PERC hit that is cut short fades out rather than clicking.
6. A long PERC note (a long decay) on a busy project keeps sounding through a short busy moment.

**Not proven by the gate**
- Everything on hardware: the plate's sound and cost, and the guard's reserve, are proven in the emulators.

**Known issues**
- POOL FULL from LOAD TO PROJECT in a new project: fixed in v0.92.
- Everything listed for v0.90.

## v0.90 — SLICES (the slice keys in order, and v0.89 IDLE)

`DN2mod_v0.90_SLICES_OS1.11.syx` (on `builds` under `v0.90-SLICES/`)
sha256 `716dbaa7d9de214606c0d2692480a8057c7b3d5c6c87a07b54f511e88a8c1370`
Gate: CLEARED TO FLASH, 2026-12-07 on the laptop runner (every step, incl. the new slices-fold: the KeyboardView's
notes called in the emulator for GRID 4 to 64 and SLICE 5, 7 and 40 slices across octaves, and seven controls
against stock's own notes, byte for byte). Source: commit `babbac68` (branch `slices-fold`).

**New** (v0.88 underneath; everything else as v0.88):
- **The slice keys in order.** On a SLICE track with slices, or a GRID track, with SLCE at NOTE, and KEYBOARD set
  to **MODE FOLDED, SCALE CHROMATIC, ROOT C**: [TRIG] 1 to 16 play slices 1 to 16. Each KEYBOARD octave above
  the middle one plays the next 16 (octave +1: slices 17 to 32, and so on). Keys past the last slice are silent.
  In every other KEYBOARD setting, and on every other track, the keys play exactly the notes they did before.
- **v0.89 IDLE** (never released on its own): the DSP's fixed cost each block, with nothing playing, is down
  from 14,534 to 11,413 instructions (the TDM link and the recorder's input loop made leaner), which leaves more
  room for voices. The slice editor's D now names its mode: PREVIEW ONCE or LOOPS.

**Tests**
1. A GRID track (GRID 16), SLCE at NOTE, KEYBOARD folded, chromatic, root C: [TRIG] 1 to 16 play slices 1 to 16
   in order.
2. GRID 64: octave up one, [TRIG] 1 plays slice 17; up three, [TRIG] 16 plays slice 64.
3. A SLICE track with 7 slices: keys 1 to 7 play them; keys 8 to 16 are silent.
4. Change SCALE, ROOT or MODE, or set SLCE to a slice: the keys play as they did on v0.88.
5. The slice editor: D shows PREVIEW ONCE or LOOPS.
6. A busy project (PERC, Monomachine, sample tracks, chords) plays as on v0.88, or with fewer dropped voices.

**Not proven by the gate**
- Everything on hardware: the key rule and the idle overhead are proven in the emulators.

**Known issues**
- There is no readout of which slices a page holds yet.
- The trig LEDs show the stock keyboard's layout, not the slices.
- Keys while KEYBOARD's octave is below the middle are silent under this rule.
- POOL FULL from LOAD TO PROJECT in a new project (a tester's report): the shared sample pool's room is held by
  other projects' samples, deleted projects' too. Load into the project's slots directly until the fix.
- Everything listed for v0.88.

## v0.88 — RECFIX (the recorder's space belongs to the open project)

`DN2mod_v0.88_RECFIX_OS1.11.syx` (on `builds` under `v0.88-RECFIX/`)
sha256 `33bab081d8c3476dcabf01efbfa65e02ca1bb914aed6960dd95ac81a610c877a`
Gate: CLEARED TO FLASH, 2026-12-07 on the laptop runner (every step; pools gains fact 13: another project's
take over the whole recordings' area holds none of the room in this one). Source: commit `1f98feea` (branch
`recfix`).

**Fix** (v0.87 underneath; everything else as v0.87):
- **The RECORDER said NO ROOM / UNLOAD ONE in an empty, new project**, and nothing could be recorded. The
  recordings' space (about 31 MB, five and a half minutes) was shared by every project, and the takes of
  older, deleted or cleared projects still held their part of it. After enough projects with takes, no gap
  was left. Now **the space is the open project's alone**: a new project always starts with all of it free.
- A project you load again finds its own takes as it left them, as long as no other project has recorded
  over them since. A take that was recorded over is held **silent** (it shows as not loaded), never played
  as another project's audio. A load deletes nothing.
- **NO ROOM now says what holds the space** on its second line: FLEX BUFS (the FLEX buffers' room) or
  UNLOAD ONE.
- **NO FREE SLOT** shows only when no slot is actually free now (before, it could show from the page's
  first choice).

**Tests**
1. Make a new, empty project: open the RECORDER and record. It records (no NO ROOM).
2. Record a few takes in project A, switch to project B, record there, then back to A: A's takes play,
   unless B's recordings filled the space they used, in which case they stay silent (not loaded), never
   B's audio.
3. With FLEX buffers reserving room, fill the recorder until NO ROOM: its second line says FLEX BUFS.
4. With every slot full, NO FREE SLOT; delete one, and the recorder records again.
5. Everything you use from v0.87 works as before.

**Not proven by the gate**
- Everything on hardware; the space rules are proven in the emulator (pools, recorder steps).

**Known issues**
- A take another project recorded over stays silent: it is not yet copied back from its +DRIVE > RECORDED
  copy (that comes next).
- Everything listed for v0.87.

## v0.87 — FLEXFIX (FLEX recorder trigs: restarts that work, takes that are never refused for nothing)

`DN2mod_v0.87_FLEXFIX_OS1.11.syx` (on `builds` under `v0.87-FLEXFIX/`)
sha256 `122c428148063790711a777b501fa3f549b28ca1bc1bd9b7cfa4b54e59f91cd4`
Gate: CLEARED TO FLASH, 2026-12-06 on the laptop runner (every step, incl. the new flexrestart: a recorder trig restarting the running take on both processors, the take the input from the restart, sample for sample). Source: commit `8fc3a165` (branch `flex-ot`).

**Fixes** (v0.86 underneath; everything else as v0.86):
- **A recorder trig into its own running take now starts it again** (the Octatrack's way, new in v0.86).
  On v0.86 it was refused: while a take recorded, any other command the mod sent the DSP made the take
  look like a manual recording, and every trig was turned away as "a manual take's turn".
- **A manual recording is saved once.** With that same mix-up, a trig take that ended after a manual
  recording in the same session was saved again into the manual recording's slot (since v0.41). Your
  recordings are now never written by a buffer take.
- **A rec trig that sometimes did not record**: a trig landing while the mod re-planned its buffer's
  room was refused NO ROOM (since v0.49).
- **One-shots**: re-arming one track's one-shots (YES YES) could, in a rare moment, re-arm another
  track's one-shot that had just fired.
- **A trig on a pattern's last step** that fired a tick into the next pattern recorded into the next
  pattern's buffer; it records into its own.
- A pattern change plans the buffers' room at once.

**Tests**
1. FLEX track, ordinary recorder trigs on steps 1 and 5, R.LEN 8: each trig on step 5 starts the take
   again; play it back: it begins at step 5's audio.
2. Make a manual recording (RECORDER, YES), then let FLEX recorder trigs record a few takes: the manual
   recording plays and saves exactly as it was.
3. A FLEX track recording every pass for a few minutes, other tracks playing, the +Drive browser opened
   now and then: no trig refused (no NO ROOM, no "manual take" on the status line).
4. One-shots on two FLEX tracks; YES YES on one while the other's fires: the other stays spent.
5. Everything you use from v0.86 works as before.

**Not proven by the gate**
- That a FLEX take recorded on PLAY's first step is *heard* on its second pass: that check (flexlag0) read
  the wrong buffers on every build (found on 2026-12-05); its timing and the DSP's playback of the take are
  checked, and the other FLEX playback checks hear it. The check is being rebuilt.
- Everything on hardware: the restart and the one-shot fixes are proven in the emulator only.

**Known issues**
- A trig on a new pattern's very first step can still record at the previous pattern's R.LEN (the next
  plan comes a moment later); the following passes are right.
- A restart by a track with a longer R.LEN than the running take's is held to the running take's length.
- Everything listed for v0.86.

## v0.86 — LEAN (lighter sample voices; FLEX recorder trigs as on the Octatrack)

`DN2mod_v0.86_LEAN_OS1.11.syx`
sha256 `280b03a9ce09aacc4a0dd6ba77398ab366a7d865ac498e070a179c6b864f60e8`
Gate: CLEARED TO FLASH, 2026-12-05 on the laptop runner (every step; new: the SHARC runner's smpcost part holds the sample voices' cost; flexcore's Octatrack one-shot and restart checks). Source: commit `032c0b34` (branch `v086`).

v0.85 TRUEPITCH, plus:

**Lighter sample voices.** ONESHOT, WERP, REPITCH, GRID and SLICE read their interpolation table from the
DSP's fast memory instead of its slow memory: each sounding voice costs the DSP about 40 % less (measured in
the DSP emulator, one voice: ~16,600 cycles a block down to ~9,900). More sample voices before the
frame-time guard steps in, and more room beside heavy machines. The sound is bit for bit the same.

**FLEX recorder trigs work as on the Octatrack.**
- One-shot recorder trigs belong to the track: when one fires, every one-shot of that track is spent, in
  every pattern, until YES YES on FLEX REC, a project change or a power cycle arms them again. (Before, only
  the step that fired was spent, saved into the pattern, so it stayed spent after a power cycle and a second
  one-shot on the track fired too.)
- A recorder trig while its own buffer is recording starts the recording again from its step (before: BUSY).
  A trig for another buffer while one records still shows BUSY (one recorder).

**Tests**
1. The regression check (top of this file).
2. Many ONESHOT/GRID/SLICE voices (VOICES up, chords, several tracks) beside a heavy machine: fewer dropped
   voices than v0.85 before the guard steps in; no clicks, no change in sound.
3. FLEX: two one-shot recorder trigs on one track (steps 1 and 9), R.LEN 8: one take only; YES YES on FLEX
   REC: they record once more.
4. FLEX: a one-shot fired, then power cycle (or another project and back): armed again.
5. FLEX: R.LEN 32, a recorder trig on steps 1 and 17: the take starts again at step 17 (no BUSY).
6. FLEX: two FLEX tracks on different buffers, trigs on the same step: the lower track records, the other
   shows BUSY.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- A FLEX take at GAIN 0 plays back quieter than its source (as v0.85).
- Everything listed for v0.85.

## v0.85 — TRUEPITCH (previews at the sample's own pitch)

`DN2mod_v0.85_TRUEPITCH_OS1.11.syx`
sha256 `2a6626fc4c5aedfd7cd10ce84ac1ccefc55b9314dc99c8d370122a5816136b64`
Gate: CLEARED TO FLASH, 2026-12-04 on the laptop runner (every step; the SHARC runner's preview step now plays 44.1, 96 and 22.05 kHz samples, one to its end and one looping, each equal to the model and to the source read at its rate, with a negative control; the recorder step checks the preview's rate from a slot's entry and from the +Drive's command). Source: commit `dc2584b0` (branch `v085`).

v0.84 LOADALL, plus:

**Previews at the right pitch.** A sample that isn't 48 kHz played a little sharp in the +DRIVE
browser's preview and the slice editor's (a 44.1 kHz sample about a semitone and a half high), while on
a track it played at its own pitch (a tester's report). Previews now read the sample at its own rate,
as a ONESHOT track does. 48 kHz samples preview exactly as before.

**A quicker +DRIVE browser.** Finding a library sample's slot in the pool asked which banks are in use
twice for every slot of every bank, for every row drawn; it now asks once. About a third less work per
redraw in the emulator; the same rows and the same matches.

**Tests**
1. The regression check (top of this file).
2. A 44.1 kHz WAV on the +Drive: preview it (FUNC + YES, or AUTO-PREVIEW), then play it on a ONESHOT
   track at C5: the same pitch.
3. The same sample in the slice editor's preview: the same pitch.
4. A 48 kHz sample: previews as before.
5. A looping preview in the slice editor (D): loops as before.
6. The +DRIVE browser on a folder of many samples: scrolling keeps up; samples already in the pool show
   their slot as before.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- A FLEX take at GAIN 0 plays back quieter than its source. Its fix waits for a check of the DSP
  emulator against the unit itself (a probe build for the owner's unit first).
- Everything listed for v0.84.

## v0.84 — LOADALL (LOAD TO PROJECT loads every ticked sample; POOL FULL said)

`DN2mod_v0.84_LOADALL_OS1.11.syx`
sha256 `78ec89f470b78df4b393fcd1f6d407ecac15bc39bf463b2ee352c52bf533ae8c`
Gate: CLEARED TO FLASH, 2026-12-04 on the laptop runner (every step; the sample link's library run now asks for 20 samples at once and checks all 20 land in the pool, then that a full pool says POOL FULL once with how many were let go). Source: commit `f857324` (branch `v084`).

v0.83 EXPORT, plus:

**LOAD TO PROJECT takes every ticked sample.** Ticking more than 16 samples in the +DRIVE browser
and choosing LOAD TO PROJECT loaded only the first 16 and quietly dropped the rest (a tester's
report). It now loads all of them, one after another.

**POOL FULL.** When the project's sample pool has no free slot or no room left, the title bar says
**POOL FULL: n NOT LOADED** instead of nothing happening.

**Tests**
1. The regression check (top of this file).
2. +DRIVE: tick 20 or more samples, RIGHT, LOAD TO PROJ: all of them appear in PROJECT RAM.
3. A folder's row: LOAD TO PROJ: everything in it loads.
4. With the pool nearly full, load more than fits: the title bar says POOL FULL and how many weren't
   loaded; the rest are in the pool.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- VOICE SETUP still doesn't show a one-voice lock on a track whose machine was loaded before v0.78
  (being looked into).
- A FLEX take at GAIN 0 plays back quieter than its source (being fixed).
- The +DRIVE and slice editor previews play a sample that isn't 48 kHz a little sharp (being fixed).
- Everything listed for v0.83.

## v0.83 — EXPORT (save a project's samples to your computer and put them back)

`DN2mod_v0.83_EXPORT_OS1.11.syx`
sha256 `f965a78f72f6822611c3bc1232f0ea768affe5d5569132ca5106fd5b46cf325b`
Gate: CLEARED TO FLASH, 2026-12-03 on the laptop runner (every step; the sample link's save run now also reads the +Drive's pool image back at five places, across a sector's end and at the image's end, compares every byte with what the +Drive holds, refuses past the end, and writes nothing). Source: commit `ac6a4d0` (branch `v083`).

v0.81 BOOTCHECK, plus (v0.82 NAMES was folded into this build rather than released on its own):

**Whole names on the Sample Import page.** The page used to get only the first 24 letters of each
+Drive sample's and folder's name, so sample packs whose names share a long start ("CYMATICS - TRAP
& 808S KICK 01", "... KICK 02") all looked the same there. With this build the page asks for the rest
and shows each name whole (35 letters for a sample, 30 or 31 for a folder). The page works as before with older builds.

**Save a project's samples.** Asked on Discord (as the Digitakt does). An Elektron Transfer project
backup carries no samples, because the mod keeps a project's samples in its own part of the +Drive.
Now, on the Sample Import page, open the **Project slots** tab and press **Save project's samples…**:
the page reads the active project's samples back from the unit and saves one .zip: a WAV for each
slot (mono or stereo, at its rate), and manifest.json with each slot's number, short and long name,
folder and slice table. To put them back, drop that .zip on the left: every sample goes to the slot it
came from, with its names, folder and slices; then **Send** (Replace all · choose each slot).
Sample link 10.

**Tests**
1. The regression check (top of this file).
2. A project with a few samples (one sliced, one with a long name, one in a folder): Save project's
   samples…: a .zip with one WAV per slot and manifest.json. The WAVs play on the computer.
3. A new project, drop that .zip on Sample Import, Send: the same samples in the same slots, the
   long names, folders and slices as before.
4. With an older build on the unit the button stays greyed out.
5. Send a sample whose name is longer than 24 letters (and a folder of 25-30 letters) from Sample
   Import, reconnect: the right-hand pane shows the whole names. The +DRIVE browser: names as before.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- Bank A's slots (SAMP 1-122) only; banks B-D aren't saved yet.
- Reading back is about as fast as sending: a large project takes a few minutes.
- Everything listed for v0.81.

## v0.81 — BOOTCHECK (a read-out of what power-on restored, and the working project's save checked in the gate)

`DN2mod_v0.81_BOOTCHECK_OS1.11.syx`
sha256 `6daf3069d7ee671974bff706e5d3adb00ce1aeabd2678120cfa9c597942b152f`
Gate: CLEARED TO FLASH, 2026-12-03 on the laptop runner (every step, incl. the new mirror: every machine type through the Digitone's own save and restore of the working project, and a MACHINE SEL change reaching it, each with a control that must pass and one that must fail; and DIRECT JUMP's new boot run: the power-on record read and shown by PTN + FUNC + NO). Source: commit `5dd1450` (branch `v081`).

v0.80 PREVIEW, plus:

**The power-on record.** A tester's project came back from a power cycle with every machine on FM
TONE while its patterns were fine. The Digitone doesn't restore your working project from the
+Drive at power-on: it keeps a copy in memory and writes it to internal flash when the power goes,
and reads that back when you switch on. Nothing of the mod's is on that path (docs/poweron-restore.md),
but the next time it happens we want to know which way it went. Straight after power-on, hold
**PTN**, then press **FUNC + NO**: the title bar shows

    BOOT B0 F4 R0 H0 K12

- **B**: which of the two flash copies it read (0 or 1; -1 none),
- **F**: the Digitone's own boot flags,
- **R**: 1 if the copy was refused and an empty project made instead,
- **H**: 1 if a copy's header was rejected,
- **K**: how many kits hold any machine other than FM TONE.

It only reads; it changes nothing. If your machines ever come back as FM TONE, a photo of this
straight after power-on is what to send.

**Tests**
1. The regression check (top of this file).
2. Power on, hold PTN, press FUNC + NO: BOOT ... shows in the title bar. Release: the PTN menu as before.
3. FUNC + NO without PTN: as before (nothing new).
4. PTN + YES / PTN + NO still set DIRECT JUMP on and off.
5. Make a project with a few machines of the mod's on several tracks, change one track's machine,
   wait a few seconds, power off and on: the machines are as you left them, and K counts those kits.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- If a power cut happens while the Digitone writes its working copy, stock firmware can come back
  with old kits under new patterns; this build doesn't change that, it shows it (BOOT ... R0 with K
  lower than the kits you used). SAVE PROJECT keeps a copy on the +Drive that this doesn't touch.
- A FLEX take at GAIN 0 plays back quieter than its source (a tester, 2026-12-02; the gate's
  older emulator read it as level). Being fixed.
- The +DRIVE and slice editor previews play a sample that isn't 48 kHz at 48 kHz (a 44.1 kHz
  sample about a semitone and a half high); on a track it plays at its own pitch. Being fixed.
- Everything listed for v0.80.

## v0.80 — PREVIEW (AUTO-PREVIEW in +DRIVE; SLCE / LEN read-outs; stock pop-ups over the mod's pages)

`DN2mod_v0.80_PREVIEW_OS1.11.syx`
sha256 `1242468296d4f6ab556928761218a2b78c60009d125cdbaf6c97d395ebde6d91`
Gate: CLEARED TO FLASH, 2026-12-02 (every step, incl. the new popup step: KEYBOARD's pop-up over the
RECORDER pixel for pixel as over a stock page, sliding in and up, v0.79 failing it; readout: SLCE and
LEN each one read-out a turn with their own text, other knobs none; autopv: ticked in the menu, each
sample the cursor lands on plays at once, a held arrow plays only where it stops, unticked nothing;
DIRECT JUMP's persist case now also reads and keeps AUTO-PREVIEW's bit). Source: commit `ab71583`
(branch `v080`; on the owner's laptop runner).

v0.79 MOVES, plus:

**AUTO-PREVIEW** (owner, as the Digitakt II's sample browser). The +DRIVE and PROJECT RAM browser's
action menu (RIGHT) has a new last row, **AUTO-PREVIEW**, with a tick box. YES ticks it. Ticked, every
sample the cursor lands on plays at once (the first ten seconds, as FUNC + YES's preview), and moving
on stops it; folders play nothing. Holding an arrow down plays nothing while the list runs on, then the
sample it stopped on. Letting go of YES or FUNC does not stop it. The setting is the instrument's, kept
with DIRECT JUMP's (not per project). The menu now scrolls when it has more than six rows.

**SLCE and LEN read-outs** (owner, as the Digitakt II's). Turning SLCE or LEN on a SLICE or GRID track
shows "Slice Select=7" or "Slice Length=1" in the title bar, with the Digitone's own pop-up: it looks,
slides in and times out like every stock read-out. The value under the knob still shows too.

**Stock pop-ups over the mod's pages** (v0.79's known issue). The KB Octave pop-up (KEYBOARD, or UP in
KEYBOARD mode), and every other stock title-bar read-out, was drawn under the mod's pages and so never
seen. It is now drawn over them.

**Tests**
1. The regression check (top of this file).
2. +DRIVE browser: RIGHT on a sample, the last row AUTO-PREVIEW, YES: the box ticks, the menu stays.
   NO: the sample under the cursor plays. DOWN: the next plays. Hold DOWN: nothing until you let go,
   then the one it stopped on. On a folder: nothing. Untick: nothing plays as you move.
3. Power off and on: AUTO-PREVIEW as you left it.
4. A SLICE track: turn SLCE, then LEN: "Slice Select=N" / "Slice Length=N" in the title bar, then it
   goes away as stock's do.
5. On a mod page (a sample machine's, the RECORDER, PERC): KEYBOARD: the KB Octave pop-up shows.

**Known issues**
- This is a 1.11 build.
- VOICE SETUP does not show the one-voice lock on a track whose machine was loaded before v0.78 (the
  count reads one less: "15 available"). On the list.
- Stereo samples are only in the stereo TEST build (v0.76-t4), and on voices 9-16 they still play left
  only. The likely cause is found (the stereo code read the right-side pan gain from the wrong place),
  and the emulator agrees as far as it can show; a test build follows once it is confirmed on a unit.
- Everything listed for v0.79.

## v0.79 — MOVES (move samples and folders on the +Drive; no mod screen over a stock dialog)

`DN2mod_v0.79_MOVES_OS1.11.syx`
sha256 `10559a825030ec324c0fb9a57a2e57c17f46c66b5480d7c5860cf1f4d94510f2`
Gate: CLEARED TO FLASH, 2026-12-01 (every step, incl. the new dialogs step: no mod screen drawn over a stock question, progress or message box; the sample library's MOVE checks: a sample into a folder, a folder with all inside it into another or to the top, every refusal, six levels deep, one sector written, read back; oksami's interrupt fast-path checks; passes reused only where every input was byte-identical). Source: commit `39837a9` (branch `v079`; on the owner's laptop runner).

v0.78 ONEVOICE, plus:

**Move samples and folders** (owner). The Sample Import page on the patcher site can now move
samples and folders on the +Drive: drag onto a folder or onto the path at the top, or tick and use
**Move to…**. A folder moves with everything inside it, sub-folders too, into another folder or to
the top. The instrument refuses a move that would put a folder inside itself, go deeper than six
levels, or clash with a name already there, and nothing is changed when it refuses. The page shows
these controls only on v0.79 or later (link 8). The computer's own samples now show in their
folders too, opening and closing like Elektron Transfer's.

**No mod screen over a stock dialog** (an idea from w0ts's DN2 Wishes fork). When the Digitone
asks a question, shows progress or a message, the mod's own pages now stay out of the way; before,
only the NAME screen did.

**Lighter interrupt work** (oksami, PR #6). The slide and record locks are found in one scan of a
trig's locks instead of three, and PERFORM and microtuning skip their per-frame work when nothing is
active.

**Smaller things**
- The SMP tag on a sample machine's track box is gone; stock's SYN shows (owner).

**Tests**
1. The regression check (top of this file).
2. Sample Import: move a sample into a folder, then a folder with a sub-folder into another
   folder, then back to the top. Check on the Digitone that the samples are where the page says
   and still load.
3. Try to move a folder into its own sub-folder: refused, nothing changes.
4. SAVE PROJECT AS and a sample LOAD while on a mod page: the stock question and progress boxes
   show clean, nothing of the mod's page drawn over them.
5. PERFORM macros, microtuning and slides/REC locks behave as on v0.78.

**Known issues**
- On a mod page, stock's "KB Octave" pop-up (KEYBOARD, or UP in KEYBOARD mode) is drawn under the
  mod's page, so you don't see it; the octave still changes. Planned for v0.80.
- Stereo samples are only in the TEST builds (v0.76-t4), not here; on voices 9-16 they still play left only (being measured).
- Everything listed for v0.78.

## v0.78 — ONEVOICE (PERC, SLICE and Monomachine tracks start on one voice)

`DN2mod_v0.78_ONEVOICE_OS1.11.syx`
sha256 `637e6e0bda7a2f1b6b0a3e92c24d19acf58534a6ded6f334d9c8c7b5d234fb89`
Gate: CLEARED TO FLASH, 2026-11-30 (every step, incl. the new voices1: a track made PERC, SLICE or a Monomachine machine starts on one voice, a Monomachine track set to more keeps them through MACHINE SEL, and the one-voice rule asked for every type in MACHINE SEL's list; passes reused only where every input was byte-identical). Source: commit `8be0ac8` (branch `voices1`).

v0.77 LIGHTER, plus:

**One voice for PERC, SLICE and Monomachine tracks** (owner: "default all monomachine and PERC
tracks to one voice, then allow the user to increase manually"; "slice should definitely be locked
to one voice"). When a track becomes PERC, SLICE or a Monomachine machine from any other kind of
machine, its VOICES are set to 1 through the Digitone's own VOICE SETUP, so heavy machines no longer
take voices from the rest of the kit by default. You can still raise VOICES on that track by hand.
From one of these kinds to another (say, DYN to STAT) the track keeps the VOICES it has, and a saved
pattern keeps what it was saved with.

**Tests**
1. The regression check (top of this file).
2. An FM track on DYN, then MACHINE SEL to PERC: VOICE SETUP shows 1 voice for that track; the other
   tracks keep theirs.
3. A Monomachine track: VOICES to 3, then MACHINE SEL to another Monomachine machine: still 3.
4. A REPITCH track on DYN, then MACHINE SEL to SLICE: 1 voice.
5. A project saved before v0.78 loads with the VOICES it was saved with.

**Known issues**
- A 1.11 build. Use 1.11 builds.
- Stereo samples are only in the TEST builds (v0.76-t4), not here; on voices 9-16 they still play left only (being measured).
- Everything listed for v0.77.

## v0.77 — LIGHTER (less ColdFire work every audio frame)

`DN2mod_v0.77_LIGHTER_OS1.11.syx`
sha256 `c480c7b8edbf453a11921543b93342315d6f23f4c75bd550e9ac094c264dd887`
Gate: CLEARED TO FLASH, 2026-11-29 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new bootpoison (boot from reset with the mod's RAM full of garbage) and flexlag0 (a FLEX take on PLAY's first step), the coupled thres/flex/flexplay/mute/flexlag, boot from reset, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `6943bff` (branch `pi`).

v0.76 FLOW, plus:

**Less work every audio frame** (oksami: the mod's features cost every frame even when not in
use). v0.77 skips the parts nothing is using:
- the slide smoother when no slide is running;
- MUTE SRC's voice pass when there is no FLEX track in the kit and nothing to fade;
- the sampler's slot pass when no sample machine is playing.
The sample voices are found in one scan a frame instead of several, and MUTE SRC reads the kit once.
Measured in the ColdFire emulator (live recording with 7 keys): the audio interrupt averages
41,288 instructions a frame, from v0.76's 42,347 (stock 1.11: 39,924). The sound is unchanged:
the DSP code is the same as v0.76's.

**Tests**
1. The regression check (top of this file).
2. A busy pattern: FM tracks, a PERC track, two sample tracks, slides on one track, the
   sequencer playing: as v0.76, no gaps, no drift.
3. FLEX: a take with MUTE SRC on, then off; a RECORDER TRK take of a track whose LEVEL you
   change: the take follows LEVEL, as in v0.76.

**Known issues**
- A 1.11 build. The 1.12 test build (v0.73-t1) is pulled; use 1.11 builds for now.
- Stereo samples are only in the TEST builds (v0.76-t2), not here.
- Everything listed for v0.76.

## v0.76-t4 — STEREO (TEST build: stereo on voices 9-16, for real)

`DN2mod_v0.76-t4_STEREO_OS1.11.syx` (on `builds` under `test/v0.76-t4-STEREO/`)
sha256 `8b56717f3689453ef74a018bb066888aa32b84e6eaaf1a742225695d2f6ea229`
Gate: CLEARED TO FLASH, 2026-12-01 (every step, incl. the new check that the stereo code reads each voice's track and fade exactly where the DSP's own mixing loop reads them, on voices 0, 5, 9 and 15 with every voice on a different track; t3 fails that check, t4 passes; passes reused only where every input was byte-identical, run step by step under the two-hour job limit). Source: commit `5324ef6` (branch `stereo-merge`).

**Known issue, found after release (2026-12-01): t4 does not fix voices 9-16.** On the unit a stereo
sample there still plays the left channel only, on the main out and the track outputs; alone on a
high voice it plays the mono mix. The emulator checks below could not show it (in the emulator a
voice above 8 never reaches the track mix). No new stereo test build until the cause is measured on
a unit and reproduced in the emulator.

**A test build.** v0.76-t3 with one fix. Replaces v0.76-t3.

**Fixed since v0.76-t3** (NiKo, Senpai): on voices 9-16 a stereo sample could still go mono, or
play on the wrong track's output, as voices were stolen and reused (UNISON makes that happen fast). The
stereo code looked up which track a voice belongs to, and how far its fade had got, in two DSP
tables that pack two voices (track) and four voices (fade) to a word; t3 stepped through them one
word per voice, so most voices read another voice's entry, and from voice 9 on it read the fade
table as if it were the track table. It now
reads them the way the DSP's own mixing loop does. The emulator's runner had hidden this because
all its voices were on track 1; the new check puts every voice on its own track.

**Tests**
1. NiKo's and Senpai's cases: UNISON on a stereo sample track, and an FM Tone chord on DYN beside
   a stereo sample track, both for a few minutes: the sample stays stereo, each side on its own
   track's output, nothing falls silent.
2. Raise VOICES on the sample track and play enough notes that the sampler uses voices 9-16: still
   stereo, left left and right right.
3. The v0.76-t3, t2 and t1 tests (below).

**Known issues**
- Comb- and Comb+ play a stereo sample's left side on both sides.
- The recorder and FLEX record mono; the waveform shows the left side.
- v0.76 underneath: it doesn't have v0.77's LIGHTER or v0.78's ONEVOICE. Stereo moves onto the
  release line once t4 holds on hardware.
- Everything listed for v0.76.

## v0.76-t3 — STEREO (TEST build: stereo on every voice)

`DN2mod_v0.76-t3_STEREO_OS1.11.syx` (on `builds` under `test/v0.76-t3-STEREO/`)
sha256 `5b7fc1a7de081655100808cd55bafa263eced162528b6031a7182252dee881f7`
Gate: CLEARED TO FLASH, 2026-11-30 (every step, incl. the stereo route on both processors and the SHARC runner's stereo step, now with stereo notes on voices 9 and 15 and every voice's block checked; passes reused only where every input was byte-identical, run step by step under the two-hour job limit). Source: commit `0560ae5` (branch `stereo-merge`).

**A test build.** v0.76-t2 with one fix. Replaced by v0.76-t4.

**Fixed since v0.76-t2** (NiKo): a stereo sample played in stereo on voices 1-8 but went mono
(L only) on voices 9-16, and with an FM chord taking the low voices the sampler could fall silent
until a power cycle. The stereo code found a voice's audio through a table that is per voice only
for the first two voices: on voice 9 it wrote the stereo voice's left side into voice 5's sound and
left its own holding a level instead of sound. It now uses the table the DSP's own pan stage reads.
The SHARC runner's stereo step now plays a stereo note on voices 9 and 15 and checks every voice's
sound after the pan stage against the same run in mono; t2 fails that check, t3 passes.

**Tests**
1. NiKo's cases: an FM Tone chord on DYN (or 14 voices) playing beside a stereo sample track, both
   for a few minutes: the sample stays stereo, nothing falls silent, no power cycle needed.
2. Raise VOICES on the sample track and play enough notes that the sampler uses voices 9-16: still
   stereo, left left and right right.
3. The v0.76-t2 and v0.76-t1 tests (below).

**Known issues**
- Comb- and Comb+ play a stereo sample's left side on both sides.
- The recorder and FLEX record mono; the waveform shows the left side.
- Unverified on hardware: several stereo voices at once, voice stealing (the emulator sounds one voice).
- Everything listed for v0.76.

## v0.76-t2 — STEREO (TEST build: stereo samples stay stereo)

`DN2mod_v0.76-t2_STEREO_OS1.11.syx` (on `builds` under `test/v0.76-t2-STEREO/`)
sha256 `781b7f3351a57c3d0d9b98e626c7b2cf362130d1bc18c9551872487269c5015b`
Gate: CLEARED TO FLASH, 2026-11-29 (every step, incl. the stereo route check on both processors and the SHARC runner's stereo step, now with a note that ends; passes reused only where every input was byte-identical, run step by step under the two-hour job limit). Source: commit `8f68a92` (branch `stereo-merge`).

**A test build.** v0.76-t1 with one fix. Replaces v0.76-t1.

**Fixed since v0.76-t1**: stereo samples played in stereo at first, then in mono after a while
(NiKo). Each stereo note took one of the four stereo slots and never gave it back, so after
four notes every later one played the mono mix. A slot is now freed when its note's sample
ends. The SHARC runner's stereo step checks it: a short stereo note holds its slot while it
plays, the slot is free on every block after it ends, and the voice is silent after.

**Tests**
1. The v0.76-t1 tests, all of them (below).
2. NiKo's case: play a stereo sample on a ONESHOT track many times, well past four notes, then
   for a few minutes in a pattern. It stays stereo (left left, right right) the whole time.
3. Four stereo notes held or ringing at once, then a fifth: the fifth plays the mono mix; once
   one of the four ends, the next note is stereo again.
4. A long stereo sample retriggered before it ends: still stereo after many retriggers.

**Known issues**
- Comb- and Comb+ play a stereo sample's left side on both sides.
- The recorder and FLEX record mono.
- Unverified on hardware: several stereo voices at once, voice stealing (the emulator sounds one voice).
- Everything listed for v0.76.

## v0.76-t1 — STEREO (TEST build: true stereo samples)

`DN2mod_v0.76-t1_STEREO_OS1.11.syx` (on `builds` under `test/v0.76-t1-STEREO/`)
sha256 `532b451d5981ed383fe272afb16da78ee4d221b58eeed38ca6ad43ab69ff8dd5`
Gate: CLEARED TO FLASH, 2026-11-28 (every step, incl. the new stereo route check on both processors and the SHARC runner's stereo step; passes reused only where every input was byte-identical, run step by step under the two-hour job limit). Source: commit `61751a0` (branch `stereo-merge`).

**A test build.** v0.76 FLOW with stereo samples added, nothing else changed. The second try at
stereo: v0.54-t1 was pulled after testers' reports (a silent stereo track, a click on every
retrigger, other tracks dropping out, silence after a power cycle).

**What it adds**
- A stereo file imported with **keep stereo** ticked in the web tool (it shows **ST** in the
  browser) plays in true stereo on the sample machines: L and R each through the voice's filter,
  overdrive, envelopes and amp with the same settings, out to their own sides.
- Up to four stereo voices at once; a fifth plays its mono mix (L + R) / 2.
- PREVIEW plays a stereo sample in stereo; SLICE finds the slices of a stereo sample.

**Fixed since v0.54-t1**: a stereo track sent a gain level, not its sound, to the main outputs and
the FX sends. Each side now reaches the main outputs and the sends as it reaches the track
outputs. The gate's new step `stroute` checks it on both processors: a stereo note's L side is
bit-exact the same note played from a mono file of its L channel, its R side the one from its R
channel (within rounding, 4.9e-7), at the track outputs and at the buffer the main bus and the
sends read (2.6e-7). v0.54-t1 fails that check.

**Tests**
1. In the web tool tick **keep stereo**, import a stereo file whose sides clearly differ (a
   hard-panned loop, a tone in one side only). The browser shows **ST**.
2. Play it on a ONESHOT track on headphones: left comes out left, right comes out right.
3. An FM Tone track playing beside it the whole time: sounds on every trig, nothing drops out.
4. Retrigger the stereo sample quickly, then chords of two, three, four notes: no clicks, no side
   silent, no other track dropping out. **The emulator cannot check this: it hears only the first
   voice after power-on.**
5. A fifth stereo voice: plays the mono mix, nothing drops.
6. Save the project, power cycle, play again: everything sounds, the other tracks too.
7. PREVIEW a stereo sample in the browser; SLICE it (16 slices).
8. The FX sends (chorus, delay, reverb) on the stereo track: both sides go in.
9. The regression check (top of this file).

**Known issues**
- Comb- and Comb+ play a stereo sample's left side on both sides.
- The recorder and FLEX record mono.
- Unverified on hardware: several stereo voices at once, retriggers, the fifth voice, voice
  stealing (the emulator sounds one voice).
- Everything listed for v0.76.

## v0.76 — FLOW (FLEX takes on their step, PERFORM macros that glide)

`DN2mod_v0.76_FLOW_OS1.11.syx`
sha256 `7e8ba30828cab8634b4d140f69c8219b3dc5e4b63a2d1fffdd6c3f0791fb1daf`
Gate: CLEARED TO FLASH, 2026-11-26 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps, the coupled thres/flex/flexplay/mute and the new flexlag (a take's playback on its step), boot from reset, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `26c6653` (branch `pi`).

v0.75 PILEVEL, plus:

**FLEX takes start on their step** (spknfx, NiKo; measured by Dubmaster: 41 ms late at 60 BPM,
25 at 90, 18 at 120, put right by microtime -4/24). That is one sequencer tick, a sixth of a
step. When the pattern reaches a step while it plays, the step's notes go out about a tick after
the step changes; the recorder trig started its take at the change, so the take held a tick of
what came before the notes, and played back that much late. A recorder trig now starts its take
one tick after the step changes, less 2 ms (what the field numbers leave over). On PLAY's own
first step the notes go out at once, and so does the take. Measured in the coupled emulator
(`emu_coupled_flexlag.py`, now the gate's `flexlag` step): the take played back 80 samples
(1.7 ms) from its step; v0.75 on the same check, 1,456 samples (30 ms at 81 BPM).

**PERFORM macros glide** (D4: a macro moved its targets in steps, with a zipper). A macro's
offset is now kept in the parameter's fine units (1/256 of a step) and moves an eighth of the
way there each frame, so a turn is smooth. The filter cutoff is on every track's destination
list as FREQ.

**Tests**
1. FLEX: a recorder trig and a playback trig on the same step (not step 1), the pattern playing:
   the take plays in time with its source, no flam. At 60, 90 and 120 BPM.
2. The same with the recorder trig on step 1, started with PLAY: in time as well.
3. Trigs you had set to microtime -4/24: back to 0, in time.
4. PERFORM: a macro on FREQ of a synth track, turned slowly and quickly: smooth, no zipper.
5. A macro on several targets, PERF MUTE on and off: as in v0.75.
6. The regression check (top of this file).

**Known issues**
- A 1.11 build. The 1.12 test build (v0.73-t1) is pulled; use 1.11 builds for now.
- The 2 ms left off the tick comes from Dubmaster's measurements, not the emulator.
- Everything listed for v0.72.

## v0.75 — PILEVEL (lighter P-I machines, FLEX takes follow the track's LEVEL)

`DN2mod_v0.75_PILEVEL_OS1.11.syx`
sha256 `a771dff99acc4a524380eab5f99a10f884e44f94d86d4020c6f94b2867af143e`
Gate: CLEARED TO FLASH, 2026-11-25 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps, the coupled thres/flex/flexplay/mute, boot from reset, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, flexlevel with the new LEVEL checks). Source: commit `5cb6263` (branch `pi`).

v0.74 LIVEREC, plus:

**The Machinedrum's P-I machines are lighter on the DSP.** Their per-block working memory
is now in the DSP's fast internal memory (L1), as the Monomachine voices' has been since
v0.43. Same sound: the reference cases are bit-identical. Cost per voice: PI-SD -47 %,
PI-RS -47 %, PI-CC -36 %, PI-RC -36 %, PI-HH -37 %, PI-BD -25 %, PI-MT -23 %; PI-ML and
PI-MA unchanged. More P-I voices fit before the DSP guard drops one (`docs/dsp-cost.md`).

**A FLEX take of a track follows the track's LEVEL** (NiKo: FLEX recorded the track before its
LEVEL). Stock applies LEVEL after the track's buffer, as (LEVEL/100)² with 100 at unity, so a
take was recorded at LEVEL 100 whatever the knob said. Now the take is scaled the same way:
LEVEL 100 records as before (unity at GAIN 0), LEVEL 20 records 0.04 of it (-28 dB), LEVEL 127
1.61 (+4 dB). MAIN and IN takes are unchanged (the main mix already includes the levels). The
RECORDER (FUNC + VOICE) is unchanged.

**Tests**
1. A track at LEVEL 100, a FLEX take of it, GAIN 0: the take plays at the track's level, as in
   v0.74.
2. The same track at LEVEL 40: the take is as quiet as the track sounds.
3. LEVEL 127: the take matches the louder track.
4. A FLEX take of MAIN: as in v0.74.
5. A kit with several P-I tracks (PI-SD, PI-RS, PI-HH) playing chords or fast rolls: more voices
   before any drop out than in v0.74; each machine sounds as before.
6. The regression check (top of this file).

**Known issues**
- A 1.11 build. The 1.12 test build (v0.73-t1) is pulled; use 1.11 builds for now.
- FLEX takes start a little late, about 1/6 of a step (Dubmaster: 41 ms at 60 BPM, 18 ms at
  120). Being fixed; until then, microtime -4/24 on the FLEX playback trig.
- Everything listed for v0.72.

## v0.74 — LIVEREC (live recording without lag)

`DN2mod_v0.74_LIVEREC_OS1.11.syx`
sha256 `7f7ef0ca8d5880b608c00ddb8613550607339c93d5fbed496e45aecb746df641`
Gate: CLEARED TO FLASH, 2026-11-25 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps, the coupled thres/flex/flexplay/mute, boot from reset, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `afe2bec` (branch `livelag`; the fix is `8a00762`).

v0.72 LIGHTER, plus:

**Live recording no longer drags the sequencer** (oksami: REC + PLAY, with or without the
sequencer running, 6-7 trig keys at once). Live recording clears the step's slide locks for
each key it records (`sl_clear`, `csrc/slides/slide.c`). Since v0.40 that took three passes
over the 80 lock records, one per lock, about 3,400 instructions a key. It is now one pass that
checks the track's tag byte first, with the same result: each of our records on the track loses
the step's lock, and a record left with none is freed. On the same live-recording run, the
ColdFire's busy instructions: stock 807k, v0.72 1.11M, v0.74 842k.

**Tests**
1. REC + PLAY with the sequencer stopped, entering notes step by step with 6-7 keys at once:
   it keeps up.
2. Live recording with the sequencer running, chords of 4-7 notes: no lag.
3. Slides on a track, then a live recording over some of its steps: the recorded steps lose
   their slide as before, the others keep theirs.
4. The regression check (top of this file).

**Known issues**
- A 1.11 build. Outbox 8 users: the 1.12 build is still v0.73-t1 (TEST).
- Everything listed for v0.72.

## v0.73-t1 — OS112 (TEST build: the mod on OS 1.12, for Outbox 8)

**Pulled 2026-11-25**: on one unit it crashed during the start-up animation (`EXCEPTION ... V0B ... P46708000`: the animation's code was not in RAM). Recovery: hold FUNC at power-on, OS UPGRADE, send stock 1.12. Not to be flashed.

`DN2mod_v0.73-t1_OS112_OS1.12.syx` (on `builds` under `test/v0.73-t1-OS112/`)
sha256 `487111672c0dffcc59e544a3992269e62e8412d44431c170ce4a28eea8b5d235`
Gate: CLEARED TO FLASH, 2026-11-25, on stock **OS 1.12** (`DN2_OS=1.12`: every step, incl. the ColdFire emulator steps on new 1.12 snapshots, the coupled thres/flex/flexplay/mute, boot from reset, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `6494874` (branch `os112`).

**A test build.** v0.72 LIGHTER, nothing removed, on Elektron's OS 1.12 instead of 1.11. 1.12
routes the main outputs through Outbox 8 and adds [FUNC] + [UP]/[DOWN] in its channel menus.

**How** (`docs/os112-port.md`): only the main ColdFire program differs between 1.11 and 1.12
(+4,096 bytes, about 25 functions moved); bootstrap, updater, the DSP program and the Outbox 8's
firmware are byte for byte the same. The mod is built on 1.11 as always, then the built image is
moved onto 1.12 (`scripts/port112.py`): every edit to its 1.12 place, every address operand,
pointer and RAM address translated on evidence from stock's own references, every call checked to
reach the same code; any constant derived from a moved address is refused. The patcher does the
same move in the browser from both stock files and checks the result byte for byte.

The gate on 1.12 found and fixed, before this build: a hook sharing its last byte with stock's
(the porter), a constant GCC folded from two addresses (DIRECT JUMP's per-track jump repeated a
step), and, in the gate's own harnesses, addresses read back as 1.11's.

**Tests**
1. Outbox 8: the main outputs through it (1.12's routing), a kit with mod machines (PERC, MD/MM,
   sample tracks): comes out where routed.
2. Per-track Outbox outputs with mod machines on them: each on its own output, at the right level.
3. [FUNC] + [UP]/[DOWN] in Outbox 8's channel menus.
4. A v0.72 project loads and plays as before: MACHINE SEL, the sample pages, FLEX recording,
   PERFORM, the arp in key, DIRECT JUMP.
5. The regression check (top of this file).

**Known issues**
- First build on 1.12; untested on hardware. Back up the +Drive and projects first.
- The emulator has no Outbox 8: the routing itself is Elektron's, tested by them on stock 1.12.
- Everything listed for v0.72.

## v0.72 — LIGHTER (the Machinedrum/Monomachine engines, part one)

`DN2mod_v0.72_LIGHTER_OS1.11.syx`
sha256 `456b9fc9ba1b45d642d853f0d9a90912c63090097892cd90514440c843f69f69`
Gate: CLEARED TO FLASH, 2026-11-23 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. guardrail and inkey, the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, stress with the guardrail's limits). Source: commit `aa1df0e` (branch `engine`).

Everything in v0.71, plus:

**Lighter machines** (the owner, 2026-11-23: "the md/mm rewrite first ... as to not sacrifice
the sound and behavior we want to retain"; `docs/engine-rewrite.md`). The machines spent much of
their DSP time reproducing the 56300's exact 24 x 24-bit products, about 30 instructions each.
Where that made no audible difference they now use one float multiply and the SHARC's
`FIX ... BY` (a new DSL instruction):
- EFM (`xround`): EFM-CY 26 % lighter, EFM-CB 12 %, the other EFM machines 7-9 %. `xfloor` (the
  phase increments) stays exact, so every EFM pitch is still the Machinedrum's to the LSB.
- TRX (`wmul`): TRX-S2 16 % lighter, TRX-CB, MA, CY, CH, OH 3-7 %; P-I's RC, CC, HH 2 %. TRX-CP
  keeps its exact copy.
- VO-6: its accumulators keep float32's precision instead of the 56300's 24-bit truncation, 14 %
  fewer instructions. Its guardrail weight is 41,000 (measured 39,404; four tracks at that weight
  lost a voice in the stress test), so a kit still takes three VO-6 tracks.

Each change is one constant (`efm.EXACT`, `trx2.WMUL_EXACT`, `vo6.FLOOR_EXACT`); `True` puts the
original arithmetic back bit for bit. The model and the DSP stay one program: the SHARC runner
holds the DSP to the model bit for bit.

**How the sound is held**: every Machinedrum machine against the Machinedrum's own output at 60 dB
SNR, except the ones that decorrelate through feedback or resonance (EFM-CB, HH, CY; P-I RC, CC,
HH; the float TRX machines since v0.51), held by level (1 dB) and every octave band (3 dB), with a
negative control (EFM-CY 2 dB down is refused). VO-6 by level and spectrum likewise.

**Tests**
1. Machinedrum and Monomachine sounds from a v0.71 project: the same character (EFM cymbals and cowbell, TRX-S2, VO-6 above all).
2. A busy kit of EFM and TRX machines: no dropped notes; the load meter lower than on v0.71.
3. Three VO-6 tracks allowed, a fourth refused with DSP LIMIT.
4. The regression check (top of this file).

**Known issues**
- The P-I drums (BD, SD, MT, ML, MA, RS) aren't lighter yet: their delay lines need a new memory layout.
- Everything listed for v0.71.

## v0.71 — LEVELS (FLEX take levels)

`DN2mod_v0.71_LEVELS_OS1.11.syx`
sha256 `af1a0e5a32aa34b3307c24e3388630b9ff36368dda470a5e5e2a44d098840099`
Gate: CLEARED TO FLASH, 2026-11-23 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps, the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, flexlevel at the new gains). Source: commit `da3759c` (branch `levels`).

Everything in v0.70, plus:

**FLEX take levels** (the owner, 2026-11-22: v0.68's change was wrong; NiKo's numbers instead).
NiKo measured on v0.67 (both gains +12 dB): a slate tone at -24 dBFS peak, recorded over USB
into Ableton, needed GAIN -8 on a MAIN take and GAIN -6 on a track take to peak at -24 too. v0.68
raised both to +24 instead. Now:
- a track's take: +6 dB (`TRK_HW_DB`, 12 - 6), applied when the take is made;
- a MAIN or IN take: +4 dB (`MAIN_PLAY_DB`, 12 - 8), applied when the marked take plays.

MAIN and IN takes recorded on v0.68..v0.70 play at the new level by themselves. A track's take
recorded on v0.68..v0.70 stays 18 dB hot: record it again, or set its GAIN to -18.

**Tests**
1. A source at -24 dBFS peak, recorded with FLEX REC from a track at GAIN 0: the take peaks at about -24 dBFS.
2. The same from MAIN: about -24 dBFS.
3. A MAIN take made on v0.70: now plays 20 dB quieter than it did.
4. The regression check (top of this file).

**Known issues**
- A track's takes from v0.68..v0.70 are 18 dB hot (see above).
- Everything listed for v0.70.

## v0.70 — INKEY (arp scale lock, in-key transpose, a PERFORM fix)

`DN2mod_v0.70_INKEY_OS1.11.syx`
sha256 `3038228d1ae5fae5e4e7eb4d10d0ae0eb574fac6311e83adf5ee55eeb4ec19fe`
Gate: CLEARED TO FLASH, 2026-11-22 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new inkey and performrec's voice fact, the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `4686c45` (branch `inkey`). Notes: `docs/inkey.md`.

Everything in v0.69, plus:

**Arp scale lock and in-key transpose** (asked for by edtide on Discord; calliomilope pointed to
upstream). Both are **w-winter's** mods from upstream (angellinares/dn2_firmware_explore,
AGPL-3.0, pull requests #212, #214, #278), applied byte for byte through `src/dnfw/mods/inkey.py`
as midiarp is: every guard and stock site checked first (none is one of ours), 25 edits, two CODE
chunks at 0x467A8000 and 0x467B8000.
- **ARP OFS IN SCALE** (SETTINGS > PERSONALIZE, off by default): each arp step's offset counts
  degrees of the track's KB SETUP scale from its root (C major: E + 2 = G; stock F#). Offset 0
  plays the held note; a note off the scale moves to the nearest scale note first. [UP] on an
  active step in the ARPEGGIATOR menu marks it to move in semitones. SCALE CHROMATIC and MODE
  CHORD MEMORY stay stock.
- **Degree transpose**: [KEYBOARD] + [FUNC] + [+]/[-] (or [KEYBOARD] + [TRK] + [+]/[-]) moves
  the active track -7..+7 degrees, one a press; blinks while held, takes effect on release,
  shown as "+2'" in the track box; kept per track in each pattern; MIDI tracks too.

**PERFORM fix** (Dubmaster, on v0.69: destinations "end up on wrong track or doing nothing",
"working on some trigs"). The modulated mirror's blocks are VOICES, and a track's notes play on
any free voice; v0.69 wrote block t for track t. Now each target moves every voice the voice ->
track table (0x80005308) gives its track, and puts a voice's cell back when it leaves.

**Gate:** `inkey`: the playing pattern C IONIAN, E4 held. The arp with the ISR at its real rate:
ARP OFS IN SCALE on, every step's note is the held one moved its offset in degrees (E4 + 2 =
G4); off, stock's semitones (F#4). A track's degrees: +2 plays G4, 0 plays E4, +2 on CHROMATIC
plays F#4. `performrec` fact 10: track 3 on voice 6 and track 8 on voice 3: track 3's macro
moves voice 6 only; voice 6 leaving is put back; voice 4 taking track 3 is moved. The [+]/[-]
keys and the menu's marks are not driven in the emulator ([+] does not reach the transpose
handler here, stock's neither); upstream's hardware reports cover them.

**Tests**
1. ARP OFS IN SCALE on, a scale in KB SETUP, an arp with offsets: notes stay in key; off: as before.
2. [UP] on an active step in the ARPEGGIATOR menu: a plus in the graph, that step in semitones.
3. [KEYBOARD] + [FUNC] + [+] twice: two degrees up, "+2'" in the track box; save, reload: kept.
4. The same on a MIDI track.
5. PERFORM: a macro on two tracks while a pattern plays: every trig of both moves, nothing else does.
6. The regression check (top of this file).

**Known issues**
- A pattern with degrees, saved on stock firmware, loses its degrees.
- Turning a macro isn't recorded into patterns yet; ERASE PROJECT doesn't clear macros or tunings.
- Everything listed for v0.69.

## v0.69 — PERFORM (performance macros, the DSP limit)

`DN2mod_v0.69_PERFORM_OS1.11.syx`
sha256 `bfbd62a33d3e20731eb6874761270da0c45f17d4c050374b07904a83d6ee7f2e`
Gate: CLEARED TO FLASH, 2026-11-21 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new perform, performrec and guardrail, the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, the stress part with the guardrail's kits). Source: commit `55e1e97` (branch `perform`). Notes: `docs/perform.md`, `docs/guardrail.md`.

Everything in v0.68, plus:

**PERFORM** (the owner, after the Analog Four MKII's PERFORMANCE mode, its manual §9.3). [MOD] +
[FX] opens it: eight macros, A–H, one per knob, each moving up to five targets (a track and one
of its machine's modulatable parameters, each with a depth of −64..+63). A macro is an
**offset**: it is added to the modulated value (the sound's own setting with its LFOs and
p-locks), never written over it, and at 0 the parameter is exactly its own again. Push a knob
(or YES) for MODULATION SETUP: A–E the five depths, F the column's track, G its parameter, H the
value, push H for BIPOLAR (−64..+63), YES renames (8 characters), FUNC + NO clears the macro.
FUNC + YES on the PERFORM page is PERF MUTE. FUNC + push resets a macro to 0. Saved per project
in the +Drive's mod sectors (0x6E0500, two copies, a check word). [MOD] + [FX] again, NO, or a
page key closes it; the [TRIG] keys and the keyboard play as usual while it is open.

**DSP limit** (the guardrail, tester _aLinG_'s suggestion). Each mod machine weighs what its
voices cost as the frame guard sees them (the SHARC runner's memory clock; a Monomachine/FM+
track two voices; PERC at P-I, its heaviest family). MACHINE SEL refuses a machine that would
take the kit's total past 320,000 cycles, the most our voices can take with none left out, and
shows DSP LIMIT for two seconds; the track keeps its machine. Stock machines weigh nothing and a
lighter machine is always allowed. Roughly: three VO-6 tracks, two DENS, seven PERC, eleven
sample tracks.

**Gate:** `perform` (UI: the combo, the macro page, MODULATION SETUP, renaming, PERF MUTE) and
`performrec` (the offsets on the modulated mirror, put back at 0 and when muted or removed; each
project's macros saved and loaded, a bad copy ignored). `guardrail`: three VO-6 tracks, a fourth
refused with its message, the commit refused with the machine unchanged, a stock machine
allowed. SHARC `stress`: three VO-6 tracks, seven P-I tracks and eleven ONESHOTs (the limit's
kits) play every block with no voice left out; sixteen VO-6 voices do leave voices out. The
`machines` step sets the other tracks to FM TONE before its picks (its power-on kit, a mod
machine on all sixteen tracks, is past the limit).

**Tests**
1. [MOD] + [FX] opens PERFORM, again closes it; NO and the other page keys close it too.
2. A macro with two targets on two tracks: turn it, both move; back to 0, both are their own again.
3. BIPOLAR, and a negative depth: the parameter moves the other way.
4. PERF MUTE: the macros drop out and come back.
5. Rename a macro, SAVE PROJECT, power-cycle, reload: the macros as left. A second project keeps its own.
6. Three VO-6 tracks, then a fourth: DSP LIMIT, the fourth keeps its machine; a stock or lighter machine is allowed.
7. A kit inside the limit: any notes dropped? (FUNC on a PERC or Monomachine page shows the load.)
8. The regression check (top of this file).

**Known issues**
- Turning a macro isn't recorded into patterns yet.
- ERASE PROJECT doesn't clear the macros (nor the microtuning).
- The limit counts every track as sounding, so it can refuse a kit whose tracks rarely play together.
- Everything listed for v0.68.

## v0.68 — ICONS (machine icons in MACHINE SEL, FLEX takes louder)

`DN2mod_v0.68_ICONS_OS1.11.syx`
sha256 `b77f88fe778dc467250bcabc8681f10c73af8be6b2d4987fe2e40d2bae6eb29a`
Gate: CLEARED TO FLASH, 2026-11-21 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, the machines step's new MACHINE SEL pane checks, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, incl. flexlevel and mainmark at the new levels). Source: commit `ae48c14` (branch `icons`). Art: `src/dnfw/msicons.py`.

Everything in v0.67, plus:

**MACHINE SEL icons** (the owner, with his own icon sheets). In MACHINE SEL's SRC column the left
pane shows the machine under the cursor: its icon in place of stock's wave and its name in place of
SYN. PERC, WAVE (DPRO WAVE), DDRW, DENS, VO-6, STAT, PAR, DYN (the FM+ machines), SID, DT2 (the six
sample machines) and FLEX. The stock machines and MIDI keep the wave and SYN; the FLTR column is
stock's. Two stock instructions changed (the pane's bitmap call and its "SYN"), nothing else.

**FLEX takes 12 dB louder** (the owner, on v0.67 at pattern volume 100, compressor off: both needed
+12 more). A take of a track is made 24 dB over v0.50's unity (`TRK_HW_DB` 24, as v0.63), and a take
of MAIN or IN plays 24 dB up (`MAIN_PLAY_DB` 24). GAIN still -24..+38 dB.

**Gate:** the `machines` step checks MACHINE SEL's pane on every row: a stock machine keeps stock's
wave and SYN; a mod machine's icon exactly as `dnfw.msicons` draws it; each label its own, none of
them SYN. `drivenav`: the action menu's held DOWN gets four frames to land before the test's clock
moves on (the same facts, a harness margin). `flexlevel` and `mainmark` follow the two constants.

**Tests**
1. FUNC + SRC, scroll the whole list: each mod machine shows its icon and name, the stock ones the wave and SYN.
2. LEFT / RIGHT to the FLTR column and back: as before.
3. FLEX a single track at GAIN 0: the take at about its source's level.
4. FLEX REC from MAIN, then from IN: the same.
5. A loud source track at GAIN 0: does its take clip? (a track's take gets its gain when recorded)
6. The regression check (top of this file).

**Known issues**
- The four-letter names sit close to the < > arrows.
- A MAIN or IN take saved as a sample plays 24 dB quieter than it did live.
- Everything listed for v0.67.

## v0.67 — MIDIARP (the arpeggiator on MIDI tracks)

`DN2mod_v0.67_MIDIARP_OS1.11.syx`
sha256 `0ab36b2afebebc113bd512f5e671beeecf06de8e929512889d1526f680323ab6`
Gate: CLEARED TO FLASH, 2026-11-21 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute and the new `midiarp`, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `6302a70` (branch `midiarp`). Docs: `docs/midiarp.md`.

Everything in v0.66, plus:

**The arpeggiator on MIDI tracks** (the owner: "just arp on midi tracks"). This is the `midiarp`
mod from the upstream project this firmware is built on, Angel Linares's dn2_firmware_explore: his
work, tested on his unit on 2026-09-17 (DNX captures: offsets, velocity, SPD, RNG, N.LEN within a
millisecond, no stuck notes). It is now part of the DN2 mk2 build.
- The ARPEGGIATOR menu opens on a MIDI track.
- With the arp on, a MIDI track's notes (sequencer trigs and keys) go through the arp, and each arp
  step is sent as a MIDI note on the track's channel, its length N.LEN (INF is sent as the longest
  finite length).
- Arp off on a MIDI track, and every synth track: stock.

**Gate:** `midiarp` (new; ColdFire emulator, three runs with KEYBOARD on, a key down and up): a MIDI
track with the arp on takes the key gate to the voice starter, never the MIDI sender, reaches the
MIDI-record hook, and the engine's voice trigger is never called for it; negative controls: the arp
off sends through the MIDI sender as stock, and a synth track starts a voice as stock.

**Tests**
1. A MIDI track to an external synth, arp on, hold a key: the synth plays the arp.
2. The same from sequencer trigs.
3. SPD, RNG, the offsets and N.LEN: the notes follow.
4. Stop mid-arp, and turn the arp off mid-note: no stuck notes.
5. Arp off: the MIDI track sends as before.
6. The MIDI track with the arp on is silent on the DN2's own outs.
7. HOLD (v0.64) on a MIDI track with the arp on.
8. The regression check (top of this file).

**Known issues**
- Not yet tested on our own unit; upstream's tests were on his. The MIDI task's sending is not run by
  the emulator.
- HOLD with the arp on a MIDI track is untested.
- Everything listed for v0.66.

## v0.66 — NXT (slides to the next trig, FM+ DYN jumps, FLEX MAIN and IN levels)

`DN2mod_v0.66_NXT_OS1.11.syx`
sha256 `a22a87943318f1cfbe2f3e2fa0eb10f799e2edbfb6304fe6a891c9fbec61f7e1`
Gate: CLEARED TO FLASH, 2026-11-20 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, incl. the new mainmark part). Source: commit `7471bd9` (branch `slidesnext`). Docs: `docs/slides.md` (v0.66 section), `docs/mnm.md`, `docs/flex-design.md`.

Everything in v0.65, plus:

**Slides last until the next trig** (the owner, after a Discord thread quoting the Analog Keys
manual: "the slide is completed when the next trig is reached").
- SLEN's first choice is **NXT**, and it is the value with no SLEN lock: the slide lasts from its
  trig to the track's next trig, a note trig or a lock (trigless) trig alike, counted round the
  track's length. No other trig on the track: the whole length.
- The fixed lengths (1/8 .. 64) are still there after NXT; a SLEN you set before plays as it did.
- **Changed:** a slide trig with no SLEN lock used to last 1 step; it now lasts until the next trig.
- Chained trigless trigs each slide to the next one.
- Micro timing and trig conditions are not counted (a trig that will not play still ends the slide).
- A project with an explicit NXT lock, opened on older firmware, plays it as 1 step.

**FM+ DYN: FUNC + turn jumps 1FRQ and 2FRQ to whole ratios** (the owner). A plain turn stays
continuous, as on the Monomachine. 1FRQ: 0, 1, 2. 2FRQ: 0, 1, 2, 3, 4 (2 shows as 2.02, the nearest
the knob's 128 steps reach; 3 lands on 3.00).

**FLEX takes of MAIN and IN at a usable level** (the owner and Error Kit). A FLEX take of MAIN or
IN played far too quiet, and raising GAIN to make up for it clipped the take, because GAIN is
applied before the recorder's 16-bit limit.
- Such a take is now recorded as it comes in, marked, and any voice playing it adds **12 dB**
  (FLEX, and any sample machine on SAMP B1..B8, STRETCH included). Nothing clips.
- Takes of a single track are unchanged (v0.65's level).
- 12 dB is one constant (`MAIN_PLAY_DB`); if MAIN is still short on the unit it can be raised.

**Gate:**
- `slides` (`emu_slides.py` part 10, run last so the checks before it run as on v0.65): NXT with
  trigs on 4 and 7 (3 steps), round the length (4 -> 0: 12 of 16), no other trig (16), the next
  step (1), a 64-step pattern (36), an explicit SLEN still wins, an explicit NXT lock, a per-track
  length (8), each exact per frame against the model; stock's own track objects hand the step
  flags at pattern + 1701 x track for all 16 tracks; the knob's NXT first.
- `functurn`: seven FM+ DYN FUNC cases (both ways, the end of the knob) and a plain turn.
- SHARC runner part `mainmark` (new): MAIN and IN FLEX takes marked, their frames the source's,
  each playing x 3.981 (+12 dB) its unmarked self within 0.1 % on ONESHOT and STRETCH; negative
  controls: a track take and a plain RECORDER take of MAIN unmarked and unchanged.

**Tests**
1. A trig with SLIDE and a p-lock, no SLEN set, the next trig 4 steps on: the slide lasts 4 steps.
2. Move the next trig: the slide's length follows it.
3. A slide on the last trig of a track: it slides round to the first trig.
4. SLEN set to 1 step on a slide trig: 1 step, as before.
5. Hold a trig on TRIG page 2 and turn F from no lock: NXT, then 1/8, 1/4 ...
6. FM+ DYN: FUNC + turn 1FRQ and 2FRQ: whole ratios; a plain turn: continuous.
7. FLEX REC from MAIN, GAIN 0: the take plays at about the main mix's level, without clipping.
8. The same from IN.
9. FLEX REC from a track: as on v0.65.
10. The regression check (top of this file).

**Known issues**
- A MAIN or IN FLEX take saved as a sample plays 12 dB quieter than it did live (the mark is not
  saved with it).
- MAIN may still be short of the source on the unit (the owner heard close to +24); to be checked.
- Existing patterns whose slide trigs had no SLEN lock now slide to the next trig instead of 1 step.
- Everything listed for v0.65 except the FLEX MAIN and IN level.

## v0.65 — BANKS (four PROJECT RAM banks, A–D)

`DN2mod_v0.65_BANKS_OS1.11.syx`
sha256 `bec1e2f995d9d34fd159073ed5626320e5803e7f1ef22cc18e3113badf992dd3`
Gate: CLEARED TO FLASH, 2026-11-20 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, the new `depack` and `banks` steps, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `3f33d64` (branch `banks`). Docs: `docs/banks.md`, `docs/packer.md`.

Everything in v0.64, plus:

**Four banks of project RAM.** The sample list now runs A001–A127, B001–B127, C001–C127,
D001–D127 (508 slots), then the FLEX buffers, as the DT2's list runs through its banks.
- Turn SAMP (or UP / DOWN in the list) past A127 and it goes on to B001. **FUNC + UP / DOWN**
  in the list jumps a whole bank.
- SAMP's box on the SRC page and the list's header show the bank letter.
- **LOAD TO PROJECT** fills the first empty slot of the bank your track's SAMP is in, then the
  banks after it.
- The +Drive browser's PROJECT RAM shows every bank's samples (marked >B004 etc.).
- p-locks, sounds, kits and presets keep the bank (it is stored in SAMP's value itself).
- Each project keeps its own banks, as it keeps bank A.
- Banks are slots, not more memory: the pool is still 400 MB, shared by all four banks.
- Every existing project, sound and p-lock is bank A and plays exactly as before.

**FLEX takes of a single track at unity.** v0.63 lifted a FLEX take of one track by 24 dB, which
was 12 dB too much (thanks NiKo for measuring it: on v0.63 a take matched its source at GAIN -12).
It is now 12 dB, so GAIN 0 plays a take at the level of its source. If you set FLEX tracks to
GAIN -12 on v0.63/v0.64, set them back to 0.

**More room in the firmware.** The build now packs the firmware optimally (the same format,
the same limits as Elektron's own files): about 87 KB smaller, so new features fit again
(v0.64 had 291 bytes left; this build, with banks in, has about 82 KB).

**Gate:**
- `depack` (new): the instrument's own decompressor (the bootstrap's, run in the emulator)
  unpacks every repacked section to exactly the bytes we packed; a stream with one byte
  flipped does not.
- `banks` (new, ColdFire emulator): bank B's page loads with the pool and plays by the DSP's
  own rule while A's slot of the same number does not; the list's rows run A127 > B001; an
  edit and a LOAD TO PROJECT into bank B reach the +Drive, the DSP and the image's header; a
  power cycle keeps them; after the LFOs SAMP keeps its bank. Controls: a wrong header word
  (bank B comes up empty), an old recording where the banks' pages go (banks off, nothing
  written there).
- SHARC runner and the DSP model: a bank slot plays its own entry and slice table; bank A
  unchanged; a page without its magic is silent (`test_banks.py`).

**Tests**
1. Turn SAMP up past 127: the list goes on to B001, the header shows B.
2. FUNC + DOWN in the list: one bank on; FUNC + UP: one back.
3. With a track on a B slot, +DRIVE > LOAD TO PROJECT: the sample lands in bank B.
4. Hold a trig, turn SAMP to a C slot: the p-locked trig plays the C sample; the others the track's.
5. Save the project, load another, load it back: its banks B..D are as they were.
6. FLEX a single track at GAIN 0: the take plays at the source's level.
7. An LFO on SAMP: it moves through slots, never into another bank.
8. An old project: everything in bank A, as before.
9. The regression check (top of this file).

**Known issues**
- The recorder records into bank A only (as before).
- A MIDI CC on SAMP picks a slot in the bank SAMP is already in (127 slots per bank).
- The host tool (dn2samples / the web import tool) sends into bank A only; banks B..D are
  filled from the +Drive on the instrument.
- If you kept more than about 31 MB of recordings on v0.64, banks B..D stay off until the
  recording at the end of that area is deleted (it lies where the banks' pages go).
- Everything listed for v0.64, except the FLEX level (fixed here).

## v0.64 — HOLD (PTN + KEYBOARD holds the keyboard's notes)

`DN2mod_v0.64_HOLD_OS1.11.syx`
sha256 `b155e97db50a6e35a6871849beac3b67085a61073b9adead91bf42733acf52bf`
Gate: CLEARED TO FLASH, 2026-11-20 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new kbhold and the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `1541dab` (branch `holdv64`). Docs: `docs/kbhold.md`.

Everything in v0.63, plus:

**KEYBOARD HOLD.** Hold **PTN** and press **KEYBOARD** to turn HOLD on; again to turn it off.
The screen says KB HOLD ON / KB HOLD OFF while PTN is held.
- HOLD works like a sustain pedal held down on every track: notes keep sounding after you let
  go of the key, or after a MIDI note-off arrives.
- Notes you are **already holding** when HOLD comes on are latched as you let go of them.
- Notes played while HOLD is on are added to the held ones.
- Works with [TRIG] keys in KEYBOARD mode, MIDI in, chords, microtuning and the arpeggiator
  (the arp keeps running on the latched keys).
- HOLD off releases every held note. HOLD starts off after a power cycle.
- PTN alone, KEYBOARD alone, PTN + [TRIG], PTN + YES / NO and DIRECT JUMP work as before.

**Start-up animation at half the frame rate.** Every other frame of s!Rwa²'s animation, each
shown twice as long: the same length and the same last frame. This made room for HOLD (the
firmware image was full).

**Gate:** `kbhold` (new, ColdFire emulator): PTN + KEYBOARD turns sustain on for all 16 tracks
and off again, with the message on the PTN screen and the PTN view closed at PTN's release; a
key held before HOLD and a key played during HOLD are not released when let go; a MIDI
note-off is kept; HOLD off releases both voices and empties every list. Negative controls:
with HOLD off the same MIDI note-off and key release go through at once. KEYBOARD mode and
DIRECT JUMP's setting are unchanged.

**Tests**
1. KEYBOARD on, hold a chord on the [TRIG] keys, PTN + KEYBOARD (KB HOLD ON), let go: the chord keeps sounding.
2. While held, play more notes: they join the held chord.
3. PTN + KEYBOARD again (KB HOLD OFF): everything releases.
4. From a MIDI keyboard: hold notes, HOLD on, let go: they keep sounding; HOLD off releases them.
5. Arp on, hold a chord, HOLD on, let go: the arp keeps running; HOLD off stops it.
6. PTN alone, KEYBOARD alone, PTN + [TRIG] (pattern change), DIRECT JUMP: as before.
7. Power cycle: HOLD is off.
8. The start-up animation plays, slightly less smooth, ending on the same frame.
9. The regression check (top of this file).

**Known issues**
- The arpeggiator with HOLD is untested on hardware (the emulator cannot run the arp).
- New notes are added to the held ones rather than replacing them (sustain pedal behaviour).
- PTN + KEYBOARD no longer toggles KEYBOARD mode (it did on stock while PTN was held).
- **FLEX takes of a track are about 12 dB too loud at GAIN 0** (v0.63's built-in +24 should have been +12; measured by a tester on v0.63): set GAIN to -12 on FLEX tracks. Fixed in the next build.
- Everything listed for v0.63.

## v0.63 — FLEXLEVEL (FLEX takes at the level you hear; a FLEX save never normalises)

`DN2mod_v0.63_FLEXLEVEL_OS1.11.syx`
sha256 `b73f2179c137afbe67f0c0ce90b7f27141f19fa6b3c5575b4fc43851e3a7c83e`
Gate: CLEARED TO FLASH, 2026-11-19 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock, and its flexlevel step). Source: commit `1fd9d24` (branch `flexlevel`). Docs: `docs/sampler.md`.

Everything in v0.62, plus:

**FLEX takes of a track as loud as you heard them.** A FLEX recording of a single track (SRC
TRK) now plays back at about the level the track had in the mix, with REC LEVEL / GAIN left at
0. The number is the owner's, measured on his unit: GAIN +24 on v0.62 made a take match its
source by ear, so +24 dB is now built in. GAIN 0 is what +24 was; GAIN −24 is the old unity.
- **Existing tracks whose GAIN you had boosted will now be 24 dB hotter.** Turn GAIN back
  down (to 0 for "as heard").
- MAIN and IN are unchanged in this build (no measured number for them yet).

**A FLEX save never normalises.** Saving a FLEX buffer to a sample slot used to normalise the
take in place: the same frames the FLEX track was still playing jumped to full scale. A FLEX
save now keeps the take exactly as recorded, on the +Drive and in the buffer. Other recordings
(SAMPLING, RECORD NOW of a sample track) are normalised as before.

**Gate:**
- `sharc:flexlevel` (rewritten): on the SHARC runner, a TRK take at GAIN −24 renders within
  0.5 dB of the runner's unity; GAIN 0 is the same take × 15.85 (24 dB) frame by frame wherever
  it does not clip, and renders more than 12 dB over its source; negative control: a 0 dB
  ratio is refused.
- `link16` (norm scenario): a fifth take saved as `bn_save` saves one keeps its peak (4000)
  with no normalising pass, the flag is cleared after, and an ordinary save still normalises.

**Tests**
1. FLEX, SRC a single synth track, GAIN 0: record a few bars, play the FLEX track: about as loud
   as the track was.
2. A track you had at GAIN +24 on v0.62: now much louder (expected); GAIN 0 brings it back.
3. Save the FLEX buffer to a slot while it plays: the playing take does not jump in level; load
   the saved sample on another track: same level as the FLEX take.
4. SAMPLING a sample and saving it: still normalised as before.
5. MAIN and IN takes: same level as on v0.62.
6. The regression check (top of this file).

**Known issues**
- MAIN and IN takes are still quieter than heard (no measured number yet).
- The keyboard HOLD is not in this build: it does not fit the 2 MiB image yet.
- Everything listed for v0.62.

## v0.62 — SLICE (the slice editor, impbox's requests)

`DN2mod_v0.62_SLICE_OS1.11.syx`
sha256 `33fba4ac03ca02befd2d5ace395bff4a7041577b5ac25745a210fd5c6cee3f1f`
Gate: CLEARED TO FLASH, 2026-11-19 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new slicefine and the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `2a37c41` (branch `slicefix`). Docs: `docs/sampler.md` (v0.62).

Everything in v0.61, plus:

**EDIT SLICE POINTS** (impbox):
- **Live edits.** A slice's key plays your edit without pressing YES: the change is sent 0.2 s
  after the knobs come to rest. YES and NO still close the editor as before.
- **Playing a slice selects it.** A note on the editor's track (SLCE on NOTE) selects the slice it
  plays: from the keyboard, the [TRIG] keys or the sequencer.
- **Finer zoom.** ZOOM goes down to a 128-frame view, small enough to see single waveform cycles.
  From 8,192 frames down, the frames themselves are read from the +Drive and drawn.
- **Zero crossings.** FUNC + turning E (START) or H (END) snaps the point to the nearest zero
  crossing (within 512 frames, never past the neighbouring slices). Without FUNC, E and H move as
  before.

**CREATE SLICE GRID** (Wolljamin): FUNC + E jumps SLICES through 2, 4, 8, 16, 32, 64, one detent
a jump. E alone still moves one at a time.

**Gate (new step):**
- `slicefine`: the editor opens on the slices; a change is not sent while turning and is sent once
  0.2 s after (the DSP's and the +Drive's tables, then the editor's); FUNC + END lands on a zero
  crossing (moving the next slice's start with it), END alone does not snap; the deepest zoom
  reads its own frames and each column is the sample's lowest and highest there, zoom 0 reads
  nothing; a note on the track's voice picks its slice, another track's note or a fixed SLCE picks
  nothing; NO closes with the table kept, on the +Drive too; in CREATE SLICE GRID, FUNC + E goes
  13 → 16 → 32 → 16 → 8 → 4 → 2 → 2 and five detents to 64, while E alone moves one.

**Tests**
1. EDIT SLICE POINTS: move a slice's START, stop turning, play its key: you hear the new start
   without pressing YES.
2. Play the track (keyboard, [TRIG] keys or the sequencer): the slice that plays is the one
   selected in the editor.
3. ZOOM all the way in on a slice: single waveform cycles are visible.
4. FUNC + turn E or H: the point lands on a zero crossing (no click at the slice's start/end).
   Without FUNC: moves as before.
5. CREATE SLICE GRID: FUNC + E steps 2/4/8/16/32/64; E alone steps one.
6. YES and NO still close the editor; the slices are kept after a power cycle.
7. The regression check (top of this file).

**Known issues**
- The same note again on the same voice does not re-select its slice (a new note does).
- Everything listed for v0.61.

## v0.61 — MICROTUNING (a tuning per project, chosen per track)

`DN2mod_v0.61_MICROTUNING_OS1.11.syx`
sha256 `6c945a66b627e2bbbfcc29ed0bf4f42c41ef276a560baba2f2a2b924301fb4de`
Gate: CLEARED TO FLASH, 2026-11-19 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the new tune/tunerec and the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `796f5d6` (branch `microtuning`). Docs: `docs/microtuning.md`.

Everything in v0.60, plus:

**Microtuning.** One tuning per project: 12 offsets in tenths of a cent, one per semitone above
its ROOT, repeating every octave. Each of the 16 tracks is tuned or not.
- Factory tunings: 12-TET, Just Major, Just Minor, Pythagorean, Meantone 1/4, Werckmeister III,
  Kirnberger III, Vallotti, Arabic Rast, Poole Rod12, Poole12 Min. Plus USER 1..8, your own.
- Everything played on a tuned track is retuned voice by voice: keyboard, trigs, chords, arp,
  slides. MIDI tracks and MIDI out stay 12-TET. KB SETUP's SCALE, ROOT and MODE stay stock's.
- **KB SETUP** (FUNC + KEYBOARD): the empty H slot is **TUNE**. Turn H to tune the active track
  (OFF or a tuning); push H to open TUNING.
- **TUNING**: A TUNE, B ROOT, C TRK (this track on/off), D ALL (every track on/off). YES on a
  USER tuning opens EDIT; NO closes. The [TRIG] keys and the keyboard play through.
- **EDIT**: A NOTE (or LEFT/RIGHT), B CENT, C .1CT, D FROM; FUNC + YES copies FROM into the slot
  (copy 12-TET to reset it); NO goes back.
- Saved with the project on the unit's flash, two seconds after the last change and before a
  LOAD or NEW; read back on LOAD and at power-on.
- It never touches stock's scale tables (v0.58's chord MODE crash cannot come back).

**Gate (new steps):**
- `tune`: Poole Rod12 at ROOT D moves each tuned voice by its offset; an untuned track, a voice
  with no track, 12-TET, and a SLICE track move nothing; on the main page H is stock's; the KB
  SETUP, TUNING and EDIT flows; every screen drawn.
- `tunerec`: the record per project: written two seconds after a change into its own sectors,
  LOAD/NEW/power cycle, corrupted copies and another project's record refused, ERASE's lock,
  every write inside 0x6E0400..0x6E04FF.

**Tests**
1. FUNC + KEYBOARD: H reads TUNE OFF; turning it shows the tunings; the main page's H is unchanged.
2. Track 1 on POOLE ROD12 (or JUST MAJOR), play a C major chord: it sounds retuned against a
   12-TET track playing the same chord.
3. Push H: TUNING. Change ROOT and hear the tuning move; C TRK and D ALL switch tracks (the boxes follow).
4. A USER slot: YES opens EDIT; move a note's CENT and .1CT; FUNC + YES copies FROM; NO, NO closes.
5. Wait two seconds, LOAD another project, LOAD this one back: the tuning, ROOT, tracks and USER slot are kept. Power cycle: still kept.
6. Chords, arp and slides on a tuned track: all retuned, nothing crashes.
7. A SLICE or GRID track stays where it was (never retuned).
8. The regression check (top of this file).

**Known issues**
- ERASE MOD DATA does not yet clear the tunings: a project's tuning survives an erase.
- One tuning per project. USER slots are USER 1..8; they cannot be renamed.
- SLICE and GRID tracks are never retuned (their note picks the slice).
- Everything listed for v0.60.

## v0.60 — FIXES (FM+ pages, GRID's ALLOCATE SLICE)

`DN2mod_v0.60_FIXES_OS1.11.syx`
sha256 `e52b56157c89e4ef69d03610e390d06301a7d96679c6793f7108fa1e760eae53`
Gate: CLEARED TO FLASH, 2026-11-18 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `a4fbca6` (branch `microtuning`; no microtuning code is in the firmware yet). Docs: `docs/mnm.md` (FM+).

Everything in v0.59, plus:

**FM+ pages fixed** (zuzsw, Thos Grol): on FM+ STAT, PAR and DYN the knobs moved the wrong
parameters and some showed "unused". The page lookup skipped over BOUNCE's machine number, so STAT
got PAR's page, PAR got DYN's, and DYN read past the table. Each Monomachine machine now finds its
page by an explicit test.
- FM+'s listed frequencies (1FRQ, 2FRQ, 3FRQ) are drawn as the Monomachine's bar with the ratio
  under it; DYN's 1FRQ / 2FRQ as its meter with the value as x.x / x.xx.
- The sound was not affected: only which knob reached which parameter, and the drawing.

**GRID: ALLOCATE SLICE, RANDOM** (impbox): RANDOM seemed to do nothing, because NO afterwards put
the old locks back. As on the DT2, NO now leaves the menu keeping the locks RANDOM made.

**Gate (changed checks):**
- `mnmpages`: each Monomachine type's page record is its own (none shared, none past the table).
- `alloc`: after RANDOM and NO, the slice locks are RANDOM's (any of the sample's slices).

**Tests**
1. FM+ STAT, PAR, DYN: each knob on each page moves the parameter its name says; none says "unused".
2. 1FRQ / 2FRQ / 3FRQ: the bar and ratio follow the knob; on DYN the meter and value.
3. A GRID track, a sliced sample: ALLOCATE SLICE, RANDOM, then NO: the steps keep the random slices.
4. The regression check (top of this file).

**Known issues**
- Everything listed for v0.59.

## v0.59 — FMPLUS (the Monomachine's FM+ machines, MON on the recorder)

`DN2mod_v0.59_FMPLUS_OS1.11.syx`
sha256 `1c1c62d80910966aa365a995030fb50736ab4f2d2dfd75747999d8953763d594`
Gate: CLEARED TO FLASH, 2026-11-18 (every step: preflight, DSP identity and hardware rules, ColdFire, unit, all ColdFire emulator steps incl. the coupled thres/flex/flexplay/mute, fuzz, dead link; SHARC runner types 0-4 bit-identical to stock). Source: commit `aee05a8` (branch `fmplus`). Docs: `docs/mnm.md` (FM+), `docs/sampler.md` (MON).

Everything in v0.57, plus (v0.58 SCALES was pulled; it is not in this build):

**FM+ STAT, FM+ PAR, FM+ DYN** (MACHINE SEL, after VO-6): the Monomachine's three FM machines.
- **FM+ STAT**: 1FRQ 1FIN 1ENV 1FB 2FRQ 2VOL TONE TUNE. Operator 2 at its listed ratio (2VOL above 64
  feeds it back); operator 1 at its ratio and fine tune with self feedback (1FB) and a decaying
  envelope (1ENV).
- **FM+ PAR**: 1FRQ 1ENV 2FRQ 2ENV 3FRQ 3ENV TONE TUNE. Three operators in parallel, each with its
  own decaying envelope (xENV; above 64 it also feeds the operator back).
- **FM+ DYN**: 1FRQ 1FEN 1VOL 1VEN 2FRQ 2ENV 2FB TUNE. Operator 1 with a frequency envelope (1FEN)
  and a volume envelope (1VEN); operator 2 with self feedback (2FB) and its envelope (2ENV).
- All three: the carrier at the note (note 60 = 261.6 Hz, as the other Monomachine machines), at twice
  the rate, then the Monomachine's own decimator. TONE is a lowpass on the operators (STAT, PAR).
- Built from the owner's Monomachine OS file at build time: its sine (the same 48-bit recursion,
  word for word), its ratio, TONE and envelope tables.
- How close: held to the Monomachine's own DSP code (an emulator) on 240 cases: within 60 dB
  (69..99 dB), except high self feedback (STAT 1FB, DYN 2FB at 32 and up), which is chaotic on the
  Monomachine itself: there the level and spectrum match.

**MON** (the RECORDER's knob C; niko_24956's request): OFF / ON. With MON ON and SRC IN, you hear the
input through the main out while the recorder is armed or recording, at the level it is recorded.
"MON" shows in the top right of the record box when on. MAIN and TRK sources are already heard, so MON
leaves them alone. OFF at power-on; FLEX REC is unchanged.

**Gate (new checks):**
- `unit`: every FM+ golden case (`test_mnm`), the chaotic-case rule with its negative control (6 dB
  down is refused); FM+ costs (`test_perc_live`); MON (`test_mon`: heard armed, recording, any CHAN;
  not heard OFF, MAIN, TRK1, idle, after STOP; the link's commands leave it).
- `sharc:pvmix`: seven MON cases on the assembled code, bit for bit to the model, every other word as
  stock's.
- `recorder`: knob C turns MON on and off; the next command carries it.
- `rectext`: "MON" inside its corner in every state of the box, over nothing else.

**Tests**
1. MACHINE SEL: FM+ Stat, FM+ Par, FM+ Dyn after VO-6. Each plays at its defaults, in tune with
   another Monomachine machine at the same note.
2. FM+ STAT: 1FB up to 127: noisier, harsher. 1ENV over 64: the modulation decays. TONE darkens it.
3. FM+ PAR: turn 1ENV/2ENV/3ENV over 64: each operator decays at its own rate.
4. FM+ DYN: 1FEN away from 64: a pitch sweep at the note's start. 1VEN: the brightness rises or falls.
5. FUNC held on an FM+ page: the DSP load (each is lighter than SID).
6. RECORDER, SRC IN, an instrument on the input, EXT MIX's input level down: MON OFF, ARM: silent;
   MON ON: heard while armed and while recording; after the take: silent again.
7. MON ON with SRC MAIN or a TRK: nothing changes.
8. The regression check (top of this file).

**Known issues**
- Everything listed for v0.57.
- FM+ at high self feedback is not sample for sample the Monomachine's (chaotic); it sounds the same.
- MON is not saved; it is OFF after power-on.

## v0.58 — SCALES — PULLED 2026-11-17

**Pulled from the patcher (owner):** PR12/PM12 crash the unit in a chord MODE (zuzsw: EXCEPTION at P 40034BA6, a division by an empty chord list: the chord MODEs keep a sixth per-scale table, built in RAM at runtime, that v0.58 did not extend). v0.57 is the latest again; the scales' code is reverted on `main`. A fix (the chord lists extended, a chord-MODE gate test still to write) is on branch `scalefix`.

### What it was

`DN2mod_v0.58_SCALES_OS1.11.syx`
sha256 `48923daf0c06b339501c77e1cba0d517578b9fd2b6c3f4aafc60a3b65f466d39`
Gate: CLEARED TO FLASH, 2026-11-17 (57 gates; 53 reused, each a pass of this same build whose every input is byte-identical; the run spanned a container restart and the two-hour job limit, the last steps run one by one). Source: commit `46a0c3d` (branch `microtonal`). Docs: `docs/microtonal.md`.

Everything in v0.57, plus:

**Microtonal scales** (owner, 2026-11-16, his `poole-rod12tone.scl` and `poole12minor.scl`):
- KB SETUP's SCALE goes on past Locr. bb3 bb7 to **Poole Rod12** (PR12) and **Poole12 Min** (PM12).
- Poole Rod12 lays out and plays as Chromatic (12 notes); in a chord MODE it builds Ionian's chords.
  Poole12 Min lays out and plays as Aeolian (1 2 b3 4 5 b6 b7).
- A track on either plays every note (keyboard and sequencer) at the scale's tuning, by the note's
  semitone above ROOT: Rod12 0, -46.7, +3.9, -33.1, +17.5, -2.0, -48.7, +2.0, -35.1, +5.9, -31.2,
  -50.6 cents; Min12 the same on its degrees, other semitones at 12-TET.
- How: stock's five scale tables copied with two rows more, its SCALE clamps raised to 36; the
  voice's frame NOTE word moved by the cents (tune.c). Every other scale, track and voice is stock's.

**Gate:** `tune` (ColdFire): stock's setter and getter at 35, 36, 40 (clamped to 36), -1, 34; the
names; the keys, chord degrees and masks against Chromatic, Ionian and Aeolian; the retune at ROOT D
on 16 voices (ROD12 every pitch class, MIN12 its degrees only, a stock scale none: the negative
control); KB SETUP drawn at 34, 35 and 36 (screens checked: the names fit their places).

**Tests**
1. KEYBOARD, KB SETUP (FUNC + KEYBOARD), SCALE: turn past Locr. bb3 bb7: PR12, then PM12, then it stops.
2. PR12, ROOT C: play C, C#, D... against a tuner: C in tune, C# about 47 cents flat, E about 17
   cents sharp, B about 51 cents flat.
3. PM12: the keyboard shows the minor scale's keys; its b3 and b7 sound noticeably flat.
4. Back to any stock scale: everything in tune as before.
5. A sequenced pattern on the track follows the tuning too.
6. The regression check (top of this file).

**Known issues**
- A project saved with PR12 or PM12 opened on stock firmware shows Locr. bb3 bb7.
- The per-track SCALE/ROOT setting path (when KB SETUP's settings are per track) could not be
  exercised in the emulator; the keyboard-wide setting is tested.

## v0.57 — FLEXMUTE (MUTE SRC follows the FLEX track's playing)

`DN2mod_v0.57_FLEXMUTE_OS1.11.syx`
sha256 `1da1cf2fe354464b83c90127bfb192d113d438f39600f79ddc065c5e2f75bcff`
Gate: CLEARED TO FLASH, 2026-11-16 (56 gates; 50 reused, each a pass of this same build whose every input is byte-identical; the run spanned five jobs: two container restarts and the two-hour limit). Source: commit `f436d8c` (branch `flexmute`). Docs: `docs/flex-pool.md`.

Everything in v0.56, plus:

**MUTE SRC reworked** (NiKo, 2026-11-15:
- "the mute function is activated immediately when recording, shouldn't it wait for the PLEN to cycle";
- tracks he "can't unmute" until a power cycle.)

The changes:
- With MUTE ON, the SRC track is muted only while the FLEX track **plays** its take (a note on it,
  heard), and comes back about 0.2 s after the FLEX note ends.
- Stopping the FLEX track, muting it, or setting MUTE OFF gives the SRC back. Recording no longer
  mutes anything by itself.
- How it knows: the frame's own note-on / note-off trigger words, voice by voice, measured in the
  coupled emulator. The DSP's play positions were tried first: a FLEX voice's take loops on
  silently after the key, so they never end.

**Tidier pool list and SAMP cell:**
- The old REC 1 / REC 2 names at slots 124/125 are gone (shown as empty, ---). The FLEX buffers
  are B1..B8 since v0.55.
- A sample track on a FLEX buffer shows **F** as its bank letter (was A), beside B1..B8.

**Gate:**
- `mute` (coupled): links 1b..1e: no take, a take but not playing, playing, and stopped (past the
  hold). Negative control `--break noplay`.
- `flexplay` (coupled): M1..M3 with a real recorded take: silent, a note sounding it, note off.
  Negative control `--break nohold` (MUTE OFF).
- Screenshots checked for the list, page 1 and page 2: no text overlaps another element.

**Tests**
1. FLEX track with SRC TRK n and MUTE ON. Record a take. Track n is still heard while recording
   and after, until the FLEX track plays the take.
2. Play the FLEX track (a trig or the keyboard): track n drops out. Stop or mute the FLEX track:
   track n comes back within about 0.2 s.
3. MUTE OFF: track n back at once, as before.
4. The sample list around 124..127 shows ---; a sample track on B1 shows F │ B1.
5. The regression check (top of this file).

**Known issues**
- Everything listed for v0.56.
- A FLEX trig with a long gap between notes un-mutes the SRC in the gap (after 0.2 s).
- Take levels are still reported about 6 dB low against the source (NiKo, Error Kit): next build,
  measured end to end first.

## v0.56 — DDRW (TIME glides, BR1/BR2 heard)

`DN2mod_v0.56_DDRW_OS1.11.syx`
sha256 `820bcb6db96746e1dfcc3ce0c07505b551aaaa33cc4471211907aa5db53c0f29`
Gate: CLEARED TO FLASH, 2026-11-15 (56 gates; 50 reused, each a pass of this same build whose every input is byte-identical; the run spanned three jobs under the two-hour limit). Source: commit `6a5b274` (branch `ddrw`). Docs: `docs/ddrw-fix.md`.

Everything in v0.55, plus:

**DPRO-DDRW** (owner: "time in ddrw is not working ... BR1 and BR2 controls are 99% inaudible"):
- Measured on the DSP's own model:
  - BR followed the Monomachine's exponential curve, so it was inaudible until about 96;
  - TIME's fade was under 2 ms at any setting.
- **BR1 / BR2:** 0 is clean, as before. 1..127 now cover the audible part of the bit reduction
  (9 bits down to 3), so the whole turn is heard.
- **TIME:** a wave change (WAV1 / WAV2, a p-lock or a turn) now glides over a real time:
  TIME 16 about 30 ms, 64 about 0.5 s, 127 about 2 s. 0 is still an instant change.
- The Monomachine model and its 366 reference cases are untouched. The DN2's host maps the two
  controls on the way in.

**Patcher:** test builds' bundles (dnfw-vX.Y-tN.zip) build in the browser. The site's worker had
read only X.Y names (NiKo, v0.54-t1: "the mod's version file cannot be read"; fixed on the site
2026-11-15). web_bundle now refuses a bundle name the worker would not read back.

**Gate:** unit tests (test_mnm: the BR mapping, the glide word, a TIME 16 fade of about 30 ms,
the model's own instant change; test_patcher: the worker's names); SHARC runner mnm: DDRW with
every knob at 127, DSP bit-exact to the model.

**Tests**
1. DDRW, WAV1 and WAV2 different. Turn BR1 from 0 up: grit from the first detents, harsh at
   127. Same for BR2 (MIX toward WAV2 to hear it).
2. TIME 64, then turn WAV1 (or p-lock two different WAV1 values on two trigs): the wave morphs
   over about half a second. TIME 0: instant, as before.
3. A DDRW patch saved before v0.56 with BR above 0 sounds grittier now: expected.
4. The regression check (top of this file).

**Known issues**
- Everything listed for v0.55.
- DDRW sounds with BR set in older projects change (see test 3).

## v0.55 — FLEXPOOL (the FLEX buffers in every sample machine)

`DN2mod_v0.55_FLEXPOOL_OS1.11.syx`
sha256 `298b02141fd7847b0a6fcc0a174718e4c3be5e21933ba961753c92e2b16c40dc`
Gate: CLEARED TO FLASH, 2026-11-15 (56 gates; 45 reused, each a pass of this same build whose every input is byte-identical; the run spanned three jobs under the two-hour limit). Source: commit `4c9d64b` (branch `flexpool`). Docs: `docs/flex-pool.md`.

Everything in v0.54, plus:

**The FLEX buffers in SAMP** (owner: "add the recorded buffers (1-8) to the end of the project ram list"):
- SAMP on ONESHOT, WERP, STRETCH, REPITCH, GRID and SLICE goes on past 127 to **B1..B8**:
  - the knob (D at 127, a detent right: B1);
  - the sample list: rows B1..B8 after 127, named "FLEX BUF n" (a take in it) or "FLEX EMPTY n";
  - UP/DOWN in the list.
- A track on Bn plays that buffer's playing take, the same one FLEX plays, and follows it when a
  new take lands; an empty buffer plays nothing.
- SAMP p-locks can name a buffer.
- The SAMP cell reads B1..B8; page 2 shows FLEX BUF n / FLEX EMPTY n in the waveform's place.
- MIDI CC on SAMP is as before (0..127).

**MUTE SRC waits for a take** (owner: the immediate mute left a gap): with MUTE ON, the SRC track
stays in the mix until its FLEX buffer holds a take, then mutes; CLEAR BUF gives it back.

**Gate:**
- New step `flexpool` (ColdFire): the knob over 127/B1 both ways, B8 held, the old values as
  before, a stale knob as before; the panel's encoder at 127 reaches B1 and opens the list;
  DOWN/UP through B2, B1, 127; the list and pages drawn, B1 (a take) and B2 (empty) told apart.
- New step `flexplay` (coupled): a take recorded into buffer 1; a ONESHOT track on B1 sends
  SAMP 129, the DSP renders it, the render is the take at the note's pitch.
- `mute` (coupled): new link 1b, MUTE ON with no take leaves the track heard; negative control
  `--break notake`.

**Tests**
1. Record a FLEX take into BUF 01. Another track, ONESHOT, SAMP up past 127: B1. Play it: the take.
2. Turn SAMP: the list shows B1 as FLEX BUF 1, B2 as FLEX EMPTY 2; UP/DOWN through 127, B1, B2.
3. Record a new take into BUF 01 while the ONESHOT track plays B1: it follows to the new take.
4. STRETCH on B1 (the take fitted to its recorded steps at the tempo), GRID on B1.
5. A SAMP p-lock to B1 on one trig, a pool sample on the next: each plays its own.
6. MUTE SRC ON with no take: the SRC track heard. Record the first take: it mutes, FLEX plays
   the loop. CLEAR BUF: the track back.
7. The regression check (top of this file).

**Known issues**
- Everything listed for v0.54.
- A buffer has no waveform overview: page 2 names it instead.
- Turning SAMP up from 127 to B1 with a trig held (a p-lock) is unverified on the emulator.
- DDRW's TIME and BR1/BR2 (reported again): next build.

## v0.54 — NAME (the Digitone's own NAME screen for our names)

`DN2mod_v0.54_NAME_OS1.11.syx`
sha256 `8a3586d20255d6cb22d8f6a8ee841773871834d09280754d0d2ed2889dd12ba3`
Gate: CLEARED TO FLASH, 2026-11-15 (54 gates; 39 reused, each a pass of this same build whose every input is byte-identical; the run spanned three jobs under the two-hour limit). Source: commit `8dba573` (branch `stockname`). Docs: `docs/name-screen.md`.

Everything in v0.53, plus:

**The stock NAME screen** (owner: "identical to the stock Elektron namer"):
- These now open the Digitone's own naming screen instead of ours:
  - **FILE NAME** after a recording,
  - **RENAME** in the +DRIVE browser,
  - **CREATE FOLDER**.
- The screen is titled FILE NAME, SAMPLE NAME or FOLDER NAME, and starts on the current name.
- It is stock's own screen, so everything works as it does for a pattern name: U/D changes
  the character, L/R moves the cursor, FUNC + ARROW opens the edit grid, FUNC + NO deletes,
  FUNC + YES inserts, SETTINGS gives a random name, and COPY / PASTE / CLEAR name work too.
- **YES** saves the name. **NO** leaves it as it was (a recording keeps its name and goes on
  to ASSIGN, as before).
- Names are kept in capitals, up to 35 characters where the pool keeps long names.
- Our own naming screen stays in the build as a fallback, used only if the stock screen
  can't be opened.

Commit `8dba573`.

**Gate:**
- **`recflow`:** the recording's name is spelt with the stock screen's own keys, and its YES
  names the sample.
- **New step `stockname`:**
  - The stock screen is up after TRIM's YES, opened once and drawn.
  - Its NO goes on to ASSIGN without a name.
  - Its negative control (no main view) falls back to our own screen.
- **`drive`:** CREATE FOLDER goes through the stock screen.

**Tests**
1. Record something (RECORDER, or FUNC + YES saving a FLEX take). After TRIM, YES: the
   Digitone's own NAME screen, titled FILE NAME, with its key hints at the bottom.
2. Spell a name with U/D and L/R, try FUNC + ARROW (the grid) and SETTINGS (random). YES:
   ASSIGN, and the sample has that name in the list and on the +Drive (RECORDED).
3. Record again, and press NO on the NAME screen: ASSIGN, with the name it had.
4. +DRIVE browser, a sample, RENAME: the NAME screen on its name, titled SAMPLE NAME. YES
   renames it. NO leaves it.
5. CREATE FOLDER: the NAME screen on "NEW", titled FOLDER NAME. YES makes the folder.
6. A long name (over 16 characters): the screen scrolls (>>), and all of it is kept.
7. The regression check (top of this file).

**Known issues**
- Everything listed for v0.53.
- On the unit, check that the screen's look and keys match a pattern's NAME screen. The emulator
  shows stock's own drawing.

## v0.53 — PAGES (FLEX page LEDs, BUF locks play, quicker PLAY, R.LEN by bars)

`DN2mod_v0.53_PAGES_OS1.11.syx`
sha256 `13c01517cd5b6cc0c0a57639874a01662a096b07e0cb5d24a11fb0bcbc6789e0`
Gate: CLEARED TO FLASH, 2026-11-13 (52 gates; 36 reused, each a pass of this same build whose every input is byte-identical; the run spanned three jobs under the two-hour limit). Source: commit `2457f6c` (branch `v054`).

Everything in v0.52, plus (each with the commit that adds it, so it can be taken out alone):

**Fixed**
- **FLEX REC's page LEDs** (NiKo): while FLEX REC is open, the eight page LEDs show its page the way stock
  does in grid recording: the page you're on green, the pattern's other pages dim red, pages past its
  length off. Closed, they're stock's again. Commit `e5518f2`.
- **BUF snaps** (owner): four detents a buffer, and the knob holds on its buffer's own value instead of
  creeping through the detents in between. Commit `fcca299`.
- **A p-locked BUF shows its number** (owner): with the trig held, the highlighted cell shows 01..08, not
  BUF. Commit `122a8ec`.
- **BUF locks play** (NiKo): a trig with BUF locked plays that buffer. Before, every note played the
  track's BUF. The track's BUF is still where FLEX REC records and what unlocked trigs play.
  Commit `7b7ecd2`.

**Changed**
- **Trig LEN INF on a switch to FLEX** (owner): MACHINE SEL to FLEX sets the track's TRIG page LEN to INF
  so a playback trig plays the whole take. Only on the switch: saved projects, existing FLEX tracks and
  LEN locks keep theirs. Commit `fcca299`.
- **PLAY two detents a mode** (owner): FWD / FWD loop / REV / REV loop on the sample machines take two
  detents each (was four). WERP's MODE keeps four. Commit `42c2f99`.
- **R.LEN by bars** (owner): in FLEX REC, FUNC + turn moves R.LEN 16 steps a detent and lands on whole
  bars (MAX, 16, 32 .. 128); without FUNC, a step a detent. Commit `42c2f99`.

**Gate:**
- **`flexcore`:** at 64 steps, the page LEDs follow FLEX REC's page (green, dim red, off past the length).
- **Coupled flex links:** 0b (the switch sets LEN INF; another track keeps its own); 8b (BUF's word is
  always a buffer's own value); 8c (a locked BUF, highlighted, shows its number; it fails on the build
  before); 8d (a BUF-locked step's voice is sent that buffer, not the track's; it fails on the build
  before); 1g (FUNC + D: R.LEN 20 to 32, 16, MAX; D alone a step).
- **`playdet`:** PLAY moves on the second detent through `smp_quant`; WERP's MODE keeps four.

**Tests**
1. A 64-step pattern, FLEX REC open (FUNC + VOICE on a FLEX track): page 1 is green. PAGE: the green
   moves to 2, 3, 4, then back to 1, with the screen's 1/4..4/4. Close FLEX REC: the page LEDs are
   stock's again.
2. Switch a track to FLEX in MACHINE SEL: TRIG page LEN reads INF. Record a take and place a note: it
   plays to the end of the take.
3. Turn BUF on the SYN page slowly: the knob jumps buffer to buffer, four detents each, no movement in
   between.
4. GRID RECORD, hold a trig and lock BUF to another buffer: the highlighted cell shows the buffer's number.
5. Record a take into buffer 1, then one into buffer 2 (track BUF 2). Lock a trig to BUF 1: that step
   plays the first take, the unlocked trigs the second.
6. PLAY on a ONESHOT track: two detents to each next mode.
7. FLEX REC, R.LEN at 20: FUNC + turn right gives 32, left 16, left again MAX.

**Known issues**
- Turning PLAY or BUF while holding a trig (a p-lock) still moves through the raw range, many detents a
  choice, and a held PLAY cell can show a number instead of the mode. A lock turn doesn't go through
  the setter that snaps them.
- Test 5's unlocked trigs on a buffer other than 01 are checked on the instrument only: the gate checks
  that a locked step plays its buffer, and that a track on BUF 01 plays buffer 1.

## v0.52 — MUTE (FLEX MUTE SRC, R.LEN at the pattern's scale)

`DN2mod_v0.52_MUTE_OS1.11.syx`
sha256 `08dd58e75bd5958f21a8fb5866110b847fa92ddfacaad47f867562377ab27a13`
Gate: CLEARED TO FLASH, 2026-11-12 (52 gates; 41 reused, each a pass of this same build whose every input is byte-identical; the run spanned three jobs under the two-hour limit). Source: commit `34bf713` (branch `v052`). Docs: `docs/flex-design.md` (MUTE SRC).

Everything in v0.51, plus (each with the commit that adds it, so it can be taken out alone):

**FLEX: MUTE SRC** (dreamsaremaps, Error Kit; owner: option B, on "the whole time"):
- REC SETUP's knob H is MUTE (OFF / ON, four detents a choice). With SRC set to a track and MUTE ON,
  that track's voices have their LEVEL and their three FX sends at 0 in the frame for as long as MUTE
  is ON, with a short fade (32 frames) both ways.
- The track still plays, so FLEX records it at full level (the TRK source is the block before LEVEL
  and the sends).
- Saved in the FLEX track's sound with the other REC SETUP settings.
- Not stock mute: the track's LED and the mute screens don't change; stock mute/solo still work.
  "--" shows when SRC is IN, MAIN or the FLEX track itself.
- The level meter moved to the left column, under the buffer's state; CLIP shows above it.

Commit `c98da10`.

**RECORDER R.LEN at the pattern's scale** (impbox: R.LEN 64 not stopping): R.LEN now counts the
pattern's steps at its scale (1/8x..2x). Before, it always counted 1x sixteenths, so at 2x a 64-step
R.LEN lasted two passes of a 64-step pattern. Commit `afde0cd`.

**Gate:**
- **`mute` (coupled, both processors):** knob H turns MUTE ON; the mask names the SRC track; its
  voices' LEVEL, sends and the DSP's unpacked LEVEL are 0 after the fade; other voices unchanged; the
  TRK source as loud muted as unmuted (within 3 dB); OFF gives them back. Negative control
  (`--break nomute`) fails at links 1 to 3.
- **`rectext`:** REC SETUP with MUTE ON changes only SRC's and H's boxes; CLIP at 66 s.
- **The engine step:** MUTE through SAVE and LOAD.

**Tests**
1. A FLEX track, SRC TRK n, MUTE ON: track n goes silent in the mix (sends too) and its LED doesn't
   change. Record it: the take has the track at full level.
2. MUTE OFF: track n comes back. Listen for any click at ON/OFF.
3. SAVE, power cycle, reload: MUTE is kept on that FLEX track.
4. The RECORDER at scale 2x, R.LEN 16, R.STRT PLAY: the take stops after 16 steps of the pattern.

**Known issues**
- FLEX REC's PAGE LED doesn't follow the page (NiKo): open; needs a photo or video of stock's page
  LEDs with a 64-step pattern (page 2 open while page 1 plays).
- R.LEN equal to the pattern length on a red (every pass) FLEX recorder trig records continuously, by
  design. Use a one-shot (yellow) to record once.

## v0.51 — LIGHTER (lighter Monomachine and Machinedrum machines, FLEX per track, CLEAR, fine TUNE)

`DN2mod_v0.51_LIGHTER_OS1.11.syx`
sha256 `c48ad00ff2fc5f873903789dad9aaa58eadcbc1782f0107525e4af726bd3c0ff`
Gate: CLEARED TO FLASH, 2026-11-12 (51 gates; 47 reused; run step by step under the two-hour job limit, each reused pass one of this same build whose every input is byte-identical). Source: commit `55b4aee` (branch `v051`). Docs: `docs/mnm-trim.md`.

Everything in v0.50, plus (each with the commit that adds it, so it can be taken out alone):

**Lighter machines** (owner, ROADMAP: "we can make them sound good without being exact replicas").
They are no longer bit for bit the originals. Each is held to the original's level and octave-band
shape in the tests, with a negative control. Each change is one constant (`docs/mnm-trim.md`), so it
can be reverted on its own.

| machine | change | DSP |
|---|---|---|
| SID 6581 | 4x instead of 12x | -64 % |
| DPRO-DDRW | read at 1x from the 2x mip level, no 2:1 decimator | -43 % |
| DPRO-DENS | the same | -40 % |
| VO-6 | series formants in float | -9 % |
| TRX-CY, MA, CH, OH, CB, S2 | hp1/res2 filters in float | CY -33 %, MA -26 % |

- **Unchanged:** DPRO-WAVE (2x measured and refused) and TRX-CP (kept exact).
- **More voices:** the DSP guard decides the voice count, so lighter machines play more voices before
  one drops.

Commits `fde9259`, `8f3a51d`.

**FLEX REC's settings per track** (impbox):
- SRC, CHAN, R.LEN, GAIN, Q.REC and ARM live in the FLEX track's sound, as BUF does. They are saved
  with the kit and follow the pattern.
- A take already recording keeps the settings it started with.
- An older FLEX track shows v0.50's defaults until a setting is changed.

Commit `8e0aa46`.

**CLEAR** (Error Kit):
- FUNC + NO on REC SETUP asks "CLEAR BUF n?" for the track's buffer. YES empties it; NO, or any other
  key, leaves it.
- A take saved as a sample stays.
- CLEAR is refused while the buffer records: BUSY.

Commit `2ef4617`.

**REC SETUP's layout** (owner):
- The buffer's state goes in the screen's left column, in the 3x5 glyphs: EMPTY, READY, REC with a dot,
  WAIT, BUSY. The take's length (up to 66.0S) sits under it.
- The page arrow is in the bottom-left corner; LEVEL's label had covered it.
- The column stays inside x 0..18 in every state (gate: `rectext`).

Commits `668a9b8`, `326cb4a`, `58752be`, `d923480`.

**Sample TUNE plays its fine values** (impbox):
- The DSP read TUNE in whole semitones, so -0.01 played a semitone down, 0.5 played as 0, and a TUNE
  LFO stepped.
- It now reads the full value, on all sample machines.

Commit `cd76330`.

**TUNE drawn as WaveTone's Osc1 Tune** (impbox; the same record, 238): a ruler under a fixed centre
tick, with octave numbers every 12 and dots every 3. The knob is stock's: a detent is 0.01 and FUNC +
turn is 12.00. Commit `a10d38b`.

**Gate:**
- **The SHARC runner `smp`:** plays TUNE +0.50 and -0.01 and measures the rate (1.02875 and 0.9993).
- **`rectext`:** checks REC SETUP's state column in every state at 66.0 s, and the TUNE ruler at six
  values.
- **The coupled FLEX test:** CLEAR (NO keeps the take, YES empties the buffer and the track goes
  silent), with a negative control; a take keeps its settings when they change mid-take.
- **The engine step:** FLEX REC's settings through SAVE and LOAD.
- **`test_mnm` and `test_md`:** a trimmed machine is held by its level and octave bands.
- **The coupled harness:** calls every DSP block with the same I7. The "return target 0x1" halt at
  block 459 was the harness's frame walking into our scratch, not the firmware.

**Tests**
1. Chords on SID, DENS and DDRW: they sound as before, more notes play before one drops, and the load
   (FUNC held on the page) is lower than v0.50.
2. VO-6 and the TRX hats, cymbal and maracas: they sound as before.
3. Two FLEX tracks with different SRC and R.LEN: each keeps its own. SAVE, power cycle, reload: kept.
4. Change patterns while a take records: the take ends as it started.
5. FUNC + NO on REC SETUP: CLEAR BUF n?. NO keeps the take; YES empties it and the column reads EMPTY.
6. REC SETUP's column: REC (dot), READY with the length, EMPTY, WAIT (Q.REC set, YES while playing),
   nothing cut off.
7. A sample at TUNE -0.01 against 0.00: almost the same pitch. At 0.50: half a semitone up. An LFO on
   TUNE: smooth.
8. The TUNE box: the ruler. A detent is 0.01; FUNC + turn is 12.00.
9. Everything from v0.50, including the FLEX level report: record a track at GAIN 0 and check it
   matches the track.

**Not verified on hardware:**
- the trimmed machines' sound on the unit, and the voice counts at the unit's real load;
- FLEX's TRK level (v0.50's calibration request stands).

**Known issues**
- FLEX REC's PAGE LED doesn't follow the page (NiKo): open. The emulator's page LEDs never refresh, so
  a photo is needed.
- R.LEN 64 with a 64-step pattern (impbox): open. R.STRT not stopping: not reproduced.
- STRETCH: an old project that stopped all sound, and clicks on short loops: open.

## v0.50 — LEVEL (FLEX GAIN and level, BUF fixed, impbox's fixes)

`DN2mod_v0.50_LEVEL_OS1.11.syx`
sha256 `fabbcc911269bec9d8e9c12fd5118a6733bbbb08eed98af0d2f1ddeaa4b6127c`
Gate: CLEARED TO FLASH, 2026-11-12 (51 gates; 47 reused; run step by step under the two-hour job limit, each reused pass one of this same build whose every input is byte-identical; the SHARC steps under PyPy). Source: commit `419bc03` (branch `v050`).

Everything in v0.49, plus (each with the commit that adds it, so it can be taken out alone):

**FLEX takes at the source's level** (Discord, 2026-11-11: FLEX takes very quiet). A take of a track
is now scaled to the track's level as it sounds (in the fabbcc911269bec9d8e9c12fd5118a6733bbbb08eed98af0d2f1ddeaa4b6127cRC runner the take's playback is within
0.01 dB of the source at GAIN 0; v0.49 was 7.4 dB low there, and quieter still on hardware). A take
of IN keeps the input's level, as before. Commits `8dca826`, `240d693`.

**GAIN on REC SETUP** (owner): knob G, -24..+38 dB, 0 the source's level. H shows a level meter of the
source (CLIP at full scale). The RECORDER's takes are unchanged. Commit `8dca826`.

**BUF fixed** (impbox): FLEX's BUF knob wrote one place and the take was read from another (v0.44..v0.49
read a sound's control 14 slots too far), so a BUF other than 01 could play the wrong buffer. Now BUF on
the SYN page and **C BUF on REC SETUP** (new) move the same buffer, the one recorded into and played.
Commit `fd552c8`.

**impbox's other fixes** (commit `fd552c8`):
- TUNE's box rounds (it showed 0.99 for 1.00).
- With TRK held, the SMP box's letters stay readable (stock fills the box).
- A p-locked control on sample page 2's bottom row shows its lock (inverted).
- Pushing E or F (SLD/SLEN) on held steps clears their slides.

**Gate:** new fabbcc911269bec9d8e9c12fd5118a6733bbbb08eed98af0d2f1ddeaa4b6127cRC runner step `flexlevel` (a FLEX take of a track plays back at the source's level at
GAIN 0, and 6 dB down at GAIN -6, unclipped; the RECORDER's command, 7.4 dB lower, as the negative
control); the coupled FLEX test turns C BUF, G GAIN and the SYN page's BUF on the real knobs and checks
the buffer FLEX records into and plays. Gate speed: the long sample-link steps about 20x faster
(`docs/gate-speed.md`), every report identical.

**Tests**
1. FLEX, REC SETUP: SRC TRK n (a track playing), GAIN 0. Record. Close the panel, play the take: about
   as loud as the track itself. **Please report:** if it is quieter, raise GAIN until the take matches
   the track and tell us the GAIN number (it calibrates the unit's level, which the emulator can't).
2. GAIN +6 / -6: the take 6 dB louder / quieter. H's meter moves with the source; CLIP when it clips.
3. SRC IN: a take at the input's level, as in v0.49.
4. REC SETUP's C: BUF 01..08; the SYN page's BUF follows it, and the other way round. Two FLEX tracks on
   BUF 02 and BUF 05: each plays its own take.
5. TUNE at 1.00 shows 1.00.
6. Hold TRK on a sample machine's page: SMP readable.
7. Lock a control on sample page 2's bottom row: it shows inverted on the locked step.
8. Hold steps with slides, push E (or F): SLD/SLEN cleared on those steps.
9. Everything from v0.49.

**Not verified on hardware:** the TRK level (the emulator has no master path, so the unit's own scaling
is calibrated from test 1); MAIN and IN takes are scaled as in v0.49.

**Known issues**
- R.LEN with R.STRT PLAY not stopping (impbox): not reproduced at R.LEN 1; waiting for a further report.
- R.LEN 64 with pattern length 64 (impbox): open; a red trig on FLEX REC records every pass by design,
  details asked.
- NiKo: FLEX REC's PAGE LED doesn't follow the page: open, photo asked.
- STRETCH: an old project that stopped all sound and clicks looping short segments: open.
- Everything listed for v0.49 except impbox's reports fixed above.

## v0.49 — FLEX (the live-buffer machine, the guard, the playhead)

`DN2mod_v0.49_FLEX_OS1.11.syx`
sha256 `31c68448759c2f2eea240cbfdb5d60e059caa2b18e3fa7ecede7b8ff65f3de9f`
Gate: CLEARED TO FLASH, 2026-11-11 (51 gates; 45 reused; run step by step under the two-hour job limit, each reused pass one of this same build whose every input is byte-identical; every emulator step with the wild-read trap on). Source: commit `97cec1a` (branch `v049`). Docs: `docs/flex-design.md`, `docs/flex-mockups/`.

Everything in v0.48, plus (each with the commit that adds it, so it can be taken out alone):

**FLEX, the live-buffer machine** (replaces BOUNCE; `docs/flex-design.md`). In MACHINE SEL after
SLICE. Its SYN page is ONESHOT's with **BUF** (01..08, a detent each) in SAMP's place: TUNE, PLAY,
BUF, STRT, LEN, LOOP, LEV, v0.48's fine STRT/LEN/LOOP against the take's length. A new FLEX track
starts on BUF 01.
- **Recorder trigs** (FUNC + VOICE opens FLEX REC, then [TRIG]): [TRIG] places a **one-shot** (records
  once, then spent), FUNC + [TRIG] a trig that records every pass. On its step it records R.LEN steps
  of the panel's SRC (a track, IN or MAIN) and CHAN into the track's buffer. Also on the [TRIG] LEDs.
- **YES on REC SETUP** records into the buffer, at the next **Q.REC** boundary when set (NO cancels the
  wait). **ARM OFF** keeps the trigs from firing.
- A trig while a take runs is refused (BUSY), never cuts it; one started by hand refuses trigs until it
  is done.
- **FLEX REC's two pages** (LEFT/RIGHT), from the owner's mockups: REC TRIGS (the step page's 16 cells:
  filled a trig, hatched a one-shot, struck a spent one; the buffer's state and what to do), REC SETUP
  (SRC, CHAN, BUF, R.LEN, ARM, Q.REC; the buffer's state: REC, WAIT QREC, READY and its length, EMPTY).
- An older project's BOUNCE track opens as a FLEX track with its recorder trigs.
- FUNC + YES saves a take as a sample (BOUNCE's saving: TRIM, FILE NAME, ASSIGN).
- Fixed on the way (BOUNCE had them): a take now uses its panel's SRC, CHAN and R.LEN; takes work on a
  unit with nothing ever sent to the +Drive (BOUNCE refused them: NO +DRIVE POOL, and its voice played
  silence there).
Commits `3a6e414`, `83d53e2`, `29fa17e`, `fc94c44`, `331d9a0`, `ca80fea`, `2e2fe16`, `04d291f`.

**The DSP guard gives the sample voices their time first** (NiKo: an ONESHOT crunchy beside SID and
PERC at ~85 %): PERC and the Monomachine voices leave room for every sample voice sounding, and a
sample voice the guard has to leave out stops until its next note instead of flickering. Commit `a33ff84`.

**STRT/LEN/LOOP turned while a note plays no longer move its playhead** (impbox): the note reads on,
the new values apply at the next trig or loop pass. Commit `cb1eaf1`.

**Gate:** new steps `flexcore` (FLEX on the ColdFire: trigs through SAVE/LOAD, the one-shot spent once,
ARM OFF, the LEDs, FLEX REC; replaces `bouncegone`) and `flex`, a one-shot recorder trig's take played
by a note with the ColdFire and the DSP running together, checked link by link from the trig to the
sound (the take equals the input; the render equals the take at the note's pitch), with three negative
controls that fail at their link. The runner's guard scenario: 12 P-I + SID beside an ONESHOT, whose
output equals its output alone. `fineknob` now compares each knob step with a stock FREQ step on the
same inputs.

**Tests**
1. MACHINE SEL: FLEX after SLICE. Its page: BUF 01, EMPTY on the waveform.
2. FUNC + VOICE: FLEX REC. LEFT/RIGHT between REC TRIGS and REC SETUP.
3. REC SETUP: SRC IN, R.LEN 16. REC TRIGS: [TRIG 1] (hatched, a one-shot; its LED yellow). PLAY with
   a sound into the inputs: one take of 16 steps, then the cell struck (spent).
4. Close the panel, a note trig on the FLEX track: it plays the take. STRT/LEN/LOOP trim it.
5. FUNC + [TRIG] a trig every pass: it records again each pass. ARM OFF: it doesn't.
6. Q.REC 4 and YES on REC SETUP while playing: WAIT QREC, then the take at the boundary; NO while
   waiting cancels.
7. SRC TRK n (a track): the take is that track alone. SRC MAIN: the whole mix.
8. FUNC + YES: the take saved as a sample.
9. Two FLEX tracks on BUF 01 and BUF 02: each its own take.
10. SID + three PERC tracks + an ONESHOT kick at a high load: the kick stays clean (or stops cleanly,
    never crunchy).
11. ONESHOT playing a long sample, turn STRT: the playhead keeps going; the next trig starts from the
    new STRT.
12. A v0.47 project with a BOUNCE track loads; the track is FLEX.
13. Everything from v0.48.

**Not verified on hardware:** the DSP's real timing (the coupled emulator approximates it; its EMAC
is modelled for the smoother, ROADMAP item 11); the guard's balance at the unit's real load.

**Known issues**
- A note on the trig's own step while it records plays an almost empty take (playing a take as it
  grows is not in v0.49; a finished take plays normally).
- impbox's reports 2..6 (sample page 2's p-locks, R.LEN 64 with R.STRT, TUNE's rounding, the held TRK
  inversion, clearing SLD/SLEN locks): the next fix release.
- STRETCH: an old project that stopped all sound (impbox, not reproduced) and clicks looping short
  segments: open.
- Everything listed for v0.48.

## v0.48 — FINE (STRT/LEN/LOOP as the DT2's, THRES fixed, KEYBOARD kept, BOUNCE out)

`DN2mod_v0.48_FINE_OS1.11.syx`
sha256 `8bf7ff0017fba6ea7733059f795a98316a65032425d8b511aa0559297fc53358`
Gate: CLEARED TO FLASH, 2026-11-10 (50 gates; 45 reused; run step by step under the two-hour job limit, each reused pass one of this same build whose every input is byte-identical; every emulator step with the wild-read trap on). Source: commit `c326af5` (branch `v048`). Docs: `docs/coupled-emulator.md`, `docs/bounce-removal-plan.md`, `docs/flex-design.md` (v0.49).

Everything in v0.47, plus (each with the commit that adds it, so it can be taken out alone):

**STRT, LEN and LOOP as the DT2 has them** (impbox) on ONESHOT (STRT, LEN, LOOP) and STRETCH/REPITCH
(STRT, LEN): 0.00..120.00 with two decimals; the knob in fine steps with stock's acceleration (the
same steps as stock's fine FREQ knob, checked step for step), push + turn whole steps. The DSP plays
from exactly that place (before, only whole numbers reached playback). A new ONESHOT/STRETCH/REPITCH
starts at LEN 120.00. Commits `9c2105b` (the ColdFire: `smp_fine`, `fmt.c`), `dc28d49` and `956f900`
(the DSP reads the whole 16-bit word).

**THRES fixed** (Error Kit): threshold recording only started at THRES 0. THRES now follows the
meter's scale (its tick is where the take starts), and turning it while armed takes effect at once.
Commit `f3037bc`.

**KEYBOARD stays on through grid recording**: RECORD used to leave it off after a second press.
Commit `1451350`.

**A turned control's value shows under it for a second** on the sample pages, its p-lock's too
(impbox). Commit `dac55cb`.

**SLICE's keys play the slices as the DT2's do**: each key its own note, that note's slice (the
same as a trig with that note). Commit `f3037bc`.

**The RECORDER's text stays inside its boxes** (ON TRK, SAVED, +DRV FULL; R.LEN's MAX on one line).
Commits `0ad04d5`, `a1227d4`.

**BOUNCE's code is out** (`docs/bounce-removal-plan.md`). Old projects with a BOUNCE track still load:
the track plays nothing, its recorder trigs are kept in the pattern. Commits `5d1be6b`, `04b558c`.

**Gate:** new steps `fineswap` (STRT/LEN/LOOP's settings swap in and out byte for byte as tracks
change), `fineknob` (STRT's knob against stock's fine FREQ, step for step), `kbrec`, `rectext`,
`bouncegone`, and `thres`, the first step run on the ColdFire and the DSP together (the coupled
emulator, `scripts/emu_coupled.py`); the gate cache refuses another worktree's records (with a
negative control). The SLICE keys step checks the notes against stock OS 1.11's own for the same keys.

**Tests**
1. ONESHOT: turn STRT slowly: 0.00, 0.01, 0.02 ...; faster turns jump further; push + turn: whole
   steps. On a long sample the start moves by amounts you can hear.
2. LEN and LOOP the same; LEN at its top stops at 120.00, STRT at 0.00.
3. Switch to a WaveTone track: its knobs are as before (whole steps); back to the ONESHOT track: STRT
   is where you left it.
4. p-lock STRT on a step to a fraction (e.g. 1.79): that step plays from there.
5. RECORDER: THRES 10..30 with a sound over the tick: the take starts; THRES high: armed, turn it
   down: it starts.
6. KEYBOARD on, RECORD on and off twice: KEYBOARD still on.
7. A SLICE track, KEYBOARD: each key plays the slice a trig with its note would.
8. Everything from v0.47.

**Not verified on hardware:** the encoder's counts per detent (the emulator gives the knob the stock
path's counts); the DSP's real timing (the coupled emulator approximates it).

**Known issues**
- Copying a trigless trig doesn't take its SLD/SLEN with it (left as is: the fix wasn't worth the risk).
- An old project's LEN above 120 shows 127.00 until turned (it plays as 120.00, the whole sample).
- Everything listed for v0.47 except BOUNCE's.

## v0.47 — TUNED (the Monomachine's TUNE, a quieter preview, BOUNCE hidden)

`DN2mod_v0.47_TUNED_OS1.11.syx`
sha256 `dda3d00824daf42e62eb1c1797835d363b3af9e02db96169a025653d9f47857b`
Gate: CLEARED TO FLASH, 2026-11-09 (45 gates; 40 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit; every emulator step with the wild-read trap on). Source: commit `8d13498` (branch `v047`). Docs: `docs/flex-design.md`, `docs/bounce-removal-plan.md` (v0.48).

Everything in v0.46, plus:

**The Monomachine's TUNE** (SID, VO-6, WAVE, DDRW, DENS: knob H) reads -64..+63 as on the Monomachine,
0 in tune, instead of stock's percent text for the record it borrows; the whole knob is +-2 semitones,
32 a semitone. FUNC + turn moves to the next semitone the knob's way (-64, -32, 0, +33, +63: +32 is
between two knob steps); a plain turn is unchanged. PERC and the stock machines keep stock's text
(`fmt.c` f_mtune, mnm_tune_step).

**The TRIM preview 6 dB quieter.** v0.40 normalised takes to full scale, which put TRIM's preview 6 dB
over v0.37..v0.39's; the preview mix (`pvmix.asm`, `sampler/program.py`) is back at that level. The take
itself and its playback from its slot are unchanged.

**The RECORDER's INTO box smaller** (20 x 11), clear of the controls beside it.

**BOUNCE out of MACHINE SEL.** On the unit it recorded and never played back. Its code stays in this
build, so projects with BOUNCE tracks load and play as on v0.46; v0.48 removes it, and FLEX replaces it
(`docs/flex-design.md`).

**Gate:** `gate_cache.py` refuses a reuse record whose inputs lie in another worktree of the same
repository (a copied cache once reused another tree's unit tests); the SHARC runner's TRIM preview check
at the new level; `rectrig` checks TUNE's text and FUNC steps.

**Tests**
1. A Monomachine track: turn TUNE: -64..+63, 0 in the middle; FUNC + turn: -64, -32, 0, +33, +63, the
   pitch a semitone each step.
2. Record, TRIM, FUNC + YES: the preview is quieter than v0.46's (about half), still clear over the
   pattern.
3. The saved take plays from its slot at v0.46's level.
4. MACHINE SEL: no BOUNCE. An old project with a BOUNCE track loads and plays.
5. Everything from v0.46.

**Known issues**
- FASCIA is not in this build (it is being rebuilt as a one-voice machine).
- Everything listed for v0.46 except BOUNCE's, now out of the list.

## v0.46 — KEEPER (recordings into +DRIVE > RECORDED, long names)

`DN2mod_v0.46_KEEPER_OS1.11.syx`
sha256 `2dc196d8977de107d7b96fb4d87a18cc5a90d5a053678276e0803d84b2fba7c8`
Gate: CLEARED TO FLASH, 2026-11-09 (45 gates; 37 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit; every emulator step with the wild-read trap on). Source: commit `0a4e421` (branch `v046`). Docs: `docs/after-v045.md`, `docs/sampler.md`.

Everything in v0.45, plus:

**Recordings into +DRIVE > RECORDED.** A saved recording (RECORD NOW, or a BOUNCE take with FUNC + YES)
is saved into the project's pool as before, then copied into the +Drive library's RECORDED folder under
the name given on FILE NAME (`link.c` rs_poll, through `lib.c`'s send writer, now shared). The copy runs a
chunk a UI pass, only while nothing else loads, saves, switches, sends or loads to the project; the
library entry is written last, so a power cut leaves no entry or the whole one; then the slot is marked as
that library sample (as LOAD TO PROJECT marks it). Library full: the take stays in the pool and the
recorder's line says +DRV FULL. The slot changed during the copy: it stops. A send from the computer
during a copy is refused as busy (and the reverse). A +Drive that never held a library gets one, as a send
makes it; a library the firmware does not recognise (a superblock read but not checking: another
build's, or damaged) is left alone and the take stays in the pool. Recordings made before v0.46 are
untouched.

**Long names.** FILE NAME takes up to 35 characters for a recording (the library's), scrolls with << and
>>; RENAME in PROJECT RAM takes long names where the pool keeps them (else 7); a new folder's name up to
30. SAMP shows the first 7 letters. New recordings are still named REC + the slot (REC041): the DT2's
REC0000 counter would change how projects are stored, so it waits.

**Fixed:** BOUNCE's BUF read 0%..100% in the header (stock's text for the record it borrows); it reads
1..8, and that record keeps stock's text on every other machine (depaffect).

Gate: `link16`'s `recstore` (the take exact on the +Drive, under its whole name, in RECORDED; a power cut
after every pass; the slot changed mid-copy; no room; a send's BEGIN mid-copy refused; an unrecognised
library left alone; a blank +Drive given one); `rectrig` 43 checks (BUF's text); the wild-read trap
(`emulib/lowtrap.py`) in every emulator step.

**Tests**
1. Record (FUNC + VOICE, RECORD NOW), TRIM, name it with a long name, YES: it plays from its slot; +DRIVE
   browser > RECORDED: there, under the whole name, shown loaded.
2. A new project: load it from RECORDED: it plays.
3. A BOUNCE take saved with FUNC + YES lands in RECORDED the same way.
4. PROJECT RAM > RENAME with a long name: SAMP shows its first 7 letters.
5. A BOUNCE track: turn BUF: the header reads 1..8.
6. Everything from v0.45.

**Known issues**
- The copy to RECORDED is unproven on hardware.
- BOUNCE recording itself is unproven on hardware (a tester saw it record nothing on v0.45): next, the
  emulator runs the ColdFire and the DSP together so the whole path is tested.
- The name's default stays RECnnn, not the DT2's REC0000.
- Everything listed for v0.45.

## v0.45 — ROOMIER (BOUNCE fixed, a bigger +Drive library, SELECT UNUSED)

`DN2mod_v0.45_ROOMIER_OS1.11.syx`
sha256 `02e4a35ccc66a4f244a21d4676740af7822105482581d81762c26c63075b4542`
Gate: CLEARED TO FLASH, 2026-11-08 (45 gates; 40 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `6555a93` (branch `v045`). Docs: `docs/after-v045.md`, `docs/rectrig.md`, `docs/sampler.md`.

Everything in v0.44, plus:

**Fixed: v0.44's freeze with BOUNCE.** Picking BOUNCE in MACHINE SEL froze the unit, and a project
holding a BOUNCE track froze it at every power-on: the label lookup (`pages.py` wr_label) chose
the Monomachine's label table by range, so BOUNCE (kind 13) read past its end and walked address
0x000000EE as a list. The emulator reads that low memory as zeros, which hid it. Each Monomachine
kind is now tested by name; every other kind gets the stock names. BOUNCE is back in MACHINE SEL;
projects saved with BOUNCE tracks load again. A unit stuck on v0.44: FUNC held at power-on, TRIG 2
(EMPTY RESET); the +Drive is safe; then flash v0.45.

**The +Drive library holds 16,384 samples** (was 2,048): an extension below the library, read as
it is, made by the first sample past 2,048; the room search sorted (one pass); the browser's
ticked count walks only the ticked entries (at 16,384 it lagged the keys); the import page reads
the size from the unit; ERASE MOD DATA erases the new region too.

**SELECT UNUSED** (PROJECT RAM, as on the DT2): FUNC + YES → PROJECT RAM → RIGHT → SEL UNUSED
(last in the menu) ticks every loaded sample no kit's SAMP and no SAMP lock in the 128 patterns
uses; UNLOAD n? empties those slots.

**Recorder trigs on the [TRIG] LEDs** while the BOUNCE REC panel is open: a recorder trig red, a
one-shot yellow (dim when spent), the playing step white, the rest dark. Closed: stock's LEDs.

**Fixed:** SAMP scrolled past the last loaded sample (or onto OFF) kept playing the last one: the
OS glides every knob and the "LFO steps through your samples" code took the glide for an LFO.
SAMP and SLCE never glide now; an LFO on SAMP still steps.

**Removed:** PING (the filter), to make room. Sounds saved with PING load with Multi-Mode; RING
becomes Multi-Mode's resonance (check the level). FASCIA, built for this release, is out of the
firmware (kept on the branches `fascia-saved` and `fascia-opt-wip`) until it is lighter.

Gate: `machines` (a power-on with every machine of ours on the tracks, each track drawn, and all 18
rows of MACHINE SEL's own list picked, on a snapshot booted on this build, with a trap on any read
below 0x40000000 by our code: it fails v0.44); the same wild-read trap in every emulator step; `unused`
(SELECT UNUSED); `rectrig` 41 checks (the LEDs); `samplist`/`slides` (SAMP never glides).

**Tests**
1. MACHINE SEL → BOUNCE: the page draws, no freeze. Save, power off and on: it boots.
2. SAMP on a ONESHOT track with a few samples loaded: scroll past the last and play trigs: silence.
   Scroll back: each one plays.
3. PROJECT RAM → SEL UNUSED: only samples no pattern uses are ticked; UNLOAD n? removes just those.
4. BOUNCE REC panel open: recorder trigs red, a one-shot yellow, the playing step white; closed:
   normal LEDs.
5. +DRIVE browser: tick, FUNC + YES held previews, LOAD TO PROJ, MOVE SELECTED: as quick as before.
6. Send samples past 2,048 to the library: they keep going; reboot: all there.
7. Everything from v0.44 (BOUNCE recording, recorder trigs, QREC/QPLAY).

**Known issues**
- BOUNCE recording itself is unproven on hardware; the take's start against the step unverified.
- Back on an older firmware with more than 2,048 library samples, those past 2,048 are hidden, and a
  new send there may reuse their space.
- SELECT UNUSED doesn't see sound locks from the preset pool or the clipboard.
- The LED colours at each LED INTENSITY are unchecked on hardware.
- Preset pool trig locks don't work with the mod's machines yet.

## v0.44 — BOUNCE (Octatrack-style recorder trigs into a playing buffer)

`DN2mod_v0.44_BOUNCE_OS1.11.syx`
sha256 `6b912546525ef2a4bf6fba3268a1fd553883ba6f6340e6f4e60fe3680b0f3166`
Gate: CLEARED TO FLASH, 2026-11-07 (44 gates; 38 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `f4b03a2` (branch `rec-v2`; the first v0.44 builds, gated with the version still 0.43 compiled in, were never published). Docs: `docs/rectrig.md`, `docs/rec-v2-design.md`, `docs/sampler.md`.

Everything in v0.43, plus:

**BOUNCE**, the seventh sample machine (owner, NiKo and depaffect on v0.41's REC trigs: "none of
this is working"). A BOUNCE track records into its own buffer on recorder trigs and plays it:
- **BUF** (knob D) picks one of 8 buffers, 1..8; each has two halves, so a new take records while
  the last one plays. Two BOUNCE tracks on one BUF: one records, both play.
- **FUNC + VOICE**: the BOUNCE REC panel. **[TRIG 1..16]** places or removes a recorder trig on
  that step (a 4 x 4 grid shows the page; PAGE turns it); **FUNC + [TRIG]** a one-shot (records
  once, then spent). The trigs are the pattern's, saved, copied, pasted and undone with it, and
  fire from the track's own step whether or not a note trig is on it.
- At a trig the take starts (SRC/CHAN, R.LEN steps at the tempo, MAX = the pattern) into the idle
  half; when it ends the track switches to it at the next **Q.PLAY** boundary (PLEN by default).
- The track plays its buffer as STRETCH does: the take fitted to its steps, so a loop taken at 120
  stays in time at 100. STRT, LEN, PLAY as on STRETCH.
- **YES YES** re-arms spent one-shots; **FUNC + YES** saves the playing take into the next empty
  pool slot and the +Drive's RECORDED (SAVING, NORMALIZING, TRIM, FILE NAME, ASSIGN).
- **Q.REC**: a manual RECORD NOW waits for the next boundary while the sequencer plays.
- The status line says what happens: EMPTY, n TRIGS, REC, NEXT, PLAYS, and why a take was
  refused (MANUAL REC, NO ROOM, NO BUFFERS, NO +DRIVE POOL).

Also: **CHAN** has its own L/R icon on every RECORDER; FILE NAME's UP/DOWN scroll the character at
the cursor (held, they repeat). v0.41's REC trigs, the two ARM knobs and the REC TRIGS page are gone.

Gate: `rectrig` (37 checks: trigs, one-shots, refusals, QREC, QPLAY, the store through SAVE/LOAD,
the handover to a slot, the panel's keys, the CHAN icon's knob, FILE NAME's keys); the SHARC
runner's `rec` part (a take into a buffer half, its directory entry, played back bit-exact).

**Tests**
1. New project, T1 BOUNCE, FUNC + VOICE, SRC IN (or MAIN with something playing), [TRIG 1],
   PLAY: the line reads REC, then PLAYS, and T1 plays the loop on its note trigs.
2. R.LEN 4 at 120 BPM, then slow the tempo: the loop stays in time.
3. FUNC + [TRIG 5]: a one-shot records once; YES YES arms it again.
4. FUNC + YES: the take lands in the next empty pool slot and in the +Drive's RECORDED.
5. Two BOUNCE tracks on BUF 1: one with the trig, both play it.
6. A plain RECORDER on an ONESHOT track: knob B moves the L/R icon; a manual take as before.
7. Everything from v0.43 (128 folders, lighter Monomachine machines).

**Known issues**: a v0.41 pattern's REC 1 / REC 2 locks show as recorder trigs on a BOUNCE track
and are ignored elsewhere; one recorder (a trig on one buffer while another's take runs cuts that
take); buffers are off in a project with saved samples in SAMP 124-127 (from v0.32 or older); the
LEDs don't show recorder trigs (the panel's grid does); every sample machine with SAMP past the
pool's last loaded slot (or OFF) keeps playing the last sample it had (the DSP skips the lookup and
leaves the voice's entry; the fix is v0.45's); an LFO on SAMP or SLCE doesn't step through the
loaded samples yet; preset pool trig locks don't work with the mod's machines yet. Unverified on
hardware: the take's start against the step, by ear.

## v0.43 — ROOM (128 +Drive folders; the Monomachine voices a quarter to a third lighter)

`DN2mod_v0.43_ROOM_OS1.11.syx`
sha256 `4089df39f689ff6382a415a1b830b1681f256c638ef9b8e5abc09e3a955920e0`
Gate: CLEARED TO FLASH, 2026-11-07 (44 gates; 37 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `b0e605a` (the gate's scripts `0253d54`). Docs: `docs/dsp-cost.md`, `docs/emu-speed.md`, `docs/drive-storage-research.md`.

Everything in v0.42, plus:

**128 +Drive library folders** (Wolljamin: the import page's "command 30: refused"): the library
held 64 folders and refused the 65th. It holds 128 now; folders inside folders work past 64 too
(a folder's parent is kept for parents under and over 64). Folders 64..127 live in their own
sectors beside the settings sector, made the first time one is needed; an older library reads
exactly as it was, and an older build reads this one's first 64 folders. ERASE MOD DATA clears
them with the rest. The import page (the patcher site) lists past 64.

**Lighter Monomachine machines**: the render scratch every Monomachine voice reads and writes
through its block (the decimator's input, SID's phases, the coefficients, DPRO's buffers) moved
from L2 to L1, the DSP's fastest memory; the bookkeeping stays in L2. The same instructions,
every output word the same (the SHARC runner: every block of every run bit-exact to the model,
and the garbage fill covers the new area). Per voice, a block (`docs/dsp-cost.md`): SID 36 %
lighter, VO-6 32 %, DENS 30 %, WAVE 30 %, DDRW 25 %.

**The gate, faster**: the boot steps run without the emulator's per-instruction counting hook
(`docs/emu-speed.md`): the machine's whole memory and registers are identical with and without
it at 700M instructions, and the boot step takes 21 minutes instead of 33.

Gate: `test_libtree` (the 128-folder model and lib.c as the model), link16 `nest` (folders to
127, the 128th refused, parents past 63, HI sectors written, a power cut after every sector,
both TREE pages), `erase` (the HI region trimmed exactly), `drive`; the SHARC runner's `mnm`
and `garbage` parts on the new scratch.

**Tests**
1. Import a pack with more than 64 folders, or keep making folders: no "command 30: refused"
   until 128.
2. Reboot: every folder and sample where it was; folders inside folders kept.
3. A busy pattern with SID, VO-6 and DDRW voices: hold FUNC on a Monomachine page and compare
   the load meter with v0.42's.
4. Everything from v0.42 (Machinedrum voices clean on a machine change, GRID/SLICE menus, the
   REC trig reasons).

**Known issues**: the REC trigs of v0.41 are being redesigned (`docs/rec-v2-design.md`): a REC
lock fires only on a step that has a note trig, and the two ARM knobs confuse; until then, put
a note trig on the step. One recorder (a REC trig while the other buffer records cuts that
take); buffers are off in a project with saved samples in SAMP 124-127 (from v0.32 or older);
an LFO on SAMP or SLCE doesn't step through the loaded samples yet; preset pool trig locks don't
work with the mod's machines yet. depaffect's report (no level on MAIN, FUNC + YES preview
silent, v0.42) is open: unverified on hardware.

## v0.42 — LEAN (lighter Monomachine machines, clean Machinedrum voice changes)

`DN2mod_v0.42_LEAN_OS1.11.syx`
sha256 `8a8be7ac51e24c3f2b4394e1e1cabc10f3a8847f17c4223eb96836f114027410`
Gate: CLEARED TO FLASH, 2026-11-06 (44 gates; 38 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `71c7222`. Docs: `docs/mnm-recode.md`, `docs/rectrig.md`.

**The owner's exception of v0.40 and v0.41 has ended.** This build changes the DSP, and test_mnm's
366 Monomachine reference cases run again in the gate, in full: all pass.

Everything in v0.41, plus:

**Lighter Monomachine machines**: DDRW, SID, DENS, VO-6 and DPRO WAVE re-coded for this DSP (the
loops' values kept in registers, the fixed-point multiplies the Monomachine's own). Per voice, DSP
instructions: DDRW 16,021 to 11,684, SID 18,802 to 14,144, DENS 17,784 to 14,102, VO-6 20,171 to
16,608, WAVE 8,072 to 6,843. Every output word is identical to v0.41's (1,098 runs: the 366
reference cases and two variants each, knob changes mid-note).

**DDRW's bit reduction exact**: at heavy BR (around 112) it rounded one step differently from a
Monomachine (three reference cases at 44 dB). It now does the Monomachine DSP's one fixed-point
multiply: all 366 match (those three now 115 dB).

**Machinedrum voices start clean**: a voice that last played another machine kept that machine's
state (a ringing PI-RS's, say) into its next note: the rimshot-like clicks on PI-HH and the loud
spikes every few voices. On a machine change the voice's state, and for the P-I and VO-6 machines
their delay area, are cleared, and the host part runs again after the start: every switch is now
bit-identical to a fresh voice (every MD machine, `md_identity` VOICE 34/34). The Machinedrum sample
reader re-coded the same way, output identical.

**Fixed**: the GRID random-locks screen stayed over other pages, and YES reopened it on another
track (NiKo); GRID and SLICE menus now close on a track change or when their page is gone. A REC
trig that recorded nothing gave no reason (NiKo): the REC TRIGS view shows BUFS OFF, MANUAL REC,
NO ROOM or NOT ARMED for a few seconds.

Gate: `test_perc_live` (a voice changing machine plays as a fresh one; host words the same on the
first and a later note), `alloc` (the menus let go, with a negative control), `rectrig` (the reason
shown), test_mnm in full.

**Tests**
1. A busy pattern with a few SID, DDRW, VO-6 voices: hold FUNC on a Monomachine page and compare
   the load meter with v0.41's.
2. The PI-HH / PI-BD / TRX-CP pattern that spiked: no clicks or spikes, PERC on any voice count.
3. GRID random locks: open it, go to another page or track, YES: it stays closed.
4. A REC trig on a track with buffers off: the REC TRIGS view says BUFS OFF.
5. DDRW with BR1 or BR2 near the top: the steps sound as before.
6. Everything from v0.41 (rec trigs, QPLAY/QREC, slides).

**Known issues**: one recorder (a REC trig while the other buffer records cuts that take); buffers
are off in a project with saved samples in SAMP 124-127 (from v0.32 or older); an LFO on SAMP or
SLCE doesn't step through the loaded samples yet; preset pool trig locks don't work with the mod's
machines yet.

## v0.41 — LOOP (REC trigs, two looping buffers, QREC / QPLAY, slides on our machines)

`DN2mod_v0.41_LOOP_OS1.11.syx`
sha256 `c8a3421962bfe3c4eaa8dc1d61b25ac60c7746a16ec21242114d1a6d87df703f`
Gate: CLEARED TO FLASH, 2026-11-06 (44 gates; 38 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit; with the owner's exception, below). Source: commit `0079833`. Docs: `docs/rectrig.md`, `docs/slides.md`, `docs/overbridge.md`, `docs/user-reports.md`.

**The gate's one exception (owner, 2026-11-05)** still applies: this build's DSP program is
v0.40's, byte for byte (v0.41 changes only the ColdFire), so test_mnm's 366 Monomachine reference
cases are replaced by the byte-identity proof as in v0.40. It ends with v0.42, which changes the DSP.

Everything in v0.40, plus:

**REC trigs** (the Octatrack's recorder trigs): FUNC + VOICE (the RECORDER) over any track, hold a
step and turn **H**: OFF / REC 1 / REC 2, four detents a choice (inverted and labelled TRIG, as a
p-lock). That step records the RECORDER's SRC and CHAN (IN, MAIN, any track) for R.LEN steps at
the tempo (MAX: the pattern's length). Any track, any machine; a trigless lock trig records
without playing a note. The REC lock is a third record beside SLD/SLEN (saved, loaded, copied,
pasted, cleared with them).

**Armed per track**: RIGHT on the RECORDER for the **REC TRIGS** page (the pages now 1/2 and 2/2),
H with no step held: **OFF** (the default: a REC trig records nothing), **ONCE** (the next one
records, then OFF again, the buffer keeps that take looping: the Octatrack's one-shot) or **ON**
(every pass). The page shows both buffers (EMPTY, REC, NEXT, PLAY and each take's seconds), the
active track's REC trigs as a 4 x 4 grid (REC 1 filled, REC 2 open), Q.REC, Q.PLAY, R.LEN, ARM.

**Two buffers, REC 1 and REC 2** (SAMP 124 and 125): play them on any sample machine's track. RAM
only, as the Octatrack's: not saved, gone at a project change or power off. A take records into
the buffer's other half, so the loop keeps playing while it records.

**QPLAY** (default PLEN): a new take is heard from the first boundary after it has finished, so a
loop never plays half a take; OFF hears it as it records. **QREC** (default OFF): with the
sequencer playing, RECORD NOW (YES) waits for the next boundary (WAITING; YES or NO cancels).
Boundaries every 1, 2, 4, 8, 16, 32 or 64 steps, or PLEN (the pattern's start).

**Slides on our own machines**: TUNE, LEV, STRT, LEN and LOOP on the sample machines; the
Machinedrum machines' controls their sound follows mid-note (measured per machine on the
bit-exact model); PERC's track effects. **SLEN**: four detents a choice.

**Fixed**: NORMALIZING sat for minutes then went back to the recorder (the screen gave up on a
save that was still moving; the take was fine). The SLICE menu opened over a project save on
SLICE/GRID tracks (YES while SAVING or its message). A manual recording into a crowded recording
area could run into the next recording's memory until a restart (now clamped to the room found).

**Overbridge**: a new gate step proves no byte the mod changes lies in an instruction
Overbridge's audio path can run (1,907 instructions followed, none patched). Use Overbridge
2.26.10 or later (the first for OS 1.11); the hardware checklist is in `docs/overbridge.md`.

Gate: `rectrig` (22 checks), `slides` (own machines), `question` (YES on SAVING and its
message), `recorder`/`recflow` (the NORMALIZING watchdog), `overbridge` (static, with a negative
control).

**Tests**
1. A pattern playing, SRC MAIN: RECORDER, hold step 1, H to REC 1, R.LEN 16; RIGHT, H to ONCE.
   Another track on ONESHOT, SAMP REC 1, a trig on step 1: after a bar the loop plays, and keeps
   that take.
2. QPLAY OFF: you hear it as it records. QPLAY PLEN: it switches cleanly at the pattern's start.
3. QREC 16, YES while playing: WAITING, then it starts on the bar.
4. A sample track, a trig with SLIDE and a TUNE lock: the pitch glides.
5. A SLICE track, FUNC + SETTINGS, YES, YES again while SAVING shows: no slice menu.
6. Record something long, then FUNC + YES at once: NORMALIZING finishes, TRIM shows.
7. Overbridge (2.26.10+): the Digitone II shows online; main and track streams play.
8. The v0.40 list still.

**Known issues**
- One recorder: a REC trig while the other buffer records cuts that take.
- The buffers are off in a project with saved samples in SAMP 124-127 (from v0.32 or older):
  those slots keep playing them.
- DDRW at heavy bit reduction rounds a step differently from a real Monomachine (fixed in v0.42).
- An LFO on SAMP or SLCE doesn't step through the loaded samples yet.
- Preset pool trig locks don't work with the mod's machines.
- Unverified on hardware: a take's start against its step, by ear; Overbridge with the mod
  (`docs/overbridge.md`).

## v0.40 — NEST (folders inside folders, SLICE reads, normalised recordings, slides through copy/paste)

`DN2mod_v0.40_NEST_OS1.11.syx`
sha256 `a3e59afcdc7319093a58a3e653f839a021b87dd5d156c174212da726beeabf74`
Gate: CLEARED TO FLASH, 2026-11-06 (42 gates; 37 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit; on the rebuilt bench, which reproduces v0.39's gate record step for step; with the owner's one exception, below). Source: commit `f8af1091`. Docs: `docs/sampler.md`, `docs/user-reports.md`, `docs/erase-mod-data.md`.

**The gate's one exception (owner, 2026-11-05).** The workspace that held the test bench was
replaced on 2026-11-05 and the bench was rebuilt (github.com/De-Pattern/dn2mk2-bench, private):
the same emulator commit, snapshots and SHARC runner, proven by replaying v0.39's gate (every
step matches its record). The Machinedrum references were regenerated from the MD's own DSP code
and accepted. The Monomachine references are not yet accepted (3 of 366 DDRW cases differ by one
rounding step; see known issues), so test_mnm's 366 reference cases did not run on this build.
In their place the gate checks that the DSP program (section 7), `src/dnfw/mnm` and
`test_mnm.py` are byte-identical to v0.39's (`dbbe804`), which passed all 366. The exception
ends with the first build that changes the DSP program.

Everything in v0.39, plus:

**Folders inside folders on the +Drive** (six levels): the browser goes in and out level by level
(NO goes up), LOAD TO PROJECT / LOAD TO TRK work from any level; a folder row counts its own
samples; the import page makes, fills and deletes nested folders (link 17 paths, 30 FOLDER IN,
31 TREE). Folders imported flat by older versions stay flat. Gate: `drive` (emu_drive_nest),
link16 `nest`, unit tests (libtree model, web tool).

**SLICE said CANNOT READ IT** on a sample it could play (S1): the read's 2-minute limit was compared
signed, so a fresh read looked expired. Now compared correctly, and the SLICE/GRID menus wait for
a readable sample and retry instead of giving up. **LINKED / UNLINKED** start and end points as the
DT2's (knob A, LINKED by default). The transport (PLAY/STOP/RECORD) reaches the sequencer while
the menu waits. Gate: `slice` (slicebusy: menus under link work, both project switches, 21 attempts
with 10 refused reads, LINKED).

**SAMP / SLCE p-locks played the wrong sample or slice**: a lock was taken relative to the track's
own; it now plays exactly the sample and slice locked. Gate: unit tests, `keepsamp`.

**Slides through copy and paste**: SLD/SLEN travel with copy, paste and undo (trig, page, track);
a track clear frees them with the track's stock locks; a paste never takes a lock record a stock
parameter still needs. Gate: `slides` (the five paste sites, a full-table paste).

**The playhead**: the TRIM preview's playhead follows the audio and goes at release; on the sample
and SLICE/GRID pages the playhead follows the newest note's voice at once (was the lowest
position, a step late). Gate: `recflow`, `samplist`.

**Recordings normalised to full scale** as the DT2 and Octatrack: any take that is not all zero
comes up to full scale, never clipping (was -6 dBFS since v0.30); a recorded silence becomes a
noise source. Gate: link16 `norm` (-70 dBFS take, all-zero take).

**ERASE MOD DATA** (paQ's TRIM ERROR, E1): it waits for an idle card, retries, shows a percentage,
and can be paused and resumed. **The +DRIVE cursor moving by itself** (Pablo, C1): the browser's
knob ignores encoder jitter. **RECORDER SRC and CHAN**: four detents a choice. **DIRECT JUMP**:
every cue switches at the next step boundary, even fired fast. **SYN held**: long values have room
(32-byte buffers). "MOD 0.40" on screen.

**Tests**
1. +DRIVE: make a folder inside a folder (import page), browse into it on the DN2, LOAD TO PROJECT
   from it, NO back out level by level.
2. SLICE a sample right after loading it: no CANNOT READ IT; LINKED moves start and end together,
   UNLINKED each on its own.
3. Lock SAMP (or SLCE) on a trig: that exact sample (slice) plays.
4. A track with slides: copy a trig, a page, the track; paste elsewhere: the slides come along;
   clear the track: they go.
5. RECORDER: record something quiet: TRIM shows it at full level, not clipped; the TRIM playhead
   moves while previewing.
6. RECORDER: SRC and CHAN step one choice per four detents.
7. DIRECT JUMP on: tap pattern changes quickly; each switches on the next step.
8. ERASE MOD DATA (only with a backup): a percentage, and it finishes, or pauses and resumes.
9. The v0.39 list still.

**Known issues**
- DDRW at high bit-reduction settings (BR around 112) can round one step differently from a real
  Monomachine: the model floors sample x X49 in float32 where the DSP floors the exact product
  (43-44 dB match on 3 of 366 reference cases; since v0.26). To be fixed in the next build that
  changes the DSP program.
- An LFO on SAMP or SLCE doesn't step through the loaded samples yet.
- A looping voice's playhead can jump back early on screen (the sound is right).
- The +Drive library holds up to 2,048 samples and 64 folders.
- An unsaved NEW project's recording goes with it on a LOAD without saving.
- Preset pool trig locks don't work with the mod's machines.
- The +DRIVE preview level unchanged.

## v0.39 — SLIDE (parameter slides, whole recordings, +DRIVE identity and keys, erase, his animation)

`DN2mod_v0.39_SLIDE_OS1.11.syx`
sha256 `cfb66854200e93e7e6a348be7e29980b3d36241c79673775b1aa1a1ae221fd10`
Gate: CLEARED TO FLASH, 2026-11-03 (42 gates; 37 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `dbbe8042`. Docs: `docs/erase-mod-data.md`, `docs/sampler.md`, `docs/user-reports.md`.

Everything in v0.38, plus:

**Recordings kept only their first moment** (paQ, the owner; MAIN, a track or the input; the
take its full length, a burst then flat, saved that way). The DSP's recorder took words 2..4
of every new command as its source, channel and threshold (v0.15..v0.38); v0.38's count fix
sends a check (CMD_VERIFY) at every take's start, which set IN R, threshold 0: 96 frames of
the source, then the empty input. Now only the recorder's commands (ARM, NOW, STOP, MONITOR,
ARM_PLAY) set them. Gate: SHARC `recwhole` (six takes: MAIN, TRK3, IN; NOW and ARM at THRES 0
and 60; the link's traffic while recording; hiss, DC, 50 Hz hum, MAIN's tail; every frame its
source's, start to end; fails on v0.38's code).

**THRES 0 started on hum or a tail** (the owner): v0.38's floor fell to the quietest block.
Now it learns over 48 blocks (their loudest, x4; nothing starts while learning), then follows
the noise at most -26 dB/s, +6.5 dB/s.

**+DRIVE marked look-alike samples as one slot** (the owner's screenshot: six rows ">A003",
all previewing slot 3, none loading). The match went by length, format and the name's first
characters. LOAD TO PROJECT now records the copied sample's identity in the directory page
(kept by the pool lists); only that slot matches; slots without one match nothing. Gate:
link16 `lib` (7 of its 12 new facts fail on v0.38).

**+DRIVE keys**: held UP/DOWN repeat (lists and the action menu), FUNC + UP/DOWN a page, the
knob turned while pushed a page a detent; D's push stays in +DRIVE; NO goes up. **Long names**:
head...tail (the extension dropped), the selected row scrolls (1 s, 5 chars/s, 1 s, again),
moved off it head...tail again. Gate: `drivenav`. The preview level is unchanged (the runner
cannot model the master path; the owner unsure it needs changing).

**Parameter slides**: SLD and SLEN on TRIG page 2 (lock ids 200/201); a locked parameter ramps
to its lock over SLEN. Off, every frame and the lock table's SAVE/LOAD are stock's. Gate: `slides`.

**ERASE MOD DATA**: the sample browser's top, +DRIVE, RIGHT; two questions; erases exactly the
mod's four +Drive regions (pool, pool lists, settings, library) with stock's TRIM, headers
first, then reads back. Link command 28 and the import page do the same. Gate: `erase`.

**s!Rwa²'s own start-up animation** (his 44 frames, 38 distinct; 160 ms, then 80 ms; the last
holds), replacing v0.37's redraw. **The mod's version**: "MOD 0.39" over the last start-up frame,
"MOD v0.39" at the browser's top, from `VERSION`; Elektron's OS version untouched.

**Tests**
1. RECORDER, SRC MAIN, a pattern playing: record a few seconds; TRIM shows the whole waveform;
   it plays back whole, on a track too.
2. The same with SRC a track, and IN.
3. ARM at THRES 0 with nothing playing, and with a reverb tail dying: it waits for real sound.
4. A pack with look-alike names: LOAD TO PROJECT one; only it shows its slot; the others
   preview as themselves and load into their own slots.
5. +DRIVE: hold DOWN; FUNC + DOWN; turn the knob pushed in; long names start...end, the
   selected one scrolls.
6. A locked trig with SLD on: it glides over SLEN.
7. Start-up: his animation, "MOD 0.39" at the end; "MOD v0.39" in the browser.
8. ERASE MOD DATA: NO at either question erases nothing (YES YES only with a backup).
9. The v0.38 list still.

**Known issues**
- Copy/paste doesn't carry slides (a page paste can drop a track's slides): fixed in v0.40.
- The TRIM preview's playhead does not move: fixed in v0.40.
- The +DRIVE preview level unchanged (reported ~12 dB over the same sample on a track).
- An unsaved NEW project's recording goes with it on a LOAD without saving.
- Preset pool trig locks don't work with the mod's machines.
- ERASE MOD DATA's duration on a unit is unmeasured; never seen on hardware.

## v0.38 — JUMP (Direct Jump, per-project pools, silent samples fixed)

`DN2mod_v0.38_JUMP_OS1.11.syx`
sha256 `2ae262f766727f88ea0c2014c0e06a5a9115cbff9c876d961b05bab490ffef48`
Gate: CLEARED TO FLASH, 2026-11-02 (39 gates; 33 reused, each a pass of this same build whose every input is byte-identical, run step by step under the two-hour job limit). Source: commit `7c480efd`. Docs: `docs/jump.md`, `docs/project-pools.md`, `docs/user-reports.md` (T1-T4, blskk B1/B2).

Everything in v0.37, plus:

**New samples silent until a restart** (depaffect, ptkrm, \x0x/; since v0.33). The DSP plays a
pool slot only below the directory's count, and only the whole directory (power-on, a project
load) carried the count; a live add or a recording sent its frames and entry only. Since v0.33
both go into the first empty slot, which in a pool with no gaps is past the count. Now the
count follows every live entry, and a recording is covered while it records. MAIN recordings
were recorded all along (the owner: meter, waveform and the TRIM preview all have the mix);
they played back silent for the same reason. Gate: link16 `live` (22 LOAD TO PROJECTs and 3
recordings in a row, each must play by the DSP's rule; fails on v0.37's code) and the SHARC
runner's `mainrec`.

**Direct Jump**: PTN held + YES on, + NO off (the title bar says so), kept in its own +Drive
sector (0x6FF000). A pattern cued with PTN + TRIG while playing switches at the next step and
carries on from the playing pattern's position (each track's, wrapped by its new length), as
Elektron's Direct Jump. Off: the sequencer is stock's on every tick. Chains, songs and program
changes keep stock's change at the end.

**Per-project sample pools**: each of the 128 projects has its own list of the pool's samples
(+Drive 0x6D0000..0x6E02FF, two checked copies each, power-loss safe). NEW starts empty;
projects made before keep today's pool (the legacy list) until changed; changes are written
at once; during a switch a track is silent until its own sample is whole, never another's.
The first power-on copies today's directory as the legacy list and writes nothing in the pool.

**THRES 0** (blskk): ARM at 0 learns the input's noise and starts on sound about 12 dB above
it (never below -60 dB); 1..120 are the DT2's threshold, started when exceeded.

**A crash on a SLICE or GRID track in KEYBOARD mode** with a chord memory of more than 8 notes
(our key-notes buffer was freed back to the heap). Found while chasing blskk's arp report; the
UI fuzz now drives the arp, KEYBOARD modes and 12-note chord memories.

**Tests**
1. Record a few samples, and LOAD TO PROJECT a few from +DRIVE: each plays at once.
2. RECORDER, SRC MAIN, a pattern playing: the recording plays back.
3. PTN + YES (DIRECT JUMP ON); cue a pattern while playing: it switches at the next step, in
   time. PTN + NO: the change at the pattern's end, as stock.
4. Two projects with different samples: LOAD one, the other, back: each its own pool. NEW:
   an empty pool.
5. Power off and on: the same project with its own pool (first check this on hardware).
6. ARM at THRES 0 with nothing playing: it waits; play something: it records.
7. The v0.37 list still.

**Known issues**
- A recording made in a NEW project that was never saved goes with it when another project is
  loaded, like its patterns: save the project to keep it.
- The TRIM preview's playhead does not move (the audio plays).
- The start-up animation is v0.37's redraw; s!Rwa²'s own frames come in v0.39.
- blskk's arp + note edit crash is not confirmed to be the chord-memory one.

## v0.37 — INTRO (the start-up animation, DDRW lighter, MAIN resampling)

`DN2mod_v0.37_INTRO_OS1.11.syx`
sha256 `dfd503d8816ad498eea953482984610edb4af239f4a5aa93c5448c6182a07ea0`
Gate: CLEARED TO FLASH, 2026-11-01 (36 gates; 15 reused, each a pass whose every input is byte-identical). Source: commit `cf809997`.

Everything in v0.36, plus:

**A start-up animation, a redraw based on s!Rwa²'s design** (made from his preview with another AI, not his file; his own frames come in v0.39): 59 frames in place of the
stock intro's, at the artist's own timing (`src/dnfw/bootanim.py`, the frames with the
credit in `bootanim_dn2mk2.json`). Two new gate checks: the boot from reset shows its
first frame, and a run of the whole intro compares every frame shown with the artist's
(all 59, in order, none wrong).

**DDRW lighter**: it skips the half of its work whose weight is exactly zero (15/16 of every
octave), with the same output. DDRW chords: 3 voices (from 2).

**Resampling MAIN gave an empty sample** (the owner). The recorder read the main mix's buffer
while our code runs, when it is still empty (it is whole only at the master mix). pvmix
now copies the mix there, before the preview goes in, and the recorder's MAIN reads the
copy. The SHARC runner checks the copy is the mix as it came in.

**The sample preview 6 dB down** (FUNC + YES, +DRIVE, the recorder's TRIM). It was much
louder than the track (\x0x/, paQ). It now plays at the level of a sample track at its
default VOL and LEVEL.

**Polyphonic sample playback** (not new; it has been there since the sample machines rode
the DN2's voice allocation, and the owner heard it on v0.35). Sample tracks play chords
like FM tracks. Checked for this build on the DSP: four-note chords on ONESHOT and WERP,
four voices sounding, each its own note, exact against the model; SLICE at NOTE plays
four slices at once, each voice the same as its slice played alone. The gate's chord check
will cover sample machines from v0.38. Voices are shared by every track; dense sample
chords beside PERC and Monomachine tracks use up DSP time fastest.

**Tests**
1. Power on: the new animation plays to its end, then the UI as usual.
2. A DDRW chord (dynamic allocation): three notes sound; a fourth drops out cleanly.
3. RECORDER, SRC MAIN (L+R), with a pattern playing: the recording holds the mix.
4. FUNC + YES preview in +DRIVE: about as loud as the same sample on a track.
5. A chord on a ONESHOT, WERP or SLICE track (voices set to more than one): every note
   sounds.
6. The v0.36 list still: four-note chords on SID / VO-6 / DENS / DPRO WAVE.

**Known issues**
- DDRW: three voices at most.
- A P-I or VO-6 voice sometimes going bad on some units: still under investigation (the
  import page's Diagnostics).

## v0.36 — VOICES (more Monomachine voices, voices stolen cleanly)

`DN2mod_v0.36_VOICES_OS1.11.syx`
sha256 `8027709cc26236356acb50291726f510d6c8b59e9781aef2456a6c39169ce135`
Gate: CLEARED TO FLASH, 2026-11-01 (34 gates; 10 reused, each a pass whose every input is byte-identical). Source: commit `1f294618`. Docs: `docs/user-reports.md` (DELTA-02 / M2).

Everything in v0.35, plus:

**Only two voices on a Monomachine track** (misterairplane, the owner). A fixed allowance from
v0.26 capped the Monomachine voices whatever the DSP's real time: 2 SID / VO-6 / DENS, 1
DDRW, 4 WAVE, the oldest notes silenced past it. It came before the DSP-time guard (v0.27),
which measures the frame; now the guard alone decides. Measured in the gate (four-note
chords, the clock charged by memory as on the chip): **SID, VO-6, DENS and WAVE 4 voices,
DDRW 2** (one DDRW voice is about a fifth of a frame).

**A voice that doesn't fit is stolen, not chopped.** Before, a voice left out for time was
tried again the next block and could flicker in and out. Now, left out twice in one note, it
rests (silent, free) until its next note, as a synth steals its oldest voice.

**DDRW and DENS lighter**: their busiest tables (3.9 KB) are copied to fast memory once at
power-on; the same values, read faster (DDRW from 1 voice to 2).

**Tests**
1. Four-note chord on SID (or VO-6, DENS, DPRO WAVE), dynamic voice allocation: all four
   notes sound and keep sounding.
2. The same on DDRW: two sound; the others are silent cleanly (no chopping, no crackle).
3. Many overlapping notes on a Monomachine track: the newest always plays; older ones drop
   out cleanly; FUNC held shows the DSP load.
4. The v0.35 list still: MACHINE SEL's filter column, FUNC + YES preview, SYN-held values,
   LOAD TO PROJ, deleting folders, P-I BD locked to one voice.

**Known issues**
- DDRW at most two voices (its own cost); v0.37's DDRW saving aims at more.
- Why a P-I or VO-6 voice sometimes goes bad on the unit: the import page's new
  Diagnostics (section 6) is how it is found.

## v0.35 — SWEEP (the reported bugs, worked through)

`DN2mod_v0.35_SWEEP_OS1.11.syx`
sha256 `2cf0fae42cf8aacb29e483236f55d9a636edc022f0f176b315367d8875a07a4e`
Gate: CLEARED TO FLASH, 2026-11-01 (34 gates, nothing reused). Source: commit `4d5a499b`. Docs: `docs/user-reports.md` (DELTA-01..15, the scraper's list `2026-10-31-discord.csv`, now in the private bench).

Everything in v0.34, plus:

**MACHINE SEL: the FLTR column empty** (flupperich6l, v0.33). Choose a machine low in the
list (a sample machine, a Monomachine machine), RIGHT to the filters: the column was blank.
Stock keeps the list's scroll position when LEFT / RIGHT switches columns, and stock's lists
never scroll; ours has seventeen rows, so the filter column started past its own end. Now
the cursor goes to the column's current machine and the list follows it. Found and checked
in the ColdFire emulator; **a new gate step (6r) drives it and checks what the screen
draws**, so a page of ours that draws blank fails the gate.

**FUNC + YES in +DRIVE retriggered while held** (misterairplane, a second user). The OS
sends repeat items while a key stays down; stock's own screens use them only where a hold
means something. Ours read each one as a new press. A repeat of a key our screens took now
does nothing: the preview plays through; a held YES no longer ticks and unticks.

**Holding SYN shows the values on our pages** (the owner's O14), as on the stock machines:
PERC, the Monomachine machines and both pages of the sample machines. Let go: the labels.

**LOAD TO PROJ sometimes didn't load** (Pablo Se7en P1). A library sample was taken as
"already in the project" when a slot held one of the same length whose name matched for
seven letters (a pack's `808 KICK A` / `808 KICK B`). Now the whole name, rate and format.

**Deleted folders stayed in the Sample Manager list** (Kokozi). A folder emptied by ticking
it and DELETE kept its name; now it goes. The import page's *Delete selected* also removes
ticked folders (a new link command, so the page needs this build for it).

**B10**: switching LFO pages between two PERC tracks showed the other track's parameter
names. They follow the active track now.

**For a sample that previews but won't play** (misterairplane M5): `python tools/dn2diag.py
entries` lists every slot's entry and whether the DSP will play it.

**VO-6 going silent** (misterairplane M1): the model run over every consonant and CLEN,
with retriggers (378 runs): nothing goes non-finite. Its "stays silent" was v0.33's guard
(fixed in v0.34). If a VO-6 note is silent on v0.34 or later, hold FUNC at once and read
the tempo's place (`V<n>D` / `V<n>X`).

**Tests**
1. MACHINE SEL ([FUNC] + [SYN]) on a track, DOWN to GRID (or SID), YES, RIGHT: the filter
   list is shown from MULTI-MODE; LEFT: back on GRID. The same from FM TONE (stock's case).
2. +DRIVE, a sample, hold FUNC + YES: it plays through (up to ten seconds) while held.
3. Hold SYN on a PERC, a Monomachine and a sample machine's page: values in place of the
   labels, both sample pages; let go: labels.
4. Two PERC tracks with different machines, the LFO page on track 1, TRK + track 2: DEST
   and the header name track 2's controls.
5. LOAD TO PROJ a few samples of one pack (similar names): every one lands in its own slot.
6. Tick an empty or full folder in +DRIVE, DELETE: the folder is gone from the list.
7. The v0.34 list still: P-I BD locked to one voice sounds every note; `V<n>D`/`V<n>X` if
   one is silent; `python tools/dn2diag.py` (and now `entries`) over USB.

**Known issues**
- Why a P-I or VO-6 voice goes non-finite on the unit: open; the `V<n>D` / `V<n>X` readout
  and `dn2diag.py` are how it is found.
- Two Monomachine voices at most (misterairplane M2): not reproduced; asked for details.
- Arpeggiator / NOTE EDIT / sampler crash (blskk): no steps yet.

## v0.34 — TIMING (the timing model, the P-I voices that stayed dead, the unit's instruments)

`DN2mod_v0.34_TIMING_OS1.11.syx`
sha256 `22e79856d6ba10a9869a8ec3e44703261371f9366a60c9a72a4bb216ac181cd6`
Gate: CLEARED TO FLASH, 2026-10-31. Source: commit `4c65984d`. Docs: `docs/timing-model.md`, `docs/user-reports.md` (O13, M1-M5, P1, O14).

Everything in v0.33, plus:

**P-I machines silent on the same voices every time** (the owner's O13: voice 1, then 4;
P-I RS 1, 4, 9, 10, 12; locked to one voice, every note dead). v0.33's output guard, when it
wiped a voice that went non-finite, wrote its loop counter instead of zeros, so the voice
never reset: once poisoned, dead until a power-on. The wipe is right now: the next note
sounds. Checked on the model and on the real DSP code (runner step 3w: a P-I voice's delay
lines all NaN mid-note, the wipe, the record, the next note heard).

**Why a voice goes bad is not known yet, so the unit can now say.** When the guard wipes a
voice it records which voice and machine and where its P-I delay lines first held a NaN.
Hold FUNC on a PERC or Monomachine page within two seconds of it: the tempo's place shows
`V1D` (voice 1, the NaN was in its delay lines in DDR) or `V1X` (it was not: the voice's
own state, its input or the effects). Over USB, SysEx DIAG (24) returns the record and
SCAN (25) counts non-finite words in any DSP memory range: `python tools/dn2diag.py` runs
both on voice 1's and 4's lines, before a note, after the note that kills them, and while
idle (`watch`). That answers whether the memory is poisoned at power-on, by something else
writing there, or by our own voice.

**The model's NaN is the core's.** The DSP's float operations give an all-ones result for a
NaN input; Python's `min(1.0, nan)` is 1.0, so the model could clamp a NaN away that the
DSP carried. Not any more.

**The gate** (`docs/timing-model.md`):
- The UI fuzz runs with the audio interrupt firing on its own at its real cadence through
  the real vectors (digikit's SSI0/eDMA model), preempting our ColdFire code as on the unit;
  a CPU exception (the EXCEPTION screen on a unit), a lost interrupt or an audio frame
  overrunning its budget fails a seed. Three harness faults found on the way: every
  `frame:` step had been faulting (the snapshot's own v0.14 hooks left in place), the
  alignment routine held vector 170, and the emulator could not execute BITREV (no note had
  ever allocated a voice in it).
- Runner step 3w (above); the stress test on a clock charged by memory (instructions + 4 x
  L2 + 10 x DDR, calibrated against the unit's silent frame: S = 0.9, complex-ping's weights
  hold); whole-block costs in step 3c.
- What the ISR costs: stock about 40,300 instructions a frame; our link hook 420; with
  sixteen sample tracks modulating, about 47,600 (+18 %). The unit's stock peaks of 75-83 %
  of a frame leave little room: cheapening our per-frame work is next.

**Tests**
1. P-I BD on a PERC track, VOICE SETUP locked to 1 voice, tap a note: it sounds every time
   (v0.33: silent). Dynamic allocation, sixteen taps: no voice stays dead.
2. If a tap is silent: hold FUNC at once; the tempo's place shows `V<n>D` or `V<n>X`. Say
   which.
3. `python tools/dn2diag.py` over USB (Chrome closed, Transfer closed): right after a
   power-on with no note played, then after a tap, then `watch` for a minute with nothing
   playing. Send the output.
4. The v0.33 list still holds: a busy PERC/MnM project, SLICE/GRID YES after MACHINE SEL,
   LFO FUNC snap, +DRIVE preview and folders, the recorder, a fresh and an old project
   after a power-cycle.

**Known issues**
- FUNC + YES preview in +DRIVE retriggers while held (misterairplane): next build.
- Holding SYN shows no values on our pages (O14): next build.
- LOAD TO PROJ sometimes needs a second load (Pablo P1): next build.
- B10 (another track's LFO menu on a PERC track): next build.
- The cause of the poisoned P-I voices: the scans above are how it is found.

## v0.33 — STEADY (the freeze hunt, +DRIVE preview and folders, the recorder reworked)

`DN2mod_v0.33_STEADY_OS1.11.syx`
sha256 `4161fa4cc0c5d755116a889357741e27c3599e6ee8e931382d42f4d28b9f4cef`
Gate: CLEARED TO FLASH, 2026-10-30 (USB size 2,058,481 of 2,097,152; DSP image 1,017,908 of 1,048,575). Source: commit `70b7178d`. Docs: `docs/freeze-hunt.md`, `docs/dsp-cost.md`, `docs/user-reports.md`.

Everything in v0.32, plus:

**Dead keys and menus** (the owner, Pablo, Discord; `docs/freeze-hunt.md`):
- SLICE and GRID's YES menus went dead after MACHINE SEL: that screen takes SYN's release
  itself, SYN stayed "held", and a YES with any key held went to stock. Now only a held [TRIG]
  (TRIG + YES, stock's preview) does.
- A key whose release went elsewhere left every later press of it going to stock: now a new
  press is a new press.
- The sample list, left open when another track became active, went on taking UP, DOWN, YES and
  NO unseen: it closes now.
- After any FUNC combination the next YES or NO went to a stock question that was not there:
  only FUNC + a page or menu key counts now.
- The slice menu's wait (reading a sample) and the recorder's NORMALIZING can no longer hold
  the keys forever: NO leaves the first; the second gives up when the save stops moving.

**All audio cutting out until a restart** (Moog, CAT and others: the most reported bug; one
report heard white noise from a PERC track first). That is a voice running away to infinity,
then NaN, which the delay and reverb keep. Now every sample a Machinedrum or Monomachine voice
writes is held to a safe level, and a voice whose output goes non-finite is silenced and wiped
for that block, so it can never reach the effects. And a sample entry that does not lie in the
sample pool (half-sent, stale, garbage) plays as an empty slot instead of reading memory at a
stray address.

**Slowdowns** (Pablo): the +DRIVE browser no longer walks the whole library for each row it
draws; SAMP modulation lists the loaded slots once a frame.

**LFO DEPTH and SPEED snap with FUNC again** on our tracks (the owner, Pablo): v0.32's FUNC +
turn held them still; it now touches only our machines' own controls.

**New**:
- **+DRIVE preview**: FUNC + YES held on a sample plays its first ten seconds (PROJECT RAM's
  too), as the DT2's.
- **MOVE SELECTED / MOVE HERE** and **NEW FOLDER** in +DRIVE's SAMPLE ACTION menu; empty named
  folders show; DELETE on an emptied folder removes it.
- **PROJECT RAM**: YES ticks (YES again unticks), RIGHT acts (LOAD TRK, UNLOAD the ticked ones,
  RENAME, SELECT ALL), as +DRIVE and the DT2.
- **The recorder**: no DEST (a recording goes into the first empty slot, shown as INTO, never
  over a sample); SRC (A: IN, MAIN, TRK1..16) and CHAN (B: L+R, L, R) apart; **TRIM zoom** (F:
  2, 4, 8 times; G moves along; finer trims when zoomed).
- **FUNC + NO** on FILE NAME deletes and steps back; held, it clears the name.
- **SLICE/GRID at NOTE count slices from C1**, as the DT2 (blskk): a note plays the same slice
  however many there are.
- **Monomachine machines start as their own** on MACHINE SEL: SID on TRI, its first wave.

**Gate changes**: the build checked to be this tree's, byte for byte, and its ColdFire code
current; runner: bad sample entries (seven), every Machinedrum and Monomachine machine started
on NaN or random voice state, each Monomachine machine beside stock tracks (bit-identical), the
worst cases (16 P-I voices with every control moving, 16 VO-6/DENS likewise, a retrigger every
block beside 15 voices: our voices done by 0.56 / 0.42 / 0.58 of the frame, voices left out,
everything finite), the offset preview, each machine's measured cost (`docs/dsp-cost.md`);
ColdFire: YES on SLICE after MACHINE SEL, the overlays letting go, FUNC + turn on LFO controls,
the preview, MOVE, TRIM zoom, FUNC + NO, and a UI fuzz (random sample-page key sequences with
the audio interrupt between them). An independent review of every change since v0.32; its
findings fixed.

**Test** (after the regression check):
1. SLICE track: MACHINE SEL to GRID and back, then YES on the page: the menu opens. GRID: YES
   opens ALLOCATE SLICE.
2. Open the SAMP list on a sample track, switch to an FM track: YES/NO/arrows work there.
3. LFO page on a PERC, Monomachine and ONESHOT track: FUNC + turn DEPTH and SPEED snap.
4. +DRIVE: FUNC + YES held on a sample: it plays (a moment's wait if it is not in the project).
   Tick some, MOVE SELECTED, another folder, RIGHT, MOVE HERE. NEW FOLDER, name it, YES.
5. PROJECT RAM: YES ticks several; RIGHT, UNLOAD.
6. Record: no DEST (INTO shows the slot); B changes L+R/L/R; on TRIM, F zooms, G moves, the
   ends trim finer; FUNC + NO held on the name clears it.
7. A SLICE track at NOTE: C1 plays the first slice whatever the count.
8. MACHINE SEL to SID: it sounds at once (TRI).
9. **Your install checks**: a fresh project plays at once; an old project plays after a plain
   power-cycle (the silent-until-cleared report).

**Known issues / not done.**
- Pablo's exact freeze and Kokozi's silent samples are not reproduced; the all-audio-cut is
  guarded against but its first cause (which voice runs away, on which settings) is not known.
  Tell us if any of them come back, with the steps.
- The Monomachine tables still live in DDR: DPRO DDRW is the heaviest machine because of it
  (`docs/dsp-cost.md`); moving them to fast memory is next.
- The emulators do not model the two chips' timing or the link between them; a timing model is
  planned.
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.32 — DSP (the DSP-time fix: fast memory, a measured guard, a load meter; FUNC + turn)

`DN2mod_v0.32_DSP_OS1.11.syx`
sha256 `a992f5228d13a4a2199cda3252262aeb1f4465fed8bbbc7b51cdfac7495f9289`
Gate: CLEARED TO FLASH, 2026-10-29 (USB size 2,056,057 of 2,097,152; DSP image 1,017,424 of 1,048,575). Source: commit `39260f25`. Docs: `docs/dsp-time.md`, `docs/others-dn2-research.md`, `docs/user-reports.md`.

Everything in v0.31, plus:

**The voices' working state in fast memory** (what complex-ping's research taught us: on the
unit, DSP cost is mostly memory access). The Machinedrum voices' state (the Monomachine voices
keep theirs in the same slots) and the Monomachine's shared buffers moved from the DSP's
external DDR into its on-chip L2, inside the range proven on units. The P-I delay lines stay in
DDR (too big), now cleared at power-on.

**The CPU guard measures instead of assuming.** It left our voices 60 % of each frame,
assuming the stock's own work after them (the voice chain, effects, mix) took the rest; with
many voices that work grows, and the frame could overrun (the sound cutting out). Now it
measures that work each frame and gives our voices only what is left, never more than before.

**A DSP load meter**: hold FUNC on a PERC or Monomachine page: the tempo's place shows the
DSP's load in percent (the last half second's peak). CPU still shows there when a voice is
left out for time.

**FUNC + turn** on our machines' controls (a tester's list): stock's jumps kept where they are
right (PERC's first control by octaves, the sample machines' TUNE, PERC's TYPE); controls of
choices (waves, modes, voice types, PLAY MODE, SEG, BARS, PCH) step one choice a click; any
other control of ours does not move with FUNC (as a stock control with no jump). Before, many
stuck at one value.

**Gate changes.** New: the **DSP hardware rules** no emulator sees (complex-ping's checker, on
all 36,660 instructions of ours and round each patch: none broken); a **stress test** in the
runner with the clock made to move (sixteen PERC voices under dynamic allocation, and four
Monomachine voices with four PERC, at three times the emulator's cost: every block ends with
our voices done by 57 % / 49 % of the frame, voices left out and counted, the newest note always
heard); the guard's measured limit; the meter; FUNC + turn's eight cases.

**Test** (after the regression check):
1. Hold FUNC on a PERC page with a pattern playing: a percentage in the tempo's place. Note
   it with a few PERC tracks, then with a Monomachine track or two added.
2. depaffect's case: eight PERC tracks, dynamic allocation, busy: does the sound stay? Watch
   the meter and CPU.
3. Two or three heavy Monomachine tracks (VO-6, DDRW, DENS) together: do they hold? VO-6
   alone past one second (the old report)?
4. FUNC + turn: PERC's PTCH (octaves), DPRO WAVE's wave (one a click), ONESHOT's PLAY MODE
   (one a click), RAMP (does not move).
5. The v0.31 tests, below, if you have not run them.

**Known issues / not done.**
- The fast-memory saving cannot be measured in the emulator (it charges every access alike):
  the meter on the unit is the measure. Tell us the numbers.
- The Machinedrum and Monomachine tables and the P-I delay lines are still in DDR (next, if
  the meter shows they matter).
- Not in the library yet: rename, preview, move, create folder, slices; one pool for all
  projects.
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.31 — DRIVE (the +Drive library, faster start, Machinedrum voices that rest)

`DN2mod_v0.31_DRIVE_OS1.11.syx`
sha256 `9445fa093b86ddaa224969c84f8c49d67fe2fe21f9690ae837705337984bff28`
Gate: CLEARED TO FLASH, 2026-10-29 (USB size 2,055,451 of 2,097,152; DSP image 1,017,060 of 1,048,575). Source: commit `9a37fd8a` (the gate's own scripts at `a2ff05da`). Docs: `docs/sampler.md` (v0.31), `docs/drive-library-plan.md`, `docs/user-reports.md`, `docs/mute-research.md`.

Everything in v0.30.1, plus:

**The +Drive library** (the plan you approved: the DT2's two stores). A library on the +Drive,
about 20 GB in our own region (never touched by the stock OS), with folders (INCOMING,
RECORDED and yours) and up to 2,048 samples. The browser (FUNC + YES in the sample list) now
opens on **PROJECT RAM** (the slots, as before) and **+DRIVE**. In +DRIVE: YES ticks samples,
RIGHT opens SAMPLE ACTION: **LOAD TO PROJECT** (into the first empty slots, in seconds),
**LOAD TO TRK** (loads it and puts the track's SAMP on it), DELETE, SELECT ALL. A sample
already in the project is not loaded twice. In PROJECT RAM, DELETE is called UNLOAD.

**Leaving the browser** (your choice): NO goes up a level and closes it at the top, **NO held**
goes straight to the top, a page key closes it.

**Sending into the library**: the import tool's new mode *Into the +Drive library* (it also
lists what is on the +Drive and deletes), or `tools/dn2samples.py lib-send FILES --folder NAME`
(`lib-list`, `lib-delete`, `lib-info`). Each sample is checked before it is kept; a cut-off send
leaves nothing behind. Nothing in the project changes until you LOAD TO PROJECT.

**Faster start**: at power-on the samples the kit's sample tracks use load first, so the
pattern can play while the rest load; the waveform shows **LOADING n%** meanwhile. (The whole
load takes as long as before: the DSP link's speed sets it.)

**Machinedrum voices rest** (depaffect's report: eight PERC tracks with dynamic allocation cut
the sound out; locking each track to one voice avoided it). Each new note takes another voice
while the old ones went on costing a full render; now a Machinedrum voice whose sound has died
away (after the AMP) rests and costs nothing until its next note, as the Monomachine voices do
since v0.29.

**Gate changes.** New: the library written, read back, a hole reused, every write inside its
region and a small device refused; LOAD TO PROJECT's bytes into the DSP; the kit's sample
first at power-on; the +DRIVE browser; a Machinedrum voice rests and wakes (runner,
bit-exact). The sample link's dead-link scenario is now a step of its own.

**Test** (after the regression check):
1. Power-on with samples kept: **LOADING n%** on a sample track's waveform; the pattern plays
   while it counts.
2. Import tool, *Into the +Drive library*: send a few WAVs into a folder you name. On the
   instrument: FUNC + YES in the sample list, +DRIVE, the folder: they are there.
3. RIGHT on one: **LOAD TO PROJECT**: it gets a slot (PROJECT RAM shows it) and plays.
   **LOAD TO TRK** on another: the track's SAMP moves to it.
4. Tick two with YES, LOAD TO PROJECT: both load. Load one again: no second copy.
5. NO in a folder goes up; NO at the top closes; NO held goes to the top; a page key closes.
6. Eight PERC tracks, dynamic voice allocation, a busy pattern: does the sound still cut
   out? (Watch for **CPU** on the PERC page.)
7. The import tool's library list: delete one from there; it is gone on the instrument
   (reopen +DRIVE).

**Known issues / not done.**
- Not in the library yet: RENAME, preview (FUNC + YES) in +DRIVE, MOVE, CREATE DIR, slices.
- One project pool for all projects still (per-project pools: next after v0.32).
- Pool banks: not yet (`docs/drive-library-plan.md` §10).
- FUNC + turn on our machines' controls: fixed in v0.32 (coming next).
- **Heavy DSP use** can still run out of time: v0.32 is the big fix (the voices' state in
  fast memory, a measured guard, a load meter).
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.30.1 — AMDFIX (PERC's amp modulation no longer kills the sound)

`DN2mod_v0.30.1_AMDFIX_OS1.11.syx`
sha256 `fa681de7a6a9815ded7dc9492fa70e6f6d0b1d8bdb08ad15ef4a0bbcc97ed03f`
Gate: CLEARED TO FLASH, 2026-10-29. Source: commit `be7a74a3` (branch `v0301`, v0.30 plus one fix).

Everything in v0.30, plus one fix (depaffect's and others' reports, v0.29 and v0.30): on a
PERC track, **AMD** (the Machinedrum's amp modulation, page 2) above 0 silenced all audio
until a reboot. AMD reads a sine table that v0.28 stopped loading into the DSP when SHIFT and
GRAN were removed (the table lived with SHIFT's). The table is loaded again, on its own, and a
new test checks that every table PERC reads is loaded.

**Test** (after the regression check):
1. A PERC track (any machine, P-I BD is a good one), a pattern playing: turn AMD up slowly
   from 0 to 127, and AMF across its range. The hits are amplitude-modulated; nothing goes
   silent, other tracks keep playing.
2. The v0.30 tests, below, if you have not run them.

**Known issues**: as v0.30's, below. New since v0.30 (in v0.31's work): FUNC + turn does not
move our machines' controls; heavy PERC use with dynamic voice allocation can stop the sound
(lock each track to 1 voice meanwhile).

## v0.30 — FIXES (stock questions answered, SAMP kept, LFO depth, the recorder, CPU shown, your v0.28/v0.29 notes)

`DN2mod_v0.30_FIXES_OS1.11.syx`
sha256 `55f56c0145eb64d188a076ded6855bbe5c9c0da29854f4decfe98d91773d16e2`
Gate: CLEARED TO FLASH, 2026-10-28 (USB size 2,050,704 of 2,097,152; DSP image 1,015,692 of 1,048,575). Source: commit `50dddae5`. Docs: `docs/user-reports.md`, `docs/sampler.md`, `docs/drive-library-plan.md`.

Everything in v0.29, plus:

**A stock question's keys are stock's** (a user's report). On a PERC or sample track, YES on
the OS update's "UPGRADE OS NOW?" opened our "no sample" note instead, so the update could
not be accepted there; v0.29 fixed the save question only. Now, while any stock Y/N question
is up, every key goes to it (found by the screen's own list of views, measured in the
emulator). **A YES with another key held is stock's too**: TRIG + YES (the sound preview)
no longer opens GRID's lock menu.

**MACHINE SEL keeps SAMP** between two sample machines (your request): ONESHOT to WERP, say,
keeps the sample; the rest of the sound still takes the new machine's defaults.

**The slice marker follows the right voice.** The DSP reports a play position per voice;
with dynamic voice allocation a track's notes play on any voice, and the page drew voice
t's for track t, so the marker could lag or jump. It now takes the track's own voices.

**LFO on SAMP or SLCE** reaches as far as its depth says: scaled over your loaded samples
(or the sample's slices), held at the first and last instead of wrapping, never onto an
empty slot or SLICE's NOTE.

**The recorder** (misterairplane's reports): THRES 0 now waits for a sound (a -60 dB
floor), so touching a knob no longer starts a recording on silence; ARM (knob H) arms on a
right turn and stops on a left, one action a turn. **Normalize** brings a take to -6 dB
(not full scale), by at most +24 dB; a louder take is left alone.

**Lists**: holding UP or DOWN in the sample list and the folder browser scrolls.

**Slice editor**: the playhead is the preview's own and no longer drifts; D is the
preview's mode (once / looping), drawn with the DT2's play icons.

**CPU on screen**: the PERC and Monomachine pages show **CPU** in place of the tempo while
the DSP's guard is leaving a voice out for lack of time (for the VO-6 report: if CPU shows
when VO-6 goes quiet, it is DSP time).

**Gate changes.** New emulator checks: a stock question takes its YES (and the page's own
YES still opens its menu), TRIG + YES is stock's, SAMP kept across MACHINE SEL; the LFO
scaling, the preview's loop and the recorder floor are checked bit-exact in the runner.

**Test** (after the regression check):
1. On a SLICE or GRID track, FUNC + SETTINGS's save question: YES saves (no slice menu).
   Next time you flash (this file again, or the next one), do it from a SLICE or GRID
   track: YES on "UPGRADE OS NOW?" starts the update.
2. On a GRID track, hold TRIG and press YES: the stock preview, no lock menu. YES alone:
   the lock menu, as before.
3. A sample track with a sample on SAMP: MACHINE SEL to another sample machine: same
   sample.
4. A SLICE track, dynamic voices, notes fast: the playing-slice marker follows the sound.
5. LFO on SAMP, depth small then large: small moves a few samples, large reaches the last;
   no empty slots.
6. Recorder: THRES 0, nothing playing, touch a knob: no recording; ARM: right arms, left
   stops. A quiet recording normalized: about -6 dB, not loud.
7. Hold DOWN in the sample list: it scrolls.
8. Slice editor: preview with D on once and looping; the playhead follows.
9. VO-6 (or many heavy voices): when sound drops out, does CPU show?
10. The v0.29 tests, below, if you have not run them.

**Known issues / not done.**
- **Heavy voices** can still run out of DSP time (CPU shows when they do); VO-6 is the
  first to make cheaper.
- **Not reproduced yet** (need your details): the freeze after clearing a slice track and
  turning SAMP; trig mute on our machines; an MD machine heard after switching machines.
- **Check on hardware:** GRID's re-latch (v0.28), the Monomachine levels, p-lock
  indicators on the Monomachine pages (in since v0.28).
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.29 — VOICES (newest voice first, Monomachine voices that rest, multi-select, your v0.27 notes)

`DN2mod_v0.29_VOICES_OS1.11.syx`
sha256 `a2a37dd753caffef09b288336384df7c21715e8470712ab3a262013dff6e35f0`
Gate: CLEARED TO FLASH, 2026-10-28 (USB size 2,049,593 of 2,097,152; DSP image 1,015,508 of 1,048,575). Source: commit `9b747fb`. Docs: `docs/user-reports.md`, `docs/mnm.md`, `docs/sampler.md`.

Everything in v0.28, plus:

**Voices play newest first.** With dynamic voice allocation every note goes to a new voice.
Our machines drew their voices in slot order, so older voices that were still ringing took
the DSP's frame time and the guard skipped the newest note. That was your PERC test (voices
1-8, then one wrong, then silence) and the dead Monomachine notes. Now PERC, the Monomachine
machines and the sample machines all draw the newest voice first; if anything must be
skipped, it is the oldest.

**A finished Monomachine voice rests.** A Monomachine voice kept its DSP time after its sound
had died away, so two tracks held the whole budget and a third stayed silent. A voice now
rests after about a second under -96 dB with no new note: no DSP time, silent, until its
next note.

**Multi-select in the folder browser** (a user's report: no way to clear out everything sent
in). FUNC + YES marks a sample, or all of a folder's samples when on the folder. RIGHT on a
folder, or SAMPLE ACTION, has SELECT ALL / CLEAR ALL; DELETE takes the marked ones
(DELETE n?). Emptied folders are no longer shown.

**CLEAR SLICE GRID** in the SLICE menu: removes all of the slot's slices.

**The save question on a SLICE/GRID page.** FUNC + SETTINGS's save question opened the slice
menu when you pressed YES; YES and NO now answer the question.

**Gate changes.** The gate now checks multi-select in the browser, that the newest voice is
the one that plays, and that a resting Monomachine voice costs nothing and wakes on its next
note.

**Test** (after the regression check):
1. PERC (e.g. TRX-CY), dynamic voice allocation, notes fast across many voices: every note
   sounds, past the 8th, and none plays another machine's sound.
2. Three or more Monomachine tracks, one after another, the earlier ones left silent for a
   couple of seconds: the new track plays. Then all of them together: tell me where it stops.
3. Folder browser: FUNC + YES on a few samples, then DELETE: "DELETE n?" and only those go.
   RIGHT on a folder: SELECT ALL, then DELETE. The empty folder disappears.
4. SLICE menu: CLEAR SLICE GRID: no slices left; the sample plays whole.
5. On a SLICE or GRID page, FUNC + SETTINGS's save question: YES saves (no slice menu).
6. The v0.28 tests, below, if you have not run them.

**Known issues / not done.**
- **Firmware update prompt on a PERC or sample track** (a user's report, v0.28): YES on
  "do you want to update?" opens "no samples loaded" instead. Until v0.30: press NO, select a
  stock track, then send the firmware again. TRIG + YES (sound preview) opens the lock menu
  on PERC: same cause, also v0.30.
- **VO-6 silent after about a second** (a user's report, v0.28): most likely the guard skipping
  it for DSP time on hardware; v0.30 shows CPU on screen when the guard skips.
- **Fixed in the v0.30 work, not in this build:** LFO depth to SAMP/SLCE and empty slots, held
  UP/DOWN scrolling in the lists, the recorder starting at THRES 0 and its ARM knob, too-loud
  normalization (now to -6 dB), the slice editor's playhead and loop preview.
- **Several heavy Monomachine voices sounding at once** are still limited by the DSP's time:
  the newest play, the oldest are skipped (and rest once they die away).
- **Not looked at yet:** the freeze after clearing a slice track then turning SAMP, slice
  marker lag, trig mute on our machines, an MD machine still heard after switching machines.
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.28 — MNM (the Monomachine machines redrawn, their detents and levels; SHIFT and GRAN removed; the slice fix)

`DN2mod_v0.28_MNM_OS1.11.syx`
sha256 `5c4f69fde4008f118b626f4f7f4fa7f4f51de6f538e0812d002aa81e5a057215`
Gate: CLEARED TO FLASH, 2026-10-28 (USB size 2,046,260 of 2,097,152; DSP image 1,005,724 of 1,048,575). Source: commit `2395702`. Docs: `docs/mnm-pages-plan.md`, `docs/mnm.md`, `docs/sampler.md`.

Everything in v0.27, plus:

**The Monomachine machines' pages, drawn as the Monomachine draws them.** Each of the five
machines has its own screen in the Monomachine's style instead of the DN2's grid, with:
- DPRO Wave's WAVE and VO-6's CONS: a marker stepping through the rows, left to right, top to
  bottom.
- DPRO Ddrw's WAV1 and WAV2: a bar sliding along a line.
- DPRO Dens's PCH2-PCH4: a needle along the bottom, like a VU meter.
- SID 6581's choice controls: a switch knob pointing at the choice.
- VO-6's V-SW: a two-position switch.
- The machine's name in a bar along the top.

**Their choice knobs have detents**, as the DT2 machines' do: four detents a choice on a short
list (eight choices or fewer), one on a long list. No more turning several times to move one
step.

**Each Monomachine machine has its own level.** They were far too quiet in MNM-1 and v0.27
(some notes may have seemed dead for it). Now each is set to about the loudness of a stock DN2
machine at its defaults.

**SHIFT and GRAN are removed** (filter types 7 and 8), as decided; PING stays. A track saved
with SHIFT or GRAN loads as Multi-Mode. This also frees DSP time and room.

**The slice fix (a user's report).** On a SLICE or GRID track in KEYBOARD mode, the first press
of a key for a new slice could play a moment of the previous slice before the right one. The
DSP now takes the note again if the slice or note arrives just after the trigger (within about
16 ms).

**Gate changes.** The gate now also draws each Monomachine page and checks the detents, and
checks that every DSP jump lands in its own code (two builds were stopped by this before this
one).

**Test** (after the regression check):
1. Each Monomachine machine (SID 6581, DPRO Wave, Ddrw, Dens, VO-6): the page is the new one,
   and the animations move as you turn WAVE, CONS, WAV1/WAV2, PCH2-4, the SID choices, V-SW.
2. A choice control on a Monomachine page: one choice per four detents; no skipping.
3. Their loudness next to a stock FM track at defaults: about the same. Tell me which machine
   is still too quiet or too loud, and whether any notes are still dead.
4. A SLICE track, KEYBOARD on: press a new slice key for the first time: only that slice plays.
5. A project saved with SHIFT or GRAN on a track: it loads, as Multi-Mode.
6. The v0.27 tests, below, if you have not run them.

**Known issues / not done.**
- **The guard's limit** is still the v0.27 setting: your v0.27 test sets it.
- **Not yet looked at:** the user reports in `docs/user-reports.md` (a freeze choosing a sample
  while playing, trig mute on our machines, SYN + YES on Machinedrum machines, an MD machine
  still heard after switching to a stock machine), multi-select in the sample list, the
  recorder's input only listening after SRC is switched away and back.
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.27 — GUARD (the lines merged, the DSP's frame-time guard, your v0.26 notes)

`DN2mod_v0.27_GUARD_OS1.11.syx`
sha256 `6e5acd44434c7c603318cc02dbbdfd5a69e576cc9600ae3295de90cf8b30c2e5`
Gate: CLEARED TO FLASH, 2026-10-27 (USB size 2,049,189 of 2,097,152; DSP image 1,014,276 of 1,048,575). Source: commit `4f25038`. Docs: `docs/sharc-load.md` (the guard), `docs/mnm.md`, `docs/sampler.md`.

**The lines are one again.** v0.27 is v0.26 merged into the Monomachine line (MNM-1): everything
in v0.26, plus the five Monomachine machines (SID 6581, DPRO Wave, DPRO Ddrw, DPRO Dens, VO-6),
without CZ PHASE and RESONATOR. v0.26 stays as the fallback. The patcher asks for the
**Monomachine SFX-6/60 OS 1.32B** file (`Elektron_SFX6-60_OS1.32B.syx`) as a fourth file for this build. The Monomachine machines are
as they were in MNM-1 (their fixes and redrawn pages come next).

**The DSP's frame-time guard (your audio dropout).** Two PERC tracks p-locked, with a sample
track and an FM track, gave a loud click and then no audio until a reboot. In the emulator
PERC does not overwrite anything the stock engine uses; what it does is take time: an exact
Machinedrum voice costs up to about 41,000 DSP instructions a block when a note and a p-lock
(TYPE above all) land together, and our voices run inside the DSP's per-frame work, after the
stock machines. Too much of that and the frame runs past its end, which stops the audio.
Now, before each PERC voice (the Monomachine machines included) and each sample voice, the DSP
reads its own cycle counter: a voice that will not fit in what is left of this frame is
**silent for that one block** (a tiny gap on that track) instead of overrunning. The frame's
length and each voice's cost are measured on the DSP as it runs. (The first v0.27 build
cleared every emulator check but failed a unit test: the guard cleared a skipped voice's buffer
through an address register our code never steps through, as its wrap-around is not proven off.
It now uses the one the rest of our code does. That build was never sent.)

**Your v0.26 notes.**
- **TRACK + PLAY's clear no longer opens the sample list.** Only turning SAMP opens it (a value
  set any other way, a clear, a load or an assign, is taken as it is). This is also why an
  assign after recording could seem not to take: the list popped up, and NO put SAMP back.
- **Assign to a track** (after recording, a [TRIG] key): the track plays the new slot (see
  above).
- **FILE NAME: LEFT/RIGHT repeat while held**, after a short wait (0.4 s, then 12 a second):
  in the character grid (FUNC held) and along the name.
- **The slice editor: E, H and D move at their normal step with FUNC held**, so you can keep
  FUNC down and press YES to preview between moves.
- **SLICE/GRID page 2: the slice playing now is marked** with a bar over and under it.
- **P-locked controls are lit** (drawn inverted, as the stock pages draw them) on the sample
  machines' pages and PERC's, while a trig with locks is held.
- (The "SMP" machine-select label idea is dropped, as you said.)

**Test** (after the regression check):
1. Your v0.26 crash case: two PERC tracks with p-locks (TYPE too), a sample track, an FM track.
   No dead audio. If the DSP is out of time you may hear a short gap on a PERC or sample track;
   tell me how often and on which tracks.
2. A busy pattern with FM tracks and one PERC track: no gaps (if there are, the limit is too
   tight; tell me).
3. A sample track: TRACK + PLAY: the list does not open; turn SAMP: it does.
4. Record, TRIM, NAME, ASSIGN to a track with a [TRIG] key: that track's SAMP is the new slot.
5. FILE NAME: hold FUNC, hold RIGHT: the grid steps on by itself after a moment; hold RIGHT
   without FUNC: the cursor moves along.
6. Slice editor: hold FUNC, turn E: the start moves as without FUNC; press YES: preview.
7. SLICE track, page 2, play it: the playing slice is marked.
8. Hold a trig with p-locks on a sample track and on a PERC track: the locked controls are lit.
9. The Monomachine machines: MNM-1's tests (above), as a check that they came across.

**Known issues / not done.**
- **The guard's limit** (0.6 of the frame) is set from the measured frame and the stock work
  we measured in September, not from a reading of this build: it may skip more or less than it
  needs to. Your report sets it.
- **Monomachine**: MNM-1's known issues still stand (dead notes, mostly VO-6; quiet levels;
  choice knobs needing several turns; empty params not drawn as empty squares; DDRW's BR1/BR2
  inaudible); fixes and the pages redrawn as the Monomachine's come next. Their own instruction
  budget is still in place beside the guard.
- **SHIFT and GRAN** are still in (to be removed next, as decided); PING stays for now.
- **The recorder's input** only listening after SRC is switched away and back (your v0.24
  report): not looked at yet.
- **Not seen on hardware yet**: all of the above; checked in the emulators.

## v0.26 — SLICES (the slice editor as the DT2's, and your v0.25 notes)

`DN2mod_v0.26_SLICES_OS1.11.syx`
sha256 `4ad096d1aa153063241fef58c8720f2742c54d786fd236995ec03b5e2b745626`
Gate: CLEARED TO FLASH, 2026-10-26 (USB size 2,020,101 of 2,097,152; DSP image 1,048,356 of 1,048,575). Source: commit `b752ec4`. Docs: `docs/sampler.md`.

Everything in v0.25, plus:

**Changes (your v0.25 notes).**
- **Nothing pops up by itself.** A sample track opens on its page: the sample list comes up
  only when you turn SAMP (switching tracks or machines no longer opens it), and SLICE's and
  GRID's menus only on YES. YES with the list or the browser up is theirs (it keeps the
  sample), so GRID's ALLOCATE SLICE no longer gets in the way of loading a sample.
- **PLAY** (every sample machine), WERP's **MODE**, **BARS** and GRID's **GRID** take four
  detents a choice, instead of one (a pause of two seconds or a turn back starts the count
  again). WERP's SEG stays at three.
- **The browser**: NO closes it from anywhere (and the list under it; SAMP stays as it is).
  LEFT goes up a folder, and at the top does nothing.
- **The slice editor, as the DT2's** (its manual, A.2.5):
  - **FUNC + RIGHT** splits the current slice in two at its middle (the others as they
    were); **FUNC + LEFT** removes it (the audio stays).
  - **FUNC + YES** plays the current slice while held.
  - **FUNC + G** moves the whole slice, its length kept.
  - **YES** or **NO** closes the editor.
  - The **playhead** is drawn: you see which slice is playing.
  - (v0.25's FUNC + YES added a slice in the middle of the view, which could land out of
    sight; its FUNC + NO removed one.)
- **CREATE SLICE GRID** goes on to the editor once the grid is made, as the DT2 does.
- **KEYBOARD on a SLICE or GRID track** (SLICE at NOTE): the keys play the slices in the
  order of their notes, however the keyboard is laid out: chromatic (its lit keys: TRIG 9
  slice 1, TRIG 2 slice 2, TRIG 10 slice 3 ..) or folded to a scale (all 16, the bottom row
  first). Each octave up or down (KEYBOARD + UP/DOWN) moves them on by as many slices as the
  keys play, wrapping after the last slice (the DT2's "slices play from C1 upwards,
  wrapping"). v0.25 gave TRIG k slice k, so the unlit keys' slices could not be played.
- **The FILE NAME screen**: **FUNC + PLAY** clears the name; in the character grid (FUNC +
  the arrows) LEFT/RIGHT wrap round the row; a picked character moves the cursor on.

**Test** (after the regression check):
1. Switch between a sample track and other tracks: the sample list does not open. Turn SAMP:
   it does.
2. On a GRID track, turn SAMP, press YES: the sample is kept, no ALLOCATE SLICE menu. Then
   YES on the page: the menu.
3. PLAY: four detents a choice through REV, REV LOOP, FWD LOOP, FWD.
4. The browser: into a folder, LEFT back up, LEFT again (stays), NO (closes).
5. SLICE: YES, CREATE SLICE GRID with 4: the editor opens. FUNC + RIGHT on slice 2: five
   slices, slice 2 halved. FUNC + LEFT: four again. FUNC + YES: slice heard while held.
   FUNC + G: the slice moves. Play the track: the playhead moves in the editor.
6. KEYBOARD (SLICE at NOTE): the lit keys from the lowest up play slices 1, 2, 3 .. in order (with KB FOLD too).
7. Record, on to FILE NAME: FUNC + PLAY clears; hold FUNC and press RIGHT past the row's end
   (wraps); let FUNC go: the character goes in and the cursor moves on.

**Known issues / not yet done.**
- **The recorder's input** only listening after SRC is switched away and back (your v0.24
  report): not looked at yet; please check it on this build.
- **Zero-crossing snap** (the DT2's FUNC + E/H/D) is not there: FUNC with E/H/D moves a
  point by one frame, as before.
- **The +Drive-style multi-select** (YES ticking several samples) and **Sounds** (presets
  for sample tracks): to be decided after the DT2 review.
- **Not seen on hardware yet**: all of the above; the editor's keys and the KEYBOARD slice
  layout were checked in the emulator.

---

## MNM-1 — MONOMACHINE (a separate line: v0.25 + the Monomachine's synth machines)

`DN2mod_MNM-1_MONOMACHINE_OS1.11.syx` (in `builds/MNM-1-MONOMACHINE/`)
sha256 `daa47def96b036fdd3aeeef66504daf17a0399349c46f765aa395e6d50e37273`
Gate: CLEARED TO FLASH, 2026-10-26 (USB size 2,047,775 of 2,097,152; DSP image 1,013,668 of 1,048,575). Source: branch `monomachine`, commit `cd0dbbf`. Docs: `docs/mnm.md` on that branch.

**Not a numbered version.** It is everything in v0.25 except CZ PHASE and RESONATOR (removed),
plus the Monomachine machines. The numbered line (v0.25 and on) stays without them until we
decide which line goes on. The patcher builds it too: it asks for a fourth file, the
**Monomachine SFX-6/60 OS 1.32B** .syx (`Elektron_SFX6-60_OS1.32B.syx`), for this build only.

**Adds.**
- **Five machines from the Monomachine**, each its own MACHINE SEL entry, after PERC: **SID 6581**,
  **DPRO Wave**, **DPRO Ddrw**, **DPRO Dens** and **VO-6**, from your Monomachine OS (every
  reference case of the Monomachine's own DSP code matches, at 60 dB or better). One page each,
  the Monomachine's eight parameters; choices by name (SID's waves and modes, VO-6's 21
  consonants, DENS's pitches, the waves as S01..S32).
- **Every machine's note 60 is middle C** (261.6 Hz), as the DN2's own (DPRO Wave plays an
  octave up from the Monomachine's, where it sits an octave under the others).
- **The tables travel at power-on**: the Machinedrum's and Monomachine's tables are sent to the
  DSP over the sample link at power-on rather than living in the DSP's image (which frees
  about 35 KB there). PERC's machines are silent for the first ~0.1 s after power-on, and DDRW
  and DENS for ~8 s (the DSP builds their waves).

**Test** (after the regression check and v0.25's tests):
1. MACHINE SEL: the five appear after PERC, before the sample machines; each loads, shows its page.
2. Play each at C3, C4, C5: in tune with an FM Tone track at the same notes.
3. SID: WAVE through TRI/SAW/PULS/MIX/NOIS; PW and PWAD on PULS; MOD RING/SYNC.
4. DPRO Wave: WAVE S01..S32, WP and WPM.
5. DPRO Ddrw: WAV1/WAV2 with MIX; TIME on a wave change; BR1/BR2 bit reduction.
6. DPRO Dens: PCH2..4 (OFF, -12..+12, the ratios).
7. VO-6: VOC1/VOC2 for the vowel; CONS M, N, S with CLEN/CVOL; V-SW OFF ends on the consonant.
8. SAVE PROJECT, power-cycle, reload: the tracks keep their machines and knobs.
9. Three SID tracks at once: the third is silent (the DSP budget, below).

**Known issues / not done.**
- **The DSP budget.** The Monomachine voices never go quiet (as on the Monomachine) and cost
  2 to 10 Machinedrum voices each, so they are rendered in track order while their total cost
  fits a budget: two SIDs, four DPRO Waves, one DDRW and one DENS, or two VO-6 at once; a
  track past it is silent. The budget is set from the model, not measured on the instrument.
- **Mono**, one voice a track, as the Monomachine.
- **The knobs start where WaveTone's are** when the machine is chosen, not at the Monomachine's
  defaults (VO-6's VOIC at 100 whispers): set them after choosing.
- **DDRW and DENS** read stand-in waves built from the 32 DigiPRO ROM waves (your Monomachine's
  own Digibank is in its flash, not in the OS file). **DENS's chorus** (CHRL/CHRW) is not
  ported. **DPRO-BBOX** does not fit.
- **Not seen on hardware yet**: anything of it. All checked in the emulators.

---

## v0.25 — BROWSER (the playhead, the DT2's sample list and folder browser)

`DN2mod_v0.25_BROWSER_OS1.11.syx`
sha256 `bf838003ef8beb29f5903cd5a67f59cae4f6bfebead35ac11877b19cfc2a7f9a`
Gate: CLEARED TO FLASH, 2026-10-26 (USB size 2,019,596 of 2,097,152; DSP image 1,048,356 of 1,048,575). Source: commit `ba3347c` (gate script `d7182bb`). Docs: `docs/sampler.md` ("v0.25: the playhead, the DT2's sample list and browser, modulated SAMP").

Everything in v0.24, plus:

**Adds.**
- **The playhead.** On every sample machine's waveform page, a double line shows where the
  voice is reading, as on the DT2. It follows p-locked starts, LFOs on STRT and LEN,
  WERP's segments and STRETCH's head.
- **STRETCH and REPITCH mark their bars** on the waveform (BARS 1, 2, 4, 8), dotted,
  between the start and end markers.
- **The sample list, as the DT2's.** Turning SAMP brings it up, and it stays up:
  - SAMP or **UP/DOWN** move through the slots. The track plays the outlined slot, so its
    [TRIG] previews it.
  - **YES** (or pushing SAMP) keeps it, and **NO** puts SAMP back as it was.
  - The title bar reads YES:OK NO:X FN+YES:D, as the DT2's.
  - Long names show in full; an empty slot is "---".
- **The folder browser: FUNC + YES** in the list opens it, as the DT2's +Drive browser.
  - At the top, folders only: yours (from the import tool), then **incoming** (sent in no
    folder) and **recorded** (the recorder's).
  - Inside a folder, each sample with the slot it plays from (**▸A009**).
  - **YES** opens a folder, or gives the track the sample (the DT2's quick assign).
    **NO/LEFT** goes back up, and out of the browser at the top.
  - **RIGHT** on a sample opens **SAMPLE ACTION**: LOAD TO TRK, RENAME (the naming
    screen), and DELETE (asks first).
- **Long names and folders** come from the import tool. It keeps your folders: drop a
  folder, or use "Browse a folder", and each sample gets its folder's name. Names can be
  up to 35 characters.
- **An LFO on SAMP steps through your loaded samples**, from the one SAMP is set to, and
  wraps round them. Before, it mostly landed on empty slots and played nothing.
- **WERP's SEG** takes three detents for each choice, instead of one.
- **The recorder, as the DT2's** (its manual's 13.2 and your photos):
  - While it records: the **RECORDING** screen, the waveform as it comes in, the time,
    YES: STOP.
  - When it stops: **SAVING...** then **NORMALIZING...** (a bar each): the recording is
    brought to full scale (its peak to 32,700) on the +Drive and in the DSP.
  - **TRIM**: Y:SAVE keeps START..END and goes on to the name; FN+N:DEL drops it;
    **FN+Y plays START..END while you hold FUNC + YES**. No "NO: ALL". E and H move
    START and END smoothly (faster as you turn faster; FUNC held: fine).
  - **FILE NAME**: U/D the letter, L/R the cursor, FUNC + NO deletes, FUNC + YES
    inserts, YES saves, NO keeps the name. Hold FUNC: the character grid appears; FUNC +
    the arrows pick a character, and letting FUNC go puts it at the cursor.
  - **ASSIGN SAMPLE TO TRACK?**: a [TRIG] key, or NO to skip. It is on the +Drive
    either way.
- **GRID's icon** on page 1 shows the slice count as a grid (2 .. 64 cells), as the DT2's.
- **Slices to your trigs** (the DT2's ALLOCATE SLICE): on a GRID track's page, YES opens
  CREATE LINEAR LOCKS / CREATE RANDOM LOCKS / NO: CANCEL LOCKS. LINEAR locks slice 1, 2,
  3 .. onto the track's placed note trigs in order; RANDOM a random slice each (YES again
  re-rolls); NO puts back the locks there were. SLICE's menu (YES on a SLICE track) has
  the same two at its end.
- **GRID and SLICE, SLICE at NOTE, KEYBOARD mode**: [TRIG] 1..16 play slices 1..16 (GRID
  too, now), and KEYBOARD's octave (KEYBOARD + UP/DOWN, as the DT2 moves its notes) moves
  them on by 16: slices 17..32, 33..48, 49..64.
- **The import tool**:
  - **Slots**: Replace all, in list order (as before); Replace all, choosing each slot;
    or Add, which sends only the new samples into the slots you choose and keeps the rest.
  - **Long names and folders.**
  - It installs as an app from https://de-pattern.github.io/dn2mk2/.
- **The DN2 Mod Patcher** (https://de-pattern.github.io/dn2mk2/patcher.html)
  builds this file in the browser from your own DN2 1.11, DT2 1.17 and MD UW 1.63 files,
  and saves it only if its sha256 is this build's (`docs/patcher.md`). v0.24 is there too.

**Test** (after the regression check):
1. **Send samples in folders** with the import tool: drop a folder of folders, then Send.
2. **The list.** On a ONESHOT track, turn SAMP. The list stays up with long names.
   - UP/DOWN move through it, and [TRIG] plays the outlined sample.
   - NO puts the old sample back. Turn SAMP again and press YES: it keeps the new one.
3. **The browser.** In the list, FUNC + YES. Open a folder (YES), pick a sample (YES): the
   track plays it, and the page is back. Then RIGHT on a sample: RENAME it, and DELETE
   another (YES twice).
4. **The playhead.** On page 2 of ONESHOT, play a long sample: the double line moves
   across. P-lock STRT on a few steps: the line starts where each lock says. Try WERP and
   STRETCH too.
5. **STRETCH's bars.** On STRETCH page 2, set BARS to 4: three dotted lines between start
   and end.
6. **LFO on SAMP.** Load 4–5 samples, put an LFO (FREE, slow, some depth) on SAMP:
   successive notes step through your samples, with no silent ones.
7. **WERP's SEG**: three detents for each choice.
8. **Add in the import tool**: send two more samples with Add into empty slots. The
   others are still there.
9. **Record.** FUNC + VOICE, YES: the RECORDING screen draws the waveform as it comes in.
   YES stops: SAVING..., NORMALIZING... (a quiet recording comes back at full level).
10. **TRIM.** Move E and H (smooth, faster as you turn faster). Hold FUNC + YES: it plays
    START..END while held, and stops when you let go. YES: FILE NAME. Spell a name (FUNC +
    YES inserts, FUNC + NO deletes), YES: ASSIGN SAMPLE TO TRACK?, a [TRIG]: that track
    plays it. Then FUNC + NO on a second recording's TRIM drops it.
11. **SLICE's menu**: on a SLICE track, YES opens it (after using FUNC too). Its last two
    items lock slices onto placed trigs.
12. **GRID**: place trigs, YES on its page: CREATE LINEAR LOCKS puts slices 1, 2, 3 .. on
    them; RANDOM shuffles (YES again re-rolls); NO puts them back. Page 1's GRID icon
    changes with the slice count.
13. **KEYBOARD on GRID or SLICE with SLICE at NOTE**: trigs 1..16 play slices 1..16;
    KEYBOARD + UP: 17..32.

**Fixed.**
- **YES did nothing on TRIM, and on a SLICE track's page (no slice menu)**, after FUNC had
  been used once: FUNC's release carries no release flag, so v0.22..v0.24 kept FUNC
  "held" for good. FUNC is now read as it is.
- **SLICE's and GRID's menus** are drawn as soon as they open or move (they waited for the
  page's next redraw tick before).

**Known issues / not yet done.**
- **ONESHOT's FORWARD LOOP** sometimes not looping (your v0.24 report): not reproduced in
  the model yet (the loop region, the knob follow and a REV LOOP / FWD LOOP switch all loop
  there). The exact PLAY, STRT, LEN, LOOP and trig LEN when it happens would find it.
- **The preview** plays into the main mix at full level, after the master; it is not on a
  track, so the track's level, filter and FX do not touch it (as the DT2's preview).
- **Slices past 16 in KEYBOARD mode** follow the DT2: KEYBOARD + UP/DOWN (its octave) moves
  the keys on by 16 slices; PAGE stays the pattern page.
- **The browser picks among the samples already loaded.** The DT2's copies a sample from
  the +Drive into the slot; here every sample is in RAM from power-on, so picking one only
  sets SAMP.
- **One bank (A, 128 slots).** The DT2 has eight.
- **Presets from samples are not in this build.** It would need the DN2's own preset
  naming screen patched, and I left that alone rather than risk how presets save.
- **The playhead is the DSP's position at the start of each block**, so STRETCH's moves
  in 43 ms steps.
- **Not seen on hardware yet**: the playhead's rate on the real screen, the list's keys on
  the real panel, the LFO stepping through samples, and the import tool's folders. All
  were checked in the emulator, with the DSP's positions and the modulation mirror poked.

---

## v0.24 — PI (the Machinedrum's physical-model machines on PERC)

`DN2mod_v0.24_PI_OS1.11.syx`
sha256 `f5853cdb5947204c5ada072f96ea02eb1890a015a2bc151a697b0fe67401d78c`
Gate: CLEARED TO FLASH, 2026-10-25 (USB size 2,013,940 of 2,097,152; DSP image 1,047,296 of 1,048,575). Source: commit `7589d67`. Docs: `docs/md.md` ("v0.24: the tables' stream (`zpack`) and the P-I machines' room").

Everything in v0.23, plus:

**Adds.**
- **The Machinedrum's nine P-I machines on PERC's TYPE**, after GND-IM: **PI-BD, PI-SD,
  PI-MT, PI-ML, PI-MA, PI-RS, PI-RC, PI-CC, PI-HH** (the manual's P-I BD, SD, XT/MT, ML,
  MA, RS, RC, CC, HH, pages A-9 and A-10). Each is its DSP code and its host scale function
  from your MD firmware, ported as the other MD machines were, with the same page and
  parameter names as on the MD, and the same +6 dB as the other MD machines.
- How close they are to the MD (its own DSP code, run in an emulator, the golden runs in
  `test/test_md.py`): PI-MA exact; the others within 81 to 100 dB of the MD's own output
  (PI-BD 81, PI-RC 88, PI-MT 89, PI-ML 90, PI-RS 93, PI-SD 93, PI-HH 100; PI-CC by level).

**Changed.**
- **TYPE's range now covers 34 machines**, so a TYPE value saved in a kit may now pick a
  neighbouring machine (the knob is spread over 34 instead of 25). Set TYPE again on
  saved PERC kits.
- **The first hit after choosing any MD machine** is now the MD's own first hit (the
  machine's init runs after its parameters are read, as on the MD). Except **PI-ML**: on
  the MD its first note after choosing it is silent; here it plays, as the MD's second.
- The DSP's MD tables ship compressed and are decoded in the first 19 ms after power-on (as
  the sine was filled before); the tables are the same, word for word.

**Test** (after the regression check):
1. **Each P-I machine.** On a PERC track, turn TYPE through PI-BD ... PI-HH. Each shows its
   name as the MD does (P-I BD ... P-I HH) and its eight parameters, and plays.
2. **Against the MD**, if you have it to hand: the same parameters on both, by ear.
3. **The other MD machines** (TRX, EFM, GND) sound as in v0.23.
4. **Many at once.** Eight PERC tracks on P-I machines playing together: no dropouts.

**Known issues / not yet done.**
- **Not heard on hardware yet.** The P-I machines are checked against the MD's own code in
  the emulator, and the DSP's code against its model in the SHARC runner.
- The P-I machines are the heaviest MD machines (about 9,000 to 19,000 DSP instructions a
  44.1 kHz block each); the DSP's load with many at once is not measured on hardware.

---

## v0.23 — SLICE (its menus, its editor, SLICES on the trig keys)

`DN2mod_v0.23_SLICE_OS1.11.syx`
sha256 `d3468486559f4ad14c378a8b99d875b06ee2be31dde4c6cd69da37d97cc1c5ee`
Gate: CLEARED TO FLASH, 2026-10-24 (USB size 1,999,901 of 2,097,152). Source: commit `2f63d3e`. Docs: `docs/sampler.md` ("v0.23: SLICE's own menus, its editor, and SLICES on the trig keys").

Everything in v0.22, plus:

**Adds.**
- **YES on a SLICE track's page** opens the DT2's SLICE menu: **EDIT SLICE POINTS** and
  **CREATE SLICE GRID**. UP/DOWN pick, YES opens, NO closes.
- **CREATE SLICE GRID**: **SLICES** (E) 2–64 and **TR.DET** (H) off/on. YES makes the slices,
  NO cancels.
  - TR.DET off: an even grid.
  - TR.DET on: the sample is read back from the +Drive (a short "READING THE SAMPLE" wait),
    and a slice starts at each hit, up to SLICES of them.
- **EDIT SLICE POINTS**: the sample's waveform with its slices.
  - **LEFT/RIGHT** pick a slice. **E** START, **H** END and **D** LOOP move its points.
    **F** zooms; FUNC + F zooms the height. **G** scrolls.
  - Hold FUNC while turning for single-frame steps.
  - **FUNC + YES** adds a slice where the view is, and **FUNC + NO** removes the picked one.
  - **NO** leaves and saves.
- **Your slices are kept**: on the +Drive, and in the DSP at once, as soon as you leave the
  editor or make a grid.
- **SLICES on the trig keys**: on a SLICE track with **SLCE set to NOTE**, turn on
  **KEYBOARD** mode, and trig keys 1–16 play slices 1–16.
  - It records into patterns as notes, so playback hits the same slices.
  - The key lights still show the keyboard layout.
- **A sample with no slices now plays whole** on SLICE. Before, it played nothing, which is
  why SLICE seemed dead on samples sent without cue points.

**Test** (after the regression check):
1. **SLICE on a plain sample.** Put a sample with no slices on a SLICE track: it plays the
   whole sample.
2. **The grid.** YES on the SLICE page, then CREATE SLICE GRID. Set SLICES to 8, then YES.
   The page-2 markers show 8 slices, and SLCE 1–8 each play one.
3. **Transients.** Again with TR.DET ON on a drum loop: the slices start on the hits.
4. **The editor.** YES, then EDIT SLICE POINTS. Step through the slices with LEFT/RIGHT, move
   START and END, zoom in, and FUNC + YES to add a slice. NO leaves. Play the slices: your
   edits are heard.
5. **After power-off.** Power-cycle: the slices are still there.
6. **SLICES keys.** Set SLCE to NOTE and turn on KEYBOARD. Trig 1 plays slice 1, trig 2 slice
   2, and so on. Record a few into a pattern and play it back.
7. **Other tracks.** KEYBOARD mode on a WaveTone or ONESHOT track plays notes as before.

**Known issues / not yet done.**
- The DT2's **CREATE LINEAR LOCKS / RANDOM LOCKS** are not here.
- The SLICES keys work through KEYBOARD mode, not a TRIG MODE entry. The DN2's own SLICES
  entry exists but is switched off in its firmware, and turning it on would take five
  patches to stock code.
- The waveform in the editor is drawn from 1,024 points of the sample. At the deepest zoom
  it is coarse, but the slice points themselves are exact.
- Slices made on the instrument are kept in a 128 KB area at the end of the recordings'
  area, so the recordings' area is 128 KB smaller.
- **Not seen on hardware yet:** reading a sample back for TR.DET and the editor (checked
  against a model of the +Drive in the emulator), and the KEYBOARD path on the real panel.

---

## v0.22 — RECORDER (its own screen, trim/name/assign, 400 MB)

`DN2mod_v0.22_RECORDER_OS1.11.syx`
sha256 `accc18df58ef54348933a9830d9e9310e4bef521dcd33339fcb8ccf7ed718f94`
Gate: CLEARED TO FLASH, 2026-10-24 (USB size 1,995,356 of 2,097,152). Source: commit `e6810ac`. Docs: `docs/sampler.md` ("v0.22: the RECORDER is a screen of its own"), `docs/md.md` ("v0.22: level").

Everything in v0.21, plus:

**Adds.**
- **The RECORDER is a screen of its own**, as on the Digitakt II. **FUNC + VOICE** opens it
  over any page and on any track. The same combo closes it, and so does NO. (Stock's
  FUNC + VOICE unison toggle is replaced.) The page keys, PRESET, SETTINGS, TRK, PTN and
  SONG also close it. A recording keeps going after the screen closes. While it is up, its
  knobs and keys act on the recorder only and never touch the track's sound.
  - **A** SRC: **EXT L+R**, **EXT L**, **EXT R**, **MAIN**, **TRK1-16**. The screen shows
    only the input you chose.
  - **D** THRES, **E** DEST (the slot the recording goes to), **F** R.LEN, **G** R.STRT,
    **H** ARM. YES records, and YES again stops.
- **After a recording, the DT2's steps:**
  - **TRIM**: the waveform, with **E** START and **H** END. Hold FUNC for finer steps;
    LEFT and RIGHT nudge. **YES** keeps the trimmed part, **NO** keeps it all,
    **FUNC + NO** throws the recording away.
  - **NAME**: seven characters. A knob or UP/DOWN changes the letter, LEFT/RIGHT moves.
    **YES** saves the name, **NO** keeps RECnnn.
  - **ASSIGN**: press a **[TRIG] key** and that track plays the sample. A synth track
    becomes ONESHOT first. **NO** assigns none.
- **Recordings go to any slot**, not four fixed ones. They share a 32 MB area (about 5½
  minutes). DEST starts on the first empty slot and moves to the next empty one after each
  recording.
- **400 MB for samples** (it was 128 MB), on the +Drive and in the DSP's RAM: 368 MB of
  your own plus the 32 MB recordings area. At every power-on the DSP first checks that all
  of its RAM is really there (about 0.7 s). Only then does anything load past 128 MB; if
  the check fails, everything stays as in v0.21. `python tools/dn2samples.py hello` tells
  you which happened.
- **The Machinedrum machines are 6 dB louder**, level with WaveTone and FM Tone at their
  defaults. Their sound and parameters are unchanged.
- **The sample list:** **UP/DOWN** move through it, and **pressing the SAMP encoder**
  chooses and closes it.
- **GRID and SLICE** show the number of slices you chose (the box, the icon and the page-2
  markers), not up to 4.
- **LFO destinations:** a custom machine's unused parameters ("-") are gone from its list.
- **A browser import tool** (`tools/web/index.html`, on `main`/`checks`, not on `builds`).
  Open it in Chrome or Edge, from disk or a web host. Pick the Digitone II's MIDI ports,
  then drop or browse WAVs. It shows which slot each sample goes to, what is on the
  instrument now, the memory used, sent and left, and a transfer-time estimate. Then send.
  `dn2samples.py` also gains `dir`, which lists the slots.

**Fixes.**
- **Recording a track recorded the wrong thing or silence, and the meter moved on a silent
  track.** The recorder read the DSP's mix buckets by the wrong index. TRK1-16 now record
  and meter exactly that track.
- **TRK + CLEAR turned a sample, PERC, RESONATOR or CZ track into WaveTone.** It now keeps
  the machine and resets its sound.
- **ONESHOT went silent with LEN at its lowest, and a held looped note could stop for good
  while you moved STRT or LEN.** The region could become empty, and an empty region ends
  the note. Now ONESHOT always keeps at least a tiny region (32 frames, or 1/508 of the
  sample): the knobs' extremes play a very short loop, and a held note survives any sweep.

**Test** (after the regression check):
1. **The RAM check.** After power-on, run `python tools/dn2samples.py hello`. It should
   say "the DSP's RAM check: passed". Tell me if it says FAILED.
2. **The combo.** On any track and page, hold FUNC and press VOICE: the RECORDER fills the
   screen. FUNC + VOICE again closes it, and so does NO. Turn knobs A-H while it is up:
   the track's sound must not change.
3. **EXT input.** Set SRC to EXT L+R and play into the inputs: the meter must move. Try
   EXT L and EXT R. (The recorder reads the same input buffer the DN2's mixer plays, as the
   emulator shows, so this should work now. Tell me if it does not.)
4. **A track.** Set SRC to TRK1 with track 1 playing: the meter moves. On a silent track it
   stays still.
5. **Record, trim, name, assign.** YES, play, YES. TRIM shows the waveform: move START
   (E) and END (H), then YES. Spell a name, YES. Press trig 3: track 3 becomes ONESHOT and
   plays your recording from the trimmed start.
6. **FUNC + NO** on TRIM throws a recording away: its slot is empty again.
7. **After power-off.** Power-cycle: recordings, their trims and names are still there.
8. **MD level.** Play a PERC kick next to a WaveTone or FM Tone track at defaults: about
   the same loudness.
9. **The list, GRID/SLICE, TRK + CLEAR and LFO**, as described above.
   ONESHOT: hold a looped note and sweep STRT and LEN to both ends and back. It keeps
   sounding, and LEN at 0 plays a very short loop.
10. **The browser tool.** Open `tools/web/index.html` in Chrome, Connect, and check that
    section 4 lists what is on the instrument. Drop a few WAVs and send them.
11. **Over 128 MB** (only if test 1 passed and you have that many samples): send more than
    128 MB with the new `dn2samples.py`. All slots load after power-on.

**Known issues / not yet done.**
- **The 400 MB pool has not run on hardware before.** That is why the RAM check exists. If
  it fails, you lose nothing; the pool just stays at 128 MB.
- **No FUNC + YES preview on TRIM**, no zoom, and no normalising (the DT2 normalises
  recordings).
- **No trig-key audition** in the sample list. The DT2's TUNE ruler is still plain text.
- **The emulator does not change parameters on knob turns.** UP/DOWN in the sample list
  and the slice count from turning SLCE were checked in code and with set values, not by
  turning. The recorder's own knobs were checked in the emulator.
- **The LFO list filter** is checked by unit tests only, not in the emulator.

---

## v0.21 — KNOBS (RESONATOR and CZ PHASE page 1)

`DN2mod_v0.21_KNOBS_OS1.11.syx`
sha256 `173948455e1a7668ab0797403e1eb7923dfb69f437ddf8d1c744f9201cfa4094`
Gate: CLEARED TO FLASH, 2026-10-23 (USB size 1,991,417 of 2,097,152). Source: commit `8e3e5e7`. Docs: `docs/cz.md`.

Everything in v0.20, plus:

**Adds.**
- **RESONATOR's page** is drawn the way the Digitakt II's pages are. Its eight controls (TUNE,
  LEV, STRC, BRIT / DAMP, POS, EXCT, HIT) are knobs in the Elektron grid, each over its label.
- **CZ PHASE's page 1** is drawn the same way. DET and DCW are knobs. The choices (WAVE, SEL,
  OCT, MOD, KF, SUS) show their value by name in a box, for example SAW, OCT0, OFF, SUS1.
  The wave-pair picture is no longer on page 1; WAVE's box names the pair.
- CZ's envelope pages (2 and 3) are unchanged.

**Test** (after the regression check, and v0.20's tests if you have not run them):
1. **RESONATOR.** Put it on a track. Turn each of the eight knobs: the pointer follows, and
   the sound changes as before.
2. **CZ PHASE, page 1.** Turn WAVE: the box names the wave or pair. Turn SEL, OCT, MOD, KF and
   SUS: each box steps through its choices. DET and DCW are knobs.
3. **CZ pages 2 and 3.** They show the envelopes as before.

**Known issues.** Same as v0.20.

## v0.20 — FIXES (the buzz, the recorder, the pages)

`DN2mod_v0.20_FIXES_OS1.11.syx`
sha256 `e87c23626cc794547e65275176ae7f6cc914d73d86a086a09fa33d717641eb8f`
Gate: CLEARED TO FLASH, 2026-10-23 (USB size 1,991,619 of 2,097,152). Source: commit `61be36e` (the gate's own test fixes after it: `15b21f5`, `c69a379`, no firmware change). Docs: `docs/sampler.md` (the link), `docs/md.md` (the PERC page).

**Fixes.**
- **The buzz on WaveTone and FM after a sample or PERC track.** The cause was ours: the
  sample link (v0.14 to v0.19) wrote packets into 16 words of the frame the ColdFire sends
  the DSP 1,500 times a second. Those words were wrongly documented as unused. They are the
  DSP's per-track routing, so every packet (each recorder command, each check while
  samples loaded, and the whole load if the fast link was down) sent tracks' audio to the
  wrong places. That made the "fizzy" doubled sound, and only a reboot cleared it. v0.20
  never writes those words. Everything, commands included, now goes over the TDM slots
  stock leaves empty. The gate now checks the routing words in every period of every link
  test, so this mistake cannot come back unseen. The check fails on v0.19, as it should.
- **The RECORDER page flashing between two pages.** The page asked for a redraw without
  setting the screen's "redraw due" flag, so the UI pushed its other, undrawn buffer every
  other pass. It now asks the way stock pages do, 25 times a second. If the DSP does not
  answer, the RECORD box says **NO DSP / STATUS**. If the DSP does not echo our last
  command, it says **NO LINK / TO DSP**, instead of offering a YES that does nothing.
- **SLICE opened WaveTone's pages** (a table ended one machine short). Fixed: SLICE has its
  own pages.
- **The sample chooser:**
  - The old test sounds and their waveform are gone, so slots no longer all look alike.
  - A slot with nothing loaded says **EMPTY**.
  - A slot still loading says **LOADING**.
  - The arrows no longer close the list and change page while it is up.

**Looks.**
- **PERC is drawn as the Machinedrum's screen**, using its knobs, its 128 pointer
  positions, its fonts and its "clip" ties. The build reads them from your MD OS file, so
  none of the Machinedrum's art is in the repository. Page 2 lists the effects in the MD's
  order.
- **The sample machines' SRC page is drawn to the Digitakt II's own pixel geometry.** The
  geometry was measured from the DT2 OS 1.17 running in the emulator: its knob circles and
  pointers, the LEV fader, the SAMP box, the PLAY icon, the dotted empty place, the label
  font and the cell positions. LOOP's pointer is dotted while PLAY does not loop, as on the
  DT2.

**Test** (after the regression check):
1. **The buzz.** On track 1, WaveTone, play a few notes and listen. Put ONESHOT on track 2
   and play it. Open its RECORDER page (SYN page 3) for a few seconds. Go back to track 1:
   WaveTone must sound exactly as before, with no fizz. Do the same with FM Tone and with
   PERC instead of ONESHOT.
2. **If you have samples on the +Drive.** After power-on, while they load, play WaveTone
   and FM: clean.
3. **RECORDER.** The page must be steady, with no flashing.
   - The RECORD box says **YES RECORD NOW!** if the link works. It says **NO DSP** or
     **NO LINK** if not. Tell me which you see: this is the first test of the
     ColdFire-to-DSP TDM link on hardware.
   - If it says YES: press YES and talk into the input. It shows REC and the seconds.
   - YES again stops it. Play SAMP 124: your recording.
4. **The sample list.** Turn SAMP: slots without a sample say EMPTY. While the list is up,
   the arrows keep it up.
5. **PERC.** Its pages look like the Machinedrum's screen. Turn each knob: the MD-style
   pointer follows. The LEV bar on the left follows the track level.
6. **SLICE.** Choose SLICE: its own pages (TUNE, PLAY, SAMP, SLCE, LEN, LEV), not WaveTone's.
7. **Notes that start late.** Tell me if you still hear a note only after you page or turn
   a knob. I believe the routing fix covers this, but it is not proven.

**Known issues / not yet done.**
- **The ColdFire-to-DSP fast link has never been checked on hardware.** Loading samples and
  the recorder depend on it now. If test 3 says NO LINK, samples and recording will not
  work in this build, but nothing else is affected. The old fallback (the frame's words)
  was what caused the buzz, so it is gone for good.
- **No trig-key audition** in the sample list yet.
- **The arrows do not move the list**: SAMP's encoder does.
- **The DT2's TUNE box** shows its value as plain text. The DT2 draws a small ruler there,
  which is not reproduced yet.
- **Only the DT2's SRC page 1 has been compared pixel by pixel.** The emulator would not
  change page on the DT2 side, so page 2 and the RECORDER are laid out from the manual.

## v0.19 — SLICE

`DN2mod_v0.19_SLICE_OS1.11.syx`
sha256 `5bf20c2e9b2d602dd0fd122be459fa43983bfc7904793834b817d401cfd1cf1e`
Gate: CLEARED TO FLASH, 2026-10-23 (USB size 1,988,690 of 2,097,152). Source: commit `de12fa5`. Docs: `docs/sampler.md` (v0.19 section).

**Adds.**
- **SLICE**, the Digitakt II's sixth sample machine (DT2 OS 1.15 on), listed before GRID as on
  the DT2. Page: TUNE, PLAY, SAMP, SLCE (NOTE, 1..63), LEN (how many slices play on), LEV.
- **Your slices come from your WAVs**: `tools/dn2samples.py send` takes each WAV's cue points
  as its slices (most editors write them), or `--slices grid:16` (equal slices), or
  `--slices onsets` (it finds the hits), or `--slices none`. Up to 64 a sample; each runs to
  the next and loops at its start. They are kept with the sample on the +Drive.
- **SLCE NOTE**: the note picks the slice from C1 up, wrapping after the last, at the
  sample's own pitch, as on the DT2. Page 2 marks the slices on the waveform.
- Everything of v0.18's reader: its interpolation, fades and retriggers.

**Test** (after the regression check; **back up the +Drive first**; update
`tools/dn2samples.py` from the repo):
1. `python tools/dn2samples.py send --slices grid:16 yourloop.wav` (and a WAV with cue
   points with the default). Put SLICE on a track, SAMP on it.
2. SLCE 1, 2, 3...: each plays its slice; LEN 2, 4: plays on into the next slices.
3. SLCE NOTE, keyboard mode: C1, C#1, D1... play slices 1, 2, 3..., all at one pitch.
4. P-lock SLCE on steps: a chopped loop.
5. SYN page 2: the slices marked on the waveform, the played ones framed.
6. Power-cycle: the slices are still there.
7. `--slices onsets` on a drum loop: one slice a hit.

**Known issues.**
- No slice editor on the instrument (the DT2's SLICE menu, EDIT SLICE POINTS, CREATE SLICE
  GRID, linear/random locks): slices are made on the computer. A sample sent without slices
  plays nothing on SLICE.
- The DT2 keeps slices with the sound; here they belong to the sample (every sound using it
  shares them).

## v0.18 — the Digitakt II's own sample engine

`DN2mod_v0.18_DT2-ENGINE_OS1.11.syx`
sha256 `8ef50012e8dd0936c93ec5bb504583ca7c53830647ce45a0883d795abb8e6576`
Gate: CLEARED TO FLASH, 2026-10-23 (USB size 1,987,983 of 2,097,152). Source: commit `cbf5a1a`. Docs: `docs/sampler.md` (v0.18 section).

**Adds.**
- **The DT2's own reader** for ONESHOT, REPITCH, GRID and WERP: its 6-tap, 256-phase
  interpolator at 96 kHz and its 2:1 decimator, with the coefficients read from your DT2
  firmware file at build time. Against a bit-exact model of the DT2's code, ONESHOT agrees
  on 639 samples of 640 (the last within one 16-bit step). Pitched-up samples now alias as
  little as on the DT2.
- **STRETCH is the DT2's**: one read head at the pitch, jumping every 2048 samples so the
  region lasts BARS, with a 128-sample crossfade from the old head.
- **REPITCH** ignores the note and TUNE, as the DT2's does: the region simply lasts BARS.
- **GRID: SLCE 0 is NOTE** — the note picks the slice and the sample plays at its own pitch.
  LEN shows the number of slices.
- **WERP is played as the DT2 plays it**: its segment clock (the DT2's own arithmetic),
  segments starting on block boundaries, each a fresh note fading in while the previous
  one fades out under it.
- **BARS is 1, 2, 4, 8** (default 4) and **SEG is 1/32, 1/16, 1/8** (default 1/16), as on the
  DT2 OS 1.17.
- **Clicks gone**: a note's first block fades in (not ONESHOT from STRT 0, whose attack is
  kept, as on the DT2); a sample's end fades out over a block; a retrigger fades the old
  note out under the new one.
- PERC: the Machinedrum machines take a little less DSP (TRX-CY 30.5k -> 28k a block).

**Test** (after the regression check; **back up the +Drive first**):
1. ONESHOT on one of your samples: plays as before (same level at LEV 100); TUNE far up
   (+24, +36): cleaner than v0.17 (less metallic aliasing).
2. Start a sample mid-way (STRT > 0): no click at the start. FWD to its end: no click.
3. Retrigger a long sample quickly (a 16th-note pattern): no clicks between notes.
4. STRETCH on a drum loop at BARS 1/2/4/8: the loop lasts that many bars, pitch kept;
   TUNE changes pitch without changing the length.
5. REPITCH: the note and TUNE do not change it; BARS does.
6. GRID with SLCE NOTE: notes C1, C#1, D1... play slices 1, 2, 3...; at its own pitch.
7. WERP on a loop: SEG 1/32, 1/16, 1/8; MODE FWD/REV/loops; PLAY REV plays the segments
   backwards; FWD stops after the last segment, FWD LOOP goes round.
8. Your saved sounds with BARS/SEG from v0.13..v0.17 now read the DT2's values (see Known
   issues).

**Known issues.**
- BARS and SEG changed meaning (DT2's ranges): a sound saved on v0.13..v0.17 with a
  sample machine now shows the nearest DT2 choice.
- The reader costs about 9.5k DSP instructions a voice-block (a stock synth's), STRETCH
  about 6.4k; sixteen sample tracks at once plus heavy PERC machines have not been measured.
- The DT2's second declick (a zero-crossing mute it picks by flags not yet decoded) is not
  here; its loop-seam circular taps are as the DT2's code reads (not confirmable in the
  emulator).

## v0.17 — PERC is the Machinedrum

`DN2mod_v0.17_MACHINEDRUM_OS1.11.syx`
sha256 `9803119ed145485d8b5c9e1067eaec366b4bb24a8d08128f85634e5936cb878c`
Gate: CLEARED TO FLASH, 2026-10-23 (USB size 1,982,125 of 2,097,152; DSP 1,037,552 of 1,048,575). Source: commit `f98caa6`. Docs: `docs/md.md`.

**Adds.**
- **PERC's drum machines are the Machinedrum's own** (SPS-1 UW, OS 1.63): all 25 — TRX
  BD B2 SD XT CP RS CB CH OH CY MA CL XC S2, EFM BD SD XT CP RS CB HH CY, GND SN NS IM —
  ported from DSP2's code in your Machinedrum firmware file and checked against the MD's
  own output, case by case (most within 75..120 dB of it, several bit-exact). They run at
  the MD's 44.1 kHz and are resampled to the DN2's 48 kHz.
- **TYPE stays** (page 2, with the track effects AMD..FLTQ): it picks one of the 25 and
  is latched by each note, so p-locking TYPE still plays a different machine on each step.
- Page 1 is the machine's eight parameters under the MD's names; each knob lands on one of
  the MD's 128 positions.
- As on the Machinedrum, **the note does not tune** a machine (PTCH does).

**Test** (after the regression check; **back up the +Drive first**):
1. A PERC track: turn TYPE through all 25; each name shows and each sounds on a trig
   (TRX-MA, the maracas, builds up over a second).
2. P-lock TYPE on a few steps: each step plays its own machine.
3. Page 1: the eight names change with TYPE; turn each knob on a few machines.
4. Page 2: AMD..FLTQ still change the sound.
5. If you have your Machinedrum: same machine, same settings, side by side.
6. **DSP load**: eight PERC tracks of TRX-CY / EFM-CY / TRX-CH ringing together, with the
   rest of a busy pattern: listen for crackles or dropouts and report them.
   (`python tools/dn2sharc_load.py` on a usbprobe build measures it.)
7. The sample machines play your +Drive samples as before (SAMP 1..).

**Known issues.**
- **The four test sounds are gone from the image** (the Machinedrum's tables needed the
  room): SAMP 1..4 are empty until you send samples (`tools/dn2samples.py send`), which
  then load at every power-on as in v0.16.
- **TYPE's machines changed**: a sound saved with a PERC TYPE on v0.11..v0.16 (the Ravel
  set) now plays the MD machine at that TYPE position.
- **DSP cost**: the MD's machines are heavier than the Ravel ones: 3.5k..31k DSP
  instructions a block each (a stock synth is about 8..11k); TRX-CP/CY/MA/S2 and the EFMs
  are the heavy ones. A machine stops costing anything once its sound has died away, but
  many long cymbals at once could overload the DSP (crackles). Not measured on the
  instrument yet.
- For the first 0.7 s after power-on the DSP is still filling the MD's sine and tables
  (a note in that time sounds wrong).
- PERC's level (0.7 of the MD's full scale) is a guess; how it sits beside the DN2's own
  machines is for you to say.

## v0.16 — 96 MB of samples on the +Drive, recordings kept, the sample list

`DN2mod_v0.16_DRIVE_OS1.11.syx`
sha256 `98da318511036ff8acf8349f8f0d83c7052f35270a75774aa8570f0dd665af29`
Gate: CLEARED TO FLASH, 2026-10-22 (USB size 1,961,622 of 2,097,152). Source: commit `b502e6d`. Docs: `docs/sampler.md` (v0.16 section), `docs/link-research.md`.

**Adds.**
- **128 MB sample pool**: 96 MB for your samples (about 18 minutes of 16-bit mono at
  44.1 kHz, up from 5 MB), and four recorder slots of 8 MB (a recording runs up to 66 s).
- **Your samples live on the +Drive** and load at every power-on, as the DT2's do: the
  tool (`tools/dn2samples.py send ...`, update it from the repo) writes them straight to
  the +Drive's private region, then the instrument loads them into the DSP. `--keep` and
  `save` are no longer needed.
- **Recordings are kept**: when the RECORDER stops, the recording is saved to the +Drive by
  itself and SAMP 124..127 still hold it after a power cycle.
- **A fast link** to the DSP (spare TDM slots, about 0.7 MB/s; 20× v0.15's), every 64 KB
  checked by the DSP's own sums and sent again if wrong; if the fast link does not
  check out it falls back to the old one (slow, but always there).
- **Slots play as soon as they are in**: while a big pool loads, each sample becomes
  playable when its frames have arrived.
- **The sample list**: turning SAMP shows five sample names around the chosen one for a
  second, the chosen one framed.
- **The waveform** (SYN page 2) is drawn for every slot, the recorder's included, and for
  samples of any length.

**Test** (after the regression check; **back up the +Drive first**):
1. Power on with nothing sent: the four test sounds play as before (SAMP 1..4).
2. `python tools/dn2samples.py hello`: "sample link 3: room for 100,663,296 bytes".
3. `send` a folder of a few WAVs: the tool shows "to the +Drive" then "into the DSP"
   and says whether the fast link was used. Play them on SAMP 1..
4. Send something big (tens of MB): note the time "into the DSP" took, and whether it said
   "(slow link)".
5. Power-cycle: the samples come back by themselves (a big pool takes a while; small
   samples are playable first).
6. RECORDER: record a few seconds into SAMP 124 (YES, YES). Wait a few seconds, power-cycle:
   SAMP 124 still plays it, and page 2 draws its waveform.
7. Send samples again after recording: the recording is still in SAMP 124.
8. Turn SAMP on SYN page 1 or 2: the list of names appears and goes after a second.
9. `python tools/dn2samples.py status`: `fast_link` 1 is the fast link working; 0 is the
   fallback; `retried` counts chunks sent again.

**Known issues.**
- The fast link and the readback of recordings rely on two TDM details only the hardware
  can confirm (which 24 bits arrive, and that slots 14..15 come back from the DSP).
  If either is wrong the samples still load over the slow link (36 KB/s: 5 MB takes
  about 2.5 minutes; 96 MB would take most of an hour), and recordings are not kept
  (`status` shows `fast_link` 0). Please report what `status` says.
- A full 96 MB pool takes over two minutes to load at power-on even on the fast link.
- Writing to the +Drive happens while you play (64 KB at a time); a project save at the
  same moment waits for it.
- The sample list's timing comes from the audio clock; how it feels is for the
  instrument to say.

## v0.15 — DT2 pages, the RECORDER, track sampling, live loops

`DN2mod_v0.15_RECORDER_OS1.11.syx`
sha256 `ac54c048b93474ed8f0bd12abd07966b8589400710de75150f9c59c535df2edf`
Gate: CLEARED TO FLASH, 2026-10-22 (USB size 1,957,986 of 2,097,152). Source: commit `6032b50`. Docs: `docs/sampler.md` (v0.15 sections), `docs/link-research.md`.

**Adds.**
- **Loops and reverse follow the knobs while they play**: on ONESHOT, STRETCH and REPITCH,
  turning LEN, LOOP, STRT or PLAY changes a held loop at once (before, only the next trig
  did). GRID takes its slice at the trig; WERP its segments. A loop lasts as long as the
  track's AMP envelope, as on the DT2: set AMP's hold/sustain long to hear it loop.
- **One encoder click a choice** on PLAY, WERP's MODE, BARS, SEG, GRID, SLCE/LEN (GRID)
  and the recorder's SRC; ARM, R.STRT, CHAN and DEST step natively.
- **The header names the value**: REV / REV LOOP / FWD LOOP / FWD, 1/4, 1/16, OFF / ON,
  MONO L, TRK3, and SAMP shows the sample's name (KICK, your WAV's name, REC 1..4). No
  more "Prim." / "Harm.".
- **The DT2's SRC pages**: SYN page 1 the knobs (labelled), page 2 the same with the
  waveform, the machine box reading SMP; widgets redrawn after the DT2's (TUNE's value in
  its box, whole knob rings, the dotted square, BARS blocks, the SEG icon).
- **The RECORDER**, SYN page 3 of every sample machine, laid out as the DT2's: SRC (IN,
  MAIN, **TRK1..TRK16**), CHAN (MONO L+R / L / R), the RECORD NOW box (**YES** records,
  YES again stops), THRES, DEST (SAMP 124..127), R.LEN (MAX or steps at the tempo),
  R.STRT (THRES or PLAY: the first note of the pattern), ARM (turn to arm, turn again to
  stop), and an input meter. **Nothing about the recorder is saved with a sound** any
  more.
- CFAD is gone from ONESHOT (the DT2's ONESHOT has an empty place there).

**Test** (after the regression check; **back up the +Drive first**):
1. ONESHOT, SAMP 1 (KICK) or a longer sample of yours: SYN page 1 shows knobs with labels;
   SYN again: the waveform page; SYN again: RECORDER; SYN again: back to page 1.
2. PLAY: each click is one mode (FWD, FWD LOOP, REV LOOP, REV), and the header names it.
3. Set AMP hold/sustain long. PLAY FWD LOOP, hold a note (or a long trig): turn LEN and
   LOOP while it plays: the loop's end and start move at once. Switch PLAY to REV LOOP
   while it plays: it turns round. STRETCH and REPITCH: the same with LEN.
4. SAMP: the header shows KICK, SNARE, HAT, BEAT (or your samples' names).
5. WERP: SEG and BARS and MODE one click a choice; GRID: GRID, SLCE one click each.
6. RECORDER: a synth into the inputs, SRC IN, the meter moves with it. YES: the box shows
   REC and the seconds; YES again: stops. Page 1, SAMP 124: your recording.
7. THRES up to about the middle, ARM (turn H): the box says ARMED; play loud: it records.
   R.STRT PLAY, ARM, then start the pattern: it starts with the pattern.
8. SRC TRK3 (a track playing a pattern), YES, a few bars, YES; SAMP 125 (set DEST first):
   track 3's sound. SRC MAIN: the whole mix.
9. R.LEN 16 (steps): it stops by itself after a bar.
10. SAVE PROJECT with the RECORDER page showing ARM turned on, power-cycle, reload: nothing
    records on its own.

**Known issues.**
- Recordings are still lost at power-off (keeping them on the +Drive is the next build),
  and the waveform is not drawn for SAMP 124..127.
- The TRK sources and the input meter read DSP buffers whose meaning was read from the
  code (`docs/link-research.md`), not yet heard on the instrument: if TRK records the
  wrong track or the wrong level, say which.
- R.STRT PLAY starts at the first note any track plays, not at the PLAY key itself.
- The DN2's header is kept above the RECORDER (the DT2 shows a big "RECORDER" title).
- STEREO recording is not offered (the DN2's tracks are mono).
- The emulator showed the one-click-a-choice turns working, but its encoder is not a
  real one: how a fast spin feels is for the instrument to say.

## v0.14 — sampling, and CFAD

`DN2mod_v0.14_SAMPLING_OS1.11.syx`
sha256 `fd3253d66e16cd72c9ec7dc47e9b149820464a99588333b9cb134fe2beb0ac25`
Gate: CLEARED TO FLASH, 2026-10-22 (USB size 1,955,057 of 2,097,152). Source: commit `eb06398` (gated with the runner of `6a30218`). Docs: `docs/sampler.md` ("Page 2: sampling").

**Adds.**
- **Sampling**, as on the DT2: every sample machine (ONESHOT, WERP, STRETCH, REPITCH,
  GRID) has a **second page** (press **SYN** again): **REC** (the button fills when on),
  **SRC** (IN, IN L, IN R, or MAIN — the DN2's own mix), **THRS** (0 starts at once;
  above it waits for a hit that loud), **RLEN** (MAX = 21.8 s, else the seconds shown),
  **DEST** (the recorder's own slots, **SAMP 124-127**).
- What you record plays at once: set SAMP to its slot (124-127) on any sample track,
  and play it with every machine (GRID slices it, REPITCH fits it to BARS, ...).
- **CFAD on ONESHOT is heard now**: in FWD LOOP it crossfades the loop's end into the
  audio before LOOP, so a loop cut anywhere does not click. Drawn as a knob.
- Your USB samples use SAMP 1-122 (124-127 are the recorder's); the tool refuses more.

**Test** (after the regression check; **back up the +Drive first**, as always):
1. ONESHOT track, SAMP 1: CFAD (C) is a knob. PLAY to FWDL, LEN short, LOOP part-way;
   hold a note: with CFAD 0 the loop clicks, turned up it is smooth.
2. Page 2 (press SYN again): `Sampling (2/2)`, REC SRC THRS on top, RLEN (MAX) and DEST
   (`A 124`) below; the page dots show two pages.
3. A synth into the DN2's inputs. SRC IN, THRS 0, DEST 124: REC on, play a few seconds,
   REC off. Page 1: SAMP 124, play the track: your recording.
4. THRS up (half), REC on, wait (silence: nothing recorded), then play loud: it starts
   with the first hit.
5. SRC MAIN, DEST 125: record a pattern running on other tracks; SAMP 125 plays it.
6. RLEN to 1.0 s: the recording stops by itself after a second.
7. GRID on SAMP 125: slices of what you recorded.
8. `python tools/dn2samples.py send FOLDER` while a recording is in SAMP 124: your
   samples arrive in 1.., and SAMP 124 still plays the recording.
9. Leave REC off before SAVE (REC is saved with the sound; a sound saved with REC on
   starts recording when loaded).

**Known issues.**
- **Recordings are lost at power-off** and are not kept on the +Drive (`--keep` keeps
  only your USB samples): the ColdFire cannot read the DSP's memory back yet.
- The waveform is not drawn for SAMP 124-127 (same reason); the slot box shows the
  number.
- No input-level meter and no armed/recording indicator on page 2 (the DSP's state is
  not visible to the ColdFire); REC's button shows only that REC is on.
- One recorder: with REC on on several sample tracks, the lowest-numbered one records.
- The inputs are read as the DN2's engine converts them (the block the DSP's driver
  writes at `0x268538`); proven in the SHARC runner, not yet heard on the instrument.
  MAIN is the previous block's mix (one block, 0.7 ms, late).
- From v0.13: WERP/STRETCH/REPITCH are our readings of the manual; the widgets are close
  to the DT2's, not pixel-identical; the +Drive region (3 GiB in) and the DSP load with
  many STRETCH tracks are untested on the instrument.

## v0.13 — the Digitakt II's sample machines, and your samples

`DN2mod_v0.13_SAMPLER_OS1.11.syx`
sha256 `ae5637c4b5a04661179d7d36d1619901662958c0fa788f2328a7c0f659c61fdb`
Gate: CLEARED TO FLASH, 2026-10-22 (USB size 1,953,542 of 2,097,152). Source: commit `602ee63`. Docs: `docs/sampler.md`.

**Adds.**
- **Five Digitakt II machines** in MACHINE SEL, a section of their own after PERC,
  RESONATOR and CZ: **ONESHOT, WERP, STRETCH, REPITCH, GRID**.
- **Their pages look like the DT2's SRC page**: TUNE as the bipolar box, PLAY as the
  play icon, the dotted empty box, SAMP as the box with the bank letter and slot on top;
  ONESHOT and GRID show the sample's waveform across the middle with the start, end and
  loop (or slice) markers, STRT LEN LOOP (SLCE LEN GRID) under it and LEV as a pill;
  WERP, STRETCH and REPITCH show knobs, the SEG ring, MODE, BARS and the LEV fader.
- PLAY is REV, REVL, FWDL, FWD as on the DT2; SAMP 0 is OFF; BARS (1/8 to 16 bars)
  follows the DN2's tempo. Every control is an ordinary parameter: p-lockable (sample
  locks), an LFO destination, saved with the sound.
- **Four built-in test sounds** in slots 1-4 until you send your own: KICK, SNARE, HAT,
  BEAT.
- **Your own samples over USB**: `python tools/dn2samples.py send FOLDER --keep`
  (Windows, no packages; close Elektron Transfer first). The WAVs go to slots 1, 2, 3,
  ... with their names, and `--keep` stores them on the +Drive so they load at
  power-on. Up to 128 slots, 5 MB (about 54 s of mono at 48 kHz).
- They are kept in a part of the +Drive the DN2 never uses (above 3 GiB): projects,
  presets and kits are not touched.

**Test** (after the regression check; **back up the +Drive first**, as always):
1. MACHINE SEL: after CZ PHASE a dotted line, then ONESHOT, WERP, STRETCH, REPITCH,
   GRID, a dotted line, MIDI.
2. ONESHOT: the page as on the DT2 (TUNE box, PLAY icon, dotted box, SAMP box with
   `A --`). Turn SAMP (D) to 1-4: KICK, SNARE, HAT, BEAT appear as a waveform. Play.
3. PLAY: REV, REVL, FWDL (the loop marker appears, dotted), FWD. STRT and LEN move the
   markers and shorten the sound; a held note loops in FWDL.
4. GRID on BEAT: GRID (G) to 16, SLCE (E) through the hits, LEN (F) for several.
5. With a pattern running: REPITCH on BEAT, BARS 1, 2, 1/2 (speeds and pitch follow
   the tempo); STRETCH the same, pitch kept; WERP with SEG and MODE.
6. Your samples: `python tools/dn2samples.py hello` answers. Then
   `python tools/dn2samples.py send FOLDER --keep` with a few WAVs; when it says done,
   SAMP shows them and plays them; the waveform is theirs. Play a pattern on other tracks
   while it sends: nothing else should glitch.
7. Power-cycle: after the boot, SAMP shows your samples again and they play (the
   instrument loads them; give it a few seconds). `python tools/dn2samples.py forget`,
   power-cycle: the test sounds are back.
8. A sound with a sample machine: SAVE PROJECT, power-cycle, reload: machine and
   parameters come back.
9. Eight sample tracks at once with a pattern: listen for crackles (STRETCH is the
   heaviest).

**Known issues.**
- CFAD is shown but not heard yet (heard from v0.14).
- WERP, STRETCH and REPITCH are our own readings of the DT2 manual; the DT2's own
  algorithms are not public, so they are close in kind, not identical.
- The widgets are drawn in the DT2's shapes by our own code; they are close, not
  pixel-identical.
- No sampling from the inputs yet; no comb filter.
- The +Drive keep was proven in the emulator (save, clear, reload at boot, checksum
  checked) with the region moved inside the emulator's small device; the real region
  (3 GiB in) is untested until your unit runs it.
- The DSP's load with many STRETCH tracks has not been measured on the instrument.

## v0.12 — PERC pages and effects

`DN2mod_v0.12_PERC-FX_OS1.11.syx`
sha256 `c441b07c26e42a31b77ac3c366724fba7a7c84b5f7fa11ffab410b14a26dbb79`
Gate: CLEARED TO FLASH, 2026-10-21 (USB size 1,915,364 of 2,097,152, 181,788 to spare). Source: commit `0c682bf`. Docs: `docs/perc.md`.

**Adds / fixes.**
- **Labels follow TYPE.** v0.11's labels came from a copy of the sound that does not follow
  the knob, so they showed another machine's names (they only changed on a pattern change).
  Now they are read from TYPE as the page reads it: turn TYPE and every label changes
  with the name in the middle.
- **Page 1 is the machine:** its eight synthesis parameters on A–H, as on the Machinedrum
  (TRX-BD: PTCH DEC RAMP RDEC / STRT NOIS HARM CLIP).
- **Page 2 is TYPE and the Machinedrum's track effects**, ported from your Ravel code:
  AMD AMF EQF on the top row with TYPE; EQG FLTF FLTW FLTQ below. All off at their
  defaults (AMD 0, EQG centre, FLTF 0, FLTW full), so a sound plays as before until you
  turn them.
  - AMD / AMF: amplitude modulation depth and rate (0.1 Hz to 2.3 kHz).
  - EQF / EQG: one EQ band, 40 Hz to 19 kHz, ±18 dB.
  - FLTF / FLTW / FLTQ: a band filter, with a high pass at FLTF (0 is off) and a low pass
    at FLTF + FLTW (full is off), and resonance.
- **No stray ring.** A track that stops being PERC has its voice silenced, so coming back
  to PERC it waits for a note (the brief ring you heard on v0.11).
- Parameter 4 moved from one WaveTone record to another to free a record for FLTQ: on
  PERC sounds saved with v0.11, knob D of page 1 starts from a different value.

**Test** (after the regression check):
1. A PERC track: turn TYPE (page 2, A) slowly through all 24. On page 1 the labels change
   with the machine every step (TRX-BD: PTCH DEC RAMP RDEC STRT NOIS HARM CLIP; TRX-CP:
   CLPY TONE HARD RICH RATE ROOM RSIZ RTUN; GND-NS: DEC and seven `-`).
2. On a few machines, turn each labelled knob while it plays: each does what it says.
3. Page 2: with a pattern running, turn AMD up (tremolo), then AMF (its rate); EQG away
   from centre and sweep EQF; FLTF up (thinner), FLTW down (darker), FLTQ up
   (resonant). Return them to their defaults: the sound is back as it was.
4. The LFO DEST list on a PERC track shows the machine's names and AMD..FLTQ.
5. Switch a ringing PERC track to another machine and back (MACHINE SEL): no ring until
   the next trig.
6. Eight PERC tracks at once, some with the effects on: listen for crackles.
7. SAVE PROJECT, power-cycle, reload: TYPE, the parameters and the effects come back.

**Known:**
- The header line and LFO lists take the names of the machine the PERC page last showed:
  switching to another PERC track shows its names once its SYN page is drawn.
- PERC's code in L2 and the DSP's load with many PERC tracks: as v0.11.
- A sound saved with PERC, loaded on stock firmware, loads as FM Tone.

---

## v0.11 — PERC

`DN2mod_v0.11_PERC_OS1.11.syx`
sha256 `9e44b90562348210be34a8edb549599b35306795a94507e5db6ddf340764f13d`
Gate: CLEARED TO FLASH, 2026-10-20 (USB size 1,914,556 of 2,097,152, 182,596 to spare). Source: commit `5ff5e05`. Docs: `docs/perc.md`.

**Adds.**
- **PERC**, in MACHINE SEL where Waverider was (after Swarmer): your Ravel PERC drum
  machines on the Digitone, one a track. **TYPE** (page 1, A) picks one of 24:
  TRX BD B2 SD XT CP RS CB CH OH CY MA CL XC, EFM BD SD XT CP RS CB HH CY, GND SN NS IM.
  The middle of the page names it (`TRX-BD`, `Bass Drum`).
- **Eight parameters** follow it: B–H on page 1, A on page 2, named per machine as in
  Ravel (TRX-BD: PTCH DEC RAMP RDEC STRT NOIS HARM CLIP; `-` where a machine has fewer).
  The names also show in the header line and the LFO destination lists. Every one is a
  normal parameter: p-locks, LFOs, SAVE/LOAD all work.
- A note keeps the machine TYPE had when it started; the parameters are live.
- **Waverider is removed** (its tables, display and osc 2). A saved Waverider sound
  loads as PERC.
- Inside: PERC's code runs from the DSP's L2 memory (it is too big for the L1 space the
  other machines use), checked bit for bit in the runner against the same program run
  in Python, which is itself checked against your C.

**Test** (after the regression check):
1. A new track: MACHINE SEL → PERC. Page 1 shows TYPE and TRX-BD / Bass Drum; trig it.
   A kick.
2. Turn TYPE through all 24: the name, the description, the dot and the labels follow;
   trig each. All 24 sound (several peak loud: TRX-CB, TRX-MA, GND-IM, as in Ravel).
3. On a few machines turn each labelled knob while a pattern plays; a `-` knob does
   nothing.
4. Note pitch: play the track chromatically from the keys (TRX-RS, EFM-BD): pitch follows.
5. P-lock TYPE on one step and a parameter on another; an LFO on PTCH. Check the LFO
   DEST list shows PERC's names while the PERC track is active and WaveTone's on a
   WaveTone track.
6. **Load:** eight PERC tracks playing at once (a busy beat). Listen for crackles or
   dropouts, and check the stock tracks and FX still sound right.
7. SAVE PROJECT with a PERC track, power-cycle, reload: TYPE and the parameters are
   back.
8. RESONATOR, CZ, PING, SHIFT and GRAN as in v0.10.

**Known:**
- PERC's code in L2 (`0x200c0000`) is memory the stock firmware never touched in the
  emulator (from a fresh boot of the engine, every stock machine); untested on hardware.
  The DSP's load with many PERC tracks is not measured on the instrument (step 6).
- Selecting PERC starts from WaveTone's knob defaults, not each machine's Ravel defaults.
- P-I (the modal machines) is not ported.
- A sound saved with PERC, loaded on stock firmware, loads as FM Tone.

---

## v0.10 — GRAN, osc 2, voice stealing

`DN2mod_v0.10_GRAN_OS1.11.syx`
sha256 `fb18ef71eda483bd0592b145fd6b567b340c0317cc8c092fcf52b88ce8400910`
Gate: CLEARED TO FLASH, 2026-10-20 (USB size 2,080,802 of 2,097,152, 16,350 to spare).
Source: commit `456d4b9`. Docs: `docs/gran.md`, `docs/w3-osc2.md`, `docs/cz.md`
("Voice stealing"), `docs/ping.md`.

**Adds.**
- **Voice stealing on RESONATOR and CZ.** The newest notes sound, up to each machine's
  cap (RESONATOR 4, CZ 6); the oldest is stolen. With the dynamic voice setting, notes no
  longer drop out.
- **TYPE by name** on the FLTR page: PING shows SVF / LADR / VCFQ / LPG; SHIFT's MODE
  shows UP / DOWN / BOTH.
- **Waverider osc 2** on page 2: DETN LEV POS TBL / - MPOS MLEV -. Its LEV starts at 0 (off),
  so saved Waverider sounds play exactly as before.
- **GRAN (GRAINS)**, a granular effect as a new filter type, last in the FLTR list:
  SIZE DENS MODE SPRD on the bottom row, FDBK and MIX on the top, DRIV on page 2. MODE is
  NORM / UP / DOWN / REV. **MIX starts at 0: turn it up to hear it.**
- Inside: PING's and SHIFT's tables moved to the DSP's DDR to make room; they are
  checked bit for bit as before.

**Test** (after the regression check):
1. RESONATOR, then CZ, with the Voice Setup page on dynamic allocation: play fast
   chords and runs of 8+ notes. No dead notes; when the cap is reached the oldest
   note cuts off.
2. The same with a fixed 8 voices: as v0.9.
3. FLTR page on PING: turn TYPE; the cell reads SVF, LADR, VCFQ, LPG. On SHIFT, MODE reads
   UP, DOWN, BOTH. On Multi-Mode the TYPE cell is the stock picture.
4. Waverider: load a saved Waverider sound; it sounds the same as on v0.9. Page 2: turn
   LEV up, then DETN (+7 is a fifth), POS and TBL (the wave and the name follow), then
   MPOS/MLEV with a scanner RATE set on page 1.
5. Any machine, FLTR > GRAINS. MIX up. Try each MODE; SIZE short and long; DENS; SPRD
   away from the centre; FDBK high (it should build and smear but stay bounded).
6. SAVE PROJECT with a GRAN track and a Waverider osc-2 sound; power-cycle; reload:
   both come back.
7. CPU: a few tracks on GRAN at once, and 8 Waverider voices with osc 2 on. Listen for
   crackles.

**Known:**
- GRAN's buffers sit in DSP memory (DDR at `0x81400000`) that nothing has used before on
  the instrument. The same DDR area holds Waverider's tables and RESONATOR/CZ state,
  which play fine on your unit. This exact range is untested on hardware.
- A sound saved with GRAN, loaded on stock firmware, loads as Multi-Mode.
- Osc 2 shares osc 1's scanner (no RATE or MOVE of its own).

---

## v0.9 — CZ release

`DN2mod_v0.9_CZ-release_OS1.11.syx`
sha256 `850bd00abd6f9f84c112e7ac7d6681339bdcb9e2542286337357e9f7c4a51c2d`
Gate: CLEARED TO FLASH, 2026-10-19 (USB size 2,076,863 of 2,097,152). Source: commit
`b782505`. Docs: `docs/cz.md` ("The release").

**Adds.** CZ PHASE's DCW envelope now behaves like the CZ's at key-up: it holds on
the SUS step while the note is held, and on note-off runs on from the step after SUS
to step 8 (a key-up before SUS is reached jumps straight to the release). NOSUS runs
all eight steps as before. Everything else is as v0.8.

**Test** (after v0.8's list):
1. CZ PHASE, SUS2, short R3–R8, L3 high, L4–L8 falling to 0. Hold a note: the tone
   holds after its first sweep. Let go: the second part of the sweep plays as the AMP
   release fades it. (Give the AMP page a release long enough to hear it.)
2. Same with sequencer trigs of different lengths: longer trigs hold longer.
3. Release before the sweep reaches SUS: it jumps to the release part.
4. NOSUS: the whole sweep runs whatever the note length.

**Known:** the note-off is the frame flag that releases the DN2's ADSR amp envelope
(measured in the DSP emulator); that the ColdFire sends it for a CZ track as for
WaveTone is for the instrument to confirm. If it does not, the envelope simply holds
on SUS as in v0.8.

---

## v0.8 — CZ PHASE, sized for the USB upgrade

`DN2mod_v0.8_CZ_OS1.11.syx`
sha256 `5301fb4169f9d5f97c35109a15216c847e69106b56e06dc571ca4f6562fdf897`
Gate: CLEARED TO FLASH, 2026-10-18, including the new USB-size check (2,076,863 of
2,097,152 bytes, 20,289 to spare). Source: commit `89b057b`. Docs: `docs/cz.md`,
`docs/usb-upgrade-limit.md`.

**What it is.** v0.7's contents (CZ PHASE, RESONATOR, SHIFT, PING, Waverider W2) in an
image small enough for the OS's USB upgrade: Waverider's factory set is **9 tables**
(PRIM HARM PWM SYNC VOX FM FOLD ORGN RESO); BITS and PHAS are out. v0.4 to v0.7 never
install over USB (see the top).

**Test:** flash over USB from Transfer as usual; it should finish and reboot like stock.
Then the v0.7 tests below (CZ, 1–11), then v0.6 (RESONATOR), v0.5 (SHIFT) and v0.4
(PING) — none of them has run on hardware yet — and Waverider: TBL now steps through 9
tables (a saved Waverider sound may land on a different table).

**Known:** as v0.7 (CZ's steps after sustain do not run at note-off). The image is 20 KB
under the USB limit; new features must pay for their size.

---

## v0.7 — CZ PHASE (Casio CZ phase-distortion machine) — WITHDRAWN (over 2 MiB, see the top)

`DN2mod_v0.7_CZ_OS1.11.syx`
sha256 `0751bb0dfab83d4e9d227db7d1f9eb1ce2a1967b0e93d3db40e5901cf56c4527`
Gate: CLEARED TO FLASH, 2026-10-18. Source: commit `37fd1f4`. Docs: `docs/cz.md`.

**Adds.** A new machine, **CZ PHASE**, in MACHINE SEL after RESONATOR: the CZ-101 /
CZ-3000's phase distortion. Eight waves (saw, square, pulse, double, saw-pulse, and the
three resonance waves) and their pairs, two lines, ring and noise, and the CZ's 8-step
DCW envelope across pages 2 and 3. The DCA is the DN2's AMP page. Polyphonic up to
**6 voices** (a 7th and 8th are silent, by design). Everything else is as v0.6.

    page 1  WAVE  SEL   DET   OCT   /  MOD   DCW   KF    SUS
    page 2  R1    R2    R3    R4    /  L1    L2    L3    L4
    page 3  R5    R6    R7    R8    /  L5    L6    L7    L8

| control | what it does |
|---|---|
| WAVE | 33 choices: the 8 waves, then pairs (e.g. SW+SQ) that alternate cycle by cycle |
| SEL | lines: 1, 2, 1+1' (line 2 detuned), 1+2' (line 2 detuned, octave, MOD) |
| DET | line 2 detune, ±1 semitone |
| OCT | line 2 octave: 0, +1, −1 |
| MOD | in 1+2': RING, OFF, NOISE |
| DCW | how far the envelope bends the wave (0 = sine) |
| KF | key follow: higher notes duller |
| SUS | which step the envelope holds on (SUS1–SUS8), or NOSUS |
| R1–R8 / L1–L8 | the DCW envelope: rate and level of each step |

Page 1 draws the wave pair as it sounds at the top of the envelope; pages 2 and 3 draw
the envelope, the page's four steps solid, the sustain step marked.

**Test:**
1. FUNC + SYN, scroll to **CZ PHASE** (after RESONATOR), YES.
2. Page 1 reads SAW 1 DET OCT0 / OFF DCW KFOFF SUS1 with a wave in the middle. Turn
   WAVE: the label and the picture change (SAW, SQR… then pairs like SW+SQ).
3. Play: a bright saw that settles. DCW to 0: a pure sine. DCW up: brighter.
4. Pages 2 and 3 (press SYN again): the envelope picture follows R1–R8 / L1–L8. Set
   SUS to NOSUS and short rates: a plucky sweep; long rates: slow filter-like sweeps.
5. SEL 1+1' with DET a little off centre: chorus-like doubling. SEL 1+2', OCT +1,
   MOD RING: bell tones; MOD NOISE: a gritty, noisy line.
6. WAVE on RS1 / RS2 / RS3 with the envelope sweeping: the CZ resonance sweep.
7. Chords up to 6 notes (VOICE SETUP 6 or fewer): all sound.
8. **Load test:** 6 CZ voices plus 4 RESONATOR voices plus a busy pattern: any crackle?
   (Not measured on hardware; about 7,700 cycles a CZ voice a block, by instruction count.)
9. Save a CZ sound, reload: still CZ PHASE. Save the project, power-cycle, reload.
10. WaveTone's page 3 still shows its own envelope widgets (this build re-routes page 3
    for CZ tracks only).
11. RESONATOR (moved its tables and scratch to make room), PING, SHIFT and Waverider
    briefly, as in v0.6.

**Known:** the steps after the sustain step do not run at note-off yet (the envelope
holds on SUS until the next note; the frame's note-off is not located). The AMP
envelope still ends the note. One wave choice and one DCW envelope for both lines
(the DN2 sound has 25 machine parameters). A CZ sound loads as FM Tone on stock firmware.

---

## v0.6 — RESONATOR (Rings-style machine) — WITHDRAWN (over 2 MiB, see the top)

`DN2mod_v0.6_RESONATOR_OS1.11.syx`
sha256 `920ee105803cd1114770b38bdf94b8de325539c73b31371144795d495f5dd847`
Gate: CLEARED TO FLASH, 2026-10-18. Source: commit `8e6854e`. Docs: `docs/rings.md`.

**Adds.** A new machine, **RESONATOR**, in MACHINE SEL after WAVERIDER. Each note hits a
bank of 24 resonant modes with a mallet or a noise burst: strings, marimba bars, bells,
plates, glass and drums. Polyphonic up to **4 voices** (set the track's VOICE SETUP to
4 or fewer; a 5th and 6th voice are silent, by design, to keep the DSP load bounded).

    TUNE  LEV   STRC  BRIT  /  DAMP  POS   EXCT  HIT

| control | what it does |
|---|---|
| TUNE | pitch, ±5 octaves |
| LEV | level (100 = unity) |
| STRC | structure: left = harmonic (a string), middle = a bar (marimba), right = a plate / bell |
| BRIT | brightness: the mallet's hardness, and how fast the high modes die |
| DAMP | decay, 0.1 s to 12 s |
| POS | where it is hit: the middle mutes every other mode (hollow), the edge keeps them all |
| EXCT | the exciter: left = mallet, right = a noise burst, between = both |
| HIT | how hard it is hit |

The page draws the modes as lines: STRC moves their spacing, POS their heights.

**Test:**
1. FUNC + SYN, scroll to **RESONATOR** (after WAVERIDER), YES. VOICE SETUP: 4 voices.
2. The page reads TUNE LEV STRC BRIT / DAMP POS EXCT HIT, with the lines in the middle.
3. Play notes: a long, bright string (the defaults). Sweep STRC left to right: string →
   marimba → bell. Then BRIT and DAMP short for drums; POS for hollow vs full.
4. EXCT to the right with a low note: a noisy, struck plate.
5. Chords of 3–4 notes: all sound. A 5-note chord with VOICE SETUP above 4: the extra
   notes are silent (expected).
6. **Load test:** 4 voices ringing with long DAMP plus a busy pattern on other tracks:
   any crackle or dropouts? (Not measured on hardware yet; estimated ~8 % of the DSP.)
7. RESONATOR through PING and SHIFT (FLTR page): works on it like any machine.
8. LFO page on a RESONATOR track: DEST shows Structure, Brightness, Damping…; a
   WaveTone or Waverider track: their own names.
9. Save a RESONATOR sound, reload: still RESONATOR. Save the project, power-cycle,
   reload.
10. The v0.5 / v0.4 tests briefly (PING, SHIFT, Waverider as before).

**Known:** MODAL only (the plucked STRING model in the first demo is not in the machine:
a delay line a voice does not fit the DSP memory; STRC at the left is the string-like
setting). Low notes with the bright default can push into a soft limiter (LEV down).
A RESONATOR sound loads as FM Tone on stock firmware.

---

## v0.5 — SHIFT (frequency shifter) — WITHDRAWN (over 2 MiB, see the top)

`DN2mod_v0.5_SHIFT_OS1.11.syx`
sha256 `1ff987df0d6dd8ef3ed718682bf9e899b1f9af2fe8b71995c29d66a63e315e98`
Gate: CLEARED TO FLASH, 2026-10-18. Source: commit `be8d0ad`. Docs: `docs/shft.md`.

**Adds.** An 8th filter type, **SHIFT**, last in the FLTR tab (after PING), on every
machine. A frequency shifter: every partial moves by the same number of Hz, so sounds
go metallic and bell-like, small shifts shimmer, and feedback makes the endless
"barber-pole" climb. It takes the track's filter slot (no low-pass on a SHIFT track;
BASE / WDTH on page 2 still work).

    FLTR page 1   ATK  DEC  MIX  -    /  SHFT FDBK MODE ENV
    FLTR page 2   DRIV  .    .   KEY.T / BASE WDTH BW.RT RSET

| control | what it does |
|---|---|
| SHFT | the shift: centre (64) is none, left shifts down, right up, to ±2.5 kHz; fine near the centre |
| FDBK | feedback through the shifter (the barber-pole), soft-limited |
| MODE | thirds: UP (shifts the way SHFT points), DOWN (the opposite way), BOTH (both sidebands: ring-mod bells) |
| ENV | the envelope's push on the shift (centre is none) |
| ATK / DEC | the envelope, restarted by each note |
| MIX | dry → wet |
| DRIV | level into the shifter |
| KEY.T | the shift follows the note |

Also: the DSP code's empty blocks now load as "fill" blocks, as Elektron's own code
does; the DSP memory after boot is identical, with 10.6 KB more room in the upload.

**Test:**
1. A WaveTone or FM track: FUNC + SYN, RIGHT to FLTR, scroll to **SHIFT** (last), YES.
2. The FLTR page reads ATK DEC MIX - / SHFT FDBK MODE ENV.
3. MIX to the top. SHFT a little right of centre on a held chord: slow shimmer. Further:
   metallic. Left of centre: shifts down.
4. MODE through its thirds (UP, DOWN, BOTH) with SHFT ~ 3/4 right.
5. FDBK up with SHFT just off centre on a long note: the endless climb (or fall). Turn
   FDBK fully up: it must stay controlled, never blast.
6. ENV up, short DEC, on hits: a zap on each note.
7. PING and SHIFT on different tracks at once; then switch a SHIFT track back to
   Multi-Mode: stock labels return and it sounds as before.
8. Save a sound with SHIFT, load it back: still SHIFT. Save the project, power-cycle,
   reload.
9. The v0.4 PING tests, briefly.

**Known:** SHFT's readout is Multi-Mode's cutoff number, not Hz (64 = no shift); MODE's
icon is Multi-Mode's LP/BP/HP picture; REL on page 1 does nothing (`-`).

---

## v0.4 — PING filter — WITHDRAWN (over 2 MiB, see the top)

`DN2mod_v0.4_PING-filter_OS1.11.syx`
sha256 `86fc590931251776b14b7bad075336177f5b20aca60fc6c8bf557ec892d427dc`
Gate: CLEARED TO FLASH, 2026-10-13. Source: commit `43e4d58`. Docs: `docs/ping.md`.

**Adds.** A 7th filter type, **PING**, last in the FLTR tab of MACHINE SEL
(FUNC + SYN, then RIGHT to the FLTR tab). It works on every machine, the stock ones
included. A resonant filter with its own fast envelope and a built-in strike, made for
liquid, hard-hitting pings and percussion.

    FLTR page 1   ATK  DEC  CURV STRK  /  FREQ RING TYPE ENV
    FLTR page 2   DRIV  .    .   KEY.T /  BASE WDTH BW.RT RSET

| control | what it does |
|---|---|
| TYPE | the core, in four ranges low to high: **SVF** (clean, glassy), **LADR** (Roland-style, thick), **VCFQ** (Serge-style ping), **LPG** (vactrol low-pass gate, the bongo) |
| FREQ | the cutoff / the ring's pitch |
| RING | how long it rings (the resonance) |
| ATK / DEC | PING's own envelope, from 0.1 ms |
| CURV | the envelope's curve: log ← lin → exp |
| STRK | the level of the built-in strike (the "hit") |
| ENV | the envelope's depth on the cutoff |
| DRIV | the drive into the filter |
| KEY.T | how far the cutoff follows the note |

**Test:**
1. A WaveTone or FM track: FUNC + SYN, RIGHT to FLTR, scroll to **PING**, YES.
2. The FLTR page shows ATK DEC CURV STRK / FREQ RING TYPE ENV, with the curve under
   FREQ and RING moving as you turn them.
3. TYPE at the top (LPG), FREQ mid, RING up, DEC short: a round, bongo-like ping.
   Then each TYPE range (SVF, LADR, VCFQ) by ear. **Note how each sounds**, and any
   setting that is too quiet, too loud, harsh or blown out.
4. Turn STRK up and down; CURV left and right with a long DEC.
5. Choose another filter (e.g. Multi-Mode): the stock labels (SUS, REL, RESO) come back
   and it sounds as before.
6. Save a sound with PING, load it back: still PING. Save the project, power-cycle,
   reload.
7. **Load test:** PING on 4–8 tracks playing at once: any crackle or dropouts?
8. The v0.3 tests, briefly (Waverider still as before).

**Known:** TYPE's icon is Multi-Mode's LP/BP/HP picture, not the four PING names; the
curve drawn is Multi-Mode's shape. A sound saved with PING loads as Multi-Mode on stock
firmware.

---

## v0.3 — Waverider W2

`DN2mod_v0.3_Waverider-W2_OS1.11.syx`
sha256 `8cd7236c2e84b8e931174b91c99f16393cd899b6bcd602ea6de044ffee194da0`
Gate: CLEARED TO FLASH, 2026-10-11. Source: commit `3514819`. Docs: `docs/w2-scanner.md`.

**Adds.** Every control on Waverider's page 1, and a scanner (a per-voice modulator):

    TUNE   LEV    POS    TBL   /   RATE   MPOS   MLEV   MOVE

LEV (level), RATE (scanner speed), MPOS (sweep depth on POS, ±), MLEV (depth on level,
±), MOVE (shape: TRI SAW RAMP SQR RND S&H ONE ENV). Waverider's names in the LFO and
modulation destination lists. Defaults change nothing in a v0.2 sound.

**Test:**
1. A v0.2 sound sounds exactly as before.
2. Page 1 shows all eight: LEV, RATE, MPOS, MLEV, MOVE (with the shape's name).
3. MPOS up, RATE ~60, MOVE `TRI`: the timbre sweeps the table. Try `ONE`, `RND`, `S&H`.
4. MLEV up with MOVE `ENV`: each note decays. MLEV down with `SQR`: a gate.
5. LFO page on a Waverider track: DEST lists *Wave Table*, *Wave Position*,
   *Scan Rate*… A WaveTone track: WaveTone's names, unchanged.

---

## v0.2 — Waverider W5 (superseded, no download)

Built before the ship gate existed, so it is not offered; v0.3 and later contain all
of it. 11 factory tables (`PRIM HARM PWM SYNC VOX FM FOLD ORGN RESO BITS PHAS`), TBL
shows the table's name, POS glides (~21 ms) instead of stepping, the wave display
follows what you hear. Docs: `docs/w5-tables.md`.

## v0.1 — Waverider (superseded, no download)

Built before the ship gate existed. WAVERIDER in MACHINE SEL: a wavetable machine,
polyphonic (set VOICE SETUP above 1), two tables, TUNE / POS / TBL. Flashed and
working on the owner's unit, 2026-10-11.

---

**About where the files live.** The repository's `.gitignore` says it holds no
Elektron firmware, original or modified: a modified build is Elektron's OS with our
changes in it. That keeps `main` safe to make public one day. The builds branch is
private with the repository; **delete the `builds` branch before the repository is
ever made public.**
