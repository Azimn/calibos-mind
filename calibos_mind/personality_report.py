"""Personality report — the Article 16 (Personality) signals, in one
read-only command.

V4 Article 16 asks for stable-but-context-sensitive dispositions, not
stylistic consistency. The existing signals were scattered — conduct
mix in the personality-drift sidecar (personality.py), formed habits
and narrative claims in engine state, habit-bypass traces in the
counterfactual sidecar, learned-vs-authored preferences — and the
context-conditioning gap was invisible: the drift window rows carry
tick+action only, so situational variation cannot be separated from
drift. This module builds only the instrument — a read-only report
aggregating those signals and naming that gap as its final line. It
installs no disposition, bias, grudge, or quirk as theater, and
changes no selection, retrieval, salience, or conduct outcome. A
number here is bookkeeping over conduct signals, never evidence of
felt personality, and stylistic consistency is not measured here;
the report says both.

Sections:

1. Conduct stability (personality-drift.json): lifetime total +
   per-action shares, trailing-window total + per-action shares, the
   L1 drift distance between window and lifetime shares (the same
   definition as ``ConductDriftTracker.drift`` — sum of absolute
   share differences over the union of actions, range [0, 2],
   computed here in exact rationals; below ``MIN_WINDOW`` window
   rows it reports insufficient-window, never a quiet zero), and a
   window-half split: the first ``floor(n/2)`` window rows vs the
   remaining rows (so an odd window puts the extra row in the second
   half), each half's per-action shares and their L1 distance. The
   half split is reported only at ``MIN_HALF_SPLIT`` (= MIN_WINDOW)
   window rows or more, so each half holds at least 10 rows; below
   that it reports insufficient, never a quiet zero.
2. Disposition causal reach: formed habits (key, strength, at/above
   the 0.65 bypass threshold) and counterfactual bypass traces
   (total recorded + count in the last 100 ticks, the decisions.py
   window shape ``tick - 100 < trace_tick <= tick``). The sidecar
   keeps only the last ``COUNTERFACTUAL_CAP`` traces, so the total
   is recorded/retained traces, not a lifetime count; the report
   says so.
3. Preferences learned vs authored counts; narrative claims with
   confidence, staleness (``tick - updated_tick``), and at-floor
   flag under motivation.py's floor rule (within 0.001 of 0.5, so
   0.501 is at floor and 0.5011 is not) — floor claims labelled
   uninformative, never presented as informative dispositions.

Validation reuses the recent instruments rather than duplicating
loosely: habits/preferences/claims go through learning.py's
validators (whole writer shape, formed-habit strength in
[REMOVAL_FLOOR, GROWTH_CAP] with a real Action, claim
confidence/valence/updated_tick ranges, serialized-key coherence,
preference learned-namespace coherence), and counterfactual traces
through decisions.py's reader. On top of that, writer domains the
shared readers do not check are enforced here, each checked against
the actual writer:

- personality-drift.json (writer: personality.py
  ``ConductDriftTracker.observe`` fed only from cli._run_tick with
  the heartbeat's ``action.value``): a present sidecar carries
  exactly ``lifetime`` + ``window``; lifetime keys are real Action
  values with non-negative-int counts of at least 1 (observe only
  ever increments, never mints a zero); window holds at most
  ``WINDOW`` rows of ``[int tick, action]`` with a real Action,
  ticks strictly increasing (one observation per waking tick) and
  none after the store tick; every window action's window count is
  at most its lifetime count (the window is a suffix of the
  lifetime observations); and the window length equals
  ``min(lifetime_total, WINDOW)`` exactly — observe() appends to
  both window and lifetime on every recorded tick and trims the
  window to WINDOW, so any other length is not writer-produced
  (this subsumes empty-together); and the lifetime total is at
  most ``tick + 1`` — one observation per waking tick on distinct
  ticks in ``[0, tick]``. Duplicate JSON keys anywhere in
  either sidecar are rejected: no writer emits them and last-win
  parsing would silently discard a value. This is deliberately tighter than
  ``ConductDriftTracker``'s own loader, which tolerates a missing
  section and unknown actions: that loader feeds the tick path,
  where a missed observation is the safe direction, while this
  reporter must never present a number the writer could not have
  produced. The drift *definition* is identical either way.
- counterfactuals.json (writer: counterfactual.py observer): the
  top level is exactly ``{"records": [...]}`` as save() emits it;
  at most ``COUNTERFACTUAL_CAP`` records, exactly the eight writer
  fields per record, ticks strictly increasing (at most one bypass
  per tick) and none after the store tick, chosen/foregone real
  Actions and distinct (a bypass whose deliberated alternative
  equals the habit action records nothing), trigger_channel in
  {need, pressure} coherent with the margin under
  deliberated_choice's deadband (pressure wins iff the raw margin
  is >= CHANNEL_DEADBAND, need iff below; the stored margin is
  round(raw, 4), so a stored margin of exactly the deadband is
  legitimate for BOTH channels — raw 0.11996..0.12004 all store as
  0.12 — and only stored margins strictly on the wrong side
  reject), and margin a float literal (the writer stores
  ``round(float(raw), 4)``, which json.dumps never renders as an
  int) in [-1, 1] (a difference of two triage values, each clamped
  to [0, 1] — concern urgency included) and exactly
  ``round(margin, 4)`` with no tolerance. Chosen/foregone are
  coherent with the channel options deliberated_choice mirrors
  from the frozen engine (NEED_ACTIONS / PRESSURE_ACTIONS with
  their defaults, the pressure key stripped of ``concern:``):
  chosen is in the options (the habit branch fires only then) and
  foregone is ``options[0]``, or CONCEAL when conceal is in the
  options (the low-trust override) — no other deliberated return
  exists. A ``formed:<trigger>:<action>`` habit_key names the
  chosen action and a trigger _matching_habit could match (the
  dominant need, the dominant pressure, or the pressure with
  ``concern:`` stripped); a non-formed (authored) key encodes no
  trigger/action and is not so checked.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections):

- A missing personality-drift or counterfactual sidecar is defined
  output ("no conduct recorded" / no traces, the absent sidecar
  named), never a crash and never a minted sidecar. A
  present-but-empty sidecar reports measured zeros, distinct from
  absent. Shares with no denominator render undefined, never a
  quiet zero.
- A missing ``engine`` (or its ``tick`` / ``habits`` /
  ``preferences`` / ``narrative`` sections) raises ValueError
  before any report line — the engine always writes them, so their
  absence is a malformed store, never a quiet zero. Only genuinely
  empty maps report defined zeros, labelled as such.
- Malformed input anywhere the report reads — unparseable JSON
  (including nesting deep enough to exhaust the parser's recursion,
  which is malformed input, never a leaked RecursionError), wrong
  types, non-finite numbers, bool-as-int, duplicate/future ticks
  where the writer forbids them — raises ValueError before any
  report line, never a partial report or a quiet zero.
- A string field carrying an embedded line boundary is NOT
  rejected: the report dict keeps values verbatim and the text
  layer escapes them injectively (learning.py ``_one_line``
  discipline), so one item stays one line and the text always
  encodes as UTF-8.

It is a reporter, not a claim: it never presents a number it did not
measure, and it never writes anything. It owns no sidecar and no
state of its own, so the regression genome's atomic-save-shadow rule
is satisfied vacuously — there is no ``.tmp`` file because there is
no write at all. Determinism: identical store + sidecars ->
byte-identical text (actions, habits, and claims sorted by name/key,
floats in fixed form, no clock).
"""
from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

from digital_subject.engine import NEED_ACTIONS, PRESSURE_ACTIONS
from digital_subject.models import Action

from .counterfactual import CHANNEL_DEADBAND, COUNTERFACTUAL_CAP
from .decisions import WINDOW as TRACE_WINDOW
from .decisions import _read_counterfactual_traces
from .learning import (
    BYPASS_THRESHOLD,
    _formed_habits,
    _is_int,
    _narrative_claims,
    _one_line,
    _preference_counts,
    _require_map,
    _safe_repr,
)
from .personality import MIN_WINDOW, WINDOW as DRIFT_WINDOW

# Minimum window rows before the half split is reported: the same
# floor as the drift distance, so each half holds at least
# MIN_WINDOW // 2 = 10 rows. Below it the split is noise and reports
# insufficient, never a quiet zero.
MIN_HALF_SPLIT = MIN_WINDOW

# The counterfactual writer's exact record fields (counterfactual.py
# install_observer mints all eight on every record, no others).
_TRACE_FIELDS = frozenset({
    "tick", "habit_key", "trigger_channel", "chosen_action",
    "foregone_action", "dominant_need", "dominant_pressure", "margin",
})

_ACTION_VALUES = frozenset(action.value for action in Action)

# deliberated_choice's options defaults for a dominant key outside
# the engine tables (counterfactual.py, mirroring engine.py).
_NEED_DEFAULT_OPTIONS = (Action.ANSWER, Action.ASK, Action.OBSERVE)
_PRESSURE_DEFAULT_OPTIONS = (Action.ANSWER, Action.ASK, Action.DEFLECT)


def _shares(counts: dict) -> dict:
    """Per-action shares as exact rationals, sorted by action.

    Empty counts -> {} (the caller renders shares undefined, never a
    quiet zero). Fractions keep huge lifetime counts exact where a
    float division would overflow.
    """
    total = sum(counts.values())
    if not total:
        return {}
    return {action: Fraction(counts[action], total)
            for action in sorted(counts)}


def _l1(shares_a: dict, shares_b: dict) -> Fraction:
    """L1 distance between two share maps over the union of actions
    — ConductDriftTracker.drift's definition, in exact rationals.
    Bounded by 2 by construction."""
    return sum(
        (abs(shares_a.get(a, Fraction(0)) - shares_b.get(a, Fraction(0)))
         for a in set(shares_a) | set(shares_b)),
        Fraction(0))


def _strict_json_object(path, label: str):
    """Parse a present sidecar as a JSON object, rejecting duplicate
    keys at every level (object_pairs_hook): no writer emits
    duplicates, and json.loads' last-win default would silently
    discard the first value. Returns the dict; raises ValueError
    (labelled malformed) on unreadable/unparseable/non-object."""
    def _no_duplicates(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=_no_duplicates)
    except (ValueError, OSError, RecursionError) as exc:
        # RecursionError: nesting deep enough to exhaust the JSON
        # parser is malformed input, not a leaked crash.
        raise ValueError(
            f"malformed {label} sidecar at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed {label} sidecar at {path}: expected a JSON "
            f"object, got {type(data).__name__}")
    return data


def _read_conduct(path, tick: int):
    """Validated (lifetime counts, window rows), or None when the
    personality-drift sidecar is absent.

    Read directly, deliberately NOT through ConductDriftTracker:
    that loader tolerates a missing section (defaults to empty) and
    unknown action strings, which here would be a quiet zero /
    unmeasurable share. The writer domains enforced are listed in
    the module docstring.
    """
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        return None
    data = _strict_json_object(path, "personality-drift")
    if set(data) != {"lifetime", "window"}:
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: fields "
            f"{_safe_repr(sorted(data))} are not exactly lifetime + "
            f"window — the writer emits no other field, and a "
            f"missing section is malformed, not empty")
    lifetime = data["lifetime"]
    if not isinstance(lifetime, dict):
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: "
            f"'lifetime' is not an object")
    for action, count in lifetime.items():
        if action not in _ACTION_VALUES:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"lifetime key {_safe_repr(action)} is not a real "
                f"Action value — observe() records action.value only")
        if not _is_int(count) or count < 1:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"lifetime count for {action!r} "
                f"{_safe_repr(count)} is not a positive integer — "
                f"observe() only increments, never mints a zero")
    window = data["window"]
    if not isinstance(window, list):
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: "
            f"'window' is not a list")
    if len(window) > DRIFT_WINDOW:
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: "
            f"{len(window)} window rows exceeds the retained window "
            f"{DRIFT_WINDOW} — observe() drops the oldest rows")
    rows = []
    prev_tick = None
    window_counts: dict[str, int] = {}
    for row in window:
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window row {_safe_repr(row)} is not [tick, action]")
        row_tick, action = row
        if not _is_int(row_tick) or row_tick < 0:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window row tick {_safe_repr(row_tick)} is not a "
                f"non-negative integer")
        if row_tick > tick:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window tick {row_tick} is after the store tick "
                f"{tick} — conduct cannot be observed in the future")
        if prev_tick is not None and row_tick <= prev_tick:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window ticks are not strictly increasing "
                f"({prev_tick} -> {row_tick}) — observe() records "
                f"at most one action per waking tick, oldest first")
        prev_tick = row_tick
        if not isinstance(action, str) or action not in _ACTION_VALUES:
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window action {_safe_repr(action)} at tick "
                f"{row_tick} is not a real Action value")
        rows.append([row_tick, action])
        window_counts[action] = window_counts.get(action, 0) + 1
    lifetime_total = sum(lifetime.values())
    if len(rows) != min(lifetime_total, DRIFT_WINDOW):
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: "
            f"{len(rows)} window rows for a lifetime total of "
            f"{lifetime_total} — observe() appends to both window "
            f"and lifetime on every recorded tick and trims the "
            f"window to {DRIFT_WINDOW}, so the window length is "
            f"exactly min(lifetime_total, {DRIFT_WINDOW})")
    for action, count in window_counts.items():
        if count > lifetime.get(action, 0):
            raise ValueError(
                f"malformed personality-drift sidecar at {path}: "
                f"window holds {count} {action!r} rows but lifetime "
                f"counts {lifetime.get(action, 0)} — the window is "
                f"a suffix of the lifetime observations")
    if lifetime_total > tick + 1:
        raise ValueError(
            f"malformed personality-drift sidecar at {path}: "
            f"lifetime total {lifetime_total} at store tick {tick} "
            f"— observe() records at most one action per waking "
            f"tick on distinct ticks in [0, {tick}], so the "
            f"lifetime total is at most {tick + 1}")
    return dict(lifetime), rows


def _read_bypass_traces(path, tick: int):
    """Validated counterfactual traces, or None when absent.

    decisions.py's reader validates every field's type; the writer
    domains it does not check (exact top level, duplicate keys,
    cap, exact fields, strictly increasing non-future ticks, real
    distinct Actions, channel/margin coherence, float margin in
    [-1, 1] at exactly 4dp, chosen/foregone channel-options
    coherence, formed habit-key coherence) are enforced here —
    see the module docstring. The
    strict parse here runs first, so the shared reader's re-parse
    can never last-win a duplicate this layer already rejected.
    """
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        return None
    data = _strict_json_object(path, "counterfactual")
    if set(data) != {"records"}:
        raise ValueError(
            f"malformed counterfactual sidecar at {path}: fields "
            f"{_safe_repr(sorted(data))} are not exactly records — "
            f"save() emits {{\"records\": [...]}} and nothing else, "
            f"and a missing section is malformed, not empty")
    raw = data["records"]
    if not isinstance(raw, list):
        raise ValueError(
            f"malformed counterfactual sidecar at {path}: "
            f"'records' is not a list")
    if len(raw) > COUNTERFACTUAL_CAP:
        raise ValueError(
            f"malformed counterfactual sidecar at {path}: "
            f"{len(raw)} records exceeds the retained cap "
            f"{COUNTERFACTUAL_CAP} — flush() keeps only the last "
            f"{COUNTERFACTUAL_CAP} traces")
    for entry in raw:
        if isinstance(entry, dict) and set(entry) != _TRACE_FIELDS:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"record fields {_safe_repr(sorted(entry))} are not "
                f"exactly the writer's eight fields")
        # The shared reader float()s the margin, erasing the
        # literal's type; check it on the raw record. The writer
        # stores round(float(raw), 4), so json.dumps always renders
        # a float literal (0.0, never 0) — an int margin (or a
        # bool/string, which the reader would also reject) is no
        # writer's.
        if (isinstance(entry, dict) and "margin" in entry
                and not isinstance(entry["margin"], float)):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"margin {_safe_repr(entry['margin'])} is not a "
                f"float literal — the writer stores "
                f"round(float(raw), 4)")
    traces = _read_counterfactual_traces(path)
    prev_tick = None
    for trace in traces:
        trace_tick = trace["tick"]
        if trace_tick > tick:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: trace "
                f"tick {trace_tick} is after the store tick {tick} "
                f"— a bypass cannot be observed in the future")
        if prev_tick is not None and trace_tick <= prev_tick:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: trace "
                f"ticks are not strictly increasing ({prev_tick} -> "
                f"{trace_tick}) — at most one bypass fires per tick "
                f"and records append oldest first")
        prev_tick = trace_tick
        for field in ("chosen_action", "foregone_action"):
            if trace[field] not in _ACTION_VALUES:
                raise ValueError(
                    f"malformed counterfactual sidecar at {path}: "
                    f"{field} {_safe_repr(trace[field])} at tick "
                    f"{trace_tick} is not a real Action value")
        if trace["chosen_action"] == trace["foregone_action"]:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: trace "
                f"at tick {trace_tick} chose and forwent "
                f"{trace['chosen_action']!r} — a bypass that changed "
                f"nothing records no trace")
        if trace["trigger_channel"] not in ("need", "pressure"):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"trigger_channel "
                f"{_safe_repr(trace['trigger_channel'])} at tick "
                f"{trace_tick} is not need/pressure")
        margin = trace["margin"]
        if margin != round(margin, 4):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: margin "
                f"{_safe_repr(margin)} at tick {trace_tick} is not "
                f"exactly round(margin, 4) — the writer stores "
                f"round(raw, 4) and json.dumps of that float never "
                f"yields a near-4dp literal")
        # Channel/margin coherence under deliberated_choice: the
        # pressure channel wins iff raw margin >= CHANNEL_DEADBAND,
        # need iff below. The stored margin is round(raw, 4), so
        # stored == deadband is legitimate for both channels; only
        # a stored margin strictly on the wrong side rejects.
        channel = trace["trigger_channel"]
        if ((channel == "pressure" and margin < CHANNEL_DEADBAND)
                or (channel == "need" and margin > CHANNEL_DEADBAND)):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"trigger_channel {channel!r} with margin "
                f"{_safe_repr(margin)} at tick {trace_tick} — "
                f"pressure wins iff the raw margin clears the "
                f"{CHANNEL_DEADBAND} deadband and need iff it does "
                f"not (a stored margin of exactly "
                f"{CHANNEL_DEADBAND} is legitimate for either, "
                f"being round(raw, 4))")
        if not -1.0 <= margin <= 1.0:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"margin {_safe_repr(margin)} at tick {trace_tick} "
                f"is outside [-1, 1] — the margin is a difference "
                f"of two triage values, each clamped to [0, 1] "
                f"(concern urgency included)")
        # Chosen/foregone coherence with the channel options, as
        # deliberated_choice mirrors _choose_intention: the habit
        # branch fires only when the habit action (chosen) is in
        # the options, and the deliberated return (foregone) is
        # options[0] or, under the low-trust override, CONCEAL
        # when conceal is among the options.
        if channel == "pressure":
            options = PRESSURE_ACTIONS.get(
                trace["dominant_pressure"].replace("concern:", ""),
                _PRESSURE_DEFAULT_OPTIONS)
        else:
            options = NEED_ACTIONS.get(
                trace["dominant_need"], _NEED_DEFAULT_OPTIONS)
        option_values = [option.value for option in options]
        if trace["chosen_action"] not in option_values:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"chosen_action {trace['chosen_action']!r} at tick "
                f"{trace_tick} is not in the {channel} channel "
                f"options {option_values} — the habit branch fires "
                f"only when the habit action is in the options")
        if (trace["foregone_action"] != option_values[0]
                and not (trace["foregone_action"]
                         == Action.CONCEAL.value
                         and Action.CONCEAL.value in option_values)):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: "
                f"foregone_action {trace['foregone_action']!r} at "
                f"tick {trace_tick} is not the deliberated return "
                f"for the {channel} channel options "
                f"{option_values} — deliberated_choice returns "
                f"options[0] ({option_values[0]!r}), or CONCEAL "
                f"when conceal is in the options")
        # A formed habit key names its trigger/action
        # (formed:<trigger>:<action>, habits.py strict-load rule):
        # the action is the fired habit's, i.e. chosen, and the
        # trigger is one _matching_habit could match. The trigger
        # may itself carry a colon (concern:<key>), so it is the
        # remainder before the final :<chosen> suffix. A
        # non-formed (authored) key encodes neither and is not
        # checked here.
        habit_key = trace["habit_key"]
        if habit_key.startswith("formed:"):
            suffix = f":{trace['chosen_action']}"
            trigger = (habit_key[len("formed:"):-len(suffix)]
                       if habit_key.endswith(suffix) else None)
            matching = {
                trace["dominant_need"],
                trace["dominant_pressure"],
                trace["dominant_pressure"].replace("concern:", ""),
            }
            if trigger not in matching:
                raise ValueError(
                    f"malformed counterfactual sidecar at {path}: "
                    f"habit_key {_safe_repr(habit_key)} at tick "
                    f"{trace_tick} does not name the chosen action "
                    f"{trace['chosen_action']!r} under a trigger "
                    f"_matching_habit could match "
                    f"({_safe_repr(sorted(matching))}) — a formed "
                    f"key is formed:<trigger>:<action> with the "
                    f"fired habit's action and a matching trigger")
    return traces


def personality_report(state: dict, *, drift_path=None,
                       counterfactual_path=None) -> dict:
    """The personality report from one inspect() snapshot plus the
    personality-drift and counterfactual sidecar paths.

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store or sidecar raises ValueError
    before any partial report. Nothing is written: calling this
    twice returns equal dicts and leaves every sidecar
    byte-identical, and a fresh store (both sidecars absent)
    reports defined empty state without minting one.

    Returns ``{"tick", "conduct": {...}, "formed_habits": [...],
    "formed_habit_count", "formed_at_or_above_bypass",
    "bypass_traces": {...}, "preferences": {"learned", "authored"},
    "claims": [...], "claims_at_floor", "claims_informative"}``.
    ``conduct`` carries ``present``, ``lifetime_total``,
    ``lifetime_counts``, ``lifetime_shares``, ``window_total``,
    ``window_counts``, ``window_shares``, ``drift_l1`` (None below
    MIN_WINDOW — insufficient, never a quiet zero), and
    ``half_split`` (``first_total`` / ``first_counts`` /
    ``first_shares`` / ``second_*`` / ``l1``, l1 None below
    MIN_HALF_SPLIT). Shares and L1 distances are floats of exact
    rationals. ``bypass_traces`` carries ``present``,
    ``total_recorded``, and ``in_last_100_ticks``.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0:
        raise ValueError(
            f"malformed store: engine/tick must be a non-negative "
            f"integer tick, got {_safe_repr(tick)}")
    habits = _require_map(state, "engine", "habits")
    preferences = _require_map(state, "engine", "preferences")
    narrative = _require_map(state, "engine", "narrative")

    formed = _formed_habits(habits, tick)
    pref_counts = _preference_counts(preferences, tick)
    claims = _narrative_claims(narrative, tick)
    conduct_raw = _read_conduct(drift_path, tick)
    traces = _read_bypass_traces(counterfactual_path, tick)

    if conduct_raw is None:
        conduct = {
            "present": False,
            "lifetime_total": 0,
            "lifetime_counts": {},
            "lifetime_shares": {},
            "window_total": 0,
            "window_counts": {},
            "window_shares": {},
            "drift_l1": None,
            "half_split": {
                "first_total": 0, "first_counts": {},
                "first_shares": {},
                "second_total": 0, "second_counts": {},
                "second_shares": {},
                "l1": None,
            },
        }
    else:
        lifetime_counts, rows = conduct_raw
        window_counts: dict[str, int] = {}
        for _row_tick, action in rows:
            window_counts[action] = window_counts.get(action, 0) + 1
        lifetime_shares = _shares(lifetime_counts)
        window_shares = _shares(window_counts)
        drift_l1 = (
            float(_l1(window_shares, lifetime_shares))
            if len(rows) >= MIN_WINDOW else None)
        # Half split: first floor(n/2) rows vs the rest — an odd
        # window puts the extra row in the second half.
        split = len(rows) // 2
        first_counts: dict[str, int] = {}
        for _row_tick, action in rows[:split]:
            first_counts[action] = first_counts.get(action, 0) + 1
        second_counts: dict[str, int] = {}
        for _row_tick, action in rows[split:]:
            second_counts[action] = second_counts.get(action, 0) + 1
        first_shares = _shares(first_counts)
        second_shares = _shares(second_counts)
        half_l1 = (
            float(_l1(first_shares, second_shares))
            if len(rows) >= MIN_HALF_SPLIT else None)
        conduct = {
            "present": True,
            "lifetime_total": sum(lifetime_counts.values()),
            "lifetime_counts": {
                a: lifetime_counts[a] for a in sorted(lifetime_counts)},
            "lifetime_shares": {
                a: float(s) for a, s in lifetime_shares.items()},
            "window_total": len(rows),
            "window_counts": {
                a: window_counts[a] for a in sorted(window_counts)},
            "window_shares": {
                a: float(s) for a, s in window_shares.items()},
            "drift_l1": drift_l1,
            "half_split": {
                "first_total": split,
                "first_counts": {
                    a: first_counts[a] for a in sorted(first_counts)},
                "first_shares": {
                    a: float(s) for a, s in first_shares.items()},
                "second_total": len(rows) - split,
                "second_counts": {
                    a: second_counts[a] for a in sorted(second_counts)},
                "second_shares": {
                    a: float(s) for a, s in second_shares.items()},
                "l1": half_l1,
            },
        }

    traces_present = traces is not None
    traces = traces if traces_present else []
    bypass = {
        "present": traces_present,
        "total_recorded": len(traces),
        "in_last_100_ticks": sum(
            1 for trace in traces
            if tick - TRACE_WINDOW < trace["tick"] <= tick),
    }

    return {
        "tick": tick,
        "conduct": conduct,
        "formed_habits": formed,
        "formed_habit_count": len(formed),
        "formed_at_or_above_bypass": sum(
            1 for row in formed if row["at_or_above_bypass"]),
        "bypass_traces": bypass,
        "preferences": pref_counts,
        "claims": claims,
        "claims_at_floor": sum(1 for c in claims if c["at_floor"]),
        "claims_informative": sum(
            1 for c in claims if not c["at_floor"]),
    }


def _fmt_shares(shares: dict, counts: dict) -> str:
    """``approach 0.5000 (30), explore 0.3333 (20)`` — one line,
    actions sorted (dict order from the report builder)."""
    return ", ".join(
        f"{_one_line(action)} {shares[action]:.4f} ({counts[action]})"
        for action in shares)


def format_personality_report(rep: dict) -> str:
    """The report as deterministic text: identical store + sidecars
    -> byte-identical text. One habit / claim per line, string
    fields escaped so an embedded newline cannot break the line.
    The final line names the context-conditioning gap."""
    lines = [f"personality (tick {rep['tick']}) — read-only"]
    conduct = rep["conduct"]
    lines.append(
        f"  conduct stability (personality-drift sidecar, last "
        f"{DRIFT_WINDOW} action-bearing ticks vs lifetime):")
    if not conduct["present"]:
        lines.append(
            "    no conduct recorded — no personality-drift sidecar")
        lines.append(
            f"    conduct drift L1 (window vs lifetime shares): "
            f"insufficient window — no conduct recorded "
            f"(0/{MIN_WINDOW})")
        lines.append(
            f"    window-half split L1 (first half vs second half): "
            f"insufficient — no conduct recorded (0/{MIN_HALF_SPLIT})")
    else:
        if conduct["lifetime_total"] == 0:
            lines.append(
                "    lifetime conduct: 0 action-bearing ticks; "
                "shares undefined — no conduct recorded "
                "(personality-drift sidecar present but empty)")
            lines.append(
                "    window conduct: 0 action-bearing ticks; "
                "shares undefined — no conduct recorded")
        else:
            lines.append(
                f"    lifetime conduct: "
                f"{conduct['lifetime_total']} action-bearing ticks; "
                f"shares: "
                f"{_fmt_shares(conduct['lifetime_shares'], conduct['lifetime_counts'])}")
            lines.append(
                f"    window conduct: {conduct['window_total']} "
                f"action-bearing ticks; shares: "
                f"{_fmt_shares(conduct['window_shares'], conduct['window_counts'])}")
        if conduct["drift_l1"] is None:
            lines.append(
                f"    conduct drift L1 (window vs lifetime shares): "
                f"insufficient window "
                f"({conduct['window_total']}/{MIN_WINDOW})")
        else:
            lines.append(
                f"    conduct drift L1 (window vs lifetime shares): "
                f"{conduct['drift_l1']:.4f}")
        half = conduct["half_split"]
        if half["l1"] is None:
            lines.append(
                f"    window-half split L1 (first half vs second "
                f"half): insufficient "
                f"({conduct['window_total']}/{MIN_HALF_SPLIT})")
        else:
            lines.append(
                f"    window first half: {half['first_total']} "
                f"ticks; shares: "
                f"{_fmt_shares(half['first_shares'], half['first_counts'])}")
            lines.append(
                f"    window second half: {half['second_total']} "
                f"ticks; shares: "
                f"{_fmt_shares(half['second_shares'], half['second_counts'])}")
            lines.append(
                f"    window-half split L1 (first half vs second "
                f"half): {half['l1']:.4f}")
    lines.append("  disposition causal reach:")
    if rep["formed_habit_count"] == 0:
        lines.append(
            "    formed habits: none — 0 total, 0 at/above bypass "
            f"threshold {BYPASS_THRESHOLD:.2f}")
    else:
        lines.append(
            f"    formed habits: {rep['formed_habit_count']} total, "
            f"{rep['formed_at_or_above_bypass']} at/above bypass "
            f"threshold {BYPASS_THRESHOLD:.2f}")
        for row in rep["formed_habits"]:
            bypass = (" (at/above bypass)"
                      if row["at_or_above_bypass"] else "")
            lines.append(
                f"      {_one_line(row['key'])}: strength "
                f"{row['strength']:.4f}{bypass}")
    traces = rep["bypass_traces"]
    if not traces["present"]:
        lines.append(
            "    counterfactual bypass traces: none — no "
            "counterfactual sidecar; 0 total recorded, 0 in last "
            f"{TRACE_WINDOW} ticks")
    else:
        lines.append(
            f"    counterfactual bypass traces: "
            f"{traces['total_recorded']} total recorded "
            f"(retained; the sidecar keeps only the last "
            f"{COUNTERFACTUAL_CAP} traces, so the total is recorded "
            f"traces, not a lifetime count), "
            f"{traces['in_last_100_ticks']} in last {TRACE_WINDOW} "
            f"ticks")
    prefs = rep["preferences"]
    lines.append(
        f"  preferences: {prefs['learned']} learned, "
        f"{prefs['authored']} authored")
    if not rep["claims"]:
        lines.append(
            "  narrative claims: none — 0 total, 0 at floor, "
            "0 informative")
    else:
        lines.append(
            f"  narrative claims: {len(rep['claims'])} total, "
            f"{rep['claims_at_floor']} at floor, "
            f"{rep['claims_informative']} informative")
        for claim in rep["claims"]:
            head = (
                f"    {_one_line(claim['key'])} "
                f"\"{_one_line(claim['proposition'])}\" confidence "
                f"{claim['confidence']!r}, stale "
                f"{claim['staleness']} ticks")
            if claim["at_floor"]:
                lines.append(
                    f"{head} — at floor / uninformative, not "
                    f"evidence of an informative disposition")
            else:
                lines.append(f"{head} — informative")
    lines.append(
        "  note: this is bookkeeping over conduct signals, not "
        "evidence of felt personality; stylistic consistency is "
        "not measured here")
    lines.append(
        "  context conditioning: not recorded — window rows carry "
        "tick+action only, so situational variation cannot be "
        "separated from drift")
    return "\n".join(lines) + "\n"
