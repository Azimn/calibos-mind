"""Critic round 1 attacks on the prospection instrument (Domain 18).

Spec: goals hidden_files/prospection-spec-2026-12-16.md
Runs ONLY under pytest (conftest redirects all store paths to tmp).
No monkeypatch.undo() anywhere.
"""
from __future__ import annotations

import argparse
import copy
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
        "engine": {"tick": 200, "concerns": {}},
        "endogenous": {"prospective_levels": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _rep(state=None):
    return prospection_report(
        _state() if state is None else state,
        prediction_path=cli.PREDICTION_ERRORS,
        deferrals_path=cli.DEFERRALS,
        expectations_path=cli.EXPECTATIONS)


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _deferrals(history=None):
    return {
        "buckets": {"work": default_bucket_config("work")},
        "items": {"p1": {
            "prompt_id": "p1", "bucket": "work", "text": "later",
            "urgency": "low", "defer_count": 1, "priority": 0.5,
            "revisit_tick": 210, "status": "deferred",
            "deferred_tick": 190, "reminder_id": None,
            "history": [] if history is None else history}},
        "releases": [], "decisions": [],
    }


# -- numbers: boundaries the builder fixture does not pin -------------------

def test_due_soon_and_nearest_boundaries():
    state = _state()
    state["continuity"]["commitments"] = {
        # due == tick: due-soon (window has no lower bound).
        "a": _commitment("a", "open", due=200),
        # overdue inside the window: never due-soon.
        "b": _commitment("b", "overdue", due=201),
        # kept with the earliest due of all: nearest ignores closed.
        "c": _commitment("c", "kept", due=120, resolved=130),
    }
    rep = _rep(state)
    assert rep["commitments"]["due_soon"] == 1
    assert rep["commitments"]["nearest_due_tick"] == 200
    assert rep["commitments"]["open"] == 2


def test_nearest_undefined_when_only_closed_carry_due():
    state = _state()
    state["continuity"]["commitments"] = {
        "c": _commitment("c", "kept", due=120, resolved=130),
        "o": _commitment("o", "open", due=None),
    }
    rep = _rep(state)
    assert rep["commitments"]["nearest_due_tick"] is None
    assert "nearest due tick: none" in format_prospection_report(rep)


def test_lead_negative_and_resolved_exactly_at_due():
    state = _state()
    state["continuity"]["expectations"] = {
        # due before created: lead -20, still a due-carrying row;
        # resolved at creation is already after that due.
        "e1": _expectation("e1", "confirmed", 100, 80, 100),
        # resolved == due is NOT resolved-after-due (strict >).
        "e2": _expectation("e2", "confirmed", 100, 150, 150),
        # resolved due+1 counts.
        "e3": _expectation("e3", "violated", 100, 150, 151),
    }
    exp = _rep(state)["expectations"]
    assert exp["lead_count"] == 3
    assert exp["lead_min"] == -20
    assert exp["lead_max"] == 50
    assert exp["lead_mean"] == pytest.approx(80 / 3)
    assert exp["resolved_after_due"] == 2  # e1 and e3, not e2


def test_prospective_prefix_exactness():
    state = _state()
    state["engine"]["concerns"] = {
        k: _concern(k) for k in (
            "prospective:", "prospective:commitment:c1",
            "prospective", "xprospective:y", "Prospective:y",
            "prospectivex:y")}
    assert _rep(state)["concerns"] == {"total": 6, "prospective": 2}


def test_prediction_window_ordinal_boundary():
    # total 120, window = last 100 ordinals n > 20: n=20 out, n=21 in.
    rec = lambda tick, n: {"tick": tick, "key": "k", "expected": 0.0,
                           "actual": 0.5, "error": 0.5, "n": n}
    _write(cli.PREDICTION_ERRORS, {
        "prediction_carrying_events": 120,
        "records": [rec(10, 20), rec(20, 21), rec(30, 120)]})
    pred = _rep()["predictions"]
    assert pred["traces"] == 3
    assert pred["window_traces"] == 2
    assert pred["window_rate"] == pytest.approx(0.02)


# -- escaping: one line, injective, encodable --------------------------------

def test_escaping_all_line_boundaries_injective():
    keys = ["commitment:a\rb", "commitment:a\\rb",
            "commitment:a\x0bb", "commitment:a\\x0bb",
            "commitment:a\u2028b", "commitment:a\ud800b",
            "commitment:a\\ud800b"]
    state = _state()
    state["endogenous"]["prospective_levels"] = {
        k: 0.5 for k in keys}
    text = format_prospection_report(_rep(state))
    text.encode("utf-8")  # lone surrogate must not leak raw
    level_lines = [ln for ln in text.split("\n")
                   if ln.startswith("    commitment:")]
    assert len(level_lines) == len(keys)
    assert len(set(level_lines)) == len(keys)  # injective
    assert not any(ch in text for ch in "\r\x0b\u2028")


# -- malformed battery --------------------------------------------------------

def test_malformed_nested_duplicate_keys_and_nonfinite():
    cases = [
        (cli.EXPECTATIONS,
         '{"entries": {"k|": {"ema": 0.0, "ema": 0.1,'
         ' "count": 1, "last_tick": 0}}}'),
        (cli.EXPECTATIONS,
         '{"entries": {"k|": {"ema": 1e999, "count": 1,'
         ' "last_tick": 0}}}'),
        (cli.PREDICTION_ERRORS,
         '{"records": [{"tick": 1, "tick": 2, "key": "k",'
         ' "expected": 0.0, "actual": 0.5, "error": 0.5, "n": 1}],'
         ' "prediction_carrying_events": 1}'),
        (cli.DEFERRALS,
         '{"buckets": {}, "items": {}, "releases": [],'
         ' "decisions": [], "decisions": []}'),
    ]
    for path, text in cases:
        for p in (cli.PREDICTION_ERRORS, cli.DEFERRALS,
                  cli.EXPECTATIONS):
            if p.exists():
                p.unlink()
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="malformed"):
            _rep()


def test_status_incoherence_battery():
    def bad(mutate):
        state = _state()
        state["continuity"]["expectations"] = {
            "e1": _expectation("e1", "expired", 100, 150, 160)}
        state["continuity"]["commitments"] = {
            "c1": _commitment("c1", "overdue", due=150)}
        mutate(state)
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)

    bad(lambda s: s["continuity"]["expectations"]["e1"].update(
        outcome="gone"))                       # expired carries outcome
    bad(lambda s: s["continuity"]["expectations"]["e1"].update(
        prediction_error=0.4))                 # expired error != conf
    bad(lambda s: s["continuity"]["expectations"]["e1"].update(
        status="violated", outcome="absent",
        prediction_error=0.4))                 # violated error != conf
    bad(lambda s: s["continuity"]["commitments"]["c1"].update(
        outcome="done", resolved_tick=160))    # overdue resolved
    bad(lambda s: s["continuity"]["commitments"]["c1"].update(
        status="kept", outcome=None,
        resolved_tick=160))                    # kept, no outcome
    bad(lambda s: s["continuity"]["commitments"]["c1"].update(
        status="kept", outcome="done",
        resolved_tick=201))                    # resolved in future
    bad(lambda s: s["continuity"]["commitments"]["c1"].update(
        evidence_ids=["x", "x"]))              # duplicate evidence
    bad(lambda s: s["endogenous"].update(
        prospective_levels={"commitment:c1": float("inf")}))


def test_future_ticks_in_sidecar_logs():
    data = _deferrals()
    data["releases"] = [{"prompt_id": "p0", "bucket": "work",
                         "tick": 201, "reason": "r",
                         "reminder_id": None}]
    _write(cli.DEFERRALS, data)
    with pytest.raises(ValueError, match="malformed"):
        _rep()
    data = _deferrals()
    data["decisions"] = [{"tick": 201, "action": "add",
                          "bucket": "work", "detail": "d",
                          "reason": "r"}]
    _write(cli.DEFERRALS, data)
    with pytest.raises(ValueError, match="malformed"):
        _rep()
    _write(cli.DEFERRALS, _deferrals())
    _write(cli.PREDICTION_ERRORS, {
        "prediction_carrying_events": 1,
        "records": [{"tick": 201, "key": "k", "expected": 0.0,
                     "actual": 0.5, "error": 0.5, "n": 1}]})
    with pytest.raises(ValueError, match="malformed"):
        _rep()


# -- suspected defects ---------------------------------------------------------

def test_huge_expectation_due_is_value_error_not_overflow():
    """Spec: huge -> ValueError before any line; never a leaked
    OverflowError from lead_mean = sum(leads)/len(leads)."""
    state = _state()
    state["continuity"]["expectations"] = {
        "e1": _expectation("e1", "pending", 100, 10 ** 400)}
    with pytest.raises(ValueError, match="malformed"):
        _rep(state)


def test_writer_produced_negative_due_commitment_not_rejected(capsys):
    """`mind intend --due -99999` is accepted by the writer (argparse
    int, no refusal) and stores due_tick = tick - 99999 < 0. A report
    instrument must not reject state its own writer produced."""
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    rc = cli.cmd_intend(argparse.Namespace(
        description="already late", due=-99999, importance=0.5))
    assert rc == 0
    capsys.readouterr()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_prospection(argparse.Namespace()) == 0
    assert "1 open" in buf.getvalue()
    assert "1 due-soon" in buf.getvalue()


def test_deferral_history_future_and_garbage_rejected():
    """Writer history entries are {tick, action[, note]} with
    tick <= now. A future-tick or non-object history entry is
    malformed sidecar input, not a quiet pass."""
    _write(cli.DEFERRALS, _deferrals(
        history=[{"tick": 99999, "action": "deferred"}]))
    with pytest.raises(ValueError, match="malformed"):
        _rep()
    _write(cli.DEFERRALS, _deferrals(history=["garbage", 42]))
    with pytest.raises(ValueError, match="malformed"):
        _rep()


def test_cli_corrupt_payload_section_value_error_no_partial(capsys):
    """Malformed payload section through the CLI: ValueError, and
    nothing on stdout (no partial report)."""
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()
    with closing(sqlite3.connect(str(cli.DB))) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])

        def find(node, path=()):
            if isinstance(node, dict):
                if "commitments" in node and "expectations" in node:
                    return path
                for k, v in node.items():
                    hit = find(v, path + (k,))
                    if hit is not None:
                        return hit
            return None

        path = find(payload)
        assert path is not None, f"no continuity node in {list(payload)}"
        node = payload
        for k in path:
            node = node[k]
        node["commitments"] = []
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    with pytest.raises(ValueError):
        cli.cmd_prospection(argparse.Namespace())
    assert capsys.readouterr().out == ""


# -- read-only / determinism / dream (genome) ----------------------------------

def test_readonly_and_determinism_own_snapshot():
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        subject.engine.state.tick = 200
    _write(cli.DEFERRALS, _deferrals())
    _write(cli.EXPECTATIONS,
           {"entries": {"k|": {"ema": 0.1, "count": 2,
                               "last_tick": 0}}})
    root = Path(cli.DB).parent
    snap = {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "mind.db"}
    outs = []
    for _ in range(2):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert cli.cmd_prospection(argparse.Namespace()) == 0
        outs.append(buf.getvalue())
    assert outs[0] == outs[1]
    after = {str(p.relative_to(root)): p.read_bytes()
             for p in sorted(root.rglob("*"))
             if p.is_file() and p.name != "mind.db"}
    assert after == snap
    assert not any(name.endswith(".tmp") for name in after)


def test_dream_isolation_seeded():
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        subject.engine.state.tick = 200
        subject.continuity.create_commitment(
            "self", "later thing", tick=100, due_tick=190)
    _write(cli.DEFERRALS, _deferrals())

    def live():
        return prospection_report(
            cli._subject().inspect(),
            prediction_path=cli.PREDICTION_ERRORS,
            deferrals_path=cli.DEFERRALS,
            expectations_path=cli.EXPECTATIONS)

    before = live()
    assert before["commitments"]["open"] == 1
    subject.dream_tick()
    subject.dream_tick()
    assert live() == before
