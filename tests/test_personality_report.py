"""Tests for the personality report instrument (Domain 16, Personality).

All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/personality_report.py — a read-only
report aggregating conduct stability (personality-drift lifetime /
window action shares, drift L1, window-half split L1), disposition
causal reach (formed habits at/above the 0.65 bypass threshold,
counterfactual bypass traces total + last-100-tick count),
learned-vs-authored preferences, and narrative claims with
confidence/staleness/at-floor flags. It installs no disposition and
never presents a number as evidence of felt personality; the final
line names the context-conditioning gap.

Fitness functions under test:
  1. Seeded store + sidecars with hand-computed shares, drift L1,
     odd-window half-split L1, bypass boundary 0.65, floor boundary
     0.501, last-100-tick trace boundary -> every number exact.
  2. Fresh store -> defined output (no conduct recorded, absent
     sidecars named, nothing minted); present-but-empty sidecars
     report measured zeros, distinct from absent; insufficient
     window reports insufficient, never a quiet zero.
  3. Malformed store sections/entries, personality-drift sidecar,
     or counterfactual sidecar -> ValueError before any report
     line, no partial CLI output, no non-ValueError leak.
  4. Read-only: payload content byte-identical, every sidecar
     byte-identical, no file created/removed, no .tmp shadow;
     dream ticks leave inputs untouched; determinism byte-identical
     text; one-line-per-item injective escaping.
  5. --help lists personality; exactly one cmd_personality
     definition and one parser registration (shadowing genome).
  6. Full suite green (run separately).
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
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from digital_subject.models import Action, Habit, NarrativeClaim, Preference
from calibos_mind.personality_report import (
    format_personality_report,
    personality_report,
)


# -- fixtures ---------------------------------------------------------------

def _state():
    """Seeded inspect() snapshot at tick 200, writer shape.

    Formed habits at the bypass boundary (0.65 at/above, 0.649
    below), preferences 2 learned / 1 authored, claims one at floor
    (0.501, stale 50) and one informative (0.59, stale 10)."""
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
                    "strength": 0.65, "cooldown": 2,
                    "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.649, "cooldown": 2,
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
        },
    }


def _drift_fixture():
    """21 window rows (odd) at ticks 180..200.

    First half = first floor(21/2) = 10 rows: approach x6,
    explore x4 (shares 0.6 / 0.4). Second half = 11 rows:
    approach x3, explore x5, seek_contact x3 (3/11, 5/11, 3/11).
    Window: approach 9, explore 9, seek_contact 3 of 21
    (3/7, 3/7, 1/7). Writer-producible (critic r1): observe()
    appends to both window and lifetime and trims the window to
    100, so len(window) == min(lifetime_total, 100); an odd
    21-row window therefore means lifetime total is exactly 21
    and lifetime == window counts, so drift L1 is a measured
    0.0 here. Nonzero drift needs a full 100-row window under a
    larger lifetime — covered separately in
    test_drift_nonzero_full_window_under_larger_lifetime.
    Half-split L1 = |0.6-3/11| + |0.4-5/11| + |0-3/11| = 36/55.
    """
    first = ["approach"] * 6 + ["explore"] * 4
    second = ["approach"] * 3 + ["explore"] * 5 + ["seek_contact"] * 3
    window = [[180 + i, action]
              for i, action in enumerate(first + second)]
    return {
        "lifetime": {"approach": 9, "explore": 9,
                     "seek_contact": 3},
        "window": window,
    }


def _trace(tick):
    # Writer-producible (critic r2): curiosity options are
    # (explore, ask, observe); the habit chose ask (in options)
    # and the deliberated return is options[0] = explore.
    return {
        "tick": tick,
        "habit_key": "formed:curiosity:ask",
        "trigger_channel": "need",
        "chosen_action": "ask",
        "foregone_action": "explore",
        "dominant_need": "curiosity",
        "dominant_pressure": "trust",
        "margin": -0.1234,
    }


def _counterfactual_fixture():
    """4 traces at ticks 50/100/101/200: at store tick 200 the
    last-100 window (100 < t <= 200) holds exactly 2 — tick 100 is
    the excluded boundary, tick 200 the included one."""
    return {"records": [_trace(50), _trace(100), _trace(101),
                        _trace(200)]}


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sidecars():
    _write(cli.PERSONALITY_DRIFT, _drift_fixture())
    _write(cli.COUNTERFACTUAL, _counterfactual_fixture())


def _rep(state=None):
    return personality_report(
        _state() if state is None else state,
        drift_path=cli.PERSONALITY_DRIFT,
        counterfactual_path=cli.COUNTERFACTUAL)


def _init_store(tick=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _personality_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_personality(argparse.Namespace())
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
    _seed_sidecars()
    rep = _rep()
    assert rep["tick"] == 200
    conduct = rep["conduct"]
    assert conduct["present"] is True
    assert conduct["lifetime_total"] == 21
    assert conduct["lifetime_counts"] == {
        "approach": 9, "explore": 9, "seek_contact": 3}
    assert conduct["lifetime_shares"] == {
        "approach": float(Fraction(3, 7)),
        "explore": float(Fraction(3, 7)),
        "seek_contact": float(Fraction(1, 7))}
    assert conduct["window_total"] == 21
    assert conduct["window_counts"] == {
        "approach": 9, "explore": 9, "seek_contact": 3}
    assert conduct["window_shares"] == {
        "approach": float(Fraction(3, 7)),
        "explore": float(Fraction(3, 7)),
        "seek_contact": float(Fraction(1, 7))}
    # Lifetime == window counts (21 == min(21, 100)): measured 0.0.
    assert conduct["drift_l1"] == 0.0
    half = conduct["half_split"]
    # Odd window: first floor(21/2)=10 rows, second the remaining 11.
    assert half["first_total"] == 10
    assert half["first_counts"] == {"approach": 6, "explore": 4}
    assert half["first_shares"] == {
        "approach": float(Fraction(3, 5)),
        "explore": float(Fraction(2, 5))}
    assert half["second_total"] == 11
    assert half["second_counts"] == {
        "approach": 3, "explore": 5, "seek_contact": 3}
    assert half["second_shares"] == {
        "approach": float(Fraction(3, 11)),
        "explore": float(Fraction(5, 11)),
        "seek_contact": float(Fraction(3, 11))}
    assert half["l1"] == float(Fraction(36, 55))
    # Disposition causal reach: 0.65 is at/above bypass, 0.649 below;
    # the authored curious_question habit is never counted.
    assert rep["formed_habit_count"] == 2
    assert rep["formed_at_or_above_bypass"] == 1
    assert [(r["key"], r["strength"], r["at_or_above_bypass"])
            for r in rep["formed_habits"]] == [
        ("formed:curiosity:explore", 0.65, True),
        ("formed:loneliness:seek_contact", 0.649, False)]
    assert rep["bypass_traces"] == {
        "present": True, "total_recorded": 4,
        "in_last_100_ticks": 2}
    assert rep["preferences"] == {"learned": 2, "authored": 1}
    # 0.501 is at floor (motivation's rule), stale exactly 50.
    assert rep["claims_at_floor"] == 1
    assert rep["claims_informative"] == 1
    by_key = {c["key"]: c for c in rep["claims"]}
    assert by_key["pattern:loneliness"]["confidence"] == 0.501
    assert by_key["pattern:loneliness"]["staleness"] == 50
    assert by_key["pattern:loneliness"]["at_floor"] is True
    assert by_key["pattern:curiosity"]["confidence"] == 0.59
    assert by_key["pattern:curiosity"]["staleness"] == 10
    assert by_key["pattern:curiosity"]["at_floor"] is False

    text = format_personality_report(rep)
    assert "personality (tick 200) — read-only" in text
    assert ("    lifetime conduct: 21 action-bearing ticks; shares: "
            "approach 0.4286 (9), explore 0.4286 (9), "
            "seek_contact 0.1429 (3)") in text
    assert ("    window conduct: 21 action-bearing ticks; shares: "
            "approach 0.4286 (9), explore 0.4286 (9), "
            "seek_contact 0.1429 (3)") in text
    assert ("    conduct drift L1 (window vs lifetime shares): "
            "0.0000") in text
    assert ("    window first half: 10 ticks; shares: "
            "approach 0.6000 (6), explore 0.4000 (4)") in text
    assert ("    window second half: 11 ticks; shares: "
            "approach 0.2727 (3), explore 0.4545 (5), "
            "seek_contact 0.2727 (3)") in text
    assert ("    window-half split L1 (first half vs second half): "
            "0.6545") in text
    assert ("    formed habits: 2 total, 1 at/above bypass "
            "threshold 0.65") in text
    assert ("      formed:curiosity:explore: strength 0.6500 "
            "(at/above bypass)") in text
    assert ("      formed:loneliness:seek_contact: strength 0.6490"
            in text)
    assert "curious_question" not in text
    assert ("    counterfactual bypass traces: 4 total recorded "
            "(retained; the sidecar keeps only the last 128 traces, "
            "so the total is recorded traces, not a lifetime count), "
            "2 in last 100 ticks") in text
    assert "  preferences: 2 learned, 1 authored" in text
    assert ("  narrative claims: 2 total, 1 at floor, "
            "1 informative") in text
    assert ("pattern:loneliness \"I am often lonely.\" confidence "
            "0.501, stale 50 ticks — at floor / uninformative"
            in text)
    assert ("pattern:curiosity \"I seek out new things.\" "
            "confidence 0.59, stale 10 ticks — informative") in text
    assert ("not evidence of felt personality; stylistic "
            "consistency is not measured here") in text
    # The context-conditioning gap is the explicit final line.
    assert text.rstrip("\n").splitlines()[-1] == (
        "  context conditioning: not recorded — window rows carry "
        "tick+action only, so situational variation cannot be "
        "separated from drift")


def test_floor_boundary_05011_is_informative():
    state = _state()
    state["engine"]["narrative"]["pattern:loneliness"][
        "confidence"] = 0.5011
    _seed_sidecars()
    rep = _rep(state)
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
            0.65)
        st.habits["formed:loneliness:seek_contact"] = Habit(
            "formed:loneliness:seek_contact", "loneliness",
            Action.SEEK_CONTACT, 0.649)
        st.preferences["learned:garden"] = Preference(
            "learned:garden", "garden", 0.4, 0.5, True, 3)
        st.preferences["learned:rain"] = Preference(
            "learned:rain", "rain", 0.4, 0.5, True, 3)
        st.narrative["pattern:loneliness"] = NarrativeClaim(
            "pattern:loneliness", "I am often lonely.", 0.501, 0.3,
            ("m1",), 150)
        st.narrative["pattern:curiosity"] = NarrativeClaim(
            "pattern:curiosity", "I seek out new things.", 0.59, 0.4,
            ("m2",), 190)
    _seed_sidecars()
    out = _personality_output()
    assert "personality (tick 200) — read-only" in out
    assert "    conduct drift L1 (window vs lifetime shares): 0.0000" \
        in out
    assert "    window-half split L1 (first half vs second half): " \
        "0.6545" in out
    assert ("    formed habits: 2 total, 1 at/above bypass "
            "threshold 0.65") in out
    assert (f"  preferences: {base_learned + 2} learned, "
            f"{base_authored} authored") in out
    assert "stale 50 ticks — at floor / uninformative" in out
    assert "2 in last 100 ticks" in out


# -- fitness 2: fresh / absent / present-empty / insufficient -----------------

def test_fresh_store_defined_empty_output_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _personality_output()
    assert "personality (tick 0) — read-only" in out
    assert ("    no conduct recorded — no personality-drift sidecar"
            in out)
    assert "insufficient window — no conduct recorded (0/20)" in out
    assert ("    counterfactual bypass traces: none — no "
            "counterfactual sidecar; 0 total recorded, 0 in last "
            "100 ticks") in out
    assert "    formed habits: none — 0 total, 0 at/above bypass" \
        in out
    assert "  narrative claims: none — 0 total, 0 at floor" in out
    assert not cli.PERSONALITY_DRIFT.exists()
    assert not cli.COUNTERFACTUAL.exists()
    assert _tree_snapshot(root) == before_tree, \
        "the report minted a file on a fresh store"


def test_absent_sidecars_defined_empty_dict():
    rep = _rep()
    assert rep["conduct"]["present"] is False
    assert rep["conduct"]["drift_l1"] is None
    assert rep["conduct"]["half_split"]["l1"] is None
    assert rep["bypass_traces"] == {
        "present": False, "total_recorded": 0,
        "in_last_100_ticks": 0}
    assert not cli.PERSONALITY_DRIFT.exists()
    assert not cli.COUNTERFACTUAL.exists()


def test_present_empty_sidecars_measured_zeros():
    _write(cli.PERSONALITY_DRIFT, {"lifetime": {}, "window": []})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    assert rep["conduct"]["present"] is True
    assert rep["conduct"]["lifetime_total"] == 0
    assert rep["conduct"]["window_total"] == 0
    assert rep["conduct"]["drift_l1"] is None
    assert rep["bypass_traces"] == {
        "present": True, "total_recorded": 0,
        "in_last_100_ticks": 0}
    text = format_personality_report(rep)
    assert "no personality-drift sidecar" not in text
    assert "no counterfactual sidecar" not in text
    assert ("    lifetime conduct: 0 action-bearing ticks; shares "
            "undefined — no conduct recorded (personality-drift "
            "sidecar present but empty)") in text
    assert "insufficient window (0/20)" in text
    assert ("    counterfactual bypass traces: 0 total recorded"
            in text)


def test_insufficient_window_never_quiet_zero():
    """19 window rows: shares still exact, drift and half-split
    insufficient (None), never 0.0000."""
    rows = [[182 + i, "approach"] for i in range(19)]
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 19}, "window": rows})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    assert rep["conduct"]["window_total"] == 19
    assert rep["conduct"]["window_shares"] == {"approach": 1.0}
    assert rep["conduct"]["drift_l1"] is None
    assert rep["conduct"]["half_split"]["l1"] is None
    text = format_personality_report(rep)
    assert "insufficient window (19/20)" in text
    assert "window-half split L1 (first half vs second half): " \
        "insufficient (19/20)" in text
    assert "drift L1 (window vs lifetime shares): 0.0000" not in text


def test_exactly_min_window_scores_zero_when_mixes_match():
    """20 rows, window mix == lifetime mix: drift is a measured
    0.0 (not insufficient), half split scores too."""
    rows = [[181 + i, "approach" if i < 10 else "explore"]
            for i in range(20)]
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 10, "explore": 10},
            "window": rows})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    assert rep["conduct"]["drift_l1"] == 0.0
    # First half all approach, second all explore: L1 = 2.0.
    assert rep["conduct"]["half_split"]["l1"] == 2.0
    text = format_personality_report(rep)
    assert "conduct drift L1 (window vs lifetime shares): 0.0000" \
        in text
    assert "window-half split L1 (first half vs second half): " \
        "2.0000" in text


def test_drift_nonzero_full_window_under_larger_lifetime():
    """Writer-producible nonzero drift: lifetime 200 (at most
    tick + 1 = 201 at store tick 200, critic r2), window the
    retained last 100 rows (approach 50, explore 50). Lifetime
    shares 1/2, 1/4, 1/4; window shares 1/2, 1/2, 0; L1 = 0.5."""
    rows = [[101 + i, "approach" if i < 50 else "explore"]
            for i in range(100)]
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"approach": 100, "explore": 50,
                         "seek_contact": 50},
            "window": rows})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    assert rep["conduct"]["lifetime_total"] == 200
    assert rep["conduct"]["window_total"] == 100
    assert rep["conduct"]["drift_l1"] == float(Fraction(1, 2))
    assert rep["conduct"]["half_split"]["l1"] == 2.0


def test_stored_deadband_margin_legitimate_for_both_channels():
    """Stored margin exactly 0.12 = round(raw, 4) for raw on either
    side of the deadband, so both channels accept it; strictly
    wrong-side stored margins reject (critic r1 coherence)."""
    _write(cli.PERSONALITY_DRIFT, _drift_fixture())
    # Each channel needs its own writer-producible trace shape
    # (critic r2 options coherence): need/curiosity chose ask,
    # forwent explore; pressure/trust options are (answer,
    # approach, ask), so chose approach, forwent answer.
    shapes = {
        "need": _trace(150),
        "pressure": {**_trace(150), "trigger_channel": "pressure",
                     "habit_key": "formed:trust:approach",
                     "chosen_action": "approach",
                     "foregone_action": "answer"},
    }
    for channel, shape in shapes.items():
        _write(cli.COUNTERFACTUAL, {"records": [
            {**shape, "margin": 0.12}]})
        assert _rep()["bypass_traces"]["total_recorded"] == 1
    for channel, margin in [("need", 0.1201), ("pressure", 0.1199)]:
        _write(cli.COUNTERFACTUAL, {"records": [
            {**shapes[channel], "margin": margin}]})
        with pytest.raises(
                ValueError, match="malformed counterfactual"):
            _rep()


# -- fitness 3: malformed fails loud, no partial report -----------------------

def _bad_states():
    def mutate(fn):
        state = _state()
        fn(state)
        return state

    return {
        "not-object": [],
        "missing-engine": mutate(lambda s: s.pop("engine")),
        "engine-not-object": mutate(lambda s: s.update(engine=[])),
        "bad-tick": mutate(lambda s: s["engine"].update(tick=-1)),
        "bool-tick": mutate(lambda s: s["engine"].update(tick=True)),
        "float-tick": mutate(lambda s: s["engine"].update(tick=1.5)),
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
        "habit-strength-above-cap": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(strength=0.99)),
        "habit-strength-below-floor": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(strength=0.1)),
        "habit-action-not-real": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(action="dance")),
        "formed-key-mismatch": mutate(
            lambda s: s["engine"]["habits"][
                "formed:curiosity:explore"].update(action="answer")),
        "missing-preferences": mutate(
            lambda s: s["engine"].pop("preferences")),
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
        "claim-nan-confidence": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(
                    confidence=float("nan"))),
        "claim-confidence-above-1": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(confidence=1.5)),
        "claim-future-updated-tick": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].update(updated_tick=201)),
        "claim-missing-proposition": mutate(
            lambda s: s["engine"]["narrative"][
                "pattern:loneliness"].pop("proposition")),
    }


def test_malformed_state_raises_value_error():
    _seed_sidecars()
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed store"):
            _rep(state)


def _bad_drift_sidecars():
    good = _drift_fixture()

    def variant(**changes):
        payload = copy.deepcopy(good)
        payload.update(changes)
        return json.dumps(payload)

    return {
        "bad-json": "{not json",
        "truncated-json": '{"lifetime": {',
        "non-object": "[]",
        "missing-lifetime": json.dumps({"window": []}),
        "missing-window": json.dumps({"lifetime": {}}),
        "extra-field": variant(extra=1),
        "lifetime-not-object": variant(lifetime=[]),
        "window-not-list": variant(window={}),
        "lifetime-unknown-action": variant(
            lifetime={"dance": 21}),
        "lifetime-zero-count": variant(
            lifetime={"approach": 0, "explore": 9,
                      "seek_contact": 3}),
        "lifetime-negative-count": variant(
            lifetime={"approach": -9, "explore": 9,
                      "seek_contact": 3}),
        "lifetime-bool-count": variant(
            lifetime={"approach": True, "explore": 9,
                      "seek_contact": 3}),
        "lifetime-float-count": variant(
            lifetime={"approach": 9.0, "explore": 9,
                      "seek_contact": 3}),
        "window-row-not-pair": variant(window=[[180]]),
        "window-row-triple": variant(
            window=[[180, "approach", "extra"]]),
        "window-row-not-list": variant(window=[180]),
        "window-bool-tick": variant(window=[[True, "approach"]]),
        "window-float-tick": variant(window=[[180.0, "approach"]]),
        "window-negative-tick": variant(window=[[-1, "approach"]]),
        "window-future-tick": variant(window=[[201, "approach"]]),
        "window-duplicate-tick": variant(
            window=[[180, "approach"], [180, "explore"]]),
        "window-decreasing-tick": variant(
            window=[[181, "approach"], [180, "explore"]]),
        "window-unknown-action": variant(window=[[180, "dance"]]),
        "window-empty-action": variant(window=[[180, ""]]),
        "window-int-action": variant(window=[[180, 7]]),
        "window-over-cap": variant(
            lifetime={"approach": 200},
            window=[[100 + i, "approach"] for i in range(101)]),
        # Total still 21 == window length, so only the per-action
        # suffix invariant bites (window approach 9 > lifetime 5).
        "window-count-past-lifetime": variant(
            lifetime={"approach": 5, "explore": 13,
                      "seek_contact": 3}),
        "window-action-not-in-lifetime": variant(
            lifetime={"explore": 18, "seek_contact": 3}),
        "lifetime-without-window": variant(window=[]),
        "window-without-lifetime": variant(lifetime={}),
        "deep-nesting": "[" * 5000 + "]" * 5000,
    }


def test_malformed_drift_sidecar_raises_value_error():
    _write(cli.COUNTERFACTUAL, _counterfactual_fixture())
    for name, text in _bad_drift_sidecars().items():
        cli.PERSONALITY_DRIFT.write_text(text, encoding="utf-8")
        with pytest.raises(
                ValueError, match="malformed personality-drift"):
            _rep()


def _bad_counterfactual_sidecars():
    good = _trace(150)

    def records(*traces):
        return json.dumps({"records": list(traces)})

    bad = {
        "bad-json": "{not json",
        "non-object": "[]",
        "missing-records": "{}",
        "records-not-list": json.dumps({"records": {}}),
        "record-not-object": records("x"),
        "extra-field": records({**good, "extra": 1}),
        "missing-field": records(
            {k: v for k, v in good.items() if k != "margin"}),
        "bool-tick": records({**good, "tick": True}),
        "negative-tick": records({**good, "tick": -1}),
        "float-tick": records({**good, "tick": 1.5}),
        "future-tick": records({**good, "tick": 201}),
        "duplicate-tick": records(good, dict(good)),
        "decreasing-tick": records(_trace(150), _trace(149)),
        "empty-habit-key": records({**good, "habit_key": ""}),
        "unknown-channel": records(
            {**good, "trigger_channel": "concern"}),
        "chosen-not-action": records(
            {**good, "chosen_action": "dance"}),
        "foregone-not-action": records(
            {**good, "foregone_action": "dance"}),
        "chosen-equals-foregone": records(
            {**good, "foregone_action": "ask"}),
        "string-margin": records({**good, "margin": "big"}),
        "bool-margin": records({**good, "margin": True}),
        "margin-not-4dp": records({**good, "margin": 0.12345}),
        "nan-margin": (
            '{"records": [{"tick": 150, "habit_key": "h", '
            '"trigger_channel": "need", "chosen_action": "ask", '
            '"foregone_action": "explore", '
            '"dominant_need": "curiosity", '
            '"dominant_pressure": "p", "margin": NaN}]}'),
        "huge-int-margin": records({**good, "margin": 10 ** 400}),
        "over-cap": records(*[_trace(i) for i in range(129)]),
        "deep-nesting": "[" * 5000 + "]" * 5000,
    }
    return bad


def test_malformed_counterfactual_sidecar_raises_value_error():
    _write(cli.PERSONALITY_DRIFT, _drift_fixture())
    for name, text in _bad_counterfactual_sidecars().items():
        cli.COUNTERFACTUAL.write_text(text, encoding="utf-8")
        with pytest.raises(
                ValueError, match="malformed counterfactual"):
            _rep()


def test_malformed_raises_before_any_cli_output(capsys):
    """A malformed sidecar raises before a single report line is
    printed — never a partial report."""
    _init_store(tick=200)
    _seed_sidecars()
    capsys.readouterr()  # drain the init banner
    cli.PERSONALITY_DRIFT.write_text(
        json.dumps({"lifetime": {"dance": 3},
                    "window": [[200, "dance"]]}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="personality-drift"):
        cli.cmd_personality(argparse.Namespace())
    assert capsys.readouterr().out == ""
    _write(cli.PERSONALITY_DRIFT, _drift_fixture())
    cli.COUNTERFACTUAL.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="counterfactual"):
        cli.cmd_personality(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_newline_strings_render_one_line_dict_verbatim():
    state = _state()
    state["engine"]["narrative"]["pattern:loneliness"][
        "proposition"] = "often\r\nlonely\\nreally \"quoted\""
    _seed_sidecars()
    rep = _rep(state)
    claim = {c["key"]: c for c in rep["claims"]}[
        "pattern:loneliness"]
    assert claim["proposition"] == "often\r\nlonely\\nreally \"quoted\""
    text = format_personality_report(rep)
    # CRLF escapes as both, the literal backslash-n stays distinct
    # from an escaped newline, and the quote cannot forge a suffix.
    assert "often\\r\\nlonely\\\\nreally \\u0022quoted\\u0022" in text
    assert "\r" not in text
    text.encode("utf-8")


# -- fitness 4: read-only sweep, dream isolation, determinism -----------------

def test_readonly_sweep_payload_and_sidecars_byte_identical():
    """personality (twice) plus sibling read-only reports never
    write: payload content byte-identical, every sidecar
    byte-identical, no file created or removed, no .tmp shadow.
    Scoped to payload content, per the CLI-construction genome
    item."""
    _init_store(tick=200)
    _seed_sidecars()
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

    out1 = _run(cli.cmd_personality, argparse.Namespace())
    out2 = _run(cli.cmd_personality, argparse.Namespace())
    _run(cli.cmd_learning, argparse.Namespace())
    _run(cli.cmd_decisions, argparse.Namespace())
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
    _seed_sidecars()
    root = Path(cli.PERSONALITY_DRIFT).parent
    before = _sidecar_bytes(root)
    rep1 = _rep(copy.deepcopy(_state()))
    rep2 = _rep(copy.deepcopy(_state()))
    assert rep1 == rep2
    assert format_personality_report(rep1) == \
        format_personality_report(rep2)
    assert _sidecar_bytes(root) == before


def test_dream_ticks_leave_inputs_and_report_untouched():
    """Dream ticks freeze body/tick/conduct: the sidecars stay
    byte-identical, no sidecar is minted, and the whole report —
    tick, conduct, habits, traces, preferences, claims — is
    unchanged. Only dreams/*.log fragments and an inbox prompt may
    appear as new files (the dream mechanism's own output)."""
    subject = _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)

    def _rep_live():
        live = cli._subject()
        return personality_report(
            live.inspect(),
            drift_path=cli.PERSONALITY_DRIFT,
            counterfactual_path=cli.COUNTERFACTUAL)

    before = _rep_live()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars, \
        "a dream tick wrote a sidecar!"
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    assert _rep_live() == before


def test_insertion_order_does_not_change_report_text():
    """Same habits/claims/lifetime in a different map order ->
    byte-identical text: everything sorts by name/key."""
    _seed_sidecars()
    text1 = format_personality_report(_rep())
    state = _state()
    for section in ("habits", "preferences", "narrative"):
        items = list(state["engine"][section].items())
        state["engine"][section] = dict(reversed(items))
    drift = _drift_fixture()
    drift["lifetime"] = dict(reversed(list(drift["lifetime"].items())))
    _write(cli.PERSONALITY_DRIFT, drift)
    assert format_personality_report(_rep(state)) == text1


# -- fitness 5: CLI surface ----------------------------------------------------

def test_help_lists_personality(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "personality" in capsys.readouterr().out


def test_no_shadowing_cmd_personality():
    """Exactly one cmd_personality definition; exactly one argparse
    registration (regression genome: shadowing definitions)."""
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_personality(") == 1
    assert src.count('add_parser("personality"') == 1
