"""Tests for the self-model calibration report (Domain 1).

Spec: proposals/2026-11-29-selfmodel-calibration-report.md
All fixtures on /tmp — the live store is never touched (conftest
autouse fixture redirects every cli store path).

The mechanism: calibos_mind/selfmodel.py — a read-only report
consolidating drift (reused computation), narrative claims with
staleness, realization follow-through (reused followthrough.report()),
self-monitoring marker mention counts over first_person text only, and
first-person coverage. `mind selfmodel` owns no state: no sidecar, no
file, no mutation.

Fitness functions under test:
  1. Seeded store with known claims (one fresh, one stale by exactly
     N ticks), known realization rows (one measurable tv 0.25, one
     insufficient-window), and known marker mentions -> every reported
     number exact, staleness arithmetic exact, "no follow-through
     data" line absent when the sidecar exists and present when it
     does not.
  2. Fresh store -> defined output ("no narrative claims",
     "no follow-through data", 0 markers, 0 missing first-person),
     no crash, no sidecar minted.
  3. Marker counts: a record mentioning `self-deception` twice still
     counts once per record; a mention in a concept list or
     generated_by field does NOT count (first_person text only).
  4. Read-only sweep: payload byte-identical, no file created or
     modified, no sidecar minted. Dream ticks leave the report's
     inputs untouched (command is read-only; the no-write assertion
     is scoped to the report operation — dream ticks themselves
     legitimately add records, see sleep._sleep_tick).
  5. Determinism: two runs on the same store produce byte-identical
     text.
  6. Malformed store: missing workspace/records raises, never a
     quiet zero.
  7. Full suite green (run separately).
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
from digital_subject.models import NarrativeClaim

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.followthrough import FollowthroughTracker, report as ft_report
from calibos_mind.interoception import mint_realization
from calibos_mind.selfmodel import (
    MARKERS,
    count_markers,
    count_missing_first_person,
    format_report,
    selfmodel_report,
)


def _tmp():
    return Path(tempfile.mkdtemp(prefix="selfmodel-test-"))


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


def _seed_claim(subject, key, proposition, confidence, valence,
                updated_tick):
    """One narrative claim via the engine state, inside a transaction."""
    with subject._transaction():
        subject.engine.state.narrative[key] = NarrativeClaim(
            key, proposition, confidence, valence, ("mem-1",),
            updated_tick)


def _mint(subject, need, swing, conv):
    """One realization record via the canonical mint path."""
    event = {"need": need, "swing_tick": swing, "swing_felt": 0.9,
             "swing_actual": 0.5, "gap_max": 0.4, "conv_tick": conv}
    with subject._transaction():
        return mint_realization(subject, event)


def _add_record(subject, source, text, **kw):
    """One plain record via the subject's normal record-append path."""
    with subject._transaction():
        return subject._add(source, text, generated_by="authored",
                            available_to_cognition=True,
                            salience=0.5, intensity=0.5, **kw)


def _fill(start, end, action):
    """[[tick, action], ...] for ticks start..end inclusive."""
    return [[t, action] for t in range(start, end + 1)]


def _write_sidecar(path: Path, rows: list) -> None:
    path.write_text(json.dumps(rows), encoding="utf-8")


def _selfmodel_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_selfmodel(argparse.Namespace())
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
    """Store at tick 100: one fresh claim (staleness 0), one stale by
    exactly 60 ticks, one measurable realization (tv 0.25), one
    insufficient-window realization, and marker-bearing records."""
    subject = _init_store()
    _set_tick(subject, 100)
    _seed_claim(subject, "pattern:comfort",
                "Experiences involving comfort have generally made my "
                "life feel safer.", 0.5, 0.2, 100)
    _seed_claim(subject, "pattern:social",
                "Experiences involving social keep returning, though I "
                "have not settled what they mean.", 0.75, 0.0, 40)
    _mint(subject, "comfort", swing=21, conv=40)
    _mint(subject, "curiosity", swing=1000, conv=1001)
    rows = (_fill(1, 10, "approach") + _fill(11, 20, "seek_contact")
            + _fill(21, 40, "explore")
            + _fill(41, 55, "approach") + _fill(56, 60, "seek_contact"))
    _write_sidecar(cli.FOLLOWTHROUGH, rows)
    _add_record(subject, "temporal",
                "I felt embarrassed about forgetting, and embarrassed "
                "again about the same forgetting.")
    _add_record(subject, "temporal",
                "I wonder whether I am rationalizing this choice.")
    _add_record(subject, "temporal",
                "A clean record with no markers at all.")
    return subject


# -- fitness 1: seeded store, every number exact --------------------------

def test_seeded_store_numbers_exact():
    """Known claims, realizations, and markers -> every reported
    number exact; staleness arithmetic exact; the follow-through
    line present because the sidecar exists."""
    _seeded_store()
    out = _selfmodel_output()
    assert "selfmodel (tick 100," in out
    # Claims: fresh (staleness 0) and stale by exactly 60 ticks.
    assert ("  pattern:comfort: confidence 0.5, valence 0.2, updated "
            "tick 100, stale 0 ticks") in out
    assert ("  pattern:social: confidence 0.75, valence 0.0, updated "
            "tick 40, stale 60 ticks") in out
    assert "no narrative claims" not in out
    # Follow-through: 2 realizations, 1 measurable tv 0.25, 1
    # insufficient-window; mean over the measurable only.
    assert ("follow-through: 2 realization(s), mean tv distance 0.25 "
            "over 1 measurable (1 insufficient-window)") in out
    assert "no follow-through data" not in out
    # Markers: embarrass mentioned twice in ONE record -> counts once;
    # rationalizing matches the rationaliz marker once.
    assert "  embarrass: 1 record(s)" in out
    assert "  rationaliz: 1 record(s)" in out
    assert "  self-decept: 0 record(s)" in out
    assert "  defensive: 0 record(s)" in out
    assert "  blind spot: 0 record(s)" in out
    # The label check: mentions, never felt states.
    assert "text mentions, NOT felt states" in out
    # First-person coverage: every seeded record carries text.
    assert "missing first-person text" in out
    assert " 0 of " in out.split("missing first-person text")[0][-40:]


def test_seeded_store_report_dict_exact():
    """The same seeded store through the pure report function: the
    dict carries the exact numbers the text renders."""
    subject = _seeded_store()
    from calibos_mind.drift import drift_report
    state = subject.inspect()
    rep = selfmodel_report(
        state, drift_report(state, subject.workspace.salience_tracker),
        ft_report(subject, FollowthroughTracker(cli.FOLLOWTHROUGH)), True)
    assert rep["tick"] == 100
    assert rep["n_records"] == len(state["workspace"]["records"])
    claims = {c["key"]: c for c in rep["claims"]}
    assert claims["pattern:comfort"]["staleness"] == 0
    assert claims["pattern:social"]["staleness"] == 60
    assert claims["pattern:comfort"]["confidence"] == 0.5
    assert claims["pattern:social"]["valence"] == 0.0
    assert rep["markers"] == {"embarrass": 1, "self-decept": 0,
                              "rationaliz": 1, "defensive": 0,
                              "blind spot": 0}
    assert rep["missing_first_person"] == 0
    assert rep["followthrough"]["mean_tv"] == 0.25
    assert rep["followthrough"]["measurable"] == 1
    assert rep["followthrough"]["insufficient"] == 1
    assert rep["has_followthrough"] is True


# -- fitness 2: fresh store -> defined output, no sidecar minted -----------

def test_fresh_store_defined_output_no_sidecar():
    """Fresh store: 'no narrative claims', 'no follow-through data',
    0 markers, 0 missing first-person; no crash, no sidecar minted."""
    _init_store()
    assert not cli.FOLLOWTHROUGH.exists()
    out = _selfmodel_output()
    assert "narrative claims: none — no narrative claims yet" in out
    assert ("follow-through: no follow-through data — the tracker has "
            "not run yet") in out
    for marker in MARKERS:
        assert f"  {marker}: 0 record(s)" in out
    assert "missing first-person text" in out
    assert not cli.FOLLOWTHROUGH.exists(), \
        "selfmodel minted a followthrough sidecar on a fresh store"


def test_absent_sidecar_line_present_with_claims_but_no_tracker():
    """Claims exist but the tracker never ran: the follow-through line
    still says 'no follow-through data', never a fabricated zero."""
    subject = _init_store()
    _set_tick(subject, 10)
    _seed_claim(subject, "pattern:comfort", "Comfort matters.", 0.5,
                0.1, 10)
    out = _selfmodel_output()
    assert "no follow-through data" in out
    assert "mean tv distance" not in out


# -- fitness 3: marker counting rules ---------------------------------------

def test_marker_counts_records_not_occurrences_and_text_only():
    """Per-record counting and first_person-only scope, at the pure
    function level (including records a mint path cannot build)."""
    records = [
        {"first_person": "self-deception self-deception self-deception",
         "concepts": [], "generated_by": "cognition"},
        {"first_person": "A clean thought.",
         "concepts": ("embarrass", "blind spot"), "generated_by": "defensive"},
        {"first_person": "I feel EMBARRASSED and a blind spot in my view.",
         "concepts": [], "generated_by": "cognition"},
        {"first_person": None, "concepts": ("rationaliz",),
         "generated_by": "rationalization"},
        {"concepts": [], "generated_by": "cognition"},
    ]
    counts = count_markers(records)
    assert counts == {"embarrass": 1, "self-decept": 1, "rationaliz": 0,
                      "defensive": 0, "blind spot": 1}, counts
    # The concept/generated_by mention in row 2 and the None-text rows
    # count toward no marker; missing first_person counts separately.
    assert count_missing_first_person(records) == 2


def test_marker_case_insensitive():
    """EMBARRASSED (upper case) still counts — matching is casefolded."""
    records = [{"first_person": "I was EMBARRASSED."}]
    assert count_markers(records)["embarrass"] == 1


# -- fitness 4: read-only sweep, dream isolation ----------------------------

def test_selfmodel_changes_nothing():
    """Payload byte-identical across the report; no file created or
    modified in the synthetic tree; no sidecar minted.

    Scoped to the report operation itself: cli._subject()
    construction rewrites the SQLite row (regression genome), so the
    before/after snapshots are taken around cmd_selfmodel only, after
    construction."""
    subject = _seeded_store()
    tree_before = _tree_bytes()
    payload_before = json.dumps(subject.inspect(), sort_keys=True)
    out = _selfmodel_output()
    assert out  # the report ran
    payload_after = json.dumps(cli._subject().inspect(), sort_keys=True)
    assert payload_after == payload_before, \
        "selfmodel changed the store payload"
    assert _tree_bytes() == tree_before, \
        "selfmodel created or modified a file in the store tree"


def test_dream_ticks_leave_report_inputs_untouched():
    """Dream ticks do not move the tick or the narrative claims, and
    running the report after them changes nothing.

    Dream ticks legitimately add records (sleep._sleep_tick), so the
    no-write assertion is scoped to the report operation: payload
    snapshotted after the dreams, report run, payload identical."""
    subject = _seeded_store()
    before_claims = {k: (c.confidence, c.valence, c.updated_tick)
                     for k, c in
                     subject.engine.state.narrative.items()}
    before_tick = subject.engine.state.tick
    for _ in range(3):
        subject.dream_tick()
    assert subject.engine.state.tick == before_tick
    assert {k: (c.confidence, c.valence, c.updated_tick)
            for k, c in
            subject.engine.state.narrative.items()} == before_claims
    payload_before = json.dumps(subject.inspect(), sort_keys=True)
    out = _selfmodel_output()
    assert "stale 60 ticks" in out
    assert json.dumps(cli._subject().inspect(), sort_keys=True) \
        == payload_before


# -- fitness 5: determinism -------------------------------------------------

def test_determinism_byte_identical():
    """Two runs on the same store produce byte-identical text."""
    _seeded_store()
    assert _selfmodel_output() == _selfmodel_output()


def test_format_deterministic_on_same_dict():
    """format_report is a pure function of the report dict."""
    rep = {"tick": 100, "n_records": 3,
           "drift": {"ratio": {"R": 0.75},
                     "trigger_kl": {"ok": True, "kl": 0.123456,
                                    "n_recent": 10, "n_baseline": 40}},
           "claims": [{"key": "pattern:comfort", "proposition": "P.",
                       "confidence": 0.5, "valence": 0.2,
                       "updated_tick": 100, "staleness": 0}],
           "followthrough": None, "has_followthrough": False,
           "markers": {m: 0 for m in MARKERS},
           "missing_first_person": 0}
    assert format_report(rep) == format_report(rep)
    text = format_report(rep)
    assert "R = 0.750" in text
    assert "trigger KL (recent 10 vs prior 40): 0.1235 nats" in text
    assert "no follow-through data" in text


def test_drift_undefined_and_kl_unscored_render_honestly():
    """R None and an unscored KL render as undefined/not-scored,
    never as quiet zeros."""
    rep = {"tick": 0, "n_records": 0,
           "drift": {"ratio": {"R": None},
                     "trigger_kl": {"ok": False,
                                    "reason": "insufficient trigger "
                                    "history: 0 cognition triggers, "
                                    "need >= 10 to score (window 10)"}},
           "claims": [], "followthrough": None,
           "has_followthrough": False,
           "markers": {m: 0 for m in MARKERS},
           "missing_first_person": 0}
    text = format_report(rep)
    assert "R: undefined" in text
    assert "trigger KL: not scored — insufficient trigger history" in text
    assert "no narrative claims" in text


# -- fitness 6: malformed store raises --------------------------------------

def test_missing_workspace_records_raises():
    """A missing workspace/records section is malformed and raises —
    never a quiet zero."""
    good_drift = {"ratio": {"R": 0.5},
                  "trigger_kl": {"ok": False, "reason": "x"}}
    with pytest.raises(ValueError, match="missing workspace/records"):
        selfmodel_report({}, good_drift, None, False)
    with pytest.raises(ValueError, match="missing workspace/records"):
        selfmodel_report({"workspace": {}}, good_drift, None, False)
    with pytest.raises(ValueError, match="not a list"):
        selfmodel_report({"workspace": {"records": "nope"}},
                         good_drift, None, False)


def test_missing_narrative_raises():
    """A missing engine/narrative section is malformed and raises."""
    good_drift = {"ratio": {"R": 0.5},
                  "trigger_kl": {"ok": False, "reason": "x"}}
    state = {"workspace": {"records": []}, "engine": {"tick": 0}}
    with pytest.raises(ValueError, match="missing engine/narrative"):
        selfmodel_report(state, good_drift, None, False)


def test_genuinely_empty_records_reports_zero():
    """A genuinely empty records list reports zero counts with the
    'no ...' lines — the only honest zero."""
    state = {"workspace": {"records": []},
             "engine": {"tick": 0, "narrative": {}}}
    good_drift = {"ratio": {"R": None},
                  "trigger_kl": {"ok": False, "reason": "x"}}
    rep = selfmodel_report(state, good_drift, None, False)
    assert rep["n_records"] == 0
    assert rep["claims"] == []
    assert rep["missing_first_person"] == 0
    assert all(v == 0 for v in rep["markers"].values())
    assert "no narrative claims" in format_report(rep)


# -- CLI surface --------------------------------------------------------------

def test_selfmodel_listed_in_help():
    """`mind selfmodel --help` lists the command."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as exc:
            cli.main(["selfmodel", "--help"])
    assert exc.value.code == 0
    assert "selfmodel" in buf.getvalue()
