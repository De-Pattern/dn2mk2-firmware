"""v1.18: a gate step whose command names a file it writes (the SHARC parts' --out record) is reused on the
next run, and still never when that record, or a script the command names, has changed since."""
import hashlib
import pathlib
import re
import sys
import textwrap
import threading

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "scripts"))
import gate_cache  # noqa: E402


def _cached(root, work):
    src = (HERE / "scripts" / "ship_gate.py").read_text()
    m = re.search(r"\n    def cached\(name.*?\n        return ok, detail\n", src, re.S)
    assert m, "ship_gate.cached not found"
    ns = {"ROOT": root, "work": work, "logs": work / "logs", "gate_cache": gate_cache, "pathlib": pathlib,
          "hashlib": hashlib, "threading": threading, "LOWTRAP": {}, "reused": {}, "setup_mods": set(),
          "repo_modules": set, "own_inputs": lambda own: {}, "sha": "0" * 64}
    exec(textwrap.dedent(m.group(0)), ns)
    return ns["cached"]


def _setup(tmp_path):
    root = tmp_path / "tree"
    work = root / "out" / "w"
    work.mkdir(parents=True)
    script, rec = root / "step.py", root / "out" / "rec.json"
    script.write_text("1")
    runs = []

    def go(text="{}", during=None):
        def body(tdir):
            runs.append(1)
            rec.write_text(text)
            if during:
                during()
            return True, "ok"
        return _cached(root, work)("part", [["py", str(script), "--out", str(rec)]], body)
    return script, rec, runs, go


def test_first_pass_is_reused(tmp_path):
    _, _, runs, go = _setup(tmp_path)
    go()
    ok, detail = go()
    assert ok and "[reused" in detail and len(runs) == 1


def test_a_changed_record_or_script_runs_again(tmp_path):
    script, rec, runs, go = _setup(tmp_path)
    go()
    rec.write_text("other")
    go()
    assert len(runs) == 2
    rec.unlink()
    go()
    assert len(runs) == 3
    script.write_text("2")
    go()
    assert len(runs) == 4


def test_a_script_changed_during_the_step_is_not_kept(tmp_path):
    script, _, runs, go = _setup(tmp_path)
    go(during=lambda: script.write_text("2"))
    go()
    assert len(runs) == 2
