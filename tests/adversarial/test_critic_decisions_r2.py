"""Critic r2 attack tests for `mind decisions` (spec + diff only).

Round 1 defects were: huge-int margin OverflowError leak (both
sidecars), margin mean overflow to inf, Unicode line separators
breaking one-line rendering. This round re-verifies those fixes and
probes adjacent classes. Every objection is a failing test.
Synthetic stores only via tests/conftest.py autouse redirect.
"""
from __future__ import annotations

import json
import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.decisions import decisions_report, format_decisions_report


def _trace(tick=10, habit="h", chosen="a", foregone="b", margin=0.1):
    return {"tick": tick, "habit_key": habit, "trigger_channel": "need",
            "chosen_action": chosen, "foregone_action": foregone,
            "dominant_need": "curiosity", "dominant_pressure": "trust",
            "margin": margin}


def _rep(tick=200):
    return decisions_report(tick, counterfactual_path=cli.COUNTERFACTUAL,
                            ambivalence_path=cli.AMBIVALENCE)


def _write_cf(records):
    cli.COUNTERFACTUAL.write_text(json.dumps({"records": records}),
                                  encoding="utf-8")


# --- r1 fix surfaces, re-verified and pushed -------------------------------

def test_huge_int_margin_boundary_both_sidecars():
    """Largest float-representable int margin accepted; first
    overflowing magnitudes (positive and negative, both sidecars)
    raise ValueError, never OverflowError."""
    _write_cf([_trace(margin=10 ** 308)])
    assert _rep()["margin_max"] == float(10 ** 308)
    for bad in (2 * 10 ** 308, -(2 * 10 ** 308), 10 ** 400):
        _write_cf([_trace(margin=bad)])
        with pytest.raises(ValueError, match="malformed counterfactual"):
            _rep()
        cli.COUNTERFACTUAL.unlink()
        cli.AMBIVALENCE.write_text(json.dumps({"markers": [
            {"tick": 1, "contenders": ["x"], "margin": bad,
             "run": "onset"}]}), encoding="utf-8")
        with pytest.raises(ValueError, match="malformed ambivalence"):
            _rep()
        cli.AMBIVALENCE.unlink()


def test_bool_and_string_margin_rejected_both_sidecars():
    for bad in (True, False, "0.1", None, [0.1], {"m": 0.1}):
        _write_cf([_trace(margin=bad)])
        with pytest.raises(ValueError, match="malformed counterfactual"):
            _rep()
        cli.COUNTERFACTUAL.unlink()
        cli.AMBIVALENCE.write_text(json.dumps({"markers": [
            {"tick": 1, "contenders": ["x"], "margin": bad}]}),
            encoding="utf-8")
        with pytest.raises(ValueError, match="malformed ambivalence"):
            _rep()
        cli.AMBIVALENCE.unlink()


def test_margin_mean_exact_against_fraction_oracle():
    """Mean must equal the correctly rounded exact rational mean:
    huge/tiny/subnormal/negative mixes, cancellation, no inf/nan."""
    cases = [
        [1.7e308, 1.7e308],
        [-1.7e308, -1.7e308],
        [1.7e308, -1.7e308, 5e-324],
        [5e-324, 5e-324],
        [5e-324, 0.0],
        [-5e-324, -5e-324, 5e-324],
        [1e308, 1e-308, -1e308],
        [1.7976931348623157e308] * 3,
        [0.1] * 10,
        [1e16, 1.0, -1e16],
    ]
    for margins in cases:
        _write_cf([_trace(10 + i, margin=m)
                   for i, m in enumerate(margins)])
        rep = _rep()
        exact = float(sum(Fraction(m) for m in margins) / len(margins))
        assert rep["margin_mean"] == exact, margins
        assert rep["margin_min"] <= rep["margin_mean"] <= rep["margin_max"]
        text = format_decisions_report(rep)
        assert "inf" not in text and "nan" not in text


def test_every_splitlines_boundary_escaped_individually():
    boundaries = ["\n", "\r", "\r\n", "\x0b", "\x0c", "\x1c", "\x1d",
                  "\x1e", "\x85", "\u2028", "\u2029"]
    for b in boundaries:
        nasty = f"a{b}b"
        _write_cf([_trace(habit=nasty, chosen=nasty, foregone=nasty)])
        rep = _rep()
        assert rep["habit_counts"][0]["habit_key"] == nasty  # verbatim
        text = format_decisions_report(rep)
        for ch in "\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            assert ch not in text, (repr(b), repr(ch))
        assert len(text.splitlines()) == 12, (repr(b), text.splitlines())
    # Adjacent/repeated boundaries cannot smuggle a raw one through.
    nasty = "a\r\n\rb\n\nc\u2028\u2029d"
    _write_cf([_trace(habit=nasty, chosen=nasty, foregone=nasty)])
    text = format_decisions_report(_rep())
    assert len(text.splitlines()) == 12, text.splitlines()


# --- fresh attacks ----------------------------------------------------------

def test_deeply_nested_sidecar_raises_valueerror_not_recursionerror():
    """Spec: malformed sidecar -> ValueError before any report line.
    A deeply nested JSON array leaks RecursionError from json.loads
    (same leak class as r1's OverflowError), on both sidecar paths."""
    deep = "[" * 10000 + "]" * 10000
    cli.COUNTERFACTUAL.write_text('{"records": ' + deep + "}",
                                  encoding="utf-8")
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    cli.COUNTERFACTUAL.unlink()
    cli.AMBIVALENCE.write_text('{"markers": ' + deep + "}",
                               encoding="utf-8")
    with pytest.raises(ValueError, match="malformed ambivalence"):
        _rep()


def test_escape_collisions_distinguishable():
    """decisions.py states distinct boundaries stay distinguishable
    via literal escapes. But a literal backslash-n in the input and
    an escaped newline render identically, as do CR and LF, and a
    literal \\x0b vs a VT char: the rendered report cannot tell a
    habit named r'a\\nb' from one named 'a<LF>b'."""
    rendered = {}
    for name, habit in [("literal-backslash-n", r"a\nb"),
                        ("newline", "a\nb"),
                        ("carriage-return", "a\rb"),
                        ("literal-backslash-x0b", r"a\x0bb"),
                        ("vertical-tab", "a\x0bb")]:
        _write_cf([_trace(habit=habit)])
        text = format_decisions_report(_rep())
        # Builder repair (round 3): the pair line "    a over b: 1"
        # also matched this selector, so len == 1 could never hold
        # and the distinctness assertions below were unreachable.
        # Excluding the pair line only; assertions unchanged.
        habit_line = [ln for ln in text.splitlines()
                      if ln.startswith("    a") and ln.endswith(": 1")
                      and " over " not in ln]
        assert len(habit_line) == 1, text
        rendered[name] = habit_line[0]
    assert rendered["literal-backslash-n"] != rendered["newline"], rendered
    assert rendered["carriage-return"] != rendered["newline"], rendered
    assert (rendered["literal-backslash-x0b"]
            != rendered["vertical-tab"]), rendered


def test_terminal_control_sequences_do_not_break_rendering():
    """One-line rendering in a terminal: raw ESC sequences (cursor-up,
    clear-screen) and backspace in a string field can overwrite or
    erase report lines exactly as a raw newline would. r1 closed the
    Unicode-separator class; the C0 control class is still raw."""
    for nasty in ("a\x1b[2Jb", "a\x1b[Ab", "a\x08\x08b", "a\x00b"):
        _write_cf([_trace(habit=nasty, chosen=nasty, foregone=nasty)])
        rep = _rep()
        assert rep["habit_counts"][0]["habit_key"] == nasty  # verbatim
        text = format_decisions_report(rep)
        for ch in "\x1b\x08\x00":
            assert ch not in text, (repr(nasty), repr(ch))


def test_lone_surrogate_string_renders_printable_text():
    """A JSON string field carrying a lone surrogate (valid JSON,
    \\ud800) passes validation verbatim, but the formatted report
    cannot be encoded UTF-8, so `mind decisions` dies in print with
    UnicodeEncodeError instead of rendering one line per item or
    raising the spec's malformed-sidecar ValueError up front."""
    cli.COUNTERFACTUAL.write_text(
        r'{"records": [{"tick": 1, "habit_key": "h\ud800x",'
        r' "trigger_channel": "need", "chosen_action": "a",'
        r' "foregone_action": "b", "dominant_need": "n",'
        r' "dominant_pressure": "p", "margin": 0.1}]}',
        encoding="utf-8")
    try:
        rep = _rep()
    except ValueError:
        return  # rejecting as malformed up front also satisfies spec
    text = format_decisions_report(rep)
    text.encode("utf-8")  # must not raise


# --- genome spot-checks not covered above -----------------------------------

def test_readonly_and_determinism_on_extreme_margins():
    _write_cf([_trace(10, margin=1.7e308), _trace(11, margin=-1.7e308)])
    before = cli.COUNTERFACTUAL.read_bytes()
    text1 = format_decisions_report(_rep())
    text2 = format_decisions_report(_rep())
    assert text1 == text2
    assert cli.COUNTERFACTUAL.read_bytes() == before
    assert not list(Path(cli.COUNTERFACTUAL).parent.glob("*.tmp"))
    assert not cli.AMBIVALENCE.exists()  # missing mints nothing
