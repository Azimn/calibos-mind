"""Critic round-1 attacks on the agency report instrument.

Spec: goals hidden_files/agency-spec-2026-12-17.md
Every objection is a test. All stores synthetic via the conftest
autouse redirect of ALL cli store paths; no undo call anywhere;
nothing runs outside pytest.

Grounding for the provenance attack (test-premise check): the
engine's temporal projection stamps records
generated_by="expectation:<expectation-id>" (endogenous
_project_temporal / unresolved-concern path yield
"expectation:" + e.id) and "commitment:<id>" / "concern:<key>".
No writer emits the bare stamp "expectation". Live aggregate
stamp histogram at tick 1658 (prefix patterns only): expectation:
14 records, bare "expectation" 0. A class named "expectation"
that only matches the bare stamp is a dead branch: the 14 real
expectation-origin records land in "other" and the expectation
class reports a quiet zero that disagrees with the hand count.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.agency import agency_report, format_agency_report
from calibos_mind.motivation import NEEDS


def _record(rid, tick, generated_by, source="memory"):
    return {"id": rid, "tick": tick, "generated_by": generated_by,
            "source": source}


def _state(records=(), tick=200):
    needs = {need: 0.5 for need in NEEDS}
    return {
        "workspace": {"records": list(records)},
        "engine": {"tick": tick, "needs": needs, "habits": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _rep(state):
    return agency_report(
        state,
        deferrals_path=cli.DEFERRALS,
        drift_path=cli.PERSONALITY_DRIFT,
        counterfactual_path=cli.COUNTERFACTUAL,
        inbox_path=cli.INBOX)


# -- Attack 1: provenance class definitions vs writer stamps -----------------

def test_expectation_prefix_stamps_count_as_expectation_class():
    # Writer stamps are "expectation:<id>", never bare "expectation".
    state = _state([
        _record("r1", 190, "expectation:inbox:p1"),
        _record("r2", 191, "expectation:e-other"),
        _record("r3", 192, "voluntary"),
    ])
    init = _rep(state)["initiation"]
    assert init["classes"]["expectation"] == 2
    assert init["classes"]["other"] == 0
    assert init["window_classes"]["expectation"] == 2
    assert sum(init["classes"].values()) == init["total"] == 3


def test_other_writer_stamps_stay_visible_as_stored():
    # commitment:/concern:/attention have no named class in the
    # spec; they must at least be listed as stored under other,
    # never silently bucketed away.
    state = _state([
        _record("r1", 190, "commitment:c1"),
        _record("r2", 191, "concern:prospective:x"),
        _record("r3", 192, "attention"),
    ])
    init = _rep(state)["initiation"]
    assert init["classes"]["other"] == 3
    assert init["other_values"] == {
        "attention": 1, "commitment:c1": 1,
        "concern:prospective:x": 1}


def test_count_list_framing_is_injective():
    # Spec: one-line INJECTIVE escaping for rendered keys. The
    # escape is injective per string, but the "name count, name
    # count" framing must not let two different count maps render
    # as the same line: {"a 1, b": 1} vs {"a": 1, "b": 1} both
    # render "a 1, b 1" under naive framing.
    one = _state([_record("r1", 190, "a 1, b")])
    two = _state([_record("r1", 190, "a"),
                  _record("r2", 191, "b")])
    text_one = format_agency_report(_rep(one))
    text_two = format_agency_report(_rep(two))
    line_one = [ln for ln in text_one.splitlines()
                if "other stamps" in ln]
    line_two = [ln for ln in text_two.splitlines()
                if "other stamps" in ln]
    assert line_one and line_two
    assert line_one != line_two


# -- Attack 2: weariness composition identity incl. social load --------------

def test_weariness_matches_live_composition_with_social_load():
    # 22 contact events in the trailing 50 ticks (social term
    # saturates at 1.0), one at the tick-50 boundary excluded.
    # Agency weariness must equal attention._live_weariness on the
    # same inputs exactly — one weariness, not a parallel formula.
    from calibos_mind.attention import _live_weariness

    records = [_record(f"s{i}", 151 + i, "answered:p@x")
               for i in range(22)]
    records.append(_record("s-boundary", 150, "answered:p@x"))
    state = _state(records)
    state["engine"]["needs"]["focus"] = 1.0
    state["engine"]["needs"]["fatigue"] = 0.1
    rep = _rep(state)
    expected = _live_weariness({
        "commitments": {}, "expectations": {},
        "records": records, "tick": 200,
        "needs": state["engine"]["needs"]})
    assert expected == pytest.approx(1.0)
    assert rep["deferral"]["weariness"] == pytest.approx(expected)
    buckets = {b["name"]: b for b in rep["deferral"]["buckets"]}
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["personal"]["at_or_above_gate"] is True


def test_gate_just_below_boundary_is_below():
    state = _state()
    state["engine"]["needs"]["focus"] = 1.0
    state["engine"]["needs"]["fatigue"] = 0.5499
    rep = _rep(state)
    assert rep["deferral"]["weariness"] == pytest.approx(0.5499)
    buckets = {b["name"]: b for b in rep["deferral"]["buckets"]}
    assert buckets["work"]["at_or_above_gate"] is False


# -- Attack 3: malformed raw payload through the CLI -------------------------
# agency_report validates the inspect() snapshot; the CLI must not
# let the engine loader silently fill/drop/coerce a malformed raw
# payload into a measured-looking report, and every malformed
# payload must surface as ValueError with zero stdout.

def _init_and_mutate_payload(mutate):
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _assert_cli_value_error(capsys):
    capsys.readouterr()
    with pytest.raises(ValueError):
        cli.cmd_agency(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_cli_missing_single_need_is_malformed(capsys):
    # The engine always writes every need; a raw payload missing
    # one must not be loader-filled into a weariness number.
    _init_and_mutate_payload(
        lambda p: p["engine"]["needs"].pop("focus"))
    _assert_cli_value_error(capsys)


def test_cli_bool_need_is_malformed(capsys):
    _init_and_mutate_payload(
        lambda p: p["engine"]["needs"].update(fatigue=True))
    _assert_cli_value_error(capsys)


def test_cli_string_need_is_malformed(capsys):
    _init_and_mutate_payload(
        lambda p: p["engine"]["needs"].update(fatigue="high"))
    _assert_cli_value_error(capsys)


def _seed_commitment(payload, **overrides):
    item = {
        "id": "c1", "actor": "self", "description": "do c1",
        "beneficiary": "self", "created_tick": 0, "due_tick": None,
        "importance": 0.5, "evidence_ids": [], "status": "open",
        "outcome": None, "resolved_tick": None}
    item.update(overrides)
    payload["continuity"]["commitments"] = {"c1": item}


def test_cli_commitment_unknown_status_is_malformed(capsys):
    _init_and_mutate_payload(
        lambda p: _seed_commitment(p, status="pending"))
    _assert_cli_value_error(capsys)


def test_cli_commitment_missing_actor_is_malformed(capsys):
    def mutate(p):
        _seed_commitment(p)
        del p["continuity"]["commitments"]["c1"]["actor"]
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


def test_cli_expectation_unknown_status_is_malformed(capsys):
    def mutate(p):
        p["continuity"]["expectations"] = {"inbox:p1": {
            "id": "inbox:p1", "proposition": "reply comes",
            "created_tick": 0, "due_tick": 3, "confidence": 0.6,
            "source_record_ids": [], "status": "open",
            "outcome": None, "prediction_error": None,
            "resolved_tick": None}}
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


def test_cli_record_non_object_is_malformed(capsys):
    _init_and_mutate_payload(
        lambda p: p["workspace"]["records"].append("junk"))
    _assert_cli_value_error(capsys)


def test_cli_record_missing_id_is_malformed(capsys):
    def mutate(p):
        rec = dict(p["workspace"]["records"][0])
        del rec["id"]
        p["workspace"]["records"].append(rec)
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


def test_cli_record_int_stamp_is_malformed(capsys):
    def mutate(p):
        p["workspace"]["records"][0]["generated_by"] = 123
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


def test_cli_habit_string_strength_is_malformed(capsys):
    def mutate(p):
        p["engine"]["habits"] = {"formed:curiosity:explore": {
            "key": "formed:curiosity:explore",
            "trigger": "curiosity", "action": "explore",
            "strength": "strong", "cooldown": 0,
            "last_used_tick": -10000}}
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


def test_cli_non_string_payload_column_is_value_error(capsys):
    # SQLite is typeless: a payload column holding an integer is
    # malformed input and must surface as ValueError, not a leaked
    # TypeError from json.loads.
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=123 WHERE id=1")
        db.commit()
    _assert_cli_value_error(capsys)


def test_cli_non_finite_float_in_payload_is_malformed(capsys):
    # 1e999 parses to inf. Spec: non-finite payload values are
    # malformed -> ValueError, even in a field the report does
    # not otherwise read.
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        payload["engine"]["zzz_probe"] = 0
        text = json.dumps(payload).replace(
            '"zzz_probe": 0', '"zzz_probe": 1e999')
        assert "1e999" in text
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (text,))
        db.commit()
    _assert_cli_value_error(capsys)


# -- Attack 4: genome spot checks ---------------------------------------------

def test_no_shadowing_definitions():
    src = Path(cli.__file__).read_text(encoding="utf-8")
    assert src.count("def cmd_agency(") == 1
    assert src.count("def cmd_init(") == 1
    assert src.count('add_parser("agency"') == 1


def test_tmp_shadow_is_gitignored():
    # Atomic-save shadow genome: a planted <sidecar>.tmp leftover
    # must be ignored so the backup's git add -A cannot stage it.
    repo = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        ["git", "check-ignore", "-v", "deferrals.json.tmp"],
        cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "*.tmp" in result.stdout
