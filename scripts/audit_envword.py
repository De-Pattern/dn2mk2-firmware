"""pass 18: find the stock voice's amp envelope level among its track record's words (FM TONE note, release at block 5)."""
from __future__ import annotations
import pathlib, struct, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import dsp, fx, m1, m2, m4
REC, STRIDE = 0x2554b8, 0x234
def main():
    img_p, dkp = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    typ = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    dk = m1.Digikit(dkp); fx.bind(str(dkp / "tools")); m4.IMAGE = img_p
    stock = m1.dn2_section7(img_p); sound, machines = m4.init_sound(img_p)
    img = R.Image(dk, dsp.section7(stock)); R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        state = R.init_on(snap, mach, img, warm=True)
        i7 = m2.word_reg(state, "I7")
        rows = []
        for b in range(16):
            f = R.base_frame(sound, machines, t0=typ, trigger=False)
            f.sound(0, machines.get(typ, {})); f.param(0, 85, 2 << 8)
            if b == 1: f.trigger(0, masks=(34, 38))
            if b == 5: f.trigger(0, masks=(36,))
            r = m4.unpack_call(state, f.to_bytes(), i7=i7)
            res = fx.run(r, 8_000_000, m4.fixups())
            assert res[0] == "halt", res
            buf = m2.word(r.state, 0x254a60) or 0
            pk = max(abs(struct.unpack("<f", struct.pack("<I", m2.word(r.state, buf + 4 * k) or 0))[0]) for k in range(32))
            words = [m2.word(r.state, REC + 4 * k) or 0 for k in range(STRIDE // 4)]
            rows.append((pk, words, buf, m2.word(r.state, REC + 0x1b4)))
            state = r
        print("buf", hex(rows[0][2]), "type", [x[3] for x in rows])
        print("peak", " ".join(f"{x[0]:.1e}" for x in rows))
        for k in range(STRIDE // 4):
            col = [x[1][k] for x in rows]
            if len(set(col)) > 2:
                fl = [struct.unpack("<f", struct.pack("<I", w))[0] for w in col]
                print(f"+{4*k:#05x}", " ".join(f"{v:.2e}" for v in fl))
main()
