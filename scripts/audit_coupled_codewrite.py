"""Stability audit pass 36 (F84): a coupled ColdFire + DSP step run with the DSP's writes checked against code.

Since 29372929 every SHARC part fails on a write over our code (`sharc_memmap.py`, rc 7), but the coupled steps
(`emu_coupled*.py`: FLEX, its playback, restart and lag, MUTE SRC, the stereo recorder's routing) run the same runner with
no such check, and they are where the DSP's stores take their addresses and lengths from the ColdFire's own packets.
This runs one of them unchanged with two checks on the DSP's writes made by an instruction (the harness's pokes between
blocks are not counted):

- over our code objects and their padding (`sharc_memmap.code_bytes()`, `on_code`), as the SHARC parts now are;
- over any instruction the run executed, stock's or ours (`audit_exec_writes`: an executed instruction's first parcel).

    pypy scripts/audit_coupled_codewrite.py scripts/emu_coupled_flex.py --build B.syx --stock S.syx --snapshot SNAP ...

The coupled script's own verdict and exit code are kept; the checks print `CODEWRITE CLEAN` or `CODEWRITE HIT` at the end
(exit 9 on a hit if the script passed). `--plant HEX` before the script (the control): every write by our code also counts
as one at HEX (a code address, e.g. ping's 0x2e0500); the first time that lands on an executed instruction it prints
`CODEWRITE PLANTED HIT` and the run may be stopped there.
"""
from __future__ import annotations

import os
import pathlib
import runpy
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import sharc_memmap as MM                                 # noqa: E402
import audit_exec_writes as EW                            # noqa: E402

OURS_HITS = {"writes": 0, "first": None}
SEEN = {"dsp_writes": 0}
PLANT_SAID = [False]


def install(runner_cls) -> None:
    EW.install(runner_cls)                                # the pc of each step; every L1/L2 write by parcel
    import sharc_core.memory as mem
    inner = mem._dm_write                                 # EW's wrapper

    def w(state, address, width, value):
        pc = EW.PC[0]
        if pc is not None:
            a = getattr(address, "value", address)
            b = MM.norm(a) if isinstance(a, int) else None
            if b is not None:
                SEEN["dsp_writes"] += 1
                hit = MM.on_code(b, width)
                if hit:
                    OURS_HITS["writes"] += 1
                    OURS_HITS["first"] = OURS_HITS["first"] or {"pc": hex(pc), "by": MM.owner(pc), "address": hex(b), "on": hit}
                if EW.PLANT and not PLANT_SAID[0] and MM.owner(pc) != "stock":
                    p = EW.PLANT[0]                   # (an L1 byte address: its instruction's short-word pc is p / 2)
                    if p // 2 in EW.EXECUTED:
                        PLANT_SAID[0] = True
                        print(f"CODEWRITE PLANTED HIT: a write by ours counted at {p:#x}, an executed instruction "
                              f"(after {SEEN['dsp_writes']:,} DSP writes)", flush=True)
        return inner(state, address, width, value)
    w.__wrapped_exec__ = getattr(inner, "__wrapped_exec__", inner)
    for m in list(sys.modules.values()):
        cur = getattr(m, "_dm_write", None)
        if cur is inner:
            try:
                setattr(m, "_dm_write", w)
            except (AttributeError, TypeError):
                pass


def report() -> int:
    parcels = {EW.at(sw) >> 1 for sw in EW.EXECUTED}
    hit = sorted(g for g in EW.WRITES if g in parcels)
    print(f"\n[codewrite] DSP writes by instructions: {SEEN['dsp_writes']:,}; executed pcs: {len(EW.EXECUTED):,}; "
          f"over our code and its padding: {OURS_HITS['writes']}" + (f", first {OURS_HITS['first']}" if OURS_HITS["first"] else "")
          + f"; over an executed instruction: {len(hit)} parcels"
          + (": " + ", ".join(f"{2 * g:#x} by {[EW.NAMES[k] for k in EW.NAMES if EW.WRITES[g] & k]}" for g in hit[:8]) if hit else ""),
          flush=True)
    bad = OURS_HITS["writes"] or hit
    print("CODEWRITE " + ("HIT" if bad else "CLEAN"), flush=True)
    return 9 if bad else 0


def _code_bytes(pad: int = 64) -> list[tuple[int, int, str]]:
    """sharc_memmap.code_bytes() as 29372929 has it (our objects as byte addresses, NOP padding included)"""
    objs = [(EW.at(lo), EW.at(hi), n) for lo, hi, n in MM.our_objects()]
    out = []
    for lo, hi, n in objs:
        end = hi + (pad if hi - lo > 32 else 0)
        out.append((lo, min([end] + [l2 for l2, _h, _n in objs if l2 >= hi]), n))
    return out


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "--plant":
        EW.PLANT.append(int(argv[1], 16))
        argv = argv[2:]
    script = argv[0]
    MM.OURS[:] = MM.our_objects()
    if not hasattr(MM, "code_bytes"):                     # a tree before 29372929: the same rule, here
        MM.CODE_BYTES = []
        MM.code_bytes = lambda pad=64: _code_bytes(pad)
        MM.on_code = lambda b, width: next((n for lo, hi, n in MM.CODE_BYTES if b < hi and lo < b + max(1, width)), None)
    MM.CODE_BYTES[:] = MM.code_bytes()
    import sharc_waverider_m5 as G
    bind = G.fx.bind

    def bound(*args, **kw):
        r = bind(*args, **kw)
        install(G.fx.sr.Runner)
        return r
    G.fx.bind = bound
    sys.argv = [script] + argv[1:]
    rc = 0
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        rr = report()
    return rc or rr


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    sys.exit(main())
