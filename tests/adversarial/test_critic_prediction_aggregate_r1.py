"""Critic round 1 — prediction-error aggregate (2026-12-19 spec).

Every test here is an objection: it encodes a spec clause /
writer-possible-only invariant and is expected to FAIL on the
builder's code. Synthetic /tmp stores only via conftest redirect;
never the live store; no monkeypatch.undo().
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.learning import learning_report
from calibos_mind.prediction_errors import PredictionErrorTracker
from calibos_mind.prospection import prospection_report


class _Weights:
    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return 1.0


def _learning_rep():
    state = {"engine": {"tick": 200, "habits": {}, "preferences": {},
                        "narrative": {}, "concerns": {}},
             "continuity": {"expectations": {}},
             "workspace": {"records": []}}
    return learning_report(state, _Weights(),
                           prediction_path=cli.PREDICTION_ERRORS)


def _prospection_rep():
    state = {"engine": {"tick": 200, "concerns": {}},
             "endogenous": {"prospective_levels": {}},
             "continuity": {"commitments": {}, "expectations": {}}}
    return prospection_report(state,
                              prediction_path=cli.PREDICTION_ERRORS)


def _trace(n, error=0.9):
    return {"tick": n, "key": "k", "expected": 0.0,
            "actual": error, "error": error, "n": n}


def _assert_rejected_everywhere(capsys):
    with pytest.raises(ValueError):
        PredictionErrorTracker(cli.PREDICTION_ERRORS)
    with pytest.raises(ValueError):
        _learning_rep()
    with pytest.raises(ValueError):
        _prospection_rep()
    with pytest.raises(ValueError):
        cli.cmd_predictions(argparse.Namespace())
    assert capsys.readouterr().out == ""


# Spec: "do not reject writer-produced state" + validator's own
# writer-range bound. observe() must refuse (before mutating or
# writing, like its sum-overflow guard) rather than mint a sidecar
# its own loader / prospection pre-scan then rejects.
def test_observe_at_aggregate_int_max_writes_no_unloadable_sidecar():
    big = 2 ** 63 - 1
    cli.PREDICTION_ERRORS.write_text(json.dumps({
        "records": [], "prediction_carrying_events": big,
        "aggregate": {"count": big, "sum": 0.0, "max": 0.0,
                      "buckets": [big, 0, 0, 0, 0]}}),
        encoding="utf-8")
    before = cli.PREDICTION_ERRORS.read_bytes()
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    with pytest.raises(ValueError):
        tracker.observe(tick=1, key="k", expected=0.0, actual=0.0,
                        error=0.0)
    assert cli.PREDICTION_ERRORS.read_bytes() == before
    # And whatever is on disk still loads in every reader.
    PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _learning_rep()
    _prospection_rep()


# Spec: aggregate coherence, "writer-possible shapes only". When
# aggregate count == total, every event is in the distribution: a
# retained suprathreshold trace cannot coexist with a top bucket
# of 0 / max below threshold.
def test_aggregate_contradicting_trace_at_full_coverage_rejected(capsys):
    cli.PREDICTION_ERRORS.write_text(json.dumps({
        "records": [_trace(1)], "prediction_carrying_events": 1,
        "aggregate": {"count": 1, "sum": 0.05, "max": 0.05,
                      "buckets": [1, 0, 0, 0, 0]}}),
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)


# Same, window form: aggregate events are the last `count`
# prediction ordinals. A trace at n=10 with total=10, count=1 is
# the sole aggregate-count event; it cannot be subthreshold in
# the aggregate. (A pre-aggregate trace at n<=9 must still load —
# legacy traces are not claimed; that direction is the builder's
# legacy tests.)
def test_aggregate_contradicting_in_window_trace_rejected(capsys):
    cli.PREDICTION_ERRORS.write_text(json.dumps({
        "records": [_trace(10)], "prediction_carrying_events": 10,
        "aggregate": {"count": 1, "sum": 0.05, "max": 0.05,
                      "buckets": [1, 0, 0, 0, 0]}}),
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)


# Writer-possible only: aggregate max cannot sit below an
# in-window retained trace's error (beyond 4dp trace rounding).
def test_aggregate_max_below_in_window_trace_rejected(capsys):
    cli.PREDICTION_ERRORS.write_text(json.dumps({
        "records": [_trace(2, error=0.95)],
        "prediction_carrying_events": 2,
        "aggregate": {"count": 2, "sum": 0.95, "max": 0.9,
                      "buckets": [1, 0, 0, 0, 1]}}),
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)


# Writer-possible only: retained in-window traces are a subset of
# the suprathreshold population, so top bucket >= their count.
def test_top_bucket_below_in_window_trace_count_rejected(capsys):
    cli.PREDICTION_ERRORS.write_text(json.dumps({
        "records": [_trace(1), _trace(2)],
        "prediction_carrying_events": 2,
        "aggregate": {"count": 2, "sum": 0.95, "max": 0.9,
                      "buckets": [1, 0, 0, 0, 1]}}),
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)


# Spec: malformed aggregates -> ValueError before any report line.
# A deeply nested aggregate must not leak RecursionError from the
# tracker loader / CLI (learning + prospection already convert).
def test_deeply_nested_aggregate_is_valueerror_not_recursion(capsys):
    nested = "[" * 5000 + "]" * 5000
    cli.PREDICTION_ERRORS.write_text(
        '{"records": [], "prediction_carrying_events": 0, '
        f'"aggregate": {nested}}}', encoding="utf-8")
    _assert_rejected_everywhere(capsys)


# Spec: exact writer shape, malformed aggregate fails loud in
# every reader. A duplicate "aggregate" key (first malformed,
# second well-formed) is a shape the writer never emits; json
# last-wins must not silently override the malformed first value
# (prospection's pre-scan already rejects duplicates for this
# sidecar on exactly that rationale).
def test_duplicate_aggregate_key_rejected_everywhere(capsys):
    good = ('{"count": 1, "sum": 0.05, "max": 0.05, '
            '"buckets": [1, 0, 0, 0, 0]}')
    cli.PREDICTION_ERRORS.write_text(
        '{"records": [], "prediction_carrying_events": 1, '
        '"aggregate": {"count": 999}, '
        f'"aggregate": {good}}}', encoding="utf-8")
    _assert_rejected_everywhere(capsys)
