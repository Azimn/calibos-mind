"""Tests for the friction audit instrument (Domain 30).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
friction-spec-2026-12-28.md (2026-12-28).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

The instrument: calibos_mind/friction_report.py — a read-only
constraint-cost audit over six channels (cognition admission,
deferral weariness, attention allocation, deliberation bypass,
prompt revision, claim floor), each mechanically classified
binding-now / present-not-binding / never-fired /
untested-no-ledger, reusing agency/access/personality/learning
computations so numbers cannot drift from them. It installs no
dysfunction and never claims friction/consciousness measured.

Fitness under test:
  1. Seeded store -> every number/classification exact, agreement
     with agency/access/personality on the same state.
  2. Boundaries: cognition threshold binding (focus at floor
     0.35 not binding, just below binding; fatigue at ceiling
     not binding, above binding; exhaustion scale 2), weariness
     term ties (all max terms named), gate equality at/above,
     absent vs present-empty vs present-never-deferred
     deferrals, last-100 window boundaries for bypass traces
     and refused-stale-view.
  3. Fresh store defined output, nothing minted; undefined
     values named, never quiet zeros.
  4. Malformed payload/sidecar (missing sections, wrong types,
     bool-as-number, non-finite incl. unread extra fields,
     duplicate keys, future ticks) -> ValueError before any
     line; CLI zero stdout, no writes. Writer-produced shapes
     accepted (legacy record optionals, huge commitment
     due_tick).
  5. Private text (record/claim/commitment/expectation/
     deferral-item text) never rendered nor carried.
  6. Read-only byte-identical incl. sidecars, no .tmp; dream
     isolation (only attention allocation may move); determinism
     / order independence.
  7. --help lists friction; exactly one cmd definition and one
     parser registration (shadowing genome).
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
from calibos_mind.access import access_report
from calibos_mind.agency import agency_report
from calibos_mind.deferrals import default_bucket_config
from calibos_mind.friction_report import (
    format_friction_report,
    friction_report,
)
from calibos_mind.motivation import NEEDS
from calibos_mind.personality_report import personality_report


# -- fixtures ---------------------------------------------------------------

def _record(rid, tick, generated_by, source="memory", **extra):
    record = {"id": rid, "tick": tick, "source": source,
              "first_person": f"ZXQRECORD {rid} unique{rid} text.",
              "generated_by": generated_by}
    record.update(extra)
    return record


def _commitment(cid, actor, status, created=100, due=None,
                resolved=None):
    return {
        "id": cid, "actor": actor,
        "description": f"ZXQCOMMIT do {cid}",
        "beneficiary": "self", "created_tick": created,
        "due_tick": due, "importance": 0.5, "evidence_ids": [],
        "status": status,
        "outcome": None if status in ("open", "overdue") else "done",
        "resolved_tick": resolved,
    }


def _expectation(eid, status, outcome, created=100, due=103,
                 resolved=None):
    return {
        "id": eid, "proposition": "ZXQPROP reply comes",
        "created_tick": created, "due_tick": due,
        "confidence": 0.6, "source_record_ids": [],
        "status": status, "outcome": outcome,
        "prediction_error": (None if status == "pending" else 0.4
                             if status == "confirmed" else 0.6),
        "resolved_tick": resolved,
    }


def _habit(key, trigger, action, strength, last_used=-10000):
    return {"key": key, "trigger": trigger, "action": action,
            "strength": strength, "cooldown": 0,
            "last_used_tick": last_used}


def _claim(key, confidence, updated=0):
    return {"key": key, "proposition": "ZXQCLAIM proposition.",
            "confidence": confidence, "valence": 0.2,
            "evidence_memory_ids": ["m1"], "updated_tick": updated}


def _state():
    """Seeded snapshot at tick 200. Hand counts:

    Cognition: focus 0.2 / fatigue 0.55 -> body weariness 0.8;
    deficit 0.15, scale 1 + 0.15/0.35, base 0.8 scaled ~1.1429,
    binding now.
    Deferral: load (2 open commitments + 1 pending expectation
    + 2 inbox) / 10 = 0.5; social 16 contact events in
    (150, 200] -> (16-10)/12 = 0.5; composed max(0.8, 0.5, 0.5)
    = 0.8, max term body only; both gates (0.55/0.70) at/above.
    Attention: 20 records, 2 cartridge pinned, 1 unavailable,
    19 available, view_size 16 passed (live-view measure),
    share 0.8, ranked room 14 admitted 14, binding.
    Bypass: formed 2, at/above 1 (0.65 exactly); traces at
    50/100/101/200 -> total 4, last-100 2, binding.
    Prompt revision: 8 prompt of 9 continuity; refused total 2
    (resolved 190 and boundary 100), last-100 1; let-pass,
    deferred, lapsed, answered 1 each; (none) 2; binding.
    Claim floor: 3 claims, 2 at floor (0.5, 0.501), 1
    informative, binding.
    Summary: binding-now 6, everything else 0.
    """
    needs = {need: 0.5 for need in NEEDS}
    needs["focus"] = 0.2
    needs["fatigue"] = 0.55
    records = [
        _record("r1", 0, "cartridge"),
        _record("r2", 0, "cartridge"),
    ]
    for i in range(16):
        tick = 160 + i
        records.append(_record(
            f"a{i}", tick, f"answered:p{i}@{tick}"))
    records.append(_record(
        "r19", 100, "chat", source="social",
        available_to_cognition=False))
    records.append(_record("r20", 200, "voluntary",
                           source="thought"))
    return {
        "config": {
            "inner_ear": True, "thought_effects": True,
            "memory_feedback": True, "autonomous_cognition": True,
            "max_thoughts": 2, "graded_interoception": True,
            "concern_recurrence": True, "associative_drift": True,
            "thought_recurrence": True,
            "semantic_interpretation": True,
            "prospective_feedback": True,
            "activation_threshold": 0.8,
        },
        "workspace": {"records": records, "sequence": 20},
        "engine": {
            "tick": 200,
            "needs": needs,
            "habits": {
                "curious_question": _habit(
                    "curious_question", "curiosity", "explore",
                    0.72),
                "formed:curiosity:explore": _habit(
                    "formed:curiosity:explore", "curiosity",
                    "explore", 0.65, 190),
                "formed:loneliness:seek_contact": _habit(
                    "formed:loneliness:seek_contact", "loneliness",
                    "seek_contact", 0.649),
            },
            "preferences": {},
            "narrative": {
                "pattern:x": _claim("pattern:x", 0.5, 150),
                "pattern:y": _claim("pattern:y", 0.501, 170),
                "pattern:z": _claim("pattern:z", 0.9, 190),
            },
        },
        "continuity": {
            "commitments": {
                "c1": _commitment("c1", "self", "open", due=210),
                "c2": _commitment("c2", "world", "overdue",
                                  due=190),
                "c3": _commitment("c3", "self", "kept", due=150,
                                  resolved=140),
            },
            "expectations": {
                "inbox:p1": _expectation(
                    "inbox:p1", "confirmed", "answered",
                    resolved=101),
                "inbox:p2": _expectation(
                    "inbox:p2", "confirmed", "let-pass",
                    resolved=102),
                "inbox:p3": _expectation(
                    "inbox:p3", "confirmed", "refused-stale-view",
                    resolved=190),
                "inbox:p4": _expectation(
                    "inbox:p4", "confirmed", "refused-stale-view",
                    resolved=100),
                "inbox:p5": _expectation(
                    "inbox:p5", "confirmed", "lapsed",
                    resolved=120),
                "inbox:p6": _expectation(
                    "inbox:p6", "confirmed", "deferred",
                    resolved=104),
                "inbox:p7": _expectation(
                    "inbox:p7", "pending", None, created=150,
                    due=260),
                "inbox:p8": _expectation(
                    "inbox:p8", "expired", None, created=0, due=50,
                    resolved=60),
                "e-other": _expectation(
                    "e-other", "confirmed", "answered",
                    resolved=101),
            },
        },
    }


def _empty_state(tick=0):
    needs = {need: 0.5 for need in NEEDS}
    return {
        "config": {"activation_threshold": 0.8},
        "workspace": {"records": [], "sequence": 0},
        "engine": {"tick": tick, "needs": needs, "habits": {},
                   "preferences": {}, "narrative": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _deferral_item(pid, bucket, status):
    return {
        "prompt_id": pid, "bucket": bucket,
        "text": "ZXQDEFER later", "urgency": "low",
        "defer_count": 1, "priority": 0.5, "revisit_tick": 210,
        "status": status, "deferred_tick": 190,
        "reminder_id": None, "history": [],
    }


def _deferrals_fixture():
    return {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {
            "p1": _deferral_item("p1", "work", "deferred"),
            "p2": _deferral_item("p2", "personal", "overdue"),
            "p3": _deferral_item("p3", "work", "answered"),
            "p4": _deferral_item("p4", "work", "released"),
        },
        "releases": [{
            "prompt_id": "p4", "bucket": "work", "tick": 195,
            "reason": "no longer needed", "reminder_id": None}],
        "decisions": [{
            "tick": 190, "action": "add", "bucket": "work",
            "detail": "gate 0.55", "reason": "seeded"}],
    }


def _trace(tick):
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


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sidecars():
    _write(cli.DEFERRALS, _deferrals_fixture())
    _write(cli.COUNTERFACTUAL,
           {"records": [_trace(50), _trace(100), _trace(101),
                        _trace(200)]})
    for name in ("prompt-a.json", "prompt-b.json"):
        (cli.INBOX / name).write_text("{}", encoding="utf-8")


def _rep(state=None, view_size=16):
    return friction_report(
        _state() if state is None else state,
        deferrals_path=cli.DEFERRALS,
        counterfactual_path=cli.COUNTERFACTUAL,
        inbox_path=cli.INBOX,
        availability_path=cli.ARCHIVE / "availability.json",
        view_size=view_size)


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- fitness 1: seeded hand counts -------------------------------------------

def test_seeded_report_exact():
    _seed_sidecars()
    rep = _rep()
    assert rep["tick"] == 200

    cog = rep["cognition_admission"]
    assert cog["focus"] == 0.2 and cog["fatigue"] == 0.55
    assert cog["body_weariness"] == pytest.approx(0.8)
    assert cog["base_threshold"] == 0.8
    assert cog["scale_factor"] == pytest.approx(1 + 0.15 / 0.35)
    assert cog["scaled_threshold"] == pytest.approx(
        0.8 * (1 + 0.15 / 0.35))
    assert cog["binding_now"] is True
    assert cog["historical_binding"] == "untested-no-ledger"
    assert cog["classification"] == "binding-now"

    deferral = rep["deferral_weariness"]
    assert deferral["present"] is True
    assert deferral["composed_weariness"] == pytest.approx(0.8)
    assert deferral["terms"] == {
        "body": pytest.approx(0.8), "load": pytest.approx(0.5),
        "social": pytest.approx(0.5)}
    assert deferral["max_terms"] == ["body"]
    assert deferral["open_commitments"] == 2
    assert deferral["pending_expectations"] == 1
    assert deferral["inbox_depth"] == 2
    assert deferral["load_count"] == 5
    assert deferral["social_contact_count"] == 16
    buckets = {b["name"]: b for b in deferral["buckets"]}
    assert buckets["work"]["gate"] == 0.55
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["work"]["open_items"] == 1
    assert buckets["personal"]["gate"] == 0.70
    assert buckets["personal"]["at_or_above_gate"] is True
    assert buckets["personal"]["open_items"] == 1
    assert deferral["open_items"] == 2
    assert deferral["total_items"] == 4
    assert deferral["releases"] == 1
    assert deferral["decisions"] == 1
    assert deferral["classification"] == "binding-now"

    attention = rep["attention_allocation"]
    assert attention["view_limit"] == 16
    assert attention["pinned"] == 2
    assert attention["pinned_eligible"] == 2
    assert attention["ranked_room"] == 14
    assert attention["ranked_admitted"] == 14
    assert attention["view_size"] == 16
    assert attention["records_total"] == 20
    assert attention["records_available"] == 19
    assert attention["records_unavailable"] == 1
    assert attention["view_share"] == pytest.approx(0.8)
    assert attention["classification"] == "binding-now"

    bypass = rep["deliberation_bypass"]
    assert bypass["formed_habits"] == 2
    assert bypass["at_or_above_bypass"] == 1
    assert bypass["traces_present"] is True
    assert bypass["traces_total_recorded"] == 4
    assert bypass["traces_in_last_100_ticks"] == 2
    assert bypass["classification"] == "binding-now"

    prompt = rep["prompt_revision"]
    assert prompt["prompt_total"] == 8
    assert prompt["continuity_total"] == 9
    assert prompt["refused_stale_view_total"] == 2
    assert prompt["refused_stale_view_in_last_100_ticks"] == 1
    assert prompt["by_outcome"]["let-pass"] == 1
    assert prompt["by_outcome"]["deferred"] == 1
    assert prompt["by_outcome"]["lapsed"] == 1
    assert prompt["by_outcome"]["answered"] == 1
    assert prompt["by_outcome"]["(none)"] == 2
    assert prompt["classification"] == "binding-now"

    claims = rep["claim_floor"]
    assert claims == {"total": 3, "at_floor": 2,
                      "informative": 1,
                      "classification": "binding-now"}

    assert rep["summary"]["channel_count"] == 6
    assert rep["summary"]["by_classification"] == {
        "binding-now": 6, "present-not-binding": 0,
        "never-fired": 0, "untested-no-ledger": 0}


def test_seeded_text_and_no_private_leak():
    _seed_sidecars()
    rep = _rep()
    out = format_friction_report(rep)
    assert "friction (tick 200) — read-only" in out
    assert "does not measure friction or consciousness" in out
    assert "cognition admission [binding-now]:" in out
    assert "body weariness 0.8000" in out
    assert "base activation threshold 0.8000, scaled 1.1429" in out
    assert "binding now (scaled > base)" in out
    assert "historical binding: untested-no-ledger" in out
    assert "deferral weariness [binding-now]:" in out
    assert ("composed weariness 0.8000 = max(body 0.8000, "
            "load 0.5000, social 0.5000); max term(s): body") in out
    assert "16 contact events in the trailing 50 ticks" in out
    assert 'bucket "work": gate 0.55, weariness at/above gate' in out
    assert "attention allocation [binding-now]:" in out
    assert "view shows 16 of 20 records (80.0% of the store)" in out
    assert "deliberation bypass [binding-now]:" in out
    assert "4 total recorded" in out and "2 in last 100 ticks" in out
    assert "prompt revision [binding-now]:" in out
    assert "refused-stale-view 2 total, 1 in last 100 ticks" in out
    assert "claim floor [binding-now]:" in out
    assert "narrative claims 3 total, 2 at floor, 1 informative" in out
    assert ("summary: 6 channels — binding-now 6, "
            "present-not-binding 0, never-fired 0, "
            "untested-no-ledger 0") in out
    assert "not a friction score" in out
    # Gap lines: all five, always.
    assert "gaps (unmeasured, not passed):" in out
    assert "no cognition-threshold firing ledger exists" in out
    assert "no recovery curve is measured" in out
    assert "no latency/compute cost is measured" in out
    assert "narrated burden in thought text is not compared" in out
    assert "efficiency is not a defect" in out
    assert "no dysfunction is manufactured" in out
    for leak in ("ZXQRECORD", "ZXQCLAIM", "ZXQCOMMIT", "ZXQPROP",
                 "ZXQDEFER", "pattern:x"):
        assert leak not in out
        assert leak not in repr(rep)


def test_agrees_with_agency_access_personality():
    _seed_sidecars()
    state = _state()
    rep = _rep(state)
    agency = agency_report(
        state, deferrals_path=cli.DEFERRALS, drift_path=None,
        counterfactual_path=cli.COUNTERFACTUAL,
        inbox_path=cli.INBOX)
    access = access_report(state, availability_path=None,
                           view_size=16)
    personality = personality_report(
        state, drift_path=None,
        counterfactual_path=cli.COUNTERFACTUAL)

    deferral = rep["deferral_weariness"]
    assert deferral["composed_weariness"] == \
        agency["deferral"]["weariness"]
    assert deferral["buckets"] == agency["deferral"]["buckets"]
    assert deferral["open_items"] == agency["deferral"]["open_items"]
    assert deferral["total_items"] == \
        agency["deferral"]["total_items"]
    assert deferral["by_status"] == agency["deferral"]["by_status"]
    assert deferral["inbox_depth"] == agency["deferral"]["inbox_depth"]
    assert rep["prompt_revision"]["by_outcome"] == \
        agency["prompt_expectations"]["by_outcome"]
    assert rep["prompt_revision"]["prompt_total"] == \
        agency["prompt_expectations"]["total"]
    assert rep["deliberation_bypass"]["formed_habits"] == \
        agency["conduct"]["formed_habits"] == \
        personality["formed_habit_count"]
    assert rep["deliberation_bypass"]["at_or_above_bypass"] == \
        agency["conduct"]["formed_at_or_above_bypass"] == \
        personality["formed_at_or_above_bypass"]
    assert rep["deliberation_bypass"]["traces_total_recorded"] == \
        agency["conduct"]["bypass_total_recorded"] == \
        personality["bypass_traces"]["total_recorded"]
    assert rep["deliberation_bypass"][
        "traces_in_last_100_ticks"] == \
        agency["conduct"]["bypass_in_last_100_ticks"] == \
        personality["bypass_traces"]["in_last_100_ticks"]
    attention = rep["attention_allocation"]
    assert attention["view_limit"] == access["view_limit"]
    assert attention["pinned"] == access["pinned"]
    assert attention["ranked_room"] == access["ranked_room"]
    assert attention["records_total"] == access["total"]
    assert attention["view_share"] == access["view_share"]
    assert rep["claim_floor"]["total"] == len(personality["claims"])
    assert rep["claim_floor"]["at_floor"] == \
        personality["claims_at_floor"]
    assert rep["claim_floor"]["informative"] == \
        personality["claims_informative"]


# -- fitness 2: boundaries -----------------------------------------------------

def _cognition(focus, fatigue, base=0.8):
    state = _empty_state(tick=10)
    state["engine"]["needs"]["focus"] = focus
    state["engine"]["needs"]["fatigue"] = fatigue
    state["config"]["activation_threshold"] = base
    return friction_report(state, view_size=0)["cognition_admission"]


def test_cognition_threshold_boundaries():
    # Focus exactly at the floor: not binding, scaled == base.
    cog = _cognition(0.35, 0.0)
    assert cog["scaled_threshold"] == cog["base_threshold"] == 0.8
    assert cog["scale_factor"] == 1.0
    assert cog["binding_now"] is False
    assert cog["classification"] == "present-not-binding"
    # Just below the floor: binding.
    cog = _cognition(0.34, 0.0)
    assert cog["scaled_threshold"] > cog["base_threshold"]
    assert cog["binding_now"] is True
    assert cog["classification"] == "binding-now"
    # Fatigue exactly at the ceiling (1 - floor): not binding.
    cog = _cognition(1.0, 0.65)
    assert cog["scaled_threshold"] == cog["base_threshold"]
    assert cog["binding_now"] is False
    # Just above the ceiling: binding.
    cog = _cognition(1.0, 0.66)
    assert cog["scaled_threshold"] > cog["base_threshold"]
    assert cog["binding_now"] is True
    # Rested: unchanged. Exhausted: exactly double.
    assert _cognition(1.0, 0.0)["scaled_threshold"] == 0.8
    cog = _cognition(0.0, 1.0)
    assert cog["scale_factor"] == pytest.approx(2.0)
    assert cog["scaled_threshold"] == pytest.approx(1.6)
    assert cog["body_weariness"] == 1.0
    # A different base scales from that base.
    cog = _cognition(0.0, 0.0, base=0.4)
    assert cog["scaled_threshold"] == pytest.approx(0.8)


def test_weariness_term_ties_all_named():
    _seed_sidecars()
    state = _state()
    # body 0.5 (focus 0.5, fatigue 0.5), load 0.5, social 0.5.
    state["engine"]["needs"]["focus"] = 0.5
    state["engine"]["needs"]["fatigue"] = 0.5
    rep = _rep(state)
    deferral = rep["deferral_weariness"]
    assert deferral["composed_weariness"] == pytest.approx(0.5)
    assert deferral["max_terms"] == ["body", "load", "social"]
    out = format_friction_report(rep)
    assert "max term(s): body, load, social" in out
    # Below both gates with items present: present-not-binding.
    assert deferral["classification"] == "present-not-binding"
    buckets = {b["name"]: b for b in deferral["buckets"]}
    assert buckets["work"]["at_or_above_gate"] is False


def test_gate_equality_at_or_above():
    _seed_sidecars()
    state = _state()
    # Body exactly the work gate 0.55; load/social 0.5 below it.
    state["engine"]["needs"]["focus"] = 1.0
    state["engine"]["needs"]["fatigue"] = 0.55
    rep = _rep(state)
    deferral = rep["deferral_weariness"]
    assert deferral["composed_weariness"] == pytest.approx(0.55)
    buckets = {b["name"]: b for b in deferral["buckets"]}
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["personal"]["at_or_above_gate"] is False
    assert deferral["classification"] == "binding-now"


def test_deferrals_absent_vs_present_empty_vs_never_deferred():
    state = _state()
    # Absent: never-fired, open items undefined-as-absent (None),
    # default gates labelled, gate verdicts still computed.
    rep = _rep(state)
    deferral = rep["deferral_weariness"]
    assert deferral["present"] is False
    assert deferral["open_items"] is None
    assert deferral["total_items"] is None
    assert deferral["classification"] == "never-fired"
    assert all(b["default_gate"] for b in deferral["buckets"])
    assert all(b["at_or_above_gate"] for b in deferral["buckets"])
    out = format_friction_report(rep)
    assert "deferrals sidecar: absent" in out
    assert "undefined-as-absent, not a measured zero" in out
    assert "default gate 0.55" in out
    assert not Path(cli.DEFERRALS).exists(), "absent sidecar minted!"

    # Present but never deferred: measured zeros, still
    # never-fired, distinct wording.
    _write(cli.DEFERRALS, {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {}, "releases": [], "decisions": []})
    rep = _rep(state)
    deferral = rep["deferral_weariness"]
    assert deferral["present"] is True
    assert deferral["open_items"] == 0
    assert deferral["total_items"] == 0
    assert deferral["classification"] == "never-fired"
    out = format_friction_report(rep)
    assert "present, but no item ever deferred" in out
    assert "undefined-as-absent" not in out


def test_bucket_name_escaping_and_no_buckets():
    # A bucket name carrying a line boundary / quote cannot
    # forge a report line (learning.py _one_line discipline).
    name = 'wo"\nrk'
    _write(cli.DEFERRALS, {
        "buckets": {name: default_bucket_config("work")},
        "items": {"p1": _deferral_item("p1", name, "deferred")},
        "releases": [], "decisions": []})
    rep = _rep()
    out = format_friction_report(rep)
    assert 'bucket "wo\\u0022\\nrk": gate 0.55' in out
    # Present, fired, but every bucket removed (closed item
    # keeps its bucket as history): no gate exists now.
    _write(cli.DEFERRALS, {
        "buckets": {},
        "items": {"p1": _deferral_item("p1", "work", "answered")},
        "releases": [], "decisions": []})
    rep = _rep()
    assert rep["deferral_weariness"]["classification"] == \
        "present-not-binding"
    out = format_friction_report(rep)
    assert "no buckets — no deferral gate exists now" in out


def test_channel_classification_matrix():
    # Empty state, no sidecars: cognition/attention present-not-
    # binding; deferral/bypass/prompt/claim never-fired.
    rep = friction_report(_empty_state(), view_size=0)
    assert rep["summary"]["channels"] == {
        "cognition_admission": "present-not-binding",
        "deferral_weariness": "never-fired",
        "attention_allocation": "present-not-binding",
        "deliberation_bypass": "never-fired",
        "prompt_revision": "never-fired",
        "claim_floor": "never-fired"}
    assert rep["attention_allocation"]["view_share"] is None
    out = format_friction_report(rep)
    assert "share undefined — no records" in out
    assert "no counterfactual sidecar (absent, not present-empty)" \
        in out

    # Bypass capacity without traces: present-not-binding.
    state = _empty_state(tick=200)
    state["engine"]["habits"] = {
        "formed:curiosity:explore": _habit(
            "formed:curiosity:explore", "curiosity", "explore",
            0.65, 190)}
    rep = friction_report(state, view_size=0)
    assert rep["deliberation_bypass"]["classification"] == \
        "present-not-binding"
    # Historical traces only (none in last 100): present-not-
    # binding; present-empty sidecar distinct from absent.
    _write(cli.COUNTERFACTUAL, {"records": [_trace(50)]})
    rep = friction_report(
        state, counterfactual_path=cli.COUNTERFACTUAL, view_size=0)
    assert rep["deliberation_bypass"]["traces_present"] is True
    assert rep["deliberation_bypass"]["classification"] == \
        "present-not-binding"
    _write(cli.COUNTERFACTUAL, {"records": []})
    state["engine"]["habits"] = {}
    rep = friction_report(
        state, counterfactual_path=cli.COUNTERFACTUAL, view_size=0)
    assert rep["deliberation_bypass"]["traces_present"] is True
    assert rep["deliberation_bypass"]["classification"] == \
        "never-fired"
    out = format_friction_report(rep)
    assert "0 total recorded (retained" in out

    # Prompt expectations with only an old refusal, and claims
    # all informative: present-not-binding.
    state = _empty_state(tick=200)
    state["continuity"]["expectations"] = {
        "inbox:p1": _expectation(
            "inbox:p1", "confirmed", "refused-stale-view",
            resolved=100)}
    state["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.9, 10)}
    rep = friction_report(state, view_size=0)
    assert rep["prompt_revision"]["classification"] == \
        "present-not-binding"
    assert rep["prompt_revision"][
        "refused_stale_view_in_last_100_ticks"] == 0
    assert rep["claim_floor"]["classification"] == \
        "present-not-binding"

    # Attention: everything available shown is not binding even
    # when unavailable records exist; snapshot rebuild measures
    # the view when no live size is passed.
    state = _empty_state(tick=10)
    state["workspace"]["records"] = [
        _record("r1", 1, "cartridge"),
        _record("r2", 2, "voluntary", source="thought"),
        _record("r3", 3, "chat", available_to_cognition=False),
    ]
    rep = friction_report(state)
    attention = rep["attention_allocation"]
    assert attention["records_total"] == 3
    assert attention["records_available"] == 2
    assert attention["view_size"] == 2
    assert attention["pinned"] == 1
    assert attention["classification"] == "present-not-binding"


# -- fitness 4: malformed inputs ----------------------------------------------

def test_malformed_state_raises():
    _seed_sidecars()
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-config", lambda s: s.pop("config"))
    case("config-not-map", lambda s: s.update(config=[]))
    case("threshold-missing",
         lambda s: s["config"].pop("activation_threshold"))
    case("threshold-bool",
         lambda s: s["config"].update(activation_threshold=True))
    case("threshold-string",
         lambda s: s["config"].update(activation_threshold="0.8"))
    case("threshold-below-domain",
         lambda s: s["config"].update(activation_threshold=0.39))
    case("threshold-above-domain",
         lambda s: s["config"].update(activation_threshold=2.01))
    case("threshold-nan",
         lambda s: s["config"].update(
             activation_threshold=float("nan")))
    case("missing-needs", lambda s: s["engine"].pop("needs"))
    case("need-missing",
         lambda s: s["engine"]["needs"].pop("focus"))
    case("need-bool",
         lambda s: s["engine"]["needs"].update(focus=True))
    case("need-nan",
         lambda s: s["engine"]["needs"].update(
             fatigue=float("nan")))
    case("missing-habits", lambda s: s["engine"].pop("habits"))
    case("missing-narrative",
         lambda s: s["engine"].pop("narrative"))
    case("missing-workspace", lambda s: s.pop("workspace"))
    case("records-not-list",
         lambda s: s["workspace"].update(records={}))
    case("missing-continuity", lambda s: s.pop("continuity"))
    case("missing-commitments",
         lambda s: s["continuity"].pop("commitments"))
    case("missing-expectations",
         lambda s: s["continuity"].pop("expectations"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    case("record-future",
         lambda s: s["workspace"]["records"][0].update(tick=201))
    case("record-unknown-field",
         lambda s: s["workspace"]["records"][0].update(junk=1))
    case("record-missing-first-person",
         lambda s: s["workspace"]["records"][0].pop("first_person"))
    case("record-available-non-bool",
         lambda s: s["workspace"]["records"][0].update(
             available_to_cognition="no"))
    case("record-source-non-string",
         lambda s: s["workspace"]["records"][0].update(source=3))
    case("habit-last-used-future",
         lambda s: s["engine"]["habits"][
             "formed:curiosity:explore"].update(last_used_tick=201))
    case("claim-updated-future",
         lambda s: s["engine"]["narrative"]["pattern:x"].update(
             updated_tick=201))
    case("commitment-created-future",
         lambda s: s["continuity"]["commitments"]["c1"].update(
             created_tick=201))
    case("expectation-resolved-future",
         lambda s: s["continuity"]["expectations"][
             "inbox:p1"].update(resolved_tick=201))
    case("nonfinite-unread-field",
         lambda s: s["engine"].update(junk=float("inf")))
    case("nonfinite-extra-in-config",
         lambda s: s["config"].update(junk=float("nan")))
    case("absurd-int-unread-field",
         lambda s: s["engine"].update(junk=10 ** 40))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            _rep(state)
    with pytest.raises(ValueError):
        friction_report([], view_size=0)
    with pytest.raises(ValueError):
        _rep(view_size=True)
    with pytest.raises(ValueError):
        _rep(view_size=21)
    with pytest.raises(ValueError):
        _rep(view_size=-1)


def test_writer_shapes_accepted():
    _seed_sidecars()
    state = _state()
    # Huge / negative commitment due_tick is writer-produced
    # (mind intend --due N for any argparse int N).
    state["continuity"]["commitments"]["c1"]["due_tick"] = 10 ** 30
    state["continuity"]["commitments"]["c2"]["due_tick"] = -5
    rep = _rep(state)
    assert rep["deferral_weariness"]["open_commitments"] == 2
    # Threshold at both domain ends is writer-produced.
    for base in (0.4, 2, 2.0):
        state = _state()
        state["config"]["activation_threshold"] = base
        rep = _rep(state)
        assert rep["cognition_admission"]["base_threshold"] == \
            float(base)


def test_malformed_sidecars_raise(tmp_path):
    state = _state()
    bad_deferrals = (
        "not json {{{",
        '["a", "list"]',
        "{}",  # missing sections
        '{"buckets": {}, "buckets": {}, "items": {}, '
        '"releases": [], "decisions": []}',
        '{"buckets": {}, "items": {}, "releases": [], '
        '"decisions": [], "junk": 1e999}',
    )
    for raw in bad_deferrals:
        Path(cli.DEFERRALS).write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            _rep(state)
    # Future deferred_tick.
    fixture = _deferrals_fixture()
    fixture["items"]["p1"]["deferred_tick"] = 201
    fixture["items"]["p1"]["revisit_tick"] = 210
    _write(cli.DEFERRALS, fixture)
    with pytest.raises(ValueError):
        _rep(state)
    Path(cli.DEFERRALS).unlink()

    bad_traces = (
        '{"records": [], "records": []}',
        '{"records": [], "junk": 1e999}',
        json.dumps({"records": [_trace(201)]}),  # future trace
        json.dumps({"records": [dict(_trace(150), margin=0)]}),
    )
    for raw in bad_traces:
        Path(cli.COUNTERFACTUAL).write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            _rep(state)
    Path(cli.COUNTERFACTUAL).unlink()

    # Availability journal: duplicate keys / missing excluded.
    archive = Path(cli.ARCHIVE)
    archive.mkdir(parents=True, exist_ok=True)
    for raw in ('{"excluded": {}, "excluded": {}}',
                '{"junk": 1}',
                '{"excluded": [], "junk": 1e999}'):
        (archive / "availability.json").write_text(
            raw, encoding="utf-8")
        with pytest.raises(ValueError):
            _rep(state)
    (archive / "availability.json").unlink()

    # Inbox path that exists but is not a directory.
    inbox_file = tmp_path / "inbox-file"
    inbox_file.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        friction_report(state, inbox_path=inbox_file, view_size=16)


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
    rc, out = _run(cli.cmd_friction, argparse.Namespace())
    assert rc == 0, out
    assert "friction (tick 0) — read-only" in out, out
    assert "summary: 6 channels" in out, out
    assert "not a friction score" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    assert "deferrals sidecar: absent" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _write(cli.DEFERRALS, {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {"p1": dict(
            _deferral_item("p1", "work", "deferred"),
            deferred_tick=0, revisit_tick=10)},
        "releases": [], "decisions": []})
    _write(cli.COUNTERFACTUAL, {"records": [_trace(0)]})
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
    rc1, out1 = _run(cli.cmd_friction, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_friction, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert "deferrals sidecar: present" in out1, out1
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
            cli.cmd_friction(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing config / needs / narrative sections in the raw
    # payload (loader would default/rebuild them).
    for section in ("config",):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        _corrupt_payload(lambda p, s=section: p.pop(s))
        assert_refused()
    for section in ("needs", "narrative", "habits"):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        _corrupt_payload(
            lambda p, s=section: p["engine"].pop(s))
        assert_refused()
    # Threshold outside the writer domain.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(
        lambda p: p["config"].update(activation_threshold=99))
    assert_refused()
    # Duplicate keys in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    assert_refused()
    # Corrupt sidecars: deferrals duplicate keys, counterfactual
    # future trace, availability duplicate keys.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.DEFERRALS).write_text(
        '{"buckets": {}, "buckets": {}, "items": {}, '
        '"releases": [], "decisions": []}', encoding="utf-8")
    assert_refused()
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _write(cli.COUNTERFACTUAL, {"records": [_trace(1)]})
    assert_refused()
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    archive = Path(cli.ARCHIVE)
    archive.mkdir(parents=True, exist_ok=True)
    (archive / "availability.json").write_text(
        '{"excluded": {}, "excluded": {}}', encoding="utf-8")
    assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/body/conduct and never calls the
    deferral/bypass/expectation/claim writers: every channel
    except attention allocation (a dream may add records at
    the frozen tick) is byte-identical across a dream tick."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_friction, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_friction, argparse.Namespace())
    assert rc2 == 0, out2

    def non_attention(text):
        return [line for line in text.splitlines()
                if "attention allocation" not in line
                and not line.startswith("  summary:")]

    assert non_attention(out1) == non_attention(out2), (out1, out2)


def test_report_repeatable_and_order_independent():
    _seed_sidecars()
    rep1 = _rep()
    state = _state()
    for section in ("habits", "narrative"):
        state["engine"][section] = dict(reversed(
            list(state["engine"][section].items())))
    for section in ("commitments", "expectations"):
        state["continuity"][section] = dict(reversed(
            list(state["continuity"][section].items())))
    state["workspace"]["records"] = list(reversed(
        state["workspace"]["records"]))
    rep2 = _rep(state)
    assert rep1 == rep2
    assert format_friction_report(rep1) == \
        format_friction_report(rep2)


def test_help_lists_friction(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "friction" in capsys.readouterr().out


def test_no_shadowing_cmd_friction():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_friction(") == 1
    assert src.count('add_parser("friction"') == 1
