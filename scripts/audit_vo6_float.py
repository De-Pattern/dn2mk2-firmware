"""Stability audit, pass 19: VO-6 (v1.12's float ramps, consonant biquad and crossfade) against v1.11's exact arithmetic: random knob
sets, a note on block 1, the knobs moved to a second set on block 5 (the ramps), 10 blocks. Track 0's peak and
finiteness per run."""
import os, sys, pathlib, json, random, math
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "src"))
import sharc_waverider_m5 as G
OUT = os.environ.get("VF_OUT", "out/audit_vo6_float.json")
N = int(os.environ.get("VF_N", "16"))
def fuzz(init, sound, machines):
    from dnfw.mnm import machines as MMx
    k = MMx.NAMES.index("VO-6")
    g = random.Random(19)
    sets = [([127] * 8, [0] * 8), ([0] * 8, [127] * 8), ([127, 0] * 4, [0, 127] * 4)]
    sets += [([g.randrange(128) for _ in range(8)], [g.randrange(128) for _ in range(8)]) for _ in range(N)]
    res = []
    for i, (a, b) in enumerate(sets):
        def fb(blk, a=a, b=b):
            f = G.base_frame(sound, machines, t0=MMx.TYPES[k], trigger=blk == 1)
            for slot, w in G.mnm_words(k, a if blk < 5 else b).items():
                f.param(0, slot, w)
            return f.to_bytes()
        rr = G.run_blocks(init, fb, 10)
        xs = [x for blk in rr.get("buffers", []) for x in blk[0]]
        fin = all(math.isfinite(x) for x in xs)
        pk = max((abs(x) for x in xs if math.isfinite(x)), default=0.0)
        res.append({"i": i, "a": a, "b": b, "ok": rr["ok"], "finite": fin, "peak": pk,
                    "block_peaks": [max((abs(x) for x in blk[0] if math.isfinite(x)), default=0.0) for blk in rr.get("buffers", [])]})
        print(i, rr["ok"], fin, round(pk, 4), flush=True)
    pathlib.Path(OUT).write_text(json.dumps(res))
    return {"ok": True, "checks": {}, "numbers": {}}
G.step_smpcost = fuzz
G.main(sys.argv[1:])
