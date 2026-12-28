"""Critic round 1 for `mind idiosyncrasy` (Domain 29).

Brief = spec + diff only. Every objection is a failing test;
the rest are probes whose passing is genome evidence.
Synthetic /tmp stores only via conftest; live store untouched.
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.idiosyncrasy import (
    format_idiosyncrasy_report,
    idiosyncrasy_report,
)


def _habit(key, trigger, action, strength, last_used=-10000):
    return {"key": key, "trigger": trigger, "action": action,
            "strength": strength, "cooldown": 0,
            "last_used_tick": last_used}


def _pref(key, target, valence, confidence, learned, updated=0):
    return {"key": key, "target": target, "valence": valence,
            "confidence": confidence, "learned": learned,
            "updated_tick": updated}


def _claim(key, confidence, updated=0, proposition="ZXQSECRET claim."):
    return {"key": key, "proposition": proposition,
            "confidence": confidence, "valence": 0.2,
            "evidence_memory_ids": ["m1"], "updated_tick": updated}


def _empty(tick=0):
    return {
        "engine": {"tick": tick, "habits": {}, "preferences": {},
                   "narrative": {}, "relationships": {},
                   "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": []},
        "trace": [],
    }


def _drift(tmp_path, lifetime, window_counts, window_start=0):
    actions = []
    for action in sorted(window_counts):
        actions.extend([action] * window_counts[action])
    window = [[window_start + i, a] for i, a in enumerate(actions)]
    path = tmp_path / "personality-drift.json"
    path.write_text(json.dumps(
        {"lifetime": lifetime, "window": window}), encoding="utf-8")
    return path


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- suspected defect 1: classification wording vs measured values ----------

def test_conduct_label_tracks_window_measured_values(tmp_path):
    """Lifetime counts identical (500/500) but the window channel
    values printed in the same report are maximally distinct
    (99/1, drift L1 ~0.98). The report's own definition says
    differentiated = more than one distinct measured value in
    the channel; labelling this identical-template contradicts
    the measured window values unless the lifetime-only basis
    is stated in the text."""
    state = _empty(tick=1000)
    drift = _drift(tmp_path,
                   lifetime={"approach": 500, "explore": 500},
                   window_counts={"approach": 99, "explore": 1},
                   window_start=901)
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["conduct"]["window_counts"] == {
        "approach": 99, "explore": 1}
    assert rep["conduct"]["drift_l1"] == pytest.approx(0.98)
    out = format_idiosyncrasy_report(rep)
    assert (rep["conduct"]["classification"] == "differentiated"
            or "classification over lifetime" in out
            or "classified on lifetime" in out), out


def test_learned_pref_label_tracks_updated_ticks():
    """Identical (valence, confidence) pairs learned at very
    different ticks: updated_tick min/max/since are measured
    values printed in the channel, so identical-template
    contradicts the report's own definition unless the
    pair-only basis is stated. (Formed habits do include
    last-used in their classification pair.)"""
    state = _empty(tick=200)
    state["engine"]["preferences"] = {
        "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                              True, 5),
        "learned:zxqb": _pref("learned:zxqb", "zxqb", 0.4, 0.5,
                              True, 195),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    learned = rep["learned_preferences"]
    assert learned["distinct_pair_count"] == 1
    assert learned["min_updated_tick"] == 5
    assert learned["max_updated_tick"] == 195
    out = format_idiosyncrasy_report(rep)
    assert (learned["classification"] == "differentiated"
            or "classification over" in out), out


# -- suspected defect 2: familiarity representative canonicalization ---------

@pytest.mark.parametrize("pair", [(1, 1.0), (-0.0, 0.0), (2, 2.0)])
def test_familiarity_equal_values_render_canonically(pair):
    """Equal familiarity values held by different (unrendered)
    persons must render identically: swapping which person
    holds 1 vs 1.0 (or -0.0 vs 0.0) changes no channel value,
    count, or classification, so the text must not change.
    Distinct counting collapses them by equality; the rendered
    representative must be canonical, not insertion-chosen."""
    texts = []
    for first, second in (pair, pair[::-1]):
        state = _empty(tick=10)
        state["engine"]["relationships"] = {
            "zxqaaa": {"familiarity": first, "last_contact_tick": 1},
            "zxqbbb": {"familiarity": second, "last_contact_tick": 2},
        }
        rep = idiosyncrasy_report(state, drift_path=None)
        assert rep["relationships"]["distinct_familiarity_count"] == 1
        assert rep["relationships"]["classification"] == \
            "identical-template"
        texts.append(format_idiosyncrasy_report(rep))
    assert texts[0] == texts[1], texts


# -- probes: classification edges ---------------------------------------------

def test_floor_boundaries():
    state = _empty(tick=10)
    for conf, at_floor in ((0.499, 1), (0.501, 1), (0.5, 1),
                           (0.4989, 0), (0.5011, 0)):
        state["engine"]["narrative"] = {
            "pattern:x": _claim("pattern:x", conf, 2)}
        rep = idiosyncrasy_report(state, drift_path=None)
        assert rep["narrative_claims"]["at_floor"] == at_floor, conf
        assert rep["narrative_claims"]["classification"] == (
            "at-floor" if at_floor else "single"), conf
    # No claims is none, never at-floor.
    state["engine"]["narrative"] = {}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["narrative_claims"]["classification"] == "none"


def test_min_window_boundary(tmp_path):
    state = _empty(tick=100)
    drift = _drift(tmp_path, lifetime={"approach": 19},
                   window_counts={"approach": 19})
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["conduct"]["drift_l1"] is None
    assert "insufficient window (19/20)" in \
        format_idiosyncrasy_report(rep)
    drift = _drift(tmp_path,
                   lifetime={"approach": 10, "explore": 10},
                   window_counts={"approach": 10, "explore": 10})
    rep = idiosyncrasy_report(state, drift_path=drift)
    assert rep["conduct"]["drift_l1"] == pytest.approx(0.0)
    # Equal lifetime+window counts: identical-template, top tie.
    assert rep["conduct"]["classification"] == "identical-template"
    assert rep["conduct"]["top_actions"] == ["approach", "explore"]


def test_summary_sums_and_gaps_always(tmp_path):
    states = [_empty(), _empty(tick=10)]
    states[1]["engine"]["narrative"] = {
        "pattern:x": _claim("pattern:x", 0.5, 2)}
    states[1]["engine"]["preferences"] = {
        "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                              True, 10)}
    for state in states:
        rep = idiosyncrasy_report(state, drift_path=tmp_path / "no.json")
        counts = rep["summary"]["by_classification"]
        assert sum(counts.values()) == rep["summary"]["channel_count"] == 7
        out = format_idiosyncrasy_report(rep)
        for gap in ("no comparable agent given different benign",
                    "surface vocabulary is uncontrolled",
                    "not traceable-history differentiation",
                    "learned-preference recency:",
                    "cross-context coherence is unmeasured",
                    "injected oddity would be theater and is refused",
                    "does not prove idiosyncrasy",
                    "not a score of individuality"):
            assert gap in out, gap
    # Recency wording tracks measured value incl. zero.
    out = format_idiosyncrasy_report(
        idiosyncrasy_report(states[1], drift_path=None))
    assert "most recent learned-preference update was 0 ticks ago" in out


def test_private_text_never_in_report_or_dict():
    state = _empty(tick=10)
    state["engine"]["preferences"] = {
        "learned:ZXQSECRETtarget": _pref(
            "learned:ZXQSECRETtarget", "ZXQSECRETtarget",
            0.4, 0.5, True, 3)}
    state["engine"]["narrative"] = {
        "pattern:ZXQSECRETtag": _claim("pattern:ZXQSECRETtag", 0.9, 2)}
    state["engine"]["relationships"] = {
        "ZXQSECRETperson": {"familiarity": 0.5,
                            "last_contact_tick": 1}}
    rep = idiosyncrasy_report(state, drift_path=None)
    out = format_idiosyncrasy_report(rep)
    assert "ZXQSECRET" not in out
    assert "ZXQSECRET" not in repr(rep)


def test_writer_shapes_accepted():
    """Validator must not reject writer-produced state: empty-tag
    learned preference, never-used sentinel, huge commitment
    due_tick (mind intend --due N writer domain)."""
    state = _empty(tick=10)
    state["engine"]["preferences"] = {
        "learned:": _pref("learned:", "", 0.4, 0.5, True, 3)}
    state["engine"]["habits"] = {
        "formed:attachment:approach": _habit(
            "formed:attachment:approach", "attachment", "approach",
            0.7)}
    state["continuity"]["commitments"] = {
        "c1": {"due_tick": 10 ** 40}}
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["learned_preferences"]["count"] == 1
    assert rep["formed_habits"]["never_used_count"] == 1
    assert "-10000" not in format_idiosyncrasy_report(rep)


def test_malformed_more_matrix(tmp_path):
    drift = _drift(tmp_path, lifetime={"approach": 1},
                   window_counts={"approach": 1})

    def base():
        state = _empty(tick=10)
        state["engine"]["habits"] = {
            "formed:attachment:approach": _habit(
                "formed:attachment:approach", "attachment",
                "approach", 0.5, 5)}
        state["engine"]["preferences"] = {
            "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                                  True, 3)}
        state["engine"]["narrative"] = {
            "pattern:x": _claim("pattern:x", 0.8, 2)}
        state["engine"]["relationships"] = {
            "zxqp": {"familiarity": 0.5, "last_contact_tick": 1}}
        return state

    cases = {}

    def case(name, mutate):
        state = base()
        mutate(state)
        cases[name] = state

    case("claim-confidence-bool",
         lambda s: s["engine"]["narrative"]["pattern:x"]
         .update(confidence=True))
    case("claim-updated-future",
         lambda s: s["engine"]["narrative"]["pattern:x"]
         .update(updated_tick=11))
    case("pref-confidence-bool",
         lambda s: s["engine"]["preferences"]["learned:zxqa"]
         .update(confidence=False))
    case("pref-learned-int",
         lambda s: s["engine"]["preferences"]["learned:zxqa"]
         .update(learned=1))
    case("habit-cooldown-bool",
         lambda s: s["engine"]["habits"]
         ["formed:attachment:approach"].update(cooldown=True))
    case("habit-strength-bool",
         lambda s: s["engine"]["habits"]
         ["formed:attachment:approach"].update(strength=True))
    case("contact-bool",
         lambda s: s["engine"]["relationships"]["zxqp"]
         .update(last_contact_tick=True))
    case("familiarity-missing",
         lambda s: s["engine"]["relationships"]["zxqp"]
         .pop("familiarity"))
    case("extra-inf-in-relationship",
         lambda s: s["engine"]["relationships"]["zxqp"]
         .update(junk=float("inf")))
    case("extra-nan-in-claim",
         lambda s: s["engine"]["narrative"]["pattern:x"]
         .update(junk=float("nan")))
    case("extra-huge-int-in-pref",
         lambda s: s["engine"]["preferences"]["learned:zxqa"]
         .update(junk=10 ** 40))
    case("relationships-not-dict",
         lambda s: s["engine"].update(relationships=[]))
    case("engine-not-dict", lambda s: s.update(engine=[]))
    case("tick-negative", lambda s: s["engine"].update(tick=-1))
    case("tick-float", lambda s: s["engine"].update(tick=10.0))
    for name, state in cases.items():
        with pytest.raises(ValueError):
            idiosyncrasy_report(state, drift_path=drift)

    # Drift sidecar: bool window tick, nested duplicate key,
    # non-finite nested in window, extra top-level field.
    for raw in (
            '{"lifetime": {"approach": 1}, '
            '"window": [[true, "approach"]]}',
            '{"lifetime": {"approach": 1, "approach": 1}, '
            '"window": [[0, "approach"]]}',
            '{"lifetime": {"approach": 1}, '
            '"window": [[1e999, "approach"]]}',
            '{"lifetime": {}, "window": [], "extra": {}}',
            '{"lifetime": {"approach": 1}, '
            '"window": [[0, "approach", "extra"]]}',
    ):
        path = tmp_path / "personality-drift.json"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            idiosyncrasy_report(base(), drift_path=path)


def test_large_int_distinctness_more():
    state = _empty(tick=10)
    state["engine"]["relationships"] = {
        "zxqa": {"familiarity": -(2 ** 60), "last_contact_tick": 1},
        "zxqb": {"familiarity": 2 ** 60, "last_contact_tick": 1},
        "zxqc": {"familiarity": 2 ** 60 + 1, "last_contact_tick": 1},
    }
    state["engine"]["habits"] = {
        "authored_one": _habit("authored_one", "curiosity",
                               "explore", -(2 ** 60)),
        "authored_two": _habit("authored_two", "attachment",
                               "approach", -(2 ** 60) - 1),
    }
    rep = idiosyncrasy_report(state, drift_path=None)
    assert rep["relationships"]["distinct_familiarity_count"] == 3
    assert rep["relationships"]["familiarity_values"] == [
        -(2 ** 60), 2 ** 60, 2 ** 60 + 1]
    assert rep["authored_habits"]["distinct_strength_count"] == 2


# -- CLI probes ----------------------------------------------------------------

def _snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_cli_nested_duplicate_and_blob_zero_stdout_no_writes():
    for payload in (
            # duplicate key nested inside relationships
            '{"engine": {"tick": 0, "relationships": '
            '{"zxqp": {"familiarity": 0.5}, '
            '"zxqp": {"familiarity": 0.6}}}}',
            "", "null", "[1, 2]", '"a string"', "123",
    ):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        with closing(sqlite3.connect(cli.DB)) as db:
            db.execute("UPDATE subject SET payload=? WHERE id=1",
                       (payload,))
            db.commit()
        root = Path(cli.DB).parent
        before = _snapshot(root)
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_idiosyncrasy(argparse.Namespace())
        assert buf.getvalue() == ""
        assert _snapshot(root) == before
    # Invalid-UTF8 blob payload.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=X'FFFE7B' WHERE id=1")
        db.commit()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_idiosyncrasy(argparse.Namespace())
    assert buf.getvalue() == ""


def test_cli_drift_sidecar_is_directory():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.PERSONALITY_DRIFT).mkdir()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_idiosyncrasy(argparse.Namespace())
    assert buf.getvalue() == ""


def test_cli_seeded_dream_isolation_and_read_only():
    """Seeded channels (not just fresh): dream tick must not move
    the inventory; the report itself writes nothing (payload
    content + every sidecar byte-identical, no .tmp)."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        payload["engine"]["habits"] = {
            "formed:attachment:approach": _habit(
                "formed:attachment:approach", "attachment",
                "approach", 0.7, 0),
            "authored_one": _habit("authored_one", "curiosity",
                                   "explore", 0.64)}
        payload["engine"]["preferences"] = {
            "learned:zxqa": _pref("learned:zxqa", "zxqa", 0.4, 0.5,
                                  True, 0)}
        payload["engine"]["narrative"] = {
            "pattern:x": _claim("pattern:x", 0.5, 0)}
        payload["engine"]["relationships"] = {
            "zxqp": {"person_id": "zxqp", "familiarity": 0.055,
                     "last_contact_tick": 0}}
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    Path(cli.PERSONALITY_DRIFT).write_text(json.dumps(
        {"lifetime": {"approach": 1}, "window": [[0, "approach"]]}),
        encoding="utf-8")
    root = Path(cli.DB).parent

    def payload_content():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    def sidecars():
        return {k: v for k, v in _snapshot(root).items()
                if not k.endswith("mind.db")}

    before_payload, before_sidecars = payload_content(), sidecars()
    rc1, out1 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc1 == 0, out1
    assert "ZXQSECRET" not in out1 and "zxqp" not in out1
    assert payload_content() == before_payload
    assert sidecars() == before_sidecars
    assert not [p for p in root.rglob("*.tmp")]
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_idiosyncrasy, argparse.Namespace())
    assert rc2 == 0, out2
    assert out1 == out2, (out1, out2)
