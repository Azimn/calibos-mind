"""Critic battery R2 for the affect-gain firing ledger (Domain 10).

Spec: research/specs/spec-gain-firings-ledger-2026-12-08.md
Diff under attack: calibos_mind/gains.py (new) + cli.py hook +
`mind gains` + conftest/removal_test GAINS registration, as amended
by the round-2 fix (pre-heartbeat provider snapshot + _g_view_rebuilt).

Round 1 ended FAIL on one defect: the hook re-derived gains with
post-update providers while observing a pre-update view. The round-2
fix snapshots the providers before the heartbeat and uses the snapshot
when the observed view is the heartbeat's own. That fix is exact for
felt levels and mood residues — both are constant during the heartbeat
— but it is NOT exact for fast deviations, which move inside the
heartbeat's event steps (engine.step() applies EVENT_RULES pressure
deltas before think() builds the view). The snapshot holds them at
their heartbeat-start reading, so the hook misattributes the mood gain
whenever a pressure crosses the FAST_SETTLED boundary between
heartbeat start and the view build. Both directions are demonstrated
end to end below, with the provider values recorded at every call so
the view-time reading is measured, never assumed:

- test_ledger_must_not_log_mood_firing_unsettled_at_view_time (A2):
  snapshot says settled (+0.04), view-time says unsettled (-0.188);
  the hook logs a firing for a record that carried no gain when the
  observed view ranked it — the spec's own revert signal, verbatim.
- test_ledger_must_log_mood_firing_settled_at_view_time (A3): the
  mirror — snapshot says unsettled (+0.20), view-time says settled
  (-0.029); the hook misses a firing entirely.
- test_ledger_must_not_count_post_view_mint_as_near_miss (B2): a
  second thought minted after the observed view was built is counted
  as near-miss although it was never in any ranked set — the hook
  re-derives the near-miss set over the hook-time store, not the
  ranked set the spec defines.
- test_quiet_tick_crossing_is_logged (C): control, PASSES — the
  rebuilt-view branch (quiet tick) correctly uses post-update
  providers.

All fixtures are synthetic /tmp stores via the conftest autouse
fixture. The live store is never opened.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from digital_subject.models import Event
from jelly_psiduck.endogenous import SituatedCognition

import calibos_mind.cli as cli
from calibos_mind.gains import GainLedger, GAIN_MOOD_RESIDUE
from calibos_mind.mood import (
    FAST_SETTLED, MOOD_BOOST, MOOD_THRESHOLD, mood_residue_boost_for,
)
from calibos_mind.workspace import CalibosWorkspace

_FILLERS = [
    ("thought", "I keep turning over the chess opening I lost last Tuesday."),
    ("thought", "The neighbor's dog barks in prime numbers, or so it seems."),
    ("thought", "Rain on the skylight makes the kitchen feel like a cave."),
    ("thought", "I should learn to sharpen knives properly this winter."),
    ("memory", "Grandmother's radio played static between the stations."),
    ("memory", "The ferry crossing took exactly as long as the song."),
    ("memory", "We got lost in the market and found the spice alley."),
    ("perception", "The hallway smells faintly of fresh paint today."),
    ("perception", "A moth is circling the desk lamp in slow ellipses."),
]


def _init_store(provider=None):
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject(provider=provider)


def _seed_cutoff_9(subject):
    """9 fillers + hunger record H + control C (r1 fixture)."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["H"] = subject._add(
            "memory", "A note about feeling hungry at noon.",
            concepts=("hunger",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    tracker.add_importance(ids["H"], 0, 1.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    return ids


def _seed_cutoff_trust(subject):
    """9 fillers + trust-concept record T + control C. T at importance
    1.0 ties the fillers and is admitted on activation alone, so its
    admission never depends on the mood gain."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add(
            "memory", "A quiet note about the garden gate.",
            concepts=("trust",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    tracker.add_importance(ids["T"], 0, 1.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    return ids


def _seed_felt(subject, felt, level, actual):
    itracker = subject.workspace.interoception_tracker
    itracker.data["needs"]["hunger"] = {
        "felt": felt, "last_tick": 0, "level": level}
    itracker.save()
    with subject._transaction():
        subject.engine.state.needs["hunger"] = actual


def _seed_mood(subject, pressure, residue):
    mtracker = subject.workspace.mood_tracker
    mtracker.data["residues"] = {pressure: residue}
    mtracker.save()


def _stage_deviation(subject, pressure, deviation):
    base = subject.engine.state.pressure_baselines[pressure]
    with subject._transaction():
        subject.engine.state.pressures[pressure] = base + deviation


def _record_mood_calls(subject):
    """Wrap the mood provider so every call's returned pair is
    recorded (copies). Returns the call list. The wrapper is installed
    as the subject's _live_mood, so every _restore re-attaches it."""
    calls = []
    orig = subject._live_mood

    def recording():
        res, fast = orig()
        calls.append((dict(res), dict(fast)))
        return res, fast

    subject._live_mood = recording
    subject.workspace.mood_provider = recording
    return calls


def _betrayal_event():
    return Event("betrayal", "neighbor",
                 "You used my trust against me.",
                 intensity=1.0, valence=-0.9, tags=("neighbor",))


# -- the defects ---------------------------------------------------------------

def test_ledger_must_not_log_mood_firing_unsettled_at_view_time():
    """FAIL (R2, defect A2 — false positive): a pressure crossing the
    FAST_SETTLED boundary inside the heartbeat logs a firing the
    observed view never ranked with.

    Trust residue 0.5 (above threshold) with fast deviation +0.04
    (settled) at heartbeat start; the betrayal event moves trust by
    ~-0.23 during engine.step(), before think() builds the view, so
    the view-time fast deviation is ~-0.19 (unsettled) and the mood
    gain does NOT fire at view time. The hook's pre-heartbeat snapshot
    still says settled, so it logs T as a mood-residue firing on tick
    2 — a logged id that a hand check (re-derive with the view-time
    fast deviation) shows carried no gain at that tick: the spec's own
    revert signal, verbatim. The round-2 fix is exact for residues
    (constant during the heartbeat) but not for fast deviations, which
    move inside the heartbeat's event steps.
    """
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    _seed_mood(subject, "trust", 0.5)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    _seed_mood(subject, "trust", 0.5)
    _stage_deviation(subject, "trust", 0.04)
    calls = _record_mood_calls(subject)
    res, fast = subject.workspace.mood_provider()
    assert res["trust"] >= MOOD_THRESHOLD, \
        "premise: residue above threshold at heartbeat start"
    assert abs(fast["trust"]) <= FAST_SETTLED, \
        "premise: fast deviation settled at heartbeat start"
    calls.clear()
    subject.enqueue(_betrayal_event())
    cli._run_tick(subject)

    # Premise: exactly two provider calls — the pre-heartbeat snapshot
    # and the view inside think(); no rebuild, no hook live re-read.
    # The view-time reading is call 1, measured, never assumed.
    assert len(calls) == 2, \
        f"premise: snapshot + one view call, got {len(calls)} calls"
    snap_res, snap_fast = calls[0]
    view_res, view_fast = calls[1]
    assert snap_res["trust"] >= MOOD_THRESHOLD
    assert abs(snap_fast["trust"]) <= FAST_SETTLED, \
        "premise: snapshot says the mood gain fires"
    assert view_res["trust"] >= MOOD_THRESHOLD
    assert abs(view_fast["trust"]) > FAST_SETTLED, \
        f"premise: view-time fast deviation must be unsettled, " \
        f"got {view_fast['trust']}"
    # Premise: the observed view is the heartbeat's — T was admitted
    # in it — and the gain function agrees T carried no mood gain
    # with the view-time providers.
    assert ids["T"] in subject.workspace._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    t_rec = next(r for r in subject.workspace.records if r.id == ids["T"])
    assert mood_residue_boost_for(t_rec, view_res, view_fast) == 0.0, \
        "premise: T carried no mood gain at view time"
    # Verdict: tick 2 contributes no firing entry.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"tick 2 must log nothing: T carried no mood gain when the " \
        f"observed view ranked it, but the ledger recorded " \
        f"{ledger.entries[1:]}"


def test_ledger_must_log_mood_firing_settled_at_view_time():
    """FAIL (R2, defect A3 — false negative, the mirror of A2): a
    pressure settling inside the heartbeat is missed entirely.

    Trust residue 0.5 with fast deviation +0.20 (unsettled) at
    heartbeat start; the betrayal event moves trust by ~-0.23 during
    engine.step(), so the view-time fast deviation is ~-0.03 (settled)
    and the mood gain DOES fire at view time. The hook's pre-heartbeat
    snapshot still says unsettled, so it logs nothing for tick 2 — a
    firing the view ranked with is absent from the ledger. The ledger
    is supposed to convert 'never fired' into a checkable rate; a
    snapshot that misses in-vivo firings corrupts that rate in the
    other direction.
    """
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    _seed_mood(subject, "trust", 0.5)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    _seed_mood(subject, "trust", 0.5)
    _stage_deviation(subject, "trust", 0.20)
    calls = _record_mood_calls(subject)
    res, fast = subject.workspace.mood_provider()
    assert res["trust"] >= MOOD_THRESHOLD, \
        "premise: residue above threshold at heartbeat start"
    assert abs(fast["trust"]) > FAST_SETTLED, \
        "premise: fast deviation unsettled at heartbeat start"
    calls.clear()
    subject.enqueue(_betrayal_event())
    cli._run_tick(subject)

    # Premise: exactly two provider calls — snapshot + view — and the
    # view-time reading is settled while the snapshot is not.
    assert len(calls) == 2, \
        f"premise: snapshot + one view call, got {len(calls)} calls"
    snap_res, snap_fast = calls[0]
    view_res, view_fast = calls[1]
    assert snap_res["trust"] >= MOOD_THRESHOLD
    assert abs(snap_fast["trust"]) > FAST_SETTLED, \
        "premise: snapshot says the mood gain does not fire"
    assert view_res["trust"] >= MOOD_THRESHOLD
    assert abs(view_fast["trust"]) <= FAST_SETTLED, \
        f"premise: view-time fast deviation must be settled, " \
        f"got {view_fast['trust']}"
    assert ids["T"] in subject.workspace._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    t_rec = next(r for r in subject.workspace.records if r.id == ids["T"])
    assert mood_residue_boost_for(t_rec, view_res, view_fast) \
        == MOOD_BOOST, "premise: T carried the mood gain at view time"
    # Verdict: tick 2 logs T as a mood-residue firing.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 2, \
        f"tick 2 must log T's mood firing, but the ledger has " \
        f"{len(ledger.entries)} entries: {ledger.entries}"
    assert ledger.entries[1] == {
        "tick": 2,
        "firings": [{"id": ids["T"], "gains": ["mood-residue"]}],
        "near_miss": {"state-congruent": 0, "mood-residue": 0},
    }, f"tick 2 entry is wrong: {ledger.entries[1]}"


def test_ledger_must_not_count_post_view_mint_as_near_miss():
    """FAIL (R2, defect B2): a record minted after the observed view
    was built is counted as near-miss although it was never ranked.

    With the engine's own SituatedCognition provider, think() mints a
    second thought after the second view; it carries the mood gain
    (its text echoes a trust record) but no view ever ranked it. The
    hook re-derives the near-miss set over the hook-time store, not
    the ranked set the spec defines ('boosted records in the ranked
    set that were NOT admitted'), so the tick-7 near-miss count is
    inflated by exactly one. The attack runs on tick 7: the 6-tick
    duplicate window on thought text has expired, fresh recalls noted
    at tick 6 lift the eight seeded non-A records above the new
    thought's 0.5, so the new thought is last in view 2 and the
    second thought echoes it. Ticks 2-6 run quiet (no new thoughts);
    tick 6's rebuilt view is the control — its near-miss count (3) is
    genuine, because the rebuild ranks everything minted.
    """
    subject = _init_store(provider=SituatedCognition())
    ids = {}
    _mem_fillers = [
        ("memory", "Grandmother's radio played static between the stations."),
        ("memory", "The ferry crossing took exactly as long as the song."),
    ]
    _perc_fillers = [
        ("perception", "The hallway smells faintly of fresh paint today."),
        ("perception", "A moth is circling the desk lamp in slow ellipses."),
        ("perception", "The floorboards creak in a new place by the door."),
    ]
    _thought_fillers = [
        ("thought", "I keep turning over the chess opening I lost last Tuesday."),
        ("thought", "The neighbor's dog barks in prime numbers, or so it seems."),
        ("thought", "Rain on the skylight makes the kitchen feel like a cave."),
    ]
    with subject._transaction():
        for i, (source, text) in enumerate(_mem_fillers):
            ids[f"M{i}"] = subject._add(source, text).id
        ids["T"] = subject._add(
            "memory", "A quiet note about the garden gate.",
            concepts=("trust",)).id
        ids["A"] = subject._add(
            "memory", "I trust the old garden gate latch.",
            concepts=("trust",)).id
        for i, (source, text) in enumerate(_perc_fillers):
            ids[f"P{i}"] = subject._add(source, text).id
        for i, (source, text) in enumerate(_thought_fillers):
            ids[f"H{i}"] = subject._add(source, text).id
    tracker = subject.workspace.salience_tracker
    for key in ("M0", "M1", "T", "P0", "P1", "P2", "H0", "H1", "H2"):
        tracker.add_importance(ids[key], 0, 1.0)
    tracker.add_importance(ids["A"], 0, 0.0)
    tracker.save()
    _seed_mood(subject, "trust", 0.5)
    cli._run_tick(subject)  # tick 1: thoughts minted, dormancy rebuild
    tracker = subject.workspace.salience_tracker
    for key in ("M0", "M1", "T", "P0", "P1", "P2", "H0", "H1", "H2"):
        tracker.note_recall(ids[key], 0, 1)
    tracker.save()
    for _ in range(5):  # ticks 2-6: quiet
        cli._run_tick(subject)
    # Premise: tick 6's near-miss is the genuine 3 (A + the two tick-1
    # thoughts) — the quiet tick's rebuilt view ranked everything.
    assert GainLedger(cli.GAINS).entries[-1]["near_miss"] == {
        "state-congruent": 0, "mood-residue": 3}, \
        f"premise: tick 6 near-miss must be the genuine 3, got " \
        f"{GainLedger(cli.GAINS).entries[-1]}"
    tracker = subject.workspace.salience_tracker
    for key in ("M0", "M1", "T", "P0", "P1", "P2", "H0", "H1", "H2"):
        tracker.note_recall(ids[key], 0, 6)
    tracker.save()
    _seed_mood(subject, "trust", 0.5)

    # Record every view() call (admitted ids + record ids existing
    # then) and bracket the heartbeat, so a post-heartbeat rebuild
    # would show up as extra calls after hb-end.
    view_calls = []
    orig_view = CalibosWorkspace.view

    def recording_view(self):
        v = orig_view(self)
        view_calls.append((tuple(self._last_view_ids),
                           {r.id for r in self.records}))
        return v

    CalibosWorkspace.view = recording_view
    hb_marks = []
    orig_hb = subject.heartbeat

    def recording_hb():
        hb_marks.append(("hb-start", len(view_calls)))
        r = orig_hb()
        hb_marks.append(("hb-end", len(view_calls)))
        return r

    subject.heartbeat = recording_hb
    mood_calls = _record_mood_calls(subject)
    try:
        subject.enqueue(Event("quiet", "world",
                              "The room has gone quiet.", tags=("world",)))
        cli._run_tick(subject)
    finally:
        CalibosWorkspace.view = orig_view
        subject.heartbeat = orig_hb
    hb_end = dict(hb_marks)["hb-end"]

    # Premise: exactly two heartbeat views, no rebuild — the hook
    # observed the heartbeat's second view.
    assert hb_end == 2, \
        f"premise: heartbeat must build exactly two views, got {hb_end}"
    assert len(view_calls) == hb_end, \
        f"premise: no post-heartbeat rebuild may rank anything, " \
        f"but {len(view_calls) - hb_end} extra view call(s) ran"
    # Premise: exactly three mood-provider calls (snapshot + two
    # views), with the view-time readings equal to the snapshot for
    # trust — so the firing half is correct and only the near-miss
    # is at issue.
    assert len(mood_calls) == 3, \
        f"premise: snapshot + two view calls, got {len(mood_calls)}"
    assert all(c[1].get("trust", None) == 0.0 for c in mood_calls), \
        "premise: trust fast deviation settled at every read"
    assert all(c[0].get("trust", 0.0) >= MOOD_THRESHOLD
               for c in mood_calls), \
        "premise: trust residue above threshold at every read"
    observed_ids, existing_at_build = view_calls[-1]
    view_res, view_fast = mood_calls[2]
    # The two tick-7 thoughts, in store order.
    tick7_thoughts = [r for r in subject.workspace.records
                      if r.source == "thought" and r.tick == 7]
    assert len(tick7_thoughts) == 2, \
        f"premise: tick 7 must mint exactly two thoughts, got " \
        f"{len(tick7_thoughts)}"
    first_thought, second_thought = tick7_thoughts
    assert first_thought.id in observed_ids, \
        "premise: the first tick-7 thought was admitted in view 2"
    assert second_thought.id not in existing_at_build, \
        "premise: the second tick-7 thought did not exist when the " \
        "observed view was built"
    assert mood_residue_boost_for(second_thought, view_res, view_fast) \
        == MOOD_BOOST, \
        "premise: the second tick-7 thought carries the mood gain"
    # Genuine near-miss, recomputed from the recorded ranked set: an
    # eligible record carrying the gain, not admitted, that existed
    # when the observed view was built.
    from calibos_mind.consolidate import excluded_ids
    ws = subject.workspace
    archived = (excluded_ids(ws.availability_path)
                if getattr(ws, "availability_path", None)
                else frozenset())
    by_id = {r.id: r for r in ws.records}
    genuine = 0
    for rid in existing_at_build:
        if rid in observed_ids:
            continue
        record = by_id.get(rid)
        if record is None:
            continue
        if not getattr(record, "available_to_cognition", True):
            continue
        if rid in archived:
            continue
        if mood_residue_boost_for(record, view_res, view_fast) \
                == MOOD_BOOST:
            genuine += 1
    # The hook-time store adds exactly one more gain-carrying record:
    # the second tick-7 thought. The implementation counts the
    # hook-time store, so it reports genuine + 1.
    hook_time_count = 0
    for record in ws.records:
        if record.id in observed_ids:
            continue
        if not getattr(record, "available_to_cognition", True):
            continue
        if record.id in archived:
            continue
        if mood_residue_boost_for(record, view_res, view_fast) \
                == MOOD_BOOST:
            hook_time_count += 1
    assert hook_time_count == genuine + 1, \
        f"premise: hook-time store must add exactly one phantom " \
        f"(genuine {genuine}, hook-time {hook_time_count})"
    # Verdict: the tick-7 near-miss count must be the genuine count.
    entry7 = GainLedger(cli.GAINS).entries[-1]
    assert entry7["tick"] == 7, \
        f"premise: last ledger entry must be tick 7, got {entry7}"
    assert entry7["near_miss"]["mood-residue"] == genuine, \
        f"tick 7 near-miss must be the genuine {genuine}, but the " \
        f"ledger recorded {entry7['near_miss']['mood-residue']} — " \
        f"the post-view-minted thought {second_thought.id} was " \
        f"counted although no view ever ranked it"


# -- control (passes: pins the branch that is sound) ---------------------------

def test_quiet_tick_crossing_is_logged():
    """Control (PASSES): a felt-band crossing inside a QUIET tick's
    update IS logged — the quiet tick's view is rebuilt post-update,
    so the hook must read the live providers, not the snapshot. This
    is the branch the builder's rebuilt-view test does not cover
    (theirs is tick 1, dormancy-forced; this is tick 2, quiet)."""
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.75, 2, 0.75)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    # Re-seed the crossing just below the band edge, then run a QUIET
    # tick 2 (no message, no fresh body).
    _seed_felt(subject, 0.645, 1, 0.75)
    view_calls = []
    orig_view = CalibosWorkspace.view

    def recording_view(self):
        v = orig_view(self)
        view_calls.append(tuple(self._last_view_ids))
        return v

    CalibosWorkspace.view = recording_view
    hb_marks = []
    orig_hb = subject.heartbeat

    def recording_hb():
        hb_marks.append(("hb-start", len(view_calls)))
        r = orig_hb()
        hb_marks.append(("hb-end", len(view_calls)))
        return r

    subject.heartbeat = recording_hb
    try:
        cli._run_tick(subject)
    finally:
        CalibosWorkspace.view = orig_view
        subject.heartbeat = orig_hb
    hb_end = dict(hb_marks)["hb-end"]
    # Premise: the heartbeat built no view (quiet tick); exactly one
    # view was built, after the heartbeat (the rebuild).
    assert hb_end == 0, \
        f"premise: tick 2 must be quiet (heartbeat builds no view), " \
        f"but it built {hb_end}"
    assert len(view_calls) == 1, \
        f"premise: exactly one rebuilt view, got {len(view_calls)}"
    post = subject.workspace.interoception_tracker.data["needs"]["hunger"]
    assert post["level"] == 2, \
        f"premise: felt must cross to level 2 in the update, got {post}"
    assert ids["H"] in subject.workspace._last_view_ids, \
        "premise: H was admitted in the tick's observed view"
    # Verdict: the tick contributes a firing entry for H.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 2, \
        f"quiet tick 2 must log H's firing, but the ledger has " \
        f"{len(ledger.entries)} entries: {ledger.entries}"
    assert ledger.entries[1]["firings"] == [
        {"id": ids["H"], "gains": ["state-congruent"]}], \
        f"tick 2 entry is wrong: {ledger.entries[1]}"
