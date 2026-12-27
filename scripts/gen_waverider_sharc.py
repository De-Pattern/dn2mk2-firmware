"""Package Waverider's SHARC objects for `dnfw.waverider.dsp` (Milestone 5).

    python scripts/gen_waverider_sharc.py [--assemble]

`dnfw.waverider.dsp` applies committed objects, never an assembler, so the mod runs
anywhere. This writes `src/dnfw/waverider/sharc_code.json` from:

- every object under `csrc/waverider/sharc/` the build ships (PERC, the filters, the
  machines, the stubs) -- each (re)written from its `.asm` with selas when `--assemble`;
- the entry `JUMP 0x180200;`, one selas-assembled instruction (`--assemble`), or
  the previous `sharc_code.json`'s copy.

Each object carries its source's sha256 (LF-normalised), and without `--assemble` a
source that no longer matches its committed object is refused, as the Milestone 3/4
gates do. selache (GPL-3.0) is a tool here; nothing of it is copied.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from dnfw.waverider import dsp  # noqa: E402

SHARC = ROOT / "csrc" / "waverider" / "sharc"
TOOLCHAIN = "selache selas -proc ADSP-21569 (js216/selache 2b26d3b, GPL-3.0, WSL)"
ENTRY_LINE = f"JUMP {dsp.COUNT_SW:#x};"           # the block counter, which goes on to PERC
IDLE_LINE = f"JUMP {dsp.IDLE_SW:#x};"
EMARK_LINE = f"JUMP {dsp.EMARK_SW:#x};"
SLIP_LINE = f"IF NOT SZ JUMP {dsp.SLIP_SW:#x};"   # v1.06 (audit F28): the audio task's skip, via the page flip
LOOKUP_LINE = f"I5 = {dsp.LOOKUP16_DM:#x};"
PLATE_LINE = f"JUMP {dsp.PLATE_SW:#x};"           # v0.91: the stock reverb core's call, via the plate
CLICK_LINE = f"CJUMP {dsp.CLICK_SW:#x} (DB);"     # v1.17: the metronome's click player, into our buffer
PVMIX_LINE = f"JUMP {dsp.PVMIX_SW:#x};"           # v0.25: the driver's call of 0x1c9d3f, via the preview        # the machine lookup's base (v0.13)


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def committed(name: str) -> dict:
    src, obj = SHARC / f"{name}.asm", SHARC / f"{name}.json"
    spec = json.loads(obj.read_text(encoding="utf-8"))
    if spec["source_sha256"] != sha(src):
        raise SystemExit(f"{obj.name} is stale for {src.name}: rerun with --assemble")
    return spec


def assemble(name: str, load_sw: int, work: pathlib.Path) -> dict:
    import sharc_waverider_m3 as m3  # noqa: PLC0415  (needs WSL only when assembling)
    src = SHARC / f"{name}.asm"
    be, offsets = m3._selas(src, work)
    spec = {"source": src.relative_to(ROOT).as_posix(), "source_sha256": sha(src),
            "toolchain": TOOLCHAIN, "section": "seg_pmco", "load_sw": hex(load_sw),
            "object_parcels_be": be.hex(), "instruction_offsets": offsets}
    (SHARC / f"{name}.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8",
                                        newline="\n")
    return spec


def one_jump(line: str, at_sw: int, work: pathlib.Path) -> dict:
    import sharc_waverider_m3 as m3  # noqa: PLC0415
    be, _ = m3._selas_line(line, work)
    return {"source": line, "toolchain": TOOLCHAIN, "at_sw": hex(at_sw), "object_parcels_be": be.hex()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--assemble", action="store_true")
    a = ap.parse_args(argv)
    old = json.loads(dsp.CODE.read_text(encoding="utf-8")) if dsp.CODE.exists() else {}
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp)
        if a.assemble:
            perc = assemble("perc", dsp.PERC_SW, work)
            smp = assemble("smp", dsp.SMP_SW, work)
            idle = assemble("idle_load", dsp.IDLE_SW, work)
            count = assemble("block_count", dsp.COUNT_SW, work)
            emark = assemble("entry_mark", dsp.EMARK_SW, work)
            slip = assemble("page_slip", dsp.SLIP_SW, work)
            sjump = one_jump(SLIP_LINE, dsp.SLIP_SITE_SW, work)
            ping = assemble("ping", dsp.PING_SW, work)
            pvmix = assemble("pvmix", dsp.PVMIX_SW, work)
            from dnfw.sampler import stereo as ST  # noqa: PLC0415
            stereo = assemble("stereo", ST.CODE_SW, work)
            import sharc_resolve_jumps as RJ  # noqa: PLC0415
            from dnfw.sampler import stereo as ST  # noqa: PLC0415
            lab = RJ.labels((SHARC / "stereo.asm").read_text(encoding="utf-8"))
            sjumps = [one_jump(f"CJUMP {ST.CODE_SW + stereo['instruction_offsets'][lab[f'wr_st_t{k}']] // 2:#x} (DB);",
                               site, work) for site, k in ST.SITES]
            sjumps += [one_jump(f"JUMP {ST.CODE_SW + stereo['instruction_offsets'][lab[name]] // 2:#x};", site, work)
                       for name, site in (("wr_st_smid", ST.MID_SITE), ("wr_st_spre", ST.SUM_PRE_SITE),
                                          ("wr_st_spost", ST.SUM_POST_SITE), ("wr_st_span", ST.PAN_SITE))]
            sjumps.append(one_jump(f"CJUMP {ST.CODE_SW + stereo['instruction_offsets'][lab['wr_st_comb']] // 2:#x} (DB);",
                                   ST.COMB_SITE, work))          # v0.84-t7: the comb filters' wrapper
            pjump = one_jump(PVMIX_LINE, dsp.PVMIX_SITE_SW, work)
            clk = assemble("click", dsp.CLICK_SW, work)
            cjump = one_jump(CLICK_LINE, dsp.CLICK_SITE_SW, work)
            plate = assemble("plate", dsp.PLATE_SW, work)
            park = assemble("park", dsp.PARK_SW, work)
            smear = assemble("smear", dsp.SMEAR_SW, work)
            from dnfw.waverider import fxrest as FX  # noqa: PLC0415
            fxr = assemble("fxrest", dsp.FXR_SW, work)
            lab = RJ.labels((SHARC / "fxrest.asm").read_text(encoding="utf-8"))
            fjumps = [one_jump(f"CJUMP {dsp.FXR_SW + fxr['instruction_offsets'][lab[f'wr_fx_{e.name}']] // 2:#x} (DB);",
                               e.site, work) for e in FX.EFFECTS]
            pljump = one_jump(PLATE_LINE, dsp.PLATE_SITE_SW, work)
            ejump = one_jump(EMARK_LINE, dsp.CALL_SITE_SW, work)
            lptr = one_jump(LOOKUP_LINE, dsp.LOOKUP_SITE_SW, work)
            jump = one_jump(ENTRY_LINE, dsp.ENTRY_SW, work)
            ijump = one_jump(IDLE_LINE, dsp.IDLE_SITE_SW, work)
        else:
            perc = committed("perc")
            smp = committed("smp")
            idle = committed("idle_load")
            count = committed("block_count")
            emark = committed("entry_mark")
            slip = committed("page_slip")
            sjump = old["slip_jump"]
            ping = committed("ping")
            pvmix = committed("pvmix")
            stereo = committed("stereo")
            sjumps = old["stereo_jumps"]
            pjump = old["pvmix_jump"]
            clk, cjump = committed("click"), old["click_jump"]
            plate = committed("plate")
            park = committed("park")
            smear = committed("smear")
            fxr, fjumps = committed("fxrest"), old["fxrest_jumps"]
            pljump = old["plate_jump"]
            ejump = old["emark_jump"]
            lptr = old["lookup_ptr"]
            if "entry_jump" not in old or "idle_jump" not in old:
                raise SystemExit("no entry or idle JUMP committed yet: run with --assemble")
            jump, ijump = old["entry_jump"], old["idle_jump"]
    spec = {"note": "generated by scripts/gen_waverider_sharc.py; do not edit",
            "perc": {k: v for k, v in perc.items() if k != "instruction_offsets"},
            "smp": {k: v for k, v in smp.items() if k != "instruction_offsets"},
            "entry_jump": jump,
            "smear": {k: v for k, v in smear.items() if k != "instruction_offsets"},
            "idle_load": {k: v for k, v in idle.items() if k != "instruction_offsets"},
            "idle_jump": ijump,
            "block_count": {k: v for k, v in count.items() if k != "instruction_offsets"},
            "entry_mark": {k: v for k, v in emark.items() if k != "instruction_offsets"},
            "emark_jump": ejump,
            "page_slip": {k: v for k, v in slip.items() if k != "instruction_offsets"},
            "slip_jump": sjump,
            "lookup_ptr": lptr,
            "ping": {k: v for k, v in ping.items() if k != "instruction_offsets"},
            "pvmix": {k: v for k, v in pvmix.items() if k != "instruction_offsets"},
            "pvmix_jump": pjump,
            "click": {k: v for k, v in clk.items() if k != "instruction_offsets"},
            "click_jump": cjump,
            "plate": {k: v for k, v in plate.items() if k != "instruction_offsets"},
            "plate_jump": pljump,
            "stereo": {k: v for k, v in stereo.items() if k != "instruction_offsets"},
            "stereo_jumps": sjumps,
            "park": {k: v for k, v in park.items() if k != "instruction_offsets"},
            "fxrest": {k: v for k, v in fxr.items() if k != "instruction_offsets"},
            "fxrest_jumps": fjumps}
    dsp.CODE.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {dsp.CODE.relative_to(ROOT)}: perc {len(perc['object_parcels_be']) // 2} B, ping {len(ping['object_parcels_be']) // 2} B, entry {len(jump['object_parcels_be']) // 2} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
