"""The ColdFire's fractional multiply-accumulate, right in the emulator (2026-12-23).

Unicorn 2.1.4's helper for a fractional `mac` / `msac` (MACSR F/I = 1) shifts the 64-bit product by 24 where the 40-bit
accumulator with its 8 guard bits needs 23, and multiplies the operands unsigned: every fractional product came out at half
its size, and a negative one wrong altogether (0.5 * 0.5 gave 0.125; the manual, MCF54418RM chapter "EMAC", 0.25). Stock's
audio handler (0x40025e36) smooths every voice's parameters with four such products a word, so every frame a gate step read
carried halved parameters (a kit's 0x4000 went out as 0x2000, then 0x107b), our machines' TYPE among them. The unit is right;
only the emulator was not, and no step compared a frame's words with the kit's.

digikit is not ours to change, so the helper is replaced in this process's memory: `sar 23` of the signed product. Its
rounding mode (MACSR R/T), which the OS never sets, stops the process (ud2) rather than answer wrong. `install` proves the
result on the manual's own arithmetic and raises if one answer differs, or if the library is not the one read here."""
from __future__ import annotations

import ctypes
import mmap
import random

OLD = bytes.fromhex("f30f1efa89f689d2480faff24889f048c1e818f6873801000010")
NEW = bytes.fromhex("f30f1efa"              # endbr64
                    "4863f6" "4863d2"       # movslq esi, rsi; movslq edx, rdx
                    "480faff2"              # imul rdx, rsi
                    "4889f0" "48c1f817"     # mov rsi, rax; sar 23, rax
                    "f6873801000010"        # testb 0x10, MACSR
                    "7501" "c3" "0f0b")     # jne +1; ret; ud2
_done = False


def _lib():
    import unicorn.unicorn_py3.unicorn as U
    return U.uclib


def product(a: int, b: int) -> int:
    """the manual's: a signed 1.31 x 1.31 product, truncated, as `move.l ACC, Rn` reads it"""
    s = lambda x: x - (1 << 32) if x >> 31 else x            # noqa: E731
    return ((s(a) * s(b)) >> 23) >> 8 & 0xFFFFFFFF


def run(a: int, b: int, sub: bool = False) -> int:
    """MACSR = 0x20; ACC0 = 0; mac.l (or msac.l) d1, d7; movclr.l ACC0, d1 (the audio handler's own forms)"""
    from unicorn import UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, Uc
    from unicorn import m68k_const as K
    uc = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
    uc.ctl_set_cpu_model(K.UC_CPU_M68K_CFV4E)
    uc.mem_map(0x10000, 0x1000)
    code = bytes.fromhex("a93c00000020" "a13c00000000" "ae01" + ("0900" if sub else "0800") + "a1c1")
    uc.mem_write(0x10000, code)
    uc.reg_write(K.UC_M68K_REG_SR, 0x2700)
    uc.reg_write(K.UC_M68K_REG_D1, a)
    uc.reg_write(K.UC_M68K_REG_D7, b)
    uc.emu_start(0x10000, 0x10000 + len(code), count=4)
    return uc.reg_read(K.UC_M68K_REG_D1) & 0xFFFFFFFF


def check() -> list[str]:
    """each answer that is not the manual's"""
    rng = random.Random(23)
    pairs = [(0x40000000, 0x40000000), (0xC0000000, 0x40000000), (0x40000000, 0xC0000000), (0xC0000000, 0xC0000000),
             (0x7FFFFFFF, 0x40000000), (1, 0x7FFFFFFF), (0xFFFFFFFF, 1)]
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(40)]
    bad = [f"{a:#x} * {b:#x}: {run(a, b):#x}, not {product(a, b):#x}" for a, b in pairs if run(a, b) != product(a, b)]
    s = lambda x: x - (1 << 32) if x >> 31 else x            # noqa: E731
    bad += [f"-({a:#x} * {b:#x})" for a, b in pairs if run(a, b, True) != (-((s(a) * s(b)) >> 23) >> 8) & 0xFFFFFFFF]
    return bad


def install() -> None:
    global _done
    if _done:
        return
    f = ctypes.cast(_lib().helper_macmulf_m68k, ctypes.c_void_p).value
    now = ctypes.string_at(f, len(OLD))
    if now != OLD:
        raise RuntimeError(f"emacfix: this Unicorn's helper_macmulf is not the one read in 2.1.4: {now.hex()}")
    libc = ctypes.CDLL(None, use_errno=True)
    page = mmap.PAGESIZE
    lo = f & ~(page - 1)
    size = (f + len(NEW) - lo + page - 1) & ~(page - 1)
    if libc.mprotect(ctypes.c_void_p(lo), ctypes.c_size_t(size), 7):
        raise RuntimeError("emacfix: mprotect refused")
    ctypes.memmove(f, NEW, len(NEW))
    if libc.mprotect(ctypes.c_void_p(lo), ctypes.c_size_t(size), 5):
        raise RuntimeError("emacfix: mprotect (back) refused")
    bad = check()
    if bad:
        raise RuntimeError("emacfix: " + "; ".join(bad[:4]))
    _done = True


if __name__ == "__main__":
    import sys
    before = check()
    print(f"before: {len(before)} of 94 wrong, e.g. {before[:2]}")
    install()
    print("after: every answer the manual's")
    sys.exit(0 if before else 1)            # (nothing wrong before: the correction has nothing to do; look again)
