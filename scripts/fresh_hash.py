"""Fresh-eyes: a bit-for-bit fingerprint of every PERC (Machinedrum) and Monomachine machine's output on
the Python model (perc.live.Harness), to prove a recode changes no output word.

    PYTHONPATH=src python3 scripts/fresh_hash.py out.json [NAME,NAME...]     # write
    PYTHONPATH=src python3 scripts/fresh_hash.py --cmp a.json b.json          # compare

Each machine: the Machinedrum's defaults, every effect on, every knob at top, every knob at zero, and four seeded
random knob sets (effects random too), 48 blocks each, struck at blocks 1 and 24 (the second at another note).
The hash is sha256 over the 32 output words of every block as stored (bit patterns), with the steps counted.
"""
import sys, json, hashlib, random, struct
from multiprocessing import Pool


def one(name):
    from dnfw.perc import live as PL
    from dnfw.md import machines as MDM, core as MDK
    from dnfw.mnm import machines as MM, dpro
    rows = {}
    md = name in MDM.NAMES
    sets = ["defaults", "fx", "top", "zero"] + [f"r{k}" for k in range(4)]
    for setting in sets:
        h = PL.Harness()
        h.words[h.L.md.C["fill"]] = MDK.Z_N
        rnd = random.Random(f"{name}/{setting}")
        if md:
            k = MDM.NAMES.index(name)
            if setting == "defaults":
                h.set_controls(k, PL.defaults(name))
            elif setting == "fx":
                h.set_controls(k, PL.defaults(name), [1.0] * len(PL.FX_OFF))
            elif setting == "top":
                h.set_controls(k, [1.0] * 8)
            elif setting == "zero":
                h.set_controls(k, [0.0] * 8)
            else:
                h.set_controls(k, [rnd.random() for _ in range(8)], [rnd.random() for _ in PL.FX_OFF])
        else:
            k = MM.NAMES.index(name)
            h.words.update(dpro.bench_words(h.L.md.mnm))
            knobs = {"defaults": list(MM.DEFAULTS[name]), "fx": list(MM.DEFAULTS[name]), "top": [127] * 8,
                     "zero": [0] * 8}.get(setting) or [rnd.randrange(128) for _ in range(8)]
            h.set_mnm(MM.TYPES[k], knobs)
        n2 = 36.0 + rnd.randrange(49)
        sha = hashlib.sha256()
        peak = 0.0
        for b in range(48):
            out = h.block(note=60.0 if b < 24 else n2, trig=b in (1, 24))
            sha.update(struct.pack("<32f", *out))
            peak = max(peak, max(abs(x) for x in out))
        rows[setting] = [sha.hexdigest()[:24], h.steps, round(peak, 6)]
    return name, rows


def main():
    if sys.argv[1] == "--cmp":
        a, b = (json.load(open(f)) for f in sys.argv[2:4])
        bad = 0
        sa = sb = 0
        for name in a:
            for s, (ha, na, pa) in a[name].items():
                hb, nb, pb = b[name][s]
                sa += na; sb += nb
                if ha != hb:
                    bad += 1
                    print("DIFFERENT", name, s, ha, hb, pa, pb)
            ta, tb = (sum(v[1] for v in x[name].values()) for x in (a, b))
            if ta != tb:
                print(f"{name:10s} steps {ta:9d} -> {tb:9d}  {100 * (tb - ta) / ta:+.1f} %")
        print(f"{sum(len(v) for v in a.values())} cases, {bad} different; steps {sa} -> {sb}")
        sys.exit(1 if bad else 0)
    from dnfw.md import machines as MDM
    from dnfw.mnm import machines as MM
    names = sys.argv[2].split(",") if len(sys.argv) > 2 else list(MDM.NAMES) + list(MM.NAMES)
    with Pool(10) as pool:
        res = dict(pool.map(one, names, chunksize=1))
    json.dump(res, open(sys.argv[1], "w"), indent=0, sort_keys=True)
    print(len(res), "machines", sum(len(v) for v in res.values()), "cases; silent:",
          [f"{n}/{s}" for n, v in res.items() for s, r in v.items() if r[2] == 0.0])


main()
