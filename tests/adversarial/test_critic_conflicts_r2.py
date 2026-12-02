"""Critic round 2 — fresh adversarial tests for the conflicts report.

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
conflicts-report-spec-2026-12-01.md
Diff under attack: calibos_mind/conflicts.py + cmd_conflicts in
calibos_mind/cli.py + tests/test_conflicts.py, as amended by the round-2
fix (rejected flags now require a non-empty rejected_reason).

All fixtures on /tmp — the live store is never touched (conftest
autouse fixture redirects every cli store path).

Attack thesis: round 1 fixed exactly one vacuous rendered field
(rejected_reason). The same class survives in every other field the
report prints. The only writer (calibos_mind/consolidate.py) pins
what a real journal can contain, and the report's own discipline is
"never presents a number it did not measure" (module docstring) and
"one line each" (module docstring). Grounded writer guarantees,
verified in consolidate.py:

- _mint clamps confidence: round(min(1.0, max(0.0, confidence)), 3)
  (line 873) — a real confidence is always finite and in [0, 1].
- rationale is always a non-empty single-line template built from
  record ids and percentages (emit sites at lines 1015, 1081, 1107)
  — never empty, never whitespace-only, never multi-line.
- a / b are always real record ids (a.id / b.id) — never empty.
- every minted entry carries kind in KINDS (line 158) — an entry
  with no kind, or a non-string kind, is corrupt input, and silently
  skipping it undercounts flags: the exact failure mode (flags the
  waker never sees) this instrument exists to fix.
- reject() refuses a blank reason and stores reason.strip()
  (lines 1232, 1242) — the round-2 fix's premise, re-verified here
  for the whitespace-only shape round 1 never tested.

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
from calibos_mind.conflicts import conflicts_report, format_conflicts_report


def _flag(pid, a, b, a_tick, b_tick, confidence, created_tick,
          status="pending", rationale="RATIONALE", resolved_tick=None,
          rejected_reason=None, kind="contradiction-flag"):
    entry = {
        "id": pid, "kind": kind, "a": a, "b": b,
        "winner": None, "loser": None, "rationale": rationale,
        "reason": "", "confidence": confidence,
        "a_hash": "a" * 32, "b_hash": "b" * 32,
        "a_tick": a_tick, "b_tick": b_tick, "status": status,
        "created_tick": created_tick, "resolved_tick": resolved_tick,
        "rejected_reason": rejected_reason,
    }
    return entry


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


def _report():
    return conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                             view_ids=set())


# -- FAIL drivers: confidence the writer can never produce ---------------

def test_confidence_nan_is_malformed():
    """json.loads accepts bare NaN (default parse_constant), and
    _is_number(nan) is True, so a NaN confidence renders as the
    waker-facing fact 'confidence nan'. The only writer clamps every
    confidence to finite [0, 1] (consolidate._mint), so NaN is corrupt
    input, not a measurement. The report must raise, never print nan
    as a confidence."""
    _init_store()
    _write_raw_journal(json.dumps(
        {"seq": 1, "proposals": {"1": _flag(
            1, "experience-1", "experience-2", 1, 2, 0.4, 10)}})
        .replace("0.4", "NaN"))
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_confidence_infinity_is_malformed():
    """Same class, second shape: Infinity parses, passes _is_number,
    and renders as 'confidence inf'."""
    _init_store()
    _write_raw_journal(json.dumps(
        {"seq": 1, "proposals": {"1": _flag(
            1, "experience-1", "experience-2", 1, 2, 0.4, 10)}})
        .replace("0.4", "Infinity"))
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_confidence_out_of_range_is_malformed():
    """A confidence of 2.5 or -0.5 renders as fact ('confidence 2.5')
    although the only writer clamps to [0, 1] — no real flag can carry
    it. A report that prints it asserts a measurement that cannot
    exist."""
    _init_store()
    for bad in (2.5, -0.5):
        _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                              bad, 10)])
        with pytest.raises(ValueError,
                           match="malformed proposals journal"):
            _report()


# -- FAIL drivers: rationale the writer can never produce -----------------

def test_empty_rationale_is_malformed():
    """A flag whose rationale is '' renders the degenerate line
    '...age 14 ticks: ' with nothing after the colon — the field the
    waker needs to adjudicate is absent, presented as if present.
    The only writer always mints a non-empty templated rationale, so
    an empty one is corrupt input, same class as round 1's null
    rejected_reason."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="")])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_whitespace_rationale_is_malformed():
    """Same defect, whitespace shape: rationale '   ' passes the
    isinstance(str) check and renders as trailing whitespace."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="   ")])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_rationale_with_newline_breaks_one_line_per_flag():
    """The module promises one line per flag, and the spec says one
    line carrying the rationale verbatim. A rationale containing '\\n'
    makes the flag span two lines, so any line-counting consumer
    miscounts flags. The only writer's rationales are single-line
    templates, so a multi-line rationale is corrupt input — and the
    report currently renders it verbatim across lines instead of
    raising."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, rationale="line one\nline two")])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=False))
    # One pending flag: header + distinct line + exactly one flag line.
    assert len(buf.getvalue().splitlines()) == 3, \
        "flag with a newline rationale spans more than one line"


# -- FAIL drivers: record ids the writer can never produce ----------------

def test_empty_record_id_is_malformed():
    """A flag with a == '' renders ' (tick 1) / ...' — a flag line
    naming no record. The only writer always sets real record ids,
    so an empty id is corrupt input, same class as round 1."""
    _init_store()
    _write_journal([_flag(1, "", "experience-2", 1, 2, 0.4, 10)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()
    _write_journal([_flag(1, "experience-1", "", 1, 2, 0.4, 10)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


# -- FAIL drivers: kind-less entries silently skipped ---------------------

def test_flag_shaped_entry_missing_kind_is_malformed():
    """An entry carrying every flag field but no 'kind' is silently
    skipped by the `entry.get('kind') != FLAG_KIND` filter: the report
    says 0 flags with no error. The only writer always sets kind, so
    a kind-less entry is malformed — and a silently skipped flag is
    the exact failure mode (flags the waker never sees) this
    instrument exists to fix. The fail-loud rule covers entries
    missing a field the report reads, and the report reads 'kind' to
    decide what an entry is."""
    _init_store()
    entry = _flag(1, "experience-1", "experience-2", 1, 2, 0.4, 10)
    del entry["kind"]
    _write_journal([entry])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_flag_shaped_entry_non_string_kind_is_malformed():
    """Same class: kind=5 is neither a flag nor a known non-flag kind,
    and is silently skipped today."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, kind=5)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


# -- Round-2 fix verification: whitespace-only rejected_reason ------------

def test_rejected_flag_whitespace_only_reason_is_malformed():
    """Round 1 tested null and '' but never whitespace-only. The
    round-2 fix claims .strip() closes this shape too: verify cold,
    at the report level and at the CLI level with no partial output."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98, rejected_reason="   ")])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(ValueError,
                           match="malformed proposals journal"):
            cli.cmd_conflicts(argparse.Namespace(all=True))
    assert buf.getvalue() == ""


def test_rejected_flag_padded_reason_prints_verbatim():
    """Control pinning the strip question the brief asked about: a
    rejected flag with a padded-but-nonempty reason ('  not a
    conflict  ') is rendered unstripped, i.e. verbatim like the
    rationale. The only writer stores a stripped reason, so this
    shape is non-canonical input, but verbatim is the honest
    rendering — the report must not silently rewrite a field it was
    given. This test pins that behavior; it passes today."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="rejected",
                          resolved_tick=98,
                          rejected_reason="  not a conflict  ")])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_conflicts(argparse.Namespace(all=True))
    assert "rejected:   not a conflict  " in buf.getvalue()


# -- Controls: honest paths that must keep working -------------------------

def test_confidence_boundaries_accepted():
    """The writer's clamp endpoints: 0.0 and 1.0 are real confidences
    and must render."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.0, 10),
                    _flag(2, "experience-1", "experience-2", 1, 2,
                          1.0, 10)])
    rep = _report()
    assert rep["counts"]["total"] == 2
    assert rep["flags"][0]["confidence"] == 0.0
    assert rep["flags"][1]["confidence"] == 1.0


def test_bool_confidence_and_bool_tick_raise():
    """Bools are not numbers/ticks: confidence True and tick True
    must raise, not render as 1."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          True, 10)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()
    with pytest.raises(ValueError, match="malformed tick"):
        conflicts_report(cli.PROPOSALS / "proposals.json", True)


def test_non_string_rejected_reason_on_non_rejected_flag_raises():
    """The elif branch: a pending/accepted flag carrying a non-string
    rejected_reason is malformed even though the reason is never
    rendered for those statuses — a corrupt journal is corrupt."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 10, status="pending",
                          rejected_reason=5)])
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_proposals_json_as_directory_raises():
    """proposals.json as a directory: the OSError path must surface
    as the same malformed-journal ValueError, not a raw OSError."""
    _init_store()
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").mkdir(exist_ok=True)
    with pytest.raises(ValueError, match="malformed proposals journal"):
        _report()


def test_negative_age_is_honest_arithmetic():
    """Control documenting the boundary: a created_tick in the future
    yields a negative age, which is exactly tick minus created_tick
    as the spec defines it. The writer can never mint it
    (created_tick is always the current tick), but the report's
    arithmetic itself is honest — this is a note, not a defect."""
    _init_store()
    _write_journal([_flag(1, "experience-1", "experience-2", 1, 2,
                          0.4, 150)])
    rep = conflicts_report(cli.PROPOSALS / "proposals.json", 100,
                           view_ids=set())
    assert rep["flags"][0]["age"] == -50
