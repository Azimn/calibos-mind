"""Critic attack tests, round 2 — surprise-triggered reflection gate.

Contract: research/specs/spec-surprise-reflection-2026-12-11.md.
Diff under review: narrative.py (surprise gate + decay banking +
once-per-tick guard), subject.py (engine._workspace attach),
tests/test_surprise_reflection.py, CHANGELOG.md entry.

Every test here runs on synthetic /tmp stores (conftest autouse fixture
redirects every cli store path). The live store is never touched.

A1/A3 are the two candidate FAIL drivers, each paired with a baseline
probe (A2/A4) that pins the pre-existing behavior the candidate inherits
from. Verdict: both candidates are REAL but PRE-EXISTING class — the
mechanism predates this diff and is pinned behavior — so both are
recorded here as DOCUMENTED_LIMITATION probes asserting the observed
behavior, not as FAIL drivers. A5-A7 are verifications (expected to pass).
"""
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind import narrative as narrative_overlay
from calibos_mind.authored_dormancy import mint_demotion_note
from calibos_mind.followthrough import mint_followthrough_summary
from calibos_mind.habits import mint_stale_note
from calibos_mind.inbox_expectations import mint_closure_note
from calibos_mind.interoception import (
    mint_realization,
    parse_realization_text,
    realization_text,
)
from digital_subject.cartridge import load_cartridge
from digital_subject.models import Event, Memory, NarrativeClaim

BASE = Path(__file__).resolve().parents[1]
CARTRIDGE = load_cartridge(BASE / "calibos.toml")
INTERVAL = CARTRIDGE.reflection_interval
assert INTERVAL == 12

T = 13  # off-interval gate tick (13 % 12 == 1)
R = narrative_overlay.DECAY_PER_TICK

POS_TAGS = ("kindness", "praise", "promise", "repair", "success", "comfort")


def _mem(tag, tick, valence_tag=None, charge=0.8, summary="synthetic event"):
    tags = (tag,) if valence_tag is None else (tag, valence_tag)
    return Memory(str(uuid.uuid4()), summary, summary, tags, 0.5, charge, tick, tick)


def _pos_mems(tag, tick, n=3, charge=0.8):
    return [_mem(tag, tick, POS_TAGS[i % len(POS_TAGS)], charge) for i in range(n)]


def _event(need="thirst", swing_tick=5, conv_tick=9):
    return {"need": need, "swing_tick": swing_tick,
            "swing_felt": 0.28, "swing_actual": 0.9,
            "conv_tick": conv_tick, "gap_max": 0.6}


def _subject():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    return cli._subject()


def _seed(subject, *, memories=(), claims=(), records=()):
    with subject._transaction():
        subject.engine.state.memories = list(memories)
        for key, claim in claims:
            subject.engine.state.narrative[key] = claim
        for tick, source, text, kwargs in records:
            subject.workspace.add(tick, source, text, **kwargs)


def _fossil(tag="threat", confidence=1.0, updated_tick=0, valence=-0.85):
    return (f"pattern:{tag}", NarrativeClaim(
        f"pattern:{tag}",
        f"Experiences involving {tag} have repeatedly carried risk or hurt for me.",
        confidence, valence, ("mem-1",), updated_tick))


def _gate(subject, tick):
    with subject._transaction():
        subject.engine.state.tick = tick
        subject.engine._maybe_reflect()


def _claim(subject, tag):
    return subject.engine.state.narrative[f"pattern:{tag}"]


def _mint_realization_at(subject, tick, event=None):
    event = event or _event()
    with subject._transaction():
        subject.engine.state.tick = tick
        rid = mint_realization(subject, event)
    minted = [r for r in subject.workspace.records if r.id == rid]
    assert len(minted) == 1, "mint did not land exactly one record"
    assert minted[0].tick == tick, (minted[0].tick, tick)
    assert parse_realization_text(minted[0].first_person) is not None
    return rid


def _agreeing_comfort_claim(confidence=0.9):
    """Existing comfort claim the gate's agree path will pull once:
    0.9 + 0.10*(0.59-0.9) = 0.869; a second application gives 0.8411."""
    return ("pattern:comfort", NarrativeClaim(
        "pattern:comfort",
        "Experiences involving comfort have generally made my life feel safer or more worthwhile.",
        confidence, 0.8, ("mem-1",), 0))


def _set_tick(subject, tick):
    with subject._transaction():
        subject.engine.state.tick = tick


# -- A1: reverse-order decay — interval gate, then surprise gate -------------
# DOCUMENTED LIMITATION (not a FAIL driver): see verdict note below.

def test_interval_then_surprise_over_decays_DOCUMENTED_LIMITATION():
    """Known limitation, pinned as observed behavior.

    Interval gate at 12 decays the fossil r^12 (no banking stamp — the
    interval gate leaves updated_tick at 0). A realization minted at 12
    pulls a surprise gate at 13, which decays the FULL span r^13 from
    the same updated_tick 0: total r^25 for 13 elapsed ticks, against
    the time-based expectation r^13 (0.98765 vs 0.99354). The banking
    fixes only the surprise-then-interval order (spec fitness 7); the
    interval-then-surprise order over-decays by the interval gate's
    span. Reachable in ordinary production: cli._run_tick mints
    realizations after the heartbeat, inside the existing tick, so a
    realization closing at any interval tick pulls a surprise gate at
    the next tick.

    Why this is the PRE-EXISTING class, not a defect of this diff: the
    root cause is that interval gates never bank updated_tick — the
    bidirectional patch's longstanding semantics, pinned by
    test_decay_toward_uncertainty_matches_documented_rate ('Rehearsal
    marker untouched by decay') and by the h8 model ('the next interval
    gate must apply the full elapsed span'). A2 below proves successive
    interval gates do the same thing (r^36 for 24 ticks). The surprise
    gate in this order behaves exactly as the codebase prescribes for
    every gate (full-span decay + bank); it cannot fix the interval
    gate's span without an interval-gate change, which the spec forbids
    ('Only the interval condition changes') and which would universalize
    the staleness cost (every interval gate rewriting the rehearsal
    marker). The complete fix — banking on interval gates too, or a
    separate last-gate-run marker — is a design decision for the lead,
    not a round-3 bug fix. Spec fitness 7, the contract's operational
    decay requirement, passes in its stated order.
    """
    subject = _subject()
    _seed(subject,
          memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
          claims=[_fossil()],
          records=[])
    _gate(subject, INTERVAL)  # interval gate at 12: r^12, no stamp
    assert _claim(subject, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** INTERVAL), abs=1e-9)
    assert _claim(subject, "threat").updated_tick == 0
    _mint_realization_at(subject, INTERVAL)
    _gate(subject, T)  # surprise gate at 13
    # Observed (over-)decay: r^12 then r^13 == r^25. Time-based would be r^13.
    assert _claim(subject, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** (INTERVAL + T)), abs=1e-9)
    assert _claim(subject, "threat").confidence != pytest.approx(
        0.5 + 0.5 * (R ** T), abs=1e-9)


# -- A2: baseline probe — the pre-existing interval-interval compounding -----

def test_interval_then_interval_compounds_PREEXISTING():
    """Pins the behavior A1 inherits from: successive INTERVAL gates
    already re-decay overlapping spans, because interval gates never
    bank updated_tick. Gate at 12 applies r^12; gate at 24 applies
    r^24 from the same updated_tick 0: total r^36 for 24 elapsed ticks
    (time-based expectation: r^24). This is the bidirectional patch's
    longstanding semantics — the decay tests pin only monotonicity
    across successive gates, never the exact value — and the builder
    preserved it deliberately ('Interval gates keep the pinned
    behavior'). A1 is the same mechanism with the second gate a
    surprise gate instead of an interval gate.
    """
    subject = _subject()
    _seed(subject,
          memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
          claims=[_fossil()],
          records=[])
    _gate(subject, INTERVAL)
    _gate(subject, 2 * INTERVAL)
    assert _claim(subject, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** (INTERVAL + 2 * INTERVAL)), abs=1e-9)
    assert _claim(subject, "threat").updated_tick == 0


# -- A3: force gate + surprise gate double-pull the winner --------------------
# DOCUMENTED LIMITATION (not a FAIL driver): see verdict note below.

def test_high_intensity_event_then_surprise_gate_double_pulls_DOCUMENTED_LIMITATION():
    """Known limitation, pinned as observed behavior.

    Round-1 D2 fixed the plain-plain double fire with the once-per-tick
    guard, but the guard is scoped to the surprise gate only: force
    calls neither set nor consult it. The frozen engine's step() calls
    _maybe_reflect(force=event.intensity >= 0.8) once per incoming
    event, and the host feeder enqueues events at intensity 1.0 — so a
    surprise tick whose heartbeat carries a high-intensity event plus a
    second event runs the winner pull twice: the force call pulls
    0.9 -> 0.869 (no decay), then the surprise gate pulls 0.869 ->
    0.8411. Observed: 0.8411 (double pull), not the single-gate 0.869.

    Why this is the PRE-EXISTING class, not a defect of this diff: the
    identical double-pull happens at interval ticks with NO realization
    and NO surprise gate (A4 below pins it: force + interval == 0.8411),
    and the frozen engine's ORIGINAL _maybe_reflect has the same
    structure (the force call runs the winner half; the plain call runs
    it again). The force gate is the engine's pre-existing
    high-intensity override, firing at any tick with or without a
    realization; the spec scopes this change to the interval condition
    only ('Only the interval condition changes'), and the builder
    disclosed the scoping explicitly in the code comment. Fixing it
    would mean changing force semantics at interval ticks too — a
    design decision for the lead, not a round-3 bug fix. Spec fitness 5
    ('exactly one extra gate (at T), no double fire') concerns the
    surprise gate's own firing, which the guard guarantees: the
    surprise gate itself fires exactly once per tick.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1)
    _set_tick(subject, T - 1)
    subject.enqueue(Event("message", "tester-hot", "hello hot",
                          intensity=0.9, valence=0.0, tags=("tester-hot",)))
    subject.enqueue(Event("message", "tester-two", "hello two",
                          intensity=0.1, valence=0.0, tags=("tester-two",)))
    subject.heartbeat()
    claim = _claim(subject, "comfort")
    # Observed: double pull (force, then surprise). Single-gate would be 0.869.
    assert claim.confidence == pytest.approx(0.8411, abs=1e-9)
    assert claim.confidence != pytest.approx(0.869, abs=1e-9)


# -- A4: baseline probe — the pre-existing force+interval double pull --------

def test_high_intensity_event_then_interval_gate_double_pulls_PREEXISTING():
    """Same double-pull with NO realization and NO surprise gate: at an
    interval tick, the force call pulls 0.9 -> 0.869 and the plain
    interval call pulls 0.869 -> 0.8411. The frozen engine's original
    _maybe_reflect has the identical structure (the force call runs the
    winner half; the plain call runs it again) — the double application
    is the engine's longstanding multi-call class, independent of this
    diff. A3 is that class with the second call a surprise gate.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", INTERVAL, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _set_tick(subject, INTERVAL - 1)
    subject.enqueue(Event("message", "tester-hot", "hello hot",
                          intensity=0.9, valence=0.0, tags=("tester-hot",)))
    subject.enqueue(Event("message", "tester-two", "hello two",
                          intensity=0.1, valence=0.0, tags=("tester-two",)))
    subject.heartbeat()
    claim = _claim(subject, "comfort")
    assert claim.confidence == pytest.approx(0.8411, abs=1e-9)


# -- A5: every other temporal/cognition minter must not trigger --------------

def test_other_temporal_cognition_minters_do_not_trigger():
    """Triple-conjunct false-positive sweep over the other machinery
    that mints source=='temporal', generated_by=='cognition' records:
    stale notes, demotion notes, follow-through summaries, closure
    notes — plus the two _project_temporal texts, seeded with
    generated_by='cognition' (stronger than the real path, which
    stamps no generated_by at all). None of the texts may parse as a
    realization, and the gate at T must not fire with all of them
    present at T-1.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[
              (T - 1, "temporal",
               "The time I expected has passed: drinking water.",
               {"generated_by": "cognition"}),
              (T - 1, "temporal",
               "I still have no confirmation of what I expected: the rain will hold off.",
               {"generated_by": "cognition"}),
          ])
    with subject._transaction():
        subject.engine.state.tick = T - 1
        stale_id = mint_stale_note(subject, {
            "action": "drink", "trigger": "thirst", "trigger_need": "thirst",
            "consecutive_firings": 5, "habit_key": "formed:drink-water",
            "last_delta": -0.001, "start_tick": 1, "end_tick": 5})
        demotion_id = mint_demotion_note(subject, {
            "habit_key": "formed:drink-water", "dormancy_ticks": 30,
            "baseline": 0.65, "demoted_tick": 5})
        summary_id = mint_followthrough_summary(subject, {
            "need": "thirst", "swing_tick": 5, "conv_tick": 9,
            "felt_band": "mild", "actual_band": "strong",
            "before_mix": {"drink": 0.6}, "after_mix": {"drink": 0.4},
            "tv": 0.2})
        closure_id = mint_closure_note(subject, {
            "created_tick": 2, "pid": "inbox:q1", "streak": 3,
            "expectation_id": "inbox:exp-1", "due_tick": 8,
            "confidence": 0.5})
    for rid in (stale_id, demotion_id, summary_id, closure_id):
        rec = next(r for r in subject.workspace.records if r.id == rid)
        assert rec.tick == T - 1, (rid, rec.tick)
        assert rec.source == "temporal" and rec.generated_by == "cognition"
        assert parse_realization_text(rec.first_person) is None, rec.first_person
    before = {
        k: (c.proposition, round(c.confidence, 6), round(c.valence, 6), c.updated_tick)
        for k, c in subject.engine.state.narrative.items()
    }
    assert before, "seed claim did not persist"
    _gate(subject, T)
    after = {
        k: (c.proposition, round(c.confidence, 6), round(c.valence, 6), c.updated_tick)
        for k, c in subject.engine.state.narrative.items()
    }
    assert after == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- A6: guard resets across heartbeats (real pipeline) -----------------------

def test_guard_resets_across_heartbeats_real_pipeline():
    """The guard lives on the engine instance and _restore swaps in a
    fresh engine per transaction; two heartbeats never share a tick
    value (advance_body runs once per heartbeat). Consecutive surprise
    ticks must each fire exactly once through the real pipeline: gate
    at 13 pulls 0.9 -> 0.869, gate at 14 pulls 0.869 -> 0.8411.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1, event=_event(need="thirst"))
    _set_tick(subject, T - 1)
    subject.enqueue(Event("message", "tester-one", "hello one",
                          intensity=0.1, valence=0.0, tags=("tester-one",)))
    subject.heartbeat()
    assert _claim(subject, "comfort").confidence == pytest.approx(0.869, abs=1e-9)
    # Second episode must differ in (need, swing_tick): mint_realization
    # is idempotent per episode.
    _mint_realization_at(subject, T, event=_event(need="hunger"))
    subject.enqueue(Event("message", "tester-two", "hello two",
                          intensity=0.1, valence=0.0, tags=("tester-two",)))
    subject.heartbeat()
    assert _claim(subject, "comfort").confidence == pytest.approx(0.8411, abs=1e-9)


# -- A7: surprise gate at T, interval gate at T+1 — compounding exact --------

def test_surprise_then_interval_next_tick_exact():
    """Brief item 4: surprise gate at 11 (realization at 10), interval
    gate at 12. Banking must compose exactly: r^11 then r^1 == r^12.
    """
    subject = _subject()
    _seed(subject,
          memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
          claims=[_fossil()],
          records=[])
    _mint_realization_at(subject, 10)
    _gate(subject, 11)
    assert _claim(subject, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** 11), abs=1e-9)
    assert _claim(subject, "threat").updated_tick == 11
    _gate(subject, INTERVAL)
    assert _claim(subject, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** INTERVAL), abs=1e-9)
