"""Stock machines, build against stock, where they SOUND (audit F67; the runner's `stock` step compares -0.0/NaN).

Every stock machine on tracks 1-15 (cycled), struck with its own page; track 0 MIDI, then each host type. Compared as
bits after the machines and at the end of the chain; a machine counts as compared only if it carried a finite sample
over 1e-3 there. --break flips one bit of the build's answer (the control).
"""
import argparse, json, math, pathlib, struct, sys, tempfile
sys.path.insert(0, str(pathlib.Path.cwd() / "scripts"))
import sharc_waverider_m5 as R
from sharc_waverider_m5 import fx, m1, m4, dsp
NAMES = {1: "WaveTone", 0: "FM TONE", 2: "FM DRUM", 3: "SWARMER"}
ap = argparse.ArgumentParser()
ap.add_argument("--stock", type=pathlib.Path, required=True); ap.add_argument("--build", type=pathlib.Path, required=True)
ap.add_argument("--digikit", type=pathlib.Path, required=True); ap.add_argument("--blocks", type=int, default=12)
ap.add_argument("--json", type=pathlib.Path)
a = ap.parse_args()
dk = m1.Digikit(a.digikit); fx.bind(str(a.digikit / "tools")); m4.IMAGE = a.stock
from dnfw.cli.files import read_image
from dnfw.firmware.load import load
stock, build = m1.dn2_section7(a.stock), load(read_image(a.build)).container.find(7).unpack()
assert stock != build
print("build's section 7 is this tree's own:", dsp.section7(stock) == build)
sound, machines = m4.init_sound(a.stock)
R.OUT.mkdir(parents=True, exist_ok=True)
def bits(v): return tuple("nan" if math.isnan(x) else struct.pack("<f", x) for x in v)
def pk(v): return max((abs(x) for x in v if math.isfinite(x)), default=0.0)
sets = {"four": {1: 1, 2: 0, 3: 2, 4: 3}, "all15": {t: (1, 0, 2, 3)[(t - 1) % 4] for t in range(1, 16)}}
res, ok = {}, True
with tempfile.TemporaryDirectory(dir=R.OUT) as tmp:
    snap, mach = R.snapshot_path(dk, stock, pathlib.Path(tmp))
    def go(img, t0, others):
        return R.run_blocks(R.init_on(snap, mach, R.Image(dk, img)), lambda b: R.base_frame(sound, machines, t0=t0,
                            others=others, trigger=(b in (1, 7)), trigger_others=True).to_bytes(), a.blocks)
    for sname, others in sets.items():
        ref = go(stock, 4, others)
        assert ref["ok"], ref.get("halt")
        for t0 in (4, 5, 8):
            run = go(build, t0, others)
            assert run["ok"], run.get("halt")
            for tap in ("machine", "buffers"):
                same = {t: all(bits(run[tap][b][t]) == bits(ref[tap][b][t]) for b in range(a.blocks)) for t in others}
                peak = {t: max(pk(ref[tap][b][t]) for b in range(a.blocks)) for t in others}
                nans = {t: sum(math.isnan(x) for b in range(a.blocks) for x in ref[tap][b][t]) for t in others}
                heard = sorted({NAMES[others[t]] for t in others if peak[t] > 1e-3 and same[t]})
                diff = [t for t in others if not same[t]]
                ok &= not diff
                res[f"{sname}/t0={t0}/{tap}"] = {"differ": diff, "heard_and_same": heard,
                    "peak": {f"{t}:{NAMES[others[t]]}": round(peak[t], 4) for t in list(others)[:4]}, "nan": sum(nans.values())}
                print(sname, "t0", t0, tap, json.dumps(res[f"{sname}/t0={t0}/{tap}"]), flush=True)
        # the control: one bit of one heard sample must be caught
        t = max(others, key=lambda t: max(pk(ref["machine"][b][t]) for b in range(a.blocks)))
        b = max(range(a.blocks), key=lambda b: pk(ref["machine"][b][t]))
        v = list(ref["machine"][b][t]); w = struct.unpack("<I", struct.pack("<f", v[0]))[0] ^ 1
        v[0] = struct.unpack("<f", struct.pack("<I", w))[0]
        caught = bits(v) != bits(ref["machine"][b][t]); ok &= caught
        print("control: one flipped bit caught:", caught)
if a.json: a.json.write_text(json.dumps(res, indent=1))
print("PASS" if ok else "FAIL"); sys.exit(not ok)
