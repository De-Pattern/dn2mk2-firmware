"""HEAPTRAP's negative control (v0.95; RIFT v0.54's 91a0a7ed0, from our own dc01bed checks).

The allocator guard (emulib/heaptrap.py) runs in every emulator step with DNFW_HEAPTRAP=1. This shows it can fail:
on the build, booted from the gate's snapshot, stock's free is called on the allocator's own state, the USB MULTI
crash's kind. The child process must end with `HEAPTRAP FAIL` and exit 98; the parent prints PASS only then.

    DNFW_HEAPTRAP=1 python scripts/emu_heaptrap_control.py --build BUILD_DIR --snapshot SNAP
"""
from __future__ import annotations

import argparse
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--child", action="store_true")
    a = p.parse_args()
    if not a.child:                             # the parent: the bad free in a child, its end judged
        # (DNFW_EXCTRAP off in the child alone: stock's free answers this pointer with its own illegal instruction, at
        # 0x40120206, so the exception trap would end the process first, with 96; this control is the allocator guard's)
        r = subprocess.run([sys.executable, "-u", __file__, "--build", a.build, "--snapshot", a.snapshot, "--child"],
                           capture_output=True, text=True, timeout=1500, env={**os.environ, "DNFW_EXCTRAP": "0"})
        seen = [ln for ln in r.stdout.splitlines() if ln.startswith("HEAPTRAP FAIL")]
        ok = r.returncode == 98 and bool(seen) and "inside the allocator's own state" in seen[0]
        print(f"child exit {r.returncode}; its guard line: {(seen[0][16:200] if seen else 'none')}", flush=True)
        if not ok:
            print(r.stdout[-1200:] + r.stderr[-800:], flush=True)
        print("PASS: the guard failed the bad free" if ok else "FAIL: the guard did not fail the bad free", flush=True)
        return 0 if ok else 1
    if os.environ.get("DNFW_HEAPTRAP") != "1":
        print("FAIL: DNFW_HEAPTRAP is not set: the guard is not installed", flush=True)
        return 1
    import emu_erase as E                       # noqa: PLC0415
    from emulib import heaptrap as H            # noqa: PLC0415
    from dnfw.osport.os import A                # noqa: PLC0415
    disk = E.Disk()
    machine, _st = E.harness(a, disk, ready=False)
    print("the bad free: stock's free on the allocator's own state", flush=True)
    E.guest_call(machine, A(H.FREE), A(H.STATE_LO), limit=2_000_000)
    print("CONTROL OK: the free ran; the guard must now fail this process (exit 98)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
