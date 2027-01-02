"""The gate's unit step refuses any skip it does not name (the audit's F65, pass 26)."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ship_gate_for_skips", ROOT / "scripts/ship_gate.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

OK = ("SKIPPED [1] test/test_perc_live.py:76: knob 16 is not on a 64-step record\n"
      + "".join(f"SKIPPED [1] test/test_osport.py:{k}: stock 1.11 and 1.12 not beside the repo\n" for k in range(7))
      + "SKIPPED [1] test/test_apopt.py:109: corpus image Digitone_II_OS1.10E_dist.zip not present under x\n")


def test_the_known_nine_pass_and_none_passes():
    assert G.unit_skips(OK, "947 passed, 9 skipped in 9s") is None
    assert G.unit_skips("", "947 passed in 9s") is None


def test_any_other_skip_fails():
    more = OK + "SKIPPED [6] test/test_safety.py:20: no stock image\n"
    assert "test_safety" in G.unit_skips(more, "941 passed, 15 skipped in 9s")


def test_one_more_of_a_known_skip_fails():
    more = OK + "SKIPPED [1] test/test_osport.py:99: stock 1.11 and 1.12 not beside the repo\n"
    assert "more than 7" in G.unit_skips(more, "946 passed, 10 skipped in 9s")


def test_a_skip_the_listing_does_not_show_fails():
    assert "accounted" in G.unit_skips(OK, "946 passed, 10 skipped in 9s")


def test_an_expected_failure_fails():
    for word in ("xfailed", "xpassed"):
        assert "expected failure" in G.unit_skips("", f"946 passed, 1 {word} in 9.0s")


def test_every_listed_file_is_in_the_tree_and_this_one_is_listed():
    assert [t for t in G.TESTS if not (ROOT / t).exists()] == []
    assert "test/test_gate_unit_skips.py" in G.TESTS
