"""Tests for the surprise-triggered reflection gate (domain 13, 2026-12-11).

Contract: research/specs/spec-surprise-reflection-2026-12-11.md.
The gate in calibos_mind/narrative.py fires on the tick after a closed
interoceptive realization episode is minted (a parseable realization
record with tick == T-1), not only every 12th tick.

Run:  cd ~/workspace/calibos-mind && ./.venv/bin/python -m pytest tests/test_surprise_reflection.py -q
All fixtures are synthetic and live in /tmp — the live store is never touched
(the conftest autouse fixture redirects every cli store path per test).

Fitness function (spec):
 1. Realization at T-1, T % 12 != 0, repeated-tag evidence present ->
    gate fires at T (decay on unrehearsed claims and/or the repeated-tag
    claim revised or minted).
 2. No realization, T % 12 != 0 -> gate does not fire; narrative claims
    byte-identical to the pre-tick state.
 3. Realization at T-2 only -> gate does not fire at T (no stale trigger).
 4. Follow-through temporal record (non-realization text) at T-1 -> gate
    does not fire.
 5. Realizations at consecutive ticks T-2 and T-1 -> exactly one extra
    gate at T, no double fire.
 6. Dream ticks: a realization at the last waking tick does not cause a
    reflection gate on a dream tick; dream isolation still holds.
 7. Decay honesty: surprise gate + next interval gate == interval gate
    alone over the same elapsed ticks (no double-decay).
 8. Determinism: identical tick sequences produce byte-identical narrative
    state.
 9. Read-only commands never trigger a gate and never change narrative
    claims.
10. Full test suite green; engine (frozen venv) and cartridge byte-identical
    (overlay only — covered by the suite run plus the cartridge/overlay
    pins below).

Regression genome (applies here):
 - dream/conduct isolation: fitness 6.
 - read-only violations: fitness 9, scoped to narrative-claim content
   (genome: CLI construction itself rewrites the SQLite payload row, so
   mtime is out of scope — content equality is the assertion).
 - silent defaults: a bare engine has no workspace, so the surprise signal
   reads as absent and the interval gate alone decides (pinned below).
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
from digital_subject.cartridge import load_cartridge
from digital_subject.engine import SubjectEngine
from digital_subject.models import Memory, NarrativeClaim

BASE = Path(__file__).resolve().parents[1]
CARTRIDGE = load_cartridge(BASE / "calibos.toml")
INTERVAL = CARTRIDGE.reflection_interval
assert INTERVAL == 12

T = 13  # off-interval gate tick (13 % 12 == 1)
R = narrative_overlay.DECAY_PER_TICK

POS_TAGS = ("kindness", "praise", "promise", "repair", "success", "comfort")
NEG_TAGS = ("betrayal", "accusation", "ignored", "failure", "pain", "threat")


def _mem(tag, tick, valence_tag=None, charge=0.8, summary="synthetic event"):
    tags = (tag,) if valence_tag is None else (tag, valence_tag)
    return Memory(str(uuid.uuid4()), summary, summary, tags, 0.5, charge, tick, tick)


def _pos_mems(tag, tick, n=3, charge=0.8):
    return [_mem(tag, tick, POS_TAGS[i % len(POS_TAGS)], charge) for i in range(n)]


def _event(need="thirst", swing_tick=5, conv_tick=9):
    """A closable episode: felt ~0.28 vs actual 0.9, converged by tick 9."""
    return {"need": need, "swing_tick": swing_tick,
            "swing_felt": 0.28, "swing_actual": 0.9,
            "conv_tick": conv_tick, "gap_max": 0.6}


def _realization_text(swing_tick=5, conv_tick=9):
    return realization_text(_event(swing_tick=swing_tick, conv_tick=conv_tick))


def _subject():
    """A fresh synthetic store via the real CLI construction path.

    force=True: the conftest fixture redirects cli paths to ONE tmp tree
    per test, so a second subject in the same test reseeds that tree
    (the first subject's in-memory state is unaffected as long as it is
    never transacted again afterwards — the multi-subject tests are
    ordered that way).
    """
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    return cli._subject()


def _seed(subject, *, memories=(), claims=(), records=()):
    """Persist memories, narrative claims, and workspace records.

    records: (tick, source, text, kwargs-dict) tuples, stamped with the
    given tick explicitly (workspace.add takes the tick as an argument).
    """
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
    """Run the (patched) reflection at an arbitrary tick on a subject."""
    with subject._transaction():
        subject.engine.state.tick = tick
        subject.engine._maybe_reflect()


def _fingerprint(subject):
    """Narrative-claim state, read off the in-memory engine right after
    the last transaction closed (no new transaction: a read must not be
    mistaken for a write)."""
    return {
        k: (c.proposition, round(c.confidence, 6), round(c.valence, 6), c.updated_tick)
        for k, c in subject.engine.state.narrative.items()
    }


def _claim(subject, tag):
    return subject.engine.state.narrative[f"pattern:{tag}"]


def _mint_realization_at(subject, tick, event=None):
    """Mint through the real path at the given engine tick, and prove the
    record landed with that tick stamped on it."""
    event = event or _event()
    with subject._transaction():
        subject.engine.state.tick = tick
        rid = mint_realization(subject, event)
    minted = [r for r in subject.workspace.records if r.id == rid]
    assert len(minted) == 1, "mint did not land exactly one record"
    assert minted[0].tick == tick, (minted[0].tick, tick)
    assert parse_realization_text(minted[0].first_person) is not None
    return rid


# -- fitness 1: surprise gate fires -------------------------------------------

def test_surprise_gate_fires_at_off_interval_tick():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[])
    _mint_realization_at(subject, T - 1)
    _gate(subject, T)
    # Repeated-tag claim minted by the gate (existing gate logic).
    comfort = _claim(subject, "comfort")
    assert comfort.confidence == pytest.approx(0.35 + 3 * 0.08)
    assert comfort.valence > 0.15
    assert comfort.updated_tick == T
    # Unrehearsed fossil decayed exactly one elapsed span (12 -> 13 ticks
    # from updated_tick 0), and the banking stamp is visible.
    threat = _claim(subject, "threat")
    assert threat.confidence == pytest.approx(0.5 + 0.5 * (R ** T), abs=1e-9)
    assert threat.updated_tick == T


def test_surprise_gate_revises_existing_claim():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.9),
          claims=[("pattern:comfort", NarrativeClaim(
              "pattern:comfort",
              "Experiences involving comfort have repeatedly carried risk or hurt for me.",
              0.9, -0.8, ("mem-1",), 0))],
          records=[])
    _mint_realization_at(subject, T - 1)
    _gate(subject, T)
    # Contradiction trigger: agreeing-class check uses the live basis
    # (positive) vs the stored claim (negative) -> revision, not mint.
    claim = _claim(subject, "comfort")
    assert "safer or more worthwhile" in claim.proposition
    assert claim.valence > 0.15
    assert claim.confidence == pytest.approx(0.5 + (0.9 - 0.5) * 0.5)
    assert claim.updated_tick == T


# -- fitness 2: no realization, no gate ---------------------------------------

def test_no_realization_no_gate_off_interval():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[])
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"
    _gate(subject, T)
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- fitness 3: stale trigger ---------------------------------------------------

def test_realization_at_t_minus_two_does_not_fire():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[(T - 2, "temporal", _realization_text(), {"generated_by": "cognition"})])
    before = _fingerprint(subject)
    _gate(subject, T)
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- fitness 4: follow-through temporal record does not trigger -----------------

def test_followthrough_temporal_record_does_not_fire():
    text = "This unfinished matter returns to my attention: drinking water."
    # Premise check: the discriminator really does reject this text.
    assert parse_realization_text(text) is None
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[(T - 1, "temporal", text, {"generated_by": "cognition"})])
    before = _fingerprint(subject)
    _gate(subject, T)
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- fitness 5: two consecutive realizations, one extra gate -------------------

def test_two_consecutive_realizations_fire_exactly_once():
    subject = _subject()
    # Existing comfort claim at 0.9 with agreeing evidence (mass 0.59):
    # one agreement pull -> 0.9 + 0.10*(0.59-0.9) = 0.869; a second
    # application in the same gate would move it again to 0.8411.
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[("pattern:comfort", NarrativeClaim(
              "pattern:comfort",
              "Experiences involving comfort have generally made my life feel safer or more worthwhile.",
              0.9, 0.8, ("mem-1",), 0))],
          records=[(T - 2, "temporal", _realization_text(swing_tick=3, conv_tick=7),
                    {"generated_by": "cognition"}),
                   (T - 1, "temporal", _realization_text(swing_tick=5, conv_tick=9),
                    {"generated_by": "cognition"})])
    _gate(subject, T)
    claim = _claim(subject, "comfort")
    assert claim.confidence == pytest.approx(0.869, abs=1e-9)
    assert claim.confidence != pytest.approx(0.8411, abs=1e-9)
    assert claim.updated_tick == T


# -- fitness 6: dream ticks ------------------------------------------------------

def test_dream_ticks_do_not_fire_surprise_gate():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[])
    # Realization minted at the last waking tick (tick 5), then sleep.
    with subject._transaction():
        subject.engine.state.tick = 5
    _mint_realization_at(subject, 5)
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"
    for _ in range(3):
        subject.dream_tick()  # raises AssertionError on any isolation breach
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative
    assert subject.engine.state.tick == 5


# -- fitness 7: decay honesty ----------------------------------------------------

def test_surprise_then_interval_equals_interval_alone():
    def _setup():
        subject = _subject()
        # No repeated tag anywhere: 3 distinct tags, so the winner is
        # None and only decay runs in either path.
        _seed(subject,
              memories=[_mem(f"unrelated-{i}", 0, charge=0.5) for i in range(3)],
              claims=[_fossil()],
              records=[])
        return subject

    a = _setup()
    _mint_realization_at(a, T - 1)
    _gate(a, T)  # surprise gate
    # Banking pinned mid-flight: one elapsed span applied, then stamped.
    assert _claim(a, "threat").confidence == pytest.approx(0.5 + 0.5 * (R ** T), abs=1e-9)
    assert _claim(a, "threat").updated_tick == T
    _gate(a, 2 * INTERVAL)  # next interval gate

    b = _setup()
    _gate(b, 2 * INTERVAL)  # interval gate alone

    assert _claim(a, "threat").confidence == pytest.approx(
        _claim(b, "threat").confidence, abs=1e-9)
    assert _claim(a, "threat").confidence == pytest.approx(
        0.5 + 0.5 * (R ** (2 * INTERVAL)), abs=1e-9)
    # The interval-alone path keeps the pinned behavior: its own decay
    # leaves the rehearsal marker untouched.
    assert _claim(b, "threat").updated_tick == 0


# -- fitness 8: determinism -------------------------------------------------------

def test_identical_tick_sequences_are_byte_identical():
    def _run():
        subject = _subject()
        _seed(subject,
              memories=_pos_mems("comfort", T),
              claims=[_fossil()],
              records=[])
        _mint_realization_at(subject, T - 1)
        _gate(subject, T)
        _gate(subject, 2 * INTERVAL)
        fp = _fingerprint(subject)
        raw = {k: (c.proposition, c.confidence, c.valence, c.updated_tick)
               for k, c in subject.engine.state.narrative.items()}
        return fp, raw

    fp_a, raw_a = _run()
    fp_b, raw_b = _run()
    assert fp_a == fp_b
    assert raw_a == raw_b  # bit-identical confidences, not just rounded


# -- fitness 9: read-only commands -------------------------------------------------

def test_read_only_commands_never_trigger_a_gate():
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[])
    _mint_realization_at(subject, T - 1)
    with subject._transaction():
        subject.engine.state.tick = T
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"

    # Genome note: CLI construction rewrites the SQLite payload row, so
    # this asserts narrative-claim CONTENT only, never mtime.
    cli.cmd_drift(argparse.Namespace(window=10))
    cli.cmd_status(argparse.Namespace(raw=True))
    cli.cmd_selfmodel(argparse.Namespace())
    cli.cmd_conflicts(argparse.Namespace(all=False))
    cli.cmd_mood(argparse.Namespace())
    cli.cmd_gains(argparse.Namespace())
    cli.cmd_sensorium(argparse.Namespace())
    cli.cmd_followthrough(argparse.Namespace())
    cli.cmd_motivation(argparse.Namespace())
    cli.cmd_attention(argparse.Namespace())
    cli.cmd_consolidate(argparse.Namespace(
        list=True, accept=False, reject=False, quarantine=False, reason=None))
    subject.engine.debug_snapshot()

    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


# -- fitness 10 + genome: overlay-only, graceful degradation ----------------------

def test_overlay_installed_and_engine_is_frozen():
    # The patch is the overlay; the frozen engine's original is preserved
    # for uninstall, and it lives in the frozen install, not this repo.
    assert SubjectEngine._maybe_reflect is narrative_overlay.maybe_reflect_bidirectional
    assert narrative_overlay._ORIGINAL_MAYBE_REFLECT.__module__ == "digital_subject.engine"
    # The cartridge carries no [reflection] override: the interval is the
    # frozen default (12), untouched by this change.
    assert "[reflection]" not in (BASE / "calibos.toml").read_text()


def test_bare_engine_without_workspace_degrades_to_interval_only():
    engine = SubjectEngine.from_cartridge(CARTRIDGE, subject_id="synth-surprise-001")
    # No workspace attached at all: the surprise signal reads as absent.
    assert narrative_overlay._surprise_at_previous_tick(engine) is False
    engine.state.memories = _pos_mems("comfort", T)
    engine.state.narrative["pattern:threat"] = NarrativeClaim(
        "pattern:threat",
        "Experiences involving threat have repeatedly carried risk or hurt for me.",
        1.0, -0.85, ("mem-1",), 0)
    engine.state.tick = T
    engine._maybe_reflect()
    # Off-interval, no workspace: no gate, claims untouched.
    assert engine.state.narrative["pattern:threat"].confidence == 1.0
    assert "pattern:comfort" not in engine.state.narrative
    # The interval gate still works on the same engine.
    engine.state.tick = 2 * INTERVAL
    engine._maybe_reflect()
    assert "pattern:comfort" in engine.state.narrative


def test_workspace_link_survives_restore():
    subject = _subject()
    with subject._transaction():
        assert subject.engine._workspace is subject.workspace
    # A second transaction rebuilds both objects; the link is re-attached.
    with subject._transaction():
        assert subject.engine._workspace is subject.workspace


# -- critic round 2: triple-conjunct identification + once-per-tick guard -----

def _agreeing_comfort_claim(confidence=0.9):
    """Existing comfort claim the gate's agree path will pull once:
    0.9 + 0.10*(0.59-0.9) = 0.869; a second application gives 0.8411."""
    return ("pattern:comfort", NarrativeClaim(
        "pattern:comfort",
        "Experiences involving comfort have generally made my life feel safer or more worthwhile.",
        confidence, 0.8, ("mem-1",), 0))


def test_temporal_record_with_non_cognition_generated_by_must_not_fire():
    """D1, builder side: the source conjunct alone is not enough. A
    temporal record stamped generated_by="authored" whose text is
    byte-identical to realization text is not a realization record —
    only temporal + cognition + parseable triggers, the triple conjunct
    mint_realization's idempotency check uses."""
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T),
          claims=[_fossil()],
          records=[(T - 1, "temporal", _realization_text(),
                    {"generated_by": "authored"})])
    before = _fingerprint(subject)
    assert before, "seed claim did not persist"
    _gate(subject, T)
    assert _fingerprint(subject) == before
    assert "pattern:comfort" not in subject.engine.state.narrative


def test_surprise_guard_is_per_tick_not_per_realization():
    """D2, builder side: the guard keys on the tick, not on the
    realization — consecutive surprise ticks each fire exactly once.
    Gate at T pulls 0.9 -> 0.869; a second episode minted at T pulls
    the gate at T+1, which pulls 0.869 -> 0.8411. Neither tick
    double-fires."""
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1)
    _gate(subject, T)
    assert _claim(subject, "comfort").confidence == pytest.approx(0.869, abs=1e-9)
    # Second episode must differ in (need, swing_tick): mint_realization
    # is idempotent per episode, so re-minting the same event would
    # return the tick-(T-1) record instead of minting at T.
    _mint_realization_at(subject, T, event=_event(need="hunger"))
    _gate(subject, T + 1)
    assert _claim(subject, "comfort").confidence == pytest.approx(0.8411, abs=1e-9)


def test_evidence_blocked_gate_does_not_consume_guard():
    """D2, builder side: the guard is set only once the gate's effects
    actually run. A call blocked by the minimum-evidence gate (< 3
    recent memories) leaves the surprise unconsumed, so a later engine
    step in the same tick with the evidence present still fires — the
    gate is missed only when the evidence never arrives, never because
    an earlier step spent it."""
    subject = _subject()
    _seed(subject,
          memories=_pos_mems("comfort", T, n=2, charge=0.8),
          claims=[_agreeing_comfort_claim()],
          records=[])
    _mint_realization_at(subject, T - 1)
    with subject._transaction():
        subject.engine.state.tick = T
        before = _fingerprint(subject)
        subject.engine._maybe_reflect()  # blocked: only 2 recent memories
        assert _fingerprint(subject) == before
        # Evidence arrives within the same tick (a later engine step
        # stored the third memory); the gate must still fire.
        subject.engine.state.memories = _pos_mems("comfort", T, charge=0.8)
        subject.engine._maybe_reflect()
    assert _claim(subject, "comfort").confidence == pytest.approx(0.869, abs=1e-9)
