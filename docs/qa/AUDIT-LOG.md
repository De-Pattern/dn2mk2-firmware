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

### 12:55 to 13:05, the bench in this session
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

### 13:05 to 13:25, F2 measured: the cost table is a mean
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

### 13:25 to 14:05, F5: the state-diff scene, first run inconclusive
- **`93390df`** `scripts/audit_state_diff.py` and `docs/qa/data/state-diff-v1-inconclusive-2026-12-11.txt`.
- The first note used every knob at its top; it was still ringing at the probe (0.16 to 1.9 in level), so
  the differences are the old note's tail, not leftover state. Kept as a record of what not to do.
- One thing it does show: TRX-BD's probe note is identical from its third block on (0.0 difference) even
  over a ringing tail, so that machine's trig re-initialises everything it uses.
- Rerun with the shortest first note (`--first zero`) started 14:05.

### 13:50, F3 measured: a sample chord leaves PERC out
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
