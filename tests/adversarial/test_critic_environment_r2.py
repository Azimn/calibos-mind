"""Critic attack tests for mind environment (Domain 20, round 2).

Round-1 fixes re-verified in test_critic_environment_r1.py; this file
attacks adjacent classes: other loader-defaulted CLI shapes, other
writer-possible empty shapes, undefined/zero-delta verdict
combinations, escaping injectivity, malformed -> ValueError + CLI
zero stdout. Pytest only, conftest tmp redirect, no
monkeypatch.undo, live store untouched.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.environment import (
    environment_report, format_environment_report)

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
    return {"workspace": {"records": [
                {"id": "r0", "tick": 150, "source": "perception",
                 "generated_by": "cognition",
                 "first_person": "x"}]},
            "engine": engine}


def _out(state, sens=SENS):
    return format_environment_report(environment_report(state, sens))


def _init():
    cli.cmd_init(argparse.Namespace(force=True))


def _corrupt(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _cli_rejects(capsys):
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


# --- defect candidates -------------------------------------------------------

def test_writer_possible_empty_learned_preference_target_not_rejected():
    # Baseline: the engine writer itself mints learned: / target ""
    # from an empty event tag (_learn_preference: key=f"learned:{tag}",
    # Preference(key, tag, ..., True, tick)) — same empty-tag writer
    # class as the round-1 empty association endpoint.
    from digital_subject.cartridge import load_cartridge
    from digital_subject.engine import SubjectEngine
    from digital_subject.models import Event, OwnedEvent
    engine = SubjectEngine.from_cartridge(
        load_cartridge(cli.CARTRIDGE_PATH), subject_id="critic-env-r2")
    event = Event("probe", "world", "probe", valence=0.5, tags=("",))
    engine._learn_preference(OwnedEvent(event, "probe", 0.5, 0.1))
    minted = engine.state.to_dict()["preferences"]["learned:"]
    assert minted["target"] == "" and minted["learned"] is True
    # So the report must count it as learned, not reject the store.
    prefs = dict(_state()["engine"]["preferences"])
    prefs["learned:"] = dict(minted, updated_tick=100)
    rep = environment_report(_state(preferences=prefs), SENS)
    assert rep["preferences"] == {"learned": 2, "authored": 1}


def test_cli_nonobject_payload_is_value_error_zero_stdout(capsys):
    # payload is NOT NULL in the schema; empty / invalid-UTF8 blob /
    # JSON scalar payloads are the reachable non-object shapes.
    for value in ("", b"\xff\xfe", '"just-a-string"', "[1, 2]", "123"):
        _init()
        with closing(sqlite3.connect(cli.DB)) as db:
            db.execute("UPDATE subject SET payload=? WHERE id=1",
                       (value,))
            db.commit()
        _cli_rejects(capsys)


# --- guards: loader-defaulted / malformed CLI shapes -------------------------

def test_cli_loader_defaulted_sections_rejected(capsys):
    # Each mutation is a section/field the engine loader would
    # silently default or rebuild; all must be ValueError, zero stdout.
    mutations = [
        lambda p: p["engine"].pop("tick"),
        lambda p: p["engine"].pop("location"),
        lambda p: p["engine"].pop("present_others"),
        lambda p: p["engine"].pop("sensorium"),
        lambda p: p["engine"].pop("preferences"),
        lambda p: p["engine"].pop("associations"),
        lambda p: p.pop("workspace"),
        lambda p: p["workspace"].pop("records"),
        lambda p: p["engine"].update(present_others="Jay"),
        lambda p: p["engine"].update(location=123),
        lambda p: p["engine"].update(tick=True),
        lambda p: p["engine"]["associations"].append(
            {"left": "a", "right": "b", "last_used_tick": 0}),
        lambda p: p["engine"]["associations"].append(
            {"left": "a", "right": "b", "strength": True,
             "last_used_tick": 0}),
        lambda p: p["engine"]["associations"].append(
            {"left": "a", "right": "b", "strength": 0.5,
             "last_used_tick": 0, "extra": 1}),
        lambda p: next(iter(
            p["engine"]["preferences"].values())).update(extra=1),
        lambda p: p["workspace"]["records"].append("not-a-record"),
        lambda p: p["workspace"]["records"][0].pop("source"),
        lambda p: p["workspace"]["records"][0].update(extra=1),
        lambda p: p["engine"]["sensorium"].update(noise="loud"),
        lambda p: p["workspace"]["records"][0].pop("first_person"),
        lambda p: p["workspace"]["records"][0].pop("id"),
        lambda p: p["workspace"]["records"][0].pop("tick"),
        lambda p: p["engine"].pop("subject_id"),
    ]
    for mutate in mutations:
        _init()
        _corrupt(mutate)
        _cli_rejects(capsys)


def test_cli_duplicate_association_pair_rejected(capsys):
    _init()
    def dup(payload):
        payload["engine"]["associations"] = [
            {"left": "a", "right": "b", "strength": 0.5,
             "last_used_tick": 0},
            {"left": "b", "right": "a", "strength": 0.6,
             "last_used_tick": 0}]
    _corrupt(dup)
    _cli_rejects(capsys)


# --- guards: verdict wording combinations ------------------------------------

def test_verdict_combinations():
    # Undefined unwired + varied moving wired: moving claim stands,
    # undefined named in headline.
    s = dict(DEFAULTS, noise=0.8)
    del s["light"]
    out = _out(_state(s))
    assert "1 undefined (light)" in out
    assert "currently move needs" in out
    assert "all frozen" not in out
    # Undefined wired + varied moving wired: no moving verdict.
    s = dict(DEFAULTS, temperature=0.9)
    del s["noise"]
    out = _out(_state(s))
    assert "verdict: undefined" in out
    assert "currently move needs" not in out
    assert "comfort: delta undefined" in out
    # Zero-delta varied + decayed novelty.
    out = _out(_state(dict(DEFAULTS, temperature=0.5, novelty=1e-9)))
    assert "do not move needs" in out
    assert "currently move needs" not in out
    # Novelty above default with zero sensitivity: zero-delta, not decay.
    out = _out(_state(dict(DEFAULTS, novelty=0.9)),
               dict(SENS, novelty=0.0))
    assert "currently move needs" not in out
    assert "zero per-tick need delta" in out
    # Varied unwired only: frozen-constant verdict + unwired line.
    out = _out(_state(dict(DEFAULTS, light=0.9,
                           social_presence=1.0)))
    assert "frozen-default constant" in out
    assert "move no needs" in out
    assert "currently move needs" not in out
    # Comfort contributors cancel exactly: comfort not nonzero,
    # focus is; varied channels still named as moving.
    state = _state(dict(DEFAULTS, noise=0.7, clutter=0.7))
    rep = environment_report(
        state, dict(SENS, noise=-0.5, clutter=0.5))
    trace = rep["operational_trace"]
    assert trace["need_deltas"]["comfort"]["delta_per_tick"] == 0.0
    assert "comfort" not in trace["nonzero_needs"]
    assert "focus" in trace["nonzero_needs"]
    # Extra channel does not inflate the of-6 varied count.
    out = _out(_state(dict(DEFAULTS, humidity=0.9)))
    assert "0 of 6 channels varied" in out
    assert "beyond the six known channels: 1" in out


def test_escaping_injectivity_adjacent():
    def out_for(names):
        return _out(_state(present_others=names))
    assert out_for(['"']) != out_for([r"\u0022"])
    assert out_for(["\x1b[2J"]) != out_for([r"\x1b[2J"])
    assert out_for(["\ud800"]) != out_for([r"\ud800"])
    assert out_for(["a\u2028forged: yes"]) != out_for(["a forged: yes"])
    for names in (["a\u2028forged: yes"], ["a\x85forged: yes"],
                  ["\x1b[2Jforged"]):
        out = out_for(names)
        assert not any(l.startswith("forged:")
                       for l in out.splitlines())
        out.encode("utf-8")  # no lone surrogate reaches the text
    # Location framing: forged suffix / newline stays one line.
    out = _out(_state(location='garden" (set)\nforged: yes'))
    assert not any(l.startswith("forged:") for l in out.splitlines())
    assert len([l for l in out.splitlines()
                if l.startswith("  location:")]) == 1
    # Other-source count framing cannot forge a second bucket.
    def out_sources(sources):
        state = _state()
        state["workspace"]["records"] = [
            {"id": f"r{i}", "tick": 150, "source": s,
             "generated_by": "cognition", "first_person": "x"}
            for i, s in enumerate(sources)]
        return _out(state)
    assert out_sources(['a" 1, "b']) != out_sources(["a", "b"])


def test_determinism_map_order():
    a = _state(dict(DEFAULTS, zeta=0.1, alpha=0.2))
    b = _state(dict(DEFAULTS, alpha=0.2, zeta=0.1))
    assert _out(a) == _out(b)
    assert _out(a) == _out(a)
