"""Critic round 2 for `mind idiosyncrasy` (Domain 29).

Round 1 FAILed on conduct/learned-preference labels vs printed
values and familiarity canonical rendering. This round verifies
those fixes and attacks adjacent classes: classification basis
consistency across all seven channels vs printed values,
canonical rendering in every channel, summary arithmetic under
the new bases, malformed/privacy/read-only/dream/determinism
regressions from the fix. Every objection is a failing test.
Synthetic /tmp stores only via conftest; live store untouched.
"""
from __future__ import annotations

import argparse
import io
import itertools
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.idiosyncrasy import (
    format_idiosyncrasy_report,
    idiosyncrasy_report,
)


def _habit(key, trigger, action, strength, last_used=-10000):
    return {"key": key, "trigger": trigger, "action": action,
            "strength": strength, "cooldown": 0,
            "last_used_tick": last_used}


def _pref(key, target, valence, confidence, learned, updated=0):
    return {"key": key, "target": target, "valence": valence,
            "confidence": confidence, "learned": learned,
            "updated_tick": updated}


def _claim(key, confidence, updated=0):
    return {"key": key, "proposition": "ZXQSECRET claim.",
            "confidence": confidence, "valence": 0.2,
            "evidence_memory_ids": ["m1"], "updated_tick": updated}


def _empty(tick=0):
    return {
        "engine": {"tick": tick, "habits": {}, "preferences": {},
                   "narrative": {}, "relationships": {},
                   "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": []},
        "trace": [],
    }


def _drift(tmp_path, lifetime, window_counts, window_start=1):
    actions = []
    for action in sorted(window_counts):
        actions.extend([action] * window_counts[action])
    window = [[window_start + i, a] for i, a in enumerate(actions)]
    path = tmp_path / "personality-drift.json"
    path.write_text(json.dumps(
        {"lifetime": lifetime, "window": window}), encoding="utf-8")
    return path


def _text(state, drift=None):
    return format_idiosyncrasy_report(
        idiosyncrasy_report(state, drift_path=drift))


BASIS = ("Basis per channel is the printed tuple: conduct "
         "(lifetime, window) counts, formed habits (strength, "
         "last-used), learned preferences (valence, confidence, "
         "updated_tick); authored habits, authored preferences, "
         "claims, and relationships classify on their printed "
         "value only")


# -- r1 fixes, re-verified ----------------------------------------------

def test_r1_conduct_and_learned_labels(tmp_path):
    state = _empty(tick=1000)
    drift = _drift(tmp_path, {"approach": 500, "explore": 500},
                   {"approach": 99, "explore": 1}, window_start=901)
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["conduct"]["classification"] == "differentiated"
    assert rep["conduct"]["distinct_lifetime_window_pair_count"] == 2
    state = _empty(tick=200)
    state["engine"]["preferences"] = {
        "learned:a": _pref("learned:a", "a", 0.4, 0.5, True, 5),
        "learned:b": _pref("learned:b", "b", 0.4, 0.5, True, 195)}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["learned_preferences"]["classification"] == \
        "differentiated"
    assert rep["learned_preferences"]["distinct_triple_count"] == 2


# -- basis consistency: all seven channels vs printed values -------------

def test_conduct_basis_matrix(tmp_path):
    # Different lifetime, equal window counts -> differentiated.
    drift = _drift(tmp_path, {"approach": 300, "explore": 100},
                   {"approach": 50, "explore": 50}, window_start=901)
    rep = idiosyncrasy_report(_empty(tick=1000), drift_path=drift)
    assert rep["conduct"]["classification"] == "differentiated"
    # Equal pairs -> identical-template, drift exactly 0.
    drift = _drift(tmp_path, {"approach": 50, "explore": 50},
                   {"approach": 50, "explore": 50}, window_start=901)
    rep = idiosyncrasy_report(_empty(tick=1000), drift_path=drift)
    assert rep["conduct"]["classification"] == "identical-template"
    assert rep["conduct"]["drift_l1"] == pytest.approx(0.0)
    # Below MIN_WINDOW drift is undefined, but printed counts
    # still govern the label: 10/8 differentiated, 9/9 identical.
    drift = _drift(tmp_path, {"approach": 10, "explore": 8},
                   {"approach": 10, "explore": 8})
    rep = idiosyncrasy_report(_empty(tick=100), drift_path=drift)
    assert rep["conduct"]["drift_l1"] is None
    assert rep["conduct"]["classification"] == "differentiated"
    drift = _drift(tmp_path, {"approach": 9, "explore": 9},
                   {"approach": 9, "explore": 9})
    rep = idiosyncrasy_report(_empty(tick=100), drift_path=drift)
    assert rep["conduct"]["classification"] == "identical-template"
    # Single action is single; absent sidecar is none.
    drift = _drift(tmp_path, {"approach": 5}, {"approach": 5})
    rep = idiosyncrasy_report(_empty(tick=100), drift_path=drift)
    assert rep["conduct"]["classification"] == "single"
    rep = idiosyncrasy_report(_empty(tick=100),
                              drift_path=tmp_path / "absent.json")
    assert rep["conduct"]["classification"] == "none"
    assert BASIS in _text(_empty(tick=100), tmp_path / "absent.json")


def test_habit_basis_matrix():
    def formed(s1, l1, s2, l2):
        state = _empty(tick=100)
        state["engine"]["habits"] = {
            "formed:attachment:approach": _habit(
                "formed:attachment:approach", "attachment",
                "approach", s1, l1),
            "formed:curiosity:explore": _habit(
                "formed:curiosity:explore", "curiosity",
                "explore", s2, l2)}
        return idiosyncrasy_report(state, drift_path=None)

    assert formed(0.5, 10, 0.5, 20)["formed_habits"][
        "classification"] == "differentiated"
    assert formed(0.5, 10, 0.6, 10)["formed_habits"][
        "classification"] == "differentiated"
    assert formed(0.5, -10000, 0.5, 10)["formed_habits"][
        "classification"] == "differentiated"
    rep = formed(0.5, 10, 0.5, 10)
    assert rep["formed_habits"]["classification"] == \
        "identical-template"
    # Authored: identical strengths stay identical-template
    # whatever last-used says (spec rule), basis stated in text;
    # distinct strengths are differentiated but labelled
    # initialization, never history.
    state = _empty(tick=100)
    state["engine"]["habits"] = {
        "auth_one": _habit("auth_one", "curiosity", "explore",
                           0.64, 10),
        "auth_two": _habit("auth_two", "attachment", "approach",
                           0.64, 90)}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["classification"] == \
        "identical-template"
    out = format_idiosyncrasy_report(rep)
    assert BASIS in out
    assert "initialization, not traceable history" in out
    state["engine"]["habits"]["auth_two"]["strength"] = 0.65
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["classification"] == \
        "differentiated"
    assert "initialization, not traceable history" in \
        format_idiosyncrasy_report(rep)


def test_preference_basis_matrix():
    def prefs(learned, rows):
        state = _empty(tick=200)
        state["engine"]["preferences"] = {
            f"{'learned' if learned else 'auth'}:{i}": _pref(
                f"{'learned' if learned else 'auth'}:{i}", str(i),
                v, c, learned, u)
            for i, (v, c, u) in enumerate(rows)}
        rep = idiosyncrasy_report(state, drift_path=None)
        key = ("learned_preferences" if learned
               else "authored_preferences")
        return rep[key], format_idiosyncrasy_report(rep)

    ch, _ = prefs(True, [(0.4, 0.5, 10), (0.4, 0.5, 10)])
    assert ch["classification"] == "identical-template"
    ch, _ = prefs(True, [(0.4, 0.5, 10), (-0.4, 0.5, 10)])
    assert ch["classification"] == "differentiated"
    assert ch["valence_signs"] == {"positive": 1, "negative": 1,
                                   "zero": 0}
    # Authored updated_tick is not printed, so identical pairs
    # are identical-template with the basis stated.
    ch, out = prefs(False, [(0.4, 0.5, 10), (0.4, 0.5, 190)])
    assert ch["classification"] == "identical-template"
    assert BASIS in out
    assert "190" not in out.split("authored preferences")[1] \
        .split("\n")[0]
    ch, _ = prefs(False, [(0.4, 0.5, 10), (0.4, 0.6, 10)])
    assert ch["classification"] == "differentiated"


def test_claims_and_relationships_basis_matrix():
    def claims(confs):
        state = _empty(tick=100)
        state["engine"]["narrative"] = {
            f"pattern:{i}": _claim(f"pattern:{i}", c, 10)
            for i, c in enumerate(confs)}
        return idiosyncrasy_report(
            state, drift_path=None)["narrative_claims"]

    assert claims([0.8, 0.9])["classification"] == "differentiated"
    assert claims([0.8, 0.8])["classification"] == \
        "identical-template"
    assert claims([0.499, 0.501])["classification"] == "at-floor"
    mixed = claims([0.5, 0.9])
    assert mixed["classification"] == "differentiated"
    assert mixed["at_floor"] == 1
    assert claims([0.9])["classification"] == "single"
    assert claims([0.5])["classification"] == "at-floor"
    assert claims([])["classification"] == "none"

    def rels(rows):
        state = _empty(tick=100)
        state["engine"]["relationships"] = {
            f"person{i}": {"familiarity": f,
                           "last_contact_tick": t}
            for i, (f, t) in enumerate(rows)}
        return idiosyncrasy_report(
            state, drift_path=None)["relationships"]

    # Contact tick is not printed; identical familiarity is
    # identical-template with basis stated.
    assert rels([(0.055, 1), (0.055, 99)])["classification"] == \
        "identical-template"
    assert rels([(0.055, 1), (0.06, 1)])["classification"] == \
        "differentiated"
    assert rels([(0.055, 1)])["classification"] == "single"
    assert rels([])["classification"] == "none"


# -- canonical rendering in every channel --------------------------------

def test_familiarity_canonical_permutations():
    values = [1, 1.0, -0.0, 0.0, 2, 2.0]
    texts = set()
    for perm in itertools.permutations(values):
        state = _empty(tick=100)
        state["engine"]["relationships"] = {
            f"person{i}": {"familiarity": v,
                           "last_contact_tick": i + 1}
            for i, v in enumerate(perm)}
        rep = idiosyncrasy_report(state, drift_path=None)
        assert rep["relationships"]["familiarity_values"] == \
            [0.0, 1, 2]
        assert rep["relationships"]["distinct_familiarity_count"] == 3
        texts.add(format_idiosyncrasy_report(rep))
    assert len(texts) == 1
    for pair, rendered in (((0, -0.0), [0]), ((-0.0, 0.0), [0.0]),
                           ((2 ** 60, float(2 ** 60)), [2 ** 60])):
        for first, second in (pair, pair[::-1]):
            state = _empty(tick=100)
            state["engine"]["relationships"] = {
                "pa": {"familiarity": first, "last_contact_tick": 1},
                "pb": {"familiarity": second, "last_contact_tick": 2}}
            rep = idiosyncrasy_report(state, drift_path=None)
            assert rep["relationships"]["familiarity_values"] == \
                rendered
            assert rep["relationships"]["classification"] == \
                "identical-template"


def test_equal_spelling_collapse_other_channels():
    # Authored strengths: exact large-int vs equal float.
    state = _empty(tick=100)
    state["engine"]["habits"] = {
        "auth_one": _habit("auth_one", "curiosity", "explore",
                           2 ** 60),
        "auth_two": _habit("auth_two", "attachment", "approach",
                           float(2 ** 60))}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["distinct_strength_count"] == 1
    assert rep["authored_habits"]["classification"] == \
        "identical-template"
    state["engine"]["habits"]["auth_two"]["strength"] = 2 ** 60 + 1
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["authored_habits"]["classification"] == \
        "differentiated"
    # Preference pairs: int/float valence, signed-zero confidence.
    state = _empty(tick=100)
    state["engine"]["preferences"] = {
        "learned:a": _pref("learned:a", "a", 1, 0.0, True, 10),
        "learned:b": _pref("learned:b", "b", 1.0, -0.0, True, 10)}
    rep = idiosyncrasy_report(state, drift_path=None)
    learned = rep["learned_preferences"]
    assert learned["distinct_pair_count"] == 1
    assert learned["distinct_triple_count"] == 1
    assert learned["classification"] == "identical-template"
    assert learned["valence_signs"]["positive"] == 2
    # Claim confidences: int/float and signed zero collapse.
    for pair in ((1, 1.0), (-0.0, 0.0)):
        state = _empty(tick=100)
        state["engine"]["narrative"] = {
            "pattern:a": _claim("pattern:a", pair[0], 10),
            "pattern:b": _claim("pattern:b", pair[1], 10)}
        rep = idiosyncrasy_report(state, drift_path=None)
        assert rep["narrative_claims"][
            "distinct_confidence_count"] == 1
        assert rep["narrative_claims"]["classification"] == \
            "identical-template"
    # Formed strengths: distinct count == rendered values count,
    # range endpoints are rendered values, order-independent.
    state = _empty(tick=100)
    state["engine"]["habits"] = {
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.30000000000000004, 10),
        "formed:curiosity:explore": _habit(
            "formed:curiosity:explore", "curiosity", "explore",
            0.7, 20),
        "formed:hunger:seek_contact": _habit(
            "formed:hunger:seek_contact", "hunger", "seek_contact",
            0.7, 20)}
    rep = idiosyncrasy_report(state, drift_path=None)
    formed = rep["formed_habits"]
    assert formed["distinct_strength_count"] == \
        len(formed["strength_values"]) == 2
    assert formed["strength_min"] == formed["strength_values"][0]
    assert formed["strength_max"] == formed["strength_values"][-1]
    assert "0.30000000000000004" in format_idiosyncrasy_report(rep)


def test_conduct_top_tie_and_key_order_canonical(tmp_path):
    texts = []
    for raw in (
            '{"lifetime": {"explore": 50, "approach": 50}, '
            '"window": %s}',
            '{"lifetime": {"approach": 50, "explore": 50}, '
            '"window": %s}'):
        window = [[901 + i, "approach" if i < 50 else "explore"]
                  for i in range(100)]
        path = tmp_path / "personality-drift.json"
        path.write_text(raw % json.dumps(window), encoding="utf-8")
        rep = idiosyncrasy_report(_empty(tick=1000), drift_path=path)
        assert rep["conduct"]["top_actions"] == \
            ["approach", "explore"]
        texts.append(format_idiosyncrasy_report(rep))
    assert texts[0] == texts[1]


# -- summary arithmetic under the new bases -------------------------------

def test_summary_arithmetic_mixed_bases(tmp_path):
    state = _empty(tick=1000)
    # conduct differentiated via window only (r1 basis)
    drift = _drift(tmp_path, {"approach": 500, "explore": 500},
                   {"approach": 99, "explore": 1}, window_start=901)
    state["engine"]["habits"] = {
        # formed identical-template
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.5, 10),
        "formed:curiosity:explore": _habit(
            "formed:curiosity:explore", "curiosity", "explore",
            0.5, 10),
        # authored single
        "auth_one": _habit("auth_one", "curiosity", "explore", 0.64)}
    state["engine"]["preferences"] = {
        # learned differentiated via updated_tick only (r1 basis);
        # authored none
        "learned:a": _pref("learned:a", "a", 0.4, 0.5, True, 5),
        "learned:b": _pref("learned:b", "b", 0.4, 0.5, True, 995)}
    state["engine"]["narrative"] = {
        "pattern:a": _claim("pattern:a", 0.499, 10),
        "pattern:b": _claim("pattern:b", 0.501, 10)}  # at-floor
    state["engine"]["relationships"] = {
        "pa": {"familiarity": 0.055, "last_contact_tick": 1},
        "pb": {"familiarity": 0.055, "last_contact_tick": 2}}
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["summary"]["channels"] == {
        "conduct": "differentiated",
        "formed_habits": "identical-template",
        "authored_habits": "single",
        "learned_preferences": "differentiated",
        "authored_preferences": "none",
        "narrative_claims": "at-floor",
        "relationships": "identical-template"}
    assert rep["summary"]["by_classification"] == {
        "differentiated": 2, "identical-template": 2,
        "single": 1, "none": 1, "at-floor": 1}
    assert sum(rep["summary"]["by_classification"].values()) == 7
    out = format_idiosyncrasy_report(rep)
    assert ("summary: 7 channels — differentiated 2, "
            "identical-template 2, single 1, none 1, at-floor 1"
            in out)
    assert "not a score of individuality" in out


# -- malformed / privacy regressions ---------------------------------------

def test_malformed_adjacent_matrix(tmp_path):
    drift = _drift(tmp_path, {"approach": 1}, {"approach": 1})

    def base():
        state = _empty(tick=100)
        state["engine"]["habits"] = {
            "formed:attachment:approach": _habit(
                "formed:attachment:approach", "attachment",
                "approach", 0.5, 5)}
        state["engine"]["preferences"] = {
            "learned:a": _pref("learned:a", "a", 0.4, 0.5, True, 3)}
        state["engine"]["narrative"] = {
            "pattern:a": _claim("pattern:a", 0.8, 2)}
        state["engine"]["relationships"] = {
            "pa": {"familiarity": 0.5, "last_contact_tick": 1}}
        return state

    cases = {}

    def case(name, mutate):
        state = base()
        mutate(state)
        cases[name] = state

    # Non-string keys in every keyed section (spec: non-string
    # keys -> ValueError, never AttributeError/TypeError).
    case("habit-key-int", lambda s: s["engine"].update(
        habits={1: _habit("x", "attachment", "approach", 0.5, 5)}))
    case("pref-key-int", lambda s: s["engine"].update(
        preferences={1: _pref("learned:a", "a", 0.4, 0.5, True, 3)}))
    case("claim-key-int", lambda s: s["engine"].update(
        narrative={1: _claim("pattern:a", 0.8, 2)}))
    case("rel-key-int", lambda s: s["engine"].update(
        relationships={1: {"familiarity": 0.5,
                           "last_contact_tick": 1}}))
    case("familiarity-bool", lambda s: s["engine"]["relationships"]
         ["pa"].update(familiarity=True))
    case("familiarity-string", lambda s: s["engine"]
         ["relationships"]["pa"].update(familiarity="0.5"))
    case("contact-future", lambda s: s["engine"]["relationships"]
         ["pa"].update(last_contact_tick=101))
    case("habit-last-used-future", lambda s: s["engine"]["habits"]
         ["formed:attachment:approach"].update(last_used_tick=101))
    case("pref-valence-bool", lambda s: s["engine"]["preferences"]
         ["learned:a"].update(valence=True))
    case("claim-confidence-string", lambda s: s["engine"]
         ["narrative"]["pattern:a"].update(confidence="0.8"))
    case("extra-inf-authored-habit", lambda s: s["engine"].update(
        habits={"auth_one": {**_habit("auth_one", "curiosity",
                                      "explore", 0.64),
                             "junk": float("inf")}}))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            idiosyncrasy_report(state, drift_path=drift)

    # Drift sidecar adjacent malformations.
    for raw in (
            '{"lifetime": {"approach": 0}, "window": []}',
            '{"lifetime": {"approach": true}, "window": []}',
            '{"lifetime": {"approach": 1e999}, "window": []}',
            '{"lifetime": {"approach": 1}, '
            '"window": [[1, "not_an_action"]]}',
            '{"lifetime": {"approach": 1, "explore": 1}, '
            '"window": [[1, "approach"], [2, "approach"]]}',
    ):
        path = tmp_path / "personality-drift.json"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            idiosyncrasy_report(base(), drift_path=path)


def test_privacy_adjacent_secrets():
    state = _empty(tick=100)
    state["engine"]["habits"] = {
        "ZXQSECRETauthored": _habit("ZXQSECRETauthored", "curiosity",
                                    "explore", 0.64)}
    state["engine"]["preferences"] = {
        "learned:ZXQSECRETtarget": _pref(
                                   "learned:ZXQSECRETtarget",
                                   "ZXQSECRETtarget", 0.4, 0.5,
                                   True, 3),
        "ZXQSECRETauth": _pref("ZXQSECRETauth", "ZXQSECRETtarget2",
                               -0.4, 0.5, False, 3)}
    state["engine"]["narrative"] = {
        "pattern:ZXQSECRET": _claim("pattern:ZXQSECRET", 0.9, 2)}
    state["engine"]["relationships"] = {
        "ZXQSECRETperson": {"person_id": "ZXQSECRETperson",
                            "familiarity": 0.5,
                            "last_contact_tick": 1}}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert "ZXQSECRET" not in format_idiosyncrasy_report(rep)
    assert "ZXQSECRET" not in repr(rep)


# -- determinism / order independence --------------------------------------

def test_order_independence_all_channels(tmp_path):
    def build(reverse):
        state = _empty(tick=100)
        habits = [
            ("formed:attachment:approach", _habit(
                "formed:attachment:approach", "attachment",
                "approach", 0.5, 10)),
            ("formed:curiosity:explore", _habit(
                "formed:curiosity:explore", "curiosity", "explore",
                0.6, -10000)),
            ("auth_one", _habit("auth_one", "curiosity", "explore",
                                0.64)),
            ("auth_two", _habit("auth_two", "attachment",
                                "approach", 0.64))]
        prefs = [
            ("learned:a", _pref("learned:a", "a", 0.4, 0.5, True, 5)),
            ("learned:b", _pref("learned:b", "b", -0.4, 0.6, True, 50)),
            ("auth:c", _pref("auth:c", "c", 0.0, 0.5, False, 5))]
        claims = [
            ("pattern:a", _claim("pattern:a", 0.8, 10)),
            ("pattern:b", _claim("pattern:b", 0.9, 20))]
        rels = [
            ("pa", {"familiarity": 1, "last_contact_tick": 1}),
            ("pb", {"familiarity": 1.0, "last_contact_tick": 2}),
            ("pc", {"familiarity": -0.0, "last_contact_tick": 3})]
        for name, rows in (("habits", habits),
                           ("preferences", prefs),
                           ("narrative", claims),
                           ("relationships", rels)):
            state["engine"][name] = dict(
                reversed(rows) if reverse else rows)
        return state

    drift = _drift(tmp_path, {"approach": 60, "explore": 40},
                   {"approach": 60, "explore": 40})
    out1 = _text(build(False), drift)
    out2 = _text(build(True), drift)
    assert out1 == out2
    assert out1 == _text(build(False), drift)  # repeat determinism


# -- CLI: read-only + dream isolation, seeded multi-channel ----------------

def _snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_cli_seeded_read_only_and_dream_isolation():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        payload["engine"]["tick"] = 100
        payload["engine"]["habits"] = {
            "formed:attachment:approach": _habit(
                "formed:attachment:approach", "attachment",
                "approach", 0.7, 90),
            "formed:curiosity:explore": _habit(
                "formed:curiosity:explore", "curiosity", "explore",
                0.5),
            "auth_one": _habit("auth_one", "curiosity", "explore",
                               0.64),
            "auth_two": _habit("auth_two", "attachment", "approach",
                               0.64)}
        payload["engine"]["preferences"] = {
            "learned:a": _pref("learned:a", "a", 0.4, 0.5, True, 5),
            "learned:b": _pref("learned:b", "b", 0.4, 0.5, True, 95)}
        payload["engine"]["narrative"] = {
            "pattern:a": _claim("pattern:a", 0.5, 10),
            "pattern:b": _claim("pattern:b", 0.501, 20)}
        payload["engine"]["relationships"] = {
            "pa": {"person_id": "pa", "familiarity": 0.055,
                   "last_contact_tick": 90},
            "pb": {"person_id": "pb", "familiarity": 0.055,
                   "last_contact_tick": 95}}
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    window = [[i + 1, "approach" if i < 60 else "explore"]
              for i in range(100)]
    Path(cli.PERSONALITY_DRIFT).write_text(json.dumps(
        {"lifetime": {"approach": 60, "explore": 40},
         "window": window}), encoding="utf-8")
    root = Path(cli.DB).parent

    def payload_content():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    def sidecars():
        return {k: v for k, v in _snapshot(root).items()
                if not k.endswith("mind.db")}

    before_payload, before_sidecars = payload_content(), sidecars()
    before_files = set(_snapshot(root))
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_idiosyncrasy(argparse.Namespace()) == 0
    out1 = buf.getvalue()
    assert "ZXQSECRET" not in out1
    assert payload_content() == before_payload
    assert sidecars() == before_sidecars
    assert set(_snapshot(root)) == before_files
    assert not [p for p in root.rglob("*.tmp")]
    # Determinism through the CLI.
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_idiosyncrasy(argparse.Namespace()) == 0
    assert buf.getvalue() == out1
    # Dream isolation: only dream-remit may move; inventory fixed.
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_dream(argparse.Namespace(ticks=1)) == 0
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_idiosyncrasy(argparse.Namespace()) == 0
    assert buf.getvalue() == out1


def test_no_shadowing_and_help():
    source = Path(cli.__file__).read_text(encoding="utf-8")
    assert source.count("def cmd_idiosyncrasy(") == 1
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "idiosyncrasy" in buf.getvalue()
