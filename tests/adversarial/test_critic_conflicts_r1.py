"""Critic round 1 — adversarial tests for the conflicts report (Domain 24).

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
conflicts-report-spec-2026-12-01.md
Diff under attack: calibos_mind/conflicts.py + cmd_conflicts in
calibos_mind/cli.py + tests/test_conflicts.py.

All fixtures on /tmp — the live store is never touched (conftest
autouse fixture redirects every cli store path).

Attack thesis: the report's own discipline is "never presents a field
it did not measure" (module docstring) and the spec's malformed rule is
"entry missing a read field" -> ValueError before any report line.
For a REJECTED flag the report reads rejected_reason and renders it
verbatim into the waker-facing line. The only writer (consolidate.
reject) always sets a non-empty rejected_reason, so a rejected flag
whose rejected_reason is null is corrupt input — yet the validator
allows null and the formatter prints the literal string "None" as the
rejection reason. The symmetric case (accepted flag, null
resolved_tick) IS handled honestly ("resolved tick unknown"), so the
builder considered null for one field and missed it for the other.
That asymmetry is the defect: a waker-facing line asserting the reason
for a rejection is "None".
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
from calibos_mind.conflicts import conflicts_report


def _flag(pid, a, b, a_tick, b_tick, confidence, created_tick,
          status="pending", rationale="RATIONALE", resolved_tick=None,
          rejected_reason=None):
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
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    journal = {"seq": max((e["id"] for e in entries
                           if isinstance(e, dict)), default=0),
               "proposals": {str(e["id"]): e for e in entries
                             if isinstance(e, dict)}}
    (cli.PROPOSALS / "proposals.json").write_text(
        json.dumps(journal, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")


def _write_raw_journal(text):
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").write_text(text, encoding="utf-8")


def _init_store():
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


# -- FAIL driver: rejected flag with a null reason --------------------------

def test_rejected_flag_null_reason_is_malformed():
    """A rejected flag whose rejected_reason is null is corrupt input:
    the only writer (consolidate.reject) always sets a non-empty
    reason, and the report READS rejected_reason for rejected flags.
    It must raise ValueError before any report line — never print the
    literal string 'None' as the waker-facing reason."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98, rejected_reason=None)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                         view_ids=set())
    # CLI level: no partial output, and never a "rejected: None" line.
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(ValueError,
                           match="malformed proposals journal"):
            cli.cmd_conflicts(argparse.Namespace(all=True))
    assert "rejected: None" not in buf.getvalue()
    assert buf.getvalue() == ""


def test_rejected_flag_empty_reason_is_malformed():
    """Same defect, second shape: the only writer (consolidate.reject)
    refuses an empty reason outright, so an empty-string reason in the
    journal is corrupt input, not a reason. Today it renders as the
    degenerate line 'rejected: : <rationale>'."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98, rejected_reason="")])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                         view_ids=set())


# -- Controls: the honest null-handling that already exists ------------------

def test_accepted_flag_null_resolved_tick_reports_unknown():
    """Control: an accepted flag with a null resolved_tick is rendered
    honestly as 'resolved tick unknown', not as 'None'. The rejected-
    reason case must meet the same bar (raise, since a null reason
    cannot be rendered honestly at all)."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="accepted",
                          resolved_tick=None)])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["flags"][0]["resolved_tick"] is None
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=True))
    assert "resolved tick unknown" in buf.getvalue()
    assert "resolved tick None" not in buf.getvalue()


def test_rejected_flag_null_resolved_tick_reports_unknown():
    """Control: a rejected flag with a reason but a null resolved_tick
    renders the tick honestly; only the reason itself is fatal."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=None,
                          rejected_reason="not a conflict")])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=True))
    out = buf.getvalue()
    assert "resolved tick unknown" in out
    assert "rejected: not a conflict" in out


# -- Controls: fail-loud and counting behavior -------------------------------

def test_non_dict_nonflag_entry_still_raises():
    """A non-dict entry is malformed even when it is not a flag: the
    report cannot determine its kind without reading it."""
    _init_store()
    _write_raw_journal(json.dumps(
        {"seq": 2, "proposals": {
            "1": _flag(1, "experience-1", "experience-2", 1, 2,
                       0.4, 10),
            "2": "not a dict"}}))
    with pytest.raises(ValueError, match="not an object"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 100)


def test_flag_same_record_both_sides_counts_once():
    """A flag over (r, r) contributes one distinct flagged record."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-1", 1, 1,
                          0.4, 10)])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids={"experience-1"})
    assert rep["distinct_flagged"] == 1
    assert rep["flagged_in_view"] == 1


def test_pending_flag_stale_resolved_tick_not_shown():
    """A pending flag carrying a resolved_tick (stale writer state)
    never shows it: the line is pending-only fields."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="pending",
                          resolved_tick=99)])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    assert "resolved tick" not in buf.getvalue()


def test_cli_main_conflicts_end_to_end():
    """`mind conflicts` through the real argparse entry, not just the
    direct cmd_conflicts call."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10)])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main(["conflicts"])
    out = buf.getvalue()
    assert "1 pending / 0 resolved / 0 rejected / 1 total flags" in out
    assert "#1 [pending]" in out
