"""Tests for the selective-removal instrument (calibos_mind/removal_test.py).

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
removal-test-spec-2026-12-02.md (V4 Article 4). Every test runs on
synthetic /tmp stores only — the conftest fixture redirects every cli
store path at a fresh tmp tree, and the instrument itself replays only
on /tmp copies. The live store is never touched.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from calibos_mind import cli
from calibos_mind import removal_test as RT
from conftest import REDIRECTED, _FILENAMES

# -- store builder -------------------------------------------------------------

BOOSTED_TEXTS = [
    "I keep returning to the garden gate because the latch sticks in damp weather.",
    "The hallway light buzzes faintly whenever the heater starts up at night.",
    "I left a chipped mug on the second shelf and reach for it every morning.",
    "The neighbor's dog barks twice at the mail carrier, then settles at once.",
]
FILLER_TEXTS = [
    "A spare key hangs on a hook behind the pantry door, untouched for months.",
    "The library book on the windowsill is overdue by a fortnight already.",
    "Rain drummed on the skylight all afternoon while I sorted old letters.",
    "The kettle whistles a half tone lower than the one it replaced.",
]


def _build_store(n_boosted=4, n_fillers=4):
    """Synthetic store: boosted grown records + zero-recall fillers.

    Returns (target_id, filler_ids). The first boosted record is the
    target: most recalls, most memory links, highest importance. Fillers
    are zero-recall, zero-link, same created tick — the matched-control
    pool. The ~2.6 activation gap between boosted and filler records
    exceeds the flat 0.5 familiarity nudge, so fillers never reach the
    view's 4-slot memory class ceiling while a boosted record is present.
    """
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        for text in BOOSTED_TEXTS[:n_boosted - 1]:
            subject._add("memory", text, concepts=("garden",),
                         generated_by="cognition")
        for text in FILLER_TEXTS[:n_fillers]:
            subject._add("memory", text, concepts=("garden",),
                         generated_by="cognition")
    state = subject.inspect()
    grown = [r for r in state["workspace"]["records"]
             if r["generated_by"] != "cartridge"]
    link_ids = tuple(r["id"] for r in grown[:5])
    with subject._transaction():
        subject._add("memory", BOOSTED_TEXTS[n_boosted - 1],
                     concepts=("garden",), generated_by="cognition",
                     memory_links=link_ids)
    state = subject.inspect()
    grown = [r for r in state["workspace"]["records"]
             if r["generated_by"] != "cartridge"]
    by_text = {r["first_person"]: r for r in grown}
    target = by_text[BOOSTED_TEXTS[n_boosted - 1]]
    tracker = subject.workspace.salience_tracker
    for i, text in enumerate(BOOSTED_TEXTS[:n_boosted]):
        rec = by_text[text]
        tracker.add_importance(rec["id"], rec["tick"], 2.0)
        n_recalls = 3 if rec["id"] == target["id"] else 2
        for k in range(n_recalls):
            tracker.note_recall(rec["id"], rec["tick"], rec["tick"] + 1 + k)
    tracker.save()
    fillers = [by_text[t]["id"] for t in FILLER_TEXTS[:n_fillers]]
    return target["id"], fillers


def _live_file_set():
    root = Path(cli.BASE)
    return {p.relative_to(root) for p in root.rglob("*") if p.is_file()
            and "__pycache__" not in p.parts and p.suffix != ".pyc"}


# -- redirect-set pin ------------------------------------------------------------

def test_redirect_set_mirrors_conftest():
    """The instrument's redirect set must equal the fixture's canonical set.

    A new cli sidecar that conftest covers but removal_test does not would
    replay against a live file; one that removal_test covers but conftest
    does not would copy nothing for it. Both directions fail here.
    """
    assert set(RT.REDIRECTED) == set(REDIRECTED)
    assert RT._FILENAMES == _FILENAMES


# -- selection -------------------------------------------------------------------

def test_default_selection_picks_most_recalled_target_and_matched_control():
    target_id, fillers = _build_store()
    records = RT._load_live_records()
    target, control = RT._resolve_records(records, None, None)
    assert target["id"] == target_id, target
    assert target["recalls"] == 3 and target["n_links"] == 5, target
    assert control["id"] in fillers, control
    assert control["recalls"] == 0 and control["n_links"] == 0, control
    assert control["generated_by"] != "cartridge"


def test_default_target_is_none_on_fresh_store():
    cli.cmd_init(argparse.Namespace(force=False))
    records = RT._load_live_records()
    assert RT._default_target(records) is None


# -- verdicts ----------------------------------------------------------------------

def test_positive_case_mediated_via_view():
    """Removing a heavily-linked, high-recall record changes the view.

    The target is admitted to the baseline view every tick (top of the
    4-slot memory class); archiving it pulls the next-ranked record in.
    Control (a filler, never admitted) changes nothing vs baseline.
    """
    target_id, fillers = _build_store()
    before_hash = RT._tree_hash(cli.BASE)
    before_files = _live_file_set()
    report = RT.run_removal_test(ticks=30)
    assert report["verdict"] == "MEDIATED", report
    assert report["deterministic"] is True
    assert report["target"]["id"] == target_id
    assert report["control"]["id"] in fillers
    assert report["control_vs_baseline"]["identical"] is True
    assert "view" in report["mediation_basis"], report
    assert report["live_tree_unchanged"] is True
    assert RT._tree_hash(cli.BASE) == before_hash
    assert _live_file_set() == before_files  # no sidecar minted


def test_negative_case_not_mediated():
    """Removing an isolated record changes no pre-registered outcome."""
    _target_id, fillers = _build_store()
    report = RT.run_removal_test(target=fillers[0], control=fillers[1],
                                 ticks=30)
    assert report["verdict"] == "NOT-MEDIATED", report
    assert report["deterministic"] is True
    assert report["target_vs_control"]["identical"] is True
    assert report["control_vs_baseline"]["identical"] is True
    assert report["mediation_basis"] == []
    assert report["live_tree_unchanged"] is True


def test_determinism_two_identical_replays_agree():
    """Same synthetic store replayed twice yields identical vectors."""
    _build_store()
    tmpdir = Path(tempfile.mkdtemp(prefix="removal-test-det-"))
    try:
        arms = []
        for name in ("a", "b"):
            root = tmpdir / name
            RT._copy_live_tree(root)
            RT._validate_arm_copy(root)
            arms.append(root)
        va = RT._replay_arm(arms[0], 15)
        vb = RT._replay_arm(arms[1], 15)
        assert va == vb
        assert RT._compare_vectors(va, vb)["identical"] is True
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


# -- fail loud ---------------------------------------------------------------------

@pytest.mark.parametrize("target,control,ticks", [
    ("experience-9999", "experience-8", 30),  # unknown target id
    (None, None, 0),                     # ticks below range
    (None, None, 201),                   # ticks above range
    (None, None, -5),                    # negative ticks
])
def test_fail_loud_before_replay(target, control, ticks):
    _build_store()
    before_hash = RT._tree_hash(cli.BASE)
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=target, control=control, ticks=ticks)
    assert RT._tree_hash(cli.BASE) == before_hash


def test_fail_loud_target_equals_control():
    target_id, fillers = _build_store()
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=target_id, control=target_id, ticks=5)
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=fillers[0], control=fillers[0], ticks=5)


def test_fail_loud_pinned_target_and_control():
    target_id, fillers = _build_store()
    # experience-1 is the cartridge identity root (pinned).
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target="experience-1", control=fillers[0],
                            ticks=5)
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=target_id, control="experience-1",
                            ticks=5)


def test_fail_loud_half_explicit_ids():
    target_id, _fillers = _build_store()
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=target_id, control=None, ticks=5)
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=None, control="experience-9", ticks=5)


def test_fail_loud_unknown_control():
    target_id, _fillers = _build_store()
    with pytest.raises(RT.RemovalTestError):
        RT.run_removal_test(target=target_id, control="experience-9999",
                            ticks=5)


def test_malformed_store_copy_fails_before_replay():
    _build_store()
    tmpdir = Path(tempfile.mkdtemp(prefix="removal-test-malformed-"))
    try:
        root = tmpdir / "arm"
        RT._copy_live_tree(root)
        con = sqlite3.connect(str(root / "mind.db"))
        con.execute("UPDATE subject SET payload = 'not json' WHERE id = 1")
        con.commit()
        con.close()
        with pytest.raises(RT.RemovalTestError):
            RT._validate_arm_copy(root)
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)


# -- fresh / empty store -----------------------------------------------------------

def test_fresh_store_defined_output_no_replay_no_sidecar():
    cli.cmd_init(argparse.Namespace(force=False))
    before_hash = RT._tree_hash(cli.BASE)
    before_files = _live_file_set()
    report = RT.run_removal_test(ticks=10)
    assert report["verdict"] == "NO-VERDICT"
    assert report["target"] is None and report["control"] is None
    assert "no eligible grown record" in report["verdict_reason"]
    assert report["live_tree_unchanged"] is True
    assert RT._tree_hash(cli.BASE) == before_hash
    assert _live_file_set() == before_files


# -- unit: comparison, narrative, habits --------------------------------------------

def test_compare_vectors_spots_each_outcome():
    base = (
        (1, "explore", ("body_change",), ("experience-1",), None, ()),
        (2, "explore", (), ("experience-1",), ("curiosity", "explore"), ()),
    )
    assert RT._compare_vectors(base, base)["identical"] is True
    assert RT._compare_vectors(base, base)["differing_outcomes"] == []
    moved = (
        (1, "self_soothe", ("body_change",), ("experience-1",), None, ()),
        (2, "explore", (), ("experience-2",), None, (("pattern:x", "p", 0.5, 0.1, ()),)),
    )
    cmp = RT._compare_vectors(base, moved)
    assert cmp["identical"] is False
    assert cmp["conduct_seq_diff"] == 1
    assert cmp["view_diff_ticks"] == 1
    assert cmp["habit_diff_ticks"] == 1
    assert cmp["narrative_diff_ticks"] == 1
    assert set(cmp["differing_outcomes"]) == {"conduct", "view", "habits",
                                              "narrative"}


def test_first_difference_names_tick_and_outcome():
    a = ((1, "explore", (), ("e1",), None, ()),)
    b = ((1, "rest", (), ("e1",), None, ()),)
    assert "tick 1" in RT._first_difference(a, b)
    assert "explore" in RT._first_difference(a, b)


def _fake_subject_with_narrative():
    mem_a = SimpleNamespace(id="uuid-aaa", kind="episode", summary="a meal",
                            created_tick=10, strength=0.5,
                            emotional_charge=0.2)
    mem_b = SimpleNamespace(id="uuid-bbb", kind="episode", summary="a meal",
                            created_tick=10, strength=0.5,
                            emotional_charge=0.2)
    claim = SimpleNamespace(key="pattern:food", proposition="Food is safe.",
                            confidence=0.7, valence=0.3,
                            evidence_memory_ids=("uuid-aaa",))
    subject = SimpleNamespace(
        engine=SimpleNamespace(state=SimpleNamespace(
            memories=[mem_a, mem_b],
            narrative={"pattern:food": claim})))
    return subject, claim


def test_narrative_evidence_keyed_by_content_not_uuid():
    """Two replays minting different uuids for the same memory compare equal."""
    subject, claim = _fake_subject_with_narrative()
    snap_a = RT._narrative_snapshot(subject)
    # Same memory content, different uuid: the snapshot must not move.
    claim.evidence_memory_ids = ("uuid-bbb",)
    snap_b = RT._narrative_snapshot(subject)
    assert snap_a == snap_b, (snap_a, snap_b)
    assert "uuid-aaa" not in str(snap_a) and "uuid-bbb" not in str(snap_b)


def test_narrative_evicted_evidence_keyed_by_position():
    subject, claim = _fake_subject_with_narrative()
    claim.evidence_memory_ids = ("uuid-gone",)
    snap = RT._narrative_snapshot(subject)
    assert snap[0][4] == (("<evicted-memory>", 0),), snap


def _fake_subject_with_habits(formed):
    tracker = SimpleNamespace(data={
        "window": [{"tick": 7, "trigger": "curiosity", "action": "explore",
                    "dominant_need": "curiosity", "delta": -0.02}],
        "formed": formed})
    return SimpleNamespace(workspace=SimpleNamespace(habits_tracker=tracker))


def test_habit_firing_threshold():
    at = _fake_subject_with_habits(
        {"formed:curiosity:explore": {"strength": 0.65}})
    assert RT._habit_firing(at, 7) == ("curiosity", "explore")
    below = _fake_subject_with_habits(
        {"formed:curiosity:explore": {"strength": 0.64}})
    assert RT._habit_firing(below, 7) is None
    unformed = _fake_subject_with_habits({})
    assert RT._habit_firing(unformed, 7) is None
    assert RT._habit_firing(at, 8) is None  # no window row for that tick


# -- CLI wiring ----------------------------------------------------------------------

def test_cli_removal_test_end_to_end(capsys):
    _build_store()
    rc = cli.main(["removal-test", "--ticks", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "verdict: MEDIATED" in out
    assert "determinism pre-check: passed" in out
    assert "live tree unchanged: True" in out


def test_cli_removal_test_fail_loud_returns_1(capsys):
    _build_store()
    rc = cli.main(["removal-test", "--target", "experience-9999",
                   "--control", "experience-8", "--ticks", "5"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "unknown target record" in err
