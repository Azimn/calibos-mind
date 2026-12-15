"""Critic round 1 attacks on `mind personality` (Domain 16 instrument).

Spec: read-only report; validation mirroring actual writer domains,
malformed -> ValueError before any report line; insufficient never a
quiet zero; byte-identical read-only/determinism; injective one-line
escaping. Synthetic stores only via tests/conftest.py autouse redirect.
"""
from __future__ import annotations

import copy
import json
import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.personality_report import (
    format_personality_report,
    personality_report,
)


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


def _trace(tick, **over):
    # Fixture shape repaired in builder fix round 3 (critic r2):
    # curiosity options (explore, ask, observe); habit chose ask,
    # deliberated foregone is options[0] = explore; lifetime
    # fixtures scaled to <= tick + 1 with shares unchanged.
    # Assertions unchanged.
    rec = {"tick": tick, "habit_key": "formed:curiosity:ask",
           "trigger_channel": "need", "chosen_action": "ask",
           "foregone_action": "explore", "dominant_need": "curiosity",
           "dominant_pressure": "trust", "margin": -0.1234}
    rec.update(over)
    return rec


def _valid_drift():
    # Writer-producible: lifetime total 21 == window rows (<= WINDOW).
    rows = [[180 + i, "approach"] for i in range(21)]
    return {"lifetime": {"approach": 21}, "window": rows}


# --- writer-domain invariants the builder claims to mirror -------------

def test_window_length_must_equal_min_lifetime_total_and_cap():
    """ConductDriftTracker.observe appends to BOTH window and lifetime
    on every recorded tick and trims window to WINDOW=100, so
    len(window) == min(lifetime_total, 100) for every writer-produced
    sidecar. lifetime=60 with 21 window rows (the builder's own seeded
    fixture shape) is not writer-producible and must fail loud, not
    present drift/half-split numbers from an impossible history."""
    _write(cli.COUNTERFACTUAL, {"records": []})
    rows = [[180 + i, "approach"] for i in range(21)]
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 60}, "window": rows})
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()
    # Same class below the cap: total 5, window 3 (per-action counts
    # individually within lifetime, so only the length invariant bites).
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 5},
            "window": [[198, "approach"], [199, "approach"],
                       [200, "approach"]]})
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()
    # And above the cap: total 500 but only 50 window rows retained.
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 500},
            "window": [[151 + i, "approach"] for i in range(50)]})
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()


def test_counterfactual_top_level_extra_field_rejected():
    """CounterfactualTracker.save emits exactly {"records": [...]}.
    The drift reader enforces exact top-level fields; the
    counterfactual path must too — an extra top-level field is not
    writer-produced."""
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    _write(cli.COUNTERFACTUAL, {"records": [_trace(150)], "extra": 1})
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_duplicate_json_keys_rejected_drift():
    """Duplicate keys silently last-win under json.loads: the first
    lifetime count / window is discarded and the report presents the
    second as measured. No writer emits duplicates; ambiguous input
    must fail loud."""
    _write(cli.COUNTERFACTUAL, {"records": []})
    _write(cli.PERSONALITY_DRIFT,
           '{"lifetime": {"approach": 999, "approach": 21}, '
           '"window": ' + json.dumps(_valid_drift()["window"]) + '}')
    with pytest.raises(ValueError, match="malformed personality-drift"):
        _rep()


def test_duplicate_json_keys_rejected_counterfactual():
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    rec = json.dumps(_trace(150))
    dup = rec[:-1] + ', "margin": 0.5}'
    _write(cli.COUNTERFACTUAL, '{"records": [' + dup + ']}')
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_trace_channel_margin_coherence():
    """deliberated_choice: pressure channel wins iff margin >= 0.12
    (CHANNEL_DEADBAND); need channel iff margin < 0.12. A pressure
    trace with margin -0.5, or a need trace with margin 0.5, is not
    writer-producible."""
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    _write(cli.COUNTERFACTUAL, {"records": [
        _trace(150, trigger_channel="pressure", margin=-0.5)]})
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()
    _write(cli.COUNTERFACTUAL, {"records": [_trace(150, margin=0.5)]})
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


def test_margin_must_be_exactly_writer_rounded():
    """Writer stores round(margin, 4) as a float; json.dumps of that
    float never yields 0.1234000000001. A tolerance window around 4dp
    admits literals no writer produced."""
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    _write(cli.COUNTERFACTUAL,
           '{"records": [{"tick": 150, '
           '"habit_key": "formed:curiosity:ask", '
           '"trigger_channel": "need", "chosen_action": "ask", '
           '"foregone_action": "explore", '
           '"dominant_need": "curiosity", '
           '"dominant_pressure": "trust", '
           '"margin": -0.1234000000001}]}')
    with pytest.raises(ValueError, match="malformed counterfactual"):
        _rep()


# --- exactness / boundaries that must hold ------------------------------

def test_exact_caps_accepted_and_numbers_exact():
    """Window exactly WINDOW=100, traces exactly cap=128: accepted.
    Half split 50/50 exact; last-100 boundary exact at tick 200."""
    rows = ([[101 + i, "approach"] for i in range(50)]
            + [[151 + i, "explore"] for i in range(50)])
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 100, "explore": 100},
            "window": rows})
    _write(cli.COUNTERFACTUAL,
           {"records": [_trace(73 + i) for i in range(128)]})
    rep = _rep()
    assert rep["conduct"]["window_total"] == 100
    assert rep["conduct"]["drift_l1"] == 0.0
    assert rep["conduct"]["half_split"]["l1"] == 2.0
    assert rep["conduct"]["half_split"]["first_shares"] == {
        "approach": 1.0}
    assert rep["bypass_traces"]["total_recorded"] == 128
    # ticks 73..200; in last 100: 101..200 == 100
    assert rep["bypass_traces"]["in_last_100_ticks"] == 100


def test_drift_matches_tracker_definition_on_randomish_mix():
    """L1 vs hand fraction with an action present only in lifetime."""
    rows = [[101 + i, "approach" if i % 2 else "explore"]
            for i in range(100)]
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 50, "explore": 50,
                         "seek_contact": 100},
            "window": rows})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    # window shares 1/2,1/2,0 ; lifetime 1/4,1/4,1/2 -> L1 = 1.0
    assert rep["conduct"]["drift_l1"] == float(Fraction(1, 1))


def test_floor_band_both_sides():
    state = _state()
    for conf, at_floor in [(0.499, True), (0.501, True),
                           (0.4989, False), (0.5011, False)]:
        state["engine"]["narrative"] = {"pattern:x": {
            "key": "pattern:x", "proposition": "p.",
            "confidence": conf, "valence": 0.0,
            "evidence_memory_ids": ["m1"], "updated_tick": 200}}
        _write(cli.PERSONALITY_DRIFT, _valid_drift())
        _write(cli.COUNTERFACTUAL, {"records": []})
        rep = _rep(copy.deepcopy(state))
        assert rep["claims"][0]["at_floor"] is at_floor, conf
        assert rep["claims"][0]["staleness"] == 0


# --- malformed encodings / paths ----------------------------------------

def test_non_utf8_and_directory_sidecars_value_error():
    _write(cli.COUNTERFACTUAL, {"records": []})
    cli.PERSONALITY_DRIFT.write_bytes(b'{"lifetime": "\xff"}')
    with pytest.raises(ValueError):
        _rep()
    cli.PERSONALITY_DRIFT.unlink()
    cli.PERSONALITY_DRIFT.mkdir()
    with pytest.raises(ValueError):
        _rep()
    cli.PERSONALITY_DRIFT.rmdir()
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    cli.COUNTERFACTUAL.write_bytes(b"\xff\xfe{}")
    with pytest.raises(ValueError):
        _rep()


def test_nan_infinity_literals_rejected():
    _write(cli.COUNTERFACTUAL, {"records": []})
    _write(cli.PERSONALITY_DRIFT,
           '{"lifetime": {"approach": NaN}, "window": []}')
    with pytest.raises(ValueError):
        _rep()
    _write(cli.PERSONALITY_DRIFT,
           '{"lifetime": {"approach": Infinity}, "window": []}')
    with pytest.raises(ValueError):
        _rep()


# --- read-only / determinism / escaping ---------------------------------

def test_state_and_sidecars_untouched_no_tmp():
    state = _state()
    state["engine"]["narrative"] = {"pattern:x": {
        "key": "pattern:x", "proposition": "a\ud800b\u202ec\x1bd",
        "confidence": 0.9, "valence": 0.0,
        "evidence_memory_ids": ["m1"], "updated_tick": 199}}
    _write(cli.PERSONALITY_DRIFT, _valid_drift())
    _write(cli.COUNTERFACTUAL, {"records": [_trace(200)]})
    root = Path(cli.PERSONALITY_DRIFT).parent
    before = {p.name: p.read_bytes() for p in root.iterdir()
              if p.is_file()}
    frozen = copy.deepcopy(state)
    rep1 = _rep(state)
    text1 = format_personality_report(rep1)
    rep2 = _rep(state)
    assert state == frozen, "report mutated the input state"
    assert rep1 == rep2
    assert format_personality_report(rep2) == text1
    after = {p.name: p.read_bytes() for p in root.iterdir()
             if p.is_file()}
    assert after == before
    assert not any(n.endswith(".tmp") for n in after)
    text1.encode("utf-8")
    assert "\ud800" not in text1 and "\u202e" not in text1
    assert "\x1b" not in text1
    # injective: literal backslash-u text renders differently
    state2 = copy.deepcopy(state)
    state2["engine"]["narrative"]["pattern:x"]["proposition"] = \
        "a\\ud800b"
    assert format_personality_report(_rep(state2)) != text1
