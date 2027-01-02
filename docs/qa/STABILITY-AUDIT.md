# DN2 mk2 stability audit

**Auditor:** the DN2 mk2 Stability Auditor (independent of the build session, QA and the sibling firmware's auditor).
**Written:** 2026-12-11 14:30Z (09:30 New York). **Tree:** `main` at `5a0ecbc` (v0.96 RECCLEAR), with
`pr6-port` (`729ca2f`) for `docs/memmap.json` and `step_costsweep`, and `usbmulti-t9` for the two test-line bugs.
**Plan audited:** project doc `claude/PLAN-dn2mk2-december-stability-2026-12-10.md`.

Nothing here is an instruction. Each finding gives its evidence so the build session can take, defer or
decline it.

## How to read the evidence

- **[read]** I read it in the source at the line given.
- **[derived]** arithmetic of mine on numbers the repository already holds. Check the arithmetic.
- **[hypothesis]** fits the evidence; not proven. Each has a test that would settle it.

**The first report (09:30) ran nothing.** Since 13:00 the bench runs in this session (the owner's go-ahead;
`docs/qa/AUDIT-LOG.md` has the trail), and the section below holds what has been measured. Findings not
named there are still reading only. The list of what I could not check is at the end.

## Measured since the first report (2026-12-11, 13:00 to 14:30 New York)

All in the SHARC runner on `main`'s DSP program, with scripts on this branch (`scripts/audit_*.py`) and their
output in `docs/qa/data/`. None is a gate step.

| finding | what ran | result |
|---|---|---|
| **F2** confirmed, one number corrected | `audit_cost_blocks.py`, 14 machines, 34 runs | The worst block is **1.3 to 1.7 x** the 8-block mean in every run. TRX-CY: mean 23,101, steady 30,300, note block 33,943, with track effects 39,254 (5.9 % of a frame). VO-6 at the top 40,902; DPRO-DENS at the top 39,320. My "perhaps 50,000" for the note's block was too high: it is about 3,600 over a steady block. |
| new | the same runs | **PERC's track effects cost about 5,300 cycles a block on a voice that has never played.** |
| **F3** confirmed | `audit_reserve.py`: 4 TRX-BD, 2 SID, 4 ONESHOT | Without the samples struck: 0 voices left out. With a four-note ONESHOT chord: **all six PERC / Monomachine voices left out on the chord's block and the next one**, at a load of 0.69 to 0.78. TRX-BD costs 2,400 cycles. |
| **F3**, a second cause found | the same | A sample voice struck while still ringing costs about 32,700 for that one block; the next block reserves 1.25 x that (163,554 for four) although the cost is back to 20,000. That is the second dropped block. |
| **F1** consistent | the same | On the model's clock LIMIT is 197,000 after MARK0 and we enter at 18,000: a window of about 180,000 (27 % of a frame), near the 164,000 derived from the unit. |
| **F5** partly answered | `audit_state_diff.py`, 4 PERC machines | TRX-BD and EFM-RS: the probe note is sample-identical after a first note has died away, so their trig re-initialises what they use. The track effects' filter words and `amph` do differ but did not change the sound. **PI-RS keeps its delay lines across notes** (1,536 of 2,048 words differ, the note differs by about 7 % of its peak). TRX-CH is noise and cannot be judged sample for sample. |
| **F6** demonstrated | `audit_runaway.py`, PI-HH, delay lines set to 1e6 | **Never wiped, never recovers.** No non-finite sample, no wipe recorded, and the output sits at a peak of 1.4 (the machine's own limiter) through two new notes, where a clean voice peaks at 0.3 to 1.0. Under the guard's "2 or more" test too, so nothing detects it. Only a machine change or a reboot clears those words. |
| new, Q-D-17 | `audit_runaway.py --abuse`: one voice, a note every block for 14 blocks with knobs moving at random, **no load** | **PI-RS reaches the +-8 clamp (+18 dBFS)** and PI-HH 3.4. Both come most of the way back within about 10 blocks of normal play. |
| the same, swept | five P-I machines x six seeds, 24 abuse blocks | **In 30 runs none stayed stuck and none was wiped.** Highest peaks: PI-RS 8.0 (the clamp), PI-HH 7.85, PI-BD 6.97, PI-SD 3.56, PI-RC 2.89, against clean peaks of about 1.4. Afterwards the last ten blocks are within 0.9 to 1.4 x the clean run's level. |
| the whole table | `audit_cost_blocks.py`, the other 28 PERC machines | `docs/qa/COST-TABLE-worst-block.md`: all 42 machines. The mean understates the worst block by 1.37 to 2.5 x. Heaviest: VO-6 40,902, DPRO-DENS 39,320, TRX-CY 39,254 (about 6 % of a frame each). Lightest with effects on: about 7,100 to 8,000, of which 5,300 is the effects. |


### Proposed code for F3 (two commits, emulator only, not gated)

`1806766` and `c44ec86` on this branch change the guard's expectations, nothing else:

1. a PERC or Monomachine voice **not struck** this block is expected at its last cost x 1.5, at least 12,000,
   not at FLOOR (60,000);
2. a voice **struck** with the machine it last ran is expected at the most that machine has cost in its slot
   x 1.25; only a note that brings another machine keeps FLOOR;
3. a ringing sample voice reserves at most SMP_FLOOR;
4. a sample voice struck this block reserves its last cost x 2.125 (a voice struck while it rings runs both
   notes for a block).

The chord scene over 34 blocks (`docs/qa/data/reserve-proposal-2026-12-11.txt`): **48 voice-blocks left out
on `main`, 22 with the first commit, 15 with both**, and the four cheap PERC voices play in every chord
after the first. What is still left out is real overload: that block needs about 221,000 cycles of a
198,000 window. The scene with the samples silent stays at 0.

What the build session should know before taking any of it:

- The DSP objects in those commits are regenerated so the runner runs the source. **No firmware image was
  built**, and nothing was gated. Each is one `git revert` away.
- A machine whose cost follows its knobs (DPRO-DENS: 11,700 to 39,300; VO-6) can cost more on a note than
  its slot has seen. The slot then overshoots once by up to about 28,000 cycles and remembers. The P/8
  cushion (83,000) covers about three such voices in one block.
- The first note of a machine in a slot still meets FLOOR, so the first chord still drops everything.
- Without part 4, part 2 lets PERC run and the chord's fourth sample voice is the one left out, then
  stopped. That would undo v0.49's sample-first rule, so the two commits belong together.
- It uses 33 words of the Monomachine scratch in L2 (0x200A7240 to 0x200A72C4), until now unused.
- The runner's own `guard` and `reserve` steps pass on it (all 20 checks). I did not run the
  unit tests, `stress`, `chords` or any ColdFire step.

**What this changes for Q-D-17.** There is now a second suspect beside F4, and this one is demonstrated in
part: a P-I voice has a state that sounds distorted, passes every check, survives notes, and by the code
survives a reload onto the same machine (F5). What is not shown is a natural way into it: knob-and-retrigger
abuse drives the same voices to the clamp, but they came back in all 30 runs of the sweep. The tester
post's step 2 (change the machine and back) separates the two suspects: it cures this one and not F4.

## Pass of 2026-12-11, 16:55 to 17:35 New York

How the audit runs changed at 17:00 (`claude/HANDOFF-dn2mk2-to-stability-auditor-how-it-runs-2026-12-11.md`):
one pass per trigger, no self-scheduling. This is the first such pass. It ran nothing in the emulator; it
reviewed what the build session landed and answered its questions.

**Status of the findings after the build session's reply (15:20) and channel doc (15:30):**

| finding | decision | note |
|---|---|---|
| F2 | accepted | the budget uses the worst block |
| F3 and its two commits | week 2's review | with the budget design |
| F6 | taken | a range check on recursive state |
| F13 | taken | into the cost table |
| F11 | taken | the trap and task-change log is week 3 |
| F10 | **not the reporter's case** | see below; still a defect of the stereo line |
| F4 | open | waits for the guard words from a unit (`stab/guardw`) |
| F1, F5, F7, F8, F9, F12 | no decision yet | six; under the limit of eight |

**F10 withdrawn as Q-D-16's cause.** The reporter's answers settle it: the slot no longer shows ST and a
reload from the library plays stereo again, so the saved format byte changed. An unfreed slot cannot do
either. I was wrong to rank it first. One line from reading `main` that may help the build session's lead 1:
the only writer of a pool slot's format on the main line is the library load (`csrc/sampler/link.c:2851`,
the library entry's format copied in), and the main line treats any format but 1 as a slot it cannot play
(`link.c:797`, `:2948`). So what a build without stereo does to a format-2 slot when it opens and saves
that project is the path to trace.

**Review of `stab/guardw` (commit `cd448d0`), by reading.**

- It is read only on both sides, as described. The DSP copies 16 words into the idle packet's spare units
  and advances a window counter it masks and bounds; the ColdFire keeps the last of each window.
- **It gives what F4 needs without a hold on the DSP**, because the pairs that must come from one frame sit
  in one window: MARK (0x124) and MARK0 (0x13C) are both in window 4, and PREV (0x04), PREV_MARK (0x24) and
  OURS_END (0x28) are all in window 0. So `MARK - MARK0` is that frame's entry time, and `OURS_END - PREV`
  is where our voices ended in the frame before.
- **The tool should compute those differences itself**, modulo 2^32, for every sample, and keep their lowest
  and highest. As written it keeps the highest raw value of each word (`tools/dn2diag.py`, `worst[off] =
  max(...)`), which means nothing for a free-running clock stamp. For LIMIT the lowest is the worst, not the
  highest.
- F4 is about a value with two states, so the tool should print the entry time once a second as a series
  (or its lowest, highest and a count in each third of the range), not only one worst figure.
- Each window is one packet in five, so a single block's cost (a note's block) is caught about one time in
  five. For the cost table that is enough if the tester's pattern loops for 30 seconds or more; say so in the
  tester steps.

**Q-D-17b, the build session's two questions.**

1. *Is F5 (PI-RS keeps its delay lines) a separate case?* Yes. F5 was measured at the voice's own output,
   with the machine never changing and no reload. It is the machine's own state.
2. *Would a stock machine show the same carry-over?* I have not run it. One thing in the description points
   away from a filter: the loaded run's block is the clean run's waveform times -75 **sample for sample**. A
   filter's leftover state adds its own ringing to the block; it does not scale the input by one number. A
   constant factor over a whole block is what a gain that was left at a stale value does, for the one block
   before it is set again: the amp's level or envelope, or a track level that is interpolated a block at a
   time. So the check I would make first is to print the stock chain's per-track gain words for that track
   in the block before and the block of the probe, in both runs. A stock FM track put through the same
   type change would also tell, and if it shows the same factor the cause is stock's and not ours to reset,
   only to avoid (for instance by not passing through the other type).

**The memory-map gate step (`stab/memmap`).** Not run by me. On what it still cannot see, two things the
tool could add cheaply, both from F9:

- circular buffers: whenever an instruction runs with a non-zero length register, claim the whole span from
  its base register to base plus length for the code that ran it, not only the words it happened to touch;
- DMA: record every write to the SPORT and link DMA start and count registers and claim the buffer they
  describe for stock.

Each turns something the trace cannot see into a span the merge step can compare.

## Summary

1. The plan's direction (a fixed budget, the guard dormant) is right. **Its numbers are not.** The room for
   our voices on a unit is about a quarter of a frame, not 38 %, and the cost table it would budget with is an
   8-block average, not a worst block (F1, F2).
2. Two mechanisms in the guard explain most of the "drops beside samples" reports by arithmetic alone,
   without any memory fault (F1, F3).
3. For Q-D-17's distortion that lasts until a reboot I have a leading suspect the plan does not list: a
   latching change in how long **stock's own** work takes before our code runs, measured on a unit in
   October and never explained (F4). It can be confirmed or ruled out on the reporter's unit with the
   firmware he already has.
4. The `persist` step does not test a reload. Its "reload" is a machine change, which is the one thing that
   resets a voice (F5).
5. Q-D-16 and T9-JUMP each have a candidate cause from reading the test line (F10, F11).

## Findings, worst first

None of these could harm a unit. The gate's safety steps are not in question here.

### F1. The budget is about 25 % of a frame, and the guard can use under half of that

**Severity:** changes how a note plays. This is the plan's central number.

**Evidence.**

- The unit's frame, measured 2026-10-01 (`docs/sharc-load.md:152-158`): the handler up to the call 0.5 %,
  **stock from the routine's entry to our splice 33.3 %**, the splice to the end 29.2 %. Stock is about 63 %
  whatever plays (`docs/sharc-load.md:124`).
- The guard's deadline counts from the frame's start, `MARK0` (`src/dnfw/perc/guard.py:28`, `:338-343`), so
  stock's 33 % before our entry is already spent when our first voice asks.
- LIMIT = min(0.6 P, P - TAIL - P/8) (`guard.py:128-179`). With TAIL about 0.29 P that is 0.58 P, about
  389,000 cycles after `MARK0`. We enter at about 225,000. **[derived]** Our window is about 164,000 cycles,
  a quarter of the frame.
- Our dispatch takes about 30,000 of it before any voice (`src/dnfw/sampler/guardrail.py:26`; v0.95 may have
  lowered this, I have no newer figure).
- A voice starts only if its expected cost, **at least FLOOR = 60,000**, still fits (`guard.py:66`,
  `:350-357`). The costliest voice measured is about 30,600 and the cheapest about 1,300 (bench
  `notes/2026-12-10-machine-costs.md`). **[derived]** So the last 60,000 cycles of the window can never start
  a voice, and voices can start only in the first 74,000 or so: four voices of 20,000, or three of 30,000.
- The repository's own model agrees. `docs/guard-cushion.md:15-18`: with a unit-like tail the guard left out
  738 voice-blocks in 96 blocks of 8 voices (passage A) while the mean load was 0.75 P.
- The v0.69 guardrail's limit was derived without the tail. `guardrail.py:25-27`: LIMIT_GUARD = 401,040 is
  0.6 P "measured on the SHARC runner", where TAIL stays 0 (`guard.py:132-133`). MACHINE SEL therefore accepts
  kits up to 320,000 cycles of weight where the unit's window is about 164,000. **[derived]** Every kit
  between the two is accepted and then rescued by the guard, which is what testers report.
- The emulator's cushion model puts stock's time elsewhere: `docs/guard-cushion.md:20` has the tail at 0.57 P,
  the unit had 0.29 P after the splice and 0.33 P before it. The totals agree; the split does not, and TAIL,
  the 3/4 cap (F3) and the P/4 floor all depend on the split.

**Suggested fix.** Budget from the unit's numbers: P less stock at its highest (F4), less our dispatch, less a
margin. That is roughly 160,000 to 215,000 cycles for voices. Drop FLOOR to the machine's own worst block
(F2) as soon as a table exists. Count the dispatch's cost as its own line and treat cutting it as budget
found. Recompute `guardrail.py`'s LIMIT and its stale weights (ONESHOT is 28,913 there and 10,320 in the
December table).

**the sibling firmware:** yes, if it kept the `MARK0` deadline, FLOOR and the runner-derived limit. It must use its own numbers.

### F2. The cost table is an 8-block average with two idle blocks in it

**Severity:** changes how a note plays (the budget would be set too generous).

**Evidence [read].** `step_cost` and `step_costsweep` run 8 blocks with the note at block 1 and report
`sum // 8` (`scripts/sharc_waverider_m5.py:2004-2007`; `pr6-port:scripts/sharc_waverider_m5.py:2068-2096`).
Of those 8 blocks:

- block 0 has no note;
- block 1 does not render: a fresh voice's read position is 32.4 after block 0, under START = 35, so the
  note waits a block (`src/dnfw/md/voice.py:41`, `:311-312`);
- block 2 is the note's block: the host's scale function (4,666 instructions, and a second pass after a
  machine change, `voice.py:206-211`), the machine's init and trig, then the render;
- blocks 3 to 7 render.

**[derived, then measured]** Six blocks carry the whole sum. A steady block costs about 8/6 of the mean and
the note's block a little more: see the table above for the numbers (my first estimate of the note's block
was too high). A frame has to fit its worst block, and on step 1 of a bar every track's note lands in the
same block.

The clock behind the table has one fitted number: MEM_SCALE 0.9 from the silent frame, which is mostly stock's
DDR accesses (`sharc_waverider_m5.py:1288-1292`). The cost of our own code (instructions and L2, run from L2
through the instruction cache) was never compared with a unit.

**Suggested fix.** Report each machine's **highest single block**, separately for the note's block and a
sounding block, and a block where a voice changes machine (`voice.py:144-177` clears up to 2,048 DDR words).
Then measure chords and sixteen notes in one block rather than summing single voices. Calibrate on a unit as
in "Measuring without a spare unit" below.

**the sibling firmware:** yes if it measures with the same step.

### F3. Three sample notes in one block silence every PERC and Monomachine voice

**Severity:** changes how a note plays. This is Q-D-10 and the first half of Q-D-17.

**Evidence.** `perc_limit` reserves each sample voice's expected cost and gives PERC what is left:
LIMIT_PERC = LIMIT - min(RESERVE, 3/4 LIMIT) (`guard.py:308-317`). A voice struck this block reserves at least
SMP_FLOOR = 30,000; one ringing on at least 12,000 (`guard.py:74`, `:80`, `:291-301`).

LIMIT counts from the frame's start, so 3/4 of it is not 3/4 of our time. **[derived]** With the unit's
numbers a PERC voice can start only if RESERVE is under about 74,000 (389,000 - 225,000 entry - 30,000
dispatch - 60,000 FLOOR). Three sample notes struck together reserve 90,000. About six ringing sample voices
reserve the same. In those blocks no PERC or Monomachine voice runs at all, whatever it costs. Each gets a
strike and a fade out (`guard.py:543-572`), then a fade in (`:454-498`): a dip on every such voice at every
chord. At the cap, LIMIT_PERC is about 97,000, less than the time already gone at our entry.

v0.91 lowered the floors. The cap's reference is the fault.

**Suggested fix.** Until the guard goes dormant: take the cap from the time left at entry, not from LIMIT;
reserve a sample voice's measured worst block instead of a floor three times its cost; do not let one
retrigger block's cost set the next block's reserve; and give a PERC voice that is not struck this block
its last cost with a margin instead of the 60,000 floor, as v0.91 did for sample voices.

**the sibling firmware:** yes if it has `perc_limit`'s reserve.

### F4. Stock's own time before our entry has two states, 150,000 cycles apart

**Severity:** changes how a note plays. My leading suspect for Q-D-17's "until a reboot". **[hypothesis]**

**Evidence.** `docs/sharc-load.md:118-166`: on a unit, stock's work between the routine's entry and our
splice took 33.3 % of a frame in one state and 10.6 % in the other, for the same instructions. The low state
"stays down across machine changes until something resets it". The cause was put down to memory stalls and
parked on 2026-10-01. Nothing since has explained it.

A guard whose deadline counts from `MARK0` turns that hidden state straight into behaviour. In the cheap state
our voices have about 150,000 cycles more, roughly double. In the dear state the same kit is over the limit on
every block, and the voices that give way are exactly PERC's and the Monomachine's: sample voices are reserved
for (F3) and stock machines are not guarded. A voice faded out and back in block after block sounds like grit
on those tracks only. A project reload does not change it, because it is not our state and not project data.

That matches each part of Q-D-17, and it explains why the runner cannot reproduce it and why the memory map is
clean: the emulator has no memory stalls. It also explains reports that come and go with no change to the
pattern.

**What I do not know:** which state today's builds sit in after power-on, and what flips it. In October a
note of ours lowered it and a reboot raised it, the opposite direction to "a reboot cures it". So this may be
wrong, or the trigger may differ now.

**The test, with no new firmware.** When the distortion is present, hold FUNC on a PERC page
(`docs/SAFETY.md:25`, the load meter): if a light pattern shows a high load or CPU that the same pattern does
not show after a reboot, this is it. Two more questions separate the other suspects:

- does changing the track's machine to FM TONE and back cure it without a reboot? Then it is voice state (F5, F6);
- is it still there with every send at 0? If not, it is the stock delay or the reverb path.

**Suggested fix.** Publish the entry time (`MARK` - `MARK0`), TAIL and LIMIT on the FUNC line and in DIAG, so
one reading from one tester answers this. Budget for the dear state. Un-park the October question
(`docs/ideas-backlog.md` §29): if the cheap state can be held, it is worth more than every optimisation of
ours together.

**the sibling firmware:** yes. It is stock's behaviour, under both firmwares.

### F5. `persist` does not test a reload, and its measure can pass distortion

**Severity:** changes how a note plays (a false "not reproduced").

**Evidence [read].**

- The step's reload is "every track to MIDI for 8 blocks and back" (`sharc_waverider_m5.py:1570-1582`). A
  slot that is not ours has its `on` word cleared (`src/dnfw/perc/program.py:826-835`), and the next block of
  ours resets the whole voice (`program.py:364-371`). A project reloaded onto the same machines may never
  pass through another type. Whether stock's reload does is not established anywhere I found.
- A voice that keeps its machine is never cleared: `fresh` runs only when `on` is 0, and the Machinedrum's
  words are cleared only on a machine change (`voice.py:144-177`). The track effects' filter states sit in
  the PERC state block and are cleared only at power-on and by the non-finite wipe. So state that survives
  notes and reloads is the design, and the step's own comment says what it checks is "state a machine change
  does not reset" (`:1577-1578`).
- The load is 24 blocks (16 ms). The comparison is RMS and peak within 1 dB (`:1645-1672`). Distortion can
  sit inside 1 dB. One difference was put down to a free-running phase without a check (bench
  `notes/2026-12-10-q-d-17-persist.md`), and one probe was silent in both runs.
- The step is not in the gate (`scripts/gate_sharc.py:37-45`).

**Suggested fix.** A state-diff scene: load, then quiet, then one note on a deterministic machine, against the
same note on a fresh voice, **with the machine types never changing**. Compare the audio sample for sample and
diff every word of the voice (its 32 state words, 256 Machinedrum words, its delay lines) a few blocks after
the note. Every word that differs is a named piece of state that outlasts a note. Decide for each whether the
note or the kit load should reset it.

**the sibling firmware:** yes for its own machines.

### F6. The output guard catches NaN but not a runaway

**Severity:** changes how a note plays.

**Evidence [read].** `out_guard` wipes a voice only when a sample's exponent is all ones; anything else is
clamped to +-8 and passed on (`program.py:478-493`). A voice whose state has run away to a large finite value
puts a +18 dBFS rail into the stock chain every block and is never reset (F5). The fade path already has the
right test, "2 or more in size starts from 0" (`guard.py:565-569`).

**Suggested fix.** Count the blocks a voice sits at the clamp; after a few in a row, treat it as blown: wipe,
record it in the existing BLOWN words. Same for a non-finite or out-of-range read position.

**the sibling firmware:** yes if its output guard is the same.

### F7. A voice that is inaudible for 43 ms is put to rest until its next note

**Severity:** changes how a note plays. This is the old "Monomachine voices go silent" family.

**Evidence [read].** The rest is decided on the track's buffer **after stock's filter and amp**
(`program.py:69-74`, `:210-235`): 64 blocks under -96 dB and the voice costs nothing and plays nothing until a
trigger (`:417-419`, `:425-436`). A held note behind a closed filter, an amp volume locked or modulated to
zero, a PERFORM macro at zero: each is silent after the chain while the machine is still sounding. Opening the
filter afterwards gives silence. The Machinedrum voice has its own rest on its own output
(`voice.py:246-267`), which is the sound test; the post-chain one is the unsafe one.

**Suggested fix.** Rest on the machine's own output only. Under a fixed budget a sounding voice is paid for
anyway, so the post-chain rest buys nothing.

**the sibling firmware:** check; it applies if the sibling firmware kept the v0.29 QUIET rest.

### F8. The pitch table is read in place inside the sample pool, with no gap either side

**Severity:** cosmetic today; a near-miss in the memory layout.

**Evidence [read].** The Machinedrum's host pitch table is never copied out of where the ColdFire ships it:
pool offset TABLE_AREA (`src/dnfw/perc/live.py:37`, `src/dnfw/md/core.py:79-83`), read on every note by
`gnd.py:37`, `pi_rc.py:198`, `trx1.py:541`. It sits in the recordings' area: the bank pages end exactly where
it starts and the slice area starts exactly where it ends (`src/dnfw/sampler/machines.py:139-157`). The
loader refuses frames over it (`csrc/sampler/link.c:1108`). I did not prove the same for every run-time
writer of the pool (the recorder, the RAM probe, bank and slice saves). It is sent once, at power-on, so a
single stray write would detune PERC until a reboot and survive every reload.

**Suggested fix.** Copy it beside the decoded tables once, with the rest of `table_fill`. Add a checksum of
the decoded tables to DIAG, so a tester's unit can say whether tables are intact after a fault.

**the sibling firmware:** only if it ships tables the same way.

### F9. What the memory map can and cannot say

**Severity:** cosmetic (a limit of the method, no clash found).

My own list of the DSP addresses, from the constants in `src/dnfw/waverider/dsp.py`, `perc/guard.py`,
`perc/program.py` and `sampler/machines.py`: **no span of ours overlaps another, and the reviewed shares are
the real interfaces.** Two things run edge to edge: F8, and the sample code's span ending exactly at the
64 KB line below the non-cacheable window (`dsp.py:109-110`, `:450`).

Is the method sound? For what it traces, yes. What it cannot see:

- **Paths no scene runs.** It is a trace. Stock's footprint is only what the runner's scenes make stock do:
  no long delay times, no Overbridge, no external input, no USB audio.
- **Writes that are not instructions.** DMA with a computed start, and the pointer `docs/timing-model.md:85-88`
  already names. Neither is excluded.
- **The real stacks.** The runner's own stack is exempt (`scripts/sharc_memmap.py:42`), and on a unit the
  engine task's stack is in stock's heap, which ends 0x550 bytes under our region
  (`docs/HANDOFF-second-firmware.md:143`, `dsp.py:66`). The trace cannot show a deep stack.
- **Time.** Words are a union over the run. "We wrote, stock overwrote, we read" looks the same as a clean
  share.
- **Inside a share.** Once a range is listed, any access in it by a listed owner passes. The track buffers
  are shared as one range: a fade written into another track's buffer would not show.
- **Stock writing what we only read** is not a clash by `clash()`'s rule (`sharc_memmap.py:193-201`).
- **Everything outside the DSP.** ColdFire RAM, the +Drive and the link's packets are not traced at all.

**Is any intended share unsafe?** The guard's words are shared by PERC, the sample code and `block_count`,
and nothing checks that only one writes each word. Otherwise none that I could fault.

**the sibling firmware:** the limits are the tool's, so they hold there too.

### F10. Q-D-16: a stereo slot is never given back when its note ends

**Severity:** changes how a note plays (test line only). **[hypothesis]** for the report, **[read]** for the code.

**Evidence** (`usbmulti-t9:src/dnfw/sampler/program.py`, `_assign`, `_free`, `stereo_voice`). There are four
slots. A voice takes one on its first stereo note. `_free` is called in one place only: when that voice next
plays a **mono** sample. A note ending, a voice stolen, a voice stopped by the guard: none frees it. So the
first four voices to play a stereo sample hold the slots until a reboot or a mono sample, and every other
voice plays the mono mix ("past the cap: the mix it read stands").

That gives a mono that depends on the project and on nothing saved: a project whose stereo samples reach more
than four voices is mostly mono on every stereo build, and a new project with one or two tracks is stereo. It
also fits "when choked": a stolen note lands on a voice with no slot. It may be the same thing as the
long-standing voices 9 to 16 report.

**The question for the reporter:** how many tracks in that project play stereo samples, and are they set to
more than one voice?

**Against the build session's reading** (bench `notes/2026-12-11-q-d-16-project.md`, which suspects the
pool slot's saved format byte): that note says the mono survives power cycles. A slot that is never freed is
cleared by a reboot, but the same four-voice shortage comes straight back in a project that spreads stereo
samples over more than four voices, so "still mono after a reboot" fits both. Their question to the reporter
(does the slot still show ST?) and this one together decide it: ST shown and more than four voices is this
finding; no ST is the format byte.

**Suggested fix.** Free the slot when the voice stops sounding, or let `_assign` take the slot of a holder
that is not sounding.

**the sibling firmware:** only if it takes the stereo line.

### F11. T9-JUMP: the bad frame points at the harness before it points at memory corruption

**Severity:** unknown until checked; possibly no fault of the firmware's. **[hypothesis]**

**Evidence [read].** The resumed PC, 0x400d987a, is not code a task was in the middle of. It is the first
instruction of the sequencer's timer interrupt (`docs/jump.md:40`). Nothing returns to a handler's first
instruction, so this was never a saved context that got overwritten. The harness enters that handler itself:
`isr()` writes a made-up exception frame at one fixed address, `STACK_TOP - 0x100`, runs to a sentinel within
3,000,000 instructions, then puts back D0-A7 and the PC (`scripts/emu_jump.py:193-204`). It does not put back
SR or anything the RTOS keeps. `guest()` uses the same address.

So if t9's code, inside that handler, makes the RTOS switch tasks or runs past the bound, the harness forces
the old registers back while the RTOS believes another task is running, and the next switch saves a context
that belongs to nobody. v0.94 passing and t9 failing would then mean: something on t9's tick path now blocks,
yields or takes much longer.

**Added 14:50, and it makes this the leading explanation.** The bench note puts the corrupted context's
"stack top near 0x46a1ff00". `scripts/emu_jump.py:74` has `STACK_TOP = 0x46A20000`, and `isr()` and `guest()`
both set `sp = STACK_TOP - 0x100` (`:196`, `:210`): **0x46A1FF00 is the harness's own stack, not a task's.**
So "the jump task" in the note is the harness's made-up interrupt context. For the RTOS to hold a saved
context there, it must have switched tasks (or taken an exception) while running inside a synthetic
`isr()`; the harness then reused the same eight bytes and the handler's own pushes ran over the saved
frame. A saved frame with its SR word overwritten and its PC intact is what that leaves.

What it does not settle is whether a unit would mind. If t9's tick path makes the RTOS yield from inside the
timer interrupt, that is a real fault. If it only takes longer or lets a second interrupt in, it may be the
harness alone. The check below tells which.

**Check first:** in the rapid/pp run, log every trap #0 and every change of the current task between
`isr()`'s entry and its return, and whether the bound was hit, on v0.94 and on t9. If t9 switches there, the
next question is whether its code calls a task-level routine from interrupt context, which would be a fault
on a unit too. Only if it does not switch is the hunt for a stray writer the right next step.

**the sibling firmware:** no.

### F12. What no gate step exercises

**Severity:** changes how a note plays (untested behaviour).

- **A frame that overruns.** The runner's clock is fed: each block starts at a clean multiple of P whatever
  the last one cost (`sharc_waverider_m5.py:1616-1630`). What a late frame does to the next one on a unit has
  never been run anywhere.
- **Both processors together in time.** The runner has no ColdFire; the ColdFire steps talk to a Python DSP.
- **More than a few dozen blocks.** `persist`'s load is 16 ms; the cushion passages are 64 ms.
- **A real reload, a project switch, CLEAR, a machine change on a sounding track** (F5).
- **Stock's state after our load:** the delay's and the reverb input's feedback after a +18 dBFS burst (F6).
- **Stock machines beside ours under load.** Stock identity is checked on quiet buffers.
- **Controls moving during a note** on the memory clock: the dirty-words path runs the host function again
  (`voice.py:193-202`).

### F13. PERC's track effects run on a silent voice

**Severity:** cosmetic for the sound; costs budget.

**Evidence [read, measured].** `fx()` is called after the render or the silence alike
(`src/dnfw/perc/program.py:451-456`), so the effects filter a block of zeros on a voice that is resting,
left out by the Monomachine budget, or has never played. Measured: about 5,300 cycles a block
(`docs/qa/data/cost-blocks-2026-12-11.txt`, blocks 0 and 1 of each "fx" row). Eight such tracks are 6 % of
a frame.

**Suggested fix.** Skip `fx()` when the block was silenced, once the filters' own states have run out
(or simply when the voice has no machine yet and when it is resting).

**the sibling firmware:** only if it has PERC's track effects.

## Verdict on the plan

**Keep:** the freeze, the diagnosis, the fixed budget, the guard as a net, taking the sibling firmware's tools.

**Change:**

1. **Measure on a unit before choosing limits, in week 1, not week 3.** Everything in F1 to F4 turns on four
   numbers only a unit has: the time at our entry, the tail, each machine's real cost, and which state stock
   is in. The guard already measures all of them every block (`guard.py:26-48`). They need publishing, not
   new measurement. This is diagnostics, not a feature.
2. **Fix the cost table before using it** (F2). A budget built on averages will be wrong in the direction
   that drops notes.
3. **Say the real polyphony out loud now.** With stock at 63 % and a margin, our voices have roughly
   160,000 to 215,000 cycles: three to six heavy voices, or ten to fifteen light ones, for the whole kit.
   "About 8" holds only for mid-weight machines with no margin, no dispatch cost and no chords. The owner
   accepted strict limits; he should see this number before week 2 is built on it.
4. **Add F4 to week 1.** If stock's dear state is the cause of Q-D-17, no rework of ours fixes it; only
   budgeting for it, or holding the cheap state, does.
5. **Cheap fixes that do not wait for the rework:** the reserve's cap (F3), FLOOR per machine (F1), the
   post-chain rest (F7), the runaway wipe (F6). Each is a few lines in one place and removes a reported
   behaviour while the guard is still live. One per test build.
6. **Do not remove the strike, steal and fade layers until zero skips is shown on a unit**, not in the
   runner. The runner's clock is the thing in doubt.

**Is 31 December realistic?** For "no kit the firmware accepts ever drops, glitches or stays wrong": yes, if
the limits are as strict as point 3 and a tester's readings arrive by about the 18th. For the full list
(budget, kit layer, note-on admission, guard layers removed, every inventory bug fixed, each change gated on
its own): no. A gate is over an hour, each step is its own build, and week 3 is the holidays. A plan that
fits: by the 31st, the cheap fixes, the corrected table, strict kit limits and the guard still in place but
idle on every accepted kit. Admission at note-on and the guard's removal follow in January, behind the
switch the draft already describes.

## Measuring without a spare unit

The tester procedure (bench `notes/2026-12-10-tester-load-procedure.md`) will work, with three weaknesses:

- one voice is about 3 % of a frame and the meter reads whole percents, so lines 3 to 5 carry an error of a
  third. Use four tracks of the same machine and divide;
- once the guard acts the meter stops rising, so lines 6 and 7 measure the guard, not the cost;
- it cannot see where in the frame the time goes, which is what F1, F3 and F4 need.

Better, and already in the firmware: each slot's last cost in cycles (`COST_PERC`, `COST_SMP`), the frame's
length, TAIL, LIMIT, the skip count and both marks are words at 0x2DE000 to 0x2DE140. `tools/dn2diag.py`'s
SCAN already reads a memory range from a unit. One dump while each test kit plays gives real cycles per
voice, the real tail and the real entry time. A peak-hold per machine type (the draft's step (a)) makes it
a single reading.

## Scenes the torture suite, the soak and the replay harness should hold

1. **State diff** (F5): every machine, load then quiet then note, against a fresh voice, types constant.
2. **Reload as stock does it:** first record what the frame's type words do across a real project load in
   the coupled emulator, then replay exactly that.
3. **Chord beside PERC** (F3): a four-note ONESHOT chord every step beside four PERC and two Monomachine
   voices. Pass: no PERC block left out.
4. **Step 1 of the bar:** sixteen notes in one block, every machine family, on the memory clock. Report the
   worst block.
5. **Entry-time sweep** (F4): the same kit with the clock's entry time set to 10 %, 20 % and 33 % of a frame.
   Pass: the accepted kit plays with no skip at 33 %.
6. **Overrun:** make one block run to 1.2 P and carry the lateness into the next. Pass: one late frame,
   then the same output as a clean run.
7. **Closed filter** (F7): a held Monomachine note, the chain silent for 100 blocks, then opened. Pass: it
   sounds.
8. **Runaway** (F6): a voice's filter state poked to 1e20. Pass: wiped within a few blocks and recorded.
9. **Tables intact:** checksum the decoded tables and the pitch table before and after every other scene.
10. **Stock FX after a burst:** a +18 dBFS block into the sends, then silence. Pass: the delay and reverb
    returns decay as a clean run's do, nothing non-finite.
11. **Controls moving mid-note** at 150 BPM and above, with chords, on the memory clock.
12. **Soak:** minutes are out of the emulator's reach, so this one is a tester's: a fixed project at the
    kit limit for ten minutes, then the DIAG dump. Pass: skip count 0, BLOWN count 0.
13. **Stereo, when it rebases:** more than four voices of stereo samples (F10).
14. **Machine change on a sounding track, CLEAR, and a project switch mid-pattern,** each followed by scene 1's
    comparison.

## What I could not check, and why

Each of these is an open risk, not a pass.

- **Any run at all.** No emulator inputs in this session. Every [derived] number rests on the October unit
  readings, taken on a much earlier build, and on the December runner tables.
- **Stock's buffers:** circular buffers set through index, base and length registers, and DMA. That needs
  the stock image disassembled. I relied on `docs/timing-model.md` and the boot-stream checks in `dsp.py`.
- **ColdFire RAM and the +Drive.** I did not derive our writes there. The ColdFire side got a reading only
  where the two test-line bugs led.
- **Each machine's own note-on.** Twenty-two thousand lines of machines; I did not read which words each
  trig resets. Scene 1 finds them mechanically.
- **The sample machines' and FLEX's paths, the recorder, the main tap.** Read only for their guard use and
  fixed addresses.
- **The plate.** Its input guard and loop gain only (`src/dnfw/plate/live.py:87`, `:122-125`, `:207`). Its
  state is never reset after power-on; with a loop gain under 0.97 it decays, so I did not pursue it.
- **Stock's delay and reverb feedback as Q-D-17's cause.** Not excluded. Since v0.33 nothing non-finite
  leaves our voices, so it would need stock's own filters to hold a finite burst. Scene 10 tests it.
- **Overbridge, USB audio, PERFORM, slides, p-lock storms** as budget breakers: not measured by anyone yet.
- **How much v0.95 cut the dispatch cost,** and whether the 30,000 figure still holds.
- **Stereo's cost**, and whether F10 is the reporter's case.
- **Whether a frame overrun re-enters the block routine.** If it can, our fixed save area
  (`program.py:22`) would be overwritten and stock's registers restored wrong. I found no evidence either
  way; scene 6 cannot answer it, only the stock handler's code can.


### Pass of 2026-12-11, 22:47 to 23:05 New York (reading only; nothing run)

**Status of the findings after the build session's reply of 22:15:**

| finding | decision |
|---|---|
| F1, F5, F6, F7, F12 | taken |
| F8 | taken for week 3 |
| F9 | noted; its two additions and a single-writer check taken for week 2 |
| F2, F13, F11 | taken earlier |
| F3 and its two commits | week 2's review |
| F4 | open; waits for the guard words from a unit |
| F10 | withdrawn as Q-D-16's cause |
| F14, F15, F16 (below) | new, no decision; three, under the limit of eight |

#### F14. `dn2diag.py guard`: "our voices' end" is taken across two frames and prints about 4.29 billion

Severity: low (the computer-side tool only; no unit build changes). It should be fixed before the tester
steps are posted, or testers will post a meaningless column. **The error is mine:** pass 2 said PREV and
OURS_END share a window, so their difference is one frame's. They share a window, but not a frame.

Evidence, from the source:
- `guard.entry` runs once a frame at PERC's entry and stores this frame's MARK0 in PREV
  (`src/dnfw/perc/guard.py`, `p.st(PREV, 8)`).
- The idle packet is packed in `tdm_tx`, at the front of the sample program
  (`src/dnfw/sampler/program.py`, `program()`: `tdm_rx, verify_step, recorder, probe, tdm_tx`, then the 16
  slots, then `G.end_mark`). PERC's tail enters the sample program, so the packing runs after PERC's entry and
  before this frame's `end_mark`.
- So in every packet PREV is **this** frame's MARK0 and OURS_END is the **last** frame's end.
  `OURS_END - PREV` is minus (the frame's length less where our voices ended), which modulo 2^32 is a number
  just under 4,294,967,296.

`MARK - MARK0` is right as it is: both are written before PERC's voices in the same frame.

Suggested fix (tool only): `ours = (OURS_END - PREV + PERIOD) mod 2^32`. PERIOD (0x10) is in window 0 too and
is this frame's MARK0 less the last one's, so the sum is where our voices ended the frame before, counted from
that frame's MARK0. PERIOD only moves when the frame's length is between 300,000 and 3,000,000 cycles, so:
drop any sample whose result is not between 0 and PERIOD, and print how many were dropped.

Three smaller points on the same loop, none blocking:
- It sleeps a whole second between samples, so `guard 60` gives 60 samples. Each window is refreshed about
  300 times a second. Sampling about ten times a second and printing the series once a second gives 600
  samples for the same minute, which is what the thirds count needs to show two states.
- A sample is not checked for being new. Each window comes with its age; a sample whose window 0 or window 4
  is older than the sampling interval is a repeat and should not be counted.
- One wild value (the first sample after power-on, MARK0 still 0) sets the lowest or highest and empties two
  of the three thirds. The same 0..PERIOD test on the entry time fixes it.

Applies to the sibling firmware if its tool derives the same pair.

#### F15. MM-1 explained: the DIGIPRO build ran with its cursor at −1, and nothing bounds the cursor

Severity: medium as a hardening gap (a wild DDR write if the cursor ever holds a bad value); no evidence it
happens on a unit. This answers the build session's request for a second pair of eyes on MM-1.

The stray spans are not an index error in the build's arithmetic. They are the build doing its normal work
for **wave −1**, with all four cursor words (`L.DG`: w, l, j, c) reading 0xFFFFFFFF for six blocks. Every
recorded address follows from that:
- `cb = DIGI + (w << 13)` with w = −1 is 0x8207e000, one wave below the table.
- l = −1 is not 0 and is under 9, so each output takes the level path: N = 1024, reads at `cb` (level 0's
  place), writes at `cb + 4 (2048 − N)` = 0x8207f000 for even j.
- j starts at −1: the seven taps read words 1020..1023 first (0x8207eff0, the span's exact start).
- Six blocks of 8 outputs are j = −1..46: 24 even values of j give the 24 words written
  (0x8207f000..0x8207f060), and the taps reach word 49 (0x8207e000..0x8207e0c8). Both span ends match the
  baseline in `docs/memmap-footprint.json` to the word.

What it shows:
1. `build()` only tests `w < 32`, signed. Any negative w builds below the table: w = −7 would write at
   0x82073000, inside the Machinedrum tables (they end at 0x820749a8). Any w of 32 or more makes `ready()`
   pass with nothing built.
2. With c = −1 the copy of the DPRO tables to L2 is skipped (`ifz(c)`), so that run also played from
   whatever L2 held.
3. The cursor lives in the Monomachine render scratch, which other code shares (the memory map lists it as
   read by the sample machines). I could not find from the source alone where it is zeroed.

Questions for the build session: which gate part holds the cursor at all-ones for six blocks (a part that
fills state with a non-finite pattern would do it), and what zeroes the cursor at load on a unit?

Suggested fix: treat the cursor as valid only when 0 ≤ w ≤ 32, 0 ≤ l ≤ 9, 0 ≤ j < N and c is 0 or 1;
anything else resets it to (0, 0, 0, 0) and rebuilds. Zero it explicitly at load. Then the baseline's two
stray spans go, and the gate fails if they come back.

Applies to the sibling firmware if it carries the same DIGIPRO build.

#### F16. Q-D-17b: the stock control changed track 0 only; our machines stayed on the other tracks

Severity: low (nothing blocks on it; `persist` passes at the voices' own outputs).

The control (`f978960c`, `DNFW_PERSIST_T0`) puts a stock machine on track 0 and finds track 0's buffer at the
probe block identical to six digits to the PERC run's. That rules out track 0's own voice. It does not yet
show the signal is stock's: in both runs the heavy load and tracks 1–7 and 14 are still our machines, so
something of ours that reaches track 0's buffer would give the same result. There is a second reading of
"identical with the same ratio": the clean run's block is then identical in both runs too, so even the clean
block in that buffer is not track 0's voice.

Suggested check, when convenient: the same run with no machine of ours on any track in the probe phase (and,
if the scene allows, a stock-only heavy load). If the block is still there, it is stock's and the closure
stands as written. Until then "not track 0's voice" is what was shown.

#### Reviewed and fine

- `4ce4f787` otherwise does what pass 2 asked: worst kept high for the costs, TAIL, SKIPS, RESERVE and the
  wipes, low for LIMIT and LIMIT_PERC, none for clock stamps; the thirds count is right at its edges.
- `68ff9510`: v0.97's own spans (the guard words read by the sample program, LINK's `dwin`) match what
  `cd448d08` does: reads of the guard's 80 words and one new LINK word, nothing of the guard's written.
- `cd448d08`'s window pick: `dwin` masked to 0..7 and held under 5, so an unset word picks window 0.

#### What I could not check, and why

Nothing was run. F14 is from the order of the code, not from a clock that moves (the runner's EMUCLK is
still); F15's match is arithmetic against the recorded spans, not a replay.

*(Committed by the build session on 2026-12-12 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-3-not-pushed-2026-12-11.md`, unchanged; the scheduled run could not push.)*


## Pass 4, 2026-12-12 (F14 and F15 checked; F17 to F19)

### Checked: F14, the guard tool (`5cdde990`). Passes review

- The arithmetic is as asked: our voices' end is `OURS_END − PREV + PERIOD`, all three from window 0, and PERIOD
  is the guard's measured last frame length (`guard.py:32`), so the value is exact for the frame it describes.
  The entry time is `MARK − MARK0`, both from window 4.
- The stale limit fits the link: the idle packet goes out every block and carries one of five windows, so a
  window is at most about 5 periods old while the link is idle. 151 periods only drops samples taken while a
  SEND holds the link, which is right.
- Three notes for the tester steps, none of them a change to the tool:
  1. Ask testers to paste the `dropped:` line. A non-zero "end out of range" or "entry out of range" is itself a
     reading we want (a window caught between two packets, or a clock value we do not understand).
  2. The worst-of columns (TAIL, the COST words) are kept from stale windows too. That is fine: they were true
     when heard.
  3. `guard` with no SECONDS prints one reading with no stale check. The steps should always give a duration
     (`guard 60`).
- Not checked: whether the ColdFire can answer GUARDW while `gwin_in` is halfway through a window (the two run
  in contexts I could not tell apart by reading). If it can, a sample could pair one frame's PREV with another's
  OURS_END. The range check drops nearly all of those; one in range could set a false "highest". If the highest
  reading from a tester stands alone far from the rest, treat it as suspect.

### Checked: F15, the DIGIPRO cursor (`7ca2a64b`, v0.98). The all-ones case is fixed; two things follow (F17, F18)

The check does what it says for the case the runner showed (all-ones restarts the build, the bank comes out equal
to a clean build). The bounds asked about (w 0..32, l 0..9, j 0..2047, c 0..1) are the widest each word ever takes,
but j's real bound depends on l, which leads to F17.

### F17. A cursor inside the v0.98 bounds can still write past the bank and report "done" (cosmetic, hardening)

- **Evidence.** `dpro.build` replayed in run mode from seven cursors that pass `sane()`:

  | cursor (w, l, j, c) | words written outside the bank | bank words equal to a clean build |
  |---|---|---|
  | (31, 9, 2046, 1) | 2, at 4,076 and 4,077 words past its end | 143 of 65,536 |
  | (31, 8, 2046, 1) | 3, at 1,015, 4,060 and 4,061 words past | 143 |
  | (31, 2, 2046, 1) | 3, at 511, 2,044 and 2,045 words past | 143 |
  | (30, 9, 2047, 1) | 2, at 2,030 and 2,031 words past | 2,187 |
  | (5, 0, 1500, 1) | none | 53,279 |
  | (32, 0, 0, 1) | none (nothing is built) | 143 |
  | (31, 9, 3, 0) | none | 143 |

  Every one of them ends with w = 32, so `ready` lets DPRO-WAVE, DPRO-DDRW and DPRO-DENS play from a bank that
  was mostly never built. The stray writes come from `_build_one` writing before it tests j against the pass's
  N (level word at `(2048 − N) + j/2`, the partner bytes at `(2048 − 4N) + 2j`): one output's worth, then j wraps.
- **How likely.** Only by a write that corrupts the cursor while the unit runs: see F18, the cursor is zero at
  every load. So this is hardening, not a bug anyone has met.
- **Suggested fix.** In `sane()`, test j against the pass's own length (N = 1024 >> max(l − 1, 0)) instead of
  2047, and treat c = 1 with w = 0, l = 0, j = 0 as the only valid "tables copied, nothing built" start. A cursor
  that is in range but wrong cannot be told from a right one by bounds alone; if a full guarantee is wanted, keep
  a check word beside the cursor (for example w ^ l ^ j ^ a constant, written with it) and restart when it
  does not match. Add the seven cursors above to `test_dpro_cursor.py`.
- **The sibling firmware:** applies if it carries this build routine.

### F18. The cursor is zero at every DSP load: F15's "power-on junk" case cannot happen on a unit (a correction; cosmetic)

- **Evidence.** `dsp.spans()` writes the mod's L1 region end to end: each span is zero-padded up to the next,
  and the last one (`ping.asm` at 0x2E0500) is padded to REGION's end, 0x2E7000. Computed on `main`: that last
  span is 0x6B00 bytes, and its bytes for 0x2E5400..0x2E6C00 (the Monomachine render scratch with the cursor,
  and the P-I scratch) are all zeros. The comment at `dsp.py:327` says the same. `C["fill"]` and the fill's
  other words are in PERC's scratch at 0x2DDE80, inside the "state" span, also loaded as zeros. So:
  - my pass-3 question "what zeroes it on a unit" has an answer: the DSP's own load does, every power-on;
  - the reply's "nothing clears the render scratch at load" is not right, and the planned "explicit zeroing at
    load" needs no code;
  - `C["fill"]` needs no treatment either.
- **What this changes.**
  1. v0.98 is still worth having (a cursor damaged while running now restarts instead of writing below the
     table), but its announcement says the memory "came up holding junk (which power-on memory can)". On a unit
     it cannot. No tester needs to worry that v0.97 and earlier were writing outside the table at power-on; if
     the bug inventory credits any report to this, take that back.
  2. The runner's `garbage` part models something stronger than a unit can meet for these two L1 spans. Keep it
     (it is a good robustness test), but its header should say so.
- **Suggested addition (a gate check, no firmware change).** A static test that every word the code assumes
  is "0 at power-on" lies inside a span the image loads as zeros: `L.DG`, the fill's `fill`, `cw`, `cs`, `cv`,
  `ufill`, LINK's words, the guard's GUARD block, RESTS, STRIKES, LASTS and (on `stab/f3`) GKEYS and GPEAKS.
  It takes the question out of reading and into the gate. The comment at `sampler/program.py:2830` ("the
  link's scratch is not cleared at load") is also contradicted by `spans()` (SMP_LINK_DM, 0x500 zero bytes);
  the mask there is harmless.
- **What I could not check:** that a unit applies every block of the stream (it loads our code the same way,
  so I take it as given), and whether anything restarts the DSP program without reloading it.
- **The sibling firmware:** the same question applies wherever it relies on "0 at power-on"; the same static
  check would answer it.

### F19. `stab/f3` (`d63389f3`, v0.99 in preparation): a slot's peak cost never comes down (changes how a note plays). From reading, not measured

- **What the code does.** PEAKS[t] is the most the slot's machine has cost in that slot. It is raised by every
  block's cost (`guard.py:435-439`) and reset only when the slot's machine key changes. In my proposal it was
  used only for a block whose note is struck. Since `d63389f3`, every block of every voice is expected at
  max(last × 1.5, peak × 1.25, 12,000).
- **Why that matters.** The peak is a record held since power-on, not a measure of now:
  1. *It outlasts the load.* A knob taken to its costly end for a moment (DPRO-DENS triples at high settings)
     leaves that slot reserved at 1.25 × the tripled cost after the knob comes back. The slot's machine has not
     changed, so nothing resets it. A pattern that fitted before the sweep can leave voices out after it.
  2. *It survives a reload.* The key is the machine type, and the peaks sit in L2 scratch that is zeroed only
     at a DSP load. Reloading the project, or loading another one with the same machine on that track, keeps
     the peak. Only a machine change or a power cycle clears it. That is the shape of Q-D-17's "stays until a
     reboot", in new code.
  3. *It only grows with uptime.* A cost is a clock difference, so a block in which an interrupt lands inside
     the voice reads high. One such block in an hour is kept for the rest of the session.
  4. *It gives back part of F3.* The strike block is a voice's dearest (the reset and the new note), and that
     figure now stands behind every ringing block. For peaks under 48,000 the result is still below main's
     flat 60,000; above that it is stricter than main, for good.
- **What I did not measure:** how high real peaks get, and whether any scene shows a voice left out because of
  it. Stress G is why the change was made, and a fix has to keep G passing.
- **Suggested fix.** Let the peak fall when it is not being met: each block the voice runs,
  PEAKS[t] = max(cost, PEAKS[t] − PEAKS[t] / 1024). That halves in about half a second and is gone within
  seconds, while a P-I voice that grows inside a note is still covered by the peak of the notes just before it
  (G's case). If G needs it slower, / 4096 (about two seconds) still ends with the load. Keep the plain
  record for the struck block only if it is tracked separately.
- **Scenes to add before v0.99's gate** (each also belongs in the torture suite):
  1. the chord scene's left-out count, then DENS's costly knob swept up and back, then the same chord scene:
     the count must return to the first one within a set number of blocks;
  2. the same with a reload (all tracks to MIDI and back, as `persist` does) in place of the sweep;
  3. one block's cost forced high in a slot (a poke of PEAKS, standing in for an interrupt), then the count
     must recover.
- **The sibling firmware:** applies if it takes this variant of F3.

### Where the findings stand

F14, F15, F16 closed. F5 answered (no reset; accepted). F3 taken on `stab/f3`, F19 open against it. F4 still
waits for readings from a unit. New and undecided: F17, F18, F19.

*(Committed by the build session on 2026-12-12 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-4-not-pushed-2026-12-12.md`, unchanged; the scheduled run could not push.)*


## Pass 5, 2026-12-12 (F19's two fixes checked; F20)

### Checked: F19, the fall (`f39515dc`) and the ease on a left-out block (`f17b3172`). Both pass review; F19 closes when the two remaining scenes are in

Read in `src/dnfw/perc/guard.py` (`around`) and in the assembled `perc.asm` (the `gskip` path); the two agree.

- **The fall.** A block the voice runs: `PEAKS[t] = max(cost, PEAKS[t] − (PEAKS[t] >> 10))`, set to 0 when the
  slot's machine key differs. As suggested. A peak under 1,024 does not fall, which is harmless (the floor is
  12,000).
- **The ease.** A block the voice is left out: `PEAKS[t] −= PEAKS[t] >> 2`. The lock-out it answers was real and
  my pass-4 suggestion alone would have shipped it: a voice that never runs never falls. Thank you for running
  the forced-high scene to its end.
- **Things I looked for and did not find:**
  1. *The peak reaching 0 by easing* (0 means "not yet known" and brings FLOOR back). It cannot: `x − (x >> 2)`
     is at least 1 for x ≥ 1.
  2. *A register clash in the skip path.* The new code uses I4, and I5 (left pointing at KEYS[t] by the
     expectation code) is set back to the cost word before the cost is eased, because PERC's call always gives
     `rests`. A call with `keys` but neither `rests` nor `struck` would ease KEYS[t] instead of the cost word;
     no such call exists (the sample voice's call gives no `keys`). Worth one line in `around`'s docstring.
  3. *A corrupt peak that sticks.* A peak with its top bit set is "not known" to the expectation (FLOOR), is
     replaced by the cost the next block the voice runs, and on the skip path wraps to a large positive value
     that then eases by a quarter a block (about 35 left-out blocks from the worst value). It heals.
- **Still owed before the gate** (the reply says both are queued): the DENS sweep scene and the reload scene.
  The poke covers the mechanism; the sweep covers the real size of a peak.

### F20. The ease on every left-out block gives back the struck-note guarantee in exactly the blocks that are short of time (low; changes how a note plays at worst). From reading, not measured

- **What the code does now.** Any left-out block eases the slot's peak by a quarter, whatever the reason the
  voice did not fit. In the ordinary chord scene most left-out blocks are not caused by a wrong peak: the sample
  chord's reserve took the frame. The peak was right, and it is cut anyway.
- **Arithmetic.** A struck voice is expected at 1.25 × peak. After the slot has been left out k blocks since it
  last ran its dearest block, that is:

  | left out | expected, as a share of the true peak |
  |---|---|
  | 0 | 1.25 |
  | 1 | 0.94 |
  | 2 | 0.70 |
  | 3 (the steal) | 0.53 |

  The peak is only raised again by a block the voice runs. A voice left out on its strike block (the likeliest
  block, since that is when the chord lands) and run from the next one records the ringing cost, not the
  strike's, unless the reset moves to the first block it runs (I could not tell by reading). So under a steady
  overload the peak settles at "what was last let in", below what a strike costs, and the next strike is let in
  on an under-estimate.
- **Why it is low.** The under-estimate is bounded (a quarter to a half of one voice's strike cost: a few
  thousand cycles for TRX-BD or SID, perhaps 20,000 to 30,000 for a P-I voice near 60,000), LIMIT has its own
  margin, and main already eases the cost word the same way for ringing voices. What is new is that the struck
  estimate, the thing F3 was for, now eases too. The risk is stress G's shape again (a voice of ours running
  into the samples' reserved time), only in frames that were already short.
- **What the build session's own table suggests.** After the poke the peaks settle at 15,000 to 19,000 where
  they were 7,000 and 16,000 before it, and the left-out rate falls to 0.32 per 8 blocks where it was 2.75
  before the poke. Higher reserves with fewer voices left out is not what I would expect from a steady scene.
  Two readings: (a) blocks 8 to 40 are a start-up transient (first notes at FLOOR, TAIL and LIMIT still
  settling), in which case the chord scene's headline counts (48 on main, 15 on `stab/f3`, over 34 blocks)
  compare start-ups, not steady states; or (b) eased estimates are letting voices in that then run long.
  The run's rows already hold what tells them apart.
- **Asked for (no new code, the rows are in `audit_reserve.py`'s JSON):**
  1. For the poke run, per window of the reply's table: how many blocks have `ours_end > limit`, and the highest
     `ours_end − limit`. If it is zero throughout, (b) is out and F20 stays a note.
  2. The same long run (400 blocks) without the poke, on `stab/f3` and on `main`: left out per 8 blocks for
     blocks 200 to 400. That is the steady-state comparison the 34-block scene does not give.
  3. Whether a voice left out on its strike block does its reset in the first block it runs (so the peak
     recovers the strike's cost) or not.
- **Suggested fix, if 1 shows overruns.** Ease the peak only when the peak is what kept the voice out for a
  whole note: at the steal (the third strike in one note), by a half, instead of a quarter at every left-out
  block. The lock-out still clears (from 200,000: two or three notes), and an ordinary one-block gap leaves the
  struck estimate whole. A middle course: ease at every left-out block, but never below the slot's cost word as
  it stood before this block's easing.
- **A gate scene either way:** the overrun count from item 1 belongs beside the left-out count in the torture
  suite's poke scene, so a later change to the easing cannot trade one for the other unseen.
- **The sibling firmware:** applies if it takes this variant of F3 with both fixes.

### Smaller notes

- `8567ff8d` (every block on the same stack top in `audit_reserve.py`): right for this script. The runner's
  other long scenes (the torture suite, when it comes) need the same, or they stop near block 357 too.
- `9e8a3d21` (the memory-map footprint for v0.99): GKEYS, GPEAKS and the key word sit at scratch +0x3240 to
  +0x32C4, directly after LASTS/AT/RUN (+0x3180 to +0x3240); no other `_OFF` in `perc/program.py` or
  `sampler/program.py` is at or above +0x32C0. No overlap by reading.
- The tester steps for `guard 60` are in `FIRMWARE.md` and the v0.97 notes ("we'll post exact steps"); the
  posted text itself is not in the public repo, so I have not reviewed it. The build session's reply covers the
  two points that mattered (a duration is always given; the `dropped:` line will be asked for by name).

### Where the findings stand

Closed: F14, F15, F16, F18 (accepted, claims corrected in `679ca70a`). F5 answered. F17 taken for a later
release. F19 fixed on `stab/f3`, closes with the sweep and reload scenes. F3 taken on `stab/f3`. F4 still waits
for readings from a unit. New and undecided: F20 (one finding without a decision; the backlog limit is far off).
Open question with the build session, from pass 4: can GUARDW be answered while `gwin_in` is halfway through a
window.

*(Committed by the build session on 2026-12-13 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-5-not-pushed-2026-12-12.md`, unchanged; the scheduled run could not push.)*


## Pass 6, 2026-12-13 (F17, F18, the GUARDW fix and Q-D-23's fix checked; F21 to F23)

### F21. A voice left out on the block its note is struck never plays that note (changes how a note plays). Measured on the host model for PERC; by reading for the rest

- **What the code does.** The note trigger is a one-block event: bit 16 + t of the frame's trigger word, set in
  the frame of the note only (`docs/mute-research.md`: "Mask 34 bit0 on block 1 only"). A voice reads it only in
  a block it runs (`perc/program.py:314`, `sampler/program.py:207`). The guard's skip path (`guard.py`, `gskip`)
  counts the strike, eases the cost and the peak, and fades the buffer. Nothing there or anywhere else remembers
  that a trigger came. The next block the voice runs, its trigger is 0.
- **So a left-out strike block is a lost note, not a late one.** The stock chain behind the voice still gets
  the trigger and opens its amp envelope, on whatever our voice's old state is still putting out.
- **Measured** (host model, `dnfw.perc.live.Harness`, the voice program in run mode; a note at block 1, a second
  at block 81; "left out" = the voice is not run at block 81, its state kept; peak over blocks 82 to 160):

  | voice | second note run on its strike block | left out on its strike block | no second note at all |
  |---|---|---|---|
  | PERC TRX-BD | 1.400 | 0.384 | 0.357 |
  | PERC TRX-SD | 1.316 | 0.160 | 0.160 |
  | PERC TRX-CY | 0.384 | 0.177 | 0.177 |

  The hit is absent; what plays is the first note's tail.
- **Where it bites most.** The strike block is where a voice is most likely to be left out: it is expected at
  its peak x 1.25 there, and chords land their strikes in the same block. So the scenes' "left out per 8
  blocks" counts are mostly lost notes, not one-block dips. v0.99's 0.44 per 8 blocks (six voices struck every
  8 blocks) would be about 7 % of notes missing if every one fell on a strike block.
- **Which voices.** Every PERC machine (its sound is its own decay from the trigger). The Monomachine machines
  go through the same call; one that free-runs between notes (SID at default knobs: 1.029 in all three columns)
  only misses its reset, one with its own envelope or triggered state loses the note. Sample voices: the same
  path (`around(..., struck=STRUCK)`), rarer because their time is reserved first.
- **This fits the open reports**: voices that "drop" under load (Q-D-10, Q-D-11, the first half of Q-D-17).
  The v0.91 fade and the v0.94 fade-in smooth a voice left out mid-note; nothing covers the note that never starts.
- **Asked for (no new run, the rows are in `audit_reserve.py`'s JSON):** in the 400-block chord runs on `main`
  and v0.99, how many rows with `b % 8 == 1` have a slot's `strikes` at 1 or more at the end of the block (the
  trigger zeroes the count in `mnm_ages`, so a 1 there is a strike-block skip). That is the lost-note count.
- **Suggested fix.** Remember the trigger: on the skip path, if this block's trigger bit for the slot is set,
  set the slot's bit in a new "owed" word; the voice's trigger is the frame's bit OR the owed bit, cleared when
  the voice runs. The guard's "struck this block" tests (the expectation, `_fade_in`) and the sample reserve
  must read the same OR, so the late strike is expected at strike cost and keeps its attack. The note then
  starts one or two blocks late (0.7 to 1.3 ms) instead of never. At the steal the owed bit is dropped, as the
  note is today. I name no address for the word: pick it against the newest branches.
- **A gate scene:** per note struck, did its track's buffer rise within 3 blocks. Count "notes that never
  sounded" beside "left out" and "overruns" in the torture suite.
- **The sibling firmware:** applies wherever its guard or budget can leave a voice out on its strike block
  without ending another voice to make room. Its "oldest voice ends, the new note plays" rule is the fuller
  answer; until that rule covers every case, the same latch is needed there.

### F22. GUARDW reports a window heard this very period as "never heard", and the tool then quits (cosmetic for a unit; it blocks F4's readings). From reading

- **Evidence.** `link.c:380` stamps a window `periods | 1`. The reply (`link.c:3327`, unchanged by `a650147a`)
  sends `periods - at0`. A window heard in an even period and read before the next period gives
  P − (P + 1) = 0xFFFFFFFF, the "never" code. The same file already guards this for the wipe stamp
  (`link.c:3501`, "(int)(periods - smp_blown_at) < 0 ? 0u") and with signed compares at lines 345, 386, 391.
  `dn2diag.py:113` treats 0xFFFFFFFF in any window as "the DSP has sent no guard words yet" and exits.
- **How often.** With the link idle each window is refreshed every 5 periods, half of those in an even period,
  and the SysEx task runs in whatever the audio interrupt leaves of every period: about 1 window read in 10.
  A sample reads 5 windows, so about 4 samples in 10 quit the tool. `guard 60` (600 samples) should not survive
  its first second on a unit. If a tester has run it to the end, my reading of the timing is wrong somewhere
  and I would like to know where.
- **Fix, firmware (with `stab/gwin`):** `u32 age = periods - at0; if ((int)age < 0) age = 0;`.
  **Fix, tool, for v0.97 to v1.00 units:** on 0xFFFFFFFF read the window again (up to 3 times, a period apart)
  before giving up. The tool is host-side, so this can go out without a build.
- **A check that would have caught it:** in the coupled emulator, GUARDW every period for 10 periods; no age may
  be 0xFFFFFFFF once a window has been heard.
- **The sibling firmware:** only if it carries GUARDW.

### F23. A re-latch block costs a strike but is not announced to the reserve (low). From reading

- A re-latch sets the sample voice's trigger itself (`relatch`, `again()`), after the guard has already sized
  the samples' reserve from the frame's trigger word (`perc_limit`, "triggered this block"). The block is a
  struck-while-ringing block (the code's own numbers: 32,700 against 16,400 steady), reserved as ringing
  (last x 1.25, at most 30,000).
- With v1.01's fix this is at most the 24 blocks after a note, and only while SLCE or the note moves. Four
  sliced voices under an LFO: about 49,000 cycles of a frame not reserved, inside LIMIT's P/8 margin. Before
  v1.01 it was every block for as long as the LFO ran, which is a load nobody budgeted.
- **Suggested:** no code now. One torture scene: SLICE or GRID chord with an LFO on SLCE beside PERC, overruns
  counted.

### Checked: F17, the cursor's j bound (`438577d8`, v1.00). Passes, by a full sweep

Host model, `dpro.build` in run mode, one call from every cursor: all 3,068 (l, j) with j inside its pass, on
waves 0 and 31 (6,212 runs with c both ways on a sample): no write outside the bank, and each cursor moves on
exactly 8 outputs. 192 cursors with j at or past its pass's length (N, N + 1, 2N − 1, 2046, 2047; waves 0, 17,
31, 32): every one restarts the build, no stray write. `test_dpro_cursor.py` passes here (2 tests).
One slip in the same commit: the new first lines of `guard.around`'s docstring run into the old text
("...does that today.VOICE() if it fits"); a newline is missing.

### Checked: F18's gate test (`2e74f95b`). Read, not run here; sound

The test reads the spans' own bytes only, so a word in the padding between spans reports "not loaded": the
safe direction. Its list of words is kept by hand; a zero-assumed word added later is covered only if someone
adds it (F21's owed word would be one).

### Checked: the GUARDW interleave fix (`a650147a`). The retry is right; F22 is beside it

The audio interrupt cannot be interrupted by the task, the stamp is written last, and one window recurs no
sooner than 5 periods, so an unchanged stamp before and after the copy means one frame's words. After 4
failed tries the reply goes out unmarked; rare enough to leave.

### Checked: Q-D-23's fix (`2bf1c4e9`, v1.01). It explains both halves of the report

Before: each re-latch restarted the 24-block window, so an LFO on SLCE re-struck the note every block it moved
the value, and the first time the value stood still for 24 blocks (the LFO's turning point, sooner at low
depth) the window closed and the slice stayed there: "sticks at an extreme and does not come back". After: the
slice is taken at the note plus 16 ms and then held, so a turn or an LFO afterwards changes the display only.
That is the report's first half, now the consistent behaviour; the release note should say it is by design.
Left over: up to 24 re-strikes in a note's first 16 ms while an LFO moves SLCE (F23).

### Seen, not checked

`3922e652`, `2a859dc5` (the F12 scenes in `audit_reserve.py`: heavy tracks, the storm, the DENS sweep). Their
results are not in the public repo; a REPLY with the left-out, overrun and (F21) lost-note counts would let me
check them.

### Where the findings stand

Closed: F14 to F19 (F17 and F18 in v1.00, checked above). F20 a note, numbers accepted. F4 waits for unit
readings, which F22 stands in the way of. New and undecided: F21, F22, F23 (three; the limit is eight).

*(Committed by the build session on 2026-12-13 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-6-not-pushed-2026-12-13.md`.)*


## Pass 7, 2026-12-13 (F21's and F22's fixes checked on `stab/f21`; PERFORM off read; F24, F25)

### Checked: F21, the owed note (`2e0d50ef`, `53b10184`, objects `eccaa56f`, model `27efc7f9`). Passes; two things follow from it (F24, F25)

- **Read, source and assembled listing agree.** `perc.asm` 543 to 549: `TRIG_EFF = frame word | OWED`, `OWED = 0`,
  then the ages read `TRIG_EFF`. Line 4360: the voice's trigger is `TRIG_EFF`. Lines 33353 to 33359: the skip
  path sets `OWED`'s bit 16 + t when `TRIG_EFF` has it. The one read of the frame's word left in PERC (line
  3975) is the samples' reserve and the STRUCK clear, as the reply says.
- **Measured (host model, the voice in run mode, a note at block 1 and a second at block 81; peak after it):**

  | voice | on time | frame word set, `TRIG_EFF` clear | owed 1 block | owed 3 blocks | no second note |
  |---|---|---|---|---|---|
  | TRX-BD | 1.400 | 0.357 | 1.400 | 1.400 | 0.357 |
  | TRX-SD | 1.316 | 0.160 | 1.290 | 1.309 | 0.160 |
  | TRX-CY | 0.384 | 0.177 | 0.386 | 0.390 | 0.177 |

  The voice reads `TRIG_EFF` alone, and a note owed one or three blocks plays at its full level. The "on time"
  and "no second note" columns equal pass 6's.
- **No double note, no stray bit, by reading.** `OWED` is cleared at every entry and set again only by a skip of
  a slot that is ours this block, so a slot that leaves PERC drops its bit that block. A frame trigger and an
  owed one in the same block are one trigger. An owed slot is age 0 in the order, so it is tried first.
- **The words.** `0x200a72d0` and `0x200a72d4` are inside the zero-loaded Monomachine scratch, and no branch
  uses them for anything else (searched every remote branch). `docs/memmap-footprint.json` was last recorded
  for v0.99: PERC's span there ends at `0x200a72c4`, so v1.02's memory-map step should report these two words
  as new memory until the footprint is recorded again. That is the step working, not a fault.
- **The lost-note counter** (`a66e8b5a`): the logic is right (strikes ≥ 1 at the end of the strike block is a
  strike-block skip; lost only if still owed at the next strike or the run's end). It reads the mechanism's own
  word, so it cannot see a voice that ran and stayed silent. A second count from the audio (the slot's block
  peak rising within N blocks of the strike) would be independent of `OWED`.
- **Left as it was, by the build session's decision: sample voices.** A sample voice left out on its strike
  block still loses the note (`sampler/program.py:207` reads the frame's word; its `around` call has no
  `owed`). See F25's second ask.

### F24. An owed note has no age limit: after a long shut-out every held note strikes at once (changes how notes play; a load spike at the worst moment). From reading

- **What the code does.** An owed trigger zeroes the slot's strike count in the ages every block
  (`mnm_ages`, `struck()`), so the count never reaches the steal (3), and the skip path sets the bit again each
  block. Nothing counts how long a note has been owed. It is kept for as long as the voice does not fit.
- **When a voice does not fit for long.** The test is time so far + expectation against `LIMIT_PERC`.
  `LIMIT_PERC` can fall to a quarter of `LIMIT` (the samples' reserve, capped at 3/4), and `LIMIT` itself to
  P/4. The expectation eases by a quarter per skip, except a note that brings another machine: that one stays
  at FLOOR (60,000) and does not ease. So with many sample voices ringing and a long stock tail, a PERC note
  can stay owed for as long as the samples ring: tens or hundreds of blocks.
- **Then.** When the load lifts, every owed slot is age 0 and struck in the same block: up to 16 strikes that
  were never played together, each at its costliest block, and each sounding a note whose time has passed (a
  hit 50 ms or half a second late is worse than a missing one; the stock amp envelope may also have closed, so
  the strike is paid for and not heard).
- **Evidence so far.** The build session's storm and chord rows show at most 3 blocks late, so those scenes do
  not reach this. Its `--entry-extra 204000` scene ("every voice out forever") is exactly the shut-out: on
  `stab/f21` those rows should show `owed` set from the first note to the run's end.
- **Asked for:** one scene, shut out for N blocks then released (the extra removed at a block, or the sample
  tracks stopped): how many notes strike in the release block, how late, and that block's load.
- **Suggested fix.** Give an owed note a short life, about 8 blocks (5.3 ms): after that the bit is dropped and
  the slot is stolen as before v1.02. The strike counter can carry it if the ages zero it on the frame's bit
  only (not on an owed one) and the steal for an owed slot waits for that count; or a per-slot count beside
  `OWED`. I name no address: pick it against the newest branches.
- **The sibling firmware:** applies if it takes F21's latch.

### F25. An owed strike is admitted on an eased expectation, so the time it overshoots comes out of the voices behind it (low until measured). From reading

- Each skip eases the slot's cost and its peak by a quarter (F19's fix, F20's numbers: 0.94, 0.70, 0.53 of the
  true peak x 1.25 after 1, 2, 3 skips). Before v1.02 the block after a skipped strike was a cheap one (the
  note was gone), so the eased figure was safe. Now that block is the strike itself, the voice's costliest, and
  the reply's rows say most owed notes wait 2 blocks: they are admitted expecting about 0.70 of what they cost.
- An owed slot is first in the order, so the shortfall lands on the PERC voices after it and, past
  `LIMIT_PERC`, on the samples' reserved time. A sample voice pushed out on its strike block loses its note
  (not owed), and if its last note still rings, that one plays on under the new note's envelope.
- **Evidence so far:** 0 overruns and the same peak (0.958, the start-up block) in both of the reply's scenes.
  That bounds the frame, not who was left out.
- **Asked for, from rows the build session has (storm and chord, v1.01 against `stab/f21`):**
  1. the highest load after block 0, and the highest `ours_end` against `limit` on blocks where an owed note ran;
  2. for the four ONESHOT tracks: how many strike blocks have the track's bit in `skipmask` (a lost sample note).
- **Suggested, only if the numbers show it:** on a skip whose trigger bit is set, ease the cost but not the
  peak (the peak is what a strike costs, and the strike is still to come). F19's stuck-high peak then recovers
  through F24's limit: the note is dropped, the next skip is not a strike, and the peak eases.
- **The sibling firmware:** with F24.

### Checked: F22 (`e935788c` on `main`, `b0e3d483` on `stab/f21`). Both pass

- Firmware: a negative age reads 0, the same form as the wipe stamp's. "Never" stays 0xFFFFFFFF only when the
  stamp is 0.
- Tool: up to 8 reads on 0xFFFFFFFF; each read is longer than a period, so one more read is enough in
  practice. `stab/f21`'s copy of `tools/dn2diag.py` is the older one (the branch was cut before `e935788c`); a
  test merge of `main` and `stab/f21` is clean and keeps the retry. Only a package made from the branch
  before the merge would carry the old tool.

### Read: PERFORM switched off (`a7f8f796`, `b13be370`, `3763ec83`). Sound; two notes

- With `PF_ON` 0 nothing sets `pf_ui` (every setter is past `pf_pop`'s early return), nothing is drawn, and
  `pf_publish` publishes an empty table, so the interrupt's path stays idle. Whichever of the two (the page or
  the offsets) raised the reported EXCEPTION, neither runs now.
- Note 1: `pf_poll` still writes a project's macro record in the cases it did before (a project saved to
  another slot while macros are set; NEW over a slot that holds a record). No new write; a tester who never
  used PERFORM gets none.
- Note 2: a project saved with a macro left turned now sounds as with that macro at zero. The release note
  should say so, and that the record is kept.

### Answers to the reply's two remarks

- Block 0 admitted at 0.6 P before TAIL is known: agreed for the budget design. On a unit the first block
  after the DSP loads has no note, so this is a runner matter today.
- `--entry-extra` double-counting: agreed, the 33 % figure waits for unit readings (F4), which F22's fixes
  now allow.

### Where the findings stand

Closed: F14 to F19, F21 and F22 (in v1.02, checked above). F20 and F23 notes. F4 waits for unit readings. New
and undecided: F24, F25 (two; the limit is eight).

*(Committed by the build session on 2026-12-14 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-7-not-pushed-2026-12-13.md`.)*


## Pass 8, 2026-12-14 (F24's fix checked and measured on `stab/f24`; F25's decision taken in; F26 from Q-D-28; F27 measured)

This pass had push access and the bench (the first scheduled pass that did). Runs: the SHARC runner on `stab/f24`
`decfc194`, `scripts/audit_reserve.py` with a small patch (`docs/qa/data/audit_reserve-pass8.patch`: `--release BLOCK`
stops `--entry-extra` at that block; each row also records every slot's `COST_PERC` word and `OWED_AGES`). Rows:
`docs/qa/data/owed-release-2026-12-14.txt` and `docs/qa/data/first-note-peak-2026-12-14.txt`.

### Checked: F24, the owed note's life (`dd5ab588`, objects `aef19a97` and `bd3fb7e6`, footprint `decfc194`). Passes, read and measured; one gap in the tests

- **Read, source and listing agree** (`perc.asm` 33349 to 33385 on `stab/f24`). When the slot's bit is in `TRIG_EFF`,
  its age is `OWED_AGES[t] + 1`, or 1 when the frame's own word (`0x25c4ac`) has the bit. An age of 8 or less is
  stored and the `OWED` bit set; past 8 the age is zeroed and no bit set. A note plays at most 8 blocks (5.3 ms)
  after its strike block, and a new note restarts the count.
- **No stale age.** The "one more" branch runs only when the bit came from `OWED`, and only `keep` sets that bit,
  after writing the age, the block before. An age left behind (the note played, the slot stolen or no longer
  PERC's) is overwritten with 1 by the next note's first skip. The rows show it: the ages stay at 7 after the
  release block, and the next note starts at 1.
- **Registers.** I4 is already the skip path's scratch index (the peak's ease, the strike count); I5, the cost word
  read at the path's end, is untouched; R10, the slot's bit, is intact into `keep`.
- **The words.** `0x200a72e0..0x200a7320` lies inside the zero-loaded Monomachine scratch (`0x200A4000`, 16 KB). No
  other remote branch names the address or the offset (searched `src/`, `scripts/` and `test/` on every branch).
  `test_zero_at_load` covers the 16 words, and the footprint takes the span.
- **After the drop** the trigger no longer zeroes the strike count, so the slot is stolen at its third left-out
  block, as before v1.02.
- **Measured: the release scene I asked for** (heavy tracks, chord every 8 blocks, 120,000 cycles added until the
  release block, none from it; every PERC/MNM voice left out from block 1 until then):

  | release at | notes owed | release block: load, `ours_end`, left out | next block: load, `ours_end − LIMIT_PERC` |
  |---|---|---|---|
  | block 10 | 6, 1 block late | 0.649, 74,052, none | 0.822, +11,794 |
  | block 16 | 6, 7 blocks late | 0.644, 71,340, none | 0.757, +98,851 (a new chord) |
  | block 48 | 6, 7 blocks late | 0.600, 71,327, none | 0.757, +95,876 (a new chord) |

  All six owed notes strike in the release block and nothing is left out there. The release block is cheap
  because the first block a voice runs after its set-up renders no chunk of its engine (about 3,700 cycles; F27).
  Its next block costs about 38,500, and that block is where the frame is short (see F27).
- **With notes every 8 blocks the life never runs out.** A slot's age reaches 8 at block 8 of the shut-out and a
  new note resets it at block 9, so a shut-out that lasts longer than the life still plays every eighth note,
  each up to 7 blocks late. That is F24's design; the drop shows only when strikes stop for more than 8 blocks,
  as the build session's storm rows show.
- **The gap.** No unit test or gate step exercises the latch (v1.02) or its life (v1.03). The only evidence is
  `audit_reserve.py`'s rows, which are a measurement, not a gate step. A change that swapped `keep` and `drop`,
  or lost the frame-word test, would still clear the gate. Suggested for the torture suite: in `step_guard`, a slot
  shut out (the entry hook's extra cycles) for 12 blocks after a strike, with its `OWED` bit set at the end of
  blocks 1 to 8 and clear from 9 and its age 1 to 8, and a release at block 5 that plays the note; with a control
  (a life of 0 must fail).

### F25: the decision taken in

- Declined as measured: noted. The measured scenes (storm, chord) kept `ours_end − LIMIT` at 2,786 or less.
- F27 below has a scene (fewer samples, so `LIMIT_PERC` is `LIMIT`) where a strike on an eased peak ends 14,985
  cycles past `LIMIT` (block 9: VO-6's peak eased to 16,182 by mid-note skips, the strike cost 31,723). It is F20's
  ease, not an owed strike; it is new evidence for the family F25 belongs to, offered for the same decision as F27.
- The lost sample note count (ask 2): `skipmask` is zeroed by the harness before each block
  (`audit_reserve.py` line 115) and, per the reply, by the samples' idle packet. A count that survives to the
  block's end may be the samples' `STRUCK` word (bit t set by a sample voice's first left-out block in a note;
  cleared by the note's trigger at PERC's entry): bit t set at the end of track t's strike block would be a lost
  note. I have not checked the order of that clear against the samples' skip; for the torture suite.

### Q-D-28, read (not reproduced): what a ONESHOT track's FUNC + YES reaches

- **On the sample list** (SAMP turned) FUNC + YES opens the folder browser and plays nothing (`smp_page.c` 779; the
  title bar's "FN+YES:D").
- **In the browser**, FUNC + YES held (and AUTO-PREVIEW) previews the row (`rec.c` 2460 and 1759, `fb_preview` 1471):
  - a sample in the project, or a +Drive sample already in the pool, goes by its slot (`CMD_PREVIEW`, slot, 0, its
    frames up to ten seconds);
  - any other +Drive sample goes through the loader into a free stretch of the pool, then plays from `PREVIEW_AT`.
  - Both paths refuse a sample that is not int16, on the ColdFire side.
- **The DSP's mixer** (`pvmix.asm`) only reads the pool. It adds at most ±0.25 a sample (int16 × 2⁻¹⁷) to the main
  mix after the MAIN tap, and its conversion cannot make a NaN. It stops when its words run out (ten seconds at
  most) or on the stop command. It restores every register it uses and makes stock's call with stock's own
  instructions (runner step 3f). Nothing of it outlasts the preview.
- **The input monitor** (the input added to the mix at unity, which would sound as the input's hiss) is set only by
  the recorder's own setting commands (ARM to ARM_PLAY, `sampler/program.py` 1950 to 1955 and 1961 to 1966), never
  by PREVIEW (v0.39).
- **The +Drive path's writes** stay within `pool_room`'s bounds (slots, the meta block, the tables, the slice areas
  and other projects' extents are excluded), go through the loader's VERIFY, and drop the span cache for what they
  overwrite. I found no write outside those bounds.

So, by reading, the preview writes nothing that every track reads, and nothing of it lasts past the preview. The
report's second half ("every track hissing, 8-bit, afterwards") is not explained by the preview path. The first
half ("no sound") has a candidate cause, F26.

### F26. A sample in bank B, C or D previews nothing (changes what a preview plays; cosmetic for a unit). From reading

- **The ColdFire sends a global slot** (bank × 128 + slot) with `CMD_PREVIEW`:
  - the browser's PROJECT RAM rows are global (`rec.c` 2446 gives the same `slot` to `smp_set_samp_g`);
  - `smp_lib_slot_of` returns a slot from any live bank (`link.c` 2535);
  - the slice editor's `slot` comes from `smp_word_g` (`slice.c` 170, used at 881).
  - `smp_command` passes the slot on unchanged.
- **The DSP clamps it to 0..127 and reads bank A's page** (`sampler/program.py` 2199 to 2208: `MIN(slot, 127)`, then
  `pool + 8 + 16 × slot`). So every bank B to D slot previews bank A's slot 127. Nothing I found fills that slot:
  the recorder's slots are 123 to 126, and `smp_lib_slot_of` skips bank A from 123 on. Its entry is zero, so the
  end becomes `MIN(end, 0)` and nothing plays.
- **Effect.** FUNC + YES and AUTO-PREVIEW on any bank B to D sample are silent. The slice editor's preview of a
  SLICE track whose sample is in bank B to D is silent too. If a host tool ever filled bank A's slot 127, that
  sample would play instead. If the reporter's sample was in bank B, C or D, this is the "no sound".
- **The hardening beside it.** The preview's slot path uses the entry's base and count without `entry_check`. v0.33
  put that check on every voice, for "an entry half-written by the link, a stale one, garbage ... instead of
  reading DDR at an arbitrary address".
  - The preview's conversion cannot make a NaN, so v0.33's feedback case does not carry over.
  - But an untrusted base still means up to ten seconds of reads at that address.
  - The library path checks `smp_pl_busy()`; the slot path does not.
- **Suggested fix.**
  - Send the bank with the slot (or the entry's pool offset), and have the DSP read that bank's page
    (`BANK_AREA + (bank − 1) × BANK_PAGE + 8 + 16 × slot`) through `entry_check`.
  - Add a runner case with a bank B slot: the preview step's cases use bank A's `REC_FIRST` and `PREVIEW_AT` only.
- **To ask the reporter** (the build session holds the thread):
  - Was the sample in bank B, C or D?
  - For the second half: while it hissed, did the hiss go on with the sequencer stopped and every track muted
    (something added to the mix), or only under notes (the voices)?
  - What did the CPU read-out show?
  - Did another page, another project or a power cycle clear it?
- **The sibling firmware:** only if it has this preview command with a slot index. Check whether its index can
  pass its bank's slots.

### F27. After a load or a machine change a slot's peak is learned from a block that renders nothing, so the next block ends up to 32,000 cycles past `LIMIT` (changes how notes play; a frame overrun is not shown). Measured

- **What the guard does.** A struck slot, or one ringing, is expected at its peak × 1.25, at least `PERC_IDLE_FLOOR`
  (12,000), once the peak is known (F3, F19). At a machine change the peak is 0 ("nothing known yet"), and FLOOR
  (60,000) stands in. The peak is learned as `MAX(peak − peak/1024, cost)` on each block the slot runs.
- **What the voices cost** (runner, heavy tracks, no added load; `first-note-peak-2026-12-14.txt`):
  - At block 0 (the machines set up, no note) each voice costs about 35,500 and the peaks stay 0.
  - **Block 1, the first note, struck on time:** each voice costs about 3,700 (TRX-CY 3,704, VO-6 3,786). Each peak
    is learned as 3,700.
  - **Block 2:** each voice is expected at 12,000 and costs 38,478. Five are admitted on 12,000 each, and our
    code ends 32,281 cycles past `LIMIT` (load 0.881).
  - **Block 3:** the sixth, VO-6 (peak 2,844), is admitted on 12,000 and costs 38,467: 16,691 past `LIMIT`.
  - With the samples' reserve, the overshoot goes into the samples' time: at block 49 of the release scene, two
    TRX-CY on a 3,700 peak end 95,876 past `LIMIT_PERC`, and one sample voice is left out on its strike block
    (sample notes are not owed, so that note is lost).
- **The same at heavier stock loads:**

  | added load (cycles) | block 2: past `LIMIT` | load | worst later block past `LIMIT` |
  |---|---|---|---|
  | 0 | +32,281 | 0.881 | +16,691 (block 3), +14,985 (block 9, F20's eased peak) |
  | 60,000 | +16,175 | 0.856 | +7,874 (block 3) |
  | 90,000 | +8,114 | 0.844 | +4,524 (block 11) |
  | 120,000 | (no voice ever fits: F1) | 0.773 | — |

  No overrun (load ≥ 1.0) in these scenes. The runner's stock time after our code is the model's, though, and
  the guard's cushion exists for the unit's. The reply's scenes for F25 reached 2,786 past `LIMIT` at most; these
  reach 32,281.
- **Why** (host model, `dnfw.perc.live.Harness`, the voice in run mode, instructions per block). The voice renders
  the Machinedrum engine in chunks at its own rate, below 48 kHz, so about one block in twelve renders no chunk and
  costs a tenth of the rest:
  - TRX-CY (machine 9) with no note: 11,764 at the set-up block, then 2,153 at blocks 1, 13 and 25, 2,509 between;
  - with a note at block 5: 20,121 at block 5, then about 17,900, and 2,153 at blocks 13 and 25;
  - with a note at block 1: 2,156 at block 1, sound from block 2.

  TRX-SD is the same, at 7,200. The block right after a voice's set-up is always a no-chunk block. A slot's peak
  is 0 at a machine change and is learned on the slot's next run, so it is learned from that block: 3,700 in the
  runner, where the ringing blocks cost 34,000 to 38,500. "Known" then comes from the one block in twelve that
  says nothing of the machine's cost. The guard's floor (12,000) is a third of the real cost.
  - Mid-note no-chunk blocks do no harm: the peak only falls by 1/1024 a block.
  - The admission test uses the real time so far, so each block's overshoot is bounded by about one heavy
    voice's shortfall (26,500 cycles, plus the code after PERC).
  - It happens on the second block a slot runs after a machine change: after a project or kit load, a machine
    change on a track, or a reload. It also happens wherever F20's ease has taken a peak down.
  - Cheap machines are safe: TRX-BD's worst block, 7,759, is under the floor. The machines over 12,000 a block are
    exposed (most of the cost table's upper half: VO-6, DPRO-DENS, TRX-CY, TRX-CP, EFM-CY and others).
  - A side note, not a finding: a note struck on a no-chunk block starts one block later (0.67 ms), one note in
    twelve.
- **Suggested fix**, either of:
  - At a machine change, start the peak at FLOOR, not 0. `MAX(peak − peak/1024, cost)` then cannot drop it to a
    no-chunk block's cost, and it falls to the machine's real level at 1/1024 a block (about half a second).
  - Better, per the plan's fixed budget: each machine's measured worst block from the cost table as the floor of
    its peak. Then neither a no-chunk block nor F20's ease can take a slot's expectation below what that
    machine is known to cost.
  - A gate scene: the first chord after a load with heavy machines, and our code's end against `LIMIT` on its second
    block.
- **The sibling firmware:** applies if it took v0.99's peak (F3, F19; the build session's guard-lessons handoff of
  2026-12-13).
- **Is this the code or the harness?** The code. The costs are the assembled voices' own on the runner's clock,
  and the host model of the same program shows the same one-in-twelve block. Not checked: the Monomachine
  machines' chunk schedule (VO-6 showed the same cheap block in the runner).

### Where the findings stand

Closed: F14 to F19, F21, F22 and F24 (checked above). F20 and F23 are notes. F25 is declined (new evidence under
F27). F4 waits for unit readings. New and undecided: F26 and F27 (two; the limit is eight).

## Pass 9, 2026-12-14 evening (the owner's crossing handoff; F6 corrected by a longer run)

Triggered by the owner in the auditor's own chat. The ask: carry proven fixes between this firmware and its
sibling, both ways. Checking the first candidate (the sibling's output sanitizer, for F6's stuck P-I voice)
showed that **F6's headline claim was wrong**, so that comes first. Run on this branch's DSP program in the
SHARC runner; rows in `docs/qa/data/runaway-decay-2026-12-14.txt`.

### F6 corrected: the P-I voice is not stuck. It decays, at about 16 blocks for each halving

**What I claimed on 2026-12-11:** PI-HH with its delay lines set to 1e6 "never recovers; only a machine change
or a reboot clears it". That run was 40 blocks (27 ms). It was too short to say "never", and I said it.

**What longer runs show** (220 blocks, 340 for 1e4; the same scene, the value changed):

| value written | back to the clean run from block | blocks after the write |
|---|---|---|
| 1 | 117 | 111 |
| 8 | 118 | 112 |
| 64 | 164 | 158 |
| 10,000 | 283 | 277 |
| 1,000,000 | not within 220 blocks | (by the trend, about block 390) |

"Back" means ten blocks in a row within 0.02 of the clean run's peak; at 1 and 8 the note's own tail hides
anything shorter. From 8 to 64 the recovery takes 46 blocks longer, from 64 to 10,000 another 119: about 15
to 16 blocks (10 ms) for each doubling of the value. So the lines lose half their level about every 10 ms, a
million takes about a quarter of a second, and the largest finite float about 1.3 seconds. While it decays the
machine's own limiter holds the output at about 1.4, which is why 40 blocks looked like a latch.

**What this changes.**

- **Nothing finite stays in a P-I voice.** No reset on a note, a reload or a machine change is needed for it,
  and no range check on the delay lines. The build session's item "the stuck P-I delay-line state that only a
  machine change or reboot clears" can be closed as not real. The fault is mine.
- **F6 is withdrawn as a suspect for Q-D-17's "until a reboot".** A state that clears itself in a second does
  not survive a reload. F4 (stock's time before our code) is the one suspect left from this audit, and the
  guard readings from units are what bear on it.
- **What stands from F6:** the output guard resets a voice only on a non-finite sample, and a P-I voice whose
  knobs move while it retriggers sends up to +18 dBFS into the stock chain (2026-12-11's sweep, 30 runs, all
  recovered). That is a level question for the stock delay and reverb, not a stuck state.
- **Not measured:** the other P-I machines, VO-6 (it uses the same delay area), and a write into the machine's
  state words (`--where md`) or the track effects' filter words (`--where state`). The decay above is PI-HH's
  delay lines only. One long run each would settle them; the scene is one command.

### The sibling's sanitizer, read (for the crossing ask)

It tests the block each voice wrote: any sample not finite **or 64 and over** zeroes the block, starts the
voice afresh as on a machine change, and counts a wipe. Its reverb has the same test on its own output.

- It would not have caught F6's state even had that been real: the output sat at 1.4.
- Here a sample over 8 is clamped and the voice goes on. With the decay measured above that is safe: the
  state behind it clears itself. So I see no reason to bring the sibling's rule across for the P-I machines.
- Where it would earn its place here is any recursive state that does **not** decay. The plate's tank
  (loop gain under 0.97, so it does) and the track effects' filters (stable by construction, F5's reading) are
  the two I know of, and neither needs it.

### Crossing candidates found this pass

| from | to | what | why |
|---|---|---|---|
| the sibling | here | Its learned strike cost is taken **only on a strike block**, is tagged with the machine type and a hash of the knobs that move cost, and is held **between half the type's table value and the table value**. | That is F27's fix and the answer to the F3 proposal's weak point (a machine whose cost follows its knobs) in one rule. This firmware's peak is learned on any block, has no knob tag, and has no floor from the cost table. |
| here | the sibling | F21 and F24 (v1.02, v1.03): a voice left out on the block its note is struck never played the note; the fix keeps the note owed, with an age limit. | Any guard that leaves a struck voice out has the same hole. Whether the sibling's does is for its own auditor to check; the lesson is not in the 12-13 handoff. |
| here | the sibling | F27: a learned cost must not come from the first block after a voice's set-up. | Its strike-only learning looks immune by construction. One line to confirm. |
| here | the sibling | F6's correction above. | If the sibling built anything on "a P-I voice can stick", it should know. |

The 12-13 handoff to the sibling (v0.99's guard lessons) reads as enough to act on for what it covers. It
predates v1.01 to v1.03, so the three rows above are what it lacks.

### S1 and S2

Nothing has landed in either tree, so there is nothing to compare yet. I will compare when a branch exists.

## Pass 10, 2026-12-14, 22:47 (F28: a lost block leaves the whole output damaged until a power cycle; F26's and F27's fixes and the sample guard checked; F29, F30)

Runs: stock's own section 7 in the SHARC runner (`scripts/audit_page_slip.py`, new), `stab/smpguard` `fc8470ed` and
`stab/pirun` `15f143f9` in the runner (`scripts/audit_reserve.py` with the pass 8 patch), and the host model of the
sample program.

### F28. If the DSP ever falls a whole frame behind, stock's audio task can be left writing the page that is being played: every track is then badly distorted until a power cycle (changes how everything sounds). Stock's code run in the runner; that a unit falls that far behind today is NOT shown

**This is the first mechanism I have found that matches Q-D-28's second half** ("every track hissed and sounded 8-bit"):
it is on every track, stock ones too, it starts at one moment, and no reload, machine change or project change
clears it. It is in stock's code, not ours; stock never runs late enough to meet it. Ours can.

**How the output works** (read; `docs/link-research.md` 80 to 106 and 307 to 347 had most of it):

- The codec's DMA plays two pages of 32 frames in turn, by itself (descriptors `0x2c0878` and `0x2c0894` point at
  each other). At each page's end it posts one notification to the audio task (`0x1ca136` to `0xb88e41`).
- The task's loop (sw `0x1c9fe7`) takes a notification and runs the block **only if the count it took is exactly
  1** (`btgl R0, 0`; `JUMP IF NOT SZ` at `0x1c9ff1`).
- The page to write is `DM(0x268a38)`. It has one store, the last thing a block does (`0x1c9e5f`, a flip). The codec
  input and the two 16-slot pages to and from the ColdFire use the same word.

**What I add: the take removes one notification, not all of them** (`0xb89230` to `0xb89237`: count − 1, no test
of the "clear" argument). So with two waiting, the loop skips one block and runs the next one straight away,
but **the skipped block never flipped the page word, while the DMA did move on one page.** From then on every block
writes the page the DMA is playing, and nothing in the image puts it back.

**Run, stock's code from `0x1c9fe7` to the handler's return** (`docs/qa/data/page-slip-2026-12-14.txt`):

| the task is late by | blocks skipped | afterwards, at normal load |
|---|---|---|
| one block of 1.5 frames | 0 | right |
| one block of 2.2 frames | 1 | **each block writes the page being played, and it stays so** |
| one block of 3.2 frames | 2 | right (two slips cancel) |
| 8 blocks in a row of 1.10 frames | 0 | right |
| 12 blocks in a row of 1.10 frames (9 ms) | 1 | **slipped** |
| 25 blocks in a row of 1.10 frames | 2 | right |

So it takes a full frame of lateness, in one block or added up over several. An overload that ends after an odd
number of lost blocks leaves the unit damaged; an even number leaves it clean. That is a coin toss, which would look
like a fault that comes and goes for no reason, and that another overload can cure.

**What it sounds like** (a model of the two pages, not a recording): each page starts with audio from two blocks
earlier and changes to the new block where the block's write lands. A 220 Hz tone carries distortion between 6 dB
below and 1 dB above the tone itself; a 55 Hz tone, 13 to 18 dB below. Silence stays silent. A kit that is
harsh and hissing but still recognisable, on every track, is what the two reports describe.

**What I do not know.**

- **Whether a unit ever falls a frame behind on v0.99 or later.** In the runner's clock no scene of ours passes
  0.97 of a frame. But the runner has no memory stalls (F4), and it does not time a preview or a load.
- What the preview would add: the loader's packets, `VERIFY`'s 1,024 words a block and the preview mixer all run
  outside the guard's test, beside a kit near its limit. That is a route, not a finding.
- Q-D-17: the first reporter's account (heavy pattern, then distortion that a reload does not clear and a reboot
  does) fits. His later one (a reboot does not clear it) does not; that case is something else.

**Two checks that need no new firmware** (`scripts/audit_slip_check.py`, host only, self-test passes):

1. **A recording of the fault.** The splices come exactly 1,500 times a second. `audit_slip_check.py wav FILE` looks
   for that line. On modelled audio it reads 37 to 106 dB when slipped and at most 17 dB when clean, at 48 and
   44.1 kHz. The recording should be one held plain note, everything else muted.
2. **A unit on USB, v0.97 or later.** `audit_slip_check.py lost 60` reads the guard words' window 4, which holds one
   block's start time and the count of blocks run, and counts the frames that had no block. Any number above 0 under
   load proves the lateness; an odd number should come with the distortion. (Run it from a tree that has v0.97's
   `tools/dn2diag.py`.)

**Suggested fix, small, whatever the checks say.** A skipped block should flip the page word too:

- Point the conditional jump at sw `0x1c9ff1` (6 bytes, `07 30 00 00 00 0a`, form 8a, relative) at a few
  instructions of ours: flip bit 0 of `DM(0x268a38)`, add 1 to a counter word, `JUMP 0x1c9fe7`. They run in the
  task, between calls, so R0 to R2 are free. No build of ours touches that jump; the driver's two patched sites
  (`0x1c9fb9`, `0x1c9fd2`) are a few words before it.
- With the flip, the same run ends right in all eight scenes (second half of the rows file). A lost block is then
  one repeated page, a click, instead of damage until power-off.
- Put the counter in one of the guard's windows, so a tester's read-out shows lost blocks at once.
- A gate step: `audit_page_slip.py`'s scenes on the build's section 7, with stock's loop as the control (it must
  slip).

A skipped block also loses that frame's triggers (the block reads only the newest frame from the ColdFire), so a
note struck in it never sounds. The counter would show that too.

**The sibling firmware:** yes. It is stock's loop, under both.

### Checked: F26, the preview's own bank (`9940a4e0`, v1.04). Passes, read and its test run

- The bank is the slot's top bits (0 to 3), its page is found as a voice finds it, banks B to D must show their
  magic, and the entry goes through `entry_check` before the mixer sees it. `pvpos` and `pvstep` hold scratch values
  for a moment; the mixer runs later in the same task, after both are set.
- Every sender was checked: the browser and the slice editor send global slots, TRIM sends 0 to 126, the +Drive
  path its own word. None sends a FLEX buffer's slot (128 and up), which now would read as bank B.
- Left as it was: the check accepts a float32 entry, and the mixer reads every entry as int16. The ColdFire refuses
  float32 in the browser (`rec.c` 1479) but not in TRIM or the slice editor. At worst that is noise at a quarter of
  full level, never a NaN.

### Checked: the sample voices' output guard (`614e81c5`, v1.05). Passes; it closes more than its commit says

**The question: does NaN in float32 sample data never reach the output? Not for STRETCH.** The reply's reading is
right for every sample machine but one. I fed each of them quiet int16 audio read as float32 (what a wrong format
word gives; 985 of 24,000 words are not finite, because any upper half from −128 to −1 is a NaN's bits). Host
model, 12 blocks, the guard taken out (`docs/qa/data/wrong-format-readers-2026-12-14.txt`):

| machine | samples not finite | highest finite sample |
|---|---|---|
| ONESHOT, WERP, REPITCH, GRID, SLICE, FLEX | 0 | about 176,000 |
| **STRETCH** | **44 of 384** | **3 × 10³⁸** |

- **Why.** Six of the seven read through `tick`, which ends in a `TRUNC` to 16 bits: the manual gives all ones for a
  NaN whatever the mode (PRM pages 20-11 to 20-14, as the sibling toolkit quotes them; I could not open those pages
  myself), so a NaN becomes −1/32,768. STRETCH's reader (`read2`) has no such step. It multiplies the raw words by the
  gains and writes them out.
- **So v1.04 and every earlier build can put a NaN into stock's delay and reverb from a STRETCH track** whose slot
  has the wrong format word, and a NaN there stays until a power cycle. That gives silence or noise on everything,
  the signature v0.33's guard was made for. With v1.05 the same run is clean: one wipe, the voice ended.
- The 176,000 depends on `MODE1.ALUSAT`. With it clear, `TRUNC` gives all ones on overflow and those samples come
  out as silence; values up to 65,536 before the gain pass either way. The guard holds them to ±8 in both cases.
- The guard itself, read against PERC's: the same clamp, the same exponent test, the block zeroed, `on` cleared by the
  same words `stop()` uses. The readers' other state needs no wipe: a note clears the decimator.
- Two small notes. A WERP voice that is wiped starts again at its next segment (`walive` is not cleared); it is
  wiped again, so nothing gets out, but the wipe count climbs. And `dn2diag.py diag` will say "not its delay lines
  (its own state, its input or the effects)" for a sample voice: a line for `0x4000` would name it.
- The model disagrees with the core here: its `trunc` gives 0 for a NaN or an infinity, the core all ones. It
  changes nothing above, but it is the kind of gap v0.34 closed for MIN and MAX.

### Checked: F27's seed (`257282e8`, for v1.06). It fixes the block it was made for and costs cheap kits; the table floor does better on every scene

You asked to hear if the FLOOR seed leaves a case that the table floor would catch. It does, three ways. All in the
runner, 40 blocks, rows in `docs/qa/data/reserve-after-change-2026-12-14.txt`. "Table floor" is each machine's worst block
(`COST-TABLE-worst-block.md`, the "heaviest" column) as the start and the floor of its slot's peak, applied from
outside the program by `scripts/audit_table_floor.py`; no DSP code was written for it.

| scene | | v1.05 (starts at 0) | v1.06 (starts at FLOOR) | table floor |
|---|---|---|---|---|
| heavy kit, samples quiet | blocks past `LIMIT` | 9 | 4 | **0** |
| | worst, cycles past | 32,281 | 12,854 | **none** |
| | voice-blocks left out | 176 | 173 | 182 |
| cheap kit, sample chord every 8 blocks | voice-blocks left out | 25 | **35** | 25 |
| | notes a block or more late, of 30 | 14 | **24** | 13 |

1. **The overshoot is still there later in the run.** Block 2 is fixed, but each left-out block eases the peak by a
   quarter (F20), so by blocks 29 and 33 a heavy voice is expected at far less than it costs: 11,367 and 12,854
   past `LIMIT`. The reply's 6,226 was the worst of the first 16 blocks.
2. **A cheap kit pays for the seed.** TRX-BD costs 7,000 and is expected at 75,000 until the peak has come down. Beside
   a sample chord that does not fit, so the second chord after a load leaves out all six voices (v1.05: two) and
   three of them again on the next block. The notes are owed, so they play, one or two blocks late. It lasts for
   about four chords after each load or machine change.
3. F29, below.

**So: the table floor first, as you offered.** One thing to keep from today's code: do not learn from the block that
resets the voice (about 35,500 for any machine). When I let the rule learn from it, the cheap kit went back to 31.

**Pass 8's open item, the Monomachine machines' chunks: closed.** All eight follow the same schedule as the
Machinedrum's (`scripts/audit_chunk_schedule.py`, host model, 42 machines): the first block after the set-up renders
no chunk, then about one block in twelve, at the same blocks for every machine. Two low blocks in a row come
only from TRX-CB and TRX-S2, whose notes start cheap. So "wait for the second block" would be enough to learn a
cost for the other 40, but those two need the table.

### F29. A PERC or Monomachine track whose machine changes while six or more samples ring never plays until they stop (changes how notes play: notes lost). Measured, v1.05 and v1.06

- **The scene** (`scripts/audit_locked_out.py`): N ONESHOT voices struck once and left ringing, four PERC tracks struck
  every 8 blocks, their machine changed from TRX-BD to TRX-SD at block 12. Blocks each PERC track ran of the 32 after
  the change (`docs/qa/data/locked-out-2026-12-14.txt`):

  | samples ringing | v1.05 | v1.06 | table floor |
  |---|---|---|---|
  | 4 | 32, 32, 32, 32 | 31, 31, 30, 30 | 32, 32, 32, 32 |
  | 6 | **0, 0, 0, 0** | **0, 0, 0, 0** | 32, 31, 15, 28 |
  | 8 | **0, 0, 0, 0** | **0, 0, 0, 0** | 4, 4, 11, 15 |

  The frame is at 0.70 (six samples) and 0.75 (eight) while this happens: 165,000 to 200,000 cycles idle, and a
  TRX-SD voice costs about 14,000.
- **Why.** A slot whose key is not the machine's is expected at FLOOR, 60,000. The samples' share leaves `LIMIT_PERC` at
  71,000 to 76,000 with six ringing, and we enter at 17,800: 60,000 never fits. The key is written only by a block
  the voice **runs**, and the ease after a left-out block works on the old machine's peak, which the test does not
  read while the keys differ. So nothing ever changes, and every note is dropped when its 8 owed blocks are up.
- **Where it would be met.** A pattern or kit change that gives a track another PERC or Monomachine machine under held
  loops or long samples. PERC's TYPE locked per step is the same thing on every step. On a unit, where the limit
  worked out at about 164,000 against the model's 197,000, five samples may be enough.
- **Not new in v1.05.** Any build with v0.91's `FLOOR` behaves so; v0.99 left "another machine" at FLOOR on purpose
  (my F3 proposal kept it there; I did not see this case).
- **Suggested fix.** The table floor covers it: the expectation comes from the machine, so it needs no first run. If
  the table waits, write the key and the seed on the left-out path too, so the ease can bring the expectation
  down: the voice would start after three or four blocks, inside `OWED_LIFE`.
- A gate scene: `audit_locked_out.py --samples 6`; a PERC track must run within 8 blocks of the change.
- **The sibling firmware:** yes if a voice with no known cost is expected at a fixed figure that only a run can replace.

### F30. When a block runs late the guard gives our voices more time, not less, so one long block makes two or three more (changes how notes play; it lowers the bar for F28). Measured

- **What the code does.** `guard.entry` takes the frame's length as `MARK0` less the last `MARK0`, anything from 300,000 to
  3,000,000 cycles (`PERIOD_MIN`, `PERIOD_MAX`), and works `LIMIT` out from it. `MARK0` is stamped when a block
  **starts**. While the DSP keeps up, that is one frame after the last. When a block overruns, the next one starts as
  it ends, so the difference is the long block's own length. A block of 1.5 frames tells the guard that frames are
  now 1.5 times as long, and `LIMIT` goes up, in the one moment it should go down.
- **Measured** (`scripts/audit_late_guard.py`: the runner's clock with real start times, sixteen TRX-CY voices struck
  every 4 blocks, so the guard is always leaving some out; one block made long once;
  `docs/qa/data/late-guard-2026-12-14.txt`):

  | block | as built: late by, takes, `LIMIT` | frame length held at the true one |
  |---|---|---|
  | the long one | 0, **1.50**, 198,315 | 0, 1.50, 198,315 |
  | next | 0.50, **1.26**, **490,074** | 0.50, 0.88, 198,408 |
  | next | 0.76, **1.04**, 350,411 | 0.38, 0.83, 198,501 |
  | next | 0.80, 0.87, 219,885 | 0.20, 0.88, 198,594 |
  | on time again after | 7 blocks | 5 blocks |

  | one block of | as built | true frame length |
  |---|---|---|
  | 1.2 frames | no harm | no harm |
  | 1.5 | 2 more blocks over a frame, late by 0.80 at worst | none, late by 0.50 |
  | 1.6, 1.7, 1.9 | **a frame lost: F28's slip** | none lost |

  So with a full kit, a single block of 1.6 frames is enough for F28's lasting damage. Without this it takes 2.0.
- **A unit has to overrun first**, and I have not shown that one does (F28). This is what happens next if it does.
- **Suggested fix, two constants.** The frame's length does not vary: 1 GHz over 1,500. With `PERIOD_MIN` at 600,000 and
  `PERIOD_MAX` at 733,000, a stretched reading is not taken and the last good `LIMIT` stands (the code's own `gkeep`
  path). Better still, take the lateness off: a block that starts late has that much less time before its page is
  due. A gate step: a long block injected in `step_guard`, `LIMIT` on the next block not above the one before.
- Worth knowing for `guard 60` read-outs: a `PERIOD` far from 666,667 in a reading means that frame was late. It is
  the sign to look for, and it is in window 0 already.
- **The sibling firmware:** yes if its guard measures the frame the same way.

### F6, the cases pass 9 left open: closed. No machine stays stuck from anything a player can do

Pass 9 measured PI-HH's delay lines only. The rest, in the runner and then in the host model
(`scripts/audit_voice_recovery.py`, 100 blocks a second, so a run can last seconds; `docs/qa/data/voice-recovery-2026-12-15.txt`).
Notes are 100 ms apart.

| | PI-HH | PI-RS | VO-6 |
|---|---|---|---|
| delay lines at 10,000 | right from note 3 | note 2 | note 4 (its first notes 31, 16 and 3 dB low) |
| the track effects' 31 words at 1,000,000 | no change at all | no change | no change |
| the machine's 96 state words at 64 | 6 dB low for all 16 notes | right from note 4 | **silent for all 16 notes** |
| struck every block for 48 blocks, random knobs (4 seeds) | right from note 1 | note 1 | note 3, 29 and 14 dB low before |

- The last row is the one that matters: nothing is poked there. The same storm on eight P-I machines besides PI-HH
  and on all eight Monomachine machines leaves every one right by the third note.
- The third row needs something to overwrite a voice's state, which nothing is known to do. Two voices would not get
  over it by themselves. In VO-6 it is the word `pi`, the whole samples left to the next pulse: an integer that no note
  resets, so a wild value is a wait of hours. Holding it to the longest period on a note would close it, if you
  are ever in that file; it is not worth a release.
- VO-6's low notes after a storm are its own level follower, which the Monomachine has too (`vo6.py`). A note after a
  loud consonant (CONS 127) is 15 dB down, the next 3 dB. Worth knowing when a tester says VO-6 "loses notes".

### Where the findings stand

Closed: F6 (all cases), F14 to F19, F21, F22, F24, F26. F20 and F23 are notes. F25 is declined. F4 waits for unit readings.
**Waiting for a decision: F27 (the seed or the table floor), F28, F29, F30** (four; the limit is eight).

## Pass 11, 2026-12-15, 16:47 (v1.06's table floor checked: F31, a machine whose worst block does not fit is locked out for good)

Runs: `stab/tablefloor` `59642e30` (v1.06, in its full gate while this was measured) and `main` `ac2dc55d` (v1.05) in the SHARC
runner, on `audit_reserve.py`'s clock. New script: `scripts/audit_guard_scenes.py`. Rows: `docs/qa/data/guard-scenes-2026-12-15.txt`.

### F31. v1.06's table floor has no way down: beside six ringing samples a DPRO-DENS, VO-6 or TRX-CY track never plays, where v1.05 played it (changes how notes play: notes lost; a regression in the release now gating). Measured

**The scene**: COUNT tracks of one machine at its default knobs, a note every 8 blocks, beside N ONESHOT voices struck once and
left ringing. Blocks each track ran of the last 26, out of 34 (the frame is at 0.70 to 0.79 throughout):

| ours | samples ringing | v1.05 | v1.06 |
|---|---|---|---|
| one DPRO-DENS | 5 | 26 | 26 |
| one DPRO-DENS | 6 | **26** | **0** |
| one VO-6 | 6 | 17 | **0** |
| one TRX-CY | 6 | 16 | **0** |
| four DPRO-DENS | 4 | 26, 26, 26, 26 | 25, 26, 11, 22 |
| four DPRO-DENS | 6 | 22, 18, 9, 21 | **0, 0, 0, 0** |
| TRX-BD, TRX-SD, two DPRO-DENS | 6 | 25, 24, 9, 22 | 26, 26, **0, 0** |

- **Why.** `same()` expects a voice at `max(worst, PEAKS[t])` x 1.25, on every block, struck or not. The ease on a left-out
  block brings `PEAKS` and `COST` down, as before, but nothing brings `worst` down. So a slot that has less than worst x 1.25
  left is refused on every block for as long as the samples ring, whatever the voice really costs. In the first row the
  words read `cost 4, peak 5` by block 33, and the voice is still expected at 49,150.
- **DPRO-DENS is the worst case**: its table figure (39,320) is with every knob at its top; at its defaults it costs
  11,706. It is refused for 49,150 cycles it would never use, with 65,000 cycles between our end and `LIMIT`.
- **This is the sibling firmware's lock-up** (a light note refused for good because the figure belongs to something
  heavier) and F29 again, for the same machine instead of a changed one. Your handoff asked me to call it a finding if
  any note stays refused past 8 blocks. It does.
- **`lockout` does not see it**: its machine is TRX-SD, whose worst x 1.25 is 16,137.
- **On a unit it should be met sooner**: the room left here is 49,000 cycles at six samples in the model, whose
  `LIMIT` is 197,000 to 200,000. A unit's was worked out at about 164,000, so four or five samples may be enough.
- The figure counts the margin twice, too: the table already holds the heaviest block of the heaviest setting, then
  x 1.25 goes on top (49,067 for TRX-CY, 51,127 for VO-6).

**The sibling's exact scene** (`heavy-light`: one DPRO-DENS track, every knob at its top for the first note, then notes at its
defaults, no samples, stock's time set so that the light note fits and worst x 1.25 does not):

| our code starts at | v1.05: notes that played, of 7 | v1.06 | trial B (below) |
|---|---|---|---|
| 0.22 of the frame | 7 | **2** (nothing until block 44; it came back only because `LIMIT` creeps up) | 7 |
| 0.24 of the frame | 7 | **0** | 5 (the first two are lost while the heavy note's record eases) |

**Suggested fix: the floor should be the slot's own record, with the table only as the first guess.** I made two
trials as real DSP code in scratch trees (`perc.asm` regenerated and assembled for the runner only; no image was built):

- **A**: take `worst` out of `same()`. A changed machine's peak still starts at the table's figure, as `around` does today.
- **B**: A, and one more word a slot, `RECS[t]`: the most the slot has cost with this machine, falling by 1/64 a block, 0 when
  the machine changes. A voice is never expected under it. 62 bytes; `docs/qa/data/guard-trial-B-own-record.patch`. (I put
  it at `MNM_SCRATCH` + 0x3340 for the trial; nothing on the stab branches names that range, but it is not in the footprint.)

| scene | v1.05 | v1.06 | A | B |
|---|---|---|---|---|
| one DPRO-DENS, VO-6, TRX-CY beside six samples: blocks of 26 | 26, 17, 16 | 0, 0, 0 | 26, 17, 16 | 26, 17, 16 |
| four DPRO-DENS beside four samples | 26 each | 25, 26, 11, 22 | 26 each | 26 each |
| heavy kit, quiet samples, 40 blocks: blocks past `LIMIT`, the worst | 9, 32,281 | 0 | 9, 16,913 | **2, 22,034** |
| the same: voice-blocks left out | 176 | 183 | 178 | 173 |
| cheap kit, sample chord: left out / late notes of 30 | 25 / 14 | 25 / 13 | 25 / 13 | 25 / 13 |

B keeps what v1.06 was for and has no lock-out. It can still lose the first notes after a much heavier one on the same slot (the
table above); easing the record faster on a block left out, 1/16 instead of 1/64, would shorten that. I did not try it. Its two blocks past `LIMIT` are blocks 4 and 9 after a load, before the
record is known; they stay inside the eighth of a frame `LIMIT` keeps free. The v1.05 row for the heavy kit is pass 10's.

The runner's `guard` and `reserve` steps pass on B and on F. `lockout`'s own check passes on B too, but **its control no longer fails**: it
works by setting the whole table to `FLOOR`, and with B the table is only a first guess. It would need another control, v1.06's `same()` for one.

**For the gate**: `lockout` should also run with a machine whose figure is heavy (VO-6 or TRX-CY, or DPRO-DENS at its
defaults, one track at six samples).

### F32. A machine change is charged to the wrong block: ringing voices are cut when TYPE changes, and the new machine's first note loses the block after its attack, or everything after it (changes how notes play; v1.05 and v1.06). Measured

**What the voice does**: it keeps playing its old machine until a **note** comes (`md/voice.py`: `want` is written on a note,
`change_if_new` runs when one waits). **What the guard does**: its key is the frame's TYPE, so it sees the change at once. In a
pattern or kit change the two are some blocks apart, nearly always. Three things follow.

1. **At the change, a voice that is still ringing is expected at worst x 1.25 + 36,000, for a reset that does not happen.**
   Four TRX-BD tracks ringing beside six samples (7,000 cycles each, all running), the machine set to TRX-SD at block 12
   with no note: they are left out for 1, 2, 3 and 3 blocks. The last two reach three strikes and are stolen, so the old
   drums' tails stop dead.
2. **At the note, the reset does happen and nobody expects it.** By then the key has been learned, so `same()` answers.
   Four PI-BD tracks to TRX-CY beside four samples, the note at block 17:

   | | expected | cost |
   |---|---|---|
   | TRX-CY's first note after PI-BD | 49,067 | **69,172** |
   | TRX-SD's first note after TRX-BD | 16,137 | 14,143 |

   **My own figure was wrong here**: "about 35,500 for any machine" (pass 10) was a slot that had just become ours. Between
   two of our machines it is about 2,300, unless the machine it leaves keeps delay lines (the nine P-I machines and
   VO-6): then 2,048 DDR words are cleared, about 33,000. `RESET_COST` came from my figure.
3. **The reset is then learned, so the new note is shut out after one block.** The cost word and the peak both read 69,172;
   the next block expects 103,758. The first track is left out at blocks 18, 19 and 20, and the third strike steals it: its TRX-CY
   note is one block long (0.67 ms, a click), at a load of 0.75. Two of the four tracks end so, the other two lose one block.
   v1.05 does the same in this scene. **One track alone does it too**: one PI-BD track to TRX-CY beside four samples, nothing else
   playing, loses the block after the attack at a load of 0.64.

**And v1.06's way in for a changed machine (F29's fix) makes the samples pay.** TRX-BD to VO-6 beside eight ringing samples, the
note at block 17: each VO-6 comes in on an eased figure (20,000 expected, 40,494 spent), one a block for four blocks, and two
ONESHOT voices are left out on all four. Two blocks left out end a sample voice (F33), so **two of the eight ringing samples stop for
good**, and the VO-6 tracks then never play (F31). On v1.05 the samples are untouched in this scene (the tracks never play there
either, F29). You asked for a scene where that block does not stay inside `LIMIT`: it does, because the samples behind it give way.

**Suggested fix (trial D**, on top of B; 416 bytes more as written; `docs/qa/data/guard-trial-D-change-at-the-note.patch`**):**

- A block that strikes no note, in a voice that is started, keeps the key the slot already has. The change is then charged on
  the note's block, where the reset happens. A slot that stops being ours clears its key, so coming back costs the reset.
- The change costs `RESET_COST` only when the machine left behind keeps delay lines (a flag in the table's word) or is
  unknown; else 4,000.
- The change block's cost does not stay in the cost word either (half the machine's worst block goes there).

| scene (runner, 44 blocks) | v1.05 | v1.06 | D |
|---|---|---|---|
| TRX-BD to TRX-SD, six samples: blocks the ringing TRX-BDs lose at the change | never run again (F29) | 1, 2, 3, 3 | **0** |
| one PI-BD track to TRX-CY, four samples: blocks lost right after the first attack | 1 | 1 | **0** |
| the same beside six samples: blocks run of 24 after the change | 0 | 1 | **15** |
| four PI-BD tracks to TRX-CY, four samples: tracks whose first note is stolen after one block | 2 | 2 | 2 |
| heavy kit, quiet samples: blocks past `LIMIT` | 9 | 0 | 2 |
| cheap kit, sample chord: left out / late notes | 25 / 14 | 25 / 13 | **20 / 8** |
| one DPRO-DENS beside six samples: blocks of 26 | 26 | 0 | 26 |

D does not settle the fourth row: four machines leaving P-I ones at once cost 69,000 each, one a block, and the tracks behind them
collect three strikes while they wait. What would: clear the old machine's delay lines somewhere else than in the note's block
(a resting voice could do 128 words a block), or do not count strikes in the block a note was struck in and the few after it.

With no samples ringing, v1.05 and v1.06 both play these changes with one or two blocks lost.

**The sibling firmware**: yes if its guard's key is the frame's machine and its voice changes on the note.

### F33. A held sample is ended for good by two bad blocks, however far apart, and v1.07's fast reader makes looped samples meet them together (changes how notes play: a loop stops). Measured

Three things that were each reasonable alone:

1. **A sample voice's strike is never forgiven.** `STRUCK`'s bit is set the first time the voice is left out and cleared only by
   its next note. The second time, whenever that is, `stop()` ends the voice. For a held loop the next note may be minutes away.
   PERC's strikes are forgiven after 64 blocks run (v0.91).
2. **A ringing sample voice needs 30,000 cycles to spare, not what it costs.** `around` is called for the samples with
   `floor=SMP_FLOOR` on every block; the idle floor PERC has is not passed.
3. **v1.07's fast reader leaves the block where the loop wraps to the old one**, which costs twice as much (about 10,000 and
   21,000 cycles a voice here). The reserve is the last block's cost x 1.25, so it is far short on exactly that block, and
   loops of the same length wrap together.

**The scene** (`loops`: N ONESHOT voices looping the same short region at the sample's own pitch, beside four tracks struck every 8
blocks; a loop is 18 blocks here so that three wraps fit in 60; a one-bar loop meets the same thing once a bar):

| loops stopped for good after two wraps | v1.05 (released) | v1.06 | v1.07 (`53898a6a`) | trial E |
|---|---|---|---|---|
| eight loops, four TRX-CH | 2 of 8 | 1 of 8 | **3 of 8** | 0 |
| six loops, four EFM-SD | 1 of 6 | 0 of 6 | **2 of 6** | 0 |

On v1.05 the first of the eight goes at block 9, with no wrap at all: two full blocks in a row are enough. On v1.07 all the losses
are at the wraps (blocks 18 and 36). "Stopped for good" is read from the reserve, which falls by the voice's share and stays down.

The load is 0.76 to 0.81 throughout. v1.07 is better than v1.06 everywhere else (the fast reader leaves PERC about twice the time beside
eight samples); it is this one block that bites.

With a loop of 75 blocks (50 ms, nearer a real one; 170 blocks run): v1.07 leaves out four of eight at the first wrap, two at the
second, and those two stop for good.

**Suggested fix, trial F** (64 bytes, made on v1.07; it is the first two files of `docs/qa/data/guard-trial-G-sample-strikes-and-verify.patch`,
which adds F34's constant):

- Forgive the strikes: `STRUCK` = 0 every 64 blocks in `perc_limit`.
- Pass `trig` and `idle_floor` for the samples, so a ringing voice is expected at its own cost x 1.5, at least 12,000.

| | v1.07 | trial F |
|---|---|---|
| eight loops of 75 blocks, two wraps: ended for good | 2 | **0** (three, then one, lose a single block) |
| eight loops of 18 blocks, two wraps | 3 | 2 (the wraps fall inside one window of 64 blocks, as no real loop's would) |
| F34's verify, eight samples, then six | 1 and 4 ended | **0 and 0** (but see F34: not with a packet on the same blocks) |
| our end past `LIMIT`, the worst of all these runs | never | 4,256 (the eighth of a frame after it is 83,333) |

A voice still loses one block at some wraps, at the loop's first beat, and the block **after** a common wrap leaves out all four PERC
tracks (the reserve then holds the doubled costs). Both go if the fast reader runs the wrap itself: the positions before
the window's edge as now, the few whose taps cross it through `fetch`. Holding 18,000 cycles for every sample voice (trial E) also
stops the losses, but gives PERC's gain from the fast reader back.

A gate scene: `loops samples=8 count=4 after=TRX-CH len=100`, 170 blocks, the reserve not lower at the end than at block 40.

**The sibling firmware**: the first two apply if its sample voices share this guard call.

### F34. Loading or previewing a sample while the pattern plays ends most of the samples that are ringing (changes how notes play: held samples stop until their next note). Measured; in the released v1.05, and by reading in every build since v0.49

**The scene**: ringing ONESHOT voices beside TRX-CH tracks struck every 8 blocks, and the loader's own command, `CMD_VERIFY`, asked once at
block 12 for 20,000 words (20 blocks). It is what the ColdFire sends after every 64 KB it has put in the DSP's pool:
a sample loaded, and the +Drive browser's preview too (`link.c`, `K_FRAMES` and `K_PREVIEW`).

| v1.05 (released) | ringing before | still ringing after |
|---|---|---|
| eight samples, four TRX-CH | 7 | **1** |
| six samples, four TRX-CH | 6 | **1** |
| four samples, four TRX-CH | 4 | **1** |
| six samples, two TRX-CH | 6 | **4** |
| eight samples, one TRX-CH | 7 | **5** |
| eight samples, four TRX-CH, no verify (the control) | 7 | 7 |

| the same scenes | v1.07 | trial F |
|---|---|---|
| eight samples, four TRX-CH | one ended | none |
| six samples, four TRX-CH | four ended | none |

(Read from the reserve, about 21,000 cycles a voice on v1.05. One of the eight is gone before the verify: F33.)

- **Why.** `wr_smp` runs `verify_step`, the recorder and the link **between** PERC and the sample voices. A verify block adds up 1,024 words,
  which takes 29,700 cycles here, 4.5 % of a frame. PERC has by then used its share up to `LIMIT_PERC`, and the reserve knows
  nothing of the verify, so the samples at the end of the order do not fit. It lasts 16 blocks for each 64 KB, so the
  second strike comes at once and `stop()` ends the voice. The next ones follow block by block.
- **The packets before the verify do it too, more slowly.** A packet of pool words costs 15,000 to 16,700 cycles on the block it comes in
  (256 units unpacked and checked one by one), and a load sends one a block, about 132 for each 64 KB. With packets alone from
  block 12, 28 blocks of them, v1.05 ends one of six samples and two of four beside four TRX-CH, and one of six beside two. Trial F: none.
- The recorder adds under 1,000 cycles on the blocks after it is started (measured with no sound going in).
- The load stays under 0.82. Nothing overruns; it is only the order of the work and the strike rule.
- **What a player meets**: long or looped ONESHOT, GRID or SLICE voices cut out when a sample is loaded or previewed during
  playback, and come back at their next note. I have not matched a report to it. It may be part of what Q-D-28's reporters
  met around previews, not the whole: it ends voices, it does not damage the sound.
- **Suggested fix: trial G**, which is F33's trial F and one constant, `VERIFY_CHUNK` 1,024 to 256. **F alone is not enough**: the command that
  asks for a verify is itself sent as a packet for eight blocks, so the two costs fall on the same blocks at the start of each one.
  Packets and a verify together on every block from block 12, beside four TRX-CH:

  | reserve at block 11, 20, 38 | trial F | trial G |
  |---|---|---|
  | eight samples | 132,913, 73,149, 24,000 (two voices left) | 132,913, 132,910, **133,171 (all eight)** |
  | six samples | 99,688, 57,227, 24,000 (two left) | 99,688, 99,684, **99,960 (all six)** |

  A 64 KB chunk is then checked in 43 ms instead of 11; the ColdFire waits a second for it.
- Worth doing after that: `verify_step`'s inner loop keeps its place and both sums in memory, about 29 cycles a word (in registers I make
  it about 15, an estimate), and `tdm_rx` takes about 45 instructions a unit to unpack.
- A gate scene: `steady after=TRX-CH samples=6 link=1 verify=20000`, the reserve the same before and after.
- **The sibling firmware**: yes if its loader's check runs between the two voice loops and a sample voice ends at its second strike.

### Checked: v1.07's fast rest (`7112444f`) and fast PCM reader (`60335bab`, `a5b9b1db`). Both pass review but for the wrap (F33)

- **The fast rest.** Its conditions are the ones under which the full path writes zeros and changes nothing: resting, no note
  (an owed one counts), started, AM off, the six effect states under 2^-100. A state that is not finite has the top
  exponent, so it takes the full path and the output guard sees it. One small loss: a filter switched off while it rings
  freezes its two states above the limit, and that slot never rests fast again until a note moves them. Cost only.
- **The fast reader.** The window test is exact: the last tick's six taps end at the window's last frame, and the position after the
  block is still inside. Rates and steps are powers of two, so 64 additions and one give the same position. `I0` and `I3` are read with
  fixed offsets, as the note says they must be. I did not run its gate steps; the build session did.
- **Its new home**, L2 `0x200b0000` to `0x200b8000`: no data span of ours is in it, by the list of spans. Whether stock uses
  it I take from the stereo test builds that ran there.
- The reader's scratch (`0x2e0200` to `0x2e03c4`) is in `docs/memmap-footprint.json`. It lies where the old random table was
  (`W2_RND_DM`), which no span loads and no machine reads any more.

### Checked: F28's and F30's fixes as released in v1.05 (`2514a0c2`, `ee4462ea`). Pass, read

- `page_slip.asm` does what was asked, with R8 only, and the site is checked against stock's bytes before it is written. The gate
  part runs my eight scenes on stock's loop and on the build's. One corner: the flip also runs if the take ever returned 0
  instead of 2 or more. As I read the loop it waits without a limit, so it should not; I did not run that case.
- The band is in, and `lateguard` (v1.06) holds it with the old band as its control.

### The worklog's line about the table floor

`notes/WORKLOG-2026-12-15.md` says the floor is "only on struck blocks". It is on every block: `struck_floor()` is called without a test since
v0.99, and v1.06 put the table in it. That is why a voice that is only ringing is shut out too (F31).

### Where the findings stand

Closed: F28 and F30 (released in v1.05). F27 and F29 are taken in v1.06; F31 says v1.06's way of doing it should change first.
**Waiting for a decision: F31, F32, F33, F34** (four; the limit is eight). F4 waits for unit readings.

In order of what a player meets: F34 and F33 (in the released build; trial G, 64 bytes and a constant, fixes all but the 12 ms loop), F31 (before v1.06 is published),
F32.

## Pass 12, 2026-12-15, 22:47 (Q-D-28 explained in full by the lost block: F35; v1.07 STEADY and v1.08 checked: F36 on)

Trees: `stab/steady` `800733f8` (v1.07 STEADY) and `stab/changeatnote` `6e4d0d4d` (v1.08 CHANGE), both queued for their gates; `be5f6f37` (v1.02), `ac2dc55d` (v1.05). SHARC runner on `audit_reserve.py`'s clock
unless it says otherwise. Rows: `docs/qa/data/loader-scenes-2026-12-16.txt`, `docs/qa/data/slip-link-2026-12-15.txt`. No image was built.

### F35. The lost block of F28 also cuts the sample link, for good: previews are silent, loaded samples are silent, and every track is harsh until a reboot. That is the whole of Q-D-28, both reports (explained; fixed in v1.05 by F28's patch). Measured in the model; that the two units met a lost block is not shown

**What was still open.** v1.05 contains the damage, but `TAKEN-2026-12-15` keeps Q-D-28 open for its trigger: "a silent +Drive preview and a
sample that then loads silent, is not reproduced". Both reports begin with that silence, so it looked like the cause.

**It is not the cause. It is the same fault.** Our fast link goes by stock's page word too: `TDM_PAGE` is `0x268a38`
(`src/dnfw/sampler/machines.py:331`), the word a skipped block fails to flip. `tdm_rx` reads the ColdFire's packet from the page it names and
`tdm_tx` writes ours to it. After a slip that is the page the DMA is filling and sending at that moment. A packet is one whole
page: its first row holds its sequence number, its last row the sum of all 256 units. A page read while it fills has the top of one
packet over the bottom of the one two frames older, and the sum never fits.

**Run** (`scripts/audit_slip_link.py`: the real `tdm_rx`, `verify_step`, recorder and `tdm_tx` against a model of the two pages, and `link.c`'s seven
tries; `docs/qa/data/slip-link-2026-12-15.txt`). One chunk of 20 packets, then VERIFY:

| page word | rows the DMA has passed when we read | packets taken / refused | the chunk |
|---|---|---|---|
| right | any | 28 / 0 | loaded, first try |
| slipped | 1, 4, 8, 16, 24, 31 of 32 | **0 / 168** | **never loads**; seven tries, then `fast_on` = 0 and the loader stops |
| slipped, USB audio playing to the unit (stock then leaves our slots as they are) | the same | 119 / 194 | never loads: only the last two packets of a burst get in, so the sums are wrong |
| slipped, then put right before the third try | 12 | | loads on the third |

Where in the frame we read does not matter. The link works on units, so the page we read in normal running is at rest for
the whole of our time in the frame; the other page is then the one being filled for all of it.

**Against the reports:**

| reported | from the slip |
|---|---|
| FUNC + YES on a ONESHOT track: no sound (v0.99) | `CMD_PREVIEW` is a packet: refused |
| the +Drive browser's preview: no sound (v1.02) | its first 128 KB never arrive; `pv_k` = -1 and the preview is dropped without a word |
| a sample loaded, and no sound from ONESHOT (v1.02) | its frames never arrive, so its entry is never sent: an empty slot |
| every track hissing, "8-bit", stock machines too | F28: each block is written into the page being played |
| a reboot clears it | nothing else puts the word back |

No bad sample, format or slot is needed for any of it. The recorder and the REC trigs stop too (their commands are packets), and the play
markers and the load read-out freeze or go blank if our code runs far enough into the frame.

**So, for the build session:**

- **I would stop looking for a silent preview in the coupled emulator** with a half-written entry. On v1.05 and later a lost block costs one packet, and the loader
  sends the chunk again. F26's fix (v1.04) covers the other way to a silent preview: a sample in bank B, C or D.
- What is still open is one thing: **what made those units lose a block.** v1.05's `SLIPS` counts them.
- **A tell for anyone on v1.04 or older who meets it, without a computer:** on a PERC or Monomachine page hold FUNC. If the load percentage does not
  appear (the tempo stays), the DSP's packets are not arriving. On v1.05 or later: `dn2diag.py guard 60`, and look at `SLIPS`.
- The output guard of v1.05 is right to keep, but by this reading it is not what ended Q-D-28. The flip is.

**The sibling firmware:** the same, if its sample link uses this page word.

### F36. Loading a sample while the pattern plays still ends ringing samples on v1.07 and v1.08, and the new gate part cannot see it (changes how notes play: held samples stop). Measured

**The gate part first.** `step_scenes` calls a sample "ended" when its cost word is 0 at the end (`scripts/sharc_waverider_m5.py`, `ended = ...`). A voice that
`stop()` has ended still goes through `voice()` on every block and costs about 1,600 cycles, so the word is never 0 and the list is always empty. The voice's `on` word tells:

| the gate's F34 scene (six samples, four TRX-CH, a packet and a verify on every block) | the gate's "ended" | really ended |
|---|---|---|
| v1.05 (its negative control) | none | **all six** |
| v1.07 STEADY | none | **voice 10** |
| v1.08 CHANGE | none | **voice 10** |

The part still failed v1.05, by its other limit (75 blocks left out, 30 allowed), so the control looked right. But two blocks are enough to end a voice, so 30 allows
fifteen. `docs/qa/data/gate-scenes-ended.patch` reads `on` (with `audit_guard_scenes.py` of this commit). **Run with it, the part fails on v1.08** at its F34 line only, which is the true answer (v1.07 ends the same voice in the same scene),
**and passes whole on trial T** (below).

**The loader's real sequence is no kinder.** The gate's scene puts a packet and a verify on every block, more than `link.c` does. `load=1` is what it does for each 64 KB: 133
packets, 6 periods, then the command's 8 packets and VERIFY for 64 blocks. From block 10, beside four TRX-CH struck every 8 blocks:

| samples ended | v1.07 STEADY | trial T (below) |
|---|---|---|
| six ringing | **2** (at blocks 17 and 45) | 0 |
| eight ringing | **2** | 0 |

**My part in it.** F34's "G ends none" was measured on trial G alone (v1.07's line before trial B). I advised B and G together and never ran them together. With B a TRX-CH is expected at its own cost
and not at the table's worst, so PERC fills the time the samples had been getting by accident. B is still right; the samples' share was never really theirs.

**Why it happens**: a packet block costs about 16,000 cycles and a VERIFY block 7,400 between PERC's loop and the samples', and nothing holds that time back. The reserve's
margin (a quarter of the samples' cost) covers one of them and not always the last voice, which is let in only at 1.5 times its cost.

**Holding the time back is the weaker fix.** I tried it twice. With the link's last cost added to the reserve in full, no sample ends and the four TRX-CH tracks lose 40 % of their blocks (93 run in the
gate's scene against 156 with no load). Added only as far as the margin falls short, they lose a quarter, and one sample of six still ends in the real sequence.

**Suggested fix, trial T: make the work cheap** (`docs/qa/data/link-trial-T-registers.patch`, made on `6e4d0d4d`, `src/dnfw/sampler/program.py` only). `tdm_rx` and `verify_step` keep every
counter, address and sum in memory and reload it for each unit and word. In registers:

| instructions | before | T |
|---|---|---|
| a packet (256 units read and checked, 124 words written) | 12,790 | **2,956** |
| a VERIFY chunk of 256 words | 4,622 | **1,049** |
| a block with neither | 32 | 23 |
| the sample program's object | 23,270 B | 23,158 B |

| the same scenes, T | samples left out, ended | blocks the four TRX-CH ran |
|---|---|---|
| six samples, no load at all (the control) | 0, 0 | 52, 31, 29, 44 of 52 |
| six samples, a packet and a verify every block | 0, 0 | **52, 31, 29, 44** |
| six samples, the real sequence, one 64 KB chunk and the start of the next, 235 blocks | 0, 0 | 227, 177, 117, 181 of 227 |
| eight samples, the real sequence, 160 blocks | 0, 0 | 38, 35, 54, 92 of 152 (no control without a load was run for eight) |

So with T, what plays is the same whether a sample is loading or not. The packets accepted and refused are the same as before (`audit_slip_link.py` gives the same table on both
trees). The runner's `link` and `tdm` steps pass on the assembled code (both justifications, the refused packets, tracks bit-identical with a packet on every block), and so do 109 unit tests (sampler, banks, pools, the DSP's layout). The
hardware-rules step needs a built file, so it has not been run on T. One thing is narrower: the first unit says which way a packet's 24 bits lie and the rest must lie the same way. The
old code took either for each unit. On the wire it is one way for all of them (`link.c` reads ours so).

**The same work also pushes us past `LIMIT` when no sample rings**, because nothing is held back at all then. Sixteen TRX-CY tracks, a packet and a verify on every block:

| blocks 12 to 31, our end against `LIMIT` | v1.02 | v1.07 | T (on v1.08) |
|---|---|---|---|
| sixteen TRX-CY | past it on all 20, worst 74,071 | all 20, 40,588 | 5 of 20, 30,218 |
| sixteen TRX-BD that become TRX-CY | 15 of 20, 85,627 | 14 of 20, 28,944 | 6 of 20, 37,859 |
| sixteen PI-BD that become VO-6 | 19 of 20, **96,454** | not run | not run |

(What is left with T is the first full block of a voice whose cost is not known yet, trial B's price: F31.)

The eighth of a frame after `LIMIT` is 83,333, so on v1.02 two of these would have run over the frame if stock's tail had been at its peak in the same block. It was not: the worst block took 0.94 of a
frame. On `audit_late_guard.py`'s clock (`--link`, new) with the loader at work, one block of 1.5 frames is enough to lose a block and slip
v1.02's page; without the loader it took 1.6 (pass 10). What would make one block that long is still not known. This is the nearest I have come to a route to F28's lost block on the two reporters' builds, and it is still not shown.

**The sibling firmware:** yes, if its link is unpacked the same way. The patch should carry over nearly as it is.

### F37. v1.07's smaller VERIFY makes every load about 30 % longer (a wait, not a fault). Counted, and the answer timed in the runner

A 64 KB chunk took 133 periods of packets, 6 of waiting, about 2 for the command and 16 of VERIFY, 157 in all. With 256 words a block VERIFY takes 64 (the answer came 65 blocks after it was asked),
205 in all. That is **32 ms more for each 64 KB, half a second for each MB**: 10 s more for a project with 20 MB of samples, about 50 s for 100 MB, at every power-on and every project change that
has to load them. Nobody would connect it with a guard fix.

**In trial T already**: 256 words a block while a sample voice sounds (`RESERVE` is not 0), 1,024 when none does. With one PERC track and no sample the answer came after 17 blocks, as before v1.07; a load at
power-on is then as fast as it was. (512 for both was tried: in the gate's F34 scene it still ends one sample of six.)

### F38. A preview that cannot start says nothing (cosmetic; it makes reports like Q-D-28 harder to read). From reading

`smp_lib_preview` (`csrc/sampler/link.c:2652`) returns -1, and the browser shows nothing, when: the pool has no free stretch for the first ten seconds (a preview never takes another project's room, a LOAD does, v0.92: so a
full pool gives **a silent preview of a sample that then loads and plays**); the sample is float32; the tables are still loading after power-on; a project is being switched. `fb_preview` also returns in silence for a float32 slot in
the pool, and the loader drops a preview after seven failed tries without a word (F35).

Suggested: one line on the browser's status row ("NO PREVIEW: POOL FULL", "NO PREVIEW: LINK"). The last of these would have named Q-D-28 on the day.

### Checked: trials B, G and D as ported (`da72aba9`, `d014edcd`, `11261031`, `800733f8` on `stab/steady`; `5b70c235`, `6e4d0d4d` on `stab/changeatnote`). They pass, but for F36

- **Read against the patches**: the same code. The own-record words (`0x200a7340` to `0x200a7380`) are in the zero-at-load test and in the footprint. `STRUCK`'s clearing goes by `BLOCKS`, which counts blocks that ran, so it
  comes every 43 ms. `lockout`'s new control (TRX-CY on the v1.06 build) is the right one.
- **F31 holds**: VO-6 beside six samples runs 52 of 52 blocks on v1.07 and on v1.08.
- **F33 holds**: eight loops of one length beside four TRX-CH, by the `on` word: none ended, none left out, on both.
- **F32 holds**: TRX-BD ringing on into TRX-SD loses no block on v1.08. Its gate check says v1.07 loses 1, 2, 3 and 3; those are v1.06's figures. On v1.07 I measure 0, 0, 0 and 1, so the control does fail, by one block. A
  scene with more between the two builds: `alternate before=PI-BD after=TRX-CY samples=4` (below). I looked for a way round it, by reading: a new change while one is pending, a slot that leaves PERC and comes back, a steal in between. Each ends in the
  right charge or the dearer one. **One way is left (low; rare):** a change whose note waits its 8 blocks and is then dropped. `KEYS[t]` then names the new machine while the old one still plays, so the next note's reset is not
  announced, and after a P-I machine or VO-6 the slot's record keeps it (about 69,000, falling by 1/64 a block): that note can be shut out after its first block for ten blocks or more. Setting `KEYS[t]` to 0 where the
  owed note is dropped (`drop()` in `guard.py`) would close it: the next note is then charged as from an unknown machine.
- **A scene nobody had run: sound locks** (`alternate`, new: the machine changes with every note, 8 blocks apart). Notes heard (two of their first four blocks):

  | | v1.07 | v1.08 |
  |---|---|---|
  | four tracks, TRX-BD and TRX-SD in turn, six samples | 24 of 24 | 24 of 24, and no block lost |
  | four tracks, PI-BD and TRX-CY in turn, four samples | 12 of 24 | **16 of 24** |
  | twelve tracks, TRX-BD and TRX-CY in turn, no samples | 43 of 72 | **49 of 72** |

  v1.08 is the better build in all three. The second row is the cost of clearing a P-I machine's delay lines in the note's own block (33,000 cycles a track); F32 says what would take it away.

### For the stereo line, before Phase B (from reading; no run)

`perc_limit`'s `ringing()` holds at most `SMP_FLOOR`, 30,000 cycles, for a ringing sample voice (`guard.py:317` on `int/stereo-usb` `22fbfa02`). The cap is mine (F3) and was sized for mono voices of 16,000 to 21,000. By
the bench's own measurement a stereo voice costs about 2.7 times a mono one, so 45,000 to 57,000: each one would be held back 15,000 to 27,000 short on every block, and the last in the order ended. The
cap has to go by the voice's format (or be dropped when the voice was not struck in the block before). Trial T helps that line too: it is the one with the least room.

### Where the findings stand

Closed by the build session's work, once released: F31, F33 (v1.07), F32 (v1.08). F34 is F36 now. F28 closes Q-D-28 (F35).
**Waiting for a decision: F36, F37, F38, and F35's two asks** (stop the search for the preview trigger; tell the testers). F4 waits for unit readings.

In order of what a player meets: F36 (trial T, one file), F37 (in the same patch), F38.

---

## Pass 13, 2026-12-16, 16:47 (v1.09 LINK checked by reading; the stereo line before Phase B: F39 on)

**No SHARC runner this time.** The bench's `setup.sh` clones three outside repositories (the emulator, the assembler, the modding skill) and this session's GitHub scope covers only this repository and the bench, so I did not
run it. What follows is from reading, from the gate's own log, and from the sampler's generator in its run mode: the host model, which executes the instructions it would emit at the DSP's real addresses. No DSP object was
assembled and nothing here was run in the emulator.

### Checked: v1.09 LINK (`97e2b4d7`, `0b7fee09`; merged for release in `096f0761`). Passes, by reading

- `src/dnfw/sampler/program.py` on `stab/linkregs` is trial T byte for byte (the patch applied to `6e4d0d4d` gives the same file). I read it again as if it were not mine: the packet's word count is checked against 124 before the
  copy loop, a count of 0 skips the loop (it would run 2^32 times), and the range tests are the old ones.
- The gate's `scenes` part now reads the voices' `on` words and runs the loader's real sequence beside six and eight ringing samples (block 10, 235 blocks), and its control fails on v1.08 for the right reason, by the worklog (voices 9 and 10 end). In the live gate log
  the runner's parts I could see all pass, `link`, `tdm` and `scenes` among them. The full gate had not finished when I looked.
- **Its draft `FIRMWARE.md` entry** (`096f0761`) says three things the measurements do not: "v1.06: two of six" samples cut off (that was v1.07 STEADY, never released; v1.06 was not run, and v1.05 ends six of six in the gate's scene); that a ONESHOT voice's block costs less (only on the fast reader: a 48 kHz mono
  sample forward at its own pitch or the octaves named under F40, 16,000 to 8,900 cycles; any other pitch costs what it did); and that v1.07 was never gated (LIGHTER cleared and was held). In the handoff.
- **F36 and F37 are closed** once v1.09 is out. F35's two asks are done (the search stopped, the reporters told). F38 has no decision yet.
- One thing T left alone: `SCAN` (the diagnostic) still walks `VERIFY_CHUNK` words, 256 since v1.07, so a scan takes four times as long. The longest it accepts (4 MB) takes 2.7 s, inside `dn2diag.py`'s 5 s. Nothing to do.

### F39. On the stereo line a slot can be freed twice, and from then on a stereo voice playing alone has no right channel until a power cycle (changes how notes play). Reproduced on the host model; on `int/stereo-usb` and in the published test build v0.84-t8

`ANY` counts the stereo slots in use. When a stereo voice's next note turns out not to be stereo, `after_first()` frees its slot (`_free`, `ANY` - 1). If that note also does not sound, `ended()` at the end of `stereo_voice` frees the
same slot again: `STSL` still names it. `ANY` is then one too low, and nothing ever counts the slots again.

It takes a stereo sample ringing on a track, and a note on that track that brings:

| the next note's sample | slots in use, `ANY` |
|---|---|
| another stereo sample, a mono one, SAMP OFF, a slot past the pool's count | right |
| **a slot whose entry is zeros** (unloaded, or not loaded yet) | 0, **-1** |
| an entry that does not lie in the pool | 0, **-1** |
| a mono sample that ends inside its first block | 0, **-1** |

The first wrong row is the ordinary one: at every project LOAD or NEW the loader empties the 128 entries first (`smp_blank_req`), and they come back one by one as the samples arrive. A pattern or a key played before the last one is in, on a track
whose stereo sample is ringing and whose next note locks a sample not there yet, does it. So does a lock to a slot that has been unloaded.

With `ANY` at -1 the next stereo voice makes it 0, and 0 means "no stereo voice" to the seven stage wrappers, the comb's, the pan hook and the sum hook (`stereo.py`): R gets no filter and no envelope and is never put in the mix, so the voice plays its left channel on both sides.
With two stereo voices the count is 1 and both are right again. Each further event costs one more voice. I checked the count, not the sound: the wrappers need the runner.

`scripts/audit_stereo_any.py --tree TREE` shows it. **Fix, two instructions:** `_free` sets `STSL` to -1 (`docs/qa/data/stereo-f39-slot-freed-once.patch`). All seven rows are then right, and over 6,400 random voice blocks nothing but the count changes (it was wrong
in 655 of them). A count taken afresh from the slots at each block's start would also heal anything else of the kind.

**The sibling firmware:** only if it takes the stereo voice.

### F40. A sample note the guard leaves out on its own block is lost, and with five or six one-voice sample tracks struck together that happens every time (changes how notes play: the track goes on with its old note). On `main`, v1.06 and v1.09 alike. From the code and the host model; not yet run

A sample note struck on a voice that still sounds costs two renders in that block: the old note fades out, the new one starts (the DT2's retrigger, v0.18). The runner measured 32,700 cycles for it in pass 4; the host model says 32,000 to 32,300.
`around()` lets a struck sample voice in only if 30,000 cycles are left before `LIMIT`. From our entry at 18,000 to the runner's `LIMIT` of 197,000, or to about 182,000 on a unit, **five such voices fit**; with drums beside them four do, since the reserve stops at three
quarters of `LIMIT` and PERC may use up to 31,000 first. The next one is left out on its own strike block. `voice()` reads the frame's trigger word, which has the bit for one block only, and the owed note of F21 was given to PERC and the Monomachine, not to the samples.
So the note never comes: the track is silent for one block and then carries on with the old note. I wrote "sample notes are not owed, so that note is lost" in pass 8 (F27) and did not follow it up.

Notes lost each time N sample tracks are struck together, their last notes still ringing (`scripts/audit_sample_chord.py`, every row in `docs/qa/data/sample-chord-2026-12-16.txt`; "+4" is beside four TRX-CH):

| sample tracks | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|
| **one voice a track**, v1.06 at any pitch, v1.09 off the fast reader | 0 | 0 | 1 | 2 | 3 |
| the same, +4 | 0 | 1 | 2 | 3 | 4 |
| a fresh voice for each note, the same builds | 0 | 0 | 0 | 0 | 0 |
| the same, +4 (from the third strike on) | 0 | 1 | 1 to 2 | 1 to 2 | 1 to 3 |
| one voice a track, v1.09 on the fast reader, with or without +4 | 0 | 0 | 0 | 0 | 0 to 1 |

- **One voice a track** is SLICE (its default since v0.78) and any sample track whose VOICES is set to 1. With dynamic allocation a note normally takes a free voice, so the old one costs its ordinary block and the newest notes go first; I have modelled that as two voices a track and not looked at
  which voice stock really picks.
- **The fast reader** (v1.07 on) takes a 48 kHz mono sample at its own pitch, an octave up, or one or two down. Any other pitch, and any sample that is not 48 kHz, is off it. So v1.09 makes this much rarer, and does not remove it.
- The old note has to be sounding still: long slices, loops, pads. Drum hits that have ended cost half as much and are safe up to eight or nine tracks.
- Which track loses depends on the order (newest note first, then the order's own). No report in the bench describes it plainly.

**How sure:** the reserve is the guard's own `perc_limit` run on the host; the admission rule is `around()` written out by hand; the costs agree with the runner's recorded cost words within 6 %. What I have not done is run it. The scene for that is in
`scripts/audit_guard_scenes.py`, written this pass and not run: `steady count=1 after=TRX-BD samples=8 again=24`, 72 blocks; it lists the sample tracks left out on each strike block.

**The fix: trial V** (`docs/qa/data/sample-trial-V-owed-notes.patch` on `0b7fee09`): the samples use the owed notes PERC has. `OWED` and `OWED_AGES` already have a bit and a word for each of the 16 slots, and PERC's entry already puts `OWED` into this block's trigger
word, so `voice()`, `perc_limit` and the samples' `around()` read that word, and `around()` is given the same arguments PERC's has. **No new DSP word**, 31 instructions in `smp.asm`. In the model no note is lost up to twelve tracks; the last ones come one block late, two at most (0.7 to
1.3 ms). It does not make time: nine or more one-voice tracks off the fast reader are more than the DSP holds, and then the guard ends ringing notes instead of refusing new ones. The 68 sampler tests that can run here pass on it; `around()` itself has no host model, so it needs the runner. The sample program
then writes `0x200a72d4` and `0x200a72e0..0x200a7320`, which its memmap footprint does not have yet. The recorder's "first note any track plays" stays on the frame's own word.

**The sibling firmware:** yes, if its sample machines read the frame's trigger word and its guard can leave one out.

### F41. A stereo sample voice costs far more on its first block than the 2.7 x measured for a steady one, and the guard expects 30,000 for it (before Phase B). Counted on the host; the guard modelled, not run

Cycles a block on the gate's clock, ONESHOT (`scripts/audit_stereo_cost.py`, `docs/qa/data/stereo-cost-2026-12-16.txt`; REPITCH, WERP and GRID are within 2 % of it, STRETCH is 0.5 to 0.65 of it):

| | mono | stereo, `22fbfa02` | stereo, trial U |
|---|---|---|---|
| ringing | 16,000 | **45,200** | 37,900 |
| a note from silence | 17,400 | **80,500** | 44,500 |
| struck again while ringing | 33,300 | **86,300** | 73,800 |
| a sample lock from a ringing mono sample to a stereo one | (33,200) | **128,200** | 76,300 |
| a stereo sample past the four slots (the mix) | | 21,200 | 19,100 |

- **Why the first block is so dear:** the note's format is not known before `voice()` has run, so the voice renders the mix, throws it away, and renders L and R. Every pass renders the old note too.
- **What the guard expects:** 30,000 for a note on a silent slot or after a mono one, and at most 30,000 is held back for a ringing voice (my cap of F3, as I wrote in pass 12). A struck stereo voice that gets in on the last 30,000 cycles
  ends up to 50,000 past `LIMIT`, and on a mono-to-stereo lock up to 98,000. The eighth of a frame after `LIMIT` is 83,333, so that one can run over the frame. v1.05's page flip keeps the output right after a lost block; the block is still lost.
- **What it does to notes** (`scripts/audit_stereo_reserve.py`, v1.09's guard, both windows, `docs/qa/data/stereo-reserve-2026-12-16.txt`): four ringing stereo samples never hold, even with nothing else playing (two end); two beside four TRX-CH lose one on the runner's window, both on a unit's.
  Our whole window is about 164,000 to 180,000 cycles and four such voices are 181,000.

**Trial U** (`docs/qa/data/stereo-trial-U.patch` on `22fbfa02`, the F39 fix in it) makes the same sound for less:

1. a struck note's sample format is read from its entry before the first pass, so a stereo note starts on L and nothing is thrown away (a wrong guess is put right where it is today);
2. a pass of one channel reads that channel, not the mix and two weights (13 instructions a tap become 6);
3. the copy loops count in a register: `STCTR` is an L2 word, two accesses for every word copied.

`scripts/audit_stereo_same.py` holds the two trees together over 6,400 random voice blocks (every machine, pitches, locks between mono, stereo, missing and broken samples, retriggers, the four slots taken by others): block, R blocks, the voice's words, the
decimators, the slots and the chain states are the same, bit for bit. The repository's own stereo tests pass.

**Then the reserve by format.** With trial U's costs, the reserve and the admission counting a stereo voice at what it costs, and no x 1.5 on a voice that is only ringing (`--proposal`): four stereo voices ring alone on both windows, three beside four TRX-CH (which then lose a fifth to two fifths of their blocks), no
ringing voice is ended in any scene, and nothing goes past `LIMIT`. Without trial U the same reserve holds two or three. A note that does not fit is still lost until the samples have owed notes (F40): that counts for more here than in mono.

Two limits to plan for:

- **The sampler's own code room.** `smp.asm` and `pvmix.asm` share 32 KB of L2. Merged with v1.09 the stereo `smp.asm` is about 29,400 bytes of the 30,720 it may have; trial U adds about 1,000. That leaves some 300 bytes, less than the image's 4 KB rule
  would make you think, and the fast PCM reader for L and R (the next saving: a mono voice went from 16,000 to 8,900 with it) has to fit there too.
- The counts are instructions and memory accesses of the model, not a run; the scheduling round each voice is not in them.

**The sibling firmware:** only if it takes the stereo voice.

### Where the findings stand

Closed once v1.09 is out: F32, F33, F34/F36, F37. F35 done.
**Waiting for a decision: F38** (cosmetic), **F39** (stereo, two instructions), **F40** (main; trial V, after its scene has been run), **F41** (stereo; trial U, then the reserve by format). F4 waits for unit readings.

In order of what a player meets: F40 on the main line; F39, then F41, on the stereo line before its test build.

## Pass 14, 2026-12-16, 22:47 (F40 settled in the runner; the stereo line's note costs)

The emulator is back (the bench's bundles): `setup.sh` ran with 0 problems, so this pass runs things again.

### F40, run: v1.09 loses the notes, trial V plays them one block late. The build session's question answered

`audit_guard_scenes.py` now says, for every sample track struck again, how many blocks later its new note began (the voice's position fell back to its start), or LOST if it had not within 8 blocks. Eight ONESHOT tracks
struck together every 24 blocks with their last notes still ringing, beside one TRX-BD (`steady count=1 after=TRX-BD samples=8 again=24`, 72 blocks):

| | v1.09 (`84f81a63`) | trial V (`41df100d`) |
|---|---|---|
| tracks 5 to 10 | new note on its own block | the same |
| tracks 11 and 12, at both strikes | **LOST**: the old note goes on | **1 block late** (0.7 ms) |
| worst past `LIMIT` | 3,211 | 3,360 |
| TRX-BD's notes heard, samples ended | 8 of 8, none | the same |

Beside four TRX-CH, 72 blocks, two strikes (every row in `docs/qa/data/f40-scenes-2026-12-16.txt`):

| scene | v1.09 | trial V | trial W (below) |
|---|---|---|---|
| 8 sample tracks, one TRX-BD | 2 of 8 notes LOST at each strike | 2 one block late | 2 one block late |
| 6 sample tracks, four TRX-CH | 1 of 6 LOST | 1 one block late | 1 one block late |
| 12 sample tracks, four TRX-CH | **7 of 12 LOST** | 7 one block late, one of them two; at the second strike 5 | 7 and 6 one block late, none two |
| worst past `LIMIT` in the last | -1,545 | 1,395 | -2,707 |
| ringing samples ended in the last | none (the notes never began) | 2 | 2 |

Twelve such voices are more than a block holds (12 x 17,000 cycles), so in the last scene the guard has to stop something: v1.09 refuses seven notes, V and W play all twelve and end two of them later. None of the runs goes over a frame.

**Trial W: V, and an owed note does not play the old note again.** On V the owed note runs as any note struck on a sounding voice does: the old note is rendered once more, fading out, under the new one. But the old note is already silent by then: the guard zeroed
its block. So it jumps back in at full level for one block (0.7 ms), a click, and the block costs two renders. In the host model, with an old note at 0.800 before the block left out, the owed note's block starts at 0.795 on V and at 0.005 below zero on W, and takes 12,635 steps on V, 6,587 on W. W asks
whether the frame itself has the trigger (the effective word less the frame's own) and renders the old note only then: 8 more instructions than V in `voice()`, no new DSP word. `docs/qa/data/sample-trial-W-owed-notes-no-old-note.patch` on `84f81a63` (V is in it). The sampler, relatch, guard and DSP layout tests pass (82). So do the runner's `slotedge`, `chords`, `smp` and `reserve` steps (33, none failing).

**Please take W in V's place.** After applying: `gen_perc_asm.py`, `gen_smp_asm.py`, `gen_waverider_sharc.py --assemble`. `smp`'s memmap footprint gains `0x200a72d4` and `0x200a72e0..0x200a7320`, as for V. For the gate: the scene above with no `LOST` in `res["notes struck again"]`, v1.09 as the negative control.

**The sibling firmware:** the same two points, if its samples read the frame's trigger word: owe the note, and do not fade the old one a second time.

### F42. On the stereo line each stereo voice also takes 28,000 to 39,000 cycles after our voices, and the guard does not count them: with trial U and the reserve by format, four stereo voices run over the frame (frames lost). Measured. A correction to pass 13

A stereo voice with a slot runs twice through stock's voice chain (filters, amp, pan, sum), after our own voices have ended. Stock's time after our voices ("the tail"), from block 20 on, on the gate's clock:

| stereo slots in use | 0 | 1 | 2 | 4 |
|---|---|---|---|---|
| cycles a block | 356,600 | 390,950 | 427,000 | 491,700 |

By the sample tracks' filter type, two slots against none: 37,300, 34,400, 38,700, 32,300, 34,400 and 27,800 a slot (the runner's types 0 to 5); 35,000 with no filter. The doc of 2026-11-14 had expected 55,000 to 60,000 instructions for it, so the cost was known; the guard was never told.

- **The guard cannot see it coming.** `LIMIT` is the frame less the tail it last measured, less an eighth (83,333). Four slots taken on one block add 140,000.
- **Nor learn it after.** A tail over 0.6875 of a frame (458,333) is not taken (`tail_limit`), and four slots make 490,000 to 520,000.
- **Today it seldom shows**, because the voices are so dear that the guard loses or ends them first: on `int/stereo-usb` one block of one scene reached 1.002 frames. Cheaper voices make it show. With trial U, the reserve by format and the fast reader together (trial Z), four ringing stereo
  voices and one TRX-BD ran 14 of the first 16 blocks at 1.00 to 1.02 frames; with four TRX-CH up to 1.05.

**I wrote in pass 13 (F41) that with trial U and the reserve by format "four stereo voices ring alone on both windows" and "nothing goes past `LIMIT`". The second is true and not enough: past `LIMIT` is our own end, and the frame ends after stock's chain, which I had left out.** Do not add that reserve without the chain. Trial U by itself stands.

What the stereo line does today, for comparison (`int/stereo-usb`, `docs/qa/data/stereo-scenes-2026-12-17.txt`): two stereo and four mono samples struck together beside four TRX-CH. **None of the six plays past its first block.** The two stereo ones cost 81,400 each on the strike block, the four mono ones are left
out on it and lost (F40), and the two stereo ones are left out on blocks 2 and 3 and stopped.

### F43. The owner's stereo diagnostic runs in every build of the stereo line, the published v0.84-t8 among them: 9,200 cycles a block in every kit, and 130 words written into the recordings' area every block (costs time; can spoil the end of a take). Measured

`stereo.py`'s `_diag` and `_diag_peaks` were written for one build on the owner's unit ("never released"). v0.84-t7 turned off the ColdFire half, the page shown while FUNC is held (`DG_ENABLE 0`), and not the DSP half: it runs in `wr_st_spre` and `wr_st_spost` before either asks whether any stereo voice plays.
It squares every sample of the sixteen voices' stereo buffers and four R blocks, and writes into the last 4 KB of the recordings' area (pool byte `0x7eff000`), which recordings may use: a take that fills the area to its end (338 s of them) gets noise in its last 43 ms.

**Fix:** a switch, `DIAG = 0` (`docs/qa/data/stereo-f43-no-diagnostic.patch` on `6f88a73c`). Stock's tail falls by 9,200 cycles, `stereo.asm` by 656 bytes, and the gate's `lateguard` part passes (next finding). `diag.c` can go with it.

### F44. A frame that runs late is never measured, so a guard that has measured nothing yet stays at 0.6 of a frame and every block is late (frames lost). Why `lateguard` fails on the stereo line. Measured; on a unit I see no ordinary way into it

The build session asked why that step reads `LIMIT` 401,040 there and loses three frames. 401,040 is 0.6 of a frame, the value before a frame has been measured. Since v1.05 (F30) a frame over 733,000 cycles, 1.10 frames, is not measured and the last `LIMIT` stands. In this scene sixteen TRX-CY start on block 0:

| | block 0 takes | taken as a measurement | then |
|---|---|---|---|
| main v1.09, its own runner | 1.077 frames | yes | `LIMIT` 197,000, 0 frames lost |
| main v1.09, the corrected runner (F45) | 1.089 | yes | 190,000, 0 lost |
| the stereo line | **1.106** | **no** | 401,040 for good, every block 1.12 to 1.20 frames, 3 lost of 18 |
| the stereo line without the diagnostic (F43) | 1.092 | yes | 188,000, 0 lost |
| the stereo line as it is, with trial L | 1.106 | no | 200,000 at once, 0 lost |

On a unit the blocks after power-on are silent and one of them is measured. But the rule has no way down by itself, and main passes by one part in a hundred.

**Fix, trial L:** a frame over `PERIOD_MAX` holds `LIMIT` to 200,000, about what a measured frame gives at most (`docs/qa/data/guard-trial-L-late-limit.patch`, six instructions, no new word; it applies to `84f81a63` and to `6f88a73c`).

**The sibling firmware:** yes, if it took F30's band.

### F45. Main's gate counts stock's time 20,000 cycles short, 3 % of a frame: its runner lacks a correction the stereo line's has (the gate's margins are too kind; the firmware is not affected). Measured

The stereo line's runner has "G13" (2026-12-01): one addressing form steps by a word and not by two. Without it stock's own start-up code fills only half of its table of the sixteen voices' blocks, so stock's chain works on half of them. Main's `sharc_dn2_fixups.py` does not have it. The same build and scene (v1.09, one TRX-BD and two samples):

| | main's runner | with G13 |
|---|---|---|
| stock's time after our voices | 326,460 | **346,450** |
| `LIMIT` | 200,000 | 195,000 |

So the stereo line's 30,500 cycles more than main, with no stereo sample in the kit, are 20,000 of runner, 9,200 of diagnostic (F43) and 1,300 of hooks. It also brings the runner nearer the 182,000 I worked out for a unit's `LIMIT` in pass 11. Every "blocks over a frame" figure from main's runner, mine included, is up to 0.03 of a frame low.
F40's scene with six sample tracks beside four TRX-CH loses the same sample note on the corrected runner, and more drums: 15 of 24 notes heard, against 28 of 32.

**Ask:** port G13 and its snapshot (`m2_init_..._g13`, in the bench) to main before the strict kit limits are set from the runner's numbers.

**The sibling firmware:** the same question to its runner.

### F46. On the stereo line a stereo sample that has ended goes on costing more than a mono voice that rings, until the track's next note: 19,300 cycles a block against 600 (costs time: other voices are left out). Also in the published v0.84-t8. Measured

After the first pass `after_first()` asks whether the voice's sample is stereo, not whether it still sounds. A voice whose sample has ended, or that the guard has stopped, so takes a free slot, renders L and R of nothing, finds itself silent and gives the slot back, and does it again on the next block. Host count
(`scripts/audit_stereo_ended.py`), cycles a block on the gate's clock for a one-shot that has run out:

| | ringing | ended, mono | ended, stereo |
|---|---|---|---|
| v0.84-t8 | 48,700 | 600 | **18,800** |
| `int/stereo-usb` | 42,500 | 600 | **19,300** |
| trial U, `stab/stereo-u` | 34,900 | 600 | 9,400 |
| `stab/stereo-u` with the fix | 34,900 | 600 | 1,000 |

The runner's cost words say the same: 20,960 for a stopped stereo voice on `int/stereo-usb`. Eight tracks that have each played one stereo hit cost 150,000 cycles a block while silent, nearly the whole window, so everything else of ours is left out. A tester would call it "stereo samples make the machine run out of voices".

**Fix:** a slot only for a voice that sounds (`docs/qa/data/stereo-f46-ended-voice-no-slot.patch` on `bf9f7338`, applies to `6f88a73c` too). Over 4,800 random voice blocks the sound is the same but for 2, where a voice without a slot used to be given one for the very block it ended in.

### The stereo line, all of it together: trial S (F41 to F44, F46, and F40's owed notes). Measured

`docs/qa/data/stereo-trial-S.patch` on `stab/stereo-u` (`bf9f7338`), then `gen_perc_asm.py`, `gen_smp_asm.py`, `gen_waverider_sharc.py --assemble`. Runner only, no image built. What it does:

1. **What a stereo voice will cost, by the format of its note** (`perc.program.stereo_expect`, called by `perc_limit` for each sample slot that sounds or is struck): 46,000 from silence, 78,000 struck again or a lock from mono, and for a ringing one what it cost last, with no x 1.5. The samples' own admission reads the same figure (`EXPECT`, 16 words).
2. **The chain counted.** `TAIL` is kept without the slots' share, `LIMIT` is at most the frame less `TAIL`, less 34,816 a slot, less a 32nd. How many slots there is time for is worked out once a block, at 80,000 a slot; in these kits that is two.
3. **A slot only by promise, at the note.** A stereo note that gets none plays L and R in one for the length of the note, at 20,000 instead of 39,000 and nothing after our voices. No voice takes a slot in the middle of a note any more, which also closes F46, and one of the three passes is never needed.
4. **The fast reader for L and for R** (trial Y): 48 kHz samples at their own pitch or the octaves F40 names. A ringing stereo voice there costs 19,300 to 20,600, off it 39,200.
5. Trial W, the diagnostic out (F43), and trial L (F44).

The sampler's code gets smaller: `smp.asm` 28,914 bytes of 30,720 (trial U 30,170). `perc.asm` 146,066 of 147,456. New words: 20, in the stereo data's own gap (`0x2009bda0..0x2009bdf0`), none on main. `perc`'s memmap footprint gains them, and the sample voices' `t` and `STSL`.

| scene, 60 blocks | `int/stereo-usb` today | trial Z (no chain in the guard) | trial S |
|---|---|---|---|
| 4 stereo, 1 TRX-BD | 2 notes lost, 1 stopped; highest load 0.96 | all 4 play; **1.02, 14 blocks over the frame** | all 4 play, two of them in stereo; 0.85 |
| 3 stereo, 4 TRX-CH | 1 lost, 2 stopped; 0.98 | 1 stopped; 0.99 | all 3, two in stereo; 0.94 |
| 4 stereo, 4 TRX-CH | 2 lost, 2 stopped; 0.97 | 1 stopped; **1.05, 7 over** | all 4, two in stereo; 0.95 |
| 2 stereo struck every 24 blocks, 4 TRX-CH | 1 lost at each strike, the other stopped; 0.98 | both; 0.93 | both, no note late; 0.95 |
| 2 stereo and 4 mono, 4 TRX-CH | 4 lost, 2 stopped; 0.96 | 1 stopped; 0.92 | all 6; 0.93 |
| 2 locked from mono to stereo, 8 TRX-CH | 1 lost at one strike; 0.90 | both; 0.88 | both notes, one stopped later; 0.92 |

- **The price is the drums**, as on main: the samples' time comes first. Beside 3 or 4 stereo voices one of four TRX-CH never gets in, and beside two stereo and four mono ones all four nearly never. On `int/stereo-usb` they all play, because the samples do not.
- **The sound:** on the host, trials X and Y give the same samples as U bit for bit over 4,800 random voice blocks. S differs from U where a voice has no slot, as it should. The runner's `stereo`, `smp` and `lateguard` steps pass (35, none failing), and the sampler, relatch, PERC, guard and layout tests (140). After those runs I changed one line, so that stereo samples in slots 124 to 127 of banks B to D get a slot too; that was checked by the unit tests and not by the runner. Not run: the full runner, memmap, USB MULTI beside it.
- **Two stereo voices at once is what there is time for** in a kit with drums, by these numbers and more so by a unit's. Worth saying in the next test build's notes. The way to more is the chain's second pass: its six copies of the stage states, up to 358 words each, go through L2.

### Where the findings stand

**Waiting for a decision: F40** (take trial W in V's place), **F41 and F42** (trial S, or U with F43's and F46's fixes until it is taken), **F43**, **F44**, **F45**, **F46**. F39 is on `stab/stereo-u`. F38 deferred to January. F32 to F37 closed with v1.09. F4 waits for unit readings.

In order of what a player meets: F40 on the main line; F46, F42 and F43 on the stereo line before its test build. F45 before any number from main's runner is used as a limit.

## Pass 15, 2026-12-17, 16:47 (F4 explained; the gate's clock is fitted to the wrong frame: F47 on)

**New since pass 14:** nothing. No commit on `main`, `stab/*` or `int/stereo-usb` after `bf9f7338` (2026-12-16 22:49), no reply to pass 14's two handoffs, no question. So this pass is the auditor's own work. F40 and F42 to F46 still wait for a decision (six; the limit is eight).

### F4 explained: the "two states" are how many of the sixteen voices last played a stock machine. Each one costs 12,600 cycles on every block, sounding or not. Closed

October's unit readings had stock's work before our voices at 33.3 % of a frame in one state and 10.6 % in another, "the same instructions, probably memory stalls" (`docs/sharc-load.md`), and I made it my suspect for Q-D-17. It is neither memory nor a state. Four facts, each checked:

1. **A voice keeps the machine of the last note it played.** Stock's ColdFire code, run in the emulator (`ui800M-v014`, stock OS, the audio interrupt at its real rate): after power-on all sixteen voices carried track 1's machine; six notes on one track took voices 1 to 6 in turn, and each kept that track's machine after the note had ended. MACHINE SEL on
   the track changed the track and not the voices that had played it. By reading: the type byte is copied from the sound to the voice at a note (`0x40026bbc`, `0x40026bfe` to `0x4002549c`), and not at all for a MIDI track (`0x400dc19a` is 0 for type 4). So setting a track to MIDI frees nothing.
2. **The DSP renders every voice of a stock machine on every block**, sounding or not. In the runner, for each such voice: FM TONE 11,087 instructions and 408 DDR accesses, WAVETONE 8,740, FM DRUM 8,170, SWARMER 8,890. A voice of ours or a MIDI one: none.
3. **On a unit that is 12,620 cycles a voice.** A unit's readings of 2026-12-16 (1,214 polls, the sibling firmware, the same stock engine in front of it) put our entry at 20,700 + 12,620 x the voices on a stock machine: 121,700 at 8, 146,800 at 10, 159,400 at 11, 197,400 at 14, with or without notes sounding.
4. **October's two states are that line's two ends:** sixteen voices make 222,600, 33.4 % of a frame (33.3 % read); 10.6 % is four voices, the other twelve having gone to the one track of ours that was playing.

It also explains what was odd then: the load fell while our note played, went on falling as more notes took more voices, stayed down after it stopped, and came back "not every time" when a stock machine was picked, because only its notes bring the voices back.

**For Q-D-17:** it fits the report's oddest part, and no more. A project load does not touch the voices' machines (a kit change only clears each voice's pointer to its sound, `0x400261da`, so the next note copies it again), and after a power-on the emulator had all sixteen on track 1's machine, so with one of our machines on track 1 the room is largest after a reboot and shrinks as stock
tracks play. But what a player would hear is missing hits, not distortion, and stock notes bring it back within a bar. A weak suspect now; the incoming-CC lead in the ledger is the better one.

### F47. The gate's clock was fitted on a frame without a single stock engine in it, so it puts stock's time after our voices, where a unit has it before them, and nearly doubles it. The room for our voices does not depend on the kit in the runner; on a unit it runs from about 160,000 to 360,000 cycles (the firmware is not affected; every limit, count and "does not fit" from the runner is, mine included). Measured

**How it happened.** `docs/timing-model.md` 3.2 solves instructions + S x (4 L2 + 10 DDR) = 416,000, the unit's silent frame, for S, and gets 0.898. The runner's silent frame is `base_frame(trigger=False)`: track 1 on type 5 and tracks 2 to 16 on MIDI (`init_frame`: "no render"), so **no stock engine runs**. The unit's frame had sixteen. Their
200,000 cycles were put down to memory, almost all of which is read after our voices.

| cycles a block | a unit | the gate's clock, its own scenes (free voices on MIDI) | a clock fitted to the parts |
|---|---|---|---|
| before our entry, 16 voices on FM TONE | 222,000 | 17,700 | 222,600 |
| 14, 11, 10 and 8 of them | 197,400, 159,400, 146,800, 121,700 | 17,700 | 197,400, 159,500, 146,900, 121,700 |
| after our voices | 192,800 (October, our own idle code taken off) | **362,900** | 202,900 |

**The fitted clock** (`scripts/audit_unit_clock.py`): 3,600 + instructions + 3.6 x L2 + 3.76 x DDR up to our end, and instructions + 3.6 x L2 + 2.4 x DDR after it. The first three figures are fitted to the line above (two numbers, five points, all within 0.3 %); 2.4 makes October's 29.2 %; 3.6 for L2 is the gate's own, since nothing from a unit tells it yet.

**What it makes of a kit.** v1.09, the same scenes as passes 11 and 14, on both clocks. Each track is struck every 8 blocks and has a voice of its own; the other voices are MIDI on the gate's clock, as in the gate, and FM TONE on the fitted one, as on a unit (`docs/qa/data/unit-clock-scenes-2026-12-17.txt`):

| scene, 34 blocks | the gate's clock | the fitted clock |
|---|---|---|
| 4 TRX-CH beside 6 ringing samples | 6 of 12 drum notes heard; blocks run 14, 8, 21, 17 of 26 | 12 of 12; all |
| 4 TRX-CY beside 6 | 9 of 12; 17, 21, 11, 13 | 12 of 12; 26, 26, 25, 23 |
| 4 VO-6 beside 6 | 4 of 12; 11, 5, 11, 14 | 12 of 12; all |
| 4 TRX-CH beside 12 | **0 of 12**; 3, 1, 2, 1 | 12 of 12; all |
| 8 TRX-CH | 21 of 24; three tracks with gaps | 24 of 24; all |
| 15 TRX-CH | 19 of 45; seven tracks never heard | 42 of 45; eleven tracks all, four with gaps |

**And of a kit played as a unit plays it**, every note on the next voice (`scripts/audit_rotate.py`, new; no gate step has such a scene). Two kits, one note in 12 to 48 blocks on each track, 112 blocks:

| kit | clock | notes lost | late | voice-blocks left out of notes that had begun |
|---|---|---|---|---|
| TRX-BD, TRX-SD, TRX-CH, ONESHOT, three FM TONE (23 notes of ours) | the gate's | **6** | 13 | 160 |
| | fitted | 0 | 1, by one block | 0 |
| TRX-CY, EFM-SD, TRX-CH, TRX-OH, VO-6, ONESHOT, two FM TONE (30 notes) | the gate's | **5** | 11 | 214 |
| | fitted | 0 | 2, by one block | 53 |

(Every stock track of these kits ran FM TONE: the script sent type 0 for any stock machine; fixed since.) A light kit of three drums, one sample and three stock tracks losing a quarter of its notes on a unit is nothing the bench's reports describe. The fitted clock agrees with what players report; the gate's does not.

**A second check from units:** load readings of 42 to 52 % with our voices sounding (v0.32, v0.33; `docs/timing-model.md` 3.2, the bench's legacy reports). On the gate's clock the part after our voices is 49 to 54 % by itself, so no kit could read under 52 %. On the fitted one a project whose sixteen voices are all ours reads 37 % at rest (sixteen TRX-BD voices resting: 242,000 cycles a block).

**What I do not know:** the part after our voices on today's build. 192,800 is October's reading. The code there has hardly changed since (168,000 instructions a block in all then and now, in the runner, with the plate off), but the plate, full chains and the recorder add to it on a unit, and nobody has read `TAIL` from one. With 110,000 more (as heavy as the sibling firmware's unit reads its own, 342,000 to 356,000), the two rotating kits lose one note each, play 8 and 9 late by a block or so and leave out 58 and 246 voice-blocks: worse than above, far better than the gate's clock. **One reading settles it:** `tools/dn2diag.py guard` on any unit, or the load on the FUNC line in a new project with nothing playing (I expect 65 %).

**What to change:**

1. **Do not set the strict kit limits from the gate's clock.** The rule a unit follows, by these figures: a voice of ours takes the place of a stock one, so it costs what it costs **less 12,620**, and all of ours together may take 22.5 % of a frame, 150,000 cycles, more than the stock voices they replace (87.5 % less the load of a new project at rest). Sixteen TRX-CH fit that rule
   nearly (21,600 - 12,620 = 9,000 each); the gate's clock stops at eight.
2. **The gate:** the scenes' free voices on type 0, and the fitted clock beside the old one. Keep the old one for the steps that ask whether a frame is ever lost: it is the harsher there.
3. `docs/timing-model.md` 3.2: the silent frame with sixteen stock voices, and the two marks as two equations.

**The sibling firmware:** its auditor found the line on its own unit and pokes `ENTRY` and `TAIL` in its scenes, so its numbers do not rest on this calibration. Whether its gate's own clock does, I cannot see from here.

### F48. A stock voice that has finished goes on taking 12,620 cycles a block from ours until a note of ours takes its place (changes how notes play: a busy stock pattern leaves our tracks less room for as long as nothing of ours plays on its voices). Stock's own behaviour; measured

This is fact 2 above seen from a player's side. Ten voices that a stock chord track has used cost 126,000 cycles a block, sounding or not. Our own voices rest when they have gone silent (v0.29); stock's never do.

**A proposal, for the build session to weigh (not a fix, and not for December unless it is wanted): park a stock voice that has gone silent.** Send the DSP type 4 for it, which no engine renders, until its next note.

- **Where:** `entry_mark.asm` already runs just before stock reads the frame. It can write 4 into the frame's machine word of each parked voice, unless that voice's note bit is set in the same frame, so a note is never a block late. Which voices are silent is the test `mnm_ages` already makes for ours (`listen`: the block as the chain left it, under 2^-16 for so many blocks), plus the note's gate
  off, so that a held note under a closed filter is not parked (F7's lesson).
- **The sibling firmware:** the same, and more so: its heavier voices are the ones refused when twelve or more voices are stock (its F78).
- **What it gives:** 12,620 cycles for each voice parked. The two rotating kits with 110,000 cycles more after our voices (`audit_rotate.py --tail 110000 --park 6`; six blocks only to keep the run short, a real one would wait longer):

  | kit | our entry | late notes | voice-blocks left out |
  |---|---|---|---|
  | the light one | 98,000 to 156,000; parked 42,000 to 57,000 | 8; parked 2 | 58; parked 7 |
  | the heavy one | 71,000 to 134,000; parked 33,000 to 48,000 | 9; parked 4 | 246; parked 172 |

  Each loses its first sample note either way: it comes at block 2, with all sixteen voices still on FM TONE from power-on and none parked yet.
- **What it does to the sound:** nothing I could measure. FM TONE and WAVETONE on their default sounds, a note, silence, twelve blocks on type 4, another note (`scripts/audit_park.py`, main's runner): the second note is the same as without the park to 1e-26 (FM TONE) and to the four places I printed (WAVETONE). The same holds when another stock machine had the voice in between, which is what stock itself does all the time. Not tried: sounds whose phases run free, FM DRUM and SWARMER (silent in the runner at their defaults)

### F49. The stereo line's runner does not play stock's engines, so its "types 0 to 4 as stock" checks compare nothing with nothing (the gate; that line only). Measured. A correction to F45

With that line's corrections (G13) and its snapshot, a note on FM TONE comes out of the amp as NaN from its second block on, and WAVETONE at 0.0001 against 0.16 on main's runner, FM DRUM and SWARMER at 0. Two NaNs are bit for bit the same, so the identity check passes. The bench knew a part of this (`notes/2026-12-09-v093-fuzz-mirror.md`: the
snapshot builder's own check fails there, "to look at"); `docs/stereo-assessment.md` has the other half: with G12 kept narrow only voices 1, 5, 9 and 13 are set up.

**Which half of G13 does it, run (`scripts/dbg_stock.py` style runs, FM TONE and WAVETONE on voice 1, 8 blocks; `docs/qa/data/stock-engines-runners-2026-12-17.txt`):**

| runner | FM TONE out of the amp | WAVETONE |
|---|---|---|
| main's (no G13) | 0.10 | 0.16 |
| G13 with its snapshot (the stereo line's) | **NaN** from block 2 | 0.0001 |
| G13 and G12 everywhere, with that snapshot (built here, 8 minutes) | **0** | 0.0001 |
| main's snapshot, only G13's Type 4b rule at run time | **NaN** | 0.16 |
| main's snapshot, only G13's (lw) step | the run does not return | |

So the Type 4b half alone turns FM TONE into NaN, and the other half, with the boot tables it changes, takes WAVETONE down 60 dB; G12 everywhere is not the answer. Either one of G13's rules is wrong for an instruction the engines use, or the engines' state was built under the old one. The next step is the list of Type 4b `(1, 1, 1)` and (lw) instructions inside the four render loops (`0x1c93e5..0x1c9448`), each run both ways. The snapshot builder's own "unarmed oscillator is silent" check fails with G12 everywhere too.

**The sibling firmware:** only if its runner took G13 without G12 everywhere.

**So please do not bring G13 to main as it stands, as I asked in F45.** And F45's 20,000 cycles were mostly the gate's weight for a DDR access: the corrected runner reads 830 more a block, which is 2,000 cycles on the fitted clock, 0.3 % of a frame.

### Corrections to earlier passes, from F47

- **Pass 11's and 14's "a unit's `LIMIT` is about 182,000" (or 164,000)** holds only with all sixteen voices on stock machines.
- **F31, F33, F36 and F40 were found with the gate's clock.** The faults in the rules are real and their fixes stand. How many voices it takes to meet them does not: on the fitted clock v1.09 plays every note of F40's first two scenes and loses one of 24 in the third (twelve sample tracks and four TRX-CH), where the gate's clock lost 2 of 8, 1 of 6 and 7 of 12 at a strike. Take trial W all the same: a note left out on its block is still lost; but it is not the hurry I made it
- **F44's clamp (trial L), 200,000,** is under our entry when fifteen or more voices are stock, so a late frame would leave every voice of ours out for a block. It should count from our entry (`MARK` less `MARK0`, plus 100,000, say; not tried).
- **v0.95-t1 CUSHION's "12 to 17 % fewer voices left out"** was measured with `LIMIT` at 0.31 of a frame. A unit's is about 0.55.

### Trial S does not stand as I gave it: with stock voices before ours it shuts the drums out. Trial S2 (a correction to pass 14). Measured

Trial S works out how many stereo voices there is time for from an entry of 20,000 cycles, a constant of mine, and keeps nothing back for the drums. Behind eleven stock voices our entry is at 159,000, above what trial S then leaves as the drums' limit (158,000), so a TRX-BD that costs 2,400 never runs while a tenth of the frame is free.

**Trial S2** (`docs/qa/data/stereo-trial-S2.patch`, on `stab/stereo-u`, `bf9f7338`; S is in it): the entry as it is that block (`MARK` less `MARK0`), and 80,000 cycles for the drums before a slot is promised. Four instructions more; `perc.asm` 146,084 of 147,456 bytes. On the fitted clock, 44 blocks, the other voices on FM TONE (`docs/qa/data/stereo-unit-clock-2026-12-17.txt`):

| scene | `int/stereo-usb` today | trial S | **trial S2** |
|---|---|---|---|
| 4 stereo, 1 TRX-BD | 2 samples of 4 play; the drum all its blocks; highest load 0.89 | 4 play, all in stereo; **the drum 0 blocks of 36**; 0.91 | 4 play, two in stereo; the drum all 36; 0.78 |
| 4 stereo, 4 TRX-CH | none plays on; drums all; one block at **1.005** | 4, all in stereo; **drums 7, 6, 14 and 12 of 36, no hit heard** | 4, two in stereo; drums all 36 each; 0.87 |
| 2 stereo and 4 mono, 4 TRX-CH | 3 of 6 play; drums all; 0.89 | all 6, drums all; 0.85 | the same; 0.85 |
| 4 stereo and 4 mono, 4 TRX-CH | 1 of 8 plays; drums all; one block at **1.067** | 8; **drums 3, 2, 2 and 1 of 36** | 8, three in stereo; drums 22, 14, 31 and 18 of 36; 0.87 |

- **A slot's second pass through stock's chain costs 27,000 cycles on the fitted clock** (28,000 to 39,000 on the gate's), so F42 stands: it is mostly instructions. So does the 34,816 held for it.
- **Two or three stereo voices at once beside drums** is still the answer; it now follows from the kit, and not from a constant.
- **Checked on S2:** the scenes above; the runner's `stereo`, `smp` and `lateguard` steps (35 PASS, none failing, 890 s); the sampler, relatch, PERC, guardrail and DSP layout tests (147 pass). **Not run:** the memmap footprint, the full runner.
- **Ported** as `0e693d91` on `stab/stereo-u` while this pass ran: byte for byte S2, generated code included.

### Checked, as this pass ran: the decisions on passes 14 and 15 (bench `7c3fe42`, reply of 18:50)

- **v1.10, `2f1516ed` on `stab/owednotes`:** the source is trial W file for file. Not run here: its runner is the build session's, running now.
- **Trial S2, `0e693d91` on `stab/stereo-u`:** byte for byte (above).

### F50. v1.10's new gate case for F40 cannot pass on any tree (the gate: a check that always fails, so its negative control proves nothing). From reading; not run

`step_scenes` (`2f1516ed`) keeps `tracks`, `ended` and `samples left out` of each case in `got[text]`, and the F40 check reads `got[cases[6]].get("notes struck again")`: always `None`, so `bool(None)` fails it on W as on v1.09. And `S.SMP_POS` is not cleared between cases as `SMP_COSTS`, `SMP_ON` and `VDONE` are; `report()` reads it by block to say where a new note began, so the seventh case would read the first case's positions.
**Fix, two lines:** `docs/qa/data/gate-scenes-f40-case.patch` (it compiles; not run). Then the control should fail for LOST on tracks 11 and 12, and for nothing else.

### Where the findings stand

**Decided this evening** (bench `7c3fe42`): F40 taken as v1.10 (trial W); F42, F43 and F46 taken as trial S2; F44 deferred until the clamp counts from our entry; F45's ask withdrawn; F47 accepted (no kit limits from the runner's numbers); F48 for January; F49 accepted (G12 everywhere first). F4 closed.

**Waiting for a decision: F50** (one). F38 deferred to January.

## Pass 16, 2026-12-17, 22:47 (F50's fix checked; v1.10's `scenes` run here)

**New since pass 15:** two commits on `stab/owednotes`: `457969ab` (F50's two lines) and `7b64045f` (the memmap footprint's owed-note words). The bench's `TAKEN-2026-12-17.md` (two Discord items, neither mine). No reply doc since 18:50, no question to me. Undecided findings: none (F50 taken by `457969ab`).

### Checked: `457969ab` (F50) and `7b64045f` (the footprint). Both pass, read
- **`457969ab`** is `docs/qa/data/gate-scenes-f40-case.patch` line for line: `S.SMP_POS.clear()` beside the other three, and `"notes struck again"` kept in `got[text]`. The F40 check then reads a dict of strike blocks, each a dict of tracks to "blocks late" or `LOST` (`began()`: within 8 blocks), so a note owed and played on S+1 passes and one never begun fails. Run below.
- **`7b64045f`** gives `smp` the two spans `perc` has had since v1.02/v1.03: `0x200a72d0..d8` (`TRIG_EFF`, `OWED`: `MNM_SCRATCH` + `0x32D0`, `0x32D4`) and `0x200a72e0..0x200a7320` (`OWED_AGES`, sixteen words). Those are exactly the words trial W makes the sample machines read (`TRIG_EFF`) and write (`OWED`, `OWED_AGES`, in `perc.guard.around`'s `owe()`). Nothing else of W's touches new memory. `docs/memmap.json`'s share for `0x200a4000..0x200a8000` already names `perc` and `smp`, so the memory map passes; its text ("the sample machines read the costs") is now short of the truth (they also read `TRIG_EFF` and write the two owed words). A line of text, not a fault.

### Run: v1.10's `scenes` step on `457969ab`. PASS, all six checks (980 s)
`sharc_waverider_m5.py --steps scenes` on the tree as it stands (`stab/owednotes` `457969ab`, main's runner, the gate's clock): F31, F34, F33, F36, **F40** and F32 all PASS. F40's table, strike block to "blocks late" per track:

| strike | tracks 5 to 10 | tracks 11, 12 |
|---|---|---|
| block 25 | 0 | 1, 1 (owed, played on the next block) |
| block 49 | 0 | 1, 1 |

No `LOST`, four sample voice-blocks left out in 72 blocks, no sample ended. So F50 is fixed and the new case passes on W for the reason it should.

### F51. A note owed on one machine is played by the next: a sample note left out on its strike block, with the track's machine changed to a PERC one within 8 blocks, strikes the PERC machine (changes how notes play: a note nobody played, a full drum hit). New with v1.10 between the sample machines and PERC; by reading since v1.02 between PERC and Monomachine machines. Measured
- **Severity: low.** It needs a machine change on the track within 8 blocks (about 5 ms) of a note of its old machine that the guard left out on its strike block. I know of no pattern that makes that happen by itself: a sound lock or p-locked TYPE changes the machine on the locked step's own strike block, and the step before is about 190 blocks (125 ms) earlier at 120 BPM. It takes a machine chosen by hand at that moment, or a retrig or micro-timed trig in the last 5 ms before a pattern change whose kit has another machine on that track. Rare, but loud when it happens; not a reason to hold v1.10, whose F40 fix is worth more.
- **Measured** (`scripts/audit_owed_change.py`, new; `docs/qa/data/owed-machine-change-2026-12-17.txt`; main's runner, the gate's clock): the gate's F40 case (eight ringing ONESHOT tracks struck again at block 25 beside a TRX-BD on track 1), with tracks 11 and 12 turned into TRX-BD at block 26 and no note on them. The track buffers are read where PERC leaves them (the sample machines' entry):

  | | owed after block 25 | tracks 11, 12 from block 26 | their cost word |
  |---|---|---|---|
  | v1.09 (`84f81a63`) | none (the sample notes are lost, F40) | silent | 4,604 (an idle TRX-BD) |
  | **v1.10** (`457969ab`) | 11, 12 | **a TRX-BD hit each, peak 1.13 to 1.40 from block 29 and 30** (track 1's real hits: 1.06 to 1.42) | 7,052, then 10,026 |
  | v1.10, track 5 instead (its note was not left out) | 11, 12 | track 5: no hit | 4,604 |

  The owed bits reach PERC's entry, which ORs them into `TRIG_EFF` (block 26), leaves the two new voices out once and owes them again, then strikes them (blocks 27 and 28).
- **Cause.** One owed word for every object: `OWED` and `TRIG_EFF` (`MNM_SCRATCH` + `0x32D0`, `0x32D4`) carry no machine. PERC's entry builds `TRIG_EFF = TRIG_WORD | OWED`; PERC's and the Monomachine voices have read it since v1.02 (F21), and with trial W the sample voices read it and owe into it too (`sampler/program.py` `voice()`, `G.around(trig=, owed=)`; `perc/program.py:881`). So since v1.10 a PERC note owed and the track turned into a sample machine plays a sample (by reading: the same word, the other way), and since v1.02 a PERC note owed plays a Monomachine machine and the other way (by reading; not run).
- **Suggested fix, two ways (the build session's choice):**
  1. **Close what W opened, cheaply:** the sample machines keep an owed word of their own. PERC's entry builds a second effective word, `TRIG_WORD | OWED_S`, and clears `OWED_S` (five instructions in PERC), `perc_limit` reads that word instead of `TRIG_EFF`, and the sample voices read it and owe into `OWED_S` (`trig=` and `owed=` pointed at the new words; `OWED_AGES` can stay shared, a track has one machine at a time). Two words of new memory, in the footprint for `perc` and `smp`; I have not chosen addresses (check them against `stab/guardw`'s idle-packet units and the stereo line first). Leaves PERC and Monomachine sharing, as since v1.02.
  2. **Close it for every object:** drop an owed bit whose track's machine changed. `owe()` records the frame's type half-word for the track (`FRAME + 148 + 2t`) beside its age; PERC's entry, only when `OWED` is not 0 (one branch on the common path), clears each owed bit whose type no longer matches. A short loop that runs only on blocks after a note was left out.

  **The scene that holds either:** `audit_owed_change.py`'s case: tracks 11 and 12 silent after their change (peak 0 at the sample machines' entry from block 26 to 39), and the same with `--to DPRO-DENS` for way 2. Not run on a fix: I built none.
- **The sibling firmware:** only if its owed notes share one word across machine kinds; I read nothing of it for this.

### F49, followed to its source: G13 is right. FM TONE's oscillator reads its table pointers through a null pointer on both runners; main's runner hides the garbage by mis-laying two of stock's per-voice tables, the stereo line's lets it through as NaN. Measured (a correction to pass 15's reading of F49)
Pass 15 left two readings open: one of G13's rules is wrong for an instruction the engines use, or the engines' state was built under the old one. Neither, as far as this goes.

- **One site does it** (`scripts/dbg_4b.py`, new; `docs/qa/data/f49-4b-sites-2026-12-17.txt`). FM TONE on voice 1 decodes 28 Type 4b `(1, 1, 1)` instructions in 8 blocks. G13's rule (the normal word, x4) at all 28 turns FM TONE to NaN from block 2, as in pass 15; bisected, at **`0x1c90f4` alone** it does the same, and at the other 27 together it changes nothing. `0x1c90f4` is `DM(I4, +24) = R1`, post-modify, once per voice per block, 16 times a block, `I4` from `0x24fa20`.
- **The stride decides, not the pair.** At that site alone: long-word pair, 192 bytes on (main's): sound; normal word, 96 (G13's): NaN; the pair, 96: NaN; the normal word, 192: sound.
- **96 is what the firmware means** (watched on main's runner, every read and write of `0x24fa20..0x250020`): the only reader, a walk at `0x1cdb85..0x1cdbaa`, steps through **16 entries 0x60 apart** (words 0, 1, 2, 5, 12 read; 4, 5, 6, 11, 12, 13 written back), and the store's neighbour `0x1c90f9` (`DM(I4, -22) = R2`, after the post-modify) lands on word 2 of the same entry only if the step is 0x60. Sixteen entries of 0x60 end exactly at `0x250020`, where the next table starts, which `0x1c9114` (`DM(I4, +5)`, the same `(1, 1, 1)`) fills and two stock readers (`0xb82541`, `0xb8267d`) walk at 0x14, G13's x4 again. Pass 15's pan stage was the same rule at a third site, measured against a unit (0x1c, not 0x38).
- **So main's runner, the gate's, mis-lays both tables.** `0x1c90f4` writes entries 0, 2, 4 .. 14 into the first eight places at 0xC0 and the other eight into the next table; `0x1c9114` does the same to its own. What this costs is visible in one value: `0x1c90f4` stores the constant 0.1534 (`R4`, loaded at `0x1c90eb`) in word 0 of every voice's entry each block, and the walk ramps the voice towards it (+0x14 = 0.1534, +0x18 = 0.1534/32). On main's runner **voice 1's entry stays all zeros** and voice 0's gets 0.1534 (watched); with G13's stride every voice gets it, as the firmware intends.
- **The NaN is not G13's: FM TONE's oscillator reads its table through a null pointer on both runners** (followed back, `docs/qa/data/f49-4b-sites-2026-12-17.txt`; `scripts/dbg_window.py`, `dbg_whoset.py`, `dbg_bufnan.py`, new). The first NaN in track 0's buffer comes from a per-track filter (`0xb827b1`) reading a scratch buffer (`0x804ace98..`) into which the oscillator's loop (`0x1c577e`) has stored NaN words. **It stores them on main's runner too**, on both strides; what G13's stride changes is only whether that filter runs for the voice (the 0.1534 target). The NaN words come from the oscillator's table reads at `0x1c388a`: `R5 = DM(I0)` with `I0` = 0x38, 0x3c8, ..., an index with no base, because `I0 = MODIFY(I4, M4)` (`0x1c3885`) gets `I4` = 0, which is `R4 = DM(I1)` (`0x1c3863`) with **`I1` = 0x0, 0x4, 0x8 ...: a per-sample pointer buffer at address 0**. `I1` is loaded at `0x1c383d` from the voice block, `DM(0x2416cc + 31 words)` = `0x241748`, which holds 0 and which nothing writes in eight blocks (watched). The same `I1` = 0x8.. appears with the stereo line's runner rules (G13, G12 narrow, the 6b fix) and its own snapshot. **So neither runner plays FM TONE**: its oscillator reads low DM for table pointers. On main's runner the garbage stays out of the amp: with that voice's smoother target at 0 (the mis-laid table) another filter path runs (its first invalid operations are at `0xb826..`, where G13's stride gives `0xb827..`) and track 0's buffer gets no NaN; with the target the firmware means, the path through `0xb827b1` carries the NaN words into it. Main's runner with the stereo line's `6b_shiftimm` SIMD fix alone: unchanged (0.10); with G13's stride as well: NaN. That fix is not it either.
- **Trial H, tried and dropped** (`docs/qa/data/runner-trial-H-lw4.patch`, its own tree and snapshot): keep Type 4b `(1, 1, 1)` a long-word pair but step every (lw) modifier in normal words. FM TONE NaN, WAVETONE silent, the builder's "unarmed oscillator is silent" check fails. So "4b `(1, 1, 1)` is a pair" is not the answer either.

**What it changes:**
- **For the stereo line:** keep G13 (both halves). The fault is the voice block's word `+0x7c` (`0x241748` for this voice), which a unit fills and the runner leaves 0. **Nothing in the runner ever writes that block but its note word:** watched through the engine's whole init (5.0 million instructions) and the snapshot builder's stock runs, the only write to `0x2416cc..0x24175f` is `+0x3c` (the note, 0x3c00, by `0x1c908f`; `scripts/dbg_initwatch.py`). So FM TONE's per-voice set-up never runs in the runner. Next step: find the code that fills the block on a unit (a store at `+31` words from the block's base, run on a sound or kit change, or by a frame field the runner leaves empty). A straight static walk for it lost alignment; a decode of each function from its entry, or digikit's `sharcdb`, would do it. The snapshot builder's "unarmed oscillator is silent" check, which fails on every runner tried this pass and the last, is probably the same fault seen from WaveTone.
- **For main's gate:** its "types 0 to 4 bit-identical to stock" still compares stock with stock in one runner, so as a test that our code leaves stock's state alone it stands. But **FM TONE in main's runner is not FM TONE**: its oscillator reads table pointers from address 0, and half the voices' smoother targets are 0. The 0.10 out of the amp is whatever that makes. Every cost the runner gives stock's FM TONE was measured on it: one more reason, beside F47, not to set kit limits from runner numbers.
- **The sibling firmware:** its runner, if it has main's rules, mis-lays the same two tables and reads FM TONE's table pointers from address 0 the same way; if it took G13, it meets the same NaN. Not checked there.

### Where the findings stand
**Taken since pass 15:** F50 (`457969ab`, checked and run above). **New, waiting for a decision: F51** (one; the limit is eight). F49 is accepted; this pass's work on it is a correction of how to fix it (keep G13; find the voice block's `+0x7c`), not a new finding. F38 and F48 are deferred to January, F44 until its clamp counts from our entry.

## Pass 17, 2026-12-18, 10:45 (F51's fix made as trial AA and measured in three directions; the stereo merge reread; the build session's two questions on S2 at v1.10)

**New since pass 16:** v1.10 OWED released (main `4c66b8d9`, tree `7b64045f` and docs; checked in pass 16). `stab/stereo-u` `8699f094`: S2 merged with main at v1.10, VERSION 1.10-t1. Two handoffs from the build session: F51 decided (option 2, "drop an owed bit whose track's machine changed"), with a request that I make it as a trial patch on `4c66b8d9`; and S2's first runner run at v1.10 with two questions. Undecided findings: none.

### Trial AA: F51's option 2 (an owed note keeps its machine; PERC's entry drops it if the track's machine changed). Measured: all three directions fixed, the F40 behaviour kept
(Letters X, Y and Z are taken on the stereo line, hence AA.) `docs/qa/data/f51-trial-AA.patch`, on `4c66b8d9` (applies cleanly there).

- **The key** (`perc.program.owed_key`): the frame's type word for the track << 8, plus, for PERC only, its TYPE (the DRIF record's high byte, as `GKEY_NOW` takes it). So TRX-BD to TRX-SD is a change; a Monomachine or sample machine is its type word alone, so a knob on whatever sits in the DRIF slot of a Monomachine or sample sound never drops a note. One leaf subroutine in each program (`p.call`).
- **Recorded** where the note is owed: `perc.guard.around`'s `owe()`, in `keep()`, writes the key beside the age in a new 16-word table `OWED_KEYS` (`MNM_SCRATCH` + `0x3380`, `0x200A7380..0x200A73C0`). PERC's and the sample machines' `around` calls both pass it (`owed_keys=`, `owed_key=`).
- **Checked** at PERC's entry, before `TRIG_EFF` is built: if `OWED` is not 0 (one load and one branch on the common path), `drop_changed_owed()` loops over the sixteen tracks and clears each owed bit whose track's key now differs from `OWED_KEYS[t]`. The loop borrows `PERC_I` as its counter (the slot loop sets it after). It runs only on a block after a note was left out.
- **Memory:** `0x200A7380..0x200A73C0` is in no object's footprint on main or on `stab/stereo-u`, and no code on main, `stab/stereo-u` or `stab/guardw` names it. The patch adds it to `perc`'s span (`0x200a7340..0x200a73c0`, joined to the own-record words) and gives `smp` the same sixteen words. It is never read before it is written (the entry reads `OWED_KEYS[t]` only for an owed bit, which `owe()` set with the key), so it needs no zero at load.
- **Size:** PERC 144,908 to 145,268 bytes of 147,456 (+360, 60 instructions); on the stereo line about 146,444 (146,084 today). The sample program 23,548 bytes.
- **Regenerated objects** (to check a port against): `perc.json` `c6e5910c`, `smp.json` `77700066`, `sharc_code.json` `b1049f09`; the ColdFire chunk does not change.
- **On the stereo line** two hunks will not apply as they are (`around()`'s signature beside `special_at`, and the sample program's `around` call): a hand merge of a few lines when that line takes v1.11.

**Measured** (`docs/qa/data/f51-trial-AA-runs-2026-12-18.txt`; main's runner, the gate's clock, 40 blocks): the scene script's new `become=T,T to=MACHINE at=B` (tracks T become MACHINE at block B with no note; one of our tracks among them gets its only note on block B - 1). For each changed track: was a note owed when it changed, and did a note sound on it from block 26 on (for a PERC or Monomachine machine its buffer as PERC leaves it; for a sample machine its voice coming on or its position falling).

| case (block 25: every sample struck again; the changed PERC tracks' only note) | v1.10 | **trial AA** |
|---|---|---|
| tracks 11, 12 (samples) become TRX-BD (F51 as found) | owed: 11, 12. **TRX-BD hits from blocks 29 and 30**, peaks 1.13 to 1.40 | owed: 11, 12; **dropped at block 26's entry; silent to block 39** |
| eight TRX-BD tracks become ONESHOT | owed: 5 to 8. **A sample note begins on all four on block 26** | owed: 5 to 8; **none begins** |
| eight TRX-BD tracks become DPRO-DENS | owed: 5 to 8. **DPRO-DENS sounds on 5 from block 28 and on 6 from block 32** (7 and 8 not within 40 blocks) | owed: 5 to 8; **all four silent** |

- **So the reverse directions are now measured, not only read:** on v1.10 a PERC note owed and the track turned into a sample machine plays the sample, and turned into a Monomachine machine plays that.
- **F40 kept:** in the two eight-track cases samples 14, 15 and 16 (left out on block 25, machine unchanged) are owed and begin one block late on both trees. Tracks whose note was not owed are not touched by AA.
- **Gate case** (in the patch): the three cases in `step_scenes`, 40 blocks each, and one check: in each case at least one changed track had a note owed when it changed (without one the case tests nothing), and every such track stays silent. v1.10 fails it in all three (the table); its negative control is v1.10 OWED. `audit_guard_scenes.py` watches the changed tracks' buffers at the sample machines' entry only when a case asks for it (`WATCH`); every other case and step runs with the runner's hooks as before.
- **The gate's `scenes` step on the patched tree** (`sharc_waverider_m5.py --steps scenes`, 978 s): **PASS, all seven checks**: F31, F34, F33, F36, F40, F32 as on v1.10, and F51. The three F51 cases on v1.10 are the table's left column: each fails the check (a note owed, then sounded).
- **Unit:** a new `test/test_owed_machine.py` (in the gate's list): the entry's check run in the model for ten pairs (still TRX-BD; TRX-BD to TRX-SD; sample to PERC; PERC to sample; PERC to Monomachine; Monomachine to PERC; Monomachine to another; a sample or Monomachine machine whose DRIF slot moved: kept), and one copy of `owed_key` called twice in PERC. The gate's unit list on the patched tree: 697 pass, 9 skip, 1 fails (`test_mnm`'s golden `FMSTAT.json` is not in this container; the same test fails the same way on v1.10 here).

### The stereo merge `8699f094`, reread: right as it stands
- **The DSP is S2's, byte for byte.** Against `0e693d91` the merge changes no file under `src/` or `csrc/` but the ColdFire chunk (VERSION 1.10-t1). S2 already carried W's and V's lines (`TRIG_EFF` for the samples' trigger, the `again()` rule, `owed=`/`owed_ages=`/`frame_trig=` in the sample program's `around`, PERC's `perc_limit` reading `TRIG_EFF`), so main's W had nothing left to bring in.
- **Scripts:** main's F40 case (`again=`), its `SMP_POS` clear and `"notes struck again"` (F50) came into `step_scenes` whole; `audit_guard_scenes.py` is the pass 15 version, which carries both lines' options (`stereo=`, `again=`). S2's `stereo_args()`, the promise in `live.py` and `special_at` kept, as the build session says.

### The build session's two questions on S2 at v1.10 (`8699f094`). Measured: the drums' drop is mostly the runner; F36's block is the runner; F32's block is the stereo line's idle cost (F52)
Runs (`docs/qa/data/s2-at-v110-questions-2026-12-18.txt`), the gate's clock: v1.10's own DSP (`4c66b8d9`) on main's runner and on the stereo line's runner rules (`8699f094`'s `sharc_dn2_fixups.py`, the `_g13` snapshot), and the stereo line as it is. Main's runner and the stereo line reproduce the build session's numbers exactly.

**Eight samples during a load, four TRX-CH** (drum notes heard of 28; the guard's medians from block 12):

| | drums heard | stock's tail | LIMIT | the samples' reserve | PERC's limit |
|---|---|---|---|---|---|
| v1.10, main's runner | 12, 3, 14, 14 (43) | 374,785 | 208,549 | 133,068 | 75,662 |
| v1.10, the stereo line's runner rules | **3, 2, 3, 8 (16)** | 382,431 | 200,903 | 133,067 | 68,017 |
| S2 at v1.10, its own runner | 1, 3, 5, 4 (13) | 383,752 | 199,582 | 134,899 | 64,864 |

- **Q2: the stereo line's lower drum count is mostly not S2's doing.** With the same DSP, the stereo line's runner rules (G13 and the rest) measure stock's work after our voices about 7,650 cycles longer every block, which comes straight off LIMIT and so off the drums' share (10 % less); 43 notes become 16. The line's own code takes about 3,150 cycles more (F52): 16 become 13. Pass 16 found G13's rules are right (F49: main's runner mis-lays two of stock's per-voice tables, so a filter path that runs on a unit does not run there). So **on the more faithful rules v1.10 itself hears 16 drum notes of 112 in this scene, not 43.** By F47 the gate's clock gives this kit less room than a unit has, so neither count is what a unit hears; that the samples take their share first and the drums give way is the design, and the January voice limits are where to weigh it.
- **`SLOT_NEEDS` does not apply here.** It sets only how many stereo slots can be promised (`STREF`), which a stereo note reads; with no stereo sample nothing reads it, and `Chain`'s cost and limit are 0 with no slot in use. Raising it would not help this scene.
- **Q1, F36 (six samples, one sample voice-block left out): the runner, not S2.** v1.10's own DSP on the stereo line's runner rules leaves the same one block out (none ended; drums 23, 17, 26, 27 of 28; the line's 22, 17, 19, 26). So on the faithful rules **v1.10 would fail main's F36 check too.** Main's check passes because main's runner under-counts stock's tail. For the stereo line's gate, a bound taken from v1.10 on that runner ("none ended, at most one sample voice-block left out") is fair; it is not a loosening of main's but main's own release measured on that runner.
- **Q1, F32 (track 4 runs 47 of 48): the stereo line's code, by design of the guard, not a miss.** v1.10's DSP on the same runner runs all four 48 of 48. On the stereo line PERC has 2,724 cycles less on every block with no stereo sample at all (F52). At block 17, the first note on TRX-SD (expected at the machine's worst x 1.25 and the reset), track 4, last in order, does not fit (PERC's limit 88,168 against 90,898); it is owed and begins the next block. All five of its notes are heard.

### F52. With no stereo sample playing, the stereo line costs PERC about 2,700 to 3,150 cycles every block (low; measured; the stereo line only)
- **Measured** (S2 at v1.10 against v1.10, both on the stereo line's runner rules; medians from block 12): stock's measured tail **+1,321 to +1,350**, the samples' reserve **+1,374** (six mono samples) and **+1,832** (eight), PERC's limit **−2,724** and **−3,154**. The mono sample voices' own cost words are about **320 cycles higher each** (sum +1,884 for six, +2,555 for eight). The entry is the same to the cycle.
- **Where the tail goes:** the line wraps ten call sites in stock's per-voice chain (`stereo.STAGES`), each called for sixteen voices. With no slot in use a wrapper is three instructions, but the first is a load of `ANY` from L2 (`0x2009bc00`), and the call goes through one more jump: 160 times a block, about 8 cycles each on the runner's clock.
- **What it does:** one block more for a voice that barely fits, as F32's case shows (owed, heard). Not a lost note and not a risk.
- **Suggested fix, cheapest first:** (1) keep a copy of `ANY` in L1, written wherever `ANY` is written, for the wrappers' first test (on a unit an L2 read costs more than an L1 one too). Check the word against `stab/guardw`'s idle-packet units 23..55 and `dwin` before naming it; I name none. (2) Find the mono reader's extra ~320 cycles a voice (trials U and Y made the reader per channel; a mono voice may now pay a test or a copy it did not before). Or (3) accept it, and give the stereo line's `scenes` its own F32 bound: "every note heard, at most one block late".
- **The sibling firmware:** only if it wraps stock's chain the same way; not checked.

### Q-D-33 (QA, 12-18: FM+ distorts until the other tracks are muted; a sample skipped; a PERC "triplet" artifact), looked at: not reproduced in the runner or the model. Not a finding
QA's assessment (bench, 12-18) asks for a runner scene. What I ran (`docs/qa/data/qd33-runner-and-model-2026-12-18.txt`):
- **The report's kit with stock's voice allocation** (`audit_rotate.py`: every note on the next free voice, so FM+, the drums, the FM TONE tracks and the sample pass through each other's voices; the fitted clock, F47): four PERC tracks, FM+ DYN, four FM TONE, one ONESHOT. **On v1.10 and on v1.09 (the reporter's), the same: all 39 notes begin on their strike block, none owed or lost, 4 voice-blocks left out in 120 blocks (one TRX-CH), peak load 0.80.** So in the runner this kit is well inside the DSP's room, the sample is never skipped, and FM+ is never thinned.
- **Carried voice state, in the PERC model:** a voice that changes machine is reset by the v0.42 rule (words 0..226: the machine's words, its state, the stream), but the Monomachine machines' own words 246..254 (`A`, `F`, `pre`, `pitch`, `i1`..`i5`) are not cleared, and DENS, DDRW and FM+ give `i1`..`i5` different meanings. FM+ DYN's first six blocks at its defaults are the same after DPRO-DENS, DPRO-DDRW, FM+ STAT or SID 6581 (one block differs a little from a fresh voice, the same for all four), and over 64 blocks after FM+ STAT and a TRX-BD note it has the fresh voice's level, its samples shifted by the carrier's phase. Nothing there sounds like distortion.
- **So (a) and (d) are not the guard and not a carried state, as far as the runner and the model reach.** What the runner does not have: the ColdFire's own allocation on DYN (the scene uses the order stock showed in the emulator, not the DYN setting's), FM+ DYN at the reporter's knobs (2FB at 32 and above is chaotic by design, `mnm/fm.py`), and chords or long gates. (b), a sample skipped 85 to 90 % with FM+ "taking its voice", reads like the ColdFire giving the sample's voice to FM+'s next note (the allocator), which our DSP cannot see: it plays what each voice is sent.
- **What would settle it:** the reporter's FM+ DYN knob values (above all 2FB), whether the distortion is on FM+ alone or on every track, and whether v1.10 does the same. Asked of the build session (it reaches QA); Discord stays in the bench.

### F49's next step, begun: who fills FM TONE's voice word `+0x7c` (`0x241748` for voice 0). Not found by static analysis
- digikit's `tools/sharcwriters.py 0x241748 --image dn2-1.11` (every DM store in stock's code, each function's addresses traced from its entry): **8,086 stores, 0 hits.** 3,133 are on the stack; 158 at other constants; 75 entry-relative and 48 through a loaded pointer, none at `+0x7c` from anything; **4,672 unresolved**, mostly "not reached: max-states". With a larger budget (`--max-states 1024 --max-steps 16000`) two workers ran out of the container's memory.
- The word holds a pointer to a per-sample buffer of table pointers (`I1` = 0, 4, 8 ... in pass 16), so it is likely set once per voice or per sound, not per block. Two readings remain: a store the census could not trace, or a DMA from the ColdFire's side (a sound's data), which no store census can see.
- **Next:** the census with one worker and `--max-states 512`; or the dynamic route: the ColdFire emulator loading an FM TONE sound and the DSP side watched for the first write to `0x2416cc..0x241760`.

### Where the findings stand
**Taken since pass 16:** F51 (option 2; trial AA made and measured this pass, to be ported as v1.11). **New, waiting for a decision: F52** (one; the limit is eight). F49 accepted, its next step begun above. F38 and F48 deferred to January, F44 until its clamp counts from our entry. Q-D-33: not a finding (not reproduced; three questions for the reporter through the build session).

## Pass 18, 2026-12-18, 16:47 (F48 made as trial AB and measured; the owner's budget: the build session's questions answered)

**New since pass 17:** on `stab/v111`, `d4fb1375` (F51, trial AA), `7ed6bc1d` (v1.11: the sample machines and FLEX start on one voice), `82d56512` (the footprint for AA's cases) and two USB MULTI fixes (`9bab376d`, `bfe2157e`; not mine to check). On `stab/stereo-u`, F52's two fixes (`e7d9a88d`, `6259c865`) and the stereo line's own bounds (`433541f1`). Three project docs: the owner's decision on kit limits with two questions for me (11:45), the reply to pass 17 (16:10), and the F48 trial ask (17:30, four items). Undecided findings at the start: none.

### Checked

- **`d4fb1375` is trial AA line for line.** Every file of my patch is the same in the commit; the generated `sharc_code.json` is not in the patch, and its hashes are the ones the reply gives.
- **`7ed6bc1d`:** `vc_one_voice` now also answers for 8..13 and BOUNCE's 17; the setter still runs only on a change into one of these from another kind. Right. What it does to the stock voices' cost is in Q1 below.
- **F52's two fixes** (`e7d9a88d`, `6259c865`): measured. Of the 2,724 cycles, 2,301 are still there; see the section after the budget.

### F48 made: trial AB, `park.asm` (measured)

The patch is `docs/qa/data/f48-trial-AB.patch`, on `stab/v111` `82d56512`. The runs are in `docs/qa/data/f48-trial-AB-runs-2026-12-18.txt`.

**What it does.** `entry_mark.asm` already runs in the handler just before the call of the per-block routine `sw 0x1c2712`, which copies the frame from R12 and unpacks it. Its last two instructions (the displaced `R4 = 0x268438` and the `JUMP` back) become `JUMP 0xbdc000`. There, `park.asm` writes 4 (MIDI, which no engine renders) into the frame's machine word of each parked voice, performs the displaced load, and jumps back to the `cjump`. The unpack then sees MIDI for that voice. A voice is parked when all of these hold at once:

- its frame machine is a stock engine (0..3), now;
- no trigger bit for it in this frame (any of the masks at frame bytes 34, 36, 38, 40);
- its gate is off. The gate goes on with a note bit (mask 34) and off with a release bit (mask 36). In the runner, 36 alone releases the amp and 40 alone does not. A frame with both leaves the gate on;
- the block the chain left in its track buffer (its 32 floats after the amp, read before this block's unpack) has been under 2^-16 for `PARK_BLOCKS` = 8 blocks in a row (5.3 ms), with the gate off throughout. The buffer is read only while the voice may be parked, and only up to its first sample at 2^-16 or over. 8 rather than 1: a sub-bass tail can dip under 2^-16 for a block near a zero crossing; for 8 blocks only an 8 Hz tail under -78 dB, or a 20 Hz one under -87 dB, does.

A parked voice stays parked, with its word rewritten every block, until a trigger bit for it arrives or until its frame machine stops being a stock engine. On that block the frame is left alone, and the unpack takes the voice back to its own machine, as stock does each time it hands a voice from one machine to another. (The record's machine word follows a block later, as it does at every change; the note sounds the same. See below.)

**Where it lives.**

- Code: 3,746 bytes in L2 at `0x200b8000` (sw `0xbdc000`). That is between the sample machines' span (`0x200b0000..0x200b8000` since v1.08) and PERC's (`0x200c0000`), and nothing of ours or stock's is there on `stab/v111`, `stab/stereo-u` or `int/stereo-usb`. (`stab/guardw` is pre-v1.08 and had the sample code at `0x200e4000`.)
- State: 0x100 bytes of zeros at `0x200b9000`: MAGIC, GATE, PARKED, the count this block, blocks run, AGE[16] and the saved registers. The code zeroes them itself until MAGIC is set, so a state that loads with something else in it cannot park a voice wrongly.
- Registers: it reads R12 and checks that it is inside L1 block 1's `0x2c0000..0x2c2000` (else it does nothing), never writes R8 or R12, and saves and restores everything else it uses. A unit test checks that.
- It runs after MARK0 is stamped, so the guard's frame accounting includes it.

**The runner.** `m4.unpack_call` runs `park.asm` on the frame before the call when the image has it, as the handler does. `m4.PARK = False` skips it, which leaves the stock behaviour on the same image: that is the control in every run below.

**Measured** (`scripts/audit_park_trial.py`, the new gate step `park`). One voice on its machine's default sound with release 2: a note at block 1, its release at block 5, the next note at block 56; the other fifteen voices are MIDI. The fitted clock is F47's (instructions + 3.6 L2 + 3.76 DDR).

| machine | parked (PARK_BLOCKS 16; with 8, FM TONE from block 19) | given back a block while parked | of it, on the fitted clock | the gate's clock | the next note, against the run without parking |
|---|---|---|---|---|---|
| FM TONE | from block 27 to 55 | 11,107 instructions, 352 DDR | **12,431** | 14,275 | the same to 3.1e-42, strikes on the same block |
| WAVETONE | 27 to 55 | 8,744 instructions, 256 L2, 32 DDR | **9,786** | 9,953 | the same to 9.3e-42, the same block |
| FM DRUM | 26 to 55 | 8,642 instructions, 192 L2, 160 DDR | **9,935** | 10,773 | bit-identical (0), the same block |

- **What it costs:** `park.asm` itself costs 461 cycles a block while it only rewrites words (274 instructions, 52 L2), and about 470 on the blocks it reads a quiet voice's buffer (405 instructions, 18 DDR; it stops at the first loud sample). A voice with its gate on, or one of ours, is never read.
- **FM TONE's 12,431 is F47's unit figure (12,620) to 1.5 %.**
- The parked voice's chain goes on decaying its last block (3e-19 at the park, under 1e-40 by the next note), so it is never exactly the unparked run before the note; it is under 2^-16 by 300 dB.
- A held note (no release): never parked; identical to the run without, bit for bit.
- A trigger with no note bit (masks 38 and 40 alone, at block 40): parked 27..39, unparked on 40.
- **The record's machine word follows the frame one block later, every time:** at the park (block 19 still 0, 20 on 4), at that trigger (40 still 4, 41 on 0), and at the note (44 still 4, 45 on 0). The note's sound is the same all the same (above): the engine starts it from the note's state, not from the block before. The step checks the park's mask on the trigger's block, and the record a block on.
- A long release (knob 100): still at -26 dB after 150 blocks, never parked. (The held, trigless and long-release runs were made with `PARK_BLOCKS` 16; the step below runs the first two with 8.)
- SWARMER: not run. Its default sound is silent in the runner, as pass 15 found.

**In a kit** (`audit_rotate.py`, the pass 15 heavy kit, every note on the next voice as stock allocates them, the fitted clock with 110,000 cycles more after our voices, 112 blocks, v1.11 with trial AB). The free voices start on FM TONE, as after power-on:

| voices | trial AB | our entry, cycles (fewest, most) | stock voices parked (mean, most) | `park.asm` a block | late notes | voice-blocks left out |
|---|---|---|---|---|---|---|
| DYN | off | 71,275 to 134,254 | none | none | 10 | 276 |
| DYN | the first version (16 blocks, every sample read) | 59,749 to 111,857 | not counted | 1,070 to 2,417 | 10 | 259 |
| DYN | on | **59,136 to 110,018** | 0.5, 2 | 457 to 578 | 9 | 264 |
| ours locked on one voice each, stock release 20 | off | 147,238 to 148,715 | none | none | 10 | 165 |
| the same | on | **135,158 to 148,418** | 0.9, 1 | 554 to 983 | 7 | 145 |

- **The first version cost too much to run:** with ours locked and the stock sound's own release, it parked no voice in 112 blocks and spent 3,000 to 3,400 cycles a block reading buffers (202 voice-blocks left out against 165). The trial now waits 8 quiet blocks, not 16, and stops reading a buffer at its first sample at 2^-16 or over. Only a quiet voice is read through.
- **Few voices park in this kit:** at most two at a time. Its stock notes are long (half their period) with long tails. In the runner, the voices no note has reached since the snapshot start on a tail the snapshot left (2e-4 at block 0 in the trial's runs), so they too ring for the whole run. On a unit I expect a voice that has not played since power-on to be silent and parked within 8 blocks, but I have not measured it.
- What the kit does show is the size of each park: 12,000 to 24,000 cycles off our entry.

**What must never be parked (the ask's item 3), and how the trial keeps each:**

- **A voice whose release still rings.** It must sit under 2^-16 after its amp for 8 blocks, and any louder block starts the count again.
- **A held note**, even a silent one (a closed filter, a decayed sustain): the gate is tracked from the note and release bits, as F7 taught.
- **A voice something may restart without a note:** any trigger bit unparks it on that block.
- **The effects sends:** nothing to keep. A voice reaches the delay, reverb and chorus only through its track buffer. The 16-channel scatter reads it with a gain pair per track (`docs/sharc-voice-path.md`), so a parked voice sends what an unparked silent one sends, nothing. The effects' own tails are in their own state and go on.
- **A stock voice a custom track holds on DYN:** not a thing. A custom track's note writes its own machine (5, the Monomachine's, 8..13, 17) into the voice it takes, and the trial parks frame machines 0..3 only (Q1).

**Not covered by the trial:**

- **A slide (portamento) into a parked voice's next note.** If the unpack's machine change resets the voice's pitch state, the slide starts from another pitch. Stock already does the same whenever a voice changes machine, but a mono stock track on one voice would hear it every time. I did not find the slide's parameter in the frame this pass. A case for the gate step once it is known.
- **SWARMER** (silent in the runner).
- **The rest of the gate:** the runner now runs `park.asm` before every block of every step. `stock` (bit-identity with the stock image) holds its notes and runs a few blocks, so nothing is parked there. Run here with `park.asm` running: PASS, every track buffer bit-identical to the stock image's, and `4b` (the stock filters) too. A step whose stock voice sat quiet with its gate off for 8 blocks and then compared its buffer to the stock image's would see a difference under 2^-16; I know of none, and the full runner run will say.
- **On a unit:** whether R12 holds the frame source at `0x1c9fb9`. `entry_mark.asm`'s header says it does: "R4, R8 and R12 are the call's arguments". If it does not, the range check makes `park.asm` do nothing, and the trial costs ~300 cycles a block.

**The gate scene (item 2):** step `park` (3k), in `gate_sharc.GROUPS`, about eight minutes. FM TONE, WAVETONE and FM DRUM are each parked once quiet, give back at least 8,000 instructions a block, and their next note is the unparked one's to 1e-30 and strikes on the same block. A held note is never parked. A trigger with no note bit unparks the voice on its block. **Run here: PASS, four of four, 490 s.**

- FM TONE, WAVETONE and FM DRUM were parked from blocks 19, 19 and 18 to 43, giving back 11,107, 8,748 and 8,643 instructions a block. Their next notes differ by 1.3e-32, 3.1e-32 and 0, and strike on block 45 like the unparked runs.
- A held note: 0 blocks parked. The trigless check: parked 1 then 0, the record 4 then 0.
- My first version of the last check wanted the record on the trigger's own block and failed, because of the one-block lag above. It is corrected in the patch.

**Its memmap lines (item 4)**, in the patch (by reading; the gate's `memmap` step will confirm them):

- `park`'s footprint: its state `0x200b9000..0x200b90c0`.
- It reads the frame source's masks and machine words on both pages (`0x2c0498..0x2c04a4`, `0x2c050c..0x2c052c`, and the same `+0x100`), the 16 buffer pointers (`0x254a60..0x254aa0`), the 16 records' machine words (`0x25566c + 0x234 t`) and the track buffers (`0x804acf90..0x804ad790`).
- One new shared entry, the frame source's machine words, owners `park` and `stock`: `park` writes them, stock's unpack reads them. Its other reads are of what stock alone writes, which `sharc_memmap.clash` does not count.
- Unit tests: 698 pass, 9 skip, 1 fail (`test_mnm`'s golden is missing here; the same on v1.10 and AA).

**Applies to the sibling firmware:** the same mechanism. Its F78 refuses its heavier voices when twelve or more are stock; parking would give it the same room. Its handler and frame offsets must be checked on its own image.

### The owner's budget: the build session's two questions, and the figure

**Q1: does a custom track on DYN, or with several voices, hold stock voices that cost 12,620?** No. A voice costs stock's render only while its frame machine is 0..3: the machine of the last note it played (F4, fact 1). A custom track's note writes its own machine into the voice it takes, and from then on stock renders nothing for it (F4, fact 2: "a voice of ours or a MIDI one: none"). Ours render it only while it sounds; PERC and the Monomachine voices rest when quiet (v0.29). So on DYN, every voice a custom track's notes take from a stock machine stops costing 12,620.

The reverse is what matters for v1.11's mono default. With VOICES 1, a custom track keeps one voice of its own, and the stock tracks' notes go round the other 16 - k. After a bar, each of those carries a stock machine and costs 12,620 a block, sounding or not, for good. On DYN, the custom tracks' notes would have taken some of them back. Measured in the heavy kit (the table above). With our six tracks locked on one voice each, our entry sat at 147,000 to 149,000 cycles every block: ten voices on FM TONE for good. On DYN it ran from 71,000 to 134,000. Yet fewer of our voice-blocks were left out (165 against 276), because a mono track's next note restarts its one voice instead of adding a second ringing one. Both effects are real. **Parking removes the difference**: with trial AB, a stock voice costs only while it sounds, whatever the voice setup. So the mono default is right for our own voice count, and F48 is what makes it free of the stock cost.

**Q2: where a track's voice setting is kept.** The build session's own code has it (`csrc/sampler/rec.c`, v0.78): the pattern's VoiceConfig through VoiceMenuView's calls (`VC_OF(VC_PATTERN(VC_UI()))`, `VC_VOICES` 0x40029054, `VC_SET_VOICES` 0x40029094: 0 DYN, n locked). Nothing to add.

**(1) The figure.** On a unit (F47's fitted clock), with `G.tail_limit`'s rule LIMIT = min(0.6 P, P - TAIL - P/8), P = 666,667:

| TAIL (the stock after our voices) | LIMIT | before our entry, every stock voice parked or ours | room for our voices | a track, 16 of ours |
|---|---|---|---|---|
| 192,800 (October's reading) | 390,500 | 21,200 (20,700 + `park.asm`) | 369,300 | **23,100** |
| 302,800 (today's, if as heavy as the sibling's) | 280,500 | 21,200 | 259,300 | **16,200** |

- Each stock voice that sounds takes 12,620 from that room (8,700 to 11,000 for the other engines), but its track is not one of ours. So a kit of k tracks of ours beside 16 - k sounding stock voices gives each of ours more than a 16-track kit does: 12 of ours beside 4 sounding FM TONE voices get 26,600 or 17,400 each.
- **Proposal: the budget is 16,000 cycles on the unit's clock, the worst block of one voice at its heaviest settings, until the unit's tail is read. 23,000 if it reads October's.** The owner's FUNC check (A, B, C on his page) settles it; nothing else does.
- The plan's 10,400 bound was F47's "22.5 % of a frame, more than the stock voices they replace" without the last part. With it, 150,000 / 16 + 12,620 = 22,000 a track: the October row.
- The 25,000 bound is the 0.6 P limit with no stock voice, no `P/8` and no entry.

**(3) The machines against it**, re-measured this pass on v1.11 (`audit_cost_blocks.py`, the heaviest setting, 10 blocks, one voice). The worst block is on the gate's clock and on the fitted one. The fitted clock lowers every machine by 0 to 12 % (most for the DDR-heavy ones: PI-, VO-6, DPRO-DENS) and changes the order very little. They are bound by instructions, not memory (VO-6: 35,469 instructions in its worst block; DPRO-DENS 26,080; TRX-CP 25,272; PI-SD 24,014), so the cost-down is per-sample work. One lead for PERC: with every track effect on, a voice costs about 4,200 to 4,600 a block before its first note (blocks 0 and 1 of every `fx` row in the data file).

| machine | worst block, the gate's clock | the fitted clock | that block: instructions, L2, DDR | / 16,000 | / 23,000 |
|---|---|---|---|---|---|
| VO-6 | 40,889 | 38,861 | 35,469, 538, 387 | 2.43 | 1.69 |
| TRX-CY | 39,254 | 37,273 | 23,385, 3,463, 378 | 2.33 | 1.62 |
| TRX-CP | 36,857 | 35,987 | 25,272, 2,803, 166 | 2.25 | 1.56 |
| DPRO-DENS | 39,306 | 34,653 | 26,080, 1,454, 888 | 2.17 | 1.51 |
| EFM-CY | 35,334 | 33,239 | 20,679, 3,071, 400 | 2.08 | 1.45 |
| TRX-MA | 31,563 | 30,714 | 18,344, 3,267, 162 | 1.92 | 1.34 |
| PI-ML | 30,248 | 29,006 | 22,791, 1,479, 237 | 1.81 | 1.26 |
| TRX-S2 | 29,412 | 28,353 | 18,378, 2,560, 202 | 1.77 | 1.23 |
| EFM-CB | 29,632 | 28,196 | 18,479, 2,413, 274 | 1.76 | 1.23 |
| EFM-RS | 28,662 | 27,226 | 17,963, 2,287, 274 | 1.70 | 1.18 |
| PI-MT | 29,425 | 27,030 | 22,630, 745, 457 | 1.69 | 1.18 |
| PI-SD | 28,811 | 26,500 | 24,014, 230, 441 | 1.66 | 1.15 |
| PI-RS | 28,441 | 26,141 | 23,684, 224, 439 | 1.63 | 1.14 |
| PI-BD | 26,215 | 23,946 | 19,748, 714, 433 | 1.50 | 1.04 |
| EFM-CP | 25,012 | 23,912 | 16,635, 1,802, 210 | 1.49 | 1.04 |
| TRX-OH | 25,355 | 23,490 | 15,736, 1,782, 356 | 1.47 | 1.02 |
| TRX-CH | 25,305 | 23,440 | 15,686, 1,782, 356 | 1.47 | 1.02 |
| EFM-SD | 24,402 | 23,301 | 15,355, 1,988, 210 | 1.46 | 1.01 |
| EFM-XT | 24,025 | 22,925 | 16,037, 1,694, 210 | 1.43 | 1.00 |
| TRX-CB | 22,172 | 21,113 | 12,920, 2,065, 202 | 1.32 | 0.92 |
| EFM-HH | 22,281 | 21,013 | 14,336, 1,602, 242 | 1.31 | 0.91 |
| EFM-BD | 21,490 | 20,390 | 14,463, 1,427, 210 | 1.27 | 0.89 |
| PI-CC | 22,871 | 19,869 | 16,523, 331, 573 | 1.24 | 0.86 |
| DPRO-DDRW | 20,487 | 18,936 | 14,720, 862, 296 | 1.18 | 0.82 |
| PI-RC | 21,521 | 18,692 | 15,646, 282, 540 | 1.17 | 0.81 |
| PI-HH | 21,227 | 18,235 | 14,904, 329, 571 | 1.14 | 0.79 |
| PI-MA | 18,388 | 17,592 | 14,277, 762, 152 | 1.10 | 0.76 |
| DPRO-WAVE | 18,757 | 17,405 | 14,945, 414, 258 | 1.09 | 0.76 |
| FM+PAR | 18,734 | 16,010 | 13,068, 274, 520 | 1.00 | 0.70 |
| SID 6581 | 12,407 | 12,397 | 11,835, 154, 2 | 0.77 | 0.54 |
| TRX-SD | 12,910 | 11,632 | 9,188, 424, 244 | 0.73 | 0.51 |
| TRX-CL | 12,188 | 11,266 | 8,045, 711, 176 | 0.70 | 0.49 |
| FM+DYN | 12,944 | 11,246 | 9,153, 243, 324 | 0.70 | 0.49 |
| FM+STAT | 12,784 | 11,076 | 9,037, 226, 326 | 0.69 | 0.48 |
| TRX-RS | 12,039 | 10,949 | 9,224, 262, 208 | 0.68 | 0.48 |
| TRX-B2 | 11,081 | 10,148 | 8,579, 250, 178 | 0.63 | 0.44 |
| GND-SN | 8,025 | 7,103 | 5,599, 234, 176 | 0.44 | 0.31 |
| TRX-XC | 7,992 | 7,101 | 5,929, 148, 170 | 0.44 | 0.31 |
| TRX-XT | 7,965 | 7,074 | 5,902, 148, 170 | 0.44 | 0.31 |
| GND-NS | 7,666 | 6,933 | 5,395, 281, 140 | 0.43 | 0.30 |
| TRX-BD | 7,759 | 6,700 | 5,390, 153, 202 | 0.42 | 0.29 |
| GND-IM | 7,137 | 6,414 | 5,168, 202, 138 | 0.40 | 0.28 |

At 16,000 a track, 29 of 42 machines are over (FM+PAR by 10 cycles); at 23,000, 18 are. The six heaviest (VO-6, TRX-CY, TRX-CP, DPRO-DENS, EFM-CY, TRX-MA) are 1.9 to 2.4 times 16,000. The cost-down order in the plan stands. The sample machines are not in the table. A sounding mono sample voice costs about 8,500 a block on the fast reader and 17,000 off it (the runner's cost words on v1.07, `docs/qa/data/loader-scenes-2026-12-16.txt`), under both figures. But the guard reserves a struck one at no less than `SMP_FLOOR`, 30,000, and a ringing one at its last cost x 1.25 (at least 12,000). Set against a per-track budget, the floor is what is over, not the voice.

### F52 after its two fixes: 2,301 of the 2,724 cycles are still there (measured; the stereo line only)

F32's case (six mono samples, four TRX-BD become TRX-SD at block 12, 60 blocks) on `433541f1`, against v1.10 (`4c66b8d9`), both on the stereo line's runner rules. The data is `docs/qa/data/f52-after-fixes-2026-12-18.txt`; medians from block 12, the gate's clock. v1.10's run repeats pass 17's to the cycle.

- **PERC's limit is 2,301 lower** (pass 17, before the fixes: 2,724). Track 4 is still left out on block 17, its first TRX-SD note, and runs 47 of 48, as the build session saw.
- **Stock's tail is 940 longer** (pass 17: 1,350). Fix 1 took 410 off. What remains is the wrappers being there at all: ten chain sites, each called for sixteen voices, each call a jump out, a test of the L1 word and a jump back, about 6 cycles 160 times a block. A wrapper that costs nothing with no stereo slot in use must not be reached: one test before stock's per-voice loop, or the sites patched only while a slot is in use. Both are larger changes than the bound `433541f1` took.
- **The samples' reserve is 1,361 higher** (pass 17: 1,374), because the mono voices still cost more, the same on every block:
  - the fast reader's voices +205, +206 and +238 (2.4 % of their 8,640);
  - the other three +362 and +363 (2.1 % of 16,990);
  - the six together +1,737 (pass 17: +1,884). Fix 2 took about 150 off.
- **Where the per-voice part is:** a fixed share of each voice's work, so it is still something done at every source position. My estimate is one or two instructions in the per-position loop that v1.10's mono path did not have. An instruction count by PC over one mono voice's block on both DSPs, lined up by the generator's labels, would name it. I have not done that this pass.
- The bounds `433541f1` gave the stereo line's scenes stay right until then: notes are heard at most one block late, and nothing is lost.

**Taken since pass 17:** F51 (`d4fb1375`), F52 (fixes 1 and 2 on the stereo line, `433541f1`'s bounds; 2,301 of its 2,724 cycles remain, above). **New, waiting for a decision:** none. F48 is now a trial (AB) at the build session's request. F38 is deferred to January; F44 waits until its clamp counts from our entry.

## Pass 19, 2026-12-18, 22:47 (the stereo step's 2.7 KB in our L1 is the runner's: stock's stack is overwritten at the end of every block, in every run, stock's own image included; smpcost's baseline; the voice-order words)

**New since pass 18:** on `stab/v112b` (v1.12), `f35982b5` (trial AB), `3f0750ab`, `4f90dc3c`, `23f62411` (VO-6 lighter) and the VERSION commit; on `stab/v112`, `61403e56` (trial AB on `82d56512`, superseded by `stab/v112b`); on `stab/v111`, `ee47279b` (7ed6bc1d's rule taken back after the coupled step failed); on `stab/stereo-v111`, the stereo line with v1.11 merged (`a3af9e54`), the runner's pinned stack pointer (`9e454303`), its memmap review (`ade952c5`) and the trace's register names (`d6068fc3`). Two project docs: the reply to pass 18 (03:40 UTC) and the stereo step's stock writes (01:15 UTC, with two additions). Undecided findings at the start: none.

### Checked

- **`f35982b5` is trial AB line for line.** My patch (`docs/qa/data/f48-trial-AB.patch`) applied on `ee47279b` gives `f35982b5`'s tree exactly (`git diff --cached f35982b5` is empty). `61403e56` is the same patch on `82d56512`.
- `ee47279b` (the mono default for the sample machines and FLEX taken back) is not mine.
- **VO-6's float work (`3f0750ab`, `4f90dc3c`): nothing found.** VO-6 alone on track 0, a note on block 1 and its knobs moved to a second set on block 5, 10 blocks. 19 knob sets were run on v1.12 and on v1.11 (exact arithmetic): all 0, all 127, alternating, and 16 random.
  - Every run returns and stays finite on both.
  - Each block's peak is the same on both to 1e-4. In the three sets compared word for word, the buffers start to differ on blocks 7, 4 and 9, as a float path should.
  - The float path has no saturation where the 56300's arithmetic had it, and these sets show no growth from that. Not a sweep of every setting.

### F53. In the runner, stock's own code overwrites its stack at the end of every block, in every run on every tree, the stock image included; the per-block routine then runs its last calls on a null frame and writes 2,688 bytes wherever that frame's garbage points. The stereo step's 2.7 KB in our L1 is one such block. Likely cause: digikit scales every Type 7b MODIFY by the word size (the gate, every tree; the firmware is not affected). Measured

**Severity:** the gate (high: every runner run carries it; it is what put the stereo step's memmap at "possible unit risk"). **Not a unit risk:** on a unit this path would crash stock itself.

**What happens, every block** (`scripts/audit_runner_tail.py`, new, `AUDIT_7B=site` for the one-loop fix; traces `docs/qa/data/f53-runner-tail-2026-12-18.txt`):

1. The per-block routine (sw `0x1c2712`) ends with three calls (sw `0x1c304a`, `0x1c3058`, `0x1c3061`). The third one, through stock's L2 code, reaches a two-pass loop (`LCNTR = 2` at sw `0xb8532d`) over two pointer pairs its caller keeps on the stack: the first pass at `0x2ffe30`/`0x2ffe40` (`0x25b968`, `0x25ba68`), the second one word on. In the runner the second pass is not one word on but four: it takes `0x2ffe50`, which is a frame's saved I6 (`0x2ffe98`), as its 32-word buffer and writes 32 words there, `0x2ffe98..0x2fff14` (sw `0xb85362`). That is the per-block routine's own frame.
2. So the third call returns with I6 = 0. The routine's next instructions read through I6: `DM(I6 + 8)` = `DM(0x8)`, then `R12 = DM(I6 + 4)` = `DM(0x4)` (sw `0x1c3073`), and call sw `0x1c244d` with it. That function writes 32 records of 84 bytes at R12 + 0x1c (its stores at sw `0x1c26da`, `0x1c26e3`, `0x1c26e9`, the ones the build session saw), 2,688 bytes.
3. `DM(4)` is the runner's low memory, written by earlier null-pointer stores. Its value differs from run to run: on main's `stock` step (v1.12) it is 0 on 56 blocks and 0xffffffff on 4; on the stereo step it is 0, 0xffffffff, 0x17152d7a, 0xa73f3168, 0x80000000 and so on, and **0x2e5b4a on 5 of its 496 blocks** (the first is the 4th call). Only that value is memory the recorder maps, so the stereo part alone showed the write. Everywhere else the same 2,688 bytes went to addresses the recorder drops.

**Where it happens (measured, every block counted):**

| run | blocks | stack overwritten at sw `0xb85362` | I6 = 0 after the third call | stock writes in `0x2e0000..0x2f0000` |
|---|---|---|---|---|
| `stab/stereo-v111` `d6068fc3`, step `stereo` | 496 | 496 (32 words each) | 496 | 5 (2,688 bytes each, at `0x2e5b64`) |
| `stab/v112b` `23f62411`, step `stock` (15 runs of 4 blocks, the stock image's run among them) | 60 | 60 | 60 | 0 |
| the same, every blank Type 7b unscaled (see below) | 60 | **0** | **0** | 0 |
| the same, only the one loop's two 7b unscaled (sw `0xb85320..0xb85370`) | 60 | **0** | **0** | 0 |
| `stab/stereo-v111`, step `stereo`, only the one loop's 7b unscaled | 496 | **0** | **0** | **0** (the step passes) |

**The likely cause.** The second pass's pointer is `I5 = MODIFY(I1, M2)` (Type 7b, sw `0xb85332`) with M2 = 4, set at sw `0xb85368`. digikit's `_type_7b` always scales M by the normal word (x4), so I5 moves 16 bytes. The 32-bit Type 7b is Type 7a's top 32 bits (its fields sit at 7a's positions less 16), so its bits 23 and 7 are 7a's `w` and `l`. digikit decodes those for 7a (blank, `(sw)`, `(nw)`: the finding in its `_type_7a` comment) but not for 7b. Every Type 7b this code ran had both bits 0: 10,680 in the 60 blocks, about 178 a block. Read as blank, unscaled, I5 moves 4 bytes: the second pair is `0x2ffe34`/`0x2ffe44`, the second of the buffers its caller lists, and nothing writes the stack. On a unit the scaled reading would wreck the engine task's stack every 0.67 ms, so the unscaled one is the silicon's.

**But "every blank 7b unscaled" is not the whole rule.** Reading every 7b that way also changes stock's voices:

- At run time, on the bench's snapshot, in the same `stock` step: FM TONE's track (track 2 of the step's kit) differs on blocks 1 to 3 of every run, and Swarmer's (track 4) in step 4b's two runs. The step still passes, because both images change alike. **FM TONE's buffer has no NaN any more**: plain, 27 of 32 words are not finite on block 1 and all 32 on blocks 2 and 3; read unscaled, none, but it stays silent (0.0). That is F49's NaN, see below.
- **With the engine-init snapshot rebuilt under it**, `sharc_waverider_voice.py`'s check "the stages before the amp keep our wavetable" fails: correlation 0.983 and gain 0.098 plain, 0.084 and 0.00015 with it.
  - With the bench's snapshot and 7b unscaled only while blocks run, the check passes unchanged (0.983, 0.098). So the difference is made in init.
  - Reading Type 7a's blank unscaled as well changes nothing more (the same 0.084). In that run, 7a's blank and its `(nw)` both occur (26,048 and 63,079 times), and digikit scales both by 4.
  - Whether init's blank 7b MODIFYs want the scale, or the check was set on an init that mis-lays a table (as F49's two mis-laid tables were), the runner cannot tell me.

So the one site is shown and the general rule is not. The manual's figure for Type 7b leaves bits 39 and 23 of its 48-bit frame blank, as it does for 7a, whose encode table names them `w` and `l` (digikit's `tools/sharcspec/classic.json`, p.454). The 7b scale needs that encode table, as digikit found it for 7a.

**Only the one loop unscaled** (sw `0xb85320..0xb85370`, 240 executions in the 60 blocks), on the bench's snapshot, `stock` step:

- No stack word is written, and I6 is the routine's frame after the third call on all 60 blocks. The writer gets R12 = 0, the harness's own null (item (c) below).
- The track buffers are the plain run's but for one: **FM TONE's NaN is gone**, block for block the same as with every 7b unscaled. Swarmer's small change comes from other 7b sites, not this one.
- The step passes.

**So F49's NaN is F53's.** FM TONE's oscillator reads its table pointers from low DM (F49, pass 16: `I1` = 0x0, 0x4, 0x8 ..., from the voice word `+0x7c` that the runner never fills). Low DM is where the broken tail writes its garbage every block. With the tail's frame intact the oscillator reads zeros there: no NaN, and still silence. F49's own fault, the voice word, stays open. But the NaN that made G13 look wrong on the stereo line is the runner's tail, not G13 and not FM TONE.


**Answers to the build session's three questions:**

1. **The destination is the runner's.** Neither the stereo line's code nor its state chooses it: the runner's emulation of stock's own tail does, on every block of every run, main and the stock image included. Only the value left at `DM(4)` differs, and the stereo step happens to leave a mapped one there.
2. **Not on a unit.** The path needs a frame pointer of 0 after a stock call returns, which a unit cannot survive. Nothing to fix in the stereo line for it.
3. **The scene for the gate,** in this order:
   - (a) **A check that stock never writes the stack above the frame it was called with**, and I6 is never 0 at sw `0x1c3064`, in every part the memmap records. It fails today on every tree, so it lands with (b).
   - (b) **The runner gets Type 7b's scale right**, in `sharc_dn2_fixups`, where the project already corrects digikit, the way G12 and G13 did. First the rule from the manual's 7b encode table: bits 23 and 7 are my reading, and they do not explain init (above). Then the stereo step's memmap shows no stock write outside stock's memory.
   - (c) **After (b), the writer still runs on the harness's own null:** R12 = `DM(I6 + 4)` is the routine's first stack argument, which `m4.unpack_call` pokes as 0. Its 2,688 bytes then go to `0x1c..0xa9c` on every block (8 of the 60 blocks reached it, by the counts). On a unit the caller passes a real buffer there. The harness should pass a scratch buffer of its own (as `UNPACK_LOCAL` stands in for the caller's locals), and the recorder should count low-memory writes instead of dropping them: sw `0x1c86b4` writes about 1,600 words a block through a null pointer as well.
   - (b) changes FM TONE's and Swarmer's output in the runner, so every golden and expected figure that holds them must be re-made with it. It is a runner change of the kind G12 and G13 were, and wants the same care.

**Applies to the sibling firmware:** yes. The same runner and the same stock image are used there.

### The build session's question on `smpcost`'s baseline. Measured: the step subtracts a resting PERC voice, about 10,000 cycles and 420 DDR accesses a block, from every sample machine; MD_STATE_L1 only made that visible

`scripts/audit_smpcost_base.py` (new) on `stab/v112b` `23f62411`: the step's own measure (PERC's entry to PING, 8 blocks, a note on block 1), each sample machine against three baselines. Estimated cycles as the step counts them (instructions + 4 L2 + 10 DDR). Data: `docs/qa/data/smpcost-baseline-2026-12-18.txt`.

| machine | against `(nothing)` (the gate's) | against `(midi)` | against its own resting frame | its resting frame against `(midi)` |
|---|---|---|---|---|
| ONESHOT | 224 | 10,212 | 7,494 | 2,718 |
| WERP | 561 | 10,549 | 7,828 | 2,721 |
| STRETCH | 985 | 10,973 | 8,249 | 2,724 |
| REPITCH | 11,348 | 21,336 | 18,609 | 2,727 |
| GRID | 151 | 10,139 | 7,405 | 2,734 |
| SLICE | 196 | 10,184 | 7,447 | 2,737 |

- **`(nothing)` is not nothing.** Its track 0 is a PERC voice that is never struck, of whatever TYPE WaveTone's machine page leaves in the frame. Against a MIDI track it costs 4,576 instructions, 303 L2 and 420 DDR accesses a block: **9,988** as the step counts. A sample machine's run has no PERC voice on track 0, so the step credits every sample machine with that voice's whole cost.
- **So the step measures little today.** Five of six machines score under 1,000 against a limit of 12,000. Their DDR counts against `(nothing)` are negative (-206 for ONESHOT), against a limit of 300. A sample machine could add almost 10,000 cycles and 400 DDR accesses a block before either check noticed.
- **MD_STATE_L1 did not make REPITCH heavier.** It made the resting PERC voice cheaper: its slot words are 270 of the 303 L2 accesses here (fresh-eyes measured 235), 1,080 as the step counts. Any change to a resting PERC voice moves every sample machine's figure the other way, and the fast rest, trial AB or a TYPE default would as well.
- **The firmware is not affected.** The guard measures each sample voice on the DSP's own clock (`COST_SMP`, `perc/guard.py`); it does not read this table.

**The baseline I'd use: `(midi)`**, track 0 on MIDI, nothing of ours on it. A machine's figure is then what it costs on a track at all, its resting part included, and nothing PERC or the voice slots do can move it. A machine's own resting frame is the other honest choice, but it leaves the resting part (2,700, the same for all six) unchecked.

**Restating the limits without loosening them:** the limits were met on `(nothing)` with the most room left by REPITCH, 652 cycles and 107 DDR. Keep that room over today's `(midi)` figures:

| machine | estimated cycles, today against `(midi)` | proposed limit | DDR, today against `(midi)` | proposed limit |
|---|---|---|---|---|
| ONESHOT, WERP, GRID, SLICE | 10,139 to 10,549 | 11,201 | 214 to 215 | 322 |
| STRETCH | 10,973 | 11,625 | 389 | 496 |
| REPITCH | 21,336 | 21,988 | 613 | 720 |

That is tighter than today for every machine but REPITCH, and as tight for REPITCH. If one limit for all is wanted, 11,201 and 322 with REPITCH and STRETCH named as the exceptions says the same thing. My figures are from the runner here; the step's own run on the gate's tree should set the numbers.

### The voice-order words (`MNM_SCRATCH + 0x3000..0x30d0`): 452 L2 accesses a block on every kit, about 1,600 cycles. Measured

From the same runs, L2 accesses a block by word, PERC's entry to PING:

| words | what | with nothing of ours playing (`(midi)`) | a REPITCH voice | 8 PERC tracks resting |
|---|---|---|---|---|
| `+0x3000..0x3040` KEYS | `mnm_ages`: each slot's key, and the sort that reads all 16 keys for each of 16 slots | 288 | 289 | 296 |
| `+0x30c0..0x30d0` RANK_U, RANK_N, PERC_I, SMP_I | the loops' index words | 100 | 100 | 100 |
| `+0x3080..0x30c0` ORDER | the voice order | 48 | 48 | 48 |
| `+0x3040..0x3080` COSTS | each slot's Monomachine cost | 16 | 16 | 16 |
| `+0x30d0..0x3400` | rests, strikes, the guard's LASTS/AT/RUN and keys, the owed notes | 22 | 29 | 271 |
| `0x200a0000..0x200a4000` | the 16 voice slots (MD_STATE_L1's) | 0 | 0 | 2,155 |

- **The first four rows are 452 accesses a block whatever plays**, about 1,630 cycles on the fitted clock (3.6 a L2 access, F47) and 1,810 on the gate's. 0xd0 bytes.
- **In L1 they would cost nothing extra.** Their only users are PERC's entry (`mnm_ages`), PERC's and the sample machines' loops, and the guard, all ours.
- **Where:** after the ping object's 182 bytes of code at `0x2e0500`, the room up to `0x2e0800` (where fresh-eyes' ST_L1 starts) is free on `stab/v112b`, `stab/stereo-v111` and `stab/guardw` by `dsp.py` and the reviewed footprint. For example `0x2e0600..0x2e06d0`. The gate's `memmap` step must still show that stock never touches it.
- **Or fewer reads:** the sort's 256 key reads could read a copy made once a block, but moving the 0xd0 bytes is simpler.
- With MD_STATE_L1 as well: 8 resting PERC tracks lose 2,155 L2 accesses a block, about 7,800 cycles on the fitted clock. The rest of the bookkeeping (`+0x30d0..0x3400`, about 34 accesses a resting PERC track) is the next 1 KB if room is found.

### Where the findings stand

**Taken since pass 18:** F48 (trial AB, `f35982b5` on `stab/v112b`, checked above). **New, waiting for a decision: F53** (one; the limit is eight). F49 is accepted and open: its NaN is now F53's (above), its silence (the voice word `+0x7c`) is not. F52: the stereo line's bounds stay, by the reply. F38 is deferred to January, F44 until its clamp counts from our entry.

## Pass 20, 2026-12-19, 16:47 (F53's fix made as trial AC on both lines and measured; the v1.14 asks; the worst-block table against what the guard measures: F54)

**New since pass 19:** `main`: v1.11 SWITCH published (`26c416db`, its notes `a40f605b`). `stab/stereo-v111` `347ef672` (v1.11 merged). `stab/v112b` `0e2877bb` (the md bench's table cache). `exp/mdl1`, `exp/v113` (`048c48e2`: the recodes, VO-6's bounds in registers, the voice order's words in L1 `eda737f3`, smpcost against `(midi)`), `exp/v113-costs` (`4d1eebce`, fresh-eyes' table), `exp/v114-dens` (`c1290942`, `ef0c7da6`, `5495864a`), `exp/smprest` (`f0134cdd`, not gated), `exp/onevoice`. Project docs: the reply to pass 19 (15:27 UTC: F53 accepted, a trial patch asked), fresh-eyes' second asks (11:14 UTC), the v1.14 handoff (18:56 UTC). Undecided findings at the start: none.

### Checked

- **`eda737f3` (the voice order's words in L1) is pass 19's proposal as given.** `ordw()` maps every KEYS..SMP_I word to `0x2e0600 + off - 0x3000`, the sample machines' `SMP_I` follows, and `budget()`'s rest read is now absolute (`RESTS_OFF` stays in L2, read through I1 with R12/R13, both dead after it, as `md_rest` does). The garbage step fills the new words. Nothing found.
- **smpcost** (`eda737f3`): the `(midi)` baseline is track 0 on MIDI (`t0=4`), as in pass 19's script, and the limits are pass 19's table. The sample rows subtract `(midi)`; PERC's and the Monomachine's still subtract `(nothing)`, as before.

### Trial AC: F53's fix, the stack check and the harness's buffer (measured on both lines)

The build session asked for the narrow fix as a trial: the one loop's two Type 7b unscaled as a `sharc_dn2_fixups` entry, check (a) in every recorded part, and (c) a harness buffer for the routine's first stack argument.

- `docs/qa/data/f53-trial-AC.patch`: on `stab/stereo-v111` `347ef672`.
- `docs/qa/data/f53-trial-AC-main.patch`: on `exp/v113` `048c48e2`. It applies to `stab/v112b` and `exp/v114-dens` unchanged, because the three runner files are identical on all three.

**What the patches do:**

1. **The fix.**
   - On the stereo line it is G12's second measured site (`G12_7B_SITES`): G12's rule (a MODIFY without a width adds M unscaled), at sw `0xb85320..0xb85370`, Type 7b only.
   - Main's runner has no G12 (nor G13), so there it is its own pre-step (`F53_7B_SITES`, `Fixups.f53_7b`) with the same arithmetic.
   - The site fires at exactly two instructions, sw `0xb85332` and `0xb85339`.
   - `DNFW_G12_F53=0` turns it off; that is the negative control.
2. **Check (a), in `sharc_memmap.py`.**
   - For every call of sw `0x1c2712` it checks two things: I6 is not 0 when the third tail call returns (sw `0x1c3064`), and no stock write lands above the frame the routine was called with.
   - A third part (added later in the pass, below): no stock write inside memory that is ours by address.
   - A part that breaks either exits 6. The merge sums the counts, and the report prints them.
3. **(c), in `m4.unpack_call`.**
   - `i7 + 4` is now `UNPACK_ARG0 = 0x284840`, a 0xaa0-byte harness buffer after `UNPACK_LOCAL`, where it was 0.
   - That address range is not in DN2's boot stream; checked with the loader's `owner_runs`.
   - `DNFW_UNPACK_ARG0=0` gives the old behaviour.
4. **A section in `docs/for-digikit-sharc-runner-dn2.md`** (22) describes the 7b scale.

**Engine init never runs the loop:** 0 of 5,019,618 instructions (the init run counted per pc). So the snapshots stay as they are, under their present names.

| run | calls of sw `0x1c2712` | I6 = 0 after the third tail call | stock writes above the entry frame | stock bytes written in `0x2dd600..0x2f0000` | the step |
|---|---|---|---|---|---|
| `stab/stereo-v111` + AC, part `stereo` | 496 | **0** | 0 | **0** (the build session's run: 2,692 at `0x2e5b64`) | 17 PASS (505 s); the part exits 0 |
| the same, part `stock` | 60 | **0** | 0 | 0 | PASS; exits 0 |
| the same, part `stock`, `DNFW_G12_F53=0` (negative control) | 60 | **60** | 0 | 0 | the step passes; **the part exits 6** |
| `exp/v113` + AC-main, part `stock` | 60 | **0** | 0 | 0 | PASS; exits 0 |

- **The two halves of check (a) do different jobs.** F53's 32 words land inside the routine's own frame (its callees' saved frame pointers, below the entry I6 `0x2fffb8`), so only the I6 half catches F53. The above-the-frame half covers the caller's arguments and the harness's frame; it found nothing in either direction.
- **(c)'s buffer was not touched in either part.** With the frame intact, sw `0x1c244d`'s 32-record loop is not reached in these scenes. It ran in the broken runs only because the routine read its arguments through I6 = 0. The buffer is there for any scene that does reach the loop.

**What moves (asked: "which golden figures move"):**

- **None of the runner steps compares against stored goldens.** The goldens in this repository (`md_identity`, `mnm_identity`, `test_md`, `test_mnm`, `test_perc_live`, `test_plate_live`, `fascia_golden`) come from our models and the reference emulators, not from this runner's stock path, so they cannot move.
- **The `stock` step's checks all pass both ways.** Both images change alike, as pass 19 said. Its reported number `tracks_with_nan_stock` goes from `[2]` to `[]` (FM TONE's NaN, F49's) on both lines.
- **The `stereo` step: all 17 checks pass.** Only its memmap changes, from 2,692 bytes of stock writes in our L1 to none. That is what unblocks the stereo test build's `memmap` step.
- **The `scenes` part moves:** F36's check fails with AC (below).
- **Not run here:**
  - the other 19 parts;
  - the coupled steps. `emu_coupled.py` binds the same fixups and calls `m4.unpack_call` (THRES, FLEX, `--pool`, `--restart`, flexlag), so it gets AC too.
  - Both groups should be run with AC before calling the change free of moves.
- **Also expected to move:** any figure that times stock's tail in the runner (the guard's TAIL word in the scenes, F47's fitted figures). With the frame intact, the routine's last calls run on real arguments, and the writer's 96 short stores no longer go wherever `DM(4)` pointed. When that was DDR they were at most about 860 cycles on the gate's clock; on most blocks it was unmapped low memory, which costs nothing.

**The `scenes` part, with and without AC** (`stab/stereo-v111` `347ef672`, the same tree; 902 calls each):

- **Without AC (`DNFW_G12_F53=0 DNFW_UNPACK_ARG0=0`):** every check passes (962 s). Only the stack check exits 6: I6 = 0 on all 902 calls.
- **With AC:** the stack check is clean, and **F36's check fails by one voice-block** (1,019 s). The loader's real sequence beside six ringing samples and four TRX-CH tracks leaves 2 sample voice-blocks out, against a bound of 1.
- **Six of ten scenes move, and in the drums' favour.** Per TRX-CH (or VO-6, TRX-BD) track, blocks run and notes heard:

| scene | without AC: ran / heard | with AC: ran / heard | sample voice-blocks left out |
|---|---|---|---|
| F36, six samples, the loader | 174, 107, 150, 187 / 22, 18, 21, 26 of 28 | **227, 225, 136, 180 / 28, 28, 24, 26** | 1 → **2** (the bound: 1) |
| F36, eight samples, the loader | 41, 48, 63, 111 / 3, 4, 3, 3 | 39, 44, 66, 117 / 1, 3, 4, 5 | 0 → 0 |
| F34, link + VERIFY, six samples | 23, 14, 43, 39 / 3, 0, 6, 5 of 6 | **52, 50, 20, 41 / 6, 6, 4, 5** | 1 → 2 (its bound: 30) |
| F31, VO-6 beside six samples | 49 / 6 | 50 / 6 | 0 → 0 |
| F51, eight to ONESHOT | 32, 32, 30, 21, 14, 14, 14, 14 | 32, 32, 32, 14, 14, 14, 14, 14 | 3 → 3 |
| F51, eight to DPRO-DENS | 31, 31, 17, 8, 0, 0, 0, 0 | 31, 31, 19, 1, 0, 0, 0, 0 | 3 → 3 |

Four scenes are unchanged: loops, the TRX-SD change, and two of the F40/F51 strikes.

**F36's six-sample case, followed with `audit_guard_scenes.py`** (the same case, 235 blocks, both ways):

| | stock's tail, median of blocks 2-16 | from block 20 | the guard's TAIL word, LIMIT | worst past LIMIT | sample voice-blocks left out (the script's count) |
|---|---|---|---|---|---|
| without AC | 377,913 | 338,649 | 373,152, 210,182 | -10,753 | 1 |
| with AC | **366,084** | 336,968 | 372,321, 211,013 | -6,139 | **18** |

- Stock's tail in the runner is 1,700 to 11,800 cycles lighter with its frame intact.
- The guard's TAIL word is 830 lower and LIMIT 830 higher. That small change is not enough to explain the shift: the drums gain 50 to 120 blocks each and the samples lose 17 voice-blocks.
- I have not found in this pass why the balance between drums and samples moves this much.
- The gate's F36 check counts 2 sample voice-blocks against its bound of 1, where my script counts 18; they count differently, and I have not reconciled the two.

**Where the shift is** (the same case, per block, both ways):

- **It is not LIMIT, and not our entry.** Our entry is 17,677 in both runs. LIMIT is about 850 higher with AC.
- **It is the samples' reserve.** The gap between LIMIT and PERC's own limit has a median from block 20 of 101,024 without AC and 79,351 with it. PERC's limit rises 99,331 → 121,858.
- **The cause is one ringing sample: with AC it is ended.** The sixth sample's cost word is about 17,350 without AC and 1,825 (an ended voice's) from block 11 on with AC; the other five match to the cycle.
  - Followed per block (`audit_guard_scenes.py`'s `SMP_ON`, `SMP_POS`, `SMP_COSTS`, read at each block's start, 24 blocks, both ways). With AC, track 10 (the sixth sample, t = 9) is left out in block 5 and again in block 9, a block on which the four TRX-CH tracks are struck. Its position stands still across both.
  - The second time in one note, v0.49's rule ends it: `on` is 0 from block 10, until its next note.
  - Without AC it is left out only in block 9, and plays on.
  - **So with AC a ringing sample is ended in this scene, before the loader starts** (block 10). It is the drums' strike, given more of the frame, that squeezes it out.
  - This is outside F36's own window: its "ends none" counts from the load's block. So the check fails only on its other half (2 voice-blocks left out).
  - Whether one of six ringing samples may end when four drums strike is the guard's design (v0.49) and the build session's call. With AC it now happens in a gate scene.

**And a gap in the memmap step, seen here.** In the scenes part without AC, stock (F53's tail) wrote 2,688 bytes five times into the sample pool's frame area in DDR: `0x843f3184`, `0x85b8511c`, `0x86bf3184`, `0x87b6989c`, `0x87bf3184`. With AC it wrote none.

- No code of ours touched those words in that run, so the part's record shows them as stock's own and its review cannot flag them.
- A stock write into words our code only reads is filed as an input, not a clash. So a stray stock write into our pool, our L2 or REGION is reported only if one of our objects also writes the same word in that run.
- **So (a) now has a third part, added to trial AC late in this pass: stock writes nothing inside memory that is ours by address.**
  - It covers REGION, L2 above stock's image (`0x20088400..0x20100000`) and the sample pool (`0x84000000..0x9d000000`), whoever else touches the word, unless `docs/memmap.json` lists the word as shared with stock.
  - It lives in the merge (`analyse()`: `stock_in_our_memory`; the merge fails on any), because a part does not read the shared list.
  - Our DDR state other than the pool (the Machinedrum's `0x82000000..`, the plate's) is not in it yet.
- **Tried on the recorded runs (`--merge`, seconds):**

| runs merged | what the third part reports |
|---|---|
| `scenes` without AC | **23 ranges of 2,688 bytes in the sample pool** (61,836 bytes) |
| `stereo` without AC | REGION 2,692 bytes, the pool 8,068 bytes, and the 128 bytes below |
| stereo line with AC: `stock`, `stereo`, `scenes` | **`0x2009bc80..0x2009bd00`, 128 bytes, in the stereo line's own words** (DATA_L2, listed as shared with perc, smp and stereo only). It is there without AC too, so it is not F53's. |
| `exp/v113` with AC-main, `stock` | one word, `0x95494300`, in the pool |

- **The 128 bytes are by design.** Traced: stock's pan stage, sw `0x1c9b0c` and `0x1c9b2d` (G12's window), writes there with `I1 = 0x2009bc80`. That is `sampler.stereo.PANTMP` (DATA_L2 + 0x80): "stock's own R side of a stereo voice (L x the R gain), dropped". Nothing of ours touches it, so the shared list never needed it. **The stereo patch now lists it** in `docs/memmap.json` (owners stereo, stock).
- **With that entry, the merge of the three AC parts on the stereo line passes** (0 stock writes in our memory; 1,458 calls, I6 never 0).
- **The stereo part without AC fails all three ways:** I6 = 0 on 496 calls; REGION `0x2e5b64..0x2e65e8`; three pool ranges of 2,688 bytes. That is the negative control of the whole check.
- **The one pool word on main's runner (`0x95494300`) is main's runner's, not AC's.**
  - It is there without AC too (main, `stock` part, `DNFW_G12_F53=0`).
  - Its writer is stock's send-effect code in L2, sw `0xb8317c`, on calls 5 and 57 of the step, with its index registers in stock's own DDR state (`0x80058cfc..0x80059128`).
  - The stereo line's runner (G12, G13, the 6b SIMD fix) shows no such write in the same step, so the likeliest cause is one of the fixes main's runner does not have.
  - **Main's merge will fail on this word under (a)'s third part** until main's runner has those fixes or the word is explained. So take the third part on main after that, or list it with this reason.

**So AC is not neutral for the guard's scenes.** The runner's stock tail ran on a null frame in every figure fitted so far: F47's clock, the TAIL word in the scenes, fresh-eyes' "tail's worst block". With AC, the scenes with the loader or the link give the drums far more of the frame (TRX-CH hears 28 of 28 notes where it heard 18 to 22) and the samples less.

- **F36's bound is to be decided with AC in, not kept as it was.**
- **The other parts that hold a figure of stock's time should be run with AC before it is taken.** On the stereo line with AC, all with the stack check clean:
  - `lateguard` PASS (40 calls, 63 s);
  - `lockout` PASS (72 calls, 91 s);
  - `reserve` PASS (12 calls, 25 s);
  - `stress` PASS (208 calls, 299 s);
  - `chords` PASS (276 calls, 321 s).
  - **The merge of all eight AC parts run here** (`stock`, `stereo`, `scenes`, those five) passes: 2,066 calls, I6 never 0, no stock write above the frame or inside our memory, no unlisted overlap.
  - Not run: the other 14 parts and the coupled steps.
- Which way is closer to a unit, I can only say from the mechanism: on a unit the routine's tail runs on its real frame, as with AC.


**My recommendation:** take AC on both lines with its negative control, together with a decision on F36's bound (above) and a full runner pass to see what else moves. Keep the general 7b rule for the encode table.

**Applies to the sibling firmware:** yes. It uses the same runner, so the same patch applies.

### The build session's asks on `exp/v114-dens` (handoff of 18:56 UTC)

**1. The new L1 spans, against stock's and the stereo line's use. Nothing found.**

- **`0x2e60d0..0x2e6350` (DPRO's 160 a's, perc).** This is the render scratch's tail. `MNM_RENDER_DM` reserves 0x1000 bytes; `core.RENDER_BYTES` is 0xcd0, and the layout asserts its own end equals that. `test_dpro_cursor` asserts `DP_INTERP_DM == MNM_RENDER_DM + RENDER_BYTES`, so a render layout that grows fails a test before it can overlap.
- **`0x2e6350..0x2e6360` (the decimator's c0..c3, smp).** The same tail. It is rewritten every sample voice block, so it is never stale.
- **`0x2e6cc0..0x2e6f40` (DPRO's b's, perc).** This sits after the plate's words (`0x2e6c00..0x2e6cc0`; the plate touches `0x2e6c14..0x2e6cb0`) and before REGION's end (`0x2e7000`) and the 32 KB DM cache line (`0x2e8000`).
- **Who else touches them:**
  - Stock: nothing, in any part the build session recorded. With F53 fixed, the stereo part's 2,692 bytes at `0x2e5b64..0x2e65e8` (which did cross the a's) are gone (trial AC above).
  - The stereo line: its reviewed footprint (`347ef672`) has nothing of ours past `0x2e60d0` but the P-I scratch (`0x2e6400..`) and the plate.
  - Fresh-eyes' `ST_L1` (from `0x2e0800`) is not on the stereo line yet. When it comes, check its end against `0x2e1400` (MD_STATE_L1's slots) as well as these spans.
- **One property to keep in mind.** The a's and b's are written once, when DPRO's build copies its tables (the cursor's `c` 0 → 1), and must then last until power-off. Nothing re-copies them while `c` is 1. The garbage step cannot see a stray writer here, because it refills them and resets the cursor together. The memmap step (stock never in REGION) is what protects them, and with F53 fixed it now holds on the stereo line too.

**2. DENS and DDRW's worst block on my clock** (`audit_cost_blocks.py --settings top --blocks 10`, `exp/v114-dens` `5495864a`, net of `(nothing)`):

| machine | v1.11 (pass 18) | fresh-eyes' table (`4d1eebce`) | **v1.14 (`5495864a`)**, gate's clock | fitted clock | that block: instr / L2 / DDR |
|---|---|---|---|---|---|
| DPRO-DENS | 39,306 (fitted 34,653) | 35,544 | **29,469** | 24,815 | 21,469 / 2 / 888 |
| DPRO-DDRW | 20,487 (18,936) | 19,785 | **17,298** | 15,746 | 14,601 / 9 / 296 |
| VO-6 | 40,889 (v1.12: 30,577) | 28,701 | **27,786** | 25,757 | 24,306 / -1 / 387 |

- **DENS's L2 is gone** (1,300 → 2), and its fitted figure is lower than the 26,200 you expected.
- **What is left is DDR:** 888 accesses (DPRO's wave bank, `0x82080000..`), about 3,340 cycles on the fitted clock.
- Every row is under 30,000 now. Mind F54 below when they go into the table.

**3. Porting kittito's sample-voice rest (`exp/smprest` `f0134cdd`). Read; one interaction with F55 below.**

- **The handoff and the code disagree on one condition; the code is the right way round.**
  - The handoff says "with its own pre-chain peak under -60 dB".
  - In the code, `quiet_gate` sets GATE = 1 when the voice's own block is under -60 dB, and `mnm_ages` then zeroes the count. So a block counts only while the voice's own output is at or above -60 dB and the chain has it under -96 dB.
  - That is what "silenced by its AMP" needs: a sample's own silence (a gap in a loop, leading silence) never ends it.
- **F51 trial AA's owed keys: no interaction found.**
  - An owed note is in `TRIG_EFF` at PERC's entry, so `mnm_ages` takes the `struck` path and zeroes the count before `quiet_retire` reads it in the same block.
  - An owed note that PERC's entry drops (machine changed) is not in `TRIG_EFF`, so nothing is struck.
  - A voice left out has its buffer zeroed by the guard, so its GATE is 1 and the count restarts: a left-out voice is never retired for being left out.
- **F48 trial AB's park: no interaction.** The park acts only on stock engines' frame machine words (types 0..3). A sample slot's type is never one, and the park's state is its own (`0x200b9000..`).
- **GATE for other machines.** The sample loop's `other` path writes GATE = 0 for every slot that is not a sample machine, every block. A slot that changes from a sample machine to PERC or a Monomachine machine holds its count at 0 for one block at most.
- **GATE's words** (`MNM_SCRATCH + 0x33c0..0x3400`) are used by nothing else on `exp/smprest` or `stab/stereo-v111`. After trial AA's `OWED_KEYS` (`..0x33c0`) nothing is named up to `0x3400`.
- **The one thing I would change before porting it is F55.** The count does not ask why the chain is silent. A held sample whose track VOL is at 0, or under a full-depth volume LFO's trough, or a trigless VOL lock, for 43 ms is ended (`on` = 0, `walive` = 0). It does not come back when the volume does, only at its next note.
  - For the Machinedrum and Monomachine voices this has been so since v0.29/v0.31 (measured below).
  - For samples it is likelier, because long held notes (loops, pads, STRETCH) are what sample tracks hold.
  - Counting only while the voice's note is released would keep the gain and lose the risk: the gate off, as F48's park reads it from the frame's masks 34 and 36.

### Fresh-eyes' second asks (build session, 11:14 UTC)

1. **smpcost's baseline:** answered in pass 19, and taken in `eda737f3` (checked above).
2. **Is fresh-eyes' worst-block table (`exp/v113-costs` `4d1eebce`) safe to take?**
   - Its rows are right for what the table has always measured. On `exp/v114-dens`, whose PERC voices are the table tree's, the guard's own measure of each voice is its row plus exactly 3,700, for all seven PERC machines I ran.
   - But what the table measures is not what the guard compares it with (F54, below).
   - With fresh-eyes' rows, the heavy recoded machines keep 3 to 8 % between floor and measure, where the old table kept 15 % and more. For example TRX-CP: floor 22,028, guard's first measure 21,323.
   - 15 machines' first block is under-expected by up to 2,100 cycles a voice; 13 already were with the old table, at this tree's 3,700.
   - **Take it with F54's correction**, which also restores the margin, and with DENS, DDRW and VO-6 at their v1.14 figures (above) if v1.14's code goes with it.
3. **The stereo slot's charge (`fresh/eyes-b` `34e7d3ab`): not checked.**
   - `De-Pattern/dn2mk2-fresh-eyes` is not one of this task's repositories. Ported to a branch here, I will run it.
   - Two things from reading:
     - The charge, 25,600 = 2^14 + 2^13 + 2^10, is 5 % over the worst block measured (24,317), and that measure was one slot at default filter settings.
     - The open point (the tail's worst block up to 3,510 over the TAIL word) is a figure of stock's tail in the runner, which F53 changes: stock's last calls ran on a null frame every block. Measure it again with trial AC before setting a charge by it.

### F54. The guard's worst-block floor is measured net of a resting PERC voice, so it is 3,700 cycles under what the guard itself measures for the same block; times 1.25 it covers only machines above 14,800, and fresh-eyes' table takes the margin of the heavy machines from about 15 % to 3 % (the guard; low). Measured

**Severity:** low. It changes when notes are left out, not what they sound like. Only the first loud block of a machine on a slot (after a load, a machine change or a new machine) is expected too cheaply; from the next block the guard's own peak takes over. **Not a unit risk:** one voice may run past LIMIT by its own cost by design, and LIMIT leaves P/8.

**What the floor is meant to do.** F27 and F29 (v1.06) made `perc.costs.HEAVIEST` a floor: a struck voice is never expected under its machine's row x 1.25, from its first note. The guard expects a voice at a cost it measures on EMUCLK around that voice's own call (`COST_PERC[t]`).

**What the rows measure.** `audit_cost_blocks.py` (mine, pass 1; v1.11's table and fresh-eyes' are from it) measures something else:

- PERC's entry to PING, the whole of our block,
- less a run whose track 0 is a PERC voice never struck (`(nothing)`, the same baseline pass 19 found in smpcost).

That baseline's voice also has a call window, and the table subtracts it.

**Measured** (`scripts/audit_guard_floor.py`, new): one voice on track 0 at the table's setting (PERC: defaults with every track effect on; the Monomachine machines: every knob at the top), struck on block 1. EMUCLK is moved by step_chords' memory clock (instructions + 0.9 (4 L2 + 10 DDR), the table's own clock). `COST_PERC[0]` is read after each block. Tree: `exp/v114-dens` `5495864a`, whose PERC voices are fresh-eyes' table's tree's.

| machine | guard's measure, worst (block 2) | then steady | fresh-eyes' row | row x 1.25 | measure less row | old row x 1.25 |
|---|---|---|---|---|---|---|
| TRX-CP | 21,323 | 19,870 | 17,623 | 22,028 | **3,700** | 46,071 |
| TRX-CY | 27,135 | ~24,700 | 23,435 | 29,293 | **3,700** | 49,067 |
| TRX-MA | 21,612 | ~20,500 | 17,912 | 22,390 | **3,700** | 39,453 |
| EFM-CY | 26,016 | 25,327 | 22,316 | 27,895 | **3,700** | 44,168 |
| PI-MA | 15,761 | 15,009 | 12,061 | **15,076** (under) | **3,700** | 22,985 |
| TRX-BD | 10,908 | 10,908 | 7,208 | **9,010** (under) | **3,700** | **9,698** (under) |
| GND-IM | 10,110 | ~9,620 | 6,410 | **8,012** (under) | **3,700** | **8,921** (under) |
| DPRO-DENS | 33,166 | ~32,480 | (v1.14 row 29,469) | 36,836 | **3,697** | 49,150 |
| DPRO-DDRW | 20,996 | ~20,275 | (v1.14 row 17,298) | 21,622 | **3,698** | 25,631 |
| VO-6 | 31,484 | 24,503 | (v1.14 row 27,786) | 34,732 | **3,698** | 38,221 |

- **The difference is a constant 3,700.** It is the same for every machine, PERC and Monomachine alike: what a resting PERC voice's own window costs on this tree.
- **So row x 1.25 covers the guard's first measure only when row x 0.25 ≥ 3,700, that is row ≥ 14,800.**
- **Under that today, with fresh-eyes' table: 15 of 42 machines.**
  - TRX-BD, TRX-B2, TRX-SD, TRX-XT, TRX-RS, TRX-CB, TRX-CL, TRX-XC;
  - GND-SN, GND-NS, GND-IM;
  - SID 6581, FM+STAT, FM+DYN;
  - PI-MA.
- **With the old table: 13**, counted at this tree's 3,700 (v1.11's own window was not measured). TRX-CB and PI-MA are new to the list.
- **Each such voice's first loud block is expected up to 3,700 − 0.25 x row cycles too cheaply.** That is about 2,100 for GND-IM, the lightest. Sixteen light voices struck together after a load: about 33,000 (5 % of a frame).
- **The heavy machines the recodes lightened keep 3 to 8 %** between floor and measure. With the old rows on the old code it was 15 % and more, which is where F27's 1.25 was set.

**Suggested fix (either one):**

- **HEAVIEST = row + the resting window**, 3,700 on this tree. Measure that window once per tree (this script, a resting voice), since MD_STATE_L1 and the fast rest move it.
- **Or measure the rows as the guard measures:** `audit_guard_floor.py`'s worst `COST_PERC[0]` per machine. This is the cleaner of the two, because the table and the guard then share one measure.

A unit test that the table's tree and the build's tree agree (the script on two or three machines) would catch the next drift.

**Applies to the sibling firmware:** if its guard has the v1.06 floor from this table's script, yes. The constant there must be measured on its tree.

### F55. A held note whose chain is silent for 43 ms rests until its next note: VOL at 0, a full-depth volume LFO's trough or a trigless VOL lock stops a held Monomachine or Machinedrum voice's render (since v0.29/v0.31), and kittito's sample rest would end a held sample outright (changes how notes play). Measured for a Monomachine voice; from reading for the sample port

**Severity:** medium-low. It changes how notes play: a held note goes silent mid-note. **Not a unit risk.**

**The rule.** PERC's entry (`mnm_ages`) counts, for every slot of ours, the blocks its track buffer after the chain stays under -96 dB. At 64 blocks (43 ms) the voice rests until its next note:

- a Monomachine voice through `budget()` (skipped, silent);
- a Machinedrum voice through `md_rest`;
- with `exp/smprest`, a sample voice through `quiet_retire` (ended: `on` = 0, `walive` = 0).

Nothing in the count asks why the chain is silent. Stock's own voices keep playing through such a dip.

**Measured** (`scripts/audit_rest_dip.py`, new; `exp/v114-dens` `5495864a`):

- FM+STAT on track 0 at its defaults with AMP sustain at the top, struck on block 1, held.
- **Steady (VOL untouched):** sounds through all 86 blocks (peak about 0.02 to 0.03 after the chain). Its count stays 0.
- **VOL (frame slot 90) at 0 on blocks 3..71:**
  - Silent after the chain from block 5 (exactly 0.0).
  - Its count climbs from block 6 and reaches 64.
  - **From block 69 its render stops** (the machine tap, before the chain: 0.17 until block 68, then exactly 0.0).
- **What brought it back is not the rule.** VOL returns at block 72 and the chain at block 74. Track 0's amp input carried about 0.026 all through the rest, with the voice not rendering (it carries about 0.028 on blocks 0 and 1 too, before the note, so it is not the voice's: something in stock's chain before the amp at these defaults). That was enough to read as loud once VOL was back, which reset the count, and the voice rendered again from block 75.
  - With a chain that is silent when its input is silent, nothing resets the count: the voice stays silent until its next note.
  - I did not find such a setting in this pass, so that half is from reading.
- **A sample voice under `exp/smprest` cannot come back even that way** (reading):
  - `quiet_retire` turns the voice off (`on` = 0) rather than skipping it.
  - A sample's own level under VOL 0 is not quiet, so GATE stays 0 and the count runs.
  - A looped sample, a pad or a STRETCH voice held under a trigless VOL lock, a volume LFO's trough or a fade-in from 0 for 43 ms is gone until its next note.

**Suggested fix:**

- **Count a block only while the voice's note is released (its gate off)**, as F48's park does from the frame's masks 34 (note) and 36 (release). A held note then never rests, and a released one rests as now. That is what "silent after its AMP" means.
- For the sample port this makes the own-level gate (GATE) a refinement rather than the only guard.
- For the Machinedrum and Monomachine voices it keeps v0.31's fix (released drums rest) and stops the mid-note case.

**Applies to the sibling firmware:** if it has the v0.29/v0.31 rest or kittito's sample rest, yes.

### Where the findings stand

- **Made as asked:** F53, as trial AC (above), on both lines.
- **New, waiting for a decision:** F54 and F55 (two; the limit is eight).
- **Accepted and open:** F49, its silence (the voice word `+0x7c`).
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.

## Pass 21, 2026-12-19, 22:47 (the sample rest's F36 failure is the runner's: in the runner, stock's chain leaves 12 of the 16 track buffers silent, F57, with a trial fix AD; the gate's F36 cases never run the loader, F56; v1.12 checked)

**New since pass 20:** `main`: v1.12 PARK published (`06150b9f`, its notes `9095d60f`). Its tree is `stab/v112b` `0e2877bb` exactly, plus `FIRMWARE.md` and `releases/`. The bench: the addendum to the v1.14 handoff (17:20 ET: `exp/smprest` fails F36 on the runner; a question to me). No reply to pass 20 yet, no `docs/qa/TAKEN-stability.md`. Undecided at the start: trial AC (F53), F54, F55 (three; the limit is eight).

### Checked

- **`65c2fd7c` (the track buffers' share names park): right.** `park.asm` only reads a quiet stock voice's buffer there (`R6 = DM(I4, M6)` in its quiet test); it writes the frame's machine word, never the buffer. Nothing found.
- **`0e2877bb`:** the md bench's table cache; test helper only, no DSP change.
- **v1.12 PARK** is `0e2877bb`'s tree (`git diff 0e2877bb origin/main`: `FIRMWARE.md`, `releases/v1.11.md`, `releases/v1.12.md` only). Its parts were checked in passes 18 to 20: trial AB (`f35982b5`, line for line), VO-6's float work (19 knob sets against v1.11), and the share above.
- **Its `FIRMWARE.md` entry and `releases/v1.12.md`: two lines to correct, one to soften.**
  - `releases/v1.12.md` (posted): VO-6 "checked against recordings of a real Monomachine". `test_mnm`'s goldens are the Monomachine's DSP code run in an emulator (`test_mnm.py`, `dnfw/mnm/bench.py`: "its DSP code in an emulator"), not recordings. Suggested: "checked against the Monomachine's own DSP code, run in an emulator".
  - `FIRMWARE.md` names the parked machines as FM TONE, WAVETONE and FM DRUM. `park.asm` parks every stock engine, types 0..3, SWARMER too (`gen_park_asm.py`; the posted notes name it). The known issue (SWARMER's parking unchecked) is right; the "What changes" line should name SWARMER.
  - "Every golden case stays within 46.7 dB of v1.11 (the change is far below hearing)": the worst case's difference is 46.7 dB under the signal. That is masked by the signal, but "far below hearing" overstates it. Suggested: "about 47 dB under the signal, masked by it".

### The build session's question (addendum of 17:20 ET): `exp/smprest` fails F36. Measured: the runner, not the rest and not the scene

The question: on a unit, is the post-chain level of a ringing sample at default LEV/AMP far above -96 dB, and are the scenes' samples realistic there?

**The answer.**

- **On a unit: yes, far above.** With the init sound (stock's parameter table: AMP ATK 8, HOLD 127, DEC 32, SUS 96, REL 24, VOL 110, LEV 100) a test sample peaking at about -2.5 dB at the voice comes out of the chain at -26 to -34 dB *in the runner*, on the tracks where the runner computes the chain at all. The runner's chain is about 24 dB quieter than a unit's there (v0.63's `TRK_HW_DB`, the owner's own measure: "the stages the runner lacks take those 24 dB"), so a unit leaves roughly -2 to -10 dB. The scenes' samples are realistic: the test sounds at the init sound, nothing extreme.
- **In the runner, the post-chain block of 12 of the 16 tracks is exactly 0.0 from the first block**, whatever plays on them. That is F57 below. Three of the six samples in F36's six-sample case sit on such tracks (6, 7 and 10, 1-based) and so does an eighth (track 8). Their quiet count runs from block 2, GATE stays 0 (the voices themselves are loud), and `quiet_retire` ends them at block 66 exactly (64 + 2). Track 8 survives only because its own sample goes quiet for a while (GATE 1 from about block 60), which resets the count.
- So the failure says nothing about the rest's rule on a unit. It does mean **the runner cannot check the rest on 12 of 16 tracks** until F57 is fixed. **With F57's trial AD (and AC) the same case passes**: no sample ended or left out, every sample track at -25 to -42 dB after the chain (F57 below).

**Measured** (`scripts/audit_smprest_chain.py`, new: the gate's own case and frames, logged at every block's start; `exp/smprest` `f0134cdd` unless said):

| run | ended (F36's rule) | left out | tracks whose post-chain block is 0.0 from block 3 |
|---|---|---|---|
| the gate's case as the gate runs it (`steady after=TRX-CH samples=6 load=1 change=10`, 235 blocks) | **6, 7, 10** (at block 66) | 0 | 6, 7, 8, 10 |
| the same, 40 blocks, every trig note 60 (`--same-note 1`) | (40 blocks) | 0 | 6, 7, 8, 10 |
| the same, the samples' strike without the release mask 36 (`--held 1`) | (40 blocks) | 0 | 6, 7, 8, 10 |
| the same with trial AC (F53's fix, main's runner) | (40 blocks) | 0 | 6, 7, 8, 10 |
| `exp/v114-dens` (no rest), the gate's case with the loader on (`--load 1`) | none | 0 | 6, 7, 8, 10 (their counts reach 64 at block 66; nothing reads them) |

- Not the note, not the release bit, not F53. Tracks 5 and 9 (1-based) read -25 and -42 dB through block 110, and their counts stay 0.
- **The scene's strike frames set all four trigger masks at once** (`frame.Frame.trigger`: note 34 and release 36 together). The runner's amp does not release on that (the held run matches the plain one at every logged block on the tracks that sound), so the scenes' notes are held as far as stock's amp goes. Worth knowing for any check of a rule that reads the gate: F48's park reads "both in one frame" as held too.

**Recommendation for the rest:**

- Port it with F55's condition (count only after the note's release, from the frame's masks as the park reads them). In the runner the scenes' samples are then held for the whole scene and the count never starts, so F36 passes whatever F57 does; on a unit the count starts only after a trig's end, where the chain's level is the real one.
- Or run F36 on a runner with F57's trial AD, where it passes as the rest stands. Without AD, the runner can check the rest's chain-level part only on tracks 1, 5, 9 and 13 (1-based).

### F56. The gate's two F36 cases never run the loader: `step_scenes` does not set `audit_guard_scenes.LOAD`, so "the loader's real sequence" is 235 blocks of ringing samples with no packet and no VERIFY (the gate: a check that tests less than it says). Measured

**Severity:** medium, for the gate. Not a unit risk: v1.13's candidate passes the real case (below).

**What happens.** `audit_guard_scenes.keep_smp` sends the loader's packets and its VERIFY only while the module's `LOAD` is set. Only its own `main()` sets it (`globals().update(..., LOAD=c.change if c.load else None)`). The gate's `step_scenes` sets `S.VERIFY`, `S.REC` and `S.LINK` and never `S.LOAD`, so `load=1` in a case's text changes nothing but its length. It has been so since the cases came in (v1.09, `97e2b4d7`; `0b7fee09` moved them to the auditor's block 10 and 235 blocks).

**Measured** (`scripts/audit_smprest_chain.py`, `--load 0` is the gate's path, `--load 1` is `audit_guard_scenes.py`'s):

| tree, case | loader | link packets good / bad | VERIFY done | F36: ended, left out | TRX-CH notes heard (of 28) |
|---|---|---|---|---|---|
| `exp/smprest`, six samples, as the gate runs it | off | 0 / 0 | 0 | 6, 7, 10 (F57), 0 | 28, 28, 28, 28 |
| `exp/v114-dens` (the v1.13 candidate), six samples | **on** | 224 / 0 | 1 | none, 0 | 28, 28, 28, 28 |
| `exp/v114-dens`, eight samples | **on** | 224 / 0 | 1 | none, 0 | **26, 23, 18, 27** |

- So the real case still passes on the v1.13 candidate: no sample ended or left out. Under the real load the four drums give way instead (track 3 hears 18 of 28 notes; ran 131 of 227 blocks). That is the guard's order (ringing samples kept), the same trade pass 20 saw on the stereo line, and F36 does not look at the drums.
- **It also explains pass 20's unreconciled count** (18 sample voice-blocks out with AC by my script, 2 by the gate's check): my script runs the loader, the gate's step does not.
- The negative control the docstring names (v1.08 ends voices 9 and 10, 101 left out) was run on 2026-12-16 with the scripts copied into its tree; the bench note does not say whether through the step or `audit_guard_scenes.py`. Through the step it could not have run the loader either.

**Suggested fix:**

- In `step_scenes`, beside `S.LINK`: `S.LOAD = c.change if c.load else None` and `S.SLIP = c.slip`.
- Then check that the loader ran: `S.LINK_SEEN[0] > 0` and the VERIFY done word set, so a harness change cannot empty the case again unseen.
- Rerun its negative control (v1.08 CHANGE) through the step, and decide whether F36 should also bound the drums' lost notes under the load.

**Applies to the sibling firmware:** if it ported `step_scenes`' load cases.

### F57. In the runner, stock's chain leaves 12 of the 16 track buffers silent, from two misreadings in digikit: engine init sets up the per-track stage state of tracks 0, 4, 8 and 12 only (a blank Type 7a MODIFY scaled by four, sw `0x1c8cb8`), and the amp's trigger cells are moved one byte wide where the loop steps two (sw `0x1c9abd..0x1c9acf`), so odd tracks never start their envelope. The stock-identity check, the rests, the park and the sample rest read zeros there (the gate, every tree, the stock image included; the firmware is not affected). Measured, with a trial fix (AD) under which every track tested sounds

**Severity:** high, for the gate's reach. **Not a unit risk:** the firmware is not touched; a unit plays all sixteen tracks.

**Measured.**

- **The stock image, no code of ours** (`scripts/audit_chain_tracks.py`, new): stock WaveTone on tracks 0..13, all struck on block 1. After the chain only tracks 0, 4, 8 and 12 carry anything (-20 and -37 dB by block 4); the other ten are exactly 0.0 on every block. The mod's image is the same.
- **The same in every scene I ran:** F36's scene on `exp/smprest`, on `exp/v114-dens`, with trial AC, and on the stereo line's runner (`stab/stereo-v111`, with G12/G13/6b): post-chain blocks only on tracks 0, 4 and 8; the PERC drums on tracks 1-3 too.
- **Where it happens** (a write watch on the buffers, F36's scene, block 3):
  - our sample machines write tracks 4 and 5 alike (peaks 0.756, 0.746);
  - stock's first stage (sw `0x1cdbe4`) leaves both at about 1.19;
  - **the next stage, sw `0xb80c60`, writes track 4 at 0.072 and track 5 at exactly 0**; everything after works on that.
  - The stage is handed a per-track record at `0x24f320 + 0x70 t` (and the buffer pointer `0x254a60 + 4t`, which is right for every track).
- **The records:** in the engine-init snapshot, only every fourth record holds anything (0.995, 32, 1/32 and three filter-like coefficients); the rest are zeros.
- **Who writes them** (a write watch on engine init, `sharc_waverider_voice.run_init`, 5,019,618 instructions):
  - the init routine at sw `0xb80ba5..0xb80bf5` runs once per track, **16 times, writing records 0, 4, 8, .. 60**: a 0x1c0-byte stride, four times the record;
  - so 12 of the 16 records stay zero, and **12 records are written past the table's end** (`0x24fa20..0x250dcc`, where the caller's next per-track table starts, `0x24fa20`).
  - Its pointer comes from the caller's `I0 = MODIFY(I2, M2)` at sw `0x1c8cb8`: a Type 7a with `w` and `l` both 0 (blank), which digikit scales by the normal word, x4. The same family as F53's Type 7b (pass 19: digikit scales blank 7a and 7b alike).
- **That site unscaled alone, the snapshot rebuilt under it** (trial AD's first part; 15 corrections in init, the first entry has M2 = 0):
  - stage `0xb80c60` now passes every track (tracks 2 and 3 alike at 0.099);
  - after the chain, tracks 0, 2, 4, .. 12 carry sound, the odd ones still 0.0: they stop at the amp, whose envelope never starts on an odd track (its state word stays 5 where the even tracks go to 2; the zeros come from the branch at sw `0xb804e5`).
- **The second site:** the amp reads each track's trigger cell as one byte, `ENGINE + 0x1390c + t` (`0x254ba4 + t`). The loop that moves the pending cells into those (sw `0x1c9abd..0x1c9acf`) steps its pointer 2 bytes at a time, 8 times, with Type 3d/4d accesses (`l = x = w = 0`) that digikit makes one byte wide. So it moves the cells at even offsets only, reading at the same doubled stride: an even track reads its own flag by the two errors cancelling, an odd track's cell is never written. Taking that loop's accesses as two bytes (trial AD's second part, runtime only) completes it.
- **Trial AD, both parts** (`docs/qa/data/f57-trial-AD.patch`, on top of trial AC-main; the engine-init snapshot rebuilt under it):
  - **the stock image, tracks 0..13: all fourteen carry sound after the chain** (-19 dB on tracks 0..6, -21 dB on 7, -35.6 dB on 8..13 by block 4). Why tracks 8..13 sit 16.6 dB under 0..6 is not followed; it was so for 8 and 12 before too;
  - **`exp/smprest` with AC and AD, F36's six-sample case as the gate runs it: no sample ended, none left out, the drums hear 28 of 28.** Every sample track reads -25 to -42 dB after the chain; their counts stay 0 until their own sample goes quiet (GATE 1 from about block 120).
- **The stereo line's runner** (G12, G13, the 6b SIMD fix; its own `_g13` snapshot): the same four tracks, 0, 4, 8 and 12, carry anything, but stock WaveTone comes out at about -83 dB there (main's runner: -20 dB). The site above added to G12's window and that snapshot rebuilt under it (G12 fired 15 times in init) changes nothing on that line: under G13 its init differs, not followed in this pass.
- **The level (checked after the first write-up; not F57's):** on the tracks it passes, stage `0xb80c60` scales by 0.0626, -24.07 dB, which is v0.63's `TRK_HW_DB`. But its coefficients say it is by design: it is a DC blocker (pole 0.99869) whose b0 = -b1 = 0.0624591 = (1 + 0.99869)/2 x **1/16** exactly, an explicit headroom factor computed in init, the same with AD. So the unit most likely has it too, and the 24 dB the owner measured is gained back elsewhere (a stage the runner does not reach). I withdraw the guess that it is the same misreading.

**What it reaches in the gate** (every runner check that reads a track buffer after the chain on any track but 0, 4, 8, 12 reads 0.0):

- **`stock`, the "types 0-4 bit-identical to stock" step:** its kit puts WaveTone, FM Tone, FM Drum and Swarmer on tracks 1 to 4. Run here on `exp/v114-dens` as it stands, the stock run's peaks after the chain are 0.0 on all four (`peaks_stock`; FM TONE's track holds NaN bits, F49/F53). So its post-chain comparisons ("all 16 track buffers bit-identical", "tracks 1-15 bit-identical to the stock run" with each machine of ours on track 0) compare zeros, and "stock machines wrote their tracks (non-zero bits on at least one of tracks 1-4)" passes on words whose bits are not all zero though their peak is 0.0. **With AC and AD all ten checks still pass, now with WaveTone's track at a peak of 0.070 and FM TONE's at 0.0001**; FM DRUM's and Swarmer's stay 0.0, silent in the runner for another reason (not followed). (FM TONE's NaN of F49 most likely showed on track 2 because NaN times zero stays NaN.)
- **The rests (v0.29, v0.31) and F55:** a Monomachine or Machinedrum voice on those tracks reads silent after the chain from its first block and rests 64 blocks after its last strike, in every scene. On a unit it plays on. Scenes with notes longer than 64 blocks run lighter than a unit on those tracks.
- **F48's park (v1.12):** the step tests track 0 only. On the other tracks the runner would park a stock voice 8 blocks after its release whatever it sounds like; the runner cannot check the park there. On a unit the park reads the real chain. (v1.12's test 3, long releases, covers it on the owner's unit.)
- **`exp/smprest`:** as above; F36's failure.
- Not reached: the guard's cost words, `notes heard` (our voices' own output), the memmap, PERC/MnM model-against-DSP checks (before the chain).

**Suggested fix:**

1. Take trial AD (both sites), with `scripts/audit_chain_tracks.py` as its test (every struck track carries sound after the chain), its negative control `DNFW_F57=0 DNFW_F57B=0`, and the snapshot rebuilt under it (its name stays; build it once per tree). Then rerun every step that reads a buffer after the chain: `stock` (whose comparisons then see tracks 1 to 3 for the first time), the rests in `perc`/`mnm`, `park`, `scenes`.
2. Better, settle digikit's blank 7a/7b rule from the manual's encode table (pass 19's open item): F53 and F57 are the same misreading, and pass 19 showed that unscaling every blank 7a/7b breaks other things, so the rule is per encoding, not per site.
3. Until then, make the `stock` step's kit sit on tracks 4, 8 and 12 (and Swarmer in a second run), and add a check that every stock track carries sound after the chain at some block, so the step fails when the chain goes silent.
4. (`TRK_HW_DB` is not explained by F57: see "The level" above.)

**Applies to the sibling firmware:** yes, if its runner uses digikit's SHARC core (the same init, the same stage).

### Where the findings stand

- **New, waiting for a decision:** F56, F57; with trial AC (F53), F54 and F55 still undecided, five (the limit is eight).
- **Accepted and open:** F49, its silence (the voice word `+0x7c`); F57 may bear on it (FM TONE's track 2 is one of the twelve).
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Answered:** the build session's question on `exp/smprest` (above): the failure is F57's; with trial AD it passes. Port the rest with F55's condition either way.

## Pass 22, 2026-12-20, 16:47 (F56's fix checked; v1.12's corrected notes checked; Q-D-34 read against F35; F57 to the end)

**New since pass 21:** the build session's reply (`claude/REPLY-dn2mk2-to-stability-auditor-pass-21-2026-12-20.md`, 02:10 ET, addendum 03:20): F56 accepted and fixed for v1.13 (`exp/v114-dens` `173ba8fa`); F57 and trial AD accepted in principle for v1.14, not v1.13; `exp/smprest` held until AD is in, F55 undecided until then; trial AC and F54 unchanged (with the stereo line's test build). `main`: `05961d27`, `9417e612` (v1.12's notes). The bench: v1.13 LIGHTER's gate on `173ba8fa`, in this session's own parts since 09:20 ET (part 1 passed its steps). QA's assessment of 12-20: Q-D-34. Undecided at the start: F54, F55 (two; trial AC is parked with the stereo line's build, F57 is accepted).

### Checked

- **`173ba8fa` (F56): right.** `step_scenes` now sets the three globals `audit_guard_scenes.main()` sets per case and the step never did: `S.LOAD = c.change if c.load else None`, `S.SLIP = c.slip`, and `S.LINK_SEEN` back to `[0, 0]`. The new check reads `LINK_SEEN[0]` (the DSP's `good` count at the last packet block) and whether `vdone` at the last block's start differs from its value at block 10; with the loader's VERIFY asked at `at == 139` (block 149) and its 64 blocks of sums, the answer lands well inside 235 blocks. Its 224 packets in each load case are the figure I measured for the same scene in pass 21, and the build session's negative control (LOAD unset) fails the new check while F36 still passes, so the check is what makes the difference. One small strengthening, optional: also ask that `LINK_SEEN[1]` (packets refused) is 0. With `slip=0` none should be, and a refused packet in these cases would mean the scene's packets no longer match what `tdm_rx` takes, which the check as written would not notice as long as one got in.
- **`05961d27`, `9417e612` (v1.12's notes): right**, all three lines as suggested (SWARMER named; "about 47 dB under the signal" in both places; "the Monomachine's own DSP code run in an emulator").

### Q-D-34 (QA, 12-20: on v0.99 the sample slots read empty, sampling is impossible and the screen says NO LINK TO DSP, through reboots), read against F35: the same signature as Q-D-28, fixed in v1.05; the one difference, the reboot, fits a block lost at every power-on. Not a finding, not a unit risk

**What the screen says, from the code.** "NO LINK / TO DSP" is the RECORD box's text when the DSP's status has been heard within the last second but our last command's echo has not come back within one (`smp_page.c:2762`, `heard = rec_heard && FRAMES - rec_heard < 1500`; `rec.c:761`, `rec_link = -1`). Without status it would say "NO DSP / STATUS". So the DSP runs and sends; what it does not do is take our packets. Samples come over the same packets: the loader sends each chunk, asks VERIFY, and after seven wrong or unanswered tries stops with `fast_on = 0` (`link.c:1569`), until the next project load or power-on. Empty sample slots and a recorder that gets no echo are the two faces of that one stop.

**Against F35 (pass 12, Q-D-28):**

| | Q-D-28 (v0.99, v1.02) | Q-D-34 (v0.99) |
|---|---|---|
| samples load silent / empty | yes | yes |
| recorder, REC trigs | stop (their commands are packets) | "sampling impossible", NO LINK |
| stock tracks harsh, "8-bit" | yes (F28) | not said |
| a reboot | clears it | **does not** |

v0.99 is before v1.05, whose F28 patch puts the page word right after a lost block; from v1.05 a lost block costs one packet and the loader sends the chunk again (F35). So the update the reporter plans is also the fix for this mechanism.

**The difference.** F35's state lasts until a reboot because nothing else puts the page word back. It comes back at every power-on only if the unit loses a block at every power-on: the likeliest thing that happens at each power-on and not later is the last project's load (its machines' setup, then every sample's chunks and VERIFYs). That is a reading, not shown.

**What would settle it (for QA's questions, beside the three already planned):**

1. Do the stock machines sound harsh or "8-bit" on v0.99 while it happens? Yes: it is F28/F35.
2. A new empty project, then a power cycle: if samples and the recorder work, the old project's power-on is what loses the block.
3. On v1.05 or later with the old project: it should load. Then `dn2diag.py guard 60` right after power-on: `SLIPS` above 0 means that unit still loses a block at power-on (harmless since v1.05, but worth knowing why).

**Not a unit risk:** nothing here touches the hardware; F28's distortion is in the output and ends with the update.

### F57 to the end (the long task): the blank MODIFYs site by site; the tracks-8-to-13 gap is a third misreading (F58, trial AE); FM DRUM, Swarmer and FM TONE are still silent past track 0. Measured

Worktrees: `exp/v114-dens` `173ba8fa` (the v1.13 candidate) with trial AC-main and trial AD, the engine-init snapshot built under them here (2 min 27 s; the voice check passes on it). Probes: `docs/qa/data/pass22-runner-probes.patch` (environment switches in `sharc_dn2_fixups.py`, never gate settings), `scripts/audit_pre_post.py`, `scripts/audit_dump_tab.py`.

**1. Every blank Type 7a/7b MODIFY stock runs here, each on its own evidence** (the build session's plan for v1.14). One logged run (engine init and 13 dispatch calls) meets 18 sites (`docs/qa/data/pass22-blank-modify-sites.json`). In the same run 7a's `(nw)` form runs 44,912 times beside its blank form's 13,552, so the compiler emits both encodings in one program.

| sw | form, runs | I | M | read unscaled | under digikit's x4 | evidence |
|---|---|---|---|---|---|---|
| `0x1c8cb8` | 7a, init x16 | `0x24f320` | `0x70 t` | 112-byte records, end `0x24fa20` | only 0, 4, 8, 12 set up | F57 site 1 (trial AD) |
| `0x1c8ca6` | 7b, init x16 | `0x254bf4` | `28 t` | 28-byte records | 112-byte stride; its records 12..15 land on `0x255134` | the run-time writers (sw `0x1c92e6`, `0x1c9701`, `0x1c92ca`, `0x1c96ea`) write this table at 28 bytes a record |
| `0x1c8dc5` | 7b, init x16 | `0x255134` | `56 t` | 56-byte records, end `0x2554b4` | 224-byte stride; records 4..15 written past the end, up to `0x255f6c` | init writes 56 bytes a record; the run-time reader (sw `0x1c9afc`, `0x1c9b04`) reads `+0x1c`/`+0x24` of each **56-byte** record |
| `0x1c90a2` | 7b, dispatch x208 | `0x2412a0` | `576 t` | ends at `0x2436a0` | overlaps the next table | `0x2436a0` is the next site's base |
| `0x1c9069` | 7b, dispatch | `0x2436a0` | `780 t` | ends at `0x246760` | overlaps | `0x246760` is the next site's base |
| `0x1c9097` | 7b, dispatch | `0x246760` | `744 t` | ends at `0x2495e0` | overlaps | `0x2495e0` is the next site's base (in M) |
| `0x1c905f` | 7b, dispatch | `0x55c t` | `0x2495e0` | `0x2495e0 + 1372 t` | `0x925780 + ..`, outside L1 | M holds a base |
| `0x1c90e1` | 7a, dispatch | `20 t` | `0x250160` | `0x250160 + 20 t` | `0x940580 + ..`, outside L1 | M holds a base |
| `0x1c9af6`, `0x1c9b0a` | 7a, 7b, dispatch | 0 | `0x80000000` | DDR's base | 0: the runner's null page | |
| `0x1c9b1e`, `0x1c9b2a` | 7a, x6,448 each | 4, 8, 12 .. | `0x80000000` | `0x80000004` .. | 4, 8, 12 ..: the null page | (F49's null-pointer reads may be these; not checked) |
| `0x1c9aac` | 7a, dispatch | `0x2547b4` + | 44 | 44 a step | 176 a step | not settled |
| `0xb83cf9` | 7a, init x16 | `0x800588f8` .. | -248 | | | not settled |
| `0xb83c9c` .. `0xb83cae` | 7b, x1 each | `0x80059122` .. `25` | 1 | byte pointers | | likely unscaled, not shown |
| (`0xb85332`, pass 19) | 7b | | 4 | | | F53's site, unscaled by behaviour |

- The four dispatch tables tile exactly under the unscaled reading (`0x2412a0` → `0x2436a0` → `0x246760` → `0x2495e0` → `0x24eba0`). Under x4, track 4's record of each lands on track 0's record of the next, and tracks 5..15 land mid-record: every block, tracks' states overwrite each other.
- So 12 of the 16 distinct sites (with F53's, 13) point to unscaled and none to x4. Three are not settled.

**2. Every blank 7a/7b unscaled at once** (`DNFW_BLANK=all`, the init snapshot rebuilt under it):

- WaveTone on tracks 0..13: unchanged to 0.1 dB (the gap below is not these sites).
- FM TONE: its NaN is gone (pass 19 saw the same).
- FM DRUM: tracks 2, 3 and 7, which sound with AD, go silent.
- The voice check "the stages before the amp keep our wavetable" fails (gain 0.00016, correlation 0.085), as in pass 19. **One site does it:** `0x1c8dc5` alone unscaled fails it; every other site unscaled passes (and `0x1c8ca6` alone passes). Under x4 that site's records 4..15 are written past its table's end (`0x2554b4..0x255f6c`); unscaled, nothing is. So the check passes only while those out-of-table writes happen. **Which words** (followed after the first write-up, `scripts/audit_dump_words.py` and a read watch on `0x2554b4..0x255f6c`): the dispatch reads a run of 564-byte records there (`0x25566c + 0x234 k`, five of them, set up by sw `0x1c1733` in init; read by sw `0x1c9056..0x1c92c4` every block, just before the writers of the gain table F58 is about). Under x4, table B's record 6 lands on the first of them, so in AD's snapshot its words `0x255680..0x25568c` and `0x25569c..0x2556a8` hold B's smoother (0.995, 32, 32, 1/32) where its own init left zeros, and the dispatch reads them (sw `0x1c916a`, `0x1c9283`, `0x1c910f`, `0x1c9130`, `0x1c9132`). With `0x1c8dc5` unscaled they stay 0 and track 0's stage before the amp comes out at 0.00016. So the voice check has been passing on a ramp borrowed from another table. In the right layout those words are 0 after init, and on a unit something at run time must set them (a note, or a parameter from the ColdFire) that the runner does not feed: the same kind of gap as FM DRUM's silence below. **Checked:** with `0x1c8dc5` unscaled, `audit_chain_tracks.py` (which strikes every track) comes out exactly as under AD, and by its last block the dispatch reads 0.992 at `0x255684` and 1.0 at `0x25569c`: a struck note sets them. The voice check hand-arms its oscillator without a note, so in the right layout nothing sets them. Its fix is to strike the note.
- **The rule's state:** the evidence says "blank = unscaled" at every site it settles, yet taking all at once changes what the gate's checks were set on. Site by site, as the build session plans, is right. When `0x1c8dc5` goes in, the voice check needs a struck note (which sets those words), not new figures tuned to keep it passing.

**3. Why tracks 8..13 sit 16.6 dB under 0..6: F58 below.** It is not a blank MODIFY.

**4. FM DRUM, Swarmer and FM TONE past track 0** (`audit_chain_tracks.py --typ 2/3/0`, with AD): FM DRUM sounds on tracks 2, 3 and 7 only, Swarmer and FM TONE on none of 1..13. The same with every blank unscaled and with trial AE. `run_blocks`' `machine` tap is the type-5 loop's (after `0x1c944c`), before stock's engines render, so a value watch on the sixteen track buffers (`DNFW_VWATCH`, the largest value each writer writes on each track) followed them instead. **The silence is before the chain, in the machine:** WaveTone's render (sw `0x1c6f2b`, `0x1c6f36`) writes 1.0 on all fourteen tracks, but FM DRUM's writers (sw `0x1c79a1`, `0x1c79af`, `0x1c8a65..0x1c8a82`) write only zeros, on every track. What FM DRUM's tracks 2, 3 and 7 carry first appears at sw `0x1c949e`, a stage after the machines (it writes 1.6 on every WaveTone track), and on tracks 2, 3, 4, 6 and 7 only: something reaches those buffers there that is not FM DRUM. So with AD the chain passes all sixteen tracks; what is left is that the runner never starts (or renders as zero) an FM DRUM voice, and by the same reading Swarmer's and FM TONE's. Next: follow FM DRUM's trigger from the frame into its render, and what sw `0x1c949e` adds. One more sign for the unscaled reading, from the same run: FM DRUM's render (sw `0x1c7908..0x1c798d`) reads its per-track words at `0x246760 + 0x1f4 + 744 t`, the table of dispatch site `0x1c9097` at **744** bytes a track (unscaled), while that site, at digikit's x4, puts each track's record 2,976 bytes apart: past track 0, only the group at 4 x 744 holds running words (`+0` = 1.0, `+0x14` = 0.9999), and that is where x4 puts track 1's; the other groups hold only a default (`+0x1c` = 1.0). With every blank MODIFY unscaled the two agree, and FM DRUM is still silent, so its trigger is a second matter.

**5. The `stock` step with AC, AD and AE: PASS** (all ten checks, 132 s). Its stock run's peaks after the chain: track 0 0.0195, WaveTone (track 1) 0.094 (0.070 with AC and AD), FM TONE (2) 0.00018, FM DRUM (3) and Swarmer (4) 0.0.

### F58. In the runner, tracks 7 to 15 take their gain after the amp from another track's record: digikit steps a long-word access's index by 8 bytes a unit where stock's table is laid out in 4-byte units (sw `0x1c99f3`). Tracks 8..15 read a gain no track writes (16.6 dB under) and track 7 reads track 14's (the gate, every tree; the firmware is not affected). Measured, with a trial fix (AE) under which all fourteen tracks match

**Severity:** medium, for the gate's reach. **Not a unit risk:** the firmware is not touched.

**Measured** (14 tracks of stock WaveTone, AD's worktree):

- The 16.6 dB is made in the loop after the amp (pass 21's sw `0x1c9a16..0x1c9a2e`). Its input, a DDR buffer per track (`0x804acf90 + 0x80 t`), peaks at 0.152 on every track 1..13. The other factor is a gain it reads from `0x254bf4 + 56 t`: 0.7385 on tracks 0..6, 0.577 on track 7, 0.1096 on 8..15. 0.7385/0.1096 is 16.6 dB, and 0.577/0.7385 is track 7's 2.1 dB.
- The table at `0x254bf4` holds 32 records of **28** bytes. They are written at 28 bytes a record: records 0..15 by sw `0x1c92e6`/`0x1c9331`/`0x1c9334` (every block) and `0x1c9701`/`0x1c9709`/`0x1c9714` (the 14 WaveTone tracks); records 16..31 by sw `0x1c92ca`/`0x1c9323`/`0x1c9326` and `0x1c96ea`/`0x1c96f0`/`0x1c970b`. Each writes words `+0`, `+4`, `+8` (and `+20`) of a record.
- The reader, sw `0x1c99f3`, is a Type 4b `R2 = DM(I5, 7)` with `l = x = w = 1`: a long-word read with a post-modify of 7. digikit steps I5 by 7 x 8 = 56. It then reads `+8` with a Type 15b at I5 - 20 (sw `0x1c99fb`). So track t reads record 2t's `+0`/`+4` and record 2t+1's `+8`: track 7 reads record 14 (track 14, a MIDI track in this scene), and tracks 8..15 read records 16..30, which no per-track writer writes as theirs.
- **Stepped by 7 x 4 = 28** (trial AE, this one site), track t reads record t's `+0`, `+4` and `+8`: exactly the three words the writers write. All fourteen tracks then come out alike (-20.5 dB on block 3, -16.4 on block 4, track 0 and 7 included). The voice check and the `stock` step pass; with `DNFW_F58=0` the gap is back.
- **The general long-word rule is not settled.** Of the 62 long-word sites the voice script's run meets (53 Type 4b, 9 Type 3b), 30 of the Type 4b step by 2 and all nine Type 3b by M = 2: consecutive 64-bit pairs in 4-byte units, the same reading as AE. But stepping every long-word post-modify by 4 stops engine init at sw `0x1c4610` after 8,853 instructions (an unseeded read). digikit's own init help (the "17a companion" that fills the sine table's odd half) looks built on the 8-byte stepping, so the global rule needs that unwound first.
- Three more dispatch sites walk per-track tables with long-word steps: sw `0x1c9114` (5: 20 bytes in 4-byte units, the stride of the table at `0x250160` when `0x1c90e1` is read unscaled), `0x1c9aef` (7, like `0x1c99f3`) and `0x1c90f4` (24). All four stepped by 4 at once: tracks 1..13 alike, but track 0 3 dB under them. Not taken. Next pass.

**What it reaches in the gate:** every check that reads a track buffer after the chain on tracks 1..15 reads it at another track's gain. That is the `stock` step's tracks 1..4 (they read records 2, 4, 6 and 8), the rests' quiet counts, F48's park and the sample rest's count. It does not reach the voices' own output or the cost words.

**Suggested fix:** take trial AE (`docs/qa/data/f58-trial-AE.patch`, on top of AC-main and AD; runtime only, so the snapshot stays AD's) with AD, in the same v1.14 branch. Its test: `scripts/audit_chain_tracks.py` reads every struck track alike (the scene's tracks share one sound). Its negative control: `DNFW_F58=0`. Settle the other three long-word sites, and the general rule, on their own evidence, as for the blank MODIFYs.

**Applies to the sibling firmware:** yes, if its runner uses digikit's SHARC core (the same stock chain).

### Where the findings stand

- **New, waiting for a decision:** F58 (trial AE). With F54 and F55 (F55 waits for `exp/smprest`) that is three; trial AC is parked with the stereo line's test build. The limit is eight.
- **Accepted:** F56, fixed in `173ba8fa` (checked above); F57, for v1.14 with trial AD (this pass's site table is for its per-site work); F49, open: with every blank MODIFY unscaled its NaN goes (as in pass 19), and the null-page pointers of sw `0x1c9b1e`/`0x1c9b2a` (DDR's base scaled to 0) are candidates for its null pointer, not checked.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Answered:** nothing was asked of me in the reply. Q-D-34 read against F35 (above).

## Pass 23, 2026-12-20, 22:47 (the PERFORM crash, Q-D-20/21, found and reproduced: F59, with trial AF; v1.14 still has it; PERFORM's cost in the audio interrupt: F60, with trial AG; F58's trial AE corrected and replaced by two general rules, AH, under which Swarmer sounds on every track; the runner's test frames are not the unit's: F61; v1.13's release checked)

**New since pass 22:** v1.13 LIGHTER published (`f47b52b2`, `e337f1cf`; its tree is `173ba8fa` plus the notes; the gate record on `builds` has 85 gates, none failed). `stab/perform-back` `e5a3653f`, `82304f71`: PERFORM back on for v1.14 (the owner's decision of 12-20), MODULATION SETUP hardened, a new gate step `performwalk`; its full gate is running in the build session. No reply to pass 22 yet. Undecided at the start: F54, F55, F58.

### F59. PERFORM's MODULATION SETUP overwrites stock's own code when a target is a MIDI track's CC value: it gives both symptoms of Q-D-20/21. `82304f71` (v1.14) still does it on the active track (high; ColdFire). Measured, with a trial fix (AF)

**Severity:** high. A crash that needs a power cycle, on a released feature (v0.69 to v1.01) and in the next release. **Not a unit risk:** the damage is four bytes of code in RAM, and a power cycle reloads it. PERFORM is off in v1.02 to v1.13, so nothing published today has it.

**The mechanism, from the disassembly:**

- `dest_names` asks a set for a parameter's name through its vtable's `+0x58`, as stock's LFO page does. That function **returns a `std::string` by value**: the caller passes, in `%a0`, the address of a 4-byte string object. Stock does (`0x400c2626 movea.l %d5,%a0`, a stack slot, and the string's destructor `0x401ccbee` at `0x400c265c`).
- A C function pointer cannot say so. perf.c calls it as `u32 f(void *, int)`, and `%a0` holds whatever the compiler left. In both builds that is the function's own address: v0.96 `0x46ae0690 movea.l 88(%a1),%a0` then `0x46ae0694 jsr (%a0)`; v1.14 `0x46ae08c6 jsr (%a0)`, with `%a0` from `vfn()`.
- So `0x40036a06` (the MIDI set's name function, vtable `0x401db994`) stores the new string's pointer over its own first instruction (`link.w %fp,#-24`) and returns `0x40036a06`. v0.96 then printed the bytes there as the name.
- The next call runs a heap pointer as an instruction: SETUP's next draw, or stock's own LFO page on a MIDI track. On the unit the instruction cache may still hold the old line for a while, which would make the crash look random.
- Only records 168..183 reach that call: a MIDI track's CC values VAL1..VAL16, slots 33..48, all LFO destinations (mask `0x1e00`). From a fresh target (slot 0) **one step left on G wraps to slot 48, VAL16**.

**Reproduced** (ColdFire emulator; v0.96 rebuilt from its tag, v1.14 rebuilt from `82304f71`, sha256 `c7b697ec…` as the build session's own file). Track 1 active and really MIDI (its bit in the kit's mask, `kit + 0x5cda`); [MOD] + [FX], A pushed, F to T1, G one step left:

| | v0.96 | v1.14 |
|---|---|---|
| the target's two lines | `CC`, `D~&` (the reporter's "random letters") | `CC`, `--` |
| bytes at `0x40036a06` | `4e56ffe8` → `447e269c` | `4e56ffe8` → `447e269c` |
| next draw | EXCEPTION, vector 4 (illegal instruction), PC `0x40036a06` | the same |

**What v1.14 changes.** On a track that is not the active one it now uses the record's own name, so that road is closed. On the active track it still makes the call. Its new checks all pass, because the set, the vtable and the function are genuine. `safe_name` then refuses the garbage, so the screen reads `--` while the code is already overwritten.

**How sure is it that this is what the reporters met?** The second report (letters, then the exception) is what the emulator shows, letter garbage included. The first (an exception as the destination knob turned) fits only if the target was a MIDI track, which that report does not say. No other track can reach the call: no audio machine's slot table holds a record 168..183 (the five stock tables, the filter and the sound tables read from the boot snapshot), and the build session's walks of every custom machine on audio tracks were clean. Worth one question to the first reporter: was the macro's target a MIDI track?

**Why the walks and `performwalk` missed it.** `emu_machine_boot.py --types` writes the sound's machine byte. A track is MIDI by its bit in the kit's mask (`0x40031274` reads `kit + 0x5cda`), so T5 and T14 with type 4 still answer with the audio set, which has no VAL records. The build session's control walk on the old SETUP code was clean for the same reason. The gate's arp step already pokes that mask (`ship_gate.py`, `midiarp`).

**Trial AF** (`docs/qa/data/f59-trial-AF.patch`, on `82304f71`; run `gen_waverider_code.py` after it):

1. The name function is never called. Every record is named by the record's own name, as v1.14 already does for the other tracks. VAL10..VAL16 read `VL10`..`VL16`: four characters would show all of them as `VAL1`.
2. `performwalk` gains a second walk on the same power-on: tracks 1 (active) and 2 really MIDI, G over VAL16..VAL1 on both, then the 32 bytes at `0x40036a06` compared with stock's, and the record G stopped on, so the check cannot pass without reaching them.

**Results** (`ship_gate.py --only performwalk`, the whole step, about 25 minutes): **PASS on `82304f71` with AF and AG; FAIL on `82304f71` itself**, on the three new checks only (EXCEPTION; the walk stuck on VAL16; the code changed), its own checks passing. AF alone, on the same walk: no fault, stock's function untouched on both tracks; `82304f71`: 103 faults. `perform`, `performrec`, `fastpaths` and `code-fresh` pass on AF with AG.

**Are there more calls like it?** `scripts/audit_abi_inputs.py` reads every stock function our C calls through a cast (70 in this tree) and reports any that reads `%a0`, `%a1`, `%d0` or `%d1` before writing it. None does. Its control, the three name functions, is found. Over the compiled chunk's 92 stock addresses, only the jump and slides hooks do, and those are assembly that sets them. The remaining vtable calls (`slide.c`, `+0x28` and `+0x10`) return plain values.

**Applies to the sibling firmware:** yes, if it took PERFORM from v0.69 to v1.01.

### F60. PERFORM's offsets cost the audio interrupt up to 23,000 instructions a frame, and 17,500 with every macro at 0, on top of an interrupt of about 40,300 (medium; ColdFire). Measured, with a trial fix (AG)

**Severity:** medium. With enough targets the interrupt can run longer than its frame: the screen and keys stall and notes come late, until macros are cleared (`docs/timing-model.md`, "the ISR starves the UI"). Not a unit risk.

`pf_apply` runs in the audio interrupt every frame. For every target with a depth, it walks all sixteen voices, reads each one's track and sound, and applies or puts back a cell, whether the macro is at 0 or not. Counted with the harness of `test_interrupt_fastpaths.py` (`test/audit_perform_cost.py`; perf.c compiled and run alone):

| scene | v1.14, instructions a frame | share of the stock interrupt | trial AG |
|---|---|---|---|
| no target | 6 | 0 % | 6 |
| 1 target, macro at 100 | 599 | 1 % | 485 |
| 8 targets (one a macro), at 100 | 4,616 | 11 % | 1,351 |
| 40 targets over 16 tracks, **every macro at 0** | 17,505 | 43 % | 1,840 |
| 40 targets over 16 tracks, at 100 | 22,985 | 57 % | 6,480 |
| 40 targets on one track holding all 16 voices, at 100 | 37,382 | 93 % | 25,973 |
| the frame after a knob moved, 40 targets at 100 | 39,278 | 97 % | 7,266 |

**Against the room there is.** On a unit the interrupt takes about 55 % of the frame on average and peaks at 75 to 83 % (`docs/coldfire-tasks.md`). If instructions cost our loop what they cost stock's code, 17,500 more is about 24 % of a frame: the peaks reach 99 to 107 %. That conversion is an estimate, not a measurement on a unit. The gate has no scene with more than a few targets: `perform` sets one a macro.

**Trial AG** (`docs/qa/data/f60-trial-AG.patch`, on top of AF): each track's voices are found once a frame, a target walks only its own voices and the ones it still holds, and a turned macro no longer matches the whole old list against the new one. `test/audit_perform_same.py` plays the old and the new code side by side on 4,800 random frames (macros turned, targets added, moved and cleared, PERF MUTE, voices moved between tracks, stock rewriting cells): the whole mirror is identical after every frame. Its control (AG with the put-back left out) fails at frame 117. `test_interrupt_fastpaths.py` passes on it (9).

**The whole interrupt at its real cadence** (`emu_waverider_menu.py --isr-frame 75000`, about 600 frames; the kit of `performwalk`; the emulator's voices all belong to track 1 there):

| | v1.14: mean, peak | AF + AG: mean, peak |
|---|---|---|
| no target | 41,724, 47,895 | 41,724, 47,878 |
| 40 targets, macros at 0 | 53,396, 59,994 | 42,962, 50,514 |
| 40 targets, at 100 | 57,119, 65,378 | 44,199, 50,514 |

**Suggested:** AF alone is what v1.14 needs. AG is contained and tested, and can ride with it or follow; if it follows, the release notes should ask testers to keep to a few targets a macro. For the gate: a count of `pf_apply` at 40 targets with a ceiling, in `fastpaths`.

**Applies to the sibling firmware:** yes, with PERFORM.

### Checked

- **v1.13 LIGHTER's release: nothing found.** Its tree is `173ba8fa` (checked in passes 21 and 22) plus `FIRMWARE.md` and the notes. The record's sha256 is the notes'. PERFORM is off in it, as the notes say.
- **`82304f71`'s other hardening: right as far as it goes.** `vfn`, `safe_name` and the clamps do what they say. `pf_dbg` still names the last destination asked. perf.c's +Drive buffer is not 16-byte aligned, unlike the library's: stock's driver copies through its own buffer in that case (`0x4012c634`, `0x4012c840`), so it is safe.
- **PERFORM's clamp is stock's.** Its offsets clamp a cell to 0..0x7FFF, not to the parameter's own range. Stock's modulation apply (`0x400db22c`) does the same (it saturates, with no per-parameter limit), so a macro sends the DSP nothing stock's own modulation cannot.
- **`performwalk`'s comment** says the kit holds MIDI; it holds the MIDI machine byte on tracks that are not MIDI (above).

### F58, continued (the long task): trial AE was wrong, and the two misreadings are general rules (trial AH). Under them WaveTone and Swarmer sound on all fourteen tracks. Measured

**Correction to pass 22: do not take trial AE.** Its fixup returned before the runner's long-word fixup (G3), so at sw `0x1c99f3` the index was stepped right but the register pair was never loaded. The tracks came out alike, but 11.7 dB louder than with the pair loaded. The same slip was in pass 22's probe `DNFW_LW4`: "stepping every long word by 4 stops engine init at sw `0x1c4610`" was that slip, not the rule. With the pair loaded, init returns after the same 5,019,618 instructions.

**A second site proves the step.** Swarmer's render reads its voice's state at sw `0x1c8638`, a long word with a post-modify of 31. Stepped by 31 x 8, the index lands on the voice's table of buffer pointers, and the render's next writes (sw `0x1c867d`, `0x1c8692`, `0x1c8694`) go over the pointers at `+0x518` and `+0x51c`: engine init left `0x266e10` and `0x266e90` there, and after one block they hold `0x68c78` and `0xffffc10a`, on every track. The render then mixed from those addresses and read zeros. Stepped by 31 x 4, the same writes land on the three state words the render has just read (`+0x498`, `+0x49c`, `+0x4a0`): a read, an update and a write back.

**Trial AH** (`docs/qa/data/f58-trial-AH.patch`, on AC-main and AD; it replaces AE; `DNFW_AH=0` puts the old reading back) applies two rules everywhere, engine init included:

1. A Type 7a or 7b MODIFY with both size bits 0 adds M unscaled (F53, F57's first site, pass 22's table).
2. A long-word Type 4b or 3b post-modify steps its index by the modifier x 4. The pair is loaded or stored as before.

Fourteen tracks of each stock machine, struck on block 1, peak on block 4 (`scripts/audit_frame_header.py --set none`):

| machine | AC + AD | AC + AD + AH, init rebuilt |
|---|---|---|
| WaveTone | tracks 0..6 alike, 7 and 8..13 lower (F58) | -19.0 dB on all fourteen |
| Swarmer | a stray signal on track 0, silent on 1..13 | **-32 to -49 dB on all fourteen** |
| FM TONE | a stray signal on track 0, NaN on track 1 | silent on all fourteen, no NaN |
| FM DRUM | stray signals on tracks 2, 3 and 7 | silent on all fourteen |

- Swarmer's levels differ from track to track; each track's oscillators start at their own phase, which would do that (not checked).
- What FM TONE and FM DRUM showed before was not theirs: it goes when the state stops being overwritten. They are now silent for one reason common to every track. That is the next step.
- The gate's `stock` part passes under AH, all eight checks (93 s). Note that it still compares FM TONE and FM DRUM as silence in both images.
- **`park` under AH (F48, v1.12's park): three of its four checks pass. "Their next note is the unparked one's and strikes on the same block" fails**, because FM TONE and FM DRUM never sound there: no strike is found with the park or without it. WAVETONE passes (1.3e-32, struck on block 45 both ways), "a held note is never parked" passes, and the instructions given back are 11,113, 8,748 and 8,643 a block. So for FM TONE and FM DRUM the check as it stands today has been comparing stray signals, not notes. That weakens the runner's evidence for parking those two machines. It does not show a fault: on a unit both sound, and the park waits for a released and silent voice.
- The voice check "the stages before the amp keep our wavetable" fails under AH, as pass 22 found for the blank site `0x1c8dc5`: it arms its oscillator by hand, without a note. It needs to strike one.

**Suggested:** take AH in place of AE and of AD's first site, as two rules with one switch, in the v1.14-or-later runner branch; rebuild the init snapshot under it; give the voice check a struck note in the same commit. The rules move every reading taken after stock's chain, so not in the same gate as a DSP change.

### F61. The runner's test frames are not the ones the ColdFire sends: every test note is struck and released in the same block, and header words the unit always sends are 0 (medium for the gate; the firmware is not affected). Measured

**The ColdFire's own frames** (the emulator's, before, at and after a key on track 1) against `dnfw.waverider.frame.init_frame`:

| header offset | the ColdFire | `init_frame` |
|---|---|---|
| 34, 38 (masks) | the track's bit at the note | set |
| **36, 40 (masks)** | the track's bit **at the release** | **set at the note too** |
| 52 + 2 t | `0x6400` after a note (a velocity of 100) | 0 |
| **84 + 2 t** | 3, on every track, always | 0 |
| 0; 212; 216 | 3; `0xffff`; `0x25f8` | 0 |

- `Frame.trigger()` sets all four masks by default, and every DSP part of the gate strikes its notes that way. The coupled steps use the ColdFire's own frames, so they are not affected.
- **What it changes:** stock WaveTone comes out 9.1 dB lower with the ColdFire's words (-28.1 against -19.0 dB, all tracks). With 84 + 2 t alone set to 3 and the rest at 0 it is silent, so those words are read together with the others. The velocity word and the split masks alone change nothing on WaveTone.
- **What it can hide:** anything that depends on a note being held. F55 (a held note that rests) and the sample rest's "only after the release" are such cases, and a part that strikes with these frames never has a held note.

**Suggested:** `trigger()` sets 34 and 38, a new `release()` sets 36 and 40, and `init_frame` fills the five words. It moves levels, so take it with the runner's other fixes (AH) and new references, not on its own. First settle what 84 + 2 t selects (next pass).

**Applies to the sibling firmware:** yes, if its runner builds frames with the same module.

### Where the findings stand

- **New, waiting for a decision:** F59 (**before v1.14 is published**), F60, F61. With F54, F55 and F58 that is six; the limit is eight.
- **Accepted, in hand:** F57 (AD, for the runner branch; its first site is covered by AH), F53 (AC, with the stereo line's build), F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Q-D-34:** nothing new.

## Pass 24, 2026-12-21, 16:47 (v1.15's take of F59 and F60 checked; Q-D-36 explained: a VO-6 note whose consonant delays its vowel past 23 ms is ended by the voice's own rest before it begins, F62, with a trial fix AI; Q-D-35's fix read: the VOICES it keeps are not tied to their pattern, F63)

**New since pass 23:** v1.14 PERFORM published from `82304f71` (`42c4bb74`, `b2217e29`) with F59 as a known issue (`c566667c`); the build session's reply (`claude/REPLY-dn2mk2-to-stability-auditor-pass-23-2026-12-21.md`): F59 and F60 taken in v1.15 (`stab/v115-af` `86d0076e`, gating now), AE not taken, AH next on a runner branch of its own, F61 after AH. A negative control (`ctl/v114-performwalk` `eb67e76c`). `fix/voices-back` `29d75a47` (Q-D-35, VERSION 1.16). QA 12-21: Q-D-35 (a track stays on one voice after trying one of the added machines), Q-D-36 (the Monomachine VO machine does not play every note it is sent). Undecided at the start: F55 (held until AD), F61 (after AH), F58/AH (in hand); under the limit of eight.

### Checked: v1.15 is trials AF and AG exactly

- `86d0076e`'s `csrc/sampler/perf.c` and `scripts/ship_gate.py` are byte for byte `82304f71` with `f59-trial-AF.patch` and `f60-trial-AG.patch` applied (`diff`, both files). Pass 23 ran that tree's `performwalk` (PASS), `perform`, `performrec`, `fastpaths` and `code-fresh` (PASS).
- What else changed is `VERSION` (1.15) and the compiled chunk: `gen_waverider_code.py --check` passes on `86d0076e` (the chunk is what the sources compile to, the version included).
- AG's walk uses `of[live[i].trk & 15]`; a live target's track is always under 16, since `pf_publish` drops any with `trk >= 16` (a project's saved `NO_TRK` included), so the mask changes nothing.
- The negative control `eb67e76c` is `82304f71` with only the new `ship_gate.py`, as the reply says. Pass 23 measured the same step failing on `82304f71` on the three new MIDI checks only.
- Nothing found. v1.14's known-issue note (avoid VAL1 to VAL16 targets on MIDI tracks, a power cycle clears it) matches F59.

### F62. A VO-6 note never sounds when its consonant delays the vowel past 23 ms: consonant rows 6, 8, 9, 10 and 12 (CONS 37-42, 49-67 and 74-79, 31 of 128 values). The Machinedrum voice's own rest ends the note before it begins. A likely cause of Q-D-36 (medium; DSP). Measured, with a trial fix (AI)

**Severity:** medium. It changes how notes play: notes lost, on a released machine, in every release with VO-6 (the rule below is in v0.31, the oldest tag, and in v1.15). With consonants locked per step, only some of a pattern's notes sound, which is what Q-D-36's reporter describes. **Not a unit risk.**

**The rule.** Two rests count a voice's quiet blocks from its strike, and neither knows whether the note has begun:

1. `dnfw.md.voice.advance` (every Machinedrum and Monomachine voice): a block whose own peak is under 2^-21 adds one to the voice's `quiet` word, a louder one puts it at 0; at `QUIET_BLOCKS` (32, 23 ms) the voice is silent and not rendered until its next note. The strike puts `quiet` at 0.
2. `perc.program.mnm_ages` (F55's rule, 64 blocks under -96 dB at the track buffer after the chain).

A sound that begins later than 32 blocks after its strike is ended by rule 1 before it begins.

**VO-6 begins late on five consonant rows.** Its consonant set-up (the row CONS x 21 / 128 picks) holds the vowel's onset for a count it reads from the Monomachine's table (`x36`: row 9 sets it to 135, counted down one a half-render). In the host model (`dnfw.mnm.bench`, held to the Monomachine's output by `test_mnm`), struck at its defaults with each row (`test/audit_mnm_onset.py`, new, and a scan of all 128 values):

| consonant row | CONS | first block over 2^-21 after the strike |
|---|---|---|
| 0..5, 7, 11, 14..20 | 0-36, 43-48, 68-73, 86-127 | 0 to 2 |
| 13 | 80-85 | 27 (5 blocks inside the rule) |
| **12** | **74-79** | **41** |
| **6, 8, 9, 10** | **37-42, 49-67** | **68** |

CLEN, V-SW, VOIC, CVOL and TUNE do not move these counts (each at 2 to 4 values, rows 6, 9, 12, 13). The other seven Monomachine machines, at their defaults and 24 random knob sets each, all begin within 8 blocks; of VO-6's 25 sets, the five lost are those whose CONS falls in the rows above. The Monomachine's own output in the golden cases agrees as far as they go: CONS 64 and 80 are exactly 0 for all of their 16 blocks, the other CONS cases sound from about sample 20.

**In the runner** (`scripts/audit_mnm_onset_runner.py`, new; v1.15 `86d0076e`; VO-6 on track 0, AMP sustain at the top, struck on block 1):

- CONS 0, 10, 46, 100: our voice sounds from block 2.
- **CONS 60 and 78: our voice's output is exactly 0.0 on all of blocks 0..99.** The model run on the DSP's memory agrees bit for bit (0 output and 0 state mismatches, 76 blocks), so this is the program, not the runner.
- Not the inputs: the VO-6 tables in DSP memory are the host model's word for word (`scripts/audit_mnm_tables.py`, new: 40,345 words, 0 differ), and the slot's parameter words, its pitch and its envelope state after the strike are the bench's (`scripts/audit_vo6_words.py`, new: `x36` 0x87 then 0x85, 0x83, ...; `k` 9).
- **With only the voice's `quiet` word held at 0** (poked at PERC's entry each block, `--hold-quiet`), the same notes sound: CONS 60 from block 76 and CONS 78 from block 46, 68 and 41 rendered blocks after the strike as the host model says (six blocks in between were not rendered, which I did not follow).
- Rule 2 never fires in these runs: the runner's chain carries about 0.02 on track 0 with our voice silent (as pass 20 found at the amp's input), so its count stays 0.
- **Under AH** (`86d0076e` + AC-main + AD + AH, the init snapshot rebuilt under it), track 0's chain is **exactly 0.0** while our voice is silent: the 0.02 was the runner's. Rule 2 then runs as on a unit (64 at block 66), and:
  - with rule 1's count held at 0, CONS 60 is **still silent for 90 blocks**: rule 2 ends it at block 66, before its vowel. Fixing rule 1 alone is not enough;
  - **with AI under AH**, CONS 60 sounds from block 76 at the voice and after the chain; CONS 0 sounds from block 2, its rule-2 count at 0 from block 4. Both match the model on the DSP's memory.

**Trial AI** (`docs/qa/data/f62-trial-AI.patch`, on `86d0076e`; then `scripts/gen_perc_asm.py` and `scripts/gen_waverider_sharc.py --assemble`): a note that has not yet sounded rests only after 128 blocks (85 ms) of silence. The strike puts both counts at their limit minus 128 (rule 1: -96; rule 2: -64) instead of 0; the first loud block puts them at 0, and from then on both rules are as before. No new word, no new branch.

| run (runner, track 0) | v1.15 | trial AI |
|---|---|---|
| VO-6 CONS 0 | sounds from block 2 | the same, bit for bit (machine tap and after the chain, 90 blocks) |
| VO-6 CONS 60 | silent, blocks 0..89 | sounds from block 76, bit for bit the held-count run |
| VO-6 CONS 78 | silent, blocks 0..89 | sounds from block 46, bit for bit the held-count run |

- Both runs match the model on the DSP's memory (0 mismatches).
- `test_perc_live.py` and `test_zero_at_load.py` pass on AI (56, 1 skipped).
- **The runner's `mnm` part on AI: all ten checks PASS** (390 s), with two changes to the step in the patch:
  - its rest case hushes the chain from block 4, after the note has sounded through it, not from block 0 (a note never heard now rests only after 128 blocks, so the old case FAILed under AI, as it should);
  - a new check: VO-6 with CONS 60, struck on block 1, is silent through block 59 and sounds by block 80.
  - **Negative control:** the same step on v1.15 (`86d0076e`): nine PASS, the rest case included, and **the new VO-6 check FAILs**.
- **What it costs:** a note that never sounds at all (a machine set to silence) costs its render for 128 blocks instead of 32 before it rests; one that has sounded is unchanged.
- F55's mid-note case (a note that has sounded, then a silent chain for 43 ms) is not changed by AI; its own suggested fix stands.

**For the gate:** the `mnm` check above (in the patch), and the rest case's hush from block 4. The runner's blocks run late here: six of the first 75 were not rendered, so the note sounds at block 76 there, not 69.

**For QA (Q-D-36):** ask the reporter whether the missed notes have consonants (CONS between about 37 and 79, or locked per step). On a unit: VO-6, CONS 60, any note: silent on every release; CONS 0: sounds.

**Applies to the sibling firmware:** yes, if it carries the Monomachine machines and `dnfw.md.voice`'s rest.

### F63. Q-D-35's fix gives a track back VOICES kept from another pattern or project: the kept values are never tied to the pattern they came from (low; ColdFire). From reading

**Severity:** low. It changes polyphony on a track the player did not touch. **Not a unit risk.**

`fix/voices-back` `29d75a47` keeps a track's VOICES in `vc_back[16]` (ColdFire RAM) when one of the one-voice machines takes it, and gives it back at the next MACHINE SEL to any other kind, if that pattern's VOICES still reads 1. VOICES is the pattern's (the commit reads it through `VC_OF(VC_PATTERN(VC_UI()))`), but `vc_back` is cleared only when it is given back: not on a pattern change, not on a project load.

- **The failure:** on pattern A, track 1 is FM TONE on VOICES 4. Switch it to PERC: 4 is kept, A's track 1 goes to 1. Go to pattern B, whose track 1 is a saved PERC track on VOICES 1, and switch it to FM TONE: **B's track 1 gets VOICES 4**, taken from the free voices. The kept 4 is used up, so back on A, switching to FM TONE leaves A on one voice: Q-D-35's own symptom.
- The same after a project load: the next project's PERC, SLICE or Monomachine track gets the last project's value.
- The gate's new runs D and E switch once, on one pattern, so they cannot see it.

**Suggested:** keep the pattern with each value (`SEQ_PATTERN`, as `rectrig.c`'s `pat_seen` reads it) and give it back only on that pattern; clear all sixteen at a project load. A run F for `voices1`: keep a value, change pattern, switch back: VOICES stays 1.

**Applies to the sibling firmware:** only if it takes this fix.

### The long task (F57/F58 to the end): AH on v1.15's tree; FM TONE and FM DRUM are not silent for want of header words

- **AH reproduced on `86d0076e`** (AC-main + AD + AH, init snapshot rebuilt): WaveTone -19.0 dB on all fourteen tracks at block 4, Swarmer -32 to -49 dB, as in pass 23. Two of the voice check's parts fail under AH, both from its hand-armed oscillator: "the stages before the amp keep our wavetable" (pass 22) and "control: unarmed oscillator 1 is silent".
- **FM TONE and FM DRUM stay silent under AH with F61's header words**: none, the velocity (52 + 2 t = `0x6400`), and all of them (velocity, 84 + 2 t = 3, words 0, 212 and 216, the note's masks without its release): every track, blocks 0..5, exactly 0. So the test frames' words are not the reason (pass 23's item 1 stands: follow their renders).
- **Under AH the chain is silent when our voice is** (F62 above): a runner on AH can measure the Machinedrum and Monomachine rests directly, and `mnm`'s hand-made hush is no longer needed there.

### F55 under AH (`scripts/audit_rest_dip.py`, FM+STAT on track 0, VOL at 0 on blocks 3..71, v1.15 + AH)

- As in pass 20, the count reaches 64 and **the render stops at block 69** (the machine tap exactly 0.0 on blocks 69..73).
- It came back at block 74 for the same kind of reason as in pass 20, but a real one this time: **stock's chain before the amp keeps a tail** when our voice stops (amp input 5.0e-3, then 5.3e-4, 5.1e-4, 4.9e-4, 4.7e-4, falling about 4 % a block). With VOL back at block 72 that tail reads 3.2e-4 after the chain, over -96 dB, which resets the count.
- **With VOL back at block 300 instead** (310 blocks), the tail is under -96 dB from block 156 (1.5e-4 at 100, 1.3e-5 at 160, 6e-8 at 299). VOL's return gives 4e-8 after the chain, the count runs on (303 at block 309), and **the held note stays silent to the end of the run**: F55's case, measured for the first time with a chain that goes silent.
- So a held Monomachine or Machinedrum note is lost until its next note when its chain is silent for about 0.1 s or more (the rest's 43 ms plus the tail's 60 ms or so at these defaults): a trigless VOL lock, a fade-in from 0, a slow volume LFO's trough. A shorter dip comes back.
- **F55's severity and fix are unchanged**; the case is narrower than pass 20's reading said.

### Where the findings stand

- **New, waiting for a decision:** F62 (with trial AI), F63. With F55 (held until AD) and F61 (after AH) that is four; the limit is eight.
- **Taken:** F59 and F60, in v1.15 as AF and AG (checked above). AE: not taken, replaced by AH.
- **Accepted, in hand:** AH with AD's first site and F56's strengthening (the runner branch), F57, F53 (AC, with the stereo line's build), F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.

## Pass 25, 2026-12-21, 22:47 (v1.16 checked: its DSP is trial AI exactly and F63's fix holds; v1.16 fails the SHARC runner's `voice` step, whose Machinedrum rest case strikes a note that is never heard, which AI now rests after 128 blocks, not 64: F64, my miss in pass 24, with trial AJ)

**New since pass 24:** `fix/voices-back` `aa33f88d` (v1.16: F62's trial AI, F63, `voices1` runs F and G) and `e4a222ba` (`voices1` reads the machine type by its key's order). The bench: Q-D-36's cause recorded as F62, taken into v1.16, F63 taken; v1.15 still gating in `--only` batches (a container restart at about 22:40 ET), v1.16 built (`e3478a14`), its gate to run after v1.15 is published. No reply doc to pass 24 yet; the commit and the bench rows answer F62 and F63. Undecided at the start: F55 (held until AD), F61 (after AH). Under the limit of eight.

### Checked: v1.16's DSP change is trial AI, byte for byte

- `src/dnfw/md/voice.py`, `src/dnfw/perc/program.py` and `scripts/sharc_waverider_m5.py` at `aa33f88d` are `86d0076e` with `f62-trial-AI.patch` applied (`cmp`, each file).
- The objects: `86d0076e` + AI, regenerated here (`gen_perc_asm.py`, 31,045 instructions; `gen_waverider_sharc.py --assemble`, perc 140,046 bytes), give `perc.asm`, `perc.json` and `sharc_code.json` byte for byte as committed in `aa33f88d`.
- `VERSION` is 1.16 and `gen_waverider_code.py --check` passes on `e4a222ba` (the chunk is what `csrc/` compiles to).
- **Every reader of the two counts compares them signed**, so AI's negative start reads as "not resting" everywhere, which is what it means: `dsl.if_(..., kind="i")` is `COMP(Ra, Rb)` with the signed conditions. The readers: `mnm_ages`' own cost write (`GE 64`: free), `budget()` (`GE 64`: `MNM_BUDGET + 1`), `md_rest`, `rest_fast`'s `perc_unstruck`, `voice.advance`'s `playing()` (`GE 32`). `guard.around`'s steal writes `REST_BLOCKS` itself (unchanged). Nothing on the ColdFire side or in GUARDW's windows reads them; `test_perc_live.py` pokes `MNM_QUIET_BLOCKS` directly.
- **What AI costs** (by reading; the guard's scenes are running, below): a note that is never heard at all, at the voice or after the chain (VOL or LEV at 0, a closed filter, a note the guard leaves out from its strike), is now rendered and charged for 128 blocks (85 ms) after its strike instead of 32 (the voice's own rest) or 64 (the chain's). A note heard once is exactly as before.

### Checked: F63's fix (`aa33f88d`, `csrc/sampler/rec.c`)

- **The pattern:** `vc_back_pat` keeps the playing pattern's pointer (`0x42C5A9A0`). Each pattern has a buffer of its own (`0x4121898c + 122478 n`, `docs/jump.md` §2), so within a project the pointer names the pattern. **The project:** `vc_back_prj` keeps `smp_pj_loads + smp_pj_news`, counted at a LOAD that succeeded (`smp_pj_loaded_hook`, reached only when the load and the temp slot's write both succeeded) and at every NEW or CLEAR (`smp_pj_new_hook`). So the fix does what F63 asked: on another pattern the value stays kept for its own; after another project it is forgotten.
- **Nit, not a finding:** a LOAD that fails is not counted (`smp_pj_begins` counts every attempt). Whether a failed LOAD leaves patterns half-replaced in RAM is not known. If it can, a kept value could be given back on a pattern of the half-loaded project. `smp_pj_begins + smp_pj_news` would cover that at no cost.
- One value is kept per track: going to one of the one-voice machines on another pattern replaces the first pattern's kept value, and that pattern then stays on 1. That is the design F63 proposed; it is said here so it is known.
- `voices1` runs F and G (pointer poked to pattern 2's buffer; project count poked to 7) test the two ties. They were not rerun here (the build session reports seven runs passing).

### F64. v1.16 fails the SHARC runner's `voice` step (the gate's part `decode,map,voice,guard`): its Machinedrum rest case hushes the chain from the strike, a note never heard, which AI now rests only after 128 blocks (medium for the gate; no unit effect; runner test). Measured, with trial AJ

**Severity:** no effect on a unit: the DSP does what AI's model says. But **v1.16's gate cannot clear**: `ship_gate` stops at the first SHARC part that fails, and this part runs after about an hour and a half of the others. **My miss:** pass 24's AI changed `step_mnm`'s rest case (the chain hushed from block 5, after the note is heard) and not its twin in `step_perc`, and I ran the runner's `mnm` part on AI but not `voice`.

- **The case** (`scripts/sharc_waverider_m5.py`, `step_perc`, v0.31): GND-SN with every control at its top, the chain's buffer zeroed right after track 0's amp from the first block, a second note at `rest_at` (68). It checks that the voice renders nothing at block 66 and wakes at 68.
- **Measured on `e4a222ba`** (`--steps voice`, 414 s): 15 PASS, 1 FAIL, the v0.31 check. The voice still renders 0.346 at block 66 (was 0.0); its buffer and state are bit-exact to `dnfw.perc.program` on all 71 blocks (`[71, 0, 0]`). The chain never heard the note, so `mnm_ages`' count started at -64 and was at 2 there.
- **Trial AJ** (`docs/qa/data/f64-trial-AJ.patch`, on `e4a222ba`, the runner only): the same as AI did for `step_mnm`. `HUSH_FROM = 4`, `rest_at = MNM_QUIET_BLOCKS + HUSH_FROM + 4` (72), and the chain is hushed from block 5 to `rest_at - 2`, after the note has sounded through it. **`--steps voice` on v1.16 + AJ: 16 of 16 PASS** (406 s). Block 70 renders 0.0, the control 0.345, the wake 0.350; bit-exact on all 75 blocks.
- AJ touches no firmware file and no DSP object, so v1.16's build (`e3478a14`) is unchanged by it. The runner's part reruns under the gate's reuse rules because the runner's script changed.

**Suggested:** take AJ into `fix/voices-back` before v1.16's full gate, and run the part `decode,map,voice,guard` on its own first (`--only` with the SHARC part). The rest of that part (decode, map, guard) and the other parts that run our Machinedrum and Monomachine voices are running here now on v1.16 + AJ (below).

**Applies to the sibling firmware:** only if it takes AI.

### The long task, item 3: header word `84 + 2t` is the track's VELOCITY TO VOL (SETUP > TRACK), and the DSP's "five 512-word records" are five 128-entry velocity curves

- **ColdFire:** `sound + 0xE0` is the byte after the machine type (`+0xDE`) and the filter type (`+0xDF`). Its getter is `0x4004af04`, its setter `0x4004af34` (clamped 0..4, then the sound's change event `0x401dddec`); the sound's constructor `0x400e794c` writes 4, and the loader `0x400dcede` clamps a saved value to 4. The frame builder sends it at `84 + 2t` from the per-track mirror (`+3470`, after `+3468` the machine and `+3469` the filter).
- **DSP:** the records at `0x8045a6c8` are **512 bytes** apart (128 floats), not 512 words: `docs/waverider-m5-dsp.md` §2 and `docs/link-research.md` say "512-word". Read from the runner's init state (v1.16's): record 0 is 1.0 at every velocity; 1 rises fast (0.46 at 16, 0.92 at 64); 2 is `v / 127` exactly; 3 is 0.019 at 32, 0.083 at 64, 0.30 at 96; 4 is 0.01 at 1, 0.1 at 64, 1.0 at 127 (40 dB, even in dB). Record 5 is not a curve (other data), so the DSP's clamp at 4 is what keeps the index in the table.
- That is the Digitone II manual's **VELOCITY TO VOL**, five choices in this order: OFF, LOG, LIN, EXP, EXP 2 (SETUP > TRACK, OS 1.00A manual p. 36). The factory project's 3 is EXP; a new sound's 4 is EXP 2.
- **What it means for the runner (F61):** every test frame leaves the word at 0, so the runner plays every note at full level whatever its velocity. A unit on the factory project plays velocity 100 at about 0.36 of that (-9 dB). This is not why FM TONE and FM DRUM are silent in the runner (pass 24 tried 3 with the velocity set), and it does not move any rest: the rests count an absolute level after the chain, which a softer note only reaches sooner, under -96 dB either way.
- **Suggested (low, documentation):** correct "512-word" to "512-byte (128 floats)" in those two docs, and name the field in `dnfw/waverider/frame.py`'s docstring. A runner frame that wants the unit's level can set `84 + 2t` to 3.

### v1.16 + AJ through the runner's other parts that run our Machinedrum and Monomachine voices (pass 25, one part at a time)

| part | result | time here |
|---|---|---|
| `voice` (in `decode,map,voice,guard`) | 16 of 16 PASS with AJ (without it: the v0.31 rest check FAILs, F64) | 406 s |
| `decode,map,guard` | PASS | 68 s |
| `scenes` | PASS, every case (F31, F34, F33, F36, F56, F40, F32, F51). The eight-sample load case: TRX-CH hears 26, 23, 18 and 27 of 28 notes, inside the 18..27 recorded in pass 21's reply | 1,293 s |
| `park` | PASS | 603 s |
| `stress` | PASS | 332 s |
| `chords` | PASS | 412 s |
| `lockout`, `lateguard`, `reserve` | PASS | 129, 84, 29 s |
| `mnm` | PASS 10 of 10 (pass 24, on `86d0076e` + AI: the same DSP objects and the same step) | |
| `stock` (types 0-4 bit-identical to stock), `mtune`, `slotedge`, `pageslip`, `garbage`, `wipe`, `smpcost` | PASS | 140, 227, 651, 17, 199, 41, 95 s |

- `frame` alone runs nothing without a caller's frame (`--frame`/`--frames`) and so reports FAIL by having no step; in the gate it shares a part with `mnm`, which decides it. Not a finding.
- So AI's longer wait for a never-heard note moves nothing these parts measure: in their scenes every note is heard, or is left out and stolen, which writes `REST_BLOCKS` directly.
- Not run here: the sample and link parts (`smp`, `link,rec,mainrec,pvmix,tdm`, `flexlevel`, `mainmark`, `plate`, `recwhole`). AI changes no code they run; the gate runs them.

### Unit tests on v1.16 (`test_md.py`, `test_mnm.py`, `test_perc_live.py`, 492 tests): one failure, the bench's, not v1.16's

- 474 ran: 472 passed, 1 skipped, 1 failed (below). The last 18 (`test_against_the_monomachine[FMSTAT-*]`) were cut off by my own 30-minute limit; `dnfw.mnm.bench` runs a machine's halves with neither rest, so AI cannot change them. `test_perc_live.py` passed in full on `86d0076e` + AI in pass 24.

- `test_mnm.py::test_fm_chaotic_cases_are_only_the_self_feedback_ones` fails in a container built by the bench's `setup.sh`: it reads `mnm132/research/golden/FMSTAT.json`, and `setup.sh` installs only `goldens/mnm-out/*.json` (five files, and it checks for exactly five). The three FM goldens are in the bench (`goldens/mnm-fm/FMSTAT.json`, `FMPAR.json`, `FMDYN.json`) but never installed. With them copied in, the test passes. `bench_selfcheck` reports 162 OK without them.
- **Bench nit (not numbered):** `setup.sh` should install `goldens/mnm-fm/*.json` too (and check for eight), and `bench_selfcheck` should list them. The laptop's bench must have them, or its unit step would fail; a fresh one does not.

### The long task, item 2 (begun): FM TONE and FM DRUM under AH, on v1.16's tree

Tree: `e4a222ba` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch` (+ pass 22's probes), its own init snapshot. `scripts/audit_chain_tracks.py` (now with `--route`: each track to its own slot, frame `0xa5a + 2t = t`, as the ColdFire sends).

- **AH holds on v1.16's tree:** WaveTone on tracks 0..2 sounds (-31.6 dB at block 2, -23.1 at block 3). FM DRUM (type 2) and FM TONE (type 0) are exactly 0 on every track and block, with or without `--route`. So the slot routing is not the reason either.
- **FM TONE no longer reads through address 0 under AH** (pass 16's F49 chain, `0x1c3863`): its per-sample pointer buffers are real now (`0x25e4e8..`, `0x25e5e8..`, from the voice's words at `0x241324`/`0x241328`). But **every write into them is 0.0**: seven sites, `0x1c3689`, `0x1c3780`, `0x1c3789`, `0x1c38af`, `0x1c38b8`, `0x1c39d0`, `0x1c39d9`, over four blocks. The oscillator's loop (`0x1c577e`) then stores exactly 0.0 into its scratch (`0x804ac000..`) where main's runner stored NaN.
- What those writers read from the voice block (`0x1c3821..0x1c385d`, voice 0): `0x2412b4`, `0x2412b8`, `0x2412e8`, `0x24131c`, `0x241320` are 0; `0x2412cc` is -1.0; `0x241300..0x241328` are pointers. So the likely shared reason is still F49's: a per-voice set-up that a unit runs (on a sound change, or from the ColdFire's side) and the runner never does, now giving zeros instead of NaN.
- Data: `docs/qa/data/pass25-fmtone-osc-reads-under-AH-v116.json` (reads by address at `0x1c3820..0x1c3890`), `pass25-fmtone-pointer-buffer-writes-under-AH-v116.json`, `pass25-fmtone-scratch-writes-under-AH-v116.json`, and FM DRUM's render reads (`0x1c778b..0x1c8a90`, 703 addresses) in `pass25-fmdrum-reads-under-AH-v116.json`.
- **Next:** name those five voice words (their offsets in the 0x348-byte voice block) and find their writer on a unit: the dynamic route (the ColdFire emulator loading an FM TONE sound, the DSP side watched for the first write to the voice block), since pass 17's store census found no static writer for `+0x7c`.

### Where the findings stand

- **New, waiting for a decision:** F64 (with trial AJ; needed before v1.16's gate can clear). With F55 (held until AD) and F61 (after AH) that is three; the limit is eight.
- **Taken:** F62 (trial AI) and F63 in v1.16 (`fix/voices-back` `aa33f88d`), both checked above.
- **Accepted, in hand:** AH with AD's first site and F56's strengthening (the runner branch), F57, F53 (AC, with the stereo line's build), F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Notes for the build session, not numbered:** the bench's `setup.sh` misses the MnM FM goldens; F63's give-back happens only at MACHINE SEL, so a track left by a sound from the pool stays on 1 (low); F63's project count could use `smp_pj_begins`; the two docs' "512-word records" are 512 bytes.

## Pass 26, 2026-12-22, 16:47 (AJ and the failed-LOAD nit checked in v1.16; the `frame` gap the build session found, and my miss of it in pass 25; the "runner limit" with 16 tracks struck is F57/F58, gone under AD + AH; the gate's unit step passes whatever tests skip: 28 a run on the laptop runner from v0.79 to v1.12, 9 now, F65)

**New since pass 25:** `fix/voices-back` `7d508f08` (v1.16: trial AJ; the kept VOICES counts a LOAD begun) and `477e8f25` (the 512-byte docs); `gate/frame` `803d7ed2` (the runner's `frame` step fails without a frame, runs warm, says which voices ran); `stab/stereo-v116` `ba1d6d4a` (the stereo line merged onto v1.16, VERSION 1.16-t1, its memmap footprint to be reviewed before a gate); `main` `cb037f8b` (v1.15 MACROS published). The bench: the reply to passes 24 and 25 (F64 and the nit taken; v1.16 rebuilt as `de031df4`), v1.16's gate in batches (every DSP part and `memmap` PASS), TAKEN 12-22, and the worklog's "the `frame` step never ran". Undecided at the start: F55 (held until AD), F61 (after AH). Under the limit of eight.

### Checked: v1.16's take of F64 and of the nit

- `scripts/sharc_waverider_m5.py` at `7d508f08` is `e4a222ba` with `f64-trial-AJ.patch` applied, byte for byte (`cmp`).
- The nit: `vc_back_prj` now keeps `smp_pj_begins + smp_pj_news`, and the give-back compares the same sum. `smp_pj_begins` is counted at the LOAD's entry (`smp_pj_begin_hook`, `csrc/sampler/hooks.S`, before the load can fail), so a failed LOAD now forgets a kept value too, as asked.
- The docs: `docs/waverider-m5-dsp.md` and `docs/sharc-voice-path.md` say 512-byte velocity curves now. `docs/machine-list.md` and `docs/waverider-feasibility.md` still say "512-word records" in their M3-era candidate lists; both are marked superseded or historical, so I leave it there.

### The `frame` step: my miss in pass 25, and `gate/frame` `803d7ed2` read

- **My miss.** Pass 25 wrote: "`frame` alone runs nothing without a caller's frame ... in the gate it shares a part with `mnm`, which decides it. Not a finding." That was the gap itself: the gate's part `mnm,frame` gives no frame, so the runner's `frame` step never ran in any release since v0.28, and the part passed on `mnm` alone. The build session found it the next morning. I had the fact in hand and judged it wrongly.
- **The fix, read:** a step asked for with no frame now fails (`5_frame` with one false check); the step runs on the warm image; every struck type-5 track must have run (`model_steps > 0`) and peak above 0.001 as PERC left it. Correct as far as it goes. `struct.unpack_from("<H", fr, FR.TRIG_NOTE)[0] >> t & 1` is `(word >> t) & 1` in Python's precedence, as meant.
- **What is still open there** (the build session's own list): no gate step yet captures the ColdFire's frame from the build; the part still names `frame` with no frame, so v1.16's gate must run it by hand (done on 12-22, 4 and 16 tracks). And the 16-track run's failure at the amp, next.
- **The runner still runs nothing, silently, for a step name it does not know** (`steps = set(a.steps.split(","))`; no check against the names it has). Today it cannot bite: each of the 30 default names has its own block in `main()`, and `gate_sharc.parts()` asserts that the parts are exactly the default list. A step whose block is later removed while its name stays would pass in silence again. The sibling firmware's runner now refuses an unknown name and holds that in a test; the same few lines would do here. A note, not a finding.

### The "limit of the runner" with 16 tracks struck is F57/F58: under trials AD and AH every struck track reaches the amp and the end of the chain (measured)

The worklog (12-22, 11:50) found that with 16 tracks struck the amp stage's input is 0 on most tracks, untouched stock too, track 0 at the amp included (its `amp16` run fails "track 0 audible at the amp's output"), and called it a limit of the runner. It is the runner's, but it is not a limit: it is F57 (pass 21: only tracks 0, 4, 8 and 12 carry anything after stock's chain; trial AD) and F58 (tracks 7..15 read another track's record; trials AE, then AH). Both are accepted and in hand for the runner branch.

`scripts/audit_amp16.py` (new): one machine on tracks 0..N-1, all struck on block 1; per track the peak after the machines, at the amp stage's input (R12 = the track's buffer at `m3.AMP_STAGE`, as the worklog's `ampcalls.py` reads it) and at the end of the per-block call. Trees: `v116-wt` = `477e8f25` as committed; `ah116` = `477e8f25` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch`, its own init snapshot. Data: `docs/qa/data/pass26-amp16-v116-vs-AH.json`.

| run | tree | tracks with anything at the amp's input | at the end of the chain |
|---|---|---|---|
| stock image, WaveTone on 16 tracks (with or without `--route`, the same) | `477e8f25` | 0, 2, 4, 8, 12 | 0, 4, 8, 12 |
| the same | + AC, AD, AH | **all 16** (0.162 each) | **all 16** (0.099 each) |
| stock image, WaveTone on 4 tracks, `--route` | `477e8f25` | 0, 2 | 0 |
| the same | + AC, AD, AH | 0, 1, 2, 3 | 0, 1, 2, 3 (0.119 each) |
| mod image, PERC on 16 tracks, warm, `--route` | `477e8f25` | 0, 2, 4, 8, 12 | 0, 4, 8, 12 |
| the same | + AC, AD, AH | **all 16** | **all 16** |

- On `477e8f25`'s runner, striking 16 tracks also takes track 0 down: its end-of-chain peak is 0.1185 with 4 tracks struck and 0.0063 with 16 (19 times lower), and track 2's amp input reads 1.156, a buffer that is not its own sound. That is the `amp16` failure of the build session's run. Under AH track 0 is 0.119 with 4 and 0.099 with 16, every track alike.
- So nothing the build did is lost after the filter: the runner misreads stock's own chain on those tracks, as in passes 21-23.
- **Suggested:** the `frame` gate step goes in with the runner branch (AH, AD's first site), as the worklog already plans, and under AH its amp check can ask that **every** struck track be heard at the amp's output and at the end of the chain, not track 0 only. Until then, a 16-track hand run proves the voices bit-exact and nothing after the machines.
- **Applies to the sibling firmware:** yes, it shares the runner. Its reply says its scenes compare its voices before the filter; under AH they could compare after it too.

### F65. The gate's unit step passes whatever tests skip: 28 a run (29 on three test builds) in 35 gate records from v0.79 to v1.12, 9 in v1.13..v1.15's, where the bench's own rule is 1 (medium for the gate; no unit effect shown). Measured

- **The code** (`scripts/ship_gate.py`, the unit step's `py_body`): `ok = rc == 0 and re.search(r"\b\d+ passed\b", last)`. The skip count is read only under the owner's v0.40 MnM exception (`exc is not None`: the golden runs missing and section 7 = v0.39's). With the goldens present, any number of tests may skip and the step passes. The comment above it ("Every other skip still counts: exactly test_mnm's cases plus the one skip every run has had ... may be skipped, no more") is enforced only inside the exception. And `tests = [t for t in TESTS if (ROOT / t).exists()]`: a listed test file that is missing or renamed drops out of the step in silence.
- **The records** (each `.gate.json` on `builds`, its "unit tests" line: `docs/qa/data/pass26-unit-skips-by-release.txt`): v0.17..v0.64: 1 skipped (EFM-SD's eighth knob, the bench's fingerprint), except v0.40 and v0.41: 9 (the MnM exception, as allowed); v0.65..v0.78 and their test builds: 2; **v0.79..v1.12: 28 skipped in 30 releases and 2 test builds, 29 in 3 more test builds, every one of them gated on the laptop runner** (the record's log folder); v1.13..v1.15 (the cloud bench): 9. From v0.78 to v0.79: 923 passed + 2 skipped became 897 passed + 28 skipped, the same 925 tests: **26 tests that had run went to skipped with the move to the laptop runner, and stayed skipped for 35 gate records** without a word in any of them.
- **Which 9 today** (v1.16 at `477e8f25`, the bench as `setup.sh` builds it, the gate's own pytest command plus `-rs`: `docs/qa/data/pass26-unit-skips-v116.txt`): **947 passed, 9 skipped**, the counts in v1.13..v1.15's records. 7 are `test_osport.py` ("stock 1.11 and 1.12 not beside the repo": the bench installs no OS 1.12 file), 1 is `test_apopt.py` (the OS 1.10E corpus image is not in `00_Resources`), and 1 is the expected `test_perc_live.py:76` (EFM-SD's knob 16). The 8 extra test the 1.12 port's translator and the packer's corpus, tools the 1.11 build does not ship, so today's skips hide nothing that runs on a unit.
- **Which 28 on the laptop runner:** not knowable from here. Each run's `pytest.log` is in the gate's log folder on the laptop; the step does not pass `-rs`, so the log may show only `s` marks, and a rerun there with `-rs` lists them. For scale: the same step in a worktree **without** `00_Resources` (`docs/qa/data/pass26-unit-skips-without-00_Resources.txt`) skips 53 tests in 7 files and still passes, among them `test_safety.py`'s 6 (the safety guard's own tests), `test_waverider_dsp.py`'s 7 and `test_waverider_mod.py`'s 15. The laptop's 19 beyond today's 9 may be some of those, or others.
- **Severity:** medium for the gate, by its own rule ("An unchecked gate is a failed gate") and the bench's (KNOWN-FAILURES B7: "must assert collection = 610 (v0.39 tree) and skipped = 1, not just 'passed'"). No unit effect is shown: what protects the unit's bytes (preflight, DSP identity, the hardware rules, the ColdFire instruction set, the emulator steps) are steps of their own and did not skip. But for 35 records 26 tests did not run and nothing said so, and whether the safety guard's own tests were among them is not known.
- **Suggested:** (1) run the step with `-rs` and fail on any skip not in an allow-list kept in `ship_gate.py`, each entry with its reason (today: EFM-SD's knob 16; the 7 `test_osport` and the 1 `test_apopt` either named there with a reason, or their inputs, the stock OS 1.12 and 1.10E images, installed by `setup.sh`); (2) fail when a file in `TESTS` is missing instead of dropping it; (3) record the collected count beside "passed" and fail when it falls; (4) on the laptop, list the 28 of one of its runs (v1.12's log folder) and record them in the bench. The step's reuse is not affected: the skip list is part of its own output.
- **Applies to the sibling firmware:** if its unit step has the same `ok` line; its records would show the same kind of count.

### F66. `test_mods_ramcheck.py`, the check written after the 2026-09-30 V04 at 0x46700000, fails on every release from v0.39 to v1.16 and is not in the gate; since v0.70 the two CODE chunks of `inkey` (0x467A8000, 0x467B8000) are not in waverider's `ram()`, so the platform's RAM comparison cannot see them (medium; ColdFire; no overlap today). Measured

**Why it matters:** `dnfw.mods.ramcheck`'s own docstring: the RAM above BSS belongs to no one, each mod declares what it uses in `ram()`, and the platform compares the declarations pairwise; "on 2026-09-30 lfo4's LFO state arrays at `0x46700000` were written by its edits but not declared, the boot screen's stamp was placed on top of them, and the instrument raised V04". `test_mods_ramcheck.py` reads every applied mod's bytes for addresses above BSS that its `ram()` does not hold, so a missed declaration cannot hide.

**Measured** (49 of the 60 test files outside `TESTS` run on v1.16, `477e8f25`, all but the slow `test_md.py` and ten tool or other-engine files: 3 failed, 430 passed, 49 skipped, 6 errors; the one that bears on a unit is this one):

| source | release | waverider's undeclared names | of them, into a CODE chunk its `ram()` does not declare | the rest |
|---|---|---|---|---|
| `dbbe8042` | v0.39 | 26 | 0 | 26 |
| `55e1e97` | v0.69 | 41 | 0 | 41 |
| `4686c45` | v0.70 | 69 | **27** (0x467A8000..0x467A8688, 0x467B8000..0x467B8684) | 42 |
| `e16353c7` | v1.00 | 81 | 27 | 54 |
| `477e8f25` | v1.16 | 96 | 27 | 69 |
| `ba1d6d4a` | the stereo line on v1.16 | 82 | 27 | 55 |

- **The 27:** v0.70 added upstream's `arpscale` and `degreetranspose` inside the build (`src/dnfw/mods/inkey.py`, `waverider.apply`), each a CODE chunk at its own address. `waverider.ram()` declares its own chunks (`_chunks()`), the boot screen's, the sample link's mirror and the banks, not `IK.chunks()`. 23 of the names are stock-code sites that call or jump into those chunks; 4 are inside `degreetranspose`'s chunk and name its last bytes (0x467B867C, 0x467B8680, 0x467B8683): variables kept in the chunk, written at run time.
- **No overlap today:** no mod in the registry declares RAM in 0x467A8000..0x467B8684 (the nearest: arpmodes 0x467A0000..0x467A0910, arpplocks from 0x467C0000), and none of waverider's own chunks or ranges, on v1.16 or the stereo line, reaches them. So nothing on a unit is at risk from it now. The risk is the next region placed by hand: the comparison that should refuse it cannot see these two.
- **The rest** (26 at v0.39, 69 now), disassembled (`m68k-linux-gnu-objdump -m m68k:cfv4e` over each CODE chunk from its load address; `scripts/audit_ramcheck_disasm.py`, `docs/qa/data/pass26-ramcheck-disasm-v116.json`): **every one is bytes that only look like an address**, the kinds the module's docstring names. 43 straddle instructions in code (37 are a `not.l %dN`, opcode 0x468N, followed by the next instruction's first word, as C's `x & ~y` compiles; 5 are the tail of an operand (two `jsr 0x40054690`, two `lea`, one `move.l #imm`) and the next opcode; one is the ASCII "Flex" in the SYN-page chunk). 26 are data: the run at 0x46AE7038..0x46AE7078 is a pointer table (into declared 0x46AE....) read two bytes off, and 14 sit in the tables chunk at 0x47000000 (the Machinedrum's and Monomachine's tables, raw data). The real 27 are confirmed the same way: the 23 MAIN OS sites are the patched calls and jumps into the chunks, and the 4 inside `degreetranspose`'s chunk are `clr.b 0x467B8680`, `clr.b 0x467B8683`, `move.b %d0,0x467B8683` and `move.l %d0,0x467B867C`, its own variables. `waverider` lists none of the 69 in `NOT_RAM` (`arpplocks`, `lfowaves` and `usbprobe` list theirs, each with where it was disassembled), so the test has failed for the whole of the mod's life and nobody saw it, because it never ran in the gate.
- **The others that fail or err outside the gate,** for the record: `test_telemetry.py` (2, `ctypes.WinDLL`: a Windows tool), `test_ping_model.py` (PING left in v0.45), `test_heaptrap.py` (4 errors: needs the emulator's unicorn, which the system python lacks). Files that skip for want of the 1.10E/1.42A corpus images and unbuilt `out/` mods: 49.

**Suggested:** (1) declare `inkey`'s two chunks in `waverider.ram()` (an `Extent` per `IK.chunks()` entry, as `_chunks()` does), so the pairwise comparison sees them; (2) list the 69 in `waverider.NOT_RAM` with their places and what each is (the data file has the disassembly of each), as the other mods do; a list regenerated by a tool at each build would wave the next real miss through, which the module's docstring forbids, so it is written once and kept by hand; (3) put `test/test_mods_ramcheck.py` in `TESTS`, where F65's allow-list would then hold it to pass. The same goes for deciding the other 59 files in the open: in the list, or out with a line saying why (`test_md.py`'s docstring, for one, says the ship gate fails without its reference, but it has never been in the gate's list: `git log -S'test_md.py' -- scripts/` is empty).

**Applies to the sibling firmware:** if it carries the same `inkey` chunks or other chunks placed outside `_chunks()`; its own `test_mods_ramcheck.py` run would show it in a minute.

### Checked: the stereo line on v1.16 (`ba1d6d4a`), its static layouts

- **DSP:** `dnfw.waverider.dsp.placements()` on `ba1d6d4a`: 39 placements, no two overlap (37 on `477e8f25`, none). In L2 the stereo R pass and its state take `0x20098400..0x2009fd80`, 0x4280 bytes below the Monomachine scratch at `0x200a4000`; park is at `0x200b8000..0x200b9100`, PERC at `0x200c0000..0x200e4000` (141,222 bytes of code in its 147,456). So the worklog's "no overlap" holds for the load map. What it cannot show is the run-time footprint, which is what the worklog's own open item (the memmap union, reviewed from a full recorded run) is for; not done here.
- **ColdFire:** waverider's CODE chunks on the stereo line: the C chunk grows to `0x46ac0000..0x46aeedb4` and the Machinedrum UI chunk moves to `0x46afe000..0x46affaac`; neither meets another range. The `inkey` gap of F66 is the same there.

### Where the findings stand

- **New, waiting for a decision:** F65 (the unit step's skips), F66 (`test_mods_ramcheck`, `inkey`'s chunks). With F55 (held until AD) and F61 (after AH) that is four; the limit is eight.
- **Taken and checked:** F64 (trial AJ, `7d508f08`) and pass 25's nit on failed LOADs.
- **Accepted, in hand:** AH with AD's first site and F56's strengthening (the runner branch; it also lifts the 16-track "limit" above), F57, F53 (AC, with the stereo line's build), F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Notes for the build session, not numbered:** the runner accepts step names it has no block for; `docs/machine-list.md` and `docs/waverider-feasibility.md` still say "512-word records" in their historical lists; the stereo line (`ba1d6d4a`) has the same `inkey` gap as v1.16.

## Pass 27, 2026-12-22, 22:47 (`gate/frame` `25df1540` checked: F65's allow-list holds on the real output and fails closed; F66's first half declares `inkey`'s chunks, the 27 gone; F66's other half, the check that tells false names from real ones by what the bytes are, written as trial AK and measured on six trees from v0.39 to v1.16 and the stereo line; the runner's `stock` step compares only -0.0, 0 and NaN on its stock tracks, F67; FM TONE's silence under AH is AH's own rule 1 at four sites)

**New since pass 26:** `gate/frame` `25df1540` (the unit step's `UNIT_SKIPS` allow-list, `-rs`, a listed file that is gone fails the step; `inkey`'s two chunks in `waverider.ram()`; "F66's other half (the ramcheck test in TESTS) waits for a check that decodes the instruction at each hit: 69 false names are left, at places that move with every rebuild"); the reply to pass 26 (all accepted, none of it holds v1.16); the bench's worklog (container restart at 21:40 ET, v1.16's gate batches relaunched). Nothing on `main` or `stab/*`.

### Checked: F65's fix (`scripts/ship_gate.py`, `unit_skips`)

- **On the real output:** the nine `-rs` lines of v1.16's unit run (`docs/qa/data/pass26-unit-skips-v116.txt`, as pytest 9.1.1 printed them) pass `unit_skips` (`None`), and the unit command run afresh on `25df1540` + trial AK (below) passes it too.
- **It fails closed** on everything I tried: a skip in a file it does not name, one more of a named skip, a total the listing does not account for, and a skip raised inside a helper (pytest then names the helper's file, not the test's: refused, which is right).
- **Two small gaps, not numbered:** (1) with colour on (`PY_COLORS=1` or `FORCE_COLOR` in the shell that starts the gate) pytest wraps `SKIPPED` in ANSI codes, the pattern lists 0 of 9 and the step fails although nothing is wrong: `--color=no` in `py_cmd` ends that. (2) An `xfailed` or `xpassed` test passes the step unseen (`unit_skips(out, "946 passed, 9 skipped, 1 xfailed")` is `None`). No test in `TESTS` is marked `xfail` today (`grep`); refusing any `xfailed`/`xpassed` count in the last line, as a skip not listed is refused, keeps it so.
- The record holds pytest's last line ("947 passed, 9 skipped in ..."), which is the collected count the reply named. Per-file counts are not checked; not needed for F65.

### Checked: F66's first half (`inkey`'s chunks in `waverider.ram()`)

- On `25df1540` waverider's undeclared names fall from 96 to 69: the 27 into 0x467A8000.. and 0x467B8000.. are gone, as meant; the 69 are pass 26's false names, unchanged.
- **A note, not numbered:** the two chunks are declared in waverider's own list, and `Extent.overlaps` returns False for two extents of one owner (`check_compatible` compares mods, never a mod with itself). So they are now seen by every other mod but not by waverider's own RAM regions; only `check_runtime` sees chunk against chunk. Waverider's ten RAM extents do not overlap each other today (measured on `25df1540`), and nothing tests that they never do: one line in `test_mods_platform.py` (each mod's own RAM extents pairwise) would.

### Trial AK: F66's other half, the check that tells false names from real ones (`docs/qa/data/f66-trial-AK.patch`, on `25df1540`; `scripts/audit_ramcheck_ak.py`)

The build session is right that `NOT_RAM` cannot hold these: in pass 26 I suggested listing the 69 by place, and the places are in the compiled C chunk, which moves with every rebuild. So AK tells them apart by what the bytes are, from facts the build already records, and only inside CODE chunks (a mod's changed runs of MAIN OS are read as before):

- **Code** (the ranges that execute, the gate's own `code_ranges()`: the SYN chunk's assembly `is_wr..labels`, the C renderer `c_load..__text_end`, the machines chunk's shims; the ranges the `coldfire` step already disassembles and requires to be valid cfv4e instructions). A ColdFire instruction is at most three words, and a 32-bit address or immediate always fills words 2-3 of a 6-byte one. So a value at `at` can be an instruction's operand only when the word at `at - 2` is an opcode that takes one. If it is not, no alignment of the stream makes it an operand, so no disassembler's sync is trusted. 42 of the 69 are cleared so (`not.l %dN` + the next opcode, operand tails + the next opcode).
- **Which opcodes take one is measured, not written by hand.** `ramcheck.long_opcodes()` probes all 65,536 opcode words, each followed by a marker long in the window and five NOPs, through the disassembler the gate already reads (binutils 2.42, `-m m68k:cfv4e`), and keeps the 982 that decode as a 6-byte instruction with the marker as its address or immediate. It refuses to run without an m68k objdump, and if any of the 65,536 probes is not decoded at its place. My first hand-written rule (EA field (xxx).L or #imm, MOVE's destination (xxx).L, the immediate group .L) **missed two**: `swbeg.l` 0x4AFD and `tpf.l` 0x51FB. It also kept 1,750 opcodes needlessly, one of them `bra.w`'s displacement 0xFF3C before a `not.l %d5` at 0x46ad8216. The disassembler is looser than the CPU in one place (it reads `ori.l #imm` with any mode bits as `,Dn`), and that only grows the set: a false name may stay, a real one is never dropped.
- **The DSP's data** (the gate's `DATA_ONLY`, 0x47000000: the tables the sample link sends the DSP at power-on, read as bytes, never as words): skipped. 14 of the 69.
- **Other chunk data:** a value read across the seam of two values that both fall in declared RAM is not one (the `char *` table at 0x46ae7036, 2 mod 4, read 2 bytes on: 12 of the 69); nor are four printable characters followed by a NUL or a fifth (the descriptor name "Flex" at 0x4670ca26: 1). What the text rule could miss: an odd pointer whose four bytes are all printable, followed by a NUL. No address any mod declares has that form today (0x46 then three bytes in 0x20..0x7e).
- `DATA_ONLY` and `code_ranges()` move from `scripts/ship_gate.py` into `dnfw.mods.waverider`, which the gate now imports, so the `coldfire` step and the check read one record and cannot drift. `test/test_mods_ramcheck.py` passes them, and goes into `TESTS`.

**Measured**, AK's `ramcheck.py` beside each tree's own (`ramcheck_ak.py`), each tree's own mods, layout and `ram()` (`docs/qa/data/pass27-ramcheck-AK-by-release.json`):

| tree | release | waverider's undeclared names as it is | under AK | what AK leaves |
|---|---|---|---|---|
| `dbbe8042` | v0.39 | 26 | **0** | none |
| `55e1e97` | v0.69 | 41 | **0** | none |
| `4686c45` | v0.70 | 69 | **27** | the 23 calls into `inkey`'s chunks and its 4 variables, F66's real misses |
| `e16353c7` | v1.00 | 81 | **27** | the same 27 |
| `477e8f25` | v1.16 | 96 | **27** | the same 27 (23 MAIN OS sites; `clr.b 0x467b8680`, `clr.b 0x467b8683`, `move.b %d0,0x467b8683`, `move.l %d0,0x467b867c`) |
| `ba1d6d4a` | the stereo line | 82 | **27** | the same 27 |
| `25df1540` + AK | `gate/frame` | 69 | **0** | none (`inkey` declared) |

- Every false name is cleared in every tree, across six rebuilds of the C chunk; every real one stays. Every other mod in the registry: 0 as it is and 0 under AK, on every tree (`arpplocks`, `lfowaves` and `usbprobe` keep their `NOT_RAM` places, in MAIN OS).
- `test/test_mods_ramcheck.py` under AK, 5 tests, all pass on `25df1540` + AK (30 s): every mod declares the RAM it names; lfo4's stamp is still caught; **with `inkey`'s two chunks left out of waverider's `ram()`, the 27 come back**; every 6-byte instruction with a 32-bit address or immediate that objdump decodes in the code that executes (8,765 of 45,540 instructions: 8,731 in the C chunk, 18 in the SYN chunk's assembly, 16 in the machines chunk's shims) has an opcode `takes_long` accepts; a table of known encodings, both ways.
- **The gate's own unit command** on `25df1540` + AK (its `TESTS`, now with `test_mods_ramcheck.py`; `-rs`, `-n 2`, system `python3`, the bench's gate environment): **957 passed, 9 skipped** in 17:38 (pass 26's 947 plus the five tests of each new file), the same nine skips; the new `unit_skips` on that output: `None`, a pass (`docs/qa/data/pass27-unit-v116-AK.txt`).
- **Suggested:** take AK as it is or as a base. With it, `test_mods_ramcheck.py` can go into `TESTS` (it is in the patch), where F65's allow-list holds it: it skips only without `00_Resources`, which the step would now refuse. The unit step then needs an m68k objdump, as the `coldfire` step already does.
- **Applies to the sibling firmware:** where it shares `dnfw.mods.ramcheck` and the C chunk's layout; its own run of `audit_ramcheck_ak.py` would show it.

### F67. The SHARC runner's `stock` step, the gate's "types 0-4 bit-identical to stock", compares nothing a stock machine played: on its four stock tracks every sample it compares is -0.0, 0 or NaN, and its liveness check is met by -0.0, which every track holds (medium for the gate; no unit effect shown; runner). Measured

**What the step promises:** `CLAUDE.md` lists the SHARC runner as "(types 0-4 bit-identical to stock)". `step_stock` (`scripts/sharc_waverider_m5.py`) puts WaveTone, FM TONE, FM DRUM and SWARMER on tracks 1-4 (each with its own machine page, track 0 MIDI), strikes them, runs the build's image and stock's, and requires (a) all 16 track buffers bit-identical (`buffer_bits`: each track's buffer at the end of the per-block call), (b) the same with type 5, ONESHOT, WERP and each Monomachine machine on track 0, (c) "stock machines wrote their tracks (non-zero bits on at least one of tracks 1-4)".

**Measured** (`scripts/audit_stock_step_tracks.py`: the step's own frames, `frames(4)`, on stock's image, 8 blocks; `docs/qa/data/pass27-fm-under-AH-and-stock-step.json`), runner as committed (`477e8f25`, the gate's):

| track | machine | after the machines (peak) | what the step compares, at the end of the chain |
|---|---|---|---|
| 0 | MIDI | 0 | **0.020** (a sound on a MIDI track: F58's misread record) |
| 1 | WaveTone | 1.0 | 256 of 256 samples `0x80000000` (-0.0) |
| 2 | FM TONE | 0.198, 0.013, then 0 | 219 NaN (`0xffffffff`), 37 zero |
| 3 | FM DRUM | 0 | 256 x -0.0 |
| 4 | SWARMER | 0 | 0 and -0.0 |
| 5, 9, 15 | MIDI | 0 | 256 x -0.0 |

- So (a) compares -0.0, NaN and zero on every stock track: a change our build made to how a stock machine sounds, upstream of where the runner's stock chain loses it, could not show. (c) is met by -0.0's sign bit: all of tracks 1-15, MIDI tracks included, have "non-zero bits" (the step's own `active` list is 1..15).
- (b) is the same comparison with our machine on track 0, so it shows that our track does not disturb tracks 1-15's -0.0 and NaN. That is weaker than it reads too.
- **Under trial AH** (the runner branch's plan; AC + AD + AH): WaveTone reaches the end of the chain (0.119), SWARMER plays (0.47 after the machines, 0.025 at the end), the MIDI track is clean (0). FM TONE and FM DRUM are silent on every block (next section). **Under AH without rule 1 at four FM TONE sites** FM TONE plays too (0.198..0.244 after the machines, 0.021 at the end); FM DRUM stays silent in every runner I tried.
- **Since when:** the step dates from v0.13 or before (its ONESHOT/WERP check is v0.13's, its Monomachine check v0.33's). I measured only today's runner, so how long it has compared -0.0 is not measured; it is F57/F58's misreads seen from this step. Nothing says a build changed a stock machine. The DSP identity step and `memmap` cover part of the same ground statically and by footprint. But the dynamic check the owner's rule names has not been looking.
- **Suggested:** (1) in `step_stock`, require each of tracks 1-4 to carry a finite sample above a floor (say |x| > 1e-3) at the end of the chain, separately, with no NaN, and compare after the machines too (`run["machine"]`), where WaveTone and FM TONE do carry something today. (2) Take AH with that check, and with FM TONE's four sites settled (next section); until FM DRUM plays in the runner, say in the gate's record that FM DRUM is not compared. (3) Until then, the gate record's "types 0-4 bit-identical" should read as what it is: 0-4 unchanged where the runner hears them, which today is nowhere at the end of the chain.
- **Applies to the sibling firmware:** yes, if its gate runs the same `step_stock` on the same runner.

### The long task (F57/F58 item 2): FM TONE's silence under AH is AH's rule 1 at four sites; FM DRUM silent in every runner (measured)

- **The runner's frame is not the cause.** `base_frame` gives track 0 WaveTone's page whatever its machine (`machines.get(1)`), so the runner's own `fm_tone_note` case (a whole-block number, reported only) strikes FM TONE with WaveTone's values. With FM TONE's own init page (`m4.init_sound`, group 0) it is still silent under AH, warm or cold (`scripts/audit_fm_own_page.py`). So no ColdFire frame is needed for this question.
- **By runner, FM TONE on track 0 with its own page** (peak after the machines, blocks 0-7):

| runner | FM TONE |
|---|---|
| `477e8f25` as committed | 0.195, 0.013, then **NaN** from block 2 |
| + AC + AD | 0.195, 0.215, 0.063, then 0 |
| + AC + AD + AH (both rules) | **0 on every block** |
| + AH rule 1 only (`DNFW_AH=1`, snapshot rebuilt) | 0 on every block |
| + AH rule 2 only (`DNFW_AH=2`) | 0.195, 0.215, 0.063, 0.152, 0.228, 0.240, 0.180, 0.193: **sustains** |
| + AH, rule 1 not at 0x1c63a7, 0x1c63dc, 0x1c9069, 0x1c90a2 | the same as rule 2 only, block for block |

- **Where rule 1 acts** in an FM TONE run (`docs/qa/data/pass27-runner-probes.patch`, `DNFW_AH1LOG`): 33 sites, each with I, M, the scaled and the unscaled result, its type and raw word. The four that silence FM TONE set pointers from voice 0's block (I = 0x2412ac, 0x2412a0, 0x2436a0) with M = 396, 264, 780 and 576. Scaled x4 they land in the next voice blocks (0x2418dc, ...); unscaled they stay inside voice 0's (0x241438, ...). The write watch (`DNFW_VWATCH`) shows it: FM TONE's render sites 0x1c37fd..0x1c39ec write about one voice block (0x348) lower under AH, and its writers at 0x1c653b..0x1c65aa (values 1.0 and 0.375) and 0x1c63ac..0x1c6424 do not run at all.
- **Two readings (settled below as far as one pass could):** the four are ordinary 7a/7b forms like the sites where rule 1 is right (nothing in their raw words sets them apart), and their offsets (all multiples of 4, inside a 0x348-byte block only unscaled) look like byte offsets, which is rule 1's reading. So either (i) rule 1 is wrong at these sites, or (ii) it is right, and FM TONE then lacks state whose writers (0x1c653b.., 0x1c63ac..) the runner still never reaches under AH, a further mis-modelled form on the way to them. (i) restores sound by putting FM TONE's state in its neighbour's block; if (i) is wrong, that same misplacement could be what gives the NaN and the early decay in the runners without AH. (ii) is the one to rule out first. **Next:** the branch before 0x1c653b and 0x1c63ac under AH, what it reads, and through which form.
- **Reading (ii), followed one link back** (`DNFW_PCWATCH`, `DNFW_VWATCH`; AC + AD against AC + AD + AH, FM TONE's own page): under AH the block 0x1c6530..0x1c65a2 (the 1.0 and 0.375 writers) never runs, because the stack word 0x2ffb40 that 0x1c644e reads is 0 where without AH it is 0xffffffff. Its writer is 0x1c569c (the only one of the slot's 36 writers that differs), whose inputs differ: three operator words 0x84 apart, 0x241360, 0x2413e4 and 0x241468, read at 0x1c5664, hold 0xffffffff under AH, written there by 0x1c06ba and 0x1c55b5..0x1c55cd. Without AH nothing writes them (those writers write about one voice block higher). And 0x2413e8 (read at 0x1c561c) is 1, not 2. Rule 2 alone also moves 0x1c06ba's writes into that block, yet FM TONE sustains under rule 2 alone. So this chain either needs rule 1's four sites as well or is not the path that silences FM TONE. **Checked, same pass:** under rule 2 alone and under AH without the four sites (each with its own snapshot) the same block is skipped, the flag is 0 and the same writers fill 0x241360, and FM TONE sustains in both. So the skipped block is a rule-2 effect that does not decide FM TONE's sound. Reading (ii)'s one candidate is ruled out. What is left points to reading (i): the four sites' pointers, scaled, are where the rest of FM TONE's code (none of it a rule-1 form) keeps and reads its state, so rule 1 is wrong at those four. Why the encoding there differs from F53's sites, where unscaled was measured right, is still open; nothing in the raw words shows it.
- **FM DRUM** (type 2, its own page): silent after the machines in all three runners (committed, AC + AD, AH). Not yet traced.
- **Not the trial AH the build session has accepted any more:** taking AH as it is would make FM TONE silent in the runner, and F67's check, once strengthened, would then fail on FM TONE. Rule 2 alone is a strict gain for FM TONE (it sustains, which no runner did before).

### Where the findings stand

- **New this pass:** F67 (the `stock` step compares -0.0, 0 and NaN; medium for the gate). Trial AK answers F66's open half. Trial AH as offered silences FM TONE in the runner (rule 1 at four sites, above): not yet to be taken as it is. Three notes (colour and `xfail` in the unit step; a mod's own RAM extents never compared).
- **Waiting for a decision:** F67; F55 (held until AD) and F61 (after AH): three; the limit is eight.
- **Taken and checked:** F65 (`25df1540`), F66's first half (`25df1540`).
- **Accepted, in hand:** F66's second half (AK offered), AH with AD's first site and F56's strengthening (the runner branch; AH's rule 1 at FM TONE's four sites to settle first), F57, F53 (AC, with the stereo line's build), F49; the runner refusing a step name it has no block for.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.

## Pass 28, 2026-12-23, 16:47 (`stab/big117` `0143786b` read: the send effects rest while silent, and a moved setting wakes a resting one in the same block with no time held for it by the guard, F68, with trial AL; the guard does read the sends the mix uses in that block; the build session's question on FM TONE's four sites answered from the encoding: rule 1 is right there, which corrects pass 27's lean; FM DRUM's silence in the runner is its test page, whose level slots are 0)

**New since pass 27:** v1.16 released (gate cleared 2026-12-23; F67's tool run by hand before it); `gate/frame` `fea8764e` (trial AK taken: `test_mods_ramcheck.py` in `TESTS`, `--color=no`, an `xfailed`/`xpassed` count fails the unit step, a mod's own RAM extents compared), `f3b8da93` (`scripts/audit_stock_audible.py`, F67's comparison where the stock machines sound), `dc7e0636` (`--emu-jobs`), `78221f17`, `5811af4a`; `stab/big117`, the next big gate (v1.17-t1 on v1.16), up to `0143786b`: `gate/frame` merged, the metronome after the recorder's tap, VO-6's multiplies, DENS/DDRW's interpolator, a decode check, and the send effects at rest (`docs/fx-rest.md`). The build session's replies to pass 27 and to F67 (both accepted; two questions for me: why FM DRUM is silent in the runner, and whether rule 1 is wrong at FM TONE's four sites "from the encoding, not only by the sound").

### Checked: trial AK as taken (`fea8764e`), and F67's tool (`f3b8da93`)

- `ship_gate.py` takes `DATA_ONLY` and `code_ranges` from `dnfw.mods.waverider` (where `ramcheck` reads them too); `test_mods_ramcheck.py` is in `TESTS`; the unit command has `--color=no`; the pattern `\b[1-9]\d* x(?:failed|passed)\b` matches pytest's `1 xfailed` and `2 xpassed`. As offered, plus the three small gaps of pass 27. Nothing to add.
- F67: `step_stock` itself is not yet changed on `stab/big117` (it still compares bit patterns only; the floor per machine is the build session's plan for this gate, item 7). Its tool is run by hand. Fine as a plan; the gate's record for v1.17-t1 should say which of the four stock machines its `stock` step compared where they sound.

### The build session's question: is AH's rule 1 wrong at FM TONE's four sites, from the encoding? No. They are the same instruction form as the eleven sites `stab/big117` itself proved unscaled (`G12_FX_SITES`). This corrects pass 27's lean to reading (i)

`stab/big117` (`0143786b`, `scripts/sharc_dn2_fixups.py`) adds `G12_FX_SITES`, eleven sites in the three send effects where an unscaled M is "the very buffer the caller reads back"; scaled, every send effect was silent in every run. **All eleven are rule-1 sites of pass 27's log** (`docs/qa/data/pass27-fm-under-AH-and-stock-step.json`, a full-AH FM TONE run). So the build session has measured rule 1 right at eleven more sites, independently of me. Set beside FM TONE's four (`docs/qa/data/pass28-rule1-encodings.txt`):

| site | form | raw | size bits | I, M | unscaled (scaled x4) |
|---|---|---|---|---|---|
| **0x1c9069** (FM TONE) | 7b | `043f103f` | 0, 0 | 0x2436a0, 780 | 0x2439ac (0x2442d0) |
| **0x1c90a2** (FM TONE) | 7b | `043f003f` | 0, 0 | 0x2412a0, 576 | 0x2414e0, voice 0's block (0x241ba0) |
| 0x1c9097 (FM TONE's run, not one of the four) | 7b | `043f203f` | 0, 0 | 0x246760, 744 | 0x246a48 (0x247300) |
| 0xb83f1e (`G12_FX_SITES`) | 7b | `043f203f` | 0, 0 | 0x80459130, 128 | 0x804591b0, the delay's (0x80459330) |
| 0xb83416 (`G12_FX_SITES`) | 7b | `043f653f` | 0, 0 | 0, 0x25b3e8 | 0x25b3e8, the reverb's output's right half |
| **0x1c63a7** (FM TONE) | 7a | `043f61001cc0` | 0, 0 | 0x2412ac, 396 | 0x241438, voice 0's block (0x2418dc) |
| **0x1c63dc** (FM TONE) | 7a | `043f61082cc2` | 0, 0 | 0x2412ac, 264 | 0x2413b4, voice 0's block (0x2416cc) |
| 0xb83402, 0xb83434, 0xb83449 (`G12_FX_SITES`) | 7a | `043f65081101`, `043f65081110`, `043f65000000` | 0 or 4, 0x25b368 / 0x25b3e8 | the reverb's output |

- 0x1c9097 and the `G12_FX_SITES` site 0xb83f1e are **the same 32-bit word**. 0x1c9069 and 0x1c90a2 differ from it only in the register byte (`10`, `00` against `20`). The 7a sites differ from 0xb83402's only in the register byte (`61` against `65`) and the compute field in the low 23 bits. Both size bits are 0 in all of them. The encoding gives the hardware nothing to tell them apart by, so rule 1 cannot be right at the effects' sites and wrong at FM TONE's.
- The layout says the same for the three from voice 0's block (`0x2412ac`, `0x2412a0`): unscaled they stay inside its 0x348 bytes; scaled by 4 they land in voices 1 to 3's blocks, which would make voice 0 write its neighbours' state on a unit. (0x1c9069's base, `0x2436a0`, is another structure, not named here; the encoding argument holds for it all the same.)
- **So FM TONE's silence under AH is not rule 1's error.** It is a further misreading elsewhere in FM TONE's path (or a set-up the runner never does, pass 25's reading: the voice words `+0x8`, `+0xc`, `+0x3c`, `+0x70`, `+0x74` that its render reads are 0, and no writer of them is known). Without rule 1 at those four, FM TONE's state goes to its neighbour's block, and what it then plays (it sustains under rule 2 alone) has never been compared with a unit. I was wrong in pass 27 to say what was left pointed to (i).
- **For the runner branch:** the right model is AH with rule 1 everywhere (`G12_FX_SITES` is that rule at eleven of its sites). Pass 27 asked you not to take AH whole; I withdraw that. With AH whole, FM TONE is silent in the runner, as FM DRUM already is in every runner: say so in the gate's record (as F67's plan does for FM DRUM) until the cause is found. If you keep the four as exceptions so that F67's floor has an FM TONE to compare, say in the record what it is: FM TONE with its state in its neighbour's block, a layout no unit uses. That catches a change to FM TONE's code path, not one to the words its state really lives in. Your call; I would rather the record name FM TONE as not compared than compare it there.

### The build session's other question: why FM DRUM is silent in the runner. Its test page: the runner's FM DRUM init page has 0 in the slots that set its levels (measured)

`scripts/audit_fmdrum_cover.py` (FM DRUM, type 2, on track 0 with `m4.init_sound`'s page for it, struck on block 1; `stab/big117`'s runner, AC in it; `docs/qa/data/pass28-fmdrum-page.json`):

- **Its code runs.** About 3,300 instructions a block in its render (`0x1c778b..0x1c8a90`), its per-sample loops 32 times each. The strike is taken on block 2 (stock reads a frame a block later): `0x1c78ae..0x1c7914`, the transient's loop, and `0x1c8110..0x1c811f` run then and not before. Its transient reads real 16-bit sample data (`0x8045b0c8..`, `0x8045c388..`).
- **Everything it writes is 0.0.** Its four per-sample buffers (`0x266ac0`, `0x266b40`, `0x266bc0`, `0x266c40`, 32 floats each) get 0.0 from every writer. The transient's loop multiplies its samples by gains the strike set from `0x246a20` and `0x246a24`, both 0 (`0x1c72c3`, `0x1c72c9`). Those come from words of the track's parameter record (`0x25561c`, `0x255620`, `0x255624`, `0x255630`, all 0). Stock's per-block parameter stage (`0x1c3455..0x1c34ee`) writes them every block from the frame's slots, which read 0.
- **The page:** `m4.init_sound`'s page for type 2 has 30 slots, 22 of them 0 (26..33, 36, 37, 40..43, 46, 47, 50..54). With every 0 slot set to 0x4000, FM DRUM sounds: peak 0.71, 0.88, 0.65, 0.54 after the machines on blocks 2..5. With only 42, 43, 46, 47 set, it peaks at 0.95, then 0.69, 0.92, 0.87. With only 50..54 set, it holds at 0.567. With only 26..33, or only 36, 37, 40, 41, it stays silent.
- **So FM DRUM's silence is not a misreading by the runner.** Its test sound has its levels at 0. Whether the firmware's own FM DRUM init sound has them at 0 too, or `init_sound` reads FM DRUM's defaults from the wrong field, I have not checked. A unit's init FM DRUM sounds, so the second is likelier.
- **Under AH too** (`ah116`: `477e8f25` + AC + AD + AH, its own snapshot): with 42, 43, 46, 47 at 0x4000 FM DRUM gives the very same samples as on `stab/big117`'s runner (0.954638, 0.69154, 0.924856, 0.870295 after the machines), and on track 0 it reaches the end of the chain in both (0.0129, 0.0339, 0.0506, 0.0523 on blocks 2..5). Its path has no rule-1 or rule-2 form that matters.
- **FM TONE is not the same case:** under AH, with every 0 slot of its page set to 0x4000, it stays silent on every block, as with its page as is.
- **And pass 25's lead for FM TONE is ruled out:** the five voice words its render reads (`+0x8`, `+0xc`, `+0x3c`, `+0x70`, `+0x74` of voice 0's block) get the same values from the same writers under rule 2 alone, where FM TONE sounds (0.195, 0.215, 0.063, 0.152, 0.228, 0.240), as under full AH, where it is silent: 0, 0, 0, 0 and `0x49d47573` (`docs/qa/data/pass28-fmtone-voice0-writes-AH-vs-rule2.json`). What does differ in voice 0's block: under AH FM TONE's code writes `+0x164..+0x200` of it (`0x241410..0x2414ac`, the four sites' unscaled targets), writes that under rule 2 alone go to the neighbours' blocks. Its render (`0x1c39e6..0x1c39ec`) writes a second set 396 bytes on from the first (`0x241440`, `0x241458`, `0x2414a8`, `0x2414ac`), and its set-up (`0x1c63ac`, `0x1c63ae`, `0x1c63f4`) writes `0x2414a0`, `0x2414a4`, `0x24141c`. - **What FM TONE's render reads there** (`docs/qa/data/pass28-fmtone-render-reads-AH-vs-rule2.json`, its pcs `0x1c37e8..0x1c3990`, blocks 2..3). Under full AH it reads a coherent set from voice 0's `+0x15c..+0x188`: five buffer pointers (`0x25e9e8` twice, `0x25edf0`, `0x25e4e8`, `0x25e5e8`, the per-sample buffers pass 25 found real) and five words at 0 (`0x24141c`, `0x241420`, `0x241424`, `0x241428`, `0x241434`). Under rule 2 alone the same pcs read 0x2e8 to 0x318 bytes higher, in voice 1's block: one of those pointers, a float `0x3c800000` (1/64) where AH has a pointer, and zeros where AH has pointers. **So under rule 2 alone FM TONE sounds by reading the wrong words**, and under AH it reads the right ones, its pointers among them. The five that are 0 under AH (its levels or increments, by their place in the loop) are what is missing.
- **That points back to pass 27's chain, read the other way.** The block that writes 1.0 and 0.375 (`0x1c6530..0x1c65a2`) is skipped under AH and under rule 2 alone. It hangs on the stack flag `0x2ffb40`, which is 0 because the operator words `0x241360`, `0x2413e4` and `0x241468` hold `0xffffffff`. Those words are written there by `0x1c06ba` and `0x1c55b5..0x1c55cd`, and only under rule 2 (in the committed runner they write a voice block higher). Under rule 2 alone the skip did not matter, because the render read other words. Under AH it is the likeliest reason the five are 0. **Next:** whether rule 2 is right at `0x1c06ba` and `0x1c55b5..0x1c55cd`, from their encoding, against the sites where it was measured right (Swarmer's `0x1c8638`, F58's `0x1c99f3`), the same test as this pass's for rule 1.
- **Suggested, for F67's floor:** give FM DRUM a page that sounds, best one the ColdFire itself sends (your capture tool, `emu_machine_boot.py --types 2 ...`), and compare it where it sounds, after the machines and at the end of the chain. Until then, or if you take the page from these tests instead, say so in the record.

### F68. A resting send effect that a moved setting wakes runs in that same block, and the guard held no time for it: the frame can run past its end (medium; DSP; `stab/big117`, not released). Measured, with a trial fix (AL)

**What the code does** (`csrc/waverider/sharc/fxrest.asm`, `scripts/gen_fxrest_asm.py`; `src/dnfw/perc/guard.py`):

- `fx_expect` (in the guard, at our entry) holds back an effect's cost only if it is not resting (`R_AGE < R_NEED`) or a send to it is not 0. Its docstring: "an effect left out here cannot wake in it".
- `fxrest.asm`, at the effect's call (after our voices), compares the effect's settings (5 or 7 words at its R8) and the word `0x26c3b8` (`FX.TEMPO`) with the last block's. If any differs, `R_AGE = min(R_AGE, R_NEED / 4)` and the effect **runs in that block** (`wr_fx_same`: `R_AGE < R_NEED`).
- So a setting that moves while every send to the effect is 0 runs a resting effect the voices' `LIMIT` left no time for. The step `fxrest`'s check "a setting that moves makes the resting effect run" shows the run; its guard check ("the guard holds back what may run, no more") covers sends only.

**Measured** (`scripts/audit_fx_wake.py`: `audit_reserve`'s memory clock, as `audit_lost_notes --rested`: the effects at rest after two silent blocks; no sends; at block 20 the frame moves one setting of each effect, chorus slot 26, delay 34, reverb 42, which stock takes a block later; `docs/qa/data/pass28-fx-wake.json`). Twelve tracks of ours (`heavier`: TRX-CY, EFM-CY, EFM-CB, PI-SD, PI-RS, PI-MT, three DPRO-DENS, two VO-6, TRX-CY), struck together at block 20 after a silence:

| block 21 (the move taken) | effects run | held back for them (`TAILX - TAIL`) | `LIMIT` | our end | load (end / frame) |
|---|---|---|---|---|---|
| as built, settings moved | chorus, delay, reverb | **0** | 380,467 | 277,460 | **0.972** |
| as built, nothing moved | none | 0 | 380,467 | 277,460 | 0.718 |
| the effects never resting (control) | all three | 196,726 | 180,343 | 171,011 | 0.769 |
| as built, settings moved, stock's time before us +100,000 | all three | **0** | 380,466 | 360,382 | **1.096: past the frame by 64,000 cycles** |
| the same, nothing moved | none | 0 | 380,466 | 360,382 | 0.842 |
| **trial AL**, settings moved, +100,000 | none in block 21; all three in 22 | 0; in 22, 197,220 | 380,466; in 22, 183,295 | 360,382; in 22, 177,494 | **0.842; in 22, 0.822** |

- The jump is the effects' whole cost (chorus 57,729, delay 31,923, reverb 107,515 on this clock: 0.254 of a frame) in a block whose `LIMIT` was set as if they rest. The guard's margin is P/8 (83,333). So any block whose voices run close to `LIMIT` goes past the frame by up to about 114,000 cycles (0.17 P) on this clock; on a unit the doc's own figures (170,000 for the three) give about the same.
- With the model's own stock share before our entry (54,000 cycles, 8 %) this kit ends at 0.972; with 100,000 more (154,000, 23 %, still under the 33.3 % `docs/sharc-load.md` measured on a unit with FM Tone playing) it runs past the frame. I have not shown a kit that does so on the model's clock alone: the twelve-track kits here use at most about 233,000 of their 380,000 after start-up. A kit of sixteen of ours, or a sample chord, would come nearer.
- **When it happens on a unit:** a kit with no send to an effect, long enough for it to rest (1.4 s; the delay 11 s), then any change to that effect's settings: a knob on the FX page, a pattern or kit change that brings other FX settings, a p-lock or LFO on one, or the word `0x26c3b8` changing. A tempo change is the one that would wake all three in one block, but in the runner that word did not follow the frame's tempo (offset 216, 120 to 130 BPM: it stayed `0x3f7fd51f`, 0.99935), so what moves it is not known to me.
- **What it does:** one block past its frame: a click or a short dropout at that moment. Not lasting: F28's page slip is handled since v1.06 (`page_slip.asm`), and the next block has the effects' time held (`R_AGE` is under `R_NEED` from then on). It is the guard's own invariant that breaks, in the very kits v1.17's rest is for.
- **Since when:** `0143786b` (v1.17's work, not in any release).

**Trial AL** (`docs/qa/data/f68-trial-AL.patch`, on `0143786b`; then `python3 scripts/gen_fxrest_asm.py` and `python3 scripts/gen_waverider_sharc.py --assemble`): an effect at rest whose settings moved rests one block more (its output zeros), with `R_AGE` already at a quarter of `R_NEED`; from the next block it runs, and the guard counts it by its age. Five instructions; fxrest.asm 616 bytes of its 1,024. Stock's smoothing of the setting starts 0.67 ms later, while the effect has no input. Measured above: no run without time held. An input still wakes an effect in its own block, as before (that path is counted by the sends).
- **The step `fxrest`, with one more check** (`docs/qa/data/f68-step-fxrest-check.patch`): its own move scene on the guard's moving clock, no sends, requiring `TAILX - TAIL` to be at least the effect's cost in every block it runs. **On `0143786b` it fails** (the delay runs at block 6 with 0 held; 30,000 from block 7); the step's ten other checks pass (522 s). **Under AL** (`docs/qa/data/f68-step-fxrest-check-with-AL.patch`: the same check, and "a setting that moves makes the resting effect run" one block later, `mv[7:]`, with `mv[4..6]` not) **all eleven pass** (523 s). Without that shift AL fails only the old move check, by the one block (543 s).
- **Applies to the sibling firmware:** yes, if it takes the rest as the build session handed it off on 2026-12-23: that handoff's point 2 says "a wake is never a surprise", which holds for sends, not for a moved setting.

### Checked: the guard reads the very send words the effects' inputs are made from, in that block

The rest's other claim, "stock writes the send targets before our voices run". `scripts/audit_fx_sendreads.py` (every DM read and write in `0x257980..0x257b00` for four blocks, by pc, before or after our entry; `docs/qa/data/pass28-fx-send-reads.json`):

- The three send tables (`0x25798c`, `0x2579d8`, `0x257a24`, 16 words each), the sends between effects (`0x257a20`, `0x257a6c`, `0x257a70`) and the external inputs' (`0x257a8c..`) are each **written once a block, before our entry** (`0x1c2c5f`, `0x1c2c92`, `0x1c2c95` the tables; `0x1c2e1e..0x1c3027` the rest), and **read once, after it** (`0x1c1781..0x1c1839`, the mix; `0x1c1be8`, `0x1c1c5f`, `0x1c1c68` at the effects' calls). No second copy of them is written in that range after our entry. So what `fx_expect` reads is what the mix multiplies by in that block. A ramp kept elsewhere is not ruled out by this (one read per word makes it unlikely).
- A frame's send (slot 86 is the delay's, 87 the reverb's, `audit_fx_sendtime.py`) reaches its word one block after the frame, before our entry, and `fx_expect` counts it in that block (held 31,922 for the delay, 107,567 for the reverb).
- **A gap in the runner, not in the firmware:** in this runner no track's sound reaches an effect's input through a send. TRX-CY on track 3 with a delay send of 0x6000, struck: the delay's input stayed 0.0 (the tracks' signal after stock's chain is -0.0, F67, F57/F58). So `fxrest`'s "a burst wakes each in its own block" pokes the inputs; the path from a send to a wake has never run. Under AH (WaveTone and SWARMER reach the end of the chain) it could: a case for the step once AH is in.

### Notes on the rest (no finding)

- The 2^x table that ships as one octave (`exp2_fill`): filled at `wr_perc`'s entry, every block's first act, before any reader (PERC's machines and the Monomachine's); each word is exactly twice the one 16 before (doubling is exact in binary floating point over 2^-16..2^16). Fine.
- An effect's cost is measured from its call to the next effect's call, so stock's code between two calls counts as the first effect's while it runs and as TAIL's while it rests: counted twice while it runs (safe), and uncounted for one block when an effect first rests, until TAIL's held peak learns it (a few hundred cycles at most, by the mix code's size between the calls).
- A NaN in an effect's output reads as not silent (the scan's `COMP` with NaN), so an effect stuck on NaN never rests, as before: no change from stock.

### Where the findings stand

- **New this pass:** F68 (a moved setting wakes a resting effect unbudgeted; medium; trial AL; a check for the step `fxrest` that catches it). Pass 27's lean on FM TONE's four sites corrected: rule 1 is right there by the encoding. FM DRUM's silence in the runner is its test page (its level slots are 0), not the runner.
- **Waiting for a decision:** F68, F55 (held until AD) and F61 (after AH): three; the limit is eight.
- **Taken and checked:** trial AK (`fea8764e`), F65, F66.
- **Accepted, in hand:** F67 (the floor in `step_stock`; FM DRUM named as not compared), AH (now: with rule 1 everywhere), F57, F53, F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.

## Pass 29, 2026-12-23, 22:47 (`stab/stereo-cost` to `e84875c4` read: PARK's bound was my own trial AB's, written from where the runner put the frame, so v1.12 to v1.16 never parked a voice on a unit; the fix and the rewrite read; the ColdFire emulator's fractional products checked; the runner's G14 and chain repair set against F57; the long task's FM TONE question closed by the frame's tuning word)

**New since pass 28:** `stab/big117` `4f93bc85` (the voice step's 2^x model); `stab/stereo-cost` up to `e84875c4`, the stereo line rebased on `stab/big117`: `dec01e15` (the stereo R pass recoded; the runner's G14, byte and short moves in SIMD, and `chain_init_repair`), `32dfcbc2`..`5653cb1a` (the batch PCM reader), `9596a69f` (PARK's bound: stock's receive pages), `60739a1a` (PARK rewritten after the sibling's loop: FM TONE alone, its phases kept moving; the runner's frames carry 440.0 Hz), `e84875c4` (`emulib/emacfix.py`, the gate step `cfframe`). Three handoffs to the auditors (the runner heard only four voices; PARK never ran on a unit; the ColdFire emulator halves every parameter). No reply to pass 28 yet (F68 and AL undecided). No firing message (the 22:47 schedule).

**Setup.** A fresh container: the bench's `setup.sh`, the stock files from the project's files (all five sha256 as in `manifest.sha256`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. Worktree `/home/claude/dn2/sc` (`stab/stereo-cost` `e84875c4`), its own init snapshot (`sharc_waverider_voice.py --fresh`, stopped once the snapshot was written).

### My miss: PARK's bound was trial AB's (pass 18), and it was the runner's address, not a unit's

`gen_park_asm.py` until `9596a69f` refused any frame outside `0x2c0000 .. 0x2c2000`. That bound is in my own patch, `docs/qa/data/f48-trial-AB.patch` (its lines 136 and 139: "R12 must be the frame source in L1 block 1"). I took it from where the runner put the frame (`0x2c0478`, the codec's output page), and every check I made of trial AB ran there. `docs/link-research.md` already named the receive pages (`0x2c29d0`, `0x2c39d0`, sw `0x1ca020`); I never set the bound against them. So from v1.12 to v1.16 park.asm counted blocks on every unit and parked nothing: no harm, and none of the time it was meant to give back. The build session found it when the metronome fix moved the runner's frame to the real page.

- **The fix (`9596a69f`) checked:** `0x2c29d0 <= R12 < 0x2c49d0` covers the two receive pages (`docs/link-research.md`'s ring table: one page every `0x1000`; the reply pages start at `0x2c49d0`, outside it). Everything park.asm reads or writes through R12 (masks at +32..+43, machine words at +148..+179) stays inside the page it is given.
- **What it means:** park now acts on a unit for the first time. Every runner result about it (mine of pass 18, the build session's since) is a runner result only. The build session's plan, a TEST build first with listening tests on stock machines after long silences, is the right one.

### Checked: no other address of ours was taken from the runner's placement

Every constant in `0x2c0000..0x2cffff` in `csrc/` and the generators on `e84875c4`: the reply words of `idle_load.asm` and `block_count.asm` (`0x2c49d4..0x2c49e0`, `0x2c59d4..0x2c59e0`: words 1..4 of the two reply pages), `smp.asm`'s reply tail (`0x2c546c..0x2c5488`, `0x2c646c..0x2c6488`: `0xa9c + 2n` on each reply page) and its two TDM buffers (`0x2c1908`, `0x2c0920`, each `+ (page << 11)`: stock's RX and TX rings, from its own descriptor table). All are stock's own rings as `docs/link-research.md` reads them from stock's code. The hooks that take an argument from stock (`entry_mark`, `park`, `click`) use no bound but park's. The runner's frame page (`0x2c0478`) appears nowhere in shipped code.

### Checked: the ColdFire emulator's fractional products (`e84875c4`, `scripts/emulib/emacfix.py`)

- **Reproduced:** `emacfix.py` run alone: 92 of 94 products wrong before (0.5 x 0.5 gives 0.125; -0.5 x 0.5 gives 0x30000000, not 0xe0000000), every one right after.
- **The arithmetic:** a 1.31 x 1.31 product is 2.62; QEMU-style accumulators hold the 32-bit fraction with 8 guard bits (`movclr.l` returns `acc >> 8`), so the product goes in shifted right by 23, signed. The new code is that: `movsxd` both operands, `imul`, `sar 23`; R/T set (rounding, which the OS never sets) stops the process. The `mac.w` forms reach the same helper with their halves moved to the top, so they are covered too.
- **Which of my findings rest on parameter values read from an emulated ColdFire frame:** only F61's header table (pass 23: the velocity `0x6400`, `84 + 2 t` = 3, words 212 and 216, read from the emulator's frames). The masks there are not products. The rest of my frames-based work used `dnfw.waverider.frame` and `m4.init_sound`, which reads the firmware's own parameter table, not a frame. F59 and F60 (PERFORM) are about calls and interrupts, not values.

### Checked: step `park` on `e84875c4` (my run)

`sharc_waverider_m5.py --steps park` in this container, the default runner rules: **PASS**, all five checks (1,097 s). FM TONE parked from block 19 to 43 in all three cases (PHASE RESET on, off, another note), 11,113 instructions a block back; the next note differs by 3.7e-9 (9.3e-9 for another note) of a peak of 0.027 to 0.040 (about 137 dB under) and strikes on block 45 both ways. WAVETONE, FM DRUM, SWARMER never parked; a held note never; the trigless frame unparks on its block. Through stock's whole handler park.asm is handed `0x2c29d0` and `0x2c39d0` (one block counted, the note's gate on), as the build session says.

### Read: park.asm as rewritten (`60739a1a`), the code that will act on a unit for the first time

- **Every address it writes** stays where it should, on any input: the frame word `R12 + 148 + 4 (t >> 1)` (the half for voice t, little-endian: t odd is the high half), stock's copy of the last frame at the same offset from `0x25c48c`, FM TONE's four phases at `0x2412a0 + 0x240 t + 0x14 + 0x84 k` (voice 15's last at `0x243600`, inside FM TONE's table, which ends at `0x2436a0`), and its own state: `GATE`..`AGE` to `S + 0x7c`, the saved registers to `S + 0xbc`, `PST` to `S + 0x13c`, `PPH` to `S + 0x23c`, `PTY` to `S + 0x27c`, all inside `PARK_STATE_BYTES` = `0x300` (fxrest moved up to `0x200b9300` with it).
- **FM TONE's voice stride** (`0x240`) is stock's own: the unpack's tuning writer (`0x1c2af7`, `+0x238`, `+0x240` a voice, the sibling's reading) and my pass 22 table (`0x1c90a2`, 576-byte records tiling `0x2412a0..0x2436a0`) agree. Not an address from the runner's placement.
- **The registers** it uses are saved and restored (R0..R3, R5..R11, R13..R15, I0, I4); `DM(I4, M6)` is its only post-modify, with M6 = 1 and L4 = 0 as the C runtime leaves them at a call.
- **The phase logic** holds by reading it: phases kept at the start of the block before the park (AGE 7, the record's machine FM TONE), the step measured at the park (stock still renders that block), then added each block it stays parked; on the note that ends it, stock's copy of the frame gets FM TONE back only if the frame still names FM TONE, so a machine change restarts the voice as stock would.
- **A frame seen twice** (the link not refreshing the page): park.asm then reads its own 4, unparks the voice (4 is not a stock engine) and leaves it MIDI until a fresh frame names FM TONE, which stock then takes as a machine change. Harmless: the voice was silent. Noted, not a finding.
- **Its own time, measured** (`scripts/audit_park_cost.py`, sixteen FM TONE voices struck, released on block 5, rule 1 everywhere): 976 to 1,480 instructions a block in steady state, **up to 5,632** on the blocks where all sixteen are read before they park (4,966 on the first block, which zeroes its state); v1.16's spent about 40 there. Parked, the sixteen take the block from about 350,000 instructions to 170,000 (11,200 a voice). Park runs after MARK0, so the guard counts it.
- **Not checked:** what that time, before stock's copy of the page, costs against the SPI's phase (`docs/link-research.md`: the page toggle can fire during a block, phase unknown). 5,600 instructions is under 1 % of a 0.67 ms block, but nothing has measured the margin.

### F69. `chain_init_repair` does not give stock machines their sixteen voices: with stock WaveTone on all sixteen tracks, `e84875c4` still carries only tracks 0, 4, 8 and 12 out of the chain; the rest is the chain's run-time sites, which only rule 1 everywhere puts right (medium for the gate; the firmware is not affected). Measured

`scripts/audit_chain_equal.py` (stock image, stock WaveTone on all sixteen tracks with the init sound, all struck on block 1, every track buffer after the chain for 12 blocks) and `scripts/audit_chain_init_dump.py` (the chain's state words at the start of a run); `docs/qa/data/pass29-sixteen-voices-after-chain.json`, `docs/qa/data/pass29-chain-init-repaired-vs-rule1.json`:

| start | runner rules | tracks after the chain |
|---|---|---|
| default snapshot + `chain_init_repair` (as `e84875c4` runs every step) | default (G12 at its measured sites, G14) | **0, 4, 8, 12** (peak 0.0297), the other twelve exactly 0 |
| the same, without G14 (`DNFW_G14=0`) | | 0, 4, 8, 12, with 4 and 12 unlike 0 and 8 (so G14 acts) |
| the same, the repair widened to the two per-track tables of pass 22 (`0x254bf4`, 28-byte records; `0x255134`, 56) | default | **0, 4, 8, 12** (no change) |
| the rule-1 snapshot (below), no repair | default | **0, 4, 8, 12** (no change: the init is right and the silence stays) |
| snapshot built with AH's rule 1 at every site (`DNFW_G12_WIDE=1`, its own snapshot, where the repair finds nothing to change) | rule 1 everywhere | **all sixteen**, equal; track 0 **bit for bit** the default run's |

- **So the silence that is left is at run time** (the third and fourth rows: the right init alone changes nothing). The chain's per-voice sites outside G12's measured ones still step four voices at a time for stock's own voices. The repair fixes the start, not the steps. The build session heard sixteen voices with its stereo scenes, I expect because our stereo wrappers compute each voice's state address themselves (`dnfw.sampler.stereo`: each stage called with R4 its state); stock's voices go through stock's loops.
- **The repaired words are not a unit's init either.** Against the rule-1 snapshot, 1,012 words of `0x24f000..0x256400` differ: stage 1 (`0x24fa20`, the copy's source) in 23 of its 24 words in every voice (its first four words, 0.1259, 0.1259, 0, 3, are missing and the rest shifted by 0x10), stage 3 in 4 of 5, and the four-times init's out-of-range writes stay where they fell: stage 5 (`0x2505a0`) in voices 1, 3, 5, 7, 8, 9 and 10 (for example its first word 0.995 or 0 where the init writes 22000.0), the two per-track tables (72 and 96 words) and 305 words elsewhere. Track 0's output is the same either way in this scene, so these words are rewritten before use there; that is not shown for other filter types. And "the other states are equal for all sixteen voices" does not hold for stage 5 in this snapshot.
- **G14 checked:** it is trial AD's second part (pass 21: the trigger loop at sw `0x1c9abd..0x1c9acf` moves two bytes a turn) by the PRM's byte rule for SIMD, and does the same on that loop (measured above). Its M13 rule (both bytes written) I could not check against the manual; stock's loop needs it, as the build session says.
- **Suggested:** build the snapshot under rule 1 at every site (AH's rule 1; F57/F58, already accepted) and drop the repair, rather than add tables to it. Then rerun every step that listens after the chain on a voice other than 0, 4, 8, 12, with stock machines on them. Until then a check after the chain on a stock voice off those four compares silence.
- **Applies to the sibling firmware:** yes, if it takes the repair as handed.

### Correction to pass 28, and the long task's FM TONE question closed: FM TONE and FM DRUM were silent because the runner's frames carried 0 Hz, not because of rule 2 or FM DRUM's page (measured)

The sibling found it this morning: frame `+0xa58` is the master tuning in tenths of a hertz, and the runner's frames carried 0 (`dnfw.waverider.frame` now writes 4400). On `e84875c4` with rule 1 at every site (`DNFW_G12_WIDE=1`, its own snapshot), each machine on all sixteen tracks with the init page **as it is**, struck on block 1:

- **FM TONE sounds on every track, equally** (peak 0.048 by block 6; the sibling measured 0.046). So its silence under AH (passes 25 to 28) was the tuning word. The lead pass 28 left (rule 2's writers of its operator flags) is closed: no misreading is left to find there.
- **FM DRUM sounds on every track too** (peak 0.048), with the page whose level slots pass 28 called the cause. **Pass 28's answer to the build session was wrong:** its silence was the tuning word as well. Setting those slots to 0x4000 made it sound some other way at 0 Hz. Its "suggested" (give FM DRUM a page the ColdFire sends) still has value, but not as the cure.
- **A second correction:** passes 27 and 28 called FM TONE's voice block 0x348 bytes. It is 0x240 (576): stock's tuning writer and my own pass 22 table both say so. The conclusion on the four sites stands (`0x241438` and `0x2413b4` are inside voice 0's 0x240 bytes too).
- **Long task F57/F58:** item 2 is done. What is left is item 3 (the voice check with a struck note, `park`, `mnm`, `perc` and `scenes` under rule 1 everywhere, and the stereo line's runner); F69 above is the same rule seen from the chain.

### Checked: step `park` under rule 1 everywhere

The same step with `DNFW_G12_WIDE=1` and its own snapshot (so FM TONE's four sites are placed as the sibling and pass 28 found): **PASS**, all five checks, the same numbers to the last digit (parked 19 to 43, 11,113 instructions back, the next note 3.7e-9 of 0.027). The oscillator the default rules misplace is not one this sound uses, so the step's FM TONE evidence holds under either rule set.

### F70. A setting moved while an FM TONE voice is parked reaches its next note late: the note starts from the value the voice was parked with and glides to the new one over tens of milliseconds (low; `stab/stereo-cost`, not released; measured)

`scripts/audit_park_moved.py` (`e84875c4`, rule 1 everywhere; step park's FM TONE sound, PHASE RESET on: a note at block 1, its release at 5, parked from block 19; one slot of FM TONE's page moved at block 24, while parked, and kept; the next note at block 30; run with park.asm and without, as step park does; `docs/qa/data/pass29-park-moved-setting.json`):

| slot moved (from, to) | the next note's peak | most different sample, parked against never parked | the blocks after the strike |
|---|---|---|---|
| none (control) | 0.0479 | 7.5e-9 (-136 dB) | |
| 26, Syn Ratio C (`0x300`, `0x6000`) | 0.0458 | **1.9e-4 (-47 dB)**, on the strike block | 2.8e-5, falling about 5 % a block (2.2e-5 nine blocks on) |
| 50 (`0x4000`, `0x2000`) | 0.0289 | **4.8e-4 (-36 dB)**, on the strike block | 9.9e-5, falling about 5 % a block |
| 52 (`0x4000`, `0x2000`) | 0.0370 | **4.9e-4 (-38 dB)**, on the strike block | 1.0e-4, falling |
| 58 (`0x4000`, `0x2000`) | 0.0412 | 2.5e-5 (-64 dB) | 4.4e-6 |
| 39 (`0`, `0x6000`) | 0.0459 | 1.1e-5 (-72 dB) | 1.2e-6 |
| 43 (`0`, `0x6000`) | 0.0479 | 1.1e-5 (-73 dB) | 2.1e-6 |
| 32 (`0`, `0x6000`) | 0.0476 | 4.6e-8 (-120 dB) | |
| 25 (`0`, `0x6000`) | 0.0467 | as the control | the sound changes, and is taken on the note's block: no difference |
| the other 29 (27, 28, 29, 30, 31, 35..38, 40..42, 44..48, 51, 53..57, 59..64) | 0.0479 | as the control | these moves change nothing in this sound, so they test nothing |

- **The controls:** the same moves of slots 26 and 50 made at block 3 (during the first note, before any park): 1.2e-7 and 1.7e-7 of the note, as the unmoved control (`docs/qa/data/pass29-park-moved-setting-per-block.json`). So the difference comes from the move falling while the voice is parked, nothing else.

- **Why:** while parked, the unpack sees MIDI for the voice, so FM TONE's own state does not take its page. A never-parked silent voice takes each change on the block it comes, and its smoothing has settled by the note. The parked one gets the new value only on the note's block and glides there from the old one.
- **When, on a unit:** an FM TONE voice released and silent for 5 ms, and a setting of its page that moves before its next note. That means a knob turned between notes, a kit or pattern change that keeps FM TONE, or **an LFO on an FM TONE parameter**, which moves the frame's slot every block (Ratio C is a usual target). A p-lock on the note itself arrives with the note in both runs, so it is not affected. A trigless lock carries trigger bits, so it unparks the voice.
- **What it does:** the note's first block differs by up to -36 dB of the note, then a small glide over about 20 to 50 ms. Nothing lasting, no harm. But it is the kind of difference a "sounds the same as stock" claim has to name, and the step and the sibling's tests do not move anything while parked.
- **Suggested:**
  - Either unpark a voice whose machine page changed since its park (a running sum of its page's words, kept at the park and compared each block: about 20 reads a parked voice a block). Such a voice then pays stock's cost while its page moves, as on stock, and parks again 8 quiet blocks after.
  - Or ship it as known and name it in the test build's notes: "a setting changed or modulated while an FM TONE voice is silent reaches its next note gradually".
  - Either way, add a moved setting to step `park` (slot 26 at least), so the record says which it is.
  - All 37 slots of the page are measured above, each moved one way from the init sound. Six give a difference above -120 dB (26, 50, 52, 58, 39, 43); 29 change nothing in this sound, so they say nothing.
- **Applies to the sibling firmware:** yes. It is the same loop.

### F61 now: half answered by `cfframe`, and its header table to be re-read

- **`cfframe`** (`e84875c4`, `scripts/emu_cf_frame.py`) is F61's suggestion made for machine 5's four families: the ColdFire's own frames, struck and held, checked against the kit and played on the DSP. **The stock machines still get only model frames.** That includes FM TONE, the one machine park now acts on, and the four F67's `stock` step compares. Worth adding FM TONE to `cfframe` (its page, the tuning word, the header) and giving step `park` its frames.
- **The header table of F61** (offset 0 = 3; velocity `52 + 2 t` = `0x6400`; `84 + 2 t` = 3; 212 = `0xffff`; 216 = `0x25f8`) was read from emulated frames before the fractional products were put right. The build session has the list of the 416 words wrong without the correction. If none is at those offsets, the table stands as read.

### Where the findings stand

- **New this pass:** F69 (the chain repair leaves stock voices off tracks 0, 4, 8, 12 silent; medium for the gate) and F70 (a setting moved while an FM TONE voice is parked reaches its next note late; low; `stab/stereo-cost`). My miss owned: PARK's bound was trial AB's (pass 18). Corrected: pass 28's FM DRUM answer (it was the tuning word) and the voice block size (0x240). Closed: the long task's FM TONE question (item 2).
- **Waiting for a decision:** F68 (AL applies cleanly to `e84875c4`, checked), F69, F70, F55 (held until AD), F61 (after AH; half answered by `cfframe`). Five; the limit is eight.
- **Taken and checked:** PARK's bound (`9596a69f`); the emulator's fractional products (`e84875c4`, the build session's own find).
- **Accepted, in hand:** F67, AH (rule 1 everywhere: F69 is the same rule seen from the chain), F57, F53, F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.

## Pass 30, 2026-12-24, 16:47 (`stab/v117` read: F68 is trial AL as sent and F70's still-page rule checked line by line; the build session's question on `perc/regs.py` answered: its liveness holds for both programs it runs on, with one entry each, and three things it takes on trust that today's programs happen to keep, F71; the question on F70's rule, a word outside the page that FM TONE smooths while silent, measured)

Read on `stab/v117` `52d6ba5f` (from `stab/loop-regs` `15be9dbd`, from `stab/stereo-cost` `49b85845`). The v1.17-t1 gate runs on `0d6ae7bd...` (stretch 7, 0 FAIL so far, per the build session's log).

### Checked: F68 in `23af18ec`

`scripts/gen_fxrest_asm.py`'s change is trial AL's, line for line: the moved setting's new age is written, the old age decides this block, so a send effect at rest rests one more block and runs from the next, when the guard has counted it. My step check (`moved_held`, "moved (audit F68)") is in step `fxrest`. The build session's log has step `fxrest` PASS (11 checks) and step `park` PASS on `4bf12a2e`. Nothing more to ask of it.

### Checked: F70's rule, `23af18ec` (`scripts/gen_park_asm.py`), read line by line

- **The page's place.** The frame is byte-addressed, little-endian, 146 bytes a track from 218; parameter 25 of track t is at byte 218 + 146t. For t even that byte is the high half of the word at 216 + 146t, so the code takes that half and then 20 words from 220 (parameters 26 to 65). For t odd 146t is 2 mod 4, so 218 + 146t is a word boundary: 20 words (25 to 64), then the low half of the next word (65), shifted up 16 so parameter 66 in the high half drops out. Both are right, and parameter 66 is never in the sum.
- **The sum.** A word adds as `hi << 16 | lo`, so one parameter that changes always changes the sum (its change is under 2^16 in either half). Two that change together can cancel: see below.
- **The wake and the wait.** A parked voice whose sum differs from the last block's is woken on that block. `STILL` is set to 193 and counted down from that block, and `AGE` is held at 0 until it reaches 0. So a voice parks again 192 + 8 blocks after the last move. On the wake, the registers the clear path reads (R2, the frame's machine; R7, the parity; I0, the machine word) are the ones set before the sum: the sum uses only R5, R6, R10 and I4. So the wake gives stock's copy of the last frame the voice's machine back, as a trigger's does.
- **Not taken on a trigger block, nor for a machine that is not parked.** Those blocks jump past the sum, so the next block compares against an older one and may count a move that was not there. That only makes the voice wait longer: safe.
- **`PSUM` is not in the zeroing list** (`GATE`, `MASK`, `NPARK`, `BLOCKS`, `AGE`, `STILL`, `PST`). The L2 state is zeros at load, so the first block reads 0, differs, and waits: safe too. Worth zeroing with the rest anyway, so a reload into dirty L2 does the same.

### Answer: is the liveness in `src/dnfw/perc/regs.py` sound?

I generated both programs the pass runs on at `52d6ba5f`, before and after it (`dnfw.perc.program` through `gen_perc_asm.build`: 36,452 lines, 189 counted loops, 105 moved; `dnfw.sampler.program`: 8,627 lines, 15 loops, 1 moved). Then I checked each way the pass could be wrong against the real text (`scripts/audit_regs_check.py`):

| what could break it | what the pass does about it | what the programs do |
|---|---|---|
| an entry into our code that no label shows | nothing: it assumes none | **one entry each.** I checked every hex address in all 26 DSP sources against PERC's range (sw `0xbe0000..0xbf2000`) and SMP's. The only jump into PERC from outside it is `block_count.asm`'s `JUMP 0xbe0000`, `wr_perc`'s first line. The only jump into SMP is PERC's last, `JUMP 0xbd8000`, `wr_smp`'s first line. An interrupt returns with every register as it was, so it is no entry in this sense. |
| a jump form it does not read | an unknown line reads everything, but its target is not a successor | none. PERC's 2,367 transfers are all of the three forms it reads (`JUMP 0x0;` with its target in the note, an absolute `JUMP 0x...;`, `JUMP (M14, I12);`), and so are SMP's 712. No `(DB)`, `CALL`, `RTS`, `DO` or conditional return. All 446 of PERC's `I12 = 0x0` calls are followed by a jump to their routine, which is what the pass's search for the callee assumes. |
| a jump from outside a moved loop to a label inside its body | **not checked.** Only jumps to the top label are counted, and only jumps out of the body are refused. Liveness catches such a jump if it comes after the loop (the count word is then live after the loop), not if it comes from before it. | none: no label inside any of the 106 moved loops is the target of a jump from outside it |
| the count word reached through an index register | **not checked.** The word is followed only as `DM(0x...)`. | none found. Of the six words PERC moved (`0x2ddee0`, `0x2ddee4`, `0x2ddf48`, `0x2e5d40`, `0x2e5dc0`, `0x2e5dd0`), only the last three have an index base within 1 KB below them: `I1 = 0x2e5d00`, given to `mnm_dec`, which reads `0x2e5d00..0x2e5d24` through it and its own loop's count `0x2e5d40` by address. In SMP, its one moved word `0x2df884` sits two words past a 32-float buffer at `0x2df800`. Two loops index that buffer: loop 99 writes 32 words from its start, and loop 111 reads pairs at an index set to 0 and run 16 times. Both stop at `0x2df87c`. Read, not traced on the emulator. |
| the flags | **not modelled.** The pass's second init form, `Rr = PASS R0` (used when the count is not a constant), sets the ALU flags where the line it replaces (`DM(c) = R0`) set none. | not used. All 95 moved loops with their count outside R0 had a constant count (`R0 = N` became `Rr = N`), and 10 kept R0 itself. No `PASS` was added. |
| a register stock or an interrupt keeps something in | the exit reads everything, so a register is free only where our own code writes it again on every way out | so the pass never takes a register our code did not already overwrite before leaving. An interrupt that relied on one would already have been broken by our code. It adds nothing new. |

So, for both programs as they are, the liveness is sound on every count above: I found no entry into our code that no label shows. The model still counts in memory, and the runner compares outputs only, so a wrong register would show only in a scene that runs that loop. That is one more reason the three guards below belong in the pass itself.

### F71. `perc/regs.py` takes three things on trust that today's programs happen to keep (nit, latent: no effect in either program at `52d6ba5f`; a guard for the next change)

- **Evidence:** the table above.
- **Suggested**, each a few lines in `counts()`, so that a later program that breaks one fails at generation and does not ship:
  1. Refuse a loop if any label strictly inside it (after its top, up to its end) is the target of a jump from outside it.
  2. Refuse a loop if its count word's address, or one within the program's index reach of it, appears in any line other than `DM(w)` (or keep the count words in a scratch area nothing indexes, and assert it).
  3. Drop the `Rr = PASS R0` form, which nothing uses today, or require that no conditional comes after it before the flags are set again.
- **Applies to the sibling firmware:** only if it takes `regs.py`. Nothing in it does today that I know of.

### Answer: a word outside parameters 25..65 that FM TONE smooths while silent (measured: none in the track's slot; the frame's MASTER TUNE being checked under rule 1)

`scripts/audit_park_outside.py` (new; on the build session's `audit_park_trial.run`, so the timing is step `park`'s). `stab/v117` `52d6ba5f`, default run-time rules, track 0, FM TONE's init sound, PHASE RESET on, release knob 2: a note at block 1, its release at 5, the page counted as still from block 2 (`still_at`, as the step does), parked from block 19. One word moved at block 28 while parked, and kept; the next note at 44. Each case is run with park.asm and without, and the table gives the next note's most different sample against its peak (`docs/qa/data/pass30-park-outside-page-t0.json`):

| moved at block 28 | parked | next note, parked against never parked |
|---|---|---|
| nothing (control) | 19..43 | 3.7e-9 of 0.027 (1.4e-7) |
| parameter 25 (the page's first; `0` to `0x6000`) | 19..27: **woken at the move** | 1.1e-33 |
| parameter 65 (the page's last) | 19..27: **woken at the move** | 1.1e-33 |
| 66..79, the filter page (FREQ, RESO, env depth and times, BASE, WIDTH, routing, key tracking) | 19..43 | as the control (1.4e-7 at most; FREQ: 2.9e-9 of a note it closes to 0.0025) |
| 80..92, the amp page (attack, hold, decay, sustain, release, pan, volume, mode, reset) | 19..43 | as the control |
| 95 bit reduction, 97, 98 overdrive, 99 | 19..43 | as the control (98: 2.2e-7) |
| 96, sample-rate reduction (`0` to `0x6000`) | 19..43 | 1.1e-3 of 0.036 (-30 dB) under the default rules; **under rule 1 everywhere, at `0x6000` and at `0x2000`: 3.7e-9, as the control.** The default rules' misreading, not the park (below) |
| header FILTER type | 19..43 | 1.8e-8 |
| header LEVEL | 19..43 | as the control (see the limits) |
| MASTER TUNE (frame word `0xa58`, 4400 to 4320) | 19..43 | 9.6e-5 of 0.027 (3.6e-3, -49 dB) under the default rules; under rule 1 everywhere, see below |
| 26 up `0x1000` and 50 down `0x1000` on the same block | 19..43: **not woken** (the sum stands) | **7.1e-6 of 0.043 (1.7e-4, -76 dB)** |
| 26 up `0x1000` and 52 down `0x1000` | 19..43: not woken | as the control (these values change nothing in this note) |

- **So the park skips FM TONE's render alone.** The filter, amp and FX stages go on running for a parked track, or what they smooth does not depend on it. RIFT's auditor found the same on its tree today (its report 69, all 36 rows within 1e-7).
- **SRR is the runner's, not the park's (evidence for F69).** Under the default run-time rules the SRR row differs. Moved at block 28 while parked: 1.1e-3 on the strike block, 4.3e-4, then 5.4e-5 falling about 2 % a block. Set from block 0 and never moved: 4.5e-4 of 0.050 (-41 dB), then 2.6e-5 falling about 1.5 % a block (`pass30-park-srr-*-default-rules.json`). Under rule 1 everywhere (`DNFW_G12_WIDE=1`, its own snapshot), the same moves at `0x6000` and at RIFT's `0x2000` give 3.7e-9, exactly the control (`pass30-park-srr-moved-rule1-everywhere.json`). So the default rules misread stock's sample-rate reducer **on track 0** too. F69 had them misreading the chain only off tracks 0, 4, 8 and 12. A step that runs a stock track with SRR on, under the default rules, can show a difference the unit does not have, or hide one it does. One more reason for F69's decision (rule 1 everywhere, then every step again); until then, keep SRR off in the steps' stock sounds. I nearly reported this as a park fault. RIFT's clean row is what made me run it again.
- **Under rule 1 everywhere** (`pass30-park-pair-note-tune-rule1-everywhere.json`, `pass30-park-srr-from-block0-rule1-everywhere.json`; the next note at 44, read to block 55):

| moved at block 28, while parked | parked | next note, parked against never parked | per block from the note |
|---|---|---|---|
| nothing | 19..43 | 7.5e-9 of 0.048 (1.6e-7) | |
| SRR set from block 0 (`0x6000`), never moved | 19..43 | 3.7e-9 | as the control |
| 26 up `0x1000`, 50 down `0x1000` | 19..43: not woken | **7.1e-6 of 0.046 (1.5e-4, -76 dB)** | 7.1e-6, then 8.4e-7 falling about 5 % a block |
| the track's NOTE word (header `2 + 2t`, `0x3c00` to `0x6000`), no trigger bit | 19..43: not woken | **3.0e-4 of 0.046 (6.4e-3, -44 dB)** | the strike block alone; 2e-7 the next, then the control |
| MASTER TUNE to `0x6000` (an extreme value) | 19..43: not woken | 2.1e-6 of 0.046 (4.6e-5, -87 dB) | 2.1e-6, then 3.7e-7 falling about 5 % a block |

  So two inputs of the voice's pitch lie outside the page, the frame's NOTE word for the track and MASTER TUNE, and the sum watches neither. At a real setting, MASTER TUNE misses clearly: F72 below.
- **The pair** is RIFT's F128, found first there and handed to the build session today with a fix (`31775e6c`, the rotated sum), and since F132 a still better sum (rotated plus plain shifted up 8). This run confirms only that `stab/v117` has the plain sum's gap, nothing new.
- **Limits.** The table above is under the default rules, which misread SRR (below): a clean row there is backed by RIFT's same sweep, and every row that differed was run again under rule 1. Pan (89) and the track's LEVEL (header 116) are applied after the track buffer the runner reads, in the mix, so their rows say nothing either way. Volume (90) is read by the amp setup (`docs/waverider-feasibility.md`), so its row does count. One value a word, one sound, one track.

### Checked: the 192-block wait is long enough for the page's two quickest-heard settings (rule 1 everywhere)

Step `park`'s "moved before the park" case moves slot 26 at block 10 of a 48-block run. With the wait, the voice then never parks in it, so the step shows that a move keeps a voice from parking, not that 192 blocks is enough. So, the same sound with the move at block 3 and the next note at 216 (`docs/qa/data/pass30-park-192-block-wait-rule1-everywhere.json`):

| moved at block 3 | parked | next note, parked against never parked |
|---|---|---|
| nothing | 19..215 | 3.7e-9 of 0.027 (1.4e-7) |
| 26 (`0x300` to `0x6000`) | **203..215** (3 + 192 + 8) | 7.5e-9 of 0.045 (1.7e-7) |
| 50 (`0x4000` to `0x2000`) | **203..215** | 7.5e-9 of 0.020 (3.8e-7) |

So the wait does what it says for the two settings F70 measured gliding at about 5 % a block, to the control's level. A setting stock smooths more slowly than that would need a longer wait; none of the page's 37 showed one in pass 29, but only six of them changed the init sound at all.

### F72. PARK's sum does not watch the voice's pitch from outside its page: MASTER TUNE, and the track's NOTE word, reach a parked FM TONE voice's next note late (low; `stab/v117`, in v1.17-t1 if it ships as gated; measured under rule 1 everywhere)

- **Evidence** (`scripts/audit_park_outside.py`, rule 1 everywhere, step park's sound, PHASE RESET on, parked from block 19, the move at 28 and kept, the next note at 44):
  - **MASTER TUNE 440.0 to 432.0** (frame word `0xa58`, 4400 to 4320): not woken. Next note 9.6e-5 of 0.048 (2.0e-3, **-54 dB**) on the strike block, then 2.0e-5 (-68 dB) falling about 5 % a block: a glide into tune over some 50 blocks (35 ms). The same figure, to the digit, under the default rules (`pass30-park-master-tune-432-rule1-everywhere.json`).
  - **The track's NOTE word** (header `2 + 2t`) changed with no trigger bit: not woken. Next note **-44 dB** on its strike block alone (above).
- **Why:** both feed FM TONE's pitch, which stock smooths on a silent voice as it does the page. A parked voice takes them only at the note.
- **When, on a unit:** MASTER TUNE turned while an FM TONE voice has been silent for 128 ms or more: every such voice's next note glides into tune. The NOTE word changes with a trigger in every case I know (a trig, a trigless lock), and a trigger wakes the voice. So that row matters only if the ColdFire ever moves the word without one; a bend or slide carried in its fine part would.
- **What it does:** with PHASE RESET on, a short glide at the start of the next note, about -54 dB of it for a 32-cent retune. With it off, the next note's operator phases differ from stock's for the whole note (-10 dB as a difference of samples). No harm either way.
- **Suggested:** add both words to each voice's sum: `0xa58` (one word for every voice) and the track's NOTE half word at `2 + 2t`. That is about six instructions a voice. Add MASTER TUNE moved while parked to step `park` as well.
- **With PHASE RESET off it is not a glide but the whole note** (`pass30-park-master-tune-note-phase-reset-off-rule1-everywhere.json`). The kept phases go on stepping at the rate measured at the park, so after a pitch change they are no longer where stock's are:
  - MASTER TUNE 440 to 432 while parked: the next note is off by **1.4e-2 of 0.046 (0.31, -10 dB)**, on every block read (4.5e-3, 6.4e-3, then 7e-3 to 1.4e-2).
  - The NOTE word moved with no trigger: off by **7.7e-2 of 0.046** (more than the note), on every block.
  - The control with PHASE RESET off: 1.1e-8.
  - It is the operators' phases, so the note is not broken. But with PHASE RESET off, a parked voice's start phases are what park.asm promises to keep as stock's ("for a voice whose pitch stood still"), and a retune breaks that silently. Both words in the sum wake the voice on the change, and stock's own stepping takes over from there.
- **Applies to the sibling:** yes, if its sum covers the page alone (it is the same loop).

### Where the findings stand

- **New this pass:** F71 (nit, latent: three things `regs.py` takes on trust) and F72 (low: PARK's sum does not watch MASTER TUNE or the track's NOTE word). Evidence for F69: the default rules misread stock's SRR on track 0.
- **Answered:** `regs.py`'s liveness (sound for both programs as they are); a word outside the page that FM TONE smooths while silent (none in the track's slot; outside it, F72).
- **Waiting for a decision:** F71, F72, F55 (held until AD). Three; the limit is eight.
- **Taken and checked:** F68 (trial AL, line for line), F70 (the still-page rule; the 192-block wait measured for 26 and 50).
- **Accepted, in hand:** F69 (after this build), F67 and F61 (with F69), F57, F53, F49. The pair is RIFT's F128/F132, with the build session.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **The odd track, measured** (track 1, rule 1 everywhere, `pass30-park-track1-edges-pair-rule1-everywhere.json`): parameters 25 and 65 each wake the voice at the move (parked 19..27), the next note to the control. The pair 26/50 stays parked, 1.7e-4, as on track 0. So both parities' edge words are summed right.
- **Not run this pass:** pan and LEVEL at the main mix.

## Pass 31, 2026-12-24, 22:47 (`stab/v118` `0d3ac60d` read: F72 taken in `55a7a6fe` and read line by line; park.asm's sum modelled and the model held to park.asm on the runner, word for word; the new sum swept for what it misses, F73; F71 taken in `01740cb1` and checked, the programs unchanged; CONTROL ALL `a276c623` and the save-while-loading fix `0d3ac60d` read)

Read on `stab/v118` `0d3ac60d` (from `stab/park-swap` `55a7a6fe`, `stab/ctrlall` `a276c623`, `stab/gate-reuse`, and `01740cb1` F71). The reply to pass 30 (`REPLY-dn2mk2-to-rift-and-auditor-control-all-and-pass-30`, `...-park-sum-widths`): F71, F72 and PSUM's zeroing accepted; the sibling firmware's F132 taken (turned sum plus the plain sum shifted up by 8).

### Checked: F72 in `55a7a6fe` (`scripts/gen_park_asm.py`, `park.asm`), read line by line

- **MASTER TUNE's place.** Frame byte `0xa58` (2648) is a multiple of 4, so the word there holds it in its low half; the code takes `AND 0xffff`. The same place as `frame.MASTER_TUNE` and PERC's `MASTER_TUNE_WORD`.
- **The NOTE word's place.** Header byte `2 + 2t`. For t odd that byte is a word boundary: the word's low half, shifted up 16. For t even it is the high half of the word at `2t`, kept with `AND 0xffff0000`. Both right. For t = 0 the half dropped is the frame's word 0, not a track's.
- **Registers.** The sum now uses R1, R3, R5, R6, R10 and I4. R3 held "the last machine that is parked" (0) before the sum and is compared again at `wr_pa_awake`; it is set back to `PARK_TYPES` right after the sum. R1 is set again (`R1 = R13 AND R0`) before its next read. R7, the parity, is only tested. So the wake and clear paths see what they saw before.
- **`PSUM`** is now zeroed with the rest (pass 30's nit).
- **Even tracks:** MASTER TUNE and slot 25 share the low half, so R3 is doubled before slot 25 joins the turned sum. In the plain sum they share bits, which does not matter (it is there for pairs in different halves).
- **The adds are written operand first**, which the assembler gives 32 bits; `check_widths.py` now holds every object to the assembler's widths in the gate.

### Checked: the model is park.asm, word for word (runner)

`scripts/audit_psum.py` is the sum in Python, as the docstring above `wr_pa_voice` lays it out. Two readings of it, one by slot and one by the 32-bit words park.asm loads, agree on 800 random frames over all 16 tracks. Then on the runner (`stab/v118`, default rules): tracks 0, 1, 6 and 15 on FM TONE, every page word, MASTER TUNE and the NOTE words random from block 2 (whole values every third block), 30 blocks. **park.asm's `PSUM` word is the model's on every block and every track** (`docs/qa/data/pass31-psum-model-vs-runner.json`). So what the model misses, park.asm misses.

### The new sum swept (the model; `audit_psum.py sweep`, `docs/qa/data/pass31-psum-sweep.json`)

Four sums on the same pages (random whole values, `coarse << 8`; both parities, two pages each): **plain** (v1.17-t1: the page, plain), **turned** (`2ca6a8b9`: the page, turned a bit a word), **both** (`55a7a6fe`: MASTER TUNE and NOTE in, turned + plain << 8, one word), and **pair** (the same two sums as `55a7a6fe`, kept as two words and each compared).

| what changes on one block | plain | turned | both (`55a7a6fe`) | pair |
|---|---|---|---|---|
| one setting, to any of its 65,536 values | 0 | 0 | **4 of 10.7 M** (one value of slot 49 on even tracks, one of slot 50 on odd, a page) | 0 |
| MASTER TUNE, 380.0 to 500.0 Hz | all | all | 0 | 0 |
| the NOTE word, every whole note | all | all | 0 | 0 |
| two settings moved, whole values (all 820 pairs x 16,383) | 2.6e-3 | 4.5e-4 | **1.8e-4** (up to 126 of 16,383 on some pairs) | 0 |
| two settings exchanged, whole values | 0.49 | 4.2e-3 | 6.8e-7 | 0 |
| two settings, one whole step each, either way (2,000 pages a parity) | | 4.1e-3 | **1.1e-5** (most on odd 26,57: about 0.7 % of pages) | 0 |
| 3 settings moved together, whole values (400,000) | | | 2.3e-5 | 0 |
| 4 / 6 / 41 settings moved together | | | 2.5e-6 / 0 / 0 | 0 / 0 / 0 |

- **So `55a7a6fe` does what F72 asked**: MASTER TUNE and the NOTE word now always move the sum, and the sibling firmware's exchanges are all but closed.
- **Why "both" still misses.** The plain sum shifted up by 8 keeps only the low 8 bits of a high-half slot's change, and nothing at all of a whole-value change there: `k·0x100 << 16 << 8` is `k·2^32`. So for whole values the plain sum covers the low-half slots only. And adding the two sums into one word lets one cancel the other, so a single setting can now leave it standing, which neither sum alone ever allowed. (Those single values have fine part `0x80` on whole-value pages, so a whole-value knob cannot reach them; a fine one can.)
- **Kept as two words, the same two sums miss nothing tried.** The plain sum alone sees every change but equal and opposite ones in the same half; the turned sum puts those on different bits.

### Checked on the runner: F72 and the sibling's pair are closed; the new sum's misses are real (`stab/v118`, rule 1 everywhere, track 1)

`scripts/audit_park_outside.py` (now with `multi:` for several settings on one block), track 1 (an odd track: the page starts in a word's low half), step park's FM TONE sound, PHASE RESET on, parked from block 19, the move at block 28 and kept, the next note at 44 (`docs/qa/data/pass31-park-t1-f72-pair-blind-rule1-everywhere.json`):

| moved at block 28, while parked | parked | next note, parked against never parked |
|---|---|---|
| nothing (control) | 19..43 | 3.7e-9 of 0.027 (1.4e-7) |
| 26 up `0x1000`, 50 down `0x1000` (pass 30: not woken, -76 dB) | 19..27: **woken at the move** | 1.1e-33 |
| 26 up `0x1000`, 52 down `0x1000` | 19..27: woken | 1.1e-33 |
| MASTER TUNE 440.0 to 432.0 (F72: not woken, -54 dB) | 19..27: **woken** | 1.1e-33 |
| the NOTE word `0x3c00` to `0x6000`, no trigger bit (F72: not woken, -44 dB) | 19..27: **woken** | 1.1e-33 |
| slot 50 `0x4000` to **`0x4080`** (the one value the model gives for this page) | 19..43: **not woken** | **1.6e-4 of 0.026 (6.0e-3, -44 dB)**, from the block after the strike, then 2.4e-5, 3.3e-5 |
| slot 50 `0x4000` to `0x4100` (control) | 19..27: woken | 1.1e-33 |
| Ratio C (26) `0x0300` to `0x1400` and slot 57 `0x4000` to **`0x3f00`** (one step down), same block (one of seven such pairs the model gives) | 19..43: **not woken** | **4.7e-4 of 0.045 (1.1e-2, -39 dB)**, then 5.8e-5, 7.9e-5 |
| the same with 57 to `0x3e00` (control) | 19..27: woken | 1.1e-33 |

**With PHASE RESET off** (track 0, rule 1 everywhere, read to block 55; `docs/qa/data/pass31-park-t0-f72-phase-reset-off-rule1-everywhere.json`), where pass 30 had the whole next note off by -10 dB (MASTER TUNE) and by more than the note (the NOTE word): both now wake the voice at the move (parked 19..27), and the next note is the control's on every block to 55 (1.2e-33; the control itself 1.1e-8).

So F72's two words and the sibling's pair now wake the voice, and its next note is the control's exactly. And the model's misses happen on the runner as the model says: each one leaves the voice parked through the change, and its next note slides from the old setting.

### F73. PARK's new sum can be left standing by one fine-valued setting, or by two settings moved on one block; the same two sums kept as two words miss none of the cases tried (nit; `stab/park-swap` `55a7a6fe`, in `stab/v118`; not in v1.17-t1)

- **Evidence:** the sweep table and the runner rows above.
- **Why:** the plain sum shifted up by 8 drops the top 8 bits of every high-half slot's change, and all of a whole-value one (`k·0x100 << 24` is `k·2^32`). And with the two sums added into one word, one can cancel the other. Before `55a7a6fe`, no single setting could leave the sum standing; now one value of one slot a page can (slot 49 on even tracks, slot 50 on odd, where the turned sum turns a high-half slot 8 times, onto the plain sum's own bits).
- **When, on a unit:** while an FM TONE voice is parked: a knob with fine steps landing on that one value; or two settings changing on the same block (0.67 ms): two knobs at once, a MIDI pair, or a sound replaced by a near copy. For two arbitrary whole values that is about 1 in 5,600; for two one-step moves about 1 in 90,000, and about 1 in 140 on odd tracks' 26 and 57. A setting that keeps moving is caught on its next block, so only a jump matters.
- **What it does:** F70's effect: the next note slides from the old setting, about -40 dB at its start. No harm.
- **Suggested:** keep the plain sum unshifted in a second word per voice, and wake when either word differs. That is 16 words of state and about four instructions a voice (a load, a compare and a store; the shift and add go). It missed nothing in any row above. Park's own map at `55a7a6fe` has 16 words between `SAVE`'s end (`S + 0xbf`) and `PST` (`S + 0x100`) that nothing references, on the newest twelve `stab/*` branches either (`S` = `PARK_STATE_L2`); the memory-map step should confirm. Or keep `55a7a6fe` as it is: what it misses is rare and harmless.
- **Applies to the sibling firmware:** yes, if it adds its F132 plain sum into the turned one as `55a7a6fe` does.

### Checked: F71 in `01740cb1` (`src/dnfw/perc/regs.py`)

- **The programs are unchanged.** I regenerated PERC and SMP on `stab/v118` (`gen_perc_asm.py`, `gen_smp_asm.py`): both texts are byte for byte the committed ones. The pass's own counts: PERC 189 loops, 105 moved; SMP 15 loops, 1 moved; refused `entered` 0 and `indexed` 0 in both. The same as pass 30's.
- **Item 1** (a jump from outside a loop into its body): refused as suggested. Every jump and every return whose target lies after the loop's top and up to its end, from a line outside the loop and outside the routines it calls. Its test is right both ways.
- **Item 3** (`Rr = PASS R0`): gone. A count that is not a constant stays in memory.
- **Item 2** (an index that could reach the count's word) **looks one way, 16 bytes.** A count word is refused if it lies 0 to 15 bytes **above** an address the program loads as a constant. The programs also index **below** a base: PERC reads `DM(-83, I5)` (332 bytes under a pointer it loads from memory) and `DM(-1, I1)` (VO-6's table); SMP stores `DM(-20, I1)` to `DM(-4, I1)` (80 to 16 bytes under `0x2e1390 + 4s`). And above it by up to `DM(71, I3)` (284 bytes). None of these reaches a count word today: SMP's stores land at `0x2e1340..0x2e138c`, far from its one count word `0x2df884`; PERC's `I5` is its slot's Machinedrum words plus `0x30c` (`0x2e1400 + 1024 s`, so the read is at `+0x1c0`, at most `0x2e51c0`), 2.9 KB under the nearest count word `0x2e5d40`; VO-6's `I1` walks its own table. So for today's text the pass is sound; the guard is narrower than the reach the programs actually use. **Nit:** make the reach both ways and as wide as the largest offset in the text (or check that every count word sits in a scratch area that no constant base lies within that reach of). Not worth holding anything for.
- **Commit identity:** `01740cb1` and `0d3ac60d` went out as "Claude <noreply@anthropic.com>" (the container's default), not De-Pattern. No owner's name in either. The same slip as my own in pass 29; `git config user.name/user.email` in each new clone prevents it.

### Read: CONTROL ALL from our pages (`a276c623`, the sibling firmware's find)

`csrc/sampler/fmt.c ctrl_all_other`, in the setter's write hook (`smp_quant`): a write into slots 25..65 of a kit sound other than the active track's, while [TRK] is held, within 100 ms of a knob turn, between tracks of two different machines of which one is ours, keeps the old value. Right on every count I checked: the kit's sixteen sounds are told apart by place (`52 + 1163 t`, the active one excluded), stock machines among themselves are left as stock, the same machine's tracks still follow, and the gate step's control (`ca_on` 0) fails as it should.
- **One edge, a question:** the setter's write is the same for MIDI. A MIDI CC (or NRPN) that sets another machine's track while [TRK] is held, within 100 ms of a knob turn on our page, is kept out too. Only a CC sweep's last value can be lost that way (the next one goes through after 100 ms). Probably not worth a branch; say if MIDI writes can be told apart (the comment says they go through, which is true only outside the 100 ms).

### Read: a take saved while samples still load (`0d3ac60d`, the sibling firmware's find)

`link.c slot_range` returns "nothing to load" for the slot being saved (`sstate && k == s_slot`), so neither its frames nor its entry are loaded over the DSP's take. The control (`smp_save_skip` 0) fails as it should, and the take's 256 sectors are all saved with it on.
- **A question, not a finding:** `slot_range` is asked once, as a slot starts. A load already part way through slot k when its save begins goes on with k's old entry. That writes over the take only if k's old sample lay where the take is placed. Can `smp_rec_place` give the take room that the same slot's old sample still holds? If it can, the loader should also stop a slot under way when that slot's save begins.

### Measured: park.asm's own time with the new sum (default rules; `scripts/audit_park_cost.py`, now with `--still-at`)

Sixteen FM TONE voices, struck on block 1 and released on block 5 (`docs/qa/data/pass31-park-cost-*.txt`):

| tree | trigger blocks | every other block, all sixteen summed | all sixteen read before they park (`--still-at 6`) | sixteen parked |
|---|---|---|---|---|
| v1.17-t1 (`52d6ba5f`, the page's plain sum) | 976 | 2,840 | | |
| `stab/v118` (`55a7a6fe`'s sum) | 976 | **4,528** | **8,175 to 9,061** | 4,968 |
| pass 29 (`stab/v117` before F70: no sum) | | 976 to 1,480 | up to 5,632 | |

- So the sum costs about **222 instructions a voice a block** now (116 with v1.17-t1's plain sum), for every FM TONE voice on a block with no trigger of its own, sounding or not. Sixteen such voices: 4,528 a block where v1.16 spent about 40; the worst block, the one where they park, is 9,061. Parked, the block falls from about 350,000 to 170,000 instructions, so the trade is still a good one by far. Park runs after MARK0, so the guard counts it.
- F73's second word adds about 4 a voice (64 a block).
- Still unmeasured (pass 29): what this time before stock's copy of the receive page costs against the SPI's phase. 9,061 is under 3 % of the 350,000-instruction block it precedes. Not a finding; worth knowing if a frame is ever seen torn on a unit.

### Measured: pan, volume and LEVEL moved while parked reach the next note as on stock (rule 1 everywhere, track 0)

Pass 30 could not say: the runner reads the track buffer, before pan and LEVEL. The main mix itself is not readable here either: MIX_BUF is 0.0 when the engine call returns, because the runner does not model stock's FX and master path (it goes NaN and is cleared; `docs/user-reports.md` T3). So `scripts/audit_park_mix.py` reads what stock's pan stage writes (sw `0x1c9ae7..0x1c9b30`): each voice's stereo buffer at `0x257ee8 + 0x100 v`, L then R, all sixteen voices, the buffers the sends and the main bus read. The same scene as above, the move at 28 while parked, the next note at 44 (`docs/qa/data/pass31-park-t0-pan-volume-level-sends-rule1-everywhere.json`):

| moved at block 28, while parked | parked | woken | next note, panned buffers, parked against never parked | the move heard |
|---|---|---|---|---|
| nothing | 19..43 | no | 9.3e-10 of 0.0053 (1.8e-7) | L = R = 0.0029 |
| pan (89) hard left | 19..43 | no | 1.3e-7 relative | L 0.0041, R 0 |
| pan (89) hard right | 19..43 | no | 1.3e-7 relative | mirrored |
| volume (90), `0x2000` | 19..43 | no | 1.3e-7 relative | peak 0.00044 |
| header LEVEL (`116 + 2t`), `0x6400` to `0x2000` | 19..43 | no | 2.2e-7 relative | peak 0.00054 |
| 86, 87, 88 | 19..43 | no | as the control | not in these buffers |

- **So pan, the amp's volume and the track's LEVEL need no wake:** stock applies them after the voice on every block, parked or not, and the next note is panned and levelled exactly as without park. Not in the sum, rightly.
- **Limit:** 86 to 88 change nothing in these buffers. If they are the sends, they act on the send bus, which this runner does not model, so their rows say nothing either way. One sound, track 0.

### Where the findings stand

- **New this pass:** F73 (nit: the new sum's own misses; two words miss none tried).
- **Waiting for a decision:** F73, F55 (held until AD). Two; the limit is eight.
- **Taken and checked:** F72 (code and runner, PHASE RESET on and off), F71 (programs unchanged; item 2 a nit), the sibling's F128 pair (woken on the runner).
- **Accepted, in hand:** F69 (after this build: rule 1 everywhere), F67 and F61 (with F69), F57, F53, F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry.
- **Questions for the build session:** a MIDI write kept out by CONTROL ALL's 100 ms window; a load part way through a slot when that slot's save begins.
- **Not measurable on this runner:** the sends and the master at a parked voice's next note (no FX path).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-31-f72-closed-f73-sum-misses-two-words-f71-checked-2026-12-24.md`.

## Pass 32, 2026-12-25, 16:47 (`stab/v119` `1b699649` read and run: v1.19-t1's TICK_LEFT, the sibling's F138, is right inside the band, but its gate step `lateguard` FAILs on its own build: the F30 case's control can no longer raise LIMIT, F74; a block more than 66,333 cycles late is outside the band and keeps the whole frame's limit, the sibling's F140 here too, F75, with trial AM (0 bytes); the sibling's F139 does not apply (nothing here reads PERIOD); F71 item 2 (`da4fc104`) checked, both programs regenerate byte for byte; CONTROL ALL `01269e79` and the dropped load `b3bfc590` read)

Read and run on `stab/v119` `1b699649` (1.19-t1; parent `f44518a2` on `stab/v118`). No reply to pass 31 yet: F73 and F55 wait for a decision. The build session's reply to the sibling (`REPLY-dn2mk2-to-rift-sample-machines-split-late-block-link-number-2026-12-25`) says the `lateguard` scene had not run on this commit; it is the first thing run here.

### Checked: TICK_LEFT (`1b699649`, `src/dnfw/perc/guard.py entry`, `perc.asm` 4325..4345), read

- **The code is the sibling's trial BK.** Inside the band (`PERIOD_MIN..PERIOD_MAX`, 600,000..733,000), `R9 = 1,335,334 - reading; R9 = MIN(R9, 666,667)`, then `PERIOD`, the 0.6016 limit and `tail_limit` as before. Four instructions: the PERC object grows 20 bytes (132,988 to 133,008; `perc.asm` 29,318 instructions). The constants are right: `0x146026` = 2 x 666,667 + 2,000, `0xa2c2b` = 666,667. `perc.asm`, `smp.asm` regenerate from the source byte for byte (`gen_perc_asm.py`, `gen_smp_asm.py`).
- **The sibling's F139 does not apply here.** Its fault was a second reader that takes `PERIOD` as the frame's length (`if_crowded`). Here nothing reads `PERIOD` (`GUARD + 0x10`): not the DSP text (the one store at `perc.asm` 4343; no other object names `0x2de010`), not the ColdFire, not `dn2diag.py`; only my own `audit_late_guard.py` prints it. Everything after the store takes the time left from `R9`/`R13`: the limit, `tail_limit` (the cushion `P/8`, the floor `P/4`, the 0.6875 P test on a TAIL reading) and the stereo line's `Chain.limit` (`P/32`, its floor `P/8`, and `STREF`, the slots there is no time for). Measuring all of these from the time left is right for the limit and `STREF`; the cushion and TAIL's test are discussed under F75.
- **What TICK_LEFT cannot know** (as the sibling's auditor says of BK): a second late block in a row reads about P and is treated as on time; and a reading outside the band never reaches it (F75).

### Run: the gate's own `lateguard` step on `1b699649` FAILs (`docs/qa/data/pass32-lateguard-step-v119-1b699649.log`)

`sharc_waverider_m5.py --steps lateguard` (default rules, the `_g13` snapshot), 168 s:

| check | result | numbers |
|---|---|---|
| one block of 1.6 frames: LIMIT not raised after it, no frame lost | PASS | 179,875 at it, 179,875 after, 0 lost |
| **the control (the band before v1.05) raises LIMIT after the long block** | **FAIL** | 179,875 at it, **67,166 after** (PERIOD 0.403 P) |
| a block 0.08 of a frame late has that much less, and the next, on time, as much as before (F138) | PASS | 179,875, **153,833**, 179,826 |
| the control (a whole frame, late or not) fails that | PASS | 179,875, 179,951, 179,827 |

So the step, and the gate, fail on the build it was written for. That is F74 below; nothing is wrong with the guard itself.

### F74. `lateguard`'s F30 control can no longer fail as meant: with TICK_LEFT, a longer reading always gives less time, so the old band alone lowers LIMIT; the step, and the gate, FAIL on `1b699649` (function: gate; `stab/v119`, 1.19-t1; no unit risk)

- **Evidence:** the table above. The control patches the band back to 300,000..3,000,000, as before v1.05. The 1.6-frame block's next reading (1,066,667) is then inside the band, and TICK_LEFT turns it into 1,335,334 - 1,066,667 = 268,667 cycles left: LIMIT falls to 67,166 instead of rising. The check wants a rise, so it FAILs. The guard is right to lower it: the block after a 1.6-frame block has 0.4 of a frame left.
- **Why it cannot be mended with constants:** `R9 = TICK_LEFT - reading` falls as the reading grows, whatever TICK_LEFT is, and the `MIN` against a frame caps it. So F30 (a longer reading raising LIMIT) cannot come back while that instruction is there, and no constant swap can make a control that shows it.
- **Suggested (tried, `docs/qa/data/pass32-lateguard-control.patch`):** make the control the guard before v1.05 in full: the old band, and a PERIOD that grows with the reading. Five same-length swaps in the PERC object: the band to 300,000..3,000,000, FRAME to 3,000,000, TICK_LEFT to 100,000 and `R9 = R10 - R9` to `R9 = R10 + R9` (selas gives both 4 bytes; `R9 = PASS R9` is 2, which shifts the program and stops the run at block 0: the patch asserts every swap keeps its length). **On `1b699649` the step then PASSes, 4 of 4**: the control raises LIMIT from 267,375 to 617,450 (`docs/qa/data/pass32-lateguard-step-v119-control-patched.log`). Or drop that control and keep only the check, saying why: TICK_LEFT makes F30 impossible by construction.
- **A nit on the F138 check beside it:** it passes by 1,042 cycles. The late block's LIMIT is 153,833 against a threshold of 154,875 (179,875 - 25,000). It is not the time left that sets it here but `tail_limit`'s floor, P'/4 (615,334 / 4 = 153,833). This runner's frame is busy: TAIL 206,500 plus 197,000 held for the send effects, so `P - TAILX - P/8` is near the floor on time and under it once late. A small change to the scene or the floor would fail the check with the guard still right. A threshold from the rule itself would hold: `max(l0 - 7/8 (X - 2,000), P'/4)` plus 2 %, or simply `l0 - 0.4 X` (21,333 at X = 53,333).
- **Applies to the sibling firmware:** only if its `lateguard` keeps a band-only control beside `TICK_LEFT` (its report 74 ran BL against its own `lateguard` and `latevoice`: PASS).

### F75. A block that starts more than 66,333 cycles late is outside the band, so TICK_LEFT never sees it: it is given the whole frame's LIMIT (at most LATE_LIMIT, 200,000) and can end past its tick; and the on-time block after it, whose reading is then under 600,000, keeps that limit. The sibling's F140, here too (sound, low; since v1.05's band, and wider than F138's half; `stab/v119`; measured; trial AM, 0 bytes)

The code, `guard.entry` on `1b699649`: a reading over `PERIOD_MAX` (733,000) jumps to `gkeep` with `LIMIT = MIN(LIMIT, LATE_LIMIT)` (trial L, F44); one under `PERIOD_MIN` (600,000) jumps to `gkeep` with LIMIT as it was. Neither reaches TICK_LEFT, `tail_limit` or the stereo line's `Chain.limit` (so `TAILX` and `STREF` also stay from the last block). A block X late reads P + X; the block after it, on time, reads P - X.

**Measured** (`scripts/audit_late_tick.py`, the clock of `audit_late_guard.py`: a block starts at its tick or when the one before it ended; sixteen TRX-CY voices struck every 4 blocks, more than fits, so voices are left out on every block; default rules, the `_g13` snapshot). On time here: LIMIT 179,875 (TAIL 206,500, plus about 197,000 held for the send effects), 6 to 8 voices left out, each block ends 110,000 to 126,000 before the next tick. Block 12 is made long, so block 13 starts X late. "Past" is block 13's end against its own tick (+ is late):

| X | as built: block 13's LIMIT | its end, past its tick | block 14 | trial AM: block 13's LIMIT | its end | block 14 |
|---|---|---|---|---|---|---|
| 20,000 | 164,201 | -109,310 | on time, LIMIT 179,827 | 164,201 | -111,830 | on time, 179,827 |
| 60,000 | 152,166 | -84,628 | on time | 152,166 | -71,829 | on time |
| 80,000 | **179,875** (the whole frame's) | -34,331 | on time | 147,166 | -67,267 | on time |
| 150,000 | **179,875** | **+35,669** | starts 35,669 late | 129,666 | -12,705 | on time |
| 250,000 | **179,875** | **+135,669** | starts 135,669 late, ends **+10,890**; block 15 starts late too | 104,666 | +71,977 | starts 71,977 late, ends -37,409 |

(`docs/qa/data/pass32-late-tick-v119-as-built*.json`, `...-band-333334-1000000.json`. The two images' runs differ by up to 13,000 in our voices' own time on a block, a different voice being left out, so read the LIMIT column first. Where AM's LIMIT is a multiple of a quarter of the time left, it is `tail_limit`'s floor P'/4: in this busy frame the floor, not `P - TAILX - P/8`, sets a late block's limit.)

- **So past 66,333 late the late block gets the whole frame**: the first half of F138 comes back, for the latest blocks, which have the least time. 150,000 late, it ends 35,669 past its tick and makes the next block late; 250,000 late, two blocks in a row end past their ticks. With AM the time left sets it, and 150,000 late ends in time.
- **The second half comes back when LATE_LIMIT binds.** That is a frame whose own LIMIT is over 200,000 (a lighter stock tail: `docs/guard-cushion.md` puts LIMIT at 0.31 P only with a busy tail). The late block is clamped to 200,000. The block after it reads P - X, which is under 600,000 for X over 66,667, so the clamp is kept on a block that has the whole frame. Stand-in on this runner, LATE_LIMIT patched to 150,000 (it plays the part of a frame whose own LIMIT is 240,000), X 80,000: block 13 gets 150,000 and leaves 9 voices out; **block 14, on time with the whole frame, keeps 150,000 and leaves 9 out again**; block 15 is back at 180,003 and 7 (`...-late-limit-150000.json`). The same voices left out two blocks in a row: here a PERC voice's second strike in its note; **a sample voice's second left-out block in a note ends that note** (`STRUCK`, v0.49).
- **When, on a unit:** only for a block that starts more than a tenth of a frame late. That takes an overrun before it, or stock holding the handler off. How often a unit does that is not known. The sibling's question 2 (report 74) asks the same, and nothing here can say; the gate's `pageslip` scenes show stock can also skip a pass, which reads as two frames and is outside any band.
- **Suggested, trial AM (0 bytes, `docs/qa/data/pass32-trial-AM.patch`): the band 333,334..1,000,000**, the sibling's BL without its first half (nothing here reads PERIOD). A block up to half a frame late is given the time left; a short reading down to a third of a frame gives a whole frame. A skipped pass (2 P) and anything over half a frame late keep F44's clamp, as now. `perc.asm` changes in its two constants only (`0x927c0` to `0x51616`, `0xb2f48` to `0xf4240`; the object stays 133,008 bytes). Its gate case, in the same patch: `lateguard` gets a block of 1.2 frames (outside v1.05's band). The next block must have at least 25,000 less and end before its tick, and the one after it as much as before. The control is v1.05's band. **On the AM tree, `lateguard` PASSes 6 of 6** (`docs/qa/data/pass32-lateguard-step-trial-AM.log`): the block 0.2 late gets 133,833 and ends 0.044 of a frame before its tick. Under the control it gets 179,875 and ends 0.029 past, and the next block starts late.
- **Left as it is, on purpose:** under AM `tail_limit`'s cushion (P'/8) and its test on a TAIL reading (0.6875 P') shrink with the time left, by up to 41,667 at half a frame late. The end of a late block then moves X/8 nearer its tick than an on-time block's end. In this runner the floor P'/4 sets the late block's limit anyway. A cushion of the nominal P/8 would be the exact form (as the sibling's auditor says of `a2filters`); I do not propose it without a unit's reason.
- **Applies to the sibling firmware:** it is the sibling's own F140 (report 74, trial BL); this is the same gap in this firmware's band, which is the same word.

**Trial AM against the rest of the guard's steps** (the AM tree: `1b699649` with the two band constants and both patches above): `guard`, `lockout`, `pageslip` and `reserve` all PASS (184 s; `docs/qa/data/pass32-trial-AM-guard-pageslip-lockout-reserve.log`); `scenes` PASSes all nine checks (1,143 s; F31, F34, F33, F36, F56, F40, F32, F51; `docs/qa/data/pass32-trial-AM-scenes.log`). `pageslip`'s skipped pass reads two frames, outside AM's band as it was outside v1.05's, and still counts `SLIPS`.

**A soak, as built against AM** (`audit_late_tick.py --soak 200 --seed 1`: the same scene for 200 blocks; on about one block in ten, chosen at random, the block is made long so that the next starts X late, X uniform 0..300,000; the same blocks and X for both; `docs/qa/data/pass32-soak-*-seed1.json`). "Past their tick" counts the blocks that were not made long:

| | late starts | of them over 66,333 | blocks past their tick | overrun, total | worst | frames lost | voices left out |
|---|---|---|---|---|---|---|---|
| as built (`1b699649`) | 26 | 17 | 10 | 720,864 | 147,253 | 0 | 1,202 |
| trial AM | 22 | 14 | 5 | 321,366 | 114,288 | 0 | 1,248 |

- Both include block 0, the first block (LIMIT 0.6 P, nothing measured yet), which ends 114,288 past its tick in both. Without it: **9 blocks and 606,576 cycles past as built, 4 and 207,078 with AM**, worst 147,253 against 64,180.
- **Block 1 is F44's own case.** It starts 114,288 late, so as built it gets LATE_LIMIT (200,000), ends 20,509 past, and block 2 keeps 200,000. With AM it gets the time left (138,594) and ends 69,941 early.
- Where as built runs two blocks past in a row (block 112, 288,897 late: +147,253, then +6,324), AM runs one (+64,180, then 78,681 early).
- **The price:** 46 voice-blocks more left out over 200 blocks (3.8 %), all on late blocks, which have less time.
- **With smaller lateness** (`--seed 2 --rate 0.15 --max 120000`: 29 blocks made long, X up to 120,000): as built, only blocks 0 and 1 end past their tick (the start-up above: +114,288, +20,509); AM, only block 0. Voices left out 1,224 against 1,245 (1.7 %). This runner's frame has 110,000 to 126,000 to spare on time (the send effects' time is held for but they cost less here), so a block up to 120,000 late given the whole frame still fits. On a unit with less to spare the edge moves down. (`...-seed2-max120000.json`)

### Checked: F71 item 2 (`da4fc104`, its test `f44518a2`)

`REACH` is now 32 bytes, either side (`abs(word - address) <= 0x20`), where pass 31 found 16 bytes, one way. The commit gives its reason for not going as wide as the text's longest offsets: at 64 bytes, loops nothing indexes are refused, and those offsets are from a voice's or a slot's own words, which no count lies near (pass 31 traced the same bases). Accepted. **Both programs regenerate byte for byte on `1b699649`** (`gen_perc_asm.py`, 29,318 instructions; `gen_smp_asm.py`, 6,888), so the wider reach refuses no loop that was moved. The test holds both edges. Closed.

### Read: CONTROL ALL from our pages (`01269e79`)

It replaces `a276c623`'s block. The owner calls CONTROL ALL a feature: stock turns the same knob on every track, each track's own machine deciding what that knob is. The fault the sibling found is now fixed at its root: the page reader answered every track's lookup with the ACTIVE track's page, and now it answers for the track asked about. STRT, LEN and LOOP stop at 120.00 on a track whose machine has the fine controls. So pass 31's question (a MIDI write kept out within CONTROL ALL's 100 ms window) no longer arises: there is no window. Step `ctrlall` is rewritten to stock's rule, and its control (the old lookup) moves a wrong setting. Read, not run (an emulator step).

### Read: a slot emptied while its frames still load (`b3bfc590`, pass 31's question)

The answer to pass 31's question is yes: `smp_rec_place` could give a new take the room an emptied slot was still loading into. Fixed both ways:
- `range_held`, before each chunk in the recordings' area: some slot other than the one being saved must still hold frames in what is left of the range. If none does, the load of that range ends (`smp_dropped`).
- `smp_rec_place` keeps the chunk in flight (`L_SEND`/`L_VERIFY`) clear, and offers its end as a place.

`L_READ` reads and stages its chunk in the same call that checks `range_held` (`image_read`, then `L_SEND`), so no chunk can slip between the check and the send. A take starts only after the user has emptied the slot. By then the loader's next `L_READ` has normally dropped the range, long before the take's own entry exists (it is written when the take is saved, and `is_saving` keeps it out while it saves). Right as read. Scene `link16 dropload` and its control are in the gate. Read, not run.

### F76. The stereo line's slot promise, which lasts a whole note, is now judged on one block's time left: a stereo note struck on a late block can be mixed to mono for its whole length (nit; `stab/v119`; read, not measured)

- **The code:** `perc/program.py Chain.limit`, run from `tail_limit` with R13 = P. Since `1b699649`, P there is the time left. `R10 = P - TAILX - P/32` is what our voices, our entry and the slots have. `STREF` counts the slots (at `SLOT_NEEDS`, 46,000 each, after `MARK - MARK0 + DRUM_ROOM`) that do not fit in it. A stereo note with no slot yet is promised one only if `STNEXT + STREF < SLOTS`. Otherwise it is `EX_MIX_*`: L and R mixed in one, **until its next note** (`perc/program.py` 1175..1195).
- **So:** on a block X late, `R10` is about 0.97 X smaller, which is one slot more refused at X up to 66,333 (as built) and up to seven, all four slots, under trial AM. A stereo note struck on that one block then plays mono for its whole length, though every block after it is on time with room for its slot. Before `1b699649` the error went the other way: a late block's longer reading promised slots the block did not have, and the guard then had to catch them.
- **Using the time left is right for LIMIT, which is this block's.** The promise is for every block of the note.
- **Suggested:** take `STREF`'s `R10` from the nominal frame (`FRAME`, a constant) and keep `LIMIT`'s from R13: about three instructions in `Chain.limit`. More worth it if trial AM is taken, since AM widens the band.
- **Not measured:** the runner's stereo scenes do not start blocks late, and building one is more than this pass had room for. A note struck exactly on a late block is rare; the cost is a stereo sample heard mono until its next trig.
- **Applies to the sibling firmware:** only where a promise that outlives the block is judged from TICK_LEFT's time left.

### Where the findings stand

- **New this pass:** F74 (the gate's `lateguard` fails on `1b699649`: its F30 control; a working control tried), F75 (low: the band's edges keep TICK_LEFT from blocks more than 66,333 late; trial AM, 0 bytes, with its gate case), F76 (nit: the stereo slot promise judged on one late block).
- **Waiting for a decision:** F74, F75, F76, F73, F55 (held until AD). Five; the limit is eight.
- **Taken and checked this pass:** F71 item 2 (closed); the sibling's F138 as TICK_LEFT (right inside the band); pass 31's two questions answered by `01269e79` and `b3bfc590`.
- **Does not apply here:** the sibling's F139 (nothing reads PERIOD).
- **Accepted, in hand:** F69 (rule 1 everywhere, after v1.18-t1's gate), F67 and F61 (with F69), F57, F53, F49.
- **Deferred:** F38 to January; F44 until its clamp counts from our entry (trial AM leaves that clamp only for a skipped pass and blocks over half a frame late).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-32-lateguard-fails-on-v119-f74-band-edge-f75-trial-AM-2026-12-25.md`.

## Pass 33, 2026-12-25, 22:47 (`stab/v119` `2811e54a` and `27d39fec` checked: F74, F75 (trial AM) and F76 are in as decided; `lateguard` PASSes 6 of 6 here; perc.asm and smp.asm regenerate byte for byte; F76 measured for the first time: a stereo note struck on a late block now gets its slot as on time, where the code before it played up to all four mono for their whole length; a gate case for it, with a control, PASSes 8 of 8 on a copy of the step; the PROTO guard read; the sibling's F141 does not apply)

Read and run on `stab/v119` `27d39fec` (parent `2811e54a`, then `1b699649`). New since pass 32: the reply `REPLY-dn2mk2-to-stability-auditor-pass-32-2026-12-25` (F74, F75 and F76 taken; F138's threshold nit taken as 20,000; F73 and F55 still held; a scene for F76 wanted, "yours or mine, not urgent"); `2811e54a` (the three fixes); `27d39fec` (the PROTO guard); on main only notices. No firing message. v1.18-t1's full gate is still in its runs (the build session's worklog, run 7). Nothing built for a unit.

### Checked: `2811e54a` (F74, F75, F76) and `27d39fec`, read and regenerated

- **F75 (trial AM):** `PERIOD_MIN, PERIOD_MAX = 333_334, 1_000_000`, `perc.asm` 4326 and 4329 (`0x51616`, `0xf4240`). AM exactly.
- **F76:** `Chain.limit` now loads `TAILX` and sets `R10 = FRAME - FRAME/32 - TAILX` (`perc.asm`: `R8 = DM(0x200b9720); R10 = 0x9daca; R10 = R10 - R8;`, 645,834 = 666,667 - 20,833) before the `STREF` count. `LIMIT` and the slots' share of it (`in_use`, its floor P/8) still take R13, the time left. As suggested. The object grows 14 bytes (133,008 to 133,022).
- **F74:** the control is pass 32's five same-length swaps, with the lengths asserted and each pattern asserted once in the object. The F138 threshold is 20,000 (pass 32's nit: the floor P'/4 makes the 0.08 block 26,042 lower; margin 6,042).
- **Regenerated on `27d39fec`:** `gen_perc_asm.py` (29,321 instructions, 133,022 bytes) and `gen_smp_asm.py` (6,888) both write the committed texts byte for byte.
- **`27d39fec`:** `#if PROTO >= 12 && PROTO < 100 #error`, before the HELLO reply that sends `PROTO` as a 16-bit word. A preprocessor guard only (same bytes); right. The comment says "the sibling", no name.

### Run: the gate's `lateguard` on `27d39fec`: PASS, 6 of 6 (`docs/qa/data/pass33-lateguard-step-v119-27d39fec.log`, 160 s)

The build session's numbers, to the cycle: the 1.6-frame block 179,874 → 179,874, 0 lost; the F30 control 267,375 → 617,451; F138 179,874 → 153,833 → 179,828, its control 179,950; the 0.2 block (F75) ends 0.044 before its tick, the band control past it. **F74 and F75 closed.**

### Measured: F76, a stereo note struck on a late block (`scripts/audit_late_stereo.py`, new)

The scene: tracks 1 to 4 ONESHOT on the pool's fifth slot, a stereo sample (`audit_guard_scenes.stereo_slot`'s BEAT, the right side a quarter later), all four struck on block 13 only; tracks 5 to 16 TRX-CY struck every 4 blocks (block 13 among them). `audit_late_tick.py`'s clock: block 12 is made long, so block 13 starts X late. Default rules, the `_g13` snapshot. **The build:** `27d39fec` as it is. **The control:** `1b699649` with AM's two band constants swapped in (pass 32's AM tree), which is the build less F76's three instructions. In this runner, on time, `STREF` is 1: three slots fit (`R10` 245,000 against our entry, about 18,000, + DRUM_ROOM + 3 × 46,000), so three notes are promised and the fourth (track 1) is mixed, in both trees.

| X (block 13 late) | build: notes promised a slot on block 13, then what sounds | build: block 13 past its tick | control: promised, then | control: past its tick |
|---|---|---|---|---|
| 0 | 3; three stereo from block 13 | -153,106 | 3; the same | -153,113 |
| 50,000 | 3; three stereo | -105,691 | **2** (STREF 2): one more mono for its whole note | -115,236 |
| 100,000 | 3; three stereo | -55,691 | **1** (STREF 3) | -74,751 |
| 133,333 | 3; three stereo | -22,358 | **0** (STREF 4): all four mono, every block after | -52,588 |
| 200,000 | 3; two start on block 13, the third is left out there (LIMIT 117,166, the floor P'/4) and starts on block 14, stereo | **+17,589** | **0**: all four start mono on block 13 | **+14,079** |
| 300,000 | 3, all three left out (LIMIT 92,166); block 14 judges them again with STREF 2: two stereo, one mixed | **+62,537** | 0: two start mono, two left out; block 14 promises those two | **+79,707** |

(`docs/qa/data/pass33-late-stereo-v119-27d39fec.*`, `...-control-1b699649-band-AM.*`.) Every block after block 13 ends before its tick in both trees; no frame lost.

- **F76's fix does what it says.** Up to a fifth of a frame late, a stereo note struck on a late block is promised its slot exactly as on time, and the late block still ends in time (it ends 10,000 to 30,000 later than the control's, which renders mixed voices instead of stereo strikes). The code before it already played one note mono at 50,000 late and all four at 133,333, for their whole length.
- **Past that, the cost moves, it does not grow.** At 200,000 late the build ends 3,510 cycles further past its tick than the control and plays one note one block (0.67 ms) late in stereo, where the control plays all four on time in mono. At 300,000 late the build ends 17,170 cycles earlier than the control (it starts three promised notes on the next block rather than two mixed ones on this), and both end with two stereo and two mono.
- **Why block 14 says STREF 2 at 300,000:** our entry on the block after a strike is 25,689 (17,561 otherwise, in every case) and `TAILX` reads 403,459 there against 400,648 on time (block 13's tail had no slots to take out). So the third slot misses by 1,314 cycles: this scene sits within about 3,000 of that slot's edge. A runner margin, not a fault: the note the late block could not start is judged again by the next block's own `STREF`, as designed.
- **F76 closed.**

### A gate case for F76, as asked ("yours or mine"): `docs/qa/data/pass33-lateguard-f76-case.patch`

Two more runs in `step_lateguard`, on the scene above with block 13 0.15 of a frame late (100,000):

- **The check:** `STREF` on the late block equals the on-time block's before it, `SLOTS - STREF` notes (at least one) are promised (`EXPECT` bit 0), the block ends before its tick and no frame is lost.
- **The control:** the promise judged on the time left again. `R10 = 0x9daca; R10 = R10 - R8;` (8 bytes) becomes `R10 = PASS R13; R10 = R10 - R8; NOP; NOP;` (8 bytes), so `R10 = P - TAILX` with R13 the time left. That is P/32 kinder than the code before `2811e54a`, so it refuses no more than that code did. selas gives `R10 = R10 - R8` 2 bytes and `R10 = R13 - R8` 4, hence the NOPs. The patch asserts the lengths and that the pattern is in the object once.
- **On a copy of `27d39fec` with the patch: PASS, 8 of 8, 227 s** (69 s more; `...-lateguard-step-v119-with-f76-case.log`). The build: `STREF` 1, 1, 1, three promised, ends 0.084 before its tick. The control: `STREF` 1, **3**, 1, one promised.
- It applies cleanly to `27d39fec`. Take it, change it, or leave it: it is offered, not required.

### Checked: the sibling's F141 does not apply

Its F141 is about its `LOCK_ORDER` (`f87e61bb`), a lock class in the steal order's sort key. Nothing in this firmware has one: `LOCK_ORDER`, `LASTBITS` and any lock class are absent from `stab/v119` and `main` (`src`, `csrc`, `scripts`). (The sibling's auditor asked, in its standing ask 1, whether this firmware has a lock order of its own: it does not.)

### Run: the pass-32 soak on the build's own tree (`audit_late_tick.py --soak 200 --seed 1` on `27d39fec`)

5 of the blocks not made long end past their tick (4 without block 0's start-up), 321,397 cycles in all, worst 114,294, 0 frames lost, 1,248 voice-blocks left out. Trial AM's tree in pass 32: 5, 321,366, 114,288, 0, 1,248. The same to 31 cycles (F76's 14 bytes; no stereo note in this scene). (`docs/qa/data/pass33-soak-v119-27d39fec-seed1.json`.) Pass 32's "if AM is taken, run `lateguard` and the soak on the build's own tree": done, both as measured on the trial.

### F77. A ringing stereo-format sample voice has about 2,000 cycles between its share of RESERVE and its admission. The sample part's own time is not in RESERVE. So when PERC fills its limit, the last ringing stereo voice is left out, and two such blocks in 64 end its note, on time (sound, low; on `27d39fec` and on v1.19-t1 `1b699649`; older than v1.19; measured; no trial yet)

Found while measuring F76 with notes that ring (`audit_late_stereo.py --struck-at 3 --loop --perc N`, with new levers). Tracks 1 to 4 ONESHOT on the stereo sample, PLAY 64 (looping), struck once at block 3: three get slots, track 1 is mixed (STREF 1). Tracks 5 to 4 + N are TRX-CY, struck every 4 blocks; the rest have no machine of ours. Every block is on time.

| TRX-CY tracks | PERC voices left out a block | looping stereo notes ended (of 4) |
|---|---|---|
| 0 | 0 | none in 26 blocks |
| 4 | 0 | none in 26 blocks |
| 8 | 2 to 3 | track 4's at block 9 (6 blocks after its strike) |
| 12 | 6 to 7 | tracks 4, 3, 2 at blocks 6, 12 and 19 (v1.19-t1: track 4 at block 12) |
| 8, the four notes mono (pool slot 4, 6,700 a voice) | 1 to 2 | none, and none left out |

(`docs/qa/data/pass33-ring-perc{0,4,8}-v119.json`, `...-ring-v119-27d39fec.json` (12), `...-ring-v119t1-1b699649.json`, `...-ring-perc8-mono-diag-v119.json`.) Each note is left out once (STRUCK's bit, the cost word easing by a quarter), runs a few blocks, is left out again before the 64-block forgive, and `STOP` ends it.

**Where the time goes** (8 TRX-CY, block 5, the block track 4 takes its first strike; `...-ring-perc8-diag-v119.json`, a hook at the sample machines' entry):
- LIMIT 183,211; RESERVE 60,330 (18,364 for the mixed voice, 14,023 for each stereo one: `EX_KEEP`, cost × 17/16); LIMIT_PERC 122,881.
- PERC ends, and the sample part begins, at 123,935: 1,054 past LIMIT_PERC.
- The first three sample voices take 48,516. Their cost words add to 43,677: the sample part's entry and each voice's guard and wrappers are 4,839 more, which RESERVE does not hold.
- At track 4's turn 10,760 are left to LIMIT. Its admission asks for `EXPECT`: max(13,200 - `EX_SLACK` 8,000, `SMP_IDLE_FLOOR` 12,000) = 12,000. So it is left out by 1,240. Our voices end at 172,451, 10,760 under LIMIT, with the voice silent.

**Why mono is not hit, and stereo is:**
- A ringing mono voice's share is max(cost × 1.25, 12,000): 12,000 for a 6,700 voice. That is 5,300 of room each, which covers the overheads.
- A ringing stereo-format voice's share is cost × 17/16, about 800 over its cost. Its admission floor of 12,000 sits only about 2,000 under that share.
- `EX_SLACK` was meant to let a ringing stereo voice end up to 8,000 past LIMIT. For any voice under 20,000 the 12,000 floor takes that slack away. The stereo voices here cost 13,200; the mixed one 17,300.
- The PERC voices left out are the guard's order. A sample note ended is not: v0.49's "PERC gives way first" is what RESERVE is for.

**On a unit:** it needs PERC to be over-subscribed (its voices left out) beside two or more ringing stereo-format notes. This scene makes that with a TRX-CY struck every 4 blocks, which is far faster than music. The same holds whenever ringing drums fill LIMIT_PERC. A unit's larger stock tail makes LIMIT, and so LIMIT_PERC, smaller than this runner's. What a player hears is a long stereo sample (a pad, a loop) stopping while the drums are busy. Not a unit risk.

**Suggested (not built, not run):** put the sample part's own time in RESERVE.
- Either give a ringing stereo-format voice the mono rule's share, max(cost × 1.25, 12,000) in place of × 17/16 (about 2,500 more each at these costs).
- Or add a fixed term for each sounding sample voice, about 1,600 measured here, plus the sample part's entry.
- Either way the time comes out of PERC's limit, which is the order the guard promises.
- A gate case: this scene at 8 TRX-CY (no stereo note may end in 26 blocks), with the control the share as now.

**Applies to the sibling firmware:** only if its sample voices are reserved by a rule like `EX_KEEP` with a floor under their admission; I have not checked its sampler.

### Noted, not a finding: the runner's start-up under the two bands

Block 0 always ends about 118,000 past its tick (LIMIT 0.6 P, nothing measured yet), so block 1 reads about 785,000:
- **Under AM** that reading is inside the band. Block 1 measures, and learns block 0's large tail as TAIL's first peak (`TAILX` about 400,000 from then on).
- **Under v1.05's band** blocks 1 and 2 are outside it. The first reading taken is block 3's (`TAILX` about 373,000), and STREF is 0 until then, so a stereo note struck at block 3 is promised all four slots.

So the two trees differ for some thousands of blocks after it (TAIL eases by 1/4096 a block, about 3 s), for a reason that is only the runner's start-up. Compare trees from block 4 on, or after a quiet start. A unit runs the guard from boot.

### Where the findings stand

- **New this pass:** F77 (low: a ringing stereo-format voice's share of RESERVE against its admission floor; measured, no trial).
- **Closed this pass:** F74, F75, F76 (taken in `2811e54a`; `lateguard` 6 of 6 here, the soak as on the trial, F76 measured).
- **Waiting for a decision:** F77, F73, F55 (held until AD). Three; the limit is eight.
- **Offered:** the F76 gate case (`docs/qa/data/pass33-lateguard-f76-case.patch`, 8 of 8 on a copy of the step).
- **Does not apply here:** the sibling's F141 (no lock order).
- **Accepted, in hand:** F69 (rule 1 everywhere, after v1.18-t1's gate), F67 and F61 (with F69), F57, F53, F49.
- **Deferred:** F38 to January; F44 (its clamp now only past half a frame late, and for a skipped pass).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-33-late-block-fixes-closed-f76-measured-gate-case-f77-stereo-reserve-2026-12-25.md`.

## Pass 34, 2026-12-26, 16:47 (the F76 gate case is in `stab/v120` as offered; F77's two trials built on `stab/v120`'s tree (the same DSP as `stab/v119`) and run: both keep every looping stereo note at 8 and 12 TRX-CY, and cost nothing audible with PERC under its limit; trial AN, the build session's first choice, holds 5,000 cycles more for four voices, trial AO 10,640, and AN also takes 5,000 from PERC in a mono kit; the gate case for each, with its control, PASSes; in progress: which of the gate's controls a later change has quietly covered)

Read and run on `stab/v120` `86254188` (parent `07553fd6`, `543ad3fa`, `92e384f8`, `4bd42b40`, then `stab/v119` `f1c8c6e9`). New since pass 33: the reply `REPLY-dn2mk2-to-stability-auditor-pass-33-2026-12-26` (F74, F75, F76 closed; F77 accepted for the build after v1.19-t1, with a trial wanted, "first choice the fixed term (the sample part's entry + each sounding sample voice's guard and wrappers) ... the mono rule's share as the comparison", what each takes from PERC's limit in a kit with no PERC over-subscription, and the gate case at 8 TRX-CY with its control; the F76 gate case taken; F73 and F55 held; "worth a look in a later pass: other older controls that a later fix may have quietly covered"); `stab/v120`'s five commits; on main a notice. No firing message. Nothing built for a unit.

`stab/v120` changes no DSP word: `src/dnfw/perc`, `src/dnfw/sampler` and `sharc_code.json` are as `stab/v119`'s. So a trial built on either tree is the same object, and every patch below applies to both (`git apply --check`).

### Checked: the F76 gate case (`4bd42b40`)

`scripts/sharc_waverider_m5.py`'s change is my patch line for line (the two diffs' `+`/`-` lines are identical). Taken as offered. Run on the trial tree below (with F77's trial AN, which does not touch `STREF`): see "Run: the guard's steps on trial AN".

### Measured: what the sample part spends beyond its voices' cost words (v1.20's runner, every block on time, no PERC)

`audit_late_stereo.py --loop --perc 0 --struck-at 3`, 1 to 4 ringing ONESHOT voices on the pool's fourth slot (mono) or fifth (stereo); the time from the sample machines' entry (`dsp.SMP_SW`) to `OURS_END`, less the voices' cost words, block 8 (`docs/qa/data/pass34-overhead-{mono,stereo}-n{1..4}.json`):

| voices | mono: part's time, cost words, rest | stereo-format: part's time, cost words, rest |
|---|---|---|
| 1 | 10,598, 6,814, **3,784** | 17,362, 13,369, **3,993** |
| 2 | 17,530, 13,629, **3,901** | 30,895, 26,747, **4,148** |
| 3 | 24,462, 20,443, **4,019** | 44,428, 40,128, **4,300** |
| 4 | 31,394, 27,258, **4,136** | 61,939 (one mixed), 57,532, **4,407** |

So the part's own entry is about **3,670 (mono) to 3,840 (stereo-format)**, once, and each voice's guard and wrappers only **about 120 (mono) to 150 (stereo-format)** more than its cost word. Pass 33's 4,839 for three stereo voices beside 8 TRX-CY is this entry, three voices' 150 and the fourth voice's skip path. (Pass 33's "about 1,600 a voice" was that total over three: it is nearly all entry.) Also seen: PERC's own entry grows about 615 a sample voice (`perc_limit`'s loop and `stereo_expect`); that is in our entry, before LIMIT_PERC applies.

Not measured: the entry with the loader at work (a VERIFY chunk, F37's), which is larger during a load.

### Built: F77's two trials (`docs/qa/data/pass34-f77-trial-AN.patch`, `...-AO.patch`; regenerated with `gen_perc_asm.py` and assembled with `gen_waverider_sharc.py --assemble`; only PERC's object changes)

- **Trial AN, the fixed term** (the build session's first choice), in `perc/guard.py perc_limit`: each sounding or struck sample voice's share gains `SMP_WRAP_RES` = 250 (its guard and wrappers, 150 measured), after `stereo_expect` has set it, so `EXPECT` (its admission) is unchanged; and RESERVE gains `SMP_ENTRY_RES` = 4,000 (the part's entry, 3,840 measured) once, when it is not 0, and is stored with it (the sampler's verify reads RESERVE = 0 as "no sample voice sounding", F37, so that stays true). 7 instructions, 26 bytes (PERC 133,022 to 133,048).
- **Trial AO, the mono rule's share**, in `perc/program.py stereo_expect`'s ringing stereo branch: `R12 = LSHIFT R2 BY -4` becomes `BY -2`, so a ringing stereo-format voice holds max(cost x 1.25, 12,000) (its cap `EX_RING_MAX` kept), not cost x 17/16. 0 bytes.

### Run: the F77 scene on the three trees (`audit_late_stereo.py --stereo 4 --loop --perc N --struck-at 3 --blocks 26`, every block on time)

Tracks 1 to 4 ONESHOT on the stereo sample, PLAY 64 (looping), struck once at block 3 (three get slots, track 1 mixed: STREF 1); tracks 5 to 4 + N TRX-CY struck every 4 blocks; the rest no machine of ours. "PERC left out": voice-blocks from block 5 to 25. "PERC's end under LIMIT_PERC": the least, over blocks 5 to 25, of LIMIT_PERC less the sample part's start (minus: PERC ran past its limit). (`docs/qa/data/pass34-ring-*.json`; as built at 12 TRX-CY is pass 33's `27d39fec` run, the same DSP.)

| TRX-CY | tree | stereo notes ended (of 4) | RESERVE | LIMIT_PERC | PERC left out | PERC's end under LIMIT_PERC | our end under LIMIT |
|---|---|---|---|---|---|---|---|
| 4 | as built | none | 60,301..61,226 | 123,034..124,353 | **0** | 33,189 | 32,293 |
| 4 | AN | none | 65,301..66,226 | 118,034..119,353 | **0** | 28,176 | 32,280 |
| 4 | AO | none | 70,942..72,032 | 112,231..113,680 | **0** | 22,402 | 32,293 |
| 8 | as built | **track 4, block 9** | 46,311..61,029 | 122,483..137,882 | 43 | -1,230 | 460 |
| 8 | AN | none | 65,301..66,226 | 117,374..118,696 | 58 | -1,189 | 2,844 |
| 8 | AO | none | 70,942..72,032 | 111,571..113,020 | 64 | 3,412 | 13,302 |
| 12 | as built (pass 33) | **tracks 4, 3, 2** (blocks 6, 12, 19) | | | | | |
| 12 | AN | none | 63,376..66,187 | 116,733..119,319 | 144 | **-5,969** | **899** |
| 12 | AO | none | 70,939..72,029 | 110,906..112,356 | 155 | -1,383 | 8,805 |
| 8, mono notes | as built (pass 33) | none | 48,000 | 134,068..135,417 | 27 | | |
| 8, mono notes | AN | none | 53,000 | 129,068..130,567 | **41** | 4,298 | 26,099 |

Every block of every run ends before its tick (at least 61,982 before it) and no frame is lost.

- **Both trials keep every looping stereo note** at 8 and 12 TRX-CY, where as built ends one and three.
- **With PERC under its limit (4 TRX-CY) neither costs anything audible.** No PERC voice is left out in any tree, PERC ends at least 22,402 cycles under its (lower) limit, and our voices end where they did (32,280 against 32,293 under LIMIT). That is what the build session asked to see.
- **What each takes from PERC's limit:** AN 5,000 with four sample voices (4,000 + 4 x 250), whatever their format. AO 10,640 with four ringing stereo-format voices (about 2,500 for each 13,300 voice, 3,250 for the 17,400 mixed one), and nothing for mono ones.
- **Where they differ:**
  - **AN in a mono kit:** with four mono looping notes beside 8 TRX-CY, which as built already plays (no note ended), AN leaves 14 more PERC voice-blocks out in 21 blocks (41 against 27), for nothing the samples needed. A ringing mono voice already has about 5,300 of room in its 12,000 floor. AO leaves a mono kit exactly as built.
  - **AN's margin at 12 TRX-CY is thin.** PERC runs up to 5,969 cycles past its limit there (one admitted PERC voice costing more than expected), which AN's term does not hold, and our voices end 899 cycles under LIMIT. So the fourth stereo voice is admitted with little to spare. AO's larger share happens to hold PERC's overrun too: 8,805 under LIMIT at 12.
- **My reading:** AN holds what was measured missing, as asked, and fixes the scene. AO fixes it with more room and touches only the voices that need it, at a higher price per stereo voice. A third choice, built later this pass for F79: trial AP (AN's terms and `SMP_IDLE_FLOOR` 8,000), which fixes the scene and gives PERC more room than as built. Each gate case below catches the fault (AP's needs its own control, see F79). The build session's call.

### Offered: the gate case, in step `reserve` (`docs/qa/data/pass34-f77-reserve-gate-case-AN.patch`, and `...-AO.patch` for trial AO)

- **The scene:** the one above at 8 TRX-CY, 26 blocks, through `audit_late_guard.run` with no long block (the runner's clock with real start times, as `lateguard`). `step_reserve` takes `dk, snap, m2mach, stock` (the dispatch line passes them).
- **The checks:** no stereo note ended in 26 blocks, no frame lost, and PERC voices left out (so the scene still bites). The control must end one at least.
- **The control, AN:** its two terms 0, as before the trial. Two same-length swaps, each with the instruction after it (`R11 = 0xfa0` is in the object three times; selas gives a 16-bit immediate, 0 among them, 4 bytes); the lengths are asserted and each pattern must be in the object once. **AO:** `R12 = LSHIFT R2 BY -2` back to `BY -4` (6 bytes each).
- **On the AN tree: PASS, 6 of 6, 129 s** (`docs/qa/data/pass34-reserve-step-trial-AN.log`). The build: none ended, 58 PERC voice-blocks left out, 0 lost. The control: track 4 ended at block 9, 43 left out, as the audit script measured on the tree as built.
- **On the AO tree (its variant): PASS, 6 of 6, 137 s** (`docs/qa/data/pass34-reserve-step-trial-AO.log`). The build: none ended, 64 left out. The control: track 4 at block 9, 43 left out.
- **The step's own RESERVE checks** follow AN's terms in the AN patch: 4, 8 and 12 voices at 20,000 hold 105,000, 206,000 and 307,000; four cheap ones 53,000.
- **A slip in the step as it stands, fixed in both patches:** its 12-voice check compares the RESERVE word with `min(12 x 25,000, 3/4 of LIMIT)`. RESERVE itself is not capped (only what LIMIT_PERC takes of it), and the two are equal only because 12 x 25,000 is 300,000, the cap at the step's LIMIT of 400,000. With AN's terms RESERVE is 307,000, and the check failed on that, not on the guard. The patch compares RESERVE with the sum and LIMIT_PERC with LIMIT less `min(sum, cap)`.

### Run: the guard's steps on trial AN (`guard,lockout,pageslip,lateguard`, the `stab/v120` steps with the F76 case as taken: PASS, 477 s; `docs/qa/data/pass34-trial-AN-guard-lockout-pageslip-lateguard.log`)

- `lateguard` **8 of 8**, its four controls among them: the F76 case runs as taken on `stab/v120`'s step code (AN does not touch `STREF`).
- `lockout`: every changed track runs within 8 blocks of the change; one heavy track runs 23 of the 24 blocks after it (as built, pass 32: 24 of 24). That one block is AN's 5,500 (six mono samples) taken from PERC.
- `guard`, `pageslip`: as before.
- Trial AO touches only ringing stereo-format voices. Of these steps only `lateguard`'s F76 case has any (its four notes ring after the late block): **`lateguard` on AO, 8 of 8, 265 s** (`docs/qa/data/pass34-trial-AO-lateguard.log`).

### Begun (a long task): the gate's controls that a later change may have quietly covered (the build session's ask, after `link16`'s `saverace0`)

**Two kinds.** A control that runs in every gate and that a later fix covers is loud: the step fails, as `saverace0` did and as `lateguard`'s F30 control did (F74). It costs a gate run, but it is seen. The quiet kind is a check whose control does **not** run in the gate (an old build or a `--break` run once by hand), and whose scene a later change has stopped exercising. Then the check passes whatever the code does, and nothing says so.

**The SHARC runner's steps, by their controls** (`stab/v120`, `sharc_waverider_m5.py` and the gate's parts, `gate_sharc.GROUPS`):

| in every gate | run once by hand, not in the gate | none |
|---|---|---|
| `map` (no lookup patch), `voice` (rest-quiet), `pageslip` (stock's loop), `lateguard` (four swaps), `flexlevel` (three), `mainmark` (two), `plate` (PRE + 1), `pvmix` (step 1.0), `click` (stock) | `scenes` (v1.05, v1.06, v1.07, v1.08, v1.09, v1.10 builds, 2026-12-15 to 2026-12-23), `lockout` (the v1.06 build, 2026-12-15; its in-step control was dropped at v1.06b, and its docstring still names it), `mtune` (pre-fix objects, 2026-12-10), `stereo` (branch `negctl/t4-pan`), `slotedge` (a missing clamp, described) | `reserve` (exact words), `guard` (a positive control) |

`mtune`, `stereo` and `slotedge` judge exact values (pitch words, bits against a model), which a cost change cannot make vacuous. **`scenes` and `lockout` judge what the guard leaves out, so they need the guard under pressure, and today's sample machines cost two to three times less than when the scenes were set** (the batch reader and v1.17's recode). Measured below: F78.

**The ColdFire steps, first look** (72 `later` steps; `scripts/emu_*.py` with a `--break` mode): `recclear`, `sampknob`, `fastpaths`, `heaptrap`, `overbridge`, `link16` (`saverace0`, `dropload0`), `banks`, `ctrlall` and `mirror` run their controls in the gate, each matched to its own failure (`FAIL 3 `, a test's name, a scene's name). `flex` (seven `--break` modes, measured 2026-11-11; v1.20's `stalekit` "still to be measured"), `mute` (three) and `fineknob` (`offby1`) have controls the gate never runs. **Run this pass on v1.19-t1's published build** (`f23304ee`, from the `v119` worktree, `ship_gate`'s `EMU_ENV`; `docs/qa/data/pass34-control-*-v119t1.log`): `flex --break notrig` still fails at 1b, as recorded (the run then waits out the take, 320 periods; stopped there); `fineknob --break offby1` still fails ("FAIL: 0/1 cases", +2 where FREQ made 1), 16 minutes. **Next pass:** `flex` nosamp, wrongbuf, noclear, nohold, `--pool` poolsamp; `mute` nomute, notake, noplay; then the rest of the 72 by reading.

### F78. Five of the gate's guard scenes no longer put the guard under pressure: F31, F32, F33, F34 and F40 pass with no voice of the kind they judge left out and our voices ending 28,570 to 83,505 cycles under LIMIT, so a return of the faults they were written for would pass the gate. Their controls are old builds run once; `lockout`'s light case is the same (gate tooling, medium; no unit risk now; `stab/v120`; measured)

**Measured** on `stab/v120` (`audit_guard_scenes.py`, the step's own cases and block counts, its own runner clock; `docs/qa/data/pass34-scenes-pressure-v120-*.log`). From block 2 on (block 1 is the start-up, LIMIT 0.6 P):

| check (the fault, the release that had it) | voices of ours left out | sample voice-blocks left out | our end under LIMIT, least |
|---|---|---|---|
| F31: VO-6 beside six ringing samples plays every note (v1.06 never ran it) | **0** | 0 | **83,505** |
| F34: four TRX-CH, six samples, the loader's VERIFY and a packet every block: no sample ended (v1.05: five of six) | **0** | **0** | 43,348 |
| F32: four TRX-BD become TRX-SD with no note, beside six samples: no block lost (v1.07: 1, 2, 3, 3) | **0** | 0 | 62,045 |
| F33: eight loops wrapping together beside four TRX-CH: none ended (v1.05: 43 left out) | 4 PERC (blocks 3, 10, 18, 34) | **0** | 41,458 |
| F40: eight samples struck again beside a TRX-BD: every new note begins within 8 blocks (v1.09: two lost at each strike) | **0** | **0**; no sample note left out on its strike block (blocks 1, 25, 49) | 28,570 |
| F36 (pass 32's run, `trial AM`): the loader's real sequence beside six, then eight samples | 0, then 3 PERC blocks | 0, 0 | not measured |
| `lockout`, light: four PERC tracks change machine beside six samples (pass 32 as built: 24 of 24 blocks run) | 0 | | |

- **What each check can see now:**
  - F40 guards the owed note: a sample note left out on its own strike block is kept and played on the next. Here no note is ever left out on its strike block, so the owed path never runs, and v1.09's fault (the note lost) could not show.
  - F31: at VO-6's turn there is about 93,000 of PERC's limit left (LIMIT_PERC about 111,000, our entry 17,600). That is more than even v1.05's FLOOR (60,000), the expectation v1.06 never fitted. So the expectation rule F31 was written for could come back and the VO-6 would still run.
  - F34, F33 and F36 judge whether samples are ended, and no sample voice is ever left out, the first step towards being ended.
  - F32 judges PERC blocks lost at a machine change, and none is left out at all.
- **Why:** the scenes were set (v1.07 to v1.10) when a ringing ONESHOT voice cost about 20,000 cycles. It costs about 6,800 now (pass 34's overhead table), so six samples reserve 72,000 (LIMIT_PERC about 111,000 here) where they reserved 150,000, capped at 3/4 of LIMIT (about 137,000). The negative controls are those old builds, run once (2026-12-15), with their own old, dearer sample machines. They show that the old code failed the old scene, not that today's scene can still fail.
- **The checks that do bite:** F51's three cases have a liveness condition (`bool(owed)`: a note was owed, or the case "tests nothing", as its 2026-12-23 note says). F56 checks that the loader really ran. Those two are the pattern to follow.
- **On a unit:** nothing is wrong today. The guard's choices in these scenes are simply not exercised by the gate. A later change to the strike, owed, forgive or expectation rules would be checked only by `lateguard`, `reserve`, `guard` (its unit cases) and the new F77 case.

**Suggested (the build session's call):**
1. **A liveness condition in each check**, as F51's: F40, at least one sample note left out on its strike block; F31, the VO-6 left out once at least, or its turn within its old FLOOR of LIMIT_PERC; F33, F34, F36, at least one sample voice-block left out; F32, at least one PERC block left out before the change. A scene that stops biting then fails loudly, as a covered control does.
2. **Make them bite again** with the scenes' own lever: each case takes `extra=CYCLES`, stock's time before our entry, which shortens what our voices have without changing the scene. One `extra` per case, set so the build still passes with the guard deciding. Measured for F40 below: at `extra=40000` it bites and passes.
3. **Controls in the gate where they are cheap**, as `lateguard`'s same-length swaps: F40's owed bit not set (the build's note then lost), F33's forgive.

**Applies to the sibling firmware:** wherever its guard scenes were set when its samples cost more than they do now.

### Run: `scenes` on trial AN (PASS, 9 of 9, 1,155 s; `docs/qa/data/pass34-trial-AN-scenes.log`), against the same DSP as built (pass 32's tree, the same in these scenes, which have no stereo note)

| case | PERC voice-blocks left out, as built | on AN | sample voice-blocks left out (both) |
|---|---|---|---|
| F33: eight loops beside four TRX-CH (4 x 52 blocks) | 3 | **21** | 0 |
| F36: the loader beside eight samples and four TRX-CH (4 x 227) | 3 | **58** | 0 |
| F31, F34, F32, F36 with six, F40 | 0 | 0 | 0 |

Every check passes on AN. But these are mono kits, which F77 does not touch: AN's term (4,000 + 250 a voice: 6,000 with eight samples) comes out of PERC's limit wherever samples sound. With eight mono samples and the loader at work, PERC loses 58 voice-blocks in 908 (6 %) where it lost 3. Trial AO leaves these scenes exactly as built. That weighs for AO, or for AN's terms only where a stereo-format voice rings.

### Measured for F78's suggestion 2: F40's case with stock's time before our entry raised (`extra=`; `docs/qa/data/pass34-scenes-f40-*.log`)

| `extra` (our entry, about) | sample notes left out on their strike block (blocks 25, 49) | they begin | the TRX-BD (track 1) | our end under LIMIT, least |
|---|---|---|---|---|
| 0 (17,600: the gate's case) | none | at once | 64 of 64 blocks, 8 of 8 notes | 28,570 |
| 40,000 (57,600) | tracks 11, 12 | 1 block later (owed) | 60 of 64, **8 of 8** | 17,220 |
| 60,000 (77,600) | tracks 10, 11, 12 | 1 block later (owed) | **0 of 64, 0 of 8** | 13,765 |

- **At `extra=40000` F40's case bites and the build passes it.** Notes are left out on their strike block and each begins one block later, as owed notes should. That is the case F40 was written for, and v1.09's fault (the note lost) would show there. So the gate's F40 case could be `... again=24 extra=40000`, with a liveness condition (some note left out on its strike block).
- **At `extra=60000` the TRX-BD never plays:** F79, next.

### F79. Beside eight ringing mono samples, with our entry about 60,000 cycles longer than the runner's (a unit's: about five sounding stock voices more), a TRX-BD track never plays a note: the samples' floor holds 96,000 for voices that use about 67,600, and the drum's own floor asks 12,000 where 9,200 is left. Our voices end 27,000 under LIMIT on every block (sound, medium: a drum track silent for as long as the samples ring; no frame lost; older than v1.19; measured, with a trial)

**Measured** (`audit_guard_scenes.py`, `steady count=1 after=TRX-BD samples=8 again=24 extra=60000`, 72 blocks, `stab/v120` as built; the table above). From block 2 to 71:
- Our entry 77,614; LIMIT about 183,000; RESERVE 96,000 (eight ringing ONESHOT voices at `SMP_IDLE_FLOOR`, 12,000 each); LIMIT_PERC 86,555 to 88,196.
- The TRX-BD is left out on **every** block. On a strike block it is expected at max(its worst block 6,145 x 1.25, `PERC_IDLE_FLOOR` 12,000) = 12,000, and about 9,000 is left to LIMIT_PERC at its turn. Its cost word eases by a quarter each block (3,072 to 3). It never runs, so nothing it learns could lower that.
- What the eight samples spend: their cost words add to about 62,800 (6,700 to 8,900 each), with the part's entry and wrappers (pass 34's overhead table) about 67,600 of the 96,000 held. Our voices end 26,600 to 28,800 under LIMIT on every block. So the drum (5,300 a block when it runs) had the time, five times over.
- At `extra=40000` it plays every note. So the edge lies between 57,600 and 77,600 of entry, i.e. between about three and five more sounding stock voices (F47: 12,620 each; a parked voice costs nothing since v1.17).

**Why now:** both 12,000 floors were set (v0.91, F3) when a ringing ONESHOT voice cost about 20,000 and a cheap PERC voice was not the binding case. Since the batch reader a ringing ONESHOT costs about 6,800 to 8,900, so `SMP_IDLE_FLOOR` holds 1.35 to 1.76 times its cost, and with eight of them about 28,400 that PERC can never use. And a cheap drum is asked for 12,000 whatever its worst block says. The guard's order ("PERC gives way first") is kept; what is lost is time nobody uses.

**Trial AP** (`docs/qa/data/pass34-f79-trial-AP.patch`: trial AN's two terms, so the sample part's entry and wrappers stay held, and `SMP_IDLE_FLOOR` 8,000; `perc.asm` and `smp.asm` regenerated, since the samples' admission reads the same floor):

| scene | as built | AN | AP |
|---|---|---|---|
| F40 at `extra=60000`: TRX-BD blocks, notes | 0 of 64, 0 of 8 | | **53 of 64, 6 of 8** (missed: block 1, the start-up, and blocks 25 and 49, where all eight samples are struck again and PERC gives way as designed) |
| ... samples left out, ended | 6, none | | 6 (the same: on their strike blocks, owed), none |
| F77's scene, 8 TRX-CY, four looping stereo notes: ended; PERC left out | track 4; 43 | none; 58 | **none; 58** (the same as AN: a stereo voice's share is its cost x 17/16, above 8,000) |
| four mono looping notes beside 8 TRX-CY: RESERVE; PERC left out; our end under LIMIT | 48,000; 27 | 53,000; 41; 26,099 | **38,430..39,070; 22; 11,970** |

- **AP gives PERC more room in a mono kit than as built** (22 voice-blocks left out against 27), where AN alone took room away (41). It keeps F77's fix. And it holds the sample part's measured overhead, which the 12,000 floor only held by accident.
- **AP also lowers the samples' own admission floor** (`guard.around`'s `idle_floor`, the same constant) from 12,000 to 8,000. A ringing mono voice of 6,800 is then admitted with 8,000 left, where it needed 12,000. A ringing stereo voice's admission becomes max(cost - `EX_SLACK`, 8,000), which gives back the slack F77 found the 12,000 floor took away.
- **`scenes` on AP: 9 of 9, and no PERC voice-block left out in any case** (F33 and F36's eight-sample case: 0, against 3 as built and 21 and 58 on AN; no sample left out or ended; `docs/qa/data/pass34-trial-AP-scenes-reserve.log`).
- **The F77 gate case on AP: the build passes, but the control (AN's two terms 0) no longer ends a note** (58 and 43 PERC voice-blocks left out, none ended). AP fixes F77 twice: its terms hold the part's time, and its lower admission floor alone lets the fourth stereo voice in (max(13,200 - `EX_SLACK`, 8,000) = 8,000 against the 10,760 left; it may then end up to `EX_SLACK` past LIMIT, as `EX_SLACK` intends). This is the quiet cover this pass was asked to look for, met live: with AP the case's control must undo both, the terms and the floor (in `perc.asm` and `smp.asm`; 12,000 is also `PERC_IDLE_FLOOR`, so a swap needs its context), which is the tree as built: track 4 ended at block 9, measured above.
- **Not run on AP:** `stress`, `smp`, `stereo` (15 minutes and more each). They are needed before AP is taken, since a lower admission floor lets a sample voice in with less to spare.
- **Left alone:** `PERC_IDLE_FLOOR` (12,000), which covers "a voice coming back from a rest block or a knob moved under a cheap machine" (F3). With AP's room the TRX-BD fits under it.

**On a unit:** a pad or loop on eight sample tracks, a few FM TONE tracks playing, and one drum track: the drum is silent while the samples ring. Not a unit risk: no frame is lost, and nothing is damaged. It may be part of what testers hear as drums dropping out beside samples.

**Applies to the sibling firmware:** where its sample voices are held at a fixed floor set before they became cheap.

### Read: `stab/v120`'s ColdFire changes (`543ad3fa`, `07553fd6`, `86254188`): no stability issue found

- **SAMP's knob as the Digitakt II's** (`fmt.c samp_knob`, `smp_quant`): SAMP's runtime entry is swapped in while a sample machine is the active track and put back otherwise. The save and restore are balanced (`samp_state` bit 1). `smp_quant` turns the counts' steps into rows and holds SAMP to one row a count at 127 and in the FLEX buffers.
- **The list a bank at a time** (`smp_page.c win_place`, `smp_row_turn`, `smp_row_bank`): clamped to the bank's ends, with the buffers after 127. A SAMP word already in a bank that is not live (a sound saved with bank C, say) stays in that bank when turned, where before it was stepped past it. Its rows read `---`: `smp_bank_count` is 0 for a bank that is not live, so no page is read. Harmless.
- **RIGHT and LEFT** in the list go to the buffers and back (`rec.c`): a press only; the key is eaten.
- The gate's new `sampknob` step and its control cover the knob. Not run here.

### Where the findings stand

- **New this pass:** F78 (gate tooling, medium: five guard scenes no longer bite; F40 at `extra=40000` does), F79 (sound, medium: a drum locked out beside eight ringing samples when our entry is long; trial AP).
- **Built for a decision:** F77's trials AN, AO and AP, with gate cases for AN and AO (6 of 6 each). AP needs its own control.
- **Checked:** the F76 gate case, as taken (`lateguard` 8 of 8 on `stab/v120`'s step code).
- **Waiting for a decision:** F77's trial, F78, F79, F73 and F55 (held). Five; the limit is eight.
- **Accepted, in hand:** F69, F67, F61, F57, F53, F49.
- **Deferred:** F38 to January; F44.
- **Long task under way:** the controls census. Next come the ColdFire steps' hand-run controls (see the log).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-34-f77-trials-an-ao-ap-f78-scenes-no-pressure-f79-drum-locked-out-2026-12-26.md`.

## Pass 35, 2026-12-26, 22:47 (trial AP is in `feat/smear` as built, and its assembly regenerates byte for byte; the F77 gate case's control went quiet at 8 TRX-CY because it leaves the stereo voices' own floor at 8,000, not because of SMEAR: with that floor put back it ends track 4 at block 9 on `feat/smear` exactly as `stab/v120` as built does; the moved end mark is in the right place, but SMEAR's stage spends 2,318 cycles a block with no SMEAR voice and 4,468 with one beyond its cost word, and PERC's reserve holds 250 of it, so SMEAR is left out on blocks where PERC stayed within its limit)

Read and run on `feat/smear` `83f0bbff` (`c8c11247` trial AP and SMEAR's reserve, `83f0bbff` the gate cases; merged from `stab/v120` `80d22afe`, `feat/stereo-rec`, `feat/folders`). New since pass 34: the reply `REPLY-dn2mk2-to-stability-auditor-pass-34-2026-12-26` (trial AP taken in `c8c11247`, not accepted until `stress`, `smp`, `scenes`, `stereo` pass on it; the F77 gate case taken with its control undoing AP too, at 12 TRX-CY since at 8 its control ended no note; SMEAR held for in PERC's reserve and our end mark moved to `smear.asm`'s tail; F78 agreed, its fixes with the merge into v1.20; asked: a look at the moved end mark, at SMEAR's reserve, and why the 8-voice control went quiet). No firing message.

### Checked: trial AP as taken (`c8c11247`)

- `src/dnfw/perc/guard.py`: the AP lines (`SMP_IDLE_FLOOR` 8,000; `SMP_ENTRY_RES`, `SMP_WRAP_RES` 4,000 and 250; the per-voice term; the entry term when RESERVE is not 0) are my patch (`docs/qa/data/pass34-f79-trial-AP.patch`) line for line. The rest of the commit is SMEAR's: its reserve (`smear_one`), `around`'s `grow`, the end mark's move.
- `gen_smear_asm.py`, `gen_smp_asm.py`, `gen_perc_asm.py`, `gen_ping_asm.py` and `gen_waverider_sharc.py --assemble` on `83f0bbff`: no byte of `csrc/waverider/sharc/*` or `sharc_code.json` differs from the commit.

### Answered: why the F77 gate case's control ended no note at 8 TRX-CY (it is not SMEAR) -> F80

`scripts/audit_smear_mark.py` (new): the gate case's scene (`_reserve_ring`: four looping stereo ONESHOT notes on tracks 1..4 struck at block 3, N TRX-CY after them struck every 4 blocks, `audit_late_guard.run`'s clock), with the clock read at the sample part's entry, at SMEAR's and at ping's, per block (`docs/qa/data/pass35-mark-*.json`):

| tree, N = 8 | ended (track: block) | PERC voice-blocks left out | block 5: the sample part, our end vs LIMIT |
|---|---|---|---|
| `stab/v120` as built (no AP, no SMEAR) | 4: 9 | 43 | 48,518 (track 4 left out), +10,760 |
| `feat/smear`, the gate case's control | **none** | 43 | 61,286 (all four ran), -4,435 |
| `feat/smear`, the control with the stereo floor back too | **4: 9** | 43 | 48,520 (track 4 left out), +8,332 |
| `feat/smear` as built (AP) | none | 58 | |

and at N = 12: the gate case's control ends track 4 at block 9 (134 left out); with the stereo floor back too, tracks 4, 3 and 2 at blocks 6, 12 and 19 (136); as built none (143).

- **LIMIT and TAIL are the same on both trees block for block** (183,211 and 202,983 at block 5; TAIL is learned at block 1 from block 0's tail, and the move of the end mark leaves it alone in this scene). PERC ends at the same time (124,044 against 123,935). SMEAR's stage, with no SMEAR track, runs 2,318 cycles after the samples on every block, so it cannot change their admission.
- **What differs is the stereo voices' admission.** A ringing stereo-format voice is admitted at max(its cost - `EX_SLACK`, `SMP_IDLE_FLOOR`) and held at max(its cost x 17/16, `SMP_IDLE_FLOOR`) (`perc/program.py` 1216..1228, the stereo figure in `EXPECT`/`EX_KEEP`). That is `perc.asm`'s second load of `SMP_IDLE_FLOOR`, `R8 = 0x1f40;` (line 5073 on `83f0bbff`). The gate case's control puts 12,000 back in `R12 = 0x1f40;` (`perc_limit`'s mono voices) and `R10 = 0x1f40;` (`smp.asm`'s admission) and leaves this one at 8,000. With the four voices stereo, it is the only floor the scene reads: under the control the fourth voice was admitted at 8,000 with 10,760 left, as on AP.

### F80. The F77 gate case's control does not undo trial AP: it leaves the stereo voices' own floor at 8,000, the one floor F77's scene reads. At 8 TRX-CY it ends nothing, and at 12 it ends one note where the tree before AP ends three (gate tooling, low: the build passes either way, but the control under-states the fault and a return of F77 at 8 TRX-CY would pass; `feat/smear` `83f0bbff`; measured)

**Evidence:** the table above. With the stereo floor put back the control is the tree before AP in this scene: track 4 ended at block 9 at 8 TRX-CY, as `stab/v120` as built (pass 34's measurement, `docs/qa/data/pass34-ring-v120-perc8.json`).

**Suggested fix** (`docs/qa/data/pass35-f80-gate-case.patch`, on `83f0bbff`'s `scripts/sharc_waverider_m5.py`): `floors` becomes a list of (object, from, to) with the third load, `("perc", "R8 = 0x1f40;", "R8 = 0x2ee0;")`, each asserted once in its object (it is: `R8 = 0x1f40;` occurs once in `perc.asm`); and the case back to F77's own 8 TRX-CY (12 also bites, harder). My pass-34 wording ("restore the floor in perc.asm and smp.asm") did not say that `perc.asm` loads it twice, with two registers.

**Applies to the sibling firmware:** to any control that undoes a constant by its instruction: every load of the constant, in every register, is a site.

### Read: the moved end mark (`c8c11247`), the build session's first ask

- **Its place is right.** `smear.asm` has one way out, `JUMP 0x170280` (ping's `wr_ping`), and `R8 = EMUCLK; DM(0x2de028) = R8;` (`OURS_END`) is the two instructions before it; `smp.asm`'s one way out is `JUMP 0xbdd000` (SMEAR's entry) and it no longer writes `OURS_END`; `perc.asm` goes only to `smp.asm`. So every block writes the mark once, after the last of our voices. The unit test added in `c8c11247` holds both (the mark in `smear.asm` before its jump, none in `smp.asm`).
- **What it changes:** SMEAR's whole stage is now our voices' time, where before it was in TAIL (the stock's tail after our mark, learned at its peak). On a unit, TAIL then shrinks by the stage's time and LIMIT grows by as much. That is right for SMEAR's voices, which PERC's reserve now holds. It is not right for the stage's own time, which nothing holds: see F81.

### Measured: what SMEAR's stage spends beyond its voices' cost words (`scripts/audit_smear_overhead.py`, new: `audit_guard_scenes.py`'s cases with the clock read at `dsp.SMEAR_SW` and `dsp.PING_SW`; `docs/qa/data/pass35-smear-overhead.log`)

| scene (from block 2) | the stage | its voices' cost words | the stage's own time |
|---|---|---|---|
| 4 TRX-CY, 4 ringing samples, no SMEAR track | 2,318 | 0 | **2,318** every block |
| 4 TRX-CY, 4 samples, one SMEAR track (dense grains) | 22,894 .. 61,650 | 18,426 .. 57,181 | **4,468** every block |
| 4 TRX-CY, four SMEAR tracks (one sounding: see F82) | 27,964 .. 66,875 | 18,438 .. 57,349 | **9,526** every block |

- The stage's own time is its glue over the sixteen tracks (a SMEAR-type track's knobs, pitch and mailbox: about 1,700 even with no note), its one-voice rule (sixteen by sixteen when mailboxes are on) and its track loop, and a sounding voice's copies to its track buffer and playhead. Most of it comes before the voice's own `around` (the glue and the rule), so before its admission.
- PERC's reserve holds a sounding SMEAR voice at max(last cost x 1.25, 32,000 struck or 12,000 ringing) + `SMP_WRAP_RES` (250), and the samples' entry (`SMP_ENTRY_RES`, 4,000, which the sample part's own entry, 3,670, uses up). So about 4,200 of a one-voice stage is not held, and 2,318 with no SMEAR voice is never held.
- **The sample part's entry runs every block too** (3,670 with no sample voice, measured above), and is held only when RESERVE is not 0. So in a kit of PERC alone, 3,670 + 2,318 = 5,988 run after PERC with nothing held for them: 14 TRX-CY and no other voice end 926 to 14,197 past LIMIT on their busiest blocks (`docs/qa/data/pass35-perc-only.log`; PERC's own overrun plus these 5,988). Before `c8c11247`, 2,318 of it was in TAIL.

### F81. SMEAR is left out on blocks where PERC kept to its limit: PERC's reserve holds a sounding SMEAR voice at its admission figure + 250, but the stage spends about 4,470 of its own (2,318 with no SMEAR voice at all), mostly before that admission. Beside 14 TRX-CY a dense SMEAR loop is left out on 6 of 19 blocks (a block of silence each), 2 of them with PERC inside its limit, and our voices end up to 21,574 past LIMIT (sound, medium: crackle in a SMEAR texture in a crowded kit; no unit risk: no frame lost; new on `feat/smear` `c8c11247`, not released; measured, with two trials)

**Measured** (`audit_smear_overhead.py --cases "steady count=14 after=TRX-CY samples=0 smear=1" --blocks 20`: 14 TRX-CY struck every 8 blocks, one SMEAR track at BLND, DENS and OVLP 127 struck at block 1; `docs/qa/data/pass35-perc14-smear1*.json`). Per block: where PERC ended against LIMIT_PERC, the time left to LIMIT at the stage's entry, and whether SMEAR ran (its cost word eased by a quarter when it is left out):

| | SMEAR left out (blocks) | of them, PERC inside its limit | our end, worst past LIMIT |
|---|---|---|---|
| `83f0bbff` as built | **4, 9, 11, 12, 13, 17** (6 of 19) | **12** (PERC 45 under), **17** (1,486 under) | 21,574 (block 14) |
| trial AQ (the stage's own time held) | 4, 9, 11, 14, 18 (5) | none | 2,809 |
| trial AR (AQ, and let in at its last cost + 1/16) | **none** | | 2,137 |

- **As built, block 12:** SMEAR's last cost word, eased once, 29,166; RESERVE 40,707 = 29,166 x 1.25 + 250 + 4,000. PERC ended 45 cycles inside LIMIT_PERC; the sample part's entry took 3,670 of the 4,000; at the stage's entry 37,082 were left to LIMIT, and its own time before the voice's turn took about 2,400 of them, so the voice, expected at 36,457, was left out with nothing past any limit. That is F77's pattern, met in SMEAR.
- **Blocks 4, 9, 11, 14, 18 under AQ:** PERC ended 2,075 to 8,792 past LIMIT_PERC (TRX-CY voices let in at their last cost x 1.5 that ran longer, most on the blocks after a left-out one). SMEAR is let in at exactly what it is held at, so any PERC overrun leaves it out. The ringing stereo samples have that cover (`EX_SLACK`: let in 8,000 under what they are held at, "so that a PERC voice that costs more than it was let in at does not shut it out"); SMEAR has none.
- **A left-out SMEAR block is silence** (`_zero_out`: its OUT and the track's buffer), in a texture that loops until the next note. Six such blocks in 19 is a crackle. And after a run of them its cost word has eased, so the block it comes back is let in low and runs long: block 14 as built ended 21,574 past LIMIT (its word 16,400, its block 41,703).
- The gate's crowd case (`_smear_crowd`, 4 TRX-CY and 4 samples) does not fill PERC's limit, so it sees none of this (0 blocks left out, also measured here).

**Trial AQ** (`docs/qa/data/pass35-f81-trial-AQ.patch`, the source and the `.asm` lines; regenerate the rest with `gen_perc_asm.py` and `gen_waverider_sharc.py --assemble`, as for AP; 0 bytes: `SMR_WRAP_RES` 4,800 in `smear_one`'s hold, in place of `SMP_WRAP_RES` 250; `perc.asm` one constant). It holds the stage's own time, measured 4,468 with one voice. **Trial AR** (`docs/qa/data/pass35-f81-trial-AR.patch`, AQ and 0 bytes more: `around(..., grow=SMR_GROW)` with `SMR_GROW` 4, so a SMEAR voice is let in at its last cost x 1.0625, at least its floor, while PERC's reserve still holds it at x 1.25 + 4,800). A PERC voice that runs past its limit then uses the 3/16 first, as the stereo samples' `EX_SLACK` does. Its risk is bounded the same way: a voice that grows more than 1/16 in a block (measured up to +28 %, 21,211 to 27,229, while dense grains build up after a strike) runs inside what PERC left it when PERC kept to its limit, and past LIMIT by what PERC overran when it did not (2,137 at most in this scene).

**Not covered by either:** with no SMEAR and no sample voice sounding, the 5,988 after PERC (above). Holding them always (RESERVE starts at the sample part's entry + the stage's, about 6,500, whatever sounds) would take 6,500 from a PERC-only kit's limit, time that is spent anyway. The build session's call; no trial.

**Gate:** with AQ, `R12 = 0xfa; R13 = R13 + R12;` occurs once in `perc.asm`, not twice, so step `reserve`'s F77 control (which asserts two) must count one (SMEAR's term is now `0x12c0`; F77's scene has no SMEAR). A case for F81: 14 TRX-CY and one dense SMEAR loop, at most one block left out in 19 (the strike block's), with the control as built (6).

**Applies to the sibling firmware:** where its SMEAR stage spends time of its own before its guarded voice, and where its SMEAR voice is let in at exactly what PERC was told to leave it.

### F82. `audit_guard_scenes.py`'s `smear=N` puts every SMEAR voice on one track, so for N of 2 or more the one-voice rule keeps only the last and the tool measures one sounding SMEAR voice (gate tooling, nit: the gate's crowd case uses `smear=1` and is not touched; any figure for several SMEAR tracks from the tool is one voice's; `feat/smear` `83f0bbff`; measured)

**Evidence:** `smear=4` (tracks 13..16, struck on block 1): `TRK_ROUTE` read at SMEAR's entry is 0 for voices 12..15 on every block, and from block 2 only track 16's latched word is not 0 (`docs/qa/data/pass35-smear-route.log`; tracks 13..15 "sounding: False" in the tool's own summary). The tool writes the map once after the frame's unpack (`keep_smp`, `ROUTE`), and the block's run writes it again before SMEAR reads it. `step_smear` writes it at `m3.DISPATCH`, which holds (its "two voices on two tracks both sound" control).

**Suggested fix:** write the map from a hook at `m3.DISPATCH` (or `dsp.SMEAR_SW`), as `step_smear` does, and say in the summary how many SMEAR voices sounded.

### F83. URGENT. Since `634dbe2d` the recorder stages every block's source at `0x2e0500`, which is where the shared tail's code is (`ping.asm`, 182 bytes at `PING_CODE_DM`, entered by `JUMP 0x170280` at the end of every block). On a unit the DSP would run the staged audio as instructions in the very first block: a DSP crash at power-on. The runner executes ping from its own decoded copy, so every SHARC step passes (UNIT RISK: a crash, and garbage run as code on the audio processor; `feat/stereo-rec` from `634dbe2d`, `feat/smear`, `feat/smear-ui` with VERSION 1.20-t1; no published build: v1.19-t1 and `main`, `stab/v120`, `feat/folders` stage at `0x2DF800`; measured in the runner, read in the source)

**Evidence:**
- `src/dnfw/sampler/machines.py`: `REC_STAGE = 0x2E0500` ("64 floats of the block being recorded"); `src/dnfw/waverider/dsp.py`: `SMP_STAGE_DM = 0x2E0500` and, twenty lines on, `PING_CODE_DM, PING_CODE_SPAN = 0x2E0500, 0x1800` with `PING_SW = PING_CODE_DM // 2` (`0x170280`). `spans()` loads `ping.asm` at `PING_CODE_DM`; `smear.asm` ends in `JUMP 0x170280`. The staging block had a span of its own until `634dbe2d`, whose overlap rule would have refused this; the commit replaced it with a comment ("lies in the last span's zeros"), and the new assert checks only the voice order's words after it (`SMP_STAGE_DM + 0x100 <= 0x2E0600`). The last span's zeros start after ping's 182 bytes, not at `0x2e0500`.
- **The staging is every block, not only while recording:** `recorder()` stages "the source's block, mono, staged as floats; and its peak (for the meter)" unconditionally (`program.py` about line 3006; `smp.asm` `R12 = 0x2e0500; I4 = R12;` then the frame loop's stores). 32 floats (128 bytes) mono, 64 (256 bytes) for a CHAN STEREO take, so at least ping's first 128 bytes are replaced every block, before the same block's jump into it. With silence on the source they become zeros (NOPs), so the register restores at ping's start are gone either way.
- **Measured** (`scripts/audit_stage_code.py`, new: the gate's step `strec` with the words at `PING_CODE_DM` read at each block's sample-machine entry and at ping's entry; `docs/qa/data/pass35-stage-over-ping-strec.log`): at ping's entry, ping's 46 words differ from the built object at 265 of 274 looks, from the first block on (`+0x4: 0x3e813ffc`, built `0x1001de00`: a staged sample), and **step `strec` PASSes 5 of 5** with the code gone, so the runner does not fetch ping from DSP memory. Every SHARC part and the coupled ColdFire + DSP steps share that blind spot.
- **The only such collision:** every hexadecimal immediate in `perc.asm`, `smp.asm`, `smear.asm`, `ping.asm`, `fxrest.asm` and `block_count.asm` checked against the L1 code objects (`ping`, `idle_load`, `block_count`, `entry_mark`, `page_slip`) finds these three loads of `0x2e0500` in `smp.asm` and nothing else; on `stab/v120` none. The same for the L2 code objects (`perc`, `smp`, `smear`, `plate`, `park`, `fxrest`, the R pass with `pvmix` and `click`, each to the end of its own code, not of its span): no data address of ours falls in one, and `l2_spans()` has no two spans that overlap.
- What the gate could still catch: `memmap`'s footprint check. `docs/memmap-footprint.json` has no span of any object over `0x2e0500..0x2e0600`, so the merge should report `smp` writing new memory there. That report will read like the move `634dbe2d` meant to make; it must not be recorded as reviewed.

**Suggested fix:**
1. A place of its own for the 256-byte staging block, as a span in `spans()` again (its rule refuses a payload that runs into the next span), clear of every code object and of the spans' NOP padding. I name no address: it must be checked against `stab/guardw`'s units and the newest `stab/*` branches, as the rule for free DSP words says.
2. A static check in `dsp.py`, run by the unit tests: every data word the build writes (at least `SMP_STAGE_DM .. + 0x100`, `ORD_DM .. + 0xd0`, `REC_GAIN_DM`'s words) lies outside `[load, load + len(object) + 64)` of every code object (`ping`, `perc`, `smp`, `smear`, the stubs).
3. A runner check for every SHARC part: at ping's entry, and at the end of each block, the code objects in DSP memory equal the built objects, word for word (what `audit_stage_code.py` does for one step). It would have failed on the first block here, and it is cheap.
4. Until 1 is in: no build from `feat/stereo-rec`, `feat/smear` or `feat/smear-ui` goes to a unit, whatever the gate says.

**Applies to the sibling firmware:** where it shares code addresses this way (a span's code with data words placed "in its zeros"), check every data word against the code's own length, not the span's.

### Run: the gate steps on the patches and trials (`feat/smear` `83f0bbff`)

- **Step `reserve` with the F80 gate case** (`docs/qa/data/pass35-f80-gate-case.patch`; `docs/qa/data/pass35-reserve-step-f80.log`): **PASS, 7 of 7, 97 s.** Build: none ended, 58 PERC voice-blocks left out, no frame lost; control (AP's two terms 0, the floor 12,000 in all three loads): track 4 ended at block 9.
- **Step `smear` on trial AR** (`docs/qa/data/pass35-trial-AR-smear-step.log`): **PASS, 11 of 11, 486 s.** Every bit-exact case as before; the crowd case 0 blocks left out (our end 21,529 under LIMIT); its control (`smear_unheld`) 5 left out, so it still bites under AR's admission.
- All three patches (`pass35-f80-gate-case`, `pass35-f81-trial-AQ`, `-AR`) apply to `83f0bbff` and to `feat/smear-ui` `58036590` (`git apply --check`).
- Not run on AQ or AR: `reserve` (its F77 control must first count the wrappers' term once, see F81's "Gate"), `scenes` (no SMEAR in its cases; AQ and AR change only SMEAR's own constants).

### Read: `feat/smear-ui`'s DSP-side changes since `83f0bbff` (VERSION 1.20-t1)

- SMEAR's knob records on page 2 and its defaults moved to `params.py`: no stability issue.
- `guardrail.py` weighs SMEAR at 28,873 ("PLAY at its dearest"), where its densest grains cost 63,900 and VO-6 is weighed at its worst (41,000). This matters only where the guardrail still refuses machines; noted for F81, not a finding.
- `REC_STAGE` is still `0x2E0500` there: F83 applies.

### Where the findings stand

- **New this pass:** F80 (gate tooling, low: the F77 control leaves the stereo floor at 8,000), F81 (sound, medium: SMEAR left out with PERC inside its limit; trials AQ, AR), F82 (gate tooling, nit: the scene tool's routing), **F83 (URGENT, UNIT RISK: the recorder's staging block on the shared tail's code; a DSP crash in the first block on any build from `634dbe2d`; the runner cannot see it; the owner told)**.
- **Checked:** trial AP as taken (`c8c11247`); the moved end mark's place.
- **Waiting for a decision:** F83, F80, F81, F82, F73, F55 (held). Six; the limit is eight.
- **Taken, being run by the build session:** F77, F79 (trial AP). **Agreed:** F78 (with the v1.20 merge).
- **Accepted, in hand:** F69, F67, F61, F57, F53, F49. **Deferred:** F38 to January; F44.
- **Handoffs:** `claude/HANDOFF-auditor-to-dn2mk2-URGENT-pass-35-f83-recorder-staging-on-shared-tail-code-2026-12-26.md` and `claude/HANDOFF-auditor-to-dn2mk2-pass-35-f80-control-f81-smear-left-out-f82-2026-12-26.md`.

### Long task: the controls census, the ColdFire steps (continued from pass 34)

On v1.19-t1's tree (`stab/v119` `f1c8c6e9`): 71 `later` steps; 22 of them mention a control in their gate code (`docs/qa/data/pass35-coldfire-steps-controls.txt`, a sort, not a verdict).

**Read this pass, at the level of what each step's judge asks (49 without a control in the gate):**
- **Positive checks that fail when their feature breaks**, each a named sequence of states, values or screens, several with a counter against an empty fact set: `unused`, `keepsamp`, `voices1`, `meter`, `recorder`, `recflow`, `alloc`, `samplist`, `multisel`, `drive`, `autopv`, `drivenav`, `question`, `dialogs` and `popup` (each with a contrast check, so equal-to-stock cannot pass with nothing drawn; `popup` records v0.79 failing it), `readout`, `flexpool`, `hooks`, `colsw`, `slice`, `pools` (16 facts or more), `erase` (35 checks or more), `tunerec`, `performrec`, `slicefine`, `perform`, `guardrail`, `link16-dead`, `machines`, `bootpoison`, `aniz`, `depack`, `slices-fold`, `engine`.
- **One weak spot:** `keepsamp`'s "SAMP kept" passes as long as SAMP still reads 5 after MACHINE SEL. It shows our fix only if stock's commit still resets SAMP to OFF, and nothing in the step shows that it does (no stock-build run). Nit; not a finding.
- **Steps that pass on their script's own last line, with no break mode in the script:** `slides` (runs the build and stock 1.11 side by side), `jump` (`--stock` traces must match with the setting off; `ref` is its control), `flexcore` (values set before SAVE, LOAD into a 0xFF-filled table, saved again byte for byte) and `thres` (THRES 110 holds the take back) carry their own contrast. **Next:** `fuzz`, `kbrec`, `cfframe`, `flexplay`, `flexrestart`, `flexlag0`, `fineswap`: does each script's judge fail when its feature is taken out? A break mode is cheap where it does not.

**The hand-run controls on v1.19-t1's published build** (`f23304ee`; `ship_gate`'s `EMU_ENV`; one at a time, each stopped 20 s after its first FAIL; `docs/qa/data/pass35-control-*-v119t1.log`). Each still fails where its docstring says, so none has been quietly covered:

| control | documented | v1.19-t1 | time |
|---|---|---|---|
| `flex --break nosamp` | fails at 6, silence | **FAIL 6**: peak 0.0000 over 60 blocks | 1,001 s |
| `flex --break wrongbuf` | fails at 6, silence | **FAIL 6**: peak 0.0000 over 60 blocks | 1,041 s |
| `flex --break noclear` | fails at 9b | **FAIL 9b**: YES did not empty it (bytes 17,776, SAMP 129) | 1,140 s |
| `mute --break nomute` | fails at 1 (and 3) | **FAIL 1**: MUTE stays OFF (`bn_mute` 0) | 120 s |
| `mute --break notake` | fails at 1d | **FAIL 1d**: `ms_playing_mask` 0 | 1,211 s |
| `mute --break noplay`, `flex --pool --break poolsamp` | 1d; P1 | not run this pass (time) | |

With pass 34's two (`flex notrig` at 1b, `fineknob offby1`), 7 of the 9 hand-run ColdFire controls the gate never runs are confirmed to still bite on v1.19-t1.

## Pass 36, 2026-12-27, 16:47 (F83's fix checked on `feat/smear-ui` `2603c11f`: the recorder's staging block is at `0x2e6900`, no address constant in any of our objects lands on our code, every L1 code object and its padding reads back as built through step `strec`, and every DSP object regenerates byte for byte; F80, F81 (trial AR with AQ) and F82 are in as patched; SMEAR's sample-machine lists and the loading order read; in progress: a write over any executed instruction, stock's too, and the coupled steps under the same check)

Read and run on `feat/smear-ui` `2603c11f` (VERSION 1.20-t1; the build being gated is `9685453e`'s, sha `9e480138...`, whose DSP code is `29372929`'s). New since pass 35: the reply `REPLY-dn2mk2-to-stability-auditor-pass-35-2026-12-27` (F83 confirmed and fixed; F80, F81 as trial AR, F82 taken; the coupled steps not under the new check, said so), `29372929` (F83, F80, F81, F82), `325cf028` (the memmap's review for 1.20-t1), `9685453e` (SMEAR in every list of the sample machines; the loading order asked again before each slot), `4384a842`..`e1a8f098` (the stereo record-and-play script, not a gate step), `2603c11f` (the FLEX restart check waits for the buffer's plan). No firing message (the 16:47 schedule).

### Checked: F83's fix (`29372929`)

- **Static:** every hexadecimal constant in `csrc/waverider/sharc/*.asm` that falls in L1 (`0x2c0000..0x300000`) or L2 (`0x20000000..0x20200000`), outside a JUMP or CALL: 5,215 read, **none** on one of our 14 code objects or their padding (`sharc_memmap.code_bytes()`). The three loads of the staging block in `smp.asm` are `0x2e6900`; `0x2e05xx` appears in no object.
- **The layout:** `dsp.data_areas()` sorted, 24 areas, none touching another (as the new unit test holds): the P-I scratch `0x2e6400..0x2e6900`, the staging block `0x2e6900..0x2e6a00`, the plate's words `0x2e6c00..0x2e6cc0` (`plate.asm`'s only base, `0x2e6a50`, is used with offsets 113..151 words: `0x2e6c14..0x2e6cac`, inside them).
- **The P-I scratch cut to 320 words:** only `pi_bd`, `pi_rc` and `pi_sd` address it (`L.pi`); `pi_rc` reaches `NZ + 34 - XB` = 290 words (the noise words Y:$00..$21 after X:$00..$FF), as the commit says; the other seven P-I machines do not use it.
- **Run:** `scripts/audit_stage_code.py` (pass 35's, widened: every L1 code object of ours, `dsp.CODE_L1`, and its 64 bytes of padding read back at the sample machines' entry and at ping's, every call) through step `strec` on `2603c11f`: **PASS (190 s); read back 1,370 times, changed 0 times** (`docs/qa/data/pass36-stage-code-strec.log`). On `feat/smear` `83f0bbff` (pass 35) ping's code had changed at 265 of 274.
- **Regenerated:** `gen_smear_asm.py`, `gen_smp_asm.py`, `gen_perc_asm.py`, `gen_ping_asm.py`, `gen_waverider_sharc.py --assemble` on `2603c11f`: no byte of `csrc/waverider/sharc/*` or `sharc_code.json` differs.
- **F80, F81, F82 as taken:** `perc.asm`'s `R12 = 0x12c0` (SMR_WRAP_RES 4,800, trial AQ), `smear.asm`'s `LSHIFT R9 BY -4` (SMR_GROW 4, trial AR), the F77 control's three floor loads and the wrappers' term counted once, the scene tool's map written at the dispatch: each is my patch (`docs/qa/data/pass35-*.patch`) line for line.
- **One gap in the new rule, a nit:** `sharc_memmap.code_bytes()` gives an object its 64 bytes of padding only when it is longer than 32 bytes (a jump put on a stock site has stock's code after it). `entry_mark.asm` is 28 bytes and is a real L1 object with 64 bytes of NOPs after it (`spans()`, `data_areas()`), so a write into `0x2ded1c..0x2ded5c` would not fail a part. Nothing writes there today (the static scan and the read-back above). Fix: give the padding by name (`dsp.CODE_L1` and the L2 objects that `spans()` pads), not by size. Folded into F84.

### New: F85 (DSP hardening, low; its consequence would be a crash like F83's): the fast link writes a packet whose offset has bit 31 set, anywhere

`dnfw.sampler.program.tdm_rx` (the ColdFire's packet in slots 8..15, every block) writes a packet that checks out (all 256 units tagged, MAGIC, the 16-bit sum, count <= 124) when its words lie "in the pool": its end at or below the command block, or its offset at or above the command block's end with its end at or below `POOL_WORDS`, or exactly the command block. The three tests are signed (`COMP`, `s32`) and the offset is never compared with 0. An offset with bit 31 set has a negative end, passes the first test, and `pool + 4 x offset` wraps the 32-bit address: offset `0x9f0b8140` gives `0x84000000 + 0x7c2e0500 = 0x002e0500`, ping.asm's code, which every block runs. An offset just under 2^31 (say `0x7ffffff0`) wraps its end and lands below the pool.

- **Measured** (`scripts/audit_link_offset.py`, new: the runner's step `tdm` replaced by a scene with the same frames and hooks; block 2 carries 124 words `0xa5a5a5a5` at offset `0x9f0b8140`, block 4 an ordinary packet; `docs/qa/data/pass36-f85-link-offset.log`): on `2603c11f` the DSP counts both packets good and **all 46 words of ping's code hold the packet's data afterwards**; the ordinary one is written where it should be. The runner played on (it runs its own copy of the code); a unit would run `0xa5a5a5a5` as instructions from the next block on. With trial AS: ping untouched, the ordinary packet written, one packet counted good.
- **No path to it today.** Every offset the ColdFire sends is its own and bounded: a slot's range by `slot_range` (`lo < ram_top`, `bytes <= ram_top - lo`, `ram_top <= POOL_BYTES`), the commands at `CMD_OFFSET / 4`, the blank packets at `2 + at`; the high unit of an offset is at most `0x0640`. A packet corrupted on the wire must keep all 256 tags and the 16-bit sum. So this is hardening, not a fault anyone can hit: but the one place that decides where 124 words a block land should not depend on the other processor never being wrong, and what it would hit is code (F83's lesson: a unit runs it, the runner does not).
- **Trial AS** (`docs/qa/data/pass36-f85-trial-AS.patch`, 2 instructions: the offset's bits 27..31 must be 0, `POOL_WORDS` = `0x6400000` < 2^27; everything else as it was, inside that test): `smp.asm` regenerated (7,032 to 7,033 instructions as resolved), `gen_waverider_sharc.py --assemble` fits. **Run on it:** the scene above; steps `tdm`, `link`, `strec` (below).
- **A gate case** (`docs/qa/data/pass36-f85-gate-case.patch`, step `tdm`: block 7's packet at offset `0x9f0b8140`, never written, and ping's words read back as built; `docs/qa/data/pass36-f85-gate-case-tdm.log`): **on trial AS, PASS 7 of 7 (123 s). Its control, the tree as built: FAIL** at the new check, and also at "every sample track bit-exact to the model": the 124 words run on past ping over the voice order's words (`0x2e0600..0x2e06d0`), so even the runner hears it.
- **Other words the ColdFire sends that the DSP uses as addresses, read:** SEND and VERIFY clamp their end to `POOL_WORDS` with a signed MIN and do not check their start (reads only, a bad start reads elsewhere and sums or sends it back; no write); the recorder bounds its own: the place masked to 16 bits and capped to the recordings' area, the frames to the room left there (`recorder`, `start`). Not findings.
- **Applies to the sibling firmware** if its link receive is this generator's (`tdm_rx`) or was ported from it: the same two instructions.
- **Run on trial AS: the gate's steps that drive the link** (`docs/qa/data/pass36-f85-trial-AS-steps.log`): `link` 4 of 4 (a packet every block, tracks 1..15 bit-identical to the run without and to stock's), `strec` 5 of 5, `tdm` 6 of 6 (10 good packets in both justifications written, the bad check's and the one over the command block not; VERIFY, SEND, the guard window): **PASS, 350 s.**

### Read: the other commits since pass 35

- **`9685453e`, SMEAR in every list of the sample machines (`banks.h smp_type_samples`):** the five lists (`load_order`, `snap_slots`, `smp_lfo_fix`, `smp_mod_apply`'s second pass, `smp_fb_unused_scan`) and `rec.c`'s `SAMP_MACHINE` now call it; `SMEAR_TYPE` comes from `cpage.py`'s defines (32). No other `8..13` test left in `csrc` but `slides/slide.c`'s (the documented limit: SLIDE does not move SMEAR's own controls). `order_live` (from the sibling's): one pass over the slots still to come, the wanted ones rotated to the front, so the order stays a permutation; at most 16 wanted, so at most 16 x 512 moves of a `u16` and a 512-entry scan per slot, in the loader's poll, not the audio interrupt; its 64-byte bitmap on the stack; `smp_l_order[SMP_ALL]` is the gate's switch and is 0 in the image (`.data`, no initializer). No stability issue.
- **`2603c11f`, the FLEX restart check waits for the plan (R0):** right. `rt_poll` plans a buffer's room at most every 150 frames (100 ms) unless `rt_dirty`; making a track FLEX, setting R.LEN or CHAN does not set it, so a recorder trig within 100 ms of those is refused NO ROOM (why 3) and the take starts at the next one. That is the firmware's behaviour on every build since v0.49 and a refusal, never a wrong take; a person would have to press PLAY within a tenth of a second of the change. Not a finding; noted for the FLEX plan (`rt_dirty = 1` where a track becomes FLEX would remove it).
- **`325cf028`, the memmap review:** the shared lists name SMEAR where it reads or writes the sample machines' words; one entry has SMEAR write into the sample voices' state (its own track's read point, and its 'on' cleared at the fade's end). A track turned from ONESHOT to SMEAR keeps ONESHOT's words there until SMEAR's fade ends; the sample machines skip type 32, and a new ONESHOT note sets them afresh. No issue.
- **`4384a842`..`e1a8f098`** (`emu_coupled_recplay`, not a gate step): test-side only.

### Long task: the controls census, the ColdFire steps (continued)

- **The seven scripts whose judge is their own last line**, read: `kbrec` (KEYBOARD's word over ten states, `[0, 1, 0, 1, 1, 0, 1, 0, 0, 0]`: stock's own "off on RECORD" and ours "on again" in one list, so a build without the mod fails at the fourth), `fineswap` (positive checks: the fine words present while ONESHOT, a STRT that is not a whole number; and WAV1 whole steps on WaveTone: contrast), `cfframe` (the TYPE word must name the kit's machine; its first fact measured failing before `emacfix`, 92 of 94 products), `flexplay`, `flexrestart` (R1 measured failing on `e6fe5579` and on v0.49..v0.86: build controls, not run), `flexlag0` (link 4 measured failing on v0.75; its `--silence-take` control mode is not in the gate), `fuzz` (detectors: an exception, a new fault in our code, a hung last probe, a stack free, the ISR lost or overrunning; only the stack free has a recorded failing build, v0.26..v0.37). **All bite on what they claim, by their own checks or a past build;** the fuzz's other detectors have no recorded control (nit: a planted fault in one UI path, run once by hand, would show the hang and fault detectors work).
- **The 22 steps whose gate code says "control"**, read: a negative control run in the gate and matched to its own failure line: `recclear` (`FAIL  3 `), `fastpaths` (the named test), `sampknob` (`FAIL 3.`), `smearpage` (`FAIL 1.`), `mirror` (stock's must pass and the negative must fail, both directions), `heaptrap` (the step is the control), `link16` (`saverace0`, `dropload0` scenes), `banks` (a wrong header word, an old recording), `stockname` (the no-main-view scenario), the preflight's `overbridge` (rooted at a patched site). Negative-control facts inside the same run (stock's behaviour with the feature off): `kbhold`, `midiarp`, `inkey`/`tune`. "Control" meaning a knob, the checks positive: `functurn`, `mnmdefaults`, `rectext`, `mnmpages`, `performwalk`, `playdet`. A control named only as a past build's measurement, never run: `flexlag` (v0.75), `stfmt` (a build without stereo), `stroute` (v0.54-t1). **No control in the gate fails on "anything went wrong" instead of its own failure.**
- **The hand-run controls on v1.19-t1's published build** (`ship_gate`'s `EMU_ENV`; one at a time, each stopped 20 s after its first FAIL; `docs/qa/data/pass36-control-*-v119t1.log`):

| control | documented | v1.19-t1 | time |
|---|---|---|---|
| `mute --break noplay` | fails at 1d | **FAIL 1d**: `ms_playing_mask` 0 | 1,621 s |
| `flex --pool --break poolsamp` | fails at P1 | **FAIL P1**: SAMP words `0x100`, `0x7f00`, want `0x8100` (then P3) | 1,296 s |
| `flex --pool --break nohold` | fails at M2 | not run this pass (time) | |

With passes 34 and 35, **9 of the 10 hand-run ColdFire controls the gate never runs are confirmed to still bite on v1.19-t1**; `nohold` is the one left. (`stalekit`, new in v1.20, was measured by the build session on 1.20-t1: link 5.) A note on `poolsamp`: P2 ("the DSP renders it") passes on the control with peak 0.14, so P2 alone would not tell an empty slot from the take; P1 and P3 do.

### New: F84 (gate tooling, medium): the write-over-code rule sees only our objects, judges their padding by size, and the coupled steps run without it

`29372929` made every SHARC part fail on a write over our code (`sharc_memmap.py`, rc 7): the right rule, and its control bites (7,084 writes in step `strec` on the old layout). Three gaps:

1. **Stock's code is not in it.** `code_bytes()` lists our 14 objects. A store of ours that lands on stock's code (an address computed wrong, a stale pointer, F85's wrapped offset: `0x9f0e1389` lands on sw `0x1c2712`, stock's per-block routine, byte `0x384e24`) changes nothing the runner runs and is not a write over *our* code, so no part fails; the memory map's review might list it as a footprint of ours in stock's space, or might not.
2. **The padding by size.** An object gets its 64 bytes of NOPs only when it is longer than 32 bytes, for a jump put on a stock site. No such jump is in `our_objects()` (the `*_jump` patches have no `load_sw`): the rule leaves out the padding of two real objects, `entry_mark` (28 bytes, L1 `0x2ded1c..0x2ded5c`) and `click` (12 bytes, L2). Nothing writes there today.
3. **The coupled steps** (`emu_coupled*.py`: `flex`, `flexplay`, `flexrestart`, `flexlag`, `flexlag0`, `mute`, `thres`, `stroute`, and the stereo record-and-play script) run the same runner with no write check at all, and they are where the DSP's stores take their places and lengths from the ColdFire's own packets and commands. The reply says so ("Not covered").

**Measured:**
- `scripts/audit_exec_writes.py` (new): every instruction the run executed, stock's and ours, by its first parcel (`2 x sw` in L1, `0x20000000 + 2 x (sw - 0xb80000)` in L2), against every L1 and L2 write an instruction made. On `2603c11f`, steps `strec`, `smp`, `smear`, `plate`: **23,540 instructions executed, 34,492 parcels written, none on an executed instruction** (1,366 s; `docs/qa/data/pass36-exec-writes-strec-smp-smear-plate.log`). Clean: the layout holds for stock's code too, as far as these four parts reach.
- `scripts/audit_coupled_codewrite.py` (new): a coupled script run unchanged with both rules on the DSP's writes (ours by object and padding; any executed instruction). **`emu_coupled_flex.py` on v1.19-t1's published build (`f23304ee`; `ship_gate`'s `EMU_ENV`): PASS, every link; 20,354,366 DSP writes by instructions checked against 15,980 executed instructions: none over our code, none over an executed one** (2,047 s; `docs/qa/data/pass36-f84-coupled-flex-v119t1.log`). Its control (`--plant 0x2e0500`: every write by our code also counted at ping's first word): `CODEWRITE PLANTED HIT` after 18,477 writes, 40 s in (`...-plant-v119t1.log`). So the check sees the coupled steps' DSP stores, and the published build is clean in that path. (1.20-t1's build is not published yet, so the coupled check was not run on it here: the audit builds nothing.)
- **Its control** (`--plant 0x2e0500`: every write by our code also counted at ping's first word), step `tdm`: `EXEC-WRITES HIT`, the one planted parcel (`docs/qa/data/pass36-exec-writes-plant-control.log`). (A first run of the control reported clean: the tool asked `owner()` for "ours", which returns an object's name; fixed. The clean results above do not depend on it: the overlap test takes every write, whoever made it.)
- **The memory map on F85's scene** (`scripts/audit_memmap_link.py`: the scene in step `tdm` under `sharc_memmap.py`; `docs/qa/data/pass36-f84-memmap-on-f85-scene.log`): the packet that lands on **ping**: the tree's rule fires (our object). The packet at `0x9f0e1389`, which lands on **stock's per-block routine** (`0x384e24..0x385014`): **the tree's memmap reports 0 writes over code** and only "NEW memory for smp: 0x384e24..0x385014", a footprint for the review to accept or not; **with `docs/qa/data/pass36-f84-memmap.patch`, 82 writes over code, the first on the executed instruction at sw `0x1c2712`, by `smp`: rc 7.**

**Suggested fix** (three parts, each small):
1. **Every executed instruction, in `sharc_memmap.py`:** keep each step's pc (`traced_step` already reads it) and, at the part's report, count a word written by an instruction that holds an executed instruction's first parcel as a write over code (rc 7, stock's code included). `docs/qa/data/pass36-f84-memmap.patch` (14 lines; one set insertion a step). Measured on F85's scene above.
2. **The padding for every object** (`code_bytes()`: `hi + pad`, cut at the next object as now). Same patch.
3. **The coupled steps:** `DNFW_CODEWRITE=1` in `ship_gate`'s `EMU_ENV`, and in `emu_coupled.Coupled._dsp_setup`, after `M.fx.bind`, the two rules installed on `M.fx.sr.Runner` (as `audit_coupled_codewrite.install` does), a hit stopping the run with a message (a `SystemExit` with a reason: every coupled body already fails on a non-zero exit). Its cost with the executed set kept per instruction: 2,047 s here for the whole step, against 1,140 s for pass 35's `noclear` run, which stopped at 9b; the rule on our objects alone costs one range test a write.

**Applies to the sibling firmware:** its memory map, if it has this rule, and its coupled steps the same way.

### Where the findings stand

- **New this pass:** F84 (gate tooling, medium: the write-over-code rule misses stock's code, pads by size, and the coupled steps run without it; patch and coupled tool offered), F85 (DSP hardening, low, a crash if ever hit: the fast link's signed bounds; trial AS with a gate case, both run).
- **Checked as taken:** F83 (its fix), F80, F81 (trial AR with AQ), F82.
- **Waiting for a decision:** F84, F85, F73, F55 (held). Four; the limit is eight.
- **Accepted, in hand:** F69, F67, F61, F57, F53, F49; F77, F79 (trial AP, run by the build session on 1.20-t1); F78 (with the v1.20 merge). **Deferred:** F38 to January; F44.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-36-f84-code-writes-f85-link-offset-2026-12-27.md`.

## Pass 37, 2026-12-27, 22:47 (v1.20-t1 published, `9e480138...` from `2603c11f`; `stab/v121` adds only scripts since, so its new steps run on that build: the coupled steps under the write check and a new pool-range check, stereo first; the panel's held-key fix read and every script that presses keys around it checked; the census's last control)

New since pass 36: v1.20-t1 cleared (18:48) and published; on `stab/v121` and `fix/kbhold-release`: the emulator panel's held-key fix (`783cf384`), gate steps `flexst` (`bc315234`, FLEX in stereo) and `reclive` (`33b14f0a`, the step clear in real LIVE RECORDING), the stereo take through a power cycle (`9fdddd0f`, link16's `stcycle` with its control `stcycle0`), THRES on CHAN STEREO (`9de55d34`), and KEYBOARD HOLD's release (`834d912b`, ColdFire). `git diff 2603c11f origin/stab/v121 -- csrc src` is empty: `stab/v121`'s firmware is v1.20-t1's, byte for byte in its layout, so its new scripts run on the published build. No reply to pass 36 yet (F84, F85 wait); no `TAKEN-stability.md`; no firing message (the 22:47 schedule). Also read: the owner's handoff on the RECORDER that waits for FLEX's Q.REC (to the build session; it is in the code as described: `rec.c fx_load` copies the FLEX track's SRC, CHAN, R.LEN, GAIN, Q.REC, ARM and MUTE SRC into the RECORDER's globals and nothing puts them back; `bn_mute` only drives the panel, so no track is left muted by it).

### Checked: v1.20-t1's gate record

- `DSP memory map`: **PASS** ("every shared word reviewed, every object inside its footprint"), so nothing at `0x2e0500` (pass 35's open question). The SHARC runner's nine parts were reused from passes of 03:20..08:03 with every file they read byte-identical; the build's DSP code is `29372929`'s, as pass 36 checked.

### Read: the panel's held-key fix (`783cf384`) and every script that presses keys past it

The fault is real and the fix is right: digikit's `panelin.press(m, profile, channel, bit, held=0)` sends `held | 1 << bit` as the row's byte and `release` sends `held & ~(1 << bit)`, so a key not named in `held` reads as let go; `Panel` now keeps a mask a row and passes it (in `let_go` the mask still holds the key being let go, which `release` clears itself). FUNC (17), KEYBOARD (18), RECORD (19), PLAY (20), STOP (21) and PTN (23) are one row; TRK (16) shares row 1 with YES, NO and the arrows; the trigs are rows 3 and 4.

The build session's to-do says the scripts that press through `panelin` directly still send one key a row. **Checked, all of them** (`stab/v121`): the 13 that name `panelin.press` and the six that alias it (`P = c.panel.panelin`: `emu_coupled_flex`, `_flexlag`, `_mute`, `_stereo`, `_bounce47`, `emu_fine_seq`). **None holds a key while pressing another of its row**: FUNC + VOICE (17 + 49), TRK + a trig (16 + 25..40), FUNC + NO (17 + 12), FUNC + an encoder, KEYBOARD tapped then TRIG 9 held (18, then 33), MOD alone, PLAY alone. `emu_jump`'s PTN + FUNC passes `held=` itself. So no direct caller is affected; what changed meaning is `Panel.hold` with a `tap` of the same row. Of the eight scripts that call `Panel.hold`, those pairs are in `emu_waverider_menu` (`kbhold`: PTN + KEYBOARD; live recording: RECORD + PLAY) and **`emu_slides`' track copy, clear and paste: FUNC held with RECORD, PLAY and STOP (17 with 19, 20, 21, all row 2)**. That check passed on v1.20-t1's gate with FUNC let go as each was tapped (it requires the clear to change the stock locks and the paste to bring them back), so the firmware took FUNC from the same scan there, where RECORD + PLAY did not give LIVE RECORDING: which combinations the old panel happened to give right differs key by key, and only a run with keys really held says which steps tested what they claim. The others hold across rows (`emu_jump`: PTN with YES or NO, a trig; `emu_erase`, `emu_machine_sweep`: FUNC with YES or SRC, TRK with a trig; `emu_slides_paths`: a trig with RECORD or STOP; `emu_lfo4_trig`: a trig alone). Two nits:
- `emu_coupled.Coupled.press(code)` calls `panelin.press(self.machine, code)`, which is not that function's signature; nothing calls it. Remove it.
- The fault can come back through any new direct call, since the mask lives in `Panel` only. A guard in one place would stop that: keep the last byte sent for each row inside the harness (a wrapper around `panelin.buttons`), and raise when a press or release would drop a key that no release named. Then the old panel fails its first PTN + KEYBOARD at once, and every script is covered whoever wrote it.

### Read: the other new steps

- **`stcycle` / `stcycle0`** (`9fdddd0f`): the mod's RAM is put back as it was before the save, the DSP's memory emptied, and the loader must bring back a stereo take (40,000 frames) and a mono one from the +Drive alone, words, frames and format. The control writes the stereo slot's format as mono on the +Drive (its sum put right, so the image is taken) and passes only if the loader ran, slot 42 fails and slot 43 passes: matched to its own failure. Right.
- **`flexst`** (`bc315234`): judged by the script's last line and its link 7s; its control (`--break crossed`) measured failing at 4s by the build session. Run below with the write check.
- **`834d912b`** (KEYBOARD HOLD's release dropped with its press): `kh_key` is set only by the combo's press and cleared by KEYBOARD's next release, so if a release were ever lost the next KEYBOARD press and release are eaten and it is right again; `kh_close == 2` now hands only that NO press to the PTN view. No stability issue.

### Run: v1.20-t1's stereo record paths under the write checks (F84's tool, and a new pool-range check)

The coupled scripts are where the DSP's stores take their places and lengths from the ColdFire's packets, and stereo recording (new in v1.20-t1, the path F83 was in) doubles every take's bytes. Both stereo scripts run unchanged on the published build (`9e480138...`), from `stab/v121` `33b14f0a` (its firmware and layout are v1.20-t1's; `ship_gate`'s `EMU_ENV`), under `scripts/audit_coupled_codewrite.py`, now with **`--pool`**: every DSP write by an instruction into the sample pool (DDR from `0x84000000`, 400 MB) kept by 64-byte granule; at the end the ranges written, and those in the recordings' area checked against the takes the DSP's own entries name there (the pool slots' and the FLEX buffer halves', `address .. + frames x 4` for a stereo one) and the ColdFire's plan (`rt_rplace`/`rt_rbytes`). Its control is in the same run: each recordings'-area write is also counted 64 KB further on in a second set, which must leave the takes (`POOLWRITE CONTROL HIT`). It also lists our code's writes into DDR outside the pool (stock's), and every write outside L1, L2 and DDR by page and writer.

- **`emu_coupled_recplay.py --stereo`** (the RECORDER: CHAN STEREO by knob B, a one-step take of two different chirps, SAVING, TRIM, FILE NAME, ASSIGN, STRT, a KEYBOARD note; `docs/qa/data/pass37-codewrite-recplay-stereo-v120t1.log`): **PASS, 15 links** (the take format 2, each side its own input at corr 1.0000; the note's right side heard on the right). **`CODEWRITE CLEAN`: 14,074,459 DSP writes by instructions against 15,598 executed pcs, none on our code or its padding, none on an executed instruction. `POOLWRITE CLEAN`:** the recordings' area written at `+0x0..+0x8b00` only, which is slot 0's take exactly (8,896 stereo frames, 35,584 bytes, format 2); everything else the DSP wrote in the pool is the link's own: the directory page's head and entries (`0x0..0x40`), the command block (`0xf00..0xf40`), the Machinedrum and Monomachine tables (`0x7f60000..0x7f76000`) and their READY sector (`0x7fdfe00..0x7fe0000`), and the power-on RAM probe (`0x8f00000..0x8f00400`). Its control: HIT (`0x6010000..0x6018b00`). Outside L1, L2 and DDR: the runner's stack (`0x2ffc6c..0x2fffb4`, in the memmap's EXEMPT), m4's stand-in for the per-block routine's first stack argument (`UNPACK_ARG0`, `0x284840..`, F53 (c): stock's tail writes its 32 records there; the harness's own) and five writes on the `0x940000` page (MMRs).
- **`emu_coupled_flex.py --stereo`** (step `flexst`: a FLEX take with CHAN STEREO, a one-shot recorder trig, the take played by a note on both sides; `docs/qa/data/pass37-codewrite-flexst-v120t1.log`): **PASS, every link to 7s; `CODEWRITE CLEAN`: 33,655,607 DSP writes by instructions against 18,633 executed pcs, none on our code or its padding, none on an executed instruction.** The take: buffer half 0, stereo, `+0x0..+0x8b00` by the DSP's entry, the ColdFire's plan `+0x0..+0x8ae0` (the plan rounds 8,888 frames, the DSP's take 8,896: the DSP's own `& ~31` on its frames; the plan's room, 35,840 bytes, holds it). Its pool count was void in this first run (my tool asked `sharc_memmap.norm(a) is None` before looking for the pool, and `norm` passes DDR through), so it reported no write at all. **Run again with the fix** (`docs/qa/data/pass37-codewrite-flexst-v120t1-run2.log`): PASS to 7s, `CODEWRITE CLEAN` (the same 33,655,607 writes), and **the pool clean**: 33,097 writes by instructions, the recordings' area written at `+0x0..+0x8b00` only, which is buffer half 0's stereo take by the DSP's own entry (the buffer directory's entry at `0xe00..0xe40`); the rest the link's own as above. Its control: HIT. The run's last line says `POOLWRITE OURS IN STOCK'S DDR` because of a rule I added between the runs and wrote too wide (any write of ours into DDR outside the pool): our objects write there by design, the plate's lines (`0x800587f8..0x826d4100`, 327,308 writes), the sample voices' and the stereo line's output blocks (`0x804ad010..0x804ad210`), PERC's (`0x81216040..0x81216804`), and each of those ranges' ends lies inside that object's reviewed footprint (`docs/memmap-footprint.json`). The tool now checks every such write against the object's footprint (a per-write check; not re-run this pass).

**The take's length against the plan.** The DSP's take is 8,896 frames where the ColdFire's plan says 8,888 (35,584 bytes against `rt_rbytes` 35,552): the recorder writes whole 32-frame blocks. It stays inside the 512-byte boundary where the next placement can start: every place is a multiple of 512, and the smallest multiple of 32 x 2 (or x 4) bytes at or above a take's bytes is never past the next multiple of 512, since 512 is a multiple of both. The recordings' area's end (`REC_BYTES`, `0x1f00000`) is a multiple of 512 too, so the DSP's own cap (`rmax` = the room left / 2 or 4 bytes) is a multiple of 32 frames there. Not a finding.

So the two stereo record paths of the published build write nothing over code, stock's or ours, and nothing in the recordings' area but their own take.

### Long task: the controls census, closed (ColdFire steps, passes 34 to 37)

The last hand-run control, `flex --pool --break nohold` on v1.19-t1's published build (`f23304ee`; `ship_gate`'s `EMU_ENV`; the `v119` worktree, `f1c8c6e9`, with the `_g13` DSP snapshot; stopped 20 s after its first FAIL; `docs/qa/data/pass37-control-nohold-v119t1.log`): **FAIL M2** as documented (`ms_mask 0x0, playing 0x0`, where the build passes with track 2 muted and track 1 playing); every link before it passes (1a..4d, P0..P3, M1), so it fails on its own link and nothing earlier (2,611 s).

**The census in one place.** The gate's ColdFire and coupled steps (71 `later` steps on `stab/v119`, plus `stalekit`, `flexst`, `reclive`, `stcycle` since):

| kind | steps | verdict |
|---|---|---|
| a negative control run inside the gate, matched to its own failure line | `recclear` (and `reclive` since), `fastpaths`, `sampknob`, `smearpage`, `mirror`, `heaptrap`, `link16` (`saverace0`, `dropload0`; `stcycle0` since), `banks`, `stockname`, the preflight's `overbridge` | each fails on its own line, never on "anything went wrong" (pass 36) |
| a negative-control fact in the same run (stock's behaviour with the feature off) | `kbhold`, `midiarp`, `inkey`/`tune` | bite (pass 36) |
| the script's own judge, a contrast built in | `slides`, `jump`, `flexcore`, `thres`, `kbrec`, `fineswap`, `cfframe`, `flexplay`, `flexrestart`, `flexlag0`, `fuzz` | bite, by their checks or a past build that failed them; the fuzz's detectors other than the stack free have no recorded control (nit, pass 36) |
| positive checks with named states and a contrast | 34 steps (pass 35's list) | fail when their feature breaks; one weak spot, `keepsamp` (nit, pass 35) |
| a control named in the docs but run only by hand: the ten below | `flex` (notrig, nosamp, wrongbuf, noclear, poolsamp, nohold), `mute` (nomute, notake, noplay), `fineknob` (offby1) | **all 10 confirmed to still bite on v1.19-t1**, each at its documented link |
| a control named only as a past build's measurement | `flexlag` (v0.75), `stfmt` (a build without stereo), `stroute` (v0.54-t1) | not re-runnable on a current build; read as such |

The ten hand-run controls on v1.19-t1, each against its docstring: `flex --break notrig` FAIL 1b and `fineknob --break offby1` (pass 34); `flex --break nosamp` FAIL 6, `wrongbuf` FAIL 6, `noclear` FAIL 9b, `mute --break nomute` FAIL 1, `notake` FAIL 1d (pass 35); `mute --break noplay` FAIL 1d, `flex --pool --break poolsamp` FAIL P1 (pass 36); `flex --pool --break nohold` FAIL M2 (pass 37). `stalekit` (new in v1.20) was measured by the build session on 1.20-t1 (link 5).

**What the census leaves for the build session, all small:** the hand-run controls are 10 runs of 2 to 27 minutes that nothing re-runs, so a later fix can cover one quietly (as `link16`'s `saverace0` was, pass 33's reply); a `ship_gate --controls` mode that runs them in turn, each judged by its documented link, would keep them honest at a release's gate for about three hours of machine time. And the panel fix (above) changes what some steps' presses mean, so every control that presses two keys of one row is worth one run on the new panel: the `flex` and `mute` ones do not (their presses are direct and never two of a row).

### Where the findings stand

- **New this pass:** none.
- **Waiting for a decision:** F84, F85, F73, F55 (held). Four; the limit is eight. An optional addition to F84's third part, from this pass: the pool-range rule in the coupled steps too (the recordings' area written only inside the DSP's own takes; `audit_coupled_codewrite.py --pool`, its control in the same run, and our DDR writes against `docs/memmap-footprint.json`).
- **Checked as taken:** none new (no reply to pass 36 yet).
- **Accepted, in hand:** F69, F67, F61, F57, F53, F49; F77, F79; F78. **Deferred:** F38 to January; F44.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-37-stereo-takes-write-clean-panel-callers-census-closed-2026-12-28.md`.
- **A candidate area for a later pass (Q-D-47, a newly sent stereo file mono until a restart; the build session checks it before the release after 1.20-t1):** read, not run. Ruled out by reading: the library's index (a send's entry is written whole at `w_end`, format included), LOAD TO PROJECT's slot entry (`put_le32(e + 12, smp_lib_fmt)`), the live entry to the DSP (all 16 bytes), and the DSP's choice (every note reads the slot's format word, `note_is_stereo`; `start` again). Left: the four stereo places (`stereo.SLOTS`) under the guard's leave-out and steal paths (a slot is freed in `stereo_voice`'s `ended()` when the body runs with `on` 0, or in the dispatch's `other` path when the voice leaves the sample machines; a voice that rests after a steal holds its place until its body runs again), and which slot the browser assigns when an older mono copy of the same name is in the pool (`smp_lib_slot_of` needs frames, rate and format to match, so a stereo resend loads into a new slot; whether the track is pointed at it is the question). A runner scene that leaves out and steals stereo voices and then checks `ST.ANY` returns to 0 would settle the first.

## Pass 38, 2026-12-28, 16:47 (F84 parts 1-2 and F85 checked as taken on `rel/v121` `08865ef2`: step `tdm` with the F85 case PASS, the decode part reads all 14 objects; the build session's ask on v1.21's new loops answered: no instruction shape stock lacks is new in them, the borrowed I3 is put back right; F84's rule watches only the word with an instruction's first parcel, 18.6 % of stock's code words not at all (F86, my miss, patch with control); the decode part's new `astat`/`astatx` rule hides that plate's two ASTAT lines are MMASK moves (F87); the shape ledger as a gate list (F88); F155's site 0x1c9a3a holds for another reason than the one written (F89))

New since pass 37: the reply `REPLY-dn2mk2-to-stability-auditor-f84-f85-taken-f155-settled-2026-12-28` (F84 parts 1 and 2, F85 as trial AS with its gate case, all on `rel/v121` `0d698323`; F155 "no fault"; a question on the new loops); `rel/v121` to `08865ef2` (v1.21-t1, not gated yet): the lighter machines (`552cbfd1`..`c0fbfb59`: PI-SD/RS/BD/MT, TRX, VO-6, WAVE, SID, FM+), the flag saves dropped (`0c253066`), the RECORDER's own settings (`f782d31f`), hwrules' negative shift count beside a move (`2e0d2b90`), click's room in the memory map (`f8897319`), F77's scene with twelve TRX-CY (`02c07824`), the gate's PyPy reads (`08865ef2`); the build session's and the sibling's handoffs on the gate's reuse. No `TAKEN-stability.md`; no firing message.

Setup: a fresh container, the bench's `setup.sh` (`bench_selfcheck` 162 OK); worktree `/home/claude/dn2/v121` at `08865ef2`; the runner under PyPy through `sharc_memmap.py` as `gate_sharc.command` runs it. Stock's DSP code as digikit's `tools/sharcdb.py build` reads DN2 1.11's section 7 (51,688 aligned instructions inside functions; the database is not committed).

### Checked: F84 parts 1 and 2, F85 (`0d698323`, `f8897319`)

- **F85.** `tdm_rx` on `rel/v121` is trial AS line for line (the function compared with `docs/qa/data/pass36-f85-trial-AS.patch` applied to `2603c11f`). Steps `decode,tdm` on `08865ef2` under the memory map (`docs/qa/data/pass38-decode-tdm-v121.log`): **PASS**, the gate case included ("a packet at word offset 0x9f0b8140 ... wrote nothing"), 9 good packets as the case now expects, every sample track bit-exact; writes over code 0.
- **The decode part** now reads all 14 objects (`DECODED`, with an assert that no object is left out): PASS on `08865ef2`. Its new normalisations are read below (F87).
- **F84 part 2** (every object padded): as patched. `f8897319`'s click rule is right: `click.asm` is 12 bytes of code in a 64-byte room (`dsp.CLICK_ROOM`), and stereo's own data begins where the room ends, so 64 bytes after the code ran into stereo's words. My patch's padding rule was the false failure there; a data area placed straight after code is the case a padding rule by size cannot know. It fails closed.
- **F84 part 1** (a write over any executed instruction): as patched, but the rule is too narrow (F86).

### Answered: the build session's question on v1.21's new loops

**Instruction shapes stock does not have** (`scripts/audit_shapes.py`, new; `docs/qa/data/pass38-shapes-v120t1-v121.txt`, `.json`). A shape is an instruction with its register numbers, immediates and addresses taken out: the decoder's form, the text digikit renders with each register reduced to its letter and each number to `#` (its sign kept), and for an immediate shift whether DATAEX is as stock writes it for the count's sign. Ours are decoded the way the runner decodes them (`sharc_core.sequencer.decode_at`) at the objects' own instruction boundaries.

| | instructions | shapes | not in stock | of those, new since v1.20-t1 |
|---|---|---|---|---|
| stock DN2 1.11 (aligned, inside functions) | 51,688 | 1,300 | | |
| v1.20-t1 (`2603c11f`, published) | 42,882 | 153 | 20 (1,368) | |
| `rel/v121` `08865ef2` | 42,963 | 153 | 20 (1,339) | **0** |

- **Nothing in the new loops is a shape stock lacks.** RES4's multiply-beside-add with a move, the integer and FLOAT/FIX computes beside loads and `DM(k, I)` stores, the MIN/MAX beside a move, the borrowed pointers' post-modifies: all are shapes stock uses. No shape went or came; 29 instructions of these shapes fewer, 28 of them the stereo and pvmix MMASK moves `0c253066` deleted (plate keeps its two).
- **Immediate shifts:** stock has 667 (382 to the right), every one with DATAEX as its sign wants; ours, in both trees, none otherwise. So the shift `2e0d2b90` guards against is in no object (the sibling's ask, answered for v1.20-t1 and v1.21).
- **Control:** the sibling's t17 instruction, `R9 = LSHIFT R8 BY -8, DM(I1, M6) = R3` as `83be8180f898`, added to the first tree: listed, as `6a_mem: DM(I, M) = R [parallel R = lshift(R, -#)] {dataex NOT as stock: 0 for a negative count}`. A first version of the tool read the objects with digikit's plain `disassemble`, which takes some 16-bit computes as 32-bit `2b` forms ("`R2 = R2 + R3`" read as a shift with no name); the runner's own decode has none of those. Only the runner's decode is used.
- **The 20 shapes, read:** conditional absolute jumps on GE, LT, LE (632; stock's have other conditions); `F = FLOAT R` without a scale in the 16-bit form (646); conditional `inc`, `sub`, `xor` (21); MIN, MAX, `dec`, `or`, SSF and SSI multiplies and a register shift beside a move (29); `xor` in the 16-bit form (3); SMEAR's three L-register saves and restores (6); plate's `DM(a) = MMASK` and `MMASK = DM(a)` (2, F87). Every one decodes as its source line to the runner, and has been in released builds; F88 asks for them as a reviewed list in the gate.

**The borrowed I3** (`pi_sd`: RES4's `yw`; `fm._carrier_fast`: the constants' pointer), read:
- PERC sets I3 to the slot's words and writes the same value to `mdb` at the slot's entry (`perc/program.py` 485-489); nothing else writes `mdb` (its only other writers are the two benches). Both borrowed spans call nothing and read nothing through I3 (`_carrier_fast`'s one `vw` comes before `_consts`), and both end with `I3 = DM(mdb)`. Right.
- RES4 post-modifies I3 (`DM(I3, M6) = F9`), where I3 was only ever pre-modified before: that needs L3 = 0. Stock's handler at sw 0x1c02a4 sets L0..L5 to 0 at entry (sw 0x1c0435..0x1c043f) and puts them back at exit; inside functions stock writes L3 only as 0 or from such a save (six places). So L3 is 0 wherever PERC runs, the same assumption the other post-modified pointers (I0, I1, I2, I4, I5) have always made.
- An interrupt taken inside a borrowed span saves and restores what it uses; nothing in stock keeps a value in I3 across one.
- pi_bd borrows I5 (RES4's `yw`): "the coefficients are read" is right: each of the eight resonator turns sets I5 to its coefficients again first.

**The other points, read:**
- `fm._ramped_fast` and `_decimate_fast` set I0 (the constants' pointer); `ramped()` and `decimate()` say they clobber `I1, I2, I5, I12` and `I2, I5, I12`. No caller holds I0 across them (`carrier()` already clobbers it in every FM half), so nothing changes; the two docstrings should name I0 (nit).
- The seven `KW` words are DPRO's: DDRW and DENS write `b`, `bs`, `u`, `hf` in their own half before `dpro.start` reads them, and `start` writes `sh`, `msk`, `boff` before anything reads them. They carry nothing between voices, so FM's constants there are safe.
- VO-6's RES_OVER reads one word past its input: the input is EXC, UNV or C30 (16 words each in `L.IN` at words 0, 16, 32), so the extra read is UNV's, C30's or RAMP's first word, inside the same buffer, and its value is used for nothing.
- RES4 writes 0.0 over the word before the output for the length of the loop and puts it back from R11 (`sti(-n, yw, 11)`): single-threaded, so nothing sees it.
- `dec._four` reads no further than its input's end, as it says.

### F86. F84's rule watches only the word that holds an executed instruction's first parcel: 18.6 % of stock's code words are not watched at all (gate tooling, low: a write over the later parcels of an executed stock instruction passes every part; no such write is known; my miss in pass 36, in `audit_exec_writes.py` and in the patch; `rel/v121` `0d698323`; measured, with a control)

**Evidence.** `sharc_memmap.report` (F84 part 1) checks `touched.get(b & ~3)` for each executed pc, the 32-bit word of the first 16-bit parcel only. A 48-bit instruction spans two words (or three halves of two), and the word holding only its second and third parcels holds no first parcel unless another executed instruction starts there. Over stock's aligned instructions inside functions (digikit's database): 59,464 words of code, of which 11,062 (18.6 %) hold no instruction's first parcel. My pass-36 tool (`audit_exec_writes.py`, by parcel) had the same rule, so pass 36's and 37's "none on an executed instruction" counts were made with it too.

**Control** (`scripts/audit_exec_span.py`, new; `docs/qa/data/pass38-f86-control-tdm-v121.log`): step `tdm` on `08865ef2` with the patch below, and one stock write planted before the report at `0x380e10`, the second word of the executed 48-bit stock instruction at sw 0x1c0706 (a word with no executed first parcel). F84's rule, computed on the same run: **0** writes over executed code. The patch: **1** (the plant), rc 7. Every other write of the run is clean under the patch. Steps `strec,smp,smear` under the patch (`docs/qa/data/pass38-f86-rule-strec-smp-smear-v121.log`): PASS, writes over code **0**: no false failure there either.

**My pass-37 coupled runs under the every-parcel rule** (my two tools fixed, `audit_exec_writes.executed_parcels()`; step `tdm` on `rel/v121`: CLEAN, `docs/qa/data/pass38-execwrites-every-parcel-tdm-v121.log`): `emu_coupled_recplay.py --stereo` on v1.20-t1's published build (`9e480138...`; `33b14f0a`'s scripts; `ship_gate`'s `EMU_ENV`; `docs/qa/data/pass38-codewrite-every-parcel-recplay-stereo-v120t1.log`): **PASS, 15 links; 14,074,459 DSP writes against 15,598 executed pcs, none over our code or its padding, none over any parcel of an executed instruction; POOLWRITE CLEAN, its control HIT.** `emu_coupled_flex.py --stereo` (step `flexst`; `docs/qa/data/pass38-codewrite-every-parcel-flexst-v120t1.log`): **PASS to 7s; 33,655,607 writes against 18,633 executed pcs, none over our code or any parcel of an executed instruction; POOLWRITE CLEAN, its control HIT.** So pass 37's verdicts on both stereo record paths hold under the wider rule.

**Suggested fix** (`docs/qa/data/pass38-f86-memmap.patch`, applies to `rel/v121`): keep each executed pc with its own length (`self._decode(pc).length_bytes`, the runner's cached decode, once a pc) and check every word from the first parcel to its end. Both tools can take it; `audit_exec_writes.py` is mine and is superseded by the memory map's own check once this is in.

**RIFT:** applies if its memory map took F84's rule as written.

### F87. The decode part's new rule reads the source's `ASTAT` as selmap's `ASTATX`; the bytes are register 0x73, MMASK to the emulator and in stock's own coding, so plate's two "ASTAT" lines pass as read back while they move MMASK. selmap shares the assembler's numbering, so this class of assembler error cannot fail the decode part (gate tooling, low: no fault today, plate's two lines save and restore MMASK unchanged; a trap for the next system-register move; `rel/v121` `0d698323`; measured)

**Evidence.**
- `decode_check` compares each source line with **selmap's** text only; digikit (the runner's decoder) is asked for the kind and the length, not the text. `0d698323`'s `norm()` adds `astat -> astatx`.
- plate's `DM(0x200afff0) = ASTAT;` (+168) and `ASTAT = DM(0x200afff0);` (+3370), bytes `73110a20f0ff` / `73100a20f0ff`: selmap reads `dm (0x200afff0)=astatx`, digikit reads `DM(0x200afff0) = MMASK`. Stock's own coding agrees with digikit: it saves ASTATX as 0x76 (`DM(I6 - 0x75) = ASTATX`, `ad76ffffff8b`, sw 0xb8b168) and loads MMASK as 0x73 (`MMASK = 0xe0b003`, sw 0x1c0ecf). The sibling's F155 found the assembler's direct-address move uses its own number for group 7; selmap, from the same project, prints that number back under the same name. So source and selmap agree whatever the chip does.
- Every system-register or DAG-length operand in our objects (selmap, all 14 objects): SMEAR's L0, L3, L5 saves and restores (6, digikit reads them the same), stereo's `BIT CLR MODE1` (stock's displaced instruction, form 18a, read the same), and plate's two. So plate's are the only ones the rule changes.

**Effect today:** none. plate saves MMASK and writes the same MMASK back; stock writes MMASK only in its start-up code by my reading (sw 0x1c0ecf, 0xb8b3c8). And the flags are not needed there (a C call). But the decode part now declares two lines "read as their source" that are not, and a future `MODE1 = DM(a)` or `IMASK = DM(a)` from the same assembler would pass it the same way (the sibling: `MODE1` comes out as USTAT1's number, `MMASK` as IMASKP's).

**Suggested fix:**
1. In `decode_check`, compare the source's register names with **digikit's** reading for every system-register operand (or at least: a group-7 register in the source must be the same register to digikit). Drop the `astat -> astatx` rule.
2. Delete plate's two lines (-12 bytes, bit-exact by construction: they do nothing now), as stereo's and pvmix's were; or route through R0 (`R0 = ASTAT; DM(a) = R0;`, the short move, which the assembler numbers right) if the flags are ever wanted.
3. F88's list then carries "direct-address move of a group-7 register" as not allowed.

**RIFT:** the assembler fault is its F155; whether its decode part holds system registers to selmap only, I have not read.

### F88. The gate holds no list of instruction shapes; a ledger finds 20 shapes of ours that stock never uses (1,339 instructions on `rel/v121`), none new since v1.20-t1 (test gap, low: the class the sibling's unit stop came from; this firmware's copy of the sibling's F156, measured here; `scripts/audit_shapes.py`)

**Evidence:** the table and list in "Answered" above (`docs/qa/data/pass38-shapes-v120t1-v121.json`). `2e0d2b90` closes one class in `hwrules` (the negative shift count's upper bits, beside a move too); the next instruction the chip and the emulator read differently will be another shape, and the runner, the decode part and the model all pass it if digikit and selmap read it as written.

**Suggested fix (0 DSP bytes):** stock's shapes made at the gate from the bench's digikit database (about 30 s; I have not committed such a list, since it is derived from stock's code: whether a list of shape names may be committed is the build session's call) and a committed, reviewed list of ours (the 20 above, each with a line on why it is safe), beside `docs/memmap-footprint.json`; in `hwrules`, a shape of ours in neither list fails. Adding one means its bytes were set beside stock's nearest instruction. The control is the t17 shift, as in the tool. The tool needs digikit's database at the gate (or the committed stock list and digikit's decoder alone).

**RIFT:** it is the sibling's F156; nothing to carry back.

### F89. F155 at stereo's mid hook (sw 0x1c9a3a): "no fault" holds, but not because "a call follows": stock's CALL there is delayed and its first delay slot is `IF LT F8 = F8 + F1`, which reads the flags FLOAT set before the hook. The hook leaves LT false on both its exits, which is what stock has at every block (function, nit: no effect today; a later edit that ends the hook on a negative result would add 2^32 to the second ramp's length; `rel/v121` `0c253066`; read and measured)

**Evidence.**
- Stock, sw 0x1c9a34..0x1c9a43 (digikit's database): `R2 = R9 - 1`; `F8 = FLOAT R2` (sets AN, AZ); `R1 = 0x4f800000` (2^32, the displaced instruction, `MID_STOCK`); `CALL 0x1c06ba (DB)`; delay slots `IF LT F8 = F8 + F1` and `R4 = 0xbf800000`. That is an unsigned count turned into a float: when R2's top bit is set, FLOAT gives a negative number and the delay slot adds 2^32.
- The hook (`stereo._mid_hook`) runs between the FLOAT and the delay slot. Its last flag-setting instruction is `R0 = PASS R0` with R0 = 0 (no stereo voice: AZ set, AN clear) or the slot loop's last `COMP(R12, R13)` with R12 = R13 (AZ set, AN clear). The restores are loads. So LT is false whenever the hook returns.
- Measured on `rel/v121` (`scripts/audit_flag_site.py`, new): R2 at sw 0x1c9a37 is **31 at every pass** (R9 is the block's 32 samples), so stock's FLOAT gives 31.0 and LT false; and at sw 0x1c9a40, after the hook, the emulator's ASTATX holds **AZ = 1, AN = 0 at every pass**. Step `stereo` (496 passes, `docs/qa/data/pass38-flag-site-stereo-v121.log`) and steps `strec,smp,smear` (861 passes): PASS. The two agree, so nothing differs.
- The same holds for every release with the hook: the saves were MMASK from the start, so the flags were never put back there.
- The other three sites are as the build session says: at sw 0x1c9ad2 `COMP(R9, R11)` at 0x1c9ad8 sets the flags before anything reads them, the two before it being a NOP and a load; at 0x1c2512 and 0x1c2557 stock sets the flags (`R2 = R2 + R2`, LEFTZ) before its first `IF SV`. The CJUMP wrappers sit at C calls.

**Suggested fix (6 bytes):** end `wr_st_smid` with stock's own `F8 = FLOAT R2;` after the restore, before the displaced instruction. R2 and F8 are restored, so F8 is unchanged and the flags are FLOAT's, by construction, whatever the hook does before. And correct the comment in `stereo.py` (`0x1c9a3a: a call`): the call is delayed, its delay slot reads LT. Or, if the bytes are wanted elsewhere: a runner check (as the probe) that AN at sw 0x1c9a40 equals FLOAT R2's sign.

**RIFT:** only if it hooks the same site.

### Answered: the gate's reuse under PyPy (the build session's handoff, `08865ef2`)

The fix is read and right as described (the mode decides; a source outside `out/` stays an input; a SHARC part's trace without the runner or `sharc_code.json` fails; older records retired). The build session's probe shows every reused SHARC pass of v1.13..v1.20-t1 was made on the same section 7; it says it did not check the runner's script. From the source side (`scripts/audit_reuse_history.py`, `docs/qa/data/pass38-reuse-history.txt`): for each published build, every commit to `scripts/sharc_waverider_m5.py` or `csrc/waverider/sharc/` in its source's history after (30 minutes before) its first reused SHARC pass:

| build | SHARC parts reused | passes (ET) | such commits |
|---|---|---|---|
| v1.20-t1 (`2603c11f`) | 25 | 12-27 01:57..05:11 | 1: `29372929` at 01:53, before every one (it changes only step `reserve`, whose reused pass ended 02:10; the part takes about two minutes) |
| v1.19-t1 (`f1c8c6e9`) | 23 | 12-25 20:13..12-26 16:53 | 0 |
| v1.17-t1 (`d8c6b0ea`) | 23 | 12-24 04:42..13:23 | 0 |
| v1.16, v1.15, v1.14, v1.13 | 21, 22, 18, 22 | 12-20..12-22 | 0 |

So no published build reused a SHARC pass made before a later change to the runner or the objects on its own line. What this cannot see: a pass made in another worktree whose runner differed (the old tracker would have reused it as well). The gate's records name each pass's worktree, so the build session's probe can close that: each reused record's worktree, at the pass's time, against the source's `sharc_waverider_m5.py`.

### Read, no issue

- **`f782d31f`** (the RECORDER's own SRC, CHAN, R.LEN, GAIN, Q.REC, ARM, MUTE kept while FLEX REC shows a track's, given back by `fx_back`): `fx_back` runs from `rec_poll`, from the knob handler and from `rec_yes` before a command goes, so a YES in the same poll FLEX REC closed sends the RECORDER's own settings (the sibling's one-poll gap in its port is not here). `on_boundary`'s PER TRACK INF case: a bar, as described.
- **PERFORM recording** (`perf.c` `pf_record`, `78e3be91`..`b73377db`): stock's own lock routine, one call a UI pass; track, slot, record id and the record's slot all checked before it; the value clamped to the record's range in whole steps, the low byte the sound's. The maximum side is handled; the minimum side holds because every parameter record 1..320 in stock's table (`0x401F7F94`, read from DN2 1.11's main OS image) has a minimum whose low byte is 0, so `whole << 8 | low` is never below it. A MIDI track is skipped. No stability issue.
- **`2e0d2b90`** (hwrules: a negative shift count without its upper bits, beside a move too): the ledger finds no such shift in any object of v1.20-t1 or `rel/v121`.
- **`jump.c`** (`kh_close == 2` passes only that NO to the PTN view): right.

### Where the findings stand

- **New this pass:** F86 (gate tooling, low; my miss), F87 (gate tooling, low), F88 (test gap, low), F89 (function, nit). None is a unit risk.
- **Waiting for a decision:** F86, F87, F88, F89, F73 (F55 held; F84 part 3 "for later"). Five; the limit is eight.
- **Checked as taken:** F84 parts 1 and 2, F85 (trial AS and its gate case), on `rel/v121`.
- **Accepted, in hand:** F69, F67, F61, F57, F53, F49; F77, F79; F78. **Deferred:** F38 to January; F44.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-38-v121-loops-no-new-shapes-f86-f89-2026-12-28.md`.
- **Not run here:** the full gate on v1.21-t1 (the build session's); the coupled steps under F86's rule; the chip.

## Pass 39, 2026-12-28, 22:47 (the sibling firmware's "ways a recording is lost without a word" checked on this firmware: its item 6 reproduced on v1.20-t1's and v1.16's published builds, a take saved into the slot LOAD TO PROJECT is copying into is then replaced by the loaded sample, is in no slot and never reaches RECORDED, while the screen says SAVED (F90, high: lost data); a refused or failed save opens TRIM as saved (F91); a computer's send that stops halfway holds every take's RECORDED copy and every LOAD TO PROJECT until power-off (F92); `9ec0d85c`, the normalised take's reload, right by reading)

New since pass 38: `rel/v121` `9ec0d85c` (the sibling's normalised-take finding, ported; gated now as v1.21-t1's second build `146b2a3b`, the bench's worklog 21:39); the sibling's two handoffs `claude/HANDOFF-rift-to-dn2mk2-a-normalised-take-never-goes-back-to-the-dsp-2026-12-28.md` (answered by the build session) and `claude/HANDOFF-rift-to-dn2mk2-takes-lost-without-a-word-2026-12-28.md` (03:14 UTC, "mk2 not tested", not yet answered). No decision on F86..F89, no `TAKEN-stability.md`, no firing message.

### Checked: `9ec0d85c` (range_held counts the saved slot in state 4; the waveform not cleared before the reload)

Right by reading. In states 1 to 3 the +Drive does not yet hold the take, so a loader range over it must not count the saving slot (v1.18's dropload reason, kept); in state 4 the range is the save's own reload of the normalised frames, which only that slot covers, so it counts now. Only one loader runs, so no other range can be in flight under state 4. The waveform: `overview_add` keeps each column's maximum, and the gain is at least 1 with no clipping, so the reload's columns are the normalised take's whatever the recorded ones were. The norm scene now reads the DSP's frames and the waveform; the build session reports it failing on the old build (not rerun here).

### F90. LOAD TO PROJECT and the recorder take the same slot: a take saved while a load still copies into its slot is replaced by the loaded sample at the load's end; the take is then in no slot and never reaches RECORDED, while the screen says SAVED (function, high: lost data, no word; in v1.16, v1.17-t1, v1.19-t1, v1.20-t1 and `rel/v121` `9ec0d85c`; reproduced on v1.20-t1's and v1.16's published builds; the sibling firmware's item 6, found there by reading)

**Code** (`rel/v121` `9ec0d85c`, the same in `2603c11f` = v1.20-t1 and `7d508f08` = v1.16 but for two format-size lines): `lp_poll` takes a queued library sample, picks `lp_slot` as the first `smp_slot_empty` slot of `smp_lp_bank`'s bank (bank A, slots 0..122, first by default) and copies 64 KB a pass; the slot's entry is written only after the last chunk (`link.c` ~3074). Until then `smp_slot_empty(lp_slot)` is 1. `rec.c`'s `next_empty` (used by `send` for a take's `rec_taken`, by `bn_save` for a FLEX buffer's save, by `rec_combo` for the slot shown) tests only `smp_slot_empty`, and nothing it calls knows `lp_into`. The take's entry is written when its save starts (`smp_save_recording`); `lp_poll` waits while the save runs (`sstate`), then finishes and writes its own entry and LIBID over the take's. `rs_poll` later dequeues the named take, finds `LIBID != 0` ("already a library sample's") and drops it without changing `smp_rs_last`. The take's frames lie in the recordings' area with nothing naming them, so the next take's `smp_rec_place` may record over them.

**Measured** (a new link16 scene `losttake`, `docs/qa/data/pass39-losttake-scene.patch`, applies to `33b14f0a` and `9ec0d85c`; its parts A..F, E last; the DSP model's SEND can be refused for F; run against v1.20-t1's published build `9e480138...` with `33b14f0a`'s harness and layout, and against v1.16's `de031df4...` with `7d508f08`'s; `ship_gate`'s `EMU_ENV`; about two minutes each; results `docs/qa/data/pass39-losttake-v120t1.json`, `pass39-losttake-v116.json`):
- **A, the control** (`losttake0`): a take into the recorder's slot (`rec_combo` sets `rec_dest = next_empty(0)`: slot 0), saved (1), named TAKEA, queued as FILE NAME queues it: in its slot, in RECORDED (folder 1) under its name, the word 1. PASS on both builds.
- **B:** a 70,000-frame library sample queued (LOAD TO PROJECT), two passes run (taken from the queue, its first 64 KB written: one write; `smp_lp_done` unchanged). The recorder's slot: **1, `smp_slot_empty(1)` = 1, the slot the load lands in (`smp_lib_slot_of` = 1).** A 20,000-frame take saved into it: `smp_saved` **1**. After the load ends and 2,000 more periods: slot 1 holds the loaded sample (`0x84001000`, 70,000 frames, LIBID `0x385757bd`); **no slot names the take (`0x8a800000`); not in RECORDED; `smp_rs_done` +0; `smp_rs_last` still 1, so the RECORDER shows `SAVED 2`.** Same on v1.16.
- **C, the other order:** the recorder's slot chosen (2), then a 30,000-frame sample loaded and done into the same slot 2 (`smp_lp_done` +1), then the take saved: slot 2 holds the take and the loaded sample is gone from the project (`smp_lib_slot_of` -1; its frames unnamed in the pool; the library keeps it, so it can be loaded again). Same on v1.16.

**How likely on a unit.** It needs a LOAD TO PROJECT still copying when a take starts or a FLEX buffer is saved, both into bank A. A long sample takes seconds and a multi-select load (up to 512 queued) much longer, and the recorder works while the +DRIVE page or another page is open. A user who loads a batch and records at once loses the take; the screen says nothing wrong.

**Suggested fix** (not built or run here; the sibling's is one `smp_slot_free` for both and a second look at the load's end, not read here):
1. Each pick skips the other's slot. The recorder's (`next_empty`, `send`'s and `bn_save`'s re-tests, `rec_any_empty`): `smp_slot_empty(k) && !lp_into(k)` (`lp_into`'s forward declaration moved above them, exported). The load's (`lp_poll`): `smp_slot_empty(k) && k != rec_slot_taken()` (`rec.c` exports its `rec_taken`, set when a take is armed or starts and cleared only by its save, so a cancelled ARM keeps it until the next take: the load then skips one slot, harmless; the recorder's own pick must not test it, or its next take would skip a slot too). `smp_slot_empty` itself unchanged (28 callers; pools, the browser and the analysis read it as "no entry").
2. At the load's end, before its entry is written: if `!smp_slot_empty(lp_slot)`, pick again by `smp_slot_free`; none, then `smp_lp_full = 1` (POOL FULL said) and the frames stay unnamed, as a refused load's do.
3. `rs_poll`: a queued take whose slot no longer holds a recording sets `smp_rs_last = 3` ("not copied"), so the line does not keep the last take's word.
4. Gate: the `losttake` scene (or its parts B and C) in link16 after `recstore`, failing on the old build as shown, with `losttake0` as its control.

**The sibling firmware:** its own item 6, fixed there by its account.

### F91. A save that is refused or fails opens TRIM as a saved take: `smp_save_recording` returns before `smp_saved = 0` when it refuses, so the last save's 1 stands, and `rec.c` opens TRIM on `smp_saved != 0`, -1 included; the RECORDER then shows `SAVED n` (function, medium: a take never saved is shown as saved and named, and a failed one is copied into RECORDED as the never-written bytes; rare preconditions; all builds since v0.25/v0.33 by the code's dates; reproduced, refusals and the -1; the sibling's items 2 and 3)

**Code:** `smp_save_recording` returns at once on `!store_ok() || frames == 0 || sstate || slot` out of range, before `smp_saved = 0` (`link.c` 1879..1909). `rec.c` 799: `if (rec_phase == PH_WORK && smp_saved != 0)` opens TRIM; nothing on the page reads -1 (`smp_page.c` 2993 shows `SAVED n` or `+DRV FULL`). `bn_save` does not wait for a running save (`send` does, `smp_save_mark()`), so a FLEX buffer saved while a take still saves is refused, and its PH_WORK takes the running save's answer when it ends.

**Measured** (parts D and F of the same scene, both builds): with `smp_saved` at 1, a save of 0 frames: **1 kept**; with `BLK_READY` 0 (`store_ok` false): **1 kept**; a second save asked while one runs (slot 63): refused, and `smp_saved` reads **1** when the first ends, slot 63 empty. **F, a save that fails** (the DSP answers no SEND: three asks again, then -1, about 8 s): `smp_saved` **-1**, which `rec.c` reads as saved; the slot's entry in RAM names the take (written as the save starts) while the +Drive's directory entry for it is zeros; named and queued, it goes into RECORDED as **20,000 frames of zeros** (40,000 zero bytes: the pool image's never-written bytes), not the take, and the word stays 1. A later directory save for any other reason would write the RAM entry too, so the slot would name those unwritten frames after a power cycle (by reading).

**Suggested fix:** `smp_saved = -1` on every refusal (before the return); `smp_save_recording` returns 0 taken, -1 refused, and `bn_save` says so (its `bn_nothing_at` line) instead of opening the work screen. `rec.c`: TRIM on `smp_saved == 1` only; on -1, the RECORDER with `NOT SAVED` (the take's slot is not named and nothing is queued). The norm scene already zeroes `smp_saved` before each save (2026-12-26) because of this; a check that a refused save leaves -1 would hold it.

**The sibling firmware:** its items 2 and 3.

### F92. A send from the computer that stops after BEGIN holds the library until power-off: every recording's RECORDED copy and every LOAD TO PROJECT wait, with nothing on the screen; a take that never reaches RECORDED lives only in its project's recordings' area, which another project may record over (function, medium: no loss at once, lost later or on a project change; all builds since v0.46; reproduced; the sibling's item 1)

**Code:** `lib.c`'s `w_idx` is set by BEGIN (cmd 18) and cleared only by END, an error, or another BEGIN from the computer (`w_begin`'s same-owner case). Nothing times it out. `smp_lib_busy()` is `w_idx >= 0`; `rs_poll` waits on it before taking a queued take, `smp_lib_put_begin` refuses (4) and `rs_poll` waits again, `lp_poll` returns at its top. A browser tab closed mid-send, a cable pulled or the transfer app quitting leaves it so.

**Measured** (part E, both builds; run after F, last, since it leaves the library held): BEGIN "HALFWAY" answered 0 and nothing after it; a take saved into slot 3 and named; a LOAD TO PROJECT queued; 9,000 periods (6 s): **`smp_rs_done` +0, LIBID 0, `smp_lp_done` +0, one still pending.** By reading it stays so until power-off. Why it matters: since v0.88 the recordings' area is the open project's only (pools.c `area_entry`); a take not in RECORDED is held silent once another project records over its place.

**Also by reading:** `rs_q` holds slot numbers and survives a project switch (nothing clears it). A take queued and not yet started when another project opens is looked up in the new project: an empty slot or a library sample's drops it (the old project's take stays uncopied); a recording of the new project with LIBID 0 in that slot is copied under the old take's name.

**Also by reading (2): a take that ends with the RECORDER closed never reaches RECORDED.** NO closes the screen while a take goes on (`rec.c` ~2316, "a recording goes on"); at its end `smp_save_recording` saves it as RECnnn, but PH_WORK, TRIM and FILE NAME follow only `if (rec_overlay)`, and `smp_rec_store_named` has no other caller (`rec.c` 1410, 1431). The take stays in the project's recordings' area only, with the same exposure as above. (The sibling's auditor notes the same there, its report 89 note 5.)

**Suggested fix:** in `lib.c`, a send from the computer that has not moved for 20 s (the sibling's figure) gives way, `w_idx = -1`, whoever waits: a take's copy, LOAD TO PROJECT, a preview, a take coming back. The sibling's first version gave way only while a recording waited (its auditor's F161), so the test belongs in `lib.c` or `lp_poll`, not in `rs_poll`'s recording branch. After the drop the computer's next WRITE answers "not in order" with the unit's place; the sending page must begin again rather than resend from that place (a question for the patcher's and the transfer app's side). `rs_q` cleared at a project switch (`smp_pl_poll`'s start), each cleared take left as `smp_rs_last = 3`. A take saved with the screen closed queued for RECORDED under its RECnnn name. A check: part E with the time-out passed, and a LOAD TO PROJECT with no take beside it.

**The sibling firmware:** its item 1; the queue across a project switch is not in its list (shared code: worth a look there).

### Not findings here

- **The sibling's item 4** (after ERASE MOD DATA a take's copy waits, shown as SAVING): here the erase stops the recorder on purpose (`rec_halt`: "its take is not kept"), every writer refuses until power-off, and the screen asks for a restart, so nothing is saved after it by design.
- **Its item 5** (the norm scene's fourth take outside the area, passing on an earlier answer): this firmware's norm moved its silent take to 12 MB and zeroes `smp_saved` before each save on 2026-12-26.
- **FLEX's `bn_save`** goes through `next_empty` too, so F90's part B holds for a buffer saved while a load copies into bank A (by reading).

### Where the findings stand

- **New this pass:** F90 (function, high: lost data), F91 (function, medium), F92 (function, medium); all measured on the published v1.20-t1 and v1.16 (`docs/qa/data/pass39-losttake-{v120t1,v116}.{json,log}`, the control `losttake0` PASS on both). None is a unit risk.
- **Waiting for a decision:** F86, F87, F88, F89, F90, F91, F92, F73 (F55 held; F84 part 3 "for later"). Eight; the limit is eight, so the next pass opens no new area unless some are decided.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-39-lost-takes-f90-load-and-take-share-a-slot-f91-f92-2026-12-28.md`.
- **Not run here:** a trial of the fixes (they need a ColdFire build); the -1 save path in the emulator; the chip.

## Pass 40, 2026-12-29, 16:47 (the build session's fixes for F90, F91, F92 read: right, with four residues; F86 taken as the patch, line for line; F87 taken in part: the decode part still passes `MODE1 =` and `IMASK =` moves that the chip reads as USTAT1 and STKYY, measured with planted lines, and trial AU, a 7-line rule that catches them, measured; F89 right; the sibling's "a resting delay never hears of a new tempo" checked here: the same on this firmware's v1.17 code, measured in the runner, F93, with trial AT measured; the build session took the same fix during this pass (`fix/pass38` `8d7ac0e4`, `4afeefff`), checked here with the scene; the next build's retry of refused writes counts refusals of every kind together, F94)

New since pass 39: the build session's reply on the lost takes (project doc, 12-29 00:20 ET) (F90, F91, F92 taken on `rel/v121` `192d5af4`, in v1.21-t1's third build `cf593272...`, full gate running; F86, F87, F89 taken for the build after it, on `fix/pass38`; F88 deferred); `rel/v121` to `6b20a090` (the gate's link16 names, reclive, the memmap review); `fix/pass38` to `4d750adb` (F86/F87/F89 in `4525254b` and `163e6ab8`; the sibling's silent save failures, `87f9bc20`; FLEX's NOTHING TO SAVE reasons, Q-D-59); the sibling firmware's handoff "a resting delay never hears of a new tempo" (project doc, 21:14 UTC, "not tested on yours"). During this pass (17:39 and 17:51 ET) `fix/pass38` gained `8d7ac0e4` and `4afeefff`, the build session's own fix for that item, and its handoff to the sibling on the address. No `TAKEN-stability.md`; no firing message (the 16:47 schedule). Main has not moved since 12-27; nothing new published on `builds` since v1.20-t1.

### Checked: F90, F91, F92 (`192d5af4`, on `rel/v121` and merged into `fix/pass38`)

Read line by line; not run here: the scenes need the fixed ColdFire build, which is not published (the gate runs `losttake`, `losttake0` and `recfail` on it, and the build session reports the old builds failing them).

- **F90, right.** The recorder's three picks (`next_empty`, `send`'s re-test, `bn_save`'s, `rec_any_empty`) test `smp_slot_open` (empty and not `lp_into`); the load picks through `lp_pick`, which skips `rec_taken`, and looks again at its end if the slot was filled or taken while it copied. The second look is enough on its own for the load's side: the frames lie at `lp_off` whatever the slot, so a new slot loses nothing, and none left says POOL FULL with the frames unnamed, as a refused load's are. `rec_taken` is set by `send` and cleared at the take's end only after `smp_save_recording` has written the take's entry in RAM, so no pass of `lp_poll` sees the slot both empty and free (both run in `smp_boot`'s one loop). Every other `smp_slot_empty` caller (28) reads; none picks a slot to write. The scene's two changes are right: part C must set `rec_taken` as `send` does, since the fix keys off it, and before an ARM the slot shown is only shown.
- **F91, right, two residues by reading.**
  1. *A failed save still leaves the take's entry in RAM.* `s_unsaved` keeps the RECORDED copy off it, but the slot stays non-empty (it plays from the DSP's memory this session), and the next directory write for any reason (another take's save, an edit) writes that entry to the +Drive. After a power-on the slot names frames the image never received; its sum is 0 (`smp_pl_slot_sum`: the sum on record is an older entry's), so the load's check passes it and the slot plays whatever lies there, zeros or an older take. The screen said RECORDING NOT SAVED, so this is low. Fix: on -1 with `s_unsaved == slot`, empty the slot's entry as `smp_discard` does (the frames stay unnamed in the recordings' area), or leave `s_unsaved`'s entry out of every directory write.
  2. *A take that is on the +Drive can be said NOT SAVED.* `norm_chunk`'s image read or write failing (state 3) and the reload's loader ending other than L_DONE (state 4) set -1 after `s_unsaved = -1`: the take is saved (state 3: part normalised, part not), the screen says RECORDING NOT SAVED and it is never queued for RECORDED. Nit; a third answer (saved, not normalised) would say it.
- **F92, right, two residues by reading.**
  1. *The place 0xFFFFFFFF lasts only until a recording's own BEGIN.* `smp_lib_host_drop` sets `w_at = 0xFFFFFFFF`, but `host_poll` lets go only when something waits, and a waiting take's `rs_poll` then begins its own send at once (`w_begin`, own 1: `w_at = 0`). lib.c's cmd 19 answers any refused WRITE with `w_at` whoever owns it, so the stalled sender, when it comes back, is told the recording's place, and after the recording's END that recording's length. Nothing lands (every WRITE needs `w_own == 0` and an open send of the computer's), but a sender that resumes from the place it is given is refused at every step rather than told to begin again. Whether the patcher and the transfer app begin again on another place is theirs (not in this repository's scope). Fix: cmd 19 answers 0xFFFFFFFF whenever no send of the computer's is open (`w_idx < 0 || w_own != 0`), not only after a drop.
  2. *`rs_gen` is `bk_gen`, which moves on every `smp_load`, not only a project switch:* also the computer's LOAD (cmd 6), the end of a computer's pool send (link.c ~3717, which keeps the recordings) and a failed switch's "the pool as it was" (pools.c ~1201). A take queued for RECORDED then is dropped (v1.21-t1: with no word; `fix/pass38` `87f9bc20`: NOT COPIED TO RECORDED), and `fix/pass38`'s `rs_own != bk_gen` stops a copy under way. Low: the first two need the computer's old pool tool. Fix: `smp_pl_switches` (pools.c; it moves in `apply()` only) as the generation.
- The take closed before FILE NAME: `rec_store_due` holds the slot from the take's end until FILE NAME or NO queues it, FUNC + NO drops it, or -1 says it; closing the screen in TRIM or FILE NAME sets PH_REC, and the next `rec_poll` with `smp_saved == 1` queues it under its long name. Right. `smp_saved` is zeroed when a save begins, so the 1 it waits for is this take's.
- `host_poll`'s two limits: 30,000 periods (20 s) while a take, a load, a preview or a sample coming back waits, 180,000 (2 minutes) otherwise; any BEGIN or WRITE moves it. Right.

### Checked: F86, F87, F89 (`fix/pass38` `4525254b`, `163e6ab8`; for the build after v1.21-t1)

- **F86, taken as the patch.** `sharc_memmap.py`'s change is pass 38's `docs/qa/data/pass38-f86-memmap.patch` line for line, and `scripts/audit_exec_span.py` is this branch's file unchanged. Its control was run on `rel/v121` in pass 38 (0 under F84's rule, 1 under F86's); not run again here (the runner was given to F93).
- **F87, taken in part: the class still passes the decode part (measured).** `norm()` no longer turns `astat` into `astatx`, and plate's two lines are gone (`scripts/audit_sysreg_moves.py`: `rel/v121` lists them, plate +168 and +3370, form 14a, MMASK to digikit; `fix/pass38` lists no group-7 register in any object). Part 1 (hold a system-register operand to digikit's reading, not selmap's) was not taken, and it is the part that covers the class. selas's direct-address move numbers group 7 its own way and selmap prints that numbering back under the source's names (`docs/qa/data/pass40-selas-group7-direct-moves.txt`):
  - `MODE1` assembles as 0x70 (USTAT1 to the chip), `MODE2` 0x71 (USTAT2), `IMASK` 0x79 (STKYY), `MMASK` 0x7c (IMASKP), `STKY` 0x75 (FLAGS), `ASTAT` and `ASTATX` both 0x73 (MMASK), and `USTAT1` comes out with the long-word bit and R0;
  - selmap prints `mode1`, `mode2`, `imask`, `mmask`, `ustat1` for them: only `ASTAT` and `STKY` read back under another spelling (`astatx`, `stkyx`).
  - **The control:** `MODE1 = DM(0x200afff0);` and `IMASK = DM(0x200afff0);` planted at plate's end (unreachable; reassembled with `gen_waverider_sharc.py --assemble` in a scratch worktree of `fix/pass38`, put back after): the decode part **PASS**, while the chip would write USTAT1 and STKYY. `DM(0x200afff0) = ASTAT;` planted the same way: **FAIL** (`+3700 selmap 6B 'dm (0x200afff0)=astatx' vs source`). hwrules has no rule on form 14a or on group-7 registers.
  - So today nothing is wrong (no object of ours names a group-7 register after the fix), but a future `MMASK = DM(a)` or `IMASK = DM(a)` from the same assembler, as a register save and restore around a hook, would pass every part and load IMASKP or STKYY on the unit; the sibling's unit stop came from this assembler's numbering. **Trial AU** (`docs/qa/data/pass40-trialAU-decode-group7-rule.patch`, 7 lines in `decode_check`): no group-7 register (0x70..0x7f) in any universal-register field of our objects, by digikit's fields. Measured: `fix/pass38` `4afeefff` **PASS** (`pass40-trialAU-fixpass38.log`); `rel/v121` **FAIL** on exactly plate's two (`+168`, `+3370`: 0x73, 14a; `pass40-trialAU-relv121.log`), which the decode part passed before; the planted `MODE1 = DM(a); IMASK = DM(a);` on `fix/pass38` **FAIL** (`+3700` 0x70, `+3706` 0x79; `pass40-trialAU-fixpass38-planted.log`), which it passed without the rule. Stock's displaced instructions need no exception today. (The fuller part 1, holding each register name to digikit's `UREG_NAMES`, would also catch a wrong register outside group 7; none is known.)
- **F89, right.** The mid hook now ends with stock's `F8 = FLOAT R2;` after R2 and R8 are restored (stereo.asm on `fix/pass38`, line 2254), so F8 and the flags the delayed call's slot reads are stock's. Not run (the build session's stereo part is pending).

### F93. A resting delay never hears of a new tempo: fxrest's "tempo" word is a table entry that never moves, so a tempo change while the delay rests wakes nothing, and the next note's echo starts at the old delay time and glides to the new one, about 1.6 semitones flat at first for 120 to 90 BPM (function, medium: audible, stock never does it; every build with fxrest: v1.17-t1, v1.19-t1, v1.20-t1, v1.21-t1 in its gate, `fix/pass38`; not v1.16; measured in the runner, with a control and trial AT; the sibling firmware's handoff of 12-29, found there; my pass 28 saw the word stand still and left it as a question)

**Code.** `fxrest.asm` (generated by `gen_fxrest_asm.py`, the same on `rel/v121` and `fix/pass38`) wakes a resting effect when one of its settings, or the word at `FX.TEMPO` = 0x26C3B8, differs from the last block's (`R2 = R1 XOR R2`, then `R_AGE = min(R_AGE, R_NEED / 4)`). Stock's only reference to 0x26C3B8 is a literal loaded into I5 at sw 0xb81418 (the bench's stock DSP database, `sharcdb`): a table's base, as the sibling says. Stock's delay computes its target time from the tempo inside its own call (sw 0xb8482c), so while it is not called the target is not even updated.

**Measured** (`scripts/audit_fxrest_tempo.py`, the gate step `fxrest`'s own settings, sends and 3-block burst; `rel/v121` `6b20a090`'s objects on stock OS 1.11; 300 settling blocks at 120 BPM, then the delay's smoothed time set to its target so both runs start settled; the frame's tempo word, offset 216, 120 to 90 BPM at block 4; a burst into the delay at block 154, 0.1 s later; 80 blocks after it; `docs/qa/data/pass40-fxrest-tempo-v121.{log,json}`):
- **The word fxrest watches** reads 0x3f7fd51f (0.99935) in every block of every run, before and after the change. **The tempo** is a float in BPM at 0x2554B4 and at 0x257E80: of the 64K L1 words from 0x240000, five change across the move, those two (120.0 to 90.0) among them. **Stock's delay follows 0x257E80** (a probe from power-on, `pass40-fxrest-tempo-probe-v121.log`: 90.0 written there before the effects run makes the delay's target 2,000 at once; written at 0x2554B4, nothing; stock's per-block routine stores 0x257E80 at sw 0x1c302a). The sibling's 0x2414DC reads 440.0 here and does not move with the tempo, and the delay does not follow it (the same probe).
- **NEVER** (the effects never rest: stock's behaviour): the delay's target goes from 1,500 to 2,000 samples in the block after the move; its smoothed time (0x8045936C) glides: 1,500, 1,516.7 at block 10, 1,710 at 100, 1,786.6 at the burst (a time constant of about 176 blocks, 0.12 s).
- **REST** (resting from block 1, as the gate's REST): **the delay does not run from block 1 until the burst** (no run in blocks 4..153), its target stays 1,500 and its time 1,500.0. The burst wakes it in its own block; there the target becomes 2,000 and the time starts from 1,500: 1,502.8, 1,530.3 ten blocks on, 1,580.7 at thirty, 1,646.3 at sixty. The read point moves 2.8 samples a block of 32: the echo plays about 8.7 % slow at first, some 1.6 semitones flat, easing over a few tenths of a second. The first echo comes 50 blocks after the burst where NEVER's comes at 57 (after a long rest, NEVER's would be at the full 2,000, 62 blocks). NEVER against REST after the burst: max |diff| 0.0206 on an rms of 0.00155, the rms of the difference 1.41 times NEVER's (a noise burst read at another place: the time figures are the measure, not this one).
- **The control** (STILL against NEVER-STILL, the tempo standing at 120): **bit for bit the same** after the burst, as the gate's own check says. So the whole difference above is the tempo's.

**On a unit.** The delay rests after about 11 s with nothing sent to it or heard from it. Any tempo change after that (the TEMPO knob, a pattern change to a pattern with its own tempo, an external clock's new tempo) leaves it at the old time; the next note sent to it wakes it, and its first echoes slide in pitch and time. The bigger the change, the bigger the slide: 120 to 60 BPM doubles the target, and the first echoes start about a quarter slow. Whether stock's chorus or reverb reads the tempo I have not checked; the scene measures the delay.

**Trial AT** (`docs/qa/data/pass40-trialAT-fxrest-tempo.patch`, two files: `gen_fxrest_asm.py` and `fxrest.py`, +5 instructions, 30 bytes, `fxrest.asm` 638 bytes): `FX.TEMPO = 0x257E80`; a move counts when the float's bits move by 2^13 or more (0.05 % to 0.1 %: 0.0625 BPM at 64..127 BPM), and the record keeps the value it last counted, so a followed clock's wander wakes nothing and a slow drift wakes it once it has gone that far. Registers R0..R2 only, as before.
```
      R1 = DM(0x257e80);
      R2 = DM(6, I4);
      R0 = R1 - R2;
      R0 = ABS R0;
      R0 = LSHIFT R0 BY -13;
      R0 = PASS R0;
      IF EQ R1 = PASS R2;              // under 2^13: not moved, the last one kept
      DM(6, I4) = R1;
      R2 = R1 XOR R2;
```
**Trial AT, measured** (the same scene on a scratch worktree of `rel/v121` with the patch, `fxrest.asm` regenerated and the objects reassembled; `docs/qa/data/pass40-fxrest-tempo-trialAT.{log,json}`):
- **REST:** the tempo move wakes the delay: it rests in blocks 1..5 and runs from block 6 on (the wake is seen in block 5 and, by trial AL's rule for the guard, the effect rests that block and runs from the next). Its time follows NEVER's one block late: 1,502.8 at block 6 (NEVER's at 5), **1,785.4 at the burst against NEVER's 1,786.6**, 1,847.3 sixty blocks on against 1,848.2. **The first echo comes in the same block as NEVER's (57 after the burst).** The outputs are not bit for bit the same (a noise burst read 1.2 samples apart: max |diff| 0.023), as expected of a one-block-late glide.
- **WANDER** (120.0 and 120.05 BPM in turn from block 4, the float at 0x257E80 moving between them; resting): **the delay does not wake** in the 60 blocks.
- **STILL:** as on today's code: no wake, its output after the burst as before.
- NEVER: the same as today's code, block for block (time 1,786.6 at the burst).
- **The decode part PASS** on the trial's objects (selmap and digikit, `pass40-trialAT-decode.log`); **hwrules** (the skill's `new_violations` on the runner's section 7, `gate_hwrules.ranges()`): **0** violations, as on `rel/v121`.
- **The gate's step `fxrest` PASS on the trial**, all eleven checks (`pass40-trialAT-gate-fxrest.log`, 694 s): never at rest bit for bit stock's calls, at rest none runs, a burst wakes each in its own block, a moved setting wakes only its effect, the guard's holds (F68).

**Taken during this pass, by the build session's own reading of the sibling's handoff** (`fix/pass38` `8d7ac0e4` and `4afeefff`, 17:39 and 17:51 ET, for the build after v1.21-t1): `FX.TEMPO = 0x257E80`, the same 2^13 step against the last value that counted, written as `R2 = LSHIFT R2 BY -13; IF SZ JUMP` past the record's store instead of trial AT's conditional PASS (the same effect: R2 is 0 under the step, the difference over it). Its address and step are trial AT's, reached apart; its handoff to the sibling says the same of 0x2414DC (440.0 here, the master tune by its reading). The gate step `fxrest` gains three parts at rest (a tempo that stands, a 0.05 BPM wander, a jump to 90), 15 checks, the old code failing the jump. One nit: the jump's check is named "a new tempo wakes the delay, whose time follows it" but tests only that the delay runs from block 8 on; the time follows because the delay computes its target in its own call, which is what this scene measures (the time at the burst). **Checked with this pass's scene on `4afeefff`** (`docs/qa/data/pass40-fxrest-tempo-fixpass38.{log,json}`): REST, WANDER and STILL as for trial AT, and REST is trial AT's block for block (the delay's time, what ran, and its output after the burst bit for bit): the tempo move wakes it, it runs from block 6, 1,785.4 at the burst, the first echo in NEVER's block; the 0.05 BPM wander wakes nothing; STILL unchanged.

**Suggested fix (as it was before the build session's commits):** trial AT, or the sibling's (which watches 0x2414DC: worth checking there, since here that word is not the tempo). Gate: the scene's REST and STILL parts into step `fxrest` (a tempo move while resting must wake the delay, a wander of 0.05 BPM must not, and STILL must stay NEVER's bit for bit), failing on today's code as above. Optional: only the delay's record compares the tempo, so a tempo change does not wake the chorus and the reverb for a second each.

**The sibling firmware:** its handoff found it; its fix's address is the open question above.

### F94. The next build's "a refused write is tried again" counts refusals of every kind and forgets them only when a directory write succeeds: refusals spread over a session give up a later change at its first refusal, and two since the last directory write make a project switch drop a pending directory or slice-table write at once, without a word (function, low: by reading; `fix/pass38` `87f9bc20`, in no build; the sibling firmware's silent-save handoff, ported here)

**Code** (`link.c` on `fix/pass38`): `ed_refused()` counts every refusal in `ed_tries` (the directory, the long names, a bank's names, a slot's slice table) and gives the change up at 20, saying SAMPLE LIST NOT SAVED. `ed_tries = 0` is in one place only, the directory write's success. A long-name, bank-name or slice-table write that is refused and then taken on its retry 3 s later leaves its count standing. `smp_pl_idle` (a project switch waiting for the old pool) drops `dir_due` and `area_slot_due` whenever `ed_tries >= 2`, with no pop-up and no `smp_ed_given`.

**So:**
- Twenty refusals over a session, each of them retried and written, make the next refusal of anything the last: that change is given up at its first refusal.
- With two refusals already counted since the last directory write (even ones written on their retry), a project switch drops a waiting directory or slice-table write the first time `smp_pl_idle` finds it unwritten: after its first refusal (`edits_poll` holds 3 s), or before its first try while the loader runs (`edits_poll` returns at its top). Nothing is said, and the change is in RAM only. The intent ("a project switch gives it up at the second refusal") is two refusals of the write that waits.
- How likely: it needs a +Drive that refuses now and then and takes the retry, which is the case the change is for.

**Suggested fix:** `ed_tries = 0` after every write the +Drive takes (the long names', a bank's names', the slice table's, and the header), so it counts refusals in a row; the switch's drop said and counted as the 20-try give-up is. A scene: one refused slice-table write, taken on retry, then a refused directory write and a switch: the directory must be tried again, not dropped.

**The sibling firmware:** its retry code differs (the build session's reply to it says its `edits_poll` has no limit); worth a look whether its count is per kind.

### Not findings here

- **Q-D-59 (FLEX: NOTHING TO SAVE after recording, v1.16), read against the code:** `bn_save` says NOTHING TO SAVE for four reasons: no take in the playing half (the page's READY reads the same half: `rt_play` is only ever 0 since v0.49, so the two cannot disagree), a recording armed or running on the DSP (`rec_state` 1 or 2, which counts a RECORDER armed on a threshold or any FLEX buffer's take), no open slot in bank A's 0..122 (LOAD TO PROJECT fills the same slots first), or a refused save. The build session's `fix/pass38` `4face572` and `4d750adb` say which; nothing else found.
- **The sibling's 0x2414DC** is not the tempo on this firmware's runner (above): a question for the sibling's own runner, not a finding here.

### Where the findings stand

- **New this pass:** F93 (function, medium; measured, with a control; trial AT measured: the delay follows the new tempo, a 0.05 BPM wander wakes nothing, the decode part, hwrules and the gate's `fxrest` step pass), taken during the pass by the build session's own fix on `fix/pass38`, checked here; F94 (function, low; by reading, in code that is in no build yet).
- **Checked:** F90, F91, F92 right by reading, four residues (low or nit, above); F86 as the patch; F87 in part, the class measured as still passing, trial AU measured (it fails plate's two on `rel/v121` and the planted lines, passes `fix/pass38`); F89 right.
- **Waiting for a decision:** F73, F94, and F87's part 1 again (F88 deferred, F55 held, F84 part 3 "for later"). Two findings; the limit is eight.
- **Handoff:** the project doc `claude/HANDOFF-auditor-to-dn2mk2-pass-40-resting-delay-and-tempo-f93-trial-at-f87-class-f94-2026-12-29.md`.
- **Not run here:** `losttake`, `losttake0`, `recfail` on the fixed build (not published); F86's control on `fix/pass38`; F93 on a unit (a check is on the owner's page).

## Pass 41, 2026-12-29, 22:47 (the build session's pass-40 decisions read: F94, F92's place and trial AU taken as suggested, right; v1.21-t1's gate record read, nothing against the reuse rule; the new float Digibank (`fix/pass38` `6cddce99`, `15be8849`), asked for: the assembled code builds it right, from every kind of output, with a control; its memory is clear of stock's and of ours; the memory map's "stock inside our memory" check cannot see our DDR tables, the new bank among them (F95, trial AV with a control); the plate's power-on clear writes 8 KB past its last line (F96); every note swept for DDRW, DENS and WAVE against the guard's table: the two new figures are 2.3 % and 2.4 % under the costliest block, at the top octaves' crossfade notes, inside the guard's x 1.25; the build's own cost a block measured)

New since pass 40: the build session's reply (project doc, 12-29 21:20 ET): F93 on `fix/pass38` `4afeefff` (the nit on the jump's check for when the step is next edited); F87 part 1 taken as trial AU; F94 taken; F92's place taken; F92's `rs_gen` declined for now (the computer's LOAD can put another sample in the queued slot, which `bk_gen` stops and `smp_pl_switches` would not); F91's failed save's entry deferred until after the January 2 decision (emptying the slot takes the user's only playable copy this session), its nit with it; F88, F55, F84 part 3, F73 as before. **v1.21-t1 MOTION** cleared its gate (96 steps) at 19:54 ET and is published as a TEST build (sha `cf593272...`, `builds` `f49ccad7`), F93 among its known issues. `fix/pass38` to `d6bc19ac`: the float Digibank (`6cddce99`, `15be8849`, merged from `exp/dens-table`), `601cd394` (F94, F92's place, trial AU; `smp_lib_rx` without a jump table), `d6bc19ac` (the `notcopied` scene's refused-write hook put on once). Main `d63f1a7f` (v1.21-t1's notes). No `TAKEN-stability.md`; no firing message (the 22:47 schedule). The bench's QA page of 12-29 (Q-D-59, CPU readings on v1.16) has nothing new for this audit beyond pass 40's Q-D-59 note.

### Checked: F94, F92's place, trial AU (`fix/pass38` `601cd394`, `d6bc19ac`)

- **Trial AU, taken as the patch:** `decode_check`'s seven lines are `docs/qa/data/pass40-trialAU-decode-group7-rule.patch`'s, byte for byte. (The comprehension's own `k` does not shadow the loop's: Python 3 gives it its own scope, so `lines[k]` is the source line.) Not run again here: the build session reports the decode group passing with it on `../v122x2.syx`, and pass 40 measured it on `4afeefff` and with the planted lines.
- **F92's place, right:** lib.c's cmd 19 now answers 0xFFFFFFFF whenever no send of the computer's is open (`w_idx < 0 || w_own != 0`), and `w_at` only to the computer's own open send. That is pass 40's suggested line.
- **F94, right:** `ed_write()` wraps the three edit writes that had no reset (the long names, a bank's names, a slot's slice table and area) and sets `ed_tries = 0` when the +Drive takes one; the directory's own write already did. The 20-try give-up is `ed_giveup()`; `smp_pl_idle`'s drop now calls it when a directory or slice-table write is waiting, so the drop says SAMPLE LIST NOT SAVED and counts in `smp_ed_given`. The pop-up is called from `smp_pl_poll`, which runs in `smp_boot`'s loop (`link.c` 3412) as `edits_poll`'s own pop-ups do. `header_write` after an area write is not wrapped, but follows an `ed_write` that has just reset the count. So "in a row" now means refusals with no write taken between them, which is what the switch's rule needs.
- `smp_lib_rx` without a jump table (its table sat in `.text`, and the ColdFire check read its words as code): the same remedy as `rec.c`'s knob; right.
- `d6bc19ac`: one refused-write hook on `BLK_WRITE + 2` for all scenes, put on before the block is first translated. A harness change, read: it answers -1 only when a scene has set `wfail`, so the scenes before `notcopied` are unchanged.

### Checked: v1.21-t1's gate record (`builds` `test/v1.21-t1-MOTION/...gate.json`)

97 entries for the build `cf593272...`, every one PASS but the chunk at 0x47000000, "n/a" as before (the DSP's tables, data). 100 reuse notes, each "every file it read is byte-identical": the 25 SHARC parts from 12-28 (no DSP object has changed on `rel/v121` since), `sample link (ColdFire)` (losttake, losttake0) from 12-29 11:27, after `3c629bbb`, and `recorder: a save that fails` from 15:31; the unit tests, the runner's merge, DSP identity and the memory map ran fresh. Nothing found against the exact-reuse rule. `losttake`, `losttake0` and `recfail` were not run again here on the published build: the gate ran them on that file.

### Asked: the float Digibank (`fix/pass38` `6cddce99`, `15be8849`)

What changed: the Digibank build (`dpro._build_one`) writes each level word a second time, as a float (`_mirror`, `L.DIGIF` = DDR 0x82140000), and each level's crossfade partner as one float in a second half (`DIGIF_PARTNER`, 0x82180000..0x821C0000); DENS and DDRW read those, not the packed ints. Three things were looked at: whether the assembled code builds what the bench pokes, whether the memory is free, and what the guard now expects of the two machines (the next section).

**The build, as the assembled code runs it: right, from every kind of output (measured, with a control).** The runner's parts and the unit tests never run the assembled build: the parts start warm (`dpro.bench_words` pokes both banks, built by the Python model in run mode, the floats from `float_words`), and `test_dpro_cursor` runs `build` in run mode. The assembled build only runs on a unit (about 8,200 blocks at power-on). `scripts/audit_digif_build.py` sets the build's cursor to 11 places covering every kind of output (level 0; level 1, no partner; levels 2..8, a level word and a partner; pass 9, a partner only and then done; runs that cross a pass and a wave), poisons the float bank of every wave the run reaches with a NaN pattern, runs 6 blocks (48 outputs) of the assembled code in the runner on `fix/pass38` `d6bc19ac`, and holds every word: each float the outputs write must be the expected value (a level word as written, low byte 0, as `_mirror` sees it then; a finished word and a partner as `float_words`), every other float of those waves still poison, both banks' other words as the reference (the int bank word for word), and the cursor where 8 outputs a block put it.
- **`fix/pass38`: all 11 PASS** (`docs/qa/data/pass41-digif-build-fixpass38.{log,json}`): 12 to 168 floats due a run, every one right, no stray write, the int bank unchanged, the cursor right, (31, 9, 0) ending at (32, 0, 0).
- **The control:** the same script with `fix/pass38`'s Python and the DSP objects from before `6cddce99` (no `_mirror`): **all 11 FAIL**, every due float still poison, the int bank right (`pass41-digif-build-control-old-objects.log`).

**The memory: clear (by the map and by stock's code).** 0x82140000..0x821C0000 lies between the int bank (0x82080000..0x820C0000; the bench's own slot 0 at 0x82100000..0x82104000 is the bench's, not the unit's) and the P-I delay lines (0x82200000..0x82220000, the reviewed footprint); nothing of ours is inside it. Stock's DSP names no DDR address above 0x8052FBE0: of the 582 literals in 0x80000000..0x9FFFFFFF in the bench's stock database (`sharcdb`), the ones loaded into a register as a base are 0x80000000..0x8005912C, 0x80459388..0x804AD790 and 0x8052D790..0x8052FBE0 (the rest, 0x8F1..0x9FF, are 499 compute-field immediates with no destination register, none loaded into an I register). The bank is not cleared at load and needs no clearing: DENS and DDRW play only once the cursor says done (`dpro.ready`), and the level-0 partners, which no build writes, are never read (DENS's `y1` is 0 at the top level, so `alone()` runs).

**One difference from the int bank, not a finding:** any 32-bit pattern in the int bank reads as a finite fraction in -1..1; a float bank holding garbage can hold NaN, Inf or 1e38. A unit sees that only if the cursor says done while DDR does not hold the build (a soft reset that keeps L1's cursor while DDR lost bits). Every Monomachine and PERC voice block passes `out_guard` (+-8.0, a non-finite block zeroed and the voice restarted), so the worst is that track silent or clamped, never a NaN into stock's effects. The model's `inside()` (no limiter: "both words are whole fractions") now rests on the build having run, which the cursor rule already assumes.

### F95. The memory map's "stock wrote inside our memory" check covers the sample pool, REGION and L2 above stock's image, but none of our DDR tables or lines: a stock write into the new float bank (or the int bank, the Machinedrum and Monomachine tables, PERC's tables, the P-I lines, the plate, SMEAR) passes every part in a warm run (gate tooling, low: no such write is known; stock's DDR bases end at 0x8052FBE0; measured with a synthetic trace and trial AV)

**Code** (`scripts/sharc_memmap.py` on `fix/pass38`): `ours_by_address()` lists `dsp.REGION`, 0x20088400..0x20100000 and the pool (0x84000000 on). A word written by stock outside those is reported only as a clash, and `clash()` needs one of OUR objects to write the same word in the same trace. Our DDR tables are written by our code only in cold runs: in the warm runs most parts use, the bench pokes them (the harness's pokes are not traced), and our objects only read them; a stock write there is then an input to us, not a clash, and not "stock in our memory".

**Measured** (`--merge` on a synthetic trace, `docs/qa/data/pass41-memmap-synthetic-stock-writes.json`: one stock write each at 0x2DD700 (REGION), 0x8A400000 (the pool), 0x82080000 (the int bank), 0x82140000 (the float bank), 0x82200000 (a P-I line)): `fix/pass38`'s tool reports the first two only (`pass41-memmap-synthetic-fixpass38.log`). **Trial AV** (`pass41-trialAV-memmap-our-ddr.patch`, two spans in `ours_by_address`: PING's table at 0x81210000 through the guard's table, and 0x82000000..0x82800000, which holds every DDR table and line of ours and nothing of stock's or in the shared list) reports all five (`pass41-memmap-synthetic-trialAV.log`). **On a real part** (no false alarm): the runner's `mnm` part (every Monomachine machine, DENS and DDRW reading the float bank) traced with trial AV on `fix/pass38` `d6bc19ac`: the part PASS, no clash, nothing reported as stock in our memory; every DDR word stock touched lies in 0x80000020..0x8052DBC8. The trace reports NEW memory for perc (0x82141800..0x82141C00 and 0x8217F800..0x8217FE00: the float bank, 640 words, read only) and for fxrest (0x257E80, F93's tempo word): both new by design, for the build session's footprint review, which its worklog already plans (`pass41-memmap-mnm-trialAV.log`, `pass41-memmap-mnm-trialAV-summary.json`).

**Suggested fix:** trial AV, or the same spans from each object's own constants. A part trace is evidence, not proof (the tool's own words); the spans make it see what it is for.

**The sibling firmware:** if its memory map copies this tool, the same.

### F96. The plate's power-on clear writes 8 KB past its last line, and `dsp.PLATE_DDR_END` says its lines end 16 KB before they do (function, low: nothing of ours or stock's lies there today; the same clear in `plate.asm` on main (v1.16), `rel/v121` (v1.21-t1) and `fix/pass38`; by reading the generated code, and in the reviewed footprint)

**Code** (`plate.asm`, generated from `dnfw.plate.live`): the lines are laid out in DDR as the model lays them out, all 15 at their model offsets (`OFF`, `TOTAL` = 67,584 words), from 0x82690100; the five short lines (4,096 words) are used from L2 instead, so their DDR slots stay unused, and the last DDR line (the pre-delay, 16,384 words at 0x826C2100) ends at **0x826D2100**. A fresh instance clears 4,096 words a block while `clr < 0x10800` (67,584): its 17th chunk starts at 65,536 and clears to 69,632 words, **0x82690100..0x826D4100: the last 2,048 words (8 KB, 0x826D2100..0x826D4100) are past every line.** The model cannot show it: its buffer is `np.zeros(TOTAL)` and the slice stops at the end. `dsp.PLATE_DDR_END` = 0x826CE100 counts 63,488 words (the lines less the short ones), 16 KB short of the last line's end. The memmap footprint, `docs/memmap-footprint.json`, records plate to 0x826D4100: the trace saw the 17th chunk, and the review took it.

**So:** today the 8 KB past the plate is nothing's (SMEAR begins at 0x82700000), so nothing is wrong. But the map says the plate ends at 0x826CE100: a table placed "clear of the plate" by `PLATE_DDR_END` would lose its first 24 KB to the plate's clear at every power-on, and would read 16 KB of the pre-delay as its own.

**Suggested fix:** clear `min(CHUNK, TOTAL - clr)` (or a chunk that divides 67,584: 4,224 = 16 blocks), and `PLATE_DDR_END = PLATE_DDR + 0x100 + 4 x TOTAL` (0x826D2100), with the footprint's plate span cut to it at the next review. Or lay the DDR lines out without the short lines' slots, which also gives back 16 KB.

**The sibling firmware:** if it carries the plate, the same clear.

### Measured: the guard's figures for DDRW and DENS on the float bank, every note (`scripts/audit_cost_notes.py`)

`costs.py`'s HEAVIEST is what the guard expects of a voice from its first note (x 1.25). DDRW's figure had missed its crossfade until `15be8849` because the sweep did not land on the crossfade semitone; so every note 0..127 was swept here, on `fix/pass38` `d6bc19ac`, 4 blocks a note (the note on block 1), the gate's clock (`est`, audit_cost_blocks' clock, the nothing-playing blocks subtracted) (`docs/qa/data/pass41-costnotes-fixpass38.{log,json}`):

| machine, knobs | worst block | at note | HEAVIEST | x 1.25 | notes over HEAVIEST |
|---|---|---|---|---|---|
| DPRO-DDRW, all at 127 | 20,886 | 122 | 20,408 | 25,510 | 86, 98, 110, 122 (20,434..20,886) |
| DPRO-DDRW, defaults | 20,888 | 124 | 20,408 | 25,510 | 88, 100, 112, 124 |
| DPRO-DENS, all at 127 | 16,848 | 110 | 16,456 | 20,570 | 86, 98, 110 (16,540..16,848) |
| DPRO-DENS, defaults | 5,705 | 124 | 16,456 | | none |
| DPRO-WAVE, all at 127 | 8,616 | 99 | 8,632 | | none |

- DDRW's crossfade note costs the same in each octave from note 38 to 74 (20,406, the build session's 20,408), less below (14,206 at 2, 18,006 at 26) and a little more above (20,434 at 86 up to 20,886 at 122); off its crossfade at most 18,674 (note 127), 12,662 in the middle. On the fitted unit clock its worst is 18,581 (note 122).
- **Not a finding:** the two new figures are 2.3 % (DDRW) and 2.4 % (DENS) under the costliest block, at the top octaves' crossfade notes, which the measuring note (50 or 52) does not reach; with the guard's x 1.25 the expectation stays above every block measured. If the figure is meant as the worst block, DDRW's is 20,888 and DENS's 16,848. WAVE's holds. (WAVE's defaults and the other Monomachine machines were not swept this pass.)

### Measured: what the build costs a block while it runs

The build runs in PERC's entry every block from power-on until done, about 8,200 blocks (5.5 s). Its share a block (`scripts/audit_digif_cost.py`: the cursor held at one place, the same blocks with it done subtracted; `pass41-digif-build-cost-*.log`): passes 2..9 (a level word and a partner) **3,474** on `fix/pass38` against 2,882 with the objects before `6cddce99` (2,192 instructions against 1,852, 120 DDR accesses against 92); pass 0 2,162 against 2,034, pass 1 2,450 against 2,386. About 0.5 % of the unit's block, for 5.5 s after power-on: nothing to act on. `dpro.BUILD_PER_BLOCK`'s comment ("at most about 1,900 instructions") is now 2,192.

### Not findings here

- **The new float bank's garbage case** (above): bounded by `out_guard`.
- **F93's tempo word and the float bank as new memory** in the `mnm` part's trace: by design, the build session's review.

### Where the findings stand

- **New this pass:** F95 (gate tooling, low; synthetic trace, trial AV measured, no false alarm on the `mnm` part), F96 (function, low; by reading the generated code and the reviewed footprint; in every build with the plate, v1.16 included).
- **Checked:** F94, F92's place and trial AU, taken as suggested, right; v1.21-t1's gate record; the float Digibank: built right by the assembled code (11 places, with a control), its memory clear, the guard's figures covered, the build's cost small.
- **Waiting for a decision:** F95, F96, F73 (F88 deferred, F55 held, F84 part 3 for later, F91's two residues deferred to after January 2, F92's `rs_gen` declined). Three; the limit is eight.
- **Handoff:** the project doc `claude/HANDOFF-auditor-to-dn2mk2-pass-41-float-digibank-checked-f95-memmap-blind-to-our-ddr-f96-plate-clear-2026-12-30.md`.
- **Not run here:** `losttake`, `losttake0`, `recfail` on v1.21-t1's published build (the gate ran them on that file); `notcopied` part I (needs `fix/pass38`'s ColdFire build); WAVE's defaults and SID, VO-6, FM+ in the note sweep; the other memmap parts with trial AV.

## Pass 42, 2026-12-30, 16:47 (the build session's F95 and F96 read and checked: F95 as trial AV, the synthetic trace reported whole; F96 done another way, the clear's last 8 KB declared the plate's, right; the new fix for the tables' ready word kept over a restart (GitHub issue 11, `fix/ready0`) run start to end on the assembled code: exact, nothing decoded before the ColdFire's tables, its control 497 words wrong; the same "DDR is new at power-on" assumption looked for elsewhere: SMEAR's voice states outlive a restart (F98); and SMEAR's voice is the one voice of ours with no output guard: one non-finite word it reads reaches stock's track stage, which keeps it, and its grains keep a NaN for every later note (F97), measured, with the sample machine as control; trials AX (SMEAR's guard, ending the note) and AW (the states' first words cleared at power-on) measured: every scene clean, the gate's `smear` part and the hardware rules pass on the trial tree; the note sweep for SID and FM+)

New since pass 41: the build session's reply (project doc, 12-30, 02:19 ET, updated 13:05): F95 accepted, F96 accepted, both "deferred to the next sound-chip change", which came the same morning (`fix/ready0` `9b08c2af`: the ready word, F95, F96's first fix, the new HEAVIEST figures for DDRW and DENS, link16's `notcopied` and `dropload`; `f1d6017f` VERSION 1.22-t1; `86116f03`; `c7c08149`); F96's first fix (a clear of 4,224 words a block) failed guard scene F79 and was replaced (`fix/plateclear` `f653ceff`, 13:02). Its handoff to the sibling on the stale ready word, and the sibling's reply (covered there since 12-19, F91 there). v1.22-t1 (`v122t1b.syx`, from `fix/plateclear`) is in its step-by-step runs (the bench's worklog, 16:10); not gated. No `TAKEN-stability.md`; no firing message.

### Checked: F95 (`9b08c2af`)

`ours_by_address()` now lists 0x81210000..`WORST_DDR` + 0x1000 (0x81219000) and 0x82000000..0x82800000: trial AV's two spans. The synthetic trace of pass 41 (one stock write each in REGION, the pool, the int bank, the float bank and a P-I line) through `fix/plateclear`'s tool: **all five reported** as stock in our memory (`docs/qa/data/pass42-memmap-synthetic-plateclear.log`; `fix/pass38`'s reported two). SMEAR's voice states (0x82700000) lie inside the second span. Right.

### Checked: F96 (`f653ceff`)

The clear stays at 4,096 words a block (17 blocks); `PLATE_DDR_END` = 0x826D4100 = 0x82690100 + 4 x 69,632, the 17th chunk's end; `docs/plate-reverb.md` and the footprint (plate to 0x826D4100) agree; the unit test now asserts the clear's whole chunks against `PLATE_DDR_END`, `PLATE_DDR_END <= SMEAR_STATE_DDR` and the neighbours (`test_the_plate_reverb_places_overlap_nothing` passes here). Nothing else lies in 0x826D2100..0x826D4100. The second of my two suggestions, taken; the build session's reason for not taking the first (1,664 cycles in each of 16 blocks, F79's scene failing) is measured on its side. Right.

### Checked: the tables' ready word kept over a restart (`fix/ready0` `9b08c2af`, `c7c08149`; on `fix/plateclear`)

**By reading.** `rdy` is a scratch word the image loads as zero (the unit test's assertion; `step_map`'s new check that the image holds 0 and only the bench sets 1). `wr_perc` is entered every block by the block counter, and `table_fill` is its second call, after `exp2_fill`, on every block (`perc.program.program`): its first block clears the word. The ColdFire's READY chunk is the last range of the tables' load and goes only after every table chunk's `CMD_VERIFY` answer (`link.c` `next_range`, `L_VERIFY`), each a DSP block or more: it cannot land before the DSP's first block. SMEAR's stage, which also waits on the word, runs after PERC in the same block, so it never sees the old word either. The scratch word, `stale()`'s two stores and the compare cost a few instructions a block. **Asked of the sibling's idea** (zeros first from the ColdFire): not needed for this fault here; the build session's call to look again after the release is reasonable.

**Measured, start to end, on the assembled code** (`scripts/audit_ready_restart.py`, the runner's cold start, `docs/qa/data/pass42-ready-restart-plateclear.{log,json}`): R1, a restart: `rdy` 0, READY holding the magic, one bit of zpack flipped (word 40, bit 20); the ColdFire's own zpack and READY at block 5. READY is 0 after block 0, nothing is decoded in blocks 0..4, the decode runs blocks 5..53, and the 100,352 words equal the reference run's (R0, the bench's start) **word for word**. R1c, the control (`rdy` 1, as the code before the fix behaves): decodes from block 0 on the old zpack, **497 words wrong** at the end, though the good zpack arrived at block 5. The `voice` part's `stale_ready` run checks blocks 0 and 1; this is the rest of the sequence, the one a unit runs.

### Checked: link16's `notcopied` and `dropload` (`9b08c2af`)

H now saves and puts back the four words its made-up take changes; both `dropload` scenes now also need `place < 2 x nf` (the take placed inside the old sample's 2 x 262,144 bytes), without which the scene tests nothing. Right, by reading.

### F97. SMEAR's voice is the one voice of ours with no output guard: a non-finite word it reads goes to the track's buffer as it is, stock's track stage keeps it until the track's next note, and the grains' limiter keeps a NaN for every later note of the session (function, medium: a track's audio lost, the failure PERC's guard (v0.33) and the sample voices' (v1.05, Q-D-28) were added for; v1.20-t1 and v1.21-t1, the same SMEAR code as `fix/plateclear` `f653ceff` (v1.22-t1); measured in the runner, the sample machine on the same words as the control)

**Code** (`dnfw.smear.stage._track`, `dnfw.smear.program.emit_voice`): the voice's 32 samples are multiplied by LEV and copied to the track's buffer (`cp`, or `faded`); nothing clamps them or looks at their exponent. PERC's voices pass `perc.program.out_guard` and the sample voices `sampler.program.out_guard` (every sample to +-OUT_LIMIT; a non-finite one zeroes the block, ends the voice, and is recorded in BLOWN). The grains' limiter keeps a mean square in the voice's state (word 44, `G.MS`: MS = b MS + c x x) and its gain is MIN(RMS_CEIL x rsqrt(MS + eps), 1): one NaN sample makes MS NaN, and MS is cleared only by `fresh()`, when the state's first word is not STATE_MAGIC, which in a session it always is. A note (`trig`) resets the read point, the heads and the stretch, not the grains or the limiter. The glue's `entry_check` bounds base and frames and accepts format 0 (float32), so a float32 slot's words, or an int16 slot's read as float32 (the route Q-D-28's guard was built for: the format word read while the link rewrites the entry, here at the note's latch), are played as they are.

**Measured** (`scripts/audit_smear_poison.py` on `fix/plateclear` `f653ceff`, the runner's warm start as the gate's `smear` part; SMEAR on track 0 playing slot 40: float32, 6,000 frames, words 40..71 NaN, made clean at block 20; `docs/qa/data/pass42-smear-poison-plateclear.{log,json}`, `pass42-smear-poison-A1b-plateclear.*`, `pass42-smear-poison-A1r-plateclear.*`):

| scene | SMEAR's buffer non-finite | stock's amp stage, track 0, non-finite | |
|---|---|---|---|
| A1 PLAY (BLND 0), note at 1 | blocks 2, 3 (the read point passes the words) | blocks 2..39, the run's end | |
| A1b the same, a new note at 24 | blocks 2, 3 | blocks 2..24; finite from 25 | stock's stage clears at a note |
| A2 dense grains (BLND, DENS, OVLP 127), note at 1; slot clean at 20, a new note at 24 | blocks 19..39 | blocks 19..39 | MS NaN from 19 to the end: the new note on clean words is NaN too |
| A3, A1b control: ONESHOT on the same words | none | none | the sample voices' guard |
| A1r PLAY on words of 1e30 (v1.05's test value; Q-D-28's int16 read as float32 gave 190,000) | finite, 1e30 in blocks 2, 3 | finite: 3.3e28, 4.1e28, then 5.6e27 decaying to 4.1e27 at block 11 | |
| A1r control: ONESHOT on the same | 0.37 at most | 0.037 at most | held to +-OUT_LIMIT |

**So:** a finite runaway passes too: stock's stage rings at about 1e28 for as long as the run lasts. With PLAY, the two blocks' NaN stay in stock's track stage until the track's next note, and are sent meanwhile to whatever the track sends to (v0.33's incident: the delay and reverb keep a NaN until a restart; not measured here). With grains, SMEAR itself emits NaN on that track at every note after, for the rest of the session (and, with F98, after a restart that keeps DDR). The gate's `smear` part checks finiteness on its clean cases only.

**Suggested fix:** an output guard as the sample voices' (`sampler.program.out_guard`), on OUT after `emit_voice` inside the guard's `around()`: every sample to +-OUT_LIMIT; a non-finite one zeroes OUT, writes 0 to the voice's DDR state's first word (its next block starts fresh, the limiter with it) and ends the note, counted in BLOWN. **Trial AX**, measured below (ending the note matters: restarted, the voice reads the same words again). A gate case: A2's words, the buffer and stock's stage finite, the note after them sounding; its control without the guard must show A2's numbers.

**The sibling firmware:** SMEAR is its engine (0.62-t16): if its stage copies OUT unguarded, the same.

### F98. SMEAR's voice states outlive a restart: they live in DDR (0x82700000, 16 x 512 B) and are cleared only when their first word is not STATE_MAGIC, and nothing clears that word at power-on, the same assumption as the tables' ready word in GitHub issue 11. After a restart that keeps DDR, a voice resumes the old session's grains and limiter at its first note, and a NaN that F97 left is there again (function, low on its own; with F97, its NaN survives the restart that would otherwise end it; v1.20-t1, v1.21-t1, `fix/plateclear`; measured)

**Code:** `emit_voice`'s `fresh()` ("DDR is not cleared at power-on: the first use clears it"); `dsp.smear_layout` passes no `clears`; the boot stream's DDR spans are PERC's tables, the Machinedrum's tables and P-I lines, the pool's directory and the plate's header (`dsp.ddr_spans`), not SMEAR's states. The stage's power-on block (`stage.last`, its INIT word in L2, which loads as zero) runs once a power-on, after this session's READY, and before it no voice runs (frames 0).

**Measured** (the same script; a "restart" is the state poked into DDR before block 0):
- **C1:** voice 0's state as A2 left it (the magic, MS NaN), a clean slot, a note at block 1: SMEAR's buffer and stock's stage non-finite from block 1 to 15, the run's end. **C1z**, the same with the state's first word 0 (what a power-on clear leaves): finite, the note sounding (0.18 by block 13), as a cold start.
- **C2:** the state of a dense-grain note 12 blocks into a 6,000-frame sample, then a 1,500-frame sample and a note: every block 1..11 differs from the same with the first word 0. The kept voice starts at 0.08 in block 1 (the old limiter's gain; the cleared one is silent until block 4, its fade in); 7 old grains still play, 4 of them at frames 5,013..5,866 of the 1,500-frame slot: they read past its end (one size taken off a sample: for 5,866, three samples) whatever the pool holds there.

**Suggested fix:** clear the 16 first words at power-on: a zero span of 4 bytes at each `SMEAR_STATE_DDR + 512 t` in the boot stream (below 0x88000000, as the plate's header), or 16 stores of 0 in `stage.last` (which runs once a power-on, before any voice): **trial AW**, measured below. C1z is what either leaves.

**Related, by reading only (a question, not a finding):** banks B..D's pages (0x8BF00000 on, above what the boot stream may write) carry BANK_MAGIC, which the DSP trusts (`sampler.program.bank_count`); the ColdFire blanks the live pages only (`l_blank_m = live_pages()`). A page not live this session keeps the old session's magic and entries. `entry_check` bounds what they play (inside the pool, int16 or float32), so a sample voice plays old or other frames, guarded; SMEAR plays them unguarded (F97). Can a track reach a slot of a bank that is not live?

**The sibling firmware:** its reply of 12-30 says its SMEAR start "only clears its own words": if those include the voice states, it does not have this; if they are the stage's words only, the same.

### Read, no issue (the same assumption, elsewhere)

- **The Digibank build's cursor** (0x2E60C0..CC, F15's "nothing clears at load"): it now lies inside `ping.asm`'s span, whose padding loads zeros there, so the build starts again at every boot. (Had it kept a finished cursor, a build with the float bank flashed over one without would never have built it.)
- **The P-I delay lines** (0x82200000, a zero span in the boot stream; a slot that becomes PERC is reset with its lines), **the plate** (its header loads as zeros: every boot starts a fresh instance), **PERC's 2^x table** (`EXP2_READY` in L2, loaded as zero), **SMEAR's INIT** (L2, loaded as zero), **bank A's directory** (a span of the boot stream).

### Trial AW and AX, measured (F97, F98)

`docs/qa/data/pass42-trialAW-AX-smear-guard-and-poweron-clear.patch` (`dnfw.smear.stage`, 40 lines; `smear.asm` regenerated and assembled: 2,248 instructions, 10,186 of SMEAR's 10,752 bytes):
- **AX (F97):** `_out_guard` on OUT after `emit_voice`, in both the guard's `around()` and the model's path: every sample to +-OUT_LIMIT; a non-finite one zeroes OUT, writes 0 to the voice's DDR state's first word, and ends the note as `faded` ends a replaced one (the sample voice's `on` and the mailbox's latch to 0).
- **AW (F98):** the stage's power-on block (`last`) writes 0 to the 16 states' first words (16 stores).

**A first try of AX restarted the voice instead of ending it** (`pass42-smear-poison-trialAX-restart-first-try.log`): a SMEAR note loops until another replaces it, so the fresh voice read the same NaN words again: PLAY on them alternated 0.37 / silence every block until the words were made clean, a 750 Hz chop. The guard must end the note, as the sample voices' does.

**Measured** on the trial tree (`scripts/audit_smear_poison.py --only P`, `pass42-smear-poison-trialAWAX.{log,json}`; the kept state here is the magic with MS NaN, the rest 0):

| scene | build (`f653ceff`), from the scenes above | trial AW + AX |
|---|---|---|
| A2 dense grains on NaN words, clean at 20, a new note at 24 | non-finite 19..39, stock's stage too | finite throughout; block 19 zeroed, silent to 26, the note of 24 sounding from 27 (three blocks after its strike, as a note from a cold start) |
| A1 PLAY on NaN words | non-finite 2, 3; stock's stage 2..39 | finite; the note ended at block 2 (silent after, as ONESHOT's guard leaves a voice) |
| A1r PLAY on 1e30 words | 1e30 out; stock's stage at 4e27..4e28 | held to 8.0 (OUT_LIMIT); stock's stage 0.27, 0.33, then 0.04..0.07 |
| C1P a kept NaN state, the stage's power-on block run (INIT 0 at block 0) | (C1: non-finite 1..15) | finite, sounding as a cold start (0.18 by block 13): AW |
| C1 the same without the power-on block | non-finite 1..15 | finite, the same: AX alone catches the first block |

**The gate's `smear` part on the trial tree** (every case bit-exact against the model, its controls): **all 10 checks PASS** (637 s; `pass42-gate-smear-part-trialAWAX.log`), the crowd case included (SMEAR left out no block beside four TRX-CY and four ringing samples; its control left out four). The DSP hardware rules on the trial tree's section 7 (`scripts/audit_hwrules_tree.py`, as the gate's step on a build): **PASS**, 44,257 instructions in 44 ranges. The build's columns re-run on `f653ceff` with the same kept state (`pass42-smear-poison-P-build.{log,json}`): **C1P non-finite 1..15**: the build's power-on block clears nothing of the voices' (the control for AW); C1, A1, A2 as above. The guard costs a SMEAR voice about 230 instructions a block (32 samples x 7, and the loop).

### Measured: the note sweep for SID and FM+ (pass 41's list)

`scripts/audit_cost_notes.py` on `fix/plateclear`, every note 0..127, every knob at 127, 4 blocks a note, the gate's clock (`pass42-costnotes-sid-fm-plateclear.{log,json}`):

| machine | worst block | at note | HEAVIEST | notes over it |
|---|---|---|---|---|
| SID 6581 | 7,131 | 123..127 | 7,089 | 7 (121..127), at most 42 over (0.6 %) |
| FM+PAR | 14,113 | 123..127 | 14,105 | 11, at most 8 over |
| FM+DYN | 9,719 | 1, 4, 23, ... | 9,717 | 11, 2 over |
| FM+STAT | 9,630 | 77, 95, 123..127 | 9,626 | 29, 4 over |
| DPRO-WAVE, defaults | 8,525 | 104 | 8,632 | none |

All inside the guard's x 1.25 by far; not findings. If HEAVIEST is meant as the worst block: 7,131, 14,113, 9,719, 9,630. WAVE's defaults (`pass42-costnotes-wave-defaults-plateclear.*`) and its top (pass 41: 8,616) are under. Pass 41's list is done; VO-6's figure is a recorded choice (`costs.py`: note 108's, the first note above C8 up to 15,000 short, once).

### Where the findings stand

- **New this pass:** F97 (function, medium; measured, with a control; trial AX measured), F98 (function, low on its own; measured; trial AW measured, with the build as its control).
- **Checked:** F95, F96 as taken; the ready-word fix start to end on the assembled code (exact; control wrong); link16's two scenes; the new HEAVIEST figures in the built guard table.
- **Measured:** the note sweep for SID and FM+ (inside, a few cycles over HEAVIEST at most).
- **Waiting for a decision:** F97, F98, F73. Three; the limit is eight.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-42-smear-unguarded-f97-states-outlive-a-restart-f98-ready-word-checked-2026-12-30.md`.
- **Not run here:** the send effects after A1's NaN (the delay and reverb: v0.33's measurement stands); the trials through the rest of the gate (only `smear` and the hardware rules).

## Pass 43, 2026-12-30, 22:47 (nothing new from the build session; F97 measured into stock's send effects: one block of SMEAR's NaN, on a track that sends to nothing, leaves the chorus, the delay and the reverb returning NaN to the end of every run, the delay's FEEDBACK at 0 too; the plate's own guard keeps its core finite but not the reverb's return; the sample machine on the same words and trial AX clean; F97 raised to high. Pass 42's question on banks B..D answered by reading: a page the ColdFire does not count live is never blanked on the DSP, which still plays it (F99, low))

New since pass 42: nothing on main, `stab/*` or `fix/*` (`fix/plateclear` `f653ceff` the newest, checked in pass 42); no reply to pass 42, no `TAKEN-stability.md`, no firing message. The bench: v1.22-t1 (from `fix/plateclear`) still in its step-by-step runs (scenes, flex and 24 screen steps pass, the worklog of 12-30), not gated; the 12-30 assessment's Q-D-61 (the added machines silent after an update) taken with GitHub issue 11 (the ready word, checked start to end in pass 42), Q-D-62 shelved (nothing of the DSP's).

### F97, measured further: the NaN reaches all three send effects with no send at all, and stays in them for the session (severity raised from medium to high)

`scripts/audit_smear_sends.py` on `fix/plateclear` `f653ceff` (v1.22-t1's source): the runner's warm start, settled for 300 blocks with no note (the effects' settings in the frame as the runner's `fxrest` step's SET), then each scene from that state for 160 blocks: SMEAR on track 0 playing slot 40 (float32, 6,000 frames) with words 40..71 NaN, made clean at block 20, a new note at 24 (stock's track stage clears at a note). Per block, each effect's 64 input and output samples where the engine calls it and goes on (the places the `fxrest` step reads); the delay's two lines (2 x 524,288 words) at the end. `docs/qa/data/pass43-smear-sends-plateclear.{log,json}`.

**The sends are 0 in every scene.** The default sound sends nothing: a clean SMEAR note (DN, and the 10- and 12-block probes) reaches none of the effects' inputs, exactly 0.0, while track 0's amp stage gives 0.017..0.037. The words at `fxrest`'s `sends` (0x257A24, 0x2579D8, 0x25798C) are the targets the guard reads, not stock's audio gains: poked to 0.5 at PERC's entry every block they change nothing heard (so the JSON's scene names, "sends 0.5", say what was poked, not what was heard); frame indices 86..88 at 0x7F00 and stock's per-voice words at 0x254DB4, 0x254F74, 0x254BF4 neither (probes). A scene with a real send is not measured here.

| scene | SMEAR's buffer non-finite | stock's amp stage | chorus in / out | delay in / out | reverb in / out | the delay's lines at the end |
|---|---|---|---|---|---|---|
| D1 SMEAR PLAY on NaN words | blocks 2, 3 | 2..24 | 2..24 / **2..159** | 2..159 / **2..159** | 2..159 / **2..159** | **10,098 words non-finite** |
| D2 the same, the delay's FEEDBACK 0 | 2, 3 | 2..24 | 2..24 / 2..159 | 2..159 / 2..159 | 2..159 / 2..159 | 10,098 |
| D0 control: ONESHOT on the same words | none | none | none | none | none | 0 |
| DN control: SMEAR on clean words | none | none | none | none | none | 0 |

- **No send is needed.** The chorus's input is non-finite exactly while stock's track stage holds the NaN (2..24): the send mix multiplies the track by a gain of 0, and 0 x NaN is NaN. The delay's and the reverb's inputs stay non-finite after that, fed by the chorus's output through the effects' own sends (0 here, the same arithmetic).
- **The chorus keeps it:** its output is non-finite to the run's end, 135 blocks after its input was clean (its line is 40 blocks long), so a state of stock's chorus holds it; through it, the delay and the reverb. Every output sample of all three is non-finite from the 15th of block 2 on (10,098 of 10,112 in each). The delay's FEEDBACK at 0 changes nothing. `fxrest` runs all three every block from block 2 (a NaN is never under its floor, so they never rest again).
- **The plate:** a 40-block probe of D1 (`pass43-smear-sends-D1probe-plateclear.*`) reads the plate's own output (the 64 words the stock mix stage reads) finite throughout, its input guard at work (`test_plate_live`: a non-finite input sample taken as 0), while its input (the stock input stage's 32 samples, 0x80058778) is non-finite 3..39 and the reverb's return after the stock mix stage non-finite 2..39. The plate's guard does not keep the reverb's return finite: stock's input and mix stages carry the NaN around it.
- **Trial AX** (pass 42's patch, `pass42-trialAW-AX-smear-guard-and-poweron-clear.patch`, `smear.asm` regenerated: 2,248 instructions, 10,186 bytes, as pass 42): D1 and D2 for 40 blocks: SMEAR's buffer, stock's stage, every effect's input and output and the plate's input all finite; the note at 24 sounds as on the build (`pass43-smear-sends-D1-trialAX.*`).
- **Not run in the runner:** the master mix, where each effect's return is added to the main bus (at any MIX VOL, the same 0 x NaN). On a unit the outcome is v0.33's incident: every track silent until a restart. The sample voices' guard (v1.05, `sampler.program.out_guard`) was written for exactly this: "one such block reaches stock's delay, reverb and master chain, whose feedback keeps it until the DSP is reloaded".

**So:** one block of NaN from SMEAR, on any track and whatever its sends, leaves all three send effects returning NaN for the rest of the session, and by v0.33's incident every output silent until a restart. **Severity: function, high** (all audio lost until a power cycle; nothing that harms the unit). v1.20-t1 and v1.21-t1 (published test builds), and v1.22-t1's source. The routes on a unit, as pass 42: a float32 slot whose words are not finite; an int16 slot read as float32 while the link rewrites its entry (Q-D-28's route: a pair whose second sample is -128..-1 or 32,640..32,767 reads as a NaN or an infinity, so quiet int16 audio gives many); and the stale entries of F98 and F99. A float32 word large enough for stock's stage to overflow (A1r's 1e30 reached 4e28 there) gives an infinity, and 0 x infinity is NaN too.

**Suggested:** trial AX as pass 42 suggested, in v1.22-t1 before its gate (CLAUDE.md's exception for a crash-like failure: everything silent until a restart). A gate case: D1 on the gate's `smear` part (the three effects' outputs finite to the run's end, the chorus's above all), its control without the guard showing D1's rows. **Also possible, not measured:** `fxrest` already stands at all three calls and looks at each input's exponents for its rest test; zeroing a non-finite input sample there would keep every send effect finite whatever voice let a NaN out (ours or stock's), about 3 x 64 compares and selects a block. It would not reach the dry path (stock's track stage holds the NaN on the main bus until the track's next note), so it is beside AX, not instead of it.

**The sibling firmware:** SMEAR is its engine too (0.62-t16), and the send effects, their mix and the plate are the same there: if its SMEAR copies OUT unguarded, the same failure, the same measurement (its `fxrest` places are the stock ones).

### F99. Banks B..D's pages are blanked on the DSP only while the ColdFire counts them live; while it does not, the DSP still plays a bank's page from whatever DDR kept, and nothing on the DSP's side knows the bank is off (function, low: rare states; by reading; every build since v0.65, `fix/plateclear` included; pass 42's question)

**Code** (`csrc/sampler/link.c`, `pools.c`; `dnfw.sampler.program.bank_count`): the DSP trusts a page that carries BANK_MAGIC (`bank_count`), and its pages lie at BANK_AREA in the pool, above what the boot stream may write. The ColdFire blanks the DSP's pages at power-on's load and at a project switch, `l_blank_m = live_pages()`: only the pages `smp_bank_live` counts. A project switch blanks every page in the ColdFire's RAM first (`bl_restore` -> `bank_blank`: the magic, count 0), so in the ordinary case every page is live and the DSP's are blanked: **a project switch does not reach this.** `smp_bank_live(b)` is 0 for every b > 0 in three states, for the whole session:
1. `smp_bank_blocked`: one of bank A's recordings, made before v0.65, lies in the bank area (`banks_read`);
2. `smp_pl_clash(BANK_AREA, TABLE_AREA)`: another project's list names frames there (the same, in another project);
3. `!smp_dir_ok`: no pool image, or a header that does not check out (`header_read`); then nothing is blanked at all (`l_blank_m = dir_ok ? ... : 0`).

In those, the DSP's page keeps what DDR kept from before (a previous session's magic and entries, after a restart that kept DDR, or, in state 2, the previous project's pages after a switch), and a track whose SAMP word names that bank (a sound, kit or lock made while the bank was on; a sound loaded from another project) plays that old entry, where the UI shows no such bank. `entry_check` keeps it inside the pool; the frames it reads are wherever that entry pointed, which this session's loads may have filled with other samples (state 2), or the old ones (state 3, where nothing loads). A sample voice is guarded; SMEAR is not (F97).

**Why it is not just "blank every page":** a page that is not live may hold a recording's frames (states 1 and 2 are exactly that), so the ColdFire must not write it. **Suggested:** tell the DSP which banks are live: a mask word the ColdFire writes at every load, switch and power-on (also when there is no image: state 3 has no load), and `bank_count` returns -1 for a bank outside it; or the ColdFire sends SAMP OFF for a note whose bank is not live. A test: the `banks` part's "a page without its magic plays nothing" control, with the magic present and the bank off.

**The sibling firmware:** it reserves no banks B..D (its handoff of 12-26): does not apply.

### Where the findings stand

- **New this pass:** F99 (function, low; by reading). F97 measured into the send effects and raised to high (measured, with the sample machine and trial AX as controls).
- **Waiting for a decision:** F97, F98, F99, F73. Four; the limit is eight.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-URGENT-pass-43-f97-smear-nan-silences-the-send-effects-f99-bank-pages-2026-12-30.md`.
- **Not run here:** a scene with a real send (its gains were not found: the 1e30 runaway's loudness at the effects stays unmeasured); the master mix; the trial through the rest of the gate (pass 42 ran `smear` and the hardware rules on it).

## Pass 44, 2026-12-31, 16:47 (the build session's decisions on F97, F98, F99 read; F97 and F98 in v1.22-t1, published, its gate record read; the guard at the send effects' inputs (`rel/v123` `b7e0f4fb`, F97's second guard) attacked in the runner: it holds for every word that is no number, alone or in a burst, into a resting or a running effect, and changes nothing a sane input plays; a finite word of 3e38 still breaks the chorus for good (F100, the sibling's F174 measured on this firmware), and a finite 1e30 leaves it ringing at 1e27; the sibling's trial CE (one constant) measured here)

**New since pass 43:** the build session's reply (`claude/REPLY-dn2mk2-to-stability-auditor-pass-43-2026-12-31.md`, 03:30 ET) and its handoff of 15:09 ET (the project doc on the effects' input guard, 2026-12-31); the bench's `feedback/TAKEN-2026-12-31.md`. Decisions: **F97 taken** (trial AX, `fix/plateclear` `bebbd048` + `6aafa9b2`, four gate scenes with controls in the `smear` part); **F98 taken** (trial AW); D1 as a gate case **deferred**; the guard at `fxrest`'s inputs **taken** on `rel/v123` (`b7e0f4fb`, not released); **F99 deferred** (after the freeze); **F73 still deferred**. v1.22-t1 STEADY published as a TEST build (`builds` `1528fc95`, `main` `f612cfca`). `rel/v123` also carries `f55da7a8`/`26379669` (PERFORM by the target's own machine, Q-D-63), `c8b72179` (a sliced slot is no FLEX take, the sibling's find), `076e938f` (FLEX R.LEN by bars). Nothing new on `stab/*`.

### (a) The decisions checked

- **F97 and F98 in v1.22-t1.** The build session ran this auditor's own scenes on `6aafa9b2` (`scripts/audit_smear_sends.py`, the bench's `notes/data/2026-12-31-smear-sends-v122t1c.log`): D1 (32 NaN words) finite in the voice's buffer, stock's track stage, all three effects' inputs and outputs and the plate's input for all 160 blocks, no non-finite word in the delay's lines, the last peaks after the clean note equal to DN's. The same scene on `f653ceff` was non-finite to the end (pass 43). Read here; the log matches what pass 43's trial AX run gave. **Holds.**
- **v1.22-t1's gate record** (`test/v1.22-t1-STEADY/…gate.json`, sha256 `1992643f…`, the file's own): 97 gates, 96 PASS and one n/a (the ColdFire chunk at 0x47000000: data, never called). Every reused pass is dated after `6aafa9b2` (23:27 ET): the earliest is the `smear` part's own pass of 23:42; the DSP memory map ran fresh in the full run, after `c85d4f58` (its footprint, 13:31). The source has what the earlier passes asked for: the decode part's check of `MODE1`/`IMASK` moves (AU, `sharc_waverider_m5.py` line 537), `fxrest`'s tempo jump check (F93), F86's parcel rule (`sharc_memmap.py`) and its control script, `losttake`/`losttake0`/`notcopied` in the coupled scenes, `stale_ready` in the `voice` part. Nothing against the reuse rule.

### (b) The guard at the send effects' inputs, attacked (`rel/v123` `b7e0f4fb`)

**The code** (`scripts/gen_fxrest_asm.py`, at `wr_fx_iloud`): when the input scan finds an effect's input not silent (a word at 2^-25 or over; a NaN counts as loud, its float compare clears AZ and AN, the emulator's `flags._compare_flags_float` as the processor's manual), the largest |bits| of its 64 words is found, four a turn, and if it is 0x7F800000 or more each such word is made 0 before the effect is jumped to. 32 instructions; fxrest.asm is now 744 of its 1,024 bytes (280 left; `dsp.section7` asks for 64), so **the sibling's F174 first half (no room) does not apply here**. Its time falls between fxrest's two clock reads, so no effect's record counts it; the guard's `tail_limit` measures it as part of the stock's tail (TAIL is the measured stretch less our voices and the effects' records), held at its peak: counted, not left out. An input that is silent and an effect that is awake run without the guard, on words under 2^-25: nothing to catch there.

**Measured** (`scripts/audit_fx_guard.py`, new: step_fxrest's own `play` with rows of mine; BUILD is `b7e0f4fb`'s image, PLAIN the same image with stock's three calls back; settled 40 blocks with no input, the row at block 8 or 9, 40 blocks after; an output block is broken when one of its 64 words has an exponent of all ones; the delay's two lines, 2 x 524,288 words, scanned at the end. `docs/qa/data/pass44-fxguard-v123-b7e0f4fb.{log,json}`):

| one block of this in the inputs | BUILD: chorus / delay / reverb broken blocks | delay's lines, non-finite words | PLAIN (stock's calls) | delay's lines |
|---|---|---|---|---|
| step_fxrest's burst with its six bad words (NaN, sNaN, both infinities) | 0 / 0 / 0 | 0 | 32 / 32 / 32 (from block 9 to the end) | 1,988 |
| one quiet NaN, word 63 of the **chorus's** input, all three at rest | 0 / 0 / 0, **the silent run bit for bit** | 0 | 32 / 32 / 32 (from block 8) | 1,984 |
| the same into the **delay's** input alone | 0 / 0 / 0, the silent run bit for bit | 0 | 0 / 1 / 1 | **2** (it waits in the line) |
| the same into the **reverb's** input alone | 0 / 0 / 0, the silent run bit for bit | 0 | 0 / 0 / 1 | 0 |
| every word 1e30 | 0 / 0 / 0; **the chorus still 1.2e27 at the run's end, 38 blocks later** | 0 | the same, bit for bit | 0 |
| every word 1e36, 1e37, 1e38 | 0 / 0 / 0; the chorus 1.2e33, 1.2e34, 1.2e35 at the end | 0 | the same, bit for bit | 0 |
| **every word 3e38 (finite)** | **31 / 0 / 0: the chorus broken from block 17 (the 8th after) to the end** | 0 | 31 / 31 / 31 | 1,974 |
| every word 1e30, every block from block 8 on | 0 / 0 / 0 (chorus 5.7e27, reverb 3.0e24 at the end) | 0 | the same, bit for bit | 0 |
| every word 1e37, every block from block 8 on | 0 / 0 / 0 (chorus 5.7e34, reverb 3.0e31) | 0 | the same, bit for bit | 0 |
| the burst x 100 (a loud, sane input, peaks about 3) | 0 / 0 / 0 | 0 | **the same, bit for bit** | 0 |

- **What the build session's test covers, and more: holds.** Every word that is no number is stopped, also one alone in a resting effect's input (the effect wakes, runs on zeros, and plays the silent run bit for bit), and nothing reaches the delay's lines; a sane loud input plays exactly what stock's calls play. Without the guard a lone NaN into the delay leaves two non-finite words in its line, past the end of a 48-block run: the case that comes round at the delay's time (8,457..18,645 frames here), which a 40-block test does not see (the build's step reads outputs only).
- **The hole (F100 below):** a finite 3e38 for one block breaks the chorus eight blocks later and for good, as on the sibling's image; the guard at the delay's and the reverb's inputs keeps those two whole (stock's calls: all three). 1e38 does not break it: the edge is between 1e38 and 3e38 for one block on these settings.
- **Ringing:** a finite input the guard lets through rings in the chorus for a long time: one block of 1e30 leaves 1.2e27 at its output 38 blocks (51 ms) later, -58 dB, so by that slope about half a second before it is under 1.0 (extrapolated, not run). Finite, so no "broken" count sees it; on the main bus it is a full-scale blast. No voice of ours can send it (OUT_LIMIT 8.0), so this is the same latent case as F100.

### F100. The guard at the send effects' inputs stops only words that are no number; a finite 3e38 in the chorus's input for one block still breaks it for good, and a finite 1e30 leaves it ringing at full scale for about half a second (function, low: latent, no source known on this firmware; `rel/v123` `b7e0f4fb`; the sibling's F174, second half, measured here)

**Measured** (table above, `pass44-fxguard-v123-b7e0f4fb.*`): every word of all three inputs 3e38 for one block: the chorus broken from the 8th block after to the end of the run (31 of 48 blocks), on the build exactly as on stock's own calls; the delay and the reverb stay whole on the build (the guard at their inputs stops what the chorus sends them) and break on stock's calls, with 1,974 non-finite words left in the delay's lines. 1e38 does not break it; 1e30 to 1e38 leave the chorus's output 1e27 to 1e35 at the run's end. Sustained (1e30, 1e37 every block): finite, the same scale. So the guard's test ("an exponent of all ones") lets through the very block that does the harm: a voice that runs away passes through large finite values on its way to infinity.

**What could send such a word here:** nothing known. Every voice of ours holds its samples to +-8 (`perc.program.OUT_LIMIT`, v0.33; the sample voices' `out_guard`; SMEAR's since AX), stock's voices and the external inputs are near +-1, and sixteen tracks at +-8 and both inputs at +-1, at a send of 1, sum to 130 if stock's track stage adds no gain. What the guard cannot see: stock's per-track stage (filter, overdrive) on a sane block, a stock voice fed a parameter word out of its range. Hence latent. Its cost if it ever happens is the worst a send effect can do short of a crash: no chorus until power-off (and, on the build, a chorus that rings at 1e27 for half a second first, a full-scale blast on the main bus).

**Suggested: the sibling's trial CE, one constant** (`docs/qa/data/pass44-trialCE-fxrest.patch`): `R8 = 0x49800000` (2^20) where `gen_fxrest_asm.py` has `0x7f800000`. The same two loops then stop every word whose |bits| are 2^20's or more: every NaN and infinity (their bits are larger: the compare is of |bits|, which orders as |x| for floats) and every finite word no voice of this firmware can send (2^20 is about 8,000 times the 130 above, room for any gain stock's track stage adds, and some 1e32 times under where the chorus breaks). No instruction more: fxrest.asm stays 172 instructions, 744 bytes; the object differs from `b7e0f4fb`'s in one byte (0x7f -> 0x49, byte 594); `gen_waverider_sharc.py --assemble` changes no other object; the hardware rules (`audit_hwrules_tree.py`) pass on both trees, 44,304 instructions in 44 ranges.

**Applies to the sibling firmware:** it is its F174 (found there first, its report 98, 15:36 ET today), with its own room problem (no room in its fxrest) that this firmware does not have (280 bytes left).

**Trial CE measured** (`scripts/audit_fx_guard.py` on a scratch tree, `b7e0f4fb` with the patch, `gen_fxrest_asm.py` then `gen_waverider_sharc.py --assemble`; the same rows, settling and controls; `docs/qa/data/pass44-fxguard-trialCE.{log,json}`):

| one block of this in the inputs (unless "every block") | trial CE: chorus / delay / reverb broken | its output at the end | stock's calls |
|---|---|---|---|
| the six bad words in the burst; one NaN alone into each effect at rest | 0 / 0 / 0; the alone rows the silent run bit for bit | as `b7e0f4fb` | broken as above |
| **every word 3e38** | **0 / 0 / 0, silent**, no bad word in the delay's lines | 0 | 31 / 31 / 31, 1,974 in the lines |
| every word 2e6 (over 2^20) | 0 / 0 / 0: the block was made zeros | 0 | finite, the chorus 2,470 at the end |
| every word 5e5 (under 2^20) | 0 / 0 / 0, **bit for bit stock's calls** | chorus 618, reverb 2.9 | the same |
| every word 1e30, every block from block 8 on | 0 / 0 / 0, silent | 0 | finite, the chorus 5.7e27 |
| the burst x 100; the burst x 1e5 (peaks about 3, about 3,000) | 0 / 0 / 0, **bit for bit stock's calls** | chorus 0.39, reverb 14.6 (x 1e5) | the same |

So CE closes F100's hole and the ringing at no cost in code, and a loud input up to half of 2^20 plays exactly as stock's calls play it. The runner's own `fxrest` step on the trial tree (`--steps fxrest`, 800 s, `docs/qa/data/pass44-fxrest-step-trialCE.log`): **all 16 checks PASS**, the build session's two new ones among them (its six bad words: no output broken, bit for bit the run with zeros there; stock's calls still broken at the end), and the guard's time checks (F68).

**A gate case for it** (the runner's `fxrest` step, beside the build session's two checks): one NaN alone into each effect at rest is the silent run bit for bit; 3e38 in all three inputs for one block breaks no block and leaves no bad word in the delay's lines; control: stock's calls (all three broken), and for the 3e38 row `b7e0f4fb`'s constant (the chorus broken). The delay's lines are where a bad word waits past a 40-block run (stock's calls, a NaN into the delay alone: 2 words in its line at the end, after one broken block).

### Where the findings stand

- **New this pass:** F100 (function, low; measured, with stock's calls and the build's constant as controls; trial CE measured with the runner's own `fxrest` step).
- **Waiting for a decision:** F100. **Deferred:** F99 (after the freeze), F73. One undecided; the limit is eight.
- **Not run here:** a real send (stock's send gains still not found, pass 43's trap); the master mix (the dry path, which neither guard covers); the delay's line coming round with a bad word in it (thousands of blocks); anything on a unit.

## Pass 45, 2026-12-31, 22:47 (`rel/v123` read to `b496bff1`, v1.23-t1's tree under its gate: F100 taken as trial CE with four checks in the runner's `fxrest` step, the guard's zero rewritten as a conditional compute, F73 taken (PARK's plain sum in words of its own), F99 taken (the ColdFire tells the DSP which banks are off), F91's residue taken (a take whose save failed left out of the +Drive's directory); the last measured in the ColdFire emulator: it holds only until the next take is saved, and it names the slot it leaves out by the failed take's place alone, so another take in that slot at that place, another project's after a switch, is left out of the +Drive's page and of that project's list and is gone at the next power-on (F101))

**New since pass 44:** no reply document to pass 44; the decisions are in the commits and the bench's worklog (`notes/WORKLOG-2026-12-31.md`, 16:45 to 21:10 ET) and the 21:10 update of the effects-guard handoff. `rel/v123` (= `fix/held123`) moved `b7e0f4fb` -> `b496bff1`: `d9139551` (Q-D-64, the stereo slot handover; F73; F99; F91's residue), `e135b0e6` (link16 `losttake` cases G and H with controls), `40bb7517` (a test: SMEAR only reads the banks-off word), `ddea2c52` (fxrest's zero as a conditional compute: the decode part refused `IF GE R2 = R0;`), `b496bff1` (F100: trial CE, with checks and control). The build from `b496bff1` is `7ae0bf5e` (rebuilt here from the tree, `dnfw mods apply`: the same sha256 as the worklog's). v1.23-t1 is in its gate (the worklog: every step run so far on `d9a2e40e` passed; F100 taken before the coupled families, so its sound steps start again). Nothing new on `stab/*`.

### (a) The decisions checked

- **F100, trial CE (`b496bff1`).** `gen_fxrest_asm.py` and `fxrest.asm`: `R8 = 0x49800000` where it was `0x7f800000`, nothing else in the code; `docs/fx-rest.md` says why. The four new checks in `step_fxrest` read: 3e38 in every word of all three inputs plays what zeros play, bit for bit, and breaks no block; its control (stock's calls) leaves the chorus broken at the end; 5e5 gets through (its chorus output differs from the zeros run); one NaN alone into each resting effect wakes only that effect and plays the silent run bit for bit. The control this pass measured for the constant (pass 44: `b7e0f4fb`'s constant leaves the chorus broken on 3e38) is not in the step, but the step's own 3e38 check fails on it by that measurement. A nit: "5e5 goes through" is checked as "differs from zeros"; pass 44's stronger form (bit for bit stock's calls) would also catch a guard that took part of the block. **The runner's `fxrest` step on `b496bff1` here** (`--steps fxrest`, pypy, 1,051 s; `docs/qa/data/pass45-fxrest-step-b496bff1.log`): **all 20 checks PASS**, the four new ones among them; blocks not finite: the build 0 / 0 / 0 for the six bad words and for 3e38, stock's calls broken to the last block in both. **Holds.**
- **The zero as a conditional compute (`ddea2c52`).** `IF GE R2 = R2 - R2;` is a fixed-point subtract: 0 whatever the bits (a NaN's too), no overflow, so ALU saturation cannot touch it; the flags it sets are overwritten by `R12 = R12 - 1` before the loop's `IF NE`. Right. The lesson in the worklog (an `.asm` change runs `decode+map+voice+guard` first) is the right order.
- **F73 (`d9139551`).** `gen_park_asm.py`: the plain sum goes to a word of its own, `PLAIN = S + 0xC0` (16 words, `0x200b90c0..0x200b90fc`), between the 16 words of saved registers (`S + 0x80..0xbc`: 14 registers and two more) and `PST` (`S + 0x100`); zeroed with the rest at the magic's power-on block; `R1` (free from there to `wr_ps_kept`) holds plain-now XOR plain-then, `R10` turned-now XOR turned-then, and their OR sets the flags for `IF EQ`. So a page that moves in one value always moves the plain sum (a 16-bit change in one half of one 32-bit word cannot be a multiple of 2^32), and two slots that trade values are left to the turned sum, as before F73 (F128, F132). The gate scene (`park_blind`) searches slot 49 for a value v1.22's combined word did not see, fails the step if there is none, and plays it while parked: it checks the scene exists as well as the fix. **Holds.** The runner's `park` step on `b496bff1` here (1,537 s; `docs/qa/data/pass45-park-step-b496bff1.log`): 6 PASS; F73's scene: 16,512 at slot 49 is a value v1.22's word did not see, and moved to it while parked the voice wakes on that block (parked 19..27, the move at 28), its next note 1e-33 from the unparked one's. The memory map's baseline is to learn the 16 words (the worklog says so).
- **F99 (`d9139551`, `e135b0e6`, `40bb7517`).** The ColdFire (`link.c` `banks_tell`, from `smp_boot`'s poll) sends `CMD_BANKS` (11) with bit b-1 for each of banks B..D that `smp_bank_live` does not count live, looked at every 375 periods, only when it changed, only 2 s after the last command and never beside a take or a save; the DSP keeps it in `ST.BKOFF = HOT + 0x1FC` (asserted under `SAVE_IN`; zero at load, so a power-on plays as before until told), and `bank_count` gives such a bank -1 (nothing plays); SMEAR reads the word and the test checks it never writes it. Link16 case H: off, told once; still, not told again; on, told. **Holds** for what F99 asked. Two notes, no finding: a `CMD_BANKS` lost on the link is never sent again (the ColdFire records it as sent when queued; the queue drops its oldest only past 8 and `banks_tell` waits 2 s of quiet, so a loss needs the link itself); and a bank that comes back on plays nothing until the next look after 2 s of quiet (a project switch, or an older recording deleted from the banks' room). `HOT + 0x1F0..0x1FC` are new DSP words (STOW, STOWN, STXF, BKOFF), in the memory map's baseline per the worklog.
- **F91's residue 1 (`d9139551`):** measured, F101 below.

### F101. The take whose save failed is left out of the +Drive's directory only until the next take is saved; and the slot it leaves out is found by the failed take's place alone, so after a project switch (also one that cuts a save still running) the new project's own saved take in that slot at that place is left out of the +Drive's page and of that project's list, and is gone at the next power-on (data, medium; `rel/v123` `b496bff1`, v1.23-t1 under its gate; not in any published build; measured in the ColdFire emulator with a control)

**The code** (`link.c`, v1.23): `s_unsaved` is one slot, with the take's place, length and format in `s_place`, `s_frames`, `s_fmt`. `smp_save_recording` sets it at a save's start; a successful save clears it just before its own directory write; a failed one sets it again. `dir_page()` (every directory write, and `header_write`'s sum) and `pools.c` `snapshot()` (the project's list) copy the page and call `smp_pl_drop_unsaved`, which empties slot `s_unsaved`'s entry and name whenever that slot's entry **starts anywhere inside** `[REC_OFFSET + s_place, + s_frames x frame bytes)`. Nothing clears `s_unsaved` when the pool's directory is replaced: `pools.c` `apply()` (a project switch: the new project's directory copied into DIR, then `smp_pl_dir_commit`), `smp_rx`'s pool send (BEGIN/END/FORGET), or `smp_pl_idle(1)`, which a switch calls after six seconds and which ends a save still running (`sstate = 0`, `smp_saved = -1`, `s_unsaved` left on that save's slot).

**Measured** (`scripts/audit_drop_scenario.py`: the gate's `link16` `losttake` set-up on `7ae0bf5e`, its part A, then these steps; a save fails as in case F, the emulated DSP answering no SEND; the +Drive's page read from the emulated disk; `auditdrop0` is the control, `smp_unsaved_out = 0`, v1.22's writes; `docs/qa/data/pass45-auditdrop-run2.log`, all four steps; `pass45-auditdrop.log`, a first run of steps 1..3 without step 1's page write, the same results; the scenario's code `pass45-auditdrop-scenario.diff`):

| step | the build (`b496bff1`) | the control (v1.22's writes) |
|---|---|---|
| 1. a save fails in the recorder's slot (slot 1, 20,000 frames at 2 MB); a rename of another slot writes the page | the page does not name slot 1 (the fix) | names it (`0x8a200000`, 20,000 frames) |
| 2. the next take, slot 2, saved whole (at 6 MB) | **the page names slot 1 again**: `0x8a200000`, 20,000 frames, never written | the same |
| 3. another save fails (slot 3, at 10 MB); then, as `apply()` leaves a switch, the directory holds another project's take in slot 3 at that place (12,000 frames, saved), and `smp_pl_dir_commit` | **slot 3 is empty on the +Drive's page**; `smp_pl_drop_unsaved` on a copy (what `snapshot()` writes into the project's list) empties it too; the image reads back whole (header and page agree) and the slot is empty after that power-on read | slot 3 written: `0x8aa00000`, 12,000 frames; in the list copy; there after the read |
| 4. a save under way (the recorder's next slot, at 14 MB) ended by the switch's `smp_pl_idle(1)` (`smp_saved` -1); then the next project's take in that slot at that place (9,000 frames), `smp_pl_dir_commit` | **the slot is empty on the page** | written: `0x8ae00000`, 9,000 frames |

So: (1) with a failed take in RAM, the fix holds only while no other take is saved: the next successful save writes DIR as it is and names the failed take's frames, which the +Drive never got (after a power-on the slot plays what the image holds there: zeros or an older take); two failures in a row do the same on the next directory write (by reading: the second failure takes `s_unsaved`). (2) After a switch, the one slot remembered applies to the new project: any take of it in that slot whose frames start inside the failed (or cut) take's stretch is left out of the +Drive's page, and `snapshot()` leaves it out of that project's own list, so the next power-on (the page's header and sum agree, it reads back whole) has no such take. **That is a saved take lost** in a project the failure never touched.

**How likely:** each project's first take goes to the first empty slot and the start of the recordings' area (`smp_rec_place`: the largest free stretch, candidates from 0), so two projects' first takes share slot and place often. The cut save needs only a project load within six seconds of the end of a take whose save has not finished (a long take, or a stereo one); the failed save needs the +Drive to refuse a write (rare, and the reason F91 exists). Steps 3 and 4 model the switch's last two steps directly (DIR replaced, then `smp_pl_dir_commit`, as `apply()` does after copying `W_DIR`), not the whole switch through the OS's LOAD; step 4 adds the switch's own force on a save still running. The run's one emulator fault record (`smp_pl_boot` + 0x54 writes 0x47282000, unmapped in this set-up) is pools' boot from the snapshot, before these steps, in both runs.

**Also, by reading, not measured:**
- `dir_page()` copies into `STAGE(1)`, the save's own stage (the window the DSP sends back and `image_write` writes). `edits_poll` and the save's own directory write are safe (the first waits for `sstate` 0, the second clears `s_unsaved` first), but `smp_rx`'s pool BEGIN (`header_write(0)`) and FORGET do not wait for a save, so a computer's pool send during a save's window writes the directory page's bytes into that window of the take, and its normalising peak.
- The superblock's sums (`pools.c` `sb_dirsum`, `sb_tdirsum`) are of DIR in RAM, the image's page is now of DIR without the failed take: after a failed save every power-on takes boot case 6 (the image newer than its owner's list: `write_owner`, which then writes the page as the list; benign alone), and with step 3's drop a power cut in the middle of a switch no longer finds `imgsum == sb_tdirsum`, so the new pool is read as the old owner's newest and written as its list.

**Suggested: trial AY** (three parts; `docs/qa/data/pass45-trialAY.patch`, `link.c` and `pools.c`, 74 lines in, 15 out; measured below): (1) remember each failed take by its whole 16-byte entry and its slot, several of them (a ring of 8 is ample), and drop a slot only while its entry is **exactly** that entry; a successful save removes only its own slot (and `rs_poll` skips every one of them, not only `s_unsaved`); (2) forget them all whenever DIR is replaced wholesale: `apply()` before `smp_pl_dir_commit`, `smp_rx`'s BEGIN, END and FORGET, the power-on read; (3) `dir_page()`'s copy in a buffer of its own, or `smp_rx`'s BEGIN/FORGET refused while `sstate` is not 0 (the computer's tool tries again). **If v1.23-t1 cannot wait for it:** `smp_unsaved_out = 0` is one word and is the control the gate already has: v1.22's writes, F91's residue as it was (a failed take named on the +Drive, low), none of this finding's losses. A gate case: this scenario's four steps, with the control.

**Trial AY measured** (a scratch tree, `b496bff1` with the patch, `gen_waverider_code.py` (91 edits; replays byte for byte), `dnfw mods apply`: build `f46d9fba`; the same scenario; `docs/qa/data/pass45-auditdrop-trialAY.log`): every fact true, **every fault false**: after the next take the page still leaves slot 1 out (its entry in the ring); the other project's take in slot 3 (12,000 frames: not the failed take's entry) is written, in the list copy, and there after the power-on read; step 4's take (9,000 frames) is written. What this scenario does not reach: part 2 (the ring forgotten at `apply()`, BEGIN, END, FORGET: it calls `smp_pl_dir_commit` itself, not `apply()`), so a take of another project with *exactly* the failed take's entry (the same place, length, rate and format: two fixed-length takes at one tempo) is covered by part 2 alone, by reading; and part 3 (BEGIN/FORGET/END refused while `sstate`). The gate's own `losttake` on the trial build (cases A..H, with G's control; same log): **ok**, every fact true (G: the failed take left out, its control names it, another sample in that slot since written; H), every fault false.

**Applies to the sibling firmware** if it took the same residue fix (its `link.c`/`pools.c` are the same lineage): the same three points to check.

### Where the findings stand

- **New this pass:** F101 (data, medium; measured with a control; trial AY measured).
- **Taken and checked:** F100 (trial CE: holds, the runner's step 20 PASS), F73 (holds by reading), F99 (holds by reading, two notes). **Waiting for a decision:** F101. One undecided; the limit is eight.
- **A lead, not traced:** run 2's emulator summary records one instruction fetch from unmapped `0x6609e00` (a jump to nowhere). It follows the one call run 2 adds before step 2: `smp_name_set(0, "RENAMED")`, a rename of slot 0, whose take has a RECORDED copy and long name, with slot 1's failed take in RAM. Without that call (the same four steps, `pass45-auditdrop-variants.log`) and in the gate's own `losttake` alone on `7ae0bf5e` (whose case G renames the failed slot itself) there is none; trial AY's run, which has the call, has it too. So it is the rename or the harness around it (the meta block's write, `meta_due`), not F101's steps. Next: that call alone, with `--regs-last`, on `7ae0bf5e` and v1.22-t1's build.
- **Not run here:** a whole project switch through the OS's LOAD with a failed or cut save (steps 3 and 4 model `apply()`'s last two steps); the pool send from a computer during a save (F101's `STAGE(1)` point); Q-D-64's stereo slot handover beyond reading its gate step (`sthand`); the memory map with the new DSP words; anything on a unit.

## Pass 46, 2027-01-01, 16:47 (F101 taken as trial AY and published in v1.23-t1: the build is the trial's, byte for byte; the build session's answer to the rename lead checked in the emulator: the harness's cause is right, its "nothing is recorded" is not: every audio interrupt the ColdFire harness enters through `guest_call(ISR)` ends in the firmware's own exception handler, and no step that enters it that way reads the fault reports (F102); the 2.0 candidate's tree, `rel/mono`, read)

**New since pass 45:** the reply `claude/REPLY-dn2mk2-to-auditor-and-rift-f101-taken-2027-01-01.md` (F101 taken; the rename lead traced to the harness); `rel/v123` `b496bff1` -> `cb530b9c`: `719ca5f5` (F101, trial AY), `496f5cdf` and `a2db28c7` (the gate's `reclive`), `da44256d` (the memory map reviewed), `cb530b9c` (v1.23-t1 WIDE, TEST build, CLEARED TO FLASH 2027-01-01, published); `fix/entryfmt` `58e890da` with its control `ctl/entryfmt` `68341abc` (a slot's format is byte 12 alone; the power-on sum is the page's as written); `rel/mono` (v1.24, the 2.0 release candidate's trial: the same source with `SM.STEREO 0`, `SM.USB_MULTI 0`, ten commits to `7ee5d503`, not gated); the plan `claude/PLAN-dn2mk2-2.0-finish-line-2027-01-01.md` (line 7: one audit pass over the candidate with nothing new that could harm a unit, crash or lose work). Nothing new on `stab/*`.

### (a) The decisions checked

- **F101, trial AY (`719ca5f5`).** `link.c`'s diff against pass 45's `pass45-trialAY.patch`, line for line: the same code, the ring renamed `smp_uns_slot` and exported (the gate reads it), comments reworded; `pools.c` the same. The build from `cb530b9c` rebuilt here (`dnfw mods apply`): **`f46d9fba...`, the published v1.23-t1's sha256 and the build pass 45 measured trial AY on** (every fault of F101's four steps false, the gate's own `losttake` ok). The gate's cases I2..I5 (`emu_waverider_menu.py`) read: steps 2, 3 and 4 as pass 45 ran them, BEGIN/FORGET/END refused during a save, the same-entry case (I5) left out until `smp_unsaved_forget`; `emu_pools.py` 15: a real LOAD forgets the ring, its control kept until then. **Holds.** v1.23-t1's gate record read: every reuse is of a pass after `b496bff1` (the earliest `decode,map,voice,guard` at 2026-12-31 21:06); the ColdFire steps that read link.c after `719ca5f5` (link16 01:26, pools 01:33, recfail 01:48); the memory map run, not reused.
- **The rename lead (pass 45), the build session's answer:** the cause is right, one claim is not. `period()` calls `guest_call(ISR)`, which writes `[SENTINEL][args...]` at SP and starts at stock's audio interrupt `0x40025E36`; it ends in `rte` (`0x40027BC6`), which on the ColdFire pops a format/SR long and then the PC: the format long is the sentinel (`0x46A20400`, SR `0x0400`), the PC the long above it, whatever an earlier call left there as its first argument (`smp_hi` = `0x6609e00` after `smp_pl_dir_commit(smp_hi)` in pass 45's run). But "mostly it is 0, which is mapped, so nothing is recorded" is not what happens: F102.

### F102. The ColdFire harness enters stock's audio interrupt with no exception frame: after every period of link16, pools and banks, and after every `frame:` step, the `rte` lands on a stale word, the firmware's own exception handler runs and its fault is recorded; none of these steps reads the fault reports, so a real exception in them passes the gate (gate, medium; the harness since `period()`, every build; no firmware code involved)

**Measured** (`scripts/audit_emu_rte.py`: a copy of `emu_waverider_menu.py` with a hook on `ISR_RTE`, a block hook to the call's return, a write hook in that window and SR around each ISR call; trial AZ in the same copy; v1.23-t1's build `f46d9fba`, rebuilt here; the gate's `EMU_ENV`; summary `docs/qa/data/pass46-isr-rte-trace.json`):

| run | ISR calls | the PC `rte` popped | then | fault reports in the step's JSON | the step |
|---|---|---|---|---|---|
| link16 `save`, the gate's entry | 70 | `0x28` (61), `0` (9): the low page's zeros | ORI.B, an illegal instruction on the ColdFire: vector 4, stock's default handler `0x40001252`, its fault print `0x4011EA6A` (262 bytes to the UART at `0xEC07000C`), and 2,230 to 2,254 blocks later a return that happens to pop the sentinel | **70, all vector 4** | ok |
| link16 `save`, trial AZ | 70 | the sentinel | nothing (0 blocks) | 0 | ok, the same figures |
| the arp on MIDI tracks (the gate's `midi_arp` run: `frame:p`, `p2`, `r`), the gate's entry | 3 | `0x42110970`, a word in the kit's RAM an earlier call left | the same handler path (illegal there too); SR `0x2000` before the first, **`0x2700` after it and for the rest of the run** (every interrupt level masked); `frame:`'s own count "isr_instructions" 56,165 / 56,034 / 56,476 | 3, vector 4 | passes |
| the same, trial AZ | 3 | the sentinel | nothing; SR `0x2000` kept; 49,184 / 46,915 / 47,357 instructions | 0 | the same counts (voice starter 2, key gate 2, MIDI-record hook 1, sender 0), the same machine words |
| link16 `losttake`, `pools`, `banks`, the gate's entry (the gate's own `emu_waverider_menu.py`, one process) | every period | slot numbers (`4` 29,716, `5`, `6`, `8`, ...), `0`, `0x446CABF0` (RAM), `0x7413A00` (unmapped), `0x46A21400` (the harness's own name buffer, above the sentinel) | the same handler path; at `0x46A21400` a line-F word (vector 11) | **losttake 96,101; pools 23,915 (315 of them vector 11); banks 1,997**, every fault PC a value an earlier call passed, so each faulted on its first instruction | losttake ok (pools and banks fail here only because they follow losttake in one process: `pools` alone with this entry passes with **24,148** reports, as in v1.23-t1's gate record; `losttake` then `pools` with trial AZ fails the same fact 1b with 0 reports) |
| **trial AZ, every link16 scenario the gate runs but `dead`** (its 21, in one process: `save` .. `dropload0`), then `pools`; `banks` alone, as the gate runs it | every period | the sentinel | nothing | **0** in all; the one unmapped write is pools' boot from the snapshot (`0x47282000` from `0x46adde70`, pass 45's, in both entries) | **all 21 ok, pools' 24 facts true, banks' 10 facts true** (`banks` after the other 22 in one process fails its first facts: the gate runs it in a process of its own, and alone it passes) |

In every episode measured, the first instruction at the stale PC was illegal (in losttake, pools and banks each report's fault PC is the popped value itself), so what ran is the handler's path, whose writes (traced in `save` and the arp) are the harness's stack page, the UART and one word of stock's (`0x4058D164`, the handler's saved SP): nothing under test. But the PC is whatever the last call's first argument was (a slot number, a RAM address, `smp_hi`, a buffer): a word that decodes as instructions runs them first, writes included, in the middle of a scenario. And the handler leaves SR at IPL 7 for the rest of a UI run.

**Why no step saw it:** the harness records every one (`fault_reporter`, the firmware's own `V%02x M%x P%08x` path), but `l16_body` (link16's 21 scenarios and `dead`) reads only each scenario's `"ok"` and the exit code; `pl_body` and `bk_body` (pools, banks) their facts; KEYBOARD HOLD, the arp on MIDI tracks, arpscale/degreetranspose and microtuning (each with `frame:` steps) their facts. Only PERFORM walk reads `fault_reports`, and it enters no ISR. So an exception our code raised in any of these scenarios (the ISR's path into our C, `smp_boot`'s poll, a save, the loader, the pools' switch) would be recorded beside 70 of the harness's own and pass; its `rte` would also return somewhere else than the unit's. The real-rate ISR of the UI fuzz and the coupled steps (`emu_coupled*.py`, `emu_flexcore.py`, `emu_rectrig.py`, `emu_slides.py`: each runs the ISR to `ISR_RTE` and stops there) are not affected; the file's own `seq:` step already pushes a frame.

**Suggested: trial AZ** (measured above): `guest_call` writes the frame the CPU pushes when FN is the ISR, as `seq:` does: `struct.pack(">HHI", 0x4000 | (191 << 2), 0x2000, SENTINEL)` (format 4, the audio interrupt's vector 191, SR 0x2000, then the return); then link16, pools, banks and every step with `frame:` or `isr:` fail on any fault report and on a fetch from an unmapped page during a call; the control: the same judge on the old entry fails (one report a period). **When:** the build session holds this for after v1.23-t1 (`plans/NEXT-BUILD-after-v1.23-t1.md` item 4) because it voids every ColdFire pass; v1.24, the 2.0 candidate, runs them all again anyway (its ColdFire chunk differs), so before v1.24's long ColdFire steps start costs nothing extra, and line 7 of the 2.0 plan ("nothing new that could crash") rests on these steps. **Applies to the sibling firmware** if its harness enters the ISR through the same `guest_call`.

### (c) The 2.0 candidate's tree read (`rel/mono` to `7ee5d503`, v1.24, not built or gated here)

What a unit that ran v1.23-t1 brings to a build without stereo or USB MULTI, read in the code; no finding:
- **A stereo sample or take left in a pool keeps its bytes.** `FRAME_BYTES(f)` is 4 for format 2 with or without `STEREO` (`link.c`), so the loader's range (`slot_range`), the recordings' room (`smp_rec_place`'s ends), the image's extent and TRIM all count its real size; the loader's sum is over the same bytes as on a stereo build, so a project's list recorded on v1.23-t1 matches and the slot is not marked bad (`slot_done`) nor emptied (`smp_pl_bad_fix`). The RECORDED copy (`rs_poll`, `fmt > FMT_MAX`), LOAD TO PROJECT of a stereo library sample, SLICE's read (`smp_analyse`) and the editor's frames (`smp_frames_read`) refuse it; the DSP side refuses format 2 (`live.py` model, `program.py` `nonzero`), which the gate's new `stroute` form plays as silence with a mono control.
- **CHAN left at STEREO** is clamped to R on the ColdFire (`rec.c`, `smp_page.c`: `SMP_REC_CHANS - 1`) before it reaches the DSP; the new `flexcore`/`thres` forms check it.
- **PERC's guard** takes no stereo chain in its tail (`G.entry(p, None)`: the R pass's cost, F42's, is not there to take) and no owed-slot words (`stereo_args` empty).
- **The DSP layout:** pvmix and click now loaded outside the stereo span, with 128 zero bytes after click (SHARC's NOP is all zeros, so the BRANCH-12 room holds); `_check_calls_land` refuses a patched jump into unloaded bytes (it proves something is loaded, not that it is the right code; DSP identity does that).
- **A note for v1.24's known issues** (no finding): a unit that chose USB MULTI on v1.23-t1 has USB CONFIG 3 saved; with the nine sites stock it starts as USB MIDI (`docs/usb-multi.md`), so USB audio is off until a choice is made again.
- **`fix/entryfmt` (in `rel/mono`):** the format read as byte 12 in `rs_poll`, `smp_lib_slot_of` and `smp_pl_drop_unsaved` (the last keeps F101's exact match on the entry's first 13 bytes: a failed take sliced since still matches, right); `W_SUMS` 0 for a dropped slot; `write_owner`'s `sb_dirsum` over the page as written (the list's copy after the drop). Right by reading. Remaining `le32(e + 12)` writes (`put_le32(e + 12, s_fmt)` at a save's start and end, `smp_lib_load`) write a new entry's whole word, as they should; a take sliced while its own save still runs would lose its slices at the save's end (`smp_analyse` checks `an_state` and the store, not a save of that slot; the editor's `smp_frames_read` does check `sstate`): whether a user can start SLICE's read on a slot whose save runs was not looked at, not measured; a note, no finding.

### Where the findings stand

- **New this pass:** F102 (gate, medium; measured on two steps with the gate's entry, trial AZ measured on every link16 scenario, pools and banks: 0 fault reports, every one passes).
- **Taken and checked:** F101 (trial AY, in v1.23-t1 as published: the build is the trial's). **Waiting for a decision:** F102. One undecided; the limit is eight.
- **Not run here:** `dead` (an hour alone) with trial AZ; the `frame:` steps of kbhold, inkey and tune with trial AZ (the arp's run measured); v1.24 itself (the 2.0 candidate is not built yet: this pass read its tree).

## Pass 47, 2027-01-01, 22:47 (F102 taken on `rel/mono` as trial AZ plus a trap in every emulator step, EXCTRAP; the build session asked for the trap to be attacked: it holds for every CPU exception and every jump into an unmapped page tried, and the gate's `exctrap` step passes on v1.24's build, rebuilt here; but a call the emulator stops before its return is read as returned (a call that never returns is cut at its count, HALT and STOP end it silently), and stock's fault printer itself ends in HALT, which corrects pass 46's "returns to the sentinel" (F103); a store below 0x40000000 by our code, and any low access done by a stock routine our code called, passes every trap (F104); RIFT's two fixes in v1.24 read)

**New since pass 46:** no reply document (the claude.ai project is full: the build session's F102 handoff is in the bench, `project-docs/HANDOFF-dn2mk2-to-rift-and-auditor-exception-trap-f102-2027-01-01.md`, and its worklog to 22:30); `rel/mono` `7ee5d503` -> `5daaaf2e`: `906d4412`, `297e203a` (the runner's no-stereo forms: SMEAR, pvmix, F51's scene at a heavier load), `e41a2dd3` and `4d433a2a` (the sibling's two fixes: a refused pool read asked again; a project change waits for a take's copy into RECORDED; pools 17 and 18), `aece7f08` (F102: the interrupt's frame, EXCTRAP, the `exctrap` gate step) and `5daaaf2e` (HEAPTRAP's control without EXCTRAP); controls `ctl/refused-read` and `ctl/owed-note`. v1.24 rebuilt here from `5daaaf2e` (`dnfw mods apply`): **`de0f71c0...`**, the file the build session is checking. Nothing new on `stab/*`.

### (a) F102's take checked (`aece7f08`, `5daaaf2e`)

- **The entry:** `guest_call` writes `struct.pack(">HHI", 0x4000 | (191 << 2), 0x2000, SENTINEL)` when FN is the ISR, trial AZ as measured in pass 46; `DNFW_ISR_NOFRAME=1` gives the old entry back for the control. The other ISR entries in the harnesses read again: `seq:` (`emu_waverider_menu.py`, `emu_coupled.py`, `emu_jump.py`) push the frame; `emu_coupled*.py`, `emu_flexcore.py`, `emu_rectext.py`, `emu_rectrig.py`, `emu_slides.py`, `emu_bouncegone.py` run the ISR to `ISR_RTE` and stop there; `emu_mirror_base.py`'s `m.call(ISR)` (a jsr frame) is in no gate step. Right.
- **The trap:** a code hook on the fault printer (`0x4011EA6A`), and at exit digikit's first-touch records of kind `fetch-unmapped`; exit 96 with `EXCTRAP FAIL`, which `ship_gate.run()` turns into a failed step. Installed in `emulib.machine.Machine` (every ColdFire gate harness but the boot ones builds its machine there: `emu_waverider_menu`, `emu_coupled` and its steps, `emu_flexcore`, `emu_jump`, `emu_erase`, `emu_fine_swap`, `emu_mirror`, `emu_rectext`, `emu_samp_knob`, `emu_slides`, `emu_smear_page`) and in `emu_machine_boot.py`. Every step that runs an emulator through `EMU_ENV`, `MB_ENV` or `PW_ENV` has `DNFW_EXCTRAP=1`; the scripts that start emulator children (`emu_fuzz_ui`, `emu_fine_knob`, `emu_recclear`, `emu_perfrec`, `emu_slices_fold`, `emu_drive_nest`) pass `os.environ` and fail on a child's exit code. The steps without `EMU_ENV` are the boot steps (`boot_check`, `boot_check_poison`, `boot_engine`: each hooks the printer itself and fails on it), `depack` (the oracle), `aniz` (digikit's `guirun`; not checked) and `emac` (a self-test, no firmware). Right.
- **The gate's `exctrap` step on v1.24's build here:** PASS in 31 s (the old entry: exit 96, two vector-4 reports at PC 0; the new one: exit 0, no report, both frames built).
- **The sibling's two fixes (`e41a2dd3`, `4d433a2a`), read:** the refused read is retried from the same `l_off` after 375 periods, at most eight times, and nothing is changed before `image_read` on either path (`K_AREA` with `l_area_read`, `K_FRAMES`), so a retry is the same read; `range_held()` is asked again after the wait; a `quiesce()` or a forced switch that leaves `l_rd_tries` set costs at most one quarter second of wait at the next `L_READ`, and `smp_load()` clears it. The switch's wait: in state 2 `rs_poll` may start or go on with a copy; `smp_pl_idle` answers idle only with no copy running or queued, or when forced (six seconds), and a copy cut by the switch stops at `smp_load()`'s `bk_gen++` (`rs_own != bk_gen`: aborted and said). Right by reading; `pools` (with 17 and 18) ran in this pass's regression (below).

### (b) The trap attacked (the build session's question)

**Measured** two ways, each case in a process of its own with the gate's `EMU_ENV` (LOWTRAP, HEAPTRAP, EXCTRAP) on v1.24's MAIN OS: (1) `scripts/audit_exctrap_break.py`: the snapshot through `emulib.machine.Machine`, a few instructions of ours in RAM, called with a jsr frame whose return is a sentinel (`docs/qa/data/pass47-exctrap-break.json`); (2) `scripts/audit_exctrap_harness.sh`: the same through the gate's own harness, `emu_waverider_menu.py`'s `poke:` and `call:` steps, whose calls are `guest_call` (`docs/qa/data/pass47-harness-v124.txt`).

| case | on the unit | the emulator | EXCTRAP / the step |
|---|---|---|---|
| ILLEGAL, divu.l by 0, line-F, move to SR in user mode, TRAP #1..#15 | vectors 4, 5, 11, 8, 33..47 | stock's default handler `0x40001252`, its hook (`0x4058D160`) the printer | **caught** (exit 96) |
| a jump to an odd address | address error (vector 3) | vector 4 (an illegal word at the odd PC) | caught: another vector, the same verdict |
| line-A `0xA000` | an EMAC instruction (the unit has EMAC) | the same: it runs, then the zero after it is illegal | caught (vector 4) |
| a jump into a page nothing mapped; a read of such a page, then a jump into it | a fault | the fetch recorded, and the fresh page's zero word is illegal | caught |
| TRAP #0 | the RTOS's yield | `0x40000410`, returns | nothing to catch (stock's service) |
| **a call that never returns** (`call:` into stock's `bra.s *` at `0x40001BE0`) | the caller never gets its answer: in the audio interrupt, a frozen unit | `count=` (5,000,000) runs out, `emu_start` returns | **not caught: "5,000,000 instructions, d0 = 0", exit 0** |
| **HALT** (`0x4000056E`) | the CPU stops | no handler for digikit's HALT event (`VBR + 0x404` = 0): `halt_vec` 257, `emu_stop()` | **not caught: "1 instructions", exit 0** |
| **STOP #0x2000** (`0x40074C30`) | waits for an interrupt | `emu_start` returns after it | **not caught: "1 instructions", exit 0** |
| **a store below 0x40000000 by our code** (`move.l d0, 0x100`) | no RAM there (v0.44: a read there hung the unit) | the snapshot maps the low 1 MB as zero RAM: the store lands | **not caught: exit 0** (the same load: LOWTRAP, exit 97, the control) |
| **a low store or load done by a stock routine our code called** (stock's `memcpy` `0x40134490` with 0x100 as its destination, then as its source) | as above | as above | **not caught: exit 0**, both: LOWTRAP leaves every access whose PC holds stock's bytes to stock |
| a word stored in an unmapped page above RAM, then jumped to | a fault | the store maps the page (a `write-unmapped` record), the jump finds the word | not caught (contrived: it takes a store of code first) |

What held: every exception tried reaches the printer and is counted, so no exception by our code can pass a step now; the vector table has no empty entry (digikit's silent stop for a vector with no handler cannot happen through the table; vectors 0, 24, 64 and 128 go to `0x40001282`, which sets `0x4058D158` and returns: spurious and unused interrupts, not raisable by our code). What did not: F103 and F104.

### F103. A call the emulator stops before its return is read as returned: `guest_call` never asks where the call ended, so a call that never returns is cut at its count, and HALT and STOP end a call silently; EXCTRAP sees none of these. Stock's fault printer itself ends in HALT (`0x4011EB0C`): with the old entry, every audio interrupt pass 46 counted ended there, not at the sentinel (gate, low: no instance known; the class it hides is a frozen unit; every build)

**Measured** (above, and `docs/qa/data/pass47-harness-v124-trialBA-BB.txt`): through the gate's harness on v1.24, with EXCTRAP on, a `call:` into a loop that never ends reports 5,000,000 instructions and the process exits 0; HALT and STOP report one instruction and exit 0. The cause: `guest_call`'s counted calls (`want_count=True`: every `frame:` step, every `call:` step, the SysEx router, the track and kit syncs) use `emu_start(..., count=5_000_000)`, whose end is silent (its own comment says so: "count= truncated silently"); its uncounted calls use the fast stepper's budget and raise when it is spent, but an `emu_stop()` from anywhere else (digikit's HALT path, STOP) leaves budget and is taken for the return. `emulib/bounded.run` (`seq:`, the coupled steps, `emu_jump`) and `Machine.call` do the same. Nothing in the gate reads `isr_instructions` or a call's count.

**Stock's fault printer ends in HALT.** `0x40001252` (the default handler) sets IPL 7, saves SP and calls its hook, `*(0x4058D160)`, the printer `0x4011EA6A`; after printing twelve registers the printer executes `halt` at `0x4011EB0C` (`moveq #48,d0` just before it). On the unit a CPU exception ends there: the CPU stops (the EXCEPTION screen, frozen). In the emulator digikit finds no handler for HALT and stops; `guest_call` restores the registers and PC and returns. So pass 46's "about 2,240 blocks later, happens to return to the sentinel" is **wrong [C]**: with the old entry (`DNFW_ISR_NOFRAME=1`, `frame:p`) and trial BA below, the interrupt's call ends `stopped at 0x4011eb0e ... halt_vec 257`; and the own-illegal case above "returns" with d0 = 48, the printer's last `moveq`. Pass 46's other figures stand (the counts, the PCs, SR left at `0x2700`: the handler set IPL 7 and never returned). EXCTRAP is not weakened by this (the printer is counted before its HALT), but the scenario goes on after a halted call as if it had returned.

**Why it matters:** the one bug class that EXCTRAP and LOWTRAP cannot see is a hang: our code in the audio interrupt's path (the arp, KEYBOARD HOLD, the retune, the link's poll) or in a called routine looping for ever. On the unit that is a frozen UI or silence; in a `frame:` or `call:` step it is a call cut at five million instructions that the step's facts may or may not notice.

**Suggested: trial BA** (`docs/qa/data/pass47-trialBA-BB.patch`, three lines each): `guest_call` reads PC before it restores it and raises unless it is the sentinel (after the budget check); `bounded.run` raises unless PC is `until` (both with and without a stepper); `Machine.call` and `emu_project_load.call` the same. Measured on v1.24: the loop, HALT and STOP now fail their process (`RuntimeError: guest call 0x40001be0 stopped at 0x40001be0 before its return (5,000,000 instructions ...)`, `... stopped at 0x40000570 ... halt_vec 257`, `... stopped at 0x40074c34`); an exception now fails at the call that raised it, naming it (`guest call 0x46a30000 stopped at 0x4011eb0e ...`), besides EXCTRAP's exit 96. The `exctrap` control needs one change with it: its old-entry run dies at its first `frame:` (no JSON), so it should want exit 96 and that `RuntimeError` at `0x4011eb0e` instead of two fault reports. **Applies to the sibling firmware** if its harness shares `guest_call`, `bounded.run` or `Machine.call`.

### F104. A store below 0x40000000 by our code passes every trap (LOWTRAP counts loads only), and so does a low load or store done by a stock routine our code called, since LOWTRAP leaves every access whose PC holds stock's bytes to stock (gate, low: no instance known; a store through a NULL pointer is C's commonest wild access; every build since v0.46)

**Measured** (above): `move.l d0, 0x100` in our own code: exit 0 with every trap on; the same address loaded: LOWTRAP, exit 97. Stock's `memcpy` (`0x40134490`, which our code can reach through stock's routines; our own `dn2_memcpy` and `dn2_memset` are inline, so our PCs) to or from 0x100: exit 0, both ways. The snapshot maps `0x0..0xFFFFF` as zero RAM, so a store there lands and reads back; the unit has no RAM there (v0.44's freeze was a load from `0xEE`). The emulator's first-touch records would not help: the low page is mapped.

**Suggested: trial BB** (the same patch): LOWTRAP's hook on `UC_HOOK_MEM_WRITE` too, over the same range with the same stock test. Measured: the store fails (exit 97). For the second half (not measured): count a stock-PC access below 0x40000000 when a return address into our chunks is on the stack (the build's installed runs, not a fixed range: v1.24 places one of 89,636 bytes at `0x47000000`, outside the `0x46700000..0x46B00000` that LOWTRAP's and EXCTRAP's caller lists keep, a nit for those lists too); stale stack words can hold such addresses, so it needs a control run of every step first. **Applies to the sibling firmware** if its harness has the same LOWTRAP.

### Trials BA and BB against the gate's own steps (v1.24, `ship_gate.py --only`, partial runs; `docs/qa/data/pass47-trialBA-BB-regression.txt`)

With both trials in the tree (scripts only; the build is the same file): **midiarp, kbhold, tune, inkey, banks and pools PASS** (pools 27 facts of 27, your 17 and 18 included). So on v1.24 none of these steps' calls, counted or not, ended anywhere but at its return. As foretold, **`exctrap` FAILS** with BA: its old-entry run now ends at its first `frame:` with `RuntimeError: guest call 0x40025e36 stopped at 0x4011eb0e ... halt_vec 257` and exit 96, so no JSON and no two reports. The control wants the change named under F103. Not run with the trials: link16's 21 scenarios and `dead`, the coupled steps (`bounded.run` through `emu_coupled`), the fuzz, PERFORM walk, the machines steps.

### (c) Read on the candidate, no finding

Pass 46's note, whether SLICE's read can start on a slot whose own save still runs: it cannot. `smp_analyse_ui` waits while `sstate && s_slot == k`, and both menus go through it. The one path that writes slices without the read (`wait_failed`'s grid with TR.DET off) needs the two-minute wait to run out or three failed reads, and a save's wait is neither. The editor's own live writes (`edit_poll`) are for a slot already read. No finding.

### Where the findings stand

- **New this pass:** F103 (gate, low: a halted or cut call read as returned; with it the correction [C] to pass 46's "returns to the sentinel") and F104 (gate, low: low stores, and low accesses by stock routines our code calls). Trials BA and BB measured: each catches its cases, and the six steps above pass with them.
- **Taken and checked:** F102 (`aece7f08`, `5daaaf2e`: the entry and the trap, the `exctrap` step passes on v1.24; attacked: every exception tried is caught). **Waiting for a decision:** F103, F104. Two undecided; the limit is eight.
- **Not run here:** v1.24's full gate (the build session's); link16 and the coupled steps with the trials.
