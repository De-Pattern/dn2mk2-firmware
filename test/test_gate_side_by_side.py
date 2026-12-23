"""ship_gate's ColdFire steps side by side (2026-12-22): two steps never write one file, and nothing starts once the gate has stopped"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import ship_gate as S  # noqa: E402


def test_shared_outputs_are_found():
    a = [["py", "x.py", "--json", "w/a.json", "--png-dir", "w/a"], ["py", "x.py", "--json", "w/a.json"], ("env", "y")]
    b = [["py", "x.py", "--json", "w/b.json", "--png-dir", "w/b"]]
    assert S.outputs_apart({"a": a, "b": b}, None) == []            # a step may write its own file twice
    assert S.outputs_apart({"a": a, "b": b + [["py", "z.py", "--png-dir", "w/a"]]}, None) == ["a and b: w/a"]


def test_nothing_starts_after_a_stop(tmp_path):
    flag = tmp_path / "ran"
    S.HALT.set()
    try:
        rc, _ = S.run("late", [sys.executable, "-c", f"open({str(flag)!r}, 'w')"], tmp_path)
    finally:
        S.HALT.clear()
    assert rc != 0 and not flag.exists()
    rc, _ = S.run("now", [sys.executable, "-c", f"open({str(flag)!r}, 'w')"], tmp_path)
    assert rc == 0 and flag.exists() and not S.LIVE
