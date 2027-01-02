"""Who touches which DSP memory: the mod's code against the stock engine's (December stability plan).

    python scripts/sharc_memmap.py --steps rec,mainrec,pvmix,plate,... --out out/memmap.json

Runs `sharc_waverider_m5` (the SHARC runner, its own scenes, unchanged) with a recorder on
every DM read and write (the same wrapping as `sharc_strict_memory`: digikit is untouched,
the run is the same run). Each access is filed by the code that made it: **ours** when the
instruction's address (pc, short-word) lies in one of the mod's DSP objects
(`dnfw/waverider/sharc_code.json`: each object's `load_sw` and length), **stock** otherwise.
Addresses are kept a word at a time (4 bytes), in byte terms (the loader alias and the
normal-word forms of L1 folded onto the plain byte address).

The finding is the overlap: a word our code writes that stock code also reads or writes,
or a word stock code writes that our code reads. Most of those are interfaces meant to be
shared (the frame, the track buffers, the mix we add to): `docs/memmap.json` lists them as
`shared` with a reason, and only an overlap outside them is reported as a clash. The case it
exists for: our code keeping its own state in a word stock also writes (a recorder's staged
block, say), which sounds like distortion that never goes away.

A runner's trace is evidence, not proof: code paths the scenes never reach are not in it.
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

ALIAS = 0x28000000
L1 = [(0x240000, 0x270000), (0x2C0000, 0x2F0000), (0x300000, 0x320000), (0x380000, 0x3A0000)]
NW = [(lo // 4, hi // 4) for lo, hi in L1]
L2 = (0x20000000, 0x20100000)
DDR = (0x80000000, 0xA0000000)
# the harness's own: the runner's stack (down from 0x300000) and m4's UNPACK_LOCAL
EXEMPT = [(0x2F0000, 0x300000), (0x284800, 0x284840)]
# stability audit F53 (a), trial AC (2026-12-19): stock never writes the stack above the frame the per-block routine
# (sw 0x1c2712) was called with (its arguments at I6 + 4.., the caller's frame), and its third tail call returns with
# that frame (I6 not 0 at sw 0x1c3064). Before G12's F53 site, every block of every step broke both (32 words at sw
# 0xb85362). Counted per part; a part that breaks either fails (rc 6), and the merge sums them
UNPACK_SW, TAIL3_RET_SW, UNPACK_RETURN_SW, STACK_TOP = 0x1C2712, 0x1C3064, 0x1C3156, 0x300000
STACK = {"calls": 0, "i6_zero_after_third_tail_call": 0, "stock_writes_above_the_frame": 0, "first": None}
# (a)'s third part, the merge's (pass 20): stock writes nothing inside memory that is ours by address, whoever else
# touches the word in the run, unless docs/memmap.json lists the word as shared with stock: REGION (L1), L2 above stock's
# image (scripts/sharc_l2_ceiling.py: stock never goes there), the sample pool in DDR. Before trial AC, F53's tail wrote
# 2,688 bytes at a time into them (the scenes part: 23 times into the pool), and the review could not flag it: no object
# of ours touched those words, and our reads of a stock write are inputs. A part records; the merge judges (shared list)
OURS_BY_ADDRESS: list = []


def ours_by_address() -> list:
    if not OURS_BY_ADDRESS:
        from dnfw.waverider import dsp as _dsp
        from dnfw.sampler import machines as _sm
        OURS_BY_ADDRESS.extend([tuple(_dsp.REGION), (0x20088400, 0x20100000),
                                (_dsp.SMP_POOL_DDR, _dsp.SMP_POOL_DDR + _sm.POOL_BYTES),
                                # audit pass 41 (F95): our DDR tables and lines too. Stock's static DDR bases end at 0x8052fbe0
                                # (the stock DSP's literals); in a warm run the bench pokes these tables, so no object of ours
                                # writes them and a stock write there was neither a clash nor stock in our memory. PING's,
                                # SHFT's, PERC's tables and the guard's table; the Machinedrum's and Monomachine's tables, the
                                # Digibank (ints, floats: dpro.DIGIF), the P-I delay lines, the plate's state and lines, SMEAR's
                                (_dsp.PING_TABLES_DDR, _dsp.WORST_DDR + 0x1000),
                                (_dsp.MD_TABLES_DDR, 0x82800000)])
    return OURS_BY_ADDRESS
# audit pass 35, F83 (2026-12-27): nothing writes over our code or the 64 bytes of NOPs after it. The runner runs its own
# decoded copy of the code, so a block of data staged on ping.asm (every block, 634dbe2d) passed every part; a unit would
# have run the audio as instructions. Any write there, ours or stock's, fails the part (rc 7)
CODE_BYTES: list[tuple[int, int, str]] = []       # [lo, hi) byte addresses, the object
CODE_WRITES = {"writes": 0, "first": None}
FRAME: list = [None]                              # I6 at the routine's entry, this call

OURS: list[tuple[int, int, str]] = []            # (lo_sw, hi_sw, object)
# word (byte address & ~3) -> packed bits: owner k's read at bit 2k, its write at 2k+1 (OWNERS[k]; 0 is stock).
# A plain int per word: the runs touch millions of stock words (DDR delay lines) and a dict per word ran out of memory.
touched: dict[int, int] = {}
OWNERS: list[str] = ["stock"]
_owner_ix: dict[str, int] = {"stock": 0}


def unpack(v: int) -> dict:
    out = {}
    k = 0
    while v:
        if v & 3:
            out[OWNERS[k]] = v & 3
        v >>= 2
        k += 1
    return out


def ix(o: str) -> int:
    k = _owner_ix.get(o)
    if k is None:
        k = _owner_ix[o] = len(OWNERS)
        OWNERS.append(o)
    return k
# word -> a few (owner, kind, pc) examples
where: dict[int, list] = collections.defaultdict(list)
counts = collections.Counter()
EXEC: list = [None]                               # the pc of the instruction executing, None between steps
# audit pass 36, F84: every instruction the part executed, stock's and ours (short-word pcs). At the report a word written by
# an instruction that holds an executed instruction's first parcel is a write over code too (rc 7), whoever's code it is
EXECUTED: dict = {}                               # audit F86: sw -> the instruction's length in bytes (every parcel is code)


def our_objects() -> list[tuple[int, int, str]]:
    d = json.loads((ROOT / "src/dnfw/waverider/sharc_code.json").read_text())
    out = []
    for name, v in d.items():
        if not isinstance(v, dict) or "load_sw" not in v:
            continue
        lo = int(v["load_sw"], 16)
        par = v.get("object_parcels_be") or v.get("parcels_be") or ""
        n = len(par) // 4                         # 16-bit parcels: one short word each
        if n:
            out.append((lo, lo + n, name))
    return sorted(out)


_owner_cache: dict = {}


def code_bytes(pad: int = 64) -> list[tuple[int, int, str]]:
    """our objects as byte addresses, NOP padding included (an object whose next neighbour is nearer ends there)"""
    def at(sw):
        return 0x20000000 + (sw - 0xB80000) * 2 if sw >= 0xB80000 else sw * 2
    sys.path[:0] = [str(ROOT / "src")]
    from dnfw.waverider import dsp                # noqa: PLC0415
    objs = [(at(lo), at(hi), n) for lo, hi, n in our_objects()]
    out = []
    for lo, hi, n in objs:
        # (audit F84: by size, entry_mark (28 bytes) and click (12) had none.) click.asm has a room of 64 bytes, code and zeros
        # together (dsp.CLICK_ROOM); stereo's own words begin where it ends (sampler.stereo.DATA_L2)
        end = lo + dsp.CLICK_ROOM if n == "click" else hi + pad
        out.append((lo, min([end] + [l2 for l2, _h, _n in objs if l2 >= hi]), n))
    return out


def on_code(b: int, width: int) -> str | None:
    return next((n for lo, hi, n in CODE_BYTES if b < hi and lo < b + max(1, width)), None)


def owner(pc) -> str:
    o = _owner_cache.get(pc)
    if o is None:
        o = next((n for lo, hi, n in OURS if lo <= pc < hi), "stock")
        _owner_cache[pc] = o
    return o


def norm(a: int) -> int | None:
    """-> the plain byte address of a data access, or None (an MMR, nothing we map)."""
    if ALIAS <= a < ALIAS + 0x400000:
        a -= ALIAS
    for lo, hi in L1:
        if lo <= a < hi:
            return a
    for k, (lo, hi) in enumerate(NW):
        if lo <= a < hi:
            return a * 4
    if L2[0] <= a < L2[1] or DDR[0] <= a < DDR[1]:
        return a
    return None


def note(state, address, width, write: bool) -> None:
    a = getattr(address, "value", address)
    if not isinstance(a, int):
        return
    b = norm(a)
    if b is None:
        return
    if any(lo <= b < hi for lo, hi in EXEMPT):
        return
    pc = EXEC[0]
    if pc is None:                                # the harness's own pokes and reads (between steps)
        counts["harness"] += 1
        return
    o = owner(pc)
    bit = (2 if write else 1) << (2 * ix(o))
    for w in range(b & ~3, b + max(1, width), 4):
        old = touched.get(w, 0)
        if not old & bit:
            touched[w] = old | bit
            if (o != "stock" or old & ~3) and len(where[w]) < 6:
                where[w].append((o, "w" if write else "r", pc))
    counts[("ours" if o != "stock" else "stock", write)] += 1


def install(runner_cls) -> None:
    step = getattr(runner_cls.step, "__wrapped_memmap__", runner_cls.step)

    def traced_step(self):
        pc = EXEC[0] = self.state.pc_sw
        if pc not in EXECUTED:                        # audit F84, F86: the instruction's own length (16, 32 or 48 bits)
            EXECUTED[pc] = getattr(self._decode(pc), "length_bytes", None) or 6
        if pc == UNPACK_SW or pc == TAIL3_RET_SW:      # audit F53 (a)
            i6 = getattr(self.state.uregs[16 + 6], "value", None)
            if pc == UNPACK_SW:
                STACK["calls"] += 1
                FRAME[0] = i6
                STACK.setdefault("frames", collections.Counter())[hex(i6) if i6 is not None else "?"] += 1
            elif i6 == 0:
                STACK["i6_zero_after_third_tail_call"] += 1
                STACK["first"] = STACK["first"] or {"call": STACK["calls"], "what": "I6 = 0 at sw 0x1c3064"}
        try:
            return step(self)
        finally:
            EXEC[0] = None
            if pc == UNPACK_RETURN_SW:
                FRAME[0] = None                       # (the routine has returned: its frame is no longer one)
    traced_step.__wrapped_memmap__ = step
    runner_cls.step = traced_step
    import sharc_core.memory as mem
    orig_r, orig_w = mem._dm_read, mem._dm_write
    orig_r = getattr(orig_r, "__wrapped_memmap__", orig_r)
    orig_w = getattr(orig_w, "__wrapped_memmap__", orig_w)

    def r(state, address, width, *args, **kw):
        note(state, address, width, False)
        return orig_r(state, address, width, *args, **kw)

    def w(state, address, width, value):
        pc, fr = EXEC[0], FRAME[0]
        if pc is not None and fr:                     # audit F53 (a): stock above the routine's frame
            a = getattr(address, "value", address)
            b = norm(a) if isinstance(a, int) else None
            if b is not None and fr < b < STACK_TOP and owner(pc) == "stock":
                STACK["stock_writes_above_the_frame"] += 1
                STACK["first"] = STACK["first"] or {"call": STACK["calls"], "pc": hex(pc), "address": hex(b),
                                                    "frame": hex(fr)}
        if pc is not None:                            # audit F83
            a = getattr(address, "value", address)
            b = norm(a) if isinstance(a, int) else None
            hit = on_code(b, width) if b is not None else None
            if hit:
                CODE_WRITES["writes"] += 1
                CODE_WRITES["first"] = CODE_WRITES["first"] or {"pc": hex(pc), "by": owner(pc), "address": hex(b), "on": hit}
        note(state, address, width, True)
        return orig_w(state, address, width, value)
    r.__wrapped_memmap__ = orig_r
    w.__wrapped_memmap__ = orig_w
    for m in list(sys.modules.values()):
        for name, new, old in (("_dm_read", r, orig_r), ("_dm_write", w, orig_w)):
            cur = getattr(m, name, None)
            if cur is old or getattr(cur, "__wrapped_memmap__", None) is old:
                try:
                    setattr(m, name, new)
                except (AttributeError, TypeError):
                    pass


def ranges(words: list[int]) -> list[tuple[int, int]]:
    out = []
    for w in sorted(words):
        if out and w == out[-1][1]:
            out[-1][1] = w + 4
        else:
            out.append([w, w + 4])
    return [tuple(x) for x in out]


def shared_list() -> list[tuple[int, int, str, frozenset]]:
    """docs/memmap.json's `shared`: [lo, hi) words meant to be shared, by the owners named (and only them)"""
    p = ROOT / "docs/memmap.json"
    if NO_REVIEW or not p.exists():
        return []
    return [(int(e["lo"], 16), int(e["hi"], 16), e["name"], frozenset(e["owners"]))
            for e in json.loads(p.read_text())["shared"]]


def clash(d: dict) -> bool:
    """two owners on one word, one of OUR objects writing it: our write reaching stock or another of our
    objects, or stock (or another object) touching a word we keep. Our reads of what stock alone writes
    (the frame, its parameters) are inputs, not clashes."""
    if len(d) < 2:
        return False
    ours_w = [o for o, b in d.items() if o != "stock" and b & 2]
    return any(o != w for w in ours_w for o in d)


def analyse() -> dict:
    shared = shared_list()

    def known(w):
        owners = set(unpack(touched[w]))
        return next((n for lo, hi, n, ok in shared if lo <= w < hi and owners <= ok), None)
    clash_w = [w for w, v in touched.items() if v > 3 and clash(unpack(v))]
    ours_mem = ours_by_address()
    stray_w = [w for w, v in touched.items() if v & 2 and any(lo <= w < hi for lo, hi in ours_mem)
               and not any(lo <= w < hi and "stock" in ok for lo, hi, _n, ok in shared)]   # audit F53 (a), third part
    per_obj = collections.defaultdict(list)
    for w, v in touched.items():
        if v <= 3:
            continue
        for o in unpack(v):
            if o != "stock":
                per_obj[o].append(w)
    out = {"counts": {(k if isinstance(k, str) else f"{k[0]} {'write' if k[1] else 'read'}"): n
                      for k, n in counts.items()},
           "our_objects": [(f"{lo:#x}", f"{hi:#x}", n) for lo, hi, n in OURS],
           "footprint": {o: [(f"{lo:#x}", f"{hi:#x}") for lo, hi in ranges(ws)] for o, ws in sorted(per_obj.items())},
           "overlaps": [],
           "stock_in_our_memory": [(f"{lo:#x}", f"{hi:#x}") for lo, hi in ranges(stray_w)]}
    groups = collections.OrderedDict()
    for w in sorted(clash_w):
        key = tuple(sorted(unpack(touched[w]).items()))
        last = next(reversed(groups), None) if groups else None
        if last and last[1] == key and last[0][1] == w:
            (lo, _hi), k = last
            del groups[last]
            groups[((lo, w + 4), key)] = None
        else:
            groups[((w, w + 4), key)] = None
    for (lo, hi), key in groups:
        who = ", ".join(f"{o} {'rw' if b == 3 else 'w' if b == 2 else 'r'}" for o, b in key)
        ex = [(o, k, f"{pc:#x}" if isinstance(pc, int) else pc) for o, k, pc in where[lo][:6]]
        out["overlaps"].append({"lo": f"{lo:#x}", "hi": f"{hi:#x}", "bytes": hi - lo, "who": who,
                                "shared": known(lo), "examples": ex})
    out["clashes"] = [o for o in out["overlaps"] if not o["shared"]]
    # the footprint against the reviewed baseline (docs/memmap-footprint.json): a word an object touches outside every
    # span recorded for it is new memory for that object, to be reviewed (a mix stage reaching words it
    # had never used before)
    base = footprint_baseline()
    new = {}
    if base is not None:
        for o, ws in per_obj.items():
            spans = base.get(o, [])
            outside = [w for w in ws if not any(lo <= w < hi for lo, hi in spans)]
            if outside:
                new[o] = [(f"{lo:#x}", f"{hi:#x}") for lo, hi in ranges(outside)]
    out["new_footprint"] = new
    out["spans"] = {o: [(f"{lo:#x}", f"{hi:#x}") for lo, hi in coalesce(ws)] for o, ws in per_obj.items()}
    return out


GAP = 0x40                                        # words this close are one span (a scene may touch every other word)


def coalesce(words: list[int]) -> list[tuple[int, int]]:
    out = []
    for lo, hi in ranges(words):
        if out and lo - out[-1][1] <= GAP:
            out[-1][1] = hi
        else:
            out.append([lo, hi])
    return [tuple(x) for x in out]


NO_REVIEW = []                                    # a gate part (--runner-rc): record only; the merge reviews (its reads
                                                  # then leave the part's cached pass alone when the lists change)


def footprint_baseline():
    p = ROOT / "docs/memmap-footprint.json"
    if NO_REVIEW or not p.exists():
        return None
    return {o: [(int(lo, 16), int(hi, 16)) for lo, hi in spans] for o, spans in json.loads(p.read_text())["spans"].items()}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=pathlib.Path, default=ROOT / "out/memmap.json")
    p.add_argument("--runner-rc", action="store_true",
                   help="exit with the runner's own code (the gate's parts: the memory verdict is the merge's, later)")
    p.add_argument("--write-baseline", action="store_true",
                   help="with --merge: record the merged footprint as docs/memmap-footprint.json (after review)")
    p.add_argument("--merge", nargs="+", type=pathlib.Path,
                   help="no run: merge the raw traces of earlier runs (their --out files) and report")
    a, rest = p.parse_known_args(argv)
    OURS[:] = our_objects()
    CODE_BYTES[:] = code_bytes()
    if a.runner_rc:
        NO_REVIEW.append(True)
    if a.merge:
        for f in a.merge:
            for lo, hi, d in json.loads(f.read_text())["raw"]:
                bits = 0
                for o, b in d.items():
                    bits |= b << (2 * ix(o))
                for w in range(lo, hi, 4):
                    touched[w] = touched.get(w, 0) | bits
            for w, ex in json.loads(f.read_text()).get("raw_where", {}).items():
                where[int(w, 16)] = (where[int(w, 16)] + [tuple(e) for e in ex])[:6]
            st = json.loads(f.read_text()).get("stack")      # audit F53 (a)
            if st:
                for k in ("calls", "i6_zero_after_third_tail_call", "stock_writes_above_the_frame"):
                    STACK[k] += st.get(k, 0)
                for k, n in (st.get("frames") or {}).items():
                    STACK.setdefault("frames", collections.Counter())[k] += n
                STACK["first"] = STACK["first"] or (st.get("first") and dict(st["first"], part=f.name))
            cw = json.loads(f.read_text()).get("code_writes")      # audit F83
            if cw:
                CODE_WRITES["writes"] += cw["writes"]
                CODE_WRITES["first"] = CODE_WRITES["first"] or (cw["first"] and dict(cw["first"], part=f.name))
        rc = report(a.out, 0)
        if a.write_baseline:
            res = json.loads(a.out.read_text())
            (ROOT / "docs/memmap-footprint.json").write_text(json.dumps(
                {"note": "each of the mod's DSP objects' reviewed footprint (word spans, GAP-coalesced), from sharc_memmap.py's "
                         "merged traces; a word outside its object's spans is reported as new memory",
                 "spans": res["spans"]}, indent=1))
        return rc
    import sharc_waverider_m5 as G
    bind = G.fx.bind

    def bound(*args, **kw):
        r = bind(*args, **kw)
        install(G.fx.sr.Runner)
        return r
    G.fx.bind = bound
    rc = 0
    try:
        r = G.main(rest)
        rc = r if isinstance(r, int) else 0
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if isinstance(e.code, str):
            print(f"the runner stopped: {e.code}", flush=True)     # else its reason was lost (2026-12-23)
    verdict = report(a.out, rc)
    bad_stack = 7 if CODE_WRITES["writes"] else 6 if stack_broken() else 0          # audit F83, F53 (a): the runner's truth, not a review list
    return (rc or bad_stack) if a.runner_rc else (rc or bad_stack or verdict)


def stack_broken() -> bool:
    return bool(STACK["i6_zero_after_third_tail_call"] or STACK["stock_writes_above_the_frame"])


def report(out: pathlib.Path, rc: int) -> int:
    res = analyse()
    res["runner_rc"] = rc
    res["stack"] = dict(STACK)                    # audit F53 (a)
    if EXECUTED:                                  # audit F84: a write over any instruction the part ran, stock's too
        wbits = int("10" * 32, 2)
        for sw, n in sorted(EXECUTED.items()):
            b = 0x20000000 + (sw - 0xB80000) * 2 if sw >= 0xB80000 else sw * 2
            for w in range(b & ~3, b + n, 4):     # audit F86: every word the instruction spans, not only its first parcel's
                if touched.get(w, 0) & wbits:
                    CODE_WRITES["writes"] += 1
                    CODE_WRITES["first"] = CODE_WRITES["first"] or {"executed_pc": hex(sw), "address": hex(w),
                                                                    "by": [e for e in where.get(w, []) if e[1] == "w"][:3]}
        EXECUTED.clear()
    res["code_writes"] = dict(CODE_WRITES)        # audit F83
    runs = []                                     # [lo, hi, {owner: bits}]: every word, run-length coded
    for w in sorted(touched):
        v = touched[w]
        if runs and runs[-1][1] == w and runs[-1][3] == v:
            runs[-1][1] = w + 4
        else:
            runs.append([w, w + 4, None, v])
    res["raw"] = [[lo, hi, unpack(v)] for lo, hi, _n, v in runs]
    res["raw_where"] = {f"{w:#x}": [list(e) for e in ex] for w, ex in where.items() if ex}
    a_out = out
    a_out.parent.mkdir(parents=True, exist_ok=True)
    a_out.write_text(json.dumps(res))
    print(f"\nmemmap: {res['counts']}")
    print(f"  {len(res['overlaps'])} overlapping ranges, {len(res['clashes'])} not listed as shared:")
    for o in res["clashes"][:60]:
        print(f"   {o['lo']}..{o['hi']} ({o['bytes']} B) {o['who']}  e.g. {o['examples'][:3]}")
    for o, rs in res["new_footprint"].items():
        print(f"  NEW memory for {o}: {rs[:8]}{' ...' if len(rs) > 8 else ''}")
    if res["stock_in_our_memory"]:
        print(f"  stock wrote inside our memory (audit F53 (a), not listed as shared with stock"
              f"{'; a part does not read the list, the merge judges' if NO_REVIEW else ''}): {res['stock_in_our_memory'][:12]}")
    print(f"  stock's stack (audit F53): {STACK['calls']} calls of sw 0x1c2712, I6 = 0 after the third tail call "
          f"{STACK['i6_zero_after_third_tail_call']}, stock writes above the frame {STACK['stock_writes_above_the_frame']}"
          + (f", first {STACK['first']}" if STACK["first"] else ""))
    print(f"  writes over our code (audit F83): {CODE_WRITES['writes']}" + (f", first {CODE_WRITES['first']}" if CODE_WRITES["first"] else ""))
    print(f"  written to {a_out}")
    return 1 if res["clashes"] or res["new_footprint"] or stack_broken() or CODE_WRITES["writes"] or (res["stock_in_our_memory"] and not NO_REVIEW) else 0


if __name__ == "__main__":
    raise SystemExit(main())
