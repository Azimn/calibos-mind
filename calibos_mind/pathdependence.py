"""Path-dependence report — the Article 28 (Lack of path dependence)
matched-totals order-swap probe plus live sequence-sensitive state,
in one read-only command (2026-12-26).

Article 28 rejects an information-volume criterion: the diagnostic
is explicitly predicted sequence-sensitive consequences — matched
totals, different sequences, outcome predicted to depend on order.
Record volume and the grown/authored salience share R therefore
cannot answer the article, and this report labels them as what
they are (accumulation / salience share), never as sequence
evidence. It installs no quirk, grudge, bias, or formative
weighting as theater; it builds only the missing probe and makes
the live sequence-sensitive state inspectable in one place.

Report contents:

1. Live section (read-only; existing readers/validators reused,
   never forked — development.py for tick/records/R/formed
   habits/learned preferences/narrative claims, which itself
   reuses learning.py's whole-writer-shape validators and
   motivation.py's at-floor rule; decisions.py for bypass traces;
   relationships.py for familiarity):
   - tick, records grown/authored, R (undefined, never a quiet
     zero, when every record ties or there are none);
   - formed habits: name, strength, last-used (the never-used
     sentinel -10000 rendered "never used");
   - bypass traces total + in the last 100 ticks (decisions.py's
     window), absent sidecar distinguished from present-empty;
   - learned preferences: count, max ``updated_tick``, ticks
     since (undefined named-none when there are none);
   - narrative claims: count, at-floor count, max
     ``updated_tick`` (claim/preference text is never rendered
     and never carried in the report dict);
   - relationships: count, distinct familiarity value count +
     the values themselves, so an identical-template trajectory
     absence is visible, not hidden. Person names are not
     rendered; only the familiarity distribution is read.
2. Synthetic matched-totals order-swap probe (mechanism-level,
   labelled as such; never touches the live store or sidecars;
   all tracker state under a fresh tempfile directory, removed
   on exit, including on error):
   - Two sequences with the SAME multiset of observations —
     (trigger, action, dominant_need, need-delta) tuples —
     fed to the real ``HabitFormationTracker.observe_tick``
     (habits.py), differing only in order. Tick stamps are the
     sequence positions 0..4 in both runs: swapping the order
     is precisely what changes which observation lands on which
     tick, so tick is the slot, not part of the matched event.
     Sequence A ("co-fires first"): FORMATION_COFIRES (3)
     co-fires of (loneliness, seek_contact), then 2 ticks where
     loneliness drives but approach is chosen instead.
     Sequence B ("different action first"): the same 2
     different-action ticks first, then the same 3 co-fires.
     Every tick carries dominant_need=loneliness and
     need_deltas={"loneliness": -0.01} (mean co-fire delta
     <= 0, so formation is not blocked by the delta rule).
   - Predicted divergence, stated from the formation/decay
     rules BEFORE running (habits.py): a habit crystallizes at
     CRYSTALLIZE_STRENGTH (0.45) on the 3rd co-fire within the
     window; disuse decay (DECAY_STEP 0.05) applies only to a
     habit that already exists when its trigger drives a
     different action. So A must end at 0.45 - 2*0.05 = 0.35
     (formed, then decayed twice) and B at 0.45 (the
     different-action ticks precede formation and decay
     nothing; formation lands on the final tick). Predicted
     divergence A-B = -0.10. Silence decay cannot interfere:
     5 ticks is far inside SILENCE_WINDOW_TICKS (100).
   - A same-order control (sequence A fed twice to two fresh
     trackers) must produce identical final state — the
     determinism check, in-report and in tests.
   - If the predicted divergence does NOT occur, the report
     says so plainly as the finding; the probe is never tuned
     until it passes.
3. Explicit gap lines, always printed (including a fresh
   store): no live twin / no order-swap of the live history
   has been run; the mechanism probe is not a person-level
   path-dependence claim; record volume/R is not sequence
   evidence; relationships carry no differentiated trajectory
   when familiarity values are identical across more than one
   relationship (wording tracks the measured count and distinct
   count; zero or one relationship is named as no trajectory
   defined/comparable, never as template agreement);
   early-experience interpretation
   shift is untested.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections, read-only violations):

- Malformed live payload/sidecars — missing sections, wrong
  types, bool-as-int, non-finite anywhere relevant (including
  unread extra fields in the counterfactual sidecar), duplicate
  JSON keys, future ticks (record/preference/claim/habit/
  relationship/bypass/salience) — raise ValueError before any
  report line; the CLI pre-validates the raw payload (mode=ro,
  duplicate keys and non-finite constants rejected at parse),
  the salience sidecar, and the counterfactual sidecar BEFORE
  constructing the subject (development.py pattern), so loader
  defaults never print as measured zeros and the CLI prints
  zero stdout. Bypass-trace validation itself is decisions.py's
  reader, reused; this module adds only the duplicate-key /
  non-finite-tree pre-parse decisions.py does not do and the
  future-tick refusal (a trace stamped after the store tick is
  writer-impossible; decisions.py would count it in the total
  while excluding it from the window).
- Absent vs present-empty is defined for both sidecars and
  nothing is minted; a fresh store reports defined empty state
  with the probe and gap lines still printed.
- Read-only: the live payload and every live sidecar are
  byte-identical after the command (subject construction's
  payload-row rewrite is the known CLI-construction genome
  item, scoped to payload content), no file is created or
  modified under the live tree, probe state lives only under
  the tempfile directory and is removed, and no ``.tmp``
  shadow is left anywhere. This module owns no sidecar.
- Dream isolation: dream ticks never call ``observe_tick`` and
  freeze tick/conduct, so the sequence-sensitive live lines
  (habits, bypass, preferences, claims, relationships) and
  the constant synthetic probe are unchanged across a dream
  tick; a dream-minted record, if any, moves only the record
  counts, which track the store exactly.
- Determinism: identical store -> byte-identical text (habits
  sorted by development.py, familiarity values sorted, floats
  in fixed form, probe constant, no clock).

It is a reporter plus a mechanism probe, not a claim: a formed
habit's strength depending on observation order shows the
mechanism is sequence-sensitive; it does not show that this
person's history constrained their conduct in the Article 28
sense, and the gap lines say so every time.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .decisions import decisions_report
from .development import (
    development_report,
    validate_raw_payload as _development_validate_raw_payload,
    validate_salience_sidecar,
)
from .habits import (
    CRYSTALLIZE_STRENGTH,
    DECAY_STEP,
    FORMATION_COFIRES,
    HabitFormationTracker,
)
from .learning import _one_line
from .relationships import relationships_report

# -- the order-swap probe (constants, so the prediction is stated
#    in code before any run; see module docstring for the hand
#    derivation from habits.py's formation/decay rules) ----------

PROBE_TRIGGER = "loneliness"
PROBE_ACTION = "seek_contact"
PROBE_DIFFERENT_ACTION = "approach"
PROBE_DOMINANT_NEED = "loneliness"
PROBE_NEED_DELTA = -0.01
PROBE_DIFFERENT_ACTION_TICKS = 2
PROBE_HABIT_KEY = f"formed:{PROBE_TRIGGER}:{PROBE_ACTION}"

# One observation: (trigger, action, dominant_need, need_delta).
# Tick stamps are sequence positions, assigned at feed time.
_COFIRE = (PROBE_TRIGGER, PROBE_ACTION, PROBE_DOMINANT_NEED,
           PROBE_NEED_DELTA)
_DIFFERENT = (PROBE_TRIGGER, PROBE_DIFFERENT_ACTION,
              PROBE_DOMINANT_NEED, PROBE_NEED_DELTA)
SEQUENCE_A = tuple([_COFIRE] * FORMATION_COFIRES
                   + [_DIFFERENT] * PROBE_DIFFERENT_ACTION_TICKS)
SEQUENCE_B = tuple([_DIFFERENT] * PROBE_DIFFERENT_ACTION_TICKS
                   + [_COFIRE] * FORMATION_COFIRES)

# Predicted final strengths, derived before running: A forms at
# CRYSTALLIZE_STRENGTH then takes one DECAY_STEP per subsequent
# different-action tick; B's different-action ticks precede
# formation and decay nothing, so B ends at crystallize strength.
PREDICTED_A_STRENGTH = round(
    CRYSTALLIZE_STRENGTH
    - DECAY_STEP * PROBE_DIFFERENT_ACTION_TICKS, 6)
PREDICTED_B_STRENGTH = round(CRYSTALLIZE_STRENGTH, 6)
PREDICTED_DIVERGENCE = round(
    PREDICTED_A_STRENGTH - PREDICTED_B_STRENGTH, 6)


def _run_sequence(sequence, path: Path) -> dict:
    """Feed one sequence to a fresh real tracker at ``path``
    (inside the probe tempfile dir), save it there, and return
    the final formed-habit state as {key: strength}."""
    tracker = HabitFormationTracker(path)
    for tick, (trigger, action, dominant, delta) in enumerate(
            sequence):
        tracker.observe_tick(
            tick=tick, trigger=trigger, action=action,
            dominant_need=dominant,
            need_deltas={dominant: delta})
    tracker.save()
    return {key: float(meta["strength"])
            for key, meta in sorted(tracker.data["formed"].items())}


def run_order_swap_probe() -> dict:
    """The matched-totals order-swap probe, mechanism-level.

    All tracker state lives under one fresh TemporaryDirectory,
    removed on exit (including on error); the live store and
    sidecars are never touched. Returns both sequences, the
    matched-multiset check, predicted vs actual final formed
    state, the divergence, and the same-order control result.
    """
    with TemporaryDirectory(
            prefix="calibos-pathdependence-probe-") as tmp:
        root = Path(tmp)
        final_a = _run_sequence(SEQUENCE_A, root / "a.json")
        final_b = _run_sequence(SEQUENCE_B, root / "b.json")
        control_a = _run_sequence(SEQUENCE_A, root / "control.json")
    strength_a = final_a.get(PROBE_HABIT_KEY)
    strength_b = final_b.get(PROBE_HABIT_KEY)
    divergence = (round(strength_a - strength_b, 6)
                  if strength_a is not None
                  and strength_b is not None else None)
    return {
        "trigger": PROBE_TRIGGER,
        "action": PROBE_ACTION,
        "different_action": PROBE_DIFFERENT_ACTION,
        "habit_key": PROBE_HABIT_KEY,
        "sequence_a": [list(obs) for obs in SEQUENCE_A],
        "sequence_b": [list(obs) for obs in SEQUENCE_B],
        "matched_multiset": Counter(SEQUENCE_A) == Counter(SEQUENCE_B),
        "predicted_a_strength": PREDICTED_A_STRENGTH,
        "predicted_b_strength": PREDICTED_B_STRENGTH,
        "predicted_divergence": PREDICTED_DIVERGENCE,
        "final_a": final_a,
        "final_b": final_b,
        "strength_a": strength_a,
        "strength_b": strength_b,
        "divergence": divergence,
        "divergence_as_predicted": (
            strength_a == PREDICTED_A_STRENGTH
            and strength_b == PREDICTED_B_STRENGTH
            and divergence == PREDICTED_DIVERGENCE),
        "control_identical": control_a == final_a,
    }


# -- counterfactual sidecar pre-validation ------------------------

def _reject_non_finite_counterfactual_tree(root, path) -> None:
    """Reject any non-finite float or absurd integer anywhere in
    the counterfactual sidecar tree, including extra fields
    decisions.py does not read (spec: non-finite anywhere
    relevant is malformed, never silently ignored). Iterative,
    so a deeply nested tree cannot leak RecursionError."""
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack.extend(node.keys())
            stack.extend(node.values())
        elif isinstance(node, (list, tuple)):
            stack.extend(node)
        elif isinstance(node, float):
            if not math.isfinite(node):
                raise ValueError(
                    f"malformed counterfactual sidecar at {path}: "
                    f"non-finite value")
        elif isinstance(node, int) and not isinstance(node, bool):
            if node.bit_length() > 63:
                raise ValueError(
                    f"malformed counterfactual sidecar at {path}: "
                    f"integer out of writer range")


def _validate_counterfactual_sidecar(path) -> None:
    """Duplicate-key / non-finite pre-parse of a present
    counterfactual sidecar; absent (or None path) is defined.

    decisions.py's reader validates every trace field but parses
    with plain json.loads, so duplicate keys would silently
    last-win and a non-finite extra field would be ignored.
    This pre-parse refuses both before decisions_report counts
    anything; trace-shape validation stays decisions.py's.
    Read-only; writes nothing, mints nothing.
    """
    if path is None:
        return
    path = Path(path)
    if not path.exists():
        return

    def _no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_no_constants)
    except (ValueError, OSError, RecursionError) as exc:
        raise ValueError(
            f"malformed counterfactual sidecar at {path}: {exc}"
        ) from exc
    _reject_non_finite_counterfactual_tree(data, path)


def _bypass_counts(tick: int, counterfactual_path) -> dict:
    """Bypass total + last-100 count via decisions.py's reader,
    with the future-tick refusal added: a trace stamped after
    the store tick is writer-impossible (the writer stamps the
    tick it fires on), so it is malformed, never counted in the
    total while silently excluded from the window."""
    _validate_counterfactual_sidecar(counterfactual_path)
    rep = decisions_report(
        tick, counterfactual_path=counterfactual_path,
        ambivalence_path=None)
    recent = rep["most_recent"]
    if recent is not None and recent["tick"] > tick:
        raise ValueError(
            f"malformed counterfactual sidecar at "
            f"{counterfactual_path}: bypass trace tick "
            f"{recent['tick']} is in the future (store tick "
            f"{tick}) — the writer stamps the tick it fires on")
    return {
        "present": rep["counterfactual_present"],
        "total": rep["total_traces"],
        "in_window": rep["traces_in_window"],
        "window": rep["window"],
    }


def _validate_relationship_keys(state) -> None:
    """Relationship keys must be strings (person ids), checked
    before delegating to relationships.py: its ``sorted(rels)``
    would leak a TypeError on mixed-type keys (e.g. an int key
    beside a string key) instead of the ValueError every other
    malformed input raises. Scoped to this command. A missing
    or non-dict engine/relationships section is left for the
    existing validators to refuse with their own ValueError."""
    if not isinstance(state, dict):
        return
    engine = state.get("engine")
    if not isinstance(engine, dict):
        return
    rels = engine.get("relationships")
    if not isinstance(rels, dict):
        return
    for key in rels:
        if not isinstance(key, str):
            raise ValueError(
                f"malformed store: relationship keys must be "
                f"strings (person ids), got "
                f"{type(key).__name__}")


# -- raw-payload pre-validation (CLI, before subject construction)

def validate_raw_payload(payload, *, counterfactual_path=None,
                         salience_path=None) -> int:
    """Raise ValueError on any malformed pathdependence input in
    the raw persisted payload or its sidecars; else return the
    validated tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (development.py pattern): the engine loader
    silently rebuilds missing/falsy sections as empty and
    defaults missing fields, the salience tracker loader
    silently defaults a corrupt sidecar to empty, and
    decisions.py would count a future bypass trace — each
    would print measured numbers over corrupted state. Scoped
    to this command; loader behavior elsewhere is unchanged.
    Read-only; builds no report, mints nothing.
    """
    _development_validate_raw_payload(payload)
    tick = payload["engine"]["tick"]
    # relationships.py's validator on the raw section: a missing
    # relationships section, bool/non-finite familiarity, or a
    # future last_contact_tick is malformed before construction,
    # never loader-defaulted into a measured zero. Non-string
    # keys are refused first (see _validate_relationship_keys).
    _validate_relationship_keys(payload)
    relationships_report(payload)
    if salience_path is not None:
        validate_salience_sidecar(salience_path, tick)
    _bypass_counts(tick, counterfactual_path)
    return tick


# -- the report ----------------------------------------------------

def pathdependence_report(state: dict, tracker, *,
                          counterfactual_path=None) -> dict:
    """Live sequence-sensitive state plus the order-swap probe.

    Pure read of one inspect() snapshot plus the salience
    tracker (for R) and the counterfactual sidecar; the probe
    runs only after every live input has validated, so a
    malformed store raises ValueError before any report line
    and before any probe state exists. Claim/preference text
    and relationship person names are not carried in the dict.
    Undefined values are None, never quiet zeros: R when every
    record ties (or there are none), learned-preference/claim
    max/since when there are none, a habit's last_used_tick
    when it has never been used.
    """
    # development.py first: it validates the whole payload tree
    # (non-finite/absurd values anywhere) and reuses learning.py's
    # habit/preference/claim validators, so relationships.py's
    # familiarity check below never sees a value its own
    # math.isfinite would overflow on.
    dev = development_report(state, tracker)
    tick = dev["tick"]
    _validate_relationship_keys(state)
    rels = relationships_report(state)
    if rels["tick"] != tick:
        raise ValueError(
            f"malformed store: relationships tick {rels['tick']} "
            f"disagrees with store tick {tick}")
    # Exact set semantics (causality.py precedent): no float()
    # conversion, which would collapse distinct large ints
    # (2**60 vs 2**60+1) into one value and falsely claim
    # identical template values. Numerically equal int/float
    # (1 vs 1.0, -0.0 vs 0.0) still collapses by equality.
    familiarity_values = sorted(
        {row["familiarity"] for row in rels["rows"]})
    bypass = _bypass_counts(tick, counterfactual_path)
    prefs = dev["preferences"]
    claims = dev["claims"]
    probe = run_order_swap_probe()
    return {
        "tick": tick,
        "total_records": dev["total_records"],
        "grown": dev["grown"],
        "authored": dev["authored"],
        "R": dev["R"],
        "formed_habits": dev["habits"]["formed"],
        "formed_habit_count": dev["habits"]["formed_count"],
        "bypass": bypass,
        "learned_preferences": {
            "count": prefs["learned"],
            "max_updated_tick": prefs["learned_max_updated_tick"],
            "ticks_since_most_recent":
                prefs["learned_ticks_since_most_recent"],
        },
        "narrative_claims": {
            "count": claims["count"],
            "at_floor": claims["at_floor"],
            "max_updated_tick": claims["max_updated_tick"],
            "ticks_since_most_recent":
                claims["ticks_since_most_recent"],
        },
        "relationships": {
            "count": rels["n_relationships"],
            "distinct_familiarity_count": len(familiarity_values),
            "familiarity_values": familiarity_values,
        },
        "probe": probe,
    }


def _fmt_strength(value) -> str:
    return "absent (no formed habit)" if value is None \
        else f"{value:.4f}"


def _sequence_text(sequence) -> str:
    """One probe sequence as trigger:action pairs in order."""
    return ", ".join(f"{obs[0]}:{obs[1]}" for obs in sequence)


def _gap_lines(rep: dict) -> list:
    """The always-printed gap lines; the relationships wording
    tracks the measured distinct-familiarity count."""
    rels = rep["relationships"]
    if rels["count"] == 0:
        trajectory = (
            "no relationships exist, so no relationship "
            "trajectory is defined (named-none, not a measured "
            "zero)")
    elif rels["count"] == 1:
        # Distinct count 1 at n=1 is trivially true and measures
        # no agreement between histories; claiming identical
        # template values here would overstate the evidence.
        trajectory = (
            f"a single relationship exists (familiarity "
            f"{rels['familiarity_values'][0]!r}), so no "
            f"differentiated trajectory is defined or "
            f"comparable — one value measures no agreement "
            f"between histories")
    elif rels["distinct_familiarity_count"] == 1:
        trajectory = (
            f"all {rels['count']} relationships carry the "
            f"identical familiarity value "
            f"{rels['familiarity_values'][0]!r}, so "
            f"relationships carry no differentiated trajectory "
            f"— identical template values, not histories that "
            f"happen to agree")
    else:
        trajectory = (
            f"familiarity takes "
            f"{rels['distinct_familiarity_count']} distinct "
            f"values across {rels['count']} relationships, but "
            f"only current values are stored — no "
            f"per-relationship trajectory history exists to "
            f"read")
    return [
        "  gaps (unmeasured, not passed):",
        "    - no live twin exists and no order-swap of the "
        "live history has been run — the live section is "
        "sequence-sensitive state, not a sequence experiment",
        "    - the synthetic probe is mechanism-level only "
        "(habit formation/decay); it is not a person-level "
        "path-dependence claim and does not show this history "
        "constrained conduct",
        "    - record volume and grown salience share R are "
        "accumulation, not sequence evidence — matched totals "
        "with different order is the Article 28 diagnostic, "
        "and volume cannot answer it",
        f"    - {trajectory}",
        "    - early-experience interpretation shift is "
        "untested — whether early records change how later "
        "ones are interpreted has no instrument here",
    ]


def format_pathdependence_report(rep: dict) -> str:
    """The report as deterministic text: identical store ->
    byte-identical text. Stored habit keys are quoted and
    escaped so an embedded newline cannot forge a line;
    claim/preference text and person names never appear."""
    lines = [
        f"pathdependence (tick {rep['tick']}, "
        f"{rep['total_records']} records) — read-only",
        "  scope (Article 28): matched totals, different "
        "sequences, outcome predicted to depend on order; "
        "record volume/R is accumulation, not sequence evidence",
        "  live sequence-sensitive state:",
    ]
    if rep["R"] is None:
        lines.append(
            f"    records: {rep['grown']} grown, "
            f"{rep['authored']} authored, "
            f"{rep['total_records']} total; grown salience "
            f"share R: undefined — all records tie at equal "
            f"salience (or there are none)")
    else:
        lines.append(
            f"    records: {rep['grown']} grown, "
            f"{rep['authored']} authored, "
            f"{rep['total_records']} total; grown salience "
            f"share R = {rep['R']:.3f}")
    if rep["formed_habit_count"] == 0:
        lines.append("    formed habits: none — 0 total")
    else:
        lines.append(
            f"    formed habits: {rep['formed_habit_count']} "
            f"total")
        for row in rep["formed_habits"]:
            last = ("never used" if row["never_used"] else
                    f"last used tick {row['last_used_tick']}")
            lines.append(
                f'      "{_one_line(row["key"])}": strength '
                f"{row['strength']:.4f}, {last}")
    bypass = rep["bypass"]
    if not bypass["present"]:
        lines.append(
            "    bypass traces: none recorded — no "
            "counterfactual sidecar (absent, not present-empty)")
    elif bypass["total"] == 0:
        lines.append(
            "    bypass traces: 0 total, 0 in last "
            f"{bypass['window']} ticks (sidecar present, empty)")
    else:
        lines.append(
            f"    bypass traces: {bypass['total']} total, "
            f"{bypass['in_window']} in last {bypass['window']} "
            f"ticks")
    prefs = rep["learned_preferences"]
    if prefs["count"] == 0:
        lines.append(
            "    learned preferences: none — 0 total; max "
            "updated_tick undefined, ticks since most recent "
            "update undefined — no learned preferences")
    else:
        lines.append(
            f"    learned preferences: {prefs['count']} total, "
            f"max updated_tick {prefs['max_updated_tick']}, "
            f"{prefs['ticks_since_most_recent']} ticks since "
            f"most recent update")
    claims = rep["narrative_claims"]
    if claims["count"] == 0:
        lines.append(
            "    narrative claims: none — 0 total, 0 at floor; "
            "max updated_tick undefined, ticks since most "
            "recent update undefined — no narrative claims "
            "(counts/ticks only; claim text not shown)")
    else:
        lines.append(
            f"    narrative claims: {claims['count']} total, "
            f"{claims['at_floor']} at floor, max updated_tick "
            f"{claims['max_updated_tick']}, "
            f"{claims['ticks_since_most_recent']} ticks since "
            f"most recent update (counts/ticks only; claim "
            f"text not shown)")
    rels = rep["relationships"]
    if rels["count"] == 0:
        lines.append(
            "    relationships: none — 0 total; distinct "
            "familiarity values: 0 (none)")
    else:
        values = ", ".join(repr(v)
                            for v in rels["familiarity_values"])
        lines.append(
            f"    relationships: {rels['count']} total; "
            f"distinct familiarity values: "
            f"{rels['distinct_familiarity_count']} ({values})")
    probe = rep["probe"]
    lines.append(
        "  synthetic matched-totals order-swap probe "
        "(mechanism-level, real HabitFormationTracker on "
        "tempfile state, cleaned up; not a person-level claim):")
    lines.append(
        f"    matched multiset of (trigger, action, "
        f"dominant_need, need-delta) observations: "
        f"{'yes' if probe['matched_multiset'] else 'NO'}; "
        f"tick stamps are sequence positions 0–"
        f"{len(probe['sequence_a']) - 1} in both runs")
    lines.append(
        f"    sequence A (co-fires first): "
        f"{_sequence_text(probe['sequence_a'])}")
    lines.append(
        f"    sequence B (different action first): "
        f"{_sequence_text(probe['sequence_b'])}")
    lines.append(
        f"    predicted before running (decay applies only "
        f"after formation): A final "
        f"\"{_one_line(probe['habit_key'])}\" strength "
        f"{probe['predicted_a_strength']:.4f}, B "
        f"{probe['predicted_b_strength']:.4f}, divergence "
        f"A-B {probe['predicted_divergence']:+.4f}")
    lines.append(
        f"    actual: A strength "
        f"{_fmt_strength(probe['strength_a'])}, B strength "
        f"{_fmt_strength(probe['strength_b'])}, divergence "
        f"A-B "
        + ("undefined — habit absent in at least one run"
           if probe["divergence"] is None
           else f"{probe['divergence']:+.4f}"))
    if probe["divergence_as_predicted"]:
        lines.append(
            "    verdict: predicted divergence occurred — "
            "the habit-formation mechanism is "
            "sequence-sensitive at matched totals")
    else:
        lines.append(
            "    verdict: predicted divergence did NOT occur "
            "as predicted — reported plainly as the finding; "
            "the probe is not tuned until it passes")
    lines.append(
        f"    same-order control (sequence A twice): "
        f"{'identical final state' if probe['control_identical'] else 'DIFFERENT final state — determinism failure'}")
    lines.extend(_gap_lines(rep))
    return "\n".join(lines) + "\n"
