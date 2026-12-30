"""hwrules on a tree with no build: section 7 as the runner builds it (dsp.section7(stock))."""
import os, pathlib, sys, tempfile
ROOT = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
import gate_hwrules as GH
from dnfw.waverider import dsp
stock_syx, skill = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
scripts = skill / "skills" / "digitone-2-modding-skill" / "scripts"
with tempfile.TemporaryDirectory() as ws:
    wsp = pathlib.Path(ws)
    (wsp / "repos").mkdir(); (wsp / "repos" / "dnfw").symlink_to(ROOT); (wsp / "extracted").mkdir()
    stock7 = GH.section7(stock_syx); build7 = dsp.section7(stock7)
    (wsp / "extracted" / "section_7.bin").write_bytes(stock7)
    os.environ["DN2_WORKSPACE"] = ws
    sys.path.insert(0, str(scripts))
    import dn2frame as D, hwrules
    img, base = D.image_from_sec7(build7), D.image_from_sec7(stock7)
    rs = GH.ranges()
    bad = hwrules.new_violations(img, base, [(a, b) for a, b, _ in rs])
    n = sum(1 for a, b, _ in rs for i in img.linear(a, end=b, stop_invalid=False) if i.sw < b)
print(("FAIL %d" % len(bad)) if bad else "PASS", n, "instructions in", len(rs), "ranges")
for r in bad[:20]: print(r)
