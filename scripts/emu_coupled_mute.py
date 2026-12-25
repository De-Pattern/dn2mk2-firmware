"""v0.52 FLEX MUTE SRC (owner, 2026-11-12, option B: "the whole time" it is ON), through both processors
(emu_coupled.py).

  direct: track 1 FLEX (smp_machine_commit), its SRC TRK3 (fx_set)
  UI:     [TRK] + [TRIG 2], FUNC + VOICE (FLEX REC), RIGHT (REC SETUP), knob H right four detents
          (MUTE ON), NO; [TRK] + [TRIG 3], KEYBOARD, [TRIG 9] held: a note on track 3, three times:
          MUTE OFF (H left four detents first, then ON again by fx_set for the third), ON, OFF

Links: 1 H turns MUTE ON (the track's sound keeps it: fx_get FX_MUTE; the panel's bn_mute);
2 the mask names track 3 (ms_mask); 3 muted, every voice playing track 3 has the frame's LEVEL and
its three FX sends at 0, and the DSP's record +0x22c (the LEVEL it unpacked) 0; 4 the other voices'
LEVEL as unmuted; 5 the track still plays: its voice's block after the chain (TRACK_BUFFERS, the
TRK source FLEX records, docs/link-research.md B): the same note from the same moment, muted and heard, sample for sample; 6 MUTE
OFF gives LEVEL and the sends back.

Negative control (--break nomute): H is not turned, MUTE stays OFF: fails at 1 (and 3).

v0.55, link 1b: ON with no take in the track's buffer leaves track 3 heard; the take's bytes then
poked, ON mutes it (2..6). Negative control (--break notake): no take poked: fails at 1d (nothing plays a take).

v0.57, links 1c..1e: with a take, ON mutes track 3 only while the FLEX track plays: not before
(1c), while it plays (1d, 2..5; taken as playing through ms_play_force: the playing itself,
with a real take, is emu_coupled_flex --pool's M1..M3), and not after (1e).
Negative control (--break noplay): the FLEX track never playing: fails at 1d.

Usage: emu_coupled_mute.py --build out/v052.syx [--break nomute|notake|noplay] [--json OUT]"""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import argparse
import json
import os
import pathlib
import pickle
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from emu_coupled import CF_FRAME, Coupled                       # noqa: E402
from emu_coupled_flex import install_smoother_model             # noqa: E402
_OSV = __import__("os").environ.get("DN2_OS", "1.11")   # v0.73: the stock OS this run is for

KIT, STRIDE = 0x800052A0, 1163
FLEX = 17
T, S = 1, 2                              # the FLEX track, its SRC's track (TRK3)
SLOT_TRACK = 0x80005308
KB_ON = A(0x42431A9C)
FX_SRC, FX_MUTE = 0, 6
SENDS = (86, 87, 88)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--layout", default=str(HERE.parent / "src/dnfw/mods/waverider_code.json"))
    p.add_argument("--stock", default=str(HERE.parent.parent / f"Digitone_II_OS{_OSV}.syx"))
    p.add_argument("--snapshot", default=str(HERE.parent.parent / f"digikit/out/snapshots/dn2-{_OSV}/ui800M-v014.snap"))
    p.add_argument("--break", dest="brk", default=None, choices=("nomute", "notake", "noplay"))
    p.add_argument("--json", default=None)
    a = p.parse_args()
    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]
    c = Coupled(a.build, a.snapshot, a.stock, verbose=True)
    c.watchdog()
    install_smoother_model(c)
    rep = {"links": {}, "numbers": {}, "break": a.brk}
    fail = []

    def link(name, ok, detail=""):
        rep["links"][name] = {"ok": bool(ok), "detail": detail}
        print(("  ok    " if ok else "  FAIL  ") + name + (f" -- {detail}" if detail else ""), flush=True)
        if not ok:
            fail.append(name)
        return ok

    def done():
        rep["halt"], rep["faults"] = c.halt, [str(f) for f in c.faults()[:5]]
        if a.json:
            pathlib.Path(a.json).write_text(json.dumps(rep, indent=1, default=str))
        ok = not fail and not c.halt
        print(("PASS" if ok else "FAIL") + (f": the first broken link: {fail[0]}" if fail else "")
              + (f" (halt: {c.halt})" if c.halt else ""), flush=True)
        return 0 if ok else 1

    key = lambda code: divmod(code - 1, 8)                       # noqa: E731
    P = c.panel.panelin

    def held(code, on, n=3):
        c.machine.pc = (P.press if on else P.release)(c.machine.m, c.panel.profile, *key(code))
        c.periods(n)

    def tap(code):
        held(code, True)
        held(code, False)

    def turn(enc, delta, n):
        for _ in range(n):
            c.machine.pc = P.encoder(c.machine.m, c.panel.profile, enc, delta)
            c.periods(2)

    kit = c.long(KIT)
    snd = kit + 52 + STRIDE * T
    owner = c.call(A(0x4018A97A))[0]
    c.call(lay["smp_machine_commit"], owner + 0xF4, T, FLEX, 1, 1)
    c.periods(2)
    c.call(lay["fx_set"], T, FX_SRC, 2 + S)
    if not link("0. track 2 is FLEX, its SRC TRK3", c.read(snd + 0xDE, 1)[0] == FLEX
                and c.call(lay["fx_get"], T, FX_SRC)[0] == 2 + S, f"type {c.read(snd + 0xDE, 1)[0]}"):
        return done()

    # MUTE through the panel: track 2, FLEX REC, REC SETUP, knob H
    held(16, True); tap(25 + T); held(16, False)
    c.periods(4)
    held(17, True); held(49, True); held(49, False); held(17, False)
    tap(15)                                                      # RIGHT: REC SETUP
    up = c.call(lay["bn_active"])[0] & 0xFF
    if a.brk != "nomute":
        turn(7, 1, 4)
    m_fx, m_ui = c.call(lay["fx_get"], T, FX_MUTE)[0], c.long(lay["bn_mute"])
    link("1. knob H on FLEX REC SETUP turns MUTE ON (four detents; kept in the track's sound)",
         up and m_fx == 1 and m_ui == 1, f"bn_active {up}, fx_get {m_fx}, bn_mute {m_ui}")
    turn(7, -1, 4)                                               # .. and OFF again, for the first note
    m_off = c.call(lay["fx_get"], T, FX_MUTE)[0]
    tap(12)                                                      # NO: closed
    rep["numbers"]["after_left"] = m_off

    # notes on track 3
    held(16, True); tap(25 + S); held(16, False)
    c.periods(4)
    if not c.read(KB_ON, 1)[0]:
        tap(18)

    def word(fr, off):
        return struct.unpack(">H", fr[off:off + 2])[0]

    def s_voices(g):
        return [v for v in range(16) if g["voices"][v]["track"] == S]

    def note(mute, n=64):
        if a.brk != "nomute" or not mute:
            c.call(lay["fx_set"], T, FX_MUTE, 1 if mute else 0)
        c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(33))
        got = []
        for _ in range(n):
            if not c.period():
                break
            vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
            fr = c.last_frame
            got.append({"mask": c.long(lay["ms_mask"]),
                        "voices": {v: {"track": vt[v], "level": word(fr, 116 + 2 * v),
                                       "sends": [word(fr, 168 + 2 * s + 146 * v) for s in SENDS],
                                       "dsp_level": c.dsp_word(c.M.V.track_record(v) + 0x22C),
                                       "buf": list(c.last_bufs[v]) if vt[v] == S else None,
                                       "peak": max(abs(x) for x in c.last_bufs[v])} for v in range(16)}})
        c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(33))
        c.periods(30)
        return got

    # v0.55 (owner: muted at once left a gap; "trigger the mute when the rec trig ends"): ON with no
    # take in the track's buffer leaves track 3 heard; once the buffer holds a take (its bytes
    # poked: the take itself is emu_coupled_flex's), ON mutes it
    # v0.57 (NiKo: "shouldn't it wait for the PLEN to cycle"; "you can't simply unmute them"):
    # with a take, ON mutes track 3 only while track 2 (FLEX) PLAYS it -- a trig on its step 1,
    # the sequencer running -- and gives it back when the FLEX track stops
    off1, pre = note(False), note(True)
    if a.brk != "notake":
        c.poke(lay["smp_dir_ok"], struct.pack(">i", 1))         # (rt_poll keeps rt_on as the directory says)
        c.poke(lay["rt_on"], struct.pack(">i", 1))
        c.poke(lay["rt_rbytes"], struct.pack(">16I", *([4096] * 16)))
        c.periods(8)
    idle = note(True)                                            # a take, FLEX not playing
    idle_l = [(v, g["voices"][v]["level"]) for g in idle[-24:] for v in s_voices(g)]
    first_l = [(v, g["voices"][v]["level"]) for g in off1[-24:] for v in s_voices(g)]
    taken = c.long(lay["rt_on"])
    link("1c. v0.57: MUTE ON with a take (rt_on), the FLEX track not playing: track 3 still heard",
         (taken == 1 or a.brk == "notake") and all(g["mask"] == 0 for g in idle) and idle_l and first_l
         and abs(idle_l[-1][1] - first_l[-1][1]) <= 0.03 * first_l[-1][1],
         f"masks {sorted({g['mask'] for g in idle})}, LEVEL {idle_l[-1:]} (unmuted {first_l[-1:]})")
    # the FLEX track taken as playing (ms_play_force: the playing itself, with a real take, is
    # emu_coupled_flex --pool's links M1..M3); then not playing: track 3 back, MUTE still ON
    # 2026-12-25, link 5: the emulator is split in two here, and the same note is played from the same moment in both: in the copy
    # with the FLEX track not playing (track 3 heard), in this one with it playing (track 3 muted). Nothing else differs
    side = pathlib.Path(tempfile.mkdtemp(prefix="mute_")) / "heard.pkl"
    pid = os.fork()
    if pid == 0:
        try:
            side.write_bytes(pickle.dumps(note(True)))
        finally:
            os._exit(0)
    os.waitpid(pid, 0)
    heard = pickle.loads(side.read_bytes()) if side.exists() else []
    if a.brk != "noplay":
        c.poke(lay["ms_play_force"], struct.pack(">I", 1 << T))
    on = note(True)
    plays = c.long(lay["ms_playing_mask"])
    rep["numbers"]["playing_mask"] = plays
    link("1d. v0.57: the FLEX track playing: ms_playing_mask names it", plays == 1 << T,
         f"ms_playing_mask {plays:#x}")
    c.poke(lay["ms_play_force"], struct.pack(">I", 0))
    c.periods(400)                                               # MS_HOLD (300) passed
    stopped = note(True)
    st_l = [(v, g["voices"][v]["level"]) for g in stopped[-24:] for v in s_voices(g)]
    link("1e. v0.57: the FLEX track no longer playing (past the hold): track 3 heard again, MUTE still ON",
         all(g["mask"] == 0 for g in stopped[-24:]) and st_l
         and abs(st_l[-1][1] - first_l[-1][1]) <= 0.03 * first_l[-1][1],
         f"masks {sorted({g['mask'] for g in stopped[-24:]})}, LEVEL {st_l[-1:]}")
    off2 = note(False)
    pre_l = [(v, g["voices"][v]["level"]) for g in pre[-24:] for v in s_voices(g)]
    rep["numbers"]["no_take"] = {"masks": sorted({g["mask"] for g in pre}), "levels": pre_l[-3:]}
    link("1b. v0.55: MUTE ON with no take in the buffer: track 3 still heard (mask 0, its LEVEL as unmuted)",
         all(g["mask"] == 0 for g in pre) and pre_l and first_l and pre_l[-1][1] > 0
         and abs(pre_l[-1][1] - first_l[-1][1]) <= 0.03 * first_l[-1][1],
         f"masks {rep['numbers']['no_take']['masks']}, LEVEL {pre_l[-1:]} (unmuted {first_l[-1:]})")

    def peak(run):
        return max((p["voices"][v]["peak"] for p in run for v in s_voices(p)), default=0.0)
    late = on[-24:]                                              # after the fade (32 frames)
    rep["numbers"]["masks"] = sorted({g["mask"] for g in on})
    link("2. the mask names track 3 (ms_mask)", all(g["mask"] == 1 << S for g in late),
         f"masks {rep['numbers']['masks']}")
    muted = [(g["voices"][v]["level"], g["voices"][v]["sends"], g["voices"][v]["dsp_level"])
             for g in late for v in s_voices(g)]
    rep["numbers"]["muted"] = muted
    bad3 = [m for m in muted if not (m[0] == 0 and not any(m[1]) and m[2] == 0)]
    link("3. muted (after the 32-frame fade): each voice of track 3 has the frame's LEVEL and FX sends at 0, "
         "and the DSP's LEVEL 0", muted and not bad3, f"{len(muted)} readings, not 0: {bad3[:3]}")
    others = [(v, off1[-1]["voices"][v]["level"], on[-1]["voices"][v]["level"]) for v in range(16)
              if on[-1]["voices"][v]["track"] != S and off1[-1]["voices"][v]["track"] == on[-1]["voices"][v]["track"]]
    # (stock's LEVEL drifts a little between the runs, about 2 %, for every voice alike)
    def near(x, y):
        return x > 0 and abs(x - y) <= 0.03 * x
    link("4. the other voices' LEVEL as unmuted (within stock's own 3 % drift; none faded)",
         others and all(near(x, y) for _, x, y in others), f"{others[:4]}")
    # 2026-12-25: this scene's sound differs from note to note by itself (unmuted: 0.0041, 0.0038, 0.0033, 0.0028 in one run, 0.0034 and
    # 0.0035 either side of the muted note in another), so no two notes of a run can be compared: until now that read as -3.3 dB, then
    # as -1.8 dB, from muting. The same note from the same moment can: every sample alike, or MUTE changes what FLEX records
    same = [(k, v) for k, (x, y) in enumerate(zip(heard, on)) for v in s_voices(y) if x["voices"][v]["buf"] != y["voices"][v]["buf"]]
    lev = [x["voices"][v]["level"] for x in heard[-24:] for v in s_voices(x)]
    rep["numbers"]["same_note"] = {"heard": peak(heard), "muted": peak(on), "blocks": len(on), "differ": same[:4]}
    link("5. track 3 still plays: the same note from the same moment, muted and heard: its blocks after the chain (the TRK source) "
         "are the same, every sample", len(heard) == len(on) > 0 and peak(heard) > 0.001 and not same and lev and min(lev) > 0
         and all(g["mask"] == 0 for g in heard), f"{len(on)} blocks, peak heard {peak(heard):.4f} (LEVEL {lev[-1:]}), muted "
         f"{peak(on):.4f}, blocks that differ: {same[:4]}")
    back = [(g["voices"][v]["level"], g["voices"][v]["sends"]) for g in off2[-10:] for v in s_voices(g)]
    first = [(g["voices"][v]["level"], g["voices"][v]["sends"]) for g in off1[-10:] for v in s_voices(g)]
    link("6. MUTE OFF: LEVEL and the sends back (as before it was ON, within stock's drift)",
         back and first and near(first[-1][0], back[-1][0]) and back[-1][1] == first[-1][1],
         f"before {first[-1:]}, after {back[-1:]}")
    return done()


if __name__ == "__main__":
    raise SystemExit(main())
