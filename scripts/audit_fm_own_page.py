"""Stability audit pass 27 (the long task, F57/F58 item 2): is FM TONE's (and FM DRUM's) silence under trial AH the
runner's frame or AH?

`sharc_waverider_m5.base_frame` gives track 0 WaveTone's machine page (`machines[1]`, group 1) whatever machine T0
is: so its FM TONE case (`fm_tone_note`, t0=0) strikes FM TONE with WaveTone's values in FM TONE's slots 25..64.
`m4.init_sound` already holds each machine's own init page (the firmware's parameter table, groups 0..3). This strikes
one stock machine on track 0 with either page, the rest MIDI, on stock's own section 7, and reports track 0's peak after
the machines, at the amp stage's input (R12 = its buffer at m3.AMP_STAGE), at the end of the per-block call, and the
FM voice words pass 25 found 0 under AH (voice 0: 0x2412b4, 0x2412b8, 0x2412e8, 0x24131c, 0x241320).

    cd <worktree> && ../pypy-venv/bin/python PATH/audit_fm_own_page.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu --typ 0 --page own|wavetone [--blocks 8] [--warm] [--json OUT]
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path.cwd() / "scripts"))
import sharc_waverider_m5 as R                                   # noqa: E402
import sharc_waverider_m3 as m3                                  # noqa: E402
from sharc_waverider_m5 import FR, fx, m1, m2, m4, V             # noqa: E402

VOICE_WORDS = (0x2412B4, 0x2412B8, 0x2412E8, 0x24131C, 0x241320)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=8)
    ap.add_argument("--typ", type=int, default=0)
    ap.add_argument("--page", choices=("own", "wavetone"), default="own")
    ap.add_argument("--warm", action="store_true")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    # "wavetone" is exactly base_frame's track 0 (WaveTone's page and its Osc1 Tune at 0 semitones, slot 25);
    # "own" is the machine's init page as the parameter table gives it (its slot 25 is its own parameter)
    page = dict(machines.get(a.typ, {})) if a.page == "own" else {**machines.get(1, {}), R.TUN1: R.TUN1_ZERO}

    def fr(b):
        f = FR.init_frame(sound, a.typ, trigger=(b == 1), track0=page)
        f.header(FR.NOTE, 0, 0x3C00)
        return f.to_bytes()

    img = R.Image(dk, stock)
    pin = collections.defaultdict(float)

    def amp(r):
        bufs = [m2.word(r.state, V.TRACK_BUFFERS + 4 * t) for t in range(16)]
        x = m2.word_reg(r, "R12")
        if x in bufs:
            t = bufs.index(x)
            pin[t] = max(pin[t], max(abs(v) for v in m2.floats(r.state, x, 32)))

    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=a.warm)
        run = R.run_blocks(init, fr, a.blocks, extra_hooks={m3.AMP_STAGE: amp})
    if not run["ok"]:
        print("run failed:", run.get("halt"))
        raise SystemExit(1)
    pk = lambda v: max((abs(x) for x in v), default=0.0)        # noqa: E731
    st = run["state"].state if hasattr(run["state"], "state") else run["state"]
    res = {"typ": a.typ, "page": a.page, "warm": a.warm, "page_slots": len(page),
           "after_machines": [round(pk(run["machine"][b][0]), 4) for b in range(a.blocks)],
           "amp_in": round(pin[0], 4),
           "end_of_chain": [round(pk(run["buffers"][b][0]), 4) for b in range(a.blocks)],
           "voice_words": {hex(w): hex((m2.word(st, w) or 0) & 0xFFFFFFFF) for w in VOICE_WORDS}}
    print(json.dumps(res))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
