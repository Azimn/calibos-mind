"""Critic tests for the culture audit (Domain 34), written cold
from the spec at goals/calibos-autonomous-mind-operation/
hidden_files/culture-spec-2027-01-01.md against the builder diff.

Every objection is a test here. Synthetic /tmp stores only via
the conftest autouse redirect; never the live store, never run
outside pytest.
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
from calibos_mind.culture import (
    culture_report,
    format_culture_report,
    validate_raw_payload,
)
from calibos_mind.development import development_report
from calibos_mind.environment import environment_report
from calibos_mind.motivation import NEEDS
from calibos_mind.prospection import _read_deferrals

ZXQ = "ZXQCRITICPRIVATE"


def _record(rid="r0", tick=100):
    return {"id": rid, "tick": tick, "source": "thought",
            "first_person": f"{ZXQ} record text.",
            "generated_by": "cognition", "concepts": ["garden"]}


def _pref(key, learned, tick=100):
    return {"key": key, "target": key.split(":")[-1],
            "valence": 0.5, "confidence": 0.5,
            "learned": learned, "updated_tick": tick}


def _claim(tag, confidence, tick):
    return {"key": f"pattern:{tag}",
            "proposition": f"{ZXQ} claim {tag}.",
            "confidence": confidence, "valence": 0.3,
            "evidence_memory_ids": ["m1"], "updated_tick": tick}


def _state(tick=200, narrative=None, preferences=None,
           relationships=None, associations=None):
    return {
        "config": {"activation_threshold": 0.8, "inner_ear": True},
        "workspace": {"records": [_record()], "sequence": 7},
        "continuity": {"commitments": {}, "expectations": {}},
        "engine": {
            "tick": tick,
            "needs": {need: 0.5 for need in NEEDS},
            "habits": {},
            "location": "garden",
            "present_others": [],
            "sensorium": {"light": 0.5, "noise": 0.2,
                          "temperature": 0.55, "novelty": 0.15,
                          "social_presence": 0.0,
                          "clutter": 0.15},
            "concerns": {},
            "unresolved": [],
            "narrative": ({"pattern:a": _claim("a", 0.8, 190)}
                          if narrative is None else narrative),
            "preferences": (
                {"learned:tea": _pref("learned:tea", True, 190),
                 "quiet": _pref("quiet", False, 10)}
                if preferences is None else preferences),
            "relationships": (
                {"alice": {"familiarity": 0.055,
                           "last_contact_tick": 190}}
                if relationships is None else relationships),
            "associations": (
                [{"left": "tea", "right": "garden",
                  "strength": 0.8, "last_used_tick": 190}]
                if associations is None else associations),
        },
    }


def _bucket(gate):
    return {"gate": gate, "revisit_window": [4, 24],
            "escalation_threshold": 3, "escalation_step": 0.1,
            "forgotten_penalty": 0.05,
            "forgotten_penalty_cap": 0.25, "forgotten": 0}


def _item(pid, bucket, status, deferred=10):
    return {"prompt_id": pid, "bucket": bucket,
            "text": f"{ZXQ} deferred", "urgency": "low",
            "defer_count": 1, "priority": 0.5,
            "revisit_tick": deferred + 5, "status": status,
            "deferred_tick": deferred, "reminder_id": None,
            "history": [{"tick": deferred, "action": "deferred"}]}


def _write_deferrals(path, buckets, items=None, releases=None,
                     decisions=None):
    data = {"buckets": buckets, "items": items or {},
            "releases": releases or [],
            "decisions": decisions or []}
    Path(path).write_text(json.dumps(data), encoding="utf-8")
    return path


def _bad_state(mutate):
    state = _state()
    mutate(state)
    with pytest.raises(ValueError) as exc:
        culture_report(state)
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None


# -- non-string keys at every map level (spec fitness clause) ----

_NON_STRING_MUTATORS = {
    "top": lambda s: s.update({1: {}}),
    "config": lambda s: s["config"].update({1: True}),
    "workspace": lambda s: s["workspace"].update({1: []}),
    "engine": lambda s: s["engine"].update({1: {}}),
    "needs": lambda s: s["engine"]["needs"].update({1: 0.5}),
    "habits": lambda s: s["engine"]["habits"].update({1: {}}),
    "narrative": lambda s: s["engine"]["narrative"].update(
        {1: _claim("x", 0.8, 10)}),
    "claim-inner": lambda s: s["engine"]["narrative"][
        "pattern:a"].update({1: ZXQ}),
    "preferences": lambda s: s["engine"]["preferences"].update(
        {1: _pref("x", False)}),
    "preference-inner": lambda s: s["engine"]["preferences"][
        "quiet"].update({1: ZXQ}),
    "association-inner": lambda s: s["engine"][
        "associations"][0].update({1: ZXQ}),
    "relationships": lambda s: s["engine"][
        "relationships"].update(
        {1: {"familiarity": 0.1, "last_contact_tick": 1}}),
    "relationship-inner": lambda s: s["engine"][
        "relationships"]["alice"].update({1: ZXQ}),
    "record-inner": lambda s: s["workspace"][
        "records"][0].update({1: ZXQ}),
}


@pytest.mark.parametrize("level", sorted(_NON_STRING_MUTATORS))
def test_non_string_keys_every_level(level):
    # Spec: malformed (..., non-string keys) -> ValueError.
    _bad_state(_NON_STRING_MUTATORS[level])


# -- exactness the builder seed did not cover --------------------

def test_signed_zero_collapses_everywhere(tmp_path):
    rep = culture_report(
        _state(
            narrative={"pattern:a": _claim("a", -0.0, 200),
                       "pattern:b": _claim("b", 0.0, 200)},
            relationships={
                "a": {"familiarity": -0.0, "last_contact_tick": 200},
                "b": {"familiarity": 0.0, "last_contact_tick": 200}},
            associations=[
                {"left": "a", "right": "b", "strength": -0.0,
                 "last_used_tick": 200},
                {"left": "c", "right": "d", "strength": 0.0,
                 "last_used_tick": 200}]),
        deferrals_path=_write_deferrals(
            tmp_path / "d.json",
            {"work": _bucket(-0.0), "personal": _bucket(0.0)}))
    assert rep["local_categories"]["gate_values"] == [0.0]
    assert rep["interpretive_history"]["confidence_values"] == [0.0]
    assert rep["association_web"]["strength_values"] == [0.0]
    assert rep["association_web"]["max_strength"] == 0.0
    assert repr(rep["association_web"]["max_strength"]) == "0.0"
    partner = rep["partner_differentiation"]
    assert partner["classification"] == "identical-template"
    assert partner["familiarity_values"] == [0.0]
    assert "-0.0" not in format_culture_report(rep)


def test_tick_zero_distance_boundaries():
    rep = culture_report(_state(
        narrative={"pattern:a": _claim("a", 0.8, 200)},
        preferences={"learned:tea": _pref("learned:tea", True, 200)}))
    assert rep["interpretive_history"]["classification"] == "active"
    assert rep["interpretive_history"][
        "ticks_since_most_recent"] == 0
    assert rep["preference_recency"]["classification"] == "recent"
    assert rep["preference_recency"][
        "ticks_since_most_recent_learned"] == 0


def test_large_tick_and_negative_large_familiarity():
    tick = 2 ** 62
    rep = culture_report(_state(
        tick=tick,
        narrative={"pattern:a": _claim("a", 0.8, tick - 100)},
        preferences={},
        relationships={
            "a": {"familiarity": -(2 ** 60),
                  "last_contact_tick": tick},
            "b": {"familiarity": -(2 ** 60) - 1,
                  "last_contact_tick": tick}},
        associations=[]))
    assert rep["interpretive_history"]["classification"] == "active"
    assert rep["interpretive_history"][
        "ticks_since_most_recent"] == 100
    partner = rep["partner_differentiation"]
    assert partner["classification"] == "differentiated"
    assert partner["familiarity_values"] == [-(2 ** 60) - 1,
                                             -(2 ** 60)]


def test_empty_endpoint_association_counted():
    # Writer-possible per environment.py: an empty event tag mints
    # Association("", tag, ...). Must count, not reject.
    rep = culture_report(_state(associations=[
        {"left": "", "right": "garden", "strength": 0.25,
         "last_used_tick": 10}]))
    assert rep["association_web"]["total"] == 1
    assert rep["association_web"]["classification"] == "present"


def test_input_state_and_sidecars_immutable(tmp_path):
    deferrals = _write_deferrals(
        tmp_path / "d.json",
        {"work": _bucket(0.55), f"{ZXQ}-custom": _bucket(0.6)},
        items={"p1": _item("p1", "work", "deferred")})
    anchors = tmp_path / "a.json"
    anchors.write_text(json.dumps(
        {"anchors": {}, "milestones": []}), encoding="utf-8")
    state = _state()
    frozen = copy.deepcopy(state)
    before = (deferrals.read_bytes(), anchors.read_bytes())
    rep = culture_report(state, deferrals_path=deferrals,
                         social_anchors_path=anchors)
    format_culture_report(rep)
    assert state == frozen
    assert (deferrals.read_bytes(), anchors.read_bytes()) == before
    assert ZXQ not in repr(rep)


def test_equal_variant_holder_swap_deterministic(tmp_path):
    def text(work_gate, personal_gate, fam_a, fam_b):
        path = _write_deferrals(
            tmp_path / "d.json",
            {"work": _bucket(work_gate),
             "personal": _bucket(personal_gate)})
        rep = culture_report(
            _state(relationships={
                "a": {"familiarity": fam_a, "last_contact_tick": 1},
                "b": {"familiarity": fam_b, "last_contact_tick": 1}}),
            deferrals_path=path)
        return format_culture_report(rep)

    assert text(1, 1.0, 1, 1.0) == text(1.0, 1, 1.0, 1)


def test_summary_counts_absent_and_none_states(tmp_path):
    rep = culture_report(_state(
        narrative={}, preferences={}, relationships={},
        associations=[]))
    summary = rep["summary"]
    assert summary["categories_by_classification"]["absent"] == 1
    assert summary["claims_by_classification"]["none"] == 1
    assert summary["associations_by_classification"][
        "absent-measured"] == 1
    assert summary["partner_by_classification"]["none"] == 1
    assert summary["preference_by_classification"]["no-learned"] == 1
    for counts in summary.values():
        if isinstance(counts, dict) and counts and all(
                isinstance(v, int) for v in counts.values()):
            assert sum(counts.values()) == 1


def test_agreement_empty_states_and_prospection(tmp_path):
    state = _state(narrative={}, preferences={}, relationships={},
                   associations=[])
    rep = culture_report(state)
    env = environment_report(state)
    assert rep["association_web"]["max_strength"] is None
    assert env["associations"]["max_strength"] is None

    class _Tracker:
        def activation(self, rid, created, now, unresolved=False):
            return 1.0
    dev = development_report(state, _Tracker())
    assert rep["interpretive_history"]["total"] == \
        dev["claims"]["count"] == 0
    assert rep["preference_recency"][
        "most_recent_learned_updated_tick"] == \
        dev["preferences"]["learned_max_updated_tick"]

    path = _write_deferrals(
        tmp_path / "d.json",
        {"work": _bucket(0.55), "personal": _bucket(0.7)},
        items={"p1": _item("p1", "work", "deferred"),
               "p2": _item("p2", "personal", "overdue"),
               "p3": _item("p3", "work", "answered")})
    rep = culture_report(_state(), deferrals_path=path)
    base = _read_deferrals(path, 200)
    assert rep["local_categories"]["open_items"] == \
        base["open_items"] == 2
    assert rep["local_categories"]["total"] == base["buckets"] == 2


# -- malformed channels, shapes the builder seed skipped ---------

def test_malformed_channel_shapes():
    _bad_state(lambda s: s["engine"]["narrative"][
        "pattern:a"].update(confidence=1.5))
    _bad_state(lambda s: s["engine"]["narrative"][
        "pattern:a"].update(confidence=-0.1))
    _bad_state(lambda s: s["engine"]["preferences"][
        "learned:tea"].update(learned=1))
    _bad_state(lambda s: s["engine"]["preferences"][
        "learned:tea"].update(learned="yes"))
    _bad_state(lambda s: s["engine"]["relationships"][
        "alice"].update(familiarity=ZXQ))
    _bad_state(lambda s: s["engine"]["relationships"][
        "alice"].update(last_contact_tick=True))
    _bad_state(lambda s: s["engine"]["needs"].update(
        {NEEDS[0]: True}))
    _bad_state(lambda s: s["engine"].update(
        associations=[ZXQ]))
    _bad_state(lambda s: s["engine"].update(
        narrative={"pattern:a": ZXQ}))
    _bad_state(lambda s: s["engine"].update(
        preferences={"quiet": [ZXQ]}))
    _bad_state(lambda s: s["engine"].update(
        relationships={"alice": ZXQ}))


def test_malformed_deferral_shapes(tmp_path):
    path = tmp_path / "d.json"

    def bad(buckets, items=None, releases=None, decisions=None):
        _write_deferrals(path, buckets, items, releases, decisions)
        with pytest.raises(ValueError) as exc:
            culture_report(_state(), deferrals_path=path)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None

    bad({"": _bucket(0.5)})
    bad({"   ": _bucket(0.5)})
    bad({f"{ZXQ}-b": _bucket(1.5)})
    bad({f"{ZXQ}-b": _bucket(-0.1)})
    bad({"work": dict(_bucket(0.55), revisit_window=[True, 24])})
    bad({"work": _bucket(0.55)},
        items={"p1": _item("p1", "work", "mystery-status")})
    bad({"work": _bucket(0.55)},
        releases=[{"prompt_id": "p1", "bucket": f"{ZXQ}-b",
                   "tick": 201, "reason": ZXQ,
                   "reminder_id": None}])
    bad({"work": _bucket(0.55)},
        decisions=[{"tick": 10, "action": "explode",
                    "bucket": f"{ZXQ}-b", "detail": ZXQ,
                    "reason": ZXQ}])


def test_malformed_anchor_shapes(tmp_path):
    path = tmp_path / "a.json"

    def bad(data):
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ValueError) as exc:
            culture_report(_state(), social_anchors_path=path)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None

    bad({"anchors": {f"{ZXQ}-p": [ZXQ]}, "milestones": []})
    bad({"anchors": {f"{ZXQ}-p": ZXQ}, "milestones": []})
    bad({"anchors": {}, "milestones": [ZXQ]})
    bad({"anchors": {f"{ZXQ}-p": {
        "display_name": "Person", "instances": "i1"}},
        "milestones": []})
    bad({"anchors": {f"{ZXQ}-p": {
        "display_name": "Person", "instances": ["i1"],
        "contacts": [True], "total_contacts": 1,
        "last_contact_tick": 1}}, "milestones": []})
    bad({"anchors": {f"{ZXQ}-p": {
        "display_name": "Person", "instances": ["i1"],
        "depth_history": [[ZXQ]]}}, "milestones": []})
    bad({"anchors": {f"{ZXQ}-p": {
        "display_name": "Person", "instances": ["i1"],
        "seed": [ZXQ]}}, "milestones": []})
    # Milestone naming a person who is not an anchor.
    bad({"anchors": {}, "milestones": [{
        "tick": 10, "kind": "first-contact",
        "person_id": f"{ZXQ}-ghost", "text": ZXQ}]})
    # Empty anchor key.
    bad({"anchors": {"": {"display_name": "P",
                          "instances": ["i1"]}},
         "milestones": []})


def test_anchor_legacy_shape_accepted(tmp_path):
    # Writer-accepted legacy state must not be re-rejected
    # (revert signal: validator rejecting writer-produced state).
    path = tmp_path / "a.json"
    path.write_text(json.dumps({
        "anchors": {f"{ZXQ}-p": {
            "display_name": f"{ZXQ} Person",
            "instances": ["i1"], "legacy_extra": "kept"}},
        "milestones": []}), encoding="utf-8")
    rep = culture_report(_state(), social_anchors_path=path)
    assert rep["partner_differentiation"]["social_anchors"] == {
        "present": True, "people_count": 1}
    assert ZXQ not in format_culture_report(rep)


def test_sidecar_symlink_states(tmp_path):
    target = _write_deferrals(tmp_path / "real.json",
                              {"work": _bucket(0.55)})
    link = tmp_path / "link.json"
    link.symlink_to(target)
    rep = culture_report(_state(), deferrals_path=link)
    assert rep["local_categories"]["classification"] == \
        "default-only"

    dangling = tmp_path / "dangling.json"
    dangling.symlink_to(tmp_path / "missing.json")
    rep = culture_report(_state(), deferrals_path=dangling)
    assert rep["local_categories"]["classification"] == "absent"
    assert rep["local_categories"]["total"] is None

    loop = tmp_path / "loop.json"
    loop.symlink_to(loop)
    with pytest.raises(ValueError):
        culture_report(_state(), deferrals_path=loop)


def test_validate_raw_payload_private_writer_section():
    # Unread writer sections: private text in a wrong-typed field
    # must not reach the error (spec: incl. errors).
    for mutate in (
            lambda p: p.update(attention=[f"{ZXQ} cue"]),
            lambda p: p["engine"].update(
                current_experience=[ZXQ]),
            lambda p: p.update(last_clock=[ZXQ])):
        payload = _state()
        # _state lacks writer sections; the writer-section check
        # fires first either way — the point is the message.
        mutate(payload)
        with pytest.raises(ValueError) as exc:
            validate_raw_payload(payload)
        assert ZXQ not in str(exc.value)


# -- CLI: seeded payload exactness, dream, reseed, malformed -----

def _run_culture():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_culture(argparse.Namespace())
    return rc, buf.getvalue()


def _seed_payload_sections(relationships=None):
    """Fresh store, then seed the four store channels in the raw
    payload with exact values."""
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        tick = payload["engine"]["tick"]
        payload["engine"]["narrative"] = {
            "pattern:a": _claim("a", 0.5, tick)}
        payload["engine"]["preferences"] = {
            "learned:tea": _pref("learned:tea", True, tick)}
        payload["engine"]["relationships"] = (
            {"a": {"person_id": "a", "familiarity": 0.055,
                   "last_contact_tick": tick},
             "b": {"person_id": "b",
                   "familiarity": 0.0550000001,
                   "last_contact_tick": tick}}
            if relationships is None else relationships)
        payload["engine"]["associations"] = [
            {"left": "tea", "right": "garden", "strength": 0.8,
             "last_used_tick": tick}]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    return tick


def test_cli_seeded_payload_exact():
    tick = _seed_payload_sections()
    rc, out = _run_culture()
    assert rc == 0, out
    # Loader/inspect must preserve exact familiarity values:
    # 0.055 and 0.0550000001 are distinct, never rounded into an
    # identical template.
    assert "partner/context differentiation [differentiated]" in out
    assert "distinct familiarity values: 2 " \
        "(0.055, 0.0550000001)" in out, out
    assert "interpretive history [active]: 1 narrative claims, " \
        "1 at floor" in out, out
    assert "association web [present]: 1 associations; " \
        "max strength 0.8" in out, out
    assert "preference recency [recent]: 1 learned" in out, out
    assert ZXQ not in out


def test_cli_large_int_familiarity_never_collapses():
    # 2**60 vs 2**60+1 differentiated exact, pure (builder test)
    # and through the CLI loader/inspect path: never silently
    # collapse to identical-template via float().
    tick = _seed_payload_sections(relationships={
        "a": {"person_id": "a", "familiarity": 2 ** 60,
              "last_contact_tick": 0},
        "b": {"person_id": "b", "familiarity": 2 ** 60 + 1,
              "last_contact_tick": 0}})
    rc, out = _run_culture()
    assert rc == 0, out
    assert "identical-template" not in out.split(
        "partner/context differentiation")[1].split("\n")[0], out
    assert f"({2 ** 60}, {2 ** 60 + 1})" in out, out


def test_cli_dream_isolation_seeded():
    _seed_payload_sections()
    _write_deferrals(cli.DEFERRALS, {"work": _bucket(0.55)})
    Path(cli.SOCIAL_ANCHORS).write_text(
        json.dumps({"anchors": {}, "milestones": []}),
        encoding="utf-8")
    rc1, out1 = _run_culture()
    assert rc1 == 0, out1
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_dream(argparse.Namespace(ticks=1)) == 0
    rc2, out2 = _run_culture()
    assert rc2 == 0, out2
    assert out1 == out2


def test_cli_fresh_absent_sidecars_and_reseed_reset():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    rc, out = _run_culture()
    assert rc == 0, out
    assert "local categories [absent]" in out, out
    assert "social-anchor people: undefined-as-absent" in out, out

    # Seed both sidecars, reseed: stale categories/anchors must
    # not attach to the fresh incarnation (genome).
    _write_deferrals(cli.DEFERRALS,
                     {f"{ZXQ}-custom": _bucket(0.6)})
    Path(cli.SOCIAL_ANCHORS).write_text(json.dumps({
        "anchors": {f"{ZXQ}-p": {"display_name": "P",
                                 "instances": ["i1"]}},
        "milestones": []}), encoding="utf-8")
    rc, out = _run_culture()
    assert "local categories [extended]" in out, out
    assert "social-anchor people: 1 (measured)" in out, out
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    rc, out = _run_culture()
    assert rc == 0, out
    assert "local categories [absent]" in out, out
    assert "social-anchor people: undefined-as-absent" in out, out
    assert ZXQ not in out


def test_cli_malformed_more_zero_stdout():
    def refused():
        buf = io.StringIO()
        with redirect_stdout(buf), \
                pytest.raises(ValueError) as exc:
            cli.cmd_culture(argparse.Namespace())
        assert buf.getvalue() == ""
        assert ZXQ not in str(exc.value)

    # 1e999 parses to inf without tripping parse_constant; the
    # whole-tree check must still refuse, in an unread field.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        raw = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
        payload = json.loads(raw)
        payload["unread"] = 0
        raw = json.dumps(payload).replace(
            '"unread": 0', f'"unread": 1e999, "{ZXQ}": 1')
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (raw,))
        db.commit()
    refused()

    # Deeply nested payload: ValueError, never RecursionError.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    deep = '{"a": ' * 5000 + "1" + "}" * 5000
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (deep,))
        db.commit()
    refused()

    # Valid top level, malformed anchor record carrying private
    # text: zero stdout, name withheld.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.SOCIAL_ANCHORS).write_text(json.dumps({
        "anchors": {f"{ZXQ}-p": {"display_name": [ZXQ],
                                 "instances": ["i1"]}},
        "milestones": []}), encoding="utf-8")
    refused()

    # Duplicate key inside a sidecar bucket name position.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.DEFERRALS).write_text(
        '{"buckets": {"%s": {}, "%s": {}}, "items": {}, '
        '"releases": [], "decisions": []}' % (ZXQ, ZXQ),
        encoding="utf-8")
    refused()


def test_cli_culture_help_and_no_extra_args(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["culture", "--help"])
    assert exc.value.code == 0
    assert "culture" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        cli.main(["culture", "extra"])
    assert exc.value.code != 0


@pytest.mark.parametrize("section", ["narrative", "preferences",
                                     "relationships",
                                     "associations"])
def test_cli_seed_one_section_loads(section):
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        tick = payload["engine"]["tick"]
        seeds = {
            "narrative": {"pattern:a": _claim("a", 0.5, tick)},
            "preferences": {
                "learned:tea": _pref("learned:tea", True, tick)},
            "relationships": {
                "a": {"person_id": "a", "familiarity": 0.055,
                      "last_contact_tick": tick}},
            "associations": [
                {"left": "tea", "right": "garden",
                 "strength": 0.8, "last_used_tick": tick}],
        }
        payload["engine"][section] = seeds[section]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    rc, out = _run_culture()
    assert rc == 0, out
