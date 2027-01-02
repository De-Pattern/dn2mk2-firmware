"""EXCTRAP's negative control (2027-01-01; audit pass 46, F102).

The exception trap (emulib/exctrap.py) runs in every emulator step with DNFW_EXCTRAP=1. This shows it can fail, and that
the harness's own interrupt entry no longer raises anything:
1. the audio interrupt entered as it was before (no exception frame, DNFW_ISR_NOFRAME=1): the process must print
   `EXCTRAP FAIL` with a vector-4 or vector-11 exception, stop the call at stock's fault printer's HALT, and exit 96;
2. entered with its frame: exit 0, no such line, and the frame builder ran once;
3. (2027-01-02, audit pass 47) a call that never returns, one that ends in HALT and one in STOP fail their process, naming where
   they stopped (F103), and a store below 0x40000000 by code of ours fails its own by LOWTRAP, exit 97 (F104).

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
    HALTED = "stopped at 0x4011eb0e before its return"      # stock's fault printer ends in HALT (0x4011eb0c)
    CASES = (                                               # name, its environment, its steps, the exit code, what it must print
        ("control", {"DNFW_ISR_NOFRAME": "1"}, "frame:p,frame:p2", 96, ("EXCTRAP FAIL", HALTED)),
        ("build", {}, "frame:p,frame:p2", 0, ()),
        ("hang", {}, "call:0x40001be0", 1, ("guest call 0x40001be0 stopped at 0x40001be0 before its return",)),
        ("halt", {}, "call:0x4000056e", 1, ("guest call 0x4000056e stopped at 0x40000570 before its return",)),
        ("stop", {}, "call:0x40074c30", 1, ("guest call 0x40074c30 stopped at 0x40074c34 before its return",)),
        ("low store", {}, "poke:0x46A30000:23c0000001004e75,call:0x46A30000", 97, ("LOWTRAP FAIL",)),
        ("low load", {}, "poke:0x46A30000:2039000001004e75,call:0x46A30000", 97, ("LOWTRAP FAIL",)),
    )
    for name, env, steps, code, wants in CASES:
        js = work / f"{name.replace(' ', '_')}.json"
        js.unlink(missing_ok=True)
        r = subprocess.run([sys.executable, "-u", str(HERE / "emu_waverider_menu.py"), "--root", a.root, "--build", a.build,
                            "--snapshot", a.snapshot, "--steps", steps, "--png-dir", str(work / name.replace(" ", "_")),
                            "--json", str(js)], capture_output=True, text=True, timeout=1500,
                           env={**os.environ, "DNFW_ISR_NOFRAME": "0", **env})
        text = r.stdout + r.stderr
        traps = [ln for ln in text.splitlines() if " FAIL: " in ln and ln.split(" ", 1)[0].endswith("TRAP")]
        ok = r.returncode == code and all(w in text for w in wants)
        if name == "control":
            ok &= bool(traps) and ('"vector": 4' in traps[0] or '"vector": 11' in traps[0])
        elif name == "build":
            res = json.loads(js.read_text()) if js.exists() else {}
            ran = [f["builder_ran"] for f in res.get("frames", {}).values()]
            ok &= not traps and not res.get("fault_reports") and ran == [1, 1]
        elif code == 1:
            ok &= not traps
        good.append(ok)
        said = next((ln for ln in text.splitlines() if any(w in ln for w in wants)), "no trap line")
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {r.returncode}; {said[:240]}", flush=True)
        if not ok:
            print(text[-1800:], flush=True)
    print("PASS: the traps fail an interrupt entered with no frame, a call that never returns, halts or stops, and a low store or "
          "load of ours; the harness's own entry raises nothing" if all(good)
          else "FAIL: see above", flush=True)
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.exit(main())
