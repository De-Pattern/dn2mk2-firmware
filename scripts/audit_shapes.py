#!/usr/bin/env python3
"""Audit pass 38 (2026-12-28): every instruction of ours held against the instruction shapes stock's DSP code has.

    python3 scripts/audit_shapes.py STOCK_DB DIGIKIT TREE [TREE...] --blob SECTION_7 [--json OUT] [--show N] [--control]

STOCK_DB  digikit's `tools/sharcdb.py build` database of stock's section 7 (DN2 1.11); never committed
DIGIKIT   a digikit checkout (its tools/ hold the decoder and the renderer the database was built with)
TREE      a firmware tree: its csrc/waverider/sharc/*.json objects (object_parcels_be, instruction_offsets)
          and src/dnfw/waverider/sharc_code.json (each object's load_sw) are read

A shape is an instruction with its register numbers, immediates and addresses taken out: the decoder's form,
its rendered text with every register name reduced to its letter (R, F, I, M, B, L; a system register keeps
its name) and every number to '#' (its sign kept), and for an immediate shift its count's upper bits (DATAEX)
as stock writes them (all set for a negative count, clear for a positive one) or not. Stock's shapes are those
of its aligned instructions inside functions. A shape of ours that stock never uses is listed: each one wants
a look at its bytes beside stock's nearest instruction, because the emulator runs what its decoder reads and a
unit runs what the chip reads (the case that taught this: a negative shift count beside a memory move, written
without its upper bits, which the emulator ignores and the chip refuses).

Exit 0 always: this is a lead finder, not a verdict. Its control (--control) adds that instruction,
`R9 = LSHIFT R8 BY -8, DM(I1, M6) = R3` as `83be8180f898`, to the first tree and checks it is listed.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sqlite3
import sys

NUM = re.compile(r"(?<![A-Za-z0-9_])(-?)(0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:e[-+]?\d+)?)")
REG = re.compile(r"\b([RFIMBL])(\d{1,2})\b")
NOTE = re.compile(r"\s*\[(?!parallel)[^\]]*\]")
SHIFT_OPS = ("lshift", "ashift", "rot")


def norm(text: str) -> str:
    t = NOTE.sub("", text or "")
    t = REG.sub(lambda m: m[1], t)
    t = NUM.sub(lambda m: m[1] + "#", t)
    return re.sub(r"\s+", " ", t).strip()


def dataex_kind(form: str, fields: dict, text: str) -> str:
    """for an immediate shift: whether DATAEX is as stock writes it for the count's sign"""
    if not form.startswith(("6a", "6b")):
        return ""
    low = (text or "").lower()
    m = re.search(r"\b(" + "|".join(SHIFT_OPS) + r")\(\s*[rf]?\d*\s*,\s*(-?)(0x[0-9a-f]+|\d+)\s*\)", low)
    if not m:
        return ""
    dx = fields.get("dataex[3:0]")
    neg = m[2] == "-"
    want = 15 if neg else 0
    return f" {{dataex {'as stock' if dx == want else f'NOT as stock: {dx} for a {'negative' if neg else 'positive'} count'}}}"


def shape(form: str, fields: dict, text: str) -> str:
    return f"{form}: {norm(text)}{dataex_kind(form, fields, text)}"


def stock_shapes(db: str) -> tuple[collections.Counter, dict]:
    c = sqlite3.connect(db)
    out, ex = collections.Counter(), {}
    for sw, form, fields, text, raw in c.execute(
            "SELECT sw, form, fields, mnemonic, raw FROM insn WHERE aligned=1 AND function_sw IS NOT NULL"):
        s = shape(form, json.loads(fields), text)
        out[s] += 1
        ex.setdefault(s, (hex(sw), raw, text))
    return out, ex


def our_instructions(tree: pathlib.Path, dk_tools: pathlib.Path, blob: str, extra: list | None = None):
    sys.path[:0] = [str(dk_tools), str(tree / "src")]
    import sharcfn  # noqa: E402
    import sharcldr  # noqa: E402
    mem = sharcldr.LoadedMemory.from_stream(pathlib.Path(blob).read_bytes())
    import sharcinv  # noqa: E402
    from sharc_core.sequencer import decode_at  # noqa: E402  (the runner's own decode: dk.st.decode_at)
    at = json.loads((tree / "src/dnfw/waverider/sharc_code.json").read_text(encoding="utf-8"))
    for name, v in sorted(at.items()):
        if not isinstance(v, dict) or "load_sw" not in v:
            continue
        spec_p = tree / "csrc/waverider/sharc" / f"{name}.json"
        if not spec_p.exists():
            continue
        spec = json.loads(spec_p.read_text(encoding="utf-8"))
        be = bytes.fromhex(spec["object_parcels_be"])
        code = bytearray(be)
        code[0::2], code[1::2] = be[1::2], be[0::2]
        code = bytes(code)
        offs = spec["instruction_offsets"]
        load = int(v["load_sw"], 16)
        items = [(name, k, off, (offs[k + 1] if k + 1 < len(offs) else len(code)) - off, code, load + off // 2)
                 for k, off in enumerate(offs)]
        if extra and name == extra[0]:
            items += [(f"{name}+control", 0, 0, len(extra[1]), extra[1], load)]
        for obj, _k, off, n, data, sw in items:
            insn = decode_at(data, sw - off // 2, sw)
            if insn is None or insn.kind == "unknown":
                yield obj, off, sw, None, {}, "?", data[off:off + n].hex(), n
                continue
            text, _notes, _gap = sharcfn.render_instruction(sw, insn, mem, set(), collections.Counter(), [])
            yield (obj, off, sw, insn.type_name, sharcinv.merge_fields(insn.fields) | dict(insn.fields), text,
                   data[off:off + (insn.length_bytes or n)].hex(), insn.length_bytes)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stock_db")
    ap.add_argument("digikit")
    ap.add_argument("trees", nargs="+")
    ap.add_argument("--blob", required=True, help="stock's section_7_BLOB.bin (for the renderer's address notes)")
    ap.add_argument("--json")
    ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--control", action="store_true", help="add the refused shift beside a store to the first tree's first object")
    a = ap.parse_args()
    st, st_ex = stock_shapes(a.stock_db)
    print(f"stock: {sum(st.values())} aligned instructions inside functions, {len(st)} shapes")
    shifts = {s: v for s, v in st.items() if "{dataex" in s}
    print(f"  immediate shifts by stock: {sum(shifts.values())}, DATAEX not as its sign wants: "
          f"{sum(v for s, v in shifts.items() if 'NOT as stock' in s)}")
    dk = pathlib.Path(a.digikit) / "tools"
    report, before = {}, None
    for n, t in enumerate(a.trees):
        tree = pathlib.Path(t)
        extra = None
        if a.control and n == 0:
            raw = bytes.fromhex("83be8180f898")          # stored big-endian per parcel in the image: swap to memory order
            extra = ["perc", bytes(b for i in range(0, 6, 2) for b in (raw[i + 1], raw[i]))]
        ours = collections.defaultdict(list)
        width_bad = []
        for obj, off, sw, form, fields, text, raw, length in our_instructions(tree, dk, a.blob, extra):
            if form is None:
                width_bad.append((obj, off, raw))
                continue
            ours[shape(form, fields, text)].append((obj, off, hex(sw), raw, text))
        new = {s: v for s, v in ours.items() if s not in st}
        n_ins = sum(len(v) for v in ours.values())
        print(f"\n{tree}: {n_ins} instructions, {len(ours)} shapes, {len(new)} not in stock "
              f"({sum(len(v) for v in new.values())} instructions); undecoded {len(width_bad)}")
        if before is not None:
            fresh = sorted(s for s in new if s not in before)
            gone = sorted(s for s in before if s not in new)
            print(f"  not in stock and new since {a.trees[n - 1]}: {len(fresh)}; gone: {len(gone)}")
            for s in fresh:
                print(f"    + {s}  x{len(new[s])}: " + "; ".join(f"{o}+{off} {r} '{tx}'" for o, off, _sw, r, tx in new[s][:a.show]))
            for s in gone:
                print(f"    - {s}")
        else:
            for s in sorted(new, key=lambda s: -len(new[s])):
                objs = collections.Counter(o for o, *_ in new[s])
                print(f"  {s}  x{len(new[s])} ({', '.join(f'{o} {k}' for o, k in objs.most_common())}): "
                      + "; ".join(f"{o}+{off} {r} '{tx}'" for o, off, _sw, r, tx in new[s][:a.show]))
        report[str(tree)] = {"instructions": n_ins, "shapes": len(ours), "undecoded": width_bad,
                             "not_in_stock": {s: {"count": len(v), "objects": dict(collections.Counter(o for o, *_ in v)),
                                                  "examples": v[:a.show]} for s, v in sorted(new.items())}}
        if a.control and n == 0:
            hit = [s for s, v in new.items() if any(o.endswith("+control") for o, *_ in v)]
            print(f"  control (83be8180f898 added): {'LISTED: ' + hit[0] if hit else 'NOT LISTED: the tool is blind'}")
            report[str(tree)]["control"] = hit
        before = new
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({"stock_shapes": len(st), "trees": report}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
