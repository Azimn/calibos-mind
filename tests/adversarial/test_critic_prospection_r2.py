"""Critic round 2 attacks on the prospection instrument (Domain 18).

Re-verifies round 1 fixes cold and attacks adjacent classes:
huge/negative in every other numeric field, writer-produced
extremes via real CLI paths, history shape variants, CLI
corrupt-section variants (no partial stdout, no masking of
non-malformed failures), lead-mean exactness at bounds.
Runs ONLY under pytest (conftest redirects all store paths to tmp).
No monkeypatch.undo() anywhere.
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.deferrals import default_bucket_config
from calibos_mind.prospection import (
    format_prospection_report,
    prospection_report,
)

HUGE = 10 ** 400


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


def _concern(key, tick=190):
    return {"key": key, "description": "d", "urgency": 0.5,
            "persistence": 0.985, "last_updated_tick": tick}


def _state():
    return {
        "engine": {"tick": 200,
                   "concerns": {"fear": _concern("fear")}},
        "endogenous": {"prospective_levels": {"commitment:c1": 0.5}},
        "continuity": {
            "commitments": {
                "c1": _commitment("c1", "kept", due=150, resolved=140)},
            "expectations": {
                "e1": _expectation("e1", "confirmed", 100, 150, 140)},
        },
    }


def _rep(state=None):
    return prospection_report(
        _state() if state is None else state,
        prediction_path=cli.PREDICTION_ERRORS,
        deferrals_path=cli.DEFERRALS,
        expectations_path=cli.EXPECTATIONS)


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _clear_sidecars():
    for p in (cli.PREDICTION_ERRORS, cli.DEFERRALS, cli.EXPECTATIONS):
        if p.exists():
            p.unlink()


_SENTINEL=object()
def _deferrals(history=_SENTINEL):
    return {
        "buckets": {"work": default_bucket_config("work")},
        "items": {"p1": {
            "prompt_id": "p1", "bucket": "work", "text": "later",
            "urgency": "low", "defer_count": 1, "priority": 0.5,
            "revisit_tick": 210, "status": "deferred",
            "deferred_tick": 190, "reminder_id": None,
            "history": [] if history is _SENTINEL else history}},
        "releases": [], "decisions": [],
    }


# -- round 1 re-verification, different values -------------------------------

def test_r1_huge_expectation_due_still_value_error():
    for due in (2 ** 64, HUGE, -1, -HUGE):
        state = _state()
        state["continuity"]["expectations"] = {
            "e1": _expectation("e1", "pending", 100, due)}
        with pytest.raises(ValueError, match="malformed"):
            _rep(state)


def test_r1_history_future_and_garbage_still_rejected():
    for history in ([{"tick": 201, "action": "deferred"}],
                    ["garbage"], [42], [None]):
        _clear_sidecars()
        _write(cli.DEFERRALS, _deferrals(history=history))
        with pytest.raises(ValueError, match="malformed"):
            _rep()


def test_huge_store_tick_rejected():
    """The store tick increments by one per tick; a tick beyond
    writer range (the sidecar scan's bit_length > 63 bound) is
    corruption, and accepting it is what lets huge created_ticks
    reach the lead-mean division."""
    state = _state()
    state["engine"]["tick"] = HUGE
    with pytest.raises(ValueError, match="malformed"):
        _rep(state)


# -- huge/negative in every other numeric field (payload) ---------------------

def test_payload_numeric_extremes_battery():
    def bad(mutate):
        state = _state()
        mutate(state)
        with pytest.raises(ValueError, match="malformed"):
            _rep(state)

    comm = lambda s: s["continuity"]["commitments"]["c1"]
    exp = lambda s: s["continuity"]["expectations"]["e1"]
    conc = lambda s: s["engine"]["concerns"]["fear"]
    for value in (HUGE, -HUGE, -1, 201, True, 100.0, "100"):
        bad(lambda s, v=value: comm(s).update(created_tick=v))
        bad(lambda s, v=value: exp(s).update(created_tick=v))
        bad(lambda s, v=value: conc(s).update(last_updated_tick=v))
    for value in (HUGE, -HUGE, -1, 201, True, 140.0):
        bad(lambda s, v=value: comm(s).update(resolved_tick=v))
        bad(lambda s, v=value: exp(s).update(resolved_tick=v))
    # resolved before created, both in [0, tick]
    bad(lambda s: comm(s).update(resolved_tick=99))
    bad(lambda s: exp(s).update(resolved_tick=99))
    for value in (HUGE, -HUGE, -0.1, 1.1, float("inf"), float("nan"),
                  True, "0.5"):
        bad(lambda s, v=value: s["endogenous"].update(
            prospective_levels={"commitment:c1": v}))
        bad(lambda s, v=value: conc(s).update(urgency=v))
        bad(lambda s, v=value: conc(s).update(persistence=v))
        bad(lambda s, v=value: comm(s).update(importance=v))
        bad(lambda s, v=value: exp(s).update(confidence=v))
    # level exactly 0 is writer-impossible (age >= 1 -> >= 1/12 > 0)
    bad(lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": 0}))
    bad(lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": -0.0}))
    for value in (HUGE, -HUGE, -0.1, 1.1, float("inf"), True):
        bad(lambda s, v=value: exp(s).update(prediction_error=v))
    for value in (-HUGE, -1, True, 200.0, "200", None):
        bad(lambda s, v=value: s["engine"].update(tick=v))


def test_huge_tick_with_huge_created_lead_no_overflow_leak():
    """Adjacent to the R1 fix: due is bounded, but created_tick is
    bounded only by the store tick, and the tick itself is
    unbounded. tick = created = 10**400 with a small due makes
    lead = due - created overflow the float mean. Spec: malformed
    -> ValueError, never a leaked OverflowError."""
    state = _state()
    state["engine"]["tick"] = HUGE
    state["engine"]["concerns"] = {}
    state["continuity"]["commitments"] = {}
    state["continuity"]["expectations"] = {
        "e1": _expectation("e1", "pending", HUGE, 5)}
    with pytest.raises(ValueError, match="malformed"):
        _rep(state)


def test_lead_mean_exact_at_writer_bound():
    """due = 2**63 - 1 passes the builder's writer-range bound.
    The mean of one lead must equal that lead and lie within
    [min, max]; a float mean rounds to 2**63, above max, and the
    printed mean disagrees with min/max by 1. Spec fitness: every
    reported number exact."""
    state = _state()
    state["continuity"]["expectations"] = {
        "e1": _expectation("e1", "pending", 0, 2 ** 63 - 1)}
    exp = _rep(state)["expectations"]
    assert exp["lead_min"] == exp["lead_max"] == 2 ** 63 - 1
    assert exp["lead_min"] <= exp["lead_mean"] <= exp["lead_max"]
    assert exp["lead_mean"] == 2 ** 63 - 1
    text = format_prospection_report(_rep(state))
    assert f"mean {2 ** 63 - 1}.00 ticks" in text


# -- huge/negative in sidecar numeric fields ----------------------------------

def test_ema_numeric_extremes_battery():
    def bad(rec):
        _clear_sidecars()
        _write(cli.EXPECTATIONS, {"entries": {"k|": rec}})
        with pytest.raises(ValueError, match="malformed"):
            _rep()

    base = {"ema": 0.0, "count": 1, "last_tick": 0}
    for field, values in (
            ("count", (0, -1, -HUGE, HUGE, True, 1.0, "1", None)),
            ("last_tick", (-1, -HUGE, HUGE, 201, True, 0.0, None)),
            ("ema", (HUGE, -HUGE, 1.1, -1.1, True, "0", None))):
        for value in values:
            bad({**base, field: value})
    # present-valid extremes at bounds still report exact maxima
    _clear_sidecars()
    _write(cli.EXPECTATIONS, {"entries": {
        "k|": {"ema": -1, "count": 1, "last_tick": 200}}})
    assert _rep()["ema_expectations"]["max_last_tick"] == 200


def test_prediction_numeric_extremes_battery():
    def bad(payload):
        _clear_sidecars()
        _write(cli.PREDICTION_ERRORS, payload)
        with pytest.raises(ValueError, match="malformed"):
            _rep()

    rec = {"tick": 10, "key": "k", "expected": 0.0, "actual": 0.5,
           "error": 0.5, "n": 1}
    for total in (-1, -HUGE, HUGE, True, 1.0, "1", None):
        bad({"prediction_carrying_events": total, "records": []})
    for field, values in (
            ("tick", (-1, -HUGE, HUGE, 201, True, 10.0, None)),
            ("n", (0, -1, -HUGE, HUGE, 2, True, 1.0, None)),
            ("expected", (HUGE, -HUGE, 1.1, -1.1, True, None)),
            ("actual", (HUGE, -HUGE, 1.1, -1.1, True, None)),
            ("error", (HUGE, -HUGE, -0.5, 0.0, True, None))):
        for value in values:
            bad({"prediction_carrying_events": 1,
                 "records": [{**rec, field: value}]})


def test_deferral_numeric_extremes_battery():
    def bad(mutate):
        _clear_sidecars()
        data = _deferrals()
        mutate(data)
        _write(cli.DEFERRALS, data)
        with pytest.raises(ValueError, match="malformed|corrupt"):
            _rep()

    item = lambda d: d["items"]["p1"]
    bucket = lambda d: d["buckets"]["work"]
    for value in (0, -1, -HUGE, HUGE, True, 1.0, None):
        bad(lambda d, v=value: item(d).update(defer_count=v))
    for value in (HUGE, -HUGE, -0.1, 1.1, True, None):
        bad(lambda d, v=value: item(d).update(priority=v))
        bad(lambda d, v=value: bucket(d).update(gate=v))
    for value in (-1, -HUGE, HUGE, True, 210.0, None):
        bad(lambda d, v=value: item(d).update(revisit_tick=v))
    for value in (-1, -HUGE, HUGE, 201, True, 190.0, None):
        bad(lambda d, v=value: item(d).update(deferred_tick=v))
    # revisit before deferred
    bad(lambda d: item(d).update(revisit_tick=189))
    for value in (-1, -HUGE, HUGE, True, 0.0, None):
        bad(lambda d, v=value: bucket(d).update(forgotten=v))
        bad(lambda d, v=value: bucket(d).update(
            escalation_threshold=v))
    for value in (-1, -HUGE, HUGE, True, None):
        bad(lambda d, v=value: d.update(releases=[{
            "prompt_id": "p0", "bucket": "work", "tick": v,
            "reason": "r", "reminder_id": None}]))
        bad(lambda d, v=value: d.update(decisions=[{
            "tick": v, "action": "add", "bucket": "work",
            "detail": "d", "reason": "r"}]))
    # release/decision ticks in the future (writer-impossible)
    bad(lambda d: d.update(releases=[{
        "prompt_id": "p0", "bucket": "work", "tick": 201,
        "reason": "r", "reminder_id": None}]))


# -- history shape variants -----------------------------------------------------

def test_history_shape_variants_rejected():
    variants = [
        [{"tick": 190, "action": "deferred", "extra": 1}],
        [{"tick": 190, "action": "answered", "note": 42}],
        [{"tick": 190, "action": "answered", "note": ""}],
        [{"tick": 190, "action": "answered", "note": None}],
        [{"tick": 190, "action": "answered", "note": ["x"]}],
        [{"tick": 190, "action": ""}],
        [{"tick": 190, "action": None}],
        [{"tick": 190, "action": 42}],
        [{"tick": True, "action": "deferred"}],
        [{"tick": 190.0, "action": "deferred"}],
        [{"tick": "190", "action": "deferred"}],
        [{"tick": -1, "action": "deferred"}],
        [{"tick": HUGE, "action": "deferred"}],
        [{"action": "deferred"}],
        [{"tick": 190}],
        [[]],
        [{"tick": 190, "action": "deferred"},
         {"tick": 99999, "action": "answered"}],
    ]
    for history in variants:
        _clear_sidecars()
        _write(cli.DEFERRALS, _deferrals(history=history))
        with pytest.raises(ValueError, match="malformed|corrupt"):
            _rep()
    # history itself wrong-typed
    for history in ({"tick": 190}, "deferred", 42, None):
        _clear_sidecars()
        _write(cli.DEFERRALS, _deferrals(history=history))
        with pytest.raises(ValueError, match="malformed|corrupt"):
            _rep()


def test_history_writer_shapes_accepted():
    # settle(note=" ") is writer-producible (truthy note); a
    # whitespace note must not be over-rejected.
    _clear_sidecars()
    _write(cli.DEFERRALS, _deferrals(history=[
        {"tick": 190, "action": "deferred (#1), revisit tick 210"},
        {"tick": 195, "action": "answered", "note": " "}]))
    assert _rep()["deferrals"]["open_items"] == 1


# -- writer-produced extremes via real CLI paths --------------------------------

def test_writer_intend_huge_and_negative_due_then_report(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    assert cli.cmd_intend(argparse.Namespace(
        description="far future", due=HUGE, importance=0.5)) == 0
    assert cli.cmd_intend(argparse.Namespace(
        description="long late", due=-HUGE, importance=0.5)) == 0
    capsys.readouterr()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_prospection(argparse.Namespace()) == 0
    out = buf.getvalue()
    assert "2 open" in out
    assert "1 due-soon" in out  # only the negative-huge one
    assert f"nearest due tick {-HUGE}" in out


def test_writer_intend_zero_due_then_report(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    assert cli.cmd_intend(argparse.Namespace(
        description="due now", due=0, importance=0.5)) == 0
    capsys.readouterr()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_prospection(argparse.Namespace()) == 0
    assert "1 due-soon" in buf.getvalue()
    assert "nearest due tick 0" in buf.getvalue()


# -- CLI corrupt-section variants ------------------------------------------------

def _find_parent(node, key, path=()):
    """Path to the dict that directly contains `key`, or None."""
    if isinstance(node, dict):
        if key in node:
            return path
        for k, v in node.items():
            hit = _find_parent(v, key, path + (k,))
            if hit is not None:
                return hit
    elif isinstance(node, list):
        for i, v in enumerate(node):
            hit = _find_parent(v, key, path + (i,))
            if hit is not None:
                return hit
    return None


def _corrupt_payload(key, value):
    with closing(sqlite3.connect(str(cli.DB))) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        path = _find_parent(payload, key)
        assert path is not None, (
            f"no {key!r} in payload top keys {sorted(payload)}")
        node = payload
        for step in path:
            node = node[step]
        node[key] = value
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


@pytest.mark.parametrize("key", [
    "commitments", "expectations", "concerns", "prospective_levels",
    "continuity", "endogenous", "engine",
])
@pytest.mark.parametrize("value", [[], "corrupt", 42, None, True])
def test_cli_corrupt_section_value_error_no_partial(capsys, key, value):
    """Every payload section the report reads, corrupted to a
    wrong type: ValueError (chained if converted), zero stdout.
    A section silently coerced to empty (quiet zero) or a leaked
    AttributeError/TypeError/KeyError/IndexError/OverflowError
    fails here."""
    cli.cmd_init(argparse.Namespace(force=True))
    capsys.readouterr()
    _corrupt_payload(key, value)
    with pytest.raises(ValueError) as excinfo:
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""
    # converted errors keep their cause; native ValueErrors are fine
    if "payload failed to load" in str(excinfo.value):
        assert excinfo.value.__cause__ is not None


def test_cli_conversion_does_not_mask_io_failure(capsys, monkeypatch):
    """The AttributeError/TypeError/KeyError conversion is scoped
    to malformed payloads: an I/O-class failure (DB path is a
    directory) must propagate as itself, not as 'malformed store',
    and print nothing."""
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    monkeypatch.setattr(cli, "DB", Path(cli.DB).parent)
    with pytest.raises(Exception) as excinfo:
        cli.cmd_prospection(argparse.Namespace())
    assert not isinstance(excinfo.value, ValueError), (
        f"I/O failure masked as {excinfo.value!r}")
    assert capsys.readouterr().out == ""


def test_cli_malformed_sidecar_no_partial_stdout(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    cli.DEFERRALS.write_text(
        json.dumps(_deferrals(history=[{"tick": 99999,
                                         "action": "x"}])),
        encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("key", [
    "commitments", "expectations", "concerns", "prospective_levels",
    "continuity", "endogenous", "engine",
])
@pytest.mark.parametrize("value", [{}, False, 0, ""])
def test_cli_falsy_section_not_quiet_zero(capsys, key, value):
    """Falsy corruptions are the classic `or {}` silent-default
    trap: an empty/falsy section the writers never emit must
    raise ValueError with no stdout, never print measured zeros.
    ({} for a leaf map is writer shape and excluded below.)"""
    if value == {} and key in ("commitments", "expectations",
                               "concerns", "prospective_levels"):
        pytest.skip("empty leaf map is writer shape")
    cli.cmd_init(argparse.Namespace(force=True))
    capsys.readouterr()
    _corrupt_payload(key, value)
    with pytest.raises(ValueError):
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("key", [
    "commitments", "expectations", "concerns", "prospective_levels",
    "continuity", "endogenous", "engine",
])
def test_cli_missing_section_not_quiet_zero(capsys, key):
    """Spec: missing sections -> ValueError before any line. A
    loader default that rebuilds a deleted section as empty and
    prints measured zeros is a quiet zero."""
    cli.cmd_init(argparse.Namespace(force=True))
    capsys.readouterr()
    with closing(sqlite3.connect(str(cli.DB))) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        path = _find_parent(payload, key)
        assert path is not None
        node = payload
        for step in path:
            node = node[step]
        del node[key]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    with pytest.raises(ValueError):
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""
