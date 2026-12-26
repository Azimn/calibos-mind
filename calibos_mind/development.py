"""Developmental-history timeline report — the Article 27 (Lack of
developmental history) signals, in one read-only command
(2026-12-25).

Article 27 asks whether accumulated change is partitioned over
elapsed life, and insists that cartridge/authored initialization be
distinguished from deployed history, neither presented as personal
experience. The Dec 25 review found the existing instruments are
snapshots (learning/personality/drift): none shows *when*
parameter-like change happened, so front-loaded change followed by
a plateau is invisible without hand-reading. This module builds
only the instrument — a read-only timeline over the existing
signals — and installs no critical period, maturation, aging, or
quirk as theater. Record volume is labelled accumulation, not
development, and the gap lines say what is not measured.

Report contents:

1. Header: current tick, total records, grown vs authored counts
   and the grown salience share R (the existing drift computation,
   reused via ``drift.grown_authored_ratio`` — R is undefined,
   never a quiet zero, when every record ties or there are none).
2. Era partition: elapsed ticks [0, tick] divided into 4 eras with
   boundaries ``b_i = floor(i * (tick + 1) / 4)`` for i in 0..4;
   era i (1-based) holds ticks ``b_{i-1} <= t < b_i``, so a tick
   exactly on a boundary belongs to the era starting there and is
   counted once, and the last era always includes the current
   tick (``b_4 = tick + 1``). At tick 0 the boundaries are
   0/0/0/0/1: eras 1-3 are empty ranges and era 4 holds tick 0;
   small ticks likewise produce empty-range eras, which say so.
   Per era: record count and exact counts by record ``source``
   (every distinct stored source, sorted, quoted/escaped so the
   framing is injective), summing to the era total and the grand
   total.
3. Parameter-like change timing, reusing learning.py's whole-writer
   -shape validators (habit/preference/claim) and motivation.py's
   at-floor rule (via learning's claim rows) rather than forking a
   second definition of formed vs authored, learned vs authored,
   or at-floor:
   - Learned preferences: count, min/max ``updated_tick``, ticks
     since the most recent learned-preference update, and the
     count whose ``updated_tick`` falls in each era (sums to the
     learned count). Authored preferences: count only
     (initialization, distinguished from deployed history).
     Preference target text is never rendered.
   - Habits: formed habits each with strength and last-used tick
     (the engine's never-used sentinel -10000 rendered "never
     used", never as a literal tick or age); authored habits
     count and each likewise. No habit formation tick is recorded
     in engine state — the gap lines say so rather than inventing
     one.
   - Narrative claims: count, at-floor count, min/max
     ``updated_tick``, ticks since the most recent claim update.
     Claim text is NOT rendered (counts/ticks only, no spoofing
     surface); it is not carried in the report dict either.
4. Explicit gap lines, always printed (including a fresh store):
   no critical period / formative-phase weighting; no maturation,
   expertise, or aging measure; accumulation is not development
   and stable conduct may be stasis (the plateau wording tracks
   the actual ticks-since-last-learned-update number, or is
   named-none/undefined when there are no learned preferences);
   initialization vs deployed history; habit formation ticks not
   recorded.

It is a reporter, not a claim: it never presents a number it did
not measure, and it never writes anything. It owns no sidecar and
no state of its own, so the regression genome's atomic-save-shadow
rule is satisfied vacuously — there is no ``.tmp`` file because
there is no write at all. Determinism: identical store ->
byte-identical text (sources/habits sorted, floats in fixed form,
no clock).

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections):

- A missing ``workspace``/``records``, ``engine`` (or its ``tick``
  / ``habits`` / ``preferences`` / ``narrative`` sections), or
  ``continuity`` section raises ValueError before any report line
  — the engine always writes them, so their absence is a malformed
  store, never a quiet zero. Only genuinely empty maps/lists
  report defined zeros, labelled as such, and undefined
  min/max/since values are named-none, never quiet zeros.
- A malformed entry in anything the report reads — wrong types
  including bool-as-int ticks, non-finite confidence/strength
  anywhere in the tree, a future ``updated_tick`` or record tick
  beyond the store tick, duplicate record ids, a record with no
  non-empty string ``source``, a near-miss authored stamp — raises
  ValueError, never a skipped entry quietly undercounting and
  never a leaked KeyError/TypeError. The CLI pre-validates the raw
  payload (mode=ro, duplicate keys and non-finite constants
  rejected at parse) before constructing the subject, so a
  section the loader would silently rebuild as empty, or a
  preference field it would default, is refused with zero stdout
  and no write (prospection/environment pattern). The salience
  sidecar R is computed from is pre-validated the same way
  (``validate_salience_sidecar``): the tracker loader silently
  defaults an unparseable / non-object / section-less sidecar to
  empty, so a corrupt sidecar must raise before any report line
  rather than print an R measured from defaulted state; an
  absent sidecar is the defined fresh-store state. The sidecar
  check also refuses writer-impossible entry state the tracker
  would silently fold into R (critic round 2, 2026-12-25):
  created/recall ticks in the future relative to the validated
  payload tick, duplicate recall ticks (``note_recall``
  dedupes), negative importance
  (every caller adds a non-negative delta to a 0.0 start), and
  importance/unengaged past the generous accumulation bound
  ``MAX_SALIENCE_ACCUMULATION``; its tree check carries no
  commitment ``due_tick`` exemption, which belongs to the payload
  tree only. Scoped to this command — tracker behavior elsewhere
  is unchanged.
- Legacy writer state the validators accept stays accepted:
  records missing ``generated_by`` are the legacy grown stamp;
  the never-used habit sentinel and the empty-tag learned
  preference shape count as the writers produce them.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .agency import _reject_non_finite_tree
from .drift import grown_authored_ratio
from .learning import (
    FORMED_PREFIX,
    _formed_habits,
    _is_int,
    _is_number,
    _narrative_claims,
    _one_line,
    _preference_counts,
    _require_map,
    _safe_repr,
    _validate_drift_inputs,
    _validate_records,
)
from .unresolved import open_link_keys

ERA_COUNT = 4

# The engine's never-fired habit stamp (learning.py validates
# last_used_tick as exactly this or a tick in [0, tick]). Rendered
# "never used", never as a literal tick or age.
NEVER_USED_TICK = -10_000

# Writer-plausible bound on a salience entry's accumulated
# importance / unengaged count (critic round 2, 2026-12-25).
# Neither accumulates under a writer cap, but both are bounded by
# lifetime events on one record: every add_importance caller adds
# at most 1.0 (0.3 / 0.5 / min(1, |valence|)) starting from 0.0,
# and note_unengaged adds exactly 1 per surfacing. 10**7 therefore
# means ten million engagements with (or unengaged surfacings of)
# a single record — orders of magnitude past any realistic
# lifetime (tick 1787 after ~3 months; the critic's 2000-event
# accumulation acceptance case sits far inside it) — while absurd
# corrupt values (importance 1e308, unengaged 2**62) that would
# silently pin R are refused as out of writer range, the same
# class as the tree check's absurd-integer bound.
MAX_SALIENCE_ACCUMULATION = 10_000_000


def era_boundaries(tick: int) -> list:
    """The 5 era boundaries over elapsed ticks [0, tick].

    ``b_i = floor(i * (tick + 1) / ERA_COUNT)``; era i (1-based)
    holds ``b_{i-1} <= t < b_i``. Era sizes differ by at most one
    tick; at tick 0 the boundaries are [0, 0, 0, 0, 1] (eras 1-3
    empty ranges, era 4 holds tick 0). Never divides by zero:
    the divisor is the constant era count.
    """
    return [(i * (tick + 1)) // ERA_COUNT
            for i in range(ERA_COUNT + 1)]


def _era_index(t: int, boundaries: list) -> int:
    """0-based era of tick ``t`` (validated in [0, tick], so some
    era always contains it: the last boundary is tick + 1). A tick
    on a boundary belongs to the era starting there."""
    for i in range(ERA_COUNT):
        if boundaries[i] <= t < boundaries[i + 1]:
            return i
    raise ValueError(
        f"malformed store: tick {t} falls in no era "
        f"(boundaries {boundaries})")


def _validate_tick(engine: dict) -> int:
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a non-negative "
            f"integer tick in writer range, got {_safe_repr(tick)}")
    return tick


def _habit_row(key: str, habit: dict) -> dict:
    last_used = habit["last_used_tick"]
    never_used = last_used == NEVER_USED_TICK
    return {
        "key": key,
        "strength": float(habit["strength"]),
        # The sentinel is not a tick: report it as None + the
        # never_used flag so no consumer can read it as an age.
        "last_used_tick": None if never_used else last_used,
        "never_used": never_used,
    }


def _validated(state) -> dict:
    """Every section/entry the report reads, validated before any
    counting. Shared by ``development_report`` (inspect snapshot)
    and ``validate_raw_payload`` (raw persisted payload, before
    subject construction), so the two cannot disagree about what
    is malformed."""
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    # Non-finite / absurd-integer values anywhere in the tree,
    # even in a field this report does not read, are malformed
    # (agency pattern, with its commitment due_tick exemption).
    _reject_non_finite_tree(state, "store")
    engine = _require_map(state, "engine")
    tick = _validate_tick(engine)
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    habits = _require_map(state, "engine", "habits")
    preferences = _require_map(state, "engine", "preferences")
    narrative = _require_map(state, "engine", "narrative")
    _require_map(state, "continuity")
    # learning.py's validators, reused whole: record ids/ticks/
    # authored stamp/links, drift inputs, every habit's writer
    # shape (formed domain + key coherence), every preference's
    # writer shape (learned/authored coherence), every claim's
    # writer shape (at-floor via motivation.is_at_floor).
    _validate_records(records, tick)
    for record in records:
        source = record.get("source")
        if not isinstance(source, str) or not source:
            raise ValueError(
                f"malformed store: record {record['id']!r} has no "
                f"non-empty string 'source' "
                f"(got {_safe_repr(source)}) — era counts are by "
                f"source, so a missing source is corruption, "
                f"never an unnamed bucket")
    _validate_drift_inputs(state)
    formed = _formed_habits(habits, tick)
    pref_counts = _preference_counts(preferences, tick)
    claims = _narrative_claims(narrative, tick)
    return {
        "tick": tick,
        "records": records,
        "habits": habits,
        "preferences": preferences,
        "formed": formed,
        "pref_counts": pref_counts,
        "claims": claims,
    }


def validate_raw_payload(payload) -> None:
    """Raise ValueError on any malformed development input in the
    raw persisted payload; else return.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject: the engine loader silently rebuilds a missing or
    falsy section as empty and defaults missing preference/habit
    fields, so validating only the inspect() snapshot would print
    measured zeros over a corrupted store (the quiet zero the
    spec forbids), and a malformed record shape could leak
    TypeError from the load boundary. Read-only; builds no report.
    """
    _validated(payload)


def _reject_non_finite_salience_tree(root) -> None:
    """Reject any non-finite float or absurd integer (bit_length
    > 63) anywhere in the salience sidecar tree, with NO
    exemptions. Deliberately not agency's
    ``_reject_non_finite_tree``: that check exempts a commitment
    ``due_tick`` at exactly
    ``continuity/commitments/<id>/due_tick`` because
    ``mind intend --due N`` writes huge ints there in the payload
    — no such writer field exists in the salience sidecar, so
    inheriting the exemption would let a due_tick-shaped extra
    field smuggle an out-of-writer-range integer past this check
    (critic round 2, 2026-12-25). Iterative, so a deeply nested
    tree cannot leak RecursionError here."""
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
                    "malformed salience sidecar: non-finite value")
        elif isinstance(node, int) and not isinstance(node, bool):
            if node.bit_length() > 63:
                raise ValueError(
                    "malformed salience sidecar: integer out of "
                    "writer range")


def validate_salience_sidecar(path, tick=None) -> None:
    """Raise ValueError on a present-but-malformed salience
    sidecar; an absent sidecar is defined (fresh store, no
    salience recorded yet) and returns.

    ``tick`` is the already-validated payload tick, passed by
    ``cmd_development``: created/recall ticks beyond it are
    future ticks — writer-impossible, and ``activation()`` would
    clamp them (``max(now - t, 1)``) into a silently inflated R
    instead of refusing (critic round 2, 2026-12-25; house
    pattern: future ticks are malformed everywhere). It defaults
    to None only so shape-only callers/tests can validate without
    a store; the CLI always passes it, and every other check
    below applies with or without it.

    R is computed from the salience tracker, whose loader silently
    defaults an unparseable or non-object sidecar to empty and
    ``setdefault``\\ s a missing ``records`` section — so without
    this pre-check a corrupt sidecar prints a full report with an
    R computed from silently-defaulted state, presented as
    measured (critic round 1, 2026-12-25; silent-defaults genome
    item). The CLI runs this before subject construction, scoped
    to this command: tracker behavior for drift/learning and the
    cognition path is deliberately unchanged.

    Accepted shape is exactly what ``SalienceTracker.save``
    writes: an object with a ``records`` object mapping record
    ids to entries carrying ``created`` (non-negative int tick,
    not after ``tick``), ``recalls`` (list of distinct
    non-negative int ticks, none after ``tick`` —
    ``note_recall`` dedupes; a recall tick before ``created``
    is deliberately NOT refused: design-lead live verification
    2026-12-25 found the live sidecar (2221 entries, tick 1787)
    contains 1 entry with recall tick 39 < created tick 45, so
    recall<created is writer-produced state in the live store,
    and refusing it bricked this command in vivo — the spec's
    revert signal, validator rejecting writer-produced state),
    ``importance`` (finite number in
    ``[0, MAX_SALIENCE_ACCUMULATION]`` — it starts at 0.0 and
    every ``add_importance`` caller adds a non-negative delta of
    at most 1.0, so negative or absurd importance is corrupt
    state that silently moves R), and ``unengaged`` (int in
    ``[0, MAX_SALIENCE_ACCUMULATION]``, +1 per surfacing; see the
    bound's rationale at its definition). Extra keys are
    tolerated (the loader round-trips them) but tree-checked for
    non-finite / out-of-writer-range values with no ``due_tick``
    exemption. A present sidecar missing ``records`` is
    malformed, not empty (the mood/removal-test precedent). A
    malformed recall element is refused here even though
    ``activation()`` skips it on the cognition path: availability
    wins there, but a measurement report must not silently ignore
    part of the state R is computed from. Read-only; writes
    nothing, mints nothing.
    """
    if tick is not None and (not _is_int(tick) or tick < 0):
        raise ValueError(
            f"malformed salience sidecar check: tick must be a "
            f"non-negative integer or None "
            f"(got {_safe_repr(tick)})")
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
            f"malformed salience sidecar at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed salience sidecar at {path}: top level is "
            f"not an object (got {type(data).__name__}) — a present "
            f"sidecar is never the absent state")
    _reject_non_finite_salience_tree(data)
    if "records" not in data:
        raise ValueError(
            f"malformed salience sidecar at {path}: 'records' "
            f"section is missing — a present sidecar without its "
            f"section is malformed, not empty")
    records = data["records"]
    if not isinstance(records, dict):
        raise ValueError(
            f"malformed salience sidecar at {path}: 'records' is "
            f"not an object (got {type(records).__name__})")
    for rid, entry in records.items():
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} is not an object "
                f"(got {type(entry).__name__})")
        created = entry.get("created")
        if not _is_int(created) or created < 0:
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} has no non-negative integer 'created' "
                f"(got {_safe_repr(created)})")
        if tick is not None and created > tick:
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} 'created' tick {created} is in the "
                f"future (store tick {tick}) — the writer cannot "
                f"record a record before it exists")
        recalls = entry.get("recalls")
        if not isinstance(recalls, list) or any(
                not _is_int(t) or t < 0 for t in recalls):
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} 'recalls' is not a list of non-negative "
                f"integer ticks (got {_safe_repr(recalls)})")
        if len(set(recalls)) != len(recalls):
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} 'recalls' has duplicate ticks "
                f"(got {_safe_repr(recalls)}) — note_recall "
                f"dedupes, so the writer cannot produce these, "
                f"and activation() would count each copy")
        for t in recalls:
            # No recall<created refusal: live writer-produced
            # state contains it (see docstring, 2026-12-25).
            if tick is not None and t > tick:
                raise ValueError(
                    f"malformed salience sidecar at {path}: entry "
                    f"for {rid!r} recall tick {t} is in the "
                    f"future (store tick {tick}) — activation() "
                    f"would clamp it into a silently inflated R")
        importance = entry.get("importance")
        if not _is_number(importance):
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} has no finite numeric 'importance' "
                f"(got {_safe_repr(importance)})")
        if importance < 0 or importance > MAX_SALIENCE_ACCUMULATION:
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} 'importance' {_safe_repr(importance)} "
                f"is outside writer range "
                f"[0, {MAX_SALIENCE_ACCUMULATION}] — importance "
                f"starts at 0.0 and only accumulates non-negative "
                f"deltas of at most 1.0 per event")
        unengaged = entry.get("unengaged")
        if not _is_int(unengaged) or unengaged < 0:
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} has no non-negative integer 'unengaged' "
                f"(got {_safe_repr(unengaged)})")
        if unengaged > MAX_SALIENCE_ACCUMULATION:
            raise ValueError(
                f"malformed salience sidecar at {path}: entry for "
                f"{rid!r} 'unengaged' {unengaged} is outside "
                f"writer range [0, {MAX_SALIENCE_ACCUMULATION}] "
                f"— it increments by 1 per surfacing")


def development_report(state: dict, tracker) -> dict:
    """The developmental-history timeline from one inspect()
    snapshot plus the salience tracker (for the drift R).

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store raises ValueError before any
    partial report. Nothing is written: calling this twice
    returns equal dicts and leaves every sidecar byte-identical,
    and a fresh store reports defined empty state without minting
    anything. Claim proposition text and preference target text
    are not carried in the dict.

    Undefined values are None, never quiet zeros: ``R`` when every
    record ties (or there are none), learned-preference and claim
    min/max/since when there are none, a habit's
    ``last_used_tick`` when it has never been used.
    """
    v = _validated(state)
    tick = v["tick"]
    records = v["records"]
    boundaries = era_boundaries(tick)

    if tracker is None or not callable(
            getattr(tracker, "activation", None)):
        raise ValueError(
            "malformed store: development report needs a salience "
            "tracker with an activation() for the drift R")
    try:
        ratio = grown_authored_ratio(
            records, tracker.activation, tick,
            open_keys=open_link_keys(state))
    except ValueError:
        raise
    except (KeyError, TypeError, AttributeError, OverflowError,
            ZeroDivisionError) as exc:
        raise ValueError(
            f"malformed store: drift computation failed on this "
            f"store ({exc})") from exc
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

    eras = []
    for i in range(ERA_COUNT):
        lo, hi = boundaries[i], boundaries[i + 1]
        eras.append({
            "era": i + 1,
            "tick_lo": lo,
            # Inclusive last tick, or None for an empty range
            # (small ticks): an empty range holds no ticks at all,
            # distinct from a non-empty era holding no records.
            "tick_hi": hi - 1 if hi > lo else None,
            "total": 0,
            "by_source": {},
        })
    for record in records:
        era = eras[_era_index(record["tick"], boundaries)]
        era["total"] += 1
        source = record["source"]
        era["by_source"][source] = era["by_source"].get(source, 0) + 1
    for era in eras:
        era["by_source"] = {
            source: era["by_source"][source]
            for source in sorted(era["by_source"])}

    preferences = v["preferences"]
    learned_ticks = sorted(
        pref["updated_tick"] for pref in preferences.values()
        if pref["learned"] is True)
    learned_by_era = [0] * ERA_COUNT
    for t in learned_ticks:
        learned_by_era[_era_index(t, boundaries)] += 1

    habits = v["habits"]
    formed_rows = [
        _habit_row(row["key"], habits[row["key"]])
        for row in v["formed"]]
    authored_rows = [
        _habit_row(key, habits[key]) for key in sorted(habits)
        if not key.startswith(FORMED_PREFIX)]

    claims = v["claims"]
    claim_ticks = [c["updated_tick"] for c in claims]

    return {
        "tick": tick,
        "total_records": len(records),
        "grown": ratio["n_grown"],
        "authored": ratio["n_authored"],
        "R": float(r_value) if r_value is not None else None,
        "eras": eras,
        "preferences": {
            "learned": v["pref_counts"]["learned"],
            "authored": v["pref_counts"]["authored"],
            "learned_min_updated_tick": (
                learned_ticks[0] if learned_ticks else None),
            "learned_max_updated_tick": (
                learned_ticks[-1] if learned_ticks else None),
            "learned_ticks_since_most_recent": (
                tick - learned_ticks[-1] if learned_ticks else None),
            "learned_by_era": learned_by_era,
        },
        "habits": {
            "formed": formed_rows,
            "formed_count": len(formed_rows),
            "authored": authored_rows,
            "authored_count": len(authored_rows),
        },
        "claims": {
            "count": len(claims),
            "at_floor": sum(1 for c in claims if c["at_floor"]),
            "min_updated_tick": (
                min(claim_ticks) if claim_ticks else None),
            "max_updated_tick": (
                max(claim_ticks) if claim_ticks else None),
            "ticks_since_most_recent": (
                tick - max(claim_ticks) if claim_ticks else None),
        },
    }


def _fmt_counts(counts: dict) -> str:
    """``"name" count`` pairs, comma-joined, quoted so the list
    framing stays injective for arbitrary stored source names
    (environment.py discipline; _one_line escapes embedded
    quotes and line boundaries)."""
    return ", ".join(f'"{_one_line(name)}" {counts[name]}'
                     for name in counts)


def _habit_line(row: dict) -> str:
    if row["never_used"]:
        last = "never used"
    else:
        last = f"last used tick {row['last_used_tick']}"
    return (f'      "{_one_line(row["key"])}": strength '
            f"{row['strength']:.4f}, {last}")


def _gap_lines(rep: dict) -> list:
    """The always-printed gap lines; (c) tracks the actual
    plateau number, named-none/undefined when there are no
    learned preferences."""
    prefs = rep["preferences"]
    if prefs["learned"] == 0:
        plateau = (
            "no learned preferences exist, so no "
            "ticks-since-last-learned-update interval is defined "
            "(named-none, not a measured zero plateau)")
    else:
        plateau = (
            f"the most recent learned-preference update was "
            f"{prefs['learned_ticks_since_most_recent']} ticks ago "
            f"(tick {prefs['learned_max_updated_tick']} of "
            f"{rep['tick']}) — whether that interval is a plateau "
            f"or settled disposition is not decided by this count")
    return [
        "  gaps (unmeasured, not passed):",
        "    - no critical period / formative-phase weighting is "
        "implemented or measured — early experience shapes only "
        "by accumulation",
        "    - no maturation, expertise, or aging measure exists "
        "— capability change over time is unmeasured, not passed",
        "    - record accumulation and era volume are not "
        "development; stable conduct/priorities may be stasis, "
        f"not maturation; {plateau}",
        "    - cartridge/authored initialization is distinguished "
        "from deployed history, and neither route is presented "
        "as personal experience",
        "    - habit formation ticks are not recorded, so "
        "entrenchment timing cannot be reconstructed from this "
        "report",
    ]


def format_development_report(rep: dict) -> str:
    """The report as deterministic text: identical store ->
    byte-identical text. Stored strings (sources, habit keys) are
    quoted and escaped so an embedded newline cannot break the
    line or forge a count; claim/preference text never appears."""
    lines = [
        f"development (tick {rep['tick']}, "
        f"{rep['total_records']} records) — read-only",
        "  scope (Article 27): accumulated change partitioned "
        "over elapsed life; record volume is accumulation, not "
        "development; initialization (cartridge/authored) is "
        "distinguished from deployed history",
    ]
    if rep["R"] is None:
        lines.append(
            f"  records: {rep['grown']} grown, {rep['authored']} "
            f"authored, {rep['total_records']} total; grown "
            f"salience share R: undefined — all records tie at "
            f"equal salience (or there are none)")
    else:
        lines.append(
            f"  records: {rep['grown']} grown, {rep['authored']} "
            f"authored, {rep['total_records']} total; grown "
            f"salience share R = {rep['R']:.3f}")
    lines.append(
        f"  eras (4 equal eras over ticks 0–{rep['tick']}; "
        f"boundaries floor(i*(tick+1)/4), a tick on a boundary "
        f"belongs to the era starting there; volume is "
        f"accumulation, not development):")
    for era in rep["eras"]:
        if era["tick_hi"] is None:
            span = "empty range — no ticks"
        else:
            span = f"ticks {era['tick_lo']}–{era['tick_hi']}"
        if era["total"] == 0:
            lines.append(
                f"    era {era['era']} ({span}): 0 records — "
                f"empty era")
        else:
            lines.append(
                f"    era {era['era']} ({span}): {era['total']} "
                f"records — {_fmt_counts(era['by_source'])}")
    lines.append("  parameter-like change timing:")
    prefs = rep["preferences"]
    by_era = ", ".join(
        f"era {i + 1} {n}"
        for i, n in enumerate(prefs["learned_by_era"]))
    if prefs["learned"] == 0:
        lines.append(
            "    learned preferences: none — 0 total; min/max "
            "updated_tick undefined, ticks since most recent "
            "update undefined — no learned preferences; "
            f"by era of updated_tick: {by_era}")
    else:
        lines.append(
            f"    learned preferences: {prefs['learned']} total, "
            f"updated_tick min "
            f"{prefs['learned_min_updated_tick']}, max "
            f"{prefs['learned_max_updated_tick']}, "
            f"{prefs['learned_ticks_since_most_recent']} ticks "
            f"since most recent update; by era of updated_tick: "
            f"{by_era}")
    lines.append(
        f"    authored preferences: {prefs['authored']} total "
        f"(initialization, not deployed history; count only)")
    habits = rep["habits"]
    if habits["formed_count"] == 0:
        lines.append("    formed habits: none — 0 total")
    else:
        lines.append(
            f"    formed habits: {habits['formed_count']} total")
        lines.extend(_habit_line(row) for row in habits["formed"])
    if habits["authored_count"] == 0:
        lines.append(
            "    authored habits: none — 0 total "
            "(initialization)")
    else:
        lines.append(
            f"    authored habits: {habits['authored_count']} "
            f"total (initialization)")
        lines.extend(_habit_line(row) for row in habits["authored"])
    claims = rep["claims"]
    if claims["count"] == 0:
        lines.append(
            "    narrative claims: none — 0 total, 0 at floor; "
            "min/max updated_tick undefined, ticks since most "
            "recent update undefined — no narrative claims "
            "(counts/ticks only; claim text not shown)")
    else:
        lines.append(
            f"    narrative claims: {claims['count']} total, "
            f"{claims['at_floor']} at floor, updated_tick min "
            f"{claims['min_updated_tick']}, max "
            f"{claims['max_updated_tick']}, "
            f"{claims['ticks_since_most_recent']} ticks since "
            f"most recent update (counts/ticks only; claim text "
            f"not shown)")
    lines.extend(_gap_lines(rep))
    return "\n".join(lines) + "\n"
