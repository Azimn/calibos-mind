"""Critic round 2 attacks on `mind personality` (Domain 16 instrument).

Round 1 established writer-domain coherence for the counterfactual
sidecar (exact fields, duplicate keys, channel/margin deadband, exact
4dp margin). This round attacks the adjacent writer domains the same
writer (counterfactual.py install_observer + deliberated_choice,
mirroring frozen engine _choose_intention) also fixes but the report
does not check, plus the drift sidecar's lifetime-vs-tick bound.
Synthetic stores only via tests/conftest.py autouse redirect.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.personality_report import personality_report


def _state(tick=200):
    return {"engine": {"tick": tick, "habits": {}, "preferences": {},
                       "narrative": {}}}


def _rep(state=None):
    return personality_report(
        _state() if state is None else state,
        drift_path=cli.PERSONALITY_DRIFT,
        counterfactual_path=cli.COUNTERFACTUAL)


def _write(path, payload):
    path.write_text(
        payload if isinstance(payload, str) else json.dumps(payload),
        encoding="utf-8")


def _valid_drift():
    rows = [[180 + i, "approach"] for i in range(21)]
    return {"lifetime": {"approach": 21}, "window": rows}


def _trace(tick=150, **over):
    """Writer-producible trace: need channel, dominant curiosity ->
    options (explore, ask, observe); habit chose ask (in options),
    deliberated foregone is options[0] = explore."""
    rec = {"tick": tick, "habit_key": "formed:curiosity:ask",
           "trigger_channel": "need", "chosen_action": "ask",
           "foregone_action": "explore", "dominant_need": "curiosity",
           "dominant_pressure": "trust", "margin": -0.1234}
    rec.update(over)
    return rec


def _seed(trace):
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    _write(cli.COUNTERFACTUAL, {"records": [trace]})


# --- margin range / type -------------------------------------------------

def test_margin_outside_unit_range_rejected():
    """margin = dominant_pressure_value - dominant_need_value, both
    clamped to [0, 1] by triage (concern urgency clamped <= 0.985),
    so a stored margin outside [-1, 1] is not writer-producible."""
    _seed(_trace(trigger_channel="pressure", margin=1.0001,
                 dominant_pressure="trust", chosen_action="approach",
                 foregone_action="answer",
                 habit_key="formed:trust:approach"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _seed(_trace(margin=-1.0001))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    # Endpoints are reachable and must stay accepted.
    _seed(_trace(trigger_channel="pressure", margin=1.0,
                 chosen_action="approach", foregone_action="answer",
                 habit_key="formed:trust:approach"))
    assert _rep()["bypass_traces"]["total_recorded"] == 1
    _seed(_trace(margin=-1.0))
    assert _rep()["bypass_traces"]["total_recorded"] == 1


def test_margin_int_literal_rejected():
    """Writer stores round(float(margin), 4); json.dumps of that is
    always a float literal (0.0, never 0). Symmetric with the drift
    reader rejecting float counts: an int margin is no writer's."""
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    rec = json.dumps(_trace())
    _write(cli.COUNTERFACTUAL,
           '{"records": [' + rec.replace("-0.1234", "0") + ']}')
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


# --- chosen/foregone options coherence -----------------------------------

def test_foregone_must_be_deliberated_option_head_or_conceal():
    """deliberated_choice returns options[0], or CONCEAL when the
    trust override fires and conceal is in options. Curiosity options
    are (explore, ask, observe): foregone=observe (options[2]) and
    foregone=conceal (not in options) are both impossible. The
    builder's own fixture shape (chosen explore / foregone observe
    under curiosity) is in this class."""
    _seed(_trace(foregone_action="observe"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _seed(_trace(foregone_action="conceal"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _seed(_trace(chosen_action="explore", foregone_action="observe",
                 habit_key="formed:curiosity:explore"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    # Pressure channel: trust options (answer, approach, ask);
    # foregone=approach is options[1], never the deliberated return.
    _seed(_trace(trigger_channel="pressure", margin=0.5,
                 chosen_action="ask", foregone_action="approach",
                 habit_key="formed:trust:ask"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_chosen_must_be_in_channel_options():
    """The habit branch fires only when habit.action is in the
    channel options, and chosen_action is that habit action."""
    _seed(_trace(chosen_action="rest",
                 habit_key="formed:curiosity:rest"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _seed(_trace(trigger_channel="pressure", margin=0.5,
                 chosen_action="explore", foregone_action="answer",
                 habit_key="formed:trust:explore"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_conceal_foregone_legit_when_in_options():
    """Trust override: fear options (withdraw, conceal,
    remain_silent); habit chose withdraw, deliberated return is
    conceal. Must stay accepted (no over-rejection)."""
    _seed(_trace(trigger_channel="pressure", margin=0.5,
                 dominant_pressure="fear", chosen_action="withdraw",
                 foregone_action="conceal",
                 habit_key="formed:fear:withdraw"))
    assert _rep()["bypass_traces"]["total_recorded"] == 1
    # concern: pressure keys fall back to default options
    # (answer, ask, deflect) in deliberated_choice.
    _seed(_trace(trigger_channel="pressure", margin=0.5,
                 dominant_pressure="concern:whatever",
                 chosen_action="ask", foregone_action="answer",
                 habit_key="formed:concern:whatever:ask"))
    assert _rep()["bypass_traces"]["total_recorded"] == 1


# --- habit_key coherence ---------------------------------------------------

def test_formed_habit_key_names_chosen_action_and_matching_trigger():
    """A formed:<trigger>:<action> habit_key must name the chosen
    action (chosen is the fired habit's action), and its trigger
    must be one _matching_habit could match: the dominant need, the
    dominant pressure, or the pressure with concern: stripped."""
    _seed(_trace(habit_key="formed:curiosity:explore"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _seed(_trace(habit_key="formed:loneliness:ask"))
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    # Trigger = dominant pressure is a legitimate match even on the
    # need channel.
    _seed(_trace(habit_key="formed:trust:ask"))
    assert _rep()["bypass_traces"]["total_recorded"] == 1


# --- drift lifetime bound --------------------------------------------------

def test_lifetime_total_cannot_exceed_elapsed_ticks():
    """observe() records at most one action per waking tick, ticks
    strictly increasing and none after the store tick, so lifetime
    total <= tick + 1 (allowing a tick-0 observation). Lifetime 500
    at store tick 200 (round-1 exact-caps fixture shape) describes
    500 observations on at most 201 distinct ticks."""
    _write(cli.COUNTERFACTUAL, {"records": []})
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 500},
            "window": [[101 + i, "approach"] for i in range(100)]})
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 202},
            "window": [[101 + i, "approach"] for i in range(100)]})
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()


# --- pins: round-1 classes stay closed -------------------------------------

def test_duplicate_key_via_unicode_escape_rejected():
    _write(cli.COUNTERFACTUAL, {"records": []})
    _write(cli.PERSONALITY_DRIFT,
           '{"lifetime": {"approach": 999, "appro\\u0061ch": 21}, '
           '"window": ' + json.dumps(_valid_drift()["window"]) + '}')
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()
