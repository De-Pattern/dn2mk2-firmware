"""Stability audit (docs/qa/STABILITY-AUDIT.md, pass 11): the guard's expectation against what a voice costs, in scenes a
kit can make. audit_reserve.py's clock (a tree whose audit_reserve.py has the pass 8 patch: v1.06 on). Per block: which
of our voices were left out (a slot left out has its cost word eased by exactly a quarter), each PERC / Monomachine
slot's cost word, our end against LIMIT and the load.

    pypy scripts/audit_guard_scenes.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu \
        --cases "steady after=VO-6 count=1 samples=6; steady samples=4" [--blocks 48] [--quiet]
(a case: the scene, then any of samples, count (our tracks, 1 to 4; pass 12: to 16), before, after, change, len, extra; verify=WORDS: the
loader's VERIFY of so many pool words asked at block CHANGE; rec=SOURCE: the recorder started there; link=1: a packet
of pool words every block from there, slip=ROWS: the page word slipped, F35; load=1: the
loader's real sequence for 64 KB chunks, 212 blocks each; one start-up for all)

  steady         COUNT tracks of --after (DPRO-DENS) at its default knobs, struck every 8 blocks, beside N ringing
                 ONESHOT voices
  kit            TRX-BD, TRX-SD, two DPRO-DENS at defaults, the same way
  heavy-light    one track: DPRO-DENS with every knob at the top struck at block 2, then at its defaults every 8 blocks
                 from block 10 (the sibling firmware's lock-up scene: a note count out of 7)
  change         four TRX-BD tracks whose machine becomes --after at block 12, beside N ringing ONESHOT voices
  change-one     the same, one track changes and the other three stay TRX-BD
  loops          COUNT tracks of --after, struck every 8 blocks, beside N ONESHOT voices looping the same short region at
                 the sample's own pitch, so every loop wraps on the same block (LEN knob: len=, 1 to 120)
  alternate      (pass 12) COUNT tracks whose every other note brings the other machine, --before and --after: a pattern with
                 sound locks or a p-locked TYPE. every= blocks between notes
again=BLOCKS (pass 13, F40; pass 14): every sample track struck again, all on one block, every so many blocks, its last note
still ringing: "steady count=1 after=TRX-BD samples=8 again=24" (72 blocks). For every strike it says, track by track, how
many blocks later the new note began (the voice's position went back to its start: V['pos'] fell), or LOST if it had not
within 8 blocks: a note left out on its own block is lost on v1.09 and late with the samples' owed notes
stereo=N (pass 14, F41; a tree of the stereo line): the first N sample tracks play a stereo sample (the same frames as the others',
another right side) from a pool slot of its own; lock=1: at every second AGAIN they bring the mono one, so half the strikes are
a lock from a ringing mono sample to a stereo one. The summary then has each sample track's cost word: ringing (the median), the
most on a strike block, the most on any other
filter=K (pass 14, F42): the sample tracks' filter type, K as the runner's FILTER_TO_DSP counts them
become=T,T to=MACHINE at=B (pass 17, F51, trial AA): tracks T (1-based) become MACHINE (a PERC, Monomachine or sample
machine) at block B, with no note on them from B on; one of our tracks among them gets its only note on block B - 1. The
summary's "changed tracks" says, for each, whether a note of its old machine was owed when it changed (OWED at the end of
block B - 1: without it the case tests nothing) and the first block from B on that sounded a note on it ("sounded"): for a
PERC or Monomachine MACHINE its buffer as PERC leaves it (at the sample machines' entry) not silent, for a sample machine its
voice coming on or its position falling. None is right: a note owed on one machine is not struck on the next. (PERC's `on`
word says only that the slot has become PERC and was reset, not that a note began)
smear=N (2026-12-26): the last N tracks are SMEAR (dens=, ovlp= its grains, 127 and 127 unless given), one note each at block 1.
The summary's "smear tracks": the blocks each was left out after its note, its last cost word, still sounding at the end
"tail" in the summary: stock's time after our voices, cycles: the median of blocks 2 to 16, and from block 20 on (a stereo
voice's right side goes through stock's chain there)
(pass 12: COUNT up to 16; the samples then start after our tracks. "ended" is read from the sample voices' `on` word.)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_reserve as A                                        # noqa: E402
from dnfw.sampler import live as SL                              # noqa: E402
from dnfw.sampler.program import LK as P_LK, V as SV             # noqa: E402
from audit_reserve import EC, FR, G, PP, R, SM, dsp, fx, m1, m2, m4    # noqa: E402

TOP = [127] * 8
P = EC.P


def words(kind, knobs):
    typ, w = EC.words_of(kind)
    if isinstance(knobs, dict):
        w = R.smp_words(knobs)
    elif knobs is not None:
        w = R.mnm_words(kind[1], knobs=knobs)
    return typ, w


def scene(a):
    """-> (our tracks, the sample tracks, kinds(b) -> {track: (kind, knobs)}, struck(b) -> set)"""
    n = a.samples
    tr = (0,) if a.scene == "heavy-light" else tuple(range(a.count))
    lo = max(4, a.count)
    ring = tuple(range(lo, lo + n))
    assert lo + n + a.smear <= 16

    def machine(name):
        return (EC.perc if name in EC.PM.NAMES else EC.smp if name in SM.NAMES else EC.mnm)(name)
    chg = tuple(int(x) - 1 for x in a.become.split(",") if x)  # (F51: tracks whose machine becomes A.TO at A.AT, no note)

    def kinds(b):
        loop = {SM.SAMP_REC: 3, SM.PLAY_REC: 64, SM.LEN_REC: a.len} if a.scene == "loops" else None
        out = {t: (EC.smp("ONESHOT"), loop) for t in ring}
        if a.stereo:
            mono = a.lock and a.again and (b - 1) // a.again % 2 == 0
            out.update({t: (EC.smp("ONESHOT"), {SM.SAMP_REC: 4 if mono else 5}) for t in ring[:a.stereo]})
        if a.scene in ("steady", "loops"):
            out.update({t: (machine(a.after or "DPRO-DENS"), None) for t in tr})
        elif a.scene == "kit":
            out.update({0: (EC.perc("TRX-BD"), None), 1: (EC.perc("TRX-SD"), None),
                        2: (EC.mnm("DPRO-DENS"), None), 3: (EC.mnm("DPRO-DENS"), None)})
        elif a.scene == "heavy-light":
            out[0] = (EC.mnm("DPRO-DENS"), TOP if b < 9 else None)
        elif a.scene == "alternate":
            out.update({t: (machine(a.after if max(0, b - 1) // a.every % 2 else a.before), None) for t in tr})
        else:
            ch = tr if a.scene == "change" else (0,)
            for t in tr:
                out[t] = (machine(a.after if b >= a.change and t in ch else a.before), None)
        out.update({15 - k: (("smear", (("BLND", 127), ("DENS", a.dens), ("OVLP", a.ovlp))), None) for k in range(a.smear)})
        if chg and b >= a.at:
            out.update({t: (machine(a.to), None) for t in chg})
        return out

    def struck(b):
        s = set(ring) if b == 1 or (a.again and b % a.again == 1) else set()
        s |= {15 - k for k in range(a.smear)} if b == 1 else set()
        if a.scene == "heavy-light":
            return s | ({0} if b == 2 or (b >= 10 and b % 8 == 2) else set())
        s |= set(tr) if b % a.every == 1 else set()
        if chg:                                        # (F51) a changed track of ours: its only note on block AT - 1
            s -= set(chg) & set(tr) if b != a.at - 1 else set()
            s |= set(chg) & set(tr) if b == a.at - 1 else set()
            s -= set(chg) if b >= a.at else set()
        return s
    return tr, ring, kinds, struck


def frames(sound, machines, kinds, struck, same_note=False, filt=()):
    def fb(b):
        ks, hit = kinds(b), struck(b)
        t0, w0 = words(*ks[0])
        f = R.base_frame(sound, machines, t0=t0, overrides=w0, trigger=0 in hit)
        for t in range(1, 16):
            typ, w = words(*ks[t]) if t in ks else (4, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
        for i, t in enumerate(sorted(ks)):
            f.header(FR.NOTE, t, EC.NOTES[0 if same_note else i % 4])
            if t in filt:
                f.header(FR.FILTER, t, FR.FILTER_TO_DSP[filt[t]])
            if t and t in hit:
                f.trigger(t)
        return f.to_bytes()
    return fb


STEREO_AT = dsp.SMP_POOL_DDR + 0x100000                     # (as the runner's stereo step: past the test sounds)


def stereo_slot(state) -> None:
    """the pool's fifth slot: BEAT's frames on the left, the same a quarter of the sample later on the right, its rate"""
    pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
    for k, x in enumerate(pcm):
        m2.poke(state, STEREO_AT + 4 * k, (x & 0xFFFF) | (pcm[(k + len(pcm) // 4) % len(pcm)] & 0xFFFF) << 16)
    rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
    for k, w in enumerate((STEREO_AT, len(pcm), rate, 2)):      # 2: SM.FMT_I16S (not on main)
        m2.poke(state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
    m2.poke(state, dsp.SMP_POOL_DDR + 4, 5)


try:
    from dnfw.sampler.stereo import ANY as ST_ANY            # noqa: E402  (the stereo line only)
except ImportError:
    ST_ANY = None
from dnfw.smear.params import MB_LATCH                        # noqa: E402
SMR, ROUTE = [], False                                       # SMEAR's (cost, latched frames) a slot at each block's start
SLOTS_USED = []                                                # the stereo slots in use at each block's start
WATCH, BUFS = (), []                                           # (F51) tracks whose buffer PERC leaves is read: {track: peak}, each block


def _peak(st, t) -> float:
    q, peak = m2.word(st, PP.BUFFERS + 4 * t) or 0, 0.0
    for k in range(32):
        x = struct.unpack("<f", struct.pack("<I", (m2.word(st, q + 4 * k) or 0) & 0xFFFFFFFF))[0]
        if x == x:
            peak = max(peak, abs(x))
    return peak


_real_fixups = R.fixups


def _fixups(hooks=None):
    """(F51) the runner's hooks, and at the sample machines' entry (PERC's tail) the WATCH tracks' buffer peaks"""
    if not WATCH:                                         # (no F51 case: the runner's hooks as they are)
        return _real_fixups(hooks)
    h = dict(hooks or {})
    prev = h.get(dsp.SMP_SW)

    def at_smp(r):
        if prev:
            prev(r)
        if WATCH and BUFS and BUFS[-1] is None:
            BUFS[-1] = {t: _peak(r.state, t) for t in WATCH}
    h[dsp.SMP_SW] = at_smp
    if ROUTE:                                               # voice t plays track t (the runner leaves the routing at 0: one track, and
        disp = h.get(m3.DISPATCH)                           # SMEAR keeps one voice a track). At the dispatch: the block writes the map
                                                            # after the unpack (audit pass 35, F82: written there, only the last voice stayed)
        def at_dispatch(r):
            for k in range(8):
                m2.poke(r.state, SM.TRK_ROUTE + 4 * k, 2 * k | (2 * k + 1) << 16)
            if disp:
                disp(r)
        h[m3.DISPATCH] = at_dispatch
    return _real_fixups(h)


R.fixups = _fixups
SMP_COSTS, SMP_ON, SMP_POS, VDONE, real_call, HOOK, VERIFY, REC, LINK, LOAD, SLIP, LINK_SEEN = [], [], [], [], m4.unpack_call, None, None, None, None, None, 0, [0, 0]


def keep_smp(state, frame, i7=None):
    """audit_reserve.run hands each block's end state to the next unpack: the sample slots' cost words are read there"""
    st = getattr(state, "state", state)
    SMP_COSTS.append([m2.word(st, G.COST_SMP + 4 * t) or 0 for t in range(16)])
    SMP_ON.append([bool(m2.word(st, dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["on"])) for t in range(16)])
    SMP_POS.append([m2.word(st, dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["pos"]) or 0 for t in range(16)])
    if WATCH:
        BUFS.append(None)                                   # this block's row, filled at the sample machines' entry
    SLOTS_USED.append((m2.word(st, ST_ANY) or 0) if ST_ANY else 0)
    SMR.append([(m2.word(st, dsp.SMEAR_COST + 4 * t) or 0, m2.word(st, dsp.SMEAR_MBOX + 128 * t + 4 * MB_LATCH) or 0) for t in range(16)])
    VDONE.append(m2.word(st, P_LK["vdone"]) or 0)
    r = real_call(state, frame, i7=i7)
    if VERIFY and len(SMP_COSTS) - 1 == VERIFY[0]:         # as the ColdFire's loader asks after a sample: VERIFY n words
        a = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
        for k, w in enumerate((((m2.word(r.state, a) or 0) + 1) & 0xFFFFFFFF, SM.CMD_VERIFY, SM.DATA_OFFSET // 4, VERIFY[1])):
            m2.poke(r.state, a + 4 * k, w)
    b = len(SMP_COSTS) - 1
    packet = LINK is not None and b >= LINK
    if LOAD is not None and b >= LOAD:                      # the loader as link.c runs it: 133 packets, 6 periods, VERIFY (its
        at = (b - LOAD) % 212                               # command 8 packets), 64 blocks of sums and a few to answer: a 64 KB chunk
        packet = at < 133 or 139 <= at < 147
        if at == 139:
            a = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
            for k, w in enumerate((((m2.word(r.state, a) or 0) + 1) & 0xFFFFFFFF, SM.CMD_VERIFY, SM.DATA_OFFSET // 4, 16384)):
                m2.poke(r.state, a + 4 * k, w)
    if REC and b == REC[0]:                                 # the recorder, recording from source REC[1]
        a = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
        for k, w in enumerate((((m2.word(r.state, a) or 0) + 1) & 0xFFFFFFFF, SM.CMD_NOW, REC[1], 0, 0,
                               SM.REC_FIRST << 24 | SM.REC_FRAMES)):
            m2.poke(r.state, a + 4 * k, w)
    if packet:                                              # a packet of pool words every block, as while a sample loads
        rx = SM.TDM_RX + (((m2.word(r.state, SM.TDM_PAGE) or 0) & 1) << 11) + 32

        def page(n):
            u = SL.rx_units((SM.DATA_OFFSET + 0x30000) // 4 + 124 * (n % 3), [(n * 7919 + k * 104729) & 0xFFFFFFFF for k in range(124)], n)
            return SL.rx_page(u, high=b % 2 == 0)
        old = page(b - 2) if SLIP else {}
        for o, w in page(b).items():                        # (SLIP, F35: the DMA has passed so many rows of this page;
            m2.poke(r.state, rx + o, w if not SLIP or o // 64 < SLIP else old[o])        # below them is the packet of two frames ago)
        LINK_SEEN[:] = [m2.word(r.state, P_LK["good"]) or 0, m2.word(r.state, P_LK["nbad"]) or 0]
    return r


def mark_left(rows, tr, ring) -> None:
    """x["left"]: the slots left out on that block"""
    for i, x in enumerate(rows):
        x["left"] = [t for k, t in enumerate(tr) if i and (q := rows[i - 1]["cost"][k]) and x["cost"][k] == q - (q >> 2)]
        if i + 1 < len(SMP_COSTS):
            was, now = SMP_COSTS[i], SMP_COSTS[i + 1]
            x["left"] += [t for t in ring if was[t] and now[t] == was[t] - (was[t] >> 2)]


def began(t: int, b: int, within: int = 8):
    """how many blocks after its strike on block B track T's new note began: the first block whose end has the voice on and
    its position behind where the block started (a fresh voice: it came on). None: not within so many blocks, or the run ended"""
    s32 = lambda x: x - (1 << 32) if x & 0x80000000 else x      # noqa: E731
    for c in range(b, min(b + within, len(SMP_POS) - 1)):
        if SMP_ON[c + 1][t] and (not SMP_ON[c][t] or s32(SMP_POS[c + 1][t]) < s32(SMP_POS[c][t])):
            return c - b
    return None


def sounded(t: int, at: int, sample: bool):
    """(F51) the first block from AT on which track T sounded a note: for a sample machine its voice came on or its position
    fell (SMP_ON, SMP_POS: index k is the start of block k), else its buffer as PERC leaves it was not silent (BUFS: index k is
    block k). None: nothing by the run's end"""
    s32 = lambda x: x - (1 << 32) if x & 0x80000000 else x      # noqa: E731
    if sample:
        for c in range(at, len(SMP_POS) - 1):
            if SMP_ON[c + 1][t] and (not SMP_ON[c][t] or s32(SMP_POS[c + 1][t]) < s32(SMP_POS[c][t])):
                return c
        return None
    return next((k for k in range(at, len(BUFS)) if BUFS[k] and BUFS[k].get(t, 0.0) > 0.0), None)


def report(rows, tr, ring, struck, a) -> dict:
    mark_left(rows, tr, ring)
    limit_over = []
    for i, x in enumerate(rows):
        x["sample costs"] = [SMP_COSTS[i + 1][t] for t in ring] if i + 1 < len(SMP_COSTS) else None
        x["slots"] = SLOTS_USED[i + 1] if i + 1 < len(SLOTS_USED) else None
        out = [t + 1 for t in tr if t in x["left"]]
        sout = [t + 1 for t in ring if t in x["left"]]
        over = x["ours_end"] - x["limit"]
        limit_over.append((over, x["b"]))
        if not a.quiet:
            print(f"  b{x['b']:3d}{'*' if struck(x['b']) & set(tr) else ' '} load {x['load']:.3f} entry {x['entry']:6d} limit "
                  f"{x['limit']:6d} for ours {x['limit_perc']:6d} our end {x['ours_end']:6d} ({over:+7d}) left out "
                  f"{out or '-'} samples out {sout or '-'} cost {x['cost']} peak {x['peaks']}"
                  + (f" samples {x['sample costs']} slots {x['slots']}" if a.stereo else ""))
    n = len(rows)
    res = {"blocks": n, "worst past LIMIT": max(limit_over), "peak load": max(x["load"] for x in rows), "tracks": {}}
    start = a.change if a.scene.startswith("change") else 8
    for t in tr:
        ran = [x["b"] for x in rows if t not in x["left"]]
        hits = [b for b in range(n) if t in struck(b)]
        # a note is heard if its track runs 2 of the note's first 4 blocks or more
        notes = [b for b in hits if b >= start and b + 4 <= n]
        heard = [b for b in notes if sum(1 for r in ran if b <= r < b + 4) >= 2]
        res["tracks"][t + 1] = {"ran": len([b for b in ran if b >= start]), "of": n - start, "notes heard": len(heard),
                                "notes": len(notes), "first run": next((b for b in ran if b >= start), None)}
    res["sample voice-blocks left out"] = sum(1 for x in rows for t in x["left"] if t in ring)
    chg = tuple(int(x) - 1 for x in a.become.split(",") if x)
    if chg:                                                 # (F51: a note owed on one machine is struck on the next)
        before = next((x for x in rows if x["b"] == a.at - 1), None)
        res["changed tracks"] = {t + 1: {"owed when changed": bool(before and (before.get("owed") or 0) >> (16 + t) & 1),
                                         "sounded": sounded(t, a.at, a.to in SM.NAMES),
                                         "peaks from AT - 1": [round(BUFS[k].get(t, 0.0), 4) for k in range(a.at - 1, len(BUFS))
                                                               if BUFS[k]] if a.to not in SM.NAMES else None} for t in chg}
    if a.smear:
        res["smear tracks"] = {}
        for t in range(15, 15 - a.smear, -1):
            c = [x[t][0] for x in SMR]
            res["smear tracks"][t + 1] = {"left out": [b for b in range(1, len(c) - 1) if c[b] and c[b + 1] == c[b] - (c[b] >> 2)],
                                          "cost": c[-1], "worst": max(c), "sounding": SMR[-1][t][1] > 0}
    if a.again:                                             # (F40: a sample note left out on its own block is lost)
        res["notes struck again"] = {}
        for b in [x["b"] for x in rows if x["b"] > 1 and set(ring) & struck(x["b"]) and x["b"] + 8 < len(SMP_POS)]:
            res["notes struck again"][b] = {t + 1: ("LOST" if (c := began(t, b)) is None else c) for t in ring if t in struck(b)}
        res["sample notes left out on their strike block"] = {x["b"]: [t + 1 for t in ring if t in x["left"]] for x in rows
                                                              if set(ring) & struck(x["b"])}
    if a.stereo:
        hit = {x["b"] for x in rows if set(ring) & struck(x["b"])}
        res["cost words"] = {}
        for t in ring:
            ran = [(x["b"], SMP_COSTS[i + 1][t]) for i, x in enumerate(rows) if i + 1 < len(SMP_COSTS) and t not in x["left"]]
            res["cost words"][t + 1] = (round(statistics.median(c for b, c in ran if b not in hit)), max((c for b, c in ran if b in hit), default=0),
                                        max(c for b, c in ran if b not in hit))
    if a.link or a.load:
        res["packets good, bad (by the last block's start)"] = tuple(LINK_SEEN)
    if a.verify or a.load:
        asked = a.change + (139 if a.load else 0)
        res["VERIFY's answer, blocks after it was asked"] = next((b - asked for b in range(asked + 1, len(VDONE)) if VDONE[b] != VDONE[asked]), None)
    tail = [round(x["load"] * P - x["ours_end"]) for x in rows]
    res["tail"] = tuple(round(statistics.median(w)) for w in (tail[2:17], tail[20:]) if w)
    if ST_ANY:                                              # (in use at the block's end; a strike's block and the 16 after it apart)
        by = {}
        for i, x in enumerate(rows[:len(SLOTS_USED) - 1]):
            if i >= 20:
                by.setdefault(SLOTS_USED[i + 1], []).append(tail[i])
        res["tail by stereo slots in use, from block 20"] = {n: (round(statistics.median(w)), max(w), len(w)) for n, w in sorted(by.items())}
    res["guard's TAIL, LIMIT"] = (rows[-1]["tail"], rows[-1]["limit"])
    res["blocks over a frame"] = sum(1 for x in rows if x["load"] >= 1.0)
    if ring and len(SMP_ON) > a.change:                     # (the state each block starts from: the last block's is not in it)
        res["samples ended (on 1 -> 0)"] = [t + 1 for t in ring if SMP_ON[a.change][t] and not SMP_ON[-1][t]]
    return res


def smear_unheld():
    """the control for SMEAR's cases: dsp.objects with PERC's reserve reading SMEAR's costs from sixteen words that are always
    0, so a SMEAR voice is held for at its floor (12,000), not at what it costs"""
    import tempfile as _tf
    from dnfw.image import sharc_object
    work = pathlib.Path(_tf.mkdtemp())
    ins = lambda line: sharc_object.load_bytes(R.m3._selas_line(line, work)[0])     # noqa: E731
    a_, z_ = ins(f"R11 = {dsp.SMEAR_COST:#x};"), ins(f"R11 = {dsp.SMEAR_COST + 64:#x};")
    o = dict(dsp.objects())
    assert len(a_) == len(z_) and o["perc"].count(a_) == 1, "SMEAR's cost words are not in the PERC object once"
    o["perc"] = o["perc"].replace(a_, z_)
    return lambda: o


def case(text: str, a) -> argparse.Namespace:
    name, *opts = text.split()
    c = argparse.Namespace(scene=name, samples=6, count=4, before="TRX-BD", after=None, change=12, become="", to="TRX-BD", at=0, extra=0, len=24, smear=0, dens=127, ovlp=127, verify=0, rec=-1, link=0, every=8, slip=0, load=0, again=0, stereo=0, lock=0, filter=-1,
                           blocks=a.blocks, quiet=a.quiet, text=text.strip())
    for o in opts:
        k, v = o.split("=", 1)
        setattr(c, k, v.replace("_", " ") if k in ("before", "after", "to") else v if k == "become" else int(v))
    return c


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--blocks", type=int, default=34)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--smear-unheld", action="store_true", help="the control: SMEAR's cost not in PERC's reserve")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    m4.unpack_call = HOOK or keep_smp
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    if a.smear_unheld:
        dsp.objects = smear_unheld()
    sound, machines = m4.init_sound(a.image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    counts, undo = R._count_memory()
    out = {}
    try:
        with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
            snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
            init = R.init_on(snap, mach, img, warm=True)
            if "stereo=" in a.cases:
                stereo_slot(init.state)
            for text in a.cases.split(";"):
                c = case(text, a)
                tr, ring, kinds, struck = scene(c)
                A.PERC_T, A.MNM_T = tr, ()
                SMP_COSTS.clear()
                SMR.clear()
                globals()["ROUTE"] = bool(c.smear)
                SMP_ON.clear()
                SMP_POS.clear()
                BUFS.clear()
                globals()["WATCH"] = tuple(int(x) - 1 for x in c.become.split(",") if x)
                SLOTS_USED.clear()
                VDONE.clear()
                globals().update(VERIFY=(c.change, c.verify) if c.verify else None, REC=(c.change, c.rec) if c.rec >= 0 else None,
                                 LINK=c.change if c.link else None, SLIP=c.slip, LOAD=c.change if c.load else None)
                LINK_SEEN[:] = [0, 0]
                rows = A.run(init, frames(sound, machines, kinds, struck, c.scene == "loops", {t: c.filter for t in ring} if c.filter >= 0 else ()), c.blocks, counts, c.extra)
                print(f"== {c.text} ({HERE.parent.name})")
                res = report(rows, tr, ring, struck, c)
                for k, v in res["tracks"].items():
                    print(f"  track {k}: " + ", ".join(f"{q} {w}" for q, w in v.items()))
                print("  " + ", ".join(f"{k} {v}" for k, v in res.items() if k != "tracks"))
                sys.stdout.flush()
                out[c.text] = {"rows": rows, "summary": res}
    finally:
        undo()
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
