"""Audit, pass 13 (host only): do two trees' stereo sample voices make the same sound, bit for bit?

    python scripts/audit_stereo_same.py --tree A --dump a.json [--seeds 60]
    python scripts/audit_stereo_same.py --tree B --dump b.json ; python scripts/audit_stereo_same.py --compare a.json b.json

Random notes on two tracks (so that slots are taken, shared and freed): every machine, pitches, play modes, starts, ends
and loops, sample locks between mono, stereo, an empty slot and an entry that does not lie in the pool, the cap reached by other voices. Kept for
each block: the voice's block, every slot's R block, the voice's own words, its decimator, R's decimators, the slots. Not
kept: scratch (snapshots, counters), which a trial may use as it likes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import struct
import sys


def dump(a) -> None:
    sys.path.insert(0, str(pathlib.Path(a.tree) / "src"))
    from dnfw.perc import machines as PM
    from dnfw.perc.dsl import Prog, bits
    from dnfw.sampler import live as SL
    from dnfw.sampler import machines as SM
    from dnfw.sampler import program as P
    from dnfw.sampler import stereo as ST
    out, stats = [], {"blocks": 0, "in stereo": 0, "past the cap": 0, "notes": 0}
    names = ["ONESHOT", "ONESHOT", "REPITCH", "STRETCH", "WERP", "GRID", "SLICE"]
    for seed in range(a.seeds):
        rng = random.Random(seed)
        smps, fmts = [], []
        for k in range(6):
            n, stereo = rng.choice((200, 900, 3000)), k % 2
            mk = lambda: rng.randint(-32768, 32767) / 32768                                   # noqa: E731
            smps.append([(mk(), mk()) for _ in range(n)] if stereo else [mk() for _ in range(n)])
            fmts.append(SM.FMT_I16S if stereo else SM.FMT_I16)
        h = SL.Harness(0, samples=smps, rates=[rng.choice((1.0, 0.5, 0.91875, 1.3)) for _ in smps], fmts=fmts)
        h.stereo = True
        ent = h.L.pool + 8 + 16 * 5                       # SAMP 6: a stereo entry whose frames do not lie in the pool
        if seed % 3 == 0:
            h.mem.put(ent + 4, 0x7FFFFFFF)
        for t in (0, 9):
            h.t = t
            h.defaults()
        at = (PM.FRAME + P.TEMPO_OFFSET) & ~3
        h.mem.put(at, (h.mem.get(at) & 0xFFFF0000) | rng.choice((90, 120, 174)) * 120)
        taken = rng.choice((0, 0, 2, 3, 4))               # slots other voices hold
        for s in range(taken):
            h.mem.put(ST.laddr(s, 0), 0x250020 + 0x14 * (12 + s))
            h.mem.put(ST.VOICE + 4 * s, 12 + s)
        h.mem.put(ST.ANY, taken)
        for s in range(ST.SLOTS):                         # a slot used before: its old words
            for k in range(12):
                h.mem.put(ST.RDEC + 48 * s + 4 * k, bits(rng.uniform(-1, 1)))
            for k in range(0, ST.STATE_BYTES, 4):
                h.mem.put(ST.RST + s * ST.SLOT_STRIDE + k, rng.getrandbits(32))
                h.mem.put(ST.LPOST + s * ST.SLOT_STRIDE + k, rng.getrandbits(32))
        mt = {t: rng.choice(names) for t in (0, 9)}
        note = {t: 60.0 for t in (0, 9)}
        for b in range(40):
            for t in (0, 9):
                h.t = t
                hit = b == 0 or rng.random() < 0.18
                if hit:
                    stats["notes"] += 1
                    note[t] = rng.choice((36.0, 48.0, 55.0, 60.0, 60.0, 67.3, 72.0, 84.0))
                    h.set(SM.SAMP_REC, rng.choice((0, 1, 2, 2, 3, 4, 4, 5, 6)))
                    h.set(SM.PLAY_REC, rng.choice((0, 40, 80, 127, 127)))
                    h.set(SM.STRT_REC, rng.choice((0, 0, 0, 30, 90)))
                    h.set(SM.LEN_REC, rng.choice((127, 127, 60, 8)))
                    h.set(SM.LOOP_REC, rng.choice((0, 0, 50)))
                    if rng.random() < 0.2:
                        mt[t] = rng.choice(names)
                if hasattr(ST, "EXPECT"):                  # trial X: perc_limit has said whether the note struck is stereo
                    h.mem.put(ST.EXPECT + 4 * t, 0)
                    if hit:
                        q = Prog("run", mem=h.mem, fast=True)
                        q.iconst(9, t)
                        q.st(h.L.C["t"], 9)
                        P.note_is_stereo(q, h.L)
                        h.mem.put(ST.EXPECT + 4 * t, ST.EX_FIRST | 1 if q.r[0] else 0)
                y = h.block(SM.TYPE_OF[mt[t]], note[t], hit)
                assert len(y) == 32
                # a free slot's words are nobody's: the next voice that takes it clears or overwrites them
                used = [s for s in range(ST.SLOTS) if h.mem.get(ST.laddr(s, 0))]
                w = {"block": [h.mem.get(SL.BUF + 4 * k) for k in range(32)],
                     "R blocks": [h.mem.get(ST.RBLK + 128 * s + 4 * k) for s in used for k in range(32)],
                     "state": [h.mem.get(h.L.state + P.STATE_STRIDE * t + 4 * k) for k in range(32)],
                     "decimator": [h.mem.get(h.L.dec + P.DEC_STRIDE * t + 4 * k) for k in range(12)],
                     "relatch": [h.mem.get(P.RELATCH + 16 * t + 4 * k) for k in range(4)],
                     "R decimators": [h.mem.get(ST.RDEC + 48 * s + 4 * k) for s in used for k in range(12)],
                     "slots": used + [h.mem.get(ST.VOICE + 4 * s) for s in used] + [h.mem.get(ST.ANY)],
                     "chain states": [h.mem.get(x + s * ST.SLOT_STRIDE + k) for x in (ST.RST, ST.LPOST) for s in used for k in range(0, ST.STATE_BYTES, 4)]}
                out.append({k: hashlib.sha256(struct.pack(f"<{len(x)}I", *x)).hexdigest()[:10] for k, x in w.items()})
                stats["blocks"] += 1
                mine = any(h.mem.get(ST.laddr(s, 0)) and h.mem.get(ST.VOICE + 4 * s) == t for s in range(ST.SLOTS))
                stats["in stereo"] += mine
                on, fmt = (h.mem.get(h.L.state + P.STATE_STRIDE * t + 4 * P.V[x]) for x in ("on", "fmt"))
                stats["past the cap"] += bool(on and fmt == SM.FMT_I16S and not mine)
    pathlib.Path(a.dump).write_text(json.dumps({"rows": out, "stats": stats, "steps": h.steps}))
    print(pathlib.Path(a.tree).name, stats)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree")
    ap.add_argument("--dump")
    ap.add_argument("--seeds", type=int, default=60)
    ap.add_argument("--compare", nargs=2)
    a = ap.parse_args()
    if a.compare:
        x, y = (json.loads(pathlib.Path(f).read_text()) for f in a.compare)
        d = [k for k, (p, q) in enumerate(zip(x["rows"], y["rows"], strict=True)) if p != q]
        for part in x["rows"][0]:
            print(f"  {part}: {sum(p[part] != q[part] for p, q in zip(x['rows'], y['rows']))} differ")
        print(f"{len(x['rows'])} voice blocks, {len(d)} differ" + (f", the first: seed {d[0] // 80}, block {d[0] % 80 // 2}, track {(1, 10)[d[0] % 2]}" if d else ""), x["stats"])
        raise SystemExit(bool(d))
    dump(a)


if __name__ == "__main__":
    main()
