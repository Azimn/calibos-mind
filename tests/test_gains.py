"""Tests for the affect-gain firing ledger (Domain 10, Affect and emotion).

Spec: research/specs/spec-gain-firings-ledger-2026-12-08.md
All fixtures on /tmp — the live store is never touched.

The mechanism: calibos_mind/gains.py — a GainLedger owning the
gain_firings.json sidecar, fed ONLY from cli._run_tick (re-deriving
both affect gains for the tick's admitted view by calling the gain
functions with the live providers, exactly as an external probe
would), plus a read-only `mind gains` report command. A record on
which both gains fire gets one entry naming both gains.

Ranking control (mirrors test_mood.py / test_statecongruence.py):
cmd_init seeds 5 cartridge records (pinned, MAX_PINNED=6), so the
view has room for 10 unpinned records. 10 fillers at importance 1.0
(activation 0.6) + target/control at 0.9 (0.54): a boosted target
(0.54 + 0.5 = 1.04) ranks first among the unpinned and is admitted,
while the otherwise-identical control stays below the cut. A second
boosted record at importance 0.0 (0.5 with the boost) ranks below the
control and near-misses.

Provider staging (probed 2026-12-08, two identical runs):
- Mood gain: mood.json residue {"attachment": 0.5} + engine pressures
  at their baselines (fast deviation 0.0). The heartbeat leaves the
  attachment pressure at 0.206 (fast deviation 0.006, still settled),
  so the gain fires before AND after the tick.
- State-congruent gain: interoception.json hunger felt 0.75, level 2
  (hunger is NOT in LOW_IS_BAD, so urgency == felt value; 0.75 is
  inside the level-2 band [0.65, 0.85)) + engine hunger staged at
  0.75. The tick's interoception update chases felt toward an actual
  that barely moved (0.752), so the level holds at 2 after the tick.
  (A felt 0.25 seed does NOT hold: urgency 0.25 reads level 0 after
  the update — the probe caught this before the tests were written.)
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import types
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from digital_subject.models import Event
from jelly_psiduck.endogenous import SituatedCognition

import calibos_mind.cli as cli
from calibos_mind.gains import (
    GAIN_MOOD_RESIDUE,
    GAIN_STATE_CONGRUENT,
    GAINS,
    RECENT_LIMIT,
    GainLedger,
    derive_tick_gains,
    format_gains_report,
    gains_report,
)
from calibos_mind.mood import (
    FAST_SETTLED,
    MOOD_BOOST,
    MOOD_THRESHOLD,
    mood_residue_boost_for,
)
from calibos_mind.statecongruence import state_congruent_boost_for
from conftest import redirect_all_cli_paths


# -- fixtures ---------------------------------------------------------------

def _tmp():
    return Path(tempfile.mkdtemp(prefix="gains-test-"))


def _stub(rid, concepts=(), available=True):
    r = types.SimpleNamespace()
    r.id = rid
    r.first_person = f"stub record {rid}"
    r.concepts = concepts
    r.available_to_cognition = available
    return r


def _ledger(tmp: Path):
    return GainLedger(tmp / "gain_firings.json")


def _init_store(provider=None):
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject(provider=provider)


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
    ("perception", "The floorboards creak in a new place by the door."),
]


def _seed_cutoff_store(subject, target_importance=0.9):
    """10 fillers + mood target + mood near-miss + hunger target +
    control. Returns ids dict. Importance is saved: the tick path
    _restores the workspace from the sidecar, so unsaved importance
    would be lost before the tick runs."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add(
            "memory", "A quiet note about the garden gate.",
            concepts=("attachment",)).id
        ids["T2"] = subject._add(
            "memory", "A second note about the garden gate latch.",
            concepts=("attachment",)).id
        ids["H"] = subject._add(
            "memory", "A note about feeling hungry at noon.",
            concepts=("hunger",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("T", "H", "C"):
        tracker.add_importance(ids[key], 0, target_importance)
    tracker.add_importance(ids["T2"], 0, 0.0)
    tracker.save()
    return ids


def _seed_both_gains_store(subject):
    """10 fillers + one record carrying BOTH gain concepts + control."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["B"] = subject._add(
            "memory", "A note about the garden gate, feeling hungry.",
            concepts=("hunger", "attachment")).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("B", "C"):
        tracker.add_importance(ids[key], 0, 0.9)
    tracker.save()
    return ids


def _seed_mood(subject, residue=0.5):
    """Drive the mood residue sidecar to a firing state and save it
    (the tick path _restores from the file)."""
    mtracker = subject.workspace.mood_tracker
    mtracker.data["residues"] = {"attachment": residue}
    mtracker.save()


def _seed_mood_pressure(subject, pressure, residue):
    """Drive one pressure's mood residue to a firing state and save it
    (the tick path _restores from the file)."""
    mtracker = subject.workspace.mood_tracker
    mtracker.data["residues"] = {pressure: residue}
    mtracker.save()


def _seed_felt_hunger(subject, felt=0.75, level=2, actual=0.75):
    """Seed the felt body (hunger at a pressing level) and stage the
    engine's actual hunger at the same value, so the tick's
    interoception update holds the level instead of collapsing it."""
    itracker = subject.workspace.interoception_tracker
    itracker.data["needs"]["hunger"] = {
        "felt": felt, "last_tick": 0, "level": level}
    itracker.save()
    with subject._transaction():
        subject.engine.state.needs["hunger"] = actual


def _seed_cutoff_9(subject):
    """9 fillers + hunger record H + control C. Room is 10 unpinned
    (VIEW_LIMIT 16 - 6 pinned), so H at importance 1.0 ties the
    fillers and is admitted 10th on store order, WITHOUT any boost.
    (Critic round-2 timing fixture: H's admission must not depend on
    the gain, so a felt-band crossing inside the tick isolates the
    ledger's provider-timing choice.)"""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS[:9]):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["H"] = subject._add(
            "memory", "A note about feeling hungry at noon.",
            concepts=("hunger",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(9):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    tracker.add_importance(ids["H"], 0, 1.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    return ids


def _seed_felt(subject, felt, level, actual):
    """Seed the felt body at (felt, level) and stage the engine's
    actual need at the same value — the tick's interoception update
    chases felt toward actual, so a felt just below a band edge
    crosses it inside the update. (Critic round-2 timing fixture.)"""
    itracker = subject.workspace.interoception_tracker
    itracker.data["needs"]["hunger"] = {
        "felt": felt, "last_tick": 0, "level": level}
    itracker.save()
    with subject._transaction():
        subject.engine.state.needs["hunger"] = actual


def _stage_attachment_deviation(subject, deviation):
    """Stage the engine's attachment pressure at baseline + deviation
    (a settled negative deviation the mood update decays the residue
    against). The baseline is read from the engine, never hardcoded."""
    base = subject.engine.state.pressure_baselines["attachment"]
    with subject._transaction():
        subject.engine.state.pressures["attachment"] = base + deviation


def _stage_deviation(subject, pressure, deviation):
    """Stage one engine pressure at baseline + deviation. The baseline
    is read from the engine, never hardcoded."""
    base = subject.engine.state.pressure_baselines[pressure]
    with subject._transaction():
        subject.engine.state.pressures[pressure] = base + deviation


def _seed_cutoff_trust(subject):
    """9 fillers + trust-concept record T + control C. T at importance
    1.0 ties the fillers and is admitted on activation alone, so its
    admission never depends on the mood gain. (Critic round-3 timing
    fixture: a fast-deviation crossing inside the heartbeat isolates
    the ledger's provider-timing choice.)"""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS[:9]):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add(
            "memory", "A quiet note about the garden gate.",
            concepts=("trust",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(9):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    tracker.add_importance(ids["T"], 0, 1.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    return ids


def _betrayal_event():
    return Event("betrayal", "neighbor",
                 "You used my trust against me.",
                 intensity=1.0, valence=-0.9, tags=("neighbor",))


def _gains_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_gains(argparse.Namespace())
    return buf.getvalue()


def _snapshot_files(root: Path):
    return {p for p in sorted(root.rglob("*")) if p.is_file()}


# -- constants ---------------------------------------------------------------

def test_constants_pinned():
    assert GAIN_STATE_CONGRUENT == "state-congruent"
    assert GAIN_MOOD_RESIDUE == "mood-residue"
    assert GAINS == ("state-congruent", "mood-residue")
    assert RECENT_LIMIT == 10


# -- unit: ledger observe/save/load ------------------------------------------

def test_observe_save_load_roundtrip_and_replay_bytes():
    tmp = _tmp()
    ledger = _ledger(tmp)
    assert ledger.observe(1, [{"id": "experience-7", "gains": ["mood-residue"]}],
                          {"state-congruent": 0, "mood-residue": 1}) is True
    assert ledger.observe(2, [{"id": "experience-9",
                               "gains": ["state-congruent", "mood-residue"]}],
                          {"state-congruent": 1, "mood-residue": 0}) is True
    ledger.save()
    body = (tmp / "gain_firings.json").read_bytes()
    # Same observe sequence on a second ledger: byte-identical sidecar.
    tmp2 = _tmp()
    ledger2 = _ledger(tmp2)
    ledger2.observe(1, [{"id": "experience-7", "gains": ["mood-residue"]}],
                    {"state-congruent": 0, "mood-residue": 1})
    ledger2.observe(2, [{"id": "experience-9",
                         "gains": ["state-congruent", "mood-residue"]}],
                    {"state-congruent": 1, "mood-residue": 0})
    ledger2.save()
    assert (tmp2 / "gain_firings.json").read_bytes() == body
    # Load round-trip: identical entries, totals, recent order.
    loaded = _ledger(tmp)
    assert loaded.entries == ledger.entries
    assert loaded.totals() == {"state-congruent": 1, "mood-residue": 2}
    assert loaded.near_miss_totals() == {"state-congruent": 1,
                                         "mood-residue": 1}
    assert loaded.recent() == [
        {"tick": 2, "id": "experience-9",
         "gains": ["state-congruent", "mood-residue"]},
        {"tick": 1, "id": "experience-7", "gains": ["mood-residue"]},
    ]


def test_observe_empty_firings_records_near_miss():
    """A zero-firing tick with near-miss counts is representable at the
    observe level: the >= 1 admitted firing gate lives at the _run_tick
    call site, not in observe(). This is the spec's near-miss-only
    fitness case; the tick path never writes such an entry (pinned by
    test_near_miss_only_tick_writes_nothing below)."""
    tmp = _tmp()
    ledger = _ledger(tmp)
    assert ledger.observe(4, [], {"state-congruent": 2,
                                  "mood-residue": 0}) is True
    ledger.save()
    loaded = _ledger(tmp)
    assert loaded.entries == [{
        "tick": 4, "firings": [],
        "near_miss": {"state-congruent": 2, "mood-residue": 0}}]
    assert loaded.totals() == {"state-congruent": 0, "mood-residue": 0}
    assert loaded.near_miss_totals() == {"state-congruent": 2,
                                         "mood-residue": 0}
    assert loaded.recent() == []


def test_observe_rejects_nonincreasing_tick():
    tmp = _tmp()
    ledger = _ledger(tmp)
    ledger.observe(5, [{"id": "experience-1", "gains": ["mood-residue"]}],
                   {"state-congruent": 0, "mood-residue": 0})
    before = ledger.entries
    with pytest.raises(ValueError):
        ledger.observe(5, [{"id": "experience-2", "gains": ["mood-residue"]}],
                       {"state-congruent": 0, "mood-residue": 0})
    with pytest.raises(ValueError):
        ledger.observe(3, [{"id": "experience-2", "gains": ["mood-residue"]}],
                       {"state-congruent": 0, "mood-residue": 0})
    assert ledger.entries == before, "a rejected observe must not mutate"


def test_observe_validates_before_mutating():
    tmp = _tmp()
    ledger = _ledger(tmp)
    ledger.observe(1, [{"id": "experience-1", "gains": ["mood-residue"]}],
                   {"state-congruent": 0, "mood-residue": 0})
    before = ledger.entries
    with pytest.raises(ValueError):
        ledger.observe(2, [{"id": "experience-2", "gains": ["no-such-gain"]}],
                       {"state-congruent": 0, "mood-residue": 0})
    with pytest.raises(ValueError):
        ledger.observe(2, [{"id": "experience-2", "gains": ["mood-residue"]}],
                       {"state-congruent": -1, "mood-residue": 0})
    with pytest.raises(ValueError):
        ledger.observe(2, [{"id": "experience-2", "gains": ["mood-residue"]},
                           {"id": "experience-2", "gains": ["mood-residue"]}],
                       {"state-congruent": 0, "mood-residue": 0})
    assert ledger.entries == before


def test_recent_limit():
    tmp = _tmp()
    ledger = _ledger(tmp)
    for tick in range(1, 15):
        ledger.observe(tick, [{"id": f"experience-{tick}",
                               "gains": ["mood-residue"]}],
                       {"state-congruent": 0, "mood-residue": 0})
    assert len(ledger.recent()) == RECENT_LIMIT
    assert ledger.recent()[0] == {"tick": 14, "id": "experience-14",
                                  "gains": ["mood-residue"]}
    assert ledger.recent()[-1] == {"tick": 5, "id": "experience-5",
                                   "gains": ["mood-residue"]}
    assert ledger.recent(2)[0]["tick"] == 14
    assert ledger.recent(0) == []


# -- unit: corrupt sidecar fails loud ----------------------------------------

_CORRUPT_BODIES = [
    ("bad JSON", "{corrupt"),
    ("non-dict top level", "[1, 2, 3]"),
    ("missing ticks section", '{"other": []}'),
    ("ticks not a list", '{"ticks": {}}'),
    ("entry not an object", '{"ticks": [42]}'),
    ("entry missing tick", '{"ticks": [{"firings": [], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("tick not an integer", '{"ticks": [{"tick": "1", "firings": [], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("negative tick", '{"ticks": [{"tick": -1, "firings": [], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("entry missing firings", '{"ticks": [{"tick": 1, '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("firing missing id", '{"ticks": [{"tick": 1, '
     '"firings": [{"gains": ["mood-residue"]}], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("firing missing gains", '{"ticks": [{"tick": 1, '
     '"firings": [{"id": "experience-1"}], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("unknown gain in firing", '{"ticks": [{"tick": 1, '
     '"firings": [{"id": "experience-1", "gains": ["self-gain"]}], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("duplicate gain in firing", '{"ticks": [{"tick": 1, '
     '"firings": [{"id": "experience-1", '
     '"gains": ["mood-residue", "mood-residue"]}], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("duplicate id in firings", '{"ticks": [{"tick": 1, '
     '"firings": [{"id": "experience-1", "gains": ["mood-residue"]}, '
     '{"id": "experience-1", "gains": ["state-congruent"]}], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0}}]}'),
    ("entry missing near_miss", '{"ticks": [{"tick": 1, '
     '"firings": []}]}'),
    ("near_miss missing a gain", '{"ticks": [{"tick": 1, "firings": [], '
     '"near_miss": {"mood-residue": 0}}]}'),
    ("unknown gain in near_miss", '{"ticks": [{"tick": 1, "firings": [], '
     '"near_miss": {"state-congruent": 0, "mood-residue": 0, '
     '"self-gain": 1}}]}'),
    ("negative near_miss count", '{"ticks": [{"tick": 1, "firings": [], '
     '"near_miss": {"state-congruent": -1, "mood-residue": 0}}]}'),
    ("duplicate tick", '{"ticks": ['
     '{"tick": 1, "firings": [], "near_miss": {"state-congruent": 0, '
     '"mood-residue": 0}}, '
     '{"tick": 1, "firings": [], "near_miss": {"state-congruent": 0, '
     '"mood-residue": 0}}]}'),
    ("ticks out of order", '{"ticks": ['
     '{"tick": 3, "firings": [], "near_miss": {"state-congruent": 0, '
     '"mood-residue": 0}}, '
     '{"tick": 2, "firings": [], "near_miss": {"state-congruent": 0, '
     '"mood-residue": 0}}]}'),
]


@pytest.mark.parametrize("name,body", _CORRUPT_BODIES)
def test_corrupt_sidecar_fails_loud(name, body):
    tmp = _tmp()
    (tmp / "gain_firings.json").write_text(body, encoding="utf-8")
    with pytest.raises(ValueError):
        _ledger(tmp)


def test_empty_ticks_list_loads_clean():
    tmp = _tmp()
    (tmp / "gain_firings.json").write_text('{"ticks": []}',
                                          encoding="utf-8")
    ledger = _ledger(tmp)
    assert ledger.entries == []
    assert ledger.totals() == {"state-congruent": 0, "mood-residue": 0}


# -- unit: derive_tick_gains ---------------------------------------------------

def test_derive_admitted_firings_both_gains_one_entry():
    records = [
        _stub("experience-1", ("hunger", "attachment")),
        _stub("experience-2", ("hunger",)),
        _stub("experience-3", ()),
    ]
    firings, near_miss = derive_tick_gains(
        records, ("experience-1", "experience-2", "experience-3"),
        frozenset(), {"hunger": 2}, {"attachment": 0.5}, {"attachment": 0.0})
    assert firings == [
        {"id": "experience-1",
         "gains": ["state-congruent", "mood-residue"]},
        {"id": "experience-2", "gains": ["state-congruent"]},
    ]
    assert near_miss == {"state-congruent": 0, "mood-residue": 0}


def test_derive_near_miss_counts_only_ranked_non_admitted():
    records = [
        _stub("experience-1", ("attachment",)),   # admitted, boosted
        _stub("experience-2", ("attachment",)),   # ranked, not admitted
        _stub("experience-3", ("hunger",)),       # ranked, not admitted
        _stub("experience-4", ()),                # unboosted, not admitted
    ]
    firings, near_miss = derive_tick_gains(
        records, ("experience-1",), frozenset(), {"hunger": 2},
        {"attachment": 0.5}, {"attachment": 0.0})
    assert firings == [{"id": "experience-1", "gains": ["mood-residue"]}]
    assert near_miss == {"state-congruent": 1, "mood-residue": 1}


def test_derive_excludes_archived_and_unavailable_from_near_miss():
    records = [
        _stub("experience-1", ("attachment",)),            # archived
        _stub("experience-2", ("attachment",),
              available=False),                            # unavailable
        _stub("experience-3", ("attachment",)),            # genuine near-miss
    ]
    firings, near_miss = derive_tick_gains(
        records, (), {"experience-1"}, {}, {"attachment": 0.5},
        {"attachment": 0.0})
    assert firings == []
    assert near_miss == {"state-congruent": 0, "mood-residue": 1}


def test_derive_none_providers_fire_nothing():
    records = [_stub("experience-1", ("hunger", "attachment"))]
    firings, near_miss = derive_tick_gains(
        records, ("experience-1",), frozenset(), None, None, None)
    assert firings == []
    assert near_miss == {"state-congruent": 0, "mood-residue": 0}


def test_derive_malformed_provider_inputs_fire_nothing():
    records = [_stub("experience-1", ("hunger", "attachment"))]
    firings, near_miss = derive_tick_gains(
        records, ("experience-1",), frozenset(), ["hunger"],
        "high", {"attachment": "low"})
    assert firings == []
    assert near_miss == {"state-congruent": 0, "mood-residue": 0}


def test_derive_stale_admitted_id_skipped():
    records = [_stub("experience-1", ("attachment",))]
    firings, near_miss = derive_tick_gains(
        records, ("experience-99", "experience-1"), frozenset(), {},
        {"attachment": 0.5}, {"attachment": 0.0})
    assert firings == [{"id": "experience-1", "gains": ["mood-residue"]}]
    assert near_miss == {"state-congruent": 0, "mood-residue": 0}


def test_derive_live_spike_blocks_mood_gain():
    # Residue above threshold but fast deviation unsettled: the mood
    # gain is exactly 0, so neither an admission nor a near-miss.
    records = [_stub("experience-1", ("attachment",))]
    firings, near_miss = derive_tick_gains(
        records, ("experience-1",), frozenset(), {},
        {"attachment": 0.5}, {"attachment": 0.8})
    assert firings == []
    assert near_miss == {"state-congruent": 0, "mood-residue": 0}


def test_derive_ranked_ids_bound_near_miss():
    """The ranked set bounds the near-miss (critic round 3, B2): a
    record in the store but NOT in the view's ranked set — minted
    after the view was built, so no view ever ranked it — is never a
    near-miss, even though it carries the gain. A ranked non-admitted
    record still counts. Without ranked_ids (direct unit calls only)
    every store record stays a candidate, preserving the old
    behavior."""
    records = [
        _stub("experience-1", ("attachment",)),   # admitted, boosted
        _stub("experience-2", ("attachment",)),   # ranked, not admitted
        _stub("experience-3", ("attachment",)),   # minted after the view
    ]
    ranked = ("experience-1", "experience-2")
    firings, near_miss = derive_tick_gains(
        records, ("experience-1",), frozenset(), {},
        {"attachment": 0.5}, {"attachment": 0.0},
        ranked_ids=ranked)
    assert firings == [{"id": "experience-1", "gains": ["mood-residue"]}]
    assert near_miss == {"state-congruent": 0, "mood-residue": 1}
    # Same store without the ranked set: the post-view record counts.
    _, near_miss_all = derive_tick_gains(
        records, ("experience-1",), frozenset(), {},
        {"attachment": 0.5}, {"attachment": 0.0})
    assert near_miss_all == {"state-congruent": 0, "mood-residue": 2}


def test_derive_felt_level_bands():
    # Only felt level exactly 2 fires the state-congruent gain.
    records = [_stub("experience-1", ("hunger",))]
    for level in (0, 1, 3):
        firings, _ = derive_tick_gains(
            records, ("experience-1",), frozenset(), {"hunger": level},
            {}, {})
        assert firings == [], f"felt level {level} must not fire"
    firings, _ = derive_tick_gains(
        records, ("experience-1",), frozenset(), {"hunger": 2}, {}, {})
    assert firings == [{"id": "experience-1",
                        "gains": ["state-congruent"]}]


# -- unit: report + format ------------------------------------------------------

def _mood_rep_stub(would_be_counts=None, would_be_ids=(), has_state=True):
    return {
        "has_mood_state": has_state,
        "would_be_counts": would_be_counts or {},
        "would_be_boosted": [{"id": rid, "pressures": ["attachment"]}
                             for rid in would_be_ids],
    }


def test_report_totals_rates_recent():
    tmp = _tmp()
    ledger = _ledger(tmp)
    ledger.observe(1, [{"id": "experience-7", "gains": ["mood-residue"]}],
                   {"state-congruent": 0, "mood-residue": 1})
    ledger.observe(3, [{"id": "experience-9",
                        "gains": ["state-congruent", "mood-residue"]}],
                   {"state-congruent": 1, "mood-residue": 0})
    rep = gains_report(ledger, _mood_rep_stub(), 10)
    assert rep["has_ledger"] is True
    assert rep["ticks_recorded"] == 2
    assert rep["first_tick"] == 1
    assert rep["last_tick"] == 3
    assert rep["current_tick"] == 10
    assert rep["totals"] == {"state-congruent": 1, "mood-residue": 2}
    assert rep["rates_per_100_ticks"] == {"state-congruent": 10.0,
                                         "mood-residue": 20.0}
    assert rep["near_miss_totals"] == {"state-congruent": 1,
                                       "mood-residue": 1}
    assert rep["recent"] == [
        {"tick": 3, "id": "experience-9",
         "gains": ["state-congruent", "mood-residue"]},
        {"tick": 1, "id": "experience-7", "gains": ["mood-residue"]},
    ]
    assert rep["would_be"] == {"has_mood_state": True, "counts": {},
                               "total_records": 0}


def test_report_empty_states():
    rep = gains_report(None, None, 0)
    assert rep["has_ledger"] is False
    assert rep["ticks_recorded"] == 0
    assert rep["first_tick"] is None
    assert rep["last_tick"] is None
    assert rep["totals"] == {"state-congruent": 0, "mood-residue": 0}
    assert rep["rates_per_100_ticks"] == {"state-congruent": None,
                                         "mood-residue": None}
    assert rep["recent"] == []
    assert rep["would_be"] == {"has_mood_state": False, "counts": {},
                               "total_records": 0}
    text = format_gains_report(rep)
    assert "no ledger — no gain firings recorded yet" in text
    assert "totals: none recorded" in text
    assert "rate per 100 ticks: undefined — no ticks elapsed" in text
    assert "most recent firings: none" in text
    assert "no mood state — no mood tracker configured" in text


def test_report_zero_firings_over_elapsed_ticks_is_a_real_rate():
    # Zero firings over 500 elapsed ticks is a 0.00 rate with a stated
    # denominator — data, not a silent default.
    tmp = _tmp()
    ledger = _ledger(tmp)
    ledger.observe(4, [], {"state-congruent": 2, "mood-residue": 0})
    rep = gains_report(ledger, _mood_rep_stub(), 500)
    assert rep["rates_per_100_ticks"] == {"state-congruent": 0.0,
                                         "mood-residue": 0.0}
    text = format_gains_report(rep)
    assert "rate per 100 ticks: state-congruent 0.00, mood-residue 0.00" \
        in text
    assert "near-miss boosted records (never admitted): " \
        "state-congruent 2, mood-residue 0" in text


def test_report_would_be_counts():
    tmp = _tmp()
    ledger = _ledger(tmp)
    rep = gains_report(
        ledger,
        _mood_rep_stub({"attachment": 3},
                       ("experience-1", "experience-2", "experience-3")),
        10)
    assert rep["would_be"] == {"has_mood_state": True,
                               "counts": {"attachment": 3},
                               "total_records": 3}
    text = format_gains_report(rep)
    assert "would-be boosted if fast deviations settled (mood): " \
        "3 record(s)" in text
    assert "    attachment: 3" in text


def test_format_deterministic_golden():
    rep = {
        "has_ledger": True, "ticks_recorded": 2, "first_tick": 1,
        "last_tick": 3, "current_tick": 10,
        "totals": {"state-congruent": 1, "mood-residue": 2},
        "rates_per_100_ticks": {"state-congruent": 10.0,
                               "mood-residue": 20.0},
        "near_miss_totals": {"state-congruent": 1, "mood-residue": 1},
        "recent": [
            {"tick": 3, "id": "experience-9",
             "gains": ["state-congruent", "mood-residue"]},
            {"tick": 1, "id": "experience-7", "gains": ["mood-residue"]},
        ],
        "would_be": {"has_mood_state": True, "counts": {"attachment": 3},
                     "total_records": 3},
    }
    text = format_gains_report(rep)
    assert text == (
        "gains — read-only\n"
        "  ledger: 2 firing tick(s) recorded (ticks 1–3 of 10 elapsed)\n"
        "  totals: state-congruent 1, mood-residue 2\n"
        "  rate per 100 ticks: state-congruent 10.00, mood-residue 20.00\n"
        "  near-miss boosted records (never admitted): "
        "state-congruent 1, mood-residue 1\n"
        "  most recent firings:\n"
        "    tick 3 experience-9 (state-congruent, mood-residue)\n"
        "    tick 1 experience-7 (mood-residue)\n"
        "  would-be boosted if fast deviations settled (mood): "
        "3 record(s)\n"
        "    attachment: 3\n")
    assert format_gains_report(rep) == text


# -- regression genome: atomic-save shadow is ignored --------------------------

def test_tmp_shadow_and_sidecar_are_gitignored():
    """The atomic-save writer leaves `<sidecar>.tmp` behind if killed
    between the write and the replace; the blanket `*.tmp` gitignore
    must cover it, and the sidecar itself is local-only (genome:
    atomic-save shadows are publishable files)."""
    repo_root = Path(cli.__file__).resolve().parent.parent
    for name in ("gain_firings.json.tmp", "gain_firings.json"):
        result = subprocess.run(
            ["git", "check-ignore", "-q", name],
            cwd=repo_root, capture_output=True)
        assert result.returncode == 0, \
            f"{name} is not gitignored — a leftover shadow would be " \
            f"staged by the daily backup's `git add -A`"


# -- tick path: real waking ticks feed the ledger -------------------------------

def test_tick_logs_admitted_firings_both_gains():
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    assert not Path(cli.GAINS).exists()
    cli._run_tick(subject)
    assert Path(cli.GAINS).exists()
    ledger = GainLedger(cli.GAINS)
    # The state-congruent near-miss is the interoception body record
    # the tick itself minted for the pressing hunger (felt 0.75): it
    # carries the hunger concept and the +0.5 boost, but a new record
    # with no importance ranks below the fillers and is not admitted.
    # The mood near-miss is the low-importance seeded record T2.
    body = [r for r in subject.workspace.records
            if r.source == "interoception" and "hunger" in r.concepts]
    assert len(body) == 1
    assert body[0].id not in {f["id"] for e in ledger.entries
                              for f in e["firings"]}
    assert ledger.entries == [{
        "tick": 1,
        "firings": [
            {"id": ids["T"], "gains": ["mood-residue"]},
            {"id": ids["H"], "gains": ["state-congruent"]},
        ],
        "near_miss": {"state-congruent": 1, "mood-residue": 1},
    }]
    # The control (no gain) and the fillers are nowhere in the ledger.
    assert ids["C"] not in {f["id"] for e in ledger.entries
                            for f in e["firings"]}
    # The near-miss is the low-importance boosted record, not the control.
    assert ledger.totals() == {"state-congruent": 1, "mood-residue": 1}


def test_tick_both_gains_same_record_one_entry():
    subject = _init_store()
    ids = _seed_both_gains_store(subject)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    cli._run_tick(subject)
    ledger = GainLedger(cli.GAINS)
    # The state-congruent near-miss is again the tick-minted
    # interoception body record for the pressing hunger (see
    # test_tick_logs_admitted_firings_both_gains); no attachment
    # record near-misses in this layout (B is admitted, no T2).
    assert ledger.entries == [{
        "tick": 1,
        "firings": [{"id": ids["B"],
                     "gains": ["state-congruent", "mood-residue"]}],
        "near_miss": {"state-congruent": 1, "mood-residue": 0},
    }]


def test_ledger_ignores_post_update_crossing_on_heartbeat_view():
    """Timing regression (critic round 2): a felt-band crossing inside
    the tick's update must not log a firing for the heartbeat's view.

    Tick 1 settles dormancy (its transactions force a post-update
    rebuild, so the ledger is right about tick 1). Tick 2 is forced
    non-quiet with a message event: the heartbeat thinks exactly once,
    pre-update (felt 0.645, level 1, boost 0.0), admits H on
    activation alone, and no transaction intervenes before the hook,
    so no rebuild happens and the ledger observes the heartbeat's
    view directly. The update then chases felt to ~0.695 (level 2).
    At view time nothing fired and nothing near-missed, so the >= 1
    admitted firing gate must keep the ledger silent on tick 2."""
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.75, 2, 0.75)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    # Re-seed the crossing just below the 0.65 band edge: 0.645 + a
    # 0.35 onset chase toward 0.75 lands ~0.695 even at maximum
    # strain-scaled noise (-0.03), so the level-2 crossing is
    # guaranteed, while pre-update urgency 0.645 < 0.65 is level 1.
    _seed_felt(subject, 0.645, 1, 0.75)
    ws = subject.workspace
    h_rec = next(r for r in ws.records if r.id == ids["H"])
    assert state_congruent_boost_for(h_rec, {"hunger": 1}) == 0.0, \
        "premise: H carries no state-congruent gain at view time"
    subject.message("neighbor", "Hello there, lovely morning.")
    cli._run_tick(subject)

    # Premise: the crossing happened inside the tick's update.
    post = subject.workspace.interoception_tracker.data["needs"]["hunger"]
    assert post["level"] == 2, \
        f"premise: felt must cross to level 2 in the update, got {post}"
    # Premise: the observed view is the heartbeat's pre-update view —
    # H was admitted in it, with no gain.
    assert ids["H"] in subject.workspace._last_view_ids, \
        "premise: H was admitted in the tick's observed view"
    # Verdict: the tick contributes no firing entry.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"tick 2 must log nothing: H carried no gain when the observed " \
        f"view ranked it, but the ledger recorded {ledger.entries[1:]}"


def test_rebuilt_view_uses_post_update_providers():
    """Timing, the other branch (critic round 2): tick 1's observed
    view is the familiarity block's rebuild — dormancy transactions
    wipe the heartbeat's ids — so it ranked on the post-update
    providers, and a felt-band crossing inside the update IS logged
    for it. This guards against overcorrecting the round-2 fix into
    using the pre-heartbeat snapshot for rebuilt views."""
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.645, 1, 0.75)
    cli._run_tick(subject)
    ledger = GainLedger(cli.GAINS)
    # The state-congruent near-miss is the tick-minted interoception
    # body record for the pressing hunger (see
    # test_tick_logs_admitted_firings_both_gains): it carries the
    # hunger concept and the post-update boost, but ranks below the
    # fillers and is not admitted.
    assert ledger.entries == [{
        "tick": 1,
        "firings": [{"id": ids["H"], "gains": ["state-congruent"]}],
        "near_miss": {"state-congruent": 1, "mood-residue": 0},
    }]


def test_ledger_logs_mood_firing_decayed_by_update():
    """Timing regression, mood corollary (critic round 2): a residue
    just above MOOD_THRESHOLD with a settled fast deviation fires at
    view time, but the tick's mood update decays it below threshold —
    so a post-update re-derivation would MISS the firing entirely
    (the mirror of the felt false positive). The ledger must log it:
    the observed view is the heartbeat's, so the hook uses the
    pre-heartbeat snapshot. A residue crossing UP inside the update
    cannot produce the false-positive direction — the update's
    deviation is the hook-time fast deviation, so a settled update
    cannot push a sub-threshold residue over — which is why the
    demonstrable mood case is this miss direction."""
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, residue=0.151)
    _stage_attachment_deviation(subject, -0.04)
    cli._run_tick(subject)
    # Tick 1's observed view is the rebuild (post-update values), so
    # the decayed residue correctly logs nothing there.
    assert GainLedger(cli.GAINS).entries == []
    _seed_mood(subject, residue=0.151)
    _stage_attachment_deviation(subject, -0.04)
    residues, fast = subject.workspace.mood_provider()
    assert residues["attachment"] >= 0.15, \
        "premise: residue above threshold at view time"
    assert abs(fast["attachment"]) <= 0.05, \
        "premise: fast deviation settled at view time"
    subject.message("neighbor", "Hello there, lovely morning.")
    cli._run_tick(subject)
    post = subject.workspace.mood_tracker.data["residues"]["attachment"]
    assert post < 0.15, \
        f"premise: update must decay the residue below threshold, " \
        f"got {post}"
    assert ids["T"] in subject.workspace._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    ledger = GainLedger(cli.GAINS)
    assert ledger.entries == [{
        "tick": 2,
        "firings": [{"id": ids["T"], "gains": ["mood-residue"]}],
        "near_miss": {"state-congruent": 0, "mood-residue": 1},
    }]


# -- timing, critic round 3: the view-time providers ---------------------------

def test_ledger_ignores_mood_crossing_inside_heartbeat():
    """Timing regression (critic round 3, A2 — false positive): a fast
    deviation crossing the FAST_SETTLED boundary inside the heartbeat
    must not log a firing the observed view never ranked with.

    Trust residue 0.5 (above threshold) with fast deviation +0.04
    (settled) at heartbeat start; the betrayal event moves trust by
    ~-0.23 during engine.step(), before think() builds the view, so
    the view-time fast deviation is ~-0.19 (unsettled) and the mood
    gain does NOT fire at view time. The round-2 pre-heartbeat
    snapshot still says settled — the hook must read the view's own
    side-channel, not the snapshot, so tick 2 logs nothing."""
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    _seed_mood_pressure(subject, "trust", 0.5)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    _seed_mood_pressure(subject, "trust", 0.5)
    _stage_deviation(subject, "trust", 0.04)
    residues, fast = subject.workspace.mood_provider()
    assert residues["trust"] >= MOOD_THRESHOLD, \
        "premise: residue above threshold at heartbeat start"
    assert abs(fast["trust"]) <= FAST_SETTLED, \
        "premise: fast deviation settled at heartbeat start"
    subject.enqueue(_betrayal_event())
    cli._run_tick(subject)

    # The observed view's side-channel is the view-time reading: the
    # residue held, the fast deviation crossed to unsettled, and the
    # gain function agrees T carried no mood gain when the view
    # ranked it.
    ws = subject.workspace
    assert ids["T"] in ws._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    view_residues = ws._last_view_mood_residues
    view_fast = ws._last_view_mood_fast
    assert view_residues["trust"] >= MOOD_THRESHOLD
    assert abs(view_fast["trust"]) > FAST_SETTLED, \
        f"premise: view-time fast deviation must be unsettled, " \
        f"got {view_fast['trust']}"
    t_rec = next(r for r in ws.records if r.id == ids["T"])
    assert mood_residue_boost_for(t_rec, view_residues, view_fast) == 0.0, \
        "premise: T carried no mood gain at view time"
    # Verdict: tick 2 contributes no firing entry.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"tick 2 must log nothing: T carried no mood gain when the " \
        f"observed view ranked it, but the ledger recorded " \
        f"{ledger.entries[1:]}"


def test_ledger_logs_mood_settling_inside_heartbeat():
    """Timing regression (critic round 3, A3 — false negative, the
    mirror of A2): a fast deviation settling inside the heartbeat
    must be logged.

    Trust residue 0.5 with fast deviation +0.20 (unsettled) at
    heartbeat start; the betrayal event moves trust by ~-0.23 during
    engine.step(), so the view-time fast deviation is ~-0.03
    (settled) and the mood gain DOES fire at view time. The round-2
    pre-heartbeat snapshot still says unsettled — the hook must read
    the view's own side-channel, not the snapshot, so tick 2 logs
    T's mood-residue firing."""
    subject = _init_store()
    ids = _seed_cutoff_trust(subject)
    _seed_mood_pressure(subject, "trust", 0.5)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    _seed_mood_pressure(subject, "trust", 0.5)
    _stage_deviation(subject, "trust", 0.20)
    residues, fast = subject.workspace.mood_provider()
    assert residues["trust"] >= MOOD_THRESHOLD, \
        "premise: residue above threshold at heartbeat start"
    assert abs(fast["trust"]) > FAST_SETTLED, \
        "premise: fast deviation unsettled at heartbeat start"
    subject.enqueue(_betrayal_event())
    cli._run_tick(subject)

    # The observed view's side-channel is the view-time reading:
    # settled, so the gain function agrees T carried the mood gain.
    ws = subject.workspace
    assert ids["T"] in ws._last_view_ids, \
        "premise: T was admitted in the tick's observed view"
    view_residues = ws._last_view_mood_residues
    view_fast = ws._last_view_mood_fast
    assert view_residues["trust"] >= MOOD_THRESHOLD
    assert abs(view_fast["trust"]) <= FAST_SETTLED, \
        f"premise: view-time fast deviation must be settled, " \
        f"got {view_fast['trust']}"
    t_rec = next(r for r in ws.records if r.id == ids["T"])
    assert mood_residue_boost_for(t_rec, view_residues, view_fast) \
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


def test_ledger_ignores_post_view_mint_in_near_miss():
    """Near-miss regression (critic round 3, B2): a record minted
    after the observed view was built is never a near-miss, although
    it carries the gain — it was never in any ranked set.

    With the engine's own SituatedCognition provider, think() mints
    a second thought after the second view; it carries the mood gain
    (its text echoes a trust record) but no view ever ranked it. The
    hook reads the observed view's ranked-set side-channel, not the
    hook-time store, so the tick-7 near-miss count is the genuine
    one. The attack runs on tick 7: the 6-tick duplicate window on
    thought text has expired, fresh recalls noted at tick 6 lift the
    eight seeded non-A records above the new thought's 0.5, so the
    new thought is last in view 2 and the second thought echoes it.
    Ticks 2-6 run quiet (no new thoughts); tick 6's rebuilt view is
    the control — its near-miss count (3) is genuine, because the
    rebuild ranks everything minted."""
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
    _seed_mood_pressure(subject, "trust", 0.5)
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
    _seed_mood_pressure(subject, "trust", 0.5)
    subject.enqueue(Event("quiet", "world",
                          "The room has gone quiet.", tags=("world",)))
    cli._run_tick(subject)
    # Verdict: the tick-7 near-miss count is still the genuine 3 —
    # the second tick-7 thought, minted after the observed view was
    # built, is not counted although it carries the mood gain.
    entry7 = GainLedger(cli.GAINS).entries[-1]
    assert entry7["tick"] == 7, \
        f"premise: last ledger entry must be tick 7, got {entry7}"
    assert entry7["near_miss"] == {"state-congruent": 0,
                                   "mood-residue": 3}, \
        f"tick 7 near-miss must be the genuine 3, but the ledger " \
        f"recorded {entry7['near_miss']} — the post-view-minted " \
        f"thought was counted although no view ever ranked it"


def test_quiet_tick_writes_nothing():
    subject = _init_store()
    cli._run_tick(subject)
    assert not Path(cli.GAINS).exists()


def test_near_miss_only_tick_writes_nothing():
    """Hard constraint: a tick whose boosted records all near-miss
    writes nothing and mints no sidecar. The near-miss counts are
    recorded only as context on a firing tick (see
    test_observe_empty_firings_records_near_miss for the observe-level
    case)."""
    subject = _init_store()
    # Seed the targets at importance 0.0 (boosted to 0.5, below the
    # control's 0.54 and the fillers' 0.6): every boosted record
    # near-misses and none is admitted. (add_importance adds a delta,
    # so the low importance must be seeded, not lowered after the fact.)
    _seed_cutoff_store(subject, target_importance=0.0)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    cli._run_tick(subject)
    assert not Path(cli.GAINS).exists()


def test_gains_command_output_after_firing_tick():
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    cli._run_tick(subject)
    out = _gains_output()
    assert "ledger: 1 firing tick(s) recorded (ticks 1–1 of 1 elapsed)" \
        in out
    assert "totals: state-congruent 1, mood-residue 1" in out
    assert "rate per 100 ticks: state-congruent 100.00, " \
        "mood-residue 100.00" in out
    assert "near-miss boosted records (never admitted): " \
        "state-congruent 1, mood-residue 1" in out
    assert f"tick 1 {ids['T']} (mood-residue)" in out
    assert f"tick 1 {ids['H']} (state-congruent)" in out
    # The near-miss record fires now (residue high, fast settled), so
    # it is already firing, not latent reach: would-be is none.
    assert "would-be boosted if fast deviations settled (mood): none" \
        in out


def test_gains_command_would_be_under_live_spike():
    """Stage a live attachment spike: the mood gain cannot fire now,
    so the two attachment records are latent reach — the would-be
    counts `mind mood` reports."""
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, 0.5)
    with subject._transaction():
        subject.engine.state.pressures["attachment"] = 0.5
    out = _gains_output()
    assert "no ledger — no gain firings recorded yet" in out
    assert "would-be boosted if fast deviations settled (mood): " \
        "2 record(s)" in out
    assert "    attachment: 2" in out
    assert not Path(cli.GAINS).exists()


def test_gains_command_on_fresh_store():
    subject = _init_store()
    out = _gains_output()
    assert "no ledger — no gain firings recorded yet" in out
    assert "totals: none recorded" in out
    assert "rate per 100 ticks: undefined — no ticks elapsed" in out
    assert "most recent firings: none" in out
    assert "no residues — no mood residue recorded yet" not in out
    assert not Path(cli.GAINS).exists()


def test_gains_corrupt_sidecar_raises_before_report_line():
    subject = _init_store()
    Path(cli.GAINS).write_text("{corrupt", encoding="utf-8")
    buf = io.StringIO()
    with pytest.raises(ValueError):
        with redirect_stdout(buf):
            cli.cmd_gains(argparse.Namespace())
    assert buf.getvalue() == "", \
        "a corrupt sidecar must raise before any report line"


def test_readonly_sweep_and_dream_leave_sidecar_identical(tmp_path):
    """A read-only sweep (gains, mood, drift, status, stakes,
    recurrence) plus three dream ticks leaves the sidecar
    byte-identical and creates no file; the next waking tick still
    observes normally."""
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    cli._run_tick(subject)
    before = Path(cli.GAINS).read_bytes()
    files_before = _snapshot_files(tmp_path)
    buf = io.StringIO()
    with redirect_stdout(buf):
        _gains_output()
        cli.cmd_mood(argparse.Namespace())
        cli.cmd_drift(argparse.Namespace(window=30))
        cli.cmd_status(argparse.Namespace(raw=False))
        cli.cmd_stakes(argparse.Namespace())
        cli.cmd_recurrence(argparse.Namespace())
    for _ in range(3):
        subject.dream_tick()
    assert Path(cli.GAINS).read_bytes() == before
    assert _snapshot_files(tmp_path) == files_before, \
        "a read-only sweep must create no file"
    # The next waking tick still observes: the sidecar is live.
    cli._run_tick(subject)
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 2
    assert ledger.entries[1]["tick"] == 2


def test_readonly_sweep_on_fresh_store_mints_no_sidecar(tmp_path):
    subject = _init_store()
    files_before = _snapshot_files(tmp_path)
    buf = io.StringIO()
    with redirect_stdout(buf):
        _gains_output()
        cli.cmd_mood(argparse.Namespace())
        cli.cmd_drift(argparse.Namespace(window=30))
        cli.cmd_status(argparse.Namespace(raw=False))
        cli.cmd_stakes(argparse.Namespace())
        cli.cmd_recurrence(argparse.Namespace())
    assert not Path(cli.GAINS).exists()
    assert _snapshot_files(tmp_path) == files_before


def test_dream_ticks_mint_nothing_on_fresh_store():
    subject = _init_store()
    for _ in range(3):
        subject.dream_tick()
    assert not Path(cli.GAINS).exists()


# -- init --force ----------------------------------------------------------------

def test_init_force_wipes_ledger_including_corrupt():
    subject = _init_store()
    ids = _seed_cutoff_store(subject)
    _seed_mood(subject, 0.5)
    _seed_felt_hunger(subject)
    cli._run_tick(subject)
    assert Path(cli.GAINS).exists()
    assert len(GainLedger(cli.GAINS).entries) == 1

    cli.cmd_init(argparse.Namespace(force=True))
    assert not Path(cli.GAINS).exists(), \
        "init --force must wipe the gain-firings sidecar (genome: reseed reset)"
    fresh = cli._subject()
    assert GainLedger(cli.GAINS).entries == []

    # A corrupt sidecar is wiped the same way, not a brick.
    Path(cli.GAINS).write_text("{corrupt", encoding="utf-8")
    cli.cmd_init(argparse.Namespace(force=True))
    assert not Path(cli.GAINS).exists()


# -- determinism -----------------------------------------------------------------

def test_same_tick_sequence_byte_identical(monkeypatch):
    """The same seeded tick sequence on two synthetic stores yields a
    byte-identical sidecar (spec: determinism)."""
    bodies = []
    for i in range(2):
        root = Path(tempfile.mkdtemp(prefix=f"gains-determinism-{i}-"))
        redirect_all_cli_paths(root, setter=monkeypatch.setattr)
        subject = _init_store()
        _seed_cutoff_store(subject)
        _seed_mood(subject, 0.5)
        _seed_felt_hunger(subject)
        cli._run_tick(subject)
        cli._run_tick(subject)
        bodies.append(Path(cli.GAINS).read_bytes())
    assert bodies[0] == bodies[1]
    assert json.loads(bodies[0])["ticks"][0]["tick"] == 1
    assert json.loads(bodies[0])["ticks"][1]["tick"] == 2


# -- help ------------------------------------------------------------------------

def test_help_lists_gains(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "gains" in capsys.readouterr().out
