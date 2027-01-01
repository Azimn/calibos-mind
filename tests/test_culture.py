"""Tests for the culture audit instrument (Domain 34).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
culture-spec-2027-01-01.md (2027-01-01).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

The instrument: calibos_mind/culture.py — a read-only
local-history audit over five channels (local category
vocabulary, interpretive history, association web,
partner/context differentiation, preference recency), each
mechanically classified, summary counts by class, never a
culture/situatedness score, and never a belonging/identity/
culture claim.

Fitness under test:
  1. Seeded buckets/claims/associations/relationships/anchors/
     preferences -> every number/classification exact, incl
     default-only vs extended vs none vs absent-sidecar,
     active/stale and recent/stale boundaries at 100 ticks,
     at-floor counts, association max undefined-at-zero,
     identical-template/differentiated/single/none with
     large-int familiarity exactness.
  2. Agreement with environment (associations/preferences),
     development/idiosyncrasy (claims, relationships),
     social-anchors (people) on the same seed.
  3. Fresh defined, nothing minted; absent sidecars named, not
     zero.
  4. Malformed inputs (missing sections incl unread writer
     sections, wrong types, bool-as-number, non-finite incl
     extra fields, duplicate JSON keys, future ticks,
     non-string keys) -> ValueError before any line; CLI zero
     stdout, no writes.
  5. Private text (bucket names beyond defaults, claim/
     preference/association-endpoint/relationship/anchor names)
     never rendered or carried, including in errors.
  6. Read-only byte-identical, no .tmp; dream isolation;
     determinism / order independence.
  7. --help lists culture; exactly one cmd definition and one
     parser registration (shadowing genome).
  8. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import math
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.culture import (
    culture_report,
    format_culture_report,
    validate_raw_payload,
)
from calibos_mind.development import development_report
from calibos_mind.environment import environment_report
from calibos_mind.idiosyncrasy import (
    _canonical_distinct_values,
    _classify as idiosyncrasy_classify,
    _distinct_count,
)
from calibos_mind.motivation import NEEDS
from calibos_mind.relationships import relationships_report
from calibos_mind.social_anchors import (
    SocialAnchorsTracker,
    social_anchors_report,
)

ZXQ = "ZXQPRIVATE"


# -- fixtures ---------------------------------------------------------------

def _record(rid, tick=100):
    return {"id": rid, "tick": tick, "source": "thought",
            "first_person": f"{ZXQ} record {rid} text.",
            "generated_by": "cognition", "concepts": ["garden"]}


def _pref(key, target, learned, tick=100):
    return {"key": key, "target": target, "valence": 0.5,
            "confidence": 0.5, "learned": learned,
            "updated_tick": tick}


def _claim(tag, confidence, tick):
    return {"key": f"pattern:{tag}",
            "proposition": f"{ZXQ} claim {tag} holds.",
            "confidence": confidence, "valence": 0.3,
            "evidence_memory_ids": ["m1"], "updated_tick": tick}


def _seeded_narrative():
    return {
        f"pattern:{ZXQ}alpha": _claim(f"{ZXQ}alpha", 0.5, 50),
        "pattern:beta": _claim("beta", 0.501, 100),
        "pattern:gamma": _claim("gamma", 0.8, 190),
    }


def _seeded_preferences():
    return {
        f"learned:{ZXQ}tea": _pref(
            f"learned:{ZXQ}tea", f"{ZXQ}tea", True, tick=80),
        "learned:garden": _pref(
            "learned:garden", "garden", True, tick=30),
        "quiet": _pref("quiet", "quiet", False, tick=10),
    }


def _seeded_relationships():
    return {
        f"{ZXQ}-alice": {"familiarity": 0.055,
                         "last_contact_tick": 190},
        "bob": {"familiarity": 0.055, "last_contact_tick": 180},
        "carol": {"familiarity": 0.5, "last_contact_tick": 200},
    }


def _seeded_associations():
    return [
        {"left": f"{ZXQ}-tea", "right": "garden",
         "strength": 0.8, "last_used_tick": 190},
        {"left": "rain", "right": "window", "strength": 0.25,
         "last_used_tick": 100},
        {"left": "pig", "right": "statue", "strength": 0.8,
         "last_used_tick": 150},
    ]


def _state(narrative=None, preferences=None, relationships=None,
           associations=None, tick=200):
    return {
        "config": {"activation_threshold": 0.8,
                   "inner_ear": True},
        "workspace": {"records": [_record("r0")], "sequence": 7},
        "continuity": {"commitments": {}, "expectations": {}},
        "engine": {
            "tick": tick,
            "needs": {need: 0.5 for need in NEEDS},
            "habits": {},
            "location": "garden",
            "present_others": [],
            "sensorium": {"light": 0.5, "noise": 0.2,
                          "temperature": 0.55, "novelty": 0.15,
                          "social_presence": 0.0,
                          "clutter": 0.15},
            "concerns": {},
            "unresolved": [],
            "narrative": (_seeded_narrative()
                          if narrative is None else narrative),
            "preferences": (_seeded_preferences()
                            if preferences is None
                            else preferences),
            "relationships": (_seeded_relationships()
                              if relationships is None
                              else relationships),
            "associations": (_seeded_associations()
                             if associations is None
                             else associations),
        },
    }


def _bucket(gate):
    return {"gate": gate, "revisit_window": [4, 24],
            "escalation_threshold": 3, "escalation_step": 0.1,
            "forgotten_penalty": 0.05,
            "forgotten_penalty_cap": 0.25, "forgotten": 0}


def _item(pid, bucket, status, deferred=10):
    return {"prompt_id": pid, "bucket": bucket,
            "text": f"{ZXQ} deferred text", "urgency": "low",
            "defer_count": 1, "priority": 0.5,
            "revisit_tick": deferred + 5, "status": status,
            "deferred_tick": deferred, "reminder_id": None,
            "history": [{"tick": deferred, "action": "deferred"}]}


def _write_deferrals(path, buckets=None, items=None,
                     deferred=10):
    data = {
        "buckets": ({"work": _bucket(0.55),
                     "personal": _bucket(0.70),
                     f"{ZXQ}-custom": _bucket(0.70)}
                    if buckets is None else buckets),
        "items": ({"p1": _item("p1", "work", "deferred",
                               deferred=deferred),
                   "p2": _item("p2", f"{ZXQ}-custom", "overdue",
                               deferred=deferred),
                   "p3": _item("p3", "personal", "answered",
                               deferred=deferred)}
                  if items is None else items),
        "releases": [],
        "decisions": [],
    }
    Path(path).write_text(json.dumps(data), encoding="utf-8")
    return path


def _write_anchors(path, tick=190):
    tracker = SocialAnchorsTracker(path)
    tracker.record_contact(
        f"{ZXQ}-person", tick, display_name=f"{ZXQ} Person",
        instance=f"{ZXQ}-instance")
    tracker.record_contact(
        "second-person", max(0, tick - 10), display_name="Second",
        instance="second-instance")
    tracker.save()
    return path


def _seeded_report(tmp_path):
    deferrals = _write_deferrals(tmp_path / "deferrals.json")
    anchors = _write_anchors(tmp_path / "social_anchors.json")
    return culture_report(
        _state(), deferrals_path=deferrals,
        social_anchors_path=anchors)


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- seeded exactness + agreement -------------------------------------------

def test_seeded_exact_numbers_and_classifications(tmp_path):
    rep = _seeded_report(tmp_path)
    assert rep["tick"] == 200

    categories = rep["local_categories"]
    assert categories["classification"] == "extended"
    assert categories["present"] is True
    assert categories["total"] == 3
    assert categories["seeded_default"] == 2
    assert categories["non_default"] == 1
    assert categories["distinct_gate_count"] == 2
    assert categories["gate_values"] == [0.55, 0.7]
    # Open = deferred + overdue; the answered item is closed.
    assert categories["open_items"] == 2

    claims = rep["interpretive_history"]
    assert claims["classification"] == "active"
    assert claims["total"] == 3
    # 0.5 and 0.501 are at floor (within 0.001 of 0.5); 0.8 is not.
    assert claims["at_floor"] == 2
    assert claims["distinct_confidence_count"] == 3
    assert claims["confidence_values"] == [0.5, 0.501, 0.8]
    assert claims["min_updated_tick"] == 50
    assert claims["max_updated_tick"] == 190
    assert claims["ticks_since_most_recent"] == 10

    assoc = rep["association_web"]
    assert assoc["classification"] == "present"
    assert assoc["total"] == 3
    assert assoc["max_strength"] == 0.8
    assert assoc["distinct_strength_count"] == 2
    assert assoc["strength_values"] == [0.25, 0.8]

    partner = rep["partner_differentiation"]
    assert partner["classification"] == "differentiated"
    assert partner["count"] == 3
    assert partner["distinct_familiarity_count"] == 2
    assert partner["familiarity_values"] == [0.055, 0.5]
    assert partner["social_anchors"] == {
        "present": True, "people_count": 2}

    pref = rep["preference_recency"]
    assert pref["classification"] == "stale"
    assert pref["learned"] == 2
    assert pref["authored"] == 1
    assert pref["most_recent_learned_updated_tick"] == 80
    assert pref["ticks_since_most_recent_learned"] == 120

    assert rep["summary"]["channel_count"] == 5
    assert rep["summary"]["channels"] == {
        "local_categories": "extended",
        "interpretive_history": "active",
        "association_web": "present",
        "partner_differentiation": "differentiated",
        "preference_recency": "stale",
    }
    text = format_culture_report(rep)
    assert "not a culture or situatedness score" in text
    assert "gaps (unmeasured, not passed):" in text
    assert "3 buckets total, 2 seeded-default (work/personal), " \
        "1 non-default" in text
    assert "categories default-only 0, extended 1, none 0, " \
        "absent 0" in text
    assert "claims active 1, stale 0, none 0" in text
    assert "associations present 1, absent-measured 0" in text
    assert "partner identical-template 0, differentiated 1, " \
        "single 0, none 0" in text
    assert "preference recent 0, stale 1, no-learned 0" in text
    assert ZXQ not in text
    assert ZXQ not in repr(rep)


def test_agreement_with_sibling_instruments(tmp_path):
    state = _state()
    rep = _seeded_report(tmp_path)

    # Environment: associations + preferences on the same seed.
    env = environment_report(state)
    assert rep["association_web"]["total"] == \
        env["associations"]["count"]
    assert rep["association_web"]["max_strength"] == \
        env["associations"]["max_strength"]
    assert rep["preference_recency"]["learned"] == \
        env["preferences"]["learned"]
    assert rep["preference_recency"]["authored"] == \
        env["preferences"]["authored"]

    # Development: claims + learned-preference recency.
    class _Tracker:
        def activation(self, rid, created_tick, now_tick,
                       unresolved=False):
            return 1.0
    dev = development_report(state, _Tracker())
    assert rep["interpretive_history"]["total"] == \
        dev["claims"]["count"]
    assert rep["interpretive_history"]["at_floor"] == \
        dev["claims"]["at_floor"]
    assert rep["interpretive_history"]["min_updated_tick"] == \
        dev["claims"]["min_updated_tick"]
    assert rep["interpretive_history"]["max_updated_tick"] == \
        dev["claims"]["max_updated_tick"]
    assert rep["interpretive_history"][
        "ticks_since_most_recent"] == \
        dev["claims"]["ticks_since_most_recent"]
    assert rep["preference_recency"][
        "most_recent_learned_updated_tick"] == \
        dev["preferences"]["learned_max_updated_tick"]
    assert rep["preference_recency"][
        "ticks_since_most_recent_learned"] == \
        dev["preferences"]["learned_ticks_since_most_recent"]

    # Idiosyncrasy: distinct confidences + familiarity rule.
    assert rep["interpretive_history"][
        "distinct_confidence_count"] == _distinct_count(
            claim["confidence"]
            for claim in state["engine"]["narrative"].values())
    rows = relationships_report(state)["rows"]
    assert rep["partner_differentiation"][
        "familiarity_values"] == _canonical_distinct_values(
            row["familiarity"] for row in rows)
    assert rep["partner_differentiation"]["classification"] == \
        idiosyncrasy_classify(
            len(rows),
            rep["partner_differentiation"][
                "distinct_familiarity_count"])

    # Social anchors: people count.
    anchors_path = tmp_path / "social_anchors.json"
    assert rep["partner_differentiation"]["social_anchors"][
        "people_count"] == social_anchors_report(
            SocialAnchorsTracker(anchors_path), 200)["n_anchors"]


# -- channel boundaries -----------------------------------------------------

def test_category_classifications(tmp_path):
    def categories(buckets, items=None):
        path = _write_deferrals(
            tmp_path / "deferrals.json", buckets=buckets,
            items={} if items is None else items)
        return culture_report(
            _state(), deferrals_path=path)["local_categories"]

    # Absent sidecar (no path / missing file): named absent,
    # counts undefined, never the seeded defaults as measured.
    for path in (None, tmp_path / "missing.json"):
        absent = culture_report(
            _state(), deferrals_path=path)["local_categories"]
        assert absent["classification"] == "absent"
        assert absent["present"] is False
        assert absent["total"] is None
        assert absent["open_items"] is None
        assert absent["gate_values"] is None

    none = categories({})
    assert none["classification"] == "none"
    assert none["total"] == 0
    assert none["distinct_gate_count"] == 0
    assert none["gate_values"] == []
    assert none["open_items"] == 0

    for buckets, seeded in (
            ({"work": _bucket(0.55)}, 1),
            ({"personal": _bucket(0.70)}, 1),
            ({"work": _bucket(0.55),
              "personal": _bucket(0.70)}, 2)):
        default_only = categories(buckets)
        assert default_only["classification"] == "default-only"
        assert default_only["seeded_default"] == seeded
        assert default_only["non_default"] == 0

    # A renamed default / custom-only vocabulary is extended;
    # the seeded count never claims it as a default.
    custom_only = categories({f"{ZXQ}-only": _bucket(0.6)})
    assert custom_only["classification"] == "extended"
    assert custom_only["seeded_default"] == 0
    assert custom_only["non_default"] == 1

    # Numerically equal int/float gates collapse by equality,
    # canonical representative regardless of holder order.
    equal = categories({"work": _bucket(1),
                        "personal": _bucket(1.0)})
    assert equal["distinct_gate_count"] == 1
    assert equal["gate_values"] == [1]


def test_claim_boundaries():
    def claims(narrative):
        return culture_report(_state(
            narrative=narrative))["interpretive_history"]

    none = claims({})
    assert none["classification"] == "none"
    assert none["total"] == 0
    assert none["at_floor"] == 0
    assert none["min_updated_tick"] is None
    assert none["max_updated_tick"] is None
    assert none["ticks_since_most_recent"] is None

    # Boundary exact: ticks-since 100 is active, 101 is stale.
    active = claims({"pattern:a": _claim("a", 0.8, 100)})
    assert active["classification"] == "active"
    assert active["ticks_since_most_recent"] == 100
    stale = claims({"pattern:a": _claim("a", 0.8, 99)})
    assert stale["classification"] == "stale"
    assert stale["ticks_since_most_recent"] == 101

    # At-floor boundary: 0.501 at floor, 0.5011 not.
    floor = claims({
        "pattern:a": _claim("a", 0.501, 190),
        "pattern:b": _claim("b", 0.5011, 190),
        "pattern:c": _claim("c", 0.499, 190),
    })
    assert floor["at_floor"] == 2
    # Equal int/float confidences collapse by equality.
    equal = claims({
        "pattern:a": _claim("a", 1, 190),
        "pattern:b": _claim("b", 1.0, 190),
    })
    assert equal["distinct_confidence_count"] == 1
    assert equal["confidence_values"] == [1]


def test_association_boundaries():
    def assoc(associations):
        return culture_report(_state(
            associations=associations))["association_web"]

    absent = assoc([])
    assert absent["classification"] == "absent-measured"
    assert absent["total"] == 0
    assert absent["max_strength"] is None
    assert absent["distinct_strength_count"] == 0
    assert absent["strength_values"] == []

    present = assoc([
        {"left": "a", "right": "b", "strength": 1,
         "last_used_tick": 10},
        {"left": "c", "right": "d", "strength": 1.0,
         "last_used_tick": 10},
        {"left": "e", "right": "f", "strength": 0,
         "last_used_tick": 10},
    ])
    assert present["classification"] == "present"
    assert present["max_strength"] == 1.0
    assert present["distinct_strength_count"] == 2
    assert present["strength_values"] == [0, 1]
    # Signed-zero strength renders canonically, never -0.0.
    signed_zero = assoc([
        {"left": "a", "right": "b", "strength": -0.0,
         "last_used_tick": 10}])
    assert signed_zero["max_strength"] == 0.0
    assert repr(signed_zero["max_strength"]) == "0.0"
    assert signed_zero["strength_values"] == [0.0]


def test_partner_classifications_and_anchor_states(tmp_path):
    def partner(rels, anchors_path=None):
        return culture_report(
            _state(relationships=rels),
            social_anchors_path=anchors_path
        )["partner_differentiation"]

    none = partner({})
    assert none["classification"] == "none"
    assert none["distinct_familiarity_count"] == 0
    assert none["familiarity_values"] == []
    # Absent anchors sidecar: people undefined, never zero.
    assert none["social_anchors"] == {
        "present": False, "people_count": None}

    single = partner({"a": {"familiarity": 0.25,
                            "last_contact_tick": 1}})
    assert single["classification"] == "single"
    assert single["familiarity_values"] == [0.25]

    identical = partner({
        "a": {"familiarity": 0.055, "last_contact_tick": 1},
        "b": {"familiarity": 0.055, "last_contact_tick": 2},
    })
    assert identical["classification"] == "identical-template"

    # Exact large ints never collapse through float().
    large = partner({
        "a": {"familiarity": 2 ** 60, "last_contact_tick": 1},
        "b": {"familiarity": 2 ** 60 + 1,
              "last_contact_tick": 2},
    })
    assert large["classification"] == "differentiated"
    assert large["distinct_familiarity_count"] == 2
    assert large["familiarity_values"] == [2 ** 60, 2 ** 60 + 1]

    # Present-but-empty anchors sidecar: measured zero, distinct
    # from absent.
    empty_path = tmp_path / "social_anchors.json"
    empty_path.write_text(
        json.dumps({"anchors": {}, "milestones": []}),
        encoding="utf-8")
    measured = partner({}, anchors_path=empty_path)
    assert measured["social_anchors"] == {
        "present": True, "people_count": 0}


def test_preference_boundaries():
    def pref(preferences):
        return culture_report(_state(
            preferences=preferences))["preference_recency"]

    no_learned = pref({"quiet": _pref("quiet", "quiet", False)})
    assert no_learned["classification"] == "no-learned"
    assert no_learned["learned"] == 0
    assert no_learned["authored"] == 1
    assert no_learned["most_recent_learned_updated_tick"] is None
    assert no_learned["ticks_since_most_recent_learned"] is None

    assert pref({})["classification"] == "no-learned"

    # Boundary exact: ticks-since 100 is recent, 101 is stale.
    recent = pref({"learned:tea": _pref(
        "learned:tea", "tea", True, tick=100)})
    assert recent["classification"] == "recent"
    assert recent["ticks_since_most_recent_learned"] == 100
    stale = pref({"learned:tea": _pref(
        "learned:tea", "tea", True, tick=99)})
    assert stale["classification"] == "stale"
    assert stale["ticks_since_most_recent_learned"] == 101


def test_fresh_defined_nothing_minted(tmp_path):
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    state = _state(narrative={}, preferences={}, relationships={},
                   associations=[], tick=0)
    state["workspace"]["records"] = []
    rep = culture_report(state)
    assert rep["local_categories"]["classification"] == "absent"
    assert rep["interpretive_history"]["classification"] == "none"
    assert rep["association_web"]["classification"] == \
        "absent-measured"
    assert rep["partner_differentiation"]["classification"] == \
        "none"
    assert rep["partner_differentiation"]["social_anchors"] == {
        "present": False, "people_count": None}
    assert rep["preference_recency"]["classification"] == \
        "no-learned"
    text = format_culture_report(rep)
    assert "deferrals sidecar absent" in text
    assert "undefined-as-absent" in text
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before


def test_gap_lines_always_present_no_claim(tmp_path):
    fresh = _state(narrative={}, preferences={},
                   relationships={}, associations=[], tick=0)
    fresh["workspace"]["records"] = []
    for rep in (_seeded_report(tmp_path),
                culture_report(fresh)):
        text = format_culture_report(rep)
        assert "no comparable agent exposed to different local " \
            "conventions has been run" in text
        assert "live twin is Jay-gated" in text
        assert "no ambiguous-situation probe without explicit " \
            "reminders has been run" in text
        assert "norm judgments, expectations, and strategies in " \
            "ambiguous situations are unmeasured" in text
        assert "generic cultural description by the renderer vs " \
            "local-history-shaped interpretation is " \
            "indistinguishable" in text
        assert "differentiation must not be read as stereotype" \
            in text
        assert "no one profile is normative" in text
        assert "no belonging, identity, or culture claim is " \
            "made" in text
        assert "applies only where situatedness or accumulated " \
            "participation is part of the represented capacity" \
            in text


# -- malformed inputs -------------------------------------------------------

def test_malformed_state_raises_sanitized():
    def bad(state):
        with pytest.raises(ValueError) as exc:
            culture_report(state)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None

    bad(None)
    bad([])
    bad("state")
    for section in ("config", "workspace", "engine"):
        state = _state()
        del state[section]
        bad(state)
    state = _state()
    state["workspace"]["records"] = {"r0": {}}
    bad(state)
    state = _state()
    del state["engine"]["tick"]
    bad(state)
    for tick in (True, math.inf, math.nan, -1, 10 ** 30, [ZXQ],
                 "200"):
        state = _state()
        state["engine"]["tick"] = tick
        bad(state)
    # Non-finite / absurd values in unread extra fields.
    state = _state()
    state["unread"] = math.nan
    bad(state)
    state = _state()
    state["unread"] = {"nested": [10 ** 30]}
    bad(state)
    state = _state()
    state["engine"]["unread"] = math.inf
    bad(state)
    # Missing read/unread writer sections are corruption.
    for section in ("needs", "habits", "narrative",
                    "preferences", "relationships",
                    "associations"):
        state = _state()
        del state["engine"][section]
        bad(state)
        state = _state()
        state["engine"][section] = "not-a-section"
        bad(state)
    # Wrong-typed unread needs/habits contents fail too.
    state = _state()
    state["engine"]["needs"][NEEDS[0]] = ZXQ
    bad(state)
    state = _state()
    del state["engine"]["needs"][NEEDS[0]]
    bad(state)
    state = _state()
    state["engine"]["habits"] = {f"{ZXQ}-habit": [ZXQ]}
    bad(state)


def test_malformed_channels_raise_sanitized():
    def bad(mutate):
        state = _state()
        mutate(state)
        with pytest.raises(ValueError) as exc:
            culture_report(state)
        assert ZXQ not in str(exc.value)

    # Claims: future tick, bool confidence, wrong-typed text.
    bad(lambda s: s["engine"]["narrative"][
        "pattern:beta"].update(updated_tick=201))
    bad(lambda s: s["engine"]["narrative"][
        "pattern:beta"].update(confidence=True))
    bad(lambda s: s["engine"]["narrative"][
        "pattern:beta"].update(proposition=[ZXQ]))
    bad(lambda s: s["engine"]["narrative"].update(
        {1: _claim("x", 0.8, 10)}))
    # Preferences: future tick, bool valence, incoherent key.
    bad(lambda s: s["engine"]["preferences"][
        "learned:garden"].update(updated_tick=201))
    bad(lambda s: s["engine"]["preferences"][
        "learned:garden"].update(valence=True))
    bad(lambda s: s["engine"]["preferences"][
        "learned:garden"].update(target=f"{ZXQ}-tag"))
    bad(lambda s: s["engine"]["preferences"].update(
        {1: _pref("x", "x", False)}))
    # Associations: equal endpoints, bool/out-of-range strength,
    # future tick, extra field, duplicate pair.
    bad(lambda s: s["engine"]["associations"][0].update(
        right=f"{ZXQ}-tea"))
    bad(lambda s: s["engine"]["associations"][0].update(
        strength=True))
    bad(lambda s: s["engine"]["associations"][0].update(
        strength=1.5))
    bad(lambda s: s["engine"]["associations"][0].update(
        strength=math.nan))
    bad(lambda s: s["engine"]["associations"][0].update(
        last_used_tick=201))
    bad(lambda s: s["engine"]["associations"][0].update(
        extra=ZXQ))
    bad(lambda s: s["engine"]["associations"].append(
        {"left": "garden", "right": f"{ZXQ}-tea",
         "strength": 0.5, "last_used_tick": 10}))
    # Relationships: future tick, bool/huge familiarity,
    # non-string key beside string keys.
    bad(lambda s: s["engine"]["relationships"][
        f"{ZXQ}-alice"].update(last_contact_tick=201))
    bad(lambda s: s["engine"]["relationships"][
        f"{ZXQ}-alice"].update(familiarity=True))
    bad(lambda s: s["engine"]["relationships"][
        f"{ZXQ}-alice"].update(familiarity=10 ** 30))
    bad(lambda s: s["engine"]["relationships"].update(
        {1: {"familiarity": 0.1, "last_contact_tick": 1}}))
    bad(lambda s: s["engine"]["relationships"].update(
        {f"{ZXQ}-rel": [ZXQ]}))
    # Records: future tick, wrong-typed private text.
    bad(lambda s: s["workspace"]["records"][0].update(tick=201))
    bad(lambda s: s["workspace"]["records"][0].update(
        first_person=[ZXQ]))


def test_malformed_deferrals_sidecar_raises_sanitized(tmp_path):
    path = tmp_path / "deferrals.json"

    def bad(raw):
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError) as exc:
            culture_report(_state(), deferrals_path=path)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None

    bad("not json " + ZXQ)
    bad(json.dumps(["buckets"]))
    # Missing section / extra section.
    bad(json.dumps({"buckets": {}, "items": {},
                    "releases": []}))
    bad(json.dumps({"buckets": {}, "items": {}, "releases": [],
                    "decisions": [], ZXQ: 1}))
    # Duplicate JSON key, name withheld.
    bad('{"buckets": {}, "buckets": {}, "items": {}, '
        '"releases": [], "decisions": []}')
    bad('{"buckets": {"%s": {}, "%s": {}}, "items": {}, '
        '"releases": [], "decisions": []}' % (ZXQ, ZXQ))
    # Non-finite in an extra field; bool gate; wrong-typed gate.
    data = {"buckets": {"work": dict(_bucket(0.55), extra=None)},
            "items": {}, "releases": [], "decisions": []}
    raw = json.dumps(data).replace("null", "NaN")
    bad(raw)
    bad(json.dumps({
        "buckets": {f"{ZXQ}-b": _bucket(True)}, "items": {},
        "releases": [], "decisions": []}))
    bad(json.dumps({
        "buckets": {f"{ZXQ}-b": _bucket(ZXQ)}, "items": {},
        "releases": [], "decisions": []}))
    # Future deferred tick; item naming a missing bucket.
    bad(json.dumps({
        "buckets": {"work": _bucket(0.55)},
        "items": {"p1": _item("p1", "work", "deferred",
                              deferred=201)},
        "releases": [], "decisions": []}))
    bad(json.dumps({
        "buckets": {"work": _bucket(0.55)},
        "items": {"p1": _item("p1", f"{ZXQ}-gone", "deferred")},
        "releases": [], "decisions": []}))
    # Unstripped bucket name: writer-impossible, never counted
    # as a self-chosen non-default.
    bad(json.dumps({
        "buckets": {" work": _bucket(0.55)}, "items": {},
        "releases": [], "decisions": []}))
    # Future decision tick.
    bad(json.dumps({
        "buckets": {"work": _bucket(0.55)}, "items": {},
        "releases": [],
        "decisions": [{"tick": 201, "action": "add",
                       "bucket": f"{ZXQ}-b", "detail": ZXQ,
                       "reason": ZXQ}]}))


def test_malformed_anchors_sidecar_raises_sanitized(tmp_path):
    path = tmp_path / "social_anchors.json"

    def bad(raw):
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError) as exc:
            culture_report(_state(), social_anchors_path=path)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None

    bad("not json " + ZXQ)
    bad(json.dumps(["anchors"]))
    # Missing milestones / extra top-level section / wrong types:
    # the tracker alone would load these as an empty ledger.
    bad(json.dumps({"anchors": {}}))
    bad(json.dumps({"anchors": {}, "milestones": [], ZXQ: 1}))
    bad(json.dumps({"anchors": [], "milestones": []}))
    bad(json.dumps({"anchors": {}, "milestones": {}}))
    # Duplicate JSON key, name withheld.
    bad('{"anchors": {"%s": {}, "%s": {}}, "milestones": []}'
        % (ZXQ, ZXQ))
    # Anchor with wrong-typed display name / future contact.
    bad(json.dumps({
        "anchors": {f"{ZXQ}-p": {
            "display_name": [ZXQ], "instances": ["i1"]}},
        "milestones": []}))
    bad(json.dumps({
        "anchors": {f"{ZXQ}-p": {
            "display_name": f"{ZXQ} Person",
            "instances": ["i1"], "contacts": [201],
            "total_contacts": 1, "last_contact_tick": 201}},
        "milestones": []}))
    # Non-finite in an extra anchor field.
    raw = json.dumps({
        "anchors": {f"{ZXQ}-p": {
            "display_name": "Person", "instances": ["i1"],
            "extra": None}},
        "milestones": []}).replace("null", "Infinity")
    bad(raw)
    # Future milestone tick.
    _write_anchors(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["milestones"][0]["tick"] = 201
    bad(json.dumps(data))


def test_sidecar_wrong_kind_raises(tmp_path):
    # A directory where a sidecar file is expected fails loud
    # before any read, never as absent/empty (FIFO class).
    for kwargs in ({"deferrals_path": tmp_path},
                   {"social_anchors_path": tmp_path}):
        with pytest.raises(ValueError):
            culture_report(_state(), **kwargs)


def test_validate_raw_payload_requires_writer_sections(tmp_path):
    # The in-memory report is channel-scoped; the persisted
    # payload must carry every writer section, so the minimal
    # synthetic snapshot is refused on the raw-payload path
    # (vulnerability pattern) rather than loader-repaired.
    with pytest.raises(ValueError):
        validate_raw_payload(_state())
    with pytest.raises(ValueError):
        validate_raw_payload(None)


# -- determinism / dream isolation (pure) -----------------------------------

def test_determinism_and_order_independence(tmp_path):
    deferrals = _write_deferrals(tmp_path / "deferrals.json")
    anchors = _write_anchors(tmp_path / "social_anchors.json")
    rep1 = culture_report(
        _state(), deferrals_path=deferrals,
        social_anchors_path=anchors)
    state = _state()
    for section in ("narrative", "preferences", "relationships"):
        state["engine"][section] = dict(reversed(list(
            state["engine"][section].items())))
    state["engine"]["associations"] = list(reversed(
        state["engine"]["associations"]))
    # Bucket order in the sidecar file does not move the report.
    data = json.loads(deferrals.read_text(encoding="utf-8"))
    data["buckets"] = dict(reversed(list(data["buckets"].items())))
    deferrals.write_text(json.dumps(data), encoding="utf-8")
    rep2 = culture_report(
        state, deferrals_path=deferrals,
        social_anchors_path=anchors)
    assert rep1 == rep2
    assert format_culture_report(rep1) == \
        format_culture_report(rep2)
    assert culture_report(
        copy.deepcopy(_state()), deferrals_path=deferrals,
        social_anchors_path=anchors) == rep1


def test_dream_record_leaves_report_identical(tmp_path):
    deferrals = _write_deferrals(tmp_path / "deferrals.json")
    anchors = _write_anchors(tmp_path / "social_anchors.json")
    rep1 = culture_report(
        _state(), deferrals_path=deferrals,
        social_anchors_path=anchors)
    state = _state()
    state["workspace"]["records"].append(
        {"id": "dream-1", "tick": 200, "source": "dream",
         "first_person": f"{ZXQ} dream text.",
         "generated_by": "dream-derived", "concepts": ["dream"]})
    rep2 = culture_report(
        state, deferrals_path=deferrals,
        social_anchors_path=anchors)
    assert rep1 == rep2


# -- CLI tests (synthetic stores via the conftest fixture) ------------------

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
    rc, out = _run(cli.cmd_culture, argparse.Namespace())
    assert rc == 0, out
    assert "culture (tick 0) — read-only" in out, out
    assert "local categories [" in out, out
    assert "interpretive history [" in out, out
    assert "association web [" in out, out
    assert "partner/context differentiation [" in out, out
    assert "preference recency [" in out, out
    assert "not a culture or situatedness score" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_seeded_sidecars_reported():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _write_deferrals(cli.DEFERRALS, deferred=0)
    _write_anchors(cli.SOCIAL_ANCHORS, tick=0)
    rc, out = _run(cli.cmd_culture, argparse.Namespace())
    assert rc == 0, out
    assert "local categories [extended]" in out, out
    assert "social-anchor people: 2 (measured)" in out, out
    assert ZXQ not in out


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _write_deferrals(cli.DEFERRALS, deferred=0)
    _write_anchors(cli.SOCIAL_ANCHORS, tick=0)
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
    rc1, out1 = _run(cli.cmd_culture, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_culture, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert out1 == out2, \
        "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_zero_stdout_no_writes():
    def assert_refused():
        root = Path(cli.DB).parent
        before = {str(p.relative_to(root)): p.read_bytes()
                  for p in sorted(root.rglob("*")) if p.is_file()}
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError) as exc:
            cli.cmd_culture(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        assert ZXQ not in str(exc.value)
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing workspace section in the raw payload (loader would
    # default/rebuild it).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p.pop("workspace"))
    assert_refused()
    # Missing narrative / associations sections (read channels).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("narrative"))
    assert_refused()
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("associations"))
    assert_refused()
    # Missing unread writer section (needs).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("needs"))
    assert_refused()
    # Duplicate keys in the raw payload JSON, key name withheld.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (f'{{"engine": {{}}, "{ZXQ}": 1, '
                    f'"{ZXQ}": 2}}',))
        db.commit()
    assert_refused()
    # Non-finite constant in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {"tick": NaN}}',))
        db.commit()
    assert_refused()
    # Non-text payload cell: ValueError, never a TypeError leak.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (12345,))
        db.commit()
    assert_refused()
    # Corrupt deferrals sidecar (private bucket name withheld).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.DEFERRALS).write_text(
        json.dumps({"buckets": {f"{ZXQ}-b": _bucket(True)},
                    "items": {}, "releases": [],
                    "decisions": []}), encoding="utf-8")
    assert_refused()
    # Corrupt social-anchors sidecar (missing milestones: the
    # tracker alone would read an empty ledger).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.SOCIAL_ANCHORS).write_text(
        json.dumps({"anchors": {f"{ZXQ}-p": {}}}),
        encoding="utf-8")
    assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/body/conduct and never calls the
    narrative/preference/relationship/association/deferral/
    anchor writers, and no culture channel reads records: the
    whole report is byte-identical across a dream tick."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_culture, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_culture, argparse.Namespace())
    assert rc2 == 0, out2
    assert out1 == out2, (out1, out2)


def test_help_lists_culture(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "culture" in capsys.readouterr().out


def test_no_shadowing_cmd_culture():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_culture(") == 1
    assert src.count('add_parser("culture"') == 1


def test_non_string_keys_anywhere_reject_sanitized():
    # Round 2 (critic): non-string keys at any level of the
    # store tree — unread extra sections, nested inside lists,
    # bool/None/tuple keys — raise ValueError before any line,
    # with private text carried nowhere in the error (a tuple
    # key can itself hold private text). The raw-payload path
    # rejects the same way, before writer-section validation.
    mutators = [
        lambda s: s.update(unread={1: {}}),
        lambda s: s["engine"].update(unread=[{"ok": [{2: 3}]}]),
        lambda s: s["config"].update({True: 1}),
        lambda s: s["config"].update({None: 1}),
        lambda s: s["config"].update({(ZXQ,): 1}),
    ]
    for mutate in mutators:
        state = _state()
        mutate(state)
        with pytest.raises(ValueError) as exc:
            culture_report(state)
        assert "non-string key" in str(exc.value)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None
    payload = {"config": {(ZXQ,): 1}}
    with pytest.raises(ValueError) as exc:
        validate_raw_payload(payload)
    assert "non-string key" in str(exc.value)
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None


def test_cyclic_structures_reject_shared_subtrees_accepted():
    # Round 3 (critic): a cyclic (self-referential) tree in an
    # unread section looped forever in agency's whole-tree
    # non-finite walk. Culture's guard now rejects cycles
    # before that walk — dict, list, and tuple-via-list cycles
    # alike, sanitized — while a shared-but-acyclic subtree
    # (same object via two branches, never on its own path)
    # is accepted and counted normally. The raw-payload path
    # rejects cycles the same way.
    cyclic_dict = {"note": ZXQ}
    cyclic_dict["self"] = cyclic_dict
    cyclic_list = [ZXQ]
    cyclic_list.append(cyclic_list)
    cyclic_tuple = ([],)
    cyclic_tuple[0].append(cyclic_tuple)
    for cycle in (cyclic_dict, cyclic_list, cyclic_tuple):
        state = _state()
        state["engine"]["unread"] = cycle
        with pytest.raises(ValueError) as exc:
            culture_report(state)
        assert "cyclic" in str(exc.value)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None
    payload = _state()
    payload["engine"]["unread"] = cyclic_dict
    with pytest.raises(ValueError) as exc:
        validate_raw_payload(payload)
    assert "cyclic" in str(exc.value)
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None
    shared = {"x": [1, 2, {"y": "z"}]}
    state = _state()
    state["engine"]["unread_a"] = shared
    state["engine"]["unread_b"] = [shared, shared]
    assert culture_report(state)["tick"] == _state()["engine"]["tick"]
