"""Stability audit, pass 19: smpcost's baseline. The sample machines' per-voice cost (step_cost's measure: PERC's entry to PING,
8 blocks after a note on block 1) against three baselines: '(nothing)' (the gate's: track 0 a resting PERC voice),
'(midi)' (track 0 MIDI: nothing of ours on it) and each machine's own resting run (its frame, no note). And where
the L2 accesses of each run land, by word, in the Monomachine scratch and the voice slots."""
import os, sys, pathlib, json, collections
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "src"))
import sharc_waverider_m5 as G
OUT = os.environ.get("SB_OUT", "out/audit_smpcost_base.json")

def my_cost(init, sound, machines):
    import sharc_core.memory as mem
    conc = mem._concrete_address
    st = {"on": False, "L1": 0, "L2": 0, "DDR": 0, "words": collections.Counter()}
    def note(a):
        a = conc(a)
        if a is None:
            return
        if a >= 0x80000000:
            st["DDR"] += 1
        elif 0x20000000 <= a < 0x20200000:
            st["L2"] += 1
            st["words"][a & ~3] += 1
        else:
            st["L1"] += 1
    orig_r, orig_w = G.fx._dm_read, G.fx._dm_write
    def rd(s, a, w, *x, **k):
        if st["on"]:
            note(a)
        return orig_r(s, a, w, *x, **k)
    def wr(s, a, w, v):
        if st["on"]:
            note(a)
        return orig_w(s, a, w, v)
    for m in list(sys.modules.values()):
        for name, new, old in (("_dm_read", rd, orig_r), ("_dm_write", wr, orig_w)):
            if getattr(m, name, None) is old:
                try: setattr(m, name, new)
                except Exception: pass
    rows = {}
    def measure(name, fb, n=8):
        ins = {}
        def at_perc(r):
            ins["a"] = r.steps_n; st["on"] = True
        def at_ping(r):
            ins["sum"] = ins.get("sum", 0) + r.steps_n - ins.get("a", r.steps_n); st["on"] = False
        for k in ("L1", "L2", "DDR"):
            st[k] = 0
        st["words"] = collections.Counter()
        rr = G.run_blocks(init, fb, n, extra_hooks={G.dsp.PERC_SW: at_perc, G.dsp.PING_SW: at_ping})
        rows[name] = {"ok": rr["ok"], "instructions": ins.get("sum", 0) // n, **{k: st[k] // n for k in ("L1", "L2", "DDR")},
                      "l2_words": {hex(a): c / n for a, c in st["words"].items()}}
        print(name, {k: v for k, v in rows[name].items() if k != "l2_words"}, flush=True)
    SM = G.SM
    names = [x for x in os.environ.get("SB_MACHINES", "ONESHOT,WERP,STRETCH,REPITCH,GRID,SLICE").split(",") if x]
    measure("(nothing)", lambda b: G.base_frame(sound, machines, trigger=False).to_bytes())
    measure("(midi)", lambda b: G.base_frame(sound, machines, t0=4, trigger=False).to_bytes())
    for name in names:
        ty = SM.TYPE_OF[name]
        measure(name, lambda b, ty=ty: G.base_frame(sound, machines, t0=ty, trigger=b == 1, overrides=G.smp_words({SM.SAMP_REC: 4})).to_bytes())
        measure(name + " resting", lambda b, ty=ty: G.base_frame(sound, machines, t0=ty, trigger=False, overrides=G.smp_words({SM.SAMP_REC: 4})).to_bytes())
    if os.environ.get("SB_KIT"):
        measure("kit: 8 PERC tracks resting", lambda b: G.base_frame(sound, machines, trigger=False, others={t: 5 for t in range(1, 8)}).to_bytes())
    pathlib.Path(OUT).write_text(json.dumps(rows, indent=0))
    return {"ok": True, "checks": {}, "numbers": {}}
G.step_smpcost = my_cost
G.main(sys.argv[1:])
