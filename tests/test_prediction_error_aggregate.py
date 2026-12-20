"""Tests for the prediction-error distribution aggregate (2026-12-19).

Spec: goals hidden_files/error-spec-2026-12-19.md (Domain 21).
Every observed error folds into a bounded aggregate in the same
sidecar; ``mind predictions`` / learning / prospection report the
distribution over aggregate-count events since aggregate start,
never lifetime. All fixtures on /tmp synthetic stores via the
conftest autouse redirect — the live store is never touched. No
monkeypatch.undo() anywhere.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.learning import format_learning_report, learning_report
from calibos_mind.prediction_errors import PredictionErrorTracker
from calibos_mind.prospection import (
    format_prospection_report,
    prospection_report,
)


def _observe_all(tracker, errors):
    for i, error in enumerate(errors, start=1):
        tracker.observe(tick=i, key="k", expected=0.0,
                        actual=error, error=error)


class _Weights:
    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return 1.0


def _learning_state():
    return {
        "engine": {"tick": 200, "habits": {}, "preferences": {},
                   "narrative": {}, "concerns": {}},
        "continuity": {"expectations": {}},
        "workspace": {"records": []},
    }


def _prospection_state():
    return {
        "engine": {"tick": 200, "concerns": {}},
        "endogenous": {"prospective_levels": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _learning_rep():
    return learning_report(_learning_state(), _Weights(),
                           prediction_path=cli.PREDICTION_ERRORS)


def _prospection_rep():
    return prospection_report(_prospection_state(),
                              prediction_path=cli.PREDICTION_ERRORS)


# -- fitness: seeded stream exact, boundaries included -------------------

def test_seeded_errors_across_all_buckets_exact(tmp_path):
    tracker = PredictionErrorTracker(tmp_path / "pe.json")
    _observe_all(tracker, [0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3,
                           0.44, 0.45, 0.9])
    rep = tracker.report()
    assert rep["prediction_carrying_events"] == 10
    assert rep["traces"] == 2  # 0.45 and 0.9, boundary inclusive
    agg = rep["aggregate"]
    assert agg["count"] == 10
    assert agg["buckets"] == [2, 2, 2, 2, 2]
    assert agg["mean"] == pytest.approx(0.284)
    assert agg["max"] == pytest.approx(0.9)
    stored = json.loads((tmp_path / "pe.json").read_text("utf-8"))
    assert stored["aggregate"]["count"] == 10
    assert stored["aggregate"]["sum"] == pytest.approx(2.84)
    assert stored["aggregate"]["max"] == pytest.approx(0.9)
    assert stored["aggregate"]["buckets"] == [2, 2, 2, 2, 2]
    # Writer-produced state reloads and re-saves byte-identical.
    before = (tmp_path / "pe.json").read_bytes()
    PredictionErrorTracker(tmp_path / "pe.json").save()
    assert (tmp_path / "pe.json").read_bytes() == before


def test_subthreshold_only_stream_distribution_nonempty(tmp_path):
    tracker = PredictionErrorTracker(tmp_path / "pe.json")
    _observe_all(tracker, [0.01, 0.2, 0.44])
    rep = tracker.report()
    assert rep["traces"] == 0
    assert rep["aggregate"]["count"] == 3
    assert rep["aggregate"]["buckets"] == [1, 0, 1, 1, 0]
    assert rep["aggregate"]["mean"] == pytest.approx(0.65 / 3)
    assert rep["aggregate"]["max"] == pytest.approx(0.44)


def test_aggregate_counts_past_trace_cap(tmp_path):
    tracker = PredictionErrorTracker(tmp_path / "pe.json")
    _observe_all(tracker, [0.9] * 200)
    rep = tracker.report()
    assert rep["traces"] == 128
    assert rep["aggregate"]["count"] == 200
    assert rep["aggregate"]["buckets"] == [0, 0, 0, 0, 200]


def test_negative_error_rejected_before_any_write(tmp_path):
    tracker = PredictionErrorTracker(tmp_path / "pe.json")
    with pytest.raises(ValueError):
        tracker.observe(tick=1, key="k", expected=0.0, actual=0.0,
                        error=-0.1)
    assert not (tmp_path / "pe.json").exists()
    assert tracker.report()["aggregate"]["count"] == 0


# -- fitness: legacy + fresh defined undefined ----------------------------

def test_legacy_sidecar_loads_and_accumulates_from_zero(capsys):
    cli.PREDICTION_ERRORS.write_text(json.dumps(
        {"records": [], "prediction_carrying_events": 145}),
        encoding="utf-8")
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    rep = tracker.report()
    assert rep["prediction_carrying_events"] == 145
    assert rep["aggregate"] == {"count": 0, "mean": None, "max": None,
                                "buckets": [0, 0, 0, 0, 0]}
    assert cli.cmd_predictions(argparse.Namespace()) == 0
    out = capsys.readouterr().out
    assert ("error distribution since aggregate start "
            "(0 aggregate-count events): mean undefined, "
            "max undefined") in out
    assert "145 aggregate-count" not in out
    # Observing accumulates from aggregate start, not from 145.
    tracker.observe(tick=1, key="k", expected=0.0, actual=0.2,
                    error=0.2)
    rep = tracker.report()
    assert rep["prediction_carrying_events"] == 146
    assert rep["aggregate"]["count"] == 1
    assert rep["aggregate"]["mean"] == pytest.approx(0.2)
    assert rep["aggregate"]["buckets"] == [0, 0, 1, 0, 0]


def test_fresh_store_undefined_and_no_sidecar_minted(capsys):
    assert cli.cmd_predictions(argparse.Namespace()) == 0
    out = capsys.readouterr().out
    assert "mean undefined, max undefined" in out
    assert "buckets [0,0.1): 0" in out
    assert not cli.PREDICTION_ERRORS.exists()
    rep = _learning_rep()
    assert rep["predictions"]["aggregate"]["mean"] is None
    assert rep["predictions"]["aggregate"]["max"] is None
    assert not cli.PREDICTION_ERRORS.exists()


def test_predictions_cli_reports_distribution(capsys):
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _observe_all(tracker, [0.05, 0.45])
    assert cli.cmd_predictions(argparse.Namespace()) == 0
    out = capsys.readouterr().out
    assert ("error distribution since aggregate start "
            "(2 aggregate-count events): mean 0.2500, "
            "max 0.4500") in out
    assert ("buckets [0,0.1): 1, [0.1,0.2): 0, [0.2,0.3): 0, "
            "[0.3,0.45): 0, [0.45,inf): 1") in out


# -- fitness: learning + prospection accept new shape ---------------------

def test_learning_and_prospection_accept_writer_shape():
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _observe_all(tracker, [0.05, 0.15, 0.45])
    for rep, fmt in ((_learning_rep(), format_learning_report),
                     (_prospection_rep(), format_prospection_report)):
        agg = rep["predictions"]["aggregate"]
        assert agg["count"] == 3
        assert agg["buckets"] == [1, 1, 0, 0, 1]
        assert agg["mean"] == pytest.approx(0.65 / 3)
        assert agg["max"] == pytest.approx(0.45)
        text = fmt(rep)
        assert ("error distribution since aggregate start "
                "(3 aggregate-count events)") in text
    # Legacy shape is accepted by both, distribution undefined-at-0.
    cli.PREDICTION_ERRORS.write_text(json.dumps(
        {"records": [], "prediction_carrying_events": 120}),
        encoding="utf-8")
    for rep in (_learning_rep(), _prospection_rep()):
        agg = rep["predictions"]["aggregate"]
        assert agg["count"] == 0
        assert agg["mean"] is None and agg["max"] is None


# -- fitness: malformed aggregates fail loud everywhere -------------------

def _good_sidecar():
    # Writer-coherent: the top bucket's one suprathreshold
    # event (ordinal 10, inside the aggregate window 8..10)
    # is retained as a trace — eviction at the cap cannot
    # explain a missing in-window trace.
    return {
        "records": [{"tick": 10, "key": "k", "expected": 0.0,
                     "actual": 0.45, "error": 0.45, "n": 10}],
        "prediction_carrying_events": 10,
        "aggregate": {"count": 3, "sum": 0.65, "max": 0.45,
                      "buckets": [1, 1, 0, 0, 1]},
    }


def _bad_sidecars():
    cases = {}

    def add(name, mutate):
        data = _good_sidecar()
        mutate(data)
        cases[name] = json.dumps(data)

    add("bucket-sum-mismatch",
        lambda d: d["aggregate"].update(buckets=[1, 1, 0, 0, 0]))
    add("count-past-total",
        lambda d: d["aggregate"].update(
            count=11, buckets=[8, 1, 0, 0, 2], sum=1.0))
    add("negative-sum", lambda d: d["aggregate"].update(sum=-0.1))
    add("bool-sum", lambda d: d["aggregate"].update(sum=True))
    add("string-sum", lambda d: d["aggregate"].update(sum="0.65"))
    add("negative-max", lambda d: d["aggregate"].update(max=-0.45))
    add("bool-max", lambda d: d["aggregate"].update(max=True))
    add("null-max-at-count",
        lambda d: d["aggregate"].update(max=None))
    add("max-wrong-bucket",
        lambda d: d["aggregate"].update(max=0.44))
    add("max-boundary-wrong-bucket",
        lambda d: d["aggregate"].update(
            count=1, sum=0.1, max=0.1, buckets=[1, 0, 0, 0, 0]))
    add("mean-past-max",
        lambda d: d["aggregate"].update(
            count=2, sum=0.19, max=0.09, buckets=[2, 0, 0, 0, 0]))
    add("sum-below-max",
        lambda d: d["aggregate"].update(
            count=1, sum=0.5, max=0.9, buckets=[0, 0, 0, 0, 1]))
    add("extra-aggregate-key",
        lambda d: d["aggregate"].update(extra=1))
    add("missing-aggregate-key",
        lambda d: d["aggregate"].pop("sum"))
    add("bool-count", lambda d: d["aggregate"].update(count=True))
    add("float-count", lambda d: d["aggregate"].update(count=3.0))
    add("bool-bucket",
        lambda d: d["aggregate"].update(buckets=[True, 1, 0, 0, 1]))
    add("short-buckets",
        lambda d: d["aggregate"].update(buckets=[1, 1, 1]))
    add("negative-bucket",
        lambda d: d["aggregate"].update(buckets=[-1, 2, 0, 0, 2],
                                        count=3))
    add("zero-count-nonzero-max",
        lambda d: d["aggregate"].update(
            count=0, sum=0.0, max=0.0, buckets=[0, 0, 0, 0, 0]))
    add("zero-count-nonzero-sum",
        lambda d: d["aggregate"].update(
            count=0, sum=0.5, max=None, buckets=[0, 0, 0, 0, 0]))
    add("aggregate-not-object",
        lambda d: d.update(aggregate=[3, 0.65]))
    add("unknown-top-level-key", lambda d: d.update(extra=1))
    add("huge-count",
        lambda d: d.update(
            prediction_carrying_events=10 ** 30,
            aggregate={"count": 10 ** 30,
                       "sum": 0.0, "max": 0.0,
                       "buckets": [10 ** 30, 0, 0, 0, 0]}))
    # Non-finite constants need raw JSON text.
    good = json.dumps(_good_sidecar())
    cases["nan-sum"] = good.replace('"sum": 0.65', '"sum": NaN')
    cases["inf-max"] = good.replace('"max": 0.45', '"max": Infinity')
    cases["huge-int-sum"] = good.replace(
        '"sum": 0.65', '"sum": ' + "1" + "0" * 400)
    return cases


def test_malformed_aggregate_raises_in_every_reader():
    for name, text in _bad_sidecars().items():
        cli.PREDICTION_ERRORS.write_text(text, encoding="utf-8")
        if name == "unknown-top-level-key":
            # The tracker loader stays lenient on unknown top-level
            # keys (it always was); the strict readers keep failing.
            PredictionErrorTracker(cli.PREDICTION_ERRORS)
        else:
            with pytest.raises(ValueError, match="aggregate"):
                PredictionErrorTracker(cli.PREDICTION_ERRORS)
        with pytest.raises(ValueError, match="prediction-errors"):
            _learning_rep()
        with pytest.raises(ValueError, match="prediction-errors"):
            _prospection_rep()
        assert cli.PREDICTION_ERRORS.read_text("utf-8") == text


def test_malformed_aggregate_cli_zero_stdout(capsys):
    data = _good_sidecar()
    data["aggregate"]["buckets"] = [0, 0, 0, 0, 0]
    cli.PREDICTION_ERRORS.write_text(json.dumps(data),
                                    encoding="utf-8")
    with pytest.raises(ValueError, match="aggregate"):
        cli.cmd_predictions(argparse.Namespace())
    assert capsys.readouterr().out == ""


# -- fitness: read-only, reset/init, determinism --------------------------

def test_read_paths_leave_sidecar_byte_identical(capsys):
    tracker = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _observe_all(tracker, [0.05, 0.45])
    before = cli.PREDICTION_ERRORS.read_bytes()
    assert cli.cmd_predictions(argparse.Namespace()) == 0
    capsys.readouterr()
    format_learning_report(_learning_rep())
    format_prospection_report(_prospection_rep())
    PredictionErrorTracker(cli.PREDICTION_ERRORS).report()
    assert cli.PREDICTION_ERRORS.read_bytes() == before


def test_reset_and_init_force_clear_aggregate(tmp_path):
    tracker = PredictionErrorTracker(tmp_path / "pe.json")
    _observe_all(tracker, [0.9])
    tracker.reset()
    assert tracker.report()["aggregate"] == {
        "count": 0, "mean": None, "max": None,
        "buckets": [0, 0, 0, 0, 0]}
    # init --force wipes the whole sidecar, aggregate with it
    # (paths redirected to the synthetic tree by conftest).
    live = PredictionErrorTracker(cli.PREDICTION_ERRORS)
    _observe_all(live, [0.9])
    assert cli.PREDICTION_ERRORS.exists()
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    assert not cli.PREDICTION_ERRORS.exists()


def test_identical_sequences_byte_identical(tmp_path):
    paths = []
    for name in ("a.json", "b.json"):
        tracker = PredictionErrorTracker(tmp_path / name)
        _observe_all(tracker, [0.05, 0.1, 0.3, 0.45, 0.9, 0.0])
        paths.append((tmp_path / name).read_bytes())
    assert paths[0] == paths[1]
    assert copy.deepcopy(json.loads(paths[0]))["aggregate"][
        "buckets"] == [2, 1, 0, 1, 2]
