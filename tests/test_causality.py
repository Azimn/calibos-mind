"""Tests for the causality audit instrument (Domain 22).

Spec: goals hidden_files/causality-spec-2026-12-20.md
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

Fitness under test: seeded ledgers/reports -> every row number and
class exact; classification boundaries (0 vs 1 firing, identical
vs distinct familiarity, claim floor 0.501/0.502, absent vs
present-empty ledger, frozen vs varied vs undefined sensorium);
fresh store defined with no sidecar minted and absent-ledger
labelled never-fired distinct from present-empty measured zero;
malformed (missing sections, wrong types, non-finite, duplicate
JSON keys in relied-on sidecars) -> ValueError before any report
line, CLI zero stdout; read-only byte-identical with no .tmp
shadow; dream isolation; determinism; --help lists causality.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.causality import (
    causality_report,
    classify_bypass,
    classify_claims,
    classify_familiarity,
    classify_mood_residue,
    classify_sensorium,
    classify_state_congruent,
    format_causality_report,
    validate_mood_sidecar,
)

DEFAULTS = {"light": 0.5, "noise": 0.2, "temperature": 0.55,
            "novelty": 0.15, "social_presence": 0.0, "clutter": 0.15}


def _claim(key, confidence, tick=100):
    return {"key": key, "proposition": f"claim {key}",
            "confidence": confidence, "valence": 0.1,
            "updated_tick": tick, "evidence_memory_ids": ["r1"]}


def _state():
    """Seeded snapshot at tick 200, live-shaped (2026-12-20 pass):
    familiarity single distinct 0.0550 x4, claims 2/2 at floor,
    sensorium 1/6 varied (novelty decayed)."""
    return {
        "workspace": {"records": [
            {"id": "r1", "tick": 10, "source": "thought"}]},
        "engine": {
            "tick": 200,
            "location": "unknown",
            "relationships": {
                "a": {"familiarity": 0.055, "last_contact_tick": 10},
                "b": {"familiarity": 0.055, "last_contact_tick": 100},
                "c": {"familiarity": 0.055, "last_contact_tick": 150},
                "d": {"familiarity": 0.055, "last_contact_tick": 190},
            },
            "narrative": {
                "pattern:curiosity": _claim("pattern:curiosity", 0.5),
                "pattern:safety": _claim("pattern:safety", 0.501),
            },
            "sensorium": dict(DEFAULTS, novelty=0.01),
        },
    }


def _trace(tick, margin):
    return {"tick": tick, "habit_key": "h", "trigger_channel": "need",
            "chosen_action": "approach", "foregone_action": "rest",
            "dominant_need": "loneliness",
            "dominant_pressure": "attachment", "margin": margin}


def _write_counterfactual(tmp_path, traces):
    path = tmp_path / "counterfactuals.json"
    path.write_text(json.dumps({"records": traces}), encoding="utf-8")
    return path


def _write_gains(tmp_path, entries):
    path = tmp_path / "gain_firings.json"
    path.write_text(json.dumps({"ticks": entries}), encoding="utf-8")
    return path


def _gains_entry(tick, firings, near_state=0, near_mood=0):
    return {"tick": tick, "firings": firings,
            "near_miss": {"state-congruent": near_state,
                          "mood-residue": near_mood}}


def _mood_inputs(would_be=2):
    """Residue above threshold, fast deviation unsettled: records
    naming the pressure are would-be, never boosted now."""
    records = [SimpleNamespace(id=f"m{i}", concepts=("fear",))
               for i in range(would_be)]
    return ({"fear": 0.2}, {"fear": 0.5}, records, ())


def _rep(tmp_path, state=None, counterfactual="seeded",
         gains="seeded", mood="seeded"):
    cf = (_write_counterfactual(
        tmp_path, [_trace(50, 0.1), _trace(150, 0.2),
                   _trace(190, 0.3)])
        if counterfactual == "seeded" else counterfactual)
    gn = (_write_gains(tmp_path, [
        _gains_entry(120, [{"id": "r1",
                            "gains": ["state-congruent"]}],
                     near_state=5, near_mood=3),
        _gains_entry(180, [{"id": "r1",
                            "gains": ["state-congruent"]}])])
        if gains == "seeded" else gains)
    return causality_report(
        _state() if state is None else state,
        counterfactual_path=cf, gains_path=gn,
        mood_inputs=_mood_inputs() if mood == "seeded" else mood)


def _row(rep, state):
    return next(r for r in rep["rows"] if r["state"] == state)


# -- fitness 1: seeded, every number and class exact -------------------------

def test_seeded_every_number_and_class_exact(tmp_path):
    rep = _rep(tmp_path)
    assert rep["tick"] == 200
    assert [r["state"] for r in rep["rows"]] == [
        "formed-habit bypass", "state-congruent gain",
        "mood-residue gain", "relationship familiarity",
        "narrative claims", "sensorium channels"]
    bypass = _row(rep, "formed-habit bypass")
    assert bypass["class"] == "causal"
    assert bypass["evidence"] == {
        "sidecar_present": True, "total_traces": 3,
        "traces_last_100_ticks": 2,
        "margin_mean": pytest.approx(0.2)}
    state_gain = _row(rep, "state-congruent gain")
    assert state_gain["class"] == "causal"
    assert state_gain["evidence"] == {
        "ledger_present": True, "firings": 2, "near_miss": 5}
    mood = _row(rep, "mood-residue gain")
    assert mood["class"] == "decorative"
    assert mood["evidence"] == {
        "ledger_present": True, "firings": 0, "near_miss": 3,
        "would_be": 2}
    assert mood["label"] == "present ledger, measured zero"
    fam = _row(rep, "relationship familiarity")
    assert fam["class"] == "decorative"
    assert fam["label"] == "frozen"
    assert fam["evidence"] == {
        "n_relationships": 4, "distinct_values": [0.055],
        "max_gap": 190, "undefined_gaps": 0}
    claims = _row(rep, "narrative claims")
    assert claims["class"] == "decorative"
    assert claims["evidence"] == {
        "total": 2, "at_floor": 2, "above_floor": 0,
        "below_floor": 0}
    sensorium = _row(rep, "sensorium channels")
    assert sensorium["class"] == "untested"
    assert sensorium["evidence"]["varied"] == 1
    assert sensorium["evidence"]["total_channels"] == 6
    assert sensorium["evidence"]["varied_channels"] == ["novelty"]
    assert sensorium["evidence"]["frozen_channels"] == [
        "light", "noise", "temperature", "social_presence",
        "clutter"]
    assert rep["class_counts"] == {
        "causal": 2, "decorative": 3, "untested": 1}
    text = format_causality_report(rep)
    assert "[causal] formed-habit bypass: 3 counterfactual " \
        "traces (2 in last 100 ticks), margin mean 0.2000" in text
    assert "[decorative] mood-residue gain: 0 ledger firings, " \
        "3 near-miss, 2 would-be" in text
    assert "1 distinct value(s) [0.0550] across 4 " \
        "relationship(s), max contact gap 190 ticks" in text
    assert "2 of 2 claims at floor" in text
    assert "1 of 6 channels varied (novelty)" in text
    assert "decorative constants, not adaptation" in text
    # Gap lines: override absent, functional-only boundary,
    # intervention instruments not run.
    assert "renderer/LLM override unconstrained (absent)" in text
    assert "functional causal contribution only" in text
    assert "no intrinsic physical causality or " \
        "integrated-information claim" in text
    assert "attention replay and removal-test are intervention " \
        "instruments not run by this report" in text
    # Floor claims never presented as priorities.
    assert "not priorities" in text


# -- classification boundaries ------------------------------------------------

def test_classification_boundaries_pure():
    assert classify_bypass(0) == "untested"
    assert classify_bypass(1) == "causal"
    assert classify_state_congruent(0) == "untested"
    assert classify_state_congruent(1) == "causal"
    assert classify_mood_residue(1, 0) == "causal"
    assert classify_mood_residue(0, 1) == "decorative"
    assert classify_mood_residue(0, 0) == "untested"
    assert classify_familiarity([0.055, 0.055]) == "decorative"
    assert classify_familiarity([0.055, 0.056]) == "untested"
    assert classify_familiarity([0.055]) == "untested"
    assert classify_familiarity([]) == "untested"
    assert classify_claims(2, 2) == "decorative"
    assert classify_claims(1, 2) == "untested"
    assert classify_claims(0, 0) == "untested"
    assert classify_sensorium(0, 6, 0) == "decorative"
    assert classify_sensorium(1, 5, 0) == "untested"
    assert classify_sensorium(0, 5, 1) == "untested"


def test_absent_vs_present_empty_sidecars_distinct(tmp_path):
    # Absent both sidecars: never-recorded / never-fired labels.
    rep = _rep(tmp_path, counterfactual=None, gains=None)
    bypass = _row(rep, "formed-habit bypass")
    assert bypass["class"] == "untested"
    assert bypass["evidence"]["total_traces"] == 0
    assert bypass["evidence"]["margin_mean"] is None
    assert "never recorded" in bypass["label"]
    mood = _row(rep, "mood-residue gain")
    assert mood["class"] == "decorative"  # would-be 2, never fired
    assert mood["label"] == "no ledger — never fired"
    state_gain = _row(rep, "state-congruent gain")
    assert state_gain["class"] == "untested"
    assert state_gain["label"] == "no ledger — never fired"
    # Present-empty: measured zeros, distinct labels.
    cf = _write_counterfactual(tmp_path, [])
    gn = _write_gains(tmp_path, [])
    rep = _rep(tmp_path, counterfactual=cf, gains=gn,
               mood=_mood_inputs(0))
    bypass = _row(rep, "formed-habit bypass")
    assert bypass["label"] == "present sidecar, measured zero traces"
    mood = _row(rep, "mood-residue gain")
    assert mood["class"] == "untested"
    assert mood["label"] == "present ledger, measured zero"
    text = format_causality_report(rep)
    assert "margin mean undefined" in text


def test_mood_one_firing_is_causal(tmp_path):
    gn = _write_gains(tmp_path, [_gains_entry(
        120, [{"id": "r1", "gains": ["mood-residue"]}])])
    rep = _rep(tmp_path, gains=gn)
    mood = _row(rep, "mood-residue gain")
    assert mood["class"] == "causal"
    assert mood["evidence"]["firings"] == 1
    assert mood["label"] is None


def test_no_mood_state_would_be_undefined_never_zero(tmp_path):
    rep = _rep(tmp_path, gains=None, mood=None)
    mood = _row(rep, "mood-residue gain")
    assert mood["class"] == "untested"
    assert mood["evidence"]["would_be"] is None
    assert "would-be unavailable" in mood["label"]
    assert "undefined would-be" in format_causality_report(rep)


def test_claim_floor_boundary_0501_vs_0502(tmp_path):
    state = _state()
    state["engine"]["narrative"] = {
        "pattern:a": _claim("pattern:a", 0.501)}
    claims = _row(_rep(tmp_path, state=state), "narrative claims")
    assert claims["class"] == "decorative"
    assert claims["evidence"]["at_floor"] == 1
    state["engine"]["narrative"] = {
        "pattern:a": _claim("pattern:a", 0.502)}
    claims = _row(_rep(tmp_path, state=state), "narrative claims")
    assert claims["class"] == "untested"
    assert claims["evidence"] == {
        "total": 1, "at_floor": 0, "above_floor": 1,
        "below_floor": 0}
    assert "above-floor claims untested" in claims["label"]
    # Below floor is its own bucket, never counted or labelled
    # above floor (critic round 1): 0.499 at floor, 0.498 and a
    # bidirectionally revised 0.2 below it.
    for confidence, at_floor, below_floor in (
            (0.499, 1, 0), (0.498, 0, 1), (0.2, 0, 1)):
        state["engine"]["narrative"] = {
            "pattern:a": _claim("pattern:a", confidence)}
        claims = _row(_rep(tmp_path, state=state),
                      "narrative claims")
        assert claims["evidence"] == {
            "total": 1, "at_floor": at_floor, "above_floor": 0,
            "below_floor": below_floor}
        if below_floor:
            assert claims["class"] == "untested"
            assert "below-floor claims untested" in claims["label"]
            assert "above-floor" not in claims["label"]
            assert "1 below floor" in format_causality_report(
                _rep(tmp_path, state=state))
    state["engine"]["narrative"] = {}
    claims = _row(_rep(tmp_path, state=state), "narrative claims")
    assert claims["class"] == "untested"
    assert claims["evidence"]["total"] == 0


def test_familiarity_distinct_and_undefined_gap(tmp_path):
    state = _state()
    state["engine"]["relationships"]["b"]["familiarity"] = 0.2
    del state["engine"]["relationships"]["a"]["last_contact_tick"]
    fam = _row(_rep(tmp_path, state=state),
               "relationship familiarity")
    assert fam["class"] == "untested"
    assert fam["evidence"]["distinct_values"] == [0.055, 0.2]
    # Max over defined gaps only; the undefined gap is named,
    # never folded in as zero.
    assert fam["evidence"]["max_gap"] == 100
    assert fam["evidence"]["undefined_gaps"] == 1
    assert "(1 undefined)" in format_causality_report(
        _rep(tmp_path, state=state))
    # All gaps undefined: max gap undefined, never 0.
    for rel in state["engine"]["relationships"].values():
        rel.pop("last_contact_tick", None)
        rel["familiarity"] = 0.055
    fam = _row(_rep(tmp_path, state=state),
               "relationship familiarity")
    assert fam["evidence"]["max_gap"] is None
    assert "max contact gap undefined" in format_causality_report(
        _rep(tmp_path, state=state))


def test_sensorium_all_frozen_decorative_undefined_untested(tmp_path):
    state = _state()
    state["engine"]["sensorium"] = dict(DEFAULTS)
    row = _row(_rep(tmp_path, state=state), "sensorium channels")
    assert row["class"] == "decorative"
    assert row["evidence"]["varied"] == 0
    del state["engine"]["sensorium"]["novelty"]
    row = _row(_rep(tmp_path, state=state), "sensorium channels")
    assert row["class"] == "untested"
    assert row["evidence"]["undefined_channels"] == ["novelty"]


# -- malformed ------------------------------------------------------------------

def _mutated(mutate):
    state = _state()
    mutate(state)
    return state


@pytest.mark.parametrize("mutate", [
    lambda s: s.pop("engine"),
    lambda s: s.pop("workspace"),
    lambda s: s["engine"].pop("relationships"),
    lambda s: s["engine"].pop("narrative"),
    lambda s: s["engine"].pop("sensorium"),
    lambda s: s["engine"].pop("location"),
    lambda s: s["workspace"].update(records="nope"),
    lambda s: s["engine"].update(tick=-1),
    lambda s: s["engine"].update(tick="200"),
    lambda s: s["engine"]["relationships"]["a"].update(
        familiarity=float("nan")),
    lambda s: s["engine"]["relationships"]["a"].update(
        familiarity="high"),
    lambda s: s["engine"]["narrative"]["pattern:safety"].update(
        confidence=float("inf")),
    lambda s: s["engine"]["narrative"]["pattern:safety"].pop(
        "confidence"),
    lambda s: s["engine"]["sensorium"].update(noise=2.0),
    lambda s: s["engine"]["sensorium"].update(noise="loud"),
    lambda s: s["engine"].update(unread=float("nan")),
])
def test_malformed_state_raises_value_error(tmp_path, mutate):
    with pytest.raises(ValueError):
        _rep(tmp_path, state=_mutated(mutate))


def test_malformed_sidecars_raise_value_error(tmp_path):
    # Missing section in a present sidecar.
    cf = tmp_path / "counterfactuals.json"
    cf.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        _rep(tmp_path, counterfactual=cf)
    gn = tmp_path / "gain_firings.json"
    gn.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        _rep(tmp_path, gains=gn)
    # Duplicate JSON keys: plain json would last-win; the strict
    # pre-check must reject before any number is read.
    cf.write_text('{"records": [], "records": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        _rep(tmp_path, counterfactual=cf)
    gn.write_text('{"ticks": [], "ticks": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        _rep(tmp_path, gains=gn)
    # Non-finite constant literal.
    cf.write_text('{"records": [{"tick": 1, "margin": NaN}]}',
                  encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        _rep(tmp_path, counterfactual=cf)
    # Future-stamped trace / ledger entry.
    cf = _write_counterfactual(tmp_path, [_trace(201, 0.1)])
    with pytest.raises(ValueError, match="future"):
        _rep(tmp_path, counterfactual=cf)
    gn = _write_gains(tmp_path, [_gains_entry(
        201, [{"id": "r1", "gains": ["mood-residue"]}])])
    with pytest.raises(ValueError, match="future"):
        _rep(tmp_path, gains=gn)


def test_malformed_mood_sidecar_and_inputs(tmp_path):
    mood_path = tmp_path / "mood.json"
    mood_path.write_text('{"residues": {}, "residues": {}}',
                         encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        validate_mood_sidecar(mood_path)
    mood_path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="residues"):
        validate_mood_sidecar(mood_path)
    validate_mood_sidecar(tmp_path / "absent.json")  # defined
    mood_path.write_text('{"residues": {}}', encoding="utf-8")
    validate_mood_sidecar(mood_path)  # present-empty is defined
    # Provider inputs: non-finite residue, duplicate record id,
    # bare-string concepts — never a quiet would-be undercount.
    with pytest.raises(ValueError, match="malformed mood"):
        _rep(tmp_path, mood=({"fear": float("nan")}, {}, [], ()))
    dup = [SimpleNamespace(id="m0", concepts=("fear",))] * 2
    with pytest.raises(ValueError, match="malformed mood"):
        _rep(tmp_path, mood=({"fear": 0.2}, {"fear": 0.5}, dup, ()))
    bare = [SimpleNamespace(id="m0", concepts="fear")]
    with pytest.raises(ValueError, match="malformed mood"):
        _rep(tmp_path, mood=({"fear": 0.2}, {"fear": 0.5}, bare, ()))
    # Present-null mood sidecar is malformed, never absent; a
    # huge-int residue is ValueError, never an OverflowError leak
    # from MoodTracker's number check (critic round 1).
    mood_path.write_text("null", encoding="utf-8")
    with pytest.raises(ValueError, match="not an object"):
        validate_mood_sidecar(mood_path)
    mood_path.write_text(
        '{"residues": {"fear": 1' + "0" * 400 + "}}",
        encoding="utf-8")
    with pytest.raises(ValueError, match="finite"):
        validate_mood_sidecar(mood_path)
    # records/view_ids None are malformed, not empty; iterator
    # concepts are materialized, never silently exhausted to a
    # would-be zero.
    with pytest.raises(ValueError, match="malformed mood"):
        _rep(tmp_path, mood=({}, {}, None, ()))
    with pytest.raises(ValueError, match="malformed mood"):
        _rep(tmp_path, mood=({}, {}, [], None))
    rec = SimpleNamespace(id="m0", concepts=iter(["fear"]))
    rep = _rep(tmp_path, mood=({"fear": 0.2}, {"fear": 0.5},
                               [rec], ()))
    assert _row(rep, "mood-residue gain")["evidence"][
        "would_be"] == 1


def test_present_null_sidecars_and_mixed_relationship_keys(tmp_path):
    # A present gains ledger containing JSON null is malformed,
    # never labelled never-fired (critic round 1); same for the
    # counterfactual sidecar.
    gn = tmp_path / "gain_firings.json"
    gn.write_text("null", encoding="utf-8")
    with pytest.raises(ValueError, match="not an object"):
        _rep(tmp_path, gains=gn)
    cf = tmp_path / "counterfactuals.json"
    cf.write_text("null", encoding="utf-8")
    with pytest.raises(ValueError, match="not an object"):
        _rep(tmp_path, counterfactual=cf)
    # Mixed-type relationship ids: ValueError, not a TypeError
    # leak from sorted() in relationships_report.
    state = _state()
    state["engine"]["relationships"] = {
        1: {"familiarity": 0.1}, "a": {"familiarity": 0.1}}
    with pytest.raises(ValueError, match="relationship id"):
        _rep(tmp_path, state=state)


# -- CLI: fresh, seeded, malformed-zero-stdout, read-only, dream -------------

def _init_store(tick=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _causality_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_causality(argparse.Namespace())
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


def test_fresh_store_defined_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)
    before_payload = _payload_bytes()
    out = _causality_output()
    assert "causality (tick 0) — read-only" in out
    assert "never recorded" in out
    assert "no ledger — never fired" in out
    assert _tree_snapshot(root) == before_tree
    assert _sidecar_bytes(root) == before_sidecars
    assert _payload_bytes() == before_payload
    assert not any(name.endswith(".tmp") for name in before_tree)


def test_cli_seeded_sidecars_exact_lines():
    _init_store(tick=200)
    Path(cli.COUNTERFACTUAL).write_text(json.dumps({"records": [
        _trace(150, 0.2), _trace(190, 0.4)]}), encoding="utf-8")
    Path(cli.GAINS).write_text(json.dumps({"ticks": [
        _gains_entry(120, [{"id": "r1",
                            "gains": ["state-congruent"]}],
                     near_state=5, near_mood=3)]}), encoding="utf-8")
    out = _causality_output()
    assert "[causal] formed-habit bypass: 2 counterfactual " \
        "traces (2 in last 100 ticks), margin mean 0.3000" in out
    assert "[causal] state-congruent gain: 1 ledger firings, " \
        "5 near-miss" in out
    assert "mood-residue gain: 0 ledger firings, 3 near-miss" in out


def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_malformed_cli_zero_stdout(capsys):
    _init_store(tick=200)
    capsys.readouterr()
    _corrupt_payload(lambda p: p["engine"].pop("narrative"))
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_duplicate_key_payload_and_sidecar_zero_stdout(capsys):
    _init_store(tick=200)
    capsys.readouterr()
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, ' + payload[1:],))
        db.commit()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_duplicate_key_gains_sidecar_zero_stdout(capsys):
    _init_store(tick=200)
    capsys.readouterr()
    Path(cli.GAINS).write_text('{"ticks": [], "ticks": []}',
                               encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_mood_sidecar_missing_section_zero_stdout(capsys):
    _init_store(tick=200)
    capsys.readouterr()
    Path(cli.MOOD).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="residues"):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_readonly_and_determinism(tmp_path):
    cf = _write_counterfactual(tmp_path, [_trace(150, 0.2)])
    gn = _write_gains(tmp_path, [_gains_entry(
        120, [{"id": "r1", "gains": ["state-congruent"]}])])
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()
              if p.is_file()}
    rep1 = _rep(tmp_path, counterfactual=cf, gains=gn)
    rep2 = _rep(tmp_path, counterfactual=cf, gains=gn)
    assert rep1 == rep2
    assert format_causality_report(rep1) == \
        format_causality_report(rep2)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()
            if p.is_file()} == before
    assert not any(p.name.endswith(".tmp")
                   for p in tmp_path.iterdir())


def test_dream_ticks_leave_report_inputs_unchanged():
    subject = _init_store(tick=200)
    root = Path(cli.DB).parent
    before_out = _causality_output()
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    assert _causality_output() == before_out


def test_help_lists_causality(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "causality" in capsys.readouterr().out


def test_no_shadowing_cmd_causality():
    import inspect as _inspect
    assert _inspect.getsource(cli).count("def cmd_causality(") == 1


# -- critic round 2 fixes ----------------------------------------------------

@pytest.mark.parametrize("attr", ["SALIENCE", "INTEROCEPTION",
                                  "FAMILIARITY", "AMBIVALENCE",
                                  "HABITS", "DORMANCY",
                                  "EXPECTATIONS",
                                  "PREDICTION_ERRORS"])
def test_cli_construction_sidecar_present_null_rejected(capsys, attr):
    """Present null in a sidecar _subject() construction loads is
    malformed on the causality path, never silently defaulted to
    absent (salience/interoception/familiarity trackers did), zero
    stdout, file not reset or rewritten."""
    _init_store(tick=200)
    capsys.readouterr()
    path = Path(getattr(cli, attr))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("null", encoding="utf-8")
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""
    assert path.read_text(encoding="utf-8") == "null"


def test_mood_dict_containers_are_wrong_types(tmp_path):
    """A dict where a collection of ids/concepts/records belongs
    silently iterates its keys — wrong type, ValueError."""
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({}, {}, [], {"m0": 1}))
    rec = SimpleNamespace(id="m0", concepts={"fear": 1})
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({"fear": 0.2}, {"fear": 0.5}, [rec], ()))
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({}, {}, {"m0": rec}, ()))


def test_near_miss_writer_int_bound(tmp_path):
    """Near-miss is a per-tick count: writer-int range
    (2**63 - 1, the tree-check bound) accepted at the boundary,
    beyond it malformed on the causality path."""
    gn = _write_gains(tmp_path, [
        _gains_entry(10, [], near_state=2 ** 63 - 1)])
    rep = _rep(tmp_path, gains=gn)
    assert _row(rep, "state-congruent gain")["evidence"][
        "near_miss"] == 2 ** 63 - 1
    for bad in (2 ** 63, 10 ** 400):
        gn = _write_gains(tmp_path, [
            _gains_entry(10, [], near_mood=bad)])
        with pytest.raises(ValueError):
            _rep(tmp_path, gains=gn)
