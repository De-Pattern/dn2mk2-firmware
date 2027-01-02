# Stability audit: working log

What was done, in order, where it went and what it changed. Times are New York time. The report itself is
`docs/qa/STABILITY-AUDIT.md`; this file is the trail behind it.

**Nothing on this branch changes the firmware so far.** Every commit is a document, a measuring script
under `scripts/audit_*.py`, or its output under `docs/qa/data/`. No build was made and none was sent.
To undo anything here: `git revert <commit>` on `audit/stability`; `main` is untouched.

## 2026-12-11

### 09:15 to 09:35, reading audit
- Read `CLAUDE.md`, `docs/SAFETY.md`, the plan, the guard, PERC's and the sample program's scheduling, the
  memory layout, the gate's step list, and the bench notes for 2026-12-10/11.
- **`dee2a43`** `docs/qa/STABILITY-AUDIT.md`: the first report (F1 to F12, the verdict, the scenes, what was
  not checked). Nothing had been run at that point.
- Project doc `claude/AUDIT-dn2mk2-stability-first-report-2026-12-11.md`: the summary for the build session.

### 12:50, tester questions
- Project doc `claude/HANDOFF-auditor-to-dn2mk2-tester-questions-2026-12-11.md`. The build session replied
  (`claude/REPLY-dn2mk2-to-stability-auditor-tester-questions-2026-12-11.md`): it corrected the key presses
  (CPU shows when FUNC is **not** held), said `dn2diag.py` SCAN only counts non-finite words (a raw read of
  the guard's words needs a new read-only command), and gave the post to the owner for #claude-troubleshooting.

### 12:55 to 13:02, the bench in this session
- The owner's go-ahead (12:51, 12:54): do what is needed, follow this repository's rules, back up anything
  changed, keep detailed notes, work without pausing.
- The five stock files were copied from the project's files into `/home/claude/stock` (private to this
  session, never committed). Their sha256 prefixes match `setup.sh`'s: `2af43e65` (DN2 1.11), `26c22f66`
  (DT2 1.17), `a58cd61f` (MD 1.63), `fe13c09f` (MnM 1.32B), `68542e30` (the MD flash image, named
  `elektron_sps1-1uw_os1.63.bin` in the project).
- `bash setup.sh /home/claude/stock` from the bench: exit 0, the manifest matches, `bench_selfcheck: 162 OK,
  0 problem(s)`.
- A worktree of `audit/stability` at `/home/claude/dn2/audit-wt` (the code reaches its inputs as
  `ROOT.parent/...`), its `00_Resources` linked with the bench's `tools/make_00_resources.py`, and the
  engine-init snapshot `m2_init_75fdd2cdcbab.snap` copied from the bench's `snapshots/sharc/`.
- One SHARC runner process at a time, as the handoff asks. The runner here is PyPy (`../pypy-venv`).

### 13:02 to 13:12, F2 measured: the cost table is a mean
- **`66d576c`** `scripts/audit_cost_blocks.py` and `docs/qa/data/cost-blocks-2026-12-11.txt`.
- What it does: the same window as `step_cost` (PERC's entry to the stock return, our code only), but one
  row per block instead of `sum // 8`, less a run with nothing sounding.
- Result, 14 machines, 34 runs: in every one, blocks 0 and 1 cost nothing (no note; then the note waiting
  for the stream), block 2 is the note's block, blocks 3 on are steady. **The worst block is 1.3 to 1.7
  times the 8-block mean.** Examples (est cycles): TRX-CY mean 23,101, steady 30,300, note block 33,943;
  with the track effects on 39,254. VO-6 at the top 40,902. DPRO-DENS at the top 39,320 (11,706 at defaults).
- Two things the first report got wrong, corrected in the report:
  - I put the note's block at "perhaps 50,000" for TRX-CY. Measured: 33,943, about 3,600 over a steady
    block. The second host pass is small.
  - "top" changes nothing for the PERC machines measured: their cost does not follow the knobs. It does for
    DPRO-DENS (3.4 x) and VO-6.
- New observation: **PERC's track effects cost about 5,300 cycles a block on a voice that has never
  played** (blocks 0 and 1 of every "fx" row: 5,281 to 5,342, then 4,797). Eight idle PERC tracks with
  effects on would take 6 % of a frame for silence.

### 13:12 to 13:22, F5: the state-diff scene, first run inconclusive
- **`93390df`** `scripts/audit_state_diff.py` and `docs/qa/data/state-diff-v1-inconclusive-2026-12-11.txt`.
- The first note used every knob at its top; it was still ringing at the probe (0.16 to 1.9 in level), so
  the differences are the old note's tail, not leftover state. Kept as a record of what not to do.
- One thing it does show: TRX-BD's probe note is identical from its third block on (0.0 difference) even
  over a ringing tail, so that machine's trig re-initialises everything it uses.
- Rerun with the shortest first note (`--first zero`) started 13:25.

### 13:22, F3 measured: a sample chord leaves PERC out
- **`c8fbc7e`** `scripts/audit_reserve.py` and `docs/qa/data/reserve-chord-2026-12-11.txt`.
- It runs on `scripts/emu_cushion.py`'s clock (the stock's tail handed to the guard), 26 blocks a scene.
  Tracks: four TRX-BD (2,400 cycles each, the cheapest PERC voice), two SID 6581, four ONESHOT.
- **quiet-samples** (PERC and SID struck every 8 blocks, samples silent): 0 voices left out.
- **chord** (the four ONESHOT struck with them): **all six PERC / Monomachine voices left out on the
  chord's block and again on the next block, 36 voice-blocks in 26 blocks**, with the frame's load at 0.69
  to 0.78. Each chord takes every voice to 2 strikes; a third inside the forgive window would steal it.
- Why two blocks, read off the numbers:
  1. the chord's block: RESERVE = 4 x SMP_FLOOR = 120,000; LIMIT is 197,000 after MARK0 and we enter at
     18,000, so LIMIT_PERC is 77,000 and no PERC voice's 60,000 FLOOR fits;
  2. the next block: a sample voice struck while still ringing cost about 32,700 that one block (the old
     and the new note crossfading), and a ringing voice reserves 1.25 x its last cost, so RESERVE is 163,554
     and LIMIT_PERC 49,500, although the samples are back to about 20,000 each.
- In the model the stock's time is nearly all after our code (entry 18,000 = 2.7 % of a frame, tail
  386,000 = 58 %). On the unit in October it was 33 % before and 29 % after. The window for our voices
  comes out about the same (180,000 here, 164,000 derived from the unit), but anything that depends on the
  split does not.

### 13:25 to 13:32, F5: the state-diff scene, second run
- `scripts/audit_state_diff.py` gained `--first zero` (every knob at 0, the track effects on: the note that
  dies soonest). Output: `docs/qa/data/state-diff-v2-2026-12-11.txt`.
- TRX-BD: silent before the probe (6e-8), the probe sample-identical to a fresh voice's. 25 words differ
  (the effects' filter words `f3a f3b f4a f4b`, `amph`, 20 machine words) with no effect on the sound.
- EFM-RS: identical once the last of the tail (3e-5) is gone.
- PI-RS: 1,536 delay-line words differ and the probe differs by about 0.1 against a peak of 1.46, not
  decaying over five blocks. The first note was not quite silent (0.017), so part is tail, but the
  difference is six times the tail. **A P-I voice's delay lines are not cleared by a note.**
- TRX-CH: noise; the sample-for-sample measure cannot judge it. A level or spectrum measure is needed.

### 13:32 to 13:40, F6: a finite runaway
- `scripts/audit_runaway.py`. Output: `docs/qa/data/runaway-2026-12-11.txt`.
- PI-HH, its 2,048 delay-line words set to 1e6 at block 6, notes at 1, 16, 28, 40 blocks: no wipe is
  recorded (BLOWN_COUNT 0), no sample is non-finite, and from block 14 the output's peak sits at 1.39 to
  1.40 almost every block to the end, through both later notes. The clean voice peaks at 0.3 to 1.0.
  The value is under 2, so the leave-out fade's test does not see it either.
- `--abuse` (no poke: a note every block for 14 blocks, knobs and effects at seeded random values, then
  normal notes), one voice, nothing else playing:
  - PI-RS: peaks 2.87, 3.34, 2.76, 3.36, **8.0, 7.92**, 6.28, 4.16 during the abuse; back to the clean
    note's 1.4 afterwards, its tails about twice the clean run's at the end.
  - PI-HH: up to 3.39 during the abuse; 1.0 to 1.4 for some 15 blocks after, then near clean.
- So: the stuck state exists and nothing detects it; ordinary controls moved fast drive a P-I voice to the
  +18 dBFS clamp with no load at all; a natural route from the second to the first is not shown yet.
- 13:42: a sweep started, five P-I machines x six seeds, 24 abuse blocks, 64 blocks a run.

### 13:42 to 14:25, the abuse sweep
- `scripts/audit_runaway.py --abuse 24 --seeds 1..6` on PI-HH, PI-RS, PI-SD, PI-BD, PI-RC (30 runs of 64
  blocks). Output: `docs/qa/data/runaway-abuse-sweep-2026-12-11.txt`.
- No run ended stuck, no wipe, nothing non-finite. Bursts well over the machines' normal level are the rule:
  PI-RS to the 8.0 clamp, PI-HH 7.85, PI-BD 6.97. After the abuse the level settles to 0.9 to 1.4 x clean.
- So the natural way into the stuck state of F6 is still not found. What is found: with nothing else
  playing, moving a P-I voice's knobs while it retriggers sends up to +18 dBFS into the stock chain.
- Reading while it ran: PERC's track effects are applied after a silenced block too (F13, new in the report).
- 14:27: the block-by-block cost of the 28 PERC machines not yet measured started (defaults, and with the
  track effects on).

### 14:27 to 14:40, the whole cost table
- The other 28 PERC machines, 8 blocks each, defaults and with the track effects on (56 runs).
  `docs/qa/COST-TABLE-worst-block.md` holds all 42 machines; raw rows appended to
  `docs/qa/data/cost-blocks-2026-12-11.txt`.
- Caveat written into the table: 8 blocks is short for a machine whose cost is still rising (TRX-XT, TRX-XC,
  TRX-CB step up at block 5), and moving knobs, machine changes and chords are not in it.

### 14:43, the owner's correction
- My role is the auditor's only: no builds, no gates, no publishing, no feedback/TAKEN, no bench STATE, no
  QA branches. Work only on `audit/stability`. Findings are input. Keep going until the deliverable is
  complete, then say so and stop. Nothing done before this was outside those limits.

### 14:40 to 15:10, proposed code for F3 (the first source change on this branch)
- **What changed and why.** `src/dnfw/perc/guard.py` and `src/dnfw/perc/program.py`: the guard's
  expectation of a voice's cost, in four parts (the report, "Proposed code for F3"). The reason is the
  measurement of 13:22: six cheap voices dropped for two blocks at every sample chord with 25 % of the
  frame idle.
- **Generated files.** `csrc/waverider/sharc/perc.asm`, `perc.json` and
  `src/dnfw/waverider/sharc_code.json` were regenerated with `scripts/gen_perc_asm.py` and
  `scripts/gen_waverider_sharc.py --assemble`, because the SHARC runner runs the assembled objects, not
  the Python. Before changing anything I ran the generator on the untouched source: it reproduced the
  checked-in `perc.asm` byte for byte. **No firmware image (.syx) was built and nothing was gated.**
- **Commits.** `1806766` (the PERC side) and `c44ec86` (the sample side). Each reverts cleanly on its own
  order: revert `c44ec86` first, then `1806766`. `main` is untouched.
- **Steps along the way** (each rerun of `audit_reserve.py`'s chord scene):
  1. idle floor only: the second dropped block went from 6 voices to 4;
  2. and the ringing reserve capped: the second block clean; 36 left out became 24 (26 blocks);
  3. and the struck voice's peak per slot: first attempt left more out than expected, because a slot's
     first block with a machine holds the voice's reset (2,048 delay words cleared) and that became the
     "peak". Changed so a machine's peak starts at 0 (unknown, FLOOR) and is learned from later blocks;
  4. with PERC then running, the chord's fourth sample voice ran out of frame and was left out: the
     sample reserve at a retrigger was short (30,000 reserved, 32,700 used). Part 4 (x 2.125) fixes
     that, so samples keep their place and the Monomachine voices give way when the frame is truly full.
- **Result** over 34 blocks: main 48 voice-blocks left out, the first commit alone 22, both 15.
- One generator failure on the way: an integer add with R2 first breaks the hardware rule "integer adds
  take R8..R15 first"; the generator refused it and the previous objects stayed in place. Fixed by using R8.
- **From here on the worktree's DSP program is the proposal's, not main's.** Measurements of main's
  behaviour taken before 14:40 are on main's program; anything after says which it ran.

### 14:50, T9-JUMP and Q-D-16 revisited
- T9-JUMP: the bench note's "stack top near 0x46a1ff00" is `emu_jump.py`'s `STACK_TOP - 0x100`. The
  context that was "corrupted" is the harness's synthetic interrupt frame (F11, updated).
- Q-D-16: read the build session's new note (`notes/2026-12-11-q-d-16-project.md` in the bench). It
  suspects the saved format byte; F10's unfreed slot fits the same symptoms. The two questions to the
  reporter together decide it (F10, updated).

### 15:10 to 15:20, the runner's own steps on the proposal
- `sharc_waverider_m5.py --steps guard,reserve` (the runner alone, not the ship gate) on the proposal's
  program: **every check passes** (the guard's 16, the reserve's 4), including the fades, the steal at the
  third strike, newest-first and the measured-tail limit.
- Not run on the proposal: the unit tests, `stress`, `chords`, `smp`, any ColdFire step.

### Where the audit stands (15:20)
- Done: the four beliefs attacked (F1 to F9, F12, F13), each open bug given its best explanation with the
  test that settles it (F3 for Q-D-10/11 measured; F4 and F6 for Q-D-17; F10 for Q-D-16; F11 for T9-JUMP),
  the verdict, the scenes, and one proposal with measurements.
- Not closable from here, handed to the build session in the project: anything that needs a unit (F4, the
  real entry time and tail, real per-voice cycles), the reporters' answers (Q-D-17's four checks, Q-D-16's
  two questions), and T9-JUMP's check, which needs the t9 build in the ColdFire emulator (a build, so not
  mine to make).

### Pass 2, 2026-12-11 16:55 to 17:35 (triggered by the owner opening the chat)
- Read the build session's three docs (the reply to the measured results, the channel doc, how the audit
  runs from now). From this pass on: one pass per trigger, nothing scheduled, stop at the end.
- Fetched `stab/guardw`, `stab/q17b`, `stab/memmap`. Reviewed `cd448d0` (the guard words to the computer) by
  reading: read only; the frame-tied pairs share a window, so no DSP-side hold is needed; the tool should
  compute the differences and keep lowest and highest.
- F10 withdrawn as Q-D-16's cause (the reporter: ST gone, a library reload restores stereo).
- Answered Q-D-17b's two questions and the memory-map question in the report's new dated section.
- Ran nothing in the emulator this pass. **The worktree's DSP objects are still the F3 proposal's.**
- No long task is under way. Next pass: whatever the build session lands; if nothing, the stock-machine
  version of the Q-D-17b scene (a stock FM track through the same type change, the track buffer after the
  chain compared with a clean run) is the first candidate, on `main`'s program.

## For a pass that starts in a fresh session: standing the bench up (about 10 minutes)

A scheduled pass starts with nothing on disk. Reading needs only the two clones. Running the emulators
needs this, as done on 2026-12-11 12:55:

1. Clone De-Pattern/dn2mk2-firmware (push) and De-Pattern/dn2mk2-bench (read).
2. The five stock files are in the claude.ai project's files, read with the Projects tool (`project_read`
   by name gives a local path): `Digitone_II_OS1.11.syx`, `Digitakt_II_OS1.17.syx`,
   `Elektron_SPS1-1UW_OS1.63.syx`, `Elektron_SFX6-60_OS1.32B.syx`, and `elektron_sps1-1uw_os1.63.bin`, which
   must be saved as `md_uw_os1.63.bin`. Copy them into one private folder outside every clone (never commit
   them). `setup.sh` checks their sha256.
3. `bash dn2mk2-bench/setup.sh <that folder>`: it builds `/home/claude/dn2` (digikit, selache, the PyPy
   runner venv, a pinned firmware checkout) and ends with `bench_selfcheck: ... 0 problem(s)`.
4. The scripts reach their inputs as `ROOT.parent/...`, so the audit's checkout must sit inside it:
   `git worktree add /home/claude/dn2/audit-wt audit/stability` from the firmware clone, then
   `python3 dn2mk2-bench/tools/make_00_resources.py Digitone_II_OS1.11.syx stock-dist audit-wt` run in
   `/home/claude/dn2`.
5. Copy `dn2mk2-bench/snapshots/sharc/m2_init_*.snap` into `audit-wt/out/waverider/` (building it takes 18
   minutes otherwise).
6. Run with PyPy, one process at a time, from `audit-wt`:
   `../pypy-venv/bin/python scripts/audit_reserve.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu`.
   A 26-block scene takes about a minute and a half; `run_blocks`-based scripts about 5 seconds a block.

**Which DSP program a run uses.** The runner runs the assembled objects in the checkout
(`csrc/waverider/sharc/perc.json`, `src/dnfw/waverider/sharc_code.json`), not the Python source. On
`audit/stability` those are the F3 proposal's since `1806766`. To measure `main`'s behaviour, add a second
worktree at `main` beside it (`/home/claude/dn2/main-wt`, same steps 4 and 5) and copy the `audit_*.py`
scripts into it untracked.

### 2026-12-11 17:05, the scheduled task
- The owner asked what he had to do about the scheduled pass. Nothing: the task "DN2 mk2 stability audit
  pass" already exists (created 16:58, enabled, 16:47 and 22:47 New York, automatic approval). Its first
  firing is tonight at 22:47. I created nothing and scheduled nothing.


### Pass 3, 2026-12-11 22:47 to 23:05 (scheduled task, first firing)
- The run had no push access and no bench access (a scheduled run cannot add repositories). Reading only;
  nothing run, nothing committed. The pass's text is in the project doc
  `claude/AUDIT-dn2mk2-stability-pass-3-not-pushed-2026-12-11.md`, to be copied into `STABILITY-AUDIT.md`.
- Read: `stab/guardw` to `f978960c`, `stab/memmap` `c49ad158`, the REPLYs of 21:30 and 22:15.
- New: F14 (the guard tool's "our voices' end" spans two frames; my pass-2 error), F15 (MM-1 is the DIGIPRO
  build at cursor −1; the cursor is unbounded), F16 (Q-D-17b's control leaves our machines on other tracks).
- No long task under way. Next pass: check the build session's decisions on F14–F16; review the tester steps
  for `guard 60` when they arrive; if the bench is reachable, run the Q-D-17b check with no machine of ours
  (F16) and replay F15 with the cursor set to −1.

*(Committed by the build session on 2026-12-12 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-3-not-pushed-2026-12-11.md`, unchanged; the scheduled run could not push.)*


### Pass 4, 2026-12-12 16:49 to 17:40 (scheduled task)
- No push access and no bench access again. The pass's text is in the project doc
  `claude/AUDIT-dn2mk2-stability-pass-4-not-pushed-2026-12-12.md`, to be copied into `STABILITY-AUDIT.md`.
- Read: `main` to `98dc9248` (v0.97 and v0.98 merged, `slotedge`, the F16 runner options), `stab/f3` to
  `9eb2094e`, the REPLYs of 2026-12-12 (pass 3, the F5 sweep, F16 closed) and the v0.97 handoff.
- Ran (host Python only, `main`): `dsp.spans()` for the zero-loaded spans; `dpro.build` in run mode from seven
  in-range cursors. No SHARC runner, nothing on `stab/f3`.
- F14's tool reviewed: passes. F15's check reviewed: the all-ones case holds.
- New: F17 (in-range cursors still write past the bank and report done), F18 (the cursor is zero at every DSP
  load, so F15's power-on case cannot happen; a static zero-at-load check proposed), F19 (`stab/f3`: a slot's
  peak cost never falls, so it outlasts the load and a reload).
- No long task under way. Next pass: the decisions on F17 to F19; the tester steps for `guard 60` when they
  arrive; if the bench is reachable, measure F19 (the chord scene before and after a DENS sweep on `stab/f3`).

*(Committed by the build session on 2026-12-12 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-4-not-pushed-2026-12-12.md`, unchanged; the scheduled run could not push.)*


### Pass 5, 2026-12-12 22:49 to 23:15 (scheduled task)
- No push access and no bench access again (third scheduled run). The pass's text is in the project doc
  `claude/AUDIT-dn2mk2-stability-pass-5-not-pushed-2026-12-12.md`, to be copied into `STABILITY-AUDIT.md`.
- Read: `stab/f3` `9eb2094e..9e8a3d21` (the F19 fall, `--poke`, the stack-top fix, the ease on a left-out
  block, the v0.99 footprint), `main` to `679ca70a`, the two REPLYs of 2026-12-12 evening (pass 4; F19 measured).
- Ran nothing.
- F19's two fixes reviewed in source and in the assembled `perc.asm`: pass.
- New: F20 (the peak eases on every left-out block, so the struck estimate falls to 0.94, 0.70, 0.53 of the true
  peak after 1, 2, 3 left-out blocks; low; three numbers asked for from runs the build session already has).
- No long task under way. Next pass: the answers to F20's three asks; the DENS sweep and reload scenes when they
  land; the GUARDW interleave answer; if the bench is reachable, the 400-block chord run on `main` and `stab/f3`.

*(Committed by the build session on 2026-12-13 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-5-not-pushed-2026-12-12.md`, unchanged; the scheduled run could not push.)*


### Pass 6, 2026-12-13 16:49 to 17:05 (scheduled task)
- No push access and no bench access again (fourth scheduled run). The pass's text is in the project doc
  `claude/AUDIT-dn2mk2-stability-pass-6-not-pushed-2026-12-13.md`, to be copied into `STABILITY-AUDIT.md`.
- Read: `main` to `24a79357` (v0.99 merged), `stab/f17` `e16353c7` (v1.00), `stab/gwin` `a650147a`, `stab/qd23`
  `99ecc6e4` (v1.01), the REPLYs of 2026-12-13 (pass 5, the GUARDW interleave).
- Ran (host Python only, `stab/qd23`): `dpro.build` from 6,404 cursors (F17's sweep); the PERC voice model with
  its strike block left out (F21); `test_dpro_cursor.py`.
- F17's bound, F18's test, the GUARDW retry and Q-D-23's fix reviewed: pass.
- New: F21 (a voice left out on its strike block never plays the note; measured on the host model for three
  PERC machines), F22 (GUARDW's age reads "never" for a window heard this period; the tool quits), F23 (a
  re-latch block is an unannounced strike; low).
- No long task under way. Next pass: the decisions on F21 to F23; the lost-note count from the chord runs' rows;
  the F12 scenes' results; if the bench is reachable, F21 in the runner (a chord scene with per-note onsets).

*(Committed by the build session on 2026-12-13 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-6-not-pushed-2026-12-13.md`.)*


### Pass 7, 2026-12-13 22:49 to 23:10 (scheduled task)
- No push access and no bench access again (fifth scheduled run). The pass's text is in the project doc
  `claude/AUDIT-dn2mk2-stability-pass-7-not-pushed-2026-12-13.md`, to be copied into `STABILITY-AUDIT.md`.
- Read: `main` to `dc6946ba` (v1.00 released, the F22 tool retry), `stab/f21` to `3763ec83` (v1.02: the owed
  note, the GUARDW age, the lost-note counter, PERFORM off), the REPLY of 2026-12-13 22:50 UTC (pass 6).
- Ran (host Python only, `stab/f21`): the PERC voice model with the trigger on time, on the frame word alone,
  and owed 1 and 3 blocks (three machines); a test merge of `main` and `stab/f21` (clean).
- F21's fix and F22's two fixes reviewed: pass. PERFORM off read: sound.
- New: F24 (an owed note has no age limit; after a shut-out all held notes strike at once), F25 (an owed strike
  is admitted on an eased expectation; low until measured).
- No long task under way. Next pass: the decisions on F24 and F25; F25's two numbers from the storm and chord
  rows; the shut-out-then-release scene; v1.02's gate result (the memory-map step should name the two new
  words); if the bench is reachable, F24's scene in the runner.

*(Committed by the build session on 2026-12-14 from the auditor's project doc `claude/AUDIT-dn2mk2-stability-pass-7-not-pushed-2026-12-13.md`.)*


### Pass 8, 2026-12-14 16:50 to 17:50 (scheduled task)
- Push access and the bench, for the first scheduled run: the stock files from the project's files, `setup.sh`
  (0 problems), a runnable `stab/f24` worktree at `/home/claude/dn2/f24-run` (steps 4 and 5 above).
- Read: `main` to `238a6692` (v1.01 and v1.02 published), `stab/f24` `decfc194` (v1.03 OWEDLIFE, gating), the REPLY of
  2026-12-14 07:30 UTC (pass 7: F24 taken, F25 declined as measured), the bench's Q-D-28 (QA 12-14, TAKEN 12-13/14).
- Ran (SHARC runner, `stab/f24`, `audit_reserve.py` + `docs/qa/data/audit_reserve-pass8.patch`, heavy tracks): the
  chord scene shut out until block 10, 16 and 48 then released; the chord scene with no added load; quiet-samples with
  0, 60,000, 90,000 and 120,000 cycles added. One process at a time, each 1 to 5 minutes.
- F24's fix read and measured: passes (the release block takes all six owed notes, nothing left out); one gap, no
  test pins the latch or its life. F25's decision taken in, with new evidence under F27.
- New: F26 (Q-D-28's "no sound": a bank B to D sample previews bank A's empty slot 127; and the preview's slot path has
  no `entry_check`), F27 (after a machine change a slot's peak is learned from a block that renders no chunk of the engine,
  one block in twelve, a tenth of the cost; the next block ends up to 32,281 cycles past `LIMIT`; measured in the
  runner, explained in the host model; no overrun shown).
- Q-D-28's second half (every track hissing afterwards) is not explained by the preview path; questions for the
  reporter are in F26.
- No long task under way. Next pass: the decisions on F26 and F27; if F27 is taken, its gate scene and a rerun of
  quiet-samples heavy on the fix; the Monomachine machines' chunk schedule (VO-6 showed the same cheap block).

### Pass 9, 2026-12-14 19:25 to 21:10 (the owner's crossing handoff, in the auditor's first chat)
- Synced this chat's worktree to the branch (passes 3 to 8 had come from scheduled sessions).
- Read the sibling firmware's sanitizer and its learned strike cost (its public repository, read only).
- **F6 corrected.** `scripts/audit_runaway.py --where delay` on PI-HH at 1, 8, 64, 1e4 and 1e6 over 220 to
  340 blocks: the voice comes back by itself (about 16 blocks for each halving). The 2026-12-11 claim "never
  recovers" rested on a 40-block run. Rows: `docs/qa/data/runaway-decay-2026-12-14.txt`.
- Handoffs: one to the build session, one to the sibling's build session (project docs).
- The worktree's DSP objects are this branch's (the F3 proposal's line), as before.
- No long task under way. **Next pass:** the same long scene with `--where md` and `--where state`, and on
  PI-RS and VO-6, to close "not measured" under F6; then the Monomachine machines' chunk schedule (pass 8's item).
  Runs over about 350 blocks need the first block's I7 passed to `unpack_call` (the runner's stack leak);
  `audit_runaway.py` does not do that yet.

### Pass 10, 2026-12-14 22:47 to 2026-12-15 01:05 (scheduled task)
- Push access and the bench. Stock files from the project's files, `setup.sh` (0 problems). Worktrees (gone with the
  container): `/home/claude/dn2/smpg-wt` at `stab/smpguard` `fc8470ed`, `/home/claude/dn2/pirun-wt` at `stab/pirun` `15f143f9`.
- Read: `main` to `12909417` (v1.03), `stab/q28` (v1.04, gating), `stab/smpguard` (v1.05), `stab/pirun` (v1.06's seed, the F6
  scan out), the REPLYs of 12-15 (passes 8 and 9), the bench's STATE, DECISIONS and the replay plan.
- **New: F28** (stock's audio task run in the runner: a lost block leaves the output one page out, which fits Q-D-28's
  "every track 8-bit"; that a unit gets that late is not shown), **F29** (a changed machine locked out by six ringing
  samples), **F30** (the guard raises `LIMIT` after a late block).
- Checked: F26's fix and v1.05's guard pass. STRETCH alone lets a NaN in float32 data through without v1.05. F27's seed
  measured against a table floor: the floor is better in every scene.
- Closed: F6's remaining cases; the Monomachine machines' chunk schedule.
- New scripts: `audit_page_slip.py`, `audit_slip_check.py` (host only; a recording or a unit), `audit_locked_out.py`,
  `audit_table_floor.py`, `audit_late_guard.py`, `audit_chunk_schedule.py`, `audit_voice_recovery.py`. `audit_runaway.py` runs past 350
  blocks now and takes the Monomachine machines. The runner scripts need a tree whose `audit_reserve.py` has the pass
  8 patch (`git apply` it on a `stab/*` worktree).
- A trap for the next pass: a `while pgrep -f NAME` loop in the same command line matches itself and never ends.
- **No long task under way. Next pass:** the decisions on F27 to F30; if the jump at `0x1c9ff1` is patched, `audit_page_slip.py`
  on the build's section 7 (its `--image` path runs stock's); any recording or `lost 60` read-out from a unit; if none of
  these, the search for a real route to a late block: time a preview and a kit load on `audit_late_guard.py`'s clock.

### Pass 11, 2026-12-15 16:47 to 19:00 (scheduled task)
- Push access and the bench. Stock files from the project's files, `setup.sh` (0 problems). Worktrees under `/home/claude/dn2` (gone with
  the container): `floor-wt` `59642e30` (v1.06), `pcm-wt` `53898a6a` (v1.07), `v105-wt` `ac2dc55d`, and scratch trees for the trials.
- Read: `main` to `ac2dc55d` (v1.04 and v1.05 published), `stab/tablefloor` (v1.06, in its gate), `stab/idlefx` and `stab/pcmfast` (v1.07,
  queued), the v1.06 handoff and the pass 10 reply, the sibling's strike handoff, the bench's worklog, QA 12-15.
- **New: F31** (v1.06's table floor locks heavy machines out for good; the sibling's lock-up scene 7 of 7 on v1.05, 2 and 0 of 7 on v1.06),
  **F32** (a machine change charged at the TYPE change, paid at the note, then learned), **F33** (a sample voice's strikes are never
  forgiven; v1.07's reader doubles every loop's cost on the wrap block), **F34** (the loader's VERIFY runs between PERC and the
  samples and ends most ringing samples; in the released v1.05).
- **A correction:** "a machine change costs about 35,500" (pass 10) was a slot that had just become ours. Between two of our machines it
  is about 2,300, or about 33,000 when the one it leaves is a P-I machine or VO-6. `RESET_COST` was built on my figure.
- Checked: F28's and F30's fixes as released (pass), the fast rest and the fast reader (pass but for the wrap).
- New script: `scripts/audit_guard_scenes.py` (cases in one start-up: `steady`, `kit`, `heavy-light`, `change`, `change-one`, `loops`; `verify=`, `link=`, `rec=` add the loader's and the
  recorder's work).
  `scripts/audit_own_record.py` is an outside trial of F31's fix, superseded by the real code in `guard-trial-B`. It needs `floor-wt` beside it.
- Trials as DSP code, runner only, no image built: `docs/qa/data/guard-trial-B-own-record.patch`, `-D-change-at-the-note.patch` (both on
  `59642e30`), `-G-sample-strikes-and-verify.patch` (on `53898a6a`). To run one: a detached worktree at that commit, `git apply`, `gen_perc_asm.py`,
  `gen_smp_asm.py`, `gen_waverider_sharc.py --assemble`.
- The work between PERC's loop and the samples' (v1.05): a verify block 29,700 cycles, a packet of pool words 15,000 to 16,700, the recorder
  under 1,000. With F34's fix in, the late-block search can start from these.
- Traps: SKIPMASK reads 0 at a block's end (the idle packet clears it), so "left out" is read from the cost words. A sample voice that
  has been ended still counts as left out when time is short: read the reserve to know if it is gone.
- **No long task under way. Next pass:** the decisions on F31 to F34; if v1.06 or v1.07 was changed, `audit_guard_scenes.py` with the cases
  in `docs/qa/data/guard-scenes-2026-12-15.txt`; then pass 10's search for a late block (a kit load on `audit_late_guard.py`'s clock).

### Pass 12, 2026-12-15 22:47 to 2026-12-16 00:35 (scheduled task)
- Push access and the bench (both clones were there at the start; `add_repo` was not among the tools and was not needed). Stock files from the project's files, `setup.sh` (0 problems). Worktrees under
  `/home/claude/dn2` (gone with the container): `steady-wt` `800733f8`, `note-wt` `6e4d0d4d`, `v105-wt` `ac2dc55d`, `v102-wt` `be5f6f37`, and four scratch trees on `6e4d0d4d`.
- Read: `stab/steady` (v1.07 STEADY) and `stab/changeatnote` (v1.08 CHANGE), both queued; the pass 11 reply; the bench's worklog, DECISIONS, TAKEN and QA of 12-15; `link.c`'s loader and preview.
- **New: F35** (the lost block of F28 also cuts the sample link: that is all of Q-D-28, both reports; fixed by v1.05's flip), **F36** (a load during playback still ends ringing samples on v1.07 and v1.08; the gate's `scenes` part cannot see an ended
  sample), **F37** (v1.07's VERIFY makes loads 30 % longer), **F38** (a preview that cannot start says nothing).
- Checked: trials B, G and D as ported. They pass, but for F36. Sound locks measured for the first time (`alternate`).
- **A correction to pass 11**: "G ends none" held for G alone. B and G together, which I advised, end two of six samples during a load. I had not run them together.
- New scripts: `audit_slip_link.py` (host model). `audit_guard_scenes.py` gained `alternate`, `load=1` (the loader's real sequence), `slip=ROWS`, COUNT up to 16, `every=`, and reads the sample voices' `on` words.
  `audit_late_guard.py` gained `--link`.
- Trial T, DSP code, runner only, no image built: `docs/qa/data/link-trial-T-registers.patch` on `6e4d0d4d`. The gate patch: `docs/qa/data/gate-scenes-ended.patch`. On T the runner's `link`, `tdm` and (patched) `scenes` steps pass; the patched `scenes`
  fails on v1.08.
- Traps: an ended sample voice's cost word stays at about 1,600 and it still counts as left out when time is short, so read `on`. A gate step's negative control can fail for another of its checks than the one it is
  there for: look at which line failed.
- **No long task under way. Next pass:** the decisions on F35 to F38; if trial T is taken, `audit_guard_scenes.py` with `steady after=TRX-CH samples=6 load=1 change=10` (235 blocks) and the gate's `link` and `tdm` parts on it; any `SLIPS` or
  `lost 60` read-out from a unit; then the stereo line's reserve (the cap in `ringing()`) in the runner on `int/stereo-usb`.

### Pass 13, 2026-12-16 16:47 to 17:25 (scheduled task)
- Push access and the bench (both clones were there). **No runner:** `setup.sh` clones three outside repositories, this session's GitHub scope is this repository and the bench only, and `add_repo` was not among the tools. So no emulator, no assembler.
  The stock files came from the project's files (sha256 as `setup.sh` pins them) for the host model only. Worktrees in the session's scratchpad (gone with the container): `v109` `0b7fee09`, `stereo` `22fbfa02`, `t8` `70925d3f`, `main105` `ac2dc55d`, and the trials' trees.
- Read: `stab/linkregs` (v1.09, in its gate: 64 PASS and no FAIL when last read), `prep/v109-merge`, `int/stereo-usb`, the stereo merge plan, the bench's worklog, TAKEN and QA of 12-16. No REPLY to pass 12 yet; its trial T is v1.09.
- Checked: v1.09 is trial T byte for byte; read again, passes.
- **New: F39** (the stereo line frees a slot twice; also in the published v0.84-t8), **F40** (main: a sample note left out on its own block is lost; five or six one-voice sample tracks struck together do it every time), **F41** (a stereo note's first block costs 80,500 to 128,200, the guard expects 30,000).
- New scripts, all host only: `audit_stereo_any.py` (F39), `audit_stereo_cost.py` (a voice's cost on the gate's clock without the runner), `audit_stereo_same.py` (two trees' sample voices bit for bit), `audit_stereo_reserve.py`, `audit_sample_chord.py` (the guard's `perc_limit` in run mode, `around()`'s rule by hand).
  `audit_guard_scenes.py` gained `again=` (F40's scene), written and **not run**.
- Trials, not assembled and not run: `docs/qa/data/sample-trial-V-owed-notes.patch` on `0b7fee09`; `stereo-f39-slot-freed-once.patch` and `stereo-trial-U.patch` (which contains it) on `22fbfa02`. After any of them: `gen_smp_asm.py` (V: `gen_perc_asm.py` too), `gen_waverider_sharc.py --assemble`.
- Traps: `Harness.tempo()` writes over the half-word beside the tempo and the note plays 60 semitones down (write it as the unit tests' `_tempo` does). Run mode's `steps` leaves out every jump: 10 to 15 % of a sample voice.
  The fast reader needs a step of exactly 1, 1/2, 1/4 or 1/8.
- **Under way: F40 and F41 in the runner.** Next pass, if the emulator can be had: `audit_guard_scenes.py` with `steady count=1 after=TRX-BD samples=8 again=24` (72 blocks; also samples=5 and 6) on `0b7fee09`, then on trial V; the `smp`, `chords`, `reserve`, `scenes` and `slotedge` parts on V; `smp` and `stereo`
  on trial U. If not: the decisions on F38 to F41, and v1.09's gate result.

### Pass 14, 2026-12-16 22:47 to 2026-12-17 00:50 (scheduled task)
- Push access and the bench (both clones were there; `add_repo` was not among the tools and not needed). **The runner is back:** the bench's bundles let `setup.sh` run whole (0 problems, about 8 minutes). Stock files from the project's files. Worktrees under `/home/claude/dn2` (gone with the container):
  `v109-wt` `84f81a63`, `vg-wt` the same on the G13 runner, `so-wt` `41df100d` (trial V), `w-wt` (trial W), `int-wt` `6f88a73c`, `su-wt` `bf9f7338`, `t8-wt` `70925d3f`, and the stereo trials' trees.
- Read: the pass 13 reply, the two handoffs of 12-16 (F40's scene; the stereo line's `LIMIT`), v1.09's release commits, `int/stereo-usb`'s merge of it (its own changes are the same lines as before the merge), `stab/stereo-u`, the bench's worklog, decisions and QA of 12-16.
- **Answered:** F40's scene (v1.09 loses the notes, trial V plays them a block late; take trial W, which does not play the old note again); why the stereo line's `LIMIT` reads 401,040 (F44, F43, F45).
- **New: F42** (a stereo voice's second pass through stock's chain is not counted), **F43** (the stereo diagnostic runs in every build of that line), **F44** (a late frame is never measured), **F45** (main's runner lacks G13: stock's time 20,000 cycles short), **F46** (a stereo sample that has ended costs
  19,300 cycles a block).
- **A correction to pass 13:** four stereo voices do not "ring alone" with trial U and the reserve by format; I had left out stock's chain. In the handoff, with the ask to hold that step.
- Trials, DSP code, no image built: `sample-trial-W-owed-notes-no-old-note.patch` on `84f81a63`; `guard-trial-L-late-limit.patch` on `84f81a63` or `6f88a73c`; `stereo-f43-no-diagnostic.patch` on `6f88a73c`; `stereo-f46-ended-voice-no-slot.patch` and `stereo-trial-S.patch` (all of them together) on `bf9f7338`.
- New script: `audit_stereo_ended.py` (host only). `audit_guard_scenes.py` gained `stereo=`, `lock=`, `filter=`, "notes struck again" (begun so many blocks late, or LOST), the tail by stereo slots, and each sample's cost word in the rows. `audit_late_guard.py` gained `--first`. `audit_stereo_same.py` and `audit_stereo_cost.py` set `EXPECT` on trees that have it.
- Traps: the stereo line's runner needs the `_g13` snapshot beside the plain one in `out/waverider`. **Do not regenerate a tree's code while a scene runs in it:** the clock's places are read from its `.json` at each case, and the PERC cost words then read 0 ("ran 52 of 52" for voices that never played). Block 0 of every scene starts with
  no frame measured: leave its load out.
- Runner steps: trial W `slotedge`, `chords`, `smp`, `reserve` (33 PASS, no FAIL); trial S `stereo`, `smp`, `lateguard` (35 PASS, no FAIL), before its last one-line change.
- Stopped at 00:58. **No long task under way. Next pass:** the decisions on F40 and F42 to F46; if trial S is taken, its `stereo`, `smp` and `scenes` steps again on the tree as ported, the memmap footprint, and the scenes of `docs/qa/data/stereo-scenes-2026-12-17.txt`; if G13 comes to main, the scenes of passes 11
  and 12 again on that runner, since every load and drum count from main's runner is a little kind; then the six state copies of the chain's second pass (how much of the 35,000 cycles a slot they are).

### Pass 15, 2026-12-17 16:47 to 19:05 (scheduled task)
- Push access and the bench (both clones were there; `add_repo` not among the tools, not needed). Stock files from the project's files (the Machinedrum image saved as `md_uw_os1.63.bin`), `setup.sh` 0 problems in 9 minutes. Worktrees under `/home/claude/dn2` (gone with the container): `vg-wt` (`84f81a63` with `int/stereo-usb`'s `sharc_dn2_fixups.py` and the `_g13` snapshot under the plain name), `v109-wt` (`84f81a63`, main's runner), `int-wt` `6f88a73c`, `s-wt` (trial S on `bf9f7338`), `s2-wt` (trial S2).
- **Nothing new from the build session at the start** (nothing since `bf9f7338` and the bench's worklog of 23:17). It woke at 18:27: v1.10 = trial W (`2f1516ed`, checked: the source is W), trial S2 on `stab/stereo-u` (`0e693d91`, checked: byte for byte), decisions on F40 to F49 (bench `7c3fe42`, reply of 18:50). The nudge line I had put on the owner's page came off again.
- **The pass's subject came from the sibling firmware's auditor's report of 12-16** (a unit's reading: our entry is 20,700 + 12,620 a voice on a stock machine). It explains F4 (closed) and shows the gate's clock fitted on a frame with no stock engine (F47). Checked three ways: stock's ColdFire in the emulator (a voice keeps its last note's machine), the runner (what each stock engine costs per voice), and the October split (the line's two ends).
- **New: F47** (the gate's clock), **F48** (finished stock voices keep costing; a proposal to park them), **F49** (the stereo line's runner does not play stock's engines). **F50** (v1.10's F40 gate case cannot pass: two-line patch; by reading). **Corrections:** F45's ask withdrawn; pass 11's and 14's unit `LIMIT`; trial L's 200,000; trial S replaced by **S2**; F40's urgency.
- New scripts: `audit_entry_clock.py`, `audit_unit_clock.py` (the guard scenes on the fitted clock; `--clock gate` for the old one, `--fill` for the free voices' machine, `--tail`), `audit_rotate.py` (every note on the next voice, as stock gives them out; `--park`), `audit_park.py`. Data: `entry-by-stock-voices`, `voice-machines-coldfire`, `unit-clock-scenes`, `stereo-unit-clock` (all 2026-12-17), `stereo-trial-S2.patch`.
- Traps: the stock machines' numbers are 0 FM TONE, 1 WAVETONE, 2 FM DRUM, 3 SWARMER (my first scripts had 1 and 2 the other way, and `audit_rotate.py` sent type 0 for every stock machine, so its kits' stock tracks were all FM TONE: fixed after the quoted runs, which say so). In the G13 runner stock's engines are silent or NaN: test any sound of stock's on main's runner. The ColdFire harness's `frame:` step faults with `--isr-frame`; read the frame with `mem:0x80005EF4:32` instead.
- Runs, all in the runner but the ColdFire's: the entry by stock voices (13 cases, two runners); six steady scenes on both clocks; F40's three scenes on the fitted clock; two rotating kits on both clocks, then with 110,000 more after our voices, with and without parking; stock's engines on three runners; parking on main's runner; the stereo scenes on `int/stereo-usb`, trial S and trial S2 (fitted clock) and S2 on the gate's; S2's `stereo`, `smp` and `lateguard` steps (35 PASS, 890 s); the `_g13_g12w` snapshot built and stock's engines on it; each half of G13 alone on main's snapshot; stock's ColdFire twice.
- Handoffs: `claude/HANDOFF-auditor-to-dn2mk2-pass-15-gate-clock-and-trial-S2-2026-12-17.md`, `...-pass-15-v110-scenes-case-2026-12-17.md`. Owner's page rewritten (a two-minute FUNC check: A, B, C). No message to the owner: no unit risk, no decision only he can make.
- **No long task under way. Next pass:** the decision on F50 and v1.10's gate result (its `scenes` step should fail until F50's two lines are in); the unit's reading if the owner sends it (A, B, C on his page: about 65, 37 and 65 %), and with it the part after our voices on today's build; S2's memmap footprint if the build session has not run it; F49's next step (the Type 4b and (lw) instructions inside the four render loops, each run both ways); then a rotating-voices scene for the gate (`audit_rotate.py`'s two kits on the fitted clock, no LOST).

### Pass 16, 2026-12-17 22:47 to 2026-12-18 00:25 (scheduled task)
- Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files (the Machinedrum image saved as `md_uw_os1.63.bin`); `setup.sh` 0 problems (about 12 minutes). Worktrees under `/home/claude/dn2` (gone with the container): `v110-wt` (`457969ab`, main's runner, its snapshot built here in 2 minutes), `v109-wt` (`84f81a63`, with v1.10's `audit_guard_scenes.py`), `v110h-wt` (trial H, then main's runner with the stereo line's 6b fix), `v110g-wt` (`457969ab` with `int/stereo-usb`'s `sharc_dn2_fixups.py`: G13, G12 narrow, the 6b fix; its own snapshot).
- **New since pass 15:** `457969ab` (F50, my patch line for line), `7b64045f` (the footprint: right; `memmap.json`'s share text now short of the truth), the bench's `TAKEN-2026-12-17.md` (Discord items, not mine). No reply doc after 18:50, no question.
- **Runs:** v1.10's `scenes` step on `457969ab`: PASS, six of six, 980 s, F40's table (11 and 12 one block late, no LOST). The F40 case on v1.09: LOST on 11 and 12 at both strikes. `audit_owed_change.py` (new) on v1.10 and v1.09 (F51). F49: `dbg_4b.py` log (28 Type 4b `(1,1,1)` sites), the bisection (one site, `0x1c90f4`), its four variants, the table watched (`dbg_watch.py`), trial H with its own snapshot, the 6b fix alone, the NaN followed back (`dbg_bufnan.py`, `dbg_window.py`, `dbg_whoset.py`) to `I1` = 0 from voice block `+0x7c` (`0x241748`), the same on the stereo line's rules; the engine's init and the builder's runs never write that block but its note word (`dbg_initwatch.py`).
- **New: F51** (an owed note plays on the track's next machine; low; measured). **F49 corrected:** G13 is right; FM TONE's oscillator reads its table pointers through a null pointer on both runners.
- Handoff: `claude/HANDOFF-auditor-to-dn2mk2-pass-16-v110-scenes-pass-owed-machine-change-2026-12-17.md`. Owner's page: date and two lines (no new check, nothing to decide). No message to the owner: no unit risk, no decision only he can make.
- Traps: `dbg_*` scripts must be run from a tree of the runner they test (they import that tree's `sharc_dn2_fixups.py`); a tree's snapshot is named by the reader and stock only, so a tree with other runner rules needs its own `out/` (I moved trial H's aside as `m2_init_H.snap.bak`). A float-NaN filter on memory words drowns in integers (0xFFFFFFxx, 0x7FFFFFFx in our MNM scratch): trace from track 0's buffer backwards instead. The static decoder walks from a guessed address can be misaligned; decode at the PC the run gives.
- **No long task under way. Next pass:** the decision on F51; v1.10's gate result and release; F49's next step (who fills voice block `+0x7c` on a unit: init does not, watched; find the store at `+31` words from a voice block's base by decoding functions from their entries, or with digikit's `sharcdb`), only if the build session has not taken it; S2's memmap footprint if still not run; the rotating-voices gate scene.

### Pass 17, 2026-12-18 10:45 to 12:45 (scheduled task)
- Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files (the Machinedrum image saved as `md_uw_os1.63.bin`); `setup.sh` 162 OK, 0 problems. Worktrees under `/home/claude/dn2` (gone with the container): `f51-wt` (`4c66b8d9` + trial AA), `v110-wt` (`4c66b8d9`, main's runner), `v110g-wt` (`4c66b8d9` with `8699f094`'s `sharc_dn2_fixups.py` and the `_g13` snapshot under the plain name), `s2-wt` (`8699f094`), `v109-wt` (`84f81a63`).
- **New since pass 16:** v1.10 published (`045f3f82`); `stab/stereo-u` `8699f094` (S2 merged with main at v1.10, VERSION 1.10-t1); two handoffs: F51 decided (option 2) with a request for a trial on `4c66b8d9`, and S2's first runner run at v1.10 with two questions. QA 12-18: Q-D-33 new. Undecided findings at the start: none.
- **Made: trial AA** (F51 option 2; letters X, Y, Z are taken on the stereo line): `docs/qa/data/f51-trial-AA.patch`. Owed notes keep their machine's key in `OWED_KEYS` (`MNM_SCRATCH + 0x3380`); PERC's entry drops a note whose track's key changed. The scene script gains `become= to= at=`, `step_scenes` three cases and one check, `test/test_owed_machine.py`, the footprint. PERC +360 bytes.
- **Runs:** F51's three directions on v1.10 and AA (v1.10: all three play the owed note on the new machine; AA: all silent, F40 kept); AA's `scenes` step: PASS, seven of seven (978 s); AA's unit list: 697 pass, 9 skip, 1 fail (`test_mnm`'s golden missing here; the same on v1.10). Q1/Q2: the eight-sample load scene on v1.10 (main's runner), v1.10 on the stereo line's rules, and S2; F32's case and F36's six-sample case on the stereo rules and on S2. Q-D-33: the report's kit with rotating voices on v1.09 and v1.10 (fitted clock); the PERC model on FM+ DYN after other machines.
- **Answers:** Q2: the stereo line's lower drum count is mostly the runner (stock's tail +7,650 a block on the stereo rules: 43 notes become 16 with v1.10's own DSP); S2 costs 3 more. `SLOT_NEEDS` does not apply with no stereo sample. Q1: F36's one block is the runner (v1.10 fails the same there); F32's one block is the stereo line's idle cost (owed one block, all notes heard). The merge `8699f094`: right (DSP byte for byte S2's).
- **New: F52** (low, the stereo line only: with no stereo sample PERC has 2,700 to 3,150 cycles a block less: the chain wrappers' L2 load of `ANY`, 160 times a block, and ~320 cycles more per mono voice).
- Handoff: `claude/HANDOFF-auditor-to-dn2mk2-pass-17-f51-trial-AA-and-s2-questions-2026-12-18.md`. Owner's page: F51's line updated (nothing to check, nothing to decide). No message to the owner: no unit risk, no decision only he can make.
- **Traps:** PERC's voice word `on` means "this slot has become PERC and was reset", not "a note began": a fresh slot comes on with no note. Listen instead: the track's buffer at the sample machines' entry (PERC's tail), or the sample voice's `on` and `pos`. `audit_reserve.run` numbers blocks from 0, and `keep_smp`'s lists hold index k = the start of block k. A queue that waits with `pgrep -f PATTERN` inside `bash -c` matches its own command line and never ends. digikit's `sharcwriters.py` wants the section under its own `out/sections/dn2-1.11/` (a link to `sec111/section_7_BLOB.bin` does). The F51 cases' `"notes struck again"` show LOST for the changed tracks: expected, the F40 check reads only its own case.
- Also: Q-D-33 not reproduced (report's kit, rotating voices, v1.09 and v1.10: every note on time, none lost; the model: no carried state that sounds). F49's writer search begun: `sharcwriters.py` finds no store to `0x241748` (4,672 of 8,086 stores unresolved); the larger budget ran out of memory with two workers.
- **No long task under way. Next pass:** the decisions on AA (its port as v1.11: reread it, run its `scenes` and the three F51 cases, check the footprint the memmap trace gives against mine) and on F52; the stereo line's re-merge at v1.10 (`int/stereo-usb`) when its reread is asked, AA's two hunks there included; Q-D-33 if the reporter answers (FM+ DYN's 2FB, FM+ alone or every track, v1.10); F49's writer search (one worker, `--max-states 512`) or the ColdFire emulator loading an FM TONE sound; the rotating-voices gate scene.
- 12:20: the firing message (the build session, 10:43, fired early at the owner's request) arrived after the pass. Its two asks, the S2 merge with its questions and F51 option 2 as a trial on `4c66b8d9`, are the ones this pass took up above. Nothing new on main or `stab/*` since and no reply doc, so nothing more this firing.

### Pass 18, 2026-12-18 16:47 to 18:45 (scheduled task)
- **Setup.** Both clones there; `add_repo` is not among the tools and was not needed. The stock files came from the project's files (the Machinedrum image saved as `md_uw_os1.63.bin`); `setup.sh` gave 162 OK, 0 problems, in about 6 minutes.
- **Worktrees** under `/home/claude/dn2` (gone with the container):
  - `v111-wt`: `82d56512` + trial AB;
  - `su-wt`: `433541f1`, the stereo line with F52's fixes, `_g13` snapshot;
  - `v111g-wt`: `4c66b8d9` with `433541f1`'s `sharc_dn2_fixups.py` and the `_g13` snapshot under the plain name.
- **The container restarted once, at about 17:50.** The files survived but the jobs in flight were lost; the locked kit's last run and the runner's steps were rerun.
- **New since pass 17:**
  - on `stab/v111`: `d4fb1375` (AA, mine line for line), `7ed6bc1d` (the mono default for the sample machines and FLEX), `82d56512` (the footprint), and `9bab376d`, `bfe2157e` (USB MULTI);
  - on `stab/stereo-u`: F52's fixes `e7d9a88d` and `6259c865`, and the bounds `433541f1`;
  - three project docs: the owner's no-refusal budget with two questions for me (11:45), the reply to pass 17 (16:10), and the F48 trial ask (17:30);
  - the bench worklog at 18:20: two runners at once ran out of memory.
- **Made: trial AB (F48).** `park.asm`, written by `scripts/gen_park_asm.py`, at L2 `0x200b8000`; `entry_mark.asm` jumps on to it. Also:
  - the runner runs it before each call (`m4.PARK`);
  - gate step `park` (3k);
  - `test_waverider_dsp`'s entry-mark test rewritten, and a new register and store test;
  - the memmap lines.

  The patch is `docs/qa/data/f48-trial-AB.patch`.
- **Runs:**
  - the frame's masks (`audit_masks.py`: 36 releases the amp, 40 does not);
  - the stock voice's envelope is not in its track record (`audit_envword.py`);
  - the trial, 16-block version: FM TONE, WAVETONE and FM DRUM, a held note, a trigless lock, release 100;
  - the final version on FM TONE;
  - the heavy rotating kit, DYN and locked, with park.asm off and on (fitted clock, tail +110,000), first and final versions;
  - every machine's worst block on both clocks on v1.11 (42 machines);
  - the gate's unit list: 698 pass, 9 skip, 1 fail (`test_mnm`'s golden);
  - the runner's `stock` step (PASS with park.asm running) and `park` step (its last check corrected, then PASS, four of four);
  - F32's case on v1.10 with the stereo rules and on `433541f1`: 2,301 of F52's 2,724 cycles remain (stock's tail +940, the samples' reserve +1,361).
- **Answers:**
  - Q1: a custom track on DYN holds no costly stock voice. The mono default fixes 16 - k stock voices for good, and F48 removes that.
  - Q2: `rec.c` already has the voice setting.
  - The figure: 16,000 a track until the unit's tail reading; 23,000 with October's.
  - The ranking: 29 and 18 of 42 machines over those two.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-18-f48-trial-AB-and-budget-2026-12-18.md`. The owner's page was updated: the FUNC check now also sets the budget, and F48 is a trial. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - The runner calls the per-block routine directly, so code in the handler (`entry_mark.asm`, now `park.asm`) never ran in it; `m4.unpack_call` now runs `park.asm` itself, stopping at its JUMP back.
  - `dsp._check_l2` keeps the 64 KB above the stock image clear, and `test_perc_code_is_in_l2...` wants data spans below PERC's: the free L2 is `0x200b8000..0x200c0000` (and `0x200e4000..0x200ea000`).
  - A hand-written asm's jumps are absolute: write `JUMP 0x0; // -> label.` and run `sharc_resolve_jumps.resolve`.
  - `DM(n, Ix)` offsets are in words.
  - **The record's machine word (`+0x1b4`) follows the frame one block later at every change**, so check a park by its mask, not by the record.
  - In the runner, a voice that has not played since the snapshot starts on the snapshot's tail (2e-4), so it does not park early.
  - The cost of reading buffers adds up: read until the first loud sample only.
  - The stereo tree wants its snapshot under its own `_g13` name; a tree of main's runner with the stereo line's fixups wants it under the plain name.
- **No long task under way. Next pass:**
  - the decision on trial AB; if ported, its full runner and `memmap` step;
  - the slide (portamento) case once its frame parameter is known; SWARMER;
  - whether a never-played voice is silent on a unit (the runner's snapshot tail);
  - F52's rest: an instruction count by PC over one mono voice's block on both DSPs;
  - the unit's FUNC reading, which sets the budget;
  - F49's writer search; the rotating-voices gate scene.

### Pass 19, 2026-12-18 22:47 to 2026-12-19 00:30 (scheduled task)
- **Setup.** Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files (the Machinedrum image saved as `md_uw_os1.63.bin`); `setup.sh` 162 OK, 0 problems, about 10 minutes. Worktrees under `/home/claude/dn2` (gone with the container): `sv-wt` (`stab/stereo-v111` `d6068fc3`, `_g13` snapshot), `v12-wt` (`stab/v112b` `23f62411`, the bench's snapshot), `v12p-wt` (the same, its snapshot rebuilt under the 7b experiments, then plain again), `v111-wt` (`stab/v111` `ee47279b`, for VO-6's exact arithmetic).
- **New since pass 18:**
  - on `stab/v112b`, trial AB (`f35982b5`) and VO-6 lighter;
  - on `stab/v111`, `ee47279b`;
  - on `stab/stereo-v111`, the v1.11 merge, the pinned I7, the memmap review and the trace's register names;
  - project docs: the reply to pass 18, and the stereo step's stock writes into our L1 (three questions).
- **Checked:** `f35982b5` is trial AB line for line (my patch on `ee47279b` gives its tree; empty diff).
- **The stereo-step question, traced to the runner (F53):**
  - In every runner run, on every tree and the stock image too, the per-block routine's third tail call reaches a stock L2 two-pass loop (sw `0xb8532d`). Its second pointer moves 16 bytes instead of 4 (Type 7b at sw `0xb85332`, M2 = 4, scaled x4 by digikit), so it writes 32 words over the routine's frame (sw `0xb85362`).
  - I6 is then 0, and `R12 = DM(4)` goes to sw `0x1c244d`, which writes 2,688 bytes there.
  - Counts: 496 of 496 blocks in the stereo step, 60 of 60 in main's `stock` step.
  - With only that loop's 7b unscaled: no stack writes, and the stereo step's stock writes into our L1 are gone (0 of 496; the step passes). FM TONE's NaN is gone too, so F49's NaN is F53's.
  - Every 7b unscaled also breaks a voice check when init is rebuilt under it: the rule needs the manual's 7b table.
- **Answered:**
  - smpcost's baseline: `(nothing)` is a resting PERC voice (9,988 a block on the step's clock); `(midi)` proposed, with limits restated.
  - The voice-order words: 452 L2 accesses a block on every kit; L1 room at `0x2e0600..0x2e06d0` proposed.
- **Also run:**
  - the init-time effect of reading 7b unscaled. The voice check fails only with the snapshot rebuilt under it, not with 7b unscaled only while blocks run; 7a's blank unscaled as well changes nothing more.
  - VO-6's float work against v1.11 (19 knob sets): all finite, the peaks the same to 1e-4 (`scripts/audit_vo6_float.py`).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-19-stereo-step-write-is-the-runner-f53-2026-12-18.md`. No message to the owner: no unit risk (the stereo-step write is the runner's), no decision only he can make.
- **Traps:**
  - A ring-buffer trace fills up inside stock's loops (sw `0x1c2680`, `0x1c253f`): trace a pc window, not every step.
  - My hooks read the registers before the instruction runs. The build session's `ST_TRACE` at sw `0x1c26da` showed I4/I5 = 0x1c/0x20 on the mono probe because R12 was 0 there, not because of another address mode.
  - The memmap recorder drops addresses it does not map (low memory, 0xffffffff...), so a stock write through a garbage pointer shows only when the garbage happens to be mapped.
  - `sharc_waverider_voice.py` builds the engine-init snapshot in about a minute here (accelerated), not 18.
- **No long task under way. Next pass:**
  - the decision on F53;
  - if the runner fix comes, rerun the stereo memmap and the scenes on it, and check which goldens move;
  - the manual's Type 7b encode table (digikit's `tools/sharcspec`, the PRM pages), to settle the general rule;
  - F49's voice word `+0x7c` (still unfilled);
  - the smpcost and voice-order decisions;
  - the slide case for trial AB; F52's rest.

### Pass 20, 2026-12-19 16:47 to about 19:20 (scheduled task)
- **Setup.**
  - Both clones were there. `add_repo` was not among the tools and was not needed.
  - The stock files came from the project's files; `setup.sh` gave 162 OK, 0 problems, in about 6 minutes.
  - Worktrees under `/home/claude/dn2` (gone with the container): `sv-wt` (`stab/stereo-v111` `347ef672` + trial AC, `_g13` snapshot), `m13-wt` (`exp/v113` `048c48e2` + trial AC-main), `v14-wt` (`exp/v114-dens` `5495864a`, untouched, for the measurements).
- **New since pass 19:**
  - v1.11 published on `main`; `347ef672` on the stereo line; `0e2877bb` on `stab/v112b`.
  - `exp/mdl1`, `exp/v113`, `exp/v113-costs`, `exp/v114-dens`, `exp/smprest` and `exp/onevoice`.
  - Project docs: the reply to pass 19 (F53 accepted, a trial asked), fresh-eyes' second asks, the v1.14 handoff.
- **Checked:** `eda737f3`, the voice order's words in L1 and smpcost against `(midi)`. Both are pass 19's proposals as given; nothing found.
- **F53 made as trial AC** (`docs/qa/data/f53-trial-AC.patch`, `...-AC-main.patch`):
  - (b) G12's second site on the stereo line, and `F53_7B_SITES` on main (no G12 there).
  - (a) The stack check in `sharc_memmap.py`, part exit 6.
  - (c) `m4.UNPACK_ARG0 = 0x284840`.
  - Init never runs the loop (0 of 5,019,618), so the snapshots stay.
  - Measured:
    - stereo part: 17 PASS, 0 stock bytes in REGION (was 2,692);
    - stock part on both lines: PASS;
    - negative control: I6 = 0 on 60 of 60, part exit 6;
    - FM TONE's NaN gone on both lines.
- **`scenes` on the stereo line, with and without AC (same tree):**
  - Without AC every check passes, and the stack check exits 6 (902 of 902).
  - With AC the stack check is clean, and **F36 fails by one voice-block** (2 against a bound of 1). The drums gain a lot: TRX-CH hears 28, 28, 24, 26 of 28 notes where it heard 22, 18, 21, 26.
  - Stock's tail is 1,700 to 11,800 lighter (`audit_guard_scenes.py` on the F36 case). The TAIL word is only 830 lower, which does not explain the shift.
  - Data: `out/f53/` in `sv-wt` (gone with the container); the numbers are in the report.
- **(a) gained a third part, in the merge:** stock writes nothing inside REGION, our L2 or the sample pool unless the word is listed as shared with stock.
  - It flags F53's 23 pool writes in the `scenes` part without AC.
  - With AC the stereo line's merge passes, once `PANTMP` (`0x2009bc80..0x2009bd00`, stock's pan stage, by design) is listed in the stereo patch's `docs/memmap.json`.
  - Main's runner leaves one pool word, `0x95494300`, with and without AC: stock's send-effect code (sw `0xb8317c`, calls 5 and 57). Not on the stereo line's runner, so most likely a fix main's runner lacks (G12, G13, the 6b SIMD fix).
- **The `scenes` shift is located:** the samples' reserve (LIMIT less PERC's limit), 101,024 → 79,351. With AC, the sixth ringing sample is left out in blocks 5 and 9 (a TRX-CH strike) and **ended** by v0.49's left-out-twice rule before the load; without AC it is left out only once. That is outside F36's window, which counts from the load (`_f36_probe`, a dev wrapper of `audit_guard_scenes.py`; not committed).
- **AC on more stereo-line parts:**
  - `lateguard`, `lockout`, `reserve`, `stress` and `chords` all PASS.
  - The merge of the eight AC parts passes (2,066 calls).
  - Not run: the other 14 parts and the coupled steps.
- **v1.14 asks answered:**
  - The L1 spans: nothing found.
  - DENS 29,469, DDRW 17,298 and VO-6 27,786 on the gate's clock.
  - The sample rest: read. No interaction with AA or AB; the handoff's condition is stated backwards; F55.
- **Fresh-eyes' asks:**
  - The table: take it with F54.
  - The stereo slot: not checked (the fresh-eyes repository is outside this task).
- **New: F54** (the worst-block floor is 3,700 under the guard's own measure: `scripts/audit_guard_floor.py`, 10 machines) and **F55** (a held note silenced by its chain for 43 ms rests: `scripts/audit_rest_dip.py`, FM+STAT; the sample port from reading).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-20-f53-trial-AC-f54-f55-2026-12-19.md`. The owner's page got a new optional check (F55) and two notes. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - `run_blocks`' `amp_in`/`amp_out` are one flat list, 32 samples a block; `machine` is per block, per track.
  - The runner's EMUCLK stands still. To read the guard's `COST_*` words, move it as step_chords does: `_after_emuclk` sites, `_count_memory`, MARK0/MARK at PERC's entry.
  - A `--tag` run writes `out/waverider/m5_report_<tag>.json`, not `m5_report.json`.
  - Main's `sharc_dn2_fixups.py` has neither G12 nor G13, nor the 6b_shiftimm SIMD fix the stereo line has. The two lines' runners differ in more than F53.
  - `audit_cost_blocks.py`'s rows, and so `perc.costs`, are net of a resting PERC voice (F54). Compare them with the guard only after adding its window.
- **No long task under way. Next pass:**
  - the decisions on trial AC (with F36's bound), F54 and F55;
  - why the guard leaves the sixth sample out in block 5 with AC and not without (the drums' extra room; read the per-block expectations, both ways);
  - AC on the parts not yet run (the other 14, and the coupled steps);
  - main's pool word at sw `0xb8317c`: run main's `stock` part with the stereo line's G13 / 6b fix to see which removes it;
  - F55 to the end: a chain setting silent at silent input (filter off, no overdrive), to show the held voice not coming back;
  - fresh-eyes' stereo slot charge, once it is on a branch here;
  - F49's voice word `+0x7c`; the 7b encode table (the general rule).

### Pass 21, 2026-12-19 22:47 to about 00:25 (scheduled task)
- **Setup.** Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files; `setup.sh` 162 OK, 0 problems, about 8 minutes. Worktrees under `/home/claude/dn2` (gone with the container): `sr-wt` (`exp/smprest` `f0134cdd`), `v14-wt` (`exp/v114-dens` `5495864a`), `sr-ac-wt` (`sr-wt` + trial AC-main), `sv-wt` (`stab/stereo-v111` `347ef672`), `v14-7a-wt` (`v14-wt` + AC-main + trial AD, its init snapshot rebuilt under AD), `sv-7a-wt` (the stereo line + AD's site 1 in G12's window, snapshot rebuilt), `sr-ad-wt` (`sr-wt` + AC-main + AD, `v14-7a-wt`'s snapshot).
- **New since pass 20:** v1.12 PARK published on `main` (`06150b9f`, `9095d60f`; tree = `0e2877bb`); the bench's addendum to the v1.14 handoff (17:20 ET: `exp/smprest` fails F36, a question). No reply to pass 20, no TAKEN file.
- **Checked:** `65c2fd7c` right (park only reads the buffers); `0e2877bb` test-only; v1.12's notes: VO-6's goldens are the Monomachine's DSP code in an emulator, not "recordings of a real Monomachine"; `FIRMWARE.md` omits SWARMER; "46.7 dB … far below hearing" overstated.
- **Answered (the addendum):** the F36 failure is the runner's. 12 of 16 post-chain blocks are 0.0 from block 1 (F57); the rest ends the samples on those tracks at block 66 exactly. Not the note, not the release bit, not F53. On a unit a ringing sample sits far above -96 dB (-26 to -34 dB in the runner where it computes, plus the runner's 24 dB). With AC + AD the same case passes.
- **New: F56** (the gate's `step_scenes` never sets `S.LOAD`: F36's load cases run no loader since v1.09; the v1.13 candidate passes the real case, 224 packets, none ended or left out; with eight samples the drums hear 26, 23, 18, 27 of 28). **F57** (the runner's chain: init's blank Type 7a at sw `0x1c8cb8` scaled x4 leaves the stage state at `0x24f320 + 0x70 t` on tracks 0, 4, 8, 12 only and writes 12 records past the table; the trigger-cell loop at sw `0x1c9abd..0x1c9acf` moves 1 byte where it steps 2, so odd tracks' amps never start). **Trial AD** (`docs/qa/data/f57-trial-AD.patch`, on AC-main) makes all 14 tracks tested sound; the `stock` step passes on it with WaveTone's track at 0.070 (as it stands, all four stock tracks read 0.0 after the chain).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-21-smprest-f36-is-the-runner-f56-f57-2026-12-20.md`. The owner's page: one optional check (release tails on tracks 2-4/6-8 under v1.12's park) and two notes. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - `audit_guard_scenes._peak` skips NaN words, so a NaN buffer reads as silent; count NaNs separately (`audit_smprest_chain.py` does).
  - A write-watch's grouping by "the buffer last written" puts a call's argument reads with the previous call: read the I-register arguments, not the group label.
  - `run_blocks`' frames start at b = 0; a probe keyed on b == block + 1 sees nothing.
  - The init snapshot's name does not change under a fixup that changes init: build it in its own worktree (`run_init` to `OUT/m2_init_<sha>.snap`, about 85 s accelerated) and never copy the bench's snapshot there.
  - The stereo line's `snapshot_path` wants the `_g13` name.
- **Long task under way: F57 to the end.** Where it stopped:
  1. AD's two sites are measured on main's runner only. On the stereo line's runner the same four tracks sound, but WaveTone reads -83 dB, and site 1 alone (in G12's window, snapshot rebuilt) changes nothing there. Next: AD's site 2 on the stereo line, then follow G13's init of the same table.
  2. With AD, tracks 8..13 sit 16.6 dB under 0..6 (track 7: -2 dB). Narrowed: tracks 6 and 8 are equal through the amp (0.085 at sw `0xb803e8`); they part in the per-sample loop after it, sw `0x1c9a16..0x1c9a2e` (first writes 0.0018 against 0.00035). Next: what that loop multiplies by (a per-track gain or ramp, from which table), and that table's init stride.
  3. (Closed in this pass: stage `0xb80c60`'s 1/16 is an explicit factor in its DC blocker's b0, by design; `TRK_HW_DB` is not F57's.)
  4. FM DRUM's and Swarmer's tracks are 0.0 after the chain in the `stock` step even with AD.
  5. AC + AD on the gate's other parts (`perc`/`mnm` rests, `park`, `scenes`, `stock`), to see what moves.
- **Next pass otherwise:** the decisions on AC, F54-F57; v1.13 LIGHTER's gate (queued after the sibling firmware's gate) and its FIRMWARE.md entry; F49's voice word `+0x7c`; the 7b/7a/3d encode tables.

### Pass 22, 2026-12-20 16:47 to about 18:10 (scheduled task)
- **Setup.** Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files; `setup.sh` 162 OK, 0 problems (about 12 minutes, mostly building unicorn). Worktrees under `/home/claude/dn2` (gone with the container): `ad-wt` (`exp/v114-dens` `173ba8fa` + AC-main + AD, its own init snapshot; trial AE added late), `g-wt` (the same + the pass-22 probes, `docs/qa/data/pass22-runner-probes.patch`).
- **New since pass 21:** the build session's reply (F56 accepted and fixed in `173ba8fa`; F57/AD accepted for v1.14; `exp/smprest` and F55 wait for AD; AC and F54 unchanged); `main` `05961d27`, `9417e612` (v1.12's notes); v1.13 LIGHTER on the gate in the build session's own parts (`173ba8fa`); QA 12-20: Q-D-34.
- **Checked:** `173ba8fa` right (optional: also require no refused packets); v1.12's corrected notes right.
- **Q-D-34** read against F35: the same signature as Q-D-28 (fixed in v1.05; the reporter is on v0.99); the reboot fits a block lost at every power-on. Questions for QA in the section. Not a finding.
- **F57's long task:** the 18 blank 7a/7b sites stock runs here, one by one (table in the section; `docs/qa/data/pass22-blank-modify-sites.json`): 12 of 16 distinct sites point to unscaled, none to x4, three not settled. Every blank site unscaled at once: WaveTone unchanged, FM TONE's NaN gone, FM DRUM's three tracks silenced, the voice check fails, traced to `0x1c8dc5` alone (its x4 records written past the table's end). FM DRUM's silence is in its render (only zeros, every track), not the chain.
- **New: F58** (the per-track gain after the amp, sw `0x1c99f3`, a long-word post-modify stepped x8 where the table is laid out in 4-byte units: tracks 7..15 read another track's gain, the 16.6 dB). **Trial AE** (`docs/qa/data/f58-trial-AE.patch`): all 14 tracks alike; voice check and `stock` step pass; `DNFW_F58=0` the control.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-22-f56-checked-blank-modify-sites-f58-trial-AE-2026-12-20.md`. The owner's page: two short notes (F58; Q-D-34 needs nothing). No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - `run_blocks`' `machine` tap is after the type-5 loop (`0x1c944c`), before stock's engines render: for a stock machine's own output use a value watch on the track buffers (`DNFW_VWATCH=0x804acf90-0x804ad790:0x80`; the buffers are in DDR at `0x804acf90 + 0x80 t`, pointers at `0x254a60 + 4t`).
  - `sharc_waverider_voice.py --fresh` rebuilds the snapshot under whatever switches are set: rebuild it again (or copy `ad-wt`'s) before a run that should see AD's init.
  - Stepping every long-word post-modify by 4 stops init at sw `0x1c4610` (an unseeded read): do not use `DNFW_LW4=all` without `DNFW_LW4_ONLY`.
  - In `audit_chain_tracks.py`, track 0 reads alike for `--typ 0`, 2 and 3 (its own sound, not the type).
- **Long task under way: F57 to the end.** Where it stopped:
  1. FM DRUM's render writes zeros on every track (with AD, with every blank unscaled, with AE). Next: follow its trigger from the frame into the render (its per-track words at `0x246760 + 0x1f4 + 744 t`), and what sw `0x1c949e` adds to tracks 2, 3, 4, 6, 7. Then Swarmer and FM TONE the same way.
  2. (Closed in this pass: under x4, table B's record 6 lands on the first 564-byte record at `0x25566c` and gives it B's smoother words, which the dispatch reads; unscaled they are 0. A struck note sets them (checked with `audit_chain_tracks.py`, which strikes every track); the voice check hand-arms without a note, so with `0x1c8dc5` unscaled it needs to strike one.)
  3. The three blank sites not settled (`0x1c9aac`, `0xb83cf9`, `0xb83c9c..ae`) and the three long-word dispatch sites (`0x1c9114`, `0x1c9aef`, `0x1c90f4`): each on its own evidence, as `0x1c99f3`.
  4. AD's site 2 and AE on the stereo line's runner (pass 21's item 1: WaveTone at -83 dB there).
  5. AC + AD + AE on the gate's other parts (`perc`/`mnm` rests, `park`, `scenes`).
- **Next pass otherwise:** the decisions on F58 (and F54, F55 when they come); v1.13 LIGHTER's gate result and its FIRMWARE.md entry; QA's answers on Q-D-34.

### Pass 23, 2026-12-20 22:47 to about 00:35 (scheduled task)
- **Setup.** Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files; `setup.sh` 162 OK, 0 problems (about 13 minutes, mostly building unicorn). Worktrees under `/home/claude/dn2` (gone with the container): `pb-wt` (`stab/perform-back` `82304f71`, v1.14's candidate; its rebuild is the build session's file, `c7b697ec…`), `v096-wt` (tag v0.96), `af-wt` (`82304f71` + trial AF), `ag-wt` (+ AG), `ad-wt` (`173ba8fa` + AC-main + AD + AE + probes), `ah-wt` (`173ba8fa` + AC-main + AD + AH, its own init snapshot).
- **New since pass 22:** v1.13 LIGHTER published (`f47b52b2`, `e337f1cf`); `stab/perform-back` `e5a3653f`, `82304f71` (PERFORM back for v1.14, its full gate running in the build session); no reply to pass 22.
- **Checked:** v1.13's release (nothing found); `82304f71`'s hardening (right as far as it goes); PERFORM's clamp (stock's own); perf.c's unaligned +Drive buffer (stock's bounce buffer covers it).
- **New: F59** (the PERFORM crash: SETUP calls the set's name function, which returns a `std::string` through `%a0`, as a C function; on a MIDI track's CC values it overwrites stock's code at `0x40036a06`; reproduced on v0.96 and on v1.14's candidate; **trial AF**, with the MIDI walk added to `performwalk`: PASS on the trials, FAIL on `82304f71`). **F60** (PERFORM's interrupt cost; **trial AG**, the same mirror on 4,800 random frames). **F61** (the runner's test frames: notes struck and released at once, five header words at 0).
- **F58 corrected:** trial AE skipped the pair load (do not take it). **Trial AH**: two general rules (blank 7a/7b unscaled; long-word 4b/3b post-modify x 4), init included; WaveTone and Swarmer sound on all fourteen tracks; `stock` passes; `park` fails its next-note check on FM TONE and FM DRUM only, which are silent under AH (their evidence today rests on stray signals).
- **Handoffs:** `claude/HANDOFF-auditor-to-dn2mk2-pass-23-URGENT-v114-perform-crash-cause-found-f59-2026-12-20.md` (F59, F60) and `claude/HANDOFF-auditor-to-dn2mk2-pass-23-f58-corrected-trial-AH-f61-2026-12-21.md` (the runner). The owner's page: two short notes.
- **Traps:**
  - `emu_machine_boot.py --types` makes no MIDI track: poke the kit's mask (`kit + 0x5cda`).
  - A fixup in `sharc_dn2_fixups.py` that returns its own `post` for a form skips every fixup after it (the pair load G3, SIMD's two passes). Chain them, or put the new step inside the existing one.
  - Any stock function returning a string or a struct needs `%a0`: `scripts/audit_abi_inputs.py` before calling a new one from C. It does not see calls through a vtable.
  - `spin:ENC:2` twice within about 6M instructions can merge into one event, one step.
  - The gate's fastpaths step needs a python with pytest and unicorn: `PYTHONPATH=<digikit venv site-packages> python3 scripts/ship_gate.py ...`.
- **Long task under way: F57/F58 to the end.** Where it stopped:
  1. FM TONE and FM DRUM are silent on every track under AH, for one shared reason. Next: `DNFW_PCWATCH` (pass 22's probes) on FM DRUM's render, sw `0x1c778b..0x1c8a90`, for its envelope and level words after a strike; FM TONE's (sw `0x1c54c7`, `0xb82728`) after it.
  2. What header word 84 + 2 t selects (3 on the unit; with the other words at 0 it silences the output). Follow it from the unpack (sw `0x1c2712`).
  3. The voice check with a struck note under AH; `park` again once item 1 is done (it matters for v1.12's park of FM TONE and FM DRUM); then `mnm`, `perc` and `scenes` under AH.
  4. AH on the stereo line's runner (pass 21's item 1: WaveTone at -83 dB there).
- **Next pass otherwise:** whether v1.14 took AF (check the release's `perf.c` and `performwalk` first); the decisions on F60, F61, F58/AH; QA's answers on Q-D-34 and on the first reporter's macro target.

### Pass 24, 2026-12-21 16:47 to about 18:50 (scheduled task)
- **Setup.** Both clones there; `add_repo` not among the tools, not needed. Stock files from the project's files; `setup.sh` 162 OK, 0 problems. Worktrees under `/home/claude/dn2` (gone with the container): `v115-wt` (`86d0076e`, v1.15's candidate), `ai-wt` (`86d0076e` + trial AI, its SHARC objects regenerated), `ah-wt` (`86d0076e` + AC-main + AD + AH, its own init snapshot), `ahai-wt` (`ah-wt` + AI).
- **New since pass 23:** v1.14 PERFORM published from `82304f71` with F59 as a known issue; the reply to pass 23 (F59, F60 taken in v1.15 `stab/v115-af` `86d0076e`; AE not taken; AH next; F61 after AH); `ctl/v114-performwalk` `eb67e76c`; `fix/voices-back` `29d75a47` (Q-D-35); QA 12-21 (Q-D-35..38).
- **Checked:** v1.15 is `82304f71` + AF + AG byte for byte (`perf.c`, `ship_gate.py`), its chunk fresh (`gen_waverider_code.py --check`). Nothing found.
- **New: F62** (VO-6's consonant rows 6, 8, 9, 10, 12, CONS 37-42/49-67/74-79, begin the vowel 41 to 68 blocks after the strike; `dnfw.md.voice`'s own rest, 32 blocks from the strike, ends them first: they never sound. A likely cause of Q-D-36. **Trial AI**: the strike sets both rest counts to their limit minus 128; runner `mnm` 10/10 PASS on AI, the new VO-6 check FAILs on v1.15). **F63** (Q-D-35's `vc_back` is not tied to its pattern or project; from reading).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-24-f62-vo6-consonant-notes-lost-trial-AI-f63-2026-12-21.md`. The owner's page: one optional one-minute check (VO-6 at CONS 60 is silent) and a note that v1.15 is the PERFORM fix. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - `dnfw.mnm.bench` runs a machine's halves directly: it has neither rest (`dnfw.md.voice`'s 32 blocks under 2^-21 at the voice, `mnm_ages`' 64 under -96 dB at the chain). For anything about a note's start, run the runner too.
  - Without AH, track 0's chain carries about 0.02 with our voice silent and the AMP open, so `mnm_ages`' rest never counts there (step `mnm` hushes the chain by hand). Under AH it is exactly 0.
  - About one block in twelve of a lone VO-6 voice was not rendered in these runs (its `quiet` word unchanged): not followed; it delays the runner's onset (block 76, not 69).
  - A waiting loop of `pgrep -f NAME` inside `sh -c "... NAME ..."` matches itself: it never ends.
  - Changing `dnfw.perc` or `dnfw.md` for a runner trial: `scripts/gen_perc_asm.py` (13 s), then `scripts/gen_waverider_sharc.py --assemble` (5 s).
- **Long task under way: F57/F58 to the end.** Done in this pass: AH reproduced on `86d0076e` (WaveTone -19.0 dB on all fourteen tracks, Swarmer -32 to -49 dB); under AH track 0's chain is exactly 0 with our voice silent (the 0.02 floor was the runner's), so the rests can be measured; FM TONE and FM DRUM stay silent under AH with every header word of F61 (none, vel, all). Where it stopped:
  1. (Done: F55 under AH, VOL back at block 300: the render stops at 69 and stays stopped; the chain's tail is under -96 dB from block 156.)
  2. FM TONE and FM DRUM silent on every track under AH: `DNFW_PCWATCH` (`docs/qa/data/pass22-runner-probes.patch`) on FM DRUM's render (sw `0x1c778b..0x1c8a90`) for its envelope and level words after a strike; FM TONE's (sw `0x1c54c7`, `0xb82728`) after it.
  3. What header word 84 + 2 t selects (F61). Already in the docs: it is the ColdFire's per-track byte `sound + 0xE0` (copied to `0x80003af0 + 153 t + 3470`), clamped 0..4 at sw `0x1c294c` and used to pick one of five 512-word records (`docs/link-research.md`, `docs/machine-list.md`, `dnfw/waverider/frame.py`'s docstring). Next: what `sound + 0xE0` is on the ColdFire side, and which record each value picks.
  4. The voice check with a struck note under AH (two of its parts fail there: the stages before the amp, and "unarmed oscillator 1 is silent"); `park`, `mnm`, `perc` and `scenes` under AH; AH on the stereo line's runner.
  - To rebuild `ah-wt`: `86d0076e` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch` (AD's needs no 3-way), `make_00_resources.py`, then `sharc_waverider_voice.py --fresh` (about 3 minutes here, not 18). `ahai-wt` adds `f62-trial-AI.patch`, then `gen_perc_asm.py` and `gen_waverider_sharc.py --assemble`; AI's objects are the same with or without AH.
- **Next pass otherwise:** the decisions on F62 and F63; v1.15's gate result; QA's answer on Q-D-36 (consonants?); whether `fix/voices-back` takes F63 before it gates.

### Pass 25, 2026-12-21 22:47 to about 00:45 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files; it stopped on the Unicorn rebuild's hash (`5dfb6264…`, not the bench's) and passed with `BENCH_UNICORN_REBUILD_MAY_DIFFER=1` (the archived library is what runs), `bench_selfcheck` 162 OK. Worktrees under `/home/claude/dn2` (gone with the container): `v116-wt` (`e4a222ba`), `v116aj` (`e4a222ba` + trial AJ), `aichk` (`86d0076e` + AI, objects regenerated), `ah116` (`e4a222ba` + AC-main + AD + AH + pass 22's probes, its own init snapshot).
- **New since pass 24:** `fix/voices-back` `aa33f88d` (v1.16: F62's trial AI, F63, `voices1` F and G), `e4a222ba`; the bench's TAKEN 12-21 (Q-D-36 is F62, taken; F63 taken) and worklog (v1.15 gating in batches; v1.16 built `e3478a14`, to gate after v1.15's publish). No reply doc to pass 24.
- **Checked:** v1.16's DSP is trial AI byte for byte (sources and regenerated objects); every reader of the rest counts compares signed; F63's fix holds (pattern pointer, project count).
- **New: F64** (medium for the gate): v1.16 fails the runner's `voice` step, whose v0.31 rest case's note is never heard (AI rests it at 128 blocks). My miss in pass 24. **Trial AJ** (runner only): 16/16. v1.16 + AJ PASSes every other part that runs our MD/MnM voices, plus `stock`, `garbage`, `wipe`, `smpcost`, `pageslip`, `slotedge`, `mtune`.
- **Long task item 3 done:** header word `84 + 2t` = VELOCITY TO VOL (`sound + 0xE0`); the DSP's five records at `0x8045a6c8` are 128-float velocity curves 512 bytes apart (OFF, LOG, LIN, EXP, EXP 2). EXP at velocity 100 is -9.10 dB: exactly F61's WaveTone drop. `scripts/audit_velocity_curves.py`.
- **Bench nit:** `setup.sh` does not install `goldens/mnm-fm/*.json`; `test_mnm.py::test_fm_chaotic_cases_are_only_the_self_feedback_ones` fails without them.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-25-v116-fails-runner-voice-step-f64-trial-AJ-2026-12-21.md`. No message to the owner: no unit risk (the gate catches F64), no decision only he can make. The owner's page unchanged.
- **Traps:**
  - `setup.sh` in a fresh container: set `BENCH_UNICORN_REBUILD_MAY_DIFFER=1` (the local Unicorn rebuild never matches the bench's hash here); then copy `goldens/mnm-fm/*.json` into `mnm132/research/golden/` before any unit test.
  - The runner's part `frame` alone runs nothing without `--frame`/`--frames` and reports FAIL.
  - A trial that changes a rest or a strike: run the runner's `voice` part as well as `mnm` (both have a rest case).
  - `pytest` on `test_md.py test_mnm.py test_perc_live.py` takes over 30 minutes here (the FMSTAT cases are slow); give it 45.
  - The probes' `DNFW_VWATCH=LO-HI:STRIDE` (hex) reports per writer pc the largest |float| written; an int pointer shows as a tiny float, still not 0.0.
- **Long task under way: F57/F58 to the end.** Where it stopped:
  1. (Done, pass 24: F55 under AH. Done, pass 25: item 3, header word `84 + 2t`.)
  2. FM TONE and FM DRUM silent under AH (v1.16's tree too; not the slot routing). Under AH FM TONE's per-sample pointer buffers are real (`0x25e4e8..`, `0x25e5e8..`) but written 0.0 by its own seven sites (`0x1c3689`..`0x1c39d9`); the voice words they read, `0x2412b4`, `0x2412b8`, `0x2412e8`, `0x24131c`, `0x241320` (voice 0; voice blocks 0x348 bytes apart), are 0. Next: name those words and find their writer on a unit by the dynamic route (the ColdFire emulator loading an FM TONE sound, the DSP's voice block watched for its first write). Then FM DRUM's (`docs/qa/data/pass25-fmdrum-reads-under-AH-v116.json`).
  3. The voice check with a struck note under AH; `park`, `mnm`, `perc` and `scenes` under AH; AH on the stereo line's runner.
  - To rebuild `ah116`: `e4a222ba` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` (direct, no 3-way) + `f58-trial-AH.patch` + `pass22-runner-probes.patch` (`patch -p1`, fuzz 1), `make_00_resources.py`, then `sharc_waverider_voice.py --fresh` (about 3 minutes; its voice check FAILs under AH, expected).
- **Next pass otherwise:** the decision on F64 (AJ before v1.16's gate); v1.15's publish and v1.16's gate result; a reply to pass 24/25.

### Pass 26, 2026-12-22 16:47 to about 19:05 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files and `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`, clean this time (`bench_selfcheck` 162 OK; the MnM FM goldens are installed now). Worktrees under `/home/claude/dn2` (gone with the container): `v116-wt` (`477e8f25`), `ah116` (`477e8f25` + AC-main + AD + AH, its own snapshot), `nores-wt` (`477e8f25`, no `00_Resources`), `st16` (`ba1d6d4a`), `rc-<commit>` for v0.39, v0.69, v0.70, v1.00.
- **New since pass 25:** `fix/voices-back` `7d508f08`, `477e8f25`; `gate/frame` `803d7ed2`; `stab/stereo-v116` `ba1d6d4a`; v1.15 published (`cb037f8b`); the reply to passes 24-25; the bench's worklog (the `frame` step never ran; the 16-track "runner limit"), TAKEN 12-22.
- **Checked:** AJ in v1.16 byte for byte; the failed-LOAD nit; `gate/frame`'s fix; the stereo line's static layouts (39 DSP placements, no overlap; ColdFire chunks clear; its memmap review still the build session's). **My miss** in pass 25 (the `frame` step) recorded.
- **Answered (measured):** the 16-track "limit of the runner" is F57/F58; under AC + AD + AH every one of 16 struck tracks reaches the amp and the end of the chain (`scripts/audit_amp16.py`).
- **New: F65** (medium for the gate): the unit step passes whatever skips; 28-29 skipped in 35 laptop-runner records (v0.79..v1.12), 9 now (7 `test_osport`, 1 `test_apopt`, 1 expected). **F66** (medium; no overlap today): `test_mods_ramcheck.py` fails on every release since at least v0.39 and is not in the gate; since v0.70 `inkey`'s two CODE chunks are not in `waverider.ram()`; the other 69 names are false by disassembly (`scripts/audit_ramcheck_chunks.py`, `audit_ramcheck_disasm.py`).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-26-f65-unit-skips-f66-ramcheck-16-tracks-is-f57-2026-12-22.md`. **The owner's page:** two new items (whether the laptop's home folder name in the 35 public gate records is private; the laptop's 28 skips listed on its next run). One short message to the owner for the first: a decision only he can make.
- **Traps:**
  - `make_00_resources.py` is the bench's (`tools/make_00_resources.py SYX STOCK-DIST WORKTREE...`), not the firmware repo's; run it for every worktree added after `setup.sh`.
  - The gate's unit step runs under the system `python3` (pytest 9.1.1 + xdist), not digikit's venv (no pytest there).
  - A `sleep` over 120 s in one tool call is cut off; poll in shorter steps.
  - Never name the sibling firmware in anything pushed to this public repo; a push that does is refused (it was, once, this pass, before anything landed).
  - The gate records on `builds` carry the gating machine's full paths: quote no path from them in this repo.
- **Long task under way: F57/F58 to the end.** Not advanced this pass (the frame gap and F65/F66 took it). Where it stands, unchanged from pass 25:
  2. FM TONE and FM DRUM silent under AH (v1.16's tree too; not the slot routing). FM TONE's per-sample pointer buffers are real under AH but written 0.0; the voice words `0x2412b4`, `0x2412b8`, `0x2412e8`, `0x24131c`, `0x241320` (voice 0; blocks 0x348 apart) are 0. Next: name them and find their writer on a unit by the dynamic route (the ColdFire emulator loading an FM TONE sound with the DSP side watched), or first try a frame the ColdFire builds (the build session's frame capture, 2026-12-22, `releases-draft/v1.16/frame-check/`, whose frames are not committed: ask for one) under AH.
  3. The voice check with a struck note under AH; `park`, `mnm`, `perc` and `scenes` under AH; AH on the stereo line's runner.
  - To rebuild `ah116`: `477e8f25` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch` (`patch -p1`, all apply clean), the bench's `make_00_resources.py`, then `sharc_waverider_voice.py --fresh` (about 3 minutes; its voice check FAILs under AH, expected).
- **Next pass otherwise:** the decisions on F65 and F66; v1.16's gate result (its `frame` run by hand); the stereo line's memmap review when it is done; a captured ColdFire frame for the long task.

### Pass 27, 2026-12-22 22:47 to about 01:00 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files and `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`, clean (`bench_selfcheck` 162 OK). Worktrees under `/home/claude/dn2` (gone with the container): `ak-wt` (`25df1540` + trial AK), `rc-<commit>` for v0.39, v0.69, v0.70, v1.00, v1.16, the stereo line (each with AK's `ramcheck.py` beside its own as `ramcheck_ak.py`), `ah116` (`477e8f25` + AC-main + AD + AH + pass 22's and pass 27's probes), `acad116` (`477e8f25` + AC-main + AD + pass 22's probes).
- **New since pass 26:** `gate/frame` `25df1540` (F65's allow-list; F66's first half); the reply to pass 26 (all accepted); the bench's worklog (container restart, v1.16's batches relaunched).
- **Checked:** F65's fix on the real output and afresh (957 passed, 9 skipped with AK; `unit_skips` None); fails closed; two notes (colour, `xfail`). F66's first half (96 -> 69); a note (one owner's extents never compared).
- **Trial AK** (F66's other half: `ramcheck` tells false names from real ones by what the bytes are; `docs/qa/data/f66-trial-AK.patch`, `scripts/audit_ramcheck_ak.py`): on six trees every false name cleared, every real one kept; its test file 5/5.
- **New: F67** (medium for the gate): the runner's `stock` step compares -0.0, 0 and NaN on its four stock tracks; its liveness check is met by -0.0 (`scripts/audit_stock_step_tracks.py`).
- **Long task item 2 advanced:** FM TONE's silence under AH is AH's own rule 1 at four sites (0x1c63a7, 0x1c63dc, 0x1c9069, 0x1c90a2); rule 2 alone makes FM TONE sustain; FM DRUM silent in every runner (`scripts/audit_fm_own_page.py`, `docs/qa/data/pass27-runner-probes.patch`). The runner's frame is not the cause (no ColdFire frame needed).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-27-f66-trial-AK-ramcheck-tells-false-names-by-bytes-2026-12-22.md`. No message to the owner: no unit risk, no decision only he can make. The owner's page unchanged.
- **Traps:**
  - The boot ladder's snapshots carry no timer state (`emulib.Panel` refuses them); `ui800M-v014` holds v0.14 and cannot be rebuilt (bench RECORD.md §2.3). A stock frame from the ColdFire is not to be had cheaply here.
  - The runner's init snapshot (`out/waverider/m2_init_<hash>.snap`) is keyed by the image, not by `DNFW_AH*`: after changing those, run `sharc_waverider_voice.py --fresh` again before a run, or the old rules' snapshot is used.
  - `pass22-runner-probes.patch` applies on AC + AD (with or without AH), not on a bare tree.
  - `grep -i rift` matches "drift": read the hits before calling a push unsafe.
  - The time in this container ran far ahead of my sense of it; check `date` before planning the rest of a pass.
- **Long task under way: F57/F58 to the end.** Where it stopped:
  2. FM TONE under AH: settle reading (i) or (ii) for rule 1 at the four sites. Done this pass: the skipped block 0x1c6530..0x1c65a2 hangs on the stack word 0x2ffb40 (read at 0x1c644e, written by 0x1c569c from operator words 0x241360/0x2413e4/0x241468, which 0x1c06ba and 0x1c55b5..0x1c55cd fill with 0xffffffff only under AH). Next: the same `DNFW_PCWATCH=1c5500-1c56a0` / `1c6300-1c6600` and `DNFW_VWATCH=241340-241480:4` under rule 2 alone (`DNFW_AH=2`) and under AH without the four sites (`DNFW_AH1_SKIP=1c63a7,1c63dc,1c9069,1c90a2`), each after its own `--fresh`. Done too, same pass: both keep the skip and sound, so the chain is not the cause; what is left points to rule 1 being wrong at the four sites. Next: why the four differ from F53's sites (compare the 7a/7b fields the runner decodes there, `insn.fields`, not only the raw words), then FM DRUM (`ah116` + `pass27-runner-probes.patch`: `DNFW_AH1LOG`, `DNFW_AH1_SKIP`, `DNFW_AH=1|2`; `DNFW_VWATCH=240000-246000:348`). Then FM DRUM (type 2, own page; silent in all runners).
  3. The voice check with a struck note under AH; `park`, `mnm`, `perc` and `scenes` under AH; AH on the stereo line's runner.
  - To rebuild `ah116`: `477e8f25` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch` + `pass22-runner-probes.patch` + `pass27-runner-probes.patch` (`patch -p1 -F1`), the bench's `make_00_resources.py`, then `sharc_waverider_voice.py --fresh` (about 3 minutes; FAILs under AH, expected).
- **Next pass otherwise:** the decisions on F67 and AK; v1.16's gate result.

### Pass 28, 2026-12-23 16:47 to about 18:10 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files and `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`, clean (`bench_selfcheck` 162 OK). Worktrees under `/home/claude/dn2` (gone with the container): `big117` (`stab/big117` `0143786b`), `al117` (the same + trial AL, its DSP objects regenerated, and the step's F68 check with AL's shift). One init snapshot (`sharc_waverider_voice.py --fresh`, its own check FAILs, as before), copied into `al117/out/waverider/` (the snapshot is keyed by stock and the reader, not by our image).
- **New since pass 27:** v1.16 released; `gate/frame` `fea8764e` (AK taken), `f3b8da93` (F67's tool), `dc7e0636`, `78221f17`, `5811af4a`; `stab/big117` (v1.17-t1's work, the send effects at rest, `0143786b`); the replies to pass 27 and to F67 (accepted; two questions: FM DRUM, and FM TONE's four sites by the encoding).
- **Checked:** AK as taken (as offered, plus the three gaps). The guard reads the send words the mix uses in that block (each written once before our entry, read once after).
- **New: F68** (medium; `stab/big117`): a resting send effect that a moved setting wakes runs in that block with no time held (`scripts/audit_fx_wake.py`: 0.972 of a frame, 1.096 with 100,000 more stock cycles before us). **Trial AL** (`docs/qa/data/f68-trial-AL.patch`): rest one block more; 0.842. The step `fxrest` with one more check (`docs/qa/data/f68-step-fxrest-check.patch`) fails on `0143786b` and passes under AL with its move check one block later (all eleven).
- **Answered:** FM TONE's four sites are the same form as the build session's `G12_FX_SITES` (one is the same word): rule 1 is right there; pass 27's lean withdrawn; take AH whole, name FM TONE and FM DRUM as not compared. FM DRUM's silence is its test page (`m4.init_sound`'s type-2 page has its level slots at 0; slots 42, 43, 46, 47 or 50..54 at 0x4000 make it sound; `scripts/audit_fmdrum_cover.py`).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-28-f68-moved-setting-wakes-resting-effect-unbudgeted-trial-AL-2026-12-23.md`. No message to the owner: no unit risk (one late block, not lasting; not released), no decision only he can make. The owner's page unchanged.
- **Traps:**
  - In this runner no track's sound reaches a send effect's input (tracks are -0.0 after stock's chain): the send-to-wake path cannot be run until AH.
  - `0x26c3b8` (fxrest's "tempo") did not follow the frame's tempo word (offset 216) in the runner: a `--move tempo` run shows nothing.
  - `audit_reserve.run(..., extra)` adds `extra` to every clock reading from our entry on: the way to put stock's share before us nearer the unit's.
  - The step `fxrest` takes about nine minutes alone; one at a time (it holds about 3 GB).
- **Long task under way: F57/F58 to the end.** Where it stands now:
  2. FM TONE under AH: rule 1 is right at its four sites (by the encoding), and its page is not the cause either (under AH with every 0 slot at 0x4000 it stays silent; done this pass on `ah116`). Pass 25's lead is ruled out too (done this pass): the five voice words `+0x8`, `+0xc`, `+0x3c`, `+0x70`, `+0x74` get the same values from the same writers under rule 2 alone (sounds) and full AH (silent). What differs: under AH FM TONE writes voice 0's `+0x164..+0x200` (`0x241410..0x2414ac`, the four sites' unscaled targets; `docs/qa/data/pass28-fmtone-voice0-writes-AH-vs-rule2.json`). Done too: FM TONE's render reads a coherent set of pointers from voice 0's `+0x15c..+0x188` under AH, and the wrong words in voice 1's block under rule 2 alone (it "sounds" by misreading). Under AH five words it reads are 0 (`0x24141c`, `0x241420`, `0x241424`, `0x241428`, `0x241434`). Likeliest reason: pass 27's skipped block `0x1c6530..0x1c65a2` (the 1.0 and 0.375 writers), skipped because the flag `0x2ffb40` is 0, because rule 2 puts `0xffffffff` from `0x1c06ba` and `0x1c55b5..0x1c55cd` into voice 0's operator words `0x241360`, `0x2413e4`, `0x241468`. **Next:** rule 2 at `0x1c06ba` and `0x1c55b5..0x1c55cd` by encoding, against Swarmer's `0x1c8638` and F58's `0x1c99f3`, where it was measured right (the probe patches' `DNFW_AH1LOG` covers rule 1 only: add the same log to rule 2's `step`); then, if one differs, AH with rule 2 not there and FM TONE's five words. Swap snapshots by hand (`ah-both`, `ah-rule2`: keyed by the image, not `DNFW_AH`). FM DRUM: done (its page; it sounds under AH and on `stab/big117` alike, with the same samples, and reaches the end of the chain on track 0).
  3. The voice check with a struck note under AH; `park`, `mnm`, `perc` and `scenes` under AH; AH on the stereo line's runner.
  - To rebuild `ah116`: `477e8f25` + `f53-trial-AC-main.patch` + `f57-trial-AD.patch` + `f58-trial-AH.patch` + `pass22-runner-probes.patch` + `pass27-runner-probes.patch` (`patch -p1 -F1`), the bench's `make_00_resources.py`, then `sharc_waverider_voice.py --fresh`.
- **Next pass otherwise:** the decision on F68 and AL; v1.17-t1's gate (its `fxrest` step, F67's floor, AH); the meaning of `0x26c3b8`.

### Pass 29, 2026-12-23 22:47 to 2026-12-24 01:15 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh`, the stock files from the project's files (all five sha256 as the manifest), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. Worktree `/home/claude/dn2/sc` (`stab/stereo-cost` `e84875c4`), gone with the container. Two init snapshots: the default (`m2_init_75fdd2cdcbab_g13`) and rule 1 everywhere (`..._g13_g12w`, `DNFW_G12_WIDE=1 sharc_waverider_voice.py --fresh`, stopped or FAILing after the snapshot is written; both keyed by env, not by hand).
- **New since pass 28:** `stab/big117` `4f93bc85`; `stab/stereo-cost` to `e84875c4` (G14 and `chain_init_repair`; the batch PCM reader; PARK's bound `9596a69f`; PARK rewritten `60739a1a`; `emacfix` and `cfframe` `e84875c4`); three handoffs to the auditors (four voices; PARK never ran on a unit; the emulator halves every parameter). No reply to pass 28.
- **Owned:** PARK's bound (`0x2c0000..0x2c2000`) was my trial AB's (pass 18), from the runner's frame page; v1.12 to v1.16 parked nothing on a unit.
- **Checked:** `9596a69f`'s bound; no other runner-placed address in shipped code (sweep of `0x2c....`); step `park` PASS on `e84875c4`, default rules and rule 1 everywhere alike; `60739a1a` read (addresses, state, registers, phase logic); `emacfix` (92/94 wrong before, 0 after; the arithmetic); G14 = AD's second part. AL applies cleanly to `e84875c4`.
- **New: F69** (medium for the gate): with stock WaveTone on 16 tracks, the repaired default runner still has only tracks 0, 4, 8, 12 after the chain; copying the two per-track tables too changes nothing; rule 1 everywhere gives all sixteen, track 0 bit for bit. The repaired words differ from the rule-1 init in 1,012 words (`scripts/audit_chain_equal.py`, `audit_chain_init_dump.py`).
- **New: F70** (low): a setting moved while an FM TONE voice is parked reaches its next note late (slot 26 Ratio C -47 dB, slot 50 -36 dB on the strike block, then a glide falling ~5 % a block; controls clean) (`scripts/audit_park_moved.py`, all 37 slots: 26, 50, 52, 58, 39, 43 differ; 25 changes the sound with no difference; 29 change nothing in this sound). park.asm's own time measured: 976 to 1,480 instructions a block, up to 5,632 with sixteen voices read (`scripts/audit_park_cost.py`). F69's third row: the rule-1 snapshot under the default run-time rules still gives four voices (run-time sites).
- **Corrected:** pass 28's FM DRUM answer (its silence was the tuning word `+0xa58`; with 4400 and rule 1 everywhere it sounds on all 16 tracks, the page as it is); FM TONE's voice block is 0x240, not 0x348. **Closed:** the long task's item 2 (FM TONE sounds under rule 1 everywhere with the tuning word: 0.048 on all 16 tracks).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-29-park-bound-was-mine-f69-chain-repair-f70-park-moved-setting-2026-12-24.md`. The owner's page updated (PARK never acted on his unit, my mistake; the v1.12 check replaced by one for the coming test build). No message to the owner: no unit risk, no decision only he can make.
- **A slip:** the pass's first commit (`2d5c7f5c`) went out authored "Claude <noreply@anthropic.com>" (the container's default), not De-Pattern. No owner name in it; not rewritten, since force-push is not allowed. Every later commit is De-Pattern's. Next container: set `git config user.name/user.email` in the clone before the first commit.
- **Traps:**
  - `audit_chain_equal.py` and step `park` take one heavy job's memory (about 1.7 GB); step `park` takes 16 to 18 minutes now (16 runs of 48 blocks).
  - `DNFW_G12_WIDE=1` picks both the snapshot (`_g12w`) and the run-time rule: one variable, read at import and at each step.
  - `chain_init_repair` is called inside `init_on`: patch `R.chain_init_repair` (module global) to widen it, as `audit_chain_equal.py --also` does.
- **Long task under way: F57/F58 to the end.** Item 2 is done (above). **Next, item 3:** the voice check with a struck note, `park`, `mnm`, `perc` and `scenes` under rule 1 everywhere on `e84875c4` (`DNFW_G12_WIDE=1`, its snapshot); then the after-chain steps with stock machines off tracks 0, 4, 8, 12 (F69).
- **Next pass otherwise:** the decisions on F68, F69, F70; FM TONE in `cfframe` if taken; the 416 wrong words' offsets against F61's header table; v1.17-t1's gate.

### Pass 30, 2026-12-24 16:47 to 19:36 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files (all five sha256 as the manifest; `bench_selfcheck` 162 OK). `git config` set to De-Pattern in both clones before the first commit (pass 29's slip not repeated). Worktree `/home/claude/dn2/v117` (`stab/v117` `52d6ba5f`, from the bench's repo, its `00_Resources` by `make_00_resources.py`), gone with the container. Snapshots: the default (`..._g13`) and rule 1 everywhere (`..._g13_g12w`), each by `sharc_waverider_voice.py --fresh`, stopped once written.
- **New since pass 29:** the reply to passes 28 and 29 (F68 and F70 accepted, F70 fixed by a still-page rule; F69 after this build; F67 and F61 with F69); `stab/v117` (`23af18ec` F68 and F70, `4bf12a2e`, `52d6ba5f` flexplay); `stab/loop-regs` (`regs.py`, VO-6, DENS, the track effects); `stab/gate-reuse` `68411a22`. The v1.17-t1 gate in its 7th stretch on `0d6ae7bd`, 0 FAIL (the build session's log).
- **Checked:** F68 = trial AL line for line; F70's rule read line by line (both parities, the wake path's registers, `PSUM` not zeroed: nit); `b25c1c91`'s DENS limiter (it could not act: `wx` clamped, w + y1 = TOP).
- **Answered:**
  - `regs.py`'s liveness: sound for both programs it runs on. One entry each; every transfer of a form it reads; no jump into a moved loop's body; no count word reached by an index register; no `PASS` init. `scripts/audit_regs_check.py` on PERC's and SMP's text before and after the pass. **F71** (nit, latent): three things it takes on trust.
  - A word outside 25..65 that FM TONE smooths while silent: none in the track's slot. 32 parameters, FILTER and LEVEL; `scripts/audit_park_outside.py`, `docs/qa/data/pass30-park-outside-page-t0.json`. Outside the slot, the track's NOTE word (with no trigger bit) and MASTER TUNE reach the next note: MASTER TUNE 440 to 432, -54 dB with PHASE RESET on (a glide) and -10 dB with it off (the kept phases, the whole note); the NOTE word with no trigger, -44 dB on the strike block (with PHASE RESET off, more than the note): **F72** (low). The pair is RIFT's F128, confirmed on `stab/v117` under rule 1.
- **The 192-block wait:** measured under rule 1 everywhere for slots 26 and 50 moved at block 3: parked from 203 (3 + 192 + 8), the next note to the control. Step park's own "moved before the park" case never parks, so it does not show this.
- **Odd track:** track 1 under rule 1: parameters 25 and 65 wake it at the move, the pair stays parked (1.7e-4), as on track 0 (`pass30-park-track1-edges-pair-rule1-everywhere.json`).
- **Evidence for F69:** the default rules misread stock's SRR on track 0: -30 dB / -41 dB that rule 1 everywhere takes to the control exactly. I nearly reported it as a park fault; RIFT's clean row for 96 is what made me run it again. **Trap:** a park, rest or chain difference under the default rules is not a finding until it is seen under rule 1 everywhere.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-30-regs-liveness-sound-park-outside-page-srr-was-the-runner-2026-12-24.md`. The owner's page: a knob-in-the-gap step added to the test-build check, and a pass-30 note. No message to the owner: no unit risk, no decision only he can make.
- **Long task:** F57/F58 item 3 (every step under rule 1 everywhere) is the build session's by F69's decision; closed here as handed over. **Next pass:** check that run when it comes; the decisions on F71 and F72; pan and LEVEL measured at the main mix (the runner reads the track buffer before them).

### Pass 31, 2026-12-24 22:47 to 01:05 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the stock files from the project's files (all five sha256 as the manifest), with `BENCH_UNICORN_REBUILD_MAY_DIFFER=1` (the local Unicorn rebuild's normalised hash differed; the archived library is used, as the script allows); `bench_selfcheck` 162 OK. `git config` set to De-Pattern in both clones before the first commit. Worktrees `/home/claude/dn2/v118` (`stab/v118` `0d3ac60d`) and `/home/claude/dn2/v117t` (`52d6ba5f`, for the cost comparison), gone with the container. Snapshots: the default (`..._g13`) and rule 1 everywhere (`..._g13_g12w`), each by `sharc_waverider_voice.py`, stopped once written (about 2 minutes each now).
- **New since pass 30:** the replies (`REPLY-dn2mk2-to-rift-and-auditor-control-all-and-pass-30`, `...-park-sum-widths`): F71, F72, PSUM's zeroing accepted; the sibling's F132 taken. `stab/park-swap` `2ca6a8b9`, `55a7a6fe` (F128, F72, F132, `check_widths.py`); `stab/ctrlall` `a276c623`; `stab/v118` (`01740cb1` F71, `0d3ac60d` the save while loading, 1.18-t1). No firing message.
- **Checked:** F72 line by line, and on the runner under rule 1 everywhere: MASTER TUNE and the NOTE word wake the voice (track 1, and track 0 with PHASE RESET off, read to block 55), the next note the control's (1.1e-33). The sibling's pairs wake it. F71: PERC and SMP regenerated byte for byte the committed texts (189/105, 15/1, 0 refused); item 2 looks one way only (nit, in the report). `check_widths.py`: 0 on every object.
- **New tool:** `scripts/audit_psum.py`, park.asm's sum in Python; held to park.asm's `PSUM` words on the runner (30 blocks, tracks 0, 1, 6, 15, random pages: equal on every one). `sweep` compares four sums; `blind` finds the values a page's sum misses.
- **New finding: F73** (nit): the turned sum plus the plain sum shifted up 8, in one word, misses one fine value of one slot a page and 1.8e-4 of two whole-value moves on one block; both confirmed on the runner (-44 dB, -39 dB). Two words miss nothing tried.
- **Measured:** park.asm's time, sixteen FM TONE voices: 4,528 instructions a block summing (2,840 on v1.17-t1), 8,175 to 9,061 when all are read before they park, 4,968 parked (`audit_park_cost.py --still-at`).
- **Pan, volume and LEVEL at a parked voice's next note** (`scripts/audit_park_mix.py`, the sixteen voices' buffers after stock's pan stage, `0x257ee8 + 0x100 v`; MIX_BUF reads 0.0 in this runner, whose FX and master path are not modelled): pan hard left and right, volume (90) and the header's LEVEL moved while parked: not woken (not in the sum), and the next note is panned and levelled exactly as without park (1.3e-7 to 2.2e-7 relative, as the control). 86..88 do not reach those buffers (the send bus is not modelled).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-31-f72-closed-f73-sum-misses-two-words-f71-checked-2026-12-24.md`. The owner's page: a MASTER TUNE step for the build after v1.17-t1, and a pass-31 note. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - `audit_park_outside.py` is about 3 minutes a case under rule 1 everywhere (two runs of 48 blocks).
  - The runner stops at the engine call's return: the driver's master-mix call (sw `0x1c9fd2`) never runs, and MIX_BUF is 0.0 there. Read the voices' panned buffers instead; the sends and the master need the FX path, which the runner does not model.
  - The firmware clone was left at a detached commit after a `git checkout` to read code: check out `audit/stability` before writing, and read other commits with `git show` or a worktree.
- **No long task under way.** **Next pass:** the decision on F73; the build session's F69 run (every step under rule 1 everywhere) when it comes; the two questions on CONTROL ALL and the save race. The sends (86..88) and the master at a parked voice's next note need the runner's FX path, or a unit.

### Pass 32, 2026-12-25 16:47 to 18:15 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (sha256 as the manifest), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. `git config` set to De-Pattern in both clones before the first commit. Worktrees `/home/claude/dn2/v119` (`1b699649`, as built), `v119g` (the F74 control patch only) and `v119am` (trial AM: the band constants, regenerated and assembled, plus both step patches), gone with the container. Snapshot `_g13` by `sharc_waverider_voice.py --fresh`, stopped once written (2 minutes).
- **New since pass 31:** no reply to pass 31 (F73, F55 wait). `stab/v118` `da4fc104`/`f44518a2` (F71 item 2), `01269e79` (CONTROL ALL rewritten), `b3bfc590` (the dropped load, pass 31's question), `599fc5fc`/`b0a902f8` (PI-ML and MD products), `777d9a9d` (memmap for F72); `stab/v119` `1b699649` (the sibling's F138 as TICK_LEFT, 1.19-t1; its scene not yet run by the build session). v1.17-t1 published; v1.18-t1's full gate in its 4th run (the build session's worklog). No firing message.
- **Checked:** TICK_LEFT is BK exactly; the sibling's F139 does not apply (nothing reads PERIOD). F71 item 2 closed (both programs regenerate byte for byte). `01269e79` and `b3bfc590` read, right; pass 31's two questions answered by them.
- **Run:** `lateguard` on `1b699649` FAILs (the F30 control): **F74**. A working control (five same-length swaps) PASSes 4 of 4 on `1b699649`. **F75**: readings outside the band (past 66,333 late, or under 600,000 after one) never reach TICK_LEFT; measured with `scripts/audit_late_tick.py` (new): 150,000 late ends +35,669 past its tick as built, in time under **trial AM** (band 333,334..1,000,000, 0 bytes). AM's tree: `lateguard` with a new 1.2-frame case 6 of 6; `guard`, `lockout`, `pageslip`, `reserve` PASS; `scenes` 9 of 9. A 200-block soak with random late starts to 300,000: 9 blocks past their tick (606,576) as built against 4 (207,078) with AM, 3.8 % more voice-blocks left out; with late starts to 120,000 only the start-up blocks differ (this runner has 110,000+ to spare on time). **F76** (nit, read): `STREF`'s whole-note promise judged on one late block's time left.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-32-lateguard-fails-on-v119-f74-band-edge-f75-trial-AM-2026-12-25.md`. The owner's page: a pass-32 note (nothing for him to do). No message to the owner: no unit risk (F74 stops the gate, it does not pass a bad build), no decision only he can make.
- **Traps:**
  - A same-length swap matters: selas gives `R9 = R10 - R9` 4 bytes and `R9 = PASS R9` 2; a byte swap of unequal length shifts the program and the runner stops at block 0. Assert lengths in any object patch.
  - `sleep` in one tool call is cut at 2 minutes: poll at 100 to 115 s.
  - In `audit_late_guard.py`'s scene the late block's LIMIT is usually `tail_limit`'s floor P'/4, not `P - TAILX - P/8` (TAIL 206,500 plus 197,000 held for the send effects): read a late block's LIMIT against the floor first.
- **No long task under way.** **Next pass:** the decisions on F74, F75, F76 and F73; if AM is taken, run `lateguard` and the soak on the build's own tree; v1.18-t1's gate result; the build session's F69 run when it comes.

### Pass 33, 2026-12-25 22:47 to 01:30 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (sha256 as the manifest), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. `git config` set to De-Pattern in both clones before the first commit. Worktrees under `/home/claude/dn2`: `v119` (`27d39fec`), `v119p` (`1b699649`, the control with `--band`), `v119s` (`27d39fec` + the F76 gate-case patch), each given `00_Resources` by `tools/make_00_resources.py` and the snapshot copied in; gone with the container. Snapshot `_g13` by `sharc_waverider_voice.py --fresh` (2 minutes; the script itself then FAILs its own checks, as always).
- **New since pass 32:** `REPLY-dn2mk2-to-stability-auditor-pass-32` (F74, F75, F76 taken; F138 nit as 20,000; F73, F55 held; a scene for F76 wanted); `stab/v119` `2811e54a` (the three) and `27d39fec` (PROTO guard); notices on main. No firing message. v1.18-t1's gate still running (run 7 cut at 2 h, no failure).
- **Checked:** `2811e54a` read; perc.asm and smp.asm regenerate byte for byte on `27d39fec` (PERC 133,022 bytes). `lateguard` 6 of 6 PASS (the build session's numbers to the cycle). The soak on the build's tree equals trial AM's (5 blocks past, 321,397). `27d39fec` read, right. **F74, F75, F76 closed.**
- **Measured:** F76 with `scripts/audit_late_stereo.py` (new): four stereo notes struck on a block X late. The build promises three slots, as on time, up to 133,333 late, ending in time. The code before it (`1b699649` + AM's band) gave 2, 1, 0 at 50,000, 100,000, 133,333: notes mono for their whole length. At 200,000 and 300,000 the cost moves (an owed stereo start, +3,510 or -17,170 cycles of overrun against the control).
- **Offered:** the F76 gate case, `docs/qa/data/pass33-lateguard-f76-case.patch` (control: `R10 = 0x9daca; R10 = R10 - R8` → `R10 = PASS R13; R10 = R10 - R8; NOP; NOP`, same 8 bytes); 8 of 8 PASS on `v119s`, +69 s.
- **New finding: F77** (low): looping stereo notes beside an over-subscribed PERC are left out twice and ended on time (8 TRX-CY: 1 of 4; 12: 3 of 4; mono: none). Sample part's overhead (4,839 for three voices) + PERC's 1,054 past LIMIT_PERC exceed the ~2,000 between a stereo voice's `EX_KEEP` (× 17/16) and its 12,000 admission floor. No trial.
- **Does not apply:** the sibling's F141 (no lock order here).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-33-late-block-fixes-closed-f76-measured-gate-case-f77-stereo-reserve-2026-12-25.md`. The owner's page: a pass-33 note. No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - Copying an audit script over a tree's own copy of the same name (`audit_late_guard.py`) changes what that tree's gate step imports. Copy only new files into a tree, or `git checkout` the tree's copy before a gate step (done here; the copy differed in `main()` only, so the step's result stands).
  - selas gives `Rn = Rn op Rm` 2 bytes but `Rn = Rk op Rm` 4: an object swap that changes a source register changes the length. Pad with 2-byte `NOP;` and assert lengths.
  - The runner's block 0 ends ~118,000 past its tick, so under AM block 1 measures and learns that tail (TAILX ~400,000), and under v1.05's band it does not (~373,000; STREF 0 until block 3). Compare trees from block 4 on.
  - `audit_late_stereo.py` reads the stereo words from the state handed to the next block's unpack (the runner runs a state in place).
- **No long task under way.** **Next pass:** the decisions on F77 (if a trial is wanted: the share × 1.25, the scene at 8 TRX-CY as its case), F73 and F55; whether the F76 gate case is taken; v1.18-t1's gate result; the build session's F69 run when it comes.

### Pass 34, 2026-12-26 16:47 to 19:10 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (sha256 as the manifest), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. `git config` set to De-Pattern in both clones before the first commit. Worktrees under `/home/claude/dn2`: `v120` (`stab/v120` `86254188`), `v119` (`f1c8c6e9`), `v120an` (trial AN + the AN gate case), `v120ao` (trial AO + the AO gate case), `v120ap` (trial AP + the AN gate case); each with `00_Resources` (`make_00_resources.py`), the `_g13` snapshot copied in, and `audit_late_stereo.py`/`audit_late_tick.py` copied (new files only); gone with the container. Snapshot `_g13` by `sharc_waverider_voice.py --fresh` (2 minutes, FAILs its own checks as always). v1.19-t1's published build (`builds`, `f23304ee`) copied to the scratchpad for the ColdFire controls.
- **New since pass 33:** `REPLY-dn2mk2-to-stability-auditor-pass-33-2026-12-26` (F77 accepted for the build after v1.19-t1, a trial wanted: AN first, AO as comparison, the cost with no over-subscription, the gate case at 8 TRX-CY; F76 gate case taken; F73, F55 held; the ask: older controls quietly covered); `stab/v120` (5 commits, no DSP change); v1.19-t1 cleared and published (17:03). No firing message.
- **Checked:** `4bd42b40` = my F76 patch line for line; `lateguard` 8 of 8 on `stab/v120`'s step code (AN and AO trees).
- **Measured:** the sample part's overhead (entry 3,670 mono / 3,840 stereo, once; 120 to 150 a voice). F77's scene at 4, 8, 12 TRX-CY and 8 mono on as built, AN, AO (AP at 8 and 8 mono).
- **Built:** trials AN (fixed term, 26 bytes), AO (x 1.25 share, 0 bytes), AP (AN + `SMP_IDLE_FLOOR` 8,000; perc and smp regenerated). Gate cases in step `reserve` for AN and AO: 6 of 6 each (129 s, 137 s). AN: `guard,lockout,pageslip,lateguard` PASS (477 s), `scenes` 9 of 9 (1,155 s; PERC 58 vs 3 voice-blocks out in F36's 8-sample case). AO: `lateguard` 8 of 8 (265 s). AP: `scenes` 9 of 9 with no PERC voice-block left out anywhere; step `reserve` with the AN gate case: the build passes, the AN-terms control does **not** end a note (AP's lower admission floor fixes F77 by itself), so AP's control must undo the floor too.
- **New findings:** **F78** (gate tooling, medium): F31, F32, F33, F34, F40 put no pressure on the guard on `stab/v120` (28,570 to 83,505 under LIMIT, nothing of the judged kind left out); F40 at `extra=40000` bites and passes. **F79** (sound, medium): beside eight ringing samples with our entry +60,000, a TRX-BD plays 0 of 8 notes while our voices end 27,000 under LIMIT; trial AP plays 6 of 8.
- **Read:** v1.20's ColdFire changes (bank-at-a-time list, SAMP knob, RIGHT/LEFT): no stability issue.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-34-f77-trials-an-ao-ap-f78-scenes-no-pressure-f79-drum-locked-out-2026-12-26.md`. The owner's page: a pass-34 note (nothing for him to do). No message to the owner: no unit risk, no decision only he can make.
- **Traps:**
  - A guard constant shared by PERC and the samples (`SMP_IDLE_FLOOR` is read by `sampler/program.py`'s admission too): regenerate **both** `gen_perc_asm.py` and `gen_smp_asm.py` before `gen_waverider_sharc.py --assemble`, and check `git diff --stat` shows `smp.asm` changed.
  - step `reserve`'s 12-voice check equals the cap only by accident (12 x 25,000 = 3/4 of 400,000); any RESERVE term breaks it. The gate-case patches fix it.
  - `R11 = 0xfa0` (4,000) is in PERC three times: a constant swap needs the instruction after it in the pattern. selas gives a 16-bit immediate (0 too) 4 bytes, a `LSHIFT` 6.
  - A coupled ColdFire control whose break stops the take (`flex --break notrig`) runs all 320 periods (about 15 minutes) after its failing link: stop it once the documented FAIL line shows.
  - Killing a queue's bash loop does not stop its running child; and `pgrep -f queue.sh` does not match `queue2.sh`.
- **Long task under way: the controls census.** Done: the SHARC steps (in-gate vs once-by-hand vs none), F78 measured. **Next:** the ColdFire steps whose controls the gate never runs, on v1.19-t1's published build from the `v119` worktree (`DT2_SECTIONS`, `DT2_MAIN_IMG`, `DNFW_EMU_FLAGS`, `DNFW_LOWTRAP`, `DNFW_HEAPTRAP` as `ship_gate`'s `EMU_ENV`): `emu_coupled_flex.py --break` nosamp, wrongbuf, noclear, nohold, `--pool --break poolsamp`; `emu_coupled_mute.py --break` nomute, notake, noplay (the build: `git show origin/builds:test/v1.19-t1-LIGHTDRUMS/DN2mod_v1.19-t1_LIGHTDRUMS_OS1.11.syx`, or a newer published one with its own source tree; `emu_fine_knob.py` runs with `digikit/.venv`'s python, the coupled ones with PyPy). Done: flex notrig (fails at 1b, as recorded), fineknob offby1 (fails, 16 minutes). Then the remaining 60-odd ColdFire steps' controls by reading. **Next pass also:** the decisions on F77's trial, F78, F79; if AP is wanted, `stress`, `smp`, `stereo` on it.

### Pass 35, 2026-12-26 22:47 to 2026-12-27 01:10 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (sha256 as the manifest), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. `git config` set to De-Pattern in both clones before the first commit. Worktrees under `/home/claude/dn2`: `smear` (`feat/smear` `83f0bbff`), `v120` (`stab/v120` `80d22afe`), `smearg` (`83f0bbff` + the F80 gate-case patch), `smearq` (trial AQ), `smearr` (trial AR), `v119` (`f1c8c6e9`, for the ColdFire controls); each with `00_Resources` (`make_00_resources.py`) and the `_g13` snapshot; gone with the container. Snapshot `_g13` by `sharc_waverider_voice.py --fresh` in `smear` (2 minutes, stopped once written).
- **New since pass 34:** `REPLY-dn2mk2-to-stability-auditor-pass-34-2026-12-26` (AP taken in `c8c11247`; the F77 gate case taken with a control undoing AP, at 12 TRX-CY; SMEAR's reserve and the end mark's move; three asks); `feat/smear` (`c8c11247`, `83f0bbff`), `feat/smear-ui` (VERSION 1.20-t1, `8b4375e3`, being gated step by step per the bench's worklog), `stab/v120` `10980f97` (a FLEX check). No firing message.
- **Checked:** `c8c11247`'s AP lines = my patch; every DSP object regenerates byte for byte on `83f0bbff`.
- **Answered:** the 8-voice control's silence is F80 (perc.asm's `R8 = 0x1f40;`, the stereo floor, not restored), measured with `audit_smear_mark.py` (new); the end mark's place (right); SMEAR's reserve (F81).
- **Measured:** SMEAR's stage's own time (2,318 / 4,468 / 9,526), 14 TRX-CY + SMEAR as built, AQ, AR; the F77 ring scene on both trees and both controls at 8 and 12.
- **Run:** step `reserve` with the F80 patch, 7 of 7 (97 s); step `smear` on trial AR, 11 of 11 (486 s).
- **New findings:** **F83 (URGENT, UNIT RISK)**: `REC_STAGE` `0x2E0500` since `634dbe2d` is `ping.asm`'s code; staged every block; step `strec` passes with ping's code overwritten (`audit_stage_code.py`, new). **F80** (gate tooling, low), **F81** (sound, medium; trials AQ, AR), **F82** (gate tooling, nit).
- **Handoffs:** `claude/HANDOFF-auditor-to-dn2mk2-URGENT-pass-35-f83-recorder-staging-on-shared-tail-code-2026-12-26.md` and `claude/HANDOFF-auditor-to-dn2mk2-pass-35-f80-control-f81-smear-left-out-f82-2026-12-26.md`. **Owner:** one UNIT RISK message (F83: don't flash v1.20-t1 or any SMEAR or stereo-recording build until it is fixed; no published build has it), and the page's top item.
- **Traps:**
  - The runner executes our code objects from its decoded copy, not from DSP memory: a store over code is invisible to every SHARC part and to the coupled steps. Check the words at a code object's address against the built object (`audit_stage_code.py`) whenever a data address moves.
  - A constant shared by two code paths can be loaded in two registers in one object (`SMP_IDLE_FLOOR`: `R12 =` in `perc_limit`, `R8 =` in `perc/program.py`'s stereo figure): a control that swaps instructions must find every load (grep the `.asm` for the value, not one instruction).
  - `audit_guard_scenes.py`'s `smear=N` puts every SMEAR voice on track 0 (F82): use `smear=1`.
  - `SMR[k]` in the scene tool holds the words at block k's start: block b's cost is `SMR[b + 1]`.
  - The default Bash timeout (2 minutes) stops a foreground runner job; put anything over 90 s in the background.
- **Long task under way: the controls census.** Done: the SHARC steps (pass 34); the ColdFire steps sorted by whether their gate code runs a control (`docs/qa/data/pass35-coldfire-steps-controls.txt`: 22 of 71 do); of the 49 without, 39 read (positive checks or a contrast of their own; one nit, `keepsamp`); the hand-run controls on v1.19-t1's published build: `flex` nosamp (FAIL 6), wrongbuf (FAIL 6), noclear (FAIL 9b), `mute` nomute (FAIL 1), notake (FAIL 1d), each as documented (16 to 20 minutes each but nomute's 2). **Next:** `mute --break noplay` (expect FAIL 1d) and `flex --pool --break poolsamp` (expect P1), the same way (a queue that stops each 20 s after its first FAIL; `ship_gate`'s `EMU_ENV`; the `v119` worktree needs `out/waverider/m2_init_75fdd2cdcbab_g13.snap` copied in); then read `fuzz`, `kbrec`, `cfframe`, `flexplay`, `flexrestart`, `flexlag0`, `fineswap` (their scripts' own judges, no break modes); then the 22 with a control in the gate: is each control run, and matched to its own failure?
- **Next pass also:** the decisions on F83 (first: check its fix with `audit_stage_code.py` and the static check), F80, F81, F82; AP's `stress`, `smp`, `scenes`, `stereo` results; whether the v1.20-t1 gate's `memmap` flagged `0x2e0500`.

### Pass 36, 2026-12-27 16:47 to 19:20 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` copied as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 168 OK. `git config` set to De-Pattern before the first commit. Worktrees under `/home/claude/dn2`: `ui` (`feat/smear-ui` `2603c11f`), `ui2` (`2603c11f` + trial AS, `smp.asm` regenerated), `ui3` (`2603c11f` + the F84 memmap patch), `v119` (`f1c8c6e9`, v1.19-t1's tree); each with `00_Resources` and the `_g13` DSP snapshot (`sharc_waverider_voice.py --fresh` in `ui`, 2 minutes, stopped once written); v1.19-t1's published build at `/home/claude/builds/v119t1.syx`. Gone with the container.
- **New since pass 35:** `REPLY-dn2mk2-to-stability-auditor-pass-35-2026-12-27` (F83 confirmed and fixed; F80, F81 as trial AR, F82 taken; the coupled steps not covered); `feat/smear-ui` `29372929` (F83, F80, F81, F82), `325cf028` (memmap review), `9685453e` (SMEAR in the sample machines' lists; `order_live`), `4384a842`..`e1a8f098` (recplay script), `2603c11f` (restart check's R0). 1.20-t1 (`9e480138...`) is in its standalone steps, the full gate next. No firing message.
- **Checked:** F83's fix (static scan of 5,215 address constants; every L1 code object and its padding read back through `strec`, 1,370 times, 0 changed; all DSP objects regenerate byte for byte); F80, F81 (AR with AQ), F82 as my patches. The owner's page: the F83 hold lifted for gate-cleared builds from `29372929` on.
- **Read:** `9685453e` (no issue), `325cf028` (no issue), `2603c11f` (right; `rt_poll` lags 100 ms after a track becomes FLEX: a refusal, noted), the recplay commits (test-side).
- **New findings:** **F84** (gate tooling, medium: the write-over-code rule lists only our objects, pads by size, and the coupled steps run without it; `audit_exec_writes.py`, `audit_coupled_codewrite.py`, `docs/qa/data/pass36-f84-memmap.patch`); **F85** (DSP hardening, low, a crash if ever hit: `tdm_rx`'s signed bounds let an offset with bit 31 set write anywhere, ping's code included; no path from the ColdFire today; trial AS, 2 instructions, passes `link`, `strec`, `tdm`; `audit_link_offset.py`).
- **Measured clean:** every executed instruction against every L1/L2 write through `strec`, `smp`, `smear`, `plate` on `2603c11f` (23,540 / 34,492, 0); `emu_coupled_flex.py` on v1.19-t1 under both rules (20,354,366 writes, 0; its plant control hits).
- **Measured on F85's scene under the memory map:** the tree's `sharc_memmap.py` reports 0 writes over code for a packet over stock's per-block routine (only "NEW memory for smp"); with the F84 patch, 82 and rc 7. F85's gate case in step `tdm`: PASS 7/7 on trial AS, FAIL on the tree as built.
- **Census:** reading done (the 22 "control" steps sorted: real negative controls matched to their own failure line, negative-control facts, knob-only mentions, past-build controls; the seven own-judge scripts bite). Hand-run controls on v1.19-t1: `mute --break noplay` FAIL 1d (1,621 s), `flex --pool --break poolsamp` FAIL P1 (1,296 s); `nohold` not run (time). 9 of 10 confirmed.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-36-f84-code-writes-f85-link-offset-2026-12-27.md`. **Owner:** no message (no unit risk, no decision); his page: the F83 hold lifted for gate-cleared builds from `29372929` on, and a pass-36 note.
- **Traps:**
  - `sharc_memmap.owner(pc)` returns an object's name ("smp", "perc", ...) or "stock", never "ours": test `!= "stock"`. My first plant controls were void for that (the overlap verdicts were not: they take every write).
  - A coupled run under both rules is slower (`flex`: 2,047 s whole; pass 35's `noclear`, stopped at 9b, 1,140 s); `emu_coupled_mute.py` forks a copy for link 1d, so a control failing at 1d takes about 27 minutes.
  - `pkill -f` with a pattern that also appears in the watcher's own command line kills the watcher: write the pattern as `nohol[d]`.
  - The 2-minute Bash timeout stops a foreground `sleep 120`: wait in steps of 115 s or less.
- **Long task under way: the controls census.** Done but one: `flex --pool --break nohold` on v1.19-t1 (expect M2; about 20 minutes, `ship_gate`'s `EMU_ENV`, the `v119` worktree with the `_g13` snapshot). After it the census is closed; write its summary table (all 10 hand-run controls, the 22 in-gate, the own-judge scripts) in one place.
- **Next pass also:** the decisions on F84 and F85; if F85's trial AS is taken, check its `smp.asm` lines and step `tdm` with the gate case; once v1.20-t1 is published, run `audit_coupled_codewrite.py` with `emu_coupled_flex.py` (and the stereo record-and-play script, `emu_coupled_recplay.py --stereo`) on its build: the coupled stereo recorder path is the one F83 was in. A candidate area: Q-D-47 (a stereo file sent while the project is open plays mono until a restart; the DSP reads the slot's format at every note, `note_is_stereo`, so look at what the ColdFire sends and caches when a slot's entry changes).

### Pass 37, 2026-12-27 22:47 to 2026-12-28 01:20 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 10 minutes). Worktrees under `/home/claude/dn2` from its `repo`: `v120` (`2603c11f`), `v121` (`origin/stab/v121` `33b14f0a`), `v119` (`f1c8c6e9`); each with `00_Resources` (`tools/make_00_resources.py`) and `out/waverider/` holding the bench's `snapshots/sharc/m2_init_75fdd2cdcbab_g13.snap` plus `repo/out/waverider/m2_init_75fdd2cdcbab.{snap,json}`; the audit tools copied into each `scripts/`. Builds from `builds`: v1.20-t1 (`9e480138`), v1.19-t1 (`f23304ee`). `ship_gate`'s `EMU_ENV` in `/home/claude/runs/env.sh`. Gone with the container.
- **New since pass 36:** v1.20-t1 cleared and published (`9e480138...`, source `2603c11f`; its `DSP memory map` PASS: pass 35's question closed); `stab/v121` = v1.20-t1's firmware plus scripts only (`git diff 2603c11f origin/stab/v121 -- csrc src` empty): the panel's held-key fix `783cf384`, steps `flexst`, `reclive`, `stcycle`/`stcycle0`, THRES on CHAN STEREO; `fix/kbhold-release` `834d912b`. No reply to pass 36; no `TAKEN-stability.md`; no firing message. Owner's handoffs read: the RECORDER waiting on FLEX's Q.REC (true as described), the FLEX plan after the freeze.
- **Checked/read:** the panel fix (right); all 19 scripts that press keys through `panelin` directly (13 by name, 6 by `P = c.panel.panelin`): none holds two keys of one row; the same-row `Panel.hold` + `tap` pairs are in `kbhold`, live recording and `emu_slides`' FUNC + RECORD/PLAY/STOP (passed on v1.20-t1's gate anyway). Nits: `Coupled.press` has the wrong call and no caller; a one-place guard in the harness. `stcycle`/`stcycle0`, `flexst`, `834d912b`: right.
- **Measured on v1.20-t1's build** (`audit_coupled_codewrite.py`, now `--pool`): `emu_coupled_recplay.py --stereo` PASS 15, CODEWRITE CLEAN (14,074,459 writes), POOLWRITE CLEAN (only slot 0's take, 35,584 bytes), control HIT; `emu_coupled_flex.py --stereo` PASS to 7s, CODEWRITE CLEAN (33,655,607), pool clean (only buffer half 0's take), control HIT. The DSP's take is 8,896 frames against the plan's 8,888 (whole 32-frame blocks): always inside the 512-byte placement. No finding.
- **Census: closed.** `flex --pool --break nohold` on v1.19-t1: FAIL M2 as documented, every link before it passing (2,611 s); so all 10 hand-run ColdFire controls bite on v1.19-t1. The census table is in the report. No long task is under way now.
- **New findings:** none. **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-37-stereo-takes-write-clean-panel-callers-census-closed-2026-12-28.md`. **Owner:** no message (no unit risk, no decision); a pass-37 note on his page.
- **Traps:**
  - `sharc_memmap.norm()` passes DDR (`0x80000000..0xA0000000`) through as it is; a pool test placed after `norm(a) is None` sees nothing (my first stereo FLEX run's pool count was void for that). A check that can pass on "nothing written" must fail on it: the tool now does.
  - Our objects write stock's DDR by design (the plate's lines, the voices' output blocks, PERC's): a DDR rule must go by `docs/memmap-footprint.json`, not "outside the pool".
  - `sleep 119; sleep 1` hits the 2-minute Bash limit: one sleep of 115 s at most.
  - The coupled runs here take about 2.4 s a period with or without the write checks: a stereo FLEX run about 36 minutes, the record-and-play about 33, `flex --pool` with the M links about 50 (its M1 waits 500 periods).
- **Next pass:** the decisions on F84 and F85 (if F85's trial AS is taken: its `smp.asm` lines and step `tdm` with the gate case); if the build session takes the pool rule or F84's part 3, check it bites (`--pool-plant`, `--plant`). Then a new area: Q-D-47 as a runner scene (stereo voices left out and stolen by the guard, `ST.ANY` back to 0 after every note ends), or the build session's held-key re-runs if they show a step that changed verdict. If v1.21's build is published, the two stereo runs again with the per-write footprint check.

### Pass 38, 2026-12-28 16:47 to 18:58 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK. Worktrees under `/home/claude/dn2`: `v121` (`rel/v121` `08865ef2`), `v120s` (`33b14f0a`, v1.20-t1's firmware and layout); each with `00_Resources` (`tools/make_00_resources.py`) and `out/waverider/` (the bench's `_g13` snapshot and `repo/out/waverider/m2_init_75fdd2cdcbab.*`). v1.20-t1's build from `builds` at `/home/claude/builds/v120t1.syx`. Stock's DSP database: `digikit-wt-sharcemu`'s `uv run python tools/sharcdb.py build /home/claude/dn2/sec111/section_7_BLOB.bin --name dn2-1.11 --out /home/claude/runs/sdb/dn2-1.11.sqlite` (26 s). Gone with the container.
- **New since pass 37:** `REPLY-dn2mk2-to-stability-auditor-f84-f85-taken-f155-settled-2026-12-28` (F84 parts 1, 2 and F85 taken on `rel/v121` `0d698323`; F84 part 3 "for later"; F155 no fault; a question on v1.21's new loops); `rel/v121` to `08865ef2` (v1.21-t1, not gated): the lighter machines, the flag saves dropped, the RECORDER's own settings, hwrules' shift beside a move, click's room, F77's scene with twelve TRX-CY, the gate's PyPy reads; the build session's and the sibling's reuse handoffs. No `TAKEN-stability.md`; no firing message.
- **Checked:** F85 (trial AS line for line; `decode,tdm` PASS, the gate case included); F84 parts 1, 2 as patched, `f8897319` right; the decode part reads all 14 objects (PASS). The reuse fix `08865ef2` read; no published build since v1.13 reused a SHARC pass older than a runner or object commit on its line (`audit_reuse_history.py`).
- **Answered:** the new loops add no instruction shape stock lacks (`audit_shapes.py`: 20 shapes of ours stock never uses, the same in v1.20-t1 and v1.21; control the t17 shift; no immediate shift off DATAEX's rule); the borrowed I3 is right (mdb, L3 = 0 by stock's handler); nits: `ramped()`/`decimate()` docstrings miss I0. F155: the other three sites as said; 0x1c9a3a holds for another reason (F89).
- **New findings:** **F86** (gate tooling, low; my miss: F84's rule sees first parcels only, 18.6 % of stock's code words unwatched; patch + control `audit_exec_span.py`: 0 vs 1; no false failure in `tdm`, `strec,smp,smear`; my two tools fixed); **F87** (gate tooling, low: the decode part's `astat -> astatx` hides plate's MMASK moves; selmap shares the assembler's numbering); **F88** (test gap, low: the shape list in hwrules; the sibling's F156 here); **F89** (function, nit: the mid hook's delayed call reads LT; holds: R2 = 31 and AZ=1 AN=0 measured at every pass; fix `F8 = FLOAT R2;`, 6 bytes).
- **Measured clean (every parcel):** on v1.20-t1's published build, `emu_coupled_recplay.py --stereo` PASS 15 links (14,074,459 writes, 15,598 executed pcs) and `emu_coupled_flex.py --stereo` PASS to 7s (33,655,607, 18,633): CODEWRITE CLEAN, POOLWRITE CLEAN, controls HIT. So passes 36-37's coupled verdicts hold under F86's rule.
- **Read, no issue:** `f782d31f` (fx_back also before YES), PERFORM recording (every parameter record's minimum has a zero low byte), `2e0d2b90`, `jump.c`.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-38-v121-loops-no-new-shapes-f86-f89-2026-12-28.md`. **Owner:** no message (no unit risk, no decision); a pass-38 note on his page.
- **Traps:**
  - digikit's plain `sharc_disasm.disassemble` reads some 16-bit computes as 32-bit `2b` forms (unnamed "shift?"/"alu?" ops); decode our objects with `sharc_core.sequencer.decode_at` (the runner's), at the objects' own `instruction_offsets`.
  - `sharcfn.render_instruction` needs a `LoadedMemory` (`sharcldr.LoadedMemory.from_stream(section 7 bytes)`), not None.
  - The emulator keeps ASTATX as a PartialConst (`.mask`, `.bits`) at `sharc_core.encoding.UREG_CODES["ASTATX"]`, not as an int at 0x76.
  - `sel_i3`'s re-read is relative (bytes' field minus the source's), so a wrong pointer field still fails it: not a blind spot (I wrote one and withdrew it).
- **No long task is under way.** Next pass: the decisions on F86..F89; if F86's patch is taken, its control (`audit_exec_span.py`) on the part it lands in; if F87's fix is taken, plate's two lines gone and the decode part holding system registers to digikit (a control: `DM(a) = ASTAT` put back must fail it); if F88 is taken, its control (the t17 shift) in hwrules. When v1.21-t1 is gated, its record's reuse against the new tracker; when it is published, the coupled stereo runs under the every-parcel rule on its build. Candidate areas: Q-D-47 as a runner scene; Q-D-55 (the bench's 12-28 assessment: whether the guard leaves one DENS voice out on a block cadence), measured on v1.20-t1 and v1.21.

### Pass 39, 2026-12-28 22:47 to 23:35 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 10 minutes). Worktrees under `/home/claude/dn2` from its `repo`: `v120s` (`33b14f0a`: v1.20-t1's firmware and layout, the same `csrc` and `waverider_code.json` as its source `2603c11f`), `v116` (`7d508f08`, v1.16's source); each with `00_Resources` and the `losttake` scene patched in. Builds from `builds`: v1.20-t1 (`9e480138`), v1.16 (`de031df4`); each one's section 3 extracted with `dnfw` into `/home/claude/runs/lt/build*`, and its whole layout as the scene's syms (`syms_all.json`, `syms116.json`: the scene reads `rec_*` too). `ship_gate`'s `EMU_ENV` in `/home/claude/runs/env.sh`. Gone with the container.
- **New since pass 38:** `rel/v121` `9ec0d85c` (the normalised take's reload, the sibling's finding ported; gated now as `146b2a3b`, v121t1k); the sibling's handoff "takes lost without a word" (03:14 UTC, mk2 not tested); the sibling auditor's report 89 (F161). No decision on F86..F89; no `TAKEN-stability.md`; no firing message.
- **Checked:** `9ec0d85c` right by reading (state 4 is the save's own range; the waveform's column maxima make the normalised peaks win).
- **New findings (the sibling's items on this firmware):** **F90** (function, high: lost data; LOAD TO PROJECT and the recorder pick the same slot; a take saved mid-load is replaced at the load's end, in no slot, never in RECORDED, `SAVED n` shown; the other order loses the loaded sample); **F91** (function, medium: a refused save keeps the last 1, a failed one (-1) opens TRIM, and its RECORDED copy is the image's never-written bytes: 20,000 frames of zeros); **F92** (function, medium: a computer's send begun and never ended holds every RECORDED copy and LOAD TO PROJECT until power-off; by reading, `rs_q` survives a project switch and a take ended with the RECORDER closed is never queued for RECORDED). All six fault parts of the scene reproduced on v1.20-t1 and v1.16; its control `losttake0` PASS on both; v1.17-t1, v1.19-t1 and `rel/v121` have the same `lp_poll`, `smp_slot_empty`, `next_empty`, `rs_poll` (read). The patched harness still passes `recstore` and `norm` on v1.20-t1. The sibling's item 4 is by design here (the erase stops the recorder, asks for a restart); item 5 was fixed here on 2026-12-26.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-39-lost-takes-f90-load-and-take-share-a-slot-f91-f92-2026-12-28.md` (v1.21-t1 is in its gate: whether F90 goes in is the build session's call). **Owner:** no message (lost data, not a unit risk; no decision only he can make); a pass-39 note on his page with the workaround (let a LOAD TO PROJECT finish before recording).
- **Traps:**
  - The link16 scenes of one `--steps` run share one machine: a scene that leaves the library held (`losttake` part E) spoils the next one's copies. Run the control first, or each in its own process.
  - Right after `smp_lib_load`, `smp_lib_pending()` is already 1 (the queue counts): the copy starts two `smp_boot` passes later (one takes it from the queue, the next writes its first 64 KB).
  - A failed save needs four 3,000-period waits (`save_window`'s asks): give `run_until` 16,000 periods, not the harness's usual 6,000.
- **No long task is under way.** Eight findings wait for a decision (F73, F86..F92): the limit, so the next pass opens no new area unless some are decided. Next pass: the decisions; if F90/F91/F92 are taken, run the `losttake` scene (or the gate's own version) on the fixed tree's build when published, and its control; check the give-way does not wait for a recording (F161's shape). When v1.21-t1 is gated, its record's reuse against the new tracker; when published, the coupled stereo runs under the every-parcel rule on its build. Candidate areas once under the limit: Q-D-47 as a runner scene; Q-D-55 (one DENS voice left out on a block cadence?).

### Pass 40, 2026-12-29 16:47 to 18:27 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 12 minutes). Worktrees under `/home/claude/dn2` from its `repo`: `v121` (`rel/v121` `6b20a090`), `p38` and `p38b` (`fix/pass38`, `4d750adb` then `4afeefff`), `v121t` (`rel/v121` with trial AT); each with `00_Resources` (the bench's `tools/make_00_resources.py`) and `out/waverider/` (the bench's `snapshots/sharc/m2_init_75fdd2cdcbab*`). Stock's DSP database: `digikit-wt-sharcemu`'s `uv run python tools/sharcdb.py build ../sec111/section_7_BLOB.bin --name dn2-1.11 --out /home/claude/runs/sdb/dn2-1.11.sqlite` (37 s). Gone with the container.
- **New since pass 39:** the build session's reply on the lost takes (F90..F92 taken on `rel/v121` `192d5af4`, in v1.21-t1's third build, gate running; F86, F87, F89 for the next build on `fix/pass38`; F88 deferred); `rel/v121` to `6b20a090`; `fix/pass38` to `4d750adb`, and during the pass `8d7ac0e4`, `4afeefff` (the build session's fix for the resting delay and the tempo); the sibling's handoff on that item (21:14 UTC). No `TAKEN-stability.md`; no firing message; main and `builds` unchanged since 12-27.
- **Checked:** F90, F91, F92 right by reading, four residues (a failed save's RAM entry reaches the +Drive; a saved take said NOT SAVED when normalising fails; the begin-again place lost at a recording's BEGIN; `bk_gen` moves on loads that are not switches); F86 as pass 38's patch line for line; F87 in part: `MODE1 = DM(a); IMASK = DM(a);` planted at plate's end PASS the decode part (digikit: USTAT1, STKYY), `DM(a) = ASTAT;` FAIL; trial AU (7 lines in `decode_check`: no group-7 register in a universal-register field) PASS on `fix/pass38`, FAIL on `rel/v121`'s plate two and on the planted lines; F89 right.
- **New findings:** **F93** (function, medium: a resting delay never hears of a new tempo; 0x26C3B8 never moves, stock's delay follows 0x257E80, the sibling's 0x2414DC reads 440.0 here; measured: resting through 120 to 90 BPM it wakes at the old time and glides, the first echo 7 blocks early; the control STILL is NEVER's bit for bit; trial AT measured (wakes on the move, follows NEVER one block late, a 0.05 BPM wander wakes nothing, decode PASS, hwrules 0, the gate's `fxrest` step PASS). **Taken during the pass** by the build session from the sibling's handoff, `4afeefff`, the same address and step; checked with the scene: block for block trial AT's.) **F94** (function, low, by reading: `fix/pass38`'s `ed_tries` counts refusals of every kind and is reset only by a directory write).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-40-resting-delay-and-tempo-f93-trial-at-f87-class-f94-2026-12-29.md`. **Owner:** no message (no unit risk, no decision only he can make); a pass-40 note and an optional check (the delay after a tempo change, v1.20-t1 against v1.16) on his page.
- **Traps:**
  - `make_00_resources.py` is the bench's (`dn2mk2-bench/tools/`, arguments: the stock .syx, `../stock-dist`, the worktrees), not the firmware repo's; the SHARC snapshot is the bench's `snapshots/sharc/`.
  - A control line planted in an object must fit its room: click has 48 bytes spare, plate 256 (`dsp.l2_spans`). Plate's end takes two 6-byte lines.
  - selmap reads `sharc_object.load_bytes(code)` order; digikit's flat `decode_at(data, 0, off // 2)` reads the same bytes; `sharc_object.code`'s order reads as garbage to both.
  - hwrules needs a `.syx`; on a tree with no build, call the skill's `hwrules.new_violations` on `dsp.section7(stock)` with `gate_hwrules.ranges()` (as the runner builds section 7 in memory).
  - The frame's tempo word (offset 216) is BPM x 120 as an integer: a fractional tempo needs `int(round(bpm * 120))`.
  - The runner: about 1.1 s a block with the three effects running, 0.7 s resting (PyPy). The four-run tempo scene takes 22 minutes; the gate's `fxrest` step about 12.
  - A noise burst read a sample or two apart decorrelates: compare delay times and echo blocks, not waveforms.
  - Checking for the sibling's name: use a word boundary ("drift").
  - The build session may take a sibling's item while the pass measures it: look at `fix/*` again before writing the handoff.
- **No long task is under way.** Next pass: the decisions on F73, F94, F87's part 1 (trial AU) and the four residues; when v1.21-t1 is published, the gate's `losttake`, `losttake0` and `recfail` on its build, and the coupled stereo runs under the every-parcel rule; F86's control once `fix/pass38` is built; F93's fix in the build after v1.21-t1 (its gate part). Candidate areas: Q-D-55 (one DENS voice left out on a block cadence?), Q-D-58 (PERC beside a ONESHOT chord: what the guard leaves out), Q-D-47 as a runner scene.

### Pass 41, 2026-12-29 22:47 to 2026-12-30 00:20 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 11 minutes). Worktrees under `/home/claude/dn2` from its `repo`: `p38` (`fix/pass38` `d6bc19ac`), `p38c` (the same with `sharc_code.json`, `perc.json`, `perc.asm` from `6cddce99^`: the control), `v121` (`rel/v121` `10e3da92`); each with `00_Resources` and `out/waverider/` as in pass 40. Stock's DSP database: `/home/claude/runs/sdb/dn2-1.11.sqlite` (30 s). Gone with the container.
- **New since pass 40:** the build session's reply (21:20 ET: F93 on `fix/pass38`; F87 part 1 as trial AU; F94 and F92's place taken; F92's `rs_gen` declined for now; F91's failed save's entry and its nit deferred to after January 2; F88, F55, F84 part 3, F73 as before) and its ask (the float Digibank, `6cddce99`, `15be8849`); v1.21-t1 MOTION published as TEST (`cf593272`, 96 steps, 19:54 ET); `fix/pass38` to `d6bc19ac` (`601cd394`, `d6bc19ac`); main `d63f1a7f`. No `TAKEN-stability.md`; no firing message.
- **Checked:** F94, F92's place, trial AU: as suggested, right (by reading); v1.21-t1's gate record (97 entries, 100 reuse notes, nothing against the rule); the float Digibank: the assembled build right at 11 cursor places (`audit_digif_build.py`, PASS; control with the old objects FAIL), its memory clear of stock (stock's DDR bases end at 0x8052FBE0; the `mnm` trace's stock words end at 0x8052DBC8) and of ours; the note sweep (`audit_cost_notes.py`, every note 0..127): DDRW 20,888 at 124 and DENS 16,848 at 110 against HEAVIEST's 20,408 and 16,456, inside x 1.25; WAVE 8,616 under 8,632; the build's share a block 3,474 (2,882 before).
- **New findings:** **F95** (gate tooling, low: memmap's stock-in-our-memory check sees none of our DDR tables or lines; synthetic trace; trial AV, two spans; no false alarm on the `mnm` part). **F96** (function, low: the plate's power-on clear runs 17 chunks of 4,096 words over 67,584, 8 KB past its last line, to 0x826D4100; `PLATE_DDR_END` 16 KB short; in v1.16 too).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-41-float-digibank-checked-f95-memmap-blind-to-our-ddr-f96-plate-clear-2026-12-30.md`. **Owner:** no message (no unit risk, no decision only he can make); nothing added to his page.
- **Traps:**
  - `run_blocks(...)["state"]` is the runner: read memory with `m2.word(rr["state"].state, a)`.
  - `audit_cost_blocks.py` (and this pass's `audit_digif_*.py`, `audit_cost_notes.py`) live on `audit/stability` only: copy them into the worktree's `scripts/`.
  - The note sweep: about 4.2 s a note at 4 blocks, 9 minutes a machine and knob set; one at a time with the other runner jobs (1.4 GB).
  - `sharc_memmap.py --steps mnm` traced: about 7 minutes; its `raw` holds stock's words too (run-length coded), so stock's DDR extent can be read from it.
  - A cursor poked into the build must be valid for its pass (`j < 1024 >> max(l - 1, 0)`), or `sane()` restarts the build from (0, 0, 0, 0) and copies the DPRO tables again.
  - A shell `sleep` longer than 2 minutes needs the tool's timeout raised.
- **No long task is under way.** Next pass: the decisions on F95, F96, F73; once `fix/pass38`'s build is gated or published: `notcopied` part I, the decode part with AU, `fxrest`'s jump check, F86's control; the note sweep for WAVE's defaults, SID, FM+ (three) and VO-6 (known: 32,294 at 120); the other memmap parts with trial AV if it is taken. Candidate areas: Q-D-55 (one DENS voice left out on a block cadence?), Q-D-58 (PERC beside a ONESHOT chord: what the guard leaves out), Q-D-47 as a runner scene.

### Pass 42, 2026-12-30 16:47 to about 19:00 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 6 minutes). Worktrees under `/home/claude/dn2` from its `repo`: `pc` (`fix/plateclear` `f653ceff`, v1.22-t1's source), `pct` (the same with trials AW and AX, `smear.asm`, `smear.json` and `sharc_code.json` regenerated), `p38` (`fix/pass38` `5b8f6ade`, not used); each with `00_Resources` and `out/waverider/` as in pass 40. Gone with the container.
- **New since pass 41:** the build session's reply (F95, F96 accepted; F96's first fix withdrawn at 13:05 after F79's scene failed); `fix/ready0` (`9b08c2af`: the ready word, F95, F96, HEAVIEST's DDRW and DENS, link16; `f1d6017f` VERSION 1.22-t1; `86116f03`; `c7c08149`), `fix/plateclear` (`f653ceff`); its handoff to the sibling on the stale ready word and the sibling's reply. v1.22-t1 in step-by-step runs, not gated. No `TAKEN-stability.md`; no firing message.
- **Checked:** F95 (pass 41's synthetic trace: all five reported); F96 (the plate's end at the clear's last chunk; the test); the ready word, start to end on the assembled code (`audit_ready_restart.py`: exact, nothing decoded before the ColdFire's tables; control 497 words wrong); link16's two scenes; HEAVIEST's new figures in the built table.
- **New findings:** **F97** (function, medium: SMEAR's voice has no output guard; a NaN word it reads reaches the track's buffer, stock's track stage keeps it until the next note, the grains' limiter keeps it for the session; 1e30 passes; ONESHOT on the same words clean). **F98** (function, low on its own: SMEAR's voice states outlive a restart, no power-on clear of their first word; a kept NaN state is NaN from the first note; a kept sane state starts at the old gain with old grains past the new sample's end). Trials **AX** (the guard, ending the note) and **AW** (16 stores in the power-on block) measured: every scene clean; the gate's `smear` part 10/10 and the hardware rules PASS on the trial tree; the build as control (its power-on block clears nothing). A first AX that restarted the voice chopped PLAY at 750 Hz.
- **Measured:** the note sweep for SID 6581, FM+PAR, FM+DYN, FM+STAT at their top (a few cycles over HEAVIEST at most); DPRO-WAVE at its defaults: 8,525 at note 104, under HEAVIEST's 8,632. Pass 41's list is done (VO-6's figure is a recorded choice, `costs.py`).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-42-smear-unguarded-f97-states-outlive-a-restart-f98-ready-word-checked-2026-12-30.md`. **Owner:** no message (no unit risk, no decision only he can make); nothing added to his page.
- **Traps:**
  - The runner's `run_blocks(...)["amp_out"]` is track 0's buffer after stock's amp stage: the place to see whether stock's chain keeps what our voice wrote.
  - The warm start has SMEAR's power-on block done (INIT is the magic): to run it, poke `S.INIT` 0 at block 0's dispatch.
  - `gen_smear_asm.py` then `gen_waverider_sharc.py --assemble` regenerate SMEAR's objects in a few minutes; on an unchanged source they reproduce the committed files byte for byte.
  - The DSL writes a DDR address as a negative constant (`DM(-0x7d900000) = R0` is 0x82700000), as perc, smp and plate do.
  - hwrules on a tree with no build: `scripts/audit_hwrules_tree.py TREE STOCK.syx SKILL_DIR` (section 7 as the runner builds it).
  - A guard that resets a looping voice must also end its note, or the voice reads the bad words again.
  - The container's `date` is New York time.
- **No long task is under way.** Next pass: the decisions on F97, F98, F73; when v1.22-t1 is gated or published: its gate record, `stale_ready` on its file, the decode part with AU, `fxrest`'s jump check, F86's control, `notcopied` part I. Questions open: can a track reach a slot of a bank that is not live (F98's note)? Candidate areas: Q-D-55 and Q-D-58 are on the build session's plan (unit against emulator): only if it asks.

### Pass 43, 2026-12-30 22:47 to about 23:45 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`; the newer `Digitakt_II_OS1.17.syx` upload, sha256 26c22f66), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 13 minutes in all). Worktrees under `/home/claude/dn2` from its `repo`: `pc` (`fix/plateclear` `f653ceff`) and `pct` (the same with pass 42's trial AW + AX patch, `gen_smear_asm.py` then `gen_waverider_sharc.py --assemble`: 2,248 instructions, 10,186 bytes, 15 s); each with `00_Resources` (the bench's `tools/make_00_resources.py`) and `out/waverider/` (the bench's `snapshots/sharc/m2_init_75fdd2cdcbab*`); `audit_smear_sends.py`, `audit_smear_poison.py`, `audit_cost_blocks.py` copied into their `scripts/`. Gone with the container.
- **New since pass 42:** nothing from the build session (no commit after `f653ceff`, no reply, no `TAKEN-stability.md`, no firing message); the bench: v1.22-t1 still in step-by-step runs, not gated; the 12-30 assessment's Q-D-61 taken with GitHub issue 11 (the ready word: pass 42 checked it), Q-D-62 shelved.
- **Measured (F97, the part pass 42 left):** `scripts/audit_smear_sends.py`, settled 300 blocks then 160 a scene: one block of SMEAR's NaN on a track with every send at 0 reaches all three send effects (0 x NaN) and the chorus keeps it for good: chorus, delay and reverb return NaN from block 2 to the run's end; the delay's FEEDBACK 0 the same; the plate's own output finite (its input guard), the reverb's return after stock's mix stage not; ONESHOT on the same words and trial AX clean. **F97 raised to high** (by v0.33's incident: everything silent until a restart).
- **New finding:** **F99** (function, low, by reading: banks B..D's DSP pages are blanked only while `smp_bank_live` counts them; in three whole-session states (a pre-v0.65 recording in the bank area, another list's frames there, no directory) the DSP still plays a page DDR kept; a project switch does not reach it). Pass 42's question answered with it.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-URGENT-pass-43-f97-smear-nan-silences-the-send-effects-f99-bank-pages-2026-12-30.md` (URGENT: v1.22-t1 is near its gate). **Owner:** no message (not a risk to the unit; no decision only he can make); nothing added to his page.
- **Traps:**
  - `fxrest`'s `Effect.sends` words are the guard's targets, not stock's audio gains: poking them (at PERC's entry, as the runner's `fxrest` step does for the guard, at sw 0x1c1832 where stock reads them, or at the pan stage's end, sw 0x1c9b33) sends nothing heard; frame indices 86..88 at 0x7F00 and the 16 voices' words at 0x254DB4 / 0x254F74 / 0x254BF4 + 0x1C v neither. `scripts/audit_send_probe.py`: the effects' inputs are written by the loop at sw 0x1c1884..0x1c18a9 (15 passes a block; the first at 0x1c1806..0x1c1815) from per-voice buffers at 0x257eec, 0x257f6c, 0x257fe8, ... (stride 0x80?), which the pan stage writes (sw 0x1c9b21, 0x1c9b2d; `PROBE_RANGE=0x257e00,0x258400`). Open: where the send gain enters (registers loaded before the loop?), and whether a SMEAR track has a voice there at all. Start there for a real-send scene; about 20 minutes went into it this pass.
  - A NaN reaches the effects with every send at 0 (the send mix's 0 x NaN): any scene that lets a NaN into a track buffer poisons them; read their outputs at `e.site + 7..11` (the `fxrest` step's places), the plate's own at `REVERB.heard`.
  - The settled start: 300 blocks (440 s) take the delay's time from 18,645 to 8,457 frames, still gliding.
  - A 160-block scene takes about 215 s; the two delay lines' scan (1,048,576 words) a few seconds.
  - `run_blocks(...)["state"]` can be the start of later runs (as `step_fxrest` reuses `settled`).
- **No long task is under way.** Next pass: the decisions on F97 (high), F98, F99, F73; when v1.22-t1 is gated or published: its gate record, `stale_ready` on its file, the decode part with AU, `fxrest`'s jump check, F86's control, `notcopied` part I; if AX is taken: D1 on its tree, and the gate case. Candidate: stock's send gains (the instruction that writes `Effect.inp`), for a real-send scene and the 1e30 runaway's loudness at the effects; whether any of stock's own machines can let a NaN out (the guard idea at `fxrest`'s inputs would cover them).

### Pass 44, 2026-12-31 16:47 to about 19:00 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (`elektron_sps1-1uw_os1.63.bin` as `md_uw_os1.63.bin`; the newer `Digitakt_II_OS1.17.syx`, sha256 26c22f66), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 15 minutes, most of it Unicorn's build). Worktrees under `/home/claude/dn2` from its `repo`: `g123` (`rel/v123` `b7e0f4fb`) and `g123ce` (the same with trial CE, `gen_fxrest_asm.py` then `gen_waverider_sharc.py --assemble`: 172 instructions, 744 bytes, one object byte changed); each with `00_Resources` (the bench's `tools/make_00_resources.py`) and `out/waverider/` (the bench's `snapshots/sharc/m2_init_75fdd2cdcbab*`). Gone with the container.
- **New since pass 43:** the reply to pass 43 (F97 and F98 taken in v1.22-t1; D1 as a gate case and the second guard deferred; F99 deferred; F73 deferred), the bench's `TAKEN-2026-12-31.md` (my D1/DN run by the build session on `6aafa9b2`: finite everywhere), the handoff of 15:09 (the guard at the effects' inputs on `rel/v123` `b7e0f4fb`; v1.22-t1 published), the sibling's report 98 (its F174: the same guard on its image). v1.22-t1 STEADY on `builds` (`1528fc95`).
- **Checked:** F97/F98's run read (holds); v1.22-t1's gate record (96 PASS, one n/a; every reuse after `6aafa9b2`; nothing against the rule; AU, F86, F93's jump, `losttake`/`notcopied`, `stale_ready` in its source).
- **Measured:** `scripts/audit_fx_guard.py` (new; step_fxrest's `play` with my rows, BUILD against stock's calls, the delay's lines scanned): the guard holds for every non-number, alone or in a burst, resting or running, the alone rows the silent run bit for bit, a sane loud input bit for bit stock's calls; fxrest has 280 bytes of room (the sibling's no-room half does not apply). A finite 3e38 for one block breaks the chorus for good on the build (F100); 1e30 leaves it at 1.2e27 38 blocks later. Trial CE (2^20): every row clean, inputs up to 5e5 bit for bit stock's calls.
- **New finding:** **F100** (function, low, latent: no source known; the sibling's F174). Trial CE suggested with a gate case.
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-44-effects-guard-holds-f100-finite-3e38-trial-ce-2026-12-31.md`. **Owner:** no message (no unit risk, no decision only he can make); nothing added to his page.
- **Traps:**
  - `audit_fx_guard.py` takes the stock image (`--image ../Digitone_II_OS1.11.syx`) and builds the tree's own section 7 (as the runner); PLAIN is that image with `dsp.fxrest_jumps()`'s stock bytes back. About 1.2 s a block an image under pypy; a row of 48 blocks on both images with the lines' scan about 2.5 minutes; `--settle 40` is enough for the counts (the plate clears its lines for 17 blocks).
  - The alone rows rest all three from block 1 (`R_AGE` = FAR): put `zero` before them to get the "silent run bit for bit" column.
  - Stock's calls with a NaN into the delay alone: one broken block, then whole for the run, but 2 bad words left in its line: they come round at the delay's time (thousands of blocks), so a 40-block output check cannot see them; scan the lines (`--scan`).
  - The chorus's breaking point on step_fxrest's SET: between 1e38 and 3e38 for one block; a finite input rings for a long time (1e30 -> 1.2e27 in 38 blocks).
  - The runner's own step alone: `sharc_waverider_m5.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu --steps fxrest --no-selmap`.
  - The container's `date` is New York time, and runs slow against the wall clock.
- **The runner's `fxrest` step on trial CE:** 16 PASS in 800 s (`docs/qa/data/pass44-fxrest-step-trialCE.log`).
- **No long task is under way.** Next pass: the decision on F100; when v1.23-t1 is built or gated: the guard's constant in its `fxrest.asm`, its `fxrest` step's rows (and, if CE is taken, the gate case's three rows with their controls), its gate record; F99 when the freeze ends. Candidates: stock's send gains (a real-send scene), the master mix (what a NaN on the dry path leaves), whether stock's init clears the delay's DDR lines (a NaN kept over a restart that keeps DDR would outlive both guards).

### Pass 45, 2026-12-31 22:47 to about 01:30 (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (as pass 44), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 8 minutes). Worktrees under `/home/claude/dn2`: `g123` (`rel/v123` `b496bff1`) and `g123ay` (the same with trial AY), each with `00_Resources` and, in `g123`, `out/waverider/` from the bench's snapshots. Builds rebuilt with `dnfw mods apply` (`7ae0bf5e` = the worklog's; AY `f46d9fba`). Gone with the container.
- **New since pass 44:** no reply document; `rel/v123` to `b496bff1` (Q-D-64, F73, F99, F91's residue, `ddea2c52`'s conditional compute, F100 as trial CE); the bench's worklog to 21:10 and the 21:10 update of the effects-guard handoff. v1.23-t1 is in its gate on `7ae0bf5e`.
- **Checked:** F100 (read; the runner's `fxrest` step on `b496bff1`: 20 PASS, 1,051 s); `ddea2c52` (right); F73 (read: holds); F99 (read: holds; two notes).
- **Measured:** F91's residue fix in the ColdFire emulator (`scripts/audit_drop_scenario.py`, on the gate's `losttake` set-up, control `smp_unsaved_out = 0`): F101. Trial AY measured: every fault gone.
- **New finding:** **F101** (data, medium; in v1.23-t1's tree, not in any published build).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-45-f101-unsaved-take-drop-loses-another-projects-take-2026-12-31.md` (written early, while v1.23-t1 gates). **Owner:** no message (no unit risk; the decision is the build session's); nothing added to his page.
- **Traps:**
  - The link16 layout (`W.SPEC["layout"]`) exports only listed names; a C function the scenario calls that is not listed needs its address from a compile of the same tree (`audit_drop_scenario.py syms`, which refuses a C chunk that differs from the committed one).
  - A failed save (case F: `dsp["nosend"]`) writes no directory page by itself: something must write the page (a rename, `smp_name_set`) before "the page does not name it" means anything. My first run lacked it (`pass45-auditdrop.log`); run 2 has it.
  - `smp_pl_read_image` in a scenario reloads RAM's DIR from the image: later `rec_slot()` can hand back a slot emptied by it.
  - Run 2's emulator summary also holds one fetch from unmapped `0x6609e00` (no step named in the record); run 1 (no rename, no step 4) does not. Not traced this pass: see whether the gate's own `losttake` run holds it too (the AY run's summary has `losttake` and `auditdrop` together).
  - The link16 scenarios take about 5 minutes each here; a SHARC runner step beside them doubles both times (2 CPUs).
- **Also run:** the runner's `park` step on `b496bff1`: 6 PASS (1,537 s), F73's scene (16,512 at slot 49) wakes on its block. The gate's own `losttake` on `7ae0bf5e` (ok) and on trial AY (ok, G's control and H included).
- **No long task is under way.** Next pass: the decision on F101 (and, if AY or `smp_unsaved_out = 0` is taken, its gate case on the build); v1.23-t1's gate record when it is published (every reuse after `b496bff1`; the memory map with PARK's 16 words and HOT + 0x1F0..0x1FC; `sthand`, `park`, `fxrest`, link16 G and H); **the lead first**: the fetch from unmapped `0x6609e00` after `smp_name_set(0, ...)` on a slot with a RECORDED copy (run it alone with `--regs-last`, on `7ae0bf5e` and on v1.22-t1's build; if it is the firmware, it is a crash on a rename). Candidates: Q-D-64's handover code (`_claim`, `_quiet_slot`, `_cross_in` in `sampler/program.py`: read only its docstrings this pass); a whole switch through the OS's LOAD with a cut save (`emu_pools.py`'s `switch`), for F101's steps 3 and 4 end to end; stock's send gains (a real-send scene).

### Pass 46, 2027-01-01 16:47 to about 18:05 by the container's clock (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (as pass 44), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 10 minutes). Worktrees under `/home/claude/dn2`: `g123` (`rel/v123` `cb530b9c`) and `gmono` (`rel/mono` `7ee5d503`, read only), each with `00_Resources`. v1.23-t1 rebuilt with `dnfw mods apply`: `f46d9fba` (the published build). Gone with the container.
- **New since pass 45:** the reply (F101 taken; the rename lead answered); `rel/v123` to `cb530b9c` (F101's `719ca5f5`, reclive, the memory map, v1.23-t1 published); `fix/entryfmt` and its control; `rel/mono` (v1.24, the 2.0 candidate's trial, no stereo, no USB MULTI); the 2.0 plan.
- **Checked:** F101 (the published build is trial AY's, byte for byte; I2..I5 and pools 15 read); v1.23-t1's gate record (every reuse after `b496bff1`; the memory map run).
- **The rename lead, measured:** F102. The harness's `guest_call(ISR)` pushes no exception frame; every ISR call in link16, pools, banks and `frame:` ends in the firmware's exception handler; nothing judges the reports. Trial AZ (the CPU's frame) measured: 0 reports, every scenario passes.
- **Read:** `rel/mono` (no finding; a known-issues note on USB CONFIG 3); `fix/entryfmt` (right).
- **New finding:** **F102** (gate, medium).
- **Handoff:** `claude/HANDOFF-auditor-to-dn2mk2-pass-46-f102-harness-isr-entry-has-no-frame-fault-reports-unjudged-2027-01-01.md`. **Owner:** no message (no unit risk, no decision only he can make); nothing added to his page.
- **Traps:**
  - `scripts/audit_emu_rte.py SRC DST` makes the tracer copy of `emu_waverider_menu.py`; `AUDIT_RTE=OUT.json` turns the tracer on (a global write hook: about four times slower, `losttake` over 20 minutes), `AUDIT_SR=1` adds SR around each ISR call, `AUDIT_ISR_FRAME=1` is trial AZ. With none set it is the gate's file.
  - `emu_start(until=SENTINEL)` stops before the sentinel's block: a block hook never sees the return. End an episode when `guest_call` returns (the wrapper in the tracer).
  - Reading SR from a hook can clobber the flags (the patched Unicorn): read it only between calls.
  - `pools` and `banks` fail when they follow other link16 scenarios in one process (losttake leaves pools' fact 1b false, with either entry). The gate runs each in a process of its own: do the same.
  - The gate's inputs for a by-hand link16 run: `WORK/build/section_3_MAIN_OS.bin` from the build (`dnfw.firmware.load`), the layout as `link16_syms.json` (`W.SPEC["layout"]`), `EMU_ENV` (`DT2_MAIN_IMG` from `../sec111`), the `ui800M-v014` snapshot.
- **No long task is under way.** Next pass: the decision on F102 (and, if AZ is taken, the new judge's control: the old entry fails it; `dead` and the `frame:` steps of kbhold, inkey, tune on the new entry). When v1.24 (the 2.0 candidate) is built or gated: the plan's line 7 audit pass over it (its gate record: every step without stereo, the memory map's baseline for the layout without the stereo span, `stroute`'s no-stereo form, the reuse after the last ColdFire change); the candidate's known issues (USB CONFIG 3). Candidates: whether SLICE's read can start on a slot whose own save still runs (the save's end rewrites the format word and its slices); Q-D-64's handover code; stock's send gains.

### Pass 47, 2027-01-01 22:47 to about 23:35 by the container's clock, which runs slow (scheduled task)
- **Setup.** A fresh container: the bench's `setup.sh` with the five stock files from the project's files (as pass 44), `BENCH_UNICORN_REBUILD_MAY_DIFFER=1`; `bench_selfcheck` 162 OK (about 20 minutes, Unicorn's build most of it). Worktrees under `/home/claude/dn2`: `g124` (`rel/mono` `5daaaf2e`) and `g124t` (the same with trials BA and BB, scripts only), each with `00_Resources`. v1.24 rebuilt with `dnfw mods apply`: `de0f71c0` (the build session's file). Gone with the container.
- **New since pass 46:** no reply document (the claude.ai project is full; the build session's F102 handoff is in the bench, `project-docs/`); `rel/mono` to `5daaaf2e` (F102 taken as `aece7f08` + `5daaaf2e`; the sibling's two fixes `e41a2dd3`, `4d433a2a`; the runner's no-stereo forms); the bench's worklog to 22:30.
- **Checked:** F102's take (read; the gate's `exctrap` step on v1.24: PASS, 31 s); `e41a2dd3` (read: right; pools 17 and 18 ran in the trial regression).
- **Asked by the build session: attack the trap.** `scripts/audit_exctrap_break.py` (cases through `emulib.machine.Machine`) and `scripts/audit_exctrap_harness.sh` (the same through the gate's `emu_waverider_menu.py`, `poke:` + `call:`): every exception caught; a cut, halted or stopped call read as returned (F103); low stores, and low accesses by stock routines, not caught (F104). Stock's fault printer ends in HALT: pass 46's "returns to the sentinel" corrected [C].
- **Trials BA (a call must end at its return) and BB (LOWTRAP counts stores):** catch their cases; midiarp, kbhold, tune, inkey, banks, pools PASS with them on v1.24; `exctrap`'s control fails with BA as foretold (it needs the change named).
- **New findings:** **F103** (gate, low), **F104** (gate, low).
- **Handoff:** the project refused it (full): `docs/qa/handoffs/HANDOFF-auditor-to-dn2mk2-pass-47-trap-attacked-f103-f104-2027-01-01.md` on this branch. **Owner:** no message (no unit risk, no decision only he can make); nothing added to his page (the project is full).
- **Traps:**
  - `ship_gate.py --only` stops at the first failed step and kills the others (`rc -9`): leave out a step you expect to fail (my first trial run lost inkey, banks and pools to `exctrap`'s expected failure).
  - `emulib.machine.Machine` needs `DT2_MAIN_IMG` (digikit refuses without a MAIN OS image); the snapshot maps `0x0..0xFFFFF`, RAM to `0x466FFFFF`, `0x47F00000`, `0x4E600000`, `0x80000000`, `0x8C000000`, `0xEC000000`, `0xFC000000` (1 MB each beyond RAM).
  - `emu_waverider_menu.py`'s `call:ADDR:ARGS` is a counted `guest_call`: the quickest way to run any routine, or code placed with `poke:`, inside the gate's harness with its traps.
  - digikit's `raise_vector` treats a table word 0 or >= 0x48000000 as no handler and stops silently (`halt_vec`); HALT is its event 0x101, read at `VBR + 0x404` (0 in the snapshot).
  - The container's `date` runs slow against the wall clock (22:47 to 23:35 by `date` for more than two hours of work): time a pass by the work, not by `date`.
- **No long task is under way.** Next pass: the decisions on F103 and F104 (if BA is taken: the `exctrap` control's new form, and link16, `dead`, the coupled steps, the fuzz and PERFORM walk with it); v1.24's gate record when it is run (plan line 7: every step without stereo, EXCTRAP on every emulator step, the memory map's baseline without the stereo span, the reuse after `5daaaf2e`). Candidates: Q-D-64's handover code; stock's send gains; whether `aniz` (digikit's `guirun`) sees a fault.
