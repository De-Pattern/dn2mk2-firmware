"""Audit (pass 23): pf_apply rewritten (trial AG) against the original, frame by frame on random play: macros turned,
targets added, moved and cleared, PERF MUTE, voices given to other tracks or none, voices with no sound, cells
rewritten by stock or left. The whole mirror must be the same after every frame. FASTPATHS_CSRC: the new sources;
AUDIT_OLD_CSRC: the original's."""
import importlib, os, random
import test_interrupt_fastpaths as T
from pathlib import Path


def build(tmp_path_factory, csrc):
    T.CSRC = Path(csrc)
    f = T.linked
    f = getattr(f, "__wrapped__", None) or getattr(f, "__pytest_wrapped__", None).obj
    return T.Machine(f(tmp_path_factory))


def test_same(tmp_path_factory):
    new, old = build(tmp_path_factory, os.environ["FASTPATHS_CSRC"]), build(tmp_path_factory, os.environ["AUDIT_OLD_CSRC"])
    ms = (new, old)
    frames = moved = 0
    peak = [0, 0]
    for seed in range(12):
        r = random.Random(seed)
        mac = [bytearray(26) for _ in range(8)]
        for M in mac:
            for j in range(5):
                M[11 + 3 * j] = 0xFF
        vt = [r.randrange(16) for _ in range(16)]
        for v in range(16):
            for m in ms:
                m.put(T.OWNER + 4 * v, vt[v]); m.put(T.VSOUND + 4 * v, T.SOUND)
        for k in range(16 * 101):
            x = r.randrange(0x8000)
            for m in ms:
                m.put(T.OUT + 34 + 2 * k, x, "H")
        for fr in range(400):
            pub = 0
            if r.random() < .25:
                M = r.choice(mac); M[10] = r.randrange(128); M[9] = 0; pub = 1
            if r.random() < .08:
                M = r.choice(mac); j = r.randrange(5)
                M[11 + 3 * j:14 + 3 * j] = bytes((r.choice((0xFF, r.randrange(16), r.randrange(3))), r.randrange(60, 66), r.randrange(-64, 64) & 0xFF)); pub = 1
            mute = r.random() < .02
            if r.random() < .15:
                v, t = r.randrange(16), r.choice((r.randrange(16), r.randrange(3), 0xFFFFFFFF, 16))
                for m in ms: m.put(T.OWNER + 4 * v, t)
            if r.random() < .05:
                v, x = r.randrange(16), r.choice((0, T.SOUND))
                for m in ms: m.put(T.VSOUND + 4 * v, x)
            for _ in range(r.randrange(40)):          # stock rewrites some cells
                a, x = T.OUT + 34 + 202 * r.randrange(16) + 2 * r.randrange(60, 66), r.randrange(0x8000)
                for m in ms: m.put(a, x, "H")
            for m in ms:
                if mute: m.put("pf_mute", m.get("pf_mute") ^ 1); 
                if pub: m.write(m.syms["pf"], b"".join(bytes(x) for x in mac))
                if pub or mute: m.call("pf_publish")
            before = bytes(new.cpu.mem_read(T.OUT, 34 + 202 * 16))
            for q, m in enumerate(ms):
                m.call("pf_apply"); peak[q] = max(peak[q], m.instructions)
            a, b = (bytes(m.cpu.mem_read(T.OUT, 34 + 202 * 16)) for m in ms)
            assert a == b, (seed, fr)
            frames += 1; moved += a != before
        for m in ms: assert m.get("pf_frames") == ms[0].get("pf_frames")
    print(f"\n{frames} frames the same ({moved} of them moved a cell); worst frame {peak[1]} instructions before, {peak[0]} now")
