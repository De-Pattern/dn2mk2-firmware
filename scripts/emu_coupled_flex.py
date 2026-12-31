"""v0.49 FLEX through both processors (emu_coupled.py): a one-shot recorder trig on step 1, the
DSP's take into the FLEX buffer, and a note on the FLEX track playing it (docs/flex-design.md).

Category 1: the modified ColdFire and SHARC code together. Setup marked direct is written by the
harness; everything else is the panel's keys and the firmware's own paths (the sequencer's timer
ISR at the tempo, rt_frame in the audio ISR, the link, the DSP's recorder and voices).

  direct: track 1 FLEX (smp_machine_commit, the UI's commit path), an empty pool known to the
          ColdFire (no: v0.49 waits for its own start-up with no pool image), the pattern 4 steps, the panel's R.LEN 1 step and SRC IN (rec_rlen, rec_src)
  UI:     [TRK] + [TRIG 2] (track 1), FUNC + VOICE (the FLEX REC panel), [TRIG 1] (a one-shot
          recorder trig on step 1: v0.49's default), NO (closed), PLAY; then KEYBOARD and
          [TRIG 9] held (a note) once the take is in
  IN:     a chirp at 0.25 full scale from block 0

Links, each reported: 0 FLEX on track 1; 1a the panel up; 1b the one-shot in the lock store (2);
2 the step fired it (rt_fired); 3 the DSP recorded (status recording, then done); 4a the buffer
directory's entry for buffer 1 (address, frames); 4b the take is the input (correlation); 4c the
one-shot spent (3); 5 the frame selects the buffer on track 1's voice (SAMP 129); 6 the DSP renders
it (the voice's buffer read right after the voices render, before the stock chain); 7 the render
is the take at the note's pitch, from its start: rate 2^((note-60+TUNE)/12) from the DSP's note
cell and the frame's TUNE (the test's KEYBOARD key plays note 24, so 1/8), the take resampled at
that rate from a lag of 0..32 frames, passing at correlation > 0.95 with a lag of at most 8.

The stock smoother (0x400db12a) is modelled (install_smoother_model; --raw-smoother runs it as
emulated): digikit's EMAC halves every fractional product, so emulated it leaves the DSP about 3%
of each parameter (docs/ROADMAP.md item 11). Run raw, link 7 fails (measured 2026-11-11).

Negative controls (--break), each measured 2026-11-11: notrig (no [TRIG 1]: fails at 1b),
nosamp (track 1's voices' SAMP zeroed in the frame: fails at 6, silence), wrongbuf (the SAMP word
one buffer on: fails at 6, silence: the next buffer is empty), v0.51 noclear (NO for CLEAR's
YES: fails at 9b); v1.20 stalekit, measured 2026-12-27 on 1.20-t1: fails at link 5, SAMP 0x0 (the voice's sound pointer put back after the machine change: link 5).

v0.51, link 4d: FLEX REC's settings (the track's own, in its sound) changed while a take runs leave
that take as it started. Links 9a..9c: CLEAR BUF n? (FUNC + NO on REC SETUP): NO keeps the take, YES empties the
buffer, and a note on the track no longer selects it.

Usage: emu_coupled_flex.py --build out/v049.syx [--break notrig|nosamp|wrongbuf|noclear]
       [--raw-smoother] [--json OUT]"""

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
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from emu_coupled import CF_FRAME, Coupled                       # noqa: E402
from emu_coupled_recplay import best_match, chirp, chirp_right              # noqa: E402
_OSV = __import__("os").environ.get("DN2_OS", "1.11")   # v0.73: the stock OS this run is for

KIT, STRIDE = 0x800052A0, 1163
SEQ_PATTERN, TRACK_CUR = A(0x42C5A9A0), A(0x42C5A984)
PAT_LENGTH, PAT_LOCK_TABLE = 122196, 97872
FLEX = 17
T = 1                                    # the FLEX track (not 0: the voice table reads 0 for an idle voice)
SLOT_RLEN, SLOT_SAMP, SLOT_SRC = 40, 43, 38
SLOT_TRACK = 0x80005308
VOICE_SOUND = 0x800052A8                  # the sound a voice last copied its kit words from (0: copy at its next note)
KB_ON = A(0x42431A9C)                       # KEYBOARD's state (1 on; measured on stock, 2026-11-10)


STATE, SRC, OUT = 0x8000DE60, 0x80003AF0, 0x800068E4
NOTE_CELLS = 0x254B14                    # the DSP's note a voice (perc/program.py)
SLOT_TUNE = 25


def install_smoother_model(c):
    """The stock smoother 0x400db12a as the instrument computes it (emu_slides.py's model, kept
    in step with it): its one-pole filter runs in the EMAC's fractional mode (the frame code
    sets MACSR = 0x20 before it), and digikit's EMAC halves every fractional product, so
    emulated the state decays to about half a frame. The routine's entry runs this instead:
    state' = (0x7c29 state + 0x3d7 (src << 16)) >> 15, out = (state' + 0x8000) >> 16, then its
    block copy (slots at +42, +58, +74 of each voice) and its 0x990-byte copy, as its code does."""
    from unicorn import UC_HOOK_CODE                            # noqa: PLC0415
    from unicorn import m68k_const as K                         # noqa: PLC0415
    m = c.machine

    def smoother(uc_, address, size, user):
        src_at = struct.unpack(">I", bytes(uc_.mem_read(uc_.reg_read(K.UC_M68K_REG_A7) + 4, 4)))[0]
        src = struct.unpack(">1734H", bytes(m.read(src_at, 2 * 1734)))
        st = list(struct.unpack(">1734i", bytes(m.read(STATE, 4 * 1734))))
        out = []
        for i in range(1734):
            v = (0x7C29 * st[i] + 0x3D7 * (src[i] << 16)) >> 15
            v = max(-0x80000000, min(0x7FFFFFFF, v))
            st[i] = v
            out.append(((v + 0x8000) >> 16) & 0xFFFF)
        m.write(STATE, struct.pack(">1734i", *st))
        for t in range(16):
            for off in (42, 58, 74):
                out[(off + 202 * t) // 2] = src[(off + 202 * t) // 2]
        m.write(OUT, struct.pack(">1734H", *out))
        m.write(0x80007670, bytes(m.read(src_at + 3468, 0x990)))
        sp = uc_.reg_read(K.UC_M68K_REG_A7)
        ret = struct.unpack(">I", bytes(uc_.mem_read(sp, 4)))[0]
        uc_.reg_write(K.UC_M68K_REG_A7, sp + 4)
        uc_.reg_write(K.UC_M68K_REG_D0, OUT)
        uc_.reg_write(K.UC_M68K_REG_PC, ret)
    c.uc.hook_add(UC_HOOK_CODE, smoother, begin=A(0x400DB12A), end=A(0x400DB12A))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--layout", default=str(HERE.parent / "src/dnfw/mods/waverider_code.json"))
    p.add_argument("--stock", default=str(HERE.parent.parent / f"Digitone_II_OS{_OSV}.syx"))
    p.add_argument("--snapshot", default=str(HERE.parent.parent / f"digikit/out/snapshots/dn2-{_OSV}/ui800M-v014.snap"))
    p.add_argument("--break", dest="brk", default=None, choices=("notrig", "nosamp", "wrongbuf", "noclear", "poolsamp", "nohold", "stalekit", "crossed"))
    p.add_argument("--pool", action="store_true",
                   help="v0.55: after the take (links 0..4), a ONESHOT track on SAMP B1 plays it (links P1..P3)")
    p.add_argument("--restart", action="store_true",
                   help="v0.87 (QA E): ordinary trigs on steps 1 and 2, R.LEN 2: the second starts the running "
                        "take again; the DSP's take is the input from the restart, whole (links R1..R4)")
    p.add_argument("--stereo", action="store_true",
                   help="v1.21: IN's two sides differ and knob B puts CHAN on STEREO: the take keeps both sides (4s) and the "
                        "FLEX note plays them left and right (7s); ends there (clearing and BUF locks are the mono run's). "
                        "Its control: --break crossed (the left's sound expected on the right) fails at 4s")
    p.add_argument("--json", default=None)
    p.add_argument("--raw-smoother", action="store_true",
                   help="leave the stock smoother to the emulated EMAC (its fractional products halved): "
                        "link 7 then fails, the voice's TUNE/PLAY/LEN decayed (the reason for the model)")
    a = p.parse_args()
    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]
    from dnfw.sampler import machines as SM                     # noqa: PLC0415
    from dnfw.sampler import stereo as ST                       # noqa: PLC0415
    from dnfw.waverider import dsp as D                         # noqa: PLC0415
    c = Coupled(a.build, a.snapshot, a.stock, verbose=True)
    c.watchdog()
    rep = {"setup": [], "links": {}, "numbers": {}, "break": a.brk}
    if not a.raw_smoother:
        install_smoother_model(c)
        rep["setup"].append(("the stock smoother 0x400db12a modelled (emu_slides.py's model)",
                             "digikit's EMAC halves every fractional product (0.5 x 0.5 = 0x10000000, "
                             "not 0x20000000), so emulated it decays every parameter to about 3% of its "
                             "value: TUNE, PLAY, LEN and LEV the DSP reads go wrong"))

    def link(name, ok, detail=""):
        rep["links"][name] = {"ok": bool(ok), "detail": detail}
        print(("  ok    " if ok else "  FAIL  ") + name + (f" -- {detail}" if detail else ""), flush=True)
        return ok

    def finish():
        rep["halt"], rep["faults"] = c.halt, [str(f) for f in c.faults()[:5]]
        if a.json:
            pathlib.Path(a.json).write_text(json.dumps(rep, indent=1, default=str))
        bad = [k for k, v in rep["links"].items() if not v["ok"]]
        print(("PASS" if not bad and not c.halt else "FAIL") + (f": the first broken link: {bad[0]}" if bad else
              "") + (f" (halt: {c.halt})" if c.halt else ""), flush=True)
        return 1 if bad or c.halt else 0

    key = lambda code: divmod(code - 1, 8)                       # noqa: E731
    P = c.panel.panelin

    def held(code, on, n=3):
        c.machine.pc = (P.press if on else P.release)(c.machine.m, c.panel.profile, *key(code))
        c.periods(n)

    def tap(code):
        held(code, True)
        held(code, False)
    kit = c.long(KIT)
    snd = kit + 52 + STRIDE * T
    owner = c.call(A(0x4018A97A))[0]
    # v0.49: no pool image on the emulator's +Drive, as on a unit nothing was sent to: the
    # ColdFire's own start-up decides (FLEX's buffers are on once it is over); waited for here,
    # before any note (v1.20: with a voice sounding a period takes seconds)
    c.periods(1)
    for n in range(800):
        if c.long(lay["rt_on"]):
            break
        c.periods(2)
    rep["setup"].append(("start-up over with no pool image (the firmware's own state)", "waited"))
    rep["numbers"]["startup"] = {"rt_on": c.long(lay["rt_on"]), "smp_dir_ok": c.long(lay["smp_dir_ok"]),
                                 "periods_waited": 2 * n}
    # v1.20 (the sibling firmware's kit-write fault, 2026-12-26): track 1 plays a note on its stock
    # machine first, so its voice holds that sound's kit words; stock's machine change must make the
    # next note copy the kit again (it clears the voice's sound pointer), or the first FLEX note, BUF
    # never touched, plays another buffer (link 5). The control, --break stalekit, puts the pointer back
    if not a.pool and not a.restart:
        held(16, True); tap(24 + T + 1); held(16, False)
        kb = c.read(KB_ON, 1)[0]
        if not kb:
            tap(18)
        # as many notes as there are voices, then on until the track has held every voice it is given: the FLEX note
        # may get any of them (2026-12-26: one note held voice 0 only, FLEX got voice 4, and stalekit undid nothing)
        ptr0 = {}
        for k in range(24):
            held(33, True, 6)
            own = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
            new = {v for v in range(16) if own[v] == T} - set(ptr0)
            for v in range(16):
                if own[v] == T:
                    ptr0[v] = c.long(VOICE_SOUND + 4 * v)
            held(33, False, 6)
            if k >= 15 and not new:
                break
        rep["numbers"]["stock_notes"] = k + 1
        if not kb:
            tap(18)
        link("0a. v1.20: track 1 played a note on its stock machine (a voice holds its kit)",
             any(ptr0.values()), f"voices {sorted(ptr0)}")
    c.call(lay["smp_machine_commit"], owner + 0xF4, T, FLEX, 1, 1)
    if not a.pool and not a.restart:
        ptr1 = {v: c.long(VOICE_SOUND + 4 * v) for v in ptr0}
        rep["numbers"]["voice_sound"] = {"before": ptr0, "after": ptr1}
        if a.brk == "stalekit":
            for v, x in ptr0.items():
                c.poke(VOICE_SOUND + 4 * v, struct.pack(">I", x))
    rep["setup"].append(("track 1 FLEX", "direct: smp_machine_commit (the UI's commit path)"))
    if a.pool:                                                   # v0.55: track 2 ONESHOT, from the start
        c.call(lay["smp_machine_commit"], owner + 0xF4, 2, 8, 1, 1)
        rep["setup"].append(("track 2 ONESHOT", "direct: smp_machine_commit"))
    pat = c.long(SEQ_PATTERN)
    c.poke(pat + PAT_LENGTH, struct.pack(">H", 4))
    c.call(lay["fx_set"], T, 0, 0)                               # v0.51: the track's own (FX_SRC, FX_RLEN)
    c.call(lay["fx_set"], T, 2, 1)
    rep["setup"].append(("pattern 4 steps; the track's SRC IN and R.LEN 1 step (fx_set)", "direct: written"))
    c.input = (lambda b: (chirp(b)[0], chirp_right(b))) if a.stereo else chirp
    c.periods(4, label="settle")
    if not link("0. track 1 is FLEX", c.read(snd + 0xDE, 1)[0] == FLEX, f"type {c.read(snd + 0xDE, 1)[0]}"):
        return finish()
    # v0.54 (owner): a switch to FLEX puts the track's trig LEN (TRIG page 1; the pattern's byte at
    # +1153 + 1701 x track, stock's setter 0x4004eecc) at INF, 127; another track keeps stock's 1/16, 14
    tl = c.read(pat + 1153 + 1701 * T, 1)[0]
    tl0 = c.read(pat + 1153, 1)[0]
    link("0b. v0.54: switching to FLEX sets the track's trig LEN to INF (127); track 0 (not switched) keeps its own",
         tl == 127 and tl0 != 127, f"track {T} {tl}, track 0 {tl0}")
    held(16, True)
    tap(24 + T + 1)                                              # [TRK] + [TRIG 2]: track 1
    held(16, False)
    c.periods(4)
    rep["setup"].append(("track 1 active", "UI: [TRK] + [TRIG 2]"))
    held(17, True); held(49, True); held(49, False); held(17, False)
    rep["setup"].append(("the FLEX REC panel", "UI: FUNC + VOICE"))
    link("1a. the FLEX REC panel is up", c.call(lay["bn_active"])[0] & 0xFF, f"bn_active {c.call(lay['bn_active'])[0]}")
    if a.brk != "notrig":
        tap(25)                                                  # [TRIG 1]
        rep["setup"].append(("a one-shot recorder trig on step 1", "UI: [TRIG 1]"))
    table = pat + PAT_LOCK_TABLE
    tv = c.call(lay["rt_trig_get"], table, T, 0)[0] & 0xFFFF
    link("1b. [TRIG 1] put a one-shot recorder trig on step 1 (the lock store: 2)", tv == 2, f"rt_trig_get {tv}")
    bufv = c.call(lay["rt_buf_of"], T)[0]
    link("1c. a fresh FLEX track is on BUF 01", bufv == 0, f"rt_buf_of {bufv}")
    if a.restart:
        return restart(c, lay, rep, link, finish, tap, table, SM, D)

    # v0.50: knob G is GAIN, a dB a detent; back to 0. (v1.20: knob C, BUF, is turned after the first
    # note, link 1e below: turned before it, its push would hide a voice still on the old kit word)
    def turn(enc, delta, n):
        for _ in range(n):
            c.machine.pc = P.encoder(c.machine.m, c.panel.profile, enc, delta)
            c.periods(2)

    def bufword():
        return struct.unpack(">H", c.read(snd + 20 + 2 * 35, 2))[0] >> 8
    turn(6, 1, 3)
    g_up = c.long(lay["rec_gain"])
    turn(6, -1, 3)
    g_back = c.long(lay["rec_gain"])
    fx_g = c.call(lay["fx_get"], T, 3)[0]
    link("1f. v0.50: knob G is GAIN (+3 after three detents, back to 0; v0.51: kept in the track's sound)",
         g_up == 3 and g_back == 0 and fx_g == 0, f"rec_gain {g_up}, back {g_back}; the sound's {fx_g}")
    # v1.23 (owner): FUNC + D goes 16, 32 .. 128, MAX (0): one bar a turn message, whatever its count (+3 and -3
    # here, a quick turn), none skipped; up from MAX and down from 16 stay. Without FUNC, a step a detent as before
    rl0 = c.call(lay["fx_get"], T, 2)[0]

    def rlen_walk(start, delta, n):
        c.call(lay["fx_set"], T, 2, start)
        seen = []
        for _ in range(n):
            turn(3, delta, 1)
            seen.append(c.call(lay["fx_get"], T, 2)[0])
        return seen
    held(17, True)
    rl_up = rlen_walk(20, 3, 9)
    rl_dn = rlen_walk(0, -3, 9)
    rl_16 = rlen_walk(20, -1, 1)
    held(17, False)
    rl_1 = rlen_walk(0, 1, 1)
    c.call(lay["fx_set"], T, 2, rl0)
    link("1g. v1.23: FUNC + D: R.LEN a bar a turn message, 20 -> 32 .. 128 -> MAX and stays, MAX -> 128 .. 16 and stays, "
         "20 -> 16; D alone a step",
         rl_up == [32, 48, 64, 80, 96, 112, 128, 0, 0] and rl_dn == [128, 112, 96, 80, 64, 48, 32, 16, 16]
         and rl_16 == [16] and rl_1 == [1], f"up {rl_up}; down {rl_dn}; 20 -> {rl_16}; alone {rl_1}")
    if a.stereo:
        turn(1, 1, 16)                                           # knob B: L+R, L, R, STEREO, and it stops there
        ch = c.call(lay["fx_get"], T, 1)[0]
        if not link("1s. v1.21: knob B puts the track's CHAN on STEREO", ch == SM.CHAN_STEREO, f"CHAN {ch}"):
            return finish()
    tap(12)                                                      # NO: the panel closed
    link("1d. NO closes FLEX REC", c.long(lay["rec_overlay"]) == 0, f"rec_overlay {c.long(lay['rec_overlay'])}")
    # the firmware plans a buffer's room every 150 frames (100 ms; rt_poll): this script's own turns had always
    # taken longer than that before PLAY, until v1.20 moved BUF's past the first note. The plan before and after
    # (v1.21, --stereo: and the plan is the stereo one, twice the bytes: CHAN turned after a mono plan of one step leaves
    # room for 4,480 frames, under the 4,800 a take needs, so a trig before the next plan is refused NO ROOM, 2026-12-27)
    bpm_ = struct.unpack(">H", c.read(0x80005E60 + 2 * 108, 2))[0] or 14400
    least = 4 * (86400000 // bpm_) if a.stereo else 1
    plan = [(c.long(lay["rt_nx_need"]), c.long(lay["rt_nx_room"]))]
    for _ in range(100):
        if plan[-1][0] >= least and plan[-1][1]:
            break
        c.periods(4)
        plan.append((c.long(lay["rt_nx_need"]), c.long(lay["rt_nx_room"])))
    rep["numbers"]["plan"] = {"at_first": plan[0], "periods_waited": 4 * (len(plan) - 1), "then": plan[-1]}
    link("1h. buffer 1's room is planned within 160 frames of here (rt_poll's own 150)", plan[-1][0] >= least and plan[-1][1] > 0 and len(plan) <= 41,
         f"need, room {plan[0]} at first, {plan[-1]} after {4 * (len(plan) - 1)} periods")
    fired0 = c.long(lay["rt_fired"])
    tap(20)                                                      # PLAY
    rep["setup"].append(("PLAY", "UI"))
    rec_at = end_at = fired_at = None
    t0 = shown = time.perf_counter()
    c.phase = "playing: waiting for the take"
    for n in range(320):
        if not c.period():
            break
        if fired_at is None and c.long(lay["rt_fired"]) != fired0:
            fired_at = n
        st = c.last_status[0]
        if rec_at is None and st & 0xFF00 == 0x5A00 and st & 3 == 2:
            rec_at = n
            # v0.51: the settings changed while the take runs (as a pattern change to one whose FLEX
            # track holds others would): R.LEN 3, SRC MAIN. The take keeps its own (4b, 4d)
            c.call(lay["fx_set"], T, 2, 3)
            c.call(lay["fx_set"], T, 0, 1)
        if rec_at is not None and end_at is None and not (st & 0xFF00 == 0x5A00 and st & 3 == 2):
            end_at = n
            break
        now = time.perf_counter()
        if now - shown >= 60:
            shown = now
            print(f"  [take] period {n + 1}/320, {(n + 1) / 1.5:.0f} ms of audio, {now - t0:.0f} s, step "
                  f"{c.read(TRACK_CUR + T, 1)[0]}, fired {fired_at}, recording {rec_at}, status {c.last_status[:2]}", flush=True)
        if fired_at is None and n > 120:
            break
    rep["numbers"]["fire"] = {"fired_at": fired_at, "rt_fired": c.long(lay["rt_fired"]), "rec_at": rec_at,
                              "end_at": end_at, "status": c.last_status[:4], "refused": c.long(lay["rt_refused"]),
                              "why": c.long(lay["rt_why"])}
    if not link("2. the step fired the trig (rt_fired)", fired_at is not None,
                f"after {fired_at} periods; refused {c.long(lay['rt_refused'])} (why {c.long(lay['rt_why'])})"):
        return finish()
    if not link("3. the DSP recorded (status recording, then done)", rec_at is not None and end_at is not None,
                f"recording from period {rec_at} to {end_at}; status {c.last_status[:4]}"):
        return finish()
    c.periods(4)
    ents = [[c.dsp_word(D.SMP_POOL_DDR + SM.BUF_DIR + 12 * k + 4 * j) for j in range(3)] for k in range(SM.BUF_HALVES)]
    e0 = ents[0]
    rep["numbers"]["buffers"] = {"entries": {k: e for k, e in enumerate(ents) if e[0] or e[1]}}
    if not link("4a. buffer 1's directory entry holds the take (address, frames)", e0[0] and e0[1],
                f"entry {e0}; others {[(k, e) for k, e in enumerate(ents) if k and (e[0] or e[1])]}"):
        return finish()
    addr, frames = e0[0], e0[1]

    def frames_at(off, n, side=0):
        out = []
        if a.stereo:                                             # a frame a word: L low, R high
            for i in range(off, off + n):
                h = (c.dsp_word(addr + 4 * i) >> 16 * side) & 0xFFFF
                out.append(((h ^ 0x8000) - 0x8000) / 32768.0)
            return out
        for i in range(off, off + n, 2):
            w = c.dsp_word(addr + 2 * i)
            for h in (w & 0xFFFF, w >> 16):
                out.append(((h ^ 0x8000) - 0x8000) / 32768.0)
        return out[:n]
    take = frames_at(0, frames)
    src = []
    for b in range(600):
        src += chirp(b)[0]
    lag, corr = best_match(take[1024:3072], src, range(0, 600 * 32 - 2048))
    rep["numbers"]["take_vs_input"] = {"frames": frames, "lag": lag, "corr": corr}
    link("4b. the take is the input", corr > 0.99, f"{frames} frames, corr {corr:.4f} at input sample {lag}")
    take_r = []
    if a.stereo:
        take_r = frames_at(0, frames, 1)
        src_r = [x for b in range(600) for x in (chirp(b)[0] if a.brk == "crossed" else chirp_right(b))]
        lag_r, corr_r = best_match(take_r[1024:3072], src_r, range(0, 600 * 32 - 2048))
        rep["numbers"]["take_vs_input_right"] = {"lag": lag_r, "corr": corr_r, "entry": e0}
        if not link("4s. v1.21: the take is marked stereo and its right side is IN's right, at the left's place",
                    bool(e0[2] & SM.BUF_STEREO) and corr_r > 0.99 and lag_r == lag,
                    f"entry word {e0[2]:#x}, corr {corr_r:.4f} at {lag_r}, the left's {lag}"):
            return finish()
    tv = c.call(lay["rt_trig_get"], table, T, 0)[0] & 0xFFFF
    link("4c. the one-shot is spent (3)", tv == 3, f"rt_trig_get {tv}")
    bpm120 = struct.unpack(">H", c.read(0x80005E60 + 2 * 108, 2))[0] or 14400
    one = 86400000 // bpm120
    link("4d. v0.51: settings changed mid-take (R.LEN 3, SRC MAIN): the take keeps its own R.LEN (one step) "
         "and SRC (4b)", abs(frames - one) <= 64, f"{frames} frames, one step {one}")

    if a.pool:
        return pool(c, a, lay, rep, link, finish, held, tap, key, P, owner, kit, take, SM)
    # the note: KEYBOARD on (a tap toggles it), [TRIG 9] held; the voice's buffer read right
    # after our voices render (ping.asm's entry), before the stock chain clears it
    mid = {}

    def at_mid(r, cc):
        mid["bufs"] = [cc.M.m2.floats(r.state, cc.M.m2.word(r.state, cc.M.V.TRACK_BUFFERS + 4 * v), 32) for v in range(16)]
        mid["notes"] = cc.M.m2.floats(r.state, NOTE_CELLS, 16)   # each voice's note as the DSP reads it
        if a.stereo:
            mid["right"] = [cc.M.m2.floats(r.state, ST.RBLK + 128 * q, 32) for q in range(ST.SLOTS)]   # a stereo place's right side
    c.taps[c.M.dsp.PING_SW] = at_mid
    if a.brk in ("nosamp", "wrongbuf"):
        def fil(fr):
            b = bytearray(fr)
            vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
            for v in range(16):
                if vt[v] != T:
                    continue
                o = 168 + 2 * SLOT_SAMP + 146 * v
                w = struct.unpack(">H", bytes(b[o:o + 2]))[0]
                b[o:o + 2] = struct.pack(">H", 0 if a.brk == "nosamp" else (w + 0x200) & 0xFFFF)
            return bytes(b)
        c.frame_filter = fil
    if not c.read(KB_ON, 1)[0]:
        tap(18)
    rep["setup"].append(("a note", "UI: KEYBOARD, [TRIG 9] held"))
    rep["numbers"]["keyboard"] = c.read(KB_ON, 1)[0]
    c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(33))
    # track 1 can hold more than one voice (the sequencer's earlier note on step 1 keeps one,
    # releasing): every one of track 1's voices is read, block by block, and the note's is the
    # one that sounds (v0.49: reading only the first gave silence, the released voice's)
    fw, per, notes, tunes, sel = [], {}, {}, {}, set()
    rights = {}
    c.phase = "the note"
    for n in range(60):
        if not c.period():
            break
        vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
        vs = [v for v in range(16) if vt[v] == T]
        for v in vs:
            fw.append(struct.unpack(">H", c.read(CF_FRAME + 168 + 2 * SLOT_SAMP + 146 * v, 2))[0])
            if fw[-1] == SM.BUF_SAMP0 << 8:
                sel.add(v)
            if "bufs" in mid:
                per.setdefault(v, []).append(mid["bufs"][v])
                if a.stereo:
                    rights.setdefault(v, []).append(mid["right"])
            if "notes" in mid:
                notes[v] = mid["notes"][v]
            tunes[v] = struct.unpack(">H", c.read(OUT + 2 * (17 + 101 * v + SLOT_TUNE), 2))[0]
    # (v1.20: the voice whose frame selects the buffer; the loudest was the stock machine's earlier note, 0a, whose buffer is
    # read here before its AMP envelope. With none selecting it, the loudest as before: link 5 says so)
    note_v = max({v: b for v, b in per.items() if v in sel} or per, key=lambda v: max(abs(x) for blk in per[v] for x in blk), default=None)
    outs = per.get(note_v, [])
    rep["numbers"]["voices"] = {v: max(abs(x) for blk in b for x in blk) for v, b in per.items()}
    c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(33))
    c.periods(2)
    out = [x for blk in outs for x in blk]
    peak = max((abs(x) for x in out), default=0.0)
    want = SM.BUF_SAMP0 << 8
    rep["numbers"]["note"] = {"frame_samp": sorted(set(fw)), "peak": peak, "want_samp": want}
    link("5. the frame selects buffer 1 on track 1's voice (SAMP 129)", want in fw,
         f"SAMP words {sorted(hex(x) for x in set(fw))}, want {want:#x}")
    if not a.pool and not a.restart:
        link("5b. the FLEX note's voice is one that held the stock machine's kit", note_v in ptr0,
             f"voice {note_v}, held {sorted(ptr0)} after {rep['numbers'].get('stock_notes')} notes")
    link("6. the DSP renders the FLEX voice", peak > 0.001, f"peak {peak:.4f} over {len(outs)} blocks (voice {note_v}; track 1's voices' peaks "
         f"{ {v: round(p, 4) for v, p in rep['numbers']['voices'].items()} })")
    if peak > 0.001:
        # v0.49: the take at the note's pitch, from STRT 0. The DSP's rate is PERC's,
        # 2^((note - 60 + TUNE) / 12) (sampler/program.py), with the note the DSP read for the
        # voice and TUNE the word the frame's smoother gave it; the test's KEYBOARD key plays
        # C1 (24), so the take sounds three octaves down. (Before, rate 1 was assumed: corr 0.04.)
        start = next(i for i, x in enumerate(out) if abs(x) > 1e-4)
        note = notes.get(note_v)
        tw = tunes.get(note_v, 0x4000)
        tune = max(0, min(120, (tw >> 8) - 4)) - 60
        rate = 2.0 ** ((note - 60 + tune) / 12.0) if note is not None else None
        seg = out[start + 32:start + 32 + 1536]
        best = (None, -2.0)
        if rate:
            for lag8 in range(0, 8 * 32 + 1):                  # the head at 0 .. 32 frames, in 1/8
                f0 = lag8 / 8.0 + 32 * rate
                ref = []
                for i in range(len(seg)):
                    x = f0 + i * rate
                    k = int(x)
                    if k + 1 >= len(take):
                        break
                    ref.append(take[k] + (take[k + 1] - take[k]) * (x - k))
                n = len(ref)
                if n < 256:
                    continue
                a_, b_ = seg[:n], ref
                num = sum(p * q for p, q in zip(a_, b_))
                den = math.sqrt(sum(p * p for p in a_) * sum(q * q for q in b_)) or 1.0
                if num / den > best[1]:
                    best = (lag8 / 8.0, num / den)
        lag, corr = best
        rep["numbers"]["audio"] = {"note": note, "tune_word": tw, "tune": tune, "rate": rate, "lag": lag, "corr": corr,
                                   "start": start, "render": [round(x, 5) for x in out],
                                   "take": [round(x, 5) for x in take[:4096]]}
        link("7. the render is the take at the note's pitch, from its start", rate is not None and corr > 0.95
             and lag is not None and lag <= 8, f"note {note}, TUNE {tune:+d}: rate {rate}; corr {corr:.4f} with the "
             f"head {lag} frames in")
        if a.stereo and rate and lag is not None:
            # the right side: in the stereo place this voice holds (four places, not one a voice: the one that sounds), the
            # take's right frames at the very position the left was found at; and not the left's
            blks = rights.get(note_v, [])
            sums = [sum(abs(x) for q in blks for x in q[pl]) for pl in range(ST.SLOTS)]
            pl = max(range(ST.SLOTS), key=lambda q: sums[q])
            seg_r = [x for q in blks for x in q[pl]][start + 32:start + 32 + 1536]

            def at_left(side):
                ref = []
                for i in range(len(seg_r)):
                    x = lag + 32 * rate + i * rate
                    k = int(x)
                    if k + 1 >= len(side):
                        break
                    ref.append(side[k] + (side[k + 1] - side[k]) * (x - k))
                n_ = len(ref)
                den_ = math.sqrt(sum(q * q for q in seg_r[:n_]) * sum(q * q for q in ref)) or 1.0
                return sum(p_ * q for p_, q in zip(seg_r[:n_], ref)) / den_
            cr, cl = at_left(take_r), at_left(take)
            rep["numbers"]["audio_right"] = {"place": pl, "sums": sums, "corr_right": cr, "corr_left": cl}
            link("7s. v1.21: the note's right side is the take's right, in step with its left, and is not the left",
                 cr > 0.95 and cl < 0.5, f"stereo place {pl} {[round(x, 2) for x in sums]}, corr {cr:.4f} with the right, {cl:.4f} with the left")
    if a.stereo:
        return finish()
    # v0.51 (owner; Error Kit: "how do I delete a buffer?"): FUNC + NO on REC SETUP asks CLEAR BUF
    # 01?; NO leaves the take; FUNC + NO, YES empties buffer 1: the voice's SAMP goes OFF and a
    # note on the track plays nothing from it
    held(17, True); held(49, True); held(49, False); held(17, False)   # FUNC + VOICE: FLEX REC
    # v0.50 (impbox: "BUF can't be set"): knob C turns BUF, four detents a buffer, through the knob's
    # own path (the sound's slot 35 at sound + 20 + 2 x 35, where rt_buf_of reads it); back to 01
    turn(2, 1, 4)
    b_up, w_up = c.call(lay["rt_buf_of"], T)[0], bufword()
    turn(2, -1, 4)
    b_back = c.call(lay["rt_buf_of"], T)[0]
    link("1e. v0.50: knob C turns BUF (01 -> 02 in four detents, the sound's slot 35 with it; back to 01)",
         b_up == 1 and w_up != 0 and b_back == 0, f"rt_buf_of {b_up} (slot 35 {w_up}), back {b_back}")
    tap(15)                                                      # RIGHT: REC SETUP
    rb0 = c.long(lay["rt_rbytes"])
    held(17, True); tap(12); held(17, False)                     # FUNC + NO
    ask = c.long(lay["bn_clear_ask"])
    c.panel.screen("v051_clear_ask")
    tap(12)                                                      # NO: left as it was
    rb_no = c.long(lay["rt_rbytes"])
    link("9a. v0.51: FUNC + NO on REC SETUP asks CLEAR BUF 01?, NO keeps the take",
         rb0 != 0 and ask == 1 and c.long(lay["bn_clear_ask"]) == 0 and rb_no == rb0
         and c.long(lay["rec_overlay"]) != 0, f"bytes {rb0}, asked {ask}, after NO {rb_no}, panel {c.long(lay['rec_overlay'])}")
    held(17, True); tap(12); held(17, False)                     # FUNC + NO again
    tap(12 if a.brk == "noclear" else 10)                        # YES (the negative control: NO)
    c.panel.screen("v051_cleared")
    rb_yes = c.long(lay["rt_rbytes"])
    samp = c.call(lay["rt_bounce_samp"], T)[0]
    link("9b. .. YES empties it: no take, the track's SAMP OFF (rt_bounce_samp 0)",
         rb_yes == 0 and samp == 0 and c.long(lay["bn_cleared"]) == 1, f"bytes {rb_yes}, SAMP {samp}, "
         f"bn_cleared {c.long(lay['bn_cleared'])}")
    tap(12)                                                      # NO: the panel closed
    c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(33))
    fw2 = []
    for n in range(20):
        if not c.period():
            break
        vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
        fw2 += [struct.unpack(">H", c.read(CF_FRAME + 168 + 2 * SLOT_SAMP + 146 * v, 2))[0] for v in range(16) if vt[v] == T]
    c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(33))
    c.periods(2)
    link("9c. .. a note on the track no longer selects buffer 1", fw2 and SM.BUF_SAMP0 << 8 not in fw2,
         f"SAMP words {sorted(hex(x) for x in set(fw2))}")
    # v0.50: the SYN page's BUF (knob D, record 244) pushed and turned: what the stock knob path writes
    # is what rt_buf_of reads (v0.44..v0.49 read slot 49 instead)
    w0 = struct.unpack(">H", c.read(snd + 20 + 2 * 35, 2))[0] >> 8
    c.panel.push_and_turn(3, 1, times=30)
    c.periods(3)
    w1 = struct.unpack(">H", c.read(snd + 20 + 2 * 35, 2))[0] >> 8
    b1 = c.call(lay["rt_buf_of"], T)[0]
    want = c.call(lay["rt_buf_value"], w1)[0]
    link("8. v0.50: the SYN page's BUF knob moves the buffer FLEX records and plays (rt_buf_of follows "
         "the knob's slot 35)", w1 != w0 and b1 == want and b1 != 0, f"slot 35 {w0} -> {w1}, rt_buf_of {b1}, want {want}")
    # v0.54 (owner: BUF's detents are right, but the knob should not show it moving through them): the
    # word is always a buffer's own value, lo + ceil(b x span / 8) of record 244 (0..100), never one
    # in between, so the knob drawn from it jumps buffer to buffer
    span = 101
    link("8b. v0.54: the SYN page's BUF knob sits on its buffer's own value (the knob drawn moves only "
         "with the buffer)", w1 == (b1 * span + 7) // 8, f"slot 35 {w1}, buffer {b1 + 1}, its value {(b1 * span + 7) // 8}")
    # v0.54 (owner: BUF doesn't show its number when p-locked and highlighted): [TRIG 1] held, BUF
    # locked by a turn in GRID RECORD (outside it the turn moves the track's own BUF, no lock); once the turn's second has passed (smp_knob_at set back 2 s) the highlighted
    # cell still shows the number in the label's place, not the label BUF it shows unlocked.
    # (last: the lock stays on step 1)
    def lit():
        f = c.panel.capture.frames
        return set(c.panel.panel.lit(bytes(f[-1]))) if f else set()

    def aged():
        c.poke(lay["smp_knob_at"], struct.pack(">I", (c.long(A(0x4058E8D4)) - 3000) & 0xFFFFFFFF))
        c.periods(6)
    tap(19)                                                      # GRID RECORD: a held trig takes locks
    held(25, True)
    c.panel.push_and_turn(3, 1, times=8)
    c.periods(3)
    aged()
    c.panel.screen("v054_buf_locked")
    lit_l = lit()
    held(25, False)
    aged()
    c.panel.screen("v054_buf_unlocked")
    lit_u = lit()
    tap(19)
    cell = {(x, y) for x in range(99, 124) for y in range(31, 38)}   # BUF's label line (128 x 64)
    inv = len(cell & lit_l) * 2 > len(cell)                          # highlighted: the cell's ground lit
    shown_l = {q for q in cell if q not in lit_l}                    # the inverted cell: its text unlit
    shown_u = {q for q in cell if q in lit_u}
    link("8c. v0.54: a p-locked BUF, highlighted, keeps its number in the label's place (not BUF)",
         inv and shown_l and shown_u and shown_l != shown_u, f"highlighted {inv}, label pixels locked "
         f"{len(shown_l)}, unlocked {len(shown_u)}, differing {len(shown_l ^ shown_u)}")
    # v0.53 (NiKo: a BUF lock on a playback trig was ignored, the voice played the track's BUF):
    # every buffer given a take (their sizes poked: which buffer the voice is sent is what is
    # tested), STOP and PLAY replay step 1, whose BUF 8c locked to another buffer than the
    # track's: its voice is sent a buffer, and not the track's
    bt = c.call(lay["rt_buf_of"], T)[0]
    c.poke(lay["rt_rbytes"], struct.pack(">16I", *([4096] * 16)))
    c.poke(lay["rt_play"], b"\x00" * 8)
    c.poke(lay["rt_on"], struct.pack(">i", 1))
    bufw = {(SM.BUF_SAMP0 + 2 * b) << 8: b for b in range(8)}
    tap(21)                                                      # STOP
    c.periods(4)
    c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(20))   # PLAY: step 1 again
    fw3 = []
    for n in range(40):
        if n == 3:
            c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(20))
        if not c.period():
            break
        vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
        fw3 += [struct.unpack(">H", c.read(CF_FRAME + 168 + 2 * SLOT_SAMP + 146 * v, 2))[0] for v in range(16) if vt[v] == T]
    got = sorted({bufw[w] + 1 for w in fw3 if w in bufw})
    link("8d. v0.53: step 1's BUF lock is the buffer its voice plays (not the track's BUF)",
         any(b != bt + 1 for b in got), f"track BUF {bt + 1}, buffers sent {got}")
    # (v0.51: TUNE's knob, a detent 0.01 and FUNC + turn 12.00, is stock's own on record 238 and unchanged;
    # this harness's encoder pulses do not reach a stock page's knob here, 8 pulses after SRC left the word as
    # it was, so TUNE's new display is checked in emu_rectext.py, its knob in the gate's functurn step)
    return finish()


def restart(c, lay, rep, link, finish, tap, table, SM, D):
    """v0.87 (QA E, 2026-12-05): flex-ot's restart on the side that writes. Ordinary recorder trigs on
    steps 1 and 2 (the one-shot on step 1 made ordinary), R.LEN 2 steps, the pattern 4: step 1 starts a
    take, step 2's trig starts it again in the same place (rt_trig's restart, CMD_NOW with a new
    sequence number while the DSP records). R0 the buffer's room is planned before PLAY; R1 both fired, none refused; R2 the DSP recorded on through
    the restart and finished once, after it; R3 the entry holds two steps (the restarted take's
    length); R4 the take is the input from the restart (not from step 1), whole: its start and its end
    match the input at one lag. Negative controls, measured 2026-12-05: flex-ot at e6fe5579 (the DSP's
    status echo decided whether a take was a buffer's; another command's echo mid-take made it a manual
    one) fails at R1, the second trig refused "a manual take's turn" (why 2); v0.49..v0.86 refuse a trig
    into a running take outright and fail at R1 too."""
    T = 1
    c.call(lay["sl_lock_set"], table, T, 0, 2, 1)
    c.call(lay["sl_lock_set"], table, T, 1, 2, 1)
    c.call(lay["fx_set"], T, 2, 2)
    rep["setup"].append(("recorder trigs on steps 1 and 2, R.LEN 2", "direct: sl_lock_set, fx_set"))
    tap(12)                                                      # NO: the panel closed
    # rt_poll plans a buffer's room every 150 frames (link 1h's note): a trig before the first plan is refused NO ROOM
    # (why 3; 2026-12-27, 1.20-t1: PLAY came 40 periods on, and step 1's trig found no plan yet)
    plan = [(c.long(lay["rt_nx_need"]), c.long(lay["rt_nx_room"]))]
    c.periods(40)
    plan.append((c.long(lay["rt_nx_need"]), c.long(lay["rt_nx_room"])))
    while not (plan[-1][0] and plan[-1][1]) and len(plan) < 40:
        c.periods(4)
        plan.append((c.long(lay["rt_nx_need"]), c.long(lay["rt_nx_room"])))
    waited = 40 + 4 * (len(plan) - 2)
    rep["numbers"]["plan"] = {"at_first": plan[0], "at_40": plan[1], "periods_waited": waited, "then": plan[-1]}
    if not link("R0. buffer 1's room is planned within 160 frames of here (rt_poll's own 150)", plan[-1][1] > 0 and waited <= 160,
                f"need, room {plan[0]} at first, {plan[1]} after 40 periods, {plan[-1]} after {waited}"):
        return finish()
    fired0, ref0 = c.long(lay["rt_fired"]), c.long(lay["rt_refused"])
    tap(20)                                                      # PLAY
    fires, rec, trace = [], [], []
    ended = None
    for n in range(900):
        if not c.period():
            break
        f = c.long(lay["rt_fired"]) - fired0
        if f > len(fires):
            fires.append(c.blocks)
        st = c.last_status[0]
        recording = st & 0xFF00 == 0x5A00 and st & 3 == 2
        rec.append(recording)
        if n < 600 and (n % 8 == 0 or f > len(fires) - 1):
            trace.append((c.blocks, f"{st:#06x}", f"{c.last_status[1]:#06x}", c.long(lay["rt_manual"]),
                          c.long(lay["rt_refused"]) - ref0))
        if len(fires) >= 2 and not recording and any(rec):
            ended = c.blocks
            break
    tap(21)                                                      # STOP
    c.periods(4)
    refused = c.long(lay["rt_refused"]) - ref0
    rep["numbers"]["restart"] = {"fires": fires, "ended": ended, "refused": refused, "why": c.long(lay["rt_why"]), "trace": trace}
    if not link("R1. both trigs fired, none refused (the second into the running take)", len(fires) >= 2 and refused == 0,
                f"fired at blocks {fires}, refused {refused} (why {c.long(lay['rt_why'])})"):
        return finish()
    first = rec.index(True) if True in rec else None
    gaps = sum(1 for i in range(1, len(rec)) if rec[i - 1] and not rec[i]) if first is not None else -1
    bpm120 = struct.unpack(">H", c.read(0x80005E60 + 2 * 108, 2))[0] or 14400
    one = 86400000 // bpm120
    if not link("R2. the DSP recorded on through the restart and finished once, after it",
                first is not None and gaps == 1 and ended is not None and 32 * (ended - fires[1]) >= 2 * one - 2048,
                f"recording from period {first}, stops {gaps}, ended block {ended}, restart block {fires[1]}"):
        return finish()
    e0 = [c.dsp_word(D.SMP_POOL_DDR + SM.BUF_DIR + 4 * j) for j in range(3)]
    addr, frames = e0[0], e0[1]
    if not link("R3. buffer 1's entry holds the restarted take: two steps", addr and abs(frames - 2 * one) <= 64,
                f"entry {e0}, two steps {2 * one}"):
        return finish()

    def frames_at(off, n):
        out = []
        for i in range(off, off + n, 2):
            w = c.dsp_word(addr + 2 * i)
            for h in (w & 0xFFFF, w >> 16):
                out.append(((h ^ 0x8000) - 0x8000) / 32768.0)
        return out[:n]
    take = frames_at(0, frames)
    src = []
    for b in range(ended + 8):
        src += chirp(b)[0]
    lo = max(0, 32 * fires[0] - 4096)
    l1, c1 = best_match(take[256:2304], src, range(lo, 32 * ended))
    l2, c2 = best_match(take[frames - 2304:frames - 256], src, range(lo, 32 * ended))
    start, end = l1 - 256, l2 - (frames - 2304)
    rep["numbers"]["restart"].update({"start": start, "end": end, "corr": [c1, c2]})
    link("R4. the take is the input from the restart, whole (its start and its end at one lag)",
         c1 > 0.99 and c2 > 0.99 and abs(start - end) <= 2 and abs(start - 32 * fires[1]) < one // 2
         and start - 32 * fires[0] > one // 2,
         f"start at input sample {start} (corr {c1:.4f}), end's lag {end} (corr {c2:.4f}); fires at samples "
         f"{[32 * f for f in fires]}, a step {one}")
    return finish()


def pool(c, a, lay, rep, link, finish, held, tap, key, P, owner, kit, take, SM):
    """v0.55 (owner: "add the recorded buffers (1-8) to the end of the project RAM list"): track 2
    ONESHOT (smp_machine_commit, at the start with track 1's FLEX), its SAMP B1 (buffer 1's code, BUF_SAMP0, as the knob or the list
    sets it: written into the sound here), a note on it: the frame sends its voice the buffer's
    playing half (P1), the DSP renders it (P2), and the render is the take at the note's pitch (P3).
    Negative control poolsamp: SAMP 127 (an empty slot) instead: fails at P1."""
    T2 = 2
    snd2 = kit + 52 + STRIDE * T2
    code = SM.BUF_SAMP0 if a.brk != "poolsamp" else 127
    c.poke(snd2 + 20 + 2 * SLOT_SAMP, struct.pack(">H", code << 8))
    rep["setup"].append(("track 2 ONESHOT, SAMP B1", "direct: smp_machine_commit; the sound's SAMP word"))
    held(16, True)
    tap(24 + T2 + 1)                                             # [TRK] + [TRIG 3]: track 2
    held(16, False)
    c.periods(4)
    if not link("P0. track 2 is ONESHOT on B1", c.read(snd2 + 0xDE, 1)[0] == 8 and
                struct.unpack(">H", c.read(snd2 + 20 + 2 * SLOT_SAMP, 2))[0] == code << 8,
                f"type {c.read(snd2 + 0xDE, 1)[0]}"):
        return finish()
    mid = {}

    def at_mid(r, cc):
        mid["bufs"] = [cc.M.m2.floats(r.state, cc.M.m2.word(r.state, cc.M.V.TRACK_BUFFERS + 4 * v), 32) for v in range(16)]
        mid["notes"] = cc.M.m2.floats(r.state, NOTE_CELLS, 16)
    c.taps[c.M.dsp.PING_SW] = at_mid
    if not c.read(KB_ON, 1)[0]:
        tap(18)
    c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(33))
    fw, per, notes, tunes, twords, nwords = [], {}, {}, {}, {}, {}
    c.phase = "the note on the ONESHOT track"
    for n in range(60):
        if not c.period():
            break
        vt = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
        for v in [v for v in range(16) if vt[v] == T2]:
            fw.append(struct.unpack(">H", c.read(CF_FRAME + 168 + 2 * SLOT_SAMP + 146 * v, 2))[0])
            if "bufs" in mid:
                per.setdefault(v, []).append(mid["bufs"][v])
                twords.setdefault(v, []).append(struct.unpack(">H", c.last_frame[168 + 2 * SLOT_TUNE + 146 * v:][:2])[0])
            if "notes" in mid:
                notes[v] = mid["notes"][v]
                nwords.setdefault(v, []).append(mid["notes"][v])
            tunes[v] = struct.unpack(">H", c.read(OUT + 2 * (17 + 101 * v + SLOT_TUNE), 2))[0]
    c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(33))
    c.periods(2)
    note_v = max(per, key=lambda v: max(abs(x) for blk in per[v] for x in blk), default=None)
    out = [x for blk in per.get(note_v, []) for x in blk]
    peak = max((abs(x) for x in out), default=0.0)
    want = SM.BUF_SAMP0 << 8
    rep["numbers"]["pool"] = {"frame_samp": sorted(set(fw)), "peak": peak}
    link("P1. the frame sends the ONESHOT voice buffer 1's playing half (SAMP 129)", want in fw,
         f"SAMP words {sorted(hex(x) for x in set(fw))}, want {want:#x}")
    link("P2. the DSP renders it", peak > 0.001, f"peak {peak:.4f} (voice {note_v})")
    if peak > 0.001:
        start = next(i for i, x in enumerate(out) if abs(x) > 1e-4)
        note = notes.get(note_v)
        # v1.17 (2026-12-24): the pitch is followed block by block, from the note the DSP read and the
        # TUNE word the frame gave the voice. The sound's own LFO moves TUNE (emulib/emacfix.py corrected
        # the emulator's halved products, which had hidden that), and the DSP follows its fraction every
        # block (v0.51). The key's note reaches the DSP a block after its trigger, so the first block
        # plays at the voice's last note (0 here). Before, one fixed rate was compared, from the last
        # block's note and TUNE's whole semitones: it passed on a false alignment of the take's sweep
        # (corr 0.975, 68 frames in; the voice's own position read from the DSP: from frame 0).
        words, ns = twords.get(note_v, []), nwords.get(note_v, [])
        lfo = [struct.unpack(">8H", c.read(snd2 + 20 + 2 * (1 + 8 * n), 16)) for n in range(3)]

        def fit(blockrate):
            """the render's 1,536 samples from 32 after its start, against the take read at these rates"""
            pos, x = [], 0.0
            for i in range(start, min(start + 32 + 1536, len(out))):
                pos.append(x)
                x += blockrate(i // 32)
            seg, pos = out[start + 32:start + 32 + 1536], pos[32:]
            best = (None, -2.0)
            for lag8 in range(0, 8 * 256 + 1, 4):              # the head 0 .. 256 frames in, in 1/2
                ref = []
                for q in pos:
                    k = int(q + lag8 / 8.0)
                    if k + 1 >= len(take):
                        break
                    ref.append(take[k] + (take[k + 1] - take[k]) * (q + lag8 / 8.0 - k))
                n = len(ref)
                if n < 256:
                    continue
                num = sum(p * q for p, q in zip(seg[:n], ref))
                den = math.sqrt(sum(p * p for p in seg[:n]) * sum(q * q for q in ref)) or 1.0
                if num / den > best[1]:
                    best = (lag8 / 8.0, num / den)
            return best

        def semis(w):
            return max(0.0, min(120.0, w / 256.0 - 4)) - 60
        lag, corr, late, fixed, off = None, -2.0, None, (None, -2.0), (None, 2.0)
        if ns and words:
            def at(xs, b):
                return xs[max(0, min(b, len(xs) - 1))]
            for d in (0, 1, 2):                                # the frame the DSP played it from: 0..2 blocks on
                got = fit(lambda b, d=d: 2.0 ** ((at(ns, b) - 60 + semis(at(words, b - d))) / 12.0))
                if got[1] > corr:
                    lag, corr, late = got[0], got[1], d
            fixed = fit(lambda b: 2.0 ** ((note - 60) / 12.0))   # (reported: the last note, TUNE at 0)
            # the check's own control, every run: a semitone up must not fit (measured 0.19 to 0.25)
            off = fit(lambda b, d=late: 2.0 ** ((at(ns, b) - 59 + semis(at(words, b - d))) / 12.0))
        span = (min(map(semis, words)), max(map(semis, words))) if words else (0.0, 0.0)
        rep["numbers"]["pool"].update({"note": note, "tune_words": words, "note_blocks": ns, "tune_span": span, "lag": lag, "corr": corr,
                                       "blocks_late": late, "fixed_pitch": fixed, "semitone_up": off, "lfo_slots": lfo,
                                       "notes": notes, "tunes": tunes, "start": start,
                                       "render": [round(x, 5) for x in out[:6000]],
                                       "take": [round(x, 5) for x in take[:6000]]})
        link("P3. the render is the take at the note's pitch, from its start (within 8 frames)",
             corr > 0.98 and lag is not None and lag <= 8 and off[1] < 0.8,
             f"note {ns[0] if ns else None} then {note}, TUNE {span[0]:+.2f} to {span[1]:+.2f} semitones over the note, followed block by block "
             f"({late} blocks late); corr {corr:.4f}, head {lag}; at a fixed pitch {fixed[1]:.4f}, a semitone up {off[1]:.4f}")
    mute_links(c, a, lay, rep, link, held, tap, key, P, T2)
    return finish()


def mute_links(c, a, lay, rep, link, held, tap, key, P, T2):
    """v0.57 (NiKo: "shouldn't it wait for the PLEN to cycle"; "you can't simply unmute them"):
    with a real take in buffer 1, FLEX track 1's MUTE SRC (SRC: track 2) holds track 2 muted only
    while track 1 PLAYS: not while it is silent (M1), while a note on it sounds (M2), and not
    past MS_HOLD after its release (M3). Negative control --break nohold (MUTE OFF): fails at M2."""
    tap(21)                                                      # STOP: no trig of the pattern's
    c.periods(4)
    c.call(lay["fx_set"], T, 0, 2 + T2)                          # FX_SRC: TRK of track 2
    c.call(lay["fx_set"], T, 6, 0 if a.brk == "nohold" else 1)   # FX_MUTE
    c.periods(500)                                               # every note released, MS_HOLD past
    m1 = (c.long(lay["ms_mask"]), c.long(lay["ms_playing_mask"]))
    link("M1. MUTE SRC ON, a take, track 1 silent: track 2 not muted", m1 == (0, 0),
         f"ms_mask {m1[0]:#x}, playing {m1[1]:#x}")
    held(16, True)
    tap(24 + T + 1)                                              # [TRK] + [TRIG 2]: track 1
    held(16, False)
    c.periods(4)
    if not c.read(KB_ON, 1)[0]:
        tap(18)
    masks = []

    def grab(tag, n):
        for _ in range(n):
            if not c.period():
                break
            fr = c.last_frame
            w = struct.unpack(">4H", fr[34:42])
            if any(w):
                masks.append((tag, c.long(lay["smp_periods"]), w))
    c.machine.pc = P.press(c.machine.m, c.panel.profile, *key(33))
    grab("press", 60)
    m2 = (c.long(lay["ms_mask"]), c.long(lay["ms_playing_mask"]))
    link("M2. a note on track 1 sounding its take: track 2 muted (ms_mask), track 1 playing",
         m2 == (1 << T2, 1 << T), f"ms_mask {m2[0]:#x}, playing {m2[1]:#x}")
    c.machine.pc = P.release(c.machine.m, c.panel.profile, *key(33))
    grab("release", 40)
    rep["numbers"]["trig_masks"] = masks[:40]
    print("  trig masks (34, 36, 38, 40):", masks[:20], flush=True)
    # (the FLEX voice's take loops on silently after the key, so its DSP play position never ends:
    # the play is the note's -- the frame's note-on and note-off trigger words, the voice's bit)
    c.periods(460)                                               # MS_HOLD (300) past the note-off
    m3 = (c.long(lay["ms_mask"]), c.long(lay["ms_playing_mask"]))
    vt3 = struct.unpack(">16I", c.read(SLOT_TRACK, 64))
    rep["numbers"]["m3_voices"] = {"tracks": vt3, "pos": struct.unpack(">16H", c.read(lay["smp_pos"], 32)),
                                   "pos_age": c.long(lay["smp_periods"]) - c.long(lay["smp_pos_at"]),
                                   "levels": [struct.unpack(">H", c.last_frame[116 + 2 * v:118 + 2 * v])[0]
                                              for v in range(16)]}
    link("M3. the note off (the key released), past MS_HOLD: track 2 heard again, MUTE still ON",
         m3 == (0, 0),
         f"ms_mask {m3[0]:#x}, playing {m3[1]:#x}, MUTE {c.call(lay['fx_get'], T, 6)[0]}; "
         f"{rep['numbers']['m3_voices']}")
    rep["numbers"]["mute"] = {"M1": m1, "M2": m2, "M3": m3}


if __name__ == "__main__":
    raise SystemExit(main())
