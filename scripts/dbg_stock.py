"""Stability audit (pass 15, F49): a note on FM TONE and on WAVETONE on voice 1 of whatever runner this tree has; the peak a block
after the machine and out of the amp. Run from a worktree beside the bench: pypy scripts/dbg_stock.py"""
import sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import FR, dsp, fx, m1, m2, m4
import audit_park as AP
dk = m1.Digikit(pathlib.Path("../digikit-wt-sharcemu")); fx.bind("../digikit-wt-sharcemu/tools")
img_p = pathlib.Path("../Digitone_II_OS1.11.syx"); m4.IMAGE = img_p
stock = m1.dn2_section7(img_p); sound, machines = m4.init_sound(img_p); img = R.Image(dk, dsp.section7(stock))
pk = lambda v: f"{max(abs(x) for x in v):.4f}"
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp)); init = R.init_on(snap, mach, img, warm=True)
    for typ in (0, 1):
        for own in (True,):
            def fb(b):
                f = R.base_frame(sound, machines, t0=typ, trigger=b == 1)
                if own:
                    f.sound(0, machines.get(typ, {}))
                return f.to_bytes()
            m = m4.run_blocks(init, 8, fb)
            print("type", typ, "own page" if own else "wavetone page", "machine", [pk(m["machine"][32*k:32*k+32]) for k in range(8)], "amp", [pk(m["amp_out"][32*k:32*k+32]) for k in range(8)], flush=True)
