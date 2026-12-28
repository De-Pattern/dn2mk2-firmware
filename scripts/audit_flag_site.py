#!/usr/bin/env python3
"""Audit pass 38: the flags at stereo's mid hook (sw 0x1c9a3a), where stock's delayed CALL has `IF LT F8 = F8 + F1` in its
delay slot (sw 0x1c9a40). Stock's own LT there is FLOAT R2's sign (sw 0x1c9a37); with the hook in between it is whatever
the hook left.

    pypy scripts/audit_flag_site.py [sharc_memmap's own arguments, e.g. --steps stereo]

Runs `scripts/sharc_memmap.py` unchanged and counts, at every pass through sw 0x1c9a37, R2's value (FLOAT's input: stock's
LT is R2 < 0 as a signed word), and at sw 0x1c9a40 whether the condition holds (ASTATX's AN bit, as the runner keeps it).
Prints both tallies at the end.
"""
from __future__ import annotations

import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import sharc_memmap as MM                                 # noqa: E402

FLOAT_SW, COND_SW = 0x1C9A37, 0x1C9A40
R2 = collections.Counter()
AT = collections.Counter()
_install = MM.install


def install(runner_cls) -> None:
    _install(runner_cls)
    inner = runner_cls.step

    def step(self):
        pc = self.state.pc_sw
        if pc == FLOAT_SW:
            v = getattr(self.state.uregs[2], "value", None)
            R2[v] += 1
        elif pc == COND_SW:
            from sharc_core.encoding import UREG_CODES    # noqa: PLC0415  (the emulator's own register numbers)
            v = self.state.uregs[UREG_CODES["ASTATX"]]
            val = getattr(v, "value", v)
            mask, bits = (getattr(v, "mask", None), getattr(v, "bits", None))
            if isinstance(val, int):
                mask, bits = 0xFFFFFFFF, val
            if mask is None:
                AT[f"unknown ({type(v).__name__})"] += 1
            else:                                      # AZ bit 0, AN bit 2; '?' where the emulator does not know the bit
                AT[" ".join(f"{n}={(bits >> k) & 1 if mask >> k & 1 else '?'}" for n, k in (("AZ", 0), ("AN", 2)))] += 1
        return inner(self)
    step.__wrapped_memmap__ = getattr(inner, "__wrapped_memmap__", inner)
    runner_cls.step = step


MM.install = install
_report = MM.report


def report(out, rc):
    print(f"audit_flag_site: R2 at sw {FLOAT_SW:#x} (FLOAT's input): {dict(R2.most_common(8))}; passes {sum(R2.values())}")
    print(f"audit_flag_site: state at sw {COND_SW:#x}: {dict(AT.most_common(4))}")
    return _report(out, rc)


MM.report = report
if __name__ == "__main__":
    sys.exit(MM.main())
