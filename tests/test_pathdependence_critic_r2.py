"""Critic round 2 attacks on `mind pathdependence` (Domain 28).

Round 1 FAIL: (1) non-string relationship keys leaked TypeError,
(2) single-relationship gap wording claimed identical template
values. Builder claims both fixed scoped to pathdependence.py.
This file verifies those fixes cold across adjacent shapes and
attacks the neighbouring classes: relationship counts 0/1/2
wording, other non-string/mixed key shapes in every section this
command reads, and gap wording vs measured values at other
boundaries (incl. exact distinct-familiarity counting, the
causality.py exact-equality precedent). Synthetic stores only,
under pytest (conftest redirect); no monkeypatch.undo().
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calibos_mind.pathdependence import (
    format_pathdependence_report,
    pathdependence_report,
    validate_raw_payload,
)
from calibos_mind.relationships import relationships_report


class _Weights:
    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return {"a1": 1.0, "g1": 3.0}[rid]


def _state(relationships=None):
    if relationships is None:
        relationships = {
            f"zxqperson{i}": {"familiarity": 0.055,
                              "last_contact_tick": 10}
            for i in range(1, 5)}
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.64, "cooldown": 2,
                    "last_used_tick": -10000}},
            "preferences": {
                "learned:zxqalpha": {
                    "key": "learned:zxqalpha", "target": "zxqalpha",
                    "valence": 0.4, "confidence": 0.5,
                    "learned": True, "updated_tick": 170}},
            "narrative": {
                "pattern:music": {
                    "key": "pattern:music",
                    "proposition": "ZXQCLAIM music matters.",
                    "confidence": 0.5, "valence": 0.2,
                    "evidence_memory_ids": ["m2"],
                    "updated_tick": 190}},
            "relationships": relationships,
            "concerns": {},
            "unresolved": [],
        },
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": [
            {"id": "a1", "tick": 0, "source": "memory",
             "generated_by": "cartridge"},
            {"id": "g1", "tick": 100, "source": "thought",
             "generated_by": "cognition"}]},
        "trace": [],
    }


def _rep(tmp_path, relationships):
    return pathdependence_report(
        _state(relationships), _Weights(),
        counterfactual_path=tmp_path / "no.json")


def _rel(familiarity):
    return {"familiarity": familiarity, "last_contact_tick": 10}


# -- R1 fix 1 cold: non-string relationship keys, every shape --------------

@pytest.mark.parametrize("bad_key", [1, 1.5, True, None, ("a",),
                                     b"a", frozenset({"a"})])
def test_nonstring_relationship_key_alone_valueerror(tmp_path, bad_key):
    # Alone: sorted() would NOT crash on a single key, so this
    # pins the type refusal itself, not just the mixed-sort leak.
    with pytest.raises(ValueError):
        _rep(tmp_path, {bad_key: _rel(0.1)})


@pytest.mark.parametrize("bad_key", [1, 1.5, True, None, ("a",),
                                     b"a"])
def test_nonstring_relationship_key_mixed_valueerror(tmp_path, bad_key):
    with pytest.raises(ValueError):
        _rep(tmp_path, {bad_key: _rel(0.1), "zxqperson": _rel(0.2)})


def test_nonstring_relationship_keys_raw_payload_valueerror():
    # The CLI pre-validation path, not only the report path.
    payload = _state({1: _rel(0.1), "zxqperson": _rel(0.2)})
    with pytest.raises(ValueError):
        validate_raw_payload(payload)


def test_relationship_key_validator_does_not_swallow_missing():
    # The early-return shapes (missing / non-dict section) must
    # still be refused by the delegated validator, never pass.
    for mutate in (
            lambda s: s["engine"].pop("relationships"),
            lambda s: s["engine"].update(relationships=[]),
            lambda s: s["engine"].update(relationships=None),
            lambda s: s.pop("engine")):
        state = _state()
        mutate(state)
        with pytest.raises(ValueError):
            validate_raw_payload(state)


# -- adjacent: non-string/mixed keys in other sections read -----------------

def test_nonstring_keys_other_sections_valueerror(tmp_path):
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("habits-int-key", lambda s: s["engine"]["habits"].update(
        {1: dict(next(iter(s["engine"]["habits"].values())))}))
    case("preferences-int-key",
         lambda s: s["engine"]["preferences"].update(
             {1: dict(next(iter(
                 s["engine"]["preferences"].values())))}))
    case("narrative-int-key",
         lambda s: s["engine"]["narrative"].update(
             {1: dict(next(iter(s["engine"]["narrative"].values())))}))
    case("concerns-int-key", lambda s: s["engine"].update(
        concerns={1: {"key": "x", "description": "y"},
                  "c": {"key": "c", "description": "z"}}))
    case("commitments-int-key", lambda s: s["continuity"].update(
        commitments={1: {}, "c": {}}))
    case("record-id-int",
         lambda s: s["workspace"]["records"][0].update(id=1))
    case("record-source-int",
         lambda s: s["workspace"]["records"][0].update(source=1))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            pathdependence_report(
                state, _Weights(),
                counterfactual_path=tmp_path / "no.json")


# -- R1 fix 2 cold + counts 0/1/2 wording vs measured values ---------------

def test_count_zero_wording(tmp_path):
    rep = _rep(tmp_path, {})
    assert rep["relationships"] == {
        "count": 0, "distinct_familiarity_count": 0,
        "familiarity_values": []}
    out = format_pathdependence_report(rep)
    assert "no relationships exist" in out
    assert "identical" not in out.split("gaps (unmeasured")[1]


def test_count_one_wording(tmp_path):
    rep = _rep(tmp_path, {"zxqperson": _rel(0.055)})
    assert rep["relationships"]["count"] == 1
    assert rep["relationships"]["distinct_familiarity_count"] == 1
    out = format_pathdependence_report(rep)
    assert "a single relationship exists" in out
    assert "identical template" not in out
    assert "all 1 relationships" not in out
    assert "zxqperson" not in out


def test_count_two_identical_wording(tmp_path):
    rep = _rep(tmp_path, {"a": _rel(0.055), "b": _rel(0.055)})
    assert rep["relationships"]["distinct_familiarity_count"] == 1
    out = format_pathdependence_report(rep)
    assert "all 2 relationships carry the identical " \
        "familiarity value 0.055" in out


def test_count_two_distinct_wording(tmp_path):
    rep = _rep(tmp_path, {"a": _rel(0.055), "b": _rel(0.5)})
    assert rep["relationships"]["distinct_familiarity_count"] == 2
    out = format_pathdependence_report(rep)
    assert "2 distinct values across 2 relationships" in out
    assert "identical" not in out.split("gaps (unmeasured")[1]


def test_all_distinct_wording(tmp_path):
    rep = _rep(tmp_path, {"a": _rel(0.1), "b": _rel(0.2),
                          "c": _rel(0.3)})
    assert rep["relationships"]["distinct_familiarity_count"] == 3
    out = format_pathdependence_report(rep)
    assert "3 distinct values across 3 relationships" in out
    assert "no per-relationship trajectory history" in out


def test_int_float_equal_familiarity_collapses(tmp_path):
    # Numerically equal int/float is ONE distinct value; -0.0/0.0
    # likewise (exact-equality semantics, causality precedent).
    rep = _rep(tmp_path, {"a": _rel(1), "b": _rel(1.0),
                          "c": _rel(-0.0), "d": _rel(0.0)})
    assert rep["relationships"]["distinct_familiarity_count"] == 2


# -- exact distinct counting at the float-collapse boundary -----------------

def test_distinct_familiarity_exact_for_large_ints(tmp_path):
    """relationships.py accepts int familiarity (finite number);
    causality.py counts distinct values by exact set equality,
    and the builder's own agreement test asserts
    familiarity_values == sorted({row familiarity}). Converting
    through float() collapses 2**60 and 2**60+1 (float spacing
    256 there) into one value, so the report would claim
    identical template values for two measurably different
    stored values — gap wording contradicting measured values,
    the R1 defect class at the next boundary."""
    state = _state({"a": _rel(2 ** 60), "b": _rel(2 ** 60 + 1)})
    rows = relationships_report(state)["rows"]
    assert len({row["familiarity"] for row in rows}) == 2
    rep = pathdependence_report(
        copy.deepcopy(state), _Weights(),
        counterfactual_path=tmp_path / "no.json")
    assert rep["relationships"]["distinct_familiarity_count"] == 2
    assert rep["relationships"]["familiarity_values"] == \
        [2 ** 60, 2 ** 60 + 1]
    out = format_pathdependence_report(rep)
    assert "identical template" not in out
    assert "2 distinct values across 2 relationships" in out
