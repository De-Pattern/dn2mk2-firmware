# FLEX: live-buffer machine (design settled 2026-11-10, not yet built)

Owner, 2026-11-09 (first design) and 2026-11-10 (this revision, after the Discord discussion and
the review of BOUNCE). Replaces BOUNCE (removed in v0.48: docs/bounce-removal-plan.md). Built on
the coupled emulator (ColdFire and DSP together), so record -> buffer -> note-trig playback is
tested end to end before it ships. BOUNCE passed every separate check and played nothing on the
unit: its trigs fired and takes were made; the track never played its buffer.

## Purpose (owner, 2026-11-10)

Capture perfectly timed loops from CPU-heavy tracks while the sequencer runs, then play them from
FLEX with ordinary note trigs, and mute the source to free its DSP time. Example: track 1 an
expensive Monomachine patch; FLEX on track 16 records exactly 16 steps of it from a one-shot
recorder trig on step 1; a note trig on step 1 plays the loop; track 1 is muted.
Timing accuracy and reliable playback come first; nothing that compromises them goes in.

## Decisions (owner, 2026-11-10)

- **Single buffer** per FLEX buffer slot (always the owner's intent). No take swapping.
- **No Q.PLAY.** Playback is note trigs, already on the grid. BOUNCE's Q.PLAY (when a finished take
  replaced the playing one) was ours, not the Octatrack's, and is not carried over.
- **Q.REC: a trigless way to record.** YES while the sequencer runs waits for the next Q.REC
  boundary, then records R.LEN steps. ("Start at the next step 1" from Discord is Q.REC = PLEN.)
- **Playing while recording is allowed**, as the Octatrack: a note on the recorder trig's step
  plays the audio as it arrives. Pitched up, the playhead catches the write head (stock Octatrack
  behaviour too: accepted).
- **Saving a buffer as a sample: included.**
- **No BUS matrix** (owner, 2026-11-10, later): the sources are the recorder's own, TRK1..16, IN
  and MAIN, as they are today. MAIN covers "several tracks at once" (mute what should not be in
  it). The matrix stays a future idea.
- **Stereo: out of scope.** Takes are the recorder's format.
- Four detents a choice on every multi-choice knob. Screens from the handoff's mockups (below).

## The core idea: a buffer is a region plus a valid-frames count, owned by the DSP

Each of the 8 buffers: an address and length in the recordings area (allocated on first record,
R.LEN at the tempo) and a **valid-frames** count. The DSP's recorder raises the count as it writes
and reports start, progress and end to the ColdFire (BOUNCE's ColdFire predicted the end with a
timer). A FLEX voice never reads past the count. So:
- a take that ends early or is cut off leaves exactly what was written, and plays that;
- a note during a recording plays what has arrived (one block, ~0.7 ms, behind the write head:
  the DSP renders voices before the recorder writes the block);
- nothing stale or uninitialised is ever heard.
Later seamless replacement (a second region, the pointer flipped at a safe point) fits this
without a redesign.

## Machine

- Type **17**, BOUNCE's (decided 2026-11-10, reversible until v0.49 ships; first planned as 19):
  every table already covers 17 (v0.44's freeze was a new type one table missed), and an older
  project's BOUNCE track opens as a FLEX track with its recorder trigs (no conversion code).
- SYN page 1: A TUNE, B PLAY, C -, D **BUF**, E STRT, F LEN, G LOOP, H LEV (ONESHOT's, BUF in SAMP's
  place). BUF 01..08, a detent each over the knob's travel (BOUNCE's BUF: default 8, only the first
  8 clicks chose). STRT/LEN/LOOP: v0.48's fine controls, against the take's length.
- Playback is ONESHOT's DSP code reading the buffer, bounded by the valid count. A waveform of the
  take on the SYN page; `BUF01 EMPTY` with nothing recorded.

## Recording

Three ways to start a take, one recorder (the DSP has one), one owner at a time:
1. **Recorder trigs**: on their step, for R.LEN steps. Ordinary (every pass) or **one-shot**
   (records once, then spent; YES YES re-arms). New trigs default to one-shot: an ordinary trig
   left on a loop re-records over the bounce every pass.
2. **Q.REC** (manual, trigless): YES while playing waits for the next boundary (OFF, 1, 2, 4, 8,
   16, 32, 64, PLEN); OFF records at once. NO cancels while waiting.
3. **The recorder's own ARM / R.STRT** (threshold, transport start), as today.

The owner state machine (ColdFire): a manual take pending or running refuses recorder trigs
(`MANUAL REC`); a trig while a take runs is refused (`BUSY`), never cuts it; two FLEX tracks'
trigs on one step: the lower track records, the other shows `BUSY`. A one-shot is spent only when
the DSP confirms its take started. No silent truncation: `NO ROOM`.

- **Sources**: the recorder's own, as today: TRK1..16 (one track's own block: the bounce), IN
  (the inputs), MAIN (the whole mix as heard, send effects and master included). MAIN with a FLEX
  track sounding records that track too (feedback: the Octatrack's behaviour; mute the FLEX track,
  or record with TRK, for a clean bounce). The screen shows MAIN as it is labelled today.
- **Saving** (FUNC + YES): the buffer's take into the next empty pool slot and the +Drive, as a
  manual recording (SAVING, NORMALIZING, TRIM, FILE NAME, ASSIGN). BOUNCE's bn_save.

## The resampling bus: not in v0.49

Dropped (owner, 2026-11-10): MAIN with the unwanted tracks muted does its job. The 2026-11-09
design (a Syntakt-style matrix, FLEX tracks excluded by default, LEVEL applied in the bus) is
kept in git history if it is wanted later.

## Freeing the source's DSP time

Mute, not LEVEL: a muted track gets no note-on on stock (docs/mute-research.md); its voices end by
their release, and ours then rest (Machinedrum, VO-6). To measure for every machine family (SID
and the other Monomachine machines, stock FM) with the load meter in the emulator; any that do not
rest get a fix or a release note. A TRK take is before LEVEL and the sends: FLEX has its own.

## Screens (owner, 2026-11-10: the Elektron-style mockups)

The design is the two mockup sheets in `docs/flex-mockups/` (flex-screens-a.png, flex-screens-b.png):
Elektron's eight-cell encoder grid with a label, an icon and the value in each cell, the selected
or boxed value inverted (BUF 01, ARM ON), a title bar with the track and page, the [TRIG] grids
for REC TRIGS (REC filled, ONE hatched) and the
waveform with its range brackets, and the boxed messages (SAVE TAKE? YES/NO, SAVED AS SAMP n,
REC REFUSED / NO ROOM, BUF BUSY, WAIT REC with the Q.REC boundary). **Not** the pixel-text
screens in the handoff PDF's appendix (owner: not the design).

Changes from the sheets, by the decisions above: no QPLAY cell (that place: MON or empty); no
CHAN L+R (no stereo; the recorder's own CHAN as it is); the buffer menu's SAVE TO POOL is the
saving above (CLEAR, RENAME, COPY TO only if they fit). Drawn with the existing renderer, font
and icons; where a mockup's icon does not exist, the nearest existing one, or a new 1-bit icon in
the same style. Kept rules:
- Recorder trigs also on the [TRIG] LEDs (bn_led_walk/bn_led_poll, branch v047's history): red a
  trig, yellow a one-shot, dim yellow spent.
- Every value of a control at the same place, size and baseline; every choice fits its cell;
  status lines and boxes fit. Gate: every control through every value (four detents a choice),
  every status drawn, the pixels inside their cell or box.

## Also in v0.49 (owner, 2026-11-10): the guard

NiKo's report (v0.47: SID + three PERC, an ONESHOT kick crunchy at ~85 %): the frame-time guard left
the sample voice out block after block (a sample voice is retried every block, so it flickered).
- Render the sample voices first, so time runs out on the heavy ones.
- A sample voice left out is stopped until its next note (as PERC's), never flickers.
Tested with the runner's stress scenario plus SID + PERC with an ONESHOT on a later track.

## Tests (gate)

- Coupled: a one-shot recorder trig on step 1, a 16-step take of a track, a FLEX note trig playing
  it, its render (read after the voices, before the stock chain) against the source; Q.REC; a note
  on the trig's step during the take; an interrupted take; the one-shot spent; negative controls
  that fail at their link.
- BUF through the knob from its default, every detent; every REC SETUP choice its 4 detents.
- The screens' text-fit check. Old BOUNCE projects still load silent (bouncegone).
- Room: the image size and the DSP time with FLEX on 16 tracks.

## Room (v0.48)

ColdFire 2,076,257 of 2,097,152 bytes stored (20,895 free); DSP 1,010,704 of 1,048,575 (37,871
free). v0.47 with BOUNCE was 2,080,802; FASCIA added about 15 KB (not in v0.49 unless FLEX leaves room).

## Found while building (v0.49)

- BOUNCE's panel knobs (SRC, CHAN, R.LEN) set the recorder's own settings while its engine read three
  sound slots the panel never wrote: a take ignored its panel. FLEX takes all three from the panel.
- BOUNCE waited for a pool directory a unit with no pool image (nothing ever sent to the +Drive)
  never has: every take there was refused (NO +DRIVE POOL). FLEX's buffers are on once start-up
  is over with no image (the pool is empty; the allocator keeps this session's takes clear).
- A fresh FLEX track read BUF 06 (slot 35's shared default); it starts on BUF 01.
- Playing while recording needs the DSP voice to follow a growing take (a note latches the take's
  length; one started on the trig's own step sees an almost empty take and ends): not in v0.49's
  first cut; a finished take plays normally.

## v0.52: MUTE SRC (owner, 2026-11-12, option B)

- **What it does.** REC SETUP's knob H, MUTE (OFF / ON, four detents a choice), kept in the FLEX
  track's sound (slot 33, R.STRT's record, which FLEX does not use; `rectrig.c` FX_MUTE). While it is
  ON and SRC is a track (not IN, MAIN or the FLEX track itself), that track is out of the mix the
  whole time: its voices' track LEVEL and three FX sends are faded to 0 in every frame the ColdFire
  sends (`ms_frame`, about 21 ms). OFF gives them back the same way.
- **What it does not do.** It is not stock's mute: the track still plays (notes, voices, DSP time),
  its LED and stock's mute screens are unchanged, and stock mute and solo work on top of it. The
  sound, the kit and the track's LEVEL knob are never written.
- **Why the take is not silenced.** A TRK take records the track's block after its chain (the amp),
  before its LEVEL, pan and sends (`docs/link-research.md` B). Measured on the SHARC runner
  (`scripts/sharc_stereo_probe.py`): LEVEL 0 and the sends at 0 leave that block exactly as it was.
- **The hook.** The frame ISR's first copy after its voice loop (`0x400275b0`, `jsr 0x40134490`): the
  loop has just written each voice's LEVEL (frame `116 + 2v`), its slots (sends at `168 + 2s + 146v`,
  s = 86..88) and routing; `ms_frame` runs stock's copy, then scales those words.
- **Screen.** H's box reads ON / OFF ("--" when SRC is IN or MAIN); the meter that was in H's place is
  in the left column, its top level with the bottom row's boxes, CLIP over it at full scale.
- **Gate.** `mute` (coupled, `scripts/emu_coupled_mute.py`; its negative control `--break nomute`, measured 2026-11-12, fails at links 1, 2 and 3 and passes 4..6);
  `rectext` (the column with the meter and CLIP, MUTE ON); `engine --fx-roundtrip` (slot 33 through
  SAVE/LOAD).
- **Hardware only.** The mix and the sends going silent as heard, and no click at ON / OFF.

## v0.66: MAIN and IN takes, made up on playback

The owner and Error Kit, 2026-11-20: a FLEX take of **MAIN** played far too quiet; raising GAIN to
make up for it clipped the take, because GAIN is applied before the recorder's int16 clamp. A take of
**IN** (the external input, the mixer's input level at max) was as quiet.

- A take of a **track** is unchanged (TRK_UNITY and TRK_HW_DB, v0.65: 12 dB).
- A FLEX take (GAIN set, REC_GAIN not 0) of **IN or MAIN** (rsrc 0 / 1) is recorded as it is, and the
  recorder sets bit 15 (`MAIN_MARK`) of its buffer entry's steps word (`program.recorder`, buf_dest).
- `start()`'s buf_entry keeps the mark apart, masks the steps to 0x7FFF and MAXes them with 1, then
  ORs the mark back into the voice's steps, so a take's `sla` (negative: a take) carries it. `tempo()`
  masks the steps to 0x7FFF: the mark never reaches the step maths.
- `main_makeup`: a voice whose `sla` is negative and carries the mark plays at +`MAIN_PLAY_DB`
  (12 dB), on ONESHOT/GRID/REPITCH/FLEX (`render`) and STRETCH (`render_stretch`, which now reads LEV
  through C['tmp'] as `render` does). A retrigger renders twice: C['lev'] is never changed.
- One constant (`MAIN_PLAY_DB`): the owner heard MAIN needing close to +24 on the unit; +12 ships
  first, to be checked on hardware. Raise the constant, never REC GAIN (that clips).
- Gate: runner part `mainmark` (`sharc_waverider_m5.step_mainmark`): MAIN and IN takes marked, their
  frames the source's (not boosted), each playing x 3.981 its unmarked self within 0.1 % on both
  readers; negative controls: a TRK take and a plain recording of MAIN unmarked, as themselves.
- Known: a MAIN or IN take **saved** as a sample loses the mark, so it plays 12 dB under the live take.

## v0.75: a take of a track follows the track's LEVEL

NiKo (2026-11-25): "FLEX is recording pre-level of the track ... a src track at level 100 will be
at unity gain when recording with gain 0". The SHARC runner agrees: the track buffer a TRK source
reads (`TRK_BUF`, 0x1c244d's) is the same at LEVEL 127, 100, 64 and 20, and the track's own
stereo buffer after the chain scales as (LEVEL / 127)^2. So a quiet track's take played louder
than the track sounded, and each tester's "right" GAIN depended on his track's level (the
+24 / +6 / +12 of v0.63..v0.71 and spknfx's +12).

- The ColdFire keeps each track's LEVEL as the frame has it, before MUTE SRC fades it
  (`rt_lvl`, rectrig.c `ms_frame`; 100 until a voice has played the track) and sends the source
  track's in the record command's source word, bits 8..14 with bit 15 set (`rt_lvl_bits`), for a
  FLEX take and FLEX REC's monitoring.
- The DSP scales a take that has GAIN (a FLEX take) by (LEVEL / 100)^2 (`TRK_LEVEL_UNITY`),
  once, when the command arrives: the LEVEL at the take's start. At 100 nothing changes.
- The RECORDER's own takes, and FLEX takes of MAIN and IN, are unchanged.
- Runner step flexlevel: LEVEL 100 as before, 20 x 0.04 and 127 x 1.613 frame for frame, the
  RECORDER's command with the bits the same take as without, and a negative control.
- Not measured on the unit: LEVEL's own law is the runner's (stock's code); the unit's +6 dB
  (TRK_HW_DB) was NiKo's at LEVEL 100.

## v0.86: recorder trigs as on the Octatrack

Owner, 2026-12-04: "the rec trigs work like normal rec trigs on the octatrack, and behaves very tight
and smoothly the way it does on the octatrack". Checked against the Octatrack's manual (OS 1.40A:
9.2.2 recorder trig sampling, 12.4.5 one shot trigs); two differences were ours, not the Octatrack's.

- **One-shots are the track's.** On the Octatrack, when one one-shot trig of a track fires, every
  one-shot of that track is disarmed, in every pattern, until re-armed (YES in REC SETUP; a project
  change; a power cycle). v0.44..v0.85 spent the one step that fired and wrote that into the pattern:
  a second one-shot on the same track fired again in the same pass, another pattern's fired again,
  and a saved pattern stayed spent after a power cycle. Now one bit a track in RAM
  (`rectrig.c rt_os_spent`): set when a one-shot of the track starts its take; YES YES on FLEX REC
  and a project change clear it; it is 0 at power-on. The step keeps RT_ONESHOT (2); a step an
  older build stored spent (3) reads as a one-shot. The grid, the LEDs and the status line show the
  track's state (`rt_trig_get`).
- **A recorder trig starts its recorder again.** On the Octatrack each recorder trig starts sampling,
  the buffer overwritten. v0.49..v0.85 refused a trig while the buffer's own take ran (BUSY, unless it
  was within 4 ms of the end). Now a trig into the buffer whose take is running starts that take
  again from its step, in the same place (R.LEN 32 with a trig every 16 steps keeps the latest 16
  steps' start; a trig every pass with R.LEN the pattern's length is the same case, with no 4 ms
  window). The DSP's recorder already started a NOW at once in any state. A trig into another
  buffer while one records is still refused (BUSY): the DSP has one recorder, the Octatrack eight.
- Unchanged and already as the Octatrack: [TRIG] places an ordinary trig, FUNC + [TRIG] a one-shot;
  R.LEN in 16ths at the tempo, whatever the track's scale; Q.REC for manual takes only.
- Gate: `flexcore` (two one-shots and another pattern's spent by one take; YES YES and a project
  change re-arm; an old spent step reads armed; a trig on step 5 restarting a take of R.LEN 8 from
  step 1, nothing refused).
- Not done (next): playing while recording (a note on the trig's step hears the take as it arrives,
  the Octatrack with SRC3 "-"); the Octatrack's STOP STOP re-arm.

**Decided (owner, 2026-12-05): no double buffering by default.** FLEX keeps one buffer per slot. Double
buffering only as an option that, left at its default, works exactly as now and takes no extra memory (a
second region claimed only when it is switched on). A note on the step of a
recorder trig plays what the buffer holds as the take starts over it (with the rt_late delay, the old take's
data at the head), as close to the Octatrack's internal-source case as one buffer allows.
