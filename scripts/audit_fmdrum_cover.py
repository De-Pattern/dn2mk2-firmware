"""Stability audit pass 28 (the long task, F57/F58 item 2): FM DRUM is silent in every runner. Which of its code runs?

FM DRUM (type 2) on track 0 with its own init page (`m4.init_sound`'s parameter table), struck on block 1, the rest MIDI, as
`audit_fm_own_page.py`. Per block: how many instructions ran in a pc range (default FM DRUM's render reads, 0x1c778b..0x1c8a90,
pass 25), which pcs ran in one block and not another, the peak after the machines, and every DM write in a data range
(default 0x246800..0x247400, FM DRUM's voice words read in pass 25) by writer pc with the largest |float| written.

    cd <worktree> && ../pypy-venv/bin/python PATH/audit_fmdrum_cover.py --image ../Digitone_II_OS1.11.syx \
        --digikit ../digikit-wt-sharcemu [--typ 2] [--blocks 4] [--pcs 1c778b-1c8a90] [--data 246800-247400] [--json OUT]
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path.cwd() / "scripts"))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import FR, fx, m1, m2, m4                # noqa: E402


def f32(v):
    return struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=pathlib.Path, required=True)
    ap.add_argument("--digikit", type=pathlib.Path, required=True)
    ap.add_argument("--blocks", type=int, default=4)
    ap.add_argument("--typ", type=int, default=2)
    ap.add_argument("--pcs", default="1c778b-1c8a90")
    ap.add_argument("--data", default="246800-247400")
    ap.add_argument("--fill", default=None, help="HEX: every slot of the page that is 0 set to this (a test of the page)")
    ap.add_argument("--set", default="", help="SLOT=HEX,...: these slots of the page set")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    plo, phi = (int(x, 16) for x in a.pcs.split("-"))
    dlo, dhi = (int(x, 16) for x in a.data.split("-"))
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    import sharc_core.memory as mem                               # noqa: PLC0415
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    R.OUT.mkdir(parents=True, exist_ok=True)
    page = dict(machines.get(a.typ, {}))
    if a.fill:
        page = {k: (v or int(a.fill, 16)) for k, v in page.items()}
    for kv in filter(None, a.set.split(",")):
        k, v = kv.split("=")
        page[int(k)] = int(v, 16)
    blk = {"b": -1}
    cover: dict = collections.defaultdict(collections.Counter)
    writes: dict = collections.defaultdict(dict)

    def fr(b):
        blk["b"] = b
        f = FR.init_frame(sound, a.typ, trigger=(b == 1), track0=page)
        f.header(FR.NOTE, 0, 0x3C00)
        return f.to_bytes()
    orw, orr = mem._dm_write, mem._dm_read
    reads: dict = collections.defaultdict(dict)      # pc -> address -> [n, last value], in the pc range, blocks 2..

    def rd(state, address, width, *x, **k):
        out = orr(state, address, width, *x, **k)
        pc = getattr(state, "pc_sw", 0)
        if plo <= pc <= phi and blk["b"] >= 2:
            av = getattr(address, "value", address)
            if isinstance(av, int):
                e = reads[f"{pc:#x}"].setdefault(f"{av:#x}", [0, None])
                e[0] += 1
                v = getattr(out, "value", out)
                e[1] = f"{v & 0xFFFFFFFF:#x}" if isinstance(v, int) else str(v)[:40]
        return out

    def wr(state, address, width, value, *x, **k):
        av = getattr(address, "value", address)
        if isinstance(av, int) and dlo <= av < dhi:
            vv = getattr(value, "value", None)
            pc = getattr(state, "pc_sw", 0)
            e = writes[blk["b"]].setdefault(f"{pc:#x}", {"n": 0, "lo": av, "hi": av, "max_abs": 0.0, "last": None, "at": {}})
            if isinstance(vv, int) and len(e["at"]) < 16:
                e["at"][f"{av:#x}"] = f"{vv & 0xFFFFFFFF:#x}"
            e["n"] += 1
            e["lo"], e["hi"] = min(e["lo"], av), max(e["hi"], av)
            if isinstance(vv, int):
                fv = abs(f32(vv))
                if fv == fv:
                    e["max_abs"] = max(e["max_abs"], fv)
                e["last"] = f"{vv & 0xFFFFFFFF:#x}"
        return orw(state, address, width, value, *x, **k)
    for m in list(sys.modules.values()):
        for name, old, new in (("_dm_write", orw, wr), ("_dm_read", orr, rd)):
            if getattr(m, name, None) is old:
                try:
                    setattr(m, name, new)
                except (AttributeError, TypeError):
                    pass
    hooks = {}
    for pc in range(plo, phi + 1):
        hooks[pc] = (lambda pc: lambda r: cover[blk["b"]].update((pc,)))(pc)
    img = R.Image(dk, stock)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        init = R.init_on(snap, mach, img, warm=True)
        run = R.run_blocks(init, fr, a.blocks, extra_hooks=hooks)
    if not run["ok"]:
        print("run failed:", run.get("halt"))
        raise SystemExit(1)
    pk = lambda v: max((abs(x) for x in v), default=0.0)        # noqa: E731
    res = {"typ": a.typ, "pcs": a.pcs, "data": a.data, "fill": a.fill, "set": a.set,
           "after_machines": [round(pk(run["machine"][b][0]), 6) for b in range(a.blocks)],
           "end_of_chain": [round(pk(run["buffers"][b][0]), 6) for b in range(a.blocks)],
           "instructions_in_range": {b: sum(c.values()) for b, c in sorted(cover.items())},
           "distinct_pcs": {b: len(c) for b, c in sorted(cover.items())}}
    blocks = sorted(cover)
    for b0, b1 in zip(blocks, blocks[1:]):
        res[f"ran in {b0} not {b1}"] = [hex(p) for p in sorted(set(cover[b0]) - set(cover[b1]))][:80]
        res[f"ran in {b1} not {b0}"] = [hex(p) for p in sorted(set(cover[b1]) - set(cover[b0]))][:80]
    res["hot (block 2)"] = [(hex(p), n) for p, n in cover.get(2, collections.Counter()).most_common(24)]
    res["reads (blocks 2..): pc -> address -> [n, last]"] = {pc: dict(sorted(v.items())[:8]) | ({"...": len(v)} if len(v) > 8 else {})
                                                              for pc, v in sorted(reads.items())}
    st = run["state"].state if hasattr(run["state"], "state") else run["state"]
    res["tables"] = {f"{a:#x}": [f"{(m2.word(st, a + 4 * j) or 0) & 0xFFFFFFFF:#x}" for j in range(8)]
                     for a in (0x200779F8, 0x200781F8)}
    res["writes"] = {b: {pc: {**e, "lo": hex(e["lo"]), "hi": hex(e["hi"])} for pc, e in sorted(w.items())} for b, w in sorted(writes.items())}
    print(json.dumps({k: v for k, v in res.items() if k != "writes"}, indent=0)[:6000])
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
