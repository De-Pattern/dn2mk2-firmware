"""Waverider in the ColdFire emulator: MACHINE SEL offers it, choosing it sets type 5,
and the frame the ColdFire builds carries it.

    # in WSL, with digikit's venv (docs/emulator.md):
    DT2_SECTIONS=/root/dn2-sections-111 /root/dn2-emu-venv/bin/python -u \\
        scripts/emu_waverider_menu.py --build out/waverider-m5 \\
        --snapshot /root/wr-m5/wr-ui800M.snap [--steps "..."] [--json OUT]

**The snapshot matters.** The MACHINE SEL view builds its rows once, at about
67 M instructions after `boot400M` (its constructor `0x4005b6de` calls the SYN
row builder `0x4005b2c0`), so `ui1200M` -- booted from the stock image -- holds
stock rows whatever is installed over it. `wr-ui800M` is `boot400M` with this
build installed before that moment and run on to the SYN page by digikit's
`guirun --patch-ranges ... --save-at 800M` (docs, Milestone 5). The build's
changed runs are installed again here, which is a no-op on that snapshot and
keeps the harness honest about what it ran.

The panel is driven as a person would drive it (`emulib.panel`): FUNC held, SRC
tapped, DOWN, YES. Watched while it runs:

- every call of the accessors the build bounds or reroutes, with its type
  argument, so a type 5 reaching one that was *not* rerouted shows up;
- the machine setter's write of `sound+0xDE` (`0x4004cc94`): which sound, which
  type;
- the frame: the audio ISR does not run in this emulator, so `frame:NAME` enters
  it directly (`0x40025e36`, as `emu_mirror_base.py` does), checks that the
  frame builder's loop ran (`0x400275a2`), and keeps the 2,688-byte frame from
  `0x80005e60` -- big-endian 16-bit words at the offsets `dnfw.waverider.frame`
  uses.

Steps (comma-separated): `func-src` (open MACHINE SEL), `up`, `down`, `left`,
`right`, `yes`, `no`, `png:NAME`, `wait:MILLIONS`, `turn:ENC:DELTA` (push and
turn -- what moves a value here, parameters included), `spin:ENC:DELTA` (a
plain turn: shows the value, moves nothing in this emulator, stock included),
`tap:CODE`, `press:CODE` / `release:CODE` (hold a key: TRIG 1-16 are 25-40 and
play the track), `sync:T` (the track's mirror through `0x4002549c`), `sync`
(every track through the kit-load sync `0x40025af4`), `frame:NAME` (the ISR, and
the frame it built, with the mirror and the sixteen sounds beside it),
`blocks:NAME:MILLIONS[:ENC:DELTA]` (every instruction address run), `mem:VA:N`,
`poke:VA:HEX` (write bytes: a value the audio tick would have left, say), `onpc:PC:VA:HEX`
(write them when PC next runs),
`types` (every track's `sound+0xDE`), `call:VA[:ARG...]` (enter a routine that
does not run here; ARG is a number, `kit`, `soundT`, `long@VA`, or `argN@VA[-OFF]`
-- the Nth argument of the last entry to an `--args-at VA`, less OFF -- and d0 is
reported).

`--watch-types` logs every write to any track's `sound+0xDE` with the step, PC
and the code addresses on the stack: the persistence check. The selection test
(fix/waverider-select, `docs/machine-list.md`):

    --watch-types --args-at 0x40031880 --steps "func-src,wait:20,up,up,yes,wait:20,
      down,down,down,down,yes,wait:20,png:after_yes,types,no,wait:20,func-src,
      wait:20,png:reopen,no,wait:10,call:0x4003134e:arg1@0x40031880:0,
      call:0x40041acc:arg1@0x40031880-0xf4:0:1,types,
      call:0x40041acc:arg1@0x40031880-0xf4:0:1,types,sync,sync:0,frame:f,types"
"""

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

from emulib.image import differences                           # noqa: E402
from emulib import bounded                                      # noqa: E402
from emulib.machine import SNAP, Machine                       # noqa: E402
from emulib.panel import DOWN, LEFT, NO, RIGHT, UP, YES, Panel  # noqa: E402

FUNC, SRC = (2, 0), (0, 1)             # codes 17 and 2 (code = channel * 8 + bit + 1)
KEYS = {"up": UP, "down": DOWN, "left": LEFT, "right": RIGHT, "yes": YES, "no": NO}

# the accessors the build touches, and where each keeps its type argument on entry
WATCH = {
    A(0x400DC02A): ("param_set_slot_to_id(slot, type, filter)", 8),
    A(0x400DC19A): ("permission(type, track)", 4),
    A(0x400DC15C): ("attribute byte(type)", 4),
    A(0x400DC176): ("all-tracks(type)", 4),
    A(0x400DC332): ("long name(type)", 4),
    A(0x400DC358): ("short name(type)", 4),
    A(0x400DC37E): ("name column 3(type)", 4),
    0x40059274: ("MACHINE SEL group(type)", 4),
    0x400394BE: ("the machine's parameter list(out, type)", 4),
    0x4004CC08: ("machine setter(sound, type, flag)", 8),
    0x40031880: ("MACHINE SEL commit(model, track, type)", 12),
    0x4004C30C: ("machine change: reset its parameters(sound, 1, old type, 0)", 12),
    A(0x400C24D2): ("SYN page count(type)", 4),
    A(0x400C24EE): ("SYN page descriptor(type, page)", 4),
    A(0x400C248E): ("per-machine descriptor 0x42432b24(type)", 4),
}
SETTER_WRITE = 0x4004CC94               # moveb %d2,%a0@(222)
# every `mvs.b %aN@(222),%dM` in the image (objdump of MAIN OS): site -> N
TYPE_READS = {0x400254B4: 2, 0x40031BD2: 0, 0x40031C1C: 0, 0x40036478: 0, 0x40036738: 0,
              0x40036C24: 0, 0x4004B816: 0, 0x4004CC82: 0, 0x4004DE0E: 3, A(0x400A801C): 0,
              A(0x400B1668): 0}
GETTER_RTS = 0x4003647C                 # rts of the machine-type getter 0x40036462
TRACK_GETTER_EXIT = 0x4004B81E          # getMachineType(track) 0x4004b7f2: the common exit
ISR = 0x40025E36                        # the audio frame handler: modulation, frame, send
ISR_RTE = 0x40027BC6                    # its only rte (docs/usbprobe.md)
ISR_VECTOR = 191                        # the forced interrupt that enters it
SEQ_ISR, SEQ_VECTOR = A(0x400D987A), 121   # the sequencer's timer ISR (emu_jump.py)
SEQ_CALLS_A_TICK = 4                    # its entries a tick (emu_jump.py, measured)
HEAP_FREE = A(0x40120270)                  # the heap's free (operator delete 0x4001a0d2 jumps here)
SYSEX_ROUTER, SYSEX_SENDER = A(0x4012166E), A(0x401233F2)    # docs/usbprobe.md
FRAME_BUILT = 0x400275A2                # the builder's sixteen passes are done
FRAME = 0x80005E60
FRAME_BYTES = 2688
FRAME_MACHINE = 148                     # + 2t
MIRROR, MIRROR_BYTES = 0x800068E4, 202  # the modulated per-track values the builder copies
KIT_POINTER, KIT_SYNC =0x800052A0, 0x40025AF4   # the live kit; its sixteen-track sync
TRACK_SYNC, SOUND_STRIDE = 0x4002549C, 1163      # (sound, track) -> the mirror; kit + 52 + 1163 t
MIRROR_TYPE, MIRROR_STRIDE =0x80003AF0 + 3468, 153   # the builder's per-track type byte
STACK_TOP, SENTINEL = 0x46A20000, 0x46A20400   # above BSS (0x466b74d0); Machine.write maps it
GET_SHORT_NAME = 0x400372DA             # getShortName(this, id): record + 0x30
SET_PIXEL = A(0x40113B90)                  # Bitmap::setPixel(bitmap, x, y, on), docs/display-path.md
PARAM_TABLE, PARAM_RECORDS, PARAM_BYTES = A(0x401F7F94), 321, 60


BLK_READ, BLK_WRITE = A(0x4012C59A), A(0x4012C780)
BLK_READY, BLK_SECTORS = A(0x4461B68C), A(0x4461B6B0)
STORE_SECTOR = 0x600000
REPLY_TAIL = 0x80005E40
ROUTE_OFFSET = 0xA5A                     # the frame's per-track routing words (docs/link-research.md)
TDM_TX, TDM_RX = 0x4E6E0100, 0x4E6DF100


def link16(machine, uc, K, guest_call, syms, scenario, SL, SM, WD):
    """the scenario's run: -> what was checked (see the link16: step)"""
    import random
    from unicorn import UC_HOOK_CODE
    # the +Drive, fresh for each scenario; the hooks once per machine
    shared = link16.__dict__.setdefault("shared", {})
    disk: dict[int, bytes] = {}
    io = {"reads": 0, "writes": 0}
    shared["disk"], shared["io"] = disk, io

    def blk(uc_, address, size, user):
        try:
            blk_(address, shared["disk"], shared["io"])
        except Exception as e:                  # noqa: BLE001 -- kept for the report
            shared["io"].setdefault("errors", []).append(repr(e)[:200])

    def blk_(address, disk, io):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        sector, n, buf = struct.unpack(">3I", bytes(uc.mem_read(sp + 4, 12)))
        if address == BLK_READ:
            io["reads"] += 1
            for x, left in io.get("refuse_times", {}).items():      # v1.24 (emu_pools 17): this sector's next LEFT reads refused (d0 -1)
                if left > 0 and sector <= x < sector + n // 512:
                    io["refuse_times"][x] = left - 1
                    io["wfail"] = True
                    return
            data = b"".join(disk.get(sector + k, bytes(512)) for k in range(n // 512))
            fl = io.get("flaky")                # v0.92 (emu_pools 14c): a sector that reads wrong N times, then right
            if fl:
                for k in range(n // 512):
                    if fl.get(sector + k, 0) > 0:
                        fl[sector + k] -= 1
                        data = data[:512 * k] + bytes(b ^ 0x55 for b in data[512 * k:512 * k + 512]) + data[512 * k + 512:]
            uc.mem_write(buf, data)
        else:
            io["writes"] += 1
            rf = io.get("wrefuse")              # v1.22 (notcopied): [first sector, end, times]: writes there refused (d0 -1)
            if rf and rf[2] > 0 and sector < rf[1] and sector + n // 512 > rf[0]:
                rf[2] -= 1
                io["wfail"] = True
                return
            data = bytes(uc.mem_read(buf, n))
            for k in range(n // 512):
                disk[sector + k] = data[512 * k:512 * k + 512]
            if "log" in io:                     # v0.38 (emu_pools.py): every write, in order
                io["log"].append((sector, data))
    # the stock driver does not run here: each entry becomes moveq #0,%d0 ; rts, and the
    # hook does its work first
    if not shared.get("hooked"):
        shared["hooked"] = True
        for va in (BLK_READ, BLK_WRITE):
            machine.write(va, bytes.fromhex("70004e75"))
            uc.hook_add(UC_HOOK_CODE, blk, begin=va, end=va)

        def refused(uc_, address, size, user):
            """the write blk_ refused answers -1. Here, once and for good, before the block is first translated: a hook put on this
            address by a later scenario was not called once an earlier one had had its own there and taken it off"""
            if shared["io"].pop("wfail", False):
                uc.reg_write(K.UC_M68K_REG_D0, 0xFFFFFFFF)
        uc.hook_add(UC_HOOK_CODE, refused, begin=BLK_WRITE + 2, end=BLK_WRITE + 2)
        uc.hook_add(UC_HOOK_CODE, refused, begin=BLK_READ + 2, end=BLK_READ + 2)      # v1.24: a refused read too (refuse_times)
    machine.write(BLK_READY, struct.pack(">I", 1))
    machine.write(BLK_SECTORS, struct.pack(">I", 0x3A00000))   # 29 GiB

    def long(name):
        return struct.unpack(">I", machine.read(syms[name], 4))[0]

    def call(name, *args):
        return guest_call(syms[name], *args, limit=50_000_000)

    def returned_d0():
        return guest_call.returned["d0"]

    # the DSP: its pool as words, the commands it took, the status it answers with
    pool: dict[int, int] = {}
    dsp = {"seq": None, "state": 0, "vdone": 0, "vsum": 0, "vsum2": 0, "send": None,
           "sseq": 0, "fast": 0, "slow": 0, "dropped": 0, "cmds": [], "sent_back": 0,
           "ram": 0, "ram_answer": 2 if scenario == "lowram" else 1}
    rng = random.Random(16)

    def status_out():
        h = [SM.STATUS_MAGIC | dsp["state"], (dsp["seq"] or 0) & 0xFFFF, 0, 0, dsp["ram"], 0, 0, 0, 0, 0,
             dsp["vsum"] & 0xFFFF, dsp["vsum"] >> 16, dsp["vsum2"] & 0xFFFF, dsp["vsum2"] >> 16,
             dsp["vdone"] & 0xFFFF]
        h.append((SM.LINK_SEED + sum(h)) & 0xFFFF)
        machine.write(REPLY_TAIL, struct.pack(">16H", *h))

    def command(words):
        """a command, as the DSP's recorder takes it from the command block (v0.20: by TDM)"""
        seq, cmd, a0, a1 = words[:4]
        if seq == dsp["seq"]:
            return
        dsp["seq"] = seq
        dsp["cmds"].append(cmd)
        if cmd == SM.CMD_VERIFY:
            x = y = 0
            for k in range(a0, a0 + a1):
                x = (x + pool.get(k, 0)) & 0xFFFFFFFF
                y = (y + x) & 0xFFFFFFFF
            dsp.update(vsum=x, vsum2=y, vdone=seq)
        elif cmd == SM.CMD_SEND:
            if not dsp.get("nosend"):           # (losttake F: a DSP that answers no SEND)
                dsp["send"] = [a0, a0 + a1]
        elif cmd == SM.CMD_BANKS:               # v1.23: the banks that are off on the ColdFire
            dsp["bkoff"] = a0
        elif cmd == SM.CMD_PROBE:               # v0.22: the RAM check's verdict, at once
            dsp["ram"] = dsp["ram_answer"]
        elif cmd == SM.CMD_PREVIEW:             # v0.39: (src, first, end) as asked
            dsp.setdefault("previews", []).append((a0, a1, words[4] if len(words) > 4 else 0))
        status_out()

    # v0.20: the frame's words 2650..2681 are the DSP's per-track routing; ours never
    # writes them. Each period they must be what stock's builder put there: the snapshot's
    # own, as the first period finds them
    route = {}

    def routing():
        h = struct.unpack(">16H", machine.read(0x80005E60 + ROUTE_OFFSET, 32))
        route.setdefault("stock", h)
        if h != route["stock"]:
            route["changed"] = route.get("changed", 0) + 1

    last = {}

    def tdm_in():
        for half in (0, 1):
            base = TDM_TX + (half << 11)
            raw = machine.read(base, 0x800)
            units = []
            for i in range(SM.RX_UNITS):
                x = struct.unpack_from(">I", raw, 4 * (16 * (i >> 3) + 8 + (i & 7)))[0]
                if x >> 16 != SM.TDM_TAG:
                    break
                units.append(x & 0xFFFF)
            if len(units) != SM.RX_UNITS or units[0] != SM.RX_MAGIC:
                continue
            if units[255] != (SM.LINK_SEED + sum(units[:255])) & 0xFFFF:
                raise AssertionError("a TDM packet with a bad check")
            # what the DSP decodes is what live.rx_units builds: the same units
            off, n = units[2] | units[3] << 16, units[252]
            words = [units[4 + 2 * j] | units[5 + 2 * j] << 16 for j in range(n)]
            assert SL.rx_units(off, words, units[1]) == units
            machine.write(base + 32, bytes(0x800 - 32))   # stock's memset, as each period
            if last.get(half) == units[1]:
                continue
            last[half] = units[1]
            drop = (scenario == "dead") or (scenario == "fast" and dsp["fast"] == 20 and not dsp["dropped"])
            dsp["fast"] += 1
            if drop:
                dsp["dropped"] += 1
                continue
            if 4 * off == SM.CMD_OFFSET:            # a command: exactly the block's words
                assert n == SM.CMD_WORDS, n
                dsp["cmd_packets"] = dsp.get("cmd_packets", 0) + 1
                command(words)
                continue
            assert 4 * (off + n) <= SM.CMD_OFFSET or 4 * off >= SM.CMD_OFFSET + 4 * SM.CMD_WORDS
            w_ = dsp.get("watch")                   # (savemax, saverace: what the loader sends over the take)
            if w_ and off < w_[1] and off + n > w_[0]:
                dsp.setdefault("watch_hits", []).append((hex(4 * off), n, sum(1 for x in words if x == 0)))
            for j, x in enumerate(words):
                pool[off + j] = x

    def tdm_out():
        # the DSP's SEND: TX_WORDS a block, left-justified as the DSP writes them (the
        # ColdFire's receive slots carry them right-justified: both are tried, by turns)
        if not dsp["send"]:
            for half in (0, 1):
                for i in range(64):
                    machine.write(TDM_RX + (half << 11) + 4 * (16 * (i >> 1) + 14 + (i & 1)), bytes(4))
            return
        a, b = dsp["send"]
        n = min(SM.TX_WORDS, b - a)
        words = [pool.get(a + j, 0) for j in range(n)] + [0] * (SM.TX_WORDS - n)
        u = [SM.TX_MAGIC, dsp["sseq"] & 0xFFFF, a & 0xFFFF, a >> 16]
        for x in words:
            u += [x & 0xFFFF, x >> 16]
        u += [n]
        u.append((SM.LINK_SEED + sum(u)) & 0xFFFF)
        assert len(u) == SM.TX_UNITS
        left = dsp["sseq"] & 1
        for half in (0, 1):
            for i, v in enumerate(u):
                w = (SM.TDM_TAG << 24 | v << 8) if left else (SM.TDM_TAG << 16 | v)
                machine.write(TDM_RX + (half << 11) + 4 * (16 * (i >> 1) + 14 + (i & 1)),
                              struct.pack(">I", w))
        dsp["sseq"] += 1
        dsp["sent_back"] += 1
        dsp["send"][0] += n
        if dsp["send"][0] >= b:
            dsp["send"] = None

    def period():
        tdm_out()
        guest_call(ISR)
        routing()
        tdm_in()
        status_out()        # the ISR copies the SPI reply over the tail each frame: ours again

    log = []
    out = {"scenario": scenario}
    base = WD.SMP_POOL_DDR
    # v0.22: each scenario from power-on: the RAM check first, then the image
    machine.write(syms["smp_booted"], bytes(4))
    if scenario in ("high", "lowram"):
        # an image whose second sound lies past the proven 128 MB (at 130 MB, after the
        # recordings' area): loaded when the RAM check passes (high), left out when it
        # fails (lowram), the first sound loaded either way
        snd = [[0.5 * ((k % 100) / 50 - 1) for k in range(3000)],
               [0.25 * ((k % 40) / 20 - 1) for k in range(2000)]]
        img = SL.pool_bytes(snd, base, [1.0, 1.0], [SM.FMT_I16] * 2, ["LOW", "HIGH"],
                            hole=(SM.DATA_OFFSET + 6400, (130 << 20)))
        hi_addr = struct.unpack_from("<I", img, 8 + 16)[0] - base
        assert hi_addr == 130 << 20, hex(hi_addr)
        img = bytearray(img + bytes((-len(img)) % 512))
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler2(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), adler2(hdr_dir)
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck,
                                         (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            chunk = bytes(img[512 * k:512 * k + 512])
            if any(chunk):
                disk[STORE_SECTOR + 1 + k] = chunk
        periods = 0
        while periods < 8000:
            period()
            call("smp_boot")
            periods += 1
            if all(pool.get(k // 4) == struct.unpack_from("<I", img, k)[0] for k in range(0, SM.CMD_OFFSET, 4)):
                break

        def has(lo, n):
            return all(pool.get((lo + k) // 4) == struct.unpack_from("<I", img, lo + k)[0]
                       for k in range(0, n, 4))
        low_in = has(struct.unpack_from("<I", img, 8)[0] - base, 6000)
        high_in = has(hi_addr, 4000)
        high_any = any(hi_addr // 4 <= k < (hi_addr + 4000) // 4 for k in pool)
        out.update(periods=periods, low_loaded=low_in, high_loaded=high_in, high_touched=high_any,
                   probes=dsp["cmds"].count(SM.CMD_PROBE), ram=dsp["ram"],
                   probe_first=bool(dsp["cmds"]) and dsp["cmds"][0] == SM.CMD_PROBE,
                   routing_changed=route.get("changed", 0))
        want_high = scenario == "high"
        # (a probe sent while the snapshot warmed up may arrive too: one or more, all first)
        out["ok"] = (periods < 8000 and low_in and out["probe_first"] and out["probes"] >= 1
                     and (high_in if want_high else not high_any) and not route.get("changed"))
    elif scenario in ("fast", "dead"):
        # an image on the +Drive: two sounds, one longer than a 64 KB chunk (fast) or both
        # short (dead: every TDM packet lost), and a recording kept in slot 125
        n_long = 40000 if scenario == "fast" else 900
        snd = [[0.6 * ((k * 37 % 200) / 100 - 1) for k in range(n_long)],
               [0.3 * ((k % 50) / 25 - 1) for k in range(700)]]
        img = SL.pool_bytes(snd, base, [1.0, 0.5], [SM.FMT_I16] * 2, ["SAW", "TRI"])
        img = bytearray(img + bytes((-len(img)) % 512))
        rec = bytes(rng.randrange(256) for _ in range(2 * 1000))
        rec_off = SM.REC_OFFSET + (1 << SM.REC_SLOT_SHIFT)
        struct.pack_into("<IIfI", img, 8 + 16 * (SM.REC_FIRST + 1), base + rec_off, 1000, 1.0, 1)
        import zlib  # noqa: F401
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, rec_off + len(rec), adler(hdr_dir)
        hdr = struct.pack(">5I", magic, 2, nbytes, ck, (~magic ^ nbytes ^ ck) & 0xFFFFFFFF)
        disk[STORE_SECTOR] = hdr.ljust(512, b"\0")
        for k in range(len(img) // 512):
            disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
        recp = rec + bytes((-len(rec)) % 512)
        for k in range(len(recp) // 512):
            disk[STORE_SECTOR + 1 + rec_off // 512 + k] = recp[512 * k:512 * k + 512]
        retries0 = long("smp_retries")       # (the machine runs the scenarios in turn: its count goes on)
        # v0.31: track 1 a ONESHOT on SAMP 2 (slot 1): its sample loads before slot 0's
        kit = struct.unpack(">I", machine.read(0x800052A0, 4))[0]
        if scenario == "fast" and kit:
            machine.write(kit + 52 + 0xDE, bytes([8]))
            machine.write(kit + 52 + 20 + 2 * 43, bytes([2, 0]))
        last_word = {}
        for slot in range(2):
            addr, fr, _r, _f = struct.unpack_from("<IIfI", img, 8 + 16 * slot)
            # a word in its middle: a chunk's 512-byte rounding takes in a neighbour's edge
            k = (addr - base + fr) // 4
            last_word[slot] = (k, struct.unpack_from("<I", img, k * 4)[0])
        done_at = {}
        status_out()
        periods = 0
        limit = int(os.environ.get("LINK16_LIMIT", 4000 if scenario == "fast" else 30000))
        while periods < limit:
            period()
            call("smp_boot")
            periods += 1
            for slot, (k, v) in last_word.items():
                if slot not in done_at and pool.get(k) == v:
                    done_at[slot] = periods
            if periods % 25 == 0:
                log.append([periods, long("smp_walk"), long("smp_retries"), long("smp_lstate"),
                            long("smp_tdm_sent"), len(dsp["cmds"]), io["reads"]])
            if (scenario == "dead" and periods > 100 and long("smp_lstate") == 0
                    and long("smp_booted") == 2):     # (v0.22: after the RAM check's four seconds)
                break                           # the loader gave up
            # done: the directory page (the last range) is in
            if all(pool.get(k // 4) == struct.unpack_from("<I", img, k)[0] for k in range(0, SM.CMD_OFFSET, 4)):
                break
        want = {}
        for k in range(0, len(img), 4):
            want[k // 4] = struct.unpack_from("<I", img, k)[0]
        for k in range(0, len(recp), 4):
            want[(rec_off + k) // 4] = struct.unpack_from("<I", recp, k)[0]
        # what the directory points at must all be there: frames of used slots + dir
        wrong = [k for k, v in want.items() if k * 4 < SM.CMD_OFFSET and pool.get(k) != v]
        frames_wrong = 0
        for slot in list(range(2)) + [SM.REC_FIRST + 1]:
            addr, fr, _r, fmt = struct.unpack_from("<IIfI", img, 8 + 16 * slot)
            lo = addr - base
            for k in range(lo // 4, (lo + fr * 2 + 3) // 4):
                if pool.get(k) != want.get(k, 0):
                    frames_wrong += 1
        out.update(periods=periods, dir_wrong=len(wrong), frames_wrong=frames_wrong,
                   walk=long("smp_walk"), retries=long("smp_retries"),
                   tdm_sent=long("smp_tdm_sent"), fast=dsp["fast"], dropped=dsp["dropped"],
                   cmd_packets=dsp.get("cmd_packets", 0), verifies=dsp["cmds"].count(SM.CMD_VERIFY),
                   hi=long("smp_hi"), disk_reads=io["reads"], disk_writes=io["writes"],
                   disk_errors=io.get("errors", [])[:3], routing_changed=route.get("changed", 0),
                   lstate=long("smp_lstate"))
        out["loaded_at"] = done_at
        if "smp_l_order" in syms:               # (v0.65: u16 global slots)
            out["order"] = list(struct.unpack(">2H", machine.read(syms["smp_l_order"], 4)))
        if scenario == "fast":
            out["ok"] = (not wrong and not frames_wrong and periods < limit and out["cmd_packets"] > 0
                         and not route.get("changed"))
            # v0.31: the kit's sample first (slot 1, though slot 0 comes first in the image)
            out["kit_first"] = bool(kit) and 1 in done_at and 0 in done_at and done_at[1] < done_at[0]
            out["ok"] = out["ok"] and out["kit_first"]
        else:
            # nothing gets through: the loader tries each chunk seven times and stops, and
            # the frame stays stock's
            out["ok"] = (periods < limit and out["lstate"] == 0 and out["retries"] - retries0 == 7
                         and not dsp["cmds"] and not route.get("changed"))
        if scenario == "fast":                  # v0.22: the RAM check came first
            out["ok"] = out["ok"] and dsp["cmds"][0] == SM.CMD_PROBE
    elif scenario == "slices":
        # v0.23: SLICE's editor's side: a 3 s int16 sample with four hits on the +Drive,
        # loaded; read back (smp_analyse, a chunk a pass: its transients found where the
        # hits are); a slice table set (smp_slices_set): the slice area's sectors written
        # on the +Drive, the DSP given the table before the entry that points at it (bit
        # 16, the count), and the table read back the same (smp_slices_get)
        n = 144000
        hits = [0, 36000, 72000, 108000]
        snd = [0.0] * n
        for h in hits:
            for k in range(6000):
                snd[h + k] = 0.8 * ((k * 37 % 50) / 25 - 1) * (1 - k / 6000)
        img = SL.pool_bytes([snd], base, [1.0], [SM.FMT_I16], ["HITS"])
        img = bytearray(img + bytes((-len(img)) % 512))
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler3(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), adler3(hdr_dir)
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck,
                                         (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
        periods = 0
        while periods < 3000:
            period()
            call("smp_boot")
            periods += 1
            # (booted too: the scenarios share one machine, and one before may leave its own load's DONE in smp_lstate)
            if long("smp_booted") == 2 and long("smp_lstate") == 4:
                break
        loaded = long("smp_booted") == 2 and long("smp_lstate") == 4
        call("smp_analyse", 0)
        for _ in range(400):
            call("smp_boot")
            call("smp_analysis", 0)
            if returned_d0() == 2:
                break
        an = returned_d0()
        buf = STACK_TOP - 0x2000
        call("smp_onsets", buf, 16)
        nos = returned_d0()
        ons = list(struct.unpack(f">{nos}I", machine.read(buf, 4 * nos))) if 0 < nos <= 16 else []
        table = [0, 30000, 0, 36000, 70000, 40000, 72000, 140000, 72000]
        machine.write(buf, struct.pack(">9I", *table))
        call("smp_slices_set", 0, buf, 3)
        set_rc = returned_d0()
        sent_at = len(dsp["cmds"])
        order = []
        area = SM.SLICE_AREA // 4
        for _ in range(3000):
            period()
            call("smp_boot")
            got_area = all(pool.get(area + j) == table[j] for j in range(9))
            e = pool.get((8 + 12) // 4, 0)
            if got_area and "area" not in order:
                order.append("area")
            if (e >> 16) & 1 and "entry" not in order:
                order.append("entry")
            if len(order) == 2 and long("smp_lstate") == 4:
                break
        machine.write(buf, bytes(4 * 9))
        call("smp_slices_get", 0, buf)
        back_n = returned_d0()
        back = list(struct.unpack(">9I", machine.read(buf, 36)))
        sec = SM.SLICE_AREA // 512
        on_disk = disk.get(STORE_SECTOR + 1 + sec, bytes(512))[:36]
        out.update(loaded=loaded, analysis=an, onsets=ons, set=set_rc, order=order, back_n=back_n,
                   back=back, disk_table=list(struct.unpack("<9I", on_disk)),
                   entry_word=hex(pool.get((8 + 12) // 4, 0)), routing_changed=route.get("changed", 0))
        near = all(any(abs(o - h) <= 400 for o in ons) for h in hits)
        out["ok"] = (loaded and an == 2 and near and len(ons) == 4 and set_rc == 0
                     and order == ["area", "entry"] and back_n == 3 and back == table
                     and out["disk_table"] == table and not route.get("changed"))
    elif scenario == "stereo":
        # stereo (v0.54-t1's field reports, docs/stereo-assessment.md): a stereo sample (format 2,
        # int16 L R) on the +Drive beside a mono one, as after a power cycle. Hits 0 and 2 are on
        # its L side only, hits 1 and 3 on its R side only. Checked: the loader gives the DSP every
        # byte of both (4 bytes a frame for the stereo one) and the directory with its format;
        # SLICE's read runs to its end (v0.54-t1: NO SAMPLE) and finds all four hits (the louder
        # side); the editor's frames are (L + R) / 2 of the sample's own; the slot says stereo
        n = 96000
        hits = [0, 24000, 48000, 72000]
        st_l, st_r = [0.0] * n, [0.0] * n
        for j, h in enumerate(hits):
            for k in range(6000):
                (st_l if j % 2 == 0 else st_r)[h + k] = 0.8 * ((k * 37 % 50) / 25 - 1) * (1 - k / 6000)
        mono_s = [0.3 * ((k % 50) / 25 - 1) for k in range(700)]
        img = SL.pool_bytes([list(zip(st_l, st_r)), mono_s], base, [1.0, 1.0], [SM.FMT_I16S, SM.FMT_I16], ["WIDE", "TRI"])
        img = bytearray(img + bytes((-len(img)) % 512))
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler_st(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), adler_st(hdr_dir)
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck,
                                         (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
        periods = 0
        # (the scenarios run in turn on one machine: the one before leaves the loader done, state 4,
        # with its own pool; this +Drive and this DSP are new, and the loader starts again once it
        # sees them. Loaded is state 4 again after that restart, not the state left over)
        restarted = long("smp_lstate") != 4
        while periods < 6000:
            period()
            call("smp_boot")
            periods += 1
            restarted = restarted or long("smp_lstate") != 4
            if restarted and long("smp_lstate") == 4:
                break
        loaded = restarted and long("smp_lstate") == 4
        frames_wrong, dir_wrong = 0, 0
        # v1.25: a build without stereo gives the DSP the stereo sample's mono mix, (L + R) >> 1, and an entry that says mono
        fold = not SM.STEREO and "smp_fold_on" in syms
        want = bytearray(img)

        def put_fold(w, at, f0, nf, to):        # frames [f0, f0 + nf) of the sample at AT, folded to TO
            v = struct.unpack_from(f"<{2 * nf}h", img, at + 4 * f0)
            struct.pack_into(f"<{nf}h", w, to, *((v[2 * i] + v[2 * i + 1]) >> 1 for i in range(nf)))
        if fold:
            at0 = struct.unpack_from("<I", img, 8)[0] - base
            put_fold(want, at0, 0, n, at0)
            want[8 + 12] = SM.FMT_I16
        for slot in range(2):
            addr, fr, _r, fmt = struct.unpack_from("<IIfI", want, 8 + 16 * slot)
            lo = addr - base
            for k in range(lo // 4, (lo + fr * (4 if fmt & 0xFF == SM.FMT_I16S else 2) + 3) // 4):
                if pool.get(k) != struct.unpack_from("<I", want, 4 * k)[0]:
                    frames_wrong += 1
            for k in range((8 + 16 * slot) // 4, (8 + 16 * slot) // 4 + 4):
                if pool.get(k) != struct.unpack_from("<I", want, 4 * k)[0]:
                    dir_wrong += 1
        call("smp_slot_fmt", 0)
        fmt0 = returned_d0()
        call("smp_analyse", 0)
        an_rc = returned_d0()
        for _ in range(600):
            call("smp_boot")
            call("smp_analysis", 0)
            if returned_d0() == 2:
                break
        an = returned_d0()
        buf = STACK_TOP - 0x2000
        call("smp_onsets", buf, 16)
        nos = returned_d0()
        ons = list(struct.unpack(f">{nos}I", machine.read(buf, 4 * nos))) if 0 < nos <= 16 else []
        f0, nf = 24000 - 64, 256                # across the second hit's start (R only there)
        call("smp_frames_read", 0, f0, nf)
        ptr = returned_d0()
        got = list(struct.unpack(f"<{nf}h", machine.read(ptr, 2 * nf))) if ptr else []
        q = lambda x: max(-32768, min(32767, round(x * 32768)))        # noqa: E731
        want_f = [(q(st_l[f0 + i]) + q(st_r[f0 + i])) >> 1 for i in range(nf)]
        near = all(any(abs(o - h) <= 400 for o in ons) for h in hits)
        out.update(loaded=loaded, periods=periods, frames_wrong=frames_wrong, dir_wrong=dir_wrong, fmt0=fmt0,
                   analyse_rc=an_rc, analysis=an, onsets=ons, frames_read=bool(ptr), frames_same=got == want_f,
                   frames_sound=max((abs(x) for x in got), default=0), routing_changed=route.get("changed", 0))
        out["ok"] = (loaded and not frames_wrong and not dir_wrong and fmt0 == SM.FMT_I16S and an_rc == 0 and an == 2
                     and near and len(ons) == 4 and bool(ptr) and got == want_f and out["frames_sound"] > 5000
                     and not route.get("changed"))
        if fold:
            # trimmed: its frames start at another place in their sector, so the DSP's mix goes over again, then its entry
            s_, e_ = 1002, 90000
            call("smp_trim", 0, s_, e_)
            trim_rc = returned_d0()
            for _ in range(3000):
                period()
                call("smp_boot")
                a_d = pool.get(2)
                if a_d == base + ((at0 + 4 * s_) & ~511) + ((at0 + 4 * s_) & 511) // 2 and long("smp_lstate") == 4:
                    break
            ta = at0 + 4 * s_
            to = (ta & ~511) + (ta & 511) // 2
            w2 = bytearray(len(img))
            put_fold(w2, at0, s_, e_ - s_, to)
            ent = [pool.get(2 + i) for i in range(4)]
            t_wrong = sum(1 for k in range(to // 4, (to + 2 * (e_ - s_)) // 4) if pool.get(k) != struct.unpack_from("<I", w2, 4 * k)[0])
            lo_s = at0 // 512                   # the +Drive keeps both sides
            kept = all(disk.get(STORE_SECTOR + 1 + k) == bytes(img[512 * k:512 * k + 512]) for k in range(lo_s, len(img) // 512))
            out.update(trim_rc=trim_rc, trim_entry=[hex(x or 0) for x in ent], trim_wrong=t_wrong, image_kept=kept)
            out["ok"] = (out["ok"] and trim_rc == 0 and ent[0] == base + to and ent[1] == e_ - s_ and ent[3] & 0xFF == SM.FMT_I16
                         and t_wrong == 0 and kept)
    elif scenario == "slicebusy":
        # v0.40 (a user: "sometimes EDIT SLICE POINTS or CREATE SLICE GRID returns CANNOT READ
        # IT ... the slices are created on page 2 without the Slice Editor opening ...
        # repeatedly selecting eventually works"): the SLICE menu driven through slc_pop (the
        # UI queue's items, as rec.c's smp_ui_pop hands them over) and slc_poll after smp_boot
        # each UI pass (page.c's wr_poll), EDIT SLICE POINTS and CREATE SLICE GRID (TR.DET OFF
        # and ON, after CLEAR SLICE GRID and not) again and again while other work is in
        # flight: the loader still loading the pool, the recorder's TRIM read of another
        # slot running, LOAD TO PROJECT queued, a +DRIVE preview, chunk reads refused by the
        # +Drive's driver, a take saved and normalised into the sliced slot, a project switch
        # dropping the read. Every attempt must reach the editor (a grid made first), no
        # CANNOT READ IT, its waveform the slot's frames as the +Drive holds them at the end.
        # Then the editor's LINKED points (the DT2's, knob A): START moves the previous end,
        # END the next start, neighbours kept a frame wide; UNLINKED as before
        sys.path.insert(0, str(HERE.parent / "tools"))
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        hits = [0, 50000, 100000, 150000]
        n0, n1 = 200000, 150000                # (n1: TRIM's read, more than a chunk)
        s0 = [0.0] * n0
        for h in hits:
            for k in range(6000):
                s0[h + k] = 0.8 * ((k * 37 % 50) / 25 - 1) * (1 - k / 6000)
        s1 = [0.3 * ((k * 13 % 70) / 35 - 1) for k in range(n1)]
        img = SL.pool_bytes([s0, s1], base, [1.0, 1.0], [SM.FMT_I16] * 2, ["HITS", "LONG"])
        img = bytearray(img + bytes((-len(img)) % 512))
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler4(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), adler4(hdr_dir)
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck,
                                         (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            chunk = bytes(img[512 * k:512 * k + 512])
            if any(chunk):
                disk[STORE_SECTOR + 1 + k] = chunk
        # the +Drive's driver refusing reads: io["refuse"] reads into the analysis stage
        # fail (d0 -1 at its rts), as a CMD18 error would
        stage3 = SM.MIRROR + 0x40000
        io["refuse"] = 0
        io["refused"] = 0

        def at_rts(uc_, address, size, user):
            if shared["io"].pop("fail_now", False):
                uc.reg_write(K.UC_M68K_REG_D0, 0xFFFFFFFF)

        def at_read(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            _sec, _n, b_ = struct.unpack(">3I", bytes(uc.mem_read(sp + 4, 12)))
            io_ = shared["io"]
            if b_ == stage3 and io_.get("refuse", 0) > 0:
                io_["refuse"] -= 1
                io_["refused"] = io_.get("refused", 0) + 1
                io_["fail_now"] = True
        h_rts = uc.hook_add(UC_HOOK_CODE, at_rts, begin=BLK_READ + 2, end=BLK_READ + 2)
        h_rd = uc.hook_add(UC_HOOK_CODE, at_read, begin=BLK_READ, end=BLK_READ)
        for _ in range(300):                    # past the boot's RAM check: the directory read,
            period()                            # the loader starts on the frames (left loading)
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        call("smp_slot_frames", 0, 0)
        booted = long("smp_booted") == 2 and returned_d0() == n0
        # the track: the active one a SLICE track on SAMP 1 (slot 0), its page up
        kit_ = struct.unpack(">I", machine.read(0x800052A0, 4))[0]
        trk = machine.read(A(0x42431A6C), 1)[0] & 15
        snd_ = kit_ + 52 + 1163 * trk
        rec_ = struct.unpack(">3i", machine.read(A(0x401F7F94) + 60 * SM.SAMP_REC, 12))
        machine.write(snd_ + 0xDE, bytes([13]))
        machine.write(snd_ + 20 + 2 * rec_[1], struct.pack(">H", (1 + (rec_[2] >> 8)) << 8))
        item = SENTINEL + 0x3000                # (above the call stack)
        S_OFF, S_MENU, S_GRID, S_WAIT, S_EDIT = 0, 1, 2, 3, 4

        def pop(kind, code, flags_or_d):
            it = bytearray(12)
            it[0] = kind
            struct.pack_into(">I", it, 4, code)
            if kind == 1:
                it[8] = flags_or_d & 0xFF
            else:
                struct.pack_into(">I", it, 8, flags_or_d)
            machine.write(item, bytes(it))
            call("slc_pop", item)

        def key(code):
            pop(0, code, 0x01)
            pop(0, code, 0x10)

        def page_seen():
            """the SLICE page up, as smp_page_draw leaves it: v0.42's slice.c also needs the
            screen last drawn to have drawn it (slc_seen_draw == wr_draws) and, for a menu
            already open, the track it opened on (this scenario draws no screen)"""
            machine.write(syms["slc_page_seen"], struct.pack(">i", 1))
            if "slc_seen_draw" in syms and "wr_draws" in syms:
                machine.write(syms["slc_seen_draw"], machine.read(syms["wr_draws"], 4))
                machine.write(syms["slc_open_track"], struct.pack(">I", trk))

        def knob(code, d):
            pop(1, code, d)

        def ui_pass():
            period()
            call("smp_boot")
            call("slc_poll")

        def state():
            return long("slc_state")

        def slot0():
            d_ = machine.read(SM.MIRROR + 8, 16)
            return struct.unpack("<II", d_[:8])

        def hires_want():
            """HIRES as analyse_poll makes it from slot 0's frames on the +Drive now"""
            addr, fr = slot0()
            lo = addr - base
            raw = b"".join(disk.get(STORE_SECTOR + 1 + (lo >> 9) + k, bytes(512))
                           for k in range((fr * 2 + (lo & 511) + 511) // 512))[lo & 511:(lo & 511) + 2 * fr]
            hw = [0] * 1024
            vals = struct.unpack(f"<{fr}h", raw)
            for i, v in enumerate(vals):
                col = (i >> 6) * 1024 // ((fr >> 6) + 1)
                pk = min(abs(v), 32767) >> 7
                if col < 1024 and pk > hw[col]:
                    hw[col] = pk
            return bytes(hw)
        attempts = []

        def attempt(what, kind, during=None, limit=1500):
            """open KIND (edit, grid-off, grid-on, clear+grid-off) with the menu; DURING(pass)
            each pass while it waits. -> its record"""
            page_seen()
            machine.write(syms["slc_stock_asked"], bytes(4))
            fails0 = long("slc_fails") if "slc_fails" in syms else 0
            if kind == "clear":
                key(10)
                for _ in range(4):
                    key(14)
                key(10)                         # CLEAR SLICE GRID
                ui_pass()
                kind = "grid-off"
            key(10)                             # YES on the page: the SLICE menu
            opened = state() == S_MENU
            if kind == "edit":
                key(10)
            else:
                key(14)
                key(10)                         # CREATE SLICE GRID's dialog
                knob(8, 1 if kind == "grid-on" else -1)
                key(10)
            passes = 0
            while state() == S_WAIT and passes < limit:
                if during:
                    during(passes)
                ui_pass()
                passes += 1
            st_ = state()
            ns = long("slc_ns")
            buf_ = SENTINEL + 0x3400
            call("smp_slices_get", 0, buf_)
            got = returned_d0()
            call("smp_analysis", 0)
            an_ = returned_d0()
            call("smp_analysis_slot")
            an_slot = returned_d0()
            wave = an_ == 2 and an_slot == 0 and machine.read(SM.MIRROR + 0x78000, 1024) == hires_want()
            fails = (long("slc_fails") if "slc_fails" in syms else 0) - fails0
            r_ = {"what": what, "kind": kind, "menu": opened, "editor": st_ == S_EDIT, "passes": passes,
                  "ns": ns, "kept": got, "wave": wave, "fails": fails}
            r_["ok"] = bool(opened and st_ == S_EDIT and fails == 0 and wave
                            and (kind == "edit" or (ns == got and ns >= 1))
                            and (kind != "grid-off" or ns == long("slc_grid_n")))
            if st_ == S_EDIT:
                key(12)                         # NO: the editor closes (its edit kept)
            elif st_ != S_OFF:
                key(12)
                ui_pass()
            for _ in range(3):
                ui_pass()
            attempts.append(r_)
            print(f"    slicebusy attempt {len(attempts)}: {r_}", flush=True)
            return r_
        attempt("plain", "edit")
        attempt("plain", "grid-off")
        attempt("plain", "grid-on")
        attempt("again at once", "edit")
        attempt("again at once", "grid-on")
        # the recorder's TRIM read of another slot (rec.c starts one on each saved take)
        for kind in ("edit", "grid-off", "grid-on"):
            call("smp_analyse", 1)
            attempt("TRIM's read running", kind)
        call("smp_analyse", 1)
        attempt("TRIM's read running, after CLEAR SLICE GRID", "clear")
        attempt("after CLEAR SLICE GRID", "clear")
        # the library: two samples sent; LOAD TO PROJECT queued, a +DRIVE preview
        bufx = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b_, n_, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b_, n_)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(bufx, msg)
            replies.clear()
            call("smp_rx", bufx, len(msg), 2)
            if not replies:
                return None, b""
            m_ = unpack7(replies[-1][6:-1])
            return m_[3], m_[4:]

        def adler(b, s_=1):
            a_, b_ = s_ & 0xFFFF, s_ >> 16
            for x in b:
                a_ = (a_ + x) % 65521
                b_ = (b_ + a_) % 65521
            return b_ << 16 | a_

        def lib_send(name, folder, data):
            st, r = sx(18, struct.pack("<IBBI", len(data) // 2, 1, folder, 0x3F800000) + name.encode())
            if st != 0:
                return None
            idx = struct.unpack_from("<II", r)[0]
            for o in range(0, len(data), 300):
                if sx(19, struct.pack("<I", o) + data[o:o + 300])[0] != 0:
                    return None
            return idx if sx(20, struct.pack("<I", adler(data)))[0] == 0 else None
        machine.write(syms["smp_lib_state"], bytes(4))
        _st, rf = sx(17, b"SLC")
        libs = [lib_send(f"SLC{j}", rf[0] if rf else 0, bytes(rng.randrange(1, 256) for _ in range(2 * 3000)))
                for j in range(2)]
        uc.hook_del(hs)
        lib_ok = all(x is not None for x in libs)
        if lib_ok:
            call("smp_lib_load", libs[0])
            attempt("LOAD TO PROJECT queued", "edit")
            call("smp_lib_load", libs[1])
            attempt("LOAD TO PROJECT queued", "grid-on")
            call("smp_lib_preview", libs[1])
            attempt("a +DRIVE preview", "grid-off")
            call("smp_lib_preview", libs[0])
            attempt("a +DRIVE preview", "edit")
        # the +Drive refusing reads: two in a row, then five
        io["refuse"] = 2
        attempt("2 chunk reads refused", "edit")
        io["refuse"] = 5
        attempt("5 chunk reads refused", "grid-on")
        io["refuse"] = 10                       # (more than link.c's 8 tries: the menu starts it again)
        attempt("10 chunk reads refused", "grid-off")
        io["refuse"] = 0
        # a take saved into the sliced slot and normalised (its peak 3,000 of 32,767): the
        # menus opened at once, then mid-way through its normalising
        place, tfr = 8 << 20, 60000
        toff = SM.REC_OFFSET + place

        def take(seed):
            for k in range(tfr // 2):
                a_ = ((k * seed) % 600) * 10 - 3000
                b_ = ((k * seed + 7) % 600) * 10 - 3000
                pool[toff // 4 + k] = (a_ & 0xFFFF) | (b_ & 0xFFFF) << 16
            call("smp_save_recording", 0, place, tfr, 1)
        take(11)
        attempt("a take into the slot, just saving", "edit", limit=6000)
        take(13)
        call("smp_norm_state")
        for _ in range(4000):                   # on to its normalising
            ui_pass()
            call("smp_norm_state")
            if returned_d0():
                break
        attempt("a take into the slot, normalising", "grid-off", limit=6000)
        # a project switch drops the read (pools.c's smp_pl_quiesce) once it is under way
        sw = {"done": 0}

        def switch(pass_):
            call("smp_analysis", 0)
            if not sw["done"] and returned_d0() == 1:
                call("smp_analysis_slot")
                if returned_d0() == 0:
                    call("smp_pl_quiesce")
                    sw["done"] = 1
        attempt("a project switch mid-read", "edit", during=switch)
        switched = sw["done"]
        sw["done"] = 0
        attempt("a project switch mid-read", "grid-on", during=switch)
        switched += sw["done"]
        # v0.40 review: while the menu waits (READING THE SAMPLE, up to 2 minutes) the transport
        # is stock's, as under stock's own menus (RECORD, PLAY, STOP: slc_pop hands them on,
        # press and release); every other key and knob stays the menu's; NO still leaves.
        # (939cbc42 took them all: PLAY/STOP dead for as long as the read waited)
        tp = {"seen": 0}

        def transport(pass_):
            if tp["seen"] or state() != S_WAIT:
                return
            tp["seen"] = 1
            got_ = {}
            for code in (19, 20, 21, 11, 15):
                for fl, nm in ((0x01, "press"), (0x10, "release")):
                    pop(0, code, fl)
                    got_[f"{code} {nm}"] = returned_d0()
            pop(1, 5, 1)
            got_["knob E"] = returned_d0()
            tp["got"], tp["waiting"] = got_, state() == S_WAIT
        io["refuse"] = 3                        # (a read that takes a few tries: the wait lasts)
        tr_ = attempt("the transport while it waits", "edit", during=transport)
        io["refuse"] = 0
        g_ = tp.get("got", {})
        transport_ok = bool(tp["seen"] and tp.get("waiting") and tr_["ok"]
                            and all(g_[f"{c} {n}"] == 0 for c in (19, 20, 21) for n in ("press", "release"))
                            and all(g_[f"{c} {n}"] == 1 for c in (11, 15) for n in ("press", "release"))
                            and g_["knob E"] == 1)
        attempts.pop()                          # (judged here, with its keys)
        # NO still leaves the wait
        page_seen()
        machine.write(syms["slc_stock_asked"], bytes(4))
        io["refuse"] = 3
        key(10)
        key(10)
        ui_pass()
        waiting_ = state() == S_WAIT
        key(20)
        key(12)
        no_leaves = waiting_ and state() == S_OFF
        io["refuse"] = 0
        for _ in range(40):
            ui_pass()
        out["transport_while_waiting"] = {"keys": g_, "ok": transport_ok, "no_leaves": no_leaves}
        print(f"    slicebusy transport: {out['transport_while_waiting']}", flush=True)
        uc.hook_del(h_rts)
        uc.hook_del(h_rd)
        # LINKED (the DT2's default) and UNLINKED in the editor, on an even grid of 16
        lk = {}
        if "slc_linked" in syms:
            page_seen()
            key(10)
            key(14)
            key(10)
            knob(8, -1)
            key(10)
            for _ in range(400):
                if state() != S_WAIT:
                    break
                ui_pass()

            def tb():
                return list(struct.unpack(">48I", machine.read(syms["slc_sl"], 192)))
            nfr = long("slc_nfr")
            stp = max(1, nfr // 128)
            t0 = tb()
            lk["linked default"] = long("slc_linked") == 1
            key(15)                             # RIGHT: slice 2
            knob(5, 3)                          # E: its start on, the previous end with it
            t1 = tb()
            lk["START moves the previous END"] = (t1[3] == t0[3] + 3 * stp and t1[1] == t1[3]
                                                  and t1[4] == t0[4] and t1[0] == t0[0])
            knob(8, 2)                          # H: its end on, the next start with it
            t2 = tb()
            lk["END moves the next START"] = (t2[4] == t1[4] + 2 * stp and t2[6] == t2[4]
                                              and t2[7] == t1[7] and t2[5] >= t2[3])
            knob(5, -100)                       # far back: stops a frame past slice 1's start
            t3 = tb()
            lk["START bounded by the previous slice"] = t3[3] == t3[0] + 1 and t3[1] == t3[3] and t3[2] < t3[1]
            knob(8, 100)                        # far on: stops a frame before slice 3's end
            t4 = tb()
            lk["END bounded by the next slice"] = t4[4] == t4[7] - 1 and t4[6] == t4[4] and t4[8] >= t4[6]
            knob(1, 1)                          # A: UNLINKED
            lk["A unlinks"] = long("slc_linked") == 0
            knob(5, 3)
            knob(8, -3)
            t5 = tb()
            lk["UNLINKED: neighbours stay"] = (t5[1] == t4[1] and t5[6] == t4[6] and t5[3] == t4[3] + 3 * stp
                                              and t5[4] == t4[4] - 3 * stp)
            knob(1, -1)
            lk["A links again"] = long("slc_linked") == 1
            key(12)
        out.update(booted=booted, lib=lib_ok, refused=io.get("refused", 0), switched=switched, attempts=attempts,
                   bad=[a_ for a_ in attempts if not a_["ok"]], linked=lk)
        out["ok"] = bool(booted and lib_ok and attempts and all(a_["ok"] for a_ in attempts)
                         and io.get("refused", 0) >= 17 and switched == 2 and lk and all(lk.values())
                         and transport_ok and no_leaves)
    elif scenario == "lib":
        # v0.31: the +Drive's library over SysEx (csrc/sampler/lib.c): a folder made (the
        # library formatted on that first write), two samples sent and read back byte for
        # byte, one deleted and a third sent into its hole, everything read again from the
        # +Drive as at power-on; every write inside the library's region; then a device too
        # small for it: nothing written at all
        sys.path.insert(0, str(HERE.parent / "tools"))
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        LIB, LIB_DATA = 0x700000, 0x700000 + 1 + 256 + 4
        buf = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b, n, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b, n)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(buf, msg)
            replies.clear()
            call("smp_rx", buf, len(msg), 2)
            if not replies:
                return None, b""
            m = unpack7(replies[-1][6:-1])
            return m[3], m[4:]

        def adler(b, s=1):
            a_, b_ = s & 0xFFFF, s >> 16
            for x in b:
                a_ = (a_ + x) % 65521
                b_ = (b_ + a_) % 65521
            return b_ << 16 | a_

        def send(name, folder, data):
            frames = len(data) // 2
            st, r = sx(18, struct.pack("<IBBI", frames, 1, folder, 0x3F800000) + name.encode())
            if st != 0:
                return None
            idx, at = struct.unpack_from("<II", r)
            for o in range(0, len(data), 300):
                st, _ = sx(19, struct.pack("<I", o) + data[o:o + 300])
                if st != 0:
                    return None
            st, r = sx(20, struct.pack("<I", adler(data)))
            return (idx, at) if st == 0 else None

        for _ in range(200):                    # past the boot's RAM check: the library is read
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        st0, info0 = sx(16)
        st_f, rf = sx(17, b"DRUMS")
        a = bytes(rng.randrange(256) for _ in range(6000))
        b = bytes(rng.randrange(256) for _ in range(2000))
        c = bytes(rng.randrange(256) for _ in range(1000))
        ra = send("KICK A", rf[0] if rf else 0, a)
        rb = send("SNARE B", 0, b)
        st_d, _ = sx(22, struct.pack("<H", ra[0] if ra else 0))
        rc = send("HAT C", 0, c)

        def on_disk(at, n):
            return b"".join(disk.get(at + k, bytes(512)) for k in range((n + 511) // 512))[:n]
        machine.write(syms["smp_lib_state"], bytes(4))      # as at power-on: read it all again
        st_l, lst = sx(21, struct.pack("<H", 0))
        names = [lst[4 + 31 * j + 7:4 + 31 * j + 31].split(b"\0")[0].decode() for j in range(4)] if lst else []
        wrote = sorted(disk)
        out.update(info0=list(struct.unpack_from("<5I", info0)) if info0 else None, folder=rf[0] if rf else None,
                   a=ra, b=rb, c=rc, delete=st_d, names=names,
                   writes=long("smp_lib_writes"), lowest_write=hex(wrote[0]) if wrote else None)
        ok = (st0 == 0 and out["info0"] and out["info0"][0] == 1 and st_f == 0 and rf[0] == 2
              and ra and rb and rc and ra[1] == LIB_DATA and rc[1] == LIB_DATA and rc[0] == ra[0]
              and rb[1] >= LIB_DATA + 12 and st_d == 0
              and on_disk(rb[1], len(b)) == b and on_disk(rc[1], len(c)) == c
              and names[:2] == ["HAT C", "SNARE B"]
              # (v0.38: and the per-project pools' first power-on, its superblock and legacy list:
              # their own region, csrc/sampler/pools.c, checked by the `pools` scenario)
              # (v0.43: and folders 64..127's header and four sectors, lib.c LIB_HI_AT, written
              # when the library is made; v0.45: the extension's header, lib.c LIB_X_AT, cleared then
              # so an older library's extension never counts again)
              and all(s >= LIB or 0x6D0000 <= s < 0x6E0300 or 0x6FF800 <= s < 0x6FF80E    # (v1.20: and 128..249's, LIB_H2_AT 0x6FF805: a header and eight sectors)
                      or 0x6F0000 <= s < 0x6F0701 for s in wrote))
        # v1.20 (250 folders, not a multiple of the four or 64 a reply holds): the last replies end at 249, the rest empty
        ends = {}
        for name_, cmd_, at_, off_, step_ in (("FOLDERS", 23, 248, 0, 0), ("FTAILS", 35, 248, 0, 0), ("TREE", 31, 192, 1, 0)):
            st_e, r_e = sx(cmd_, bytes([at_]))
            ends[name_] = [st_e, len(r_e), r_e.hex() if cmd_ != 31 else r_e[1 + 58:].hex()]
        out["last_folders"] = ends
        ok = ok and ends["FOLDERS"] == [0, 96, "00" * 96] and ends["FTAILS"] == [0, 28, "00" * 28] and ends["TREE"] == [0, 65, "ff" * 6]
        out["outside"] = [hex(s) for s in wrote if not (s >= LIB or 0x6D0000 <= s < 0x6E0300 or 0x6FF800 <= s < 0x6FF805
                                                        or 0x6F0000 <= s < 0x6F0701)]
        # LOAD TO PROJECT: SNARE B and HAT C into the first empty pool slots (no pool yet:
        # a directory made), each slot's frames on the +Drive's pool image and sent to the DSP
        lp_ok = False
        if "smp_lib_load" in syms and rb and rc:
            call("smp_lib_load", rb[0])
            call("smp_lib_load", rc[0])
            for _ in range(4000):
                period()
                call("smp_boot")
                if long("smp_lp_done") >= 2 and long("smp_lstate") in (0, 4):
                    break
            for _ in range(200):                # the second slot to the DSP, the directory saved
                period()
                call("smp_boot")
            d = b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(8))
            ents = [struct.unpack_from("<IIfI", d, 8 + 16 * s) for s in range(2)]
            nms = [d[SM.NAMES_OFFSET + SM.NAME_BYTES * s:SM.NAMES_OFFSET + SM.NAME_BYTES * (s + 1)].split(b"\0")[0].decode()
                   for s in range(2)]

            def img_at(addr, n):
                lo = addr - base
                return b"".join(disk.get(STORE_SECTOR + 1 + lo // 512 + k, bytes(512)) for k in range((n + 511) // 512))[:n]

            def dsp_at(addr, n):
                lo = (addr - base) // 4
                return b"".join(struct.pack("<I", pool.get(lo + j, 0)) for j in range((n + 3) // 4))[:n]
            out.update(lp_done=long("smp_lp_done"), lp_full=long("smp_lp_full"), lp_names=nms,
                       lp_frames=[e[1] for e in ents])
            lp_ok = (long("smp_lp_done") == 2 and nms == ["SNARE B", "HAT C"] and [e[1] for e in ents] == [1000, 500]
                     and img_at(ents[0][0], 2000) == b and img_at(ents[1][0], 1000) == c
                     and dsp_at(ents[0][0], 2000) == b and dsp_at(ents[1][0], 1000) == c
                     and all(s >= STORE_SECTOR for s in disk))
        out["load_to_project"] = lp_ok
        ok = ok and lp_ok
        # v0.84 (kittito: ticked samples not all loaded; moog: "nothing happens" with the pool
        # full): 20 samples asked to load at once: the queue takes all 20 and all 20 land in the
        # pool (v0.31..v0.83's queue held 16 and dropped the rest); then the pool refusing one:
        # the title bar's POOL FULL said once, with how many were let go
        many_ok = False
        if "smp_fb_load_project" in syms:
            ks = []
            for j in range(20):
                r_ = send(f"MANY {j:02d}", 0, bytes(rng.randrange(256) for _ in range(400)))
                ks.append(r_[0] if r_ else None)
            done0 = long("smp_lp_done")
            q0 = long("smp_lp_queued")
            # (the browser's own LOAD TO PROJECT, ticks and keys, is emu_drive_nest.py's: from the UI
            # it queues every tick; here the queue itself takes 20 and the pool gets all 20)
            for k_ in ks:
                if k_ is not None:
                    call("smp_lib_load", k_)
            queued = long("smp_lp_queued") - q0
            for _ in range(20000):
                period()
                call("smp_boot")
                call("smp_fb_load_poll")
                if long("smp_lp_done") - done0 >= 20 and long("smp_lstate") in (0, 4):
                    break
            loaded = long("smp_lp_done") - done0
            told0 = long("smp_lp_told")
            machine.write(syms["smp_lp_full"], struct.pack(">i", 1))
            call("smp_fb_load_poll")
            told1, left1, full1 = long("smp_lp_told"), long("smp_lp_left"), long("smp_lp_full")
            call("smp_fb_load_poll")                 # nothing new: said once
            told2 = long("smp_lp_told")
            out["many"] = {"sent": sum(k_ is not None for k_ in ks), "loaded": loaded, "told": [told0, told1, told2],
                           "left": left1, "full_after": full1, "queued": queued}
            many_ok = (None not in ks and queued == 20 and loaded == 20 and told1 == told0 + 1 and left1 >= 1
                       and full1 == 0 and told2 == told1)
        out["load_many"] = many_ok
        ok = ok and many_ok
        # v0.39 (the owner, v0.38: "all of them show as if loaded onto Slot 3 while I only loaded
        # one, and now they sound the same when I preview"): a pack's samples of one length
        # whose names are one for their 35 characters (the host tools keep 35; this pool has
        # no long names, so v0.38 went by the seven-letter stem and the frames alone). Only
        # the one loaded is in a slot; another previews its own frames from the +Drive and
        # loads into a slot of its own; a deleted sample's hole refilled with another of the
        # same name and length is not the slot's; the same audio sent again is; a slot with
        # no identity (an older pool's) is no library sample's
        lid_ok = False
        if lp_ok and "smp_lib_slot_of" in syms:
            def slot_of(k):
                call("smp_lib_slot_of", k)
                v = returned_d0()
                return v - (1 << 32) if v >= 1 << 31 else v

            def load(k):
                done = long("smp_lp_done")
                call("smp_lib_load", k)
                for _ in range(4000):
                    period()
                    call("smp_boot")
                    if long("smp_lp_done") > done and long("smp_lstate") in (0, 4):
                        break
                for _ in range(200):
                    period()
                    call("smp_boot")
                return long("smp_lp_done") > done

            same = "PACK LOOP 120BPM SAME NAME FOR 35 CHARS"     # 39: the first 35 kept
            d1 = bytes(rng.randrange(256) for _ in range(3000))
            d2 = bytes(rng.randrange(256) for _ in range(3000))
            d3 = bytes(rng.randrange(256) for _ in range(3000))
            r1, r2, r3 = send(same + " ONE", 0, d1), send(same + " TWO", 0, d2), send(same + " SIX", 0, d3)
            lf = {}
            if r1 and r2 and r3:
                k1, k2, k3 = r1[0], r2[0], r3[0]
                st_n, lst2 = sx(21, struct.pack("<H", k1))
                lf["the three names one on the +Drive"] = len({lst2[4 + 31 * j + 7:4 + 31 * j + 31] for j in range(3)}) == 1
                lf["none in a slot before"] = [slot_of(k1), slot_of(k2), slot_of(k3)] == [-1, -1, -1]
                lf["the first loads"] = load(k1)
                s1 = slot_of(k1)
                lf["only the loaded one is in a slot"] = s1 >= 2 and slot_of(k2) == -1 and slot_of(k3) == -1
                dsp.pop("previews", None)
                call("smp_lib_preview", k2)
                asked = returned_d0() == 0
                for _ in range(600):
                    period()
                    call("smp_boot")
                    if any(pv[0] == 0xFFFF and pv[2] > 0 for pv in dsp.get("previews", [])):
                        break
                for _ in range(300):            # (the rest of its frames in flight)
                    period()
                    call("smp_boot")
                pvs = [pv for pv in dsp.get("previews", []) if pv[0] == 0xFFFF and pv[2] > 0]
                heard = b"".join(struct.pack("<I", pool.get(pvs[-1][1] // 4 + j, 0)) for j in range(750)) if pvs else b""
                lf["the second previews its own frames from the +Drive"] = asked and bool(pvs) and heard == d2
                call("smp_lib_preview_stop")
                for _ in range(50):
                    period()
                    call("smp_boot")
                lf["the second loads, into a slot of its own"] = load(k2)
                s2 = slot_of(k2)
                d = b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(8))
                e2 = struct.unpack_from("<IIfI", d, 8 + 16 * s2) if s2 >= 0 else (0, 0)
                lf["its slot holds its frames, on the DSP"] = s2 >= 0 and s2 != s1 and dsp_at(e2[0], 3000) == d2
                lf["the first still its own, the third none"] = slot_of(k1) == s1 and slot_of(k3) == -1
                st_x, _ = sx(22, struct.pack("<H", k1))
                r4 = send(same + " ONE", 0, d3[::-1])
                lf["a hole refilled: same place, name, length; not the slot's"] = (
                    st_x == 0 and bool(r4) and r4[1] == r1[1] and slot_of(r4[0]) == -1)
                r5 = send(same + " ONE AGAIN", 0, d1)
                lf["the same audio sent again is the slot's"] = bool(r5) and slot_of(r5[0]) == s1
                lid = SM.MIRROR + SM.LIBID_OFFSET + 4 * s2
                was = machine.read(lid, 4)
                machine.write(lid, bytes(4))
                lf["a slot with no identity is no sample's"] = slot_of(k2) == -1
                machine.write(lid, was)
                lf["its identity on the +Drive's pool image"] = d[SM.LIBID_OFFSET + 4 * s2:SM.LIBID_OFFSET + 4 * s2 + 4] == was != bytes(4)
                lid_ok = all(lf.values())
            out["lib_identity"] = lf
        out["lib_identity_ok"] = lid_ok
        ok = ok and lid_ok
        # a device too small for the library: refused, and not one more sector written
        before = dict(disk)
        machine.write(BLK_SECTORS, struct.pack(">I", 0x700100))
        machine.write(syms["smp_lib_state"], bytes(4))
        st_s, _ = sx(17, b"MORE")
        st_s2, _ = sx(18, struct.pack("<IBBI", 100, 1, 0, 0x3F800000) + b"X")
        out["small_refused"] = st_s != 0 and st_s2 != 0 and disk == before
        machine.write(BLK_SECTORS, struct.pack(">I", 0x3A00000))
        uc.hook_del(hs)
        out["ok"] = bool(ok and out["small_refused"])
    elif scenario == "recstore":
        # v0.46: a recording into +DRIVE > RECORDED (csrc/sampler/link.c rs_poll, lib.c's send
        # path). A 75,000-frame take saved to slot 40, trimmed to start on frame 6 (not on a
        # sector) and named; queued as the FILE NAME's YES queues it. Checked:
        # - the library entry: RECORDED (folder 1), its name, its frames; the data on the +Drive
        #   exactly the trimmed frames as the pool image holds them; the slot marked as that
        #   library sample (smp_lib_slot_of), the pool's own copy untouched;
        # - a power cut after every UI pass of it: the library read again from the +Drive has no
        #   entry, or the whole one with every byte, never a part; the pool as it was;
        # - the slot changed mid-copy (trimmed again): it stops, nothing in the library;
        # - the library with no room: nothing written to it, the slot still the pool's, the
        #   recorder's word 2 (+DRV FULL); the recording itself untouched;
        # - a send from the computer and a recording's copy never mix: BEGIN refused while one goes in
        sys.path.insert(0, str(HERE.parent / "tools"))
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        buf = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b, n, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b, n)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(buf, msg)
            replies.clear()
            call("smp_rx", buf, len(msg), 2)
            if not replies:
                return None, b""
            m_ = unpack7(replies[-1][6:-1])
            return m_[3], m_[4:]

        def lib_rows():
            """every library entry as the firmware reads it from the +Drive: (k, frames, folder, name)"""
            machine.write(syms["smp_lib_state"], bytes(4))
            rows, k = [], 0
            st, r = sx(21, struct.pack("<H", 0))
            total = struct.unpack_from("<I", r)[0] if st == 0 and r else 0
            while len(rows) < total and k < 64:
                st, r = sx(21, struct.pack("<H", k))
                for j in range(4):
                    o = 4 + 31 * j
                    kk, fr, fo = struct.unpack_from("<H", r, o)[0], struct.unpack_from("<I", r, o + 2)[0], r[o + 6]
                    if fo != 0xFF:
                        rows.append((kk, fr, fo, r[o + 7:o + 31].split(b"\0")[0].decode("latin-1")))
                k += 4
            return rows

        def lib_entry(k):
            """lib.c's 64-byte entry K, from the +Drive's index (first 2,048: sector 0x700001 + k/8)"""
            sec = disk.get(0x700001 + k // 8, bytes(512))
            return sec[64 * (k % 8):64 * (k % 8) + 64]

        def on_disk(at, n):
            return b"".join(disk.get(at + k, bytes(512)) for k in range((n + 511) // 512))[:n]

        def img_at(addr, n):
            lo = addr - base
            a0 = lo & ~511
            raw = b"".join(disk.get(STORE_SECTOR + 1 + a0 // 512 + k, bytes(512)) for k in range((lo - a0 + n + 511) // 512))
            return raw[lo - a0:lo - a0 + n]

        def slot_of(k):
            call("smp_lib_slot_of", k)
            v = returned_d0()
            return v - (1 << 32) if v >= 1 << 31 else v

        def entry_of(slot):
            return struct.unpack_from("<IIII", machine.read(SM.MIRROR + 8 + 16 * slot, 16))

        def libid(slot):
            return struct.unpack("<I", machine.read(SM.MIRROR + SM.LIBID_OFFSET + 4 * slot, 4))[0]

        def run_until(cond, n=6000, snaps=None):
            for _ in range(n):
                period()
                call("smp_boot")
                if snaps is not None:
                    snaps.append(dict(disk))
                if cond():
                    return True
            return False

        def record(slot, place, words, fmt=1):
            rec_off = SM.REC_OFFSET + place
            for k, x in enumerate(words):
                pool[rec_off // 4 + k] = x
            call("smp_save_recording", slot, place, (2 if fmt == 1 else 1) * len(words), fmt)
            return run_until(lambda: long("smp_saved") != 0) and run_until(lambda: False, 300) is False

        status_out()
        run_until(lambda: long("smp_booted") == 2, 200)
        facts = {}
        # the scenario's own +Drive: no library on it yet (an earlier scenario's library state in
        # RAM, on a disk since replaced, would otherwise make the first write skip its format)
        for s_ in [s_ for s_ in disk if s_ >= 0x6F0000]:
            del disk[s_]
        machine.write(syms["smp_lib_state"], bytes(4))
        st_f, rf = sx(17, b"DRUMS")             # a library (formatted on this first write)
        facts["a library to put it into"] = st_f == 0
        slot, frames = 40, 75000
        words = [rng.randrange(1 << 32) for _ in range(frames // 2)]
        facts["the take saved into slot 40 (as the recorder saves it)"] = record(slot, 16 << 20, words)
        call("smp_trim", slot, 6, frames)       # TRIM: from frame 6 (12 bytes in: not on a sector)
        LONG = b"MYTAKE LONG NAME FROM THE SCREEN 35"   # 35 characters: the naming screen's most
        machine.write(SENTINEL + 0x3000, LONG + b"\0")
        call("smp_name_set", slot, SENTINEL + 0x3000)
        run_until(lambda: False, 300)           # the directory saved
        e = entry_of(slot)
        want = img_at(e[0], e[1] * 2)
        facts["trimmed: its entry starts 12 bytes in, 74,994 frames"] = e[0] == base + SM.REC_OFFSET + (16 << 20) + 12 and e[1] == frames - 6
        before_rows = lib_rows()
        disk_before = dict(disk)
        # 1. queued as the FILE NAME's YES queues it; a power cut after every pass
        snaps = []
        call("smp_rec_store_named", slot, SENTINEL + 0x3000)
        done = run_until(lambda: long("smp_rs_done") >= 1 and libid(slot) != 0, 6000, snaps)
        run_until(lambda: False, 300)
        rows = lib_rows()
        new = [r for r in rows if r not in before_rows]
        k = new[0][0] if len(new) == 1 else -1
        ent = lib_entry(k) if k >= 0 else bytes(64)
        at, nfr, fmt, fold = struct.unpack_from("<I", ent)[0], struct.unpack_from("<I", ent, 4)[0], ent[12], ent[13]
        facts["copied: one new library entry, in RECORDED, under its whole name, 74,994 frames, int16"] = (
            done and len(new) == 1 and new[0][2] == 1 and ent[24:24 + 36].split(b"\0")[0] == LONG
            and nfr == frames - 6 and fmt == 1 and fold == 1)
        facts["its data on the +Drive: exactly the trimmed frames"] = k >= 0 and on_disk(at, len(want)) == want
        facts["the slot is that library sample now (the +DRIVE browser: loaded)"] = k >= 0 and slot_of(k) == slot
        facts["the pool's own copy untouched"] = img_at(e[0], len(want)) == want and entry_of(slot) == e
        facts["the recorder's word: on the +Drive (1)"] = long("smp_rs_last") == 1
        facts["every write in the library's region or the pool's directory"] = all(
            s >= 0x700000 or STORE_SECTOR <= s < STORE_SECTOR + 1 + 64 or s in disk_before and disk_before[s] == disk[s]
            or s in (0x6D0000, 0x6D0001)    # the per-project lists' superblock (pools.c): a directory save's
            for s in disk)
        out["diag_writes_outside"] = sorted(hex(s) for s in disk if not (
            s >= 0x700000 or STORE_SECTOR <= s < STORE_SECTOR + 1 + 64 or s in disk_before and disk_before[s] == disk[s]
            or s in (0x6D0000, 0x6D0001)))[:40]
        final = dict(disk)
        bad = []
        for i, st_ in enumerate(snaps):
            disk.clear()
            disk.update(st_)
            rs = lib_rows()
            got = [r for r in rs if r not in before_rows]
            if not got:
                continue
            kk = got[0][0]
            ee = lib_entry(kk)
            if len(got) != 1 or not LONG.decode().startswith(got[0][3]) or on_disk(struct.unpack_from("<I", ee)[0], len(want)) != want:
                bad.append(i)
        disk.clear()
        disk.update(final)
        machine.write(syms["smp_lib_state"], bytes(4))
        facts[f"a power cut after any of its {len(snaps)} passes: no entry, or all of it"] = not bad and len(snaps) >= 3
        # 2. the slot changed mid-copy: stops, nothing in the library
        slot2 = 41
        machine.write(SENTINEL + 0x3100, b"REC042\0")
        words2 = [rng.randrange(1 << 32) for _ in range(60000)]
        facts["a second take saved into slot 41"] = record(slot2, 24 << 20, words2)
        rows0 = lib_rows()
        call("smp_rec_store_named", slot2, SENTINEL + 0x3100)
        n0 = long("smp_lib_writes")
        run_until(lambda: long("smp_lib_writes") > n0, 400)
        call("smp_trim", slot2, 100, 100000)    # trimmed again under it
        run_until(lambda: False, 800)
        facts["the slot changed mid-copy: the copy stops, nothing in the library"] = (
            lib_rows() == rows0 and libid(slot2) == 0)
        # 2b. 2026-12-26 (the owner: stereo recording): a stereo take (a frame a word), trimmed from frame 6 (24 bytes)
        if SM.STEREO:                           # (no CHAN STEREO without it: CHAN is held to L+R, L, R)
            machine.write(SENTINEL + 0x3200, b"WIDE\0")
            words3 = [rng.randrange(1 << 32) for _ in range(30000)]
            facts["a stereo take saved into slot 42"] = record(42, 8 << 20, words3, 2)
            call("smp_trim", 42, 6, 30000)
            run_until(lambda: False, 300)
            e3 = entry_of(42)
            want3 = img_at(e3[0], e3[1] * 4)
            rows_s, d_s = lib_rows(), long("smp_rs_done")
            call("smp_rec_store_named", 42, SENTINEL + 0x3200)
            run_until(lambda: long("smp_rs_done") > d_s, 2000)
            run_until(lambda: False, 300)
            got3 = [r for r in lib_rows() if r not in rows_s]
            en3 = lib_entry(got3[0][0]) if len(got3) == 1 else bytes(64)
            facts["stereo, trimmed and copied: 29,994 frames, format 2, 4 bytes a frame, every one exact"] = (
                e3 == (base + SM.REC_OFFSET + (8 << 20) + 24, 29994, e3[2], 2) and len(got3) == 1
                and struct.unpack_from("<I", en3, 4)[0] == 29994 and en3[12] == 2 and len(want3) == 119976
                and want3 == struct.pack("<29994I", *words3[6:]) and on_disk(struct.unpack_from("<I", en3)[0], len(want3)) == want3)
        # 3. no room: the library's device ends just past what it holds
        rows1 = lib_rows()
        before = {s: d for s, d in disk.items() if s >= 0x700000}
        machine.write(BLK_SECTORS, struct.pack(">I", max(s for s in disk) + 2))
        call("smp_rec_store_named", slot2, SENTINEL + 0x3100)
        run_until(lambda: long("smp_rs_last") == 2, 600)
        after = {s: d for s, d in disk.items() if s >= 0x700000}
        facts["no room: nothing written to the library, the slot still the pool's, the word 2 (+DRV FULL)"] = (
            long("smp_rs_last") == 2 and after == before and libid(slot2) == 0 and lib_rows() == rows1)
        machine.write(BLK_SECTORS, struct.pack(">I", 0x3A00000))
        # 4. a send from the computer while a recording goes in: refused (no room now), the recording's copy whole.
        # The whole 120,000-frame take (240 KB: five 0xF000 chunks, one a pass), so the BEGIN lands mid-copy:
        # after its first chunk is written and before it is done (checked, not assumed)
        call("smp_trim", slot2, 0, 120000)
        run_until(lambda: False, 300)
        e2 = entry_of(slot2)
        want2 = img_at(e2[0], e2[1] * 2)
        call("smp_rec_store_named", slot2, SENTINEL + 0x3100)
        n0 = long("smp_lib_writes")
        d0 = long("smp_rs_done")
        run_until(lambda: long("smp_lib_writes") > n0, 400)
        mid = long("smp_rs_done") == d0 and libid(slot2) == 0
        st_b, _ = sx(18, struct.pack("<IBBI", 100, 1, 0, 0x3F800000) + b"HOST")
        run_until(lambda: libid(slot2) != 0, 4000)
        k2 = next((r[0] for r in lib_rows() if r not in rows1), -1)
        out["diag_send"] = {"mid": mid, "st_b": st_b, "k2": k2, "libid2": libid(slot2), "rs_last": long("smp_rs_last"),
                            "rs_done": long("smp_rs_done"), "e2": list(e2), "rows_new": [r for r in lib_rows() if r not in rows1]}
        facts["a send's BEGIN while a recording goes in: refused; the recording's copy whole"] = (
            mid and st_b == 2 and k2 >= 0 and on_disk(struct.unpack_from("<I", lib_entry(k2))[0], len(want2)) == want2)
        # 5. v0.46: a library the firmware does not recognise (its superblock read, not checking, not
        # blank: another build's, or damaged): a recording leaves it alone, the take stays in the pool
        slot3 = 42
        words3 = [rng.randrange(1 << 32) for _ in range(20000)]
        facts["a third take saved into slot 42"] = record(slot3, 28 << 20, words3)
        machine.write(SENTINEL + 0x3200, b"REC043\0")
        disk[0x700000] = bytes([0x5A]) * 512
        machine.write(syms["smp_lib_state"], bytes(4))
        before5 = {s_: d_ for s_, d_ in disk.items() if s_ >= 0x6F0000}
        call("smp_rec_store_named", slot3, SENTINEL + 0x3200)
        run_until(lambda: long("smp_rs_last") == 3, 600)
        after5 = {s_: d_ for s_, d_ in disk.items() if s_ >= 0x6F0000}
        facts["a library it does not recognise: left alone (nothing written there), the take the pool's, the word 3"] = (
            long("smp_rs_last") == 3 and libid(slot3) == 0 and after5 == before5)
        # 6. a +Drive that never held a library: the recording makes one, RECORDED, as a send does
        for s_ in [s_ for s_ in disk if s_ >= 0x6F0000]:
            del disk[s_]
        machine.write(syms["smp_lib_state"], bytes(4))
        call("smp_rec_store_named", slot3, SENTINEL + 0x3200)
        run_until(lambda: libid(slot3) != 0, 4000)
        rows6 = lib_rows()
        e3 = entry_of(slot3)
        facts["a +Drive that never held a library: one made, the take in RECORDED"] = (
            len(rows6) == 1 and rows6[0][1] == e3[1] and rows6[0][2] == 1 and rows6[0][3] == "REC043")
        out["diag_6"] = {"rows": rows6, "rs_last": long("smp_rs_last"), "e3": list(e3)}
        uc.hook_del(hs)
        out["recstore"] = facts
        out["ok"] = all(facts.values())
    elif scenario in ("stcycle", "stcycle0"):
        # v1.21 (the owner's stereo recording): a stereo take saved, the power cycled, the project's samples loaded
        # again: "recstore" shows the save exact and "stereo" a power-on load of an image made here, nothing joined the
        # two. The mod's RAM goes back to what it held before the save (nothing the save left there can help the load),
        # the DSP's memory is empty and its RAM check not run. Then the loader has to give the DSP every byte of the
        # stereo take and of the mono one beside it, and the directory with their formats, from the +Drive alone.
        # stcycle0, the control: the take's format on the +Drive reads mono after the save (the directory's sum put
        # right, so the image is taken): the check must fail
        # (the parts of the mod's RAM the emulator has mapped)
        ram0 = [(max(a_, 0x46000000), min(z_ + 1, 0x48000000)) for a_, z_, _p in uc.mem_regions()
                if z_ >= 0x46000000 and a_ < 0x48000000]
        ram0 = [(a_, bytes(machine.read(a_, z_ - a_))) for a_, z_ in ram0]
        assert any(a_ <= SM.MIRROR < a_ + len(m_) for a_, m_ in ram0) and any(
            a_ <= syms["smp_booted"] < a_ + len(m_) for a_, m_ in ram0)
        facts = {}

        def until(cond, n):
            for _ in range(n):
                period()
                call("smp_boot")
                if cond():
                    return True
            return False

        def adler_c(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        status_out()
        until(lambda: long("smp_booted") == 2, 200)
        takes = {42: (8 << 20, [rng.randrange(1 << 32) for _ in range(40000)], 2 if SM.STEREO else 1),      # 40,000 stereo frames (a build without stereo: 80,000 mono)
                 43: (12 << 20, [rng.randrange(1 << 32) for _ in range(5000)], 1)}       # 10,000 mono frames
        for slot, (place, words, fmt) in takes.items():
            for k, x in enumerate(words):
                pool[(SM.REC_OFFSET + place) // 4 + k] = x
            call("smp_save_recording", slot, place, len(words) * (1 if fmt == 2 else 2), fmt)
            facts[f"slot {slot} saved"] = until(lambda: long("smp_saved") != 0, 3000)
            until(lambda: False, 300)
        if scenario == "stcycle0":
            n_dir = SM.DATA_OFFSET
            d = bytearray(b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(n_dir // 512)))
            struct.pack_into("<I", d, 8 + 16 * 42 + 12, 1 if SM.STEREO else 2)     # the other format
            for k in range(n_dir // 512):
                disk[STORE_SECTOR + 1 + k] = bytes(d[512 * k:512 * k + 512])
            h = list(struct.unpack(">5I", disk[STORE_SECTOR][:20]))
            h[3] = adler_c(bytes(d))
            h[4] = (~h[0] ^ h[2] ^ h[3]) & 0xFFFFFFFF
            disk[STORE_SECTOR] = struct.pack(">5I", *h) + disk[STORE_SECTOR][20:]
        for a_, m_ in ram0:                     # the power off and on
            machine.write(a_, m_)
        machine.write(syms["smp_booted"], bytes(4))
        pool.clear()
        last.clear()
        dsp.update(seq=None, state=0, vdone=0, vsum=0, vsum2=0, send=None, sseq=0, ram=0)
        status_out()
        went = [long("smp_lstate") != 4]

        def loaded():
            went[0] = went[0] or long("smp_lstate") != 4
            return went[0] and long("smp_lstate") == 4 and long("smp_booted") == 2
        facts["the loader ran and finished after the power cycle"] = until(loaded, 6000)
        until(lambda: False, 100)
        for slot, (place, words, fmt) in takes.items():
            lo = SM.REC_OFFSET + place
            wrong = sum(1 for k, x in enumerate(words) if pool.get(lo // 4 + k) != x)
            ent = [pool.get((8 + 16 * slot) // 4 + k) for k in range(4)]
            fr = len(words) * (1 if fmt == 2 else 2)
            call("smp_slot_fmt", slot)
            facts[f"slot {slot} on the DSP: every word, its frames and its format"] = (
                wrong == 0 and ent[0] == base + lo and ent[1] == fr and ent[3] == fmt)
            facts[f"slot {slot}'s format as the pages read it"] = returned_d0() == fmt
            out[f"slot{slot}"] = {"words_wrong": wrong, "entry": [hex(x) if x is not None else None for x in ent]}
        facts["the frame's routing words stock's"] = not route.get("changed")
        out["stcycle"] = facts
        ok = all(facts.values())
        out["ok"] = ok if scenario == "stcycle" else (not ok and facts["the loader ran and finished after the power cycle"]
                                                      and not facts["slot 42 on the DSP: every word, its frames and its format"]
                                                      and facts["slot 43 on the DSP: every word, its frames and its format"])
    elif scenario == "nest":
        # v0.40: folders inside folders over the link (csrc/sampler/lib.c): scripts/emu_lib_nest.py
        sys.path.insert(0, str(HERE))
        sys.path.insert(0, str(HERE.parent / "tools"))
        import emu_lib_nest                     # noqa: PLC0415
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        for _ in range(200):                    # past the boot's RAM check
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        res = emu_lib_nest.run({"machine": machine, "call": call, "long": long, "period": period,
                                "disk": disk, "io": io, "syms": syms, "uc": uc, "K": K,
                                "pack7": pack7, "unpack7": unpack7, "UC_HOOK_CODE": UC_HOOK_CODE,
                                "sender": SYSEX_SENDER, "scratch": SENTINEL + 0x1000})
        disk.clear()
        out.update(res)
        out["ok"] = bool(res["ok"]) and not route.get("changed")
    elif scenario == "pools":
        # v0.38: per-project sample pools (csrc/sampler/pools.c): scripts/emu_pools.py
        sys.path.insert(0, str(HERE))
        import emu_pools                        # noqa: PLC0415
        for _ in range(200):                    # the snapshot's own boot first (the RAM check)
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        from dnfw.sampler import machines as SMx   # noqa: PLC0415
        res = emu_pools.run({"machine": machine, "call": call, "long": long, "period": period,
                             "disk": disk, "io": io, "pool": pool, "dsp": dsp, "syms": syms,
                             "SL": SL, "SM": SM, "base": base, "guest_call": guest_call,
                             "scratch": SENTINEL + 0x2000, "mirror": SMx.MIRROR})
        disk.clear()
        out.update(res)
        out["ok"] = bool(res["ok"]) and not route.get("changed")
        out["routing_changed"] = route.get("changed", 0)
    elif scenario == "banks":
        # v0.65: PROJECT RAM banks (docs/banks.md): scripts/emu_banks.py
        sys.path.insert(0, str(HERE))
        sys.path.insert(0, str(HERE.parent / "tools"))
        import emu_banks                        # noqa: PLC0415
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        for _ in range(200):                    # the snapshot's own boot first (the RAM check)
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        buf = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b_, n_, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b_, n_)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(buf, msg)
            replies.clear()
            call("smp_rx", buf, len(msg), 2)
            if not replies:
                return None, b""
            m = unpack7(replies[-1][6:-1])
            return m[3], m[4:]
        res = emu_banks.run({"machine": machine, "call": call, "long": long, "period": period,
                             "disk": disk, "io": io, "pool": pool, "syms": syms, "SL": SL, "SM": SM,
                             "base": base, "returned_d0": returned_d0, "sx": sx, "mirror": SM.MIRROR})
        uc.hook_del(hs)
        out.update(res)
        out["ok"] = bool(res["ok"]) and not route.get("changed")
        out["routing_changed"] = route.get("changed", 0)
    elif scenario == "slicefine":
        # v0.62: the slice editor's requests (impbox): scripts/emu_slicefine.py
        sys.path.insert(0, str(HERE))
        import emu_slicefine                    # noqa: PLC0415
        res = emu_slicefine.run({"machine": machine, "call": call, "long": long, "period": period,
                                 "disk": disk, "syms": syms, "SL": SL, "SM": SM, "base": base, "pool": pool,
                                 "returned_d0": returned_d0, "item": SENTINEL + 0x3000,
                                 "scratch": SENTINEL + 0x3400})
        disk.clear()
        out.update(res)
        out["ok"] = bool(res["ok"]) and not route.get("changed")
        out["routing_changed"] = route.get("changed", 0)
    elif scenario == "tune":
        # v0.61: microtuning's record per project (csrc/sampler/tune.c): scripts/emu_tune.py
        sys.path.insert(0, str(HERE))
        import emu_tune                         # noqa: PLC0415
        for _ in range(200):                    # the snapshot's own boot first (the RAM check)
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        res = emu_tune.run({"machine": machine, "call": call, "disk": disk, "io": io, "syms": syms,
                            "guest_call": guest_call, "scratch": SENTINEL + 0x2000})
        disk.clear()
        out.update(res)
    elif scenario == "perform":
        # v0.69: PERFORM's macros, their offsets and their record per project (csrc/sampler/perf.c):
        # scripts/emu_perform.py
        sys.path.insert(0, str(HERE))
        import emu_perform                      # noqa: PLC0415
        for _ in range(200):                    # the snapshot's own boot first (the RAM check)
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        res = emu_perform.run({"machine": machine, "call": call, "disk": disk, "io": io, "syms": syms,
                               "guest_call": guest_call, "scratch": SENTINEL + 0x2000})
        disk.clear()
        out.update(res)
    elif scenario == "live":
        # v0.38 (the testers: "after 10-20 added samples, new ones are silent until a restart";
        # v0.37: "nothing I record plays, though I see its waveform"): a pool of three samples
        # loaded at power-on (its count 3), then 22 samples added live one after another
        # (LOAD TO PROJECT from the +Drive's library, the browser's path) and 3 recordings
        # (the recorder's path: the DSP writes the slot's entry as it records, the ColdFire
        # saves it), each into the first empty slot. After each, the DSP must PLAY it, by
        # the DSP's own rule (dnfw.sampler.live.slot_plays: the magic, the count, the entry),
        # with its entry and every frame as the +Drive's image holds them; a recording plays
        # while it is still recording. Before v0.38 every slot at or past the count the DSP
        # had at power-on failed here: the live path sent the entry, never the count.
        sys.path.insert(0, str(HERE.parent / "tools"))
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        n0 = 3
        snd = [[0.5 * ((k * (7 + j)) % 100 / 50 - 1) for k in range(1500 + 100 * j)] for j in range(n0)]
        img = SL.pool_bytes(snd, base, [1.0] * n0, [SM.FMT_I16] * n0, [f"BOOT{j}" for j in range(n0)])
        img = bytearray(img + bytes((-len(img)) % 512))
        hdr_dir = bytes(img[:SM.DATA_OFFSET])

        def adler2(b):
            a_, b_ = 1, 0
            for x in b:
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            return (b_ << 16 ^ a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), adler2(hdr_dir)
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck,
                                         (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            chunk = bytes(img[512 * k:512 * k + 512])
            if any(chunk):
                disk[STORE_SECTOR + 1 + k] = chunk
        periods = 0
        while periods < 8000:
            period()
            call("smp_boot")
            periods += 1
            if (long("smp_booted") == 2 and long("smp_lstate") in (0, 4)
                    and all(pool.get(k // 4) == struct.unpack_from("<I", img, k)[0] for k in range(0, SM.CMD_OFFSET, 4))):
                break

        def word(a):
            return pool.get((a - base) // 4, 0)

        def disk_dir():
            return b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(8))

        def img_at(addr, n):
            lo = addr - base
            return b"".join(disk.get(STORE_SECTOR + 1 + lo // 512 + k, bytes(512)) for k in range((n + 511) // 512))[lo % 512:lo % 512 + n]

        def dsp_at(addr, n):
            lo = (addr - base) // 4
            return b"".join(struct.pack("<I", pool.get(lo + j, 0)) for j in range((n + 3) // 4))[:n]

        def judged(slot, want_frames):
            """the slot as the DSP holds it: plays, its entry the image's, its frames the image's"""
            d = disk_dir()
            ent = struct.unpack_from("<4I", d, 8 + 16 * slot)
            dent = tuple(word(base + 8 + 16 * slot + 4 * j) for j in range(4))
            nb = ent[1] * (2 if ent[3] & 0xFF == SM.FMT_I16 else 4)
            return {"slot": slot, "plays": SL.slot_plays(word, base, slot), "count": word(base + 4),
                    "entry": dent == ent, "frames": ent[1] == want_frames and nb > 0
                    and dsp_at(ent[0], nb) == img_at(ent[0], nb)}
        boot_ok = periods < 8000 and all(SL.slot_plays(word, base, j) for j in range(n0)) and word(base + 4) == n0
        has_heads = "smp_heads" in syms         # (absent from builds before v0.38: run on them, it fails)
        heads0 = long("smp_heads") if has_heads else 0
        # the library: a folder, then 22 samples sent over SysEx (tools/dn2samples.py lib-send)
        buf = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b_, n_, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b_, n_)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(buf, msg)
            replies.clear()
            call("smp_rx", buf, len(msg), 2)
            if not replies:
                return None, b""
            m = unpack7(replies[-1][6:-1])
            return m[3], m[4:]

        def adler(b, s=1):
            a_, b_ = s & 0xFFFF, s >> 16
            for x in b:
                a_ = (a_ + x) % 65521
                b_ = (b_ + a_) % 65521
            return b_ << 16 | a_

        def lib_send(name, folder, data):
            st, r = sx(18, struct.pack("<IBBI", len(data) // 2, 1, folder, 0x3F800000) + name.encode())
            if st != 0:
                return None
            idx = struct.unpack_from("<II", r)[0]
            for o in range(0, len(data), 300):
                if sx(19, struct.pack("<I", o) + data[o:o + 300])[0] != 0:
                    return None
            return idx if sx(20, struct.pack("<I", adler(data)))[0] == 0 else None
        # (after another scenario on this machine the library's RAM copy is that one's: read it
        # again from this scenario's fresh +Drive, as at power-on)
        machine.write(syms["smp_lib_state"], bytes(4))
        _st, rf = sx(17, b"LIVE")
        n_lib = 22
        sent = []
        for j in range(n_lib):
            data = bytes(rng.randrange(1, 256) for _ in range(2 * (400 + 37 * j)))
            sent.append((lib_send(f"LIVE{j:02d}", rf[0] if rf else 0, data), 400 + 37 * j))
        uc.hook_del(hs)
        adds = []
        for j, (idx, fr) in enumerate(sent):
            if idx is None:
                adds.append({"slot": n0 + j, "sent": False})
                continue
            done = long("smp_lp_done")
            call("smp_lib_load", idx)
            for _ in range(3000):
                period()
                call("smp_boot")
                if long("smp_lp_done") > done and long("smp_lstate") in (0, 4):
                    break
            for _ in range(120):                # its frames, its entry, its count; the directory saved
                period()
                call("smp_boot")
            adds.append(judged(n0 + j, fr))
        # three recordings, each into the first empty slot, as rec.c makes one: the DSP writes the
        # slot's entry as it starts (dnfw.sampler.program.recorder) and its frames as it goes,
        # the ColdFire covers the slot with the count (smp_count_cover), then saves it
        recs = []
        for j in range(3):
            slot = n0 + n_lib + j
            place = (j * 1 << 20)
            frames = 2000 + 300 * j
            rec_off = SM.REC_OFFSET + place
            for k in range(frames // 2):
                pool[rec_off // 4 + k] = rng.randrange(1 << 32)
            for k, w in enumerate((base + rec_off, frames, 0x3F800000, SM.FMT_I16)):
                pool[(8 + 16 * slot) // 4 + k] = w
            if "smp_count_cover" in syms:
                call("smp_count_cover", slot)
            for _ in range(60):                 # while it records
                period()
                call("smp_boot")
            during = SL.slot_plays(word, base, slot)
            call("smp_save_recording", slot, place, frames, 1)
            for _ in range(4000):
                period()
                call("smp_boot")
                if long("smp_saved"):
                    break
            for _ in range(120):
                period()
                call("smp_boot")
            recs.append({**judged(slot, frames), "during": during,
                         "saved": struct.unpack(">i", machine.read(syms["smp_saved"], 4))[0]})
        heads = long("smp_heads") - heads0 if has_heads else -1
        bad_adds = [a for a in adds if not (a.get("plays") and a.get("entry") and a.get("frames"))]
        bad_recs = [r for r in recs if not (r["plays"] and r["during"] and r["entry"] and r["saved"] == 1)]
        out.update(boot_ok=boot_ok, periods=periods, adds=len(adds), heads=heads,
                   bad_adds=bad_adds[:6], bad_recs=bad_recs, count=word(base + 4),
                   routing_changed=route.get("changed", 0))
        out["ok"] = bool(boot_ok and len(adds) == n_lib and not bad_adds and not bad_recs
                         and word(base + 4) == n0 + n_lib + 3 and heads >= n_lib
                         and not route.get("changed"))
    elif scenario == "save":
        # a recording of 3,000 frames on the DSP, 16 MB into the recordings' area, for slot
        # 40 (SAMP 41; v0.22: any slot, any place); no image on the +Drive yet
        place = 16 << 20
        slot = 40
        rec_off = SM.REC_OFFSET + place
        recw = [rng.randrange(1 << 32) for _ in range(1500)]
        recw[700] = 0x80017FFF                  # v0.41: a full-scale frame (32767): left as it is (norm: the rest)
        for k, x in enumerate(recw):
            pool[rec_off // 4 + k] = x
        status_out()
        for _ in range(200):                    # v0.22: past the boot's RAM check first
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        call("smp_save_recording", slot, place, 3000, 1)
        periods = 0
        while periods < 3000:
            period()
            call("smp_boot")
            periods += 1
            if long("smp_saved"):
                break
        got = b"".join(disk.get(STORE_SECTOR + 1 + rec_off // 512 + k, bytes(512)) for k in range(12))
        exp = struct.pack("<1500I", *recw)
        exp += bytes(len(got) - len(exp))
        d = b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(8))
        entry = struct.unpack_from("<IIfI", d, 8 + 16 * slot)
        name = d[SM.NAMES_OFFSET + SM.NAME_BYTES * slot:SM.NAMES_OFFSET + SM.NAME_BYTES * slot + 6]
        count = struct.unpack_from("<I", d, 4)[0]
        hdr = disk.get(STORE_SECTOR, bytes(512))
        out.update(periods=periods, saved=struct.unpack(">i", machine.read(syms["smp_saved"], 4))[0],
                   frames_equal=got == exp, entry=[hex(entry[0]), entry[1], entry[2], entry[3]],
                   dir_magic=hex(struct.unpack_from("<I", d, 0)[0]),
                   header=hdr[:12].hex(), sent_back=dsp["sent_back"],
                   heard=long("smp_tdm_heard"), disk_writes=io["writes"],
                   routing_changed=route.get("changed", 0), name=name.decode("latin-1"), count=count)
        # v0.83 (link 10): PEEK reads the image back as the +Drive holds it, 112 bytes at any
        # offset (across a sector's end too), and nothing past the image; it writes nothing
        peek_ok = False                         # (a build without the link has nothing to read)
        if "smp_rx" in syms:
            sys.path.insert(0, str(HERE.parent / "tools"))
            from dn2probe import pack7 as _p7, unpack7 as _u7     # noqa: PLC0415
            bufp = SENTINEL + 0x1000
            prep = []

            def at_send_p(uc_, address, size, user):
                sp = uc.reg_read(K.UC_M68K_REG_A7)
                b_, n_, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
                prep.append(bytes(uc.mem_read(b_, n_)))
            hp = uc.hook_add(UC_HOOK_CODE, at_send_p, begin=SYSEX_SENDER, end=SYSEX_SENDER)

            def peek(off):
                msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + _p7(struct.pack(">HBI", 7, 36, off)) + b"\xF7"
                machine.write(bufp, msg)
                prep.clear()
                call("smp_rx", bufp, len(msg), 2)
                if not prep:
                    return None, b""
                m_ = _u7(prep[-1][6:-1])
                return m_[3], m_[4:]
            w0 = io["writes"]                   # (a count here)
            img = lambda o, n: b"".join(disk.get(STORE_SECTOR + 1 + (o + k) // 512, bytes(512))[(o + k) % 512:(o + k) % 512 + 1]
                                        for k in range(n))
            peeks = {}
            for o in (0, 8 + 16 * slot, 500, rec_off + 1400, SM.POOL_BYTES - 112):
                st_, d_ = peek(o)
                peeks[o] = st_ == 0 and len(d_) == 116 and struct.unpack_from(">I", d_, 0)[0] == o and d_[4:] == img(o, 112)
            st_past, d_past = peek(SM.POOL_BYTES - 111)
            st_far, _ = peek(0xFFFFFFF0)
            peek_ok = (all(peeks.values()) and st_past == 1 and len(d_past) == 0 and st_far == 1
                       and io["writes"] == w0)
            out["peek"] = {"reads": {hex(k): v for k, v in peeks.items()}, "past": st_past, "far": st_far,
                           "writes": io["writes"] - w0}
            uc.hook_del(hp)
        out["ok"] = (out["saved"] == 1 and got == exp and entry[0] == base + rec_off
                     and entry[1] == 3000 and entry[3] == 1 and hdr[:4] == b"DN2Q"
                     and name == b"REC041" and count >= slot + 1
                     and not route.get("changed") and peek_ok)
    elif scenario in ("savemax", "saverace", "saverace0"):       # (saverace0: smp_save_skip off, the control: it must fail)
        # 2026-12-21 (from the sibling firmware): a take whose last byte is the recordings area's last byte (the DSP records exactly
        # the room it was given), peak 4,000 so it is normalised (states 3 and 4: the bar's second half), saved through
        # to the end. SAVEMAX_FRAMES sets its length (default 64 Ki frames; 3,168,000 is 66 s, the DSP's longest)
        import math as _m
        if scenario != "savemax":                # a pool with a 3 s sample in its first slot, so the load has work to do
            img = SL.pool_bytes([[0.5 * _m.sin(k / 7.0) for k in range(144000)]], base, [1.0], [SM.FMT_I16], ["LONG"])
            img = bytearray(img + bytes((-len(img)) % 512))
            a_, b_ = 1, 0
            for x in bytes(img[:SM.DATA_OFFSET]):
                a_ = (a_ + x) & 0xFFFFFFFF
                b_ = (b_ + a_) & 0xFFFFFFFF
            magic, nbytes, ck = 0x444E3251, len(img), (b_ << 16 ^ a_) & 0xFFFFFFFF
            disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck, (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
            for k in range(len(img) // 512):
                disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
        status_out()
        for _ in range(3000):
            period()
            call("smp_boot")
            if long("smp_booted") == 2 and (scenario == "savemax" or (long("smp_dir_ok") and long("smp_lstate") in (1, 2, 3)
                                                                     and pool.get(SM.DATA_OFFSET // 4 + 1000))):
                break
        out["loading_at_save"] = long("smp_lstate") in (1, 2, 3)
        # savemax: the boot's load long over. saverace: the save begun while the boot's load still walks
        # the slots (link.c smp_save_skip: before it, the loader loaded the saved slot from the +Drive, not yet written,
        # and its zeros went over the DSP's take: the take's end saved as silence)
        if scenario == "savemax":
            for k_ in range(20000):             # (link.c: L_IDLE 0, L_DONE 4)
                if long("smp_lstate") in (0, 4):
                    break
                period()
                call("smp_boot")
            out["loader_idle_after"] = k_
        nfr = int(os.environ.get("SAVEMAX_FRAMES", 65536))
        nfr -= nfr % 256                         # (a place on 512 bytes, as smp_rec_place gives)
        place = SM.REC_BYTES - 2 * nfr           # its end the area's end
        noff = SM.REC_OFFSET + place
        for k in range(nfr // 2):
            a_ = int(round(4000 * _m.sin(2 * _m.pi * (2 * k) / 997.0)))
            b_ = int(round(4000 * _m.sin(2 * _m.pi * (2 * k + 1) / 997.0)))
            pool[noff // 4 + k] = (a_ & 0xFFFF) | (b_ & 0xFFFF) << 16
        slot = 42
        dsp["watch"] = (noff // 4, noff // 4 + nfr // 2)
        out["zero_before_save"] = sum(1 for k in range(nfr // 2) if not pool.get(noff // 4 + k, 0))
        writes_before = io["writes"]
        io["log"] = []
        if scenario == "saverace0":
            machine.write(syms["smp_save_skip"], struct.pack(">I", 0))
            if "smp_drop_on" in syms:           # range_held stops the old loader here too: off as well, or no fault shows
                machine.write(syms["smp_drop_on"], struct.pack(">I", 0))
        skipped0 = long("smp_save_skipped")
        call("smp_save_recording", slot, place, nfr, 1)
        periods, states, limit = 0, set(), int(os.environ.get("SAVEMAX_LIMIT", 40 + nfr // 4))
        while periods < limit:
            period()
            call("smp_boot")
            periods += 1
            if "smp_save_mark" in syms:
                call("smp_save_mark")
                states.add((returned_d0() & 0xFFFFFFFF) >> 28)
            if long("smp_saved"):
                break
        last_sector = STORE_SECTOR + 1 + (SM.REC_OFFSET + SM.REC_BYTES) // 512
        past = sorted(s_ for s_ in disk if last_sector <= s_ < STORE_SECTOR + 1 + (SM.TABLE_AREA + (8 << 20)) // 512)
        d = b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(8))
        entry = struct.unpack_from("<IIfI", d, 8 + 16 * slot)
        tail = disk.get(STORE_SECTOR + 1 + (noff + 2 * nfr) // 512 - 1, bytes(512))
        first_s = STORE_SECTOR + 1 + noff // 512
        n_s = (2 * nfr + 511) // 512
        missing = [k for k in range(n_s) if (first_s + k) not in disk]
        zero = [k for k in range(n_s) if (first_s + k) in disk and not any(disk[first_s + k])]
        out.update(watch_hits=dsp.get("watch_hits", [])[:8], watch_n=len(dsp.get("watch_hits", [])))
        out.update(pool_zero_after=sum(1 for k in range(nfr // 2) if not pool.get(noff // 4 + k, 0)),
                   pool_first_zero=next((k for k in range(nfr // 2) if not pool.get(noff // 4 + k, 0)), None))
        wl = [(hex(sec_), len(dat) // 512, sum(1 for k in range(len(dat) // 512) if not any(dat[512 * k:512 * k + 512])))
              for sec_, dat in io.pop("log")]
        out.update(write_log=wl[:12])
        out.update(sectors=n_s, missing=missing[:6] + ([len(missing)] if len(missing) > 6 else []),
                   zero=zero[:6] + ([len(zero)] if len(zero) > 6 else []))
        out.update(frames=nfr, place=hex(place), periods=periods, limit=limit,
                   saved=struct.unpack(">i", machine.read(syms["smp_saved"], 4))[0],
                   entry=[hex(entry[0]), entry[1]], sectors_past_area=[hex(x) for x in past[:8]],
                   writes=io["writes"] - writes_before, last_sector_nonzero=any(tail), states=sorted(states))
        machine.write(syms["smp_save_skip"], struct.pack(">I", 1))
        if "smp_drop_on" in syms:
            machine.write(syms["smp_drop_on"], struct.pack(">I", 1))
        out["skipped"] = long("smp_save_skipped")
        out["ok"] = (out["saved"] == 1 and entry[0] == base + noff and entry[1] == nfr and not past
                     and not missing and not zero
                     and (scenario == "savemax" or (out["loading_at_save"] and out["skipped"] > skipped0)))
        if scenario == "saverace0":              # the control passes when the old loader spoils the take, as it did
            out["ok"] = bool(zero) and out["loading_at_save"] and out["skipped"] == skipped0
    elif scenario in ("dropload", "dropload0"):                 # (dropload0: smp_drop_on off, the control: it must fail)
        # 2026-12-25 (the stability auditor's question): a recording's slot emptied while its frames still load, and a take
        # recorded at once into the room it left (link.c range_held). The rest of the old sample must not go over the take
        import math as _m
        off_on = scenario == "dropload"
        nf = 262144                              # 5.5 s: eight of the loader's chunks
        img = bytearray(SL.pool_bytes([[0.5] * 64], base, [1.0], [SM.FMT_I16], ["OLD"]))
        struct.pack_into("<II", img, 8, base + SM.REC_OFFSET, nf)
        img += bytes((-len(img)) % 512)
        a_, b_ = 1, 0
        for x in bytes(img[:SM.DATA_OFFSET]):
            a_ = (a_ + x) & 0xFFFFFFFF
            b_ = (b_ + a_) & 0xFFFFFFFF
        magic, nbytes, ck = 0x444E3251, len(img), (b_ << 16 ^ a_) & 0xFFFFFFFF
        disk[STORE_SECTOR] = struct.pack(">5I", magic, 2, nbytes, ck, (~magic ^ nbytes ^ ck) & 0xFFFFFFFF).ljust(512, b"\0")
        for k in range(len(img) // 512):
            disk[STORE_SECTOR + 1 + k] = bytes(img[512 * k:512 * k + 512])
        old_w, take_w = 0x11111111, 0x22222222
        for k in range(2 * nf // 512):
            disk[STORE_SECTOR + 1 + SM.REC_OFFSET // 512 + k] = struct.pack("<I", old_w) * 128
        status_out()
        machine.write(syms["smp_drop_on"], struct.pack(">I", 1 if off_on else 0))
        at = SM.REC_OFFSET // 4
        for _ in range(6000):                    # into the third chunk or so
            period()
            call("smp_boot")
            if pool.get(at + 2 * 16384 + 100) == old_w:
                break
        out["loading_at_drop"] = long("smp_lstate") in (1, 2, 3)
        call("smp_discard", 0)
        room = syms["smp_dropped"]               # (a long of ours to hold ROOM: its count is read as a change from here)
        call("smp_rec_place", 42, room)
        place, got_room = returned_d0() & 0xFFFFFFFF, long("smp_dropped")
        machine.write(room, struct.pack(">I", 0))
        n_take = 6 * 16384                       # words: past the loader's chunk, over the old sample's end
        t0 = at + place // 4
        for k in range(n_take):
            pool[t0 + k] = take_w
        for k_ in range(20000):
            period()
            call("smp_boot")
            if long("smp_lstate") in (0, 4):
                break
        spoiled = sum(1 for k in range(n_take) if pool.get(t0 + k) != take_w)
        out.update(place=place, room=got_room, spoiled=spoiled, dropped=long("smp_dropped"), lstate=long("smp_lstate"), waited=k_)
        machine.write(syms["smp_drop_on"], struct.pack(">I", 1))
        out["over_the_old"] = place < 2 * nf     # (2026-12-30: elsewhere, neither scene tests anything)
        if off_on:
            out["ok"] = (out["loading_at_drop"] and out["over_the_old"] and spoiled == 0 and out["dropped"] == 1 and out["lstate"] == 4
                         and got_room >= 4 * n_take and place % 512 == 0)
        else:                                    # the control passes when the old loader spoils the take, as it did
            out["ok"] = out["loading_at_drop"] and out["over_the_old"] and spoiled > 0 and out["dropped"] == 0
    elif scenario in ("losttake", "losttake0"):
        # audit pass 39 (the sibling firmware's handoff "ways a recording is lost without a word", 2026-12-28): its items 6, 2
        # and 1 on this firmware. ok = every take kept, every answer true (a fixed build passes it). losttake0 runs part A only:
        # the control, a take with nothing in flight beside it, kept and copied (it must pass on any build).
        # A. control: a take into the recorder's slot (rec_combo's rec_dest, next_empty), named, copied into RECORDED.
        # B. item 6: LOAD TO PROJECT copying into the first empty slot when the recorder takes the same one; the take saved,
        #    then the load's end writes its entry. The take: in no slot, not in RECORDED, smp_saved 1, the word 1 (SAVED n).
        # C. item 6, the other order: the load ends while the take records; the take's save writes over it.
        # D. item 2: a refused save leaves the last save's answer (rec.c opens TRIM on smp_saved != 0).
        # F. item 3: a save that fails (-1, the DSP answering no SEND) is read as saved; its RECORDED copy is not the take.
        # E. item 1 (last: it leaves the library held): a computer's send begun and never ended: a take's copy and a LOAD TO
        #    PROJECT wait (no time-out in lib.c).
        sys.path.insert(0, str(HERE.parent / "tools"))
        from dn2probe import pack7, unpack7     # noqa: PLC0415
        buf = SENTINEL + 0x1000
        replies = []

        def at_sender(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            b, n, _ab, _port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
            replies.append(bytes(uc.mem_read(b, n)))
        hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)

        def sx(cmd, payload=b""):
            msg = bytes([0xF0, 0, 0x20, 0x3C, 0x7D, 1]) + pack7(struct.pack(">HB", 7, cmd) + payload) + b"\xF7"
            machine.write(buf, msg)
            replies.clear()
            call("smp_rx", buf, len(msg), 2)
            if not replies:
                return None, b""
            m_ = unpack7(replies[-1][6:-1])
            return m_[3], m_[4:]

        def adler(b, s=1):
            a_, b_ = s & 0xFFFF, s >> 16
            for x in b:
                a_ = (a_ + x) % 65521
                b_ = (b_ + a_) % 65521
            return b_ << 16 | a_

        def lib_send(name, folder, data):
            st, r = sx(18, struct.pack("<IBBI", len(data) // 2, 1, folder, 0x3F800000) + name.encode())
            if st != 0:
                return None
            idx = struct.unpack_from("<II", r)[0]
            for o in range(0, len(data), 300):
                if sx(19, struct.pack("<I", o) + data[o:o + 300])[0] != 0:
                    return None
            return idx if sx(20, struct.pack("<I", adler(data)))[0] == 0 else None

        def lib_rows():
            machine.write(syms["smp_lib_state"], bytes(4))
            rows, k = [], 0
            st, r = sx(21, struct.pack("<H", 0))
            total = struct.unpack_from("<I", r)[0] if st == 0 and r else 0
            while len(rows) < total and k < 64:
                st, r = sx(21, struct.pack("<H", k))
                for j in range(4):
                    o = 4 + 31 * j
                    kk, fr, fo = struct.unpack_from("<H", r, o)[0], struct.unpack_from("<I", r, o + 2)[0], r[o + 6]
                    if fo != 0xFF:
                        rows.append((kk, fr, fo, r[o + 7:o + 31].split(b"\0")[0].decode("latin-1")))
                k += 4
            return rows

        def sval(v):
            return v - (1 << 32) if v >= 1 << 31 else v

        def fn(name, *args):
            call(name, *args)
            return sval(returned_d0() & 0xFFFFFFFF)

        def entry_of(slot):
            return struct.unpack_from("<IIII", machine.read(SM.MIRROR + 8 + 16 * slot, 16))

        def libid(slot):
            return struct.unpack("<I", machine.read(SM.MIRROR + SM.LIBID_OFFSET + 4 * slot, 4))[0]

        def step():
            period()
            call("smp_boot")

        def run_until(cond, n=6000):
            for _ in range(n):
                step()
                if cond():
                    return True
            return False

        def rec_slot():
            """the slot the recorder takes: rec_combo (FUNC + VOICE) opens the overlay and sets rec_dest = next_empty(0),
            as send() sets it for a take (rec.c)"""
            if long("rec_overlay"):
                call("rec_combo")               # (closed, to open it again)
            call("rec_combo")
            return sval(long("rec_dest"))

        def save_take(slot, place, frames, n=6000):
            """a take at PLACE in the recordings' area, saved into SLOT as rec.c saves one at its end"""
            rec_off = SM.REC_OFFSET + place
            for k in range(frames // 2):
                pool[rec_off // 4 + k] = rng.randrange(1 << 32)
            call("smp_count_cover", slot)
            machine.write(syms["smp_saved"], bytes(4))
            call("smp_save_recording", slot, place, frames, 1)
            got = run_until(lambda: long("smp_saved") != 0, n)
            return got, base + rec_off

        def take_named(slot, name, at):
            machine.write(SENTINEL + at, name + b"\0")
            call("smp_name_set", slot, SENTINEL + at)
            call("smp_rec_store_named", slot, SENTINEL + at)

        def named_by(addr):
            return [s_ for s_ in range(SM.REC_FIRST) if entry_of(s_)[0] == addr and entry_of(s_)[1]]

        status_out()
        run_until(lambda: long("smp_booted") == 2, 200)
        for s_ in [s_ for s_ in disk if s_ >= 0x6F0000]:
            del disk[s_]
        machine.write(syms["smp_lib_state"], bytes(4))
        st_f, rf = sx(17, b"DRUMS")
        fold = rf[0] if rf else 0
        machine.write(syms["smp_lp_bank"], bytes(4))      # bank A first (the default; smp_page.c sets it from the track's sample)
        facts, faults, diag = {}, {}, {}
        facts["a library"] = st_f == 0
        # A. the control
        sA = rec_slot()
        okA, addrA = save_take(sA, 4 << 20, 20000)
        rsA = long("smp_rs_done")
        take_named(sA, b"TAKEA", 0x3000)
        run_until(lambda: long("smp_rs_done") > rsA and libid(sA) != 0, 3000)
        run_until(lambda: False, 200)
        rowsA = lib_rows()
        facts["A: a take with nothing beside it: saved (1), in its slot, in RECORDED under its name, the word 1"] = (
            okA and long("smp_saved") == 1 and entry_of(sA)[0] == addrA and libid(sA) != 0
            and any(r[3] == "TAKEA" and r[2] == 1 for r in rowsA) and long("smp_rs_last") == 1)
        diag["A"] = {"slot": sA, "entry": [hex(x) for x in entry_of(sA)], "rows": rowsA, "rs_last": long("smp_rs_last")}
        if scenario == "losttake":
            # B. item 6: the load first, the take saved while it still copies
            big = lib_send("BIGLOAD", fold, bytes(rng.randrange(1, 256) for _ in range(2 * 70000)))   # 140 KB: three 64 KB passes
            facts["B: a library sample of 70,000 frames sent"] = big is not None
            done0, rs0 = long("smp_lp_done"), long("smp_rs_done")
            call("smp_lib_load", big)
            w0 = io["writes"]
            step()                              # the pass that takes it from the queue (lp_k, lp_slot set)
            step()                              # its first 64 KB copied: mid-copy, its entry not written yet
            diag["B_writes"] = io["writes"] - w0
            mid = fn("smp_lib_pending") == 1 and long("smp_lp_done") == done0
            sB = rec_slot()
            emptyB = fn("smp_slot_empty", sB)
            okB, addrB = save_take(sB, 8 << 20, 20000)
            savedB = sval(long("smp_saved"))
            take_named(sB, b"TAKEB", 0x3100)
            run_until(lambda: long("smp_lp_done") > done0 and fn("smp_lib_pending") == 0, 3000)
            run_until(lambda: False, 2000)      # the RECORDED copy's chance
            rowsB = lib_rows()
            loaded_at = fn("smp_lib_slot_of", big)
            diag["B"] = {"mid_copy": mid, "recorder_slot": sB, "slot_empty_then": emptyB, "saved": savedB,
                         "load_slot": loaded_at, "entry": [hex(x) for x in entry_of(sB)], "take_addr": hex(addrB),
                         "named_by": named_by(addrB), "libid": hex(libid(sB)), "lp_done": long("smp_lp_done") - done0,
                         "rs_done": long("smp_rs_done") - rs0, "rs_last": long("smp_rs_last"),
                         "in_recorded": any(r[3] == "TAKEB" for r in rowsB)}
            faults["B (item 6): the recorder takes the slot LOAD TO PROJECT is copying into"] = mid and emptyB == 1 and loaded_at == sB
            faults["B (item 6): the take, saved (1), is in no slot and not in RECORDED; the word still 1 (SAVED n)"] = (
                okB and savedB == 1 and not named_by(addrB) and not diag["B"]["in_recorded"]
                and long("smp_rs_done") == rs0 and long("smp_rs_last") == 1)
            # C. item 6, the other order: the take starts (its slot chosen, nothing written), the load ends meanwhile
            big2 = lib_send("SECOND", fold, bytes(rng.randrange(1, 256) for _ in range(2 * 30000)))
            sC = rec_slot()
            done1 = long("smp_lp_done")
            if "rec_taken" in syms:             # (v1.21: send() has set it when a take is armed or runs)
                machine.write(syms["rec_taken"], struct.pack(">i", sC))
            call("smp_lib_load", big2)
            run_until(lambda: long("smp_lp_done") > done1 and fn("smp_lib_pending") == 0, 3000)
            run_until(lambda: False, 200)
            loaded_c = fn("smp_lib_slot_of", big2)
            if "rec_taken" in syms:             # (and its save clears it)
                machine.write(syms["rec_taken"], struct.pack(">i", -1))
            okC, addrC = save_take(sC, 12 << 20, 20000)
            run_until(lambda: False, 300)
            diag["C"] = {"recorder_slot": sC, "load_slot_before_save": loaded_c, "after": fn("smp_lib_slot_of", big2),
                         "entry": [hex(x) for x in entry_of(sC)], "lp_done": long("smp_lp_done") - done1}
            faults["C (item 6): a sample loaded (done) while a take records goes from the project when the take is saved"] = (
                loaded_c == sC and okC and entry_of(sC)[0] == addrC and fn("smp_lib_slot_of", big2) < 0
                and long("smp_lp_done") > done1)
            # D. item 2: a refused save (no frames; no +Drive) keeps the last answer
            machine.write(syms["smp_saved"], struct.pack(">I", 1))
            call("smp_save_recording", 60, 16 << 20, 0, 1)
            d_frames = sval(long("smp_saved"))
            machine.write(BLK_READY, struct.pack(">I", 0))
            call("smp_save_recording", 61, 16 << 20, 2000, 1)
            d_store = sval(long("smp_saved"))
            machine.write(BLK_READY, struct.pack(">I", 1))
            run_until(lambda: False, 50)
            # and one asked while another runs (bn_save does not wait for it): the first's answer becomes the second's
            pool_off = SM.REC_OFFSET + (20 << 20)
            for k in range(20000):
                pool[pool_off // 4 + k] = rng.randrange(1 << 32)
            call("smp_save_recording", 62, 20 << 20, 40000, 1)
            call("smp_save_recording", 63, 24 << 20, 2000, 1)       # refused: a save runs
            run_until(lambda: long("smp_saved") != 0, 6000)
            d_busy = sval(long("smp_saved"))
            diag["D"] = {"no_frames": d_frames, "no_store": d_store, "while_saving": d_busy,
                         "slot63_empty": fn("smp_slot_empty", 63)}
            faults["D (item 2): a refused save leaves smp_saved 1 (rec.c: TRIM, SAVED n)"] = (
                d_frames == 1 and d_store == 1 and d_busy == 1 and diag["D"]["slot63_empty"] == 1)
            # F. item 3: a save that fails (the DSP answers no SEND: three tries, then -1) -> smp_saved -1, which rec.c reads as
            #    saved (TRIM); the slot's entry is in RAM (written as the save starts), the +Drive's directory never names it,
            #    and the take's RECORDED copy, if FILE NAME queues it, is the pool image's bytes, never written
            dsp["nosend"] = True
            sF = rec_slot()
            rsF = long("smp_rs_done")
            okF, addrF = save_take(sF, 2 << 20, 20000, 16000)   # (four 3,000-period waits)
            savedF = sval(long("smp_saved"))
            dsp["nosend"] = False
            wantF = struct.pack("<10000I", *[pool[(SM.REC_OFFSET + (2 << 20)) // 4 + k] & 0xFFFFFFFF for k in range(10000)])
            dirF = disk.get(STORE_SECTOR + 1 + (8 + 16 * sF) // 512, bytes(512))[(8 + 16 * sF) % 512:][:8]
            take_named(sF, b"TAKEF", 0x3300)
            run_until(lambda: long("smp_rs_done") > rsF, 3000)
            run_until(lambda: False, 200)
            rowF = [r for r in lib_rows() if r[3] == "TAKEF"]
            gotF = b""
            if rowF:
                sec = disk.get(0x700001 + rowF[0][0] // 8, bytes(512))
                atF = struct.unpack_from("<I", sec, 64 * (rowF[0][0] % 8))[0]
                gotF = b"".join(disk.get(atF + k, bytes(512)) for k in range(80))[:40000]
            diag["F"] = {"slot": sF, "saved": savedF, "entry_ram": [hex(x) for x in entry_of(sF)], "take_addr": hex(addrF),
                         "dir_on_drive": dirF.hex(), "in_recorded": bool(rowF), "copy_exact": gotF == wantF,
                         "copy_zero_bytes": gotF.count(0), "rs_last": long("smp_rs_last")}
            faults["F (item 3): a failed save (-1) is read as saved; its RECORDED copy is not the take"] = (
                savedF == -1 and entry_of(sF)[0] == addrF and bool(rowF) and gotF != wantF)
            # G. v1.23 (F91's residue): the slot's entry stays in RAM (it plays), but no directory write names it on the +Drive: a name
            #    given it (take_named) writes the page; the page and its header must agree, every other take there. The control:
            #    the same write with smp_unsaved_out 0 names it, as v1.22. And a sample that has the slot since is not left out
            if "smp_unsaved_out" in syms:
                def drive_dir():
                    page_ = b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(SM.DATA_OFFSET // 512))
                    return page_

                def drive_entry(page_, s_):
                    return struct.unpack_from("<II", page_, 8 + 16 * s_)

                def rename(tag):
                    n0 = io["writes"]
                    machine.write(SENTINEL + 0x3400, tag + b"\0")
                    call("smp_name_set", sF, SENTINEL + 0x3400)
                    run_until(lambda: False, 200)
                    return io["writes"] > n0
                ram0 = entry_of(sF)
                wrote = rename(b"GONE")
                pg = drive_dir()
                others = [s_ for s_ in range(SM.REC_FIRST) if s_ != sF and entry_of(s_)[1]]
                call("smp_pl_read_image")               # what a power-on reads: the header's sum against the page
                back_ok = long("smp_dir_ok") == 1 and all(entry_of(s_) == struct.unpack_from("<IIII", pg, 8 + 16 * s_) for s_ in others)
                emptied = entry_of(sF)[:2] == (0, 0)
                machine.write(SM.MIRROR + 8 + 16 * sF, struct.pack("<IIII", *ram0))
                facts["G: a take not saved is not named on the +Drive, plays on; the page reads back whole, every other take in it"] = (
                    ram0[0] == addrF and wrote and drive_entry(pg, sF) == (0, 0) and len(others) >= 3 and back_ok and emptied)
                # v1.24: sliced since (bytes 13 and 14 of its entry): still that take, still not named. Control: v1.23-t1
                machine.write(SM.MIRROR + 8 + 16 * sF + 13, bytes([8, 1]))
                rename(b"CUT")
                facts["G: a take not saved and sliced since is not named either"] = drive_entry(drive_dir(), sF) == (0, 0)
                machine.write(SM.MIRROR + 8 + 16 * sF, struct.pack("<IIII", *ram0))
                machine.write(syms["smp_unsaved_out"], struct.pack(">I", 0))
                rename(b"OLD")
                pc = drive_dir()
                facts["G: the control (v1.22's write) names its frames, never written"] = drive_entry(pc, sF)[0] == addrF
                machine.write(syms["smp_unsaved_out"], struct.pack(">I", 1))
                other = (base + SM.DATA_OFFSET + 0x10000, 1234, 0x3F800000, 1)      # another sample there since
                machine.write(SM.MIRROR + 8 + 16 * sF, struct.pack("<IIII", *other))
                rename(b"NEW")
                pn = drive_dir()
                facts["G: another sample in that slot since is written"] = drive_entry(pn, sF) == other[:2]
                machine.write(SM.MIRROR + 8 + 16 * sF, struct.pack("<IIII", *ram0))
                rename(b"GONE")
                diag["G"] = {"others": others, "wrote": wrote, "back_ok": back_ok, "drive": [hex(x) for x in drive_entry(pg, sF)]}
            # I. v1.23 (audit F101): a failed take stays off the +Drive after the next save too, and it alone: another project's take
            #    in its slot at its place is written, in the page and in the project's list; a new DIR forgets every failed take;
            #    a pool send from the computer waits for a save. Controls: b496bff1, where I2 to I4 fail; I5's first half
            if "smp_uns_slot" in syms:
                def i_entry(s_):
                    return struct.unpack_from("<IIII", drive_dir(), 8 + 16 * s_)

                def i_fail(place_):
                    dsp["nosend"] = True
                    s_ = rec_slot()
                    _, a_ = save_take(s_, place_, 20000, 16000)
                    bad_ = sval(long("smp_saved")) == -1
                    dsp["nosend"] = False
                    run_until(lambda: False, 3000)
                    return s_, a_, bad_

                def i_put(s_, e_):
                    machine.write(SM.MIRROR + 8 + 16 * s_, struct.pack("<IIII", *e_))
                s1, a1, bad1 = i_fail(2 << 20)
                s2 = rec_slot()
                _, a2 = save_take(s2, 6 << 20, 20000)
                good2 = sval(long("smp_saved")) == 1
                run_until(lambda: False, 3000)
                i2 = [i_entry(s1)[:2], i_entry(s2)[0]]
                facts["I2: after the next take is saved, the failed one is still not named, and plays"] = (
                    bad1 and good2 and s1 != s2 and i2 == [(0, 0), a2] and entry_of(s1)[0] == a1)
                s3, a3, bad3 = i_fail(10 << 20)
                i_put(s3, (a3, 12000, 0x3F800000, 1))               # another project's own take: its slot, its place
                rc3 = fn("smp_pl_dir_commit", long("smp_hi"))
                e3 = i_entry(s3)
                scr = SENTINEL + 0x6000
                machine.write(scr, bytes(machine.read(SM.MIRROR, SM.DATA_OFFSET)))
                call("smp_pl_drop_unsaved", scr)
                l3 = struct.unpack_from("<IIII", machine.read(scr, SM.DATA_OFFSET), 8 + 16 * s3)
                facts["I3: another take in a failed one's slot, at its place, is written: the page and the project's list"] = (
                    bad3 and rc3 == 0 and e3[:2] == (a3, 12000) and l3[:2] == (a3, 12000))
                machine.write(syms["smp_saved"], bytes(4))
                s4 = rec_slot()
                call("smp_count_cover", s4)
                call("smp_save_recording", s4, 14 << 20, 20000, 1)
                run_until(lambda: False, 20)
                ref = sx(8, struct.pack(">I", 8 << 20))[0], sx(7)[0], sx(9)[0]
                mid = sval(long("smp_saved")) == 0
                fn("smp_pl_idle", 1)                                # a switch ends it after six seconds
                a4 = base + SM.REC_OFFSET + (14 << 20)
                cut = entry_of(s4)
                i_put(s4, (a4, 9000, 0x3F800000, 1))
                rc4 = fn("smp_pl_dir_commit", long("smp_hi"))
                facts["I4: a save ended by a switch: the next project's take there is written"] = (
                    mid and sval(long("smp_saved")) == -1 and rc4 == 0 and i_entry(s4)[:2] == (a4, 9000))
                facts["I4: BEGIN, FORGET and END from the computer refused while it ran"] = ref == (1, 1, 1)
                i_put(s4, cut)                                      # the same entry to the byte (two takes of one fixed length)
                fn("smp_pl_dir_commit", long("smp_hi"))
                e5 = i_entry(s4)[:2]
                call("smp_unsaved_forget")                          # apply(): a new DIR
                fn("smp_pl_dir_commit", long("smp_hi"))
                facts["I5: an entry the same to the byte: left out (control) until DIR is another project's, then written"] = (
                    cut[1] == 20000 and e5 == (0, 0) and i_entry(s4)[:2] == cut[:2])
                diag["I"] = {"slots": [s1, s2, s3, s4], "i2": [hex(x) for x in (*i2[0], i2[1])], "e3": [hex(x) for x in e3],
                             "l3": [hex(x) for x in l3], "refused": ref, "e5": e5, "cut": [hex(x) for x in cut]}
            # H. v1.23 (audit F99): the DSP is told which banks are off, only when that changes, and told when they are on again
            if "smp_bkoff_sent" in syms:
                before = dsp["cmds"].count(SM.CMD_BANKS)
                machine.write(syms["smp_bank_blocked"], struct.pack(">I", 1))
                run_until(lambda: False, 5000)
                n1, m1_ = dsp["cmds"].count(SM.CMD_BANKS), dsp.get("bkoff")
                run_until(lambda: False, 2000)
                n2 = dsp["cmds"].count(SM.CMD_BANKS)
                machine.write(syms["smp_bank_blocked"], struct.pack(">I", 0))
                run_until(lambda: False, 5000)
                diag["H"] = {"before": before, "off": [n1, m1_], "still": n2, "on": [dsp["cmds"].count(SM.CMD_BANKS), dsp.get("bkoff")]}
                facts["H: banks B..D off here: the DSP told once, and told again when they are back"] = (
                    n1 == before + 1 and m1_ == 7 and n2 == n1 and diag["H"]["on"] == [n2 + 1, 0])
            # E. item 1: a send from the computer that never ends (a sample not in the pool waits beside the take)
            big3 = lib_send("THIRD", fold, bytes(rng.randrange(1, 256) for _ in range(2 * 5000)))
            st_e, _ = sx(18, struct.pack("<IBBI", 1000, 1, fold, 0x3F800000) + b"HALFWAY")
            sE = rec_slot()
            okE, addrE = save_take(sE, 28 << 20, 20000)
            rsE, doneE = long("smp_rs_done"), long("smp_lp_done")
            take_named(sE, b"TAKEE", 0x3200)
            call("smp_lib_load", big3)
            run_until(lambda: False, 9000)      # six seconds: a send only just begun is left alone
            early = long("smp_rs_done") - rsE, long("smp_lp_done") - doneE
            run_until(lambda: long("smp_rs_done") > rsE and long("smp_lp_done") > doneE, 27000)   # to 24 s, past the 20
            diag["E"] = {"begin": st_e, "slot": sE, "rs_done": long("smp_rs_done") - rsE, "lp_done": long("smp_lp_done") - doneE,
                         "libid": hex(libid(sE)), "early": early, "pending": fn("smp_lib_pending"), "rs_last": long("smp_rs_last")}
            faults["E (item 1): a send begun and never ended holds the take's copy or LOAD TO PROJECT for good (24 s)"] = (
                long("smp_rs_done") == rsE or long("smp_lp_done") == doneE)
            facts["E: the send left alone for its first 6 s; its next WRITE refused after"] = (
                st_e == 0 and okE and early == (0, 0) and sx(19, struct.pack("<I", 0) + bytes(300))[0] == 1)
        uc.hook_del(hs)
        out["losttake"] = {"facts": facts, "faults": faults}
        out["diag"] = diag
        out["ok"] = all(facts.values()) and not any(faults.values())
    elif scenario == "notcopied":
        # v1.22 (the sibling firmware's handoff of 2026-12-29): a copy into RECORDED that is not made is said (smp_rs_fails),
        # the user's own drop is not; a slot list the +Drive refuses is tried again, given up after 20 and said. A build
        # without smp_rs_fails reads 0 for it and fails (the control: v1.21-t1)
        def cnt(name):
            return long(name) if name in syms else 0

        def step():
            period()
            call("smp_boot")

        def run(n):
            for _ in range(n):
                step()

        def until(cond, n):
            for _ in range(n):
                step()
                if cond():
                    return True
            return False

        def take(slot, place, name, at):
            rec_off = SM.REC_OFFSET + place
            for k in range(10000):
                pool[rec_off // 4 + k] = rng.randrange(1 << 32)
            call("smp_count_cover", slot)
            machine.write(syms["smp_saved"], bytes(4))
            call("smp_save_recording", slot, place, 20000, 1)
            ok_ = until(lambda: long("smp_saved") != 0, 6000) and long("smp_saved") == 1
            machine.write(SENTINEL + at, name + b"\0")
            call("smp_name_set", slot, SENTINEL + at)
            return ok_

        def store(slot, at):
            call("smp_rec_store_named", slot, SENTINEL + at)

        def ram_entry(slot):
            return machine.read(SM.MIRROR + 8 + 16 * slot, 16)

        def drive_entry(slot):
            o = 8 + 16 * slot
            return (disk.get(STORE_SECTOR + 1 + o // 512, bytes(512)) + disk.get(STORE_SECTOR + 2 + o // 512, bytes(512)))[o % 512:][:16]

        status_out()
        until(lambda: long("smp_booted") == 2, 200)
        run(200)
        machine.write(syms["smp_lib_state"], bytes(4))
        facts, diag = {}, {}
        # A. the control: copied, nothing said
        f0, d0_ = cnt("smp_rs_fails"), long("smp_rs_done")
        okA = take(3, 4 << 20, b"TAKEA", 0x3000)
        store(3, 0x3000)
        facts["A: a copy made: one more in RECORDED, nothing said"] = (
            okA and until(lambda: long("smp_rs_done") == d0_ + 1, 4000) and cnt("smp_rs_fails") == f0)
        # A2. v1.24 (the sibling firmware's note of 2027-01-01): sliced on the unit before its copy: bytes 13 (slices) and 14 (bit 0) of
        # its entry are set, and the format is byte 12 alone. Copied, nothing said; and a loaded sample sliced since is
        # still that sample for the +DRIVE browser (smp_lib_slot_of). Control: v1.23-t1, where both fail
        def mark(slot, n, on):
            machine.write(SM.MIRROR + 8 + 16 * slot + 13, bytes([n, on]))

        def lib_slot(slot):
            """the slot the browser finds for SLOT's library sample: its row by the name, as smp_lib_slot_of reads it"""
            for k_ in range(64):
                call("smp_lib_slot_of", k_)
                if returned_d0() == slot:
                    return k_
            return -1
        okS = take(9, 12 << 20, b"TAKES", 0x3600)
        run(400)
        f1, d1 = cnt("smp_rs_fails"), long("smp_rs_done")
        mark(9, 8, 1)
        store(9, 0x3600)
        copiedS = until(lambda: long("smp_rs_done") == d1 + 1 or cnt("smp_rs_fails") > f1, 4000) and long("smp_rs_done") == d1 + 1
        run(300)
        plain = lib_slot(3)
        mark(3, 8, 1)
        sliced = lib_slot(3)
        mark(3, 0, 0)
        diag["A2"] = {"copied": copiedS, "fails": cnt("smp_rs_fails") - f1, "plain": plain, "sliced": sliced, "own": lib_slot(9)}
        facts["A2: sliced before its copy: copied, nothing said; a loaded sample sliced since is still found"] = (
            okS and copiedS and cnt("smp_rs_fails") == f1 and plain >= 0 and sliced == plain)
        mark(9, 0, 0)
        f0, d0_ = cnt("smp_rs_fails"), long("smp_rs_done") - 1
        # B. its slot emptied by something else before the copy: said, once
        okB = take(4, 6 << 20, b"TAKEB", 0x3100)
        run(400)
        store(4, 0x3100)
        machine.write(SM.MIRROR + 8 + 16 * 4, bytes(16))
        run(600)
        facts["B: its slot empty before the copy: said once, not copied"] = (
            okB and cnt("smp_rs_fails") == f0 + 1 and long("smp_rs_done") == d0_ + 1 and long("smp_rs_last") == 3)
        # C. dropped by the user: nothing said, nothing copied
        okC = take(5, 8 << 20, b"TAKEC", 0x3200)
        run(400)
        store(5, 0x3200)
        call("smp_discard", 5)
        run(1500)
        facts["C: dropped by the user: nothing copied, nothing said"] = (
            okC and cnt("smp_rs_fails") == f0 + 1 and long("smp_rs_done") == d0_ + 1)
        # D. a chunk of the copy refused: said
        okD = take(6, 10 << 20, b"TAKED", 0x3300)
        run(400)
        io["wrefuse"] = [0x700000, 1 << 31, 1]
        store(6, 0x3300)
        until(lambda: io["wrefuse"][2] == 0, 3000)
        run(600)
        facts["D: the +Drive refuses the copy: said, not copied"] = (
            okD and io["wrefuse"][2] == 0 and cnt("smp_rs_fails") == f0 + 2 and long("smp_rs_done") == d0_ + 1)
        io.pop("wrefuse")
        # E. the slot list refused once: written 3 s later
        run(400)
        io["wrefuse"] = [STORE_SECTOR + 1, STORE_SECTOR + 1 + SM.DATA_OFFSET // 512, 1]
        call("smp_discard", 3)
        run(300)
        stale = drive_entry(3) != ram_entry(3)
        facts["E: a slot list refused once is written 3 s later"] = (
            io["wrefuse"][2] == 0 and stale and until(lambda: drive_entry(3) == ram_entry(3), 6000))
        # F. refused for good: tried for a minute, given up and said; the next change is written
        run(400)
        io["wrefuse"] = [STORE_SECTOR + 1, STORE_SECTOR + 1 + SM.DATA_OFFSET // 512, 1 << 30]
        g0, w0 = cnt("smp_ed_given"), cnt("smp_ed_refused")
        call("smp_discard", 6)
        until(lambda: cnt("smp_ed_given") > g0, 100000 if "smp_ed_given" in syms else 6000)
        tries = cnt("smp_ed_refused") - w0
        free = False
        if "smp_pl_idle" in syms:
            call("smp_pl_idle", 0)
            free = returned_d0() == 1
        io.pop("wrefuse")
        machine.write(SENTINEL + 0x3400, b"AGAIN\0")
        call("smp_name_set", 4, SENTINEL + 0x3400)
        facts["F: refused for good: 20 tries, said, a switch not held; the next change written"] = (
            tries == 20 and cnt("smp_ed_given") == g0 + 1 and free and until(lambda: drive_entry(6) == ram_entry(6), 6000))
        # G. a project switch while the +Drive refuses: held at the first refusal, let go at the second
        held = go = False
        if "smp_pl_idle" in syms:
            run(400)
            io["wrefuse"] = [STORE_SECTOR + 1, STORE_SECTOR + 1 + SM.DATA_OFFSET // 512, 1 << 30]
            r0 = cnt("smp_ed_refused")
            call("smp_discard", 4)
            until(lambda: cnt("smp_ed_refused") > r0, 600)
            call("smp_pl_idle", 0)
            held = returned_d0() == 0
            until(lambda: cnt("smp_ed_refused") > r0 + 1, 6000)
            call("smp_pl_idle", 0)              # (gives it up)
            call("smp_pl_idle", 0)
            go = returned_d0() == 1
            io.pop("wrefuse")
        facts["G: a project switch waits for one refusal, not for two"] = held and go
        # H. FUNC + YES on FLEX REC says why nothing was saved (Q-D-59: "NOTHING TO SAVE" with bank A full). No take 0; a
        # take still recording 2; bank A full 1; a slot free: saved, nothing said; asked again while that save runs 3
        if "bn_nothing_why" in syms:
            def put(name, v, n=4):
                machine.write(syms[name], v.to_bytes(n, "big"))

            def asked():
                put("bn_nothing_at", 0)
                call("bn_save")
                return long("bn_nothing_why") if long("bn_nothing_at") else "saved"
            until(lambda: False, 600)
            tb = machine.read(0x42431A6C, 1)[0]
            call("rt_buf_of", tb)
            ix = 2 * returned_d0() + machine.read(syms["rt_play"] + returned_d0(), 1)[0]
            keep = machine.read(SM.MIRROR + 8, 16 * 123)
            was = [(at_, bytes(machine.read(at_, 4))) for at_ in (syms["rt_on"], syms["rt_cur"], syms["rt_rbytes"] + 4 * ix,
                                                                  syms["rt_rplace"] + 4 * ix)]
            put("rt_on", 1)
            put("rt_cur", 0xFFFFFFFF)
            machine.write(syms["rt_rbytes"] + 4 * ix, bytes(4))
            why = [asked()]
            machine.write(syms["rt_rbytes"] + 4 * ix, (40000).to_bytes(4, "big"))
            machine.write(syms["rt_rplace"] + 4 * ix, (12 << 20).to_bytes(4, "big"))
            put("rec_state", 2)
            why.append(asked())
            put("rec_state", 0)
            full = struct.pack("<4I", 0x84000000 + SM.REC_OFFSET + (12 << 20), 20000, 1, 0)     # (the DSP's order; link.c smp_slot_empty)
            machine.write(SM.MIRROR + 8, full * 123)
            why.append(asked())
            machine.write(SM.MIRROR + 8 + 16 * 100, bytes(32))
            why.append(asked())
            why.append(asked())
            facts["H: FLEX REC's FUNC + YES says why: no take, recording, bank A full, saved, refused"] = why == [0, 2, 1, "saved", 3]
            diag["why"] = why
            until(lambda: long("smp_saved") != 0, 6000)
            machine.write(SM.MIRROR + 8, keep)
            for at_, b_ in was:                  # 2026-12-30: the made-up take gone again (dropload, two scenes on, found its room taken)
                machine.write(at_, b_)
        else:
            facts["H: FLEX REC's FUNC + YES says why: no take, recording, bank A full, saved, refused"] = False
        # I (audit pass 40, F94): refusals are counted in a row. A slice table refused once and written on its retry, then the next
        # change's slot list refused once: a project switch waits for its retry. What a switch does give up is counted (and said)
        after = kept = counted = False
        if "smp_ed_given" in syms:
            until(lambda: False, 6000)
            okI = take(7, 14 << 20, b"TAKEI", 0x3500)
            run(900)
            machine.write(SENTINEL + 0x3600, struct.pack(">6I", 0, 5000, 0, 5000, 10000, 0))
            io["wrefuse"] = [STORE_SECTOR + 1 + SM.SLICE_AREA // 512, STORE_SECTOR + 1 + SM.REC_END // 512, 1]
            call("smp_slices_set", 7, SENTINEL + 0x3600, 2)
            until(lambda: io["wrefuse"][2] == 0, 3000)
            run(6000)
            r1 = cnt("smp_ed_refused")
            io["wrefuse"] = [STORE_SECTOR + 1, STORE_SECTOR + 1 + SM.DATA_OFFSET // 512, 1]
            call("smp_discard", 7)
            until(lambda: cnt("smp_ed_refused") > r1, 600)
            g1 = cnt("smp_ed_given")
            call("smp_pl_idle", 0)
            kept = okI and returned_d0() == 0 and cnt("smp_ed_given") == g1
            after = until(lambda: drive_entry(7) == ram_entry(7), 6000)
            machine.write(SENTINEL + 0x3400, b"LAST\0")
            io["wrefuse"] = [STORE_SECTOR + 1, STORE_SECTOR + 1 + SM.DATA_OFFSET // 512, 1 << 30]
            r1 = cnt("smp_ed_refused")
            call("smp_name_set", 8, SENTINEL + 0x3400)
            call("smp_discard", 8)
            until(lambda: cnt("smp_ed_refused") > r1 + 1, 12000)
            call("smp_pl_idle", 0)
            counted = cnt("smp_ed_given") == g1 + 1
            io.pop("wrefuse")
        facts["I: refusals count in a row: one long since written costs the next change nothing; a switch's drop is counted"] = (
            kept and after and counted)
        diag["I"] = [kept, after, counted]
        diag.update(rs_fails=cnt("smp_rs_fails") - f0, rs_done=long("smp_rs_done") - d0_, tries=tries, stale=stale, free=free)
        out["notcopied"] = facts
        out["diag"] = diag
        out["ok"] = all(facts.values())
    elif scenario == "norm":
        status_out()
        for _ in range(200):                    # past the boot's RAM check
            period()
            call("smp_boot")
            if long("smp_booted") == 2:
                break
        # v0.41 (the owner: a resampled take ~6 dB under what was played; the DT2 normalises a
        # take's peak to full scale, any take that is not silence): takes peaking at 4,000,
        # 32,000 and 10 (-70 dBFS, a hiss's level; a sine, 2,000 frames) saved in turn: each
        # normalised in the +Drive's copy to full scale -- 32,767 at most, by the gain
        # (32,767 << 16) / peak, link.c's own arithmetic, every frame exact, nothing clipped;
        # then a take of exact zeros: zeros. v0.30..v0.40 took them to -6 dBFS (16,384), the
        # quiet one by +24 dB at most
        import math as _m
        def still(ms):                          # the longest run of one mark
            best = run = 0
            for a, b in zip([None] + ms, ms):
                run = run + 1 if a == b else 1
                best = max(best, run)
            return best
        norms = []
        # v0.63 (the owner: saving a FLEX buffer normalised the take its buffer still plays): a
        # fifth take, peak 4,000 as the first, saved as rec.c's bn_save saves one (smp_save_keep
        # set): kept exactly as it lies on the +Drive, never normalised (no state 3 or 4), and
        # smp_save_keep cleared by the save. The first take is its negative control
        # 2026-12-26 (the owner: stereo recording): a sixth and seventh, stereo (format 2, a frame a word), L's peak 4,000 and
        # R's a quarter of it: normalised by one gain for both, so the sides keep their balance; and kept as it lies
        for j, pk in enumerate((4000, 32000, 10, 0, 4000, 4000, 4000)):
            keep, two = j in (4, 6), j >= 5 and bool(SM.STEREO)      # (without stereo: two more mono takes)
            nslot, nplace, nfr = 41 + j, (20, 24, 28, 12, 16, 4, 8)[j] << 20, 2000
            # (the silent take lay at 32 MB until 2026-12-26: past the area's end, so it was refused and nothing was tested)
            assert nplace + 4 * nfr <= SM.REC_BYTES
            machine.write(syms["smp_saved"], bytes(4))    # (a refused save leaves the last one's answer standing)
            noff = SM.REC_OFFSET + nplace
            fr = [int(round(pk * _m.sin(2 * _m.pi * 7 * k / nfr + 0.3))) for k in range(nfr)]
            fr[123] = -pk                        # (its peak, exactly; 0: all zero)
            if two:
                fr = [x for k in range(nfr) for x in (fr[k], int(round(pk / 4 * _m.sin(2 * _m.pi * 3 * k / nfr))))]
            for k in range(len(fr) // 2):
                pool[noff // 4 + k] = (fr[2 * k] & 0xFFFF) | (fr[2 * k + 1] & 0xFFFF) << 16
            if keep:
                machine.write(syms["smp_save_keep"], struct.pack(">I", 1))
            call("smp_save_recording", nslot, nplace, nfr, 2 if two else 1)
            keep_cleared = struct.unpack(">I", machine.read(syms["smp_save_keep"], 4))[0] == 0
            # v0.41 (the owner: NORMALIZING sat, then the RECORDER came back; rec.c gives a save
            # up after 20 s in which smp_save_mark() does not move): the mark, read each period
            # (its bits 28..31 are the save's state), must move while the normalised take goes
            # back to the DSP (state 4) as it did while the take was saved (states 1, 2) and
            # normalised (3). v0.33..v0.40's mark stood still through state 4
            marks, norm_marks, back_marks = [], [], []
            for _ in range(4000):
                period()
                call("smp_boot")
                call("smp_save_mark")
                marks.append(returned_d0() & 0xFFFFFFFF)
                call("smp_norm_state")               # (which state a mark is of: its top bits are mixed with the loader's place)
                if returned_d0():
                    norm_marks.append(marks[-1])
                    call("smp_work_pct")             # (50 and up: the normalised take goes back to the DSP, state 4)
                    if returned_d0() >= 50:
                        back_marks.append(marks[-1])
                if long("smp_saved"):
                    break
            by_state = {}
            for mk in marks:
                by_state.setdefault(mk >> 28, set()).add(mk)
            raw = b"".join(disk.get(STORE_SECTOR + 1 + noff // 512 + k, bytes(512)) for k in range((len(fr) * 2 + 511) // 512))
            back = list(struct.unpack_from(f"<{len(fr)}h", raw))
            dent = disk.get(STORE_SECTOR + 1 + (8 + 16 * nslot) // 512, bytes(512))[(8 + 16 * nslot) % 512:][:16]
            g = (32767 << 16) // pk if 0 < pk < 32767 and not keep else 1 << 16
            gi, gf = g >> 16, g & 0xFFFF

            def scale(v):
                w = v * gi + ((v * gf) >> 16)
                return max(-32768, min(32767, w))
            want = [scale(v) for v in fr]
            # v1.21 (the sibling firmware's finding): the DSP's own frames after the save, against the take as it must now be: until
            # v1.20 range_held dropped the normalised take's reload, the save said done, and the take played as recorded
            dsp_words = [pool.get(noff // 4 + k, 0) & 0xFFFFFFFF for k in range(len(fr) // 2)]
            dsp_back = [((w >> sh & 0xFFFF) ^ 0x8000) - 0x8000 for w in dsp_words for sh in (0, 16)]
            wave = None                          # TRIM's waveform (a take under full scale: a tenth of its column peaks at least)
            if "smp_overview" in syms:
                call("smp_overview", nslot)
                at_ = returned_d0() & 0xFFFFFFFF
                wave = max(machine.read(at_, 100)) if at_ else 0
            peak = max(abs(v) for v in back)
            norms.append({"peak_in": pk, "peak_out": peak, "exact": back == want,
                          "dsp_exact": dsp_back == want, "dsp_as_recorded": dsp_back == fr,
                          "dropped": long("smp_dropped"), "wave": wave,
                          "clipped": any(not -32768 <= v * gi + ((v * gf) >> 16) <= 32767 for v in fr),
                          "saved": struct.unpack(">i", machine.read(syms["smp_saved"], 4))[0],
                          "mark_states": {str(k): len(v) for k, v in sorted(by_state.items())},
                          # (a period is a frame, 1/1500 s; rec.c gives a save up after 30,000 frames without a move)
                          "mark_moves_in_reload": (len(set(back_marks)) >= 2 or len(back_marks) < 2) and still(norm_marks) <= 1500,
                          "mark_judged": len(back_marks) >= 5,
                          "normalising_states": [3, 4] if norm_marks else [], "norm_marks": [len(norm_marks), len(set(norm_marks)), still(norm_marks), len(back_marks), len(set(back_marks))],
                          "keep": keep, "keep_cleared": keep_cleared,
                          "entry": list(struct.unpack("<IIII", dent)[1::2])})        # frames, format
        out["norm"] = norms
        ok_norm = (all(n["exact"] and n["dsp_exact"] and n["saved"] == 1 for n in norms)
                   and all(n["peak_out"] in (32767, 32768) and not n["clipped"] for n in norms[:3])
                   and all(n["wave"] is None or n["wave"] >= 200 for n in norms[:3])       # full scale: 255 at most
                   and norms[3]["peak_out"] == 0
                   and all(n["mark_moves_in_reload"] for n in norms[:3])      # (the zero take is not normalised)
                   and norms[4]["peak_out"] == 4000 and norms[4]["normalising_states"] == []
                   and norms[4]["keep_cleared"] and norms[0]["peak_out"] != 4000)   # v0.63: a FLEX save kept as it lies
        ok_two = (sum(n["mark_judged"] for n in norms) >= 3        # (a send-back of one period shows no move either way)
                  and norms[5]["peak_out"] in (32767, 32768) and not norms[5]["clipped"] and norms[5]["mark_moves_in_reload"]
                  and norms[6]["peak_out"] == 4000 and norms[6]["normalising_states"] == [] and norms[6]["keep_cleared"]
                  and [n["entry"] for n in norms] == [[2000, 1]] * 5 + [[2000, 2 if SM.STEREO else 1]] * 2)
        out["ok"] = bool(ok_norm and ok_two)
    out["log"] = log[-8:]
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--build", default="out/waverider-m5")
    p.add_argument("--root", default=str(HERE.parent))
    p.add_argument("--snapshot", default=SNAP)
    p.add_argument("--warmup", type=int, default=20_000_000)
    p.add_argument("--steps", default="func-src,wait:20,png:menu,down,down,png:cursor,"
                   "yes,wait:30,png:syn,frame:after")
    p.add_argument("--png-dir", default=None)
    p.add_argument("--json", default=None)
    p.add_argument("--stock", action="store_true", help="install nothing: the control")
    p.add_argument("--regs-at", action="append", default=[], help="record registers at VA")
    p.add_argument("--item-log", action="store_true", help="log every UI-queue item the main loop pops")
    p.add_argument("--access", action="append", default=[], metavar="VA:N",
                   help="record every read and write of N bytes at VA, by PC")
    p.add_argument("--count", action="append", default=[], metavar="VA",
                   help="count the entries to VA (after reset-trace, if one is given)")
    p.add_argument("--snapshot-image", default=None,
                   help="the MAIN OS section the snapshot was booted with (default: <snapshot>.section_3_MAIN_OS.bin): "
                        "its edits are put back to stock before the build is installed")
    p.add_argument("--isr-frame", type=int, default=0, metavar="F",
                   help="v0.34: the audio interrupt fires on its own, every F instructions of the "
                        "UI's (digikit's SSI0/eDMA48/50 event source: the DMA's minor loops, the "
                        "channel-50 major interrupt, vector 170, the forced vector 191, the ISR "
                        "0x40025e36 preempting whatever runs), as on the unit, where it takes "
                        "about 55 %% of the ColdFire's time (docs/timing-model.md). 0: only "
                        "`frame:` steps enter it, as before")
    p.add_argument("--stack-at", action="append", default=[], metavar="VA",
                   help="at every entry to VA, the code addresses on the stack: who calls it")
    p.add_argument("--regs-last", type=int, default=0, metavar="N",
                   help="keep the last N register rows at each --regs-at VA, not the first 6")
    p.add_argument("--args-at", action="append", default=[],
                   help="keep the long arguments of the last entry to VA (for call: argN@VA)")
    p.add_argument("--label-log", action="store_true",
                   help="log every getShortName call (caller, this, id, this+0xDE) and every read of a "
                        "record's short-name field (+0x30), with the reading code: where the SYN page's labels come from")
    p.add_argument("--pixel-callers", default=None, metavar="X0,Y0,X1,Y1",
                   help="for every setPixel inside the box, the code addresses on the stack: who draws it")
    p.add_argument("--panel-writers", default=None, metavar="X0,Y0,X1,Y1",
                   help="every write to the two panel buffers (0x44622bc8, 0x44622fc8; 16 B a row) "
                        "inside the pixel box, with the code addresses on the stack")
    p.add_argument("--set-d0-at", action="append", default=[], metavar="VA:VALUE",
                   help="set d0 to VALUE each time VA is reached (a stock condition this "
                        "emulator cannot meet, e.g. a saved project: 0x4005f5c6:0 lets FUNC + "
                        "SETTINGS put up its SAVE ALL question)")
    p.add_argument("--watch-types", action="store_true",
                   help="log every write to a track's machine type byte (sound+0xDE)")
    a = p.parse_args()

    root = pathlib.Path(a.root)
    build = root / a.build
    png_dir = pathlib.Path(a.png_dir) if a.png_dir else build / ("screens-stock" if a.stock else "screens")
    # v0.34: the SSI request cadence that makes one audio frame (32 requests, the TCD's
    # major loop) F instructions long, on digikit's instruction clock (emu.pit.INSTR_PER_SEC)
    isr_flags = {}
    if a.isr_frame:
        INSTR_PER_SEC = 4_680_000              # emu.pit.INSTR_PER_SEC (digikit is on the path once Machine is built)
        isr_flags = dict(ssi0_request_hz=max(1, round(32 * INSTR_PER_SEC / a.isr_frame)), ssi0_legacy_upgrade=True)
    machine = Machine(a.snapshot, **isr_flags)
    # v0.93: the pool's mirror (SMP_MIRROR, 5 MB up to 0x47000000) is RAM on the unit, so it is mapped
    # whole, as emu_coupled, emu_flexcore and emu_bouncegone map it. The snapshot holds only the pages
    # stock had touched, so the mod's first touch of a mirror page (v0.93's slides at +0x440000) is no
    # missing hardware. A first touch anywhere else outside the snapshot, above the mirror included, is
    # still recorded as a fault (the fuzz's control: sl_v moved to 0x47040000 fails it).
    from unicorn import UC_PROT_ALL as _PROT, UcError as _UcErr
    from dnfw.sampler import machines as _SMm
    for _page in range(_SMm.MIRROR, _SMm.MIRROR + _SMm.MIRROR_BYTES, 0x100000):
        try:
            machine.uc.mem_map(_page, 0x100000, _PROT)
        except _UcErr:
            pass                               # already in the snapshot
    if a.isr_frame:
        from emu.pit import INSTR_PER_SEC as _ips
        assert _ips == INSTR_PER_SEC, "digikit's instruction clock changed: recalibrate --isr-frame"
        # The snapshot's vector 170 is the frame-alignment routine (docs/audio-dma.md: it
        # searches the receive half for the DSP's 0x007FFFFF marker, then installs the
        # pending normal channel-50 callback, which forces vector 191, the audio ISR). The
        # emulator has no DSP to send the marker, so do what its success path does: the
        # pending callbacks into vectors 168 and 170, cleared, and the aligned flag set
        pend170, pend168 = machine.long(A(0x42C4BAF4)), machine.long(A(0x42C4BAF8))
        if machine.long(0x400002A8) == A(0x400D5470) and pend170:
            machine.write(0x400002A8, struct.pack(">I", pend170))
            machine.write(A(0x42C4BAF4), b"\0\0\0\0")
            if pend168:
                machine.write(0x400002A0, struct.pack(">I", pend168))
                machine.write(A(0x42C4BAF8), b"\0\0\0\0")
            machine.write(A(0x42C4BAFC), b"\x01")
            print(f"  audio ISR at its real rate: one frame every {a.isr_frame:,} instructions; "
                  f"vector 170 -> {pend170:#010x} (the alignment's pending callback), vector 191 -> {machine.long(0x400002FC):#010x}")
    stock = open(os.path.join(os.environ["DT2_SECTIONS"], "section_3_MAIN_OS.bin"), "rb").read()
    # v0.34: the snapshot was booted on a build of its own (ui800M-v014: v0.14's), whose
    # edits are still in its memory. A site that build hooked and this one leaves stock
    # (v0.14's frame-builder hook at 0x400276a2, to code that is no longer there) stayed
    # hooked, so the audio ISR jumped into dead code and faulted -- every `frame:` step
    # did, the fault absorbed. The section the snapshot was booted with sits beside it
    # (<snapshot>.section_3_MAIN_OS.bin): its edits go back to stock first
    snap_image = pathlib.Path(a.snapshot_image) if a.snapshot_image else pathlib.Path(a.snapshot + ".section_3_MAIN_OS.bin")
    if snap_image.exists():
        back = [(va, stock[va - 0x40000400:va - 0x40000400 + len(b)]) for va, b in differences(stock, snap_image.read_bytes())
                if va + len(b) <= 0x40000400 + len(stock)]
        machine.apply(back)
        print(f"  restored stock at {len(back)} site(s) the snapshot's own build ({snap_image.name}) had edited")
    elif a.isr_frame:
        raise SystemExit(f"--isr-frame needs the snapshot's own section beside it: {snap_image}")
    if not a.stock:
        image = (build / "section_3_MAIN_OS.bin").read_bytes()
        runs = differences(stock, image)
        n = machine.apply(runs)
        print(f"  installed {len(runs)} run(s), {n} bytes, from {build}")
        # A snapshot has booted already, so the platform loader never runs here: put
        # its run-time copies (the area's data window and each CODE chunk) where the
        # loader would have, or a build on the platform jumps into empty RAM.
        if len(image) > len(stock):
            sys.path.insert(0, str(HERE.parent / "src"))
            from dnfw.mods import platform       # noqa: PLC0415
            for va, blob in platform.runtime(image):
                machine.write(va, blob)
                print(f"  placed {len(blob)} bytes at {va:#010x} (the platform loader's copy)")
    else:
        print("  stock: nothing installed (the control)")

    from unicorn import UC_HOOK_CODE
    from unicorn import m68k_const as K

    uc = machine.uc
    calls: dict[str, dict] = {}
    writes, frames, shots, mems, calls_made = [], {}, {}, {}, []
    marks = {}                        # v0.85: mark: steps' values, by address
    untils = []                       # v0.85: until: steps, each {va, want, took, ok}
    built, counted = {"n": 0}, {"n": 0}

    def arg(off):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        return struct.unpack(">i", bytes(uc.mem_read(sp + off, 4)))[0]

    for va, (name, off) in WATCH.items():
        def hit(uc_, address, size, user, name=name, off=off):
            t = arg(off)
            ret = arg(0) & 0xFFFFFFFF
            row = calls.setdefault(name, {"n": 0, "types": {}, "type5_callers": []})
            row["n"] += 1
            row["types"][str(t)] = row["types"].get(str(t), 0) + 1
            if t == 5 and len(row["type5_callers"]) < 12 and f"{ret:#010x}" not in row["type5_callers"]:
                row["type5_callers"].append(f"{ret:#010x}")
        uc.hook_add(UC_HOOK_CODE, hit, begin=va, end=va)

    # every static read of a sound's machine type byte (`mvsb %aN@(222)`), with the
    # value it read: a site that reads 5 and was not rerouted is a candidate for
    # WaveTone-only behaviour that Waverider does not get
    type_reads: dict[str, dict] = {}
    for va, reg in TYPE_READS.items():
        def read(uc_, address, size, user, reg=reg):
            base = uc.reg_read(getattr(K, f"UC_M68K_REG_A{reg}"))
            v = struct.unpack(">b", bytes(uc.mem_read(base + 222, 1)))[0]
            row = type_reads.setdefault(f"{address:#010x}", {"n": 0, "values": {}})
            row["n"] += 1
            row["values"][str(v)] = row["values"].get(str(v), 0) + 1
        uc.hook_add(UC_HOOK_CODE, read, begin=va, end=va)

    getter5: dict[str, int] = {}

    def getter_rts(uc_, address, size, user):
        # the vtable getter 0x40036462 returns sound+0xDE: who asked, when it is 5
        if struct.unpack(">b", struct.pack(">B", uc.reg_read(K.UC_M68K_REG_D0) & 0xFF))[0] == 5:
            ret = f"{arg(0) & 0xFFFFFFFF:#010x}"
            getter5[ret] = getter5.get(ret, 0) + 1
    uc.hook_add(UC_HOOK_CODE, getter_rts, begin=GETTER_RTS, end=GETTER_RTS)

    labels: dict[str, dict] = {"calls": {}, "field_reads": {}}
    if a.label_log:
        from unicorn import UC_HOOK_MEM_READ

        def short_name(uc_, address, size, user):
            this, rid = arg(4) & 0xFFFFFFFF, arg(8)
            ret = arg(0) & 0xFFFFFFFF
            try:
                t = struct.unpack(">b", bytes(uc.mem_read(this + 0xDE, 1)))[0]
            except Exception:                   # noqa: BLE001 -- this may not be a sound
                t = None
            key = f"{ret:#010x} id {rid}"
            row = labels["calls"].setdefault(key, {"n": 0, "this": f"{this:#010x}", "this_DE": t})
            row["n"] += 1

        uc.hook_add(UC_HOOK_CODE, short_name, begin=GET_SHORT_NAME, end=GET_SHORT_NAME)

        def field_read(uc_, access, address, size, value, user):
            off = (address - PARAM_TABLE) % PARAM_BYTES
            if 0x30 <= off < 0x34:
                pc = uc.reg_read(K.UC_M68K_REG_PC)
                rid = (address - PARAM_TABLE) // PARAM_BYTES
                row = labels["field_reads"].setdefault(f"{pc:#010x}", {"n": 0, "ids": []})
                row["n"] += 1
                if rid not in row["ids"] and len(row["ids"]) < 24:
                    row["ids"].append(rid)

        uc.hook_add(UC_HOOK_MEM_READ, field_read, begin=PARAM_TABLE,
                    end=PARAM_TABLE + PARAM_RECORDS * PARAM_BYTES - 1)

    # every read and write of a range, by the PC that made it (and the code on the stack)
    access: dict[str, int] = {}
    for spec in a.access:
        from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
        va, n = (int(v, 0) for v in spec.split(":"))
        va = A(va)                              # v0.73: a 1.11 address, on this run's OS

        def touched(uc_, kind, address, size, value, user, va=va):
            pc = uc.reg_read(K.UC_M68K_REG_PC)
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            stack = struct.unpack(">24I", bytes(uc.mem_read(sp, 96)))
            chain = " ".join(f"{v:08x}" for v in stack if 0x40000400 <= v < A(0x40220000))[:44]
            what = "w" if kind == UC_MEM_WRITE else "r"
            key = f"{what} +{address - va:#x} pc {pc:#010x} <- {chain}"
            access[key] = access.get(key, 0) + 1

        uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, touched, begin=va, end=va + n - 1)

    counts: dict[str, int] = {}
    frames_at_reset = [0]
    for va in a.count:
        def count_hit(uc_, address, size, user, v11=int(va, 0)):   # (v0.67: not `counted`, guest_call's tally, which it hid)
            key = f"{v11:#010x}"                    # v0.73: keyed by the 1.11 address asked for
            counts[key] = counts.get(key, 0) + 1
        uc.hook_add(UC_HOOK_CODE, count_hit, begin=A(int(va, 0)), end=A(int(va, 0)))

    pixels: dict[str, int] = {}
    if a.pixel_callers:
        x0, y0, x1, y1 = (int(v) for v in a.pixel_callers.split(","))

        def pixel(uc_, address, size, user):
            x, y = arg(8), arg(12)
            if x0 <= x <= x1 and y0 <= y <= y1:
                sp = uc.reg_read(K.UC_M68K_REG_A7)
                stack = struct.unpack(">64I", bytes(uc.mem_read(sp, 256)))
                chain = " ".join(f"{v:08x}" for v in stack if 0x40000400 <= v < 0x40310000 or 0x4670C000 <= v < 0x4670D000)
                key = chain.split(" ")[:6]
                pixels[" ".join(key)] = pixels.get(" ".join(key), 0) + 1
        uc.hook_add(UC_HOOK_CODE, pixel, begin=SET_PIXEL, end=SET_PIXEL)

    panel_writers: dict[str, int] = {}
    if a.panel_writers:
        px0, py0, px1, py1 = (int(v) for v in a.panel_writers.split(","))

        def panel_write(pc, address, value, size):
            for base in (A(0x44622BC8), A(0x44622FC8)):
                off = address - base
                if 0 <= off < 1024:
                    y, bx = off // 16, off % 16
                    if py0 <= y <= py1 and px0 // 8 <= bx <= px1 // 8:
                        sp = uc.reg_read(K.UC_M68K_REG_A7)
                        stack = struct.unpack(">64I", bytes(uc.mem_read(sp, 256)))
                        chain = [f"{pc:08x}"] + [f"{v:08x}" for v in stack if 0x40000400 <= v < 0x40310000][:7]
                        panel_writers[" ".join(chain)] = panel_writers.get(" ".join(chain), 0) + 1
        machine.watch_writes(A(0x44622BC8), A(0x44622FC8) + 1024, panel_write)

    # who calls VA: the code addresses on the stack at its entry, deepest first
    stacks: dict[str, int] = {}
    for va in a.stack_at:
        def stacked(uc_, address, size, user):
            sp = uc.reg_read(K.UC_M68K_REG_A7)
            words = struct.unpack(">256I", bytes(uc.mem_read(sp, 1024)))
            chain = " ".join(f"{v:08x}" for v in words if 0x40000400 <= v < 0x40310000)
            key = f"{address:#010x}: " + " ".join(chain.split(" ")[:12])
            stacks[key] = stacks.get(key, 0) + 1
        uc.hook_add(UC_HOOK_CODE, stacked, begin=A(int(va, 0)), end=A(int(va, 0)))

    # v0.22: every UI-queue item the main loop pops (type, code, flags, time), after the
    # pop at 0x4002f17e: how keys and encoders arrive (the recorder's input filter)
    items: list = []
    if a.item_log:
        def popped(uc_, address, size, user):
            item = uc.reg_read(K.UC_M68K_REG_D0)
            try:
                items.append(bytes(uc.mem_read(item, 16)).hex())
            except Exception:                   # noqa: BLE001
                items.append(f"unreadable {item:#x}")
        uc.hook_add(UC_HOOK_CODE, popped, begin=0x4002F184, end=0x4002F184)

    regs_at: dict[str, list] = {}
    for va in a.regs_at:
        def at(uc_, address, size, user, v11=int(va, 0)):
            rows = regs_at.setdefault(f"{v11:#010x}", [])          # v0.73: keyed by the 1.11 address
            if len(rows) < 6 or a.regs_last:
                rows.append({f"{r}{i}": f"{uc.reg_read(getattr(K, f'UC_M68K_REG_{r}{i}')):#010x}"
                             for r in "DA" for i in range(8)})
                del rows[:-max(6, a.regs_last)]
        uc.hook_add(UC_HOOK_CODE, at, begin=A(int(va, 0)), end=A(int(va, 0)))

    # the long arguments of the last entry to each --args-at VA, for `call:` to reuse
    # (`argN@VA`): MACHINE SEL's model object, say, which no fixed address holds
    entry_args: dict[int, tuple] = {}
    args_log: dict[str, list] = {f"{A(int(va, 0)):#x}": [] for va in a.args_at}
    for va in a.args_at:
        def took(uc_, address, size, user):
            entry_args[address] = tuple(arg(4 * n) & 0xFFFFFFFF for n in range(1, 6))
            args_log.setdefault(f"{address:#x}", []).append(entry_args[address])     # v1.21: every entry, in order
        uc.hook_add(UC_HOOK_CODE, took, begin=A(int(va, 0)), end=A(int(va, 0)))

    track_getter5: dict[str, int] = {}

    def track_getter_exit(uc_, address, size, user):
        # getMachineType(track) 0x4004b7f2's exit: d0 the type, a2 saved at sp@0,
        # the caller's return address at sp@4
        if struct.unpack(">b", struct.pack(">B", uc.reg_read(K.UC_M68K_REG_D0) & 0xFF))[0] == 5:
            ret = f"{arg(4) & 0xFFFFFFFF:#010x}"
            track_getter5[ret] = track_getter5.get(ret, 0) + 1
    uc.hook_add(UC_HOOK_CODE, track_getter_exit, begin=TRACK_GETTER_EXIT, end=TRACK_GETTER_EXIT)

    def setter(uc_, address, size, user):
        a0 = uc.reg_read(K.UC_M68K_REG_A0)
        writes.append({"sound": f"{a0:#010x}", "type": uc.reg_read(K.UC_M68K_REG_D2) & 0xFF})
    uc.hook_add(UC_HOOK_CODE, setter, begin=SETTER_WRITE, end=SETTER_WRITE)

    # every write to any track's machine type byte `sound+0xDE` in the live kit,
    # whoever makes it: the setter, a bulk copy, a message handler. The step it
    # happened in and the code addresses on the stack say who asked.
    type_writes = []
    step_now = {"name": "warmup"}
    type_lo = machine.long(KIT_POINTER) + 52 + 0xDE
    type_hi = type_lo + SOUND_STRIDE * 15

    def type_write(pc, address, value, size):
        for t in range(16):
            at = type_lo + SOUND_STRIDE * t
            if address <= at < address + size and len(type_writes) < 256:
                v = (value >> (8 * (address + size - 1 - at))) & 0xFF
                sp = uc.reg_read(K.UC_M68K_REG_A7)
                stack = struct.unpack(">24I", bytes(uc.mem_read(sp, 96)))
                type_writes.append({"step": step_now["name"], "pc": f"{pc:#010x}", "track": t,
                                    "value": v - 256 if v > 127 else v, "size": size,
                                    "stack": [f"{x:#010x}" for x in stack
                                              if 0x40000400 <= x < 0x40310000][:8]})
    if a.watch_types:
        machine.watch_writes(type_lo - 3, type_hi, type_write)

    mirror_writes = []

    def mirror(pc, address, value, size):
        if (address - MIRROR_TYPE) % MIRROR_STRIDE == 0 and len(mirror_writes) < 64:
            mirror_writes.append({"pc": f"{pc:#010x}", "track": (address - MIRROR_TYPE) // MIRROR_STRIDE,
                                  "value": value, "size": size})
    machine.watch_writes(MIRROR_TYPE, MIRROR_TYPE + MIRROR_STRIDE * 15, mirror)

    def builder_done(uc_, address, size, user):
        built["n"] += 1
    uc.hook_add(UC_HOOK_CODE, builder_done, begin=FRAME_BUILT, end=FRAME_BUILT)

    def count(uc_, address, size, user):
        counted["n"] += 1

    returned = {"d0": 0}

    def guest_call(fn, *args, limit=5_000_000, want_count=False):
        """Call FN in the paused machine and put every register back, as digikit's
        machinepatch.call_dispatch does. SR is never read: the patched Unicorn
        clobbers the condition codes on that read. -> instructions run when WANT_COUNT, else 0.

        The count is a Python callback on every instruction, and while any code hook covers
        every address, Unicorn walks all its code hooks (the ~300 ISA patches') at every
        instruction: three quarters of link16's time (profiled 2026-11-11). Only the callers
        that report the count ask for it."""
        regs = [getattr(K, f"UC_M68K_REG_{r}{i}") for r in "DA" for i in range(8)]
        saved = [uc.reg_read(r) for r in regs]
        saved_pc = uc.reg_read(K.UC_M68K_REG_PC)
        sp = STACK_TOP - 0x100
        if fn == ISR and os.environ.get("DNFW_ISR_NOFRAME") != "1":
            # audit pass 46 (F102, trial AZ): the exception frame the CPU pushes. Without one its rte popped the sentinel as
            # the format and an old argument as the PC: one illegal instruction a period, in stock's default handler
            # (DNFW_ISR_NOFRAME=1 is that entry again: emu_exctrap_control.py's control)
            machine.write(sp, struct.pack(">HHI", 0x4000 | (ISR_VECTOR << 2), 0x2000, SENTINEL))
        else:
            machine.write(sp, struct.pack(">I", SENTINEL) + b"".join(struct.pack(">I", x) for x in args))
        machine.write(SENTINEL, bytes.fromhex("4e714e71"))
        uc.reg_write(K.UC_M68K_REG_A7, sp)
        counted["n"] = 0
        h = uc.hook_add(UC_HOOK_CODE, count) if want_count else None
        # `panel.settle` runs digikit's fast stepper, whose permanent block hook
        # stops the machine once its step budget is spent (longrun._FastStepper).
        # Left at zero, it stops a call at its first block with nothing run --
        # which is how three earlier calls here "returned" having done nothing.
        stepper = getattr(machine.m, "_fast_stepper_obj", None)
        # The runaway guard: Unicorn's emu_start(count=) is a hidden code hook on every
        # address, so with the ISA patches' ~300 code hooks every instruction walks them all
        # (89% of link16, profiled 2026-11-11). Uncounted calls use the fast stepper's block
        # budget instead: LIMIT blocks, each at least one instruction, so a call stops no
        # sooner than before, and running out is an error here (count= truncated silently).
        budget = stepper is not None and not want_count
        if stepper is not None:
            stepper.left = limit if budget else 1 << 40
        try:
            if budget:
                uc.emu_start(fn, SENTINEL)
            else:
                uc.emu_start(fn, SENTINEL, count=limit)
        finally:
            spent = budget and stepper.left <= 0
            if stepper is not None:
                stepper.left = 0
            if h is not None:
                uc.hook_del(h)
            returned["d0"] = uc.reg_read(K.UC_M68K_REG_D0)
            for r, v in zip(regs, saved):
                uc.reg_write(r, v)
            uc.reg_write(K.UC_M68K_REG_PC, saved_pc)
        if spent:
            raise RuntimeError(f"guest call {fn:#010x} ran past {limit:,} blocks without returning")
        return counted["n"]

    guest_call.returned = returned
    for spec in a.set_d0_at:
        va, val = (int(x, 0) for x in spec.split(":"))
        va = A(va)                              # v0.73: a 1.11 address, on this run's OS

        def set_d0(uc_, address, size, user, val=val):
            uc_.reg_write(K.UC_M68K_REG_D0, val & 0xFFFFFFFF)
        uc.hook_add(UC_HOOK_CODE, set_d0, begin=va, end=va)
    panel = Panel(machine, png_dir=str(png_dir))
    # v0.33: what a freeze leaves (the owner's and testers' reports): the firmware's own fault
    # reporter (V%02x M%x P%08x: an exception), memory the CPU touched outside every mapped
    # region, and `alive` checkpoints (frames composed so far, the CPU's PC: a run whose
    # frames stop while keys are pressed is hung)
    reported = []

    def fault_reporter(uc_, address, size, user):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        # v0.34: the handler's argument is the exception frame (the default handler 0x40001252
        # saves SP at 0x4058d164 and passes it): its format/vector word and the faulting PC
        frame = struct.unpack(">I", bytes(uc.mem_read(sp + 4, 4)))[0]
        fv = struct.unpack(">H", bytes(uc.mem_read(frame, 2)))[0]
        reported.append({"at": len(alive), "step": step_now["name"], "ret": f"{struct.unpack('>I', bytes(uc.mem_read(sp, 4)))[0]:#010x}",
                         "vector": (fv >> 2) & 0xFF, "fault_pc": f"{struct.unpack('>I', bytes(uc.mem_read(frame + 4, 4)))[0]:#010x}",
                         "a2": f"{uc.reg_read(K.UC_M68K_REG_A2):#010x}",
                         "stack": bytes(uc.mem_read(sp, 96)).hex()})
    alive = []
    uc.hook_add(UC_HOOK_CODE, fault_reporter, begin=A(0x4011EA6A), end=A(0x4011EA6A))
    # v0.38: a free() of an address on the running stack (blskk's crash: stock grew a vector
    # slc_keynotes had put on its stack, and freed the stack buffer to the heap; the heap is
    # then corrupt and the unit crashes later, anywhere). Every heap free goes through
    # 0x40120270 (operator delete 0x4001a0d2 jumps there); its pointer at sp + 4
    stack_frees = []

    def at_free(uc_, address, size, user):
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        ptr = struct.unpack(">I", bytes(uc.mem_read(sp + 4, 4)))[0]
        if ptr and 0 <= ptr - sp < 0x4000:
            stack_frees.append({"step": step_now["name"], "ptr": f"{ptr:#010x}", "sp": f"{sp:#010x}",
                                "ret": f"{struct.unpack('>I', bytes(uc.mem_read(sp, 4)))[0]:#010x}"})
    uc.hook_add(UC_HOOK_CODE, at_free, begin=HEAP_FREE, end=HEAP_FREE)
    # v0.34: with the interrupt firing on its own, its deliveries and its cost. The cost is
    # the instructions from the ISR's entry to its rte, measured for every delivery with a
    # per-instruction hook while inside it (the hook is added at the entry and removed at the
    # rte, so the UI's own run stays uncounted and fast); the worst, the mean, and how many
    # ran past F (an overrun: on the unit the next frame's interrupt is late and the UI starves)
    isr = {"delivered": 0, "cost": [], "overruns": 0, "frames0": machine.long(A(0x4058E8D4)), "in": [0], "h": [None]}
    ssi = machine.ev.get("ssi0_dma")
    if ssi is not None:
        def isr_tick(uc_, address, size, user):
            isr["in"][0] += 1

        def isr_enter(uc_, address, size, user):
            if isr["h"][0] is None:
                isr["in"][0] = 0
                isr["h"][0] = uc.hook_add(UC_HOOK_CODE, isr_tick)

        def isr_leave(uc_, address, size, user):
            if isr["h"][0] is not None:
                uc.hook_del(isr["h"][0])
                isr["h"][0] = None
                isr["delivered"] += 1
                isr["cost"].append(isr["in"][0])
                if isr["in"][0] > a.isr_frame:
                    isr["overruns"] += 1
        uc.hook_add(UC_HOOK_CODE, isr_enter, begin=ISR, end=ISR)
        uc.hook_add(UC_HOOK_CODE, isr_leave, begin=ISR_RTE, end=ISR_RTE)
    panel.settle(a.warmup)
    # v0.45: --steps @FILE reads them from a file (a long setup: the 128 kits' pokes would pass
    # the kernel's 128 KB limit on one argument)
    steps_text = pathlib.Path(a.steps[1:]).read_text() if a.steps.startswith("@") else a.steps
    onpc_hooks = []
    for step in [s.strip() for s in steps_text.split(",") if s.strip()]:
        step_now["name"] = step
        if step == "func-src":
            panel.hold(FUNC, 3_000_000)
            panel.tap(SRC, after=3_000_000)
            panel.let_go(FUNC)
        elif step in KEYS:
            panel.tap(KEYS[step])
        elif step.startswith("png:"):
            shots[step[4:]] = panel.screen(step[4:])
        elif step.startswith("alive:"):          # v0.33: a liveness checkpoint
            alive.append({"name": step[6:], "frames": panel.frames(), "pc": f"{uc.reg_read(K.UC_M68K_REG_PC):#010x}"})
        elif step.startswith("wait:"):
            panel.settle(int(float(step[5:]) * 1_000_000))
        elif step.startswith("turn:"):
            _, enc, delta = step.split(":")
            panel.push_and_turn(int(enc), int(delta))
        elif step.startswith("spin:"):
            _, enc, delta = step.split(":")
            machine.pc = panel.panelin.encoder(machine.m, panel.profile, int(enc), int(delta))
            panel.settle(10_000_000)
        elif step.startswith("press:") or step.startswith("release:"):
            kind, code = step.split(":")
            key = ((int(code) - 1) // 8, (int(code) - 1) % 8)
            (panel.hold if kind == "press" else panel.let_go)(key, 2_000_000)
        elif step.startswith("tap:"):
            code = int(step[4:])
            panel.tap(((code - 1) // 8, (code - 1) % 8))
        elif step.startswith("blocks:"):
            # every instruction address executed while the machine runs MILLIONS
            # (after an optional encoder turn, so the page redraws): two of these,
            # taken with the track on WaveTone and on Waverider, diff to the code
            # that treats the two differently (emu_lfo4_modal.py's method). A code
            # hook, not a block hook: the fast stepper chains translated blocks.
            parts = step.split(":")
            name, millions = parts[1], parts[2]
            seen = set()

            def blk(uc_, address, size, user):
                seen.add(address)
            h = uc.hook_add(UC_HOOK_CODE, blk)
            if len(parts) == 5 and parts[3] == "tap":     # blocks:NAME:M:tap:CODE -- a key, e.g. the page key
                code = int(parts[4])
                panel.tap(((code - 1) // 8, (code - 1) % 8))
            elif len(parts) == 5:
                machine.pc = panel.panelin.encoder(machine.m, panel.profile, int(parts[3]), int(parts[4]))
            panel.settle(int(float(millions) * 1_000_000))
            uc.hook_del(h)
            png_dir.mkdir(parents=True, exist_ok=True)
            (png_dir / f"{name}.blocks.txt").write_text("\n".join(f"{x:08x}" for x in sorted(seen)))
            print(f"  blocks {name}: {len(seen)} distinct")
        elif step.startswith("call:"):
            # call:VA[:ARG...] -- a routine that does not run here, entered directly.
            # ARG: a number, `kit` (the live kit), `soundT` (track T's sound), or
            # `long@VA` (the long stored at VA).
            parts = step.split(":")
            args = []
            for x in parts[2:]:
                if x == "kit":
                    args.append(machine.long(KIT_POINTER))
                elif x.startswith("sound"):
                    args.append(machine.long(KIT_POINTER) + 52 + SOUND_STRIDE * int(x[5:]))
                elif x.startswith("long@"):
                    args.append(machine.long(A(int(x[5:], 0))))
                elif x.startswith("arg") and "@" in x:
                    # argN@VA, or argN@VA-OFF: an object that argument points into
                    n, va = x[3:].split("@")
                    va, _, off = va.partition("-")
                    args.append((entry_args[A(int(va, 0))][int(n) - 1] - int(off or "0", 0)) & 0xFFFFFFFF)
                else:
                    args.append(int(x, 0) & 0xFFFFFFFF)
            ran = guest_call(A(int(parts[1], 0)), *args, want_count=True)
            d0 = returned["d0"]
            calls_made.append({"fn": parts[1], "args": [f"{v:#x}" for v in args], "ran": ran,
                               "d0": d0 - (1 << 32) if d0 & 0x80000000 else d0})
            print(f"  call {parts[1]}({', '.join(f'{v:#x}' for v in args)}): {ran:,} instructions, "
                  f"d0 = {calls_made[-1]['d0']}")
        elif step == "reset-trace":
            # forget what the pixel and panel traces saw so far: trace one screen state only
            pixels.clear()
            panel_writers.clear()
            access.clear()
            counts.clear()
            frames_at_reset[0] = panel.frames()
        elif step == "types":
            # every track's machine type byte, as the sound holds it
            kit = machine.long(KIT_POINTER)
            got = [struct.unpack(">b", machine.read(kit + 52 + SOUND_STRIDE * t + 0xDE, 1))[0]
                   for t in range(16)]
            mems[f"types@{len(mems)}"] = got
            print(f"  types {got}")
        elif step.startswith("sysex:"):
            # v0.14, the sample link: each message in FILE (hex, one a line) through the
            # stock SysEx router (msg, len, source 2 = USB), as the MIDI input task would;
            # what reaches the stock sender is kept (FILE.replies.json)
            path = pathlib.Path(step[6:])
            msgs = [bytes.fromhex(x) for x in path.read_text().split()]
            buf = SENTINEL + 0x1000
            sent = []

            def at_sender(uc_, address, size, user):
                sp = uc.reg_read(K.UC_M68K_REG_A7)
                b, n, _ab, port = struct.unpack(">4I", bytes(uc.mem_read(sp + 4, 16)))
                sent.append((bytes(uc.mem_read(b, n)).hex() if 0 < n < 4096 else "", port))
            hs = uc.hook_add(UC_HOOK_CODE, at_sender, begin=SYSEX_SENDER, end=SYSEX_SENDER)
            total = 0
            for msg in msgs:
                machine.write(buf, msg)
                total += guest_call(SYSEX_ROUTER, buf, len(msg), 2, want_count=True)
            uc.hook_del(hs)
            (path.parent / (path.name + ".replies.json")).write_text(json.dumps(sent))
            print(f"  sysex: {len(msgs)} message(s), {len(sent)} repl(ies), {total:,} instructions")
        elif step.startswith("seq:"):
            # v0.38: seq:N, N sequencer ticks (PLAY pressed first: the trigs, the arp and its
            # notes run). The sequencer's timer ISR (0x400d987a, vector 121) never fires here
            # (the timers are deferred), so it is entered as the interrupt would (an exception
            # frame; its rte returns to the sentinel), four entries a tick (emu_jump.py's
            # measure), the UI running between ticks
            regs = [getattr(K, f"UC_M68K_REG_{r}{i}") for r in "DA" for i in range(8)]
            for k in range(int(step[4:]) * SEQ_CALLS_A_TICK):
                saved = [uc.reg_read(r) for r in regs]
                saved_pc = uc.reg_read(K.UC_M68K_REG_PC)
                sp = STACK_TOP - 0x100
                machine.write(sp, struct.pack(">HHI", 0x4000 | (SEQ_VECTOR << 2), 0x2000, SENTINEL))
                machine.write(SENTINEL, bytes.fromhex("4e714e71"))
                uc.reg_write(K.UC_M68K_REG_A7, sp)
                try:
                    bounded.run(uc, machine.m, SEQ_ISR, SENTINEL, 3_000_000)
                finally:
                    for r, v in zip(regs, saved):
                        uc.reg_write(r, v)
                    uc.reg_write(K.UC_M68K_REG_PC, saved_pc)
                if k % 4 == 3:
                    panel.settle(300_000)
        elif step.startswith("isr:"):
            # the ISR N times; the frame's words 2650..2681 (the sample link's packet,
            # big-endian 16-bit) after each, to png_dir/NAME.link.json
            _, n, name = step.split(":")
            got = []
            for _k in range(int(n)):
                guest_call(ISR)
                fr = machine.read(FRAME + 2650, 32)
                got.append([struct.unpack_from(">H", fr, 2 * k)[0] for k in range(16)])
            png_dir.mkdir(parents=True, exist_ok=True)
            (png_dir / f"{name}.link.json").write_text(json.dumps(got))
            print(f"  isr x{n}: {sum(1 for g in got if g[0] == 0x5A31)} packet(s)")
        elif step.startswith("link16:"):
            # v0.16, the sample link end to end on the ColdFire (csrc/sampler/link.c), with
            # the +Drive and the DSP played by Python: link16:SYMS.json:SCENARIO, SCENARIO
            # fast (one TDM packet dropped once), dead (every TDM packet dropped: the loader
            # stops; v0.20, the frame's words are never used), save (a recording read back over
            # TDM and written). Every period: the frame's routing words stay stock's
            _, syms_path, scenario = step.split(":")
            syms = json.loads(pathlib.Path(syms_path).read_text())
            sys.path.insert(0, str(HERE.parent / "src"))
            from dnfw.sampler import live as SL, machines as SM      # noqa: PLC0415
            from dnfw.waverider import dsp as WD                       # noqa: PLC0415
            result = link16(machine, uc, K, guest_call, syms, scenario, SL, SM, WD)
            png_dir.mkdir(parents=True, exist_ok=True)
            (png_dir / f"link16_{scenario}.json").write_text(json.dumps(result, indent=1))
            print(f"  link16 {scenario}: {json.dumps({k: v for k, v in result.items() if k != 'log'})}")
        elif step.startswith("addl:"):
            # v0.40: addl:VA:N, N added to the u32 at VA (the frame counter 0x4058e8d4 moved
            # on as the audio interrupt would, without running it)
            _, va, n = step.split(":")
            machine.write(A(int(va, 0)), struct.pack(">I", (machine.long(A(int(va, 0))) + int(n, 0)) & 0xFFFFFFFF))
            print(f"  addl {va} += {n}")
        elif step.startswith("poke:"):
            _, va, data = step.split(":")
            machine.write(A(int(va, 0)), bytes.fromhex(data))
            print(f"  poke {va} = {data}")
        elif step.startswith("copy:"):           # v1.22: copy:DST:SRC, a long word as it stands now (a frame count)
            _, dst, src = step.split(":")
            machine.write(int(dst, 0), machine.read(int(src, 0), 4))
        elif step.startswith("argcount:"):       # how often an --args-at VA has been entered so far
            va = f"{A(int(step[9:], 0)):#x}"
            mems[f"{step}@{len(mems)}"] = f"{len(args_log[va]):08x}"
        elif step.startswith("sndpoke:") or step.startswith("sndmem:"):
            # sndpoke:T:OFF:HEX, sndmem:T:OFF:N -- track T's sound, OFF bytes in
            kind, trk, o, x = step.split(":")
            at = machine.long(KIT_POINTER) + 52 + SOUND_STRIDE * int(trk) + int(o, 0)
            if kind == "sndpoke":
                machine.write(at, bytes.fromhex(x))
            else:
                mems[f"{step}@{len(mems)}"] = machine.read(at, int(x, 0)).hex()
        elif step.startswith("onpc:"):
            # v0.45: onpc:PC:VA:HEX: the next time PC runs, write HEX at VA, once (as code there
            # would have: the stock modulation apply's offset on SAMP, written where it adds it)
            _, pc_s, va, data = step.split(":")
            pc_v, va_v, by = A(int(pc_s, 0)), A(int(va, 0)), bytes.fromhex(data)
            once = {}

            def onpc_hit(uc_, ad, sz, us, va_v=va_v, by=by, once=once):
                if not once:
                    once["h"] = 1
                    machine.write(va_v, by)
            once_h = uc.hook_add(UC_HOOK_CODE, onpc_hit, begin=pc_v, end=pc_v)
            onpc_hooks.append(once_h)
            print(f"  onpc {pc_s}: {va} = {data}")
        elif step.startswith("walk:"):
            # v0.41: walk:SCREENPTR_VA: the screen's view list (rec.c smp_question_up's walk:
            # the first node at screen + 28, +0 the next, +8 the view, the sentinel at screen +
            # 20; a view's first long its class), each view's class, in order, into memory[]
            _, va = step.split(":")
            scr = machine.long(A(int(va, 0)))
            node, classes = machine.long(scr + 28), []
            while node and node != scr + 20 and len(classes) < 32:
                view = machine.long(node + 8)
                classes.append(f"{machine.long(view):08x}" if view else "0")
                node = machine.long(node)
            key = "walk" if "walk" not in mems else f"walk@{len(mems)}"
            mems[key] = ",".join(classes)
        elif step.startswith("until:"):
            # v0.85 (QA, 2026-12-04): run until the UI has taken a key, not for a count. This
            # harness's clock is digikit's fast stepper (block entries x 3.87), so a fixed wait
            # moves with the build's layout; this waits for what the key does, in 250 K steps,
            # up to MAXM million, and records how long it took (a key never taken fails loudly)
            _, va, n, want, maxm = step.split(":")
            n_, want_, limit = int(n, 0), bytes.fromhex(want), int(float(maxm) * 1_000_000)
            took, ok = 0, machine.read(A(int(va, 0)), n_) == want_
            while not ok and took < limit:
                took += panel.settle(250_000) or 250_000
                ok = machine.read(A(int(va, 0)), n_) == want_
            # QA (2026-12-04): and it stays there for 2 M more (a key taken twice moves it on)
            held = ok and (panel.settle(2_000_000) is not None) and machine.read(A(int(va, 0)), n_) == want_
            untils.append({"va": va, "want": want, "took": took, "ok": ok and held, "held": held})
        elif step.startswith("mark:"):
            # v0.85: the value at VA before a key, for change: (a key's own step already runs the
            # emulator, so a value read after it may already be the key's result)
            _, va, n = step.split(":")
            marks[va] = machine.read(A(int(va, 0)), int(n, 0))
        elif step.startswith("change:"):
            # v0.85: run until the value at VA is not what its mark: step read before the key (a key whose
            # result is not known in advance: an arrow at the list's edge), up to MAXM million; then
            # it must stay at its new value for 2 M more
            _, va, n, maxm = step.split(":")
            n_, limit = int(n, 0), int(float(maxm) * 1_000_000)
            was = marks.pop(va, None)
            if was is None:
                untils.append({"va": va, "want": "!mark", "took": 0, "ok": False, "held": False})
                continue
            took, now = 0, was
            while now == was and took < limit:
                took += panel.settle(250_000) or 250_000
                now = machine.read(A(int(va, 0)), n_)
            ok = now != was
            held = ok and (panel.settle(2_000_000) is not None) and machine.read(A(int(va, 0)), n_) == now
            untils.append({"va": va, "want": "!" + was.hex(), "got": now.hex(), "took": took,
                           "ok": ok and held, "held": held})
        elif step.startswith("ramdump:"):
            # v0.96: every mapped region, writable or not, to png_dir/NAME.ram: per region a
            # header (">II": base, length) then its bytes (scripts/emu_recclear.py diffs two runs)
            png_dir.mkdir(parents=True, exist_ok=True)
            with open(png_dir / f"{step[8:]}.ram", "wb") as fh:
                for lo, hi, _perms in sorted(uc.mem_regions()):
                    fh.write(struct.pack(">II", lo, hi - lo + 1))
                    fh.write(bytes(uc.mem_read(lo, hi - lo + 1)))
        elif step.startswith("mem:"):
            _, va, n = step.split(":")
            # a second read of the same address keeps the first: key it by its order
            key = va if va not in mems else f"{va}@{len(mems)}"
            mems[key] = machine.read(A(int(va, 0)), int(n, 0)).hex()    # keyed by the 1.11 address
        elif step.startswith("sync:"):
            # One track, through the routine the ISR's note path calls when a
            # triggered track's sound has changed (0x40026bbc / 0x40026bfe).
            track = int(step[5:])
            sound = machine.long(KIT_POINTER) + 52 + SOUND_STRIDE * track
            ran = guest_call(TRACK_SYNC, sound, track, want_count=True)
            print(f"  track sync {TRACK_SYNC:#010x}({sound:#010x}, {track}): {ran:,} instructions")
        elif step == "sync":
            # The mirror the frame builder reads (`0x80003af0 + 153t`, a copy of
            # sound+0xDE onwards) is refreshed by `0x4002549c(sound, track)`: from
            # the ISR when a track's note triggers with a changed sound, and for
            # all sixteen tracks by `0x40025af4(kit)` when a kit loads. No note
            # plays in this emulator, so the kit-load sync is entered -- the
            # firmware's own copy, not a poke.
            kit = machine.long(KIT_POINTER)
            ran = guest_call(KIT_SYNC, kit, want_count=True)
            print(f"  kit sync {KIT_SYNC:#010x}({kit:#010x}): {ran:,} instructions")
        elif step.startswith("frame:"):
            name = step[6:]
            before = built["n"]
            ran = guest_call(ISR, want_count=True)
            frame = machine.read(FRAME, FRAME_BYTES)
            png_dir.mkdir(parents=True, exist_ok=True)
            out = png_dir / f"{name}.frame_be.bin"
            out.write_bytes(frame)
            # what the builder read, kept beside what it wrote: the modulated
            # per-track mirror (202 B a track) and each track's sound object
            (png_dir / f"{name}.mirror_be.bin").write_bytes(machine.read(MIRROR, 16 * MIRROR_BYTES))
            kit = machine.long(KIT_POINTER)
            (png_dir / f"{name}.sounds_be.bin").write_bytes(
                b"".join(machine.read(kit + 52 + SOUND_STRIDE * t, SOUND_STRIDE) for t in range(16)))
            words = [struct.unpack_from(">H", frame, FRAME_MACHINE + 2 * t)[0] for t in range(16)]
            frames[name] = {"file": str(out), "builder_ran": built["n"] - before,
                            "isr_instructions": ran, "machine_words": words}
            print(f"  frame {name}: the builder ran {built['n'] - before} time(s) in {ran:,} "
                  f"instructions; machine words {words}")
        else:
            raise SystemExit(f"unknown step {step!r}")
        print(f"  {step}")

    result = {"build": str(build), "snapshot": a.snapshot, "stock": a.stock, "screens": shots,
              "calls": calls, "type_reads": type_reads, "getter_type5_callers": getter5,
              "track_getter_type5_callers": track_getter5, "regs_at": regs_at, "stacks": stacks,
              "setter_writes": writes,
              "mirror_type_writes": mirror_writes, "type_writes": type_writes,
              "direct_calls": calls_made, "args_log": args_log,
              "frames": frames, "memory": mems, "untils": untils, "labels": labels, "pixel_callers": pixels, "access": access, "counts": counts,
              "screen_frames": panel.frames() - frames_at_reset[0],
              "panel_writers": panel_writers, "items": items,
              "alive": alive, "fault_reports": reported, "stack_frees": stack_frees[:10],
              "isr": None if ssi is None else {
                  "frame_instructions": a.isr_frame, "delivered": isr["delivered"],
                  "vector170": ssi.vector170, "vector191": ssi.vector191, "requests": ssi.requests,
                  "frames": machine.long(A(0x4058E8D4)) - isr["frames0"],
                  "cost_max": max(isr["cost"], default=0),
                  "cost_mean": round(sum(isr["cost"]) / len(isr["cost"])) if isr["cost"] else 0,
                  "overruns": isr["overruns"]},
              "faults": [{k: (f"{v:#x}" if isinstance(v, int) else sorted(f"{x:#x}" for x in v)[:8] if isinstance(v, set) else v)
                          for k, v in r.items()} for r in getattr(machine.m, "faults", [])[:20]]}
    print(json.dumps(result, indent=1))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(result, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
