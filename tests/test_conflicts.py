"""Tests for the contradiction-flag report (Domain 24).

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
conflicts-report-spec-2026-12-01.md
All fixtures on /tmp — the live store is never touched (conftest
autouse fixture redirects every cli store path).

The mechanism: calibos_mind/conflicts.py — a read-only report over
proposals/proposals.json listing every contradiction-flag proposal,
one line each (id, both record ids, both record ticks, confidence,
created tick, age in ticks, rationale verbatim), with header counts
(pending / resolved / rejected / total, distinct flagged record ids,
flagged records currently in the live view, measured from the live
view). `mind conflicts` owns no state: no sidecar, no file, no
mutation, no .tmp shadow.

Fitness functions under test:
  1. Seeded journal: every reported field matches the journal exactly;
     pending-only default excludes resolved/rejected; --all includes
     them with resolved_tick / rejected_reason.
  2. Counts exact: pending / resolved / rejected / total, distinct
     flagged ids, flagged-in-live-view measured against the live view.
  3. Fresh store (no journal): explicit "no proposals journal found"
     line, zero counts, no file created.
  4. Empty journal (zero proposals): defined "no contradiction flags
     recorded" output.
  5. Malformed journal (bad JSON, non-dict entry, entry missing a read
     field, unknown status): ValueError before any report line; no
     partial output.
  6. Read-only sweep: payload byte-identical, no file created or
     modified, no .tmp file anywhere in the tree. Dream ticks leave
     tick/narrative unchanged (command is read-only; the no-write
     assertion is scoped to the report operation).
  7. Determinism: two runs on the same store produce byte-identical
     text.
  8. Non-flag proposals are ignored, never counted.
  9. --help lists conflicts. Engine + cartridge byte-identical.
 10. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.conflicts import (
    conflicts_report,
    format_conflicts_report,
)


def _init_store():
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _set_tick(subject, tick):
    """Pin the engine tick inside a transaction (a bare in-memory
    stage would be discarded by the next _restore)."""
    with subject._transaction():
        subject.engine.state.tick = tick


def _add_record(subject, source, text, **kw):
    """One plain record via the subject's normal record-append path."""
    with subject._transaction():
        return subject._add(source, text, generated_by="authored",
                            available_to_cognition=True,
                            salience=0.5, intensity=0.5, **kw)


def _flag(pid, a, b, a_tick, b_tick, confidence, created_tick,
          status="pending", rationale="RATIONALE", resolved_tick=None,
          rejected_reason=None):
    """One contradiction-flag journal entry in the minted shape."""
    return {
        "id": pid, "kind": "contradiction-flag", "a": a, "b": b,
        "winner": None, "loser": None, "rationale": rationale,
        "reason": "", "confidence": confidence,
        "a_hash": "a" * 32, "b_hash": "b" * 32,
        "a_tick": a_tick, "b_tick": b_tick, "status": status,
        "created_tick": created_tick, "resolved_tick": resolved_tick,
        "rejected_reason": rejected_reason,
    }


def _write_journal(entries):
    """Write a synthetic proposals journal into the redirected tree."""
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    journal = {"seq": max((e["id"] for e in entries), default=0),
               "proposals": {str(e["id"]): e for e in entries}}
    (cli.PROPOSALS / "proposals.json").write_text(
        json.dumps(journal, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")


def _conflicts_output(all_=False):
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=all_))
    return buf.getvalue()


def _tree_bytes():
    """Every file in the synthetic tree except the store DB itself.

    The DB file is excluded deliberately: cli._subject() construction
    rewrites the SQLite row on every CLI invocation (regression
    genome), so its bytes move under any command. The no-write
    assertion for this command is byte-identical payload *content*
    plus no other file created or modified."""
    return {str(p): p.read_bytes() for p in
            sorted(Path(cli.BASE).rglob("*"))
            if p.is_file() and p != Path(cli.DB)}


def _seeded_store():
    """Store at tick 100 with three records and a journal of three
    flags: one pending (#1, age 14), one resolved (#2, resolved tick
    95), one rejected (#3, reason kept). Flags #1 and #2 share record
    experience-2, so distinct flagged ids (3) < 2 * flags (6)."""
    subject = _init_store()
    _set_tick(subject, 100)
    # Distinct sources: the view's per-class caps admit at most 2
    # temporals, so three same-source records would not all be in view.
    _add_record(subject, "memory", "I love morning walks.")
    _add_record(subject, "perception", "I do not love evening walks.")
    _add_record(subject, "temporal", "I trust the night bus.")
    # _add returns the experience object, not the id: resolve ids from
    # the store by their text.
    by_text = {r["first_person"]: r["id"]
               for r in subject.inspect()["workspace"]["records"]}
    r1 = by_text["I love morning walks."]
    r2 = by_text["I do not love evening walks."]
    r3 = by_text["I trust the night bus."]
    _write_journal([
        _flag(1, r1, r2, 10, 20, 0.333, 86, status="pending",
              rationale="r1 and r2 share a subject but disagree"),
        _flag(2, r2, r3, 20, 30, 0.5, 90, status="accepted",
              rationale="reviewed: complementary, not conflicting",
              resolved_tick=95),
        _flag(3, r1, r3, 10, 30, 0.25, 92, status="rejected",
              rationale="looks like a conflict, is not",
              resolved_tick=98, rejected_reason="not a conflict"),
    ])
    return subject, (r1, r2, r3)


# -- fitness 1: seeded journal, every field exact ---------------------------

def test_seeded_journal_fields_exact_pending_only():
    """Default lists pending only, with every field exact and the
    rationale verbatim; resolved/rejected are excluded."""
    _seeded_store()
    out = _conflicts_output()
    assert ("conflicts (tick 100, 1 pending / 1 resolved / 1 rejected / "
            "3 total flags) — read-only") in out
    assert "distinct flagged records: 3;" in out
    assert ("  #1 [pending] " in out
            and "(tick 10) / " in out and "(tick 20)" in out
            and "confidence 0.333" in out
            and "created tick 86, age 14 ticks" in out
            and "r1 and r2 share a subject but disagree" in out)
    assert "#2" not in out
    assert "#3" not in out
    assert "not a conflict" not in out


def test_all_flag_includes_resolved_rejected():
    """--all includes resolved/rejected with resolved_tick and
    rejected_reason."""
    _seeded_store()
    out = _conflicts_output(all_=True)
    assert "#1 [pending]" in out
    assert "#2 [resolved]" in out
    assert "resolved tick 95" in out
    assert "reviewed: complementary, not conflicting" in out
    assert "#3 [rejected]" in out
    assert "resolved tick 98" in out
    assert "rejected: not a conflict" in out
    assert "looks like a conflict, is not" in out


def test_report_dict_exact():
    """The same seeded journal through the pure report function: the
    dict carries the exact numbers the text renders."""
    subject, (r1, r2, r3) = _seeded_store()
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids={r1, r2, r3})
    assert rep["tick"] == 100
    assert rep["journal_present"] is True
    assert rep["counts"] == {"pending": 1, "resolved": 1,
                             "rejected": 1, "total": 3}
    # r1, r2, r3 distinct across the three flags (r2 shared by #1/#2).
    assert rep["distinct_flagged"] == 3
    assert rep["flagged_in_view"] == 3
    flag1 = rep["flags"][0]
    assert flag1["id"] == 1
    assert (flag1["a"], flag1["b"]) == (r1, r2)
    assert (flag1["a_tick"], flag1["b_tick"]) == (10, 20)
    assert flag1["confidence"] == 0.333
    assert flag1["created_tick"] == 86
    assert flag1["age"] == 14
    assert flag1["rationale"] == "r1 and r2 share a subject but disagree"
    assert flag1["status"] == "pending"
    assert rep["flags"][1]["resolved_tick"] == 95
    assert rep["flags"][2]["rejected_reason"] == "not a conflict"


# -- fitness 2: counts exact, live-view measurement -------------------------

def test_flagged_in_view_measured_not_assumed():
    """The in-view count is measured against the passed view ids:
    a flagged record outside the view does not count."""
    _seeded_store()
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids={"experience-999"})
    assert rep["flagged_in_view"] == 0
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=None)
    assert rep["flagged_in_view"] is None
    assert "undefined — no live view passed" in format_conflicts_report(rep)


def test_cli_measures_in_view_from_live_view():
    """End to end: the CLI passes the live view, so every flagged
    record in a small store (all records admitted) counts."""
    subject, (r1, r2, r3) = _seeded_store()
    view_ids = set(subject.workspace.view().record_ids)
    assert {r1, r2, r3} <= view_ids
    out = _conflicts_output()
    assert "distinct flagged records: 3; 3 currently in the live view" in out


def test_distinct_counts_shared_records_once():
    """Two flags over the same pair share both records: distinct is 2,
    not 4."""
    _init_store()
    _write_journal([
        _flag(1, "experience-1", "experience-2", 1, 2, 0.4, 10),
        _flag(2, "experience-2", "experience-1", 2, 1, 0.4, 11),
    ])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["counts"] == {"pending": 2, "resolved": 0,
                             "rejected": 0, "total": 2}
    assert rep["distinct_flagged"] == 2
    assert rep["flagged_in_view"] == 0


# -- fitness 3: fresh store, no journal -------------------------------------

def test_fresh_store_no_journal_line_no_file_created():
    """No proposals journal: explicit line, zero counts, and the
    command creates nothing."""
    _init_store()
    assert not (cli.PROPOSALS / "proposals.json").exists()
    out = _conflicts_output()
    assert "no proposals journal found" in out
    assert ("conflicts (tick 0, 0 pending / 0 resolved / 0 rejected / "
            "0 total flags)") in out
    assert "distinct flagged records: 0; 0 currently in the live view" in out
    assert not (cli.PROPOSALS / "proposals.json").exists(), \
        "conflicts minted a proposals journal on a fresh store"


def test_missing_proposals_dir_also_reports_no_journal():
    """No proposals/ dir at all (not just no file) is the same defined
    case, not a crash."""
    subject = _init_store()
    assert not cli.PROPOSALS.exists()
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 0,
                           view_ids=set())
    assert rep["journal_present"] is False
    assert rep["counts"]["total"] == 0
    assert "no proposals journal found" in format_conflicts_report(rep)


# -- fitness 4: empty journal ------------------------------------------------

def test_empty_journal_defined_output():
    """Journal exists with zero proposals: 'no contradiction flags
    recorded', zero counts."""
    _init_store()
    _write_journal([])
    out = _conflicts_output()
    assert "no contradiction flags recorded" in out
    assert "no proposals journal found" not in out
    assert ("conflicts (tick 0, 0 pending / 0 resolved / 0 rejected / "
            "0 total flags)") in out


# -- fitness 5: malformed journal raises before any output ------------------

def _write_raw_journal(text):
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").write_text(text, encoding="utf-8")


def test_malformed_bad_json_raises():
    _init_store()
    _write_raw_journal("{not json")
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 0)


def test_malformed_wrong_top_level_raises():
    _init_store()
    _write_raw_journal(json.dumps(["a", "list"]))
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 0)
    _write_raw_journal(json.dumps({"seq": 1}))
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 0)


def test_malformed_non_dict_entry_raises():
    _init_store()
    _write_raw_journal(json.dumps(
        {"seq": 1, "proposals": {"1": "not a dict"}}))
    with pytest.raises(ValueError, match="not an object"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 0)


def test_malformed_flag_missing_read_field_raises():
    """A flag missing any field the report reads is malformed."""
    _init_store()
    base = _flag(1, "experience-1", "experience-2", 1, 2, 0.4, 10)
    for missing in ("a", "b", "a_tick", "b_tick", "confidence",
                    "created_tick", "status", "rationale"):
        broken = {k: v for k, v in base.items() if k != missing}
        _write_journal([broken])
        with pytest.raises(ValueError, match="malformed proposals journal"):
            conflicts_report(cli.PROPOSALS / "proposals.json", 0)


def test_malformed_flag_unknown_status_raises():
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="weird")])
    with pytest.raises(ValueError, match="unknown status"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 0)


def test_malformed_raises_before_any_cli_output():
    """At the CLI level: a malformed journal raises with stdout still
    empty — no partial report."""
    _init_store()
    _write_raw_journal("{not json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(ValueError, match="malformed proposals journal"):
            cli.cmd_conflicts(argparse.Namespace(all=False))
    assert buf.getvalue() == "", \
        "malformed journal produced partial output before raising"


# -- fitness 6: read-only sweep, dream isolation ----------------------------

def test_conflicts_changes_nothing():
    """Payload byte-identical across the report; no file created or
    modified in the synthetic tree; no .tmp shadow anywhere.

    Scoped to the report operation itself: cli._subject()
    construction rewrites the SQLite row (regression genome), so the
    before/after snapshots are taken around cmd_conflicts only, after
    construction."""
    subject, _ = _seeded_store()
    tree_before = _tree_bytes()
    tmp_before = set(Path(cli.BASE).rglob("*.tmp"))
    payload_before = json.dumps(subject.inspect(), sort_keys=True)
    out = _conflicts_output()
    assert out  # the report ran
    payload_after = json.dumps(cli._subject().inspect(), sort_keys=True)
    assert payload_after == payload_before, \
        "conflicts changed the store payload"
    assert _tree_bytes() == tree_before, \
        "conflicts created or modified a file in the store tree"
    assert set(Path(cli.BASE).rglob("*.tmp")) == tmp_before, \
        "conflicts left a .tmp shadow in the tree"


def test_dream_ticks_leave_report_inputs_untouched():
    """Dream ticks do not move the tick or the narrative, and running
    the report after them changes nothing.

    Dream ticks legitimately add records (sleep._sleep_tick), so the
    no-write assertion is scoped to the report operation: payload
    snapshotted after the dreams, report run, payload identical."""
    subject, _ = _seeded_store()
    before_tick = subject.engine.state.tick
    for _ in range(3):
        subject.dream_tick()
    assert subject.engine.state.tick == before_tick
    payload_before = json.dumps(subject.inspect(), sort_keys=True)
    out = _conflicts_output()
    assert "age 14 ticks" in out
    assert json.dumps(cli._subject().inspect(), sort_keys=True) \
        == payload_before


# -- fitness 7: determinism ---------------------------------------------------

def test_determinism_byte_identical():
    """Two runs on the same store produce byte-identical text."""
    _seeded_store()
    assert _conflicts_output() == _conflicts_output()
    assert _conflicts_output(all_=True) == _conflicts_output(all_=True)


def test_format_deterministic_on_same_dict():
    """format_conflicts_report is a pure function of the report dict."""
    rep = {"tick": 100, "journal_present": True,
           "journal_path": "/tmp/x/proposals.json",
           "counts": {"pending": 1, "resolved": 0, "rejected": 0,
                      "total": 1},
           "distinct_flagged": 2, "flagged_in_view": 1,
           "flags": [{"id": 7, "a": "experience-1", "b": "experience-2",
                      "a_tick": 5, "b_tick": 9, "confidence": 0.333,
                      "created_tick": 90, "age": 10, "status": "pending",
                      "rationale": "verbatim rationale here",
                      "resolved_tick": None, "rejected_reason": None}]}
    text = format_conflicts_report(rep)
    assert text == format_conflicts_report(rep)
    assert ("  #7 [pending] experience-1 (tick 5) / experience-2 "
            "(tick 9), confidence 0.333, created tick 90, "
            "age 10 ticks: verbatim rationale here") in text
    assert "distinct flagged records: 2; 1 currently in the live view" in text


# -- fitness 8: non-flag proposals ignored ------------------------------------

def test_non_flag_proposals_ignored_never_counted():
    """Dedup/supersede proposals in the same journal are skipped, not
    counted as flags."""
    _init_store()
    dedup = {"id": 5, "kind": "dedup", "a": "experience-1",
             "b": "experience-2", "status": "pending"}
    _write_journal([dedup,
                    _flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10)])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["counts"]["total"] == 1
    assert rep["distinct_flagged"] == 2
    out = _conflicts_output()
    assert "#5" not in out


# -- CLI surface ---------------------------------------------------------------

def test_conflicts_listed_in_help():
    """`mind conflicts --help` lists the command and its --all flag."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as exc:
            cli.main(["conflicts", "--help"])
    assert exc.value.code == 0
    assert "conflicts" in buf.getvalue()
    assert "--all" in buf.getvalue()
