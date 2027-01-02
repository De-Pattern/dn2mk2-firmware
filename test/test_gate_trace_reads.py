"""2026-12-28: a file a step only reads is an input of its pass, under CPython and under PyPy (whose audit event gives every
open() the flags 1, O_WRONLY's value: the tracer noted each read as a write and gate_cache dropped it, so the SHARC runner's
script and the DSP code were in no record and an edit to them reused the old pass)."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gate_cache  # noqa: E402

PYPY = pathlib.Path(os.environ.get("DNFW_PYPY", ROOT.parent / "pypy-venv/bin/python"))
STEP = """
import os, pathlib, sys
d = pathlib.Path(sys.argv[1])
(d / "read.json").read_text(); open(d / "read.bin", "rb").read()
os.close(os.open(d / "read.os", os.O_RDONLY))
(d / "made.json").write_text("x"); (d / "made.json").read_text()
os.close(os.open(d / "made.os", os.O_WRONLY | os.O_CREAT))
"""


@pytest.mark.parametrize("py", [sys.executable, str(PYPY)])
def test_reads_are_inputs_and_writes_are_not(py):
    if not os.path.isfile(py):
        pytest.skip(f"no {py}")
    with tempfile.TemporaryDirectory(prefix="gate_trace_") as t:      # (not tmp_path: gate_cache skips /tmp/pytest-*)
        top = pathlib.Path(t).resolve()
        d, tr, work = top / "d", top / "tr", top / "work"
        for x in (d, tr, work):
            x.mkdir()
        for n in ("read.json", "read.bin", "read.os"):
            (d / n).write_text(n)
        env = dict(os.environ, DNFW_GATE_TRACE=str(tr), PYTHONPATH=str(ROOT / "scripts/gate_trace"))
        subprocess.run([py, "-c", STEP, str(d)], check=True, env=env)
        ins = gate_cache.inputs(tr, work, work / "logs")
        have = {pathlib.Path(k).name for k in ins if k.startswith(str(d) + os.sep)}
        assert have == {"read.json", "read.bin", "read.os"}


def test_a_source_noted_as_written_stays_an_input(tmp_path):
    src = ROOT / "scripts/gate_cache.py"
    made = ROOT / "out/a_step_made_this.json"
    (tmp_path / "trace-1.jsonl").write_text("\n".join(json.dumps(["w", str(p)]) for p in (src, made)) + "\n")
    ins = gate_cache.inputs(tmp_path, tmp_path / "work", tmp_path / "logs")
    assert set(ins) == {str(src)}
