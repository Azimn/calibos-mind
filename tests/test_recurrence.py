"""Tests for the admission-recurrence trace (Domain 2, Spontaneous Thought).

Spec: research/specs/recurrence-trace-2026-11-30.md
All fixtures on /tmp — the live store is never touched.

The mechanism: calibos_mind/recurrence.py — a RecurrenceTracker owning
the recurrence.json sidecar, fed ONLY from cli._run_tick (observing the
tick's admitted view ids at the tick's own tick), plus a read-only
`mind recurrence` command. A record becomes a recurrence when it reaches
>= 3 admissions spanning >= 100 ticks; exactly one marker per record
(the `marked` flag latches; further admissions update count/span but
mint no second marker). This module builds only the instrument — no
prose is composed, no store records are minted, no retrieval / salience
/ drift / conduct outcome changes.

Fitness functions under test:
  1. Admissions at ticks 100, 250, 400 (span 300, 3 admissions) ->
     exactly one marker naming the record id, first tick 100, last
     tick 400, count 3.
  2. 3 admissions within a < 100-tick span -> no marker.
  3. 2 admissions spanning > 100 ticks -> no marker.
  4. A further admission after marking (tick 500) updates count to 4
     and last_tick to 500, and mints no second marker.
  5. A second record recurring independently gets its own marker; no
     cross-talk.
  6. Marker state survives save/load round-trip.
  7. Read-only sweep (drift/status/selfmodel/access/recurrence report)
     leaves the sidecar byte-identical and mints nothing; dream ticks
     leave it untouched.
  8. `mind recurrence` on a fresh store reports no recurrences and
     mints no sidecar.
  9. `mind init --force` wipes the sidecar.
 10. Determinism: identical admission sequences -> byte-identical
     sidecar.
 11. Sidecar growth is bounded (cap 512, most recent by last_tick).
     A 1000-admission soak stays bounded.
 12. Malformed sidecar (bad JSON, wrong types, negative ticks) fails
     loud with ValueError before any tick advances; no partial write.
 13. Full suite green; engine + cartridge byte-identical
     (run separately).

Boundary premises (measured, not assumed): the marking line is
count >= 3 AND span >= 100 — span exactly 100 marks, span 99 does
not; count exactly 3 marks, count 2 does not. End-to-end premise
(probed 2026-11-30, two identical runs): 150 default waking ticks on
a fresh synthetic store admit each seed record every tick, so
experience-1..6 mark with first tick 1, last tick 150, count 150.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.recurrence import (
    MARK_COUNT,
    MARK_SPAN,
    MAX_TRACKED,
    RecurrenceTracker,
    report,
)


# -- fixtures ---------------------------------------------------------------

def _tmp():
    return Path(tempfile.mkdtemp(prefix="recurrence-test-"))


def _tracker(tmp: Path):
    return RecurrenceTracker(tmp / "recurrence.json")


def _sidecar_bytes(tmp: Path):
    p = tmp / "recurrence.json"
    return p.read_bytes() if p.exists() else None


def _init_store():
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _recurrence_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_recurrence(argparse.Namespace())
    return buf.getvalue()


def _marker(tracker, rid):
    """The single marker row for rid, or None."""
    rows = [r for r in tracker.recurrences if r["record_id"] == rid]
    assert len(rows) <= 1, f"duplicate marker for {rid!r}"
    return rows[0] if rows else None


# -- fitness 1: the canonical recurrence ------------------------------------

def test_three_admissions_spanning_300_mark_once():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe(["experience-1"], 100) is True
    assert tracker.observe(["experience-1"], 250) is True
    assert tracker.observe(["experience-1"], 400) is True
    assert _marker(tracker, "experience-1") == {
        "record_id": "experience-1", "first": 100, "last": 400,
        "span": 300, "count": 3}
    assert len(tracker.recurrences) == 1


def test_span_exactly_100_marks_and_99_does_not():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["a"], 0)
    tracker.observe(["a"], 50)
    tracker.observe(["a"], 99)
    assert _marker(tracker, "a") is None  # span 99 < 100
    tracker.observe(["a"], 100)
    assert _marker(tracker, "a") == {
        "record_id": "a", "first": 0, "last": 100,
        "span": 100, "count": 4}

    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["b"], 0)
    tracker.observe(["b"], 50)
    tracker.observe(["b"], 100)  # span exactly 100, count exactly 3
    assert _marker(tracker, "b") == {
        "record_id": "b", "first": 0, "last": 100,
        "span": 100, "count": 3}


# -- fitness 2 and 3: below either line -> no marker ------------------------

def test_three_admissions_within_100_ticks_no_marker():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 150)
    tracker.observe(["experience-1"], 199)
    assert tracker.recurrences == []
    assert tracker.records["experience-1"] == {
        "first": 100, "last": 199, "count": 3, "marked": False}


def test_two_admissions_spanning_over_100_no_marker():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["experience-1"], 0)
    tracker.observe(["experience-1"], 500)
    assert tracker.recurrences == []
    # A third admission later, now spanning >= 100, does mark — the
    # rule is evaluated on current state, not on the admission that
    # crossed either line alone.
    tracker.observe(["experience-1"], 600)
    assert _marker(tracker, "experience-1") == {
        "record_id": "experience-1", "first": 0, "last": 600,
        "span": 600, "count": 3}


# -- fitness 4: further admissions update, never re-mark --------------------

def test_admission_after_marking_updates_without_second_marker():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    assert tracker.observe(["experience-1"], 500) is True
    assert _marker(tracker, "experience-1") == {
        "record_id": "experience-1", "first": 100, "last": 500,
        "span": 400, "count": 4}
    assert len(tracker.recurrences) == 1
    # And again: count keeps growing, still exactly one marker.
    tracker.observe(["experience-1"], 900)
    assert _marker(tracker, "experience-1")["count"] == 5
    assert len(tracker.recurrences) == 1


# -- fitness 5: independent records, no cross-talk --------------------------

def test_second_record_marks_independently():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (100, 250, 400):
        tracker.observe(["experience-1", "experience-2"], tick)
    assert _marker(tracker, "experience-1") == {
        "record_id": "experience-1", "first": 100, "last": 400,
        "span": 300, "count": 3}
    assert _marker(tracker, "experience-2") == {
        "record_id": "experience-2", "first": 100, "last": 400,
        "span": 300, "count": 3}
    assert len(tracker.recurrences) == 2
    # Advancing only the first leaves the second untouched.
    tracker.observe(["experience-1"], 500)
    assert _marker(tracker, "experience-1")["count"] == 4
    assert _marker(tracker, "experience-2") == {
        "record_id": "experience-2", "first": 100, "last": 400,
        "span": 300, "count": 3}


# -- observe discipline: duplicates, order, validation ----------------------

def test_same_tick_admission_counts_once():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe(["a"], 10) is True
    assert tracker.observe(["a"], 10) is False  # same tick: duplicate
    assert tracker.records["a"]["count"] == 1
    # A repeated id inside one observation is one admission, not two.
    assert tracker.observe(["b", "b", "b"], 10) is True
    assert tracker.records["b"]["count"] == 1


def test_out_of_order_tick_is_ignored_not_misattributed():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["a"], 100)
    tracker.observe(["a"], 250)
    assert tracker.observe(["a"], 200) is False  # <= last: ignored
    assert tracker.records["a"] == {
        "first": 100, "last": 250, "count": 2, "marked": False}


def test_empty_view_observation_records_nothing():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe([], 5) is False
    assert tracker.records == {}
    assert not (tmp / "recurrence.json").exists()


def test_observe_fails_loud_on_bad_inputs():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.observe(["a"], -1)
    with pytest.raises(ValueError):
        tracker.observe(["a"], True)
    with pytest.raises(ValueError):
        tracker.observe(["a"], 1.5)
    with pytest.raises(ValueError):
        tracker.observe(["a"], "10")
    with pytest.raises(ValueError):
        tracker.observe([42], 10)
    with pytest.raises(ValueError):
        tracker.observe([""], 10)
    with pytest.raises(ValueError):
        tracker.observe([None], 10)
    assert tracker.records == {}


# -- fitness 6: save/load round-trip ----------------------------------------

def test_marker_survives_save_load_round_trip():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    tracker.observe(["experience-2"], 0)
    tracker.observe(["experience-2"], 10)
    tracker.save()
    assert (tmp / "recurrence.json").exists()
    reloaded = RecurrenceTracker(tmp / "recurrence.json")
    assert reloaded.records == tracker.records
    assert reloaded.recurrences == tracker.recurrences
    assert _marker(reloaded, "experience-1") == {
        "record_id": "experience-1", "first": 100, "last": 400,
        "span": 300, "count": 3}
    # Saving the reloaded tracker rewrites byte-identical content.
    before = _sidecar_bytes(tmp)
    reloaded.save()
    assert _sidecar_bytes(tmp) == before


# -- fitness 10: determinism -------------------------------------------------

def test_identical_sequences_byte_identical_sidecar():
    def _run():
        tmp = _tmp()
        tracker = _tracker(tmp)
        for tick in (100, 250, 400, 500):
            tracker.observe(["experience-1", "experience-2"], tick)
        tracker.observe(["experience-3"], 0)
        tracker.observe(["experience-3"], 700)
        tracker.save()
        return (tmp / "recurrence.json").read_bytes()

    assert _run() == _run()


# -- fitness 11: bounded growth ----------------------------------------------

def test_cap_keeps_most_recent_512():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(600):
        tracker.observe([f"experience-{i}"], i)
    assert len(tracker.records) == MAX_TRACKED
    assert MAX_TRACKED == 512
    # The kept records are the most recent by last_tick.
    lasts = sorted(e["last"] for e in tracker.records.values())
    assert lasts[0] == 600 - MAX_TRACKED
    assert lasts[-1] == 599
    assert "experience-0" not in tracker.records
    assert "experience-599" in tracker.records
    # Round-trip still loads under the cap.
    tracker.save()
    assert len(RecurrenceTracker(tmp / "recurrence.json").records) \
        == MAX_TRACKED


def test_thousand_admission_soak_stays_bounded():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # 1000 admissions: 1000 distinct records, one per tick.
    for i in range(1000):
        tracker.observe([f"experience-{i}"], i)
    assert len(tracker.records) == MAX_TRACKED
    tracker.save()
    size = (tmp / "recurrence.json").stat().st_size
    # Bounded means bounded: 512 short entries, not 1000.
    assert size < 60_000, f"sidecar grew to {size} bytes after the soak"
    reloaded = RecurrenceTracker(tmp / "recurrence.json")
    assert len(reloaded.records) == MAX_TRACKED
    assert all(e["count"] >= 1 and e["last"] >= e["first"]
               for e in reloaded.records.values())


def test_cap_evicts_a_marked_record_with_its_marker():
    """The cap is a documented bound, not a second marker store: a
    marked record whose last admission falls out of the most recent
    512 loses its marker with it."""
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (0, 100, 200):
        tracker.observe(["old-faithful"], tick)
    assert _marker(tracker, "old-faithful") is not None
    for i in range(600):
        tracker.observe([f"experience-{i}"], 300 + i)
    assert len(tracker.records) == MAX_TRACKED
    assert "old-faithful" not in tracker.records
    assert _marker(tracker, "old-faithful") is None


# -- fitness 12: malformed sidecar -------------------------------------------

def test_corrupt_sidecar_variants_fail_loud():
    variants = {
        "invalid json": "{not json",
        "non-dict top": "[1, 2]",
        "missing records": "{}",
        "records not object": json.dumps({"records": []}),
        "records null": json.dumps({"records": None}),
        "entry not object": json.dumps({"records": {"a": 1}}),
        "entry missing marked": json.dumps({"records": {"a": {
            "first": 0, "last": 10, "count": 1}}}),
        "empty record id": json.dumps({"records": {"": {
            "first": 0, "last": 10, "count": 1, "marked": False}}}),
        "negative first": json.dumps({"records": {"a": {
            "first": -1, "last": 10, "count": 1, "marked": False}}}),
        "negative last": json.dumps({"records": {"a": {
            "first": 0, "last": -5, "count": 1, "marked": False}}}),
        "count zero": json.dumps({"records": {"a": {
            "first": 0, "last": 10, "count": 0, "marked": False}}}),
        "bool count": json.dumps({"records": {"a": {
            "first": 0, "last": 10, "count": True, "marked": False}}}),
        "bool tick": json.dumps({"records": {"a": {
            "first": True, "last": 10, "count": 1, "marked": False}}}),
        "float tick": json.dumps({"records": {"a": {
            "first": 0.5, "last": 10, "count": 1, "marked": False}}}),
        "string tick": json.dumps({"records": {"a": {
            "first": "0", "last": 10, "count": 1, "marked": False}}}),
        "first after last": json.dumps({"records": {"a": {
            "first": 50, "last": 10, "count": 2, "marked": False}}}),
        "marked with 2 admissions": json.dumps({"records": {"a": {
            "first": 0, "last": 500, "count": 2, "marked": True}}}),
        "marked with span under 100": json.dumps({"records": {"a": {
            "first": 0, "last": 50, "count": 3, "marked": True}}}),
        "qualifies but unmarked": json.dumps({"records": {"a": {
            "first": 0, "last": 100, "count": 3, "marked": False}}}),
        "marked not bool": json.dumps({"records": {"a": {
            "first": 0, "last": 100, "count": 3, "marked": 1}}}),
    }
    for desc, body in variants.items():
        tmp = _tmp()
        path = tmp / "recurrence.json"
        path.write_text(body, encoding="utf-8")
        with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
            RecurrenceTracker(path)


def test_corrupt_sidecar_fails_before_tick_advances():
    subject = _init_store()
    tracker = RecurrenceTracker(cli.RECURRENCE)
    tracker.observe(["experience-1"], 100)
    tracker.save()
    tick_before = subject.engine.state.tick
    Path(cli.RECURRENCE).write_text("{corrupt", encoding="utf-8")
    before = Path(cli.RECURRENCE).read_bytes()
    with pytest.raises(ValueError, match="corrupt recurrence sidecar"):
        cli._run_tick(subject)
    assert subject.engine.state.tick == tick_before
    # No partial write: the corrupt bytes are untouched.
    assert Path(cli.RECURRENCE).read_bytes() == before


# -- fitness 8 + report: fresh store and pure read ---------------------------

def test_report_pure_read_and_empty_state():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    tracker.observe(["experience-2"], 0)
    tracker.save()
    before = _sidecar_bytes(tmp)
    first = report(tracker)
    second = report(tracker)
    assert first == second
    assert _sidecar_bytes(tmp) == before
    assert first["recurrences"] == [{
        "record_id": "experience-1", "first": 100, "last": 400,
        "span": 300, "count": 3}]
    assert first["tracked"] == 2
    assert first["marked"] == 1
    assert first["mark_count"] == MARK_COUNT
    assert first["mark_span"] == MARK_SPAN
    assert first["cap"] == MAX_TRACKED


def test_report_on_fresh_store_mints_no_sidecar():
    tmp = _tmp()
    rep = report(tmp / "recurrence.json")
    assert rep["recurrences"] == []
    assert rep["tracked"] == 0
    assert rep["marked"] == 0
    assert not (tmp / "recurrence.json").exists()


def test_recurrence_command_on_fresh_store():
    subject = _init_store()
    out = _recurrence_output()
    assert "no recurrences recorded" in out
    assert "(0 tracked, 0 marked)" in out
    assert not Path(cli.RECURRENCE).exists()


def test_recurrence_command_output_with_markers():
    subject = _init_store()
    tracker = RecurrenceTracker(cli.RECURRENCE)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    tracker.observe(["experience-2"], 0)
    tracker.save()
    out = _recurrence_output()
    assert "no recurrences recorded" not in out
    assert "(2 tracked, 1 marked)" in out
    assert "experience-1: first tick 100, last tick 400, span 300, " \
        "3 admissions" in out
    assert "experience-2" not in out  # unmarked: not listed
    # Running the command twice leaves the sidecar byte-identical.
    before = Path(cli.RECURRENCE).read_bytes()
    _recurrence_output()
    assert Path(cli.RECURRENCE).read_bytes() == before


# -- fitness 7: read-only sweep and dream ticks ------------------------------

def test_readonly_sweep_and_dream_leave_sidecar_identical():
    """Seed a marked recurrence through the tracker on the redirected
    path; a read-only sweep (recurrence, drift, status, selfmodel,
    access) plus three dream ticks must leave the sidecar
    byte-identical — and the next waking tick must still observe
    normally, proving the tracker was not disturbed."""
    subject = _init_store()
    tracker = RecurrenceTracker(cli.RECURRENCE)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    tracker.save()
    assert Path(cli.RECURRENCE).exists()
    before = Path(cli.RECURRENCE).read_bytes()

    _recurrence_output()
    cli.cmd_drift(argparse.Namespace(window=30))
    cli.cmd_status(argparse.Namespace(raw=False))
    cli.cmd_selfmodel(argparse.Namespace())
    cli.cmd_access(argparse.Namespace())
    for _ in range(3):
        subject.dream_tick()
    assert Path(cli.RECURRENCE).read_bytes() == before

    # The next waking tick still observes: the sidecar is live, not
    # frozen by the read-only sweep.
    cli._run_tick(subject)
    after = RecurrenceTracker(cli.RECURRENCE)
    assert "experience-1" in after.records
    assert after.records["experience-1"]["count"] >= 3


def test_readonly_sweep_on_fresh_store_mints_no_sidecar():
    """The sweep commands own no recurrence state: on a fresh store
    none of them may mint recurrence.json."""
    subject = _init_store()
    _recurrence_output()
    cli.cmd_drift(argparse.Namespace(window=30))
    cli.cmd_status(argparse.Namespace(raw=False))
    cli.cmd_selfmodel(argparse.Namespace())
    cli.cmd_access(argparse.Namespace())
    assert not Path(cli.RECURRENCE).exists()


# -- fitness 9: init --force --------------------------------------------------

def test_init_force_wipes_sidecar_including_corrupt():
    subject = _init_store()
    tracker = RecurrenceTracker(cli.RECURRENCE)
    tracker.observe(["experience-1"], 100)
    tracker.observe(["experience-1"], 250)
    tracker.observe(["experience-1"], 400)
    tracker.save()
    assert Path(cli.RECURRENCE).exists()
    assert len(RecurrenceTracker(cli.RECURRENCE).recurrences) == 1

    cli.cmd_init(argparse.Namespace(force=True))
    assert not Path(cli.RECURRENCE).exists(), \
        "init --force must wipe the recurrence sidecar (genome: reseed reset)"
    fresh = cli._subject()
    assert report(RecurrenceTracker(cli.RECURRENCE))["recurrences"] == []

    # A corrupt sidecar is wiped the same way, not a brick.
    Path(cli.RECURRENCE).write_text("{corrupt", encoding="utf-8")
    cli.cmd_init(argparse.Namespace(force=True))
    assert not Path(cli.RECURRENCE).exists()


# -- end-to-end: real waking ticks feed the tracker ---------------------------

def test_waking_ticks_feed_the_tracker_end_to_end():
    """150 default waking ticks on a fresh synthetic store: the seed
    records are admitted to the view every tick, so experience-1..6
    mark with first tick 1, last tick 150, count 150 (probed
    2026-11-30, identical across two runs). The marking invariant
    holds for every tracked entry: marked exactly when count >= 3 and
    span >= 100."""
    subject = _init_store()
    buf = io.StringIO()
    with redirect_stdout(buf):
        for _ in range(150):
            cli._run_tick(subject)
    assert subject.engine.state.tick == 150
    tracker = RecurrenceTracker(cli.RECURRENCE)
    for rid in ("experience-1", "experience-2", "experience-3",
                "experience-4", "experience-5", "experience-6"):
        assert _marker(tracker, rid) == {
            "record_id": rid, "first": 1, "last": 150,
            "span": 149, "count": 150}, f"seed {rid} did not recur"
    assert len(tracker.recurrences) == 8
    for rid, entry in tracker.records.items():
        qualifies = (entry["count"] >= MARK_COUNT
                     and entry["last"] - entry["first"] >= MARK_SPAN)
        assert entry["marked"] == qualifies, \
            f"marking invariant broken for {rid}: {entry}"
    # The report sees the markers.
    out = _recurrence_output()
    assert "no recurrences recorded" not in out
    assert "experience-1: first tick 1, last tick 150, span 149, " \
        "150 admissions" in out


def test_no_sidecar_minted_by_a_tick_with_an_empty_view():
    """A waking tick whose view admits nothing records nothing — the
    no-op write discipline means no sidecar appears. (Unit-level:
    the live wiring always admits the seeds, so the empty view is
    driven directly.)"""
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.observe([], 1) is False
    assert not (tmp / "recurrence.json").exists()


# -- regression genome: atomic-save shadow is ignored -------------------------

def test_tmp_shadow_and_sidecar_are_gitignored():
    """The atomic-save writer leaves `<sidecar>.tmp` behind if killed
    between the write and the replace; the blanket `*.tmp` gitignore
    must cover it, and the sidecar itself is local-only (genome:
    atomic-save shadows are publishable files)."""
    repo_root = Path(cli.__file__).resolve().parent.parent
    for name in ("recurrence.json.tmp", "recurrence.json"):
        result = subprocess.run(
            ["git", "check-ignore", "-q", name],
            cwd=repo_root, capture_output=True)
        assert result.returncode == 0, \
            f"{name} is not gitignored — a leftover shadow would be " \
            f"staged by the daily backup's `git add -A`"
