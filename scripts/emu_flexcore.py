"""v0.49 FLEX on the ColdFire (docs/flex-design.md; replaces v0.48's bouncegone). FLEX takes
BOUNCE's type 17, so an older project's BOUNCE track and recorder trigs are a FLEX track's now:
recorder trigs (the lock store's third kind, stored id 202) and a slide beside them go through SAVE
and LOAD byte for byte; the buffers are on with a directory (rt_poll); the sequencer playing over
the trigs fires the ordinary trig every pass and the one-shot once (then spent), each a buffer take
sent to the DSP (rt_gen, rt_fired), the FLEX voice then hearing its buffer (SAMP 129 + 2 b); ARM OFF
fires nothing; a manual recording's place keeps clear of the buffer's planned take; the LED
compose's site is ours (recorder trigs on the [TRIG] LEDs while FLEX REC is up); record 244 reads
BUF 01..08 on FLEX only; FUNC + VOICE on the FLEX track opens FLEX REC. Kept from rectrig/bouncegone:
SAMP never glides (v0.45), the RECORDER's CHAN knob and FILE NAME keys (v0.44), the Monomachine's
TUNE text and steps (v0.47). The take itself and its playback are emu_coupled_flex.py's (both
processors)."""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A  # noqa: E402  (docs/os112-port.md)

import argparse
import json
import os
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

from emulib.image import differences                           # noqa: E402
from emulib import bounded                                      # noqa: E402
from emulib.machine import Machine                             # noqa: E402

ISR, ISR_RTE = 0x40025E36, 0x40027BC6
SRC, STATE = 0x80003AF0, 0x8000DE60
OWNER, FRAMES, TEMPO_AT = 0x80005308, A(0x4058E8D4), 0x80005E60 + 216
KIT, SOUND_STRIDE = 0x800052A0, 1163
SYNC, UNDO, BITMAP_CLEAR = 0x4002549C, A(0x400DAF44), A(0x400DB052)
BUILD, APPLY = A(0x400D85E8), A(0x400DB092)
LOAD, SAVE, CLEAR = A(0x400DE51E), A(0x400DE718), 0x4003D14E
SEQ_PLAYING, SEQ_PATTERN, TRACK_CUR = A(0x42C5A918), A(0x42C5A9A0), A(0x42C5A984)
PAT_LENGTH, PAT_MODE = 122196, 122201
REC, RECS, INDEX, TABLE_BYTES = 258, 80, 20640, 22256 + 2048
LIST_BYTES = 20 + 202 * 8
STACK_TOP, SENTINEL = 0x46A20000, 0x46A20400
REC_FIRST = 123
RAM_REC, ID_REC, TAG = 0x52, 202, 0x20
PAT_LOCK_TABLE = 97872                  # v0.44: the pattern's lock table inside the pattern object (rectrig.c)
CTL_FRAME = 0x80005E60
BOUNCE = 17
SLOT_BUF, SLOT_SRC, SLOT_RLEN, SLOT_CHAN = 35, 38, 40, 46

report: dict = {"checks": {}}


def check(name, ok, detail=""):
    report["checks"][name] = {"ok": bool(ok), "detail": str(detail)}
    print(("  ok    " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail else ""), flush=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--json", default=None)
    p.add_argument("--png-dir", default=None)
    p.add_argument("--layout", default=str(HERE.parent / "src/dnfw/mods/waverider_code.json"))
    a = p.parse_args()

    machine = Machine(a.snapshot)
    uc = machine.uc
    from unicorn import UC_PROT_ALL, UcError
    from unicorn import m68k_const as K
    stock = open(os.path.join(os.environ["DT2_SECTIONS"], "section_3_MAIN_OS.bin"), "rb").read()
    snap_image = pathlib.Path(a.snapshot + ".section_3_MAIN_OS.bin")
    if snap_image.exists():
        back = [(va, stock[va - 0x40000400:va - 0x40000400 + len(b)]) for va, b in
                differences(stock, snap_image.read_bytes()) if va + len(b) <= 0x40000400 + len(stock)]
        machine.apply(back)
    image = (pathlib.Path(a.build) / "section_3_MAIN_OS.bin").read_bytes()
    machine.apply(differences(stock, image))
    from dnfw.mods import platform                             # noqa: PLC0415
    from dnfw.sampler import machines as SM                    # noqa: PLC0415
    for va, blob in platform.runtime(image):
        machine.write(va, blob)
    for page in range(SM.MIRROR, SM.MIRROR + SM.MIRROR_BYTES, 0x100000):
        try:
            uc.mem_map(page, 0x100000, UC_PROT_ALL)
        except UcError:
            pass
    machine.flush()
    lay = json.loads(pathlib.Path(a.layout).read_text())["layout"]
    regs = [getattr(K, f"UC_M68K_REG_{r}{i}") for r in "DA" for i in range(8)]

    def call(fn, *args, until=None, limit=50_000_000):
        saved = [uc.reg_read(r) for r in regs]
        sp = STACK_TOP - 0x200
        machine.write(sp, struct.pack(">I", SENTINEL) + b"".join(struct.pack(">I", x & 0xFFFFFFFF) for x in args))
        machine.write(SENTINEL, bytes.fromhex("4e714e71"))
        uc.reg_write(K.UC_M68K_REG_A7, sp)
        bounded.run(uc, machine.m, fn, until if until is not None else SENTINEL, limit)
        d0 = uc.reg_read(K.UC_M68K_REG_D0)
        pc = uc.reg_read(K.UC_M68K_REG_PC)
        for r, v in zip(regs, saved):
            uc.reg_write(r, v)
        return d0, pc

    def L(name):
        return machine.long(lay[name])

    def put32(va, v):
        machine.write(va, struct.pack(">I", v & 0xFFFFFFFF))

    def put16(va, v):
        machine.write(va, struct.pack(">H", v & 0xFFFF))

    def setv(name, v):
        put32(lay[name], v)

    def frame():
        _, pc = call(ISR, until=ISR_RTE)
        return pc == ISR_RTE

    faults0 = len(getattr(machine.m, "faults", []))

    # ---- the sample link's directory: whole, every slot empty ---------------------------------
    DIR = SM.MIRROR
    machine.write(DIR + 8, b"\x00" * 16 * SM.POOL_SLOTS)
    setv("smp_dir_ok", 1)
    put16(TEMPO_AT, 120 * 120)

    # ---- the pattern: playing, per pattern, 16 steps; its lock table (the pattern object's)
    pat = machine.long(SEQ_PATTERN)
    machine.write(pat + PAT_MODE, b"\x00")
    put16(pat + PAT_LENGTH, 16)
    put32(SEQ_PLAYING, 0)
    table = pat + PAT_LOCK_TABLE
    # the model's table getter (vtable +40: *(model + 16)) must give the same address
    APP, TRACK_CTX = A(0x4018A97A), 0x4003EFDE
    app = call(APP)[0]
    ctx = call(TRACK_CTX, app)[0]
    model = machine.long(ctx + 44)
    getter = machine.long(machine.long(model) + 40)
    got = call(getter, model)[0]
    check("the playing pattern's lock table is PATTERN + 97,872 (the model's getter says so)",
          got == table, f"getter {got:#x}, PATTERN + off {table:#x}")

    # ---- track 0 BOUNCE, as an older project holds it (type 17, BUF 1, R.LEN 4, SRC MAIN) ------
    T = 0
    kit = machine.long(KIT)

    def ctl_put(t, slot, value):
        snd = kit + 52 + SOUND_STRIDE * t
        put16(snd + 20 + 2 * slot, value << 8)          # v0.50: where the knob writes (was + 48)
        put16(CTL_FRAME + 168 + 2 * slot + 146 * t, value << 8)

    def type_put(t, ty):
        snd = kit + 52 + SOUND_STRIDE * t
        machine.write(snd + 0xDE, bytes([ty]))
        put16(CTL_FRAME + 148 + 2 * t, ty)
    type_put(T, BOUNCE)
    ctl_put(T, SLOT_BUF, 0)
    ctl_put(T, SLOT_RLEN, 4)
    ctl_put(T, SLOT_SRC, 1)
    ctl_put(T, SLOT_CHAN, 0)

    def rec_lock(tab, step, k=2):
        return call(lay["sl_lock_get"], tab, T, step, k)[0] & 0xFFFF

    # ---- recorder trigs and a slide in the pattern, as v0.44..v0.47 saved them ----------------
    call(lay["sl_lock_set"], table, T, 4, 2, 1)       # a recorder trig on step 4
    call(lay["sl_lock_set"], table, T, 8, 2, 2)       # a one-shot on step 8
    call(lay["sl_lock_set"], table, T, 4, 0, 5)       # a slide on step 4 (the store's first kind)
    before = [rec_lock(table, 4), rec_lock(table, 8), rec_lock(table, 4, 0), rec_lock(table, 5)]
    machine.at = 0x46A30000
    stored = machine.alloc(TABLE_BYTES)
    call(SAVE, stored, table)
    ids = [machine.read(stored + REC * i, 1)[0] for i in range(RECS)]
    ram2 = machine.alloc(TABLE_BYTES)
    machine.write(ram2, b"\xff" * (REC * RECS))
    machine.write(ram2 + INDEX, b"\xff" * (16 * 101))
    call(LOAD, ram2, stored)
    after = [rec_lock(ram2, 4), rec_lock(ram2, 8), rec_lock(ram2, 4, 0), rec_lock(ram2, 5)]
    stored2 = machine.alloc(TABLE_BYTES)
    call(SAVE, stored2, ram2)
    check("recorder trigs (id 202) and a slide on the same step go through SAVE and LOAD as they were, "
          "and save again byte for byte", before == [1, 2, 5, 0xFFFF] and after == before and ID_REC in ids
          and machine.read(stored, TABLE_BYTES) == machine.read(stored2, TABLE_BYTES),
          f"before {before}, after {after}, ids {sorted(set(ids) - {255})}")

    # ---- the buffers on (a directory read), the allocator keeps clear of the buffer's plan ----
    put32(lay["smp_dir_ok"], 1)
    call(lay["fx_set"], T, 2, 1)                       # FLEX REC's R.LEN: one step (v0.51: the track's, FX_RLEN)
    call(lay["rt_poll"])
    put32(FRAMES, machine.long(FRAMES) + 200)
    call(lay["rt_poll"])
    rt_on = L("rt_on")
    nxp = machine.long(lay["rt_nx_place"])
    nxn = machine.long(lay["rt_nx_need"])
    rm = machine.alloc(8)
    p_m = call(lay["smp_rec_place"], 0, rm)[0]
    r_m = machine.long(rm)
    check("FLEX's buffers are on (a directory), buffer 1's next take planned, and a manual recording's "
          "place keeps clear of it", rt_on == 1 and nxn > 0 and (p_m + 2 * 0 >= nxp + nxn or p_m + r_m <= nxp)
          and r_m > 0, f"rt_on {rt_on}, plan {nxp:#x}+{nxn:#x}, recording {p_m:#x}+{r_m:#x}")

    # ---- QA D (2026-12-05): while rt_poll plans a buffer again (its walk of the directory,
    # smp_rec_place), the buffer's old plan stands, so a trig in that stretch is not refused NO ROOM.
    # v0.49..v0.86 zeroed rt_nx_need first: the walk saw (and an interrupt there read) need 0 ----
    from unicorn import UC_HOOK_CODE                   # noqa: PLC0415
    seen_need = []
    hk = uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: seen_need.append(machine.long(lay["rt_nx_need"])),
                     begin=lay["smp_rec_place"], end=lay["smp_rec_place"])
    put32(FRAMES, machine.long(FRAMES) + 200)
    call(lay["rt_poll"])
    uc.hook_del(hk)
    check("rt_poll plans buffer 1 again with its old plan standing (an interrupt's trig there is not "
          "refused NO ROOM)", bool(seen_need) and seen_need[0] == nxn and machine.long(lay["rt_nx_need"]) == nxn,
          f"need during the walk {[hex(x) for x in seen_need[:2]]}, plan {nxn:#x}")

    # ---- QA C: a trig waiting its tick (rt_late) fires into the buffer its track named on its step,
    # not the one named when it fires (a pattern change between: the new kit's BUF) ----
    late = call(lay["rt_late"])[0]
    machine.write(lay["rt_last_step"], b"\xff" * 16)
    put32(SEQ_PLAYING, 1)
    machine.write(TRACK_CUR + T, bytes([3]))
    frame()                                            # step 3: no trig (PLAY's first step seen)
    f_c = L("rt_fired")
    machine.write(TRACK_CUR + T, bytes([4]))
    put32(FRAMES, machine.long(FRAMES) + 1)
    frame()                                            # step 4's trig: waits its tick
    waited = L("rt_fired") == f_c
    ctl_put(T, SLOT_BUF, 127)                          # the track now names the last buffer
    named = call(lay["rt_buf_of"], T)[0]
    fr = []
    for _ in range(8):                                 # past its tick, as the passes below step time
        put32(FRAMES, machine.long(FRAMES) + late + 2)
        fr.append(machine.long(FRAMES))
        frame()
        if L("rt_fired") != f_c:
            break
    cur_c = struct.unpack(">i", machine.read(lay["rt_cur"], 4))[0]
    ctl_put(T, SLOT_BUF, 0)
    put32(SEQ_PLAYING, 0)
    put32(FRAMES, machine.long(FRAMES) + 400)          # past the take's end
    call(lay["rt_poll"])
    check("a trig waiting its tick records into the buffer named on its step (buffer 1), not the one "
          "named when it fires", late > 0 and waited and named != 0 and L("rt_fired") == f_c + 1 and cur_c == 0,
          f"tick {late} frames, frames {fr[:3]}, named then {named + 1}, waited {waited}, fired +{L('rt_fired') - f_c}, into buffer {cur_c + 1} "
          f"(refused {L('rt_refused')}, why {L('rt_why')})")

    # ---- 2026-12-26 (the owner: stereo in FLEX recording too): FLEX REC's CHAN on STEREO: the room planned is
    # twice a mono take's, the DSP is told channel 3, the take is 4 bytes a frame and its time shown is a mono
    # take's of the same length; CHAN turned to STEREO after the plan: a take cut to the room planned, never past it
    w_out = machine.alloc(8)

    def one_take(plan_chan, chan):
        put32(FRAMES, machine.long(FRAMES) + 40000)         # past any take before
        call(lay["fx_set"], T, 1, plan_chan)
        for _ in range(3):
            call(lay["rt_poll"])
            put32(FRAMES, machine.long(FRAMES) + 200)
        need = machine.long(lay["rt_nx_need"])
        call(lay["fx_set"], T, 1, chan)
        got = call(lay["rt_trig"], T, 4, 0)[0]
        w3, w5 = (machine.long(lay["rt_w"] + 4 * k) for k in (3, 5))
        byts, two = machine.long(lay["rt_rbytes"]), machine.read(lay["rt_rst"], 1)[0]
        call(lay["rt_state"], 0, w_out, w_out + 4)
        return {"ok": got != 0, "need": need, "chan": w3 & 0xFF, "frames": w5 & 0xFFFFFF, "bytes": byts, "stereo": two,
                "tenths": machine.long(w_out), "handover": call(lay["rt_take_stereo"], T)[0]}
    call(lay["fx_set"], T, 2, 4)                            # four steps: past the tenth of a second a take must last
    m_t, s_t, c_t = one_take(0, 0), one_take(3, 3), one_take(0, 3)
    from dnfw.sampler import machines as SMst                # noqa: PLC0415
    if SMst.STEREO:
        check("FLEX REC, CHAN STEREO: twice the room, channel 3 to the DSP, 4 bytes a frame, the same time shown",
              m_t["ok"] and s_t["ok"] and (m_t["chan"], s_t["chan"]) == (0, 3) and s_t["frames"] == m_t["frames"]
              and m_t["bytes"] == 2 * m_t["frames"] and s_t["bytes"] == 4 * s_t["frames"]
              and s_t["bytes"] <= s_t["need"] and abs(s_t["need"] - 2 * m_t["need"]) <= 512
              and (m_t["stereo"], s_t["stereo"], m_t["handover"], s_t["handover"]) == (0, 1, 0, 1)
              and m_t["tenths"] == s_t["tenths"] > 0, f"mono {m_t}, stereo {s_t}")
        check("CHAN turned to STEREO after a mono plan: the take stays inside the room planned",
              c_t["ok"] and c_t["chan"] == 3 and 0 < c_t["bytes"] <= c_t["need"] and c_t["frames"] < m_t["frames"], f"{c_t}")
    else:                                                   # 2027-01-01, a build without stereo: CHAN ends at R
        check("no stereo in this build: CHAN asked for STEREO is R: a mono take's room, 2 bytes a frame, never marked stereo",
              all(x["ok"] and x["bytes"] == 2 * x["frames"] and x["need"] == m_t["need"] and not x["stereo"] and not x["handover"]
                  and x["frames"] == m_t["frames"] for x in (m_t, s_t, c_t)) and (m_t["chan"], s_t["chan"], c_t["chan"]) == (0, 2, 2),
              f"mono {m_t}, asked {s_t}, {c_t}")
    call(lay["fx_set"], T, 1, 0)
    call(lay["fx_set"], T, 2, 1)
    put32(FRAMES, machine.long(FRAMES) + 40000)
    call(lay["rt_poll"])

    # ---- the sequencer plays over the recorder trigs: the trig every pass, the one-shot once -----
    SAMP_SLOT, VOICE_SOUND, MIRROR = 43, 0x800052A8, 0x800068E4
    snd0 = kit + 52 + SOUND_STRIDE * T
    put32(VOICE_SOUND + 4 * 0, snd0)                   # voice 0 plays track 0's sound
    # v0.53: a voice plays the buffer its own BUF names (its target cell, the note's locks applied,
    # link.c smp_mod_apply); a note with no lock gives it the sound's BUF, as stock's note-on copies
    # the sound into the voice's target. No note plays here, so that copy is made by hand
    BUF_SLOT, TARGET = 35, 0x80003AF0
    machine.write(TARGET + 34 + 202 * 0 + 2 * BUF_SLOT, machine.read(snd0 + 0x14 + 2 * BUF_SLOT, 2))
    mir = MIRROR + 34 + 202 * 0 + 2 * SAMP_SLOT
    gen0, fired0 = L("rt_gen"), L("rt_fired")

    def passes(n):
        heard = []
        put32(SEQ_PLAYING, 1)
        for _ in range(n):
            for st in range(16):
                machine.write(TRACK_CUR + T, bytes([st]))
                for _ in range(2):
                    put32(FRAMES, machine.long(FRAMES) + 200)   # a step: past a one-step take's end
                    frame()
                    heard.append(struct.unpack(">H", machine.read(mir, 2))[0] >> 8)
                call(lay["rt_poll"])
        put32(SEQ_PLAYING, 0)
        return heard
    machine.write(lay["rt_last_step"], b"\xff" * 16)
    frames0 = machine.long(FRAMES)
    heard = passes(2)
    fired = L("rt_fired") - fired0
    check("two passes over the recorder trigs: the trig fires every pass and the one-shot once (3 takes), "
          "each sent to the DSP", fired == 3 and L("rt_gen") - gen0 == 3,
          f"fired {fired}, rt_gen +{L('rt_gen') - gen0}, refused {L('rt_refused')} (why {L('rt_why')})")
    tg = lambda st: call(lay["rt_trig_get"], table, T, st)[0] & 0xFFFF
    check(".. the one-shot is spent (v0.86: the track's state, rt_trig_get 3; the step keeps 2), the trig kept",
          [rec_lock(table, 4), rec_lock(table, 8), tg(4), tg(8)] == [1, 2, 1, 3],
          f"{[rec_lock(table, 4), rec_lock(table, 8), tg(4), tg(8)]}")
    check(".. and the FLEX voice hears buffer 1 (SAMP 129) once it has a take", heard and heard[0] in (0, 129)
          and heard[-1] == 129, f"{sorted(set(heard))}")
    call(lay["fx_set"], T, 5, 0)                       # v0.51: the track's ARM (FX_ARM) OFF
    fired1 = L("rt_fired")
    passes(1)
    check("ARM OFF: a pass fires nothing", L("rt_fired") == fired1, f"fired +{L('rt_fired') - fired1}")
    call(lay["fx_set"], T, 5, 1)

    # ---- v0.86: the Octatrack's one-shots (its manual, 12.4.5): one fires, every one-shot of the
    # track is spent, in every pattern; YES YES and a project change arm them again; a step an
    # older build stored spent (3) is an armed one-shot. And its recorder trigs: a trig into the
    # buffer whose take runs starts it again; one into another buffer while it runs: BUSY ----
    call(lay["sl_lock_set"], table, T, 4, 2, 0xFFFF)   # the ordinary trig off
    call(lay["rt_rearm"], table, T)
    call(lay["sl_lock_set"], table, T, 12, 2, 3)       # a second one-shot, stored spent by v0.85
    check("YES YES arms the track; an older build's spent step reads as an armed one-shot",
          [tg(8), tg(12)] == [2, 2], f"{[tg(8), tg(12)]}")
    other = machine.alloc(TABLE_BYTES)                 # another pattern's table, one-shot on step 3
    machine.write(other, b"\xff" * (REC * RECS))
    machine.write(other + INDEX, b"\xff" * (16 * 101))
    call(lay["sl_lock_set"], other, T, 3, 2, 2)
    f_a = L("rt_fired")
    passes(2)
    check("two passes over two one-shots of the track: one take only (the first to fire spends both)",
          L("rt_fired") - f_a == 1 and [tg(8), tg(12)] == [3, 3], f"fired +{L('rt_fired') - f_a}, {[tg(8), tg(12)]}")
    check(".. and the track's one-shot in another pattern is spent too",
          call(lay["rt_trig_get"], other, T, 3)[0] & 0xFFFF == 3, "")
    n_arm = call(lay["rt_rearm"], table, T)[0]
    check("YES YES: armed again (2 one-shots), the older step written 2",
          n_arm == 2 and [tg(8), tg(12)] == [2, 2] and rec_lock(table, 12) == 2, f"{n_arm}, {[tg(8), tg(12)]}")
    passes(1)
    blank = machine.long(lay["smp_blank_req"])
    put32(lay["smp_blank_req"], blank + 1)             # another project
    call(lay["rt_poll"])
    check("a project change arms the track's one-shots again", tg(8) == 2, f"{tg(8)}")
    call(lay["sl_lock_set"], table, T, 8, 2, 0xFFFF)
    call(lay["sl_lock_set"], table, T, 12, 2, 0xFFFF)
    call(lay["rt_poll"])
    put32(lay["smp_dir_ok"], 1)
    call(lay["fx_set"], T, 2, 8)                       # R.LEN 8 steps, trigs on steps 0 and 4
    put32(FRAMES, machine.long(FRAMES) + 400)
    call(lay["rt_poll"])
    call(lay["sl_lock_set"], table, T, 0, 2, 1)
    call(lay["sl_lock_set"], table, T, 4, 2, 1)
    machine.write(lay["rt_last_step"], b"\xff" * 16)
    put32(SEQ_PLAYING, 1)
    f_r, ref_r = L("rt_fired"), L("rt_refused")
    starts = []
    for st in range(8):                                # a step is 40 frames here: the take runs on
        machine.write(TRACK_CUR + T, bytes([st]))
        for _ in range(40):
            put32(FRAMES, machine.long(FRAMES) + 1)
            frame()
        if L("rt_fired") != f_r + len(starts):
            starts.append(machine.long(lay["rt_cur_end"]))
    put32(SEQ_PLAYING, 0)
    check("R.LEN 8, trigs on steps 1 and 5: the second starts the running take again, its end later",
          L("rt_fired") - f_r == 2 and L("rt_refused") == ref_r and len(starts) == 2 and starts[1] > starts[0],
          f"fired +{L('rt_fired') - f_r}, refused +{L('rt_refused') - ref_r} (why {L('rt_why')}), ends {starts}")
    call(lay["sl_lock_set"], table, T, 0, 2, 0xFFFF)
    call(lay["sl_lock_set"], table, T, 4, 2, 0xFFFF)
    put32(VOICE_SOUND + 4 * 0, 0)
    put32(FRAMES, frames0)                             # the clock back where the UI left it

    # ---- the LED compose's site is ours (FLEX REC's recorder trigs on the [TRIG] LEDs) -----------
    led_site = machine.read(0x4002C880, 6)
    check("the LED compose's site is ours (recorder trigs on the [TRIG] LEDs while FLEX REC is up)",
          led_site != bytes.fromhex("4eb94011d3b2"), led_site.hex())

    # ---- record 244: FLEX's BUF (01..08) on FLEX, stock's text elsewhere ----------------------
    REC244 = A(0x401F7F94) + 60 * 244
    stock_f = machine.long(REC244 + 0x34)
    fs = []
    for kind in (13, 4, 0, 2):                         # FLEX, ONESHOT, a stock machine, SID
        call(lay["smp_formats"], kind)
        fs.append(machine.long(REC244 + 0x34))
    check("record 244 reads BUF on FLEX only (stock's text on ONESHOT, a stock machine, SID)",
          fs[0] != stock_f and all(f == stock_f for f in fs[1:]), f"{[hex(f) for f in fs]} stock {stock_f:#x}")
    call(lay["smp_formats"], 0)

    # ---- v0.45: SAMP never glides (the owner, v0.44: scrolling SAMP past the loaded samples,
    # trigs played the last loaded one). Track 1 ONESHOT, slots 0..2 loaded; SAMP moves from 2 to
    # 10 (past them) with the smoother still at 2: what the voice hears is 10 at once, not the
    # smoother's glide mapped onto the loaded slots (slot 2, SAMP 3, before the fix)
    T1, ONESHOT_TY, SAMP_SLOT, VOICE_SOUND = 1, 8, 43, 0x800052A8
    MIRROR = 0x800068E4
    import dnfw.waverider.dsp as DSPL
    for k in range(3):
        machine.write(DIR + 8 + 16 * k, struct.pack("<IIfI", DSPL.SMP_POOL_DDR + SM.DATA_OFFSET + 0x10000 * k,
                                                    4800, 1.0, 1))
    type_put(T1, ONESHOT_TY)
    snd1 = kit + 52 + SOUND_STRIDE * T1
    put32(VOICE_SOUND + 4 * T1, snd1)
    tgt = SRC + 34 + 202 * T1 + 2 * SAMP_SLOT
    mir = MIRROR + 34 + 202 * T1 + 2 * SAMP_SLOT
    st = STATE + 4 * (101 * T1 + 17 + SAMP_SLOT)
    ctl_put(T1, SAMP_SLOT, 2)
    put16(tgt, 2 << 8)
    put16(mir, 2 << 8)
    put32(st, (2 << 8) << 16)
    frame()
    heard0 = struct.unpack(">H", machine.read(mir, 2))[0] >> 8
    ctl_put(T1, SAMP_SLOT, 10)
    put16(tgt, 10 << 8)                                # the sound's SAMP; the smoother's state still at 2
    seen = []
    for _ in range(6):
        frame()
        seen.append(struct.unpack(">H", machine.read(mir, 2))[0] >> 8)
    check("SAMP past the loaded slots is heard at once, never a loaded one in its place "
          "(v0.45: the smoother's glide was taken for modulation)",
          heard0 == 2 and all(s == 10 for s in seen), f"before {heard0}, after {seen}")
    put32(VOICE_SOUND + 4 * T1, 0)
    type_put(T1, 0)
    machine.write(DIR + 8, b"\x00" * 16 * 3)

    faults = getattr(machine.m, "faults", [])[faults0:]
    check("no memory faults", not faults, faults[:3])

    # ---- v1.21: a PLEN take with a per-track pattern whose master length is INF ------------------
    def plen_fires(mode, length, counts):
        """the counts at which a take waiting for PLEN goes, the master counter run over COUNTS"""
        mode0, len0 = machine.read(pat + PAT_MODE, 1), machine.read(pat + PAT_LENGTH, 2)
        machine.write(pat + PAT_MODE, bytes([mode]))
        machine.write(pat + PAT_LENGTH, struct.pack(">h", length))
        setv("rt_qrec", 8)
        put32(SEQ_PLAYING, 1)
        qw = machine.alloc(24)
        machine.write(qw, struct.pack(">6I", 0x0101, 2, 1, 0, 33, 5 << 24 | 4800))
        went = []
        for c in counts:
            put16(A(0x42C5A91C), c)
            f0 = L("rt_qfired")
            put32(FRAMES, machine.long(FRAMES) + 200)
            frame()
            if L("rt_qfired") != f0:
                went.append(c)
            if L("q_gen") in (L("q_fire"), L("q_cancel")):                   # none waiting: the next is asked for
                call(lay["rt_q_set"], qw)
        setv("q_cancel", L("q_gen"))
        put32(SEQ_PLAYING, 0)
        setv("rt_qrec", 0)
        machine.write(pat + PAT_MODE, mode0)
        machine.write(pat + PAT_LENGTH, len0)
        return went
    inf, twelve = plen_fires(1, 1, range(18, 52)), plen_fires(1, 12, range(18, 52))
    check("v1.21: Q.REC PLEN, per-track pattern: master length INF goes every bar (it waited for ever), 12 every 12",
          inf == [32, 48] and twelve == [24, 36, 48], f"INF {inf}, 12 {twelve}")

    # ---- the RECORDER through the panel (last: it changes the UI) ----------------------------
    if a.png_dir:
        from emulib.panel import Panel                         # noqa: PLC0415
        panel = Panel(machine, png_dir=a.png_dir)

        def key(code):
            return ((code - 1) // 8, (code - 1) % 8)
        put32(SEQ_PLAYING, 0)
        panel.settle(5_000_000)
        # v0.45: the trig LEDs (stock's LedManager, docs/leds.md: modes at +40, palette values at
        # +256, 4 bytes an LED; the trig keys are ids 26..41) -- stock's before the panel opens
        LM_PTR = A(0x446478E0)

        def leds():
            lm = machine.long(LM_PTR)
            return [(machine.long(lm + 40 + 4 * i), machine.long(lm + 256 + 4 * i)) for i in range(26, 42)] if lm else []

        def leds_whole():
            """the trig LEDs once a refresh has finished (v0.46): the compose clears every LED, then
            the views set theirs one by one, so a read inside a refresh sees the last ones (0, 0); the
            unit shows them only after it. Up to 20 short settles until none is still cleared"""
            got = leds()
            for _ in range(20):
                if got and all(v != (0, 0) for v in got):
                    break
                panel.settle(1_000_000)
                got = leds()
            return got
        led_stock = leds_whole()
        # v1.21 (the owner's report): the RECORDER's own settings, and a FLEX track's that differ in every one
        SETS = ("rec_src", "rec_chan", "rec_rlen", "rec_gain", "rt_qrec", "rt_arm", "bn_mute")
        MINE, FLEX = (2, 1, 32, 6, 0, 1, 0), (1, 2, 16, 0, 8, 0, 1)     # Q.REC 8: PLEN
        fx_was = [call(lay["fx_get"], T, k)[0] for k in range(7)]
        for n_, v_ in zip(SETS, MINE):
            put32(lay[n_], v_)
        for k_, v_ in enumerate(FLEX):
            call(lay["fx_set"], T, k_, v_)
        sets = lambda: tuple(L(n_) for n_ in SETS)          # noqa: E731
        call(lay["rec_combo"])                              # FUNC + VOICE on the FLEX track
        panel.settle(10_000_000)
        panel.screen("flex_rec")
        check("FUNC + VOICE on the FLEX track opens FLEX REC",
              L("rec_overlay") == 1 and L("rec_phase") == 0 and call(lay["bn_active"])[0] & 0xFF == 1,
              f"overlay {L('rec_overlay')}, phase {L('rec_phase')}, bn_active {call(lay['bn_active'])[0]}")
        check("v1.21: FLEX REC shows the FLEX track's settings", sets() == FLEX, f"{sets()}")
        led_up = leds_whole()
        check(".. and the trig LEDs show its recorder trigs (not stock's)", led_up != led_stock,
              f"{led_up[:4]} vs {led_stock[:4]}")
        # v0.53 (NiKo): the page LEDs (ids 42..49) follow FLEX REC's page, as stock's follow the edited
        # page in grid recording (docs/leds.md): a 64-step pattern, PAGE twice -> page 3 green
        def pg_leds():
            lm = machine.long(LM_PTR)
            got = [(machine.long(lm + 40 + 4 * i), machine.long(lm + 256 + 4 * i)) for i in range(42, 50)] if lm else []
            for _ in range(20):
                if got and all(v != (0, 0) for v in got):
                    break
                panel.settle(1_000_000)
                got = [(machine.long(lm + 40 + 4 * i), machine.long(lm + 256 + 4 * i)) for i in range(42, 50)]
            return got
        put16(pat + PAT_LENGTH, 64)
        panel.settle(10_000_000)
        pg0 = pg_leds()
        panel.tap(key(22))
        panel.tap(key(22))
        panel.settle(10_000_000)
        pg2 = pg_leds()
        want0 = [(2, 33)] + [(2, 10)] * 3 + [(2, 2)] * 4
        want2 = [(2, 10)] * 2 + [(2, 33), (2, 10)] + [(2, 2)] * 4
        check("v0.53: the page LEDs follow FLEX REC's page (64 steps: page 1 green, PAGE twice: page 3 "
              "green; the other pages dim red, past the length near-off)",
              L("bn_page") == 2 and pg0 == want0 and pg2 == want2, f"bn_page {L('bn_page')}, {pg0} then {pg2}")
        put16(pat + PAT_LENGTH, 16)
        panel.settle(5_000_000)
        # (NO through the keys is emu_coupled_flex.py's check, on the firmware's own sequencer: here
        # the sequencer's interrupt was driven by hand above, and stock then takes this NO as its own)
        call(lay["rec_combo"])                              # FUNC + VOICE again: closes
        panel.settle(10_000_000)
        check("FUNC + VOICE again closes it", L("rec_overlay") == 0)
        check("v1.21: FLEX REC closed: the RECORDER's own SRC, CHAN, R.LEN, GAIN are back and it waits for no Q.REC",
              sets() == MINE, f"{sets()}, want {MINE}")
        call(lay["rec_combo"])                              # up again on the FLEX track, and its machine changes under it
        panel.settle(10_000_000)
        up_ = sets()
        type_put(T, 8)
        put32(lay["smp_overlay_dirty"], 1)
        panel.settle(10_000_000)
        check("v1.21: the machine changed with FLEX REC up: the same", up_ == FLEX and sets() == MINE, f"{up_} then {sets()}")
        # v1.21 (the owner's report, its last case): FLEX REC up on the FLEX track, and another project comes in under it with no FLEX
        # track at all (as a load leaves things: every track's machine another, smp_blank_req moved): the RECORDER's own settings,
        # and YES below starts at once in the new project
        type_put(T, BOUNCE)
        put32(lay["smp_overlay_dirty"], 1)
        panel.settle(10_000_000)
        if L("rec_overlay") != 1:
            call(lay["rec_combo"])
            panel.settle(10_000_000)
        up_ = sets()
        for t_ in range(16):
            type_put(t_, 8)
        put32(lay["smp_blank_req"], L("smp_blank_req") + 1)
        put32(lay["smp_overlay_dirty"], 1)
        panel.settle(10_000_000)
        check("v1.21: a project with no FLEX track loaded with FLEX REC up: the same", up_ == FLEX and sets() == MINE,
              f"{up_} then {sets()}")
        if L("rec_overlay") != 1:
            call(lay["rec_combo"])
            panel.settle(10_000_000)
        q0_ = L("q_gen")
        put32(lay["rec_link"], 0xFFFFFFFF)
        put32(SEQ_PLAYING, 1)
        panel.tap(key(10))                                  # YES on the normal track, the sequencer playing
        panel.settle(3_000_000)
        put32(SEQ_PLAYING, 0)
        panel.screen("recorder_yes_after_flex")
        check("v1.21: YES on the normal track starts the take at once: sent, nothing queued for FLEX's Q.REC",
              L("q_gen") == q0_ and L("rec_link") != 0xFFFFFFFF, f"queued +{L('q_gen') - q0_}, link {L('rec_link'):#x}")
        for k_, v_ in enumerate(fx_was):
            call(lay["fx_set"], T, k_, v_)
        # (v0.50: FLEX REC's knobs C and G, and the SYN page's BUF, are emu_coupled_flex.py's links 1e,
        # 1f, 8: here a knob turned on a FLEX track sent the UI task through this harness's SENTINEL
        # -- stock's event loop jumped to 0x46a20400, the crash dump -- on v0.49's build as on v0.50's,
        # with the panel opened by a call or by writes; the coupled test drives the firmware's own
        # interrupts and keys)

        # ---- v0.44 F1: the plain RECORDER (an ONESHOT track): CHAN as its own L/R icon over
        # SRC (the same place on the BOUNCE panel); knob B turns it L+R -> L -> R
        type_put(T, 8)                                      # ONESHOT (the UI reads the kit's sound)
        put32(lay["rec_overlay"], 1)                        # (a write, not a call: the UI task keeps the CPU)
        put32(lay["rec_phase"], 0)
        put32(lay["rec_chan"], 0)
        put32(lay["smp_overlay_dirty"], 1)
        panel.settle(10_000_000)
        panel.screen("recorder_chan_lr")
        panel.push_and_turn(1, 1, times=6)                  # knob B, a few detents up
        panel.settle(10_000_000)
        panel.screen("recorder_chan_l")
        check("knob B on the RECORDER turns CHAN (L+R -> L)", L("rec_chan") == 1, f"chan {L('rec_chan')}")
        # 2026-12-26: on past R to STEREO, the last; with a take armed the knob goes between the mono kinds only
        panel.push_and_turn(1, 1, times=20)
        panel.settle(10_000_000)
        panel.screen("recorder_chan_stereo")
        top = L("rec_chan")
        put32(lay["rec_state"], 1)
        panel.push_and_turn(1, -1, times=6)
        held = L("rec_chan")
        put32(lay["rec_state"], 0)
        panel.push_and_turn(1, -1, times=6)
        freed = L("rec_chan")
        if SM.STEREO:
            check("knob B goes on to STEREO and stops there; armed, it stays STEREO; idle again, it turns back",
                  top == 3 and held == 3 and freed < 3, f"top {top}, armed {held}, idle {freed}")
        else:
            check("no stereo in this build: knob B stops at R; armed or idle it turns back", top == 2 and held < 2 and freed <= held,
                  f"top {top}, armed {held}, idle {freed}")
        put32(lay["rec_chan"], 0)
        check("the RECORDER is up on the ONESHOT track, phase REC", L("rec_overlay") == 1 and L("rec_phase") == 0)

        # ---- v0.44 F2: FILE NAME: UP/DOWN scroll the character at the cursor, LEFT/RIGHT move it
        put32(lay["rec_phase"], 2)                          # PH_NAME
        machine.write(lay["nm_text"], b"A\0\0\0\0\0\0\0")
        put32(lay["nm_cur"], 0)
        put32(lay["smp_overlay_dirty"], 1)
        panel.settle(10_000_000)
        panel.screen("file_name")
        panel.tap(key(11))                                  # UP
        panel.settle(10_000_000)
        ch1 = machine.read(lay["nm_text"], 1)
        check("UP on FILE NAME steps the character at the cursor on (A -> B)", ch1 == b"B", f"{ch1!r}")
        panel.tap(key(14))                                  # DOWN
        panel.settle(10_000_000)
        panel.tap(key(14))
        panel.settle(10_000_000)
        ch2 = machine.read(lay["nm_text"], 1)
        check("DOWN steps it back (B -> A -> space)", ch2 == b" ", f"{ch2!r}")
        panel.tap(key(15))                                  # RIGHT: the cursor moves
        panel.settle(10_000_000)
        check("RIGHT moves the cursor", L("nm_cur") == 1, f"cur {L('nm_cur')}")
        panel.tap(key(12))                                  # NO: the name as it is -> ASSIGN
        panel.settle(10_000_000)
        check("NO on FILE NAME goes on to ASSIGN", L("rec_phase") == 3, f"phase {L('rec_phase')}")
        panel.tap(key(12))                                  # NO: skip
        panel.settle(10_000_000)
        check("NO on ASSIGN: back to the RECORDER", L("rec_phase") == 0, f"phase {L('rec_phase')}")
        put32(lay["rec_overlay"], 0)
        put32(lay["smp_overlay_dirty"], 1)
        type_put(T, BOUNCE)
    # v0.47: the Monomachine's TUNE (knob H, record 240): its header text a signed knob
    # (-64..+63, 0 in tune), not stock's percentage; FUNC + turn steps by semitones (32)
    if "smp_quant" in lay:
        REC240 = A(0x401F7F94) + 60 * 240
        stock_t = machine.long(REC240 + 0x34)
        call(lay["smp_formats"], 2)                          # SID 6581 (type 6, kind 2)
        f_t = machine.long(REC240 + 0x34)
        tt = []
        for v in (0, 25, 50, 75, 100):
            machine.write(SENTINEL + 0x100, bytes(16))
            call(f_t, v << 8, SENTINEL + 0x100)
            tt.append(machine.read(SENTINEL + 0x100, 8).split(b"\0")[0].decode("latin-1"))
        check("v0.47: the Monomachine's TUNE reads -64..+63, 0 in tune (not a percentage)",
              f_t != stock_t and tt == ["-64", "-32", "0", "+31", "+63"], f"{tt}")
        call(lay["smp_formats"], 1)                          # PERC (record 240 is its PD1)
        f_p = machine.long(REC240 + 0x34)
        call(lay["smp_formats"], 0)
        f_s = machine.long(REC240 + 0x34)
        check("v0.47: record 240's text is stock's on PERC and stock machines", f_p == stock_t and f_s == stock_t,
              f"perc {f_p:#x}, stock {f_s:#x}, want {stock_t:#x}")
        snd = SENTINEL + 0x200                               # a sound: type SID, TUNE (slot 29) in tune
        machine.write(snd, bytes(0x100))
        machine.write(snd + 0xDE, bytes([6]))
        TSLOT = 29

        def func_turn(d, v):
            put16(snd + 0x14 + 2 * TSLOT, v)
            put32(lay["smp_func_held"], 1)
            put32(lay["smp_knob_d"], d & 0xFFFFFFFF)
            put32(lay["smp_knob_at"], machine.long(FRAMES))
            r = call(lay["smp_quant"], snd, TSLOT, (v + (0x100 if d > 0 else -0x100)) & 0xFFFF, 240)[0] & 0xFFFF
            put32(lay["smp_func_held"], 0)
            return r

        def kn(v):
            c = v >> 8
            return (c * 254 + 100) // 200 - 64
        v, up, down = 50 << 8, [], []
        for _ in range(3):
            v = func_turn(1, v)
            up.append(kn(v))
        for _ in range(5):
            v = func_turn(-1, v)
            down.append(kn(v))
        check("v0.47: FUNC + turn on the Monomachine's TUNE steps by semitones (+1 semitone is the knob "
              "+33 or +31: the record has no +32)", up == [33, 63, 63] and down == [31, 0, -32, -64, -64],
              f"up {up}, down {down}")
        put16(snd + 0x14 + 2 * TSLOT, 50 << 8)
        put32(lay["smp_knob_d"], 1)
        put32(lay["smp_knob_at"], machine.long(FRAMES))
        plain = call(lay["smp_quant"], snd, TSLOT, 51 << 8, 240)[0] & 0xFFFF
        check("v0.47: without FUNC, TUNE turns as before (the value as written)", plain == 51 << 8, f"{plain:#x}")
    ok = all(c["ok"] for c in report["checks"].values())
    report["ok"] = ok
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(report, indent=1))
    n = len(report["checks"])
    print(("PASS" if ok else "FAIL") + f": {sum(c['ok'] for c in report['checks'].values())}/{n} checks", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())