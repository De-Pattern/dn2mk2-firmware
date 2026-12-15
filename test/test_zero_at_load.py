"""v1.00 (audit F18): every DSP word the code assumes is 0 at power-on lies inside a span the image loads, and
its bytes there are 0. The DSP load writes our L1 region end to end (each span zero-padded to the next) and our
L2 spans the same way, so this is what "0 at power-on" means on a unit; a word outside every span would hold
whatever was there before."""
from dnfw.perc import live
from dnfw.perc import program as PP
from dnfw.perc import guard as G
from dnfw.waverider import dsp


def _image() -> dict[int, int]:
    mem = {}
    for _what, at, payload in list(dsp.spans()) + list(dsp.l2_spans()):
        if at & 0xFF000000 == 0x28000000:    # L1 spans are given at their bus address; the code uses DM addresses
            at -= 0x28000000
        for k, b in enumerate(payload):
            mem[at + k] = b
    return mem


def _words() -> dict[str, int]:
    L = live.layout()
    w = {f"DG.{k}": v for k, v in L.md.mnm.DG.items()}                  # the DIGIPRO build's cursor
    w.update({f"C.{k}": L.md.C[k] for k in ("fill", "cw", "cs", "cv", "ufill")})   # the table fill
    for k in range(0x140 // 4):                                         # the frame guard's words
        w[f"GUARD+{4 * k:#x}"] = 0x2DE000 + 4 * k
    for name, lo, hi in (("RESTS", PP.RESTS_OFF, PP.STRIKES_OFF), ("STRIKES", PP.STRIKES_OFF, PP.LASTS_OFF),
                         ("LASTS/AT/RUN", PP.LASTS_OFF, PP.GKEYS_OFF), ("GKEYS", PP.GKEYS_OFF, PP.GPEAKS_OFF),
                         ("GPEAKS", PP.GPEAKS_OFF, PP.GKEY_NOW_OFF), ("GKEY_NOW", PP.GKEY_NOW_OFF, PP.GKEY_NOW_OFF + 4),
                         ("TRIG_EFF/OWED", PP.TRIG_EFF_OFF, PP.OWED_OFF + 4),
                         ("OWED_AGES", PP.OWED_AGES_OFF, PP.OWED_AGES_OFF + 64),
                         ("GRECS", PP.GKEYS_OFF + G.RECS_OFF, PP.GKEYS_OFF + G.RECS_OFF + 64)):   # v1.06b (audit F31)   # v1.03 (audit F24)   # v1.02 (audit F21)
        for a in range(lo, hi, 4):
            w[f"{name}+{a - lo:#x}"] = dsp.MNM_SCRATCH_L2 + a
    for k in range(0x500 // 4):                                         # the fast link's scratch and packet
        w[f"LINK+{4 * k:#x}"] = dsp.SMP_LINK_DM + 4 * k
    return w


def test_zero_at_load():
    mem = _image()
    missing = {n: hex(a) for n, a in _words().items() if any(a + i not in mem for i in range(4))}
    assert not missing, f"not loaded at all (power-on holds old contents): {dict(list(missing.items())[:8])}"
    nonzero = {n: hex(a) for n, a in _words().items() if any(mem[a + i] for i in range(4))}
    assert not nonzero, f"loaded, but not as zeros: {dict(list(nonzero.items())[:8])}"
