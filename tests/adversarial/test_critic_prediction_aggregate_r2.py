"""Critic round 2 — prediction-error aggregate (2026-12-19 spec).

Re-verifies r1 fix classes at adjacent edges and attacks the
symmetric coherence direction r1 did not cover. Objection tests
encode spec clauses ("writer-possible shapes only", malformed ->
ValueError before any report line / CLI zero stdout) and are
expected to FAIL on the current code; guard tests pin
writer-possible shapes that must keep loading. Synthetic /tmp
stores only via conftest redirect; never the live store; no
monkeypatch.undo().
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


def _write(payload):
    cli.PREDICTION_ERRORS.write_text(json.dumps(payload),
                                     encoding="utf-8")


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


def _assert_loads_everywhere():
    PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _learning_rep()
    _prospection_rep()


# --- Objections: symmetric trace/aggregate coherence ---------------
# In-window traces are the newest traces overall (their ordinals
# exceed every pre-aggregate ordinal), so the retained list holds
# exactly min(top_bucket, cap) of them: all of them when the top
# bucket is under the cap, a full cap of them when it is over.
# r1 enforced top_bucket >= retained; the converse is equally
# writer-forced. A distribution claiming suprathreshold events
# whose traces cannot have been evicted is writer-impossible.

def test_top_bucket_trace_missing_at_full_coverage_rejected(capsys):
    # Sole aggregate event suprathreshold (top bucket 1) but no
    # trace retained: observe() mints and keeps it (cap 128).
    # CLI would report 0% trace rate beside a top bucket of 1.
    _write({"records": [], "prediction_carrying_events": 1,
            "aggregate": {"count": 1, "sum": 0.9, "max": 0.9,
                          "buckets": [0, 0, 0, 0, 1]}})
    _assert_rejected_everywhere(capsys)


def test_top_bucket_retained_short_of_cap_rejected(capsys):
    # 200 suprathreshold in-window events: the last 128 traces
    # are retained, all in-window. 127 retained is one short of
    # what eviction alone can explain.
    _write({"records": [_trace(n) for n in range(74, 201)],
            "prediction_carrying_events": 200,
            "aggregate": {"count": 200, "sum": 180.0, "max": 0.9,
                          "buckets": [0, 0, 0, 0, 200]}})
    _assert_rejected_everywhere(capsys)


# A trace ordinal beyond the total escapes the in-window
# cross-check (n <= total) in the tracker/CLI, so a full-coverage
# aggregate contradicting it reports cleanly there while
# learning/prospection reject the same sidecar. Writer ordinals
# are 1..total by construction.
def test_trace_n_beyond_total_rejected_everywhere(capsys):
    _write({"records": [_trace(2)],
            "prediction_carrying_events": 1,
            "aggregate": {"count": 1, "sum": 0.05, "max": 0.05,
                          "buckets": [1, 0, 0, 0, 0]}})
    _assert_rejected_everywhere(capsys)


# Duplicate ordinals: observe() assigns each ordinal once. The
# tracker/CLI accept two traces at n=1 under a coherent-looking
# aggregate; learning/prospection reject the same sidecar.
def test_duplicate_trace_ordinal_rejected_everywhere(capsys):
    _write({"records": [_trace(1), _trace(1)],
            "prediction_carrying_events": 2,
            "aggregate": {"count": 2, "sum": 1.8, "max": 0.9,
                          "buckets": [0, 0, 0, 0, 2]}})
    _assert_rejected_everywhere(capsys)


# Writer-range bound, adjacent field: aggregate ints are bounded
# at 2**63 - 1 and observe() now refuses to cross it, but a
# stored total one past the bound still loads in the tracker and
# learning (prospection's pre-scan rejects it). No writer mints
# it; readers must not disagree on the same sidecar.
def test_total_beyond_writer_int_range_rejected_everywhere(capsys):
    _write({"records": [],
            "prediction_carrying_events": 2 ** 63,
            "aggregate": {"count": 0, "sum": 0.0, "max": None,
                          "buckets": [0, 0, 0, 0, 0]}})
    _assert_rejected_everywhere(capsys)


# --- Guards: writer-possible shapes that must keep loading ---------

def test_duplicate_keys_in_nested_records_rejected(capsys):
    # r1 duplicate-key fix, nested levels: duplicate "count"
    # inside the aggregate and duplicate "error" inside a record.
    cli.PREDICTION_ERRORS.write_text(
        '{"records": [], "prediction_carrying_events": 1, '
        '"aggregate": {"count": 999, "count": 1, "sum": 0.05, '
        '"max": 0.05, "buckets": [1, 0, 0, 0, 0]}}',
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)
    cli.PREDICTION_ERRORS.write_text(
        '{"records": [{"tick": 1, "key": "k", "expected": 0.0, '
        '"actual": 0.9, "error": 0.05, "error": 0.9, "n": 1}], '
        '"prediction_carrying_events": 1, '
        '"aggregate": {"count": 1, "sum": 0.9, "max": 0.9, '
        '"buckets": [0, 0, 0, 0, 1]}}',
        encoding="utf-8")
    _assert_rejected_everywhere(capsys)


def test_pre_window_boundary_trace_exempt_first_in_window_checked():
    # n == total - count is the last pre-aggregate ordinal: its
    # trace is not claimed by the distribution and must load
    # even though the aggregate is all-subthreshold.
    _write({"records": [_trace(9)],
            "prediction_carrying_events": 10,
            "aggregate": {"count": 1, "sum": 0.05, "max": 0.05,
                          "buckets": [1, 0, 0, 0, 0]}})
    _assert_loads_everywhere()


def test_evicted_traces_at_cap_load():
    # Legit eviction: 200 in-window suprathreshold, exactly the
    # newest 128 retained. Must not be falsely rejected.
    _write({"records": [_trace(n) for n in range(73, 201)],
            "prediction_carrying_events": 200,
            "aggregate": {"count": 200, "sum": 180.0, "max": 0.9,
                          "buckets": [0, 0, 0, 0, 200]}})
    _assert_loads_everywhere()


def test_rounding_boundary_writer_stream_reloads_everywhere():
    # Errors hugging bucket/threshold edges: 0.44996 folds into
    # [0.3,0.45) with no trace; 0.45004 traces (recorded 0.45)
    # while the aggregate keeps the true value; 0.0999999999
    # stays in [0,0.1). Reload must accept the writer's own state.
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    for tick, error in enumerate(
            [0.44996, 0.45004, 0.0999999999, 0.1, 0.2, 0.3], start=1):
        tracker.observe(tick=tick, key="k", expected=0.0,
                        actual=error, error=error)
    _assert_loads_everywhere()
    rep = PredictionErrorTracker(cli.PREDICTION_ERRORS).report()
    assert rep["aggregate"]["buckets"] == [1, 1, 1, 2, 1]
    assert rep["aggregate"]["count"] == 6


def test_max_within_trace_rounding_loads():
    # True error 0.89996 recorded as 0.9: aggregate max/sum keep
    # the true value, below the recorded trace error by less
    # than the 4dp rounding allowance.
    _write({"records": [_trace(1)],
            "prediction_carrying_events": 1,
            "aggregate": {"count": 1, "sum": 0.89996,
                          "max": 0.89996,
                          "buckets": [0, 0, 0, 0, 1]}})
    _assert_loads_everywhere()
