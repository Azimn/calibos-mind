"""Tests for the learning report instrument (Domain 15, Learning).

Spec: research/specs/spec-learning-report-2026-12-13.md
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/learning.py — a read-only report
aggregating existing learning signals with Article 15's distinction
as the headline: parameter-like (formed habits, learned vs authored
preferences, narrative claims with confidence/staleness/at-floor)
vs memory-assisted (grown vs authored records with salience share
R via the drift computation, expectation outcomes), plus
prediction-error traces and their rate over the last 100
prediction-carrying events. It installs no learning mechanism and
never presents a count as evidence of felt learning.

Fitness functions under test:
  1. Seeded store with known formed habits (one >= 0.65, one
     below), known learned/authored preferences, known narrative
     claims (one at floor stale exactly N, one informative), known
     expectation outcomes, known prediction traces -> every
     reported number exact, R hand-computed from known weights.
  2. Fresh store -> defined output (zeros/undefined labelled,
     never quiet collapse), no sidecar minted; present-but-empty
     prediction sidecar reports measured zeros, distinct from
     absent; zero traces over observed events is a real 0 rate.
  3. Missing workspace/records (and sibling sections) -> ValueError
     before any report line, no partial CLI output.
  4. Malformed inputs (non-dict claim, non-finite confidence,
     wrong-typed habit strength, malformed prediction sidecar,
     and siblings) -> ValueError, no partial report, no
     non-ValueError leak.
  5. Read-only: payload content byte-identical, every sidecar
     byte-identical, no file created/modified under the store
     tree, no .tmp shadow.
  6. Dream ticks leave every report input outside the dream's
     remit unchanged (grown records may legitimately increase);
     determinism byte-identical text.
  7. --help lists learning; exactly one cmd_learning definition
     and one parser registration (shadowing genome item).
  8. Full suite green (run separately).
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
from digital_subject.continuity import Expectation
from digital_subject.models import Action, Habit, NarrativeClaim, Preference
from calibos_mind.learning import format_learning_report, learning_report


# -- fixtures ---------------------------------------------------------------

class _Weights:
    """Salience tracker stand-in with known per-record weights, so R
    is hand-computable: weights a1=1, a2=3 (authored), g1=2, g2=4,
    g3=6 (grown); floor 1 shifts them to authored 0+2=2, grown
    1+3+5=9, so R = 9/11."""

    WEIGHTS = {"a1": 1.0, "a2": 3.0, "g1": 2.0, "g2": 4.0, "g3": 6.0}

    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return self.WEIGHTS[rid]


def _state():
    """Seeded inspect() snapshot at tick 200 with known everything.

    Builder r2 fixture correction: completed to the writer shape
    (inspect() asdict) — habit cooldown/last_used_tick, preference
    target/valence/confidence/updated_tick, claim
    evidence_memory_ids, expectation writer fields with status
    coherence. Assertions unchanged."""
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "curious_question": {
                    "key": "curious_question", "trigger": "curiosity",
                    "action": "explore", "strength": 0.72,
                    "cooldown": 0, "last_used_tick": -10000},
                "formed:curiosity:explore": {
                    "key": "formed:curiosity:explore",
                    "trigger": "curiosity", "action": "explore",
                    "strength": 0.70, "cooldown": 2,
                    "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.50, "cooldown": 2,
                    "last_used_tick": -10000},
            },
            "preferences": {
                "seed:tea": {"key": "seed:tea", "target": "tea",
                             "valence": 0.4, "confidence": 0.5,
                             "learned": False, "updated_tick": 0},
                "learned:garden": {"key": "learned:garden",
                                   "target": "garden",
                                   "valence": 0.4, "confidence": 0.5,
                                   "learned": True,
                                   "updated_tick": 120},
                "learned:rain": {"key": "learned:rain",
                                 "target": "rain", "valence": -0.2,
                                 "confidence": 0.5, "learned": True,
                                 "updated_tick": 130},
            },
            "narrative": {
                "pattern:loneliness": {
                    "key": "pattern:loneliness",
                    "proposition": "I am often lonely.",
                    "confidence": 0.501, "valence": 0.3,
                    "evidence_memory_ids": ["m1"],
                    "updated_tick": 150},
                "pattern:curiosity": {
                    "key": "pattern:curiosity",
                    "proposition": "I seek out new things.",
                    "confidence": 0.59, "valence": 0.4,
                    "evidence_memory_ids": ["m2"],
                    "updated_tick": 190},
            },
            "concerns": {},
            "unresolved": [],
        },
        "continuity": {
            "commitments": {},
            "expectations": {
                "e1": {"id": "e1", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "confirmed", "outcome": "came",
                       "prediction_error": 0.4,
                       "resolved_tick": 140},
                "e2": {"id": "e2", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "confirmed", "outcome": "came",
                       "prediction_error": 0.4,
                       "resolved_tick": 140},
                "e3": {"id": "e3", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "violated", "outcome": "absent",
                       "prediction_error": 0.6,
                       "resolved_tick": 140},
                "e4": {"id": "e4", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "expired", "outcome": None,
                       "prediction_error": 0.6,
                       "resolved_tick": 140},
                "e5": {"id": "e5", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "pending", "outcome": None,
                       "prediction_error": None,
                       "resolved_tick": None},
                "e6": {"id": "e6", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "pending", "outcome": None,
                       "prediction_error": None,
                       "resolved_tick": None},
                "e7": {"id": "e7", "proposition": "reply comes",
                       "created_tick": 100, "due_tick": 260,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "pending", "outcome": None,
                       "prediction_error": None,
                       "resolved_tick": None},
            },
        },
        "workspace": {"records": [
            {"id": "a1", "tick": 0, "generated_by": "cartridge"},
            {"id": "a2", "tick": 0, "generated_by": "cartridge"},
            {"id": "g1", "tick": 10, "generated_by": "cognition"},
            {"id": "g2", "tick": 20, "generated_by": "cognition"},
            {"id": "g3", "tick": 30, "generated_by": "cognition"},
        ]},
        "trace": [],
    }


def _prediction_fixture():
    """120 prediction-carrying events, 4 traces at ordinals
    5/30/119/120: the last-100 window (n > 20) holds 3, rate 3%."""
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


def _rep(state=None):
    return learning_report(
        _state() if state is None else state, _Weights(),
        prediction_path=cli.PREDICTION_ERRORS)


def _init_store(tick=None):
    """Fresh synthetic store via the CLI (paths already redirected
    by the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _learning_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_learning(argparse.Namespace())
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


# -- fitness 1: seeded store, every number exact ------------------------------

def test_seeded_store_every_number_exact():
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    rep = _rep()
    assert rep["tick"] == 200
    # Parameter-like: formed habits (authored curious_question is
    # not learning evidence and never counted).
    assert rep["formed_habit_count"] == 2
    assert rep["formed_at_or_above_bypass"] == 1
    assert rep["formed_max_strength"] == 0.70
    assert [(r["key"], r["strength"], r["at_or_above_bypass"])
            for r in rep["formed_habits"]] == [
        ("formed:curiosity:explore", 0.70, True),
        ("formed:loneliness:seek_contact", 0.50, False),
    ]
    assert rep["preferences"] == {"learned": 2, "authored": 1}
    # Narrative claims: 0.501 is at floor (motivation's rule),
    # stale exactly 200-150=50; 0.59 informative, stale 10.
    assert rep["claims_at_floor"] == 1
    assert rep["claims_informative"] == 1
    by_key = {c["key"]: c for c in rep["claims"]}
    floor = by_key["pattern:loneliness"]
    assert floor["confidence"] == 0.501
    assert floor["staleness"] == 50
    assert floor["at_floor"] is True
    informative = by_key["pattern:curiosity"]
    assert informative["confidence"] == 0.59
    assert informative["staleness"] == 10
    assert informative["at_floor"] is False
    # Memory-assisted: grown/authored counts and hand-computed R.
    assert rep["records"]["grown"] == 3
    assert rep["records"]["authored"] == 2
    assert rep["records"]["total"] == 5
    assert rep["records"]["R"] == pytest.approx(9 / 11)
    assert rep["records"]["grown_salience"] == pytest.approx(9.0)
    assert rep["records"]["authored_salience"] == pytest.approx(2.0)
    assert rep["expectations"] == {
        "pending": 3, "confirmed": 2, "violated": 1, "expired": 1,
        "total": 7}
    # Prediction-error: 120 events, 4 traces, last-100 rate 3%.
    pred = rep["predictions"]
    assert pred["present"] is True
    assert pred["prediction_carrying_events"] == 120
    assert pred["traces"] == 4
    assert pred["window"] == 100
    assert pred["window_traces"] == 3
    assert pred["window_rate"] == pytest.approx(0.03)

    text = format_learning_report(rep)
    assert "learning (tick 200) — read-only" in text
    assert ("distinction (Article 15): parameter-like = formed "
            "habits, preferences, narrative claims; "
            "memory-assisted = grown-record salience share and "
            "expectation outcomes") in text
    assert "  parameter-like change:" in text
    assert ("    formed habits: 2 total, 1 at/above bypass "
            "threshold 0.65, max strength 0.7000") in text
    assert ("      formed:curiosity:explore: strength 0.7000 "
            "(at/above bypass)") in text
    assert ("      formed:loneliness:seek_contact: strength 0.5000"
            in text)
    assert "curious_question" not in text
    assert "    preferences: 2 learned, 1 authored" in text
    assert ("    narrative claims: 2 total, 1 at floor, "
            "1 informative") in text
    assert ("pattern:loneliness \"I am often lonely.\" confidence "
            "0.501, stale 50 ticks — at floor / uninformative, not "
            "evidence of informative learning") in text
    assert ("pattern:curiosity \"I seek out new things.\" "
            "confidence 0.59, stale 10 ticks — informative") in text
    assert "  memory-assisted change:" in text
    assert ("    records: 3 grown, 2 authored, 5 total; grown "
            "salience share R = 0.818") in text
    assert ("    expectations: 2 confirmed, 1 violated, 1 expired, "
            "3 pending (7 total)") in text
    assert "  prediction-error learning:" in text
    assert ("    prediction-carrying events: 120; suprathreshold "
            "traces: 4") in text
    assert ("    trace rate (last 100 prediction-carrying events): "
            "3.0% (3 traces)") in text
    assert "not evidence of felt learning" in text


def test_bypass_and_floor_boundaries_exact():
    """Strength exactly 0.65 is at/above bypass; 0.649 is below.
    Confidence 0.5011 is informative (floor boundary exclusive
    past 0.501)."""
    state = _state()
    state["engine"]["habits"]["formed:curiosity:explore"][
        "strength"] = 0.65
    state["engine"]["habits"]["formed:loneliness:seek_contact"][
        "strength"] = 0.649
    state["engine"]["narrative"]["pattern:loneliness"][
        "confidence"] = 0.5011
    rep = _rep(state)
    assert rep["formed_at_or_above_bypass"] == 1
    assert rep["formed_max_strength"] == 0.65
    assert rep["claims_at_floor"] == 0
    assert rep["claims_informative"] == 2


def test_cli_seeded_store_reports_exact_numbers():
    subject = _init_store(tick=200)
    baseline_prefs = subject.inspect()["engine"]["preferences"]
    base_learned = sum(1 for p in baseline_prefs.values()
                       if p["learned"])
    base_authored = len(baseline_prefs) - base_learned
    with subject._transaction():
        st = subject.engine.state
        st.habits["formed:curiosity:explore"] = Habit(
            "formed:curiosity:explore", "curiosity", Action.EXPLORE,
            0.70)
        st.habits["formed:loneliness:seek_contact"] = Habit(
            "formed:loneliness:seek_contact", "loneliness",
            Action.SEEK_CONTACT, 0.50)
        st.preferences["learned:garden"] = Preference(
            "learned:garden", "garden", 0.4, 0.5, True, 3)
        st.preferences["learned:rain"] = Preference(
            "learned:rain", "rain", 0.4, 0.5, True, 3)
        # Builder r2 fixture correction: writer-complete evidence
        # and expectation coherence; assertions unchanged.
        st.narrative["pattern:loneliness"] = NarrativeClaim(
            "pattern:loneliness", "I am often lonely.", 0.501, 0.3,
            ("m1",), 150)
        st.narrative["pattern:curiosity"] = NarrativeClaim(
            "pattern:curiosity", "I seek out new things.", 0.59, 0.4,
            ("m2",), 190)
        for i, status in enumerate(
                ["confirmed", "confirmed", "violated", "expired",
                 "pending", "pending", "pending"]):
            coherent = {
                "confirmed": ("came", 0.5, 10),
                "violated": ("absent", 0.5, 10),
                "expired": (None, 0.5, 10),
                "pending": (None, None, None)}[status]
            subject.continuity.state.expectations[f"e{i}"] = \
                Expectation(f"e{i}", "something", 0, None, 0.5,
                            status=status, outcome=coherent[0],
                            prediction_error=coherent[1],
                            resolved_tick=coherent[2])
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    out = _learning_output()
    assert "learning (tick 200) — read-only" in out
    assert ("    formed habits: 2 total, 1 at/above bypass "
            "threshold 0.65, max strength 0.7000") in out
    assert (f"    preferences: {base_learned + 2} learned, "
            f"{base_authored} authored") in out
    assert "stale 50 ticks — at floor / uninformative" in out
    assert "stale 10 ticks — informative" in out
    assert ("    expectations: 2 confirmed, 1 violated, 1 expired, "
            "3 pending (7 total)") in out
    assert ("    trace rate (last 100 prediction-carrying events): "
            "3.0% (3 traces)") in out


# -- fitness 2: fresh / absent / present-empty --------------------------------

def test_fresh_store_defined_empty_output_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _learning_output()
    assert "learning (tick 0) — read-only" in out
    assert "distinction (Article 15): parameter-like" in out
    assert ("    formed habits: none — 0 total, 0 at/above bypass "
            "threshold 0.65, max strength undefined — no formed "
            "habits") in out
    assert "    preferences:" in out
    assert ("    narrative claims: none — 0 total, 0 at floor, "
            "0 informative") in out
    assert "    records:" in out
    assert ("    expectations: 0 confirmed, 0 violated, 0 expired, "
            "0 pending (0 total)") in out
    assert ("    none — no prediction-errors sidecar; trace rate "
            "undefined") in out
    assert not cli.PREDICTION_ERRORS.exists()
    assert _tree_snapshot(root) == before_tree, \
        "the report minted a file on a fresh store"


def test_empty_state_dict_defined_zeros_and_undefined_r():
    state = _state()
    state["engine"]["habits"] = {}
    state["engine"]["preferences"] = {}
    state["engine"]["narrative"] = {}
    state["continuity"]["expectations"] = {}
    state["workspace"]["records"] = []
    rep = _rep(state)
    assert rep["formed_habit_count"] == 0
    assert rep["formed_max_strength"] is None
    assert rep["preferences"] == {"learned": 0, "authored": 0}
    assert rep["claims"] == []
    assert rep["records"] == {
        "grown": 0, "authored": 0, "total": 0, "R": None,
        "grown_salience": 0.0, "authored_salience": 0.0}
    assert rep["predictions"]["present"] is False
    assert rep["predictions"]["window_rate"] is None
    text = format_learning_report(rep)
    assert "grown salience share R: undefined" in text
    assert "R = 0.000" not in text


def test_present_empty_prediction_sidecar_measured_zeros():
    _write(cli.PREDICTION_ERRORS,
           {"records": [], "prediction_carrying_events": 0})
    rep = _rep()
    pred = rep["predictions"]
    assert pred["present"] is True
    assert pred["prediction_carrying_events"] == 0
    assert pred["traces"] == 0
    assert pred["window_rate"] is None
    text = format_learning_report(rep)
    assert "no prediction-errors sidecar" not in text
    assert ("    trace rate: undefined — no prediction-carrying "
            "events yet") in text


def test_zero_traces_over_observed_events_is_a_real_rate():
    _write(cli.PREDICTION_ERRORS,
           {"records": [], "prediction_carrying_events": 120})
    rep = _rep()
    assert rep["predictions"]["window"] == 100
    assert rep["predictions"]["window_traces"] == 0
    assert rep["predictions"]["window_rate"] == 0.0
    assert ("trace rate (last 100 prediction-carrying events): "
            "0.0% (0 traces)") in format_learning_report(rep)


def test_prediction_window_below_100_events():
    """40 events, traces at n=1 and n=40: window is all 40, rate
    2/40 = 5%."""
    fixture = _prediction_fixture()
    fixture["prediction_carrying_events"] = 40
    fixture["records"] = [
        {**fixture["records"][0], "n": 1},
        {**fixture["records"][1], "n": 40},
    ]
    _write(cli.PREDICTION_ERRORS, fixture)
    rep = _rep()
    assert rep["predictions"]["window"] == 40
    assert rep["predictions"]["window_traces"] == 2
    assert rep["predictions"]["window_rate"] == pytest.approx(0.05)


# -- fitness 3+4: malformed fails loud, no partial report ---------------------

def _bad_states():
    def mutate(fn):
        state = _state()
        fn(state)
        return state

    return {
        "missing-workspace": mutate(lambda s: s.pop("workspace")),
        "missing-records": mutate(
            lambda s: s["workspace"].pop("records")),
        "records-not-list": mutate(
            lambda s: s["workspace"].update(records={})),
        "record-not-object": mutate(
            lambda s: s["workspace"].update(records=["x"])),
        "record-missing-id": mutate(
            lambda s: s["workspace"]["records"][0].pop("id")),
        "record-bad-tick": mutate(
            lambda s: s["workspace"]["records"][0].update(tick="0")),
        "missing-engine": mutate(lambda s: s.pop("engine")),
        "bad-tick": mutate(lambda s: s["engine"].update(tick=-1)),
        "bool-tick": mutate(lambda s: s["engine"].update(tick=True)),
        "missing-habits": mutate(lambda s: s["engine"].pop("habits")),
        "habits-not-object": mutate(
            lambda s: s["engine"].update(habits=[])),
        "habit-not-object": mutate(
            lambda s: s["engine"]["habits"].update(
                {"formed:curiosity:explore": "strong"})),
        "habit-string-strength": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(strength="0.7")),
        "habit-bool-strength": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(strength=True)),
        "habit-nan-strength": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(
                    strength=float("nan"))),
        "habit-missing-strength": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].pop("strength")),
        "formed-key-mismatch": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(action="answer")),
        "missing-preferences": mutate(
            lambda s: s["engine"].pop("preferences")),
        "preference-not-object": mutate(
            lambda s: s["engine"]["preferences"].update(
                {"learned:garden": True})),
        "preference-learned-not-bool": mutate(
            lambda s: s["engine"]["preferences"][
                "learned:garden"].update(learned="yes")),
        "preference-learned-missing": mutate(
            lambda s: s["engine"]["preferences"][
                "learned:garden"].pop("learned")),
        "missing-narrative": mutate(
            lambda s: s["engine"].pop("narrative")),
        "claim-not-object": mutate(
            lambda s: s["engine"]["narrative"].update(
                {"pattern:loneliness": "lonely"})),
        "claim-null": mutate(
            lambda s: s["engine"]["narrative"].update(
                {"pattern:loneliness": None})),
        "claim-nan-confidence": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(
                    confidence=float("nan"))),
        "claim-inf-confidence": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(
                    confidence=float("inf"))),
        "claim-string-confidence": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(confidence="0.5")),
        "claim-missing-confidence": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].pop("confidence")),
        "claim-bad-updated-tick": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(updated_tick=1.5)),
        "claim-missing-proposition": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].pop("proposition")),
        "missing-continuity": mutate(lambda s: s.pop("continuity")),
        "missing-expectations": mutate(
            lambda s: s["continuity"].pop("expectations")),
        "expectation-not-object": mutate(
            lambda s: s["continuity"]["expectations"].update(
                {"e1": "confirmed"})),
        "expectation-unknown-status": mutate(
            lambda s: s["continuity"]["expectations"]["e1"].update(
                status="maybe")),
        "expectation-missing-status": mutate(
            lambda s: s["continuity"]["expectations"]["e1"].pop(
                "status")),
    }


def test_malformed_state_raises_value_error():
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def _bad_prediction_sidecars():
    good = _prediction_fixture()["records"][0]
    bad = {
        "bad-json": "{not json",
        "truncated-json": '{"records": [{"tick": 1,',
        "non-object": "[]",
        "missing-records": '{"prediction_carrying_events": 3}',
        "missing-count": '{"records": []}',
        "records-not-list": json.dumps(
            {"records": {}, "prediction_carrying_events": 0}),
        "count-negative": json.dumps(
            {"records": [], "prediction_carrying_events": -1}),
        "count-bool": json.dumps(
            {"records": [], "prediction_carrying_events": True}),
        "count-float": json.dumps(
            {"records": [], "prediction_carrying_events": 1.5}),
        "record-not-object": json.dumps(
            {"records": ["x"], "prediction_carrying_events": 1}),
        "nan-error": ('{"records": [{"tick": 1, "key": "k", '
                      '"expected": 0.1, "actual": 0.7, '
                      '"error": NaN, "n": 1}], '
                      '"prediction_carrying_events": 1}'),
        "inf-expected": ('{"records": [{"tick": 1, "key": "k", '
                         '"expected": Infinity, "actual": 0.7, '
                         '"error": 0.6, "n": 1}], '
                         '"prediction_carrying_events": 1}'),
        "huge-int-error": json.dumps(
            {"records": [{**good, "error": 10 ** 400, "n": 1}],
             "prediction_carrying_events": 1}),
        "deep-nesting": "[" * 5000 + "]" * 5000,
    }
    for field in ("tick", "key", "expected", "actual", "error", "n"):
        record = {k: v for k, v in good.items() if k != field}
        bad[f"missing-{field}"] = json.dumps(
            {"records": [record], "prediction_carrying_events": 120})
    for name, mutate in {
            "bool-tick": {"tick": True},
            "negative-tick": {"tick": -1},
            "float-tick": {"tick": 1.5},
            "empty-key": {"key": ""},
            "int-key": {"key": 7},
            "string-error": {"error": "big"},
            "bool-error": {"error": True},
            "negative-error": {"error": -0.6},
            "zero-n": {"n": 0},
            "negative-n": {"n": -3},
            "n-past-total": {"n": 121},
            "bool-n": {"n": True},
    }.items():
        record = dict(good)
        record.update(mutate)
        bad[name] = json.dumps(
            {"records": [record], "prediction_carrying_events": 120})
    bad["duplicate-n"] = json.dumps(
        {"records": [good, dict(good)],
         "prediction_carrying_events": 120})
    bad["traces-without-events"] = json.dumps(
        {"records": [good], "prediction_carrying_events": 0})
    return bad


def test_malformed_prediction_sidecar_raises_value_error():
    for name, text in _bad_prediction_sidecars().items():
        cli.PREDICTION_ERRORS.write_text(text, encoding="utf-8")
        with pytest.raises(
                ValueError, match="malformed prediction-errors"):
            _rep()


def test_malformed_raises_before_any_cli_output(capsys):
    """A malformed sidecar raises before a single report line is
    printed — never a partial report."""
    _init_store(tick=200)
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    capsys.readouterr()  # drain the init banner
    cli.PREDICTION_ERRORS.write_text("{not json", encoding="utf-8")
    # Fail-loud may come from subject construction (the tracker
    # load) or from the report's own reader, depending on the
    # malformation — either way ValueError before any report line.
    with pytest.raises(ValueError, match="prediction-errors"):
        cli.cmd_learning(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_newline_strings_render_one_line_dict_verbatim():
    state = _state()
    state["engine"]["narrative"]["pattern:loneliness"][
        "proposition"] = "often\r\nlonely\nreally"
    rep = _rep(state)
    claim = {c["key"]: c for c in rep["claims"]}[
        "pattern:loneliness"]
    assert claim["proposition"] == "often\r\nlonely\nreally"
    text = format_learning_report(rep)
    assert "often\\r\\nlonely\\nreally" in text
    assert "\r" not in text


# -- fitness 5+6: read-only sweep, dream isolation, determinism ---------------

def test_readonly_sweep_payload_and_sidecars_byte_identical():
    """learning (twice) plus sibling read-only reports never write:
    payload content byte-identical, every sidecar byte-identical,
    no file created or removed, no .tmp shadow. Scoped to payload
    content, per the CLI-construction genome item."""
    _init_store(tick=200)
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)

    def _run(cmd, args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cmd(args)
        assert rc == 0, buf.getvalue()
        return buf.getvalue()

    out1 = _run(cli.cmd_learning, argparse.Namespace())
    out2 = _run(cli.cmd_learning, argparse.Namespace())
    _run(cli.cmd_decisions, argparse.Namespace())
    _run(cli.cmd_motivation, argparse.Namespace())
    _run(cli.cmd_drift, argparse.Namespace(window=10))
    _run(cli.cmd_status, argparse.Namespace(raw=False))
    assert out1 == out2, "identical store must give byte-identical text"
    assert _payload_bytes() == before_payload, \
        "a read-only command wrote the store!"
    assert _tree_snapshot(root) == before_tree, \
        "a read-only command created or removed a file!"
    assert not any(name.endswith(".tmp") for name in before_tree)
    assert _sidecar_bytes(root) == before_sidecars, \
        "a read-only command wrote a sidecar!"


def test_report_is_repeatable_and_sidecar_stable():
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    root = Path(cli.PREDICTION_ERRORS).parent
    before = _sidecar_bytes(root)
    state = _state()
    rep1 = _rep(copy.deepcopy(state))
    rep2 = _rep(copy.deepcopy(state))
    assert rep1 == rep2
    assert format_learning_report(rep1) == format_learning_report(rep2)
    assert _sidecar_bytes(root) == before


def test_dream_ticks_leave_inputs_and_report_untouched():
    """Dream ticks freeze body/tick/conduct: the sidecars stay
    byte-identical, no sidecar is minted, and every report input
    outside the dream's remit is unchanged — tick, formed habits,
    preferences, narrative claims, expectation outcomes, and the
    prediction traces. The one legitimate movement is grown
    records: a dream tick's associative machinery adds its own
    records (sleep.py remit), so the grown count and R may move
    and the report must reflect that honestly rather than freeze.
    Only dreams/*.log fragments and an inbox prompt may appear as
    new files (the dream mechanism's own output)."""
    subject = _init_store(tick=200)
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)

    def _rep_live():
        live = cli._subject()
        return learning_report(
            live.inspect(), cli._tracker(live),
            prediction_path=cli.PREDICTION_ERRORS)

    before = _rep_live()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars, \
        "a dream tick wrote a sidecar!"
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    after = _rep_live()
    for field in ("tick", "formed_habits", "formed_habit_count",
                  "formed_at_or_above_bypass", "formed_max_strength",
                  "preferences", "claims", "claims_at_floor",
                  "claims_informative", "expectations",
                  "predictions"):
        assert after[field] == before[field], field
    assert after["records"]["authored"] == \
        before["records"]["authored"]
    assert after["records"]["grown"] >= before["records"]["grown"]


def test_insertion_order_does_not_change_report_text():
    """Same habits/claims/expectations in a different map order ->
    byte-identical text: habits and claims sort by key, counts are
    order-free."""
    _write(cli.PREDICTION_ERRORS, _prediction_fixture())
    text1 = format_learning_report(_rep())
    state = _state()
    for section in ("habits", "preferences", "narrative"):
        items = list(state["engine"][section].items())
        state["engine"][section] = dict(reversed(items))
    exp = list(state["continuity"]["expectations"].items())
    state["continuity"]["expectations"] = dict(reversed(exp))
    assert format_learning_report(_rep(state)) == text1


# -- fitness 7: CLI surface ----------------------------------------------------

def test_help_lists_learning(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "learning" in capsys.readouterr().out


def test_no_shadowing_cmd_learning():
    """Exactly one cmd_learning definition; exactly one argparse
    registration (regression genome: shadowing definitions)."""
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_learning(") == 1
    assert src.count('add_parser("learning"') == 1


# -- critic r2 (environment): empty learned preference target ------------

def test_empty_learned_preference_target_counts_as_learned():
    # Shared _preference_counts path: the engine's empty-tag shape
    # (key "learned:", target "", learned=True) counts as learned
    # in the learning report too, not just environment.
    state = _state()
    state["engine"]["preferences"]["learned:"] = {
        "key": "learned:", "target": "", "valence": 0.3,
        "confidence": 0.5, "learned": True, "updated_tick": 140}
    assert _rep(state)["preferences"] == {"learned": 3,
                                           "authored": 1}


@pytest.mark.parametrize("key,target,learned", [
    ("learned:", "", False),
    ("quiet", "", False),
    ("learned:tea", "", True),
    ("tea", "", True),
])
def test_incoherent_empty_target_preferences_rejected(
        key, target, learned):
    state = _state()
    state["engine"]["preferences"] = {key: {
        "key": key, "target": target, "valence": 0.3,
        "confidence": 0.5, "learned": learned, "updated_tick": 140}}
    with pytest.raises(ValueError, match="malformed"):
        _rep(state)
