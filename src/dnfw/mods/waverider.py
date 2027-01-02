"""Our machines and filters (the mod is still called `waverider`, its first machine).

**Since v0.11 machine type 5 is PERC** (docs/perc.md): the owner's 24 drum machines
(TRX, EFM, GND, from his Ravel firmware), one a track, chosen with TYPE; Waverider, the
wavetable machine that held type 5 until v0.10, is gone. Also: RESONATOR (type 6,
docs/rings.md), CZ (type 7, docs/cz.md), and the filters PING, SHFT and GRAN (types 6-8,
docs/ping.md, docs/shft.md, docs/gran.md), all since removed (PING last, in v0.45).

## How it applies

Two sections, both from committed data:

- **MAIN OS (3):** `waverider_code.json`, written by `scripts/gen_waverider_code.py`
  from `dnfw.waverider.coldfire` (the MACHINE SEL list, the names, the permission rows,
  the WaveTone clone, our SYN pages). Every edit's stock bytes are checked first; the
  pages, the machines' tables run from RAM as platform `CODE` chunks.
- **The DSP boot stream (7):** `dnfw.waverider.dsp.section7`, from the committed SHARC
  objects. It refuses a section 7 that is not stock.

## A sound or project saved with one of our machines

Saved as its machine type by the stock SAVE. This build keeps 5-7 on LOAD; stock
firmware (and any build without this mod) loads them as **FM Tone**, the stock LOAD
bound's own fallback (`0x400dd286`), with their parameters as they were. A sound saved
with Waverider (type 5) on v0.10 or earlier loads as PERC here, its WaveTone values
read as PERC's controls.
"""

from __future__ import annotations

import json
import struct
import pathlib

from . import RAM, Extent, ModError, Result, platform
from ..waverider import dsp

ID = "waverider"
NAME = "PERC, the sample machines and the Monomachine machines"
SUMMARY = ("PERC (the Machinedrum's machines), the Digitakt II sample machines and the Monomachine's "
           "machines in MACHINE SEL. Modified DSP code.")
DEVICE = 0x15                      # Digitone II
MAIN_OS, DSP_STREAM = 3, 7
BASE = 0x40000400
SPEC = json.loads((pathlib.Path(__file__).with_name("waverider_code.json")).read_text())


def _boot():
    """v0.37: the start-up animation (dnfw.bootanim, by s!Rwa²; v0.39: his own frames) through the boot-screen
    mod's stamp (scripts/gen_bootscreen_code.py, its ANIZ path): the intro hook's site and
    stock bytes, the stamp's CODE chunk, the ANIZ data chunk"""
    from . import bootscreen as B
    from .. import bootanim
    spec = B.SPEC
    return spec, bootanim.chunk()


def _label():
    """v0.39: the mod's version over the animation's last frame (dnfw.bootanim.label_chunk)"""
    from .. import bootanim
    return bootanim.LABEL_CHUNK, bootanim.label_chunk()


def extents(firmware=None, area_length: int = 0) -> list[Extent]:
    out = [Extent(MAIN_OS, e["va"] - BASE, len(e["new"]) // 2, e["what"]) for e in SPEC["edits"]]
    from . import bootscreen as B
    out.append(Extent(MAIN_OS, B.SPEC["intro_va"] - BASE, 8, "v0.37: the intro hook (the start-up animation)"))
    from . import midiarp as MA                 # v0.67: the arp on MIDI tracks
    out += [Extent(MAIN_OS, x.start, x.length, "v0.67 midiarp: " + x.what) for x in MA.extents()]
    from . import inkey as IK                   # v0.70: arpscale, degreetranspose (w-winter's, upstream)
    out += IK.extents()
    out += platform.extents(area_length)
    size = None
    if firmware is not None:
        section = firmware.container.find(DSP_STREAM)
        content = section.unpack() if section is not None else None
        size = len(content) if content is not None else None
    # The boot stream is rebuilt as a whole (blocks inserted before its final
    # block), so the whole of it is declared: nothing else may write it too.
    out.append(Extent(DSP_STREAM, 0, size or 836_956,
                      "the DSP boot stream, rebuilt: our code and state in L1 block 1, "
                      "PERC's code in L2, tables in DDR, the entry jump, the machine lookup"))
    return out


def _chunks() -> list[tuple[int, bytes, str]]:
    out = [(SPEC["chunk"]["load"], bytes.fromhex(SPEC["chunk"]["code"]),
            "our machines' SYN pages: code, descriptors, labels")]
    if "c_chunk" in SPEC:
        out.append((SPEC["c_chunk"]["load"], bytes.fromhex(SPEC["c_chunk"]["code"]),
                    "our machines' page renderer (csrc/waverider/page.c)"))
    if "machines_chunk" in SPEC:
        out.append((SPEC["machines_chunk"]["load"], bytes.fromhex(SPEC["machines_chunk"]["code"]),
                    "the machine shims, names, attributes and MACHINE SEL list (PERC, RESONATOR, CZ)"))
    md = _md_ui()
    if md is not None:
        out.append(md)
    out.append(_tables())
    return out


def _tables() -> tuple[int, bytes, str]:
    """v0.26: the tables the ColdFire sends the DSP at power-on (csrc/sampler/link.c,
    K_TABLES): the Machinedrum's (and the Monomachine's) from the owner's own firmware
    files, read now (never committed): TABLE_MAGIC, the length, then the bytes."""
    import struct
    from ..md import core as md_core
    from ..sampler import machines as SM
    from ..waverider import dsp
    data = dsp.link_tables(md_core.tables_bytes())
    if len(data) > SM.TABLE_ROOM - 512:
        raise ModError(f"the tables ({len(data):,} B) do not fit the DSP's table area")
    return (SM.TABLE_LOAD, struct.pack("<II", SM.TABLE_MAGIC, len(data)) + data,
            "the Machinedrum's and Monomachine's tables, sent to the DSP at power-on (v0.26)")


def _md_ui() -> tuple[int, bytes, str] | None:
    """v0.20: the Machinedrum's screen graphics for PERC's page (csrc/waverider/md_page.c),
    read from the owner's MD OS 1.63 now (dnfw.md.ui; never committed). Without it the page
    is drawn as before."""
    from ..md import rom as md_rom, ui as md_ui
    from ..waverider import pages
    if not md_rom.available():
        return None
    blob = md_ui.blob()
    assert len(blob) <= pages.MDUI_SPAN, f"the MD graphics ({len(blob)} B) outgrew their {pages.MDUI_SPAN:#x}"
    return (pages.MDUI_LOAD, blob,
            "the Machinedrum's knob, pointers, clip and fonts (read from your MD OS, v0.20)")


# The two facts about our CODE chunks that the ship gate's ColdFire step and `ramcheck` both read
# (moved here from scripts/ship_gate.py by the audit's trial AK, F66, so the two cannot drift):
# the chunks that are data, never called, and the ranges of the others that execute.
DATA_ONLY: dict[int, str] = {       # (Waverider's wave-display bytes were one, until v0.11)
    # the Monomachine build: the tables csrc/sampler/link.c sends the DSP at power-on (read
    # as bytes from TABLE_LOAD, never called; _tables)
    0x47000000: "the DSP's tables, sent at power-on by the sample link (data, never called)",
}


# ramcheck reads every word of a changed run of MAIN OS. An eight-byte patch `jmp ADDRESS; nop` (4ef9 aaaaaaaa 4e71) has a word
# at + 4 made of the address's low half and the nop: two halves of two instructions, never an address (v1.20: 0x4684 and 0x4e71
# read as 0x46844e71, by where that build's code happened to end). Those places alone, taken from the patches' own bytes; the
# jump's target, at + 2, is checked as ever
NOT_RAM = tuple(e["va"] + 4 for e in SPEC["edits"]
                if len(e["new"]) == 16 and e["new"].startswith("4ef9") and e["new"].endswith("4e71"))


def code_ranges() -> dict[int, list[tuple[int, int]]]:
    """CODE chunks whose code and data the build itself has recorded: {load: [(start,
    end)]}, the ranges that execute. Waverider's page chunk is assembly (is_wr up to its
    label table) and then C (C_LOAD up to __text_end); between and after them are its
    descriptors, strings, rodata and data, which a scan would misread as instructions
    (W2: a descriptor's two pointers read as `and.l %d0,%a4@(70,%d4:w:8)`). Any other
    CODE chunk is checked whole."""
    lay = SPEC["layout"]
    out = {lay["is_wr"]: [(lay["is_wr"], lay["labels"])],
           lay["c_load"]: [(lay["c_load"], lay["c_text_end"])]}      # v0.13: a chunk of its own
    if "mchunk_code_end" in lay:  # the machines chunk: the shims, then strings and tables
        out[lay["slot_shim"]] = [(lay["slot_shim"], lay["name_long_5"])]
    return out


def ram() -> list[Extent]:
    from ..sampler import machines as SM
    from . import bootscreen as B
    from . import inkey as IK
    return ([Extent(RAM, load, len(code), what) for load, code, what in _chunks()]
            # their own CODE chunks, applied with ours: undeclared until the audit's F66 (pass 26), so the
            # platform's pairwise comparison could not see another mod placed on them
            + [Extent(RAM, load, len(code), "arpscale's and degreetranspose's code and state (inkey, v0.70)")
               for load, code in IK.chunks()]
            + B.ram()
            + [Extent(RAM, SM.MIRROR, SM.MIRROR_BYTES,
                      "the sample link's mirror of the pool (csrc/sampler/link.c, v0.14)"),
               Extent(RAM, SM.BANK_RAM, SM.BANK_RAM_BYTES,
                      "PROJECT RAM banks B..D: their pages, their slots' RAM, the bank lists (v0.65)")])


def _main_os(original: bytes) -> bytes:
    if len(original) < SPEC["stock_length"]:
        raise ModError(f"MAIN OS is {len(original):,} B, shorter than "
                       f"{SPEC['stock_length']:,}: not Digitone II 1.11")
    for g in SPEC["guards"]:
        want = bytes.fromhex(g["bytes"])
        at = g["va"] - BASE
        if original[at:at + len(want)] != want:
            raise ModError(f"0x{g['va']:08x} ({g['what']}) is not stock; this mod is "
                           "for unmodified Digitone II 1.11")
    content = bytearray(original)
    for e in SPEC["edits"]:
        old, new = bytes.fromhex(e["stock"]), bytes.fromhex(e["new"])
        at = e["va"] - BASE
        if bytes(content[at:at + len(old)]) != old:
            raise ModError(f"0x{e['va']:08x} ({e['what']}) is not stock; this mod is for "
                           "unmodified Digitone II 1.11, or another mod already wrote there")
        content[at:at + len(new)] = new
    return bytes(content)


def apply(firmware) -> Result:
    cf = firmware.container.find(MAIN_OS)
    ds = firmware.container.find(DSP_STREAM)
    if cf is None or ds is None:
        raise ModError("image has no MAIN OS or no DSP boot stream")
    main_os, stream = cf.unpack(), ds.unpack()
    if main_os is None or stream is None:
        raise ModError("MAIN OS or the DSP boot stream did not depack")
    main_os, others = platform.split(main_os)
    try:
        section7 = dsp.section7(stream)
    except dsp.DspError as exc:
        raise ModError(f"the DSP boot stream: {exc}") from exc
    codes = [(platform.area.CODE, platform.area.CodeChunk(load, code).pack())
             for load, code, _ in _chunks()]
    # v0.37: the start-up animation: the intro routine's first 8 bytes jump to the stamp
    bspec, aniz = _boot()
    base_os = bytearray(_main_os(main_os))
    at, stock = bspec["intro_va"] - BASE, bytes.fromhex(bspec["intro_stock"])
    if bytes(base_os[at:at + 8]) != stock:
        raise ModError(f"0x{bspec['intro_va']:08x} (the intro routine) is not stock; this mod is "
                       "for unmodified Digitone II 1.11")
    base_os[at:at + 8] = b"\x4e\xf9" + struct.pack(">I", bspec["stamp"]) + b"\x4e\x71"
    # v0.67 (owner, 2026-11-20: "just arp on midi tracks"): the midiarp mod (upstream's, Angel Linares's
    # dn2_firmware_explore; tested on his unit 2026-09-17 as arp-midi-play4), its sites checked stock in this image first
    from . import midiarp as MA
    MA.check(bytes(base_os))
    MA.write(base_os, main_os)
    # v0.70 (owner, 2026-11-21: "arp scale lock and in key transpose"): w-winter's arpscale and
    # degreetranspose from upstream (AGPL-3.0; src/dnfw/mods/inkey.py), their sites checked stock here first
    from . import inkey as IK
    IK.check(bytes(base_os))
    IK.write(base_os)
    codes += [(platform.area.CODE, platform.area.CodeChunk(va, blob).pack()) for va, blob in IK.chunks()]
    codes += [(platform.area.CODE, platform.area.CodeChunk(bspec["load"], bytes.fromhex(bspec["code"])).pack()),
              (bspec["aniz_chunk"].encode(), aniz), _label()]
    content = platform.join(bytes(base_os), others + codes)
    area_length = len(content) - platform.STOCK_LENGTH
    return Result(payloads={MAIN_OS: content, DSP_STREAM: section7},
                  extents=extents(firmware, area_length),
                  notes=[f"MACHINE SEL offers {SPEC['names'][0].upper()} after SWARMER "
                         f"(type {SPEC['new_type']}; WaveTone's pages)",
                         f"{len(SPEC['edits'])} edits in section 3, nothing appended; "
                         f"section 7 {len(stream):,} -> {len(section7):,} B"])
