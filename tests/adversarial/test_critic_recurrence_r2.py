"""Critic round 2 attacks on the recurrence trace (Domain 2).

Spec: research/specs/recurrence-trace-2026-11-30.md
All fixtures on /tmp via the conftest redirect — the live store is never
touched. Every objection must arrive as a failing test or a concretely
violated invariant; prose-only critique is not accepted.

Round-1 fixes re-verified separately (tests/adversarial/
test_critic_recurrence_r1.py passes as-is). This file probes the changed
code and areas round 1 did not reach: the new pre-validation path in
observe(), cap eviction of a MARKED record and re-admission, save/load
round-trip of the new loader invariants, and the interaction of the
fail-loud loader with a sidecar that observe() could never have written
but the round-1 loader rules would have let through.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calibos_mind.recurrence import (
    MAX_TRACKED,
    RecurrenceTracker,
    report,
)


def _tmp():
    return Path(tempfile.mkdtemp(prefix="critic-recurrence-r2-"))


def _tracker(tmp: Path):
    return RecurrenceTracker(tmp / "recurrence.json")


def _write_sidecar(tmp: Path, records: dict):
    path = tmp / "recurrence.json"
    path.write_text(json.dumps({"records": records}), encoding="utf-8")
    return path


def _marker(tracker, rid):
    rows = [r for r in tracker.recurrences if r["record_id"] == rid]
    assert len(rows) <= 1, f"duplicate marker for {rid!r}"
    return rows[0] if rows else None


# -- Attack 1: loader never enforces the cap --------------------------------
#
# The spec's bounded-growth fitness item: "Sidecar growth is bounded
# (documented cap with eviction; e.g. keep the most recent 512 tracked
# records by last_tick). A 1000-admission soak stays bounded." The
# builder's soak test only exercises the observe() path. observe() can
# never write more than MAX_TRACKED records, so a sidecar holding 600
# valid entries is — by the loader's own stated philosophy ("an entry
# observe() could never produce is a tampered or half-written sidecar")
# — a tampered sidecar. The loader nevertheless accepts it silently,
# report() advertises tracked=600 against a documented cap of 512, a
# no-op observation leaves all 600 in place, and save() persists all
# 600. The bound holds only on the write path, not as a state invariant.

def test_loader_enforces_cap_on_over_cap_sidecar():
    tmp = _tmp()
    records = {f"experience-{i}": {
        "first": i, "last": i, "count": 1, "marked": False}
        for i in range(600)}
    path = _write_sidecar(tmp, records)
    tracker = RecurrenceTracker(path)
    assert len(tracker.records) <= MAX_TRACKED, (
        f"loader accepted a {len(tracker.records)}-record sidecar "
        f"against the documented cap of {MAX_TRACKED} — the bound "
        f"holds only on the observe() path, not as a state invariant")


def test_report_never_advertises_more_tracked_than_cap():
    tmp = _tmp()
    records = {f"experience-{i}": {
        "first": i, "last": i, "count": 1, "marked": False}
        for i in range(600)}
    path = _write_sidecar(tmp, records)
    rep = report(path)
    assert rep["tracked"] <= MAX_TRACKED, (
        f"report() says {rep['tracked']} tracked against cap "
        f"{MAX_TRACKED}")


def test_save_never_persists_over_cap_sidecar():
    tmp = _tmp()
    records = {f"experience-{i}": {
        "first": i, "last": i, "count": 1, "marked": False}
        for i in range(600)}
    path = _write_sidecar(tmp, records)
    tracker = RecurrenceTracker(path)
    tracker.save()
    reloaded = RecurrenceTracker(path)
    assert len(reloaded.records) <= MAX_TRACKED, (
        f"save() persisted {len(reloaded.records)} records against "
        f"the documented cap of {MAX_TRACKED}")


def test_noop_observation_does_not_leave_over_cap_state_in_place():
    tmp = _tmp()
    records = {f"experience-{i}": {
        "first": i, "last": i, "count": 1, "marked": False}
        for i in range(600)}
    path = _write_sidecar(tmp, records)
    tracker = RecurrenceTracker(path)
    # A no-op observation (existing record, same tick) reports no
    # change, so the caller never saves — but the tracker itself must
    # not keep carrying unbounded state.
    assert tracker.observe(["experience-0"], 0) is False
    assert len(tracker.records) <= MAX_TRACKED, (
        f"no-op observe() left {len(tracker.records)} records in "
        f"place against the cap of {MAX_TRACKED}")


# -- Attack 2: evicted marked record, re-admitted ----------------------------
#
# The cap doc says a marked record evicted by the cap loses its marker
# with it. The re-admission path must therefore start from genuinely
# fresh state: two admissions spanning > 100 ticks must NOT mark (the
# old count of 3 and first tick of 0 must not leak back in), and a
# third admission marks only on the NEW first tick's span.

def test_evicted_marked_record_readmitted_from_fresh_state():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (0, 100, 200):
        tracker.observe(["old-faithful"], tick)
    assert _marker(tracker, "old-faithful") is not None
    for i in range(600):
        tracker.observe([f"experience-{i}"], 300 + i)
    assert "old-faithful" not in tracker.records
    assert _marker(tracker, "old-faithful") is None
    # Re-admit with only 2 admissions spanning > 100 ticks: if the old
    # count (3) or first tick (0) leaked, this would wrongly mark.
    tracker.observe(["old-faithful"], 1000)
    tracker.observe(["old-faithful"], 1150)
    assert _marker(tracker, "old-faithful") is None, (
        "re-admitted evicted record marked on 2 fresh admissions — "
        "stale count/first leaked across the eviction")
    assert tracker.records["old-faithful"] == {
        "first": 1000, "last": 1150, "count": 2, "marked": False}
    # A genuine third admission spanning >= 100 from the NEW first
    # tick marks, with the new first tick — not the old one.
    tracker.observe(["old-faithful"], 1200)
    assert _marker(tracker, "old-faithful") == {
        "record_id": "old-faithful", "first": 1000, "last": 1200,
        "span": 200, "count": 3}


# -- Attack 3: pre-validation path — duplicates + late bad id ----------------
#
# Round 1 fixed fail-atomicity for a valid id followed by a bad id.
# The new pre-validation path also dedupes within one call: a duplicate
# id followed by a bad id must still raise with NOTHING mutated — the
# duplicate must not slip through as a counted admission before the
# raise, and the first occurrence must not be recorded either.

def test_duplicate_then_bad_id_leaves_tracker_untouched():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["seed"], 100)
    snapshot = tracker.records
    with pytest.raises(ValueError):
        tracker.observe(["good-new", "good-new", 42], 200)
    assert tracker.records == snapshot, (
        "observe() mutated state before raising on the bad id in a "
        "call that also carried a duplicate id")
    assert "good-new" not in tracker.records


def test_bad_id_before_duplicate_leaves_tracker_untouched():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.observe([None, "a", "a"], 10)
    assert tracker.records == {}


# -- Attack 4: pre-validation path — empty list + bad tick -------------------
#
# observe() validates the tick before touching the id list, so an empty
# observation with a bad tick must still fail loud rather than
# returning the quiet False of the empty-view path.

def test_empty_id_list_with_bad_tick_fails_loud():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.observe([], -1)
    with pytest.raises(ValueError):
        tracker.observe([], "10")
    with pytest.raises(ValueError):
        tracker.observe([], 1.5)
    assert tracker.records == {}


# -- Attack 5: pre-validation path — generator input -------------------------
#
# observe() takes "an iterable of record ids". A generator is consumed
# once by validation and then must still be the source of the
# mutation — a validate-then-iterate-twice implementation would record
# nothing (or raise) on a one-shot iterator.

def test_observe_accepts_generator_ids():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe(iter(["a", "b", "a"]), 10) is True
    assert tracker.records["a"]["count"] == 1
    assert tracker.records["b"]["count"] == 1


# -- Attack 6: loader — marked with a single admission -----------------------
#
# Combines the two round-2 loader invariants: count == 1 implies
# first == last (satisfied here) AND marked exactly when count >= 3
# and span >= 100 (violated: marked with 1 admission, span 0). A
# sidecar valid under neither production invariant must fail loud.

def test_loader_rejects_marked_single_admission():
    tmp = _tmp()
    path = tmp / "recurrence.json"
    path.write_text(json.dumps({"records": {"a": {
        "first": 100, "last": 100, "count": 1, "marked": True}}}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
        RecurrenceTracker(path)


# -- Attack 7: loader — over-cap sidecar that is also marked -----------------
#
# A tampered over-cap sidecar can smuggle in markers observe() could
# never have coexisted (600 records, several marked, all valid
# entries). The loader must not let the marked set exceed what the cap
# permits to coexist.

def test_over_cap_sidecar_cannot_smuggle_extra_markers():
    tmp = _tmp()
    records = {}
    for i in range(600):
        records[f"experience-{i}"] = {
            "first": i, "last": i + 200, "count": 3,
            "marked": True}
    path = _write_sidecar(tmp, records)
    tracker = RecurrenceTracker(path)
    assert len(tracker.recurrences) <= MAX_TRACKED, (
        f"loader let {len(tracker.recurrences)} markers coexist "
        f"against the cap of {MAX_TRACKED}")
