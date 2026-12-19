"""Tests for the environment report instrument (Domain 20).

Spec: goals hidden_files/environment-spec-2026-12-18.md
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

Fitness under test: seeded exact numbers (location set/never
set, present_others count/names incl. escaping, varied/frozen/
unwired counts, per-need summed deltas incl. the comfort
noise+clutter sum and a varied-channel case, records-by-source
sum-to-total incl. other-as-stored, learned/authored preference
counts, association count/max and undefined-when-none),
sensorium numbers equal to sensorium_report on the same seeded
store, frozen-constant vs novelty-decay-only vs varied-wired
verdicts, fresh/absent/present-empty defined with nothing
minted, malformed -> ValueError before any line with no partial
CLI output, read-only byte-identical, dream isolation,
determinism, --help lists environment.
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

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.environment import (
    environment_report,
    format_environment_report,
)
from calibos_mind.sensorium import sensorium_report

# The live cartridge's sensory sensitivities (calibos.toml).
SENSITIVITIES = {"noise": 0.65, "clutter": 0.35, "temperature": 0.55,
                 "novelty": 0.70, "light": 0.45}

DEFAULTS = {"light": 0.5, "noise": 0.2, "temperature": 0.55,
            "novelty": 0.15, "social_presence": 0.0, "clutter": 0.15}


def _record(rid, source, tick=150):
    return {"id": rid, "tick": tick, "source": source,
            "generated_by": "cognition"}


def _preference(key, target, learned, valence=0.3, confidence=0.5,
                updated=100):
    return {"key": key, "target": target, "valence": valence,
            "confidence": confidence, "learned": learned,
            "updated_tick": updated}


def _state():
    """Seeded inspect() snapshot at tick 200 with known everything.

    Sensorium: noise/clutter/temperature/novelty/social_presence
    varied, light frozen. Deltas: noise comfort/focus
    -(0.8*0.65)*0.002 = -0.00104; clutter comfort
    -(0.4*0.35)*0.002 = -0.00028; comfort summed -0.00132;
    warmth (0.9-0.5)*0.55*0.004 = 0.00088; curiosity
    0.5*0.70*0.002 = 0.0007.
    """
    sources = (["thought"] * 2 + ["memory"] + ["perception"] * 3
               + ["temporal", "interoception"] + ["social"] * 2
               + ["imagination", "action_consequence", "banana"])
    return {
        "workspace": {"records": [
            _record(f"r{i}", source)
            for i, source in enumerate(sources)]},
        "engine": {
            "tick": 200,
            "location": "garden",
            "present_others": ["Jay", "Rowan"],
            "sensorium": {"light": 0.5, "noise": 0.8,
                          "temperature": 0.9, "novelty": 0.5,
                          "social_presence": 1.0, "clutter": 0.4},
            "preferences": {
                "learned:tea": _preference("learned:tea", "tea", True),
                "learned:garden": _preference(
                    "learned:garden", "garden", True),
                "quiet": _preference("quiet", "quiet", False),
            },
            "associations": [
                {"left": "tea", "right": "garden", "strength": 0.8,
                 "last_used_tick": 190},
                {"left": "rain", "right": "window", "strength": 0.25,
                 "last_used_tick": 100},
                {"left": "pig", "right": "statue", "strength": 0.5,
                 "last_used_tick": 150},
            ],
        },
    }


def _rep(state=None, sensitivities=SENSITIVITIES):
    return environment_report(
        _state() if state is None else state, sensitivities)


def _init_store(tick=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _environment_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_environment(argparse.Namespace())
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


# -- fitness 1: seeded, every number exact -----------------------------------

def test_seeded_store_every_number_exact():
    rep = _rep()
    assert rep["tick"] == 200
    assert rep["location"] == {"value": "garden", "verdict": "set"}
    assert rep["present_others"] == {"count": 2,
                                     "names": ["Jay", "Rowan"]}
    assert rep["sensorium"]["n_varied"] == 5
    assert rep["sensorium"]["any_varied"] is True
    assert rep["sensorium"]["extra_channels"] == []
    channels = rep["sensorium"]["channels"]
    assert channels["light"]["verdict"] == "frozen"
    assert channels["social_presence"]["verdict"] == "varied"
    assert channels["social_presence"]["wiring"] is None
    assert channels["noise"]["value"] == pytest.approx(0.8)
    assert channels["noise"]["delta_from_default"] == \
        pytest.approx(0.6)

    trace = rep["operational_trace"]
    deltas = trace["need_deltas"]
    # Comfort sums noise + clutter exactly.
    assert deltas["comfort"]["delta_per_tick"] == \
        pytest.approx(-0.00132)
    assert [c["channel"] for c in deltas["comfort"]["contributors"]] \
        == ["noise", "clutter"]
    assert deltas["focus"]["delta_per_tick"] == pytest.approx(-0.00104)
    assert deltas["warmth"]["delta_per_tick"] == pytest.approx(0.00088)
    assert deltas["curiosity"]["delta_per_tick"] == \
        pytest.approx(0.0007)
    assert trace["nonzero_needs"] == ["comfort", "focus", "warmth",
                                      "curiosity"]
    assert trace["varied_wired"] == ["noise", "temperature",
                                     "novelty", "clutter"]
    assert trace["varied_unwired"] == ["social_presence"]
    assert trace["undefined_channels"] == []
    assert trace["verdict"] == "varied-wired"

    records = rep["records"]
    assert records["total"] == 13
    assert records["by_source"] == {
        "thought": 2, "memory": 1, "perception": 3, "temporal": 1,
        "interoception": 1, "social": 2, "other": 3}
    assert sum(records["by_source"].values()) == records["total"]
    assert records["other_values"] == {
        "action_consequence": 1, "banana": 1, "imagination": 1}
    assert rep["preferences"] == {"learned": 2, "authored": 1}
    assert rep["associations"] == {"count": 3,
                                   "max_strength": pytest.approx(0.8)}

    out = format_environment_report(rep)
    assert "environment (tick 200) — read-only" in out
    assert 'location: "garden" (set)' in out
    assert 'present_others: 2 present: "Jay", "Rowan"' in out
    assert "sensorium: 5 of 6 channels varied" in out
    assert "comfort: -0.00132/tick (noise -0.00104, clutter -0.00028)" \
        in out
    assert "perception records: 3 (plain count)" in out
    assert "preferences: 2 learned, 1 authored" in out
    assert "associations: 3 total, max strength 0.8" in out
    assert "present-tense operational trace, not by itself learned " \
        "coupling" in out
    assert "descriptive place/object content in record text is NOT " \
        "counted here and is not coupling" in out
    assert "no place/affordance field in the record schema" in out
    assert "code-audit statement, not a measured count" in out
    assert "identical-across-settings is untested" in out
    assert "no attachment/territoriality/familiarity claim" in out


def test_sensorium_numbers_equal_sensorium_report():
    for mutate in (
            lambda s: None,
            lambda s: s["engine"].update(sensorium=dict(DEFAULTS),
                                         location="unknown"),
            lambda s: s["engine"]["sensorium"].update(novelty=1e-12),
            lambda s: s["engine"]["sensorium"].pop("noise")):
        state = _state()
        mutate(state)
        rep = _rep(state)
        srep = sensorium_report(state, SENSITIVITIES)
        assert rep["sensorium"]["channels"] == srep["channels"]
        assert rep["sensorium"]["n_varied"] == srep["n_varied"]
        assert rep["location"] == srep["location"]


def test_frozen_defaults_constant_offset_verdict():
    state = _state()
    state["engine"].update(sensorium=dict(DEFAULTS),
                           location="unknown", present_others=[])
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert trace["verdict"] == "frozen-constant"
    deltas = trace["need_deltas"]
    # -(0.2*0.65)*0.002 + -(0.15*0.35)*0.002 = -0.000365.
    assert deltas["comfort"]["delta_per_tick"] == \
        pytest.approx(-0.000365)
    assert deltas["focus"]["delta_per_tick"] == pytest.approx(-0.00026)
    assert deltas["warmth"]["delta_per_tick"] == pytest.approx(0.00011)
    assert deltas["curiosity"]["delta_per_tick"] == \
        pytest.approx(0.00021)
    out = format_environment_report(rep)
    assert "location: unknown — never set (not a measured setting)" \
        in out
    assert "present_others: 0 present" in out
    assert "sensorium: 0 of 6 channels varied" in out
    assert "frozen-default constant" in out
    assert "a constant offset is not adaptation or coupling" in out


def test_novelty_decay_only_verdict():
    state = _state()
    sensorium = dict(DEFAULTS, novelty=1e-12)
    state["engine"]["sensorium"] = sensorium
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert trace["verdict"] == "novelty-decay-only"
    assert trace["varied_wired"] == ["novelty"]
    assert trace["need_deltas"]["curiosity"]["delta_per_tick"] == \
        pytest.approx(1e-12 * 0.70 * 0.002)
    out = format_environment_report(rep)
    assert "differing from default only in the decay direction" in out
    assert "not adaptation or coupling" in out


def test_unwired_only_varied_moves_no_needs():
    state = _state()
    state["engine"]["sensorium"] = dict(
        DEFAULTS, light=0.9, social_presence=0.5)
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert rep["sensorium"]["n_varied"] == 2
    assert trace["verdict"] == "frozen-constant"
    assert trace["varied_unwired"] == ["light", "social_presence"]
    out = format_environment_report(rep)
    assert "varied unwired channel(s) light, social_presence move " \
        "no needs" in out


def test_zero_deltas_excluded_from_nonzero_needs():
    state = _state()
    state["engine"]["sensorium"] = dict(
        DEFAULTS, noise=0.0, clutter=0.0, temperature=0.5,
        novelty=0.0)
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert trace["nonzero_needs"] == []
    for need in ("comfort", "focus", "warmth", "curiosity"):
        assert trace["need_deltas"][need]["delta_per_tick"] == 0.0
    assert "needs receiving a non-zero sensorium delta: none" in \
        format_environment_report(rep)


def test_undefined_channel_undefined_delta_never_partial_sum():
    state = _state()
    del state["engine"]["sensorium"]["noise"]
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert trace["undefined_channels"] == ["noise"]
    assert trace["verdict"] == "undefined"
    assert trace["need_deltas"]["comfort"]["delta_per_tick"] is None
    assert trace["need_deltas"]["focus"]["delta_per_tick"] is None
    # Unaffected needs still exact.
    assert trace["need_deltas"]["warmth"]["delta_per_tick"] == \
        pytest.approx(0.00088)
    out = format_environment_report(rep)
    assert "noise: undefined" in out
    assert "comfort: delta undefined" in out


def test_extra_sensorium_keys_counted_and_named():
    state = _state()
    state["engine"]["sensorium"]["humidity"] = 0.3
    rep = _rep(state)
    assert rep["sensorium"]["extra_channels"] == ["humidity"]
    assert rep["sensorium"]["n_varied"] == 5
    assert 'sensorium keys beyond the six known channels: 1 ' \
        '("humidity")' in format_environment_report(rep)


def test_undefined_channel_headline_never_all_frozen():
    for missing in ("light", "noise"):
        state = _state()
        state["engine"]["sensorium"] = dict(DEFAULTS)
        del state["engine"]["sensorium"][missing]
        out = format_environment_report(_rep(state))
        assert "all frozen at default" not in out
        assert "undefined" in out.splitlines()[4]
        assert missing in out.splitlines()[4]


def test_varied_zero_delta_channel_not_moving_needs():
    # Temperature varied to the 0.5 neutral point: warmth delta
    # exactly 0, so no moving-needs claim.
    state = _state()
    state["engine"]["sensorium"] = dict(DEFAULTS, temperature=0.5)
    rep = _rep(state)
    trace = rep["operational_trace"]
    assert trace["verdict"] == "varied-wired-zero-delta"
    assert trace["moving_varied_wired"] == []
    assert trace["zero_delta_varied_wired"] == ["temperature"]
    out = format_environment_report(rep)
    assert "currently move needs" not in out
    assert "do not move needs" in out
    # Varied noise with zero sensitivity likewise.
    state = _state()
    state["engine"]["sensorium"] = dict(DEFAULTS, noise=0.8)
    rep = _rep(state, sensitivities=dict(SENSITIVITIES, noise=0.0))
    assert rep["operational_trace"]["verdict"] == \
        "varied-wired-zero-delta"
    assert "currently move needs" not in \
        format_environment_report(rep)


def test_writer_possible_empty_shapes_accepted():
    # Empty extra sensorium key (event metadata stores it) and
    # empty association endpoint (empty event tag mints it) are
    # writer-produced state: counted/named, never rejected.
    state = _state()
    state["engine"]["sensorium"][""] = 0.3
    state["engine"]["associations"] = [
        {"left": "", "right": "tea", "strength": 0.25,
         "last_used_tick": 10}]
    rep = _rep(state)
    assert rep["sensorium"]["extra_channels"] == [""]
    assert 'sensorium keys beyond the six known channels: 1 ("")' \
        in format_environment_report(rep)
    assert rep["associations"] == {"count": 1, "max_strength": 0.25}


def test_associations_none_max_undefined():
    state = _state()
    state["engine"]["associations"] = []
    rep = _rep(state)
    assert rep["associations"] == {"count": 0, "max_strength": None}
    assert "associations: 0 total, max strength undefined" in \
        format_environment_report(rep)


def test_escaping_injective_quoted_framing():
    def out_for(names):
        state = _state()
        state["engine"]["present_others"] = names
        return format_environment_report(_rep(state))

    # Quote-bearing single name vs two names: distinct renders.
    assert out_for(['a", "b']) != out_for(["a", "b"])
    # Literal backslash-n vs real newline: distinct, one line each.
    literal = out_for([r"a\nb"])
    newline = out_for(["a\nb"])
    assert literal != newline
    for out, escaped in ((literal, r'"a\\nb"'), (newline, r'"a\nb"')):
        lines = [l for l in out.splitlines()
                 if "present_others:" in l]
        assert len(lines) == 1
        assert escaped in lines[0]
    # Location and other-source escaping stay on one line.
    state = _state()
    state["engine"]["location"] = 'shed"\nforged: yes'
    state["workspace"]["records"].append(
        _record("rx", 'weird"\nsource'))
    out = format_environment_report(_rep(state))
    assert not any(l.startswith("forged:") for l in out.splitlines())
    assert 'location: "shed\\u0022\\nforged: yes" (set)' in out


# -- fitness 2: fresh store ---------------------------------------------------

def test_fresh_store_defined_empty_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _environment_output()
    assert "environment (tick 0) — read-only" in out
    assert "location: unknown — never set" in out
    assert "present_others: 0 present" in out
    assert "sensorium: 0 of 6 channels varied" in out
    assert "frozen-default constant" in out
    assert "perception records:" in out
    assert "no place/affordance field" in out
    assert _tree_snapshot(root) == before_tree


def test_cli_seeded_store_exact_lines():
    subject = _init_store(tick=200)
    with subject._transaction():
        subject.engine.state.location = "garden"
        subject.engine.state.present_others = ["Jay"]
        subject.engine.state.sensorium.update(
            {"noise": 0.8, "clutter": 0.4})
    out = _environment_output()
    assert "environment (tick 200) — read-only" in out
    assert 'location: "garden" (set)' in out
    assert 'present_others: 1 present: "Jay"' in out
    # Live cartridge sensitivities: comfort -(0.8*0.65 + 0.4*0.35)
    # * 0.002 = -0.00132.
    assert "comfort: -0.00132/tick" in out
    assert "varied wired channel(s) noise, clutter" in out


# -- fitness 3: malformed ------------------------------------------------------

def _bad_states():
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-workspace", lambda s: s.pop("workspace"))
    case("records-not-list",
         lambda s: s["workspace"].update(records={}))
    case("record-source-missing",
         lambda s: s["workspace"]["records"][0].pop("source"))
    case("record-source-int",
         lambda s: s["workspace"]["records"][0].update(source=3))
    case("record-source-empty",
         lambda s: s["workspace"]["records"][0].update(source=""))
    case("record-future-tick",
         lambda s: s["workspace"]["records"][0].update(tick=201))
    case("missing-engine", lambda s: s.pop("engine"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    case("tick-negative", lambda s: s["engine"].update(tick=-1))
    case("missing-sensorium", lambda s: s["engine"].pop("sensorium"))
    case("sensorium-not-map",
         lambda s: s["engine"].update(sensorium=[]))
    case("channel-bool",
         lambda s: s["engine"]["sensorium"].update(noise=True))
    case("channel-string",
         lambda s: s["engine"]["sensorium"].update(noise="loud"))
    case("channel-negative",
         lambda s: s["engine"]["sensorium"].update(noise=-0.1))
    case("channel-above-one",
         lambda s: s["engine"]["sensorium"].update(noise=1.1))
    case("channel-nan",
         lambda s: s["engine"]["sensorium"].update(
             noise=float("nan")))
    case("extra-channel-out-of-range",
         lambda s: s["engine"]["sensorium"].update(humidity=2.0))
    case("missing-location", lambda s: s["engine"].pop("location"))
    case("location-int", lambda s: s["engine"].update(location=3))
    case("missing-present-others",
         lambda s: s["engine"].pop("present_others"))
    case("present-not-list",
         lambda s: s["engine"].update(present_others="Jay"))
    case("present-entry-int",
         lambda s: s["engine"].update(present_others=[3]))
    case("missing-preferences",
         lambda s: s["engine"].pop("preferences"))
    case("preference-learned-not-bool",
         lambda s: s["engine"]["preferences"]["learned:tea"]
         .update(learned=1))
    case("preference-valence-out-of-range",
         lambda s: s["engine"]["preferences"]["learned:tea"]
         .update(valence=2.0))
    case("missing-associations",
         lambda s: s["engine"].pop("associations"))
    case("associations-not-list",
         lambda s: s["engine"].update(associations={}))
    case("association-not-object",
         lambda s: s["engine"].update(associations=[["a", "b"]]))
    case("association-missing-field",
         lambda s: s["engine"]["associations"][0].pop("strength"))
    case("association-extra-field",
         lambda s: s["engine"]["associations"][0].update(extra=1))
    case("association-strength-bool",
         lambda s: s["engine"]["associations"][0]
         .update(strength=True))
    case("association-strength-negative",
         lambda s: s["engine"]["associations"][0]
         .update(strength=-0.1))
    case("association-strength-above-one",
         lambda s: s["engine"]["associations"][0]
         .update(strength=1.1))
    case("association-equal-endpoints",
         lambda s: s["engine"]["associations"][0].update(right="tea"))
    # A single empty endpoint is writer-possible (empty event
    # tag) and accepted — see
    # test_writer_possible_empty_shapes_accepted. Both empty is
    # equal endpoints, which the writer never mints.
    case("association-both-endpoints-empty-equal",
         lambda s: s["engine"]["associations"][0].update(
             left="", right=""))
    case("association-duplicate-pair",
         lambda s: s["engine"]["associations"].append(
             {"left": "garden", "right": "tea", "strength": 0.3,
              "last_used_tick": 195}))
    case("association-future-tick",
         lambda s: s["engine"]["associations"][0]
         .update(last_used_tick=201))
    case("association-tick-bool",
         lambda s: s["engine"]["associations"][0]
         .update(last_used_tick=True))
    case("non-finite-unread-field",
         lambda s: s["engine"].update(junk=float("inf")))
    case("absurd-int-unread-field",
         lambda s: s["engine"].update(junk=10 ** 40))
    return cases


def test_malformed_state_raises_value_error():
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed"):
            _rep(state)


def test_malformed_sensitivities_raise_value_error():
    with pytest.raises(ValueError, match="malformed"):
        _rep(sensitivities=[("noise", 0.65)])
    with pytest.raises(ValueError, match="malformed"):
        _rep(sensitivities={"noise": True})


def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_malformed_raises_before_any_cli_output(capsys):
    _init_store(tick=200)
    _corrupt_payload(
        lambda p: p["engine"]["sensorium"].update(noise="loud"))
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_missing_raw_section_raises_before_any_cli_output(capsys):
    for section in ("location", "present_others", "sensorium",
                    "preferences", "associations"):
        _init_store(tick=200)
        _corrupt_payload(lambda p, s=section: p["engine"].pop(s))
        capsys.readouterr()
        with pytest.raises(ValueError, match="malformed store"):
            cli.cmd_environment(argparse.Namespace())
        assert capsys.readouterr().out == ""


@pytest.mark.parametrize("field", ("key", "target", "valence",
                                   "confidence", "learned",
                                   "updated_tick"))
def test_missing_preference_field_raises_before_any_cli_output(
        capsys, field):
    # Preference(**entry) silently defaults missing learned=False
    # and updated_tick=0; raw pre-validation must reject the
    # whole writer shape before _subject() construction.
    _init_store(tick=200)
    def drop(payload):
        pref = next(iter(payload["engine"]["preferences"].values()))
        pref.pop(field, None)
    _corrupt_payload(drop)
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_duplicate_key_raw_payload_raises_before_any_cli_output(capsys):
    _init_store(tick=200)
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_environment(argparse.Namespace())
    assert capsys.readouterr().out == ""


# -- fitness 4+5: read-only, dream, determinism --------------------------------

def test_readonly_sweep_byte_identical():
    _init_store(tick=200)
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)
    out1 = _environment_output()
    out2 = _environment_output()
    assert out1 == out2
    assert _payload_bytes() == before_payload
    assert _tree_snapshot(root) == before_tree
    assert not any(name.endswith(".tmp") for name in before_tree)
    assert _sidecar_bytes(root) == before_sidecars


def test_report_repeatable_and_order_independent():
    rep1 = _rep()
    state = _state()
    state["workspace"]["records"] = list(
        reversed(state["workspace"]["records"]))
    state["engine"]["preferences"] = dict(reversed(
        list(state["engine"]["preferences"].items())))
    state["engine"]["associations"] = list(
        reversed(state["engine"]["associations"]))
    rep2 = _rep(state)
    assert rep1 == rep2
    assert format_environment_report(rep1) == \
        format_environment_report(rep2)


def test_dream_ticks_leave_setting_state_untouched():
    subject = _init_store(tick=200)
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)

    def _rep_live():
        return environment_report(
            cli._subject().inspect(),
            cli._subject().engine.cartridge.sensory_sensitivity)

    before = _rep_live()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    after = _rep_live()
    # Dream isolation: tick, setting state, sensorium, trace,
    # preferences, and associations are unchanged. Dream ticks
    # may legitimately mint dream-process records (agency
    # precedent), so the record total may only grow.
    assert after["tick"] == before["tick"]
    for section in ("location", "present_others", "sensorium",
                    "operational_trace", "preferences",
                    "associations"):
        assert after[section] == before[section], section
    assert after["records"]["total"] >= before["records"]["total"]


# -- fitness 6: CLI surface -----------------------------------------------------

def test_help_lists_environment(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "environment" in capsys.readouterr().out


def test_no_shadowing_cmd_environment():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_environment(") == 1


# -- critic r2: writer-possible empty learned preference target -----------

def test_empty_learned_preference_target_counts_as_learned():
    # Engine _learn_preference mints key "learned:" / target "" /
    # learned=True from an empty event tag; that exact coherent
    # shape is writer-produced and must count, not reject.
    state = _state()
    state["engine"]["preferences"]["learned:"] = _preference(
        "learned:", "", True)
    assert _rep(state)["preferences"] == {"learned": 3,
                                           "authored": 1}
    assert "preferences: 3 learned, 1 authored" in \
        format_environment_report(_rep(state))


@pytest.mark.parametrize("key,target,learned", [
    ("learned:", "", False),    # authored empty target
    ("quiet", "", False),       # authored empty, plain key
    ("learned:tea", "", True),  # learned key names another tag
    ("tea", "", True),          # seed key claiming learned
    ("learned:", "tea", True),  # empty-tag key, non-empty target
    ("learned:", "", 1),        # non-bool learned flag
])
def test_incoherent_empty_target_preferences_rejected(
        key, target, learned):
    state = _state()
    state["engine"]["preferences"] = {
        key: _preference(key, target, learned)}
    with pytest.raises(ValueError, match="malformed"):
        _rep(state)
