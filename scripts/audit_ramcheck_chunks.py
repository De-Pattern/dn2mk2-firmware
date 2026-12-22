"""Stability audit pass 26 (F66): per mod, the addresses above BSS its bytes name that its ram() does not hold, split into
those pointing into one of its own CODE chunks that ram() leaves out and the rest. Run from a worktree with 00_Resources:
    PYTHONPATH=src DN2_OS=1.11 python3 scripts/audit_ramcheck_chunks.py
"""
import sys, pathlib, tempfile, json, struct
sys.path.insert(0, "src")
from dnfw.mods import ramcheck, platform
from dnfw.patch import area
from dnfw.cli.files import read_image
from dnfw.cli.mods import REGISTRY, _apply_default
from dnfw.firmware.load import load
fw = load(read_image(pathlib.Path("00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")))
stock = fw.container.find(3).unpack()
tmp = pathlib.Path(tempfile.mkdtemp())
for mid, mod in REGISTRY.items():
    res = _apply_default(mod, fw, tmp)
    if 3 not in res.payloads: continue
    content = res.payloads[3]
    ram = getattr(mod, "ram", list)()
    found = ramcheck.undeclared(stock, content, ram, getattr(mod, "NOT_RAM", ()))
    if not found: continue
    chunks = []
    if len(content) > platform.STOCK_LENGTH:
        for cid, data in platform.split(content)[1]:
            if cid == area.CODE:
                c = area.CodeChunk.unpack(data); chunks.append((c.load, c.load + len(c.image)))
    declared = [(x.start, x.end) for x in ram if x.section == ramcheck.RAM]
    undecl_chunks = [c for c in chunks if not any(lo <= c[0] < hi for lo, hi in declared)]
    in_chunk = [(a, v) for a, v in found if any(lo <= v < hi for lo, hi in undecl_chunks)]
    print(mid, "undeclared names:", len(found), "| CODE chunks not in ram():", [(hex(a), hex(b)) for a, b in undecl_chunks],
          "| names pointing into them:", len(in_chunk), "| the rest (ASCII, instruction pairs, misaligned):", len(found) - len(in_chunk))
