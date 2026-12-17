"""Tests for the prospection report instrument (Domain 18).

Spec: goals hidden_files/prospection-spec-2026-12-16.md
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch.undo()
anywhere (it would revert the conftest live-store redirect).

Fitness under test: seeded exact numbers (due-soon boundary,
lead-time stats, resolved-after-due, prospective: prefix count,
undefined-not-zero), fresh/absent/present-empty defined with
nothing minted, malformed -> ValueError before any line with no
partial CLI output, read-only byte-identical, dream isolation,
determinism, --help lists prospection.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.deferrals import default_bucket_config
from calibos_mind.prospection import (
    format_prospection_report,
    prospection_report,
)


def _commitment(cid, status, created=100, due=None, resolved=None):
    return {
        "id": cid, "actor": "self", "description": f"do {cid}",
        "beneficiary": "self", "created_tick": created,
        "due_tick": due, "importance": 0.5, "evidence_ids": [],
        "status": status,
        "outcome": None if status in ("open", "overdue") else "done",
        "resolved_tick": resolved,
    }


def _expectation(eid, status, created, due, resolved=None):
    coherent = {
        "confirmed": ("came", 0.4), "violated": ("absent", 0.6),
        "expired": (None, 0.6), "pending": (None, None)}[status]
    return {
        "id": eid, "proposition": "reply comes",
        "created_tick": created, "due_tick": due,
        "confidence": 0.6, "source_record_ids": [],
        "status": status, "outcome": coherent[0],
        "prediction_error": coherent[1], "resolved_tick": resolved,
    }


def _state():
    """Seeded inspect() snapshot at tick 200 with known everything."""
    return {
        "engine": {
            "tick": 200,
            "concerns": {
                "prospective:commitment:c1": {
                    "key": "prospective:commitment:c1",
                    "description": "still waiting", "urgency": 0.5,
                    "persistence": 0.985, "last_updated_tick": 190},
                "fear": {
                    "key": "fear", "description": "unease",
                    "urgency": 0.3, "persistence": 0.985,
                    "last_updated_tick": 180},
            },
        },
        "endogenous": {
            "prospective_levels": {
                "commitment:c1": 0.5,
                "expectation:e1": 0.25,
            },
        },
        "continuity": {
            "commitments": {
                # due-soon boundary: due - tick == 2 counts.
                "c-soon": _commitment("c-soon", "open", due=202),
                # due - tick == 3 does not.
                "c-far": _commitment("c-far", "open", due=203),
                # Already past due but still status open: counts
                # (goals.py definition, no lower bound).
                "c-past": _commitment("c-past", "open", due=199),
                # Overdue never counts due-soon; nearest due.
                "c-over": _commitment("c-over", "overdue", due=190),
                "c-kept": _commitment("c-kept", "kept", due=150,
                                      resolved=140),
                "c-broken": _commitment("c-broken", "broken",
                                        resolved=160),
                "c-released": _commitment("c-released", "released",
                                          resolved=170),
            },
            "expectations": {
                # leads: 160, 50, 10, 50 -> min 10 max 160 mean 67.5
                "e1": _expectation("e1", "pending", 100, 260),
                "e2": _expectation("e2", "confirmed", 100, 150, 140),
                "e3": _expectation("e3", "violated", 120, 130, 135),
                "e4": _expectation("e4", "expired", 0, 50, 60),
                "e5": _expectation("e5", "pending", 150, None),
            },
        },
    }


def _deferral_item(pid, bucket, status):
    return {
        "prompt_id": pid, "bucket": bucket, "text": "later",
        "urgency": "low", "defer_count": 1, "priority": 0.5,
        "revisit_tick": 210, "status": status,
        "deferred_tick": 190, "reminder_id": None, "history": [],
    }


def _deferrals_fixture():
    return {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {
            "p1": _deferral_item("p1", "work", "deferred"),
            "p2": _deferral_item("p2", "personal", "overdue"),
            "p3": _deferral_item("p3", "work", "answered"),
            "p4": _deferral_item("p4", "work", "released"),
        },
        "releases": [],
        "decisions": [],
    }


def _ema_fixture():
    return {"entries": {
        "social|friend": {"ema": 0.2, "count": 5, "last_tick": 190},
        "work|": {"ema": -0.1, "count": 2, "last_tick": 100},
        "inbox|pr": {"ema": 0.0, "count": 9, "last_tick": 200},
    }}


def _prediction_fixture():
    return {
        "prediction_carrying_events": 120,
        "records": [
            {"tick": 10, "key": "inbox:pr", "expected": 0.1,
             "actual": 0.7, "error": 0.6, "n": 5},
            {"tick": 40, "key": "inbox:pr", "expected": 0.2,
             "actual": -0.4, "error": 0.6, "n": 30},
            {"tick": 190, "key": "social", "expected": -0.1,
             "actual": 0.5, "error": 0.6, "n": 119},
            {"tick": 200, "key": "social", "expected": 0.0,
             "actual": 0.5, "error": 0.5, "n": 120},
        ],
    }


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sidecars():
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    _write(cli.DEFERRALS, _deferrals_fixture())
    _write(cli.EXPECTATIONS, _ema_fixture())


def _rep(state=None):
    return prospection_report(
        _state() if state is None else state,
        prediction_path=cli.PREDICTION_ERRORS,
        deferrals_path=cli.DEFERRALS,
        expectations_path=cli.EXPECTATIONS)


def _init_store(tick=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _prospection_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_prospection(argparse.Namespace())
    assert rc == 0
    return buf.getvalue()


def _tree_snapshot(root: Path):
    return {str(p.relative_to(root)) for p in sorted(root.rglob("*"))
            if p.is_file()}


def _sidecar_bytes(root: Path):
    return {p.name: p.read_bytes() for p in sorted(root.iterdir())
            if p.is_file() and p.name != "mind.db"}


def _payload_bytes():
    uri = f"file:{cli.DB}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# -- fitness 1: seeded, every number exact -----------------------------------

def test_seeded_store_every_number_exact():
    _seed_sidecars()
    rep = _rep()
    assert rep["tick"] == 200
    assert rep["prospective_level_count"] == 2
    assert rep["prospective_levels"] == [
        {"key": "commitment:c1", "level": 0.5},
        {"key": "expectation:e1", "level": 0.25},
    ]
    assert rep["concerns"] == {"total": 2, "prospective": 1}
    comms = rep["commitments"]
    assert comms["by_status"] == {
        "open": 3, "overdue": 1, "kept": 1, "broken": 1,
        "released": 1}
    assert comms["open"] == 4
    assert comms["due_soon"] == 2
    assert comms["nearest_due_tick"] == 190
    assert comms["total"] == 7
    exp = rep["expectations"]
    assert exp["by_status"] == {
        "pending": 2, "confirmed": 1, "violated": 1, "expired": 1}
    assert exp["total"] == 5
    assert exp["lead_count"] == 4
    assert exp["lead_min"] == 10
    assert exp["lead_max"] == 160
    assert exp["lead_mean"] == pytest.approx(67.5)
    assert exp["resolved_after_due"] == 2
    assert rep["deferrals"] == {
        "present": True, "open_items": 2, "buckets": 2,
        "total_items": 4}
    pred = rep["predictions"]
    assert pred["present"] is True
    assert pred["prediction_carrying_events"] == 120
    assert pred["traces"] == 4
    assert pred["window_rate"] == pytest.approx(0.03)
    assert rep["ema_expectations"] == {
        "present": True, "entries": 3, "max_count": 9,
        "max_last_tick": 200}

    text = format_prospection_report(rep)
    assert "prospection (tick 200) — read-only" in text
    assert "  prospective levels: 2 measured" in text
    assert "    commitment:c1: level 0.5000" in text
    assert "  concerns: 2 total, 1 prospective:-prefixed" in text
    assert ("  commitments: 4 open (3 open, 1 overdue), 2 due-soon, "
            "1 kept, 1 broken, 1 released (7 total); "
            "nearest due tick 190") in text
    assert ("  expectations: 2 pending, 1 confirmed, 1 violated, "
            "1 expired (5 total)") in text
    assert ("    lead time (due - created) over 4 due-carrying "
            "expectations: min 10, max 160, mean 67.50 ticks") in text
    assert "    resolved after due: 2" in text
    assert ("  deferral buckets: 2 open items across 2 buckets "
            "(4 total items)") in text
    assert ("    trace rate (last 100 prediction-carrying events): "
            "3.0% (3 traces)") in text
    assert ("  EMA expectation entries: 3 measured; max count 9, "
            "max last_tick 200") in text
    assert "pre-deadline resource allocation: not measured" in text
    assert "contingency-plan response: not measured" in text
    assert "future-mentioning prose is not counted" in text
    assert "no anxiety/dread claim is made" in text


def test_undefined_never_quiet_zero():
    state = _state()
    state["continuity"]["commitments"] = {
        "c1": _commitment("c1", "open", due=None)}
    state["continuity"]["expectations"] = {
        "e1": _expectation("e1", "pending", 100, None)}
    rep = _rep(state)
    assert rep["commitments"]["nearest_due_tick"] is None
    assert rep["commitments"]["due_soon"] == 0
    assert rep["expectations"]["lead_count"] == 0
    assert rep["expectations"]["lead_min"] is None
    assert rep["expectations"]["lead_max"] is None
    assert rep["expectations"]["lead_mean"] is None
    text = format_prospection_report(rep)
    assert "nearest due tick: none" in text
    assert "lead time (due - created): undefined" in text
    # Absent sidecars: defined none, rate/maxima undefined.
    assert rep["deferrals"]["present"] is False
    assert rep["predictions"]["window_rate"] is None
    assert rep["ema_expectations"]["max_count"] is None
    assert "no deferrals sidecar" in text
    assert "no prediction-errors sidecar" in text
    assert "no expectations sidecar" in text


def test_empty_levels_and_concerns_measured_empty():
    state = _state()
    state["endogenous"]["prospective_levels"] = {}
    state["engine"]["concerns"] = {}
    rep = _rep(state)
    assert rep["prospective_level_count"] == 0
    assert rep["concerns"] == {"total": 0, "prospective": 0}
    text = format_prospection_report(rep)
    assert "prospective levels: none — 0 measured" in text
    assert "concerns: 0 total, 0 prospective:-prefixed" in text


def test_present_empty_sidecars_measured_zeros():
    _write(cli.PREDICTION_ERRORS,
           {"records": [], "prediction_carrying_events": 0})
    _write(cli.DEFERRALS, {
        "buckets": {}, "items": {}, "releases": [], "decisions": []})
    _write(cli.EXPECTATIONS, {"entries": {}})
    rep = _rep()
    assert rep["predictions"]["present"] is True
    assert rep["predictions"]["window_rate"] is None
    assert rep["deferrals"] == {
        "present": True, "open_items": 0, "buckets": 0,
        "total_items": 0}
    assert rep["ema_expectations"] == {
        "present": True, "entries": 0, "max_count": None,
        "max_last_tick": None}
    text = format_prospection_report(rep)
    assert "trace rate: undefined" in text
    assert "EMA expectation entries: 0 measured" in text


def test_newline_key_escaped_injectively_dict_verbatim():
    state = _state()
    state["endogenous"]["prospective_levels"] = {
        "commitment:a\nb": 0.5,
        "commitment:a\\nb": 0.25,
    }
    rep = _rep(state)
    keys = [row["key"] for row in rep["prospective_levels"]]
    assert keys == ["commitment:a\nb", "commitment:a\\nb"]
    text = format_prospection_report(rep)
    assert "commitment:a\\nb: level 0.5000" in text
    assert "commitment:a\\\\nb: level 0.2500" in text
    assert "\r" not in text


# -- fitness 2: fresh store ---------------------------------------------------

def test_fresh_store_defined_empty_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _prospection_output()
    assert "prospection (tick 0) — read-only" in out
    assert "prospective levels: none — 0 measured" in out
    assert "concerns: 0 total, 0 prospective:-prefixed" in out
    assert "commitments: 0 open" in out
    assert "expectations: 0 pending" in out
    assert "pre-deadline resource allocation: not measured" in out
    assert not cli.PREDICTION_ERRORS.exists()
    assert not cli.DEFERRALS.exists()
    assert not cli.EXPECTATIONS.exists()
    assert _tree_snapshot(root) == before_tree


def test_cli_seeded_sidecars_exact_lines():
    _init_store(tick=200)
    _seed_sidecars()
    out = _prospection_output()
    assert "prospection (tick 200) — read-only" in out
    assert ("  deferral buckets: 2 open items across 2 buckets "
            "(4 total items)") in out
    assert ("  EMA expectation entries: 3 measured; max count 9, "
            "max last_tick 200") in out
    assert ("    trace rate (last 100 prediction-carrying events): "
            "3.0% (3 traces)") in out


# -- fitness 3: malformed ------------------------------------------------------

def _bad_states():
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-endogenous", lambda s: s.pop("endogenous"))
    case("missing-levels",
         lambda s: s["endogenous"].pop("prospective_levels"))
    case("levels-not-map",
         lambda s: s["endogenous"].update(prospective_levels=[]))
    case("level-bad-key", lambda s: s["endogenous"].update(
        prospective_levels={"fear": 0.5}))
    case("level-zero", lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": 0}))
    case("level-over-one", lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": 1.5}))
    case("level-nan", lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": float("nan")}))
    case("missing-concerns", lambda s: s["engine"].pop("concerns"))
    case("concern-key-mismatch", lambda s: s["engine"]["concerns"]
         ["fear"].update(key="dread"))
    case("concern-urgency-over", lambda s: s["engine"]["concerns"]
         ["fear"].update(urgency=2.0))
    case("concern-future-tick", lambda s: s["engine"]["concerns"]
         ["fear"].update(last_updated_tick=201))
    case("missing-commitments",
         lambda s: s["continuity"].pop("commitments"))
    case("commitment-unknown-status", lambda s: s["continuity"]
         ["commitments"]["c-soon"].update(status="pending"))
    case("commitment-id-mismatch", lambda s: s["continuity"]
         ["commitments"]["c-soon"].update(id="other"))
    case("commitment-future-created", lambda s: s["continuity"]
         ["commitments"]["c-soon"].update(created_tick=201))
    case("commitment-open-resolved", lambda s: s["continuity"]
         ["commitments"]["c-soon"].update(resolved_tick=150))
    case("commitment-kept-unresolved", lambda s: s["continuity"]
         ["commitments"]["c-kept"].update(resolved_tick=None))
    case("commitment-due-bool", lambda s: s["continuity"]
         ["commitments"]["c-soon"].update(due_tick=True))
    case("missing-expectations",
         lambda s: s["continuity"].pop("expectations"))
    case("expectation-unknown-status", lambda s: s["continuity"]
         ["expectations"]["e1"].update(status="open"))
    case("expectation-future-created", lambda s: s["continuity"]
         ["expectations"]["e1"].update(created_tick=201))
    case("expectation-pending-resolved", lambda s: s["continuity"]
         ["expectations"]["e1"].update(resolved_tick=150))
    case("expectation-error-incoherent", lambda s: s["continuity"]
         ["expectations"]["e2"].update(prediction_error=0.9))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    return cases


def test_malformed_state_raises_value_error():
    _seed_sidecars()
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def _bad_sidecars():
    """(path, text) malformed sidecar cases."""
    ema = _ema_fixture()
    deferrals = _deferrals_fixture()
    cases = [
        (cli.EXPECTATIONS, "{not json"),
        (cli.EXPECTATIONS, '{"entries": {}, "entries": {}}'),
        (cli.EXPECTATIONS, json.dumps({"entries": [], "extra": 1})),
        (cli.EXPECTATIONS, json.dumps({"entries": {
            "k|": {"ema": 2.0, "count": 1, "last_tick": 0}}})),
        (cli.EXPECTATIONS, json.dumps({"entries": {
            "k|": {"ema": 0.0, "count": 0, "last_tick": 0}}})),
        (cli.EXPECTATIONS, json.dumps({"entries": {
            "k|": {"ema": 0.0, "count": 1, "last_tick": 201}}})),
        (cli.EXPECTATIONS,
         '{"entries": {"k|": {"ema": NaN, "count": 1,'
         ' "last_tick": 0}}}'),
        (cli.DEFERRALS, "{not json"),
        (cli.DEFERRALS, '{"buckets": {}, "buckets": {},'
                        ' "items": {}, "releases": [],'
                        ' "decisions": []}'),
        (cli.DEFERRALS, json.dumps({"buckets": {}, "items": {}})),
        (cli.PREDICTION_ERRORS,
         '{"records": [], "records": [],'
         ' "prediction_carrying_events": 0}'),
        (cli.PREDICTION_ERRORS, "{not json"),
    ]
    bad_item = copy.deepcopy(deferrals)
    bad_item["items"]["p1"]["status"] = "parked"
    cases.append((cli.DEFERRALS, json.dumps(bad_item)))
    future_item = copy.deepcopy(deferrals)
    future_item["items"]["p1"]["deferred_tick"] = 201
    future_item["items"]["p1"]["revisit_tick"] = 210
    cases.append((cli.DEFERRALS, json.dumps(future_item)))
    extra_field = copy.deepcopy(deferrals)
    extra_field["items"]["p1"]["surprise"] = 1
    cases.append((cli.DEFERRALS, json.dumps(extra_field)))
    return cases


def test_malformed_sidecar_raises_value_error():
    for path, text in _bad_sidecars():
        _seed_sidecars()
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="malformed"):
            _rep()


def test_malformed_raises_before_any_cli_output(capsys):
    _init_store(tick=200)
    _seed_sidecars()
    capsys.readouterr()
    cli.EXPECTATIONS.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""


# -- fitness 4+5: read-only, dream, determinism --------------------------------

def test_readonly_sweep_byte_identical():
    _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)
    out1 = _prospection_output()
    out2 = _prospection_output()
    assert out1 == out2
    assert _payload_bytes() == before_payload
    assert _tree_snapshot(root) == before_tree
    assert not any(name.endswith(".tmp") for name in before_tree)
    assert _sidecar_bytes(root) == before_sidecars


def test_report_repeatable_and_order_independent():
    _seed_sidecars()
    rep1 = _rep()
    state = _state()
    for section in ("commitments", "expectations"):
        items = list(state["continuity"][section].items())
        state["continuity"][section] = dict(reversed(items))
    levels = list(state["endogenous"]["prospective_levels"].items())
    state["endogenous"]["prospective_levels"] = dict(reversed(levels))
    rep2 = _rep(state)
    assert rep1 == rep2
    assert format_prospection_report(rep1) == \
        format_prospection_report(rep2)


def test_dream_ticks_leave_report_untouched():
    subject = _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)

    def _rep_live():
        return prospection_report(
            cli._subject().inspect(),
            prediction_path=cli.PREDICTION_ERRORS,
            deferrals_path=cli.DEFERRALS,
            expectations_path=cli.EXPECTATIONS)

    before = _rep_live()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    assert _rep_live() == before


# -- fitness 6: CLI surface -----------------------------------------------------

def test_help_lists_prospection(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "prospection" in capsys.readouterr().out


def test_no_shadowing_cmd_prospection():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_prospection(") == 1
    assert src.count('add_parser("prospection"') == 1
