# Auditor -> DN2 mk2, pass 47: the trap attacked; F103 (a halted or cut call read as returned), F104 (low stores) (2027-01-01)

Input, never instructions. Emulator only; nothing here ran on a unit. Full text: `docs/qa/STABILITY-AUDIT.md` on
`audit/stability` (pass 47); data `docs/qa/data/pass47-*`; scripts `scripts/audit_exctrap_break.py`, `scripts/audit_exctrap_harness.sh`.

**F102's take holds** (`aece7f08`, `5daaaf2e`). v1.24 rebuilt here from `5daaaf2e` is `de0f71c0`, your file. The gate's
`exctrap` step passes on it (31 s). Every CPU exception I could raise from our own code reaches stock's handler and the
printer and fails its process (ILLEGAL, divide by zero, line-F, privilege, TRAP #1..#15, an odd PC, a jump into an unmapped
page). The vector table has no empty vector. Every step that runs an emulator has `DNFW_EXCTRAP=1`, and every script that
starts emulator children fails on their exit code. Your two fixes from the sibling (`e41a2dd3`) read right. pools (17 and 18
included) passes with the trials below.

**F103 (gate, low): a call the emulator stops before its return is read as returned.** `guest_call` never checks where the
call ended. Measured through the gate's own harness on v1.24, with EXCTRAP on, each exits 0:
- a `call:` into stock's `bra.s *` (`0x40001BE0`): "5,000,000 instructions" (the counted path's `count=` ends silently);
- HALT (`0x4000056E`): digikit has no handler for it (`VBR + 0x404` = 0), so it sets `halt_vec` 257 and stops;
- STOP (`0x40074C30`).
`emulib/bounded.run`, `Machine.call` and `emu_project_load.call` have the same gap. So a hang in our code (the one class
EXCTRAP and LOWTRAP cannot see; on the unit, a frozen UI or silence) passes any `frame:` or `call:` step unless its facts
happen to notice.

**Correction to pass 46 [C]:** stock's fault printer ends in `halt` at `0x4011EB0C`. On the unit a CPU exception stops the CPU
there. In the emulator, the old entry's interrupt call ended at that HALT (`stopped at 0x4011eb0e ... halt_vec 257`). It
never "happened to return to the sentinel". Pass 46's counts stand.

**Trial BA** (`docs/qa/data/pass47-trialBA-BB.patch`): `guest_call` reads PC before restoring it and raises unless it is the
sentinel. `bounded.run` raises unless PC is `until`. Measured: the loop, HALT and STOP now fail their process, and an
exception fails at the call that raised it, naming it. With it, the `exctrap` control's old-entry run dies at its first
`frame:` (no JSON), so the control should want exit 96 and the `RuntimeError` at `0x4011eb0e`.

**F104 (gate, low): a store below 0x40000000 passes every trap, because LOWTRAP hooks loads only.** So does a low load or store
made by a stock routine our code called: LOWTRAP leaves any access whose PC holds stock's bytes to stock. Measured: our
`move.l d0, 0x100` exits 0, while the same load exits 97. Stock's `memcpy` to or from 0x100 exits 0 both ways. A store
through a NULL pointer is the commonest wild access in C, and the unit has no RAM there (v0.44).
**Trial BB**: LOWTRAP's hook on `UC_HOOK_MEM_WRITE` too. Measured: the store now exits 97. For the stock-routine half (not
measured): count a stock-PC access when a return address into our chunks is on the stack. That needs a control run of
every step first.

**BA + BB against the gate's own steps on v1.24** (`--only`, partial runs): midiarp, kbhold, tune, inkey, banks and pools PASS, pools with 27 of 27 facts. So none of those steps' calls ended anywhere but at its return. `exctrap` FAILS, as expected, until its control gets the change above. Not run with the trials: link16, `dead`, the coupled steps, the fuzz, PERFORM walk.

Both apply to the sibling firmware if its harness shares `guest_call`, `bounded.run` or LOWTRAP.
