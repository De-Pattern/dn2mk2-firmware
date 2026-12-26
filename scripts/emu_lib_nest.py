"""v0.40: the +Drive library's folders inside folders over the sample link, on the ColdFire
emulator (scripts/emu_waverider_menu.py's link16 `nest` scenario; the gate's `link16` step).

csrc/sampler/lib.c keeps a folder's parent in its 32-byte record's last byte (0 before v0.40,
so every older library is all top-level folders), link 17's name is a path ("A/B/C"), 30 makes
a folder inside one, 31 reads the tree. Checked here, against a Python +Drive that logs every
write:

- an old (v0.39) library, its import's flat "TRANCE STARTER PACK/KICKS" folders included, reads
  as it did: every folder at the top, every sample where it was, nothing written by reading;
- link 17's path makes each level once (again: the same folder, nothing written); 30 inside a
  folder; look-alike names at different levels are different folders, and a top-level name
  finds the top-level folder; past six levels nothing deeper is made (17: the sixth level is
  the answer; 30: the parent, flagged); a sample sent into the third level is listed there;
- DROP refuses a folder with a folder inside it; each folder change writes one sector, the
  record's; the tree read back from the +Drive as at power-on is the same;
- a power cut after every sector written (making the tree, then a DELETE of the pack's folder
  with all inside it, through the browser's own smp_fb_delete) leaves a library that reads as a
  tree: every folder's parent named, no loop, six deep at most, the old library's samples in
  their folders, every sample listed in a folder that is there;
- a v0.39 reading the result sees each folder by its own name (the tag never in a name);
- at every one of those points the firmware's tree is dnfw.sampler.libtree's of the records;
- v0.79 (link 8): MOVE FOLDER moves a folder with all inside it (one sector), refuses a move into
  itself or a folder inside it, INCOMING/RECORDED, past six levels, onto a name already there and a
  31-letter name going inside; MOVE puts a sample into a folder; the tree reads back the same.
"""

from __future__ import annotations

import os
import struct

from dnfw.sampler import libtree

LIB = 0x700000
LIB_INDEX = LIB + 1
LIB_FOLD = LIB + 1 + 256
LIB_DATA = LIB_FOLD + 4
DEPTH = 6
# v0.43: folders 64..127 (csrc/sampler/lib.c LIB_HI_AT): a header, then four sectors of records,
# which count only when the header checks (as the firmware's hi_read takes them)
LIB_HI_AT = 0x6FF800
LIB_HI_MAGIC = 0x444E3246
# v1.20: folders 128..249 (LIB_H2_AT), right after them: a header, then eight sectors
LIB_H2_AT = 0x6FF805
LIB_H2_MAGIC = 0x444E3247


def folder_table(state):
    """-> the 250 folder records as the firmware reads them at power-on from `state`."""
    lo = b"".join(state.get(LIB_FOLD + k, bytes(512)) for k in range(4))
    h = state.get(LIB_HI_AT, bytes(512))
    w = struct.unpack(">4I", h[:16])
    ok = (w[0] == LIB_HI_MAGIC and w[1] == 1 and w[2] == 128
          and w[3] == (~w[0] ^ w[1] ^ w[2] ^ 0x3CC35AA5) & 0xFFFFFFFF)
    hi = b"".join(state.get(LIB_HI_AT + 1 + k, bytes(512)) for k in range(4)) if ok else bytes(2048)
    h = state.get(LIB_H2_AT, bytes(512))
    w = struct.unpack(">4I", h[:16])
    ok = (w[0] == LIB_H2_MAGIC and w[1] == 1 and w[2] == libtree.FOLDERS
          and w[3] == (~w[0] ^ w[1] ^ w[2] ^ 0x5CC53AA3) & 0xFFFFFFFF)
    h2 = b"".join(state.get(LIB_H2_AT + 1 + k, bytes(512)) for k in range(8)) if ok else bytes(4096)
    return lo + hi + h2[:32 * (libtree.FOLDERS - 128)]


def adler(b, s=1):
    a_, b_ = s & 0xFFFF, s >> 16
    for x in b:
        a_ = (a_ + x) % 65521
        b_ = (b_ + a_) % 65521
    return b_ << 16 | a_


def entry(start, frames, folder, name, frames_sum):
    e = bytearray(64)
    struct.pack_into("<III", e, 0, start, frames, 0x3F800000)
    e[12], e[13] = 1, folder
    struct.pack_into("<I", e, 16, frames_sum)
    struct.pack_into("<I", e, 20, (frames * 2 + 511) // 512)
    e[24:24 + len(name)] = name.encode()
    struct.pack_into("<I", e, 60, adler(bytes(e[:60])) ^ 0x4C494245)
    return bytes(e)


def old_library(disk):
    """a library as v0.31..v0.39 wrote it, v0.39's import's flat path folders in it"""
    sb = struct.pack(">4I", 0x444E324C, 1, 2048, (~0x444E324C ^ 1 ^ 2048 ^ 0x5AA5C33C) & 0xFFFFFFFF)
    disk[LIB] = sb.ljust(512, b"\0")
    folders = ["INCOMING", "RECORDED", "TRANCE STARTER PACK/KICKS", "TRANCE STARTER PACK/LEADS", "DRUMS"]
    ft = bytearray(4 * 512)
    for f, nm in enumerate(folders):
        ft[32 * f:32 * f + len(nm)] = nm.encode()
    for k in range(4):
        disk[LIB_FOLD + k] = bytes(ft[512 * k:512 * k + 512])
    idx = bytearray(256 * 512)
    samples = [("OLD KICK", 2, 700), ("OLD LEAD", 3, 900), ("SNARE", 4, 500)]
    at = LIB_DATA
    for k, (nm, f, fr) in enumerate(samples):
        data = bytes((k * 31 + j * 7) & 0xFF for j in range(2 * fr))
        for s in range((len(data) + 511) // 512):
            disk[at + s] = data[512 * s:512 * s + 512].ljust(512, b"\0")
        idx[64 * k:64 * k + 64] = entry(at, fr, f, nm, adler(data))
        at += (len(data) + 511) // 512
    for k in range(256):
        if any(idx[512 * k:512 * k + 512]):
            disk[LIB_INDEX + k] = bytes(idx[512 * k:512 * k + 512])
    return folders, samples


def run(cx):
    m, call, long, period = cx["machine"], cx["call"], cx["long"], cx["period"]
    disk, io, syms, uc, K = cx["disk"], cx["io"], cx["syms"], cx["uc"], cx["K"]
    pack7, unpack7, hook_code = cx["pack7"], cx["unpack7"], cx["UC_HOOK_CODE"]
    buf = cx["scratch"]
    facts, notes = {}, {}
    replies = []

    def at_sender(uc_, address, size, user):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        b, n, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
        replies.append(bytes(uc.mem_read(b, n)))
    hs = uc.hook_add(hook_code, at_sender, begin=cx["sender"], end=cx["sender"])

    def sx(cmd, payload=b""):
        msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
        m.write(buf, msg)
        replies.clear()
        call("smp_rx", buf, len(msg), 2)
        if not replies:
            return None, b""
        r = unpack7(replies[-1][6:-1])
        return r[3], bytes(r[4:])

    def boot():
        """as at power-on: the library read again from the +Drive"""
        m.write(syms["smp_lib_state"], bytes(4))
        st, info = sx(16)
        okb = st == 0 and info and struct.unpack_from("<I", info)[0] == 2
        return okb

    def tree():
        # v0.43: TREE a page of 64 at a time (rq[3] the first folder)
        par, dep = [], None
        for f0 in range(0, libtree.FOLDERS, 64):
            st, r = sx(31, bytes([f0]))
            if st or len(r) < 65:
                return None, None
            par, dep = par + list(r[1:65]), r[0]
        return dep, par[:libtree.FOLDERS]

    def names(n=libtree.FOLDERS):
        out = []
        for f0 in range(0, n, 4):
            _, p = sx(23, bytes([f0]))
            out += [p[24 * j:24 * j + 24].split(b"\0")[0].decode("ascii", "replace") for j in range(4)]
        return out[:n]

    def listing(upto=16):
        rows = []
        for k0 in range(0, upto, 4):
            _, p = sx(21, struct.pack("<H", k0))
            for j in range(4):
                o = 4 + 31 * j
                k, fr, fo = struct.unpack_from("<HIB", p, o)
                if fo != 0xFF:
                    rows.append((k, p[o + 7:o + 31].split(b"\0")[0].decode(), fo, fr))
        return rows

    def folder_in(parent, name):
        st, r = sx(30, bytes([0xFF if parent is None else parent]) + name.encode())
        return (r[0], r[1]) if st == 0 and len(r) >= 2 else (None, None)

    def path_of(f, par, nm):
        p, seen = [], 0
        while f is not None and f != 0xFF and seen < 10:
            p.append(nm[f])
            f, seen = par[f], seen + 1
        return "/".join(reversed(p))

    def sound(par, nm):
        """the tree reads as a tree: parents named, no loop, six deep at most"""
        for f in range(len(par)):
            if par[f] == 0xFF:
                continue
            if par[f] >= len(par) or not nm[par[f]] or not nm[f]:
                return False
            g, d = f, 1
            while par[g] != 0xFF and d <= DEPTH:
                g, d = par[g], d + 1
            if par[g] != 0xFF or d > DEPTH:
                return False
        return True

    def send(name, folder, data):
        frames = len(data) // 2
        st, r = sx(18, struct.pack("<IBBI", frames, 1, folder, 0x3F800000) + name.encode())
        if st != 0:
            return None
        k, _at = struct.unpack_from("<II", r)
        for o in range(0, len(data), 300):
            st, _ = sx(19, struct.pack("<I", o) + data[o:o + 300])
            if st != 0:
                return None
        st, _ = sx(20, struct.pack("<I", adler(data)))
        return k if st == 0 else None

    if os.environ.get("DNFW_NEST_OPEN"):         # v1.20: another build's library opened by this one, used, and kept for the next
        import pickle
        b4 = pickle.load(open(os.environ["DNFW_NEST_OPEN"], "rb"))
        disk.clear()
        disk.update(b4["disk"])
        io["log"] = []
        ok_b = boot()
        nm = names(128)
        st, info = sx(16)
        have = struct.unpack_from("<I", info, 20)[0] if st == 0 and len(info) >= 24 else None
        nm = names(have or 128)
        got = {r[0]: r for r in listing(64)}
        k0 = b4["k"]
        e0 = disk[LIB_INDEX + k0 // 8][64 * (k0 % 8):64 * (k0 % 8) + 64]
        at0, secs = struct.unpack_from("<I", e0)[0], struct.unpack_from("<I", e0, 20)[0]
        data0 = b"".join(disk[at0 + j] for j in range(secs))
        facts["opens, nothing written by reading it"] = ok_b and not io["log"]
        facts["its folders by their names"] = nm == b4["names"][:have] and all(nm)
        want = 0 if have == 128 else 200
        facts[f"every sample there; the one of folder 200 in {'INCOMING' if have == 128 else 'folder 200'}"] = (
            k0 in got and got[k0][2] == want and {k: r[2] for k, r in got.items() if k != k0} == {r[0]: r[2] for r in b4["rows"] if r[0] != k0})
        full_f = folder_in(None, "ONE MORE")[0]
        sent = [send(f"HERE {have} {j:02d}", (0, 1, 5, 100)[j % 4], bytes((j + q) & 0xFF for q in range(3000))) for j in range(30)]
        mv_, _ = sx(32, struct.pack("<HB", sent[0] or 0, 7))
        dl_, _ = sx(22, struct.pack("<H", sent[1] or 0))
        spans = []
        for j in range(256):
            for q in range(8):
                e_ = disk.get(LIB_INDEX + j, bytes(512))[64 * q:64 * q + 64]
                if struct.unpack_from("<I", e_)[0]:
                    spans.append((struct.unpack_from("<I", e_)[0], struct.unpack_from("<I", e_)[0] + struct.unpack_from("<I", e_, 20)[0]))
        spans.sort()
        facts["thirty more sent, one moved, one deleted; no folder made past the limit"] = None not in sent and k0 not in sent and mv_ == dl_ == 0 and full_f is None
        facts["no sample lies over another"] = all(x[1] <= y[0] for x, y in zip(spans, spans[1:]))
        facts["the sample of folder 200: its entry and its frames untouched"] = (
            disk[LIB_INDEX + k0 // 8][64 * (k0 % 8):64 * (k0 % 8) + 64] == e0 and b"".join(disk[at0 + j] for j in range(secs)) == data0)
        facts["folders 128..249's block untouched"] = all(disk.get(LIB_H2_AT + j) == b4["disk"].get(LIB_H2_AT + j) for j in range(9))
        if os.environ.get("DNFW_NEST_SAVE"):
            pickle.dump({**b4, "disk": dict(disk), "rows": listing(64)}, open(os.environ["DNFW_NEST_SAVE"], "wb"))
        uc.hook_del(hs)
        return {"ok": all(facts.values()), "facts": facts, "notes": {"folders": have, "sent": sent[:3]}}
    disk.clear()
    io.pop("errors", None)
    old_f, old_s = old_library(disk)
    disk0 = dict(disk)
    wlog = []
    io["log"] = wlog
    # -- 1. an old library reads as it did ----------------------------------------------------
    ok_boot = boot()
    dep, par = tree()
    nm = names()
    rows = listing()
    facts["an old (v0.39) library: every folder at the top, named as it was"] = (
        ok_boot and dep == DEPTH and par is not None and all(p == 0xFF for p in par)
        and nm[:5] == [n[:24] for n in old_f])
    facts["its samples where they were"] = sorted((n, f) for _, n, f, _ in rows) == sorted((n, f) for n, f, _ in old_s)
    facts["nothing written by reading it"] = not wlog and disk == disk0
    # -- 2. a path through link 17, folders inside folders through 30 -------------------------
    T = "TRANCE STARTER PACK"
    n0 = len(wlog)
    st, r = sx(17, f"{T}/KICKS".encode())
    kicks = r[0] if st == 0 and r else None
    w17 = wlog[n0:]
    dep, par = tree()
    nm = names()
    tsp = par[kicks] if kicks is not None else None
    facts["17 'TRANCE STARTER PACK/KICKS': KICKS inside a new top-level TRANCE STARTER PACK"] = (
        kicks is not None and tsp not in (None, 0xFF) and nm[kicks] == "KICKS" and nm[tsp] == T
        and par[tsp] == 0xFF and kicks not in (2, 3) and tsp not in (2, 3))
    facts["the old flat folders untouched, still at the top"] = nm[2:4] == [n[:24] for n in old_f[2:4]] and par[2] == par[3] == 0xFF
    facts["each level one sector written, its record's"] = (
        len(w17) == 2 and all(s == LIB_FOLD + f // 16 and len(d) == 512 for (s, d), f in zip(w17, (tsp, kicks))))
    n0 = len(wlog)
    st, r = sx(17, f"{T} / KICKS".encode())
    facts["the same path again: the same folder, nothing written"] = st == 0 and r[:1] == bytes([kicks]) and len(wlog) == n0
    leads, fl1 = folder_in(tsp, "LEADS")
    leads2, fl2 = folder_in(tsp, "LEADS")
    f808, _ = folder_in(kicks, "808")
    look, _ = folder_in(f808, T)
    st, r = sx(17, T.encode())
    top_t = r[0] if st == 0 and r else None
    st, r = sx(17, b"KICKS")
    top_k = r[0] if st == 0 and r else None
    dep, par = tree()
    nm = names()
    facts["30 inside a folder: made (flag 1), then found (flag 0)"] = (
        leads is not None and leads == leads2 and fl1 == 1 and fl2 == 0 and par[leads] == tsp)
    facts["look-alikes at other levels are other folders; a top-level name finds the top-level one"] = (
        None not in (f808, look, top_t, top_k) and par[f808] == kicks and par[look] == f808 and nm[look] == T
        and look != tsp and top_t == tsp and top_k not in (kicks, leads, f808, look) and par[top_k] == 0xFF)
    # depth: 808 is level 3, its look-alike 4; 5 and 6 made, 7 is not (30: the parent, flag 2)
    d5, _ = folder_in(look, "D5")
    d6, _ = folder_in(d5, "D6")
    d7, fl7 = folder_in(d6, "D7")
    nmade = len(wlog)
    st, r = sx(17, b"A/B/C/D/E/F/G/H")
    deep = r[0] if st == 0 and r else None
    dep, par = tree()
    nm = names()
    facts["six levels deep at most: 30 past it gives the parent back (flag 2)"] = (
        None not in (d5, d6) and par[d6] == d5 and d7 == d6 and fl7 == 2 and "D7" not in nm)
    facts["17 past six levels: the sixth is the answer, nothing deeper made"] = (
        deep is not None and nm[deep] == "F" and path_of(deep, par, nm) == "A/B/C/D/E/F"
        and "G" not in nm and "H" not in nm and len(wlog) - nmade == 6)
    facts["the tree as read is sound"] = sound(par, nm)
    # a sample into the third level
    data = bytes((j * 13 + 5) & 0xFF for j in range(1600))
    k808 = send("808 A", f808, data)
    rows = listing()
    facts["a sample sent into the third level is listed there"] = (
        k808 is not None and any(k == k808 and n == "808 A" and f == f808 for k, n, f, _ in rows))
    # DROP: refused with a folder inside; an empty leaf goes
    st_t, _ = sx(26, bytes([tsp]))
    st_l, _ = sx(26, bytes([leads]))
    dep, par = tree()
    nm = names()
    facts["DROP refuses a folder with a folder inside it; an empty leaf goes"] = (
        st_t != 0 and nm[tsp] == T and st_l == 0 and nm[leads] == "")
    # read back as at power-on
    before = (par, nm, sorted(listing()))
    facts["read back from the +Drive as at power-on: the same tree, names, samples"] = (
        boot() and (tree()[1], names(), sorted(listing())) == before)
    made_log = list(wlog)
    final = dict(disk)
    # -- 3. a power cut after every sector written ------------------------------------------
    def cut_ok(state, want_samples):
        disk.clear()
        disk.update(state)
        if not boot():
            return False, "no boot"
        d_, p_ = tree()
        n_ = names()
        rs = listing()
        if p_ is None or not sound(p_, n_):
            return False, "tree"
        ft = folder_table(state)                       # v0.43: and folders 64..127
        if [-1 if x == 0xFF else x for x in p_] != libtree.tree(ft):
            return False, "not the model's tree (dnfw.sampler.libtree)"
        if not all(any(n == sn and f == sf for _, n, f, _ in rs) and p_[sf] == 0xFF and n_[sf]
                   for sn, sf, _ in old_s):
            return False, "old samples"
        if not all(n_[f] or f in (0, 1) for _, _, f, _ in rs):
            return False, "a sample in a folder not there"
        if not want_samples(rs):
            return False, "samples"
        return True, ""
    bad = []
    state = dict(disk0)
    for i in range(len(made_log) + 1):
        if i:
            s, d = made_log[i - 1]
            for j in range(len(d) // 512):
                state[s + j] = d[512 * j:512 * j + 512]
        good, why = cut_ok(state, lambda rs: len(rs) in (3, 4))
        if not good:
            bad.append((i, why))
    facts[f"a power cut after each of the {len(made_log)} sectors making it: a sound tree, nothing lost"] = not bad
    notes["cuts_making"] = bad[:5]
    # -- 4. DELETE on the pack's folder (the browser's own: smp_fb_delete), cut after each ----
    disk.clear()
    disk.update(final)
    boot()
    n0 = len(wlog)
    m.write(syms["smp_fb_store"], struct.pack(">i", 1))
    m.write(syms["smp_fb_folder"], struct.pack(">i", -1))
    call("smp_fb_delete", 0xFFFFFFFF, tsp)
    m.write(syms["smp_fb_store"], struct.pack(">i", -1))
    del_log = wlog[n0:]
    after = dict(disk)
    dep, par = tree()
    nm = names()
    rows = listing()
    under = [f for f in (tsp, kicks, f808, look, d5, d6)]
    facts["DELETE on the pack: it and every folder inside gone, its sample too"] = (
        all(nm[f] == "" for f in under) and not any(n == "808 A" for _, n, _, _ in rows))
    facts["the rest untouched: the old flat folders, A/../F, their samples"] = (
        nm[2:5] == [n[:24] for n in old_f[2:5]] and nm[deep] == "F"
        and sorted((n, f) for _, n, f, _ in rows) == sorted((n, f) for n, f, _ in old_s))
    facts["samples first, then folders deepest first (each one sector)"] = (
        bool(del_log) and all(s < LIB_FOLD for s, _ in del_log[:1])
        and all(s >= LIB_FOLD for s, _ in del_log[1:]) and len(del_log) == 1 + 6)
    bad = []
    state = dict(final)
    for i in range(len(del_log) + 1):
        if i:
            s, d = del_log[i - 1]
            for j in range(len(d) // 512):
                state[s + j] = d[512 * j:512 * j + 512]
        good, why = cut_ok(state, lambda rs: len(rs) in (3, 4))
        if not good:
            bad.append((i, why))
    facts[f"a power cut after each of the DELETE's {len(del_log)} sectors: a sound tree, nothing else lost"] = not bad
    notes["cuts_delete"] = bad[:5]
    # -- 5. what a v0.39 reads of it: each folder by its own name --------------------------
    disk.clear()
    disk.update(final)
    ft = b"".join(disk.get(LIB_FOLD + k, bytes(512)) for k in range(4))
    old_names = [ft[32 * f:32 * f + 32].split(b"\0")[0].decode("ascii", "replace") for f in range(64)]
    boot()
    dep, par = tree()
    nm = names()
    facts["a v0.39 reading it sees each folder by its own name (the tag never in a name)"] = (
        all(old_names[f][:24] == nm[f] for f in range(64)) and old_names[kicks] == "KICKS" and old_names[look] == T)
    # -- 6. v0.43 (Wolljamin: "command 30: refused", the 64 folders full), v1.20 (a user at 128): 250 folders, 64..127
    # in their own sectors below the library (a header, then four sectors), written only once
    # a folder past 63 is made; their parents kept; the 129th refused; all read back at boot
    disk.clear()
    disk.update(final)
    boot()
    st, info = sx(16)
    facts["v1.20: INFO says 250 folders"] = st == 0 and len(info) >= 24 and struct.unpack_from("<I", info, 20)[0] == 250
    HI, H2 = LIB_HI_AT, LIB_H2_AT
    io["log"] = []
    made, disk128, log128 = [], None, 0
    for k in range(260):
        if len(made) and max(made) == 127 and disk128 is None:
            disk128, log128 = dict(disk), len(io["log"])      # a library as v0.43..v1.19 leaves it, full
        f, fl = folder_in(None, f"TOP{k:03d}")
        if f is None:
            break
        made.append(f)
    log = io["log"]
    facts["v1.20: folders made up to 250, the next refused"] = max(made) == 249 and len(set(made)) == len(made) and k < 259
    facts["v0.43: folders past 63 written to their own sectors; v1.20: 128.. to theirs, once one is made, and nowhere else"] = (
        any(HI <= s_ < H2 for s_, _d in log) and not any(H2 <= s_ < LIB for s_, _d in log[:log128])
        and any(H2 <= s_ < H2 + 9 for s_, _d in log[log128:]) and all(HI <= s_ < H2 + 9 or s_ >= LIB for s_, _d in log))
    # the first folder past 127: a power cut after each sector leaves 128 folders, or the new one too
    first = [w_ for w_ in log[log128:]][:2]
    cuts = []
    for n_ in range(len(first) + 1):
        disk.clear()
        disk.update(disk128)
        for s_, d_ in first[:n_]:
            for q in range(len(d_) // 512):
                disk[s_ + q] = d_[512 * q:512 * q + 512]
        boot()
        cuts.append(sum(1 for x in names() if x))
    facts["v1.20: a power cut in making the first folder past 127: 128 folders, then 129, the others as they were"] = cuts == [128, 128, 129]
    disk.clear()
    disk.update(disk128)
    io["log"] = []
    boot()
    n128 = names()
    facts["v1.20: a full library of 128 folders opens as it was, nothing written"] = (
        sum(1 for x in n128 if x) == 128 and not any(n128[128:]) and not io["log"] and dict(disk) == disk128)
    # all of them again, and folders inside one past 63 and one past 127
    for k in range(260):
        if folder_in(None, f"TOP{k:03d}")[0] is None:
            break
    drops = (made[-1], made[-2], made[-3])
    for f in drops:
        sx(26, bytes([f]))
    inner, _fl = folder_in(100, "IN100")
    deeper, _fl = folder_in(inner, "DEEPER") if inner is not None else (None, None)
    in200, _fl = folder_in(200, "IN200")
    want_names = names()
    boot()                                       # as at power-on: everything read again
    nm250 = names()
    _d, pars = tree()
    facts["v1.20: after a reboot every folder's name the same, 250 of them"] = nm250 == want_names and all(nm250)
    facts["v0.43: parents past 63 kept (IN100 inside 100, DEEPER inside it); v1.20: past 127 (IN200 inside 200)"] = (
        None not in (inner, deeper, in200) and pars[inner] == 100 and pars[deeper] == inner and pars[in200] == 200)
    # a sample in a folder past 127: +13 0 and the folder in +14, so an older build has it in INCOMING, in use
    ent = lambda k_: disk[LIB_INDEX + k_ // 8][64 * (k_ % 8):64 * (k_ % 8) + 64]      # noqa: E731
    old_used = lambda e: struct.unpack_from("<I", e)[0] >= LIB_DATA and e[13] < 128 and struct.unpack_from("<I", e, 60)[0] == adler(  # noqa: E731
        bytes(e[:60])) ^ 0x4C494245
    before = {r[1]: r[2] for r in listing()}
    ks = send("IN TWO HUNDRED", 200, bytes(700))
    row = lambda: {r[1]: r[2] for r in listing()}.get("IN TWO HUNDRED")      # noqa: E731
    e = ent(ks) if ks is not None else bytes(64)
    a1 = row()
    st_d, _ = sx(26, bytes([200]))
    boot()
    a2 = row()
    facts["v1.20: a sample sent into folder 200 is listed there, before and after a reboot; the folder can't be dropped"] = (
        a1 == 200 and a2 == 200 and st_d == 1)
    facts["v1.20: an older build's rule reads that entry as in use, in INCOMING"] = e[13] == 0 and e[14] == 200 and old_used(e)
    moved = []
    for f in (5, 201, 0, 200):
        st_m, _ = sx(32, struct.pack("<HB", ks or 0, f))
        moved.append((st_m, row(), ent(ks or 0)[13], ent(ks or 0)[14]))
    facts["v1.20: MOVE to 5, 201, INCOMING and 200: listed there, one place in the entry at a time"] = moved == [
        (0, 5, 5, 0), (0, 201, 0, 201), (0, 0, 0, 0), (0, 200, 0, 200)]
    facts["v1.20: the samples there before, in their folders"] = all({r[1]: r[2] for r in listing()}.get(n) == f for n, f in before.items())
    full = dict(disk)
    # an older build moves it out of INCOMING: +13 counts, whatever +14 says
    eb = bytearray(ent(ks or 0))
    eb[13] = 4
    struct.pack_into("<I", eb, 60, adler(bytes(eb[:60])) ^ 0x4C494245)
    sec = bytearray(disk[LIB_INDEX + (ks or 0) // 8])
    sec[64 * ((ks or 0) % 8):64 * ((ks or 0) % 8) + 64] = eb
    disk[LIB_INDEX + (ks or 0) // 8] = bytes(sec)
    boot()
    facts["v1.20: moved to folder 4 by an older build: in 4"] = row() == 4
    # the block's header torn: its folders are not there, its sample is in INCOMING, not hidden
    disk.clear()
    disk.update(full)
    disk[H2] = bytes(512)
    boot()
    facts["v1.20: the block of 128.. unreadable: 128 folders, its sample shown in INCOMING"] = (
        sum(1 for x in names() if x) == 128 and row() == 0)
    disk.clear()
    disk.update(full)
    boot()
    notes["v120"] = {"made": len(made), "cuts": cuts, "entry": e[12:16].hex(), "moved": moved, "k": ks}
    if os.environ.get("DNFW_NEST_SAVE"):         # the new library, for an older build to open (emu_lib_old)
        import pickle
        pickle.dump({"disk": full, "k": ks, "names": nm250, "rows": listing()}, open(os.environ["DNFW_NEST_SAVE"], "wb"))
    # -- 7. v0.45 (spacem0nkey: "maxed out the amount despite having 18gb of memory left"):
    # 16,384 entries. A library whose first 2,048 entries are all used (one sector each, from
    # LIB_DATA + 4,096): INFO says 16,384; the next send is entry 2,048, its frames clear of
    # every extent, written to the extension below the library (LIB_X_AT: 1,792 sectors of
    # entries, then its header last) and nowhere else; read back at boot; the next is one
    # sector's write; the superblock untouched (an older build reads the first 2,048 as ever);
    # and a power cut after each of the extension's writes leaves 2,048 or 2,049, never other
    # v0.79 (link 8): MOVE FOLDER (33) and MOVE (32), the owner's "move folders from one to
    # another, even sub-folders" in the sample tool
    disk.clear()
    disk.update(final)
    mv = {}
    mv["boot"] = boot()

    def mvf(f, parent):
        io["log"] = []
        st, _r = sx(33, bytes([f, 0xFF if parent is None else parent]))
        return st, [s_ for s_, _d in io["log"]]
    a, _ = folder_in(None, "MV A")
    b, _ = folder_in(a, "MV B")
    c, _ = folder_in(None, "MV C")
    c2, _ = folder_in(c, "MV C2")
    st1, w1 = mvf(c, b)
    _d, par = tree()
    nm = names()
    mv["c in b"] = (st1, len(w1), par[c] if par else None, path_of(c2, par, nm) if par else None)
    facts["v0.79: MOVE FOLDER: a folder with a folder inside it moved into a sub-folder, one sector "
          "written; its own folder moves with it"] = (
        st1 == 0 and len(w1) == 1 and par[c] == b and path_of(c2, par, nm) == "MV A/MV B/MV C/MV C2")
    st2, w2 = mvf(a, c2)
    st3, w3 = mvf(a, a)
    st4, w4 = mvf(0, a)
    st4b, w4b = mvf(1, None)
    facts["v0.79: MOVE FOLDER refused, nothing written: into a folder inside it, into itself, "
          "INCOMING and RECORDED"] = (
        st2 == 1 and st3 == 1 and st4 == 1 and st4b == 1 and not (w2 or w3 or w4 or w4b))
    d1, _ = folder_in(None, "MV D1")
    d2, _ = folder_in(d1, "MV D2")
    d3, _ = folder_in(d2, "MV D3")
    d4, _ = folder_in(d3, "MV D4")
    d5, _ = folder_in(d4, "MV D5")
    e, _ = folder_in(None, "MV E")
    e2, _ = folder_in(e, "MV E2")
    st5, w5 = mvf(e, d5)
    st6, w6 = mvf(e, d4)
    _d, par = tree()
    nm = names()
    facts["v0.79: MOVE FOLDER keeps six levels: a two-level folder refused under the fifth level, "
          "taken under the fourth (its folder at the sixth)"] = (
        st5 == 1 and not w5 and st6 == 0 and path_of(e2, par, nm) == "MV D1/MV D2/MV D3/MV D4/MV E/MV E2")
    x_top, _ = folder_in(None, "MV X")
    x_in, _ = folder_in(a, "MV X")
    st7, w7 = mvf(x_top, a)
    long_name = "L" * 31
    lt, _ = folder_in(None, long_name)
    st8, w8 = mvf(lt, a) if lt is not None else (None, [1])
    st9, _w9 = mvf(c, None)
    _d, par = tree()
    facts["v0.79: MOVE FOLDER refused where a folder of that name is, and for a 31-letter name going "
          "inside a folder (30 there); a folder moves back to the top"] = (
        x_in not in (None, x_top) and st7 == 1 and not w7 and st8 == 1 and not w8 and st9 == 0 and par[c] == 0xFF)
    rows = listing(64)
    k0 = rows[0][0] if rows else None
    io["log"] = []
    st10, _ = sx(32, struct.pack("<HB", k0, b)) if k0 is not None else (None, b"")
    w10 = len(io["log"])
    rows2 = {r[0]: r[2] for r in listing(64)}
    st11, _ = sx(32, struct.pack("<HB", 0x3FFF, b))
    facts["v0.79: MOVE a sample into a folder: one sector written, listed there; a sample that isn't "
          "there refused"] = st10 == 0 and w10 == 1 and rows2.get(k0) == b and st11 == 1
    _d, par0 = tree()
    nm0 = names()
    ok_rb = boot()
    _d, par1 = tree()
    facts["v0.79: after the moves, the tree read back from the +Drive as at power-on is the same, and "
          "reads as a tree"] = ok_rb and par0 == par1 and names() == nm0 and sound(par1, nm0)
    notes["v079"] = {**mv, "st": [st2, st3, st4, st4b, st5, st6, st7, st8, st9, st10, st11]}
    io.pop("log", None)

    # v0.82 (link 9): the names' ends. LIST and FOLDERS send a name's first 24 letters; TAILS (34)
    # and FTAILS (35) send the rest, and write nothing
    long_s = "LONG PACK - TRAP AND 808S KICK 0042"          # 35 letters, the most a name holds
    assert len(long_s) == 35
    ls_k = send(long_s, a, bytes(600))
    long_f = "LONG FOLDER NAME FOR TAILS TEST"[:30]          # 30 letters inside a folder
    lf, _ = folder_in(a, long_f)
    io["log"] = []
    tails_ok, f_ok = False, False
    if ls_k is not None:
        row = {r[0]: r for r in listing(ls_k + 4)}.get(ls_k)
        st12, tp = sx(34, struct.pack("<H", ls_k))
        tail = tp[4 + 2:4 + 2 + 12].split(b"\0")[0].decode() if st12 == 0 and len(tp) >= 18 else None
        k_echo = struct.unpack_from("<H", tp, 4)[0] if len(tp) >= 6 else None
        tails_ok = row is not None and k_echo == ls_k and row[1] + (tail or "") == long_s
        notes["v082_tails"] = {"k": ls_k, "head": row[1] if row else None, "tail": tail, "st": st12}
    if lf is not None:
        f0 = lf - lf % 4
        _st, fp = sx(23, bytes([f0]))
        st13, ftp = sx(35, bytes([f0]))
        j = lf - f0
        head = fp[24 * j:24 * j + 24].split(b"\0")[0].decode()
        ftail = ftp[7 * j:7 * j + 7].split(b"\0")[0].decode() if st13 == 0 and len(ftp) >= 28 else None
        f_ok = head + (ftail or "") == long_f
        notes["v082_ftails"] = {"f": lf, "head": head, "tail": ftail, "st": st13}
    st14, emp = sx(34, struct.pack("<H", 0x3FF0))
    facts["v0.82: TAILS gives a 35-letter name's last 11 letters after LIST's 24; FTAILS a 30-letter folder's "
          "last 6 after FOLDERS' 24; an empty entry's tail is empty; nothing written"] = (
        tails_ok and f_ok and st14 == 0 and emp[6:18] == bytes(12) and not io["log"])
    io.pop("log", None)

    X_AT, X_N = 0x6F0000, 1792
    disk.clear()
    disk.update(final)
    sb_before = disk.get(LIB)
    full = bytearray(256 * 512)
    for k in range(2048):
        full[64 * k:64 * k + 64] = entry(LIB_DATA + 4096 + k, 200, 0, f"F{k:04d}", 1)
    for s_ in range(256):
        disk[LIB_INDEX + s_] = bytes(full[512 * s_:512 * s_ + 512])
    ok_b = boot()
    st, info = sx(16)
    cap, cnt = (struct.unpack_from("<3I", info)[1:3] if st == 0 and len(info) >= 12 else (None, None))
    facts["v0.45: INFO says 16,384 entries; 2,048 used read at boot"] = ok_b and cap == 16384 and cnt == 2048
    io["log"] = []
    data = bytes((j * 13) & 0xFF for j in range(2 * 3000))
    k1 = send("NEW 2048", 0, data)
    xlog = list(io["log"])
    xs = [s_ for s_, _d in xlog if X_AT <= s_ < X_AT + 1 + X_N]
    ext_ok = all(s_ >= LIB or X_AT <= s_ < X_AT + 1 + X_N for s_, _d in xlog)
    hdr_last = [s_ for s_, _d in xlog if X_AT <= s_ < X_AT + 1 + X_N][-1:] == [X_AT]
    covered = set()
    for s_, d_ in xlog:
        if X_AT < s_ <= X_AT + X_N:
            covered.update(range(s_, s_ + len(d_) // 512))
    facts["v0.45: the 2,049th sample is entry 2,048, written to the extension (its 1,792 sectors, the "
          "header last) and nowhere outside the library's regions"] = (
        k1 == 2048 and ext_ok and hdr_last and covered == set(range(X_AT + 1, X_AT + 1 + X_N)))
    # its frames clear of every extent (the sorted search)
    e2048 = disk.get(X_AT + 1, bytes(512))[:64]
    at2048 = struct.unpack_from("<I", e2048)[0]
    sec2048 = (len(data) + 511) // 512
    facts["v0.45: its frames clear of every other sample's"] = (
        at2048 >= LIB_DATA and not any(LIB_DATA + 4096 + k < at2048 + sec2048 and at2048 < LIB_DATA + 4096 + k + 1
                                       for k in range(2048)))
    sbw = struct.unpack(">4I", (disk.get(LIB) or bytes(16))[:16])
    facts["v0.45: the superblock untouched, and as every build writes it (version 1, capacity 2,048: "
          "an older build reads the first 2,048)"] = (
        disk.get(LIB) == sb_before and sbw[0] == 0x444E324C and sbw[1] == 1 and sbw[2] == 2048)
    ok_b2 = boot()
    st, info = sx(16)
    cnt2 = struct.unpack_from("<3I", info)[2] if st == 0 and len(info) >= 12 else None
    _, p48 = sx(21, struct.pack("<H", 2048))
    k48, _fr48, fo48 = struct.unpack_from("<HIB", p48, 4) if len(p48) >= 35 else (None, None, 0xFF)
    nm48 = p48[11:35].split(b"\0")[0].decode() if len(p48) >= 35 else ""
    facts["v0.45: after a reboot, 2,049 samples; entry 2,048 listed by its name"] = (
        ok_b2 and cnt2 == 2049 and k48 == 2048 and fo48 == 0 and nm48 == "NEW 2048")
    io["log"] = []
    k2 = send("NEW 2049", 0, data[:1000])
    one = [s_ for s_, _d in io["log"] if X_AT <= s_ < X_AT + 1 + X_N]
    facts["v0.45: the next entry (2,049) is one extension sector's write"] = k2 == 2049 and one == [X_AT + 1]
    # a power cut after each of the first extension's writes
    base_state = dict(final)
    for s_ in range(256):
        base_state[LIB_INDEX + s_] = bytes(full[512 * s_:512 * s_ + 512])
    bad = []
    state = dict(base_state)
    xi = [i for i, (s_, _d) in enumerate(xlog) if X_AT <= s_ < X_AT + 1 + X_N]
    cuts = sorted({0, xi[0] if xi else 0, (xi[0] + xi[-1]) // 2 if xi else 0, xi[-1] if xi else 0, len(xlog)})
    for i, (s_, d_) in enumerate(xlog + [(None, None)]):
        if i in cuts:                           # (a few cut points: a boot reads 2,048 sectors)
            disk.clear()
            disk.update(state)
            if not boot():
                bad.append((i, "boot"))
            else:
                st, info = sx(16)
                c = struct.unpack_from("<3I", info)[2] if st == 0 and len(info) >= 12 else None
                if c not in (2048, 2049) or (c == 2049) != (i == len(xlog)):
                    bad.append((i, c))
        if s_ is not None:
            for j in range(len(d_) // 512):
                state[s_ + j] = d_[512 * j:512 * j + 512]
    facts[f"v0.45: a power cut before the extension, during it, before and after its header: 2,048, then 2,049"] = not bad and len(cuts) >= 4
    notes["v045"] = {"k1": k1, "k2": k2, "xs": len(xs), "bad": bad[:5], "at2048": at2048, "one": one[:3]}
    disk.clear()
    disk.update(after)
    io.pop("log", None)
    uc.hook_del(hs)
    notes.update(writes_making=len(made_log), writes_delete=len(del_log), errors=io.get("errors"))
    return {"ok": all(facts.values()), "facts": facts, "notes": notes}
