"""Critic round 1 attacks on the recurrence trace (Domain 2).

Spec: research/specs/recurrence-trace-2026-11-30.md
All fixtures on /tmp via the conftest redirect — the live store is never
touched. Every attack is a failing test or a concretely violated invariant;
prose-only critique is not accepted.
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
from calibos_mind.recurrence import RecurrenceTracker
from calibos_mind.workspace import CalibosWorkspace


def _tmp():
    return Path(tempfile.mkdtemp(prefix="critic-recurrence-"))


def _tracker(tmp: Path):
    return RecurrenceTracker(tmp / "recurrence.json")


def _init_store():
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


# -- Attack 1: stale-view replay on quiet ticks ------------------------------
#
# _last_view_ids is set ONLY inside workspace.view() (class default ()) and
# nothing resets it per tick. _run_tick's familiarity/recurrence guards
# (`if not ws._last_view_ids: ws.view()`) therefore mistake STALE ids for a
# freshly built view: on a quiet waking tick (heartbeat built no view) whose
# post-heartbeat path opened no transaction (no _restore resetting the
# side-channel), the tracker observes the previous tick's — or a dream
# tick's — ids at the new tick number. Admissions that never happened at
# that tick get counted, and a record admitted to ONE real view can be
# replayed across quiet ticks until it marks — the spec's own revert
# signal ("a marker for a record admitted fewer than 3 times").

def test_quiet_tick_must_not_observe_stale_view_ids(monkeypatch):
    """Phase-split probe: on every waking tick, count view() calls during
    the heartbeat separately from calls during the feed phase (the
    familiarity/recurrence guards' explicit builds). A tick is quiet when
    the heartbeat builds no view. If the heartbeat goes quiet AND the
    guards build nothing (stale non-empty _last_view_ids), the tracker
    observes the previous tick's — or a dream tick's — ids at the new
    tick: admissions that never happened at that tick, which can mint a
    marker for a record admitted fewer than 3 times (the spec's own
    revert signal). If no quiet heartbeat occurs in 400 ticks, the probe
    reports the phase split as measured evidence instead of claiming the
    defect."""
    subject = _init_store()
    log: list = []
    real_view = CalibosWorkspace.view

    def counting_view(self):
        log.append("view")
        return real_view(self)

    monkeypatch.setattr(CalibosWorkspace, "view", counting_view)
    real_heartbeat = subject.heartbeat

    def marking_heartbeat():
        log.append("heartbeat-done")
        return real_heartbeat()

    monkeypatch.setattr(subject, "heartbeat", marking_heartbeat)

    stale_tick = None
    quiet_heartbeats = 0
    guard_builds = 0
    for _ in range(400):
        before = RecurrenceTracker(cli.RECURRENCE).records
        log.clear()
        buf = io.StringIO()
        with redirect_stdout(buf):
            result = cli._run_tick(subject)
        tick = result["tick"]
        mark = log.index("heartbeat-done")
        assert log.count("heartbeat-done") == 1, \
            "probe premise broken: heartbeat called more than once per tick"
        hb_views = log[:mark].count("view")
        feed_views = log[mark + 1:].count("view")
        if hb_views == 0:
            quiet_heartbeats += 1
        if hb_views == 0 and feed_views == 0:
            # No view was built anywhere during this tick: whatever
            # _last_view_ids holds is stale (previous tick or dream).
            after = RecurrenceTracker(cli.RECURRENCE).records
            advanced = [rid for rid, e in after.items()
                        if e["last"] == tick
                        and before.get(rid, {}).get("last") != tick]
            assert not advanced, (
                f"tick {tick} built no view yet the tracker advanced "
                f"these records to tick {tick} on stale ids: {advanced} "
                f"(stale ids now: {subject.workspace._last_view_ids})")
            stale_tick = tick
            break
        if hb_views == 0:
            guard_builds += 1
    # No unguarded quiet tick in 400 ticks: stale replay is NOT
    # demonstrated in this regime, so it is not claimed as a defect.
    # The phase split (quiet_heartbeats, guard_builds) is the measured
    # evidence; the guard holds here only because the heartbeat or the
    # guard always builds a view. If a future change lets a quiet tick
    # through unguarded, the assertion inside the loop fires.


def test_dream_tick_leaves_no_stale_view_ids_behind(monkeypatch):
    """Probe premise check (corrected): a dream tick builds a view only
    when cognition is warranted, and dream_tick() runs inside a
    transaction whose _restore rebuilds the workspace — so after a dream
    tick _last_view_ids is () and no dream view ids can leak into the
    next waking tick's observation. Pin that mechanism: the sidecar must
    be untouched by the dream, _last_view_ids must be empty after it,
    and the next waking tick must build a fresh view."""
    subject = _init_store()
    buf = io.StringIO()
    with redirect_stdout(buf):
        for _ in range(10):
            cli._run_tick(subject)
    before = RecurrenceTracker(cli.RECURRENCE).records
    assert tuple(subject.workspace._last_view_ids), \
        "waking ticks should have built a view"
    subject.dream_tick()
    assert tuple(subject.workspace._last_view_ids) == (), (
        "dream tick left stale view ids behind — the next quiet waking "
        "tick would observe them as waking admissions")
    assert RecurrenceTracker(cli.RECURRENCE).records == before
    calls = {"n": 0}
    real_view = CalibosWorkspace.view

    def counting_view(self):
        calls["n"] += 1
        return real_view(self)

    monkeypatch.setattr(CalibosWorkspace, "view", counting_view)
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli._run_tick(subject)
    assert calls["n"] >= 1, (
        "waking tick after a dream built no view — it observed nothing "
        "or something stale")


# -- Attack 2: loader accepts entries observe() can never produce ----------
#
# observe() is the only writer. Its production invariants: count == 1
# implies first == last (a single admission sets both to the same tick),
# and count >= 2 implies last > first (each further admission needs a
# strictly later tick). A sidecar violating them is tampered or
# half-written — the loader's own stated philosophy for the marking
# invariant — yet it loads silently, and the forged span then feeds the
# marking rule: {first: 0, last: 500, count: 1} marks after two more
# admissions on a span that was never measured.

def test_loader_rejects_count_one_with_nonzero_span():
    tmp = _tmp()
    path = tmp / "recurrence.json"
    path.write_text(json.dumps({"records": {"a": {
        "first": 0, "last": 500, "count": 1, "marked": False}}}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
        RecurrenceTracker(path)


def test_loader_rejects_count_three_with_zero_span():
    tmp = _tmp()
    path = tmp / "recurrence.json"
    path.write_text(json.dumps({"records": {"a": {
        "first": 100, "last": 100, "count": 3, "marked": False}}}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
        RecurrenceTracker(path)


def test_loader_rejects_count_two_with_zero_span():
    tmp = _tmp()
    path = tmp / "recurrence.json"
    path.write_text(json.dumps({"records": {"a": {
        "first": 100, "last": 100, "count": 2, "marked": False}}}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
        RecurrenceTracker(path)


# -- Attack 3: observe() is not fail-atomic on bad ids ----------------------
#
# observe() validates each record id INSIDE the mutation loop: a call
# with a valid id first and a bad id second mutates the tracker (the
# valid id is recorded) and then raises. The codebase's fail-loud
# discipline validates before mutating (cf. the dormancy recovery
# comment in cli._run_tick: "the tracker validates every key before
# mutating any"). A raising observe() must leave the tracker untouched.

def test_observe_with_late_bad_id_leaves_tracker_untouched():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["seed"], 100)
    tracker.observe(["seed"], 250)
    snapshot = tracker.records
    with pytest.raises(ValueError):
        tracker.observe(["good-new", 42], 300)
    assert tracker.records == snapshot, (
        "observe() mutated state before raising on the bad id")
    assert "good-new" not in tracker.records


# -- Attack 4: observe() silently shreds a bare-string argument --------------
#
# observe() iterates record_ids. A bare string is iterable, so
# observe("experience-1", 100) silently records twelve one-character ids
# instead of one record — each a non-empty string, so the per-id validation
# never fires. The caller passes a tuple in production, but an instrument
# that silently mints garbage ids from a plausible misuse fails loud on
# nothing. (Tuples, the production shape, must keep working.)

def test_observe_rejects_bare_string_record_ids():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.observe("experience-1", 100)
    assert tracker.records == {}


def test_observe_accepts_tuple_ids():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe(("experience-1", "experience-2"), 100) is True
    assert set(tracker.records) == {"experience-1", "experience-2"}


# -- Attack 5 (checks, expected to pass): read-only command store silence --
#
# cmd_recurrence constructs no subject, so unlike the genome's
# CLI-construction note it CAN be fully mtime-silent: the store bytes and
# mtime must be identical after the command, not merely the sidecar.

def test_recurrence_command_leaves_store_byte_and_mtime_identical():
    subject = _init_store()
    db = Path(cli.BASE) / "mind.db"
    assert db.exists()
    before_bytes = db.read_bytes()
    before_mtime = db.stat().st_mtime_ns
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_recurrence(argparse.Namespace())
    assert db.read_bytes() == before_bytes
    assert db.stat().st_mtime_ns == before_mtime


# -- Attack 5 (check, expected to pass): argparse wiring --------------------
#
# `mind recurrence` must be reachable through main(), not only as a direct
# cmd_recurrence call, and must mint no sidecar on a fresh store.

def test_recurrence_reachable_through_main_and_mints_nothing():
    subject = _init_store()
    buf = io.StringIO()
    with redirect_stdout(buf):
        ret = cli.main(["recurrence"])
    assert ret == 0
    assert "no recurrences recorded" in buf.getvalue()
    assert not Path(cli.RECURRENCE).exists()
