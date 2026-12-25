"""Pair a compute with a memory move, or a multiply with an add, in one instruction (2026-12-23, the budget).

The SHARC does a compute and one DM access in a cycle; the generator (`dsl`) writes one operation a line. This pass runs
on the emitted text, between labels and branches, and only joins or moves lines when the result is the same by construction:

- the memory accesses keep their order, every one of them (another processor writes some of these words);
- an operation is moved only before operations it neither feeds nor reads from nor overwrites;
- the last compute of a stretch stays the last (a branch after it reads its flags);
- a line this file does not know word for word ends the stretch and stays where it is.

What may share a cycle (SHARC+ PGR, instruction types 1, 3 and 4): any one compute but a shift by a number with `DM(Ii, M6)`, and with `DM(k, Ii)`, k in -32..31 but 0 (stock's code has 851 of these pairs and none at offset 0, and one
of the gate's two disassemblers misreads `compute, DM(0, I5)`: not made); `Fa * Fb` (a in 0..3, b in 4..7) with `Fc + Fd` or `Fc - Fd` (c in 8..11, d in 12..15).
Reads come before writes in a cycle. The runner holds the assembled code to the model bit for bit, as it did before.
"""
from __future__ import annotations

import re

_R = r"[RF](\d+)"
_N = r"-?(?:0x[0-9a-fA-F]+|\d+)"
_MOVES = [(re.compile(rf"^{_R} = DM\(I(\d+), M6\)$"), "load+"), (re.compile(rf"^DM\(I(\d+), M6\) = {_R}$"), "store+"),
          (re.compile(rf"^{_R} = DM\(({_N}), I(\d+)\)$"), "load"), (re.compile(rf"^DM\(({_N}), I(\d+)\) = {_R}$"), "store"),
          (re.compile(rf"^{_R} = DM\(({_N})\)$"), "loadabs"), (re.compile(rf"^DM\(({_N})\) = {_R}$"), "storeabs")]
_COMPUTES = [re.compile(x) for x in (
    rf"^{_R} = {_R} (?:\+|-|\*|AND|OR|XOR) {_R}(?: \(SS[IF]\))?$", rf"^{_R} = {_R} [+-] 1$", rf"^{_R} = (?:PASS|TRUNC|FLOAT) {_R}$",
    rf"^{_R} = (?:FLOAT|FIX) {_R} BY {_R}$", rf"^{_R} = [LA]SHIFT {_R} BY {_R}$", rf"^{_R} = (?:MIN|MAX)\({_R}, {_R}\)$")]
_SHIFT_N = re.compile(rf"^{_R} = [LA]SHIFT {_R} BY {_N}$")
_COMP = re.compile(rf"^COMP\({_R}, {_R}\)$")
_CONST = re.compile(rf"^{_R} = {_N}$")
_DAG = re.compile(rf"^I(\d+) = (?:{_R}|{_N})$")
_MUL = re.compile(r"^F\d+ = F([0-3]) \* F([4-7])$")
_ADD = re.compile(r"^F\d+ = F(8|9|10|11) [+-] F(12|13|14|15)$")


class _Op:
    __slots__ = ("text", "note", "w", "r", "kind")

    def __init__(self, text, note):
        self.text, self.note, self.kind = text, note, None
        for rx, k in _MOVES:
            m = rx.match(text)
            if m:
                g = m.groups()
                if k in ("load+", "store+"):
                    reg, i = (g[0], g[1]) if k == "load+" else (g[1], g[0])
                    near = True
                elif k in ("load", "store"):
                    reg, off, i = (g[0], g[1], g[2]) if k == "load" else (g[2], g[0], g[1])
                    near = -32 <= int(off, 0) <= 31 and int(off, 0) != 0     # (0: see the docstring)
                else:
                    reg, i, near = (g[0] if k == "loadabs" else g[1]), None, False
                self.w = {"r" + reg} if k.startswith("load") else set()
                self.r = set() if k.startswith("load") else {"r" + reg}
                if i is not None:
                    self.r = self.r | {"i" + i}
                    if k.endswith("+"):
                        self.w = self.w | {"i" + i}
                self.kind = ("move+" if k.endswith("+") else "move") if near else "far"
                return
        for rx, k in [(c, "compute") for c in _COMPUTES] + [(_SHIFT_N, "shift"), (_COMP, "compute"), (_CONST, "const")]:
            m = rx.match(text)
            if m:
                g = ["r" + x for x in m.groups()]
                self.w, self.r = (set(), set(g)) if rx is _COMP else ({g[0]}, set(g[1:]))
                self.kind = k
                return
        m = _DAG.match(text)
        if m:
            self.w, self.r, self.kind = {"i" + m[1]}, ({"r" + m[2]} if m[2] else set()), "dag"

    memory = property(lambda self: self.kind in ("move", "move+", "far"))
    flags = property(lambda self: self.kind in ("compute", "shift"))


def _joins(slot: list[_Op], x: _Op) -> bool:
    ops = slot + [x]
    comps, moves = [o for o in ops if o.flags], [o for o in ops if o.kind in ("move", "move+")]
    if len(comps) + len(moves) != len(ops) or len(moves) > 1 or len(comps) > 2 or not comps:
        return False
    if len(comps) == 2 and not (any(_MUL.match(a.text) and _ADD.match(b.text) for a, b in (comps, comps[::-1]))):
        return False
    # (PASS with an offset move is a legal type 4a, encoded right by selas; one of the gate's two independent
    # disassemblers prints only its move, so it is not made: both must read every instruction as its source)
    if any(c.kind == "shift" for c in comps) or any(" = PASS " in c.text for c in comps) and any(m.kind == "move" for m in moves):
        return False                                  # (a shift by a number with a post-modify move is legal too, and misprinted too)
    return not any(a.w & b.w for k, a in enumerate(ops) for b in ops[k + 1:])


def _stretch(ops: list[_Op]) -> list[list[_Op]]:
    n = len(ops)
    last = max((k for k in range(n) if ops[k].flags), default=-1)
    before: list[dict[int, int]] = [{} for _ in ops]      # j -> {i: 1 (a cycle after) or 0 (the same cycle will do)}
    for j in range(n):
        for i in range(j):
            a, b = ops[i], ops[j]
            if a.w & (b.r | b.w) or (a.memory and b.memory) or (j == last and a.flags):
                before[j][i] = 1
            elif a.r & b.w:
                before[j][i] = 0
    # the multiply and add of one cycle set the flags together: the stretch's last compute is never one of two
    out, at, left = [], {}, list(range(n))
    while left:
        slot: list[int] = []
        for j in left:
            if slot and (j == last and any(ops[k].flags for k in slot) or not _joins([ops[k] for k in slot], ops[j])):
                continue
            if all((i in at) or (lat == 0 and i in slot) for i, lat in before[j].items()):
                slot.append(j)
                if len(slot) == 3 or ops[j].kind not in ("move", "move+", "compute", "shift"):
                    break
        for j in slot:
            at[j] = len(out)
            left.remove(j)
        out.append([ops[j] for j in slot])
    return out


def pair(text: str) -> str:
    """TEXT with its operations paired; the same program"""
    out: list[str] = []
    ops: list[_Op] = []

    def flush():
        for slot in _stretch(ops):
            slot = [o for o in slot if o.flags] + [o for o in slot if not o.flags]      # computes are written first
            slot.sort(key=lambda o: 0 if _MUL.match(o.text) else 1 if o.flags else 2)
            line = "      " + ", ".join(o.text for o in slot) + ";"
            note = "; ".join(o.note for o in slot if o.note)
            out.append(line.ljust(40) + f"// {note}" if note else line)
        ops.clear()
    for ln in text.splitlines():
        code, _, note = ln.partition("//")
        code = code.strip()
        if ln.startswith("      ") and code.endswith(";"):
            op = _Op(code[:-1].strip(), note.strip())
            if op.kind is not None:
                ops.append(op)
                continue
        if not code and ln.strip().startswith("//") and ops:
            continue                                  # a comment inside a stretch: dropped, the operations around it may cross
        flush()
        out.append(ln)
    flush()
    return "\n".join(out) + "\n"
