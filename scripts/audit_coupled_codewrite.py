"""Stability audit pass 36 (F84): a coupled ColdFire + DSP step run with the DSP's writes checked against code.

Since 29372929 every SHARC part fails on a write over our code (`sharc_memmap.py`, rc 7), but the coupled steps
(`emu_coupled*.py`: FLEX, its playback, restart and lag, MUTE SRC, the stereo recorder's routing) run the same runner with
no such check, and they are where the DSP's stores take their addresses and lengths from the ColdFire's own packets.
This runs one of them unchanged with two checks on the DSP's writes made by an instruction (the harness's pokes between
blocks are not counted):

- over our code objects and their padding (`sharc_memmap.code_bytes()`, `on_code`), as the SHARC parts now are;
- over any instruction the run executed, stock's or ours (`audit_exec_writes`: every parcel of an executed instruction; its first parcel only until pass 38, F86).

    pypy scripts/audit_coupled_codewrite.py scripts/emu_coupled_flex.py --build B.syx --stock S.syx --snapshot SNAP ...

The coupled script's own verdict and exit code are kept; the checks print `CODEWRITE CLEAN` or `CODEWRITE HIT` at the end
(exit 9 on a hit if the script passed). `--plant HEX` before the script (the control): every write by our code also counts
as one at HEX (a code address, e.g. ping's 0x2e0500); the first time that lands on an executed instruction it prints
`CODEWRITE PLANTED HIT` and the run may be stopped there.

Pass 37: `--pool` before the script also keeps every DSP write by an instruction into the sample pool (DDR from
`SMP_POOL_DDR`, 400 MB), by 64-byte granule. At the end it prints the written ranges, and checks those in the recordings'
area (`REC_OFFSET` .. `REC_OFFSET + REC_BYTES`) against the takes the DSP's own entries name there (the pool slots'
entries and the FLEX buffer halves', each `address .. address + frames x (4 if FMT_I16S else 2)`, read at the end) and
the ColdFire's plan (`rt_rplace`/`rt_rbytes`): `POOLWRITE CLEAN` or `POOLWRITE OUTSIDE` (exit 8 if the script passed).
Its control is in the same run: every write into the recordings' area is also counted `--pool-plant N` bytes further on
(default 0x10000) in a second set, which must give ranges outside the takes (`POOLWRITE CONTROL HIT`). A run that wrote
nothing into the pool, or found no take, is not clean (pass 37's first run tested `norm(a) is None` first, and `norm`
passes DDR through, so it counted no pool write at all).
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
import struct                                             # noqa: E402
from dnfw.sampler import machines as SM                   # noqa: E402
POOL_BYTES = SM.POOL_BYTES
REC_LO, REC_HI = SM.REC_OFFSET, SM.REC_OFFSET + SM.REC_BYTES
try:
    from dnfw.mods import waverider as _W                 # noqa: E402
    LAY = _W.SPEC.get("layout", {})
except Exception:                                         # noqa: BLE001
    LAY = {}

OURS_HITS = {"writes": 0, "first": None}
SEEN = {"dsp_writes": 0}
PLANT_SAID = [False]
POOL = {"on": False, "plant": 0x10000, "granules": set(), "planted": set(), "writes": 0, "other": {}, "other_ranges": {},
        "ddr_other": {}, "ddr_new": {}, "ddr_new_first": {}, "coupled": []}
try:
    FOOT = MM.footprint_baseline() or {}
except Exception:                                         # noqa: BLE001
    FOOT = {}
ALIAS_LO = getattr(MM, "ALIAS", 0x28000000)
POOL_DDR = 0x84000000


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
        if POOL["on"] and pc is not None:
            a = getattr(address, "value", address)
            if isinstance(a, int):
                if ALIAS_LO <= a < ALIAS_LO + 0x400000:
                    a -= ALIAS_LO
                off = a - POOL_DDR
                if 0 <= off < POOL_BYTES:             # (sharc_memmap.norm passes DDR through as it is)
                    POOL["writes"] += 1
                    g = POOL["granules"]
                    for x in range(off >> 6, ((off + max(1, width) - 1) >> 6) + 1):
                        g.add(x)
                    if REC_LO <= off < REC_HI:
                        POOL["planted"].add((off + POOL["plant"]) >> 6)
                elif 0x80000000 <= a < 0xA0000000:      # DDR outside the pool: stock's; by whom
                    who = MM.owner(pc)
                    r = POOL["ddr_other"].setdefault(who, [a, a + width, 0])
                    r[0], r[1], r[2] = min(r[0], a), max(r[1], a + width), r[2] + 1
                    if who != "stock":                  # ours: inside the object's reviewed footprint (docs/memmap-footprint.json)?
                        sp = FOOT.get(who, ())
                        if not any(lo <= a and a + width <= hi for lo, hi in sp):
                            POOL["ddr_new"][who] = POOL["ddr_new"].get(who, 0) + 1
                            POOL["ddr_new_first"].setdefault(who, (hex(pc), hex(a)))
                elif MM.norm(a) is None:
                    k = a >> 16
                    POOL["other"][k] = POOL["other"].get(k, 0) + 1
                    ex = next((i for i, (lo, hi) in enumerate(MM.EXEMPT) if lo <= a < hi), None)
                    r = POOL["other_ranges"].setdefault((ex, a >> 16, MM.owner(pc)), [a, a + width])
                    r[0], r[1] = min(r[0], a), max(r[1], a + width)
        return inner(state, address, width, value)
    w.__wrapped_exec__ = getattr(inner, "__wrapped_exec__", inner)
    for m in list(sys.modules.values()):
        cur = getattr(m, "_dm_write", None)
        if cur is inner:
            try:
                setattr(m, "_dm_write", w)
            except (AttributeError, TypeError):
                pass


def _ranges(gs):
    out = []
    for x in sorted(gs):
        if out and out[-1][1] == x:
            out[-1][1] = x + 1
        else:
            out.append([x, x + 1])
    return [(a << 6, b << 6) for a, b in out]


def pool_report() -> int:
    gs = POOL["granules"]
    rs = _ranges(gs)
    print(f"\n[poolwrite] DSP writes by instructions into the pool: {POOL['writes']:,}; written ranges (bytes into the pool): "
          f"{len(rs)}", flush=True)
    for lo, hi in rs[:40]:
        where = ("directory page" if hi <= SM.DATA_OFFSET else
                 f"recordings' area +{lo - REC_LO:#x}..+{hi - REC_LO:#x}" if REC_LO <= lo and hi <= REC_HI else "elsewhere")
        print(f"  {lo:#010x}..{hi:#010x} ({hi - lo:,} bytes) {where}", flush=True)
    if POOL["other"]:
        print("  writes outside L1/L2 and the pool, by 64 KB page: "
              + ", ".join(f"{k << 16:#x}: {n:,}" for k, n in sorted(POOL["other"].items())[:12]), flush=True)
        for (ex, _pg, who), (lo, hi) in sorted(POOL["other_ranges"].items(), key=lambda kv: kv[1][0]):
            print(f"    by {who}, {'outside the memmap EXEMPT ranges' if ex is None else f'inside EXEMPT {MM.EXEMPT[ex][0]:#x}..{MM.EXEMPT[ex][1]:#x}'}: "
                  f"{lo:#x}..{hi:#x}", flush=True)
    for who, (lo, hi, n) in sorted(POOL["ddr_other"].items()):
        print(f"  DDR outside the pool, written by {who}: {n:,} writes in {lo:#x}..{hi:#x}", flush=True)
    ours_all = sum(n for who, (_l, _h, n) in POOL["ddr_other"].items() if who != "stock")
    ours_ddr = sum(POOL["ddr_new"].values()) if FOOT else ours_all
    print(f"  DDR outside the pool written by our code: {ours_all:,}; outside each object's reviewed footprint "
          f"(docs/memmap-footprint.json{'' if FOOT else ': NOT FOUND, every write counted'}): {ours_ddr:,}"
          + (f" {POOL['ddr_new']}, first {POOL['ddr_new_first']}" if POOL["ddr_new"] else ""), flush=True)
    takes = []
    if POOL["coupled"]:
        c = POOL["coupled"][-1]
        try:
            def dword(a):
                return c.dsp_word(a) & 0xFFFFFFFF
            for k in range(SM.POOL_SLOTS):
                e = POOL_DDR + 8 + 16 * k
                ad, fr, fmt = dword(e), dword(e + 4), dword(e + 12)
                if ad and REC_LO <= ad - POOL_DDR < REC_HI and fr:
                    takes.append((ad - POOL_DDR, ad - POOL_DDR + fr * (4 if fmt == SM.FMT_I16S else 2), f"slot {k} fmt {fmt}"))
            for h in range(SM.BUF_HALVES):
                e = POOL_DDR + SM.BUF_DIR + SM.BUF_ENTRY * h
                ad, fr = dword(e), dword(e + 4)
                if ad and REC_LO <= ad - POOL_DDR < REC_HI and fr:
                    st = c.read(LAY["rt_rst"] + h, 1)[0] if "rt_rst" in LAY else 0
                    takes.append((ad - POOL_DDR, ad - POOL_DDR + fr * (4 if st else 2), f"buffer half {h}{' stereo' if st else ''}"))
            if "rt_rplace" in LAY:
                pl = struct.unpack(">16I", c.read(LAY["rt_rplace"], 64))
                nb = struct.unpack(">16I", c.read(LAY["rt_rbytes"], 64))
                for h in range(16):
                    if nb[h]:
                        takes.append((REC_LO + pl[h], REC_LO + pl[h] + nb[h], f"ColdFire plan, half {h}"))
        except Exception as e:                            # noqa: BLE001
            print(f"  (the takes could not be read: {e!r})", flush=True)
    for lo, hi, n in takes:
        print(f"  take: {lo:#010x}..{hi:#010x} ({hi - lo:,} bytes) {n}", flush=True)
    outside = [(lo, hi) for lo, hi in rs if REC_LO <= lo < REC_HI
               and not any(t0 <= lo and hi <= ((t1 + 63) & ~63) for t0, t1, _n in takes)]
    print(f"  recordings' area ranges outside every take: {len(outside)}"
          + (": " + ", ".join(f"{a:#x}..{b:#x}" for a, b in outside[:8]) if outside else ""), flush=True)
    ctl = [(lo, hi) for lo, hi in _ranges(gs | POOL["planted"]) if REC_LO <= lo < REC_HI
           and not any(t0 <= lo and hi <= ((t1 + 63) & ~63) for t0, t1, _n in takes)]
    print(f"  its control (every recordings'-area write also counted {POOL['plant']:#x} bytes on): {len(ctl)} ranges outside"
          + (f", first {ctl[0][0]:#x}..{ctl[0][1]:#x}" if ctl else ""), flush=True)
    print("POOLWRITE CONTROL " + ("HIT" if ctl else "MISSED"), flush=True)
    bad = bool(outside) or not takes or not gs or not ctl or ours_ddr
    print("POOLWRITE " + ("OUTSIDE" if outside else "OURS IN STOCK'S DDR" if ours_ddr else "NO TAKE FOUND" if not takes else "NOTHING WRITTEN" if not gs
                          else "CONTROL MISSED" if not ctl else "CLEAN"), flush=True)
    return 8 if bad else 0


def report() -> int:
    parcels = EW.executed_parcels()                       # pass 38, F86: every parcel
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
    while argv and argv[0] in ("--plant", "--pool", "--pool-plant"):
        if argv[0] == "--plant":
            EW.PLANT.append(int(argv[1], 16))
            argv = argv[2:]
        elif argv[0] == "--pool":
            POOL["on"] = True
            argv = argv[1:]
        else:
            POOL["on"], POOL["plant"] = True, int(argv[1], 0)
            argv = argv[2:]
    if POOL["on"]:
        import emu_coupled as EC
        init = EC.Coupled.__init__

        def keep(self, *a, **k):
            POOL["coupled"].append(self)
            return init(self, *a, **k)
        EC.Coupled.__init__ = keep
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
        if POOL["on"]:
            rr = rr or pool_report()
    return rc or rr


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    sys.exit(main())
