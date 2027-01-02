"""EXCTRAP's negative control (2027-01-01; audit pass 46, F102).

The exception trap (emulib/exctrap.py) runs in every emulator step with DNFW_EXCTRAP=1. This shows it can fail, and that
the harness's own interrupt entry no longer raises anything:
1. the audio interrupt entered as it was before (no exception frame, DNFW_ISR_NOFRAME=1): the process must print
   `EXCTRAP FAIL` with a vector-4 or vector-11 exception and exit 96;
2. entered with its frame: exit 0, no such line, and the frame builder ran once.

    DNFW_EXCTRAP=1 python scripts/emu_exctrap_control.py --root ROOT --build BUILD_DIR --snapshot SNAP --work DIR
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main() -> int:
    p = argparse.ArgumentParser()
    for k in ("root", "build", "snapshot", "work"):
        p.add_argument(f"--{k}", required=True)
    a = p.parse_args()
    if os.environ.get("DNFW_EXCTRAP") != "1":
        print("FAIL: DNFW_EXCTRAP is not set: the trap is not installed", flush=True)
        return 1
    work = pathlib.Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    good = []
    for name, env in (("control", {"DNFW_ISR_NOFRAME": "1"}), ("build", {"DNFW_ISR_NOFRAME": "0"})):
        js = work / f"{name}.json"
        r = subprocess.run([sys.executable, "-u", str(HERE / "emu_waverider_menu.py"), "--root", a.root, "--build", a.build,
                            "--snapshot", a.snapshot, "--steps", "frame:p,frame:p2", "--png-dir", str(work / name),
                            "--json", str(js)], capture_output=True, text=True, timeout=1500, env={**os.environ, **env})
        seen = [ln for ln in r.stdout.splitlines() if ln.startswith("EXCTRAP FAIL")]
        res = json.loads(js.read_text()) if js.exists() else {}
        ran = [f["builder_ran"] for f in res.get("frames", {}).values()]
        n = len(res.get("fault_reports", []))
        ok = (r.returncode == 96 and bool(seen) and n == 2 and ('"vector": 4' in seen[0] or '"vector": 11' in seen[0])
              if name == "control" else r.returncode == 0 and not seen and n == 0 and ran == [1, 1])
        good.append(ok)
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {r.returncode}, {n} fault report(s), builder {ran}; "
              f"{seen[0][:240] if seen else 'no trap line'}", flush=True)
        if not ok:
            print(r.stdout[-900:] + r.stderr[-900:], flush=True)
    print("PASS: the trap fails an interrupt entered with no frame, and the harness's entry raises nothing" if all(good)
          else "FAIL: see above", flush=True)
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.exit(main())
