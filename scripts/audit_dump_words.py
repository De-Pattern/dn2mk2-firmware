"""pass 22 probe: words of the cached engine-init snapshot: audit_dump_words.py IMAGE DIGIKIT ADDR COUNT"""
import pathlib, struct, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx, m1, m4, m2
img = pathlib.Path(sys.argv[1]); dkp = pathlib.Path(sys.argv[2]); a0 = int(sys.argv[3], 16); n = int(sys.argv[4])
dk = m1.Digikit(dkp); fx.bind(str(dkp / "tools")); m4.IMAGE = img
stock = m1.dn2_section7(img)
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
    st = R.init_on(snap, mach, R.Image(dk, stock)).state
    for k in range(n):
        w = m2.word(st, a0 + 4 * k) or 0
        print(f"{a0 + 4 * k:#x} {w:08x} {struct.unpack('<f', struct.pack('<I', w))[0]:.6g}")
