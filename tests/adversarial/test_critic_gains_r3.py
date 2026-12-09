"""Critic battery R3 for the affect-gain firing ledger (Domain 10).

Spec: research/specs/spec-gain-firings-ledger-2026-12-08.md
Diff under attack: calibos_mind/gains.py + cli.py hook + the
round-3 side-channel on workspace.view() (spec amendment: view()
may record the provider values it ranked on plus the ranked set,
in the established _last_view_ids pattern; nothing else about
view() may change).

Round 2 ended FAIL on three defects (A2 mood false positive, A3
mood false negative, B2 near-miss inflation). The builder claims
all three are fixed via the amended-spec side-channel. This battery
re-runs the R1/R2 batteries (separate files, all passing) and
attacks fresh, across varied tick layouts:

- test_ledger_logs_felt_firing_lost_by_update: the mirror of the
  R1 defect. The heartbeat's view ranks WITH felt level 2 (H
  boosted, admitted); the tick's update chases felt below the band.
  The old post-update re-derivation would MISS this firing; the
  observed view's side-channel must log it.
- test_ledger_ignores_mood_crossing_up_inside_heartbeat (A2, the
  positive-sign direction): a promise_kept event moves trust UP
  across FAST_SETTLED inside the heartbeat — settled at heartbeat
  start, unsettled at view time. Must log nothing.
- test_ledger_logs_mood_settling_up_inside_heartbeat (A3, the
  positive-sign direction): the mirror — unsettled at heartbeat
  start, settled at view time via the same positive event. Must log T.
- test_near_miss_counts_beyond_familiarity_window: the builder's
  judgment call (near-miss over the FULL ranked set, not the
  familiarity window ranked[:32]). A boosted record ranked below
  position 32 that is not admitted must still count as a near-miss.
- test_dream_view_does_not_leak_into_next_waking_tick: dream ticks
  build gain-carrying views in-process; the next QUIET waking tick
  (heartbeat builds no view) must not observe the stale dream view.
  Gains cleared before the wake: no new entry. Gains restored: the
  wake's own firings are logged.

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

import calibos_mind.cli as cli
from calibos_mind.gains import GainLedger
from calibos_mind.mood import (
    FAST_SETTLED, MOOD_BOOST, MOOD_THRESHOLD, mood_residue_boost_for,
)
from calibos_mind.statecongruence import state_congruent_boost_for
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
    """9 fillers + trust-concept record T + control C (r2 fixture)."""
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
    recorded (copies). Returns the call list."""
    calls = []
    orig = subject._live_mood

    def recording():
        res, fast = orig()
        calls.append((dict(res), dict(fast)))
        return res, fast

    subject._live_mood = recording
    subject.workspace.mood_provider = recording
    return calls


def _record_views(subject):
    """Record every view() call (admitted ids) and bracket the
    heartbeat. Returns (view_calls, hb_marks)."""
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
    return view_calls, hb_marks, orig_view, orig_hb


def _promise_kept_event():
    return Event("promise_kept", "neighbor",
                 "You did what you said you would do.",
                 intensity=1.0, valence=0.7, tags=("neighbor",))


# -- the mirror of the R1 defect (felt, update loses the firing) ----------

def test_ledger_logs_felt_firing_lost_by_update():
    """FAIL if the hook re-derives with post-update providers: the
    heartbeat's view ranks H WITH felt level 2 (boost 0.5, admitted),
    but the tick's update chases felt below the 0.65 band edge, so a
    post-update re-derivation would MISS the firing entirely. The
    observed view's side-channel must log it — the mirror of the R1
    false positive, in the direction the R1 battery did not cover."""
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.75, 2, 0.75)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    # Re-seed just inside the level-2 band with the actual staged at
    # zero: the update chases felt down by ~0.35 of the gap (~0.23),
    # landing ~0.43 — level 0/1, never 2 — while the view-time felt
    # 0.66 is level 2.
    _seed_felt(subject, 0.66, 2, 0.0)
    ws = subject.workspace
    h_rec = next(r for r in ws.records if r.id == ids["H"])
    assert state_congruent_boost_for(h_rec, {"hunger": 2}) == 0.5, \
        "premise: H carries the state-congruent gain at view time"
    view_calls, hb_marks, orig_view, orig_hb = _record_views(subject)
    try:
        subject.message("neighbor", "Hello there, lovely morning.")
        cli._run_tick(subject)
    finally:
        CalibosWorkspace.view = orig_view
        subject.heartbeat = orig_hb
    hb_end = dict(hb_marks)["hb-end"]
    # Premise: the heartbeat built a view and NO rebuild followed it
    # — the hook observes the heartbeat's pre-update view directly.
    assert hb_end >= 1, \
        f"premise: heartbeat must build a view, but built {hb_end}"
    assert len(view_calls) == hb_end, \
        f"premise: no post-heartbeat rebuild may rank anything, " \
        f"but {len(view_calls) - hb_end} extra view call(s) ran"
    # Premise: the update did chase felt out of level 2.
    post = subject.workspace.interoception_tracker.data["needs"]["hunger"]
    assert post["level"] != 2, \
        f"premise: felt must leave level 2 in the update, got {post}"
    # Premise: the observed view is the heartbeat's — H was admitted
    # in it — and the side-channel still says level 2 at view time.
    assert ids["H"] in subject.workspace._last_view_ids, \
        "premise: H was admitted in the tick's observed view"
    assert subject.workspace._last_view_felt_levels.get("hunger") == 2, \
        "premise: the observed view ranked on felt level 2"
    # Verdict: tick 2 logs H's state-congruent firing, even though
    # the post-update felt no longer carries it. The tick-2 entry
    # also names the two hunger-concept body records the heartbeat
    # itself minted ("I'm hungry." on tick 1, "That feeling is
    # easing." on tick 2 when the staged actual dropped the body
    # level): both were admitted in the observed view and both
    # genuinely carry the gain at view time, so all three firings
    # are correct — the verdict is that H is among them, and that
    # every logged firing hand-verifies against the observed view's
    # own side-channel.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 2, \
        f"tick 2 must log H's firing, but the ledger has " \
        f"{len(ledger.entries)} entries: {ledger.entries}"
    entry2 = ledger.entries[1]
    assert entry2["tick"] == 2
    fired = {f["id"]: f["gains"] for f in entry2["firings"]}
    assert fired.get(ids["H"]) == ["state-congruent"], \
        f"H's firing is missing from tick 2: {entry2}"
    # Hand-check, independently of derive_tick_gains: every logged
    # firing must carry its named gain under the observed view's own
    # side-channel providers, and the set must be exactly the
    # admitted records carrying a gain there.
    ws = subject.workspace
    felt = ws._last_view_felt_levels
    by_id = {r.id: r for r in ws.records}
    expected = {}
    for rid in ws._last_view_ids:
        rec = by_id.get(rid)
        if rec is None:
            continue
        if state_congruent_boost_for(rec, felt) == 0.5:
            expected[rid] = ["state-congruent"]
    assert fired == expected, \
        f"tick 2 firings must be exactly the admitted gain-carriers " \
        f"of the observed view: got {fired}, expected {expected}"


# -- mood crossings, positive-sign direction -------------------------------

def test_ledger_ignores_mood_crossing_up_inside_heartbeat():
    """A2, positive-sign direction: a promise_kept event moves trust
    UP across FAST_SETTLED inside the heartbeat — settled (+0.04) at
    heartbeat start, unsettled (~+0.15) at view time — so the mood
    gain does NOT fire at view time. The hook must read the view's
    own side-channel, not any pre-heartbeat reading, and log nothing
    for tick 2."""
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
    subject.enqueue(_promise_kept_event())
    cli._run_tick(subject)

    # Premise: the view-time reading (last provider call, and the
    # side-channel agree) is unsettled in the POSITIVE direction.
    assert len(calls) >= 2, \
        f"premise: snapshot + at least one view call, got {len(calls)}"
    view_res, view_fast = calls[-1]
    assert view_res["trust"] >= MOOD_THRESHOLD
    assert view_fast["trust"] > FAST_SETTLED, \
        f"premise: view-time fast deviation must be unsettled " \
        f"positive, got {view_fast['trust']}"
    ws = subject.workspace
    assert ws._last_view_mood_fast["trust"] == view_fast["trust"], \
        "premise: side-channel must carry the view-time reading"
    assert ids["T"] in ws._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    t_rec = next(r for r in ws.records if r.id == ids["T"])
    assert mood_residue_boost_for(t_rec, view_res, view_fast) == 0.0, \
        "premise: T carried no mood gain at view time"
    # Verdict: tick 2 contributes no firing entry.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"tick 2 must log nothing: T carried no mood gain when the " \
        f"observed view ranked it, but the ledger recorded " \
        f"{ledger.entries[1:]}"


def test_ledger_logs_mood_settling_up_inside_heartbeat():
    """A3, positive-sign direction: the mirror — unsettled (-0.16)
    at heartbeat start, settled (~-0.05) at view time via the same
    positive event. The mood gain DOES fire at view time and tick 2
    must log T's firing."""
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    _seed_mood(subject, "trust", 0.5)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    _seed_mood(subject, "trust", 0.5)
    _stage_deviation(subject, "trust", -0.16)
    calls = _record_mood_calls(subject)
    res, fast = subject.workspace.mood_provider()
    assert res["trust"] >= MOOD_THRESHOLD, \
        "premise: residue above threshold at heartbeat start"
    assert abs(fast["trust"]) > FAST_SETTLED, \
        "premise: fast deviation unsettled at heartbeat start"
    calls.clear()
    subject.enqueue(_promise_kept_event())
    cli._run_tick(subject)

    # Premise: the view-time reading (last provider call, and the
    # side-channel agree) is settled.
    assert len(calls) >= 2, \
        f"premise: snapshot + at least one view call, got {len(calls)}"
    view_res, view_fast = calls[-1]
    assert view_res["trust"] >= MOOD_THRESHOLD
    assert abs(view_fast["trust"]) <= FAST_SETTLED, \
        f"premise: view-time fast deviation must be settled, " \
        f"got {view_fast['trust']}"
    ws = subject.workspace
    assert ws._last_view_mood_fast["trust"] == view_fast["trust"], \
        "premise: side-channel must carry the view-time reading"
    assert ids["T"] in ws._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    t_rec = next(r for r in ws.records if r.id == ids["T"])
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


# -- near-miss window boundary -----------------------------------------------

def test_near_miss_counts_beyond_familiarity_window():
    """The builder's judgment call: near-miss is counted over the
    FULL ranked set, not the familiarity window (ranked[:32]) the
    _last_near_miss_ids side-channel covers. A boosted record ranked
    below position 32 that is not admitted must still count. With 35
    fillers at importance 1.0, the low-importance boosted record T2
    ranks ~37th — outside any 32-window — while T (boosted,
    importance 0.9) is admitted and writes the entry."""
    subject = _init_store()
    ids = {}
    # 35 DISTINCT filler texts, spread across the thought / memory /
    # perception classes: near-duplicate wording would be deduped out
    # of the ranked set (the _dedupe pass drops near-identical token
    # sets within a class), and a single class would hit its
    # _fill_capped ceiling (thought 4 / memory 4 / perception 3) and
    # let the scan admit records ranked far below — either failure
    # collapses the layout the test needs. Each filler is topically
    # distinct, so all 35 survive ranking.
    _thought = [
        "The violin case smells of rosin and old train stations.",
        "A copper kettle whistles once, then thinks better of it.",
        "The orchard ladder leans where the apples fell last week.",
        "Marble steps stay cool even in the afternoon sun.",
        "A telescope on the balcony points at nothing in particular.",
        "The bakery door sticks every morning until the ovens warm.",
        "Snow settles on the fence posts in uneven white caps.",
        "A harbor bell answers a gull nobody can see.",
        "The library clock runs three minutes slow on purpose.",
        "A willow branch brushes the roof whenever the wind turns.",
        "The compass needle wobbles before it settles north.",
        "A lantern left burning in the hallway all night long.",
    ]
    _memory = [
        "The meadow path disappears into fog by the second gate.",
        "A velvet curtain catches dust in the late light.",
        "The anchor chain rattles against the dock at low tide.",
        "A bicycle bell rings twice from somewhere down the lane.",
        "The river moves faster after rain than anyone expects.",
        "A mirror in the stairwell shows the landing twice over.",
        "The garden gate squeaks on the same hinge every spring.",
        "A train whistle crosses the valley just after midnight.",
        "The kitchen radio plays a song nobody can quite name.",
        "A candle burns lower on the left side than the right.",
        "The attic window frames a single bare branch.",
        "A postman leaves footprints across the frosted lawn.",
    ]
    _perception = [
        "The cellar smells of apples and damp stone together.",
        "A paper boat drifts under the footbridge at noon.",
        "The blacksmith's anvil rings once and then goes quiet.",
        "A flock of starlings turns above the rooftops at dusk.",
        "The old mill wheel creaks but never quite stops.",
        "A lighthouse beam sweeps the water every twelve seconds.",
        "The tailor's thimble rolls off the table and under the rug.",
        "A shepherd counts the flock twice before the gate closes.",
        "The printing press clunks into rhythm after the first page.",
        "A beekeeper's veil hangs on a nail by the back door.",
        "The cobbler hammers a sole while the rain drums the roof.",
    ]
    assert len(_thought) + len(_memory) + len(_perception) == 35
    with subject._transaction():
        for i, text in enumerate(_thought):
            ids[f"F{i}"] = subject._add("thought", text).id
        for i, text in enumerate(_memory):
            ids[f"M{i}"] = subject._add("memory", text).id
        for i, text in enumerate(_perception):
            ids[f"P{i}"] = subject._add("perception", text).id
        ids["T"] = subject._add(
            "memory", "A quiet note about the garden gate.",
            concepts=("attachment",)).id
        ids["T2"] = subject._add(
            "memory", "A second note about the garden gate latch.",
            concepts=("attachment",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_thought)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for i in range(len(_memory)):
        tracker.add_importance(ids[f"M{i}"], 0, 1.0)
    for i in range(len(_perception)):
        tracker.add_importance(ids[f"P{i}"], 0, 1.0)
    tracker.add_importance(ids["T"], 0, 0.9)
    tracker.add_importance(ids["T2"], 0, 0.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    _seed_mood(subject, "attachment", 0.5)
    cli._run_tick(subject)

    ws = subject.workspace
    ranked = ws._last_ranked_ids
    t2_rank = ranked.index(ids["T2"])
    # Premise: T2 ranks below position 32 — outside the familiarity
    # window — and is not admitted.
    assert t2_rank >= 32, \
        f"premise: T2 must rank below the 32-window, got rank {t2_rank}"
    assert ids["T2"] not in ws._last_view_ids, \
        "premise: T2 must not be admitted"
    assert ids["T"] in ws._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    # The familiarity-window side-channel must NOT contain T2 (that
    # is the window reading, which would miss it).
    assert ids["T2"] not in ws._last_near_miss_ids, \
        "premise: T2 is outside the familiarity window by construction"
    # Verdict: the ledger's near-miss still counts T2 (full ranked
    # set), with T as the admitted firing.
    ledger = GainLedger(cli.GAINS)
    assert ledger.entries == [{
        "tick": 1,
        "firings": [{"id": ids["T"], "gains": ["mood-residue"]}],
        "near_miss": {"state-congruent": 0, "mood-residue": 1},
    }], f"tick 1 entry is wrong: {ledger.entries}"


# -- dream isolation: a dream view must not leak into the next wake ---------

def _clear_gains(subject):
    """Clear both gain providers via their sidecars (so the next
    tick's _restore picks the cleared state up): mood residue to 0,
    felt hunger out of the pressing band, actual hunger low."""
    mtracker = subject.workspace.mood_tracker
    mtracker.data["residues"] = {"trust": 0.0}
    mtracker.save()
    itracker = subject.workspace.interoception_tracker
    itracker.data["needs"]["hunger"] = {
        "felt": 0.1, "last_tick": 0, "level": 0}
    itracker.save()
    with subject._transaction():
        subject.engine.state.needs["hunger"] = 0.1


def _seed_gains(subject):
    _seed_mood(subject, "trust", 0.5)
    _seed_felt(subject, 0.75, 2, 0.75)


def test_dream_view_does_not_leak_into_next_waking_tick():
    """Dream ticks build gain-carrying views in-process (the dream
    view admits T with the mood gain and H with the state-congruent
    gain — the dream is woken by staging the actual hunger to 0.0,
    so its _project_body sees a body-level drop and warrants
    cognition). The next waking tick is QUIET (heartbeat builds no
    view), with both gain providers cleared — so its rebuilt view
    carries no gain and must log nothing. If the hook observed the
    stale dream view, it would log the dream's firings under the
    waking tick. Then, with the gains restored, a second wake must
    log the wake's own firings."""
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    # H (hunger) alongside T (trust) on the same cutoff layout.
    with subject._transaction():
        ids["H"] = subject._add(
            "memory", "A note about feeling hungry at noon.",
            concepts=("hunger",)).id
    tracker = subject.workspace.salience_tracker
    tracker.add_importance(ids["H"], 0, 1.0)
    tracker.save()
    _seed_gains(subject)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"
    assert {f["id"] for e in GainLedger(cli.GAINS).entries
            for f in e["firings"]} == {ids["T"], ids["H"]}, \
        f"premise: tick 1 must fire T and H, got " \
        f"{GainLedger(cli.GAINS).entries}"

    # Wake the dream: stage the ACTUAL hunger to 0.0 so the dream's
    # _project_body sees the body level drop 2 -> 0 and warrants
    # cognition (the felt levels the view ranks on are untouched —
    # still level 2 — so the dream view stays gain-carrying).
    # Exactly ONE dream tick: it thinks, building the view whose
    # side-channel the premise reads. A second dream tick would
    # _restore at its transaction start (fresh workspace, empty
    # side-channel) and think nothing — the body level already
    # dropped — leaving _last_view_ids empty and the premise vacuous.
    with subject._transaction():
        subject.engine.state.needs["hunger"] = 0.0
    subject.dream_tick()
    # Premise: the dream view IS gain-carrying and its side-channel
    # is still sitting in memory after the dream — the stale state
    # this test exists to catch. (The dream is woken by staging the
    # actual hunger to 0.0 first: the dream's _project_body sees the
    # body level drop 2 -> 0, mints "That feeling is easing.", and
    # warrants cognition — without a body or temporal change a dream
    # thinks nothing and builds no view at all.)
    ws = subject.workspace
    assert ids["T"] in ws._last_view_ids, \
        "premise: the dream view admitted T"
    assert ids["H"] in ws._last_view_ids, \
        "premise: the dream view admitted H"
    assert ws._last_view_mood_residues.get("trust", 0) >= MOOD_THRESHOLD, \
        "premise: the dream view ranked on a firing residue"
    assert ws._last_view_felt_levels.get("hunger") == 2, \
        "premise: the dream view ranked on felt level 2"

    # Phase A: gains cleared, quiet wake — must log nothing.
    _clear_gains(subject)
    view_calls, hb_marks, orig_view, orig_hb = _record_views(subject)
    try:
        cli._run_tick(subject)
    finally:
        CalibosWorkspace.view = orig_view
        subject.heartbeat = orig_hb
    hb_end = dict(hb_marks)["hb-end"]
    assert hb_end == 0, \
        f"premise: tick 2 must be quiet (heartbeat builds no view), " \
        f"but it built {hb_end}"
    assert len(view_calls) == 1, \
        f"premise: exactly one rebuilt view on the quiet tick, " \
        f"got {len(view_calls)}"
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"quiet tick 2 with cleared gains must log nothing, but the " \
        f"ledger recorded {ledger.entries[1:]} — the dream view leaked"

    # Phase B: gains restored, wake again — must log the wake's own
    # firings (T mood, H state-congruent). No quiet premise here:
    # re-seeding the actual hunger back to 0.75 is itself a body
    # change, so the heartbeat may think; either way the hook must
    # observe THIS tick's view (heartbeat's or rebuild's), not the
    # dream's.
    _seed_gains(subject)
    cli._run_tick(subject)
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 2, \
        f"tick 3 with restored gains must log the wake's " \
        f"firings, but the ledger has {len(ledger.entries)} entries"
    assert ledger.entries[1]["tick"] == 3
    # T and H must be among the firings — and the set must be
    # exactly the admitted gain-carriers of the observed view. The
    # entry also names the hunger-concept body records the ticks
    # themselves minted (the dream's "That feeling is easing." and
    # tick 3's "I'm hungry."): both were admitted in the observed
    # view and both genuinely carry the gain at view time, so they
    # belong there — the verdict is the hand-check, not a two-id
    # guess at the set.
    entry3 = ledger.entries[1]
    fired = {f["id"]: f["gains"] for f in entry3["firings"]}
    assert fired.get(ids["T"]) == ["mood-residue"], \
        f"T's firing is missing from tick 3: {entry3}"
    assert fired.get(ids["H"]) == ["state-congruent"], \
        f"H's firing is missing from tick 3: {entry3}"
    ws = subject.workspace
    felt = ws._last_view_felt_levels
    residues = ws._last_view_mood_residues
    fast = ws._last_view_mood_fast
    by_id = {r.id: r for r in ws.records}
    expected = {}
    for rid in ws._last_view_ids:
        rec = by_id.get(rid)
        if rec is None:
            continue
        gains = []
        if state_congruent_boost_for(rec, felt) == 0.5:
            gains.append("state-congruent")
        if mood_residue_boost_for(rec, residues, fast) == MOOD_BOOST:
            gains.append("mood-residue")
        if gains:
            expected[rid] = gains
    assert fired == expected, \
        f"tick 3 firings must be exactly the admitted gain-carriers " \
        f"of the observed view: got {fired}, expected {expected}"
