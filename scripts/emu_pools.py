"""v0.38, per-project sample pools in the ColdFire emulator (csrc/sampler/pools.c,
docs/project-pools.md): the `pools` scenario of `emu_waverider_menu.py`'s link16 step, with
the +Drive and the DSP played by Python (as link16's other scenarios).

The OS's own project code runs where the emulator can: a LOAD through ProjectManager's load
`0x40042E6E` (its +Drive read `0x40042B92` and temp-slot write `0x40040190` stubbed to
succeed, as docs/project-pools-research.md's probe did), so the build's three detours there
and the stock slot setter run; a NEW through its slot-setting site `0x40042AF0` (entered
from a stub frame, the rest of NEW skipped: the emulator cannot run it to the end), so its
detour and the stock setter run. Then, every audio period, the DSP's directory is checked:
an entry the DSP holds is the switched-to project's, over frames that are whole -- never a
sample of another project, never one half sent.

What it checks, in order (each a key of the result's "facts"):

1. migration: an image as v0.37 left it (three samples), no lists: the first power-on writes
   the legacy list (the image's directory, byte for byte) and the superblock, and not one
   sector of the pool image;
2. LOAD of a project without a list (7): the legacy pool, nothing sent but entries;
3. a pool change in 7 (LOAD TO PROJECT of a library sample): 7's own list, at once;
4. LOAD 9 (no list): the legacy pool (7's new sample silent), then a change in 9: one
   slot emptied, a second library sample loaded -- placed clear of 7's sample (another
   project's extent is never reused);
5. LOAD 7, LOAD 9, LOAD 7 ...: each its own slots; shared and resident samples cost nothing;
6. NEW (-1) and NEW in slot 12: an empty pool; 12's list written empty; LOAD 5 (made before
   the feature): today's pool; LOAD 12: empty;
7. a power cycle: the lists and the owner read back; the kit's sample first; each list's
   pool as it was;
8. a corrupted list: its previous copy; both copies corrupted: the legacy pool;
9. frames changed behind our back (an older build): that slot silent, never the wrong one;
10. the image changed behind our back: kept, into the owner's list;
11. a power cut after each sector of a pool change's writes, and of a switch's: every
    power-on after it finds a whole pool, the right owner's, and no list lost;
12. every sector written lies in the pool image or the lists' region, none past the device;
    and the image, at the end, is one v0.37 reads as it reads its own (downgrade);
12b. (v0.40 review) a LOAD that ends with no switch waits half a second for a NEW, whether the
    period it ended in is even or odd (939cbc42 gave the wait up at once on an even one); the
    DSP's load stamped in the pass it is read reads as seen.
13. (v0.88) another project's take over the whole recordings' area holds none of this one's room;
14. (v0.92, POOL FULL in a new project) (a) another project's sample gives its room when the pool
    has none only if the library holds its copy and its list holds its sum: no LIBID, a LIBID the
    library lacks, or no sum, and it keeps its room; (b) a loaded project's sample whose room another
    took comes back from the library into the pool's own room, whole, and plays (section 9 is the
    control, the give-back off: silent, emptied).
"""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import struct

ACTIVE = A(0x405CD899)
PJ_LOAD, PJ_GET_PROJECT = 0x40042E6E, A(0x4018A97A)
SAVE_AS = 0x400402D8                    # interactiveSave's (project, slot, cb)
STUB_OPEN, STUB_TEMP = 0x40042B92, 0x40040190      # the load's +Drive read, its temp-slot write
NEW_SITE, NEW_AFTER = 0x40042AF0, 0x40042AFA
STORE_SECTOR = 0x600000
PL_SB, PL_LISTS, PL_SPAN, PL_END = 0x6D0000, 0x6D0100, 256, 0x6D0100 + 2 * 129 * 256
BL_RANGES = ((0x6E0600, 0x6E0600 + 2 * 64 * 464), (0x6F0800, 0x6F0800 + 2 * 64 * 464))   # v0.65: the bank lists
LIB, LIB_DATA = 0x700000, 0x700000 + 1 + 256 + 4


def csum(b):
    a, c = 1, 0
    for x in b:
        a = (a + x) & 0xFFFFFFFF
        c = (c + a) & 0xFFFFFFFF
    return (c << 16 ^ a) & 0xFFFFFFFF


def adler(b, s=1):
    a_, b_ = s & 0xFFFF, s >> 16
    for x in b:
        a_ = (a_ + x) % 65521
        b_ = (b_ + a_) % 65521
    return b_ << 16 | a_


def run(cx):
    import os
    stop = int(os.environ.get("POOLS_STOP", "99"))     # (debugging: end after section N)
    m, call, long, period = cx["machine"], cx["call"], cx["long"], cx["period"]
    disk, io, pool, dsp, syms = cx["disk"], cx["io"], cx["pool"], cx["dsp"], cx["syms"]
    SL, SM, base, guest_call = cx["SL"], cx["SM"], cx["base"], cx["guest_call"]
    scratch = cx["scratch"]
    facts, notes = {}, {}
    wlog = []
    io["log"] = wlog
    io.pop("errors", None)                            # every write, in order: (sector, data)

    def i32(name):
        return struct.unpack(">i", m.read(syms[name], 4))[0]

    def put(name, v):
        m.write(syms[name], struct.pack(">i", v))

    def on_disk(sector, n):
        return b"".join(disk.get(sector + k, bytes(512)) for k in range(n))

    disk.clear()                                # (the snapshot's own boot ran on an empty +Drive)
    # -- the content: three samples in a v0.37 image, two in the library ------------------
    def tone(n, a, p):
        return [a * ((k * p % 200) / 100 - 1) for k in range(n)]
    snd = [tone(1200, 0.5, 7), tone(900, 0.4, 13), tone(700, 0.3, 29)]
    names = ["KICK", "SNARE", "HAT"]
    img = SL.pool_bytes(snd, base, [1.0] * 3, [SM.FMT_I16] * 3, names)
    img = bytearray(img + bytes((-len(img)) % 512))
    dir0 = bytes(img[:SM.DATA_OFFSET])
    magic, nbytes, ck = 0x444E3251, len(img), csum(dir0)
    disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck, (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
    for k in range(len(img) // 512):
        disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
    img_frames = {n: bytes(img[struct.unpack_from("<I", img, 8 + 16 * s)[0] - base:][:2 * len(snd[s])])
                  for s, n in enumerate(names)}

    import random
    rng = random.Random(38)
    # 2026-12-23: in a stereo build LIBX is a stereo sample (format 2, 4 bytes a frame), so every path below (the load into a
    # project, the lists, the power cycles, the switch, the give-back) carries one beside mono ones. bk_next gave a stereo
    # sample half its room and its second half was lost; no check had a stereo sample come back
    XT, XB = (SM.FMT_I16S, 4) if SM.STEREO else (SM.FMT_I16, 2)
    libx = bytes(rng.randrange(256) for _ in range(XB * 1500))
    liby = bytes(rng.randrange(256) for _ in range(2 * 800))

    def lent(start, frames, folder, name, data, fmt=1):
        e = bytearray(64)
        struct.pack_into("<III", e, 0, start, frames, 0x3F800000)
        e[12], e[13] = fmt, folder
        struct.pack_into("<I", e, 16, adler(data))
        struct.pack_into("<I", e, 20, (len(data) + 511) // 512)
        e[24:24 + len(name)] = name.encode()
        struct.pack_into("<I", e, 60, adler(bytes(e[:60])) ^ 0x4C494245)
        return bytes(e)
    xs, ys = LIB_DATA, LIB_DATA + (len(libx) + 511) // 512
    idx = lent(xs, 1500, 0, "LIBX ONE", libx, XT) + lent(ys, 800, 0, "LIBY TWO", liby)
    sb = [0x444E324C, 1, 2048]
    sb.append((~sb[0] ^ sb[1] ^ sb[2] ^ 0x5AA5C33C) & 0xFFFFFFFF)
    disk[LIB] = struct.pack(">4I", *sb).ljust(512, b"\0")
    ix = idx.ljust(256 * 512, b"\0")
    for k in range(256):
        if any(ix[512 * k:512 * k + 512]):
            disk[LIB + 1 + k] = ix[512 * k:512 * k + 512]
    fold = (b"INCOMING".ljust(32, b"\0") + b"RECORDED".ljust(32, b"\0")).ljust(4 * 512, b"\0")
    for k in range(4):
        disk[LIB + 257 + k] = fold[512 * k:512 * k + 512]
    for start, data in ((xs, libx), (ys, liby)):
        pd = data + bytes((-len(data)) % 512)
        for k in range(len(pd) // 512):
            disk[start + k] = pd[512 * k:512 * k + 512]
    # what each frame address must hold (the image's samples now, the library's once loaded)
    by_name = {"LIBX ON": libx, "LIBY TW": liby}
    known = {struct.unpack_from("<I", img, 8 + 16 * s_)[0]: img_frames[n_] for s_, n_ in enumerate(names)}

    # -- what the DSP holds ------------------------------------------------------------------
    def dsp_entry(k):
        return tuple(pool.get(2 + 4 * k + j, 0) for j in range(4))

    def dsp_bytes(addr, n):
        lo = (addr - base) // 4
        return b"".join(struct.pack("<I", pool.get(lo + j, 0)) for j in range((n + 3) // 4))[:n]

    def image_dir():
        return on_disk(STORE_SECTOR + 1, 8)

    def entries(d):
        return [struct.unpack_from("<4I", d, 8 + 16 * k) for k in range(SM.POOL_SLOTS)]

    def name_of(d, k):
        return d[SM.NAMES_OFFSET + SM.NAME_BYTES * k:SM.NAMES_OFFSET + SM.NAME_BYTES * (k + 1)].split(b"\0")[0].decode("latin-1")

    def pool_names(d):
        return {k: name_of(d, k) for k, e in enumerate(entries(d)) if e[0] >= base + SM.DATA_OFFSET and e[1]}

    watch = {"target": None, "grace": 0, "bad": [], "checked": 0}

    def check_dsp():
        """every entry the DSP holds: the target's, over its own whole frames"""
        t = watch["target"]
        prev = None
        if t == "follow":
            watch["phase"] = "follow"                       # (outside a switch: the pool as it is now)
            t = target_from(image_dir())
            # an edit inside the same project (a slot emptied) reaches the +Drive's directory
            # one UI pass before the DSP's: the entry it had a moment ago, with its own bytes,
            # is that project's own sample still, for those few periods
            if t != watch.get("cur"):           # the pool as it was before its last change
                watch["prev"], watch["cur"] = watch.get("cur"), t
            prev = watch.get("prev")
        else:
            watch["prev"] = watch["cur"] = None
        if t is None or watch["grace"] > 0:
            watch["grace"] -= 1
            return
        want_e, want_n = t
        for k in range(SM.POOL_SLOTS):
            e = dsp_entry(k)
            if not e[0] and not e[1]:
                continue
            watch["checked"] += 1
            ok = e == want_e[k] and k in want_n
            if not ok and prev is not None and e == prev[0][k] and k in prev[1]:
                want_n = {**want_n, k: prev[1][k]}
                ok = True
                watch["edit_lag"] = watch.get("edit_lag", 0) + 1
            if ok:
                # the bytes it must hold: a library sample's by its name (wherever it was
                # placed), the image's own by its address (they keep it through renames)
                data = by_name.get(want_n[k]) or known.get(e[0])
                ok = data is not None and e[1] * 2 <= len(data) and dsp_bytes(e[0], 2 * e[1]) == data[:2 * e[1]]
            if not ok and len(watch["bad"]) < 8:
                watch["bad"].append((k, [hex(x) for x in e], want_n.get(k), watch.get("where"), watch.get("phase"),
                                     i32("smp_pl_state"), i32("smp_lstate"), long("smp_pl_switches")))

    def step(n=1):
        for _ in range(n):
            period()
            call("smp_boot")
            check_dsp()

    def settle(limit=6000):
        quiet = 0
        for i in range(limit):
            step()
            if (i32("smp_pl_state") == 0 and i32("smp_lstate") in (0, 4) and long("smp_booted") == 2):
                quiet += 1
                if quiet > 15:
                    return i
            else:
                quiet = 0
        return -1

    def target_from(d):
        es = entries(d)
        return ([e if (e[0] >= base + SM.DATA_OFFSET and e[1]) else (0, 0, 0, 0) for e in es], pool_names(d))

    def os_load(slot):
        old = (m.read(STUB_OPEN, 4), m.read(STUB_TEMP, 4))
        m.write(STUB_OPEN, bytes.fromhex("70014e75"))
        m.write(STUB_TEMP, bytes.fromhex("70014e75"))
        guest_call(PJ_GET_PROJECT)
        proj = guest_call.returned["d0"]
        fn = scratch
        m.write(fn, bytes(32))
        guest_call(PJ_LOAD, proj, slot & 0xFFFFFFFF, fn, limit=20_000_000)
        m.write(STUB_OPEN, old[0])
        m.write(STUB_TEMP, old[1])
        return struct.unpack(">b", m.read(ACTIVE, 1))[0]

    def os_new(slot):
        stub = scratch + 0x100
        # link.w %fp,#0 ; movea.l 8(%fp),%a2 ; subq.l #4,%sp ; jmp NEW_SITE -- NEW's frame, to
        # the site; at NEW_AFTER (for this call only) unlk %fp ; rts back
        m.write(stub, bytes.fromhex("4e560000246e0008598f4ef9") + struct.pack(">I", NEW_SITE))
        old = m.read(NEW_AFTER, 4)
        m.write(NEW_AFTER, bytes.fromhex("4e5e4e75"))
        guest_call(PJ_GET_PROJECT)
        proj = guest_call.returned["d0"]
        guest_call(stub, proj, slot & 0xFFFFFFFF, limit=2_000_000)
        m.write(NEW_AFTER, old)
        return struct.unpack(">b", m.read(ACTIVE, 1))[0]

    def switch(fn, slot, want_dir=None):
        """a LOAD or NEW, then the periods until the pool is whole; the DSP watched throughout"""
        skipped0, sw0 = long("smp_pl_skipped"), long("smp_pl_switches")
        fs0 = {k: v for k, v in pool.items() if 4 * k >= SM.DATA_OFFSET}
        act = fn(slot)
        # until the ISR's blank lands, the DSP still holds the old pool: a few periods
        watch["target"] = None
        blank_at = None
        for i in range(40):
            step()
            if all(not dsp_entry(k)[0] and not dsp_entry(k)[1] for k in range(SM.POOL_SLOTS)) and blank_at is None:
                blank_at = i + 1
                break
        # until the switch is applied: nothing at all may play
        watch["target"] = ([(0, 0, 0, 0)] * SM.POOL_SLOTS, {})
        watch["phase"] = f"switch {fn.__name__}({slot}): silent"
        watch["grace"] = 0
        for i in range(6000):
            if long("smp_pl_switches") != sw0 or (i32("smp_pl_state") == 0 and i > 10):
                break
            step()
        d = image_dir()
        watch["target"] = target_from(want_dir if want_dir is not None else d)
        watch["phase"] = f"switch {fn.__name__}({slot}): the new pool"
        n = settle()
        watch["target"] = "follow"
        watch["cur"], watch["prev"] = target_from(image_dir()), None
        d = image_dir()
        changed = sum(1 for k, v in pool.items() if 4 * k >= SM.DATA_OFFSET and fs0.get(k) != v)
        return {"active": act, "blank_periods": blank_at, "settle": n, "owner": i32("smp_pl_owner"),
                "src": i32("smp_pl_src"), "switches": long("smp_pl_switches") - sw0,
                "skipped": long("smp_pl_skipped") - skipped0, "frame_words_written": changed,
                "pool": pool_names(d)}

    def dsp_pool():
        out = {}
        d = image_dir()
        for k in range(SM.POOL_SLOTS):
            e = dsp_entry(k)
            if e[0] or e[1]:
                out[k] = name_of(d, k)
        return out

    def list_dir(p):
        """list P's newest whole copy on the +Drive, as pools.c's reader takes it -> (dir, sums, seq)"""
        best = None
        for c in (0, 1):
            s = PL_LISTS + PL_SPAN * (2 * p + c)
            h = struct.unpack(">12I", disk.get(s, bytes(512))[:48])
            if h[0] != 0x444E324B or h[2] != p or h[11] != (csum(struct.pack(">11I", *h[:11])) ^ 0x504C4B31):
                continue
            body = on_disk(s + 1, 9)
            if csum(body[:512]) != h[6] or csum(body[512:]) != h[7]:
                continue
            if best is None or h[3] > best[2]:
                best = (body[512:], struct.unpack(">128I", body[:512]), h[3], h[4], c)
        return best

    def sb_read():
        best = None
        for c in (0, 1):
            w = struct.unpack(">11I", disk.get(PL_SB + c, bytes(512))[:44])
            if w[0] != 0x444E324A or w[10] != (csum(struct.pack(">10I", *w[:10])) ^ 0x504C5342):
                continue
            if best is None or w[2] > best[2]:
                best = w
        return best

    def power_cycle(active, limit=8000, until=None):
        """off and on: the DSP's memory gone, our RAM garbage, the counters as the chunk loads them.
        UNTIL (v0.92, section 14b): also wait for it, the title bar's pop-up polled as rec_poll does"""
        pool.clear()
        dsp.update(seq=None, state=0, vdone=0, vsum=0, vsum2=0, send=None, ram=0)
        m.write(ACTIVE, struct.pack(">b", active))
        for n in ("smp_booted", "smp_lib_state", "smp_pl_on", "smp_pl_state", "smp_lstate",
                  "smp_pj_begins", "smp_pj_ends", "smp_pj_loads", "smp_pj_news", "smp_pj_last", "smp_blank_req"):
            put(n, 0)
        mir = cx["mirror"]
        m.write(mir + 0x140000, b"\xA5" * 0xD4000)
        m.write(mir + 0x220000, b"\x5A" * 0xC000 + b"\x5A" * 2560)
        watch["target"] = None
        for i in range(limit):
            period()
            call("smp_boot")
            if until is not None:
                call("smp_fb_load_poll")
            if (long("smp_booted") == 2 and i32("smp_pl_state") == 0 and i32("smp_lstate") in (0, 4) and i > 20
                    and (until is None or until())):
                break
        watch["target"] = target_from(image_dir())
        watch["phase"] = f"power-on {active}"
        watch["grace"] = 0
        settle()
        watch["target"] = "follow"
        watch["cur"], watch["prev"] = target_from(image_dir()), None
        return i32("smp_pl_boot_case")

    watch["where"] = "1"
    # 1. migration -------------------------------------------------------------------------
    m.write(ACTIVE, struct.pack(">b", 4))
    wlog.clear()
    case = power_cycle(4)
    sbw = sb_read()
    leg = list_dir(128)
    img_writes = [s for s, _ in wlog if STORE_SECTOR <= s < PL_SB]
    facts["1 migration: legacy list == the image's directory, superblock owner 4, nothing written to the image"] = (
        case == 1 and leg is not None and leg[0] == dir0 and sbw is not None and sbw[4] == 4
        and not img_writes and i32("smp_pl_on") == 1 and dsp_pool() == {0: "KICK", 1: "SNARE", 2: "HAT"})
    notes["1"] = {"case": case, "writes": len(wlog), "image_writes": len(img_writes), "dsp": dsp_pool(),
                  "sb": list(sbw) if sbw else None}
    # the legacy list's sums, filled in once the load had read the frames
    leg = list_dir(128)
    facts["1b the legacy list's sums known after the power-on load"] = leg is not None and all(leg[1][k] for k in range(3))

    if stop < 2:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 2}
    watch["where"] = "2"
    # 2. LOAD 7 (no list): the legacy pool, nothing but entries sent ---------------------------
    r = switch(os_load, 7)
    notes["2"] = r
    facts["2 LOAD 7 (no list): the legacy pool, its samples resident (no frame sent)"] = (
        r["active"] == 7 and r["owner"] == 7 and r["src"] == 128 and r["pool"] == {0: "KICK", 1: "SNARE", 2: "HAT"}
        and r["frame_words_written"] == 0 and r["skipped"] == 3 and dsp_pool() == r["pool"]
        and (r["blank_periods"] or 99) <= 8)

    if stop < 3:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 3}
    watch["where"] = "3"
    # 3. a change in 7: LOAD TO PROJECT of LIBX -------------------------------------------------
    call("smp_lib_load", 0)
    for _ in range(3000):
        step()
        if long("smp_lp_done") >= 1 and i32("smp_lstate") in (0, 4) and i32("smp_pl_state") == 0:
            break
    step(200)
    l7 = list_dir(7)
    facts["3 a change in 7 (LOAD TO PROJECT): 7's own list at once, the DSP has it"] = (
        l7 is not None and pool_names(l7[0]) == {0: "KICK", 1: "SNARE", 2: "HAT", 3: "LIBX ON"}
        and dsp_pool().get(3) == "LIBX ON" and l7[1][3] != 0)
    x_ent = entries(image_dir())[3]
    known[x_ent[0]] = libx
    notes["3"] = {"list7": pool_names(l7[0]) if l7 else None, "x_entry": [hex(v) for v in x_ent],
                  "sum3": l7[1][3] if l7 else None}

    if stop < 4:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 4}
    watch["where"] = "4"
    # 4. LOAD 9 (no list), then changes in 9 ------------------------------------------------------
    r = switch(os_load, 9)
    notes["4"] = r
    facts["4 LOAD 9 (no list): the legacy pool; 7's sample silent, nothing sent"] = (
        r["owner"] == 9 and r["src"] == 128 and r["pool"] == {0: "KICK", 1: "SNARE", 2: "HAT"}
        and dsp_pool() == r["pool"] and r["frame_words_written"] == 0)
    call("smp_discard", 1)
    step(100)
    call("smp_lib_load", 1)
    for _ in range(3000):
        step()
        if long("smp_lp_done") >= 2 and i32("smp_lstate") in (0, 4) and i32("smp_pl_state") == 0:
            break
    step(200)
    l9 = list_dir(9)
    y_ent = entries(image_dir())[1]
    known[y_ent[0]] = liby
    xa, xb = x_ent[0] - base, x_ent[0] - base + XB * 1500
    ya, yb = y_ent[0] - base, y_ent[0] - base + 2 * 800
    facts["4b changes in 9 (slot 2 emptied, LIBY loaded): 9's own list; LIBY clear of 7's LIBX"] = (
        l9 is not None and pool_names(l9[0]) == {0: "KICK", 1: "LIBY TW", 2: "HAT"}
        and (yb <= (xa & ~511) or ya >= ((xb + 511) & ~511)) and dsp_pool() == {0: "KICK", 1: "LIBY TW", 2: "HAT"}
        and list_dir(128)[0] == dir0)
    notes["4b"] = {"x": [hex(xa), hex(xb)], "y": [hex(ya), hex(yb)], "list9": pool_names(l9[0]) if l9 else None}

    if stop < 5:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 5}
    watch["where"] = "5"
    # 5. back and forth ---------------------------------------------------------------------------
    rs = [switch(os_load, 7), switch(os_load, 9), switch(os_load, 7)]
    notes["5"] = rs
    facts["5 LOAD 7, 9, 7: each its own slots, shared samples never sent again"] = (
        rs[0]["pool"] == rs[2]["pool"] == {0: "KICK", 1: "SNARE", 2: "HAT", 3: "LIBX ON"}
        and rs[1]["pool"] == {0: "KICK", 1: "LIBY TW", 2: "HAT"}
        and all(r_["frame_words_written"] == 0 for r_ in rs) and all(r_["src"] == r_["owner"] for r_ in rs))

    if stop < 6:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 6}
    watch["where"] = "6"
    # 6. NEW, NEW in a slot, a legacy project, the NEW one again ------------------------------------
    r_new = switch(os_new, -1)
    r_new12 = switch(os_new, 12)
    l12 = list_dir(12)
    r5 = switch(os_load, 5)
    r12 = switch(os_load, 12)
    notes["6"] = {"new": r_new, "new12": r_new12, "load5": r5, "load12": r12}
    facts["6 NEW: an empty pool; NEW in 12: its list empty; LOAD 5 (old): today's pool; LOAD 12: empty"] = (
        r_new["pool"] == {} and r_new["owner"] == -1 and r_new["active"] == -1
        and r_new12["pool"] == {} and r_new12["owner"] == 12 and l12 is not None and pool_names(l12[0]) == {}
        and r5["pool"] == {0: "KICK", 1: "SNARE", 2: "HAT"} and r5["src"] == 128
        and r12["pool"] == {} and r12["src"] == 12 and dsp_pool() == {})

    watch["where"] = "6b"
    # 6b. SAVE AS (the OS's 0x400402D8, its +Drive writes stubbed; no detour: the poll sees the
    # slot byte move): 9's pool becomes 42's too, and stays 9's
    switch(os_load, 9)
    old = m.read(STUB_TEMP, 4)
    m.write(STUB_TEMP, bytes.fromhex("70014e75"))
    guest_call(PJ_GET_PROJECT)
    proj = guest_call.returned["d0"]
    m.write(scratch, bytes(32))
    guest_call(SAVE_AS, proj, 42, scratch, limit=20_000_000)
    m.write(STUB_TEMP, old)
    act42 = struct.unpack(">b", m.read(ACTIVE, 1))[0]
    step(300)
    l42, l9 = list_dir(42), list_dir(9)
    r42 = switch(os_load, 42)
    facts["6b SAVE AS 42 from 9: 42's list is 9's pool, 9's kept; LOAD 42 gives it"] = (
        act42 == 42 and i32("smp_pl_owner") == 42 and l42 is not None and l9 is not None
        and pool_names(l42[0]) == pool_names(l9[0]) == {0: "KICK", 1: "LIBY TW", 2: "HAT"}
        and r42["src"] == 42 and r42["pool"] == {0: "KICK", 1: "LIBY TW", 2: "HAT"} and r42["frame_words_written"] == 0)
    notes["6b"] = {"active": act42, "load42": r42}

    if stop < 7:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 7}
    watch["where"] = "7"
    # 7. a power cycle, with 7 active; its kit's sample first -----------------------------------
    switch(os_load, 7)
    kit = struct.unpack(">I", m.read(0x800052A0, 4))[0]
    if kit:
        m.write(kit + 52 + 0xDE, bytes([8]))                 # track 1 a ONESHOT on SAMP 4 (LIBX)
        m.write(kit + 52 + 20 + 2 * 43, bytes([4, 0]))
    first = {}
    case = power_cycle(7)
    notes["7"] = {"case": case, "dsp": dsp_pool()}
    order = list(struct.unpack(">2H", m.read(syms["smp_l_order"], 4)))   # (v0.65: u16 global slots)

    # 7b. 2026-12-27 (from RIFT's 6f68ef1f): a track given its sample while the pool loads (a cleared one brought back, another
    # kit): that slot goes next. The control: order_live off, the slot's old turn, last
    def came(live, ty=8):
        m.write(syms["smp_l_order"] + 2 * 4 * 128, struct.pack(">H", not live))   # (the word past the 512 slots)
        types = [kit + 52 + 1163 * t + 0xDE for t in range(16)]
        was = [m.read(a_, 1) for a_ in types]
        for a_ in types:
            m.write(a_, bytes([1]))                          # no sample track as the load begins
        call("smp_load")
        seen = []
        for _ in range(200):                                 # until the blank lands: the DSP still holds the pool
            if not dsp_pool():
                break
            step()
        for _ in range(3000):
            step()
            for k_ in dsp_pool():
                if k_ not in seen:
                    seen.append(k_)
            if len(seen) == 1:
                m.write(types[0], bytes([ty]))               # track 1: a ONESHOT (or a SMEAR) on SAMP 4
            if len(seen) == 4 and i32("smp_lstate") in (0, 4):
                break
        for a_, b_ in zip(types, was):
            m.write(a_, b_)
        return seen
    if kit:
        notes["7b"] = {"live": came(1), "smear": came(1, 32), "control": came(0)}
        facts["7b a track given its sample mid-load: its slot goes next (control: its old turn, last)"] = (
            notes["7b"]["live"][:1] == [0] and 3 in notes["7b"]["live"] and notes["7b"]["live"].index(3) < 3
            and sorted(notes["7b"]["live"]) == [0, 1, 2, 3] and notes["7b"]["smear"] == notes["7b"]["live"] and notes["7b"]["control"] == [0, 1, 2, 3])
    r9 = switch(os_load, 9)
    facts["7 a power cycle: 7's pool loads (its kit's sample first); 9's change kept"] = (
        case == 9 and notes["7"]["dsp"] == {0: "KICK", 1: "SNARE", 2: "HAT", 3: "LIBX ON"}
        and (not kit or order[0] == 3) and r9["pool"] == {0: "KICK", 1: "LIBY TW", 2: "HAT"} and r9["src"] == 9)
    notes["7"]["order"] = order
    notes["7"]["load9"] = r9

    if stop < 8:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 8}
    watch["where"] = "8"
    # 8. a corrupted list: the previous copy; both: the legacy pool ---------------------------------
    nm = scratch + 0x200
    m.write(nm, b"HATTWO\0\0")
    call("smp_rename", 2, nm)
    step(200)
    l9 = list_dir(9)
    newest = l9[4]
    s_new = PL_LISTS + PL_SPAN * (2 * 9 + newest)
    disk[s_new + 3] = bytes(b ^ 0xFF for b in disk.get(s_new + 3, bytes(512)))
    r_c1 = switch(os_load, 9)
    s_old = PL_LISTS + PL_SPAN * (2 * 9 + (1 - newest))
    disk[s_old + 3] = bytes(b ^ 0xFF for b in disk.get(s_old + 3, bytes(512)))
    case8 = power_cycle(9)
    r_c2 = switch(os_load, 9)
    notes["8"] = {"one": r_c1, "case": case8, "both": r_c2}
    facts["8 a corrupted list: its previous copy (HAT, not HATTWO); both copies: the legacy pool"] = (
        r_c1["pool"] == {0: "KICK", 1: "LIBY TW", 2: "HAT"} and r_c1["src"] == 9
        and r_c2["pool"] == {0: "KICK", 1: "SNARE", 2: "HAT"} and r_c2["src"] == 128)

    if stop < 9:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 9}
    watch["where"] = "9"
    # 9. frames changed behind our back: silent, never wrong ----------------------------------------
    # (v0.92: with the library's give-back off, as v0.38..v0.91; on, section 14 has the slot come back)
    put("smp_pl_reload", 0)
    sec = STORE_SECTOR + 1 + (x_ent[0] - base) // 512 + 1
    disk[sec] = bytes(b ^ 0x55 for b in disk.get(sec, bytes(512)))
    mis0 = long("smp_pl_mismatch")
    r_x = switch(os_load, 7, want_dir=None)
    # LIBX's frames on the +Drive no longer match: the DSP must not get its entry
    facts["9 frames changed behind our back: that slot silent (its entry emptied), the rest play"] = (
        long("smp_pl_mismatch") - mis0 == 1 and 3 not in dsp_pool() and dsp_pool() == {0: "KICK", 1: "SNARE", 2: "HAT"}
        and 3 not in pool_names(image_dir()))
    notes["9"] = {"switch": r_x, "mismatch": long("smp_pl_mismatch") - mis0, "dsp": dsp_pool()}
    disk[sec] = bytes(b ^ 0x55 for b in disk[sec])         # (put back for what follows)
    put("smp_pl_reload", 1)

    if stop < 10:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 10}
    watch["where"] = "10"
    # 10. the image changed behind our back (an older build added a sample) ------------------------
    d = bytearray(image_dir())
    struct.pack_into("<4I", d, 8 + 16 * 5, *entries(d)[0])  # slot 6 = KICK's frames, as v0.37 might
    d[SM.NAMES_OFFSET + SM.NAME_BYTES * 5:SM.NAMES_OFFSET + SM.NAME_BYTES * 6] = b"OLDBLD\0\0"
    for k in range(8):
        disk[STORE_SECTOR + 1 + k] = bytes(d[512 * k:512 * k + 512])
    h = struct.unpack(">5I", disk[STORE_SECTOR][:20])
    ck = csum(bytes(d))
    disk[STORE_SECTOR] = struct.pack(">5I", h[0], 2, h[2], ck, (~h[0] ^ h[2] ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
    case10 = power_cycle(7)
    l7 = list_dir(7)
    facts["10 the image changed behind our back: kept, and into the owner's list"] = (
        case10 == 6 and l7 is not None and pool_names(l7[0]).get(5) == "OLDBLD" and dsp_pool().get(5) == "OLDBLD")
    notes["10"] = {"case": case10, "list7": pool_names(l7[0]) if l7 else None}

    if stop < 11:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 11}
    watch["where"] = "11"
    # 11. power cuts: after each sector of a pool change, and of a switch ---------------------------
    def snapshot():
        return dict(disk)

    def replay(before, log, n):
        disk.clear()
        disk.update(before)
        done = 0
        for s, data in log:
            for k in range(len(data) // 512):
                if done >= n:
                    return
                disk[s + k] = data[512 * k:512 * k + 512]
                done += 1

    def sectors(log):
        return sum(len(d_) // 512 for _, d_ in log)

    def cut_points(log):
        """0, each write's end, and a sector inside each write of several (a torn write): every
        state a power cut can leave, up to which sectors of one write landed"""
        pts, at = {0}, 0
        for _, d_ in log:
            n_ = len(d_) // 512
            if n_ > 1:
                pts.add(at + 1)
                pts.add(at + n_ // 2)
            at += n_
            pts.add(at)
        return sorted(pts)

    cuts = []
    # (a) a rename in 7: the image's directory, its header, 7's list, the superblock
    before = snapshot()
    wlog.clear()
    m.write(nm, b"NEWNAME\0")
    call("smp_rename", 0, nm)
    step(300)
    log_a = list(wlog)
    after_a = snapshot()
    na = sectors(log_a)
    for n in cut_points(log_a):
        replay(before, log_a, n)
        c = power_cycle(7)
        l7 = list_dir(7)
        d = image_dir()
        nm0 = name_of(d, 0)
        ok = (l7 is not None and l7[0] == d and nm0 in ("KICK", "NEWNAME") and i32("smp_pl_owner") == 7
              and dsp_pool() == pool_names(d))
        cuts.append(("rename", n, c, nm0, ok))
    disk.clear()
    disk.update(after_a)
    power_cycle(7)
    # (b) a switch 7 -> 9: every cut, the OS keeping 9 (ACTIVE 9) or not (7). 9 first gets a
    # list of its own again (section 8 destroyed both of its copies): LIBY into its slot 2
    switch(os_load, 9)
    call("smp_discard", 1)
    step(100)
    call("smp_lib_load", 1)
    for _ in range(3000):
        step()
        if i32("smp_lstate") in (0, 4) and i32("smp_pl_state") == 0 and 1 in pool_names(image_dir()) \
                and pool_names(image_dir())[1] == "LIBY TW":
            break
    step(200)
    known[entries(image_dir())[1][0]] = liby
    want9 = pool_names(list_dir(9)[0]) if list_dir(9) else None
    switch(os_load, 7)
    before = snapshot()
    wlog.clear()
    switch(os_load, 9)
    log_b = list(wlog)
    after_b = snapshot()
    nb = sectors(log_b)
    want7 = pool_names(list_dir(7)[0])
    for n in cut_points(log_b):
        for act, want in ((9, want9), (7, want7)):
            replay(before, log_b, n)
            c = power_cycle(act)
            got = pool_names(image_dir())
            l7, l9 = list_dir(7), list_dir(9)
            ok = (got == want and i32("smp_pl_owner") == act and dsp_pool() == want
                  and l7 is not None and pool_names(l7[0]) == want7 and l9 is not None and pool_names(l9[0]) == want9)
            cuts.append(("switch", n, act, c, ok))
    disk.clear()
    disk.update(after_b)
    power_cycle(9)
    notes["11"] = {"want9": want9}
    facts[f"11 power cut after each of {na} sectors of a change and {nb} of a switch: a whole pool, the owner's, no list lost"] = (
        bool(cuts) and all(c_[-1] for c_ in cuts))
    notes["11"].update(bad=[c_ for c_ in cuts if not c_[-1]][:10], n=len(cuts))

    if stop < 12:
        return {"facts": facts, "notes": notes, "ok": False, "stopped": 12}
    watch["where"] = "12"
    # 12. where everything was written, and the image as v0.37 reads it ------------------------------
    written = sorted(disk)
    outside = [hex(s) for s in written if not (STORE_SECTOR <= s < STORE_SECTOR + 1 + SM.POOL_BYTES // 512
                                               or PL_SB <= s < PL_END or LIB <= s < LIB_DATA + 64
                                               or any(a <= s < b for a, b in BL_RANGES))]
    hdr = struct.unpack(">5I", disk[STORE_SECTOR][:20])
    d = image_dir()
    v037 = (hdr[0] == 0x444E3251 and hdr[4] == (~hdr[0] ^ hdr[2] ^ hdr[3]) & 0xFFFFFFFF
            and hdr[3] == csum(d) and struct.unpack_from("<I", d, 0)[0] == SM.POOL_MAGIC
            and SM.DATA_OFFSET <= hdr[2] <= SM.POOL_BYTES)
    frames_ok = True
    for k, e in enumerate(entries(d)):
        if e[0] >= base + SM.DATA_OFFSET and e[1]:
            data = known.get(e[0])
            got = on_disk(STORE_SECTOR + 1 + (e[0] - base) // 512, (2 * e[1] + 1023) // 512)
            off = (e[0] - base) % 512
            frames_ok = frames_ok and data is not None and got[off:off + len(data)] == data
    facts["12 every write inside the image or the lists' region; the image whole as v0.37 reads it"] = (
        not outside and v037 and frames_ok and not io.get("errors"))
    notes["12"] = {"outside": outside[:5], "io_errors": io.get("errors", [])[:3], "v037_header": v037, "frames": frames_ok,
                   "pl_sectors_written": long("smp_pl_writes"), "lists_written": long("smp_pl_lists_written"),
                   "switches": long("smp_pl_switches"), "events": long("smp_pl_events"),
                   "skipped": long("smp_pl_skipped"), "blank_packets": long("smp_blank_sent")}

    watch["where"] = "12b"
    # 12b. v0.40 review: a LOAD that ends with no switch (it failed) waits half a second for a NEW
    # that may follow, at either parity of the period it ended in (939cbc42: end_at = periods | 1
    # made the same pass's unsigned difference 0xffffffff on an even period, and the wait was
    # given up at once: smp_load() ran in the pass the LOAD ended). The UI pass (smp_boot, its
    # pool poll inside) run at set periods; the counters a LOAD's detours keep, moved as they do.
    def ended_load(parity):
        settle()
        b, e = long("smp_pj_begins"), long("smp_pj_ends")
        put("smp_pj_begins", b + 1)                     # the LOAD's begin detour: silence
        step()
        began = i32("smp_pl_state")
        step(300)                                       # the LOAD's +Drive work (a fifth of a second)
        if long("smp_periods") % 2 != parity:
            step()
        end_p = long("smp_periods")
        put("smp_pj_ends", e + 1)                       # ... its end, no slot change: it failed
        call("smp_boot")                                # the UI pass the end is seen in
        at_end = i32("smp_pl_state")
        waited = None
        for _ in range(3000):
            if i32("smp_pl_state") == 0:
                waited = long("smp_periods") - end_p
                break
            step()
        settle()
        return {"began": began, "at_end": at_end, "periods_until_reload": waited, "even": end_p % 2 == 0}
    grace = [ended_load(0), ended_load(1)]
    p0 = (long("smp_periods") + 64) & ~1
    # v0.40 review: the DSP's load (display only, link.c) stamped in the pass it is read
    put("smp_periods", p0 + 8000)
    put("smp_load_peak", 500)
    put("smp_load_seen", (p0 + 8000) | 1)
    call("smp_dsp_load")
    load_shown = struct.unpack(">i", struct.pack(">I", guest_call.returned["d0"] & 0xFFFFFFFF))[0]
    notes["12b"] = {"grace": grace, "dsp_load": load_shown}
    facts["12b a LOAD that ends with no switch waits half a second for a NEW, on an even period and an odd one"] = (
        all(g["began"] == 1 and g["at_end"] == 1 and g["periods_until_reload"] is not None
            and 750 <= g["periods_until_reload"] < 1000 for g in grace)
        and [g["even"] for g in grace] == [True, False])
    facts["12b the DSP's load stamped in the same pass reads as seen (link.c, signed)"] = load_shown == 50
    settle()

    # 13. v0.88 (the owner: "the 32 MB record space MUST clear with a new project"): another
    # project's take over the whole recordings' area holds none of this project's room. Planted in a
    # valid list that is not the owner's (its directory page in our RAM, as res_build reads it), then
    # put back. v0.38..v0.87 kept that room for the other project: the recorder said NO ROOM
    plr = SM.MIRROR + 0x140000
    from dnfw.waverider import dsp as _D   # noqa: PLC0415
    owner = i32("smp_pl_owner")
    other = next((q for q in range(128) if q != owner and m.read(plr + 0xD3000 + 16 * q, 1)[0]), None)
    room13 = None
    if other is not None:
        ent = plr + 0x1000 + 0x1000 * other + 8          # its slot 1's entry
        old = m.read(ent, 16)
        area = SM.REC_END - SM.REC_OFFSET
        m.write(ent, struct.pack("<III", _D.SMP_POOL_DDR + SM.REC_OFFSET, area // 2 - 512, 0x3F800000)
                + bytes([1, 0, 0, 0]))
        call("smp_pl_changed")
        rw = scratch + 0x200
        m.write(rw, bytes(4))
        call("smp_rec_place", 5, rw)
        room13 = struct.unpack(">I", m.read(rw, 4))[0]
        m.write(ent, old)
        call("smp_pl_changed")
        settle()
    notes["13"] = {"other_list": other, "owner": owner, "room": room13}
    facts["13 another project's take over the whole recordings' area holds none of this project's room"] = (
        other is not None and room13 is not None and room13 >= (SM.REC_END - SM.REC_OFFSET) // 2)

    # 14. v0.92 (POOL FULL in a new project, a tester's report 2026-12-07: every project's samples held
    # their room for good, deleted projects' too, so a new project's LOAD TO PROJECT found none).
    # (a) Another list's two library samples over both of the pool's free areas: no room without the
    # give-back; with it (a LOAD TO PROJECT's look), room inside them. The control: the same two with no
    # library identity (LIBID 0) hold theirs either way. (b) Project 7's library sample LIBX, its frames
    # taken since (garbled under it): it comes back from the library into the pool's own room and plays,
    # whole, its entry as before but for the address; SAMPLES COMING BACK said. Section 9 is the control
    # (the give-back off: silent, emptied)
    watch["where"] = "14"
    settle()
    plr14 = SM.MIRROR + 0x140000
    owner14 = i32("smp_pl_owner")
    other14 = next((q for q in range(128) if q != owner14 and m.read(plr14 + 0xD3000 + 16 * q, 1)[0]), None)
    room14 = {}
    if other14 is not None:
        ld = plr14 + 0x1000 + 0x1000 * other14
        lsum = plr14 + 0x82000 + 0x200 * other14
        was14 = (m.read(ld + 8 + 16 * 60, 64), m.read(ld + SM.LIBID_OFFSET + 4 * 60, 16), m.read(lsum + 4 * 60, 16))
        X = SM.REC_OFFSET - 0x10000                 # LIBX's copy here in the other list; all else of both areas held
        xa = base + X
        ents = [struct.pack("<IIII", base + SM.DATA_OFFSET, (X - SM.DATA_OFFSET) // 2, 0x3F800000, 1),
                struct.pack("<IIII", xa, 1500, 0x3F800000, XT),
                struct.pack("<IIII", base + X + 0x1000, (SM.REC_OFFSET - X - 0x1000) // 2, 0x3F800000, 1),
                struct.pack("<IIII", base + SM.REC_END, (SM.POOL_BYTES - SM.REC_END) // 2, 0x3F800000, 1)]
        m.write(ld + 8 + 16 * 60, b"".join(ents))
        real = (adler(libx) ^ ((xa * 0x9E3779B1) & 0xFFFFFFFF)) & 0xFFFFFFFF or 1

        def rebuild14():                            # (the reserved extents rebuilt: the owner moved and back)
            put("smp_pl_owner", 200)
            call("smp_pl_res_count")
            put("smp_pl_owner", owner14)
            call("smp_pl_res_count")

        def room14_now(soft):
            call("smp_pool_room", 0x800, soft)
            return guest_call.returned["d0"] & 0xFFFFFFFF
        # (P-A1: a LIBID the library has no copy for; P-A2: the list holds no sum for the slot)
        for tag, libid, sm in (("no_libid", 0, 1), ("libid_not_in_the_library", real ^ 0x5A5A, 1),
                               ("no_sum_in_its_list", real, 0), ("in_the_library", real, 1)):
            m.write(ld + SM.LIBID_OFFSET + 4 * 60, struct.pack("<IIII", 0, libid, 0, 0))
            m.write(lsum + 4 * 60, struct.pack("<IIII", 1, sm, 1, 1))
            rebuild14()
            u0 = long("smp_pl_soft_used")
            room14[tag] = (room14_now(0), room14_now(1), long("smp_pl_soft_used") - u0, long("smp_pl_res_soft"))
        m.write(ld + 8 + 16 * 60, was14[0])
        m.write(ld + SM.LIBID_OFFSET + 4 * 60, was14[1])
        m.write(lsum + 4 * 60, was14[2])
        rebuild14()
        settle()
    notes["14a"] = {"other": other14, "rooms": {k: [hex(x) for x in v] for k, v in room14.items()}}
    held = [room14.get(t) for t in ("no_libid", "libid_not_in_the_library", "no_sum_in_its_list")]
    got = room14.get("in_the_library")
    facts["14a v0.92: another project's sample gives its room when the pool has none only if the library holds its copy and its list its sum; the rest keep theirs"] = (
        all(h is not None and h[0] == 0 and h[1] == 0 and h[2] == 0 for h in held)
        and got is not None and got[0] == 0 and got[1] == SM.REC_OFFSET - 0x10000 and got[2] == 1)
    # (b) project 7 (its slot 3 is LIBX, its sum in 7's list), loaded with LIBX's frames wrong
    r14 = {"owner": owner14}
    # (section 9 emptied 7's LIBX, the give-back off: 7 takes it again, its sum into its list, then 9 is loaded)
    if i32("smp_pl_owner") != 7:
        switch(os_load, 7)
    d0 = long("smp_lp_done")
    call("smp_lib_load", 0)
    for _ in range(3000):
        step()
        if long("smp_lp_done") > d0 and i32("smp_lstate") in (0, 4) and i32("smp_pl_state") == 0:
            break
    step(300)
    l14 = list_dir(7)
    k14 = next((k for k, v in pool_names(l14[0]).items() if v.startswith("LIBX")), None) if l14 else None
    r14["reloaded_into"] = k14
    r14["sum_in_list"] = bool(l14 and k14 is not None and l14[1][k14])
    switch(os_load, 9)
    owner14 = i32("smp_pl_owner")
    if owner14 != 7 and k14 is not None and r14["sum_in_list"]:
        l14 = list_dir(7)
        if l14 is not None:
            e0 = entries(l14[0])[k14]
            sec14 = STORE_SECTOR + 1 + (e0[0] - base) // 512 + 1
            disk[sec14] = bytes(b ^ 0x55 for b in disk.get(sec14, bytes(512)))
            q0, b0, l0, t0, mis14 = (long("smp_bk_queued"), long("smp_bk_back"), long("smp_bk_lost"),
                                     long("smp_bk_told"), long("smp_pl_mismatch"))
            ag14 = long("smp_pl_again")
            # (the DSP's copy gone: LIBX read from the +Drive; until it is back and its directory saved, the
            # DSP watch's target: the entry reaches the DSP one idle pass before the +Drive's directory)
            r14["case"] = power_cycle(7, limit=16000, until=lambda: long("smp_bk_back") > b0
                                      and entries(image_dir())[k14][0] != e0[0])
            for i in range(8000):
                if long("smp_bk_back") > b0 or long("smp_bk_lost") > l0:
                    break
                step()
                call("smp_fb_load_poll")
            settle()
            disk[sec14] = bytes(b ^ 0x55 for b in disk[sec14])   # (put back: the old place is no one's now)
            e1 = entries(image_dir())[k14]
            got14 = on_disk(STORE_SECTOR + 1 + (e1[0] - base) // 512, (XB * 1500 + 1023) // 512)
            o14 = (e1[0] - base) % 512
            known[e1[0]] = libx
            r14.update(queued=long("smp_bk_queued") - q0, back=long("smp_bk_back") - b0,
                       lost=long("smp_bk_lost") - l0, why=hex(long("smp_bk_why")), told=long("smp_bk_told") - t0,
                       mismatch=long("smp_pl_mismatch") - mis14, again=long("smp_pl_again") - ag14, moved=e1[0] != e0[0], same_rest=e1[1:] == e0[1:],
                       whole=got14[o14:o14 + XB * 1500] == libx, plays=dsp_pool().get(k14, "").startswith("LIBX"),
                       named=pool_names(image_dir()).get(k14, ""), steps=i, at=[hex(e0[0]), hex(e1[0])])
    notes["14b"] = r14
    facts["14b v0.92: a loaded project's sample whose room another took comes back from the library, whole, and plays"] = (
        r14.get("queued") == 1 and r14.get("back") == 1 and r14.get("lost") == 0 and r14.get("mismatch") == 1
        and r14.get("again") == 1 and r14.get("moved") and r14.get("same_rest") and r14.get("whole")
        and r14.get("plays") and r14.get("told", 0) >= 1)
    settle()

    # 14c. v0.92: one bad read is not a bad slot (RIFT's v0.36 K-B6 second read). LIBX's frames read wrong once at
    # power-on, right the second time: read again, not marked, not queued, not moved, and it plays.
    # (14b above is the other half: wrong both times, so the second read fails too and it is queued.)
    r14c = {}
    switch(os_load, 9)
    l14c = list_dir(7)
    k14c = next((k for k, v in pool_names(l14c[0]).items() if v.startswith("LIBX")), None) if l14c else None
    if i32("smp_pl_owner") != 7 and k14c is not None:
        e0c = entries(l14c[0])[k14c]
        sec14c = STORE_SECTOR + 1 + (e0c[0] - base) // 512 + 1
        io["flaky"] = {sec14c: 1}
        q0, mis0, ag0 = long("smp_bk_queued"), long("smp_pl_mismatch"), long("smp_pl_again")
        r14c["case"] = power_cycle(7, limit=16000)
        settle()
        left = io.pop("flaky", {}).get(sec14c)
        e1c = entries(image_dir())[k14c]
        r14c.update(read_wrong=left == 0, again=long("smp_pl_again") - ag0, mismatch=long("smp_pl_mismatch") - mis0,
                    queued=long("smp_bk_queued") - q0, moved=e1c[0] != e0c[0],
                    plays=dsp_pool().get(k14c, "").startswith("LIBX"))
    notes["14c"] = r14c
    facts["14c v0.92: one bad read of a slot is read again: not marked, not moved, and it plays"] = (
        r14c.get("read_wrong") is True and r14c.get("again") == 1 and r14c.get("mismatch") == 0
        and r14c.get("queued") == 0 and r14c.get("moved") is False and r14c.get("plays") is True)
    settle()

    # 15. v1.23 (audit F101): a switch forgets the old pool's failed takes (link.c smp_uns_slot); control: no switch, kept
    if "smp_uns_slot" in syms:
        put("smp_uns_slot", 5)
        step(20)
        kept = long("smp_uns_slot") == 5
        switch(os_load, 9 if i32("smp_pl_owner") != 9 else 7)
        facts["15 v1.23: a LOAD forgets the old project's failed takes (control: kept until then)"] = (
            kept and i32("smp_uns_slot") == -1)
        settle()

    # 16. v1.24 (the sibling firmware's note of 2027-01-01): a take never saved is left out of the image's page; the superblock's sum
    #     is that page's, so the next power-on does not take the image for newer than its list (case 6), and the list keeps no
    #     sum for the slot left out. Control: a build before it, where both fail
    if "uns_e" in syms:
        switch(os_load, 7)
        settle()
        names16 = pool_names(image_dir())
        k16, o16 = sorted(names16)[1], sorted(names16)[0]
        put("smp_uns_slot", k16)
        m.write(syms["uns_e"], struct.pack(">4I", *entries(image_dir())[k16]))
        m.write(nm, b"ONEMORE\0")
        call("smp_rename", o16, nm)
        step(400)
        page16 = on_disk(STORE_SECTOR + 1, 8)
        l16, sb16 = list_dir(7), sb_read()
        put("smp_uns_slot", -1)                 # (as the chunk loads it)
        case16 = power_cycle(7)
        after16 = pool_names(image_dir())
        notes["16"] = {"slot": k16, "case": case16, "list_sum": l16[1][k16], "sb_sum": sb16[7], "page_sum": csum(page16), "names": after16}
        facts["16 v1.24: a take never saved: not in the page nor the list, no sum kept, the next power-on finds them in step"] = (
            k16 not in pool_names(page16) and k16 not in pool_names(l16[0]) and l16[1][k16] == 0
            and sb16[7] == csum(page16) and case16 == 9 and after16.get(o16) == "ONEMORE" and k16 not in after16)

    # 17. v1.24 (the sibling firmware's P1): the +Drive refuses reads while a pool loads at power-on: the same read again, eight times at
    #     most, and the pool whole. Control: it refuses for good: nine tries, and the load stops
    if "smp_rd_refused" in syms:
        pools17 = sorted(pool_names(image_dir()))

        def refused(n):
            ent = dsp_entry(pools17[-1])
            at_ = STORE_SECTOR + 1 + (ent[0] - base) // 512 + 1      # inside its frames
            was = i32("smp_rd_refused")
            io["refuse_times"] = {at_: n}
            power_cycle(7)
            out = {"slots": sorted(dsp_pool()), "refused": i32("smp_rd_refused") - was, "state": i32("smp_lstate")}
            io.pop("refuse_times")
            return out
        few, never = refused(3), None
        never = refused(1000)
        power_cycle(7)
        notes["17"] = {"pool": pools17, "3 refused": few, "for good": never, "after": sorted(dsp_pool())}
        facts["17 v1.24: the +Drive refuses three reads mid-load: read again, the pool whole (control: refused for good, nine tries, the load stops)"] = (
            few == {"slots": pools17, "refused": 3, "state": 4} and never["refused"] == 9 and never["state"] == 0
            and len(never["slots"]) < len(pools17) and notes["17"]["after"] == pools17)

    # 18. v1.24 (the sibling firmware's lost take): two takes named and the project changed at once: both copies are in RECORDED, whole,
    #     before the switch (six seconds at most). Control: a build before it, where neither is
    watch["where"] = "18"
    call("smp_pl_dirp")
    dirp = guest_call.returned["d0"] & 0xFFFFFFFF
    takes = {}
    for q_, (k_, n_) in enumerate(((96, 40000), (97, 9000))):
        at_ = SM.REC_OFFSET + 0x60000 + 0x20000 * q_
        fr_ = bytes(rng.randrange(256) for _ in range(2 * n_))
        pd_ = fr_ + bytes((-len(fr_)) % 512)
        for j_ in range(len(pd_) // 512):
            disk[STORE_SECTOR + 1 + at_ // 512 + j_] = pd_[512 * j_:512 * j_ + 512]
        m.write(dirp + 8 + 16 * k_, struct.pack("<III", base + at_, n_, 0x3F800000) + bytes([1, 0, 0, 0]))
        m.write(dirp + SM.LIBID_OFFSET + 4 * k_, bytes(4))
        known[base + at_] = fr_
        m.write(nm, f"ROAD {q_}".encode().ljust(36, b"\0"))
        takes[f"ROAD {q_}"] = fr_
        call("smp_rec_store_named", k_, nm)
    done18, fails18 = long("smp_rs_done"), long("smp_rs_fails")
    other18 = 5 if i32("smp_pl_owner") != 5 else 6
    r18 = switch(os_load, other18)
    lib18 = {}
    for j_ in range(2048):
        e_ = on_disk(LIB + 1 + j_ // 8, 1)[64 * (j_ % 8):64 * (j_ % 8) + 64]
        n18 = e_[24:60].split(b"\0")[0].decode("latin-1")
        if n18 in takes:
            st_, fn_ = struct.unpack_from("<II", e_, 0)
            lib18[n18] = 2 * fn_ == len(takes[n18]) and on_disk(st_, (2 * fn_ + 511) // 512)[:2 * fn_] == takes[n18]
    notes["18"] = {"done": long("smp_rs_done") - done18, "fails": long("smp_rs_fails") - fails18, "in_recorded_whole": lib18, "owner": r18["owner"]}
    facts["18 v1.24: two takes named and the project changed at once: both are in RECORDED, whole, and nothing says they failed"] = (
        notes["18"]["done"] == 2 and notes["18"]["fails"] == 0 and lib18 == {n_: True for n_ in takes} and r18["owner"] == other18)
    settle()

    facts["the DSP never held another project's sample, nor one half sent"] = not watch["bad"] and watch["checked"] > 0
    notes["dsp_watch"] = {"checked": watch["checked"], "bad": watch["bad"], "edit_lag": watch.get("edit_lag", 0)}
    io.pop("log", None)
    return {"facts": facts, "notes": notes, "ok": all(facts.values())}
