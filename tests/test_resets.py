"""Tests for the state-reset audit report (Domain 26, State reset artifacts).

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
resets-spec-2026-12-24.md (2026-12-24). All fixtures synthetic — the
live store is never touched (conftest redirects every cli path).

The mechanism: calibos_mind/resets.py — a pure read-only report over a
loaded store plus the availability journal, proposals journal, archive,
and wake liveness stamp, reusing access_report's view composition and
thinkers_report's last-100 population; plus a `mind resets` command.

Fitness functions under test:
  1. Seeded store/journal/archive/liveness/stamps -> every reported
     number exact against a hand count, and in agreement with
     access_report / thinkers_report / `consolidate --list` on the
     same state; stamp window boundary (101st thought excluded).
  2. Fresh/absent inputs defined: no journal, no archive, no liveness
     stamp, no thinker thoughts -> named-none/undefined lines, gap
     lines present, nothing minted anywhere in the tree.
  3. Present-but-empty journal/archive distinguished from absent.
  4. Malformed inputs (bad JSON, wrong types, missing sections,
     non-finite, bool-as-int, duplicate keys, future created_tick /
     stamp tick) -> ValueError before any report line; CLI prints
     zero stdout on malformed input.
  5. Read-only: payload content and every sidecar/journal/archive
     file byte-identical after the command; no .tmp shadow left.
  6. Dream isolation: tick frozen across dream ticks, so journal /
     archive / liveness / gap sections are byte-identical; the store
     sections track the live store exactly (a dream tick can mint
     dream-derived records — probed in test_access.py 6 -> 8 — so
     total/view track the new store rather than repeating stale
     numbers; the spec's byte-identical premise holds only where
     the dream mints nothing).
  7. Determinism: two runs byte-identical text. `--help` lists resets.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.access import access_report
from calibos_mind.consolidate import _write_availability
from calibos_mind.resets import format_resets_report, resets_report
from calibos_mind.thinkers import thinkers_report


# -- helpers ----------------------------------------------------------------

def _run(cmd, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cmd(args)
    return rc, buf.getvalue()


def _rec(rid, tick, source, text, generated_by=None,
         available_to_cognition=True, thinker=None):
    record = {
        "id": rid, "tick": tick, "source": source,
        "first_person": text, "salience": 0.5, "intensity": 0.5,
        "concepts": (), "affect": (), "memory_links": (),
        "concern_links": (), "expectation_links": (),
        "generated_by": generated_by, "private": True,
        "available_to_cognition": available_to_cognition,
    }
    if thinker is not None:
        record["thinker"] = thinker
    return record


def _proposal(pid, kind, status, created_tick, resolved_tick=None,
              rejected_reason=None):
    """A full writer-shaped journal entry (consolidate._mint shape)."""
    flag = kind == "contradiction-flag"
    return {
        "id": pid, "kind": kind, "a": f"rec-a-{pid}", "b": f"rec-b-{pid}",
        "winner": None if flag else f"rec-a-{pid}",
        "loser": None if flag else f"rec-b-{pid}",
        "rationale": f"synthetic rationale {pid}",
        "reason": "" if flag else f"synthetic archive reason {pid}",
        "confidence": 0.9, "a_hash": "aa", "b_hash": "bb",
        "a_tick": 1, "b_tick": 2, "status": status,
        "created_tick": created_tick, "resolved_tick": resolved_tick,
        "rejected_reason": rejected_reason,
    }


def _seeded_state(archive_dir):
    """Known mix at tick 50, hand-counted in the tests below."""
    recs = [_rec(f"cart-{i}", 0, "memory",
                 f"synthetic cartridge root number {i}",
                 generated_by="cartridge") for i in range(7)]
    recs += [
        _rec("grown-mem", 1, "memory", "synthetic grown memory one"),
        _rec("grown-perc", 2, "perception", "synthetic grown perception"),
        _rec("flag-1", 3, "memory", "synthetic flagged one",
             available_to_cognition=False),
        _rec("flag-2", 4, "memory", "synthetic flagged two",
             available_to_cognition=False),
        _rec("arch-1", 5, "memory", "synthetic archived one"),
        _rec("both-1", 6, "memory", "synthetic both causes one",
             available_to_cognition=False),
        # Thinker-authored population (source thought + self-authored):
        _rec("th-1", 10, "thought", "synthetic thought one",
             generated_by="voluntary", thinker="alpha"),
        _rec("th-2", 11, "thought", "synthetic thought two",
             generated_by="voluntary", thinker="alpha"),
        _rec("th-3", 12, "thought", "synthetic thought three",
             generated_by="wake", thinker="beta"),
        _rec("th-4", 13, "thought", "synthetic thought four",
             generated_by="voluntary"),
        _rec("th-5", 14, "thought", "synthetic thought five",
             generated_by="answered:prompt-1", thinker="alpha"),
        # Not thinker-authored: cognition thought, voluntary memory.
        _rec("cog-1", 15, "thought", "synthetic cognition thought",
             generated_by="cognition", thinker="gamma"),
        _rec("vol-mem", 16, "memory", "synthetic voluntary memory",
             generated_by="voluntary", thinker="gamma"),
    ]
    _write_availability(archive_dir, {"excluded": {
        "arch-1": {"archived_tick": 20, "op": "quarantine",
                   "reason": "synthetic quarantine", "proposal": None},
        "both-1": {"archived_tick": 21, "op": "dedup",
                   "reason": "synthetic dedup", "proposal": 5},
    }})
    return {"workspace": {"records": recs, "sequence": len(recs)},
            "engine": {"tick": 50}, "config": {"inner_ear": True}}


def _seeded_files(root: Path):
    """Journal + archive + liveness with hand-counted contents."""
    proposals = {
        "1": _proposal(1, "dedup", "pending", 10),
        "2": _proposal(2, "dedup", "pending", 20),
        "3": _proposal(3, "supersede", "pending", 5),
        "4": _proposal(4, "contradiction-flag", "pending", 30),
        "5": _proposal(5, "dedup", "accepted", 8, resolved_tick=40),
        "6": _proposal(6, "supersede", "rejected", 9, resolved_tick=41,
                       rejected_reason="synthetic rejection"),
        "7": _proposal(7, "contradiction-flag", "rejected", 11,
                       resolved_tick=42,
                       rejected_reason="synthetic flag rejection"),
    }
    journal_path = root / "proposals" / "proposals.json"
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal_path.write_text(
        json.dumps({"seq": 7, "proposals": proposals}), encoding="utf-8")
    archive_path = root / "archive" / "memories.jsonl"
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.write_text("\n".join(json.dumps(entry) for entry in [
        {"record_id": "arch-1", "archived_tick": 20, "op": "quarantine",
         "reason": "synthetic quarantine", "proposal": None,
         "original_text": "synthetic archived one"},
        {"record_id": "both-1", "archived_tick": 21, "op": "dedup",
         "reason": "synthetic dedup", "proposal": 5,
         "original_text": "synthetic both causes one"},
        {"record_id": "old-1", "archived_tick": 22, "op": "supersede",
         "reason": "synthetic supersede", "proposal": 9,
         "original_text": "synthetic superseded one"},
    ]) + "\n", encoding="utf-8")
    liveness_path = root / "wake_liveness.json"
    liveness_path.write_text(json.dumps(
        {"status": "reconciled", "tick": 44}), encoding="utf-8")
    return journal_path, archive_path, liveness_path


def _seeded_report(tmp_path):
    archive_dir = tmp_path / "archive"
    state = _seeded_state(archive_dir)
    journal_path, archive_path, liveness_path = _seeded_files(tmp_path)
    rep = resets_report(
        state, availability_path=archive_dir / "availability.json",
        journal_path=journal_path, archive_path=archive_path,
        liveness_path=liveness_path)
    return state, rep


# -- pure-function tests ----------------------------------------------------

def test_seeded_exact_counts(tmp_path):
    """Every reported number exact against the hand count."""
    state, rep = _seeded_report(tmp_path)
    assert rep["tick"] == 50, rep
    # 7 cartridge + 2 grown + 4 unavailable-mix + 5 thinker + 2 other
    assert rep["total"] == 20, rep
    assert rep["view_limit"] == 16, rep
    assert rep["pinned"] == 6, rep            # capped, 7 eligible
    assert rep["pinned_eligible"] == 7, rep
    # View composition is access_report's, not a fork.
    access = access_report(
        state, availability_path=tmp_path / "archive" / "availability.json")
    assert rep["view_size"] == access["view_size"], (rep, access)
    assert rep["unavailable"] == 4, rep       # union, both-1 once
    assert rep["unavailable_flag_false"] == 3, rep
    assert rep["unavailable_archived"] == 2, rep
    assert rep["availability_file_present"] is True, rep
    journal = rep["journal"]
    assert journal["present"] is True, journal
    assert journal["total"] == 7, journal
    assert journal["pending"] == 4, journal
    assert journal["pending_by_kind"] == {
        "dedup": 2, "supersede": 1, "contradiction-flag": 1}, journal
    assert journal["accepted"] == 1, journal
    assert journal["rejected"] == 2, journal
    assert journal["oldest_pending_tick"] == 5, journal
    assert journal["oldest_pending_age"] == 45, journal   # 50 - 5
    assert rep["archive"] == {
        "present": True,
        "path": str(tmp_path / "archive" / "memories.jsonl"),
        "entries": 3}, rep["archive"]
    # Stamps: th-1..th-5 in population; alpha x3, beta x1, 1 unstamped.
    assert rep["stamps"] == {"window": 100, "n": 5, "stamped": 4,
                             "unstamped": 1, "distinct": 2}, rep["stamps"]
    thinkers = thinkers_report(state["workspace"]["records"], window=100)
    assert rep["stamps"]["n"] == thinkers["n"]
    assert rep["stamps"]["unstamped"] == thinkers["unstamped"]
    assert rep["stamps"]["distinct"] == len(thinkers["counts"])
    assert rep["liveness"]["status"] == "reconciled", rep["liveness"]
    assert rep["liveness"]["stamp_tick"] == 44, rep["liveness"]
    assert rep["liveness"]["ticks_since"] == 6, rep["liveness"]

    text = format_resets_report(rep)
    assert "resets (tick 50, 20 records) — read-only" in text, text
    assert "view shows" in text and "of 20 records" in text, text
    assert "unavailable: 4 total — 3 flagged unavailable" in text, text
    assert "2 archived-excluded" in text, text
    assert ("consolidation proposals: 7 total — pending 4 "
            "(dedup 2, supersede 1, contradiction-flag 1), "
            "accepted 1, rejected 2") in text, text
    assert "oldest pending: created tick 5, age 45 ticks" in text, text
    assert "archive: 3 entries" in text, text
    assert ("4 stamped, 1 unstamped, 2 distinct stamps") in text, text
    # Stamp text is never rendered — counts only, no spoofing surface.
    assert "alpha" not in text and "beta" not in text, text
    assert ("wake liveness: status reconciled at tick 44, "
            "6 ticks since stamp") in text, text
    # Gap lines, with (b) tracking accepted > 0.
    assert "no controlled before/after reset test has been run" in text
    assert "unmeasured, not passed" in text, text
    assert "still unmeasured per accepted item (1 accepted, 4 pending)" \
        in text, text
    assert "behavioral equivalence across invocations" in text, text
    assert "consented deletion remains possible via quarantine" in text
    assert format_resets_report(rep) == text   # determinism


def test_view_exact_small_store(tmp_path):
    """Hand-counted view: 6 pinned + 2 admitted = 8 of 8."""
    recs = [_rec(f"cart-{i}", 0, "memory", f"synthetic root {i}",
                 generated_by="cartridge") for i in range(6)]
    recs += [_rec("grown-1", 1, "memory", "synthetic grown one"),
             _rec("grown-2", 2, "perception", "synthetic grown two")]
    state = {"workspace": {"records": recs, "sequence": len(recs)},
             "engine": {"tick": 3}, "config": {"inner_ear": True}}
    rep = resets_report(state)
    assert rep["view_size"] == 8, rep
    assert "view shows 8 of 8 records" in format_resets_report(rep)


def test_stamp_window_boundary_101st_excluded():
    """Exactly the last 100: the 101st (oldest) thought is excluded."""
    recs = [_rec("th-old", 0, "thought", "synthetic oldest thought",
                 generated_by="voluntary", thinker="old-stamp")]
    recs += [_rec(f"th-{i}", i + 1, "thought",
                  f"synthetic thought {i}", generated_by="voluntary",
                  thinker="current" if i < 60 else None)
             for i in range(100)]
    state = {"workspace": {"records": recs, "sequence": len(recs)},
             "engine": {"tick": 200}, "config": {}}
    rep = resets_report(state)
    assert rep["stamps"] == {"window": 100, "n": 100, "stamped": 60,
                             "unstamped": 40, "distinct": 1}, rep["stamps"]


def test_absent_inputs_defined_nothing_minted(tmp_path):
    """Fresh store, every file absent: named-none lines, gaps, no mint."""
    state = {"workspace": {"records": [], "sequence": 0},
             "engine": {"tick": 0}, "config": {"inner_ear": True}}
    before = sorted(str(p.relative_to(tmp_path))
                    for p in tmp_path.rglob("*"))
    rep = resets_report(
        state,
        availability_path=tmp_path / "archive" / "availability.json",
        journal_path=tmp_path / "proposals" / "proposals.json",
        archive_path=tmp_path / "archive" / "memories.jsonl",
        liveness_path=tmp_path / "wake_liveness.json")
    assert rep["total"] == 0 and rep["view_size"] == 0, rep
    assert rep["journal"]["present"] is False, rep
    assert rep["journal"]["total"] is None, rep
    assert rep["archive"]["entries"] is None, rep
    assert rep["liveness"]["present"] is False, rep
    assert rep["stamps"]["n"] == 0, rep
    text = format_resets_report(rep)
    assert "no proposals journal found" in text, text
    assert "counts undefined because the journal is absent" in text, text
    assert "archive: absent — no archive file" in text, text
    assert "not zero-claimed history" in text, text
    assert "no thinker-authored thoughts in range" in text, text
    assert "stamp coverage undefined" in text, text
    assert "wake liveness: none recorded" in text, text
    assert "ticks since stamp undefined, not zero" in text, text
    assert "no availability file" in text, text
    # Gap lines present even on a fresh store; (b) tracks absent journal.
    assert "gaps (unmeasured, not passed):" in text, text
    assert "no controlled before/after reset test" in text, text
    assert "unassessed — no proposals journal found" in text, text
    assert "behavioral equivalence" in text, text
    assert "consented deletion remains possible" in text, text
    after = sorted(str(p.relative_to(tmp_path))
                   for p in tmp_path.rglob("*"))
    assert after == before, "report minted a file!"


def test_present_but_empty_distinguished_from_absent(tmp_path):
    """Empty journal/archive are measured zeros, not absent."""
    journal_path = tmp_path / "proposals.json"
    journal_path.write_text(json.dumps({"seq": 0, "proposals": {}}),
                            encoding="utf-8")
    archive_path = tmp_path / "memories.jsonl"
    archive_path.write_text("", encoding="utf-8")
    state = {"workspace": {"records": [], "sequence": 0},
             "engine": {"tick": 0}, "config": {}}
    rep = resets_report(state, journal_path=journal_path,
                        archive_path=archive_path)
    assert rep["journal"]["present"] is True, rep
    assert rep["journal"]["total"] == 0, rep
    assert rep["journal"]["pending_by_kind"] == {
        "dedup": 0, "supersede": 0, "contradiction-flag": 0}, rep
    assert rep["journal"]["oldest_pending_tick"] is None, rep
    assert rep["archive"]["entries"] == 0, rep
    text = format_resets_report(rep)
    assert "consolidation proposals: 0 total — pending 0" in text, text
    assert "oldest pending: none" in text, text
    assert "archive: present" in text and "empty — 0 entries" in text, text
    assert "no consolidation proposal is pending or has been accepted" \
        in text, text


def test_gap_wording_pending_unadjudicated(tmp_path):
    """(b) tracks the pile: pending > 0, none accepted."""
    journal_path = tmp_path / "proposals.json"
    journal_path.write_text(json.dumps({"seq": 2, "proposals": {
        "1": _proposal(1, "dedup", "pending", 10),
        "2": _proposal(2, "supersede", "pending", 12),
    }}), encoding="utf-8")
    state = {"workspace": {"records": [], "sequence": 0},
             "engine": {"tick": 50}, "config": {}}
    text = format_resets_report(
        resets_report(state, journal_path=journal_path))
    assert ("unassessed while 2 consolidation proposals sit "
            "unadjudicated and none has been accepted") in text, text
    assert "oldest pending: created tick 10, age 40 ticks" in text, text


# -- malformed inputs ---------------------------------------------------------

def _empty_state(tick=50):
    return {"workspace": {"records": [], "sequence": 0},
            "engine": {"tick": tick}, "config": {}}


def _journal_file(tmp_path, payload_text):
    path = tmp_path / "proposals.json"
    path.write_text(payload_text, encoding="utf-8")
    return path


@pytest.mark.parametrize("payload", [
    "{not json",
    json.dumps([1, 2]),                                   # top not object
    json.dumps({"seq": 0}),                               # missing section
    json.dumps({"seq": True, "proposals": {}}),           # bool-as-int seq
    json.dumps({"seq": 1, "proposals": {"1": "nope"}}),   # entry not object
    # duplicate keys (plain json would last-win silently)
    '{"seq": 0, "seq": 1, "proposals": {}}',
])
def test_malformed_journal_shape_raises(tmp_path, payload):
    with pytest.raises(ValueError, match="malformed proposals journal"):
        resets_report(_empty_state(),
                      journal_path=_journal_file(tmp_path, payload))


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(kind="merge"),                     # unknown kind
    lambda p: p.update(status="archived"),                # unknown status
    lambda p: p.update(created_tick=True),                # bool-as-int
    lambda p: p.update(created_tick=51),                  # future created
    lambda p: p.update(created_tick=10.5),                # float tick
    lambda p: p.update(confidence=float("nan")),          # non-finite
    lambda p: p.update(confidence=1.5),                   # out of range
    lambda p: p.update(id=2),                             # key/id mismatch
    lambda p: p.update(resolved_tick=40),                 # pending resolved
    lambda p: p.update(rejected_reason="why"),            # pending rejected
    lambda p: p.pop("rationale"),                         # missing field
    lambda p: p.update(a=""),                             # blank record id
])
def test_malformed_proposal_entry_raises(tmp_path, mutate):
    prop = _proposal(1, "dedup", "pending", 10)
    mutate(prop)
    payload = json.dumps({"seq": 1, "proposals": {"1": prop}})
    with pytest.raises(ValueError, match="malformed proposals journal"):
        resets_report(_empty_state(),
                      journal_path=_journal_file(tmp_path, payload))


def test_malformed_proposal_nonfinite_literal_and_overflow(tmp_path):
    # Bare NaN literal and 1e999 overflow (parses to inf) both raise.
    for confidence in ("NaN", "1e999"):
        payload = json.dumps(
            {"seq": 1, "proposals": {"1": _proposal(1, "dedup",
                                                    "pending", 10)}})
        payload = payload.replace("0.9", confidence)
        with pytest.raises(ValueError, match="malformed proposals journal"):
            resets_report(_empty_state(),
                          journal_path=_journal_file(tmp_path, payload))


def test_malformed_rejected_without_reason_and_flag_winner(tmp_path):
    prop = _proposal(1, "dedup", "rejected", 10, resolved_tick=40)
    payload = json.dumps({"seq": 1, "proposals": {"1": prop}})
    with pytest.raises(ValueError, match="rejected_reason"):
        resets_report(_empty_state(),
                      journal_path=_journal_file(tmp_path, payload))
    flag = _proposal(1, "contradiction-flag", "pending", 10)
    flag["winner"] = "rec-a-1"
    payload = json.dumps({"seq": 1, "proposals": {"1": flag}})
    with pytest.raises(ValueError, match="winner/loser"):
        resets_report(_empty_state(),
                      journal_path=_journal_file(tmp_path, payload))


@pytest.mark.parametrize("line", [
    "{not json",
    json.dumps([1]),                                      # not an object
    json.dumps({"record_id": "x", "archived_tick": True,  # bool-as-int
                "op": "quarantine", "reason": "r",
                "original_text": "t", "proposal": None}),
    json.dumps({"record_id": "x", "archived_tick": 1,
                "op": "delete", "reason": "r",            # unknown op
                "original_text": "t", "proposal": None}),
    json.dumps({"record_id": "x", "archived_tick": 1,
                "op": "quarantine", "reason": "r"}),      # missing fields
    '{"record_id": "x", "record_id": "y", "archived_tick": 1,'
    ' "op": "quarantine", "reason": "r", "original_text": "t",'
    ' "proposal": null}',                                 # duplicate keys
])
def test_malformed_archive_raises(tmp_path, line):
    path = tmp_path / "memories.jsonl"
    path.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed archive"):
        resets_report(_empty_state(), archive_path=path)


@pytest.mark.parametrize("payload", [
    "{not json",
    json.dumps({"status": "closed", "tick": 10}),         # unknown status
    json.dumps({"status": "opened", "tick": True}),       # bool-as-int
    json.dumps({"status": "opened", "tick": 51}),         # future stamp
    json.dumps({"status": "opened"}),                     # missing tick
    '{"status": "opened", "status": "reconciled", "tick": 10}',
])
def test_malformed_liveness_raises(tmp_path, payload):
    path = tmp_path / "wake_liveness.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError, match="malformed wake liveness"):
        resets_report(_empty_state(), liveness_path=path)


def test_malformed_availability_raises_valueerror(tmp_path):
    # Not ConsolidationError: the report's contract is ValueError.
    path = tmp_path / "availability.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed availability"):
        resets_report(_empty_state(), availability_path=path)
    path.write_text(json.dumps({"excluded": ["arch-1"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="malformed availability"):
        resets_report(_empty_state(), availability_path=path)


def test_malformed_store_raises():
    with pytest.raises(ValueError, match="malformed store"):
        resets_report({"engine": {"tick": 0}})             # no workspace
    with pytest.raises(ValueError, match="malformed store"):
        resets_report({"workspace": {"records": []},
                       "engine": {"tick": True}})         # bool tick
    dup = _rec("same", 0, "memory", "synthetic one")
    with pytest.raises(ValueError, match="duplicate record id"):
        resets_report({"workspace": {"records": [dup, dict(dup)]},
                       "engine": {"tick": 0}})
    # A malformed thinker stamp is legacy state, not malformed
    # input: the load boundary drops it to unstamped (critic
    # round 2), so the report counts it unstamped, never raises.
    bad_stamp = _rec("th", 0, "thought", "synthetic thought",
                     generated_by="voluntary")
    bad_stamp["thinker"] = 42
    rep = resets_report({"workspace": {"records": [bad_stamp]},
                         "engine": {"tick": 0}})
    assert rep["stamps"]["unstamped"] == 1, rep
    assert rep["stamps"]["stamped"] == 0, rep
    with pytest.raises(ValueError, match="malformed view size"):
        resets_report(_empty_state(), view_size=True)
    with pytest.raises(ValueError, match="malformed view size"):
        resets_report(_empty_state(), view_size=1)        # > total (0)


# -- CLI tests (synthetic stores via the conftest fixture) --------------------

def _seed_cli_store():
    """cmd_init store + known mix; hand counts in the test below."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    subject = cli._subject()
    with subject._transaction():
        subject._add("thought", "synthetic stamped thought one",
                     concepts=("seed",), generated_by="voluntary",
                     thinker="alpha")
        subject._add("thought", "synthetic stamped thought two",
                     concepts=("seed",), generated_by="voluntary",
                     thinker="alpha")
        subject._add("thought", "synthetic unstamped thought",
                     concepts=("seed",), generated_by="voluntary")
        subject._add("thought", "synthetic cognition thought",
                     concepts=("seed",), generated_by="cognition")
        subject._add("thought", "synthetic archived thought",
                     concepts=("seed",), generated_by="voluntary")
        subject._add("memory", "synthetic flagged memory",
                     concepts=("seed",), available_to_cognition=False)
    by_text = {r["first_person"]: r
               for r in subject.inspect()["workspace"]["records"]}
    archived_id = by_text["synthetic archived thought"]["id"]
    _write_availability(cli.ARCHIVE, {"excluded": {archived_id: {
        "archived_tick": 0, "op": "quarantine",
        "reason": "synthetic quarantine", "proposal": None}}})
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").write_text(json.dumps(
        {"seq": 3, "proposals": {
            "1": _proposal(1, "dedup", "pending", 0),
            "2": _proposal(2, "contradiction-flag", "pending", 0),
            "3": _proposal(3, "supersede", "rejected", 0,
                           resolved_tick=0,
                           rejected_reason="synthetic rejection"),
        }}), encoding="utf-8")
    (cli.ARCHIVE / "memories.jsonl").write_text(json.dumps({
        "record_id": archived_id, "archived_tick": 0, "op": "quarantine",
        "reason": "synthetic quarantine", "proposal": None,
        "original_text": "synthetic archived thought"}) + "\n",
        encoding="utf-8")
    cli.WAKE_LIVENESS.write_text(json.dumps(
        {"status": "opened", "tick": 0}), encoding="utf-8")


def test_cli_fresh_store_report():
    """cmd_init store: defined absent lines, gaps, view 6 of 6."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc, out = _run(cli.cmd_resets, argparse.Namespace())
    assert rc == 0, out
    assert "resets (tick 0, 6 records) — read-only" in out, out
    assert "view shows 6 of 6 records" in out, out
    assert "unavailable: 0 total" in out, out
    assert "no proposals journal found" in out, out
    assert "archive: absent" in out, out
    assert "no thinker-authored thoughts in range" in out, out
    assert "wake liveness: none recorded" in out, out
    assert "gaps (unmeasured, not passed):" in out, out


def test_cli_seeded_exact_and_agrees_with_consolidate_list():
    _seed_cli_store()
    rc, out = _run(cli.cmd_resets, argparse.Namespace())
    assert rc == 0, out
    # 6 init seeds + 6 added = 12; pinned 6 + 4 thoughts admitted
    # (thought cap 4; flagged + archived excluded from the pool).
    assert "resets (tick 0, 12 records) — read-only" in out, out
    assert "view shows 10 of 12 records" in out, out
    assert ("unavailable: 2 total — 1 flagged unavailable" in out), out
    assert "1 archived-excluded" in out, out
    assert ("consolidation proposals: 3 total — pending 2 "
            "(dedup 1, supersede 0, contradiction-flag 1), "
            "accepted 0, rejected 1") in out, out
    assert "oldest pending: created tick 0, age 0 ticks" in out, out
    assert "archive: 1 entries" in out, out
    # Population: 2 stamped + 1 unstamped + 1 archived unstamped.
    assert "2 stamped, 2 unstamped, 1 distinct stamps" in out, out
    assert "alpha" not in out, out
    assert ("wake liveness: status opened at tick 0, "
            "0 ticks since stamp") in out, out
    assert ("unassessed while 2 consolidation proposals sit "
            "unadjudicated") in out, out
    # Agreement with `consolidate --list` on the same state.
    rc_list, list_out = _run(cli.cmd_consolidate, argparse.Namespace(
        list=True, accept=None, reject=None, quarantine=None,
        reason=None))
    assert rc_list == 0, list_out
    headers = [ln for ln in list_out.splitlines() if ln.startswith("#")]
    assert len(headers) == 2, list_out   # == pending 2 above


def test_cli_read_only_sweep():
    """Payload + every file byte-identical; no .tmp shadow; deterministic."""
    _seed_cli_store()
    root = Path(cli.DB).parent

    def snapshot():
        # Every file byte-identical except mind.db itself: subject
        # construction rewrites the payload row with identical
        # content (SQLite header counters move), so the store is
        # scoped to payload content per the CLI-construction genome
        # item, asserted separately below.
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}

    def payload():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    before_files, before_payload = snapshot(), payload()
    rc1, out1 = _run(cli.cmd_resets, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_resets, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert out1 == out2, "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_journal_zero_stdout():
    """Malformed journal: ValueError, and zero stdout before it."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").write_text("{not json",
                                                  encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()


def test_cli_dream_tick_isolation():
    """Dream freezes tick: journal/archive/liveness/gap sections
    byte-identical across a dream tick; store sections track the
    live store exactly (dream-derived records may mint)."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_resets, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_resets, argparse.Namespace())
    assert rc2 == 0, out2
    assert "resets (tick 0," in out1 and "resets (tick 0," in out2
    n_after = len(cli._subject().inspect()["workspace"]["records"])
    assert f"resets (tick 0, {n_after} records)" in out2, out2
    stable = ("consolidation proposals:", "archive:",
              "wake liveness:", "gaps (unmeasured")
    for marker in stable:
        line1 = [ln for ln in out1.splitlines() if marker in ln]
        line2 = [ln for ln in out2.splitlines() if marker in ln]
        assert line1 == line2, (marker, out1, out2)
    gaps1 = out1[out1.index("  gaps"):]
    gaps2 = out2[out2.index("  gaps"):]
    # Gap (d) carries unavailable counts, which a dream record does
    # not change (dream-derived records are available); the whole
    # gap block is therefore byte-identical here.
    assert gaps1 == gaps2, (gaps1, gaps2)
    rc3, out3 = _run(cli.cmd_resets, argparse.Namespace())
    assert rc3 == 0 and out3 == out2


def test_help_lists_resets(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "resets" in capsys.readouterr().out


# -- critic round-1 regressions (2026-12-24) ---------------------------------
# Attack file: tests/test_resets_critic_r1.py. These pin the same
# fixes in the builder suite so they survive that file.

def test_eviction_op_writer_state_accepted(tmp_path):
    """ARCHIVE_OPS omitted "eviction" (workspace._archive_evicted),
    so the validator rejected writer-produced archive/availability
    state. The op set is now imported from consolidate."""
    archive_dir = tmp_path / "archive"
    _write_availability(archive_dir, {"excluded": {"rec-1": {
        "archived_tick": 20, "op": "eviction",
        "reason": "sliding-window eviction", "proposal": None}}})
    archive_path = archive_dir / "memories.jsonl"
    archive_path.write_text(json.dumps({
        "record_id": "rec-1", "archived_tick": 20, "op": "eviction",
        "reason": "sliding-window eviction", "proposal": None,
        "original_text": "synthetic evicted"}) + "\n", encoding="utf-8")
    state = {"workspace": {"records": [
        _rec("rec-1", 0, "memory", "synthetic one")], "sequence": 1},
        "engine": {"tick": 50}, "config": {}}
    rep = resets_report(
        state, availability_path=archive_dir / "availability.json",
        archive_path=archive_path)
    assert rep["archive"]["entries"] == 1, rep
    assert rep["unavailable_archived"] == 1, rep


def test_cli_corrupt_availability_valueerror_zero_stdout():
    """cmd_resets computed view_size before validation, so a corrupt
    availability.json leaked ConsolidationError from view() instead
    of the contract's ValueError. Validation now runs first."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.ARCHIVE.mkdir(parents=True, exist_ok=True)
    (cli.ARCHIVE / "availability.json").write_text(
        "{not json", encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()


@pytest.mark.parametrize("mutate", [
    lambda r: r.pop("first_person"),          # missing writer field
    lambda r: r.update(bogus_field=1),        # unknown key
    lambda r: r.update(first_person=42),
    lambda r: r.update(salience="high"),
    lambda r: r.update(salience=float("nan")),
    lambda r: r.update(salience=float("inf")),
    lambda r: r.update(salience=True),        # bool-as-number
    lambda r: r.update(concepts="seed"),      # string, not tuple/list
    lambda r: r.update(private="yes"),
])
def test_malformed_record_shape_raises_valueerror(mutate):
    record = _rec("rec-1", 0, "memory", "synthetic one")
    mutate(record)
    state = {"workspace": {"records": [record], "sequence": 1},
             "engine": {"tick": 50}, "config": {}}
    with pytest.raises(ValueError, match="malformed store"):
        resets_report(state)


@pytest.mark.parametrize("kind", ["journal", "liveness", "archive"])
def test_nonfinite_overflow_in_extra_field_raises(tmp_path, kind):
    """1e999 parses to inf without tripping parse_constant; an
    overflow value in an extra field is malformed anywhere in the
    journal/liveness/archive files (tree scan)."""
    if kind == "journal":
        path = tmp_path / "proposals.json"
        path.write_text('{"seq": 0, "proposals": {}, "extra": 1e999}',
                        encoding="utf-8")
        kwargs = {"journal_path": path}
    elif kind == "liveness":
        path = tmp_path / "wake_liveness.json"
        path.write_text('{"status": "opened", "tick": 10, '
                        '"opened_at": 1e999}', encoding="utf-8")
        kwargs = {"liveness_path": path}
    else:
        path = tmp_path / "memories.jsonl"
        path.write_text(
            '{"record_id": "rec-1", "archived_tick": 1, '
            '"op": "quarantine", "reason": "r", "proposal": null, '
            '"original_text": "t", "extra": 1e999}\n', encoding="utf-8")
        kwargs = {"archive_path": path}
    with pytest.raises(ValueError, match="non-finite"):
        resets_report(_empty_state(), **kwargs)


# -- critic round-2 regressions (2026-12-24) ---------------------------------
# Attack file: tests/test_resets_critic_r2.py. These pin the same
# fixes in the builder suite so they survive that file.

def _state_of(records, tick=50):
    return {"workspace": {"records": records,
                          "sequence": len(records)},
            "engine": {"tick": tick}, "config": {"inner_ear": True}}


def _edit_cli_payload(mutate):
    import sqlite3
    db = sqlite3.connect(cli.DB)
    try:
        payload = json.loads(
            db.execute("SELECT payload FROM subject WHERE id=1")
            .fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize("mutate", [
    lambda p: p["workspace"]["records"][0].update(bogus_field=1),
    lambda p: p["workspace"]["records"][0].pop("id"),
])
def test_cli_malformed_persisted_record_valueerror_zero_stdout(mutate):
    """Unknown key / missing required field in the persisted payload
    leaked TypeError from _subject() construction before validation
    ran. The raw payload is now pre-validated read-only first:
    ValueError, zero stdout, payload byte-identical (no write)."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _edit_cli_payload(mutate)
    before = cli.DB.read_bytes()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""
    assert cli.DB.read_bytes() == before


def test_legacy_record_missing_optional_fields_accepted():
    """Defaulted fields absent = legacy writer state the load
    boundary defaults; the validator must not reject it."""
    record = {"id": "rec-legacy", "tick": 1, "source": "memory",
              "first_person": "legacy synthetic record"}
    rep = resets_report(_state_of([record]))
    assert rep["total"] == 1, rep
    assert rep["unavailable"] == 0, rep


@pytest.mark.parametrize("stamp", ["", "   ", 42, None])
def test_legacy_malformed_thinker_stamp_counts_unstamped(stamp):
    record = _rec("th-1", 1, "thought", "synthetic thought",
                  generated_by="voluntary")
    record["thinker"] = stamp
    rep = resets_report(_state_of([record]))
    assert rep["stamps"]["unstamped"] == 1, rep
    assert rep["stamps"]["stamped"] == 0, rep
    assert record["thinker"] == stamp, "input must not be mutated"


@pytest.mark.parametrize("field", ["salience", "intensity"])
def test_huge_int_ranking_field_valueerror_not_overflow(field):
    """math.isfinite(10**400) raises OverflowError; the finiteness
    check is overflow-safe and the value is malformed."""
    record = _rec("rec-1", 0, "memory", "synthetic one")
    record[field] = 10 ** 400
    with pytest.raises(ValueError, match="malformed store"):
        resets_report(_state_of([record]))


def test_huge_int_proposal_confidence_valueerror_not_overflow(tmp_path):
    entry = _proposal(1, "dedup", "pending", 1)
    entry["confidence"] = 10 ** 400
    path = tmp_path / "proposals.json"
    path.write_text(json.dumps({"seq": 1, "proposals": {"1": entry}}),
                    encoding="utf-8")
    with pytest.raises(ValueError, match="malformed proposals journal"):
        resets_report(_empty_state(), journal_path=path)
