"""Tests for the slow affective residue ("mood tone", Domain 10).

Spec: research/specs/2026-11-03-mood-residue.md
All fixtures on /tmp — the live store is never touched.

The mechanism: calibos_mind/mood.py — a per-pressure slow EMA sidecar
(mood.json) updated once per waking tick in cli._run_tick, plus a pure
view-time function mood_residue_boost_for() giving a flat +0.5 to a
record whose concepts name a pressure whose residue is at/above
threshold AND whose fast deviation is back near baseline (the mood
fires only after the trigger has settled, so it cannot duplicate the
state-congruent gain during a live spike). Wired through a workspace
mood_provider mirroring felt_levels_provider.

Ranking control (mirrors test_statecongruence.py): records seeded at
tick 0 with importance set via SalienceTracker.add_importance. Base
activation is log(1)=0 for all, so activation = 0.6 * importance:
fillers at 1.0 -> 0.6, target/control at 0.9 -> 0.54, boosted target
1.04. The 15-filler / 1-target / 1-control layout puts the target just
below the 16-cut without the gain and admitted with it.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import types
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.mood import (
    ALPHA,
    FAST_SETTLED,
    MOOD_BOOST,
    MOOD_HALF_LIFE_TICKS,
    MOOD_THRESHOLD,
    MoodTracker,
    mood_residue_boost_for,
)
from calibos_mind.provider import InboxCognition
from calibos_mind.subject import CalibosSubject
from calibos_mind.workspace import CalibosWorkspace
from digital_subject.cartridge import load_cartridge


# -- fixtures ---------------------------------------------------------------

def _tmp():
    return Path(tempfile.mkdtemp(prefix="mood-test-"))


def _make_subject(tmp: Path, mood_path=None) -> CalibosSubject:
    inbox = tmp / "inbox"
    inbox.mkdir(exist_ok=True)
    cart = load_cartridge(cli.CARTRIDGE_PATH)
    return CalibosSubject(
        str(tmp / "mind.db"), cart,
        cognition=InboxCognition(inbox),
        salience_path=str(tmp / "salience.json"),
        mood_path=(str(mood_path) if mood_path is not None else None),
    )


def _stub(text, concepts=()):
    r = types.SimpleNamespace()
    r.first_person = text
    r.concepts = concepts
    return r


# Same filler set as test_statecongruence.py: no filler text names a
# pressure (trust, attachment, shame, fear, anger, arousal,
# self_story_stability) — verified by test_no_filler_incidentally_boosted.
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
    ("social", "Mara laughed at the joke before I finished telling it."),
    ("social", "The meeting ended early and nobody knew what to do."),
    ("social", "The barista remembered my order without asking."),
    ("temporal", "The deadline moved again; the week reshuffles itself."),
    ("temporal", "Three days until the visit; the countdown has texture."),
]
_T_TARGET = ("memory", "A quiet note about the garden gate.")
_C_CONTROL = ("memory", "A postcard arrived with no message, only a stamp.")
_PRESSURES = ("trust", "attachment", "shame", "fear", "anger", "arousal",
              "self_story_stability")


def _seed_cutoff_store(subject: CalibosSubject,
                       target_concepts=("attachment",)):
    """Seed 15 fillers + 1 target + 1 control. Returns ids dict."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add(*_T_TARGET, concepts=target_concepts).id
        ids["C"] = subject._add(*_C_CONTROL).id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("T", "C"):
        tracker.add_importance(ids[key], 0, 0.9)
    return ids


def _set_mood(ws, residues, fast):
    """Override the workspace provider (no transaction may intervene:
    _restore rebuilds the workspace and re-attaches the live provider)."""
    ws.mood_provider = lambda: (residues, fast)


def _spike_and_settle(tracker, spike_ticks=30):
    """Drive a full attachment excursion, then one baseline tick.

    Returns the residue after settling. 30 ticks at deviation 1.0
    reaches 1-(1-ALPHA)^30 ~= 0.188, above the 0.15 threshold; the
    settle tick decays it by one (1-ALPHA) factor and puts the fast
    deviation back at baseline, which is the firing configuration.
    """
    for _ in range(spike_ticks):
        tracker.update({"attachment": 1.0}, {"attachment": 0.0})
    tracker.update({"attachment": 0.0}, {"attachment": 0.0})
    return tracker.residues["attachment"]


def _snapshot_files(tmp: Path):
    return {p: p.read_bytes() for p in sorted(tmp.rglob("*")) if p.is_file()}


# -- constants ---------------------------------------------------------------

def test_constants_pinned():
    assert MOOD_BOOST == 0.5
    assert MOOD_THRESHOLD == 0.15
    assert FAST_SETTLED == 0.05
    assert MOOD_HALF_LIFE_TICKS == 100
    # ALPHA derives from the half-life exactly, never tuned silently:
    # after 100 zero-deviation ticks a residue must halve.
    assert ALPHA == pytest.approx(1.0 - 0.5 ** (1.0 / 100))
    assert (1.0 - ALPHA) ** 100 == pytest.approx(0.5, abs=1e-9)
    assert (1.0 - ALPHA) ** 99 > 0.5
    # Measured half-life on a live tracker: a residue of exactly 1.0
    # halves in 100 baseline ticks.
    tracker = MoodTracker(_tmp() / "mood.json")
    tracker.data["residues"]["attachment"] = 1.0
    for _ in range(100):
        tracker.update({"attachment": 0.0}, {"attachment": 0.0})
    assert tracker.residues["attachment"] == pytest.approx(0.5, abs=1e-9)


# -- fitness: pure function --------------------------------------------------

def test_fires_only_when_residue_high_and_fast_settled():
    rec = _stub("A quiet note about the garden gate.", ("attachment",))
    # Firing configuration: residue above threshold, fast at baseline.
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5}, {"attachment": 0.0}) == MOOD_BOOST
    # At the boundaries: residue exactly at threshold fires, fast
    # exactly at the settled bound fires.
    assert mood_residue_boost_for(
        rec, {"attachment": MOOD_THRESHOLD},
        {"attachment": 0.0}) == MOOD_BOOST
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5},
        {"attachment": FAST_SETTLED}) == MOOD_BOOST
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5},
        {"attachment": -FAST_SETTLED}) == MOOD_BOOST
    # Below threshold: no fire.
    assert mood_residue_boost_for(
        rec, {"attachment": 0.149}, {"attachment": 0.0}) == 0.0
    # Fast deviation still live: no fire (the live-spike block).
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5}, {"attachment": 0.06}) == 0.0
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5}, {"attachment": 1.0}) == 0.0
    # A different pressure elevated does not fire for this record.
    assert mood_residue_boost_for(
        rec, {"fear": 0.9}, {"fear": 0.0}) == 0.0
    # Fast deviation missing for the residue pressure: fail closed.
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5}, {}) == 0.0
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5}, {"fear": 0.0}) == 0.0


def test_flatness_no_scaling():
    one = _stub("Note one.", ("attachment",))
    three = _stub("Note three.", ("attachment", "fear", "trust"))
    residues = {"attachment": 0.9, "fear": 0.8, "trust": 0.7}
    fast = {"attachment": 0.0, "fear": 0.0, "trust": 0.0}
    assert mood_residue_boost_for(one, residues, fast) == MOOD_BOOST
    assert mood_residue_boost_for(three, residues, fast) == MOOD_BOOST
    assert mood_residue_boost_for(one, residues, fast) == \
        mood_residue_boost_for(three, residues, fast)
    dup = _stub("Note dup.", ("attachment", "attachment"))
    assert mood_residue_boost_for(
        dup, {"attachment": 0.5}, {"attachment": 0.0}) == MOOD_BOOST
    # One firing pressure plus non-firing pressures: still exactly 0.5.
    mixed = _stub("Note mixed.", ("attachment", "fear"))
    assert mood_residue_boost_for(
        mixed, {"attachment": 0.5, "fear": 0.9},
        {"attachment": 0.0, "fear": 1.0}) == MOOD_BOOST


def test_malformed_inputs_yield_zero_never_crash():
    rec = _stub("A quiet note about the garden gate.", ("attachment",))
    good_res = {"attachment": 0.5}
    good_fast = {"attachment": 0.0}
    assert mood_residue_boost_for(rec, None, good_fast) == 0.0
    assert mood_residue_boost_for(rec, good_res, None) == 0.0
    assert mood_residue_boost_for(rec, None, None) == 0.0
    assert mood_residue_boost_for(rec, {}, good_fast) == 0.0
    assert mood_residue_boost_for(rec, good_res, {}) == 0.0
    assert mood_residue_boost_for(rec, ["attachment"], good_fast) == 0.0
    assert mood_residue_boost_for(rec, good_res, ["attachment"]) == 0.0
    # Non-numeric residue: corrupt entry skipped, never mints a boost.
    assert mood_residue_boost_for(
        rec, {"attachment": "high"}, good_fast) == 0.0
    assert mood_residue_boost_for(
        rec, {"attachment": True}, good_fast) == 0.0
    assert mood_residue_boost_for(
        rec, {"attachment": float("nan")}, good_fast) == 0.0
    # Non-numeric fast deviation: the settled clause cannot be met.
    assert mood_residue_boost_for(
        rec, good_res, {"attachment": "low"}) == 0.0
    assert mood_residue_boost_for(
        rec, good_res, {"attachment": True}) == 0.0
    # One corrupt entry must not poison a valid firing pressure.
    assert mood_residue_boost_for(
        rec, {"attachment": 0.5, "fear": "high"},
        {"attachment": 0.0, "fear": 0.0}) == MOOD_BOOST


def test_none_safe_record_fields():
    assert mood_residue_boost_for(
        _stub(None), {"attachment": 0.5}, {"attachment": 0.0}) == 0.0
    r = _stub("x.")
    r.concepts = None
    assert mood_residue_boost_for(
        r, {"attachment": 0.5}, {"attachment": 0.0}) == 0.0
    r2 = _stub("x.")
    r2.concepts = 123
    assert mood_residue_boost_for(
        r2, {"attachment": 0.5}, {"attachment": 0.0}) == 0.0
    r3 = _stub("x.", ("attachment",))
    assert mood_residue_boost_for(
        r3, {"attachment": 0.5}, {"attachment": 0.0}) == MOOD_BOOST


def test_no_filler_incidentally_boosted():
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    all_high = {p: 1.0 for p in _PRESSURES}
    all_settled = {p: 0.0 for p in _PRESSURES}
    by_id = {r.id: r for r in subject.workspace.records}
    for i in range(len(_FILLERS)):
        assert mood_residue_boost_for(by_id[ids[f"F{i}"]],
                                      all_high, all_settled) == 0.0


# -- fitness: tracker EMA -----------------------------------------------------

def test_ema_step_math():
    tmp = _tmp()
    tracker = MoodTracker(tmp / "mood.json")
    assert tracker.update({"attachment": 1.0}, {"attachment": 0.0}) is True
    assert tracker.residues["attachment"] == pytest.approx(ALPHA)
    tracker.update({"attachment": 1.0}, {"attachment": 0.0})
    assert tracker.residues["attachment"] == pytest.approx(
        1.0 - (1.0 - ALPHA) ** 2)
    # Deviation is measured against the baseline, never hardcoded: a
    # baseline of 0.8 with current 1.0 deviates by only 0.2.
    tracker2 = MoodTracker(tmp / "mood2.json")
    tracker2.update({"attachment": 1.0}, {"attachment": 0.8})
    assert tracker2.residues["attachment"] == pytest.approx(ALPHA * 0.2)
    # Negative deviations accumulate symmetrically (residue can go
    # negative; the threshold test is one-sided, so they never fire).
    tracker2.update({"attachment": 0.0}, {"attachment": 0.8})
    assert tracker2.residues["attachment"] == pytest.approx(
        ALPHA * 0.2 * (1.0 - ALPHA) + ALPHA * (-0.8))


def test_spike_thirty_ticks_crosses_threshold_then_decays():
    tmp = _tmp()
    tracker = MoodTracker(tmp / "mood.json")
    residue = _spike_and_settle(tracker)
    assert residue == pytest.approx(
        (1.0 - (1.0 - ALPHA) ** 30) * (1.0 - ALPHA))
    assert residue >= MOOD_THRESHOLD
    # Decay: a long baseline stretch clears the threshold.
    for _ in range(1000):
        tracker.update({"attachment": 0.0}, {"attachment": 0.0})
    assert tracker.residues["attachment"] < MOOD_THRESHOLD
    assert tracker.residues["attachment"] == pytest.approx(
        residue * (1.0 - ALPHA) ** 1000, abs=1e-12)


def test_vanished_pressure_decays_not_freezes():
    # Phantom-residue guard: a pressure that leaves the engine's set is
    # treated as back at baseline, so its residue decays instead of
    # freezing above threshold forever.
    tmp = _tmp()
    tracker = MoodTracker(tmp / "mood.json")
    tracker.data["residues"]["attachment"] = 0.5
    assert tracker.update({}, {}) is True
    assert tracker.residues["attachment"] == pytest.approx(0.5 * (1 - ALPHA))
    for _ in range(1000):
        tracker.update({}, {})
    assert tracker.residues["attachment"] < MOOD_THRESHOLD


def test_update_noop_discipline():
    tmp = _tmp()
    tracker = MoodTracker(tmp / "mood.json")
    assert tracker.update({}, {}) is False  # nothing to track
    assert tracker.update({"attachment": 0.0}, {"attachment": 0.0}) is True
    assert tracker.update({"attachment": 0.0}, {"attachment": 0.0}) is False
    # Non-numeric inputs are skipped, never crash the tick.
    assert tracker.update({"attachment": "high"}, {}) is False
    assert tracker.update("junk", "junk") is False


def test_save_load_roundtrip_and_replay_bytes():
    tmp = _tmp()
    tracker = MoodTracker(tmp / "mood.json")
    _spike_and_settle(tracker)
    tracker.save()
    first = (tmp / "mood.json").read_bytes()
    tracker.save()
    assert (tmp / "mood.json").read_bytes() == first, \
        "re-save without movement must be byte-identical"
    reloaded = MoodTracker(tmp / "mood.json")
    assert reloaded.residues == tracker.residues
    # Byte-identical replay: two trackers, same sequence, same bytes.
    tmp2 = _tmp()
    tracker2 = MoodTracker(tmp2 / "mood.json")
    _spike_and_settle(tracker2)
    tracker2.save()
    assert (tmp2 / "mood.json").read_bytes() == first


def test_corrupt_sidecar_fails_loud():
    tmp = _tmp()
    cases = {
        "not-json": "{oops",
        "top-level-list": "[1, 2]",
        "residues-not-dict": json.dumps({"residues": [1]}),
        "residue-string": json.dumps({"residues": {"attachment": "high"}}),
        "residue-bool": json.dumps({"residues": {"attachment": True}}),
        "residue-nan": '{"residues": {"attachment": NaN}}',
    }
    for name, text in cases.items():
        path = tmp / f"{name}.json"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            MoodTracker(path)
    # Missing file is a fresh start, not corruption; a missing residues
    # key is likewise legitimate (pre-mutation sidecar shape).
    assert MoodTracker(tmp / "absent.json").residues == {}
    extra = tmp / "extra.json"
    extra.write_text(json.dumps({"residues": {}, "future": 1}),
                     encoding="utf-8")
    assert MoodTracker(extra).residues == {}


def test_subject_construction_fails_loud_on_corrupt_sidecar():
    tmp = _tmp()
    mood = tmp / "mood.json"
    mood.write_text("{oops", encoding="utf-8")
    with pytest.raises(ValueError):
        _make_subject(tmp, mood_path=mood)


# -- fitness: paired stores, admission ----------------------------------------

def test_cutoff_premise_and_spike_and_settle():
    # Test-premise discipline (regression genome): prove the "just below
    # the cut" premise with measured activations before asserting the
    # admission outcome.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    tracker = subject.workspace.salience_tracker
    filler_acts = [tracker.activation(ids[f"F{i}"], 0, 0) for i in range(15)]
    assert min(filler_acts) == 0.6
    for key in ("T", "C"):
        assert tracker.activation(ids[key], 0, 0) == 0.54
        assert tracker.activation(ids[key], 0, 0) < min(filler_acts)
    assert 0.54 + 0.5 > max(filler_acts), \
        "boosted target must rank above every filler"
    by_id = {r.id: r for r in subject.workspace.records}
    assert mood_residue_boost_for(
        by_id[ids["T"]], {"attachment": 0.5},
        {"attachment": 0.0}) == 0.5
    assert mood_residue_boost_for(
        by_id[ids["C"]], {"attachment": 0.5},
        {"attachment": 0.0}) == 0.0


def test_paired_stores_spike_admits_settled_only():
    # Fitness 1: store A runs attachment spiked for 30 ticks, then back
    # to baseline; store B stays at baseline. The target (concept
    # "attachment") ranks above the identical control in A but not in B.
    # Store A.
    tmp_a = _tmp()
    subject_a = _make_subject(tmp_a, mood_path=tmp_a / "mood.json")
    ids_a = _seed_cutoff_store(subject_a)
    tracker_a = subject_a.workspace.mood_tracker
    residue = _spike_and_settle(tracker_a)
    assert residue >= MOOD_THRESHOLD
    tracker_a.save()
    # Stage the engine at baseline and restore, so the live provider
    # reads the driven residues against a settled fast deviation.
    with subject_a._transaction():
        st = subject_a.engine.state
        st.pressures = {"attachment": 0.0}
        st.pressure_baselines = {"attachment": 0.0}
        st.concerns = {}
    ws_a = subject_a.workspace
    residues_a, fast_a = ws_a.mood_provider()
    assert residues_a["attachment"] == pytest.approx(residue)
    assert fast_a["attachment"] == 0.0
    ws_a.view()
    admitted_a = set(ws_a._last_view_ids)
    assert ids_a["T"] in admitted_a, "settled-residue record must be admitted"
    assert ids_a["C"] not in admitted_a, \
        "otherwise-identical control must stay below the cut"
    pinned_a = {r.id for r in ws_a.records if r.generated_by == "cartridge"}
    unpinned_a = [rid for rid in ws_a._last_view_ids if rid not in pinned_a]
    assert unpinned_a[0] == ids_a["T"]
    # Store B: identical except no spike — the target stays below the cut.
    tmp_b = _tmp()
    subject_b = _make_subject(tmp_b, mood_path=tmp_b / "mood.json")
    ids_b = _seed_cutoff_store(subject_b)
    with subject_b._transaction():
        st = subject_b.engine.state
        st.pressures = {"attachment": 0.0}
        st.pressure_baselines = {"attachment": 0.0}
        st.concerns = {}
    ws_b = subject_b.workspace
    ws_b.view()
    admitted_b = set(ws_b._last_view_ids)
    assert ids_b["T"] not in admitted_b, \
        "same record with no residue history must stay below the cut"
    assert ids_b["C"] not in admitted_b


def test_live_spike_blocks_gain_in_view():
    # Fitness 2: while the fast pressure is still high, the gain is
    # exactly 0.0 (record ranks equal to control) — the fast-settled
    # clause holds at the view level, not just in the pure function.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    ws = subject.workspace
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 1.0})
    ws.view()
    assert ids["T"] not in set(ws._last_view_ids), \
        "live spike must block the mood gain"
    assert ids["C"] not in set(ws._last_view_ids)
    # Same residues, fast settled: the target is admitted.
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 0.0})
    ws.view()
    assert ids["T"] in set(ws._last_view_ids)
    assert ids["C"] not in set(ws._last_view_ids)


def test_decayed_residue_window_identical_to_no_mood():
    # Fitness 3 (view level): after decay below threshold, windows are
    # byte-identical to the no-mood baseline ranking.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    ws = subject.workspace
    ws.mood_provider = None
    ws.view()
    none_ids = tuple(ws._last_view_ids)
    assert ids["T"] not in set(none_ids)
    _set_mood(ws, {"attachment": 0.01}, {"attachment": 0.0})
    ws.view()
    assert tuple(ws._last_view_ids) == none_ids, \
        "decayed residue must rank identically to no mood at all"


def test_zero_gain_cases_windows_identical():
    # Fitness 5: no provider, empty mapping, malformed provider -> 0.0
    # and byte-identical windows to the pre-gain ranking.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    ws = subject.workspace
    ws.mood_provider = None
    ws.view()
    none_ids = tuple(ws._last_view_ids)
    assert ids["T"] not in set(none_ids)
    cases = [
        ({}, {}),
        ({"attachment": 0.0}, {"attachment": 0.0}),
        ({"attachment": "high"}, {"attachment": 0.0}),
        ({"attachment": 0.5}, {"attachment": "low"}),
        (None, None),
    ]
    for residues, fast in cases:
        _set_mood(ws, residues, fast)
        ws.view()
        assert tuple(ws._last_view_ids) == none_ids, \
            f"malformed/empty mood state {(residues, fast)} must not move ranking"
    # A provider returning junk outright (not a pair) is likewise inert.
    ws.mood_provider = lambda: "junk"
    ws.view()
    assert tuple(ws._last_view_ids) == none_ids
    ws.mood_provider = lambda: ({"attachment": 0.5},)
    ws.view()
    assert tuple(ws._last_view_ids) == none_ids


def test_nonboosted_relative_order_preserved():
    # Fitness 6 (order): non-boosted relative order preserved.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    ws = subject.workspace
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 0.0})
    ws.view()
    filler_ids = [ids[f"F{i}"] for i in range(15)]
    admitted_fillers = [rid for rid in ws._last_view_ids if rid in filler_ids]
    assert admitted_fillers == filler_ids[:len(admitted_fillers)], \
        "fillers keep insertion (rank) order among themselves"
    assert len(ws._last_view_ids) == 16


def test_boost_never_bypasses_per_class_caps():
    # Fitness 6 (caps): six boosted memory records compete for the
    # memory cap of 4 — the gain reorders, it never raises the ceiling.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    # Six clearly distinct texts: near-identical wordings would dedupe
    # (Jaccard >= 0.85), which would mask the cap assertion.
    mem_texts = [
        "The harbor master logged the tide times in a salt-stained ledger.",
        "A brass key turned up in the pocket of an old winter coat.",
        "The orchard path was overgrown with brambles after the wet spring.",
        "She kept the train tickets pressed flat inside a borrowed novel.",
        "The workshop smelled of cedar shavings and linseed oil all afternoon.",
        "A letter arrived bearing a postmark from a town nobody recognized.",
    ]
    mem_ids = []
    with subject._transaction():
        for text in mem_texts:
            mem_ids.append(subject._add(
                "memory", text, concepts=("attachment",)).id)
        thought_id = subject._add(
            "thought", "A passing thought about tomorrow's weather.").id
    tracker = subject.workspace.salience_tracker
    for rid in mem_ids:
        tracker.add_importance(rid, 0, 1.0)
    tracker.add_importance(thought_id, 0, 0.5)
    ws = subject.workspace
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 0.0})
    ws.view()
    admitted = set(ws._last_view_ids)
    admitted_mems = [rid for rid in mem_ids if rid in admitted]
    assert len(admitted_mems) == 4, \
        "memory cap is 4 even when all six memories are mood-boosted"
    assert admitted_mems == mem_ids[:4]
    assert mem_ids[4] not in admitted and mem_ids[5] not in admitted
    assert thought_id in admitted, "room remains for other classes"


def test_boost_never_bypasses_dedupe():
    # Fitness 6 (dedupe): a boosted near-duplicate loser is still dropped.
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    with subject._transaction():
        first = subject._add(
            "memory",
            "The old lighthouse keeper counted the waves against the "
            "stone harbor wall each morning before breakfast.",
            concepts=("attachment",)).id
        second = subject._add(
            "memory",
            "The old lighthouse keeper counted the waves against the "
            "stone harbor wall each evening before breakfast.",
            concepts=("attachment",)).id
    tracker = subject.workspace.salience_tracker
    tracker.add_importance(first, 0, 1.0)
    tracker.add_importance(second, 0, 1.0)
    ws = subject.workspace
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 0.0})
    ws.view()
    admitted = set(ws._last_view_ids)
    assert first in admitted
    assert second not in admitted, \
        "boosted near-duplicate must still lose dedupe"


def test_recency_fallback_ignores_gain():
    # No salience tracker: the recency fallback must not boost
    # pressure-named records at all, even with a provider attached.
    ws = CalibosWorkspace()
    assert ws.mood_provider is None  # class default: no gain
    assert ws.mood_tracker is None
    ws.mood_provider = lambda: ({"attachment": 0.9}, {"attachment": 0.0})
    ws.add(1, "thought", "A quiet note about the garden gate.",
           concepts=("attachment",))
    ws.add(2, "thought", "The kettle whistled twice before boiling.")
    view = ws.view()
    texts = [e.first_person for e in view.experiences]
    assert texts == ["A quiet note about the garden gate.",
                     "The kettle whistled twice before boiling."], \
        "recency fallback unchanged by pressure-named concepts"


def test_pinned_unaffected_still_lead_all_admitted():
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_cutoff_store(subject)
    ws = subject.workspace
    pre_pinned = [r.id for r in ws.records if r.generated_by == "cartridge"]
    assert pre_pinned, "fresh subject must carry the pinned identity root"
    with subject._transaction():
        p1 = subject._add("memory", "A pressing authored seed.",
                          concepts=("attachment",), generated_by="cartridge")
        p2 = subject._add("memory", "A quiet authored seed memory.",
                          generated_by="cartridge")
    ws = subject.workspace
    _set_mood(ws, {"attachment": 0.5}, {"attachment": 0.0})
    ws.view()
    admitted = list(ws._last_view_ids)
    expected_pinned = pre_pinned + [p1.id, p2.id]
    assert admitted[:len(expected_pinned)] == expected_pinned, \
        "pinned records lead in record order, gain or no gain"
    assert set(expected_pinned) <= set(admitted), "all pinned admitted"


# -- fitness: provider wiring -------------------------------------------------

def test_live_provider_reads_tracker_and_engine():
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    assert subject.workspace.mood_provider is not None
    # Fresh engine: all seven pressures sit at their baselines, so the
    # fast deviations read settled (0.0) while residues are empty.
    residues, fast = subject._live_mood()
    assert residues == {}
    assert set(fast) == set(_PRESSURES)
    assert all(v == 0.0 for v in fast.values())
    tracker = subject.workspace.mood_tracker
    _spike_and_settle(tracker)
    tracker.save()
    # The provider survives _restore (fresh workspace per transaction).
    with subject._transaction():
        pass
    residues, fast = subject.workspace.mood_provider()
    assert residues["attachment"] >= MOOD_THRESHOLD
    # Engine at baseline (no pressures staged): fast reads settled via
    # the residue-key fallback, mirroring the engine's own default.
    assert fast["attachment"] == 0.0
    # Live fast deviations track staged engine state, not the sidecar.
    with subject._transaction():
        st = subject.engine.state
        st.pressures = {"attachment": 0.9}
        st.pressure_baselines = {"attachment": 0.0}
        st.concerns = {}
    residues, fast = subject.workspace.mood_provider()
    assert residues["attachment"] >= MOOD_THRESHOLD
    assert fast["attachment"] == 0.9


def test_provider_called_once_per_view():
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    _seed_cutoff_store(subject)
    ws = subject.workspace
    calls = []

    def counting():
        calls.append(1)
        return ({"attachment": 0.5}, {"attachment": 0.0})

    ws.mood_provider = counting
    ws.view()
    assert len(calls) == 1, \
        "provider is read once per view, not once per record"


def test_plain_workspace_defaults_to_none():
    assert CalibosWorkspace.mood_provider is None
    assert CalibosWorkspace.mood_tracker is None


def test_live_provider_fails_closed_on_partial_pressure_records():
    """Round-2 regression (critic round 1): a fast entry needs BOTH a
    live pressure and its baseline. A residue-only key (in neither)
    and a pressure with a value but no baseline (a waking tick's
    conduct re-adds vanished pressures half-recorded) get no fast
    entry, so the pure gain fails closed for them; fully tracked keys
    still read normally. Residues themselves are untouched here —
    decay is the tracker's job, not the provider's."""
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    tracker = subject.workspace.mood_tracker
    tracker.data["residues"]["attachment"] = 0.5
    tracker.save()
    with subject._transaction():
        st = subject.engine.state
        st.pressures = {"trust": 0.0, "attachment": 0.006}
        st.pressure_baselines = {"trust": 0.0}
        st.concerns = {}
    residues, fast = subject._live_mood()
    assert residues["attachment"] == 0.5
    assert "attachment" not in fast  # half-record: value, no baseline
    assert fast["trust"] == 0.0
    assert mood_residue_boost_for(
        _stub("x.", ("attachment",)), residues, fast) == 0.0


def test_live_provider_no_tracker_is_empty():
    tmp = _tmp()
    subject = _make_subject(tmp)  # no mood_path
    assert subject.workspace.mood_tracker is None
    assert subject.workspace.mood_provider is not None
    residues, fast = subject._live_mood()
    assert residues == {}  # no tracker -> no residues -> gain exactly 0
    assert all(v == 0.0 for v in fast.values())


# -- fitness: determinism ------------------------------------------------------

def test_determinism_two_subjects_same_mood_and_views():
    orders = []
    sidecars = []
    for _ in range(2):
        tmp = _tmp()
        subject = _make_subject(tmp, mood_path=tmp / "mood.json")
        _seed_cutoff_store(subject)
        tracker = subject.workspace.mood_tracker
        _spike_and_settle(tracker)
        tracker.save()
        with subject._transaction():
            st = subject.engine.state
            st.pressures = {"attachment": 0.0}
            st.pressure_baselines = {"attachment": 0.0}
            st.concerns = {}
        ws = subject.workspace
        ws.view()
        id_to_text = {r.id: r.first_person for r in ws.records}
        orders.append(tuple(id_to_text[rid] for rid in ws._last_view_ids))
        sidecars.append((tmp / "mood.json").read_bytes())
    assert orders[0] == orders[1]
    assert sidecars[0] == sidecars[1]


# -- fitness: isolation ---------------------------------------------------------

def test_view_sweep_and_dream_leave_sidecar_byte_identical():
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    with subject._transaction():
        subject._add("memory", "A quiet note about the garden gate.",
                     concepts=("attachment",))
    tracker = subject.workspace.mood_tracker
    _spike_and_settle(tracker)
    tracker.save()
    mood_path = tmp / "mood.json"
    before = mood_path.read_bytes()
    ws = subject.workspace
    for _ in range(3):
        ws.view()
    result = subject.dream_tick()
    assert result["action"] == "sleep"
    assert mood_path.read_bytes() == before, \
        "views and dream ticks must never write mood.json"


def test_readonly_cli_commands_leave_sidecar_byte_identical():
    # The real read-only command paths, on conftest-redirected cli paths
    # (cli.MOOD points at this test's tmp tree, never the live store).
    subject = cli._subject()
    tracker = subject.workspace.mood_tracker
    assert tracker is not None
    _spike_and_settle(tracker)
    tracker.save()
    before = cli.MOOD.read_bytes()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_status(argparse.Namespace(raw=True)) == 0
        assert cli.cmd_drift(argparse.Namespace(window=10)) == 0
    assert cli.MOOD.read_bytes() == before, \
        "status/drift must never write mood.json"


def test_run_tick_updates_sidecar_once_per_waking_tick():
    # The real wiring: staged engine pressures flow into the sidecar
    # through cli._run_tick (mirrors test_habits._script_tick: stage
    # inside a transaction, since a bare in-memory stage would be
    # discarded by the heartbeat's _restore).
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    mood_path = tmp / "mood.json"
    assert not mood_path.exists()

    def script_tick():
        with subject._transaction():
            st = subject.engine.state
            st.pressures = {"attachment": 1.0}
            st.pressure_baselines = {"attachment": 0.0}
            st.concerns = {}
        with redirect_stdout(io.StringIO()):
            cli._run_tick(subject)

    script_tick()
    assert mood_path.exists()
    first = MoodTracker(mood_path).residues["attachment"]
    assert 0.0 < first < MOOD_THRESHOLD, \
        "one tick of excursion is a trace, not yet a mood"
    script_tick()
    second = MoodTracker(mood_path).residues["attachment"]
    assert second > first, "residue accumulates across waking ticks"


def test_init_force_wipes_sidecar_and_recovers_from_corrupt():
    # On conftest-redirected cli paths: init --force wipes mood.json
    # (valid or corrupt) BEFORE subject construction, so a corrupt
    # sidecar can never brick a reseed.
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.MOOD.write_text(
        json.dumps({"residues": {"attachment": 0.9}}), encoding="utf-8")
    with redirect_stdout(io.StringIO()):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    assert not cli.MOOD.exists(), "init --force must wipe mood.json"
    cli.MOOD.write_text("{oops", encoding="utf-8")
    with redirect_stdout(io.StringIO()):
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    assert not cli.MOOD.exists(), \
        "init --force must wipe a corrupt mood.json, not brick on it"


# -- fitness: mood report instrument (mind mood, 2026-12-07) ----------------

from calibos_mind.mood import format_mood_report, mood_report


def _mood_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_mood(argparse.Namespace())
    assert rc == 0, buf.getvalue()
    return buf.getvalue()


def _payload_bytes():
    subject = cli._subject()
    return json.dumps(subject.inspect(), sort_keys=True).encode("utf-8")


def _tree_snapshot(root: Path):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file())


def _sidecar_bytes(root: Path):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*.json")) if p.is_file()}


def _seed_mood_store(subject: CalibosSubject):
    """Cutoff store plus a live-spike record and a dual-pressure
    record. U carries trust only (the live-spike pressure), D carries
    attachment + trust (both above-threshold pressures). All three at
    the same 0.9 importance as T/C, so only the gain separates them.
    """
    ids = _seed_cutoff_store(subject)
    with subject._transaction():
        ids["U"] = subject._add(
            "memory", "A letter that arrived too late to answer.",
            concepts=("trust",)).id
        ids["D"] = subject._add(
            "memory", "The harbor light stayed on all night for us.",
            concepts=("attachment", "trust")).id
    tracker = subject.workspace.salience_tracker
    for key in ("U", "D"):
        tracker.add_importance(ids[key], 0, 0.9)
    return ids


def _scenario_a(subject):
    """Residues: attachment 0.78 settled, trust 0.49 with a live fast
    deviation (0.5). Returns (residues, fast) as the live provider
    reads them, after driving the real tracker and staging the real
    engine state — the honest end-to-end path, no provider override.
    """
    tracker = subject.workspace.mood_tracker
    _spike_and_settle(tracker)
    tracker.data["residues"]["trust"] = 0.49
    tracker.save()
    with subject._transaction():
        st = subject.engine.state
        st.pressures = {"attachment": 0.0, "trust": 0.5}
        st.pressure_baselines = {"attachment": 0.0, "trust": 0.0}
        st.concerns = {}
    residues, fast = subject.workspace.mood_provider()
    assert residues["attachment"] >= MOOD_THRESHOLD
    assert residues["trust"] == 0.49
    assert fast == {"attachment": 0.0, "trust": 0.5}
    return residues, fast


def test_mood_report_exact_seeded_store():
    """Fitness: seeded store, known residues and carriers -> every
    reported number exact. Attachment settled (fires now), trust live
    (would-be only)."""
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_mood_store(subject)
    residues = {"attachment": 0.78, "trust": 0.49}
    fast = {"attachment": 0.0, "trust": 0.5}
    records = list(subject.workspace.records)
    view_ids = [r.id for r in records]
    rep = mood_report(residues, fast, records, view_ids=view_ids)
    assert rep["has_mood_state"] is True
    assert rep["residues"] == residues
    assert rep["fast_deviations"] == fast
    assert rep["threshold"] == MOOD_THRESHOLD
    assert rep["fast_settled"] == FAST_SETTLED
    assert rep["above_threshold"] == ["attachment", "trust"]
    # Boosted now: T (attachment) and D (attachment; trust is live so
    # it does not earn), each listed once, in view order.
    assert rep["boosted_now"] == [
        {"id": ids["T"], "pressures": ["attachment"]},
        {"id": ids["D"], "pressures": ["attachment"]},
    ]
    # Would-be: U only — the live-spike pressure appears here and not
    # in boosted-now; T and D already fire, so they are not latent.
    assert rep["would_be_boosted"] == [
        {"id": ids["U"], "pressures": ["trust"]}]
    assert rep["would_be_counts"] == {"trust": 1}
    # Reach: attachment carriers T and D; trust carriers U and D.
    assert rep["reach_counts"] == {"attachment": 2, "trust": 2}
    # Reuse pin: every boosted/would-be decision matches the pure
    # gain function on the same inputs, record by record.
    settled_fast = {k: 0.0 for k in fast}
    by_id = {r.id: r for r in records}
    for record in records:
        now = mood_residue_boost_for(record, residues, fast)
        assert (now == MOOD_BOOST) == \
            (record.id in {e["id"] for e in rep["boosted_now"]}), record.id
        latent = mood_residue_boost_for(record, residues, settled_fast)
        assert (latent == MOOD_BOOST) == \
            (record.id in {e["id"] for e in rep["boosted_now"]}
             | {e["id"] for e in rep["would_be_boosted"]}), record.id
    out = format_mood_report(rep)
    assert "    attachment: residue 0.780, fast deviation 0.000" in out, out
    assert "    trust: residue 0.490, fast deviation 0.500" in out, out
    assert f"    {ids['T']} (attachment)" in out, out
    assert f"    {ids['D']} (attachment)" in out, out
    assert f"    {ids['U']} (trust)" in out, out
    assert "    attachment: 2" in out, out
    assert "    trust: 2" in out, out
    assert "boosted now (live view, +0.50 each):" in out, out


def test_mood_report_dual_settled_pressures_listed_once():
    """A record carrying two above-threshold settled pressures is
    listed once, with both pressures named — flat +0.5, never scaled.
    """
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_mood_store(subject)
    residues = {"attachment": 0.78, "trust": 0.49}
    fast = {"attachment": 0.0, "trust": 0.0}
    records = list(subject.workspace.records)
    rep = mood_report(residues, fast, records,
                      view_ids=[r.id for r in records])
    assert rep["boosted_now"] == [
        {"id": ids["T"], "pressures": ["attachment"]},
        {"id": ids["U"], "pressures": ["trust"]},
        {"id": ids["D"], "pressures": ["attachment", "trust"]},
    ]
    assert rep["would_be_boosted"] == []
    assert rep["would_be_counts"] == {}
    assert rep["reach_counts"] == {"attachment": 2, "trust": 2}


def test_mood_report_below_threshold_defined_output():
    """Residues all below threshold: explicit line with the threshold
    value, every section an explicit none — never a quiet zero."""
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    ids = _seed_mood_store(subject)
    rep = mood_report({"attachment": 0.10, "fear": 0.0},
                      {"attachment": 0.0, "fear": 0.0},
                      subject.workspace.records,
                      view_ids=[r.id for r in subject.workspace.records])
    assert rep["above_threshold"] == []
    assert rep["boosted_now"] == []
    assert rep["would_be_boosted"] == []
    assert rep["reach_counts"] == {}
    out = format_mood_report(rep)
    assert "no residue above threshold (threshold 0.150)" in out, out
    assert "boosted now: none" in out, out
    assert "would-be boosted: none" in out, out
    assert "would-be counts by pressure: none" in out, out
    assert "reach: none — no residue above threshold" in out, out


def test_mood_report_no_mood_state_defined_output():
    """No tracker/provider configured: the report says so, never a
    quiet zero — at the pure-function level and through the CLI on a
    subject built without a mood path."""
    tmp = _tmp()
    subject = _make_subject(tmp, mood_path=tmp / "mood.json")
    rep = mood_report(None, None, subject.workspace.records)
    assert rep["has_mood_state"] is False
    assert rep["boosted_now"] == []
    assert rep["would_be_boosted"] == []
    assert rep["reach_counts"] == {}
    out = format_mood_report(rep)
    assert "no mood state — no mood tracker configured" in out, out
    # CLI level: a subject with no mood path at all.
    plain = _make_subject(_tmp())
    assert plain.workspace.mood_tracker is None
    import unittest.mock as _mock
    with _mock.patch.object(cli, "_subject", lambda provider=None: plain):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert cli.cmd_mood(argparse.Namespace()) == 0
        assert "no mood state — no mood tracker configured" in \
            buf.getvalue(), buf.getvalue()


def test_mood_cli_end_to_end_scenario_a():
    """The real command on conftest-redirected cli paths: driven
    tracker + staged engine state -> the report reads the live view,
    and the live-spike record is would-be only."""
    subject = cli._subject()
    ids = _seed_mood_store(subject)
    residues, fast = _scenario_a(subject)
    out = _mood_output()
    assert f"attachment: residue {residues['attachment']:.3f}, " \
        f"fast deviation 0.000" in out, out
    assert "trust: residue 0.490, fast deviation 0.500" in out, out
    assert f"    {ids['T']} (attachment)" in out, out
    assert f"    {ids['D']} (attachment)" in out, out
    assert f"    {ids['U']} (trust)" in out, out
    assert "    attachment: 2" in out, out
    assert "    trust: 2" in out, out
    assert "    trust: 1" in out, out
    # Boosted-now section must not contain the would-be record, and
    # vice versa: split on the section headers.
    boosted_section = out.split("boosted now")[1].split("would-be")[0]
    wouldbe_section = out.split("would-be boosted")[1].split("reach")[0]
    assert ids["U"] not in boosted_section, out
    assert ids["T"] not in wouldbe_section, out
    assert ids["D"] not in wouldbe_section, out
    # The live view really admitted the boosted records (independent
    # view build on the test subject, same live provider state).
    subject.workspace.view()
    assert ids["T"] in set(subject.workspace._last_view_ids)
    assert ids["D"] in set(subject.workspace._last_view_ids)


def test_mood_fresh_store_defined_output_no_sidecar():
    """Fresh store: "no residues", no mood.json minted, no file
    created by the report."""
    subject = cli._subject()
    root = Path(cli.DB).parent
    assert not cli.MOOD.exists()
    before_tree = _tree_snapshot(root)
    before_payload = _payload_bytes()
    out = _mood_output()
    assert "no residues — no mood residue recorded yet" in out, out
    assert not cli.MOOD.exists(), "the report minted mood.json!"
    assert _tree_snapshot(root) == before_tree, \
        "the report created a file on a fresh store"
    assert _payload_bytes() == before_payload


def test_mood_malformed_sidecar_raises_before_any_output():
    """A corrupt mood sidecar raises ValueError before any report
    line (the MoodTracker constructor's fail-loud contract)."""
    cases = {
        "not-json": "{oops",
        "residues-not-dict": json.dumps({"residues": [1]}),
        "residue-string": json.dumps({"residues": {"attachment": "high"}}),
        "residue-nan": '{"residues": {"attachment": NaN}}',
    }
    for name, text in cases.items():
        cli.MOOD.write_text(text, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            with pytest.raises(ValueError):
                cli.cmd_mood(argparse.Namespace())
        assert buf.getvalue() == "", \
            f"{name}: partial report printed before the raise"


def test_mood_readonly_sweep():
    """cmd_mood twice: byte-identical output, store payload content
    identical, every sidecar byte-identical, no file created or
    removed, no .tmp shadow. Scoped to payload content, per the
    CLI-construction genome item (construction rewrites the row, so
    mtime is out of scope)."""
    subject = cli._subject()
    _seed_mood_store(subject)
    _scenario_a(subject)
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)
    out1 = _mood_output()
    out2 = _mood_output()
    assert out1 == out2, "identical store must give byte-identical text"
    assert _payload_bytes() == before_payload, \
        "a read-only command wrote the store!"
    assert _tree_snapshot(root) == before_tree, \
        "a read-only command created or removed a file!"
    assert _sidecar_bytes(root) == before_sidecars, \
        "a read-only command wrote a sidecar!"
    assert not [f for f in before_tree if f.endswith(".tmp")], \
        "a .tmp shadow exists in the tree"


def test_mood_dream_ticks_leave_report_and_sidecars():
    """Dream ticks leave mood.json byte-identical and mint no files
    outside the dream mechanism's own outputs (dreams/ fragments
    and inbox prompts it queues); the report text is unchanged
    (dream records carry need concepts, never pressure concepts,
    so the gain's reach cannot move)."""
    subject = cli._subject()
    _seed_mood_store(subject)
    _scenario_a(subject)
    root = Path(cli.DB).parent
    before_mood = cli.MOOD.read_bytes()
    before_files = _tree_snapshot(root)
    out1 = _mood_output()
    subject.dream_tick()
    subject.dream_tick()
    assert cli.MOOD.read_bytes() == before_mood, \
        "a dream tick wrote mood.json!"
    new_files = [f for f in _tree_snapshot(root) if f not in before_files]
    assert all(f.startswith("dreams/") or f.startswith("inbox/")
               for f in new_files), new_files
    out2 = _mood_output()
    assert out1 == out2, "dream ticks must not move the mood report"


def test_mood_report_deterministic():
    """Identical scripted stores -> byte-identical report text; the
    formatter is deterministic on the same dict."""
    def _run_script(root: Path) -> str:
        from conftest import redirect_all_cli_paths
        previous = redirect_all_cli_paths(root)
        try:
            subject = cli._subject()
            _seed_mood_store(subject)
            _scenario_a(subject)
            return _mood_output()
        finally:
            for name, value in previous.items():
                setattr(cli, name, value)

    a = _run_script(_tmp())
    b = _run_script(_tmp())
    assert a == b, (a, b)
    rep = mood_report({"attachment": 0.78}, {"attachment": 0.0}, [])
    assert format_mood_report(rep) == format_mood_report(rep)


def test_mood_report_string_concepts_fail_closed():
    """Regression guard: a record whose concepts is a bare string
    must not match by substring ("attach" is not the pressure
    "attachment"), and unhashable concept entries must not crash
    the reach count."""
    rec = _stub("x.", ("attachment",))
    stringy = _stub("y.")
    stringy.concepts = "attachment"
    listy = _stub("z.")
    listy.concepts = ["attachment", ["nested"]]
    rep = mood_report({"attachment": 0.78}, {"attachment": 0.0},
                      [rec, stringy, listy], view_ids=["x"])
    assert rep["boosted_now"] == []
    # rec counts (1) and listy counts its hashable entry (1); the bare
    # string does NOT count (substring trap) and the unhashable entry
    # does not crash the count.
    assert rep["reach_counts"] == {"attachment": 2}
    assert rep["would_be_boosted"] == []


def test_help_lists_mood(capsys):
    """`mind --help` lists the mood command."""
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "mood" in capsys.readouterr().out


def test_no_shadowing_cmd_mood():
    """Exactly one cmd_mood definition; exactly one argparse
    registration (regression genome: shadowing definitions)."""
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_mood(") == 1
    assert src.count('add_parser("mood"') == 1


# -- runner -------------------------------------------------------------------

if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
        except AssertionError as e:
            failed += 1
            print(f"FAIL {name}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"ERROR {name}: {type(e).__name__}: {e}")
        else:
            print(f"ok {name}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
