"""Critic attacks R1 for supersede-pair surfacing (Domain 24, 2026-12-22).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
coherence-spec-2026-12-22.md. Critic received only spec + diff.
Each test FAILS iff the widening violates the spec or the regression
genome. All probes under pytest (autouse conftest redirect), /tmp only.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import calibos_mind.consolidate as C
import test_contradiction as T
from calibos_mind.contradiction import (
    SURFACED_KINDS,
    contradiction_boost_for,
    flagged_record_ids,
)


def _journal(props):
    tmp = T._tmp()
    pdir = tmp / "proposals"
    T._write_journal(pdir, props)
    return tmp, pdir


def _snap(root):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


# C1: backup-recovery path — primary corrupt, backup holds the journal.
# The widened kinds must surface from the backup, dedup must not, and
# restore=False must leave primary/backup/sentinel byte+mtime identical
# (read-only genome item; builder only planted a backup beside a VALID
# primary, where recovery never fires).
def test_c1_backup_recovery_surfaces_supersede_read_only():
    tmp, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="dedup"),
        "3": T._flag_prop(3, "experience-21", "experience-22",
                          status="rejected", kind="supersede"),
    })
    primary = (pdir / "proposals.json").read_bytes()
    (pdir / "proposals.json.bak1").write_bytes(primary)
    (pdir / "journal.seq").write_text(json.dumps({"seq": 3}))
    (pdir / "proposals.json").write_text("{corrupt primary")
    before = _snap(pdir)
    for _ in range(3):
        assert flagged_record_ids(pdir) == {"experience-17",
                                            "experience-18"}
    assert _snap(pdir) == before, \
        "provider rewrote primary/backup/sentinel on recovery path"
    # Missing primary variant: same, and no primary recreated.
    (pdir / "proposals.json").unlink()
    before = _snap(pdir)
    assert flagged_record_ids(pdir) == {"experience-17", "experience-18"}
    assert not (pdir / "proposals.json").exists()
    assert _snap(pdir) == before


# C2: status exactness — only the exact string "pending" surfaces.
# Builder tested kind case/whitespace, never status variants.
def test_c2_status_must_be_exactly_pending():
    props = {}
    for i, status in enumerate(
            ["Pending", "PENDING", " pending", "pending ", "pending\n",
             "", None, 0, True], start=1):
        props[str(i)] = T._flag_prop(i, f"experience-{i}0",
                                     f"experience-{i}1",
                                     status=status, kind="supersede")
    _, pdir = _journal(props)
    assert flagged_record_ids(pdir) == set()


# C3: kind exactness beyond builder's cases (newline, homoglyph-ish,
# prefix/suffix extensions must not match by containment).
def test_c3_kind_must_match_exactly():
    props = {}
    for i, kind in enumerate(
            ["supersede\n", "supersedes", "xsupersede", "supersede-flag",
             "contradiction", "contradiction-flag2", "dedup-supersede"],
            start=1):
        props[str(i)] = T._flag_prop(i, f"experience-{i}0",
                                     f"experience-{i}1", kind=kind)
    _, pdir = _journal(props)
    assert flagged_record_ids(pdir) == set()


# C4: composition — a record party to pending dedup AND rejected
# supersede gets nothing; party to pending supersede AND pending dedup
# gets exactly +0.5 (once, via supersede only).
def test_c4_kind_status_composition_per_record():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="dedup"),
        "2": T._flag_prop(2, "experience-17", "experience-19",
                          status="rejected", kind="supersede"),
        "3": T._flag_prop(3, "experience-20", "experience-21",
                          kind="dedup"),
        "4": T._flag_prop(4, "experience-20", "experience-22",
                          kind="supersede"),
    })
    flagged = flagged_record_ids(pdir)
    assert flagged == {"experience-20", "experience-22"}
    assert contradiction_boost_for(T._stub("experience-17"), flagged) == 0.0
    assert contradiction_boost_for(T._stub("experience-20"), flagged) == 0.5


# C5: winner/loser are not parties. A supersede whose a/b are absent but
# winner/loser name records must surface nothing (spec: a/b ids only);
# and where a/b and winner/loser disagree, only a/b surface.
def test_c5_winner_loser_never_surface():
    p1 = T._flag_prop(1, None, None, kind="supersede")
    p1["winner"], p1["loser"] = "experience-17", "experience-18"
    p2 = T._flag_prop(2, "experience-19", "experience-20",
                      kind="supersede")
    p2["winner"], p2["loser"] = "experience-21", "experience-22"
    _, pdir = _journal({"1": p1, "2": p2})
    assert flagged_record_ids(pdir) == {"experience-19", "experience-20"}


# C6: self-pair and duplicate proposals collapse; boost stays flat.
def test_c6_self_pair_and_duplicates_flat():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-17",
                          kind="supersede"),
        "2": T._flag_prop(2, "experience-17", "experience-17",
                          kind="supersede"),
        "3": T._flag_prop(3, "experience-17", "experience-18",
                          kind="contradiction-flag"),
        "4": T._flag_prop(4, "experience-18", "experience-17",
                          kind="supersede"),
    })
    flagged = flagged_record_ids(pdir)
    assert flagged == {"experience-17", "experience-18"}
    assert contradiction_boost_for(T._stub("experience-17"), flagged) == 0.5
    assert contradiction_boost_for(T._stub("experience-18"), flagged) == 0.5


# C7: returned set is fresh — mutating it must not poison later calls,
# and SURFACED_KINDS must be immutable (no runtime widening to dedup).
def test_c7_returned_set_fresh_and_kinds_immutable():
    _, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
        "2": T._flag_prop(2, "experience-19", "experience-20",
                          kind="dedup"),
    })
    first = flagged_record_ids(pdir)
    first.add("experience-19")
    first.discard("experience-17")
    assert flagged_record_ids(pdir) == {"experience-17", "experience-18"}
    with pytest.raises(AttributeError):
        SURFACED_KINDS.add("dedup")  # type: ignore[attr-defined]
    assert "dedup" not in SURFACED_KINDS


# C8: live-scale flood guard — 1475 pending dedup + 20 pending supersede
# (27 distinct records, spec's live numbers) + resolved noise: exactly
# the supersede parties surface, nothing else, and provider cost stays
# non-quadratic (loose ceiling; the tight 5ms attack lives elsewhere).
def test_c8_live_scale_dedup_flood_excluded():
    props = {}
    pid = 0
    for i in range(1475):
        pid += 1
        props[str(pid)] = T._flag_prop(
            pid, f"dedup-{2*i}", f"dedup-{2*i+1}", kind="dedup")
    expected = set()
    for i in range(20):
        pid += 1
        a, b = f"sup-{i}", f"sup-{(i + 7) % 27}"
        props[str(pid)] = T._flag_prop(pid, a, b, kind="supersede")
        expected |= {a, b}
    for i in range(19):
        pid += 1
        props[str(pid)] = T._flag_prop(
            pid, f"flag-{i}", f"flagb-{i}", status="rejected",
            kind="contradiction-flag")
    _, pdir = _journal(props)
    t0 = time.perf_counter()
    for _ in range(50):
        flagged = flagged_record_ids(pdir)
    dt = (time.perf_counter() - t0) / 50
    assert flagged == expected
    assert not any(x.startswith("dedup-") for x in flagged)
    assert dt < 0.025, f"provider {dt*1000:.2f} ms/view at live scale"


# C9: proposals_base shapes — str path works like Path; a FILE as base
# and a nonexistent nested path fail closed, create nothing.
def test_c9_base_path_shapes():
    tmp, pdir = _journal({
        "1": T._flag_prop(1, "experience-17", "experience-18",
                          kind="supersede"),
    })
    assert flagged_record_ids(str(pdir)) == {"experience-17",
                                              "experience-18"}
    assert flagged_record_ids(pdir / "proposals.json") == set()
    ghost = tmp / "no" / "such" / "dir"
    assert flagged_record_ids(ghost) == set()
    assert not (tmp / "no").exists(), "provider created directories"


# C10: view transition — supersede pending admits both sides; the SAME
# journal flipped to rejected (no transaction) restores the exact
# baseline window on the next view (provider re-read, gain fully off).
def test_c10_view_pending_to_rejected_transition():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    subject = T._make_subject(tmp, proposals_path=pdir)
    ids = T._seed_cutoff_store(subject)
    ws = subject.workspace
    ws.view()
    baseline = tuple(ws._last_view_ids)
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], kind="supersede")})
    ws.view()
    assert ids["T1"] in set(ws._last_view_ids)
    assert ids["T2"] in set(ws._last_view_ids)
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], status="rejected",
                          kind="supersede")})
    assert ws.contradiction_provider() == set()
    ws.view()
    assert tuple(ws._last_view_ids) == baseline


# C11: archived supersede party — the widened gain must not decide
# admission of an availability-excluded record (genome: exclusion is a
# gate). Cutoff layout mirrors the flag attack: archived side at 0.54,
# live side admits with +0.5, archived side must stay out, also after
# a transaction/_restore.
def test_c11_archived_supersede_party_never_admitted():
    tmp = T._tmp()
    pdir = tmp / "proposals"
    adir = tmp / "archive"
    adir.mkdir(parents=True, exist_ok=True)
    inbox = tmp / "inbox"
    inbox.mkdir(exist_ok=True)
    import calibos_mind.cli as cli
    from calibos_mind.provider import InboxCognition
    from calibos_mind.subject import CalibosSubject
    from digital_subject.cartridge import load_cartridge
    subject = CalibosSubject(
        str(tmp / "mind.db"), load_cartridge(cli.CARTRIDGE_PATH),
        cognition=InboxCognition(inbox),
        salience_path=str(tmp / "salience.json"),
        proposals_path=str(pdir),
        availability_path=str(adir / "availability.json"))
    ids = T._seed_cutoff_store(subject)
    C.quarantine(str(tmp / "mind.db"), str(adir), ids["T1"],
                 "critic attack: archived supersede party")
    with subject._transaction():
        pass
    ws = subject.workspace
    T._write_journal(pdir, {
        "1": T._flag_prop(1, ids["T1"], ids["T2"], kind="supersede")})
    assert ws.contradiction_provider() == {ids["T1"], ids["T2"]}
    ws.view()
    assert ids["T2"] in set(ws._last_view_ids), \
        "live side of supersede pair must admit"
    assert ids["T1"] not in set(ws._last_view_ids), \
        "archived supersede party admitted: +0.5 decided it"
