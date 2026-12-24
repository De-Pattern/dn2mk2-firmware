"""Stability audit pass 29: the voice chain's per-voice states as the runner starts from them (the engine-init snapshot,
then `chain_init_repair`), dumped word for word, to compare the default snapshot (repaired) with one built with the blank
7a/7b MODIFY unscaled at every site (DNFW_G12_WIDE=1, rule 1 of trial AH), where stock's init loops step right.

    pypy scripts/audit_chain_init_dump.py OUT.json            # default snapshot (G13), repaired
    DNFW_G12_WIDE=1 pypy scripts/audit_chain_init_dump.py OUT.json
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                                   # noqa: E402
from sharc_waverider_m5 import dsp, fx, m1, m2, m4               # noqa: E402

LO, HI = 0x24F000, 0x256400                                       # the chain's stage states (stereo.STAGES), the per-track tables at 0x254bf4 and 0x255134 (pass 22), and around


def main() -> None:
    out = pathlib.Path(sys.argv[1])
    image = R.ROOT / "00_Resources/00_Firmware/Digitone_II_OS1.11_dist.zip"
    digikit = R.ROOT.parent / "digikit-wt-sharcemu"
    dk = m1.Digikit(digikit)
    fx.bind(str(digikit / "tools"))
    m4.IMAGE = image
    stock = m1.dn2_section7(image)
    img = R.Image(dk, dsp.section7(stock))
    R.OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
        snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
        runner = fx.sr.load_snapshot(str(snap), mach.memory)
        raw = {a: m2.word(runner.state, a) for a in range(LO, HI, 4)}
        rep = R.chain_init_repair(runner.state)
        fixed = {a: m2.word(runner.state, a) for a in range(LO, HI, 4)}
    out.write_text(json.dumps({"snap": str(snap.name), "repair": rep,
                               "raw": {f"{a:#x}": v for a, v in raw.items()},
                               "repaired": {f"{a:#x}": v for a, v in fixed.items()}}))
    print(snap.name, rep, sum(raw[a] != fixed[a] for a in raw), "words changed by the repair")


if __name__ == "__main__":
    main()
