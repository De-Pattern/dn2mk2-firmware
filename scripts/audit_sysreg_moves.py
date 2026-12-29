"""Stability audit, pass 40 (F87's part 1, not taken): every instruction of our objects that names a group-7 (system)
register in a universal-register field, by digikit's reading (the runner's decoder): its form, the register, the source
line. selas numbers group 7 its own way in the direct-address move (form 14a) and selmap prints its numbers back under the
same names, so the decode part cannot see a wrong one; this reads them as the chip's coding does.

    python3 scripts/audit_sysreg_moves.py WORKTREE        (digikit-wt-sharcemu beside it, under /home/claude/dn2)

Control: rel/v121 (v1.21-t1) lists plate's two `ASTAT` lines as MMASK; fix/pass38, after F87's fix, lists none.
"""
import sys, json, pathlib, collections
ROOT = pathlib.Path(sys.argv[1])
sys.path[:0] = [str(ROOT / "src"), "/home/claude/dn2/digikit-wt-sharcemu/tools"]
from dnfw.image import sharc_object
from sharc_core.sequencer import decode_at
from sharc_core.encoding import UREG_NAMES
SH = ROOT / "csrc/waverider/sharc"
DECODED = ("perc", "smp", "smear", "block_count", "ping", "stereo", "pvmix", "plate", "park", "fxrest", "click", "page_slip",
           "entry_mark", "idle_load")
hits = collections.Counter()
for name in DECODED:
    p = SH / f"{name}.json"
    if not p.exists():
        continue
    spec = json.loads(p.read_text())
    code = sharc_object.load_bytes(bytes.fromhex(spec["object_parcels_be"]))
    lines = [ln for ln in (SH / f"{name}.asm").read_text().splitlines()
             if (t := ln.split("//", 1)[0].strip()) and not t.startswith(".") and not t.endswith(":")]
    for k, off in enumerate(spec["instruction_offsets"]):
        i = decode_at(code, 0, off // 2)
        f = i.fields or {}
        regs = [v for kk, v in f.items() if "ureg" in kk and isinstance(v, int)]
        g7 = [UREG_NAMES[r] if r < len(UREG_NAMES) else hex(r) for r in regs if 0x70 <= r < 0x80]
        if g7:
            hits[(i.type_name, tuple(g7))] += 1
            print(name, f"+{off}", i.type_name, g7, "|", lines[k].strip())
print("TOTAL", sum(hits.values()), dict(hits))
