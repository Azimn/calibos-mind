"""Critic round 1 attacks on `mind pathdependence` (Domain 28).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
pathdependence-spec-2026-12-26.md. Every objection is a test;
prose-only critique is rejected by the loop. Synthetic stores
only, under pytest (conftest redirect); no monkeypatch.undo().
"""
from __future__ import annotations

import argparse
import copy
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
from calibos_mind.habits import HabitFormationTracker
from calibos_mind.pathdependence import (
    SEQUENCE_A,
    SEQUENCE_B,
    format_pathdependence_report,
    pathdependence_report,
    run_order_swap_probe,
)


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


def _trace(tick):
    return {"tick": tick, "habit_key": "formed:attachment:approach",
            "trigger_channel": "need", "chosen_action": "approach",
            "foregone_action": "seek_contact",
            "dominant_need": "attachment",
            "dominant_pressure": "trust", "margin": 0.11}


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


def _snapshot(root, skip_db=False):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and not (skip_db and p.name == "mind.db")}


# -- probe: matched totals, derivation, control, cleanup -------------------

def test_probe_matched_including_stamps_deltas_dominant(tmp_path):
    # Observations identical as a multiset: trigger, action,
    # dominant need AND need-delta per observation.
    assert Counter(SEQUENCE_A) == Counter(SEQUENCE_B)
    assert Counter(obs[3] for obs in SEQUENCE_A) == \
        Counter(obs[3] for obs in SEQUENCE_B)
    assert Counter(obs[2] for obs in SEQUENCE_A) == \
        Counter(obs[2] for obs in SEQUENCE_B)
    # Tick stamps fed are the same set of slots in both runs.
    stamps = {}
    real = HabitFormationTracker

    class _Recording(real):
        def observe_tick(self, **kw):
            stamps.setdefault(self.path.name, []).append(
                (kw["tick"], kw["trigger"], kw["action"],
                 kw["dominant_need"],
                 tuple(sorted(kw["need_deltas"].items()))))
            return super().observe_tick(**kw)

    orig = pathdependence.HabitFormationTracker
    pathdependence.HabitFormationTracker = _Recording
    try:
        probe = run_order_swap_probe()
    finally:
        pathdependence.HabitFormationTracker = orig
    a, b = stamps["a.json"], stamps["b.json"]
    assert [s[0] for s in a] == [s[0] for s in b] == [0, 1, 2, 3, 4]
    # Same multiset of (trigger, action, dominant, deltas); only
    # the assignment to stamp slots differs (the manipulation).
    assert Counter(s[1:] for s in a) == Counter(s[1:] for s in b)
    assert [s[1:] for s in a] != [s[1:] for s in b]
    assert probe["divergence"] == -0.10


def test_probe_full_final_state_hand_derived(tmp_path):
    """Independent re-feed: full tracker state, not just strength.
    Hand derivation: crystallize 0.45 on 3rd co-fire (cofires=3,
    peak 0.45); A then decays 2x0.05 -> 0.35, created tick 2,
    last co-fire tick 2; B created/last tick 4, no decay; neither
    archives (0.35 > removal floor 0.30); approach never forms
    (2 < 3 co-fires); window holds all 5 rows in fed order."""
    finals = {}
    for name, seq in (("a", SEQUENCE_A), ("b", SEQUENCE_B),
                      ("control", SEQUENCE_A)):
        tracker = HabitFormationTracker(tmp_path / f"{name}.json")
        for tick, (trigger, action, dominant, delta) in enumerate(seq):
            tracker.observe_tick(
                tick=tick, trigger=trigger, action=action,
                dominant_need=dominant,
                need_deltas={dominant: delta})
        finals[name] = copy.deepcopy(tracker.data)
    key = "formed:loneliness:seek_contact"
    assert finals["a"]["formed"] == {key: {
        "trigger": "loneliness", "action": "seek_contact",
        "strength": 0.35, "peak": 0.45, "created_tick": 2,
        "cofires": 3, "last_tick": 2}}
    assert finals["b"]["formed"] == {key: {
        "trigger": "loneliness", "action": "seek_contact",
        "strength": 0.45, "peak": 0.45, "created_tick": 4,
        "cofires": 3, "last_tick": 4}}
    assert finals["a"]["archived"] == finals["b"]["archived"] == []
    assert finals["control"] == finals["a"]


def test_probe_cleanup_on_error(monkeypatch):
    created = []

    class _Recording(TemporaryDirectory):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            created.append(self.name)

    class _Exploding:
        def __init__(self, path):
            Path(path).write_text("partial", encoding="utf-8")
            (Path(path).parent / (Path(path).name + ".tmp")).write_text(
                "shadow", encoding="utf-8")

        def observe_tick(self, **kw):
            raise RuntimeError("boom")

    monkeypatch.setattr(pathdependence, "TemporaryDirectory",
                        _Recording)
    monkeypatch.setattr(pathdependence, "HabitFormationTracker",
                        _Exploding)
    with pytest.raises(RuntimeError):
        run_order_swap_probe()
    assert len(created) == 1
    assert not Path(created[0]).exists(), \
        "probe state (incl. .tmp shadow) left behind on error"


def test_probe_writes_nothing_in_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = _snapshot(tmp_path)
    run_order_swap_probe()
    assert _snapshot(tmp_path) == before


# -- malformed inputs --------------------------------------------------------

def test_cli_blob_payload_is_valueerror_zero_stdout():
    # payload is NOT NULL, but a BLOB payload is storable: invalid
    # UTF-8 bytes must surface as ValueError, zero stdout.
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=X'FFFE7B' WHERE id=1")
        db.commit()
    root = Path(cli.DB).parent
    before = _snapshot(root)
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_pathdependence(argparse.Namespace())
    assert buf.getvalue() == ""
    assert _snapshot(root) == before


def test_nonstring_relationship_keys_valueerror(tmp_path):
    state = _state(relationships={
        1: {"familiarity": 0.1, "last_contact_tick": 1},
        "zxqperson": {"familiarity": 0.2, "last_contact_tick": 1}})
    with pytest.raises(ValueError):
        pathdependence_report(state, _Weights(),
                              counterfactual_path=tmp_path / "no.json")


def test_malformed_more_cases(tmp_path):
    cf = tmp_path / "counterfactuals.json"
    cf.write_text('{"records": []}', encoding="utf-8")
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("habit-last-used-future",
         lambda s: s["engine"]["habits"]
         ["formed:loneliness:seek_contact"]
         .update(last_used_tick=201))
    case("habit-strength-bool",
         lambda s: s["engine"]["habits"]
         ["formed:loneliness:seek_contact"].update(strength=True))
    case("record-future",
         lambda s: s["workspace"]["records"][1].update(tick=201))
    case("claim-updated-future",
         lambda s: s["engine"]["narrative"]["pattern:music"]
         .update(updated_tick=201))
    case("claim-updated-bool",
         lambda s: s["engine"]["narrative"]["pattern:music"]
         .update(updated_tick=True))
    case("pref-learned-not-bool",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(learned=1))
    case("familiarity-extra-nonfinite",
         lambda s: s["engine"]["relationships"]["zxqperson1"]
         .update(junk=float("inf")))
    case("missing-preferences",
         lambda s: s["engine"].pop("preferences"))
    case("missing-narrative",
         lambda s: s["engine"].pop("narrative"))
    case("missing-workspace", lambda s: s.pop("workspace"))
    case("missing-continuity", lambda s: s.pop("continuity"))
    case("tick-missing", lambda s: s["engine"].pop("tick"))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            pathdependence_report(state, _Weights(),
                                  counterfactual_path=cf)


def test_malformed_counterfactual_nested(tmp_path):
    bad = (
        # duplicate key nested inside a trace extra field
        '{"records": [{"tick": 1, "habit_key": "h",'
        ' "trigger_channel": "need", "chosen_action": "approach",'
        ' "foregone_action": "seek_contact",'
        ' "dominant_need": "attachment",'
        ' "dominant_pressure": "trust", "margin": 0.1,'
        ' "extra": {"x": 1, "x": 2}}]}',
        # non-finite nested in a trace extra field
        json.dumps({"records": [{**_trace(1),
                                 "extra": {"deep": [float("inf")]}}]}),
        # absurd int in a trace extra field
        json.dumps({"records": [{**_trace(1), "extra": 10 ** 40}]}),
        # negative trace tick
        json.dumps({"records": [_trace(-1)]}),
        # margin bool
        json.dumps({"records": [{**_trace(1), "margin": True}]}),
    )
    for raw in bad:
        path = tmp_path / "counterfactuals.json"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            pathdependence_report(_state(), _Weights(),
                                  counterfactual_path=path)


def test_cli_malformed_sections_and_salience_zero_stdout():
    def corrupt(mutate):
        with closing(sqlite3.connect(cli.DB)) as db:
            payload = json.loads(db.execute(
                "SELECT payload FROM subject WHERE id=1"
                ).fetchone()[0])
            mutate(payload)
            db.execute("UPDATE subject SET payload=? WHERE id=1",
                       (json.dumps(payload),))
            db.commit()

    def assert_refused():
        root = Path(cli.DB).parent
        before = _snapshot(root)
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_pathdependence(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        assert _snapshot(root) == before, "malformed run wrote a file!"

    for section in ("habits", "preferences", "narrative",
                    "relationships"):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        corrupt(lambda p, s=section: p["engine"].pop(s))
        assert_refused()
    # Salience: duplicate keys, non-finite extra, future created.
    for raw in ('{"records": {}, "records": {}}',
                '{"records": {}, "junk": 1e999}',
                json.dumps({"records": {"r1": {
                    "created": 5, "recalls": [], "importance": 0.0,
                    "unengaged": 0}}})):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        Path(cli.SALIENCE).write_text(raw, encoding="utf-8")
        assert_refused()


# -- absent vs present-empty, nothing minted ---------------------------------

def test_cli_absent_input_sidecars_nothing_minted():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.SALIENCE).unlink(missing_ok=True)
    Path(cli.COUNTERFACTUAL).unlink(missing_ok=True)
    root = Path(cli.DB).parent
    before = _snapshot(root, skip_db=True)
    rc, out = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc == 0, out
    assert "no counterfactual sidecar (absent, not present-empty)" in out
    assert _snapshot(root, skip_db=True) == before, \
        "absent-sidecar report minted/modified a file!"
    assert not Path(cli.SALIENCE).exists()
    assert not Path(cli.COUNTERFACTUAL).exists()


def test_cli_present_empty_salience_defined():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.SALIENCE).write_text('{"records": {}}', encoding="utf-8")
    rc, out = _run(cli.cmd_pathdependence, argparse.Namespace())
    assert rc == 0, out
    assert "pathdependence (tick 0," in out


# -- gap wording tracks measured values ---------------------------------------

def test_single_relationship_gap_wording_not_template_claim(tmp_path):
    """One relationship: distinct count 1 is trivially true and
    measures no template agreement. The gap line must not claim
    identical template values / histories agreeing."""
    state = _state(relationships={
        "zxqperson": {"familiarity": 0.055, "last_contact_tick": 10}})
    rep = pathdependence_report(state, _Weights(),
                                counterfactual_path=tmp_path / "no.json")
    assert rep["relationships"]["distinct_familiarity_count"] == 1
    out = format_pathdependence_report(rep)
    assert "gaps (unmeasured, not passed):" in out
    assert "identical template" not in out, out
    assert "all 1 relationships" not in out, out


def test_familiarity_distinct_exactness(tmp_path):
    state = _state(relationships={
        "a": {"familiarity": -0.0, "last_contact_tick": 1},
        "b": {"familiarity": 0.0, "last_contact_tick": 1},
        "c": {"familiarity": 0.055, "last_contact_tick": 1},
        "d": {"familiarity": 0.055000000000001,
              "last_contact_tick": 1}})
    rep = pathdependence_report(state, _Weights(),
                                counterfactual_path=tmp_path / "no.json")
    assert rep["relationships"]["count"] == 4
    assert rep["relationships"]["distinct_familiarity_count"] == 3


# -- leakage, determinism, state purity ----------------------------------------

def test_no_leak_and_state_unmutated(tmp_path):
    state = _state()
    frozen = copy.deepcopy(state)
    rep = pathdependence_report(state, _Weights(),
                                counterfactual_path=tmp_path / "no.json")
    out = format_pathdependence_report(rep)
    assert state == frozen, "report mutated the input state"
    for leak in ("ZXQCLAIM", "zxqalpha", "zxqperson"):
        assert leak not in out
        assert leak not in repr(rep)
    rep2 = pathdependence_report(_state(), _Weights(),
                                 counterfactual_path=tmp_path / "no.json")
    assert format_pathdependence_report(rep2) == out


def test_sidecar_is_directory_valueerror(tmp_path):
    cf_dir = tmp_path / "counterfactuals.json"
    cf_dir.mkdir()
    with pytest.raises(ValueError):
        pathdependence_report(_state(), _Weights(),
                              counterfactual_path=cf_dir)


def test_bypass_trace_text_never_rendered(tmp_path):
    cf = tmp_path / "counterfactuals.json"
    trace = {**_trace(150), "habit_key": "formed:ZXQLEAK:approach",
             "dominant_pressure": "ZXQLEAK"}
    cf.write_text(json.dumps({"records": [trace]}), encoding="utf-8")
    rep = pathdependence_report(_state(), _Weights(),
                                counterfactual_path=cf)
    out = format_pathdependence_report(rep)
    assert "ZXQLEAK" not in out and "ZXQLEAK" not in repr(rep)
    assert "bypass traces: 1 total, 1 in last 100 ticks" in out


def test_subcommand_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["pathdependence", "--help"])
    assert exc.value.code == 0
    assert "pathdependence" in capsys.readouterr().out
