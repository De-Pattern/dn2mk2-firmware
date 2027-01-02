# Stereo sampling: an assessment (2026-11-12, revised the same day)

The owner asked for this before any code (ROADMAP, 2026-11-10). The first draft proposed L/R
pairs on two tracks and a WIDTH control; **the owner rejected that** (2026-11-12): "its just a left
and right channel", look at how the DT2 (or the Octatrack) does it.

## The design, as the DT2 does it (owner, 2026-11-12)

- **One sample, one slot, an internal L/R split.** One entry in the sample list, marked ST.
  The DT2's own sample file is the same: one file, a mono/stereo flag in its 64-byte header
  (`docs/drive-library-plan.md`, `docs/drive-storage-research.md`).
- **Stereo through the whole voice.** The DT2 has "16 stereo audio voices" (manual 4.1); the
  chain is SRC machine, bit reduction, overdrive, SRR, filter, base-width filter, amp, pan, the
  sends, track level. A stereo sample stays stereo through all of it, and PAN acts as balance.
- **No new controls.** No WIDTH, no pairs, no helper.
- **CHAN STEREO** on the recorder (the DT2's STEREO L R, MONO L, MONO R), for **IN and MAIN**.
  It may become the default. TRK on a stereo sample track records the track's stereo.
- **Mono samples and existing projects unchanged.**

## Separate and removable (owner, 2026-11-12)

- All stereo work is on its own branch, `stereo`, from v0.51, with its own builds and gate runs.
- One constant turns it on (`STEREO = 1`); every change is in its own commits.
- If it costs too much, takes too much room or goes wrong anywhere, v0.51's line simply never
  merges it. Nothing on `main` changes until the owner says so.
- The pool and +Drive formats stay readable by builds without stereo: a mono entry is
  byte-for-byte today's, and a stereo one is marked so that an older build can refuse it cleanly.

## What the DN2's chain is (measured 2026-11-12)

`scripts/sharc_stereo_probe.py`, on the SHARC runner (stock section 7, track 0, a triggered
note). Facts:

- **The whole per-track chain runs in place on one mono block** (`TRACK_BUFFERS[t]`, 32 floats).
  After the machine's render, sw `0x1c8ef1` calls, in order, on that one buffer:
  `0xb8251b`, `0x1cdb56`, `0xb80c39`, `0xb8265b`, `0xb81368`, `0xb82342` (the filters, the DC
  blocker and a level: `docs/waverider-feasibility.md`), then the amp `0xb80345`. Each has its
  own state block for the track (track 0: `0x250020`, `0x24fa20`, `0x24f320`, `0x250160`,
  `0x2533e0`, `0x2505a0`, `0x2547a0`).
- **Mono becomes stereo only at the output**, in `0x1c244d` (`0x1c24bb..0x1c254b`). It pans the
  mono block into the stereo buffer `0x259f68 + 0x100 k` (here L = R: PAN centre).
- The per-track stereo buffer `0x257ee8` and the routing buffer `0x258f68` stayed zero in this
  run; where the stock fills them (overdrive? the sends at non-zero levels?) is **not yet read**.

So on the DN2, unlike the DT2, **the chain itself is mono**.

## How stereo can work on the DN2

**Run the track's chain twice, once for L and once for R, then pan them apart.**
- Our sample machine renders L into the track's block and R into a second block.
- The same seven stock stages run on R with **a second copy of each stage's state** (so the
  filter's memory of L never leaks into R), with the same settings, p-locks and LFOs.
- At the output, L and R go to their sides, PAN as balance, instead of one mono block panned.
- The sends get both channels.

This is what the DT2 does, done with the DN2's own stages: one voice, the same filter, amp and
envelopes, in stereo. No second voice and no change to voice allocation.

## Cost

- **DSP:** a stereo note costs the chain twice plus a second channel of our render. The sample
  render is about 2.6 % of the frame a voice (`docs/dsp-cost.md`); the chain's own cost a track is
  to measure (the probe can count it). The guard counts it as it does now.
- **Voices:** unchanged. A stereo note is still one voice.
- **Memory:** 2x a sample. The pool (400 MB after the RAM check, 128 MB proven otherwise;
  `docs/sampler.md`) holds about 70 minutes of 48 kHz int16 mono, so about 35 minutes of stereo
  (23 and 11 at 128 MB). The +Drive's image is the pool byte for byte, so the same limit.
  FLEX's 32 MB recordings area holds about 5 1/2 minutes mono, about 2 3/4 stereo.
- **ColdFire:** the stereo flag, the recorder's STEREO, the list's ST, the formats. Small.
- **The DSP's room:** seven extra state blocks a stereo track and a second buffer. To measure
  against the L2 map.

## The open questions (to answer before code)

1. **Is `TRACK_BUFFERS[t]` per track or per voice?** The frame's records are per voice (sixteen
   146-byte records, `docs/lfo4-build-plan.md`). If a polyphonic sample track's voices each have
   their own chain, then "twice" is per voice; that changes the cost, not the method.
2. **Where the stock fills `0x257ee8` and `0x258f68`** (overdrive, the sends): both channels must
   reach them.
3. **Can the seven stages run a second time a block safely?** They are called with R4 = their
   state. A second call with a copied state is the plan; its effects on anything else the stage
   touches (shared tables, ramps) must be read first.
4. **The chain's cost a track,** counted.

Each is answerable on the SHARC runner before any firmware change.

## What the emulator can prove, and what only the unit can

| question | emulator | hardware only |
|---|---|---|
| the recorder writes both channels, the take equals IN's L and R | yes, coupled | |
| the stereo slot format, import, pool and +Drive, SAVE/LOAD | yes, ColdFire and unit tests | |
| the second chain pass: R through the same stages equals L's math on R's input | yes, bit for bit on the runner | |
| a stereo sample's L and R reach the output on their sides, PAN as balance | yes, the runner's output buffers | |
| the image as heard, the sends' stereo | partly | yes |
| DSP load with many stereo voices | the runner's cost step | the unit's meter |

## What armio's DN2 port shows (2026-11-13)

`github.com/armio/dn2-dt2-firmware-research` (AGPL-3.0; it relocates Elektron's DT2 DSP code)
puts the DT2's sample machines on the DN2, stereo included. **Read for addresses and method only;
nothing of it is copied here.** What it settles:

- **The same method as ours.** `build_dn2_right_process.py` relocates stock's per-track chain
  (`0x1c8ef1..0x1c9c5d`, the function our probe found) to run a second time on the right channel,
  with its own state from an "effects-only" constructor and independent voice resets
  (`build_dn2_right_engine.py`). The output then uses the DT2's own pan/balance/mixer code.
- **Question 1 answered: per voice.** Their paired records are sixteen 472-byte records, one per
  voice, and the frame record at `0x25c566 + 146 v`. A stereo note costs the chain twice for its
  voice, not for the track.
- **Question 3, partly:** a second pass needs its own state and its own reset, which they built.
  Possible, not free.
- **Storage clash.** Their sample area is the DT2 layout, LBA `0x5D8000..0x2DF0180`. All four of
  our +Drive regions (`docs/erase-mod-data.md`) are inside it: their FORMAT SAMPLES erases ours, and
  either firmware's writes damage the other's. Users moving between the two must back up first.

## A runner gap that matters for stereo (2026-11-13)

armio found that the SHARC runner executes `6b_shiftimm` (shift by immediate) on PEx only in SIMD.
Ours has the same gap: `sharc_dn2_fixups.py`'s G1 two-pass branch needs a `compute[22:16]` field,
and `6b_shiftimm` has none. **Stock's chain hits it**: on the probe's run, SIMD `6b_shiftimm` at
`0x1c948f` and `0x1c94a1` (48 each, inside the chain) and at `0xb840e6/0xb840eb/0xb84225/0xb8431b`.
PEy's result (and its status) is then stale; armio saw an even-count loop run its odd tail.
Stereo measurements wait for the fix (route `6b_shiftimm` in SIMD through `two_pass`), with a
test, and a check of what it changes in the gate's SHARC steps.

## Next

Answer the four questions on the runner, then report to the owner with the cost before any code.

## Measured (2026-11-13): who fills the stereo buffers, and what a second pass costs

`scripts/sharc_stereo_probe.py` on the runner (M4's voice run, one note on track 0), with and
without the `6b_shiftimm` fix (identical results: the fix changes nothing this probe sees).

- **Who fills them.** After the chain, stock's mixer call `0x1c304d` writes the post-chain buffers
  (`0x258f68`, routing A, at `0x1c1f4e..0x1c24a1`; `0x259f68`, raw panned, at `0x1c24bb..0x1c254b`).
  `0x257ee8` stays zero on this voice. A mono voice's L and R are equal (centre pan).
- **The chain's cost, per run:** 60,493 instructions a block (of the block's 154,175 with one
  voice playing). The body's own 15,039; its calls 0xb80c39 10,512, 0xb82342 9,728, 0x1cdb56 8,384,
  0xb80345 3,924, 0xb81368 3,264, 0xb82096 2,592, 0xb8265b 1,701, 0xb8251b 1,570, 0x180100 1,551,
  the rest under 1,000. Nearly all of it is per-channel work (filters, amp, envelope, the body):
  **a second pass for R costs about 55,000-60,000 instructions a block for each stereo voice.**
- **Against the budget:** a frame is about 666,667 cycles; stock idles about 63-65 % of it
  (docs/dsp-time.md). A stereo voice adds about 9 % of the frame in instructions, more in cycles
  (DDR stalls, not modelled). With nothing else heavy running, roughly 6-7 stereo voices fit; with
  Machinedrum/Monomachine/FASCIA voices playing, fewer. Sixteen stereo voices do not fit.
- **What follows for the design:** stereo per voice, only when the voice's sample is stereo (a mono
  sample costs nothing more), and a cap on simultaneous stereo voices (the guard's load figure, or a
  fixed number) beyond which a stereo voice plays mono (L+R). Confirm on the unit with the load meter.

## Measured (2026-11-14): what a second pass must repeat

`scripts/sharc_stereo_state.py` (M4's voice run, one note on track 0; every DM read and write of the
traced block's chain run, tagged with the call it happened in). Facts:

- **`0x1c8ef1` is one run for all sixteen voices**, not one call per voice: its run writes about
  2,800 words across every voice's state blocks (strides `0x240`, `0x30c`, `0x2e8`, `0x55c`...). A
  second run "for one voice" does not exist; the R pass has to be a per-voice copy of the chain.
- **The stages' own memory is small.** What each stage call reads and writes back, for track 0:
  `0x1cdb56` `0x24fa34`, `0x24fa50` (it writes `0x24fa30..38`, `0x24fa4c..54`); `0xb80c39`
  `0x24f380..84`; `0xb81368` `0x2533f8..fc`; `0xb82342` `0x2505ac..b0` (and writes `0x250660..68`);
  the amp `0xb80345` `0x2547bc`, `0x2547c8`; `0xb8251b` and `0xb8265b` none in their state.
- **Their parameters are set before each call** by the body and by the helpers `0xb809cb`,
  `0xb82096`, `0xb813e8`, `0xb8028c` (written into the state blocks: e.g. `0xb82342` reads
  `0x2505b4..bc`, `0x2505d0`... that `0xb82096` wrote this block). A second call for R can use L's
  parameters as they stand and keep only the stage's own words per channel.
- **The body works on the block itself too**: one per-sample loop at `0x1c9492..0x1c949e`, between
  `0xb8251b` and `0x1cdb56` (a constant `0x3fcade01`, about +4 dB, in it). An R pass has to repeat
  that step as well as the seven calls.
- The block is written in this order: the machine's render (`0x180100`, ours), `0xb8251b`, the body's
  loop, then `0x1cdb56`, `0xb80c39`, `0xb8265b`, `0xb81368`, `0xb82342`, the amp.

- **How the body calls them** (`--show`, the digikit dossier's mnemonics): each stage is called in a
  loop over the sixteen voices (`R15 = 0x10`, the state pointer stepped by the stage's stride, e.g.
  `0x14` for `0xb8251b`, `0x70` for `0xb80c39` from engine `+0xe088`), so the chain is stage by stage,
  not voice by voice. Each call: `R4` the voice's state, `R12 = R8` the voice's block (read from the
  block-pointer table through `I5`), `R9` and `R2` pushed (the amp also `R1`, from engine `+0x1390c`).
  Call sites: `0x1c9459` (`0xb8251b`), `0x1c94fd` (`0xb80c39`), `0x1c959f` (`0xb81368`), `0x1c95b4`
  (`0xb8265b`), `0x1c95c9` (`0x1cdb56`), `0x1c98af` (`0xb82342`), `0x1c99cc` (the amp).
- **The body's own step is a gain**: `0x1c948c..0x1c949e` multiplies the block by `0x3fcade01`
  (1.5849, +4 dB) when its condition holds; nothing kept between blocks.
- **Stage 2a on the runner** (2026-11-14, gate part `smp`): a format-2 sample plays (L + R) / 2,
  bit for bit the float32 sample of its mix, and bit-exact to the model.

## Stage 3 built (2026-11-14): the R pass

`dnfw.sampler.stereo` (stereo.asm, L2 0x200a9400; its data 0x200ac000, zeros): each of the seven
stage call sites is pointed at a wrapper. No stereo slot in use, or a mono voice: straight on to
the stage. A stereo voice: L's call as stock, then the stage again on R's block with R's state
(a word changed by anything but the stage follows L; the stage's own words stay R's), the +4 dB
step read from L's block (unchanged / x the constant). Each extra call copies the six words
above the wrapper's frame (the body's arguments) and makes its own frame, so calls and returns
pair as stock's.

- **Runner** (`scripts/sharc_stereo_rpass.py`, M5, one ONESHOT note, voice 0 stereo in test
  mode: R's block is L's render): after every stage R == L bit for bit (84 of 84 over 12
  blocks), and every voice's block is bit-identical to the same run without stereo.
- **The runner's decoder** reads the code at the assembler's boundaries
  (`scripts/sharc_stereo_walk.py`): a 16-bit add before `I3 = R0` read as one 32-bit
  instruction at first; the address arithmetic now uses the DSL's own idiom (R12, R13).

## Stage 4, what is next: the voices into the tracks, the tracks into the mix

- After the chain nothing writes a voice's block. It is read at `0x1c2515..0x1c2554`: a loop
  over the sixteen voices that adds each block, times a per-sample gain (the voice's level and
  its fade ramp), into its track's buffer (`0x259f68 + track x 128`); the voice's level word
  from `0x2578b8`, its track from `0x257898`, its block from the pointer table `0x257ea8`. Then
  the mixer call at `0x1c304d` takes the track buffers to the stereo bus with PAN.
- So R needs the same: R's block times the same gain into an R track buffer, then to the right
  side where L's goes to the left. Next: read that loop and the mixer exactly (the gains, the
  ramp, where PAN is applied), then add R's sum and its side behind `STEREO`, checked on the
  runner (a stereo voice with R == L must give stock's mix bit for bit).

## Stage 4 built (2026-11-14): R into its track's R half

What the runner showed (scripts/sharc_stereo_rpass.py; panread/pcread probes):

- **Between the amp and the sum** the body runs two per-voice gain ramps on the voice blocks
  (`0x1c99ed`: a level ramp; `0x1c9a59`: a fade), sample x ramp, ramp stepping each sample.
  The R pass does not copy them: the amp's wrapper keeps L's block and fills it with 1.0, a hook
  between the loops (`0x1c9a3a`) keeps the first ramp, and a hook before the sum (`0x1c2512`)
  makes L = r2 (r1 x) and R the same, stock's own multiplies in its order.
- **The sum** (`0x1c2515`) adds each voice x 11.6266 (minus a fade step a sample when its fade word
  is set) into both halves of its track's 64-word buffer at `0x259f68 + 0x100 track`. A hook
  after it (`0x1c2557`) adds g R - g L into a stereo voice's track's R half.
- **Checked**: with R == L every track buffer is bit for bit the mono run's, 8 blocks; with R
  silent the L halves are exact and only the R halves change.
- **Where the halves go**: their only readers are the sum and the per-channel output loops
  (`0x1c2680`, `0x1c26c7`), which send each track's L half and R half as separate channels
  through a routing table at `0x25d77c` (32 entries: track k's L, then its R). The main bus
  (`0x25bb68` L, `0x25bbe8` R) is built from `0x258f68`, which is fed from per-voice stereo
  buffers at `0x257ee8 + 0x100 v` that the runner never writes (filled outside the code it
  models). PAN's gains are computed per track (`0x254db4`.., `0x254f74`..) but never change
  the voice block or the track halves. **So that R reaches the right side, with PAN as
  balance, is a test for the unit**: a stereo sample with the L channel only should come out on
  the left.

So the R pass is: after the chain, for each stereo voice, the same eight steps on the R block, each
stage with a copy of its state whose parameter words follow L's and whose own words are R's (rule:
a word changed by anything but the stage follows L; what the stage itself writes stays per channel;
both copies equal at the note's start). Next: read the body's loop and the helpers' parameter writes
per voice (which words, which voice stride), then build that pass behind `STEREO`, checked on the
runner against L's math on R's input, bit for bit.

## The build, in order (owner, 2026-11-13: "stereo with a voice cap")

Each stage its own commits behind `STEREO = 1`, each with its emulator check (and a negative
control), on the `stereo` branch; nothing merges to `main` until the owner says so.

1. **Format.** A pool entry's format word: 1 int16 mono (today, byte for byte), 2 int16 stereo
   interleaved. Builds without stereo refuse 2 cleanly (their check: a format they don't know is not
   loaded). Import of a stereo WAV keeps both channels (today it mixes down); the list shows ST.
   ColdFire + unit tests.
2. **Render.** Our sample render reads format 2: L into the track's block as now, R into a second
   block per voice. A mono sample is unchanged, bit for bit (the gate's SHARC steps).
3. **The second pass (question 3 first).** Read each stage of the chain for state it shares beyond
   R4 (tables, ramps, the envelope's position). Then: for a voice whose R block is live, run the
   chain again on R with a copy of each stage's state, kept per voice. Runner check: R through the
   chain equals L's math on R's input, bit for bit, when L = R.
4. **Output.** L and R to their sides at `0x1c244d`'s pan, PAN as balance; both reach the sends.
5. **The cap.** At most N stereo voices a block (start N = 4; the load meter on the unit decides);
   past it a stereo voice plays L+R mono through one pass.
6. **Recorder.** CHAN STEREO for IN and MAIN (and FLEX's takes), writing format 2.

## Stage 2b built, and the R pass made general (2026-11-14)

**2b, the render** (`dnfw.sampler.program.stereo_voice`). A format-2 sample on a voice with a
stereo slot is read twice a block: L from the left channel into the voice's block, then R from
the right into its slot's R block (`RBLK`), each bit for bit an int16 mono sample of that channel
alone, R with its own decimator. The voice's own words are put back as L's run left them. One copy
of `voice()` runs up to three passes (L, L again on a new note's first block, R), so the program
stays inside its L2 room. Past the cap of four slots a stereo voice plays the mix (stage 2a). Each
block starts with the slots' R blocks zeroed, so a voice the guard leaves out has a silent R too.

**The runner's moving-parameter check found three gaps in the R pass**, now closed:

1. *The body's +4 dB step* was caught only at 0x1cdb56's wrapper, which some sounds never call.
2. *Five more stages* sit on the per-voice dispatch other filter types and modes take
   (`scripts/sharc_stereo_calls.py`: every call of the body under random sounds and every filter
   type): 0xb81a16, 0xb80f2e, 0xb806f5 (two sites), and second sites of 0x1cdb56 (between a x16
   and a x1/16), 0xb81368 and 0xb8265b. All are wrapped now (`STAGES`, `EXTRA_SITES`).
3. *Two of them reach past the voices' spacing* from R4 (0xb81a16 to +0x1fc, 0xb80f2e to +0x140;
   `scripts/sharc_stereo_foot.py`), so each stage's state is copied by its measured size (`SIZES`).
   R's call now runs on the voice's own state place (R's copy swapped in, L's put back after), so a
   stage that reaches its state another way still sees R's.

**One generic wrapper.** Each site jumps to a small stub (is this voice stereo? which slot?) that
sets the stage's words (stride, size, offset, trampolines) and goes to one shared body. Between
stages the body's own scalings of L's block are recognised, not copied: each wrapper after the
first compares L's block on entry with what the last wrapper left (`LLAST`); unchanged, or that
block times +4 dB, 16 or 1/16 bit for bit, and R's block gets the same. An all-zero L keeps the
last answer. Anything else (the comb filters: 0xb81526 writes its own buffer, which the body then
mixes into the block) is counted (`ODD`) and the voice falls back to mono for the rest of the block
(`MONO`: R's block is L's), so it can never sound wrong, only narrower.

**Runner checks** (`sharc_waverider_m5.py --steps stereo`, a gate part of its own): every run
bit-exact to the model, R's block included; R = L renders each channel bit for bit the mono
sample; R = L leaves all 16 tracks' buffers after the sum (both halves) and the main mix bit for
bit the mono run's, every block, with the sound's parameters moving, on **every filter type**
(the combs through the fallback); ODD only on a comb; R silent leaves every L half exact and
changes track 0's R half (R's path is live); R = -L/2 renders R's block bit for bit the mono -L/2
sample.

**Known for the test build:** the comb filters play a stereo sample's L on both sides (the
fallback); the sends (reverb, delay, chorus) take L only; that R reaches the right output is the
hardware test.

## Field reports on v0.54-t1 (Error Kit, NiKo, Discord #bug-reports, 2026-11-15): the bug list

The test build was pulled (owner) after these. Worked: the import page's "keep stereo", the size
doubled, ST in the browser. Failed:

1. **Preview** of a stereo sample: nothing.
2. **A track on a stereo sample is silent**: the waveform is drawn, the playhead moves, no sound
   (an 8 s sample; NiKo the same).
3. **SLICE**: YES for 16 slices says **NO SAMPLE**.
4. **Other tracks stall**: an FM Tone track needs 2-3 trig presses before it sounds.
5. **A loud click** when the stereo sample's track is triggered again.
6. **After a power cycle**: a click on that track, then **nothing on any track**, synths included
   (NiKo). The DSP's audio stops: the worst of them.

**Why the gate passed:** every stereo check ran in test mode (R made on the DSP from L's render).
No step took a real stereo WAV through the import page, the sample link, the pool and the DSP's
load, nor previewed, sliced or power-cycled one.

**Before any new stereo work:** a coupled gate step of the field route: a real stereo WAV imported
(keep stereo), loaded, previewed, played on a note beside an FM Tone track, sliced (16), then the
project saved and loaded again (the power cycle). It passes only when the stereo sample sounds with
L and R its own channels, the FM Tone track sounds on its first trig, no voice clicks (a jump
limit), PREVIEW sounds and SLICE finds the sample. Negative control: v0.54-t1 must fail it (items 2
and 4 at least). Then fix each item until it passes; then the sends and CHAN STEREO.

Also (Error Kit, 2026-11-17, an idea, not for now): an FX machine on the input or another track,
"like the Analog Heat": FLEX's routing into a track of effects, the source muted or mixed wet/dry.

## The cause of v0.54-t1's silent track (2026-11-25)

**Stock's pan stage ran while a stereo voice's block held ramps, not sound.** After the amp,
stock's chain runs two gain ramp loops on each voice's block (`0x1c99ed`, `0x1c9a59`), then, at
`0x1c9ae7..0x1c9b30`, a **pan stage**: each voice's block x an L gain ramp and x an R gain ramp
into that voice's stereo buffer (`0x257ee8 + 0x100 v`: L 32 floats, R 32 at `+0x80`). The sends
(`0x1c179d`) and the routing to the main bus (`0x1c1fb0`) read those buffers. v0.54-t1 measured
the two ramps by leaving 1.0 in the block from the amp until its hook before the sum
(`0x1c2512`), which is after the pan stage. So a stereo voice sent `gain x ramp`, a level with
no sound in it, to the main bus and the sends, and its sample only to the per-track outputs
(the track buffers, which is all the runner's checks looked at). That is the silent track (2),
the clicks at each retrigger (5, a step in that level), and most likely the main bus driven so
far by the level that nothing else was heard (4, 6). To be confirmed on the unit.

**Why the runner never showed it (G12).** The pan stage reaches the stereo buffers through
`I0 = MODIFY(I1, M4)` with the buffer's byte address in M4 and no width suffix (Type 7a, w = 0).
The runner scaled every MODIFY's M by 4, which is right only for `(nw)` (w = 1: the same loop
steps a pointer table with `MODIFY(I3, M6) (nw)`, M6 = 1). Its stores went to four times the
address, so the stereo buffers were zero in every run, for stock's voices too: no run ever
modelled the path a note is heard through. `sharc_dn2_fixups.py` G12 now adds M unscaled for a
MODIFY with no width (and Type 7b); the buffers fill, L == R at PAN centre for a mono voice.

**The fix** (`stereo.py`, `_pan_hook` at `0x1c9ad2`, after the second ramp loop and before the
pan stage): the block becomes L = r2 (r1 LAMP) and the slot's R block R = r2 (r1 R) there, so
the pan stage and the sum both read sound. The stereo buffer's R side is written by the hook,
R x the R gain ramp computed as stock does (the voice's gain word at `0x254f90 + 0x38 v`, plus
its step at `0x254f98 + 0x38 v` a sample from the second sample on), and stock's own write of
that side (L x the R gain) goes to a scratch block for this block (the table's entry at
`0x258eec + 8 v`; the hook before the sum puts all sixteen entries back). PAN is stock's own
gains on each side, so it acts as balance; the sends read both sides.

**Held by the runner's stereo step now:** each voice's stereo buffer after the pan stage: with
R == L bit for bit the mono run's on every filter type (and sounding on both sides); with R
silent the L side the mono run's and the R side silent; the table stock's after every block.

**The ColdFire's part** (after the merge with v0.73):
- **SLICE** (3): the analysis, the fine view and the zero-crossing snap read a stereo slot (the
  louder side for the envelope and peaks; (L + R) / 2 for the frames the editor draws and snaps to).
- **PREVIEW** (1): a stereo slot in the pool is previewed in stereo by the DSP (`pvmix`: a frame
  a word, L to the L side, R to the R); a stereo sample on the +Drive is sent mixed down.
- The sampler's scratch words past the 64th go after the recorder's GAIN words (`SC_OVER`):
  the 65th, WERP's `segnext`, had lain on the recorder stage's first float since v0.40
  (harmless: each is written and read within its own run), and the preview's new word is kept
  from block to block.
- **The sample program is 27 KB** with the L and R render, past its 24 KB after PERC: it is at
  L2 `0x200b0000` (32 KB) on this branch, between the room proven on units and PERC. The first
  build with code there: a test for the unit (every sample machine runs from it).

**Still to do before a test build:** the coupled field-route step (a stereo WAV through the
import, the link, the pool and the DSP's load; preview, a note beside an FM Tone track, slice,
save and load), the sends heard in stereo, CHAN STEREO on the recorder, the gate.

## The field route on both processors (2026-11-27): a stereo note against its two halves

**What the first route step got wrong.** Its failures (a silent first note, R silent, NaN) were the
harness's, not the build's:
- **The coupled emulator silences a track's later voices on every build.** Each voice after the
  first on a track reaches the chain's dispatch (sw `0x1c950e`) and leaves it zero. Measured with
  plain mono samples on v0.76, the released build, so this is the emulator's own limit (a unit plays
  chords). The track's third voice there also carries huge values (1e29) into the track buffer,
  which a stereo voice turns into NaN. So a coupled check can hear only the first note after boot.
- **It read the track buffer before the stereo hook ran.** It read at the sum's end
  (`0x1c2557`), the patched instruction itself, so the R half still held stock's g L. The hook
  returns at `0x1c255a`.

**Now** (`emu_coupled_stereo.py`, the gate's `stroute`). Three runs, each from the power-on load
and each playing one note as the first note after boot, so on voice 0:
- the stereo sample (L a 200 Hz saw, R a 330 Hz sine);
- the same note as a mono sample of its L channel;
- the same note as a mono sample of its R channel.

Stereo is right when it is exactly those two halves. Measured on v0.76-t1 (2026-11-27):
- **Track buffer, L half:** the L run's, bit for bit, every block.
- **Track buffer, R half:** the R run's to float rounding (1e-8; the hook adds g R - g L onto
  stock's g L).
- **Every stage of the chain:** each stage's input for the R pass, and the amp's R output, are the
  R run's bit for bit (`diag8`, `diag9` in the hunt).
- **The voice's stereo buffer** (the pan stage's output, read by the main bus and the sends): the L
  side is the L run's and the R side the R run's, exactly from the second block on. The note's
  first block takes the mix first and then L, so it is within 2.5e-7.
- **Faults:** no NaN anywhere.

The negative control is v0.54-t1, with its own layout.

**The runner, too:** `sharc_stereo_leak.py` finds no register and no engine-memory word
(`0x240000..0x260000`) that differs, at any stage call of the voices after a stereo voice, between
a stereo run and a mono run. That holds with one slot or two, in DUP or not.
`sharc_stereo_slots.py` cannot drive a second voice through the chain on the runner: its frames
carry no voice allocation.

**Still not checked by any emulator:** two or more stereo voices at once, a retrigger, and voice
stealing. The coupled emulator silences every voice after the first, so these are for the unit.

## v0.76-t3 (2026-11-29): stereo on voices 9-16

**Report** (NiKo on t2): stereo works when the sample plays on voices 1-8; on voices 9-16 it goes
mono (L only), and with an FM Tone chord on DYN or 14 voices the sampler can fall silent until a
power cycle.

**Cause.** The hooks between the amp and the sum (the mid hook, the pan hook, the sum hook) took a
stereo voice's block from `0x257ea8 + 4 v`. That is not a per-voice table at the time the hooks
run: in the runner it held voices 0 and 1's blocks in its first two words, then pairs at 16-byte
steps with gaps, so voice 9's entry was voice 5's block. Every check before t3 played the stereo
note on voice 0, where the entry is right. On another voice the pan hook wrote the stereo voice's L
into a different voice's block (that voice's sound replaced) and left its own block holding the
gain ramps: a level instead of sound on the main bus and the sends, and the other voice's track
broken.

**Fix.** `VOICE_BLOCK = 0x254a60`: the table stock's pan stage itself reads (sw `0x1c9aea`,
`I2 = DM(I3, M5)` with I3 stepping 4 a voice from `0x254a60`), sixteen block pointers 0x80 apart.
The gains (`0x254f90 + 0x38 v`) and the stereo-buffer table (`0x258ee8 + 8 v`) were checked
against the same trace and are stock's own per-voice reads.

**Held by the runner's stereo step now:** a stereo note on voices 9 and 15 (the frame record is
per voice): L and R each bit for bit the mono sample of that channel, every track buffer's L half
the mono run's and R half the R run's, and **every voice's block after the pan stage** the mono
run's. t2's code fails it (voice 5's block changed, voice 9's wrong).

## Stereo combs: first measurement (2026-12-01)

`0xb81526` (the comb filters, sw 0x1c9c08) traced over `step_stereo`'s comb runs (4 blocks each,
voice 0, `$SP/comb_foot.py`): 8 calls, R4 = 0x253a60 (voice 0's comb state), R8 the voice's block
in (32 words), R12 its own output buffer (32 words, which the body then mixes in at sw
0x1c9c12..0x1c9c44). Per call it reads the state between R4+0x24 and R4+0x14c (about 0x130 bytes)
and writes only R4+0x24..0x28; it reads and writes four regions of about 0x74 bytes at
0x2ff9b0, 0x2ffad0, 0x2ffbf0 and 0x2ffd10 (stride 0x120). Open: whether those four regions are
the delay lines (four comb taps) or scratch, whether they are per voice, and how far they reach at a
low FREQ (a long delay) -- the next probe runs voices 0, 5, 9 and 15 at the lowest and highest
FREQ. If per voice and this small, an R copy for four stereo slots is a few KB, within the L2 room.

**Second probe (FREQ at 0x0000 and at 0x7f00, nothing moving, 6 blocks):** the same footprint at
both ends, so no delay line that grows with the period. What the comb keeps from one block to the
next is two words of its state, R4+0x24 and R4+0x28; the rest of its state it only reads (its
parameters, six taps 0x38 apart). The ~0x74-byte regions are not delay lines: there is one more of
them for each block run, 0x120 lower each time, and each is written before it is read -- scratch on
the DSP's stack. So a right-side pass needs, per stereo slot, R's own copy of those two words and an
output buffer of 32 words for R; then the body's mix (sw 0x1c9c12..0x1c9c44) done again for R's
block. Memory is no limit (about 0x90 bytes a slot); the cost is the comb run twice for a stereo
voice, and the mix to repeat. Still to confirm: the comb state's stride per voice (voices 5, 9, 15).

**The comb's mix (sw 0x1c9c05..0x1c9c44), first read:** R12 is set from DM 0x4e02 (the comb's own
output buffer) just before the call at 0x1c9c08; after it, 0x1c9c12 reloads the same DM 0x4e02 and
a short loop (8a_rel back-jumps at 0x1c9c1a and 0x1c9c3f, a 12a counter at 0x1c9c2d) adds that buffer
into the voice's block with a gain read through I1/I5. Plan for the right side: one wrapper over
the whole span (0x1c9c05 to 0x1c9c44), not just the call -- the span re-run for R with R's two
state words swapped in, R's block in place of L's and a 32-word R output buffer in place of DM
0x4e02's, its relative jumps relocated into the wrapper's copy. Then the MONO fallback for combs
goes, and the runner's stereo step adds: comb on a stereo note with R = L bit for bit the mono
run, R silent leaves L exact and R's comb output differs, every other voice untouched.

## t4 still left-only on voices 9-16 (2026-12-01): the plan before any t5

NiKo on t4: voices 9-16 still left only. No stereo build until the failure is reproduced and
measured (owner). Correction to the QA handoff: the per-voice stereo buffers (`0x257ee8 + 0x100 v`)
ARE filled in the runner since G12 (the pan stage, through `0x258ee8`), and `_pan_hook` writes R
there; that was not the gap. What no check has done: R != L on a voice above 8, read at the R side
of that voice's stereo buffer and at the main bus R (`0x25bbe8`), and the path after the stereo
buffers (`0x1c1fb0` into `0x258f68`) has no R != L check at all.

In order:
1. The unit first (QA step A): a fixed test sample (L 200 Hz saw, R 330 Hz sine), sample pushed to
   voice 9+ by a held FM chord; which of (a) saw left / silence right, (b) saw both sides, (c) both
   mixed, on the main out and the track outputs, with PAN hard L/R, chord released, and whether plain
   v0.76 also shows 15 voices on DYN.
2. Runner today: voices 9 and 15, R != L, the stereo buffer's R side and the main bus R
   (ST_FMPROBE; then a gate check). t1..t4 must fail whatever check is kept.
3. If neither settles it: a diagnostic build for the owner's unit (voice, slot, ANY, ODD, MONO,
   RBLK peak, stereo-buffer R peak, STEREO_PTR entry vs assumed), ideally a dump of
   0x254a00..0x25c000 while voice 9 plays, loaded into the runner as its state.
4. Audit every per-voice address in stereo.py against the stock instruction that steps it over all
   sixteen voices (one table here); `_pre_hook` to save and restore the one STEREO_PTR entry it
   changes instead of writing all sixteen from a formula.

**QA's check run on t4 (ST_FMPROBE=9 and =15, R = -L/2):** the voice's stereo buffer is right
(L == the mono run's, R == the mono R run's), and every track buffer "matches" -- but the track
buffers match for **both** mono samples: track 0's R half is the same whether the voice plays L's
sample or R's. So the high voice contributes nothing to the track buffers in the runner (the
FM voices below it are all that track 0 holds). Every track-buffer check on voices 9 and 15 since
t3 was vacuous: it could not have failed. This is the blind spot. Next: find what gives a voice
above 8 its level in the sum on the unit (the ColdFire's allocation writes, absent from the
runner's frames), model it, and require t4 to fail before any fix.

**Why the high voices add nothing in the runner (2026-12-01, at the sum loop `0x1c2515`):** the
block-pointer table the sum reads, `0x257ea8`, holds in the runner
`[v0, v1, 0, 0, v2, v3, 0, 0, v4, v5, 0, 0, v6, v7, 0, 0]` -- only voices 0..7's blocks, in pairs,
with two empty words after each pair -- while the pan stage's table (`0x254a60`) lists all sixteen
blocks 0x80 apart. Nothing writes `0x257ea8` while the runner plays (traced): it comes from the
snapshot as set up at boot. So in the runner voices 8..15 are never summed into the tracks, and on
the unit something fills the empty words (voices 8..15, a second group of eight -- QA's "two
groups" question) that the runner does not model. Every stereo fix so far was checked where only
voices 0..7 reach the sum; on the unit, voices 9..16 reach it by that other route, which none of our
hooks touch. Next: find the writer of those words (a static search over section 7 and the
ColdFire's DSP commands), model it so the runner sums all sixteen, then t1..t4 must fail a check
reading the right output for a stereo voice 9..16 with R != L.

**Stock's sum loop setup** (sw 0x1c2509..): `I5 = 0x2578b8` (fade bytes), `I2 = 0x257898` (track
entries), `I4 = 0x257ea8` (block pointers), loop count 16. With the runner's table
`[v0, v1, 0, 0, v2, v3, 0, 0, ...]` read a word per pass, passes 0, 1, 4, 5, 8, 9, 12, 13 get voices
0..7 and passes 2, 3, 6, 7, 10, 11, 14, 15 get a null block. The reading that fits: the table is
filled in pairs from two groups of eight, `{a, a+1, b, b+1}`, the second group (voices 8..15) never
filled in the runner. If so, the sum's pass number is not the voice number for most voices, and
the track entry / fade byte our sum hook reads for voice v (entry v) may belong to another voice --
which the runner cannot show, its tracks and fades all zero. A static search found no immediate
writer of the table: it is filled at boot, or by computed addresses, or from outside the DSP.
Settled only on the unit: a diagnostic build (QA B) that dumps `0x257898..0x2578c8`,
`0x257ea8..0x257ee8` and `0x254a60..0x254aa0` while a sample plays on voice 9+.

**The unit's answer (a tester on t4, the L-saw / R-sine sample, 2026-12-01):** with a held 8-note
FM chord pushing the sample to voice 9+: (a) saw left, nothing right -- on the main out, on the
track's own outputs, and with PAN hard left or right. With the chord released (the sample alone,
on a high voice): (c) both mixed on both sides. So R is silent **before** the sum and the pan
(both paths lose it the same way): the R render or R pass for a high voice yields nothing, or its
R block is zeroed after it is rendered (the once-a-block zeroing, if the unit runs voices 8..15 at
another point of the block than the runner does), or the voice is matched to the wrong slot. With
nothing else playing, the high voice gets no slot at all (the mix: the fallback for no slot). The
sum hook (t4) and the block table (t3) are downstream of this. Next: the diagnostic build (slot,
R peak after the render and before the sum, the order voices and slots are handled in a block),
then make the runner do what the unit does; t1..t4 must fail; then the fix.

## 2026-12-01: "15 available" is not the stereo bug (owner)
The owner: it comes from v0.78's one-voice lock. With that firmware installed, a track whose machine
is locked to one voice automatically, but was loaded before (never opened as a newly created
machine), does not show its locked voice in VOICE SETUP; the total just reads one less (15 of 16).
So it is the lock's display, not a stereo slot or a missing voice. Struck from the stereo questions.

## 2026-12-01: G13 (the runner's Type 4b / (lw) stepping) against released v0.76
QA found, from a static read, that this runner core runs Type 4b (l, x, w) = (1, 1, 1) as a long-word
pair stepped x8 and (lw) modifiers x8; the PRM and upstream digikit say a normal word and x4. G13
corrects both in our fixups (digikit untouched); engine-init snapshots are keyed `_g13`.
- The boot loop's voice-block table (0x257ea8) now holds sixteen blocks in order, 0x80 apart
  (`0x804acf90` .. `0x804ad710`), and nothing is written past it into 0x257ee8. Before: `[v0, v1, 0, 0, ..]`
  with v8.. written over the stereo buffers. Exactly QA's prediction.
- Released v0.76 (proven on units) under G13: SHARC parts wipe, stock, garbage, stress, chords, smp,
  mnm+frame, decode+map+voice+guard and link+rec+mainrec+pvmix+tdm all pass, types 0-4 bit-identical to
  stock. (The scoped G12's widening had broken link and mainrec; G13 does not.) stereo fails, as it
  must: v0.76 has no stereo code.
- flexlevel fails three facts, all of the form "on the runner a take comes out at its source's level".
  Under G13 the v0.50-unity take renders 4.0 dB (out of the amp 4.4 dB) under its source; before, 0 dB.
  The unit was measured losing 6 dB there (TRK_HW_DB = 6, NiKo's numbers), "in stages the runner does
  not model". So G13 moves the runner most of the way to what the unit does: further evidence for it.
  The three facts were measured on the faulty runner; re-deriving them (the remaining ~1.6 dB, and
  whether TRK_HW_DB's note changes) is for the owner to decide, not to be loosened here.
- mainmark and recwhole not yet run under G13.

## 2026-12-01 (evening): the fix (QA's constants) under G13, and what is not yet proven
- **The gain layout, seen directly.** In the runner under G13, with frame record 1 panned hard left and
  the rest at centre, the words at `0x254db4 + 0x1c v` (L) and `0x254f74 + 0x1c v` (R) read 0.1096 for
  every v but v = 1: L 0.155, R 0.0. So the per-voice gains are 0x1c apart from those bases, as QA read
  them; `0x254f90 + 0x38 v` is not a per-voice array.
- **The existing stereo facts:** with the fix (`PAN_GR0, PAN_STEP_R, PAN_STRIDE = 0x254f74, 0x254f7c,
  0x1c`) every one passes; the same tree with t1..t4's constants back (branch `negctl/t4-pan`) fails the
  pan-stage ones (R = L, R silent, the retrigger: every voice's stereo buffer against mono).
- **The new per-voice fact** (a stereo note on frame record 0..15, PAN hard left and hard right, the
  rest at centre: every voice's stereo buffer R side the mono R sample's): the negative control fails
  30 of 32 cases; the fix passes records 0, 4, 8, 12 and fails the others. On the others the note does
  not reach the pan stage at all, in the mono run too: the sampler plays it (voice v's output, peak 0.89)
  but every voice block into the pan stage is zero. So the fact says nothing there yet, and is not in
  the gate. Not caused by the pans (no pans set: record 1 reaches no stereo buffer, record 4 does);
  widening G12 does not change it. Records 0, 4, 8, 12 = 0x70 apart = 4 x 0x1c: something between
  the sampler and the pan stage in the runner still steps a per-voice table 4x too far, or the
  runner's frames give only those records a sounding chain. Open.
- So: the fix is right where the runner can show it (the layout, voices 0/4/8/12, every older fact),
  and the unit (t90's screens, the t4 PAN-hard-left test) is the confirmation for the rest.
- 2026-12-02: traced. At the pan loop's start (sw 0x1c9ae7), record 4's note is in voice 4's block
  (0.011 -> 0.033 over blocks 2-5); record 1's is in no voice block at all, though the sampler plays it.
  So stock's per-voice chain outputs nothing for records other than 0/4/8/12 in the runner under G13.
  Handed to QA (a 4x stride somewhere between the render and the pan stage, or the frame transport).
- 2026-12-02 (QA's reply): **G12 is not a pan-stage fact.** Stock's per-voice set-up (sw 0x1c8c3b..,
  at engine init) forms voice v's records with plain MODIFYs (0x1c8ca6 `I0 = MODIFY(I1, M4)`, M4 =
  28 v; 0x1c8cb8, M2 = 0x70 v). With G12 narrow the runner scaled them x4, so only voices 0/4/8/12
  were set up. Confirmed: in the init snapshot built with G12 everywhere (`_g13_g12w`; the earlier
  "widening does nothing" test had reused a narrow-G12 snapshot), the ramp records at
  0x254bf4 + 0x1c v and the pan records at 0x254db4 + 0x1c v read (1.0, 0.0) for all sixteen voices;
  with G12 narrow, for 0, 4, 8, 12 only. G12 fires at init at 0x1c8ca6, 0x1c8cb8, 0x1c8dc5.
- Still open: with that snapshot, record 1's ramp record is alive during the note (0.52 -> 0.82),
  but voice 1's block (0x254a60 + 4) is empty at the pan loop's start, though the sampler renders the
  note (0.89). So the render's output does not reach voice 1's block: a second mis-scaled step
  between the render and the chain, or our sampler's own output address for voice v.

## Stereo combs: the wrapper (v0.84-t7, 2026-12-04)

**The mix, measured** (`$SP/comb_trace.py`: every instruction of sw 0x1c9880..0x1c9c60 hooked over
`step_stereo`, registers at each, writes outside the stack). The call at 0x1c9c08: R4 the voice's comb
state (voice 0: 0x253a60), R8 = I5 the voice's block, R12 the comb's own buffer (read from a pointer
the mix reads again at 0x1c9c12 into I1). After it, for a 32-sample block, one path: dry gain from
DM(7, I0) stepping by DM(9, I0), wet gain from DM(0, I0) stepping by DM(2, I0) (I0 the voice's words,
0x255134 for voice 0, only read), out[n] = wet_n x comb[n] + dry_n x block[n] into the block in
place, each gain stepped after its sample; then JUMP back to 0x1c98b9, the per-voice loop. Nothing
else is written. Two other branches (0x1c9c1a, 0x1c9c26) are taken only for other block lengths.

**The comb state's stride:** the state tables lie end to end (0x2533e0 + 16 x 0x20 = 0x2535e0, +
16 x 0x48 = 0x253a60), and 0x253a60 + 16 x 0xd4 = 0x2547a0, the amp's table: 0xd4 a voice.

**The wrapper** (`wr_st_comb`, `dnfw.sampler.stereo._comb`, on the call at 0x1c9c08): for a stereo
voice, L's call as stock's; then R's call with R's two comb words in the voice's place (CRST, per slot,
following L's where something else changed them, as the generic wrapper's sync), R's block in R8 and a
buffer of its own (RCOMB) in R12; then stock's mix on R's block, and L's mix (as the body is about to
do it) into LLAST, so the next wrapper finds L's block unchanged. A different path through stock's
mix leaves L's block unlike LLAST: the next wrapper counts it (ODD) and the voice is mono for the
block, as before (narrower, never wrong). The MONO fallback is no longer how combs play.

**Placement.** stereo.asm grew to 13.4 KB; its old room (0x200a9200..0x200abe00) had 150 bytes left,
and v0.86's sample tables (0x200a9400..0x200ab000) sit in that room. Code and data moved to
0x20098400..0x2009fd80: inside the range proven on units (0x20088400..0x200b0000), 64 KB clear of the
stock image (dsp._check_l2), used by nothing else. So stereo and LEAN can be merged.

**Runner checks** (`--steps stereo`, added): no ODD on any filter type; for each comb type, on voices 0
and 8 (the records this runner carries to the pan stage; 8 checks the stride): R = -L/2 gives the
voice's stereo buffer after the pan stage (the main bus's and the sends' source) its L side the mono L
run's and its R side the mono R run's, bit for bit, every block, and every track's L half exact; R
silent leaves the L side and the L halves exact and track 0's R half unlike mono's. (The track
buffers' R halves are not compared with the R run: the sum hook adds g R - g L to stock's g L, exact
only to rounding, by design; a first version of the check that compared them failed on that alone,
by one bit in some samples, while the stereo buffer was exact.)
`gate_hwrules.py` now also covers stereo.asm and a window round each of its patched call sites.
