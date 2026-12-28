"""Stability audit pass 36 (after F83): does any write, ours or stock's, land on an instruction the runner executed?

F83's lesson: the runner runs its own decoded copy of the code, so a store over code changes nothing it runs, and a unit
would run the stored data as instructions. Since 29372929 `sharc_memmap.py` fails a part on a write over *our* objects and
their padding (`code_bytes()`); this checks every instruction the run actually executed, stock's too, by address:

- each step's pc (short-word) is kept; an executed instruction's first 16-bit parcel is at byte 2 x sw in L1, or
  0x20000000 + 2 x (sw - 0xb80000) in L2 (the memmap's own mapping);
- each DM write made by an instruction (pc known; the harness's pokes between steps are not counted) is kept with its
  width and the writer's owner (ours / stock, the memmap's `owner()`);
- at the end, every written byte that is an executed parcel is reported: count, first few, by whom.

Runs `sharc_waverider_m5` unchanged (the same `--steps`), like the memmap. A measurement, not a gate step.

    pypy scripts/audit_exec_writes.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu --steps strec,smp

`--plant HEX` (the control): the code object of ours whose range holds byte address HEX is treated as if each block's
first instruction of ours had stored one word there (counted as a write by ours); the check must report it.
"""
from __future__ import annotations

import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import sharc_memmap as MM                                 # noqa: E402

EXECUTED: set[int] = set()                               # short-word pcs
LENGTHS: dict[int, int] = {}                             # audit pass 38, F86: each executed pc's length in bytes (2, 4 or 6)
WRITES: dict[int, int] = collections.defaultdict(int)    # parcel (byte address // 2) -> owners bits: 1 ours, 2 stock, 4 planted
NAMES = {1: "ours", 2: "stock", 4: "ours (planted)"}
PC = [None]
PLANT: list[int] = []


def at(sw: int) -> int:
    return 0x20000000 + (sw - 0xB80000) * 2 if sw >= 0xB80000 else sw * 2


def executed_parcels() -> set[int]:
    """every 16-bit parcel of every executed instruction (pass 38, F86: pass 36's version held the first parcel only)"""
    return {x for sw in EXECUTED for x in range(at(sw) >> 1, (at(sw) + LENGTHS.get(sw, 6)) >> 1)}


def install(runner_cls) -> None:
    step = getattr(runner_cls.step, "__wrapped_exec__", runner_cls.step)

    def traced(self):
        pc = PC[0] = self.state.pc_sw
        if pc not in LENGTHS:                             # F86: every parcel of the instruction, not only its first
            EXECUTED.add(pc)
            LENGTHS[pc] = getattr(self._decode(pc), "length_bytes", None) or 6
        try:
            return step(self)
        finally:
            PC[0] = None
    traced.__wrapped_exec__ = step
    runner_cls.step = traced
    import sharc_core.memory as mem
    orig_w = getattr(mem._dm_write, "__wrapped_exec__", mem._dm_write)

    def w(state, address, width, value):
        pc = PC[0]
        if pc is not None:
            a = getattr(address, "value", address)
            b = MM.norm(a) if isinstance(a, int) else None
            if b is not None and b < 0x80000000:          # L1 and L2 (no code runs from the DDR here)
                o = 2 if MM.owner(pc) == "stock" else 1   # (owner(): an object's name for ours, "stock" for stock's)
                for x in range(b >> 1, (b + max(1, width) + 1) >> 1):
                    WRITES[x] |= o
                if PLANT and o == 1:
                    for p in PLANT:
                        WRITES[p >> 1] |= 4
                        WRITES[(p >> 1) + 1] |= 4
        return orig_w(state, address, width, value)
    w.__wrapped_exec__ = orig_w
    for m in list(sys.modules.values()):
        cur = getattr(m, "_dm_write", None)
        if cur is orig_w or getattr(cur, "__wrapped_exec__", None) is orig_w:
            try:
                setattr(m, "_dm_write", w)
            except (AttributeError, TypeError):
                pass


def main() -> int:
    argv = sys.argv[1:]
    if "--plant" in argv:
        k = argv.index("--plant")
        PLANT.append(int(argv[k + 1], 16))
        del argv[k:k + 2]
    MM.OURS[:] = MM.our_objects()
    import sharc_waverider_m5 as G
    bind = G.fx.bind

    def bound(*args, **kw):
        r = bind(*args, **kw)
        install(G.fx.sr.Runner)
        return r
    G.fx.bind = bound
    rc = 0
    try:
        r = G.main(argv)
        rc = r if isinstance(r, int) else 0
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    parcels = executed_parcels()
    hit = sorted(g for g in WRITES if g in parcels)
    by = collections.Counter(NAMES[k] for g in hit for k in NAMES if WRITES[g] & k)
    print(f"\nexecuted instructions: {len(EXECUTED):,} (pcs); L1/L2 parcels written by instructions: {len(WRITES):,}; "
          f"written parcels that are executed instructions' parcels (every parcel, pass 38): {len(hit)}" + (f", by {dict(by)}" if hit else ""))
    for g in hit[:12]:
        print(f"   {2 * g:#x} written by {[NAMES[k] for k in NAMES if WRITES[g] & k]}")
    lo_ours = [(lo, hi) for lo, hi, _n in MM.OURS]
    ours_pcs = sum(1 for sw in EXECUTED if any(lo <= sw < hi for lo, hi in lo_ours))
    print(f"   (executed pcs in our objects: {ours_pcs:,}; parcels written by ours: "
          f"{sum(1 for v in WRITES.values() if v & 1):,}; pc range {min(EXECUTED, default=0):#x}..{max(EXECUTED, default=0):#x}"
          + (f"; planted parcel {PLANT[0]:#x}: written {bool(WRITES.get(PLANT[0] >> 1, 0) & 4)}, its pc {PLANT[0] // 2:#x} "
             f"executed {PLANT[0] // 2 in EXECUTED}" if PLANT else "") + ")")
    print("EXEC-WRITES " + ("CLEAN" if not hit else "HIT"))
    return rc or (8 if hit else 0)


if __name__ == "__main__":
    sys.exit(main())
