#!/usr/bin/env python3
"""Audit pass 38, F86's control: a write on an executed instruction's later parcels, planted, before the report.

    pypy scripts/audit_exec_span.py [sharc_memmap's own arguments]

Runs `scripts/sharc_memmap.py` unchanged (its main), then, just before its report, marks one stock write on the second
32-bit word of an executed 48-bit stock instruction whose first parcel starts a word, where no executed instruction's
first parcel lies (the word F84's rule did not look at). With F86's patch the report must count it (rc 7, "writes over
our code" 1); under F84's first-parcel rule it is not seen, which this script prints too, computed the same way.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import sharc_memmap as MM                                 # noqa: E402


def at(sw: int) -> int:
    return 0x20000000 + (sw - 0xB80000) * 2 if sw >= 0xB80000 else sw * 2


_report = MM.report


def planted_report(out, rc):
    ex = MM.EXECUTED
    lens = ex if isinstance(ex, dict) else {sw: None for sw in ex}
    firsts = {at(sw) & ~3 for sw in lens}
    pick = next((sw for sw, n in sorted(lens.items()) if sw < 0xB80000 and n == 6 and at(sw) % 4 == 0
                 and at(sw) + 4 not in firsts and MM.owner(sw) == "stock"), None)
    if pick is None:
        print("audit_exec_span: no executed 48-bit stock instruction fits: the control is void")
        return 9
    w = at(pick) + 4
    MM.touched[w] = MM.touched.get(w, 0) | 2              # owner 0 (stock), its write bit
    MM.where[w].append(("stock", "w", "planted"))
    old_rule = sum(1 for sw in lens if MM.touched.get(at(sw) & ~3, 0) & int("10" * 32, 2))
    print(f"audit_exec_span: planted a stock write at {w:#x}, the second word of the executed 48-bit instruction at sw "
          f"{pick:#x}; F84's first-parcel rule sees {old_rule} write(s) over executed code")
    return _report(out, rc)


MM.report = planted_report
if __name__ == "__main__":
    sys.exit(MM.main())
