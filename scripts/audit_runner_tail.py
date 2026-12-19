"""Stability audit, pass 19 (F53): what the SHARC runner does at the end of every per-block call, on any step.

    ../pypy-venv/bin/python scripts/audit_runner_tail.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu --steps stock --no-selmap  [AUDIT_OUT=out.json] [AUDIT_7B=unscaled]

Per call of the per-block routine (sw 0x1c2712) it records: I6 when the routine's third tail call returns (sw
0x1c3064); the R12 and R4 it then hands sw 0x1c244d (which writes 32 records of 84 bytes at R12 + 0x1c); every
stack word stock's L2 code writes at sw 0xb85362; stock's writes into our L1 (0x2e0000..0x2f0000) and into low
memory (under 0x10000, the runner's stand-in for null pointers). The run itself is the step's, unchanged.

AUDIT_7B=unscaled is an experiment, never a gate setting: it reads a Type 7b MODIFY's bits 23 and 7 as Type 7a's
w and l (the 32-bit 7b is 7a's top 32 bits) and, when both are 0 (no size suffix), adds M unscaled, where digikit
scales every 7b's M by the normal word (x4). A (w) 7b keeps the x4; an (l) one stops the run (not seen).
AUDIT_7B=site does the same only for the 7b MODIFYs of stock's two-pass loop at sw 0xb85320..0xb85370 (F53's site);
every other 7b keeps digikit's x4. (Every 7b unscaled also changes init: pass 19, F53.)
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import sharc_memmap as MM                       # noqa: E402

UNPACK, TAIL3_RET, WRITER = 0x1C2712, 0x1C3064, 0x1C244D
L2_STORE = 0xB85362
EXEC: list = [None]
rows: list[dict] = []
cur: dict = {}
SEEN7B: collections.Counter = collections.Counter()


def install(runner_cls) -> None:
    import sharc_core.memory as mem
    import sharc_waverider_voice as m2
    step = runner_cls.step

    def traced_step(self):
        pc = self.state.pc_sw
        EXEC[0] = pc
        if pc == UNPACK:
            if cur:
                rows.append(dict(cur))
            n = len(rows) + 1
            cur.clear()
            cur.update(call=n, i7=hex(m2.word_reg(self, "I7")))
        elif pc == TAIL3_RET:
            cur["i6_after_3rd"] = hex(m2.word_reg(self, "I6"))
        elif pc == WRITER:
            cur["r12_to_244d"] = hex(m2.word_reg(self, "R12"))
            cur["r4_to_244d"] = hex(m2.word_reg(self, "R4"))
        try:
            return step(self)
        finally:
            EXEC[0] = None
    runner_cls.step = traced_step
    orig_w = mem._dm_write

    def w(state, address, width, value):
        a = getattr(address, "value", address)
        pc = EXEC[0]
        if isinstance(a, int) and pc is not None and pc < 0xBCC200:      # stock (L1 code, L2 code below ours)
            if pc == L2_STORE and 0x2F0000 <= a < 0x300000:
                cur["l2_stack_w"] = cur.get("l2_stack_w", 0) + 1
                cur.setdefault("l2_stack_first", hex(a))
            b = MM.norm(a)
            if b is not None and 0x2E0000 <= b < 0x2F0000:
                cur["l1_ours_w"] = cur.get("l1_ours_w", 0) + 1
                cur.setdefault("l1_first", (hex(pc), hex(b)))
            if a < 0x10000 or 0x28000000 <= a < 0x28010000:
                cur["low_w"] = cur.get("low_w", 0) + 1
                cur.setdefault("low_first", (hex(pc), hex(a)))
        return orig_w(state, address, width, value)
    for m in list(sys.modules.values()):
        if getattr(m, "_dm_write", None) is orig_w:
            try:
                setattr(m, "_dm_write", w)
            except (AttributeError, TypeError):
                pass


def install_7b_unscaled() -> None:
    import sharc_core.forms as F
    import sharc_core.forms_dag as FD
    orig = FD._type_7b

    site_only = os.environ.get("AUDIT_7B") == "site"

    def patched(state, insn, f, name):
        if site_only and not (0xB85320 <= state.pc_sw <= 0xB85370):
            return orig(state, insn, f, name)
        raw = insn.raw or 0
        wbit, lbit = (raw >> 23) & 1, (raw >> 7) & 1
        SEEN7B[f"w{wbit}l{lbit}"] += 1
        if lbit:
            raise SystemExit(f"a (sw) Type 7b at sw {state.pc_sw:#x}: not handled by this experiment")
        if wbit:
            return orig(state, insn, f, name)
        old = state.assume_nw32
        state.assume_nw32 = False
        try:
            out = orig(state, insn, f, name)
        finally:
            state.assume_nw32 = old
        for s in out:
            s.assume_nw32 = old
        return out
    for m in (FD, F):
        for nm in dir(m):
            v = getattr(m, nm)
            if isinstance(v, dict) and v.get("7b") is orig:
                v["7b"] = patched


def main() -> None:
    import sharc_waverider_m5 as G
    bind = G.fx.bind
    done: list = []

    def bound(*a, **k):
        r = bind(*a, **k)
        if not done:
            install(G.fx.sr.Runner)
            if os.environ.get("AUDIT_7B") in ("unscaled", "site"):
                install_7b_unscaled()
            done.append(1)
        return r
    G.fx.bind = bound
    try:
        G.main(sys.argv[1:])
    finally:
        if cur:
            rows.append(dict(cur))
        summary = collections.Counter(
            (r.get("i6_after_3rd") == "0x0", r.get("l2_stack_w", 0), bool(r.get("l1_ours_w"))) for r in rows)
        out = {"blocks": len(rows), "7b_forms": dict(SEEN7B),
               "summary (I6 is 0 after the 3rd tail call, stack words written at sw 0xb85362, stock wrote our L1)":
                   {repr(k): v for k, v in summary.items()},
               "r12_to_244d": dict(collections.Counter(r.get("r12_to_244d") for r in rows)),
               "rows": rows}
        p = pathlib.Path(os.environ.get("AUDIT_OUT", "out/audit_runner_tail.json"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=1))
        print("audit_runner_tail:", out["blocks"], "blocks;", out["7b_forms"],
              out["summary (I6 is 0 after the 3rd tail call, stack words written at sw 0xb85362, stock wrote our L1)"],
              flush=True)


if __name__ == "__main__":
    main()
