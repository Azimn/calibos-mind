"""Learning report — the Article 15 (Learning) signals, in one
read-only command.

V4 Article 15 asks whether claimed learning predicts durable scoped
change, and insists that "memory-assisted improvement and parameter
change should be distinguished". The Dec 13 review found the learning
signals scattered across drift/goals/predictions/selfmodel, with
narrative claims frozen at the confidence floor and a 0-trace
prediction record invisible without hand-reading. This module builds
only the instrument — a read-only report aggregating the existing
signals — and installs no new learning mechanism: it changes no
selection, retrieval, salience, conduct, or update rule, and it
installs no bias, grudge, or quirk as theater. A count here is
bookkeeping, never evidence of felt learning, and the report says so.

Sections, with the Article 15 distinction as the headline:

1. Parameter-like change (durable dispositions altered by
   experience): formed habits (``formed:<trigger>:<action>`` keys in
   engine state, each with strength, the count at/above the 0.65
   bypass threshold, and the maximum strength), preferences (learned
   vs authored counts), and narrative claims (each claim's
   confidence, staleness ``tick - updated_tick``, and at-floor flag
   under motivation.py's floor rule, imported as ``is_at_floor`` —
   within 0.001 of 0.5, so 0.501 is at floor and 0.5011 is not; a
   floor claim is labelled uninformative, never presented as
   informative learning).
2. Memory-assisted change: grown vs authored record counts and the
   grown salience share R (the existing drift computation, reused
   via ``drift.drift_report`` — R is undefined, never a quiet zero,
   when every record ties), and expectation outcomes (confirmed /
   violated / expired / pending counts from continuity state).
3. Prediction-error learning: prediction-carrying events,
   suprathreshold traces, the trace rate over the last 100
   prediction-carrying events, and the aggregate error
   distribution since aggregate start (aggregate-count events,
   never lifetime; mean/max undefined at aggregate count 0), from
   the prediction-errors sidecar. A legacy sidecar without the
   aggregate loads at count 0; a malformed aggregate raises
   ValueError before any report line.
   The sidecar is read directly with the same validation discipline
   as decisions.py, deliberately NOT through
   ``PredictionErrorTracker``: that loader silently truncates to its
   cap, accepts negative ticks/ordinals, and can leak
   OverflowError/RecursionError on hostile input — each would
   quietly undercount or crash instead of failing loud. The window
   arithmetic mirrors ``PredictionErrorTracker.report`` (traces
   whose prediction-event ordinal ``n`` falls in the last
   ``min(100, total)`` events; rate undefined when no
   prediction-carrying event has been observed, never a quiet zero;
   zero traces over observed events is a real 0 rate).

It is a reporter, not a claim: it never presents a number it did not
measure, and it never writes anything. It owns no sidecar and no
state of its own, so the regression genome's atomic-save-shadow rule
is satisfied vacuously — there is no ``.tmp`` file because there is
no write at all. Determinism: identical store + sidecar ->
byte-identical text (habits and claims sorted by key, floats in
fixed form, no clock).

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections):

- A missing ``workspace``/``records``, ``engine`` (or its ``tick`` /
  ``habits`` / ``preferences`` / ``narrative`` sections), or
  ``continuity``/``expectations`` section raises ValueError before
  any report line — the engine always writes them, so their absence
  is a malformed store, never a quiet zero. Only genuinely empty
  maps/lists report defined zeros, labelled as such.
- A malformed entry in anything the report reads — a non-object
  habit/preference/claim/expectation/record, a wrong-typed or
  non-finite habit strength or claim confidence, a preference whose
  ``learned`` is not a bool, an expectation status the engine cannot
  produce, a formed-habit key that does not name its trigger/action
  — raises ValueError, never a skipped entry quietly undercounting
  the learning evidence and never a leaked KeyError/TypeError.
  Writer domains are validated at the same read points (critic
  round 1): a formed habit's strength must lie in habits.py's
  [REMOVAL_FLOOR, GROWTH_CAP] and its action must be a real Action;
  a claim's confidence in [0, 1], valence in [-1, 1], and
  ``updated_tick`` in [0, tick]; a serialized ``key`` field that
  disagrees with its map key (habit/preference/claim); duplicate
  record ids and record ticks after the store tick.
- The prediction-errors sidecar: a missing file is defined empty
  output naming the absent sidecar, never a crash and never a
  minted sidecar; a present-but-empty sidecar reports measured
  zeros, distinct from absent. A malformed sidecar (unparseable
  JSON — including nesting deep enough to exhaust the parser's
  recursion — a non-object top level, a missing ``records`` or
  ``prediction_carrying_events`` section, wrong types, non-finite
  values, a negative tick, a duplicate or out-of-range prediction
  ordinal) raises ValueError before any report line. So does a
  record outside the writer's domain: ``expected``/``actual``
  outside the valence range [-1, 1], an ``error`` below the trace
  THRESHOLD (observe() mints no such trace) or inconsistent with
  ``|actual - expected|`` beyond the exact 4dp-rounding bound (1.5e-4), a non-4dp value, an extra field, more than the 128 retained traces, or records out of oldest-first (n/tick) order, or a
  trace tick after the store tick. The trace total is labelled
  recorded/retained with the PREDICTION_ERROR_CAP, never presented
  as a lifetime count (decisions.py footer precedent).
- A string field carrying an embedded line boundary is NOT
  rejected: the report dict keeps values verbatim and the text layer
  escapes them injectively (decisions.py ``_one_line`` discipline),
  so one item stays one line and the text always encodes as UTF-8.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from digital_subject.models import Action

from .drift import drift_report
from .goals import EXPECTATION_STATUSES
from .habits import GROWTH_CAP, REMOVAL_FLOOR
from .motivation import HABIT_FIRE_STRENGTH, is_at_floor
from .prediction_errors import (
    PREDICTION_ERROR_CAP,
    RATE_WINDOW,
    THRESHOLD,
    _is_writer_int,
    aggregate_report,
    empty_aggregate,
    format_aggregate_lines,
    loads_sidecar_json,
    validate_aggregate,
)

# The bypass threshold: a formed habit at/above this can bypass
# deliberation (the frozen engine's habit-fire threshold, imported
# from motivation.py so the two reports cannot drift apart).
BYPASS_THRESHOLD = HABIT_FIRE_STRENGTH

# Namespace for formed habits; authored habits are not learning
# evidence and are never counted here.
FORMED_PREFIX = "formed:"


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # A JSON integer with hundreds of digits is finite as an int
        # but has no float value: malformed, not a leak.
        return False


def _safe_repr(value) -> str:
    """``repr`` for malformed-input messages that cannot itself leak:
    a deeply nested entry's repr recurses, and a many-thousand-digit
    integer's repr hits the int-to-string digit limit — both would
    replace the malformed-input ValueError with the wrong error."""
    try:
        text = repr(value)
    except (RecursionError, ValueError):
        return f"<{type(value).__name__}>"
    if len(text) > 200:
        return text[:197] + "..."
    return text


def _require_section(state, *keys):
    """``state[keys...]`` or ValueError — a missing section is a
    malformed store, never a quiet zero (silent-zero genome item)."""
    node = state
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            raise ValueError(
                f"malformed store: missing {'/'.join(keys)} section — "
                f"the engine always writes it, so a missing section "
                f"is corruption, not an empty store")
        node = node[key]
    return node


def _require_map(state, *keys) -> dict:
    node = _require_section(state, *keys)
    if not isinstance(node, dict):
        raise ValueError(
            f"malformed store: {'/'.join(keys)} is not an object "
            f"(got {type(node).__name__})")
    return node


def _validate_records(records, tick: int) -> None:
    """Every field the drift computation reads off a record, checked
    before it runs — a malformed record fails loud with ValueError,
    never a KeyError/TypeError leaked from inside drift."""
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__})")
    seen_ids = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError(
                f"malformed store: record {_safe_repr(record)} is "
                f"not an object")
        rid = record.get("id")
        if not isinstance(rid, str) or not rid:
            raise ValueError(
                f"malformed store: record has no non-empty string "
                f"'id' (got {_safe_repr(rid)})")
        if rid in seen_ids:
            raise ValueError(
                f"malformed store: duplicate record id {rid!r} — "
                f"record ids are unique in the workspace, so a "
                f"duplicate would double-count grown/authored and R")
        seen_ids.add(rid)
        record_tick = record.get("tick")
        if not _is_int(record_tick) or record_tick < 0:
            raise ValueError(
                f"malformed store: record {rid!r} has no "
                f"non-negative integer 'tick' "
                f"(got {_safe_repr(record_tick)})")
        if record_tick > tick:
            raise ValueError(
                f"malformed store: record {rid!r} tick "
                f"{record_tick} is after the store tick {tick} — "
                f"a record cannot be created in the future")
        generated_by = record.get("generated_by")
        if generated_by is not None:
            # Missing/None is the legacy grown stamp and stays grown;
            # a present stamp must be a real one. In particular a
            # near-miss of the authored stamp ("Cartridge", padded,
            # empty) is no writer's stamp: counting it grown would
            # silently move R, so it fails loud instead.
            if (not isinstance(generated_by, str)
                    or not generated_by.strip()
                    or (generated_by.strip().lower() == "cartridge"
                        and generated_by != "cartridge")):
                raise ValueError(
                    f"malformed store: record {rid!r} has a "
                    f"malformed 'generated_by' "
                    f"(got {_safe_repr(generated_by)}) — the authored "
                    f"stamp is exactly 'cartridge' and no writer "
                    f"emits an empty or near-miss stamp")
        for field in ("concern_links", "expectation_links"):
            links = record.get(field)
            if links is None:
                continue
            if (not isinstance(links, (list, tuple))
                    or not all(isinstance(k, str) and k for k in links)
                    or len(set(links)) != len(links)):
                raise ValueError(
                    f"malformed store: record {rid!r} has a malformed "
                    f"{field!r} (got {_safe_repr(links)}) — links are "
                    f"non-empty strings, each at most once")


def _validate_drift_inputs(state) -> None:
    """The sections ``drift_report``'s open-link computation reads
    (engine concerns/unresolved, continuity commitments), checked so
    a malformed shape fails loud here instead of leaking a TypeError
    from inside the shared helper. Absent sections are the helper's
    documented tolerance (a missed boost is the safe direction);
    present-but-malformed sections are corruption."""
    engine = state["engine"]
    concerns = engine.get("concerns")
    if concerns is not None:
        if not isinstance(concerns, dict):
            raise ValueError(
                "malformed store: engine/concerns is not an object")
        for key, concern in concerns.items():
            if not isinstance(key, str):
                raise ValueError(
                    f"malformed store: engine/concerns key "
                    f"{_safe_repr(key)} is not a string")
            if concern is None:
                continue
            if not isinstance(concern, dict):
                raise ValueError(
                    f"malformed store: concern {key!r} is not an "
                    f"object")
            for field in ("key", "description"):
                value = concern.get(field)
                if value is not None and not isinstance(value, str):
                    raise ValueError(
                        f"malformed store: concern {key!r} has a "
                        f"non-string {field!r} (got {_safe_repr(value)})")
    unresolved = engine.get("unresolved")
    if unresolved is not None:
        if (not isinstance(unresolved, (list, tuple))
                or not all(isinstance(d, str) for d in unresolved)):
            raise ValueError(
                "malformed store: engine/unresolved is not a list "
                "of strings")
    commitments = state["continuity"].get("commitments")
    if commitments is not None:
        if not isinstance(commitments, dict):
            raise ValueError(
                "malformed store: continuity/commitments is not an "
                "object")
        for cid, commitment in commitments.items():
            if not isinstance(cid, str):
                raise ValueError(
                    f"malformed store: continuity/commitments key "
                    f"{_safe_repr(cid)} is not a string")
            if commitment is not None and not isinstance(commitment, dict):
                raise ValueError(
                    f"malformed store: commitment {cid!r} is not an "
                    f"object")


_LINE_BOUNDARIES = frozenset("\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029")


def _formed_habits(habits: dict, tick: int) -> list:
    """Validated formed habits, sorted by key.

    Every habit entry is validated over its whole writer shape
    (strength, trigger, action, cooldown, last_used_tick — a
    malformed field anywhere in engine state is corruption, not a
    habit to quietly skip); only ``formed:`` keys are learning
    evidence and counted. A formed key must name exactly its
    trigger/action, the habits.py strict-load rule. ``cooldown`` is
    a non-negative int; ``last_used_tick`` is the never-fired stamp
    -10000 or a tick in [0, tick] (the engine stamps the firing
    tick). A trigger is a need/pressure/concern key, never
    line-boundary-bearing channel text.
    """
    formed = []
    for key in habits:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: habit key {_safe_repr(key)} is "
                f"not a non-empty string")
        habit = habits[key]
        if not isinstance(habit, dict):
            raise ValueError(
                f"malformed store: habit {key!r} is not an object "
                f"(got {_safe_repr(habit)})")
        strength = habit.get("strength")
        if not _is_number(strength):
            raise ValueError(
                f"malformed store: habit {key!r} has no finite "
                f"numeric 'strength' (got {_safe_repr(strength)})")
        if habit.get("key") != key:
            raise ValueError(
                f"malformed store: habit {key!r} carries a "
                f"serialized 'key' {_safe_repr(habit.get('key'))} "
                f"that disagrees with its map key")
        trigger = habit.get("trigger")
        action = habit.get("action")
        if (not isinstance(trigger, str) or not trigger
                or any(c in _LINE_BOUNDARIES for c in trigger)
                or not isinstance(action, str) or not action):
            raise ValueError(
                f"malformed store: habit {key!r} has no non-empty "
                f"string 'trigger'/'action' (got "
                f"trigger={_safe_repr(trigger)}, "
                f"action={_safe_repr(action)})")
        try:
            Action(action)
        except ValueError:
            raise ValueError(
                f"malformed store: habit {key!r} action "
                f"{action!r} is not a real Action the engine can "
                f"fire (habits.py strict-load rule)") from None
        cooldown = habit.get("cooldown")
        if not _is_int(cooldown) or cooldown < 0:
            raise ValueError(
                f"malformed store: habit {key!r} 'cooldown' "
                f"{_safe_repr(cooldown)} is not a non-negative "
                f"integer")
        last_used = habit.get("last_used_tick")
        if (not _is_int(last_used)
                or not (last_used == -10_000
                        or 0 <= last_used <= tick)):
            raise ValueError(
                f"malformed store: habit {key!r} 'last_used_tick' "
                f"{_safe_repr(last_used)} is neither the "
                f"never-fired stamp -10000 nor a tick in [0, {tick}]")
        if not key.startswith(FORMED_PREFIX):
            continue
        if not (REMOVAL_FLOOR <= float(strength) <= GROWTH_CAP):
            raise ValueError(
                f"malformed store: formed habit {key!r} strength "
                f"{_safe_repr(strength)} outside the writer domain "
                f"[{REMOVAL_FLOOR}, {GROWTH_CAP}] (habits.py "
                f"REMOVAL_FLOOR/GROWTH_CAP) — above the cap is the "
                f"phantom-habit hazard, below the floor the habit "
                f"would have been removed")
        if key != f"{FORMED_PREFIX}{trigger}:{action}":
            raise ValueError(
                f"malformed store: formed habit key {key!r} does "
                f"not name its trigger/action "
                f"({FORMED_PREFIX}{trigger}:{action})")
        formed.append({
            "key": key,
            "trigger": trigger,
            "action": action,
            "strength": float(strength),
            "at_or_above_bypass": float(strength) >= BYPASS_THRESHOLD,
        })
    formed.sort(key=lambda row: row["key"])
    return formed


def _preference_counts(preferences: dict, tick: int) -> dict:
    """Learned vs authored preference counts, over the whole writer
    shape. ``learned`` must be a real bool — a missing or
    wrong-typed flag is malformed, never a quiet authored count.
    ``target``/``valence``/``confidence``/``updated_tick`` are
    required writer fields: valence in [-1, 1] (clamp_signed),
    confidence in [0, 1] (clamp), updated_tick an int in [0, tick].
    Key coherence: the engine mints learned preferences only as
    ``learned:<tag>`` with ``target=<tag>`` and learned=True, and
    authored (cartridge) preferences never carry the learned:
    namespace — a seed key claiming learned, a learned key
    targeting another tag, or a learned: key claiming authored is
    not writer-produced and would inflate/deflate the count. The
    one empty-target writer shape is the empty event tag:
    ``_learn_preference`` mints key ``learned:`` with ``target=""``
    and learned=True (cartridge loading rejects an empty authored
    target), so that exact coherent shape counts as learned; every
    other empty-target shape is malformed."""
    learned = authored = 0
    for key in preferences:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: preference key {_safe_repr(key)} "
                f"is not a non-empty string")
        pref = preferences[key]
        if not isinstance(pref, dict):
            raise ValueError(
                f"malformed store: preference {key!r} is not an "
                f"object (got {_safe_repr(pref)})")
        if pref.get("key") != key:
            raise ValueError(
                f"malformed store: preference {key!r} carries a "
                f"serialized 'key' {_safe_repr(pref.get('key'))} "
                f"that disagrees with its map key")
        for field in ("target", "valence", "confidence", "learned",
                      "updated_tick"):
            if field not in pref:
                raise ValueError(
                    f"malformed store: preference {key!r} is "
                    f"missing its {field!r} writer field")
        target = pref["target"]
        # Empty target is writer-possible only as the coherent
        # empty-tag learned shape (key "learned:", learned=True);
        # the flag/coherence checks below still run on it.
        empty_learned = (target == "" and key == "learned:"
                         and pref["learned"] is True)
        if not isinstance(target, str) or (not target
                                           and not empty_learned):
            raise ValueError(
                f"malformed store: preference {key!r} has no "
                f"non-empty string 'target' "
                f"(got {_safe_repr(target)})")
        valence = pref["valence"]
        if not _is_number(valence) or not (-1.0 <= float(valence) <= 1.0):
            raise ValueError(
                f"malformed store: preference {key!r} 'valence' "
                f"{_safe_repr(valence)} is not a finite number in "
                f"[-1, 1] — the writers clamp_signed valence")
        confidence = pref["confidence"]
        if (not _is_number(confidence)
                or not (0.0 <= float(confidence) <= 1.0)):
            raise ValueError(
                f"malformed store: preference {key!r} 'confidence' "
                f"{_safe_repr(confidence)} is not a finite number "
                f"in [0, 1] — the writers clamp confidence")
        updated_tick = pref["updated_tick"]
        if not _is_int(updated_tick) or not (0 <= updated_tick <= tick):
            raise ValueError(
                f"malformed store: preference {key!r} "
                f"'updated_tick' {_safe_repr(updated_tick)} is not "
                f"an integer in [0, {tick}]")
        flag = pref["learned"]
        if not isinstance(flag, bool):
            raise ValueError(
                f"malformed store: preference {key!r} has no bool "
                f"'learned' (got {_safe_repr(flag)})")
        if flag:
            if key != f"learned:{target}":
                raise ValueError(
                    f"malformed store: learned preference {key!r} "
                    f"does not name its target {target!r} — the "
                    f"engine mints learned:<tag> with target=<tag>")
            learned += 1
        else:
            if key.startswith("learned:"):
                raise ValueError(
                    f"malformed store: preference {key!r} carries "
                    f"the learned: namespace but learned=False — "
                    f"no writer produces that")
            authored += 1
    return {"learned": learned, "authored": authored}


def _narrative_claims(narrative: dict, tick: int) -> list:
    """Every narrative claim, validated at this single read point
    (motivation.py ``_parse_claim`` discipline, over all claims),
    sorted by key. Writers mint only ``pattern:<tag>`` keys with a
    non-empty proposition sentence and a non-empty
    ``evidence_memory_ids`` list of distinct memory ids."""
    claims = []
    for key in narrative:
        if (not isinstance(key, str)
                or not key.startswith("pattern:")
                or not key[len("pattern:"):]
                or any(c in _LINE_BOUNDARIES for c in key)):
            raise ValueError(
                f"malformed store: narrative claim key "
                f"{_safe_repr(key)} is not pattern:<tag> — the "
                f"writers mint no other claim key")
        claim = narrative[key]
        if not isinstance(claim, dict):
            raise ValueError(
                f"malformed store: narrative claim {key!r} is not "
                f"an object (got {_safe_repr(claim)})")
        if claim.get("key") != key:
            raise ValueError(
                f"malformed store: narrative claim {key!r} carries "
                f"a serialized 'key' {_safe_repr(claim.get('key'))} "
                f"that disagrees with its map key")
        for field in ("confidence", "updated_tick", "proposition",
                      "valence", "evidence_memory_ids"):
            if field not in claim:
                raise ValueError(
                    f"malformed store: narrative claim {key!r} is "
                    f"missing its {field!r} (got {_safe_repr(claim)})")
        confidence = claim["confidence"]
        if not _is_number(confidence):
            raise ValueError(
                f"malformed store: narrative claim {key!r} has no "
                f"finite numeric 'confidence' "
                f"(got {_safe_repr(confidence)})")
        if not (0.0 <= float(confidence) <= 1.0):
            raise ValueError(
                f"malformed store: narrative claim {key!r} "
                f"confidence {_safe_repr(confidence)} outside "
                f"[0, 1] — the writers clamp confidence, so an "
                f"out-of-range value is corrupt, never informative")
        updated_tick = claim["updated_tick"]
        if not _is_int(updated_tick) or not (0 <= updated_tick <= tick):
            raise ValueError(
                f"malformed store: narrative claim {key!r} "
                f"'updated_tick' {_safe_repr(updated_tick)} is not "
                f"an integer in [0, {tick}] — staleness cannot be "
                f"negative in writer-produced state")
        proposition = claim["proposition"]
        if not isinstance(proposition, str) or not proposition.strip():
            raise ValueError(
                f"malformed store: narrative claim {key!r} has no "
                f"non-empty string 'proposition' "
                f"(got {_safe_repr(proposition)})")
        valence = claim["valence"]
        if not _is_number(valence):
            raise ValueError(
                f"malformed store: narrative claim {key!r} has no "
                f"finite numeric 'valence' (got {_safe_repr(valence)})")
        if not (-1.0 <= float(valence) <= 1.0):
            raise ValueError(
                f"malformed store: narrative claim {key!r} valence "
                f"{_safe_repr(valence)} outside [-1, 1] — the "
                f"writers clamp_signed valence")
        evidence = claim["evidence_memory_ids"]
        if (not isinstance(evidence, (list, tuple)) or not evidence
                or not all(isinstance(m, str) and m for m in evidence)
                or len(set(evidence)) != len(evidence)):
            raise ValueError(
                f"malformed store: narrative claim {key!r} "
                f"'evidence_memory_ids' {_safe_repr(evidence)} is "
                f"not a non-empty list of distinct memory ids")
        claims.append({
            "key": key,
            "proposition": proposition,
            "confidence": float(confidence),
            "valence": float(valence),
            "updated_tick": updated_tick,
            "staleness": tick - updated_tick,
            "at_floor": is_at_floor(confidence),
        })
    claims.sort(key=lambda row: row["key"])
    return claims


def _expectation_counts(expectations: dict, tick: int) -> dict:
    """Expectation outcomes by status, over the whole writer shape.
    An unknown status is a loud failure, never a silently dropped
    bucket (goals.py discipline). Serialized ``id`` equals its map
    key; confidence is clamped [0, 1]; created_tick in [0, tick];
    due_tick None or a non-negative int; source_record_ids a list
    of distinct non-empty ids. Status coherence (continuity.py +
    inbox_expectations writers): pending carries outcome /
    prediction_error / resolved_tick all None; confirmed, violated
    and expired carry resolved_tick in [created_tick, tick] and a
    prediction_error coherent with confidence (confirmed:
    1-confidence; violated/expired: confidence); confirmed/violated
    carry an outcome string, expired leaves outcome None."""
    counts = {status: 0 for status in EXPECTATION_STATUSES}
    for key in expectations:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: expectation key {_safe_repr(key)} "
                f"is not a non-empty string")
        item = expectations[key]
        if not isinstance(item, dict):
            raise ValueError(
                f"malformed store: expectation {key!r} is not an "
                f"object (got {_safe_repr(item)})")
        for field in ("id", "proposition", "created_tick", "due_tick",
                      "confidence", "source_record_ids", "status",
                      "outcome", "prediction_error", "resolved_tick"):
            if field not in item:
                raise ValueError(
                    f"malformed store: expectation {key!r} is "
                    f"missing its {field!r} writer field")
        if item["id"] != key:
            raise ValueError(
                f"malformed store: expectation {key!r} carries a "
                f"serialized 'id' {_safe_repr(item['id'])} that "
                f"disagrees with its map key")
        proposition = item["proposition"]
        if not isinstance(proposition, str) or not proposition.strip():
            raise ValueError(
                f"malformed store: expectation {key!r} has no "
                f"non-empty string 'proposition' "
                f"(got {_safe_repr(proposition)})")
        created = item["created_tick"]
        if not _is_int(created) or not (0 <= created <= tick):
            raise ValueError(
                f"malformed store: expectation {key!r} "
                f"'created_tick' {_safe_repr(created)} is not an "
                f"integer in [0, {tick}]")
        due = item["due_tick"]
        if due is not None and (not _is_int(due) or due < 0):
            raise ValueError(
                f"malformed store: expectation {key!r} 'due_tick' "
                f"{_safe_repr(due)} is neither None nor a "
                f"non-negative integer")
        confidence = item["confidence"]
        if (not _is_number(confidence)
                or not (0.0 <= float(confidence) <= 1.0)):
            raise ValueError(
                f"malformed store: expectation {key!r} "
                f"'confidence' {_safe_repr(confidence)} is not a "
                f"finite number in [0, 1] — the writers clamp it")
        source_ids = item["source_record_ids"]
        if (not isinstance(source_ids, (list, tuple))
                or not all(isinstance(m, str) and m
                           for m in source_ids)
                or len(set(source_ids)) != len(source_ids)):
            raise ValueError(
                f"malformed store: expectation {key!r} "
                f"'source_record_ids' {_safe_repr(source_ids)} is "
                f"not a list of distinct non-empty ids")
        status = item["status"]
        if not isinstance(status, str) or status not in counts:
            raise ValueError(
                f"malformed store: expectation {key!r} has unknown "
                f"'status' {_safe_repr(status)}")
        outcome = item["outcome"]
        prediction_error = item["prediction_error"]
        resolved = item["resolved_tick"]
        if status == "pending":
            if (outcome is not None or prediction_error is not None
                    or resolved is not None):
                raise ValueError(
                    f"malformed store: pending expectation {key!r} "
                    f"carries outcome/prediction_error/resolved_tick "
                    f"— a pending expectation is unresolved")
        else:
            if not _is_int(resolved) or not (created <= resolved <= tick):
                raise ValueError(
                    f"malformed store: {status} expectation {key!r} "
                    f"'resolved_tick' {_safe_repr(resolved)} is not "
                    f"an integer in [created_tick, {tick}]")
            expected_error = (1.0 - float(confidence)
                              if status == "confirmed"
                              else float(confidence))
            if (not _is_number(prediction_error)
                    or not (0.0 <= float(prediction_error) <= 1.0)
                    or abs(float(prediction_error) - expected_error)
                    > 1e-9):
                raise ValueError(
                    f"malformed store: {status} expectation {key!r} "
                    f"'prediction_error' "
                    f"{_safe_repr(prediction_error)} is not the "
                    f"writer value {expected_error!r} coherent with "
                    f"confidence {_safe_repr(confidence)}")
            if status == "expired":
                if outcome is not None:
                    raise ValueError(
                        f"malformed store: expired expectation "
                        f"{key!r} carries an outcome "
                        f"{_safe_repr(outcome)} — expiry leaves it "
                        f"None")
            elif not isinstance(outcome, str) or not outcome.strip():
                raise ValueError(
                    f"malformed store: {status} expectation {key!r} "
                    f"has no non-empty string 'outcome' "
                    f"(got {_safe_repr(outcome)})")
        counts[status] += 1
    counts["total"] = sum(counts.values())
    return counts


def _read_prediction_errors(path, tick: int) -> dict:
    """Prediction-error counts from the sidecar, or the defined
    absent state. Read directly, never through the lenient tracker
    loader (see module docstring)."""
    absent = {
        "present": False,
        "prediction_carrying_events": 0,
        "traces": 0,
        "window": 0,
        "window_traces": 0,
        "window_rate": None,
        "aggregate": aggregate_report(empty_aggregate()),
    }
    if path is None:
        return absent
    path = Path(path)
    if not path.exists():
        return absent
    try:
        # Shared parse (prediction_errors.py): duplicate keys
        # reject rather than last-wins overriding an earlier
        # malformed value, and nesting deep enough to exhaust
        # the JSON parser is malformed input, not a leaked
        # RecursionError.
        data = loads_sidecar_json(path.read_text(encoding="utf-8"))
    except (ValueError, OSError, RecursionError) as exc:
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: "
            f"expected a JSON object, got {type(data).__name__}")
    for section in ("records", "prediction_carrying_events"):
        if section not in data:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"'{section}' section is missing — a present sidecar "
                f"without its section is malformed, not empty")
    # Exact writer shape, with the aggregate optional only for
    # legacy sidecars written before it existed (2026-12-19): a
    # legacy sidecar loads at aggregate count 0, its events never
    # claimed in the distribution. Any other top-level field is
    # malformed, as before.
    if set(data) not in ({"records", "prediction_carrying_events"},
                         {"records", "prediction_carrying_events",
                          "aggregate"}):
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: "
            f"unexpected top-level fields "
            f"{_safe_repr(sorted(set(data) - {'records', 'prediction_carrying_events', 'aggregate'}))} "
            f"— the writer emits exactly records + "
            f"prediction_carrying_events + aggregate (aggregate "
            f"absent only in legacy sidecars)")
    total = data["prediction_carrying_events"]
    # Writer bound (2**63 - 1) on the total too, shared with
    # the aggregate integers, the tracker loader, and
    # prospection's pre-scan: observe() refuses to cross it,
    # so a stored total past it has no writer.
    if not _is_writer_int(total):
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: "
            f"'prediction_carrying_events' is not a non-negative "
            f"integer in writer range (got {_safe_repr(total)})")
    raw = data["records"]
    if not isinstance(raw, list):
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: "
            f"'records' is not a list")
    if len(raw) > PREDICTION_ERROR_CAP:
        raise ValueError(
            f"malformed prediction-errors sidecar at {path}: "
            f"{len(raw)} records exceeds the retained cap "
            f"{PREDICTION_ERROR_CAP} — observe() keeps only the "
            f"last {PREDICTION_ERROR_CAP} traces")
    ordinals = []
    traces = []
    seen = set()
    prev_n = 0
    prev_tick = -1
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record {_safe_repr(entry)} is not an object")
        if set(entry) != {"tick", "key", "expected", "actual",
                          "error", "n"}:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record fields {_safe_repr(sorted(entry))} are not "
                f"exactly tick/key/expected/actual/error/n — the "
                f"writer emits no other field")
        entry_tick = entry.get("tick")
        if not _is_int(entry_tick) or entry_tick < 0:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record has no non-negative integer 'tick' "
                f"(got {_safe_repr(entry_tick)})")
        if entry_tick > tick:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"trace tick {entry_tick} is after the store tick "
                f"{tick} — a trace cannot be observed in the future")
        key = entry.get("key")
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record at tick {entry_tick} has no non-empty string "
                f"'key' (got {_safe_repr(key)})")
        for field in ("expected", "actual", "error"):
            value = entry.get(field)
            if not _is_number(value):
                raise ValueError(
                    f"malformed prediction-errors sidecar at {path}: "
                    f"record at tick {entry_tick} has no finite numeric "
                    f"{field!r} (got {_safe_repr(value)})")
        expected = float(entry["expected"])
        actual = float(entry["actual"])
        error = float(entry["error"])
        for field, value in (("expected", expected),
                             ("actual", actual), ("error", error)):
            if abs(value - round(value, 4)) > 1e-12:
                raise ValueError(
                    f"malformed prediction-errors sidecar at {path}: "
                    f"record at tick {entry_tick} {field!r} "
                    f"{_safe_repr(entry[field])} is not rounded to "
                    f"4dp — observe() rounds every value to 4dp")
        if not (-1.0 <= expected <= 1.0 and -1.0 <= actual <= 1.0):
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record at tick {entry_tick} has 'expected'/'actual' "
                f"outside the valence range [-1, 1] (expected is a "
                f"valence EMA, actual is valence; got "
                f"expected={_safe_repr(entry['expected'])}, "
                f"actual={_safe_repr(entry['actual'])})")
        if error < THRESHOLD:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record at tick {entry_tick} has 'error' "
                f"{_safe_repr(entry['error'])} below the trace "
                f"threshold {THRESHOLD} — observe() mints a trace "
                f"only at/above it, so a subthreshold record is "
                f"not a trace the writer could have produced")
        # observe() rounds expected/actual/error independently to
        # 4dp, so |error - |actual - expected|| can reach 1.5e-4
        # from rounding alone and no more; the bound is exactly
        # that (plus float dust), not a looser tolerance.
        if abs(error - abs(actual - expected)) > 0.00015 + 1e-12:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record at tick {entry_tick} 'error' "
                f"{_safe_repr(entry['error'])} is not "
                f"|actual - expected| (expected="
                f"{_safe_repr(entry['expected'])}, actual="
                f"{_safe_repr(entry['actual'])})")
        n = entry.get("n")
        if not _is_int(n) or n < 1 or n > total:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"record at tick {entry_tick} has no prediction ordinal "
                f"'n' in 1..{total} (got {_safe_repr(n)})")
        if n in seen:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"duplicate prediction ordinal 'n' {n}")
        # observe() appends oldest-first: n strictly increases and
        # tick never decreases along the retained list.
        if n <= prev_n or entry_tick < prev_tick:
            raise ValueError(
                f"malformed prediction-errors sidecar at {path}: "
                f"records are not oldest-first (n {prev_n} -> {n}, "
                f"tick {prev_tick} -> {entry_tick}) — observe() "
                f"only appends")
        prev_n, prev_tick = n, entry_tick
        seen.add(n)
        ordinals.append(n)
        traces.append((n, error))
    # The shared strict aggregate validator (prediction_errors.py),
    # after the records parse so it can cross-validate the
    # aggregate against retained traces in its window: a
    # malformed or trace-contradicting aggregate fails loud here,
    # before any report line; a legacy sidecar without one
    # reports count 0 with mean/max undefined and its
    # pre-aggregate traces unclaimed.
    aggregate = (validate_aggregate(data["aggregate"], total, path,
                                    records=traces)
                 if "aggregate" in data else empty_aggregate())
    window = min(RATE_WINDOW, total)
    if window == 0:
        window_traces = 0
        rate = None
    else:
        window_traces = sum(1 for n in ordinals if n > total - window)
        rate = window_traces / window
    return {
        "present": True,
        "prediction_carrying_events": total,
        "traces": len(raw),
        "window": window,
        "window_traces": window_traces,
        "window_rate": rate,
        "aggregate": aggregate_report(aggregate),
    }


def learning_report(state: dict, tracker, *,
                    prediction_path=None) -> dict:
    """The learning report from one inspect() snapshot plus the
    salience tracker (for the drift R) and the prediction-errors
    sidecar path.

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store or sidecar raises ValueError
    before any partial report. Nothing is written: calling this
    twice returns equal dicts and leaves every sidecar
    byte-identical, and a fresh store (no prediction sidecar)
    reports defined empty state without minting one.

    Returns ``{"tick", "formed_habits": [...],
    "formed_habit_count", "formed_at_or_above_bypass",
    "formed_max_strength", "preferences": {"learned", "authored"},
    "claims": [...], "claims_at_floor", "claims_informative",
    "records": {"grown", "authored", "total", "R",
    "grown_salience", "authored_salience"},
    "expectations": {"pending", "confirmed", "violated", "expired",
    "total"}, "predictions": {...}}``. ``formed_max_strength`` is
    None when no formed habit exists and ``R`` is None when every
    record ties — undefined, never a quiet zero.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    records = _require_section(state, "workspace", "records")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0:
        raise ValueError(
            f"malformed store: engine/tick must be a non-negative "
            f"integer tick, got {_safe_repr(tick)}")
    habits = _require_map(state, "engine", "habits")
    preferences = _require_map(state, "engine", "preferences")
    narrative = _require_map(state, "engine", "narrative")
    _require_map(state, "continuity")
    expectations = _require_map(state, "continuity", "expectations")
    _validate_records(records, tick)
    _validate_drift_inputs(state)

    formed = _formed_habits(habits, tick)
    pref_counts = _preference_counts(preferences, tick)
    claims = _narrative_claims(narrative, tick)
    exp_counts = _expectation_counts(expectations, tick)
    predictions = _read_prediction_errors(prediction_path, tick)

    if tracker is None or not callable(getattr(tracker, "activation", None)):
        raise ValueError(
            "malformed store: learning report needs a salience "
            "tracker with an activation() for the drift R")
    try:
        drift = drift_report(state, tracker)
    except ValueError:
        raise
    except (KeyError, TypeError, AttributeError, OverflowError,
            ZeroDivisionError) as exc:
        raise ValueError(
            f"malformed store: drift computation failed on this "
            f"store ({exc})") from exc
    ratio = drift["ratio"]
    r_value = ratio["R"]
    if r_value is not None and not _is_number(r_value):
        raise ValueError(
            f"malformed store: drift R is not finite "
            f"(got {_safe_repr(r_value)})")
    for field in ("grown_salience", "authored_salience"):
        if not _is_number(ratio[field]):
            raise ValueError(
                f"malformed store: drift {field} is not finite "
                f"(got {_safe_repr(ratio[field])})")

    return {
        "tick": tick,
        "formed_habits": formed,
        "formed_habit_count": len(formed),
        "formed_at_or_above_bypass": sum(
            1 for row in formed if row["at_or_above_bypass"]),
        "formed_max_strength": (
            max(row["strength"] for row in formed) if formed else None),
        "preferences": pref_counts,
        "claims": claims,
        "claims_at_floor": sum(1 for c in claims if c["at_floor"]),
        "claims_informative": sum(
            1 for c in claims if not c["at_floor"]),
        "records": {
            "grown": ratio["n_grown"],
            "authored": ratio["n_authored"],
            "total": len(records),
            "R": float(r_value) if r_value is not None else None,
            "grown_salience": float(ratio["grown_salience"]),
            "authored_salience": float(ratio["authored_salience"]),
        },
        "expectations": exp_counts,
        "predictions": predictions,
    }


# Characters that must never reach the terminal raw even though
# they are not line boundaries: bidi embedding/override/isolate
# controls and the BOM can reorder or hide rendered text exactly as
# an ESC sequence can erase it. (decisions.py discipline.)
_FORMAT_CONTROL_ESCAPES = frozenset(
    {0x061C, 0x180E, 0x200B, 0x200E, 0x200F, 0x2028, 0x2029,
     0x2060, 0xFEFF}
    | set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)))


def _one_line(value: str) -> str:
    """Escape a rendered field so it stays on one printable line,
    injectively: backslash is escaped first (a literal ``\\n`` in a
    name never renders as an escaped newline), LF and CR get
    distinct escapes (CRLF renders as both, never collapsed), every
    other line boundary ``str.splitlines`` recognizes plus all
    remaining C0/C1/DEL terminal controls render as ``\\xNN``, and
    lone surrogates and bidi/format controls as ``\\uNNNN`` — so the
    text always UTF-8-encodes and distinct values render distinctly.
    The report dict keeps values verbatim; only the text layer
    escapes (decisions.py precedent)."""
    out = []
    for ch in value:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            # Proposition renders inside double quotes; an unescaped
            # quote could forge the report's own suffix.
            out.append("\\u0022")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif code < 0x20 or 0x7F <= code <= 0x9F:
            out.append(f"\\x{code:02x}")
        elif 0xD800 <= code <= 0xDFFF or code in _FORMAT_CONTROL_ESCAPES:
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    return "".join(out)


def format_learning_report(rep: dict) -> str:
    """The report as deterministic text: identical store + sidecar
    -> byte-identical text. One habit / claim per line, string
    fields escaped so an embedded newline cannot break the line."""
    lines = [f"learning (tick {rep['tick']}) — read-only"]
    lines.append(
        "  distinction (Article 15): parameter-like = formed habits, "
        "preferences, narrative claims; memory-assisted = grown-record "
        "salience share and expectation outcomes; prediction-error "
        "traces reported separately")
    lines.append("  parameter-like change:")
    if rep["formed_habit_count"] == 0:
        lines.append(
            "    formed habits: none — 0 total, 0 at/above bypass "
            f"threshold {BYPASS_THRESHOLD:.2f}, max strength "
            "undefined — no formed habits")
    else:
        lines.append(
            f"    formed habits: {rep['formed_habit_count']} total, "
            f"{rep['formed_at_or_above_bypass']} at/above bypass "
            f"threshold {BYPASS_THRESHOLD:.2f}, max strength "
            f"{rep['formed_max_strength']:.4f}")
        for row in rep["formed_habits"]:
            bypass = (" (at/above bypass)"
                      if row["at_or_above_bypass"] else "")
            lines.append(
                f"      {_one_line(row['key'])}: strength "
                f"{row['strength']:.4f}{bypass}")
    prefs = rep["preferences"]
    lines.append(
        f"    preferences: {prefs['learned']} learned, "
        f"{prefs['authored']} authored")
    if not rep["claims"]:
        lines.append(
            "    narrative claims: none — 0 total, 0 at floor, "
            "0 informative")
    else:
        lines.append(
            f"    narrative claims: {len(rep['claims'])} total, "
            f"{rep['claims_at_floor']} at floor, "
            f"{rep['claims_informative']} informative")
        for claim in rep["claims"]:
            head = (
                f"      {_one_line(claim['key'])} "
                f"\"{_one_line(claim['proposition'])}\" confidence "
                f"{claim['confidence']!r}, stale "
                f"{claim['staleness']} ticks")
            if claim["at_floor"]:
                lines.append(
                    f"{head} — at floor / uninformative, not "
                    f"evidence of informative learning")
            else:
                lines.append(f"{head} — informative")
    lines.append("  memory-assisted change:")
    records = rep["records"]
    if records["R"] is None:
        lines.append(
            f"    records: {records['grown']} grown, "
            f"{records['authored']} authored, {records['total']} "
            f"total; grown salience share R: undefined — all "
            f"records tie at equal salience")
    else:
        lines.append(
            f"    records: {records['grown']} grown, "
            f"{records['authored']} authored, {records['total']} "
            f"total; grown salience share R = {records['R']:.3f}")
    exp = rep["expectations"]
    lines.append(
        f"    expectations: {exp['confirmed']} confirmed, "
        f"{exp['violated']} violated, {exp['expired']} expired, "
        f"{exp['pending']} pending ({exp['total']} total)")
    lines.append("  prediction-error learning:")
    pred = rep["predictions"]
    if not pred["present"]:
        lines.append(
            "    none — no prediction-errors sidecar; trace rate "
            "undefined; error distribution undefined")
    else:
        lines.append(
            f"    prediction-carrying events: "
            f"{pred['prediction_carrying_events']}; suprathreshold "
            f"traces: {pred['traces']} recorded (retained; the "
            f"sidecar keeps only the last {PREDICTION_ERROR_CAP} "
            f"traces, so this is not a lifetime count)")
        if pred["window_rate"] is None:
            lines.append(
                "    trace rate: undefined — no "
                "prediction-carrying events yet")
        else:
            lines.append(
                f"    trace rate (last {pred['window']} "
                f"prediction-carrying events): "
                f"{pred['window_rate'] * 100:.1f}% "
                f"({pred['window_traces']} traces)")
        lines.extend(format_aggregate_lines(pred["aggregate"], "    "))
    lines.append(
        "  note: these counts are bookkeeping over existing "
        "signals, not evidence of felt learning; a floor claim is "
        "uninformative, and memory-assisted improvement is not "
        "parameter change")
    return "\n".join(lines) + "\n"
