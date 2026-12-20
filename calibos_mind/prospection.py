"""Prospection report — the Article 18 (Prospection) signals, in one
read-only command.

V4 Article 18 asks whether possible futures influence present
preparation — anticipatory consequences, not vivid future language,
and anxiety/dread is not required. The Dec 16 review found the
future-facing signals scattered across the payload
(``endogenous.prospective_levels``, engine concerns), continuity
(commitments, expectations), the deferral buckets, the
prediction-error sidecar, and the learned-expectation EMA sidecar,
with nothing stating in one place what is future-facing, what has
ever fired, and what is not measured at all. This module builds
only the instrument — a read-only report aggregating the existing
signals — and installs no anticipation mechanism: it changes no
selection, retrieval, salience, conduct, or update rule, and it
installs no anxiety, dread, grudge, or quirk as theater. A count
here is bookkeeping, never evidence of felt anticipation, and the
report says so. Future-mentioning prose is never counted.

Sections, all derived from existing state, no new state owned:

1. Prospective levels: count and keys (one-line escaped) from
   ``endogenous.prospective_levels`` — the lateness charge the
   endogenous layer records per open commitment/expectation root.
   Empty is stated as measured empty, never as absence of the
   section.
2. Concerns: total count from ``engine.concerns`` and the
   ``prospective:``-prefixed count (the concerns the prospective
   feedback path mints for overdue roots).
3. Commitments: by status, open (open + overdue, the engine
   summary definition), due-soon under goals.py's definition
   (status ``open`` only, ``due_tick - tick <= DUE_SOON_WINDOW``,
   no lower bound — an open commitment already past due counts),
   and the nearest due tick among open/overdue commitments (None
   when none carries a due tick — undefined, never a quiet zero).
4. Expectations (continuity): by status; lead time
   ``due_tick - created_tick`` min/max/mean over expectations
   carrying both ticks (undefined, never a quiet zero, when none
   does); resolved-after-due count (``resolved_tick > due_tick``).
5. Deferral buckets: open items (deferred + overdue) total across
   buckets, read through the existing deferrals machinery
   (``DeferralTracker`` construction is a pure read); an absent
   sidecar is the defined none, minting nothing.
6. Prediction-error traces: prediction-carrying events,
   suprathreshold traces, the last-100 rate, and the aggregate
   error distribution since aggregate start, reusing learning.py's
   strict sidecar reader (undefined at zero events / aggregate
   count 0, never a quiet zero; a malformed aggregate raises
   ValueError before any report line).
7. EMA expectation entries: count plus max count / max last_tick
   from the learned-expectation sidecar; absent is the defined
   none, present-but-empty reports measured zero with undefined
   maxima.

Explicit gaps, stated in every report: pre-deadline resource
allocation is not measured; contingency-plan response is not
measured; future-mentioning prose is not counted as prospection.
No anxiety/dread claim is made or implied.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections): a missing ``engine`` / ``endogenous`` /
``continuity`` section (or ``prospective_levels`` / ``concerns`` /
``commitments`` / ``expectations`` within them) raises ValueError
before any report line — the writers always write them, so absence
is corruption, never a quiet zero. Malformed entries — wrong
types, non-finite numbers, serialized ids disagreeing with map
keys, unknown statuses, resolution incoherence, ticks after the
store tick where a writer cannot have produced them — raise
ValueError, never a skipped entry quietly undercounting and never
a leaked KeyError/TypeError/OverflowError. Sidecars are read
directly with duplicate-JSON-key rejection (json's default
last-wins would silently override), exact writer shape, and
finite-value checks; a missing sidecar is the defined absent
state, distinct from present-but-empty measured zeros. String
fields carrying line boundaries are not rejected: the report dict
keeps values verbatim and the text layer escapes them injectively
(learning.py ``_one_line``), so one item stays one line.

It owns no sidecar and no state of its own, so the regression
genome's atomic-save-shadow rule is satisfied vacuously — there is
no ``.tmp`` file because there is no write at all. Determinism:
identical store + sidecars -> byte-identical text (keys sorted,
floats in fixed form, no clock).
"""
from __future__ import annotations

import json
import math
from fractions import Fraction
from pathlib import Path

from .deferrals import ITEM_STATUSES as DEFERRAL_ITEM_STATUSES
from .deferrals import DeferralTracker
from .expectation import SIDECAR_CAP as EMA_SIDECAR_CAP
from .goals import (
    COMMITMENT_STATUSES,
    DUE_SOON_WINDOW,
    EXPECTATION_STATUSES,
    OPEN_COMMITMENT_STATUSES,
)
from .learning import _one_line, _read_prediction_errors
from .prediction_errors import (
    PREDICTION_ERROR_CAP,
    format_aggregate_lines,
)

# Concern keys the prospective-feedback path mints.
PROSPECTIVE_PREFIX = "prospective:"

# Deferral item statuses that are still open (awaiting revisit or
# past it); answered/released are closed records.
OPEN_DEFERRAL_STATUSES = ("deferred", "overdue")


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
    """``repr`` for malformed-input messages that cannot itself leak
    (learning.py discipline)."""
    try:
        text = repr(value)
    except (RecursionError, ValueError):
        return f"<{type(value).__name__}>"
    if len(text) > 200:
        return text[:197] + "..."
    return text


def _require_map(state, *keys) -> dict:
    node = state
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            raise ValueError(
                f"malformed store: missing {'/'.join(keys)} section — "
                f"the writers always write it, so a missing section "
                f"is corruption, not an empty store")
        node = node[key]
    if not isinstance(node, dict):
        raise ValueError(
            f"malformed store: {'/'.join(keys)} is not an object "
            f"(got {type(node).__name__})")
    return node


# Raw payload sections this report reads, as key paths. The CLI
# pre-validates these on the stored payload BEFORE constructing
# the subject: the engine loader silently rebuilds a missing or
# falsy continuity/commitments/expectations/concerns section as
# empty, so validating only the inspect() snapshot would print a
# full measured-zero report over a corrupted store — the quiet
# zero the spec forbids. Empty leaf maps ({}) are writer shape
# and pass; a missing, falsy, or wrong-typed section does not
# (an empty engine/endogenous/continuity fails on its missing
# leaf). engine/tick is checked too: the loader defaults a
# missing tick to 0, the same quiet-zero class, and a tick beyond
# writer range is corruption (see prospection_report).
_RAW_PAYLOAD_SECTIONS = (
    ("engine",),
    ("engine", "concerns"),
    ("endogenous",),
    ("endogenous", "prospective_levels"),
    ("continuity",),
    ("continuity", "commitments"),
    ("continuity", "expectations"),
)


def validate_raw_payload(payload) -> None:
    """Raise ValueError unless every raw payload section the
    report reads is present and an object, and engine/tick is a
    writer-range tick. Pure check over the parsed payload dict;
    reading the payload (read-only) is the caller's job, and
    I/O-class failures there stay unmasked."""
    if not isinstance(payload, dict):
        raise ValueError(
            f"malformed store: payload is not an object "
            f"(got {type(payload).__name__})")
    for keys in _RAW_PAYLOAD_SECTIONS:
        _require_map(payload, *keys)
    tick = payload["engine"].get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")


def _prospective_levels(levels: dict) -> list:
    """Validated prospective levels, sorted by key. The endogenous
    writer keys levels by open-root key (``commitment:<id>`` /
    ``expectation:<id>``) and stores the lateness error
    ``min(1, age / 12)`` for age >= 1, so every value lies in
    (0, 1]. A level may briefly outlive its root's resolution
    (pruning runs on the temporal projection), so no live-root
    reference is required."""
    rows = []
    for key in levels:
        if (not isinstance(key, str)
                or not (key.startswith("commitment:")
                        or key.startswith("expectation:"))
                or not key.split(":", 1)[1]):
            raise ValueError(
                f"malformed store: prospective level key "
                f"{_safe_repr(key)} is not commitment:<id> / "
                f"expectation:<id> — the writer keys levels by "
                f"open-root key only")
        value = levels[key]
        if not _is_number(value) or not (0.0 < float(value) <= 1.0):
            raise ValueError(
                f"malformed store: prospective level {key!r} "
                f"{_safe_repr(value)} is not a finite number in "
                f"(0, 1] — the writer stores min(1, age / 12) "
                f"for age >= 1")
        rows.append({"key": key, "level": float(value)})
    rows.sort(key=lambda row: row["key"])
    return rows


def _concern_counts(concerns: dict, tick: int) -> dict:
    """Concern total and prospective:-prefixed count, over the
    whole writer shape (key/description/urgency/persistence/
    last_updated_tick; urgency and persistence are clamped
    [0, 1]; last_updated_tick in [0, tick])."""
    prospective = 0
    for key in concerns:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: concern key {_safe_repr(key)} "
                f"is not a non-empty string")
        concern = concerns[key]
        if not isinstance(concern, dict):
            raise ValueError(
                f"malformed store: concern {key!r} is not an "
                f"object (got {_safe_repr(concern)})")
        for field in ("key", "description", "urgency",
                      "persistence", "last_updated_tick"):
            if field not in concern:
                raise ValueError(
                    f"malformed store: concern {key!r} is missing "
                    f"its {field!r} writer field")
        if concern["key"] != key:
            raise ValueError(
                f"malformed store: concern {key!r} carries a "
                f"serialized 'key' {_safe_repr(concern['key'])} "
                f"that disagrees with its map key")
        if not isinstance(concern["description"], str):
            raise ValueError(
                f"malformed store: concern {key!r} has a "
                f"non-string 'description' "
                f"(got {_safe_repr(concern['description'])})")
        for field in ("urgency", "persistence"):
            value = concern[field]
            if not _is_number(value) or not (0.0 <= float(value) <= 1.0):
                raise ValueError(
                    f"malformed store: concern {key!r} {field!r} "
                    f"{_safe_repr(value)} is not a finite number "
                    f"in [0, 1] — the writers clamp it")
        updated = concern["last_updated_tick"]
        if not _is_int(updated) or not (0 <= updated <= tick):
            raise ValueError(
                f"malformed store: concern {key!r} "
                f"'last_updated_tick' {_safe_repr(updated)} is "
                f"not an integer in [0, {tick}]")
        if key.startswith(PROSPECTIVE_PREFIX):
            prospective += 1
    return {"total": len(concerns), "prospective": prospective}


def _commitment_counts(commitments: dict, tick: int) -> dict:
    """Commitment counts by status, due-soon (goals.py definition),
    and nearest due tick among open/overdue, over the whole writer
    shape. Open/overdue carry outcome/resolved_tick None; kept/
    broken/released carry an outcome string and a resolved_tick
    in [created_tick, tick]."""
    by_status = {status: 0 for status in COMMITMENT_STATUSES}
    due_soon = 0
    nearest_due = None
    for key in commitments:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: commitment key "
                f"{_safe_repr(key)} is not a non-empty string")
        item = commitments[key]
        if not isinstance(item, dict):
            raise ValueError(
                f"malformed store: commitment {key!r} is not an "
                f"object (got {_safe_repr(item)})")
        for field in ("id", "actor", "description", "beneficiary",
                      "created_tick", "due_tick", "importance",
                      "evidence_ids", "status", "outcome",
                      "resolved_tick"):
            if field not in item:
                raise ValueError(
                    f"malformed store: commitment {key!r} is "
                    f"missing its {field!r} writer field")
        if item["id"] != key:
            raise ValueError(
                f"malformed store: commitment {key!r} carries a "
                f"serialized 'id' {_safe_repr(item['id'])} that "
                f"disagrees with its map key")
        for field in ("actor", "description", "beneficiary"):
            if not isinstance(item[field], str):
                raise ValueError(
                    f"malformed store: commitment {key!r} has a "
                    f"non-string {field!r} "
                    f"(got {_safe_repr(item[field])})")
        created = item["created_tick"]
        if not _is_int(created) or not (0 <= created <= tick):
            raise ValueError(
                f"malformed store: commitment {key!r} "
                f"'created_tick' {_safe_repr(created)} is not an "
                f"integer in [0, {tick}]")
        due = item["due_tick"]
        # Any integer is writer-producible: `mind intend --due N`
        # stores tick + N for any argparse int N, negative (already
        # late) or huge included. The report's commitment math is
        # integer-only (due-soon subtraction, nearest-due print),
        # so no bound is needed and none is imposed — rejecting
        # writer-produced state would be a false positive.
        if due is not None and not _is_int(due):
            raise ValueError(
                f"malformed store: commitment {key!r} 'due_tick' "
                f"{_safe_repr(due)} is neither None nor an "
                f"integer")
        importance = item["importance"]
        if (not _is_number(importance)
                or not (0.0 <= float(importance) <= 1.0)):
            raise ValueError(
                f"malformed store: commitment {key!r} "
                f"'importance' {_safe_repr(importance)} is not a "
                f"finite number in [0, 1] — the writer clamps it")
        evidence = item["evidence_ids"]
        if (not isinstance(evidence, (list, tuple))
                or not all(isinstance(m, str) and m for m in evidence)
                or len(set(evidence)) != len(evidence)):
            raise ValueError(
                f"malformed store: commitment {key!r} "
                f"'evidence_ids' {_safe_repr(evidence)} is not a "
                f"list of distinct non-empty ids")
        status = item["status"]
        if not isinstance(status, str) or status not in by_status:
            raise ValueError(
                f"malformed store: commitment {key!r} has "
                f"unknown 'status' {_safe_repr(status)}")
        outcome = item["outcome"]
        resolved = item["resolved_tick"]
        if status in OPEN_COMMITMENT_STATUSES:
            if outcome is not None or resolved is not None:
                raise ValueError(
                    f"malformed store: {status} commitment {key!r} "
                    f"carries outcome/resolved_tick — an open "
                    f"commitment is unresolved")
        else:
            if not isinstance(outcome, str):
                raise ValueError(
                    f"malformed store: {status} commitment {key!r} "
                    f"has no string 'outcome' "
                    f"(got {_safe_repr(outcome)})")
            if (not _is_int(resolved)
                    or not (created <= resolved <= tick)):
                raise ValueError(
                    f"malformed store: {status} commitment {key!r} "
                    f"'resolved_tick' {_safe_repr(resolved)} is "
                    f"not an integer in [created_tick, {tick}]")
        by_status[status] += 1
        if (status == "open" and due is not None
                and due - tick <= DUE_SOON_WINDOW):
            due_soon += 1
        if status in OPEN_COMMITMENT_STATUSES and due is not None:
            if nearest_due is None or due < nearest_due:
                nearest_due = due
    return {
        "by_status": by_status,
        "open": by_status["open"] + by_status["overdue"],
        "due_soon": due_soon,
        "nearest_due_tick": nearest_due,
        "total": sum(by_status.values()),
    }


def _expectation_stats(expectations: dict, tick: int) -> dict:
    """Expectation counts by status, lead-time stats, and
    resolved-after-due count, over the whole writer shape
    (learning.py status-coherence discipline). Lead time is
    due - created over expectations carrying a due tick; the
    stats are None — undefined, never a quiet zero — when none
    does."""
    by_status = {status: 0 for status in EXPECTATION_STATUSES}
    leads = []
    resolved_after_due = 0
    for key in expectations:
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"malformed store: expectation key "
                f"{_safe_repr(key)} is not a non-empty string")
        item = expectations[key]
        if not isinstance(item, dict):
            raise ValueError(
                f"malformed store: expectation {key!r} is not an "
                f"object (got {_safe_repr(item)})")
        for field in ("id", "proposition", "created_tick",
                      "due_tick", "confidence", "source_record_ids",
                      "status", "outcome", "prediction_error",
                      "resolved_tick"):
            if field not in item:
                raise ValueError(
                    f"malformed store: expectation {key!r} is "
                    f"missing its {field!r} writer field")
        if item["id"] != key:
            raise ValueError(
                f"malformed store: expectation {key!r} carries a "
                f"serialized 'id' {_safe_repr(item['id'])} that "
                f"disagrees with its map key")
        if (not isinstance(item["proposition"], str)
                or not item["proposition"].strip()):
            raise ValueError(
                f"malformed store: expectation {key!r} has no "
                f"non-empty string 'proposition' "
                f"(got {_safe_repr(item['proposition'])})")
        created = item["created_tick"]
        if not _is_int(created) or not (0 <= created <= tick):
            raise ValueError(
                f"malformed store: expectation {key!r} "
                f"'created_tick' {_safe_repr(created)} is not an "
                f"integer in [0, {tick}]")
        due = item["due_tick"]
        # Unlike commitments, no writer takes a user-supplied
        # expectation due offset: writers store tick + a bounded
        # ttl, so a due_tick beyond writer range (bit_length > 63,
        # the sidecar scan's bound) is corruption. Rejecting it
        # here (with created_tick bounded by the likewise-bounded
        # store tick) keeps every lead in writer range; the mean
        # itself is an exact Fraction, so no float rounding or
        # OverflowError can leak from it at the bound.
        if due is not None and (not _is_int(due) or due < 0
                                or due.bit_length() > 63):
            raise ValueError(
                f"malformed store: expectation {key!r} 'due_tick' "
                f"{_safe_repr(due)} is neither None nor a "
                f"non-negative integer in writer range")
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
        if not isinstance(status, str) or status not in by_status:
            raise ValueError(
                f"malformed store: expectation {key!r} has "
                f"unknown 'status' {_safe_repr(status)}")
        outcome = item["outcome"]
        prediction_error = item["prediction_error"]
        resolved = item["resolved_tick"]
        if status == "pending":
            if (outcome is not None or prediction_error is not None
                    or resolved is not None):
                raise ValueError(
                    f"malformed store: pending expectation {key!r} "
                    f"carries outcome/prediction_error/"
                    f"resolved_tick — a pending expectation is "
                    f"unresolved")
        else:
            if (not _is_int(resolved)
                    or not (created <= resolved <= tick)):
                raise ValueError(
                    f"malformed store: {status} expectation "
                    f"{key!r} 'resolved_tick' "
                    f"{_safe_repr(resolved)} is not an integer in "
                    f"[created_tick, {tick}]")
            expected_error = (1.0 - float(confidence)
                              if status == "confirmed"
                              else float(confidence))
            if (not _is_number(prediction_error)
                    or not (0.0 <= float(prediction_error) <= 1.0)
                    or abs(float(prediction_error) - expected_error)
                    > 1e-9):
                raise ValueError(
                    f"malformed store: {status} expectation "
                    f"{key!r} 'prediction_error' "
                    f"{_safe_repr(prediction_error)} is not the "
                    f"writer value coherent with confidence "
                    f"{_safe_repr(confidence)}")
            if status == "expired":
                if outcome is not None:
                    raise ValueError(
                        f"malformed store: expired expectation "
                        f"{key!r} carries an outcome "
                        f"{_safe_repr(outcome)} — expiry leaves "
                        f"it None")
            elif (not isinstance(outcome, str)
                    or not outcome.strip()):
                raise ValueError(
                    f"malformed store: {status} expectation "
                    f"{key!r} has no non-empty string 'outcome' "
                    f"(got {_safe_repr(outcome)})")
        by_status[status] += 1
        if due is not None:
            leads.append(due - created)
            if resolved is not None and resolved > due:
                resolved_after_due += 1
    return {
        "by_status": by_status,
        "total": sum(by_status.values()),
        "lead_count": len(leads),
        "lead_min": min(leads) if leads else None,
        "lead_max": max(leads) if leads else None,
        # Exact rational mean: a float mean of a single lead at
        # the writer bound (2**63 - 1) rounds to 2**63, above
        # lead_max, and the printed mean would disagree with
        # min/max. Fraction keeps the mean inside [min, max]
        # and formats exactly (3 -> "3.00", bound -> "...807.00").
        "lead_mean": (Fraction(sum(leads), len(leads))
                      if leads else None),
        "resolved_after_due": resolved_after_due,
    }


def _read_sidecar_json(path, label):
    """Parsed sidecar JSON, or None when absent. Duplicate keys
    reject (json's last-wins would silently override), non-finite
    constants reject, and any non-finite float or absurd integer
    anywhere in the tree rejects — before a lenient downstream
    loader can leak OverflowError/RecursionError on it."""
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        return None

    def no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=no_duplicate_keys,
            parse_constant=no_constants)
    except (ValueError, OSError, RecursionError) as exc:
        raise ValueError(
            f"malformed {label} sidecar at {path}: {exc}") from exc
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, float):
            if not math.isfinite(node):
                raise ValueError(
                    f"malformed {label} sidecar at {path}: "
                    f"non-finite value")
        elif isinstance(node, int) and not isinstance(node, bool):
            if node.bit_length() > 63:
                raise ValueError(
                    f"malformed {label} sidecar at {path}: "
                    f"integer out of writer range")
    return data


# Exact writer shapes for the deferrals sidecar (deferrals.py).
_DEFERRAL_BUCKET_FIELDS = frozenset({
    "gate", "revisit_window", "escalation_threshold",
    "escalation_step", "forgotten_penalty",
    "forgotten_penalty_cap", "forgotten"})
_DEFERRAL_ITEM_FIELDS = frozenset({
    "prompt_id", "bucket", "text", "urgency", "defer_count",
    "priority", "revisit_tick", "status", "deferred_tick",
    "reminder_id", "history"})
_DEFERRAL_RELEASE_FIELDS = frozenset({
    "prompt_id", "bucket", "tick", "reason", "reminder_id"})
_DEFERRAL_DECISION_FIELDS = frozenset({
    "tick", "action", "bucket", "detail", "reason"})


def _read_deferrals(path, tick: int) -> dict:
    """Open deferral items across buckets, or the defined absent
    state. Exact-shape and future-tick checks run here; the deep
    field validation is the existing deferrals machinery's
    (``DeferralTracker`` construction only reads)."""
    absent = {"present": False, "open_items": 0, "buckets": 0,
              "total_items": 0}
    data = _read_sidecar_json(path, "deferrals")
    if data is None:
        return absent
    path = Path(path)

    def bad(why):
        raise ValueError(f"malformed deferrals sidecar at {path}: {why}")

    if not isinstance(data, dict):
        bad(f"expected a JSON object, got {type(data).__name__}")
    if set(data) != {"buckets", "items", "releases", "decisions"}:
        bad("top level must have exactly 'buckets', 'items', "
            "'releases', 'decisions' — the writer emits no other "
            "section")
    buckets, items = data["buckets"], data["items"]
    releases, decisions = data["releases"], data["decisions"]
    if not isinstance(buckets, dict):
        bad("'buckets' is not an object")
    for name, cfg in buckets.items():
        if not isinstance(cfg, dict) or set(cfg) != _DEFERRAL_BUCKET_FIELDS:
            bad(f"bucket {name!r} fields are not exactly the "
                f"writer shape")
    if not isinstance(items, dict):
        bad("'items' is not an object")
    for pid, item in items.items():
        if not isinstance(item, dict) or set(item) != _DEFERRAL_ITEM_FIELDS:
            bad(f"item {pid!r} fields are not exactly the writer "
                f"shape")
        deferred = item["deferred_tick"]
        if _is_int(deferred) and deferred > tick:
            bad(f"item {pid!r} 'deferred_tick' {deferred} is "
                f"after the store tick {tick}")
        # History entries: the deferrals machinery only checks
        # that history is a list, so exact writer shape is checked
        # here — {tick, action} or {tick, action, note} (note only
        # when settle() was given one), tick in [0, store tick],
        # action/note non-empty strings.
        history = item["history"]
        if not isinstance(history, list):
            bad(f"item {pid!r} 'history' is not a list")
        for entry in history:
            if (not isinstance(entry, dict)
                    or set(entry) not in ({"tick", "action"},
                                          {"tick", "action",
                                           "note"})):
                bad(f"item {pid!r} history entry "
                    f"{_safe_repr(entry)} is not exactly "
                    f"{{tick, action[, note]}} — the writer shape")
            entry_tick = entry["tick"]
            if not _is_int(entry_tick) or not (0 <= entry_tick <= tick):
                bad(f"item {pid!r} history tick "
                    f"{_safe_repr(entry_tick)} is not an integer "
                    f"in [0, {tick}]")
            if (not isinstance(entry["action"], str)
                    or not entry["action"]):
                bad(f"item {pid!r} history 'action' "
                    f"{_safe_repr(entry['action'])} is not a "
                    f"non-empty string")
            if "note" in entry and (not isinstance(entry["note"], str)
                                    or not entry["note"]):
                bad(f"item {pid!r} history 'note' "
                    f"{_safe_repr(entry['note'])} is not a "
                    f"non-empty string")
    for label, rows, fields in (
            ("release", releases, _DEFERRAL_RELEASE_FIELDS),
            ("decision", decisions, _DEFERRAL_DECISION_FIELDS)):
        if not isinstance(rows, list):
            bad(f"'{label}s' is not a list")
        for row in rows:
            if not isinstance(row, dict) or set(row) != fields:
                bad(f"{label} fields are not exactly the writer "
                    f"shape")
            row_tick = row["tick"]
            if _is_int(row_tick) and row_tick > tick:
                bad(f"{label} tick {row_tick} is after the store "
                    f"tick {tick}")
    try:
        tracker = DeferralTracker(path)
    except ValueError:
        raise
    except (KeyError, TypeError, AttributeError, OverflowError,
            RecursionError) as exc:
        raise ValueError(
            f"malformed deferrals sidecar at {path}: {exc}") from exc
    tracker_items = tracker.data["items"]
    return {
        "present": True,
        "open_items": sum(
            1 for item in tracker_items.values()
            if item["status"] in OPEN_DEFERRAL_STATUSES),
        "buckets": len(tracker.data["buckets"]),
        "total_items": len(tracker_items),
    }


def _read_ema_expectations(path, tick: int) -> dict:
    """EMA expectation entry count and maxima, or the defined
    absent state. Read directly, never through the lenient
    tracker loader (it accepts negative counts, out-of-range
    EMAs, extra fields, and duplicate keys). Writer domain:
    ``{"entries": {kind|tags: {ema, count, last_tick}}}``, ema a
    valence EMA in [-1, 1], count >= 1, last_tick in [0, tick],
    at most SIDECAR_CAP entries."""
    absent = {"present": False, "entries": 0, "max_count": None,
              "max_last_tick": None}
    data = _read_sidecar_json(path, "expectations")
    if data is None:
        return absent
    path = Path(path)

    def bad(why):
        raise ValueError(
            f"malformed expectations sidecar at {path}: {why}")

    if not isinstance(data, dict) or set(data) != {"entries"}:
        bad("expected exactly {'entries': {...}} — the writer "
            "emits no other section")
    entries = data["entries"]
    if not isinstance(entries, dict):
        bad("'entries' is not an object")
    if len(entries) > EMA_SIDECAR_CAP:
        bad(f"{len(entries)} entries exceeds the retained cap "
            f"{EMA_SIDECAR_CAP}")
    max_count = None
    max_last_tick = None
    for key, rec in entries.items():
        if (not isinstance(key, str) or "|" not in key
                or not key.split("|", 1)[0]):
            bad(f"entry key {_safe_repr(key)} is not kind|tags")
        if not isinstance(rec, dict) or set(rec) != {
                "ema", "count", "last_tick"}:
            bad(f"entry {key!r} fields are not exactly "
                f"ema/count/last_tick")
        ema = rec["ema"]
        if not _is_number(ema) or not (-1.0 <= float(ema) <= 1.0):
            bad(f"entry {key!r} 'ema' {_safe_repr(ema)} is not a "
                f"finite number in [-1, 1] — a valence EMA")
        count = rec["count"]
        if not _is_int(count) or count < 1:
            bad(f"entry {key!r} 'count' {_safe_repr(count)} is "
                f"not a positive integer")
        last_tick = rec["last_tick"]
        if not _is_int(last_tick) or not (0 <= last_tick <= tick):
            bad(f"entry {key!r} 'last_tick' "
                f"{_safe_repr(last_tick)} is not an integer in "
                f"[0, {tick}]")
        max_count = count if max_count is None else max(max_count, count)
        max_last_tick = (last_tick if max_last_tick is None
                         else max(max_last_tick, last_tick))
    return {"present": True, "entries": len(entries),
            "max_count": max_count, "max_last_tick": max_last_tick}


def prospection_report(state: dict, *, prediction_path=None,
                       deferrals_path=None,
                       expectations_path=None) -> dict:
    """The prospection report from one inspect() snapshot plus the
    prediction-errors, deferrals, and EMA-expectations sidecar
    paths.

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store or sidecar raises ValueError
    before any partial report. Nothing is written: calling this
    twice returns equal dicts and leaves every sidecar
    byte-identical, and a fresh store (no sidecars) reports
    defined empty state without minting one.

    Undefined values are None, never a quiet zero:
    ``commitments.nearest_due_tick`` with no due-carrying open
    commitment, expectation lead stats with no due-carrying
    expectation, the prediction window rate at zero events, and
    EMA maxima with no entries.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    # The tick increments by one per tick, so a tick beyond writer
    # range (bit_length > 63, the sidecar scan's bound) is
    # corruption. Bounding it here also bounds every created/
    # resolved/last-updated tick validated against it below — an
    # unbounded tick would let a huge created_tick reach the
    # lead-time stats instead of this ValueError.
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")
    levels = _require_map(state, "endogenous", "prospective_levels")
    concerns = _require_map(state, "engine", "concerns")
    commitments = _require_map(state, "continuity", "commitments")
    expectations = _require_map(state, "continuity", "expectations")

    prospective = _prospective_levels(levels)
    concern_counts = _concern_counts(concerns, tick)
    commitment_counts = _commitment_counts(commitments, tick)
    expectation_stats = _expectation_stats(expectations, tick)
    deferrals = _read_deferrals(deferrals_path, tick)
    # Duplicate-key / non-finite pre-scan before the strict reader
    # (which shares learning.py's discipline but not its hook).
    _read_sidecar_json(prediction_path, "prediction-errors")
    predictions = _read_prediction_errors(prediction_path, tick)
    ema = _read_ema_expectations(expectations_path, tick)

    return {
        "tick": tick,
        "prospective_levels": prospective,
        "prospective_level_count": len(prospective),
        "concerns": concern_counts,
        "commitments": commitment_counts,
        "expectations": expectation_stats,
        "deferrals": deferrals,
        "predictions": predictions,
        "ema_expectations": ema,
    }


def format_prospection_report(rep: dict) -> str:
    """The report as deterministic text: identical store + sidecars
    -> byte-identical text. One prospective level per line, keys
    escaped so an embedded newline cannot break the line."""
    lines = [f"prospection (tick {rep['tick']}) — read-only"]
    lines.append(
        "  scope (Article 18): whether possible futures influence "
        "present preparation — anticipatory consequences, not "
        "future-mentioning prose")
    if rep["prospective_level_count"] == 0:
        lines.append(
            "  prospective levels: none — 0 measured "
            "(endogenous.prospective_levels is empty)")
    else:
        lines.append(
            f"  prospective levels: "
            f"{rep['prospective_level_count']} measured")
        for row in rep["prospective_levels"]:
            lines.append(
                f"    {_one_line(row['key'])}: level "
                f"{row['level']:.4f}")
    concerns = rep["concerns"]
    lines.append(
        f"  concerns: {concerns['total']} total, "
        f"{concerns['prospective']} prospective:-prefixed")
    comms = rep["commitments"]
    by_status = comms["by_status"]
    nearest = comms["nearest_due_tick"]
    nearest_text = (
        f"nearest due tick {nearest}" if nearest is not None
        else "nearest due tick: none — no open commitment carries "
             "a due tick")
    lines.append(
        f"  commitments: {comms['open']} open "
        f"({by_status['open']} open, {by_status['overdue']} "
        f"overdue), {comms['due_soon']} due-soon, "
        f"{by_status['kept']} kept, {by_status['broken']} broken, "
        f"{by_status['released']} released "
        f"({comms['total']} total); {nearest_text}")
    exp = rep["expectations"]
    exp_status = exp["by_status"]
    lines.append(
        f"  expectations: {exp_status['pending']} pending, "
        f"{exp_status['confirmed']} confirmed, "
        f"{exp_status['violated']} violated, "
        f"{exp_status['expired']} expired ({exp['total']} total)")
    if exp["lead_count"] == 0:
        lines.append(
            "    lead time (due - created): undefined — no "
            "expectation carries a due tick")
    else:
        lines.append(
            f"    lead time (due - created) over "
            f"{exp['lead_count']} due-carrying expectations: "
            f"min {exp['lead_min']}, max {exp['lead_max']}, "
            f"mean {exp['lead_mean']:.2f} ticks")
    lines.append(
        f"    resolved after due: {exp['resolved_after_due']}")
    deferrals = rep["deferrals"]
    if not deferrals["present"]:
        lines.append(
            "  deferral buckets: none — no deferrals sidecar; "
            "open items undefined-as-absent, nothing minted")
    else:
        lines.append(
            f"  deferral buckets: {deferrals['open_items']} open "
            f"items across {deferrals['buckets']} buckets "
            f"({deferrals['total_items']} total items)")
    pred = rep["predictions"]
    if not pred["present"]:
        lines.append(
            "  prediction-error traces: none — no "
            "prediction-errors sidecar; trace rate undefined; "
            "error distribution undefined")
    else:
        lines.append(
            f"  prediction-error traces: "
            f"{pred['prediction_carrying_events']} "
            f"prediction-carrying events; suprathreshold traces: "
            f"{pred['traces']} recorded (retained; the sidecar "
            f"keeps only the last {PREDICTION_ERROR_CAP} traces, "
            f"so this is not a lifetime count)")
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
    ema = rep["ema_expectations"]
    if not ema["present"]:
        lines.append(
            "  EMA expectation entries: none — no expectations "
            "sidecar")
    elif ema["entries"] == 0:
        lines.append(
            "  EMA expectation entries: 0 measured; max count "
            "and max last_tick undefined — no entries")
    else:
        lines.append(
            f"  EMA expectation entries: {ema['entries']} "
            f"measured; max count {ema['max_count']}, max "
            f"last_tick {ema['max_last_tick']}")
    lines.append(
        "  gaps: pre-deadline resource allocation: not measured; "
        "contingency-plan response: not measured")
    lines.append(
        "  note: future-mentioning prose is not counted as "
        "prospection; these counts are bookkeeping over existing "
        "signals, not evidence of felt anticipation, and no "
        "anxiety/dread claim is made")
    return "\n".join(lines) + "\n"
