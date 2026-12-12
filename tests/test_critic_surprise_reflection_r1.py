"""Critic attack tests, round 1 — surprise-triggered reflection gate.

Contract: research/specs/spec-surprise-reflection-2026-12-11.md.
Diff under review: narrative.py (surprise gate + decay banking),
subject.py (engine._workspace attach), tests/test_surprise_reflection.py,
CHANGELOG.md entry.

Every test here runs on synthetic /tmp stores (conftest autouse fixture
redirects every cli store path). The live store is never touched.

D1/D2 are FAIL drivers: concrete violations of the spec with spec-compatible
fixes available. V1-V5 are verifications (expected to pass). The staleness
probe pins observed behavior for the adjudicator; it is a documented cost,
not a defect claim.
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
from calibos_mind.interoception import (
    mint_realization,
    parse_realization_text,
    realization_text,
)
from calibos_mind.motivation import motivation_report
from digital_subject.cartridge import load_cartridge
from digital_subject.models import Event, Memory, NarrativeClaim
from jelly_psiduck.firewall import NEED_LANGUAGE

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


def _realization_text(swing_tick=5, conv_tick=9, need="thirst"):
    return realization_text(_event(need=need, swing_tick=swing_tick, conv_tick=conv_tick))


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


def _fingerprint(subject):
    return {
        k: (c.proposition, round(c.confidence, 6), round(c.valence, 6), c.updated_tick)
        for k, c in subject.engine.state.narrative.items()
    }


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


# -- D1: false positive — a non-realization record parses as one -----------

def test_thought_record_quoting_realization_text_must_not_fire():
    """A thought record is not a realization record, even when its text
    is byte-identical to realization text.

    The thinker reads realization records in its prompt view, so it can
    quote one verbatim into a thought record (source 'thought',
    generated_by 'cognition', stamped at the current tick). The gate
    identifies realizations by parse_realization_text alone, with no
    source/generated_by filter — unlike mint_realization's own
    idempotency check and the codebase's _realizations() helper in
    tests/test_realization.py, which both require source == 'temporal'
    and generated_by == 'cognition'. A quoted record must not pull a
    gate: the spec's trigger is 'a realization record minted', not
    'any record whose text matches the template'.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[(T - 1, "thought", _realization_text(),
                    {"generated_by": "cognition"})])
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"
    _gate(subject, T)
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- D2: double fire — two engine steps in one surprise tick -----------------

def test_two_reflect_calls_in_one_surprise_tick_apply_winner_once():
    """Spec fitness 5: 'exactly one extra gate (at T), no double fire'.

    The production tick pipeline calls _maybe_reflect once per incoming
    event (engine.step -> _maybe_reflect), so a surprise tick with two
    pending events runs the gate twice at the same tick. The banking
    stamp makes the second call's DECAY a no-op, but the winner half
    re-applies: the agree pull runs a second time. The code comment
    ('multiple engine steps in one tick cannot double-fire the gate')
    is false for the winner half.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1)
    with subject._transaction():
        subject.engine.state.tick = T
        subject.engine._maybe_reflect()
        subject.engine._maybe_reflect()  # second engine step, same tick
    claim = _claim(subject, "comfort")
    assert claim.confidence == pytest.approx(0.869, abs=1e-9)
    assert claim.confidence != pytest.approx(0.8411, abs=1e-9)


def test_two_events_in_one_surprise_tick_fire_exactly_once():
    """Same defect through the real pipeline: one heartbeat with two
    pending low-intensity events at a surprise tick.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1)
    # Tick is persisted at T-1 by the mint; the heartbeat advances to T.
    subject.enqueue(Event("message", "tester-one", "hello one",
                          intensity=0.1, valence=0.0, tags=("tester-one",)))
    subject.enqueue(Event("message", "tester-two", "hello two",
                          intensity=0.1, valence=0.0, tags=("tester-two",)))
    subject.heartbeat()
    claim = _claim(subject, "comfort")
    assert claim.confidence == pytest.approx(0.869, abs=1e-9)
    assert claim.confidence != pytest.approx(0.8411, abs=1e-9)


# -- staleness probe: pins observed behavior (documented cost, not a defect)

def test_surprise_gate_staleness_figure_DOCUMENTED_COST():
    """After a surprise gate, a claim last rehearsed at tick 0 reports
    staleness 0 in the motivation report: the banking stamp rewrites
    updated_tick from 'last rehearsal' to 'last touch'. This pins the
    behavior the CHANGELOG discloses; it is NOT asserted as a defect
    (no in-schema alternative preserves both fitness 7 and the
    rehearsal meaning of updated_tick — NarrativeClaim is frozen).
    Reported for the adjudicator, not as a FAIL driver.
    """
    subject = _subject()
    _seed(subject,
          memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
          claims=[_fossil(tag="thirst", confidence=1.0, updated_tick=0)],
          records=[])
    _mint_realization_at(subject, T - 1)
    _gate(subject, T)
    thirst = _claim(subject, "thirst")
    assert thirst.updated_tick == T  # banking stamp: the observed behavior
    tracker = getattr(subject.workspace, "interoception_tracker", None)
    rep = motivation_report(
        subject, ambivalence_path=cli.AMBIVALENCE,
        followthrough=cli.FOLLOWTHROUGH, goals=cli.GOALS,
        interoception_tracker=tracker)
    row = next(r for r in rep["rows"] if r["need"] == "thirst")
    assert row["claim"] is not None
    assert row["claim"]["staleness"] == 0  # last rehearsed at 0, reported 0


# -- V1: dream tick at an interval tick (stronger genome check) --------------

def test_dream_tick_at_interval_tick_fires_nothing():
    """Genome: dream/conduct isolation. The builder's dream test runs at
    tick 5 (off-interval); a dream tick at tick 12 would re-fire the
    INTERVAL gate if _sleep_tick ever reached _maybe_reflect, and the
    interval gate does not bank, so decay would double-apply. Prove the
    dream path is unreachable at an interval tick too.
    """
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", 12),
          claims=[_fossil()],
          records=[])
    with subject._transaction():
        subject.engine.state.tick = 12
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"
    for _ in range(3):
        subject.dream_tick()  # raises AssertionError on any isolation breach
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative
    assert subject.engine.state.tick == 12


# -- V2: two realizations minted in the same tick -> one gate ----------------

def test_two_realizations_same_tick_fire_exactly_once():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1, event=_event(need="thirst"))
    _mint_realization_at(subject, T - 1, event=_event(need="hunger"))
    _gate(subject, T)
    claim = _claim(subject, "comfort")
    assert claim.confidence == pytest.approx(0.869, abs=1e-9)
    assert claim.confidence != pytest.approx(0.8411, abs=1e-9)


# -- V3: tick jump skips the gate (missed gate is the safe direction) --------

def test_realization_at_t_minus_two_with_tick_jump_does_not_fire():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[])
    _mint_realization_at(subject, T - 1)
    before = _fingerprint(subject)
    _gate(subject, T + 1)  # tick advanced by 2 since the mint
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- V4: no false negatives across the discriminator's alphabet ---------------

def test_realization_text_round_trips_for_every_need_and_band():
    """parse_realization_text must accept everything realization_text
    writes: every NEED_LANGUAGE key, every felt/actual band pair the
    band math can render. A need the writer emits but the reader
    rejects would be a dead instrument for that need.
    """
    for need in sorted(NEED_LANGUAGE):
        for swing_felt, swing_actual in (
                (0.0, 1.0), (0.5, 0.5), (0.9, 0.1), (0.28, 0.9)):
            event = _event(need=need, swing_tick=5, conv_tick=9)
            event["swing_felt"] = swing_felt
            event["swing_actual"] = swing_actual
            text = realization_text(event)
            parsed = parse_realization_text(text)
            assert parsed is not None, (need, swing_felt, swing_actual, text)
            assert parsed["need"] == need
            assert parsed["swing_tick"] == 5
            assert parsed["conv_tick"] == 9


# -- V6: banking composes across multiple surprise gates -------------------

def test_two_surprise_gates_then_interval_equals_interval_alone():
    """Brief: does banking introduce a NEW double-decay or under-decay
    in multi-gate sequences? Surprise gates at 13 and 15 (realizations
    at 12 and 14), then the interval gate at 24, must equal the
    interval gate alone at 24: r^13 * r^2 * r^9 == r^24.
    """
    def _setup():
        subject = _subject()
        _seed(subject,
              memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
              claims=[_fossil()],
              records=[])
        return subject

    a = _setup()
    _mint_realization_at(a, T - 1)
    _gate(a, T)            # surprise gate at 13
    # Second episode must differ in (need, swing_tick): mint_realization
    # is idempotent per episode, so re-minting the same event would
    # return the tick-12 record instead of minting at 14.
    _mint_realization_at(a, T + 1, event=_event(need="hunger"))
    _gate(a, T + 2)        # surprise gate at 15
    _gate(a, 2 * INTERVAL)  # interval gate at 24

    b = _setup()
    _gate(b, 2 * INTERVAL)  # interval gate alone

    assert _claim(a, "threat").confidence == pytest.approx(
        _claim(b, "threat").confidence, abs=1e-9)
    assert _claim(a, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** (2 * INTERVAL)), abs=1e-9)


# -- V5: engine._workspace never leaks into the persisted payload ------------

def test_workspace_pointer_never_enters_persisted_payload():
    subject = _subject()
    _seed(subject, memories=_pos_mems("comfort", T), claims=[_fossil()])
    _mint_realization_at(subject, T - 1)
    with subject._transaction():
        subject.engine.state.tick = T
        subject.engine._maybe_reflect()
    payload = subject.inspect()
    blob = repr(payload)
    assert "_workspace" not in blob
    assert "CalibosWorkspace" not in blob
