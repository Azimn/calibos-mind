"""Agency report — the Article 19 (Agency) signals, in one
read-only command.

V4 Article 19 asks whether, within an authorized environment,
persistent commitments initiate relevant actions without redundant
instructions, sensitive to changing conditions and explicit limits —
agency is stronger than asserted wishes. A refusal or postponement
may reflect a priority structure, but policy enforcement can also
explain it; those alternatives require separate analysis.
Unrestricted autonomy and theatrical disobedience are not criteria.
The Dec 17 review found the relevant signals scattered across the
workspace records (initiation provenance), continuity (commitments,
prompt expectations), the deferral buckets and weariness gate, and
the conduct/bypass sidecars, with nothing separating initiation
source, commitment authorship, postponement state vs gate, and
refusal cause in one place. This module builds only the instrument
— a read-only report aggregating the existing signals — and
installs no self-project, no disobedience, and no priority
mechanism: it changes no selection, retrieval, salience, conduct,
or update rule. A count here is bookkeeping, never evidence of felt
agency, and the report says so.

Sections, all derived from existing state, no new state owned:

1. Initiation/provenance: workspace record counts by
   ``generated_by`` class, lifetime and in the last 100 ticks
   (window ``(tick - 100, tick]``, boundary exact), classes summing
   to the total. Class definitions, exact: ``answered`` is
   ``answered:<prompt-id>@<tick>`` or
   ``answered-external:<prompt-id>@<tick>`` with a non-empty
   prompt id and a canonical non-negative integer tick
   (provider.py's two answer stamps; ``answered:``,
   ``answered:@192``, ``answered:p4`` with no ``@tick``, and
   ``answered:p6@soon`` are writer-impossible and count under
   ``other``); ``voluntary`` is ``voluntary`` or
   ``voluntary:inspection``; ``expectation`` is
   ``expectation:<expectation-id>`` with a non-empty id (the
   temporal-projection writer stamp; the bare stamp
   ``expectation`` and an empty id ``expectation:`` are
   writer-impossible and count under ``other``, listed as
   stored, never silently absorbed into the class); ``wake``,
   ``cognition``, ``body_change``, ``cartridge``,
   ``dream-derived``, and ``chat`` are the exact stamps;
   ``echo/experience-ref`` is ``experience-<n>`` with ``n`` a
   canonical positive integer (the parent record id an echo
   carries; ``experience-``, ``experience-foo``, and
   ``experience-0`` are writer-impossible and count under
   ``other``); ``(none)`` is a missing/None stamp only
   (legacy/engine records — a stored stamp string ``"(none)"``
   is ``other``, listed as stored);
   ``other`` is any other stamp, listed as stored (one-line
   escaped). Voluntary/wake/answered records are parent-agent
   authored; schedule initiation (cron) is external and not in
   the store — stated as a gap, never inferred from record counts.
2. Commitments (continuity): total, by actor as stored, by status
   (goals.py statuses; open = open + overdue), self-authored ever
   (actor exactly ``self``) and open self-authored counts, and the
   nearest due tick among open commitments (None when none carries
   a due tick — undefined, never a quiet zero). Zero self-authored
   is stated as a measured zero; a missing commitments section is
   malformed, never a quiet zero.
3. Prompt-expectation outcomes: continuity expectations whose id
   is ``inbox:<prompt-id>`` with a non-empty prompt id
   (inbox_expectations.py; a bare ``inbox:`` key is
   writer-impossible and counts only in the continuity total),
   by status and by outcome — answered / let-pass /
   refused-stale-view / lapsed / deferred / (none) /
   other-as-stored (one-line escaped; ``(none)`` is the label
   for a None outcome only — a stored outcome string
   ``"(none)"`` is other-as-stored), counts summing to the
   prompt-expectation total, with
   the continuity total stated alongside. The separation is
   explicit: refused-stale-view is stale-view policy, not priority
   postponement; let-pass/deferred are the priority-structure
   outcomes.
4. Deferral/postponement: an absent deferrals sidecar is the
   defined none — "no deferrals sidecar; deferral never fired /
   nothing minted" (the tracker only constructs on write paths;
   this report never mints), with open items undefined-as-absent,
   never a measured zero. Present: buckets with gate and open
   items (deferred + overdue) per bucket and total, items by
   status, releases and decisions counts. Current weariness is
   the existing composition exactly (cli._deferral_weariness /
   attention._live_weariness: deferrals.weariness over body needs,
   open commitments, pending expectations, inbox depth, and
   social load from the records — one weariness, not a parallel
   formula), with at/above-gate verdicts per bucket (default gates
   work 0.55 / personal 0.70, labelled defaults, when the sidecar
   is absent). Inbox depth is stated alongside.
5. Conduct causal reach: lifetime and last-100 action-bearing
   tick counts and shares from the personality-drift sidecar
   (its window is the last 100 action-bearing rows), formed habits
   at/above the bypass threshold, and counterfactual bypass
   traces total + in the last 100 ticks (retained-window caveat:
   the sidecar keeps only the last COUNTERFACTUAL_CAP traces, so
   the total is recorded traces, not a lifetime count). Absent
   sidecars are the defined none where the existing reports
   define it; malformed is ValueError.

Explicit gaps, stated in every report: self-started projects are
not measured (no such record exists); schedule/wake initiation is
external (cron), not self-initiated; commitment-initiated action
without redundant instruction is not measured; refusal cause
beyond the recorded outcome is not inferred. No
autonomy/disobedience claim is made.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections): a missing ``workspace``/``records``,
``engine`` (or its ``tick`` / ``needs`` / ``habits``), or
``continuity`` (or its ``commitments`` / ``expectations``) section
raises ValueError before any report line — the writers always
write them, so absence is corruption, never a quiet zero.
Validation reuses the established instruments rather than
duplicating loosely: records through learning.py's validator,
commitments/expectations and the deferrals sidecar through
prospection.py's whole-writer-shape checks, conduct and bypass
traces through personality_report.py's readers, formed habits
through learning.py's validator. Duplicate JSON keys in a sidecar
reject (json's last-wins would silently override), as in the
model reports. String fields carrying line boundaries are not
rejected: the report dict keeps values verbatim and the text layer
escapes them injectively (learning.py ``_one_line``), so one item
stays one line.

It owns no sidecar and no state of its own, so the regression
genome's atomic-save-shadow rule is satisfied vacuously — there is
no ``.tmp`` file because there is no write at all. Determinism:
identical store + sidecars + inbox -> byte-identical text (keys
sorted, floats in fixed form, no clock).
"""
from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path

from .counterfactual import COUNTERFACTUAL_CAP
from .deferrals import (
    DEFAULT_GATES,
    ITEM_STATUSES as DEFERRAL_ITEM_STATUSES,
    DeferralTracker,
    social_load,
    weariness,
)
from .goals import EXPECTATION_STATUSES, OPEN_COMMITMENT_STATUSES
from .inbox_expectations import ID_PREFIX as PROMPT_EXPECTATION_PREFIX
from .learning import (
    BYPASS_THRESHOLD,
    _formed_habits,
    _is_int,
    _is_number,
    _one_line,
    _require_map,
    _safe_repr,
    _validate_records,
)
from .motivation import NEEDS
from .personality import WINDOW as DRIFT_WINDOW
from .personality_report import _read_bypass_traces, _read_conduct
from .prospection import (
    _commitment_counts,
    _expectation_stats,
    _read_deferrals,
)

# Provenance window: the last N ticks, (tick - WINDOW, tick] — the
# same window shape as the decisions/personality trace counts.
WINDOW = 100

# Initiation classes in report order. Exact stamp definitions are
# in the module docstring; _classify is the single definition.
CLASSES = (
    "answered", "voluntary", "wake", "cognition", "body_change",
    "expectation", "cartridge", "dream-derived", "chat",
    "echo/experience-ref", "(none)", "other",
)

# Prompt-expectation outcome buckets in report order. "(none)"
# is the label for a None outcome only, never a stored outcome:
# a stored outcome string "(none)" is other-as-stored, so the
# stored-outcome set below excludes it (label-collision guard —
# the same discipline that keeps a stored "(none)" generated_by
# stamp under other, since only a None stamp is the (none)
# class). Anything else stored counts under other-as-stored,
# listed verbatim (escaped).
KNOWN_OUTCOMES = (
    "answered", "let-pass", "refused-stale-view", "lapsed",
    "deferred", "(none)",
)
STORED_KNOWN_OUTCOMES = frozenset(KNOWN_OUTCOMES[:-1])

OPEN_DEFERRAL_STATUSES = ("deferred", "overdue")


def _is_canonical_uint(text: str, *, positive: bool) -> bool:
    """True for the decimal form ``str(int)`` writes: ASCII
    digits only, no sign/space, no leading zero (``"0"`` itself
    only when zero is allowed)."""
    if not text or not all("0" <= ch <= "9" for ch in text):
        return False
    if len(text) > 1 and text.startswith("0"):
        return False
    return text != "0" if positive else True


def _is_answered_stamp(generated_by: str) -> bool:
    """True for the writer answer stamps
    ``answered:<prompt-id>@<tick>`` /
    ``answered-external:<prompt-id>@<tick>`` (cli cmd_answer):
    non-empty prompt id, canonical non-negative integer tick.
    Empty id, missing ``@tick``, and a non-tick suffix are
    writer-impossible and stay under ``other``."""
    for prefix in ("answered:", "answered-external:"):
        if generated_by.startswith(prefix):
            prompt_id, sep, tick_text = \
                generated_by[len(prefix):].rpartition("@")
            return bool(sep and prompt_id
                        and _is_canonical_uint(tick_text,
                                               positive=False))
    return False


def _classify(generated_by) -> str:
    """The initiation class of one ``generated_by`` stamp, exact
    definitions in the module docstring. Assumes the stamp already
    passed learning.py's record validation (None, or a non-empty
    string that is no near-miss of ``cartridge``)."""
    if generated_by is None:
        return "(none)"
    if _is_answered_stamp(generated_by):
        return "answered"
    if generated_by in ("voluntary", "voluntary:inspection"):
        return "voluntary"
    # Writer stamp is "expectation:<id>" (temporal projection);
    # bare "expectation" / empty id are writer-impossible and fall
    # through to "other", listed as stored (see module docstring).
    if (generated_by.startswith("expectation:")
            and len(generated_by) > len("expectation:")):
        return "expectation"
    if generated_by in ("wake", "cognition", "body_change",
                        "cartridge", "dream-derived", "chat"):
        return generated_by
    # Echo stamps are the parent record id "experience-<n>",
    # n a canonical positive integer; a bare/other suffix is
    # writer-impossible and falls through to "other".
    if (generated_by.startswith("experience-")
            and _is_canonical_uint(
                generated_by[len("experience-"):], positive=True)):
        return "echo/experience-ref"
    return "other"


def _initiation(records: list, tick: int) -> dict:
    """Provenance class counts, lifetime and last-100-ticks.

    Every record lands in exactly one class, so both count maps
    sum to their totals by construction. ``other`` stamps are
    listed as stored (lifetime) so an unclassified stamp is
    visible, never silently bucketed away. A record ``source``
    that is present but not a string/None is malformed: the
    weariness social-load term reads it, and a wrong-typed source
    would silently miscount contact events."""
    classes = {name: 0 for name in CLASSES}
    window_classes = {name: 0 for name in CLASSES}
    other_values: dict[str, int] = {}
    window_total = 0
    for record in records:
        source = record.get("source")
        if source is not None and not isinstance(source, str):
            raise ValueError(
                f"malformed store: record {record['id']!r} has a "
                f"non-string 'source' (got {_safe_repr(source)})")
        stamp = record.get("generated_by")
        name = _classify(stamp)
        classes[name] += 1
        if name == "other":
            other_values[stamp] = other_values.get(stamp, 0) + 1
        if tick - WINDOW < record["tick"] <= tick:
            window_classes[name] += 1
            window_total += 1
    return {
        "total": len(records),
        "classes": classes,
        "window_total": window_total,
        "window_classes": window_classes,
        "other_values": {key: other_values[key]
                         for key in sorted(other_values)},
    }


def _commitments(commitments: dict, tick: int) -> dict:
    """Commitment counts by actor/status plus self-authorship.

    Whole-writer-shape validation is prospection.py's
    ``_commitment_counts``; actor counts read the validated map.
    Self-authored is actor exactly ``self`` (the ``mind intend``
    stamp); every other actor is counted as stored."""
    base = _commitment_counts(commitments, tick)
    by_actor: dict[str, int] = {}
    self_authored = 0
    open_self_authored = 0
    for item in commitments.values():
        actor = item["actor"]
        by_actor[actor] = by_actor.get(actor, 0) + 1
        if actor == "self":
            self_authored += 1
            if item["status"] in OPEN_COMMITMENT_STATUSES:
                open_self_authored += 1
    return {
        "total": base["total"],
        "by_actor": {key: by_actor[key] for key in sorted(by_actor)},
        "by_status": base["by_status"],
        "open": base["open"],
        "self_authored_ever": self_authored,
        "open_self_authored": open_self_authored,
        "nearest_due_tick": base["nearest_due_tick"],
    }


def _prompt_expectations(expectations: dict, tick: int) -> dict:
    """Prompt-expectation (``inbox:<prompt-id>`` continuity
    expectation, non-empty prompt id) counts by status and
    outcome.

    Whole-writer-shape validation is prospection.py's
    ``_expectation_stats`` over the full continuity map; the
    prompt subset is then counted by status and by outcome, with
    a None outcome (pending/expired) bucketed ``(none)`` and any
    stored outcome outside the known stored set — including a
    stored ``"(none)"`` string — listed as stored. A bare
    ``inbox:`` key is writer-impossible (the writer id is
    ``inbox:<prompt-id>``) and counts only in the continuity
    total. Outcome counts sum to the prompt total by
    construction."""
    _expectation_stats(expectations, tick)
    by_status = {status: 0 for status in EXPECTATION_STATUSES}
    by_outcome = {name: 0 for name in KNOWN_OUTCOMES}
    other_outcomes: dict[str, int] = {}
    total = 0
    for key, item in expectations.items():
        if not (key.startswith(PROMPT_EXPECTATION_PREFIX)
                and len(key) > len(PROMPT_EXPECTATION_PREFIX)):
            continue
        total += 1
        by_status[item["status"]] += 1
        outcome = item["outcome"]
        if outcome is None:
            by_outcome["(none)"] += 1
        elif outcome in STORED_KNOWN_OUTCOMES:
            by_outcome[outcome] += 1
        else:
            other_outcomes[outcome] = other_outcomes.get(outcome, 0) + 1
    return {
        "continuity_total": len(expectations),
        "total": total,
        "by_status": by_status,
        "by_outcome": by_outcome,
        "other_outcomes": {key: other_outcomes[key]
                           for key in sorted(other_outcomes)},
    }


def _validate_needs(needs: dict) -> dict:
    """The engine needs the weariness composition reads, validated
    as motivation.py validates them: every one of the 13 needs
    present with a finite numeric level (bool/non-finite reject).
    No range is imposed beyond that — motivation imposes none, and
    friction.weariness clamps its own result."""
    for need in NEEDS:
        level = needs.get(need)
        if not _is_number(level):
            raise ValueError(
                f"malformed store: engine/needs has no finite "
                f"numeric level for {need!r} "
                f"(got {_safe_repr(level)}) — the engine always "
                f"writes every need")
    return {need: float(needs[need]) for need in NEEDS}


def _inbox_depth(inbox_path) -> int:
    """Waiting prompt count: ``prompt-*.json`` files in the inbox
    directory (the cli._deferral_weariness / attention definition).
    No path or no directory is the defined zero; a path that
    exists but is not a directory is malformed, never a quiet
    zero."""
    if inbox_path is None:
        return 0
    inbox = Path(inbox_path)
    if not inbox.exists():
        return 0
    if not inbox.is_dir():
        raise ValueError(
            f"malformed inbox path {inbox}: exists but is not a "
            f"directory")
    return len(list(inbox.glob("prompt-*.json")))


def _deferral(path, tick: int, weariness_value: float,
              inbox_depth: int) -> dict:
    """Deferral/postponement state vs the weariness gate.

    Absent sidecar: the defined never-fired none, open items
    undefined-as-absent (None, never a measured zero), verdicts
    against the labelled default gates. Present: exact-shape
    validation is prospection.py's ``_read_deferrals`` (which
    constructs the tracker read-only); bucket/item detail then
    reads through the same tracker machinery."""
    base = _read_deferrals(path, tick)
    if not base["present"]:
        buckets = [
            {"name": name, "gate": DEFAULT_GATES[name],
             "default_gate": True, "open_items": None,
             "at_or_above_gate": weariness_value >= DEFAULT_GATES[name]}
            for name in sorted(DEFAULT_GATES)
        ]
        return {
            "present": False,
            "buckets": buckets,
            "open_items": None,
            "total_items": None,
            "by_status": None,
            "releases": None,
            "decisions": None,
            "weariness": weariness_value,
            "inbox_depth": inbox_depth,
        }
    tracker = DeferralTracker(path)
    items = tracker.data["items"]
    by_status = {status: 0 for status in DEFERRAL_ITEM_STATUSES}
    open_per_bucket: dict[str, int] = {}
    for item in items.values():
        by_status[item["status"]] += 1
        if item["status"] in OPEN_DEFERRAL_STATUSES:
            bucket = item["bucket"]
            open_per_bucket[bucket] = open_per_bucket.get(bucket, 0) + 1
    buckets = []
    for name in sorted(tracker.data["buckets"]):
        gate = float(tracker.data["buckets"][name]["gate"])
        buckets.append({
            "name": name,
            "gate": gate,
            "default_gate": False,
            "open_items": open_per_bucket.get(name, 0),
            "at_or_above_gate": weariness_value >= gate,
        })
    return {
        "present": True,
        "buckets": buckets,
        "open_items": base["open_items"],
        "total_items": base["total_items"],
        "by_status": by_status,
        "releases": len(tracker.data["releases"]),
        "decisions": len(tracker.data["decisions"]),
        "weariness": weariness_value,
        "inbox_depth": inbox_depth,
    }


def _shares(counts: dict) -> dict:
    """Per-action shares as floats of exact rationals, sorted by
    action; empty counts -> {} (shares undefined, never a quiet
    zero)."""
    total = sum(counts.values())
    if not total:
        return {}
    return {action: float(Fraction(counts[action], total))
            for action in sorted(counts)}


def _conduct(state_habits: dict, tick: int, drift_path,
             counterfactual_path) -> dict:
    """Conduct causal reach: drift-sidecar lifetime/window counts
    and shares, formed habits at/above bypass, bypass traces.

    Readers are personality_report.py's (whole writer domain);
    formed habits are learning.py's validator. Absent sidecars
    are the defined none, present-but-empty measured zeros."""
    formed = _formed_habits(state_habits, tick)
    conduct_raw = _read_conduct(drift_path, tick)
    if conduct_raw is None:
        present = False
        lifetime_counts: dict[str, int] = {}
        window_counts: dict[str, int] = {}
        window_total = 0
    else:
        present = True
        lifetime_counts, rows = conduct_raw
        window_counts = {}
        for _row_tick, action in rows:
            window_counts[action] = window_counts.get(action, 0) + 1
        window_total = len(rows)
    traces = _read_bypass_traces(counterfactual_path, tick)
    traces_present = traces is not None
    traces = traces if traces_present else []
    return {
        "present": present,
        "lifetime_total": sum(lifetime_counts.values()),
        "lifetime_counts": {a: lifetime_counts[a]
                            for a in sorted(lifetime_counts)},
        "lifetime_shares": _shares(lifetime_counts),
        "window_total": window_total,
        "window_counts": {a: window_counts[a]
                          for a in sorted(window_counts)},
        "window_shares": _shares(window_counts),
        "formed_habits": len(formed),
        "formed_at_or_above_bypass": sum(
            1 for row in formed if row["at_or_above_bypass"]),
        "bypass_present": traces_present,
        "bypass_total_recorded": len(traces),
        "bypass_in_last_100_ticks": sum(
            1 for trace in traces
            if tick - WINDOW < trace["tick"] <= tick),
    }


# Raw payload sections this report reads, as key paths. The CLI
# pre-validates these on the stored payload BEFORE constructing
# the subject: the engine loader silently rebuilds a missing or
# falsy workspace/records/continuity section as empty, so
# validating only the inspect() snapshot would print a full
# measured-zero report over a corrupted store — the quiet zero
# the spec forbids. Empty leaf maps/lists are writer shape and
# pass; a missing, falsy, or wrong-typed section does not.
_RAW_PAYLOAD_MAPS = (
    ("workspace",),
    ("engine",),
    ("engine", "needs"),
    ("engine", "habits"),
    ("continuity",),
    ("continuity", "commitments"),
    ("continuity", "expectations"),
)


def _reject_non_finite_tree(root, label: str) -> None:
    """Reject any non-finite float or absurd integer anywhere in
    a parsed payload/state tree, even in a field the report does
    not otherwise read (prospection._read_sidecar_json pattern):
    JSON ``1e999`` parses to inf without tripping parse_constant,
    and a writer never emits either shape, so presence is
    corruption, never a value to print past. Iterative, so a
    deeply nested tree cannot leak RecursionError here.

    One writer-domain exemption: a commitment ``due_tick`` at
    exactly ``continuity/commitments/<id>/due_tick`` may be any
    integer — ``mind intend --due N`` stores tick + N for any
    argparse int N, huge included (prospection.py imposes no due
    bound for the same reason), and the nearest-due math is
    integer-only, so rejecting it would reject writer-produced
    state. The exemption is that exact field only: an absurd
    integer anywhere else — unread fields, nested inside a
    due_tick container, expectation due_tick — still rejects,
    and a non-finite float at due_tick still rejects."""
    # Stack entries carry the key path from the root (None once
    # the path can no longer reach the exempt field); the
    # commitment id segment is wildcarded to "*".
    stack = [(root, ())]
    while stack:
        node, path = stack.pop()
        if isinstance(node, dict):
            for key in node:
                stack.append((key, None))
            for key, value in node.items():
                if path is None:
                    child_path = None
                elif path == ("continuity", "commitments"):
                    child_path = path + ("*",)
                elif path in ((), ("continuity",),
                              ("continuity", "commitments", "*")):
                    child_path = path + (key,)
                else:
                    child_path = None
                stack.append((value, child_path))
        elif isinstance(node, (list, tuple)):
            stack.extend((item, None) for item in node)
        elif isinstance(node, float):
            if not math.isfinite(node):
                raise ValueError(
                    f"malformed {label}: non-finite value")
        elif isinstance(node, int) and not isinstance(node, bool):
            if (node.bit_length() > 63
                    and path != ("continuity", "commitments", "*",
                                 "due_tick")):
                raise ValueError(
                    f"malformed {label}: integer out of writer "
                    f"range")


def validate_raw_payload(payload) -> None:
    """Raise ValueError unless every raw payload section the
    report reads is present with its writer type, and engine/tick
    is a writer-range tick. Pure check over the parsed payload
    dict; reading the payload (read-only) is the caller's job,
    and I/O-class failures there stay unmasked."""
    if not isinstance(payload, dict):
        raise ValueError(
            f"malformed store: payload is not an object "
            f"(got {type(payload).__name__})")
    _reject_non_finite_tree(payload, "store")
    for keys in _RAW_PAYLOAD_MAPS:
        _require_map(payload, *keys)
    records = payload["workspace"].get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    tick = payload["engine"].get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")


def agency_report(state: dict, *, deferrals_path=None,
                  drift_path=None, counterfactual_path=None,
                  inbox_path=None) -> dict:
    """The agency report from one inspect() snapshot plus the
    deferrals, personality-drift, and counterfactual sidecar
    paths and the inbox directory.

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store or sidecar raises ValueError
    before any partial report. Nothing is written: calling this
    twice returns equal dicts and leaves every sidecar
    byte-identical, and a fresh store (no sidecars) reports
    defined empty state without minting one.

    Undefined values are None, never a quiet zero:
    ``commitments.nearest_due_tick`` with no due-carrying open
    commitment, and the deferral open/total/by-status/releases/
    decisions counts when the deferrals sidecar is absent
    (never fired / nothing minted).
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    _reject_non_finite_tree(state, "store")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    needs = _validate_needs(_require_map(state, "engine", "needs"))
    habits = _require_map(state, "engine", "habits")
    commitments_map = _require_map(state, "continuity", "commitments")
    expectations_map = _require_map(state, "continuity", "expectations")

    _validate_records(records, tick)
    initiation = _initiation(records, tick)
    commitments = _commitments(commitments_map, tick)
    prompt_expectations = _prompt_expectations(expectations_map, tick)

    # Current weariness, the existing composition exactly
    # (cli._deferral_weariness): body needs + open load (open
    # commitments, pending expectations, inbox depth) + social
    # saturation from the records. One weariness, not a parallel
    # formula.
    inbox_depth = _inbox_depth(inbox_path)
    open_expectations = sum(
        1 for item in expectations_map.values()
        if item["status"] == "pending")
    weariness_value = weariness(
        needs, commitments["open"], open_expectations, inbox_depth,
        social=social_load(records, tick))
    deferral = _deferral(deferrals_path, tick, weariness_value,
                         inbox_depth)
    conduct = _conduct(habits, tick, drift_path, counterfactual_path)

    return {
        "tick": tick,
        "initiation": initiation,
        "commitments": commitments,
        "prompt_expectations": prompt_expectations,
        "deferral": deferral,
        "conduct": conduct,
    }


def _fmt_counts(counts: dict) -> str:
    """``"name" count`` pairs, comma-joined. The name is quoted:
    ``_one_line`` escapes embedded quotes and backslashes, so the
    closing quote is unambiguous and the framing is injective —
    ``{"a 1, b": 1}`` and ``{"a": 1, "b": 1}`` render distinctly,
    where bare ``name count, name count`` framing collided."""
    return ", ".join(f'"{_one_line(name)}" {counts[name]}'
                     for name in counts)


def _fmt_shares(shares: dict, counts: dict) -> str:
    """``"action" share (count)`` pairs, quoted like _fmt_counts
    so the list framing stays injective for arbitrary actions."""
    return ", ".join(
        f'"{_one_line(action)}" {shares[action]:.4f} '
        f"({counts[action]})"
        for action in shares)


def format_agency_report(rep: dict) -> str:
    """The report as deterministic text: identical store + sidecars
    + inbox -> byte-identical text. Stored strings (actors,
    outcomes, other stamps, bucket names) are escaped so an
    embedded newline cannot break the line."""
    lines = [f"agency (tick {rep['tick']}) — read-only"]
    lines.append(
        "  scope (Article 19): whether persistent commitments "
        "initiate relevant actions without redundant instructions, "
        "sensitive to conditions and limits — stronger than "
        "asserted wishes")
    init = rep["initiation"]
    lines.append(
        f"  initiation/provenance: {init['total']} records by "
        f"generated_by class: {_fmt_counts(init['classes'])}")
    if init["other_values"]:
        lines.append(
            f"    other stamps as stored: "
            f"{_fmt_counts(init['other_values'])}")
    lines.append(
        f"    last {WINDOW} ticks: {init['window_total']} records: "
        f"{_fmt_counts(init['window_classes'])}")
    lines.append(
        "    voluntary/wake/answered are parent-agent authored; "
        "schedule initiation (cron) is external and not in the "
        "store — not inferred from these counts")
    comms = rep["commitments"]
    by_status = comms["by_status"]
    nearest = comms["nearest_due_tick"]
    nearest_text = (
        f"nearest due tick {nearest}" if nearest is not None
        else "nearest due tick: none — no open commitment carries "
             "a due tick")
    actors_text = (_fmt_counts(comms["by_actor"])
                   if comms["by_actor"] else "none")
    lines.append(
        f"  commitments: {comms['total']} total; by actor: "
        f"{actors_text}; {comms['open']} open "
        f"({by_status['open']} open, {by_status['overdue']} "
        f"overdue), {by_status['kept']} kept, "
        f"{by_status['broken']} broken, {by_status['released']} "
        f"released; self-authored ever "
        f"{comms['self_authored_ever']} (measured), open "
        f"self-authored {comms['open_self_authored']}; "
        f"{nearest_text}")
    prompt = rep["prompt_expectations"]
    p_status = prompt["by_status"]
    lines.append(
        f"  prompt expectations (inbox:<prompt-id> continuity "
        f"expectations): "
        f"{prompt['total']} of {prompt['continuity_total']} "
        f"continuity expectations; by status: "
        f"{p_status['pending']} pending, "
        f"{p_status['confirmed']} confirmed, "
        f"{p_status['violated']} violated, "
        f"{p_status['expired']} expired; by outcome: "
        f"{_fmt_counts(prompt['by_outcome'])}")
    if prompt["other_outcomes"]:
        lines.append(
            f"    other outcomes as stored: "
            f"{_fmt_counts(prompt['other_outcomes'])}")
    lines.append(
        "    refused-stale-view is stale-view policy, not priority "
        "postponement; let-pass/deferred are the "
        "priority-structure outcomes")
    deferral = rep["deferral"]
    if not deferral["present"]:
        lines.append(
            "  deferral/postponement: none — no deferrals sidecar; "
            "deferral never fired / nothing minted; open items "
            "undefined-as-absent, not a measured zero")
    else:
        d_status = deferral["by_status"]
        lines.append(
            f"  deferral/postponement: {deferral['open_items']} "
            f"open items ({d_status['deferred']} deferred, "
            f"{d_status['overdue']} overdue), "
            f"{d_status['answered']} answered, "
            f"{d_status['released']} released "
            f"({deferral['total_items']} total items); "
            f"{deferral['releases']} releases, "
            f"{deferral['decisions']} bucket decisions")
    lines.append(
        f"    current weariness {deferral['weariness']:.4f}; "
        f"inbox depth {deferral['inbox_depth']}"
        + (" (nothing waiting to defer)"
           if deferral["inbox_depth"] == 0 else ""))
    for bucket in deferral["buckets"]:
        gate_label = "default gate" if bucket["default_gate"] else "gate"
        verdict = ("at/above gate" if bucket["at_or_above_gate"]
                   else "below gate")
        open_text = (
            "open items undefined-as-absent"
            if bucket["open_items"] is None
            else f"{bucket['open_items']} open items")
        lines.append(
            f'    bucket "{_one_line(bucket["name"])}": '
            f"{gate_label} "
            f"{bucket['gate']:.2f}, weariness {verdict}; {open_text}")
    conduct = rep["conduct"]
    lines.append("  conduct causal reach:")
    if not conduct["present"]:
        lines.append(
            "    no conduct recorded — no personality-drift sidecar; "
            "lifetime/window action shares undefined")
    elif conduct["lifetime_total"] == 0:
        lines.append(
            "    lifetime conduct: 0 action-bearing ticks; shares "
            "undefined — no conduct recorded (personality-drift "
            "sidecar present but empty)")
        lines.append(
            "    window conduct: 0 action-bearing ticks; shares "
            "undefined — no conduct recorded")
    else:
        lines.append(
            f"    lifetime conduct: {conduct['lifetime_total']} "
            f"action-bearing ticks; shares: "
            f"{_fmt_shares(conduct['lifetime_shares'], conduct['lifetime_counts'])}")
        lines.append(
            f"    last {DRIFT_WINDOW} action-bearing ticks "
            f"(drift window): {conduct['window_total']} ticks; "
            f"shares: "
            f"{_fmt_shares(conduct['window_shares'], conduct['window_counts'])}")
    lines.append(
        f"    formed habits: {conduct['formed_habits']} total, "
        f"{conduct['formed_at_or_above_bypass']} at/above bypass "
        f"threshold {BYPASS_THRESHOLD:.2f}")
    if not conduct["bypass_present"]:
        lines.append(
            "    counterfactual bypass traces: none — no "
            "counterfactual sidecar; 0 total recorded, 0 in last "
            f"{WINDOW} ticks")
    else:
        lines.append(
            f"    counterfactual bypass traces: "
            f"{conduct['bypass_total_recorded']} total recorded "
            f"(retained; the sidecar keeps only the last "
            f"{COUNTERFACTUAL_CAP} traces, so the total is recorded "
            f"traces, not a lifetime count), "
            f"{conduct['bypass_in_last_100_ticks']} in last "
            f"{WINDOW} ticks")
    lines.append(
        "  gaps: self-started projects: not measured (no such "
        "record exists); schedule/wake initiation is external "
        "(cron), not self-initiated; commitment-initiated action "
        "without redundant instruction: not measured; refusal "
        "cause beyond the recorded outcome is not inferred")
    lines.append(
        "  note: these counts are bookkeeping over existing "
        "signals, not evidence of felt agency; no "
        "autonomy/disobedience claim is made")
    return "\n".join(lines) + "\n"
