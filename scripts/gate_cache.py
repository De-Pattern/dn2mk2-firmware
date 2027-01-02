"""ship_gate's exact reuse of a step's pass (v0.25; the owner's go-ahead, 2026-10-25).

A gate step's pass is reused only when nothing it read has changed: while it runs, every
Python process of the step notes the files it opens, the directories it lists, the
native libraries it loads and the programs it starts (scripts/gate_trace/sitecustomize.py).
When the step passes, the files it read (not those it wrote) are hashed (sha256) and kept
with its commands. A later gate reuses the pass only if its commands are the same and
every one of those files is byte-identical now -- the build's sections it checked, the
scripts, the models, the emulator and its snapshot, the Python that ran it. Anything else,
including a file that has gone, means the step runs again.

Paths in the gate's own work directory (the build's sections it writes) are kept as
@WORK/..., so a later gate's own copies are what get compared."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import time

SKIP = ("/proc/", "/sys/", "/dev/", "/run/", "/tmp/pytest-")
REPO = pathlib.Path(__file__).resolve().parents[1]
KEEP = 6                                    # records kept a step


def _sha(path: str) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def _listing(path: str) -> str | None:
    try:
        return hashlib.sha256("\n".join(sorted(os.listdir(path))).encode()).hexdigest()
    except OSError:
        return None


def _norm(path: str, work: pathlib.Path) -> str:
    w = str(work)
    return "@WORK" + path[len(w):] if path == w or path.startswith(w + os.sep) else path


def _real(path: str, work: pathlib.Path) -> str:
    return str(work) + path[5:] if path.startswith("@WORK") else path


def norm_cmd(cmd, work: pathlib.Path) -> list[str]:
    """A command with this run's work directory written @WORK, wherever it appears in an
    argument (v0.28: the sample link's --steps name its symbols file inside the work
    directory, so its key changed every run and the step was never reused; the file itself
    is traced, @WORK/link16_syms.json, and compared like any input)."""
    w = str(work)
    return [_norm(str(c), work).replace(w + os.sep, "@WORK" + os.sep) for c in cmd]


def inputs(trace_dir: pathlib.Path, work: pathlib.Path, logs: pathlib.Path) -> dict[str, str]:
    """The traces under TRACE_DIR -> {path (normalised): 'f:sha' | 'd:sha' | 'x:sha'}."""
    reads, written, dirs, progs, pys = set(), set(), set(), set(), set()
    for t in trace_dir.glob("trace-*.jsonl"):
        for line in t.read_text().splitlines():
            try:
                kind, item = json.loads(line)
            except ValueError:
                continue
            if kind == "r":
                reads.add(item)
            elif kind == "w":
                written.add(item)
            elif kind == "d":
                dirs.add(item)
            elif kind == "x":
                progs.add(item[0] or (item[1][0] if isinstance(item[1], list) and item[1] else ""))
            elif kind == "py":
                pys.add(item[0])
    for r in list(reads):                       # a compiled module stands for its source:
        p = pathlib.Path(r)                     # the source is what decides it
        if p.parent.name == "__pycache__" and p.suffix == ".pyc":
            src = p.parent.parent / (p.name.split(".")[0] + ".py")
            if src.is_file():
                reads.add(str(src))
    # 2026-12-28: a source of this checkout stays an input even if the trace says the step wrote it (out/ is where a step
    # writes): a wrong note of a write must not drop an input again
    own = {w for w in written if w.startswith(str(REPO) + os.sep) and not w.startswith((str(REPO / "out") + os.sep, str(REPO / ".git") + os.sep))
           and "__pycache__" not in w}
    written -= own
    reads |= own
    out = {}
    lg = str(logs)
    for r in sorted(reads - written):
        if r.startswith(SKIP) or r.startswith(lg) or not os.path.isfile(r):
            continue
        h = _sha(r)
        if h:
            out[_norm(r, work)] = "f:" + h
    for d in sorted(dirs):
        if d.startswith(SKIP) or not os.path.isdir(d):
            continue
        h = _listing(d)
        if h:
            out.setdefault(_norm(d, work), "d:" + h)
    for x in sorted(progs | pys):
        path = x if os.path.isabs(x) else (shutil.which(x) or "")
        h = _sha(path) if path else None
        out[_norm(path or x, work)] = "x:" + (h or "missing")
    return out


def _cache(root: pathlib.Path, name: str) -> pathlib.Path:
    slug = "".join(c if c.isalnum() else "_" for c in name)
    return root / "out" / "gate_cache" / f"{slug}.json"


def _common_dir(top: pathlib.Path) -> str | None:
    """the git common directory of the checkout at TOP (a worktree's .git file names it), or None"""
    g = top / ".git"
    try:
        if g.is_dir():
            return str(g.resolve())
        if g.is_file():
            d = pathlib.Path(g.read_text().split("gitdir:", 1)[1].strip())
            c = d / "commondir"
            return str((d / c.read_text().strip()).resolve()) if c.exists() else str(d.resolve())
    except (OSError, IndexError):
        return None
    return None


def _foreign(path: str, root: pathlib.Path) -> bool:
    """v0.47: an input inside ANOTHER checkout of this repository (a sibling worktree): a pass
    recorded there read that checkout's files, so its record says nothing about this one's (a
    cache copied from v046-wt into v047-wt re-hashed v046-wt's own, unchanged, files and
    reused v0.46's unit tests for v0.47's changed tree). Such a record is never reused."""
    rp, base = pathlib.Path(path), root.resolve().parent
    try:
        rel = rp.relative_to(base)
    except ValueError:
        return False
    top = base / rel.parts[0]
    if not rel.parts or top == root.resolve():
        return False
    mine = _common_dir(root.resolve())
    return mine is not None and _common_dir(top) == mine


def lookup(root: pathlib.Path, name: str, cmds, work: pathlib.Path):
    """-> the record whose commands are CMDS and whose every input is unchanged, or None.
    v0.47: a record that read another checkout of this repository is not this tree's."""
    f = _cache(root, name)
    if not f.exists():
        return None
    try:
        records = json.loads(f.read_text())
    except ValueError:
        return None
    for rec in reversed(records):
        if rec.get("cmds") != cmds or not rec.get("inputs"):
            continue
        ok = True
        for path, want in rec["inputs"].items():
            real = _real(path, work)
            if _foreign(real, root):
                ok = False
                break
            kind, _, h = want.partition(":")
            now = (_sha(real) if kind in ("f", "x") else _listing(real)) if os.path.exists(real) else None
            if now != h:
                ok = False
                break
        if ok:
            return rec
    return None


def store(root: pathlib.Path, name: str, cmds, ins: dict[str, str], detail: str, build_sha: str) -> None:
    f = _cache(root, name)
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        records = json.loads(f.read_text()) if f.exists() else []
    except ValueError:
        records = []
    records.append({"cmds": cmds, "inputs": ins, "detail": detail, "build": build_sha,
                    "date": time.strftime("%Y-%m-%dT%H:%M:%S")})
    f.write_text(json.dumps(records[-KEEP:], indent=1))
