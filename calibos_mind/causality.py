"""Causality audit report — the Article 22 (Internal Causality)
causal/decorative/untested split, in one read-only command.

Domain 22 pass, 2026-12-20 (tick 1707): the evidence for which
represented states actually do causal work is scattered across the
decisions, gains, mood, relationships, sensorium, and narrative-claim
instruments, and decorative states (mood-residue gain with 0 firings
ever, relationship familiarity frozen at a single value, narrative
claims at the confidence floor) get cited as if explanatory. This
module builds only the audit surface: one report composing those
existing instruments/ledgers, classifying each represented state
``causal`` / ``decorative`` / ``untested`` from measured numbers.
It installs no mechanism, owns no sidecar, mints no state, and
writes nothing — so the regression genome's atomic-save-shadow rule
is satisfied vacuously (no write, no ``.tmp``).

Composition, not re-parsing (so numbers cannot drift from the
instruments that own them):

- formed-habit bypass: ``decisions.decisions_report`` (counterfactual
  traces total, last-100-tick count, margin mean);
- state-congruent and mood-residue gains: ``gains.GainLedger`` +
  ``gains.gains_report`` (ledger firings, near-miss totals, mood
  would-be count), with the would-be count from ``mood.mood_report``
  exactly as ``mind gains`` composes it;
- relationship familiarity: ``relationships.relationships_report``
  (per-relationship familiarity and contact gap; a missing
  last-contact stamp is gap undefined there and stays undefined
  here, never a quiet zero);
- narrative claims: ``learning._narrative_claims`` (the whole-writer-
  shape claim validator personality_report also reuses), whose
  at-floor flag is ``motivation.is_at_floor`` — within 0.001 of 0.5,
  so 0.501 is at floor and 0.502 is not;
- sensorium channels: ``sensorium.sensorium_report`` (varied /
  frozen / undefined verdicts per channel against defaults).

Classification rules — pure functions of the composed numbers,
unit-tested at their boundaries:

- bypass: ``causal`` iff recorded traces > 0, else ``untested``
  (an absent counterfactual sidecar is labelled never-recorded,
  distinct from a present-empty sidecar's measured zero);
- state-congruent gain: ``causal`` iff ledger firings > 0, else
  ``untested`` (near-misses are boosted-but-never-admitted, shown
  as evidence, never counted as firings);
- mood-residue gain: ``causal`` iff firings > 0; ``decorative``
  iff firings == 0 and would-be > 0 (latent reach that has never
  once fired); else ``untested``. An absent gains ledger is
  labelled never-fired, never conflated with a present ledger's
  measured zero — the row states which;
- relationship familiarity: ``decorative`` (labelled frozen) iff
  >= 2 relationships carry a single distinct familiarity value
  (exact equality); distinct values, or fewer than 2
  relationships, are ``untested`` — variation alone is not causal
  evidence;
- narrative claims: ``decorative`` (labelled at-floor) iff claims
  exist and every claim is at floor (within 0.001 of 0.5);
  otherwise ``untested`` — above-floor and below-floor claims are
  counted in separate buckets (a confidence revised below the
  floor is not above it), neither has causal evidence in this
  report, and no claim is ever presented as a priority;
- sensorium channels: ``decorative`` iff no channel varied and
  none is undefined (every channel a frozen constant); otherwise
  ``untested`` — a varied channel is variation, not isolated
  causal work, and frozen channels are listed as decorative
  constants, never as adaptation. Undefined channels (missing
  from the store sensorium) stay undefined, never frozen zeros.

Explicit gaps, always printed: the renderer/LLM override is
unconstrained (absent — no instrument here constrains or measures
it); this audit is functional causal contribution only, with no
intrinsic physical causality or integrated-information claim (the
V4 boundary); attention replay and the removal test are
intervention instruments this report does not run, and their
results are neither included nor faked.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections): the report dict is built in full before
anything is printed. Missing engine/workspace sections the rows
read, wrong types, and non-finite values anywhere in the state
tree raise ValueError. The composed sidecar parsers
(decisions/gains/mood trackers) validate their schemas but parse
with plain ``json`` — duplicate keys would last-win silently — so
each sidecar this report relies on first passes a narrow strict-
JSON pre-check (duplicate keys, non-finite constants, unparseable
or deeply nested JSON, and a present sidecar whose top level is
not an object — present ``null`` is malformed, never conflated
with an absent sidecar) and, for the mood sidecar, a residues-
section presence and finite-number check (MoodTracker defaults a
missing section to empty, a quiet zero, and its number check
leaks OverflowError on a huge-int residue). Beyond that top-level
shape the pre-check validates no schema of its own; schema stays
with the composed parsers, so nothing drifts.
A bypass trace or ledger entry stamped after the store tick is
writer-impossible and raises. The mood provider pair and records
are validated strictly before ``mood_report`` (which is lenient by
design for view construction): a malformed pair is malformed
input here, never a quiet would-be zero; a dict passed where a
collection of ids/concepts belongs is a wrong type, never silently
iterated by its keys. A near-miss count is a per-tick count bounded
by the records in view, so a count beyond writer-int range
(``bit_length > 63``, the bound the agency/prospection tree checks
and prediction_errors' ``_WRITER_INT_MAX = 2**63 - 1`` use) is
writer-impossible malformed input, checked here on the causality
path only — ``gains._validate_near_miss`` and every other command
keep their existing behavior. The CLI likewise pre-validates, on
this command's path only, every sidecar subject construction loads
(salience, interoception, familiarity, ambivalence, habits,
dormancy, expectations, prediction errors): some of their trackers
silently default a present non-object top level (``null``) to
absent, which a read-only audit must never print as a clean report
over — present non-object raises ValueError before construction,
with zero stdout, and the file is never reset or rewritten. Other
commands' tracker behavior is unchanged.

Determinism: identical state + sidecars + mood inputs ->
byte-identical text (rows in fixed order, distinct familiarity
values sorted, floats in fixed form, no clock).
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from .agency import _reject_non_finite_tree
from .decisions import _one_line, decisions_report
from .environment import _validate_sensorium_keys
from .gains import (
    GAIN_MOOD_RESIDUE,
    GAIN_STATE_CONGRUENT,
    GainLedger,
    gains_report,
)
from .learning import _is_int, _is_number, _narrative_claims, _require_map, _safe_repr
from .mood import mood_report
from .relationships import relationships_report
from .sensorium import CHANNELS, sensorium_report

CAUSAL = "causal"
DECORATIVE = "decorative"
UNTESTED = "untested"

# The gap lines, printed verbatim on every report (spec row 7).
GAPS = (
    "renderer/LLM override unconstrained (absent) — no instrument "
    "here constrains or measures renderer override",
    "functional causal contribution only — no intrinsic physical "
    "causality or integrated-information claim (V4 boundary)",
    "attention replay and removal-test are intervention "
    "instruments not run by this report — their results are "
    "neither included nor faked",
)


# -- classification rules: pure functions of the composed numbers -----------

def classify_bypass(total_traces: int) -> str:
    """Causal iff at least one bypass trace is recorded."""
    return CAUSAL if total_traces > 0 else UNTESTED


def classify_state_congruent(firings: int) -> str:
    """Causal iff the gain has admitted at least one record."""
    return CAUSAL if firings > 0 else UNTESTED


def classify_mood_residue(firings: int, would_be: int) -> str:
    """Causal iff it has fired; decorative iff it has latent reach
    (would-be > 0) yet has never fired; else untested. Ledger
    presence changes the label, never the class."""
    if firings > 0:
        return CAUSAL
    if would_be > 0:
        return DECORATIVE
    return UNTESTED


def classify_familiarity(values) -> str:
    """Decorative (frozen) iff >= 2 relationships share a single
    distinct familiarity value, exact equality."""
    values = list(values)
    if len(values) >= 2 and len(set(values)) == 1:
        return DECORATIVE
    return UNTESTED


def classify_claims(at_floor: int, total: int) -> str:
    """Decorative (at-floor) iff claims exist and all are at floor.
    Not-at-floor claims (above or below) are untested, never
    causal by confidence."""
    if total > 0 and at_floor == total:
        return DECORATIVE
    return UNTESTED


def classify_sensorium(varied: int, frozen: int, undefined: int) -> str:
    """Decorative iff every channel is a frozen constant (none
    varied, none undefined). Variation is untested, not causal."""
    if varied == 0 and undefined == 0 and frozen > 0:
        return DECORATIVE
    return UNTESTED


# -- strict-JSON sidecar pre-check -------------------------------------------

# Absent-sidecar sentinel: distinct from every parsed JSON value,
# so a present sidecar containing ``null`` can never be conflated
# with no sidecar at all (the never-fired / absent label).
_ABSENT = object()


def _strict_json_file(path, label: str):
    """Parsed JSON object of a present sidecar, or ``_ABSENT``
    when there is no sidecar (no path, or path does not exist).

    Narrow pre-check only: duplicate keys, non-finite constants
    (``NaN``/``Infinity`` literals), unparseable JSON, nesting
    deep enough to exhaust the parser, and a present top level
    that is not an object (every writer sidecar here is an
    object; present ``null`` is malformed, never never-fired)
    all raise ValueError before the composed parser re-reads the
    file — its plain ``json`` load would last-win a duplicate
    key or leak RecursionError. Schema validation beyond the
    top-level shape stays with the composed parser.
    """
    if path is None:
        return _ABSENT
    path = Path(path)
    if not path.exists():
        return _ABSENT

    def _no_duplicates(pairs):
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
            object_pairs_hook=_no_duplicates,
            parse_constant=_no_constants)
    except (ValueError, OSError, RecursionError) as exc:
        raise ValueError(
            f"malformed {label} sidecar at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed {label} sidecar at {path}: top level is "
            f"not an object (got {type(data).__name__}) — a "
            f"present sidecar is never the absent/never-fired "
            f"state")
    return data


def validate_mood_sidecar(path) -> None:
    """Strict-JSON pre-check for the mood sidecar, plus the
    residues-section presence MoodTracker would otherwise default
    to empty (a quiet zero) and finite-number residue values
    validated overflow-safely here, before subject construction:
    MoodTracker's own number check leaks OverflowError on a
    huge-int residue (``math.isfinite(10**400)``), and malformed
    input must surface as ValueError. Absent sidecar is defined
    (no mood residue recorded yet). Called by the CLI before
    subject construction, which is where the tracker parses the
    file."""
    data = _strict_json_file(path, "mood")
    if data is _ABSENT:
        return
    if "residues" not in data:
        raise ValueError(
            f"malformed mood sidecar at {path}: 'residues' section "
            f"is missing — a present sidecar without its section "
            f"is malformed, not empty")
    residues = data["residues"]
    if not isinstance(residues, dict):
        raise ValueError(
            f"malformed mood sidecar at {path}: 'residues' is not "
            f"an object (got {type(residues).__name__})")
    for key, value in residues.items():
        # learning._is_number is overflow-safe (huge ints read as
        # not-a-number, never an OverflowError leak); JSON keys
        # are always strings, so only values need the check.
        if not _is_number(value):
            raise ValueError(
                f"malformed mood sidecar at {path}: residue for "
                f"{key!r} is not a finite number "
                f"(got {_safe_repr(value)})")


def _validate_near_miss_bounds(data, path) -> None:
    """Bound near-miss counts to writer-int range, causality path
    only. A near-miss count is a per-tick count of eligible records
    (``gains`` increments it once per record in view), so a count
    with ``bit_length > 63`` — beyond ``2**63 - 1``, the writer-int
    bound the agency/prospection tree checks and prediction_errors
    use — is writer-impossible malformed input, not an evidence
    number to print. Narrow by design: shape/schema stays with
    ``GainLedger`` (a non-list ``ticks``, non-object entry, or
    non-object ``near_miss`` is skipped here and rejected there);
    only an in-shape integer count out of writer range raises here,
    before the ledger totals it. ``gains._validate_near_miss`` is
    deliberately untouched, so no other command's behavior moves."""
    ticks = data.get("ticks") if isinstance(data, dict) else None
    if not isinstance(ticks, list):
        return
    for entry in ticks:
        if not isinstance(entry, dict):
            continue
        near_miss = entry.get("near_miss")
        if not isinstance(near_miss, dict):
            continue
        for gain, count in near_miss.items():
            if _is_int(count) and count.bit_length() > 63:
                raise ValueError(
                    f"malformed gain-firings sidecar at {path}: "
                    f"near_miss count for {gain!r} is beyond "
                    f"writer-int range (2**63 - 1) — a per-tick "
                    f"count cannot exceed the records in view")


def _validate_relationship_keys(relationships) -> None:
    """Relationship ids are strings (the JSON writer shape).
    ``relationships_report`` sorts rows by person id, so mixed-
    type keys would leak TypeError from ``sorted()`` instead of
    the malformed-input ValueError; check key types here, in
    the composing module, before composing it."""
    for key in relationships:
        if not isinstance(key, str):
            raise ValueError(
                f"malformed store: relationship id "
                f"{_safe_repr(key)} is not a string "
                f"(got {type(key).__name__})")


# -- raw payload validation (CLI, before subject construction) ---------------

def validate_raw_payload(payload) -> None:
    """Raise ValueError unless every raw payload section this
    report reads is present with its writer type and whole writer
    shape where the loader would otherwise default a field
    silently (relationship familiarity, narrative claims). Pure
    check over the parsed payload dict; reading the payload
    (read-only) is the caller's job, and I/O-class failures there
    stay unmasked."""
    if not isinstance(payload, dict):
        raise ValueError(
            f"malformed store: payload is not an object "
            f"(got {type(payload).__name__})")
    _reject_non_finite_tree(payload, "store")
    _require_map(payload, "workspace")
    engine = _require_map(payload, "engine")
    _require_map(payload, "engine", "relationships")
    _require_map(payload, "engine", "narrative")
    _require_map(payload, "engine", "sensorium")
    records = payload["workspace"].get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a non-negative "
            f"integer tick in writer range, got {_safe_repr(tick)}")
    if "location" not in engine or not isinstance(
            engine["location"], str):
        raise ValueError(
            "malformed store: engine/location is missing or not a "
            "string — the engine always writes it")
    # Whole-shape checks the loader could mask: relationships
    # (familiarity / last-contact range) and claims (every writer
    # field) validate on the raw sections, before construction.
    _validate_relationship_keys(engine["relationships"])
    relationships_report(payload)
    _narrative_claims(engine["narrative"], tick)
    _validate_sensorium_keys(engine["sensorium"])


# -- mood inputs --------------------------------------------------------------

def _validate_mood_inputs(mood_inputs):
    """The mood report from strictly validated provider inputs.

    ``mood_inputs`` is None (no mood state at all — would-be
    unavailable, never zero) or ``(residues, fast_deviations,
    records, view_ids)`` as ``mind gains`` gathers them.
    ``mood_report`` is lenient by design (it also serves view
    construction); here a non-dict pair, a non-finite residue,
    records/view_ids that are None or not iterable, a record
    without a unique non-empty string id, or concepts that are
    not strings are malformed input, never a quiet would-be
    undercount. Iterable concepts (including a one-shot
    iterator) are materialized once during validation and the
    materialized tuple is what ``mood_report`` sees — validating
    an iterator and then handing over the exhausted original
    would silently zero the would-be count."""
    if mood_inputs is None:
        return mood_report(None, None, (), view_ids=())
    try:
        residues, fast, records, view_ids = mood_inputs
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "malformed mood inputs: expected (residues, "
            "fast_deviations, records, view_ids)") from exc
    for label, mapping in (("residues", residues),
                           ("fast_deviations", fast)):
        if not isinstance(mapping, dict):
            raise ValueError(
                f"malformed mood inputs: {label} is not an object "
                f"(got {type(mapping).__name__})")
        for key, value in mapping.items():
            if not isinstance(key, str) or not _is_number(value):
                raise ValueError(
                    f"malformed mood inputs: {label}[{_safe_repr(key)}] "
                    f"is not a finite number (got {_safe_repr(value)})")
    if records is None or view_ids is None:
        raise ValueError(
            "malformed mood inputs: records and view_ids must be "
            "collections, not None — None here is malformed input, "
            "never an empty store/view")
    if isinstance(records, (str, bytes, dict)):
        # A dict would silently iterate its keys as "records";
        # the writer shape is a collection of record objects.
        raise ValueError(
            "malformed mood inputs: records is not a collection "
            f"of records (got {type(records).__name__})")
    try:
        records = list(records)
    except TypeError as exc:
        raise ValueError(
            "malformed mood inputs: records is not iterable "
            f"(got {type(records).__name__})") from exc
    if isinstance(view_ids, (str, bytes, dict)):
        # Bare string iterates characters; a dict iterates its
        # keys — both are wrong types, not id collections.
        raise ValueError(
            "malformed mood inputs: view_ids is not a collection "
            f"of record ids (got {type(view_ids).__name__})")
    try:
        view_ids = tuple(view_ids)
    except TypeError as exc:
        raise ValueError(
            "malformed mood inputs: view_ids is not iterable "
            f"(got {type(view_ids).__name__})") from exc
    if not all(isinstance(v, str) for v in view_ids):
        raise ValueError(
            "malformed mood inputs: view_ids are not all record "
            "id strings")
    seen_ids = set()
    materialized = []
    for record in records:
        rid = getattr(record, "id", None)
        if not isinstance(rid, str) or not rid:
            raise ValueError(
                "malformed mood inputs: a record has no non-empty "
                f"string id (got {_safe_repr(rid)})")
        if rid in seen_ids:
            raise ValueError(
                f"malformed mood inputs: record id {rid!r} appears "
                f"twice — the would-be count would double-count it")
        seen_ids.add(rid)
        concepts = getattr(record, "concepts", None)
        if concepts is None:
            concept_tuple = ()
        elif isinstance(concepts, (str, bytes, dict)):
            # Bare string iterates characters; a dict iterates
            # its keys — both wrong types, not concept collections
            # (writer shape is a tuple of strings).
            raise ValueError(
                f"malformed mood inputs: record {rid!r} concepts "
                f"are not a collection of strings")
        else:
            try:
                concept_tuple = tuple(concepts)
            except TypeError as exc:
                raise ValueError(
                    f"malformed mood inputs: record {rid!r} "
                    f"concepts are not a collection of strings"
                ) from exc
            if not all(isinstance(c, str) for c in concept_tuple):
                raise ValueError(
                    f"malformed mood inputs: record {rid!r} concepts "
                    f"are not a collection of strings")
        # mood_report reads only id + concepts; hand it the
        # materialized concepts, never a possibly-exhausted
        # iterator, and never mutate the caller's record.
        materialized.append(
            SimpleNamespace(id=rid, concepts=concept_tuple))
    return mood_report(residues, fast, materialized,
                       view_ids=view_ids)


# -- the report ----------------------------------------------------------------

def causality_report(state: dict, *, counterfactual_path=None,
                     gains_path=None, mood_inputs=None,
                     sensitivities=None) -> dict:
    """The causality audit from one inspect() snapshot plus the
    counterfactual and gains sidecars and the mood provider
    inputs. Pure read: builds the whole dict before anything is
    printed, so malformed input raises ValueError before any
    partial report; nothing is written and no sidecar is minted
    on a fresh store.

    Returns ``{"tick", "rows", "gaps", "class_counts"}``; each row
    is ``{"state", "class", "evidence", "label"}`` in fixed order
    (bypass, state-congruent gain, mood-residue gain, relationship
    familiarity, narrative claims, sensorium channels), evidence
    carrying the exact composed numbers and label the honest
    qualifier (never-fired vs measured zero, frozen, at-floor,
    undefined gaps). Undefined values are None, never quiet zeros:
    margin mean with no traces, max contact gap with no defined
    gap, mood would-be with no mood state.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    _reject_non_finite_tree(state, "store")
    _require_map(state, "workspace")
    engine = _require_map(state, "engine")
    _require_map(state, "engine", "relationships")
    narrative = _require_map(state, "engine", "narrative")
    sensorium = _require_map(state, "engine", "sensorium")
    records = state["workspace"].get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a non-negative "
            f"integer tick in writer range, got {_safe_repr(tick)}")
    if "location" not in engine or not isinstance(
            engine["location"], str):
        raise ValueError(
            "malformed store: engine/location is missing or not a "
            "string — the engine always writes it")
    extra_channels = _validate_sensorium_keys(sensorium)
    if sensitivities is not None:
        if not isinstance(sensitivities, dict) or not all(
                isinstance(k, str) and _is_number(v)
                for k, v in sensitivities.items()):
            raise ValueError(
                "malformed sensitivities: not an object of finite "
                "numbers")

    # Strict-JSON pre-checks before the composed parsers re-read
    # the sidecars (duplicate keys would last-win there).
    _strict_json_file(counterfactual_path, "counterfactual")
    gains_data = _strict_json_file(gains_path, "gain-firings")
    gains_present = gains_data is not _ABSENT
    if gains_present:
        _validate_near_miss_bounds(gains_data, gains_path)

    # 1. Formed-habit bypass (decisions data).
    decisions = decisions_report(
        tick, counterfactual_path=counterfactual_path,
        ambivalence_path=None)
    recent = decisions["most_recent"]
    if recent is not None and recent["tick"] > tick:
        raise ValueError(
            f"malformed counterfactual sidecar: trace tick "
            f"{recent['tick']} is after the store tick {tick} — a "
            f"bypass cannot be observed in the future")
    bypass_row = {
        "state": "formed-habit bypass",
        "class": classify_bypass(decisions["total_traces"]),
        "evidence": {
            "sidecar_present": decisions["counterfactual_present"],
            "total_traces": decisions["total_traces"],
            "traces_last_100_ticks": decisions["traces_in_window"],
            "margin_mean": decisions["margin_mean"],
        },
        "label": (None if decisions["total_traces"] > 0 else
                  "no counterfactual sidecar — never recorded"
                  if not decisions["counterfactual_present"] else
                  "present sidecar, measured zero traces"),
    }

    # 2+3. Affect gains (gains ledger + mood would-be).
    mood_rep = _validate_mood_inputs(mood_inputs)
    ledger = GainLedger(gains_path) if gains_present else None
    gains = gains_report(ledger, mood_rep, tick)
    if gains["last_tick"] is not None and gains["last_tick"] > tick:
        raise ValueError(
            f"malformed gain-firings sidecar: ledger tick "
            f"{gains['last_tick']} is after the store tick {tick} "
            f"— a firing cannot be observed in the future")
    state_firings = gains["totals"][GAIN_STATE_CONGRUENT]
    mood_firings = gains["totals"][GAIN_MOOD_RESIDUE]
    would_be = (gains["would_be"]["total_records"]
                if gains["would_be"]["has_mood_state"] else None)
    ledger_label = ("no ledger — never fired"
                    if not gains["has_ledger"] else
                    "present ledger, measured zero")
    state_row = {
        "state": "state-congruent gain",
        "class": classify_state_congruent(state_firings),
        "evidence": {
            "ledger_present": gains["has_ledger"],
            "firings": state_firings,
            "near_miss": gains["near_miss_totals"]
            [GAIN_STATE_CONGRUENT],
        },
        "label": None if state_firings > 0 else ledger_label,
    }
    if would_be is None:
        # No mood state: would-be unavailable, never zero; a
        # never-fired gain with unknown latent reach is untested.
        mood_class = CAUSAL if mood_firings > 0 else UNTESTED
        mood_label = ("no mood state — would-be unavailable"
                      if mood_firings == 0 else None)
    else:
        mood_class = classify_mood_residue(mood_firings, would_be)
        mood_label = None if mood_firings > 0 else ledger_label
    mood_row = {
        "state": "mood-residue gain",
        "class": mood_class,
        "evidence": {
            "ledger_present": gains["has_ledger"],
            "firings": mood_firings,
            "near_miss": gains["near_miss_totals"]
            [GAIN_MOOD_RESIDUE],
            "would_be": would_be,
        },
        "label": mood_label,
    }

    # 4. Relationship familiarity (relationships data).
    _validate_relationship_keys(engine["relationships"])
    rels = relationships_report(state)
    values = [row["familiarity"] for row in rels["rows"]]
    distinct = sorted(set(values))
    defined_gaps = [row["gap"] for row in rels["rows"]
                    if row["gap"] is not None]
    undefined_gaps = len(values) - len(defined_gaps)
    familiarity_class = classify_familiarity(values)
    familiarity_row = {
        "state": "relationship familiarity",
        "class": familiarity_class,
        "evidence": {
            "n_relationships": len(values),
            "distinct_values": distinct,
            "max_gap": max(defined_gaps) if defined_gaps else None,
            "undefined_gaps": undefined_gaps,
        },
        "label": ("frozen" if familiarity_class == DECORATIVE
                  else None),
    }

    # 5. Narrative claims (learning claim validator + is_at_floor).
    # Three buckets partition the total: at floor (within 0.001
    # of 0.5, so 0.501 at / 0.502 above), above floor, and below
    # floor — a confidence revised below the floor (bidirectional
    # revision makes 0.2 writer-possible) is not above it, and
    # counting it there would be a factually wrong evidence
    # number. Bucket by the at_floor flag + side of 0.5 so the
    # partition can never disagree with is_at_floor's boundary.
    claims = _narrative_claims(narrative, tick)
    at_floor = sum(1 for c in claims if c["at_floor"])
    above_floor = sum(1 for c in claims
                      if not c["at_floor"] and c["confidence"] > 0.5)
    below_floor = len(claims) - at_floor - above_floor
    claims_class = classify_claims(at_floor, len(claims))
    not_at_floor = [name for name, count in
                    (("above-floor", above_floor),
                     ("below-floor", below_floor)) if count]
    claims_row = {
        "state": "narrative claims",
        "class": claims_class,
        "evidence": {
            "total": len(claims),
            "at_floor": at_floor,
            "above_floor": above_floor,
            "below_floor": below_floor,
        },
        "label": ("at-floor — uninformative, not priorities"
                  if claims_class == DECORATIVE else
                  " and ".join(not_at_floor)
                  + " claims untested, not priorities"
                  if not_at_floor else None),
    }

    # 6. Sensorium channels (sensorium data).
    sensorium_rep = sensorium_report(state, sensitivities)
    varied = [c for c in CHANNELS
              if sensorium_rep["channels"][c]["verdict"] == "varied"]
    frozen = [c for c in CHANNELS
              if sensorium_rep["channels"][c]["verdict"] == "frozen"]
    undefined = [c for c in CHANNELS
                 if sensorium_rep["channels"][c]["verdict"]
                 == "undefined"]
    sensorium_row = {
        "state": "sensorium channels",
        "class": classify_sensorium(
            len(varied), len(frozen), len(undefined)),
        "evidence": {
            "varied": len(varied),
            "total_channels": len(CHANNELS),
            "varied_channels": varied,
            "frozen_channels": frozen,
            "undefined_channels": undefined,
            "extra_channels": extra_channels,
        },
        "label": ("frozen channels are decorative constants, "
                  "not adaptation" if frozen else None),
    }

    rows = [bypass_row, state_row, mood_row, familiarity_row,
            claims_row, sensorium_row]
    class_counts = {name: sum(1 for r in rows if r["class"] == name)
                    for name in (CAUSAL, DECORATIVE, UNTESTED)}
    return {"tick": tick, "rows": rows, "gaps": list(GAPS),
            "class_counts": class_counts}


def _fmt_float(value) -> str:
    """Fixed-form float, or the honest undefined. A value that
    4dp would misrender (two distinct familiarity values rounding
    to the same text) renders at full precision instead — the
    text must never make distinct values look frozen."""
    if value is None:
        return "undefined"
    if round(float(value), 4) == float(value):
        return f"{value:.4f}"
    return repr(float(value))


def format_causality_report(rep: dict) -> str:
    """The report as deterministic text: identical inputs ->
    byte-identical text. One row per represented state, class
    first, evidence numbers exact, then the gap lines."""
    counts = rep["class_counts"]
    lines = [
        f"causality (tick {rep['tick']}) — read-only",
        f"  {counts[CAUSAL]} causal, {counts[DECORATIVE]} "
        f"decorative, {counts[UNTESTED]} untested "
        f"(of {len(rep['rows'])} represented states)",
    ]
    for row in rep["rows"]:
        ev = row["evidence"]
        if row["state"] == "formed-habit bypass":
            margin_mean = ("undefined" if ev["margin_mean"] is None
                           else f"{ev['margin_mean']:.4f}")
            detail = (
                f"{ev['total_traces']} counterfactual traces "
                f"({ev['traces_last_100_ticks']} in last 100 "
                f"ticks), margin mean {margin_mean}")
        elif row["state"] == "state-congruent gain":
            detail = (f"{ev['firings']} ledger firings, "
                      f"{ev['near_miss']} near-miss")
        elif row["state"] == "mood-residue gain":
            would_be = ("undefined" if ev["would_be"] is None
                        else str(ev["would_be"]))
            detail = (f"{ev['firings']} ledger firings, "
                      f"{ev['near_miss']} near-miss, "
                      f"{would_be} would-be")
        elif row["state"] == "relationship familiarity":
            distinct = ", ".join(
                _fmt_float(v) for v in ev["distinct_values"]) \
                or "none"
            max_gap = ("undefined" if ev["max_gap"] is None
                       else str(ev["max_gap"]))
            detail = (
                f"{len(ev['distinct_values'])} distinct value(s) "
                f"[{distinct}] across {ev['n_relationships']} "
                f"relationship(s), max contact gap {max_gap} ticks"
                + (f" ({ev['undefined_gaps']} undefined)"
                   if ev["undefined_gaps"] else ""))
        elif row["state"] == "narrative claims":
            detail = (f"{ev['at_floor']} of {ev['total']} claims "
                      f"at floor (within 0.001 of 0.5), "
                      f"{ev['above_floor']} above floor, "
                      f"{ev['below_floor']} below floor")
        elif row["state"] == "sensorium channels":
            detail = (
                f"{ev['varied']} of {ev['total_channels']} "
                f"channels varied"
                + (f" ({', '.join(ev['varied_channels'])})"
                   if ev["varied_channels"] else "")
                + f"; frozen: "
                + (", ".join(ev["frozen_channels"]) or "none")
                + (f"; undefined: "
                   f"{', '.join(ev['undefined_channels'])}"
                   if ev["undefined_channels"] else "")
                + (f"; extra channels not counted: "
                   f"{', '.join(_one_line(c) for c in ev['extra_channels'])}"
                   if ev["extra_channels"] else ""))
        else:  # pragma: no cover - rows are built above only
            detail = ""
        line = f"  [{row['class']}] {row['state']}: {detail}"
        if row["label"]:
            line += f" — {row['label']}"
        lines.append(line)
    for gap in rep["gaps"]:
        lines.append(f"  gap: {gap}")
    return "\n".join(lines) + "\n"
