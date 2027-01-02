"""The section 7 a flashable build ships, run in the SHARC runner (offline; Waverider M5 began it).

    python scripts/sharc_waverider_m5.py \\
        --image 00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip \\
        --digikit D:/01_Code/Z_Personal/digikit-wt-sharcemu \\
        [--blocks 8] [--frame FILE | --frame-be FILE | --frames PATTERN]

The image is `dnfw.waverider.dsp.section7(stock)` -- byte for byte what the mod
applies -- and nothing is poked or redirected: the type-5 loop is entered by the JUMP
in the image, and every voice parameter arrives through a 2,688-byte frame image run
through the firmware's own per-block routine `sw 0x1c2712` (frame unpack, slot
dispatch, per-track chain), as Milestone 4 does. Steps, each PASS/FAIL
(`docs/waverider-m5-dsp.md`):

1. **decode** -- the section 7 is the builder's; every instruction of our code (PERC in
   L2 included) reads the same to digikit's decoder and to selache's `selmap` as its
   source line says, on the assembler's boundaries; the entry decodes as a 48-bit jump.
2. **map** -- frame words land where the machines read them, the trig note in the note
   cell; a type-5 frame reaches record +0x1b4 as 5 (control: without the lookup patch it
   is squashed to 0); every span we add (L1 and L2) reads back as the image put it.
3. **PERC** (docs/perc.md) -- at PERC's entry every block, `dnfw.perc.program` is run on
   the DSP's own memory; every type-5 track's buffer and voice state when PERC hands on
   must be bit-exact to it. All 24 machines (eight tracks at a time), pitch, retrigger,
   TYPE turned mid-note, every parameter at its top and bottom, silence without a note.
4. **stock** -- types 0-4 are bit-identical: the same frames with no type-5 track on
   the modded and the stock image give identical buffers on all 16 tracks, and in a
   type-5 run tracks 1-15 match a stock run; the stock filter types likewise.
5. **frame** (with --frame/--frame-be/--frames) -- a caller's frame(s), used verbatim
   every block; every type-5 track bit-exact to the model.
6-7. **PING, SHFT, GRAN** -- removed (SHFT, GRAN v0.27; PING v0.45); their step functions are kept only where shared.
8. **The Monomachine machines** (v0.26) -- bit-exact to PERC's program, as PERC's voice.

Every step writes WAVs under out/waverider/m5_*.wav (48 kHz, 16-bit mono, >= 2 s).
Runner blocks are short, so a WAV made of them is LOOPED and says so.
`m5_report.json` has the numbers. Exit 0 when
every step passes.
"""

from __future__ import annotations

import argparse
import dataclasses
import gc
import glob
import hashlib
import json
import math
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import sharc_dn2_fixups as fx                                  # noqa: E402
import sharc_waverider_m3 as m3                                # noqa: E402
import sharc_waverider_m4 as m4
from dnfw import voices as VOICES                                # noqa: E402
import sharc_waverider_render as m1                            # noqa: E402
import sharc_waverider_voice as m2                             # noqa: E402
from dnfw.image import bootstream, sharc_object                # noqa: E402
from dnfw.waverider import dsp, testtable                       # noqa: E402
from dnfw.perc import live as PL                                # noqa: E402
from dnfw.perc import machines as PM                            # noqa: E402
from dnfw.perc import program as PP                             # noqa: E402
from dnfw.sampler import live as SL                             # noqa: E402
from dnfw.sampler import machines as SM                         # noqa: E402
from dnfw.sampler import program as SP                          # noqa: E402
from dnfw.sampler import stereo as ST                           # noqa: E402


def s32w(x: int) -> int:
    return x - (1 << 32) if x & 0x80000000 else x
from dnfw.md import core as MDK                                 # noqa: E402
from dnfw.waverider import frame as FR                         # noqa: E402
from dnfw.waverider import voice as V                          # noqa: E402

OUT = ROOT / "out" / "waverider"
SHARC = ROOT / "csrc" / "waverider" / "sharc"
RATE, BLOCK = 48000, 32
LOOP_RESUME = 0x1C944C          # where the chain after PERC (RESONATOR, CZ, PING) rejoins the per-track chain
AMP_RETURN = 0x1C99D3
SETUP_GUARD, SETUP_TABLE_READ, SETUP_NONE = 0x1C905D, 0x1C90A9, 0x1C90D4
CLAMP_MIN = 0x1C294C
NOTE_CELL = V.ENGINE + 0x1387C
WAV1, TBL1 = 26, 27             # WaveTone's Osc1 Waveform, Osc1 Wave Table
DRIF = 38                       # W5: WaveTone's Osc Drift, TBL on Waverider's page
TRIG_WORD = 0x25C4AC            # W5: the frame copy's word holding TRIG_NOTE (offset 34), high half
TUN1 = 25                       # WaveTone's Osc1 Tune (Milestone 6)
TUN1_ZERO = 0x4000              # the frame word for 0 semitones: the sound's own (probe, 2026-09-30)
FRAME_COPY = 0x25C48C           # where sw 0x1c2712 copies the frame image
PERC_L = PL.layout()            # where the build puts PERC (dnfw.waverider.dsp)
SMP_L = SL.layout()             # and the sample machines (v0.13)
SMP_RENDERED = tuple(SM.TYPE_OF[n] for n in SM.ENGINED)


# -- the machine ------------------------------------------------------------------------------

class Image:
    def __init__(self, dk, stream: bytes):
        self.stream = stream
        self.memory = dk.ldr.LoadedMemory.from_stream(stream)
        self.sha = hashlib.sha256(stream).hexdigest()


def snapshot_path(dk, stock: bytes, work: pathlib.Path) -> pathlib.Path:
    reader, _, _ = m1.reader_code(False, work)
    m2mach = m2.Machine(dk, stock, reader, testtable.table())
    snap = OUT / f"m2_init_{m2mach.sha[:12]}{fx.SNAP_TAG}.snap"
    if not snap.exists():
        raise SystemExit(f"{snap.name} missing: run scripts/sharc_waverider_voice.py once "
                         "(it builds and caches the engine-init snapshot, ~18 min)")
    return snap, m2mach


def chain_init_repair(state) -> dict:
    """2026-12-23: the snapshot's engine init left three of the voice chain's per-voice states (ST.STAGES 1, 2 and 3: the DC
    blockers) whole for voice 1 only: stock's loops over the sixteen voices step their pointers with instructions the
    runner stepped four times too far (rule AH/G12, applied site by site), so past sw 0x1c94fd every voice but 1, 5, 9 and
    13 was silent in every run, and a check on such a voice compared silence. The other seven stages' states are the same
    for every voice, as an init of sixteen equal voices leaves them; these three are made so. DNFW_CHAIN_INIT=0: as before.
    -> {stage: voices changed}"""
    out = {}
    if os.environ.get("DNFW_CHAIN_INIT") == "0":
        return out
    for k in (1, 2, 3):
        _site, _t, base, stride = ST.STAGES[k]
        first = [m2.word(state, base + 4 * i) or 0 for i in range(stride // 4)]
        n = 0
        for v in range(1, 16):
            if [m2.word(state, base + v * stride + 4 * i) or 0 for i in range(stride // 4)] != first:
                n += 1
                for i, w in enumerate(first):
                    m2.poke(state, base + v * stride + 4 * i, w)
        out[k] = n
    return out


def init_on(snap, m2mach, image: Image, warm: bool = False):
    """The Milestone 2 post-init snapshot, re-pointed at IMAGE (engine init never
    touches the spans we add or the two words we patch; step 2 checks the spans)."""
    runner = fx.sr.load_snapshot(str(snap), m2mach.memory)
    runner.data = image.memory
    runner.state = dataclasses.replace(runner.state, concrete=image.memory)
    chain_init_repair(runner.state)
    # v0.17: the build ships an empty pool; the test sounds go in as the ColdFire's loader
    # would put samples there
    # (v0.19: BEAT with sixteen slices of its own, for SLICE)
    beat = len(SL.test_samples()[3])
    pool = SL.pool_bytes(SL.test_samples(), dsp.SMP_POOL_DDR, SL.test_rates(), SL.test_fmts(),
                         SL.TEST_NAMES, [(), (), (), [(beat * k // 16, beat * (k + 1) // 16, beat * k // 16)
                                                      for k in range(16)]])
    for k in range(0, len(pool), 4):
        m2.poke(runner.state, dsp.SMP_POOL_DDR + k, struct.unpack_from("<I", pool, k)[0])
    # v0.26: the tables the ColdFire sends over the link at power-on (the host's pitch table
    # and zpack, at the pool's table area), then the word that says they are whole
    Lm = PL.layout().md
    shipped = dsp.link_tables(MDK.tables_bytes())           # (2026-12-26: SMEAR's behind them, as the build sends them)
    assert Lm.T[MDK.SHIPPED] == dsp.SMP_POOL_DDR + SM.TABLE_AREA and Lm.ready == dsp.smear_layout().READY
    for k in range(0, len(shipped), 4):
        m2.poke(runner.state, Lm.T[MDK.SHIPPED] + k, struct.unpack_from("<I", shipped, k)[0])
    m2.poke(runner.state, Lm.ready, SM.TABLE_MAGIC)
    m2.poke(runner.state, Lm.C["rdy"], 1)                   # (as past the first block, which clears a word left from before)
    if warm:
        # v0.17: the Machinedrum's sine and tables as the DSP has them 0.7 s after power-on
        # (it fills them itself, 32 blocks; the "sine" run checks that fill word for word),
        # so the machines' runs hear them from their first note
        from dnfw.md import bench as MDB
        L = PL.layout().md
        for a, w in MDB.table_mem(L).items():
            if L.tables <= a < L.T[MDK.SHIPPED]:
                m2.poke(runner.state, a, w)
        m2.poke(runner.state, L.C["fill"], MDK.Z_N)
        # v1.17: and the 2^x table PERC doubles up in its first block (the model reads the DSP's memory as PERC finds it,
        # so in that block alone it would read the words not made yet; the "sine" run checks the DSP's own fill, cold)
        T = PL.layout().T["exp2"]
        for k, v in enumerate(PM.table_exp2()):
            m2.poke(runner.state, T + 4 * k, struct.unpack("<I", struct.pack("<f", v))[0])
        # v0.26: and the Digibank stand-in DENS and DDRW read, built (8 s after the tables)
        from dnfw.mnm import dpro as MNP
        for a, w in MNP.bench_words(L.mnm).items():
            m2.poke(runner.state, a, w)
    return runner


def fixups(hooks=None) -> fx.Fixups:
    return m4.fixups(hooks)


# -- frames --------------------------------------------------------------------------------------

def base_frame(sound, machines, *, t0=5, others=None, overrides=None, note=0x3C00,
               trigger=False, trigger_others=False) -> FR.Frame:
    """Track 0 on machine T0 with WaveTone's machine page (group 1) plus OVERRIDES;
    OTHERS = {track: machine type} for tracks 1-15 (default MIDI)."""
    # machines' defaults are the sound's scale, which is what the instrument's frame
    # carries (read through the USB probe, 2026-09-30)
    track0 = {**machines.get(1, {}), TUN1: TUN1_ZERO, **(overrides or {})}
    f = FR.init_frame(sound, t0, trigger=trigger, track0=track0)
    f.header(FR.NOTE, 0, note)
    for t, m in (others or {}).items():
        f.header(FR.MACHINE, t, m)
        f.sound(t, machines.get(m, {}) if m in machines else {})
        if trigger and trigger_others:
            f.trigger(t)
    return f


def swap16(data: bytes) -> bytes:
    out = bytearray(data)
    out[0::2], out[1::2] = data[1::2], data[0::2]
    return bytes(out)


def load_frames(a) -> list[bytes] | None:
    if a.frame:
        return [pathlib.Path(a.frame).read_bytes()]
    if a.frame_be:
        return [swap16(pathlib.Path(a.frame_be).read_bytes())]
    if a.frames_be:
        return [swap16(pathlib.Path(p).read_bytes()) for p in a.frames_be.split(",")]
    if a.frames:
        return [pathlib.Path(p).read_bytes() for p in sorted(glob.glob(a.frames))]
    return None


# -- running blocks ------------------------------------------------------------------------------

def run_blocks(init, frames, blocks: int, extra_hooks=None):
    """BLOCKS calls of sw 0x1c2712, FRAMES(b) -> frame bytes. Records, per block: every
    track buffer after the type-5 loop (at 0x1c944c) and at the end of the dispatch;
    track 0 at the amp's input and output; each type-5 track's inputs as the DSP holds
    them at PERC's entry, PERC's output and state against the model's (dnfw.perc.program
    run on the DSP's memory at that entry); loop entries."""
    state = init
    out = {"machine": [], "amp_in": [], "amp_out": [], "buffers": [], "buffer_bits": [], "t5_inputs": [],
           "perc": [], "smp": [], "loop_entries": 0, "smp_entries": 0, "setup": []}
    instr = wall = 0
    # 2026-12-18 (the stereo line's memmap): every block is called with the first block's stack pointer, as the unit's
    # engine task restores its stack every call and as the coupled harness and the audit scripts do (m4.unpack_call's
    # note). Left to the state's, I7 walked down a block at a time and stock's frame pushes landed in our L1 scratch
    # (the Monomachine render scratch, 0x2e5dd0 and 0x2e60c0..cc, in the stereo step): a runner artefact, not the DSP's
    i7 = m2.word_reg(state, "I7")
    for b in range(blocks):
        tap = {}

        def at_dispatch(r):
            tap["bufs"] = [m2.word(r.state, V.TRACK_BUFFERS + 4 * t) for t in range(16)]

        def at_loop(r):
            # PERC's entry: each type-5 track's inputs, and the model (dnfw.perc.program,
            # the same program as the assembled code) run on the DSP's memory as it is here
            out["loop_entries"] += 1
            ins, model = {}, {}
            # wr_perc first fills more of the Machinedrum's sine and tables (until whole):
            # the model does the same on the memory here before its voices run
            from dnfw.perc.dsl import Mem as _Mem, Prog as _Prog
            st0 = r.state
            filled = _Mem(lambda a, st0=st0: m2.word(st0, a) or 0)
            fp = _Prog("run", mem=filled)
            fp.spill = PERC_L.md.C["ash"]
            MDK.table_fill(fp, PERC_L.md)
            from dnfw.mnm import dpro as MNP           # v0.26: and the Digibank stand-in's build
            MNP.build(fp, PERC_L.md.mnm)
            filled.put(PERC_L.C["mcost"], 0)           # and the Monomachine voices' cost, carried slot to slot
            if hasattr(PP, "TRIG_EFF_OFF"):            # v1.02 (audit F21): PERC's entry builds this block's
                sc = PERC_L.md.mnm.scratch               # triggers | the notes owed, then clears OWED
                filled.put(sc + PP.TRIG_EFF_OFF, filled.get(TRIG_WORD) | filled.get(sc + PP.OWED_OFF))
                filled.put(sc + PP.OWED_OFF, 0)
            PP.mnm_ages(fp, PERC_L)                    # v0.29: and their ages (the newest first)
            for t in range(16):
                rec = V.track_record(t)
                if (m2.word(r.state, rec + V.TRACK_MACHINE) == 5
                        and frame_word(r.state, FR.header_offset(FR.MACHINE, t))
                        in (PP.MACHINE_TYPE, *PP.MNM_TYPES)):         # v0.26: and the Monomachine's
                    ins[t] = {"note": V.bits_f32(m2.word(r.state, NOTE_CELL + 4 * t) or 0),
                              "trig": bool(((m2.word(r.state, TRIG_WORD) or 0) >> 16) & (1 << t)),
                              "type": frame_word(r.state, FR.slot_offset(t, PM.TYPE_REC[1])),
                              "params": [frame_word(r.state, FR.slot_offset(t, slot))
                                         for _rid, slot, _lo, _top in PM.PARAMS]}
                    st = r.state
                    if filled.get(PERC_L.md.C["fill"]) < MDK.Z_N:
                        # v0.26: wr_perc runs no voice until the tables are whole (perc.program):
                        # the slot's buffer and state stay as they are
                        buf = m2.word(st, PP.BUFFERS + 4 * t) or 0
                        model[t] = {"out": [filled.get(buf + 4 * k) for k in range(BLOCK)],
                                    "state": [filled.get(PERC_L.state + 128 * t + 4 * k)
                                              for k in range(PM.STATE_WORDS)],
                                    "steps": 0}
                        continue
                    p, mem = PP.run_voice(PERC_L, filled.get, t)
                    filled.put(PERC_L.C["mcost"], mem.get(PERC_L.C["mcost"]))
                    buf = m2.word(st, PP.BUFFERS + 4 * t) or 0
                    model[t] = {"out": [mem.get(buf + 4 * k) for k in range(BLOCK)],
                                "state": [mem.get(PERC_L.state + 128 * t + 4 * k)
                                          for k in range(PM.STATE_WORDS)],
                                "steps": p.steps}
            tap["t5_inputs"] = ins
            tap["perc_model"] = model

        def at_after_perc(r):
            # the sample machines' entry, PERC's tail: what PERC left in each type-5
            # track's buffer and state; then the sample machines' model (dnfw.sampler.program
            # run on the DSP's memory here) for every track on a rendered sample machine
            if "perc_dsp" in tap:
                return
            tap["perc_dsp"] = {t: {"out": [m2.word(r.state, tap["bufs"][t] + 4 * k) or 0 for k in range(BLOCK)],
                                   "state": [m2.word(r.state, PERC_L.state + 128 * t + 4 * k) or 0
                                             for k in range(PM.STATE_WORDS)]}
                               for t in tap.get("perc_model", {})}
            out["smp_entries"] += 1
            model = {}
            for t in range(16):
                ty = frame_word(r.state, FR.header_offset(FR.MACHINE, t))
                if ty in SMP_RENDERED:
                    st = r.state
                    if SM.STEREO:               # stereo 2b: the program's own path (L, then R)
                        from dnfw.perc.dsl import Mem
                        p, mem = SP.run_stereo_voice(SMP_L, t, ty, Mem(lambda a, st=st: m2.word(st, a) or 0))
                        rsl = s32w(mem.get(ST.STSL))
                    else:
                        p, mem = SP.run_voice(SMP_L, lambda a, st=st: m2.word(st, a) or 0, t, ty)
                        rsl = -1
                    buf = m2.word(st, PP.BUFFERS + 4 * t) or 0
                    model[t] = {"type": ty, "out": [mem.get(buf + 4 * k) for k in range(BLOCK)],
                                "state": [mem.get(SMP_L.state + SP.STATE_STRIDE * t + 4 * k)
                                          for k in range(SP.STATE_STRIDE // 4)]
                                + ([mem.get(ST.RBLK + 4 * BLOCK * rsl + 4 * k) for k in range(BLOCK)] if rsl >= 0 else []),
                                "rsl": rsl, "steps": p.steps}
            tap["smp_model"] = model

        def at_after_smp(r):
            # RESONATOR's entry, the sample machines' tail
            if "smp_dsp" in tap:
                return
            tap["smp_dsp"] = {t: {"out": [m2.word(r.state, tap["bufs"][t] + 4 * k) or 0 for k in range(BLOCK)],
                                  "state": [m2.word(r.state, SMP_L.state + SP.STATE_STRIDE * t + 4 * k) or 0
                                            for k in range(SP.STATE_STRIDE // 4)]
                                  + ([m2.word(r.state, ST.RBLK + 4 * BLOCK * m["rsl"] + 4 * k) or 0 for k in range(BLOCK)]
                                     if m["rsl"] >= 0 else [])}
                              for t, m in tap.get("smp_model", {}).items()}

        def at_resume(r):
            tap["machine"] = [m2.floats(r.state, tap["bufs"][t], BLOCK) for t in range(16)]

        def amp(r):
            if m2.word_reg(r, "R12") == tap["bufs"][0] and "amp_in" not in tap:
                tap["amp_in"] = m2.floats(r.state, tap["bufs"][0], BLOCK)

        def amp_ret(r):
            if "amp_in" in tap and "amp_out" not in tap:
                tap["amp_out"] = m2.floats(r.state, tap["bufs"][0], BLOCK)

        def guard(r):
            out["setup"].append(("guard", b, m2.word_reg(r, "R2")))

        def table_read(r):
            out["setup"].append(("table", b, m2.word_reg(r, "M4")))

        def none_arm(r):
            out["setup"].append(("none-arm", b, None))

        hooks = {m3.DISPATCH: at_dispatch, dsp.PERC_SW: at_loop, dsp.SMP_SW: at_after_perc,
                 dsp.PING_SW: at_after_smp,
                 LOOP_RESUME: at_resume,
                 m3.AMP_STAGE: amp, AMP_RETURN: amp_ret, SETUP_GUARD: guard,
                 SETUP_TABLE_READ: table_read, SETUP_NONE: none_arm}
        for k, fn in (extra_hooks or {}).items():
            if k in hooks:                      # both: ours first, then the step's
                hooks[k] = (lambda f0, f1: lambda r: (f0(r), f1(r)))(hooks[k], fn)
            else:
                hooks[k] = fn
        f = fixups(hooks)
        r = m4.unpack_call(state, frames(b), i7=i7)
        t0 = time.perf_counter()
        res = fx.run(r, 8_000_000, f)
        wall += time.perf_counter() - t0
        if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
            halt = f"{res[1].reason} at {res[1].pc_sw:#x}" if res[0] == "halt" else f"{res[0]} at {res[1]:#x}"
            return {**out, "ok": False, "blocks": b, "halt": halt}
        out["machine"].append(tap.get("machine"))
        out["amp_in"] += tap.get("amp_in", [0.0] * BLOCK)
        out["amp_out"] += tap.get("amp_out", [0.0] * BLOCK)
        out["buffers"].append([m2.floats(r.state, tap["bufs"][t], BLOCK) for t in range(16)])
        out["buffer_bits"].append([[m2.word(r.state, tap["bufs"][t] + 4 * k) for k in range(BLOCK)]
                                   for t in range(16)])
        out["t5_inputs"].append(tap.get("t5_inputs", {}))
        model, got = tap.get("perc_model", {}), tap.get("perc_dsp", {})
        out["perc"].append({t: {"out_mismatches": sum(1 for x, y in zip(model[t]["out"], got.get(t, {}).get("out", [])) if x != y)
                                + (0 if t in got else BLOCK),
                                "state_mismatches": sum(1 for x, y in zip(model[t]["state"], got.get(t, {}).get("state", [])) if x != y)
                                + (0 if t in got else PM.STATE_WORDS),
                                "out": [V.bits_f32(x) for x in got.get(t, {}).get("out", [])],
                                "model_out": [V.bits_f32(x) for x in model[t]["out"]],   # v0.94: the fade in's input
                                "model_steps": model[t]["steps"],
                                "state": got.get(t, {}).get("state", [])} for t in model})   # v0.96: step persist reads it
        model, got = tap.get("smp_model", {}), tap.get("smp_dsp", {})
        out["smp"].append({t: {"type": model[t]["type"],
                               "out_mismatches": sum(1 for x, y in zip(model[t]["out"], got.get(t, {}).get("out", [])) if x != y)
                               + (0 if t in got else BLOCK),
                               "state_mismatches": sum(1 for x, y in zip(model[t]["state"], got.get(t, {}).get("state", [])) if x != y)
                               + (0 if t in got else SP.STATE_STRIDE // 4),
                               "out": [V.bits_f32(x) for x in got.get(t, {}).get("out", [])],
                               "rout": [V.bits_f32(x) for x in got.get(t, {}).get("state", [])[SP.STATE_STRIDE // 4:]],
                               "model_steps": model[t]["steps"]} for t in model})
        instr += res[2]
        state = r
    return {**out, "ok": True, "blocks": blocks, "instructions": instr, "wall_s": round(wall, 1),
            "state": state}


def frame_word(state, offset: int) -> int:
    """The 16-bit word at OFFSET of the frame copy the unpack made."""
    a = FRAME_COPY + offset
    w = m2.word(state, a & ~3) or 0
    return (w >> 16) & 0xFFFF if a & 2 else w & 0xFFFF


def track_series(run, t) -> list[float]:
    return [x for blk in run["machine"] if blk for x in blk[t]]


def mismatches(a, b) -> int:
    if len(a) != len(b):
        return -1
    return sum(1 for x, y in zip(a, b) if x != y)


def zero_crossings(s) -> int:
    return sum(1 for a, b in zip(s, s[1:]) if (a < 0) != (b < 0))


# -- step 1: decode --------------------------------------------------------------------------------

def norm(text: str) -> str:
    t = text.split("//", 1)[0].strip().rstrip(";").lower()
    t = re.sub(r"\bf(\d+)\b", r"r\1", t)
    t = re.sub(r"(?<![\w.])(-?)(\d+)\b(?!x)", lambda m: f"{m.group(1)}0x{int(m.group(2)):x}", t)
    t = re.sub(r"0x0*([0-9a-f]+)", r"0x\1", t)
    # an absolute DDR address the assembler takes signed (DM(-0x7c000000)) and selmap prints
    # unsigned (dm (0x84000000)): one 32-bit address either way
    t = re.sub(r"dm\((\s*)-0x([0-9a-f]{7,8})\)",
               lambda m: f"dm({(-int(m.group(2), 16)) & 0xFFFFFFFF:#x})", t)
    t = re.sub(r"\s+", "", t)
    # selmap's own spellings: a register copy as PASS, a 32-bit immediate signed. (ASTAT is not among them, audit F87: selas
    # assembles it as MMASK, 0x73, which selmap prints as astatx. A source line that names it fails here)
    t = re.sub(r"^r(\d+)=r(\d+)$", r"r\1=passr\2", t)
    t = re.sub(r"^(r\d+=)0x([89a-f][0-9a-f]{7})$", lambda m: f"{m[1]}-0x{(1 << 32) - int(m[2], 16):x}", t)
    return t


def selmap_text(code: bytes, work: pathlib.Path) -> dict[int, tuple[int, str]]:
    blob = work / "walk.bin"
    blob.write_bytes(code)
    r = m1._wsl(f"{m1.SELMAP} < {m1._wsl_path(blob)}\n", work)
    out = {}
    for line in r.stdout.splitlines():
        p = line.split("\t", 2)
        if len(p) == 3:
            out[int(p[0])] = (int(p[1]), p[2])
    return out


def perc_links_ok() -> bool:
    """PERC: the block counter's jump into wr_perc (L2), and wr_perc's tail into
    ping.asm's wr_ping (v0.26: RESONATOR and CZ gone): addresses, not labels."""
    count = (SHARC / "block_count.asm").read_text(encoding="utf-8")
    perc = (SHARC / "perc.asm").read_text(encoding="utf-8")
    return (f"JUMP {dsp.PERC_SW:#x};" in count
            and re.findall(r"JUMP (0x[0-9a-f]+);\s*// smp.asm's wr_smp", perc) == [f"{dsp.SMP_SW:#x}"]
            and re.findall(r"JUMP (0x[0-9a-f]+);\s*// smear.asm's wr_smr",
                           (SHARC / "smp.asm").read_text(encoding="utf-8")) == [f"{dsp.SMEAR_SW:#x}"]
            and re.findall(r"JUMP (0x[0-9a-f]+);\s*// ping.asm's wr_ping",
                           (SHARC / "smear.asm").read_text(encoding="utf-8")) == [f"{dsp.PING_SW:#x}"])


def no_gran_link() -> bool:
    """v0.28: GRAN and SHFT removed: nothing in ping.asm jumps to their former code."""
    ping = (SHARC / "ping.asm").read_text(encoding="utf-8")
    return f"JUMP {dsp.GRAN_SW:#x};" not in ping and "wr_gran" not in ping and "wr_s_track" not in ping


def gran_links_ok() -> bool:
    """GRAN: ping.asm's jump into wr_gran, and wr_gran's back to ping's wr_p_next."""
    import sharc_resolve_jumps as R                      # noqa: PLC0415
    ping = (SHARC / "ping.asm").read_text(encoding="utf-8")
    spec = json.loads((SHARC / "ping.json").read_text(encoding="utf-8"))
    nxt = dsp.PING_SW + spec["instruction_offsets"][R.labels(ping)["wr_p_next"]] // 2
    g = (SHARC / "gran.asm").read_text(encoding="utf-8")
    back = re.compile(r"JUMP (0x[0-9a-f]+);\s*// ping.asm's wr_p_next")
    return (f"IF EQ JUMP {dsp.GRAN_SW:#x};" in ping
            and [int(x, 16) for x in back.findall(g)] == [nxt])


MISREAD = re.compile(r"DM\((?:I(4), M6|-?\d+, I(5))\)")
# selmap names the multiply of `Fm = F * F, Fa = F + F` "fm=mrf+f*f", in stock's code (0x1c188b, 0x1c1891, ...) as in ours: the
# MRF accumulator is fixed-point only, so a float one does not exist
FLOAT_MRF = re.compile(r"\b(f\d+)=mrf\+f")


def sel_i3(insn: bytes, i: int, work: pathlib.Path) -> tuple[int, str]:
    """selmap's reading of INSN (6 bytes: a compute and a move through Ii, type 3a or 4a) with I3 in its place"""
    first = int.from_bytes(insn[:2], "little")
    assert first >> 9 & 7 == i and first >> 13 in (2, 3), f"{first:#x}: not a type 3a or 4a through I{i}"
    return selmap_text((first - (i - 3) * 0x200).to_bytes(2, "little") + insn[2:] + b"\x01\x00" * 3, work).get(0, (0, "?"))


# every object of ours in the image (v1.21: stereo, pvmix, plate, park, fxrest and the small ones were not read back until now)
DECODED = ("perc", "smp", "smear", "block_count", "ping", "stereo", "pvmix", "plate", "park", "fxrest", "click", "page_slip",
           "idle_load", "entry_mark")


def decode_check(dk, image: Image, work: pathlib.Path, use_selmap: bool) -> dict:
    res = {}
    at = json.loads((ROOT / "src/dnfw/waverider/sharc_code.json").read_text(encoding="utf-8"))
    assert {n for n, v in at.items() if isinstance(v, dict) and "load_sw" in v} == set(DECODED), "an object is not read back"
    # 2027-01-01: a build without stereo (SM.STEREO 0) must not carry stereo.asm: nothing where it would lie
    here = [n for n in DECODED if n != "stereo" or SM.STEREO]
    absent = bool(SM.STEREO) or not any(dsp.code_at(image.stream, int(at["stereo"]["load_sw"], 16)))
    for name, load_sw in ((n, int(at[n]["load_sw"], 16)) for n in here):
        spec = json.loads((SHARC / f"{name}.json").read_text(encoding="utf-8"))
        code = sharc_object.load_bytes(bytes.fromhex(spec["object_parcels_be"]))
        lines = [ln for ln in (SHARC / f"{name}.asm").read_text(encoding="utf-8").splitlines()
                 if (t := ln.split("//", 1)[0].strip()) and not t.startswith(".") and not t.endswith(":")]
        offsets = spec["instruction_offsets"]
        sel = selmap_text(code, work) if use_selmap else {}
        bad = []
        for k, off in enumerate(offsets):
            end = offsets[k + 1] if k + 1 < len(offsets) else len(code)
            insn = dk.st.decode_at(image.memory, None, load_sw + off // 2)
            if insn.kind in ("unknown", "uncertain") or (insn.length_bytes or 0) != end - off:
                bad.append(f"+{off} digikit {insn.type_name}/{insn.length_bytes} vs {end - off}")
            # audit pass 40 (F87 part 1): no group-7 (system) register in a universal-register field. selas numbers group 7 its own
            # way in the direct-address move (MODE1 as USTAT1, IMASK as STKYY, MMASK as IMASKP) and selmap prints its numbers back
            # under the source's names, so only digikit, whose table is stock's own coding, can see one
            g7 = [v for k, v in (insn.fields or {}).items() if "ureg" in k and isinstance(v, int) and 0x70 <= v < 0x80]
            if g7:
                bad.append(f"+{off} a group-7 register by digikit ({', '.join(hex(v) for v in g7)}, {insn.type_name}): "
                           f"'{lines[k].strip()}'")
            if use_selmap:
                n, text = sel.get(off, (0, "?"))
                want = norm(lines[k])
                if n == 4 and end - off == 6 and (m := MISREAD.search(lines[k])) and ", " in lines[k]:
                    # selmap reads some 6-byte `compute, DM(I4, M6)` and `compute, DM(k, I5)` as 4 bytes, the compute gone. It does so
                    # to stock's own (0x1c1afe, 0x1c179d, ...: 94 of 120 tried, all 94 read whole through I3), so it is selmap's fault, not the
                    # form's. The same instruction with I3 in its pointer field it reads whole: every other bit is held to the
                    # source that way
                    i = int(m[1] or m[2])
                    n, text = sel_i3(code[off:end], i, work)
                    want = want.replace(f"i{i},", "i3,").replace(f",i{i})", ",i3)")
                got = norm(FLOAT_MRF.sub(r"\1=f", text))
                if "do" in want and "until" in want:
                    same = got.startswith(want.split("do")[0] + "do")
                else:
                    same = got == want
                if n != end - off or not same:
                    bad.append(f"+{off} selmap {n}B '{text}' vs source '{lines[k].strip()}'")
        # (a source committed with its branch targets unresolved decodes fine and jumps
        # to 0 -- PING's first block did, mid-way through a change: every target must be
        # filled, scripts/sharc_resolve_jumps.py)
        src = (SHARC / f"{name}.asm").read_text(encoding="utf-8")
        bad += [f"unresolved: {m.group(0)}" for m in re.finditer(r"JUMP\s+0x0;|=\s*0x0;\s*// return address", src)]
        res[name] = {"instructions": len(offsets), "bytes": len(code), "disagreements": bad,
                     "source_sha256_matches": spec["source_sha256"] == hashlib.sha256(
                         (SHARC / f"{name}.asm").read_bytes().replace(b"\r\n", b"\n")).hexdigest()}
    entry = dk.st.decode_at(image.memory, None, dsp.ENTRY_SW)
    nop = dk.st.decode_at(image.memory, None, dsp.ENTRY_SW + 3)
    nxt = dk.st.decode_at(image.memory, None, LOOP_RESUME)
    fields = entry.fields or {}
    res["entry"] = {"type": entry.type_name, "fields": {k: v for k, v in fields.items()},
                    "len": entry.length_bytes, "nop": nop.type_name, "after": nxt.type_name}
    ok = all(not res[n]["disagreements"] and res[n]["source_sha256_matches"]
             for n in here) \
        and absent and perc_links_ok() and no_gran_link() and entry.type_name.startswith("8a") \
        and entry.length_bytes == 6 and nop.length_bytes == 2
    return {"ok": ok, "detail": res}


# -- WAVs ------------------------------------------------------------------------------------------

def wav(name, samples, seconds, wavs, what, normalise=False):
    n = int(seconds * RATE)
    pk = V.peak(samples)
    scale = 0.9 / pk if normalise and pk else 1.0
    looped = 0 < len(samples) < n
    data = V.loop_to([x * scale for x in samples], n) if looped else [x * scale for x in samples]
    path = OUT / name
    m1.write_wav(path, data, RATE)
    wavs.append({"file": str(path), "seconds": round(len(data) / RATE, 3),
                 "rendered_samples": len(samples), "looped": looped, "gain": round(scale, 4),
                 "peak": pk, "rms": V.rms(samples),
                 "what": what + (" -- LOOPED from %d rendered samples" % len(samples) if looped else "")})


# -- main ------------------------------------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--image", type=pathlib.Path,
                   default=ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")
    p.add_argument("--digikit", type=pathlib.Path,
                   default=pathlib.Path(os.environ.get("DNFW_DIGIKIT_SHARC",
                                                       ROOT.parent / "digikit-wt-sharcemu")))
    p.add_argument("--blocks", type=int, default=8)
    p.add_argument("--seconds", type=float, default=2.5)
    p.add_argument("--frame", help="a 2,688-byte frame in DSP memory order (dnfw.waverider.frame)")
    p.add_argument("--frames-be", default="", help="frames as the ColdFire holds them, comma-separated, a block each, the last held")
    p.add_argument("--frame-be", help="a frame as the ColdFire holds it at 0x80005e60 (16-bit BE)")
    p.add_argument("--frames", help="a glob of per-block frames (DSP order), sorted")
    p.add_argument("--no-selmap", action="store_true", help="skip selmap (no WSL)")
    p.add_argument("--steps", default="decode,map,voice,guard,stress,chords,smpcost,garbage,wipe,smp,stereo,sthand,strec,smear,link,rec,flexlevel,mainmark,click,fxrest,mainrec,recwhole,pvmix,tdm,stock,mnm,plate,reserve,mtune,slotedge,pageslip,lockout,scenes,lateguard,park")   # v0.27: shft, gran removed; v0.45: ping removed   # voice: PERC
    p.add_argument("--tag", default="", help="names this run's frame WAVs and report: m5_frame_TAG_*.wav, m5_report_TAG.json")
    a = p.parse_args(argv)
    if a.seconds < 2:
        raise SystemExit("--seconds must be at least 2")
    steps = set(a.steps.split(","))
    # 2026-12-24: a name that is no step is refused; it was passed over, and the run passed on the others (or on nothing)
    import re as _re
    known = set(_re.findall(r'"([a-z0-9]+)" in steps', pathlib.Path(__file__).read_text(encoding="utf-8")))
    if steps - known:
        raise SystemExit(f"no such step: {', '.join(sorted(steps - known))}")
    OUT.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    m5 = Image(dk, dsp.section7(stock))
    stock_img = Image(dk, stock)
    s7 = OUT / "m5_section7_waverider.bin"
    s7.write_bytes(m5.stream)
    report = {"digikit": {"path": str(a.digikit), "head": dk.head}, "section7_sha256": m5.sha,
              "section7_bytes": len(m5.stream), "section7_file": str(s7),
              "placements": dsp.placements(), "blocks": a.blocks}
    results, wavs = {}, []
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = pathlib.Path(tmp)
        snap, m2mach = snapshot_path(dk, stock, work)

        if "decode" in steps:
            print("step 1: decode")
            s1 = decode_check(dk, m5, work, not a.no_selmap)
            s1["checks"] = {
                "section 7 is dnfw.waverider.dsp.section7(stock)": m5.sha == hashlib.sha256(dsp.section7(stock)).hexdigest(),
                "every instruction reads as its source to digikit and selmap, on selas's boundaries,"
                " sources match their objects; the entry decodes as a 48-bit jump + 16-bit nop": s1["ok"],
            }
            s1["ok"] = all(s1["checks"].values())
            results["1_decode"] = s1
            show(s1)
            for n in ("perc", "smp", "smear", "block_count", "ping"):
                for d in s1["detail"][n]["disagreements"][:20]:
                    print("     ", n, d)

        init = init_on(snap, m2mach, m5)
        # v0.17: the same with the Machinedrum's sine and tables already filled, as 0.7 s after
        # power-on, for runs whose track 0 is a PERC voice heard from its first blocks (a
        # second image: the warm tables must not reach the cold runs' memory)
        warm_init = []

        def warm():
            if not warm_init:
                warm_init.append(init_on(snap, m2mach, Image(dk, m5.stream), warm=True))
            return warm_init[0]
        if "map" in steps:
            print("\nstep 2: map")
            results["2_map"] = step_map(dk, snap, m2mach, m5, stock, init, sound, machines)
            show(results["2_map"])

        if "voice" in steps:
            print("\nstep 3: PERC")
            s3 = step_perc(warm(), sound, machines,
                           a.blocks, cold=init)
            results["3_perc"] = {k: v for k, v in s3.items() if k != "runs"}
            show(s3)
            runs = s3["runs"]
            for k, name in enumerate(PM.NAMES):
                r = runs[f"g{k // 8}"]
                if r["ok"]:
                    wav(f"perc_{k:02d}_{name}.wav", perc_series(r, k % 8), a.seconds, wavs,
                        f"PERC {name} (the owner's defaults, note 60, trigger on block 1): track 0's "
                        "buffer as PERC left it, bit-exact to dnfw.perc.program")
            if runs["g0"]["ok"]:
                wav("perc_amp_out.wav", runs["g0"]["amp_out"], a.seconds, wavs,
                    "TRX-BD at the amp's output, the end of the per-track chain")
            del s3, runs                        # each run holds a whole DSP memory: free them
            gc.collect()

        if "guard" in steps:
            print("\nstep 3g: the frame-time guard")
            results["3g_guard"] = step_guard(warm(), sound, machines, a.blocks)
            show(results["3g_guard"])
            gc.collect()

        if "cost" in steps:
            print("\nstep 3c: each machine's cost, one voice (v0.33)")
            results["3c_cost"] = step_cost(warm(), sound, machines)
            show(results["3c_cost"])
            gc.collect()
        if "smpcost" in steps:
            print("\nstep 3s: the sample machines' cost held (v0.86 LEAN)")
            results["3s_smpcost"] = step_smpcost(warm(), sound, machines)
            show(results["3s_smpcost"])
            gc.collect()
        if "garbage" in steps:
            print("\nstep 3g: voice state and scratch full of garbage (v0.33)")
            results["3g_garbage"] = step_garbage(warm(), sound, machines)
            show(results["3g_garbage"])
            gc.collect()
        if "slotedge" in steps:
            print("\nstep 3e: every machine-page slot at its edge words, as MIDI CCs can leave them (v0.99, Q-D-17)")
            results["3e_slotedge"] = step_slotedge(warm(), sound, machines)
            show(results["3e_slotedge"])
            gc.collect()
        if "wipe" in steps:
            print("\nstep 3w: the output guard's wipe, a poisoned P-I voice (v0.34)")
            results["3w_wipe"] = step_wipe(warm(), sound, machines)
            show(results["3w_wipe"])
            gc.collect()
        if "chords" in steps:
            print("\nstep 3k: four-note chords on each Monomachine machine, the memory clock (v0.36); "
                  "and on the sample machines ONESHOT, WERP, SLICE (v0.38)")
            results["3k_chords"] = step_chords(warm(), sound, machines, cold=init)
            show(results["3k_chords"])
            gc.collect()
        if "mainsrc" in steps:
            print("\nstep (probe): the main mix as the recorder sees it")
            results["probe_mainsrc"] = step_mainsrc(warm(), sound, machines, a.blocks)
            show(results["probe_mainsrc"])
        if "stress" in steps:
            print("\nstep 3s: the stress test (the clock made to move)")
            results["3s_stress"] = step_stress(warm(), sound, machines)
            show(results["3s_stress"])
            gc.collect()

        if "tunewords" in steps:
            print("\nstep 3t: which frame word retunes a stock note (Q-D-5)")
            results["3t_tunewords"] = step_tunewords(warm(), sound, machines)
            print(json.dumps(results["3t_tunewords"]["numbers"])[:2000])

        if "costsweep" in steps:
            print("\nstep 3w: each machine's cost over knob settings (December plan, week 1)")
            results["3w_costsweep"] = step_costsweep(warm(), sound, machines)
            show(results["3w_costsweep"])

        if "lateguard" in steps:
            print("\nstep 3d: a late block does not raise the guard's limit (audit F30)")
            results["3d_lateguard"] = step_lateguard(dk, snap, m2mach, stock, sound, machines)
            print(json.dumps(results["3d_lateguard"]["numbers"]))
            show(results["3d_lateguard"])
            gc.collect()

        if "lockout" in steps:
            print("\nstep 3l: a changed machine is not locked out by ringing samples (audit F29)")
            results["3l_lockout"] = step_lockout(dk, snap, m2mach, stock, sound, machines)
            print(json.dumps(results["3l_lockout"]["numbers"]))
            show(results["3l_lockout"])
            gc.collect()

        if "scenes" in steps:
            print("\nstep 3g: the guard's scenes: a heavy machine, a load while playing, wrapping loops (audit F31, F33, F34)")
            results["3g_scenes"] = step_scenes(dk, stock, sound, machines)
            print(json.dumps(results["3g_scenes"]["numbers"]))
            show(results["3g_scenes"])
            gc.collect()

        if "park" in steps:
            print("\nstep 3k: a silent stock voice is parked until its next trigger (audit F48, trial AB)")
            results["3k_park"] = step_park(warm(), sound, machines)
            print(json.dumps(results["3k_park"]["numbers"]))
            show(results["3k_park"])
            gc.collect()

        if "pageslip" in steps:
            print("\nstep 4p: a skipped block flips the output page too (audit F28)")
            results["4p_pageslip"] = step_pageslip(snap, m2mach, m5, stock_img)
            show(results["4p_pageslip"])

        if "mtune" in steps:
            print("\nstep 3m: our synth machines follow MASTER TUNE (Q-D-5)")
            results["3m_mtune"] = step_mtune(warm(), sound, machines)
            show(results["3m_mtune"])

        if "persist" in steps:
            print("\nstep 3p: nothing the guard does under load outlasts it (Senpai, v0.94)")
            size = [int(x) for x in os.environ.get("DNFW_PERSIST_SIZE", "").split(",") if x]   # a short diagnostic run
            results["3p_persist"] = step_persist(warm(), sound, machines, *size)
            show(results["3p_persist"])
            gc.collect()

        if "slicestatic" in steps:
            print("\nstep 3ss: SAMP onto an empty slot at a note (dreamsaremaps, v0.42)")
            sss = step_slicestatic(warm(), sound, machines, a.blocks)
            results["3ss_slicestatic"] = {k: v for k, v in sss.items() if k != "runs"}
            show(sss)
            print("     peaks:", sss["numbers"]["peaks"])
            del sss
            gc.collect()

        if "stereo" in steps and SM.STEREO:
            print("\nstep 3st: stereo samples through stock's chain (stages 2b-4)")
            sst = step_stereo(warm(), sound, machines)
            results["3st_stereo"] = {k: v for k, v in sst.items() if k != "runs"}
            show(sst)
            print("     ", {k: v for k, v in sst["numbers"].items() if k != "exact"})
            del sst
            gc.collect()

        if "smp" in steps:
            print("\nstep 3b: the sample machines")
            s3b = step_smp(warm(), sound, machines, a.blocks)   # v0.26: PERC beside them needs its tables whole (as 0.7 s after power-on)
            results["3b_smp"] = {k: v for k, v in s3b.items() if k != "runs"}
            show(s3b)
            mr = s3b["runs"]["mixed"]
            if mr["ok"]:
                for t, what in ((0, "SNARE reversed"), (1, "GRID on BEAT"), (4, "HAT looping")):
                    wav(f"smp_{t}.wav", smp_series(mr, t), a.seconds, wavs,
                        f"the sample machines, mixed run, track {t}: {what}")
            del s3b, mr
            gc.collect()

        if "link" in steps:
            print("\nstep 3c: the sample link")
            results["3c_link"] = {k: v for k, v in step_link(snap, m2mach, m5, stock_img, sound, machines,
                                                             a.blocks).items() if k != "runs"}
            gc.collect()
            show(results["3c_link"])

        if "rec" in steps:
            print("\nstep 3d: the recorder")
            results["3d_rec"] = step_rec(init, sound, machines, a.blocks)
            gc.collect()
            show(results["3d_rec"])

        if "flexlevel" in steps:
            print("\nstep 3f: a FLEX take's level (v0.50)")
            results["3f_flexlevel"] = step_flexlevel(init, sound, machines)
            gc.collect()
            show(results["3f_flexlevel"])

        if "strec" in steps and SM.STEREO:
            print("\nstep 3sr: stereo recording (CHAN STEREO)")
            results["3sr_strec"] = step_strec(init, sound, machines)
            gc.collect()
            show(results["3sr_strec"])
            print("     ", results["3sr_strec"]["numbers"])

        if "sthand" in steps and SM.STEREO:
            print("\nstep 3sh: a stereo chord struck as another ends (v1.23)")
            results["3sh_sthand"] = step_sthand(init, sound, machines)
            gc.collect()
            show(results["3sh_sthand"])
            print("     ", results["3sh_sthand"]["numbers"])

        if "smear" in steps:
            print("\nstep 3sm: SMEAR (type 32)")
            results["3sm_smear"] = step_smear(warm(), sound, machines, dk=dk, stock=stock)
            gc.collect()
            show(results["3sm_smear"])

        if "mainmark" in steps:
            print("\nstep 3g: FLEX takes of MAIN and IN marked and made up on playback (v0.66)")
            results["3g_mainmark"] = step_mainmark(init, sound, machines)
            gc.collect()
            show(results["3g_mainmark"])

        if "click" in steps:
            print("\nstep 3k: the metronome's click, after the MAIN tap (v1.17)")
            results["3k_click"] = step_click(init, sound, machines, snap, m2mach, stock_img)
            gc.collect()
            show(results["3k_click"])

        if "fxrest" in steps:
            print("\nstep 3x: silent send effects rest, and wake in the same block (v1.17)")
            results["3x_fxrest"] = step_fxrest(warm(), sound, machines, snap, m2mach, dk)
            gc.collect()
            show(results["3x_fxrest"])

        if "mainrec" in steps:
            print("\nstep 3m: MAIN recorded, previewed and played, in the instrument's order (v0.38)")
            results["3m_mainrec"] = step_mainrec(init, sound, machines, a.blocks)
            gc.collect()
            show(results["3m_mainrec"])

        if "recwhole" in steps:
            print("\nstep 3r: whole takes, the ColdFire's link at work while they record (v0.39)")
            results["3r_recwhole"] = step_recwhole(init, sound, machines, a.blocks)
            gc.collect()
            show(results["3r_recwhole"])

        if "reserve" in steps:
            print("\nstep 3q: the sample voices' reserve against PERC's time (v0.91)")
            results["3q_reserve"] = step_reserve(warm, sound, machines, dk, snap, m2mach, stock)
            gc.collect()
            show(results["3q_reserve"])

        if "plate" in steps:
            print("\nstep 3p: the plate reverb in the stock core's place (v0.91)")
            results["3p_plate"] = step_plate(warm, sound, machines, stock_warm=lambda: init_on(snap, m2mach, stock_img, warm=True))
            gc.collect()
            show(results["3p_plate"])

        if "pvmix" in steps:
            print("\nstep 3f: the recorder's preview (after the engine's mix)")
            results["3f_pvmix"] = step_pvmix(snap, m2mach, m5, stock_img)
            gc.collect()
            show(results["3f_pvmix"])

        if "tdm" in steps:
            print("\nstep 3e: the fast link (TDM)")
            results["3e_tdm"] = step_tdm(init, sound, machines, a.blocks)
            gc.collect()
            show(results["3e_tdm"])

        if "stock" in steps:
            print("\nstep 4: types 0-4 unchanged")
            results["4_stock"] = step_stock(snap, m2mach, m5, stock_img, sound, machines,
                                            max(3, a.blocks // 2))
            show(results["4_stock"])
            print("\nstep 4b: stock filter types 0-5 unchanged")
            results["4b_filters"] = step_filters_stock(snap, m2mach, m5, stock_img, sound, machines,
                                                       max(3, a.blocks // 2))
            show(results["4b_filters"])

        if "shft" in steps:
            print("\nstep 7: SHFT")
            results["7_shft"] = step_shft(warm(), sound, machines, a.blocks)     # (track 0 is PERC)
            show(results["7_shft"])

        if "gran" in steps:
            print("\nstep 7b: GRAN")
            results["7b_gran"] = step_gran(warm(), sound, machines)             # (track 0 is PERC)
            show(results["7b_gran"])

        if "mnm" in steps:
            print("\nstep 8: the Monomachine machines (v0.26)")
            results["8_mnm"] = step_mnm(warm(), sound, machines, a.blocks)
            show(results["8_mnm"])

        frames = load_frames(a)
        if "frame" in steps and not frames:
            # 2026-12-22: a step asked for that cannot run fails. Until now it was passed over in silence, and the
            # gate's part "mnm,frame", which gives no frame, passed on mnm alone (since the parts of v0.28)
            results["5_frame"] = {"ok": False, "checks": {"a frame was given (--frame, --frame-be, --frames)": False}}
            print("\nstep 5: the caller's frame(s)")
            show(results["5_frame"])
        if frames and "frame" in steps:
            print("\nstep 5: the caller's frame(s)")
            sep = f"_{a.tag}_" if a.tag else "_"
            s5 = step_frame(warm(), frames, a.blocks)      # 2026-12-22: tables whole, or no voice of ours runs
            results["5_frame"] = {k: v for k, v in s5.items() if k != "run"}
            show(s5)
            run = s5["run"]
            if run["ok"] and s5["numbers"]["type5_tracks"]:
                t = s5["numbers"]["type5_tracks"][0]
                wav(f"m5_frame{sep}perc.wav", perc_series(run, t), a.seconds, wavs,
                    f"the caller's frame: track {t}'s buffer as PERC left it")
                wav(f"m5_frame{sep}amp_out.wav", run["amp_out"], a.seconds, wavs,
                    "the caller's frame: track 0 at the amp's output")

    ok = bool(results) and all(r.get("ok") for r in results.values())
    report["steps"] = results
    report["wavs"] = wavs
    report["wall_s"] = round(time.perf_counter() - t_start)
    report["result"] = "PASS" if ok else "FAIL"
    (OUT / (f"m5_report_{a.tag}.json" if a.tag else "m5_report.json")).write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print("\nWAVs:")
    for w in wavs:
        print(f"  {w['file']}  {w['seconds']} s, peak {w['peak']:.4g} -- {w['what']}")
    print(f"\n  {report['result']}  ({report['wall_s']} s; report: out/waverider/m5_report.json)")
    return 0 if ok else 1


def show(step):
    for k, v in step.get("checks", {}).items():
        print(f"  {'PASS' if v else 'FAIL'}  {k}")


# -- step 2 -------------------------------------------------------------------------------------------

def step_map(dk, snap, m2mach, m5: Image, stock: bytes, init, sound, machines) -> dict:
    rec0 = V.track_record(0)

    def unpack(runner, frame, hooks=None):
        r = m4.unpack_call(runner, frame)
        fx.run(r, 2_000_000, fixups(hooks), stop_at=[0x1C3044])
        return r

    got = {}
    window = None
    for t, idx, val in ((0, WAV1, 0x7812), (0, TBL1, 0x0100), (1, WAV1, 0x1234), (3, TBL1, 0x0100),
                        (15, WAV1, 0x4321)):
        f = base_frame(sound, machines, others={t: 5} if t else None,
                       overrides=None if t else {idx: val})
        if t:
            f.param(t, idx, val)
        r = unpack(init, f.to_bytes())
        got[f"track {t} param {idx} = {val:#06x} -> frame copy +{FR.slot_offset(t, idx)}"] = (
            frame_word(r.state, FR.slot_offset(t, idx)), val)
        if t == 0:
            w = [m2.word(r.state, rec0 + 4 * k) for k in range(0x9C // 4 + 1)]
            window = w if window is None else window
            got[f"track 0 param {idx} = {val:#06x}: record machine window unchanged"] = (w == window, True)
    notes = {}
    for note in (0x3C00, 0x4800, 0x3C80):
        r = unpack(init, base_frame(sound, machines, note=note).to_bytes())
        notes[hex(note)] = V.bits_f32(m2.word(r.state, NOTE_CELL) or 0)
    clamp = []
    r = unpack(init, base_frame(sound, machines).to_bytes(),
               {CLAMP_MIN: lambda rr: clamp.append((m2.word_reg(rr, "R2"), m2.word_reg(rr, "R0")))})
    type_m5 = m2.word(r.state, rec0 + V.TRACK_MACHINE)
    # field 84 + 2t is what the clamp sees: set it to 3 for track 0, and read R2 there
    f = base_frame(sound, machines)
    f.header(84, 0, 3)
    seen = []
    unpack(init, f.to_bytes(), {CLAMP_MIN: lambda rr: seen.append(m2.word_reg(rr, "R2"))})
    # control: the same frame on an image without the lookup patch
    nolook = bytearray(m5.stream)
    bootstream.write_span(nolook, dsp.dm_to_load(dsp.LOOKUP16_DM + 20), struct.pack("<I", 0))
    ctl = init_on(snap, m2mach, Image(dk, bytes(nolook)))
    type_ctl = m2.word(unpack(ctl, base_frame(sound, machines).to_bytes()).state, rec0 + V.TRACK_MACHINE)
    # our spans, as the runner's memory holds them after init
    spans, rdy_word = {}, None
    for what, at, payload in dsp.spans() + dsp.l2_spans():
        dm = at - dsp.LOAD_ALIAS if at >= dsp.LOAD_ALIAS else at
        words = [m2.word(init.state, dm + 4 * k) for k in range(len(payload) // 4)]
        want = [struct.unpack_from("<I", payload, 4 * k)[0] for k in range(len(payload) // 4)]
        # init_on's own word: the image must hold 0 there (a new session) and the runner 1 (its tables are in place)
        rdy = PL.layout().md.C["rdy"]
        if dm <= rdy < dm + len(payload):
            rdy_word = (want[(rdy - dm) // 4], words[(rdy - dm) // 4])
            want[(rdy - dm) // 4] = 1
        spans[what] = sum(1 for x, y in zip(words, want) if x != y)
    clamp_imm = bootstream.read_span(m5.stream, dsp.sw_to_load(0x1C294A), 4).hex()
    checks = {
        "WAV1 and TBL1 are in the unpack's frame copy at 0x25c48c + 220/222 + 146t, verbatim; "
        "a type-5 record's machine window does not carry them": all(v == w for v, w in got.values()),
        "the trig note lands in the note cell as float semitones (60, 72, 60.5)":
            notes == {"0x3c00": 60.0, "0x4800": 72.0, "0x3c80": 60.5},
        "a type-5 frame reaches record +0x1b4 as 5, with the stock clamp": type_m5 == 5,
        "the stock clamp min(R2, 4) reads frame field 84 + 2t, not the machine type (3 in -> R2 = 3)":
            bool(seen) and seen[0] == 3 and bool(clamp) and clamp[0] == (0, 4),
        "control: without the lookup patch, type 5 is squashed to 0 (FM Tone)": type_ctl == 0,
        "every span we add reads back, after init, as the image put it": all(v == 0 for v in spans.values()),
        "the image starts the tables' ready flag at 0 (a new session), and only the bench sets it": rdy_word == (0, 1),
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"fields": {k: {"got": v, "want": w} for k, (v, w) in got.items()},
                        "note_cell": notes, "clamp_R2_R0_track0_init_frame": clamp[:1],
                        "clamp_R2_with_field84_3": seen[:1], "type_with_lookup": type_m5,
                        "type_without_lookup": type_ctl, "span_word_mismatches": spans,
                        "clamp_parcel_at_0x1c294a": clamp_imm}}


# -- step 3: PERC (docs/perc.md) -------------------------------------------------------------------

PERC_TYPE_SLOT = PM.TYPE_REC[1]         # DRIF: TYPE
RETRIG = 4                              # the retrigger run's second note
FX_ON = (0.8, 0.6, 0.5, 0.9, 0.3, 0.4, 0.7)   # AMD AMF EQF EQG FLTF FLTW FLTQ, every effect on
LEAVE = (3, 5)                          # the leave run: FM Tone in the frames of blocks 3-4 (the
                                        # record follows a block later: PERC again from block 6)
TYPE_SWITCH = 3                         # the type-switch run turns TYPE at this block, no new note


def perc_type_word(k: int) -> int:
    """the frame word that selects machine K (as dnfw.perc.live.Harness sets it)"""
    knob = (k * 128 + 127) // PM.N
    while (knob * PM.N) >> 7 != k:
        knob -= 1
    return knob << 8


def perc_words(k: int, params=None, fx=None) -> dict:
    """frame slot -> word for machine K with PARAMS (eight 0..1, default the owner's) and
    the track effects FX (seven 0..1, default all off)"""
    params = PL.defaults(PM.NAMES[k]) if params is None else params
    out = {PERC_TYPE_SLOT: perc_type_word(k)}
    for (_rid, slot, lo, top), x in zip(PM.PARAMS + PM.FX_PARAMS, list(params) + list(fx or PL.FX_OFF)):
        out[slot] = PL.word_of(x, top, lo)
    return out


def perc_series(run, t) -> list[float]:
    return [x for blk in run["perc"] if t in blk for x in blk[t]["out"]]


def perc_exact(run) -> tuple[int, int, int]:
    """(type-5 voice-blocks checked, output words differing, state words differing)"""
    n = o = st = 0
    for blk in run["perc"]:
        for v in blk.values():
            n += 1
            o += v["out_mismatches"]
            st += v["state_mismatches"]
    return n, o, st


def step_perc(init, sound, machines, blocks, cold=None) -> dict:
    def frames(k, note=0x3C00, trig=(1,), params=None, others=None, other_words=None):
        def fb(b):
            f = base_frame(sound, machines, overrides=perc_words(k, params), note=note, trigger=b in trig,
                           others=others, trigger_others=True)
            for t, words in (other_words or {}).items():
                for slot, w in words.items():
                    f.param(t, slot, w)
            return f.to_bytes()
        return fb

    # the 25 Machinedrum machines (v0.17), eight tracks at a time (track t of group g plays
    # machine 8 g + t, all triggered on block 1): four runs, up to eight PERC slots busy
    runs = {}
    groups_n = (PM.N + 7) // 8
    for g in range(groups_n):
        t0 = time.perf_counter()
        n_g = min(8, PM.N - 8 * g)
        runs[f"g{g}"] = run_blocks(init, frames(8 * g, others={t: 5 for t in range(1, n_g)},
                                               other_words={t: perc_words(8 * g + t) for t in range(1, n_g)}),
                                   blocks)
        print(f"    machines {8 * g}-{8 * g + n_g - 1}: {round(time.perf_counter() - t0)} s", flush=True)
    rs = PM.NAMES.index("TRX-RS")
    sd = PM.NAMES.index("TRX-SD")
    hh = PM.NAMES.index("EFM-HH")
    runs["note60"] = run_blocks(init, frames(rs), blocks)
    runs["single_sd"] = run_blocks(init, frames(sd), blocks)
    runs["note72"] = run_blocks(init, frames(rs, note=0x4800), blocks)
    # v0.17: the Machinedrum's sine, which the DSP fills itself 1,024 words a block
    # v1.17: (its control: before the first block the 2^x table is not whole, so a pass is the DSP's own work)
    exp2_before = [m2.word((cold or init).state, PL.layout().T["exp2"] + 4 * k) for k in range(PM.EXP2_N)]
    runs["sine"] = run_blocks(cold or init, frames(0, trig=()), MDK.Z_N // MDK.Z_PER_BLOCK + 1)
    # 2026-12-30 (GitHub issue 11): the first block of a session finds the ready word DDR kept from before a restart: it is
    # cleared and nothing decoded, then or in the next block (its flag, loaded as zero, says the session is new)
    Lz, seen = PL.layout().md, []

    def restarted(r_):
        if not seen:
            m2.poke(r_.state, Lz.C["rdy"], 0)
            m2.poke(r_.state, Lz.ready, SM.TABLE_MAGIC)
        seen.append(1)
    runs["stale_ready"] = run_blocks(cold or init, frames(0, trig=()), 2, extra_hooks={dsp.PERC_SW: restarted})
    zst = runs["stale_ready"].pop("state", None)
    stale_ok = bool(runs["stale_ready"]["ok"] and len(seen) == 2 and runs["sine"]["ok"]
                    and [m2.word(zst.state, a) or 0 for a in (Lz.ready, Lz.C["fill"], Lz.C["rdy"])] == [0, 0, 1])
    runs["retrig"] = run_blocks(init, frames(sd, trig=(1, RETRIG)), blocks)
    runs["silent"] = run_blocks(init, frames(0, trig=()), blocks)
    # TYPE turned mid-note: the voice keeps the machine its note latched
    # (only TYPE moves: the parameters stay TRX-BD's, which the voice goes on reading)
    runs["type_switch"] = run_blocks(init, lambda b: base_frame(
        sound, machines, overrides={**perc_words(0), PERC_TYPE_SLOT: perc_type_word(0 if b < TYPE_SWITCH else hh)},
        trigger=b == 1).to_bytes(), blocks)
    # every parameter at its top, and at its bottom, on an FM machine and a TRX one
    # v0.12: the track effects, every one on (AM, EQ boost, high and low pass, resonance)
    runs["fx"] = run_blocks(init, lambda b: base_frame(
        sound, machines, overrides=perc_words(sd, fx=FX_ON), trigger=b == 1).to_bytes(), blocks)
    # v0.12: the track leaves PERC while it rings and comes back with no new note: silent
    runs["leave"] = run_blocks(init, lambda b: base_frame(
        sound, machines, t0=0 if LEAVE[0] <= b < LEAVE[1] else 5, overrides=perc_words(sd),
        trigger=b == 1).to_bytes(), blocks)
    runs["tops"] = run_blocks(init, frames(PM.NAMES.index("EFM-CB"), params=[1.0] * 8), blocks)
    runs["bottoms"] = run_blocks(init, frames(PM.NAMES.index("TRX-CY"), params=[0.0] * 8), blocks)
    # v0.31: a Machinedrum voice rests once the chain's block has stayed silent
    # PP.MNM_QUIET_BLOCKS blocks (as the Monomachine's, v0.29), and its next note wakes it.
    # GND-SN with every control at its top never decays; the chain's silence is made right
    # after track 0's amp, as in step_mnm's rest run. The control: the same without it.
    # audit F62 (trial AI) and pass 25 (trial AJ): a note rests early only once it has been heard, so the chain is
    # hushed from block HUSH_FROM, after the note has sounded through it, as in step_mnm (before, from block 0: a
    # note never heard, which since AI rests only after PP.MNM_PRE_BLOCKS)
    HUSH_FROM = 4
    rest_at = PP.MNM_QUIET_BLOCKS + HUSH_FROM + 4
    sn = PM.NAMES.index("GND-SN")
    hushed = {"on": True}

    def hush(r):
        if hushed["on"] and HUSH_FROM + 1 <= len(r_seen) < rest_at - 1:
            buf = m2.word(r.state, PP.BUFFERS) or 0
            for k in range(BLOCK):
                m2.poke(r.state, buf + 4 * k, 0)
    r_seen = []
    runs["rest"] = _slim(run_blocks(init, frames(sn, trig=(1, rest_at), params=[1.0] * 8), rest_at + 3,
                                    extra_hooks={dsp.SMP_SW: lambda r: r_seen.append(1), AMP_RETURN: hush}))
    hushed["on"] = False
    runs["rest_ctl"] = _slim(run_blocks(init, frames(sn, trig=(1,), params=[1.0] * 8), rest_at + 3))
    ok_runs = all(r["ok"] for r in runs.values())
    exact = {k: perc_exact(r) for k, r in runs.items() if r["ok"]}
    peaks = {PM.NAMES[k]: V.peak(perc_series(runs[f"g{k // 8}"], k % 8)) if runs[f"g{k // 8}"]["ok"] else None
             for k in range(PM.N)}
    m0 = runs["g0"]
    zc60 = zero_crossings(perc_series(runs["note60"], 0)) if runs["note60"]["ok"] else 0
    zc72 = zero_crossings(perc_series(runs["note72"], 0)) if runs["note72"]["ok"] else 0
    groups = [sorted({t for blk in runs[f"g{g}"]["perc"] for t in blk}) if runs[f"g{g}"]["ok"] else []
              for g in range(groups_n)]
    sine_ok = exp2_ok = False
    if runs["sine"]["ok"]:
        st = runs["sine"]["state"].state
        L = PL.layout()
        whole = [struct.unpack("<I", struct.pack("<f", v))[0] for v in PM.table_exp2()]
        exp2_ok = exp2_before != whole and [m2.word(st, L.T["exp2"] + 4 * k) for k in range(PM.EXP2_N)] == whole
        got = [round(V.bits_f32(m2.word(st, L.md.T["sine"] + 4 * k) or 0) * 2 ** 23) for k in range(MDK.SINE_N)]
        sine_ok = got == MDK.md_sine_words()
        # and the packed tables, unpacked into their floats (unpack_fill), word for word
        from dnfw.md import bench as MDB
        want = MDB.table_mem(L.md)
        lo, hi = L.md.tables, L.md.tables + 4 * MDK.Z_N      # (v0.26: what ships is elsewhere)
        tables_ok = all((m2.word(st, a) or 0) == want.get(a, 0) for a in range(lo, hi, 4))
        sine_ok = sine_ok and tables_ok
    runs["sine"].pop("state", None)
    sw = runs["type_switch"]
    sw_state = [blk[0]["out"] for blk in sw["perc"] if 0 in blk] if sw["ok"] else []
    base = perc_series(runs["g0"], 0)
    sw_series = perc_series(sw, 0)
    rt = perc_series(runs["retrig"], 0)
    one = perc_series(runs["single_sd"], 0)
    silent = perc_series(runs["silent"], 0)
    trig_bits = [x[0]["trig"] for x in m0["t5_inputs"] if 0 in x] if m0["ok"] else []
    fxs = perc_series(runs["fx"], 0)
    def rest_pk(name, b):
        r = runs[name]
        return V.peak(r["perc"][b][0]["out"]) if r["ok"] and b < len(r["perc"]) and 0 in r["perc"][b] else None
    rest_quiet = rest_pk("rest", rest_at - 2)
    rest_ctl = rest_pk("rest_ctl", rest_at - 2)
    rest_wake = max((rest_pk("rest", b) or 0.0) for b in (rest_at, rest_at + 1))
    lv = runs["leave"]
    back = [x for b, blk in enumerate(lv["perc"]) if b >= LEAVE[1] and 0 in blk for x in blk[0]["out"]] if lv["ok"] else []
    before = [x for b, blk in enumerate(lv["perc"]) if b < LEAVE[0] and 0 in blk for x in blk[0]["out"]] if lv["ok"] else []
    n = {"perc_exact_voice_blocks_out_state_mismatches": exact,
         "peaks_by_machine": peaks,
         "loop_entries_m0": m0.get("loop_entries"),
         "trig_bits_m0": trig_bits,
         "zero_crossings_TRX-RS_note60_note72": (zc60, zc72),
         "tracks_rendered_per_group": groups,
         "model_steps_per_block": {k: max((v["model_steps"] for blk in r["perc"] for v in blk.values()), default=0)
                                   for k, r in runs.items() if r["ok"]},
         "amp_out_peak_m0": V.peak(m0["amp_out"]) if m0["ok"] else None,
         "silent_peak": V.peak(silent) if silent else 0.0,
         "rest_quiet_control_wake": (rest_quiet, rest_ctl, rest_wake),
         "instructions_per_block_m0": round(m0.get("instructions", 0) / max(blocks, 1)),
         "wall_s": {k: r.get("wall_s") for k, r in runs.items()},
         "halts": {k: r.get("halt") for k, r in runs.items() if not r["ok"]}}
    checks = {
        "every run returns every block": ok_runs,
        "PERC is entered by the image's own JUMP (the block counter's), once a block":
            m0.get("loop_entries") == blocks,
        "the trigger bit is seen on the trigger block only": trig_bits == [b == 1 for b in range(len(trig_bits))],
        "every type-5 track's buffer and state, every block of every run, are bit-exact to "
        "dnfw.perc.program run on the DSP's memory at PERC's entry":
            ok_runs and all(v[0] > 0 and v[1] == 0 and v[2] == 0 for k, v in exact.items() if k != "silent")
            and exact.get("silent", (0, 1, 1))[1:] == (0, 0),
        # (TRX-MA's shaker builds up over a second: 0.004 in its first 8 blocks, as the MD's)
        f"all {PM.N} Machinedrum machines sound at the Machinedrum's defaults (peak > 0.002 within {blocks} blocks)":
            all(v is not None and v > 0.002 for v in peaks.values()),
        "v0.17: the DSP's sine is the Machinedrum's own table, and its unpacked tables the firmware's, word for word, once filled": sine_ok,
        "a tables' ready word left from before a restart is cleared in the first block, nothing decoded on it": stale_ok,
        "v1.17: the DSP's 2^x table, made from the 16 words that ship, is the whole table word for word": exp2_ok,
        "nothing is non-finite or above 4.0 in any PERC buffer":
            ok_runs and all(math.isfinite(x) and abs(x) <= 4.0 for r in runs.values() for blk in r["perc"]
                            for v in blk.values() for x in v["out"]),
        "TRX-BD is heard at the amp's output (peak > 0.02)": bool(n["amp_out_peak_m0"]) and n["amp_out_peak_m0"] > 0.02,
        "v0.17: the note does not tune a Machinedrum machine (as on the Machinedrum): note 72 is note 60":
            zc72 == zc60 > 0,
        "up to eight PERC tracks at once are all rendered, in each group":
            groups == [list(range(min(8, PM.N - 8 * g))) for g in range(groups_n)],
        "TYPE turned mid-note leaves the note on its machine (track 0 identical to the untouched TRX-BD's)":
            bool(sw_series) and sw_series == base,
        "a second note restarts the voice (the retrigger run departs from the single note's at it)":
            bool(rt) and rt[:BLOCK * RETRIG] == one[:BLOCK * RETRIG] and rt[BLOCK * RETRIG:] != one[BLOCK * RETRIG:],
        "control: no trigger is silent (every PERC sample 0)": bool(silent) and all(x == 0.0 for x in silent),
        "v0.12: the track effects change the sound (every one on: the block differs from TRX-SD's own)":
            bool(fxs) and bool(one) and fxs != one and all(math.isfinite(x) for x in fxs),
        "v0.31: a Machinedrum voice whose sound has died away after the chain rests (renders nothing), "
        "its next note wakes it; the control, never hushed, still renders":
            rest_quiet == 0.0 and rest_ctl is not None and rest_ctl > 0.005 and rest_wake > 0.005,
        "v0.12: a track that leaves PERC while it rings is silent when it comes back with no note":
            bool(before) and V.peak(before) > 0.005 and len(back) >= BLOCK * 2
            and all(x == 0.0 for x in back),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": n, "runs": runs}


# -- step 3g: the frame-time guard (v0.27, dnfw.perc.guard) ---------------------------------------

def _after_emuclk(name: str) -> list[int]:
    """sw addresses of the instructions after each `R8 = EMUCLK;` in NAME.asm (its object's offsets)."""
    spec = json.loads((SHARC / f"{name}.json").read_text(encoding="utf-8"))
    src = [ln.split("//", 1)[0].strip() for ln in (SHARC / f"{name}.asm").read_text().splitlines()]
    src = [c for c in src if c and not c.startswith(".") and not c.endswith(":")]
    offs = spec["instruction_offsets"]
    assert len(offs) == len(src), f"{name}: {len(offs)} offsets, {len(src)} instructions"
    base = int(spec["load_sw"], 0) if isinstance(spec["load_sw"], str) else spec["load_sw"]
    return [base + offs[k + 1] // 2 for k, c in enumerate(src) if c == "R8 = EMUCLK;"]


def _fade_ramp(last: float) -> list:
    """v0.91: perc.guard._fade's block from LAST (float32): a 32nd of it off each sample, the last 0
    (a last sample not finite or 2 or more in size: zeros)"""
    import numpy as _np
    x = _np.float32(last)
    if not _np.isfinite(x) or abs(x) >= 2.0:
        x = _np.float32(0.0)
    d = _np.float32(x * _np.float32(1.0 / 32.0))
    out = []
    for _ in range(32):
        x = _np.float32(x - d)
        out.append(float(x))
    return out


def _fade_in(block: list) -> list:
    """v0.94: perc.guard._fade_in's block (float32): sample j x (j + 1) / 32, the factor a running sum of 1/32"""
    import numpy as _np
    f, d, out = _np.float32(1.0 / 32.0), _np.float32(1.0 / 32.0), []
    for x in block:
        out.append(float(_np.float32(_np.float32(x) * f)))
        f = _np.float32(f + d)
    return out


def step_guard(init, sound, machines, blocks) -> dict:
    """Two PERC tracks (0: TRX-SD, 1: EFM-SD), both struck on block 1. The runner's EMUCLK does
    not move, so the guard plays every voice (control run: every block bit-exact, no skip). Then
    the clock is fed as if the frame were spent before track 1's voice from block FORCE on: its
    buffer is all zeros there, its voice state is what it was at PERC's entry (kept, not run),
    the skip counter counts those blocks, and track 0 is bit-exact throughout."""
    from dnfw.perc import guard as G
    from dnfw.perc import program as PPg
    FORCE = 3
    ALT, ALT_BLOCKS = {3, 5, 7}, 12             # v0.91: left out every other block: each a fade, the third a steal
    sd, efm = PM.NAMES.index("TRX-SD"), PM.NAMES.index("EFM-SD")
    at = _after_emuclk("perc")

    def fb(b):
        f = base_frame(sound, machines, overrides=perc_words(sd), trigger=b == 1, others={1: 5},
                       trigger_others=True)
        for slot, w in perc_words(efm).items():
            f.param(1, slot, w)
        return f.to_bytes()

    seen = {"entry": [], "exit": [], "block": [0]}

    def runs(force):
        seen["entry"].clear()
        seen["exit"].clear()
        blk = {"b": -1}

        def at_perc(r):
            blk["b"] += 1
            seen["entry"].append([m2.word(r.state, PERC_L.state + 128 + 4 * k) or 0 for k in range(PM.STATE_WORDS)])

        def at_smp(r):
            if len(seen["exit"]) < len(seen["entry"]):
                seen["exit"].append([m2.word(r.state, PERC_L.state + 128 + 4 * k) or 0 for k in range(PM.STATE_WORDS)])

        def feed(r):
            t = m2.word(r.state, PERC_L.C["t"]) or 0
            if force and t == 1 and (blk["b"] in force if isinstance(force, set) else blk["b"] >= FORCE):
                mark0 = m2.word(r.state, G.MARK0) or 0
                r.state.uregs[fx.UREG_CODES["R8"]] = fx.Const((mark0 + 0x10000000) & 0xFFFFFFFF)
        return run_blocks(init, fb, blocks if not isinstance(force, set) else ALT_BLOCKS,
                          extra_hooks={dsp.PERC_SW: at_perc, dsp.SMP_SW: at_smp, at[0]: feed})

    ctl = runs(False)
    ctl_skips = m2.word(ctl["state"].state, G.SKIPS) if ctl["ok"] else None
    ctl_exact = perc_exact(ctl) if ctl["ok"] else None
    fr = runs(True)
    skips = m2.word(fr["state"].state, G.SKIPS) if fr["ok"] else None
    t1 = [blk.get(1, {}).get("out", []) for blk in fr["perc"]] if fr["ok"] else []
    t0_bad = sum(blk[0]["out_mismatches"] + blk[0]["state_mismatches"] for blk in fr["perc"] if 0 in blk) if fr["ok"] else -1
    t1_early_bad = sum(blk[1]["out_mismatches"] + blk[1]["state_mismatches"]
                       for b, blk in enumerate(fr["perc"]) if b < FORCE and 1 in blk) if fr["ok"] else -1
    kept = fr["ok"] and all(seen["entry"][b] == seen["exit"][b] for b in range(FORCE, len(seen["exit"])))
    n = {"emuclk_reads": [hex(x) for x in at], "control_skips": ctl_skips, "control_exact": ctl_exact,
         "forced_skips": skips, "track1_peaks": [V.peak(o) if o else None for o in t1]}
    checks = {
        "the guard reads the clock twice a voice (before, after)": len(at) == 2,
        "control: with the clock still, no voice is skipped and every voice is bit-exact":
            ctl["ok"] and ctl_skips == 0 and ctl_exact[0] > 0 and ctl_exact[1:] == (0, 0),
        # v0.91: the first block left out fades from the voice's last sample to 0 (perc.guard._fade:
        # F9 = last x 1/32, then F8 -= F9 a sample, float32), every later one is silent
        "fed past the limit: track 1's first block left out fades from its last sample to 0, exactly":
            fr["ok"] and len(t1) == blocks and t1[FORCE] == _fade_ramp(t1[FORCE - 1][-1])
            and abs(t1[FORCE - 1][-1]) > 0.0,
        "... then silent (its buffer all zeros)":
            fr["ok"] and all(all(x == 0.0 for x in t1[b]) for b in range(FORCE + 1, blocks))
            and max(V.peak(t1[b]) for b in range(FORCE)) > 0.0,   # (it sounded before)
        "... its voice state kept as it was (not run)": kept,
        "... the skips counted, one a block": skips == blocks - FORCE,
        "... and track 0, and track 1 before it, bit-exact to the model": t0_bad == 0 and t1_early_bad == 0,
    }
    # v0.91: left out on blocks 3, 5 and 7, run between: each left-out block fades from the block before
    # (exactly), the third strike steals it (STEAL_STRIKES), and it stays silent from then on although
    # its steal's own block was a fade (the quiet test leaves a stolen voice resting, perc.program)
    al = runs(ALT)
    a1 = [blk.get(1, {}).get("out", []) for blk in al["perc"]] if al["ok"] else []
    a_strk = m2.word(al["state"].state, PPg.MNM_SCRATCH + PPg.STRIKES_OFF + 4) if al["ok"] else None
    a_rest = m2.word(al["state"].state, PPg.MNM_SCRATCH + PPg.RESTS_OFF + 4) if al["ok"] else None
    n.update(alt_strikes=a_strk, alt_rests=a_rest, alt_peaks=[V.peak(o) if o else None for o in a1])
    checks["v0.91: left out every other block: each left-out block a fade from the block before, exactly"] = (
        al["ok"] and len(a1) == ALT_BLOCKS and all(a1[b] == _fade_ramp(a1[b - 1][-1]) and abs(a1[b - 1][-1]) > 0.0
                                                   for b in sorted(ALT)))
    checks["v0.91: ... the voice runs between them (blocks 4 and 6 sound)"] = (
        al["ok"] and len(a1) == ALT_BLOCKS and V.peak(a1[4]) > 0.0 and V.peak(a1[6]) > 0.0)
    # v0.94 (RIFT v0.53, YT-1): back after a left-out block, its note not struck: its block fades in, exactly
    # (the model's own block x (j + 1) / 32), and its state is the model's (the fade touches only the buffer)
    am = [blk.get(1, {}).get("model_out", []) for blk in al["perc"]] if al["ok"] else []
    a_state = [blk.get(1, {}).get("state_mismatches", -1) for blk in al["perc"]] if al["ok"] else []
    checks["v0.94: ... back after each left-out block it fades in over that block, exactly"] = (
        al["ok"] and len(a1) == ALT_BLOCKS and all(a1[b] == _fade_in(am[b]) and V.peak(am[b]) > 0.0 for b in (4, 6))
        and all(a_state[b] == 0 for b in (4, 6)))
    checks["v0.94: ... while a block after one it ran is the model's own, untouched (block 2)"] = (
        al["ok"] and len(a1) == ALT_BLOCKS and a1[2] == am[2])
    checks["v0.91: ... stolen at the third strike, and silent after it (the steal's fade does not undo it)"] = (
        al["ok"] and a_strk == PPg.STEAL_STRIKES and (a_rest or 0) >= PPg.MNM_QUIET_BLOCKS
        and all(all(x == 0.0 for x in a1[b]) for b in range(max(ALT) + 1, ALT_BLOCKS)))
    # v0.29: the voices newest first. TRX-SD on slots 0, 1, 2, each struck in turn (blocks 1,
    # 3, 5: dynamic allocation), the clock fed so that only the first voice a block fits:
    # that one is always the newest note, the older ones skipped (before, slot 0 kept it)
    def ob(b):
        f = base_frame(sound, machines, overrides=perc_words(sd), trigger=b == 1, others={1: 5, 2: 5})
        for t in (1, 2):
            for slot, w in perc_words(sd).items():
                f.param(t, slot, w)
            if b == 1 + 2 * t:
                f.trigger(t)
        return f.to_bytes()
    ran = {"n": 0}

    def o_entry(r):
        ran["n"] = 0

    def o_feed(r):
        if ran["n"] >= 1:
            mark0 = m2.word(r.state, G.MARK0) or 0
            r.state.uregs[fx.UREG_CODES["R8"]] = fx.Const((mark0 + 0x10000000) & 0xFFFFFFFF)
        ran["n"] += 1
    orr = run_blocks(init, ob, 7, extra_hooks={dsp.PERC_SW: o_entry, at[0]: o_feed})

    def opk(b, t):
        return V.peak(orr["perc"][b][t]["out"]) if orr["ok"] and t in orr["perc"][b] else 0.0
    n["order_peaks"] = [[round(opk(b, t), 3) for t in range(3)] for b in range(7)]
    checks["v0.29: newest first: with time for one voice a block, the newest note plays and the older are skipped"] = (
        orr["ok"] and opk(2, 0) > 0.005 and opk(4, 1) > 0.005 and opk(4, 0) == 0.0   # (a hit is heard
        and opk(6, 2) > 0.005 and opk(6, 0) == 0.0 and opk(6, 1) == 0.0)            # from the next block)
    orr.pop("state", None)
    for r in (ctl, fr):
        r.pop("state", None)
    # v0.32: the limit from the stock's measured tail (guard.tail_limit). Each block, before
    # PERC's entry, the clock's words are set as a 666,667-cycle frame would leave them (the
    # last MARK0 a frame back) and idle_load's AFTER moved on by our time (100,000) plus a
    # tail TAIL; LIMIT is read at the sample machines' entry, after PERC's
    P = 666_667

    def limit_of(tail_d, ours=100_000):
        def at_perc(r):
            mark0 = m2.word(r.state, G.MARK0) or 0
            m2.poke(r.state, G.PREV, (mark0 - P) & 0xFFFFFFFF)
            if tail_d is not None:
                pm = m2.word(r.state, G.PREV_MARK) or 0
                m2.poke(r.state, G.OURS_END, (pm + ours) & 0xFFFFFFFF)
                pa = m2.word(r.state, G.PREV_AFTER) or 0
                m2.poke(r.state, G.AFTER, (pa + ours + tail_d) & 0xFFFFFFFF)
        got = []
        rr = run_blocks(init, fb, 3, extra_hooks={dsp.PERC_SW: at_perc,
                                                  dsp.SMP_SW: lambda r: got.append(m2.word(r.state, G.LIMIT) or 0)})
        rr.pop("state", None)
        return got

    def want(tail_pk):
        six = (P >> 1) + (P >> 4) + (P >> 5) + (P >> 7)
        lim = max(P - tail_pk - (P >> 3), P >> 2)
        return min(six, lim)
    tl = limit_of(300_000)
    tl_ctl = limit_of(None)
    tl_bad = limit_of(500_000)                 # past 0.7 P: not a reading
    pk = 300_000 - (300_000 >> 12)             # held, eased once
    n["tail_limits"] = {"tail_300k": tl, "none": tl_ctl, "tail_500k": tl_bad}
    checks["v0.32: a measured stock tail of 300,000 cycles sets LIMIT = P - tail - P/8 (below 0.6 P)"] = (
        len(tl) == 3 and tl[-1] in (want(pk), want(pk - (pk >> 12))) and tl[-1] < want(0))
    checks["v0.32: ... no reading (the idle task did not run) leaves 0.6 P, as before"] = (
        len(tl_ctl) == 3 and all(x == want(0) for x in tl_ctl))
    checks["v0.32: ... a reading past 0.7 P is not taken: 0.6 P"] = (
        len(tl_bad) == 3 and all(x == want(0) for x in tl_bad))
    return {"ok": all(checks.values()), "checks": checks, "numbers": n}


# -- step 3s: the stress test (v0.32) -----------------------------------------------------------

def step_stress(init, sound, machines) -> dict:
    """v0.32: the DSP's time under load, with the clock made to move. The runner's EMUCLK
    stands still; here every read of it in our code (the guard's, our end mark, the meter)
    gets the block's start plus K x the instructions run in the block so far, MARK0 the
    block's start and MARK our entry, a frame P apart: the guard then works as on the unit,
    K standing for what a DN2 cycle costs an instruction (memory stalls: the unit's load is
    several times its instruction count; K = 3 here, past what v0.27..v0.31 were measured
    at). Scenario A (depaffect's): sixteen PERC voices, EFM-SD, a new note on the next voice
    each block (dynamic allocation). B: four Monomachine voices (VO-6, DDRW, DENS, SID) and
    four PERC. Each block must end, our voices done by 0.8 P (the guard checks before each
    voice; one voice may run past LIMIT by its own cost), the newest note heard, voices
    left out (and counted) when time is short, nothing non-finite."""
    from dnfw.perc import guard as G
    from dnfw.mnm import machines as MMx
    K, P = 3, 666_667
    sites = set(_after_emuclk("perc")) | set(_after_emuclk("smp")) | set(_after_emuclk("smear"))
    efm = PM.NAMES.index("EFM-SD")
    td = PM.NAMES.index("TRX-BD")
    res = {}
    # v0.34 (docs/timing-model.md): the clock charged by where each access lands, as the
    # unit does (cost is memory, not instructions: docs/others-dn2-research.md), instead of
    # K an instruction: cycles = instructions + MEM_SCALE x (4 x L2 + 10 x DDR), the weights
    # complex-ping's, MEM_SCALE from the silent frame (step 3c's calibration: the unit's
    # 416,000 cycles against the runner's counts). Scenario F runs C's worst case on it.
    counts, undo_counts = _count_memory()
    # (3c's calibration, 2026-10-31: the silent block is 170,461 instructions, 1,032 L2 and
    # 26,923 DDR accesses in the runner; the unit's 416,000 cycles give S = 0.898)
    MEM_SCALE = float(os.environ.get("DNFW_MEM_SCALE", "0.9"))

    def scenario(name, blocks, frame_of, memory_clock=False):
        b_now = {"b": 0}
        ends = []

        def cycles(r):
            n = getattr(r, "steps_n", 0)
            if not memory_clock:
                return K * n
            return int(n + MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))

        def clock(r):
            base = (b_now["b"] + 1) * P
            r.state.uregs[fx.UREG_CODES["R8"]] = fx.Const((base + cycles(r)) & 0xFFFFFFFF)

        def at_dispatch(r):
            for k in ("L1", "L2", "DDR"):
                counts[k] = 0
            counts["on"] = memory_clock

        def at_perc(r):
            base = (b_now["b"] + 1) * P
            m2.poke(r.state, G.MARK0, base & 0xFFFFFFFF)
            m2.poke(r.state, G.MARK, (base + cycles(r)) & 0xFFFFFFFF)

        def at_end(r):
            pass
        hooks = {dsp.PERC_SW: at_perc, m3.DISPATCH: at_dispatch}
        hooks.update({s: clock for s in sites})
        got = {"limit": [], "end": [], "skips": []}

        def fb(b):
            b_now["b"] = b
            return frame_of(b)
        rr = run_blocks(init, fb, blocks, extra_hooks=hooks)
        st = rr.get("state")
        skips = m2.word(st.state, G.SKIPS) if rr["ok"] else None
        end = m2.word(st.state, G.OURS_END) if rr["ok"] else None
        mark0 = m2.word(st.state, G.MARK0) if rr["ok"] else None
        limit = m2.word(st.state, G.LIMIT) if rr["ok"] else None
        rr.pop("state", None)
        return rr, skips, ((end - mark0) & 0xFFFFFFFF) if end is not None else None, limit

    def a_frame(b):
        f = base_frame(sound, machines, overrides=perc_words(efm), trigger=False, others={t: 5 for t in range(1, 16)})
        for t in range(1, 16):
            for slot, w in perc_words(efm).items():
                f.param(t, slot, w)
        f.trigger(b % 16)
        return f.to_bytes()
    ra, sa, ea, la = scenario("A", 20, a_frame)
    names = ("VO-6", "DPRO-DDRW", "DPRO-DENS", "SID 6581")

    def b_frame(b):
        f = base_frame(sound, machines, overrides=perc_words(td), trigger=False,
                       others={**{t: MMx.TYPES[MMx.NAMES.index(n)] for t, n in zip(range(4), names)},
                               **{t: 5 for t in range(4, 8)}})
        for t, n in zip(range(4), names):
            for slot, w in mnm_words(MMx.NAMES.index(n)).items():
                f.param(t, slot, w)
        for t in range(4, 8):
            for slot, w in perc_words(td).items():
                f.param(t, slot, w)
        if b % 2 == 0:
            f.trigger((b // 2) % 8)
        return f.to_bytes()
    rb, sb, eb, lb = scenario("B", 16, b_frame)

    # v0.33, the worst cases (the owner's list): C, sixteen P-I voices (the heaviest
    # Machinedrum family), a new note on the next voice every block with every control
    # moving (p-locks on every step); D, sixteen Monomachine voices (VO-6 and DENS in
    # turn), the same; E, one track retriggered every block (zuzsw's RTRG at 1/80 and
    # faster) beside fifteen sounding EFM voices
    import random as _rr
    rnd = _rr.Random(80)
    pi = [k for k, n in enumerate(PM.NAMES) if n.startswith("PI-")]

    def c_frame(b):
        f = base_frame(sound, machines, overrides=perc_words(pi[0]), trigger=False, others={t: 5 for t in range(1, 16)})
        for t in range(16):
            k = pi[(t + b) % len(pi)]
            # (v0.33, Moog: a PERC track burst into noise, then all silent: the track effects
            # too, at random, the resonant filters included)
            for slot, w in perc_words(k, params=[rnd.random() for _ in range(8)],
                                      fx=[rnd.random() for _ in range(7)]).items():
                f.param(t, slot, w)
        f.trigger(b % 16)
        return f.to_bytes()
    rc, sc, ec, lc = scenario("C", 20, c_frame)
    mn = [MMx.NAMES.index("VO-6"), MMx.NAMES.index("DPRO-DENS")]

    def d_frame(b):
        f = base_frame(sound, machines, t0=MMx.TYPES[mn[0]], trigger=False,
                       others={t: MMx.TYPES[mn[t % 2]] for t in range(1, 16)})
        for t in range(16):
            for slot, w in mnm_words(mn[t % 2], [rnd.randrange(128) for _ in range(8)]).items():
                f.param(t, slot, w)
        f.trigger(b % 16)
        return f.to_bytes()
    rd, sd, ed, ld = scenario("D", 20, d_frame)

    def e_frame(b):
        f = base_frame(sound, machines, overrides=perc_words(td), trigger=False, others={t: 5 for t in range(1, 16)})
        for t in range(1, 16):
            for slot, w in perc_words(efm).items():
                f.param(t, slot, w)
        if b == 1:
            for t in range(1, 16):
                f.trigger(t)
        f.trigger(0)                            # track 0 again, every block
        return f.to_bytes()
    re_, se, ee, le = scenario("E", 16, e_frame)
    rf, sf, ef, lf = scenario("F", 20, c_frame, memory_clock=True)   # v0.34: C's worst case on the memory clock
    # v0.49 (NiKo, v0.47: an ONESHOT kick crunchy beside SID and PERC at ~85 %): G, twelve P-I
    # voices (all controls moving) and a SID on tracks 0..12, an ONESHOT (SAMP 4) on track 15,
    # the last our loop renders, on the memory clock; G0 the ONESHOT alone. The guard holds
    # the sample's time back from PERC's: its output equals G0's in every block
    sid = MMx.TYPES[MMx.NAMES.index("SID 6581")]
    one = SM.TYPE_OF["ONESHOT"]

    def g_frame(b, alone=False):
        others = {15: one} if alone else {**{t: 5 for t in range(1, 12)}, 12: sid, 15: one}
        f = base_frame(sound, machines, t0=0 if alone else 5, overrides=None if alone else perc_words(pi[0]),
                       trigger=False, others=others)
        if not alone:
            for t in range(12):
                for slot, w in perc_words(pi[(t + b) % len(pi)], params=[rnd.random() for _ in range(8)]).items():
                    f.param(t, slot, w)
            for slot, w in mnm_words(MMx.NAMES.index("SID 6581")).items():
                f.param(12, slot, w)
            f.trigger(b % 13)
        for slot, w in smp_words({SM.SAMP_REC: 4}).items():
            f.param(15, slot, w)
        if b == 1:
            f.trigger(15)
        return f.to_bytes()
    rg, sg, eg, lg = scenario("G", 16, g_frame, memory_clock=True)
    rg0, _, _, _ = scenario("G0", 16, lambda b: g_frame(b, alone=True), memory_clock=True)
    # v0.69, the guardrail (dnfw.sampler.guardrail): kits just within its LIMIT must play without
    # a voice left out, and one well past it must not (so the weights mean something). H: three
    # VO-6 tracks at two voices each (6 voices, 277,260 of 320,000), every voice sounding, all
    # controls moving; H2: seven PERC tracks (P-I, the heaviest family, 315,245); H3: eleven
    # ONESHOTs (318,043); I: sixteen VO-6 voices (739,360). All on the memory clock (F's)
    from dnfw.sampler import guardrail as GR
    vo6 = MMx.NAMES.index("VO-6")

    def vo_frame(n):
        def fr(b):
            f = base_frame(sound, machines, t0=MMx.TYPES[vo6], trigger=False,
                           others={t: MMx.TYPES[vo6] for t in range(1, n)})
            for t in range(n):
                for slot, w in mnm_words(vo6, [rnd.randrange(128) for _ in range(8)]).items():
                    f.param(t, slot, w)
            if b == 1:
                for t in range(n):
                    f.trigger(t)
            return f.to_bytes()
        return fr
    n_vo = GR.LIMIT // GR.weight(MMx.TYPES[vo6])          # the VO-6 tracks the limit allows (v0.72: 4)
    rh, sh, eh, _ = scenario("H", 16, vo_frame(2 * n_vo), memory_clock=True)

    def h2_frame(b):
        f = base_frame(sound, machines, overrides=perc_words(pi[0]), trigger=False,
                       others={t: 5 for t in range(1, 7)})
        for t in range(7):
            for slot, w in perc_words(pi[t % len(pi)]).items():
                f.param(t, slot, w)
        if b == 1:
            for t in range(7):
                f.trigger(t)
        return f.to_bytes()

    def h3_frame(b):
        f = base_frame(sound, machines, t0=one, trigger=False, others={t: one for t in range(1, 11)})
        for t in range(11):
            for slot, w in smp_words({SM.SAMP_REC: 4}).items():
                f.param(t, slot, w)
        if b == 1:
            for t in range(11):
                f.trigger(t)
        return f.to_bytes()
    rh2, sh2, eh2, _ = scenario("H2", 16, h2_frame, memory_clock=True)
    rh3, sh3, eh3, _ = scenario("H3", 16, h3_frame, memory_clock=True)
    ri, si, ei, _ = scenario("I", 16, vo_frame(16), memory_clock=True)
    gr_h = n_vo * GR.weight(MMx.TYPES[vo6])
    gr_h2 = 7 * GR.weight(5)
    gr_h3 = 11 * GR.weight(one)
    undo_counts()

    def smp_out(rr, t):
        return [blk.get(t, {}).get("out") for blk in rr.get("smp", [])] if rr["ok"] else []
    g_one, g0_one = smp_out(rg, 15), smp_out(rg0, 15)
    g_same = bool(g_one) and len(g_one) == len(g0_one) and all(a == b for a, b in zip(g_one, g0_one))
    g_heard = sum(1 for o in g0_one[2:] if o and V.peak(o) > 1e-5)

    def newest_heard(rr, every):
        if not rr["ok"]:
            return 0.0
        hits = tot = 0
        for b in range(2, len(rr["perc"])):
            t = (b - 1) % every if every == 16 else None
            if t is None:
                continue
            tot += 1
            blk = rr["perc"][b]
            if t in blk and V.peak(blk[t]["out"]) > 0.001:
                hits += 1
        return hits / max(tot, 1)
    fin = all(math.isfinite(x) for rr in (ra, rb, rc, rd, re_) if rr["ok"] for blk in rr["perc"]
              for v in blk.values() for x in v["out"])
    fin_bufs = all(math.isfinite(x) for rr in (rc, rd, re_) if rr["ok"] for blk in rr["buffers"]
                   for t in range(16) for x in blk[t])
    n = {"K": K, "skips": {"A": sa, "B": sb}, "our_end_over_P": {"A": ea and round(ea / P, 3), "B": eb and round(eb / P, 3)},
         "limit": {"A": la, "B": lb}, "newest_heard_A": newest_heard(ra, 16),
         "instructions_per_block": {"A": ra.get("instructions", 0) // 20, "B": rb.get("instructions", 0) // 16}}
    n.update({"skips_worst": {"C": sc, "D": sd, "E": se, "F": sf},
              "our_end_over_P_worst": {k: v and round(v / P, 3) for k, v in (("C", ec), ("D", ed), ("E", ee), ("F", ef))},
              "memory_clock_scale": MEM_SCALE})
    n.update({"G": {"skips": sg, "our_end_over_P": eg and round(eg / P, 3), "oneshot_same_as_alone": g_same,
                    "oneshot_blocks_heard": g_heard}})
    n.update({"guardrail": {"limit": GR.LIMIT, "H": {"weight": gr_h, "skips": sh, "our_end_over_P": eh and round(eh / P, 3)},
                            "H2": {"weight": gr_h2, "skips": sh2, "our_end_over_P": eh2 and round(eh2 / P, 3)},
                            "H3": {"weight": gr_h3, "skips": sh3, "our_end_over_P": eh3 and round(eh3 / P, 3)},
                            "I": {"skips": si, "our_end_over_P": ei and round(ei / P, 3)}}})
    fin_f = rf["ok"] and all(math.isfinite(x) for blk in rf["buffers"] for t in range(16) for x in blk[t])
    checks = {
        "every block of both returns": ra["ok"] and rb["ok"],
        "our voices done by 0.8 of the frame in both (the guard's limit holds under load)":
            ea is not None and eb is not None and ea <= 0.8 * P and eb <= 0.8 * P,
        "v0.33, the worst cases: every block of C (16 P-I, all controls and track effects moving), D (16 VO-6/DENS, "
        "all controls moving) and E (a retrigger every block beside 15 voices) returns":
            rc["ok"] and rd["ok"] and re_["ok"],
        "v0.33: in each, our voices done by 0.8 of the frame (the guard leaves voices out instead)":
            all(x is not None and x <= 0.8 * P for x in (ec, ed, ee)),
        "v0.33: in C and D, with time short, voices are left out and counted": bool(sc) and bool(sd),
        "v0.33: every track buffer finite, no NaN, in C, D and E": fin_bufs,
        "v0.34: F (C's case on the memory-cost clock): every block returns, our voices done by 0.8 of the "
        "frame, voices left out and counted, every buffer finite":
            rf["ok"] and ef is not None and ef <= 0.8 * P and bool(sf) and fin_f,
        "v0.49: G (12 P-I voices and a SID beside an ONESHOT on track 15, the memory clock): every block "
        "returns, voices are left out (PERC's), and the ONESHOT's output is, block for block, its output alone "
        "(G0): never left out": rg["ok"] and rg0["ok"] and bool(sg) and g_same and g_heard >= 10,
        "v0.69, the guardrail: H (as many VO-6 tracks as the limit allows, two voices each), H2 (seven P-I tracks) and H3 (eleven "
        "ONESHOTs), kits within its LIMIT, play every block with no voice left out; I (sixteen VO-6 voices, past "
        "it) does not":
            rh["ok"] and rh2["ok"] and rh3["ok"] and ri["ok"] and max(gr_h, gr_h2, gr_h3) <= GR.LIMIT
            and sh == 0 and sh2 == 0 and sh3 == 0 and bool(si),
        "with time short, voices are left out and counted (A)": bool(sa),
        "A: the newest note is heard in most blocks (newest first)": n["newest_heard_A"] >= 0.8,
        "nothing non-finite": fin,
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": n}


def step_persist(init, sound, machines, heavy=24, quiet=48, probe_blocks=40) -> dict:
    """v0.96 (Senpai, v0.94: PERC and MnM glitch beside busy PERC hats and ONESHOTs, and stay
    distorted after a reload until a reboot): nothing the guard does under load may outlast it.
    Run X: HEAVY blocks of busy hats (PERC CH/OH/EFM-HH/PI-HH, every control moving, a trig every
    block), four P-I tracks, four ONESHOTs and two Monomachine voices (VO-6, SID), on the memory
    clock, so the guard leaves voices out; then QUIET blocks with no trig; then one note on each
    probe track (0: a hat that was left out, 12: VO-6, 14: a PERC never struck, 15: a VO-6 never
    struck) and PROBE_BLOCKS more. Run Y: the same kit, no trig before the probe. The probe tracks'
    buffers from the probe on must be the same in X and Y (within 1e-6), and finite."""
    from dnfw.perc import guard as G
    from dnfw.mnm import machines as MMx
    import random as _rr
    P = 666_667
    sites = set(_after_emuclk("perc")) | set(_after_emuclk("smp")) | set(_after_emuclk("smear"))
    counts, _undo = _count_memory()
    MEM_SCALE = float(os.environ.get("DNFW_MEM_SCALE", "0.9"))
    hats = [PM.NAMES.index(n) for n in ("TRX-CH", "TRX-OH", "EFM-HH", "PI-HH")]
    pi = [k for k, n in enumerate(PM.NAMES) if n.startswith("PI-")]
    vo, sid = MMx.NAMES.index("VO-6"), MMx.NAMES.index("SID 6581")
    one = SM.TYPE_OF["ONESHOT"]
    types = {**{t: 5 for t in range(1, 8)}, **{t: one for t in range(8, 12)},
             12: MMx.TYPES[vo], 13: MMx.TYPES[sid], 14: 5, 15: MMx.TYPES[vo]}
    RELOAD = 8
    total = heavy + quiet + probe_blocks
    PROBE = heavy + quiet
    probes = (0, 2, 12, 8)                      # TRX-CH, EFM-HH, VO-6, a ONESHOT: each played in the load (TRX-OH,
                                                # track 1, sounds in neither run at its probe: 2026-12-11)
    if os.environ.get("DNFW_PERSIST_PROBES"):    # a diagnostic run's own probe tracks (four)
        probes = tuple(int(x) for x in os.environ["DNFW_PERSIST_PROBES"].split(","))

    def frame(b, busy):
        rnd = _rr.Random(1000 + b)
        # the reload: every track to MIDI (4) for RELOAD blocks after the load, then back to its machine, so no
        # tail rings into the probe; what is left differing after that is state a machine change does not reset
        reloading = heavy <= b < heavy + RELOAD and not os.environ.get("DNFW_PERSIST_NORELOAD")
        t0type = int(os.environ.get("DNFW_PERSIST_T0", "5"))   # Q-D-17b's control: track 0 on a stock machine
        f = base_frame(sound, machines, t0=4 if reloading else t0type,
                       overrides=None if (reloading or t0type != 5) else perc_words(hats[0]),
                       trigger=False, others={t: 4 for t in range(1, 16)} if reloading else types)
        if reloading:
            return f.to_bytes()
        if os.environ.get("DNFW_PERSIST_ONLYSTOCK") and b >= heavy:   # audit F16: after the load, no machine of
            f = base_frame(sound, machines, t0=t0type, overrides=None, trigger=False,   # ours on any track: track 0
                           others={t: 4 for t in range(1, 16)})                         # stock, the rest MIDI
            if b - PROBE in (0, 4, 8, 12):
                f.trigger(0)
            return f.to_bytes()
        for t in list(range(1, 8)) + [14]:           # the PERC tracks get track 0's machine page (base_frame gives a
            f.sound(t, {**machines.get(1, {}), TUN1: TUN1_ZERO})   # type with no page none: its amp level 0, so
                                                     # the probes on tracks 1-3 and 14 never sounded, 2026-12-11)
        for t in range(0 if t0type == 5 else 1, 4):
            k = hats[t]
            params = [rnd.random() for _ in range(8)] if (busy and b < heavy) else None
            for slot, w in perc_words(k, params=params).items():
                f.param(t, slot, w)
        for t in range(4, 8):
            for slot, w in perc_words(pi[t % len(pi)]).items():
                f.param(t, slot, w)
        for t in range(8, 12):
            for slot, w in smp_words({SM.SAMP_REC: 4}).items():
                f.param(t, slot, w)
        for t, k in ((12, vo), (13, sid), (15, vo)):
            for slot, w in mnm_words(k).items():
                f.param(t, slot, w)
        for slot, w in perc_words(hats[0]).items():
            f.param(14, slot, w)
        light = os.environ.get("DNFW_PERSIST_LIGHT")    # one note on each track at the start, no load: is
        if busy and b < heavy and (not light or b == 0):  # what differs the guard's, or any earlier note's?
            for t in range(1 if os.environ.get("DNFW_PERSIST_ONLYSTOCK") else 0, 12):   # F16: track 0 silent in
                f.trigger(t)                                                             # the load, stock after it
            if b % 2 == 0 and not light:
                f.trigger(12)
                f.trigger(13)
        if b - PROBE in (0, 4, 8, 12):                 # one probe note a few blocks apart
            f.trigger(probes[(b - PROBE) // 4])
        if busy and os.environ.get("DNFW_PERSIST_CONTROL2") and b - PROBE in (2, 6, 10, 14):
            f.trigger(probes[(b - PROBE) // 4])        # the energy check's negative control: run X's probes played twice
        return f.to_bytes()

    def run(busy):
        b_now = {"b": 0}

        def cycles(r):
            return int(getattr(r, "steps_n", 0) + MEM_SCALE * (4 * counts["L2"] + 10 * counts["DDR"]))

        def clock(r):
            r.state.uregs[fx.UREG_CODES["R8"]] = fx.Const(((b_now["b"] + 1) * P + cycles(r)) & 0xFFFFFFFF)

        skips_seen = []

        def at_dispatch(r):
            for k in ("L1", "L2", "DDR"):
                counts[k] = 0
            counts["on"] = True
            skips_seen.append(m2.word(r.state, G.SKIPS) or 0)    # the guard's count as each block starts
            if busy and b_now["b"] == heavy // 2 and os.environ.get("DNFW_PERSIST_CONTROL"):
                from dnfw.waverider import dsp as _D          # the negative control: a table word and a delay
                m2.poke(r.state, _D.MD_TABLES_DDR + 0x1000, 0x3F000000)    # line word changed by hand mid-load
            if busy and b_now["b"] == total - 1 and os.environ.get("DNFW_PERSIST_CONTROL"):
                from dnfw.waverider import dsp as _D          # (the delay line's word at the last block, after
                m2.poke(r.state, _D.MD_DELAY_DDR + 0x40, 0x7FC00000)    # any voice could write it over)

        def at_perc(r):
            base = (b_now["b"] + 1) * P
            m2.poke(r.state, G.MARK0, base & 0xFFFFFFFF)
            m2.poke(r.state, G.MARK, (base + cycles(r)) & 0xFFFFFFFF)
        hooks = {dsp.PERC_SW: at_perc, m3.DISPATCH: at_dispatch}
        hooks.update({s_: clock for s_ in sites})

        def fb(b):
            b_now["b"] = b
            return frame(b, busy)
        rr = run_blocks(init, fb, total, extra_hooks=hooks)
        rr["skips_by_block"] = [y - x for x, y in zip(skips_seen, skips_seen[1:])]
        st = rr.get("state")
        skips = m2.word(st.state, G.SKIPS) if rr.get("ok") else None
        return rr, skips
    rx, sx = run(True)
    ry, sy = run(False)
    # noise machines (the hats) and the Monomachine's free-running parts are not sample-exact after
    # a different history: compare what is heard. The voice's own output where the runner records it (PERC and
    # Monomachine in "perc", the sample machines in "smp"), before the stock track chain (whose own filter state
    # carries over a machine change, stock's as much as ours: 2026-12-11), else the track buffer. Over 4-block
    # windows of the probe's first 24 (a noise machine never repeats block for block after another history): RMS
    # within 1 dB (or both under 1e-4), the note's peak within 1 dB; nothing non-finite
    import math as _m

    def voice_out(rr, b, t):
        for kind in ("perc", "smp"):
            o = (rr[kind][b].get(t) or {}).get("out") if b < len(rr[kind]) else None
            if o:
                return o, kind
        return rr["buffers"][b][t], "buffer"
    worst, nonfinite, peaks, detail, source, energy = {}, 0, {}, {}, {}, {}
    for t in probes:
        at = PROBE + 4 * probes.index(t)
        bad = 0.0
        px = py = 0.0
        detail[t] = []
        wx, wy = [], []
        for b in range(at, min(at + 24, total)):
            xs, kx = voice_out(rx, b, t)
            ys, ky = voice_out(ry, b, t)
            source[t] = ky
            if not all(map(_m.isfinite, xs)) or not all(map(_m.isfinite, ys)):
                nonfinite += 1
                continue
            px, py = max(px, max(map(abs, xs))), max(py, max(map(abs, ys)))
            wx += xs
            wy += ys
            if (b - at) % 4 == 3:
                rxs = _m.sqrt(sum(v * v for v in wx) / len(wx))
                rys = _m.sqrt(sum(v * v for v in wy) / len(wy))
                detail[t].append([b - at - 3, round(rxs, 6), round(rys, 6)])
                wx, wy = [], []
                if rxs < 1e-4 and rys < 1e-4:
                    continue
                bad = max(bad, abs(20 * _m.log10(max(rxs, 1e-9) / max(rys, 1e-9))))
        worst[t] = round(bad, 2)
        peaks[t] = [round(px, 5), round(py, 5), round(20 * _m.log10(max(px, 1e-9) / max(py, 1e-9)), 2)]
        # the whole note's energy (24 blocks): a free-running oscillator (the Monomachine's) meets the note's attack
        # at another phase after another history, so its windows differ by a dB or two while the note does not;
        # distortion left behind would add energy to the whole note
        ex = sum(r[1] ** 2 for r in detail[t]) or 1e-18
        ey = sum(r[2] ** 2 for r in detail[t]) or 1e-18
        energy[t] = round(10 * _m.log10(ex / ey), 2)
    peak = {t: peaks[t][1] for t in probes}
    checks = {
        "the busy part made the guard leave voices out (run X skipped more than run Y)": (sx or 0) > (sy or 0),
        "every probe note after the load and a reload sounds as after silence: tracks 0 (TRX-CH), 2 (EFM-HH), 12 (VO-6), 8 (ONESHOT): "
        "the whole note's energy (24 blocks) and its peak within 1 dB at the voice's own output, nothing non-finite "
        "(each 4-block window's dB reported)":
            all(abs(v) <= 1.0 for v in energy.values()) and all(abs(peaks[t][2]) <= 1.0 for t in probes) and not nonfinite,
        "the probes sound (run Y's peak above 1e-3 on each)": all(v > 1e-3 for v in peak.values()),
    }
    # v0.97 (Q-D-17, the reload): what a reload does not reset. The shared tables both PERC and the
    # Monomachine read (and the AMD sine) must be word for word the same after the load as after silence;
    # the state a voice keeps between notes (the P-I delay lines, the Monomachine scratch, the plate's
    # header) must hold no non-finite float and no value far past full scale (|x| > 64) after the load
    scan = {}
    if rx.get("ok") and ry.get("ok"):
        stx, sty = rx["state"].state, ry["state"].state
        from dnfw.waverider import dsp as _D
        for what, at, n in (("AMD sine", _D.SHFT_TABLES_DDR, 1028), ("PERC tables", _D.PERC_TABLES_DDR, 4108),
                            ("Machinedrum/Monomachine tables", _D.MD_TABLES_DDR, 401408)):
            diff = [hex(at + 4 * k) for k in range(n // 4)
                    if m2.word(stx, at + 4 * k) != m2.word(sty, at + 4 * k)]
            scan[what] = {"words_differing": len(diff), "first": diff[:8]}
        for what, at, n in (("P-I delay lines", _D.MD_DELAY_DDR, 131072), ("Monomachine scratch", 0x200A4000, 0x4000),
                            ("plate header", _D.PLATE_DDR, 0x100)):
            bad = big = 0                         # counted where X and Y differ (a word that is an integer
            for k in range(n // 4):               # in both runs, a counter or a negative index, is no float)
                w = m2.word(stx, at + 4 * k) or 0
                if w == (m2.word(sty, at + 4 * k) or 0):
                    continue
                if (w >> 23) & 0xFF == 0xFF:
                    bad += 1
                elif abs(V.bits_f32(w)) > 64.0 and (w >> 23) & 0xFF != 0:
                    big += 1
            scan[what] = {"nonfinite": bad, "past_64": big}
        checks["the shared tables (AMD sine, PERC's, the Machinedrum's and Monomachine's) are the same after the load as after silence"] = \
            all(scan[w]["words_differing"] == 0 for w in ("AMD sine", "PERC tables", "Machinedrum/Monomachine tables"))
        checks["no non-finite float left in the P-I delay lines or the plate's header after the load"] = \
            all(scan[w]["nonfinite"] == 0 for w in ("P-I delay lines", "plate header"))
    first = {str(t): {"x0": [round(v, 6) for v in rx["buffers"][PROBE + 4 * probes.index(t)][t]],
                      "y0": [round(v, 6) for v in ry["buffers"][PROBE + 4 * probes.index(t)][t]],
                      "y1": [round(v, 6) for v in ry["buffers"][PROBE + 4 * probes.index(t) + 1][t]]} for t in probes}
    return {"ok": all(checks.values()), "checks": checks, "skips_x": sx, "skips_y": sy, "scan": scan, "first_blocks": first,
            "worst_window_db": {str(t): v for t, v in worst.items()}, "note_energy_db": {str(t): v for t, v in energy.items()}, "probe_source": {str(t): v for t, v in source.items()}, "perc_slot_peaks_y": {str(sl): round(max((max(map(abs, blk[sl]["out"])) for blk in ry.get("perc", []) if sl in blk and blk[sl]["out"]), default=0.0), 5) for sl in range(16)} if ry.get("ok") else None, "track_peaks_y": [round(max((max(map(abs, blk[t])) for blk in ry["buffers"] if blk[t]), default=0.0), 5) for t in range(16)] if ry.get("ok") else None, "peaks_x_y_db": {str(t): v for t, v in peaks.items()},
            "nonfinite": nonfinite, "per_block_rms_x_y": {str(t): v for t, v in detail.items()},
            "skips_by_block_x": rx.get("skips_by_block"), "skips_by_block_y": ry.get("skips_by_block")}


def step_tunewords(init, sound, machines, blocks=80) -> dict:
    """v0.96 (Q-D-5, master tune): which frame word, if any, retunes a stock FM Tone note. The ColdFire's
    frame builder copies UI globals into the frame at 0x40027630..0x4002767c (mirror 0x80005f36, 0x80005f38,
    0x800068b4, 0x800068b6 = 0x42431aad << 8, 0x800068b8, 0x800068da, 0x800068dc, 0x800068de). Each is set
    to a test value (at its ColdFire offset and with its 32-bit halves swapped) and track 0's pitch measured
    from its amp output's zero crossings."""
    # 2026-12-10: the emulator's frames put MASTER TUNE at frame word 2648 (0xa58), Hz x 10 (440.0 = 0x1130,
    # 439.9 = 0x112f; the other 15 words of that array 0). Measure stock FM's pitch at 440.0 and 432.0 there
    # (and at the swapped half, 0xa5a), over a long window so 1.8 % resolves.
    def freq(values, nb=blocks):
        def fb(b):
            f = base_frame(sound, machines, t0=0, trigger=(b == 1))
            for o, v in values.items():
                f.put(o, v)
            return f.to_bytes()
        rr = run_blocks(init, fb, nb)
        xs = rr["amp_out"][32 * 10:]
        ups = [i for i, (a, b2) in enumerate(zip(xs, xs[1:])) if a <= 0 < b2]
        hz = 48000 * (len(ups) - 1) / (ups[-1] - ups[0]) if len(ups) > 2 else 0.0
        return hz, max((abs(x) for x in xs), default=0.0)
    res = {}
    # where the unpack puts the word: the overlay bytes that differ between 4400 and 4320
    ov = {}
    for v in (4400, 4320):
        f = base_frame(sound, machines, t0=0, trigger=False)
        f.put(0xA58, v)
        r = m4.unpack_call(init, f.to_bytes())
        fx.run(r, 2_000_000, fixups(), stop_at=[0x1C3044])
        ov[v] = dict(getattr(r.state, "overlay", {}) or {})
    keys = sorted(k for k in set(ov[4400]) | set(ov[4320]) if ov[4400].get(k) != ov[4320].get(k))
    res["unpack_diff"] = [[hex(k), ov[4400].get(k), ov[4320].get(k)] for k in keys[:64]]
    if os.environ.get("DNFW_TUNE_UNPACK_ONLY"):
        return {"ok": True, "checks": {"measured": True}, "numbers": res}
    for label, vals in (("zero", {}), ("a58=4400", {0xA58: 4400}), ("a58=4320", {0xA58: 4320}),
                        ("a5a=4400", {0xA5A: 4400}), ("a5a=4320", {0xA5A: 4320})):
        hz, pk = freq(vals)
        res[label] = [round(hz, 3), round(pk, 4)]
    return {"ok": True, "checks": {"measured": True}, "numbers": res}


def step_pageslip(snap, m2mach, m5, stock_img) -> dict:
    """v1.06 (stability audit F28): stock's audio task loop, run with late blocks (scripts/sharc_page_slip.py).
    As stock, an odd number of skipped passes leaves every later block writing the page the DMA is playing
    (every track distorted until a power cycle); that is the control. The build's page_slip.asm flips the
    page word on a skipped pass: every scene ends right, and SLIPS counts the skips."""
    import sharc_page_slip as PS
    from dnfw.perc import guard as G
    got = {}
    for label, img in (("stock", stock_img), ("build", m5)):
        r = init_on(snap, m2mach, img)
        r._cache = {}
        got[label] = PS.verdicts(r)
    bad = []
    for name, verdict in got["stock"].items():
        want = "slipped" if name in PS.SLIPS_AS_STOCK else "right"
        if verdict != want:
            bad.append(f"stock control, {name}: {verdict}, want {want}")
    for name, verdict in got["build"].items():
        if verdict != "right":
            bad.append(f"build, {name}: {verdict}")
    r = init_on(snap, m2mach, m5)
    m2.poke(r.state, PS.PAGE, 0)
    m2.poke(r.state, G.SLIPS, 0)
    r2, left, page, ran = PS.one_pass(r, 2)
    slips = m2.word(r2.state, G.SLIPS)
    if ran or page != 1 or slips != 1:
        bad.append(f"one skipped pass: ran {ran}, page {page}, SLIPS {slips} (want False, 1, 1)")
    checks = {"stock's own loop slips where the audit found it (the control)": not any(b.startswith("stock") for b in bad),
              "the build never slips (8 scenes)": not any(b.startswith("build") for b in bad),
              "one skipped pass flips the page word and counts SLIPS": not any(b.startswith("one") for b in bad)}
    return {"ok": not bad, "checks": checks, "bad": bad, "stock": got["stock"], "build": got["build"]}


def park_through_handler(init) -> dict:
    """2026-12-23: the per-frame handler (sw 0x1c9d6b) run whole, as the audio task calls it, up to the engine's entry (sw
    0x1c2712), a frame with a note on voice 1 in the page it is about to read -> {page: (R12 at the engine, the blocks
    park.asm counted, its GATE word)}. The other checks give the call its arguments themselves: until today at an address
    no unit has (the codec's page), which park.asm's own bounds had been written for"""
    out = {}
    for page in (0, 1):
        s = init.state
        i7 = m2.word_reg(init, "I7")
        r = init.fresh_call(0x1C9D6B, regs={"I6": i7, "I7": i7 - 16, "MODE1": 0}, return_address=0x123456)
        s = r.state
        at = 0x2C29D0 + (page << 12)
        m2.poke(s, 0x2C0450, page)                     # the page the link has just filled (sw 0x1ca020)
        for k in range(0, 0xABC, 4):
            m2.poke(s, at + k, 0)
        m2.poke(s, at, 3)                              # the command: a block
        m2.poke(s, at + 32, 1 << 16)                   # mask 34: a note on voice 1
        m2.poke(s, dsp.PARK_STATE_L2, 0)               # its MAGIC: a clean start
        got = []
        fx.run(r, 60_000, fixups({0x1C2712: lambda q: got.append(m2.word_reg(q, "R12"))}), stop_at={0x1C2715})
        out[page] = (got[0] if got else None, m2.word(r.state, dsp.PARK_STATE_L2 + 16), m2.word(r.state, dsp.PARK_STATE_L2 + 4))
    return out


def park_old_sum(fr: bytes, t: int = 0) -> int:
    """park.asm's one word a voice until v1.22 (audit F73), of the frame FR, T even: the turned sum + the plain one << 8"""
    w = lambda o: struct.unpack_from("<I", fr, o)[0]                                                  # noqa: E731
    m = 0xFFFFFFFF
    plain = (w(0xA58) & 0xFFFF) | (w(2 * t) & 0xFFFF0000)
    turned, h = plain * 2 & m, w(216 + 146 * t) >> 16
    plain, turned = plain + h & m, turned + h & m
    for k in range(20):
        x = w(220 + 146 * t + 4 * k)
        turned = ((turned << 1 | turned >> 31) & m) + x & m
        plain = plain + x & m
    return turned + (plain << 8) & m


def park_blind(sound, machines, slot: int = 49) -> int | None:
    """audit F73: a value of SLOT (FM TONE, track 0) that park.asm's old word did not see it move to"""
    import audit_park_trial as PT

    class A:
        off, second, release, lock_at, phrt = 5, 44, 2, -1, 0x100
    a = A()
    was = PT.frames(sound, machines, a, 0)(20)
    old = park_old_sum(was)
    at = FR.slot_offset(0, slot)
    for v in range(1 << 15):
        f = bytearray(was)
        struct.pack_into("<H", f, at, v)
        if bytes(f) != was and park_old_sum(bytes(f)) == old:
            return v
    return None


def step_park(init, sound, machines, off=5, second=44, blocks=48) -> dict:
    """Audit F48, trial AB (park.asm): one stock voice, its machine's default sound with a short release: a note at block
    1, its release at OFF, the next note at SECOND; the other fifteen voices MIDI. Each run twice, park.asm run (as the
    unit runs it, after entry_mark) and not run (the image the same: stock as it was). For FM TONE, WAVETONE and FM DRUM:
    the voice is parked once its block after the chain has been under 2^-16 for PARK_BLOCKS blocks with its gate off;
    while parked the block costs at least 8,000 instructions less; the next note is the unparked one's to 1e-30 and
    sounds from the same block. A held note (no release) is never parked. A trigger with no note bit (masks 38 and 40
    alone, at SECOND - 4) unparks the voice on that block (the frame keeps its machine; the record follows a block later,
    as stock's unpack does for any machine change, and as it does for the note on a parked voice too)."""
    import audit_park_trial as PT

    class Arg:
        pass
    counts, undo = _count_memory()
    nums, bad = {}, []
    try:
        def both(typ, **kw):
            a = Arg()
            a.off, a.second, a.blocks, a.release, a.lock_at = off, second, blocks, 2, -1
            for k, v in kw.items():
                setattr(a, k, v)
            got = {}
            for on in (False, True):
                m4.PARK = on
                got[on] = PT.run(init, PT.frames(sound, machines, a, typ), blocks, counts, still_at=2)
            m4.PARK = True
            return got[False], got[True]
        pk = lambda rows, b: max(abs(x) for x in rows[b]["out"])                                       # noqa: E731
        for name, typ, kw in (("FM TONE", 0, {"phrt": 0x100}), ("FM TONE, PHASE RESET off", 0, {"phrt": 0}),
                              ("FM TONE, another note", 0, {"phrt": 0, "note2": 67})):
            no, yes = both(typ, **kw)
            parked = [r["b"] for r in yes if r["mask"] & 1]
            span = [b for b in parked if parked and b > parked[0]]
            gain = (sum(no[b]["instr"] - yes[b]["instr"] for b in span) // len(span)) if span else 0
            diff = max(max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"])) for b in range(second, blocks))
            loud = max(pk(no, b) for b in range(second, blocks))
            strike = [next((b for b in range(second, blocks) if pk(rows, b) > 1e-6), None) for rows in (no, yes)]
            nums[name] = {"parked": [parked[0], parked[-1]] if parked else None, "instructions back": gain, "peak": loud,
                          "next note's most different sample": diff, "strike": strike}
            if not parked or parked[0] > off + 6 + 3 * 16 or parked[-1] != second - 1:
                bad.append(f"{name}: parked {parked[:1]}..{parked[-1:]} (want from its quiet blocks to {second - 1})")
            if gain < 8000:
                bad.append(f"{name}: {gain} instructions a block back while parked (want 8,000 or more)")
            if not (loud > 1e-3 and diff < 1e-6 * loud) or strike[0] != strike[1]:
                bad.append(f"{name}: next note differs by {diff:.1e} of {loud:.1e}, strikes {strike}")
        # audit F70: a setting moved (Syn Ratio C, slot 26) and kept: while parked, the voice wakes on that block; in the quiet
        # blocks before, it is not parked at all (its page not still for PARK_STILL blocks); the next note is the unparked one's
        # F128 (the sibling firmware's audit): two settings 2 slots apart that trade values on one block (a plain sum of the page does not see it); F132: two
        # that a turned sum brings back to the same bit; audit F72: MASTER TUNE and the NOTE word, outside the page, wake it too
        blind = park_blind(sound, machines)         # audit F73
        nums["the value v1.22's sum did not see (slot 49)"] = blind
        if blind is None:
            bad.append("moved setting: no value found that the old sum misses (audit F73's scene is gone)")
        for name, at, kw in (("a setting moved while parked", 28, {"moved": (26, 0x6000, 28)}),
                             ("a setting moved before the park", 10, {"moved": (26, 0x6000, 10)}),
                             *([("one fine value the old sum did not see, while parked", 28, {"moved": (49, blind, 28)})] if blind is not None else []),
                             ("two settings exchanged while parked", 28, {"swap": (26, 28, 0x2000, 0x6000, 28)}),
                             ("two settings sixteen words apart exchanged while parked", 28, {"swap": (29, 60, 0x3F00, 0x4000, 28)}),
                             ("MASTER TUNE turned while parked", 28, {"tune": (4320, 28)}),
                             ("MASTER TUNE turned while parked, PHASE RESET off", 28, {"tune": (4320, 28), "phrt": 0}),
                             ("the NOTE word moved with no trigger while parked", 28, {"noteword": (0x6000, 28)})):
            no, yes = both(0, **{"phrt": 0x100, **kw})
            parked = [r["b"] for r in yes if r["mask"] & 1]
            diff = max(max(abs(x - y) for x, y in zip(no[b]["out"], yes[b]["out"])) for b in range(second, blocks))
            loud = max(pk(no, b) for b in range(second, blocks))
            nums[name] = {"parked": [parked[0], parked[-1]] if parked else None, "peak": loud, "next note's most different sample": diff}
            if (not parked or parked[-1] != at - 1) if at > 20 else parked:
                bad.append(f"moved setting: {name}: parked {parked[:1]}..{parked[-1:]}")
            if not (loud > 1e-3 and diff < 1e-6 * loud):
                bad.append(f"moved setting: {name}: next note differs by {diff:.1e} of {loud:.1e}")
        for typ, name in ((1, "WAVETONE"), (2, "FM DRUM"), (3, "SWARMER")):        # not proved: never parked
            _no, yes = both(typ)
            nums[name] = {"parked blocks": sum(r["mask"] & 1 for r in yes)}
            if nums[name]["parked blocks"]:
                bad.append(f"{name}: held back from parking, and parked")
        no, yes = both(0, off=-1)
        held = [r["b"] for r in yes if r["mask"] & 1]
        nums["held"] = len(held)
        if held:
            bad.append(f"a held note was parked at blocks {held[:4]}")
        no, yes = both(0, lock_at=second - 4)
        k = {r["b"]: r["mask"] & 1 for r in yes}
        t = {r["b"]: r["type"] for r in yes}
        nums["trigless"] = {"parked": [k.get(second - 5), k.get(second - 4)], "record": [t.get(second - 4), t.get(second - 3)]}
        # the unpack's record follows the frame's machine one block later, as for any machine change (and as for the
        # note on a parked voice, whose sound is the same all the same): parked until the trigger's block, then MIDI no more
        if k.get(second - 5) != 1 or k.get(second - 4) != 0 or t.get(second - 3) != 0:
            bad.append(f"a trigger with no note: parked {k.get(second - 5)}, {k.get(second - 4)} (want 1, then 0), "
                       f"the record's machine a block on {t.get(second - 3)} (want 0)")
        nums["stock's handler"] = seen = park_through_handler(init)
        if any(v != (0x2C29D0 + (k << 12), 1, 1) for k, v in seen.items()):
            bad.append(f"through stock's handler: {seen} (want each receive page, a block counted, the note's gate on)")
    finally:
        undo()
        m4.PARK = True
    checks = {"stock's own handler, run whole on each receive page, hands park.asm that page and it acts on it (v1.12 to "
              "v1.16 took no address a unit has: nothing was ever parked)": not any("handler" in b for b in bad),
              "FM TONE: parked once quiet, at least 8,000 instructions a block back; WAVETONE, FM DRUM, SWARMER never parked": not any(
                  "parked" in b and not any(w in b for w in ("trigger", "held note", "moved setting")) or "instructions" in b for b in bad),
              "its next note, the same or another, PHASE RESET on or off, is the unparked one's to 120 dB under it, on the same block": not any("next note" in b and "moved setting" not in b for b in bad),
              "a setting that moves while it is parked wakes it on that block (two that trade values too, and MASTER TUNE and the NOTE word: F128, F132, F72), one that moved just before keeps it from parking, and the "
              "next note is the unparked one's (audit F70)": not any("moved setting" in b for b in bad),
              "a held note is never parked": not any("held" in b for b in bad),
              "a trigger with no note bit unparks the voice on its block": not any("trigger" in b for b in bad)}
    return {"ok": not bad, "checks": checks, "bad": bad, "numbers": nums}


def step_lockout(dk, snap, m2mach, stock, sound, machines, change=12, blocks=36) -> dict:
    """v1.06 (stability audit F29, F27): six ONESHOT voices ringing, four PERC tracks struck every 8 blocks, their
    machine changed from TRX-BD to TRX-SD at block CHANGE (the auditor's scripts/audit_locked_out.py). With each
    machine's worst block as the floor of its expected cost (dnfw.perc.costs), every PERC track runs within 8 blocks
    of the change and on at least a quarter of the blocks after. The control: the same build with every word of the
    table at FLOOR fails that (v1.05 never ran the tracks again, as the audit found; with the pending change they
    run about one block in twenty-four)."""
    import audit_locked_out as LO
    import audit_reserve as A
    from dnfw.perc import costs as PC
    A.MNM_T = ()
    perc = LO.PERC
    counts, undo = _count_memory()
    got, real = {}, PC.table_bytes
    try:
        for label, table in (("build", real()),):
            PC.table_bytes = lambda table=table: table
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                PC.table_bytes = real
            init = init_on(snap, m2mach, img, warm=True)
            init._cache = {}
            # v1.06b (audit F31): a heavy machine too (TRX-CY): v1.06 expected every block of it at its table worst
            # x 1.25 for good and never ran it beside six ringing samples
            for after_m in (("TRX-SD", "TRX-CY") if label == "build" else ()):
                rows = A.run(init, LO.frames(sound, machines, 6, change, "TRX-BD", after_m), blocks, counts, 0)
                ran = {t: [x["b"] for i, x in enumerate(rows)
                           if not i or x["cost"][t] != rows[i - 1]["cost"][t] - (rows[i - 1]["cost"][t] >> 2)] for t in perc}
                got[label if after_m == "TRX-SD" else "heavy"] = {t + 1: [b for b in ran[t] if b >= change] for t in perc}
            del init, img
            gc.collect()
    finally:
        undo()
    after = blocks - change
    def plays(runs, share=4):
        return all(r and r[0] < change + 8 and share * len(r) >= after for r in runs.values())
    # v1.06b (audit F31): the slot's own record replaced v1.05's FLOOR and v1.06's table worst as the floor of what a
    # voice is expected to cost, so the old in-step control (the table at FLOOR) no longer locks a track out. The
    # negative control is the v1.06 build (stab/tablefloor 59642e30): there the heavy change runs once, on its
    # reset block, and never again (1 block on every track, 2026-12-15, notes/WORKLOG-2026-12-15.md).
    light_ok = plays(got["build"])
    heavy_ok = plays(got["heavy"], 6)
    checks = {"six samples ringing: every changed PERC track runs within 8 blocks, a quarter of the blocks after": light_ok,
              "a heavy machine (TRX-CY): every track runs within 8 blocks and one block in six after (v1.06: never)": heavy_ok}
    return {"ok": light_ok and heavy_ok, "checks": checks,
            "numbers": {k: {t: (len(r), r[0] if r else None) for t, r in v.items()} for k, v in got.items()}}


def step_scenes(dk, stock, sound, machines, blocks=60) -> dict:
    """v1.07 (stability audit pass 11; the auditor's scripts/audit_guard_scenes.py): three scenes a kit can make.
    F31: one VO-6 track beside six ringing ONESHOT voices must play every note (v1.06 never ran it).
    F34: four TRX-CH tracks, six ringing samples and the loader's VERIFY of 20,000 words with a packet every block:
    no sample is ended (v1.05 ended five of six).
    F33: eight ONESHOT loops of one length wrapping on the same block beside four TRX-CH tracks: no loop is ended.
    F32 (v1.08, trial D): four ringing TRX-BD tracks become TRX-SD at block 12 with no note, beside six samples: no
    block of theirs is left out (the change is charged at the note). Its negative control is v1.07 STEADY.
    F36 (v1.09, trial T): the loader's real sequence for a 64 KB chunk, from block 10 over 235 blocks (the auditor's scene), beside six and
    eight ringing samples: no sample ended or left out. Its negative control is v1.08 CHANGE.
    F40 (v1.10, trial W): eight ringing sample tracks struck again at block 24 and 48 beside a TRX-BD, 72 blocks: every
    new note begins within 8 blocks (owed, not lost). Its negative control is v1.09 LINK.
    F51 (audit trial AA): a note owed on one machine is not struck on the next. Three cases of 40 blocks: tracks whose note
    was left out on block 25 become another machine at block 26 with no note (sample to TRX-BD; eight TRX-BD tracks, their
    only note on block 25, to ONESHOT, then to DPRO-DENS); each changed track that had a note owed then stays silent (its
    buffer as PERC leaves it, or its sample voice), and each case has one at least. Its negative control is v1.10 OWED.
    A sample is ended when its voice's `on` word is 0 by the end (audit F36); the sample voice-blocks left out are capped too. The negative controls are the
    released v1.05 (F33, F34) and the v1.06 build (F31), run 2026-12-15 (bench notes/WORKLOG-2026-12-15.md)."""
    import tempfile as _tf
    import audit_reserve as A
    import audit_guard_scenes as S
    a0 = argparse.Namespace(blocks=blocks, quiet=True)
    cases = ("steady after=VO-6 count=1 samples=6", "steady after=TRX-CH samples=6 link=1 verify=20000",
             "loops samples=8 after=TRX-CH len=100", "change after=TRX-SD samples=6",
             "steady after=TRX-CH samples=6 load=1 change=10", "steady after=TRX-CH samples=8 load=1 change=10",
             # (audit F78, 2026-12-26: at extra=0 no note is left out on its strike block any more, since a ringing sample costs
             # a third of what it did; 40,000 more before our voices, about three more sounding stock voices, and two are)
             "steady count=1 after=TRX-BD samples=8 again=24 extra=40000",
             "steady count=1 after=TRX-BD samples=8 again=24 extra=60000",     # audit F79: the drum itself
             # (audit trial AA, F51. 2026-12-23: four VO-6, not one TRX-BD: with the batch reader even eight TRX-BD leave no
             # sample's note owed, and the check had nothing to judge. v1.10 strikes TRX-BD on tracks 11 and 12 here too)
             # 2027-01-01: 40,000 more before our voices, as F78's: without stereo's code none was left out any more (v1.24:
             # none owed at extra 0 and 10,000, one at 20,000, two at 40,000, three at 60,000)
             "steady count=4 after=VO-6 samples=8 again=24 become=9,10,11,12 to=TRX-BD at=26 extra=40000",
             "steady count=8 after=TRX-BD samples=8 again=24 become=1,2,3,4,5,6,7,8 to=ONESHOT at=26",
             "steady count=8 after=TRX-BD samples=8 again=24 become=1,2,3,4,5,6,7,8 to=DPRO-DENS at=26")
    m4.unpack_call = S.keep_smp
    img = Image(dk, dsp.section7(stock))
    counts, undo = _count_memory()
    got = {}
    try:
        with _tf.TemporaryDirectory(dir=OUT) as tmp:
            snap, mach = snapshot_path(dk, stock, pathlib.Path(tmp))
            init = init_on(snap, mach, img, warm=True)
            for text in cases:
                c = S.case(text, argparse.Namespace(blocks=235, quiet=True) if "load=1" in text
                                else argparse.Namespace(blocks=40, quiet=True) if "become=" in text
                                else argparse.Namespace(blocks=72, quiet=True) if "again=" in text else a0)
                tr, ring, kinds, struck = S.scene(c)
                A.PERC_T, A.MNM_T = tr, ()
                S.SMP_COSTS.clear()
                S.SMP_ON.clear()
                S.SMP_POS.clear()                  # (audit pass 15: report()'s "notes struck again" reads it by block)
                S.BUFS.clear()                     # (audit trial AA, F51: the changed tracks' buffers as PERC leaves them)
                S.WATCH = tuple(int(x) - 1 for x in c.become.split(",") if x)
                S.VDONE.clear()
                S.VERIFY = (c.change, c.verify) if c.verify else None
                S.REC = None
                S.LINK = c.change if c.link else None
                S.LOAD = c.change if c.load else None   # audit F56: the load=1 cases now run the loader (before, never set)
                S.SLIP = c.slip
                S.LINK_SEEN[:] = [0, 0]
                rows = A.run(init, S.frames(sound, machines, kinds, struck, c.scene == "loops"), c.blocks, counts, c.extra)
                res = S.report(rows, tr, ring, struck, c)
                first, last = S.SMP_ON[c.change], S.SMP_ON[-1]
                ended = [t + 1 for t in ring if first[t] and not last[t]]        # audit F36: its `on` word (an ended voice's cost word is about 1,600, never 0)
                got[text] = {"tracks": res["tracks"], "ended": ended,
                             "samples left out": res["sample voice-blocks left out"],
                             "notes struck again": res.get("notes struck again"),     # (audit pass 15: the F40 check reads it)
                             "sample notes left out on their strike block": res.get("sample notes left out on their strike block"),
                             "changed tracks": res.get("changed tracks"),             # (audit trial AA: the F51 check reads it)
                             "packets taken": S.LINK_SEEN[0],                         # (audit F56: the loader really ran)
                             "verify answered": bool(S.VDONE) and S.VDONE[-1] != S.VDONE[min(c.change, len(S.VDONE) - 1)]}
    finally:
        undo()
        m4.unpack_call = S.real_call
        S.WATCH = ()
    f31 = got[cases[0]]["tracks"]
    # the stereo line (audit pass 17, F52): its stereo code costs PERC about 2,700 cycles a block with no stereo sample, so
    # on the runner F32's last track begins one block late (its notes all heard) and F36 leaves one sample voice-block out.
    # v1.10's DSP on the same runner meets the strict bounds; main keeps them. Only a build with stereo takes these.
    from dnfw.sampler import machines as _SM
    _ST = bool(getattr(_SM, "STEREO", 0))

    def f51(text):                             # (audit trial AA) one owed at least, and every owed one silent
        ch = got[text].get("changed tracks") or {}
        owed = [v for v in ch.values() if v["owed when changed"]]
        return bool(owed) and all(v["sounded"] is None for v in owed)
    checks = {"F31: one VO-6 beside six ringing samples plays every note": all(v["notes heard"] == v["notes"] for v in f31.values()),
              "F34: the loader's VERIFY with packets ends no ringing sample, 30 sample voice-blocks left out at most (v1.05: 75)":
                  not got[cases[1]]["ended"] and got[cases[1]]["samples left out"] <= 30,
              "F33: eight loops wrapping together: none is ended, 10 sample voice-blocks left out at most (v1.05: 43)":
                  not got[cases[2]]["ended"] and got[cases[2]]["samples left out"] <= 10,
              "F36: the loader's real sequence (133 packets, 6 periods, VERIFY over 64 blocks) beside six, then eight, ringing "
              f"samples and four TRX-CH tracks ends none and leaves {'one sample voice-block out at most (the stereo line)' if _ST else 'none out'} "
              "(v1.07 STEADY: ends 2 and 2)":
                  all(not got[c]["ended"] and got[c]["samples left out"] <= (1 if _ST else 0) for c in cases[4:6]),
              "F56: those two cases really run the loader: packets taken and VERIFY answered (before v1.13 they never did)":
                  all(got[c]["packets taken"] > 0 and got[c]["verify answered"] for c in cases[4:6]),
              "F40: eight ringing sample tracks struck again beside a TRX-BD: every new note begins within 8 blocks "
              "(v1.09: tracks 11 and 12 lost at both strikes)":
                  bool(got[cases[6]].get("notes struck again"))
                  and all(v and "LOST" not in json.dumps(v) for v in got[cases[6]]["notes struck again"].values()),
              ("F32: four ringing TRX-BD tracks whose machine becomes TRX-SD with no note, beside six samples, hear every note, "
               "at most one block late (the stereo line) (v1.07 STEADY: 1, 2, 3, 3)" if _ST else
               "F32: four ringing TRX-BD tracks whose machine becomes TRX-SD with no note, beside six samples, lose no block "
               "(v1.07 STEADY: 1, 2, 3, 3)"):
                  all(v["ran"] >= v["of"] - (1 if _ST else 0) and v["notes heard"] == v["notes"]
                      for v in got[cases[3]]["tracks"].values()),
              "F51: a note owed on one machine is not struck on the next: sample to TRX-BD, TRX-BD to ONESHOT, TRX-BD to "
              "DPRO-DENS (v1.10: TRX-BD hits on tracks 11 and 12; ONESHOT notes on 5 to 8; DPRO-DENS notes on 5 and 6)":
                  all(f51(c) for c in cases[8:11]),
              "F40 bites (audit F78): sample notes left out on their strike block, so the owed path runs":
                  any((got[cases[6]].get("sample notes left out on their strike block") or {}).values()),
              "F79: a TRX-BD beside eight ringing samples and a long entry plays 5 of its 8 notes at least, no sample ended (v1.20 "
              "before trial AP: none in 72 blocks)":
                  got[cases[7]]["tracks"][1]["notes"] == 8 and got[cases[7]]["tracks"][1]["notes heard"] >= 5 and not got[cases[7]]["ended"]}
    return {"ok": all(checks.values()), "checks": checks, "numbers": got}


def step_lateguard(dk, snap, m2mach, stock, sound, machines, hit=1.6, blocks=20) -> dict:
    """v1.05 (stability audit F30; the auditor's scripts/audit_late_guard.py): sixteen TRX-CY voices, the runner's
    clock with real start times, one block made HIT frames long at block 12. The guard must not raise LIMIT on the
    block after (a late frame is not a longer frame: PERIOD_MIN..PERIOD_MAX), and no frame may be lost. The control:
    the same build with the band as it was before v1.05 (300,000..3,000,000, patched into the PERC object) raises
    LIMIT after the long block, as the audit measured.
    v1.19 (F138): a block of 1.08 frames, inside the band. The next block, 0.08 late, must get less than the one before
    by the lateness (LIMIT at least 20,000 lower), and the one after it, on time, as much as before (within 2 %). The
    control: the same build with TICK_LEFT so large that every block is given a whole frame, late or not.
    Audit trial AM (F75): a block of 1.2 frames, outside v1.05's band (600,000..733,000). The next block, 0.2 late, must
    get at least 20,000 less and end before its tick; the one after, on time, as much as before. The control: that band.
    Audit pass 33 (F76): four stereo ONESHOT notes (the pool's fifth slot, a stereo sample) struck on a block 0.15 of a frame
    late, TRX-CY on the other twelve tracks. The slots refused (STREF) on it must be the on-time block's before it, as many
    notes promised a slot as SLOTS - STREF (at least one), and the block must end before its tick. The control: STREF from the
    time left again (R10 = P - TAILX, R13 the time left, for FRAME - FRAME/32 - TAILX: a same-length swap of two instructions,
    P/32 kinder than before 2811e54a) refuses more on the late block."""
    import pathlib as _pl
    import tempfile as _tf
    import audit_late_guard as LG
    from dnfw.perc import guard as _G
    import sharc_waverider_m3 as m3
    from dnfw.image import sharc_object
    work = _pl.Path(_tf.mkdtemp(dir=OUT))

    def enc(v):
        return sharc_object.load_bytes(m3._selas_line(f"R10 = {v:#x};", work)[0])
    real = dsp.objects
    # the control: the guard as before v1.05, the band 300,000..3,000,000 AND a PERIOD that grows with the reading (v1.19's
    # TICK_LEFT gives less time for any longer reading, so the old band alone can no longer raise LIMIT): R9 = reading + 100,000,
    # not held to a frame. Each swap is the same length (selas gives "R9 = R10 - R9" and "R9 = R10 + R9" 4 bytes)
    ins = lambda line: sharc_object.load_bytes(m3._selas_line(line, work)[0])     # noqa: E731
    swap = {enc(_G.PERIOD_MIN): enc(300_000), enc(_G.PERIOD_MAX): enc(3_000_000), enc(_G.FRAME): enc(3_000_000),
            enc(_G.TICK_LEFT): enc(100_000), ins("R9 = R10 - R9;"): ins("R9 = R10 + R9;")}
    assert all(len(x) == len(y) for x, y in swap.items()), "a control swap changes an instruction's length"
    counts, undo = _count_memory()
    got = {}
    try:
        for label in ("build", "control"):
            if label == "control":
                def patched():
                    o = dict(real())
                    for a, b in swap.items():
                        assert o["perc"].count(a) == 1, "the band's constants and TICK_LEFT's subtraction are not in the PERC object once each"
                        o["perc"] = o["perc"].replace(a, b)
                    return o
                dsp.objects = patched
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                dsp.objects = real
            init = init_on(snap, m2mach, img, warm=True)
            init._cache = {}
            rows = LG.run(init, LG.frames(sound, machines, 16), blocks, counts, hit, False)
            at = LG.HIT_AT
            got[label] = {"limit_at_hit": rows[at]["limit"], "limit_after": rows[at + 1]["limit"],
                          "lost": rows[-1]["lost"], "period_after": round(rows[at + 1]["period"], 3)}
            del init, img
            gc.collect()
        for label in ("late", "late_control", "late20", "late20_control"):
            if label == "late_control":
                a, z = enc(_G.TICK_LEFT), enc(3_000_000)

                def whole():
                    o = dict(real())
                    assert o["perc"].count(a) == 1, "TICK_LEFT is not in the PERC object once"
                    o["perc"] = o["perc"].replace(a, z)
                    return o
                dsp.objects = whole
            if label == "late20_control":            # audit trial AM's control: the band as v1.05 set it
                band = {enc(_G.PERIOD_MIN): enc(600_000), enc(_G.PERIOD_MAX): enc(733_000)}

                def narrow():
                    o = dict(real())
                    for x, y in band.items():
                        assert o["perc"].count(x) == 1, "the band's constants are not in the PERC object once each"
                        o["perc"] = o["perc"].replace(x, y)
                    return o
                dsp.objects = narrow
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                dsp.objects = real
            init = init_on(snap, m2mach, img, warm=True)
            init._cache = {}
            rows = LG.run(init, LG.frames(sound, machines, 16), blocks, counts, 1.2 if label.startswith("late20") else 1.08, False)
            at = LG.HIT_AT
            got[label] = {"limits": [rows[k]["limit"] for k in range(at - 1, at + 4)],
                          "late": [round(rows[k]["late"], 3) for k in range(at - 1, at + 4)], "lost": rows[-1]["lost"],
                          "past": [round(rows[k]["late"] + rows[k]["took"] - 1, 3) for k in range(at - 1, at + 4)]}
            del init, img
            gc.collect()
        # audit pass 33 (F76): a stereo note struck on a late block is promised its slot from a whole frame, as on time
        EC_ = LG.EC
        one, ssw, trx = SM.TYPE_OF["ONESHOT"], smp_words({SM.SAMP_REC: 5}), EC_.perc("TRX-CY")
        st_at = LG.HIT_AT + 1

        def st_frames(b):
            f = base_frame(sound, machines, t0=one, overrides=ssw, trigger=b == st_at)
            for t in range(1, 16):
                typ, w = (one, ssw) if t < 4 else EC_.words_of(trx)
                f.header(FR.MACHINE, t, typ)
                f.sound(t, machines.get(typ, {}) if typ in machines else {})
                for slot, x in w.items():
                    f.param(t, slot, x)
                f.header(FR.NOTE, t, 0x3C00 if t < 4 else EC_.NOTES[t % 4])
                if (t < 4 and b == st_at) or (t >= 4 and b % 4 == 1):
                    f.trigger(t)
            return f.to_bytes()

        def stereo_pool(state):          # the pool's fifth slot: BEAT on the left, the same a quarter later on the right
            pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
            at_ = dsp.SMP_POOL_DDR + 0x100000
            for k, x in enumerate(pcm):
                m2.poke(state, at_ + 4 * k, (x & 0xFFFF) | (pcm[(k + len(pcm) // 4) % len(pcm)] & 0xFFFF) << 16)
            rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
            for k, w in enumerate((at_, len(pcm), rate, SM.FMT_I16S)):
                m2.poke(state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
            m2.poke(state, dsp.SMP_POOL_DDR + 4, 5)
        keep = enc(_G.FRAME - (_G.FRAME >> 5))
        # (selas gives "R10 = R10 - R8" 2 bytes but "R10 = R13 - R8" 4: R10 = PASS R13, R10 = R10 - R8 and two NOPs fill the 8)
        st_swap = (keep + ins("R10 = R10 - R8;"), ins("R10 = PASS R13;") + ins("R10 = R10 - R8;") + ins("NOP;") + ins("NOP;"))
        assert len(st_swap[0]) == len(st_swap[1]), "the F76 control changes an instruction's length"
        real_call = m4.unpack_call
        for label in ("stlate", "stlate_control") if SM.STEREO else ():     # (no stereo slot to promise without it)
            if label == "stlate_control":
                def time_left():
                    o = dict(real())
                    assert o["perc"].count(st_swap[0]) == 1, "the stereo promise's R10 is not in the PERC object once"
                    o["perc"] = o["perc"].replace(*st_swap)
                    return o
                dsp.objects = time_left
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                dsp.objects = real
            init = init_on(snap, m2mach, img, warm=True)
            init._cache = {}
            stereo_pool(init.state)
            seen, last = [], []

            def words(st):
                return {"stref": m2.word(st, ST.STREF) or 0, "any": m2.word(st, ST.ANY) or 0,
                        "promised": sum((m2.word(st, ST.EXPECT + 4 * t) or 0) & 1 for t in range(4))}

            def call(state, frame, i7=None):
                if last:
                    seen.append(words(getattr(state, "state", state)))
                r_ = real_call(state, frame, i7=i7)
                last[:] = [r_]
                return r_
            m4.unpack_call = call
            try:
                rows = LG.run(init, st_frames, blocks, counts, 1.15, False)
            finally:
                m4.unpack_call = real_call
            seen.append(words(last[0].state))
            at = LG.HIT_AT
            got[label] = {"stref": [seen[k]["stref"] for k in (at, at + 1, at + 2)], "promised": seen[at + 1]["promised"],
                          "any": [seen[k]["any"] for k in (at, at + 1, at + 2)], "late": round(rows[at + 1]["late"], 3),
                          "past": round(rows[at + 1]["late"] + rows[at + 1]["took"] - 1, 3), "lost": rows[-1]["lost"]}
            del init, img, seen, last
            gc.collect()
    finally:
        undo()
    b, c = got["build"], got["control"]

    def f138(g):
        l0, l1, l2 = g["limits"][1:4]
        return l1 <= l0 - 20_000 and abs(l2 - l0) <= 0.02 * l0      # tail_limit's floor, P'/4, sets l1 here: 26,042 lower at 0.08
    checks = {f"one block of {hit} frames: LIMIT not raised after it, no frame lost": b["limit_after"] <= b["limit_at_hit"] and b["lost"] == 0,
              "the control (the guard before v1.05: the old band, the reading as the length) raises LIMIT after the long block": c["limit_after"] > c["limit_at_hit"],
              "a block 0.08 of a frame late has that much less, and the next, on time, as much as before (F138)": f138(got["late"]),
              "the control (a whole frame, late or not) fails that": not f138(got["late_control"]),
              "a block 0.2 of a frame late (outside v1.05's band) has that much less and ends before its tick; the next as before (F75)":
                  f138(got["late20"]) and got["late20"]["past"][2] < 0,
              "the control (v1.05's band, 600,000..733,000) fails that": not (f138(got["late20_control"]) and got["late20_control"]["past"][2] < 0)}

    def f76(g):
        s0, s1, _ = g["stref"]
        return s1 == s0 and g["promised"] == ST.SLOTS - s1 >= 1
    if SM.STEREO:
        sl = got["stlate"]
        checks["four stereo notes struck on a block 0.15 of a frame late: as many promised a slot as on time, and it ends before its tick (F76)"] = \
            f76(sl) and sl["past"] < 0 and sl["lost"] == 0
        checks["the control (the promise judged on the time left, as before 2811e54a) refuses more"] = \
            got["stlate_control"]["stref"][1] > got["stlate_control"]["stref"][0]
    return {"ok": all(checks.values()), "checks": checks, "numbers": got}


def step_mtune(init, sound, machines, blocks=6) -> dict:
    """v0.96 (Q-D-5): MASTER TUNE. Every Monomachine machine plays note 64 on track 0 with the frame's master
    tune word (2648) at 0 (the runner's frames), 4400 (440.0 Hz), 4320 (432.0) and 4399 (439.9). Its voice's
    pitch word must be the note at 0 and 4400, the note + 12 log2(w / 4400) at the others (within 1e-4
    semitones, 0.01 cent), and the audio at 432 must differ from the audio at 440 (at 0 equal to it). The
    model's agreement is reported, not checked: in these first blocks PERC's tables are still filling and the
    model copies the DSP. Control (2026-12-10): the pre-fix objects fail it for every machine (pitch 64.0 at
    every setting)."""
    from dnfw.mnm import machines as MMx
    from dnfw.perc import program as PPm
    note = 0x4000
    from dnfw.mnm import core as MNC
    pitch_at = PERC_L.md.state + 4 * MNC.VW["pitch"]
    res, nums = {}, {}
    for k, name in enumerate(MMx.NAMES):
        typ = MMx.TYPES[k]
        got, outs, agree = {}, {}, {}
        for w in (0, 4400, 4320, 4399):
            def fb(b, w=w):
                f = base_frame(sound, machines, t0=typ, overrides=mnm_words(k), trigger=(b == 1))
                f.header(FR.NOTE, 0, note)
                f.put(0xA58, w)
                return f.to_bytes()
            rr = run_blocks(init, fb, blocks)
            st = rr.get("state")
            got[w] = V.bits_f32(m2.word(st.state, pitch_at) or 0) if st is not None else None
            outs[w] = [x for blk in rr["buffers"][2:] for x in blk[0]] if rr["ok"] else None
            # reported only: in these first blocks PERC's tables are still filling, when the model copies the DSP
            agree[w] = [sum(1 for blk in rr["perc"] if 0 in blk and blk[0]["model_steps"]),
                        all(v["out_mismatches"] == 0 for blk in rr["perc"] for v in blk.values())] if rr["ok"] else None
            rr.pop("state", None)
        want = {w: 64.0 + PPm.master_tune_semitones(w) for w in got}
        ok = all(got[w] is not None and abs(got[w] - want[w]) < 1e-4 for w in got)
        moved = outs[4400] is not None and outs[4320] is not None and outs[4400] != outs[4320]
        same0 = outs[0] is not None and outs[0] == outs[4400]
        nums[name] = {"pitch": {w: got[w] and round(got[w], 6) for w in got}, "model_agrees": agree}
        res[f"{name}: the pitch follows MASTER TUNE (0 and 440.0 = the note, 432.0 and 439.9 offset exactly); "
            f"the audio at 432 differs, at 0 is 440's"] = ok and moved and same0
        print(f"    {name}: {nums[name]}", flush=True)
    return {"ok": all(res.values()), "checks": res, "numbers": nums}


def step_chords(init, sound, machines, need=4, cold=None) -> dict:
    """v0.36 (the owner and misterairplane: two voices at most on a Monomachine track, the
    oldest silenced). A chord: four notes of one Monomachine machine at once (four tracks,
    one note each, as dynamic allocation spreads a chord), held 24 blocks, for each machine,
    on the memory-cost clock (step 3s scenario F's: cycles = instructions + S x (4 L2 + 10
    DDR), EMUCLK moved by it, so the frame guard decides as on the unit). Counts the voices
    sounding in each block after the attack; NEED of them for every machine but DDRW
    (reported: its cost is the tables in DDR). Our voices done by 0.8 of the frame,
    everything finite.

    v0.38: then the sample machines in chords (step_smp_chords, on COLD: the cold init, as
    the standalone check that passed on v0.37 ran)."""
    from dnfw.perc import guard as G
    from dnfw.mnm import machines as MMx
    P = 666_667
    sites = set(_after_emuclk("perc")) | set(_after_emuclk("smp")) | set(_after_emuclk("smear"))
    counts, undo_counts = _count_memory()
    S = float(os.environ.get("DNFW_MEM_SCALE", "0.9"))
    notes = (0x3C00, 0x4000, 0x4300, 0x4800)      # C, E, G, C
    res, nums = {}, {}
    only = [x for x in os.environ.get("DNFW_CHORDS_ONLY", "").split(",") if x]   # (a quicker look at some)
    try:
        for name in [n for n in MMx.NAMES if not only or n in only]:
            k = MMx.NAMES.index(name)
            typ = MMx.TYPES[k]
            b_now = {"b": 0}
            hist_of, last_hist = [None], [None]

            def cycles(r):
                return int(getattr(r, "steps_n", 0) + S * (4 * counts["L2"] + 10 * counts["DDR"]))

            def clock(r):
                r.state.uregs[fx.UREG_CODES["R8"]] = fx.Const(((b_now["b"] + 1) * P + cycles(r)) & 0xFFFFFFFF)

            def at_dispatch(r):
                for x in ("L1", "L2", "DDR"):
                    counts[x] = 0
                counts["on"] = True
                counts["hist"] = {} if b_now["b"] == 12 else None    # one sustained block's DDR pages
                if b_now["b"] == 13:
                    hist_of[0] = dict(last_hist[0] or {})
                last_hist[0] = counts["hist"] if b_now["b"] == 12 else last_hist[0]

            trace = []

            def at_perc(r):
                base = (b_now["b"] + 1) * P
                if b_now["b"] <= 8:                 # the guard's view of the attack, for the numbers
                    trace.append({"b": b_now["b"], "limit": m2.word(r.state, G.LIMIT),
                                  "cost": [m2.word(r.state, G.COST_PERC + 4 * t) for t in range(4)],
                                  "skips": m2.word(r.state, G.SKIPS)})
                m2.poke(r.state, G.MARK0, base & 0xFFFFFFFF)
                m2.poke(r.state, G.MARK, (base + cycles(r)) & 0xFFFFFFFF)
            hooks = {dsp.PERC_SW: at_perc, m3.DISPATCH: at_dispatch}
            hooks.update({x: clock for x in sites})

            def fb(b, typ=typ, k=k):
                b_now["b"] = b
                f = base_frame(sound, machines, t0=typ, overrides=mnm_words(k), trigger=False,
                               others={t: typ for t in range(1, 4)})
                for t in range(4):
                    for slot, w in mnm_words(k).items():
                        f.param(t, slot, w)
                    f.header(FR.NOTE, t, notes[t])
                    if b == 1:
                        f.trigger(t)
                return f.to_bytes()
            rr = run_blocks(init, fb, 24, extra_hooks=hooks)
            st = rr.get("state")
            end = mark0 = None
            if rr["ok"]:
                end, mark0 = m2.word(st.state, G.OURS_END), m2.word(st.state, G.MARK0)
            rr.pop("state", None)
            sounding = []
            for b in range(4, len(rr.get("perc", []))):
                blk = rr["perc"][b]
                sounding.append(sum(1 for t in range(4) if t in blk and V.peak(blk[t]["out"]) > 1e-4))
            fin = rr["ok"] and all(math.isfinite(x) for blk in rr["buffers"] for t in range(16) for x in blk[t])
            over = ((end - mark0) & 0xFFFFFFFF) / P if end is not None else None
            top = sorted((hist_of[0] or {}).items(), key=lambda kv: -kv[1])[:6]
            nums[name] = {"ddr_pages_top": [(f"{pg << 12:#010x}", n) for pg, n in top],
                          "sounding_min": min(sounding) if sounding else 0,
                          "sounding_mean": round(sum(sounding) / max(len(sounding), 1), 2),
                          "our_end_over_P": over and round(over, 3)}
            print(f"    {name}: {nums[name]}", flush=True)
            want = need if name != "DPRO-DDRW" else 3      # (v0.37: DDRW skips its zero-weight level: three fit)
            flicker = any(b2 > a2 for a2, b2 in zip(sounding, sounding[1:]))    # a dropped voice back with no note
            nums[name]["flicker"] = flicker
            nums[name]["guard_attack"] = trace
            res[f"{name}: at least {want} of the chord's 4 voices sound in every block, a voice left out stays "
                f"out until its next note (no flicker), done by 0.8 of the frame, finite"] = (
                rr["ok"] and fin and over is not None and over <= 0.8 and not flicker
                and nums[name]["sounding_min"] >= want)
    finally:
        counts["hist"] = None
        undo_counts()
    # v0.38: the sample machines in chords (after the memory counters are undone: they run as
    # the standalone check did, without the cost clock)
    sres, snums = step_smp_chords(cold if cold is not None else init, sound, machines, only=only)
    res.update(sres)
    nums.update(snums)
    return {"ok": all(res.values()), "checks": res, "numbers": nums}


# v0.38: SLICE at NOTE plays slice (note - 24) mod slices (from C1). The test BEAT's 16 slices
# are its 16 steps, "K.H.SHH.K.HKS.HH" (src/dnfw/sampler/live.py): slices 0, 2, 4, 8 are kick,
# hat, snare, kick, none of them a rest
SMP_CHORD_SLICES = (0, 2, 4, 8)


def step_smp_chords(init, sound, machines, blocks=12, only=()) -> tuple[dict, dict]:
    """v0.38: sample machines in chords. Four voice slots of one sample machine at once (four
    tracks, one note each, as the DN2's allocation spreads a chord), triggered together, BLOCKS
    blocks. ONESHOT and WERP on SAMP 4 at notes C E G C; SLICE (SLCE NOTE) on BEAT, slices 0,
    2, 4, 8 by notes (24 + k) << 8. For each: every voice sounds in every block after the
    attack, the DSP equals its model (smp_exact: no output or state mismatch), everything
    finite; ONESHOT's and WERP's voices pairwise distinct (their own notes); SLICE's each equal
    to its slice played alone. -> (checks, numbers)"""
    notes = (0x3C00, 0x4000, 0x4300, 0x4800)      # C, E, G, C
    slice_notes = tuple((24 + k) << 8 for k in SMP_CHORD_SLICES)
    cases = {
        "ONESHOT": (SM.TYPE_OF["ONESHOT"], smp_words({SM.SAMP_REC: 4}), notes),
        "WERP": (SM.TYPE_OF["WERP"], smp_words({SM.SAMP_REC: 4}), notes),
        "SLICE": (SM.TYPE_OF["SLICE"], smp_words({SM.SAMP_REC: 4, SM.SLICE_REC: 0}), slice_notes),
    }
    res, nums = {}, {}
    for name, (typ, words, nts) in cases.items():
        if only and name not in only:
            continue
        t0 = time.perf_counter()

        def fb(b, typ=typ, words=words, nts=nts):
            f = base_frame(sound, machines, t0=typ, overrides=words, trigger=b == 1,
                           others={t: typ for t in range(1, 4)}, trigger_others=True)
            for t in range(4):
                for slot, w in words.items():
                    f.param(t, slot, w)
                f.header(FR.NOTE, t, nts[t])
            return f.to_bytes()
        rr = run_blocks(init, fb, blocks)
        rr.pop("state", None)
        sounding = [sum(1 for t in range(4) if t in blk and V.peak(blk[t]["out"]) > 1e-4)
                    for blk in rr.get("smp", [])[3:]]
        n, om, sm = smp_exact(rr) if rr["ok"] else (0, -1, -1)
        series = [smp_series(rr, t) for t in range(4)]
        fin = rr["ok"] and all(math.isfinite(x) for blk in rr["buffers"] for t in range(16) for x in blk[t])
        all_sound = bool(sounding) and min(sounding) == 4
        nums[f"smp {name}"] = {"sounding": sounding, "model_blocks": n, "out_mismatches": om,
                               "state_mismatches": sm}
        if name == "SLICE":                 # each voice is its slice as it plays alone (two are kicks)
            alone = []
            for t in range(4):
                def fs(b, typ=typ, words=words, t=t):
                    f = base_frame(sound, machines, t0=typ, overrides=words, trigger=b == 1)
                    f.header(FR.NOTE, 0, slice_notes[t])
                    return f.to_bytes()
                r1 = run_blocks(init, fs, blocks)
                r1.pop("state", None)
                alone.append(series[t] == smp_series(r1, 0))
            nums[f"smp {name}"]["each_as_alone"] = alone
            res[f"{name} (sample, SLCE NOTE): a chord of BEAT's slices {', '.join(map(str, SMP_CHORD_SLICES))} on "
                f"four voices: all four sound in every block after the attack, each is its slice played alone, "
                f"the DSP equals its model, finite"] = bool(rr["ok"] and fin and all_sound and om == 0 and sm == 0
                                                             and all(alone))
        else:
            same = [(i, j) for i in range(4) for j in range(i + 1, 4) if series[i] == series[j]]
            nums[f"smp {name}"]["same_pairs"] = same
            res[f"{name} (sample): a four-note chord (SAMP 4, C E G C) on four voices: all four sound in every "
                f"block after the attack, the voices differ, the DSP equals its model, finite"] = bool(
                    rr["ok"] and fin and all_sound and om == 0 and sm == 0 and not same)
        nums[f"smp {name}"]["seconds"] = round(time.perf_counter() - t0)
        print(f"    smp {name}: {nums[f'smp {name}']}", flush=True)
    return res, nums


def _count_memory():
    """wrap every module's DM read and write: -> (counts dict, undo). Counts by region:
    L1 (the core's own), L2 (0x20000000..), DDR (0x80000000..)"""
    counts = {"L1": 0, "L2": 0, "DDR": 0, "on": False}

    import sys as _s0
    conc = _s0.modules["sharc_core.memory"]._concrete_address

    def region(a):
        a = conc(a)
        if a is None:
            return None
        if a >= 0x80000000:
            h = counts.get("hist")              # v0.36: where in DDR, by 4 KB page, when asked
            if h is not None:
                h[a >> 12] = h.get(a >> 12, 0) + 1
            return "DDR"
        return "L2" if 0x20000000 <= a < 0x20200000 else "L1"
    import sys as _s
    orig_r, orig_w = fx._dm_read, fx._dm_write

    def rd(state, address, width, *a, **k):
        if counts["on"]:
            g = region(address)
            if g:
                counts[g] += 1
        return orig_r(state, address, width, *a, **k)

    def wr(state, address, width, value):
        if counts["on"]:
            g = region(address)
            if g:
                counts[g] += 1
        return orig_w(state, address, width, value)
    patched = []
    for m in list(_s.modules.values()):
        for name, new in (("_dm_read", rd), ("_dm_write", wr)):
            if getattr(m, name, None) in (orig_r, orig_w) and getattr(m, name) is (orig_r if name == "_dm_read" else orig_w):
                patched.append((m, name, getattr(m, name)))
                setattr(m, name, new)

    def undo():
        for m, name, f in patched:
            setattr(m, name, f)
    return counts, undo


def step_cost(init, sound, machines, only=None) -> dict:
    """v0.33: what each machine costs the DSP, one voice sounding: instructions of our code a
    block, and its memory accesses by region (on the unit an L2 access costs several times an
    instruction, a DDR one about ten: complex-ping's measurements). Six blocks after the note,
    less a run with nothing sounding. Written to the report; docs/dsp-cost.md reads it."""
    from dnfw.mnm import machines as MMx
    counts, undo = _count_memory()
    rows = {}

    def measure(name, fb):
        ins = {}

        def at_perc(r):
            ins["a"] = r.steps_n
            counts["on"] = True

        def at_ping(r):
            ins.setdefault("sum", 0)
            ins["sum"] += r.steps_n - ins.get("a", r.steps_n)
            counts["on"] = False
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        rr = run_blocks(init, fb, 8, extra_hooks={dsp.PERC_SW: at_perc, dsp.PING_SW: at_ping})
        n = 8
        rows[name] = {"ok": rr["ok"], "instructions": ins.get("sum", 0) // n,
                      **{k: counts[k] // n for k in ("L1", "L2", "DDR")}}

    # v0.34 (docs/timing-model.md): the whole block too, nothing sounding -- the stock's
    # unpack, its machines' standing work, the mix -- to calibrate the cost clock against
    # the unit: its silent frame takes about 416,000 cycles (reply word 0, docs/sharc-load.md),
    # 62 % of the 666,667. cycles = instructions + S x (4 L2 + 10 DDR) solved for S
    whole = {}

    def whole_block(name, fb):
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        counts["on"] = True
        rr = run_blocks(init, fb, 4)
        counts["on"] = False
        whole[name] = {"instructions": rr.get("instructions", 0) // 4, **{k: counts[k] // 4 for k in ("L1", "L2", "DDR")}}
    try:
        whole_block("silent", lambda b: base_frame(sound, machines, trigger=False).to_bytes())
        whole_block("fm_tone_note", lambda b: base_frame(sound, machines, t0=0, trigger=b == 1).to_bytes())
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        measure("(nothing)", lambda b: base_frame(sound, machines, trigger=False).to_bytes())
        # v0.43: DNFW_COST_ONLY=mnm measures the Monomachine machines alone (the whole run is 2 h)
        # v0.86: only="smp", the sample machines alone (step smpcost, the gate's)
        only = only or os.environ.get("DNFW_COST_ONLY", "")
        for k, name in enumerate(PM.NAMES if only not in ("mnm", "smp") else ()):
            measure(name, (lambda k: lambda b: base_frame(sound, machines, overrides=perc_words(k), trigger=b == 1).to_bytes())(k))
        for k, name in enumerate(MMx.NAMES if only != "smp" else ()):
            def fb(b, k=k):
                f = base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
                for slot, w in mnm_words(k).items():
                    f.param(0, slot, w)
                return f.to_bytes()
            measure(name, fb)
        smp_names = ("ONESHOT", "WERP", "STRETCH", "REPITCH", "GRID", "SLICE") if only != "mnm" else ()
        if smp_names:
            # 2026-12-19 (audit pass 19): the sample machines' baseline is track 0 on MIDI, nothing of ours on it.
            # "(nothing)" is a resting PERC voice (base_frame's t0 5: about 10,000 cycles and 420 DDR accesses a block),
            # which credited every sample machine with that voice's cost and moved whenever the resting voice did
            # (MD_STATE_L1). The limits in step_smpcost are restated against "(midi)" with REPITCH's old room
            measure("(midi)", lambda b: base_frame(sound, machines, t0=4, trigger=False).to_bytes())
        for name in smp_names:
            measure(name, (lambda ty: lambda b: base_frame(sound, machines, t0=ty, trigger=b == 1,
                                                          overrides=smp_words({SM.SAMP_REC: 4})).to_bytes())(SM.TYPE_OF[name]))
    finally:
        undo()
    base0 = rows["(nothing)"]
    smpset = {"ONESHOT", "WERP", "STRETCH", "REPITCH", "GRID", "SLICE"}

    def row(k, v):
        base = rows.get("(midi)", base0) if k in smpset else base0
        return {"instructions": v["instructions"] - base["instructions"], "L1": v["L1"] - base["L1"],
                "L2": v["L2"] - base["L2"], "DDR": v["DDR"] - base["DDR"],
                "estimate": (v["instructions"] - base["instructions"]) + 4 * (v["L2"] - base["L2"])
                + 10 * (v["DDR"] - base["DDR"]), "ok": v["ok"]}
    table = {k: row(k, v) for k, v in rows.items() if not k.startswith("(")}
    base = base0
    ok = all(v["ok"] for v in rows.values())
    sil = whole.get("silent", {})
    mem = 4 * sil.get("L2", 0) + 10 * sil.get("DDR", 0)
    scale = round((416_000 - sil.get("instructions", 0)) / mem, 3) if mem else None
    return {"ok": ok, "checks": {"every machine measured (every block returned)": ok},
            "numbers": {"per_voice_block": table, "nothing": base, "whole_block": whole,
                        "unit_silent_cycles": 416_000, "memory_weight_scale": scale}}


def step_costsweep(init, sound, machines) -> dict:
    """December plan, week 1 (2026-12-10): each PERC and Monomachine machine's cost, one voice, over a set of
    knob settings instead of the defaults alone: defaults, every knob at 0, every knob at the top, the
    defaults with every track effect on (PERC), and three seeded random settings. step_cost's measure (8 blocks
    after the note, less a run with nothing sounding). Reported: each machine's worst estimate and the setting
    that made it. A measurement for the budget's floor table, not a pass/fail check."""
    import random
    from dnfw.mnm import machines as MMx
    counts, undo = _count_memory()
    rows = {}
    only = [x for x in os.environ.get("DNFW_SWEEP_ONLY", "").split(",") if x]

    def measure(fb):
        ins = {"blocks": []}

        def at_perc(r):
            ins["a"] = r.steps_n
            ins["l2"], ins["ddr"] = counts["L2"], counts["DDR"]
            counts["on"] = True

        def at_ping(r):
            ins.setdefault("sum", 0)
            d = r.steps_n - ins.get("a", r.steps_n)
            ins["sum"] += d
            counts["on"] = False
            # the audit's F2 (2026-12-11): each block's own estimate, so the worst block is seen, not only the mean
            ins["blocks"].append(d + 4 * (counts["L2"] - ins.get("l2", counts["L2"]))
                                 + 10 * (counts["DDR"] - ins.get("ddr", counts["DDR"])))
        for k in ("L1", "L2", "DDR"):
            counts[k] = 0
        rr = run_blocks(init, fb, 8, extra_hooks={dsp.PERC_SW: at_perc, dsp.PING_SW: at_ping})
        n = 8
        i, l2, ddr = ins.get("sum", 0) // n, counts["L2"] // n, counts["DDR"] // n
        return {"ok": rr["ok"], "instructions": i, "L2": l2, "DDR": ddr, "blocks": ins["blocks"]}

    def est(v, base):
        return (v["instructions"] - base["instructions"]) + 4 * (v["L2"] - base["L2"]) + 10 * (v["DDR"] - base["DDR"])

    def est_worst(v, base):
        """the worst single block less the silent run's mean block (the budget's number, F2)"""
        b0 = base["instructions"] + 4 * base["L2"] + 10 * base["DDR"]
        return max(v["blocks"]) - b0 if v["blocks"] else None
    try:
        base = measure(lambda b: base_frame(sound, machines, trigger=False).to_bytes())
        rng = random.Random(20261210)
        for k, name in enumerate(PM.NAMES):
            if only and name not in only:
                continue
            d = list(PL.defaults(name))
            sets = {"defaults": (d, None), "all 0": ([0.0] * 8, None), "all top": ([1.0] * 8, None),
                    "defaults, effects on": (d, [1.0] * len(PL.FX_OFF))}
            for j in range(3):
                sets[f"random {j}"] = ([rng.random() for _ in range(8)], [rng.random() for _ in range(len(PL.FX_OFF))])
            res, resw = {}, {}
            for label, (pp, fxv) in sets.items():
                v = measure((lambda pp=pp, fxv=fxv: lambda b: base_frame(
                    sound, machines, overrides=perc_words(k, pp, fxv), trigger=b == 1).to_bytes())())
                res[label] = est(v, base) if v["ok"] else None
                resw[label] = est_worst(v, base) if v["ok"] else None
            worst = max((x for x in res.values() if x is not None), default=None)
            rows[name] = {"estimates": res, "worst": worst, "worst_block": max((x for x in resw.values() if x is not None), default=None),
                          "block_estimates": resw,
                          "worst_setting": next((l for l, x in res.items() if x == worst), None)}
            print(f"    {name}: worst {worst} ({rows[name]['worst_setting']}), {res}", flush=True)
        for k, name in enumerate(MMx.NAMES):
            if only and name not in only:
                continue
            d = list(MMx.DEFAULTS[name])
            sets = {"defaults": d, "all 0": [0] * 8, "all top": [127] * 8}
            for j in range(3):
                sets[f"random {j}"] = [rng.randrange(128) for _ in range(8)]
            res, resw = {}, {}
            for label, kn in sets.items():
                def fb(b, kn=kn):
                    f = base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1)
                    for slot, w in mnm_words(k, kn).items():
                        f.param(0, slot, w)
                    return f.to_bytes()
                v = measure(fb)
                res[label] = est(v, base) if v["ok"] else None
                resw[label] = est_worst(v, base) if v["ok"] else None
            worst = max((x for x in res.values() if x is not None), default=None)
            rows[name] = {"estimates": res, "worst": worst, "worst_block": max((x for x in resw.values() if x is not None), default=None),
                          "block_estimates": resw,
                          "worst_setting": next((l for l, x in res.items() if x == worst), None)}
            print(f"    {name}: worst {worst} ({rows[name]['worst_setting']}), {res}", flush=True)
    finally:
        undo()
    ok = all(r["worst"] is not None for r in rows.values())
    return {"ok": ok, "checks": {"every machine measured at every setting": ok}, "numbers": rows}


# v0.86 LEAN: the sample voices' cost per voice and block, held (the polyphase tables in L2: DDR
# 1,253 -> 131 accesses, the estimate 16.6k -> 9.9k). The bounds leave room for small changes and
# fail a return of the tables (or anything like them) to DDR
SMPCOST_DDR_MAX = 300                       # (until 2026-12-19, against "(nothing)": kept for the record)
SMPCOST_EST_MAX = 12_000
# 2026-12-19 (audit pass 19, against "(midi)"): (estimated cycles, DDR) a block for each sample machine
SMPCOST_LIMITS = {"ONESHOT": (11_201, 322), "WERP": (11_201, 322), "STRETCH": (11_625, 496), "REPITCH": (21_988, 720),
                  "GRID": (11_201, 322), "SLICE": (11_201, 322)}


def step_smpcost(init, sound, machines) -> dict:
    """v0.86: the sample machines' cost, one voice (step_cost's measure, those machines alone), each under its
    SMPCOST_LIMITS (estimated cycles, DDR accesses) a block. 2026-12-19 (audit pass 19): measured against track 0 on
    MIDI, the limits restated from v1.12's figures with the room REPITCH had against the old baseline (652 cycles,
    107 DDR): tighter than before for every machine but REPITCH, as tight for REPITCH"""
    r = step_cost(init, sound, machines, only="smp")
    t = r["numbers"]["per_voice_block"]
    names = tuple(SMPCOST_LIMITS)
    checks = dict(r["checks"])
    checks["each sample machine under its DDR limit a block (" + ", ".join(f"{n} {v[1]}" for n, v in SMPCOST_LIMITS.items()) + ")"] = all(
        n in t and t[n]["DDR"] <= SMPCOST_LIMITS[n][1] for n in names)
    checks["each sample machine under its estimated cycles a block (" + ", ".join(f"{n} {v[0]:,}" for n, v in SMPCOST_LIMITS.items()) + ")"] = all(
        n in t and t[n]["estimate"] <= SMPCOST_LIMITS[n][0] for n in names)
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {n: t.get(n) for n in names}}


def step_garbage(init, sound, machines) -> dict:
    """v0.33 (the freeze and silence reports; complex-ping: power-on memory holds garbage, NaN
    common, and one NaN in a feedback state silences the unit): every Machinedrum and
    Monomachine machine started on voice state that is not what a previous note left -- the
    sixteen 1 KB voice slots in L2 and the Monomachine's shared scratch (keys, costs, the
    voice order) filled with 0xFFFFFFFF (NaN) or random words before the first block. Each
    run must return every block (no halt, no stray jump), the machine's track must be
    finite from the note's block on, and PERC's bit-exact to its model (which reads the same
    memory at entry)."""
    import random as _r
    from dnfw.mnm import machines as MMx
    fills = {"nan": lambda k: 0xFFFFFFFF, "random": (lambda g: lambda k: g.getrandbits(32))(_r.Random(33))}
    spans = [(dsp.MD_STATE_L2, 16 * 1024), (dsp.MNM_SCRATCH_L2, dsp.MNM_SCRATCH_BYTES),
             (PP.ORD_DM, PP.ORD_END - PP.ORD_FIRST),              # 2026-12-19: the voice order's words in L1
             (dsp.MNM_RENDER_DM, dsp.MNM_RENDER_BYTES),          # v0.43: the render scratch in L1
             (dsp.PI_SCRATCH_DM, dsp.PI_SCRATCH_BYTES)]          # v0.75: the P-I machines' block scratch
    res, bad = {}, []

    def filled(fill):
        done = {"n": 0}

        def poke(r):
            if done["n"]:
                return
            done["n"] = 1
            for a, n in spans:
                for k in range(0, n, 4):
                    m2.poke(r.state, a + k, fill(k))
        return {dsp.PERC_SW: poke}

    def finite_from(rr, t, b0=1):
        return rr["ok"] and all(math.isfinite(x) for blk in rr["buffers"][b0:] for x in blk[t])
    for fname, fill in fills.items():
        for g in range((PM.N + 7) // 8):         # the Machinedrum machines, eight tracks a run
            n_g = min(8, PM.N - 8 * g)

            def fb(b, g=g, n_g=n_g):
                f = base_frame(sound, machines, overrides=perc_words(8 * g), trigger=b == 1,
                               others={t: 5 for t in range(1, n_g)}, trigger_others=True)
                for t in range(1, n_g):
                    for slot, w in perc_words(8 * g + t).items():
                        f.param(t, slot, w)
                return f.to_bytes()
            rr = run_blocks(init, fb, 6, extra_hooks=filled(fill))
            ok = rr["ok"] and all(finite_from(rr, t) for t in range(n_g)) and perc_exact(rr)[1:] == (0, 0)
            res[f"{fname}_md{g}"] = {"ok": ok, "halt": rr.get("halt")}
            if not ok:
                bad.append(f"{fname}_md{g}")
        for k, name in enumerate(MMx.NAMES):    # each Monomachine machine, beside a PERC voice
            def fb(b, k=k):
                f = base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b == 1, others={1: 5}, trigger_others=True)
                for slot, w in mnm_words(k).items():
                    f.param(0, slot, w)
                for slot, w in perc_words(0).items():
                    f.param(1, slot, w)
                return f.to_bytes()
            rr = run_blocks(init, fb, 6, extra_hooks=filled(fill))
            ok = rr["ok"] and finite_from(rr, 0) and finite_from(rr, 1)
            res[f"{fname}_{name}"] = {"ok": ok, "halt": rr.get("halt")}
            if not ok:
                bad.append(f"{fname}_{name}")
        print(f"    garbage {fname}: {len([k for k in res if k.startswith(fname)])} runs", flush=True)
    checks = {"every Machinedrum and Monomachine machine, started on NaN or random voice state and "
              "scratch: every block returns, its track finite, PERC bit-exact": not bad}
    return {"ok": not bad, "checks": checks, "numbers": {"failing": bad, "runs": res}}


def step_slotedge(init, sound, machines) -> dict:
    """v0.99 (Q-D-17's MIDI lead, 2026-12-12: distortion that survives a reboot and only comes with heavy CC
    traffic). Our machines read WaveTone's records in the machine page's slots 25..64; a CC or NRPN reaching any
    of them writes it with no UI in the way, and the value is saved with the project. Every slot of the page is
    set to each edge word a 16-bit slot can hold (0, 0x7F00, 0x7FFF, 0x8000, 0xFFFF) for every Machinedrum and
    Monomachine machine, a note on block 1: every block must return, the track stay finite and under 8.0 (no
    blown voice); then, from block 5, the machine's own defaults and a new note on block 6: finite and under
    8.0 again (nothing the edge values left behind)."""
    from dnfw.mnm import machines as MMx
    EDGES = tuple(int(x, 16) for x in os.environ.get("DNFW_SLOTEDGE_EDGES", "0000,7f00,8000,ffff").split(","))
    LIMIT = 8.0
    res, bad = {}, []

    def peak(rr, t, b0, b1):
        xs = [x for blk in rr["buffers"][b0:b1] for x in blk[t]]
        if not all(math.isfinite(x) for x in xs):
            return float("inf")
        return max((abs(x) for x in xs), default=0.0)

    digest = {}

    def judge(key, rr, tracks):
        import hashlib
        digest[key] = hashlib.sha256(repr([[blk[t] for t in tracks] for blk in rr["buffers"][:5]]).encode()).hexdigest()
        p_edge = max(peak(rr, t, 1, 5) for t in tracks)
        p_after = max(peak(rr, t, 6, 10) for t in tracks)
        ok = bool(rr["ok"]) and p_edge < LIMIT and p_after < LIMIT
        res[key] = {"ok": ok, "halt": rr.get("halt"), "peak_edge": round(p_edge, 3), "peak_after": round(p_after, 3)}
        if not ok:
            bad.append(key)

    for e in EDGES:
        for g in range((PM.N + 7) // 8):        # the Machinedrum machines, eight tracks a run
            n_g = min(8, PM.N - 8 * g)

            def fb(b, g=g, n_g=n_g, e=e):
                edge = b < 5
                f = base_frame(sound, machines, overrides=perc_words(8 * g), trigger=b in (1, 6),
                               others={t: 5 for t in range(1, n_g)}, trigger_others=True)
                for t in range(n_g):
                    words = perc_words(8 * g + t)
                    for slot in range(25, 65):
                        if edge and slot != PERC_TYPE_SLOT:
                            f.param(t, slot, e)
                        elif slot in words:
                            f.param(t, slot, words[slot])
                return f.to_bytes()
            judge(f"{e:04x}_md{g}", run_blocks(init, fb, 10), range(n_g))
        for k, name in enumerate(MMx.NAMES):     # each Monomachine machine on track 0
            def fb(b, k=k, e=e):
                edge = b < 5
                f = base_frame(sound, machines, t0=MMx.TYPES[k], trigger=b in (1, 6))
                words = mnm_words(k)
                for slot in range(25, 65):
                    if edge:
                        f.param(0, slot, e)
                    elif slot in words:
                        f.param(0, slot, words[slot])
                return f.to_bytes()
            judge(f"{e:04x}_{name}", run_blocks(init, fb, 10), (0,))
        print(f"    slotedge {e:04x}: {len([k for k in res if k.startswith(f'{e:04x}')])} runs, "
              f"{len([k for k in bad if k.startswith(f'{e:04x}')])} failing", flush=True)
    # past the top of a slot's range is the top: every word over 0x7F00 must play exactly as 0x7F00 (the
    # parameters' clamp; a missing clamp, the step's negative control, plays them differently)
    clamp_bad = []
    for key, d in digest.items():
        e, rest = key.split("_", 1)
        if e in ("7fff", "8000", "ffff") and f"7f00_{rest}" in digest and d != digest[f"7f00_{rest}"]:
            clamp_bad.append(key)
    checks = {"every slot of the machine page at each edge word (as a CC can leave it), every Machinedrum and "
              "Monomachine machine: every block returns, finite and under 8.0, and clean after its defaults": not bad,
              "a word past a slot's top plays exactly as its top (0x8000 and 0xFFFF as 0x7F00)": not clamp_bad}
    return {"ok": not bad and not clamp_bad, "checks": checks,
            "numbers": {"failing": bad, "unclamped": clamp_bad, "runs": res}}


def step_wipe(init, sound, machines) -> dict:
    """v0.34 (the owner's O13: P-I machines silent on the same voices every time; the cause:
    v0.33's output guard stored its loop counter instead of zeros when it wiped a voice, so
    a voice that once went non-finite never reset). For PI-BD and PI-RS on track 0: a note on
    block 1; from block 4 the voice's P-I delay lines are all NaN (as poisoned memory on the
    unit); the guard must wipe the voice once (BLOWN_COUNT 1, its slot and type recorded,
    WHERE naming the delay lines), the tainted block must be silent, the voice's state must
    be all zeros after that block, and a new note on block 8 must sound, finite, with no
    second wipe. PERC bit-exact to its model throughout (the model, like the core, carries a
    NaN input through every float operation)."""
    from dnfw.perc import guard as G
    from dnfw.md import core as MDK
    res, bad = {}, []
    for name in ("PI-BD", "PI-RS"):
        k = PM.NAMES.index(name)
        done = {"poked": 0, "state_after": None}

        def at_dispatch(r, done=done):
            # block 4's dispatch, before PERC's entry (where run_blocks runs the model on the
            # DSP's memory, so the model sees the poison too): the delay lines all NaN
            done["blocks"] = done.get("blocks", 0) + 1
            if done["blocks"] == 5 and not done["poked"]:
                done["poked"] = 1
                base = dsp.MD_DELAY_DDR
                for j in range(MDK.PI_DELAY_WORDS):
                    m2.poke(r.state, base + 4 * j, 0xFFC00000)

        def at_perc(r, done=done):
            # block 5's entry: the state the wipe left, and the record
            if done.get("blocks") == 6:
                done["state_after"] = [m2.word(r.state, dsp.PERC_STATE_DM + 4 * j) for j in range(32)]
                done["count_after"] = m2.word(r.state, G.BLOWN_COUNT)
                done["info"] = m2.word(r.state, G.BLOWN_INFO)
                done["where"] = m2.word(r.state, G.BLOWN_WHERE)
                done["word"] = m2.word(r.state, G.BLOWN_WORD)

        def fb(b, k=k):
            return base_frame(sound, machines, overrides=perc_words(k), trigger=b in (1, 8)).to_bytes()
        rr = run_blocks(init, fb, 12, extra_hooks={m3.DISPATCH: at_dispatch, dsp.PERC_SW: at_perc})
        st = rr.get("state")
        count_end = m2.word(st.state, G.BLOWN_COUNT) if rr["ok"] else None
        mask = m2.word(st.state, G.BLOWN_MASK) if rr["ok"] else None
        rr.pop("state", None)
        # PERC's own output for track 0 (what the guard left), not the buffer after the stock chain
        outs = [blk[0]["out"] if 0 in blk else [] for blk in rr["perc"]] if rr["ok"] else []
        peak = lambda b0, b1: max((abs(x) for blk in outs[b0:b1] for x in blk), default=0.0)   # noqa: E731
        tainted_silent = rr["ok"] and len(outs[4]) == 32 and all(x == 0.0 for x in outs[4])
        after = rr["ok"] and all(math.isfinite(x) for blk in outs[5:] for x in blk)
        checks = {
            "the note sounds before the poison (blocks 1..3)": rr["ok"] and peak(1, 4) > 0.01,
            "the poisoned block is silent (block 4)": tainted_silent,
            "the guard wiped the voice once, at that block": done.get("count_after") == 1 and count_end == 1,
            # (BLOWN_MASK is sent and cleared by the link's idle packet every block: the
            # ColdFire's copy is checked in test_perc_live and the link's unit test)
            "the record: slot 0, this machine, the delay lines, the NaN": done.get("info") == k << 8
                and done.get("where") == G.WHERE_DELAY and done.get("word") == 0xFFC00000,
            "the voice's state is all zeros after the wipe": done.get("state_after") is not None
                and all(w == 0 for w in done["state_after"]),
            "the new note sounds (blocks 8..11), finite": rr["ok"] and peak(8, 12) > 0.01 and after,
            "PERC bit-exact to its model": rr["ok"] and perc_exact(rr)[1:] == (0, 0),
        }
        res[name] = {"ok": all(checks.values()), "checks": checks, "halt": rr.get("halt"),
                     "debug": {"done": {k: v for k, v in done.items() if k != "state_after"}, "state_after": done.get("state_after"),
                               "count_end": count_end, "mask": mask, "peaks": [peak(b, b + 1) for b in range(12)],
                               "perc": perc_exact(rr) if rr["ok"] else None,
                               "mism": [(b, {t: (v["out_mismatches"], v["state_mismatches"]) for t, v in blk.items()}) for b, blk in enumerate(rr.get("perc", []))]}}
        if not res[name]["ok"]:
            bad.append(name)
        print(f"    wipe {name}: {'ok' if res[name]['ok'] else 'FAIL'}", flush=True)
    checks = {f"{name}: {c}": v for name, r in res.items() for c, v in r["checks"].items()}
    return {"ok": not bad, "checks": checks, "numbers": {"failing": bad, "runs": res}}


# -- step 3b: the sample machines (v0.13, docs/sampler.md) ----------------------------------------

def smp_words(values: dict | None = None) -> dict:
    """frame slot -> word for a sample machine: SL.Harness.defaults() plus VALUES
    {record: knob value 0..top}"""
    v = {SM.TUNE_REC: 60, SM.PLAY_REC: 127, SM.SAMP_REC: 1, SM.LEV_REC: SM.LEV_UNITY,
         SM.STRT_REC: 0, SM.LEN_REC: 127, SM.LOOP_REC: 0, SM.SLEN_REC: 0, **(values or {})}
    out = {}
    for rec, x in v.items():
        slot, lo, top = SM.RECORDS[rec]
        out[slot] = (min(top, max(0, x)) + lo) << 8
    return out


def smp_series(run, t) -> list[float]:
    return [x for blk in run["smp"] if t in blk for x in blk[t]["out"]]


def smp_rseries(run, t) -> list[float]:
    """stereo 2b: voice T's R block, block after block (32 zeros where it had no slot: no R)"""
    return [x for blk in run["smp"] if t in blk for x in (blk[t].get("rout") or [0.0] * BLOCK)]


def smp_exact(run) -> tuple[int, int, int]:
    n = o = st = 0
    for blk in run["smp"]:
        for v in blk.values():
            n += 1
            o += v["out_mismatches"]
            st += v["state_mismatches"]
    return n, o, st


PAN_BLOCKS = 0x254A60     # stock's pan stage reads each voice's block pointer here (I3 = 0x254a60 + 4 v)
HIGH_VOICES = (9, 15)     # v0.76-t3: a stereo note on these voices (NiKo: 9-16 went mono on t2)


def step_stereo(init, sound, machines, blocks: int = 8) -> dict:
    """stereo (docs/stereo-assessment.md, stages 2b-4), end to end through stock's chain: KICK
    as an int16 mono sample, as a stereo sample with R = L, with R silent, and with R = -L/2,
    and each channel alone as mono, on ONESHOT, with the sound's parameters moving every
    block (indices 66..92 and 95..99 swept, TUNE stepping), the same frames in every run. Checks: every
    run bit-exact to the model (R's block included); R = L renders L and R each bit for bit
    the mono sample, and every track buffer after the voices-into-tracks sum (both halves of
    all 16 tracks) and the main mix are bit for bit the mono run's, every block; R silent
    leaves every L half the mono run's while track 0's R half differs (the negative: R's
    path is live); R = -L/2 puts the mono R sample's block in R's slot."""
    ONE = SM.TYPE_OF["ONESHOT"]
    kpcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[0]]
    rate_w = struct.unpack("<I", struct.pack("<f", SL.test_rates()[0]))[0]
    at = dsp.SMP_POOL_DDR + 0x100000

    def mono(pcm):
        pcm = pcm + [0] * (len(pcm) & 1)
        return [(pcm[k] & 0xFFFF) | (pcm[k + 1] & 0xFFFF) << 16 for k in range(0, len(pcm), 2)]

    def st(lp, rp):
        return [(a & 0xFFFF) | (b & 0xFFFF) << 16 for a, b in zip(lp, rp)]

    base = {**machines.get(1, {}), **sound}

    def moving(b):                          # the sound's indices 66..92, 95..99 moving about their
        w = {}                              # defaults (+-0x0c00), TUNE stepping
        for i in [*range(66, 93), *range(95, 100)]:
            if i in base:
                d = ((i * 7 + b * 3) % 7 - 3) * int(os.environ.get("ST_D", "0x200"), 0)
                w[i] = max(0, min(0x7F00, base[i] + d)) & 0xFF00
        return {**w, **smp_words({SM.TUNE_REC: 60 + 3 * (b % 5)})}

    def fb_of(cf, trig=(1,), busy=0, pans=None):
        # BUSY = V > 0 (v0.76-t3, NiKo on t2: stereo goes mono, and the sampler can fall silent,
        # when a stereo note lands on voices 9..16): the frame's records are per voice (the
        # ColdFire allocates voices), so the note is put on record V: ONESHOT there with the moving
        # words, record 0 MIDI, the same filter type
        fm = [int(x) for x in os.environ.get("ST_FM", "").split(",") if x]   # dev: FM Tone notes on these records

        def add_fm(f, b):
            for v in fm:
                f.header(FR.MACHINE, v, 0)
                f.sound(v, machines.get(0, {}))
                f.header(FR.NOTE, v, 0x3000 + 0x100 * v)
                if b in trig:
                    f.trigger(v)

        def panned(f):                      # v0.76-t5: PAN (frame index 89) per voice record
            for v_, w_ in (pans or {}).items():
                f.param(v_, 89, w_)
            return f

        def fb(b):
            return panned_bytes(b)

        def panned_bytes(b):
            if not busy:
                f = base_frame(sound, machines, t0=ONE, overrides=moving(b), trigger=b in trig)
                f.header(FR.FILTER, 0, FR.FILTER_TO_DSP[cf])
                add_fm(f, b)
                return panned(f).to_bytes()
            f = base_frame(sound, machines, t0=4, others={busy: ONE})
            f.sound(busy, sound)                     # the sound's own words (level, pan...), as track 0 has
            for slot, w in {**machines.get(1, {}), TUN1: TUN1_ZERO, **moving(b)}.items():
                f.param(busy, slot, w)
            f.header(FR.NOTE, busy, 0x3C00)
            if b in trig:
                f.trigger(busy)
            f.header(FR.FILTER, busy, FR.FILTER_TO_DSP[cf])
            add_fm(f, b)
            return panned(f).to_bytes()
        return fb

    def run(words, fmt, cf=0, trig=(1,), frames=None, busy=0, tracks=None, capture=None, tables=None, pans=None):
        fb = fb_of(cf, trig, busy, pans)
        nfr = len(kpcm) if frames is None else frames
        tb, mix = [], []
        done = []

        def poke(r):
            if not done:
                for k, w in enumerate(words):
                    m2.poke(r.state, at + 4 * k, w)
                done.append(1)
            for k, w in enumerate((at, nfr, rate_w, fmt)):
                m2.poke(r.state, dsp.SMP_POOL_DDR + 8 + 4 * k, w)
            if busy and os.environ.get("ST_TRACK"):
                m2.poke(r.state, ST.VOICE_TRACK + 2 * busy, int(os.environ["ST_TRACK"]))
            # v0.76-t4: voices on tracks of their own (the runner's frames leave every voice on
            # track 0, which hid t1..t3's track lookup: voice v's track word is at + 2 v)
            envt = {int(a_): int(b_) for a_, b_ in (x.split(":") for x in os.environ.get("ST_TRACKS", "").split(",") if x)}
            for a_, w_ in (tables or {}).items():
                m2.poke(r.state, a_, w_)
            for x in os.environ.get("ST_POKES", "").split(","):     # dev: raw words (ADDR:VALUE)
                if x:
                    a_, b_ = x.split(":")
                    m2.poke(r.state, int(a_, 0), int(b_, 0))
            for v_, t_ in {**envt, **(tracks or {})}.items():
                m2.poke(r.state, ST.VOICE_TRACK + 2 * v_, t_)
        sbuf, ptrs, vblk = [], [], []
        gains = []                           # (dev, ST_PV_DEBUG: the pan stage's gain words per voice)
        vbt = []                             # (dev, ST_TRACE_VB/ST_TRACE_PCS: a block's peak at those pcs)
        vba = []                             # (dev, ST_TRACE_ALL=pc: every voice block's peak there)

        anys = []

        vtrack = []

        def after_sum(r):
            if not vtrack:
                vtrack.append([m2.word(r.state, ST.VOICE_TRACK + 4 * i) or 0 for i in range(16)])
                vtrack.append([hex(m2.word(r.state, ST.VOICE_BLOCK + 4 * i) or 0) for i in range(16)])
                vtrack.append([hex(m2.word(r.state, 0x254A60 + 4 * i) or 0) for i in range(16)])
            anys.append((m2.word(r.state, ST.ANY) or 0, m2.word(r.state, ST.laddr(0, 0)) or 0))
            tb.append([m2.word(r.state, ST.TRACK_BUF + 4 * i) or 0 for i in range(16 * 64)])
            ptrs.append([m2.word(r.state, ST.STEREO_PTR + 4 * i) or 0 for i in range(32)])
        trace = []

        def tr(site):
            def h(r):
                if os.environ.get("ST_TRACE") and len(trace) < 400:
                    trace.append((hex(site), {n: hex(m2.word_reg(r, n) & 0xFFFFFFFF) for n in
                                              (os.environ["ST_TRACE_REGS"].split(",") if os.environ.get("ST_TRACE_REGS") else
                                               ("CURLCNTR", "I0", "I1", "I2", "I3", "I4", "I5", "M4", "M5", "M6", "M7", "R0", "R1", "R2", "R4", "R8", "R12", "R14", "R15"))}))
            return h
        hooks = {dsp.PERC_SW: poke,
                 **({sw: tr(sw) for sw in [int(x, 0) for x in os.environ.get("ST_TRACE_AT", "0x1C9AF6").split(",")]} if os.environ.get("ST_TRACE") else {}),
                 # the pan stage's end (sw 0x1c9b33): each voice's stereo buffer, what the sends and
                 # the main bus read (the runner writes them since G12, sharc_dn2_fixups)
                 **{pc_: (lambda pc__: (lambda r: vbt.append((pc__, max((abs(struct.unpack("<f", struct.pack("<I", m2.word(r.state, int(os.environ["ST_TRACE_VB"], 0) + 4 * i_) or 0))[0])
                                                                  for i_ in range(32)), default=0.0)))))(pc_)
                    for pc_ in ([int(x_, 0) for x_ in os.environ.get("ST_TRACE_PCS", "").split(",") if x_]
                                if os.environ.get("ST_TRACE_VB") else [])},
                 **({int(os.environ["ST_TRACE_ALL"], 0): lambda r: vba.append([max((abs(struct.unpack("<f", struct.pack("<I", m2.word(r.state, (m2.word(r.state, 0x254A60 + 4 * u_) or 0) + 4 * i_) or 0))[0])
                                                                        for i_ in range(32)), default=0.0) for u_ in range(16)])}
                    if os.environ.get("ST_TRACE_ALL") else {}),
                 0x1C9AE4: lambda r: gains.append([[m2.word(r.state, base_ + 0x1C * v_) or 0 for v_ in range(16)]
                                                   for base_ in (0x254DB4, 0x254F74, 0x254BF4)]) if os.environ.get("ST_PV_DEBUG") else None,
                 0x1C9B33: lambda r: (sbuf.append([m2.word(r.state, ST.STEREO_BUF + 4 * i) or 0
                                                   for i in range(16 * 64)]),
                                      vblk.append([[m2.word(r.state, (m2.word(r.state, PAN_BLOCKS + 4 * v) or 0) + 4 * i) or 0
                                                    for i in range(BLOCK)] for v in range(16)])),
                 ST.SUM_POST_SITE + 3: after_sum}
        cap = {"stock_trk": [], "stock_fade": [], "hook_i3": [], "hook_fade": []}
        if capture:                          # v0.76-t4: what stock's sum and our sum hook read for each voice
            hooks[0x1C251A] = lambda r_: cap["stock_trk"].append(m2.word_reg(r_, "R2") & 0xFFFFFFFF)
            hooks[0x1C2522] = lambda r_: cap["stock_fade"].append(m2.word_reg(r_, "R1") & 0xFFFFFFFF)
            hooks[capture[0]] = lambda r_: cap["hook_i3"].append(m2.word_reg(r_, "I3") & 0xFFFFFFFF)
            hooks[capture[1]] = lambda r_: cap["hook_fade"].append(m2.word_reg(r_, "R0") & 0xFFFFFFFF)
        r = run_blocks(init, fb, blocks, extra_hooks=hooks)
        r["cap"] = cap
        r["sbuf"], r["ptrs"], r["anys"], r["vtrack"] = sbuf, ptrs, anys, vtrack
        r["trace"] = trace
        r["vblk"] = vblk
        r["gains"] = gains
        r["vbt"] = vbt
        r["vba"] = vba
        r["odd"] = (m2.word(r["state"].state, ST.ODD) or 0) if r.get("state") is not None else None
        r.pop("state", None)
        r["tb"] = tb
        return r
    rpcm = [-(x // 2) for x in kpcm]
    if os.environ.get("ST_FMPROBE") is not None:     # dev probe (NiKo/Senpai on t3): a stereo note beside FM voices
        busy = int(os.environ["ST_FMPROBE"] or 0)
        pr = {"mono": run(mono(kpcm), SM.FMT_I16, busy=busy), "mono_r": run(mono(rpcm), SM.FMT_I16, busy=busy),
              "half": run(st(kpcm, rpcm), SM.FMT_I16S, busy=busy)}
        for k, r in pr.items():
            print(f"      fmprobe {k}: ok={r['ok']} vtrack={r.get('vtrack')}", flush=True)
        for v in range(16):
            same = [b_[v] for b_ in pr["half"]["vblk"]] == [b_[v] for b_ in pr["mono"]["vblk"]]
            nz = any(any(b_[v]) for b_ in pr["mono"]["vblk"])
            print(f"        voice {v}: block after pan half == mono {same}; sounding in mono {nz}", flush=True)
        sb = lambda r, v, lo: [w[v * 64 + lo + i] for w in r.get("sbuf", []) for i in range(32)]   # noqa: E731
        print(f"        stereo voice {busy}: L == mono {sb(pr['half'], busy, 0) == sb(pr['mono'], busy, 0)}, "
              f"R == mono_r {sb(pr['half'], busy, 32) == sb(pr['mono_r'], busy, 32)}", flush=True)
        for v in range(16):
            if v != busy and (sb(pr["half"], v, 0) != sb(pr["mono"], v, 0) or sb(pr["half"], v, 32) != sb(pr["mono"], v, 32)):
                print(f"        voice {v}'s stereo buffer DIFFERS between the stereo and the mono run", flush=True)
        tbv = lambda r, t, lo: [w[t * 64 + lo + i] for w in r.get("tb", []) for i in range(32)]   # noqa: E731
        for nm in ("mono", "mono_r", "half"):
            print(f"        {nm}: nonzero words per track L/R: " + " ".join(
                f"{t}:{sum(1 for x in tbv(pr[nm], t, 0) if x)}/{sum(1 for x in tbv(pr[nm], t, 32) if x)}" for t in range(16)), flush=True)
        for t in range(16):
            if any(tbv(pr["mono"], t, 0)) or any(tbv(pr["half"], t, 32)):
                print(f"        track {t}: half L == mono L {tbv(pr['half'], t, 0) == tbv(pr['mono'], t, 0)}, half R == mono_r R "
                      f"{tbv(pr['half'], t, 32) == tbv(pr['mono_r'], t, 32)}, half R == mono R {tbv(pr['half'], t, 32) == tbv(pr['mono'], t, 32)}", flush=True)
        return {"ok": False, "checks": {"probe": False}, "numbers": {}, "runs": {}}
    if os.environ.get("ST_COMB"):           # a development probe (v0.84-t7): one comb type's runs alone
        cf, cv = (int(x) for x in os.environ["ST_COMB"].split(","))
        flt_ = lambda w: struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]   # noqa: E731
        pr = {"cmono": run(mono(kpcm), SM.FMT_I16, cf, busy=cv), "cmonor": run(mono(rpcm), SM.FMT_I16, cf, busy=cv),
              "chalf": run(st(kpcm, rpcm), SM.FMT_I16S, cf, busy=cv), "clonly": run(st(kpcm, [0] * len(kpcm)), SM.FMT_I16S, cf, busy=cv)}
        for k, r in pr.items():
            print(f"      comb {k}: ok={r['ok']} odd={r.get('odd')} blocks={len(r.get('tb', []))}", flush=True)
        for bi in range(len(pr["chalf"].get("tb", []))):
            h, m_, mr, lo = (pr[k]["tb"][bi] for k in ("chalf", "cmono", "cmonor", "clonly"))
            dl = [i for i in range(32) if h[i] != m_[i]]
            dr = [i for i in range(32) if h[32 + i] != mr[32 + i]]
            sh, sr = pr["chalf"]["sbuf"][bi], pr["cmonor"]["sbuf"][bi]
            print(f"        block {bi}: voice {cv} stereo buffer R != mono_r R at {[i for i in range(32) if sh[cv * 64 + 32 + i] != sr[cv * 64 + 32 + i]][:6]}, "
                  f"L != mono_r L (mono_r's own L) {sum(1 for i in range(32) if sh[cv * 64 + i] != pr['cmono']['sbuf'][bi][cv * 64 + i])}", flush=True)
            print(f"        block {bi}: half L != mono L at {dl[:6]} ({len(dl)}), half R != mono_r R at {dr[:6]} ({len(dr)}); "
                  f"lonly L == mono L {lo[:32] == m_[:32]}, lonly R == mono R {lo[32:64] == m_[32:64]}", flush=True)
            if dr:
                i = dr[0]
                print(f"          R[{i}]: half {flt_(h[32 + i]):.7g} mono_r {flt_(mr[32 + i]):.7g} mono {flt_(m_[32 + i]):.7g}; "
                      f"L[{i}] half {flt_(h[i]):.7g} mono {flt_(m_[i]):.7g}", flush=True)
        return {"ok": False, "checks": {"probe": False}, "numbers": {}, "runs": {}}
    if os.environ.get("ST_PROBE"):          # a development probe: the busy runs alone, their voices
        busy = int(os.environ["ST_PROBE"])
        pr = {"mono": run(mono(kpcm), SM.FMT_I16, busy=busy), "half": run(st(kpcm, rpcm), SM.FMT_I16S, busy=busy),
              "mono_r": run(mono(rpcm), SM.FMT_I16, busy=busy), "half0": run(st(kpcm, rpcm), SM.FMT_I16S)}
        for k, r in pr.items():
            vs = sorted({v for blk in r.get("smp", []) for v in blk})
            print(f"      probe {k}: ok={r['ok']} voices={vs} anys={r.get('anys', [])[:6]}", flush=True)
            for v in vs:
                print(f"        voice {v}: L peak {V.peak(smp_series(r, v)):.4f} R peak {V.peak(smp_rseries(r, v)):.4f}", flush=True)
        if all(r["ok"] for r in pr.values()):
            for v in sorted({v for blk in pr["half"].get("smp", []) for v in blk}):
                print(f"        voice {v}: half L == mono {smp_series(pr['half'], v) == smp_series(pr['mono'], v)}, "
                      f"half R == mono_r {smp_rseries(pr['half'], v) == smp_series(pr['mono_r'], v)}", flush=True)
            for v in (0, busy):
                sb = lambda r, lo: [w[v * 64 + lo + i] for w in r.get("sbuf", []) for i in range(32)]   # noqa: E731
                print(f"        voice {v} stereo buffer: half L == mono L {sb(pr['half'], 0) == sb(pr['mono'], 0)}, "
                      f"half R == mono_r R {sb(pr['half'], 32) == sb(pr['mono_r'], 32)}, "
                      f"half R == mono R (mono on R) {sb(pr['half'], 32) == sb(pr['mono'], 32)}, "
                      f"nonzero L/R words {sum(1 for x in sb(pr['half'], 0) if x)}/{sum(1 for x in sb(pr['half'], 32) if x)}", flush=True)
            def fl(w):
                return struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]
            for nm in ("half", "mono"):
                for bi, (h, m_) in enumerate(zip(pr[nm].get("sbuf", []), pr["mono"].get("sbuf", []))):
                    if bi < 6:
                        hv = [round(fl(x), 5) for x in h[busy * 64:busy * 64 + 4]] + [round(fl(x), 5) for x in h[busy * 64 + 32:busy * 64 + 36]]
                        print(f"        {nm} block {bi} voice {busy} sbuf L[0:4] R[0:4]: {hv}", flush=True)
            for bi, blk in enumerate(pr["mono"].get("smp", [])[:6]):
                if busy in blk:
                    print(f"        mono block {bi} voice {busy} out[0:4]: {[round(x, 5) for x in blk[busy]['out'][:4]]}", flush=True)
            for nm in ("mono", "half"):
                sb_ = pr[nm].get("sbuf", [])
                nz = sorted({k for blk in sb_ for k in range(16) if any(blk[k * 64:(k + 1) * 64])})
                print(f"        {nm}: stereo buffers holding sound: {nz}; voice tracks {pr[nm].get('vtrack')}", flush=True)
            for nm in ("mono", "half", "half0"):
                pk = []
                for k in range(16):
                    mx = 0.0
                    for blk in pr[nm].get("sbuf", []):
                        for x in blk[k * 64:(k + 1) * 64]:
                            f_ = fl(x)
                            if f_ == f_ and abs(f_) < 1e6:
                                mx = max(mx, abs(f_))
                    pk.append(round(mx, 3))
                print(f"        {nm}: each stereo buffer's peak: {pk}", flush=True)
            for v in range(16):
                same = [b[v] for b in pr["half"]["vblk"]] == [b[v] for b in pr["mono"]["vblk"]]
                if not same or v in (0, busy, 5):
                    print(f"        voice {v}'s block after the pan stage: half == mono {same}", flush=True)
            print(f"        ODD (unrecognised changes, R fell back to L): half {pr['half'].get('odd')}, half0 {pr['half0'].get('odd')}", flush=True)
            if os.environ.get("ST_TRACE"):
                for site, regs in pr["mono"]["trace"][:40]:
                    print("        trace", site, " ".join(f"{k}={v}" for k, v in regs.items()), flush=True)
            pt = pr["mono"].get("ptrs", [])
            if pt:
                print("        stereo table (mono run, block 2):", [hex(x) for x in pt[2]], flush=True)
                print(f"        STEREO_BUF {ST.STEREO_BUF:#x}: voice v's L at +0x100 v, R at +0x80 + 0x100 v (the hook's model)", flush=True)
            tbv = lambda r, t, lo: [w[t * 64 + lo + i] for w in r.get("tb", []) for i in range(32)]   # noqa: E731
            for t in range(16):
                a, m_ = tbv(pr["half"], t, 0) + tbv(pr["half"], t, 32), tbv(pr["mono"], t, 0) + tbv(pr["mono"], t, 32)
                if any(a) or any(m_):
                    print(f"        track buffer {t}: half L == mono L {tbv(pr['half'], t, 0) == tbv(pr['mono'], t, 0)}, "
                          f"half R == mono_r R {tbv(pr['half'], t, 32) == tbv(pr['mono_r'], t, 32)}", flush=True)
        return {"ok": False, "checks": {"probe": False}, "numbers": {}, "runs": {}}
    runs = {"mono": run(mono(kpcm), SM.FMT_I16), "mono_r": run(mono(rpcm), SM.FMT_I16),
            "same": run(st(kpcm, kpcm), SM.FMT_I16S), "lonly": run(st(kpcm, [0] * len(kpcm)), SM.FMT_I16S),
            "half": run(st(kpcm, rpcm), SM.FMT_I16S),
            # a silent mono sample: what stock's chain itself makes of silence (in the runner the
            # bit-reduction stage 0xb8251b leaves a constant in each block's last sample, a silent
            # mono voice's too): what a stereo sample's silent side must be, bit for bit
            "mono_z": run(mono([0] * len(kpcm)), SM.FMT_I16),
            # v0.54-t1's "a loud click when the track is triggered again": the note again at block 4,
            # while it sounds (a retrigger: the voice's second pass, the slot kept)
            "mono_rt": run(mono(kpcm), SM.FMT_I16, trig=(1, 4)),
            "same_rt": run(st(kpcm, kpcm), SM.FMT_I16S, trig=(1, 4)),
            "half_rt": run(st(kpcm, rpcm), SM.FMT_I16S, trig=(1, 4)),
            # v0.76-t2 (a tester on v0.76-t1: stereo at first, then mono): a stereo note that ends
            # gives its slot back. KICK's first 64 frames as a stereo sample: it ends in a few blocks
            "short": run(st(kpcm[:64], kpcm[:64]), SM.FMT_I16S, frames=64)}
    # v0.76-t3 (NiKo on t2: stereo goes mono on voices 9-16, and another track can fall silent):
    # the note on a high voice. The runner's frame records are per voice (the ColdFire allocates
    # voices), so the ONESHOT is put on record V. t1/t2's hooks took the voice's block from a table
    # that is per voice only for voices 0 and 1: on voice 9 they wrote L into voice 5's block
    # v0.76-t4 (NiKo and Senpai on t3: voices 9-16 left only, FM voices there cut): the sum hook found
    # a stereo voice's track at VOICE_TRACK + 4 v and its fade at VOICE_FADE + 4 v; stock reads the
    # track as 16-bit entry v and the fade as byte v (measured at its loop: I2 += 2, I5 += 1 a voice).
    # The runner's voices are all on track 0, so it never showed. Here both tables hold a different
    # value for every voice, a stereo note plays on voice V (0, 5, 9, 15), and what the hook reads for V
    # (its track's R half, I3; its fade byte) must be what stock's own loop reads for voice V
    t4_tables = {}
    for k in range(8):                       # track entries: voice v -> track (v * 5 + 3) % 16
        lo, hi = (2 * k * 5 + 3) % 16, ((2 * k + 1) * 5 + 3) % 16
        t4_tables[ST.VOICE_TRACK + 4 * k] = lo | hi << 16
    for k in range(4):                       # fade bytes: voice v -> 0x40 + v
        t4_tables[ST.VOICE_FADE + 4 * k] = sum((0x40 + 4 * k + j) << (8 * j) for j in range(4))
    def sum_hook_sites():
        """slot 0's sum hook: the instruction after its track's R half is in I3, and after its fade byte"""
        root = pathlib.Path(__file__).resolve().parents[1] / "csrc/waverider/sharc"
        d = json.loads((root / "stereo.json").read_text())
        offs, load = d["instruction_offsets"], d["load_sw"]
        load = int(load, 0) if isinstance(load, str) else load
        lines = [ln for ln in (root / "stereo.asm").read_text().splitlines()
                 if ln.split("//")[0].strip() and not ln.split("//")[0].strip().startswith(".")
                 and not ln.split("//")[0].strip().endswith(":")]
        i = next(k for k, ln in enumerate(lines) if "its track's R half" in ln)
        j = next(k for k, ln in enumerate(lines) if k > i and (("the fade byte" in ln and "AND" in ln)
                                                               or "// the fade word" in ln))   # (t1..t3: the word)
        return load + offs[i + 1] // 2, load + offs[j + 1] // 2
    t4_sites = sum_hook_sites()
    t4 = {}
    for v in (0, 5, 9, 15):
        rr = run(st(kpcm, rpcm), SM.FMT_I16S, busy=v, capture=t4_sites, tables=t4_tables)
        c = rr["cap"]
        trk = (v * 5 + 3) % 16
        want_i3 = (ST.TRACK_BUF + 128 + 256 * trk) & 0xFFFFFFFF
        stock_trk = c["stock_trk"][v] if len(c["stock_trk"]) > v else None
        stock_fade = c["stock_fade"][v] if len(c["stock_fade"]) > v else None
        t4[v] = {"ok": rr["ok"], "stock_track_entry": stock_trk, "stock_fade": stock_fade,
                 "hook_i3": [hex(x) for x in c["hook_i3"][:2]], "want_i3": hex(want_i3),
                 "hook_fade": c["hook_fade"][:2],
                 "pass": rr["ok"] and stock_trk == trk and bool(c["hook_i3"]) and all(x == want_i3 for x in c["hook_i3"])
                         and stock_fade == 0x40 + v and bool(c["hook_fade"]) and all(x == 0x40 + v for x in c["hook_fade"])}
    for hv in HIGH_VOICES:
        runs[f"hi{hv}_mono"] = run(mono(kpcm), SM.FMT_I16, busy=hv)
        runs[f"hi{hv}_mono_r"] = run(mono(rpcm), SM.FMT_I16, busy=hv)
        runs[f"hi{hv}_half"] = run(st(kpcm, rpcm), SM.FMT_I16S, busy=hv)
    # v0.76-t5 (the owner's QA, 2026-12-01: NiKo's "voices 9-16 left only" since t1): the pan hook took a
    # voice's R gain 0x38 apart from 0x254f90; stock's are 0x1c apart from 0x254f74 (the runner stepped
    # that load twice too far until G13). A stereo note on EVERY voice, its PAN hard left and hard right,
    # every other voice's at centre: its stereo buffer's R side must be the mono R sample's on the same
    # voice and pan, bit for bit, and sound at hard right. t1..t4 fail it (below 8 another voice's gain,
    # from 8 a word past the sixteen)
    pv = {}
    # (owner, 2026-12-02: shipped covering frame records 0, 4, 8, 12 only. On this runner stock's chain
    # carries a note to the pan stage only for those (the per-voice set-up's plain MODIFYs, G12 narrow; with
    # G12 everywhere every record is set up but the rest still never reach their blocks: open with QA,
    # claude/HANDOFF-stereo-g13-records-qa-2.md). The unit's 9..16 are NiKo's listening test.)
    pv_voices = [int(x) for x in os.environ.get("ST_PV_VOICES", "").split(",") if x] or [0, 4, 8, 12]
    for v in pv_voices:
        for pn, pw in (("L", 0x0000), ("R", 0x7F00)):
            pans = {u: 0x4000 for u in range(16)}
            pans[v] = pw
            pv[(v, pn)] = (run(mono(rpcm), SM.FMT_I16, busy=v, pans=pans),
                           run(st(kpcm, rpcm), SM.FMT_I16S, busy=v, pans=pans))
    # every filter type (FR.FILTER_NAMES), R = L against mono: the stereo pass (v0.84-t7: the comb
    # filters through their own wrapper, wr_st_comb, no longer the fallback to mono) leaves every
    # track buffer as mono's
    for cf in range(1, len(FR.FILTER_NAMES)):
        runs[f"mono_f{cf}"] = run(mono(kpcm), SM.FMT_I16, cf)
        runs[f"same_f{cf}"] = run(st(kpcm, kpcm), SM.FMT_I16S, cf)
    # v0.84-t7: the comb filters in stereo. R = -L/2 through each comb: every track's L half the mono
    # L run's and R half the mono R run's (same comb, same moving sound), bit for bit, every block; R
    # silent: L halves exact, track 0's R half differs from mono's (R's comb is live); on voice 0 and
    # on a high voice (the comb state's stride per voice)
    comb_types = [cf for cf, nm in enumerate(FR.FILTER_NAMES) if nm.startswith("Comb")]
    comb_voices = [0, 8]                 # (the records this runner carries to the pan stage: 0, 4, 8, 12)
    for cf in comb_types:
        for cv in comb_voices:
            runs[f"cmono_f{cf}_v{cv}"] = run(mono(kpcm), SM.FMT_I16, cf, busy=cv)
            runs[f"cmonor_f{cf}_v{cv}"] = run(mono(rpcm), SM.FMT_I16, cf, busy=cv)
            runs[f"chalf_f{cf}_v{cv}"] = run(st(kpcm, rpcm), SM.FMT_I16S, cf, busy=cv)
            runs[f"clonly_f{cf}_v{cv}"] = run(st(kpcm, [0] * len(kpcm)), SM.FMT_I16S, cf, busy=cv)
    ok = all(r["ok"] for r in runs.values())
    exact = {k: smp_exact(r) for k, r in runs.items() if r["ok"]}
    m, sm, lo, hf = runs["mono"], runs["same"], runs["lonly"], runs["half"]
    pairs = [("mono", "same")] + [(f"mono_f{cf}", f"same_f{cf}") for cf in range(1, len(FR.FILTER_NAMES))]
    lh = lambda tb: [w[t * 64 + i] for w in tb for t in range(16) for i in range(32)]        # noqa: E731
    rh0 = lambda tb: [w[32 + i] for w in tb for i in range(32)]                               # noqa: E731
    n = {"exact": exact, "tb_blocks": {k: len(r.get("tb", [])) for k, r in runs.items()},
         "peak_mono": V.peak(smp_series(m, 0)) if m["ok"] else None,
         "peak_r_half": V.peak(smp_rseries(hf, 0)) if hf["ok"] else None,
         "same_tb_words_differing": sum(1 for a, b in zip(sm.get("tb", []), m.get("tb", [])) for x, y in zip(a, b) if x != y),
         "same_l_vs_mono": smp_series(sm, 0) == smp_series(m, 0) if ok else None,
         "same_r_vs_mono": smp_rseries(sm, 0) == smp_series(m, 0) if ok else None,
         "lonly_r_half_words_differing": sum(1 for a, b in zip(rh0(lo.get("tb", [])), rh0(m.get("tb", []))) if a != b),
         "odd_by_run": {k: r.get("odd") for k, r in runs.items()},
         "track0_peak_after_sum": {k: max((abs(x) for blk in r.get("buffers", [])[1:] for x in blk[0]
                                             if x == x and abs(x) < 1e6), default=0.0) for k, r in runs.items()},
         "filters_tb_words_differing": {b: sum(1 for x, y in zip(runs[b].get("tb", []), runs[a].get("tb", []))
                                               for p_, q in zip(x, y) if p_ != q) for a, b in pairs}}
    flt = lambda w: struct.unpack("<f", struct.pack("<I", w))[0]                             # noqa: E731
    sb_peak = lambda r, lo_, hi_: max((abs(flt(w[i])) for w in r.get("sbuf", []) for i in range(lo_, hi_)), default=0.0)   # noqa: E731
    canon = [ST.STEREO_BUF + 0x100 * (i // 2) + 0x80 * (i % 2) for i in range(32)]
    n["t4"] = t4
    n["stereo_buf"] = {"blocks": {k: len(r.get("sbuf", [])) for k, r in runs.items()},
                       "mono_peak_l": sb_peak(m, 0, 32), "mono_peak_r": sb_peak(m, 32, 64),
                       "lonly_peak_l": sb_peak(lo, 0, 32), "lonly_peak_r": sb_peak(lo, 32, 64),
                       "half_peak_l": sb_peak(hf, 0, 32), "half_peak_r": sb_peak(hf, 32, 64),
                       "lonly_r_vs_silent_mono_words_differing": sum(1 for x, z in zip(lo.get("sbuf", []), runs["mono_z"].get("sbuf", []))
                                                                     for p_, q in zip(x[32:64], z[32:64]) if p_ != q),
                       "same_words_differing": {b: sum(1 for x, y in zip(runs[b].get("sbuf", []), runs[a].get("sbuf", []))
                                                       for p_, q in zip(x, y) if p_ != q) for a, b in pairs}}
    def near(x, y):
        a, b = [V.bits_f32(w) for w in x], [V.bits_f32(w) for w in y]
        top = max(map(abs, a + b))
        return all(abs(p - q) <= 1e-6 * max(top, 1e-9) for p, q in zip(a, b))

    def hi_ok(hv):
        hm, hr, hh = runs[f"hi{hv}_mono"], runs[f"hi{hv}_mono_r"], runs[f"hi{hv}_half"]
        if not (hm["ok"] and hr["ok"] and hh["ok"]):
            return False
        blocks_same = all([b[v] for b in hh["vblk"]] == [b[v] for b in hm["vblk"]] for v in range(16))
        return (len(hh["vblk"]) == blocks and blocks_same
                and smp_series(hh, hv) == smp_series(hm, hv) and smp_rseries(hh, hv) == smp_series(hr, hv)
                and V.peak(smp_series(hh, hv)) > 0.05 and V.peak(smp_rseries(hh, hv)) > 0.02
                and len(hh["tb"]) == len(hm["tb"]) == len(hr["tb"]) == blocks
                and all(x[:32] == y[:32] for blk_h, blk_m in zip(hh["tb"], hm["tb"])
                        for x, y in [(blk_h[t * 64:t * 64 + 64], blk_m[t * 64:t * 64 + 64]) for t in range(16)])
                # the track buffers' R halves are g R - g L + g L (the sum hook's design): the R run's to rounding, not bit
                # for bit. (Until 2026-12-23 these voices were silent after the chain in the runner, and 0 is exact)
                and all(near(x[32:64], y[32:64]) for blk_h, blk_r in zip(hh["tb"], hr["tb"])
                        for x, y in [(blk_h[t * 64:t * 64 + 64], blk_r[t * 64:t * 64 + 64]) for t in range(16)])
                and max(abs(V.bits_f32(w)) for blk in hr["tb"] for w in blk[32:64]) > 1e-3
                and [w[hv * 64:hv * 64 + 32] for w in hh["sbuf"]] == [w[hv * 64:hv * 64 + 32] for w in hm["sbuf"]]
                and [w[hv * 64 + 32:hv * 64 + 64] for w in hh["sbuf"]] == [w[hv * 64 + 32:hv * 64 + 64] for w in hr["sbuf"]])
    def comb_ok(cf, cv):
        """voice CV's stereo buffer after the pan stage (the main bus's and the sends' source): R = -L/2
        gives its L side the mono L run's and its R side the mono R run's, bit for bit, every block; the
        track buffers' L halves exact. (The track buffers' R halves are g R - g L + g L, exact only to
        rounding: the sum hook's design, so they are not compared to the R run.) R silent: L sides and
        L halves exact, track 0's R half unlike mono's. No ODD."""
        cm, cr, ch, cl = (runs[f"{k}_f{cf}_v{cv}"] for k in ("cmono", "cmonor", "chalf", "clonly"))
        if not all(r["ok"] for r in (cm, cr, ch, cl)) or not all(len(r["tb"]) == len(r["sbuf"]) == blocks for r in (cm, cr, ch, cl)):
            return False
        side = lambda r, lo_: [w[cv * 64 + lo_ + i] for w in r["sbuf"] for i in range(32)]                  # noqa: E731
        halves = lambda tb, lo_: [w[t * 64 + lo_ + i] for w in tb for t in range(16) for i in range(32)]   # noqa: E731
        return (side(ch, 0) == side(cm, 0) and side(ch, 32) == side(cr, 32) and side(cr, 32) != side(cm, 32)
                and any(side(ch, 32)) and halves(ch["tb"], 0) == halves(cm["tb"], 0)
                and side(cl, 0) == side(cm, 0) and halves(cl["tb"], 0) == halves(cm["tb"], 0)
                and [w[32 + i] for w in cl["tb"] for i in range(32)] != [w[32 + i] for w in cm["tb"] for i in range(32)]
                and not ch["odd"] and not cl["odd"])
    n["comb"] = {f"f{cf}_v{cv}": comb_ok(cf, cv) for cf in comb_types for cv in comb_voices}
    pv_where = {}

    def pv_ok(v, pn):
        # (the frame's record v is not voice v at the pan stage -- records 0..3 sound on voices 0, 4, 8,
        # 12 -- so every voice's R side is compared, and the voice where the note sounds is found)
        mr, hh = pv[(v, pn)]
        if not (mr["ok"] and hh["ok"]) or len(hh["sbuf"]) != blocks or len(mr["sbuf"]) != blocks:
            return False
        rs = lambda r, u: [w[u * 64 + 32 + i] for w in r["sbuf"] for i in range(32)]   # noqa: E731
        ls = lambda r, u: [w[u * 64 + i] for w in r["sbuf"] for i in range(32)]        # noqa: E731
        pk = lambda xs: max((abs(flt(x)) for x in xs if flt(x) == flt(x) and abs(flt(x)) < 1e6), default=0.0)   # noqa: E731
        side = rs if pn == "R" else ls                 # (the note sounds on the side it is panned to)
        loud = [pk(side(mr, u)) for u in range(16)]
        u = max(range(16), key=lambda k: loud[k])
        pv_where[f"{v}{pn}"] = u
        return loud[u] > 0.00002 and all(rs(hh, k) == rs(mr, k) for k in range(16))
    pv_bad = sorted(f"{v}{pn}" for (v, pn) in pv if not pv_ok(v, pn))
    if os.environ.get("ST_PV_DEBUG"):
        for (v, pn), (mr, hh) in sorted(pv.items()):
            rs = lambda r: [w[v * 64 + 32 + i] for w in r["sbuf"] for i in range(32)]   # noqa: E731
            ls = lambda r: [w[v * 64 + i] for w in r["sbuf"] for i in range(32)]        # noqa: E731
            pk = lambda xs: max((abs(flt(x)) for x in xs if flt(x) == flt(x)), default=0.0)   # noqa: E731
            snd = sorted({u for blk in mr.get("sbuf", []) for u in range(16) if any(blk[u * 64:u * 64 + 64])})
            if not mr["ok"]:
                print(f"      pv {v}{pn}: mono_r not ok: " + str({k_: str(x_)[:200] for k_, x_ in mr.items() if k_ in ("halt", "why", "stopped", "error", "blocks_done", "reason")}), flush=True)
            print(f"      pv {v}{pn}: ok {mr['ok']}/{hh['ok']} R equal {rs(hh) == rs(mr)} "
                  f"mono_r R {pk(rs(mr)):.6f} L {pk(ls(mr)):.6f}; half R {pk(rs(hh)):.6f} L {pk(ls(hh)):.6f}; "
                  f"buffers sounding (mono_r) {snd}", flush=True)
            for nm_, rr_ in (("mono_r", mr), ("half", hh)):
                print(f"        {nm_} R peak per buffer: " + " ".join(f"{u}:{pk([w[u * 64 + 32 + i] for w in rr_['sbuf'] for i in range(32)]):.4f}" for u in range(16)), flush=True)
                print(f"        {nm_} L peak per buffer: " + " ".join(f"{u}:{pk([w[u * 64 + i] for w in rr_['sbuf'] for i in range(32)]):.4f}" for u in range(16)), flush=True)
                g_ = rr_.get("gains") or []
                if g_:
                    print(f"        {nm_} block 2 gains L: {[round(flt(x), 4) for x in g_[min(2, len(g_) - 1)][0]]}", flush=True)
                    print(f"        {nm_} block 2 gains R: {[round(flt(x), 4) for x in g_[min(2, len(g_) - 1)][1]]}", flush=True)
                    for b_ in range(min(6, len(g_))):
                        print(f"        {nm_} block {b_} ramp (0x254bf4) v0..5: {[round(flt(x), 4) for x in g_[b_][2][:6]]}", flush=True)
                vb_ = rr_.get("vblk") or []
                if vb_:
                    print(f"        {nm_} block 2 voice blocks' peaks (into the pan stage): {[round(max((abs(flt(x)) for x in vb_[min(2, len(vb_) - 1)][u] if flt(x) == flt(x)), default=0), 4) for u in range(16)]}", flush=True)
                if rr_.get("vbt"):
                    seen_ = {}
                    for pc_, pkv in rr_["vbt"]:
                        seen_.setdefault(pc_, []).append(round(pkv, 4))
                    for pc_, vals_ in seen_.items():
                        print(f"        {nm_} block peak at sw {pc_:#x}: {vals_[:24]}", flush=True)
                for k_, row_ in enumerate((rr_.get("vba") or [])[:6]):
                    print(f"        {nm_} hit {k_}: every voice block's peak: {[round(x_, 3) for x_ in row_]}", flush=True)
                print(f"        {nm_} voices in the sampler: {sorted({x for blk in rr_.get('smp', []) for x in blk})}, vtrack {rr_.get('vtrack', [None])[:1]}", flush=True)
    n["pan_voices_failing"] = pv_bad
    n["pan_voice_of_record"] = pv_where
    checks = {
        "v0.76-t5: a stereo note on frame records 0, 4, 8 and 12 (the voices this runner carries to the pan "
        "stage), its PAN hard left and hard right, every other voice at centre: every voice's stereo buffer R "
        "side is the mono R sample's on that voice and pan, bit for bit, and the note sounds on the side it is "
        "panned to (t1..t4 took the R gain 0x38 apart from 0x254f90: another voice's, or past the sixteen "
        "from voice 8; negative control: branch negctl/t4-pan fails it)":
            not pv_bad,
        "v0.76-t4: the sum hook reads a stereo voice's track and fade where stock's own loop reads them "
        "(voices 0, 5, 9, 15, every voice a different track and fade): its R into that voice's own track":
            all(x["pass"] for x in t4.values()),
        "v0.76-t3: a stereo note on a high voice (" + ", ".join(map(str, HIGH_VOICES)) + "): its L and R each the "
        "mono sample of that channel, bit for bit, in the sampler and in every track buffer (L halves the "
        "mono run's, R halves the R run's), and every voice's block after the pan stage the mono run's "
        "(t2 wrote voice 9's L into voice 5's block)":
            ok and all(hi_ok(hv) for hv in HIGH_VOICES),
        # 2026-11-25, v0.54-t1's field reports (a silent track, clicks, then no sound at all): the pan
        # stage sent the post-amp ramps, not the sample, to the stereo buffers. What a note is heard
        # through is now held: each voice's stereo buffer after the pan stage
        "stereo: R = L leaves every voice's stereo buffer after the pan stage (the sends' and the main "
        "bus's source) bit for bit the mono run's, every block, every filter type; voice 0's sounds on "
        "both sides (> 0.00005)":
            ok and n["stereo_buf"]["mono_peak_l"] > 0.00005 and n["stereo_buf"]["mono_peak_r"] > 0.00005
            and all(len(runs[b]["sbuf"]) == len(runs[a]["sbuf"]) == blocks and runs[b]["sbuf"] == runs[a]["sbuf"]
                    for a, b in pairs),
        "stereo: R silent: voice 0's stereo buffer has the mono run's L side, and its R side is a silent mono "
        "sample's, bit for bit (nothing of L in R); every other voice's is the mono run's":
            ok and len(lo["sbuf"]) == blocks == len(runs["mono_z"]["sbuf"])
            and all(x[:32] == y[:32] and x[64:] == y[64:] and x[32:64] == z[32:64]
                    for x, y, z in zip(lo["sbuf"], m["sbuf"], runs["mono_z"]["sbuf"])),
        "stereo: R = -L/2: voice 0's R side sounds (> 0.00002) and is not its L side, which is the mono run's":
            ok and n["stereo_buf"]["half_peak_r"] > 0.00002
            and all(x[:32] == y[:32] for x, y in zip(hf["sbuf"], m["sbuf"]))
            and any(x[32:64] != x[:32] for x in hf["sbuf"]),
        "stereo: a retrigger while the note sounds (block 4): R = L leaves every voice's stereo buffer and every "
        "track buffer bit for bit the mono run's, every block; R = -L/2 keeps the L side the mono run's":
            ok and len(runs["same_rt"]["sbuf"]) == blocks and runs["same_rt"]["sbuf"] == runs["mono_rt"]["sbuf"]
            and runs["same_rt"]["tb"] == runs["mono_rt"]["tb"] and runs["mono_rt"]["sbuf"] != m["sbuf"]
            and all(x[:32] == y[:32] for x, y in zip(runs["half_rt"]["sbuf"], runs["mono_rt"]["sbuf"])),
        "stereo: the stereo buffers' table is stock's after every block of every run":
            ok and all(pt == canon for r in runs.values() for pt in r["ptrs"]) and all(len(r["ptrs"]) == blocks for r in runs.values()),
        "stereo: every run returns every block, every sample track bit-exact to the model (R's block included)":
            ok and all(v[0] > 0 and v[1] == 0 and v[2] == 0 for v in exact.values()),
        "stereo: R = L renders L and R each bit for bit the mono sample, which sounds (peak > 0.05)":
            ok and n["peak_mono"] > 0.05 and n["same_l_vs_mono"] and n["same_r_vs_mono"]
            and len(smp_rseries(sm, 0)) == len(smp_series(m, 0)),
        "stereo: R = L leaves every track buffer after the sum (16 tracks, L and R halves) and the "
        "main mix bit for bit the mono run's, every block, with the parameters moving":
            ok and len(sm["tb"]) == len(m["tb"]) == blocks and n["same_tb_words_differing"] == 0
            and sm["buffer_bits"] == m["buffer_bits"],
        "stereo: R = L, every filter type (the comb filters through their own wrapper), random sounds moving: "
        "every track buffer after the sum and the main mix bit for bit mono's (track 0 sounding, > 0.0005), every block; "
        "no unrecognised change of L's block (ODD) on any filter type":
            ok and all(n["track0_peak_after_sum"][a] > 0.0005 for a, _b in pairs)
            and all(len(runs[b]["tb"]) == blocks and runs[b]["tb"] == runs[a]["tb"]
                       and runs[b]["buffer_bits"] == runs[a]["buffer_bits"] for a, b in pairs)
            and all(not runs[b]["odd"] for a, b in pairs),
        "stereo (v0.84-t7): each comb filter in stereo, on voices 0 and 8 (the comb state's stride): R = -L/2 "
        "gives the voice's stereo buffer (after the pan stage) its L side the mono L run's and its R side the mono R "
        "run's, bit for bit, every block, and every track's L half exact; R silent leaves the L side and L halves "
        "exact and track 0's R half unlike mono's (R's comb is live); no ODD":
            ok and bool(comb_types) and all(comb_ok(cf, cv) for cf in comb_types for cv in comb_voices),
        "stereo: R silent leaves every track's L half the mono run's; track 0's R half differs (R's path is live)":
            ok and lh(lo["tb"]) == lh(m["tb"]) and n["lonly_r_half_words_differing"] > 0,
        "stereo (v0.76-t2): a stereo note holds a slot while it plays and gives it back when its sample "
        "ends (64 frames: in use, then free, the slot table cleared, before the run's last block)":
            ok and any(a == 1 and l0 != 0 for a, l0 in runs["short"]["anys"])
            and runs["short"]["anys"][-1] == (0, 0),
        "stereo: R = -L/2 renders R's slot block bit for bit the mono -L/2 sample (sounds, > 0.02)":
            ok and n["peak_r_half"] > 0.02 and smp_rseries(hf, 0) == smp_series(runs["mono_r"], 0)
            and smp_series(hf, 0) == smp_series(m, 0),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": n, "runs": runs}


def step_slicestatic(init, sound, machines, blocks) -> dict:
    """dreamsaremaps (v0.42): a SLICE track playing; SAMP scrolled onto an EMPTY slot at the
    moment a trig plays -> a blast of static. Track 0 SLICE on SAMP 4 (BEAT, loaded), a note on
    block 1; at block K another note, with SAMP an empty slot (90) from block K - 1, K or K + 1.
    Also the same on ONESHOT. Every block's output must stay finite and no louder than the
    sample itself; the blocks after the empty slot's note silent."""
    SLC, ONE = SM.TYPE_OF["SLICE"], SM.TYPE_OF["ONESHOT"]
    K = 5

    def frames(t0, at, slot=90, extra=None):
        def fb(b):
            w = smp_words({SM.SAMP_REC: slot if b >= at else 4, SM.SLICE_REC: 6, **(extra or {})})
            return base_frame(sound, machines, t0=t0, overrides=w, trigger=b in (1, K)).to_bytes()
        return fb
    runs = {}
    for t0, nm in ((SLC, "slice"), (ONE, "one")):
        for at in (K - 1, K, K + 1):
            runs[f"{nm}_at{at - K:+d}"] = run_blocks(init, frames(t0, at), blocks)
        runs[f"{nm}_ref"] = run_blocks(init, frames(t0, 10 ** 6), blocks)   # never empty
    peaks = {k: [round(max((abs(x) for x in blk[0]["out"]), default=0.0), 3) if 0 in blk else None
                 for blk in r["smp"]] for k, r in runs.items() if r["ok"]}
    ref = {nm: max(peaks[f"{nm}_ref"][:K]) for nm in ("slice", "one")}
    checks = {
        "every run ran": all(r["ok"] for r in runs.values()),
        "nothing non-finite anywhere": all(math.isfinite(x) for r in runs.values() for blk in r["smp"]
                                           for v in blk.values() for x in v["out"]),
        "with SAMP on an empty slot a block before or at the note: the old note fades over the note's "
        "block, no louder than the sample itself, then silence; a block after it: the note keeps the "
        "sample it latched (as the reference run)":
            all(max(peaks[k][K - 1:K + 1]) <= ref[nm] * 1.001 and max(peaks[k][K + 1:]) == 0.0
                for nm in ("slice", "one") for k in (f"{nm}_at-1", f"{nm}_at+0"))
            and all(peaks[f"{nm}_at+1"] == peaks[f"{nm}_ref"] for nm in ("slice", "one")),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": {"peaks": peaks, "ref": ref}, "runs": runs}


def step_smp(init, sound, machines, blocks) -> dict:
    def rb(*args, **kw):                # a run without its final DSP memory: 12 runs, held at once
        r = run_blocks(*args, **kw)
        r.pop("state", None)
        return r

    ONE, GRID, WERP = SM.TYPE_OF["ONESHOT"], SM.TYPE_OF["GRID"], SM.TYPE_OF["WERP"]

    def frames(t0, words, others=None, other_words=None, trig=(1,), note=0x3C00):
        def fb(b):
            f = base_frame(sound, machines, t0=t0, overrides=words, note=note, trigger=b in trig,
                           others=others, trigger_others=True)
            for t, ws in (other_words or {}).items():
                for slot, w in ws.items():
                    f.param(t, slot, w)
            return f.to_bytes()
        return fb

    runs = {}
    t0 = time.perf_counter()
    runs["kick"] = rb(init, frames(ONE, smp_words()), blocks)
    runs["kick_up"] = rb(init, frames(ONE, smp_words({SM.TUNE_REC: 72})), blocks)
    # v0.51 (impbox: TUNE played whole semitones, -0.01 a semitone down, 0.5 as 0): TUNE's word with
    # a fraction, +0.50 (0x4080) and -0.01 (0x3ffd): the rate is 2^(word's semitones / 12)
    tslot = SM.RECORDS[SM.TUNE_REC][0]
    runs["kick_half"] = rb(init, frames(ONE, {**smp_words(), tslot: 0x4080}), blocks)
    runs["kick_hair"] = rb(init, frames(ONE, {**smp_words(), tslot: 0x3FFD}), blocks)
    # four sample voices, PERC and a machine with no renderer side by side: track 0 the
    # snare reversed, 1 GRID slicing BEAT, 2 PERC TRX-SD, 3 WERP (silent), 4 the hat
    # looping forward, 5 FM Tone
    sd = PM.NAMES.index("TRX-SD")
    runs["mixed"] = rb(init, frames(
        ONE, smp_words({SM.SAMP_REC: 2, SM.PLAY_REC: 0}),
        others={1: GRID, 2: 5, 3: WERP, 4: ONE, 5: 0},      # (3: WERP, on its defaults)
        other_words={1: smp_words({SM.SAMP_REC: 4, SM.GRID_REC: 48, SM.SLICE_REC: 40}),
                     2: perc_words(sd), 3: smp_words(),
                     4: smp_words({SM.SAMP_REC: 3, SM.PLAY_REC: 80, SM.LOOP_REC: 20})}), blocks)
    # v0.15, the time machines at 140 BPM: track 0 WERP on BEAT (1/8 bar, 64 segments,
    # FWD LOOP segments), 1 STRETCH on KICK (1/8 bar), 2 REPITCH on SNARE (1/4 bar)
    STR, REP = SM.TYPE_OF["STRETCH"], SM.TYPE_OF["REPITCH"]

    def timed(b):
        f = base_frame(sound, machines, t0=WERP, trigger=b == 1, others={1: STR, 2: REP},
                       trigger_others=True,
                       overrides=smp_words({SM.SAMP_REC: 4, SM.BARS_REC: 0, SM.SEG_REC: 20,
                                            SM.MODE_REC: 80}))
        for t, ws in ((1, smp_words({SM.SAMP_REC: 1, SM.BARS_REC: 0})),
                      (2, smp_words({SM.SAMP_REC: 2, SM.BARS_REC: 13}))):
            for slot, w in ws.items():
                f.param(t, slot, w)
        f.put(SP.TEMPO_OFFSET, 140 * 120)
        return f.to_bytes()
    runs["timed"] = rb(init, timed, blocks)
    # v0.14: CFAD, a short forward loop on the hat, with and without the crossfade
    loopw = {SM.SAMP_REC: 3, SM.PLAY_REC: 80, SM.LOOP_REC: 5, SM.LEN_REC: 10}
    runs["cfad"] = rb(init, frames(ONE, smp_words(loopw | {SM.CFAD_REC: 100})), blocks)
    runs["nocfad"] = rb(init, frames(ONE, smp_words(loopw)), blocks)
    runs["off"] = rb(init, frames(ONE, smp_words({SM.SAMP_REC: 0})), blocks)
    runs["empty_slot"] = rb(init, frames(ONE, smp_words({SM.SAMP_REC: 90})), blocks)
    runs["silent"] = rb(init, frames(ONE, smp_words(), trig=()), blocks)

    # v0.33: an entry that does not lie in the pool (half-written, stale, garbage) plays as
    # an empty slot: the hat's (SAMP 3) entry overwritten each block at PERC's entry, before
    # the sample machines (and their model) read it
    def bad_entry(base, frames_, fmt):
        def poke(r):
            ent = dsp.SMP_POOL_DDR + 8 + 16 * 2
            for k, w in enumerate((base, frames_, 48000, fmt)):
                m2.poke(r.state, ent + 4 * k, w & 0xFFFFFFFF)
        return {dsp.PERC_SW: poke}              # (before the machines' model reads it at SMP_SW)
    hat = smp_words({SM.SAMP_REC: 3})
    for name, args in (("bad_below", (0x80000000, 48000, 1)), ("bad_above", (dsp.SMP_POOL_DDR + SM.POOL_BYTES, 4800, 1)),
                       ("bad_long", (dsp.SMP_POOL_DDR + 0x1000, 0x7FFFFFFF, 1)),
                       ("bad_end", (dsp.SMP_POOL_DDR + SM.POOL_BYTES - 0x100, 4800, 1)),
                       ("bad_fmt", (dsp.SMP_POOL_DDR + 0x1000, 4800, 7)), ("bad_zero", (dsp.SMP_POOL_DDR + 0x1000, 0, 1))):
        runs[name] = rb(init, frames(ONE, hat), blocks, extra_hooks=bad_entry(*args))
    # (and on a SLICE track, with the bad entry claiming slices: none is read; the review's case)
    runs["bad_slices"] = rb(init, frames(SM.TYPE_OF["SLICE"], smp_words({SM.SAMP_REC: 3, SM.SLICE_REC: 6})), blocks,
                            extra_hooks=bad_entry(0x80000000, 48000, 1 | 8 << 8))
    # stereo stage 2b (docs/stereo-assessment.md): KICK as a stereo sample (format 2, int16 L R:
    # L the kick, R -L/2), and each channel alone as an int16 mono sample, each poked into the
    # pool past the test sounds and given slot 0's entry: the DSP renders L into the voice's
    # block and R into its stereo slot's R block, each bit for bit the mono sample of that
    # channel (and bit-exact to the model, above, R block included)
    kpcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[0]]
    rpcm = [-(l // 2) for l in kpcm]
    st_at, l_at, r_at = dsp.SMP_POOL_DDR + 0x100000, dsp.SMP_POOL_DDR + 0x180000, dsp.SMP_POOL_DDR + 0x1C0000
    st_words = [(l & 0xFFFF) | (r & 0xFFFF) << 16 for l, r in zip(kpcm, rpcm)]

    def mono_words(pcm):
        pcm = pcm + [0] * (len(pcm) & 1)
        return [(pcm[k] & 0xFFFF) | (pcm[k + 1] & 0xFFFF) << 16 for k in range(0, len(pcm), 2)]
    rate_w = struct.unpack("<I", struct.pack("<f", SL.test_rates()[0]))[0]

    def as_slot0(at, words, frames_n, fmt):
        done = []

        def poke(r):
            if not done:
                for k, w in enumerate(words):
                    m2.poke(r.state, at + 4 * k, w)
                done.append(1)
            for k, w in enumerate((at, frames_n, rate_w, fmt)):
                m2.poke(r.state, dsp.SMP_POOL_DDR + 8 + 4 * k, w)
        return {dsp.PERC_SW: poke}
    runs["stereo"] = rb(init, frames(ONE, smp_words({SM.TUNE_REC: 67})), blocks,
                        extra_hooks=as_slot0(st_at, st_words, len(kpcm), SM.FMT_I16S))
    runs["stereo_l"] = rb(init, frames(ONE, smp_words({SM.TUNE_REC: 67})), blocks,
                          extra_hooks=as_slot0(l_at, mono_words(kpcm), len(kpcm), SM.FMT_I16))
    runs["stereo_r"] = rb(init, frames(ONE, smp_words({SM.TUNE_REC: 67})), blocks,
                          extra_hooks=as_slot0(r_at, mono_words(rpcm), len(rpcm), SM.FMT_I16))
    runs["retrig"] = rb(init, frames(ONE, smp_words(), trig=(1, RETRIG)), blocks)
    runs["tops"] = rb(init, frames(GRID, smp_words({r: 127 for r in SM.RECORDS})), blocks)
    # v0.19, SLICE on BEAT's own sixteen slices: slice 3 and the next; NOTE, C1 + 5 (the sixth)
    SLC = SM.TYPE_OF["SLICE"]
    runs["slice"] = rb(init, frames(SLC, smp_words({SM.SAMP_REC: 4, SM.SLICE_REC: 6, SM.SLEN_REC: 2})), blocks)
    runs["slice_note"] = rb(init, frames(SLC, smp_words({SM.SAMP_REC: 4, SM.SLICE_REC: 0}),
                                         note=(24 + 5) << 8), blocks)
    runs["bottoms"] = rb(init, frames(ONE, smp_words({r: 0 for r in SM.RECORDS} | {SM.SAMP_REC: 1,
                                                                                       SM.LEV_REC: 100})), blocks)
    print(f"    sample machines: {round(time.perf_counter() - t0)} s", flush=True)
    ok_runs = all(r["ok"] for r in runs.values())
    exact = {k: smp_exact(r) for k, r in runs.items() if r["ok"]}
    mx = runs["mixed"]
    kick = smp_series(runs["kick"], 0)
    up = smp_series(runs["kick_up"], 0)
    # v0.18: the kick as the DSP played it against the DT2's own reader (the bit-exact model
    # of its code, outside the repository: ../dt2s117/research/tools/models_reader.py), times
    # LEV's make-up gain; 0.25 frames a 96 kHz sample
    kick_err = 1.0
    dt2_models = ROOT.parent / "dt2s117" / "research" / "tools"
    if (dt2_models / "models_reader.py").is_file():
        sys.path.insert(0, str(dt2_models))
        import models_reader as MR
        pcm = [max(-32768, min(32767, round(x * 32768))) for x in SL.test_samples()[0]]
        mv = MR.Voice(pcm, 0, 0, len(pcm) << 31, 1 << 29, 0)
        g = struct.unpack("<f", SP.tables_bytes()[-4:])[0]
        exp = []
        for _ in range(len(kick) // BLOCK - 1):
            exp += [g * float(x) for x in MR.read_block(mv, MR.load_polyphase())]
        kick_err = max((abs(a - b) for a, b in zip(kick[BLOCK:], exp)), default=1.0)
    werp_buf = [x for blk in mx["buffers"][1:] for x in blk[3]] if mx["ok"] else []
    rev = smp_series(mx, 0) if mx["ok"] else []
    rev_grows = len(rev) >= 4 * BLOCK and V.rms(rev[-2 * BLOCK:]) > V.rms(rev[BLOCK:3 * BLOCK])
    off = smp_series(runs["off"], 0)
    empty = smp_series(runs["empty_slot"], 0)
    silent = smp_series(runs["silent"], 0)
    rt, one = smp_series(runs["retrig"], 0), kick
    n = {"smp_exact_voice_blocks_out_state_mismatches": exact,
         "peaks_mixed": {t: V.peak(smp_series(mx, t)) for t in (0, 1, 4)} if mx["ok"] else None,
         "kick_vs_sample_max_err": kick_err,
         "zero_crossings_kick_kick_up": (zero_crossings(kick), zero_crossings(up)),
         "smp_entries_kick": runs["kick"].get("smp_entries"),
         "perc_in_mixed": perc_exact(mx) if mx["ok"] else None,
         "werp_peak": V.peak(werp_buf) if werp_buf else None,
         "timed_peaks": [V.peak(smp_series(runs["timed"], t)) for t in (0, 1, 2)] if runs["timed"]["ok"] else None,
         "model_steps_per_block": {k: max((v["model_steps"] for blk in r["smp"] for v in blk.values()), default=0)
                                   for k, r in runs.items() if r["ok"]},
         "instructions_per_block_mixed": round(mx.get("instructions", 0) / max(blocks, 1)),
         "halts": {k: r.get("halt") for k, r in runs.items() if not r["ok"]}}
    def rate_of(run, ref):
        """the rate a render plays its sample at, against the same sample at rate 1 (ref): the r
        whose resampling of ref best matches it, 0.9..1.1 in steps of 1/20000"""
        a, b = smp_series(run, 0), smp_series(ref, 0)
        sa = next((i for i, v in enumerate(a) if v != 0.0), None)     # each from its note's start
        sb = next((i for i, v in enumerate(b) if v != 0.0), None)
        if sa is None or sb is None:
            return None
        n = min(len(a) - sa, len(b) - sb) * 9 // 10
        if n < 128:                             # (8 blocks: about 200 samples from the note)
            return None
        best = (None, float("inf"))
        for k in range(-2000, 2001):
            r = 1.0 + k / 20000.0
            e = 0.0
            for i in range(4, n, 3):
                x = sb + i * r
                m = int(x)
                if m + 1 >= len(b):
                    e = float("inf")
                    break
                d = a[sa + i] - (b[m] + (b[m + 1] - b[m]) * (x - m))
                e += d * d
            if e < best[1]:
                best = (r, e)
        return best[0]
    fine_rates = [(rate_of(runs["kick_half"], runs["kick"]), 2 ** (0.5 / 12)),
                  (rate_of(runs["kick_hair"], runs["kick"]), 2 ** (-3 / 256 / 12))] \
        if runs["kick"]["ok"] and runs["kick_half"]["ok"] and runs["kick_hair"]["ok"] else [(None, 1.0)]
    n["fine_rates"] = [[r, w] for r, w in fine_rates]
    checks = {
        "every run returns every block": ok_runs,
        "the sample machines are entered from PERC's tail, once a block": runs["kick"].get("smp_entries") == blocks,
        "every rendered sample track's buffer and state, every block of every run, are bit-exact to "
        "dnfw.sampler.program run on the DSP's memory at its entry":
            ok_runs and all(v[0] > 0 and v[1] == 0 and v[2] == 0 for v in exact.values()),
        "v0.18: ONESHOT plays KICK from the pool as the DT2's reader does (max error < 2^-13)": kick_err < 2.0 ** -13,
        "TUNE +12 is higher (more zero crossings)": zero_crossings(up) > zero_crossings(kick) > 0,
        "v0.51: TUNE's fraction reaches the rate: +0.50 plays at 2^(0.5/12), -0.01 at 2^(-3/256/12) "
        "(each within 0.1 %; v0.50 played 1 and 2^(-1/12))":
            all(r is not None and abs(r - w) < 0.001 * w for r, w in fine_rates),
        "in the mixed run, GRID's slice and the looping hat sound (peak > 0.05); the reversed "
        "snare, which starts at its quiet end, sounds (> 0.01) and grows":
            bool(n["peaks_mixed"]) and n["peaks_mixed"][1] > 0.05 and n["peaks_mixed"][4] > 0.05
            and n["peaks_mixed"][0] > 0.01 and rev_grows,
        "PERC beside them is bit-exact to its model and sounds":
            mx["ok"] and perc_exact(mx)[0] > 0 and perc_exact(mx)[1:] == (0, 0)
            and V.peak(perc_series(mx, 2)) > 0.05,
        "v0.15: WERP, STRETCH and REPITCH at 140 BPM sound (peak > 0.05), bit-exact (above)":
            runs["timed"]["ok"] and all(V.peak(smp_series(runs["timed"], t)) > 0.05 for t in (0, 1, 2)),
        "v0.18: CFAD is gone (the DT2's ONESHOT has no such control): its record changes nothing; the loop sounds":
            runs["cfad"]["ok"] and runs["nocfad"]["ok"]
            and V.peak(smp_series(runs["cfad"], 0)) > 0.01
            and smp_series(runs["cfad"], 0) == smp_series(runs["nocfad"], 0),
        "v0.19: SLICE plays BEAT's own slices, by SLCE and by the note (peak > 0.05; bit-exact above)":
            all(runs[k]["ok"] and V.peak(smp_series(runs[k], 0)) > 0.05 for k in ("slice", "slice_note")),
        "v0.33: an entry outside the pool (below, above, too long, past its end, an unknown format, no "
        "frames) plays as an empty slot: silent, finite, bit-exact (above)":
            all(runs[k]["ok"] and all(x == 0.0 for x in smp_series(runs[k], 0))
                for k in ("bad_below", "bad_above", "bad_long", "bad_end", "bad_fmt", "bad_zero", "bad_slices")),
        **({
            "stereo: a format-2 sample renders L in the voice's block and R in its slot's R block, each bit for bit the int16 mono sample of that channel, and both sound":
                runs["stereo"]["ok"] and runs["stereo_l"]["ok"] and runs["stereo_r"]["ok"]
                and V.peak(smp_series(runs["stereo"], 0)) > 0.05 and V.peak(smp_rseries(runs["stereo"], 0)) > 0.02
                and smp_series(runs["stereo"], 0) == smp_series(runs["stereo_l"], 0)
                and smp_rseries(runs["stereo"], 0) == smp_series(runs["stereo_r"], 0)
                and smp_series(runs["stereo"], 0) != smp_series(runs["stereo_r"], 0),
        } if SM.STEREO else {
            # 2027-01-01, a build without stereo: what a stereo build left in the pool
            "no stereo in this build: a format-2 sample is silence, bit for bit; each of its channels as a mono sample sounds":
                runs["stereo"]["ok"] and runs["stereo_l"]["ok"] and runs["stereo_r"]["ok"]
                and bool(smp_series(runs["stereo"], 0)) and all(x == 0.0 for x in smp_series(runs["stereo"], 0))
                and V.peak(smp_series(runs["stereo_l"], 0)) > 0.05 and V.peak(smp_series(runs["stereo_r"], 0)) > 0.02}),
        "SAMP 0 (OFF), an empty slot and no trigger are silent":
            all(s and all(x == 0.0 for x in s) for s in (off, empty, silent)),
        "a second note restarts the sample": bool(rt) and rt[:BLOCK * RETRIG] == one[:BLOCK * RETRIG]
            and rt[BLOCK * RETRIG:] != one[BLOCK * RETRIG:],
        "nothing non-finite or above 4.0 in any sample buffer":
            ok_runs and all(math.isfinite(x) and abs(x) <= 4.0 for r in runs.values() for blk in r["smp"]
                            for v in blk.values() for x in v["out"]),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": n, "runs": runs}


# -- step 3c: the sample link and the stock voices (v0.20, docs/sampler.md) ---------------------

def step_link(snap, m2mach, m5, stock, sound, machines, blocks) -> dict:
    """v0.20: the sample link's traffic leaves the stock voices alone. v0.14..v0.19 put
    packets in the frame's words 2650..2681, the DSP's per-track routing: WaveTone and FM
    buzzed after a sample track was used (the owner's report on v0.19). Now everything,
    commands too, comes over the TDM link (slots 8..15). Two runs on our image, track 0 a
    ONESHOT and WaveTone, FM Tone, FM Drum, Swarmer on tracks 1..4, all triggered: one with
    a packet every block (pool words, then MONITOR, VERIFY, ARM, STOP commands, each sent
    as the ColdFire sends them, several blocks running), one with stock's zeros in those
    slots; and the same tracks on the stock image. Tracks 1..15 must be bit-identical in
    all three; the frame's routing words are stock's in every frame (the runner's frame
    builder writes them as stock's does: nothing of ours touches them)."""
    import random
    rnd = random.Random(20)
    n = max(blocks, 16)
    ONE = SM.TYPE_OF["ONESHOT"]
    others = {1: 1, 2: 0, 3: 2, 4: 3}
    base_w = (SM.DATA_OFFSET + 0x30000) // 4
    cmds = {4: (1, SM.CMD_MONITOR, 0, 0, 1000, 0), 8: (2, SM.CMD_VERIFY, base_w, 124 * 3, 0, 0),
            11: (3, SM.CMD_ARM, 1, 0, 32000, (2 << 24) | 2000), 14: (4, SM.CMD_STOP, 1, 0, 0, 0)}

    def traffic(r, b):
        pg = (m2.word(r.state, SM.TDM_PAGE) or 0) & 1
        rx = SM.TDM_RX + (pg << 11) + 32
        live = [c for k, c in cmds.items() if k <= b < k + 3]
        if live:
            u = SL.rx_units(SM.CMD_OFFSET // 4, list(live[0]), b)
        else:
            u = SL.rx_units(base_w + 124 * (b % 3), [rnd.randrange(1 << 32) for _ in range(124)], b)
        for o, w in SL.rx_page(u, high=b % 2 == 0).items():
            m2.poke(r.state, rx + o, w)

    def frames(t0):
        return lambda b: base_frame(sound, machines, t0=t0, others=others, trigger=(b == 1),
                                    trigger_others=True,
                                    overrides=smp_words({SM.SAMP_REC: 1}) if t0 == ONE else None).to_bytes()
    state = {"b": 0}

    def at_dispatch(r):
        traffic(r, state["b"])
        state["b"] += 1
    runs = {"traffic": run_blocks(init_on(snap, m2mach, m5), frames(ONE), n,
                                  extra_hooks={m3.DISPATCH: at_dispatch}),
            "quiet": run_blocks(init_on(snap, m2mach, m5), frames(ONE), n),
            "stock": run_blocks(init_on(snap, m2mach, stock), frames(4), n)}
    ok_runs = all(r["ok"] for r in runs.values())

    def tail(r):
        return [blk[1:] for blk in r["buffer_bits"]]
    sounding = [t for t in (1, 2, 3, 4) if ok_runs and any(any(blk[t]) for blk in runs["stock"]["buffer_bits"])]
    stat = []
    if ok_runs:
        st = runs["traffic"]["state"].state
        for k in range(8):
            w = m2.word(st, SM.REPLY_PAGES[0] + SM.REPLY_TAIL + 4 * k) or 0
            stat += [w & 0xFFFF, w >> 16]
    for r in runs.values():
        r.pop("state", None)
    checks = {
        "the three runs return every block": ok_runs,
        "WaveTone, FM Tone, FM Drum and Swarmer sound in the stock run (tracks 1..4)":
            sorted(sounding) == [1, 2, 3, 4],
        f"with a link packet every block ({n} blocks: pool words and four commands), tracks "
        "1..15 bit-identical to the run without, and to the stock image's":
            ok_runs and tail(runs["traffic"]) == tail(runs["quiet"]) == tail(runs["stock"]),
        "the commands arrived by the TDM link: the status echoes the last (STOP, sequence 4)":
            ok_runs and stat[1] == 4 and stat[15] == (SM.LINK_SEED + sum(stat[:15])) & 0xFFFF,
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"status": stat, "sounding": sounding,
                        "halts": {k: r.get("halt") for k, r in runs.items() if not r["ok"]}}}


# -- step 3d: the recorder (docs/sampler.md) ------------------------------------------------------

def step_rec(init, sound, machines, blocks) -> dict:
    """The recorder (v0.15), driven as the ColdFire drives it: commands written into the
    pool's command block (dnfw.sampler.machines.CMD_OFFSET). Run 1: RECORD NOW from IN
    (the engine's input block, poked in at the dispatch, as the per-block driver would
    have converted it) into SAMP 124, STOP, then SAMP 124 plays it back. Run 2: RECORD NOW
    from TRK6, MONO L, into SAMP 125: track 6's panned block (poked into its slot of the
    buffer 0x1c244d fills, its routing half set to 5). Both: the recorded int16 frames
    are the model's, the status in both reply pages checks out, every sample track is
    bit-exact."""
    import math as _m
    n = max(blocks, 12)
    sig = [0.6 * _m.sin(2 * _m.pi * 330 * k / 48000) for k in range(32 * n)]
    ONE = SM.TYPE_OF["ONESHOT"]
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def command(r, seq, cmd, src=0, chan=0, dest=0, frames=SM.REC_FRAMES, place=0, thres=0):
        # v0.22: DEST the slot, PLACE where in the recordings' area (512-byte units)
        for k, w in enumerate((seq, cmd, src, chan | place << 8, thres, (SM.REC_FIRST + dest) << 24 | frames)):
            m2.poke(r.state, cmd_at + 4 * k, w)

    def status(st):
        out = []
        for page in SM.REPLY_PAGES:
            h = []
            for k in range(8):
                w = m2.word(st, page + SM.REPLY_TAIL + 4 * k) or 0
                h += [w & 0xFFFF, w >> 16]
            out.append(h)
        return out

    def ok_status(h):
        return h[15] == (SM.LINK_SEED + sum(h[:15])) & 0xFFFF and h[0] & 0xFF00 == SM.STATUS_MAGIC

    def recorded(st, slot):
        ent = dsp.SMP_POOL_DDR + 8 + 16 * (SM.REC_FIRST + slot)
        words = [m2.word(st, ent + 4 * k) or 0 for k in range(4)]
        got = []
        for k in range(words[1] // 2):
            w = m2.word(st, words[0] + 4 * k) or 0
            for h in (w & 0xFFFF, w >> 16):
                got.append((h - 65536 if h >= 32768 else h) / 32768.0)
        return words, got

    play = 4

    # run 1: IN
    def frames_1(b):
        w = smp_words({SM.SAMP_REC: 1}) if b < n else smp_words({SM.SAMP_REC: SM.REC_FIRST + 1})
        return base_frame(sound, machines, t0=ONE, trigger=(b == n), overrides=w).to_bytes()
    state = {"b": 0}

    def at_dispatch_1(r):
        b = state["b"]
        if b == 0:
            command(r, 1, SM.CMD_NOW, src=0, dest=0)
        if b == n:
            command(r, 2, SM.CMD_STOP)
        if b == n + 2:                       # v0.25: PREVIEW frames [11, 101) of it: [10, 101)
            command(r, 3, SM.CMD_PREVIEW, src=SM.REC_FIRST, chan=11, thres=101)
        for k in range(32):
            x = bits(sig[32 * b + k] if b < n else 0.0)
            m2.poke(r.state, SM.IN_BUF + 4 * k, x)
            m2.poke(r.state, SM.IN_BUF + 0x80 + 4 * k, x)
        state["b"] += 1
    rec = run_blocks(init, frames_1, n + play, extra_hooks={m3.DISPATCH: at_dispatch_1})
    ok1 = rec["ok"]
    st = rec["state"].state if ok1 else None
    words, got = recorded(st, 0) if ok1 else ([0] * 4, [])
    want = [max(-32768, min(32767, int(x * 32768.0))) / 32768.0 for x in sig[:words[1]]]
    stat1 = status(st) if ok1 else []
    back = smp_series(rec, 0)[-play * BLOCK:] if ok1 else []
    exact1 = smp_exact(rec) if ok1 else (0, 1, 1)
    C = SL.layout().C
    pv1 = (m2.word(st, C["pva"]), m2.word(st, C["pvn"])) if ok1 else None
    pv1_step = m2.word(st, C["pvstep"]) if ok1 else None      # v0.85: a 48 kHz slot's step, 1.0
    rec.pop("state", None)
    if os.environ.get("PV85_DEBUG"):
        print("pv1_step", pv1_step)

    # v0.33: +DRIVE's preview, at an offset into the pool (PREVIEW_AT): 4,800 frames at 64 KB
    # in; then one past the pool's end and too long, held to its last ten seconds' room
    pv_at = {}
    # v0.85: the last word, bits 8..31, its rate (8.16; 0: 1.0), bit 0 its loop
    for name, (off, fr, last) in (("at", (0x10000, 4800, 0)), ("clamped", (0x7FFFFFF0, 0x7FFFFFFF, 0)),
                                  ("rate", (0x10000, 4800, 60211 << 8)), ("rate loop", (0x10000, 4800, 60211 << 8 | 1)),
                                  ("no rate", (0x10000, 4800, 1)), ("past 4", (0x10000, 4800, (5 << 16) << 8))):
        def at_dispatch_p(r, off=off, fr=fr, last=last, seen={"b": 0}):
            if seen["b"] == 1:
                command(r, 9, SM.CMD_PREVIEW, src=SP.PREVIEW_AT, chan=off, thres=fr)
                m2.poke(r.state, cmd_at + 20, last)
            seen["b"] += 1

        def frames_p(b):
            return base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1})).to_bytes()
        rp = run_blocks(init, frames_p, 3, extra_hooks={m3.DISPATCH: at_dispatch_p})
        sp = rp["state"].state if rp["ok"] else None
        pv_at[name] = (m2.word(sp, C["pva"]), m2.word(sp, C["pvn"]), m2.word(sp, C["pvl0"])) if rp["ok"] else None
        pv_at[name + " step"] = (m2.word(sp, C["pvstep"]), (m2.word(sp, C["pvln"]) or 0) & SP.PV_LOOP,
                                 m2.word(sp, C["pvcnt"]), m2.word(sp, C["pvbase"])) if rp["ok"] else None
        rp.pop("state", None)
    if os.environ.get("PV85_DEBUG"):
        print("pv_at", pv_at)

    # run 2: TRK6, MONO L
    g = SM.TRK_GAIN
    left = [0.3 * _m.sin(2 * _m.pi * 500 * k / 48000) for k in range(32 * n)]
    right = [-0.7] * (32 * n)
    state2 = {"b": 0}

    def at_dispatch_2(r):
        b = state2["b"]
        if b == 0:
            command(r, 7, SM.CMD_NOW, src=2 + 5, chan=1, dest=1, place=0x4000)
        # v0.22: track 6 is bucket 5 whatever the voices' routing says (here every voice
        # in reach plays track 10): the recorder reads the track's bucket, not route[t]'s
        route = SM.TRK_ROUTE + 2 * 4                     # voices 4, 5: halves of one word
        m2.poke(r.state, route, 9 | 9 << 16)
        for k in range(32):
            m2.poke(r.state, SM.TRK_BUF + SM.TRK_STRIDE * 5 + 4 * k, bits(left[32 * b + k] * g))
            m2.poke(r.state, SM.TRK_BUF + SM.TRK_STRIDE * 5 + 0x80 + 4 * k, bits(right[32 * b + k] * g))
        state2["b"] += 1

    def frames_2(b):
        return base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1})).to_bytes()
    rec2 = run_blocks(init, frames_2, n, extra_hooks={m3.DISPATCH: at_dispatch_2})
    ok2 = rec2["ok"]
    st2 = rec2["state"].state if ok2 else None
    words2, got2 = recorded(st2, 1) if ok2 else ([0] * 4, [])
    want2 = []
    for k in range(words2[1]):
        x = min(0.999969, max(-1.0, (left[k] * g + left[k] * g) * 0.5 * (1.0 / g)))
        want2.append(max(-32768, min(32767, int(x * 32768.0))) / 32768.0)
    stat2 = status(st2) if ok2 else []
    exact2 = smp_exact(rec2) if ok2 else (0, 1, 1)
    rec2.pop("state", None)
    close2 = bool(got2) and max(abs(a - b) for a, b in zip(got2, want2)) <= 2 / 32768

    # run 3, v0.37: MAIN, L+R (the owner: resampling MAIN recorded an empty sample; MIX_BUF is
    # empty while our code runs, so MAIN reads the tap pvmix fills at the master mix call,
    # SM.MAIN_TAP: poked here as pvmix would leave it, and MIX_BUF itself left empty)
    mainL = [0.4 * _m.sin(2 * _m.pi * 220 * k / 48000) for k in range(32 * n)]
    mainR = [0.2] * (32 * n)
    state3 = {"b": 0}

    def at_dispatch_3(r):
        b = state3["b"]
        if b == 0:
            command(r, 11, SM.CMD_NOW, src=1, chan=0, dest=2, place=0x8000)
        for k in range(32):
            m2.poke(r.state, SM.MAIN_TAP + 4 * k, bits(mainL[32 * b + k]))
            m2.poke(r.state, SM.MAIN_TAP + 0x80 + 4 * k, bits(mainR[32 * b + k]))
            m2.poke(r.state, SM.MIX_BUF + 4 * k, 0)
            m2.poke(r.state, SM.MIX_BUF + 0x80 + 4 * k, 0)
        state3["b"] += 1
    rec3 = run_blocks(init, frames_2, n, extra_hooks={m3.DISPATCH: at_dispatch_3})
    ok3 = rec3["ok"]
    st3 = rec3["state"].state if ok3 else None
    words3, got3 = recorded(st3, 2) if ok3 else ([0] * 4, [])
    want3 = [max(-32768, min(32767, int(min(0.999969, max(-1.0, (a + b) * 0.5)) * 32768.0))) / 32768.0
             for a, b in zip(mainL, mainR)][:words3[1]]
    rec3.pop("state", None)
    close3 = bool(got3) and max(abs(a - b) for a, b in zip(got3, want3)) <= 2 / 32768

    # run 4, v0.38: ARM (blskk on v0.37: THRES 0 "catches everything"). IN carries a noise
    # floor at about -50 dB (a hiss with a DC offset: over v0.30's fixed -60 dB floor, as an
    # input with something plugged in can be) for the first `quiet` blocks, then a tone at
    # -14 dB. THRES 0 (the ColdFire's word, 33): armed through the noise, it starts on the
    # tone's first block. A set threshold (THRES 60, the word 16383, the DT2's plain
    # threshold): the same input, a -14 dB tone stays under it, so it waits; then a -4 dB
    # one starts it, on its first block
    quiet = n // 2

    def noise(k):
        return 0.0015 + 0.0012 * (((k * 2654435761) >> 7 & 0xFFFF) / 32768.0 - 1.0)

    def arm_run(thres, tone_at, tone, seq, dest, place, n=n):
        st4 = {"b": 0}
        sig4 = [noise(k) + (tone * _m.sin(2 * _m.pi * 440 * k / 48000) if k >= 32 * tone_at else 0.0)
                for k in range(32 * n)]

        def at_dispatch_4(r):
            b = st4["b"]
            if b == 0:
                command(r, seq, SM.CMD_ARM, src=0, chan=0, dest=dest, place=place, thres=thres)
            for k in range(32):
                x = bits(sig4[32 * b + k])
                m2.poke(r.state, SM.IN_BUF + 4 * k, x)
                m2.poke(r.state, SM.IN_BUF + 0x80 + 4 * k, x)
            st4["b"] += 1
        r4 = run_blocks(init, frames_2, n, extra_hooks={m3.DISPATCH: at_dispatch_4})
        if not r4["ok"]:
            return None
        w4, g4 = recorded(r4["state"].state, dest)
        r4.pop("state", None)
        want4 = [max(-32768, min(32767, int(min(0.999969, max(-1.0, x)) * 32768.0))) / 32768.0
                 for x in sig4[32 * tone_at:]][:w4[1]]
        return w4[1], bool(g4) and g4 == want4
    # (v0.39: THRES 0 learns the floor over its first REC_AUTO_LEARN blocks; the tone after them)
    quiet_a = getattr(SP, "REC_AUTO_LEARN", 0) + 2
    auto = arm_run(33, quiet_a, 0.2, 13, 3, 0xC000, n=quiet_a + 6)
    plain_low = arm_run(16383, quiet, 0.2, 14, 3, 0xC000)
    plain = arm_run(16383, quiet, 0.63, 15, 3, 0xC000)

    # run 5, v0.44 BOUNCE: RECORD NOW from IN into a buffer half (dest BUF_SLOT0: the buffer
    # directory's entry 0, SAMP 129), 4 steps, STOP after n blocks; then track 0 BOUNCE on
    # SAMP 129 at 120 BPM plays it back (STRETCH, fitted to its steps). The directory entry
    # is address, frames, steps (no rate, no format: int16 at 1.0), the playback bit-exact
    BNC = SM.TYPE_OF["BOUNCE"]
    steps5 = 4
    state5 = {"b": 0}

    def at_dispatch_5(r):
        b = state5["b"]
        if b == 0:
            command(r, 17, SM.CMD_NOW, src=0, dest=SM.BUF_SLOT0 - SM.REC_FIRST, place=0x5000, thres=steps5 << 16)
        if b == n:
            command(r, 18, SM.CMD_STOP)
        for k in range(32):
            x = bits(sig[32 * b + k] if b < n else 0.0)
            m2.poke(r.state, SM.IN_BUF + 4 * k, x)
            m2.poke(r.state, SM.IN_BUF + 0x80 + 4 * k, x)
        state5["b"] += 1

    def frames_5(b):
        if b < n:
            f = base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1}))
        else:
            f = base_frame(sound, machines, t0=BNC, trigger=(b == n), overrides=smp_words({SM.SAMP_REC: SM.BUF_SAMP0}))
        f.put(SP.TEMPO_OFFSET, 120 * 120)
        return f.to_bytes()
    rec5 = run_blocks(init, frames_5, n + play, extra_hooks={m3.DISPATCH: at_dispatch_5})
    ok5 = rec5["ok"]
    st5 = rec5["state"].state if ok5 else None
    bent = dsp.SMP_POOL_DDR + SM.BUF_DIR
    words5 = [m2.word(st5, bent + 4 * k) or 0 for k in range(3)] if ok5 else [0, 0, 0]
    got5 = []
    if ok5:
        for k in range(words5[1] // 2):
            w = m2.word(st5, words5[0] + 4 * k) or 0
            for h in (w & 0xFFFF, w >> 16):
                got5.append((h - 65536 if h >= 32768 else h) / 32768.0)
    back5 = smp_series(rec5, 0)[-play * BLOCK:] if ok5 else []
    exact5 = smp_exact(rec5) if ok5 else (0, 1, 1)
    rec5.pop("state", None)

    # v0.22: the RAM check (CMD_PROBE) on the image's own code. Block 0 takes the command
    # and fills the low area's first 256 words; then the last chunk of phase 3 and of
    # phase 4 are set up (both areas' last 256 words as the fills would leave them; the
    # phases between are the same loop) and each runs in a block: the verdict is 1, and
    # 2 when one word of the high area is wrong
    pn = SM.PROBE_BYTES // 4
    lo, hi = dsp.SMP_POOL_DDR + SM.PROBE_LO, dsp.SMP_POOL_DDR + SM.PROBE_HI
    C = SMP_L.C

    def probe_run(bad):
        seen = {}

        def at_dispatch_p(r):
            b = seen.setdefault("b", 0)
            seen["b"] = b + 1
            if b == 0:
                command(r, 9, SM.CMD_PROBE)
            elif b == 1:
                seen["first"] = [m2.word(r.state, lo + 4 * k) for k in range(258)]
                seen["after0"] = (m2.word(r.state, C["pph"]), m2.word(r.state, C["pix"]))
                m2.poke(r.state, C["pph"], 3)
                m2.poke(r.state, C["pix"], pn - SM.PROBE_STEP)
                for k in range(pn - SM.PROBE_STEP, pn):
                    m2.poke(r.state, lo + 4 * k, SM.PROBE_PAT[0] + k)
            elif b == 2:
                seen["after1"] = (m2.word(r.state, C["pph"]), m2.word(r.state, C["pix"]))
                m2.poke(r.state, C["pix"], pn - SM.PROBE_STEP)
                for k in range(pn - SM.PROBE_STEP, pn):
                    m2.poke(r.state, hi + 4 * k, SM.PROBE_PAT[1] + k + (1 if bad and k == pn - 7 else 0))

        def frames_p(b):
            return base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1})).to_bytes()
        rp = run_blocks(init, frames_p, 4, extra_hooks={m3.DISPATCH: at_dispatch_p})
        stp = status(rp["state"].state) if rp["ok"] else []
        pph = m2.word(rp["state"].state, C["pph"]) if rp["ok"] else None
        rp.pop("state", None)
        return rp["ok"], seen, stp, pph
    okp, seenp, statp, pphp = probe_run(False)
    okq, _seenq, statq, _ = probe_run(True)
    first_ok = okp and seenp.get("first", [None])[:256] == [SM.PROBE_PAT[0] + k for k in range(256)] \
        and all(not x for x in seenp["first"][256:]) and seenp.get("after0") == (1, SM.PROBE_STEP)
    checks = {
        "both runs return every block": ok1 and ok2,
        f"RECORD NOW records every block from the command ({n * 32} frames into slot 124's "
        "entry, int16 at 8 MB into the pool)": ok1 and words[1] == 32 * n
            and words[0] == dsp.SMP_POOL_DDR + SM.REC_OFFSET and words[3] == SM.FMT_I16,
        "the recorded frames are the input's, as the model converts them": ok1 and got == want,
        "STOP keeps the slot; the status says done (3), and (v0.25) a preview playing (+16), in both reply "
        "pages, checked":
            ok1 and all(ok_status(h) and h[0] == SM.STATUS_MAGIC | 3 | 16 and h[2] == (32 * n) >> 6 for h in stat1),
        "v0.25: PREVIEW of frames [11, 101): from frame 10 (on a word), 45 words, for pvmix":
            ok1 and pv1 == (words[0] + 20, 45),
        "v0.33: PREVIEW at an offset (+DRIVE's): 4,800 frames at 64 KB in, 2,400 words; past the "
        "pool's end and too long: held to the last ten seconds' room, ten seconds":
            pv_at.get("at") == (dsp.SMP_POOL_DDR + 0x10000, 2400, dsp.SMP_POOL_DDR + 0x10000)
            and pv_at.get("clamped") == (dsp.SMP_POOL_DDR + SM.POOL_BYTES - SP.PREVIEW_BYTES,
                                         SP.PREVIEW_BYTES // 4, dsp.SMP_POOL_DDR + SM.POOL_BYTES - SP.PREVIEW_BYTES),
        "v0.85: PREVIEW's step: a 48 kHz slot 1.0; +DRIVE's from the last word (44.1 kHz: 60211 / 65536), its "
        "loop from bit 0 alone; no rate, or 4 and more, 1.0; its window (frames, first word) for the stepped mixer":
            pv1_step == 1 << 16
            and pv_at.get("rate step") == (60211, 0, 4800, dsp.SMP_POOL_DDR + 0x10000)
            and pv_at.get("rate loop step") == (60211, SP.PV_LOOP, 4800, dsp.SMP_POOL_DDR + 0x10000)
            and (pv_at.get("no rate step") or [None])[:2] == (1 << 16, SP.PV_LOOP)
            and (pv_at.get("past 4 step") or [None])[:2] == (1 << 16, 0)
            and (pv_at.get("at step") or [None])[0] == 1 << 16,
        "SAMP 124 plays the recording back": ok1 and len(back) == play * BLOCK and V.peak(back) > 0.3,
        "TRK6, MONO L: track 6's bucket's left (the voices' routing elsewhere), back to its level, "
        "into SAMP 125 at 8 MB into the recordings' area (within 2 LSB)":
            ok2 and words2[1] == 32 * n and close2 and words2[0] == dsp.SMP_POOL_DDR + SM.REC_OFFSET + 0x4000 * 512,
        "v0.37: MAIN, L+R: the main mix as the master mix call takes it (the tap), into SAMP 126, "
        "not silence (within 2 LSB)":
            ok3 and words3[1] == 32 * n and close3 and max(abs(x) for x in got3) > 0.2,
        "the status while recording: state 2, the command's sequence, frames / 64, the peak":
            ok2 and all(ok_status(h) and h[0] == SM.STATUS_MAGIC | 2 and h[1] == 7 and h[2] == (32 * n) >> 6
                        and abs(h[3] / 32767 - max(abs(x) for x in left[-32:])) < 0.01 for h in stat2),
        "v0.38: ARM at THRES 0 waits through a -50 dB noise floor (over v0.30's -60 dB) and "
        "starts on the tone's first block, its frames the input's":
            auto is not None and auto[0] == 32 * 6 and auto[1],
        "v0.38: ARM at a set threshold (THRES 60) stays armed under it (a -14 dB tone), and "
        "starts on the first block that exceeds it (-4 dB)":
            plain_low is not None and plain_low[0] == 0
            and plain is not None and plain[0] == 32 * (n - quiet) and plain[1],
        "every sample track bit-exact to the model, every block of both runs":
            ok1 and ok2 and exact1[1] == exact1[2] == exact2[1] == exact2[2] == 0,
        "v0.44: RECORD NOW into a buffer half (dest 128): the buffer directory's entry 0 holds its "
        "address (PLACE), the input's frames and its 4 steps, the frames the model's":
            ok5 and words5 == [dsp.SMP_POOL_DDR + SM.REC_OFFSET + 0x5000 * 512, 32 * n, steps5] and got5 == want[:len(got5)]
            and len(got5) == 32 * n,
        "v0.44: a BOUNCE track on SAMP 129 plays the half back (STRETCH on its steps), bit-exact":
            ok5 and len(back5) == play * BLOCK and V.peak(back5) > 0.1 and exact5[1] == exact5[2] == 0,
        "v0.22: the RAM check takes its command and fills 256 words a block of the low area, "
        "no more": first_ok,
        "v0.22: the RAM check's last chunks: phase 3 on to 4, then the verdict 1 (status half 4, "
        "both pages), the check idle again; one wrong word: 2":
            okp and okq and seenp.get("after1") == (4, 0) and pphp == 0
            and all(ok_status(h) and h[4] == 1 for h in statp) and all(ok_status(h) and h[4] == 2 for h in statq),
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"entry": [hex(w) for w in words], "entry2": [hex(w) for w in words2],
                        "status1": stat1, "status2": stat2, "exact": (exact1, exact2, exact5),
                        "entry5": [hex(w) for w in words5], "back5": V.peak(back5) if back5 else None,
                        "probe": (seenp.get("after0"), seenp.get("after1"), [h[4] for h in statp],
                                  [h[4] for h in statq], pphp),
                        "halt": (rec.get("halt"), rec2.get("halt"))}}


# -- step 3f: a FLEX take's level (v0.50) ----------------------------------------------------------

def step_flexlevel(init, sound, machines) -> dict:
    """v0.50 (impbox, Error Kit, AnnKorr on v0.49: a FLEX take of a track "very quiet .. max
    everything to hear it"). Track 0 ONESHOT on SAMP 3 looping (PLAY 80, LOOP 20) at its
    defaults; RECORD NOW from TRK1 (the engine's own bucket, 0x1c244d's: the runner's all-zero
    routing sums every track there, and only track 0 sounds) into a slot, with the channel word's
    GAIN index as FLEX sends it (25: 0 dB); STOP; then track 0 plays the take, same defaults. The
    take's playback at the amp's output against the source's there, RMS over the same stretch (the
    take a block late: the bucket is the last block's): within 0.5 dB. Negative control: the same
    with index 0 (the RECORDER's command, v0.49's scaling): 6 dB under, and
    must fail the 0.5 dB test. v0.63: that unity is GAIN -24 now (index 1); GAIN 0 is 24 dB over
    it (TRK_HW_DB, the owner's number from his unit), frame for frame where it does not clip.
    Measured 2026-11-12 (v0.50's first take on it): v0.49's scaling 0.4991 of the source; a
    x 12.44 first guess clipped (+9.4 dB); x 2.0 (the output's ratio) came out -1.8 dB (the
    chain compresses a little); TRK_UNITY is the render's ratio, 2.339."""
    import math as _m
    ONE = SM.TYPE_OF["ONESHOT"]
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
    n, gap, w = 24, 3, 12                           # recording blocks; then STOP, the playback's trigger; the window
    # the windows sit past the amp envelope's attack (about 5 blocks) in both: the source's blocks
    # n - w .. n, and the same stretch of the take as it plays (its frame k is the source's block
    # k / 32 - 1: the bucket is the last block's), n + gap + (n - w) + 1 on
    loop = {SM.SAMP_REC: 3, SM.PLAY_REC: 80, SM.LOOP_REC: 20}

    def command(r, seq, cmd, src=0, chan=0, dest=0, frames=SM.REC_FRAMES, place=0, thres=0):
        for k, word in enumerate((seq, cmd, src, chan | place << 8, thres, (SM.REC_FIRST + dest) << 24 | frames)):
            m2.poke(r.state, cmd_at + 4 * k, word)

    def rms(x):
        return _m.sqrt(sum(v * v for v in x) / max(1, len(x)))

    def run(gidx, src=2):
        state = {"b": 0}

        def at_dispatch(r):
            b = state["b"]
            if b == 0:
                command(r, 1, SM.CMD_NOW, src=src, chan=gidx << 24, dest=0)
            if b == n:
                command(r, 2, SM.CMD_STOP)
            state["b"] += 1

        def fb(b):
            if b < n + gap:
                f = base_frame(sound, machines, t0=ONE, trigger=b == 1, overrides=smp_words(loop))
            else:
                take = {**loop, SM.SAMP_REC: SM.REC_FIRST + 1}
                f = base_frame(sound, machines, t0=ONE, trigger=b == n + gap, overrides=smp_words(take))
            for t in range(16):                         # each track to its own slot of 0x1c244d's buffer
                f.put(0xA5A + 2 * t, t)                 # (docs/link-research.md; all zero sums every
            return f.to_bytes()                         # track, unset buffers too, into TRK1: NaN)
        r = run_blocks(init, fb, n + gap + n + 2, extra_hooks={m3.DISPATCH: at_dispatch})
        if not r["ok"]:
            return None
        flat, per = r["amp_out"], BLOCK                   # track 0 at the amp's output, BLOCK a block
        ren = smp_series(r, 0)                            # track 0's voice, before the stock chain
        p0 = n + gap + (n - w) + 1
        st = r["state"].state
        ent = [m2.word(st, dsp.SMP_POOL_DDR + 8 + 16 * SM.REC_FIRST + 4 * k) or 0 for k in range(4)]
        take = []
        for k in range(ent[1] // 2):
            word = m2.word(st, ent[0] + 4 * k) or 0
            take += [((h ^ 0x8000) - 0x8000) / 32768.0 for h in (word & 0xFFFF, word >> 16)]
        r.pop("state", None)

        def db(x, y):
            return 20 * _m.log10((rms(y) or 1e-30) / (rms(x) or 1e-30))
        return {"out_db": db(flat[per * (n - w): per * n], flat[per * p0: per * (p0 + w)]),
                "render_db": db(ren[per * (n - w): per * n], ren[per * p0: per * (p0 + w)]),
                "take_rms": rms(take[per * (n - w): per * n]), "take_frames": ent[1],
                "take_peak": max((abs(v) for v in take), default=0.0), "take": take[: per * n]}
    # v0.63: GAIN 0 is TRK_HW_DB (24 dB) over v0.50's unity, the owner's number from his unit, where
    # the stages the runner lacks take those 24 dB. On the runner v0.50's unity is GAIN -TRK_HW_DB
    # (index GAIN_ZERO - 24 = 1); GAIN 0's take is the same recording 24 dB up, clipping this loud a
    # source, so it is compared sample by sample where it does not clip
    low = SM.GAIN_ZERO - SM.TRK_HW_DB
    unity, recorder, zero = run(low), run(0), run(SM.GAIN_ZERO)
    want = 10.0 ** (SM.TRK_HW_DB / 20.0)
    # v0.75: the source track's LEVEL in the source word (bits 8..14, bit 15 set), as rectrig.c
    # sends it: x (LEVEL / 100)^2, stock's law after the track buffer; 100 as before
    def lv(level):
        return 2 | 0x8000 | level << 8
    l100, l20, l127, rec20 = run(low, lv(100)), run(low, lv(20)), run(low, lv(127)), run(0, lv(20))

    def ratio_ok(a, b, k):
        """b's unclipped frames are a's x k within 1 % (at least 200 of them, a's at 0.01 or more:
        an int16 frame's step, 1 / 32768, is 0.3 % of that). v0.75: plus two int16 steps, for a k
        well under 1 (b's frames then sit a few steps from zero, where one step is many %)"""
        if a is None or b is None:
            return False
        pairs = [(x, y) for x, y in zip(a["take"], b["take"]) if abs(y) < 0.99 and abs(x) >= 0.01]
        return len(pairs) >= 200 and all(abs(y - k * x) <= 0.01 * k * abs(x) + 2.0 / 32768
                                         for x, y in pairs)
    # v0.76-t5 (owner, 2026-12-02: "yeah fine"): under G13 (sharc_dn2_fixups: Type 4b (1,1,1) as the normal
    # word, (lw) modifiers x4, as the PRM and upstream digikit) the runner's chain itself loses 4.0 dB
    # (render) / 4.4 dB (amp out) between a track's source and its take at GAIN -TRK_HW_DB, where the old
    # runner lost none. The unit was measured losing TRK_HW_DB (6 dB) there, "in stages the runner does not
    # model": the corrected runner now models 4 of the 6. So the v0.50 facts' 0 dB targets were the old
    # runner's; under G13 they are the corrected runner's own figures, with the same tolerances (0.5 dB,
    # 1 dB), so any change still fails them; and GAIN 0 against GAIN -TRK_HW_DB is TRK_HW_DB apart in the
    # render whatever the runner (that is the GAIN code's own fact, unchanged by G13).
    g13 = bool(getattr(fx, "G13_APPLIED", False))
    U_RENDER, U_OUT = (-4.0, -4.42) if g13 else (0.0, 0.0)
    checks = {
        (f"v0.50 (v0.76-t5: on the corrected runner, G13): a FLEX take of a track at v0.50's unity (GAIN -{SM.TRK_HW_DB}) "
         f"reaches its track's chain at {U_RENDER:+.1f} dB from its source (the runner's chain loss; the unit's is "
         f"{SM.TRK_HW_DB} dB), within 0.5 dB (RMS)"):
            unity is not None and abs(unity["render_db"] - U_RENDER) <= 0.5,
        f"v0.50: .. and comes out of the amp within 1 dB of {U_OUT:+.2f} dB from its source (the chain compresses a little)":
            unity is not None and abs(unity["out_db"] - U_OUT) <= 1.0,
        f"v0.76-t5: GAIN 0's take renders {SM.TRK_HW_DB} dB over GAIN -{SM.TRK_HW_DB}'s, within 0.5 dB (the GAIN code's "
        "own step, whatever the runner's chain loses)":
            unity is not None and zero is not None
            and abs((zero["render_db"] - unity["render_db"]) - SM.TRK_HW_DB) <= 0.5,
        "v0.50 negative control: the RECORDER's command (no GAIN: v0.49's scaling) renders the same take "
        "over 4 dB under its source":
            recorder is not None and recorder["render_db"] < -4.0,
        f"v0.63: GAIN 0 records the same take {SM.TRK_HW_DB} dB over GAIN -{SM.TRK_HW_DB}, frame for frame where unclipped "
        "(within 1 %), and clipped at full scale, never past it":
            ratio_ok(unity, zero, want) and zero["take_peak"] <= 1.0,
        "v0.63 (TRK_HW_DB, the owner's number): GAIN 0's take plays over its source on the runner "
        f"(over {SM.TRK_HW_DB / 2:g} dB on the old runner; over 1 dB on the corrected one (it measures +2.0), "
        f"whose chain takes 4 of the {SM.TRK_HW_DB} dB the unit loses) -- the check above at GAIN -{SM.TRK_HW_DB} "
        "holds only because TRK_HW_DB is applied":
            zero is not None and zero["render_db"] > (1.0 if g13 else SM.TRK_HW_DB / 2.0),
        "v0.63 negative control: the frame-for-frame comparison at 0 dB is refused":
            not ratio_ok(unity, zero, 1.0),
        "v0.75: the source track at LEVEL 100 records the take as before, frame for frame (within 1 %)":
            ratio_ok(unity, l100, 1.0),
        "v0.75: at LEVEL 20, x (20/100)^2 = 0.04 frame for frame; at 127, x (127/100)^2 = 1.613":
            ratio_ok(l100, l20, 0.04) and ratio_ok(l100, l127, (127 / 100) ** 2),
        "v0.75: the RECORDER's command (no GAIN) ignores the LEVEL bits: the same take as without them":
            rec20 is not None and recorder is not None and rec20["take"] == recorder["take"],
        "v0.75 negative control: LEVEL 20's take is not LEVEL 100's":
            not ratio_ok(l100, l20, 1.0),
    }
    ratios = {name: (sum(y * x for x, y in zip(l100["take"], r["take"]))       # least squares
                     / max(1e-30, sum(x * x for x in l100["take"])))
              for name, r in (("level20", l20), ("level127", l127)) if r and l100}
    for r in (unity, recorder, zero, l100, l20, l127, rec20):
        if r:
            r.pop("take", None)
    return {"ok": all(checks.values()), "checks": checks,
            "ratios": ratios,
            "numbers": {"unity": unity, "recorder": recorder, "zero": zero, "level100": l100,
                        "level20": l20, "level127": l127}}


def step_mainmark(init, sound, machines) -> dict:
    """v0.66 (owner and Error Kit, 2026-11-20: a FLEX take of MAIN or IN far too quiet, and GAIN
    raised to make up for it clipped). Such a take is recorded as it is and marked (bit 15 of its
    buffer entry's steps word, MAIN_MARK); a voice playing a marked take adds MAIN_PLAY_DB. Each
    run: RECORD NOW into buffer 0's half 0 (dest BUF_SLOT0), 16 steps, from a known 0.5 sine poked
    where the recorder reads its source at every block's dispatch (MAIN_TAP for MAIN, IN_BUF for IN:
    the runner never runs the master mix); STOP; then track 0 plays SAMP BUF_SAMP0 twice, the take
    as recorded and the same take with the mark cleared, on ONESHOT (render) and STRETCH
    (render_stretch). Checks: MAIN and IN FLEX takes are marked and their frames are the source's
    (peak 0.5, not boosted: nothing reaches the int16 clamp); a marked take renders x 10^(12/20)
    of its unmarked self within 0.1 % (RMS) on both readers; the steps still read 16 (the mark never
    reaches the step maths). Negative controls: a TRK take (FLEX) and a plain recording of MAIN
    (GAIN index 0, the RECORDER's) are not marked and render as their unmarked selves."""
    import math as _m
    ONE, STR = SM.TYPE_OF["ONESHOT"], SM.TYPE_OF["STRETCH"]
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
    bent = dsp.SMP_POOL_DDR + SM.BUF_DIR
    n, play, steps, amp = 16, 10, 16, 0.5
    sig = [amp * _m.sin(2 * _m.pi * 440 * k / 48000) for k in range(32 * (n + 2))]
    want = 10.0 ** (SM.MAIN_PLAY_DB / 20.0)

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def command(r, seq, cmd, src=0, chan=0, dest=0, frames=SM.REC_FRAMES, place=0, thres=0):
        for k, w in enumerate((seq, cmd, src, chan | place << 8, thres, (SM.REC_FIRST + dest) << 24 | frames)):
            m2.poke(r.state, cmd_at + 4 * k, w)

    def rms(x):
        return _m.sqrt(sum(v * v for v in x) / max(1, len(x)))

    def record(src, gidx):
        cur = {"b": 0}

        def at_dispatch(r):
            b = cur["b"]
            if b == 0:
                command(r, 31, SM.CMD_NOW, src=src, chan=gidx << 24, dest=SM.BUF_SLOT0 - SM.REC_FIRST,
                        place=0x5000, thres=steps << 16)
            if b == n:
                command(r, 32, SM.CMD_STOP)
            for k in range(32):
                x = bits(sig[32 * b + k] if b < n else 0.0)
                # v0.76-t5: track 0's bucket too (the TRK take's source). On the old runner (G3's 4b
                # misread, before G13) the TRK take read the poked IN block and was never silent; on
                # the corrected runner the bucket holds the track's own (silent) audio, so it is fed
                for at in (SM.IN_BUF, SM.MAIN_TAP, SM.TRK_BUF):
                    m2.poke(r.state, at + 4 * k, x)
                    m2.poke(r.state, at + 0x80 + 4 * k, x)
            cur["b"] += 1

        def fb(b):
            f = base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1}))
            for t in range(16):
                f.put(0xA5A + 2 * t, t)
            return f.to_bytes()
        r = run_blocks(init, fb, n + 2, extra_hooks={m3.DISPATCH: at_dispatch})
        if not r["ok"]:
            return None, None
        st = r["state"]
        ent = [m2.word(st.state, bent + 4 * k) or 0 for k in range(3)]
        take = []
        for k in range(ent[1] // 2):
            w = m2.word(st.state, ent[0] + 4 * k) or 0
            take += [((h ^ 0x8000) - 0x8000) / 32768.0 for h in (w & 0xFFFF, w >> 16)]
        return st, {"entry": ent, "take_peak": max((abs(v) for v in take), default=0.0), "frames": ent[1]}

    def playback(state, ty, clear):
        if clear:
            w = m2.word(state.state, bent + 8) or 0
            m2.poke(state.state, bent + 8, w & 0x7FFF)

        def fb(b):
            f = base_frame(sound, machines, t0=ty, trigger=(b == 0), overrides=smp_words({SM.SAMP_REC: SM.BUF_SAMP0}))
            f.put(SP.TEMPO_OFFSET, 120 * 120)
            return f.to_bytes()
        r = run_blocks(state, fb, play)
        if not r["ok"]:
            return None
        return smp_series(r, 0)[2 * BLOCK: (play - 1) * BLOCK]

    out, nums = {}, {}
    for name, src, gidx in (("MAIN", 1, SM.GAIN_ZERO), ("IN", 0, SM.GAIN_ZERO), ("TRK", 2, SM.GAIN_ZERO),
                            ("MAIN plain", 1, 0)):
        st, info = record(src, gidx)               # (a run takes its state: the same take is
        res = {"info": info}                       # recorded again for each playback; it is
        if st is not None:                         # deterministic, its entry checked below)
            for ty, tn in ((ONE, "ONESHOT"), (STR, "STRETCH")):
                a_ = playback(st, ty, False)
                st, again = record(src, gidx)
                b_ = playback(st, ty, True) if st is not None and again == info else None
                res[tn] = (rms(a_) / rms(b_)) if a_ and b_ and rms(b_) > 0 else None
                res[tn + "_peak"] = max((abs(x) for x in a_ or []), default=0.0)
                st, again = record(src, gidx)
                if st is None or again != info:
                    break
        out[name] = res
        nums[name] = {k: (round(v, 5) if isinstance(v, float) else v) for k, v in res.items() if k != "info"}
        nums[name]["entry_steps_word"] = hex(info["entry"][2]) if info else None
        nums[name]["take_peak"] = round(info["take_peak"], 4) if info else None

    def marked(nm):
        i = out[nm]["info"]
        return bool(i) and bool(i["entry"][2] & SM.MAIN_MARK) and (i["entry"][2] & 0x7FFF) == steps

    def unmarked(nm):
        i = out[nm]["info"]
        return bool(i) and not (i["entry"][2] & SM.MAIN_MARK) and (i["entry"][2] & 0x7FFF) == steps

    def ratio(nm, k):
        r = out[nm].get(k)
        return r is not None and abs(r - want) <= 0.001 * want

    def same(nm, k):
        r = out[nm].get(k)
        return r is not None and abs(r - 1.0) <= 0.001

    def as_source(nm):
        i = out[nm]["info"]
        return bool(i) and abs(i["take_peak"] - amp) <= 0.01 * amp
    checks = {
        "v0.66: a FLEX take of MAIN is marked (MAIN_MARK) and its steps still read 16": marked("MAIN"),
        "v0.66: .. its frames are the source's (peak 0.5 within 1 %: recorded as it is, never boosted before the clamp)":
            as_source("MAIN"),
        f"v0.66: .. and it plays {SM.MAIN_PLAY_DB} dB over the same take unmarked, within 0.1 %, on ONESHOT (render)":
            ratio("MAIN", "ONESHOT"),
        f"v0.66: .. and on STRETCH (render_stretch)": ratio("MAIN", "STRETCH"),
        "v0.66: .. and its playback is not silence": out["MAIN"].get("ONESHOT_peak", 0) > 0.01,
        "v0.66: a FLEX take of IN is marked, as it is, and plays the same make-up":
            marked("IN") and as_source("IN") and ratio("IN", "ONESHOT") and ratio("IN", "STRETCH"),
        "v0.66 negative control: a FLEX take of a track is not marked and plays as itself":
            unmarked("TRK") and same("TRK", "ONESHOT") and same("TRK", "STRETCH"),
        "v0.66 negative control: a plain recording of MAIN (GAIN index 0, the RECORDER's) is not marked":
            unmarked("MAIN plain") and same("MAIN plain", "ONESHOT"),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": nums}


def smear_words(kn: dict) -> dict:
    """frame slot -> word for SMEAR: its defaults and KN {knob: 0..127, SAMP the slot + 1, TUNE the frame's word}"""
    from dnfw.smear import live as SLV, params as SPA      # noqa: PLC0415
    out = {SM.RECORDS[SM.TUNE_REC][0]: kn.get("TUNE", 0x4000)}
    for name, v in {**SLV.DEFAULTS, "SAMP": 4, **kn}.items():
        if name == "TUNE":
            continue
        rec = SPA.KNOB_RECORDS[name]
        slot, lo, top = SPA.RECORDS.get(rec) or SM.RECORDS[rec]
        top = SPA.TOPS.get(name, top)
        out[slot] = (v if name == "SAMP" else -(-v * top // 127) + lo) << 8
    return out


def _smear_crowd(dk, stock, sound, machines) -> dict:
    """SMEAR with its densest grains beside four TRX-CY and four ringing samples, on the runner's clock (scripts/audit_guard_scenes.py):
    as built, and with SMEAR's cost taken out of PERC's reserve (smear_unheld)"""
    import audit_guard_scenes as S                         # noqa: PLC0415
    import audit_reserve as A                              # noqa: PLC0415
    got, real = {}, dsp.objects
    counts, undo = _count_memory()
    m4.unpack_call = S.keep_smp
    try:
        for label in ("build", "control"):
            if label == "control":
                dsp.objects = S.smear_unheld()
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                dsp.objects = real
            with tempfile.TemporaryDirectory(dir=OUT) as tmp:
                snap, mach = snapshot_path(dk, stock, pathlib.Path(tmp))
                init = init_on(snap, mach, img, warm=True)
                c = S.case("steady count=4 after=TRX-CY samples=4 smear=1", argparse.Namespace(blocks=24, quiet=True))
                tr, ring, kinds, struck = S.scene(c)
                A.PERC_T, A.MNM_T = tr, ()
                for w in (S.SMP_COSTS, S.SMP_ON, S.SMP_POS, S.BUFS, S.SMR, S.SLOTS_USED, S.VDONE):
                    w.clear()
                S.ROUTE, S.WATCH, S.VERIFY, S.REC, S.LINK, S.LOAD, S.SLIP = True, (), None, None, None, None, 0
                rows = A.run(init, S.frames(sound, machines, kinds, struck), c.blocks, counts, 0)
                res = S.report(rows, tr, ring, struck, c)
                got[label] = {"smear": res["smear tracks"][16], "past LIMIT": res["worst past LIMIT"][0],
                              "samples left out": res["sample voice-blocks left out"], "ended": res.get("samples ended (on 1 -> 0)")}
                del init, img, rows
                gc.collect()
    finally:
        undo()
        m4.unpack_call, S.ROUTE = S.real_call, False
    return got


def step_smear(init, sound, machines, blocks=60, dk=None, stock=None) -> dict:
    """2026-12-26: SMEAR, type 32 (smear.asm), against its own program run on the DSP's memory at its entry each block
    (dnfw.smear.stage, held to live.Voice by test_smear_stage), bit for bit: every SMEAR voice's block, its state and its
    mailbox, the stage's words. Cases: PLAY; PLAY and dense grains; FRZ beside a voice playing on; TUNE and a note off 60;
    a stereo sample (its sides' mean); an empty slot; two voices of one track (the newer stays); another machine since the
    note (silent, and silent when SMEAR comes back). Controls: the same bits against the block before must differ, and the
    two voices on two tracks both sound."""
    from dnfw.perc.dsl import Mem, Prog                    # noqa: PLC0415
    from dnfw.smear import glue as SGL, params as SPA, stage as SG     # noqa: PLC0415
    S, P0, nums = dsp.smear_layout(), dsp.SMP_POOL_DDR, {}
    ONE = SM.TYPE_OF["ONESHOT"]
    n_st, at_st = 6000, P0 + SM.REC_OFFSET + 0x40000

    def go(tracks, trigs, route=lambda t: t, kind=lambda t, b: SPA.SMEAR_TYPE, note=0x3C00, n=blocks, stereo=False, poison=None):
        """`poison` (F97, F98): "word" written over the slot's frames 40..71 until block "clean"; "state": voice 0..15's DDR states as a
        restart would keep them; "poweron": the stage's power-on block runs again (its INIT word loads as zero)."""
        rows, tap = [], {}

        def dispatch(r):
            st = r.state
            for k in range(8):
                m2.poke(st, SM.TRK_ROUTE + 4 * k, route(2 * k) | route(2 * k + 1) << 16)
            if poison and "word" in poison and len(rows) in (0, poison["clean"]):
                for i in range(n_st) if not rows else range(40, 72):
                    m2.poke(st, at_st + 4 * i, poison["word"] if not rows and 40 <= i < 72 else
                            struct.unpack("<I", struct.pack("<f", 0.25 * math.sin(i / 9) + 0.12 * math.sin(i / 23 + 1)))[0])
                for k, w in enumerate((at_st, n_st, 0x3F800000, SM.FMT_F32)):
                    m2.poke(st, P0 + 8 + 16 * 40 + 4 * k, w)
                m2.poke(st, P0 + 4, 127)
            if poison and "state" in poison and not rows:
                for t in range(16):
                    for k, w in enumerate(poison["state"]):
                        m2.poke(st, S.STATE + 512 * t + 4 * k, w)
                m2.poke(st, S.INIT, 0 if poison.get("poweron") else SG.INIT_MAGIC)
            if stereo and not rows:
                for i in range(n_st):
                    a, b = int(9000 * math.sin(i / 9)), int(5000 * math.sin(i / 23 + 1))
                    m2.poke(st, at_st + 4 * i, struct.unpack("<I", struct.pack("<f", (a + b) / 65536.0))[0] if stereo == "mean"
                            else (a & 0xFFFF) | (b & 0xFFFF) << 16)
                for k, w in enumerate((at_st, n_st, 0x3F800000, 0 if stereo == "mean" else SM.FMT_I16S)):
                    m2.poke(st, P0 + 8 + 16 * 40 + 4 * k, w)
                m2.poke(st, P0 + 4, 127)                       # (the bench's pool counts its four sounds)

        def words_of(get, t):
            buf = get(PP.BUFFERS + 4 * t)
            return ([get(buf + 4 * k) for k in range(BLOCK)], [get(S.STATE + 512 * t + 4 * k) for k in range(S.V.STATE_WORDS)],
                    [get(S.mb(t, w)) for w in range(SGL.MB_LATCH + 1)])

        def entry(r):
            st = r.state
            mem = Mem(lambda a: m2.word(st, a) or 0)
            SG.stage(Prog("run", mem=mem), S)
            tap["model"] = {t: words_of(mem.get, t) for t in tracks}
            tap["words"] = [mem.get(w) for w in (S.INIT, S.CLOCK, S.SEEN, S.FADE)]
            if poison and "word" in poison:                    # the control: the same block without the output guard
                mem = Mem(lambda a: m2.word(st, a) or 0)
                keep, SG._out_guard = SG._out_guard, lambda p, S: None
                try:
                    SG.stage(Prog("run", mem=mem), S)
                finally:
                    SG._out_guard = keep
                tap["bare"] = max(abs(x) if math.isfinite(x) else math.inf for x in map(V.bits_f32, words_of(mem.get, 0)[0]))

        def after(r):
            get = lambda a: m2.word(r.state, a) or 0     # noqa: E731
            got = {t: words_of(get, t) for t in tracks}
            if poison:
                # a voice the guard dropped (its state's first word 0 on both sides): the rest of that state is never read, the next
                # note's start clears it. Python's MIN / MAX of a NaN is not the DSP's, so those dead words may differ (F97's PLAY)
                for t in tracks:
                    if got[t][1][0] == 0 == tap["model"][t][1][0]:
                        got[t] = (got[t][0], got[t][1][:1], got[t][2])
                        tap["model"][t] = (tap["model"][t][0], tap["model"][t][1][:1], tap["model"][t][2])
            if "first" not in tap:
                for t in tracks:
                    for part, a, b in zip(("block", "state", "mailbox"), got[t], tap["model"][t]):
                        if a != b:
                            k = next(k for k in range(len(a)) if a[k] != b[k])
                            tap.setdefault("first", f"block {len(rows)} track {t} {part} word {k}: {a[k]:#x}, the program {b[k]:#x}; "
                                                    f"{sum(x != y for x, y in zip(a, b))} differ")
            rows.append({"bare": tap.get("bare", 0.0), "magics": [get(S.STATE + 512 * t) for t in range(16)], "got": got, "bad": sum(got[t] != tap["model"][t] for t in tracks),
                         "words": tap["words"] == [get(w) for w in (S.INIT, S.CLOCK, S.SEEN, S.FADE)]})

        def frame_of(b):
            f = base_frame(sound, machines, t0=kind(0, b) if 0 in tracks else 0, trigger=False,
                           overrides=smear_words(tracks[0]) if 0 in tracks else None)
            for t, kn in tracks.items():
                f.header(FR.MACHINE, t, kind(t, b))
                f.header(FR.NOTE, t, note)
                for slot, w in smear_words(kn).items():
                    f.param(t, slot, w)
                if b in trigs.get(t, ()):
                    f.trigger(t, masks=(34,))
            return f.to_bytes()
        r = run_blocks(init, frame_of, n, extra_hooks={m3.DISPATCH: dispatch, dsp.SMEAR_SW: entry, dsp.PING_SW: after})

        def peak(t, lo=0, hi=None):
            return max((abs(V.bits_f32(x)) for row in rows[lo:hi] for x in row["got"][t][0]), default=0.0)
        flat = [x for row in rows for t in tracks for x in row["got"][t][0]]
        return {"ok": r["ok"], "blocks": len(rows), "first mismatch": tap.get("first"), "mismatches": sum(row["bad"] for row in rows), "words": all(row["words"] for row in rows),
                "finite": all(math.isfinite(V.bits_f32(x)) for x in flat), "peak": peak, "rows": rows,
                "shifted": sum(rows[k]["got"] != rows[k - 1]["got"] for k in range(1, len(rows)))}

    def exact(v, n=blocks):
        return v["ok"] and v["blocks"] == n and v["mismatches"] == 0 and v["words"] and v["finite"]
    checks = {}

    def tracks_of(v):
        return list(v["rows"][0]["got"]) if v["rows"] else []

    def put(name, v, ok, **more):
        nums[name] = {k: x for k, x in v.items() if k not in ("rows", "peak")} | {"peaks": [round(v["peak"](t), 4) for t in tracks_of(v)]} | more
        checks[name] = bool(ok)
        print(f"    smear {name}: {nums[name]}", flush=True)
    v = go({0: dict(BLND=0, SPD=80)}, {0: (1,)})
    put("PLAY alone: bit-exact, sounding; the block before never passes for it", v, exact(v) and v["peak"](0) > 1e-2 and v["shifted"] > blocks // 2,
        peak0=v["peak"](0))
    v = go({0: dict(BLND=64, SPD=90), 1: dict(BLND=127, DENS=127, OVLP=127, SPRY=60, PRND=40)}, {0: (1,), 1: (2,)})
    put("PLAY with grains, and dense grains, on two tracks: bit-exact, both sounding", v,
        exact(v) and v["peak"](0) > 1e-2 and v["peak"](1) > 1e-2, peaks=(v["peak"](0), v["peak"](1)))
    v = go({0: dict(BLND=20, FRZ=127, DENS=127, OVLP=100), 1: dict(BLND=20, SPD=100)}, {0: (1,), 1: (2,)})
    put("FRZ beside a voice playing on: bit-exact, both sounding", v, exact(v) and v["peak"](0) > 1e-3 and v["peak"](1) > 1e-2)
    v = go({0: dict(BLND=0, TUNE=0x4280)}, {0: (1,)}, note=0x4300)
    tr = V.bits_f32(v["rows"][-1]["got"][0][2][SG.MB_TR]) / V.bits_f32(v["rows"][-1]["got"][0][2][SG.MB_RATE])
    put("note 67 and TUNE +2.50: the pitch is 2^(9.5 / 12)", v, exact(v) and abs(tr / 2 ** (9.5 / 12) - 1) < 5e-4, ratio=tr)
    v = go({0: dict(BLND=0, SPD=80, SAMP=41, LEV=100)}, {0: (1,)}, stereo=True)
    w = go({0: dict(BLND=0, SPD=80, SAMP=41, LEV=100)}, {0: (1,)}, stereo="mean")
    if SM.STEREO:
        put("a stereo sample: bit-exact, sounding, and the same to the last bit as its sides' mean stored as a mono one", v,
            exact(v) and exact(w) and [r["got"][0][0] for r in v["rows"]] == [r["got"][0][0] for r in w["rows"]] and v["peak"](0) > 1e-2 and v["rows"][-1]["got"][0][2][SG.MB_FMT] == SM.FMT_I16S, peak0=v["peak"](0))
    else:       # 2027-01-01: a build without stereo refuses format 2, as the sampler does: a stereo sample is silence, never read as mono
        put("a stereo sample in a build without stereo: bit-exact, silence; its sides' mean stored as a mono one sounds (control)", v,
            exact(v) and v["peak"](0) == 0.0 and exact(w) and w["peak"](0) > 1e-2, peak0=v["peak"](0), control_peak0=w["peak"](0))
    v = go({0: dict(BLND=64, SAMP=0)}, {0: (1,)}, n=12)
    put("an empty slot: silence", v, exact(v, 12) and v["peak"](0) == 0.0)
    two = {0: dict(BLND=64), 1: dict(BLND=64)}
    v = go(two, {0: (1,), 1: (20,)}, route=lambda t: 0, n=34)
    w = go(two, {0: (1,), 1: (20,)}, n=34)
    put("two voices of one track: the note before is gone after its fade, the new one sounds; on two tracks both sound (control)", v,
        exact(v, 34) and exact(w, 34) and v["peak"](0, 10, 20) > 1e-3 and v["peak"](0, 21) == 0.0 and v["peak"](1, 21) > 1e-3
        and w["peak"](0, 21) > 1e-3 and w["peak"](1, 21) > 1e-3)
    v = go({0: dict(BLND=64)}, {0: (1,)}, kind=lambda t, b: ONE if 12 <= b < 16 else SPA.SMEAR_TYPE, n=28)
    put("another machine for four blocks: the note does not come back", v, exact(v, 28) and v["peak"](0, 5, 12) > 1e-3 and v["peak"](0, 17) == 0.0)
    # v1.22 (the auditor's F97): a corrupt sample. The guard keeps the track's buffer finite and held, ends the note, and the next
    # note sounds; the control is the same blocks through the same program without the guard.
    dense = dict(BLND=127, DENS=127, OVLP=127, SPRY=60, PRND=40, SAMP=41)
    from dnfw.perc import program as _PPg               # noqa: PLC0415
    v = go({0: dense}, {0: (1, 24)}, n=40, poison={"word": 0x7FC00000, "clean": 20})
    put("dense grains on NaN words: bit-exact, finite; the note struck once the words are clean sounds", v,
        exact(v, 40) and v["peak"](0, 24) > 1e-2)
    checks["its control (no guard) is not finite"] = any(math.isinf(row["bare"]) for row in v["rows"])
    v = go({0: dict(BLND=0, SPD=80, SAMP=41)}, {0: (1,)}, n=16, poison={"word": 0x7FC00000, "clean": 8})
    put("PLAY on NaN words: bit-exact, finite, and the note ends (it does not start over on the same words)", v,
        exact(v, 16) and v["peak"](0, 4) == 0.0)
    checks["PLAY's control (no guard) is not finite"] = any(math.isinf(row["bare"]) for row in v["rows"])
    v = go({0: dict(BLND=0, SPD=80, SAMP=41)}, {0: (1,)}, n=12, poison={"word": 0x7149F2CA, "clean": 99})      # 1e30
    put("PLAY on words of 1e30: bit-exact, held to OUT_LIMIT", v, exact(v, 12) and v["peak"](0) <= _PPg.OUT_LIMIT)
    checks["its control (no guard) passes them on"] = max(row["bare"] for row in v["rows"]) > 1e20
    # F98: the states DDR kept over a restart
    from dnfw.smear import program as SPR               # noqa: PLC0415
    old = [SPR.STATE_MAGIC] + [0x7FC00000] * (S.V.STATE_WORDS - 1)
    clean = {k: x for k, x in dense.items() if k != "SAMP"}      # (the bench's own sound)
    v = go({0: clean}, {0: (2,)}, n=16, poison={"state": old, "poweron": True})
    w = go({0: clean}, {0: (2,)}, n=2, poison={"state": old})
    put("states kept over a restart: the power-on block clears all sixteen, the first note sounds", v,
        exact(v, 16) and v["rows"][0]["magics"] == [0] * 16 and v["peak"](0) > 1e-2)
    checks["the control (no power-on block) leaves them"] = w["rows"][0]["magics"][1:] == [SPR.STATE_MAGIC] * 15
    if dk is not None:
        g = _smear_crowd(dk, stock, sound, machines)
        nums["crowd"] = g
        print(f"    smear crowd: {g}", flush=True)
        b_, c_ = g["build"], g["control"]
        checks["its densest grains beside four TRX-CY and four ringing samples: left out one block at most, no sample ended, our voices "
               "within LIMIT"] = (len(b_["smear"]["left out"]) <= 1 and b_["smear"]["sounding"] and b_["past LIMIT"] <= 0
                                  and not b_["ended"] and b_["samples left out"] == 0)
        checks["the control (its cost not held back from PERC) leaves it out three blocks at least"] = len(c_["smear"]["left out"]) >= 3
    return {"ok": all(checks.values()), "checks": checks, "numbers": nums}


def step_sthand(init, sound, machines, new=20, blocks=60) -> dict:
    """v1.23 (Q-D-64, a tester's stereo chord, stereo on every other pass): four stereo ONESHOT notes on voices 0..3 hold the four
    slots; at block NEW they are released and four other voices are struck, as a looped chord whose trig is as long as its pattern
    does. The new notes play the mix at first; as the chain silences the old ones their slots are given back, and every new note
    must have its two sides within 24 blocks (16 ms) and keep them; no more than four slots ever in use. The block a voice takes its slot:
    the mean of its two sides is the mix the control plays there (to 1e-4 of full scale: the reader rounds to 16 bits), and the first sample's sides stand at
    most 1/16 of the block's widest apart (a fade, not a step). Every L block exact to the model. The control: the same build
    with the mark wiped every block (ST.STOW 0: v1.22's rule) gives none of them a slot; and the released notes' slots are held."""
    one, ssw = SM.TYPE_OF["ONESHOT"], smp_words({SM.SAMP_REC: 5})

    def fb(b):
        f = base_frame(sound, machines, t0=one, overrides=ssw, trigger=False)
        for t in range(8):
            if t:
                f.header(FR.MACHINE, t, one)
                f.sound(t, machines.get(one, {}))
                for s, x in ssw.items():
                    f.param(t, s, x)
            f.header(FR.NOTE, t, 0x3C00 + 0x400 * (t % 4))
            f.param(t, 85, 0)                                     # AMP REL 0
            if b == (1 if t < 4 else new):
                f.trigger(t, masks=(34, 38))
            elif t < 4 and b == new:
                f.trigger(t, masks=(36, 40))
        return f.to_bytes()

    def go(wipe):
        rows, done = [], []

        def poke(r):
            if not done:
                pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
                at = dsp.SMP_POOL_DDR + 0x100000
                for k, x in enumerate(pcm):
                    m2.poke(r.state, at + 4 * k, (x & 0xFFFF) | (pcm[(k + len(pcm) // 4) % len(pcm)] & 0xFFFF) << 16)
                rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
                for k, w in enumerate((at, len(pcm), rate, SM.FMT_I16S)):
                    m2.poke(r.state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
                m2.poke(r.state, dsp.SMP_POOL_DDR + 4, 5)
                done.append(1)

        def smp(r):
            if wipe:
                m2.poke(r.state, ST.STOW, 0)

        def after(r):
            own = {m2.word(r.state, ST.VOICE + 4 * s): s for s in range(ST.SLOTS) if m2.word(r.state, ST.laddr(s, 0))}
            rows.append({"any": m2.word(r.state, ST.ANY) or 0, "own": sorted(own),
                         "L": {t: m2.floats(r.state, m2.word(r.state, V.TRACK_BUFFERS + 4 * t), BLOCK) for t in range(4, 8)},
                         "R": {t: m2.floats(r.state, ST.RBLK + 4 * BLOCK * s, BLOCK) for t, s in own.items()}})
        run = run_blocks(init, fb, blocks, extra_hooks={dsp.PERC_SW: poke, dsp.SMP_SW: smp, dsp.PING_SW: after})
        return run, rows
    (rb, b), (rc, c) = go(False), go(True)
    n, off, _st = smp_exact(rb)
    first = {t: next((k for k in range(new, len(b)) if t in b[k]["own"]), None) for t in range(4, 8)}
    nums = {"slots held as the chord changes": b[new - 1]["own"], "first block with a slot": first, "control": sorted({t for x in c[new:] for t in x["own"]}),
            "voice blocks": n, "not exact": off}
    fade = []
    for t, k in first.items():
        if k is None:
            continue
        lo, r, mix = b[k]["L"][t], b[k]["R"][t], c[k]["L"][t]
        wide = max(abs(x - y) for x, y in zip(lo, r))
        fade.append((max(abs((x + y) / 2 - z) for x, y, z in zip(lo, r, mix)), abs(lo[0] - r[0]), wide, max(abs(z) for z in mix)))
    nums["mean from the mix, first gap, widest gap, mix peak"] = [[float(f"{x:.3g}") for x in f] for f in fade]
    checks = {"both runs whole": rb["ok"] and rc["ok"], "the first chord holds the four slots": b[new - 1]["own"] == [0, 1, 2, 3],
              "every note of the next chord has its two sides within 24 blocks (16 ms)": all(k is not None and k <= new + 24 for k in first.values()),
              "and keeps them": all(t in x["own"] for t, k in first.items() if k is not None for x in b[k:]),
              "never more than four": all(x["any"] <= ST.SLOTS and x["any"] == len(x["own"]) for x in b),
              "a slot taken in mid note fades from the mix it played (no step)": len(fade) == 4 and all(
                  p > 1e-3 and w > 1e-3 and m < 1e-4 and g <= w / 16 for m, g, w, p in fade),
              "every L block exact to the model": n > 0 and off == 0,
              "the control (the mark wiped, as v1.22) gives none of them a slot": nums["control"] == [0, 1, 2, 3]}
    return {"ok": all(checks.values()), "checks": checks, "numbers": nums}


def step_strec(init, sound, machines) -> dict:
    """2026-12-26 (the owner: "we should have stereo implemented in sample recording, and resampling/flex recording as well"):
    CHAN STEREO. Two different sines poked as the source's left and right at every block's dispatch; RECORD NOW, STOP; the take
    read back from the DDR and, for a take played, the voice's own two sides. Checked: every frame of both sides exact, from IN,
    MAIN and a track, into a slot (format 2) and a FLEX buffer (its entry marked); nothing written past the take's end or past the
    room given; a take keeps the kind it began as when CHAN is turned under it; it plays with its two sides apart. Negative
    control: the same judge on a mono take (CHAN L+R) refuses it; and that take is the mean of the two sides, as before."""
    import math as _m
    from dnfw.sampler import stereo as ST               # noqa: PLC0415
    ONE, P0 = SM.TYPE_OF["ONESHOT"], dsp.SMP_POOL_DDR
    cmd_at, n, play = P0 + SM.CMD_OFFSET, 12, 5
    left = [0.5 * _m.sin(2 * _m.pi * 330 * k / 48000) for k in range(32 * n)]
    right = [0.3 * _m.sin(2 * _m.pi * 770 * k / 48000 + 1) for k in range(32 * n)]
    guard, nums = 0x5A5A5A5A, {}

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def i16(x):
        return max(-32768, min(32767, int(min(0.999969, max(-1.0, x)) * 32768.0)))

    def s16(h):
        return h - 65536 if h >= 32768 else h

    def go(src, dest, chan=SM.CHAN_STEREO, turn=None, playing=False, frames=SM.REC_FRAMES, place=0x100, gain=0):
        at_block, sides = [0], []
        addr, scale = {0: (SM.IN_BUF, 1.0), 1: (SM.MAIN_TAP, 1.0)}.get(src, (SM.TRK_BUF + SM.TRK_STRIDE * (src - 2), SM.TRK_GAIN))
        fb = 4 if chan == SM.CHAN_STEREO else 2
        # (rooms are given in 512-byte steps, link.c smp_rec_place and rectrig.c rt_poll; the DSP records whole blocks,
        # 64 or 128 bytes, so a length between them runs on to its block's end, never past the room)
        past = P0 + SM.REC_OFFSET + 512 * place + (fb * 32 * n if frames > 32 * n else (fb * frames + 511) & ~511)

        def command(r, seq, cmd, ch):
            for k, w in enumerate((seq, cmd, src, ch | place << 8 | gain << 24, 4 << 16, dest << 24 | frames)):
                m2.poke(r.state, cmd_at + 4 * k, w)

        def dispatch(r):
            b = at_block[0]
            at_block[0] += 1
            if b == 0:
                for k in range(-2, 64):                 # (from the take's last word: written, so the guard can fail)
                    m2.poke(r.state, past + 4 * k, guard)
                command(r, 7, SM.CMD_NOW, chan)
                m2.poke(r.state, P0, SM.POOL_MAGIC)
                m2.poke(r.state, P0 + 4, 127)
            if turn is not None and b == 5:
                command(r, 8, SM.CMD_MONITOR, turn)
            if b == n:
                command(r, 9, SM.CMD_STOP, chan if turn is None else turn)
            for k in range(32):
                for o, sig in ((0, left), (0x80, right)):
                    m2.poke(r.state, addr + o + 4 * k, bits(sig[32 * b + k] * scale if b < n else 0.0))

        def post(r):
            sides.append([struct.unpack("<f", struct.pack("<I", m2.word(r.state, ST.TRACK_BUF + 4 * i) or 0))[0] for i in range(64)])
        samp = SM.BUF_SAMP0 + dest - SM.BUF_SLOT0 if dest >= SM.BUF_SLOT0 else dest + 1

        def frame_of(b):
            return base_frame(sound, machines, t0=ONE, trigger=playing and b == n + 1,
                              overrides=smp_words({SM.SAMP_REC: samp if b >= n else 1})).to_bytes()
        r = run_blocks(init, frame_of, n + (play if playing else 1), extra_hooks={m3.DISPATCH: dispatch, ST.SUM_POST_SITE + 3: post})
        st = r["state"].state

        def w(a):
            return m2.word(st, a) or 0
        if dest >= SM.BUF_SLOT0:
            e = [w(P0 + SM.BUF_DIR + 12 * (dest - SM.BUF_SLOT0) + 4 * k) for k in range(3)]
            two = bool(e[2] & SM.BUF_STEREO)
        else:
            e = [w(P0 + 8 + 16 * dest + 4 * k) for k in range(4)]
            two = e[3] == SM.FMT_I16S
        fr = min(e[1], 32 * n)
        if two:
            ws = [w(e[0] + 4 * k) for k in range(fr)]
            off = max((max(abs(s16(x & 0xFFFF) - i16(a)), abs(s16(x >> 16) - i16(b))) for x, a, b in zip(ws, left, right)), default=None)
        else:
            ws = [w(e[0] + 4 * k) for k in range(fr // 2)]
            off = max((abs(x - i16((a + b) / 2)) for x, a, b in zip([s16(h) for x in ws for h in (x & 0xFFFF, x >> 16)], left, right)), default=None)
        heard = sides[n + 1:]
        return {"ok": r["ok"], "frames": e[1], "stereo": two, "off": off, "past": sum(w(past + 4 * k) != guard for k in range(64)),
                "last_word_written": w(past - 4) != guard, "peak_l": max((abs(x) for t in heard for x in t[:32]), default=0.0),
                "peak_r": max((abs(x) for t in heard for x in t[32:]), default=0.0), "same_sides": all(t[:32] == t[32:] for t in heard)}

    def whole(v):                                       # a take of both sides, exact, within its place
        return v["ok"] and v["stereo"] and v["frames"] == 32 * n and v["off"] is not None and v["off"] <= 1 and v["past"] == 0 and v["last_word_written"]

    def mono(v):
        return v["ok"] and not v["stereo"] and v["frames"] == 32 * n and v["off"] is not None and v["off"] <= 1 and v["past"] == 0 and v["last_word_written"]

    def apart(v):                                       # heard, its two sides apart (0.5 and 0.3 recorded)
        return v["peak_l"] > 0.01 and v["peak_r"] > 0.01 and not v["same_sides"]
    S, L, B0 = SM.CHAN_STEREO, 0, SM.BUF_SLOT0
    for name, kw in (("IN slot", dict(src=0, dest=40, playing=True)), ("MAIN buffer", dict(src=1, dest=B0 + 1, playing=True, gain=25)),
                     ("TRK6 slot", dict(src=7, dest=41)), ("IN buffer", dict(src=0, dest=B0, playing=True)),
                     ("to L+R under it", dict(src=0, dest=43, turn=L)), ("to STEREO under it", dict(src=0, dest=43, chan=L, turn=S)),
                     ("room for 200", dict(src=0, dest=44, frames=200)), ("mono slot", dict(src=0, dest=40, chan=L, playing=True)),
                     ("mono buffer", dict(src=0, dest=B0, chan=L, playing=True))):
        nums[name] = go(**kw)
        gc.collect()
    room = nums["room for 200"]
    checks = {
        "CHAN STEREO: both sides of IN, MAIN and a track recorded exactly (within one step of 16 bits), into a slot (format 2) and a FLEX buffer":
            all(whole(nums[k]) for k in ("IN slot", "MAIN buffer", "TRK6 slot", "IN buffer")),
        "a stereo take plays with its two sides apart, from a slot and from a buffer": all(apart(nums[k]) for k in ("IN slot", "MAIN buffer", "IN buffer")),
        "CHAN turned while a take runs: the take keeps the kind it began as": whole(nums["to L+R under it"]) and mono(nums["to STEREO under it"]),
        "a stereo take of 200 frames ends with its block (224), nothing past the 512-byte room it was given":
            room["ok"] and room["stereo"] and room["frames"] == 224 and room["past"] == 0 and room["off"] <= 1,
        "negative control: CHAN L+R is refused by the same judge, and is the mean of the sides, as before":
            all(mono(nums[k]) and not whole(nums[k]) and nums[k]["same_sides"] and nums[k]["peak_l"] > 0.01 for k in ("mono slot", "mono buffer")),
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": nums}


# -- step 3e: the fast link (v0.16, docs/sampler.md) -------------------------------------------------

def step_reserve(warm, sound, machines, dk=None, snap=None, m2mach=None, stock=None, blocks=26) -> dict:
    """v0.91 (a tester: PERC muted while a ONESHOT track played chords): PERC on track 0, ONESHOT on tracks
    1..12; at PERC's entry each block, N of the ONESHOT voices sounding (their ON word) at a measured cost
    of 20,000 cycles, no new notes. The real perc_limit's RESERVE and LIMIT_PERC, read after the block:
    each ringing voice holds its last cost x 1.25 (25,000), not FLOOR's 60,000; the cap still 3/4 of
    LIMIT. Then one voice struck this block: max(x 1.5, SMP_FLOOR).
    Audit trial AN (F77): and each voice's guard and wrappers (SMP_WRAP_RES), and the sample part's entry once
    (SMP_ENTRY_RES). The scene: four looping stereo ONESHOT notes (the pool's fifth slot) struck at block 3, twelve
    TRX-CY struck every 4 blocks (PERC over its limit, its voices left out), the runner's clock with real start
    times. No stereo note may be ended in BLOCKS blocks, and no frame lost. The control: the two terms 0, as before
    trial AN (a same-length swap of two constants), ends one at least."""
    from dnfw.perc import guard as G           # noqa: PLC0415
    from dnfw.sampler import machines as SMm   # noqa: PLC0415
    from dnfw.sampler.program import V as SV   # noqa: PLC0415
    one = SMm.TYPE_OF["ONESHOT"]
    rows, checks = {}, {}

    def case(n, cost, struck=False):
        def at_perc(r):
            for t in range(1, 13):
                on = 1 if t <= n else 0
                m2.poke(r.state, dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + SV["on"], on)
                m2.poke(r.state, G.COST_SMP + 4 * t, cost)
        fr = lambda b: base_frame(sound, machines, t0=5, others={t: one for t in range(1, 13)},  # noqa: E731
                                  trigger=struck, trigger_others=struck).to_bytes()
        rr = run_blocks(warm(), fr, 3, extra_hooks={dsp.PERC_SW: at_perc})
        st = rr["state"].state if rr.get("state") is not None else None
        res, lim, lp = ((m2.word(st, G.RESERVE), m2.word(st, G.LIMIT), m2.word(st, G.LIMIT_PERC))
                        if st is not None else (None, None, None))
        return {"ok": bool(rr["ok"]), "reserve": res, "limit": lim, "limit_perc": lp}
    for n in (4, 8, 12):
        r = case(n, 20_000)
        cap = (r["limit"] or 0) // 2 + (r["limit"] or 0) // 4
        # (audit pass 34: RESERVE itself is not capped, only what LIMIT_PERC takes of it; 12 x 25,000 was the cap exactly)
        want = n * (max(20_000 + 20_000 // 4, G.SMP_IDLE_FLOOR) + G.SMP_WRAP_RES) + G.SMP_ENTRY_RES
        rows[f"{n} ringing"] = {**r, "want": want}
        checks[f"{n} ONESHOT voices ringing at 20,000: RESERVE {want:,} (x 1.25 each, their wrappers, the entry), LIMIT_PERC = "
               f"LIMIT - it (at most 3/4 of LIMIT)"] = (
            r["ok"] and r["reserve"] == want and r["limit_perc"] == r["limit"] - min(want, cap))
        print(f"    reserve {n}: {rows[f'{n} ringing']}", flush=True)
    r = case(4, 5_000)
    want = 4 * (G.SMP_IDLE_FLOOR + G.SMP_WRAP_RES) + G.SMP_ENTRY_RES
    rows["4 ringing, cheap"] = {**r, "want": want}
    checks["4 cheap voices ringing: each at SMP_IDLE_FLOOR"] = r["ok"] and r["reserve"] == want
    print(f"    reserve cheap: {rows['4 ringing, cheap']}", flush=True)
    if dk is not None:
        ring = _reserve_ring(dk, snap, m2mach, stock, sound, machines, blocks)
        rows["ring"] = ring
        if not SM.STEREO:                       # four mono notes in their place: none may end
            checks[f"without stereo: four looping mono notes beside twelve TRX-CY: none ended in {blocks} blocks, no frame lost"] = (
                not ring["build"]["ended"] and ring["build"]["lost"] == 0 and ring["build"]["on_from_strike"] > 0)
        else:
            b_, c_ = ring["build"], ring["control"]
            checks[f"audit F77: four looping stereo notes beside twelve TRX-CY over PERC's limit: none ended in {blocks} blocks, "
                   f"no frame lost"] = not b_["ended"] and b_["lost"] == 0 and b_["perc_left_out"] > 0
            checks["the control (trial AP undone: the two terms 0, the floor 12,000) ends one at least"] = bool(c_["ended"])
        print(f"    reserve ring: {ring}", flush=True)
    return {"ok": all(checks.values()), "checks": checks, "numbers": rows}


def _reserve_ring(dk, snap, m2mach, stock, sound, machines, blocks) -> dict:
    """audit pass 34 (F77), for step_reserve: the scene of scripts/audit_late_stereo.py --loop --perc 12 --struck-at 3, on
    time. Per run: the stereo tracks ended (the block each one's ON word is first 0 after its strike), the PERC voice-blocks
    left out, frames lost"""
    import audit_late_guard as LG
    from dnfw.perc import guard as G
    from dnfw.sampler.program import V as SV
    work = pathlib.Path(tempfile.mkdtemp(dir=OUT))
    ins = lambda line: sharc_object.load_bytes(m3._selas_line(line, work)[0])     # noqa: E731
    # the two terms, each with the instruction after it (R11 = 0xfa0 is in the object three times): selas gives a 16-bit
    # immediate, 0 among them, 4 bytes; the lengths are asserted
    swap = {ins(f"R12 = {G.SMP_WRAP_RES:#x};") + ins("R13 = R13 + R12;"): ins("R12 = 0x0;") + ins("R13 = R13 + R12;"),
            ins(f"R11 = {G.SMP_ENTRY_RES:#x};") + ins("R10 = PASS R10;"): ins("R11 = 0x0;") + ins("R10 = PASS R10;")}
    # (2026-12-26, trial AP: its floor of 8,000 fixes the scene by itself, so the control puts the 12,000 back too: PERC's
    # reserve, and the samples' own admission, each the one such load in its object)
    # (audit pass 35, F80: and the stereo voices' own floor, perc.program's second load of it (`R8 =`, their admission
    # max(cost - EX_SLACK, floor) and their reserve max(cost x 17/16, floor)): left at 8,000, the control at 8 TRX-CY ended none)
    floors = [("perc", ins(f"R12 = {G.SMP_IDLE_FLOOR:#x};"), ins("R12 = 0x2ee0;")), ("perc", ins(f"R8 = {G.SMP_IDLE_FLOOR:#x};"), ins("R8 = 0x2ee0;")),
              ("smp", ins(f"R10 = {G.SMP_IDLE_FLOOR:#x};"), ins("R10 = 0x2ee0;"))]
    assert all(len(x) == len(y) for _n, x, y in floors)
    assert all(len(x) == len(y) for x, y in swap.items()), "the F77 control changes an instruction's length"
    EC_ = LG.EC
    one, trx, strike = SM.TYPE_OF["ONESHOT"], EC_.perc("TRX-CY"), 3
    ssw = smp_words({SM.SAMP_REC: 5, SM.PLAY_REC: 64})
    # (audit pass 35, F80: F77's own scene had 8 TRX-CY, the control ending track 4 at block 9. 2026-12-28, v1.21: TRX-CY is lighter
    # (6,878 instructions a block, 7,070) and at 8 the control ended none; at 10 it ends one, at 12 two, the build none at any)
    nst, nperc = 4, 12

    def fb(b):
        f = base_frame(sound, machines, t0=one, overrides=ssw, trigger=b == strike)
        for t in range(1, 16):
            typ, w = (one, ssw) if t < nst else (EC_.words_of(trx) if t < nst + nperc else (4, {}))
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
            f.header(FR.NOTE, t, 0x3C00 if t < nst else EC_.NOTES[t % 4])
            if (t < nst and b == strike) or (nst <= t < nst + nperc and b % 4 == 1):
                f.trigger(t)
        return f.to_bytes()

    def stereo_pool(state):          # the pool's fifth slot: BEAT on the left, the same a quarter later on the right
        pcm = [max(-32767, min(32767, round(x * 32767))) for x in SL.test_samples()[3]]
        at_ = dsp.SMP_POOL_DDR + 0x100000
        for k, x in enumerate(pcm if SM.STEREO else pcm[:-1:2]):     # (a mono sample: two frames a word)
            y = pcm[(k + len(pcm) // 4) % len(pcm)] if SM.STEREO else pcm[2 * k + 1]
            m2.poke(state, at_ + 4 * k, (x & 0xFFFF) | (y & 0xFFFF) << 16)
        rate = struct.unpack("<I", struct.pack("<f", SL.test_rates()[3]))[0]
        for k, w in enumerate((at_, len(pcm) & ~1, rate, SM.FMT_I16S if SM.STEREO else SM.FMT_I16)):
            m2.poke(state, dsp.SMP_POOL_DDR + 8 + 16 * 4 + 4 * k, w)
        m2.poke(state, dsp.SMP_POOL_DDR + 4, 5)
    real, real_call = dsp.objects, m4.unpack_call
    counts, undo = _count_memory()
    got = {}
    try:
        for label in ("build", "control") if SM.STEREO else ("build",):
            if label == "control":
                def zero():
                    o = dict(real())
                    for (a_, z_), n_ in zip(swap.items(), (1, 1), strict=True):     # (SMEAR's has its own term since trial AQ)
                        assert o["perc"].count(a_) == n_, "trial AN's terms are not in the PERC object, the wrappers' once and the entry's once"
                        o["perc"] = o["perc"].replace(a_, z_)
                    for n_, a_, z_ in floors:
                        assert o[n_].count(a_) == 1, f"the samples' floor is not in the {n_} object once"
                        o[n_] = o[n_].replace(a_, z_)
                    return o
                dsp.objects = zero
            try:
                img = Image(dk, dsp.section7(stock))
            finally:
                dsp.objects = real
            init = init_on(snap, m2mach, img, warm=True)
            init._cache = {}
            stereo_pool(init.state)
            seen, last = [], []

            def on_words(st):
                return [m2.word(st, dsp.SMP_STATE_DM + dsp.SMP_STATE_STRIDE * t + 4 * SV["on"]) or 0 for t in range(nst)]

            def call(state, frame, i7=None):
                if last:
                    seen.append(on_words(getattr(state, "state", state)))
                r_ = real_call(state, frame, i7=i7)
                last[:] = [r_]
                return r_
            m4.unpack_call = call
            try:
                rows = LG.run(init, fb, blocks, counts, 0.0, False)
            finally:
                m4.unpack_call = real_call
            seen.append(on_words(last[0].state))
            ended = {}
            for b in range(strike + 1, blocks):
                for t, on in enumerate(seen[b]):
                    if not on and t not in ended:
                        ended[t] = b
            got[label] = {"ended": ended, "perc_left_out": rows[-1]["skips"] - rows[strike + 1]["skips"],
                          "lost": rows[-1]["lost"], "on_from_strike": sum(all(x) for x in seen[strike + 1:])}
            del init, img, seen, last
            gc.collect()
    finally:
        undo()
        m4.unpack_call = real_call
    return got


PLATE_FRAME_PRE = 2586                 # the frame's FX slot: the reverb's PRE, DEC, FREQ, GAIN words (v0.91)
PLATE_IN_BUF, PLATE_OUT_L, PLATE_OUT_R = 0x80058778, 0x800587F8, 0x80058878


def plate_frame(sound, machines, words) -> bytes:
    """v0.91: an idle frame (no trigger) with the reverb's PRE, DEC, FREQ and GAIN words"""
    f = bytearray(base_frame(sound, machines, t0=0).to_bytes())
    for k, w_ in enumerate(words):
        f[PLATE_FRAME_PRE + 2 * k:PLATE_FRAME_PRE + 2 * k + 2] = int(w_).to_bytes(2, "little")
    return bytes(f)


def step_plate(warm, sound, machines, stock_warm=None) -> dict:
    """v0.91 (the owner, 2026-12-06: the master plate reverb): the stock FX function jumps to wr_plt in the stock
    reverb core's place. Its input (the stock input stage's 32 samples) is noise poked at wr_plt's entry; its 64
    outputs, read where the FX function resumes (sw 0xb83715), against dnfw.plate.live.Verb fed the same, bit for
    bit, every block. Each case starts a fresh instance (its state's magic cleared at the first entry, as the
    power-on's zeros do), so the model starts fresh too: its lines' clearing, then three settings, the controls
    moving, the longest pre-delay; silence in gives silence out; a negative control (the model with PRE one step
    longer is told apart); wr_plt runs exactly once a block."""
    import numpy as np                           # noqa: PLC0415
    from dnfw.plate import live as PLV         # noqa: PLC0415
    res = {}

    def case(name, words_of, x_of, n, need_sound=True, skew=None):
        got, seen = [], []

        def at_in(r):
            if not seen:
                m2.poke(r.state, dsp.PLATE_DDR, 0)          # a fresh instance, as at power-on
            x = x_of(len(seen))
            seen.append(x)
            for i in range(32):
                m2.poke(r.state, PLATE_IN_BUF + 4 * i, int(np.float32(x[i]).view(np.uint32)))

        def at_out(r):
            if seen and len(got) < len(seen):
                got.append((np.array([m2.word(r.state, PLATE_OUT_L + 4 * i) for i in range(32)], np.uint32),
                            np.array([m2.word(r.state, PLATE_OUT_R + 4 * i) for i in range(32)], np.uint32)))
        rr = run_blocks(warm(), lambda b: plate_frame(sound, machines, words_of(b)), n,
                        extra_hooks={dsp.PLATE_SW: at_in, dsp.PLATE_RESUME_SW: at_out})
        v = PLV.Verb()
        bad, peak = None, 0.0
        for b, (gl, gr) in enumerate(got):
            w_ = words_of(b)
            if skew:
                w_ = skew(w_)
            wl, wr = v.block(w_, seen[b])
            peak = max(peak, float(np.max(np.abs(wl))))
            if bad is None and not (np.array_equal(gl, wl.view(np.uint32)) and np.array_equal(gr, wr.view(np.uint32))):
                bad = b
        ok = bool(rr["ok"] and len(got) == n and len(seen) == n and bad is None and ((peak > 1e-4) == need_sound))
        res[name] = {"ok": ok, "blocks": len(got), "calls": len(seen), "first_mismatch": bad, "peak": peak,
                     "halt": rr.get("halt")}
        print(f"    plate {name}: {res[name]}", flush=True)
        return res[name]

    def noise(seed):
        rs = np.random.RandomState(seed)
        return lambda b: (rs.randn(32) * 0.3).astype(np.float32)
    zero = lambda b: np.zeros(32, np.float32)          # noqa: E731
    r_sil = case("silence in, the controls at 0: silence out", lambda b: (0, 0, 0, 0), zero, 30, need_sound=False)
    r1 = case("noise, PRE 0, DEC 0x6000, FREQ and GAIN mid", lambda b: (0, 0x6000, 0x4000, 0x4000), noise(1), 70)
    r2 = case("noise, everything at 0x7f00 (the longest pre-delay)", lambda b: (0x7F00,) * 4, noise(2), 40, need_sound=False)
    r3 = case("noise, the controls moving",
              lambda b: tuple((b * 0x0700 * (j + 1)) % 0x7F00 for j in range(4)) if b < 60 else (0, 0x7000, 0x7000, 0x7000),
              noise(3), 70)
    neg = case("negative control: the model with PRE one step longer", lambda b: (0, 0x6000, 0x4000, 0x4000), noise(4), 60,
               skew=lambda w_: (w_[0] + 0x100, w_[1], w_[2], w_[3]))
    # the cost: from the call site (sw 0xb8370c) to where the FX function goes on (0xb83715), the plate's
    # block against the stock core's, the same frames (instructions, and memory accesses by region; the
    # cost model's estimate = instructions + 4 x L2 + 10 x DDR, docs/dsp-cost.md). Written to the report.
    cost = {}

    def measure(name, init_fn, words):
        counts, undo = _count_memory()
        acc = {"n": 0, "ins": 0}

        def at_site(r):
            acc["a"] = r.steps_n
            counts["on"] = True

        def at_back(r):
            if "a" in acc:
                acc["ins"] += r.steps_n - acc.pop("a")
                acc["n"] += 1
            counts["on"] = False
        try:
            for k in ("L1", "L2", "DDR"):
                counts[k] = 0
            rr = run_blocks(init_fn(), lambda b: plate_frame(sound, machines, words), 40,
                            extra_hooks={dsp.PLATE_SITE_SW: at_site, dsp.PLATE_RESUME_SW: at_back})
        finally:
            undo()
        n = max(1, acc["n"])
        row = {"ok": bool(rr["ok"]) and acc["n"] > 0, "blocks": acc["n"], "instructions": acc["ins"] // n,
               **{k: counts[k] // n for k in ("L1", "L2", "DDR")}}
        row["estimate"] = row["instructions"] + 4 * row["L2"] + 10 * row["DDR"]
        cost[name] = row
        print(f"    plate cost {name}: {row}", flush=True)
    measure("plate, DEC 0x6000", warm, (0, 0x6000, 0x4000, 0x4000))
    if stock_warm is not None:
        measure("stock core, the same frames", stock_warm, (0, 0x6000, 0x4000, 0x4000))
    res["cost"] = cost
    checks = {"silence in, the controls at 0: silence out, every block": r_sil["ok"],
              "the cost measured, a block of the plate's (and the stock core's)": all(v["ok"] for v in cost.values()),
              "noise through the plate: bit-exact to the model, every block": r1["ok"],
              "the longest pre-delay: bit-exact": r2["ok"],
              "the controls moving: bit-exact": r3["ok"],
              "the comparison tells a wrong program apart (negative control)": neg["first_mismatch"] is not None,
              "wr_plt runs once a block": all(v_["calls"] == v_["blocks"] for k_, v_ in res.items() if k_ != "cost")}
    return {"ok": all(checks.values()), "checks": checks, "numbers": res}


def step_pvmix(snap, m2mach, m5: Image, stock: Image) -> dict:
    """v0.25: the driver's call of 0x1c9d3f, run from its site (sw 0x1c9fd2) until it is
    back in the driver after the call (sw 0x1c9fdb), on the stock image and on the build: with no preview the two are identical in
    every register and every word written; with one, the build is exactly stock run on the
    block the model mixes (dnfw.sampler.program.pvmix: each of the 32 frames added on L
    and R), every register and every word, but the preview's own words; it ends after the
    words it has."""
    L = SL.layout()
    C = L.C
    REC_AT = dsp.SMP_POOL_DDR + SM.REC_OFFSET + 0x4000
    pairs = [((k * 1237) & 0xFFFF) | (((k * 7919 + 3) & 0xFFFF) << 16) for k in range(40)]
    regs = {f"R{k}": 0x01010101 * (k + 1) for k in range(16)}
    regs.update({"I1": 0x2DF000, "R2": 0x00C0FFEE})

    mix_in = [struct.unpack("<I", struct.pack("<f", 0.01 * k - 0.3))[0] for k in range(64)]

    # v0.59 MON: the input block, and (mon, rsrc, rst) as the recorder leaves them
    in_blk = [struct.unpack("<I", struct.pack("<f", 0.003 * k - 0.07))[0] for k in range(64)]

    def poke_mon(put, mon):
        if mon is None:
            return
        on, src, st = mon
        put(SM.REC_MON, on)
        put(C["rsrc"], src)
        put(C["rst"], st)
        for k in range(64):
            put(SM.IN_BUF + 4 * k, in_blk[k])

    def poke_step(put, words_left, step, pos=0, fr=0, st=False):
        """v0.85: the stepped preview's window as CMD_PREVIEW leaves it (step None: word for word,
        the step 1.0 every earlier case has). t9: a stereo slot's frames are its words"""
        put(C["pvstep"], 1 << 16 if step is None else step)
        put(C["pvbase"], REC_AT)
        put(C["pvcnt"], words_left if st else 2 * words_left)
        put(C["pvpos"], pos)
        put(C["pvfr"], fr)

    def run(image, words_left, mix0=mix_in, loop=False, mon=None, step=None, pos=0, fr=0, st=False):
        r = init_on(snap, m2mach, image).fresh_call(dsp.PVMIX_SITE_SW, regs=regs)
        poke_mon(lambda a, v: m2.poke(r.state, a, v), mon)
        if st and "pvw" in C:                   # stereo: a stereo slot's preview (a frame a word)
            m2.poke(r.state, C["pvw"], 32)
        for k in range(64):
            m2.poke(r.state, SM.MIX_BUF + 4 * k, mix0[k])
        for k, w in enumerate(pairs):
            m2.poke(r.state, REC_AT + 4 * k, w)
        m2.poke(r.state, C["pva"], REC_AT)
        m2.poke(r.state, C["pvn"], words_left)
        if loop:                                # v0.30: a looping preview (the slice editor's D)
            m2.poke(r.state, C["pvl0"], REC_AT)
            m2.poke(r.state, C["pvln"], words_left | SP.PV_LOOP)
        if image is not stock:
            poke_step(lambda a_, v_: m2.poke(r.state, a_, v_), words_left, step, pos, fr, st)
        before = dict(r.state.overlay)
        # the call made, back in the driver. The emulator notes a CJUMP's return as the
        # instruction after its delay slots and checks the callee's return against it; the
        # callee returns through the C stack's word (the second push: 0x1c9fda, + 1), which
        # is stock's in both. From wr_pvmix the note is our tail's address, so at the call's
        # target it is set to the one stock's call notes, and the return itself is checked.
        how = fx.run(r, 200000, fx.Fixups(), stop_at=[0x1C9D3F])
        if how[0] == "stop":
            if r.state.call_stack and r.state.call_stack[-1] == dsp.PVMIX_SW + (len(dsp.pvmix_object()) - 6) // 2:
                r.state.call_stack[-1] = 0x1C9FDB
            how = fx.run(r, 200000, fx.Fixups(), stop_at=[0x1C9FDB])
        return r, how, before

    def mix(r):
        return [m2.word(r.state, SM.MIX_BUF + 4 * k) or 0 for k in range(64)]

    def model(words_left, mix0, loop=False, mon=None, step=None, pos=0, fr=0, st=False):
        from dnfw.perc.dsl import Mem
        mem = Mem(lambda a: 0)
        poke_mon(mem.put, mon)
        if st and "pvw" in C:
            mem.put(C["pvw"], 32)
        for k in range(64):
            mem.put(SM.MIX_BUF + 4 * k, mix0[k])
        for k, w in enumerate(pairs):
            mem.put(REC_AT + 4 * k, w)
        mem.put(C["pva"], REC_AT)
        mem.put(C["pvn"], words_left)
        if loop:
            mem.put(C["pvl0"], REC_AT)
            mem.put(C["pvln"], words_left | SP.PV_LOOP)
        poke_step(mem.put, words_left, step, pos, fr, st)
        SP.pvmix_run(L, mem)
        model.pos = (mem.get(C["pvpos"]), mem.get(C["pvfr"]))
        return [mem.get(SM.MIX_BUF + 4 * k) for k in range(64)], mem.get(C["pva"]), mem.get(C["pvn"])

    own = {C[w] for w in ("pva", "pvn", "pvk", "pvs0", "pvs1", "pvs2", "pvs3", "pvs12", "pvs13", "pvsi", "pvsa",
                          "pvl0", "pvln", "pvstep", "pvpos", "pvfr", "pvcnt", "pvbase", *(("pvw",) if "pvw" in C else ()))}
    own |= {SM.MAIN_TAP + 4 * k for k in range(64)}     # v0.37: the MAIN tap is the preview's too
    out, checks = {}, {}
    # v0.59 MON: on, IN, armed (1) / recording (2): the input added; off, MAIN (1), a track (2),
    # idle (0) or done (3): nothing (each its own case, so a MON that ignored any of them fails)
    MON_CASES = (("mon armed", 0, False, (1, 0, 1)), ("mon recording", 5, False, (1, 0, 2)),
                 ("mon off", 0, False, (0, 0, 2)), ("mon MAIN", 0, False, (1, 1, 2)),
                 ("mon TRK1", 0, False, (1, 2, 2)), ("mon idle", 0, False, (1, 0, 0)),
                 ("mon done", 0, False, (1, 0, 3)))
    from dnfw.perc.dsl import f32
    added = [struct.unpack("<I", struct.pack("<f", f32(struct.unpack("<f", struct.pack("<I", a))[0]
                                                            + struct.unpack("<f", struct.pack("<I", b))[0])))[0]
             for a, b in zip(mix_in, in_blk)]
    ST_CASES = (("stereo full", 40, False), ("stereo tail", 5, False), ("stereo loop", 5, True)) if "pvw" in C else ()
    for name, left, loop, *mon in (("none", 0, False), ("full", 40, False), ("tail", 5, False), ("loop", 5, True),
                                   *MON_CASES, *ST_CASES):
        mon = mon[0] if mon else None
        st = name.startswith("stereo")
        want, pva, pvn = model(left, mix_in, loop, mon, st=st)
        if st:                                  # a stereo slot's frame k: its low half to L[k], its high half to R[k]
            def s16(x):
                return x - 0x10000 if x & 0x8000 else x
            exp = list(mix_in)
            for k in range(min(left, 32)):
                for side, half in ((0, pairs[k] & 0xFFFF), (32, pairs[k] >> 16)):
                    a = struct.unpack("<f", struct.pack("<I", mix_in[side + k]))[0]
                    exp[side + k] = struct.unpack("<I", struct.pack("<f", f32(a + f32(s16(half) / 131072.0))))[0]
            if SM.STEREO:
                checks[f"{name}: the model's mix is each frame's L on the L side and R on the R side, a quarter level"] = want == exp
            else:                               # 2027-01-01: no stereo in this build: pvw is not read, set or not
                checks[f"{name}: a build without stereo: pvw at 32 changes nothing, the mix is the mono preview's (and is not "
                       "the stereo one)"] = want == model(left, mix_in, loop, mon)[0] and want != exp
        if mon is not None and left == 0:
            hears = mon[0] == 1 and mon[1] == 0 and mon[2] in (1, 2)
            checks[f"{name}: the model's mix {'is the mix + the input' if hears else 'untouched'}"] = (
                want == (added if hears else mix_in))
        rs, hs, _ = run(stock, 0, want, mon=mon)   # stock, given the mix the preview makes (v0.59: MON's words too)
        rm, hm, _ = run(m5, left, loop=loop, mon=mon, st=st)
        ok = hs[0] == "stop" and hm[0] == "stop"
        same_regs = ok and rm.state.uregs == rs.state.uregs
        diff = sorted(a for a in set(rm.state.overlay) | set(rs.state.overlay)
                      if rm.state.overlay.get(a) != rs.state.overlay.get(a))
        mixr = range(SM.MIX_BUF, SM.MIX_BUF + 256)
        # the overlay holds load (byte) addresses: DM + 0x28000000
        stray = [a for a in diff if not any(o <= a - dsp.LOAD_ALIAS < o + 4 or o <= a < o + 4 for o in own)]
        got = mix(rm)
        checks[f"{name}: both make the call and come back after it"] = ok
        checks[f"{name}: every register as stock's"] = same_regs
        checks[f"{name}: every word written as stock's (given the mixed block), but the preview's own"] = ok and not stray
        checks[f"{name}: the mix as the model's ({min(left, 32 if st and SM.STEREO else 16)} words added)"] = ok and got == want
        tap = [m2.word(rm.state, SM.MAIN_TAP + 4 * k) or 0 for k in range(64)]
        checks[f"{name}: v0.37: the MAIN tap holds the mix as it came, before the preview"] = ok and tap == mix_in
        if left == 0 and mon is None:
            checks["none: the mix untouched"] = ok and got == mix_in
        if loop:                                # v0.30: at its end it starts again
            checks["loop: at its end the preview starts again (pva back at its start, pvn its length)"] = (
                (pva, pvn) == (REC_AT, left))
        checks[f"{name}: pva, pvn moved on as the model's"] = ok and (
            m2.word(rm.state, C["pva"]), m2.word(rm.state, C["pvn"])) == (pva, pvn)
        rd = {k: (rs.state.uregs.get(k), rm.state.uregs.get(k)) for k in set(rs.state.uregs) | set(rm.state.uregs)
              if rs.state.uregs.get(k) != rm.state.uregs.get(k)}
        out[name] = {"how": [str(x) for x in hm], "stray": [hex(a) for a in stray[:8]],
                     "regs_differing": {str(k): [str(a), str(b)] for k, (a, b) in list(rd.items())[:12]}}
        if os.environ.get("PVMIX_DEBUG"):
            print(name, out[name])
    # v0.85: a preview at the sample's rate (a tester: +DRIVE's preview "around 1 semitone higher"
    # than ONESHOT at C5). 44.1 kHz (step 0.91875), 96 kHz (2.0), 22.05 kHz, from mid-window with
    # a fraction, at the window's end (it stops), and looping (it wraps): each the model's mix
    # exactly, and the position moved on by 32 x the step (or wrapped). The model itself: frame
    # k of the block is the source frames at floor(p) and floor(p) + 1 apart by p's fraction,
    # p = start + k x step, at a quarter level (the word mixer's)
    src = []
    for w in pairs:
        src += [((w & 0xFFFF) ^ 0x8000) - 0x8000, (((w >> 16) & 0xFFFF) ^ 0x8000) - 0x8000]
    for name, left, loop, step, pos, fr in (("44.1k", 40, False, 60211, 0, 0), ("96k", 40, False, 2 << 16, 3, 0),
                                            ("22.05k", 40, False, 30106, 10, 0x8000),
                                            ("44.1k end", 20, False, 60211, 30, 0x4000),
                                            ("44.1k loop", 20, True, 60211, 30, 0x4000)):
        want, pva, pvn = model(left, mix_in, loop, None, step, pos, fr)
        endpos = model.pos
        rm, hm, _ = run(m5, left, loop=loop, step=step, pos=pos, fr=fr)
        ok = hm[0] == "stop"
        got = mix(rm)
        checks[f"v0.85 {name}: the mix as the model's"] = ok and got == want
        checks[f"v0.85 {name}: the position as the model's"] = ok and (
            m2.word(rm.state, C["pvpos"]), m2.word(rm.state, C["pvfr"]), m2.word(rm.state, C["pvn"])) == (*endpos, pvn)
        # the model against the formula, frame by frame (what "at the sample's rate" means)
        p0 = pos * 65536 + fr
        n = 2 * left
        ref, stopped = [], False
        for k in range(32):
            q = p0 + k * step
            i = q >> 16
            if i >= n and not loop:
                stopped = True
            if stopped:
                ref.append(None)
                continue
            i %= n
            a_, b_ = src[i], src[min(i + 1, n - 1)]
            ref.append((a_ + (b_ - a_) * ((q & 0xFFFF) / 65536)) / 32768 / 4)
        mixf = [struct.unpack("<f", struct.pack("<I", x))[0] for x in mix_in]
        wantf = [struct.unpack("<f", struct.pack("<I", x))[0] for x in want]
        err = max((abs((wantf[k] - mixf[k]) - (ref[k] or 0.0)) for k in range(32)), default=0)
        checks[f"v0.85 {name}: the model's frames are the source at its rate, interpolated (within 1e-6)"] = err < 1e-6
        out[f"v0.85 {name}"] = {"how": [str(x) for x in hm], "err": err, "endpos": list(endpos)}
    # t9 (USB MULTI + stereo onto v0.94): a stereo slot previewed at its own rate. Frame f is word f (L the low
    # half, R the high); each side is interpolated alone into its side of the mix. 44.1 kHz, 96 kHz from a frame
    # in, and a loop from mid-window with a fraction: the DSP as the model, and the model as the formula
    for name, left, loop, step, pos, fr in ((("st 44.1k", 40, False, 60211, 0, 0), ("st 96k", 40, False, 2 << 16, 3, 0),
                                             ("st 44.1k loop", 20, True, 60211, 10, 0x4000)) if "pvw" in C else ()):
        want, pva, pvn = model(left, mix_in, loop, None, step, pos, fr, st=True)
        endpos = model.pos
        rm, hm, _ = run(m5, left, loop=loop, step=step, pos=pos, fr=fr, st=True)
        ok = hm[0] == "stop"
        got = mix(rm)
        checks[f"t9 {name}: the mix as the model's"] = ok and got == want
        checks[f"t9 {name}: the position as the model's"] = ok and (
            m2.word(rm.state, C["pvpos"]), m2.word(rm.state, C["pvfr"]), m2.word(rm.state, C["pvn"])) == (*endpos, pvn)
        n = left
        sides = [[((w & 0xFFFF) ^ 0x8000) - 0x8000 for w in pairs[:n]],
                 [(((w >> 16) & 0xFFFF) ^ 0x8000) - 0x8000 for w in pairs[:n]]]
        true_sides = sides
        if not SM.STEREO:                       # 2027-01-01: the mono reading of the same window, on both sides of the mix
            sides = [src[:n], src[:n]]
        p0 = pos * 65536 + fr
        mixf = [struct.unpack("<f", struct.pack("<I", x))[0] for x in mix_in]
        wantf = [struct.unpack("<f", struct.pack("<I", x))[0] for x in want]

        def apart(sides):                       # the model's frames against the formula on these two sides, the most apart
            err, stopped = 0.0, False
            for k in range(32):
                q = p0 + k * step
                i = q >> 16
                if i >= n and not loop:
                    stopped = True
                for side in (0, 1):
                    if stopped:
                        ref = 0.0
                    else:
                        j = i % n
                        a_, b_ = sides[side][j], sides[side][min(j + 1, n - 1)]
                        ref = (a_ + (b_ - a_) * ((q & 0xFFFF) / 65536)) / 32768 / 4
                    err = max(err, abs((wantf[32 * side + k] - mixf[32 * side + k]) - ref))
            return err
        err = apart(sides)
        if SM.STEREO:
            checks[f"t9 {name}: the model's frames are each side of the slot at its rate, interpolated (within 1e-6)"] = err < 1e-6
        else:
            checks[f"t9 {name}: a build without stereo: the model's frames are the window's mono samples at its rate (within "
                   "1e-6), not its two sides"] = err < 1e-6 and apart(true_sides) > 1e-3
        out[f"t9 {name}"] = {"how": [str(x) for x in hm], "err": err, "endpos": list(endpos)}
    # the negative control: the step left at 1.0 (word for word) does not make 44.1k's frames
    want1, _, _ = model(40, mix_in, False, None, 1 << 16, 0, 0)
    want441, _, _ = model(40, mix_in, False, None, 60211, 0, 0)
    checks["v0.85 negative control: at step 1.0 the mix is not 44.1k's"] = want1 != want441
    return {"ok": all(checks.values()), "checks": checks, "numbers": out}


def step_click(init, sound, machines, snap, m2mach, stock: Image) -> dict:
    """v1.17 (the metronome in takes, and starting THRES): stock's click player, set off by the frame's words alone
    (+0xa54 which sound, +0xa56 volume << 8), through the engine and the driver's master-mix call, on stock's image and on
    the build, over a known mix. Checks: stock plays it into the mix the tap copies (the control: the fault is there to
    catch); on the build the tap with a click is the tap without one, bit for bit; the output carries the click as stock's
    does, within 1e-6, for both sounds; with no click the build's output is stock's bit for bit; muted with stock's mix
    (+0xa7e); a loud mix and a full click stay within 1."""
    import math as _m
    n, page_l = 4, 0x2C0478

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def play(state, ours, kind, vol, amp, mute=0):
        taps, outs, pages, cur = [], [], [], {"b": 0}

        def at_master(r):
            for k in range(32):
                w = 32 * cur["b"] + k
                m2.poke(r.state, SM.MIX_BUF + 4 * k, bits(amp * _m.sin(2 * _m.pi * 220 * w / 48000)))
                m2.poke(r.state, SM.MIX_BUF + 0x80 + 4 * k, bits(0.8 * amp * _m.cos(2 * _m.pi * 330 * w / 48000)))

        def frame(b):
            fb = bytearray(base_frame(sound, machines, t0=0).to_bytes())
            struct.pack_into("<HH", fb, 0xA54, kind if b == 1 else 0, vol << 8)
            struct.pack_into("<H", fb, 0xA7E, mute)
            return bytes(fb)
        for b in range(n):
            cur["b"] = b
            rr = run_blocks(state, lambda _b, b=b: frame(b), 1, extra_hooks={0x1C3064: at_master})
            if not rr["ok"]:
                raise RuntimeError(f"block {b}: {rr.get('halt')}")
            st0 = rr["state"]
            idx = m2.word(st0.state, 0x268A38) or 0
            if not ours:                            # stock: what a tap at the same place would copy
                taps.append([m2.word(st0.state, SM.MIX_BUF + 4 * k) or 0 for k in range(64)])
            r = st0.fresh_call(dsp.PVMIX_SITE_SW, regs={"R4": page_l + (idx << 8), "R13": 4})
            how = fx.run(r, 400000, fx.Fixups(), stop_at=[0x1C9D3F])
            if how[0] == "stop":
                if r.state.call_stack and r.state.call_stack[-1] == dsp.PVMIX_SW + (len(dsp.pvmix_object()) - 6) // 2:
                    r.state.call_stack[-1] = 0x1C9FDB
                how = fx.run(r, 400000, fx.Fixups(), stop_at=[0x1C9FDB])
            if how[0] != "stop":
                raise RuntimeError(f"the master-mix call, block {b}: {how[0]}")
            if ours:
                taps.append([m2.word(r.state, SM.MAIN_TAP + 4 * k) or 0 for k in range(64)])
            outs.append([m2.word(r.state, SM.MIX_BUF + 4 * k) or 0 for k in range(64)])
            pages.append([m2.word(r.state, page_l + (idx << 8) + 4 * k) or 0 for k in range(64)])
            state = r
        return taps, outs, pages

    def fl(blocks):
        return [V.bits_f32(w) for b in blocks for w in b]

    def far(a, b):
        return max(abs(x - y) for x, y in zip(fl(a), fl(b)))
    st = init_on(snap, m2mach, stock)
    q = 0.2
    s0, s1, s2 = play(st, False, 0, 100, q), play(st, False, 1, 100, q), play(st, False, 2, 100, q)
    smute = play(st, False, 1, 100, q, 1)
    o0, o1, o2 = play(init, True, 0, 100, q), play(init, True, 1, 100, q), play(init, True, 2, 100, q)
    omute = play(init, True, 1, 100, q, 1)
    omute0 = play(init, True, 0, 100, q, 1)
    loud = play(init, True, 1, 127, 0.9)
    num = {"stock_tap_click": far(s1[0], s0[0]), "stock_tap_click_2": far(s2[0], s0[0]),
           "ours_out_click": far(o1[1], o0[1]), "ours_vs_stock_out": far(o1[1], s1[1]),
           "ours_vs_stock_out_2": far(o2[1], s2[1]), "loud_peak": max(map(abs, fl(loud[1]))),
           "mute_stock": max(map(abs, fl(smute[1])))}
    checks = {
        "control: stock's click is in the mix the tap copies (0.305 at volume 100; the other sound 0.150)":
            abs(num["stock_tap_click"] - 0.5 * (100 / 128) ** 2) < 1e-3 and 0.14 < num["stock_tap_click_2"] < 0.16,
        "the MAIN tap with a click is the tap without one, bit for bit": o1[0] == o0[0] == o2[0],
        "the click is heard as stock's, both sounds, within 1e-6":
            num["ours_out_click"] > 0.3 and num["ours_vs_stock_out"] < 1e-6 and num["ours_vs_stock_out_2"] < 1e-6,
        "no click: the mix and the SPORT page are stock's, bit for bit": o0[1] == s0[1] and o0[2] == s0[2],
        "muted where stock mutes its mix, and stock's own then": omute[1] == omute0[1] and omute[1] == smute[1],
        "a loud mix and a full click stay under 1": 0.8 < num["loud_peak"] < 1,
    }
    return {"ok": all(checks.values()), "checks": checks, "numbers": num}


def step_fxrest(init, sound, machines, snap, m2mach, dk) -> dict:
    """v1.17 (docs/fx-rest.md): stock's send effects rest while silent (fxrest.asm). Their inputs are poked where the engine
    calls the first of them; the frame carries their settings. Three programs: PLAIN, the build with stock's own three calls
    back; NEVER, the build with a rest it never reaches; REST, resting from block 1 (their silent-block counts set there: the
    real figures are 1.4 and 11 s) after SETTLE blocks in which stock's smoothing of the settings ends. A burst comes in at
    block HIT; the delay's own echo is far longer than a run, so a burst is also put in its line, where it reads next, and
    its smoothed time (it glides for seconds) made the same in both. Checks: NEVER is PLAIN bit for bit (nothing an effect sees
    or leaves has changed); REST runs none of the three up to the burst, on zeros; the burst wakes each in its own
    block, and what it then plays is NEVER's (the chorus and the delay within 1e-6, -80 dB; the plate, whose slow
    movement stood still, within 1 dB of level); a burst into one wakes that one alone; a setting that moves makes a resting effect run;
    after NEED silent blocks each rests again; what the guard holds back (TAILX less TAIL) is what may run."""
    import numpy as np                           # noqa: PLC0415
    from dnfw.image import bootstream          # noqa: PLC0415
    from dnfw.perc import guard as G           # noqa: PLC0415
    from dnfw.waverider import fxrest as FX    # noqa: PLC0415
    from dnfw.sampler.program import TEMPO_OFFSET     # noqa: PLC0415
    HIT, N, SETTLE, FAR = 8, 70, 300, 100_000               # (the plate clears its lines for its first 17 blocks)
    LINE, LINE_N, DIST, READ_AT, TIME = (0x80059230, 0x80259230), 524_288, 0x80459230, 0x80459238, 0x8045936C   # the delay's
    SET = {25: 0, 26: 0x2000, 27: 0, 28: 0x4000, 29: 0, 30: 0, 31: 0x7F00,                  # chorus, depth 0
           32: 0x0100, 33: 0, 34: 0x4000, 35: 0x4000, 36: 0, 37: 0x7F00, 38: 0, 39: 0x7F00,  # delay, a short time
           41: 0, 42: 0x6000, 43: 0x4000, 44: 0x4000, 45: 0, 46: 0x7F00, 47: 0x7F00}         # reverb
    E3 = FX.EFFECTS
    noise = [struct.unpack("<I", struct.pack("<f", float(x) * 0.01))[0] for x in np.random.RandomState(7).randn(192)]
    plain = bytearray(dsp.section7(m1.dn2_section7(m4.IMAGE)))
    for site, stock_j, _ours in dsp.fxrest_jumps():
        bootstream.write_span(plain, dsp.sw_to_load(site), stock_j)
    plain_img = Image(dk, bytes(plain))

    def play(state, n=N, hit=(0, 1, 2), rest_at=None, less=0, move=None, at_block=None, echo=None, tempo=None, bad=None, quiet=False):
        """QUIET: the burst is zeros (BAD comes alone). BAD: (word of the 64: bits) put over the burst's second block in all three inputs. ECHO: the delay's smoothed time from block HIT on, with a burst in its line where it reads next. TEMPO: (from this
        block on, the frame's tempo word a block, BPM x 120)"""
        rows, i7 = [], m2.word_reg(state, "I7")
        for b in range(n):
            f = bytearray(base_frame(sound, machines, t0=0).to_bytes())
            for i, v in SET.items():
                struct.pack_into("<H", f, PLATE_FRAME_PRE + 2 * (i - 41), v)
            if move and b >= move[0]:
                struct.pack_into("<H", f, PLATE_FRAME_PRE + 2 * (move[1] - 41), move[2])
            # (120 in every run, the settling too: a tempo that starts with the test is a jump, and wakes all three)
            struct.pack_into("<H", f, TEMPO_OFFSET, tempo[1](b) if tempo and b >= tempo[0] else 120 * 120)
            row = {"ran": set(), "out": {}}

            def at_first(r, b=b):
                for k, e in enumerate(E3):
                    on = HIT <= b < HIT + 3 and k in hit
                    for j in range(64):
                        m2.poke(r.state, e.inp + 4 * j, bad[j] if bad and on and b == HIT + 1 and j in bad else
                                noise[64 * (b - HIT) + j] if on and not quiet else 0)
                    if b == 0:
                        m2.poke(r.state, FX.rec(k) + 4 * FX.R_NEED, FAR)
                    if b == rest_at:
                        m2.poke(r.state, FX.rec(k) + 4 * FX.R_AGE, FAR - less)
                if echo is not None and b == HIT:
                    at = (m2.word(r.state, READ_AT) or 0) + (m2.word(r.state, DIST) or 0) - int(V.bits_f32(echo))
                    m2.poke(r.state, TIME, echo)
                    for j in range(96):
                        for line in LINE:
                            m2.poke(r.state, line + 4 * ((at + 128 + j) % LINE_N), noise[j])
            hooks = {E3[0].site: at_first}
            for k, e in enumerate(E3):
                hooks[e.stock] = lambda r, k=k, row=row: row["ran"].add(k)
                for q in range(7, 12):                       # (where stock's caller goes on, past the call's two pushes)
                    hooks[e.site + q] = lambda r, k=k, e=e, row=row: row["out"].setdefault(
                        k, [m2.word(r.state, e.out + 4 * j) or 0 for j in range(64)])
            if at_block:
                at_block(hooks, b, row)
            r = m4.unpack_call(state, bytes(f), i7=i7)
            res = fx.run(r, 8_000_000, fixups(hooks))
            if not (res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN):
                raise RuntimeError(f"fxrest, block {b}: {res[0]} {getattr(res[1], 'pc_sw', None)}")
            state = r
            rows.append(row)
        return rows, state

    def outs(rows, k):
        return np.array([w for r in rows for w in r["out"][k]], np.uint32).view(np.float32).astype(float)

    def rms(x):
        return float(np.sqrt(np.mean(x * x)))
    a, _ = play(init_on(snap, m2mach, plain_img, warm=True), n=HIT + 24)      # (cold: the settings move)
    cold, _ = play(init, n=HIT + 24)
    _, settled = play(init, n=SETTLE, hit=())
    echo = m2.word(settled.state, TIME) or 0
    n_, _ = play(settled, echo=echo)
    r_, _ = play(settled, rest_at=1, echo=echo)
    one = {k: play(settled, n=HIT + 2, hit=(k,), rest_at=1)[0] for k in range(3)}
    mv, _ = play(settled, n=9, rest_at=1, move=(5, 34, 0x5000), hit=())
    ag, _ = play(settled, n=8, rest_at=1, less=3, hit=())
    # the tempo, at rest (the sibling firmware's finding, 2026-12-29: the word watched till v1.21 was a table's first entry): one that
    # stands, a followed clock's wander (0.05 BPM), a jump to 90
    still, _ = play(settled, n=16, rest_at=1, hit=(), tempo=(99, None))
    wander, _ = play(settled, n=16, rest_at=1, hit=(), tempo=(5, lambda b: 120 * 120 + (b % 3 - 1) * 6))
    jump, _ = play(settled, n=16, rest_at=1, hit=(), tempo=(5, lambda b: 90 * 120))
    woke = {n_a: [sorted(x["ran"]) for x in q_] for n_a, q_ in (("still", still), ("wander", wander), ("jump", jump))}
    print("    fxrest tempo, what ran a block:", woke, flush=True)
    level = {E3[k].name: [round(rms(outs(x[HIT:], k)), 8) for x in (n_, r_)] for k in range(3)}
    apart = {E3[k].name: float(np.max(np.abs(outs(n_[HIT:], k) - outs(r_[HIT:], k)))) for k in range(3)}

    # v1.23 (auditor's F97): samples that are no numbers (NaN, both infinities, a signalling NaN; the first and the last word of
    # the block, L and R) in every effect's input for one block. The build plays the same burst with zeros there, bit for bit;
    # the control, stock's own three calls, is still not finite when the run ends
    BAD = {0: 0x7FC00000, 5: 0x7F800000, 31: 0xFF800000, 32: 0xFFC00001, 47: 0x7F800001, 63: 0x7FFFFFFF}
    nf_b, _ = play(settled, n=HIT + 40, bad=BAD)
    nf_z, _ = play(settled, n=HIT + 40, bad=dict.fromkeys(BAD, 0))
    nf_s, _ = play(init_on(snap, m2mach, plain_img, warm=True), n=HIT + 40, bad=BAD)
    # v1.23 (auditor's F100): a finite 3e38 in every word for one block breaks the chorus eight blocks later (stock's calls: to the
    # end of the run); the build makes that block zeros. 5e5, far over any sum of ours, still goes through. And one NaN alone into
    # an effect at rest is the silent run, bit for bit
    def every(x):
        return dict.fromkeys(range(64), struct.unpack("<I", struct.pack("<f", x))[0])
    big_b, _ = play(settled, n=HIT + 40, bad=every(3e38))
    big_z, _ = play(settled, n=HIT + 40, bad=dict.fromkeys(range(64), 0))
    big_s, _ = play(init_on(snap, m2mach, plain_img, warm=True), n=HIT + 40, bad=every(3e38))
    under, _ = play(settled, n=HIT + 12, bad=every(5e5))
    hush, _ = play(settled, n=HIT + 20, rest_at=1, quiet=True)
    alone = {k: play(settled, n=HIT + 20, rest_at=1, quiet=True, hit=(k,), bad={63: 0x7FC00000})[0] for k in range(3)}

    def broken(rows):
        """per effect, the blocks whose output holds a word that is no number"""
        return {E3[k].name: sum(any(w & 0x7F800000 == 0x7F800000 for w in x["out"][k]) for x in rows) for k in range(3)}
    nf = {"the build": broken(nf_b), "stock's calls": broken(nf_s), "stock's calls, last block": broken(nf_s[-1:]),
          "3e38, the build": broken(big_b), "3e38, stock's calls, last block": broken(big_s[-1:])}
    print("    fxrest, blocks not finite:", nf, flush=True)

    # the guard's side, on a moving clock: a frame every EC-sized period, the effects' costs known, the sends as poked
    P_, cost = 666_667, (50_000, 30_000, 70_000)

    def held(sends):
        got = {}

        def at_block(hooks, b, row):
            def at_perc(r):
                m2.poke(r.state, G.MARK0, (b + 1) * P_)
                for k in range(3):
                    m2.poke(r.state, FX.rec(k) + 4 * FX.R_COST, cost[k])
                for addr in [e.sends + 4 * t for e in E3 for t in range(16)] + [FX.INPUT_SENDS[0] + 4 * j for j in range(6)] \
                        + [FX.CHORUS_TO_DELAY, FX.CHORUS_TO_REVERB, FX.DELAY_TO_REVERB]:
                    m2.poke(r.state, addr, 0x3F000000 if addr in sends else 0)

            def after(r):
                got["held"] = (m2.word(r.state, FX.TAILX) or 0) - (m2.word(r.state, G.TAIL) or 0)
            hooks[dsp.PERC_SW], hooks[dsp.PING_SW] = at_perc, after
        play(settled, n=4, hit=(), rest_at=1, at_block=at_block)
        return got["held"]
    c, d, r3 = cost
    ch, de, re_ = (e.sends for e in E3)
    want = {"no send": ((), 0), "a chorus send": ((ch + 8,), c), "a delay send": ((de + 60,), d), "a reverb send": ((re_,), r3),
            "a chorus send, the chorus into the delay, the delay into the reverb": ((ch, FX.CHORUS_TO_DELAY, FX.DELAY_TO_REVERB), c + d + r3),
            "the chain's sends alone": ((FX.CHORUS_TO_DELAY, FX.CHORUS_TO_REVERB, FX.DELAY_TO_REVERB), 0),
            "an external input's send": ((FX.INPUT_SENDS[0] + 20,), c + d + r3)}
    held_got = {k: held(set(v[0])) for k, v in want.items()}

    def moved_held():
        """audit F68 (pass 28): the move scene, no sends, on the guard's moving clock: per block, what ran and what was held"""
        def at_block(hooks, b, row):
            def at_perc(r):
                m2.poke(r.state, G.MARK0, (b + 1) * P_)
                for k in range(3):
                    m2.poke(r.state, FX.rec(k) + 4 * FX.R_COST, cost[k])
                for addr in [e.sends + 4 * t for e in E3 for t in range(16)] + [FX.INPUT_SENDS[0] + 4 * j for j in range(6)] \
                        + [FX.CHORUS_TO_DELAY, FX.CHORUS_TO_REVERB, FX.DELAY_TO_REVERB]:
                    m2.poke(r.state, addr, 0)

            def after(r):
                row["held"] = (m2.word(r.state, FX.TAILX) or 0) - (m2.word(r.state, G.TAIL) or 0)
            hooks[dsp.PERC_SW], hooks[dsp.PING_SW] = at_perc, after
        rows, _ = play(settled, n=10, rest_at=1, move=(5, 34, 0x5000), hit=(), at_block=at_block)
        return rows
    mvh = moved_held()
    checks = {
        "control: every effect sounds after the burst": all(v[0] > 1e-5 for v in level.values()),
        "never at rest: the three outputs are stock's calls' bit for bit, every block, the settings moving":
            all(x["out"] == y["out"] and x["ran"] == y["ran"] == {0, 1, 2} for x, y in zip(a, cold))
            and rms(outs(a[HIT:], 0)) > 1e-5 and rms(outs(a[HIT:], 2)) > 1e-6,
        "at rest: none of the three runs, their outputs are zeros":
            all(not x["ran"] and not any(any(o) for o in x["out"].values()) for x in r_[1:HIT]),
        "a burst wakes each in its own block": r_[HIT]["ran"] == {0, 1, 2},
        "and into one, that one alone": all(one[k][HIT]["ran"] == {k} for k in range(3)),
        "after the rest the chorus and the delay play what they would have, within 1e-6":
            apart["chorus"] < 1e-6 and apart["delay"] < 1e-6,
        "and the plate the same level within 1 dB": 0.89 < level["reverb"][1] / max(level["reverb"][0], 1e-12) < 1.12,
        "a setting that moves makes the resting effect run, the others rest": all(x["ran"] == {1} for x in mv[7:])
            and not mv[4]["ran"] and not mv[5]["ran"] and not mv[6]["ran"],   # (stock reads a frame's settings a block later;
                                                                              # audit trial AL: it rests one block more)
        "silent blocks are counted: three short of its rest, three blocks more":
            [len(x["ran"]) for x in ag] == [3] * 4 + [0] * 4,
        "at rest a tempo that stands wakes nothing": not any(woke["still"][1:]),
        "nor does a followed clock's wander (0.05 BPM)": not any(woke["wander"][1:]),
        "a new tempo wakes the delay, whose time follows it": not any(woke["jump"][1:5]) and all(1 in x for x in woke["jump"][8:]),
        "samples that are no numbers in every effect's input: no output is ever broken, and each effect plays what it plays with "
        "zeros there, bit for bit (F97)": not any(nf["the build"].values()) and all(x["out"] == y["out"] for x, y in zip(nf_b, nf_z)),
        "the control (stock's own calls) is still broken at the end, all three": all(nf["stock's calls, last block"].values()),
        "a finite 3e38 in every word breaks nothing, and plays what zeros play, bit for bit (F100)":
            not any(nf["3e38, the build"].values()) and all(x["out"] == y["out"] for x, y in zip(big_b, big_z)),
        "its control (stock's own calls): the chorus is still broken at the end": nf["3e38, stock's calls, last block"]["chorus"] > 0,
        "and 5e5 goes through: the limit takes no sound": any(x["out"][0] != y["out"][0] for x, y in zip(under, big_z)),
        "one NaN alone wakes its own effect, and plays the silent run bit for bit":
            all(alone[k][HIT + 1]["ran"] == {k} and all(x["out"] == y["out"] for x, y in zip(alone[k], hush)) for k in range(3)),
        "the guard holds back what may run, no more": all(held_got[k] == v[1] for k, v in want.items()),
        "and a setting that moves: the guard holds the effect's time in every block it runs (audit F68)":
            any(1 in x["ran"] for x in mvh) and all(x.get("held", 0) >= d for x in mvh if 1 in x["ran"]),
    }
    return {"ok": all(checks.values()), "checks": checks, "levels (never at rest, rested)": level, "apart": apart, "held": held_got,
            "moved (audit F68)": [{"b": b, "ran": sorted(x["ran"]), "held": x.get("held")} for b, x in enumerate(mvh)]}


def step_mainrec(init, sound, machines, blocks) -> dict:
    """v0.38 (the testers: "the recorder with SRC MAIN gets no signal", "FUNC + YES in TRIM
    never plays", "what I record does not play"): the recorder, MAIN, its TRIM preview and
    its playback in the order the instrument runs them, block after block: the per-block
    routine (sw 0x1c2712: the voices, our code with the recorder, the stock's master mix),
    then the driver's master-mix call from its site (sw 0x1c9fd2: wr_pvmix, then the stock's
    0x1c9d3f into the SPORT page), the state carried from each to the next. The runner does
    not model the stock's FX and master path (docs/waverider-dsp-silence.md: its master goes
    NaN), so the master mix is poked into MIX_BUF where the stock leaves it whole (after sw
    0x1c1f1e returns, sw 0x1c3064): a known stereo signal, as a pattern's mix. RECORD NOW,
    MAIN L+R, into a regular slot (SAMP 6, as rec.c's first empty slot), STOP; then the
    TRIM preview (CMD_PREVIEW slot, first, end, as rec.c's preview(1)); then the slot on a
    ONESHOT track once the count covers it (link.c's K_HEAD). Checks: the recording is the
    mix (one block late: the tap is the last block's) within 2 LSB and not silence; the
    SPORT page carries the mix plus the preview at a quarter level (v0.47: 6 dB under v0.40..v0.46's half) while it plays; the slot
    plays back."""
    import math as _m
    n = 10
    ONE = SM.TYPE_OF["ONESHOT"]
    slot = 5
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
    mixL = [0.4 * _m.sin(2 * _m.pi * 220 * k / 48000) for k in range(32 * (n + 8))]
    mixR = [0.3 * _m.cos(2 * _m.pi * 330 * k / 48000) for k in range(32 * (n + 8))]

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def command(r, seq, cmd, src=0, chan=0, thres=0, last=0):
        for k, w in enumerate((seq, cmd, src, chan, thres, last)):
            m2.poke(r.state, cmd_at + 4 * k, w)
    cur = {"b": 0}

    def at_dispatch(r):
        b = cur["b"]
        if b == 0:                               # NOW, MAIN (1), L+R, into SAMP 6 at 0x8000 x 512
            command(r, 21, SM.CMD_NOW, src=1, chan=0 | 0x8000 << 8, last=slot << 24 | SM.REC_FRAMES)
        if b == n:
            command(r, 22, SM.CMD_STOP)
        if b == n + 1:                           # TRIM's FUNC + YES: the slot, START 0, END its frames
            command(r, 23, SM.CMD_PREVIEW, src=slot, chan=0, thres=32 * n)
        if b == n + 4:                           # the ColdFire's K_HEAD: the count covers the slot
            m2.poke(r.state, dsp.SMP_POOL_DDR + 4, max(slot + 1, m2.word(r.state, dsp.SMP_POOL_DDR + 4) or 0))

    def at_master(r):                            # the stock's master mix, whole: our known one
        b = cur["b"]
        for k in range(32):
            m2.poke(r.state, SM.MIX_BUF + 4 * k, bits(mixL[32 * b + k]))
            m2.poke(r.state, SM.MIX_BUF + 0x80 + 4 * k, bits(mixR[32 * b + k]))

    def frame(b):
        if b < n + 4:
            return base_frame(sound, machines, t0=0, trigger=b == 1).to_bytes()
        return base_frame(sound, machines, t0=ONE, trigger=b == n + 5,
                          overrides=smp_words({SM.SAMP_REC: slot + 1})).to_bytes()
    state, taps, dac, played, halt = init, [], [], [], None
    page_l = 0x2C0478
    for b in range(n + 8):
        cur["b"] = b
        rr = run_blocks(state, lambda _b, b=b: frame(b), 1,
                        extra_hooks={m3.DISPATCH: at_dispatch, 0x1C3064: at_master})
        if not rr["ok"]:
            halt = rr.get("halt")
            break
        if b >= n + 5:
            played += smp_series(rr, 0)
        st0 = rr["state"]
        idx = m2.word(st0.state, 0x268A38) or 0
        r = st0.fresh_call(dsp.PVMIX_SITE_SW, regs={"R4": page_l + (idx << 8), "R13": 4})
        how = fx.run(r, 400000, fx.Fixups(), stop_at=[0x1C9D3F])
        if how[0] == "stop":
            if r.state.call_stack and r.state.call_stack[-1] == dsp.PVMIX_SW + (len(dsp.pvmix_object()) - 6) // 2:
                r.state.call_stack[-1] = 0x1C9FDB
            how = fx.run(r, 400000, fx.Fixups(), stop_at=[0x1C9FDB])
        if how[0] != "stop":
            halt = f"the master-mix call: {how[0]} at block {b}"
            break
        taps.append([V.bits_f32(m2.word(r.state, SM.MAIN_TAP + 4 * k) or 0) for k in range(64)])
        base = page_l + (idx << 8)
        dac.append([((m2.word(r.state, base + 8 * k + 4 * c) or 0) ^ 0x80000000) - 0x80000000
                    for k in range(32) for c in (0, 1)])
        state = r
    ok = halt is None
    words, got = [0] * 4, []
    if ok:
        ent = dsp.SMP_POOL_DDR + 8 + 16 * slot
        words = [m2.word(state.state, ent + 4 * k) or 0 for k in range(4)]
        for k in range(words[1] // 2):
            w = m2.word(state.state, words[0] + 4 * k) or 0
            for h in (w & 0xFFFF, w >> 16):
                got.append((h - 65536 if h >= 32768 else h) / 32768.0)
    q = lambda x: max(-32768, min(32767, int(min(0.999969, max(-1.0, x)) * 32768.0))) / 32768.0   # noqa: E731
    # the tap the recorder reads in block b is block b - 1's mix: block 0 records the tap as
    # the snapshot left it, then the mix of blocks 0 .. n - 2
    want = [q((mixL[k] + mixR[k]) * 0.5) for k in range(32 * (n - 1))]
    close = ok and len(got) >= 32 * n and max(abs(a - b) for a, b in zip(got[32:32 * n], want)) <= 2 / 32768
    # the preview: frames [0, 32 n) at a quarter level (v0.47), 32 a block from block n + 1's master mix
    pv_ok = False
    if ok and len(dac) > n + 2:
        diffs = []
        for j, b in enumerate((n + 1, n + 2)):
            for k in range(32):
                f = 32 * j + k
                for c, mx in ((0, mixL), (1, mixR)):
                    heard = dac[b][2 * k + c] / 2147483648.0
                    diffs.append(abs(heard - mx[32 * b + k] - got[f] * 0.25))
        pv_ok = max(diffs) < 1e-4 and max(abs(x) for x in got[:64]) > 0.05
    f32 = lambda x: V.bits_f32(bits(x))         # noqa: E731  (as the DSP holds it)
    # within a float's rounding: stock's master stage runs on the poked mix (x 1.42857, then x 0.7: up to 3.0e-8 off, on
    # stock's own image too). Exact until 2026-12-23 only because the runner misread that loop (audit trial AC) and left it
    tap_ok = ok and all(all(abs(t[k] - f32(mixL[32 * b + k])) < 6e-8 and abs(t[32 + k] - f32(mixR[32 * b + k])) < 6e-8
                            for k in range(32)) for b, t in enumerate(taps))
    back = max((abs(x) for x in played), default=0.0)
    checks = {
        "every block ran, through the per-block routine and the driver's master-mix call": ok,
        "the MAIN tap is each block's whole master mix, as the master-mix call takes it": tap_ok,
        "MAIN, L+R, into SAMP 6 (a regular slot): its entry, 32 n frames, int16 in the recordings' area":
            ok and words[0] == dsp.SMP_POOL_DDR + SM.REC_OFFSET + 0x8000 * 512 and words[1] == 32 * n
            and words[3] & 0xFF == SM.FMT_I16,
        "the recording is the mix, one block late, within 2 LSB, and not silence":
            bool(close) and max(abs(x) for x in got[32:32 * n]) > 0.2,
        "TRIM's preview (FUNC + YES): the SPORT page carries the mix plus the recording at a quarter level (v0.47)": pv_ok,
        "the slot plays on a ONESHOT track once the count covers it": back > 0.05,
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"halt": halt, "entry": [hex(w) for w in words], "back_peak": round(back, 4),
                        "blocks": len(taps)}}


def step_recwhole(init, sound, machines, blocks, n=None) -> dict:
    """v0.39 (paQ and the owner on v0.38: "it only records one step and leaves the rest
    blank", MAIN or a track, the stored take the length asked for, its sound only in its
    first fraction; and "THRES 0 still triggers"). Every recording the runner made before
    ran 10..12 blocks with nothing else on the link and checked that it played: none ran
    while the ColdFire's loader worked. v0.38's count fix makes the loader work at every
    take's start (smp_count_cover: K_HEAD, 8 bytes, then checked by CMD_VERIFY), and the
    DSP took ANY new command's words 2..4 as the recorder's source, channel and threshold:
    VERIFY's (offset 0, 2 words, 0) made it IN, R, threshold 0 for the rest of the take, and
    an armed take started on the input's own hiss.

    Here each take runs as the instrument makes it, with the ColdFire's traffic as v0.38
    sends it (RECWHOLE_TRAFFIC=0: none, as before v0.38): the record command, K_HEAD's count
    and its VERIFY, a 64 KB chunk's VERIFY (LOAD TO PROJECT), a +DRIVE preview held and let
    go, a SCAN, then STOP and the save's SEND. The inputs are a real unit's: IN carries an
    input's hiss, DC offset and 50 Hz hum throughout (-45 dB, nothing played into it); MAIN idles on a
    reverb/delay tail with dither before the take's sound; every source has its own signal,
    so a take that changes source is caught wherever it does. Checks, per take, over its
    whole length: the entry's frame count is the take's, every frame its source's within
    2 LSB; an ARM starts on the sound's first block, not on the hiss or the tail. Takes of
    64 blocks here (the emulated SHARC's cost: about 10 s a block, the step an hour); the same takes 2 s long,
    and a second of hum or of a tail at THRES 0, run on the model (test_sampler.py, v039_*),
    which the runner holds this code to. On v0.38's code every take here keeps 96 frames of
    its source, then IN's right channel."""
    import math as _m
    n = n or int(os.environ.get("RECWHOLE_BLOCKS", "64"))
    traffic = os.environ.get("RECWHOLE_TRAFFIC", "1") != "0"
    quiet = 52                                       # ARM: blocks of idle input before the sound (v0.39's
                                                     # THRES 0 learns its floor over the first 48)
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
    ONE = SM.TYPE_OF["ONESHOT"]
    g = SM.TRK_GAIN
    main_tap = getattr(SM, "MAIN_TAP", SM.MIX_BUF)

    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def q(x):
        return max(-32768, min(32767, int(min(0.999969, max(-1.0, x)) * 32768.0))) / 32768.0

    def hiss(k, ch):                                 # an input's noise, DC and 50 Hz hum: about -45 dB
        return (0.0015 + 0.0012 * ((((k + 977 * ch) * 2654435761) >> 7 & 0xFFFF) / 32768.0 - 1.0)
                + 0.004 * _m.sin(2 * _m.pi * 50 * k / 48000))

    def tail(k, ch):                                 # MAIN idle: a reverb tail, dither (-50 dB)
        return (0.002 * _m.exp(-k / 20000.0) * _m.sin(2 * _m.pi * (90 + 7 * ch) * k / 48000)
                + 0.0004 * ((((k + 31 * ch) * 40503) >> 3 & 0xFF) / 128.0 - 1.0))

    def source(sid, k, ch, armed_take):
        """source SID's input, frame K, channel CH (as the DSP holds it, a track x TRK_GAIN
        undone). An armed take's sources are idle until block QUIET"""
        on = 1.0 if not armed_take or k >= 32 * quiet else 0.0
        z = 2 * _m.pi * (k - 32 * quiet) / 48000       # (the sound at its crest on its first frame)
        if sid == 0:
            return hiss(k, ch) + on * 0.45 * _m.cos((700 if ch == 0 else 1100) * z)
        if sid == 1:
            return tail(k, ch) + on * 0.6 * _m.cos((220 if ch == 0 else 330) * z)
        t = sid - 2
        return on * (0.62 + 0.01 * t) * _m.cos((150 + 40 * t) * z + (-0.5 if ch == 0 else 0.5))

    def frames_b(b):
        return base_frame(sound, machines, t0=ONE, trigger=False, overrides=smp_words({SM.SAMP_REC: 1})).to_bytes()

    def take(cmd, src, chan, thres, slot, place, armed_take):
        cur = {"b": 0, "seq": 40}

        def command(r, c, w2=0, w3=0, w4=0, w5=0):
            cur["seq"] += 1
            for k, w in enumerate((cur["seq"], c, w2, w3, w4, w5)):
                m2.poke(r.state, cmd_at + 4 * k, w)

        def at_dispatch(r):
            b = cur["b"]
            if b == 0:
                command(r, cmd, src, chan | place << 8, thres, slot << 24 | SM.REC_FRAMES)
            if traffic:
                if b == 2:                           # K_HEAD: the magic and the count, then its VERIFY
                    m2.poke(r.state, dsp.SMP_POOL_DDR + 4,
                            max(slot + 1, m2.word(r.state, dsp.SMP_POOL_DDR + 4) or 0))
                if b == 3:
                    command(r, SM.CMD_VERIFY, 0, 2)
                if b == n // 3:                      # LOAD TO PROJECT's chunk, checked
                    command(r, SM.CMD_VERIFY, SM.DATA_OFFSET // 4, 0x4000)
                if b == n // 2:                      # a +DRIVE preview held, and let go
                    command(r, SM.CMD_PREVIEW, SP.PREVIEW_AT, 0x10000, 4800)
                if b == n // 2 + 2:
                    command(r, SM.CMD_PREVIEW, SP.PREVIEW_AT, 0, 0)
                if b == 2 * n // 3:                  # a SCAN (tools/dn2diag.py)
                    command(r, SM.CMD_SCAN, dsp.SMP_POOL_DDR, 64)
            if b == n:
                command(r, SM.CMD_STOP, src, chan, thres)
            if traffic and b == n + 1:               # the save reads it back
                command(r, SM.CMD_SEND, (SM.REC_OFFSET + place * 512) // 4, 0x100)
            for k in range(32):
                x = 32 * b + k
                for ch in (0, 1):
                    m2.poke(r.state, SM.IN_BUF + 0x80 * ch + 4 * k, bits(source(0, x, ch, armed_take)))
                    m2.poke(r.state, main_tap + 0x80 * ch + 4 * k, bits(source(1, x, ch, armed_take)))
                    for t in range(16):
                        m2.poke(r.state, SM.TRK_BUF + SM.TRK_STRIDE * t + 0x80 * ch + 4 * k,
                                bits(source(2 + t, x, ch, armed_take) * g))
            cur["b"] += 1
        rr = run_blocks(init, frames_b, n + 3, extra_hooks={m3.DISPATCH: at_dispatch})
        if not rr["ok"]:
            return None, [], [], rr.get("halt")
        st = rr["state"].state
        ent = dsp.SMP_POOL_DDR + 8 + 16 * slot
        words = [m2.word(st, ent + 4 * k) or 0 for k in range(4)]
        got = []
        for k in range(words[1] // 2):
            w = m2.word(st, words[0] + 4 * k) or 0
            for h in (w & 0xFFFF, w >> 16):
                got.append((h - 65536 if h >= 32768 else h) / 32768.0)
        rr.pop("state", None)

        def want_frame(x):
            lft, rgt = source(src, x, 0, armed_take), source(src, x, 1, armed_take)
            if src >= 2:
                lft, rgt = lft * g * (1.0 / g), rgt * g * (1.0 / g)
            if chan == 1:
                rgt = lft
            elif chan == 2:
                lft = rgt
            return q((lft + rgt) * 0.5)
        start = 32 * quiet if armed_take else 0
        return words, got, [want_frame(x) for x in range(start, 32 * n)], None

    runs = (                                         # name, command, source, channel, THRES word, slot, place, armed
        ("MAIN L+R, RECORD NOW", SM.CMD_NOW, 1, 0, 33, 5, 0x0000, False),
        ("TRK3 MONO L, RECORD NOW", SM.CMD_NOW, 2 + 2, 1, 33, 6, 0x2000, False),
        ("IN L+R, RECORD NOW", SM.CMD_NOW, 0, 0, 33, 9, 0x8000, False),
        ("MAIN L+R, ARM at THRES 0", SM.CMD_ARM, 1, 0, 33, 7, 0x4000, True),
        ("IN L+R, ARM at THRES 0 (the input's hiss and DC)", SM.CMD_ARM, 0, 0, 33, 10, 0xA000, True),
        ("TRK3 L+R, ARM at THRES 60", SM.CMD_ARM, 2 + 2, 0, 16383, 8, 0x6000, True),
    )
    checks, numbers = {}, {}
    for name, cmd, src, chan, thres, slot, place, armed_take in runs:
        words, got, want, halt = take(cmd, src, chan, thres, slot, place, armed_take)
        if words is None:
            checks[f"{name}: ran"] = False
            numbers[name] = {"halt": halt}
            continue
        nw = len(want)
        bad = [k for k, (x, y) in enumerate(zip(got, want)) if abs(x - y) > 2 / 32768]
        late = got[-32 * 4:]
        what = (f"{name}: {nw} frames ({nw / 48000:.2f} s, the link at work throughout), every one its "
                "source's within 2 LSB, start to end")
        if armed_take:
            what += "; armed through the idle input, started on the sound's first block"
        checks[what] = words[1] == nw and len(got) == nw and not bad and max((abs(x) for x in late), default=0) > 0.1
        numbers[name] = {"entry": [hex(w) for w in words], "frames": words[1], "want": nw,
                         "wrong": len(bad), "first_wrong": bad[0] if bad else None,
                         "first_wrong_s": round(bad[0] / 48000, 4) if bad else None,
                         "late_peak": round(max((abs(x) for x in late), default=0), 4)}
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"blocks": n, "traffic": traffic, **numbers}}


def step_mainsrc(init, sound, machines, blocks) -> dict:
    """v0.37 (the owner: resampling MAIN L+R records an empty sample): the main mix buffer
    (MIX_BUF) as our recorder sees it (at our sampler's entry) and as the master mix call
    sees it (at the preview mixer's site), with a stock FM Tone track sounding"""
    seen = {"smp": [], "pvmix": []}

    def peak(r):
        return max(abs(V.bits_f32(m2.word(r.state, SM.MIX_BUF + 4 * k) or 0)) for k in range(64))

    def at_smp(r):
        seen["smp"].append(peak(r))

    def at_pv(r):
        seen["pvmix"].append(peak(r))

    def fb(b):
        return base_frame(sound, machines, t0=0, trigger=b == 1).to_bytes()
    rr = run_blocks(init, fb, 8, extra_hooks={dsp.SMP_SW: at_smp, dsp.PVMIX_SW: at_pv})
    nums = {k: [round(x, 5) for x in v] for k, v in seen.items()}
    print(f"    MIX_BUF peak at our sampler's entry: {nums['smp']}", flush=True)
    print(f"    MIX_BUF peak at the master mix call:  {nums['pvmix']}", flush=True)
    return {"ok": rr["ok"], "checks": {"ran": rr["ok"]}, "numbers": nums}


def step_tdm(init, sound, machines, blocks) -> dict:
    """The fast link's DSP end on the SHARC: the ColdFire's packets poked into slots 8..15
    of the TDM receive page the engine reads (DM 0x268a38 picks it), in both
    justifications, land in the pool, one a block; a packet with a wrong check, or one over
    the command block, writes nothing (the recorder's parts are written: v0.16); VERIFY's
    sums are the pool's; SEND streams the pool back through slots 14..15 of the transmit
    page, every word, decoded as the ColdFire decodes it; every sample track stays
    bit-exact.

    The transmit page is read right after the sample machines' program (at PING_SW, v0.26): the
    runner puts each block's frame where the codec's DAC page is (m4.unpack_call), which
    reaches over the transmit page's first 24 frames, before the next block's dispatch. On
    the instrument the frame arrives in its own SPI page (docs/link-research.md)."""
    import random
    rnd = random.Random(16)
    n = max(blocks, 12)
    base_w = (SM.DATA_OFFSET + 0x20000) // 4          # an unused stretch of the pool, words
    words = [rnd.randrange(1 << 32) for _ in range(SM.RX_WORDS * n)]
    ONE = SM.TYPE_OF["ONESHOT"]
    cmd_at = dsp.SMP_POOL_DDR + SM.CMD_OFFSET
    bad_at = 3                                        # the block whose packet's check is wrong
    cmd_blk = 5                                       # the block whose packet spans the command block
    wrap_blk = 7                                      # audit F85: a packet whose offset has bit 31 set (onto ping.asm's code)
    WRAP_OFF = (dsp.PING_CODE_DM - dsp.SMP_POOL_DDR) // 4 & 0x3FFFFFFF | 0x80000000
    assert (dsp.SMP_POOL_DDR + 4 * WRAP_OFF) & 0xFFFFFFFF == dsp.PING_CODE_DM
    verify_from, send_from = n + 2, n + 30
    total = send_from + (SM.RX_WORDS * n) // SM.TX_WORDS + 6
    state = {"b": 0, "pg": [], "tx": []}

    def command(r, rx, seq, cmd, a0, a1):         # v0.20: as the ColdFire sends it, by TDM
        for o, w in SL.rx_page(SL.rx_units(SM.CMD_OFFSET // 4, [seq, cmd, a0, a1, 0, 0], seq)).items():
            m2.poke(r.state, rx + o, w)

    def at_dispatch(r):
        b = state["b"]
        pg = (m2.word(r.state, SM.TDM_PAGE) or 0) & 1
        state["pg"].append(pg)
        rx = SM.TDM_RX + (pg << 11) + 32
        if b < n:
            off = base_w + SM.RX_WORDS * b
            u = SL.rx_units(off, words[SM.RX_WORDS * b:SM.RX_WORDS * (b + 1)], b)
            if b == bad_at:
                u[255] = (u[255] + 1) & 0xFFFF
            if b == cmd_blk:
                u = SL.rx_units(SM.CMD_OFFSET // 4 - 60, [0x5A5A5A5A] * SM.RX_WORDS, b)
            if b == wrap_blk:
                u = SL.rx_units(WRAP_OFF, [0xA5A5A5A5] * SM.RX_WORDS, b)
            for o, w in SL.rx_page(u, high=b % 2 == 0).items():
                m2.poke(r.state, rx + o, w)
        else:
            for o in range(0, 32 * 64, 64):           # stock's zeros in slots 8..15
                for k in range(8):
                    m2.poke(r.state, rx + o + 4 * k, 0)
        if b == verify_from:
            command(r, rx, 21, SM.CMD_VERIFY, base_w, SM.RX_WORDS * n)
        if b == send_from:
            command(r, rx, 22, SM.CMD_SEND, base_w, SM.RX_WORDS * n)
        state["b"] += 1

    from dnfw.perc import guard as GD
    state["gw"] = []

    def after_smp(r):
        at = SM.TDM_TX + (state["pg"][-1] << 11) + 56
        state["tx"].append(SL.tx_decode(lambda o: m2.word(r.state, at + o) or 0))
        g = SL.guard_window(lambda o: m2.word(r.state, at + o) or 0)   # v0.97: idle packets' guard words
        if g is not None:
            w, ws = g
            mem = [(m2.word(r.state, GD.GUARD + 64 * w + 4 * k) or 0) & 0xFFFFFFFF
                   for k in range(SM.GUARD_WIN_WORDS)]
            state["gw"].append((state["b"], w, ws, mem))

    def frames(b):
        return base_frame(sound, machines, t0=ONE, trigger=(b == 1),
                          overrides=smp_words({SM.SAMP_REC: 1})).to_bytes()
    run = run_blocks(init, frames, total, extra_hooks={m3.DISPATCH: at_dispatch,
                                                       dsp.PING_SW: after_smp})
    ok = run["ok"]
    st = run["state"].state if ok else None

    def pool_word(w):
        return (m2.word(st, dsp.SMP_POOL_DDR + 4 * w) or 0) & 0xFFFFFFFF
    want = list(words)
    for blk in (bad_at, cmd_blk, wrap_blk):           # never written: the pool's zeros
        for k in range(SM.RX_WORDS * blk, SM.RX_WORDS * (blk + 1)):
            want[k] = 0
    got = [pool_word(base_w + k) for k in range(len(words))] if ok else []
    cmd_clean = ok and all(pool_word(SM.CMD_OFFSET // 4 - 60 + k) != 0x5A5A5A5A for k in range(SM.RX_WORDS))
    ping = dsp.objects()["ping"]
    ping_w = list(struct.unpack(f"<{len(ping) // 4}I", ping[:len(ping) // 4 * 4]))
    ping_clean = ok and [(m2.word(st, dsp.PING_CODE_DM + 4 * i) or 0) & 0xFFFFFFFF for i in range(len(ping_w))] == ping_w
    x = y = 0
    for w in want:
        x = (x + w) & 0xFFFFFFFF
        y = (y + x) & 0xFFFFFFFF
    stat = []
    if ok:
        for page in SM.REPLY_PAGES:
            h = []
            for k in range(8):
                w = m2.word(st, page + SM.REPLY_TAIL + 4 * k) or 0
                h += [w & 0xFFFF, w >> 16]
            stat.append(h)
    sent = {}
    for p in state["tx"]:
        if p:
            for k, w in enumerate(p[2:]):
                sent[p[0] + k] = w
    back = [sent.get(base_w + k) for k in range(len(words))]
    exact = smp_exact(run) if ok else (0, 1, 1)
    run.pop("state", None)
    checks = {
        "the run returns every block": ok,
        f"{n - 3} good packets (both justifications) put their words in the pool, one a block; "
        "the bad check's and the one over the command block wrote nothing": ok and got == want and cmd_clean,
        "VERIFY: the sums of the range, and its sequence, in both reply pages, checked": ok and all(
            h[15] == (SM.LINK_SEED + sum(h[:15])) & 0xFFFF and h[14] == 21
            and (h[10] | h[11] << 16) == x and (h[12] | h[13] << 16) == y for h in stat),
        "SEND: every word of the range back through slots 14..15, as the ColdFire decodes them":
            ok and back == want,
        "every sample track bit-exact to the model, every block": ok and exact[1] == exact[2] == 0,
        f"audit F85: a packet at word offset {WRAP_OFF:#x} (pool + 4 x offset wraps onto ping.asm's code) wrote nothing": ping_clean,
    }
    # v0.97 (December stability plan): the idle packets carry the guard's words, window by window
    gw = state["gw"]
    seq = [w for _b, w, _ws, _m in gw]
    diff = sorted({64 * w + 4 * k for _b, w, ws, m in gw for k in range(SM.GUARD_WIN_WORDS) if ws[k] != m[k]})
    checks["v0.97: the idle packets carry the guard's words, the windows in turn 0..4, each word as the "
           "guard holds it after the sample machines"] = (
        ok and len(gw) >= SM.GUARD_WINS and all(b == (a + 1) % SM.GUARD_WINS for a, b in zip(seq, seq[1:]))
        and set(seq) == set(range(SM.GUARD_WINS)) and not diff)
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"guard_windows": len(gw), "guard_window_seq": seq[:12], "guard_differs_at": diff[:20],
                        "status": stat, "packets_back": sum(1 for p in state["tx"] if p),
                        "pages": sorted(set(state["pg"])), "exact": exact, "halt": run.get("halt")}}


# -- step 4 -------------------------------------------------------------------------------------------

def step_stock(snap, m2mach, m5: Image, stock: Image, sound, machines, blocks) -> dict:
    others = {1: 1, 2: 0, 3: 2, 4: 3}                       # WaveTone, FM Tone, FM Drum, Swarmer

    def frames(t0):
        return lambda b: base_frame(sound, machines, t0=t0, others=others, trigger=(b == 1),
                                    trigger_others=True).to_bytes()

    a = run_blocks(init_on(snap, m2mach, m5), frames(4), blocks)        # no type-5 track, M5 image
    b = run_blocks(init_on(snap, m2mach, stock), frames(4), blocks)     # the same, stock image
    c = run_blocks(init_on(snap, m2mach, m5), frames(5), blocks)        # track 0 type 5, M5 image
    d = run_blocks(init_on(snap, m2mach, m5), frames(SM.TYPE_OF["ONESHOT"]), blocks)   # track 0 ONESHOT
    e = run_blocks(init_on(snap, m2mach, m5), frames(SM.TYPE_OF["WERP"]), blocks)      # track 0 WERP
    # v0.33: each Monomachine machine on track 0 (the owner's v0.32 report: with one MnM track a
    # noise on every track's notes, the stock machines' and the input's): tracks 1-15 must stay
    # the stock run's, bit for bit, while it plays
    from dnfw.mnm import machines as MMx

    def mnm_frames(k):
        def f(b):
            fr = base_frame(sound, machines, t0=MMx.TYPES[k], others=others, trigger=(b == 1), trigger_others=True)
            for slot, w in mnm_words(k).items():
                fr.param(0, slot, w)
            return fr.to_bytes()
        return f
    mn = {MMx.NAMES[k]: run_blocks(init_on(snap, m2mach, m5), mnm_frames(k), blocks) for k in range(len(MMx.NAMES))}
    ok_runs = a["ok"] and b["ok"] and c["ok"] and d["ok"] and e["ok"] and all(x["ok"] for x in mn.values())
    mn_bad = {n: [t for t in range(1, 16) if any(blk[t] != sb[t] for blk, sb in zip(x["buffer_bits"], b["buffer_bits"]))]
              for n, x in mn.items()} if ok_runs else None
    # compared as bit patterns: the runner's FM Tone voice can produce NaN, and NaN != NaN
    all16 = ok_runs and a["buffer_bits"] == b["buffer_bits"]
    t1_15 = ok_runs and [blk[1:] for blk in c["buffer_bits"]] == [blk[1:] for blk in b["buffer_bits"]]
    active = [t for t in range(1, 16) if ok_runs and any(any(blk[t]) for blk in b["buffer_bits"])]
    nan = [t for t in range(16) if ok_runs and any(x != x for blk in b["buffers"] for x in blk[t])]
    checks = {
        "the five runs return every block": ok_runs,
        "no type-5 track: all 16 track buffers bit-identical, M5 image vs stock": all16,
        "track 0 type 5: tracks 1-15 bit-identical to the stock run": t1_15,
        "v0.13: track 0 ONESHOT (8), then WERP (9): tracks 1-15 bit-identical to the stock run":
            ok_runs and all([blk[1:] for blk in x["buffer_bits"]] == [blk[1:] for blk in b["buffer_bits"]]
                            for x in (d, e)),
        "v0.33: a Monomachine machine on track 0 (each of them): tracks 1-15 bit-identical to the stock run":
            ok_runs and not any(mn_bad.values()),
        "stock machines wrote their tracks (non-zero bits on at least one of tracks 1-4)":
            bool(set(active) & {1, 2, 3, 4}),
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"others": others, "tracks_with_nonzero_bits_stock": active, "mnm_tracks_differing": mn_bad,
                        "tracks_with_nan_stock": nan,
                        "peaks_stock": [max((V.peak([x for x in blk[t] if x == x]) for blk in b["buffers"]), default=0)
                                        for t in range(16)] if ok_runs else None,
                        "loop_entries": {"m5_no_type5": a.get("loop_entries"), "stock": b.get("loop_entries"),
                                         "m5_type5": c.get("loop_entries")},
                        "halts": {k: r.get("halt") for k, r in (("a", a), ("b", b), ("c", c), ("d", d), ("e", e))
                                  if not r["ok"]}}}


# -- (step 6, PING, removed in v0.45; docs/ping.md) -----------------------------------------------------------------

PING_FIELDS = (0x1C8, 0x1CC, 0x1D0, 0x1EC, 0x1F0, 0x1F4, 0x1F8, 0x1FC, 0x204, 0x208)


def f32_of(word) -> float:
    return struct.unpack("<f", struct.pack("<I", (word or 0) & 0xFFFFFFFF))[0]


def bits_of(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def ping_settings(kind: int, *, freq=0x4800, res=0x6000, drive=0x4000, atk=0x0300, dec=0x5800,
                  curve=0x6800, strike=0x7f00, depth=0x4000, keyt=0) -> dict:
    """Frame parameter words for a FLTR page set to PING: param index -> 16-bit value
    (the stock filter parameters 66..79, frame.RECORD_FIELDS)."""
    return {66: int((kind + 0.5) / 4 * 32512), 67: freq, 68: res, 69: depth, 70: drive,
            71: atk, 72: dec, 73: curve, 74: strike, 79: keyt}


# v0.45: PING removed (owner, 2026-11-08): run_ping and step_ping went with it. ping.asm is
# now the shared tail alone (the register restore and the rejoin at 0x1c944c), still entered
# at PING_SW; ping_settings, f32_of, bits_of and PING_FIELDS stay for the steps below.


# -- step 7: SHFT (docs/shft.md) -----------------------------------------------------------------

def shft_settings(mode: int, *, freq=0x5400, fdbk=0x0000, drive=0x3000, atk=0x0300, dec=0x5000,
                  mix=0x7f00, depth=0x4000, keyt=0) -> dict:
    """Frame parameter words for a FLTR page set to SHFT (the stock filter parameters)."""
    return {66: int((mode + 0.5) / 3 * 32512), 67: freq, 68: fdbk, 69: depth, 70: drive,
            71: atk, 72: dec, 73: mix, 79: keyt}


def run_filter_pair(init, sound, machines, blocks, ftypes, settings):
    """Track 0 (Waverider) and track 1 (WaveTone) on filter types FTYPES[0], FTYPES[1],
    with frame parameter words SETTINGS[0], SETTINGS[1], triggered on block 1; taps as
    run_ping's, at wr_ping's entry."""
    taps = []
    # v0.17: track 0's PERC voice is the Machinedrum's TRX-CY (a long ring, so a grain
    # scattered late still finds sound): its TYPE and its eight parameters, no effects
    cy = PM.NAMES.index("TRX-CY")
    source = {PERC_TYPE_SLOT: perc_type_word(cy)}
    for (_rid, slot, lo, top), x in zip(PM.PARAMS, PL.defaults("TRX-CY")):
        source[slot] = PL.word_of(x, top, lo)

    def at_entry(r):
        bufs = [m2.word(r.state, V.TRACK_BUFFERS + 4 * t) for t in range(16)]
        trig = (m2.word(r.state, TRIG_WORD) or 0) >> 16
        tap = {}
        for t in range(16):
            rec = V.track_record(t)
            tap[t] = {"before": [m2.word(r.state, bufs[t] + 4 * k) or 0 for k in range(BLOCK)],
                      "rec": {o: f32_of(m2.word(r.state, rec + o)) for o in PING_FIELDS},
                      "note": f32_of(m2.word(r.state, NOTE_CELL + 4 * t)),
                      "trig": bool(trig & (1 << t)),
                      "ftype": frame_word(r.state, FR.FILTER + 2 * t)}
        taps.append(tap)

    def frames(b):
        f = base_frame(sound, machines, t0=5, others={1: 1}, trigger=(b == 1), trigger_others=True,
                       overrides={WAV1: 0x3C00, **source, **settings[0]})
        f.header(FR.FILTER, 0, ftypes[0])
        f.header(FR.FILTER, 1, ftypes[1])
        f.sound(1, {**machines.get(1, {}), TUN1: TUN1_ZERO, **settings[1]})
        return f.to_bytes()
    run = run_blocks(init, frames, blocks, extra_hooks={dsp.PING_SW: at_entry})
    return run, taps


def step_shft(init, sound, machines, blocks) -> dict:
    """SHFT on its own (UP with feedback beside DOWN with the envelope), then beside PING
    (BOTH on track 0, PING VCFQ on track 1): every SHFT track bit-exact to
    dnfw.shft.live, every PING track still bit-exact to dnfw.ping.live."""
    from dnfw.ping import live as PL
    from dnfw.shft import live as SL
    PT, ST = PL.tables(), SL.tables()
    cases = {
        "UP+fdbk / DOWN+env": ((SL.FILTER_TYPE, SL.FILTER_TYPE),
                               (shft_settings(0, fdbk=0x7800), shft_settings(1, freq=0x3000, depth=0x7000))),
        "BOTH / PING VCFQ": ((SL.FILTER_TYPE, PL.FILTER_TYPE),
                             (shft_settings(2, freq=0x6000, mix=0x4000, keyt=0x7f00),
                              ping_settings(2, freq=0x3C00))),
    }
    results = {}
    for name, (ftypes, settings) in cases.items():
        run, taps = run_filter_pair(init, sound, machines, blocks, ftypes, settings)
        if not run["ok"] or len(taps) != blocks:
            results[name] = {"ok": False, "why": run.get("halt") or f"{len(taps)} entries"}
            continue
        sv = {t: SL.Voice() for t in range(16)}
        pv = {t: PL.Voice() for t in range(16)}
        mism, peaks, untouched, seen = {}, {}, True, set()
        for b, tap in enumerate(taps):
            after = run["machine"][b]
            for t in range(16):
                x = tap[t]
                if x["ftype"] == SL.FILTER_TYPE:
                    want = SL.block(sv[t], [f32_of(w) for w in x["before"]], x["rec"], x["note"], x["trig"], ST)
                elif x["ftype"] == PL.FILTER_TYPE:
                    want = PL.block(pv[t], [f32_of(w) for w in x["before"]], x["rec"], x["note"], x["trig"], PT)
                else:
                    untouched &= [bits_of(v) for v in after[t]] == x["before"]
                    continue
                seen.add((t, x["ftype"]))
                got = [bits_of(v) for v in after[t]]
                mism[t] = mism.get(t, 0) + sum(1 for g, w in zip(got, want) if g != bits_of(w))
                peaks[t] = max(peaks.get(t, 0.0), max(abs(v) for v in after[t] if v == v))
        results[name] = {"ok": True, "mismatches": mism, "peaks": peaks, "others_untouched": untouched,
                         "tracks": sorted(seen), "want": [(0, ftypes[0]), (1, ftypes[1])]}
    checks = {
        "SHFT runs on every track set to filter type 7, beside SHFT and beside PING":
            all(r.get("ok") and r["tracks"] == r["want"] for r in results.values()),
        "every SHFT track bit-exact to dnfw.shft.live, and PING beside it to dnfw.ping.live, "
        "fed the DSP's own inputs, in every block (UP, DOWN, BOTH)":
            all(r.get("ok") and not any(r["mismatches"].values()) for r in results.values()),
        "every SHFT / PING track is audible and bounded (0.001 < peak <= 1.0)":
            all(r.get("ok") and all(0.001 < p <= 1.0 + 1e-6 for p in r["peaks"].values())
                for r in results.values()),
        "tracks on other filter types pass through bit-identical":
            all(r.get("ok") and r["others_untouched"] for r in results.values()),
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {k: {kk: vv for kk, vv in v.items() if kk != "want"} for k, v in results.items()}}


# -- step 7b: GRAN (docs/gran.md) -----------------------------------------------------------------

GRAN_BLOCKS = 24                # 768 samples: grains start, overlap, end and read back the feedback


def gran_settings(mode: int, *, size=0x3000, dens=0x7f00, sprd=0x4000, drive=0x3000, fdbk=0,
                  mix=0x7f00) -> dict:
    """Frame parameter words for a FLTR page set to GRAN (the stock filter parameters)."""
    return {66: int((mode + 0.5) / 4 * 32512), 67: size, 68: dens, 69: sprd, 70: drive,
            71: fdbk, 73: mix}


def step_gran(init, sound, machines) -> dict:
    """GRAN in each mode, beside itself and beside SHFT: every GRAN track bit-exact to
    dnfw.grain.live (its buffer carried from block to block), SHFT beside it still
    bit-exact to dnfw.shft.live, every other track untouched."""
    from dnfw.grain import live as GL
    from dnfw.shft import live as SL
    GT, ST = GL.tables(), SL.tables()
    cases = {
        "NORM / UP+fdbk": ((GL.FILTER_TYPE, GL.FILTER_TYPE),
                           (gran_settings(0), gran_settings(1, size=0x1000, fdbk=0x6000, mix=0x5000))),
        "DOWN+sprd / REV": ((GL.FILTER_TYPE, GL.FILTER_TYPE),
                            # (v0.17: track 0's source is the MD's TRX-CY, which starts at the
                            # note: a spread of 0x7f00 put this case's one grain before it)
                            (gran_settings(2, sprd=0x2000, dens=0x2000), gran_settings(3, size=0x0800, dens=0))),
        "GRAN / SHFT": ((GL.FILTER_TYPE, SL.FILTER_TYPE),
                        (gran_settings(0, sprd=0x0400, fdbk=0x7f00), shft_settings(0, fdbk=0x7800))),
    }
    results = {}
    for name, (ftypes, settings) in cases.items():
        run, taps = run_filter_pair(init, sound, machines, GRAN_BLOCKS, ftypes, settings)
        if not run["ok"] or len(taps) != GRAN_BLOCKS:
            results[name] = {"ok": False, "why": run.get("halt") or f"{len(taps)} entries"}
            continue
        gv = {t: GL.Voice() for t in range(16)}
        sv = {t: SL.Voice() for t in range(16)}
        mism, peaks, untouched, seen = {}, {}, True, set()
        for b, tap in enumerate(taps):
            after = run["machine"][b]
            for t in range(16):
                x = tap[t]
                if x["ftype"] == GL.FILTER_TYPE:
                    want = GL.block(gv[t], [f32_of(w) for w in x["before"]], x["rec"], x["note"], x["trig"], GT)
                elif x["ftype"] == SL.FILTER_TYPE:
                    want = SL.block(sv[t], [f32_of(w) for w in x["before"]], x["rec"], x["note"], x["trig"], ST)
                else:
                    untouched &= [bits_of(v) for v in after[t]] == x["before"]
                    continue
                seen.add((t, x["ftype"]))
                got = [bits_of(v) for v in after[t]]
                mism[t] = mism.get(t, 0) + sum(1 for g, w in zip(got, want) if g != bits_of(w))
                peaks[t] = max(peaks.get(t, 0.0), max(abs(v) for v in after[t] if v == v))
        results[name] = {"ok": True, "mismatches": mism, "peaks": peaks, "others_untouched": untouched,
                         "tracks": sorted(seen), "want": [(0, ftypes[0]), (1, ftypes[1])],
                         "grains_started": {t: gv[t].idx for t, ft in enumerate(ftypes)
                                            if ft == GL.FILTER_TYPE}}
    checks = {
        "GRAN runs on every track set to filter type 8, beside GRAN and beside SHFT":
            all(r.get("ok") and r["tracks"] == r["want"] for r in results.values()),
        "every GRAN track bit-exact to dnfw.grain.live, fed the DSP's own inputs, in every block of "
        f"{GRAN_BLOCKS} (NORM, UP, DOWN, REV; feedback; scatter), and SHFT beside it to dnfw.shft.live":
            all(r.get("ok") and not any(r["mismatches"].values()) for r in results.values()),
        "every GRAN / SHFT track is audible and bounded (0.001 < peak <= 1.0), and grains start":
            all(r.get("ok") and all(0.001 < p <= 1.0 + 1e-6 for p in r["peaks"].values())
                and all(n > 0 for n in r["grains_started"].values()) for r in results.values()),
        "tracks on other filter types pass through bit-identical":
            all(r.get("ok") and r["others_untouched"] for r in results.values()),
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {k: {kk: vv for kk, vv in v.items() if kk != "want"} for k, v in results.items()}}


# -- step 8: the Monomachine machines (v0.26, docs/mnm.md) ---------------------------------------

def mnm_words(k: int, knobs=None) -> dict:
    """frame slot -> word for the Monomachine machine K's eight knobs (0..127, default its
    own defaults), on PERC's eight parameter records (as page.c's mnm_knob reads them)"""
    from dnfw.mnm import machines as MM
    knobs = MM.DEFAULTS[MM.NAMES[k]] if knobs is None else knobs
    return {slot: PL.knob_word(x, top, lo) for (_rid, slot, lo, top), x in zip(PM.PARAMS, knobs)}


def _slim(run: dict) -> dict:
    """a run without the emulator's state (the Monomachine step keeps 16 runs: memory)"""
    run.pop("state", None)
    return run


def step_mnm(init, sound, machines, blocks) -> dict:
    """Each Monomachine machine (its own machine type, PERC's voice) on track 0, beside the
    next one on track 1, and with every knob up: every such track's buffer and state
    bit-exact to dnfw.perc.program run on the DSP's memory at PERC's entry, every block;
    audible and bounded; an untriggered track silent; the DSP budget in track order. (Their
    pitch is test_perc_live's, on the same program in the model.)"""
    from dnfw.mnm import machines as MM
    types = {k: typ for typ, k in PP.MNM_TYPES.items()}

    def frames(k, note=0x3C00, trig=(1,), knobs=None, other=None):
        def fb(b):
            others = {1: types[other]} if other is not None else None
            f = base_frame(sound, machines, t0=types[k], overrides=mnm_words(k, knobs), note=note,
                           trigger=b in trig, others=others, trigger_others=True)
            if other is not None:
                f.header(FR.NOTE, 1, note)               # the same note on track 1
                for slot, w in mnm_words(other).items():
                    f.param(1, slot, w)
            return f.to_bytes()
        return fb

    runs = {}
    for k, name in enumerate(MM.NAMES):
        t0 = time.perf_counter()
        runs[f"{name}"] = _slim(run_blocks(init, frames(k, other=(k + 1) % len(MM.NAMES)), blocks))
        runs[f"{name}_tops"] = _slim(run_blocks(init, frames(k, knobs=[127] * 8), blocks))
        print(f"    {name}: {round(time.perf_counter() - t0)} s", flush=True)
    runs["silent"] = _slim(run_blocks(init, frames(0, trig=()), blocks))
    # the budget: SID on tracks 0..3 at once; those whose cost fits PP.MNM_BUDGET in track
    # order play, the rest are silent
    sid = MM.NAMES.index("SID 6581")
    fits = PP.MNM_BUDGET // PP.MNM_COST["SID 6581"]

    def four(b):
        f = base_frame(sound, machines, t0=types[sid], overrides=mnm_words(sid), trigger=b == 1,
                       others={t: types[sid] for t in (1, 2, 3)}, trigger_others=True)
        for t in (1, 2, 3):
            for slot, w in mnm_words(sid).items():
                f.param(t, slot, w)
        return f.to_bytes()
    runs["budget"] = _slim(run_blocks(init, four, blocks))

    # v0.29: dynamic voice allocation -- each new note on a new slot (0, 1, 2, 3 at blocks
    # 1, 3, 5, 7), the older voices still sounding: the newest always plays, and once more
    # than fit, the oldest are the ones silenced (before, the first slots kept the budget)
    def dyn(b):
        f = base_frame(sound, machines, t0=types[sid], overrides=mnm_words(sid), trigger=b == 1,
                       others={t: types[sid] for t in (1, 2, 3)})
        for t in (1, 2, 3):
            for slot, w in mnm_words(sid).items():
                f.param(t, slot, w)
            if b == 1 + 2 * t:
                f.trigger(t)
        return f.to_bytes()
    dyn_blocks = max(blocks, 9)
    runs["dynamic"] = _slim(run_blocks(init, dyn, dyn_blocks))

    # v0.29: a voice whose sound has died away after the chain rests after
    # PP.MNM_QUIET_BLOCKS blocks -- no cost -- and its next note wakes it. The runner's AMP
    # never closes (no note-off), so the chain's silence is made right after track 0's amp
    # (its buffer zeroed there, as an AMP envelope that has closed would leave it, which is
    # what PERC's entry reads next block); the voice's own render, taken at the sample
    # machines' entry, is what the check reads after the wake
    # audit F62 (trial AI): a note rests early only once it has been heard, so the chain is hushed from block
    # HUSH_FROM, after the note has sounded through it (before, from block 0: a note never heard, which now rests
    # only after PP.MNM_PRE_BLOCKS)
    HUSH_FROM = 4
    REST_AT = PP.MNM_QUIET_BLOCKS + HUSH_FROM + 4
    seen_cost = {}

    def rest_frame(b):
        return base_frame(sound, machines, t0=types[sid], overrides=mnm_words(sid),
                          trigger=b in (1, REST_AT)).to_bytes()

    def rest_hook(r):
        seen_cost[len(seen_cost)] = m2.word(r.state, PP.ordw(PERC_L, PP.MNM_COSTS_OFF)) or 0

    def hush(r):                                # after the amp: the chain's block silent
        if HUSH_FROM + 1 <= len(seen_cost) <= REST_AT - 1:
            buf = m2.word(r.state, PP.BUFFERS) or 0
            for k in range(BLOCK):
                m2.poke(r.state, buf + 4 * k, 0)
    rr = run_blocks(init, rest_frame, REST_AT + 3, extra_hooks={dsp.SMP_SW: rest_hook, AMP_RETURN: hush})
    rest_peak_after = max(V.peak(rr["perc"][b][0]["out"]) for b in (REST_AT, REST_AT + 1, REST_AT + 2)) \
        if rr["ok"] and all(0 in rr["perc"][b] for b in (REST_AT, REST_AT + 1, REST_AT + 2)) else 0.0
    rest_ok = rr["ok"] and seen_cost.get(REST_AT - 2) == 0 and seen_cost.get(2, 0) > 0 and rest_peak_after > 0.01
    rr.pop("state", None)
    # audit F62 (trial AI): VO-6 with CONS 60 (consonant row 9) begins its vowel 68 blocks after its strike, as the
    # Monomachine does; the voice's own rest (dnfw.md.voice, 32 blocks) ended it before it began
    vo6 = MM.NAMES.index("VO-6")
    vk = list(MM.DEFAULTS["VO-6"])
    vk[4] = 60
    VO6_LATE = 84
    vr = run_blocks(init, frames(vo6, knobs=vk), VO6_LATE)
    vo6_late = [V.peak(vr["perc"][b][0]["out"]) if vr["ok"] and 0 in vr["perc"][b] else 0.0 for b in range(VO6_LATE)] \
        if vr["ok"] else []
    vr.pop("state", None)
    ok_runs = all(r["ok"] for r in runs.values())
    exact = {k: perc_exact(r) for k, r in runs.items() if r["ok"]}
    peaks = {name: V.peak(perc_series(runs[name], 0)) if runs[name]["ok"] else None for name in MM.NAMES}
    budget = [V.peak(perc_series(runs["budget"], t)) if runs["budget"]["ok"] else None for t in range(4)]
    # still sounding at the end (a voice that writes over its own words falls silent after
    # its first block, and its model with it: v0.26 WIP)
    late = {name: V.peak(perc_series(runs[name], 0)[-4 * BLOCK:]) if runs[name]["ok"] else None
            for name in MM.NAMES}
    other = {name: V.peak(perc_series(runs[name], 1)) if runs[name]["ok"] else None for name in MM.NAMES}
    silent = perc_series(runs["silent"], 0)
    n = {"exact_voice_blocks_out_state_mismatches": exact, "peaks": peaks, "peaks_track1": other,
         "instructions_per_block": {k: round(r.get("instructions", 0) / max(blocks, 1))
                                    for k, r in runs.items() if r["ok"]},
         "wall_s": {k: r.get("wall_s") for k, r in runs.items()},
         "halts": {k: r.get("halt") for k, r in runs.items() if not r["ok"]}}
    checks = {
        "every run returns every block": ok_runs,
        "every Monomachine track's buffer and state, every block of every run, are bit-exact to "
        "dnfw.perc.program run on the DSP's memory at PERC's entry":
            ok_runs and all(v[0] > 0 and v[1] == 0 and v[2] == 0 for k, v in exact.items() if k != "silent")
            and exact.get("silent", (0, 1, 1))[1:] == (0, 0),
        "each machine sounds on track 0 and beside it on track 1 (peak > 0.005; VO-6's onset is 0.009)":
            all(v is not None and v > 0.005 for v in list(peaks.values()) + list(other.values())),
        "each machine is still sounding in the run's last four blocks (peak > 0.005)":
            all(v is not None and v > 0.005 for v in late.values()),
        "nothing is non-finite or above 4.0 in any buffer":
            ok_runs and all(math.isfinite(x) and abs(x) <= 4.0 for r in runs.values() for blk in r["perc"]
                            for v in blk.values() for x in v["out"]),
        "control: no trigger is silent (every sample 0)": bool(silent) and all(x == 0.0 for x in silent),
        f"the budget: of four SID tracks the first {fits} play, the rest are silent":
            None not in budget and all(v > 0.01 for v in budget[:fits]) and all(v == 0.0 for v in budget[fits:]),
    }
    dynr = runs["dynamic"]

    def dpk(b, t):
        return V.peak(dynr["perc"][b][t]["out"]) if dynr["ok"] and t in dynr["perc"][b] else 0.0
    newest = [max(dpk(1 + 2 * k, k), dpk(2 + 2 * k, k)) for k in range(4)]   # (a SID note's onset can fall in the next block)
    last = [dpk(dyn_blocks - 1, t) for t in range(4)]
    checks["v0.29, dynamic allocation: each new note sounds by the block after its own; at the end the newest " \
           f"{fits} play and the oldest are silent"] = (
        all(v > 0.01 for v in newest) and all(v > 0.01 for v in last[4 - fits:])
        and all(v == 0.0 for v in last[:4 - fits]))
    n["dynamic_newest_peaks"], n["dynamic_last_peaks"] = newest, last
    checks["v0.29: a voice whose sound has died away rests (no cost) and its next note wakes it"] = rest_ok
    checks["audit F62: VO-6 with CONS 60 is silent until its vowel, then sounds by block 80 (it is not ended first)"] = (
        len(vo6_late) == VO6_LATE and max(vo6_late[:60]) == 0.0 and max(vo6_late[60:81]) > 0.005)
    n["vo6_cons60_first_loud"] = next((b for b, x in enumerate(vo6_late) if x > 0.0), None)
    n["rest_costs"] = {k: seen_cost.get(k) for k in (2, REST_AT - 2, REST_AT + 1)}
    n["rest_peak_after"] = rest_peak_after
    n["budget_peaks"] = budget
    n["late_peaks"] = late
    return {"ok": all(checks.values()), "checks": checks, "numbers": n, "runs": runs}


def step_filters_stock(snap, m2mach, m5: Image, stock: Image, sound, machines, blocks) -> dict:
    """Tracks 1-6 on the six stock filter types (0..5), no PING: every track buffer and
    the amp's input and output bit-identical between the modified image and stock."""
    def frames(b):
        f = base_frame(sound, machines, t0=1, others={t: 1 for t in range(1, 7)}, trigger=(b == 1),
                       trigger_others=True)
        for t, ft in enumerate(range(6), start=1):
            f.header(FR.FILTER, t, ft)
        return f.to_bytes()
    a = run_blocks(init_on(snap, m2mach, m5), frames, blocks)
    b = run_blocks(init_on(snap, m2mach, stock), frames, blocks)
    ok = a["ok"] and b["ok"]
    checks = {
        "the two runs return every block": ok,
        "stock filter types 0-5 (tracks 1-6): every track buffer bit-identical, modified image vs stock":
            ok and a["buffer_bits"] == b["buffer_bits"],
        "the amp stage's input and output on track 0 bit-identical":
            ok and [bits_of(x) for x in a["amp_in"]] == [bits_of(x) for x in b["amp_in"]]
            and [bits_of(x) for x in a["amp_out"]] == [bits_of(x) for x in b["amp_out"]],
    }
    return {"ok": all(checks.values()), "checks": checks,
            "numbers": {"halts": {k: r.get("halt") for k, r in (("mod", a), ("stock", b)) if not r["ok"]}}}


# -- step 5 -------------------------------------------------------------------------------------------

def step_frame(init, frames, blocks) -> dict:
    for fr in frames:
        if len(fr) != FR.FRAME_BYTES:
            raise SystemExit(f"a frame is {len(fr)} bytes, not {FR.FRAME_BYTES}")
    run = run_blocks(init, lambda b: frames[min(b, len(frames) - 1)], blocks)
    types = sorted({t for i in run["t5_inputs"] for t in i}) if run["ok"] else []
    exact = perc_exact(run) if run["ok"] else (0, -1, -1)
    checks = {"the run returns every block": run["ok"],
              "at least one track is type 5": bool(types),
              "every type-5 track is bit-exact to dnfw.perc.program": exact[0] > 0 and exact[1:] == (0, 0)}
    # 2026-12-22: a voice that never ran is "exact" too, so say which ran and how loud each was as PERC left it
    ran = {t: sum(1 for blk in run["perc"] if blk.get(t, {}).get("model_steps", 0) > 0) for t in types}
    peaks = {t: round(max((V.peak(blk[t]["out"]) for blk in run["perc"] if t in blk), default=0.0), 5) for t in types}
    struck = [t for t in types if any(struct.unpack_from("<H", fr, FR.TRIG_NOTE)[0] >> t & 1 for fr in frames)]
    if struck:
        checks["every struck type-5 track ran and is audible as PERC left it (peak > 0.001)"] = (
            all(ran[t] > 0 and peaks[t] > 0.001 for t in struck))
    if any(fr[FR.TRIG_NOTE] & 1 for fr in frames):
        # a frame that triggers track 0: it must be heard at the amp's output
        checks["triggered: track 0 audible at the amp's output (peak > 0.02)"] = (
            run["ok"] and V.peak(run["amp_out"]) > 0.02)
    return {"ok": all(checks.values()), "checks": checks, "run": run,
            "numbers": {"type5_tracks": types, "exact": exact, "blocks_ran": ran, "peaks": peaks,
                        "chain_peaks": {t: round(max(V.peak(b[t]) for b in run["buffers"]), 5) for t in types} if run["ok"] else None,
                        "amp_blocks_seen": sum(1 for k in range(0, len(run["amp_in"]), BLOCK) if any(run["amp_in"][k:k + BLOCK])),
                        "inputs_last_block": run["t5_inputs"][-1] if run["ok"] and run["t5_inputs"] else None,
                        "amp_out_peak": V.peak(run["amp_out"]) if run["ok"] else None,
                        "halt": run.get("halt")}}


if __name__ == "__main__":
    raise SystemExit(main())
