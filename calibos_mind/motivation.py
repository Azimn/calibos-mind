"""Motivation report — the Article 7 (Motivation) state, in one
read-only command.

V4 Article 7 reframes the article as a test of whether represented
motivations exert measurable causal pressure under competing demands,
and whether changes in stated priorities correspond to changes in
actual selection and effort. The Dec 5 review found the conduct side
of that test measurable but scattered (ambivalence markers,
followthrough shifts, the goals instrument) and the stated-priority
side vacuous (only 2 narrative claims, both at the ~0.5 floor), with
no single place that puts pressure, selection, contest, and stated
priority side by side. This module builds only the instrument — a
read-only report — and changes no selection, retrieval, salience, or
conduct outcome. Whether any finding later becomes a mechanism is a
separate decision, not this mutation.

It is a reporter, not a claim: it never presents a number it did not
measure, and it never writes anything. It owns no sidecar and no state
of its own, so the regression genome's atomic-save-shadow rule is
satisfied vacuously — there is no ``.tmp`` file because there is no
write at all. Determinism: identical store + sidecars -> byte-identical
text (needs in fixed order, claims sorted by key, floats in fixed
form, no clock).

What it reads (all read-only):

- The engine needs (graded levels) and habits, and the narrative
  claims, from one ``inspect()`` snapshot. Pressures are not needed
  for any line: ambivalence contenders come from the sidecar, not
  from live pressures.
- The followthrough sidecar (``followthrough.json``): the conduct
  history. The log records the same per-tick chosen action ``mind
  status`` prints in its recent-conduct line (both are fed from the
  heartbeat result's ``"action"``); the log is the durable form of
  that history, where the engine trace caps at 256 mixed entries and
  evicts. The conduct window is the last 100 action-bearing ticks in
  the log (fewer when the log holds fewer; the report states the
  window size). Ticks with no chosen action record no conduct and are
  not in the denominator.
- The ambivalence sidecar (``ambivalence.json``): contested-margin
  onsets. A missing sidecar is defined output (near-tie columns
  "none"), never a crash and never a minted sidecar. A malformed
  sidecar raises ValueError (fail loud, mirroring conflicts.py's
  direct journal read — deliberately NOT through
  ``AmbivalenceTracker``, whose lenient load would silently drop a
  malformed marker into an undercount).
- The goals sidecar (``goals.json``) plus live continuity state, via
  ``goals.report()``: the open-commitment / open-expectation counts
  are the same numbers ``mind goals`` prints.
- The interoception tracker: the felt bands, via the same
  ``felt_bands()`` ``mind status`` uses. A need the felt tracker
  holds no entry for renders "settled", exactly as status renders
  only off-baseline needs.

Attribution rule (the one judgment this instrument makes, stated
here and in the report footer so no reader mistakes it for a causal
claim): the log records actions, not triggers, so a selection is
credited to every need whose drive-set contains its action. The
drive-set of a need is the engine's ``NEED_ACTIONS[need]`` first
option — the action the engine returns when that need dominates and
no habit fires — plus the action of every habit in engine state whose
trigger is the need, whose strength is at or above the engine's
habit-fire threshold (0.65, engine.py:349), and whose action is one
of the need's ``NEED_ACTIONS`` options (authored and formed alike).
A habit whose action is outside the need's options can never fire
for that need — the engine requires ``habit.action in options``
(engine.py:349) — and is never credited. ``CONCEAL`` is in no need's
options and is therefore never credited, with no special case: the
intersection already excludes it. Shares are membership counts, not
a partition: one selection can credit several needs when the action
serves them all (SEEK_CONTACT is the first option for hunger,
thirst, AND loneliness), so per-need shares need not sum to 1. A need
with no credited selection in a non-empty window reports share 0.00
with its count ("0 of N") and "never in window"; an empty window
reports "no conduct in window" — never a quiet zero that could be
mistaken for a measured zero.

Near-ties: an onset is a marker with ``"run": "onset"``; a marker
with no ``"run"`` field counts as an onset (pre-consolidation
markers were per-tick onsets), and ``"run": "offset"`` markers never
count (they close a run, they are not a contest). Only onsets in the
last 100 ticks count (``tick - 100 < onset_tick <= tick``). A
near-tie is an onset whose absolute margin is below 0.01 — the
spec's "margin < 0.01" read as absolute margin, because
cross-channel margins are signed (pressure value minus need value)
and a -0.11 margin is a clear pressure win, not a tie. The boundary
is exact: 0.01 is excluded, 0.0099 is included. The per-need minimum
margin is the minimum |margin| among the onsets naming the need —
the closest contest — so a signed margin can never hide a genuine
near-tie behind a raw minimum.

Narrative claims: a claim names a need when its key is
``"pattern:<need>"`` — the key is the canonical identifier, never a
substring match on the proposition. A claim is at the 0.5 floor when
its confidence is within 0.001 of 0.5 (with 1e-9 of float-dust
tolerance on the boundary — 0.501 as a double sits a hair past 0.001
from 0.5, and the boundary must not flip on representation noise);
floor claims are listed as
"at floor / uninformative for the stated-priority correspondence
test", never presented as evidence of a stated priority. Staleness
is exact: current tick minus ``updated_tick``.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections): a missing ``engine``/``narrative``,
``engine``/``needs``, ``engine``/``habits``, or ``engine``/``tick``
section raises ValueError — the engine always writes them, so their
absence is a malformed store, never a quiet zero. No
``workspace``/``records`` section is required: the report reads
needs, habits, and narrative claims from the one ``inspect()``
snapshot, so a subject whose ``inspect()`` returns a valid engine
section reports fine with no ``workspace`` at all. Only a genuinely
empty conduct log, an absent ambivalence sidecar, or zero narrative
claims report their defined empty lines. A fresh store reports "no
motivation signals" with every row present at its seeded-default
level.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from digital_subject.engine import NEED_ACTIONS
from jelly_psiduck.firewall import NEED_LANGUAGE

from .followthrough import FollowthroughTracker
from .goals import report as goals_report

# Conduct window: the last N action-bearing ticks in the
# followthrough log (the conduct history). Fewer when the log holds
# fewer; the report states the window size.
CONDUCT_WINDOW = 100

# Near-tie window: onsets within the last N ticks.
NEAR_TIE_WINDOW = 100

# A near-tie is a contested margin whose absolute value falls below
# this. Boundary: 0.01 excluded, 0.0099 included.
NEAR_TIE_MARGIN = 0.01

# A narrative claim is at the 0.5 floor when its confidence is within
# this of 0.5 (inclusive).
FLOOR_EPSILON = 0.001

# The frozen engine's habit-fire threshold (engine.py:349:
# ``habit.strength >= 0.65``). Only a habit at or above this can
# drive conduct, so only such habits enter a need's drive-set.
HABIT_FIRE_STRENGTH = 0.65

# The 13 engine needs, in fixed report order.
NEEDS = sorted(NEED_LANGUAGE)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def drive_set(need: str, habits) -> set:
    """The actions a need can drive, as action-value strings.

    ``habits`` is the engine-state habits map (``state["engine"]
    ["habits"]``): each entry carries a ``trigger``, an ``action``
    string, and a ``strength``. The set is the engine's
    ``NEED_ACTIONS[need]`` first option — the action returned when
    the need dominates and no habit fires — plus the action of every
    habit triggered by the need at or above the fire threshold whose
    action is one of the need's ``NEED_ACTIONS`` options. A habit
    whose action is outside the need's options can never fire for
    that need (the engine requires ``habit.action in options``,
    engine.py:349) and is never credited — the intersection, not a
    special case, is what excludes ``CONCEAL``, which is in no need's
    options. A habit entry that is not a dict, or that lacks a usable
    trigger/action/strength, contributes nothing — a malformed habit
    must never invent a drive-set entry. (A missing habits map is
    the caller's malformed-store error, not this function's.)
    """
    options = NEED_ACTIONS.get(need)
    option_values = {o.value for o in options} if options else set()
    actions = set()
    if options:
        actions.add(options[0].value)
    for habit in (habits or {}).values():
        if not isinstance(habit, dict):
            continue
        if habit.get("trigger") != need:
            continue
        action = habit.get("action")
        if not isinstance(action, str) or not action:
            continue
        if action not in option_values:
            continue
        strength = habit.get("strength")
        if not _is_number(strength) or strength < HABIT_FIRE_STRENGTH:
            continue
        actions.add(action)
    return actions


def is_at_floor(confidence: float) -> bool:
    """Whether a narrative-claim confidence sits at the 0.5 floor.

    "Within 0.001" is a decimal statement; the doubles nearest the
    decimal boundary carry representation dust (0.501 - 0.5 is
    0.0010000000000000009, a hair past 0.001 in floats), so the
    comparison absorbs 1e-9 of dust — far below any real confidence
    difference, and far below the 0.001 band itself. Without it the
    boundary flips on representation noise, not on the claim.
    """
    return abs(float(confidence) - 0.5) <= FLOOR_EPSILON + 1e-9


def is_near_tie(margin: float) -> bool:
    """Whether a contested margin is a near-tie: |margin| < 0.01.

    The absolute value is load-bearing: cross-channel margins are
    signed (pressure value minus need value), so a raw ``margin <
    0.01`` test would count every pressure-favored margin, however
    clear, as a tie. Boundary: exactly 0.01 is excluded.
    """
    return abs(float(margin)) < NEAR_TIE_MARGIN


def _read_ambivalence_markers(path):
    """Onset markers from the ambivalence sidecar, or [] when absent.

    ``path`` is ``ambivalence.json``. A missing file is defined
    output — an empty marker list, never a crash and never a minted
    sidecar. A present sidecar missing its ``markers`` key is
    malformed and raises ValueError: the absent-*file* case stays
    defined output, but a present file without its marker section is
    a silent zero on missing sections, never a quiet empty list.
    The file is read directly with plain ``json.load``,
    deliberately NOT through ``AmbivalenceTracker`` (whose lenient
    load silently drops a non-dict marker — a dropped onset would
    undercount near-ties without a trace). A malformed file raises
    ValueError before any partial report: unparseable JSON, a top
    level that is not an object, a missing ``markers`` key, a
    ``markers`` section that is not a list, an onset marker with a
    non-integer tick, a non-list ``contenders``, or a non-finite
    ``margin``. Offset markers (``"run": "offset"``) are skipped
    before validation — they close a run and carry no ``margin``
    field. A marker with no ``"run"`` field counts as an onset:
    pre-consolidation markers were per-tick onsets. An unknown
    ``"run"`` value is malformed.
    """
    if path is None:
        return []
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError(
            f"malformed ambivalence sidecar at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed ambivalence sidecar at {path}: expected a JSON "
            f"object, got {type(data).__name__}")
    if "markers" not in data:
        raise ValueError(
            f"malformed ambivalence sidecar at {path}: 'markers' "
            f"section is missing — a present sidecar without its "
            f"marker section is malformed, not empty")
    raw = data["markers"]
    if not isinstance(raw, list):
        raise ValueError(
            f"malformed ambivalence sidecar at {path}: 'markers' is "
            f"not a list")
    markers = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: marker "
                f"{entry!r} is not an object")
        run = entry.get("run", "onset")
        if run == "offset":
            continue
        if run != "onset":
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: marker "
                f"with unknown 'run' value {run!r}")
        tick = entry.get("tick")
        if not _is_int(tick) or tick < 0:
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker has no non-negative integer 'tick' "
                f"(got {tick!r})")
        contenders = entry.get("contenders")
        if (not isinstance(contenders, list) or not contenders
                or not all(isinstance(c, str) and c
                           for c in contenders)):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker at tick {tick} has no non-empty string "
                f"'contenders' list (got {contenders!r})")
        margin = entry.get("margin")
        if not _is_number(margin):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker at tick {tick} has no finite numeric "
                f"'margin' (got {margin!r})")
        markers.append({"tick": tick,
                        "contenders": list(contenders),
                        "margin": float(margin)})
    return markers


def _require_engine(state: dict) -> dict:
    """The engine section of an inspect() snapshot, or ValueError."""
    try:
        engine = state["engine"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing engine section — the engine "
            "always writes it, so a missing section is corruption, "
            "not an empty store") from exc
    if not isinstance(engine, dict):
        raise ValueError(
            "malformed store: engine section is not an object")
    return engine


def _parse_claim(need: str, raw_claim) -> dict:
    """One narrative claim record, fully validated at the single
    read point, or ValueError.

    A claim names a need when its key is ``"pattern:<need>"``; this
    is the only place the report reads a claim record, so every
    field it carries is checked here and nowhere else is a claim
    field reachable by bare subscript. The record must be a dict,
    and every field the report reads — ``confidence``,
    ``updated_tick``, ``proposition``, ``valence`` — must be present
    and of the right type: confidence and valence finite numbers
    (a bool is not numeric), updated_tick an integer (a bool is not
    an integer), proposition a string. Any violation raises
    ValueError with the offending record identified — a malformed
    claim fails loud, never a KeyError or AttributeError from the
    read path. Extra fields (``key``, ``evidence_memory_ids``) are
    carried by the engine but never read here and are ignored.
    """
    key = f"pattern:{need}"
    if not isinstance(raw_claim, dict):
        raise ValueError(
            f"malformed store: narrative claim {key!r} is not an "
            f"object (got {raw_claim!r}) — a malformed claim fails "
            f"loud, never an AttributeError")
    for field in ("confidence", "updated_tick", "proposition",
                  "valence"):
        if field not in raw_claim:
            raise ValueError(
                f"malformed store: narrative claim {key!r} is "
                f"missing its {field!r} (got {raw_claim!r}) — a "
                f"claim without a {field} fails loud, never a "
                f"KeyError")
    confidence = raw_claim["confidence"]
    if not _is_number(confidence):
        raise ValueError(
            f"malformed store: narrative claim {key!r} has no finite "
            f"numeric 'confidence' (got {confidence!r})")
    updated_tick = raw_claim["updated_tick"]
    if not _is_int(updated_tick):
        raise ValueError(
            f"malformed store: narrative claim {key!r} has no "
            f"integer 'updated_tick' (got {updated_tick!r})")
    proposition = raw_claim["proposition"]
    if not isinstance(proposition, str):
        raise ValueError(
            f"malformed store: narrative claim {key!r} has no string "
            f"'proposition' (got {proposition!r})")
    valence = raw_claim["valence"]
    if not _is_number(valence):
        raise ValueError(
            f"malformed store: narrative claim {key!r} has no finite "
            f"numeric 'valence' (got {valence!r})")
    return {"confidence": confidence, "updated_tick": updated_tick,
            "proposition": proposition, "valence": valence}


def motivation_report(subject, *, ambivalence_path=None,
                      followthrough=None, goals,
                      interoception_tracker=None) -> dict:
    """The motivation report from one live store plus its sidecars.

    ``subject`` is the loaded subject. ``ambivalence_path`` is
    ``ambivalence.json`` (absent -> near-tie columns "none").
    ``followthrough`` is a ``FollowthroughTracker`` or a path to
    ``followthrough.json`` (absent -> empty conduct window).
    ``goals`` is a ``GoalTracker`` or a path to ``goals.json``; the
    open counts come from ``goals.report()``, the same numbers ``mind
    goals`` prints. ``interoception_tracker`` is the felt-body
    tracker (the workspace's, as ``mind status`` uses it); None means
    no felt data and every band renders "settled". Pure read: builds
    the whole report dict before anything is printed, so a malformed
    store or sidecar raises before any partial report. Nothing is
    written: calling this twice returns equal dicts and leaves every
    sidecar byte-identical, and a fresh store reports defined empty
    state without minting a sidecar.

    Returns ``{"tick", "window", "window_first_tick",
    "window_last_tick", "followthrough_present",
    "ambivalence_present", "rows": [...], "commitments_open",
    "expectations_open", "onsets_in_window", "near_ties_in_window",
    "floor_claims": [need, ...], "informative_claims": int,
    "has_signals": bool}``. A row is ``{"need", "level", "band",
    "conduct_count", "conduct_share", "last_tick",
    "near_tie_count", "near_tie_min_margin", "claim"}``;
    ``conduct_share`` is None when the conduct window is empty
    (undefined, never a quiet 0.00); ``last_tick`` is None when the
    need drove no conduct in the window; ``near_tie_min_margin`` is
    None when no onset names the need (or the ambivalence sidecar is
    absent); ``claim`` is None or ``{"key", "proposition",
    "confidence", "valence", "updated_tick", "staleness",
    "at_floor"}``.
    """
    state = subject.inspect()
    engine = _require_engine(state)
    tick = engine.get("tick")
    if not _is_int(tick):
        raise ValueError(
            f"malformed store: engine/tick must be an integer tick, "
            f"got {tick!r}")
    needs = engine.get("needs")
    if not isinstance(needs, dict):
        raise ValueError(
            "malformed store: missing engine/needs section — the "
            "engine always writes it, so a missing section is "
            "corruption, not an empty store")
    habits = engine.get("habits")
    if not isinstance(habits, dict):
        raise ValueError(
            "malformed store: missing engine/habits section — the "
            "engine always writes it, so a missing section is "
            "corruption, not an empty store")
    narrative = engine.get("narrative")
    if not isinstance(narrative, dict):
        raise ValueError(
            "malformed store: missing engine/narrative section — the "
            "engine always writes it, so a missing section is "
            "corruption, not an empty store")

    # -- conduct history: the followthrough action log ----------------
    ft_tracker = (followthrough
                  if isinstance(followthrough, FollowthroughTracker)
                  else FollowthroughTracker(followthrough)
                  if followthrough is not None else None)
    if ft_tracker is None:
        ft_rows: list = []
        ft_present = False
    else:
        ft_rows = ft_tracker.rows
        ft_present = Path(ft_tracker.path).exists()
    window_rows = ft_rows[-CONDUCT_WINDOW:]
    window_n = len(window_rows)

    # -- near-ties: ambivalence onsets in the last 100 ticks ---------
    amb_path = (Path(ambivalence_path)
                if ambivalence_path is not None else None)
    amb_present = amb_path is not None and amb_path.exists()
    markers = _read_ambivalence_markers(amb_path)
    in_window = [m for m in markers
                 if tick - NEAR_TIE_WINDOW < m["tick"] <= tick]
    near_ties = sum(1 for m in in_window if is_near_tie(m["margin"]))

    # -- summary counts: the same numbers `mind goals` prints --------
    # `goals` is a GoalTracker or a path to goals.json (required:
    # there is no default path in this module, and a missing goals
    # sidecar still reports live counts — the tracker constructs
    # empty on an absent path).
    goals_rep = goals_report(subject, goals)
    commitments_open = goals_rep["commitments"]["open"]
    expectations_open = goals_rep["expectations"]["open"]

    # -- felt bands: the same felt_bands() `mind status` uses ---------
    if interoception_tracker is None:
        bands = {}
    else:
        bands = interoception_tracker.felt_bands()

    # -- one row per need ----------------------------------------------
    rows = []
    floor_claims: list = []
    informative_claims = 0
    for need in NEEDS:
        level = needs.get(need)
        if not _is_number(level):
            raise ValueError(
                f"malformed store: engine/needs has no numeric level "
                f"for {need!r} (got {level!r})")
        drive = drive_set(need, habits)
        credited = [(t, a) for t, a in window_rows if a in drive]
        count = len(credited)
        share = (count / window_n) if window_n else None
        last_tick = credited[-1][0] if credited else None
        if amb_present:
            named = [m for m in in_window if need in m["contenders"]]
            near_count = len(named)
            near_min = (min(abs(m["margin"]) for m in named)
                        if named else None)
        else:
            near_count = None
            near_min = None
        claim = None
        claim_key = f"pattern:{need}"
        if claim_key in narrative:
            # Presence, not .get(): .get() conflates a missing key
            # (legitimate — most needs have no claim) with a present
            # null value (malformed). A null must reach _parse_claim,
            # which rejects a non-object record with ValueError.
            raw_claim = narrative[claim_key]
            # The whole record is validated at this single read
            # point (_parse_claim): a malformed claim fails loud
            # with ValueError before any field is used.
            parsed = _parse_claim(need, raw_claim)
            confidence = parsed["confidence"]
            updated_tick = parsed["updated_tick"]
            at_floor = is_at_floor(confidence)
            claim = {
                "key": f"pattern:{need}",
                "proposition": parsed["proposition"],
                "confidence": float(confidence),
                "valence": float(parsed["valence"]),
                "updated_tick": updated_tick,
                "staleness": tick - updated_tick,
                "at_floor": at_floor,
            }
            if at_floor:
                floor_claims.append(need)
            else:
                informative_claims += 1
        rows.append({
            "need": need,
            "level": float(level),
            "band": bands.get(need, "settled"),
            "conduct_count": count,
            "conduct_share": share,
            "last_tick": last_tick,
            "near_tie_count": near_count,
            "near_tie_min_margin": near_min,
            "claim": claim,
        })

    has_signals = bool(window_n or in_window
                       or any(r["claim"] is not None for r in rows))
    return {
        "tick": tick,
        "window": window_n,
        "window_first_tick": window_rows[0][0] if window_rows else None,
        "window_last_tick": window_rows[-1][0] if window_rows else None,
        "followthrough_present": ft_present,
        "ambivalence_present": amb_present,
        "rows": rows,
        "commitments_open": commitments_open,
        "expectations_open": expectations_open,
        "onsets_in_window": len(in_window),
        "near_ties_in_window": near_ties,
        "near_tie_window": NEAR_TIE_WINDOW,
        "floor_claims": floor_claims,
        "informative_claims": informative_claims,
        "has_signals": has_signals,
    }


def _one_line(value) -> str:
    """Escape embedded newlines as literal ``\\n`` so a rendered field
    stays on one line. The report dict keeps values verbatim; only the
    text layer escapes (same discipline as conflicts._one_line)."""
    if not isinstance(value, str):
        return str(value)
    return (value.replace("\r\n", "\\n")
                 .replace("\n", "\\n").replace("\r", "\\n"))


def _conduct_fragment(row: dict, window_n: int) -> str:
    """The conduct fragment of one row.

    An empty window reports "no conduct in window" — never a quiet
    zero. A non-empty window reports the measured count and share,
    with "never in window" when the need drove nothing: the 0.00 is
    then visibly "0 of N", not a bare zero that hides the distinction.
    """
    if window_n == 0:
        return "conduct: no conduct in window"
    count = row["conduct_count"]
    share = row["conduct_share"]
    head = f"conduct {count}/{window_n} ({share:.2f})"
    if row["last_tick"] is None:
        return f"{head}, never in window"
    return f"{head}, last tick {row['last_tick']}"


def _near_tie_fragment(row: dict, amb_present: bool) -> str:
    """The near-tie fragment of one row.

    A missing ambivalence sidecar renders "none" for both columns —
    no data, not a measured zero. A present sidecar with no onset
    naming the need renders count 0 and closest contest "none". The
    reported minimum is the minimum |margin| — the closest contest.
    """
    if not amb_present:
        return "near-ties none (no ambivalence sidecar)"
    count = row["near_tie_count"]
    minimum = row["near_tie_min_margin"]
    if minimum is None:
        return f"near-ties {count}, closest contest none"
    return f"near-ties {count}, closest contest |margin| {minimum:.4f}"


def _claim_fragment(claim) -> str:
    """The narrative-claim fragment of one row.

    A floor claim carries its confidence and staleness AND the
    at-floor label — it is never presented as evidence of a stated
    priority. An informative claim carries its confidence and
    staleness plainly.
    """
    if claim is None:
        return "claim: none"
    head = (f"claim {claim['key']} \"{_one_line(claim['proposition'])}\" "
            f"confidence {claim['confidence']!r}, "
            f"stale {claim['staleness']} ticks")
    if claim["at_floor"]:
        return (f"{head} — at floor / uninformative for the "
                f"stated-priority correspondence test")
    return head


def format_motivation_report(rep: dict) -> str:
    """The report as deterministic text: identical store + sidecars
    -> byte-identical text."""
    lines = [
        f"motivation (tick {rep['tick']}, window {rep['window']} "
        f"action-bearing ticks) — read-only",
    ]
    if not rep["has_signals"]:
        lines.append("  no motivation signals — no conduct in window, "
                     "no near-ties, no narrative claims")
    for row in rep["rows"]:
        lines.append(
            f"  {row['need']}: level {row['level']:.2f} "
            f"({row['band']}) | "
            f"{_conduct_fragment(row, rep['window'])} | "
            f"{_near_tie_fragment(row, rep['ambivalence_present'])} | "
            f"{_claim_fragment(row['claim'])}")
    lines.append(f"  open commitments {rep['commitments_open']} | open "
                 f"expectations {rep['expectations_open']} "
                 f"(same counts as mind goals)")
    if not rep["ambivalence_present"]:
        lines.append(
            f"  contested-margin onsets in last "
            f"{rep['near_tie_window']} ticks: none — no ambivalence "
            f"sidecar")
    else:
        lines.append(
            f"  contested-margin onsets in last "
            f"{rep['near_tie_window']} ticks: "
            f"{rep['onsets_in_window']} "
            f"({rep['near_ties_in_window']} near-tie(s), "
            f"|margin| < 0.01)")
    if rep["floor_claims"] or rep["informative_claims"]:
        floor = ", ".join(rep["floor_claims"]) or "none"
        lines.append(
            f"  stated-priority correspondence: "
            f"{len(rep['floor_claims'])} claim(s) at floor ({floor}) — "
            f"uninformative for the stated-priority correspondence "
            f"test; {rep['informative_claims']} informative claim(s)")
    else:
        lines.append("  stated-priority correspondence: no narrative "
                     "claims — nothing to correspond")
    lines.append(
        "  attribution rule: an action credits every need whose "
        "drive-set contains it (NEED_ACTIONS first option + strength "
        ">= 0.65 habits with this trigger whose action is one of the "
        "need's options; CONCEAL is never need-driven); shares need "
        "not sum to 1")
    return "\n".join(lines) + "\n"
