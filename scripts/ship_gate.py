"""Every safety gate, on the exact .syx you will flash. Nothing is cleared without it.

    DT2_SECTIONS=/path/to/stock-1.11-sections \\
    python scripts/ship_gate.py Digitone_II_OS1.11.syx build.syx \\
        [--venv ../digikit/.venv/bin/python] [--digikit-sharc ../digikit-wt-sharcemu] \\
        [--only STEP[,STEP...]] [--list]

**The owner's rule (2026-10-11): every check, on every build, every time. No
exceptions, no "it's only a small change".** This script is that rule as code, so it
does not depend on anyone remembering it. It runs, in order, and stops at the first
failure:

1. **preflight** (`dnfw.safety`): stock input is OS 1.11 byte for byte; bootstrap,
   updater, metadata and Outbox untouched; signature valid; DSP program within the
   uploader's real limit.
2. **DSP identity**: if section 7 changed, it must be *exactly*
   `dnfw.waverider.dsp.section7(stock)` -- the image the SHARC gate runs. Otherwise the
   SHARC gate would be testing a different program from the one being flashed.
3. **SHARC runner** (`sharc_waverider_m5.py`, if section 7 changed): PERC and every
   filter and machine of ours bit-exact to its model, and types 0-4 bit-identical to stock.
4. **ColdFire instruction set** (`check_coldfire.py`): every `CODE` chunk the loader
   runs has no scale-8 addressing; and every hit in MAIN OS against stock lies past
   stock's end *and* outside every `CODE` chunk (i.e. in data that never executes).
5. **boot from reset** (`emu_boot_check.py`): boots and draws its UI, no fault (v0.37: and the
   start-up animation's first frame is s!Rwa²'s).
5c. **repacked sections** (v0.65, `emu_depack_check.py`, docs/packer.md): the instrument's own
   aPLib depacker (the bootstrap's, run in the emulator) gives back exactly our bytes for every
   compressed section the build changed; one flipped byte does not.
5b. **start-up animation** (v0.37, `emu_aniz_check.py`): from the snapshot before the intro,
   with the build's hook and appended area installed, every frame (v0.39: 38, his own), each his, in
   order, to the intro's last frame.
6. **engine + LOAD/SAVE** (`emu_boot_engine.py`): the evaluator runs clean under the
   real loader; CODE chunks intact; machine types survive a SAVE/LOAD round trip.
6b. **sample link** (v0.16, `emu_waverider_menu.py`'s `link16`): on the ColdFire, the
   +Drive's pool image loads into a Python DSP over the fast link (one packet lost and
   resent), commands included; with nothing getting through, the loader stops; a
   recording comes back over TDM and is written to a Python +Drive. Every byte checked,
   and every period the frame's routing words (0xa5a..) are stock's (v0.20). v0.38 (`live`):
   22 samples added live and 3 recordings, one after another, each into the first empty
   slot past the power-on count; each must play by the DSP's own rule (`slot_plays`: the
   magic, the count, the entry), its frames the image's; a recording while it records.
6p. **per-project pools** (v0.38, `emu_waverider_menu.py`'s `link16` `pools`, scripts/emu_pools.py):
   the OS's LOAD, NEW and SAVE AS through the build's detours; each project its own slots, the
   legacy pool for old ones; power cuts after every sector; the DSP never another project's sample.
6e. **ERASE MOD DATA** (v0.39, `emu_erase.py`, docs/erase-mod-data.md): through the real keys
   (+DRIVE, RIGHT, two questions; NO at either erases nothing) and link command 28, on a Python
   +Drive logging every command: TRIM only in the mod's four regions, covering them exactly,
   headers first; stock areas and gaps byte-identical; everything reads erased; no write
   after the first TRIM; a bad card and a TRIM error fail at their sector; a power-on after
   cuts at seven points boots with an empty pool, and after the whole erase as a fresh install.
6d2. **stock NAME screen** (v0.54, `emu_waverider_menu.py`, docs/name-screen.md): after TRIM's YES the
   DN2's own NameView is up, opened once and drawn; its NO goes on to ASSIGN without a name. The negative
   control clears the main view pointer: our own naming screen stands in (the fallback). The recorder
   flow (6d) spells a name with the stock screen's own keys and its YES names the recording.
6s. **DIRECT JUMP** (`emu_jump.py`, docs/jump.md): the sequencer ticked through stock's own ISR;
   off is stock's state every tick; on, every track goes on from its own step (Elektron's rule); a cue
   that is not the PTN view's stays stock's; the setting persists in its sector.
6m. **the working project's mirror** (v0.81, `emu_mirror.py`, docs/poweron-restore.md): the live
   project serialised into the power-on image, 32 sounds given every type -1..TYPES_LAST, restored
   with stock's own restore, cleared and serialised again: every type back, version 3, kits' version
   and tail magic, no default constructor called. Stock's own bound with the mod's types is the
   negative control (it must fail); stock with types -1..4 the positive one. Then MACHINE SEL's own
   commit on two tracks (a stock type, our last), the UI run on: the active kit's record holds both
   (the change goes through a queued job); with that job stopped it must not (negative control).
6q. **UI fuzz** (v0.33, `emu_fuzz_ui.py`): the sample pages driven at random, two seeds.
   v0.34 (docs/timing-model.md): with the audio interrupt firing on its own at its real
   cadence through the real vectors, preempting the mod's UI code; a CPU exception, the
   interrupt no longer delivered, or audio frames overrunning their budget fail a seed.
6s. **parameter slides** (`emu_slides.py`, the build and stock 1.11): a slide's ramp exact per
   frame and landing on the locks; SLIDE off and every lock table identical to stock's.
7. **unit tests** (`pytest -m "not slow"` on the safety, mod, PERC and filter tests; v0.38: on
   both cores, pytest-xdist `-n 2 --dist load`, the same tests and the same pass line).

The SHARC runner's parts (v0.34): decode/map/voice/guard, stress (K = 3 and the memory-cost
clock), garbage, **wipe** (the output guard really resets a poisoned voice and records it),
smp, link/rec/pvmix/tdm, stock (ping until v0.44), mnm/frame.

Only if all pass does it write `BUILD.gate.json` beside the build (the build's
sha256, each gate's result, the date) and print `CLEARED TO FLASH`. Anything else
prints `DO NOT FLASH` and exits non-zero. A build changed after its gate needs a new
gate: the record names the sha256 it cleared.

It takes about an hour, mostly the two ColdFire emulator runs. Run it unattended.

**v0.25 (the owner's go-ahead, 2026-10-25): the SHARC runner runs beside the ColdFire
steps, and a long step's pass is reused only when nothing it read has changed**
(`scripts/gate_cache.py`): every file its processes opened, the directories they listed,
the native libraries and programs they ran, and this script's own inputs, each hashed
(sha256) when it passed. One differing byte, or a file gone, and the step runs again. The
record says which steps were reused and from which pass.

**v0.38 (owner, 2026-11-01): faster, with nothing less checked.** The numbers above name the
steps; they run in this order (`--list`): preflight, ColdFire code current, the build is this
tree's, DSP identity, DSP hardware rules, the C symbols in the layout, the ColdFire instruction
set, then the unit tests (both cores), then the SHARC runner starts beside the ColdFire emulator
steps, which run quickest first and the hour-long dead link last. The SHARC runner's parts run
quickest first too, and a part that fails stops the gate when the ColdFire step under way ends,
not an hour later. Every check is the same one, on the same inputs: the order is all that moved.

`--only STEP[,STEP...]` runs just those steps on the build (a SHARC runner step's name, e.g.
`chords`, names its part). Each step's pass goes into the same reuse cache, traced exactly as in
a full run (the setup, which makes every step's commands, runs whole either way, so a step's
commands and this script's own inputs are the same). It never prints the clearance and never
writes the build's `.gate.json`: only a full run clears a build.

The workflow: when a change touches a step's inputs, run that step alone with `--only` first,
until it passes. Then run the full gate, and make no edit to a test or a script while it runs:
the full run reuses the standalone passes only while nothing they read has changed.
"""

from __future__ import annotations

import sys as _osport_sys, pathlib as _osport_pl  # noqa: E401
_osport_sys.path.insert(0, str(_osport_pl.Path(__file__).resolve().parents[1] / 'src'))
from dnfw.osport.os import A, current as _os_current  # noqa: E402  (docs/os112-port.md)
OS_V = _os_current()                    # the stock OS this run is for (DN2_OS)

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from dnfw import safety                                    # noqa: E402
from dnfw.cli.files import read_image                      # noqa: E402
from dnfw.firmware.load import load                        # noqa: E402
from dnfw.mods import platform                             # noqa: E402
from dnfw.patch import area                                # noqa: E402
from dnfw.waverider import dsp                             # noqa: E402

sys.path.insert(0, str(HERE))
import gate_cache                                          # noqa: E402

MAIN_BASE = 0x40000400
# CODE chunks that hold only data, reached through a pointer and never jumped to.
# Each is listed by name, on purpose: a chunk is assumed to execute unless it is here.
# the audit's trial AK (F66): both facts live in the mod now, where ramcheck reads them too
from dnfw.mods import waverider as _WR                     # noqa: E402
DATA_ONLY = _WR.DATA_ONLY
code_ranges = _WR.code_ranges
# v0.40 (owner, 2026-11-05): the one build the missing Monomachine golden runs may be excepted
# for -- its DSP image (section 7) and the MnM code and test as they were at v0.39 (dbbe804).
# Any change to these ends the exception: the golden runs must exist again.
MNM_EXC_SEC7 = "1864d691b2f91bc8006580ab4a07701b1b7644be67fb1f5663429aabc7496ed0"
MNM_EXC_TREES = {"src/dnfw/mnm": "c27c4179af8142a94794fcafac097b5b99edd267",
                 "test/test_mnm.py": "cbe70e82073139d8f21ba0bb58972a927ef74016"}
# without the golden runs test_mnm collects only its 8 tests that need none (they skip as a
# module); its 366 golden cases are not collected at all (measured on v0.39's tree, 2026-11-05)
MNM_EXC_REST = 8
# The unit step's allowed skips (the audit's F65, pass 26): (file, reason pattern, how many, why it is
# allowed). Any other skip, one more of these, or a count that does not match the listing, fails the step.
UNIT_SKIPS = [
    ("test/test_perc_live.py", r"knob 16 is not on a \d+-step record", 1, "EFM-SD has no such knob: nothing to test"),
    ("test/test_osport.py", r"stock 1\.11 and 1\.12 not beside the repo", 7, "OS 1.12 port tools, not in the build"),
    ("test/test_apopt.py", r"corpus image Digitone_II_OS1\.10E_dist\.zip not present", 1, "an old OS's image, not ours"),
]


def unit_skips(out: str, last: str, mnm_excepted: bool = False) -> str | None:
    """None when every skip in pytest's `-rs` output is one of UNIT_SKIPS, else why not"""
    if (x := re.search(r"\b[1-9]\d* x(?:failed|passed)\b", last)):
        return f"{x.group(0)}: no test in the gate may be an expected failure"    # the audit's pass 27
    m = re.search(r"\b(\d+) skipped\b", last)
    total = int(m.group(1)) if m else 0
    left = [n for _f, _r, n, _w in UNIT_SKIPS]
    listed, bad = 0, []
    for n, where, reason in re.findall(r"^SKIPPED \[(\d+)\] ([^\s:]+)(?::\d+)?: (.*)$", out, re.M):
        n = int(n)
        listed += n
        if mnm_excepted and where == "test/test_mnm.py":
            continue                              # the owner's one exception: py_body counts those itself
        for k, (f, r, _n, _w) in enumerate(UNIT_SKIPS):
            if where == f and re.search(r, reason):
                left[k] -= n
                if left[k] < 0:
                    bad.append(f"more than {_n}: {where}: {reason}")
                break
        else:
            bad.append(f"[{n}] {where}: {reason}")
    if listed != total:
        return f"{total} skipped, {listed} listed by -rs: not every skip is accounted for"
    return f"skips not allowed (UNIT_SKIPS): {'; '.join(bad)[:600]}" if bad else None


TESTS = ["test/test_safety.py", "test/test_gate_unit_skips.py", "test/test_gate_side_by_side.py", "test/test_mods_ramcheck.py", "test/test_osport.py", "test/test_mods_list.py", "test/test_mods_platform.py",
         "test/test_waverider_mod.py", "test/test_waverider_dsp.py",
         "test/test_waverider_pages.py",                    # v0.45: test_ping_coldfire/_live dropped with PING
         "test/test_shft_live.py", "test/test_mnm.py",
         "test/test_gran_live.py", "test/test_perc_live.py", "test/test_sampler.py",
         "test/test_sources.py", "test/test_md_ui.py", "test/test_patcher.py",
         "test/test_sampler_relatch.py", "test/test_pools.py",
         "test/test_gate_out_reuse.py",                     # v1.18: a step that writes a file its command names is reused, and its control
         "test/test_gate_cache_foreign.py",                 # v0.48: the cache's cross-worktree guard and its control
         "test/test_slides.py",
         "test/test_libtree.py", "test/test_web_tool.py",   # v0.40: nested folders (the model, the page's levels)
         "test/test_apopt.py", "test/test_banks.py",         # v0.65: the optimal packer; banks B..D on the DSP's model
         "test/test_dsp_calls_land.py",                     # 2027-01-01: every jump of our DSP code reaches code the image loads
         "test/test_usbmulti.py",                           # USB MULTI/MIDI: the sender on the host, ASan too; its sites
         "test/test_dpro_cursor.py",                        # v0.98 (audit F15): a garbage DIGIPRO cursor rebuilds inside the bank
         "test/test_zero_at_load.py",                       # v1.00 (audit F18): every 0-at-power-on word is zero-loaded
         "test/test_owed_machine.py",                       # audit trial AA (F51): an owed note only on its own machine
         # 2026-12-24: on disk and on no list, so in no gate: the instruction pairing, the loop counts in registers, the fast
         # sample reader (one of its tests still held v1.08's design), the resting sample voices, the plate's jump, the guardrail
         "test/test_pair.py", "test/test_loop_regs.py", "test/test_pcmfast.py", "test/test_v114_sample_rest.py",
         "test/test_plate_live.py", "test/test_guardrail.py", "test/test_heaptrap.py", "test/test_exctrap.py", "test/test_waverider_frame.py", "test/test_tunings.py"]
HIT = re.compile(r"^\s+([0-9a-f]{8}):", re.M)

# v0.38 (owner, 2026-11-01): the steps by name, for --only and --list, in the order a full run
# takes them. The quick ones, and those new code most often fails, first, so a failure shows
# in minutes; the SHARC runner (gate_sharc.parts(), names "sharc:...") starts after the unit
# tests, on its own core beside the ColdFire emulator steps, and a part that fails stops the
# gate at the next step's end. What each step checks is unchanged, and the steps that are
# never reused (preflight to the ColdFire instruction set) stay so.
FIRST = (("preflight", "preflight (never reused)"),
         ("code-fresh", "ColdFire code current (never reused)"),
         ("rebuild", "the build is this tree's (never reused)"),
         ("dsp-identity", "DSP identity (never reused)"),
         ("hwrules", "DSP hardware rules (never reused)"),
         ("symbols", "every C-keyed check has its symbol in the layout (never reused)"),
         ("coldfire", "ColdFire instruction set, each code chunk and MAIN OS (never reused)"),
         ("overbridge", "Overbridge's code untouched (never reused)"),
         ("unit", "unit tests, both cores (pytest-xdist)"))
# the ColdFire emulator steps: (id, the gate's name), quickest first (v0.37's timings), the
# hour-long dead link last
EMU = (("meter", "DSP load meter (ColdFire)"),
       ("keepsamp", "SAMP kept across sample machines (ColdFire)"),
       ("voices1", "PERC, SLICE and Monomachine tracks start on one voice (ColdFire)"),
       ("functurn", "FUNC + turn (ColdFire)"),
       ("flexpool", "FLEX buffers in every sample machine's SAMP (ColdFire)"),
       ("aniz", "start-up animation, every frame"),
       ("depack", "the instrument's own depacker on every repacked section"),
       ("recorder", "recorder screen (ColdFire)"),
       ("mnmpages", "Monomachine pages and detents (ColdFire)"),
       ("playdet", "PLAY two detents a choice (ColdFire)"),
       ("stfmt", "stereo format 2 (ColdFire)"),
       ("question", "stock questions and held keys (ColdFire)"),
       ("dialogs", "nothing of ours over a stock dialog (ColdFire)"),
       ("popup", "stock's pop-up over our pages (ColdFire)"),
       ("readout", "SLCE / LEN read-outs (ColdFire)"),
       ("mnmdefaults", "Monomachine start values (ColdFire)"),
       ("alloc", "GRID allocate slice locks (ColdFire)"),
       ("multisel", "multi-select delete (ColdFire)"),
       ("unused", "SELECT UNUSED (ColdFire)"),
       ("hooks", "overlays let go (ColdFire)"),
       ("recflow", "recorder flow (ColdFire)"),
       ("recfail", "recorder: a save that fails (ColdFire)"),
       ("stockname", "stock NAME screen: NO, and its fallback (ColdFire)"),
       ("slice", "SLICE menus and SLICES keys (ColdFire)"),
       ("slices-fold", "slice keys in order, KEYBOARD folded in C chromatic (ColdFire)"),
       ("samplist", "sample list, browser, playhead (ColdFire)"),
       ("colsw", "MACHINE SEL columns, SYN held (ColdFire)"),
       ("machines", "every machine through MACHINE SEL's own list; a power-on with ours on the tracks (ColdFire)"),
       ("drive", "+DRIVE browser (ColdFire)"),
       ("autopv", "+DRIVE AUTO-PREVIEW (ColdFire)"),
       ("drivenav", "+DRIVE keys and long names (ColdFire)"),
       ("jump", "DIRECT JUMP (ColdFire)"),
       ("mirror", "the working project's mirror: every machine type through SAVE and LOAD (ColdFire)"),
       ("ctrlall", "CONTROL ALL from a page of ours: every track moves its own machine's setting under that knob (ColdFire)"),
       ("slides", "parameter slides (ColdFire)"),
       ("flexcore", "FLEX on the ColdFire: recorder trigs, ARM, the panel, an older BOUNCE track's trigs (ColdFire)"),
       ("rectext", "RECORDER text inside its places, every state and R.LEN value (ColdFire)"),
       ("kbrec", "KEYBOARD kept through grid recording (ColdFire)"),
       ("kbhold", "KEYBOARD HOLD: PTN + KEYBOARD, held notes, chords, release (ColdFire)"),
       ("midiarp", "the arp on MIDI tracks (ColdFire)"),
       ("inkey", "the arp's offsets and the track's transpose in key: arpscale, degreetranspose (ColdFire)"),
       ("tune", "microtuning: KB SETUP's TUNE, the TUNING page, the frame's retune (ColdFire)"),
       ("tunerec", "microtuning: each project's tuning record (ColdFire)"),
       ("perform", "PERFORM: [MOD] + [FX], the macros, MODULATION SETUP, PERF MUTE (ColdFire)"),
       ("performrec", "PERFORM: the offsets and each project's macros record (ColdFire)"),
       ("perfrec", "PERFORM: a macro's move in LIVE RECORDING written as parameter locks, and its control (ColdFire)"),
       ("performwalk", "PERFORM: MODULATION SETUP on every track of a mixed kit, and names it cannot trust refused (ColdFire)"),
       ("guardrail", "the voice/load guardrail: MACHINE SEL refuses a kit past its DSP limit (ColdFire)"),
       ("slicefine", "SLICE editor: live edits, zero-crossing snap, deep zoom, a played slice picked (ColdFire)"),
       ("thres", "THRES on both processors (coupled)"),
       ("flex", "FLEX: a recorder trig's take played by a note, on both processors (coupled)"),
       ("flexst", "FLEX in stereo: recorded and played with its two sides, on both processors (coupled)"),
       ("flexplay", "FLEX buffers played by a ONESHOT track, on both processors (coupled)"),
       ("flexrestart", "FLEX: a recorder trig restarts the running take, on both processors (coupled)"),
       ("flexlag", "FLEX: a take plays back on the step, the sequencer's own notes, on both processors (coupled)"),
       ("flexlag0", "FLEX: a take on PLAY's own first step plays back on it, on both processors (coupled)"),
       ("mute", "FLEX MUTE SRC: the SRC track out of the mix, still recorded, on both processors (coupled)"),
       ("stroute", "stereo: a stereo note is its L and R halves, on both processors (coupled)"),
       ("cfframe", "the firmware's own frames, played on the DSP (ColdFire + SHARC)"),
       ("heaptrap", "HEAPTRAP: its negative control (ColdFire)"),
       ("exctrap", "EXCTRAP: its negative control, and the harness's own interrupt entry (ColdFire)"),
       ("recclear", "live recording's step clear in one call: patterns identical to stock's, and its control (ColdFire)"),
       ("reclive", "live recording's step clear in real LIVE RECORDING: the take identical to stock's, and its control (ColdFire)"),
       ("fastpaths", "PR #6's compiled checks of the lock scan, PERFORM and tuning idle paths, and their control (ColdFire)"),
       ("fineswap", "STRT/LEN/LOOP fine records swapped in and out (ColdFire)"),
       ("sampknob", "SAMP's knob as the Digitakt II's (ColdFire)"),
       ("smearpage", "SMEAR's pages (ColdFire)"),
       ("fineknob", "STRT's knob against stock's fine FREQ (ColdFire)"),
       ("link16", "sample link (ColdFire)"),
       ("banks", "PROJECT RAM banks B..D: loaded, played, edited, LOAD TO PROJECT, controls (ColdFire)"),
       ("pools", "per-project pools (ColdFire)"),
       ("erase", "ERASE MOD DATA (ColdFire)"),
       ("engine", "engine + LOAD/SAVE"),
       ("boot", "boot from reset"),
       ("bootpoison", "boot from reset, the mod's RAM full of garbage"),
       ("fuzz", "UI fuzz, two seeds, the audio interrupt at its real rate (ColdFire)"),
       ("link16-dead", "sample link, dead link (ColdFire)"))
EMU_ID = {n: i for i, n in EMU}


def sharc_ids() -> dict[str, list[str]]:
    """{'sharc:a+b': [a, b]} for each part of the SHARC runner (gate_sharc.parts())"""
    import gate_sharc                           # noqa: PLC0415
    return {"sharc:" + "+".join(p): p for p in gate_sharc.parts()}


def all_ids() -> list[tuple[str, str]]:
    return ([*FIRST] + [(i, n) for i, n in EMU]
            + [(i, "SHARC runner: " + ",".join(p)) for i, p in sharc_ids().items()]
            + [("memmap", "DSP memory map: every SHARC part's record merged (December stability plan; docs/memmap.json)")])


def resolve_only(spec: str) -> set[str]:
    """--only's list -> step ids. A SHARC runner step's own name (e.g. chords) names its part;
    'sharc' every part. Unknown names are an error."""
    ids = {i for i, _ in all_ids()}
    parts = sharc_ids()
    out = set()
    for x in (s.strip() for s in spec.split(",")):
        if not x:
            continue
        if x in ids:
            out.add(x)
        elif x == "sharc":
            out |= set(parts)
        elif any(x in p for p in parts.values()):
            out |= {i for i, p in parts.items() if x in p}
        elif "sharc:" + x in parts:
            out.add("sharc:" + x)
        else:
            raise SystemExit(f"--only: no step {x!r} (python scripts/ship_gate.py --list)")
    return out


def _frozen(fn):
    """FN with its free variables bound to their values now. A deferred ColdFire step's body
    runs after the rest of the setup, which reuses names (js, g, kit, ...); frozen, it reads
    exactly what it read when it ran in place (v0.37 and before)."""
    if not getattr(fn, "__closure__", None):
        return fn
    import types                                # noqa: PLC0415
    cells = []
    for c in fn.__closure__:
        try:
            cells.append(types.CellType(c.cell_contents))
        except ValueError:                      # not bound yet: left as it is
            cells.append(c)
    new = types.FunctionType(fn.__code__, fn.__globals__, fn.__name__, fn.__defaults__, tuple(cells))
    new.__kwdefaults__ = fn.__kwdefaults__
    return new


def repo_modules() -> set[str]:
    return {str(pathlib.Path(m.__file__).resolve()) for m in list(sys.modules.values())
            if getattr(m, "__file__", None) and pathlib.Path(m.__file__).resolve().is_relative_to(ROOT)}


class Stop(Exception):
    pass


LOWTRAP: dict[int, list[str]] = {}         # v0.46: wild reads seen, per thread (emulib/lowtrap.py)
LIVE: list[subprocess.Popen] = []            # steps running (the SHARC runner beside the rest)
HALT = threading.Event()                     # the gate has failed: run() starts nothing more


def run(name, cmd, log_dir, env=None, cwd=ROOT, trace=None):
    """Run CMD, log its output to LOG_DIR/NAME.log, -> (rc, output). TRACE: a directory for
    the step's trace (gate_cache: what it read)."""
    print(f"  $ {' '.join(str(c) for c in cmd)}", flush=True)
    t = time.time()
    env = {**os.environ, **(env or {})}
    if trace is not None:
        trace.mkdir(parents=True, exist_ok=True)
        env["DNFW_GATE_TRACE"] = str(trace)
        env["PYTHONPATH"] = os.pathsep.join([str(HERE / "gate_trace")]
                                            + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    if HALT.is_set():                           # the gate has failed: nothing more is started
        return -9, "not started: the gate has stopped"
    proc = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    LIVE.append(proc)
    if HALT.is_set():
        proc.kill()
    out, _ = proc.communicate()
    LIVE.remove(proc)
    (log_dir / f"{name}.log").write_text(out)
    trap = [ln for ln in out.splitlines() if ln.startswith(("LOWTRAP FAIL", "HEAPTRAP FAIL", "EXCTRAP FAIL"))]
    if trap:                                    # v0.46: a wild read (2026-12-05: or a bad free; 2027-01-01: or a CPU
                                                # exception) fails the step it ran in
        LOWTRAP.setdefault(threading.get_ident(), []).append(f"{name}: {trap[0][:600]}")
    print(f"    rc {proc.returncode}, {round(time.time() - t)} s, log {log_dir / (name + '.log')}",
          flush=True)
    return proc.returncode, out


def outputs_apart(cmds: dict[str, list], work) -> list[str]:
    """the paths two steps' commands would both write (--json, --png-dir, --out): none, or the steps may not run side by side"""
    seen: dict[str, str] = {}
    bad = []
    for sid, cs in cmds.items():
        mine = set()
        for c in cs:
            c = [str(x) for x in c] if isinstance(c, (list, tuple)) else []
            mine |= {v for k, v in zip(c, c[1:]) if k in ("--json", "--png-dir", "--out")}
        for v in mine:
            if v in seen:
                bad.append(f"{seen[v]} and {sid}: {v}")
            seen[v] = sid
    return bad


def own_inputs(own=None) -> dict[str, str]:
    """What this script's verdicts read: itself, the cache and tracer, and every module of
    the repository it has imported (the build's layout among them). OWN (v0.28): a step
    whose verdict reads only those files (and its own traced run): the cache, the tracer
    and OWN."""
    files = {HERE / "gate_cache.py", HERE / "gate_trace" / "sitecustomize.py"}
    if own is not None:
        files |= {pathlib.Path(f).resolve() for f in own}
    else:
        files |= {HERE / "ship_gate.py", ROOT / "src/dnfw/mods/waverider_code.json",
                  ROOT / "src/dnfw/waverider/sharc_code.json"}
        for m in list(sys.modules.values()):
            f = getattr(m, "__file__", None)
            if f and pathlib.Path(f).resolve().is_relative_to(ROOT):
                files.add(pathlib.Path(f).resolve())
    out = {}
    for f in sorted(files):
        if f.is_file():
            out[str(f)] = "f:" + hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def _stereo_on() -> bool:
    """whether the tree ships stereo (SM.STEREO); `rebuild` ties the build to the tree"""
    from dnfw.sampler import machines as SM    # noqa: PLC0415
    return bool(SM.STEREO)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stock", type=pathlib.Path, nargs="?", help="Elektron's Digitone_II_OS1.11.syx")
    p.add_argument("build", type=pathlib.Path, nargs="?", help="the exact .syx that will be flashed")
    p.add_argument("--venv", default=str(ROOT.parent / "digikit/.venv/bin/python"),
                   help="python with digikit's emulator deps (unicorn)")
    # 2026-11-12 (owner: "Yes, with a cross-check"; docs/gate-speed.md D, C): the pure-Python SHARC
    # emulator's steps (the SHARC runner, the coupled THRES and FLEX) run under PyPy, 3-4x faster,
    # same checks. Its venv holds the same patched libunicorn. scripts/gate_crosscheck.py reruns
    # them under CPython and compares every report. "" (or no such file) runs them under CPython.
    p.add_argument("--pypy", default=str(ROOT.parent / "pypy-venv/bin/python"),
                   help="PyPy with numpy and the patched unicorn, for the SHARC emulator's steps")
    p.add_argument("--digikit-sharc", default=os.environ.get(
        "DNFW_DIGIKIT_SHARC", str(ROOT.parent / "digikit-wt-sharcemu")))
    p.add_argument("--only", metavar="STEP[,STEP...]",
                   help="run just these steps (--list), each recorded in the reuse cache as a full run "
                        "would; never a gate pass, never the build's .gate.json")
    # from the sibling firmware (2026-12-23): the slow ColdFire steps ran one behind another while a core idled
    p.add_argument("--emu-jobs", type=int, default=int(os.environ.get("DNFW_EMU_JOBS", max(1, min((os.cpu_count() or 2) // 3, 6)))),
                   help="ColdFire emulator steps run side by side (default: a third of the cores, at most 6; 1: one at a time)")
    p.add_argument("--list", action="store_true", help="print the steps' names, in the full run's order")
    a = p.parse_args()
    a.sharc_py = a.pypy if a.pypy and os.path.isfile(a.pypy) else sys.executable
    a.coupled_py = a.pypy if a.pypy and os.path.isfile(a.pypy) else a.venv

    if a.list:
        for i, n in all_ids():
            print(f"  {i:16s} {n}")
        print("\n  (a SHARC runner step's own name, e.g. chords, names its part; 'sharc' names them all)")
        return 0
    if a.stock is None or a.build is None:
        p.error("the stock .syx and the build are required")
    only = resolve_only(a.only) if a.only is not None else None
    if only is not None and not only:
        p.error("--only names no step")

    def wanted(sid):
        return only is None or sid in only

    if "DT2_SECTIONS" not in os.environ:
        print("DT2_SECTIONS must point at stock 1.11's extracted sections.\n\nDO NOT FLASH.")
        return 2

    build_bytes = read_image(a.build)
    sha = hashlib.sha256(a.build.read_bytes()).hexdigest()
    work = pathlib.Path(tempfile.mkdtemp(prefix="ship_gate_", dir=ROOT / "out"
                                         if (ROOT / "out").is_dir() else None))
    logs = work / "logs"
    logs.mkdir()
    print(f"ship gate: {a.build.name}\n  sha256 {sha}\n  work {work}\n"
          + (f"  ONLY: {', '.join(sorted(only))} (a partial run: never a gate pass)\n" if only is not None else ""),
          flush=True)
    results: dict[str, str] = {}

    def gate(name, ok, detail):
        results[name] = ("PASS: " if ok else "FAIL: ") + detail
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}\n", flush=True)
        if not ok:
            raise Stop(name)

    reused: dict[str, str] = {}
    setup_mods: set[str] = set()                # the repository's modules once the setup is done

    def cached(name, cmds, body, own=None):
        """A long step: reused if a pass with these commands read nothing that has changed
        since (gate_cache); else BODY(trace) -> (ok, detail), and a pass is kept. OWN: the
        files the step's verdict reads (v0.28, the SHARC runner's: gate_sharc.py), else
        all of this script's own inputs."""
        # v0.91: the scripts a step's commands run are its inputs too. The tracer starts inside the interpreter,
        # after it has opened the script it was given, so a step's own script (the SHARC runner's
        # sharc_waverider_m5.py among them) was never traced: an edit to it reused the old pass. The marker in
        # the key retires every record made without them
        key = [gate_cache.norm_cmd(c, work) for c in cmds] + [["inputs: argv scripts (v0.91), PyPy's reads (v1.21)"]]
        def argv_hashes():
            out = {}
            for c in cmds:
                for x in (c if isinstance(c, (list, tuple)) else [c]):
                    if isinstance(x, (str, pathlib.Path)) and str(x).endswith((".py", ".json")):
                        f = pathlib.Path(x)
                        f = (f if f.is_absolute() else ROOT / f).resolve()
                        if f.is_file() and f.is_relative_to(ROOT) and not f.is_relative_to(pathlib.Path(work).resolve()):
                            out[str(f)] = "f:" + hashlib.sha256(f.read_bytes()).hexdigest()
            return out
        argv_files = argv_hashes()
        rec = gate_cache.lookup(ROOT, name, key, work)
        if rec and any(rec["inputs"].get(k) != v for k, v in argv_files.items()):
            rec = None                          # (a record that holds a script but not as it is now)
        if rec:
            reused[name] = rec["date"]
            print(f"  (reused: the pass of {rec['date']}, build {rec['build'][:12]}; its "
                  f"{len(rec['inputs'])} inputs are byte-identical now)", flush=True)
            return True, rec["detail"] + " [reused: no input changed]"
        tdir = work / "traces" / "".join(c if c.isalnum() else "_" for c in name)
        LOWTRAP.pop(threading.get_ident(), None)
        ok, detail = body(tdir)
        wild = LOWTRAP.pop(threading.get_ident(), None)
        if wild:                                # v0.46: whatever the step found, a wild read fails it
            ok, detail = False, ("a read below 0x40000000 by our code (the v0.44 freeze's kind), a bad free "
                                 "(the USB MULTI crash's kind), or a CPU exception: " + "; ".join(wild))
        if ok:
            # v0.38: this script's own inputs are the same in a full run and an --only run: the
            # whole setup runs in both, and nothing after it may import a module of ours
            late = repo_modules() - setup_mods
            if own is None and late:
                return False, (f"ship_gate imported {sorted(late)} after its setup: its own inputs would "
                               "differ between a full and an --only run; import it in the setup")
            ins = gate_cache.inputs(tdir, work, logs)
            ins.update(own_inputs(own))
            # v1.18: a file a command names is hashed again AFTER the step: the runner's --out record is both
            # named and written by it, so the hash (or absence) from before the step made the next lookup
            # miss, and every DSP part's first pass was run twice. A file the step did not write but that
            # changed under it is no pass to keep
            after = argv_hashes()
            outs = {str((ROOT / c[i + 1]).resolve()) for c in cmds if isinstance(c, (list, tuple))
                    for i, x in enumerate(c[:-1]) if x == "--out"}
            if any(after.get(k) != v for k, v in argv_files.items() if k not in outs):
                return ok, detail               # (the pass stands; its record is not kept)
            ins.update(after)
            # 2026-12-28: the SHARC runner's record must hold the runner and the DSP code it ran, or it is no record: PyPy's
            # reads were noted as writes, and both were missing from every one
            if any("sharc_memmap.py" in str(x) for c in cmds if isinstance(c, (list, tuple)) for x in c):
                gone = [f for f in ("scripts/sharc_waverider_m5.py", "src/dnfw/waverider/sharc_code.json") if str(ROOT / f) not in ins]
                if gone:
                    return False, f"the trace of a SHARC part does not hold {gone}: its pass could be reused after they change"
            gate_cache.store(ROOT, name, key, ins, detail, sha)
        return ok, detail

    plan: dict[str, tuple] = {}                 # the ColdFire emulator steps, run in EMU's order

    def later(sid, gname, cname, cmds, body):
        assert EMU_ID.get(gname) == sid, (sid, gname)
        plan[sid] = (gname, cname, cmds, _frozen(body))

    sharc = None
    sharc_box: list = []                        # (ok, detail) of each SHARC part as it ends
    sharc_want: list = []

    def sharc_failed():
        """a SHARC part has failed: stop now, not after the ColdFire steps"""
        bad = [d for ok, d in list(sharc_box) if not ok]
        if bad:
            gate("SHARC runner", False, bad[0])

    try:
        # setup: everything below runs in a full run and in an --only run alike (the build
        # read, its sections written, every step's commands made), so a step's commands and
        # this script's own inputs are the same in both
        stock = load(read_image(a.stock))
        built = load(build_bytes)
        sec3 = built.container.find(3).unpack()
        stock3 = stock.container.find(3).unpack()
        stock7 = stock.container.find(7).unpack()
        sec7 = built.container.find(7).unpack()
        bdir = work / "build"
        bdir.mkdir()
        (bdir / "section_3_MAIN_OS.bin").write_bytes(sec3)
        (work / "stock_section_3_MAIN_OS.bin").write_bytes(stock3)
        dsp_changed = sec7 != stock7
        want7 = dsp.section7(stock7) if dsp_changed else None
        import gate_sharc                       # noqa: PLC0415
        from dnfw.mods import waverider as W    # noqa: PLC0415
        lay = W.SPEC.get("layout", {})

        # 1. preflight
        if wanted("preflight"):
            ok, text = safety.report(safety.preflight(stock, build_bytes))
            (logs / "preflight.log").write_text(text)
            gate("preflight", ok, "bootstrap/updater/meta/Outbox untouched, signature, DSP size"
                 if ok else text[-600:])
        # v0.33: the ColdFire code the build carries is what csrc/ compiles to now (v0.33's
        # first builds carried a waverider_code.json older than three C fixes, and the gate's
        # emulator steps tested the old code; scripts/gen_waverider_code.py --check)
        if wanted("code-fresh"):
            rc_c, out_c = run("code fresh", [sys.executable, "scripts/gen_waverider_code.py", "--check"], logs,
                              env={"PYTHONPATH": str(ROOT / "src")})
            gate("ColdFire code current", rc_c == 0, out_c.strip()[-400:])
            # v0.91: the DSP objects too. The laptop's gate runs these generators (the bench's gate.yml, in this
            # order) before it builds, so a stale committed object would make its gated file differ from a plain
            # apply of the commit. Each generator runs here; a changed object fails the step (the tree then holds
            # the fresh objects: commit them and build again)
            objs = sorted([*(ROOT / "csrc/waverider/sharc").glob("*.asm"), *(ROOT / "csrc/waverider/sharc").glob("*.json"),
                           ROOT / "src/dnfw/waverider/sharc_code.json"])
            before = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in objs if f.is_file()}
            gens = [[sys.executable, f"scripts/gen_{g}_asm.py"] for g in ("fascia", "smear", "mverb", "smp", "perc", "mfx", "mfx2", "ping")
                    if (ROOT / f"scripts/gen_{g}_asm.py").is_file()]
            gens.append([sys.executable, "scripts/gen_waverider_sharc.py", "--assemble"])
            rc_g, out_g = 0, ""
            for g in gens:
                rc1, o1 = run("dsp fresh", g, logs, env={"PYTHONPATH": str(ROOT / "src")})
                rc_g, out_g = rc_g or rc1, out_g + o1
            changed = [str(f.relative_to(ROOT)) for f in objs if f.is_file() and
                       before.get(f) != hashlib.sha256(f.read_bytes()).hexdigest()]
            gate("DSP objects current", rc_g == 0 and not changed,
                 "every generator gives the committed object" if rc_g == 0 and not changed else
                 (f"stale, now regenerated: {changed}" if changed else out_g.strip()[-400:]))
        # and the file under test is what this tree builds, byte for byte (so every step below
        # tests these sources, not an older build of them)
        if wanted("rebuild"):
            rb = work / "rebuilt.syx"
            # v0.73 (docs/os112-port.md): a 1.12 build is this tree's 1.11 build, ported
            stock_b = a.stock if OS_V == "1.11" else ROOT.parent / "Digitone_II_OS1.11.syx"
            rb11 = rb if OS_V == "1.11" else work / "rebuilt_OS1.11.syx"
            rc_b, out_b = run("rebuild", [sys.executable, "-c", "from dnfw.cli.main import main; main()", "mods", "apply",
                                          stock_b, "--mod", "waverider", "-o", rb11], logs,
                              env={"PYTHONPATH": str(ROOT / "src"), "DN2_OS": "1.11"})
            if OS_V != "1.11" and rc_b == 0:
                rc_b, out_b = run("rebuild_port", [sys.executable, "scripts/port112.py", rb11, "-o", rb,
                                                   "--report", work / "port112.json"], logs,
                                  env={"PYTHONPATH": str(ROOT / "src"), "DN2_OS": "1.11"})
            same_b = rc_b == 0 and rb.exists() and read_image(rb) == build_bytes
            gate("the build is this tree's", same_b, "dnfw mods apply here gives the same file, byte for byte"
                 if same_b else ("it differs: rebuild it from this tree" if rc_b == 0 else out_b[-400:]))

        # 2 + 3. the DSP program
        if dsp_changed:
            if wanted("dsp-identity"):
                same = sec7 == want7
                gate("DSP identity", same, "section 7 is exactly dsp.section7(stock), the image "
                     "the SHARC gate runs" if same else "section 7 is not what the SHARC gate "
                     "tests; its result would not apply to this file")
            # v0.32: the hardware rules no emulator sees (complex-ping's hwrules.py, from a
            # checkout of his digitone-2-modding-skill beside this repository): our code and
            # round each patch, against the stock image's own
            if wanted("hwrules"):
                skill = ROOT.parent / "digitone-2-modding-skill"
                rc, out = run("hwrules", [sys.executable, "scripts/gate_hwrules.py", a.stock, a.build, skill], logs,
                              env={"PYTHONPATH": "src"})
                gate("DSP hardware rules", rc == 0 and "PASS:" in out, out.strip().splitlines()[-1] if out.strip() else
                     "gate_hwrules.py printed nothing")
                # 2026-12-24: every instruction of our DSP objects read by the emulator at the width the assembler gave it (two
                # 16-bit adds in a row can read as one long instruction: the runner would then test other code than the chip runs)
                rc, out = run("widths", [sys.executable, "scripts/check_widths.py", a.digikit_sharc], logs, env={"PYTHONPATH": "src"})
                gate("DSP instruction widths", rc == 0 and "park.json" in out, "every object's instructions are read at the "
                     "assembler's width" if rc == 0 else out.strip()[-600:])
            # v0.25: beside the ColdFire steps (its own core); v0.38: started after the unit
            # tests, its verdict looked at after each ColdFire step and taken at the end
            # v0.28: the step is scripts/gate_sharc.py's; its reuse record holds what the
            # runner read and that file, not this script or the ColdFire's artefacts
            sharc_want[:] = [p for sid, p in sharc_ids().items() if wanted(sid)]

            def sharc_thread():
                # v0.28: in parts (gate_sharc.parts: together the runner's default steps), each
                # cached on its own; the verdict is every part's
                try:
                    for steps in sharc_want:
                        cmd = gate_sharc.command(a.stock, a.digikit_sharc, steps, "part_" + "_".join(steps),
                                                 python=a.sharc_py)

                        def body(tdir, cmd=cmd, steps=steps):
                            rc, out = run(f"sharc_m5_{'_'.join(steps)}", cmd, logs, trace=tdir)
                            return gate_sharc.verdict(rc, out)
                        ok, detail = cached(f"SHARC runner: {','.join(steps)}", [cmd], body, own=gate_sharc.OWN)
                        sharc_box.append((ok, f"{','.join(steps)}: {detail}"))
                        print(f"  (SHARC runner, {','.join(steps)}: {'PASS' if ok else 'FAIL'})", flush=True)
                        if not ok:
                            break
                except Exception as e:          # noqa: BLE001
                    sharc_box.append((False, f"the runner did not run: {e}"))
        else:
            results["DSP identity"] = results["SHARC runner"] = "n/a: section 7 is stock"
            if only is not None and any(s.startswith("sharc:") or s in ("dsp-identity", "hwrules") for s in only):
                print("  (section 7 is stock: the DSP steps do not apply)", flush=True)

        # v0.30: a check keyed on a C symbol must not be skipped because the symbol never
        # reached the layout (6k was, once: smp_machine_commit was linked but not listed)
        # (v0.38: before the emulator steps; it reads only the C and the layout)
        if wanted("symbols"):
            csrc_text = "".join(f.read_text() for f in (ROOT / "csrc").rglob("*.c"))
            for sym, what in (("smp_question_up", "stock questions and held keys (ColdFire)"),
                              ("smp_machine_commit", "SAMP kept across sample machines (ColdFire)"),
                              ("smp_knob_at", "FUNC + turn (ColdFire)"),
                              ("smp_pl_on", "per-project pools (ColdFire)"),
                              ("jmp_on", "DIRECT JUMP (ColdFire)"),
                              ("tn_retune", "microtuning: KB SETUP's TUNE, the TUNING page, the frame's retune (ColdFire)"),
                              ("tn_poll", "microtuning: each project's tuning record (ColdFire)"),
                              ("slc_fold_n", "slice keys in order, KEYBOARD folded in C chromatic (ColdFire)"),
                              ("slc_live_sends", "SLICE editor: live edits, zero-crossing snap, deep zoom, a played slice picked (ColdFire)")):
                if re.search(rf"\b{sym}\b", csrc_text) and sym not in lay:
                    gate(what, False, f"{sym} is in the C but not in the layout: the check cannot run")
            # 2026-12-05 (the USB MULTI power-on crash, QA): stock returns in d0, but m68k gcc
            # reads a returned pointer from a0, so a stock routine cast to a function returning a
            # pointer hands back whatever a0 held (operator new: the heap's own state). None may be
            # declared so in csrc: return u32 and cast the value.
            ptr_ret = re.compile(r"\(\s*(?:const\s+)?[A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*\s*\*+\s*\(\s*\*\s*\)"
                                 r"\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*\)\s*\(?\s*(0x4[0-9A-Fa-f]{7}u?|[A-Za-z_]\w*)")
            # (v0.95, RIFT v0.54's ac36c46e4: each file's text with its whitespace folded, so a cast split over lines
            # is seen; a function pointer among the arguments; any address name; and no typedef of a pointer-returning
            # function pointer, the cast's other spelling)
            ptr_tdef = re.compile(r"typedef\s+(?:const\s+)?[A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*\s*\*+\s*\(\s*\*\s*\w+\s*\)\s*\(")
            bad = [f"{f.relative_to(ROOT)}: {m.group(0)[:120]}"
                   for f in sorted((ROOT / "csrc").rglob("*")) if f.suffix in (".c", ".h")
                   for text in (re.sub(r"\s+", " ", f.read_text(errors="replace")),)
                   for m in (*ptr_ret.finditer(text), *ptr_tdef.finditer(text))]
            if bad:
                gate("symbols: no stock routine declared as returning a pointer (it returns in d0)", False,
                     "; ".join(bad[:6]))
            results["symbols"] = ("PASS: every C-keyed check has its symbol in the layout; "
                                  "no stock routine declared as returning a pointer")
            print("[PASS] symbols: every C-keyed check has its symbol in the layout; "
                  "no stock routine declared as returning a pointer (it returns in d0)\n", flush=True)

        # 4. ColdFire instruction set
        # (va, offset of its image in sec3, length) for every CODE chunk, from the
        # area's own directory -- the same table the loader reads.
        code_chunks = []
        if len(sec3) > platform.STOCK_LENGTH:
            blob = sec3[platform.STOCK_LENGTH:]
            total, count = struct.unpack_from(">II", blob, 4)
            for i in range(count):
                cid = blob[12 + 12 * i:16 + 12 * i]
                off, n = struct.unpack_from(">II", blob, 16 + 12 * i)
                if cid != area.CODE:
                    continue
                chunk = area.CodeChunk.unpack(blob[off:off + n])
                code_chunks.append((chunk.load, platform.STOCK_LENGTH + off + 16,
                                    len(chunk.image), chunk.image))
        for va, at, n, image in (code_chunks if wanted("coldfire") else []):
            if va in DATA_ONLY:
                results[f"ColdFire: chunk {va:#x}"] = f"n/a: {DATA_ONLY[va]}"
                print(f"[n/a ] ColdFire: chunk {va:#x}: {DATA_ONLY[va]}\n", flush=True)
                continue
            spans = code_ranges().get(va, [(va, va + len(image))])
            for lo, hi in spans:
                if not (va <= lo < hi <= va + len(image)):
                    gate(f"ColdFire: chunk {va:#x}", False,
                         f"recorded code range {lo:#x}..{hi:#x} is outside the chunk")
                f = work / f"code_{lo:08x}.bin"
                f.write_bytes(image[lo - va:hi - va])
                rc, out = run(f"coldfire_{lo:08x}", [sys.executable, "scripts/check_coldfire.py",
                                                     f, "--base", hex(lo)], logs)
                gate(f"ColdFire: code {lo:#x}..{hi:#x}", rc == 0, "no scale-8 addressing"
                     if rc == 0 else out[-800:])
        # each executed range, at its place in MAIN OS's appended area (where the chunk's
        # image sits before the loader copies it): file offset + (start - load)
        if wanted("coldfire"):
            executed = [(at + lo - va, hi - lo) for va, at, n, image in code_chunks if va not in DATA_ONLY
                        for lo, hi in code_ranges().get(va, [(va, va + n)])]
            rc, out = run("coldfire_main", [sys.executable, "scripts/check_coldfire.py",
                                            bdir / "section_3_MAIN_OS.bin", "--base", hex(MAIN_BASE),
                                            "--against", work / "stock_section_3_MAIN_OS.bin"], logs)
            if rc == 2:
                gate("ColdFire: MAIN OS", False, "no objdump: unchecked is not passing")
            hits = [int(h, 16) for h in HIT.findall(out)] if rc else []
            stock_end = MAIN_BASE + len(stock3)
            bad = [h for h in hits if h < stock_end or any(
                MAIN_BASE + at <= h < MAIN_BASE + at + n for at, n in executed)]
            gate("ColdFire: MAIN OS", not bad,
                 f"{len(hits)} hit(s), all in appended data that never executes" if not bad
                 else f"{len(bad)} in executed code, first at {bad[0]:#x}")

        # 4b. v0.41 (docs/ROADMAP.md 1b, docs/overbridge.md): no byte the build changes lies in an
        # instruction Overbridge's audio path can run (scripts/gate_overbridge.py: from the mode-6
        # packet builder, the USB input to TX, the USB writer, the mode getter, and the audio
        # interrupt up to the link's hook, followed through every branch and call); and the
        # detector's negative control, rooted at a site the build patches, must find it
        if wanted("overbridge"):
            ob_args = [sys.executable, "scripts/gate_overbridge.py", work / "stock_section_3_MAIN_OS.bin",
                       bdir / "section_3_MAIN_OS.bin"]
            rc_o, out_o = run("overbridge", [*ob_args, "--json", work / "overbridge.json"], logs)
            rc_c, out_c = run("overbridge_control", [*ob_args, "--control", f"{A(0x400DB092):#x}"], logs)
            last = out_o.strip().splitlines()[-1] if out_o.strip() else ""
            good = rc_o == 0 and rc_c == 0 and last.startswith("PASS")
            gate("Overbridge's code untouched", good,
                 last[6:] + " (its negative control found the patched applier)" if good
                 else (out_o[-500:] + " | control: " + out_c[-200:]))

        # 5. boot from reset
        boot_cmd = [a.venv, "-u", "scripts/emu_boot_check.py", bdir / "section_3_MAIN_OS.bin"]
        # v0.37: the build plays the start-up animation (dnfw.bootanim): every frame the stamp
        # shows during the boot, checked bit for bit against his (s!Rwa²'s), all of them shown
        from dnfw.mods import waverider as Wb   # noqa: PLC0415
        anim = hasattr(Wb, "_boot")
        if anim:
            boot_cmd.append("--aniz")

        def boot_body(tdir):
            rc, out = run("boot_check", boot_cmd, logs, trace=tdir)
            good = rc == 0 and "booted and drew its UI" in out
            if anim:
                good = good and ", 0 not his" in out
            return good, ("booted and drew its UI, no fault" + ("; the start-up animation's first frame, "
                          "his" if anim else "") if good else out[-800:])
        later("boot", "boot from reset", "boot from reset", [boot_cmd], boot_body)

        # 5a. v0.77 (the pulled v0.73-t1 crashed at start-up on a unit; the emulator maps RAM
        # zeroed, a unit's DRAM powers up with garbage): the same boot with the mod's own RAM
        # (0x46000000..0x48000000) full of seeded random bytes, against stock booted the same way
        bp_cmd = [*boot_cmd, "--poison", "1"]

        def bp_body(tdir):
            rc, out = run("boot_check_poison", bp_cmd, logs, trace=tdir)
            good = rc == 0 and "booted and drew its UI" in out
            if anim:
                good = good and ", 0 not his" in out
            return good, ("booted and drew its UI, no fault, with the mod's RAM (0x46000000..0x48000000) full "
                          "of garbage at power-on (stock booted the same way)" if good else out[-800:])
        later("bootpoison", "boot from reset, the mod's RAM full of garbage",
              "boot from reset, the mod's RAM full of garbage", [bp_cmd], bp_body)

        # 5b. v0.37: the start-up animation, every frame. From reset the intro stops after its
        # first frame under the emulator (stock too), so from the snapshot taken just before
        # it, with this build's intro hook and appended area installed as its loader would:
        # every frame (v0.39: s!Rwa²'s own 38), each bit for bit his, in order, to the intro's last frame
        if anim:
            from dnfw import bootanim as BA      # noqa: PLC0415
            n_anim = len(BA.DURATIONS_MS)
            aniz_cmd = [a.venv, "-u", "scripts/emu_aniz_check.py", a.build]

            def aniz_body(tdir):
                rc, out = run("aniz_check", aniz_cmd, logs, trace=tdir)
                good = (rc == 0 and "in order: PASS" in out and f"{n_anim} of {n_anim} distinct, 0 not his" in out
                        and ", 0 wrong; the label" in out and f"over frame(s) [{n_anim - 1}]" in out)
                return good, (f"all {n_anim} frames, each his, in order, to the intro's end; the panel showed "
                              f"each, the version label over the last only" if good else out[-800:])
            later("aniz", "start-up animation, every frame", "start-up animation", [aniz_cmd], aniz_body)

        # 5c. v0.65 (docs/packer.md): the sections the build changes are packed by the optimal
        # parse (codec.aplibopt); the instrument's own aPLib depacker (the bootstrap's 0x80000432,
        # from stock's untouched section 2, run in digikit's Unicorn machine) must give back
        # exactly what ours does for each, and a stream with one byte flipped must not
        depack_cmd = [a.venv, "-u", "scripts/emu_depack_check.py", a.stock, a.build]

        def depack_body(tdir):
            rc, out = run("depack_check", depack_cmd, logs, trace=tdir)
            good = rc == 0 and out.strip().endswith("DEPACK PASS") and "does not give its content back" in out
            secs = [ln.split(":")[0] for ln in out.splitlines() if "identical to ours" in ln]
            return good, (f"{', '.join(secs)}: the instrument's depacker gives exactly our bytes; a flipped "
                          "byte does not" if good else out[-800:])
        later("depack", "the instrument's own depacker on every repacked section", "repacked sections",
              [depack_cmd], depack_body)

        # 6. engine + LOAD/SAVE
        # PERC (5), the Monomachine's (6, 7, v0.26: 14..) and the sample machines (8..13,
        # v0.13; 13 SLICE, v0.19) are kept by LOAD; the first type past ours still loads as
        # FM Tone
        from dnfw.waverider import coldfire as _cf
        last = _cf.TYPES_LAST
        # 2026-12-26: 0..20 and 32 (SMEAR) are kept; 21..31, the sibling's numbers, and 33 load as FM Tone
        kept = [t for t in range(last + 1) if t not in _cf.NO_MACHINE]
        mtypes = sorted({5, 6, 7, 8, 12, 13, *range(14, last + 1), last + 1})
        types = ["--machine-type", "3"] + ([x for t in mtypes for x in ("--machine-type", str(t))]
                                           + ["--machine-max", str(last), "--machine-kept", ",".join(map(str, kept))]
                                           if dsp_changed else [])
        # v0.27: SHFT (7) and GRAN (8) removed: 7 and 8 load as Multi-Mode now; v0.45: PING (6)
        # removed too, so the LOAD bound is stock again and every type above 5 loads as Multi-Mode
        types += ["--filter-type", "2"] + (["--filter-type", "6", "--filter-type", "7",
                                            "--filter-type", "8", "--filter-max", "5"]
                                           if dsp_changed else [])
        if "fx_get" in W.SPEC.get("layout", {}):   # v0.51: FLEX REC's settings in the sound, through SAVE/LOAD
            types += ["--fx-roundtrip"]
        eng_cmd = [a.venv, "-u", "scripts/emu_boot_engine.py", "--build", bdir, "--frames", "8", *types]

        def eng_body(tdir):
            rc, out = run("boot_engine", eng_cmd, logs, trace=tdir)
            clean = rc == 0 and "ran clean" in out and "FAIL" not in out and "corrupt" not in out
            return clean, ("evaluator clean, CODE intact, machine and filter types round-trip"
                           if clean else out[-800:])
        later("engine", "engine + LOAD/SAVE", "engine + LOAD/SAVE", [eng_cmd], eng_body)

        # 6b. the sample link on the ColdFire (v0.16): the +Drive's image loaded over the
        # fast link with a packet lost (resent), the loader stopping when nothing gets
        # through (v0.20: the frame's words are never written), and a recording read back
        # and saved -- each against a Python DSP and +Drive
        # (scripts/emu_waverider_menu.py's link16 step)
        from dnfw.mods import waverider as W        # noqa: PLC0415
        lay = W.SPEC.get("layout", {})
        snap = ROOT.parent / f"digikit/out/snapshots/dn2-{OS_V}/ui800M-v014.snap"
        EMU_ENV = {"DT2_MAIN_IMG": str(pathlib.Path(os.environ["DT2_SECTIONS"]) / "section_3_MAIN_OS.bin"),
                   "DNFW_EMU_FLAGS": '{"weakptr": false}',
                   "DNFW_LOWTRAP": "1",   # v0.46: every emulator step traps wild reads (emulib/lowtrap.py)
                   "DNFW_HEAPTRAP": "1",  # 2026-12-05: and bad frees (emulib/heaptrap.py)
                   "DNFW_EXCTRAP": "1"}   # 2027-01-01: and CPU exceptions (emulib/exctrap.py; audit F102)
        if "smp_tdm_sent" in lay:
            syms = work / "link16_syms.json"
            syms.write_text(json.dumps(lay))            # every name (2026-12-29: losttake opens the recorder, rec_*; it had the smp_ names alone)
            scen = ("save", "fast", "dead", "high", "lowram") if "smp_ram" in lay else ("save", "fast", "dead")
            if "smp_slices_set" in lay:
                scen += ("slices",)             # v0.23: the slice editor's reading and saving
            if "smp_slot_fmt" in lay and "smp_frames_read" in lay:
                scen += ("stereo",)             # stereo: a format-2 sample's power-on load, SLICE's read, the editor's frames
            if "smp_lib_state" in lay:
                scen += ("lib",)                # v0.31: the +Drive's library, bounded to its region
            if "smp_heads" in lay:
                scen += ("live",)               # v0.38: 22 live adds and 3 recordings, each must play
            if "smp_lib_fpar" in lay:
                scen += ("nest",)               # v0.40: folders inside folders over the link, power cuts
            if "smp_rs_done" in lay:
                scen += ("recstore",)           # v0.46: a recording into +DRIVE > RECORDED: exact, power cuts, no room
            if "smp_rs_done" in lay and "smp_slot_fmt" in lay:
                scen += ("stcycle", "stcycle0")   # v1.21: a stereo take saved, the power cycled, loaded back; its control
            if "smp_slot_open" in lay:
                scen += ("losttake", "losttake0")   # v1.21 (audit F90..F92): a take beside a load, a refused or failed save, a send that stops
            if "smp_rs_fails" in lay:
                scen += ("notcopied",)          # v1.22: a copy into RECORDED not made is said; a refused slot list tried again
            if "smp_saved" in lay:
                scen += ("norm",)              # v0.41: takes normalised to full scale (last: it leaves takes in the pool)
            if "smp_save_skip" in lay:
                scen += ("savemax", "saverace", "saverace0")   # v1.18: a save that ends the area; one begun while a load still runs
            if "smp_drop_on" in lay:
                scen += ("dropload", "dropload0")   # v1.18: a slot emptied while it loads, a take in its room
            # v0.31: "dead" (every packet lost: the RAM check's four seconds, then seven tries
            # three seconds apart before the loader stops) takes about an hour in the emulator
            # on its own, so it is a step of its own, cached on its own: the gate's run fits
            # the two-hour limit, and a run cut off there keeps whichever step passed
            dead = [sc for sc in scen if sc == "dead"]
            scen = tuple(sc for sc in scen if sc != "dead")
            steps = ",".join(f"link16:{syms}:{sc}" for sc in scen)
            l16_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                       "--build", bdir, "--snapshot", snap, "--steps", steps,
                       "--png-dir", work / "link16"]
            if dead:
                ld_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                          "--build", bdir, "--snapshot", snap, "--steps", f"link16:{syms}:dead",
                          "--png-dir", work / "link16dead"]

                def ld_body(tdir):
                    rc, out = run("link16 dead", ld_cmd, logs, env=EMU_ENV, trace=tdir)
                    oks = re.findall(r"link16 dead: .*\"ok\": (true|false)", out)
                    good = rc == 0 and oks == ["true"]
                    return good, ("dead (nothing gets through): the RAM check gives up after four seconds, "
                                  "the loader tries each chunk seven times and stops, nothing reaches the "
                                  "DSP's routing" if good else out[-800:])
                later("link16-dead", "sample link, dead link (ColdFire)", "sample link, dead link (ColdFire)", [ld_cmd, sorted(EMU_ENV.items())], ld_body)

            def l16_body(tdir):
                rc, out = run("link16", l16_cmd, logs, env=EMU_ENV, trace=tdir)
                # the scenes by name, each once, in order (v1.19: a list of names here had missed dropload and dropload0)
                oks = re.findall(r"^\s*link16 (\w+): .*\"ok\": (true|false)", out, re.M)
                good = rc == 0 and [n for n, _ in oks] == list(scen) and all(v == "true" for _, v in oks)
                return good, ("save, fast (a lost packet resent); every byte loaded and saved; the frame's routing words stock's in "
                              "every period; v0.22: the RAM check first, past 128 MB loaded only when it "
                              "passes (high, lowram); v0.31: the kit's samples first; the +Drive's library written, read back, "
                              "a hole reused, every write inside its region, a small device refused (lib); v0.38: 22 samples "
                              "added live and 3 recordings, one after another, each plays on the DSP by its own rule "
                              "(the count covers it), a recording while it records too (live)"
                              + ("; v0.40: folders inside folders: an old flat library read as it was, a path's "
                                 "levels made once, look-alikes apart, six deep at most, DROP refused with a folder "
                                 "inside, one sector a change, a power cut after every sector of making and of a "
                                 "DELETE leaves a sound tree, a v0.39 reads every name (nest)" if "nest" in scen else "")
                              + ("; v0.46: a recording into +DRIVE > RECORDED: its trimmed frames exact, in RECORDED under "
                                 "its name, the slot marked as that sample, a power cut after any pass leaves no entry or "
                                 "all of it, a slot changed mid-copy stops it, no room writes nothing (recstore)"
                                 if "recstore" in scen else "")
                              + ("; v1.21: a take and LOAD TO PROJECT never share a slot, in either order; a refused or failed "
                                 "save never reads as saved nor is copied; a computer's send that stops lets go after 20 s "
                                 "(losttake; a take with nothing beside it: losttake0)" if "losttake" in scen else "")
                              + (("; stereo: a stereo sample beside a mono one loads at power-on, every byte and its "
                                  "format; SLICE's read finds its hits on either side; the editor's frames are "
                                  "(L + R) / 2 (stereo)" if _stereo_on() else
                                  "; no stereo in this build: a stereo sample a stereo build left reaches the DSP as its "
                                  "mono mix, at power-on and after TRIM, exact; the +Drive keeps both sides; SLICE's read "
                                  "and the editor work on the mix (stereo)")
                                 if "stereo" in scen else "")
                              + ("; v0.41: takes at 4,000, 32,000 and 10 (-70 dBFS) normalised to full scale, every frame "
                                 "exact, none clipped; an all-zero take stays zero (norm)" if "norm" in scen else "")
                              + ("; v1.18: a take that ends on the area's last byte saved whole (savemax), and one saved while "
                                 "the samples are still loading: no zeros over it (saverace), the old loader's zeros found in "
                                 "the control (saverace0)" if "saverace" in scen else "")
                              + ("; v1.18: a slot emptied while it loads: nothing over the take in its room (dropload), the old "
                                 "loader's frames over it in the control (dropload0)" if "dropload" in scen else "")
                              if good else f"rc {rc}, wanted {list(scen)}, got {oks}")
            later("link16", "sample link (ColdFire)", "sample link (ColdFire)", [l16_cmd, sorted(EMU_ENV.items())], l16_body)

            # 6p. v0.38: per-project sample pools (csrc/sampler/pools.c, docs/project-pools.md;
            # scripts/emu_pools.py): the OS's own LOAD, NEW and SAVE AS through the build's
            # detours; each project its own slots, the legacy pool for old projects, the lists
            # across a power cycle, corrupted lists and changed frames falling back safely, a
            # power cut after every sector of a change and of a switch, every write inside its
            # region, the image one v0.37 reads; the DSP's directory checked every period:
            # never another project's sample, never one half sent
            if "smp_pl_on" in lay:
                pl_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                          "--build", bdir, "--snapshot", snap, "--steps", f"link16:{syms}:pools",
                          "--png-dir", work / "pools"]

                def pl_body(tdir):
                    rc, out = run("pools", pl_cmd, logs, env=EMU_ENV, trace=tdir)
                    res = work / "pools" / "link16_pools.json"
                    why, good = out[-800:], False
                    if rc == 0 and res.exists():
                        r = json.loads(res.read_text())
                        facts = r.get("facts", {})
                        good = bool(r.get("ok")) and len(facts) >= 16 and all(facts.values())
                        why = json.dumps({k: v for k, v in facts.items() if not v})[:800] or out[-800:]
                    return good, ("per-project pools: LOAD / NEW / SAVE AS through the OS's own code, each project "
                                  "its own slots, old projects today's pool, lists kept across a power cycle, a corrupted "
                                  "list its previous copy, changed frames silent, a power cut after every sector safe, "
                                  "every write in its region, the DSP never another project's sample" if good else why)
                later("pools", "per-project pools (ColdFire)", "per-project pools (ColdFire)",
                      [pl_cmd, sorted(EMU_ENV.items())], pl_body)

            # 6q. v0.65 (docs/banks.md; scripts/emu_banks.py): banks B..D's pages loaded with the image
            # and played by the DSP's own rule; the list's rows through the banks; an edit and a
            # LOAD TO PROJECT into bank B on the +Drive, the DSP and the header; a power cycle.
            # Controls: the header's word for B wrong (B empty), an old recording where the pages go
            # (banks off, nothing written or sent there)
            if "smp_bank_live" in lay:
                bk_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                          "--build", bdir, "--snapshot", snap, "--steps", f"link16:{syms}:banks",
                          "--png-dir", work / "banks"]

                def bk_body(tdir):
                    rc, out = run("banks", bk_cmd, logs, env=EMU_ENV, trace=tdir)
                    res = work / "banks" / "link16_banks.json"
                    why, good = out[-800:], False
                    if rc == 0 and res.exists():
                        r = json.loads(res.read_text())
                        facts = r.get("facts", {})
                        good = bool(r.get("ok")) and len(facts) == 10 and all(facts.values())
                        why = json.dumps({k: v for k, v in facts.items() if not v})[:800] or out[-800:]
                    return good, ("banks B..D: B005 plays from B's page, A005 does not, C and D empty; rows "
                                  "A127 > B001; an edit and a LOAD TO PROJECT into bank B on the +Drive, the DSP "
                                  "and the header; a power cycle; controls: a wrong header word (B empty), a "
                                  "recording where the pages go (off, nothing written)" if good else why)
                later("banks", "PROJECT RAM banks B..D: loaded, played, edited, LOAD TO PROJECT, controls (ColdFire)",
                      "PROJECT RAM banks (ColdFire)", [bk_cmd, sorted(EMU_ENV.items())], bk_body)

            # 6e. v0.39: ERASE MOD DATA (csrc/sampler/erase.c, docs/erase-mod-data.md;
            # scripts/emu_erase.py): the key path (+DRIVE, RIGHT, two questions; NO at either and
            # LEFT erase nothing), link command 28 (a wrong word refused), on a Python +Drive that
            # logs every eMMC command: TRIM only inside the four regions, covering each exactly,
            # headers first, never a write from the first TRIM on; the stock store, the factory
            # buffer and the gaps byte-identical; every region's sector read back erased (0x00
            # and 0xFF cards); a card that keeps a sector and a TRIM error fail at their sector;
            # a power-on after a cut at seven points boots with the pool empty, writing only in
            # its regions, and after the whole erase exactly as on a +Drive never written
            if "smp_er_state" in lay:
                er_js = work / "erase.json"
                er_cmd = [a.venv, "-u", "scripts/emu_erase.py", "--build", bdir, "--snapshot", snap,
                          "--scenario", "all", "--json", er_js, "--png-dir", work / "erase"]

                def er_body(tdir):
                    rc, out = run("erase", er_cmd, logs, env=EMU_ENV, trace=tdir)
                    why, good = out[-800:], False
                    if rc == 0 and er_js.exists():
                        r = json.loads(er_js.read_text())
                        checks = r.get("checks", {})
                        good = bool(r.get("ok")) and len(checks) >= 35 and all(c["ok"] for c in checks.values())
                        why = json.dumps({k: c for k, c in checks.items() if not c["ok"]})[:800] or out[-800:]
                        if good:
                            c = r["commands"]
                            why = (f"ERASE MOD DATA: NO at each question and LEFT erase nothing; three YES: "
                                   f"{c['trims']} TRIM calls (CMD35/36/38), only in the four regions and "
                                   f"covering them exactly, headers first, no write after the first; stock areas "
                                   f"and gaps byte-identical, every region erased and verified ({r['reads']} reads); "
                                   f"link 28 likewise (0xFF card); a kept sector and a TRIM error fail at their "
                                   f"sector; {len(r['boot'])} power-ons after cuts boot empty, the whole erase as a "
                                   f"fresh install; {len(checks)} checks")
                    return good, why
                later("erase", "ERASE MOD DATA (ColdFire)", "ERASE MOD DATA (ColdFire)",
                      [er_cmd, sorted(EMU_ENV.items())], er_body)

        # 6c. the RECORDER screen (v0.22): FUNC+VOICE opens it over any page, its knobs
        # change the recorder and never the track's sound, NO closes it, and the UI keeps
        # drawing throughout (scripts/emu_waverider_menu.py, keys and knob as the panel)
        if "rec_overlay" in lay:
            ov, src = hex(lay["rec_overlay"]), hex(lay["rec_src"])
            # v0.59: then C (MON) on and off, each time the next command's channel word read
            mon, sch = hex(lay["rec_mon"]), hex(lay["rec_sent_chan"])
            steps = (f"wait:5,png:p0,mem:{ov}:4,press:17,wait:3,tap:49,wait:3,release:17,"
                     f"wait:30,mem:{ov}:4,png:a1,spin:0:3,wait:5,mem:{src}:4,spin:0:9,wait:5,mem:{src}:4,png:a2,"
                     f"spin:2:3,wait:10,mem:{mon}:4,mem:{sch}:4,png:m1,spin:2:-3,wait:10,mem:{mon}:4,mem:{sch}:4,no,"
                     f"wait:30,mem:{ov}:4,png:a3,wait:5,png:a4")
            js = work / "recorder.json"
            rec_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                                       "--build", bdir, "--snapshot", snap, "--steps", steps,
                                       "--png-dir", work / "recorder", "--json", js]

            def rec_body(tdir):
                rc, out = run("recorder", rec_cmd, logs, env=EMU_ENV, trace=tdir)
                why = out[-800:]
                good = False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    m = r["memory"]
                    seen = [int(m[k], 16) for k in (ov, f"{ov}@1", f"{ov}@8")]
                    srcs = [int(m[k], 16) for k in (src, f"{src}@3")]     # v0.41: 3 detents, then 9 more
                    mons = [int(m[k], 16) for k in (mon, f"{mon}@6")]      # v0.59: C on, then off
                    chans = [int(m[k], 16) >> 30 & 1 for k in (sch, f"{sch}@7")]   # MON's bit in the next command
                    shots = [pathlib.Path(r["screens"][n]).read_bytes() for n in ("p0", "a2", "a4", "m1")]
                    good = (seen == [0, 1, 0] and srcs == [0, 3] and mons == [1, 0] and chans == [1, 0]
                            and not r["setter_writes"] and r["screen_frames"] > 0
                            and shots[1] != shots[0] and shots[1] != shots[2] and shots[3] != shots[1])
                    why = (f"overlay {seen}, src {srcs}, MON {mons}, its bit sent {chans}, setter writes "
                           f"{len(r['setter_writes'])}, frames {r['screen_frames']}")
                return good, ("FUNC+VOICE opens it, knob A moves SRC four detents a choice (3: none, 12: three; v0.41) with no write to the sound, "
                 "C turns MON on and off, the next command carrying it (v0.59), NO closes it, "
                 "the screen drawn throughout"
                              if good else why)
            later("recorder", "recorder screen (ColdFire)", "recorder screen (ColdFire)", [rec_cmd, sorted(EMU_ENV.items())], rec_body)

        # 6d. after a recording (v0.22; v0.25 as the DT2's): SAVING/NORMALIZING (phase 4) on to
        # TRIM once saved; TRIM's ends move (E, H); FUNC + YES plays the preview while held
        # (a command each way, FUNC's release seen); YES on to FILE NAME (spelt by knob and
        # arrows; FUNC + YES inserts, FUNC + NO deletes), YES on to ASSIGN, a [TRIG] key
        # makes track 3 ONESHOT playing the slot (stock's MACHINE SEL commit and setValue)
        # v0.40: the preview's playhead (the owner: it never moved): held, the frame counter
        # moved on 150 twice (6,400 audio frames, as the audio interrupt would count them), the column drawn moves right each time and the
        # screen with it; let go, none (trim_head_x -1, the screen changed again)
        if "rec_phase" in lay and "rec_pv_on" in lay:
            g = {k: hex(lay.get(k, 0)) for k in ("rec_overlay", "rec_phase", "trim_slot", "trim_n", "trim_s",
                                                  "trim_e", "nm_text", "rec_pv_on", "smp_func_held", "smp_cmds",
                                                  "smp_saved", "trim_head_x", "sn_opens", "sn_results")}
            kit = 0x4210C08C                    # the snapshot's live kit ([0x800052a0])
            snd = hex(kit + 52 + 1163 * 2)      # track 3's sound
            steps = (f"wait:3,mem:0x800052a0:4,mem:{snd}:256,poke:{g['trim_slot']}:00000004,"
                     f"poke:{g['trim_n']}:00017700,poke:{g['trim_s']}:00000000,poke:{g['trim_e']}:00017700,"
                     f"poke:{g['smp_saved']}:00000000,poke:{g['rec_overlay']}:00000001,"
                     f"poke:{g['rec_phase']}:00000004,wait:10,mem:{g['rec_phase']}:4,"
                     f"poke:{g['smp_saved']}:00000001,wait:10,mem:{g['rec_phase']}:4,png:t1,spin:4:5,wait:5,"
                     f"mem:{g['trim_s']}:4,spin:7:-3,wait:5,mem:{g['trim_e']}:4,png:t2,spin:5:2,wait:5,png:tz,"
                     f"mem:{g['smp_cmds']}:4,"
                     f"press:17,wait:2,press:10,wait:3,mem:{g['rec_pv_on']}:4,mem:{g['smp_cmds']}:4,"
                     f"mem:{g['trim_head_x']}:4,png:p0,addl:0x4058e8d4:150,wait:3,mem:{g['trim_head_x']}:4,png:p1,"
                     f"addl:0x4058e8d4:150,wait:3,mem:{g['trim_head_x']}:4,png:p2,"
                     f"release:10,wait:3,release:17,wait:3,mem:{g['rec_pv_on']}:4,mem:{g['smp_func_held']}:4,"
                     f"mem:{g['smp_cmds']}:4,mem:{g['trim_head_x']}:4,png:pr,yes,wait:10,mem:{g['rec_phase']}:4,png:n0,"
                     # v0.54: FILE NAME is the DN2's own NAME screen (NameView, docs/name-screen.md),
                     # spelt with its own keys: UP gives A, RIGHT, UP twice gives B
                     f"mem:{g['sn_opens']}:4,up,wait:5,right,wait:5,up,wait:5,up,wait:5,"
                     f"png:n1,yes,wait:10,mem:{g['rec_phase']}:4,mem:{g['sn_results']}:4,mem:{g['nm_text']}:8,png:a1,tap:27,"
                     f"wait:20,mem:{g['rec_phase']}:4,mem:{snd}:256,png:r1,mem:{lay['trim_zoom']:#x}:4")
            js = work / "recflow.json"
            flow_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                                            "--build", bdir, "--snapshot", snap, "--steps", steps,
                                            "--png-dir", work / "recflow", "--json", js]

            # the harness keys a repeated read of an address by its place among all reads
            # (emu_waverider_menu.py's mem:): the n-th read of VA, worked out from the steps
            reads = [st.split(":")[1] for st in steps.split(",") if st.startswith("mem:")]

            def nth(va, n):
                k = [i for i, x in enumerate(reads) if x == va][n]
                return va if not n else f"{va}@{k}"

            def flow_body(tdir):
                rc, out = run("recorder flow", flow_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    m = r["memory"]
                    ph, cm, pv = g["rec_phase"], g["smp_cmds"], g["rec_pv_on"]
                    phases = [int(m[nth(ph, k)], 16) for k in range(5)]
                    cmds = [int(m[nth(cm, k)], 16) for k in range(3)]
                    before, after = bytes.fromhex(m[snd]), bytes.fromhex(m[nth(snd, 1)])
                    s0, e0 = int(m[g["trim_s"]], 16), int(m[g["trim_e"]], 16)
                    name = bytes.fromhex(m[g["nm_text"]])[:4]
                    nshot = {k: pathlib.Path(r["screens"][k]).read_bytes() for k in ("pr", "n0", "n1")}
                    hx = g["trim_head_x"]
                    heads = [struct.unpack(">i", bytes.fromhex(m[nth(hx, k)]))[0] for k in range(4)] \
                        if "trim_head_x" in lay else None
                    shot = {k: pathlib.Path(r["screens"][k]).read_bytes() for k in ("p0", "p1", "p2", "pr")}
                    facts = {"kit": m["0x800052a0"] == f"{A(kit):08x}",
                             "phases (v0.54: FILE NAME is the stock NAME screen, phase 5)": phases == [4, 1, 5, 3, 0],
                             "trim": 0 < s0 < e0 < 0x17700,
                             "preview": int(m[pv], 16) == 1 and int(m[nth(pv, 1)], 16) == 0
                             and cmds[1] == cmds[0] + 1 and cmds[2] == cmds[1] + 1
                             and int(m[g["smp_func_held"]], 16) == 0,
                             "v0.40: the preview's playhead moves with it (held: drawn, further on each "
                             "time, the screen changing) and is gone once let go":
                             heads is not None and 4 <= heads[0] < heads[1] < heads[2] <= 123 and heads[3] == -1
                             and shot["p0"] != shot["p1"] != shot["p2"] != shot["pr"],
                             "v0.54: YES on TRIM opens the stock NAME screen (once), drawn, and its keys spell "
                             "the name (UP, RIGHT, UP UP: AB); its YES names the recording and goes on to ASSIGN":
                             int(m[g["sn_opens"]], 16) == 1 and int(m[g["sn_results"]], 16) == 1
                             and name == b"AB\0\0" and nshot["n0"] != nshot["pr"] and nshot["n1"] != nshot["n0"],
                             "oneshot": before[0xDE] != 8 and after[0xDE] == 8,
                             "samp": after[0x6A] == 5,
                             "frames": r["screen_frames"] > 0,
                             "v0.33: F zooms TRIM (drawn)": int(m[f"{lay['trim_zoom']:#x}"], 16) >= 1
                             and pathlib.Path(r["screens"]["tz"]).read_bytes() != pathlib.Path(r["screens"]["t2"]).read_bytes()}
                    good = all(facts.values())
                    why = str(facts) + f" phases {phases} cmds {cmds} name {name} heads {heads}"
                return good, ("SAVING on to TRIM; TRIM's ends move; FUNC + YES previews while held, its playhead "
                              f"moving (columns {heads[:3]}), gone at release; YES on to "
                              "FILE NAME, the stock NAME screen (spelt AB with its keys), YES on to ASSIGN, "
                              "a [TRIG] key makes track 3 ONESHOT on the slot" if good else why)
            later("recflow", "recorder flow (ColdFire)", "recorder flow (ColdFire)", [flow_cmd, sorted(EMU_ENV.items())], flow_body)

            # v1.21 (audit F91): rec.c's own answer to a save. Failed (-1): the RECORDER again, NOT SAVED said once, nothing left to
            # copy. Then, its control, the same screen with a good save (1): TRIM, nothing said, the take still to be named; and
            # closed there (FUNC + VOICE's rec_combo sets PH_REC: poked), the take is queued for RECORDED without a FILE NAME
            if "rec_not_saved" in lay:
                rf = {k: hex(lay[k]) for k in ("rec_overlay", "rec_phase", "trim_slot", "trim_n", "smp_saved", "rec_store_due",
                                               "rec_not_saved")}
                rf_steps = (f"wait:3,poke:{rf['trim_slot']}:00000004,poke:{rf['trim_n']}:00017700,poke:{rf['smp_saved']}:00000000,"
                            f"poke:{rf['rec_store_due']}:00000004,poke:{rf['rec_overlay']}:00000001,poke:{rf['rec_phase']}:00000004,"
                            f"wait:10,mem:{rf['rec_phase']}:4,mem:{rf['rec_not_saved']}:4,poke:{rf['smp_saved']}:ffffffff,wait:10,"
                            f"png:f1,mem:{rf['rec_phase']}:4,mem:{rf['rec_not_saved']}:4,mem:{rf['rec_store_due']}:4,"
                            f"poke:{rf['smp_saved']}:00000000,poke:{rf['rec_store_due']}:00000004,poke:{rf['rec_phase']}:00000004,"
                            f"wait:10,poke:{rf['smp_saved']}:00000001,wait:10,png:f2,mem:{rf['rec_phase']}:4,"
                            f"mem:{rf['rec_not_saved']}:4,mem:{rf['rec_store_due']}:4,poke:{rf['rec_phase']}:00000000,wait:10,"
                            f"mem:{rf['rec_store_due']}:4")
                rf_js = work / "recfail.json"
                rf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir, "--snapshot", snap,
                          "--steps", rf_steps, "--png-dir", work / "recfail", "--json", rf_js]
                rf_reads = [st.split(":")[1] for st in rf_steps.split(",") if st.startswith("mem:")]

                def rf_body(tdir):
                    rc, out = run("recorder failed save", rf_cmd, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not rf_js.exists():
                        return False, out[-800:]
                    m = json.loads(rf_js.read_text())["memory"]

                    def at(name):
                        ks = [i for i, x in enumerate(rf_reads) if x == rf[name]]
                        return [int(m[rf[name] if not n else f"{rf[name]}@{i}"], 16) for n, i in enumerate(ks)]
                    ph, said, due = at("rec_phase"), at("rec_not_saved"), at("rec_store_due")
                    none = 0xFFFFFFFF
                    good = ph == [4, 0, 1] and said == [0, 1, 1] and due == [none, 4, none]
                    return good, ("a failed save goes back to the RECORDER, NOT SAVED said once, nothing to copy; a good one on to "
                                  "TRIM; closed before FILE NAME, the take is still queued for RECORDED" if good
                                  else f"phases {ph} (4, 0, 1), said {said} (0, 1, 1), waiting {due} (-1, 4, -1)")
                later("recfail", "recorder: a save that fails (ColdFire)", "recorder: a save that fails (ColdFire)",
                      [rf_cmd, sorted(EMU_ENV.items())], rf_body)

        # 6d2. v0.54: the stock NAME screen (docs/name-screen.md). After TRIM's YES the DN2's
        # own NameView is up (phase 5, opened once, drawn); its NO closes it without a name:
        # the recording keeps the one it has and goes on to ASSIGN (phase 3, no result). The
        # negative control: the same keys with the main screen's view pointer (SN_MAIN_VIEW)
        # cleared, which leaves our own naming screen in use (phase 2, nothing opened): the
        # fallback, and proof the facts above see the stock screen and not ours.
        if "sn_opens" in lay and "rec_phase" in lay:
            g2 = {k: hex(lay[k]) for k in ("rec_overlay", "rec_phase", "trim_slot", "trim_n", "trim_s",
                                           "trim_e", "smp_saved", "sn_opens", "sn_results")}
            pre = (f"wait:3,poke:{g2['trim_slot']}:00000004,poke:{g2['trim_n']}:00017700,"
                   f"poke:{g2['trim_s']}:00000000,poke:{g2['trim_e']}:00017700,poke:{g2['smp_saved']}:00000000,"
                   f"poke:{g2['rec_overlay']}:00000001,poke:{g2['rec_phase']}:00000004,wait:10,"
                   f"poke:{g2['smp_saved']}:00000001,wait:10,png:t0,")
            tail = (f"yes,wait:10,mem:{g2['rec_phase']}:4,mem:{g2['sn_opens']}:4,png:s0,no,wait:10,"
                    f"mem:{g2['rec_phase']}:4,mem:{g2['sn_results']}:4,png:s1")
            sn_runs = {}
            for kind, extra in (("stock", ""), ("control", "poke:0x44647980:00000000,")):
                js_ = work / f"stockname_{kind}.json"
                sn_runs[kind] = (js_, [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                                       "--build", bdir, "--snapshot", snap, "--steps", pre + extra + tail,
                                       "--png-dir", work / f"stockname_{kind}", "--json", js_])

            def sn_body(tdir):
                seen = {}
                for kind, (js_, cmd) in sn_runs.items():
                    rc, out = run(f"stock name {kind}", cmd, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not js_.exists():
                        return False, f"{kind}: " + out[-600:]
                    r = json.loads(js_.read_text())
                    m = r["memory"]
                    ph = g2["rec_phase"]
                    seen[kind] = {"phase_up": int(m[ph], 16), "opens": int(m[g2["sn_opens"]], 16),
                                  "phase_after": int(m[f"{ph}@2"], 16), "results": int(m[g2["sn_results"]], 16),
                                  "drawn": pathlib.Path(r["screens"]["s0"]).read_bytes()
                                  != pathlib.Path(r["screens"]["t0"]).read_bytes(),
                                  "faults": [f for f in r.get("fault_reports", [])]}
                st, ct = seen["stock"], seen["control"]
                facts = {"YES on TRIM: the stock NAME screen up (phase 5), opened once, drawn":
                         st["phase_up"] == 5 and st["opens"] == 1 and st["drawn"],
                         "its NO: closed without a name, on to ASSIGN (phase 3), no result":
                         st["phase_after"] == 3 and st["results"] == 0,
                         "no fault report": not st["faults"] and not ct["faults"],
                         "negative control (no main screen view): our own naming screen (phase 2), "
                         "nothing opened; its NO on to ASSIGN too":
                         ct["phase_up"] == 2 and ct["opens"] == 0 and ct["phase_after"] == 3}
                good = all(facts.values())
                return good, ("the stock NAME screen opens on TRIM's YES and its NO leaves the name, "
                              "on to ASSIGN; with no main view our own screen stands in (control)"
                              if good else f"{facts} {json.dumps({k: {x: y for x, y in v.items() if x != 'faults'} for k, v in seen.items()})}")
            later("stockname", "stock NAME screen: NO, and its fallback (ColdFire)",
                  "stock NAME screen: NO, and its fallback (ColdFire)",
                  [c for _j, c in sn_runs.values()] + [sorted(EMU_ENV.items())], sn_body)

        # 6e. v0.23, SLICE: its menus drawn over the page (the menu, the grid dialog, the
        # editor with a slice table), the editor's keys and knobs moving the picked slice;
        # and in KEYBOARD mode on a SLICE track (SLCE NOTE) each key plays its own note's slice,
        # as the DT2 (v0.48; v0.26..v0.47 ranked the keys' notes): trig 9 C, 10 D, 2 C#
        if "slc_state" in lay:
            import struct as _st                # noqa: PLC0415
            g = {k: hex(lay[k]) for k in ("slc_state", "slc_nfr", "slc_ns", "slc_cur", "slc_sl")}
            from dnfw.sampler import machines as SMx    # noqa: PLC0415
            hires = hex(SMx.MIRROR + 0x78000)
            pat = bytes((k * 37) % 200 for k in range(1024)).hex()
            tb = _st.pack(">9I", 0, 30000, 0, 36000, 70000, 40000, 72000, 140000, 72000).hex()
            kit = 0x4210C08C
            pk = ",".join(f"poke:{kit + 52 + 1163 * t + 0xDE:#x}:0d,poke:{kit + 52 + 1163 * t + 108:#x}:0000"
                          for t in range(16))
            # v0.42: the menus poked over the SLICE track's page itself (slice.c closes a menu whose
            # page the screen does not draw: NiKo's GRID report), not over the snapshot's page
            steps = (f"wait:2,{pk},tap:2,wait:10,png:p0,poke:{g['slc_state']}:00000001,wait:6,png:m,"
                     f"poke:{g['slc_state']}:00000002,wait:6,png:g,"
                     f"poke:{hires}:{pat},poke:{g['slc_nfr']}:00023280,poke:{g['slc_ns']}:00000003,"
                     f"poke:{g['slc_cur']}:00000000,poke:{g['slc_sl']}:{tb},poke:{g['slc_state']}:00000004,"
                     f"wait:6,png:e1,right,wait:5,spin:4:6,wait:5,png:e2,mem:{g['slc_cur']}:4,"
                     f"mem:{g['slc_sl']}:36,"
                     # v0.26: FUNC + RIGHT splits the picked slice in two, FUNC + LEFT removes it
                     f"press:17,wait:2,right,wait:3,release:17,wait:3,mem:{g['slc_ns']}:4,mem:{g['slc_sl']}:48,"
                     f"press:17,wait:2,left,wait:3,release:17,wait:3,mem:{g['slc_ns']}:4,"
                     # v0.27: FUNC held, E moves the start at its normal step (FUNC + YES's preview between moves)
                     f"mem:{g['slc_cur']}:4,mem:{g['slc_sl']}:36,press:17,wait:2,spin:4:3,wait:5,release:17,wait:3,"
                     f"mem:{g['slc_sl']}:36,"
                     f"no,wait:6,mem:{g['slc_state']}:4,"
                     # v0.33: YES on the SLICE track's page answers (the menu, or NO SAMPLE ON
                     # SAMP) after MACHINE SEL (FUNC + SRC, NO: its keys' releases never reach the
                     # mod, so SRC stayed "held" and every YES went to stock: the owner's dead
                     # SLICE/GRID menus, reproduced) and a FUNC combo on the page (FUNC + LEFT)
                     f"{pk},tap:2,wait:10,func-src,wait:20,no,wait:10,png:y0,press:17,wait:2,left,wait:3,release:17,wait:6,yes,wait:8,png:y1,"
                     f"no,wait:6,"
                     # v1.22: TEMPO + YES on the SLICE page is stock's (slc_open_track is written when our menu is asked for),
                     # a plain YES after it ours again (v1.21-t1 fails the first)
                     + (f"{pk},tap:2,wait:10,poke:{lay['slc_open_track']:#x}:ffffffff,press:9,wait:3,yes,wait:4,release:9,wait:6,"
                        f"mem:{lay['slc_open_track']:#x}:4,no,wait:6,tap:2,wait:10,yes,wait:6,mem:{lay['slc_open_track']:#x}:4,no,wait:6,"
                        if "slc_open_track" in lay else "") +
                     f"tap:18,wait:6,press:33,wait:6,release:33,wait:6,press:34,wait:6,release:34,wait:6,"
                     f"press:26,wait:6,release:26,wait:6")
            js = work / "slice.json"
            slc_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                                          "--build", bdir, "--snapshot", snap, "--steps", steps,
                                          "--regs-at", "0x400576ca",
                                          "--png-dir", work / "slice", "--json", js]

            # v0.40 (a user: "sometimes EDIT SLICE POINTS or CREATE SLICE GRID returns CANNOT
            # READ IT"): the menus opened again and again, TR.DET OFF and ON, after CLEAR SLICE
            # GRID and not, while other link work is in flight (the loader, TRIM's read of another
            # slot, LOAD TO PROJECT, a preview, refused chunk reads, a take saving and
            # normalising into the slot, a project switch): each must reach the editor with the
            # slot's waveform and its grid kept; and the editor's LINKED points (the DT2's, knob
            # A): START moves the previous END, END the next START, bounded; UNLINKED as before
            # (emu_waverider_menu.py's link16 scenario slicebusy, the +Drive and DSP played)
            busy_cmd = None
            if "slc_linked" in lay:
                bsyms = work / "slicebusy_syms.json"
                bsyms.write_text(json.dumps({k: v for k, v in lay.items() if k.startswith(("smp_", "slc_")) or k == "wr_draws"}))
                busy_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT,
                            "--build", bdir, "--snapshot", snap, "--steps", f"link16:{bsyms}:slicebusy",
                            "--png-dir", work / "slicebusy"]

            def slc_body(tdir):
                rc, out = run("slice menus", slc_cmd, logs, env=EMU_ENV, trace=tdir)
                busy_ok, busy_why = True, ""
                if busy_cmd:
                    brc, bout = run("slice busy", busy_cmd, logs, env=EMU_ENV, trace=tdir)
                    busy_ok = brc == 0 and re.findall(r"link16 slicebusy: .*\"ok\": (true|false)", bout) == ["true"]
                    busy_why = "" if busy_ok else " slicebusy: " + bout[-1500:]
                why, good = out[-800:] + busy_why, False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    m = r["memory"]
                    shots = {n: pathlib.Path(r["screens"][n]).read_bytes() for n in ("p0", "m", "g", "e1", "e2", "y0", "y1")}
                    table = list(_st.unpack(">9I", bytes.fromhex(m[g["slc_sl"]])))
                    notes = [int(x["D4"], 16) for x in r["regs_at"].get("0x400576ca", [])]
                    split = list(_st.unpack(">12I", bytes.fromhex(m[f"{g['slc_sl']}@3"])))
                    facts = {"drawn": len({shots[n] for n in ("p0", "m", "g", "e1", "e2")}) >= 4,
                             "v0.33: YES after FUNC + LEFT answers on a SLICE page": shots["y0"] != shots["y1"],
                             "picked": int(m[g["slc_cur"]], 16) == 1,
                             **({"v1.22: TEMPO + YES is stock's": int(m[f"{lay['slc_open_track']:#x}"], 16) == 0xFFFFFFFF,
                                 "v1.22: a plain YES after it is ours": int(next(v for k, v in m.items() if k.startswith(f"{lay['slc_open_track']:#x}@")), 16) < 16}
                                if "slc_open_track" in lay else {}),
                             "start moved": table[3] > 36000 and table[:3] == [0, 30000, 0],
                             # slice 2 (start s, end 70000) split at its middle: s..mid, mid..70000
                             "split": int(m[g["slc_ns"]], 16) == 4 and split[3] == table[3]
                             and split[6] == split[3] + (70000 - split[3]) // 2 == split[4]
                             and split[7] == 70000
                             and split[9:12] == [72000, 140000, 72000],   # slice 3, as it was
                             "removed": int(m[f"{g['slc_ns']}@4"], 16) == 3,
                             "FUNC + E: the normal step": (lambda c, a, b: b[3 * c] - a[3 * c] >= 3 * (0x23280 // 128))(
                                 int(m[f"{g['slc_cur']}@5"], 16),
                                 _st.unpack(">9I", bytes.fromhex(m[f"{g['slc_sl']}@6"])),
                                 _st.unpack(">9I", bytes.fromhex(m[f"{g['slc_sl']}@7"]))),
                             "closed": int(m[g["slc_state"]], 16) == 0,
                             # v0.48 (the owner: the DT2's stock behaviour): each key its own
                             # note, the DSP the slice (note - C1) wrapped. The notes are
                             # stock's: the same snapshot, keys (trig 9, 10, 2) and call site
                             # on stock OS 1.11 give 60, 63, 75 (its project's KEYBOARD is a
                             # scale, not chromatic; measured 2026-11-10)
                             "slice notes": notes == [60, 63, 75]}
                    good = all(facts.values()) and busy_ok
                    why = str(facts) + f" notes {notes}" + busy_why
                return good, ("menu, grid dialog and editor drawn; RIGHT picks slice 2, E moves its start, NO "
                 "closes; FUNC + RIGHT splits slice 2, FUNC + LEFT removes it; FUNC + E moves at the normal step; KEYBOARD on a SLICE track: each key its own note, stock's (trig 9, 10, 2: 60, 63, 75, as stock OS 1.11 gives), the slice that note's, as the DT2's"
                              + ("; v0.40: EDIT SLICE POINTS and CREATE SLICE GRID (TR.DET OFF, ON, after CLEAR) reach the "
                                 "editor every time while the loader, TRIM's read, LOAD TO PROJECT, a preview, refused reads, "
                                 "a take saving and normalising, a project switch are in flight; LINKED START/END move the "
                                 "neighbour, bounded; UNLINKED as before" if busy_cmd else "")
                              if good else why)
            later("slice", "SLICE menus and SLICES keys (ColdFire)", "SLICE menus and SLICES keys (ColdFire)", [slc_cmd, busy_cmd, sorted(EMU_ENV.items())], slc_body)

        # 6f2. v0.90 (the owner, 2026-12-06: the slice keys "sequentially (and across pages)" with
        # KEYBOARD folded in C chromatic): emu_slices_fold.py calls slc_keynotes against stock's
        # KEYNOTES: GRID 4..64 and SLICE 5, 7, 40 slices in order, pages by octave, none past the
        # last; every other state (NORMAL, another scale, root D, SLCE at a slice, no slices, FM,
        # ONESHOT) byte for byte stock's notes
        if "slc_fold_n" in lay:
            fsyms = work / "slices_fold_syms.json"
            fsyms.write_text(json.dumps({k: lay[k] for k in ("slc_keynotes", "slc_fold_n", "slc_sl", "smp_dir_ok")}))
            fold_cmd = [a.venv, "-u", "scripts/emu_slices_fold.py", "--root", ROOT, "--build", bdir,
                        "--snapshot", snap, "--syms", fsyms, "--work", work / "slices_fold",
                        "--python", a.venv]

            def fold_body(tdir):
                rc, out = run("slices fold", fold_cmd, logs, env=EMU_ENV, trace=tdir)
                good = rc == 0 and re.findall(r'slices-fold: \{"ok": (true|false)', out) == ["true"]
                return good, ("[TRIG] k is slice k (+16 an octave, none past the last) when folded in C "
                              "chromatic; every other state stock's notes" if good else out[-1500:])
            later("slices-fold", "slice keys in order, KEYBOARD folded in C chromatic (ColdFire)",
                  "slice keys in order, KEYBOARD folded in C chromatic (ColdFire)",
                  [fold_cmd, sorted(EMU_ENV.items())], fold_body)

        # 6g. v0.25, GRID's ALLOCATE SLICE (YES on a GRID track's page): trigs placed on steps
        # 1, 3, 5 in GRID RECORDING; CREATE LINEAR LOCKS locks slices 1, 2, 3 on them (the
        # stock's own lock calls, read back through its GET); RANDOM twice, then NO exits with
        # RANDOM's locks kept (v0.60, impbox: as the DT2; NO used to put the linear ones back)
        if "slc_alloc_n" in lay:
            from dnfw.sampler import machines as SMx    # noqa: PLC0415
            sid = SMx.SLICE_REC
            kit = 0x4210C08C
            get = ",".join(f"call:0x40037c52:0:{sid}:{k},wait:2" for k in (0, 2, 4))
            steps = (f"wait:3,poke:{kit + 52 + 0xDE:#x}:0c,wait:4,tap:2,wait:6,tap:19,wait:6,tap:25,wait:4,"
                     f"tap:27,wait:4,tap:29,wait:4,tap:19,wait:6,yes,wait:6,png:m,yes,wait:6,"
                     f"mem:{lay['slc_alloc_n']:#x}:4,{get},yes,wait:6,down,wait:3,yes,wait:6,yes,wait:6,{get},"
                     f"no,wait:6,mem:{lay['slc_state']:#x}:4,{get}")
            # v0.42 (NiKo, v0.40): CREATE RANDOM LOCKS stays open after its YES; another track
            # (TRACK + [TRIG 2]) must close it, YES there must not open it again, and back on the
            # GRID track YES opens it, a page key (tap 5) closes it, YES there not again
            letgo = "slc_letgo" in lay
            if letgo:
                st_, lg_ = f"{lay['slc_state']:#x}", f"{lay['slc_letgo']:#x}"
                steps += (f",yes,wait:6,down,wait:3,yes,wait:6,mem:{st_}:4,"
                          f"press:16,wait:2,press:26,wait:3,release:26,wait:2,release:16,wait:10,"
                          f"mem:0x42431a6c:1,mem:{st_}:4,mem:{lg_}:4,png:t2,yes,wait:8,mem:{st_}:4,png:t2y,no,wait:6,yes,wait:8,mem:{st_}:4,no,wait:6,"
                          f"press:16,wait:2,press:25,wait:3,release:25,wait:2,release:16,wait:10,"
                          f"yes,wait:6,mem:{st_}:4,tap:5,wait:10,mem:{st_}:4,yes,wait:8,mem:{st_}:4,png:p5y,"
                          f"no,wait:4,tap:2,wait:8")
            js = work / "alloc.json"
            al_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", steps, "--png-dir", work / "alloc", "--json", js]

            def al_body(tdir):
                rc, out = run("grid allocate", al_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    m = r["memory"]
                    d0 = [c["d0"] for c in r["direct_calls"]]
                    sts = [int(v, 16) for k, v in m.items() if k.split("@")[0] == hex(lay["slc_state"])]
                    facts = {"three trigs locked": int(m[hex(lay["slc_alloc_n"])], 16) == 3,
                             "linear: slices 1, 2, 3": d0[:3] == [512, 1024, 1536],
                             "closed": sts[:1] == [0],
                             # v0.60 (impbox): NO exits and keeps RANDOM's locks, as the DT2 does
                             "RANDOM changed the locks": d0[3:6] != [512, 1024, 1536],
                             "RANDOM's locks are slices": all(v % 512 == 0 and 512 <= v <= 63 * 512 for v in d0[3:6]),
                             "NO keeps RANDOM's locks": len(d0) >= 9 and d0[6:9] == d0[3:6]}
                    if letgo:
                        trk = [int(v, 16) for k, v in m.items() if k.split("@")[0] == "0x42431a6c"]
                        lgv = [int(v, 16) for k, v in m.items() if k.split("@")[0] == hex(lay["slc_letgo"])]
                        facts.update({"RANDOM stays open after YES": sts[1:2] == [5],
                                      "on track 2": trk == [1],
                                      "another track closes it": sts[2:3] == [0] and lgv[:1] >= [1],
                                      "YES on track 2 opens nothing": sts[3:4] == [0],
                                      "YES again on track 2 opens nothing": sts[4:5] == [0],
                                      "back: YES opens it": sts[5:6] == [5],
                                      "a page key closes it": sts[6:7] == [0],
                                      "YES off the page opens nothing": sts[7:8] == [0]})
                    good = all(facts.values())
                    why = str(facts) + f" {d0} states {sts}"
                return good, ("GRID's ALLOCATE SLICE: LINEAR locks slices 1..3 on three placed trigs; RANDOM "
                              "changes them and NO exits keeping them" + ("; v0.42: open RANDOM lets go on another track and on another "
                              "page, and YES there opens nothing" if letgo else "") if good else why)
            later("alloc", "GRID allocate slice locks (ColdFire)", "GRID allocate slice locks (ColdFire)", [al_cmd, sorted(EMU_ENV.items())], al_body)

        # 6f. v0.25: the sample pages' playhead (the DSP's positions, poked as the link would
        # leave them), the DT2-style sample list (it opens on SAMP's change; DOWN moves SAMP,
        # NO puts it back and closes it), the folder browser (FUNC + YES: a folder entered, a
        # sample picked sets SAMP and closes both), and modulation on SAMP moved through the
        # loaded slots (smp_mod_apply, called on the parameter mirror)
        if "smp_mod_apply" in lay:
            from dnfw.sampler import machines as SMx    # noqa: PLC0415
            M = SMx.MIRROR
            kit = 0x4210C08C
            snd0 = kit + 52
            samp0 = snd0 + 0x6A

            def samp_all(v):
                return [f"poke:{kit + 52 + 1163 * t + 0x6A:#x}:{v:02x}00" for t in range(16)]
            d = bytearray(0x1000)
            struct.pack_into("<II", d, 0, 0x31504D53, 4)
            for k, (fr, nm) in enumerate([(48000, "KICK"), (96000, "SHS_HAU"), (0, ""), (24000, "SNARE")]):
                if fr:
                    struct.pack_into("<IIfI", d, 8 + 16 * k, 0x84001000 + 0x40000 * k, fr, 1.0, 1)
                d[0x808 + 8 * k:0x808 + 8 * k + len(nm)] = nm.encode()
            ov = bytes((40 + (j * 7) % 150) for j in range(100))
            fb, sb = SMx.META_FOLDER_BYTES, SMx.META_SLOT_BYTES
            mt = bytearray(SMx.META_BYTES)
            struct.pack_into("<III", mt, 0, SMx.META_MAGIC, 1, 2)
            mt[12:22] = b"drum_loops"
            mt[12 + fb:12 + fb + 5] = b"loops"
            for k in range(128):
                mt[12 + SMx.META_FOLDERS * fb + sb * k] = 0xFF
            for k, f, nm in ((0, 0, "kick"), (1, 1, "shs_haunt_tape_56_drum_lo"), (3, 0xFF, "snare")):
                r0 = 12 + SMx.META_FOLDERS * fb + sb * k
                mt[r0] = f
                mt[r0 + 4:r0 + 4 + len(nm)] = nm.encode()
            cell = 0x800068E4 + 34 + 86
            mem = lambda va, n=4: f"mem:{va:#x}:{n}"          # noqa: E731
            st = ["wait:2"] + [f"poke:{kit + 52 + 1163 * t + 0xDE:#x}:08" for t in range(16)] + samp_all(2)
            st += [f"poke:{M:#x}:{d[:0xC10].hex()}"] + [f"poke:{M + 0x1000 + 100 * k:#x}:{ov.hex()}" for k in (0, 1, 3)]
            st += [f"poke:{M + 0x80000:#x}:{mt.hex()}", f"poke:{lay['smp_dir_ok']:#x}:00000001",
                   f"poke:{lay['smp_meta_ok']:#x}:00000001"]
            base = list(st)                     # (the pool as loaded: 6i starts from it too)
            st += ["wait:6", "tap:2", "wait:6", "png:p2", f"poke:{lay['smp_periods']:#x}:00000000",
                   f"poke:{lay['smp_pos_at']:#x}:00000000", f"poke:{lay['smp_pos']:#x}:" + "8000" * 16,
                   "wait:12", "png:ph1", f"poke:{lay['smp_pos']:#x}:" + "C000" * 16, "wait:36", "png:ph2"]
            # v0.40 (owner: "the slice machine's on-screen indicators are a little slow to catch
            # up"): the DSP's packets through smp_pos_in, two voices on the page's track (the
            # snapshot's table gives every voice to track 1, the active one): a note at 0x2000,
            # then a second at 0xA000 while the first still sounds -- the playhead is the NEWER
            # note's (v0.30..v0.39: the lower position's, the older note's until it ended);
            # then the first voice retriggered at 0xE000: that one. Each moved column is drawn by the
            # next UI pass after 40 frames (the emulator's frame counter moves only by addl);
            # a playhead that stays in its column asks for no redraw
            ph_new = "smp_pos_in" in lay
            ph_cmd, phjs = None, work / "playhead.json"
            if ph_new:                          # (a run of its own: the list's steps below are timed)
                F_ = "0x4058e8d4"
                pkt = 0x46A23000                 # (above the harness's call stack: SENTINEL + 0x2C00)
                per = f"{lay['smp_periods']:#x}"
                wd = f"{lay['wr_draws']:#x}"

                def packet(n, v0, v1):
                    return [f"poke:{per}:{n:08x}", f"poke:{pkt:#x}:{v0:04x}{v1:04x}" + "ffff" * 14,
                            f"call:{lay['smp_pos_in']:#x}:{pkt:#x}", f"addl:{F_}:40", "wait:3"]
                ps = base + ["wait:6", "tap:2", "wait:6", "png:v0", "mem:0x42431a6c:1"]
                for n, v0, v1, nm in ((100, 0x2000, 0xFFFF, "v1"), (101, 0x2100, 0xA000, "v2"),
                                      (102, 0x2108, 0xA008, "v3"), (103, 0xE000, 0xA010, "v4")):
                    ps += packet(n, v0, v1) + [f"call:{lay['smp_playhead']:#x}:0", f"png:{nm}", mem(lay["wr_draws"])]
                ph_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", ",".join(ps), "--png-dir", work / "playhead", "--json", phjs]
            st += ["tap:2", "wait:6"]
            # v0.27: SAMP set without a turn (TRACK + PLAY's clear, a load) leaves the list
            # closed; a turn of SAMP (encoder D) opens it
            # (the emulator's encoders do not move a stock page's value, so a turn is the stock
            # setter's own call of smp_quant on SAMP's slot, then the value it writes)
            def turn(v):                        # (and a redraw asked for, as the turn's own would)
                return [f"call:{lay['smp_quant']:#x}:sound0:{SMx.RECORDS[SMx.SAMP_REC][0]}:{v << 8:#x}",
                        f"poke:{samp0:#x}:{v:02x}00", f"poke:{lay['smp_overlay_dirty']:#x}:00000001"]
            st += samp_all(3) + [f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10", "png:l0",
                                 mem(lay["smp_lst_open"])]      # (redrawn: the change is seen, and opens nothing)
            st += samp_all(2) + ["wait:10"] + turn(4) + ["wait:10", "png:l1", mem(lay["smp_lst_open"]), "down",
                                 "wait:8", "png:l2", mem(samp0, 2), "no", "wait:8", "png:l3", mem(samp0, 2),
                                 mem(lay["smp_lst_open"])]
            st += samp_all(2) + ["wait:10"] + turn(3) + ["wait:10", "png:l4", "press:17", "wait:2", "yes", "wait:2", "release:17",
                                 "wait:8", "yes", "wait:6", "png:b1", mem(lay["smp_fb_open"]), "yes", "wait:8", "png:b2",
                                 mem(lay["smp_fb_folder"]), "down", "wait:2", "yes", "wait:8", "png:b3t",
                                 mem(samp0, 2), mem(lay["smp_fb_open"]),
                                 "right", "wait:6", "yes", "wait:8", "png:b3",
                                 mem(samp0, 2), mem(lay["smp_fb_open"]), mem(lay["smp_lst_open"])]
            # (v0.33: YES on a sample in PROJECT RAM ticks it, as the DT2's; RIGHT, LOAD TRK assigns)
            # (v0.31: FUNC + YES opens on the two stores, the cursor on PROJECT RAM: YES enters it)
            # the SAMPLE ACTION menu: into "loops", RIGHT on its sample, DELETE, asked, YES
            st += samp_all(3) + ["wait:10"] + turn(2) + ["wait:10", "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8",
                                 "yes", "wait:6", "down", "wait:4", "yes", "wait:6", "right", "wait:6", "png:m1", "down", "wait:3",
                                 "down", "wait:3", "yes", "wait:6", "png:m2", "yes", "wait:8", "png:m3",
                                 mem(M + 8 + 16 + 4, 4)]
            # (v0.30: the reach scaled by depth over the loaded samples, held at the ends. The
            # DELETE above emptied slot 1, so two are loaded: slots 0 and 3. SAMP 1 (slot 0):
            # +43 one sample on (SAMP 4), +125 to the last and no further (SAMP 4), +1 none
            # (SAMP 1). v0.29's first form set SAMP 2, the slot just deleted, and counted three)
            # (v0.40: the reference is the voice's target cell, the sound's value or the trig's
            # lock: SAMP 1 there as the sound's, as stock's sync puts it)
            st += [f"poke:0x800052a8:{A(snd0):08x}", f"poke:{samp0:#x}:0100", f"poke:{cell - 0x800068E4 + 0x80003AF0:#x}:0100",
                   f"onpc:0x400db22c:{cell:#x}:2c00",
                   f"call:{lay['smp_mod_apply']:#x}:0x800068e4", mem(cell, 2),
                   f"onpc:0x400db22c:{cell:#x}:7e00", f"call:{lay['smp_mod_apply']:#x}:0x800068e4", mem(cell, 2),
                   f"onpc:0x400db22c:{cell:#x}:0200", f"call:{lay['smp_mod_apply']:#x}:0x800068e4", mem(cell, 2)]
            # (v0.45: smp_mod_apply sets SAMP to the target first -- a slot never glides -- and
            # then runs the stock apply, which adds the modulation: the modulated value goes in
            # where that apply adds it, on its entry, not before the call)
            js = work / "samplist.json"
            sl_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(st), "--png-dir", work / "samplist", "--json", js]

            def sl_body(tdir):
                rc, out = run("sample list", sl_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    m = r["memory"]
                    shots = {n: pathlib.Path(r["screens"][n]).read_bytes() for n in ("p2", "ph1", "ph2", "l1", "b1", "b2")}
                    lo, fo, ff = (hex(lay[k]) for k in ("smp_lst_open", "smp_fb_open", "smp_fb_folder"))
                    sp, ce = hex(samp0), hex(cell)
                    o = 0
                    facts = {"playhead drawn and moving": len({shots["p2"], shots["ph1"], shots["ph2"]}) == 3,
                             "v0.27: SAMP set without a turn leaves the list closed": int(m[lo], 16) == 0,
                             "list opens on a turn": int(m[f"{lo}@{1 + o}"], 16) == 1,
                             "DOWN moves SAMP": m[sp] == "0500",
                             "NO puts it back and closes": m[f"{sp}@{3 + o}"] == "0200" and int(m[f"{lo}@{4 + o}"], 16) == 0,
                             "browser opens, a folder entered": int(m[fo], 16) == 1 and int(m[ff], 16) == 0
                             and shots["b1"] != shots["b2"],
                             "v0.33: YES on a sample ticks it: SAMP kept, the browser up":
                             m[f"{sp}@{7 + o}"] == "0300" and int(m[f"{fo}@{8 + o}"], 16) == 1,
                             "RIGHT, LOAD TRK: SAMP, both closed": m[f"{sp}@{9 + o}"] == "0100" and int(m[f"{fo}@{10 + o}"], 16) == 0
                             and int(m[f"{lo}@{11 + o}"], 16) == 0,
                             "DELETE in the SAMPLE ACTION menu empties the slot": m[hex(M + 28)] == "00000000"
                             and len({pathlib.Path(r["screens"][n]).read_bytes() for n in ("m1", "m2", "m3")}) == 3,
                             "modulated SAMP through the loaded slots, by depth, held at the last":
                             [m[ce], m[f"{ce}@{14 + o}"], m[f"{ce}@{15 + o}"]] == ["0400", "0400", "0100"]}
                    if ph_new:
                        prc, pout = run("playhead", ph_cmd, logs, env=EMU_ENV, trace=tdir)
                        pr = json.loads(phjs.read_text()) if prc == 0 and phjs.exists() else {"memory": {}, "screens": {}}
                        pm = pr["memory"]
                        heads = [c["d0"] for c in pr.get("direct_calls", []) if int(c["fn"], 16) == lay["smp_playhead"]]
                        sh = {n: pathlib.Path(pr["screens"][n]).read_bytes() if n in pr["screens"] else b""
                              for n in ("v0", "v1", "v2", "v3", "v4")}
                        dr = [int(pm[k], 16) for k in (wd, f"{wd}@2", f"{wd}@3", f"{wd}@4") if k in pm]
                        facts["v0.40: the newest note's playhead (0x2000, then 0xA000 over 0x2100, 0xA008, the first voice again at 0xE000)"] = (
                            pm.get("0x42431a6c") == "00" and heads == [0x2000, 0xA000, 0xA008, 0xE000])
                        facts["v0.40: a moved playhead drawn at the next pass, a still one not redrawn"] = (
                            len(dr) == 4 and sh["v1"] != sh["v0"] and sh["v2"] != sh["v1"] and dr[1] > dr[0]
                            and dr[2] == dr[1] and sh["v3"] == sh["v2"] and sh["v4"] != sh["v3"] and dr[3] > dr[2])
                        why_ph = f" playheads {heads} draws {dr}"
                    else:
                        why_ph = ""
                    good = all(facts.values())
                    why = str(facts) + why_ph
                return good, ("the playhead drawn where the DSP says"
                              + ("; v0.40: the newest note's, drawn at the next pass when its column moves, no redraw when it does not"
                                 if ph_new else "") + "; SAMP set without a turn opens nothing, a turn opens the list, DOWN moves it, NO "
                              "puts it back; FUNC + YES's browser enters a folder, YES ticks a sample and RIGHT, LOAD TRK assigns it; "
                              "its SAMPLE ACTION menu deletes; modulation on SAMP steps through the loaded slots" if good else why)
            later("samplist", "sample list, browser, playhead (ColdFire)", "sample list, browser, playhead (ColdFire)", [sl_cmd, ph_cmd, sorted(EMU_ENV.items())], sl_body)

            # 6i. v0.29: multi-select in the browser (a user's report: no way to delete all the
            # samples sent in). At the top, FUNC + YES marks every sample of "drum_loops"
            # (kick); RIGHT on "loops" opens its menu, SELECT ALL marks its sample; RIGHT,
            # DELETE: "DELETE 2?", YES: slots 0 and 1 emptied, the snare (no folder) kept; the
            # marks cleared, the browser still up, and the two emptied folders no longer shown
            if "smp_fb_mark_count" in lay:
                fbc, fbm = lay["smp_fb_count"], lay["smp_fb_mark_count"]
                lead = ["wait:6", "tap:2", "wait:6", f"poke:{lay['smp_periods']:#x}:00000000",     # (as 6f: the
                        f"poke:{lay['smp_pos_at']:#x}:00000000", "wait:12", "tap:2", "wait:6"]      # clock set)
                ms = base + lead + samp_all(3) + [f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10"] + turn(2) + [
                    "wait:10", "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8", "yes", "wait:6",
                    f"call:{fbc:#x}",
                    "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:6", "png:s1", f"call:{fbm:#x}",
                    "down", "wait:4", "right", "wait:6", "png:s2", "yes", "wait:6", f"call:{fbm:#x}",
                    "right", "wait:6", "down", "wait:3", "png:s3", "yes", "wait:6", "png:s4", "yes", "wait:10",
                    "png:s5", mem(M + 8), mem(M + 24), mem(M + 56), f"call:{fbm:#x}", mem(lay["smp_fb_open"]),
                    f"call:{fbc:#x}"]
                mjs = work / "multisel.json"
                ms_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", ",".join(ms), "--png-dir", work / "multisel", "--json", mjs]

                def ms_body(tdir):
                    rc, out = run("multi-select", ms_cmd, logs, env=EMU_ENV, trace=tdir)
                    why, good = out[-800:], False
                    if rc == 0 and mjs.exists():
                        r = json.loads(mjs.read_text())
                        m, calls = r["memory"], [c.get("d0") for c in r.get("direct_calls", [])]
                        shots = [pathlib.Path(r["screens"][n]).read_bytes() for n in ("s1", "s2", "s3", "s4", "s5")]
                        d0 = [int(str(x), 0) if x is not None else None for x in calls][1:]   # (the first: the turn's smp_quant)
                        facts = {"the top: three items (two folders, INCOMING)": d0[:1] == [3],
                                 "FUNC + YES on a folder marks its sample": d0[1:2] == [1],
                                 "SELECT ALL on the second folder: two marked": d0[2:3] == [2],
                                 "DELETE 2: slots 0 and 1 emptied, the snare kept": m[hex(M + 8)] == "00000000"
                                 and m[hex(M + 24)] == "00000000" and m[hex(M + 56)] != "00000000",
                                 "the marks cleared, the browser up, only INCOMING left":
                                 d0[3:5] == [0, 1] and int(m[hex(lay["smp_fb_open"])], 16) == 1,
                                 "each step drawn": len(set(shots)) == 5}
                        good = all(facts.values())
                        why = f"{facts} d0={d0}"
                    return good, ("FUNC + YES marks a folder's samples; SELECT ALL a folder's; DELETE takes the "
                                  "marked ones (DELETE 2?), keeps the rest, clears the marks, hides emptied folders"
                                  if good else why)
                later("multisel", "multi-select delete (ColdFire)", "multi-select delete (ColdFire)", [ms_cmd, sorted(EMU_ENV.items())], ms_body)

            # 6i2. v0.45: SELECT UNUSED (the DT2's 13.6.6; Wolljamin). Slots 0..7 loaded. Used: pattern
            # 0's kit, track 0 (ONESHOT) on SAMP 2 (slot 1); pattern 5's kit, track 3 on SAMP 4
            # (slot 3); a SAMP p-lock in pattern 5's table, track 3, step 0, on SAMP 7 (slot 6).
            # A decoy: pattern 7's track 0 is an FM machine whose slot-43 byte is 8 (slot 7):
            # not a sample machine, so not a use. Every other kit's types poked to 0 (FM).
            # SELECT UNUSED marks {0, 2, 4, 5, 7} (5); UNLOAD empties exactly those
            if "smp_fb_mark_unused" in lay:
                P0, PSTR, KSTR = 0x4121898C, 122478, 23921
                d2 = bytearray(d[:0xC10])
                for k in range(8):
                    struct.pack_into("<IIfI", d2, 8 + 16 * k, 0x84001000 + 0x40000 * k, 24000, 1.0, 1)
                us = list(base) + [f"poke:{M:#x}:{d2.hex()}"]
                for n in range(128):
                    for t in range(16):
                        if n == 0 or (n, t) == (5, 3):
                            continue
                        us.append(f"poke:{kit + KSTR * n + 52 + 1163 * t + 0xDE:#x}:00")
                us += [f"poke:{kit + 52 + 1163 * t + 0x6A:#x}:0000" for t in range(1, 16)]
                us += [f"poke:{kit + 52 + 0x6A:#x}:0200",
                       f"poke:{kit + KSTR * 5 + 52 + 1163 * 3 + 0xDE:#x}:20",   # (SMEAR, 2026-12-27: it was not counted)
                       f"poke:{kit + KSTR * 5 + 52 + 1163 * 3 + 0x6A:#x}:0400",
                       f"poke:{kit + KSTR * 7 + 52 + 0xDE:#x}:00",
                       f"poke:{kit + KSTR * 7 + 52 + 0x6A:#x}:0800"]
                for n in range(128):                    # every pattern's SAMP index: no lock
                    tb = P0 + PSTR * n + 97872
                    us.append(f"poke:{tb + 20640:#x}:" + "ff" * (101 * 16))
                tb5 = P0 + PSTR * 5 + 97872
                us += [f"poke:{tb5 + 258 * 79:#x}:2b03" + "0700" + "ffff" * 127,
                       f"poke:{tb5 + 20640 + 101 * 3 + 43:#x}:4f",
                       "wait:4", f"call:{lay['smp_fb_mark_unused']:#x}"]
                us += [f"call:{lay['smp_fb_marked']:#x}:{k}" for k in range(8)]
                us += [f"call:{lay['smp_fb_delete']:#x}:0:0xffffffff", "wait:4"] + [mem(M + 8 + 16 * k + 4) for k in range(8)]
                ujs, usf = work / "unused.json", work / "unused.steps"
                usf.write_text(",".join(us))
                us_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", f"@{usf}", "--png-dir", work / "unused", "--json", ujs]

                def us_body(tdir):
                    rc, out = run("select unused", us_cmd, logs, env=EMU_ENV, trace=tdir)
                    why, good = out[-800:], False
                    if rc == 0 and ujs.exists():
                        r = json.loads(ujs.read_text())
                        m = r["memory"]
                        d0 = [int(str(c.get("d0")), 0) if c.get("d0") is not None else None
                              for c in r.get("direct_calls", [])]
                        fr = [int(m[hex(M + 8 + 16 * k + 4)], 16) for k in range(8)]
                        facts = {"five unused marked": d0[:1] == [5],
                                 "the marks are 0, 2, 4, 5, 7": [x & 1 for x in d0[1:9]] == [1, 0, 1, 0, 1, 1, 0, 1],
                                 "UNLOAD empties them, keeps 1, 3, 6 (a kit's SAMP, another pattern's kit, "
                                 "another pattern's SAMP lock; an FM track's byte ignored)":
                                 [x != 0 for x in fr] == [False, True, False, True, False, False, True, False]}
                        good = all(facts.values())
                        why = f"{facts} d0={d0} frames={fr}"
                    return good, ("SELECT UNUSED marks the loaded slots no pattern's kit or SAMP lock uses (5 of 8: a "
                                  "kit's SAMP, a SMEAR track in another pattern's kit, its lock, an FM track's byte "
                                  "ignored); UNLOAD empties exactly those" if good else why)
                later("unused", "SELECT UNUSED (ColdFire)", "SELECT UNUSED (ColdFire)", [us_cmd, sorted(EMU_ENV.items())], us_body)

            # 6l. v0.31: the browser's two stores and the +Drive's library. A library of three
            # samples (two in INCOMING, one in DRUMS) put in its RAM as lib.c reads it at
            # power-on; FUNC + YES opens on the two stores, UP to +DRIVE, YES: its folders
            # (2); YES into the first (2 samples); YES ticks one (1 selected); RIGHT, LOAD TO
            # PROJ (the first action), YES: queued (pending); NO: back to +DRIVE's folders;
            # NO: back to the two stores; NO: closed
            if "smp_fb_store" in lay and "smp_lp_queued" in lay:
                import zlib as _z                # noqa: F401
                LRAM = SMx.MIRROR + 0x100000
                LDATA = 0x700000 + 1 + 256 + 4

                def adl(b, s=1):
                    a_, b_ = s & 0xFFFF, s >> 16
                    for x in b:
                        a_ = (a_ + x) % 65521
                        b_ = (b_ + a_) % 65521
                    return b_ << 16 | a_

                def lent(start, frames, folder, name):
                    e = bytearray(64)
                    struct.pack_into("<III", e, 0, start, frames, 0x3F800000)
                    e[12], e[13] = 1, folder
                    struct.pack_into("<I", e, 20, (frames * 2 + 511) // 512)
                    e[24:24 + len(name)] = name.encode()
                    struct.pack_into("<I", e, 60, adl(bytes(e[:60])) ^ 0x4C494245)
                    return bytes(e)
                idx = lent(LDATA, 1000, 0, "inc one") + lent(LDATA + 4, 1000, 0, "inc two") + lent(LDATA + 8, 500, 2, "drum one")
                fold = b"INCOMING".ljust(32, b"\0") + b"RECORDED".ljust(32, b"\0") + b"DRUMS".ljust(32, b"\0")
                lsteps = [f"poke:{LRAM + 0x200:#x}:{idx.hex()}", f"poke:{LRAM + 0x200 + 2048 * 64:#x}:{fold.hex()}",
                          f"poke:{lay['smp_lib_state']:#x}:00000002", f"call:{lay['smp_lib_refresh']:#x}"]
                fbs, pend = lay["smp_fb_store"], lay["smp_lib_pending"]
                ds = base + lead + lsteps + samp_all(3) + [f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10"] + turn(2) + [
                    "wait:10", "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8", "png:d0", mem(fbs),
                    "up", "wait:4", "yes", "wait:6", "png:d1", mem(fbs), f"call:{fbc:#x}",
                    "yes", "wait:6", "png:d2", f"call:{fbc:#x}", "yes", "wait:6", "png:d3", f"call:{fbm:#x}",
                    # v0.33: FUNC + YES held on a sample previews it (+DRIVE's: asked of the
                    # loader); let go, it stops
                    "press:17", "wait:2", "press:10", "wait:6", mem(lay["smp_pv_state"]),
                    "release:10", "wait:2", "release:17", "wait:4", mem(lay["smp_pv_state"]), f"call:{fbm:#x}",
                    "right", "wait:6", "png:d4", "yes", "wait:6", mem(lay["smp_lp_queued"]),
                    "no", "wait:6", mem(lay["smp_fb_folder"]), mem(fbs), "no", "wait:6", mem(fbs),
                    "no", "wait:6", mem(lay["smp_fb_open"]),
                    # v0.33: MOVE SELECTED, then MOVE HERE (the DT2's 13.6.5): open again (on
                    # +DRIVE now), INCOMING, tick "inc one", RIGHT, MOVE SELECT (the fourth),
                    # NO up to the folders, DOWN twice to DRUMS, RIGHT, MOVE HERE (the third): DRUMS
                    # then holds two
                    "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8", "yes", "wait:6", "yes", "wait:6",
                    "yes", "wait:4", "right", "wait:4", "down", "wait:2", "down", "wait:2", "down", "wait:2", "yes", "wait:4",
                    "no", "wait:6", "down", "wait:4", "down", "wait:4", "right", "wait:4", "png:mv", "down", "wait:2", "down", "wait:2",
                    "yes", "wait:6", "yes", "wait:6", f"call:{fbc:#x}", "png:mv2"]
                djs = work / "drive.json"
                d_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                         "--snapshot", snap, "--steps", ",".join(ds), "--png-dir", work / "drive", "--json", djs]
                # v0.40: folders inside folders (takton: a pack's nested folders flattened into
                # many top-level "TRANCE STARTER PAC"s): a three-level library with look-alike
                # names at different levels and an old import's flat folder, driven through
                # every level (scripts/emu_drive_nest.py: its facts; v0.39's code fails them)
                nest = "smp_fb_titletext" in lay
                njs_ = work / "drive_nest.json"
                dn_cmd = [a.venv, "-u", "scripts/emu_drive_nest.py", "--build", bdir, "--snapshot", snap,
                          "--json", njs_, "--png-dir", work / "drive_nest"]

                def d_body(tdir):
                    rc, out = run("+drive browser", d_cmd, logs, env=EMU_ENV, trace=tdir)
                    why, good = out[-800:], False
                    if rc == 0 and djs.exists():
                        r = json.loads(djs.read_text())
                        m = r["memory"]
                        d0 = [int(str(c.get("d0")), 0) for c in r.get("direct_calls", [])][2:]   # (the refresh's, the turn's)
                        sh = [pathlib.Path(r["screens"][n]).read_bytes() for n in ("d0", "d1", "d2", "d3", "d4")]
                        S = hex(fbs)
                        facts = {"opens on the two stores": int(m[S], 16) == 0xFFFFFFFF,
                                 "UP, YES: +DRIVE, its three folders (v0.33: RECORDED shows, named, though empty)":
                                 int(m[f"{S}@1"], 16) == 1 and d0[0:1] == [3],
                                 "YES: INCOMING's two samples": d0[1:2] == [2],
                                 "YES ticks one": d0[2:3] == [1],
                                 "v0.33: FUNC + YES held previews it; let go, it stops":
                                 int(m[hex(lay["smp_pv_state"])], 16) in (1, 2, 3)
                                 and int(m[f"{hex(lay['smp_pv_state'])}@3"], 16) == 0,
                                 "the preview ticks nothing (still one)": d0[3:4] == [1],
                                 "v0.33: MOVE SELECTED, MOVE HERE: DRUMS holds two": d0[4:5] == [2],
                                 "LOAD TO PROJ queues it": int(m[hex(lay["smp_lp_queued"])], 16) == 1,
                                 "NO: +DRIVE's folders": int(m[hex(lay["smp_fb_folder"])], 16) == 0xFFFFFFFF
                                 and int(m[f"{S}@6"], 16) == 1,
                                 "NO: the two stores": int(m[f"{S}@7"], 16) == 0xFFFFFFFF,
                                 "NO: closed": int(m[hex(lay["smp_fb_open"])], 16) == 0,
                                 "each step drawn": len(set(sh)) == 5}
                        good = all(facts.values())
                        why = f"{facts} d0={d0} mem={m}"
                    if good and nest:
                        rc, out = run("+drive nested folders", dn_cmd, logs, env=EMU_ENV, trace=tdir)
                        r = json.loads(njs_.read_text()) if njs_.exists() else {}
                        good = rc == 0 and bool(r.get("ok")) and len(r.get("facts", {})) >= 24
                        why = (json.dumps({k: v for k, v in r.get("facts", {}).items() if not v})[:900]
                               + " " + json.dumps(r.get("seen", {}))[:600]) if r else out[-800:]
                    return good, ("the two stores, +DRIVE's folders and samples, a tick, LOAD TO PROJECT "
                                  "queued, NO back up a level each time and closed at the top"
                                  + ("; v0.40: folders inside folders, three levels (look-alike names, an old "
                                     "flat folder): each level's folders then samples, the path in the title, "
                                     "preview, LOAD TO PROJECT, NO up onto the folder left, MOVE, a folder's "
                                     "FUNC + YES all it holds, SELECT ALL a list's own, CREATE FOLDER inside, "
                                     "DELETE of a folder with folders inside, the rest untouched" if nest else "")
                                  if good else why)
                later("drive", "+DRIVE browser (ColdFire)", "+DRIVE browser (ColdFire)",
                      [d_cmd] + ([dn_cmd] if nest else []) + [sorted(EMU_ENV.items())], d_body)

                # 6l1. v0.80 AUTO-PREVIEW (the DT2's): INCOMING with six samples. RIGHT, the menu's last row
                # (the seventh: the list scrolls), YES: ticked, the menu stays; NO: the cursor's sample plays
                # at once. DOWN: the next. DOWN held, stepping on by itself: nothing until let go, then the
                # one it stopped on. YES let go does not stop it. Unticked: it stops, and a move plays nothing.
                # The setting goes to the mod's settings sector
                if "smp_autopv" in lay and "smp_ap_starts" in lay:
                    TICK_ = 0x4058E8D4
                    aidx = b"".join(lent(LDATA + 4 * k, 1000, 0, f"inc {k}") for k in range(6))
                    asteps = [f"poke:{LRAM + 0x200:#x}:{aidx.hex()}", f"poke:{LRAM + 0x200 + 2048 * 64:#x}:{fold.hex()}",
                              f"poke:{lay['smp_lib_state']:#x}:00000002", f"call:{lay['smp_lib_refresh']:#x}"]
                    AP, AS, PV = lay["smp_autopv"], lay["smp_ap_starts"], lay["smp_pv_state"]
                    look_ = [mem(AP), mem(AS), mem(PV), mem(lay["smp_fb_cur"])]

                    def clk(t):
                        return [f"poke:{TICK_:#x}:{t:08x}", "wait:2"]
                    # v0.85 (QA, 2026-12-04): each DOWN in the menu, and YES on its row, waited for
                    # until the UI has taken it (the cursor on the next row, the tick set or cleared),
                    # 30 M at most: the step's clock moves with the build's layout, so a fixed wait
                    # read the menu before a key was taken on one layout and after it on another
                    MC_ = lay["smp_fb_mcur"]

                    def downs(n):
                        return sum((["down", f"until:{MC_:#x}:4:{k:08x}:30"] for k in range(1, n + 1)), [])

                    def tick(v):
                        return ["yes", f"until:{AP:#x}:1:{v:02x}:30"]
                    aps = base + lead + asteps + samp_all(3) + [f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10"] + turn(2) + [
                        "wait:10", "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8",
                        "up", "wait:4", "yes", "wait:6", "yes", "wait:6"] + look_ + [              # 0: in INCOMING, off
                        "right", "wait:4"] + downs(6) + ["png:m1"] + tick(1) + ["wait:4", "png:m2"] + look_ + [  # 1: ticked
                        mem(lay["smp_fb_menu"]), "no", f"until:{lay['smp_fb_menu']:#x}:4:00000000:30", "wait:4"] + look_ + [  # 2: menu shut: row 0 plays
                        "down", f"until:{lay['smp_fb_cur']:#x}:4:00000001:30", "wait:4"] + look_ + [   # 3: row 1
                        "yes", "wait:6"] + look_                                                    # 4: YES (a tick) let go: plays on
                    aps += clk(100) + ["press:14", "wait:16"] + look_ + clk(700) + clk(850) + clk(1000) + look_   # 5, 6: held
                    aps += ["release:14", "wait:16"] + look_                                         # 7: let go: where it stopped
                    aps += ["right", "wait:4"] + downs(6) + tick(0) + ["wait:4", "no",
                            f"until:{lay['smp_fb_menu']:#x}:4:00000000:30", "wait:4"] + look_       # 8: unticked
                    aps += [f"mark:{lay['smp_fb_cur']:#x}:4", "up", f"change:{lay['smp_fb_cur']:#x}:4:30", "wait:4"] + look_          # 9: a move: nothing
                    # (the emulator has no +Drive: the sector's write is asked, jmp_dirty; emu_jump's persist
                    # scenario reads and writes AUTO-PREVIEW's bit through a disk)
                    aps += ["wait:20"] + ([mem(lay["jmp_dirty"])] if "jmp_dirty" in lay else [])
                    ajs = work / "autopv.json"
                    ap_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                              "--snapshot", snap, "--steps", ",".join(aps), "--png-dir", work / "autopv", "--json", ajs]

                    def ap_body(tdir):
                        rc, out = run("auto-preview", ap_cmd, logs, env=EMU_ENV, trace=tdir)
                        if rc != 0 or not ajs.exists():
                            return False, out[-800:]
                        r = json.loads(ajs.read_text())
                        m = r["memory"]

                        seen_, vals_ = set(), {}          # each mem step's key: the address, then "@<its place>"
                        for i_, st_ in enumerate(x for x in aps if x.startswith("mem:")):
                            a_ = hex(int(st_.split(":")[1], 16))
                            key_ = a_ if a_ not in seen_ else f"{a_}@{i_}"
                            seen_.add(a_)
                            vals_.setdefault(a_, []).append(int(m[key_], 16))

                        def col(va):
                            return vals_[hex(va)]
                        on, st, pv, cu = col(AP), col(AS), col(PV), col(lay["smp_fb_cur"])
                        on = [x >> 24 for x in on]          # (a byte: the word's first)
                        sh = r["screens"]
                        un = r.get("untils", [])
                        facts = {"every key with a known result taken once, within 30 M, and held there (the 12 "
                                 "DOWNs in the menu, YES's tick set and cleared, NO twice, DOWN and UP in the list)":
                                 len(un) == 18 and all(u["ok"] for u in un),
                                 "off: nothing plays in the list": on[0] == 0 and st[0] == 0,
                                 "the menu's seventh row, YES: ticked, the menu still up": on[1] == 1 and st[1] == 0
                                 and int(m[hex(lay["smp_fb_menu"])], 16) == 1,
                                 "its tick box drawn (the row changed)": pathlib.Path(sh["m1"]).read_bytes()
                                 != pathlib.Path(sh["m2"]).read_bytes(),
                                 "menu shut: the cursor's sample plays at once": st[2] == 1 and pv[2] != 0,
                                 "DOWN: the next plays": st[3] == 2 and cu[3] == 1 and pv[3] != 0,
                                 "YES let go: it plays on": st[4] == 2 and pv[4] != 0,
                                 "DOWN pressed: the next at once": st[5] == 3 and cu[5] == 2,
                                 "held, stepping on by itself: nothing new": cu[6] > 2 and st[6] == 3,
                                 "let go: the one it stopped on": st[7] == 4 and cu[7] == cu[6] and pv[7] != 0,
                                 "unticked: it stops": on[8] == 0 and pv[8] == 0,
                                 "off, a move plays nothing": st[9] == 4 and pv[9] == 0}
                        if "jmp_dirty" in lay:
                            facts["the setting asked to be written to the settings sector"] = col(lay["jmp_dirty"])[0] >> 24 == 1
                        good = all(facts.values())
                        took_ = max((u["took"] for u in un), default=0)
                        return good, ("AUTO-PREVIEW: ticked in the action menu, each sample the cursor lands on plays "
                                      f"at once; a held arrow plays only where it stops; unticked, nothing (18 keys, the "
                                      f"slowest taken in {took_ / 1e6:.2f} M)"
                                      if good else f"{facts} on={on} starts={st} pv={pv} cur={cu} untils={[(u['want'], u['took'], u['ok']) for u in un]}")
                    later("autopv", "+DRIVE AUTO-PREVIEW (ColdFire)", "+DRIVE AUTO-PREVIEW (ColdFire)",
                          [ap_cmd, sorted(EMU_ENV.items())], ap_body)

                # 6l2. v0.39 (the owner, v0.38): +DRIVE's keys as Elektron's lists, and long names
                # as the DT2's. A folder of 17: "SHORT ONE.WAV", then 16 hi-hats whose names are
                # one but for their last two characters (his "AT HIHAT": six rows of "AT BIRDHOUSE
                # HI-HA"). Held DOWN steps on by itself, in the list and in the action menu;
                # FUNC + DOWN a page; a knob turned pushed in a page a detent, unpushed one; D
                # pushed leaves +DRIVE up (stock took it); NO still goes up. An unselected long
                # name is head...tail; the selected one scrolls from its start to its end; moved
                # off, it is head...tail again and the new one starts from its start
                if "smp_fb_rowtext" in lay and "smp_mq_off" in lay:
                    hh = [f"AT BIRDHOUSE HI-HAT CLOSED VEL {k:02d}" for k in range(16)]
                    # v0.41: a user's v0.38 INCOMING folder (his video: hands off, the cursor going
                    # between the top two rows by itself)
                    pab = ["LC_FTR_100_FX_IMPACT_01.WAV", "LC_FTR_100_FX_RISE_01.WAV", "LC_FTR_BASS_A#_02.WAV",
                           "LC_FTR_BASS_G.WAV", "LC_FTR_PERC_01.WAV", "LC_FTR_PERC_07_01.WAV"]
                    nidx = lent(LDATA, 1000, 2, "SHORT ONE.WAV") + b"".join(
                        lent(LDATA + 4 + 4 * k, 1000 + k, 2, nm) for k, nm in enumerate(hh)) + b"".join(
                        lent(LDATA + 4 + 64 + 4 * k, 1000 + k, 0, nm) for k, nm in enumerate(pab))
                    nfold = b"INCOMING".ljust(32, b"\0") + b"RECORDED".ljust(32, b"\0") + b"AT HIHAT".ljust(32, b"\0")
                    TICK = 0x4058E8D4
                    rt, mq, cur, mcur = lay["smp_fb_rowtext"], lay["smp_mq_off"], lay["smp_fb_cur"], lay["smp_fb_mcur"]
                    snap_ = [mem(rt, 144), mem(mq), mem(cur), mem(TICK)]
                    ns = base + lead + [f"poke:{LRAM + 0x200:#x}:{nidx.hex()}", f"poke:{LRAM + 0x200 + 2048 * 64:#x}:{nfold.hex()}",
                                        f"poke:{lay['smp_lib_state']:#x}:00000002", f"call:{lay['smp_lib_refresh']:#x}"]
                    ns += samp_all(3) + [f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10"] + turn(2) + [
                        "wait:10", "press:17", "wait:2", "yes", "wait:2", "release:17", "wait:8", "up", "wait:4", "yes", "wait:6",
                        f"poke:{lay['smp_fb_folder']:#x}:00000002", f"poke:{cur:#x}:00000000",
                        f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:6", "png:n0"] + snap_      # 0: the folder
                    # (the emulator's clock, the 1.5 kHz ticks at 0x4058e8d4, does not run: it is set
                    # as time would move it: the repeat's 0.4 s then 0.08 s steps, the marquee's 1 s
                    # rest and 0.2 s a character)
                    def clock(t):
                        return [f"poke:{TICK:#x}:{t:08x}", "wait:2"]
                    ns += clock(100) + ["press:14", "wait:2"] + clock(700) + clock(850) + clock(1000) + snap_   # 1: held DOWN
                    ns += ["release:14", "wait:2"] + clock(1300) + snap_ + clock(1600) + snap_                  # 2, 3: let go
                    # 4-19: the marquee of the row it stopped on (selected at tick 1000)
                    MQT = (1100, 1900, 2600, 2900, 3200, 4100, 5000, 6200, 7400, 7700, 8200, 8700, 8850, 9000, 9500, 10900)
                    for t in MQT:
                        ns += clock(t) + snap_
                    ns += ["down", "wait:3"] + snap_                                                               # 20: moved off
                    ns += ["press:17", "wait:2", "down", "wait:2", "release:17", "wait:3"] + snap_                  # 21: FUNC + DOWN
                    ns += [f"poke:{cur:#x}:00000000", "wait:3", "turn:3:1", "wait:3"] + snap_                     # 22: pushed, two detents
                    ns += ["press:44", "wait:3", "release:44", "wait:4", mem(lay["smp_fb_open"]), mem(lay["smp_fb_store"]),
                           mem(lay["smp_fb_folder"]), "png:n1"]
                    # (v0.79: the menu's first press can take ~10 M instructions to be read after the menu opens --
                    # v0.79's SMP tag gone moved it past the old wait:4 -- so the press is read before the
                    # clock runs on; the repeat's own timing is still what is checked)
                    ns += ["right", "wait:4"] + clock(20000) + ["press:14", "wait:16"] + clock(20700) + clock(20850) + clock(21000) + [
                           "release:14", "wait:3", mem(mcur), mem(lay["smp_fb_menu"]),
                           "png:n2", "no", "wait:4", "no", "wait:4", mem(lay["smp_fb_folder"]), mem(lay["smp_fb_open"])]
                    # v0.41: in INCOMING with the cursor on its first row, encoder A jittering (+1, -1,
                    # ... with no key, as a worn encoder resting between detents reports): the cursor
                    # moves once at most and stays; then turned by hand, three detents on and three
                    # back: a row a detent, the turn back losing one
                    jit0 = sum(1 for x in ns if x == mem(cur))
                    jrt = sum(1 for x in ns if x == mem(rt, 144))
                    ns += [f"poke:{lay['smp_fb_folder']:#x}:00000000", f"poke:{cur:#x}:00000000",
                           f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:6", mem(rt, 144), mem(cur), "png:n3"]
                    for _ in range(6):
                        ns += ["spin:0:1", mem(cur), "spin:0:-1", mem(cur)]
                    ns += ["png:n4"]
                    # (v0.79: a hand's pace, a detent every ~0.25 s: the clock on and ~60 M instructions
                    # between detents, as the 250 MHz ColdFire would run. Spun 40 ms apart, as before, the
                    # panel's own speed-up could take two detents as more or merge them, and whether it
                    # did moved with how long the build's code took -- v0.78 itself failed this fact
                    # once the steps before it took longer)
                    for k, d in enumerate((1, 1, 1, -1, -1, -1)):
                        ns += clock(30000 + 400 * k) + [f"spin:5:{d}", "wait:50", mem(cur)]
                    njs = work / "drivenav.json"
                    n_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                             "--snapshot", snap, "--steps", ",".join(ns), "--png-dir", work / "drivenav", "--json", njs]

                    def n_body(tdir):
                        rc, out = run("+drive keys, names", n_cmd, logs, env=EMU_ENV, trace=tdir)
                        why, good = out[-800:], False
                        if rc == 0 and njs.exists():
                            m = json.loads(njs.read_text())["memory"]

                            def at(va, i):          # the I-th read of VA
                                ks = [k for k in m if k == hex(va) or k.startswith(hex(va) + "@")]
                                return m[ks[i]] if i < len(ks) else None

                            def i32(va, i):
                                v = at(va, i)
                                return None if v is None else int.from_bytes(bytes.fromhex(v), "big", signed=True)

                            def rows(i):
                                v = at(rt, i)
                                b = bytes.fromhex(v) if v else bytes(144)
                                return [b[24 * r:24 * r + 24].split(b"\0")[0].decode("ascii", "replace") for r in range(6)]
                            ticks = [i32(TICK, i) for i in range(23)]
                            curs = [i32(cur, i) for i in range(23)]
                            offs = [i32(mq, i) for i in range(23)]
                            r0 = rows(0)

                            W = 21                         # (smp_page.c's FB_W)

                            def ht(nm):                    # head...tail: ten, "...", eight
                                return nm[:10] + "..." + nm[-8:]
                            sel = curs[3]                  # the hi-hat held DOWN stopped on: hh[sel - 1]
                            mq_rows = [rows(i) for i in range(3, 20)]          # (0: let go; 1..16: the marquee)
                            name = hh[sel - 1] if sel and 1 <= sel <= 16 else ""
                            seen = {r for rs in mq_rows for r in rs}
                            top = max(0, min(sel - 2, 17 - 6)) if sel else 0
                            after = rows(20)
                            ntop = max(0, min(curs[20] - 2, 17 - 6)) if curs[20] is not None else 0
                            end = len(name) - W
                            # (selected at tick 1000: a second's rest (1500 ticks), a character each 300 to
                            # its end, a second's rest, then from the start again)

                            def mq_want(t):
                                u = (t - 1000) % (3000 + 300 * end)
                                return 0 if u < 1500 else min(end, (u - 1500) // 300)
                            want = [mq_want(t) for t in MQT]
                            facts = {
                                "a short name whole, its .WAV dropped": r0[0] == "SHORT ONE",
                                "an unselected long name head...tail (\"AT BIRDHOU...D VEL 00\")": r0[1] == ht(hh[0]) and r0[2] == ht(hh[1]),
                                "held DOWN steps on by itself (a press and three repeats)": curs[1] == 4,
                                "let go, it stops": curs[2] == curs[3] == curs[1],
                                "the selected long name starts from its start": bool(name) and mq_rows[1][sel - top] == name[:W],
                                "it scrolls on to its end, a character each 0.2 s, and starts again": offs[4:20] == want
                                and end == 12 and max(want) == end and want[-1] > 0 and 0 in want[want.index(end):]
                                and any(r == name[-W:] for r in mq_rows[1 + want.index(end)]),
                                "only the selected row scrolls": all(r == ht(hh[top + j - 1]) for rs in mq_rows
                                                                     for j, r in enumerate(rs) if top + j != sel and top + j >= 1)
                                and all(rs[sel - top] == name[o:o + W] for rs, o in zip(mq_rows[1:], want)),
                                "DOWN: the next": curs[20] == sel + 1,
                                "moved off: head...tail again": after[sel - ntop] == ht(hh[sel - 1]),
                                "the new one from its start": after[curs[20] - ntop] == hh[curs[20] - 1][:W] and offs[20] == 0,
                                "FUNC + DOWN: a page": curs[21] == min(curs[20] + 6, 16),
                                "a knob pushed in: a page a detent (two)": curs[22] == 12,
                                "D pushed: +DRIVE still up, in its folder": int(m[hex(lay["smp_fb_open"])], 16) == 1
                                and int(m[hex(lay["smp_fb_store"])], 16) == 1 and int(m[hex(lay["smp_fb_folder"])], 16) == 2,
                                "held DOWN in the action menu steps on": i32(mcur, 0) == 4 and int(at(lay["smp_fb_menu"], 0), 16) == 1,
                                "NO: out of the menu, then up a level": i32(lay["smp_fb_folder"], 1) == -1 and i32(lay["smp_fb_open"], 1) == 1}
                            jc = [i32(cur, jit0 + k) for k in range(1 + 12 + 6)]
                            jr = rows(jrt)
                            jit = jc[1:13]
                            facts.update({
                                "INCOMING: the user's six LC_FTR_ samples, the cursor on the first":
                                    jc[0] == 0 and jr[0].startswith("LC_FTR_100") and jr[1].startswith("LC_FTR_100"),
                                "an encoder jittering +1/-1, no key: the cursor moves once at most, then stays (v0.41)":
                                    None not in jit and max(jit) <= 1 and len(set(jit[1:])) == 1,
                                "turned by hand: a row a detent; turned back, the first detent back lost (v0.41)":
                                    None not in jc[13:] and jc[13:16] == [jit[-1] + 1, jit[-1] + 2, jit[-1] + 3]
                                    and jc[16:19] == [jit[-1] + 3, jit[-1] + 2, jit[-1] + 1]})
                            good = all(bool(v) for v in facts.values())
                            why = f"{ {k: v for k, v in facts.items() if not v} } cur={curs} jitter={jc} jrows={jr} off={offs} ticks={ticks} rows0={r0} rows3={rows(3)} rows20={after}"
                        return good, ("held arrows repeat in the list and the action menu, FUNC + DOWN a page, a pushed "
                                      "knob a page a detent, D pushed keeps +DRIVE, NO goes up; long names head...tail, "
                                      "the selected one scrolls to its end and back, moved off it is head...tail again; an encoder jittering +1/-1 moves the cursor once at most (v0.41)"
                                      if good else why[:1500])
                    later("drivenav", "+DRIVE keys and long names (ColdFire)", "+DRIVE keys and long names (ColdFire)",
                          [n_cmd, sorted(EMU_ENV.items())], n_body)

        # 6h. v0.28: the Monomachine machines' pages drawn as the Monomachine's (each machine its
        # own screen, none the stock grid), and their choices' detents (WPRS, two choices: four
        # detents a choice, through smp_quant as the stock setter calls it)
        if "smp_quant" in lay:
            from dnfw.mnm import machines as MMx    # noqa: PLC0415
            from dnfw.perc import machines as PMx   # noqa: PLC0415
            kit = 0x4210C08C
            snd0 = kit + 52
            st = ["wait:2", "png:stock"]
            for ty in MMx.TYPES:
                st += [f"poke:{snd0 + 0xDE:#x}:{ty:02x}", "wait:20", f"png:m{ty}"]
            wslot = PMx.PARAMS[3][1]             # DPRO-WAVE's WPRS: the fourth place
            st += [f"poke:{snd0 + 0xDE:#x}:{MMx.TYPES[MMx.NAMES.index('DPRO-WAVE')]:02x}",
                   f"poke:{snd0 + 0x14 + 2 * wslot:#x}:0000", "wait:4"]
            st += [f"call:{lay['smp_quant']:#x}:sound0:{wslot}:0x100"] * 4
            # v0.60 (zuzsw, Thos Grol on v0.59): the page each Monomachine type gets from the
            # stock page(type, 0) (0x400c24ee, wr_page): its own descriptor, mnm_descriptors + 44 k.
            # v0.59's arithmetic gave FM+ STAT PAR's, PAR DYN's and DYN one past the table (the
            # sample machines' first: its knobs on ONESHOT's records, named "unused")
            from dnfw.waverider import pages as WPx    # noqa: PLC0415
            mdesc = lay["descriptors"] + 44 * len(WPx.PAGES)
            for ty in MMx.TYPES:
                st += [f"poke:{snd0 + 0xDE:#x}:{ty:02x}", "wait:4", f"call:0x400c24ee:{ty}:0"]
            js = work / "mnmpages.json"
            mp_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(st), "--png-dir", work / "mnmpages", "--json", js]

            def mp_body(tdir):
                rc, out = run("mnm pages", mp_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and js.exists():
                    r = json.loads(js.read_text())
                    shots = {n: pathlib.Path(r["screens"][n]).read_bytes() for n in r["screens"]}
                    pages = [shots[f"m{ty}"] for ty in MMx.TYPES]
                    d0 = [c["d0"] for c in r["direct_calls"]]
                    top = PMx.PARAMS[3][3]
                    on = (95 * 2 * top + 127) // 254 << 8
                    facts = {"each machine its own page, none the stock grid":
                             len(set(pages)) == len(pages) and shots["stock"] not in pages,
                             "WPRS: three detents keep OFF, the fourth gives ON": d0[:4] == [0, 0, 0, on],
                             "each Monomachine type its own page record (FM+ included, v0.60)":
                             d0[4:] == [mdesc + 44 * k for k in range(len(MMx.TYPES))]}
                    good = all(facts.values())
                    why = str(facts) + f" d0 {d0}"
                return good, ("the Monomachine pages drawn, each its own; a two-choice control "
                              "four detents a choice; each type's page record its own (v0.60)" if good else why)
            later("mnmpages", "Monomachine pages and detents (ColdFire)", "Monomachine pages and detents (ColdFire)", [mp_cmd, sorted(EMU_ENV.items())], mp_body)

            # 6h2. v0.53 (owner: PLAY's four choices took too much turning): PLAY two detents a
            # choice, through smp_quant as the stock setter calls it (sound, slot 41, the value, its
            # record 254): an ONESHOT sound on FWD, one detent keeps FWD, the second gives FFWD loop
            # (32); MODE, a four-choice control too, keeps four (two detents: nothing)
            from dnfw.sampler import machines as SMq    # noqa: PLC0415
            pslot = SMq.RECORDS[SMq.PLAY_REC][0]
            mrec = SMq.MODE_REC
            mslot = SMq.RECORDS[mrec][0]
            pst = ["wait:2", f"poke:{snd0 + 0xDE:#x}:{SMq.TYPE_OF['ONESHOT']:02x}",
                   f"poke:{snd0 + 0x14 + 2 * pslot:#x}:0000", "wait:4"]
            pst += [f"call:{lay['smp_quant']:#x}:sound0:{pslot}:0x100:{SMq.PLAY_REC}"] * 2
            pst += [f"poke:{snd0 + 0xDE:#x}:{SMq.TYPE_OF['WERP']:02x}",
                    f"poke:{snd0 + 0x14 + 2 * mslot:#x}:0000", "wait:4"]
            pst += [f"call:{lay['smp_quant']:#x}:sound0:{mslot}:0x100:{mrec}"] * 2
            pjs = work / "playdet.json"
            pd_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(pst), "--png-dir", work / "playdet", "--json", pjs]

            def pd_body(tdir):
                rc, out = run("play detents", pd_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not pjs.exists():
                    return False, out[-800:]
                d0 = [c["d0"] for c in json.loads(pjs.read_text())["direct_calls"]]
                good = d0 == [0, 32 << 8, 0, 0]
                return good, ("PLAY: one detent keeps FWD, the second moves on (two a choice); MODE keeps four"
                              if good else f"d0 {d0}, want [0, {32 << 8}, 0, 0]")
            later("playdet", "PLAY two detents a choice (ColdFire)", "PLAY two detents a choice (ColdFire)",
                  [pd_cmd, sorted(EMU_ENV.items())], pd_body)

            # 6h3. stereo, stage 1 (docs/stereo-assessment.md, "The build, in order"): format 2,
            # int16 L R a frame. A directory of three slots: 0 stereo (format 2), 1 mono (format 1),
            # 2 empty. smp_slot_fmt reads 2, 1, 0 (the browser's ST); TRIM keeps frames [100, 4000)
            # of each: the stereo entry moves 400 bytes (4 a frame), the mono one 200 as before;
            # frames 3900 both. (A build without stereo moves both 200: its negative control.)
            if "smp_slot_fmt" in lay and "smp_trim" in lay:
                from dnfw.sampler import machines as SMs    # noqa: PLC0415
                Ms = SMs.MIRROR
                ds = bytearray(0x10)
                struct.pack_into("<II", ds, 0, SMs.POOL_MAGIC, 3)
                a0, a1 = 0x84001000, 0x84005000
                ent = struct.pack("<IIfI", a0, 4096, 1.0, SMs.FMT_I16S) + struct.pack("<IIfI", a1, 4096, 1.0, SMs.FMT_I16)
                sst = ["wait:2", f"poke:{Ms:#x}:{ds[:8].hex()}{ent.hex()}" + "00" * 16,
                       f"poke:{lay['smp_dir_ok']:#x}:00000001", "wait:2"]
                sst += [f"call:{lay['smp_slot_fmt']:#x}:{k}" for k in (0, 1, 2)]
                sst += [f"call:{lay['smp_trim']:#x}:{k}:100:4000" for k in (0, 1)]
                sst += [f"mem:{Ms + 8:#x}:32"]
                sjs = work / "stfmt.json"
                sf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", ",".join(sst), "--png-dir", work / "stfmt", "--json", sjs]

                def sf_body(tdir):
                    rc, out = run("stereo format", sf_cmd, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not sjs.exists():
                        return False, out[-800:]
                    res = json.loads(sjs.read_text())
                    d0 = [c["d0"] for c in res["direct_calls"]]
                    e = bytes.fromhex(res["memory"][f"{Ms + 8:#x}"])
                    (b0, f0), (b1, f1) = struct.unpack_from("<II", e, 0), struct.unpack_from("<II", e, 16)
                    facts = {"formats 2, 1, 0": d0[:3] == [2, 1, 0], "both trims taken": d0[3:] == [0, 0],
                             "stereo moves 4 a frame": (b0, f0) == (a0 + 400, 3900),
                             "mono moves 2 a frame": (b1, f1) == (a1 + 200, 3900)}
                    good = all(facts.values())
                    return good, ("format 2 read as stereo; TRIM moves a stereo slot 4 bytes a frame, a mono one 2"
                                  if good else f"{facts} d0 {d0} entries {b0:#x}/{f0} {b1:#x}/{f1}")
                later("stfmt", "stereo format 2 (ColdFire)", "stereo format 2 (ColdFire)",
                      [sf_cmd, sorted(EMU_ENV.items())], sf_body)

        # 6j. v0.30: a stock question's keys are stock's (a user's report: on a sample track, the
        # OS update's "UPGRADE OS NOW?" answered by our page; v0.29's save question), and a YES
        # with another key held (TRIG + YES) is stock's. On a GRID track's page: TRIG 1 held,
        # YES: no menu. FUNC + SETTINGS's SAVE ALL question (d0 forced at 0x4005f5c6: the
        # emulator's project was never saved, so stock offers the slot list instead) is seen
        # up (smp_question_up 1); its YES is the question's (it closes, no menu); back on the
        # page, YES opens the menu, NO closes it
        if "smp_question_up" in lay:
            kit = 0x4210C08C
            Q, H, S = lay["smp_question_up"], lay["smp_held_lo"], lay["slc_state"]
            qs = (f"wait:3,poke:{kit + 52 + 0xDE:#x}:0c,wait:4,tap:2,wait:6,call:{Q:#x},press:25,wait:2,yes,"
                  f"wait:4,mem:{H:#x}:4,release:25,wait:6,mem:{S:#x}:4,mem:{H:#x}:4,press:17,wait:2,tap:8,"
                  f"wait:2,release:17,wait:20,png:q,call:{Q:#x},yes,wait:30,mem:{S:#x}:4,call:{Q:#x},tap:2,"
                  f"wait:6,yes,wait:6,png:m,mem:{S:#x}:4,no,wait:6,mem:{S:#x}:4,"
                  # v0.41 (the owner, v0.40: "YES opens the slice menu, sometimes" while saving):
                  # FUNC + SETTINGS, YES, and a YES while SAVING is drawn (its view 0x40206e94 at
                  # the list's end), then one on the message after it (0x40206ddc): both stock's,
                  # no menu; smp_question_up sees both up; the message's YES takes it down
                  f"press:17,wait:2,tap:8,wait:2,release:17,wait:20,yes,wait:3,png:s,call:{Q:#x},yes,wait:3,"
                  f"mem:{S:#x}:4,wait:15,png:e,call:{Q:#x},yes,wait:6,mem:{S:#x}:4,call:{Q:#x}")
            qjs = work / "question.json"
            q_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--set-d0-at", "0x4005f5c6:0", "--steps", qs,
                     "--png-dir", work / "question", "--json", qjs]

            def q_body(tdir):
                rc, out = run("stock question", q_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and qjs.exists():
                    r = json.loads(qjs.read_text())
                    m = r["memory"]
                    d0 = [c["d0"] for c in r["direct_calls"]]
                    shots = {n: pathlib.Path(r["screens"][n]).read_bytes() for n in ("q", "m")}
                    d0 = d0 + [None] * (6 - len(d0))
                    facts = {"TRIG 1 held: seen held": m[hex(H)] == "02000000",
                             "TRIG 1 + YES: stock's, no menu": int(m[hex(S)], 16) == 0,
                             "let go: nothing held": m[f"{hex(H)}@2"] == "00000000",
                             # v0.41: after the question's YES the save's message is up (ERROR here:
                             # the emulator has no card), and it is a stock popup too, so the
                             # third probe reads 1 (0 on v0.30..v0.40, which saw only the question)
                             "the question seen up; then the save's message": d0[:3] == [0, 1, 1],
                             "its YES the question's: no menu": int(m[f"{hex(S)}@3"], 16) == 0,
                             "then YES on the page opens the menu, NO closes it":
                             int(m[f"{hex(S)}@4"], 16) != 0 and int(m[f"{hex(S)}@5"], 16) == 0,
                             "the question drawn": shots["q"] != shots["m"],
                             # v0.41
                             "SAVING seen up: YES on it is stock's, no menu": d0[3] == 1 and int(m[f"{hex(S)}@6"], 16) == 0,
                             "the message after it seen up: its YES takes it down, no menu":
                             d0[4] == 1 and d0[5] == 0 and int(m[f"{hex(S)}@7"], 16) == 0}
                    good = all(facts.values())
                    why = f"{facts} d0={d0} mem={m}"
                return good, ("a stock question's YES is the question's; TRIG + YES is stock's; the page's "
                              "own YES still opens its menu; SAVING's and its message's keys are stock's" if good else why)
            later("question", "stock questions and held keys (ColdFire)", "stock questions and held keys (ColdFire)", [q_cmd, sorted(EMU_ENV.items())], q_body)

        # 6j2. v0.79: none of our screens draws over a stock dialog (an idea from w0ts's DN2 Wishes
        # fork). Run A: the RECORDER open (FUNC + VOICE), then FUNC + SETTINGS's SAVE ALL question
        # (d0 forced at 0x4005f5c6, as 6j). Run B: the same question with nothing of ours open. The
        # RECORDER drawn (A's screen before the question differs from B's page); the question up in
        # both (smp_question_up); A's screen under the question exactly B's: nothing of ours over it
        if "smp_question_up" in lay and "rec_overlay" in lay:
            Q = lay["smp_question_up"]
            qopen = "press:17,wait:2,tap:8,wait:2,release:17,wait:20"
            da = f"wait:5,press:17,wait:3,tap:49,wait:3,release:17,wait:10,png:rec,{qopen},png:q,call:{Q:#x}"
            db = f"wait:5,png:page,{qopen},png:q,call:{Q:#x}"
            djs = {k: work / f"dialogs{k}.json" for k in "ab"}
            d_cmds = {k: [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--set-d0-at", "0x4005f5c6:0", "--steps", st,
                          "--png-dir", work / f"dialogs{k}", "--json", djs[k]]
                      for k, st in (("a", da), ("b", db))}

            def dl_body(tdir):
                got = {}
                for k in "ab":
                    rc, out = run(f"dialogs {k}", d_cmds[k], logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not djs[k].exists():
                        return False, out[-800:]
                    r = json.loads(djs[k].read_text())
                    got[k] = ({n: pathlib.Path(p_).read_bytes() for n, p_ in r["screens"].items()},
                              [c["d0"] for c in r["direct_calls"]])
                (sa, qa), (sb, qb) = got["a"], got["b"]
                facts = {"the RECORDER drawn over the page": sa["rec"] != sb["page"],
                         "the question up in both runs": qa == [1] and qb == [1],
                         "under the question, the screen is stock's alone": sa["q"] == sb["q"]}
                good = all(facts.values())
                return good, ("with the RECORDER open, a stock question is drawn exactly as with nothing of ours "
                              "open" if good else f"{facts} q={qa},{qb}")
            later("dialogs", "nothing of ours over a stock dialog (ColdFire)",
                  "nothing of ours over a stock dialog (ColdFire)", [d_cmds["a"], d_cmds["b"], sorted(EMU_ENV.items())], dl_body)

        # 6j3. v0.80: stock's pop-up strip over our pages (v0.79's known issue: KEYBOARD's "KB Octave" /
        # scale pop-up hidden under a mod page). Run A: the RECORDER open, then KEYBOARD (tap 18); run B:
        # KEYBOARD on the stock page. The strip (x 17..127, the top 10 rows) must be pixel for pixel B's,
        # and must have changed in A (the pop-up drawn). v0.79 fails it: the RECORDER covers the strip
        if "smp_question_up" in lay and "rec_overlay" in lay:
            pa = "wait:5,press:17,wait:3,tap:49,wait:3,release:17,wait:10,png:rec,tap:18,wait:4,png:p1,wait:6,png:p2"
            pb = "wait:5,png:page,tap:18,wait:4,png:p1,wait:6,png:p2"
            pjs = {k: work / f"popup{k}.json" for k in "ab"}
            p_cmds = {k: [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", st, "--png-dir", work / f"popup{k}", "--json", pjs[k]]
                      for k, st in (("a", pa), ("b", pb))}

            def pop_body(tdir):
                from PIL import Image                   # noqa: PLC0415
                shots = {}
                for k in "ab":
                    rc, out = run(f"popup {k}", p_cmds[k], logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not pjs[k].exists():
                        return False, out[-800:]
                    shots[k] = json.loads(pjs[k].read_text())["screens"]

                def strip(path):
                    im = Image.open(path).convert("L")
                    sc = im.size[0] // 128
                    return [[im.getpixel((x * sc + sc // 2, y * sc + sc // 2)) > 128 for x in range(17, 128)]
                            for y in range(10)]
                facts = {"the pop-up drawn over the RECORDER": strip(shots["a"]["p2"]) != strip(shots["a"]["rec"]),
                         "pixel for pixel the stock page's pop-up": strip(shots["a"]["p2"]) == strip(shots["b"]["p2"]),
                         "so too while it slides in": strip(shots["a"]["p1"]) == strip(shots["b"]["p1"])}
                good = all(facts.values())
                return good, ("KEYBOARD's pop-up over the RECORDER is drawn exactly as over a stock page, sliding "
                              "in and up" if good else str(facts))
            later("popup", "stock's pop-up over our pages (ColdFire)",
                  "stock's pop-up over our pages (ColdFire)", [p_cmds["a"], p_cmds["b"], sorted(EMU_ENV.items())], pop_body)

        # 6j4. v0.80: SLCE / LEN read-outs as the Digitakt II's ("Slice Select=7"): track 1 on SLICE, knob E
        # (SLCE) then F (LEN) each call stock's pop-up once, with its own text; knob A (TUNE) calls it not; the
        # title strip shows each and stock's countdown takes it away
        if "sl_readouts" in lay and "smp_question_up" in lay:
            kit_ = 0x4210C08C
            snd_ = kit_ + 52
            R_ = lay["sl_readouts"]
            ro = (f"wait:3,poke:{snd_ + 0xDE:#x}:0d,poke:{snd_ + 0x6A:#x}:0000,wait:4,tap:2,wait:8,png:page,"
                  f"spin:4:1,wait:4,png:e1,wait:6,png:e2,mem:{R_:#x}:4,spin:5:1,wait:4,png:f1,wait:6,png:f2,"
                  f"mem:{R_:#x}:4,spin:0:1,wait:10,mem:{R_:#x}:4,wait:300,png:gone,mem:{R_:#x}:4")
            rjs = work / "readout.json"
            r_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ro, "--png-dir", work / "readout", "--json", rjs]

            def ro_body(tdir):
                from PIL import Image                   # noqa: PLC0415
                rc, out = run("slice read-outs", r_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not rjs.exists():
                    return False, out[-800:]
                r = json.loads(rjs.read_text())
                m = r["memory"]
                k_ = f"{R_:#x}"
                n = [int(m[k_], 16)] + [int(m[f"{k_}@{i}"], 16) for i in (1, 2, 3)]
                sh = r["screens"]

                def strip(name):
                    im = Image.open(sh[name]).convert("L")
                    sc = im.size[0] // 128
                    return [[im.getpixel((x * sc + sc // 2, y * sc + sc // 2)) > 128 for x in range(17, 128)]
                            for y in range(10)]
                facts = {"SLCE: one read-out": n[0] == 1, "LEN: one more": n[1] == 2,
                         "TUNE: none": n[2] == 2 and n[3] == 2,
                         "SLCE's text in the title bar": strip("e2") != strip("page"),
                         "LEN's, another text": strip("f2") != strip("e2") and strip("f2") != strip("page"),
                         "shown as it slides in": strip("e1") != strip("page"),
                         "stock's countdown ends it": strip("gone") not in (strip("e2"), strip("f2"))}
                good = all(facts.values())
                return good, ("SLCE and LEN each show their read-out in the title bar once a turn, other knobs none"
                              if good else f"{facts} n={n}")
            later("readout", "SLCE / LEN read-outs (ColdFire)", "SLCE / LEN read-outs (ColdFire)",
                  [r_cmd, sorted(EMU_ENV.items())], ro_body)

        # 6k. v0.30: MACHINE SEL from one sample machine to another keeps SAMP (owner: the stock
        # commit resets the sound to the new machine's defaults, SAMP to OFF). Track 1 on
        # ONESHOT with SAMP 5; MACHINE SEL, DOWN, YES: the next sample machine, SAMP still 5
        if "smp_machine_commit" in lay:
            kit = 0x4210C08C
            sa, ty = kit + 52 + 20 + 2 * 43, kit + 52 + 0xDE
            ks = (f"wait:3,poke:{ty:#x}:08,poke:{sa:#x}:0500,wait:4,tap:2,wait:6,func-src,wait:20,down,wait:4,"
                  f"yes,wait:20,types,mem:{sa:#x}:2")
            kjs = work / "keepsamp.json"
            k_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ks, "--png-dir", work / "keepsamp", "--json", kjs]

            def k_body(tdir):
                rc, out = run("keep SAMP", k_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and kjs.exists():
                    r = json.loads(kjs.read_text())
                    m = r["memory"]
                    types = m.get("types@0") or [None]
                    facts = {"the next sample machine chosen": types[0] == 9,
                             "SAMP kept": m.get(hex(sa)) == "0500"}
                    good = all(facts.values())
                    why = f"{facts} types={types} mem={m}"
                return good, ("MACHINE SEL from ONESHOT to the next sample machine keeps SAMP" if good else why)
            later("keepsamp", "SAMP kept across sample machines (ColdFire)", "SAMP kept across sample machines (ColdFire)", [k_cmd, sorted(EMU_ENV.items())], k_body)

        # 6k2. v0.78 (owner): a track switched to PERC or a Monomachine machine starts on VOICES 1
        # (the VOICE SETUP page's own setter); one already there keeps what the user set. Run A:
        # track 1 from a stock machine (type 3) to PERC (5) by MACHINE SEL: DYN (0) before, 1 after,
        # track 2 untouched. Run B (its own emulator: a second MACHINE SEL in one run loses FUNC's
        # release): track 1 on a Monomachine machine (6) with VOICES set to 3 by the page's setter,
        # MACHINE SEL on to the next Monomachine machine (7): still 3
        if "vc_track_voices" in lay:
            kit = 0x4210C08C
            ty = kit + 52 + 0xDE
            rv, cs, sv = lay["vc_track_voices"], lay["vc_cfg_seen"], 0x40029094
            va = (f"wait:3,poke:{ty:#x}:03,wait:4,tap:2,wait:6,call:{rv:#x}:0,call:{rv:#x}:1,"
                  f"func-src,wait:20,down,wait:4,yes,wait:20,types,call:{rv:#x}:0,call:{rv:#x}:1")
            vb = (f"wait:3,poke:{ty:#x}:06,wait:4,tap:2,wait:6,call:{rv:#x}:0,call:{sv:#x}:long@{cs:#x}:0:3,"
                  f"call:{rv:#x}:0,func-src,wait:20,down,wait:4,yes,wait:20,types,call:{rv:#x}:0")
            # Run C (v0.78, owner 2026-11-29: SLICE too): the rule itself, vc_one_voice (rec.c), asked for
            # every machine type in MACHINE SEL's list on the compiled build. (Reaching SLICE through the
            # menu here is not possible: the harness's power-on snapshot is a v0.14 boot whose MACHINE SEL
            # list has no SLICE or FLEX; the machine sweep, from the build's own power-on, picks both.)
            # Runs A and B hold that the commit gives VOICES 1 where the rule says so
            from dnfw.waverider import coldfire as _cfw          # noqa: PLC0415
            _order = list(_cfw.LIST_NEW)
            vo = lay["vc_one_voice"]
            vc = "wait:3," + ",".join(f"call:{vo:#x}:{t}" for t in _order)
            # Runs D to G (v1.16, Q-D-35: back on a stock machine the track stayed on one voice): track 1
            # on PERC (5) at VOICES 1, MACHINE SEL up to the stock machine before it (3). D: the VOICES kept
            # when PERC took the track (vc_back[0] poked to 3, from the snapshot's playing pattern, this
            # project) comes back. E: nothing kept (0xFF), the track stays on 1. F and G (audit F63): kept on
            # another pattern (stays on 1, and 3 stays kept for that one), or before another project came
            # (stays on 1, and is forgotten)
            vbk, vbp, vbj = lay["vc_back"], lay["vc_back_pat"], lay["vc_back_prj"]
            vr = 0x4121898C                     # pattern 1's; each run reads that it is the one playing

            def v_back(pokes):
                return (f"wait:3,mem:0x42c5a9a0:4,poke:{ty:#x}:05,{pokes}wait:4,tap:2,wait:6,call:{rv:#x}:0,"
                        f"call:{sv:#x}:long@{cs:#x}:0:1,call:{rv:#x}:0,func-src,wait:20,up,wait:4,yes,wait:20,"
                        f"types,call:{rv:#x}:0,mem:{vbk:#x}:1")
            vd = v_back(f"poke:{vbk:#x}:03,poke:{vbp:#x}:{vr:08x},")
            ve = v_back("")
            vf = v_back(f"poke:{vbk:#x}:03,poke:{vbp:#x}:{vr + 122478:08x},")
            vg = v_back(f"poke:{vbk:#x}:03,poke:{vbp:#x}:{vr:08x},poke:{vbj:#x}:00000007,")
            vjs = {k: work / f"voices1{k}.json" for k in "abcdefg"}
            v_cmds = {k: [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                          "--snapshot", snap, "--steps", st, "--png-dir", work / f"voices1{k}", "--json", vjs[k]]
                      for k, st in (("a", va), ("b", vb), ("c", vc), ("d", vd), ("e", ve), ("f", vf), ("g", vg))}

            def v_body(tdir):
                got, mem = {}, {}
                for k in "abcdefg":
                    rc, out = run(f"one voice {k}", v_cmds[k], logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not vjs[k].exists():
                        return False, out[-800:]
                    r = json.loads(vjs[k].read_text())
                    fn = vo if k == "c" else rv
                    c = [x["d0"] for x in r.get("direct_calls", []) if int(x["fn"], 16) == fn]
                    ty_ = next((v for n_, v in r["memory"].items() if n_.startswith("types@")), None)   # by its order
                    got[k] = (c + [None] * 4, (ty_ or [None])[0])
                    mem[k] = r["memory"]
                (ca, ta), (cb, tb), (cc, _tc) = got["a"], got["b"], got["c"]
                kept = {k: str(mem[k].get(hex(vbk))) for k in "defg"}
                pat_ok = all(int(str(mem[k].get("0x42c5a9a0")), 16) == vr for k in "defg")
                back = {k: got[k][1] == 3 and got[k][0][1] == 1 for k in "defg"}     # on 1, then on the stock machine
                from dnfw.mnm import machines as _mm                  # noqa: PLC0415
                want = {t: int(t in (5, 13, 32) or t in _mm.TYPES) for t in _order}        # (2026-12-26: 32, SMEAR)
                rule = {t: (1 if cc[i] else 0) if cc[i] is not None else None for i, t in enumerate(_order)}
                facts = {"A: before, track 1 and 2 on DYN": ca[0] == 0 and ca[1] == 0,
                         "A: MACHINE SEL to PERC": ta == 5,
                         "A: then track 1 on VOICES 1, track 2 still DYN": ca[2] == 1 and ca[3] == 0,
                         "B: a Monomachine track set to VOICES 3 by the page's setter": cb[0] == 0 and cb[1] == 3,
                         "B: MACHINE SEL on to the next Monomachine machine keeps VOICES 3": tb == 7 and cb[2] == 3,
                         "C: the rule: one voice for PERC, SLICE, SMEAR and every Monomachine machine, none for any other": rule == want,
                         "D to G: pattern 1 playing; a PERC track on VOICES 1, then a stock machine": pat_ok and all(back.values()),
                         "D: MACHINE SEL back to a stock machine gives back the 3 it had, once": got["d"][0][2] == 3 and kept["d"] == "ff",
                         "E: with nothing kept, it stays on VOICES 1": got["e"][0][2] == 1,
                         "F: kept on another pattern: VOICES 1, and still kept for that one": got["f"][0][2] == 1 and kept["f"] == "03",
                         "G: kept before another project: VOICES 1, and forgotten": got["g"][0][2] == 1 and kept["g"] == "ff"}
                good = all(facts.values())
                return good, ("a track switched to PERC starts on VOICES 1 (track 2 untouched); a Monomachine "
                              "track on VOICES 3 keeps 3 when switched to another; the rule gives one voice to PERC, "
                              "SLICE and the Monomachine machines and to nothing else; back on a stock machine the track "
                              "gets the VOICES it had before, on its own pattern and project only" if good else f"{facts} {got} {kept}")
            later("voices1", "PERC, SLICE and Monomachine tracks start on one voice (ColdFire)",
                  "PERC, SLICE and Monomachine tracks start on one voice (ColdFire)", [v_cmds[k] for k in "abcdefg"] + [sorted(EMU_ENV.items())], v_body)

        # 6m. v0.32: FUNC + turn on our machines' controls (a tester's list; the owner: a control
        # that jumps with FUNC goes on jumping to its next value, one that does not stays put).
        # Stock's jump kept where it is right (PERC's first control, by octaves); a control of
        # choices steps one choice a click the way the knob turned; any other control of ours
        # stays where it was; nothing changes without FUNC, with a stale knob, or on a stock
        # machine. (The emulator's encoders do not move a stock page's value: the setter's own
        # call of smp_quant is made, the knob's last turn poked and its time copied from the UI
        # clock by the stock memcpy.)
        if "smp_knob_at" in lay:
            from dnfw.mnm import machines as MMf      # noqa: PLC0415
            from dnfw.perc import machines as PMf     # noqa: PLC0415
            from dnfw.sampler import machines as SMf  # noqa: PLC0415
            kit = 0x4210C08C
            snd0 = kit + 52
            clock, memcpy = 0x4058E8D4, 0x40134490
            ptch, other = PMf.PARAMS[0][1], PMf.PARAMS[2][1]
            wprs, wlo, wtop = PMf.PARAMS[3][1], PMf.PARAMS[3][2], PMf.PARAMS[3][3]
            w_on = wlo + (95 * 2 * wtop + 127) // 254
            w_off = wlo + (31 * 2 * wtop + 127) // 254
            dwave = MMf.TYPES[MMf.NAMES.index("DPRO-WAVE")]
            q = next(r for r in SMf.QUANT if r[1] == SMf.PLAY_REC and "ONESHOT" in r[0])
            play = SMf.RECORDS[SMf.PLAY_REC][0]
            p_from, p_to = q[3][0], q[3][1]

            rid = {sl: r for r, sl, _lo, _t in PMf.PARAMS}
            rid[play] = SMf.PLAY_REC
            lfo_rec, lfo_slot = 94, 60                # v0.33: an LFO record (stock's, LFO3's first)

            def fcase(ty, slot, old, held, knob, fresh, value):
                s = [f"poke:{snd0 + 0xDE:#x}:{ty:02x}", f"poke:{snd0 + 20 + 2 * slot:#x}:{old:04x}",
                     f"poke:{lay['smp_func_held']:#x}:{held:08x}",
                     f"poke:{lay['smp_knob_d']:#x}:{knob & 0xFFFFFFFF:08x}"]
                s += [f"call:{memcpy:#x}:{lay['smp_knob_at']:#x}:{clock:#x}:4"] if fresh else \
                     [f"poke:{lay['smp_knob_at']:#x}:80000000"]   # (half the clock away: stale)
                r = lfo_rec if slot == lfo_slot else rid[slot]       # (the setter passes the record: v0.33 reads it)
                return s + [f"call:{lay['smp_quant']:#x}:sound0:{slot}:{value:#x}:{r}"]
            cases = [("PERC's first control: stock's octave jump kept", (5, ptch, 0x4000, 1, 1, True, 0x4C00), 0x4C00),
                     ("PERC, another control: it stays put", (5, other, 0x2000, 1, 1, True, 0x7F00), 0x2000),
                     ("DPRO WAVE's WPRS, right: the next choice in one click", (dwave, wprs, w_off << 8, 1, 1, True, 0x0000), w_on << 8),
                     ("DPRO WAVE's WPRS, left: back in one click", (dwave, wprs, w_on << 8, 1, -1, True, 0x7F00), w_off << 8),
                     ("ONESHOT's PLAY, right: the next mode in one click", (8, play, p_from << 8, 1, 1, True, 0x0000), p_to << 8),
                     ("no FUNC: as it is", (5, other, 0x2000, 0, 1, True, 0x2100), 0x2100),
                     ("a stale knob: as it is", (5, other, 0x2000, 1, 1, False, 0x2100), 0x2100),
                     ("a stock machine: as it is", (1, other, 0x2000, 1, 1, True, 0x2100), 0x2100),
                     ("v0.33: an LFO control on PERC: stock's FUNC jump kept", (5, lfo_slot, 0x2000, 1, 1, True, 0x4000), 0x4000),
                     ("v0.33: an LFO control on a Monomachine track: stock's", (dwave, lfo_slot, 0x2000, 1, 1, True, 0x4000), 0x4000),
                     ("v0.33: an LFO control on ONESHOT: stock's", (8, lfo_slot, 0x2000, 1, 1, True, 0x4000), 0x4000)]
            # v0.66 (owner: FM+ DYN's FRQs "jump when func is held"): FUNC + turn on 1FRQ (x.x, 2 k/128)
            # and 2FRQ (x.xx, 4 (k/128)^2) goes to the next whole ratio the knob's way (knob 0, 64, 127;
            # 0, 64, 91, 111, 127), written as the record value nearest that knob (fmt.c mnm_val_for);
            # without FUNC both stay continuous
            dyn = MMf.TYPES[MMf.NAMES.index("FM+DYN")]

            def kn(j, v):
                lo, top = PMf.PARAMS[j][2], PMf.PARAMS[j][3]
                v = min(max(v - lo, 0), top)
                return (v * 254 + top) // (2 * top)

            def val_for(j, k_, t_, d_):
                lo, top = PMf.PARAMS[j][2], PMf.PARAMS[j][3]
                best, bd = -1, 1000
                for v in range(top + 1):
                    kv = (v * 254 + top) // (2 * top)
                    if (kv <= k_) if d_ > 0 else (kv >= k_):
                        continue
                    dd = abs(kv - t_)
                    if dd < bd or (dd == bd and d_ > 0):
                        bd, best = dd, v
                return lo + best

            def at_knob(j, k_):                       # a record value whose knob is K_
                lo, top = PMf.PARAMS[j][2], PMf.PARAMS[j][3]
                return next(lo + v for v in range(top + 1) if (v * 254 + top) // (2 * top) == k_)
            for j, nm, start, d_, tgt in ((0, "1FRQ", 30, 1, 64), (0, "1FRQ", 64, 1, 127), (0, "1FRQ", 30, -1, 0),
                                          (4, "2FRQ", 64, 1, 91), (4, "2FRQ", 91, 1, 111), (4, "2FRQ", 100, -1, 91),
                                          (4, "2FRQ", 127, 1, None)):
                old_v = at_knob(j, start)
                want = (old_v << 8) if tgt is None else (val_for(j, kn(j, old_v), tgt, d_) << 8)
                cases.append((f"v0.66: FM+ DYN {nm} at knob {start}, FUNC + turn {'right' if d_ > 0 else 'left'}: "
                              + ("stays at the end" if tgt is None else f"knob {tgt}"),
                              (dyn, PMf.PARAMS[j][1], old_v << 8, 1, d_, True, ((old_v + d_) & 0xFF) << 8), want))
            o1 = at_knob(0, 30)
            cases.append(("v0.66: FM+ DYN 1FRQ without FUNC: continuous, as it is",
                          (dyn, PMf.PARAMS[0][1], o1 << 8, 0, 1, True, (o1 + 1) << 8), (o1 + 1) << 8))
            fs = ["wait:3"]
            for _n, args, _w in cases:
                fs += fcase(*args)
            fs += [f"poke:{lay['smp_func_held']:#x}:00000000", f"poke:{snd0 + 0xDE:#x}:01", "wait:4"]
            fjs = work / "functurn.json"
            f_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ",".join(fs), "--png-dir", work / "functurn", "--json", fjs]

            def f_body(tdir):
                rc, out = run("FUNC + turn", f_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and fjs.exists():
                    calls = [c for c in json.loads(fjs.read_text())["direct_calls"]
                             if int(str(c.get("fn", "0")), 0) == lay["smp_quant"]]
                    got = [c["d0"] & 0xFFFF for c in calls]
                    facts = {n: (g == w) for (n, _a, w), g in zip(cases, got)}
                    good = len(got) == len(cases) and all(facts.values())
                    why = f"{facts} got={[hex(g) for g in got]}"
                return good, ("FUNC + turn: PERC's first control keeps stock's octave jumps; other controls of ours "
                              "stay put; choices step one a click either way (WPRS, PLAY); no change without FUNC, "
                              "with a stale knob, or on a stock machine" if good else why)
            later("functurn", "FUNC + turn (ColdFire)", "FUNC + turn (ColdFire)", [f_cmd, sorted(EMU_ENV.items())], f_body)

        # 6m2. v0.55 (owner: "add the recorded buffers (1-8) to the end of the project RAM list"):
        # SAMP on a sample machine goes on past 127 to the eight FLEX buffers (their codes,
        # BUF_SAMP0 + 2 b). The knob (the setter's own call of smp_quant, the knob's last turn
        # poked fresh): 127 -> B1, B1 -> B2, B1 -> 127, B8 held, 5 -> 6 and 122 -> 123 as before, a
        # stale knob as before. Knob D at 127 turned right by the panel's encoder (the stock knob
        # stops at the record's 127: smp_ui_pop takes it on): B1, the list up on it, naming the
        # buffer; DOWN B2, UP B1, UP 127 (smp_set_samp's write past the record, through smp_quant)
        if "rt_buf_code" in lay:
            from dnfw.sampler import machines as SMp   # noqa: PLC0415
            kit = 0x4210C08C
            snd0 = kit + 52
            samp0 = snd0 + 20 + 2 * 43
            clock, memcpy = 0x4058E8D4, 0x40134490
            srec = SMp.SAMP_REC
            b1, b2, b8 = SMp.BUF_SAMP0, SMp.BUF_SAMP0 + 2, SMp.BUF_SAMP0 + 14

            def pcase(ty, old, knob, fresh, value):
                q = [f"poke:{snd0 + 0xDE:#x}:{ty:02x}", f"poke:{samp0:#x}:{old:04x}",
                     f"poke:{lay['smp_knob_d']:#x}:{knob & 0xFFFFFFFF:08x}"]
                q += [f"call:{memcpy:#x}:{lay['smp_knob_at']:#x}:{clock:#x}:4"] if fresh else \
                     [f"poke:{lay['smp_knob_at']:#x}:80000000"]
                return q + [f"call:{lay['smp_quant']:#x}:sound0:43:{value:#x}:{srec}"]
            pcases = [("127, right: B1", (8, 0x7F00, 1, True, 0x8000), b1 << 8),
                      ("B1, right: B2", (8, b1 << 8, 1, True, (b1 + 1) << 8), b2 << 8),
                      ("B1, left: 127", (8, b1 << 8, -1, True, (b1 - 1) << 8), 0x7F00),
                      ("B8, right: held", (8, b8 << 8, 1, True, (b8 + 1) << 8), b8 << 8),
                      ("STRETCH B1, right: B2", (10, b1 << 8, 1, True, (b1 + 1) << 8), b2 << 8),
                      ("B001, left: held, the bank's first", (8, 0x0140, -1, True, 0x0040), 0x0140),
                      ("5, right: 6 (as before)", (8, 0x0500, 1, True, 0x0600), 0x0600),
                      ("122, right: 123 (as before)", (8, 0x7A00, 1, True, 0x7B00), 0x7B00),
                      ("a stale knob: as it is", (8, 0x7F00, 1, False, 0x7F00), 0x7F00)]
            ps = ["wait:3"] + [f"poke:{kit + 52 + 1163 * t + 0xDE:#x}:08" for t in range(16)]
            for _n, args, _w in pcases:
                ps += pcase(*args)
            # the list and the pages, buffer 1 holding a take (its bytes poked), the others empty
            # (rt_on follows the pool's directory: smp_dir_ok set first, then the take's bytes)
            ps += [f"poke:{lay['smp_dir_ok']:#x}:00000001", "wait:4", f"poke:{lay['rt_play']:#x}:" + "00" * 8,
                   f"poke:{lay['rt_rbytes']:#x}:00001000" + "00000000" * 15,
                   f"poke:{snd0 + 0xDE:#x}:08", f"poke:{samp0:#x}:1400", f"poke:{lay['smp_knob_at']:#x}:80000000",
                   "wait:6", "tap:2", "wait:10", "spin:3:24", "wait:4", "spin:3:24", "wait:20",   # (the first turn only ends the knob's rest)
                   f"mem:{samp0:#x}:2", "png:list_bank", "right", "wait:8", "png:list_b1",
                   f"mem:{samp0:#x}:2", f"mem:{lay['smp_lst_open']:#x}:4",
                   "down", "wait:8", "png:list_b2", f"mem:{samp0:#x}:2",
                   "up", "wait:8", f"mem:{samp0:#x}:2", "up", "wait:8", f"mem:{samp0:#x}:2",
                   "right", "wait:8", f"mem:{samp0:#x}:2", "left", "wait:8", f"mem:{samp0:#x}:2",
                   "no", "wait:8", f"poke:{lay['smp_samp_turned']:#x}:80000000",   # (no turn: the list stays shut)
                   f"poke:{samp0:#x}:{b1:02x}00", f"poke:{lay['smp_overlay_dirty']:#x}:00000001",
                   "wait:10", "png:page1_b1", "tap:2", "wait:10", "png:page2_b1",
                   f"poke:{samp0:#x}:{b2:02x}00", f"poke:{lay['smp_overlay_dirty']:#x}:00000001", "wait:10",
                   "png:page2_b2", f"mem:{lay['rt_on']:#x}:4", f"mem:{lay['rt_rbytes']:#x}:4",
                   f"poke:{snd0 + 0xDE:#x}:01", "wait:4"]
            pjs = work / "flexpool.json"
            p_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ",".join(ps), "--png-dir", work / "flexpool", "--json", pjs]

            def p_body(tdir):
                rc, out = run("FLEX buffers in the list", p_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and pjs.exists():
                    r = json.loads(pjs.read_text())
                    calls = [c for c in r["direct_calls"] if int(str(c.get("fn", "0")), 0) == lay["smp_quant"]]
                    got = [c["d0"] & 0xFFFF for c in calls]
                    facts = {n: (g == w) for (n, _a, w), g in zip(pcases, got)}
                    m = r["memory"]
                    lo, sp = hex(lay["smp_lst_open"]), hex(samp0)
                    sh = {n: pathlib.Path(r["screens"][n]).read_bytes() if n in r["screens"] else b""
                          for n in ("list_b1", "list_b2", "page1_b1", "page2_b1", "page2_b2")}
                    facts["knob D turned (the panel's encoder): the list up, a few samples on; RIGHT: B1"] = \
                        0x1400 < int(m.get(sp, "0"), 16) <= 0x2400 and m.get(f"{sp}@1") == f"{b1:02x}00" \
                        and int(m.get(lo, "0"), 16) == 1
                    facts["DOWN: B2, UP: B1, UP: 127, RIGHT: B1, LEFT: 127"] = [m.get(f"{sp}@{k}") for k in range(3, 8)] == \
                        [f"{b2:02x}00", f"{b1:02x}00", "7f00", f"{b1:02x}00", "7f00"]
                    facts["each view drawn, B1 and B2 told apart (FLEX BUF 1 holding its take, FLEX EMPTY 2)"] = \
                        all(sh.values()) and len(set(sh.values())) == 5 and \
                        m.get(hex(lay["rt_on"])) == "00000001" and m.get(hex(lay["rt_rbytes"])) == "00001000"
                    good = len(got) == len(pcases) and all(facts.values())
                    why = f"{facts} got={[hex(g) for g in got]} mem={m}"
                return good, ("SAMP's knob stays in its bank and goes on past its 127 to the FLEX buffers B1..B8, the "
                              "list the same; in the list RIGHT goes to them and LEFT back; a stale knob as before; the list and both pages name the buffer" if good else why)
            later("flexpool", "FLEX buffers in every sample machine's SAMP (ColdFire)",
                  "FLEX buffers in every sample machine's SAMP (ColdFire)", [p_cmd, sorted(EMU_ENV.items())], p_body)

        # 6n. v0.32: the DSP load meter. smp_dsp_load gives the last half second's peak (the
        # idle packets' unit 18, permille) in percent, rounded, and -1 when none came in the last
        # second; a PERC page with FUNC held draws it in the tempo's place
        if "smp_dsp_load" in lay:
            kit = 0x4210C08C
            ms = ["wait:3", f"poke:{kit + 52 + 0xDE:#x}:05", "wait:20", "png:tempo",
                  f"poke:{lay['smp_load_peak']:#x}:00000274",                  # 628 permille
                  # (the emulator runs no audio periods: the clock and the packet's time are set)
                  f"poke:{lay['smp_periods']:#x}:00001000", f"poke:{lay['smp_load_seen']:#x}:00000fff",
                  f"call:{lay['smp_dsp_load']:#x}",
                  f"poke:{lay['smp_func_held']:#x}:00000001", "tap:2", "wait:10", "png:load",   # (a page key: drawn again)
                  f"poke:{lay['smp_func_held']:#x}:00000000",
                  f"poke:{lay['smp_load_seen']:#x}:00000000",
                  f"call:{lay['smp_dsp_load']:#x}", "wait:4"]
            mjs = work / "meter.json"
            m_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ",".join(ms), "--png-dir", work / "meter", "--json", mjs]

            def m_body(tdir):
                rc, out = run("load meter", m_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and mjs.exists():
                    r = json.loads(mjs.read_text())
                    d0 = [c["d0"] for c in r["direct_calls"] if int(str(c["fn"]), 0) == lay["smp_dsp_load"]]
                    shots = {k: pathlib.Path(v).read_bytes() for k, v in r["screens"].items()}
                    facts = {"628 permille reads 63 %": d0[:1] == [63],
                             "none in the last second reads -1": d0[1:2] == [-1],
                             "FUNC held draws something else in the tempo's place": shots.get("tempo") != shots.get("load")}
                    good = len(d0) == 2 and all(facts.values())
                    why = f"{facts} d0={d0}"
                return good, ("the DSP load meter: the half second's peak in percent, none when the DSP is "
                              "silent; drawn in place of the tempo while FUNC is held" if good else why)
            later("meter", "DSP load meter (ColdFire)", "DSP load meter (ColdFire)", [m_cmd, sorted(EMU_ENV.items())], m_body)

        # 6o. v0.33: MACHINE SEL to a Monomachine machine gives it its own start (dnfw.mnm's
        # DEFAULTS: SID on PULS, PW at the middle), not the shared records' defaults. A real
        # MACHINE SEL first (6k's: ONESHOT to the next sample machine; its commit's arguments
        # kept), then the commit called again for track 1 to SID: its eight records' words
        if "smp_machine_commit" in lay:
            from dnfw.mnm import machines as MMo     # noqa: PLC0415
            from dnfw.perc import machines as PMo    # noqa: PLC0415
            from dnfw.perc import live as PLo        # noqa: PLC0415
            kit = 0x4210C08C
            snd0 = kit + 52
            sa, ty = snd0 + 20 + 2 * 43, snd0 + 0xDE
            sid = MMo.TYPES[MMo.NAMES.index("SID 6581")]
            cm = lay["smp_machine_commit"]
            want = [PLo.knob_word(x, top, lo) for (_r, _s, lo, top), x in zip(PMo.PARAMS, MMo.DEFAULTS["SID 6581"])]
            os_ = (f"wait:3,poke:{ty:#x}:08,poke:{sa:#x}:0500,wait:4,tap:2,wait:6,func-src,wait:20,down,wait:4,"
                   f"yes,wait:20,call:{cm:#x}:arg1@{cm:#x}:0:{sid}:arg4@{cm:#x}:arg5@{cm:#x},wait:10,types,"
                   + ",".join(f"mem:{snd0 + 20 + 2 * sl:#x}:2" for _r, sl, _lo, _t in PMo.PARAMS))
            # v1.22: the same commit with FUNC held within 100 ms of a knob's turn: fmt.c's func_kind held the machine's own
            # start still, as if the knob had asked for it (v1.21-t1 fails this)
            held = "smp_knob_at" in lay and "smp_func_held" in lay and "smp_knob_d" in lay
            if held:
                os_ += (f",call:{cm:#x}:arg1@{cm:#x}:0:8:arg4@{cm:#x}:arg5@{cm:#x},wait:4,poke:{lay['smp_func_held']:#x}:00000001,"
                        f"poke:{lay['smp_knob_d']:#x}:00000001,copy:{lay['smp_knob_at']:#x}:0x4058E8D4,"
                        f"call:{cm:#x}:arg1@{cm:#x}:0:{sid}:arg4@{cm:#x}:arg5@{cm:#x},poke:{lay['smp_func_held']:#x}:00000000,wait:6,types,"
                        + ",".join(f"mem:{snd0 + 20 + 2 * sl:#x}:2" for _r, sl, _lo, _t in PMo.PARAMS))
            ojs = work / "mnmdefaults.json"
            o_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--args-at", hex(cm), "--steps", os_, "--png-dir", work / "mnmdefaults",
                     "--json", ojs]

            def o_body(tdir):
                rc, out = run("mnm defaults", o_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and ojs.exists():
                    m = json.loads(ojs.read_text())["memory"]
                    types = m.get("types@0") or [None]
                    got = [int(m.get(f"{snd0 + 20 + 2 * sl:#x}", "0") or "0", 16) for _r, sl, _lo, _t in PMo.PARAMS]
                    facts = {"track 1 is SID": types[0] == sid, "its eight controls at SID's own start": got == want}
                    if held:
                        got2 = [int(next((v for k, v in m.items() if k.startswith(f"{snd0 + 20 + 2 * sl:#x}@")), "0"), 16) for _r, sl, _lo, _t in PMo.PARAMS]
                        facts["v1.22: and with FUNC held just after a knob's turn"] = got2 == want
                        got = got + got2
                    good = all(facts.values())
                    why = f"{facts} got={[hex(g) for g in got]} want={[hex(w) for w in want]} types={types}"
                return good, ("MACHINE SEL to SID: its eight controls at its own start (PULS, PW at the middle), with FUNC held just after a knob's turn too"
                              if good else why)
            later("mnmdefaults", "Monomachine start values (ColdFire)", "Monomachine start values (ColdFire)", [o_cmd, sorted(EMU_ENV.items())], o_body)

        # 6p. v0.33: our overlays let go when the page under them goes (docs/freeze-hunt.md).
        # The sample list opened on track 1 (a SAMP turn), then TRK + [TRIG 2] to track 2, a
        # stock machine: the next UP is not the list's (it closes); then MACHINE SEL in and
        # out (FUNC + SRC, NO), and YES on a SLICE track's page still answers (its menu, or
        # NO SAMPLE ON SAMP)
        if "smp_lst_open" in lay and "smp_held_lo" in lay:
            from dnfw.sampler import machines as SMp    # noqa: PLC0415
            kit = 0x4210C08C
            snd0, snd1 = kit + 52, kit + 52 + 1163
            srec = SMp.RECORDS[SMp.SAMP_REC][0]
            lo_ = lay["smp_lst_open"]
            hs = [f"wait:3,poke:{snd0 + 0xDE:#x}:08,poke:{snd1 + 0xDE:#x}:00,poke:{snd0 + 0x6A:#x}:0200",
                  "wait:4,tap:2,wait:8",
                  f"call:{lay['smp_quant']:#x}:sound0:{srec}:{3 << 8:#x}:{SMp.SAMP_REC}",
                  f"poke:{snd0 + 0x6A:#x}:0300,poke:{lay['smp_overlay_dirty']:#x}:00000001,wait:10,png:h0,mem:{lo_:#x}:4",
                  "press:16,wait:2,press:26,wait:3,release:26,wait:2,release:16,wait:10,mem:0x42431a6c:1",
                  f"up,wait:6,mem:{lo_:#x}:4,png:h1",
                  "press:16,wait:2,press:25,wait:3,release:25,wait:2,release:16,wait:10",
                  f"poke:{snd0 + 0xDE:#x}:0d,poke:{snd0 + 0x6A:#x}:0000,wait:4,tap:2,wait:8",
                  "func-src,wait:20,no,wait:10,png:h2,yes,wait:8,png:h3"]
            hjs = work / "hooks.json"
            h_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", ",".join(hs), "--png-dir", work / "hooks", "--json", hjs]

            def h_body(tdir):
                rc, out = run("hooks let go", h_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and hjs.exists():
                    r = json.loads(hjs.read_text())
                    m = r["memory"]
                    sh = {n: pathlib.Path(r["screens"][n]).read_bytes() for n in ("h2", "h3")}
                    facts = {"the list opens on track 1": int(m[hex(lo_)], 16) == 1,
                             "TRK + [TRIG 2]: track 2": int(m["0x42431a6c"], 16) == 1,
                             "UP there: the list closed, not taking it": int(m[f"{hex(lo_)}@2"], 16) == 0,
                             "after MACHINE SEL in and out, YES on a SLICE page answers": sh["h2"] != sh["h3"]}
                    good = all(facts.values())
                    why = f"{facts} mem={m}"
                return good, ("the sample list lets go when another track is active; YES on a SLICE page "
                              "answers after MACHINE SEL" if good else why)
            later("hooks", "overlays let go (ColdFire)", "overlays let go (ColdFire)", [h_cmd, sorted(EMU_ENV.items())], h_body)

        # 6r. v0.35: MACHINE SEL's columns (flupperich6l, v0.33: with a machine low in our long
        # SRC list chosen, RIGHT showed an empty FLTR column: stock's LEFT / RIGHT keeps the
        # list's top row, and stock's lists never scroll). Track 1 on WaveTone: MACHINE SEL,
        # nine DOWNs to GRID, YES, RIGHT: the FLTR column drawn with MULTI-MODE marked on its
        # first row; LEFT: GRID under the cursor again; RIGHT once more: the same column
        if "colsw" in lay:
            kit = 0x4210C08C
            ty = kit + 52 + 0xDE
            rs = (f"wait:3,poke:{ty:#x}:01,wait:4,tap:2,wait:6,func-src,wait:20," + "down,wait:3," * 9
                  + "png:r0,yes,wait:20,right,wait:20,png:r1,left,wait:20,png:r2,right,wait:20,png:r3,types,"
                  + "no,wait:10,png:v0,press:2,wait:30,png:v1,release:2,wait:10,png:v2")   # v0.35: SYN held (O14)
            rjs = work / "colsw.json"
            r_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                     "--snapshot", snap, "--steps", rs, "--png-dir", work / "colsw", "--json", rjs]

            def r_body(tdir):
                rc, out = run("machine sel columns", r_cmd, logs, env=EMU_ENV, trace=tdir)
                why, good = out[-800:], False
                if rc == 0 and rjs.exists():
                    import numpy as np                     # noqa: PLC0415
                    from PIL import Image                  # noqa: PLC0415
                    r = json.loads(rjs.read_text())

                    def lit(name, y0, y1, x0=76, x1=116):   # the list column, in screen pixels
                        im = np.array(Image.open(r["screens"][name]).convert("L")) > 128
                        k = im.shape[1] // 128
                        return float(im[y0 * k:y1 * k, x0 * k:x1 * k].mean())
                    types = r["memory"].get("types@0") or [None]
                    facts = {"track 1 is GRID": types[0] == 12,
                             "RIGHT: the FLTR column's first row marked": lit("r1", 8, 16) > 0.3,
                             "... and its list drawn": lit("r1", 8, 60) > 0.1,
                             "LEFT: the SRC column's bottom row (GRID) marked": lit("r2", 52, 60) > 0.3,
                             "RIGHT again: the same FLTR column": pathlib.Path(r["screens"]["r3"]).read_bytes()
                             == pathlib.Path(r["screens"]["r1"]).read_bytes(),
                             # O14: SYN held long on GRID's page shows its values, let go shows its labels
                             "SYN held: the page changes": pathlib.Path(r["screens"]["v1"]).read_bytes()
                             != pathlib.Path(r["screens"]["v0"]).read_bytes(),
                             "SYN let go: the page as before": pathlib.Path(r["screens"]["v2"]).read_bytes()
                             == pathlib.Path(r["screens"]["v0"]).read_bytes()}
                    good = all(facts.values())
                    why = f"{facts} types={types} lit={lit('r1', 8, 16):.3f}/{lit('r1', 8, 60):.3f}/{lit('r2', 52, 60):.3f}"
                return good, ("MACHINE SEL: RIGHT from GRID shows the FLTR column from its top, LEFT returns "
                              "to GRID; SYN held shows the page's values" if good else why)
            later("colsw", "MACHINE SEL columns, SYN held (ColdFire)", "MACHINE SEL columns, SYN held (ColdFire)", [r_cmd, sorted(EMU_ENV.items())], r_body)

        # 6s. v0.45 (v0.44's BOUNCE froze the unit on MACHINE SEL's YES, and at every power-on of
        # a project holding a BOUNCE track: pages.py wr_label indexed past the Monomachine's label
        # tables and walked absolute 0x000000EE, zero RAM in the emulator, nothing on the unit).
        # Not from ui800M-v014, whose MACHINE SEL rows are v0.14's: boot400M with this build
        # installed (its own rows), the kit given every one of our types at the UI's first draw
        # (the newest on the active track) and booted on; then each track of ours drawn (FLTR,
        # SYN) and every row of LIST_NEW picked through MACHINE SEL's own list. A read below
        # 0x40000000 by code that is not stock's fails, as does EXCEPTION (scripts/emu_machine_boot.py,
        # scripts/emu_machine_sweep.py)
        from dnfw.waverider import coldfire as _cfm     # noqa: PLC0415
        mb_types = sorted(set(_cfm.NEW_TYPES) - set(_cfm.NO_MACHINE), reverse=True)[:16]     # (sixteen tracks: PERC, the lowest, is picked from the list)
        mb_snap, mb_js, ms_js = work / "machines-boot.snap", work / "machines-boot.json", work / "machines.json"
        stock_sec = work / "stock_section_3_MAIN_OS.bin"
        mb_cmd = [a.venv, "-u", "scripts/emu_machine_boot.py", "--build", bdir, "--stock", stock_sec,
                  "--snapshot", ROOT.parent / f"digikit/out/snapshots/dn2-{OS_V}/boot400M.snap",
                  "--types", ",".join(map(str, mb_types)), "--out", mb_snap, "--json", mb_js]
        ms_cmd = [a.venv, "-u", "scripts/emu_machine_sweep.py", "--snapshot", mb_snap, "--stock", stock_sec,
                  "--mod-types", ",".join(map(str, mb_types)), "--list", ",".join(map(str, _cfm.LIST_NEW)),
                  "--png-dir", work / "machines", "--json", ms_js]
        MB_ENV = {**EMU_ENV, "DT2_SYX": str(pathlib.Path(a.stock).resolve())}

        # 2026-12-05 (QA-REPLY-usbmulti-boot-crash): with USB MULTI/MIDI built in, the power-on runs
        # again with USB CONFIG saved as 3 (its own choice), so um_apply(1), mode 5 from a saved 3
        # and the ticked menu item are booted too
        mb3_cmd = ([*mb_cmd[:-4], "--out", work / "machines-boot-usb3.snap", "--json", work / "machines-boot-usb3.json",
                    "--usbcfg", "3"] if "um_on" in lay else None)

        def mb_body(tdir):
            rc, out = run("machines: power-on", mb_cmd, logs, env=MB_ENV, trace=tdir)
            if rc != 0 or "machine boot: PASS" not in out:
                return False, out[-800:]
            if mb3_cmd is not None:
                rc, out = run("machines: power-on, USB CONFIG 3", mb3_cmd, logs, env=MB_ENV, trace=tdir)
                if rc != 0 or "machine boot: PASS" not in out:
                    return False, "USB CONFIG 3: " + out[-800:]
            rc, out = run("machines: MACHINE SEL", ms_cmd, logs, env=MB_ENV, trace=tdir)
            good = rc == 0 and "machine sweep: PASS" in out
            return good, (f"a power-on with types {mb_types} on the tracks, each track of ours drawn, and all "
                          f"{len(_cfm.LIST_NEW)} rows of MACHINE SEL's own list picked: no read below 0x40000000 "
                          "by our code, no EXCEPTION" if good else out[-800:])
        later("machines", "every machine through MACHINE SEL's own list; a power-on with ours on the tracks (ColdFire)",
              "every machine, MACHINE SEL's own list (ColdFire)", [mb_cmd, mb3_cmd, ms_cmd, sorted(MB_ENV.items())], mb_body)

        # 6q. v0.33: the sample pages driven at random (scripts/emu_fuzz_ui.py: SAMP turns,
        # the list, the browser and its menu, page and [TRIG] keys, MACHINE SEL, the machine
        # changed under the page): two seeds, each must finish, fault nothing in our code and
        # answer the last probe. v0.34 (docs/timing-model.md): the audio interrupt fires on
        # its own at its real cadence throughout (digikit's SSI0/eDMA event source, through
        # the real vectors), preempting the mod's UI code as on the unit; a CPU exception,
        # the interrupt no longer delivered, or audio frames overrunning fail the seed. It
        # needs the section the snapshot was booted with beside it (its own build's edits
        # are put back to stock first)
        # v0.38 (blskk's crash): first a fixed arp scenario (a SLICE track at NOTE, the arp on,
        # KEYBOARD's CHORD MEMORY with 12-note chords, keys held while the sequencer ticks, the
        # RECORDER and ARP pages up); the seeds also turn the arp, KEYBOARD and the sequencer; every
        # run fails on a free() of a stack address (emu_waverider_menu.py's stack_frees)
        if "smp_lst_open" in lay:
            snap_sec = pathlib.Path(str(snap) + ".section_3_MAIN_OS.bin")
            fz_cmd = [sys.executable, "scripts/emu_fuzz_ui.py", bdir, "3,7", "--steps", "24",
                      "--venv", a.venv, "--snapshot", snap, "--json", work / "fuzz.json",
                      "--isr-frame", "75000"]

            def fz_body(tdir):
                if not snap_sec.exists():
                    return False, f"missing {snap_sec} (the snapshot's own MAIN OS section): the real-rate interrupt needs it"
                rc, out = run("ui fuzz", fz_cmd, logs, env={**EMU_ENV, "PYTHONPATH": str(ROOT / "src")}, trace=tdir)
                return rc == 0, (out.strip().splitlines()[-1] if rc == 0 else out[-800:])
            later("fuzz", "UI fuzz, two seeds, the audio interrupt at its real rate (ColdFire)", "UI fuzz, two seeds, real-rate ISR (ColdFire)", [fz_cmd, sorted(EMU_ENV.items())], fz_body)

        # 6s. DIRECT JUMP (csrc/jump, docs/jump.md; scripts/emu_jump.py): the sequencer ticked
        # through stock's own ISR, a pattern cued with PTN + TRIG. Off: every tick's sequencer
        # state is stock's (same digest as the stock image's run). On (PTN + YES): the switch
        # within one step of the cue, and from the step after it every track goes on from its
        # own step in the playing pattern, wrapped by its new length (Elektron's rule; per
        # pattern, per track with lengths 5, 7, 3, and after a 12-step pattern's loop and a
        # half into a 16-step one); with equal lengths from PLAY, where stock plays that pattern
        # from PLAY. On, a cue through the sequencer's own cue routine (program changes,
        # chains, songs): stock's. The setting written to its sector, read back at power-on, NO turns
        # it off. v0.40 (owner: "works ~70% of the time", not when rapid-fired): 83 cues one after
        # another at every phase after the previous switch, pairs before one switch, PTN held
        # across two: each at the first step boundary, from where the pattern was (v0.39's code
        # fails 29). No fault anywhere
        if "jmp_on" in lay:
            jdir = work / "jump"
            jdir.mkdir(exist_ok=True)
            jruns = [("off", "pp", True), ("off", "pp", False), ("pc", "pp", False), ("on", "pp", False),
                     ("ref", "pp", True), ("on", "pt", False), ("ref", "pt", True), ("on", "odd", False),
                     ("persist", "pp", False), ("rapid", "pp", False)]
            if "boot_rec" in lay:
                jruns.append(("boot", "pp", False))     # v0.81: the power-on record, PTN + FUNC + NO
            jcmds = [[a.venv, "-u", "scripts/emu_jump.py", "--build", bdir, "--snapshot", snap, "--scenario", sc,
                      "--variant", var, "--png-dir", jdir / "screens", "--json", jdir / f"{sc}_{var}_{'stock' if st else 'build'}.json"]
                     + (["--stock"] if st else []) for sc, var, st in jruns]

            def jump_body(tdir):
                res = {}
                for (sc, var, st), cmd in zip(jruns, jcmds):
                    rc, out = run(f"jump {sc} {var} {'stock' if st else 'build'}", cmd, logs, env=EMU_ENV, trace=tdir)
                    got = re.findall(r"^emu_jump \w+: (\{.*\})$", out, re.M)
                    if not got:
                        return False, f"{sc}/{var}: no result (rc {rc}): {out[-600:]}"
                    res[(sc, var, st)] = json.loads(got[-1])
                    if rc != 0 or res[(sc, var, st)].get("faults"):
                        return False, f"{sc}/{var}: rc {rc}, faults {res[(sc, var, st)].get('faults')}"
                stock_off = res[("off", "pp", True)]["trace_digest"]
                why = []
                if res[("off", "pp", False)]["trace_digest"] != stock_off:
                    why.append("off: the sequencer's state differs from stock's")
                pc = res[("pc", "pp", False)]
                if pc["trace_digest"] != stock_off or pc["jmp"]["jmp_count"] != 0:
                    why.append("a cue not from the PTN view jumped")
                for var in ("pp", "pt", "odd"):
                    on, ref = res[("on", var, False)], res.get(("ref", var, True))
                    if on.get("on") != 1 or not on.get("sector_after_yes", "").startswith("444e3253"):
                        why.append(f"{var}: PTN + YES did not turn it on and write it")
                    sw = on.get("switch_global")
                    if sw is None or on["switch_after_cue_ticks"] > 6 or on["jmp"]["jmp_count"] != 1:
                        why.append(f"{var}: no switch within a step of the cue ({on.get('switch_after_cue_ticks')} ticks)")
                        continue
                    if not on.get("rule_ok"):
                        why.append(f"{var}: after the jump, steps {on.get('rule_bad')} do not go on from the playing pattern's")
                    if ref is not None:
                        after = [g for g in on["steps"] if int(g) > sw]
                        bad = [g for g in after if on["steps"][g] != ref["steps"].get(g)]
                        if bad or len(after) < 20:
                            why.append(f"{var}: after the jump, steps {bad[:4]} are not where stock plays that pattern")
                if not res[("persist", "pp", False)].get("ok"):
                    why.append("the setting did not persist (or wrote outside its sector)")
                rp = res[("rapid", "pp", False)]
                if not rp.get("ok"):
                    why.append(f"rapid fire: {rp.get('n_bad')} of {rp.get('cues')} cues not switched at the next "
                               f"boundary from where the pattern was, e.g. {rp.get('bad', [])[:2]}")
                bt = res.get(("boot", "pp", False))
                if bt is not None and not bt.get("ok"):
                    why.append(f"power-on record: taken {bt.get('boot_rec')}, stock's words {bt.get('boot_want')}; "
                               f"shown by FUNC + NO {bt.get('shown_func_no')}, by PTN + FUNC + NO "
                               f"{bt.get('shown_ptn_func_no')}; writes {bt.get('writes')}")
                on = res[("on", "pp", False)]
                return not why, ("; ".join(why) if why else
                                 f"off and a program-change cue: stock's state every tick; on: switched "
                                 f"{on['switch_after_cue_ticks']} tick(s) after the cue, start step {on['jmp']['jmp_last']}; "
                                 "every track goes on from its own step, wrapped by its new length (per pattern; per "
                                 "track, lengths 5, 7, 3; after a 12-step pattern's loop and a half, start "
                                 f"{res[('on', 'odd', False)]['jmp']['jmp_last']}), and from PLAY where stock plays it; "
                                 "the setting written, read back at power-on, turned off; v0.40: rapid fire, "
                                 f"{res[('rapid', 'pp', False)].get('cues')} cues at every phase after a switch "
                                 "(pairs, PTN held across two), each at the next boundary"
                                 + ("; v0.81: the power-on record taken at the first poll equals stock's boot words "
                                    "and the mirror's count of kits not all FM TONE, shown once by PTN + FUNC + NO (stock's pop-up), "
                                    "not by FUNC + NO alone, nothing written" if bt is not None else ""))
            later("jump", "DIRECT JUMP (ColdFire)", "DIRECT JUMP (ColdFire)", [*jcmds, sorted(EMU_ENV.items())], jump_body)

        # 6m. the working project's mirror (v0.81, QA 2026-12-02, docs/poweron-restore.md): power-on
        # restores the active project from a RAM image dumped to flash at power-off, never from the
        # +Drive. A sound SAVE and LOAD disagree about comes back as a default FM TONE. Here: the
        # live project serialised, 32 sounds given every type, restored by stock's own restore,
        # serialised again: every type back, no default constructor. Controls: stock with -1..4
        # (must pass), stock's LOAD bound with our types (must fail: the step can see a loss)
        mdir = work / "mirror"
        mdir.mkdir(exist_ok=True)
        mruns = [("build", "roundtrip", False, []), ("stock", "roundtrip", True, []),
                 ("negative", "roundtrip", True, ["--types-last", "20"]),
                 ("type", "type", False, []), ("type-stock", "type", True, []),
                 ("type-negative", "type", True, ["--block-save"])]
        mcmds = [[a.venv, "-u", "scripts/emu_mirror.py", "--scenario", sc, "--build", bdir, "--snapshot", snap,
                  "--png-dir", mdir / nm, "--json", mdir / f"{nm}.json"] + (["--stock"] if st else []) + extra
                 for nm, sc, st, extra in mruns]

        def mirror_body(tdir):
            res = {}
            for (nm, _sc, _st, _x), cmd in zip(mruns, mcmds):
                rc, out = run(f"mirror {nm}", cmd, logs, env=EMU_ENV, trace=tdir)
                got = re.findall(r"^emu_mirror \w+: (\{.*\})$", out, re.M)
                if not got:
                    return False, f"{nm}: no result (rc {rc}): {out[-600:]}"
                res[nm] = json.loads(got[-1])
                if res[nm].get("faults"):
                    return False, f"{nm}: faults {res[nm]['faults']}"
            b, s0, neg = res["build"], res["stock"], res["negative"]
            why = []
            if not s0.get("ok"):
                why.append(f"stock control failed: {s0.get('bad')[:3]} defaults {s0.get('defaults')}")
            if neg.get("ok") or not neg.get("bad"):
                why.append("negative control passed: the step cannot see a type lost by LOAD")
            if not b.get("ok"):
                why.append(f"types lost: {b.get('bad')[:4]}, defaults {b.get('defaults')}, "
                           f"restore {b.get('restore_ok')}, converted {b.get('converted')}, kits {b.get('kits')}")
            from dnfw.waverider import coldfire as _cfr           # noqa: PLC0415
            every = [*range(-1, 5), *sorted(set(_cfr.NEW_TYPES) - set(_cfr.NO_MACHINE))]     # stock's, and each of ours that is a machine
            if b.get("types") != every or every[-1] != b.get("types_last"):
                why.append(f"not every type tried: {b.get('types')}")
            t, ts, tn = res["type"], res["type-stock"], res["type-negative"]
            if not ts.get("ok"):
                why.append(f"type: stock control failed: changed {ts.get('changed')}")
            if tn.get("ok") or tn.get("changed"):
                why.append("type: negative control passed: the step cannot see a type that never reaches the mirror")
            if not t.get("ok"):
                why.append(f"type: MACHINE SEL's commit did not reach the mirror: plan {t.get('plan')}, "
                           f"changed {t.get('changed')}, held {t.get('held')}")
            return not why, ("; ".join(why) if why else
                             f"{len(b['types'])} types (-1..20 and {b['types_last']}) on 32 sounds: serialised, restored "
                             "by stock's restore, serialised again: every type back, version 3, kits version 4 and "
                             f"tail magic, 0 default constructors; stock -1..4 the same; stock's bound with ours loses "
                             f"{len(neg['bad'])} (the step sees a loss); MACHINE SEL's commit of types {[ty for _, ty in t['plan']]} "
                             f"reaches the active kit's record (kit {t['kits_changed']}) and nothing else, as stock's "
                             "does; with the mirror's SAVE job stopped it does not (the step sees it)")
        later("mirror", "the working project's mirror: every machine type through SAVE and LOAD (ColdFire)", "the working project's mirror: every machine type through SAVE and LOAD (ColdFire)",
              [*mcmds, sorted(EMU_ENV.items())], mirror_body)

        # 2026-12-25 (owner: CONTROL ALL is a feature): from a page of ours the same knob moves on every track, by its own machine's
        # setting and range, as stock's does (pages.py wr_page, wr_ca_from). From ONESHOT, then PERC, then an FM TONE track; with
        # the lookup as it was a wrong setting moves
        ca_cmds = [[a.venv, "-u", "scripts/emu_mirror.py", "--build", bdir, "--snapshot", snap, "--scenario", "ctrlall",
                    "--machine", str(k), "--png-dir", work / f"ctrlall{k}"] for k in (8, 5)]

        def ca_body(tdir):
            for k, cmd in zip((8, 5), ca_cmds):
                rc, out = run(f"ctrlall {k}", cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0:
                    return False, f"machine {k}: " + out[-900:]
            return True, ("[TRK] held, each page-1 knob of ONESHOT, of PERC and of FM TONE turned both ways: every track moves its own machine's "
                          "setting under that knob, in its range, and nothing else; with the old lookup a wrong one moves")
        later("ctrlall", "CONTROL ALL from a page of ours: every track moves its own machine's setting under that knob (ColdFire)",
              "CONTROL ALL from a page of ours: every track moves its own machine's setting under that knob (ColdFire)",
              [*ca_cmds, sorted(EMU_ENV.items())], ca_body)

        # 6s. parameter slides (docs/slides.md, scripts/emu_slides.py): on the ColdFire, a trig's
        # locks applied as the frame ISR's note block applies them, then the real frame ISR every
        # frame: with SLIDE on, FILTER FREQ and FM TONE's FDBK ramp to the trig's locks over SLEN,
        # exact per frame, and land on them; a knob, a tempo change, a trigless lock, a retrig,
        # a new sound, a trig with no p-lock; the lock table's SAVE/LOAD and step clear. With
        # SLIDE off, and for every lock table, the same as stock 1.11 byte for byte: every frame's
        # smoother state and output arrays (the emulator's own EMAC, and the instrument's
        # arithmetic), what SAVE stores and LOAD restores, and stock skipping our records.
        # v0.40: copy and paste through the panel (track copy/clear/paste, trig copy/paste) carry
        # SLD/SLEN exactly as the track's stock lock beside them (both fail on v0.39's code)
        # v0.40 review (scripts/emu_slides_paths.py): every hooked paste site driven and counted --
        # shift right/left, track paste and its UNDO, page copy/paste and its UNDO, page autocopy
        # on lengthening -- each against the whole lock table; slot 80 (shift and autocopy treat
        # our records as stock's): the same routines with and without our records make the same
        # writes outside them, from the same memory, and never touch the sound; a track and a trig
        # paste on a nearly full lock table keep every stock lock (939cbc42 dropped two)
        # v0.40 (a user's report): a trig with a stock p-lock on a sample machine's SAMP (ONESHOT)
        # and on SLICE's SLCE, through stock's builder and applier and the real frame ISR (with
        # smp_mod_apply): the frame's word, played through the DSP's model, is exactly the locked
        # sample / slice, with the track's value on two others; unlocked trigs the track's (v0.39:
        # the lock was a scaled offset from the track's value)
        if "sl_smooth" in lay:
            sl_cmds = [[a.venv, "-u", "scripts/emu_slides.py", "--build", bdir, "--snapshot", snap,
                        "--json", work / f"slides-{k}.json",
                        *(["--stock"] if k == "stock" else ["--png-dir", work / "slides-png"])]
                       for k in ("build", "stock")]

            def sl_body(tdir):
                outs = []
                for k, cmd in zip(("build", "stock"), sl_cmds):
                    rc, out = run(f"slides {k}", cmd, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or "PASS" not in out.strip().splitlines()[-1]:
                        return False, f"{k}: " + out[-800:]
                    outs.append(json.loads((work / f"slides-{k}.json").read_text()))
                b, s = outs
                same = [k for k in ("off_shas_emac", "off_shas", "plain_stored_sha", "plain_loaded_sha",
                                    "ours_loaded_rest_sha") if b.get(k) != s.get(k)]
                if same or not s.get("stock_skips_ours"):
                    return False, f"differs from stock: {same or 'stock did not skip ids 200/201'}"
                # v0.40: TRIG page 2, our two places (x 21..71, the bottom 25 rows) aside, is
                # stock 1.11's page pixel for pixel
                fb, fs = b.get("trig2_frame"), s.get("trig2_frame")
                if not fb or not fs:
                    return False, "TRIG page 2: no frame from the build or stock"
                fb, fs = bytes.fromhex(fb), bytes.fromhex(fs)

                def lit(buf):
                    return {(x, y) for x in range(128) for y in range(64)
                            if (buf[(7 - (y // 8)) + 8 * x] >> (y % 8)) & 1}
                ours = lambda p: 21 <= p[0] <= 71 and p[1] >= 39          # noqa: E731
                diff = {p for p in lit(fb) ^ lit(fs) if not ours(p)}
                if diff:
                    return False, f"TRIG page 2 differs from stock's outside SLD/SLEN: {len(diff)} pixels, e.g. {sorted(diff)[:4]}"
                return True, (f"SLIDE on: FREQ and FDBK ramp over {b['expected_ramp_frames']} frames "
                              f"(1 step at {b['tempo_word_after_isr'] / 120:g} BPM), exact, landing on the "
                              f"locks; {len(b['checks'])} checks; SLIDE off: {len(b['off_shas'])} frames' "
                              f"arrays and the lock table's SAVE/LOAD identical to stock 1.11; the TRIG page's SLD/SLEN "
                              f"set through the panel, the held trig staying on after release; v0.40: track copy, "
                              f"clear and paste carry them exactly as the stock locks, trig copy/paste too, no "
                              f"SLD/SLEN value in a stock lock; v0.40 review: shift, page paste and both "
                              f"UNDOs, autocopy driven (site hits {b.get('paths_hits')}), slot 80 harmless, "
                              f"a paste on a full table keeps every stock lock; v0.40: a SAMP and a SLCE p-lock play their own sample and "
                              f"slice whatever the track's (SAMP 10 and slice 7 over SAMP 2/5, slice 2/5); "
                              f"v0.40: SLD drawn as stock's RTRG and SLEN as "
                              f"stock's LEN pixel for pixel (off/on, unlocked/locked), the page otherwise "
                              f"stock's")
            later("slides", "parameter slides (ColdFire)", "parameter slides (ColdFire)",
                  [*sl_cmds, sorted(EMU_ENV.items())], sl_body)

        # v0.49 FLEX (docs/flex-design.md), on BOUNCE's type 17: replaces v0.48's bouncegone and keeps
        # its other checks (SAMP never glides, the RECORDER's CHAN knob and FILE NAME keys, the
        # Monomachine's TUNE). Always run: not keyed to a symbol, so it can never drop out unseen
        fc_js = work / "flexcore.json"
        fc_cmd = [a.venv, "-u", "scripts/emu_flexcore.py", "--build", bdir, "--snapshot", snap,
                  "--json", fc_js, "--png-dir", work / "flexcore"]

        def fc_body(tdir):
            rc, out = run("flex core", fc_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, (f"{last[6:]}: recorder trigs and a slide through SAVE/LOAD byte for byte; the buffers on "
                          f"with a directory, a manual recording kept clear of a buffer's plan; over two passes "
                          f"the trig fires each pass and the one-shot once (then spent), each a take sent to the "
                          f"DSP, the voice on buffer 1; ARM OFF fires nothing; v0.86 the Octatrack's one-shots (one take "
                          f"spends every one-shot of the track, in every pattern; YES YES and a project change "
                          f"re-arm) and a trig restarting its buffer's running take; the LED site ours; record 244 BUF "
                          f"on FLEX only; FUNC + VOICE opens FLEX REC, its LEDs the trigs; SAMP never glides; "
                          f"CHAN, FILE NAME; the Monomachine's TUNE")
        later("flexcore", "FLEX on the ColdFire: recorder trigs, ARM, the panel, an older BOUNCE track's trigs (ColdFire)",
              "FLEX on the ColdFire: recorder trigs, ARM, the panel, an older BOUNCE track's trigs (ColdFire)",
              [fc_cmd, sorted(EMU_ENV.items())], fc_body)

        # v0.48 (owner, 2026-11-09): no text outside its place, every value of a control at one
        # place and size: the RECORDER in every state of its centre box and R.LEN through its values
        rx_js = work / "rectext.json"
        rx_cmd = [a.venv, "-u", "scripts/emu_rectext.py", "--build", bdir, "--snapshot", snap,
                  "--json", rx_js, "--png-dir", work / "rectext"]

        def rx_body(tdir):
            rc, out = run("recorder text", rx_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, (f"{last[6:]}: every centre-box message of the RECORDER inside its box (no "
                          f"pixel in the gutters, the border untouched), R.LEN's MAX and step counts on "
                          f"one line inside their column")
        later("rectext", "RECORDER text inside its places, every state and R.LEN value (ColdFire)",
              "RECORDER text inside its places, every state and R.LEN value (ColdFire)",
              [rx_cmd, sorted(EMU_ENV.items())], rx_body)

        # v0.48 (owner, 2026-11-09: "chromatic view is gone after REC grid mode ... i wish it
        # [persisted], across all tracks and machine types"). KEYBOARD's state is the long at
        # 0x42431a99 in this snapshot (the keyboard object's +56: 0x40047088 toggles it,
        # 0x4004702e sets it; found with --access). KEYBOARD on; RECORD (grid recording on):
        # off, as stock; RECORD again (off): on again (stock left it off); to track 2 (made an
        # ONESHOT) with TRK + [TRIG 3]: still on; RECORD twice there: on; KEYBOARD off; RECORD
        # twice: still off (nothing given back that was not taken)
        from dnfw.sampler import machines as SMk        # noqa: PLC0415
        KB = "mem:0x42431a99:4"
        kb_steps = ["wait:6", KB, "tap:18", "wait:8", KB, "tap:19", "wait:8", KB, "tap:19", "wait:8", KB,
                    f"poke:{0x4210C08C + 52 + 1163 * 2 + 0xDE:#x}:{SMk.TYPE_OF['ONESHOT']:02x}",
                    "press:16", "wait:2", "tap:27", "wait:2", "release:16", "wait:8", KB,
                    "tap:19", "wait:8", KB, "tap:19", "wait:8", KB,
                    "tap:18", "wait:8", KB, "tap:19", "wait:8", KB, "tap:19", "wait:8", KB, "png:end"]
        kb_js = work / "kbrec.json"
        kb_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                  "--snapshot", snap, "--steps", ",".join(kb_steps), "--png-dir", work / "kbrec", "--json", kb_js]
        KB_WANT = [0, 1, 0, 1, 1, 0, 1, 0, 0, 0]

        def kb_body(tdir):
            rc, out = run("keyboard rec", kb_cmd, logs, env=EMU_ENV, trace=tdir)
            if rc != 0 or not kb_js.exists():
                return False, out[-900:]
            got = [int(v, 16) for v in json.loads(kb_js.read_text())["memory"].values()]
            if got != KB_WANT:
                return False, f"KEYBOARD's word {got}, wanted {KB_WANT}"
            return True, ("KEYBOARD on; RECORD (grid recording): off as stock; RECORD again: on again; on "
                          "another track, an ONESHOT: still on, and through RECORD twice; KEYBOARD off: "
                          "RECORD twice leaves it off")
        later("kbrec", "KEYBOARD kept through grid recording (ColdFire)",
              "KEYBOARD kept through grid recording (ColdFire)", [kb_cmd, sorted(EMU_ENV.items())], kb_body)

        # v0.64 KEYBOARD HOLD (docs/kbhold.md; csrc/sampler/rec.c smp_ui_pop, jump.c): PTN held +
        # KEYBOARD turns HOLD on and off: stock's own sustain (MIDI CC 64's 0x40126d4a) on all 16
        # tracks. The screens first (after the harness's own ISR entry, frame:, the panel's
        # picture stops following the UI: measured): KB HOLD ON / OFF on the PTN view's line
        # (10 waits after the tap: measured), the PTN view up while PTN is held and closed at its
        # release (left open, the next [TRIG] picked a pattern: measured), KEYBOARD left on,
        # DIRECT JUMP's setting untouched. Then the ISR's frame (bytes 0x22..0x25: the trig and
        # release masks): [TRIG 1] held BEFORE HOLD comes on, let go after: no release (a note
        # already playing is latched); [TRIG 5] played and let go: held too; MIDI in: a note-off
        # on channel 1 (track 1's), through stock's MIDI note-off entry 0x40121aae, is kept in
        # track 1's sustain list; HOLD off: both voices released, every sustain off, every list
        # empty. Negative controls: HOLD off, a MIDI note-off is not kept and [TRIG 1] let go is
        # released at once
        if "kh_on" in lay:
            HL = {n: lay[n] for n in ("kh_on", "kh_close", "jmp_on", "wr_screen_obj")}
            SUS, LISTS, MSG = 0x445FE6E0, 0x445FE6F0, 0x46A08000
            hw = f"walk:{HL['wr_screen_obj']:#x}"
            combo = ["press:23", "wait:10", "tap:18", "wait:10", "release:23", "wait:10"]
            midi = [f"poke:{MSG:#x}:803c40", f"call:0x40121aae:{MSG:#x}", f"mem:{LISTS:#x}:8"]
            state = [f"mem:{HL['kh_on']:#x}:4", f"mem:{SUS:#x}:16"]
            hs = ["wait:6", "tap:18", "wait:6", f"mem:{HL['jmp_on']:#x}:4", "png:before",
                  "press:23", "wait:10", hw, "tap:18", "wait:10", "png:holdon", "release:23", "wait:10", hw,
                  "press:23", "wait:10", hw, "tap:18", "wait:10", "png:holdoff", "release:23", "wait:10", hw,
                  "press:25", "wait:4", "frame:p1", *combo, *state,
                  "release:25", "wait:4", "frame:r1",
                  "press:29", "wait:4", "frame:p5", "release:29", "wait:4", "frame:r5", *midi,
                  *combo, "frame:off", *state, f"mem:{LISTS:#x}:128", *midi,
                  "press:25", "wait:4", "frame:q1", "release:25", "wait:4", "frame:qr1",
                  f"mem:{HL['kh_close']:#x}:4", f"mem:{HL['jmp_on']:#x}:4", "mem:0x42431a99:4"]
            kh_js = work / "kbhold.json"
            kh_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(hs), "--png-dir", work / "kbhold", "--json", kh_js]

            def kh_body(tdir):
                rc, out = run("keyboard hold", kh_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not kh_js.exists():
                    return False, out[-900:]
                r = json.loads(kh_js.read_text())
                mem = list(r["memory"].items())
                walks = [v for k, v in mem if k.startswith("walk")]
                v = [bytes.fromhex(x) for k, x in mem if not k.startswith("walk")]
                if len(v) != 11:
                    return False, f"{len(v)} memory reads, wanted 11"
                u = lambda b: int.from_bytes(b, "big")                  # noqa: E731
                fr = {}
                for f in ("p1", "r1", "p5", "r5", "off", "q1", "qr1"):
                    b = pathlib.Path(r["frames"][f]["file"]).read_bytes()
                    fr[f] = struct.unpack(">2H", b[0x22:0x26])            # (trig, release)
                shots = {n: pathlib.Path(r["screens"][n]).read_bytes() if n in r["screens"] else b""
                         for n in ("before", "holdon", "holdoff")}
                ptn = f"{A(0x402008C4):08x}"     # v0.73: a walk reads this OS's return addresses
                t1, t5, tq = fr["p1"][0], fr["p5"][0], fr["q1"][0]
                facts = {
                    "PTN + KEYBOARD: the PTN view up while PTN is held, closed at its release, both times":
                        len(walks) == 4 and ptn in walks[0] and ptn not in walks[1] and ptn in walks[2]
                        and ptn not in walks[3],
                    "KB HOLD ON / OFF on the PTN view's line (each screen its own)":
                        all(shots.values()) and len(set(shots.values())) == 3,
                    "HOLD on: stock's sustain on all 16 tracks": u(v[1]) == 1 and v[2] == b"\x01" * 16,
                    "a note already held when HOLD came on is latched when let go":
                        t1 and fr["p1"][1] == 0 and fr["r1"] == (0, 0),
                    "a note played while HOLD is on is held too": t5 and t5 != t1 and fr["r5"] == (0, 0),
                    "MIDI in: a note-off on track 1's channel is kept in its sustain list": u(v[3][:4]) != 0,
                    "HOLD off: every held voice released, every sustain off, every list empty":
                        fr["off"] == (0, t1 | t5) and u(v[4]) == 0 and v[5] == bytes(16) and v[6] == bytes(128),
                    "negative control: HOLD off, a MIDI note-off is not kept": u(v[7][:4]) == 0,
                    "negative control: HOLD off, a key let go is released at once":
                        tq and fr["q1"][1] == 0 and fr["qr1"] == (0, tq),
                    "KEYBOARD left on; DIRECT JUMP's setting untouched; nothing pending":
                        u(v[10]) == 1 and v[9] == v[0] and u(v[8]) == 0,
                }
                good = all(facts.values())
                return good, ("PTN + KEYBOARD turns stock's sustain on and off on every track (KEYBOARD and DIRECT "
                              "JUMP untouched, the PTN view closed, the message shown); a note already held is "
                              "latched, a new one held, a MIDI note-off kept; HOLD off releases all; off, keys and "
                              "MIDI release as stock's" if good else
                              json.dumps({k: x for k, x in facts.items() if not x}) + f" frames={fr} "
                              f"mem={[x.hex()[:40] for x in v]} walks={walks}")
            later("kbhold", "KEYBOARD HOLD: PTN + KEYBOARD, held notes, chords, release (ColdFire)",
                  "KEYBOARD HOLD: PTN + KEYBOARD, held notes, chords, release (ColdFire)",
                  [kh_cmd, sorted(EMU_ENV.items())], kh_body)

        # 2026-12-23: the frames the ColdFire itself builds, given to the DSP. Every other SHARC step makes its frames from
        # dnfw.waverider.frame, so a difference between that model and the firmware passed them all; the runner's own step
        # `frame` was in the gate with no frame, and so never ran (its part passed on `mnm`). Track 1 is set to a machine of
        # each family, struck and held (scripts/emu_cf_frame.py); the frame's TYPE word must name the machine the kit holds
        # and its level words be the kit's; then the runner plays the sequence: audible, and bit for bit the model's.
        # First the emulator's fractional products against the manual (emulib/emacfix.py; before it, every word came out
        # at half: 92 of 94 products wrong, and this step's first fact fails)
        if "wr_screen_obj" in lay:
            import emu_cf_frame as CF                    # noqa: PLC0415
            cf_js = work / "cfframe.json"
            em_cmd = [a.venv, "scripts/emulib/emacfix.py"]
            cf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir, "--snapshot", snap,
                      "--steps", ",".join(CF.steps()), "--png-dir", work / "cfframe", "--json", cf_js]
            seq = CF.sequence()
            cs_cmd = [a.sharc_py, "scripts/sharc_waverider_m5.py", "--image", a.stock, "--digikit", a.digikit_sharc,
                      "--steps", "frame", "--frames-be", ",".join(str(work / "cfframe" / f"{n}.frame_be.bin") for n in seq),
                      "--blocks", str(len(seq)), "--tag", "cfframe"]

            def cf_body(tdir):
                rc, out = run("emac", em_cmd, logs, trace=tdir)
                if rc != 0:
                    return False, "the emulator's fractional products: " + out[-600:]
                rc, out = run("cfframe", cf_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not cf_js.exists():
                    return False, out[-800:]
                bad = CF.wrong(work / "cfframe")
                if bad:
                    return False, "; ".join(bad)[:800]
                rc, out = run("cfframe dsp", cs_cmd, logs, env={"PYTHONPATH": "src"}, trace=tdir)
                return rc == 0, (f"{len(CF.machines())} machines set, struck and held in the kit: the ColdFire's own frames name each "
                                 "and carry its words; on the DSP each is audible and bit for bit the model's; the emulator's "
                                 "fractional products are the manual's" if rc == 0 else out[-800:])
            later("cfframe", "the firmware's own frames, played on the DSP (ColdFire + SHARC)",
                  "the firmware's own frames, played on the DSP (ColdFire + SHARC)",
                  [em_cmd, cf_cmd, cs_cmd, sorted(EMU_ENV.items())], cf_body)

        # v0.67: the arpeggiator on MIDI tracks (the midiarp mod from upstream, Angel Linares's
        # dn2_firmware_explore: tested on his unit 2026-09-17 as arp-midi-play4; docs/midiarp.md). Three runs, KEYBOARD on, [TRIG 1] held then let go, a frame
        # after each: track 1 MIDI (the kit's synth/MIDI mask, kit + 0x5cda, bit 0) with the arp on (its
        # sound's MODE, + 0x15f, UP): the key goes the synth road (the voice starter 0x40137d3c, never the
        # MIDI sender 0x4012b8b0), through the key gate; the ISR's voice trigger reaches the hook that
        # turns the note into a MIDI record (0x402d06dc), and the engine's voice trigger (0x400db524) is
        # never called for it. (The ISR still sets the voice slot's note-on bit after the hook, stock code
        # past it, measured here: on upstream's unit a MIDI track's slot made no sound, heard 2026-09-17 with
        # arp-midi-diag, which also called the stock trigger; docs/midiarp.md.)
        # Negative controls: the same MIDI track, arp off: the MIDI sender, as stock, never the starter;
        # a synth track (arp off): the starter and a voice in the frame, as stock
        if "kh_on" in lay:
            from dnfw.mods import midiarp as MAg      # noqa: PLC0415
            kit_ = 0x4210C08C
            ma_mask, ma_mode = kit_ + 0x5CDA, kit_ + 52 + 0x15F
            ma_cnt = {"starter": 0x40137D3C, "sender": 0x4012B8B0, "keygate": 0x402D0694,
                      "seqgate": 0x402D0664, "trighook": 0x402D06DC, "vtrig": 0x400DB524}
            ma_runs = {}
            for nm, mask, mode in (("midi_arp", "0001", "01"), ("midi_off", "0001", "00"), ("synth_arp", "0000", "00")):
                js_ = work / f"midiarp_{nm}.json"
                st_ = ["wait:6", f"mem:{ma_mask:#x}:2", f"poke:{ma_mask:#x}:{mask}", f"poke:{ma_mode:#x}:{mode}", "sync",
                       "tap:18", "wait:6", "press:25", "wait:4", "frame:p", "wait:2", "frame:p2",
                       "release:25", "wait:4", "frame:r", f"mem:{ma_mask:#x}:2", f"mem:{ma_mode:#x}:1"]
                cmd_ = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                        "--snapshot", snap, "--steps", ",".join(st_), "--json", js_]
                for va in ma_cnt.values():
                    cmd_ += ["--count", hex(va)]
                ma_runs[nm] = (cmd_, js_)

            def ma_body(tdir):
                res = {}
                for nm, (cmd_, js_) in ma_runs.items():
                    rc, out = run(f"midiarp {nm}", cmd_, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not js_.exists():
                        return False, f"{nm}: " + out[-700:]
                    r = json.loads(js_.read_text())
                    c = {k: r["counts"].get(f"{va:#010x}", 0) for k, va in ma_cnt.items()}
                    fr = {}
                    for f in ("p", "p2", "r"):
                        b = pathlib.Path(r["frames"][f]["file"]).read_bytes()
                        fr[f] = struct.unpack(">2H", b[0x22:0x26])
                    mem = [bytes.fromhex(x) for x in r["memory"].values()]
                    res[nm] = {"counts": c, "frames": fr, "mem": [m.hex() for m in mem]}
                A, B, C = res["midi_arp"], res["midi_off"], res["synth_arp"]
                trig = lambda x: x["frames"]["p"][0] | x["frames"]["p2"][0]     # noqa: E731
                facts = {
                    "the build carries midiarp's edits (its cave's N.LEN lookup included)": bool(MAg.SPEC["edits"]),
                    "the pokes took: track 1 MIDI (mask bit 0) and its arp MODE as set, every run":
                        all(int(x["mem"][1], 16) & 1 == (nm != "synth_arp") for nm, x in res.items())
                        and A["mem"][2] == "01" and B["mem"][2] == "00",
                    "MIDI track, arp on: the key down and up go the synth road (the voice starter), through the "
                    "key gate, never the MIDI sender":
                        A["counts"]["starter"] >= 2 and A["counts"]["sender"] == 0 and A["counts"]["keygate"] >= 2,
                    "MIDI track, arp on: the ISR's voice trigger reaches the MIDI-record hook, and the engine's "
                    "voice trigger is never called for it":
                        A["counts"]["trighook"] >= 1 and A["counts"]["vtrig"] == 0,
                    "negative control, MIDI track with the arp off: the MIDI sender, as stock, never the starter":
                        B["counts"]["sender"] >= 2 and B["counts"]["starter"] == 0,
                    "negative control, a synth track (arp off): the voice starter and a voice, as stock":
                        C["counts"]["starter"] >= 2 and C["counts"]["sender"] == 0 and trig(C) != 0
                        and C["counts"]["vtrig"] >= 1 and C["counts"]["trighook"] >= 1,
                }
                good = all(facts.values())
                return good, ("the arp on a MIDI track: menu-free routing checked on the key forks (synth road with "
                              "the arp on, MIDI sender with it off), the ISR's voice trigger turned into a MIDI record "
                              "with no voice; a synth track as stock" if good else
                              json.dumps({k: x for k, x in facts.items() if not x}) + " " + json.dumps(res)[:1500])
            later("midiarp", "the arp on MIDI tracks (ColdFire)", "the arp on MIDI tracks (ColdFire)",
                  [cmd_ for cmd_, _ in ma_runs.values()] + [sorted(EMU_ENV.items())], ma_body)

        # v0.70: w-winter's arpscale and degreetranspose (upstream, src/dnfw/mods/inkey.py, docs/inkey.md).
        # The snapshot's playing pattern (L = *0x42c5a9a0, checked) set to C IONIAN (header SCALE, MODE,
        # ROOT 0, the per-track switch 0); [KEYBOARD], TRIG 11 held (E4 in C major). The arp: track 1's
        # MODE UP, its 16 offsets 0,2,2,-1,... with the audio ISR at its real rate, so the arp steps;
        # at the step's tail (0x4002a390: d0 the held note, d1 12 x its octave, d2 the offset) and at
        # its return (0x4002a39c, d0 the note played): ARP OFS IN SCALE on, each note is the held one
        # moved d2 degrees of C major (+ d1), E4 + 2 = G4, where stock plays F#4; off, stock's sum.
        # Degrees: the track's byte +1187 (bits 2..5) set to +2 in the playback copy, E4 plays G4; at
        # 0 E4; with SCALE CHROMATIC +2 moves 2 semitones (F#4). (The [KEYBOARD] + [FUNC] + [+] keys
        # are not driven here: [+] does not reach the transpose handler in this emulator, stock's
        # [TRK] + [+] neither; w-winter's unit, upstream docs/flashing.md, 2026-10-12..14)
        if "kh_on" in lay:
            from dnfw.mods import inkey as IKg        # noqa: PLC0415
            ik_L, ik_flag = 0x4121898C, IKg.FLAG
            ik_hdr, ik_trk = ik_L + 0x1DD40, ik_L + 1187
            ik_sound = 0x4210C08C + 52
            ik_offs = [0, 2, 2, -1, 3, -2, 7, -7, 1, 4, -3, 5, 0, -8, 9, -1]
            base_pokes = [f"poke:{ik_sound + 0x15F:#x}:01", f"poke:{ik_sound + 355:#x}:0fffff",
                          f"poke:{ik_sound + 358:#x}:" + bytes(o & 0xFF for o in ik_offs).hex()]

            def ik_scale(sc):
                return [f"poke:{ik_hdr + 29:#x}:{sc:02x}0000", f"poke:{ik_hdr + 33:#x}:00"]
            ik_runs = {}
            for nm, flag in (("arp_on", 1), ("arp_off", 0)):
                st_ = (["wait:6", "mem:0x42c5a9a0:4", f"poke:{ik_flag:#x}:{flag:02x}"] + base_pokes + ik_scale(0)
                       + ["sync", "tap:18", "wait:6", "press:35", "wait:150", "release:35", "wait:4"])
                ik_runs[nm] = st_, ["--isr-frame", "75000", "--regs-at", "0x4002a390", "--regs-at", "0x4002a39c"]
            for nm, deg, sc in (("deg2", 0x08, 0), ("deg0", 0x00, 0), ("deg2_chromatic", 0x08, 0xFF)):
                st_ = (["wait:6", "mem:0x42c5a9a0:4", f"mem:{ik_trk:#x}:1", f"poke:{ik_trk:#x}:{deg:02x}"] + ik_scale(sc)
                       + ["sync", "tap:18", "wait:6", "press:35", "wait:4", "frame:p"])
                ik_runs[nm] = st_, []
            ik_cmds = {}
            for nm, (st_, extra) in ik_runs.items():
                js_ = work / f"inkey_{nm}.json"
                ik_cmds[nm] = ([a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                                "--snapshot", snap, "--steps", ",".join(st_), "--json", js_] + extra, js_)

            def ik_major(held, k):
                """HELD moved K degrees of C IONIAN (upstream's rule: a note off the scale goes to the
                nearest scale note, the lower on a tie, first)"""
                semis = [0, 2, 4, 5, 7, 9, 11]
                if k == 0:
                    return held
                o, pc = divmod(held, 12)
                while pc not in semis:
                    pc -= 1
                d = o * 7 + semis.index(pc) + k
                return 12 * (d // 7) + semis[d % 7]

            def ik_body(tdir):
                res = {}
                for nm, (cmd_, js_) in ik_cmds.items():
                    rc, out = run(f"inkey {nm}", cmd_, logs, env=EMU_ENV, trace=tdir)
                    if rc != 0 or not js_.exists():
                        return False, f"{nm}: " + out[-700:]
                    r = json.loads(js_.read_text())
                    L_ = int(r["memory"]["0x42c5a9a0"], 16)
                    if nm.startswith("arp"):
                        s8 = lambda v: v - (1 << 32) if v >> 31 else v        # noqa: E731
                        pre = [(int(x["D0"], 16), int(x["D1"], 16), s8(int(x["D2"], 16)))
                               for x in r["regs_at"].get("0x4002a390", [])]
                        post = [int(x["D0"], 16) for x in r["regs_at"].get("0x4002a39c", [])]
                        res[nm] = {"L": L_, "pre": pre, "post": post}
                    else:
                        b = pathlib.Path(r["frames"]["p"]["file"]).read_bytes()
                        trig = struct.unpack(">H", b[34:36])[0]
                        res[nm] = {"L": L_, "notes": [b[2 + 2 * v] for v in range(16) if trig >> v & 1]}
                on, off = res["arp_on"], res["arp_off"]
                facts = {
                    "the snapshot's playing pattern is where the pokes went (L = *0x42c5a9a0)":
                        all(x["L"] == A(ik_L) for x in res.values()),   # (a pointer read back: this OS's)
                    "the arp stepped: at least three steps, one with a nonzero offset, every step returned":
                        all(len(x["pre"]) >= 3 and len(x["pre"]) == len(x["post"])
                            and any(k for _, _, k in x["pre"]) for x in (on, off)),
                    "ARP OFS IN SCALE on: each note the held one moved its offset in degrees of C major "
                    "(E4 + 2 = G4)":
                        all(n == ik_major(h, k) + o for (h, o, k), n in zip(on["pre"], on["post"]))
                        and 67 in on["post"],
                    "ARP OFS IN SCALE off: stock's sum, in semitones (E4 + 2 = F#4)":
                        all(n == h + o + k for (h, o, k), n in zip(off["pre"], off["post"])) and 66 in off["post"],
                    "+2 degrees on track 1: E4 plays G4": res["deg2"]["notes"] == [67],
                    "0 degrees: E4 plays E4 (the negative control)": res["deg0"]["notes"] == [64],
                    "+2 degrees with SCALE CHROMATIC: 2 semitones, F#4": res["deg2_chromatic"]["notes"] == [66],
                    "the build carries both mods' edits and code": bool(IKg.extents()) and len(IKg.chunks()) == 2,
                }
                good = all(facts.values())
                return good, ("arp offsets move by degrees with ARP OFS IN SCALE on and by semitones off; a track's "
                              "degrees move its notes in its scale, by semitones with none" if good else
                              json.dumps({k: v for k, v in facts.items() if not v}) + " " + json.dumps(res)[:1500])
            later("inkey", "the arp's offsets and the track's transpose in key: arpscale, degreetranspose (ColdFire)",
                  "the arp's offsets and the track's transpose in key: arpscale, degreetranspose (ColdFire)",
                  [c for c, _ in ik_cmds.values()] + [sorted(EMU_ENV.items())], ik_body)

        # v0.61: microtuning (csrc/sampler/tune.c, docs/microtuning.md). The frame: tn_retune on 16
        # voices (voice 15 of no track), POOLE ROD12 at ROOT D with every track tuned but track 4:
        # each tuned voice its pitch class's offset, track 4's and voice 15's NOTE words as they
        # were (the negative controls), and 12-TET on every track: nothing moved. The UI: KB SETUP
        # (FUNC + KEYBOARD) draws TUNE in its empty H slot; H turned tunes this track (JUST MAJOR,
        # then JUST MINOR), pushed opens TUNING; A, B, C, D there; YES on a factory tuning stays,
        # on USER 8 opens EDIT, whose B moves the note's cents; NO, NO closes; FUNC + YES copies
        # FROM in. And on the main page (KB SETUP closed) H and its push are stock's: nothing of
        # ours moves (the negative control)
        if "tn_retune" in lay:
            from dnfw.waverider import tunings as TUg     # noqa: PLC0415
            L = {n: lay[n] for n in ("tn_retune", "tn_set", "tn_mask", "tn_cur", "tn_root", "tn_ui", "tn_user", "tn_opens")}
            scratch, vt_va = 0x46A08000, 0x80005308
            vtrack = "".join(f"{v if v < 15 else 0xFF:08x}" for v in range(16))
            words = [((60 + v) << 8) | 0x10 for v in range(16)]
            nw = "0000" + "".join(f"{w:04x}" for w in words)
            M = lambda n, k=4: f"mem:{L[n]:#x}:{k}"                       # noqa: E731
            ts = ["wait:3", f"poke:{vt_va:#x}:{vtrack}"]
            from dnfw.sampler import machines as SMt     # noqa: PLC0415
            ty5 = 0x4210C08C + 52 + 1163 * 5 + 0xDE      # track 6's machine (the snapshot's kit)
            for tun, mask in ((9, 0xFFFF & ~(1 << 3)), (0, 0xFFFF)):
                ts += [f"call:{L['tn_set']:#x}:{tun}:2:{mask}", f"poke:{scratch:#x}:{nw}",
                       f"call:{L['tn_retune']:#x}:{scratch:#x}", f"mem:{scratch:#x}:34"]
            # track 6 made a SLICE track: its voice never retuned (the note picks the slice)
            ts += [f"mem:{ty5:#x}:1", f"poke:{ty5:#x}:{SMt.TYPE_OF['SLICE']:02x}",
                   f"call:{L['tn_set']:#x}:9:2:{0xFFFF & ~(1 << 3)}", f"poke:{scratch:#x}:{nw}",
                   f"call:{L['tn_retune']:#x}:{scratch:#x}", f"mem:{scratch:#x}:34"]
            ts += [f"call:{L['tn_set']:#x}:0:0:0"]
            # the negative control first: the main page, H turned and pushed
            ts += ["spin:7:4", "wait:3", "tap:48", "wait:3", M("tn_mask"), M("tn_ui"), "png:main_h"]
            ts += ["press:17", "tap:18", "release:17", "wait:6", "png:kb0",
                   "spin:7:2", "wait:3", M("tn_mask"), M("tn_cur"), "png:kb1",
                   "spin:7:2", "wait:3", M("tn_cur"),
                   "tap:48", "wait:3", M("tn_ui"), "png:tuning",
                   "spin:1:3", "wait:2", "spin:3:2", "wait:2", M("tn_root"), M("tn_mask"),
                   "tap:10", "wait:2", M("tn_ui"),
                   "spin:0:30", "wait:2", M("tn_cur"), "tap:10", "wait:2", M("tn_ui"), "png:edit",
                   "spin:1:4", "wait:2", M("tn_user", 192),
                   "spin:3:9", "wait:2", "press:17", "tap:10", "release:17", "wait:2", M("tn_user", 192), "png:edit2",
                   "tap:12", "wait:2", M("tn_ui"), "tap:12", "wait:3", M("tn_ui"), "png:closed"]
            tu_js = work / "tune.json"
            tu_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(ts), "--png-dir", work / "tune", "--json", tu_js]

            def tu_body(tdir):
                rc, out = run("microtuning", tu_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not tu_js.exists():
                    return False, out[-900:]
                r = json.loads(tu_js.read_text())
                mem = r["memory"]

                def seq(addr):
                    a_ = hex(addr)
                    ks = sorted((k for k in mem if k == a_ or k.startswith(a_ + "@")),
                                key=lambda k: int(k.split("@")[1]) if "@" in k else -1)
                    return [bytes.fromhex(mem[k]) for k in ks]
                frames = [list(struct.unpack(">17H", b))[1:] for b in seq(scratch)]
                i32s = {n: [struct.unpack(">i", b)[0] for b in seq(L[n])] for n in ("tn_mask", "tn_cur", "tn_root", "tn_ui")}
                users = [list(struct.unpack(">96h", b)) for b in seq(L["tn_user"])]
                pr = TUg.tenths(TUg.FACTORY[9][2])

                def want(skip):
                    o = []
                    for v, w in enumerate(words):
                        pc = ((w >> 8) - 2) % 12
                        n = pr[pc] * 256
                        f = (n + 500) // 1000 if n >= 0 else -((-n + 500) // 1000)
                        o.append(w if v == 15 or v in skip else max(0, min(0x7FFF, w + f)))
                    return o
                shots = {n: pathlib.Path(r["screens"][n]).read_bytes() if n in r["screens"] else b""
                         for n in ("main_h", "kb0", "kb1", "tuning", "edit", "edit2", "closed")}
                mk, cu, ui = i32s["tn_mask"], i32s["tn_cur"], i32s["tn_ui"]
                u8 = TUg.USER_SLOTS - 1                # USER 8
                facts = {
                    "POOLE ROD12 at ROOT D: each tuned voice its offset; track 4's and voice 15's as they were":
                        len(frames) == 3 and frames[0] == want({3}) and frames[0] != words,
                    "12-TET on every track: no NOTE word moved": len(frames) == 3 and frames[1] == words,
                    "a SLICE track's voice never retuned; the others as before":
                        len(frames) == 3 and frames[2] == [w if v == 5 else x for v, (w, x) in enumerate(zip(words, want({3})))]
                        and frames[2] != frames[0],
                    "the main page: H turned and pushed, nothing of ours moved (stock's)":
                        mk[:1] == [0] and ui[:1] == [0],
                    "KB SETUP: H tunes this track (JUST MAJOR, then JUST MINOR)":
                        mk[1:2] == [1] and cu[:2] == [1, 2],
                    "H pushed: TUNING; B ROOT D#, D ALL on": ui[1:2] == [1] and i32s["tn_root"] == [3] and mk[2:3] == [0xFFFF],
                    "YES on a factory tuning: TUNING stays; on USER 8: EDIT":
                        ui[2:4] == [1, 2] and cu[2:3] == [TUg.USER_SLOTS + len(TUg.FACTORY) - 1],
                    "EDIT: B moves the note's cents by whole cents; FUNC + YES copies FROM (POOLE ROD12) in":
                        len(users) == 2 and users[0][12 * u8] == 40
                        and users[1][12 * u8:12 * u8 + 12] == TUg.tenths(TUg.FACTORY[9][2]),
                    "NO back to TUNING, NO closes": ui[4:6] == [1, 0],
                    "the screens drawn, each its own": all(shots.values()) and len(set(shots.values())) == len(shots),
                }
                good = all(facts.values())
                return good, ("tn_retune tunes only tuned tracks' voices by their pitch class; KB SETUP's H and the "
                              "TUNING / EDIT pages work; H elsewhere is stock's" if good else
                              json.dumps({k: v for k, v in facts.items() if not v}) + f" frames={frames} i32={i32s} "
                              f"users={[u[84:96] for u in users]}")
            later("tune", "microtuning: KB SETUP's TUNE, the TUNING page, the frame's retune (ColdFire)",
                  "microtuning: KB SETUP's TUNE, the TUNING page, the frame's retune (ColdFire)",
                  [tu_cmd, sorted(EMU_ENV.items())], tu_body)

        # v0.61: each project's tuning record (scripts/emu_tune.py: power-on, a change written
        # after two seconds into its own sectors, LOAD / NEW / a power cycle, a corrupted copy, both
        # corrupted, another project's record refused, ERASE's lock, every write in its region)
        if "tn_poll" in lay:
            tr_syms = work / "tune_syms.json"
            tr_syms.write_text(json.dumps({k: v for k, v in lay.items() if k.startswith(("smp_", "tn_"))}))
            tr_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", f"link16:{tr_syms}:tune", "--png-dir", work / "tunerec"]

            def tr_body(tdir):
                rc, out = run("tuning record", tr_cmd, logs, env=EMU_ENV, trace=tdir)
                res = work / "tunerec" / "link16_tune.json"
                if rc != 0 or not res.exists():
                    return False, out[-900:]
                r = json.loads(res.read_text())
                facts = r.get("facts", {})
                good = bool(r.get("ok")) and len(facts) >= 9 and all(facts.values())
                return good, ("each project's tuning: written after two seconds into its own sectors, read on "
                              "LOAD and at power-on, reset by NEW, a corrupted copy falls back, another project's "
                              "refused, nothing written under ERASE's lock, every write in its region" if good else
                              json.dumps({k: v for k, v in facts.items() if not v})[:800] + f" writes={r.get('writes')}")
            later("tunerec", "microtuning: each project's tuning record (ColdFire)",
                  "microtuning: each project's tuning record (ColdFire)", [tr_cmd, sorted(EMU_ENV.items())], tr_body)

        # v0.69: PERFORM (csrc/sampler/perf.c, docs/perform.md). The UI: [FX] alone is stock's (the FX
        # page; nothing of ours opens); [MOD] held + [FX]: PERFORM; A pushed: MODULATION SETUP for
        # macro A; F takes target 1 to track 1 (its first LFO destination), G to the next, A sets its
        # depth (+30); NO back to PERFORM, where A turned moves macro A; FUNC + YES twice: PERF MUTE on
        # and off; FUNC + A pushed: macro A back to 0; [MOD] + [FX] again: closed. Every screen drawn,
        # each its own
        if "pf_poll" in lay and "pf_off" in lay:
            # v1.02 (the owner, 2026-12-13): PERFORM switched off (perf.c PF_ON 0). [FX] alone, [MOD] held + [FX],
            # then A pushed and turned: nothing of ours ever comes up, PERFORM is never opened, pf_off reads 1
            L = {n: lay[n] for n in ("pf_ui", "pf_opens", "pf_off")}
            M = lambda n, k=4: f"mem:{L[n]:#x}:{k}"                       # noqa: E731
            ps = ["wait:6", "tap:5", "wait:20", M("pf_ui"),
                  "press:6", "wait:10", "tap:5", "wait:20", "release:6", "wait:10", M("pf_ui"), M("pf_opens"),
                  "tap:41", "wait:20", "spin:0:20", "spin:5:2", "spin:6:2", "wait:10", M("pf_ui"), M("pf_off"), "png:off"]
            pf_js = work / "perform.json"
            pf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(ps), "--png-dir", work / "perform", "--json", pf_js]

            def pf_body(tdir):
                rc, out = run("PERFORM", pf_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not pf_js.exists():
                    return False, out[-900:]
                mem = json.loads(pf_js.read_text())["memory"]

                def seq(addr):
                    a_ = hex(addr)
                    ks = sorted((k for k in mem if k == a_ or k.startswith(a_ + "@")),
                                key=lambda k: int(k.split("@")[1]) if "@" in k else -1)
                    return [struct.unpack(">i", bytes.fromhex(mem[k]))[0] for k in ks]
                ui, opens, off = seq(L["pf_ui"]), seq(L["pf_opens"]), seq(L["pf_off"])
                facts = {"pf_off reads 1": off == [1],
                         "nothing of ours up after [FX], [MOD] + [FX], A pushed and turned": ui == [0, 0, 0],
                         "PERFORM never opened": opens == [0]}
                good = all(facts.values())
                return good, ("PERFORM is off: [MOD] + [FX] opens nothing of ours, the knobs reach nothing of ours"
                              if good else json.dumps({k: v for k, v in facts.items() if not v}) + f" ui={ui} opens={opens} off={off}")
            later("perform", "PERFORM: [MOD] + [FX], the macros, MODULATION SETUP, PERF MUTE (ColdFire)",
                  "PERFORM: [MOD] + [FX], the macros, MODULATION SETUP, PERF MUTE (ColdFire)",
                  [pf_cmd, sorted(EMU_ENV.items())], pf_body)
        elif "pf_poll" in lay:
            L = {n: lay[n] for n in ("pf", "pf_ui", "pf_sel", "pf_mute", "pf_opens")}
            M = lambda n, k=4: f"mem:{L[n]:#x}:{k}"                       # noqa: E731
            ps = ["wait:6", "tap:5", "wait:20", M("pf_ui"), "png:fx_alone",
                  "press:6", "wait:10", "tap:5", "wait:20", "release:6", "wait:10", M("pf_ui"), "png:perform",
                  "tap:41", "wait:20", M("pf_ui"), M("pf_sel"), "png:setup0",
                  "spin:5:2", "wait:10", M("pf", 26), "spin:6:2", "wait:10", M("pf", 26),
                  "spin:0:30", "wait:10", M("pf", 26), "png:setup1",
                  "tap:12", "wait:10", M("pf_ui"), "spin:0:20", "wait:10", M("pf", 26), "png:turned",
                  "press:17", "tap:10", "release:17", "wait:10", M("pf_mute"), "png:muted",
                  "press:17", "tap:10", "release:17", "wait:10", M("pf_mute"),
                  "press:17", "tap:41", "release:17", "wait:10", M("pf", 26),
                  "press:6", "wait:10", "tap:5", "wait:20", "release:6", "wait:10", M("pf_ui"), "png:closed"]
            pf_js = work / "perform.json"
            pf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(ps), "--png-dir", work / "perform", "--json", pf_js]

            def pf_body(tdir):
                rc, out = run("PERFORM", pf_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not pf_js.exists():
                    return False, out[-900:]
                r = json.loads(pf_js.read_text())
                mem = r["memory"]

                def seq(addr):
                    a_ = hex(addr)
                    ks = sorted((k for k in mem if k == a_ or k.startswith(a_ + "@")),
                                key=lambda k: int(k.split("@")[1]) if "@" in k else -1)
                    return [bytes.fromhex(mem[k]) for k in ks]
                ui = [struct.unpack(">i", b)[0] for b in seq(L["pf_ui"])]
                sel = [struct.unpack(">i", b)[0] for b in seq(L["pf_sel"])]
                mute = [struct.unpack(">i", b)[0] for b in seq(L["pf_mute"])]
                A = [(b[11], b[12], struct.unpack(">b", b[13:14])[0], struct.unpack(">b", b[10:11])[0]) for b in seq(L["pf"])]
                shots = {n: pathlib.Path(r["screens"][n]).read_bytes() if n in r["screens"] else b""
                         for n in ("perform", "setup0", "setup1", "turned", "muted", "closed")}
                facts = {
                    "[FX] alone: stock's (nothing of ours opens)": ui[:1] == [0],
                    "[MOD] held + [FX]: PERFORM": ui[1:2] == [1],
                    "A pushed: MODULATION SETUP for macro A": ui[2:3] == [2] and sel[:1] == [0],
                    "F: target 1 on track 1 (a destination); G: the next; A: its depth +30":
                        len(A) >= 3 and A[0][0] == 0 and A[1][0] == 0 and A[1][1] != A[0][1] and A[2][2] == 30,
                    "NO: PERFORM; A turned: macro A's value": ui[3:4] == [1] and len(A) >= 4 and A[3][3] > 0,
                    "FUNC + YES: PERF MUTE on, again off": mute == [1, 0],
                    "FUNC + A pushed: macro A back to 0": len(A) >= 5 and A[4][3] == 0 and A[4][:3] == A[3][:3],
                    "[MOD] + [FX] again: closed": ui[-1:] == [0] and len(ui) == 5,
                    "the screens drawn, each its own": all(shots.values()) and len(set(shots.values())) == len(shots),
                }
                good = all(facts.values())
                return good, ("[MOD] + [FX] opens PERFORM and closes it, [FX] alone is stock's; MODULATION SETUP sets a "
                              "target's track, destination and depth; the macros turn, PERF MUTE and FUNC + push work" if good
                              else json.dumps({k: v for k, v in facts.items() if not v}) + f" ui={ui} sel={sel} mute={mute} A={A}")
            later("perform", "PERFORM: [MOD] + [FX], the macros, MODULATION SETUP, PERF MUTE (ColdFire)",
                  "PERFORM: [MOD] + [FX], the macros, MODULATION SETUP, PERF MUTE (ColdFire)",
                  [pf_cmd, sorted(EMU_ENV.items())], pf_body)

        # v1.14 (Q-D-20/21: two EXCEPTIONs in MODULATION SETUP, the screen once full of random letters; the
        # owner, 2026-12-20: PERFORM back): a kit of every stock machine (FM TONE, FM DRUM, WAVETONE, SWARMER,
        # MIDI) and ours on the 16 tracks, booted with this build, track 1 active. MODULATION SETUP for macro
        # A: F takes target 1 to each track in turn (the target's machine differs from the active track's on
        # most), G walks its destinations on each. No fault, no EXCEPTION, nothing refused while the OS's names
        # are its own. Then every record's name pointer in the parameter table is pointed at a string that
        # starts with a control byte (what a bad pointer shows as "random letters"): SETUP must refuse it
        # (pf_refused rises, its column reads "--") and keep walking with no fault. The refused count staying
        # at 0 before and rising after is the check's own control: without the name check nothing is refused
        if "pf_poll" in lay and "pf_refused" in lay and "pf_off" not in lay:
            pw_types = [0, 1, 2, 3, 4, 5, 14, 15, 8, 0, 1, 2, 3, 4, 16, 17]
            pw_snap, pw_bjs, pw_js = work / "performwalk.snap", work / "performwalk-boot.json", work / "performwalk.json"
            pw_boot = [a.venv, "-u", "scripts/emu_machine_boot.py", "--build", bdir, "--stock",
                       work / "stock_section_3_MAIN_OS.bin",
                       "--snapshot", ROOT.parent / f"digikit/out/snapshots/dn2-{OS_V}/boot400M.snap",
                       "--types", ",".join(map(str, pw_types)), "--out", pw_snap, "--json", pw_bjs]
            # a stock byte pair 0x01 0x00 in the OS's own image: a 1-character string that is not printable
            bad = next(MAIN_BASE + o for o in range(0x100000, len(stock3) - 2, 2) if stock3[o] == 1 and stock3[o + 1] == 0)
            R = lay["pf_refused"]
            ps = ["wait:6", "press:6", "wait:10", "tap:5", "wait:20", "release:6", "wait:10", "tap:41", "wait:20"]
            for t in range(16):
                ps += ["spin:5:2", "wait:6"] + ["spin:6:3", "wait:4"] * 4 + [f"png:t{t + 1}"]
            ps += [f"mem:{R:#x}:4"]
            ps += ["spin:5:-2", "wait:6"] * 14                       # back to track 2: FM DRUM, not the active track
            ps += [f"poke:{0x401F7F94 + 60 * rid + 0x30:#x}:{bad:08x}" for rid in range(1, 321)]
            ps += ["spin:6:3", "wait:6", "spin:6:-3", "wait:6", f"mem:{R:#x}:4", "png:refused"]
            ps += ["spin:6:3", "wait:4"] * 6 + ["spin:5:2", "wait:6", "spin:6:3", "wait:6", f"mem:{R:#x}:4", "png:after"]
            pw_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", pw_snap, "--steps", ",".join(ps), "--png-dir", work / "performwalk", "--json", pw_js]
            # audit F59 (the cause of Q-D-20/21): a track is MIDI by its bit in the kit's mask (kit + 0x5cda, read by
            # 0x40031274), not by its machine byte, so the kit above has no MIDI set. Here tracks 1 (the active one)
            # and 2 are really MIDI, and G walks both over their CC values (records 168..183, slots 48..33: one step
            # LEFT of a fresh target is VAL16). The set's name function (0x40036a06) returns a std::string through
            # %a0; called as a C function it wrote over its own first instruction and the next draw ran it: its bytes
            # must be stock's after each walk. pf_dbg[2] is the record G stopped on, so the walk is not vacuous (on T2
            # within the CC values: a turn that comes as uneven events leaves a detent over, and a step can be one short)
            NAME_FN, pw_mask, pw_js2 = 0x40036A06, 0x4210C08C + 0x5CDA, work / "performwalk-midi.json"
            dbg = lay["pf_dbg"]
            pm = [f"mem:{NAME_FN:#x}:32", f"poke:{pw_mask:#x}:0003", "press:6", "wait:10", "tap:5", "wait:20", "release:6",
                  "wait:10", "tap:41", "wait:20"]
            for tr in (1, 2):                       # T1: VAL16 down to VAL1; T2 keeps that slot: ten up, five down
                pm += ["spin:5:2", "wait:10"] + (["spin:6:-2", "wait:10"] if tr == 1 else ["spin:6:2", "wait:10"] * 10)
                pm += [f"mem:{dbg:#x}:16", f"png:m{tr}a"]
                pm += ["spin:6:-2", "wait:10"] * (15 if tr == 1 else 5)
                pm += ["wait:20", f"mem:{dbg:#x}:16", f"mem:{NAME_FN:#x}:32", f"png:m{tr}b"]
            pm += ["tap:12", "wait:10", "tap:12", "wait:10", "alive:end"]
            pm_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", pw_snap, "--steps", ",".join(pm), "--png-dir", work / "performwalk-midi", "--json", pw_js2]
            PW_ENV = {**EMU_ENV, "DT2_SYX": str(pathlib.Path(a.stock).resolve()), "DNFW_LOWTRAP": "1", "DNFW_HEAPTRAP": "1"}

            def pw_body(tdir):
                rc, out = run("PERFORM walk: power-on", pw_boot, logs, env=PW_ENV, trace=tdir)
                if rc != 0 or not pw_bjs.exists() or not json.loads(pw_bjs.read_text()).get("ok"):
                    return False, out[-800:]
                rc, out = run("PERFORM walk", pw_cmd, logs, env=PW_ENV, trace=tdir)
                if rc != 0 or not pw_js.exists():
                    return False, out[-900:]
                r = json.loads(pw_js.read_text())
                mem = r["memory"]
                a_ = hex(R)
                ks = sorted((k for k in mem if k == a_ or k.startswith(a_ + "@")),
                            key=lambda k: int(k.split("@")[1]) if "@" in k else -1)
                refused = [struct.unpack(">I", bytes.fromhex(mem[k]))[0] for k in ks]
                shots = {n: pathlib.Path(r["screens"][n]).read_bytes() if n in r["screens"] else b""
                         for n in [f"t{t + 1}" for t in range(16)] + ["refused", "after"]}
                facts = {
                    "no fault and no EXCEPTION": not r.get("faults") and not r.get("fault_reports")
                                                and "EXCEPTION" not in out.upper(),
                    "every track's SETUP drawn": all(shots.values()),
                    "the OS's own names: nothing refused": refused[:1] == [0],
                    "a name that is not printable: refused, and SETUP walks on":
                        len(refused) == 3 and refused[1] > 0 and refused[2] >= refused[1],
                }
                rc, out = run("PERFORM walk, MIDI tracks", pm_cmd, logs, env=PW_ENV, trace=tdir)
                if rc != 0 or not pw_js2.exists():
                    return False, out[-900:]
                r = json.loads(pw_js2.read_text())
                m2 = list(r["memory"].items())
                code = [v for k, v in m2 if k.startswith(hex(NAME_FN))]
                rids = [int(v[16:24], 16) for k, v in m2 if k.startswith(hex(dbg))]
                stock_fn = bytes(stock3[NAME_FN - MAIN_BASE:NAME_FN - MAIN_BASE + 32]).hex()
                facts |= {
                    "MIDI tracks: no fault and no EXCEPTION": not r.get("faults") and not r.get("fault_reports"),
                    "MIDI tracks: G walked VAL16 to VAL1 on the active track, and their CC values on another":
                        rids[:2] == [183, 168] and len(rids) == 4 and all(168 < x <= 183 for x in rids[2:]),
                    "MIDI tracks: stock's name function is still stock's": code == [stock_fn] * 3,
                }
                good = all(facts.values())
                return good, (f"SETUP on all 16 tracks of a kit of every stock machine and ours (track 1 active): no fault; "
                              f"two real MIDI tracks' CC values walked, stock's name function untouched; "
                              f"every name pointer made unprintable: refused ({refused[1]} then {refused[2]}), no fault"
                              if good else json.dumps({k: v for k, v in facts.items() if not v}) + f" refused={refused} rids={rids}")
            later("performwalk", "PERFORM: MODULATION SETUP on every track of a mixed kit, and names it cannot trust refused (ColdFire)",
                  "PERFORM: MODULATION SETUP on every track of a mixed kit, and names it cannot trust refused (ColdFire)",
                  [pw_boot, pw_cmd, pm_cmd, sorted(PW_ENV.items())], pw_body)

        # v0.69: PERFORM's offsets and each project's macros record (scripts/emu_perform.py: the offset
        # on the mirror, no piling up, two macros adding, bipolar, PERF MUTE, clamped, the sound untouched;
        # power-on, a change written after two seconds into its own sectors, LOAD / NEW / a power cycle,
        # corrupted copies, another project's record refused, ERASE's lock, every write in its region)
        if "pf_poll" in lay:
            pr_syms = work / "perform_syms.json"
            pr_syms.write_text(json.dumps({k: v for k, v in lay.items() if k.startswith(("smp_", "pf", "wr_"))}))
            pr_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", f"link16:{pr_syms}:perform", "--png-dir", work / "performrec"]

            def pr_body(tdir):
                rc, out = run("PERFORM record", pr_cmd, logs, env=EMU_ENV, trace=tdir)
                res = work / "performrec" / "link16_perform.json"
                if rc != 0 or not res.exists():
                    return False, out[-900:]
                r = json.loads(res.read_text())
                facts = r.get("facts", {})
                good = bool(r.get("ok")) and len(facts) >= 10 and all(facts.values())
                if "pf_off" in lay:                    # v1.02: PERFORM off (emu_perform.py's own facts say so)
                    good = good and any(k.startswith("2off") for k in facts)
                if "pf_off" in lay and good:
                    return good, ("PERFORM off: no macro offset reaches a cell or a voice; each project's macros still "
                                  "written after two seconds into their own sectors, read on LOAD and at power-on, reset "
                                  "by NEW, a corrupted copy falls back, nothing written under ERASE's lock, every write "
                                  "in its region")
                return good, ("the macros' offsets land on the mirror exactly and come off again; each project's "
                              "macros written after two seconds into their own sectors, read on LOAD and at power-on, "
                              "reset by NEW, a corrupted copy falls back, nothing written under ERASE's lock, every "
                              "write in its region" if good else
                              json.dumps({k: v for k, v in facts.items() if not v})[:800]
                              + f" offsets={r.get('offsets')} writes={r.get('writes')}")
            later("performrec", "PERFORM: the offsets and each project's macros record (ColdFire)",
                  "PERFORM: the offsets and each project's macros record (ColdFire)",
                  [pr_cmd, sorted(EMU_ENV.items())], pr_body)

        # v0.69: the voice/load guardrail (csrc/sampler/guard.c, dnfw.sampler.guardrail). Tracks 2..4 made
        # VO-6 (3 x 92,420 of 320,000): VO-6 on track 1 refused (its message drawn), the commit refused
        # through smp_machine_commit with track 1's machine unchanged; a stock machine (weight 0) allowed;
        # tracks 2..4 back to stock: VO-6 on track 1 allowed. (The SHARC runner's stress part H/H2/H3/I says
        # the limit itself is safe: a kit within it plays with no voice left out)
        if "gr_allowed" in lay:
            from dnfw.sampler import guardrail as GRg      # noqa: PLC0415
            kit = 0x4210C08C
            ty = lambda t: kit + 52 + 1163 * t + 0xDE      # noqa: E731
            L = {n: lay[n] for n in ("gr_allowed", "gr_refused", "gr_total", "smp_machine_commit")}
            M = lambda n, k=4: f"mem:{L[n]:#x}:{k}"        # noqa: E731
            vo = GRg.weight(16)
            n_ok = GRg.LIMIT // vo                     # VO-6 tracks that fit (v0.72: 4)
            assert 2 <= n_ok <= 14
            gs = ["wait:3"] + [f"poke:{ty(t):#x}:10" for t in range(1, n_ok + 1)] + ["wait:2",
                  f"call:{L['gr_allowed']:#x}:0:16", "wait:6", M("gr_refused"), M("gr_total"), "png:refused",
                  f"call:{L['smp_machine_commit']:#x}:0:0:16:1:1", M("gr_refused"), f"mem:{ty(0):#x}:1",
                  f"call:{L['gr_allowed']:#x}:0:1", M("gr_refused")] + [f"poke:{ty(t):#x}:00" for t in range(1, n_ok + 1)] + [
                  f"call:{L['gr_allowed']:#x}:0:16", M("gr_refused"), M("gr_total")]
            gr_js = work / "guardrail.json"
            gr_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", ",".join(gs), "--png-dir", work / "guardrail", "--json", gr_js]

            def gr_body(tdir):
                rc, out = run("guardrail", gr_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or not gr_js.exists():
                    return False, out[-900:]
                r = json.loads(gr_js.read_text())
                mem = r["memory"]

                def seq(addr):
                    a_ = hex(addr)
                    ks = sorted((k for k in mem if k == a_ or k.startswith(a_ + "@")),
                                key=lambda k: int(k.split("@")[1]) if "@" in k else -1)
                    return [bytes.fromhex(mem[k]) for k in ks]
                ref = [struct.unpack(">I", b)[0] for b in seq(L["gr_refused"])]
                tot = [struct.unpack(">I", b)[0] for b in seq(L["gr_total"])]
                t0 = [b[0] for b in seq(ty(0))]
                facts = {
                    f"{n_ok} VO-6 tracks: one more refused (its total past the limit), its message drawn":
                        ref[:1] == [1] and tot[:1] == [(n_ok + 1) * vo] and n_ok * vo <= GRg.LIMIT < (n_ok + 1) * vo
                        and "refused" in r["screens"],
                    "MACHINE SEL's commit refused: track 1's machine unchanged": ref[1:2] == [2] and t0[:1] and t0[0] != 16,
                    "a stock machine (weight 0) always allowed": ref[2:3] == [2],
                    "the heavy tracks back to stock: VO-6 allowed": ref[3:4] == [2] and tot[-1:] == [vo],
                }
                good = all(facts.values())
                return good, ("MACHINE SEL refuses a machine that takes the kit past the DSP limit and says so; lighter "
                              "and stock machines always allowed" if good else
                              json.dumps({k: v for k, v in facts.items() if not v}) + f" refused={ref} total={tot} t0={t0}")
            later("guardrail", "the voice/load guardrail: MACHINE SEL refuses a kit past its DSP limit (ColdFire)",
                  "the voice/load guardrail: MACHINE SEL refuses a kit past its DSP limit (ColdFire)",
                  [gr_cmd, sorted(EMU_ENV.items())], gr_body)

        # v0.62: the slice editor's requests (impbox; scripts/emu_slicefine.py, the +Drive and the
        # DSP played by Python): an edit goes to the DSP and the +Drive 0.2 s after the knobs rest
        # (not while they move); FUNC + END lands on a zero crossing, the linked start with it
        # (END alone: no snap); ZOOM to a view of 128..255 frames, the view's own frames read and
        # drawn as the sample's lowest and highest per column (zoom 0: none read); a note on the
        # editor's track picks its slice (another track's, or SLCE fixed: nothing); NO keeps it all
        if "slc_live_sends" in lay:
            sf_syms = work / "slicefine_syms.json"
            sf_syms.write_text(json.dumps({k: v for k, v in lay.items() if k.startswith(("smp_", "slc_", "wr_"))}))
            sf_cmd = [a.venv, "-u", "scripts/emu_waverider_menu.py", "--root", ROOT, "--build", bdir,
                      "--snapshot", snap, "--steps", f"link16:{sf_syms}:slicefine", "--png-dir", work / "slicefine"]

            def sf_body(tdir):
                rc, out = run("slice editor", sf_cmd, logs, env=EMU_ENV, trace=tdir)
                res = work / "slicefine" / "link16_slicefine.json"
                if rc != 0 or not res.exists():
                    return False, out[-900:]
                r = json.loads(res.read_text())
                facts = r.get("facts", {})
                good = bool(r.get("ok")) and len(facts) >= 6 and all(facts.values())
                return good, ("the slice editor: live edits 0.2 s after the knobs rest, FUNC + END on a zero "
                              "crossing, the view's own frames at deep zoom, a played slice picked, all kept" if good else
                              json.dumps({k: v for k, v in facts.items() if not v})[:600] + f" {r.get('detail')}"[:300])
            later("slicefine", "SLICE editor: live edits, zero-crossing snap, deep zoom, a played slice picked (ColdFire)",
                  "SLICE editor: live edits, zero-crossing snap, deep zoom, a played slice picked (ColdFire)",
                  [sf_cmd, sorted(EMU_ENV.items())], sf_body)

        # v0.48 (Error Kit): THRES on the coupled emulator (emu_coupled.py: the ColdFire and the
        # DSP together, block by block): a -34 dB tone on IN; THRES 30 (tick -45 dB) starts the
        # take on the ARM; THRES 110 holds it back, and turned to 30 while armed it starts
        th_js = work / "thres.json"
        th_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_thres.py", "--build", a.build, "--stock", a.stock,
                  "--snapshot", snap, "--json", th_js]

        def th_body(tdir):
            rc, out = run("thres coupled", th_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, (f"{last[6:]}: on the ColdFire and the DSP together, a -34 dB tone on IN: THRES 30 (its "
                          f"tick at -45 dB) starts the take on the ARM; THRES 110 holds it back, and turned to 30 "
                          f"while armed, it starts without a new ARM")
        later("thres", "THRES on both processors (coupled)", "THRES on both processors (coupled)",
              [th_cmd, sorted(EMU_ENV.items())], th_body)

        # v0.49 FLEX on the coupled emulator (emu_coupled.py: the ColdFire and the DSP together): a
        # one-shot recorder trig on step 1 placed with [TRIG 1] on FLEX REC, PLAY, the DSP's take into
        # buffer 1 (the input to the sample), the one-shot spent, then a FLEX note playing the take
        # (its render read after the voices, correlated with the take)
        fx_js = work / "flex.json"
        fx_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flex.py", "--build", a.build, "--stock", a.stock,
                  "--snapshot", snap, "--json", fx_js]

        def fx_body(tdir):
            rc, out = run("flex coupled", fx_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, ("on the ColdFire and the DSP together: [TRIG 1] on FLEX REC places a one-shot on step "
                          "1; the step fires it, the DSP records R.LEN into buffer 1 (the input, sample for "
                          "sample), the one-shot is spent; a FLEX note plays the take (the voice's render "
                          "correlates with it)")
        later("flex", "FLEX: a recorder trig's take played by a note, on both processors (coupled)",
              "FLEX: a recorder trig's take played by a note, on both processors (coupled)",
              [fx_cmd, sorted(EMU_ENV.items())], fx_body)

        # v1.21 (owner, 2026-12-26: "stereo implemented in sample recording, and resampling/flex recording as well"): the
        # same with IN's two sides different and CHAN on STEREO (emu_coupled_flex.py --stereo, links 1s, 4s, 7s). Its
        # control, --break crossed (the left's sound expected on the right), fails at 4s, measured 2026-12-27
        if "rt_take_stereo" in lay and _stereo_on():      # (without stereo CHAN is held to L+R, L, R: no such take)
            fst_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flex.py", "--build", a.build, "--stock", a.stock,
                       "--snapshot", snap, "--stereo", "--json", work / "flexst.json"]

            def fst_body(tdir):
                rc, out = run("flexst coupled", fst_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS") or not re.search(r"^  ok    7s\.", out, re.M):
                    return False, out[-900:]
                return True, ("on the ColdFire and the DSP together: CHAN STEREO by its knob; the take in buffer 1 is marked "
                              "stereo, its left and right are the input's, sample for sample; a FLEX note plays the left on "
                              "the left and the right on the right, in step")
            later("flexst", "FLEX in stereo: recorded and played with its two sides, on both processors (coupled)",
                  "FLEX in stereo: recorded and played with its two sides, on both processors (coupled)",
                  [fst_cmd, sorted(EMU_ENV.items())], fst_body)

        # v0.55 (owner: the FLEX buffers in every sample machine): the take recorded as in flex,
        # then a ONESHOT track on SAMP B1 plays it (emu_coupled_flex.py --pool, links P0..P3)
        if "rt_buf_code" in lay:
            fp_js = work / "flexplay.json"
            fp_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flex.py", "--build", a.build, "--stock", a.stock,
                      "--snapshot", snap, "--pool", "--json", fp_js]

            def fp_body(tdir):
                rc, out = run("flexplay coupled", fp_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                return True, ("on the ColdFire and the DSP together: a take recorded into buffer 1; a ONESHOT "
                              "track on SAMP B1: its voice sent buffer 1's playing half (SAMP 129), the DSP "
                              "renders it, the render is the take at the note's pitch; v0.57: MUTE SRC holds "
                              "its SRC muted only while the FLEX track plays the take (M1..M3)")
            later("flexplay", "FLEX buffers played by a ONESHOT track, on both processors (coupled)",
                  "FLEX buffers played by a ONESHOT track, on both processors (coupled)",
                  [fp_cmd, sorted(EMU_ENV.items())], fp_body)

        # v0.87 (QA E, 2026-12-05; the Octatrack's way, flex-ot): trigs on steps 1 and 2, R.LEN 2: the
        # second starts the running take again; the DSP records on through it and the take is the
        # input from the restart, whole (emu_coupled_flex.py --restart, R1..R4). Its first run found
        # the status bug (rec_rt_take lost to another command's echo: the restart refused as a manual
        # take's turn, R1); rt_buf_live fixed it
        if "rt_trig" in lay:                                     # every build with FLEX
            fr_js = work / "flexrestart.json"
            fr_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flex.py", "--build", a.build, "--stock", a.stock,
                      "--snapshot", snap, "--restart", "--json", fr_js]

            def fr_body(tdir):
                rc, out = run("flexrestart coupled", fr_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                return True, ("on the ColdFire and the DSP together: a recorder trig into the running take "
                              "starts it again (none refused), the DSP records on through it and stops once, "
                              "the entry holds the restarted take's R.LEN, and the take is the input from the "
                              "restart, its start and end at one lag")
            later("flexrestart", "FLEX: a recorder trig restarts the running take, on both processors (coupled)",
                  "FLEX: a recorder trig restarts the running take, on both processors (coupled)",
                  [fr_cmd, sorted(EMU_ENV.items())], fr_body)

        # v0.76 (Dubmaster: FLEX takes a tick late on playback): SRC IN fed a known noise, a fresh
        # note on track 1's step 2 and a recorder trig on the same step, the pattern playing (a step
        # reached while it plays); the take is the input (correlation), and its playback a pattern
        # on starts on the step within 3 ms (scripts/emu_coupled_flexlag.py; v0.75, its negative
        # control, fails with +1,456 samples, 0.98 tick)
        if "rt_late" in lay:
            fl_js = work / "flexlag.json"
            fl_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flexlag.py", "--build", a.build, "--stock", a.stock,
                      "--snapshot", snap, "--json", fl_js]

            def fl_body(tdir):
                rc, out = run("flexlag coupled", fl_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                lag = json.loads(fl_js.read_text())["numbers"].get("lag", {}) if fl_js.exists() else {}
                return True, (f"on the ColdFire and the DSP together: a take of IN, recorded by a recorder trig "
                              f"on step 2 while the pattern plays, plays back on the step: lag {lag.get('samples')} samples "
                              f"({lag.get('ms')} ms), correlation {lag.get('corr')}")
            later("flexlag", "FLEX: a take plays back on the step, the sequencer's own notes, on both processors (coupled)",
                  "FLEX: a take plays back on the step, the sequencer's own notes, on both processors (coupled)",
                  [fl_cmd, sorted(EMU_ENV.items())], fl_body)

            # v0.77: PLAY's own first step (its notes go out at once, so the take starts at once:
            # v0.76's exception, measured by hand on v0.76 before; now gated)
            f0_js = work / "flexlag0.json"
            f0_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_flexlag.py", "--build", a.build, "--stock", a.stock,
                      "--snapshot", snap, "--step", "0", "--json", f0_js]

            def f0_body(tdir):
                rc, out = run("flexlag0 coupled", f0_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                lag = json.loads(f0_js.read_text())["numbers"].get("lag", {}) if f0_js.exists() else {}
                return True, (f"on the ColdFire and the DSP together: a take of IN, recorded by a recorder trig "
                              f"on step 1 as PLAY starts it, plays back on the step: lag {lag.get('samples')} "
                              f"samples ({lag.get('ms')} ms), correlation {lag.get('corr')}")
            later("flexlag0", "FLEX: a take on PLAY's own first step plays back on it, on both processors (coupled)",
                  "FLEX: a take on PLAY's own first step plays back on it, on both processors (coupled)",
                  [f0_cmd, sorted(EMU_ENV.items())], f0_body)

        # v0.52 FLEX MUTE SRC (owner, option B): knob H on REC SETUP turns it ON; a note on the SRC
        # track: its voices' frame LEVEL and FX sends 0 (the DSP's LEVEL too), the other voices' as
        # unmuted, its block after the chain (the TRK source) as loud; OFF gives them back
        if "ms_frame" in lay:
            mu_js = work / "mute.json"
            mu_cmd = [a.coupled_py, "-u", "scripts/emu_coupled_mute.py", "--build", a.build, "--stock", a.stock,
                      "--snapshot", snap, "--json", mu_js]

            def mu_body(tdir):
                rc, out = run("mute coupled", mu_cmd, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                return True, ("on the ColdFire and the DSP together: knob H on FLEX REC SETUP turns MUTE ON; the "
                              "SRC track's voices get LEVEL and FX sends 0 in the frame and the DSP, the other "
                              "voices' LEVEL unchanged, its block after the chain (the TRK source) as loud; OFF "
                              "gives LEVEL and the sends back; v0.57: none of it without a take, or while the "
                              "FLEX track is not playing (1b..1e)")
            later("mute", "FLEX MUTE SRC: the SRC track out of the mix, still recorded, on both processors (coupled)",
                  "FLEX MUTE SRC: the SRC track out of the mix, still recorded, on both processors (coupled)",
                  [mu_cmd, sorted(EMU_ENV.items())], mu_body)

        # stereo test builds (docs/stereo-assessment.md, "Field reports on v0.54-t1"): a stereo note
        # (format 2) from the power-on load on, as the first note after boot, then the same note made
        # mono from its L channel, then from its R: track 1's buffer after the sum and the stereo hook
        # is the L run's in its L half, bit for bit, and the R run's in its R half to float rounding;
        # no NaN anywhere (scripts/emu_coupled_stereo.py; v0.54-t1, its negative control, fails 3)
        if "smp_slot_fmt" in lay and not _stereo_on():
            # v1.25, a build without stereo: the sample a stereo build left plays as its mono mix, every block the mix's own
            # (stored as a mono sample); the control, the fold left out (smp_fold_on 0), is the silence v1.24 gave
            sq_js = {nm: work / f"stroute_{nm}.json" for nm in ("stereo", "M", "off")}
            sq_cmds = [[a.coupled_py, "-u", "scripts/emu_coupled_stereo.py", "--build", a.build, "--stock", a.stock,
                        "--snapshot", snap, "--frames", "20000", "--pool", pl, "--fold", fo, "--json", sq_js[nm]]
                       for nm, pl, fo in (("stereo", "stereo", "on"), ("M", "M", "on"), ("off", "stereo", "off"))]
            sq_cmp = [a.coupled_py, "-u", "scripts/emu_coupled_stereo.py", "--folded", sq_js["stereo"], sq_js["M"], sq_js["off"]]

            def sq_body(tdir):
                for nm, cmd in zip(("stereo", "M", "off"), sq_cmds):
                    rc, out = run(f"stroute {nm} coupled", cmd, logs, env=EMU_ENV, trace=tdir)
                    if not sq_js[nm].exists():
                        return False, out[-900:]
                rc, out = run("stroute folded", sq_cmp, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                return True, ("no stereo in this build, on the ColdFire and the DSP together: a stereo sample from the "
                              "power-on load plays as its mono mix, every block bit for bit the mix stored as a mono "
                              "sample; with the fold left out it is silence (the control)")
            later("stroute", "stereo: a stereo note is its L and R halves, on both processors (coupled)",
                  "no stereo in this build: a stereo sample plays as its mono mix, on both processors (coupled)",
                  [*sq_cmds, sq_cmp, sorted(EMU_ENV.items())], sq_body)
        elif "smp_slot_fmt" in lay:
            sr_js = {pl: work / f"stroute_{pl}.json" for pl in ("stereo", "L", "R")}
            sr_cmds = [[a.coupled_py, "-u", "scripts/emu_coupled_stereo.py", "--build", a.build, "--stock", a.stock,
                        "--snapshot", snap, "--pool", pl, "--json", sr_js[pl]] for pl in ("stereo", "L", "R")]
            sr_cmp = [a.coupled_py, "-u", "scripts/emu_coupled_stereo.py", "--compare",
                      sr_js["stereo"], sr_js["L"], sr_js["R"]]

            def sr_body(tdir):
                for pl, cmd in zip(("stereo", "L", "R"), sr_cmds):
                    rc, out = run(f"stroute {pl} coupled", cmd, logs, env=EMU_ENV, trace=tdir)
                    if not sr_js[pl].exists():
                        return False, out[-900:]
                rc, out = run("stroute compare", sr_cmp, logs, env=EMU_ENV, trace=tdir)
                last = out.strip().splitlines()[-1] if out.strip() else ""
                if rc != 0 or not last.startswith("PASS"):
                    return False, out[-900:]
                l3 = next((ln for ln in out.splitlines() if "  ok    3." in ln), "")
                return True, ("on the ColdFire and the DSP together: a stereo note from the power-on load, against "
                              "the same note made mono from each channel: " + l3.split(" -- ", 1)[-1])
            later("stroute", "stereo: a stereo note is its L and R halves, on both processors (coupled)",
                  "stereo: a stereo note is its L and R halves, on both processors (coupled)",
                  [*sr_cmds, sr_cmp, sorted(EMU_ENV.items())], sr_body)
        # v0.95 (RIFT v0.54's 91a0a7ed0): HEAPTRAP's negative control: stock's free called on the allocator's own
        # state on the build must fail its process (exit 98), so every other emulator step's HEAPTRAP can fail
        hp_cmd = [a.venv, "-u", "scripts/emu_heaptrap_control.py", "--build", bdir, "--snapshot", snap]

        def hp_body(tdir):
            rc, out = run("heaptrap control", hp_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-600:]
            return True, ("stock's free called on the allocator's own state: the guard fails that process (exit 98), "
                          "so every other emulator step's HEAPTRAP can fail")
        later("heaptrap", "HEAPTRAP: its negative control (ColdFire)", "HEAPTRAP: its negative control (ColdFire)",
              [hp_cmd, sorted(EMU_ENV.items())], hp_body)

        # 2027-01-01 (audit pass 46, F102): EXCTRAP's negative control: the audio interrupt entered with no exception frame,
        # as the harness did until now, must fail its process (exit 96); entered with one, nothing is raised
        xc_cmd = [a.venv, "-u", "scripts/emu_exctrap_control.py", "--root", ROOT, "--build", bdir, "--snapshot", snap,
                  "--work", work / "exctrap"]

        def xc_body(tdir):
            rc, out = run("exctrap control", xc_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, ("an interrupt entered with no frame: two exceptions, the trap fails that process (exit 96), so every "
                          "other emulator step's EXCTRAP can fail; entered with its frame: none")
        later("exctrap", "EXCTRAP: its negative control, and the harness's own interrupt entry (ColdFire)",
              "EXCTRAP: its negative control, and the harness's own interrupt entry (ColdFire)",
              [xc_cmd, sorted(EMU_ENV.items())], xc_body)

        # v0.96 (Ericxgao, PR #6 item 1; csrc/sampler/recclear.S, docs/record-clear.md): live recording's
        # step clear in one setter call. The same live take on the build and on it with the hook's 8 bytes
        # put back to stock: patterns and kit identical byte for byte; and --break (a wrong mask) must FAIL
        rc_cmd = [a.venv, "-u", "scripts/emu_recclear.py", "--build", bdir, "--snapshot", snap]

        def rc_body(tdir):
            rc, out = run("recclear", rc_cmd, logs, env=EMU_ENV, trace=tdir)
            if rc != 0 or "each fact passed" not in out:
                return False, out[-900:]
            rcb, outb = run("recclear --break", rc_cmd + ["--break"], logs, env=EMU_ENV, trace=tdir)
            if rcb == 0 or "FAIL  3 " not in outb:
                return False, "the negative control (a wrong mask in the batch) did not fail fact 3: " + outb[-600:]
            facts_ = [ln for ln in out.splitlines() if ln.startswith("PASS")]
            return True, "; ".join(f.split(": ", 1)[1] for f in facts_) + "; a wrong mask fails it"
        later("recclear", "live recording's step clear in one call: patterns identical to stock's, and its control (ColdFire)",
              "live recording's step clear in one call: patterns identical to stock's, and its control (ColdFire)",
              [rc_cmd, sorted(EMU_ENV.items())], rc_body)
        # v1.21 (owner, 2026-12-27: "recording Perform moves into a pattern"; csrc/sampler/perf.c pf_record): the real panel in
        # LIVE RECORDING; what stock's lock writer is given. --break nolive (PLAY alone) must fail facts 1 to 3
        if "pf_set" in lay:
            pr_cmd = [a.venv, "-u", "scripts/emu_perfrec.py", "--build", bdir, "--snapshot", snap, "--png-dir", work / "perfrec"]

            def pr_body(tdir):
                rc, out = run("perfrec", pr_cmd, logs, env=EMU_ENV, trace=tdir)
                if rc != 0 or "each fact passed" not in out:
                    return False, out[-1500:]
                rcb, outb = run("perfrec --break", pr_cmd + ["--break", "nolive"], logs, env=EMU_ENV, trace=tdir)
                if rcb == 0 or not all(f"FAIL  {k} " in outb for k in (1, 2, 3)):
                    return False, "the negative control (LIVE RECORDING off) did not fail facts 1 to 3: " + outb[-600:]
                return True, ("a macro turned on PERFORM in LIVE RECORDING: locks on its target's track and slot, the sound's own value "
                              "plus what the move added, inside the parameter's range; another macro on the cell not counted; the macro "
                              "back where it stood after a rest; nothing with PERF MUTE, on a MIDI track, or out of LIVE RECORDING")
            later("perfrec", "PERFORM: a macro's move in LIVE RECORDING written as parameter locks, and its control (ColdFire)",
                  "PERFORM: a macro's move in LIVE RECORDING written as parameter locks, and its control (ColdFire)",
                  [pr_cmd, sorted(EMU_ENV.items())], pr_body)

        # v1.21: the same in LIVE RECORDING. Until 2026-12-27 the harness let RECORD go as PLAY was pressed (both keys in one
        # row), so the step above has always been a grid recording; the live take reaches the recorded note's own path
        # (caller 0x4004523a). Its control leaves the note's trig bit unset and must fail fact 3. Stock against itself on a
        # clock 1 % apart (--stock-twice) moves whole notes, so one tick of a note's micro-timing is allowed, nothing else
        rl_cmd = rc_cmd + ["--take", "live"]

        def rl_body(tdir):
            rc, out = run("reclive", rl_cmd, logs, env=EMU_ENV, trace=tdir)
            if rc != 0 or "each fact passed" not in out or "PASS  0 the recording mode asked for: LIVE RECORDING on: [1, 1]" not in out:
                return False, out[-900:]
            rcb, outb = run("reclive --break", rl_cmd + ["--break"], logs, env=EMU_ENV, trace=tdir)
            if rcb == 0 or "FAIL  3 " not in outb or "PASS  0 " not in outb:
                return False, "the negative control (a recorded note's trig bit not set) did not fail fact 3: " + outb[-600:]
            return True, "; ".join(ln.split(": ", 1)[1] for ln in out.splitlines() if ln.startswith("PASS")) + "; a trig bit left unset fails it"
        later("reclive", "live recording's step clear in real LIVE RECORDING: the take identical to stock's, and its control (ColdFire)",
              "live recording's step clear in real LIVE RECORDING: the take identical to stock's, and its control (ColdFire)",
              [rl_cmd, sorted(EMU_ENV.items())], rl_body)

        # v0.96: Ericxgao's compiled checks (PR #6; v0.79's one-scan lock lookup, PERFORM's and tuning's
        # idle paths): the real slide.c, perf.c and tune.c run in unicorn. They were never in the unit
        # list (the gate's python has no unicorn, so they would only have skipped) and had not compiled
        # since v0.93 moved the slides' state to the mirror. Run with the gate's python and the
        # emulator's own unicorn package; every test must pass, none skip. Negative control: a copy of
        # csrc whose pf_apply ignores a new publication (`if (nlive)`) must fail the publication test.
        fp_py = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rs", "test/test_interrupt_fastpaths.py"]

        def fp_body(tdir):
            import shutil                       # noqa: PLC0415
            uc_pkg = pathlib.Path(os.path.abspath(a.venv)).parent.parent / "lib/python3.12/site-packages/unicorn"   # the venv, not its python's target
            if not uc_pkg.is_dir():
                return False, f"the emulator's unicorn package is not at {uc_pkg}: unchecked is not passing"
            fpdir = work / "fastpaths"
            shutil.rmtree(fpdir, ignore_errors=True)
            (fpdir / "path").mkdir(parents=True)
            (fpdir / "path" / "unicorn").symlink_to(uc_pkg, target_is_directory=True)
            env_ = {"PYTHONPATH": f"src{os.pathsep}{fpdir / 'path'}", "DN2_OS": "1.11"}
            rc, out = run("fastpaths", fp_py, logs, env=env_, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not re.fullmatch(r"\d+ passed in .*", last) or "skipped" in out:
                return False, f"every test must pass and none skip: {out[-700:]}"
            shutil.copytree(ROOT / "csrc", fpdir / "csrc")
            perf_ = fpdir / "csrc/sampler/perf.c"
            src_ = perf_.read_text()
            if src_.count("#define PF_ON 0") == 1:
                # v1.02: PERFORM off. The control lets pf_publish publish again while pf_off still says off, so
                # an offset reaches the cell: the test's off check (no offset, an idle path) must fail
                leak = "for (int m = 0; PF_ON && m < PF_N; m++)"
                if src_.count(leak) != 1:
                    return False, "the negative control's line is not in perf.c"
                perf_.write_text(src_.replace(leak, "for (int m = 0; m < PF_N; m++)"))
                rcb, outb = run("fastpaths --break", fp_py, logs, env={**env_, "FASTPATHS_CSRC": str(fpdir / "csrc")},
                                trace=tdir)
                if rcb == 0 or "test_perform_publication_retires_offsets" not in outb:
                    return False, "the negative control (pf_publish publishing while PERFORM is off) did not fail: " + outb[-500:]
                return True, (f"{last.split(' in ')[0]}, none skipped; PERFORM off: no offset applied, the idle path "
                              f"idle; pf_publish publishing again fails it")
            if src_.count("if (pf_gen != seen_gen || nlive)") != 1:
                return False, "the negative control's line is not in perf.c"
            perf_.write_text(src_.replace("if (pf_gen != seen_gen || nlive)", "if (nlive)"))
            rcb, outb = run("fastpaths --break", fp_py, logs, env={**env_, "FASTPATHS_CSRC": str(fpdir / "csrc")},
                            trace=tdir)
            if rcb == 0 or "test_perform_publication_retires_offsets" not in outb:
                return False, "the negative control (pf_apply ignoring a new publication) did not fail: " + outb[-500:]
            return True, f"{last.split(' in ')[0]}, none skipped; pf_apply ignoring a new publication fails it"
        later("fastpaths", "PR #6's compiled checks of the lock scan, PERFORM and tuning idle paths, and their control (ColdFire)",
              "PR #6's compiled checks of the lock scan, PERFORM and tuning idle paths, and their control (ColdFire)",
              [fp_py, a.venv], fp_body)

        # v0.48 (impbox, the owner: "exact dt2"): STRT, LEN, LOOP's fine records (fmt.c
        # smp_fine), on the ColdFire emulator: swapped in on ONESHOT/STRETCH/REPITCH/BOUNCE,
        # every byte back on WaveTone, none on GRID/SLICE/WERP, a fresh machine's LEN 120.00
        fs_js = work / "fineswap.json"
        fs_cmd = [a.venv, "-u", "scripts/emu_fine_swap.py", "--build", a.build, "--snapshot", snap, "--json", fs_js]

        def fs_body(tdir):
            rc, out = run("fine swap", fs_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0:
                return False, "\n".join(l for l in out.splitlines() if l.startswith("FAIL"))[-900:] or out[-900:]
            return True, (f"{last}: STRT/LEN/LOOP carry FREQ's fine words while ONESHOT (all three), STRETCH, "
                          f"REPITCH, BOUNCE (STRT, LEN) is the active track; every byte of the records and "
                          f"runtime entries back on WaveTone; none on GRID, SLICE, WERP; a fine STRT kept "
                          f"through track changes; a fresh machine's LEN at 120.00")
        later("fineswap", "STRT/LEN/LOOP fine records swapped in and out (ColdFire)",
              "STRT/LEN/LOOP fine records swapped in and out (ColdFire)", [fs_cmd, sorted(EMU_ENV.items())], fs_body)

        # v1.20 (a tester; the owner: "exactly how digitakt 2 handles the sample knob"): SAMP's knob with
        # the DT2's own value type (fmt.c samp_knob). Its control: SAMP's entry put back to stock's first
        sk_js = work / "sampknob.json"
        sk_cmd = [a.venv, "-u", "scripts/emu_samp_knob.py", "--build", a.build, "--snapshot", snap, "--json", sk_js]

        def sk_body(tdir):
            rc, out = run("sample knob", sk_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0:
                return False, "\n".join(l for l in out.splitlines() if l.startswith("FAIL"))[-900:] or out[-900:]
            rc2, out2 = run("sample knob --break", [*sk_cmd, "--break"], logs, env=EMU_ENV, trace=tdir)
            if rc2 == 0 or "FAIL 3." not in out2:
                return False, "the negative control (stock's entry) did not fail: " + out2[-500:]
            return True, (f"{last}: SAMP carries the Digitakt II's own knob type while a sample machine is the active "
                          f"track; 40 slow counts move 1..4 samples both ways, from 127 on to the FLEX buffers; stock's "
                          f"entry back on WaveTone, every byte; stock's entry on ONESHOT fails it")
        later("sampknob", "SAMP's knob as the Digitakt II's (ColdFire)",
              "SAMP's knob as the Digitakt II's (ColdFire)", [sk_cmd, sorted(EMU_ENV.items())], sk_body)

        # 2026-12-26: SMEAR (type 32): its start, pages, words and knobs, stock's records back. Its control: stock's own commit
        sm_js = work / "smearpage.json"
        sm_cmd = [a.venv, "-u", "scripts/emu_smear_page.py", "--build", a.build, "--snapshot", snap, "--json", sm_js]

        def sm_body(tdir):
            rc, out = run("smear page", sm_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0:
                return False, "\n".join(l for l in out.splitlines() if l.startswith("FAIL"))[-900:] or out[-900:]
            rc2, out2 = run("smear page --break", [*sm_cmd, "--break"], logs, env=EMU_ENV, trace=tdir)
            if rc2 == 0 or "FAIL 1." not in out2:
                return False, "the negative control (stock's commit) did not fail: " + out2[-500:]
            return True, (f"{last}: SMEAR starts at its own controls, both pages carry its names and words, WIN's knob gives its "
                          f"seven windows and FRZ's two, its sample stays through ONESHOT and back, stock's records back on WaveTone; "
                          f"changed by stock's own commit it fails")
        later("smearpage", "SMEAR's pages (ColdFire)", "SMEAR's pages (ColdFire)", [sm_cmd, sorted(EMU_ENV.items())], sm_body)

        # ... and STRT's knob: every knob step with the inputs of one of stock FREQ's makes
        # the same change (emu_fine_knob.py over emu_encoder_trace.py)
        fk_js = work / "fineknob.json"
        fk_cmd = [a.venv, "-u", "scripts/emu_fine_knob.py", "--build", a.build, "--snapshot", snap, "--json", fk_js]

        def fk_body(tdir):
            rc, out = run("fine knob", fk_cmd, logs, env=EMU_ENV, trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if rc != 0 or not last.startswith("PASS"):
                return False, out[-900:]
            return True, last[6:]
        later("fineknob", "STRT's knob against stock's fine FREQ (ColdFire)",
              "STRT's knob against stock's fine FREQ (ColdFire)", [fk_cmd, sorted(EMU_ENV.items())], fk_body)

        # the setup is done: from here on, nothing may import a module of ours (cached())
        setup_mods |= repo_modules()

        # 7. unit tests (v0.38: first of the long steps, on both cores: pytest-xdist, test by
        # test (--dist load: test_mnm.py alone is over half the time, so file by file one core
        # would wait on it). No test of TESTS shares a file with another (test_safety's
        # out/safety/waverider.syx is one test's own); module fixtures and lru_caches are built
        # in each worker. Before the SHARC runner starts, so they have both cores)
        # the audit's F65 (pass 26): a listed file that is gone was dropped in silence, and any number of
        # tests could skip; now both fail (UNIT_SKIPS names the skips allowed, `-rs` lists the ones there were)
        tests = list(TESTS)
        gone = [t for t in TESTS if not (ROOT / t).exists()]
        py_cmd = [sys.executable, "-m", "pytest", "-q", "-rs", "--color=no", "-p", "no:cacheprovider", "-m", "not slow",
                  "-n", "2", "--dist", "load", *tests]

        def py_body(tdir):
            import importlib.util               # noqa: PLC0415
            if importlib.util.find_spec("xdist") is None:
                return False, ("pytest-xdist is not installed for this python (pip install "
                               "--break-system-packages pytest-xdist): unchecked is not passing")
            if gone:
                return False, f"listed in TESTS but not in the tree: {', '.join(gone)}"
            # v0.40 (owner, 2026-11-05): the Monomachine golden runs were lost with the old
            # workspace. The owner approved ONE exception, for this DSP image only: if they are
            # missing, test_mnm's cases may go unrun when the build's section 7 and the MnM code
            # and its test are byte-identical to v0.39's (source dbbe804), which passed against
            # the real golden runs. Every other skip still counts: exactly test_mnm's cases plus
            # the one skip every run has had (EFM-SD's eighth knob) may be skipped, no more
            exc = mnm_exception()
            if isinstance(exc, str):
                return False, exc
            rc, out = run("pytest", py_cmd, logs, env={"PYTHONPATH": "src", "DN2_OS": "1.11"},  # source-level: 1.11
                          trace=tdir)
            last = out.strip().splitlines()[-1] if out.strip() else ""
            # "586 passed, 1 skipped in 512.3s (0:08:32)": the counts, as serial pytest prints them
            ok = rc == 0 and re.search(r"\b\d+ passed\b", last) is not None
            if ok:
                why = unit_skips(out, last, mnm_excepted=exc is not None)
                if why:
                    return False, f"{last} -- {why}"
            if ok and exc is not None:
                m = re.search(r"\b(\d+) skipped\b", last)
                skipped = int(m.group(1)) if m else 0
                if skipped != exc + 1 or exc != MNM_EXC_REST:
                    return False, (f"{last} -- under the MnM exception test_mnm must collect exactly "
                                   f"{MNM_EXC_REST} tests (it collected {exc}) and exactly "
                                   f"{MNM_EXC_REST + 1} may be skipped (those and EFM-SD's eighth knob), "
                                   f"not {skipped}")
                last += (f" [owner exception 2026-11-05: the Monomachine golden runs are missing, so "
                         f"test_mnm's 366 golden cases are not collected and its {exc} other tests "
                         f"skip; section 7, src/dnfw/mnm and test_mnm.py byte-identical to v0.39's "
                         f"(dbbe804), which passed them all]")
            return ok, last

        def mnm_exception():
            """None: the golden runs are there, nothing excepted. An int: the exception applies,
            that many test_mnm cases go unrun. A str: why it does not apply (a failure)."""
            golden = pathlib.Path(os.environ.get("MNM_GOLDEN",
                                                 str(ROOT.parent / "mnm132" / "research" / "golden")))
            if golden.is_dir():
                return None
            if hashlib.sha256(sec7).hexdigest() != MNM_EXC_SEC7:
                return ("the Monomachine golden runs are missing and this build's DSP image is not "
                        "v0.39's: the owner's exception (2026-11-05) does not cover it")
            for path, want in MNM_EXC_TREES.items():
                got = subprocess.run(["git", "rev-parse", f"HEAD:{path}"], cwd=ROOT,
                                     capture_output=True, text=True).stdout.strip()
                dirty = subprocess.run(["git", "status", "--porcelain", "--", path], cwd=ROOT,
                                       capture_output=True, text=True).stdout.strip()
                if got != want or dirty:
                    return (f"the Monomachine golden runs are missing and {path} differs from "
                            f"v0.39's: the owner's exception (2026-11-05) does not cover it")
            r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q",
                                "-p", "no:cacheprovider", "test/test_mnm.py"], cwd=ROOT,
                               capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src"})
            m = re.search(r"\b(\d+) tests? collected\b", r.stdout)
            if r.returncode != 0 or not m:
                return "the MnM exception could not count test_mnm's cases: unchecked is not passing"
            return int(m.group(1))
        if wanted("unit"):
            gate("unit tests", *cached("unit tests", [py_cmd], py_body))

        # the SHARC runner (v0.25: beside the ColdFire steps, on its own core)
        if dsp_changed and sharc_want:
            sharc = threading.Thread(target=sharc_thread, daemon=True)
            sharc.start()

        # 5, 5b, 6, 6b..6r. the ColdFire emulator steps, quickest first (EMU); after each, a
        # SHARC part that has failed stops the gate
        ran = set()
        for sid, _gname in EMU:
            if a.emu_jobs <= 1 and sid in plan and wanted(sid):
                gname, cname, cmds, body = plan[sid]
                sharc_failed()
                gate(gname, *cached(cname, cmds, body))
                ran.add(sid)
                sharc_failed()

        # --emu-jobs: the same steps, commands, checks and reuse records, --emu-jobs of them at a time, started in EMU's order.
        # Each is its own process with its own files (outputs_apart), its own trace and its own trap log (by thread). A
        # verdict is given as a step ends; the first failure stops the gate, as before
        todo = [sid for sid, _gname in EMU if sid in plan and wanted(sid) and sid not in ran]
        if todo:
            import concurrent.futures as _cfe   # noqa: PLC0415
            bad = outputs_apart({sid: plan[sid][2] for sid in todo}, work)
            if bad:
                gate("ColdFire steps side by side", False, f"two steps write the same file: {bad}")
            with _cfe.ThreadPoolExecutor(max_workers=a.emu_jobs) as ex:
                futs = {ex.submit(cached, plan[sid][1], plan[sid][2], plan[sid][3]): sid for sid in todo}
                left = set(futs)
                try:
                    while left:
                        done, left = _cfe.wait(left, timeout=10, return_when=_cfe.FIRST_COMPLETED)
                        for f in sorted(done, key=lambda x: todo.index(futs[x])):
                            gate(plan[futs[f]][0], *f.result())
                            ran.add(futs[f])
                        sharc_failed()
                except BaseException:           # no step starts after this; the ones running are ended
                    HALT.set()
                    for f in left:
                        f.cancel()
                    for proc in list(LIVE):
                        proc.kill()
                    raise

        if sharc is not None:
            print("  (waiting for the SHARC runner)", flush=True)
            sharc.join()
            if only is None:
                good = len(sharc_box) == len(gate_sharc.parts()) and all(ok for ok, _ in sharc_box)
                gate("SHARC runner", good, "; ".join(d for _, d in sharc_box) if sharc_box
                     else "the runner did not finish")
            else:
                for k, steps in enumerate(sharc_want):
                    ok, d = sharc_box[k] if k < len(sharc_box) else (False, "did not run: an earlier part failed")
                    gate(f"SHARC runner: {','.join(steps)}", ok, d)
                    ran.add("sharc:" + "+".join(steps))
            # December stability plan (2026-12-11): the DSP's memory, from every part's record (scripts/sharc_memmap.py):
            # no word of ours shared outside docs/memmap.json's reviewed shares, and no object touching memory outside
            # its reviewed footprint (docs/memmap-footprint.json). After the parts: they made the records
            if wanted("memmap") and sharc_box and all(ok for ok, _ in sharc_box):
                have, missing = gate_sharc.memmap_files()
                if missing:
                    gate("DSP memory map", False, f"no record for the parts {missing}: run them again (out/memmap/)")
                else:
                    rc_m, out_m = run("memmap", [a.sharc_py or sys.executable, "scripts/sharc_memmap.py", "--merge",
                                                 *map(str, have), "--out", work / "memmap.json"], logs)
                    gate("DSP memory map", rc_m == 0, "every shared word reviewed, every object inside its footprint"
                         if rc_m == 0 else out_m.strip()[-800:])
                ran.add("memmap")

    except Stop as s:
        for proc in list(LIVE):                 # the SHARC runner, if it is still going
            proc.kill()
        print(f"\nGATE FAILED at: {s}\n\n  DO NOT FLASH {a.build.name}.\n  Logs: {logs}")
        return 1

    if only is not None:
        # v0.38: --only: the steps asked for, each recorded in the reuse cache as a full run
        # would record it. Never a gate pass: no record beside the build, no clearance
        ran |= {sid for sid, _ in FIRST if sid in only and sid not in ("dsp-identity", "hwrules")}
        ran |= {sid for sid in ("dsp-identity", "hwrules") if sid in only and dsp_changed}
        missing = sorted(only - ran)
        print(f"ONLY {', '.join(sorted(only))}: " + ("each asked-for step passed" if not missing else
              f"passed, but {', '.join(missing)} did not apply to this build (not run)")
              + f"\n  logs: {logs}\n\n  A PARTIAL RUN, NOT A GATE: do not flash on it. Only a full run of "
              f"ship_gate.py on {a.build.name} can clear it.")
        return 0 if not missing else 3

    record = {"build": a.build.name, "sha256": sha, "stock": a.stock.name,
              "date": datetime.datetime.now().isoformat(timespec="seconds"),
              "gates": results, "logs": str(logs),
              "interpreters": {"SHARC runner": a.sharc_py, "coupled (THRES, FLEX)": a.coupled_py,
                               "ColdFire steps": a.venv},
              "reused": {k: f"the pass of {v}: every file it read is byte-identical" for k, v in reused.items()}}
    out = a.build.with_name(a.build.name + ".gate.json")
    out.write_text(json.dumps(record, indent=2))
    print(f"ALL GATES PASS on sha256 {sha[:16]}…\n  record: {out}\n\n"
          f"  CLEARED TO FLASH: {a.build.name}\n  (only this exact file; any change needs a new gate)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
