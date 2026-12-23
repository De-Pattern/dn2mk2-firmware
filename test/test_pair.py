"""dnfw.perc.pair: random straight-line programs give the same registers, memory and last flags after pairing"""
import random
import re

from dnfw.perc import pair as P


def _run(text, seed):
    g = random.Random(seed)
    r = [round(g.uniform(-4, 4), 3) for _ in range(16)]
    i = [100 + 40 * k for k in range(8)]
    mem = {a: round(g.uniform(-4, 4), 3) for a in range(0, 600)}
    order, flag = [], None
    for ln in text.splitlines():
        ln = ln.split("//")[0].strip().rstrip(";")
        if not ln or ln.endswith(":"):
            continue
        parts = [x.strip() for x in re.split(r", (?=[RF]\d+ =|DM\()(?![^()]*\))", ln)]
        w = []
        for t in parts:
            if m := re.match(r"[RF](\d+) = DM\(I(\d+), M6\)", t):
                w += [("r", int(m[1]), mem[i[int(m[2])]]), ("i", int(m[2]), i[int(m[2])] + 1)]; order.append(("l", i[int(m[2])]))
            elif m := re.match(r"DM\(I(\d+), M6\) = [RF](\d+)", t):
                w += [("m", i[int(m[1])], r[int(m[2])]), ("i", int(m[1]), i[int(m[1])] + 1)]; order.append(("s", i[int(m[1])]))
            elif m := re.match(r"[RF](\d+) = DM\((-?\d+), I(\d+)\)", t):
                a = i[int(m[3])] + int(m[2]); w.append(("r", int(m[1]), mem.get(a, 0))); order.append(("l", a))
            elif m := re.match(r"DM\((-?\d+), I(\d+)\) = [RF](\d+)", t):
                a = i[int(m[2])] + int(m[1]); w.append(("m", a, r[int(m[3])])); order.append(("s", a))
            elif m := re.match(r"F(\d+) = F(\d+) ([*+-]) F(\d+)", t):
                x, y = r[int(m[2])], r[int(m[4])]
                v = {"*": x * y, "+": x + y, "-": x - y}[m[3]]
                v = max(-1e6, min(1e6, v)); w.append(("r", int(m[1]), v)); f = v
                flag = f
            elif m := re.match(r"F(\d+) = MAX\(F(\d+), F(\d+)\)", t):
                v = max(r[int(m[2])], r[int(m[3])]); w.append(("r", int(m[1]), v)); flag = v
            elif m := re.match(r"R(\d+) = (-?\d+)$", t):
                w.append(("r", int(m[1]), int(m[2])))
            elif m := re.match(r"COMP\(F(\d+), F(\d+)\)", t):
                flag = r[int(m[1])] - r[int(m[2])]
            else:
                raise AssertionError(t)
        assert len({(a, b) for a, b, _ in w}) == len(w), ln
        for kind, k, v in w:
            {"r": r, "i": i, "m": mem}[kind][k] = v
    return r, i, mem, order, flag


def _program(g, n):
    out = []
    for _ in range(n):
        d, a, b, k = g.randrange(16), g.randrange(16), g.randrange(16), g.randrange(8)
        out.append(g.choice([f"F{d} = F{a} {g.choice('*+-')} F{b};"] * 4 + [
            f"F{d} = F{g.randrange(4)} * F{4 + g.randrange(4)};", f"F{d} = F{8 + g.randrange(4)} + F{12 + g.randrange(4)};",
            f"F{d} = MAX(F{a}, F{b});", f"R{d} = DM(I{k}, M6);", f"DM(I{k}, M6) = F{a};", f"R{d} = DM({g.randrange(-40, 40)}, I{k});",
            f"DM({g.randrange(-40, 40)}, I{k}) = R{a};", f"R{d} = {g.randrange(9)};", f"COMP(F{a}, F{b});"]))
    return "\n".join("      " + x for x in out) + "\n"


def test_random_programs_keep_every_register_word_access_and_flag():
    g, was, now = random.Random(1), 0, 0
    for k in range(3000):
        t = _program(g, g.randrange(1, 28))
        u = P.pair(t)
        assert _run(t, k) == _run(u, k), (t, u)
        was += t.count("\n")
        now += u.count("\n")
    assert now < 0.9 * was


def test_nothing_crosses_a_label_a_branch_or_an_unknown_line():
    for wall in ("top.:", "      IF NE JUMP 0x1;", "      IF LT R1 = R2 + 1;", "      R3 = EMUCLK;"):
        t = f"      F1 = F2 * F3;\n{wall}\n      R4 = DM(I1, M6);\n"
        assert P.pair(t) == t


def test_a_shift_by_a_number_never_joins_an_offset_move():
    for first in ("R1 = LSHIFT R2 BY 3;", "R1 = PASS R2;"):          # (PASS: the second disassembler drops it)
        t = f"      {first}\n      R4 = DM(2, I1);\n"
        assert P.pair(t) == t


def test_a_shift_by_a_number_joins_no_move():
    t = "      R1 = LSHIFT R2 BY 3;\n      R4 = DM(I1, M6);\n"
    assert P.pair(t) == t


def test_offset_0_never_joins():
    t = "      R1 = R3 + R2;\n      R4 = DM(0, I5);\n"
    assert P.pair(t) == t
    assert P.pair(t.replace("DM(0,", "DM(1,")).count(";") == 1
