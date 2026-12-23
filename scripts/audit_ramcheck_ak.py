"""Stability audit pass 27 (F66's other half): trial AK's ramcheck rules on a release's own tree.

Run from a worktree with 00_Resources, with trial AK's `src/dnfw/mods/ramcheck.py` copied beside the tree's own
as `src/dnfw/mods/ramcheck_ak.py` (so the tree's mods, layout and ram() are its own, and only the check is AK's):

    PYTHONPATH=src DN2_OS=1.11 python3 PATH/audit_ramcheck_ak.py LABEL [--json OUT]

For every mod that changes MAIN OS: the names its bytes hold that its ram() does not, by the tree's own ramcheck and
by AK's (code: the ranges the build records as executing, derived from the tree's waverider layout as the gate's
code_ranges() does; data: the chunk at 0x47000000, the gate's DATA_ONLY, when the build has it), and, under AK, each
name still left with the instruction or bytes around it.
"""
from __future__ import annotations

import json
import pathlib
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, "src")
from dnfw.cli.files import read_image                      # noqa: E402
from dnfw.cli.mods import REGISTRY, _apply_default         # noqa: E402
from dnfw.firmware.load import load                        # noqa: E402
from dnfw.mods import platform, ramcheck, ramcheck_ak      # noqa: E402
from dnfw.patch import area                                # noqa: E402


def facts(mid: str, mod) -> dict:
    if hasattr(mod, "code_ranges"):
        spans = mod.code_ranges()
        return {"code": [r for v in spans.values() for r in v], "data": set(getattr(mod, "DATA_ONLY", {}))}
    if mid != "waverider":
        return {"code": [], "data": set()}
    lay = mod.SPEC["layout"]
    code = [(lay["is_wr"], lay["labels"])] if "is_wr" in lay and "labels" in lay else []
    if "c_load" in lay:
        code.append((lay["c_load"], lay["c_text_end"]))
    if "mchunk_code_end" in lay:
        code.append((lay["slot_shim"], lay["name_long_5"]))
    return {"code": code, "data": {0x47000000}}


def around(content: bytes, at: int) -> str:
    for cid, blob in platform.split(content)[1]:
        if cid == area.CODE:
            c = area.CodeChunk.unpack(blob)
            if c.load <= at < c.load + len(c.image):
                o = at - c.load
                lo = max(0, o - 6)
                with tempfile.NamedTemporaryFile(suffix=".bin") as f:
                    f.write(c.image[lo:o + 8]); f.flush()
                    out = subprocess.run(["m68k-linux-gnu-objdump", "-D", "-b", "binary", "-m", "m68k:cfv4e",
                                          f"--adjust-vma={c.load + lo:#x}", f.name], capture_output=True, text=True).stdout
                dis = [ln.strip() for ln in out.split("<.data>:")[-1].strip().splitlines()]
                return f"chunk {c.load:#x}: {c.image[lo:o + 8].hex(' ', 2)} | " + " ; ".join(dis)
    return "MAIN OS (a changed run)"


def main() -> int:
    label = sys.argv[1]
    fw = load(read_image(pathlib.Path("00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")))
    stock = fw.container.find(3).unpack()
    tmp = pathlib.Path(tempfile.mkdtemp())
    rep = {"label": label, "takes_long opcodes": len(ramcheck_ak.long_opcodes()), "mods": {}}
    for mid, mod in REGISTRY.items():
        res = _apply_default(mod, fw, tmp)
        if 3 not in res.payloads:
            continue
        content = res.payloads[3]
        ram, nr = getattr(mod, "ram", list)(), getattr(mod, "NOT_RAM", ())
        old = ramcheck.undeclared(stock, content, ram, nr)
        f = facts(mid, mod)
        new = ramcheck_ak.undeclared(stock, content, ram, nr, **f)
        row = {"as it is": len(old), "under AK": len(new),
               "code ranges": [(hex(a), hex(b)) for a, b in f["code"]],
               "left": [(hex(at), hex(v), around(content, at)) for at, v in new]}
        if old or new:
            print(f"{label} {mid}: as it is {len(old)}, under AK {len(new)}", flush=True)
            for r in row["left"]:
                print("    ", r, flush=True)
        rep["mods"][mid] = row
    if "--json" in sys.argv:
        pathlib.Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
