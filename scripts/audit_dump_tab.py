"""pass 22 probe: the 0x255134 per-track table in the cached engine-init snapshot, words +0x1c and +0x24 at 56- and 224-byte strides."""
import pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx, m1, m4, m2
img = pathlib.Path(sys.argv[1]); dkp = pathlib.Path(sys.argv[2])
dk = m1.Digikit(dkp); fx.bind(str(dkp / "tools")); m4.IMAGE = img
stock = m1.dn2_section7(img)
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
    st = R.init_on(snap, mach, R.Image(dk, stock)).state
    for stride in (56, 224):
        row = []
        for t in range(16):
            b = 0x255134 + stride * t
            row.append(f"{m2.word(st, b + 0x1c) or 0:08x}/{m2.word(st, b + 0x24) or 0:08x}")
        print(f"stride {stride}: " + " ".join(row))
    print("first 56 bytes of record 0:", " ".join(f"{m2.word(st, 0x255134 + 4 * k) or 0:08x}" for k in range(14)))
    print("record 1 at 56 :", " ".join(f"{m2.word(st, 0x25516c + 4 * k) or 0:08x}" for k in range(14)))
