"""(2026-12-24, from the sibling firmware) Does the emulator read every instruction of our DSP objects at the width the assembler gave it? SHARC+'s 16-bit adds (type 2c, 0xC0..)
share their first bits with the 32-bit compute (2b); the emulator settles it by looking ahead, and may read two short adds as one long compute.
The chip runs what the assembler wrote; the gate would run something else, or halt. Every object, every boundary. Usage: check_widths.py [digikit]"""
import json
import pathlib
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]


# the control: a piece of a park.json which halted the emulator (two short adds before a shift): it must be found
BAD = {"object_parcels_be": "023e00001066c056c016023e00000811c0510f860280c068707f0a3f98080500990802800f860080c068707f0a3f98080300c35a060000bf1004",
       "instruction_offsets": [0, 6, 8, 10, 16, 18, 22, 24, 28, 32, 36, 40, 42, 46, 50, 52]}


def wrong(obj: dict, disasm) -> list:
    b, offs = bytes.fromhex(obj["object_parcels_be"]), obj["instruction_offsets"]
    ends, out = offs[1:] + [len(b)], []
    mem = b"".join(b[i:i + 2][::-1] for i in range(0, len(b), 2))
    for at, end in zip(offs, ends):
        got = disasm.decode_confident(mem, at)
        n = getattr(got, "length_bytes", None)
        if n != end - at:
            out.append((at, end - at, n, getattr(got, "type_name", None), b[at:at + 6].hex()))
    return out


# 2026-12-28 (from the sibling firmware, whose test build stopped a unit's DSP): a shift by a negative number keeps the count's
# sign in four bits (14..11 of the second parcel) that selas leaves 0 and stock always sets. fix_shift_imm repairs the plain
# form (6b, 02 3e); beside a memory move (6a, first four bits 1000) nothing does, and the emulator ignores the bits. The controls:
# the instruction that stopped the unit, and stock's own right one (sw 0x1cb78e)
SHORT_BAD, SHORT_GOOD = "83be8180f898", "8b7e7c00f8c4"


def short_count(obj: dict) -> list:
    b, offs = bytes.fromhex(obj["object_parcels_be"]), obj["instruction_offsets"]
    out = []
    for at, end in zip(offs, offs[1:] + [len(b)]):
        i = b[at:end]
        if len(i) != 6 or not (i[0] >> 4 == 8 or i[:2] == b"\x02\x3e"):
            continue
        if i[4] & 0x80 and (i[2] >> 3) & 15 != 15:
            out.append((at, i.hex()))
    return out


def main() -> int:
    dk = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT.parent / "digikit-wt-sharcemu")
    sys.path.insert(0, str(dk))
    sys.path.insert(0, str(dk / "tools"))
    import sharc_disasm as D                                 # noqa: PLC0415
    bad = 0
    if not wrong(BAD, D):
        print("  the control (two short adds the emulator reads as one) was not found: this check sees nothing")
        bad = 1
    if not short_count({"object_parcels_be": SHORT_BAD, "instruction_offsets": [0]}) or \
            short_count({"object_parcels_be": SHORT_GOOD, "instruction_offsets": [0]}):
        print("  the control (a short negative shift count) was not told from stock's: this check sees nothing")
        bad += 1
    image = (ROOT / "src/dnfw/waverider/sharc_code.json").read_text().lower()
    for p in sorted((ROOT / "csrc/waverider/sharc").glob("*.json")):
        o = json.loads(p.read_text())
        if "object_parcels_be" not in o or "instruction_offsets" not in o:
            print(f"  {p.name}: no boundaries recorded: not checked, so failed")
            bad += 1
            continue
        w = wrong(o, D)
        shipped = o["object_parcels_be"].lower() in image       # (reader.json, m3's prototype, is in no build)
        short = short_count(o) if shipped else []
        bad += len(w) + len(short)
        for at, h in short[:12]:
            print(f"  {p.name} +{at}: {h}: a negative shift count without its upper bits (stops the DSP on a unit)")
        base = int(str(o.get("load_sw", "0")), 16)
        print(f"  {p.name}: {len(o['instruction_offsets'])} instructions, {len(w)} read at another width", *[
            f"\n      sw {base + a // 2:#x}: assembler {x} bytes, emulator {n} ({t}) {h}" for a, x, n, t, h in w[:12]])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
