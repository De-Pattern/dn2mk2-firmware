"""Every absolute jump of our DSP code, and every jump we patch into stock's, reaches code the built image loads
(2027-01-01: a build without stereo sent neither pvmix.asm nor click.asm, and the DSP called click's address)."""
import pathlib
import re

import pytest

from dnfw.image import bootstream
from dnfw.sampler import machines as SM
from dnfw.waverider import dsp

ROOT = pathlib.Path(__file__).resolve().parents[1]
SHARC = ROOT / "csrc" / "waverider" / "sharc"
LOADED = ["perc", "smp", "smear", "block_count", "entry_mark", "page_slip", "ping", "pvmix", "click", "plate", "park",
          "fxrest"] + (["stereo"] if SM.STEREO else [])


@pytest.fixture(scope="module")
def image():
    import os
    d = pathlib.Path(os.environ.get("DT2_SECTIONS", ROOT.parent / "sec111"))
    found = [p for p in sorted(d.glob("section_7_*")) if p.is_file()]
    if not found:
        pytest.skip("stock 1.11's section 7 is not beside the tree")
    return dsp.section7(found[0].read_bytes())


def test_every_absolute_jump_of_ours_lands_on_loaded_code(image):
    seen = 0
    for name in LOADED:
        text = re.sub(r"//.*", "", (SHARC / f"{name}.asm").read_text(encoding="utf-8"))
        for t in sorted(set(re.findall(r"\b(?:CJUMP|JUMP|CALL)\s*\(?\s*(0x[0-9a-fA-F]{6})\b", text))):
            seen += 1
            assert any(dsp.code_at(image, int(t, 16))), f"{name}.asm jumps to {t}: nothing loaded there"
    assert seen > 100


def test_a_missing_object_is_refused(image, monkeypatch):
    """the control: the same image with click.asm's bytes zeroed"""
    out = bytearray(image)
    bootstream.write_span(out, dsp.l2_sw_to_load(dsp.CLICK_SW), bytes(6))
    with pytest.raises(dsp.DspError, match="click_jump"):
        dsp._check_calls_land(bytes(out))
    dsp._check_calls_land(image)
