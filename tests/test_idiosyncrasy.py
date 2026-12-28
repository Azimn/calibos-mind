"""Tests for the idiosyncrasy inventory (Domain 29).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
idiosyncrasy-spec-2026-12-27.md (2026-12-27).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/idiosyncrasy.py — a read-only
stable-differentiation inventory over seven channels (conduct,
formed habits, authored habits, learned preferences, authored
preferences, narrative claims, relationships), each mechanically
classified differentiated / identical-template / single / none /
at-floor from its measured values, reusing personality_report
conduct, learning/development habit/preference/claim validators,
and relationships familiarity. It installs no quirk, eccentricity,
grudge, or bias as theater, and never claims idiosyncrasy proven.

Fitness functions under test:
  1. Seeded store -> every number/classification exact, agreement
     with personality/development/relationships on the same state.
  2. Classification matrix: differentiated / identical-template /
     single / none / at-floor incl. equal-share conduct,
     same-strength-different-last-used formed habits, authored
     template rule, valence-sign boundaries, int/float equality
     and exact large-int distinct counting.
  3. Fresh/absent/present-empty defined, nothing minted;
     undefined values named, never quiet zeros.
  4. Malformed payload/sidecar (missing sections, wrong types,
     bool-as-int, non-finite incl. unread extra fields,
     duplicate keys, future ticks, non-string keys) ->
     ValueError before any line; CLI zero stdout, no writes.
  5. Preference target, claim text, person names never rendered
     nor carried in the dict.
  6. Read-only byte-identical incl. sidecars, no .tmp; dream
     isolation; determinism / order independence.
  7. --help lists idiosyncrasy; exactly one cmd definition and
     one parser registration (shadowing genome).
  8. Full suite green (run separately).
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.development import development_report
from calibos_mind.idiosyncrasy import (
    format_idiosyncrasy_report,
    idiosyncrasy_report,
)
from calibos_mind.personality_report import personality_report
from calibos_mind.relationships import relationships_report


# -- fixtures ---------------------------------------------------------------

def _habit(key, trigger, action, strength, last_used=-10000):
    return {"key": key, "trigger": trigger, "action": action,
            "strength": strength, "cooldown": 0,
            "last_used_tick": last_used}


def _pref(key, target, valence, confidence, learned, updated=0):
    return {"key": key, "target": target, "valence": valence,
            "confidence": confidence, "learned": learned,
            "updated_tick": updated}


def _claim(key, confidence, updated=0):
    return {"key": key, "proposition": "ZXQCLAIM proposition.",
            "confidence": confidence, "valence": 0.2,
            "evidence_memory_ids": ["m1"], "updated_tick": updated}


def _state():
    """Seeded snapshot at tick 200. Hand counts: formed habits 3
    (0.70 last 190 at/above bypass, 0.62 never used, 0.34 last
    150); authored habits 2 both 0.64; learned preferences 5,
    4 distinct pairs, signs +3/-1/0, updated min 49 max 170
    (30 since); authored preferences 2, 1 distinct pair; claims
    3, 3 distinct confidences, 2 at floor; relationships 4, all
    familiarity 0.055 (1 distinct)."""
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "authored_one": _habit(
                    "authored_one", "curiosity", "explore", 0.64),
                "authored_two": _habit(
                    "authored_two", "attachment", "approach", 0.64),
                "formed:attachment:approach": _habit(
                    "formed:attachment:approach", "attachment",
                    "approach", 0.70, 190),
                "formed:loneliness:seek_contact": _habit(
                    "formed:loneliness:seek_contact", "loneliness",
                    "seek_contact", 0.62),
                "formed:hunger:seek_contact": _habit(
                    "formed:hunger:seek_contact", "hunger",
                    "seek_contact", 0.34, 150),
            },
            "preferences": {
                "seed:zxqtea": _pref(
                    "seed:zxqtea", "zxqtea", 0.4, 0.5, False),
                "seed:zxqquiet": _pref(
                    "seed:zxqquiet", "zxqquiet", 0.4, 0.5, False),
                "learned:zxqalpha": _pref(
                    "learned:zxqalpha", "zxqalpha", 0.4, 0.5,
                    True, 49),
                "learned:zxqbeta": _pref(
                    "learned:zxqbeta", "zxqbeta", 0.4, 0.5,
                    True, 50),
                "learned:zxqgamma": _pref(
                    "learned:zxqgamma", "zxqgamma", -0.2, 0.5,
                    True, 150),
                "learned:zxqdelta": _pref(
                    "learned:zxqdelta", "zxqdelta", 0, 0.9,
                    True, 170),
                "learned:zxqepsilon": _pref(
                    "learned:zxqepsilon", "zxqepsilon", 1, 1,
                    True, 170),
            },
            "narrative": {
                "pattern:loneliness": _claim(
                    "pattern:loneliness", 0.501, 150),
                "pattern:music": _claim("pattern:music", 0.5, 170),
                "pattern:curiosity": _claim(
                    "pattern:curiosity", 0.5011, 190),
            },
            "relationships": {
                f"zxqperson{i}": {"familiarity": 0.055,
                                  "last_contact_tick": 10 * i}
                for i in range(1, 5)},
            "concerns": {},
            "unresolved": [],
        },
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": [
            {"id": "g1", "tick": 200, "source": "thought",
             "generated_by": "cognition"}]},
        "trace": [],
    }


def _empty_state(tick=0):
    return {
        "engine": {"tick": tick, "habits": {}, "preferences": {},
                   "narrative": {}, "relationships": {},
                   "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": []},
        "trace": [],
    }


def _drift(tmp_path, lifetime=None, window_counts=None,
           window_start=101):
    """Conduct sidecar. Default seeded: lifetime approach 90,
    seek_contact 40, explore 20 (total 150; shares .6/.2667/.1333);
    window 100 rows ticks 101..200, approach 50, seek_contact 30,
    explore 20 (shares .5/.3/.2); drift L1 = .1+.0333+.0667 = .2.
    Top action approach, share .6."""
    if lifetime is None:
        lifetime = {"approach": 90, "seek_contact": 40,
                    "explore": 20}
    if window_counts is None:
        window_counts = {"approach": 50, "seek_contact": 30,
                         "explore": 20}
    actions = []
    for action in sorted(window_counts):
        actions.extend([action] * window_counts[action])
    window = [[window_start + i, action]
              for i, action in enumerate(actions)]
    path = tmp_path / "personality-drift.json"
    path.write_text(json.dumps(
        {"lifetime": lifetime, "window": window}),
        encoding="utf-8")
    return path


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


class _Weights:
    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return 1.0


# -- fitness 1: seeded hand counts -------------------------------------------

def test_seeded_report_exact(tmp_path):
    rep = idiosyncrasy_report(_state(), drift_path=_drift(tmp_path))
    assert rep["tick"] == 200
    conduct = rep["conduct"]
    assert conduct["present"] is True
    assert conduct["lifetime_total"] == 150
    assert conduct["lifetime_counts"] == {
        "approach": 90, "explore": 20, "seek_contact": 40}
    assert conduct["lifetime_shares"]["approach"] == \
        pytest.approx(0.6)
    assert conduct["window_total"] == 100
    assert conduct["window_counts"] == {
        "approach": 50, "explore": 20, "seek_contact": 30}
    assert conduct["actions_present"] == [
        "approach", "explore", "seek_contact"]
    assert conduct["top_actions"] == ["approach"]
    assert conduct["top_share"] == pytest.approx(0.6)
    assert conduct["drift_l1"] == pytest.approx(0.2)
    assert conduct["classification"] == "differentiated"

    formed = rep["formed_habits"]
    assert formed["count"] == 3
    assert formed["distinct_strength_count"] == 3
    assert formed["strength_values"] == [0.34, 0.62, 0.7]
    assert formed["strength_min"] == 0.34
    assert formed["strength_max"] == 0.7
    assert formed["distinct_last_used_count"] == 3
    assert formed["last_used_values"] == [150, 190]
    assert formed["never_used_count"] == 1
    assert formed["at_or_above_bypass"] == 1
    assert formed["classification"] == "differentiated"

    authored = rep["authored_habits"]
    assert authored == {"count": 2, "distinct_strength_count": 1,
                        "classification": "identical-template"}

    learned = rep["learned_preferences"]
    assert learned["count"] == 5
    assert learned["distinct_pair_count"] == 4
    assert learned["valence_signs"] == {
        "positive": 3, "negative": 1, "zero": 1}
    assert learned["min_updated_tick"] == 49
    assert learned["max_updated_tick"] == 170
    assert learned["ticks_since_max"] == 30
    assert learned["classification"] == "differentiated"

    authored_prefs = rep["authored_preferences"]
    assert authored_prefs["count"] == 2
    assert authored_prefs["distinct_pair_count"] == 1
    assert authored_prefs["valence_signs"] == {
        "positive": 2, "negative": 0, "zero": 0}
    assert authored_prefs["classification"] == "identical-template"

    claims = rep["narrative_claims"]
    assert claims == {"count": 3, "distinct_confidence_count": 3,
                      "at_floor": 2,
                      "classification": "differentiated"}

    rels = rep["relationships"]
    assert rels == {"count": 4, "distinct_familiarity_count": 1,
                    "familiarity_values": [0.055],
                    "classification": "identical-template"}

    assert rep["summary"]["channel_count"] == 7
    assert rep["summary"]["by_classification"] == {
        "differentiated": 4, "identical-template": 3,
        "single": 0, "none": 0, "at-floor": 0}


def test_seeded_text_and_no_private_leak(tmp_path):
    rep = idiosyncrasy_report(_state(), drift_path=_drift(tmp_path))
    out = format_idiosyncrasy_report(rep)
    assert "idiosyncrasy (tick 200) — read-only" in out
    assert "does not prove idiosyncrasy" in out
    assert "conduct [differentiated]:" in out
    assert "lifetime conduct: 150 action-bearing ticks" in out
    assert "approach 0.6000 (90)" in out
    assert "window conduct: 100 action-bearing ticks" in out
    assert "top action(s): approach; top-action share 0.6000" in out
    assert "window-vs-lifetime drift L1: 0.2000" in out
    assert "formed habits [differentiated]: 3 total" in out
    assert "distinct strengths: 3 (0.34, 0.62, 0.7; range 0.34–0.7)" in out
    assert "distinct last-used: 3 (150, 190, never used x1)" in out
    assert "at/above bypass threshold 0.65: 1" in out
    assert ('"formed:loneliness:seek_contact": strength 0.6200, '
            'never used') in out
    assert "-10000" not in out
    assert ("authored habits [identical-template]: 2 total "
            "(initialization, not traceable history); distinct "
            "strengths: 1") in out
    assert "learned preferences [differentiated]: 5 total" in out
    assert "distinct (valence, confidence) pairs: 4" in out
    assert "valence signs: positive 3, negative 1, zero 1" in out
    assert "updated_tick min 49, max 170, 30 ticks since" in out
    assert "narrative claims [differentiated]: 3 total" in out
    assert "distinct confidences: 3; at floor: 2" in out
    assert ("relationships [identical-template]: 4 total; "
            "distinct familiarity values: 1 (0.055)") in out
    assert ("summary: 7 channels — differentiated 4, "
            "identical-template 3, single 0, none 0, at-floor 0"
            ) in out
    assert "not a score of individuality" in out
    # Gap lines: all six, recency tracks the measured 30.
    assert "gaps (unmeasured, not passed):" in out
    assert "no comparable agent given different benign" in out
    assert "live twin is Jay-gated" in out
    assert "surface vocabulary is uncontrolled" in out
    assert "not traceable-history differentiation" in out
    assert "most recent learned-preference update was 30 ticks ago" in out
    assert "cross-context coherence is unmeasured" in out
    assert "injected oddity would be theater and is refused" in out
    # Preference target, claim text, person names never rendered,
    # nor carried in the dict.
    for leak in ("ZXQCLAIM", "zxqalpha", "zxqtea", "zxqperson",
                 "pattern:music"):
        assert leak not in out
        assert leak not in repr(rep)


def test_agrees_with_personality_development_relationships(tmp_path):
    state = _state()
    drift = _drift(tmp_path)
    rep = idiosyncrasy_report(state, drift_path=drift)
    pers = personality_report(state, drift_path=drift,
                              counterfactual_path=None)
    dev = development_report(state, _Weights())
    rel = relationships_report(state)
    assert rep["conduct"]["lifetime_counts"] == \
        pers["conduct"]["lifetime_counts"]
    assert rep["conduct"]["lifetime_shares"] == \
        pers["conduct"]["lifetime_shares"]
    assert rep["conduct"]["window_counts"] == \
        pers["conduct"]["window_counts"]
    assert rep["conduct"]["drift_l1"] == pers["conduct"]["drift_l1"]
    assert rep["formed_habits"]["count"] == \
        pers["formed_habit_count"] == dev["habits"]["formed_count"]
    assert rep["formed_habits"]["at_or_above_bypass"] == \
        pers["formed_at_or_above_bypass"]
    assert rep["authored_habits"]["count"] == \
        dev["habits"]["authored_count"]
    assert rep["learned_preferences"]["count"] == \
        dev["preferences"]["learned"]
    assert rep["authored_preferences"]["count"] == \
        dev["preferences"]["authored"]
    assert rep["learned_preferences"]["max_updated_tick"] == \
        dev["preferences"]["learned_max_updated_tick"]
    assert rep["learned_preferences"]["ticks_since_max"] == \
        dev["preferences"]["learned_ticks_since_most_recent"]
    assert rep["narrative_claims"]["count"] == dev["claims"]["count"]
    assert rep["narrative_claims"]["at_floor"] == \
        dev["claims"]["at_floor"] == pers["claims_at_floor"]
    assert rep["relationships"]["count"] == rel["n_relationships"]
    assert rep["relationships"]["familiarity_values"] == sorted(
        {r["familiarity"] for r in rel["rows"]})


# -- fitness 2: classification matrix -----------------------------------------

def test_fresh_all_none_undefined_nothing_minted(tmp_path):
    absent = tmp_path / "nope.json"
    rep = idiosyncrasy_report(_empty_state(), drift_path=absent)
    assert rep["summary"]["by_classification"] == {
        "differentiated": 0, "identical-template": 0, "single": 0,
        "none": 7, "at-floor": 0}
    assert rep["conduct"]["present"] is False
    assert rep["conduct"]["top_share"] is None
    assert rep["conduct"]["drift_l1"] is None
    assert rep["formed_habits"]["strength_min"] is None
    assert rep["learned_preferences"]["ticks_since_max"] is None
    assert not absent.exists(), "absent sidecar minted!"
    out = format_idiosyncrasy_report(rep)
    assert "no personality-drift sidecar (absent, not present-empty)" in out
    assert "top action share: undefined" in out
    assert "drift L1: undefined — insufficient window (0/20)" in out
    assert "formed habits [none]: none — 0 total" in out
    assert "range undefined" in out
    assert "no learned preferences exist" in out
    assert "gaps (unmeasured, not passed):" in out
    assert "injected oddity would be theater and is refused" in out


def test_present_empty_drift_distinct_from_absent(tmp_path):
    path = tmp_path / "personality-drift.json"
    path.write_text('{"lifetime": {}, "window": []}',
                    encoding="utf-8")
    rep = idiosyncrasy_report(_empty_state(), drift_path=path)
    assert rep["conduct"]["present"] is True
    assert rep["conduct"]["classification"] == "none"
    out = format_idiosyncrasy_report(rep)
    assert "sidecar present but empty" in out
    assert "no personality-drift sidecar" not in out


def test_single_everywhere(tmp_path):
    state = _empty_state(tick=10)
    eng = state["engine"]
    eng["habits"] = {
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.7, 5),
        "authored_one": _habit(
            "authored_one", "curiosity", "explore", 0.64),
    }
    eng["preferences"] = {
        "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                              True, 3),
        "seed:zxqb": _pref("seed:zxqb", "zxqb", -0.4, 0.5, False),
    }
    eng["narrative"] = {"pattern:x": _claim("pattern:x", 0.8, 2)}
    eng["relationships"] = {
        "zxqperson": {"familiarity": 0.5, "last_contact_tick": 1}}
    drift = _drift(tmp_path, lifetime={"approach": 1},
                   window_counts={"approach": 1}, window_start=0)
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["summary"]["by_classification"]["single"] == 7
    # One window row: drift undefined, never a quiet zero.
    assert rep["conduct"]["drift_l1"] is None
    out = format_idiosyncrasy_report(rep)
    assert "insufficient window (1/20)" in out
    assert "top action(s): approach; top-action share 1.0000" in out


def test_identical_template_everywhere(tmp_path):
    state = _empty_state(tick=10)
    eng = state["engine"]
    eng["habits"] = {
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.5, 5),
        "formed:hunger:approach": _habit(
            "formed:hunger:approach", "hunger", "approach", 0.5, 5),
        # Authored: identical strengths, different last-used —
        # still identical-template per the spec rule.
        "authored_one": _habit(
            "authored_one", "curiosity", "explore", 0.64, 1),
        "authored_two": _habit(
            "authored_two", "attachment", "approach", 0.64, 9),
    }
    eng["preferences"] = {
        # Learned classification includes updated_tick (critic
        # r1), so identical-template needs identical triples.
        "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                              True, 3),
        "learned:zxqb": _pref("learned:zxqb", "zxqb", 0.4, 0.5,
                              True, 3),
        "seed:zxqc": _pref("seed:zxqc", "zxqc", -0.4, 0.5, False),
        "seed:zxqd": _pref("seed:zxqd", "zxqd", -0.4, 0.5, False),
    }
    eng["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.8, 2),
        "pattern:y": _claim("pattern:y", 0.8, 3),
    }
    eng["relationships"] = {
        "zxqp1": {"familiarity": 0.5, "last_contact_tick": 1},
        "zxqp2": {"familiarity": 0.5, "last_contact_tick": 2},
    }
    # Equal lifetime counts across two actions: identical shares.
    drift = _drift(tmp_path,
                   lifetime={"approach": 2, "explore": 2},
                   window_counts={"approach": 2, "explore": 2},
                   window_start=0)
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["summary"]["by_classification"] == {
        "differentiated": 0, "identical-template": 7,
        "single": 0, "none": 0, "at-floor": 0}
    assert rep["conduct"]["top_actions"] == ["approach", "explore"]
    assert rep["conduct"]["top_share"] == pytest.approx(0.5)


def test_at_floor_claims_override_distinctness():
    state = _empty_state(tick=10)
    # Distinct confidences inside the floor band: still at-floor.
    state["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.5, 2),
        "pattern:y": _claim("pattern:y", 0.501, 3),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["narrative_claims"] == {
        "count": 2, "distinct_confidence_count": 2, "at_floor": 2,
        "classification": "at-floor"}
    # A single at-floor claim is at-floor, not single.
    state["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.5, 2)}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["narrative_claims"]["classification"] == "at-floor"
    # Mixed: one at floor, one informative -> differentiated.
    state["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.5, 2),
        "pattern:y": _claim("pattern:y", 0.9, 3),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["narrative_claims"]["classification"] == \
        "differentiated"
    assert rep["narrative_claims"]["at_floor"] == 1


def test_formed_same_strength_different_last_used_differentiated():
    state = _empty_state(tick=10)
    state["engine"]["habits"] = {
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.5, 5),
        "formed:hunger:approach": _habit(
            "formed:hunger:approach", "hunger", "approach", 0.5),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    formed = rep["formed_habits"]
    assert formed["distinct_strength_count"] == 1
    assert formed["distinct_last_used_count"] == 2
    assert formed["classification"] == "differentiated"


def test_authored_distinct_strengths_labelled_initialization():
    state = _empty_state(tick=10)
    state["engine"]["habits"] = {
        "authored_one": _habit(
            "authored_one", "curiosity", "explore", 0.64),
        "authored_two": _habit(
            "authored_two", "attachment", "approach", 0.5),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["classification"] == \
        "differentiated"
    out = format_idiosyncrasy_report(rep)
    assert ("authored habits [differentiated]: 2 total "
            "(initialization, not traceable history)") in out


def test_valence_sign_boundaries_and_pair_equality():
    state = _empty_state(tick=10)
    state["engine"]["preferences"] = {
        # -0.0 and 0 are the same pair and both zero sign.
        "learned:zxqa": _pref("learned:zxqa", "zxqa", -0.0, 0.5,
                              True, 1),
        "learned:zxqb": _pref("learned:zxqb", "zxqb", 0, 0.5,
                              True, 2),
        # int/float equality: (1, 1) == (1.0, 1.0) one pair.
        "learned:zxqc": _pref("learned:zxqc", "zxqc", 1, 1,
                              True, 3),
        "learned:zxqd": _pref("learned:zxqd", "zxqd", 1.0, 1.0,
                              True, 4),
        "learned:zxqe": _pref("learned:zxqe", "zxqe", -1e-9, 0.5,
                              True, 5),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    learned = rep["learned_preferences"]
    assert learned["distinct_pair_count"] == 3
    assert learned["valence_signs"] == {
        "positive": 2, "negative": 1, "zero": 2}


def test_exact_distinct_counting_large_ints():
    state = _empty_state(tick=10)
    # Authored strengths: float() would collapse 2**60 and
    # 2**60+1; exact counting must not.
    state["engine"]["habits"] = {
        "authored_one": _habit(
            "authored_one", "curiosity", "explore", 2 ** 60),
        "authored_two": _habit(
            "authored_two", "attachment", "approach", 2 ** 60 + 1),
    }
    # Familiarity likewise; and 1 vs 1.0 collapses by equality.
    state["engine"]["relationships"] = {
        "zxqp1": {"familiarity": 2 ** 60, "last_contact_tick": 1},
        "zxqp2": {"familiarity": 2 ** 60 + 1,
                  "last_contact_tick": 2},
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["distinct_strength_count"] == 2
    assert rep["authored_habits"]["classification"] == \
        "differentiated"
    assert rep["relationships"]["distinct_familiarity_count"] == 2
    assert rep["relationships"]["familiarity_values"] == [
        2 ** 60, 2 ** 60 + 1]
    state["engine"]["relationships"] = {
        "zxqp1": {"familiarity": 1, "last_contact_tick": 1},
        "zxqp2": {"familiarity": 1.0, "last_contact_tick": 2},
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["relationships"]["distinct_familiarity_count"] == 1
    assert rep["relationships"]["classification"] == \
        "identical-template"
    # Claim confidence int/float equality.
    state["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 1, 2),
        "pattern:y": _claim("pattern:y", 1.0, 3),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["narrative_claims"]["distinct_confidence_count"] == 1
    assert rep["narrative_claims"]["classification"] == \
        "identical-template"


def test_classification_tracks_printed_window_and_recency(tmp_path):
    """Critic r1: labels track every printed measured value.
    Equal lifetime counts with a differentiated window are
    differentiated; identical learned pairs updated at
    different ticks are differentiated."""
    state = _empty_state(tick=1000)
    drift = _drift(tmp_path,
                   lifetime={"approach": 500, "explore": 500},
                   window_counts={"approach": 99, "explore": 1},
                   window_start=901)
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["conduct"]["distinct_lifetime_window_pair_count"] == 2
    assert rep["conduct"]["classification"] == "differentiated"
    state = _empty_state(tick=200)
    state["engine"]["preferences"] = {
        "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                              True, 5),
        "learned:zxqb": _pref("learned:zxqb", "zxqb", 0.4, 0.5,
                              True, 195),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    learned = rep["learned_preferences"]
    assert learned["distinct_pair_count"] == 1
    assert learned["distinct_triple_count"] == 2
    assert learned["classification"] == "differentiated"


def test_equal_values_render_canonically():
    """Critic r1: equal familiarity spellings (1/1.0, -0.0/0.0,
    2/2.0) render one canonical representative whichever
    unrendered person holds which. Large ints stay exact."""
    for pair, rendered in (((1, 1.0), "(1)"), ((-0.0, 0.0), "(0.0)"),
                           ((2, 2.0), "(2)")):
        texts = []
        for first, second in (pair, pair[::-1]):
            state = _empty_state(tick=10)
            state["engine"]["relationships"] = {
                "zxqaaa": {"familiarity": first,
                           "last_contact_tick": 1},
                "zxqbbb": {"familiarity": second,
                           "last_contact_tick": 2},
            }
            out = format_idiosyncrasy_report(
                idiosyncrasy_report(state, drift_path=None))
            assert f"distinct familiarity values: 1 {rendered}" in out
            texts.append(out)
        assert texts[0] == texts[1]
    state = _empty_state(tick=10)
    state["engine"]["relationships"] = {
        "zxqa": {"familiarity": 2 ** 60, "last_contact_tick": 1},
        "zxqb": {"familiarity": float(2 ** 60),
                 "last_contact_tick": 1},
        "zxqc": {"familiarity": 2 ** 60 + 1,
                 "last_contact_tick": 1},
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["relationships"]["familiarity_values"] == [
        2 ** 60, 2 ** 60 + 1]
    assert all(isinstance(v, int)
               for v in rep["relationships"]["familiarity_values"])
    # Formed strengths need no equal-spelling probe: the writer
    # domain [0.3, 0.7] excludes signed zero and every int, so
    # equal formed strengths are identical floats. (Rendering
    # still normalizes -0.0 defensively.)


def test_formed_key_escaping_injective():
    state = _empty_state(tick=10)
    trigger = 'zx"q\\trig'
    key = f"formed:{trigger}:explore"
    state["engine"]["habits"] = {
        key: _habit(key, trigger, "explore", 0.5, 5)}
    rep = idiosyncrasy_report(state, drift_path=None)
    out = format_idiosyncrasy_report(rep)
    assert '"formed:zx\\u0022q\\\\trig:explore"' in out
    out.encode("utf-8")  # always encodable


# -- fitness 4: malformed inputs ----------------------------------------------

def test_malformed_state_raises(tmp_path):
    drift = _drift(tmp_path)
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-relationships",
         lambda s: s["engine"].pop("relationships"))
    case("missing-habits", lambda s: s["engine"].pop("habits"))
    case("missing-preferences",
         lambda s: s["engine"].pop("preferences"))
    case("missing-narrative", lambda s: s["engine"].pop("narrative"))
    case("missing-workspace", lambda s: s.pop("workspace"))
    case("missing-continuity", lambda s: s.pop("continuity"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    case("familiarity-bool",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=True))
    case("familiarity-nan",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=float("nan")))
    case("familiarity-huge-int",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=10 ** 40))
    case("contact-future",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(last_contact_tick=201))
    case("relationship-key-non-string",
         lambda s: s["engine"].update(
             relationships={1: {"familiarity": 0.5,
                                "last_contact_tick": 1},
                            "zxqp": {"familiarity": 0.5,
                                     "last_contact_tick": 1}}))
    case("habit-strength-nan",
         lambda s: s["engine"]["habits"]
         ["formed:attachment:approach"].update(
             strength=float("nan")))
    case("habit-last-used-future",
         lambda s: s["engine"]["habits"]
         ["formed:attachment:approach"].update(last_used_tick=201))
    case("pref-updated-future",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(updated_tick=201))
    case("pref-valence-bool",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(valence=True))
    case("claim-confidence-inf",
         lambda s: s["engine"]["narrative"]["pattern:music"]
         .update(confidence=float("inf")))
    case("nonfinite-unread-field",
         lambda s: s["engine"].update(junk=float("inf")))
    case("nonfinite-extra-in-habit",
         lambda s: s["engine"]["habits"]["authored_one"].update(
             junk=float("nan")))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            idiosyncrasy_report(state, drift_path=drift)


def test_malformed_drift_sidecar_raises(tmp_path):
    bad = (
        "not json {{{",
        '["a", "list"]',
        "{}",                                    # missing sections
        '{"lifetime": {}}',                      # missing window
        '{"lifetime": {}, "window": [], "junk": 1e999}',
        '{"lifetime": {}, "lifetime": {}, "window": []}',
        '{"lifetime": {"approach": true}, "window": [[0, "approach"]]}',
        '{"lifetime": {"approach": 0}, "window": []}',
        '{"lifetime": {"zxqaction": 1}, "window": [[0, "zxqaction"]]}',
        # future window tick at store tick 200
        '{"lifetime": {"approach": 1}, "window": [[201, "approach"]]}',
        # window not strictly increasing
        '{"lifetime": {"approach": 2}, "window": '
        '[[5, "approach"], [5, "approach"]]}',
        # window length != min(lifetime_total, WINDOW)
        '{"lifetime": {"approach": 3}, "window": [[0, "approach"]]}',
        # window count exceeds lifetime count
        '{"lifetime": {"approach": 1, "explore": 1}, "window": '
        '[[0, "approach"], [1, "approach"]]}',
        # lifetime total exceeds tick + 1
        json.dumps({"lifetime": {"approach": 202},
                    "window": [[i, "approach"]
                               for i in range(100)]}),
    )
    for raw in bad:
        path = tmp_path / "personality-drift.json"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            idiosyncrasy_report(_state(), drift_path=path)


# -- CLI tests (synthetic stores via the conftest fixture) --------------------

def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_cli_fresh_store_report_nothing_minted():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rc, out = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc == 0, out
    assert "idiosyncrasy (tick 0) — read-only" in out, out
    assert "summary: 7 channels" in out, out
    assert "not a score of individuality" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.PERSONALITY_DRIFT).write_text(json.dumps(
        {"lifetime": {"approach": 1}, "window": [[0, "approach"]]}),
        encoding="utf-8")
    root = Path(cli.DB).parent

    def snapshot():
        # Every file byte-identical except mind.db itself:
        # subject construction rewrites the payload row with
        # identical content (CLI-construction genome item), so
        # the store is scoped to payload content below.
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}

    def payload():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    before_files, before_payload = snapshot(), payload()
    rc1, out1 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert "conduct [single]:" in out1, out1
    assert out1 == out2, "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_zero_stdout_no_writes():
    def assert_refused():
        root = Path(cli.DB).parent
        before = {str(p.relative_to(root)): p.read_bytes()
                  for p in sorted(root.rglob("*")) if p.is_file()}
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_idiosyncrasy(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing relationships section in the raw payload.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("relationships"))
    assert_refused()
    # Missing habits section (loader would rebuild it empty).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("habits"))
    assert_refused()
    # Duplicate keys in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    assert_refused()
    # Corrupt drift sidecars: duplicate keys, future window tick,
    # non-finite extra field.
    for raw in ('{"lifetime": {}, "lifetime": {}, "window": []}',
                '{"lifetime": {"approach": 1}, '
                '"window": [[1, "approach"]]}',
                '{"lifetime": {}, "window": [], "junk": 1e999}'):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        Path(cli.PERSONALITY_DRIFT).write_text(raw, encoding="utf-8")
        assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/conduct and the habit/preference/claim/
    relationship writers: the whole inventory is byte-identical
    across a dream tick."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.PERSONALITY_DRIFT).write_text(json.dumps(
        {"lifetime": {"approach": 1}, "window": [[0, "approach"]]}),
        encoding="utf-8")
    rc1, out1 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc2 == 0, out2
    assert out1 == out2, (out1, out2)


def test_report_repeatable_and_order_independent(tmp_path):
    drift = _drift(tmp_path)
    rep1 = idiosyncrasy_report(_state(), drift_path=drift)
    state = _state()
    for section in ("habits", "preferences", "narrative",
                    "relationships"):
        state["engine"][section] = dict(reversed(
            list(state["engine"][section].items())))
    rep2 = idiosyncrasy_report(state, drift_path=drift)
    assert rep1 == rep2
    assert format_idiosyncrasy_report(rep1) == \
        format_idiosyncrasy_report(rep2)


def test_help_lists_idiosyncrasy(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "idiosyncrasy" in capsys.readouterr().out


def test_no_shadowing_cmd_idiosyncrasy():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_idiosyncrasy(") == 1
    assert src.count('add_parser("idiosyncrasy"') == 1
