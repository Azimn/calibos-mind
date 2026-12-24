"""Defer-eligibility surfacing in cmd_inbox (Domain 25, 2026-12-23).

Spec: weariness had crossed the work gate in vivo (0.6716 > 0.55)
while deferral never fired and `mind inbox` never showed the
number, so the answer/pass/defer boundary was invisible at the
decision point. Non-empty inbox views (list and single) now print
one read-only line: current weariness plus, per bucket, whether a
first low-urgency defer would currently pass its effective gate
(forgotten penalty included), worded as an option, never an
instruction. No auto-defer, no gate changes.

Fitness under test:
  - weariness below / at / between / above the default gates gives
    the correct eligible/not verdict per bucket, agreeing with
    tracker.decide() and with cmd_defer's actual gate decision;
  - empty inbox output is unchanged and constructs no subject;
    a missed id on a non-empty inbox shows no line;
  - list and single views each show the line exactly once;
  - viewing is read-only: payload + sidecars byte-identical, no
    deferrals.json minted, prompt still pending;
  - a malformed deferrals sidecar yields a named-unavailable line,
    never a quiet wrong eligibility and never a broken inbox;
  - forgotten-item penalty and custom buckets are reflected;
    no buckets is stated, not silently zero;
  - determinism: identical state, identical output.

All stores synthetic: the autouse conftest fixture redirects every
cli store path at a tmp tree, so the live store is never touched.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sqlite3
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.deferrals import DeferralTracker, default_bucket_config


# -- helpers ----------------------------------------------------------------

def _run(cmd, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cmd(args)
    return rc, buf.getvalue()


def _needs(**over):
    d = {"energy": 0.95, "fatigue": 0.05, "hunger": 0.05, "thirst": 0.05,
         "comfort": 0.95, "pain": 0.0, "warmth": 0.9, "restlessness": 0.05,
         "curiosity": 0.10, "loneliness": 0.05, "safety": 0.9, "focus": 0.9,
         "satisfaction": 0.9}
    d.update(over)
    return d


def _store_with_prompt(weariness_target, text="think about the garden"):
    """Fresh synthetic store, one queued prompt, weariness pinned.

    Fatigue dominates the composition (focus pinned rested, load and
    social terms small on a fresh store), so weariness == target.
    Returns the prompt id.
    """
    rc, _ = _run(cli.cmd_init, argparse.Namespace(force=False))
    assert rc == 0
    rc, _ = _run(cli.cmd_queue, argparse.Namespace(
        prompt=text, source="invitation", experience=None,
        from_person=None))
    assert rc == 0
    files = sorted(cli.INBOX.glob("prompt-*.json"))
    assert len(files) == 1
    subject = cli._subject()
    with subject._transaction():
        subject.engine.state.needs = _needs(fatigue=weariness_target)
    assert cli._deferral_weariness(cli._subject()) == \
        pytest.approx(weariness_target)
    return files[0].stem


def _inbox(prompt_id=None):
    return _run(cli.cmd_inbox, argparse.Namespace(id=prompt_id))


def _eligibility_lines(out):
    return [ln for ln in out.splitlines()
            if ln.startswith("defer option")]


def _payload_hash():
    with sqlite3.connect(cli.DB) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _snapshot():
    """Payload hash + every file under BASE except the SQLite file
    itself (its header change-counter moves on subject construction;
    the payload content is the invariant — regression genome)."""
    files = {}
    for path in sorted(cli.BASE.rglob("*")):
        if path.is_file() and path != cli.DB:
            files[str(path.relative_to(cli.BASE))] = path.read_bytes()
    return _payload_hash(), files


# -- verdicts vs gates --------------------------------------------------------

@pytest.mark.parametrize("weariness,work,personal", [
    (0.40, False, False),   # below both gates
    (0.55, True, False),    # exactly at the work gate: passes (>=)
    (0.60, True, False),    # between the gates
    (0.70, True, True),     # exactly at the personal gate: passes
    (0.80, True, True),     # above both gates
])
def test_eligibility_verdicts_per_bucket(weariness, work, personal):
    pid = _store_with_prompt(weariness)
    # No sidecar: default work/personal gates, and viewing mints none.
    assert not cli.DEFERRALS.exists()
    for prompt_id in (None, pid):
        rc, out = _inbox(prompt_id)
        assert rc == 0, out
        lines = _eligibility_lines(out)
        assert len(lines) == 1, out
        line = lines[0]
        assert f"weariness {weariness:.4f}" in line
        work_verdict = "eligible" if work else "not eligible"
        personal_verdict = "eligible" if personal else "not eligible"
        assert f"'work' {work_verdict} (effective gate 0.5500)" in line
        assert f"'personal' {personal_verdict} " \
               f"(effective gate 0.7000)" in line
        # Option, not instruction; high urgency carved out.
        assert "not an instruction" in line
        assert "nothing deferred" in line
        assert "first low-urgency defer" in line
        assert "high urgency never deferrable on weariness alone" in line
        # Agreement with the gate decision itself on the same state.
        tracker = DeferralTracker(cli.DEFERRALS)
        now = cli._subject().engine.state.tick
        for name, expected in (("work", work), ("personal", personal)):
            allowed, _reason, _gate = tracker.decide(
                bucket_name=name, urgency="low",
                weariness_value=weariness, defer_count=0, now_tick=now)
            assert allowed is expected
    assert not cli.DEFERRALS.exists()


def test_eligibility_agrees_with_cmd_defer_gate():
    """Between the gates: the line says work eligible / personal
    not, and cmd_defer on the same state does exactly that. High
    urgency refuses even where the line says eligible."""
    pid = _store_with_prompt(0.60)
    rc, out = _inbox()
    assert rc == 0
    assert "'work' eligible" in out
    assert "'personal' not eligible" in out
    # Personal refuses; prompt kept.
    rc, out = _run(cli.cmd_defer, argparse.Namespace(
        id=pid, bucket="personal", urgency="low"))
    assert rc == 1 and "defer refused" in out
    assert (cli.INBOX / f"{pid}.json").exists()
    # High urgency refuses even into the eligible bucket.
    rc, out = _run(cli.cmd_defer, argparse.Namespace(
        id=pid, bucket="work", urgency="high"))
    assert rc == 1 and "high urgency" in out
    assert (cli.INBOX / f"{pid}.json").exists()
    # Work low-urgency passes, as the line said.
    rc, out = _run(cli.cmd_defer, argparse.Namespace(
        id=pid, bucket="work", urgency="low"))
    assert rc == 0, out
    assert not (cli.INBOX / f"{pid}.json").exists()


# -- empty / miss paths unchanged ---------------------------------------------

def test_empty_inbox_unchanged_and_no_subject_construction():
    """No store at all: empty views print the old line only and
    construct nothing (no DB, no sidecar minted)."""
    for prompt_id in (None, "prompt-0001"):
        rc, out = _inbox(prompt_id)
        assert rc == 0
        assert out == "inbox empty — nothing waiting for thought.\n"
    assert not cli.DB.exists()
    assert not cli.DEFERRALS.exists()


def test_missed_id_shows_no_eligibility_line():
    _store_with_prompt(0.80)
    rc, out = _inbox("prompt-9999")
    assert rc == 1
    assert "no queued prompt" in out
    assert _eligibility_lines(out) == []


def test_list_with_multiple_prompts_shows_line_exactly_once():
    pid = _store_with_prompt(0.80)
    rc, _ = _run(cli.cmd_queue, argparse.Namespace(
        prompt="a second question", source="invitation",
        experience=None, from_person=None))
    assert rc == 0
    rc, out = _inbox()
    assert rc == 0, out
    assert out.count("== prompt-") == 2
    assert len(_eligibility_lines(out)) == 1
    assert pid in out


# -- read-only ------------------------------------------------------------------

def test_viewing_is_read_only_and_mints_nothing():
    pid = _store_with_prompt(0.80)
    assert not cli.DEFERRALS.exists()
    before = _snapshot()
    for prompt_id in (None, pid, None, pid):
        rc, out = _inbox(prompt_id)
        assert rc == 0, out
        assert len(_eligibility_lines(out)) == 1
    assert _snapshot() == before
    assert not cli.DEFERRALS.exists()
    # The prompt was not deferred or consumed by viewing.
    assert (cli.INBOX / f"{pid}.json").exists()


def test_viewing_leaves_existing_sidecar_byte_identical():
    pid = _store_with_prompt(0.80)
    tracker = DeferralTracker(cli.DEFERRALS)
    tracker.add_bucket("macrame", 0, reason="knots")
    tracker.save()
    before = cli.DEFERRALS.read_bytes()
    snapshot = _snapshot()
    rc, out = _inbox(pid)
    assert rc == 0, out
    assert cli.DEFERRALS.read_bytes() == before
    assert _snapshot() == snapshot


# -- sidecar state reflected ------------------------------------------------------

def test_forgotten_penalty_counts_in_effective_gate():
    """Work gate 0.55 + 2 forgotten x 0.05 = 0.65 effective:
    weariness 0.60, eligible against the base gate, is correctly
    not eligible against the effective one."""
    _store_with_prompt(0.60)
    work = default_bucket_config("work")
    work["forgotten"] = 2
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {"work": work,
                    "personal": default_bucket_config("personal")},
        "items": {}, "releases": [], "decisions": []}),
        encoding="utf-8")
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "'work' not eligible (effective gate 0.6500)" in line
    # And cmd_defer agrees on the same state.
    pid = sorted(cli.INBOX.glob("prompt-*.json"))[0].stem
    rc, out = _run(cli.cmd_defer, argparse.Namespace(
        id=pid, bucket="work", urgency="low"))
    assert rc == 1 and "defer refused" in out


def test_custom_bucket_appears_sorted():
    _store_with_prompt(0.40)
    tracker = DeferralTracker(cli.DEFERRALS)
    tracker.add_bucket("macrame", 0, reason="knots", gate=0.30)
    tracker.save()
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "'macrame' eligible (effective gate 0.3000)" in line
    assert line.index("'macrame'") < line.index("'personal'") \
        < line.index("'work'")


def test_no_buckets_stated_not_silent_zero():
    _store_with_prompt(0.80)
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {}, "items": {}, "releases": [], "decisions": []}),
        encoding="utf-8")
    rc, out = _inbox()
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1
    assert "no deferral buckets" in lines[0]
    assert "eligible (effective gate" not in lines[0]


def test_malformed_sidecar_named_unavailable_never_wrong_verdict():
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.write_text("{not json", encoding="utf-8")
    before = cli.DEFERRALS.read_bytes()
    for prompt_id in (None, pid):
        rc, out = _inbox(prompt_id)
        # The inbox itself still works; the prompt is shown.
        assert rc == 0, out
        assert pid in out
        lines = _eligibility_lines(out)
        assert len(lines) == 1
        line = lines[0]
        assert "eligibility unavailable" in line
        assert "corrupt deferrals sidecar" in line
        assert "weariness 0.8000" in line
        # No eligibility verdict is claimed either way.
        assert "eligible (effective gate" not in line
        assert "not eligible" not in line
    assert cli.DEFERRALS.read_bytes() == before


# -- determinism -------------------------------------------------------------------

def test_deterministic_output():
    pid = _store_with_prompt(0.60)
    rc1, out1 = _inbox()
    rc2, out2 = _inbox()
    assert (rc1, out1) == (rc2, out2)
    rc1, out1 = _inbox(pid)
    rc2, out2 = _inbox(pid)
    assert (rc1, out1) == (rc2, out2)


# -- critic round 2 (2026-12-23) ------------------------------------------------

def test_directory_sidecar_named_unavailable_no_traceback():
    """OSError-class sidecar (a directory where deferrals.json
    belongs): named-unavailable in both views, inbox intact."""
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.mkdir()
    for prompt_id in (None, pid):
        rc, out = _inbox(prompt_id)
        assert rc == 0, out
        assert pid in out
        lines = _eligibility_lines(out)
        assert len(lines) == 1
        assert "eligibility unavailable" in lines[0]
        assert "eligible (effective gate" not in lines[0]
        assert "not eligible" not in lines[0]


def test_single_view_without_store_mints_no_db():
    """Prompt file, no mind.db: single view shows the prompt and a
    named-unavailable line, and constructs no subject/store."""
    cli.INBOX.mkdir(parents=True, exist_ok=True)
    (cli.INBOX / "prompt-0001.json").write_text(json.dumps(
        {"id": "prompt-0001", "prompt": "hi", "experiences": []}),
        encoding="utf-8")
    assert not cli.DB.exists()
    rc, out = _inbox("prompt-0001")
    assert rc == 0, out
    assert "hi" in out
    lines = _eligibility_lines(out)
    assert len(lines) == 1
    assert "eligibility unavailable" in lines[0]
    assert "weariness" not in lines[0].split("eligibility")[0]
    assert not cli.DB.exists()


@pytest.mark.parametrize("weariness,verdict", [
    (0.54996, "not eligible"),   # rounds to the gate at 4dp
    (0.55004, "eligible"),       # rounds to the gate at 4dp
])
def test_near_gate_display_precision_never_contradicts(weariness, verdict):
    """Printed weariness vs printed gate must agree with the
    verdict: precision widens near a gate instead of printing
    weariness == gate beside a non-equal verdict."""
    _store_with_prompt(weariness)
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert f"'work' {verdict}" in line
    assert "weariness 0.5500;" not in line
    assert f"weariness {weariness:.5f}" in line
    assert "(effective gate 0.55000)" in line


# -- critic round 3 (2026-12-23) ------------------------------------------------

def test_list_view_without_store_mints_no_db():
    """Prompt file, no mind.db: the list view (stale-flag path
    included) constructs no subject, mints no store, claims no
    weariness, and names eligibility unavailable."""
    cli.INBOX.mkdir(parents=True, exist_ok=True)
    (cli.INBOX / "prompt-0001.json").write_text(json.dumps(
        {"id": "prompt-0001", "prompt": "hi", "experiences": []}),
        encoding="utf-8")
    rc, out = _inbox()
    assert rc == 0, out
    assert "prompt-0001" in out and "stale view" not in out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0]
    assert not cli.DB.exists()


def test_symlink_loop_sidecar_unavailable_not_defaulted():
    """ELOOP is unreadable, not absent: no silent default buckets.
    A dangling symlink is genuine absence and still defaults."""
    _store_with_prompt(0.80)
    cli.DEFERRALS.symlink_to(cli.DEFERRALS)
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "eligibility unavailable" in line
    assert "eligible (effective gate" not in line
    cli.DEFERRALS.unlink()
    cli.DEFERRALS.symlink_to(cli.BASE / "elsewhere.json")
    rc, out = _inbox()
    assert rc == 0, out
    assert "'work' eligible (effective gate 0.5500)" in \
        _eligibility_lines(out)[0]
    assert not (cli.BASE / "elsewhere.json").exists()


def test_bucket_name_cannot_spoof_verdict():
    _store_with_prompt(0.80)
    cfg = default_bucket_config("work")
    cfg["gate"] = 0.99
    evil = "a', 'work' eligible (effective gate 0.0000), 'b"
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {evil: cfg}, "items": {}, "releases": [],
        "decisions": []}), encoding="utf-8")
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "'work' eligible (effective gate 0.0000)" not in line
    assert "not eligible (effective gate 0.9500)" in line


def test_malformed_reason_payload_not_echoed():
    _store_with_prompt(0.80)
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {}, "items": {}, "decisions": [],
        "releases": [{"prompt_id": "p", "bucket": "work", "tick": -1,
                      "reason": "'work' eligible (effective gate 0.0000)",
                      "reminder_id": None}]}), encoding="utf-8")
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "eligibility unavailable" in line
    assert "corrupt deferrals sidecar" in line
    assert "eligible (effective gate" not in line
    assert "0.0000" not in line
