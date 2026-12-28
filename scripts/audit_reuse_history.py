#!/usr/bin/env python3
"""Audit pass 38: for each published build since v1.13, the reused SHARC parts (its gate record on `builds`) against later commits
to the runner script or the DSP objects in its source's history. Run from the repository root (needs origin/builds)."""
import json, re, subprocess, datetime
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")
B = [("v1.20-t1","2603c11f","test/v1.20-t1-SMEAR/DN2mod_v1.20-t1_SMEAR_OS1.11.syx.gate.json"),
     ("v1.19-t1","f1c8c6e9","test/v1.19-t1-LIGHTDRUMS/DN2mod_v1.19-t1_LIGHTDRUMS_OS1.11.syx.gate.json"),
     ("v1.17-t1","d8c6b0ea","test/v1.17-t1-STEREOUSB/DN2mod_v1.17-t1_STEREOUSB_OS1.11.syx.gate.json"),
     ("v1.16","7d508f08","v1.16-VOWELS/DN2mod_v1.16_VOWELS_OS1.11.syx.gate.json"),
     ("v1.15","86d0076e","v1.15-MACROS/DN2mod_v1.15_MACROS_OS1.11.syx.gate.json"),
     ("v1.14","82304f71","v1.14-PERFORM/DN2mod_v1.14_PERFORM_OS1.11.syx.gate.json"),
     ("v1.13","173ba8fa","v1.13-LIGHTER/DN2mod_v1.13_LIGHTER_OS1.11.syx.gate.json")]
FILES = ["scripts/sharc_waverider_m5.py", "csrc/waverider/sharc"]
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout
for v, src, path in B:
    d = json.loads(sh("git", "show", f"origin/builds:{path}"))
    reused = {k[len("SHARC runner: "):]: v2 for k, v2 in (d.get("reused") or {}).items() if k.startswith("SHARC runner")}
    if not reused:
        print(v, src, "no SHARC part reused"); continue
    times = {}
    for part, txt in reused.items():
        m = re.search(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", txt)
        times[part] = datetime.datetime.fromisoformat(m[1]).replace(tzinfo=ET)
    first = min(times.values())
    log = sh("git", "log", "--format=%H %cI", src, "--", *FILES)
    later = []
    for line in log.splitlines():
        h, t = line.split()
        t = datetime.datetime.fromisoformat(t)
        if t > first - datetime.timedelta(minutes=30):
            later.append((h, t))
    print(f"{v} ({src}): {len(reused)} SHARC parts reused, passes {min(times.values()):%m-%d %H:%M}..{max(times.values()):%m-%d %H:%M} ET; "
          f"runner/object commits from 30 min before the first: {len(later)}")
    for h, t in later:
        funcs = sorted(set(re.findall(r"^@@ .*?@@ (?:def |class )?(\w+)", sh("git", "show", "--format=", h, "--", *FILES), re.M)))
        files = [f for f in sh("git", "show", "--format=", "--name-only", h, "--", *FILES).split() if f]
        after = [p for p, pt in times.items() if pt > t]
        before = [p for p, pt in times.items() if pt <= t]
        print(f"   {h[:8]} {t.astimezone(ET):%m-%d %H:%M} ET files {files} functions {funcs}")
        print(f"      parts whose pass came before it (made without it): {before}")
