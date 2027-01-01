"""v1.17: write csrc/waverider/sharc/fxrest.asm: a send effect that is silent rests (docs/fx-rest.md).

    python scripts/gen_fxrest_asm.py            # writes fxrest.asm, then resolves its jump targets with selas

Stock runs its three send effects (chorus, delay, reverb: the reverb's core is our plate) on every frame, whether or not
anything is sent to them: about 170,000 of a frame's 666,667 cycles on the runner's clock. The engine's three calls of them
(in sw 0x1c1738) come here instead. An effect rests once its input and its output have both been under QUIET for longer than
its longest line, so nothing it could still play is left in it; at rest its output is zeros and it is not run. An input at
QUIET or over wakes it in that same block, before it is called, so no note's send is late or cut. A changed setting (or
tempo) makes a resting effect run three quarters of that long again, so stock's own smoothing of the setting ends in silence.

It also measures what each effect costs (EMUCLK from its call to the next effect's call; the reverb's to the plate's end), for
the guard: dnfw.perc.guard.fx_expect holds that much time back for every effect that runs or that a send could wake.

Entered by CJUMP as the effects are (its two pushes in stock's delay slots), so R4, R8 and R12 are the arguments and the C
runtime's scratch registers (R0-R2, R4, R8, R12, I4) are free; I0 is saved. M6 is 1. An effect that runs is jumped to with
everything as stock left it, and returns to stock's caller itself.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from dnfw.waverider import dsp  # noqa: E402
from dnfw.waverider import fxrest as FX  # noqa: E402

OUT = ROOT / "csrc" / "waverider" / "sharc" / "fxrest.asm"


def emit() -> str:
    o: list[str] = []
    a = o.append
    lab = lambda n: (a(f".GLOBAL {n}.;"), a(f"{n}.:"))                    # noqa: E731
    jmp = lambda cond, n: a(f"      {cond + ' ' if cond else ''}JUMP 0x0;                 // -> {n}.")   # noqa: E731
    a("// fxrest.asm -- a silent send effect rests (written by scripts/gen_fxrest_asm.py).")
    a("//")
    a("// Our own code, assembled with selache's `selas` (GPL-3.0, used as a tool and never linked in).")
    a("//")
    for line in __doc__.strip().splitlines()[3:]:
        a(("// " + line).rstrip())
    a("//")
    a(f"// PLACEMENT IS FIXED: this code loads at PM sw {dsp.FXR_SW:#x} (L2 {dsp.FXR_L2_LOAD:#x}).")
    a("")
    a(".SECTION/PM seg_pmco;")
    a("")

    def scan(n: str, loud: str) -> None:
        """64 floats at I0 (set by the caller): jump to LOUD at the first at QUIET or over (not a number counts as loud)"""
        a("      R0 = 0x0;                        // 0.0")
        a(f"      R1 = {FX.QUIET_BITS:#x};                 // 2^{FX.QUIET_EXP}")
        a("      R12 = 0x40;")
        lab(n)
        a("      R4 = DM(I0, M6);")
        a("      F8 = F0 - F4;")
        a("      F4 = MAX(F4, F8);                // |x|")
        a("      COMP(F4, F1);")
        jmp("IF GE", loud)
        a("      R12 = R12 - 1;")
        jmp("IF NE", n)

    lab("wr_fxrest")
    a("      // the plate's end (plate.asm jumps here, stock's scratch registers free): the reverb's time and output")
    a("      R0 = 0x0;")
    a(f"      DM({FX.THIS:#x}) = R0;")
    jmp("", "wr_fx_close")
    for k, e in enumerate(FX.EFFECTS):
        lab(f"wr_fx_{e.name}")
        for w, r in ((FX.SAVE_R4, 4), (FX.SAVE_R8, 8), (FX.SAVE_R12, 12)):
            a(f"      DM({w:#x}) = R{r};")
        a(f"      R0 = {FX.rec(k):#x};            // the {e.name}'s record")
        if k < 2:
            jmp("", "wr_fx_common")
    lab("wr_fx_common")
    a(f"      DM({FX.THIS:#x}) = R0;")
    lab("wr_fx_close")
    a("      R0 = I0;")
    a(f"      DM({FX.SAVE_I0:#x}) = R0;")
    a("      // the effect that ran before this one: what it took, and whether it was silent")
    a(f"      R0 = DM({FX.RAN:#x});")
    a("      R0 = PASS R0;")
    jmp("IF EQ", "wr_fx_open")
    a("      I4 = R0;")
    a("      R0 = 0x0;")
    a(f"      DM({FX.RAN:#x}) = R0;")
    a("      R4 = EMUCLK;")
    a(f"      R0 = DM({FX.T0:#x});")
    a("      R4 = R4 - R0;")
    a(f"      R0 = DM({FX.SPENT:#x});")
    a("      R0 = R0 + R4;")
    a(f"      DM({FX.SPENT:#x}) = R0;             // this frame's, for the guard")
    a(f"      R0 = DM({FX.R_COST}, I4);")
    a("      R1 = LSHIFT R0 BY -12;")
    a("      R0 = R0 - R1;                    // its highest, eased by 1/4096 a block it runs")
    a("      R0 = MAX(R0, R4);")
    a(f"      DM({FX.R_COST}, I4) = R0;")
    a(f"      R0 = DM({FX.R_HEARD}, I4);")
    a("      I0 = R0;")
    scan("wr_fx_oscan", "wr_fx_oloud")
    a(f"      R0 = DM({FX.R_AGE}, I4);")
    a("      R0 = R0 + 1;                     // one more silent block")
    a(f"      DM({FX.R_AGE}, I4) = R0;")
    jmp("", "wr_fx_open")
    lab("wr_fx_oloud")
    a("      R0 = 0x0;")
    a(f"      DM({FX.R_AGE}, I4) = R0;")
    lab("wr_fx_open")
    a(f"      R0 = DM({FX.THIS:#x});")
    a("      R0 = PASS R0;")
    jmp("IF EQ", "wr_fx_plate_back")
    a("      // this one: its input")
    a("      I4 = R0;")
    a(f"      R0 = DM({FX.R_IN}, I4);")
    a("      I0 = R0;")
    scan("wr_fx_iscan", "wr_fx_iloud")
    a("      // its settings against the last block's (a record's words from R_SET on), then the tempo")
    a(f"      R0 = DM({FX.SAVE_R8:#x});")
    a("      I0 = R0;")
    a(f"      R12 = DM({FX.R_COUNT}, I4);")
    a(f"      R1 = DM({FX.TEMPO:#x});")
    a(f"      R2 = DM({FX.R_TEMPO}, I4);")
    a("      R2 = R1 - R2;")
    a("      R2 = ABS R2;")
    a(f"      R2 = LSHIFT R2 BY {-FX.TEMPO_STEP};              // under 2^{FX.TEMPO_STEP - 23} of it: a followed clock's wander, against the last that counted")
    jmp("IF SZ", "wr_fx_tempo")            # (the shifter's zero)
    a(f"      DM({FX.R_TEMPO}, I4) = R1;")
    lab("wr_fx_tempo")
    a("      R0 = I4;                         // the record")
    a(f"      R1 = {4 * FX.R_SET:#x};")
    a("      R0 = R0 + R1;")
    a("      I4 = R0;")
    lab("wr_fx_set")
    a("      R0 = DM(I0, M6);")
    a("      R1 = DM(0, I4);")
    a("      DM(I4, M6) = R0;")
    a("      R1 = R0 XOR R1;")
    a("      R2 = R2 OR R1;")
    a("      R12 = R12 - 1;")
    jmp("IF NE", "wr_fx_set")
    a(f"      R0 = DM({FX.THIS:#x});")
    a("      I4 = R0;")
    a(f"      R1 = DM({FX.R_AGE}, I4);")
    a(f"      R12 = DM({FX.R_NEED}, I4);")
    a("      R2 = PASS R2;")
    jmp("IF EQ", "wr_fx_same")
    a("      R0 = LSHIFT R12 BY -2;")
    a("      R0 = MIN(R1, R0);                // a setting moved: three quarters of its rest's wait again")
    a(f"      DM({FX.R_AGE}, I4) = R0;")
    a("      COMP(R1, R12);                   // audit trial AL (F68): one at rest rests this block too, so the guard,")
    jmp("IF LT", "wr_fx_run")              # which counts it by its age, has time for it from the next block on
    jmp("", "wr_fx_rest")
    lab("wr_fx_same")
    a("      COMP(R1, R12);")
    jmp("IF LT", "wr_fx_run")
    lab("wr_fx_rest")
    a("      // at rest: 64 zeros out, and back to stock's caller")
    a(f"      R0 = DM({FX.R_OUT}, I4);")
    a("      I0 = R0;")
    a("      R0 = 0x0;")
    a("      R12 = 0x40;")
    lab("wr_fx_zero")
    a("      DM(I0, M6) = R0;")
    a("      R12 = R12 - 1;")
    jmp("IF NE", "wr_fx_zero")
    a(f"      R0 = DM({FX.SAVE_I0:#x});")
    a("      I0 = R0;")
    a("      I12 = DM(M7, I6);")
    a("      JUMP (M14, I12) (DB);")
    a("      RFRAME;")
    a("      NOP;")
    lab("wr_fx_iloud")
    a("      R0 = 0x0;")
    a(f"      DM({FX.R_AGE}, I4) = R0;")
    a("      // v1.23 (auditor's F97): a sample that is no number (an exponent of all ones) would stay in the effect's own lines and")
    a("      // silence all three until power-off: such words (and any of 2^20 or more) are made 0 here, before the effect reads them (0 x NaN is NaN, so")
    a("      // they come in with every send at 0 too). The largest |bits| first, four a turn; the words one by one only if need be")
    a(f"      R0 = DM({FX.R_IN}, I4);")
    a("      I0 = R0;")
    a("      R1 = 0x7fffffff;")
    a("      R2 = 0x0;")
    a("      R12 = 0x10;")
    lab("wr_fx_nscan")
    for _ in range(4):
        a("      R4 = DM(I0, M6);")
        a("      R4 = R4 AND R1;")
        a("      R2 = MAX(R2, R4);")
    a("      R12 = R12 - 1;")
    jmp("IF NE", "wr_fx_nscan")
    a("      // v1.23 (auditor's F100): 2^20 and up too: a finite 3e38 breaks the chorus eight blocks later. Sixteen tracks sum to about 130")
    a("      R8 = 0x49800000;")
    a("      COMP(R2, R8);")
    jmp("IF LT", "wr_fx_run")
    a("      I0 = R0;")
    a("      R0 = 0x0;")
    a("      R12 = 0x40;")
    lab("wr_fx_nfix")
    a("      R2 = DM(0, I0);")
    a("      R4 = R2 AND R1;")
    a("      COMP(R4, R8);")
    a("      IF GE R2 = R2 - R2;              // 0 (a conditional compute, as the guard's; `IF GE R2 = R0` assembles as an empty compute and a move)")
    a("      DM(I0, M6) = R2;")
    a("      R12 = R12 - 1;")
    jmp("IF NE", "wr_fx_nfix")
    lab("wr_fx_run")
    a(f"      R0 = DM({FX.THIS:#x});")
    a(f"      DM({FX.RAN:#x}) = R0;")
    a(f"      R1 = DM({FX.SAVE_I0:#x});")
    a("      I0 = R1;")
    a(f"      R4 = DM({FX.SAVE_R4:#x});")
    a(f"      R8 = DM({FX.SAVE_R8:#x});")
    a(f"      R12 = DM({FX.SAVE_R12:#x});")
    a("      R1 = EMUCLK;")
    a(f"      DM({FX.T0:#x}) = R1;")
    for k, e in enumerate(FX.EFFECTS[:2]):
        a(f"      R1 = {FX.rec(k):#x};")
        a("      COMP(R0, R1);")
        a(f"      IF EQ JUMP {e.stock:#x};             // stock's {e.name}")
    a(f"      JUMP {FX.EFFECTS[2].stock:#x};             // stock's {FX.EFFECTS[2].name}")
    lab("wr_fx_plate_back")
    a(f"      R0 = DM({FX.SAVE_I0:#x});")
    a("      I0 = R0;")
    a(f"      JUMP {dsp.PLATE_RESUME_SW:#x};                    // the FX function, after the stock core's call")
    a(".wr_fxrest..end:")
    return "\n".join(o) + "\n"


def main() -> int:
    import sharc_resolve_jumps as rj
    with tempfile.TemporaryDirectory() as tmp:
        out, be, offs = rj.resolve(emit(), dsp.FXR_SW, pathlib.Path(tmp))
    OUT.write_text(out, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(offs)} instructions, {len(be)} bytes at sw {dsp.FXR_SW:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
