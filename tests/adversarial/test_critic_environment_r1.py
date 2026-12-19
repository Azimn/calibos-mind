"""Critic attack tests for mind environment (Domain 20, round 1).

Spec: goals hidden_files/environment-spec-2026-12-18.md. Written cold
from spec + diff. Pytest only, conftest tmp redirect, no
monkeypatch.undo, live store untouched.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.environment import (
    environment_report, format_environment_report)
from calibos_mind.sensorium import sensorium_report

SENS = {"noise": 0.65, "clutter": 0.35, "temperature": 0.55,
        "novelty": 0.70, "light": 0.45}
DEFAULTS = {"light": 0.5, "noise": 0.2, "temperature": 0.55,
            "novelty": 0.15, "social_presence": 0.0, "clutter": 0.15}


def _state(sensorium=None, **engine_over):
    engine = {
        "tick": 200, "location": "unknown", "present_others": [],
        "sensorium": dict(DEFAULTS if sensorium is None else sensorium),
        "preferences": {
            "learned:tea": {"key": "learned:tea", "target": "tea",
                            "valence": 0.3, "confidence": 0.5,
                            "learned": True, "updated_tick": 100},
            "quiet": {"key": "quiet", "target": "quiet",
                      "valence": 0.1, "confidence": 0.5,
                      "learned": False, "updated_tick": 0},
        },
        "associations": [
            {"left": "tea", "right": "garden", "strength": 0.8,
             "last_used_tick": 190}],
    }
    engine.update(engine_over)
    sources = ["thought", "perception", "perception", "imagination",
               "other", 'weird"\nsource']
    return {"workspace": {"records": [
                {"id": f"r{i}", "tick": 150, "source": s,
                 "generated_by": "cognition",
                 "first_person": "pig statue gnome room SECRET-TEXT"}
                for i, s in enumerate(sources)]},
            "engine": engine}


def _out(state, sens=SENS):
    return format_environment_report(environment_report(state, sens))


def _init(tick=200):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        subject.engine.state.tick = tick
    return subject


def _corrupt(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _payload_hash():
    with closing(sqlite3.connect(f"file:{cli.DB}?mode=ro",
                                 uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(
        payload.encode() if isinstance(payload, str)
        else repr(payload).encode()).hexdigest()


# --- defect candidates -------------------------------------------------------

def test_undefined_unwired_channel_headline_not_all_frozen():
    sensorium = dict(DEFAULTS)
    del sensorium["light"]
    rep = environment_report(_state(sensorium), SENS)
    assert rep["sensorium"]["channels"]["light"]["verdict"] == "undefined"
    out = format_environment_report(rep)
    # Undefined is not frozen; headline must not claim all frozen.
    assert "all frozen at default" not in out
    assert "undefined" in out.splitlines()[4] or "undefined" in out


def test_undefined_wired_channel_headline_not_all_frozen():
    sensorium = dict(DEFAULTS)
    del sensorium["noise"]
    out = _out(_state(sensorium))
    assert "all frozen at default" not in out
    assert "comfort: delta undefined" in out


def test_varied_temperature_at_neutral_delta_not_moving_needs():
    # temperature 0.55 -> 0.5 is varied, but warmth delta is exactly 0.
    state = _state(dict(DEFAULTS, temperature=0.5))
    rep = environment_report(state, SENS)
    trace = rep["operational_trace"]
    assert trace["need_deltas"]["warmth"]["delta_per_tick"] == 0.0
    assert "warmth" not in trace["nonzero_needs"]
    out = format_environment_report(rep)
    assert "currently move needs" not in out


def test_varied_noise_zero_sensitivity_not_moving_needs():
    # Sensitivity 0 is cartridge-possible (_float_map allows [-1, 1]).
    state = _state(dict(DEFAULTS, noise=0.8))
    rep = environment_report(state, dict(SENS, noise=0.0))
    trace = rep["operational_trace"]
    assert trace["need_deltas"]["focus"]["delta_per_tick"] == 0.0
    out = format_environment_report(rep)
    assert "currently move needs" not in out


def test_writer_possible_empty_extra_sensorium_key_not_rejected():
    # Baseline: the engine writer itself stores an empty-string key
    # (_apply_environment_metadata: sensorium[str(key)] = clamp(...)).
    from digital_subject.cartridge import load_cartridge
    from digital_subject.engine import SubjectEngine
    engine = SubjectEngine.from_cartridge(
        load_cartridge(cli.CARTRIDGE_PATH), subject_id="critic-env")
    engine._apply_environment_metadata({"sensorium": {"": 0.3}})
    assert engine.state.sensorium[""] == 0.3
    assert engine.state.to_dict()["sensorium"][""] == 0.3
    # So the report must count/name it, not reject the store.
    state = _state(dict(DEFAULTS, **{"": 0.3}))
    rep = environment_report(state, SENS)
    assert rep["sensorium"]["extra_channels"] == [""]
    assert 'sensorium keys beyond the six known channels: 1 ("")' \
        in format_environment_report(rep)


def test_writer_possible_empty_association_endpoint_not_rejected():
    # Baseline: _update_associations mints pairs from event tags as-is;
    # an empty tag yields Association("", "tea", 0.25, tick).
    from digital_subject.cartridge import load_cartridge
    from digital_subject.engine import SubjectEngine
    engine = SubjectEngine.from_cartridge(
        load_cartridge(cli.CARTRIDGE_PATH), subject_id="critic-env2")
    engine._update_associations(("", "tea"))
    assert [(a.left, a.right) for a in engine.state.associations] == \
        [("", "tea")]
    state = _state(associations=[
        {"left": "", "right": "tea", "strength": 0.25,
         "last_used_tick": 10}])
    rep = environment_report(state, SENS)
    assert rep["associations"] == {"count": 1, "max_strength": 0.25}


def test_cli_preference_missing_learned_not_quiet_authored(capsys):
    _init()
    def drop(payload):
        pref = next(iter(payload["engine"]["preferences"].values()))
        pref.pop("learned", None)
    _corrupt(drop)
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_cli_preference_missing_updated_tick_not_quiet_zero(capsys):
    _init()
    def drop(payload):
        pref = next(iter(payload["engine"]["preferences"].values()))
        pref.pop("updated_tick", None)
    _corrupt(drop)
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_cli_nonstring_payload_is_value_error_zero_stdout(capsys):
    _init()
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=123 WHERE id=1")
        db.commit()
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


# --- guards: exact numbers, wording, separation ------------------------------

def test_exact_numbers_and_sensorium_equality():
    state = _state(dict(DEFAULTS, noise=0.8, clutter=0.4,
                        temperature=0.9, novelty=0.5,
                        social_presence=1.0),
                   location="garden", present_others=["Jay"])
    rep = environment_report(state, SENS)
    srep = sensorium_report(state, SENS)
    assert rep["sensorium"]["channels"] == srep["channels"]
    assert rep["location"] == srep["location"]
    d = rep["operational_trace"]["need_deltas"]
    assert d["comfort"]["delta_per_tick"] == pytest.approx(
        -(0.8 * 0.65 + 0.4 * 0.35) * 0.002)
    assert d["focus"]["delta_per_tick"] == pytest.approx(-0.00104)
    assert d["warmth"]["delta_per_tick"] == pytest.approx(0.00088)
    assert d["curiosity"]["delta_per_tick"] == pytest.approx(0.0007)
    rec = rep["records"]
    assert rec["total"] == 6
    assert sum(rec["by_source"].values()) == 6
    assert rec["by_source"]["perception"] == 2
    assert rec["by_source"]["other"] == 3
    assert rec["other_values"] == {
        "imagination": 1, "other": 1, 'weird"\nsource': 1}
    assert rep["preferences"] == {"learned": 1, "authored": 1}
    assert rep["associations"]["max_strength"] == pytest.approx(0.8)
    out = format_environment_report(rep)
    assert "SECRET-TEXT" not in out and "pig" not in out
    assert "descriptive place/object content in record text is NOT " \
        "counted" in out
    assert "code-audit statement, not a measured count" in out
    assert "no wrapper path sends sensorium/location metadata " \
        "(code-audit statement)" in out


def test_frozen_and_novelty_decay_wording_never_adaptation():
    frozen = _out(_state())
    assert "frozen-default constant" in frozen
    assert "not adaptation or coupling" in frozen
    assert "location: unknown — never set (not a measured setting)" \
        in frozen
    decay = _out(_state(dict(DEFAULTS, novelty=1e-12)))
    assert "decay direction" in decay
    assert "not adaptation or coupling" in decay
    assert "currently move needs" not in decay


def test_escaping_injective_present_and_other_source():
    def out_for(names):
        return _out(_state(present_others=names))
    assert out_for(['a", "b']) != out_for(["a", "b"])
    assert out_for([r"a\nb"]) != out_for(["a\nb"])
    for names in (["a\nforged: yes"], ['x" 99, "thought']):
        out = out_for(names)
        assert not any(l.startswith("forged:")
                       for l in out.splitlines())
        assert len([l for l in out.splitlines()
                    if "present_others:" in l]) == 1
    out = _out(_state())
    assert '"weird\\u0022\\nsource" 1' in out


def test_writer_possible_boundary_states_not_rejected():
    state = _state(
        {"light": 1, "noise": 0, "temperature": 1, "novelty": 0,
         "social_presence": 1, "clutter": 0, "humidity": 1},
        location="", present_others=[""],
        associations=[{"left": "a", "right": "b", "strength": 0,
                       "last_used_tick": 0},
                      {"left": "c", "right": "d", "strength": 1,
                       "last_used_tick": 200}])
    rep = environment_report(state, dict(SENS, noise=-0.5))
    assert rep["present_others"] == {"count": 1, "names": [""]}
    assert rep["associations"] == {"count": 2, "max_strength": 1.0}
    assert rep["sensorium"]["extra_channels"] == ["humidity"]
    # Negative sensitivity is cartridge-possible; sign must follow.
    state2 = _state(dict(DEFAULTS, noise=0.8))
    rep2 = environment_report(state2, dict(SENS, noise=-0.5))
    assert rep2["operational_trace"]["need_deltas"]["focus"][
        "delta_per_tick"] == pytest.approx(0.8 * 0.5 * 0.002)


def test_malformed_matrix_value_error():
    bad = []
    def add(mutate):
        state = _state()
        mutate(state)
        bad.append(state)
    add(lambda s: s.pop("workspace"))
    add(lambda s: s["workspace"].update(records=None))
    add(lambda s: s["engine"].pop("sensorium"))
    add(lambda s: s["engine"]["sensorium"].update(noise=True))
    add(lambda s: s["engine"]["sensorium"].update(noise=float("inf")))
    add(lambda s: s["engine"]["sensorium"].update(noise=1.1))
    add(lambda s: s["engine"].update(location=None))
    add(lambda s: s["engine"].update(present_others=[None]))
    add(lambda s: s["engine"].pop("preferences"))
    add(lambda s: s["engine"]["preferences"]["learned:tea"]
        .update(valence=True))
    add(lambda s: s["engine"].pop("associations"))
    add(lambda s: s["engine"]["associations"][0].update(strength="x"))
    add(lambda s: s["engine"].update(tick=10 ** 40))
    for state in bad:
        with pytest.raises(ValueError, match="malformed"):
            environment_report(state, SENS)


def test_cli_malformed_duplicate_and_nonfinite_zero_stdout(capsys):
    _init()
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        nested = payload.replace('"noise": 0.2',
                                 '"noise": 0.2, "noise": 0.3', 1)
        assert nested != payload
        db.execute("UPDATE subject SET payload=? WHERE id=1", (nested,))
        db.commit()
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_cli_malformed_nonfinite_zero_stdout(capsys):
    _init()
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        assert '"noise": 0.2' in payload
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (payload.replace('"noise": 0.2', '"noise": 1e999', 1),))
        db.commit()
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_readonly_determinism_fresh_and_help(capsys):
    _init(tick=0)
    root = Path(cli.DB).parent
    before = _payload_hash()
    tree_before = {str(p.relative_to(root))
                   for p in root.rglob("*") if p.is_file()}
    sidecars_before = {p.name: p.read_bytes()
                       for p in root.iterdir()
                       if p.is_file() and p.name != "mind.db"}
    outs = []
    for _ in range(2):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert cli.cmd_environment(argparse.Namespace()) == 0
        outs.append(buf.getvalue())
    assert outs[0] == outs[1]
    assert "location: unknown — never set" in outs[0]
    assert "associations:" in outs[0]
    assert _payload_hash() == before
    tree_after = {str(p.relative_to(root))
                  for p in root.rglob("*") if p.is_file()}
    assert tree_after == tree_before
    assert not any(n.endswith(".tmp") for n in tree_after)
    assert {p.name: p.read_bytes() for p in root.iterdir()
            if p.is_file() and p.name != "mind.db"} == sidecars_before
    # Atomic-shadow genome: blanket *.tmp ignore present.
    repo = Path(__file__).resolve().parents[2]
    assert "*.tmp" in (repo / ".gitignore").read_text().splitlines()
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "environment" in capsys.readouterr().out
    import inspect as _inspect
    assert _inspect.getsource(cli).count("def cmd_environment(") == 1


def test_dream_isolation_report_sections():
    subject = _init()
    def rep():
        s = cli._subject()
        return environment_report(
            s.inspect(), s.engine.cartridge.sensory_sensitivity)
    before = rep()
    subject.dream_tick()
    after = rep()
    assert after["tick"] == before["tick"]
    for section in ("location", "present_others", "sensorium",
                    "operational_trace", "preferences", "associations"):
        assert after[section] == before[section], section
