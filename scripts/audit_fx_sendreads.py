"""Stability audit, pass 28 (F68): who reads and writes the send words in a block, and when, against our entry.

Every DM read and write in 0x257980..0x257b00 (the three send tables, the sends between effects, the external inputs' sends)
over a few blocks, with its pc and whether it came before our entry (dsp.PERC_SW) or after. A track's delay send (slot 86)
is set from block 1. If the words the mix multiplies by are these and are written once, before our entry, then what the
guard reads at entry is what the effects' inputs are made of in that block; a ramped copy would show as more writes after.

    pypy scripts/audit_fx_sendreads.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import audit_guard_scenes as S                                   # noqa: E402
from audit_reserve import EC, FR, R, dsp, fx, m1, m2, m4         # noqa: E402

LO, HI = 0x257980, 0x257B00
T = 3


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--image", type=pathlib.Path, required=True)
    p.add_argument("--digikit", type=pathlib.Path, required=True)
    p.add_argument("--blocks", type=int, default=4)
    p.add_argument("--json", type=pathlib.Path)
    a = p.parse_args()
    dk = m1.Digikit(a.digikit)
    fx.bind(str(a.digikit / "tools"))
    import sharc_core.memory as mem                               # noqa: PLC0415
    m4.IMAGE = a.image
    stock = m1.dn2_section7(a.image)
    sound, machines = m4.init_sound(a.image)
    words = [S.words(EC.perc(n), None) for n in ("TRX-BD", "TRX-SD", "TRX-CH", "TRX-CY")]
    phase = {"b": -1, "after": False}
    log: dict = {}

    def note(kind, state, address):
        av = getattr(address, "value", address)
        if isinstance(av, int) and LO <= av < HI and phase["b"] >= 0:
            k = (phase["b"], "after" if phase["after"] else "before", kind, f"{getattr(state, 'pc_sw', 0):#x}")
            e = log.setdefault(k, set())
            e.add(av)
    orr, orw = mem._dm_read, mem._dm_write

    def rd(state, address, width, *x, **k):
        note("r", state, address)
        return orr(state, address, width, *x, **k)

    def wr(state, address, width, value, *x, **k):
        note("w", state, address)
        return orw(state, address, width, value, *x, **k)
    for m in list(sys.modules.values()):
        for name, old, new in (("_dm_read", orr, rd), ("_dm_write", orw, wr)):
            if getattr(m, name, None) is old:
                try:
                    setattr(m, name, new)
                except (AttributeError, TypeError):
                    pass

    def fb(b):
        f = R.base_frame(sound, machines, t0=words[0][0], overrides=words[0][1], trigger=False)
        for t in range(1, 16):
            typ, w = words[t] if t < 4 else (1, {})
            f.header(FR.MACHINE, t, typ)
            f.sound(t, machines.get(typ, {}) if typ in machines else {})
            for slot, x in w.items():
                f.param(t, slot, x)
            f.param(t, 86, 0x6000 if (t == T and b >= 1) else 0)
        return f.to_bytes()
    R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        img = R.Image(dk, dsp.section7(stock))
        state = R.init_on(snap, mach, img, warm=True)
        i7 = m2.word_reg(state, "I7")

        def at_entry(r):
            phase["after"] = True
        for b in range(a.blocks):
            phase["b"], phase["after"] = b, False
            r = m4.unpack_call(state, fb(b), i7=i7)
            res = fx.run(r, 8_000_000, R.fixups({dsp.PERC_SW: at_entry}))
            assert res[0] == "halt" and res[1].pc_sw == m4.UNPACK_RETURN, res[:2]
            state = r
    out = {}
    for (b, when, kind, pc), addrs in sorted(log.items()):
        out.setdefault(str(b), []).append({"when": when, "kind": kind, "pc": pc, "n": len(addrs),
                                           "lo": hex(min(addrs)), "hi": hex(max(addrs))})
    for b, v in out.items():
        for e in v:
            print(b, json.dumps(e))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
