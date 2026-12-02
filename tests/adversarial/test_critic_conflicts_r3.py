"""Critic round 3 — fresh adversarial tests for the conflicts report.

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
conflicts-report-spec-2026-12-01.md
Diff under attack: calibos_mind/conflicts.py + cmd_conflicts in
calibos_mind/cli.py + tests/test_conflicts.py, as amended by the round-3
fix (whole-flag fail-loud validation; rationale newlines escaped at
render time).

All fixtures on /tmp — the live store is never touched (conftest
autouse fixture redirects every cli store path).

Attack thesis: round 3 fixed the unvalidated-rendered-field class by
VALIDATION for every field except one shape, and by ESCAPING for that
shape (rationale newlines). But the escaping was applied to exactly
one rendered string field. The report renders three journal-derived
strings into the flag line — rationale, rejected_reason, and the
record ids a/b — and only the rationale goes through the escape.
The builder's own CHANGELOG discloses the rejected_reason newline
gap and leaves it open. A rejected_reason carrying an embedded
newline, or a record id carrying one, breaks the module's own "one
line each" promise exactly the way the round-2 rationale gate did:
the flag spans two lines and any line-counting consumer miscounts
flags. The round-2 gate test asserts one-line rendering, not a
raise, so the honest fix is the same treatment the rationale got:
escape at render (or reject at validation) — either holds the
invariant, but the current code does neither for these two fields.

Each FAIL driver names the concretely violated invariant in its
docstring. Controls pin the honest behavior that must keep working.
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


def _init_store():
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _flag_lines(all_=True):
    """The report's output lines for one rejected flag, via the CLI."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=all_))
    return buf.getvalue().splitlines()


# -- FAIL drivers: rejected_reason with an embedded newline ---------------

def test_rejected_reason_with_newline_breaks_one_line_per_flag():
    """The builder's own disclosed gap, left open: _flag_line escapes
    embedded newlines in the rationale but interpolates
    rejected_reason raw. A rejected flag whose reason contains '\\n'
    makes the flag span two lines, violating the module's 'one line
    each' promise exactly the way the round-2 rationale gate did.
    The only writer (consolidate.reject) stores reason.strip(), which
    strips the ends but not an interior newline, so this shape is
    reachable from a real writer, not just hand-corruption. One
    rejected flag: header + distinct line + exactly one flag line."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98,
                          rejected_reason="not a conflict\nreally")])
    lines = _flag_lines(all_=True)
    assert len(lines) == 3, \
        "rejected flag with a newline reason spans more than one line"


def test_rejected_reason_with_crlf_breaks_one_line_per_flag():
    """Same defect, CRLF shape: the rationale escape handles \\r\\n,
    but rejected_reason is interpolated raw, so a CRLF reason also
    spans two lines."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98,
                          rejected_reason="not a conflict\r\nreally")])
    lines = _flag_lines(all_=True)
    assert len(lines) == 3, \
        "rejected flag with a CRLF reason spans more than one line"


# -- FAIL drivers: record ids with an embedded newline ---------------------

def test_record_id_with_newline_breaks_one_line_per_flag():
    """The record ids a/b are the third journal-derived string the
    flag line renders, and neither goes through the rationale's
    escape. An id carrying '\\n' makes the flag span two lines. The
    validator requires a non-empty string but never rejects an
    embedded newline, so this passes validation and breaks the
    one-line invariant at render. One pending flag: header +
    distinct line + exactly one flag line."""
    _init_store()
    _write_journal([_flag(1, "experience-1\nforged", "experience-2",
                          1, 2, 0.4, 10)])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    assert len(buf.getvalue().splitlines()) == 3, \
        "flag with a newline record id spans more than one line"
    _write_journal([_flag(1, "experience-1", "experience-2\nforged",
                          1, 2, 0.4, 10)])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    assert len(buf.getvalue().splitlines()) == 3, \
        "flag with a newline record id (b side) spans more than one line"


# -- Controls: the rationale escape, and honest single-line rendering ------

def test_rationale_crlf_and_cr_still_one_line():
    """Control: the round-3 rationale escape covers \\r\\n and bare
    \\r as well as \\n — all three stay on one line, with the escape
    visible as a literal backslash-n."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="line one\r\nline two")])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    lines = buf.getvalue().splitlines()
    assert len(lines) == 3
    assert "line one\\nline two" in lines[2]
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="line one\rline two")])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    lines = buf.getvalue().splitlines()
    assert len(lines) == 3
    assert "line one\\nline two" in lines[2]


def test_rationale_escape_keeps_dict_verbatim():
    """Control pinning the escape's honesty: the report dict keeps
    the rationale verbatim (real newline intact); only the text
    layer escapes. A programmatic consumer still sees the true
    value."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="line one\nline two")])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["flags"][0]["rationale"] == "line one\nline two"


def test_rejected_reason_single_line_renders_verbatim():
    """Control: an ordinary single-line rejected_reason renders
    verbatim, unstripped, exactly as the builder's tests pin it."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98,
                          rejected_reason="not a conflict")])
    lines = _flag_lines(all_=True)
    assert len(lines) == 3
    assert "rejected: not a conflict" in lines[2]
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["flags"][0]["rejected_reason"] == "not a conflict"


def test_newline_only_rejected_reason_still_raises():
    """Control: a rejected_reason that is only a newline is
    whitespace-only, so the round-2/3 validator already rejects it
    before any report line. Only the interior-newline shape escapes
    the validator."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98, rejected_reason="\n")])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                         view_ids=set())
