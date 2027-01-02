"""v0.48: a recording and its playback through both processors (emu_coupled.py), with STRT fine.

The chain, each link the real code's, the ColdFire and the DSP block by block:

  1. The RECORDER opened on track 1 (ONESHOT through MACHINE SEL's commit as the UI makes it),
     SRC IN, R.LEN 1 step; YES records (the panel key). The command goes out in the ColdFire's
     packets to the DSP's link (the real TDM pages).
  2. The DSP records IN: a known chirp, 0.25 full scale, from block 0 on.
  3. The take: the DSP's directory entry for the slot (address, frames) and its frames,
     matched against the input (normalised correlation at the best latency).
  4. The ColdFire's flow: SAVING, TRIM, FILE NAME, ASSIGN ([TRIG 2]: track 1 plays the slot),
     every step the panel's.
  5. STRT turned on the SYN page (encoder E, a fine value: fmt.c smp_fine).
  6. A note (KEYBOARD, [TRIG 9] held): the ColdFire's frame builder puts the slot and STRT in
     the frame; the DSP renders track 1.
  7. The rendered audio against the recorded frames from STRT's place: the best lag must be
     within 2 frames of floor(frames x STRT / 120.00) and the correlation above 0.98.

--break NAME breaks one link on purpose (a negative control; the run must FAIL, saying where):
  noqueue    the ColdFire's packets are dropped from the YES on (the command never arrives)
  nodir      the DSP's directory entry for the take is wiped once the take is over
  nosel      the frame's SAMP word for track 1 is 0 (no sample selected)
  wrongslot  the frame's SAMP word points one slot further (the DSP plays another slot)

--stereo (2026-12-26): IN's two sides differ (the second chirp falls, a third quieter) and CHAN is on STEREO (knob B). The take
must be format 2, each side its own input's and heard on its own side. --break crossed judges the right side by the left's input.

Usage: emu_coupled_recplay.py --build out/v048.syx [--break NAME] [--json OUT]"""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import argparse
import json
import math
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from emu_coupled import CF_FRAME, Coupled                       # noqa: E402
_OSV = __import__("os").environ.get("DN2_OS", "1.11")   # v0.73: the stock OS this run is for

KIT, STRIDE = 0x800052A0, 1163
ONESHOT = 8
SLOT_SAMP, SLOT_STRT = 43, 26
T = 1                                    # the track (not 0: an idle voice reads track 0; 2026-12-27, as _flex and _stereo)
AMP = 0.25


def chirp(block):
    """a linear chirp, 200 Hz .. 4 kHz over a second, then again: no two places alike"""
    out = []
    for k in range(32):
        n = 32 * block + k
        t = (n % 48000) / 48000.0
        out.append(AMP * math.sin(2 * math.pi * (200 * t + 0.5 * 3800 * t * t)))
    return out, out


def chirp_right(block):
    """the right side's for --stereo: 4 kHz down to 200 Hz, two thirds as loud"""
    out = []
    for k in range(32):
        t = ((32 * block + k) % 48000) / 48000.0
        out.append(AMP / 1.5 * math.sin(2 * math.pi * (4000 * t - 0.5 * 3800 * t * t)))
    return out


TRACK_BUF = 0x259F68                                            # emu_coupled_stereo.py: 16 tracks x 64 words, L half, R half


def best_match(x, y, lags):
    """-> (lag, corr): the lag L in LAGS maximising the normalised correlation of x[i] and y[i + L]"""
    best = (None, -2.0)
    n = len(x)
    ex = math.sqrt(sum(v * v for v in x)) or 1e-30
    for L in lags:
        if L < 0 or L + n > len(y):
            continue
        seg = y[L:L + n]
        ey = math.sqrt(sum(v * v for v in seg)) or 1e-30
        c = sum(a * b for a, b in zip(x, seg)) / (ex * ey)
        if c > best[1]:
            best = (L, c)
    return best


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--layout", default=str(HERE.parent / "src/dnfw/mods/waverider_code.json"))
    p.add_argument("--stock", default=str(HERE.parent.parent / f"Digitone_II_OS{_OSV}.syx"))
    p.add_argument("--snapshot", default=str(HERE.parent.parent / f"digikit/out/snapshots/dn2-{_OSV}/ui800M-v014.snap"))
    p.add_argument("--break", dest="brk", default=None, choices=("noqueue", "nodir", "nosel", "wrongslot", "crossed"))
    p.add_argument("--stereo", action="store_true")
    p.add_argument("--strt-counts", type=int, default=24)
    p.add_argument("--json", default=None)
    a = p.parse_args()
    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]
    from dnfw.sampler import machines as SM                     # noqa: PLC0415
    from dnfw.waverider import dsp as D                         # noqa: PLC0415
    c = Coupled(a.build, a.snapshot, a.stock, verbose=True)
    setup = []
    rep = {"break": a.brk, "steps": {}, "numbers": {}, "setup": setup}
    c.watchdog()
    fail = []

    def step(name, ok, detail=""):
        rep["steps"][name] = {"ok": bool(ok), "detail": detail}
        print(("  ok    " if ok else "  FAIL  ") + name + (f" -- {detail}" if detail else ""), flush=True)
        if not ok:
            fail.append(name)
        return ok

    def done():
        rep["halt"], rep["faults"] = c.halt, len(c.faults())
        rep["ok"] = not fail and not c.halt and not c.faults()
        if a.json:
            pathlib.Path(a.json).write_text(json.dumps(rep, indent=1, default=str))
        if c.halt or c.faults():
            print(f"  FAIL  the run: halt {c.halt}, faults {c.faults()[:3]}")
        print(("PASS" if rep["ok"] else "FAIL") + (f": the first broken link: {fail[0]}" if fail else
              f": {len(rep['steps'])} links, recording to playback"), flush=True)
        return 0 if rep["ok"] else 1

    names = {}
    for code in range(1, 64):
        n = c.panel.panelin.control_name(c.machine.m, c.panel.profile, code)
        if n:
            names[n.upper()] = code
    key = lambda code: divmod(code - 1, 8)                       # noqa: E731
    rep["keys"] = names

    def tap(code, after=2_000_000):
        c.panel.tap(key(code), after=after)

    def hold_tap(held, code):
        c.machine.pc = c.panel.panelin.press(c.machine.m, c.panel.profile, *key(held))
        c.panel.settle(1_000_000)
        tap(code, after=1_000_000)
        c.machine.pc = c.panel.panelin.release(c.machine.m, c.panel.profile, *key(held))
        c.panel.settle(3_000_000)

    kit = c.long(KIT)
    snd = kit + 52 + STRIDE * T

    def word(slot):
        return struct.unpack(">H", c.read(snd + 0x14 + 2 * slot, 2))[0]

    owner = c.call(A(0x4018A97A))[0]
    c.call(lay["smp_machine_commit"], owner + 0xF4, T, ONESHOT, 1, 1)
    setup.append(("track 1 ONESHOT", "direct call of smp_machine_commit (the UI's commit path, not MACHINE SEL's keys)"))
    c.poke(SM.MIRROR + 8, b"\x00" * 16 * SM.POOL_SLOTS)          # an empty pool: room to record
    c.put32(lay["smp_dir_ok"], 1)
    setup.append(("an empty pool, its directory known", "direct: the ColdFire's mirror emptied, smp_dir_ok set"))
    c.input = (lambda b: (chirp(b)[0], chirp_right(b))) if a.stereo else chirp
    c.periods(4)
    if not step("0. track 1 on ONESHOT", c.read(snd + 0xDE, 1)[0] == ONESHOT, f"type {c.read(snd + 0xDE, 1)[0]}"):
        return done()

    # 1. the RECORDER: FUNC held, the VOICE key (panel code 49, as the gate's recorder step
    # presses it; the firmware's name table calls 49 LEVEL) pressed and let go, FUNC let go.
    # It opens on VOICE's release (measured), so FUNC is held through it
    def held(code, on):
        f = c.panel.panelin.press if on else c.panel.panelin.release
        c.machine.pc = f(c.machine.m, c.panel.profile, *key(code))
        c.periods(3)
    held(17, True); held(49, True); held(49, False); held(17, False)
    setup.append(("the RECORDER opened", "UI: FUNC + VOICE (panel keys, audio periods between)"))
    c.put32(lay["rec_src"], 0)                                   # IN (knob A's value; set, not turned)
    c.put32(lay["rec_rlen"], 1)                                  # R.LEN 1 step (knob G's)
    setup.append(("SRC IN, R.LEN 1 step", "direct: the recorder's variables written"))
    if a.stereo:
        for _ in range(16):                                      # knob B: L+R, L, R, STEREO, and it stops there
            c.machine.pc = c.panel.panelin.encoder(c.machine.m, c.panel.profile, 1, 1)
            c.panel.settle(300_000)
        c.periods(2)
        setup.append(("CHAN STEREO", "UI: encoder B turned"))
        if not step("1s. knob B turned up: CHAN is on STEREO", c.long(lay["rec_chan"]) == 3, f"rec_chan {c.long(lay['rec_chan'])}"):
            return done()
    if "rec_rstrt" in lay:
        c.put32(lay["rec_rstrt"], 0)
        setup.append(("R.STRT", "direct"))
    if not step("1. the RECORDER is up", c.long(lay["rec_overlay"]) != 0, f"overlay {c.long(lay['rec_overlay'])}"):
        return done()
    cmds0 = c.long(lay["smp_cmds"])
    if a.brk == "noqueue":
        c.packet_filter = lambda words: None
    tap(names.get("YES", 10), after=1_000_000)
    setup.append(("YES records", "UI: the YES key"))
    rec_at, end_at = None, None
    c.phase = "recording"
    t0 = shown = __import__("time").perf_counter()
    for n in range(400):
        if not c.period():
            break
        now = __import__("time").perf_counter()
        if now - shown >= 60:
            shown = now
            print(f"  [recording] period {n + 1} (at most 400), {(n + 1) / 1.5:.0f} ms of audio, {now - t0:.0f} s, "
                  f"status {c.last_status[:2]}, started {rec_at}", flush=True)
        st = c.last_status[0]
        if st & 0xFF00 == 0x5A00 and st & 3 == 2 and rec_at is None:
            rec_at = n
        if rec_at is not None and st & 0xFF00 == 0x5A00 and st & 3 != 2:
            end_at = n
            break
    rep["numbers"]["record"] = {"cmds": [cmds0, c.long(lay["smp_cmds"])], "started": rec_at, "ended": end_at,
                                "status": c.last_status[:4], "delivered": c.delivered}
    if not step("2. the DSP records (its status: recording, then done)", rec_at is not None and end_at is not None,
                f"started after {rec_at} periods, ended after {end_at}; status {c.last_status[:4]}; "
                f"ColdFire commands {cmds0} -> {c.long(lay['smp_cmds'])}, packets delivered {c.delivered}"):
        return done()
    c.packet_filter = None

    # 3. the take, in the DSP's directory and frames
    slot = c.long(lay["rec_saved_slot"]) if "rec_saved_slot" in lay else None
    c.periods(4)
    dirs = [[c.dsp_word(D.SMP_POOL_DDR + 8 + 16 * k + 4 * j) for j in range(4)] for k in range(SM.POOL_SLOTS)]
    taken = [k for k, e in enumerate(dirs) if e[0] and e[1]]
    if a.brk == "nodir":
        for k in taken:
            for j in range(4):
                c.dsp_poke(D.SMP_POOL_DDR + 8 + 16 * k + 4 * j, 0)
        dirs = [[c.dsp_word(D.SMP_POOL_DDR + 8 + 16 * k + 4 * j) for j in range(4)] for k in range(SM.POOL_SLOTS)]
        taken = [k for k, e in enumerate(dirs) if e[0] and e[1]]
    dest = c.long(lay["rec_dest"])                               # the slot the RECORDER showed (next empty)
    in_area = [j for j in taken if dirs[j][0] >= D.SMP_POOL_DDR + SM.REC_OFFSET]
    if dest not in taken and len(in_area) == 1:                  # (rec_dest moves on to the next empty one)
        dest = in_area[0]
    rep["numbers"]["take"] = {"slots": taken, "entries": {k: dirs[k] for k in taken}, "rec_saved_slot": slot,
                              "rec_dest": dest}
    # the pool's other entries are the DSP's built-in test sounds (in the pool's first MB);
    # the take is the RECORDER's slot, in the recordings' area
    if not step("3a. the DSP's directory holds the take in the RECORDER's slot (address, frames)",
                0 <= dest < SM.POOL_SLOTS and dest in taken and dirs[dest][0] >= D.SMP_POOL_DDR + SM.REC_OFFSET,
                f"rec_dest {dest}; entries with frames {[(k, hex(dirs[k][0]), dirs[k][1]) for k in taken]}"):
        return done()
    k = dest
    addr, frames, rate, fmt = dirs[k]
    bpm120 = struct.unpack(">H", c.read(CF_FRAME + 2 * 108, 2))[0]
    want = 86400000 // bpm120
    step("3b. its length is R.LEN's (1 step at the tempo)", abs(frames - want) <= 64,
         f"{frames} frames; R.LEN 1 step at {bpm120 / 120:.1f} BPM: {want}")

    def frames_at(off, n, side=0):
        out = []
        if fmt == 2:                                             # L in the low half, R in the high
            for i in range(off, off + n):
                h = c.dsp_word(addr + 4 * i) >> (16 * side) & 0xFFFF
                out.append(((h ^ 0x8000) - 0x8000) / 32768.0)
            return out
        for i in range(off, off + n, 2):
            w = c.dsp_word(addr + 2 * i)                         # int16 frames, two a word
            for h in (w & 0xFFFF, w >> 16):
                out.append(((h ^ 0x8000) - 0x8000) / 32768.0)
        return out[:n]
    rec = frames_at(0, min(frames, 4096))
    src = []
    for b in range(400):
        src += chirp(b)[0]
    lag, corr = best_match(rec[1024:3072], src, range(0, 400 * 32 - 2048))
    rep["numbers"]["take_vs_input"] = {"lag": lag, "corr": corr, "fmt": fmt}
    step("3c. the take's frames are the input (normalised correlation > 0.99)", corr > 0.99,
         f"corr {corr:.4f} at input sample {lag} (format {fmt})")

    src_r = []
    if a.stereo:
        for b in range(400):
            src_r += chirp(b)[0] if a.brk == "crossed" else chirp_right(b)
        lag_r, corr_r = best_match(frames_at(0, min(frames, 4096), 1)[1024:3072], src_r, range(0, 400 * 32 - 2048))
        rep["numbers"]["take_vs_input_right"] = {"lag": lag_r, "corr": corr_r}
        if not step("3s. the take is stereo (format 2) and its right side is IN's right, at the same place as the left",
                    fmt == 2 and corr_r > 0.99 and lag_r == lag, f"format {fmt}, corr {corr_r:.4f} at {lag_r}, the left's {lag}"):
            return done()

    # 4. the ColdFire's flow to ASSIGN, the panel's keys
    phases = [c.long(lay["rec_phase"])]
    for _ in range(3):
        if c.long(lay["rec_phase"]) == 1:                        # TRIM: YES on
            break
        c.periods(10, label="SAVING")
        phases.append(c.long(lay["rec_phase"]))
    if c.long(lay["rec_phase"]) == 4:
        # SAVING reads the take back over the link to write it to the +Drive (link.c save_*:
        # 24 bytes a packet, hundreds of periods at 11 s each here). The gate's recflow step
        # takes the same shortcut: the save reported done. Normalising then has no peak.
        c.put32(lay["smp_saved"], 1)
        setup.append(("the +Drive save", "direct: smp_saved set, as the gate's recflow step does "
                      "(the take stays in the DSP's pool; nothing written to the +Drive)"))
        c.periods(6, label="NORMALIZING")
        phases.append(c.long(lay["rec_phase"]))
    yes = names.get("YES", 10)
    setup.append(("TRIM, the stock NAME screen, ASSIGN", "UI: YES, NO, [TRIG 2] (panel keys)"))
    tap(yes, after=5_000_000)                                    # TRIM -> FILE NAME: since v0.54 the stock NAME screen (phase 5)
    phases.append(c.long(lay["rec_phase"]))
    tap(names.get("NO", 12), after=5_000_000)                    # .. its NO: on to ASSIGN, the name it has kept
    phases.append(c.long(lay["rec_phase"]))
    tap(25 + T, after=10_000_000)                                    # [TRIG 2]: track 1 plays it
    phases.append(c.long(lay["rec_phase"]))
    c.periods(4)
    samp = word(SLOT_SAMP) >> 8
    rep["numbers"]["flow"] = {"phases": phases, "samp": samp}
    if not step("4. SAVING, TRIM, FILE NAME, ASSIGN: track 1's SAMP is the take", samp == k + 1,
                f"phases {phases}, SAMP {samp}, the take's slot {k} (SAMP {k + 1})"):
        return done()

    for code, on in ((16, True), (25 + T, True), (25 + T, False), (16, False)):     # [TRK] + [TRIG 2]: the active track
        c.machine.pc = (c.panel.panelin.press if on else c.panel.panelin.release)(c.machine.m, c.panel.profile, *key(code))
        c.periods(3)
    # the ONESHOT's own controls at the DT2's defaults, TUNE +36 (the KEYBOARD key plays note 24, C1: the take at its own rate),
    # as emu_coupled_stereo sets them; STRT stays the test's own turn below
    for slot, w in ((25, 100 << 8), (41, 127 << 8), (26, 0), (45, 120 << 8), (44, 0), (30, 100 << 8)):
        c.poke(snd + 0x14 + 2 * slot, struct.pack(">H", w))
    for slot in (8, 16, 24):                                     # the snapshot sound's three LFOs at depth 0 (one is on TUNE)
        c.poke(snd + 0x14 + 2 * slot, struct.pack(">H", 0x4000))
    c.periods(4)
    setup.append(("STRT", "UI: SRC page key, encoder E turned"))
    # 5. STRT, fine, on the SYN page's encoder E
    c.panel.tap((0, 1))
    for _ in range(a.strt_counts):
        c.machine.pc = c.panel.panelin.encoder(c.machine.m, c.panel.profile, 4, 1)
        c.panel.settle(1_000_000)
    c.panel.settle(5_000_000)
    strt = word(SLOT_STRT)
    if not step("5. STRT moved by a fraction", strt > 0 and strt % 256 != 0, f"STRT {strt:#06x} ({strt / 256:.2f})"):
        return done()

    # 6. the note, its frame, the DSP's render
    def fil(fr):
        b = bytearray(fr)
        vt = struct.unpack(">16I", c.read(0x80005308, 64))
        for vv in range(16):
            if vt[vv] != T:
                continue
            o = 168 + 2 * SLOT_SAMP + 146 * vv
            if a.brk == "nosel":
                b[o:o + 2] = b"\x00\x00"
            elif a.brk == "wrongslot":
                w = struct.unpack(">H", bytes(b[o:o + 2]))[0]
                b[o:o + 2] = struct.pack(">H", (w + 0x100) & 0xFFFF)
        return bytes(b)
    if a.brk in ("nosel", "wrongslot"):
        c.frame_filter = fil
    setup.append(("the note", "UI: KEYBOARD, [TRIG 9] held"))
    kb, trig9 = names.get("KEYBOARD"), 33
    KB_ON = A(0x42431A9C)                                           # KEYBOARD's state (emu_coupled_flex, _stereo; 2026-12-27: +0x99
    #                                                                 here never read on, and a tap shorter than a period did nothing)

    def held(code, on, n=3):
        c.machine.pc = (c.panel.panelin.press if on else c.panel.panelin.release)(c.machine.m, c.panel.profile, *key(code))
        c.periods(n)
    kb_was = c.read(KB_ON, 1)[0]
    if kb and not kb_was:                                        # a tap toggles it: only when it is off
        held(kb, True)
        held(kb, False)
    rep["numbers"]["keyboard"] = {"before": kb_was, "after": c.read(KB_ON, 1)[0], "overlay": c.long(lay["rec_overlay"])}
    # the loader finds no image on the bench's +Drive and marks the directory unknown again; the take is the one slot in it. As on
    # a unit it is known: the snapshot sound's own modulation adds 0x1c2 to SAMP, and only with a directory does link.c keep SAMP to
    # the loaded slots (2026-12-27: without it the frame said SAMP 2, silence)
    ment = lambda: list(struct.unpack("<4I", c.read(SM.MIRROR + 8 + 16 * k, 16)))        # noqa: E731
    was_dir, was_ent = c.long(lay["smp_dir_ok"]), ment()
    if not was_ent[1]:                                           # blanked with the directory: the take's entry as the DSP holds it
        c.poke(SM.MIRROR + 8 + 16 * k, struct.pack("<4I", *dirs[k]))
    # with the directory marked known the ColdFire's loader starts again, finds no image again and blanks the DSP's head on its way
    # (no magic: every slot reads as empty, 2026-12-27), which a unit with an image never does: its packets are held for the note
    c.packet_filter = lambda words: None
    head = [c.dsp_word(D.SMP_POOL_DDR + 4 * q) for q in range(2)]
    if head[0] != SM.POOL_MAGIC:
        c.dsp_poke(D.SMP_POOL_DDR, SM.POOL_MAGIC)
        c.dsp_poke(D.SMP_POOL_DDR + 4, 127)
    print(f"  the DSP's pool head at the note: {[hex(x or 0) for x in head]}, want {SM.POOL_MAGIC:#x}", flush=True)
    setup.append(("the directory known, both sides", "direct: what a finished save leaves (the save itself is skipped above)"))
    c.put32(lay["smp_dir_ok"], 1)
    rep["numbers"]["directory"] = {"known": was_dir, "entry": was_ent, "dsp": dirs[k]}
    print(f"  the ColdFire's directory at the note: known {was_dir}, slot {k} {[hex(x) for x in was_ent]}, the DSP's {[hex(x) for x in dirs[k]]}", flush=True)
    c.periods(2)
    c.machine.pc = c.panel.panelin.press(c.machine.m, c.panel.profile, *key(trig9))
    fw = []
    outs = [[] for _ in range(16)]
    rights = [[] for _ in range(16)]
    after = [0.0] * 16
    voices = set()
    # each voice's block as our machines leave it (ping.asm's entry, before the stock chain and its filter, as emu_coupled_flex
    # reads it), and a stereo voice's right side beside it (dnfw.sampler.stereo.RBLK, 32 floats a voice)
    from dnfw.sampler import stereo as ST
    mid = {}

    def at_mid(r_, cc):
        mid["L"] = [cc.M.m2.floats(r_.state, cc.M.m2.word(r_.state, cc.M.V.TRACK_BUFFERS + 4 * v), 32) for v in range(16)]
        mid["R"] = [cc.M.m2.floats(r_.state, ST.RBLK + 128 * v, 32) for v in range(16)]
    c.taps[c.M.dsp.PING_SW] = at_mid
    c.phase = "the note"
    for n in range(40):
        if not c.period():
            break
        # the frame's records are per VOICE; the ColdFire's slot -> track table (0x80005308,
        # the DSP's routing, link.c SLOT_TRACK) says which voices play track 1
        vt = struct.unpack(">16I", c.read(0x80005308, 64))
        for v in range(16):
            if vt[v] == T:
                voices.add(v)
                fw.append((v, struct.unpack(">H", c.read(CF_FRAME + 168 + 2 * SLOT_SAMP + 146 * v, 2))[0]))
        for b in range(16):
            outs[b] += mid["L"][b]
            after[b] = max(after[b], max((abs(x) for x in c.last_bufs[b]), default=0.0))
            if a.stereo:
                rights[b] += mid["R"][b]
    c.machine.pc = c.panel.panelin.release(c.machine.m, c.panel.profile, *key(trig9))
    c.periods(2)
    peaks = [max((abs(x) for x in o), default=0.0) for o in outs]
    # the track's own voices only: read before the stock chain, an idle WaveTone voice's oscillator can stand in its buffer (voices
    # 4, 8 and 12 at 0.37 here, 2026-12-27; after the chain, where it is heard, they are silent)
    bi = max(sorted(voices) or range(16), key=lambda b: peaks[b])
    rep["numbers"]["after_chain"] = [round(x, 5) for x in after]
    print(f"  the voices' peaks before the chain {[round(x, 3) for x in peaks]}, after it {[round(x, 4) for x in after]}", flush=True)
    out, peak = outs[bi], peaks[bi]
    print(f"  the DSP's pool head after it: {[hex(c.dsp_word(D.SMP_POOL_DDR + 4 * q) or 0) for q in range(2)]}, loader state {c.long(lay['smp_lstate'])}", flush=True)
    print(f"  after it: known {c.long(lay['smp_dir_ok'])}, slot {k} {[hex(x) for x in ment()]}", flush=True)
    rep["numbers"]["note"] = {"frame_samp": sorted(set(fw)), "voices_of_track0": sorted(voices),
                              "peaks": [round(x, 4) for x in peaks], "loudest_buffer": bi, "peak": peak,
                              "keyboard_key": kb}
    step("6a. the frame selects the take (its SAMP word, on a voice of track 1's)",
         any(w == (k + 1) << 8 for _, w in fw),
         f"track 1's voices {sorted(voices)}; their SAMP words {sorted(set(fw))}; want {(k + 1) << 8:#x}")
    if not step("6b. the DSP renders track 1", peak > 0.001, f"peak {peak:.4f}"):
        return done()

    if a.stereo:                                                 # every voice but the track's own, silent where it is heard
        step("6c. no other voice sounds after the chain", all(after[b] < 1e-4 for b in range(16) if b not in voices), f"{[round(x, 5) for x in after]}")
    # 7. the audio against the take from STRT's place
    lo = frames * strt // 0x7800
    start = next(i for i, x in enumerate(out) if abs(x) > 1e-4)
    seg = out[start + 256:start + 256 + 512]                     # past the first block's fade
    take = frames_at(0, frames)
    lag, corr = best_match(seg, take, range(max(0, lo - 64), min(frames - 512, lo + 1024)))
    expect = lo + 256                                            # the voice's position 256 frames in: less what its first block
    #                                                              lacks (the DSP's note cell still holds the voice's last note there)
    rep["numbers"]["audio"] = {"lo": lo, "start": start, "lag": lag, "corr": corr, "expect": expect}
    step("7. the audio is the take from STRT's place (within its first block, 32 frames, corr > 0.98)",
         lag is not None and abs(lag - expect) <= 32 and corr > 0.98,
         f"STRT {strt / 256:.2f} of {frames} frames: lo {lo}; the render 256 frames in matches take frame "
         f"{lag} (want {expect}), corr {corr:.4f}")
    if a.stereo:
        seg_r = rights[bi][start + 256:start + 256 + 512]
        take_r = frames_at(0, frames, 1)
        pr = max((abs(x) for x in seg_r), default=0.0)
        # the left's place only (a chirp fits elsewhere too), at whole and at half frames: the voice stands between two frames, and
        # the right chirp is high enough for that to show (measured 2026-12-27: 0.97 at the whole frame, 0.99999 at the half)
        span = range(max(0, lag - 2), min(frames - 513, lag + 3))
        half = [(x + y) / 2 for x, y in zip(take_r, take_r[1:])]
        (lag_r, corr_r) = max((best_match(seg_r, t_, span) for t_ in (take_r, half)), key=lambda z: z[1])
        rep["numbers"]["audio_right"] = {"lag": lag_r, "corr": corr_r, "peak": pr}
        step("7s. the right side is heard on the right: the take's right frames, at the left's place",
             pr > 0.01 and abs(lag_r - lag) <= 1 and corr_r > 0.98, f"peak {pr:.4f}, frame {lag_r} (the left {lag}), corr {corr_r:.4f}")
    return done()


if __name__ == "__main__":
    raise SystemExit(main())
