"""Tests for supersede-pair surfacing (Domain 24, 2026-12-22).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
coherence-spec-2026-12-22.md. All fixtures on /tmp via the helpers in
test_contradiction.py — the live store is never touched, and every
probe runs under pytest (autouse conftest redirect).

The widening: ``flagged_record_ids`` returns the a/b ids of PENDING
``contradiction-flag`` OR ``supersede`` proposals. Dedup proposals are
explicitly excluded (frequency signal; boosting them would flood the
view). The flat +0.5 gain is unchanged and never scaled.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_contradiction as T
from calibos_mind.contradiction import (
    CONTRADICTION_BOOST,
    SURFACED_KINDS,
    contradiction_boost_for,
    flagged_record_ids,
)


def _journal(props):
    tmp = T._tmp()
    pdir = tmp / "proposals"
    T._write_journal(pdir, props)
    return tmp, pdir


# -- fitness: which proposals surface ---------------------------------------

def test_surfaced_kinds_exactly_flag_and_supersede():
    assert SURFACED_KINDS == {"contradiction-flag", "supersede"}
    assert "dedup" not in SURFACED_KINDS


def test_pending_supersede_pair_both_sides_surface():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
    })
    assert flagged_record_ids(pdir) == {"experience-17", "experience-18"}


def test_pending_contradiction_flag_still_surfaces():
    # No regression on the 2026-11-17 mechanism.
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="contradiction-flag"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="supersede"),
    })
    assert flagged_record_ids(pdir) == {
        "experience-17", "experience-18", "experience-19", "experience-20"}


def test_pending_dedup_never_surfaces():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="dedup"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="supersede"),
    })
    flagged = flagged_record_ids(pdir)
    assert flagged == {"experience-19", "experience-20"}
    assert contradiction_boost_for(T._stub("experience-17"), flagged) == 0.0
    assert contradiction_boost_for(T._stub("experience-18"), flagged) == 0.0


def test_resolved_supersede_and_flag_do_not_surface():
    props = {}
    pid = 0
    for kind in ("supersede", "contradiction-flag"):
        for status in ("accepted", "rejected", "resolved"):
            pid += 1
            props[str(pid)] = T._flag_prop(
                pid, f"experience-{pid}0", f"experience-{pid}1",
                status=status, kind=kind)
    _, pdir = _journal(props)
    assert flagged_record_ids(pdir) == set()


def test_unknown_kind_never_surfaces():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="mystery"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="Supersede"),
        "3": T._flag_prop(3, "experience-21", "experience-22",
                          kind="supersede "),
        "4": T._flag_prop(4, "experience-23", "experience-24",
                          kind=""),
    })
    assert flagged_record_ids(pdir) == set()


# -- fitness: malformed entries skipped, well-formed still surface ----------

def test_malformed_entries_skipped_well_formed_surface():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
        "2": "garbage",
        "3": ["not", "a", "dict"],
        "4": None,
        "5": {"kind": "supersede", "status": "pending"},          # no a/b
        "6": {"kind": "supersede", "status": "pending",
              "a": "experience-19"},                              # no b
        "7": T._flag_prop(7, 123, None, kind="supersede"),        # non-str
        "8": T._flag_prop(8, ["x"], {"y": 1}, kind="supersede"),  # unhashable
        "9": {"status": "pending", "a": "experience-20",
              "b": "experience-21"},                              # no kind
        "10": {"kind": "supersede", "a": "experience-22",
               "b": "experience-23"},                             # no status
        "11": {"kind": ["supersede"], "status": "pending",
               "a": "experience-24", "b": "experience-25"},       # bad kind
        "12": {"kind": {"k": "supersede"}, "status": "pending",
               "a": "experience-26", "b": "experience-27"},       # bad kind
        "13": {"kind": "supersede", "status": ["pending"],
               "a": "experience-28", "b": "experience-29"},       # bad status
        "14": T._flag_prop(14, "experience-30", "", kind="supersede"),
    })
    # Entry 6's lone valid side and entry 14's valid side surface;
    # every malformed party is skipped, nothing raises.
    assert flagged_record_ids(pdir) == {
        "experience-17", "experience-18", "experience-19", "experience-30"}


def test_wholly_malformed_or_missing_journal_empty_no_raise():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    assert flagged_record_ids(pdir) == set()          # missing directory
    pdir.mkdir()
    assert flagged_record_ids(pdir) == set()          # missing journal
    for body in ("{not json", json.dumps([1, 2]), json.dumps("x"),
                 json.dumps({"seq": 0, "proposals": [1, 2]}),
                 json.dumps({"seq": 0}),
                 json.dumps({"seq": 0, "proposals": None})):
        (pdir / "proposals.json").write_text(body)
        assert flagged_record_ids(pdir) == set(), body
    assert flagged_record_ids(None) == set()
    assert flagged_record_ids(123) == set()


# -- fitness: boost exactly +0.5 flat, unscaled ------------------------------

def test_supersede_party_boost_exactly_half_others_zero():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
    })
    flagged = flagged_record_ids(pdir)
    assert CONTRADICTION_BOOST == 0.5
    assert contradiction_boost_for(T._stub("experience-17"), flagged) == 0.5
    assert contradiction_boost_for(T._stub("experience-18"), flagged) == 0.5
    assert contradiction_boost_for(T._stub("experience-99"), flagged) == 0.0


def test_boost_unscaled_by_number_of_pairs():
    # One record party to three pending supersedes (plus a flag):
    # still exactly +0.5, never scaled.
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
        "2": T._flag_prop(2, "experience-17", "experience-19",
                          kind="supersede"),
        "3": T._flag_prop(3, "experience-20", "experience-17",
                          kind="supersede"),
        "4": T._flag_prop(4, "experience-17", "experience-21",
                          kind="contradiction-flag"),
    })
    flagged = flagged_record_ids(pdir)
    assert flagged == {"experience-17", "experience-18", "experience-19",
                       "experience-20", "experience-21"}
    assert contradiction_boost_for(T._stub("experience-17"), flagged) == 0.5


# -- fitness: read-only provider, determinism --------------------------------

def test_provider_read_only_with_backup_and_sentinel_present():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
    })
    # Plant the backup + sentinel the journal writer maintains; the
    # provider must touch none of primary/backup/sentinel.
    (pdir / "proposals.json.bak1").write_text('{"seq": 0, "proposals": {}}')
    (pdir / "journal.seq").write_text(json.dumps({"seq": 1}))
    before = T._snapshot_files(pdir)
    for _ in range(5):
        assert flagged_record_ids(pdir) == {"experience-17",
                                            "experience-18"}
    assert T._snapshot_files(pdir) == before


def test_determinism_same_journal_same_set():
    props = {
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="dedup"),
        "3": T._flag_prop(3, "experience-21", "experience-22",
                          kind="contradiction-flag"),
    }
    _, pdir = _journal(props)
    first = flagged_record_ids(pdir)
    for _ in range(3):
        assert flagged_record_ids(pdir) == first
    # A byte-identical journal elsewhere yields the identical set.
    _, pdir2 = _journal(props)
    assert flagged_record_ids(pdir2) == first


# -- fitness: view path -------------------------------------------------------

def test_supersede_pair_surfaces_both_sides_in_view():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    subject = T._make_subject(tmp, proposals_path=pdir)
    ids = T._seed_cutoff_store(subject)
    ws = subject.workspace
    ws.view()
    baseline = tuple(ws._last_view_ids)
    assert ids["T1"] not in set(baseline)
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], kind="supersede")})
    assert ws.contradiction_provider() == {ids["T1"], ids["T2"]}
    ws.view()
    admitted = set(ws._last_view_ids)
    assert ids["T1"] in admitted, "supersede party must be admitted"
    assert ids["T2"] in admitted, "both sides of the pair admit together"
    assert ids["C1"] not in admitted
    assert ids["C2"] not in admitted


def test_dedup_pair_does_not_surface_in_view():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    subject = T._make_subject(tmp, proposals_path=pdir)
    ids = T._seed_cutoff_store(subject)
    ws = subject.workspace
    ws.view()
    baseline = tuple(ws._last_view_ids)
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], kind="dedup")})
    assert ws.contradiction_provider() == set()
    ws.view()
    assert tuple(ws._last_view_ids) == baseline, \
        "a pending dedup must leave the window exactly at baseline"


def test_resolved_supersede_restores_baseline_window():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    subject = T._make_subject(tmp, proposals_path=pdir)
    ids = T._seed_cutoff_store(subject)
    ws = subject.workspace
    ws.view()
    baseline = tuple(ws._last_view_ids)
    for status in ("accepted", "rejected", "resolved"):
        T._write_journal(pdir, {
            "1": T._flag_prop(1, ids["T1"], ids["T2"], status=status,
                              kind="supersede")})
        assert ws.contradiction_provider() == set(), status
        ws.view()
        assert tuple(ws._last_view_ids) == baseline, status


def test_view_path_mints_nothing_and_resolves_nothing():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    subject = T._make_subject(tmp, proposals_path=pdir)
    ids = T._seed_cutoff_store(subject)
    ws = subject.workspace
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], kind="supersede"),
        "2": T._flag_prop(2, ids["C1"], ids["C2"], kind="dedup"),
    })
    ws.view()  # warm up
    journal_before = T._snapshot_files(pdir)
    records_before = len(ws.records)
    stored_before = len(subject.inspect()["workspace"]["records"])
    for _ in range(3):
        ws.view()
    assert T._snapshot_files(pdir) == journal_before, \
        "view path must not write/resolve/reject journal entries"
    assert len(ws.records) == records_before, "view path mints no records"
    assert len(subject.inspect()["workspace"]["records"]) == stored_before
    journal = json.loads((pdir / "proposals.json").read_text())
    assert journal["proposals"]["1"]["status"] == "pending"
    assert journal["proposals"]["2"]["status"] == "pending"
