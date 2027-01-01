"""ship_gate's SHARC runner step, on its own (v0.28).

The step's verdict reads only this file and the runner's own run: the command below, its
exit code and its log. Its reuse record (gate_cache) holds what the runner read (traced:
its scripts, the repository modules it imported, the committed SHARC objects, digikit)
plus this file, gate_cache.py and the tracer -- not ship_gate.py and not the ColdFire's
build artefacts, which the runner never reads. So a change to a ColdFire test or to the
ColdFire code no longer throws away an unchanged DSP's pass (owner, 2026-10-27), while any
change to anything the runner reads still makes it run again. DSP identity (ship_gate,
never reused) ties the pass to the build: the build's section 7 must be exactly
dnfw.waverider.dsp.section7(stock), the image the runner ran.
"""

from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def default_steps() -> list[str]:
    """the runner's own default step list, read from its source (so no step is ever left out)"""
    import re
    src = (HERE / "sharc_waverider_m5.py").read_text(encoding="utf-8")
    m = re.search(r'add_argument\("--steps", default="([^"]+)"', src)
    steps = m.group(1).split(",")
    sys.path.insert(0, str(HERE.parent / "src"))
    from dnfw.sampler import machines as SM    # noqa: PLC0415
    if not SM.STEREO:                           # 2027-01-01: the runner runs nothing for these then (its own `and SM.STEREO`),
        steps = [s for s in steps if s not in ("stereo", "sthand", "strec")]      # so each would pass without a check
    return steps


# v0.28: the runner in parts, each a step of its own with its own reuse record, so a gate cut
# off by a time limit keeps the parts that passed (the whole runner took more than two hours
# beside the ColdFire steps). The parts together are exactly the runner's default steps.
# v0.38: quickest first (v0.37's times: wipe 3 min, stock/ping 9, garbage 13, stress 15,
# chords 16, smp 17, mnm/frame 20, decode..guard 35, link..tdm 46), so a failing part shows
# early (v0.45: ping dropped with PING; the part is stock alone); ship_gate stops at the first part that fails. Each part runs in its own process, so
# the order changes nothing a part checks.
GROUPS = (("wipe",), ("stock",), ("garbage",), ("stress",), ("chords",), ("smp",), ("stereo",), ("sthand",), ("strec",), ("smear",),   # 2026-12-26: takes with CHAN on STEREO; SMEAR, type 32
          ("mnm",), ("decode", "map", "voice", "guard"), ("link", "rec", "click", "fxrest", "mainrec", "pvmix", "tdm"),
          ("flexlevel",),         # v0.50: a FLEX take's level, unity and GAIN
          ("mainmark",),          # v0.66: FLEX takes of MAIN and IN marked, made up on playback
          ("smpcost",),           # v0.86: the sample voices' cost held (LEAN)
          ("plate",),             # v0.91: the plate reverb, bit-exact to its model
          ("reserve",),           # v0.91: the sample voices' reserve against PERC's time
          ("mtune",),             # v0.96: the Monomachine machines follow MASTER TUNE (Q-D-5)
          ("slotedge",),          # v0.99: every machine-page slot at its edge words, as MIDI CCs can leave them (Q-D-17)
          ("pageslip",),          # v1.05: a skipped block flips the output page too (audit F28)
          ("lockout",),           # v1.06: a changed machine is not locked out by ringing samples (audit F29)
          ("scenes",),            # v1.07: the guard's scenes (audit F31, F33, F34)
          ("lateguard",),         # v1.06: a late block does not raise the guard's limit (audit F30)
          ("park",),              # audit F48, trial AB: a silent stock voice parked until its next trigger
          ("recwhole",))          # v0.39: whole takes with the link at work (about 70 min)


def parts() -> list[list[str]]:
    want = default_steps()
    out = [[s for s in g if s in want] for g in GROUPS]
    out = [g for g in out if g]
    left = [s for s in want if not any(s in g for g in out)]
    if left:
        out.append(left)                        # any step not grouped runs in a part of its own
    assert sorted(s for g in out for s in g) == sorted(want)
    return out


def command(stock: str, digikit_sharc: str, steps: list[str] | None = None, tag: str = "",
            python: str | None = None) -> list:
    """PYTHON: the interpreter (2026-11-12: the gate passes PyPy; scripts/gate_crosscheck.py CPython)."""
    # December stability plan (2026-12-11): each part runs under scripts/sharc_memmap.py, which records who touches
    # which DSP word (MEMMAP_DIR/TAG.json) and exits with the runner's own code; ship_gate's step "memmap" merges them
    cmd = [python or sys.executable, "scripts/sharc_memmap.py", "--runner-rc",
           "--out", str(MEMMAP_DIR / f"{tag or 'part'}.json"),
           "--image", stock, "--digikit", digikit_sharc]
    if steps is not None:
        cmd += ["--steps", ",".join(steps), "--tag", tag or "part"]
    return cmd


def verdict(rc: int, out: str) -> tuple[bool, str]:
    return rc == 0, ("all steps PASS, incl. types 0-4 bit-identical to stock" if rc == 0 else out[-800:])


OWN = (HERE / "gate_sharc.py",)
MEMMAP_DIR = HERE.parent / "out" / "memmap"


def memmap_files() -> tuple[list[pathlib.Path], list[str]]:
    """each current part's record, and the parts that have none (a part never run under the recorder)"""
    have, missing = [], []
    for g in parts():
        f = MEMMAP_DIR / ("part_" + "_".join(g) + ".json")
        (have if f.exists() else missing).append(f if f.exists() else ",".join(g))
    return have, missing
