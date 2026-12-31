"""Critic round-2 attack tests for `mind humor` (Domain 33).

Spec: humor-spec-2026-12-31.md. Adjacent classes to the round-1
fixes (unread writer sections, Unicode lexicon boundary, mixed-type
record keys). Synthetic stores only via conftest autouse redirect;
never live. Every objection is a failing test.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.humor import (
    _matching_terms, format_humor_report, humor_report,
    validate_raw_payload)

ZXQ = "ZXQPRIVATE"


def _record(rid, tick=100, source="thought", generated_by="cognition",
            concepts=()):
    return {"id": rid, "tick": tick, "source": source,
            "first_person": f"{ZXQ} record {rid}.",
            "generated_by": generated_by, "concepts": list(concepts)}


def _state(records=None, preferences=None, relationships=None, tick=200):
    return {
        "config": {"activation_threshold": 0.8, "inner_ear": True},
        "workspace": {"records": [] if records is None else records,
                      "sequence": 7},
        "engine": {"tick": tick,
                   "preferences": {} if preferences is None else preferences,
                   "relationships": ({} if relationships is None
                                     else relationships)},
    }


def _assert_sanitized_value_error(fn):
    with pytest.raises(ValueError) as exc:
        fn()
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None or \
        exc.value.__suppress_context__


def _fresh_payload():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        return json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])


def _set_payload(payload):
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _cli_outcome():
    """('refused', exc) or ('printed', stdout)."""
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            cli.cmd_humor(argparse.Namespace())
    except ValueError as exc:
        assert buf.getvalue() == "", "CLI printed before failing"
        assert ZXQ not in str(exc)
        return "refused", exc
    return "printed", buf.getvalue()


def _section_paths(node, prefix=()):
    """Every dict-valued path up to depth 3 (writer sections)."""
    paths = []
    if isinstance(node, dict):
        for key, value in node.items():
            path = prefix + (key,)
            if isinstance(value, dict) and len(path) <= 3:
                paths.append(path)
                paths.extend(_section_paths(value, path))
    return paths


def _get(payload, path):
    node = payload
    for key in path:
        node = node[key]
    return node


# -- unread writer sections: the round-1 class, swept whole ------------------

def test_critic2_every_writer_section_corruption_refused():
    # Round 1: needs/habits/narrative wrong-typed/missing were
    # loader-defaulted under a printed report. Same class, swept
    # over every dict section the fresh writer actually writes:
    # corrupting or deleting any of them is corruption, not an
    # empty section, and must refuse with zero stdout.
    fresh = _fresh_payload()
    # Deliberately-not-required legacy fields (vulnerability.py
    # docstring: loader defaults them, a legacy payload predating
    # one is accepted state) and entry-level paths (deleting one
    # preference/habit entry is legitimate absence, not section
    # corruption) are excluded; everything else the writer writes
    # as a section must refuse when corrupted or deleted.
    legacy = {("engine", "associations"), ("engine", "concerns"),
              ("engine", "pressure_baselines"),
              ("engine", "present_others"), ("engine", "identity")}
    paths = [p for p in _section_paths(fresh)
             if len(p) <= 2 and p not in legacy
             and not (p[0] == "endogenous" and p != ("endogenous",)
                      and p != ("endogenous", "body_levels"))
             and p not in (("continuity", "commitments"),
                           ("continuity", "expectations"))]
    # continuity commitments/expectations: shape corruption must
    # refuse (next test); deletion is legacy-accepted (the
    # sections postdate the initial commit), so not swept here.
    assert ("engine", "needs") in paths  # sweep really covers writer
    printed = []
    for path in paths:
        for mode in ("string", "delete", "list"):
            payload = copy.deepcopy(fresh)
            parent = _get(payload, path[:-1]) if len(path) > 1 else payload
            if mode == "string":
                parent[path[-1]] = ZXQ
            elif mode == "delete":
                del parent[path[-1]]
            else:
                parent[path[-1]] = [ZXQ]
            _set_payload(payload)
            outcome, _ = _cli_outcome()
            if outcome == "printed":
                printed.append(("/".join(path), mode))
    assert printed == [], (
        f"corrupted writer sections printed a report: {printed}")


def test_critic2_continuity_commitments_expectations_shape():
    # vulnerability.py shape-validates continuity commitments /
    # expectations; humor must not print over shape-corrupt ones
    # the loader defaults (round-1 class, contents not container).
    fresh = _fresh_payload()
    for section in ("commitments", "expectations"):
        for bad in (ZXQ, [ZXQ], {f"{ZXQ}-id": ZXQ},
                    {f"{ZXQ}-id": {"description": 1}}):
            payload = copy.deepcopy(fresh)
            payload["continuity"][section] = bad
            _set_payload(payload)
            outcome, _ = _cli_outcome()
            assert outcome == "refused", (section, type(bad).__name__)


def test_critic2_needs_habits_narrative_content_edges():
    # Shape edges inside the round-1 sections: wrong-typed values
    # the owning validators are supposed to catch, via CLI.
    fresh = _fresh_payload()
    cases = []

    def case(name, mutate):
        payload = copy.deepcopy(fresh)
        mutate(payload)
        cases.append((name, payload))

    need0 = next(iter(fresh["engine"]["needs"]))
    case("need-bool", lambda p: p["engine"]["needs"].update(
        {need0: True}))
    case("need-missing-one", lambda p: p["engine"]["needs"].pop(need0))
    case("habit-entry-string", lambda p: p["engine"].update(
        habits={f"formed:{ZXQ}:rest": ZXQ}))
    case("habit-strength-string", lambda p: p["engine"].update(
        habits={"formed:rest:rest": {
            "key": "formed:rest:rest", "strength": ZXQ,
            "trigger": "rest", "action": "rest", "cooldown": 0,
            "last_used_tick": -10000}}))
    case("habit-future-last-used", lambda p: p["engine"].update(
        habits={"formed:rest:rest": {
            "key": "formed:rest:rest", "strength": 0.5,
            "trigger": "rest", "action": "rest", "cooldown": 0,
            "last_used_tick": 10 ** 6}}))
    case("narrative-bad-key", lambda p: p["engine"].update(
        narrative={ZXQ: {}}))
    case("narrative-proposition-type", lambda p: p["engine"].update(
        narrative={"pattern:x": {
            "key": "pattern:x", "confidence": 0.5, "updated_tick": 0,
            "proposition": [ZXQ], "valence": 0.0,
            "evidence_memory_ids": ["m1"]}}))
    case("narrative-future-tick", lambda p: p["engine"].update(
        narrative={"pattern:x": {
            "key": "pattern:x", "confidence": 0.5,
            "updated_tick": 10 ** 6, "proposition": "x",
            "valence": 0.0, "evidence_memory_ids": ["m1"]}}))
    for name, payload in cases:
        _set_payload(payload)
        outcome, _ = _cli_outcome()
        assert outcome == "refused", name


def test_critic2_validate_raw_payload_mixed_type_keys():
    # Direct-API mixed-type keys in the round-1 sections (and
    # preferences): ValueError sanitized, never TypeError from a
    # sorted() inside an owning validator (round-1 record class).
    fresh = _fresh_payload()
    for section in ("needs", "habits", "narrative", "preferences",
                    "relationships"):
        payload = copy.deepcopy(fresh)
        payload["engine"][section] = {1: ZXQ, "a": ZXQ}
        _assert_sanitized_value_error(
            lambda p=payload: validate_raw_payload(p))
    # Non-dict intermediates on the new require-map paths.
    for bad_engine in (ZXQ, [ZXQ], 1, None):
        payload = copy.deepcopy(fresh)
        payload["engine"] = bad_engine
        _assert_sanitized_value_error(
            lambda p=payload: validate_raw_payload(p))


# -- Unicode boundary: further classes ---------------------------------------

def test_critic2_unicode_boundary_decomposed_and_marks():
    # Precomposed éhumor is blocked (round 1); the decomposed form
    # of the same text must not match either — NFC/NFD of one
    # concept cannot give different marker counts.
    assert _matching_terms("éhumor") == ()
    assert _matching_terms("e\u0301humor") == ()
    # A combining mark on the term's last letter is letter
    # adjacency (humór in NFD), not a separator.
    assert _matching_terms("humor\u0301") == ()
    assert _matching_terms("pun\u0301") == ()
    # Joiners/variation selectors glue to the term; they are not
    # separators a writer emits between words.
    assert _matching_terms("humor\u200d") == ()
    assert _matching_terms("\u200dhumor") == ()
    assert _matching_terms("humor\ufe0f") == ()


def test_critic2_unicode_boundary_digit_like_and_underscore_variants():
    # Digit-like adjacency blocks like ASCII/Unicode decimal digits.
    for canary in ("humor²", "²humor", "pun①", "①pun",
                   "joke½", "humorⅫ"):
        assert _matching_terms(canary) == (), canary
    # Underscore variants that are connector punctuation separate
    # like "_" does; modifier-letter underscore is a letter.
    assert _matching_terms("humor＿family") == ("humor",)
    assert _matching_terms("humor\u203ffamily") == ("humor",)
    assert _matching_terms("humor\u02cd") == ()
    # True separators still separate.
    assert _matching_terms("humor\U0001f600") == ("humor",)
    assert _matching_terms("\U0001f600humor") == ("humor",)
    assert _matching_terms("humor\u00adfamily") == ("humor",)


# -- non-ValueError leaks, direct API -----------------------------------------

def test_critic2_direct_api_unhashable_and_bool_shapes():
    cases = {}
    # Unhashable / bool values in fields counting touches.
    cases["source-list"] = _state([_record(
        "a", source=["thought"], concepts=["humor"])])
    cases["generated_by-list"] = _state([_record(
        "a", generated_by=["cognition"], concepts=["humor"])])
    rec = _record("a")
    rec["concepts"] = {"humor": 1}
    cases["concepts-dict"] = _state([rec])
    rec = _record("a")
    rec["concepts"] = "humor"
    cases["concepts-string"] = _state([rec])
    rec = _record("a")
    rec["concepts"] = ["humor", None]
    cases["concepts-none-element"] = _state([rec])
    cases["familiarity-bool"] = _state([], {}, {"x": {
        "familiarity": True, "last_contact_tick": 1}})
    cases["familiarity-list"] = _state([], {}, {"x": {
        "familiarity": [0.5], "last_contact_tick": 1}})
    cases["preference-int-key"] = _state([], {1: {
        "key": 1, "target": "humor", "valence": 0.5,
        "confidence": 0.5, "learned": False, "updated_tick": 1}})
    state = _state()
    state["engine"]["tick"] = True
    cases["tick-bool"] = state
    accepted = []
    for name, state in cases.items():
        try:
            humor_report(state)
        except ValueError as exc:
            assert ZXQ not in str(exc), name
        else:
            accepted.append(name)
    assert accepted == [], f"malformed shapes accepted: {accepted}"


def test_critic2_huge_ints_in_new_validation_paths():
    # Huge ints inside needs/habits/narrative (round-1 paths):
    # ValueError, never OverflowError from float()/isfinite.
    fresh = _fresh_payload()
    need0 = next(iter(fresh["engine"]["needs"]))
    payloads = []
    p = copy.deepcopy(fresh)
    p["engine"]["needs"][need0] = 10 ** 400
    payloads.append(p)
    p = copy.deepcopy(fresh)
    p["engine"]["habits"] = {"formed:rest:rest": {
        "key": "formed:rest:rest", "strength": 10 ** 400,
        "trigger": "rest", "action": "rest", "cooldown": 0,
        "last_used_tick": -10000}}
    payloads.append(p)
    p = copy.deepcopy(fresh)
    p["engine"]["narrative"] = {"pattern:x": {
        "key": "pattern:x", "confidence": 10 ** 400,
        "updated_tick": 0, "proposition": "x", "valence": 0.0,
        "evidence_memory_ids": ["m1"]}}
    payloads.append(p)
    for payload in payloads:
        _assert_sanitized_value_error(
            lambda p=payload: validate_raw_payload(p))


# -- writer-possible states must not be falsely rejected ----------------------

def test_critic2_writer_possible_via_real_writers():
    # Fresh store, then real writers: intend (commitment), a
    # humor-bearing record minted through the CLI note path if
    # present, dream tick — humor must keep printing throughout.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    outcome, out = _cli_outcome()
    assert outcome == "printed" and "trace-absent" in out
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_intend(argparse.Namespace(
            description="critic2 probe", due=5, importance=0.5))
    assert rc == 0, buf.getvalue()
    outcome, _ = _cli_outcome()
    assert outcome == "printed"


def test_critic2_familiarity_representatives_canonical():
    # Familiarity representatives canonical under permutation:
    # 1 vs 1.0 and 0 vs -0.0 collapse, rendered identically
    # whichever row is seen first.
    rels = {"x": {"familiarity": 1.0, "last_contact_tick": 1},
            "y": {"familiarity": 1, "last_contact_tick": 1},
            "z": {"familiarity": -0.0, "last_contact_tick": 1}}
    a = format_humor_report(humor_report(_state([], {}, rels)))
    b = format_humor_report(humor_report(_state(
        [], {}, dict(reversed(list(rels.items()))))))
    assert a == b
    rep = humor_report(_state([], {}, rels))
    assert rep["partner_specificity"]["distinct_familiarity_count"] == 2


def test_critic2_order_permutation_determinism():
    records = [_record("a", tick=1, concepts=["humor"]),
               _record("b", tick=2, concepts=["joke"])]
    rels = {"x": {"familiarity": 0.5, "last_contact_tick": 1},
            "y": {"familiarity": 0.25, "last_contact_tick": 1}}
    prefs = {"learned:humor": {"key": "learned:humor",
                               "target": "humor", "valence": 0.5,
                               "confidence": 0.5, "learned": True,
                               "updated_tick": 1},
             "garden": {"key": "garden", "target": "garden",
                        "valence": 0.5, "confidence": 0.5,
                        "learned": False, "updated_tick": 1}}
    forward = format_humor_report(humor_report(
        _state(records, prefs, rels)))
    backward = format_humor_report(humor_report(_state(
        list(reversed(records)),
        dict(reversed(list(prefs.items()))),
        dict(reversed(list(rels.items()))))))
    assert forward == backward
    assert ZXQ not in forward
