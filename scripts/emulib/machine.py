"""A restored snapshot: memory, calls, instruction counts.

Everything here is true of any build. What a build *installs* is its own
business; this is the machine it installs into.

The build flags must match the ones the snapshot was saved with or digikit's
manifest guard refuses -- which is the guard working, and worth leaving alone.
`FLAGS` are `ui1200M`'s.
"""

from __future__ import annotations

import struct
import sys
_OSV = __import__("os").environ.get("DN2_OS", "1.11")   # v0.73: the stock OS this run is for

DIGIKIT = "/mnt/d/01_Code/Z_Personal/digikit-up"
ROOT = "/mnt/d/01_Code/Z_Personal/dn2_firmware"
SYX = f"{ROOT}/00_Resources/00_Firmware/Digitone_II_OS{_OSV}_dist/Digitone_II_OS{_OSV}.syx"
SNAP = "/root/dn2-snapshots/Digitone_II_OS1.11/ui1200M.snap"

STACK, SCRATCH = 0x46A00000, 0x46A10000
FLAGS = dict(unblock=True, softfloat=True, bitmap=True, dsp=True,
             weakptr=True, slc=True, sdgate=True, esdhc=True)


class Machine:
    """A snapshot, restored and ready to be asked things."""

    def __init__(self, snapshot=SNAP, syx=SYX, digikit=DIGIKIT, defer_timers=True, **flags):
        if digikit not in sys.path:
            sys.path.insert(0, digikit)
            sys.path.insert(0, f"{digikit}/tools")
        from emu.longrun import build

        settings = dict(FLAGS)
        # DNFW_EMU_FLAGS='{"weakptr": false}': a snapshot made by digikit's own
        # `emu.checkpoint` on a clone whose weak-pointer site is Digitakt II's
        import json
        import os
        settings.update(json.loads(os.environ.get("DNFW_EMU_FLAGS", "{}")))
        settings.update(flags)
        if defer_timers:
            settings["deferred_components"] = ("timers",)
        built = build(snapshot, syx=syx, **settings)
        # build() -> (machine, events, state, pc, input queue, hook registrar).
        # `hook_at` is that registrar; `at` below is this class's own scratch
        # allocator, and the two must not share a name.
        self.m, self.ev, self.st, self.pc, self.inq, self.hook_at = built
        self.uc = self.m.uc
        self.ret = STACK + 0x800
        self.at = SCRATCH
        self.count = 0
        self.bitrev_count = 0
        self._bitrev_shim()
        from emulib.emacfix import install as emac_install   # 2026-12-23: fractional products (emulib/emacfix.py)
        emac_install()
        if os.environ.get("DNFW_LOWTRAP") == "1":   # v0.46: the wild-read trap (emulib/lowtrap.py)
            from emulib.lowtrap import install
            install(self.uc)
        if os.environ.get("DNFW_HEAPTRAP") == "1":  # 2026-12-05: the allocator guard (emulib/heaptrap.py)
            from emulib.heaptrap import install as heap_install
            heap_install(self.uc)
        if os.environ.get("DNFW_EXCTRAP") == "1":   # 2027-01-01: CPU exceptions (emulib/exctrap.py)
            from emulib.exctrap import install as exc_install
            exc_install(self.uc, self.m)

    def _bitrev_shim(self):
        """v0.34 (docs/timing-model.md): BITREV Dn (0x00C0..0x00C7, ColdFire ISA_C) is not
        decoded by the patched Unicorn: it raises vector 4. Stock's voice allocation uses
        `bitrev; ff1` to find the lowest set bit of its free-voice mask whenever a note
        triggers, so with the audio interrupt running on its own the first [TRIG] press
        faulted at 0x4002aa80 -- on stock firmware too. Caught at the firmware's default
        exception handler (0x40001252): a vector-4 frame whose PC holds a BITREV is
        emulated there and the frame popped, so the handler never runs and nothing else
        pays (947 per-address hooks on every 0x00Cn word halved the emulator's speed)."""
        import struct
        from unicorn import UC_HOOK_CODE
        from unicorn.m68k_const import UC_M68K_REG_A7, UC_M68K_REG_D0, UC_M68K_REG_PC, UC_M68K_REG_SR
        DEFAULT_HANDLER = 0x40001252

        def h(uc, addr, size, data):
            sp = uc.reg_read(UC_M68K_REG_A7)
            fv, sr, pc = struct.unpack(">HHI", bytes(uc.mem_read(sp, 8)))
            if (fv >> 2) & 0xFF != 4:
                return
            w = struct.unpack(">H", bytes(uc.mem_read(pc, 2)))[0]
            if not 0x00C0 <= w <= 0x00C7:
                return
            reg = UC_M68K_REG_D0 + (w & 7)
            v = uc.reg_read(reg) & 0xFFFFFFFF
            uc.reg_write(reg, int(f"{v:032b}"[::-1], 2))
            uc.reg_write(UC_M68K_REG_A7, sp + 8)
            uc.reg_write(UC_M68K_REG_SR, sr)
            uc.reg_write(UC_M68K_REG_PC, pc + 2)
            self.bitrev_count += 1
        self.uc.hook_add(UC_HOOK_CODE, h, begin=DEFAULT_HANDLER, end=DEFAULT_HANDLER)

    # --- memory -----------------------------------------------------------
    def write(self, va, data):
        """Write, mapping the pages first if they are not there yet."""
        from unicorn import UC_PROT_ALL, UcError

        try:
            self.uc.mem_write(va, data)
        except UcError:
            for page in range(va & ~0xFFFFF, va + len(data) + 0x100000, 0x100000):
                try:
                    self.uc.mem_map(page, 0x100000, UC_PROT_ALL)
                except UcError:
                    pass
            self.uc.mem_write(va, data)

    def read(self, va, n):
        return bytes(self.uc.mem_read(va, n))

    def word(self, va):
        return struct.unpack(">H", self.read(va, 2))[0]

    def long(self, va):
        return struct.unpack(">I", self.read(va, 4))[0]

    def alloc(self, n):
        va = (self.at + 15) & ~15
        self.at = va + n
        self.write(va, bytes(n))
        return va

    def flush(self):
        """Drop translated blocks.

        Unicorn caches them, and a write through the API is not the
        self-modifying code it watches for: a routine run *before* a patch was
        installed keeps running its old translation, hook and all. It fails
        silently and plausibly (`docs/emulator.md`).
        """
        try:
            self.uc.ctl_flush_tb()
        except AttributeError:
            self.uc.ctl_remove_cache(0x40000000, 0x40400000)

    # --- installing a build ------------------------------------------------
    def apply(self, runs):
        """Write every changed run of a build, then flush."""
        for va, blob in runs:
            self.write(va, blob)
        self.flush()
        return sum(len(b) for _, b in runs)

    def patch_sites(self, rows):
        """Write each recorded site, refusing one that is not stock here."""
        for what, va, patched, stock in rows:
            if self.read(va, len(stock)) != stock:
                raise SystemExit(f"{what} at 0x{va:08x} is not stock in this snapshot")
            self.write(va, patched)
        self.flush()

    def load_code_chunk(self, chunk):
        """Do the startup loader's job: copy, zero the BSS, call the init.

        A snapshot has already run past the loader, so a harness that wants the
        `CODE` chunk running has to do this itself.
        """
        load, length, bss, init, blob = chunk
        self.write(load, blob)
        self.write(load + length, bytes(bss))
        if init:
            self.call(init)
        return load

    # --- calling ----------------------------------------------------------
    def call(self, fn, *args, limit=20_000_000):
        """Enter `fn` with `args` as a `jsr` would, and stop at the return."""
        from unicorn.m68k_const import UC_M68K_REG_A6, UC_M68K_REG_A7, UC_M68K_REG_D0, UC_M68K_REG_PC

        frame = struct.pack(">I", self.ret) + b"".join(
            struct.pack(">I", a & 0xFFFFFFFF) for a in args)
        self.write(STACK, frame)
        self.uc.reg_write(UC_M68K_REG_A7, STACK)
        self.uc.reg_write(UC_M68K_REG_A6, 0)
        self.uc.emu_start(fn, self.ret, count=limit)
        pc = self.uc.reg_read(UC_M68K_REG_PC)
        if pc != self.ret:                      # audit pass 47 (F103): count= spent, HALT or STOP is no return
            raise RuntimeError(f"the call at {fn:#010x} stopped at {pc:#010x} before its return")
        return self.uc.reg_read(UC_M68K_REG_D0)

    def cost(self, fn, *args):
        """-> (result, instructions). The counter is a Python callback per
        instruction, so it is installed for this one call and removed."""
        from unicorn import UC_HOOK_CODE

        self.count = 0
        handle = self.uc.hook_add(UC_HOOK_CODE, self._tick)
        try:
            result = self.call(fn, *args)
        finally:
            self.uc.hook_del(handle)
        return result, self.count

    def _tick(self, uc, address, size, user):
        self.count += 1

    # --- watching -----------------------------------------------------------
    def watch_writes(self, low, high, note):
        """Call `note(pc, address, value, size)` for writes in [low, high]."""
        from unicorn import UC_HOOK_MEM_WRITE
        from unicorn.m68k_const import UC_M68K_REG_PC

        def wrote(uc, access, address, size, value, user):
            note(uc.reg_read(UC_M68K_REG_PC), address, value, size)

        return self.uc.hook_add(UC_HOOK_MEM_WRITE, wrote, begin=low, end=high)
