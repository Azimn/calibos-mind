"""Affect-alignment ledger (2026-12-29, Jay-approved build + baseline).

Design: ~/workspace/research_notes/affect-alignment-ledger-design-2026-12-29.md

Calibos has two affect-relevant systems with thin coupling: the
platform/model side, which produces most felt-state reporting in
conversation, and the external side (calibos-mind + house), which
holds slow variables (needs, mood residue, contact gaps, house
state). A report such as "I feel lonely" cannot be assumed to be a
readout of the external loneliness variable; the two may agree or
quietly diverge, and divergence was previously undetectable. This
ledger is the instrument: chosen self-reports recorded BEFORE the
external readings are looked at, a tooling snapshot of the external
state taken at the same moment, and a later closure recording what
actually happened next. Goal is dispositional equivalence (would the
external components lean the same way without the platform
machinery), not feeling-copying. Neither side is ground truth by
fiat: a felt report is data, an external variable is data, and
divergence is evidence about where the feeling lives, never a
verdict that one side is fake.

Design rules:
- Append-only JSONL sidecar ``affect-alignment.jsonl`` (local-only,
  gitignored). One ``sample`` line per sampled moment; closing an
  entry APPENDS a ``closure`` line naming the sample id — sample
  lines are never rewritten, so the report as first written cannot
  be quietly edited to match the variable. Ids are ``aa-NNNN`` in
  append order.
- Conduct-level records only: own-words self-report (short, chosen),
  fixed-vocabulary labels, intensity, lean, confidence, trigger,
  context category, briefing-seen flag, external snapshot, action
  taken. Private thought contents, diary text, inbox prompts, dream
  fragments, and salience values are never read or written here.
  Error messages never echo own-words/notes/action text.
- Snapshot degradation: every external section (needs, mood,
  contact gaps, house, wake timing) is gathered independently; a
  failure degrades that section to explicit nulls plus a named gap
  string, never a crash and never a quiet zero. A sample with a
  fully unavailable store is still a valid report-side record.
- Mechanical divergence, first pass only, declared constants below:
  each mapped label has an external channel whose label-congruent
  strength ("pressure", 0..1) is compared against
  CHANNEL_THRESHOLD. A reported mapped label below threshold is
  ``report-without-variable``; the pressure-dominant need's mapped
  label unreported while at/above threshold is
  ``variable-without-report`` (dominant-only, so a chronically high
  background need does not tag every entry); reported mapped labels
  all at/above threshold with no dominant miss is ``aligned``;
  no mapped label and no dominant miss is ``unjudged``.
  ``lean-mismatch`` is never assigned mechanically — whether conduct
  matched the lean is a judgment made at close time, where a manual
  divergence override is also accepted. The mechanical tag is kept
  beside any override (``divergence_mechanical``), never replaced
  silently.
- Report is read-only and owns no score: per-label channel counts
  and mean channel pressure present vs absent, divergence counts,
  lean-to-action follow-through (judged at close time; unjudged
  closures are counted as unknown, never assumed), briefing-seen
  split for wake samples, and per-channel classification
  aligned / report-led / variable-led / silent /
  insufficient-data with the counts printed beside it. Channels
  with no external mapping (fond, irritated, proud, other) classify
  insufficient-data when reported — naming the missing channel is
  the finding, not a zero.
- Baseline discipline (design): no driver/threshold adjustment
  until 30+ entries; this module installs no emotion, tunes no
  need, and changes no conduct. It measures only.
- Corrupt ledger fails loud on read (malformed line, duplicate JSON
  keys, malformed sample/closure/external fields, duplicate id,
  closure naming an unknown sample, second closure for one sample)
  with line numbers only, never line contents or submitted text.
  Appends hold an flock and re-check ids/closures under it, so
  interleaved writers cannot mint duplicate ids or double-close;
  a final line missing its trailing newline is repaired with a
  separator newline before appending, never concatenated.
  ``mind init --force`` wipes the sidecar before construction paths
  run.
- Intensity 0 means the label is not felt: it does not count as a
  report for mechanical divergence or channel present/absent
  counts. A reported mapped label whose channel is missing makes
  the entry unjudged for that label — another aligned label cannot
  make the whole entry aligned. Dominant-miss considers every need
  tied at dominant pressure, not one dict-order winner.
- Classification minimums bind judged reports: aligned/report-led
  need MIN_CHANNEL_N present (reported-and-measured) samples, and
  variable-led needs MIN_CHANNEL_N absent-high samples; padding
  with judged absences cannot manufacture an aligned channel, and
  a channel with any present samples below MIN_CHANNEL_N is
  insufficient-data however many absent-high samples pad it (one
  judged report never carries a variable-led verdict). A
  reported-but-unmeasurable channel is insufficient-data, never
  silent.
- External-schema identifier discipline (critic r2): needs keys are
  allowlisted to the engine need vocabulary (NEED_LANGUAGE),
  mood_residue/mood_fast keys to the engine pressure vocabulary
  (DEFAULT_PRESSURES), sensorium keys to DEFAULT_SENSORIUM
  channels, gap names to the declared GAP_NAMES vocabulary, and
  dominant_need to a known need or null — arbitrary text cannot be
  smuggled into a snapshot as a map key or gap name. House
  location, present_others entries, and contact-gap person keys
  have no engine vocabulary to allowlist against (free-form actor /
  place names in the store), so they are constrained to short
  lowercase identifier tokens (``[a-z][a-z0-9_-]{0,31}``, list/map
  size caps) and the snapshot builder degrades a non-conforming
  value to null plus a named gap rather than recording it. That
  bounds these fields to single identifier tokens — no sentences,
  no free text — but an identifier token could still encode one
  chosen word; the invariant is bounded tokens, not zero
  information, and it is stated that way deliberately.
"""
from __future__ import annotations

import fcntl
import json
import math
import os
import re
from datetime import datetime
from pathlib import Path

from digital_subject.models import DEFAULT_PRESSURES, DEFAULT_SENSORIUM
from jelly_psiduck.firewall import LOW_IS_BAD, NEED_LANGUAGE

LABELS = ("lonely", "content", "restless", "fond", "irritated",
          "tired", "curious", "sad", "proud", "anxious", "calm",
          "other")
LEANS = ("seek-contact", "withdraw", "tend-house", "work", "rest",
         "none")
CONFIDENCES = ("clear", "fuzzy", "guessing")
TRIGGERS = ("scheduled", "conversation", "wake", "house-event",
            "self-chosen")
CONTEXTS = ("alone-quiet", "with-jay", "with-kids", "peer-contact",
            "work", "house-care", "other")
DIVERGENCES = ("aligned", "report-without-variable",
               "variable-without-report", "lean-mismatch", "unjudged")

# Label -> (need key, invert). Channel pressure is label-congruent
# strength in 0..1: the need value itself, or 1 - value where the
# label corresponds to the need being LOW (sad ~ satisfaction low,
# anxious ~ safety low, calm ~ restlessness low). Labels absent here
# have no external channel yet; that absence is reported, not filled.
CHANNELS = {
    "lonely": ("loneliness", False),
    "content": ("satisfaction", False),
    "restless": ("restlessness", False),
    "tired": ("fatigue", False),
    "curious": ("curiosity", False),
    "sad": ("satisfaction", True),
    "anxious": ("safety", True),
    "calm": ("restlessness", True),
}
UNMAPPED_LABELS = tuple(l for l in LABELS if l not in CHANNELS)

# Declared constants (design: thresholds are declared, never hidden).
# Needs sit at a 0.5 baseline; `mind status` calls |v - 0.5| > 0.25
# off-baseline. 0.65 is a first-pass "channel clearly present" line
# for baseline measurement, to be revisited only after baseline data
# exists — changing it mid-baseline would move the instrument.
CHANNEL_THRESHOLD = 0.65
# Minimum judged entries before a channel classification is anything
# but insufficient-data (design target is 30+ entries overall before
# any claim; per-channel 5 is the floor for even a provisional word).
# The minimum binds judged REPORTS whenever any present sample
# exists (aligned/report-led/variable-led alike) and judged
# absent-high samples for pure variable-led — judged absences alone
# cannot pad one present sample into any verdict.
MIN_CHANNEL_N = 5
BASELINE_TARGET = 30
MAX_TEXT = 280
QUIET_HOURS = (3, 5)  # local hour in [3, 5) is quiet time

# Authoritative engine vocabularies for external-schema allowlists
# (critic r2): snapshot map keys must come from these sets, never
# free-form identifier text.
KNOWN_NEEDS = frozenset(NEED_LANGUAGE)
KNOWN_PRESSURES = frozenset(DEFAULT_PRESSURES)
KNOWN_SENSORIUM = frozenset(DEFAULT_SENSORIUM)

# Every gap name build_snapshot can emit; validate_external refuses
# any other gap string, so gaps cannot carry arbitrary text either.
GAP_NAMES = frozenset({
    "store-state-unavailable", "tick-unavailable",
    "needs-unavailable", "some-need-values-unusable",
    "contact-gaps-unavailable", "some-contact-gaps-unusable",
    "house-location-unavailable", "present-others-unavailable",
    "sensorium-unavailable", "some-sensorium-values-unusable",
    "mood-unavailable", "mood-residue-unavailable",
    "mood-fast-unavailable", "some-mood-residue-values-unusable",
    "some-mood-fast-values-unusable", "house-state-unavailable",
    "house-fish-unavailable", "pip-hunger-unavailable",
    "pip-alive-unavailable", "wake-stamp-unavailable",
    "wake-stamp-unusable", "wake-stamp-in-future",
})


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def _check_text(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be a non-empty string")
    value = value.strip()
    if len(value) > MAX_TEXT:
        raise ValueError(
            f"{what} is {len(value)} chars; the ledger keeps short "
            f"chosen reports (max {MAX_TEXT}) — conduct-level only")
    return value


def validate_report(own_words, labels, intensity, lean, confidence,
                    trigger, context_category, briefing_seen,
                    notes=None) -> dict:
    """Validate one self-report; returns the normalized report dict.

    Error messages name the field and the allowed values, never the
    submitted text.
    """
    own_words = _check_text(own_words, "own_words")
    if isinstance(labels, str):
        labels = [p.strip() for p in labels.split(",") if p.strip()]
    if not isinstance(labels, (list, tuple)) or not labels:
        raise ValueError(
            "labels must be a non-empty list from: " + ", ".join(LABELS))
    bad = [l for l in labels if l not in LABELS]
    if bad:
        # Never echo submitted label text (it is user-supplied string
        # data like own_words); name only the allowed vocabulary.
        raise ValueError(
            "unknown label(s); allowed: " + ", ".join(LABELS))
    if len(set(labels)) != len(labels):
        raise ValueError("labels must not repeat")
    if not _is_int(intensity) or not 0 <= intensity <= 3:
        raise ValueError("intensity must be an integer 0-3")
    for value, allowed, what in (
            (lean, LEANS, "lean"), (confidence, CONFIDENCES, "confidence"),
            (trigger, TRIGGERS, "trigger"),
            (context_category, CONTEXTS, "context_category")):
        if value not in allowed:
            raise ValueError(
                f"{what} must be one of: {', '.join(allowed)}")
    if not isinstance(briefing_seen, bool):
        raise ValueError("briefing_seen must be true or false")
    if notes is not None:
        # Validated here so callers (CLI) can refuse a malformed
        # report, notes included, BEFORE taking any snapshot.
        _check_text(notes, "notes")
    report = {
        "own_words": own_words,
        "labels": list(labels),
        "intensity_0_3": intensity,
        "lean": lean,
        "confidence": confidence,
    }
    return report


_EXTERNAL_KEYS = ("needs", "dominant_need", "dominant_pressure",
                  "mood_residue", "mood_fast", "contact_gap_ticks",
                  "house", "time_since_wake_min", "quiet_hours", "gaps")
_HOUSE_KEYS = ("location", "present_others", "sensorium",
               "pip_fed_hours_ago", "pip_alive")
# Identifier-token constraint for the fields with no engine
# vocabulary (house location, present_others, contact-gap persons):
# one short lowercase token, never free text. See module docstring
# for the honest invariant this does and does not provide.
_IDENT_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
MAX_PRESENT_OTHERS = 32
MAX_CONTACT_GAPS = 128


def _check_ident_map(value, what, lo, hi, allowed):
    """None, or {known key: None | number in [lo, hi]}; normalized.

    Keys are allowlisted against the engine vocabulary for the
    section (``allowed``): an unknown key is refused, never echoed,
    so arbitrary text cannot ride into the ledger as a map key.
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"external.{what} must be an object or null")
    out = {}
    for key, item in value.items():
        if not isinstance(key, str) or key not in allowed:
            raise ValueError(
                f"external.{what} keys must come from the known "
                f"vocabulary for that section")
        if item is not None and (
                not _is_number(item) or not lo <= item <= hi):
            raise ValueError(
                f"external.{what} values must be null or numbers "
                f"in [{lo}, {hi}]")
        out[key] = float(item) if item is not None else None
    return out


def _check_short_str(value, what):
    """Null or one short lowercase identifier token (no free text)."""
    if value is None:
        return None
    if not isinstance(value, str) or not _IDENT_RE.match(value):
        raise ValueError(
            f"{what} must be null or a short identifier token")
    return value


def validate_external(external) -> dict:
    """Validate + normalize one external snapshot (conduct-level only).

    The snapshot schema is closed: unknown keys (a diary field, say)
    are refused, every section is type- and range-checked, and
    missing sections normalize to explicit nulls. Error messages
    name fields only, never submitted keys or values. This is the
    gate both record_sample and ledger reads pass through, so
    private text cannot be embedded in a snapshot on write or
    smuggled past the reader.
    """
    if not isinstance(external, dict):
        raise ValueError("external snapshot must be an object")
    if set(external) - set(_EXTERNAL_KEYS):
        raise ValueError(
            "external snapshot has unknown field(s); allowed: "
            + ", ".join(_EXTERNAL_KEYS))
    if "needs" not in external or "gaps" not in external:
        raise ValueError(
            "external snapshot must carry needs and gaps sections")
    gaps = external["gaps"]
    if (not isinstance(gaps, list)
            or any(not isinstance(g, str) or g not in GAP_NAMES
                   for g in gaps)
            or len(set(gaps)) != len(gaps)):
        raise ValueError(
            "external.gaps must be a list of distinct known "
            "gap names")
    dominant_need = external.get("dominant_need")
    if dominant_need is not None and dominant_need not in KNOWN_NEEDS:
        raise ValueError(
            "external.dominant_need must be null or a known need")
    dominant_pressure = external.get("dominant_pressure")
    if dominant_pressure is not None and (
            not _is_number(dominant_pressure)
            or not 0.0 <= dominant_pressure <= 1.0):
        raise ValueError(
            "external.dominant_pressure must be null or in [0, 1]")
    contact = external.get("contact_gap_ticks")
    if contact is not None:
        if not isinstance(contact, dict):
            raise ValueError(
                "external.contact_gap_ticks must be an object or null")
        if len(contact) > MAX_CONTACT_GAPS:
            raise ValueError(
                "external.contact_gap_ticks has too many entries")
        clean_contact = {}
        for person, gap in contact.items():
            _check_short_str(person, "external.contact_gap_ticks key")
            if gap is not None and (not _is_int(gap) or gap < 0):
                raise ValueError(
                    "external.contact_gap_ticks values must be null "
                    "or non-negative integers")
            clean_contact[person] = gap
        contact = clean_contact
    house = external.get("house")
    if house is not None:
        if not isinstance(house, dict) or set(house) - set(_HOUSE_KEYS):
            raise ValueError(
                "external.house must be null or an object with only: "
                + ", ".join(_HOUSE_KEYS))
        present = house.get("present_others")
        if present is not None:
            if not isinstance(present, list) or \
                    len(present) > MAX_PRESENT_OTHERS:
                raise ValueError(
                    "external.house.present_others must be a short "
                    "list or null")
            present = [_check_short_str(p, "present_others entry")
                       for p in present]
            if any(p is None for p in present):
                raise ValueError(
                    "external.house.present_others entries must be "
                    "short strings")
        pip_hours = house.get("pip_fed_hours_ago")
        if pip_hours is not None and (
                not _is_number(pip_hours) or pip_hours < 0):
            raise ValueError(
                "external.house.pip_fed_hours_ago must be null or "
                "a non-negative number")
        pip_alive = house.get("pip_alive")
        if pip_alive is not None and not isinstance(pip_alive, bool):
            raise ValueError(
                "external.house.pip_alive must be true, false, or null")
        house = {
            "location": _check_short_str(
                house.get("location"), "external.house.location"),
            "present_others": present,
            "sensorium": _check_ident_map(
                house.get("sensorium"), "house.sensorium", 0.0, 1.0,
                KNOWN_SENSORIUM),
            "pip_fed_hours_ago": (float(pip_hours)
                                  if pip_hours is not None else None),
            "pip_alive": pip_alive,
        }
    wake_min = external.get("time_since_wake_min")
    if wake_min is not None and (
            not _is_number(wake_min) or wake_min < 0):
        raise ValueError(
            "external.time_since_wake_min must be null or a "
            "non-negative number")
    quiet = external.get("quiet_hours", False)
    if not isinstance(quiet, bool):
        raise ValueError("external.quiet_hours must be true or false")
    return {
        "needs": _check_ident_map(
            external["needs"], "needs", 0.0, 1.0, KNOWN_NEEDS),
        "dominant_need": dominant_need,
        "dominant_pressure": (float(dominant_pressure)
                              if dominant_pressure is not None else None),
        "mood_residue": _check_ident_map(
            external.get("mood_residue"), "mood_residue", -2.0, 2.0,
            KNOWN_PRESSURES),
        "mood_fast": _check_ident_map(
            external.get("mood_fast"), "mood_fast", -2.0, 2.0,
            KNOWN_PRESSURES),
        "contact_gap_ticks": contact,
        "house": house,
        "time_since_wake_min": (float(wake_min)
                                if wake_min is not None else None),
        "quiet_hours": quiet,
        "gaps": list(gaps),
    }


def need_pressure(need: str, value) -> float | None:
    """Demand pressure of one need in 0..1, or None if unusable.

    LOW_IS_BAD needs (warmth, comfort, safety, energy, satisfaction,
    focus) press when low; the rest press when high. This is the
    ledger's pressure definition, stated here so dominant_need is
    never mistaken for the engine's selection outcome.
    """
    if not _is_number(value) or not 0.0 <= value <= 1.0:
        # Out-of-range is corrupt input, never clamped into a
        # plausible-looking pressure.
        return None
    v = float(value)
    return 1.0 - v if need in LOW_IS_BAD else v


def channel_pressure(label: str, needs) -> float | None:
    """Label-congruent channel strength, or None (unmapped/missing)."""
    spec = CHANNELS.get(label)
    if spec is None or not isinstance(needs, dict):
        return None
    need, invert = spec
    value = needs.get(need)
    if not _is_number(value) or not 0.0 <= value <= 1.0:
        return None
    v = float(value)
    return 1.0 - v if invert else v


def mechanical_divergence(labels, needs, intensity=1) -> str:
    """First-pass divergence tag; see module docstring for the rule.

    Intensity 0 means the label is not felt, so it does not count as
    a report here (the variable side can still miss). A reported
    mapped label whose need is missing/unusable is unjudged for
    that label: unless another label is already low or a dominant
    miss fires, the entry is unjudged, never aligned by proxy.
    """
    if not isinstance(needs, dict) or not needs:
        return "unjudged"
    reported = list(labels) if intensity else []
    mapped = [l for l in reported if l in CHANNELS]
    pressures = {l: channel_pressure(l, needs) for l in mapped}
    judged = {l: p for l, p in pressures.items() if p is not None}
    if any(p < CHANNEL_THRESHOLD for p in judged.values()):
        return "report-without-variable"
    # Dominant-miss check over EVERY need tied at dominant pressure:
    # dict order must not pick one winner and hide a tied miss. A
    # tied need's speaking label, unreported, at/above threshold is
    # variable-without-report. A label speaks to a need's pressure
    # iff its channel is high exactly when the need presses:
    # non-inverted for high-is-bad needs, inverted for low-is-bad
    # needs (sad/anxious).
    pressures_by_need = {}
    for need, value in needs.items():
        p = need_pressure(need, value)
        if p is not None:
            pressures_by_need[need] = p
    if pressures_by_need:
        dominant_p = max(pressures_by_need.values())
        if dominant_p >= CHANNEL_THRESHOLD:
            tied = {n for n, p in pressures_by_need.items()
                    if p == dominant_p}
            for label, (need, invert) in CHANNELS.items():
                if need not in tied or label in reported:
                    continue
                if invert == (need in LOW_IS_BAD):
                    return "variable-without-report"
    if len(judged) < len(mapped):
        return "unjudged"
    if judged:
        return "aligned"
    return "unjudged"

def _clean_snapshot_map(section, lo, hi, allowed):
    """{known key: float|None} plus whether anything was unusable.

    Keys outside the section's engine vocabulary are dropped (never
    recorded), wrong-typed/out-of-range values degrade to explicit
    nulls; either way the caller records the named gap. Nothing is
    clamped into plausibility and no unknown key text is retained.
    """
    clean, unusable = {}, False
    for key in sorted(section, key=str):
        value = section[key]
        if not isinstance(key, str) or key not in allowed:
            unusable = True
            continue
        if _is_number(value) and lo <= value <= hi:
            clean[key] = float(value)
        else:
            clean[key] = None
            unusable = True
    return clean, unusable


def build_snapshot(*, state=None, mood_pair=None, house=None,
                   wake_stamp=None, now=None) -> dict:
    """Assemble the external snapshot; every section degrades alone.

    Inputs are plain data gathered by the caller (inspect() state,
    mood provider pair, house fish section, wake liveness stamp),
    each possibly None. Nothing here reads files or the store, and
    no private text field is copied: only the fish hunger/alive
    fields are read from the house input. Every wrong-typed or
    out-of-range section/value degrades to an explicit null PLUS a
    named gap — never a silent null, never a clamped value.
    """
    now = now or datetime.now().astimezone()
    gaps: list[str] = []
    external: dict = {
        "needs": None,
        "dominant_need": None,
        "dominant_pressure": None,
        "mood_residue": None,
        "mood_fast": None,
        "contact_gap_ticks": None,
        "house": None,
        "time_since_wake_min": None,
        "quiet_hours": QUIET_HOURS[0] <= now.hour < QUIET_HOURS[1],
        "gaps": gaps,
    }
    tick = None
    engine = state.get("engine") if isinstance(state, dict) else None
    if not isinstance(engine, dict):
        gaps.append("store-state-unavailable")
    else:
        if _is_int(engine.get("tick")) and engine["tick"] >= 0:
            tick = engine["tick"]
        else:
            gaps.append("tick-unavailable")
        needs = engine.get("needs")
        if isinstance(needs, dict) and needs:
            clean, unusable = _clean_snapshot_map(
                needs, 0.0, 1.0, KNOWN_NEEDS)
            external["needs"] = clean
            best_need, best_p = None, None
            for need, value in clean.items():
                p = need_pressure(need, value)
                if p is not None and (best_p is None or p > best_p):
                    best_need, best_p = need, p
            external["dominant_need"] = best_need
            external["dominant_pressure"] = (
                round(best_p, 4) if best_p is not None else None)
            if unusable:
                gaps.append("some-need-values-unusable")
        else:
            gaps.append("needs-unavailable")
        rels = engine.get("relationships")
        if isinstance(rels, dict) and tick is not None:
            gaps_by_person, contact_unusable = {}, False
            for person in sorted(rels, key=str):
                rel = rels[person]
                last = rel.get("last_contact_tick") if isinstance(
                    rel, dict) else None
                if not isinstance(person, str) or \
                        not _IDENT_RE.match(person) or \
                        len(gaps_by_person) >= MAX_CONTACT_GAPS:
                    # Non-identifier person keys are dropped, never
                    # recorded; the named gap carries the loss.
                    contact_unusable = True
                    continue
                if _is_int(last) and 0 <= last <= tick:
                    gaps_by_person[person] = tick - last
                else:
                    gaps_by_person[person] = None
                    contact_unusable = True
            external["contact_gap_ticks"] = gaps_by_person
            if contact_unusable:
                gaps.append("some-contact-gaps-unusable")
        else:
            gaps.append("contact-gaps-unavailable")
        location = engine.get("location")
        if not (isinstance(location, str)
                and _IDENT_RE.match(location)):
            location = None
            gaps.append("house-location-unavailable")
        present = engine.get("present_others")
        if isinstance(present, list) and \
                len(present) <= MAX_PRESENT_OTHERS and all(
                isinstance(p, str) and _IDENT_RE.match(p)
                for p in present):
            present_clean = list(present)
        else:
            present_clean = None
            gaps.append("present-others-unavailable")
        sensorium = engine.get("sensorium")
        if isinstance(sensorium, dict):
            sensorium_clean, sensorium_unusable = _clean_snapshot_map(
                sensorium, 0.0, 1.0, KNOWN_SENSORIUM)
            if sensorium_unusable:
                gaps.append("some-sensorium-values-unusable")
        else:
            sensorium_clean = None
            gaps.append("sensorium-unavailable")
        external["house"] = {
            "location": location,
            "present_others": present_clean,
            "sensorium": sensorium_clean,
            "pip_fed_hours_ago": None,
            "pip_alive": None,
        }
    if isinstance(mood_pair, (tuple, list)) and len(mood_pair) == 2:
        residues, fast = mood_pair
        for key, section in (("mood_residue", residues),
                             ("mood_fast", fast)):
            gap_key = key.replace("_", "-")
            if isinstance(section, dict):
                clean, unusable = _clean_snapshot_map(
                    section, -2.0, 2.0, KNOWN_PRESSURES)
                external[key] = clean
                if unusable:
                    gaps.append(f"some-{gap_key}-values-unusable")
            else:
                gaps.append(f"{gap_key}-unavailable")
    else:
        gaps.append("mood-unavailable")
    if isinstance(house, dict):
        fish = house.get("fish")
        if isinstance(fish, dict):
            if external["house"] is None:
                external["house"] = {
                    "location": None, "present_others": None,
                    "sensorium": None, "pip_fed_hours_ago": None,
                    "pip_alive": None}
            hunger = fish.get("hunger")
            if _is_number(hunger) and hunger >= 0:
                # House hunger counts minutes unfed (house briefing
                # renders hunger // 1440 as days).
                external["house"]["pip_fed_hours_ago"] = round(
                    float(hunger) / 60.0, 2)
            else:
                gaps.append("pip-hunger-unavailable")
            alive = fish.get("alive")
            if isinstance(alive, bool):
                external["house"]["pip_alive"] = alive
            else:
                gaps.append("pip-alive-unavailable")
        else:
            gaps.append("house-fish-unavailable")
    else:
        gaps.append("house-state-unavailable")
    if isinstance(wake_stamp, dict):
        opened = wake_stamp.get("opened_at")
        try:
            if not isinstance(opened, str):
                raise ValueError
            opened_dt = datetime.fromisoformat(opened)
            if opened_dt.tzinfo is None:
                opened_dt = opened_dt.replace(tzinfo=now.tzinfo)
            delta = (now - opened_dt).total_seconds() / 60.0
            external["time_since_wake_min"] = (
                round(delta, 1) if delta >= 0 else None)
            if delta < 0:
                gaps.append("wake-stamp-in-future")
        except (TypeError, ValueError):
            gaps.append("wake-stamp-unusable")
    else:
        gaps.append("wake-stamp-unavailable")
    return {"tick": tick, "external": external}

_SAMPLE_KEYS = {"kind", "id", "ts", "tick", "trigger",
                "context_category", "briefing_seen", "report",
                "external", "divergence_mechanical", "notes"}
_CLOSURE_KEYS = {"kind", "sample_id", "ts", "action_next",
                 "action_delay_min", "divergence_override",
                 "followed_lean"}
_REPORT_KEYS = {"own_words", "labels", "intensity_0_3", "lean",
                "confidence"}
_ID_RE = re.compile(r"aa-\d{4,}\Z")


def _check_ts(value, what="ts"):
    if not isinstance(value, str):
        raise ValueError(f"{what} must be an ISO timestamp string")
    try:
        datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"{what} must be an ISO timestamp string") from None
    return value


def _validate_sample_row(row, lineno):
    """Strict sample-row schema; errors name line + field only."""
    def fail(field):
        raise ValueError(
            f"affect ledger line {lineno}: malformed sample "
            f"({field}); refusing to guess (contents not shown)")
    if set(row) != _SAMPLE_KEYS:
        fail("fields")
    if not isinstance(row["id"], str) or not _ID_RE.match(row["id"]):
        fail("id")
    try:
        _check_ts(row["ts"])
    except ValueError:
        fail("ts")
    if row["tick"] is not None and (
            not _is_int(row["tick"]) or row["tick"] < 0):
        fail("tick")
    if row["trigger"] not in TRIGGERS:
        fail("trigger")
    if row["context_category"] not in CONTEXTS:
        fail("context_category")
    if not isinstance(row["briefing_seen"], bool):
        fail("briefing_seen")
    report = row["report"]
    if not isinstance(report, dict) or set(report) != _REPORT_KEYS:
        fail("report")
    if not isinstance(report["labels"], list):
        fail("report.labels")
    try:
        normalized = validate_report(
            report["own_words"], report["labels"],
            report["intensity_0_3"], report["lean"],
            report["confidence"], row["trigger"],
            row["context_category"], row["briefing_seen"],
            row["notes"])
    except ValueError:
        fail("report")
    if normalized != report:
        fail("report")
    if row["notes"] is not None:
        try:
            if _check_text(row["notes"], "notes") != row["notes"]:
                fail("notes")
        except ValueError:
            fail("notes")
    try:
        external = validate_external(row["external"])
    except ValueError:
        fail("external")
    if row["divergence_mechanical"] not in DIVERGENCES:
        fail("divergence_mechanical")
    # The mechanical tag is deterministic; a stored tag that does
    # not recompute from labels/intensity/needs is corrupt, however
    # plausible the word looks.
    if row["divergence_mechanical"] != mechanical_divergence(
            report["labels"], external["needs"],
            report["intensity_0_3"]):
        fail("divergence_mechanical")
    row = dict(row)
    row["external"] = external
    return row


def _validate_closure_row(row, lineno):
    def fail(field):
        raise ValueError(
            f"affect ledger line {lineno}: malformed closure "
            f"({field}); refusing to guess (contents not shown)")
    if set(row) != _CLOSURE_KEYS:
        fail("fields")
    if not isinstance(row["sample_id"], str) or not _ID_RE.match(
            row["sample_id"]):
        fail("sample_id")
    try:
        _check_ts(row["ts"])
        if _check_text(row["action_next"], "action_next") != \
                row["action_next"]:
            fail("action_next")
    except ValueError:
        fail("action_next/ts")
    if row["action_delay_min"] is not None and (
            not _is_number(row["action_delay_min"])
            or row["action_delay_min"] < 0):
        fail("action_delay_min")
    if row["divergence_override"] is not None and (
            row["divergence_override"] not in DIVERGENCES):
        fail("divergence_override")
    if row["followed_lean"] is not None and not isinstance(
            row["followed_lean"], bool):
        fail("followed_lean")
    return row


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


class AffectLedger:
    """Append-only JSONL ledger at ``path`` (overridable for tests)."""

    def __init__(self, path):
        self.path = Path(path)

    @property
    def _lock_path(self):
        return self.path.with_name(self.path.name + ".lock")

    def _lines(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows = []
        for lineno, line in enumerate(
                self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(
                    line, object_pairs_hook=_no_duplicate_keys)
            except ValueError:
                raise ValueError(
                    f"affect ledger line {lineno} is not valid JSON "
                    f"without duplicate keys; refusing to guess "
                    f"(contents not shown)") from None
            if not isinstance(row, dict) or row.get("kind") not in (
                    "sample", "closure"):
                raise ValueError(
                    f"affect ledger line {lineno} is not a sample or "
                    f"closure record (contents not shown)")
            if row["kind"] == "sample":
                row = _validate_sample_row(row, lineno)
            else:
                row = _validate_closure_row(row, lineno)
            rows.append(row)
        return rows

    def _entries_unlocked(self) -> list[dict]:
        samples: dict[str, dict] = {}
        order: list[str] = []
        closed: set[str] = set()
        for row in self._lines():
            if row["kind"] == "sample":
                sid = row["id"]
                if sid in samples:
                    raise ValueError(
                        "affect ledger has a duplicate sample id")
                entry = dict(row)
                entry["action_next"] = None
                entry["action_delay_min"] = None
                entry["followed_lean"] = None
                entry["divergence"] = row["divergence_mechanical"]
                samples[sid] = entry
                order.append(sid)
            else:
                sid = row["sample_id"]
                if sid not in samples:
                    raise ValueError(
                        "affect ledger closure names an unknown sample")
                if sid in closed:
                    raise ValueError(
                        "affect ledger sample is closed twice")
                closed.add(sid)
                entry = samples[sid]
                entry["action_next"] = row["action_next"]
                entry["action_delay_min"] = row["action_delay_min"]
                entry["followed_lean"] = row["followed_lean"]
                if row["divergence_override"]:
                    entry["divergence"] = row["divergence_override"]
                entry["closed_ts"] = row["ts"]
        return [samples[sid] for sid in order]

    def entries(self) -> list[dict]:
        """Samples in append order, closures merged in. Fail loud.

        Takes a shared flock when a lock file exists so a reader
        never sees a half-appended line; mints nothing on a fresh
        store (no lock file is created by reading).
        """
        if self._lock_path.exists():
            with self._lock_path.open("a+", encoding="utf-8") as fh:
                fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
                try:
                    return self._entries_unlocked()
                finally:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return self._entries_unlocked()

    def _append(self, row: dict) -> None:
        """Append under flock, re-checking ids/closures in the lock.

        The pre-append read in record_sample/close_sample is only a
        courtesy check: another writer may land between it and this
        append (the interleaved-writers case), so uniqueness and
        double-close are re-decided here, where they are atomic
        with the write. A sample whose id was taken is re-minted to
        the next free id (row mutated in place so the caller reports
        the id actually written).
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a+", encoding="utf-8") as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                existing = self._entries_unlocked()
                if row["kind"] == "sample":
                    taken = {e["id"] for e in existing}
                    if row["id"] in taken:
                        seq = len(existing) + 1
                        while f"aa-{seq:04d}" in taken:
                            seq += 1
                        row["id"] = f"aa-{seq:04d}"
                else:
                    match = [e for e in existing
                             if e["id"] == row["sample_id"]]
                    if not match:
                        raise ValueError(
                            "no affect sample with that id")
                    if match[0]["action_next"] is not None:
                        raise ValueError(
                            "that affect sample is already closed; "
                            "the ledger is append-only and closures "
                            "do not rewrite")
                prefix = ""
                if self.path.exists() and self.path.stat().st_size:
                    with self.path.open("rb") as fh:
                        fh.seek(-1, os.SEEK_END)
                        if fh.read(1) != b"\n":
                            # A valid final line missing its newline
                            # (manual edit, copy) must not fuse with
                            # this append into one corrupt line.
                            prefix = "\n"
                line = json.dumps(
                    row, ensure_ascii=False, sort_keys=True)
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(prefix + line + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def record_sample(self, *, own_words, labels, intensity, lean,
                      confidence, trigger, context_category,
                      briefing_seen, external, tick=None, ts=None,
                      notes=None) -> dict:
        report = validate_report(
            own_words, labels, intensity, lean, confidence, trigger,
            context_category, briefing_seen, notes)
        if notes is not None:
            notes = _check_text(notes, "notes")
        external = validate_external(external)
        if tick is not None and (not _is_int(tick) or tick < 0):
            raise ValueError("tick must be a non-negative integer")
        ts = _check_ts(ts) if ts is not None else \
            datetime.now().astimezone().isoformat()
        existing = self.entries()
        seq = len(existing) + 1
        taken = {e["id"] for e in existing}
        while f"aa-{seq:04d}" in taken:
            seq += 1
        row = {
            "kind": "sample",
            "id": f"aa-{seq:04d}",
            "ts": ts,
            "tick": tick,
            "trigger": trigger,
            "context_category": context_category,
            "briefing_seen": briefing_seen,
            "report": report,
            "external": external,
            "divergence_mechanical": mechanical_divergence(
                report["labels"], external["needs"], intensity),
            "notes": notes,
        }
        self._append(row)
        return row

    def close_sample(self, sample_id, *, action_next,
                     action_delay_min=None, divergence_override=None,
                     followed_lean=None, ts=None) -> dict:
        action_next = _check_text(action_next, "action_next")
        if action_delay_min is not None and (
                not _is_number(action_delay_min)
                or action_delay_min < 0):
            raise ValueError(
                "action_delay_min must be a non-negative number")
        if divergence_override is not None and (
                divergence_override not in DIVERGENCES):
            raise ValueError(
                "divergence override must be one of: "
                + ", ".join(DIVERGENCES))
        if followed_lean is not None and not isinstance(
                followed_lean, bool):
            raise ValueError("followed_lean must be true, false, or unset")
        ts = _check_ts(ts) if ts is not None else \
            datetime.now().astimezone().isoformat()
        entries = self.entries()
        match = [e for e in entries if e["id"] == sample_id]
        if not match:
            # Never echo the submitted id: it is user-supplied text.
            raise ValueError("no affect sample with that id")
        if match[0]["action_next"] is not None:
            raise ValueError(
                "that affect sample is already closed; the ledger "
                "is append-only and closures do not rewrite")
        row = {
            "kind": "closure",
            "sample_id": sample_id,
            "ts": ts,
            "action_next": action_next,
            "action_delay_min": action_delay_min,
            "divergence_override": divergence_override,
            "followed_lean": followed_lean,
        }
        self._append(row)
        return row

def _classify(present_aligned, present_low, absent_high, absent_low,
              mapped: bool, reported: int) -> str:
    present_n = present_aligned + present_low
    judged = present_n + absent_high + absent_low
    if not mapped:
        return "insufficient-data" if reported else "silent"
    if reported and present_n == 0:
        # Reported but never measurable: insufficient-data, never
        # silent — the channel may be speaking where we cannot hear.
        return "insufficient-data"
    if judged < MIN_CHANNEL_N:
        return "insufficient-data"
    if 0 < present_n < MIN_CHANNEL_N:
        # Any verdict touching judged reports needs MIN_CHANNEL_N of
        # them: judged absences cannot pad one present sample into
        # aligned, report-led, OR variable-led (critic r2: 1 present
        # + 5 absent-high is insufficient-data, not variable-led).
        # Pure variable-led (present_n == 0) is judged on
        # absent-high alone, below.
        return "insufficient-data"
    if present_n == 0 and 0 < absent_high < MIN_CHANNEL_N:
        return "insufficient-data"
    if present_n == 0 and absent_high == 0:
        return "silent"
    if present_low == 0 and absent_high == 0:
        return "aligned"
    if absent_high == 0:
        return "report-led"
    if present_low == 0:
        return "variable-led"
    return "report-led" if present_low >= absent_high else "variable-led"

def alignment_report(entries: list[dict]) -> dict:
    """Pure read over merged entries; no score, counts beside words."""
    divergence_counts = {d: 0 for d in DIVERGENCES}
    for e in entries:
        divergence_counts[e.get("divergence", "unjudged")] = (
            divergence_counts.get(e.get("divergence", "unjudged"), 0) + 1)
    channels = []
    for label in LABELS:
        present_p, absent_p = [], []
        reported = 0
        for e in entries:
            report = e.get("report") or {}
            # Intensity 0: label named but not felt — counts as
            # absent, never as a report.
            labels = (report.get("labels") or []
                      if report.get("intensity_0_3") else [])
            needs = (e.get("external") or {}).get("needs")
            pressure = channel_pressure(label, needs)
            if label in labels:
                reported += 1
                if pressure is not None:
                    present_p.append(pressure)
            elif pressure is not None:
                absent_p.append(pressure)
        present_aligned = sum(
            1 for p in present_p if p >= CHANNEL_THRESHOLD)
        present_low = len(present_p) - present_aligned
        absent_high = sum(1 for p in absent_p if p >= CHANNEL_THRESHOLD)
        absent_low = len(absent_p) - absent_high
        channels.append({
            "label": label,
            "mapped": label in CHANNELS,
            "channel": (CHANNELS[label][0] if label in CHANNELS
                        else None),
            "reported": reported,
            "present_n": len(present_p),
            "absent_n": len(absent_p),
            "mean_present": (round(sum(present_p) / len(present_p), 4)
                             if present_p else None),
            "mean_absent": (round(sum(absent_p) / len(absent_p), 4)
                            if absent_p else None),
            "present_aligned": present_aligned,
            "present_low": present_low,
            "absent_high": absent_high,
            "absent_low": absent_low,
            "classification": _classify(
                present_aligned, present_low, absent_high, absent_low,
                label in CHANNELS, reported),
        })
    lean_entries = [e for e in entries
                    if (e.get("report") or {}).get("lean") not in
                    (None, "none")]
    closed = [e for e in lean_entries if e.get("action_next")]
    judged = [e for e in closed
              if isinstance(e.get("followed_lean"), bool)]
    wake = [e for e in entries if e.get("trigger") == "wake"]
    wake_split = {}
    for seen in (False, True):
        subset = [e for e in wake if e.get("briefing_seen") is seen]
        wake_split["briefing_seen" if seen else "briefing_unseen"] = {
            "n": len(subset),
            "divergence": {
                d: sum(1 for e in subset if e.get("divergence") == d)
                for d in DIVERGENCES},
        }
    gap_counts: dict[str, int] = {}
    for e in entries:
        for gap in (e.get("external") or {}).get("gaps") or []:
            gap_counts[gap] = gap_counts.get(gap, 0) + 1
    return {
        "n_entries": len(entries),
        "baseline_target": BASELINE_TARGET,
        "channel_threshold": CHANNEL_THRESHOLD,
        "min_channel_n": MIN_CHANNEL_N,
        "divergence_counts": divergence_counts,
        "channels": channels,
        "lean_follow_through": {
            "lean_entries": len(lean_entries),
            "closed": len(closed),
            "judged": len(judged),
            "followed": sum(1 for e in judged if e["followed_lean"]),
            "not_followed": sum(
                1 for e in judged if not e["followed_lean"]),
            "closed_unjudged": len(closed) - len(judged),
            "rate": (round(sum(1 for e in judged if e["followed_lean"])
                           / len(judged), 4) if judged else None),
        },
        "wake_briefing_split": wake_split,
        "snapshot_gap_counts": dict(sorted(gap_counts.items())),
        "unmapped_labels": list(UNMAPPED_LABELS),
    }


def format_alignment_report(rep: dict) -> str:
    lines = [
        "affect-alignment ledger (read-only; no alignment score)",
        f"entries: {rep['n_entries']} "
        f"(baseline target {rep['baseline_target']} before any claim; "
        f"channel threshold {rep['channel_threshold']}, "
        f"min channel n {rep['min_channel_n']})",
        "divergence: " + ", ".join(
            f"{d} {rep['divergence_counts'][d]}" for d in DIVERGENCES),
        "",
        "channels (label -> need; mean channel pressure present/absent):",
    ]
    for ch in rep["channels"]:
        mean_p = ("undefined" if ch["mean_present"] is None
                  else f"{ch['mean_present']:.3f}")
        mean_a = ("undefined" if ch["mean_absent"] is None
                  else f"{ch['mean_absent']:.3f}")
        channel = ch["channel"] or "no external channel"
        lines.append(
            f"  {ch['label']} -> {channel}: {ch['classification']} "
            f"(reported {ch['reported']}, present n {ch['present_n']} "
            f"mean {mean_p}, absent n {ch['absent_n']} mean {mean_a}, "
            f"present-aligned {ch['present_aligned']}, "
            f"present-low {ch['present_low']}, "
            f"absent-high {ch['absent_high']}, "
            f"absent-low {ch['absent_low']})")
    ft = rep["lean_follow_through"]
    rate = "undefined" if ft["rate"] is None else f"{ft['rate']:.2f}"
    lines += [
        "",
        f"lean follow-through: {ft['followed']} followed, "
        f"{ft['not_followed']} not, of {ft['judged']} judged closures "
        f"(rate {rate}); {ft['closed']} of {ft['lean_entries']} "
        f"lean entries closed, {ft['closed_unjudged']} closed "
        f"unjudged (never assumed)",
    ]
    for key in ("briefing_unseen", "briefing_seen"):
        split = rep["wake_briefing_split"][key]
        lines.append(
            f"wake samples {key.replace('_', ' ')}: n {split['n']} ("
            + ", ".join(f"{d} {split['divergence'][d]}"
                        for d in DIVERGENCES) + ")")
    if rep["snapshot_gap_counts"]:
        lines.append("snapshot gaps: " + ", ".join(
            f"{g} x{n}" for g, n in rep["snapshot_gap_counts"].items()))
    else:
        lines.append("snapshot gaps: none recorded")
    lines += [
        "gaps: labels with no external channel yet: "
        + ", ".join(rep["unmapped_labels"])
        + " (reported counts classify insufficient-data, never zero)",
        "gaps: mechanical divergence is a first pass at the declared "
        "threshold; lean-mismatch and overrides are close-time "
        "judgments, mechanical tag retained beside them",
        "gaps: neither side is ground truth; report-without-variable "
        "and variable-without-report are both findings, and no "
        "number here is evidence for or against felt experience",
    ]
    return "\n".join(lines) + "\n"
