"""Tests for the developmental-history timeline instrument
(Domain 27, Lack of developmental history).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
development-spec-2026-12-25.md (2026-12-25).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/development.py — a read-only timeline
partitioning accumulated change over elapsed life (4 eras), with
parameter-like change timing (learned preferences, habits,
narrative claims) and explicit gap lines. It installs no critical
period, maturation, aging, or quirk as theater, and record volume
is labelled accumulation, not development.

Fitness functions under test:
  1. Seeded store with records on era boundaries across sources,
     learned/authored preferences with known updated_ticks,
     formed/authored habits (incl. the never-used sentinel),
     claims at/above the floor boundary -> every reported number
     exact: era counts and per-source counts sum to totals,
     boundary ticks counted once in the era starting there,
     learned-preference era counts sum to the learned count,
     min/max/since-last exact, at-floor exact at 0.501/0.5011,
     sentinel rendered never-used, agreement with
     learning/drift numbers on the same state.
  2. Fresh/small store (tick 0, no learned preferences, no
     claims, no formed habits) -> defined named-none/undefined
     lines, empty eras stated, nothing minted.
  3. Malformed inputs (missing sections, wrong types, bool-as-int
     ticks, non-finite confidence/strength, future updated_tick
     or record tick, duplicate record ids / payload keys) ->
     ValueError before any report line; CLI zero stdout.
  4. Validator accepts writer-produced state (sentinel
     last_used_tick, learned preference shapes incl. the
     empty-tag shape, claim shapes, legacy records without
     generated_by).
  5. Read-only: payload content and every sidecar byte-identical
     after the command, no .tmp shadow; determinism
     byte-identical; dream tick freezes tick and the
     parameter-like/gap sections.
  6. --help lists development; exactly one cmd_development
     definition and one parser registration (shadowing genome).
  7. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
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
    validate_salience_sidecar,
)
from calibos_mind.learning import learning_report


# -- fixtures ---------------------------------------------------------------

class _Weights:
    """Salience tracker stand-in with known per-record weights, so R
    is hand-computable: a1=1, a2=2 (authored), g1..g9 = 3..11
    (grown); floor 1 shifts them to authored 0+1=1, grown
    2+3+...+10=54, so R = 54/55."""

    WEIGHTS = {"a1": 1.0, "a2": 2.0,
               **{f"g{i}": float(i + 2) for i in range(1, 10)}}

    def activation(self, rid, created_tick, now_tick, unresolved=False):
        return self.WEIGHTS[rid]


def _state():
    """Seeded inspect() snapshot at tick 200 with known everything.

    Era boundaries floor(i*201/4) = 0/50/100/150/201, so eras are
    ticks 0-49 / 50-99 / 100-149 / 150-200. Records sit on every
    boundary (50, 100, 150 belong to the era starting there).
    Hand counts:
      era 1: a1, a2, g1       = 3 (memory 2, thought 1)
      era 2: g2, g3, g4       = 3 (memory 1, perception 1, thought 1)
      era 3: g5, g6           = 2 (social 1, thought 1)
      era 4: g7, g8, g9       = 3 (imagination 1, thought 2)
      total 11, authored 2, grown 9 (g8 is legacy, no stamp), R 54/55.
    Learned preferences updated 49/50/150/170: min 49, max 170,
    30 ticks since most recent, by era [1, 1, 0, 2].
    Claims updated 150/170/190, confidences 0.501/0.5/0.5011:
    3 total, 2 at floor, min 150, max 190, 10 ticks since.
    """
    return {
        "engine": {
            "tick": 200,
            "habits": {
                "curious_question": {
                    "key": "curious_question", "trigger": "curiosity",
                    "action": "explore", "strength": 0.72,
                    "cooldown": 0, "last_used_tick": -10000},
                "steady_routine": {
                    "key": "steady_routine", "trigger": "routine",
                    "action": "explore", "strength": 0.68,
                    "cooldown": 0, "last_used_tick": 199},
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
                "seed:rain": {"key": "seed:rain", "target": "rain",
                              "valence": -0.2, "confidence": 0.5,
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
                   "narrative": {}, "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": []},
        "trace": [],
    }


def _rep(state=None):
    return development_report(
        _state() if state is None else state, _Weights())


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- fitness 1: seeded hand counts -------------------------------------------

def test_seeded_report_exact():
    rep = _rep()
    assert rep["tick"] == 200
    assert rep["total_records"] == 11
    assert rep["grown"] == 9
    assert rep["authored"] == 2
    assert rep["R"] == pytest.approx(54 / 55)
    assert [(e["era"], e["tick_lo"], e["tick_hi"], e["total"])
            for e in rep["eras"]] == [
        (1, 0, 49, 3), (2, 50, 99, 3), (3, 100, 149, 2),
        (4, 150, 200, 3)]
    assert [e["by_source"] for e in rep["eras"]] == [
        {"memory": 2, "thought": 1},
        {"memory": 1, "perception": 1, "thought": 1},
        {"social": 1, "thought": 1},
        {"imagination": 1, "thought": 2},
    ]
    # Era counts and per-source counts sum to the grand total.
    assert sum(e["total"] for e in rep["eras"]) == 11
    for era in rep["eras"]:
        assert sum(era["by_source"].values()) == era["total"]
    prefs = rep["preferences"]
    assert prefs == {
        "learned": 4, "authored": 2,
        "learned_min_updated_tick": 49,
        "learned_max_updated_tick": 170,
        "learned_ticks_since_most_recent": 30,
        "learned_by_era": [1, 1, 0, 2],
    }
    assert sum(prefs["learned_by_era"]) == prefs["learned"]
    habits = rep["habits"]
    assert habits["formed_count"] == 2
    assert habits["authored_count"] == 2
    formed = {r["key"]: r for r in habits["formed"]}
    assert formed["formed:curiosity:explore"] == {
        "key": "formed:curiosity:explore", "strength": 0.70,
        "last_used_tick": 190, "never_used": False}
    assert formed["formed:loneliness:seek_contact"] == {
        "key": "formed:loneliness:seek_contact", "strength": 0.64,
        "last_used_tick": None, "never_used": True}
    authored = {r["key"]: r for r in habits["authored"]}
    assert authored["curious_question"]["never_used"] is True
    assert authored["steady_routine"]["last_used_tick"] == 199
    # 0.501 and 0.5 are at floor; 0.5011 is not (motivation rule).
    assert rep["claims"] == {
        "count": 3, "at_floor": 2,
        "min_updated_tick": 150, "max_updated_tick": 190,
        "ticks_since_most_recent": 10,
    }


def test_seeded_text_exact_lines_and_no_text_leak():
    rep = _rep()
    out = format_development_report(rep)
    assert "development (tick 200, 11 records) — read-only" in out
    assert "records: 9 grown, 2 authored, 11 total" in out
    assert "R = 0.982" in out
    assert ('era 1 (ticks 0–49): 3 records — "memory" 2, '
            '"thought" 1') in out
    assert ('era 2 (ticks 50–99): 3 records — "memory" 1, '
            '"perception" 1, "thought" 1') in out
    assert ('era 4 (ticks 150–200): 3 records — '
            '"imagination" 1, "thought" 2') in out
    assert ("learned preferences: 4 total, updated_tick min 49, "
            "max 170, 30 ticks since most recent update; by era "
            "of updated_tick: era 1 1, era 2 1, era 3 0, era 4 2"
            ) in out
    assert ("authored preferences: 2 total (initialization, not "
            "deployed history; count only)") in out
    assert ('"formed:loneliness:seek_contact": strength 0.6400, '
            'never used') in out
    assert "-10000" not in out
    assert ("narrative claims: 3 total, 2 at floor, updated_tick "
            "min 150, max 190, 10 ticks since most recent update"
            ) in out
    # Claim/preference text is never rendered, nor carried in the dict.
    assert "ZXQCLAIM" not in out
    assert "zxq" not in out
    assert "ZXQCLAIM" not in repr(rep)
    assert "zxq" not in repr(rep)
    # Gap lines present; plateau wording tracks the actual number.
    assert "gaps (unmeasured, not passed):" in out
    assert "no critical period" in out
    assert "no maturation, expertise, or aging measure" in out
    assert "most recent learned-preference update was 30 ticks ago" in out
    assert "neither route is presented as personal experience" in out
    assert "habit formation ticks are not recorded" in out
    assert "accumulation, not development" in out


def test_agrees_with_learning_on_same_state():
    state = _state()
    rep = development_report(state, _Weights())
    learn = learning_report(state, _Weights(), prediction_path=None)
    assert rep["grown"] == learn["records"]["grown"]
    assert rep["authored"] == learn["records"]["authored"]
    assert rep["total_records"] == learn["records"]["total"]
    assert rep["R"] == pytest.approx(learn["records"]["R"])
    assert rep["preferences"]["learned"] == \
        learn["preferences"]["learned"]
    assert rep["preferences"]["authored"] == \
        learn["preferences"]["authored"]
    assert rep["habits"]["formed_count"] == \
        learn["formed_habit_count"]
    assert rep["claims"]["count"] == len(learn["claims"])
    assert rep["claims"]["at_floor"] == learn["claims_at_floor"]


def test_era_boundaries_exact():
    assert era_boundaries(0) == [0, 0, 0, 0, 1]
    assert era_boundaries(1) == [0, 0, 1, 1, 2]
    assert era_boundaries(2) == [0, 0, 1, 2, 3]
    assert era_boundaries(3) == [0, 1, 2, 3, 4]
    assert era_boundaries(200) == [0, 50, 100, 150, 201]
    # Live-shape hand count (tick 1787): four eras of 447 ticks.
    assert era_boundaries(1787) == [0, 447, 894, 1341, 1788]


def test_boundary_record_counted_once_in_era_starting_there():
    state = _empty_state(tick=1787)
    state["workspace"]["records"] = [
        {"id": "r446", "tick": 446, "source": "thought",
         "generated_by": "cognition"},
        {"id": "r447", "tick": 447, "source": "thought",
         "generated_by": "cognition"},
        {"id": "r1787", "tick": 1787, "source": "thought",
         "generated_by": "cognition"},
    ]

    class _W:
        def activation(self, rid, created, now, unresolved=False):
            return 1.0

    rep = development_report(state, _W())
    assert [e["total"] for e in rep["eras"]] == [1, 1, 0, 1]
    assert rep["R"] is None  # all tie: undefined, never quiet zero


# -- fitness 2: fresh / small store ------------------------------------------

def test_fresh_state_defined_undefined():
    rep = _rep(_empty_state())
    assert rep["tick"] == 0
    assert rep["total_records"] == 0
    assert rep["grown"] == 0 and rep["authored"] == 0
    assert rep["R"] is None
    assert [(e["tick_lo"], e["tick_hi"], e["total"])
            for e in rep["eras"]] == [
        (0, None, 0), (0, None, 0), (0, None, 0), (0, 0, 0)]
    assert rep["preferences"]["learned"] == 0
    assert rep["preferences"]["learned_min_updated_tick"] is None
    assert rep["preferences"]["learned_max_updated_tick"] is None
    assert rep["preferences"]["learned_ticks_since_most_recent"] is None
    assert rep["preferences"]["learned_by_era"] == [0, 0, 0, 0]
    assert rep["claims"] == {
        "count": 0, "at_floor": 0, "min_updated_tick": None,
        "max_updated_tick": None, "ticks_since_most_recent": None}
    out = format_development_report(rep)
    assert "R: undefined" in out
    assert "era 1 (empty range — no ticks): 0 records — empty era" in out
    assert "era 4 (ticks 0–0): 0 records — empty era" in out
    assert "learned preferences: none — 0 total" in out
    assert "ticks since most recent update undefined" in out
    assert "formed habits: none — 0 total" in out
    assert "authored habits: none — 0 total" in out
    assert "narrative claims: none — 0 total, 0 at floor" in out
    assert "gaps (unmeasured, not passed):" in out
    assert "no learned preferences exist" in out
    assert "named-none, not a measured zero plateau" in out


def test_tick_zero_record_lands_in_era_4():
    state = _empty_state(tick=0)
    state["workspace"]["records"] = [
        {"id": "seed", "tick": 0, "source": "memory",
         "generated_by": "cartridge"}]

    class _W:
        def activation(self, rid, created, now, unresolved=False):
            return 1.0

    rep = development_report(state, _W())
    assert [e["total"] for e in rep["eras"]] == [0, 0, 0, 1]
    assert rep["authored"] == 1 and rep["grown"] == 0


def test_writer_shapes_accepted():
    """Sentinel last_used_tick, empty-tag learned preference, and
    legacy unstamped record are writer-produced, never rejected."""
    state = _state()
    state["engine"]["preferences"]["learned:"] = {
        "key": "learned:", "target": "", "valence": 0.0,
        "confidence": 0.5, "learned": True, "updated_tick": 200}
    rep = _rep(state)
    assert rep["preferences"]["learned"] == 5
    assert rep["preferences"]["learned_by_era"] == [1, 1, 0, 3]
    assert rep["preferences"]["learned_ticks_since_most_recent"] == 0


def test_source_and_habit_key_escaping_injective():
    """Stored strings with line boundaries/quotes stay one line and
    render distinctly (no spoofing surface)."""
    state = _empty_state(tick=10)
    state["workspace"]["records"] = [
        {"id": "r1", "tick": 0, "source": 'thought"\n era 9: 999',
         "generated_by": "cognition"},
        {"id": "r2", "tick": 0, "source": "thought",
         "generated_by": "cognition"},
    ]

    class _W:
        def activation(self, rid, created, now, unresolved=False):
            return float(len(rid))

    out = format_development_report(development_report(state, _W()))
    era_lines = [ln for ln in out.splitlines() if "era 1 (" in ln]
    assert len(era_lines) == 1, out
    assert "\\u0022" in era_lines[0] and "\\n" in era_lines[0], era_lines
    assert "era 9" not in [ln.strip()[:5] for ln in out.splitlines()]


# -- fitness 3: malformed inputs ----------------------------------------------

def _bad_states():
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("not-a-dict", lambda s: None)
    cases["not-a-dict"] = ["nope"]
    case("missing-workspace", lambda s: s.pop("workspace"))
    case("missing-records", lambda s: s["workspace"].pop("records"))
    case("records-not-list",
         lambda s: s["workspace"].update(records={}))
    case("missing-engine", lambda s: s.pop("engine"))
    case("missing-habits", lambda s: s["engine"].pop("habits"))
    case("missing-preferences",
         lambda s: s["engine"].pop("preferences"))
    case("missing-narrative", lambda s: s["engine"].pop("narrative"))
    case("missing-continuity", lambda s: s.pop("continuity"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    case("tick-negative", lambda s: s["engine"].update(tick=-1))
    case("tick-float", lambda s: s["engine"].update(tick=200.0))
    case("tick-huge", lambda s: s["engine"].update(tick=2 ** 70))
    case("record-tick-bool",
         lambda s: s["workspace"]["records"][0].update(tick=True))
    case("record-tick-future",
         lambda s: s["workspace"]["records"][0].update(tick=201))
    case("record-duplicate-id",
         lambda s: s["workspace"]["records"][1].update(id="a1"))
    case("record-source-missing",
         lambda s: s["workspace"]["records"][0].pop("source"))
    case("record-source-empty",
         lambda s: s["workspace"]["records"][0].update(source=""))
    case("record-source-nonstring",
         lambda s: s["workspace"]["records"][0].update(source=42))
    case("record-generated-by-near-miss",
         lambda s: s["workspace"]["records"][2].update(
             generated_by="Cartridge"))
    case("record-not-object",
         lambda s: s["workspace"].update(records=["x"]))
    case("pref-learned-nonbool",
         lambda s: s["engine"]["preferences"]["seed:tea"].update(
             learned=1))
    case("pref-updated-future",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(updated_tick=201))
    case("pref-updated-bool",
         lambda s: s["engine"]["preferences"]["learned:zxqalpha"]
         .update(updated_tick=True))
    case("pref-confidence-nan",
         lambda s: s["engine"]["preferences"]["seed:tea"].update(
             confidence=float("nan")))
    case("pref-missing-updated",
         lambda s: s["engine"]["preferences"]["seed:tea"].pop(
             "updated_tick"))
    case("pref-key-mismatch",
         lambda s: s["engine"]["preferences"]["seed:tea"].update(
             key="seed:coffee"))
    case("habit-strength-inf",
         lambda s: s["engine"]["habits"]["curious_question"].update(
             strength=float("inf")))
    case("habit-strength-bool",
         lambda s: s["engine"]["habits"]["curious_question"].update(
             strength=True))
    case("formed-strength-above-cap",
         lambda s: s["engine"]["habits"]["formed:curiosity:explore"]
         .update(strength=0.71))
    case("habit-last-used-bad-sentinel",
         lambda s: s["engine"]["habits"]["curious_question"].update(
             last_used_tick=-9999))
    case("habit-last-used-future",
         lambda s: s["engine"]["habits"]["curious_question"].update(
             last_used_tick=201))
    case("habit-last-used-bool",
         lambda s: s["engine"]["habits"]["curious_question"].update(
             last_used_tick=True))
    case("claim-confidence-nan",
         lambda s: s["engine"]["narrative"]["pattern:music"].update(
             confidence=float("nan")))
    case("claim-confidence-out-of-range",
         lambda s: s["engine"]["narrative"]["pattern:music"].update(
             confidence=1.5))
    case("claim-updated-future",
         lambda s: s["engine"]["narrative"]["pattern:music"].update(
             updated_tick=201))
    case("claim-updated-bool",
         lambda s: s["engine"]["narrative"]["pattern:music"].update(
             updated_tick=False))
    case("nonfinite-unread-field",
         lambda s: s["engine"].update(junk=float("inf")))
    case("absurd-int-unread-field",
         lambda s: s["engine"].update(junk=10 ** 40))
    return cases


def test_malformed_state_raises_value_error():
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed"):
            _rep(state)


def test_malformed_tracker_raises_value_error():
    with pytest.raises(ValueError, match="malformed"):
        development_report(_state(), None)
    with pytest.raises(ValueError, match="malformed"):
        development_report(_state(), object())


# -- CLI tests (synthetic stores via the conftest fixture) --------------------

def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_cli_fresh_store_report():
    """cmd_init store: tick 0, seed records in era 4, gaps present,
    nothing minted."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rc, out = _run(cli.cmd_development, argparse.Namespace())
    assert rc == 0, out
    assert "development (tick 0, 6 records) — read-only" in out, out
    assert "era 1 (empty range — no ticks): 0 records" in out, out
    assert "era 4 (ticks 0–0): 6 records" in out, out
    assert "learned preferences: none — 0 total" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_read_only_sweep_and_determinism():
    """Payload content + every file byte-identical; no .tmp shadow;
    two runs byte-identical."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent

    def snapshot():
        # Every file byte-identical except mind.db itself: subject
        # construction rewrites the payload row with identical
        # content (SQLite header counters move), so the store is
        # scoped to payload content per the CLI-construction
        # genome item, asserted separately below.
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}

    def payload():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    before_files, before_payload = snapshot(), payload()
    rc1, out1 = _run(cli.cmd_development, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_development, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert out1 == out2, "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_zero_stdout():
    """Missing section / malformed entry / duplicate payload key:
    ValueError, zero stdout, refused before subject construction."""
    for mutate in (
            lambda p: p["engine"].pop("preferences"),
            lambda p: p["workspace"].pop("records"),
            lambda p: p["engine"].pop("narrative"),
            lambda p: next(iter(
                p["engine"]["preferences"].values())).pop("learned"),
            lambda p: p["workspace"]["records"][0].pop("source"),
    ):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        _corrupt_payload(mutate)
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(
                ValueError, match="malformed"):
            cli.cmd_development(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
    # Duplicate keys in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(
            ValueError, match="malformed"):
        cli.cmd_development(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()
    # Non-finite overflow literal in an unread field.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (payload[:-1] + ', "junk": 1e999}',))
        db.commit()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(
            ValueError, match="malformed|non-finite"):
        cli.cmd_development(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()


def test_cli_salience_sidecar_absent_and_writer_shape_accepted():
    """Absent salience sidecar is the defined fresh-store state
    (report runs, nothing minted); a sidecar written by
    SalienceTracker itself is accepted as-is."""
    from calibos_mind.salience import SalienceTracker
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.SALIENCE).unlink(missing_ok=True)
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rc, out = _run(cli.cmd_development, argparse.Namespace())
    assert rc == 0, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "absent-sidecar report minted a file!"
    # Writer-produced shape: tracker API + save, then report.
    tracker = SalienceTracker(cli.SALIENCE)
    tracker.note_recall("some-record", 0, 0)
    tracker.add_importance("some-record", 0, 0.5)
    tracker.note_unengaged("other-record", 0)
    tracker.save()
    validate_salience_sidecar(cli.SALIENCE)  # must not raise
    rc, out = _run(cli.cmd_development, argparse.Namespace())
    assert rc == 0, out


def test_cli_corrupt_salience_sidecar_zero_stdout_no_writes():
    """Present-but-corrupt/wrong-shape salience sidecar: the
    tracker loader would silently default it to empty and print
    an R measured from defaulted state — refused instead,
    ValueError, zero stdout, every file byte-identical."""
    corrupt = (
        "not json {{{",
        '{"weights": "corrupt"}',
        '["a", "list"]',
        "null",
        "{}",
        '{"records": "corrupt"}',
        '{"records": {"r1": "corrupt"}}',
        '{"records": {"r1": {"created": 0, "recalls": [],'
        ' "unengaged": 0}}}',
        '{"records": {"r1": {"created": 0, "recalls": [null],'
        ' "importance": 0.0, "unengaged": 0}}}',
        '{"records": {"r1": {"created": 0, "recalls": [true],'
        ' "importance": 0.0, "unengaged": 0}}}',
        '{"records": {"r1": {"created": 0, "recalls": [],'
        ' "importance": "heavy", "unengaged": 0}}}',
        '{"records": {"r1": {"created": 0, "recalls": [],'
        ' "importance": 1e999, "unengaged": 0}}}',
        '{"records": {}, "records": {}}',
    )
    for raw in corrupt:
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        Path(cli.SALIENCE).write_text(raw, encoding="utf-8")
        root = Path(cli.DB).parent
        before = {str(p.relative_to(root)): p.read_bytes()
                  for p in sorted(root.rglob("*")) if p.is_file()}
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(
                ValueError, match="malformed salience"):
            cli.cmd_development(argparse.Namespace())
        assert buf.getvalue() == "", (raw, buf.getvalue())
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, raw


def test_cli_dream_tick_isolation():
    """Dream freezes tick: parameter-like and gap sections
    byte-identical across a dream tick; the record total tracks
    the live store exactly (dream-derived records may mint)."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_development, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_development, argparse.Namespace())
    assert rc2 == 0, out2
    assert "development (tick 0," in out1
    assert "development (tick 0," in out2
    n_after = len(cli._subject().inspect()["workspace"]["records"])
    assert f"development (tick 0, {n_after} records)" in out2, out2
    stable = ("learned preferences:", "authored preferences:",
              "formed habits:", "authored habits:",
              "narrative claims:")
    for marker in stable:
        line1 = [ln for ln in out1.splitlines() if marker in ln]
        line2 = [ln for ln in out2.splitlines() if marker in ln]
        assert line1 == line2, (marker, out1, out2)
    gaps1 = out1[out1.index("  gaps"):]
    gaps2 = out2[out2.index("  gaps"):]
    assert gaps1 == gaps2, (gaps1, gaps2)
    rc3, out3 = _run(cli.cmd_development, argparse.Namespace())
    assert rc3 == 0 and out3 == out2


def test_report_repeatable_and_order_independent():
    rep1 = _rep()
    state = _state()
    state["workspace"]["records"] = list(
        reversed(state["workspace"]["records"]))
    state["engine"]["preferences"] = dict(reversed(
        list(state["engine"]["preferences"].items())))
    state["engine"]["habits"] = dict(reversed(
        list(state["engine"]["habits"].items())))
    rep2 = _rep(state)
    assert rep1 == rep2
    assert format_development_report(rep1) == \
        format_development_report(rep2)


def test_help_lists_development(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "development" in capsys.readouterr().out


def test_no_shadowing_cmd_development():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_development(") == 1
    assert src.count('add_parser("development"') == 1


def test_salience_sidecar_writer_impossible_entries_refused():
    """Critic round 2 (2026-12-25): entry state the tracker writer
    cannot produce — future created/recall ticks vs the store
    tick, duplicate recalls, negative/absurd
    importance, absurd unengaged, and a due_tick-shaped huge-int
    extra field (the payload tree's exemption must not leak into
    the sidecar) — raises ValueError; writer-plausible values at
    the accumulation bound are accepted."""
    from calibos_mind.development import MAX_SALIENCE_ACCUMULATION
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0

    def entry(**kw):
        e = {"created": 0, "recalls": [], "importance": 0.0,
             "unengaged": 0}
        e.update(kw)
        return {"records": {"r1": e}}

    corrupt = (
        entry(created=1),                       # future vs tick 0
        entry(recalls=[1]),                     # future recall
        entry(recalls=[0, 0]),                  # duplicates
        entry(importance=-0.5),
        entry(importance=1e308),
        entry(unengaged=2 ** 62),
        {"continuity": {"commitments": {"c1": {"due_tick": 2 ** 70}}},
         "records": {}},
    )
    for data in corrupt:
        Path(cli.SALIENCE).write_text(json.dumps(data),
                                      encoding="utf-8")
        with pytest.raises(ValueError):
            validate_salience_sidecar(cli.SALIENCE, 0)
    # At the bound is writer-plausible and accepted.
    Path(cli.SALIENCE).write_text(json.dumps(entry(
        importance=float(MAX_SALIENCE_ACCUMULATION),
        unengaged=MAX_SALIENCE_ACCUMULATION)), encoding="utf-8")
    validate_salience_sidecar(cli.SALIENCE, 0)  # must not raise
    # Recall < created is writer-produced live state (1 of 2221
    # live entries, recall 39 < created 45; design-lead live
    # verification 2026-12-25) and must be accepted, not refused.
    Path(cli.SALIENCE).write_text(
        json.dumps(entry(created=5, recalls=[3])), encoding="utf-8")
    validate_salience_sidecar(cli.SALIENCE, 10)  # must not raise
