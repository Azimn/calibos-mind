"""Critic round 1 attacks on the learning report (Domain 15).

Spec: research/specs/spec-learning-report-2026-12-13.md
Contract attacked: malformed inputs -> ValueError, no partial report,
no non-ValueError leak; every reported number exact against a seeded
hand count; a floor claim never presented as informative learning;
read-only; undefined never a quiet zero.

Writer-domain premises (measured from the code, not assumed):
- habits.py _validated_formed: formed strength confined to
  [REMOVAL_FLOOR=0.30, GROWTH_CAP=0.70], action must be a real Action;
  a strength above the cap is exactly the phantom-habit hazard that
  strict load exists to refuse.
- narrative writers clamp confidence to [0, 1] (clamp) and valence to
  [-1, 1] (clamp_signed); conflicts.py precedent: out-of-range
  confidence is corrupt input, never rendered as fact.
- prediction_errors.py observe(): a trace is minted only when
  error >= THRESHOLD=0.45, error = |actual - expected|, expected is
  an EMA of valence and actual is valence, both in [-1, 1]; records
  are capped at PREDICTION_ERROR_CAP=128 retained (decisions.py
  precedent: a capped sidecar's total must be labelled recorded/
  retained, not presented as a lifetime count).
- motivation.is_at_floor is the floor rule (parent adjudication):
  within 0.001 of 0.5, so 0.499 is at floor and 0.4989 is not,
  whatever the spec's shorthand "<= 0.501" suggests.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.learning import format_learning_report, learning_report


class _Weights:
    WEIGHTS = {"a1": 1.0, "a2": 3.0, "g1": 2.0, "g2": 4.0, "g3": 6.0}

    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return self.WEIGHTS[rid]


def _state():
    # Builder r2 fixture correction: completed to the writer shape
    # (inspect() asdict) that r2 requires — habit cooldown/
    # last_used_tick, preference target/valence/confidence/
    # updated_tick, claim evidence_memory_ids, expectation writer
    # fields. Assertions unchanged.
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "formed:curiosity:explore": {
                    "key": "formed:curiosity:explore",
                    "trigger": "curiosity", "action": "explore", "strength": 0.70,
                    "cooldown": 0, "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact", "strength": 0.50,
                    "cooldown": 0, "last_used_tick": -10000},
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
                       "created_tick": 100, "due_tick": 150,
                       "confidence": 0.6, "source_record_ids": [],
                       "status": "confirmed", "outcome": "came",
                       "prediction_error": 0.4,
                       "resolved_tick": 140}},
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


def _rep(state=None, tracker=None):
    return learning_report(
        _state() if state is None else state,
        _Weights() if tracker is None else tracker,
        prediction_path=cli.PREDICTION_ERRORS)


def _write_pred(payload):
    cli.PREDICTION_ERRORS.write_text(json.dumps(payload),
                                     encoding="utf-8")


def _pred_record(**over):
    rec = {"tick": 10, "key": "inbox:pr", "expected": 0.1,
           "actual": 0.7, "error": 0.6, "n": 1}
    rec.update(over)
    return rec


# -- malformed-input leaks / quiet acceptance -------------------------------

def test_expectation_status_unhashable_is_value_error_not_type_error():
    """status=[] / {} : `status not in counts` hashes the status.
    Spec: malformed -> ValueError, no non-ValueError leak."""
    for bad in ([], {}, ["confirmed"]):
        state = _state()
        state["continuity"]["expectations"]["e1"]["status"] = bad
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def test_formed_strength_above_growth_cap_rejected():
    """0.99 exceeds habits.py GROWTH_CAP=0.70: a phantom formed habit
    that would outrank authored identity habits, counted here as
    at/above bypass with max strength 0.9900."""
    state = _state()
    state["engine"]["habits"]["formed:curiosity:explore"][
        "strength"] = 0.99
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_formed_strength_below_removal_floor_rejected():
    """Formed habits are removed below REMOVAL_FLOOR=0.30; 0.10 (and
    a fortiori a negative strength) cannot be writer-produced state."""
    for bad in (0.10, -0.5):
        state = _state()
        state["engine"]["habits"]["formed:loneliness:seek_contact"][
            "strength"] = bad
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def test_formed_action_must_be_a_real_action():
    """formed:curiosity:fly names its trigger/action consistently,
    but 'fly' is no Action the engine can fire; habits.py strict
    load refuses it. Counting it at/above bypass is phantom
    learning evidence."""
    state = _state()
    habits = state["engine"]["habits"]
    habits["formed:curiosity:fly"] = {
        "key": "formed:curiosity:fly", "trigger": "curiosity",
        "action": "fly", "strength": 0.70, "cooldown": 0,
        "last_used_tick": 0}
    del habits["formed:curiosity:explore"]
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_claim_confidence_out_of_range_rejected():
    """Writers clamp confidence to [0, 1]; 1.7 / -0.2 rendered as
    'informative' is corrupt input presented as fact
    (conflicts.py precedent)."""
    for bad in (1.7, -0.2):
        state = _state()
        state["engine"]["narrative"]["pattern:curiosity"][
            "confidence"] = bad
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def test_claim_valence_out_of_range_rejected():
    state = _state()
    state["engine"]["narrative"]["pattern:curiosity"]["valence"] = 4.0
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_claim_updated_tick_in_future_rejected():
    """updated_tick=250 at tick 200 renders 'stale -50 ticks —
    informative'; a negative updated_tick is equally impossible.
    Staleness is tick - updated_tick and cannot be negative in
    writer-produced state."""
    for bad in (250, -5):
        state = _state()
        state["engine"]["narrative"]["pattern:curiosity"][
            "updated_tick"] = bad
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def test_habit_and_claim_internal_key_mismatch_rejected():
    """The serialized dataclass carries its own 'key'; a map key that
    disagrees with it is corruption, and the report silently picks
    the map key."""
    state = _state()
    state["engine"]["habits"]["formed:curiosity:explore"][
        "key"] = "formed:trust:explore"
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)
    state = _state()
    state["engine"]["narrative"]["pattern:curiosity"][
        "key"] = "pattern:trust"
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_duplicate_record_ids_rejected():
    """Record ids are unique in the workspace; a duplicated id is
    double-counted in grown/authored and in R's salience mass."""
    state = _state()
    state["workspace"]["records"].append(
        {"id": "g1", "tick": 40, "generated_by": "cognition"})
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_record_tick_in_future_rejected():
    """A record created at tick 9999 in a tick-200 store: activation
    clamps its age to 1 and R silently absorbs it."""
    state = _state()
    state["workspace"]["records"][2]["tick"] = 9999
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


def test_prediction_subthreshold_record_is_not_a_trace():
    """observe() mints only error >= 0.45; a sidecar record with
    error 0.01 counted as a 'suprathreshold trace' disagrees with
    the hand count of traces the writer could have produced."""
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=0.10, actual=0.11, error=0.01)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_error_inconsistent_with_expected_actual_rejected():
    """error is |actual - expected| by construction (rounded 4dp);
    expected 0.0 / actual 0.1 / error 0.9 is fabricated."""
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=0.0, actual=0.1, error=0.9)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_expected_actual_outside_valence_range_rejected():
    """expected is a valence EMA, actual is valence: both in
    [-1, 1]. 2.0 / 1.4 / 0.6 is arithmetically consistent and
    still impossible."""
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=2.0, actual=1.4, error=0.6)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_trace_tick_in_future_rejected():
    """A trace stamped tick 9999 in a tick-200 store is counted in
    the last-100 rate as if already observed."""
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(tick=9999)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_trace_total_discloses_retained_cap():
    """The sidecar retains only the last 128 traces; with 10000
    prediction-carrying events the text must not present the
    retained 128 as the trace total without a recorded/retained
    qualifier (decisions.py footer precedent)."""
    # Builder fix-round note: ticks were 100+i (max 227), after the
    # fixture store's tick 200 — contradicting this file's own
    # future-trace rejection test. 73+i keeps all 128 traces at or
    # before tick 200; every assertion below is unchanged.
    records = [
        _pred_record(tick=73 + i, n=10000 - 127 + i)
        for i in range(128)]
    _write_pred({"prediction_carrying_events": 10000,
                 "records": records})
    text = format_learning_report(_rep())
    assert ("retained" in text or "recorded" in text
            or "cap" in text), text


# -- genome checks that should already hold ---------------------------------

def test_floor_rule_is_motivations_is_at_floor():
    """Adjudicated: 0.499 at floor, 0.4989 informative — the
    symmetric band, not the spec shorthand <= 0.501."""
    state = _state()
    state["engine"]["narrative"]["pattern:loneliness"][
        "confidence"] = 0.499
    state["engine"]["narrative"]["pattern:curiosity"][
        "confidence"] = 0.4989
    rep = _rep(state)
    by_key = {c["key"]: c for c in rep["claims"]}
    assert by_key["pattern:loneliness"]["at_floor"] is True
    assert by_key["pattern:curiosity"]["at_floor"] is False


def test_negative_activations_shift_not_collapse():
    """Genome: negative-activation collapse. Weights a=-5,-1
    authored, g=-3 grown: floor -5 shifts to authored 0+4=4,
    grown 2, R = 2/6, defined — never a quiet zero."""
    class Neg:
        W = {"a1": -5.0, "a2": -1.0, "g1": -3.0, "g2": -5.0,
             "g3": -5.0}

        def activation(self, rid, created, now, unresolved=False):
            return self.W[rid]

    rep = _rep(tracker=Neg())
    assert rep["records"]["R"] == pytest.approx(2 / 6)


def test_report_does_not_mutate_input_state():
    state = _state()
    snapshot = copy.deepcopy(state)
    _rep(state)
    assert state == snapshot


def test_prediction_sidecar_directory_and_bad_utf8_are_value_errors():
    cli.PREDICTION_ERRORS.mkdir()
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()
    cli.PREDICTION_ERRORS.rmdir()
    cli.PREDICTION_ERRORS.write_bytes(b"\xff\xfe{")
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_reseed_resets_prediction_sidecar_no_stale_traces(capsys):
    """Genome: sidecar reset on reseed. A planted prediction sidecar
    must not attach stale traces to the reseeded incarnation, and
    `mind learning` after reseed shows the defined absent state."""
    cli.cmd_init(argparse.Namespace(force=False))
    _write_pred({"prediction_carrying_events": 120, "records": [
        _pred_record(n=120)]})
    cli.cmd_init(argparse.Namespace(force=True))
    capsys.readouterr()
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_learning(argparse.Namespace()) == 0
    out = buf.getvalue()
    assert "no prediction-errors sidecar" in out
    assert "suprathreshold traces: 1" not in out


def test_tmp_shadow_is_gitignored(tmp_path):
    """Genome: atomic-save shadows are publishable files. The new
    command owns no sidecar, but its read target's .tmp shadow must
    be ignored: dry-run git add -A in a scratch repo carrying the
    real .gitignore, with a planted prediction_errors.json.tmp."""
    repo = Path(__file__).resolve().parents[2]
    (tmp_path / ".gitignore").write_bytes(
        (repo / ".gitignore").read_bytes())
    (tmp_path / "prediction_errors.json.tmp").write_text(
        '{"records": [], "prediction_carrying_events": 0}')
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    out = subprocess.run(
        ["git", "add", "-A", "--dry-run"], cwd=tmp_path,
        capture_output=True, text=True, check=True).stdout
    assert "prediction_errors.json.tmp" not in out
