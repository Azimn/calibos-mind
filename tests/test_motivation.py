"""Tests for the motivation report instrument (Domain 7, Motivation).

Spec: research/specs/2026-12-05-motivation-report.md
All fixtures on /tmp — the live store is never touched.

The instrument: calibos_mind/motivation.py — a read-only report over
live state (engine needs/habits, narrative claims) plus three
sidecars read-only (followthrough action log, ambivalence onsets,
goals counts via goals.report()). It owns no sidecar, mints nothing,
and writes nothing. One row per need (the 13 engine needs): graded
level + felt band (the same felt_bands() `mind status` uses), conduct
share over the last 100 action-bearing ticks (mapped through
trigger->action: NEED_ACTIONS first option + strength >= 0.65 habits
with this trigger), near-tie involvement from ambivalence onsets in
the last 100 ticks, and the narrative claim naming the need's concept
with confidence and staleness.

Fitness functions under test:
  1. Scripted store: loneliness 0.68, 3 of the last 10 selections ->
     level 0.68, band pressing, share 0.30, correct last-won tick.
  2. A need with no conduct in the window reports share 0.00 with an
     explicit "never in window" marker — never a bare 0.00; a fresh
     store reports "no conduct in window".
  3. Ambivalence markers: 2 onsets with margins 0.0031 and 0.11 ->
     count 2, min margin 0.0031; a need named in no onset reports
     "none". Offset markers never count; a marker with no "run" field
     counts as an onset. Stale onsets (older than 100 ticks) drop out.
  4. A claim at confidence 0.5 (floor) is listed as at floor /
     uninformative; a claim at 0.59 is listed with confidence and
     staleness. Staleness arithmetic is exact. Floor boundary 0.501
     inclusive, 0.5011 exclusive.
  5. Summary lines match `mind goals` counts on the same store, and
     the near-tie count matches the fixture (margin < 0.01 threshold,
     boundary 0.01 excluded, 0.0099 included; signed margins read as
     absolute — a -0.11 margin is a clear pressure win, not a tie).
  6. Missing ambivalence sidecar -> defined output (near-tie columns
     "none"), no crash, no sidecar minted.
  7. Fresh store: defined "no motivation signals" output; mints no
     sidecar; every row present with levels from the seeded defaults.
  8. Read-only sweep (drift/status/selfmodel/access/conflicts/
     motivation) leaves every sidecar byte-identical and mints
     nothing; dream ticks leave every sidecar untouched.
  9. `mind init --force` wipes nothing this mutation owns (it owns no
     sidecar); the report still runs on the reseeded store.
 10. Determinism: identical synthetic stores -> byte-identical report
     output.
 11. Habit drive-set mapping: a formed habit (trigger loneliness,
     action approach, strength 0.8) credits approach selections to
     loneliness; below the 0.65 fire threshold it credits nothing; a
     habit triggered by a non-need ("uncertainty") credits no need;
     CONCEAL is never need-driven conduct; a habit whose action is
     outside the need's NEED_ACTIONS options (loneliness -> rest at
     0.8) is never credited to that need, even at strength >= 0.65.
 12. Malformed ambivalence sidecar fails loud, never a silent
     undercount; offset markers without a margin field are skipped,
     not rejected; a present sidecar missing its `markers` key raises
     ValueError (the absent-file case stays defined output).
 13. Conduct window: the log's last 100 action-bearing ticks only
     (older rows fall out of the window).
 14. Full suite green (run separately).
 15. The reported minimum margin is the minimum |margin| (the
     closest contest): onsets at -0.11 and 0.0031 report min margin
     0.0031 and near-tie count 1.
 16. A narrative claim record missing its proposition fails loud
     with ValueError, not KeyError.

Scenario control (mirrors test_followthrough.py): the tests pin
engine.state.needs / pressures / pressure_baselines directly
(concerns cleared), commit through a transaction, then run
cli._run_tick — the real wiring under test. Measured premise (probed
2026-12-05 against the frozen install): curiosity 0.85 dominant,
pressures low -> action "explore"; loneliness 0.68 dominant ->
action "seek_contact", deterministic across runs. Loneliness is
pinned at 0.68 for all 10 ticks (so the felt body has time to reach
"pressing") while curiosity dominates the first 7 ticks (0.85) and
loneliness dominates the last 3 (curiosity 0.10).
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
from digital_subject.models import Action, Habit, NarrativeClaim
from calibos_mind.goals import report as goals_report
from calibos_mind.motivation import (
    drive_set,
    format_motivation_report,
    is_at_floor,
    is_near_tie,
    motivation_report,
)


# -- fixtures ---------------------------------------------------------------

def _tmp():
    return Path(tempfile.mkdtemp(prefix="motivation-test-"))


def _needs(**over):
    """Full need dict; loneliness pinned high throughout, curiosity
    steers which need dominates each tick."""
    d = {"energy": 0.95, "fatigue": 0.05, "hunger": 0.05, "thirst": 0.05,
         "comfort": 0.95, "pain": 0.0, "warmth": 0.9, "restlessness": 0.05,
         "curiosity": 0.10, "loneliness": 0.68, "safety": 0.9, "focus": 0.9,
         "satisfaction": 0.9}
    d.update(over)
    return d


def _pressures(**over):
    d = {"fear": 0.10, "trust": 0.5, "arousal": 0.05}
    d.update(over)
    return d


def _baselines(**over):
    d = {"fear": 0.0, "trust": 0.5, "arousal": 0.0}
    d.update(over)
    return d


def _set_state(subject, needs, pressures, baselines):
    """Pin the engine's motive state; concerns cleared for determinism."""
    st = subject.engine.state
    st.needs = dict(needs)
    st.pressures = dict(pressures)
    st.pressure_baselines = dict(baselines)
    st.concerns = {}


def _script_tick(subject, needs, pressures, baselines):
    """One scripted waking tick through the real cli._run_tick wiring.

    The staged state is committed through a transaction first — a bare
    in-memory stage would be discarded by the heartbeat's _restore.
    """
    with subject._transaction():
        _set_state(subject, needs, pressures, baselines)
    return cli._run_tick(subject)


def _init_store():
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _ten_tick_store():
    """7 curiosity ticks (explore) + 3 loneliness ticks (seek_contact),
    then a final pin so the live loneliness level is exactly 0.68 at
    report time. Returns the subject at tick 10."""
    subject = _init_store()
    for _ in range(7):
        _script_tick(subject, _needs(curiosity=0.85),
                     _pressures(), _baselines())
    for _ in range(3):
        _script_tick(subject, _needs(curiosity=0.10),
                     _pressures(), _baselines())
    with subject._transaction():
        _set_state(subject, _needs(curiosity=0.10),
                   _pressures(), _baselines())
    return subject


def _ambivalence_fixture():
    """Hand-written ambivalence sidecar: 5 onsets + 1 pre-consolidation
    onset (no "run" field) + 1 offset marker that must never count.

    A: loneliness/hunger 0.0031 (near-tie); B: loneliness/curiosity
    0.11 (clear); C: hunger/thirst 0.0099 (near-tie); D: trust/safety
    -0.0099 cross-channel (near-tie by absolute margin); E: curiosity/
    focus 0.01 (boundary — excluded from near-ties); F: comfort/warmth
    0.005 with no "run" field (pre-consolidation onset, counts).
    G is the offset closing A's run: no "margin" field, must not
    count and must not raise.
    """
    return {"markers": [
        {"tick": 8, "event": "message",
         "contenders": ["loneliness", "hunger"],
         "channels": ["need", "need"], "margin": 0.0031,
         "winner": "loneliness", "winning_channel": "need",
         "run": "onset"},
        {"tick": 9, "event": "message",
         "contenders": ["loneliness", "curiosity"],
         "channels": ["need", "need"], "margin": 0.11,
         "winner": "loneliness", "winning_channel": "need",
         "run": "onset"},
        {"tick": 10, "event": "message",
         "contenders": ["hunger", "thirst"],
         "channels": ["need", "need"], "margin": 0.0099,
         "winner": "hunger", "winning_channel": "need", "run": "onset"},
        {"tick": 10, "event": "message",
         "contenders": ["trust", "safety"],
         "channels": ["pressure", "need"], "margin": -0.0099,
         "winner": "trust", "winning_channel": "pressure",
         "run": "onset"},
        {"tick": 10, "event": "message",
         "contenders": ["curiosity", "focus"],
         "channels": ["need", "need"], "margin": 0.01,
         "winner": "curiosity", "winning_channel": "need",
         "run": "onset"},
        {"tick": 10, "event": "message",
         "contenders": ["comfort", "warmth"],
         "channels": ["need", "need"], "margin": 0.005,
         "winner": "comfort", "winning_channel": "need"},
        {"tick": 10, "event": "message",
         "contenders": ["loneliness", "hunger"],
         "channels": ["need", "need"], "run": "offset",
         "reason": "clear", "onset_tick": 8, "offset_tick": 10,
         "last_tick": 9, "margin_min": 0.0031, "margin_max": 0.11},
    ], "open_run": None}


def _write_ambivalence(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def _write_followthrough(path: Path, rows: list) -> None:
    path.write_text(json.dumps({"log": rows, "surfaced": []}),
                    encoding="utf-8")


def _inject_claim(subject, need, confidence, updated_tick,
                  proposition=None):
    """One narrative claim, injected through a transaction (the
    reflection path that mints claims only runs on ticks, so an
    injected claim is never revised before the report reads it)."""
    with subject._transaction():
        subject.engine.state.narrative[f"pattern:{need}"] = NarrativeClaim(
            key=f"pattern:{need}",
            proposition=(proposition or f"I am often {need}."),
            confidence=confidence, valence=0.3,
            evidence_memory_ids=(), updated_tick=updated_tick)


def _inject_habit(subject, key, trigger, action, strength):
    """One habit into engine state, through a transaction (persists
    via the payload, so the report's fresh subject sees it)."""
    with subject._transaction():
        subject.engine.state.habits[key] = Habit(
            key=key, trigger=trigger, action=action, strength=strength)


def _inject_claim_record(subject, need, record):
    """One narrative claim record, injected as a raw dict through a
    transaction — the hand-corrupted-record vector. The payload path
    (SubjectState.to_dict via asdict) passes a plain dict through
    unchanged, so the report reads exactly the record given,
    including a missing key. (A fresh subject load would fail
    earlier in from_dict, so tests using this helper assert on the
    report dict only, never on the CLI output.)"""
    with subject._transaction():
        subject.engine.state.narrative[f"pattern:{need}"] = record


def _rep(subject):
    """The motivation report dict for a synthetic subject."""
    tracker = subject.workspace.interoception_tracker
    return motivation_report(
        subject, ambivalence_path=cli.AMBIVALENCE,
        followthrough=cli.FOLLOWTHROUGH, goals=cli.GOALS,
        interoception_tracker=tracker)


def _row(rep, need):
    return next(r for r in rep["rows"] if r["need"] == need)


def _motivation_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_motivation(argparse.Namespace())
    assert rc == 0
    return buf.getvalue()


def _payload_bytes():
    subject = cli._subject()
    return json.dumps(subject.inspect(), sort_keys=True).encode("utf-8")


def _tree_snapshot(root: Path):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file())


def _sidecar_bytes(root: Path):
    """{relative path: bytes} for every JSON sidecar in the tree
    (dreams/*.log excluded — fragment logs are the dream mechanism's
    own output, not sidecars)."""
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*.json")) if p.is_file()}


# -- fitness 1: the scripted loneliness store --------------------------------

def test_loneliness_row_exact():
    """Loneliness 0.68, 3 of the last 10 selections -> level 0.68,
    band pressing, share 0.30, last-won tick 10. The shared action
    (SEEK_CONTACT serves hunger, thirst, loneliness) credits each
    need whose drive-set contains it — the documented attribution
    rule, not a partition — so hunger and thirst report the same
    3/10. Comfort, whose drive-set holds no window action, reports
    the measured 0/10 with "never in window"."""
    subject = _ten_tick_store()
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    _inject_claim(subject, "loneliness", 0.5, 2,
                  "I am often lonely when I am alone.")
    _inject_claim(subject, "curiosity", 0.59, 4,
                  "I seek out new things.")
    rep = _rep(subject)
    assert rep["tick"] == 10, rep
    assert rep["window"] == 10, rep
    assert len(rep["rows"]) == 13, rep
    lonely = _row(rep, "loneliness")
    assert lonely["level"] == pytest.approx(0.68), lonely
    assert lonely["band"] == "pressing", lonely
    assert lonely["conduct_count"] == 3, lonely
    assert lonely["conduct_share"] == pytest.approx(0.30), lonely
    assert lonely["last_tick"] == 10, lonely
    curious = _row(rep, "curiosity")
    assert curious["conduct_count"] == 7, curious
    assert curious["conduct_share"] == pytest.approx(0.70), curious
    assert curious["last_tick"] == 7, curious
    # Shared-action credit: SEEK_CONTACT is the first option for
    # hunger, thirst, and loneliness alike.
    for need in ("hunger", "thirst"):
        row = _row(rep, need)
        assert row["conduct_count"] == 3, row
        assert row["conduct_share"] == pytest.approx(0.30), row
        assert row["last_tick"] == 10, row
    comfort = _row(rep, "comfort")
    assert comfort["conduct_count"] == 0, comfort
    assert comfort["conduct_share"] == 0.0, comfort
    assert comfort["last_tick"] is None, comfort
    # Near-ties from the fixture: loneliness named in A (0.0031) and
    # B (0.11) — the offset closing A's run does not count.
    assert lonely["near_tie_count"] == 2, lonely
    assert lonely["near_tie_min_margin"] == pytest.approx(0.0031), lonely
    # Claims: floor vs informative, staleness exact.
    assert lonely["claim"]["at_floor"] is True, lonely
    assert lonely["claim"]["confidence"] == 0.5, lonely
    assert lonely["claim"]["staleness"] == 8, lonely
    assert curious["claim"]["at_floor"] is False, curious
    assert curious["claim"]["confidence"] == 0.59, curious
    assert curious["claim"]["staleness"] == 6, curious
    assert rep["floor_claims"] == ["loneliness"], rep
    assert rep["informative_claims"] == 1, rep
    # Summary counts match mind goals on the same store.
    goals_rep = goals_report(subject, cli.GOALS)
    assert rep["commitments_open"] == \
        goals_rep["commitments"]["open"], rep
    assert rep["expectations_open"] == \
        goals_rep["expectations"]["open"], rep
    out = _motivation_output()
    assert "loneliness: level 0.68 (pressing) | conduct 3/10 (0.30), "
    "last tick 10" in out, out
    assert "comfort: level 0.95 (settled) | conduct 0/10 (0.00), "
    "never in window" in out, out
    assert "near-ties 2, closest contest |margin| 0.0031" in out, out
    assert "at floor / uninformative for the stated-priority "
    "correspondence test" in out, out
    assert "open commitments 0 | open expectations 0 "
    "(same counts as mind goals)" in out, out
    assert "contested-margin onsets in last 100 ticks: 6 "
    "(4 near-tie(s), |margin| < 0.01)" in out, out
    assert "stated-priority correspondence: 1 claim(s) at floor "
    "(loneliness)" in out, out


# -- fitness 3: ambivalence counting, boundaries, staleness -------------------

def test_ambivalence_counts_boundaries_and_staleness():
    """Onset counts and min margins per need; the near-tie boundary
    (0.01 excluded, 0.0099 included, signed margins read as
    absolute); the offset marker never counts; a marker with no
    "run" field counts as an onset; onsets older than 100 ticks
    drop out of the window."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    rep = _rep(subject)
    assert rep["onsets_in_window"] == 6, rep
    assert rep["near_ties_in_window"] == 4, rep
    assert _row(rep, "loneliness")["near_tie_count"] == 2, rep
    assert _row(rep, "loneliness")["near_tie_min_margin"] == \
        pytest.approx(0.0031), rep
    assert _row(rep, "hunger")["near_tie_count"] == 2, rep
    assert _row(rep, "hunger")["near_tie_min_margin"] == \
        pytest.approx(0.0031), rep
    assert _row(rep, "curiosity")["near_tie_count"] == 2, rep
    assert _row(rep, "curiosity")["near_tie_min_margin"] == \
        pytest.approx(0.01), rep
    # Minimum |margin| (the closest contest): safety's only onset is
    # the -0.0099 cross-channel margin, so its closest contest is
    # 0.0099, not the raw signed minimum.
    assert _row(rep, "safety")["near_tie_count"] == 1, rep
    assert _row(rep, "safety")["near_tie_min_margin"] == \
        pytest.approx(0.0099), rep
    # The no-"run"-field onset counts for comfort.
    assert _row(rep, "comfort")["near_tie_count"] == 1, rep
    assert _row(rep, "comfort")["near_tie_min_margin"] == \
        pytest.approx(0.005), rep
    # A need named in no onset reports "none" for the min margin.
    assert _row(rep, "energy")["near_tie_count"] == 0, rep
    assert _row(rep, "energy")["near_tie_min_margin"] is None, rep
    out = _motivation_output()
    assert "energy: level 0.78 (settled) | conduct: no conduct in "
    "window | near-ties 0, closest contest none | claim: none" in out, out
    # Window boundary: at tick 108 the tick-8 onset is exactly 100
    # ticks old and drops out; at tick 150 every fixture onset does.
    with subject._transaction():
        subject.engine.state.tick = 108
    rep2 = _rep(subject)
    assert rep2["onsets_in_window"] == 5, rep2
    assert _row(rep2, "loneliness")["near_tie_count"] == 1, rep2
    assert _row(rep2, "loneliness")["near_tie_min_margin"] == \
        pytest.approx(0.11), rep2
    with subject._transaction():
        subject.engine.state.tick = 150
    rep3 = _rep(subject)
    assert rep3["onsets_in_window"] == 0, rep3
    assert rep3["near_ties_in_window"] == 0, rep3
    assert _row(rep3, "loneliness")["near_tie_count"] == 0, rep3


def test_min_margin_is_minimum_absolute_margin():
    """The reported minimum margin is the minimum |margin| — the
    closest contest — not the raw minimum: onsets at -0.11 and 0.0031
    naming loneliness report min margin 0.0031, count 2, and a
    near-tie count of 1 (only the 0.0031 onset is a near-tie; the
    -0.11 onset is a clear pressure win, not a tie). Pre-fix the
    raw minimum reported -0.11 and the output hid the genuine
    near-tie behind it."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _write_ambivalence(cli.AMBIVALENCE, {"markers": [
        {"tick": 9, "event": "message",
         "contenders": ["loneliness", "hunger"],
         "channels": ["need", "need"], "margin": -0.11,
         "winner": "hunger", "winning_channel": "need",
         "run": "onset"},
        {"tick": 10, "event": "message",
         "contenders": ["loneliness", "curiosity"],
         "channels": ["need", "need"], "margin": 0.0031,
         "winner": "loneliness", "winning_channel": "need",
         "run": "onset"},
    ], "open_run": None})
    rep = _rep(subject)
    lonely = _row(rep, "loneliness")
    assert lonely["near_tie_count"] == 2, lonely
    assert lonely["near_tie_min_margin"] == pytest.approx(0.0031), lonely
    assert rep["onsets_in_window"] == 2, rep
    assert rep["near_ties_in_window"] == 1, rep
    out = _motivation_output()
    assert "loneliness: level 0.12 (settled) | conduct: no conduct "
    "in window | near-ties 2, closest contest |margin| 0.0031" in out, out


def test_near_tie_and_floor_helpers():
    """The boundary predicates, pinned directly: |margin| < 0.01
    with 0.01 excluded; |confidence - 0.5| <= 0.001 with 0.501
    included."""
    assert is_near_tie(0.0099) is True
    assert is_near_tie(0.01) is False
    assert is_near_tie(-0.0099) is True
    assert is_near_tie(-0.01) is False
    assert is_near_tie(0.11) is False
    assert is_near_tie(-0.11) is False
    assert is_near_tie(0.0) is True
    assert is_at_floor(0.5) is True
    assert is_at_floor(0.501) is True
    assert is_at_floor(0.499) is True
    assert is_at_floor(0.5011) is False
    assert is_at_floor(0.4989) is False
    assert is_at_floor(0.59) is False


# -- fitness 4: floor claims ----------------------------------------------------

def test_floor_claim_boundary_in_report():
    """Claims at 0.5 and 0.501 are at floor; 0.502 and 0.59 are
    informative. Staleness is exact (tick minus updated_tick)."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _inject_claim(subject, "loneliness", 0.5, 2)
    _inject_claim(subject, "curiosity", 0.59, 4)
    _inject_claim(subject, "focus", 0.501, 5)
    _inject_claim(subject, "comfort", 0.502, 5)
    rep = _rep(subject)
    assert _row(rep, "loneliness")["claim"]["at_floor"] is True
    assert _row(rep, "loneliness")["claim"]["staleness"] == 8
    assert _row(rep, "focus")["claim"]["at_floor"] is True
    assert _row(rep, "focus")["claim"]["staleness"] == 5
    assert _row(rep, "curiosity")["claim"]["at_floor"] is False
    assert _row(rep, "curiosity")["claim"]["staleness"] == 6
    assert _row(rep, "comfort")["claim"]["at_floor"] is False
    assert _row(rep, "comfort")["claim"]["staleness"] == 5
    assert rep["floor_claims"] == ["focus", "loneliness"], rep
    assert rep["informative_claims"] == 2, rep
    out = _motivation_output()
    assert "2 claim(s) at floor (focus, loneliness)" in out, out
    assert "2 informative claim(s)" in out, out
    # The floor claim is never presented as a stated priority: its
    # line carries the at-floor label, the informative claim does not.
    lonely_line = [l for l in out.splitlines()
                   if l.strip().startswith("loneliness:")][0]
    assert "at floor / uninformative" in lonely_line, lonely_line
    curious_line = [l for l in out.splitlines()
                    if l.strip().startswith("curiosity:")][0]
    assert "at floor" not in curious_line, curious_line


def test_claim_missing_proposition_raises_value_error():
    """A narrative claim record missing its proposition fails loud
    with ValueError, not KeyError. The record is hand-corrupted (a
    raw dict without the key, as a damaged payload would carry it);
    the report must reject it before rendering any partial report.
    A well-formed claim alongside it does not save the run — the
    whole report raises."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _inject_claim(subject, "curiosity", 0.59, 4,
                  "I seek out new things.")
    _inject_claim_record(subject, "loneliness", {
        "key": "pattern:loneliness",
        "confidence": 0.5, "valence": 0.3,
        "evidence_memory_ids": [], "updated_tick": 2})
    with pytest.raises(ValueError, match="proposition"):
        _rep(subject)


def test_claim_missing_valence_raises_value_error():
    """Round-3 regression (critic F1): a narrative claim record
    missing its valence failed with KeyError, not ValueError — the
    valence was the one claim field read by bare subscript while
    confidence, updated_tick, and proposition were validated. The
    class fix validates the whole record at one read point, so a
    missing valence now fails loud with ValueError."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _inject_claim_record(subject, "loneliness", {
        "key": "pattern:loneliness",
        "proposition": "I am often lonely.",
        "confidence": 0.5, "evidence_memory_ids": [],
        "updated_tick": 2})
    with pytest.raises(ValueError, match="valence"):
        _rep(subject)


@pytest.mark.parametrize("record", ["I am often lonely.",
                                    ["pattern:loneliness"]])
def test_claim_non_dict_record_raises_value_error(record):
    """Round-3 regression (critic F2): a non-dict narrative claim
    record (a bare string, or a list) failed with AttributeError
    from the first ``.get`` on the read path. The class fix checks
    the record is a dict before any field is touched, so both
    shapes now fail loud with ValueError. Parametrized, not looped:
    the corrupted record persists in the synthetic store, so a
    second ``_init_store`` in the same test would reload it and
    fail in ``_restore`` before the report is reached."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _inject_claim_record(subject, "loneliness", record)
    with pytest.raises(ValueError, match="not an object"):
        _rep(subject)


def test_claim_null_record_raises_value_error():
    """Adjudication regression (critic F3, round 3): a narrative claim
    record that is null was silently treated as 'no claim' — ``.get()``
    conflated a missing key (legitimate, most needs have no claim)
    with a present null value (malformed). The read now checks key
    presence, so a null reaches ``_parse_claim`` and fails loud with
    ValueError, like every other non-dict record."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    _inject_claim_record(subject, "loneliness", None)
    with pytest.raises(ValueError, match="not an object"):
        _rep(subject)


def _well_formed_claim_record(**overrides):
    """A complete, well-formed claim record for one need, with
    overrides applied — the base the missing/wrong-type tests
    corrupt one field at a time."""
    record = {"key": "pattern:loneliness",
              "proposition": "I am often lonely.",
              "confidence": 0.5, "valence": 0.3,
              "evidence_memory_ids": [], "updated_tick": 2}
    record.update(overrides)
    return record


@pytest.mark.parametrize("missing", ["confidence", "updated_tick",
                                     "valence"])
def test_claim_missing_each_field_raises_value_error(missing):
    """Every other required claim field, missing one at a time,
    fails loud with ValueError naming the field. (Proposition is
    covered by test_claim_missing_proposition_raises_value_error;
    valence by test_claim_missing_valence_raises_value_error.)"""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    record = _well_formed_claim_record()
    del record[missing]
    _inject_claim_record(subject, "loneliness", record)
    with pytest.raises(ValueError, match=missing):
        _rep(subject)


@pytest.mark.parametrize("field,bad", [
    ("confidence", "0.5"),
    ("confidence", True),
    ("confidence", None),
    ("updated_tick", 2.5),
    ("updated_tick", "2"),
    ("updated_tick", True),
    ("proposition", 42),
    ("proposition", None),
    ("valence", "0.3"),
    ("valence", True),
    ("valence", None),
])
def test_claim_wrong_typed_field_raises_value_error(field, bad):
    """A claim field of the wrong type fails loud with ValueError:
    confidence and valence must be finite numbers (a bool is not
    numeric), updated_tick an integer (a bool is not an integer),
    proposition a string. A non-numeric valence previously passed
    through unvalidated; under the class fix it is rejected here."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 10
    record = _well_formed_claim_record(**{field: bad})
    _inject_claim_record(subject, "loneliness", record)
    with pytest.raises(ValueError, match=field):
        _rep(subject)


# -- fitness 5: summary counts match mind goals -------------------------------

def test_summary_counts_match_mind_goals():
    """One open commitment (via intend) shows in both reports with
    the same number; expectations stay 0 in both."""
    subject = _init_store()
    rc = cli.cmd_intend(argparse.Namespace(
        description="test commitment for the motivation summary",
        due=None, importance=0.5))
    assert rc == 0
    # cmd_intend builds its own subject and commits to the DB; the
    # test's subject object predates it, and goals.report() reads the
    # subject's in-memory continuity — refresh, exactly as the CLI
    # does (cmd_motivation always builds a fresh subject).
    subject = cli._subject()
    rep = _rep(subject)
    goals_rep = goals_report(subject, cli.GOALS)
    assert rep["commitments_open"] == 1, rep
    assert rep["expectations_open"] == 0, rep
    assert rep["commitments_open"] == \
        goals_rep["commitments"]["open"], rep
    assert rep["expectations_open"] == \
        goals_rep["expectations"]["open"], rep
    out = _motivation_output()
    assert "open commitments 1 | open expectations 0 "
    "(same counts as mind goals)" in out, out


# -- fitness 6: missing ambivalence sidecar ------------------------------------

def test_missing_ambivalence_sidecar_defined_output():
    """Ticks mint ambivalence.json; deleting it simulates the missing
    sidecar: near-tie columns read "none", the summary says so, no
    crash, and the report mints no sidecar. Conduct numbers still
    work from the followthrough log."""
    subject = _ten_tick_store()
    assert cli.AMBIVALENCE.exists()
    cli.AMBIVALENCE.unlink()
    rep = _rep(subject)
    assert rep["ambivalence_present"] is False, rep
    assert rep["onsets_in_window"] == 0, rep
    assert rep["near_ties_in_window"] == 0, rep
    for row in rep["rows"]:
        assert row["near_tie_count"] is None, row
        assert row["near_tie_min_margin"] is None, row
    assert _row(rep, "loneliness")["conduct_count"] == 3, rep
    out = _motivation_output()
    assert "near-ties none (no ambivalence sidecar)" in out, out
    assert "contested-margin onsets in last 100 ticks: none — no "
    "ambivalence sidecar" in out, out
    assert not cli.AMBIVALENCE.exists(), \
        "the report must not mint an ambivalence sidecar"


# -- fitness 7: fresh store -------------------------------------------------------

def test_fresh_store_defined_output_no_sidecar():
    """Fresh store: "no motivation signals", every row present at its
    seeded-default level, "no conduct in window" on every row, and no
    sidecar minted by the report."""
    subject = _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    rep = _rep(subject)
    assert rep["tick"] == 0, rep
    assert rep["window"] == 0, rep
    assert rep["has_signals"] is False, rep
    assert len(rep["rows"]) == 13, rep
    # Seeded defaults, measured on a fresh synthetic store (probe
    # 2026-12-05): the report reads the live needs, never a constant.
    seeded = {"energy": 0.78, "fatigue": 0.14, "hunger": 0.08,
              "thirst": 0.08, "comfort": 0.72, "pain": 0.0,
              "warmth": 0.6, "restlessness": 0.18, "curiosity": 0.55,
              "loneliness": 0.12, "safety": 0.76, "focus": 0.68,
              "satisfaction": 0.52}
    for need, level in seeded.items():
        row = _row(rep, need)
        assert row["level"] == pytest.approx(level), row
        assert row["band"] == "settled", row
        assert row["conduct_count"] == 0, row
        assert row["conduct_share"] is None, row
        assert row["last_tick"] is None, row
        assert row["claim"] is None, row
    out = _motivation_output()
    assert "no motivation signals — no conduct in window, no "
    "near-ties, no narrative claims" in out, out
    assert "conduct: no conduct in window" in out, out
    assert "stated-priority correspondence: no narrative claims — "
    "nothing to correspond" in out, out
    assert _tree_snapshot(root) == before_tree, \
        "the report minted a file on a fresh store"


# -- fitness 8: read-only sweep + dream isolation -------------------------------

def test_readonly_sweep_leaves_every_sidecar_byte_identical():
    """drift, status, selfmodel, access, conflicts, and motivation
    never write any sidecar (payload content identical, no file
    created or removed); the motivation output is identical across
    the two runs. Scoped to payload content, per the CLI-construction
    genome item (construction rewrites the row, so mtime is out of
    scope)."""
    subject = _ten_tick_store()
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    _inject_claim(subject, "loneliness", 0.5, 2)
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)

    def _run(cmd, args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cmd(args)
        assert rc == 0, buf.getvalue()
        return buf.getvalue()

    _run(cli.cmd_drift, argparse.Namespace(window=10))
    _run(cli.cmd_status, argparse.Namespace(raw=False))
    _run(cli.cmd_selfmodel, argparse.Namespace())
    _run(cli.cmd_access, argparse.Namespace())
    _run(cli.cmd_conflicts, argparse.Namespace(all=False))
    out1 = _run(cli.cmd_motivation, argparse.Namespace())
    out2 = _run(cli.cmd_motivation, argparse.Namespace())
    assert out1 == out2, "identical store must give byte-identical text"
    assert _payload_bytes() == before_payload, "a read-only command "
    "wrote the store!"
    assert _tree_snapshot(root) == before_tree, \
        "a read-only command created or removed a file!"
    assert _sidecar_bytes(root) == before_sidecars, \
        "a read-only command wrote a sidecar!"


def test_dream_ticks_leave_sidecars_untouched():
    """Dream ticks leave every sidecar byte-identical and mint none;
    the report still runs afterward and tracks the store. Dream ticks
    DO mint dream-derived records into the store (that is the dream
    mechanism's own output), so the assertion is scoped to sidecars,
    not the store payload."""
    subject = _ten_tick_store()
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars, \
        "a dream tick wrote a sidecar!"
    # Only dreams/*.log fragment files may appear.
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith("dreams/") for f in new_files), new_files
    out = _motivation_output()
    assert "motivation (tick 10, window 10 action-bearing ticks)" in out, out


def test_report_is_repeatable_and_sidecar_stable():
    """Calling motivation_report() twice returns equal dicts and
    leaves every sidecar byte-identical (pure read)."""
    subject = _ten_tick_store()
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    rep1 = _rep(subject)
    rep2 = _rep(subject)
    assert rep1 == rep2
    assert _sidecar_bytes(root) == before_sidecars


# -- fitness 9: init --force ------------------------------------------------------

def test_init_force_wipes_nothing_owned_and_report_still_runs():
    """The mutation owns no sidecar, so init --force has nothing of
    its own to wipe; the report still runs on the reseeded store with
    fresh-store output."""
    _ten_tick_store()
    out1 = _motivation_output()
    assert "conduct 3/10 (0.30)" in out1, out1
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    # The other sidecars were wiped by the reseed, as they should be.
    assert not cli.AMBIVALENCE.exists()
    assert not cli.FOLLOWTHROUGH.exists()
    assert not cli.GOALS.exists()
    out2 = _motivation_output()
    assert "no motivation signals" in out2, out2
    assert "conduct: no conduct in window" in out2, out2


# -- fitness 10: determinism -------------------------------------------------------

def _run_script(root: Path) -> str:
    """Run an identical scripted tick sequence on a synthetic tree at
    `root` through the canonical redirect; return the motivation
    report text."""
    from conftest import redirect_all_cli_paths
    previous = redirect_all_cli_paths(root)
    try:
        subject = _init_store()
        for _ in range(7):
            _script_tick(subject, _needs(curiosity=0.85),
                         _pressures(), _baselines())
        for _ in range(3):
            _script_tick(subject, _needs(curiosity=0.10),
                         _pressures(), _baselines())
        with subject._transaction():
            _set_state(subject, _needs(curiosity=0.10),
                       _pressures(), _baselines())
        return _motivation_output()
    finally:
        for name, value in previous.items():
            setattr(cli, name, value)


def test_identical_scripts_yield_byte_identical_report():
    """Identical scripted tick sequences -> byte-identical report
    text (including the live ambivalence markers the ticks mint)."""
    a = _run_script(_tmp())
    b = _run_script(_tmp())
    assert a == b, (a, b)
    assert "loneliness: level 0.68 (pressing) | conduct 3/10 (0.30), "
    "last tick 10" in a, a


def test_format_deterministic_on_same_dict():
    """Identical report dict -> byte-identical text on replay."""
    subject = _ten_tick_store()
    _write_ambivalence(cli.AMBIVALENCE, _ambivalence_fixture())
    rep = _rep(subject)
    assert format_motivation_report(rep) == format_motivation_report(rep)


# -- fitness 11: habit drive-set mapping -------------------------------------------

def test_habit_drive_set_mapping():
    """A formed habit (trigger loneliness, action approach, strength
    0.8) credits approach selections to loneliness; below the 0.65
    fire threshold it credits nothing; a habit triggered by a
    non-need ("uncertainty") credits no need; CONCEAL is never
    need-driven conduct even for a strong loneliness-triggered
    conceal habit; and a habit whose action is outside the need's
    NEED_ACTIONS options (loneliness -> rest at 0.8) is never
    credited to that need, even at strength >= 0.65 — the engine
    requires habit.action in options, so such a habit can never
    fire for that need. The log is hand-written: rows 1-2 approach, 3
    explore, 4 conceal, 5-6 rest (phase 6)."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 4
    _write_followthrough(cli.FOLLOWTHROUGH,
                         [[1, "approach"], [2, "approach"],
                          [3, "explore"], [4, "conceal"]])
    # Phase 1: no habit — loneliness has no approach in its drive-set.
    rep = _rep(subject)
    assert _row(rep, "loneliness")["conduct_count"] == 0, rep
    assert _row(rep, "loneliness")["last_tick"] is None, rep
    assert _row(rep, "curiosity")["conduct_count"] == 1, rep
    # Phase 2: strong formed habit loneliness -> approach.
    _inject_habit(subject, "formed:loneliness:approach", "loneliness",
                  Action.APPROACH, 0.8)
    rep = _rep(subject)
    lonely = _row(rep, "loneliness")
    assert lonely["conduct_count"] == 2, lonely
    assert lonely["conduct_share"] == pytest.approx(2 / 4), lonely
    assert lonely["last_tick"] == 2, lonely
    # Phase 3: the same habit below the fire threshold credits nothing.
    _inject_habit(subject, "formed:loneliness:approach", "loneliness",
                  Action.APPROACH, 0.5)
    rep = _rep(subject)
    assert _row(rep, "loneliness")["conduct_count"] == 0, rep
    # Phase 4: a strong habit triggered by a non-need credits no need.
    _inject_habit(subject, "formed:uncertainty:approach", "uncertainty",
                  Action.APPROACH, 0.8)
    rep = _rep(subject)
    assert _row(rep, "loneliness")["conduct_count"] == 0, rep
    assert _row(rep, "curiosity")["conduct_count"] == 1, rep
    # Phase 5: a strong loneliness-triggered CONCEAL habit still
    # credits no conceal selection — CONCEAL is never need-driven.
    _inject_habit(subject, "formed:loneliness:conceal", "loneliness",
                  Action.CONCEAL, 0.8)
    rep = _rep(subject)
    assert _row(rep, "loneliness")["conduct_count"] == 0, rep
    # Phase 6: a strong loneliness-triggered REST habit is never
    # credited to loneliness — REST is outside loneliness's
    # NEED_ACTIONS options (seek_contact, approach, observe), so the
    # engine can never fire it for loneliness. The approach habit is
    # restored to 0.8 first, so the approach rows DO credit
    # loneliness (count 2, last tick 2) while the rest rows do not;
    # the rest rows ARE in the window (energy's first option is REST,
    # so energy credits them — the positive control that the rows
    # exist). Pre-fix this phase reported loneliness 4/6, last tick 6.
    _inject_habit(subject, "formed:loneliness:approach", "loneliness",
                  Action.APPROACH, 0.8)
    with subject._transaction():
        subject.engine.state.tick = 6
    _write_followthrough(cli.FOLLOWTHROUGH,
                         [[1, "approach"], [2, "approach"],
                          [3, "explore"], [4, "conceal"],
                          [5, "rest"], [6, "rest"]])
    _inject_habit(subject, "formed:loneliness:rest", "loneliness",
                  Action.REST, 0.8)
    rep = _rep(subject)
    lonely = _row(rep, "loneliness")
    assert lonely["conduct_count"] == 2, lonely
    assert lonely["conduct_share"] == pytest.approx(2 / 6), lonely
    assert lonely["last_tick"] == 2, lonely
    assert _row(rep, "energy")["conduct_count"] == 2, rep
    assert _row(rep, "energy")["last_tick"] == 6, rep
    # The drive_set helper itself, on the live habits map: the
    # authored curious_question habit (curiosity -> explore, 0.72)
    # adds nothing beyond NEED_ACTIONS (explore is already
    # curiosity's first option); the restored approach habit shows
    # up for loneliness, while rest and conceal do not.
    habits = subject.inspect()["engine"]["habits"]
    assert drive_set("curiosity", habits) == {"explore"}, habits
    assert drive_set("loneliness", habits) == \
        {"seek_contact", "approach"}, habits
    assert "rest" not in drive_set("loneliness", habits), habits
    assert "conceal" not in drive_set("loneliness", habits), habits


# -- fitness 12: malformed ambivalence sidecar fails loud ---------------------------

def test_malformed_ambivalence_sidecar_raises_loud():
    """Unparseable JSON, a non-object top level, a present sidecar
    missing its `markers` key, a non-list markers section, an onset
    with a missing/bad tick, a bad margin, an unknown run value, or
    missing contenders all raise ValueError — never a silent
    undercount. An offset marker without a margin field is skipped,
    not rejected."""
    subject = _init_store()
    bad = {
        "bad-json": "{not json",
        "truncated-json": '{"markers": [{"tick": 1,',
        "non-object": '[]',
        "missing-markers": '{"open_run": null}',
        "markers-null": '{"markers": null}',
        "markers-not-list": '{"markers": {}}',
        "marker-not-object": '{"markers": ["x"]}',
        "missing-tick": json.dumps({"markers": [
            {"contenders": ["loneliness", "hunger"], "margin": 0.01,
             "run": "onset"}]}),
        "bool-tick": json.dumps({"markers": [
            {"tick": True, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "onset"}]}),
        "negative-tick": json.dumps({"markers": [
            {"tick": -1, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "onset"}]}),
        "bad-margin": json.dumps({"markers": [
            {"tick": 1, "contenders": ["loneliness", "hunger"],
             "margin": "small", "run": "onset"}]}),
        "nan-margin": '{"markers": [{"tick": 1, "contenders": '
                      '["loneliness", "hunger"], "margin": NaN, '
                      '"run": "onset"}]}',
        "unknown-run": json.dumps({"markers": [
            {"tick": 1, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "sideways"}]}),
        "missing-contenders": json.dumps({"markers": [
            {"tick": 1, "margin": 0.01, "run": "onset"}]}),
        "empty-contenders": json.dumps({"markers": [
            {"tick": 1, "contenders": [], "margin": 0.01,
             "run": "onset"}]}),
    }
    for name, text in bad.items():
        cli.AMBIVALENCE.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="malformed ambivalence"):
            _rep(subject)
    # An offset marker carries no margin field and must not raise.
    _write_ambivalence(cli.AMBIVALENCE, {"markers": [
        {"tick": 5, "event": "message",
         "contenders": ["loneliness", "hunger"],
         "channels": ["need", "need"], "run": "offset",
         "reason": "clear", "onset_tick": 1, "offset_tick": 5,
         "last_tick": 4, "margin_min": 0.0031, "margin_max": 0.11}],
        "open_run": None})
    rep = _rep(subject)
    assert rep["onsets_in_window"] == 0, rep


# -- fitness 13: conduct window cap -------------------------------------------------

def test_conduct_window_holds_last_100_rows():
    """A 150-row log windows to its last 100 rows only: rows 1-50
    fall out, so loneliness (seek_contact in rows 1-50) reports 0/100
    and curiosity (explore in rows 51-150) reports 100/100."""
    subject = _init_store()
    with subject._transaction():
        subject.engine.state.tick = 150
    rows = ([[t, "seek_contact"] for t in range(1, 51)]
            + [[t, "explore"] for t in range(51, 151)])
    _write_followthrough(cli.FOLLOWTHROUGH, rows)
    rep = _rep(subject)
    assert rep["window"] == 100, rep
    assert rep["window_first_tick"] == 51, rep
    assert rep["window_last_tick"] == 150, rep
    lonely = _row(rep, "loneliness")
    assert lonely["conduct_count"] == 0, lonely
    assert lonely["conduct_share"] == 0.0, lonely
    assert lonely["last_tick"] is None, lonely
    curious = _row(rep, "curiosity")
    assert curious["conduct_count"] == 100, curious
    assert curious["conduct_share"] == 1.0, curious
    assert curious["last_tick"] == 150, curious


# -- CLI surface ---------------------------------------------------------------------

def test_help_lists_motivation(capsys):
    """`mind --help` lists the motivation command."""
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "motivation" in capsys.readouterr().out


def test_no_shadowing_cmd_motivation():
    """Exactly one cmd_motivation definition; exactly one argparse
    registration (regression genome: shadowing definitions)."""
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_motivation(") == 1
    assert src.count('add_parser("motivation"') == 1


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"{len(tests)} tests passed.")


if __name__ == "__main__":
    main()
