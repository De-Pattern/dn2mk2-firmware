"""Stability audit pass 26 (F66): each address above BSS that waverider names and its ram() does not hold, classified by
disassembling its CODE chunks (m68k-linux-gnu-objdump -m m68k:cfv4e): an operand of an instruction, bytes that straddle
instructions, data, or a MAIN OS site. From a worktree with 00_Resources: PYTHONPATH=src DN2_OS=1.11 python3 scripts/audit_ramcheck_disasm.py
"""
import sys, pathlib, tempfile, json, struct, subprocess, re
sys.path.insert(0, "src")
from dnfw.mods import ramcheck, platform
from dnfw.patch import area
from dnfw.cli.files import read_image
from dnfw.cli.mods import REGISTRY, _apply_default
from dnfw.firmware.load import load
fw = load(read_image(pathlib.Path("00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip")))
stock = fw.container.find(3).unpack()
tmp = pathlib.Path(tempfile.mkdtemp())
w = REGISTRY["waverider"]
content = _apply_default(w, fw, tmp).payloads[3]
found = ramcheck.undeclared(stock, content, w.ram(), ())
chunks = []
for cid, data in platform.split(content)[1]:
    if cid == area.CODE:
        c = area.CodeChunk.unpack(data); chunks.append((c.load, c.image))
lay = json.loads(pathlib.Path("src/dnfw/mods/waverider_code.json").read_text())["layout"]
text_end = lay["c_text_end"]
dis = {}
for load_, img in chunks:
    f = tmp / f"c{load_:x}.bin"; f.write_bytes(img)
    out = subprocess.run(["m68k-linux-gnu-objdump", "-D", "-b", "binary", "-m", "m68k:cfv4e", f"--adjust-vma={load_:#x}", str(f)],
                         capture_output=True, text=True).stdout
    ins = []
    for ln in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+((?:[0-9a-f]{4} )+)\s*(.*)", ln)
        if m:
            a = int(m.group(1), 16); n = len(m.group(2).split()) * 2
            ins.append((a, a + n, m.group(3)))
    dis[load_] = (len(img), ins)
rows = {"operand of an instruction": [], "spans instructions (opcode bytes)": [], "data (not code)": [], "not in a chunk": []}
for at, v in found:
    ch = next((l for l in dis if l <= at < l + dis[l][0]), None)
    if ch is None:
        rows["not in a chunk"].append((hex(at), hex(v))); continue
    is_text = (ch == lay["c_load"] and at < text_end) or ch in (0x467A8000, 0x467B8000, lay["is_wr"], lay["slot_shim"])
    if not is_text:
        rows["data (not code)"].append((hex(at), hex(v), hex(ch))); continue
    hit = next((i for i in dis[ch][1] if i[0] < at and at + 4 <= i[1]), None)
    if hit and (f"{v:x}" in hit[2] or f"{v:#x}" in hit[2]):
        rows["operand of an instruction"].append((hex(at), hex(v), hit[2][:60]))
    else:
        start = next((i for i in dis[ch][1] if i[0] <= at < i[1]), None)
        rows["spans instructions (opcode bytes)"].append((hex(at), hex(v), start[2][:50] if start else None))
print(json.dumps({k: (len(x), x) for k, x in rows.items()}, indent=0))
