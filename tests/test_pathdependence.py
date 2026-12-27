"""Tests for the path-dependence instrument (Domain 28).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
pathdependence-spec-2026-12-26.md (2026-12-26).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/pathdependence.py — a read-only live
section (tick/records/R, formed habits, bypass traces, learned
preferences, narrative claims, relationship familiarity distinct
values, reusing development/decisions/relationships readers)
plus a synthetic matched-totals order-swap probe on the real
HabitFormationTracker. It installs no quirk, grudge, bias, or
formative weighting as theater, and volume/R is never presented
as sequence evidence.

Probe prediction, hand-derived from habits.py before running:
3 co-fires crystallize at 0.45; disuse decay -0.05 applies only
after formation. A (co-fires, then 2 different-action ticks)
ends 0.45 - 2*0.05 = 0.35; B (same multiset, different-action
ticks first) ends 0.45; divergence A-B = -0.10. Same-order
control identical.

Fitness functions under test:
  1. Seeded store -> every live-section number exact, agreement
     with development/decisions/relationships on the same state.
  2. Order-swap probe: matched multiset verified, predicted
     divergence exact, same-order control identical, probe
     tempfile cleaned up.
  3. Fresh/absent/present-empty defined, nothing minted.
  4. Malformed payload/sidecars (missing sections, wrong types,
     bool-as-int, non-finite incl. unread extra fields,
     duplicate keys, future ticks) -> ValueError before any
     line; CLI zero stdout, no writes.
  5. Claim/preference text and person names never rendered.
  6. Read-only byte-identical incl. probe cleanup; dream
     isolation of the sequence-sensitive lines; determinism.
  7. --help lists pathdependence; exactly one cmd definition
     and one parser registration (shadowing genome).
  8. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
import calibos_mind.pathdependence as pathdependence
from calibos_mind.decisions import decisions_report
from calibos_mind.development import development_report
from calibos_mind.pathdependence import (
    PREDICTED_A_STRENGTH,
    PREDICTED_B_STRENGTH,
    SEQUENCE_A,
    SEQUENCE_B,
    format_pathdependence_report,
    pathdependence_report,
    run_order_swap_probe,
)
from calibos_mind.relationships import relationships_report


# -- fixtures ---------------------------------------------------------------

class _Weights:
    """Known per-record weights: R = 54/55 (development fixture)."""

    WEIGHTS = {"a1": 1.0, "a2": 2.0,
               **{f"g{i}": float(i + 2) for i in range(1, 10)}}

    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return self.WEIGHTS[rid]


def _state():
    """Seeded snapshot at tick 200. Hand counts: 11 records
    (9 grown, 2 authored, R 54/55); formed habits
    curiosity:explore 0.70 last used 190 and
    loneliness:seek_contact 0.64 never used; learned preferences
    4, max updated 170, 30 since; claims 3, 2 at floor, max 190;
    relationships 4, all familiarity 0.055 (1 distinct value)."""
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
                    "strength": 0.70, "cooldown": 2,
                    "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.64, "cooldown": 2,
                    "last_used_tick": -10000},
            },
            "preferences": {
                "seed:tea": {"key": "seed:tea", "target": "tea",
                             "valence": 0.4, "confidence": 0.5,
                             "learned": False, "updated_tick": 0},
                "learned:zxqalpha": {
                    "key": "learned:zxqalpha", "target": "zxqalpha",
                    "valence": 0.4, "confidence": 0.5,
                    "learned": True, "updated_tick": 49},
                "learned:zxqbeta": {
                    "key": "learned:zxqbeta", "target": "zxqbeta",
                    "valence": 0.4, "confidence": 0.5,
                    "learned": True, "updated_tick": 50},
                "learned:zxqgamma": {
                    "key": "learned:zxqgamma", "target": "zxqgamma",
                    "valence": -0.2, "confidence": 0.5,
                    "learned": True, "updated_tick": 150},
                "learned:zxqdelta": {
                    "key": "learned:zxqdelta", "target": "zxqdelta",
                    "valence": 0.1, "confidence": 0.5,
                    "learned": True, "updated_tick": 170},
            },
            "narrative": {
                "pattern:loneliness": {
                    "key": "pattern:loneliness",
                    "proposition": "ZXQCLAIM often lonely.",
                    "confidence": 0.501, "valence": 0.3,
                    "evidence_memory_ids": ["m1"],
                    "updated_tick": 150},
                "pattern:music": {
                    "key": "pattern:music",
                    "proposition": "ZXQCLAIM music matters.",
                    "confidence": 0.5, "valence": 0.2,
                    "evidence_memory_ids": ["m2"],
                    "updated_tick": 170},
                "pattern:curiosity": {
                    "key": "pattern:curiosity",
                    "proposition": "ZXQCLAIM seek new things.",
                    "confidence": 0.5011, "valence": 0.4,
                    "evidence_memory_ids": ["m3"],
                    "updated_tick": 190},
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
            {"id": "a1", "tick": 0, "source": "memory",
             "generated_by": "cartridge"},
            {"id": "a2", "tick": 0, "source": "memory",
             "generated_by": "cartridge"},
            {"id": "g1", "tick": 49, "source": "thought",
             "generated_by": "cognition"},
            {"id": "g2", "tick": 50, "source": "thought",
             "generated_by": "cognition"},
            {"id": "g3", "tick": 50, "source": "memory",
             "generated_by": "voluntary"},
            {"id": "g4", "tick": 99, "source": "perception",
             "generated_by": "cognition"},
            {"id": "g5", "tick": 100, "source": "thought",
             "generated_by": "cognition"},
            {"id": "g6", "tick": 149, "source": "social",
             "generated_by": "voluntary"},
            {"id": "g7", "tick": 150, "source": "thought",
             "generated_by": "cognition"},
            {"id": "g8", "tick": 200, "source": "thought"},
            {"id": "g9", "tick": 200, "source": "imagination",
             "generated_by": "cognition"},
        ]},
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


def _trace(tick):
    return {"tick": tick, "habit_key": "formed:attachment:approach",
            "trigger_channel": "need", "chosen_action": "approach",
            "foregone_action": "seek_contact",
            "dominant_need": "attachment",
            "dominant_pressure": "trust", "margin": 0.11}


def _counterfactual(tmp_path, ticks=(50, 100, 101, 150, 200)):
    """Bypass sidecar: 5 traces; last-100 window at tick 200 is
    100 < t <= 200, so 101/150/200 count (3), 100 excluded."""
    path = tmp_path / "counterfactuals.json"
    path.write_text(json.dumps(
        {"records": [_trace(t) for t in ticks]}), encoding="utf-8")
    return path


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- fitness 1: seeded hand counts -------------------------------------------

def test_seeded_report_exact(tmp_path):
    cf = _counterfactual(tmp_path)
    rep = pathdependence_report(_state(), _Weights(),
                                counterfactual_path=cf)
    assert rep["tick"] == 200
    assert rep["total_records"] == 11
    assert rep["grown"] == 9 and rep["authored"] == 2
    assert rep["R"] == pytest.approx(54 / 55)
    formed = {r["key"]: r for r in rep["formed_habits"]}
    assert rep["formed_habit_count"] == 2
    assert formed["formed:curiosity:explore"] == {
        "key": "formed:curiosity:explore", "strength": 0.70,
        "last_used_tick": 190, "never_used": False}
    assert formed["formed:loneliness:seek_contact"] == {
        "key": "formed:loneliness:seek_contact", "strength": 0.64,
        "last_used_tick": None, "never_used": True}
    assert rep["bypass"] == {"present": True, "total": 5,
                             "in_window": 3, "window": 100}
    assert rep["learned_preferences"] == {
        "count": 4, "max_updated_tick": 170,
        "ticks_since_most_recent": 30}
    assert rep["narrative_claims"] == {
        "count": 3, "at_floor": 2, "max_updated_tick": 190,
        "ticks_since_most_recent": 10}
    assert rep["relationships"] == {
        "count": 4, "distinct_familiarity_count": 1,
        "familiarity_values": [0.055]}


def test_seeded_text_and_no_text_leak(tmp_path):
    rep = pathdependence_report(
        _state(), _Weights(),
        counterfactual_path=_counterfactual(tmp_path))
    out = format_pathdependence_report(rep)
    assert "pathdependence (tick 200, 11 records) — read-only" in out
    assert "records: 9 grown, 2 authored, 11 total" in out
    assert "R = 0.982" in out
    assert ('"formed:loneliness:seek_contact": strength 0.6400, '
            'never used') in out
    assert "-10000" not in out
    assert "bypass traces: 5 total, 3 in last 100 ticks" in out
    assert ("learned preferences: 4 total, max updated_tick 170, "
            "30 ticks since most recent update") in out
    assert ("narrative claims: 3 total, 2 at floor, max "
            "updated_tick 190, 10 ticks since most recent update"
            ) in out
    assert ("relationships: 4 total; distinct familiarity "
            "values: 1 (0.055)") in out
    # Claim/preference text and person names never rendered,
    # nor carried in the dict.
    for leak in ("ZXQCLAIM", "zxqalpha", "zxqperson"):
        assert leak not in out
        assert leak not in repr(rep)
    # Gap lines: all five, relationships wording tracks count 1.
    assert "gaps (unmeasured, not passed):" in out
    assert "no live twin" in out
    assert "not a person-level" in out
    assert "not sequence evidence" in out
    assert "identical familiarity value 0.055" in out
    assert "no differentiated trajectory" in out
    assert "early-experience interpretation shift is untested" in out
    # Volume/R never presented as sequence evidence.
    assert "volume/R is accumulation, not sequence evidence" in out


def test_agrees_with_development_decisions_relationships(tmp_path):
    state = _state()
    cf = _counterfactual(tmp_path)
    rep = pathdependence_report(state, _Weights(),
                                counterfactual_path=cf)
    dev = development_report(state, _Weights())
    dec = decisions_report(200, counterfactual_path=cf,
                           ambivalence_path=None)
    rel = relationships_report(state)
    assert rep["grown"] == dev["grown"]
    assert rep["authored"] == dev["authored"]
    assert rep["R"] == pytest.approx(dev["R"])
    assert rep["formed_habits"] == dev["habits"]["formed"]
    assert rep["learned_preferences"]["count"] == \
        dev["preferences"]["learned"]
    assert rep["narrative_claims"]["at_floor"] == \
        dev["claims"]["at_floor"]
    assert rep["bypass"]["total"] == dec["total_traces"]
    assert rep["bypass"]["in_window"] == dec["traces_in_window"]
    assert rep["relationships"]["count"] == rel["n_relationships"]
    assert rep["relationships"]["familiarity_values"] == sorted(
        {r["familiarity"] for r in rel["rows"]})


def test_differentiated_familiarity_gap_wording(tmp_path):
    state = _state()
    rels = state["engine"]["relationships"]
    rels["zxqperson2"]["familiarity"] = 0.5
    rels["zxqperson3"]["familiarity"] = 0.5
    rep = pathdependence_report(
        state, _Weights(),
        counterfactual_path=_counterfactual(tmp_path))
    assert rep["relationships"] == {
        "count": 4, "distinct_familiarity_count": 2,
        "familiarity_values": [0.055, 0.5]}
    out = format_pathdependence_report(rep)
    assert "distinct familiarity values: 2 (0.055, 0.5)" in out
    assert "2 distinct values across 4 relationships" in out
    assert "no per-relationship trajectory history" in out
    assert "identical familiarity" not in out


# -- fitness 2: the order-swap probe ------------------------------------------

def test_probe_matched_multiset_and_predicted_divergence():
    # Matched totals verified independently of the report.
    assert Counter(SEQUENCE_A) == Counter(SEQUENCE_B)
    assert SEQUENCE_A != SEQUENCE_B
    assert len(SEQUENCE_A) == len(SEQUENCE_B) == 5
    # Prediction stated in code from formation/decay rules.
    assert PREDICTED_A_STRENGTH == 0.35
    assert PREDICTED_B_STRENGTH == 0.45
    probe = run_order_swap_probe()
    assert probe["matched_multiset"] is True
    assert probe["final_a"] == {
        "formed:loneliness:seek_contact": 0.35}
    assert probe["final_b"] == {
        "formed:loneliness:seek_contact": 0.45}
    assert probe["strength_a"] == 0.35
    assert probe["strength_b"] == 0.45
    assert probe["divergence"] == -0.10
    assert probe["predicted_divergence"] == -0.10
    assert probe["divergence_as_predicted"] is True
    assert probe["control_identical"] is True


def test_probe_text_states_prediction_and_control(tmp_path):
    rep = pathdependence_report(
        _state(), _Weights(),
        counterfactual_path=_counterfactual(tmp_path))
    out = format_pathdependence_report(rep)
    assert "matched multiset" in out and ": yes" in out
    assert ("sequence A (co-fires first): "
            "loneliness:seek_contact, loneliness:seek_contact, "
            "loneliness:seek_contact, loneliness:approach, "
            "loneliness:approach") in out
    assert ("sequence B (different action first): "
            "loneliness:approach, loneliness:approach, "
            "loneliness:seek_contact, loneliness:seek_contact, "
            "loneliness:seek_contact") in out
    assert "predicted before running" in out
    assert "strength 0.3500, B 0.4500, divergence A-B -0.1000" in out
    assert "actual: A strength 0.3500, B strength 0.4500" in out
    assert "predicted divergence occurred" in out
    assert "mechanism-level" in out
    assert "same-order control (sequence A twice): identical" in out


def test_probe_tempfile_cleaned_up(monkeypatch):
    created = []

    class _Recording(TemporaryDirectory):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            created.append(self.name)

    monkeypatch.setattr(pathdependence, "TemporaryDirectory",
                        _Recording)
    probe = run_order_swap_probe()
    assert probe["divergence_as_predicted"] is True
    assert len(created) == 1
    assert not Path(created[0]).exists(), "probe state left behind!"


# -- fitness 3: fresh / absent / present-empty --------------------------------

def test_fresh_state_defined_undefined(tmp_path):
    absent = tmp_path / "nope.json"
    rep = pathdependence_report(_empty_state(), _Weights(),
                                counterfactual_path=absent)
    assert rep["tick"] == 0 and rep["total_records"] == 0
    assert rep["R"] is None
    assert rep["formed_habit_count"] == 0
    assert rep["bypass"] == {"present": False, "total": 0,
                             "in_window": 0, "window": 100}
    assert rep["learned_preferences"] == {
        "count": 0, "max_updated_tick": None,
        "ticks_since_most_recent": None}
    assert rep["narrative_claims"]["count"] == 0
    assert rep["relationships"] == {
        "count": 0, "distinct_familiarity_count": 0,
        "familiarity_values": []}
    assert not absent.exists(), "absent sidecar minted!"
    out = format_pathdependence_report(rep)
    assert "R: undefined" in out
    assert "formed habits: none — 0 total" in out
    assert "no counterfactual sidecar (absent, not present-empty)" in out
    assert "learned preferences: none — 0 total" in out
    assert "narrative claims: none — 0 total, 0 at floor" in out
    assert "relationships: none — 0 total" in out
    assert "no relationships exist" in out
    assert "gaps (unmeasured, not passed):" in out
    assert "predicted divergence occurred" in out


def test_present_empty_counterfactual_distinct_from_absent(tmp_path):
    path = tmp_path / "counterfactuals.json"
    path.write_text('{"records": []}', encoding="utf-8")
    rep = pathdependence_report(_empty_state(), _Weights(),
                                counterfactual_path=path)
    assert rep["bypass"]["present"] is True
    assert rep["bypass"]["total"] == 0
    out = format_pathdependence_report(rep)
    assert "bypass traces: 0 total, 0 in last 100 ticks" in out
    assert "sidecar present, empty" in out
    assert "no counterfactual sidecar" not in out


# -- fitness 4: malformed inputs ----------------------------------------------

def test_malformed_state_raises(tmp_path):
    cf = _counterfactual(tmp_path)
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-relationships",
         lambda s: s["engine"].pop("relationships"))
    case("relationships-not-dict",
         lambda s: s["engine"].update(relationships=[]))
    case("familiarity-bool",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=True))
    case("familiarity-nan",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=float("nan")))
    case("familiarity-huge-int",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(familiarity=10 ** 40))
    case("familiarity-missing",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .pop("familiarity"))
    case("contact-future",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(last_contact_tick=201))
    case("contact-bool",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(last_contact_tick=True))
    case("missing-habits", lambda s: s["engine"].pop("habits"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    case("pref-updated-future",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(updated_tick=201))
    case("claim-confidence-inf",
         lambda s: s["engine"]["narrative"]["pattern:music"]
         .update(confidence=float("inf")))
    case("nonfinite-unread-field",
         lambda s: s["engine"].update(junk=float("inf")))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            pathdependence_report(state, _Weights(),
                                  counterfactual_path=cf)


def test_malformed_counterfactual_raises(tmp_path):
    bad = (
        "not json {{{",
        '["a", "list"]',
        "{}",                                   # missing section
        '{"records": "corrupt"}',
        '{"records": [], "records": []}',       # duplicate keys
        '{"records": [], "junk": 1e999}',       # non-finite extra
        '{"records": [], "junk": NaN}',
        json.dumps({"records": [_trace(201)]}),  # future tick
        json.dumps({"records": [_trace(True)]}),  # bool tick
        json.dumps({"records": [
            {**_trace(10), "margin": "wide"}]}),
        json.dumps({"records": [
            {k: v for k, v in _trace(10).items()
             if k != "margin"}]}),
    )
    for raw in bad:
        path = tmp_path / "counterfactuals.json"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            pathdependence_report(_state(), _Weights(),
                                  counterfactual_path=path)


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
    rc, out = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc == 0, out
    assert "pathdependence (tick 0, 6 records) — read-only" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    assert "predicted divergence occurred" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.COUNTERFACTUAL).write_text(
        json.dumps({"records": [_trace(0)]}), encoding="utf-8")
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
    rc1, out1 = _run(cli.cmd_pathdependence, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert "bypass traces: 1 total, 1 in last 100 ticks" in out1, out1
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
            cli.cmd_pathdependence(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing relationships section in the raw payload.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p["engine"].pop("relationships"))
    assert_refused()
    # Duplicate keys in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    assert_refused()
    # Corrupt counterfactual sidecars: duplicate keys, future
    # trace, non-finite extra field.
    for raw in ('{"records": [], "records": []}',
                json.dumps({"records": [_trace(1)]}),
                '{"records": [], "junk": 1e999}'):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        Path(cli.COUNTERFACTUAL).write_text(raw, encoding="utf-8")
        assert_refused()
    # Corrupt salience sidecar (R must not print from defaults).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.SALIENCE).write_text('{"weights": "corrupt"}',
                                  encoding="utf-8")
    assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/conduct: the sequence-sensitive live
    lines, probe, and gaps are byte-identical across a dream
    tick; the record total tracks the store exactly."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc2 == 0, out2
    assert "pathdependence (tick 0," in out1
    assert "pathdependence (tick 0," in out2
    n_after = len(cli._subject().inspect()["workspace"]["records"])
    assert f"pathdependence (tick 0, {n_after} records)" in out2, out2
    stable = ("formed habits:", "bypass traces:",
              "learned preferences:", "narrative claims:",
              "relationships:")
    for marker in stable:
        line1 = [ln for ln in out1.splitlines() if marker in ln]
        line2 = [ln for ln in out2.splitlines() if marker in ln]
        assert line1 == line2, (marker, out1, out2)
    tail1 = out1[out1.index("  synthetic matched-totals"):]
    tail2 = out2[out2.index("  synthetic matched-totals"):]
    assert tail1 == tail2, (tail1, tail2)


def test_report_repeatable_and_order_independent(tmp_path):
    cf = _counterfactual(tmp_path)
    rep1 = pathdependence_report(_state(), _Weights(),
                                 counterfactual_path=cf)
    state = _state()
    state["workspace"]["records"] = list(
        reversed(state["workspace"]["records"]))
    state["engine"]["relationships"] = dict(reversed(
        list(state["engine"]["relationships"].items())))
    state["engine"]["habits"] = dict(reversed(
        list(state["engine"]["habits"].items())))
    rep2 = pathdependence_report(state, _Weights(),
                                 counterfactual_path=cf)
    assert rep1 == rep2
    assert format_pathdependence_report(rep1) == \
        format_pathdependence_report(rep2)


def test_help_lists_pathdependence(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "pathdependence" in capsys.readouterr().out


def test_no_shadowing_cmd_pathdependence():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_pathdependence(") == 1
    assert src.count('add_parser("pathdependence"') == 1
