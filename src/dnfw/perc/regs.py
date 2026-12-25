"""A loop's count in a register where the program leaves one free (2026-12-23, the budget).

`Prog.loop` keeps its count in a scratch word: every pass loads it, takes one off, stores it and jumps. Our machines run 300 to
1,200 passes a block, so that is a tenth and more of a heavy one. This pass runs on the whole program's text, before `pair`,
and moves a count into a register that is free there: neither read nor written in the loop's body nor in a routine it calls,
and holding nothing that is read later. The load and the store go; the subtract and the jump stay as they were. No new
instruction form.

Free is proved, not assumed: liveness over every line's successors, with an unknown line reading every register, a jump out of
the program reading every register, and a routine returning to every place that calls it. The scratch word itself is followed
as a register would be, so a loop whose count is read anywhere else keeps it. The runner holds the assembled code to the
model bit for bit, as before (the model still counts in memory: nothing reads the difference)."""
from __future__ import annotations

import re

from .pair import _Op

ALL = (1 << 16) - 1
_LABEL = re.compile(r"^(\S+)\.:$")
_JUMP = re.compile(r"^(IF \w+ )?JUMP 0x0;$")
_ABS = re.compile(r"^(IF \w+ )?JUMP 0x[0-9a-f]+;$")
_IF = re.compile(r"^IF \w+ (.*)$")
_CALL = re.compile(r"^I12 = 0x0;$")
_MEM = re.compile(r"DM\((-?0x[0-9a-f]+)\)")
_IMM = re.compile(r"= (0x[0-9a-f]+);$")
# A count's word within REACH bytes of an address the program loads, on either side, stays in memory: something may index it.
# (The words are laid out one after another: at 64 bytes loops nothing indexes are refused. The programs' longer offsets are from
# a voice's or a slot's own words, which no count lies near: the stability audit, F71.)
REACH = 0x20
_SPLIT = re.compile(r"\b(?:DM|MIN|MAX|COMP)\([^)]*\)")


def _parts(code: str) -> list[str]:
    held = _SPLIT.sub(lambda m: m.group(0).replace(", ", "\0"), code)
    return [q.replace("\0", ", ").strip() for q in held.split(", ")]


class _Line:
    __slots__ = ("code", "note", "use", "df", "succ", "regs", "known", "mem_r", "mem_w", "target", "end", "ret")

    def __init__(self, raw: str):
        code, _, note = raw.partition("//")
        self.code, self.note = code.strip(), note.strip()
        self.use = self.df = self.regs = 0
        self.known, self.mem_r, self.mem_w, self.target, self.end, self.ret = True, None, None, None, False, None


def _read(ln: _Line) -> None:
    c = ln.code
    if not c or c.startswith(".") or _LABEL.match(c):
        return
    if _JUMP.match(c):
        ln.target = ln.note.removeprefix("-> ").rstrip(".") if ln.note.startswith("-> ") else ln.note.split(" ")[0].rstrip(".")
        ln.end = not c.startswith("IF")
        return
    if _CALL.match(c):
        ln.ret = ln.note.split("return address - 1: ")[1].split(". - 1")[0]
        return
    if c == "JUMP (M14, I12);":
        ln.end = True
        return
    if _ABS.match(c):
        ln.use, ln.end = ALL, not c.startswith("IF")
        return
    m = _IF.match(c)
    body = m[1] if m else c
    for q in _parts(body.rstrip(";")):
        op = _Op(q, "")
        if op.kind is None:
            ln.known, ln.use, ln.regs, ln.df = False, ALL, ALL, 0
            return
        r = sum(1 << int(x[1:]) for x in op.r if x[0] == "r")
        w = sum(1 << int(x[1:]) for x in op.w if x[0] == "r")
        ln.use |= r | (w if m else 0)                # (a conditional write may leave the old value)
        ln.df |= w
        ln.regs |= r | w
        a = _MEM.search(q)
        if a:
            if q.startswith("DM("):
                ln.mem_w = a[1]
            else:
                ln.mem_r = a[1]


def _flow(ls: list[_Line]):
    """what is live before each line, over the whole program -> (live, succ, at, subs, bit, every)"""
    n, at = len(ls), {}
    for k, ln in enumerate(ls):
        m = _LABEL.match(ln.code)
        if m:
            at[m[1]] = k
    # routines: name -> its lines (to its return); each return goes to every place that calls it
    subs, back = {}, {}
    for k, ln in enumerate(ls):
        if ln.ret is not None:
            j = k + 1
            while ls[j].target is None:
                j += 1
            back.setdefault(ls[j].target, []).append(at[ln.ret])
    for name in back:
        k = at[name]
        while ls[k].code != "JUMP (M14, I12);":
            k += 1
        subs[name] = (at[name], k)
    words = sorted({w for ln in ls for w in (ln.mem_r, ln.mem_w) if w})
    bit = {w: 1 << (16 + k) for k, w in enumerate(words)}
    every = ALL | sum(bit.values())
    succ, use, df = [], [], []
    for k, ln in enumerate(ls):
        u = every if not ln.known or ln.use == ALL and _ABS.match(ln.code) else ln.use | (bit[ln.mem_r] if ln.mem_r else 0)
        d = 0 if _IF.match(ln.code) else ln.df | (bit[ln.mem_w] if ln.mem_w else 0)
        s = []
        if ln.target is not None:
            if ln.target in at:
                s.append(at[ln.target])
            else:
                u = every
        if ln.code == "JUMP (M14, I12);":
            owner = [nm for nm, (a, b) in subs.items() if b == k]
            s += [r for nm in owner for r in back[nm]]
            if not owner:
                u = every
        if not ln.end:
            if k + 1 < n:
                s.append(k + 1)
            else:
                u = every
        succ.append(s)
        use.append(u)
        df.append(d)
    live = [0] * n                                       # live before each line
    changed = True
    while changed:
        changed = False
        for k in range(n - 1, -1, -1):
            out = 0
            for s in succ[k]:
                out |= live[s]
            v = use[k] | out & ~df[k]
            if v != live[k]:
                live[k], changed = v, True
    return live, succ, at, subs, bit, every


_ZERO = re.compile(r"^R(\d+) = 0x0;$")
_SETS = re.compile(r"^R(\d+) = -?0x[0-9a-f]+;$")
_BY = re.compile(r"^(F\d+ = FLOAT R\d+) BY R(\d+);$")


def floats(text: str, stats: dict | None = None) -> str:
    """v1.18 (the budget): an integer made a float with a scale of 2^0 (`Fd = FLOAT Rs BY Rz`, Rz 0) is `Fd = FLOAT Rs`, and a
    register set to a constant that nothing reads is not set. The scale is known only in a straight line from where the
    register was set to 0; what is read is proved by the liveness above. The same values, so the same program. A line whose note
    says "placeholder" stays: stock's own instruction is put in its place when the image is built (dsp.pvmix_object)."""
    raw = text.splitlines()
    ls = [_Line(x) for x in raw]
    zero: set[int] = set()
    made = 0
    for k, ln in enumerate(ls):
        _read(ln)
        if _LABEL.match(ln.code) or not ln.known or ln.ret is not None:
            zero.clear()
            continue
        m = _BY.match(ln.code)
        if m and int(m[2]) in zero:
            raw[k] = f"      {m[1]};" + (f"   // {ln.note}" if ln.note else "")
            made += 1
        for r in list(zero):
            if ln.df >> r & 1 or (_IF.match(ln.code) and ln.regs >> r & 1):
                zero.discard(r)
        m = _ZERO.match(ln.code)
        if m:
            zero.add(int(m[1]))
    gone = 0
    while True:                                          # (a constant dropped can leave none other unread: one turn is enough, two prove it)
        ls = [_Line(x) for x in raw]
        for ln in ls:
            _read(ln)
        live, succ, *_ = _flow(ls)
        dead = set()
        for k, ln in enumerate(ls):
            m = _SETS.match(ln.code)
            if m and "placeholder" not in ln.note and succ[k] and not any(live[q] >> int(m[1]) & 1 for q in succ[k]):
                dead.add(k)
        if not dead:
            break
        gone += len(dead)
        raw = [x for k, x in enumerate(raw) if k not in dead]
    if stats is not None:
        stats.update(floats=made, constants=gone)
    return "\n".join(raw) + "\n"


def counts(text: str, stats: dict | None = None) -> str:
    """TEXT with the counts it can move in registers; the same program"""
    raw = text.splitlines()
    ls = [_Line(x) for x in raw]
    for ln in ls:
        _read(ln)
    n = len(ls)
    live, succ, at, subs, bit, every = _flow(ls)
    # the loops: label L; ...; R0 = DM(c); R0 = R0 - 1; DM(c) = R0; IF NE JUMP L; before L: DM(c) = R0 (after R0 = N, or R0 known)
    real = [k for k in range(n) if ls[k].code and not ls[k].code.startswith(".")]
    where = {k: q for q, k in enumerate(real)}
    found = []
    refused = {"entered": 0, "indexed": 0}
    imms = sorted({int(m[1], 16) for ln in ls for m in [_IMM.search(ln.code)] if m and not ln.code.startswith("DM(")})
    jumps = [(k, at[ln.target]) for k, ln in enumerate(ls) if ln.target in at]
    jumps += [(k, at[ln.ret]) for k, ln in enumerate(ls) if ln.ret in at]
    for q in range(3, len(real)):
        k = real[q]
        ln = ls[k]
        if ln.code != "IF NE JUMP 0x0;" or ln.target not in at or at[ln.target] >= k:
            continue
        top = at[ln.target]
        a, b, c = (real[q - 3 + x] for x in range(3))
        w = ls[a].mem_r
        if not (w and ls[a].code == f"R0 = DM({w});" and ls[b].code == "R0 = R0 - 1;" and ls[c].code == f"DM({w}) = R0;"):
            continue
        p = where[top]
        if p < 1 or ls[real[p - 1]].code != f"DM({w}) = R0;":
            continue
        found.append((k - top, top, k, a, b, c, real[p - 1], w))
    drop: set[int] = set()
    new: dict[int, str] = {}
    extra = [0] * n                                      # registers this pass has given lines
    done = 0
    for size, top, end, a, b, c, init, w in sorted(found):
        used, ok, stack, seen = 0, True, [(top, end)], set()
        while stack:
            lo, hi = stack.pop()
            for k in range(lo, hi + 1):
                ln = ls[k]
                if k not in (a, b, c):
                    used |= ln.regs | extra[k]
                    ok &= ln.known and ln.mem_r != w and ln.mem_w != w
                t = ln.target
                if t is not None and t in subs and not lo <= at[t] <= hi:
                    if t not in seen:
                        seen.add(t)
                        stack.append(subs[t])
                elif t is not None and not (t in at and lo <= at[t] <= hi):
                    ok = False                           # a way out of the loop but its end
                if ln.end and t is None and ln.code != "JUMP (M14, I12);":
                    ok = False
        after = live[end + 1] if end + 1 < n else every
        # nothing after reads the word or the count's 0 in R0, nor the body the count left in R0 for it; nothing jumps into
        # the loop but its own end
        if not ok or after & (bit[w] | 1) or live[top] & 1:
            continue
        if sum(1 for ln in ls if ln.target == _LABEL.match(ls[top].code)[1]) != 1:
            continue
        # audit F71: nothing outside the loop, and no routine it calls, may jump past its top (the count's register would not be set)
        inside = [(top, end), *(subs[s] for s in seen)]
        if any(top < t <= end and not any(lo <= k <= hi for lo, hi in inside) for k, t in jumps):
            refused["entered"] += 1
            continue
        # and no address is loaded within REACH of the count's word: its other readers must all be in sight
        if any(abs(int(w, 16) - v) <= REACH for v in imms):
            refused["indexed"] += 1
            continue
        free = [r for r in range(15, -1, -1) if not (used | live[top] | after | extra[top]) >> r & 1]
        if not free:
            continue
        r = free[0]
        const = init - 1
        while not ls[const].code:
            const -= 1
        m = re.match(r"^R0 = (-?0x[0-9a-f]+);$", ls[const].code)
        if m and not extra[init]:
            new[const] = f"      R{r} = {m[1]};"
            drop.add(init)
        else:                                            # (R0 not set by a constant just before: no program of ours has one; the
            continue                                     # PASS that would copy it sets the flags, audit F71)
        new[b] = f"      R{r} = R{r} - 1;"
        drop |= {a, c}
        for k in range(min(const, init), end + 1):
            extra[k] |= 1 << r
        for lo, hi in (subs[s] for s in seen):
            for k in range(lo, hi + 1):
                extra[k] |= 1 << r                       # (a routine called in the loop keeps off it too)
        done += 1
    if stats is not None:
        stats.update(loops=len(found), moved=done, refused=refused)
    return "\n".join(new.get(k, raw[k]) for k in range(n) if k not in drop) + "\n"
