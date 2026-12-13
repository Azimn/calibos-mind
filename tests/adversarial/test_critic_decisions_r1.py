"""Critic r1 attack tests for `mind decisions` (spec + diff only).

Every objection is a failing test. Synthetic stores only via the
tests/conftest.py autouse redirect; never the live store.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.decisions import decisions_report, format_decisions_report
from calibos_mind.motivation import _read_ambivalence_markers, is_near_tie


def _trace(tick=10, habit="h", chosen="a", foregone="b", margin=0.1):
    return {"tick": tick, "habit_key": habit, "trigger_channel": "need",
            "chosen_action": chosen, "foregone_action": foregone,
            "dominant_need": "curiosity", "dominant_pressure": "trust",
            "margin": margin}


def _rep(tick=200):
    return decisions_report(tick, counterfactual_path=cli.COUNTERFACTUAL,
                            ambivalence_path=cli.AMBIVALENCE)


# --- attacks ---------------------------------------------------------------

def test_huge_int_counterfactual_margin_raises_valueerror():
    """A 401-digit JSON integer margin is a finite JSON number that
    cannot be a float margin: malformed input must raise ValueError
    (spec), not leak OverflowError from math.isfinite/float()."""
    cli.COUNTERFACTUAL.write_text(
        '{"records": [{"tick": 1, "habit_key": "h",'
        ' "trigger_channel": "need", "chosen_action": "a",'
        ' "foregone_action": "b", "dominant_need": "n",'
        ' "dominant_pressure": "p", "margin": 1' + "0" * 400 + "}]}",
        encoding="utf-8")
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_huge_int_ambivalence_margin_raises_valueerror():
    cli.AMBIVALENCE.write_text(
        '{"markers": [{"tick": 1, "contenders": ["x", "y"],'
        ' "margin": -1' + "0" * 400 + ', "run": "onset"}]}',
        encoding="utf-8")
    with pytest.raises(ValueError, match="malformed ambivalence"):
        _rep()


def test_margin_mean_of_finite_margins_is_finite():
    """Mean of finite margins is mathematically finite; naive sum/len
    overflows to inf and the report prints 'mean inf'."""
    cli.COUNTERFACTUAL.write_text(json.dumps({"records": [
        _trace(10, margin=1.7e308), _trace(11, margin=1.7e308)]}),
        encoding="utf-8")
    rep = _rep()
    assert rep["margin_mean"] == pytest.approx(1.7e308)
    assert "inf" not in format_decisions_report(rep)


def test_unicode_line_separators_stay_one_line():
    """Spec: newlines in string fields must not break one-line
    rendering. U+2028/U+2029/U+0085/VT/FF are line boundaries
    (str.splitlines, many terminals/renderers); escaping only
    \\r/\\n leaves them raw and one item becomes several lines."""
    nasty = "a\u2028b\u2029c\x85d\x0be\x0cf"
    cli.COUNTERFACTUAL.write_text(json.dumps({"records": [
        _trace(10, habit=nasty, chosen=nasty, foregone=nasty)]}),
        encoding="utf-8")
    rep = _rep()
    assert rep["habit_counts"][0]["habit_key"] == nasty  # dict verbatim
    text = format_decisions_report(rep)
    for ch in "\u2028\u2029\x85\x0b\x0c":
        assert ch not in text
    # header,total,rate,pairs hdr,pair,habits hdr,habit,margin,recent,
    # amb none,onsets none,note = 12 lines for one trace, both absent-amb
    assert len(text.splitlines()) == 12, text.splitlines()


# --- genome / spec verification ---------------------------------------------

def test_motivation_equivalence_on_mixed_markers():
    markers = [
        {"tick": t, "contenders": ["x", "y"], "margin": m, **run}
        for t, m, run in [
            (100, 0.0, {"run": "onset"}), (101, -0.01, {"run": "onset"}),
            (150, 0.009999, {}), (200, -0.009999, {"run": "onset"}),
            (201, 0.0, {"run": "onset"}), (200, 5.0, {"run": "onset"})]
    ] + [{"tick": 200, "run": "offset"}]
    cli.AMBIVALENCE.write_text(json.dumps({"markers": markers}),
                               encoding="utf-8")
    rep = _rep(200)
    onsets = _read_ambivalence_markers(cli.AMBIVALENCE)
    in_window = [m for m in onsets if 100 < m["tick"] <= 200]
    assert rep["onsets_in_window"] == len(in_window) == 4
    assert rep["near_ties_in_window"] == sum(
        is_near_tie(m["margin"]) for m in in_window) == 2
    assert (rep["ambivalence_total_markers"],
            rep["ambivalence_onset_markers"],
            rep["ambivalence_offset_markers"]) == (7, 6, 1)


def test_extra_malformed_shapes_raise_valueerror():
    for text in ('"x"', '5', 'null', 'true', '', '\xef\xbb\xbf{}'):
        cli.COUNTERFACTUAL.write_text(text, encoding="utf-8",
                                      errors="surrogateescape")
        with pytest.raises(ValueError):
            _rep()
    cli.COUNTERFACTUAL.unlink()
    cli.COUNTERFACTUAL.write_bytes(b'{"records": [{"tick": 1,'
                                   b' "habit_key": "\xff"}]}')
    with pytest.raises(ValueError):
        _rep()
    cli.COUNTERFACTUAL.unlink()
    cli.COUNTERFACTUAL.mkdir()  # directory where sidecar belongs
    with pytest.raises(ValueError):
        _rep()


def test_atomic_shadow_ignored_by_git_add_dry_run(tmp_path):
    """Genome: planted <sidecar>.tmp must not be staged by git add -A.
    Uses a scratch repo carrying the real .gitignore."""
    repo_root = Path(__file__).resolve().parents[2]
    (tmp_path / ".gitignore").write_bytes(
        (repo_root / ".gitignore").read_bytes())
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for name in ("counterfactuals.json.tmp", "ambivalence.json.tmp",
                 "decisions.json.tmp"):
        (tmp_path / name).write_text('{"records": ["private"]}')
    out = subprocess.run(["git", "add", "-A", "--dry-run"], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    assert ".tmp" not in out, out


def test_reseed_force_clears_decision_sidecars():
    """Genome: sidecar reset on reseed — stale traces/markers must not
    attach to a new incarnation."""
    cli.cmd_init(argparse.Namespace(force=False))
    cli.COUNTERFACTUAL.write_text(json.dumps({"records": [_trace()]}))
    cli.AMBIVALENCE.write_text(json.dumps({"markers": [
        {"tick": 1, "contenders": ["x"], "margin": 0.0}]}))
    cli.cmd_init(argparse.Namespace(force=True))
    rep = _rep(200)
    assert rep["total_traces"] == 0
    assert rep["ambivalence_total_markers"] == 0


def test_readonly_mtimes_and_no_new_files():
    cli.cmd_init(argparse.Namespace(force=False))
    cli.COUNTERFACTUAL.write_text(json.dumps({"records": [_trace()]}))
    cli.AMBIVALENCE.write_text(json.dumps({"markers": []}))
    root = Path(cli.DB).parent
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
              for p in root.iterdir() if p.is_file() and p.name != "mind.db"}
    tree_before = {str(p.relative_to(root)) for p in root.rglob("*")}
    for _ in range(2):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert cli.cmd_decisions(argparse.Namespace()) == 0
    after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
             for p in root.iterdir() if p.is_file() and p.name != "mind.db"}
    assert after == before
    assert {str(p.relative_to(root)) for p in root.rglob("*")} == tree_before


def test_silent_zero_and_shadowing_and_help(capsys):
    assert _rep(0)["rate_per_100_ticks"] is None
    cli.COUNTERFACTUAL.write_text('{"other": []}')
    with pytest.raises(ValueError):
        _rep(0)
    import inspect
    src = inspect.getsource(cli)
    assert src.count("def cmd_decisions(") == 1
    assert src.count('add_parser("decisions"') == 1
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "decisions" in capsys.readouterr().out
