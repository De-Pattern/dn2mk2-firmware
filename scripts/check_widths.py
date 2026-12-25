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


def main() -> int:
    dk = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT.parent / "digikit-wt-sharcemu")
    sys.path.insert(0, str(dk))
    sys.path.insert(0, str(dk / "tools"))
    import sharc_disasm as D                                 # noqa: PLC0415
    bad = 0
    if not wrong(BAD, D):
        print("  the control (two short adds the emulator reads as one) was not found: this check sees nothing")
        bad = 1
    for p in sorted((ROOT / "csrc/waverider/sharc").glob("*.json")):
        o = json.loads(p.read_text())
        if "object_parcels_be" not in o or "instruction_offsets" not in o:
            print(f"  {p.name}: no boundaries recorded: not checked, so failed")
            bad += 1
            continue
        w = wrong(o, D)
        bad += len(w)
        base = int(str(o.get("load_sw", "0")), 16)
        print(f"  {p.name}: {len(o['instruction_offsets'])} instructions, {len(w)} read at another width", *[
            f"\n      sw {base + a // 2:#x}: assembler {x} bytes, emulator {n} ({t}) {h}" for a, x, n, t, h in w[:12]])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
