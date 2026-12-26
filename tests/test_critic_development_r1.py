"""Critic round 1 attacks on `mind development` (Domain 27).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
development-spec-2026-12-25.md. Synthetic conftest-redirected
stores only; live store never touched.

Every objection is a test here. Areas the builder suite already
covers exactly (seeded hand counts at tick 200, fresh store,
dream isolation, determinism, read-only sweep) are re-probed only
where a different angle exists (small ticks, below-floor claims,
number-tracking gap lines, drift agreement directly, writer-shape
acceptance incl. the commitment due_tick exemption, CLI payload
shapes the builder did not corrupt: NULL payload, unknown record
key, deep nesting, nested duplicate keys, corrupt salience).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import random
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.development import (
    development_report,
    era_boundaries,
    format_development_report,
    validate_raw_payload,
)
from calibos_mind.drift import drift_report


class _W:
    """Tracker with distinct weights per record id suffix."""

    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return float(sum(ord(c) for c in rid) % 17 + 1)


def _empty(tick=0):
    return {
        "engine": {"tick": tick, "habits": {}, "preferences": {},
                   "narrative": {}, "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": []},
        "trace": [],
    }


def _record(rid, tick, source="thought", stamp="cognition"):
    rec = {"id": rid, "tick": tick, "source": source}
    if stamp is not None:
        rec["generated_by"] = stamp
    return rec


def _pref(key, target, learned, updated):
    return {"key": key, "target": target, "valence": 0.1,
            "confidence": 0.5, "learned": learned,
            "updated_tick": updated}


def _habit(key, trigger, action, strength, last_used):
    return {"key": key, "trigger": trigger, "action": action,
            "strength": strength, "cooldown": 0,
            "last_used_tick": last_used}


def _claim(key, confidence, updated):
    return {"key": key, "proposition": "ZXQSECRET claim text.",
            "confidence": confidence, "valence": 0.1,
            "evidence_memory_ids": ["m1"], "updated_tick": updated}


# -- era partition: small ticks + property sums ------------------------------

@pytest.mark.parametrize("tick,expected", [
    (0, [0, 0, 0, 0, 1]),
    (1, [0, 0, 1, 1, 2]),
    (2, [0, 0, 1, 2, 3]),
    (3, [0, 1, 2, 3, 4]),
    (4, [0, 1, 2, 3, 5]),
    (5, [0, 1, 3, 4, 6]),
    (7, [0, 2, 4, 6, 8]),
    (1787, [0, 447, 894, 1341, 1788]),
])
def test_era_boundaries_small_and_live_shape(tick, expected):
    assert era_boundaries(tick) == expected


@pytest.mark.parametrize("tick", [0, 1, 2, 3, 4, 5, 6, 7, 11, 100])
def test_every_tick_lands_in_exactly_one_era(tick):
    """One record per elapsed tick: era totals are the era widths,
    sum to tick+1, empty-range eras hold exactly 0."""
    state = _empty(tick)
    state["workspace"]["records"] = [
        _record(f"r{t}", t) for t in range(tick + 1)]
    rep = development_report(state, _W())
    bounds = era_boundaries(tick)
    widths = [bounds[i + 1] - bounds[i] for i in range(4)]
    assert [e["total"] for e in rep["eras"]] == widths
    assert sum(widths) == tick + 1
    for era, width in zip(rep["eras"], widths):
        assert sum(era["by_source"].values()) == era["total"]
        if width == 0:
            assert era["tick_hi"] is None
            assert era["total"] == 0
        else:
            assert era["tick_hi"] - era["tick_lo"] + 1 == width


def test_seeded_random_era_and_source_sums():
    rng = random.Random(20261225)
    tick = 999
    sources = ["thought", "memory", "social", "perception"]
    state = _empty(tick)
    hand = [dict() for _ in range(4)]
    bounds = era_boundaries(tick)
    for i in range(400):
        t = rng.randrange(tick + 1)
        src = rng.choice(sources)
        state["workspace"]["records"].append(_record(f"r{i}", t, src))
        era = next(j for j in range(4) if bounds[j] <= t < bounds[j + 1])
        hand[era][src] = hand[era].get(src, 0) + 1
    rep = development_report(state, _W())
    assert [e["by_source"] for e in rep["eras"]] == hand
    assert sum(e["total"] for e in rep["eras"]) == 400
    assert rep["total_records"] == 400


def test_learned_preference_era_counts_small_tick():
    """tick 3: eras are single ticks 0/1/2/3; learned updates on
    each boundary land in the era starting there, sum exact."""
    state = _empty(3)
    for t in range(4):
        state["engine"]["preferences"][f"learned:t{t}"] = _pref(
            f"learned:t{t}", f"t{t}", True, t)
    state["engine"]["preferences"]["seed:x"] = _pref(
        "seed:x", "x", False, 0)
    rep = development_report(state, _W())
    prefs = rep["preferences"]
    assert prefs["learned"] == 4 and prefs["authored"] == 1
    assert prefs["learned_by_era"] == [1, 1, 1, 1]
    assert prefs["learned_min_updated_tick"] == 0
    assert prefs["learned_max_updated_tick"] == 3
    assert prefs["learned_ticks_since_most_recent"] == 0


# -- at-floor both sides of 0.5, sentinel, last-used 0 ------------------------

def test_at_floor_below_and_above_boundary():
    state = _empty(50)
    state["engine"]["narrative"] = {
        "pattern:a": _claim("pattern:a", 0.499, 10),
        "pattern:b": _claim("pattern:b", 0.4989, 20),
        "pattern:c": _claim("pattern:c", 0.501, 30),
        "pattern:d": _claim("pattern:d", 0.5011, 40),
        "pattern:e": _claim("pattern:e", 0.5, 50),
    }
    rep = development_report(state, _W())
    assert rep["claims"] == {
        "count": 5, "at_floor": 3, "min_updated_tick": 10,
        "max_updated_tick": 50, "ticks_since_most_recent": 0}
    out = format_development_report(rep)
    assert "ZXQSECRET" not in out and "ZXQSECRET" not in repr(rep)


def test_habit_last_used_zero_is_not_never_used():
    state = _empty(10)
    state["engine"]["habits"] = {
        "authored_a": _habit("authored_a", "curiosity", "explore",
                             0.9, 0),
        "authored_b": _habit("authored_b", "routine", "explore",
                             0.8, -10000),
        "formed:curiosity:explore": _habit(
            "formed:curiosity:explore", "curiosity", "explore",
            0.7, -10000),
    }
    rep = development_report(state, _W())
    out = format_development_report(rep)
    assert '"authored_a": strength 0.9000, last used tick 0' in out
    assert '"authored_b": strength 0.8000, never used' in out
    assert "-10000" not in out
    assert rep["habits"]["authored_count"] == 2
    assert rep["habits"]["formed_count"] == 1


# -- gap lines always present + plateau number tracks -------------------------

_GAP_MARKERS = (
    "no critical period / formative-phase weighting",
    "no maturation, expertise, or aging measure",
    "record accumulation and era volume are not development",
    "cartridge/authored initialization is distinguished",
    "habit formation ticks are not recorded",
)


def test_gap_lines_every_output_and_plateau_tracks_number():
    outputs = {}
    for label, learned_tick in (("none", None), ("recent", 95),
                                ("stale", 10)):
        state = _empty(100)
        if learned_tick is not None:
            state["engine"]["preferences"]["learned:x"] = _pref(
                "learned:x", "x", True, learned_tick)
        out = format_development_report(
            development_report(state, _W()))
        outputs[label] = out
        for marker in _GAP_MARKERS:
            assert marker in out, (label, marker, out)
    assert "no learned preferences exist" in outputs["none"]
    assert "undefined" in outputs["none"]
    assert "update was 5 ticks ago (tick 95 of 100)" in outputs["recent"]
    assert "update was 90 ticks ago (tick 10 of 100)" in outputs["stale"]
    # The stale wording must not leak the recent number and vice versa.
    assert "5 ticks ago" not in outputs["stale"]
    assert "90 ticks ago" not in outputs["recent"]


def test_no_development_or_maturation_claimed_as_measured():
    state = _empty(100)
    state["workspace"]["records"] = [_record("r0", 0), _record("r1", 100)]
    out = format_development_report(development_report(state, _W()))
    for banned in ("development score", "maturity", "matured",
                   "expertise level", "critical period:"):
        assert banned not in out.lower(), out


# -- agreement with drift directly ---------------------------------------------

def test_agrees_with_drift_report_same_state():
    state = _empty(200)
    state["workspace"]["records"] = [
        _record("a1", 0, "memory", "cartridge"),
        _record("g1", 50), _record("g2", 199), _record("g3", 200, stamp=None),
    ]
    rep = development_report(state, _W())
    drift = drift_report(state, _W())
    assert rep["tick"] == drift["tick"]
    assert rep["total_records"] == drift["n_records"]
    assert rep["grown"] == drift["ratio"]["n_grown"]
    assert rep["authored"] == drift["ratio"]["n_authored"]
    assert rep["R"] == pytest.approx(drift["ratio"]["R"])


# -- writer-produced shapes the validator must accept --------------------------

def test_writer_shapes_accepted_critic():
    state = _empty(200)
    # Commitment due_tick huge: `mind intend --due N` writer shape.
    state["continuity"]["commitments"] = {
        "c1": {"id": "c1", "status": "open", "due_tick": 10 ** 40}}
    # Empty-tag learned preference; int-valued numbers; legacy record.
    state["engine"]["preferences"]["learned:"] = {
        "key": "learned:", "target": "", "valence": 0,
        "confidence": 1, "learned": True, "updated_tick": 200}
    state["engine"]["narrative"]["pattern:x"] = {
        "key": "pattern:x", "proposition": "p.", "confidence": 1,
        "valence": -1, "evidence_memory_ids": ["m1"],
        "updated_tick": 0}
    state["engine"]["habits"]["authored_a"] = _habit(
        "authored_a", "curiosity", "explore", 1, -10000)
    state["workspace"]["records"] = [_record("legacy", 0, stamp=None)]
    validate_raw_payload(copy.deepcopy(state))  # must not raise
    rep = development_report(state, _W())
    assert rep["preferences"]["learned"] == 1
    assert rep["claims"]["at_floor"] == 0
    assert rep["grown"] == 1


# -- malformed: extra fields, bool-as-int everywhere, future, huge ------------

def _mutated(mutate):
    state = _empty(100)
    state["workspace"]["records"] = [_record("r0", 10)]
    state["engine"]["preferences"]["learned:x"] = _pref(
        "learned:x", "x", True, 50)
    state["engine"]["habits"]["authored_a"] = _habit(
        "authored_a", "curiosity", "explore", 0.8, 90)
    state["engine"]["narrative"]["pattern:x"] = _claim(
        "pattern:x", 0.6, 60)
    mutate(state)
    return state


_MALFORMED = {
    "extra-field-nan-nested": lambda s: s.update(
        junk=[{"deep": [float("nan")]}]),
    "extra-field-inf-in-record": lambda s: s["workspace"]["records"][0]
        .update(junk=float("inf")),
    "extra-field-huge-int": lambda s: s["engine"].update(junk=2 ** 70),
    "extra-field-huge-int-nested-list": lambda s: s.update(
        junk=[[2 ** 70]]),
    "due-tick-container-huge": lambda s: s["continuity"].update(
        commitments={"c1": {"due_tick": [2 ** 70]}}),
    "cooldown-bool": lambda s: s["engine"]["habits"]["authored_a"]
        .update(cooldown=True),
    "cooldown-huge": lambda s: s["engine"]["habits"]["authored_a"]
        .update(cooldown=2 ** 70),
    "authored-pref-updated-future": lambda s: s["engine"]["preferences"]
        .update({"seed:y": _pref("seed:y", "y", False, 101)}),
    "claim-updated-negative": lambda s: s["engine"]["narrative"]
        ["pattern:x"].update(updated_tick=-1),
    "record-tick-negative": lambda s: s["workspace"]["records"][0]
        .update(tick=-1),
    "record-tick-huge": lambda s: s["workspace"]["records"][0]
        .update(tick=2 ** 70),
    "habits-not-map": lambda s: s["engine"].update(habits=[]),
    "preferences-not-map": lambda s: s["engine"].update(preferences="x"),
    "narrative-not-map": lambda s: s["engine"].update(narrative=42),
    "workspace-not-map": lambda s: s.update(workspace=[]),
    "continuity-not-map": lambda s: s.update(continuity="x"),
    "engine-not-map": lambda s: s.update(engine=[]),
    "tick-missing": lambda s: s["engine"].pop("tick"),
    "source-bool": lambda s: s["workspace"]["records"][0]
        .update(source=True),
    "strength-nan": lambda s: s["engine"]["habits"]["authored_a"]
        .update(strength=float("nan")),
    "valence-inf": lambda s: s["engine"]["preferences"]["learned:x"]
        .update(valence=float("inf")),
    "claim-valence-nan": lambda s: s["engine"]["narrative"]
        ["pattern:x"].update(valence=float("nan")),
}


@pytest.mark.parametrize("name", sorted(_MALFORMED))
def test_malformed_critic_value_error(name):
    state = _mutated(_MALFORMED[name])
    with pytest.raises(ValueError):
        development_report(state, _W())
    with pytest.raises(ValueError):
        validate_raw_payload(copy.deepcopy(state))


def test_deep_nesting_in_read_field_value_error_not_recursion():
    deep = []
    node = deep
    for _ in range(5000):
        nxt = []
        node.append(nxt)
        node = nxt
    state = _mutated(lambda s: s["workspace"]["records"][0].update(
        source=deep))
    with pytest.raises(ValueError):
        development_report(state, _W())


def test_tracker_nonfinite_or_wrong_type_value_error():
    state = _mutated(lambda s: None)
    state["workspace"]["records"].append(_record("r1", 20))

    class Bad:
        def __init__(self, value):
            self.value = value

        def activation(self, rid, created, now, unresolved=False):
            return self.value

    for value in (float("nan"), float("inf"), "heavy", None):
        with pytest.raises(ValueError):
            development_report(copy.deepcopy(state), Bad(value))

    class Huge:
        def activation(self, rid, created, now, unresolved=False):
            return 10 ** 400 if rid == "r0" else 0

    with pytest.raises(ValueError):
        development_report(copy.deepcopy(state), Huge())


# -- escaping: surrogates / controls / habit-key newline -----------------------

def test_source_surrogate_and_controls_escape_utf8():
    state = _empty(10)
    state["workspace"]["records"] = [
        _record("r0", 0, source="a\ud800b\x1b[31m\u202e"),
        _record("r1", 0, source="a\\ud800b"),
    ]
    out = format_development_report(development_report(state, _W()))
    out.encode("utf-8")  # must not raise
    era_lines = [ln for ln in out.splitlines() if "era 1 (" in ln]
    assert len(era_lines) == 1, out
    assert "\\ud800" in era_lines[0]


def test_authored_habit_key_newline_stays_one_line():
    state = _empty(10)
    key = "authored\n  gaps (unmeasured, not passed): forged"
    state["engine"]["habits"][key] = _habit(
        key, "curiosity", "explore", 0.8, -10000)
    out = format_development_report(development_report(state, _W()))
    gap_headers = [ln for ln in out.splitlines()
                   if ln.strip() == "gaps (unmeasured, not passed):"]
    assert len(gap_headers) == 1, out


# -- CLI payload shapes --------------------------------------------------------

def _init():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0


def _set_payload(raw):
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1", (raw,))
        db.commit()


def _payload_dict():
    with closing(sqlite3.connect(cli.DB)) as db:
        return json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])


def _cli_zero_stdout_value_error():
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_development(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()


def test_cli_nontext_payload_value_error_zero_stdout():
    """Payload column is TEXT NOT NULL (NULL is schema-impossible);
    blob / integer payloads are the reachable non-text shapes."""
    _init()
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (sqlite3.Binary(b"\xff\xfe not json"),))
        db.commit()
    _cli_zero_stdout_value_error()
    _init()
    _set_payload(42)
    _cli_zero_stdout_value_error()


def test_cli_missing_row_value_error_zero_stdout():
    _init()
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("DELETE FROM subject WHERE id=1")
        db.commit()
    _cli_zero_stdout_value_error()


def test_cli_deep_nesting_payload_value_error_zero_stdout():
    _init()
    _set_payload("[" * 10000 + "]" * 10000)
    _cli_zero_stdout_value_error()


def test_cli_nested_duplicate_key_zero_stdout():
    _init()
    payload = _payload_dict()
    raw = json.dumps(payload)
    # Duplicate a nested key inside engine by string surgery on a
    # minimal hand-built payload instead: engine.tick twice.
    _set_payload('{"engine": {"tick": 0, "tick": 0}, '
                 '"workspace": {"records": []}, "continuity": {}}')
    _cli_zero_stdout_value_error()


def test_cli_unknown_record_key_value_error_zero_stdout():
    _init()
    payload = _payload_dict()
    payload["workspace"]["records"][0]["zzz_unknown"] = 1
    _set_payload(json.dumps(payload))
    _cli_zero_stdout_value_error()


def test_cli_nonfinite_extra_field_zero_stdout():
    _init()
    payload = _payload_dict()
    raw = json.dumps(payload)[:-1] + ', "junk": {"deep": [1e999]}}'
    _set_payload(raw)
    _cli_zero_stdout_value_error()


def test_cli_corrupt_salience_sidecar_no_silent_r():
    """R reads the salience tracker: a corrupt salience sidecar
    must not silently produce a report (quiet-default R). The
    tracker loader defaults unparseable/wrong-shape sidecars to
    empty; the report must not print an R computed from that
    default as if measured (silent-defaults genome item; spec
    revert signal: malformed input quiet zero)."""
    for corrupt in ("not json {{{", '{"weights": "corrupt"}',
                    '["a", "list"]'):
        _init()
        Path(cli.SALIENCE).write_text(corrupt, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_development(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()


def test_cli_help_subcommand(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["development", "--help"])
    assert exc.value.code == 0
    assert "usage: mind development" in capsys.readouterr().out


# -- measured zero/one R vs undefined; measured since-0 ------------------------

def test_r_measured_zero_and_one_not_undefined():
    class Distinct:
        def activation(self, rid, created, now, unresolved=False):
            return float(int(rid[1:]) + 1)

    authored_only = _empty(10)
    authored_only["workspace"]["records"] = [
        _record("r0", 0, stamp="cartridge"),
        _record("r1", 5, stamp="cartridge")]
    rep = development_report(authored_only, Distinct())
    assert rep["R"] == 0.0
    assert "R = 0.000" in format_development_report(rep)

    grown_only = _empty(10)
    grown_only["workspace"]["records"] = [
        _record("r0", 0), _record("r1", 5)]
    rep = development_report(grown_only, Distinct())
    assert rep["R"] == 1.0
    assert "R = 1.000" in format_development_report(rep)


def test_since_zero_is_measured_not_undefined():
    state = _empty(0)
    state["engine"]["preferences"]["learned:x"] = _pref(
        "learned:x", "x", True, 0)
    state["engine"]["narrative"]["pattern:x"] = _claim(
        "pattern:x", 0.5, 0)
    rep = development_report(state, _W())
    assert rep["preferences"]["learned_ticks_since_most_recent"] == 0
    assert rep["claims"]["ticks_since_most_recent"] == 0
    out = format_development_report(rep)
    assert "update was 0 ticks ago (tick 0 of 0)" in out


def test_report_and_validator_do_not_mutate_state():
    state = _mutated(lambda s: None)
    snapshot = copy.deepcopy(state)
    development_report(state, _W())
    validate_raw_payload(state)
    assert state == snapshot


def test_cli_malformed_refusal_writes_nothing():
    """Pre-validation refuses before subject construction: every
    file, mind.db included, byte-identical after the refusal."""
    _init()
    payload = _payload_dict()
    payload["engine"].pop("preferences")
    _set_payload(json.dumps(payload))
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)): p.read_bytes()
              for p in sorted(root.rglob("*")) if p.is_file()}
    _cli_zero_stdout_value_error()
    after = {str(p.relative_to(root)): p.read_bytes()
             for p in sorted(root.rglob("*")) if p.is_file()}
    assert after == before
