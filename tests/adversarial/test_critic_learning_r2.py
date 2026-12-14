"""Critic round 2 attacks on the learning report (Domain 15).

Spec: research/specs/spec-learning-report-2026-12-13.md
Round 1 writer-domain fixes re-verified by running
test_critic_learning_r1.py alongside this file. This round attacks
adjacent writer domains the report counts but does not validate,
boundary exactness, and rendering escapes. Every objection is a
failing test; passing tests are boundary/genome checks that hold.

Writer premises (measured from the code):
- Preference (models.py + engine._learn_preference + cartridge):
  valence clamp_signed [-1,1], confidence clamp [0,1], learned
  preferences are keyed learned:<tag> with target=<tag> and
  updated_tick=state.tick; authored carry updated_tick 0.
- Expectation (continuity.py): confidence _clamp [0,1],
  created_tick=tick, resolve/expire set resolved_tick +
  prediction_error in [0,1] (confirmed: 1-confidence, violated/
  expired: confidence); pending has resolved_tick/prediction_error
  None. Serialized id equals its map key.
- Habit: cooldown >= 0, last_used_tick is -10000 or a past tick.
- NarrativeClaim writers mint only pattern:<tag> keys with a
  non-empty proposition sentence and evidence_memory_ids list.
- PredictionErrorTracker.observe: records oldest-first, capped at
  PREDICTION_ERROR_CAP=128 retained, expected/actual/error each
  rounded to 4dp, so |error-|actual-expected|| <= 1.5e-4 from
  rounding alone; n and tick both non-decreasing along the list.
- Record generated_by stamps are exact strings ("cartridge" is
  authored; near-miss spellings are not a stamp any writer emits).
"""
from __future__ import annotations

import copy
import json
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
    """Writer-complete seeded state at tick 200."""
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "formed:curiosity:explore": {
                    "key": "formed:curiosity:explore",
                    "trigger": "curiosity", "action": "explore",
                    "strength": 0.70, "cooldown": 0,
                    "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.50, "cooldown": 0,
                    "last_used_tick": -10000},
            },
            "preferences": {
                "seed:tea": {"key": "seed:tea", "target": "tea",
                             "valence": 0.4, "confidence": 0.5,
                             "learned": False, "updated_tick": 0},
                "learned:garden": {"key": "learned:garden",
                                   "target": "garden", "valence": 0.4,
                                   "confidence": 0.5, "learned": True,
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
                       "prediction_error": 0.4, "resolved_tick": 140},
                "e2": {"id": "e2", "proposition": "reply comes",
                       "created_tick": 180, "due_tick": 260,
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


def _rep(state=None):
    return learning_report(
        _state() if state is None else state, _Weights(),
        prediction_path=cli.PREDICTION_ERRORS)


def _write_pred(payload):
    cli.PREDICTION_ERRORS.write_text(json.dumps(payload),
                                     encoding="utf-8")


def _pred_record(**over):
    rec = {"tick": 10, "key": "inbox:pr", "expected": 0.1,
           "actual": 0.7, "error": 0.6, "n": 1}
    rec.update(over)
    return rec


def _bad(state):
    with pytest.raises(ValueError, match="malformed store"):
        _rep(state)


# -- preference fields -------------------------------------------------------

def test_preference_valence_confidence_out_of_writer_domain():
    for field, bad in (("valence", 99.0), ("valence", -1.5),
                       ("confidence", 2.0), ("confidence", -0.5),
                       ("confidence", float("nan"))):
        state = _state()
        state["engine"]["preferences"]["learned:garden"][field] = bad
        _bad(state)


def test_preference_target_and_updated_tick_validated():
    for field, bad in (("target", ""), ("target", 7),
                       ("target", None), ("updated_tick", 9999),
                       ("updated_tick", -1), ("updated_tick", True),
                       ("updated_tick", 1.5)):
        state = _state()
        state["engine"]["preferences"]["learned:garden"][field] = bad
        _bad(state)


def test_preference_missing_writer_fields_rejected():
    for field in ("target", "valence", "confidence", "updated_tick"):
        state = _state()
        del state["engine"]["preferences"]["learned:garden"][field]
        _bad(state)


def test_learned_preference_key_target_coherence():
    """Engine mints learned:<tag> with target=<tag>, learned=True.
    A seed: key claiming learned, or learned:garden targeting rain,
    is not writer-produced; counting it inflates learned count."""
    state = _state()
    state["engine"]["preferences"]["seed:tea"]["learned"] = True
    _bad(state)
    state = _state()
    state["engine"]["preferences"]["learned:garden"]["target"] = "rain"
    _bad(state)
    state = _state()
    state["engine"]["preferences"]["learned:garden"]["learned"] = False
    _bad(state)


# -- expectation fields --------------------------------------------------------

def test_expectation_id_mismatch_and_confidence_domain():
    state = _state()
    state["continuity"]["expectations"]["e1"]["id"] = "other"
    _bad(state)
    for bad in (2.0, -0.5, float("nan"), "high", True):
        state = _state()
        state["continuity"]["expectations"]["e1"]["confidence"] = bad
        _bad(state)


def test_expectation_tick_fields_validated():
    for field, bad in (("created_tick", 9999), ("created_tick", -1),
                       ("created_tick", True), ("due_tick", "soon"),
                       ("due_tick", -5), ("resolved_tick", 9999),
                       ("resolved_tick", 50),  # before created 100
                       ("resolved_tick", True)):
        state = _state()
        state["continuity"]["expectations"]["e1"][field] = bad
        _bad(state)


def test_expectation_status_field_coherence():
    """Pending cannot carry resolved_tick/prediction_error/outcome;
    confirmed/violated/expired must carry resolved_tick and a
    prediction_error in [0,1] coherent with confidence."""
    state = _state()
    state["continuity"]["expectations"]["e2"]["resolved_tick"] = 190
    _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e2"]["prediction_error"] = 0.6
    _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e1"]["resolved_tick"] = None
    _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e1"]["prediction_error"] = None
    _bad(state)
    state = _state()
    # confirmed at confidence 0.6 -> prediction_error 0.4 by writer
    state["continuity"]["expectations"]["e1"]["prediction_error"] = 0.99
    _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e1"]["prediction_error"] = 7.0
    _bad(state)


def test_expectation_missing_writer_fields_rejected():
    for field in ("id", "proposition", "created_tick", "confidence"):
        state = _state()
        del state["continuity"]["expectations"]["e1"][field]
        _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e1"]["proposition"] = ""
    _bad(state)
    state = _state()
    state["continuity"]["expectations"]["e1"][
        "source_record_ids"] = "m1"
    _bad(state)


# -- habit adjacent fields -----------------------------------------------------

def test_habit_cooldown_and_last_used_tick_validated():
    for field, bad in (("cooldown", -1), ("cooldown", True),
                       ("cooldown", 1.5), ("last_used_tick", 9999),
                       ("last_used_tick", "recent"),
                       ("last_used_tick", True)):
        state = _state()
        state["engine"]["habits"]["formed:curiosity:explore"][
            field] = bad
        _bad(state)


def test_authored_habit_action_and_trigger_shape_validated():
    """A non-formed habit with a non-Action action or empty trigger
    is corruption in engine state the report scans; silently
    ignoring it while validating its strength is inconsistent."""
    state = _state()
    state["engine"]["habits"]["authored_x"] = {
        "key": "authored_x", "trigger": "curiosity",
        "action": "fly", "strength": 0.72, "cooldown": 0,
        "last_used_tick": 0}
    _bad(state)
    state = _state()
    state["engine"]["habits"]["authored_x"] = {
        "key": "authored_x", "trigger": "",
        "action": "explore", "strength": 0.72, "cooldown": 0,
        "last_used_tick": 0}
    _bad(state)


def test_formed_trigger_with_line_boundary_rejected():
    """Trigger is a need/pressure/concern key; a newline-bearing
    trigger cannot be channel output and renders a forged habit
    key shape (escaped, but counted as bypass learning)."""
    state = _state()
    habits = state["engine"]["habits"]
    del habits["formed:curiosity:explore"]
    habits["formed:curiosity\nforged:explore"] = {
        "key": "formed:curiosity\nforged:explore",
        "trigger": "curiosity\nforged", "action": "explore",
        "strength": 0.70, "cooldown": 0, "last_used_tick": 0}
    _bad(state)


# -- record fields -------------------------------------------------------------

def test_record_generated_by_near_miss_cartridge_rejected():
    """Authored stamp is exactly 'cartridge'. 'Cartridge' /
    ' cartridge' / '' counted as grown silently moves R and the
    grown count; no writer emits those stamps."""
    for bad in ("Cartridge", " cartridge", "cartridge ", ""):
        state = _state()
        state["workspace"]["records"][0]["generated_by"] = bad
        _bad(state)


def test_record_links_empty_or_duplicate_rejected():
    for field, bad in (("concern_links", [""]),
                       ("concern_links", ["fear", "fear"]),
                       ("expectation_links", [None]),
                       ("expectation_links", ["e1", "e1"])):
        state = _state()
        state["workspace"]["records"][2][field] = bad
        _bad(state)


# -- claim key/text shapes -------------------------------------------------------

def test_claim_key_must_be_pattern_tag():
    for key in ("banana", "pattern:", "pattern", "Pattern:curiosity"):
        state = _state()
        claim = state["engine"]["narrative"].pop("pattern:curiosity")
        claim["key"] = key
        state["engine"]["narrative"][key] = claim
        _bad(state)


def test_claim_empty_proposition_and_evidence_shape():
    state = _state()
    state["engine"]["narrative"]["pattern:curiosity"][
        "proposition"] = ""
    _bad(state)
    state = _state()
    state["engine"]["narrative"]["pattern:curiosity"][
        "proposition"] = "   "
    _bad(state)
    for bad in ("m2", [7], [""], None):
        state = _state()
        state["engine"]["narrative"]["pattern:curiosity"][
            "evidence_memory_ids"] = bad
        _bad(state)
    state = _state()
    del state["engine"]["narrative"]["pattern:curiosity"][
        "evidence_memory_ids"]
    _bad(state)


# -- prediction ordering / cap / rounding ---------------------------------------

def test_prediction_records_over_retained_cap_rejected():
    """Writer retains only last 128; 129+ records cannot exist and
    the text simultaneously claims the 128 cap."""
    records = [_pred_record(tick=72 + i, n=i + 1) for i in range(129)]
    _write_pred({"prediction_carrying_events": 129,
                 "records": records})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_records_must_be_oldest_first_n_and_tick():
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(tick=50, n=9), _pred_record(tick=60, n=3)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(tick=60, n=3), _pred_record(tick=50, n=9)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_values_must_be_4dp_writer_rounded():
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=0.12345, actual=0.72345, error=0.6)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_rounding_tolerance_not_abusable():
    """4dp rounding of three values bounds deviation at 1.5e-4.
    expected -0.1, actual 0.34981, error 0.45: deviation 1.9e-4,
    beyond any rounding the writer can produce, yet inside the
    report's 2e-4 tolerance."""
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=-0.1, actual=0.34981, error=0.45)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_prediction_extra_fields_rejected():
    rec = _pred_record()
    rec["note"] = "fabricated"
    _write_pred({"prediction_carrying_events": 10, "records": [rec]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()
    _write_pred({"prediction_carrying_events": 10, "records": [],
                 "lifetime_traces": 999})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


# -- rendering escapes -----------------------------------------------------------

def test_zero_width_and_word_joiner_escaped_in_rendering():
    """U+200B/U+2060/U+180E are invisible format characters: a
    proposition carrying them renders visually identical to one
    without, breaking the injective-rendering claim."""
    state = _state()
    state["engine"]["narrative"]["pattern:curiosity"][
        "proposition"] = "seek\u200bout\u2060new\u180ethings"
    text = format_learning_report(_rep(state))
    for ch in ("\u200b", "\u2060", "\u180e"):
        assert ch not in text, repr(text)


def test_proposition_quote_cannot_forge_report_suffix():
    """Proposition is rendered inside double quotes unescaped; a
    proposition containing '" confidence 0.99, stale 0 ticks —
    informative' forges the report's own suffix inside the line."""
    state = _state()
    state["engine"]["narrative"]["pattern:loneliness"][
        "proposition"] = ('x" confidence 0.99, stale 0 ticks '
                          '— informative')
    text = format_learning_report(_rep(state))
    line = [ln for ln in text.splitlines()
            if "pattern:loneliness" in ln][0]
    # The real suffix must be the only unescaped one; the forged
    # quote must be escaped so the line parses as one claim.
    assert line.count('" confidence') == 1, line
    assert "at floor / uninformative" in line


# -- boundary exactness that must hold (passing checks) -------------------------

def test_strength_and_threshold_boundaries_exact():
    state = _state()
    state["engine"]["habits"]["formed:curiosity:explore"][
        "strength"] = 0.30
    state["engine"]["habits"]["formed:loneliness:seek_contact"][
        "strength"] = 0.70
    rep = _rep(state)
    assert rep["formed_habit_count"] == 2
    assert rep["formed_max_strength"] == 0.70
    for bad in (0.2999999, 0.7000001):
        state = _state()
        state["engine"]["habits"]["formed:curiosity:explore"][
            "strength"] = bad
        _bad(state)


def test_claim_confidence_valence_boundaries_exact():
    state = _state()
    claim = state["engine"]["narrative"]["pattern:curiosity"]
    claim["confidence"] = 1.0
    claim["valence"] = -1.0
    assert _rep(state)["claims_informative"] == 1
    claim["confidence"] = 0.0
    claim["valence"] = 1.0
    assert _rep(state)["claims_informative"] == 1


def test_prediction_threshold_boundary_exact():
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=0.0, actual=0.45, error=0.45)]})
    assert _rep()["predictions"]["traces"] == 1
    _write_pred({"prediction_carrying_events": 10, "records": [
        _pred_record(expected=0.0, actual=0.4499, error=0.4499)]})
    with pytest.raises(ValueError, match="malformed prediction-errors"):
        _rep()


def test_window_boundary_n_exactly_at_cutoff_excluded():
    """Total 120, window last 100 = n>20: n=20 out, n=21 in."""
    _write_pred({"prediction_carrying_events": 120, "records": [
        _pred_record(tick=10, n=20), _pred_record(tick=20, n=21)]})
    pred = _rep()["predictions"]
    assert pred["window_traces"] == 1
    assert pred["window_rate"] == pytest.approx(0.01)


# -- genome / read-only / determinism (passing checks) ---------------------------

def test_determinism_and_no_input_mutation_r2():
    _write_pred({"prediction_carrying_events": 10,
                 "records": [_pred_record()]})
    state = _state()
    snapshot = copy.deepcopy(state)
    before = cli.PREDICTION_ERRORS.read_bytes()
    t1 = format_learning_report(_rep(state))
    t2 = format_learning_report(_rep(copy.deepcopy(state)))
    assert t1 == t2
    assert state == snapshot
    assert cli.PREDICTION_ERRORS.read_bytes() == before
    assert not list(Path(cli.PREDICTION_ERRORS).parent.glob("*.tmp"))


def test_absent_sidecar_defined_not_quiet_zero_r2():
    rep = _rep()
    assert rep["predictions"]["present"] is False
    assert rep["predictions"]["window_rate"] is None
    assert "trace rate undefined" in format_learning_report(rep)
    assert not cli.PREDICTION_ERRORS.exists()
