"""Friction report — the Article 30 (Lack of friction)
constraint-cost audit, in one read-only command (2026-12-28).

Article 30: documented limits should affect allocation,
performance, recovery, or revision predictably; the diagnostic
discrepancy is narrated burden with no functional counterpart;
manufactured dysfunction is rejected. The Dec 28 review found
real costs in the live store (a 16-slot view over thousands of
records, composed weariness at/above both deferral gates, habit
bypass traces, refused-stale-view outcomes, narrative claims at
the confidence floor) but no single instrument classifying
which limits are actually binding vs decorative vs untested,
and the fatigue-scaled cognition threshold (friction.py,
2026-09-24) had no firing ledger and no read surface showing
whether it binds now. This module builds only that audit
surface — a read-only report over existing state, each cost
channel mechanically classified — and installs no dysfunction,
no latency, and no burden: friction.py mechanics, the frozen
engine, and the cartridge are untouched, and efficiency is not
treated as a defect. It does not measure friction or
consciousness, and it says so every time.

Channels (six; revision splits into prompt revision and claim
floor because their binding evidence differs), each classified
mechanically from the printed numbers, never from a narrative:

- ``binding-now``: the limit is in force at this tick (scaled
  threshold above base; weariness at/above a bucket's
  effective deferral gate — the gate ``DeferralTracker.decide``
  applies to a first low-urgency defer, raw gate plus
  escalation/forgotten penalty capped at GATE_CAP — after
  deferral has fired; available records excluded from
  the view; bypass traces or refused-stale-view outcomes in
  the last 100 ticks; claims at the floor now).
- ``present-not-binding``: the mechanism/state exists but the
  printed numbers show it not binding now (scaled == base;
  weariness below every gate; everything available shown;
  bypass capacity or historical traces with none in the last
  100 ticks; prompt expectations with no recent refusal;
  claims all informative).
- ``never-fired``: the recorded state shows the limit has
  never engaged (deferrals sidecar absent — undefined-as-
  absent, never a measured zero — or present with no item ever
  deferred; no habit at/above bypass and no bypass traces; no
  prompt expectations; no narrative claims).
- ``untested-no-ledger``: no firing ledger exists, so
  historical binding frequency is not measured and never
  inferred. This is the cognition-admission channel's
  historical status, always: whether the scaled threshold
  binds *now* is measured exactly, how often it has bound is
  not. It is reported alongside the channel classification,
  not counted as a seventh channel.

Sections, all derived from existing state, no new state owned,
reusing the instruments that own each number so the counts
cannot drift from them:

1. Cognition admission: body weariness (friction.weariness on
   the engine needs), focus/fatigue, base activation_threshold
   from the store config, scaled threshold via
   friction.cognition_threshold (the exact function
   CalibosSubject._warrants_cognition applies), scale factor,
   binding now iff scaled > base — the same comparison
   subject.py makes (scaled == base is not binding, including
   focus exactly at the 0.35 floor and fatigue exactly at
   1 - floor).
2. Deferral weariness: the composed weariness exactly as
   agency.py / cli._deferral_weariness compose it
   (deferrals.weariness over body needs, open commitments,
   pending expectations, inbox depth, social load), with its
   three terms separately — body, load (open commitments +
   pending expectations + inbox depth over LOAD_SCALE), social
   (trailing-window contact load) — which term(s) attain the
   max (ties all named), per-bucket raw gates (labelled
   defaults when the sidecar is absent; agency.py's numbers,
   unchanged) and effective gates (``DeferralTracker.decide``
   at low urgency, defer_count 0 — a first defer — so the
   forgotten-item penalty, recorded plus currently overdue,
   and the GATE_CAP cap are in the number the classification
   uses), each with at/above vs below verdicts (equality is
   at/above), and the deferrals sidecar absent (never fired,
   open items undefined-as-absent) vs present counts, through
   agency.py's deferral reader. Raw gate numbers agree with
   ``mind agency`` on the same state; the classification is
   against the effective gate, never the raw one — a raw-gate
   verdict would claim binding when ``decide`` refuses the
   deferral (forgotten/overdue penalty) and miss binding
   above a capped raw gate. Release coherence is checked
   whole: settle() (and bucket removal) retains the released
   item in the items map, closed is terminal, and exactly one
   release row exists per released item, so a row naming an
   unknown or non-released item, a released item with no row,
   or duplicate rows are writer-impossible and fail loud,
   never print self-contradicting counts.
3. Attention allocation: view limit, pinned, ranked room,
   records total/available, view size and share, through
   access.py's access_report (the CLI passes the live view's
   size, exactly as ``mind access`` measures it; otherwise the
   view is rebuilt from the snapshot, access.py's documented
   measure). A supplied live view size must be possible:
   at least the pinned count the view always shows, at most
   the available count and the view limit — anything else is
   malformed, never a classification from impossible numbers.
   The availability journal's presence/absence is named in
   the printed line (``mind access`` does the same), so an
   archived-excluded count is never a quiet zero. Near-miss
   streaks are not duplicated here — that replay belongs to
   ``mind attention``. Numbers agree with ``mind access``.
4. Deliberation bypass: formed habits and at/above-bypass
   count (learning.py's validator), bypass traces total
   retained + in the last 100 ticks (personality_report.py's
   reader; the sidecar keeps only the last COUNTERFACTUAL_CAP
   traces, so the total is recorded traces, not a lifetime
   count). Numbers agree with ``mind personality`` / ``mind
   agency``.
5. Prompt revision: prompt-expectation outcomes
   refused-stale-view vs let-pass/deferred/lapsed/answered
   (agency.py's counter, whole-writer-shape validated),
   plus refused-stale-view in the last 100 ticks by
   resolved_tick. Numbers agree with ``mind agency``.
6. Claim floor: narrative claims total / at-floor /
   informative (learning.py's validator, motivation.py's
   at-floor rule). Numbers agree with ``mind personality``.
   Claim text is never carried or rendered.

Summary: counts of the six channels by classification,
explicitly not a friction score.

Gap lines, always printed including a fresh store: no
cognition-threshold firing ledger exists (historical binding
frequency untested-no-ledger, never inferred); no recovery
curve is measured (the weariness trajectory is not recorded);
no latency/compute cost is measured; narrated burden in
thought text is not compared against functional cost (private
text is never read or rendered by this report); efficiency is
not a defect and no dysfunction is manufactured.

Fail-loud discipline (same contract as agency / idiosyncrasy;
regression genome: silent defaults, silent zero on missing
sections):

- Malformed payload/sidecar — missing sections (config,
  engine tick/needs/habits/narrative, workspace/records,
  continuity commitments/expectations), wrong types,
  bool-as-number, non-finite or absurd-integer values anywhere
  in the payload tree including unread extra fields (agency.py's
  whole-tree check, with its commitment due_tick exemption),
  duplicate JSON keys (CLI payload parse; the deferrals,
  counterfactual, and availability readers' strict parses),
  future ticks where the writers forbid them (records, habits,
  claims, commitments, expectations, deferral items/history,
  bypass traces) — raises ValueError before any report line;
  the CLI pre-validates the raw payload (mode=ro) and every
  file input BEFORE constructing the subject, so loader
  defaults never print as measured zeros and the CLI prints
  zero stdout. Record shape validation is resets.py's
  load-boundary-aligned check plus learning.py's record
  validator, so the snapshot view rebuild and the subject
  construction cannot leak TypeError on a malformed record.
- The base activation_threshold is the store config's, in the
  EndogenousConfig writer domain [0.4, 2]; a missing config or
  threshold is malformed, never defaulted to 0.8. Needs are
  validated as agency.py validates them (all 13 present,
  finite numeric, bool rejected, no range imposed beyond
  that — friction.weariness clamps its own result).
- Fresh/absent/present-empty are defined and nothing is
  minted: an absent deferrals sidecar is never-fired with
  open items undefined-as-absent (distinct from a present
  sidecar's measured counts, including present-but-never-
  deferred); an absent counterfactual sidecar is named
  absent, distinct from present-empty; a view share over zero
  records is undefined, never a quiet zero. Absence is
  genuine absence only (no file, or a dangling symlink to
  one): a present-but-unreadable input — a symlink loop
  (ELOOP) on the deferrals/counterfactual sidecar, the
  availability journal, or the inbox — raises ValueError,
  never reads as absent/empty (``Path.exists()`` is False
  for a loop exactly as for a dangling symlink, which is
  the silent default this avoids; the tracker contract).
  A present non-regular file where a sidecar/journal is
  expected (FIFO, socket, device, directory), or a present
  non-directory at the inbox path, likewise raises
  ValueError before any read — a FIFO read would block
  forever instead of failing loud. Derived values are held
  to the same finiteness contract as inputs: finite extreme
  needs can overflow the scaled threshold/scale factor to
  infinity, and a non-finite derived value is malformed,
  never a printed number.
- Printed precision supports the printed verdicts (the
  defer-eligibility line's discipline): decimals widen past
  the fixed form whenever rounding would print equality
  beside a strict verdict — base == scaled beside
  binding-now, weariness equal to a raw/effective gate
  beside below-gate, or weariness terms printing tied at
  the max while only some are named max terms. Away from a
  boundary the fixed form stands.
- Private text (thought/record text, claim propositions,
  commitment descriptions, expectation propositions, deferral
  item text) is never rendered and never carried in the
  report dict.
- Read-only: the payload content and every sidecar are
  byte-identical after the command (subject construction's
  payload-row rewrite is the known CLI-construction genome
  item, scoped to payload content), no file is created or
  modified, no ``.tmp`` shadow. This module owns no sidecar.
- Dream isolation: dream ticks freeze tick, body/needs, and
  conduct, and never call the deferral, bypass, expectation,
  or claim writers, so cognition admission, deferral
  weariness (body/load/social terms — dream records are never
  answered:/social contact), deliberation bypass, prompt
  revision, and claim floor are unchanged across a dream
  tick. The one channel a dream legitimately moves is
  attention allocation: a dream may add interoception/memory/
  dream-derived records at the frozen tick, moving records
  total, view size, and view share.
- Determinism: identical store + sidecars + inbox ->
  byte-identical text (buckets sorted, floats in fixed form,
  no clock). Rendered bucket names are quoted and escaped
  injectively (learning.py ``_one_line``).

It is an audit surface, not a claim: a binding limit shows a
documented cost actually constraining allocation, admission,
or revision at this tick; it is not evidence of felt burden,
and the gap lines say what remains unmeasured every time.
"""
from __future__ import annotations

import math
import stat
from pathlib import Path

from . import friction
from .access import AUTHORED_GENERATOR, access_report
from .agency import (
    _deferral,
    _inbox_depth,
    _prompt_expectations,
    _reject_non_finite_tree,
    _validate_needs,
)
from .consolidate import ConsolidationError, excluded_ids
from .counterfactual import COUNTERFACTUAL_CAP
from .deferrals import (
    GATE_CAP,
    LOAD_SCALE,
    SOCIAL_LOAD_BASELINE,
    SOCIAL_LOAD_SCALE,
    SOCIAL_LOAD_WINDOW,
    DeferralTracker,
    social_contact_count,
    social_load,
    weariness as composed_weariness,
)
from .inbox_expectations import ID_PREFIX as PROMPT_EXPECTATION_PREFIX
from .learning import (
    BYPASS_THRESHOLD,
    _formed_habits,
    _is_int,
    _is_number,
    _narrative_claims,
    _one_line,
    _require_map,
    _safe_repr,
    _validate_records,
)
from .personality_report import _read_bypass_traces
from .prospection import _commitment_counts
from .resets import _validate_availability
from .resets import _validate_records as _validate_record_shapes
from .workspace import MAX_PINNED, VIEW_LIMIT

# Bypass / refused-stale-view recency window: the last N ticks,
# (tick - WINDOW, tick] — the agency/personality window shape.
WINDOW = 100

CLASSIFICATIONS = ("binding-now", "present-not-binding",
                   "never-fired", "untested-no-ledger")

# Channel units for the summary count, in report order.
CHANNELS = ("cognition_admission", "deferral_weariness",
            "attention_allocation", "deliberation_bypass",
            "prompt_revision", "claim_floor")

# EndogenousConfig writer domain for activation_threshold
# (jelly_psiduck.endogenous.EndogenousConfig.__post_init__).
_THRESHOLD_MIN = 0.4
_THRESHOLD_MAX = 2.0


def _path_present(path, label: str, *,
                  directory: bool = False) -> bool:
    """True when ``path`` stat()s as the expected kind (a
    regular file, or a directory when ``directory`` — the
    inbox); False only for genuine absence (no file, missing
    parent, or a dangling symlink to a missing file — the
    defined absent state). A present-but-unreadable path —
    symlink loop (ELOOP), permission error, non-directory
    parent — raises ValueError: ``Path.exists()`` is False
    for a loop exactly as for a dangling symlink, and reading
    a loop as absent would print never-fired/empty over an
    unreadable input (the DeferralTracker contract). A
    present path of the wrong kind — a FIFO/socket/device/
    directory where a sidecar or journal file is expected,
    or a non-directory at the inbox path — also raises
    ValueError before any read: opening a FIFO would block
    forever instead of failing loud."""
    if path is None:
        return False
    path = Path(path)
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise ValueError(
            f"malformed {label} at {path}: present but "
            f"unreadable ({type(exc).__name__}) — never read "
            f"as absent") from exc
    if directory:
        if not stat.S_ISDIR(mode):
            raise ValueError(
                f"malformed {label} at {path}: present but "
                f"not a directory — never read as empty")
    elif not stat.S_ISREG(mode):
        raise ValueError(
            f"malformed {label} at {path}: present but not a "
            f"regular file — never read as absent")
    return True


def _validate_release_coherence(deferrals_path) -> None:
    """Exactly one release row per released item, every row
    naming a released item.

    settle() retains the released item in the items map and
    closed is terminal (a closed item cannot be settled or
    re-deferred), and bucket removal likewise retains the
    item it releases; each appends exactly one release row.
    So a row naming an unknown item, a row naming a
    non-released item, a released item with no row, and
    duplicate rows are all writer-impossible — each would
    print release/by-status counts contradicting each other.
    The sidecar has already passed agency/prospection
    validation, so the tracker read here cannot leak a
    non-ValueError on shape; OSError (the file changed under
    us) is still this report's ValueError contract."""
    try:
        tracker = DeferralTracker(deferrals_path)
    except OSError as exc:
        raise ValueError(
            f"malformed deferrals sidecar at {deferrals_path}: "
            f"present but unreadable "
            f"({type(exc).__name__})") from exc
    items = tracker.data["items"]
    released = {pid for pid, item in items.items()
                if item["status"] == "released"}
    row_ids = [row["prompt_id"]
               for row in tracker.data["releases"]]
    try:
        unique_row_ids = set(row_ids)
    except TypeError as exc:
        raise ValueError(
            "malformed deferrals sidecar: release row "
            "prompt_id is not a usable identifier") from exc
    if len(unique_row_ids) != len(row_ids):
        raise ValueError(
            "malformed deferrals sidecar: duplicate release "
            "rows for one item — settle() appends exactly one "
            "row and closed is terminal, so no writer produces "
            "this")
    if unique_row_ids != released:
        raise ValueError(
            "malformed deferrals sidecar: release rows name "
            f"{sorted(map(repr, unique_row_ids))} but released "
            f"items are {sorted(map(repr, released))} — "
            "settle() retains the released item and appends "
            "exactly one row per released item, so no writer "
            "produces this")


def _effective_gates(deferrals_path, buckets, composed: float,
                     tick: int) -> list:
    """Per-bucket effective gate + first-defer verdict, aligned
    with agency.py's raw-gate ``buckets`` list.

    The effective gate is the gate the deferral machinery
    actually applies: ``DeferralTracker.decide`` at low
    urgency and defer_count 0 (a first low-urgency defer —
    what an inbox prompt faces), i.e. min(GATE_CAP, raw gate
    + escalation + forgotten penalty), the penalty counting
    recorded forgotten items plus deferred items already
    past their revisit tick. With no sidecar path the
    labelled default buckets carry no forgotten items, so
    the effective gate is the capped raw gate. The raw
    buckets themselves are agency.py's, untouched, so raw
    numbers still agree with ``mind agency``."""
    if deferrals_path is None:
        return [{
            "name": bucket["name"],
            "effective_gate": min(GATE_CAP, bucket["gate"]),
            "at_or_above_effective_gate":
                composed >= min(GATE_CAP, bucket["gate"]),
        } for bucket in buckets]
    try:
        tracker = DeferralTracker(deferrals_path)
    except OSError as exc:
        raise ValueError(
            f"malformed deferrals sidecar at {deferrals_path}: "
            f"present but unreadable "
            f"({type(exc).__name__})") from exc
    effective = []
    for bucket in buckets:
        allowed, _reason, gate = tracker.decide(
            bucket_name=bucket["name"], urgency="low",
            weariness_value=composed, defer_count=0,
            now_tick=tick)
        effective.append({
            "name": bucket["name"],
            "effective_gate": gate,
            "at_or_above_effective_gate": allowed,
        })
    return effective


def _validated(state) -> dict:
    """Every section/entry the report reads, validated before
    any counting. Shared by ``friction_report`` (inspect
    snapshot) and ``validate_raw_payload`` (raw persisted
    payload, before subject construction), so the two cannot
    disagree about what is malformed."""
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    # Non-finite / absurd-integer values anywhere in the tree,
    # even in a field this report does not read, are malformed
    # (agency pattern, with its commitment due_tick exemption).
    _reject_non_finite_tree(state, "store")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")
    config = _require_map(state, "config")
    base = config.get("activation_threshold")
    if (not _is_number(base)
            or not _THRESHOLD_MIN <= float(base) <= _THRESHOLD_MAX):
        raise ValueError(
            f"malformed store: config/activation_threshold "
            f"{_safe_repr(base)} is not a finite number in "
            f"[{_THRESHOLD_MIN}, {_THRESHOLD_MAX}] — the "
            f"EndogenousConfig writer domain; a missing "
            f"threshold is corruption, never a defaulted 0.8")
    needs = _validate_needs(_require_map(state, "engine", "needs"))
    habits = _require_map(state, "engine", "habits")
    narrative = _require_map(state, "engine", "narrative")
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    commitments_map = _require_map(state, "continuity", "commitments")
    expectations_map = _require_map(state, "continuity", "expectations")

    # Record shape (load-boundary aligned, resets.py) plus
    # learning.py's ids/ticks/stamp/links, plus the source type
    # the social-load term reads (agency.py's check): a
    # wrong-typed source would silently miscount contact
    # events, and resets.py already requires a non-empty
    # string source, so this is belt-and-braces ordering.
    _validate_record_shapes(state)
    _validate_records(records, tick)
    for record in records:
        source = record.get("source")
        if source is not None and not isinstance(source, str):
            raise ValueError(
                f"malformed store: record {record['id']!r} has a "
                f"non-string 'source' (got {_safe_repr(source)})")

    formed = _formed_habits(habits, tick)
    # Claim rows carry proposition text; only the counts leave
    # this function, so the text cannot leak into the report.
    claim_rows = _narrative_claims(narrative, tick)
    commitments = _commitment_counts(commitments_map, tick)
    prompt_expectations = _prompt_expectations(expectations_map, tick)
    return {
        "tick": tick,
        "base_threshold": float(base),
        "needs": needs,
        "records": records,
        "formed": formed,
        "claims_total": len(claim_rows),
        "claims_at_floor": sum(
            1 for row in claim_rows if row["at_floor"]),
        "open_commitments": commitments["open"],
        "expectations_map": expectations_map,
        "prompt_expectations": prompt_expectations,
    }


def validate_raw_payload(payload, *, deferrals_path=None,
                         counterfactual_path=None, inbox_path=None,
                         availability_path=None) -> int:
    """Raise ValueError on any malformed friction input in the
    raw persisted payload or the file inputs; else return the
    validated tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (agency/idiosyncrasy pattern): the engine
    loader silently rebuilds missing/falsy sections as empty
    and defaults missing fields, which would print measured
    numbers over corrupted state, and view() reads the
    availability journal through consolidate.excluded_ids
    (ConsolidationError leak, resets precedent). Running the
    full report here (snapshot view rebuild, discarded)
    validates every input the CLI report will read, scoped to
    this command. Read-only; builds no output, mints nothing.
    """
    rep = friction_report(
        payload, deferrals_path=deferrals_path,
        counterfactual_path=counterfactual_path,
        inbox_path=inbox_path, availability_path=availability_path)
    return rep["tick"]


def friction_report(state: dict, *, deferrals_path=None,
                    counterfactual_path=None, inbox_path=None,
                    availability_path=None,
                    view_size: int | None = None) -> dict:
    """The constraint-cost audit from one inspect() snapshot
    plus the deferrals and counterfactual sidecar paths, the
    inbox directory, and the archive availability journal.

    Pure read: every input validates before the report dict is
    built, so a malformed store or sidecar raises ValueError
    before any report line. Nothing is written; a fresh store
    reports defined empty state without minting anything.
    ``view_size`` is the live view's size when the caller has
    it (the CLI does, exactly as ``mind access``); otherwise
    access.py rebuilds the view from the snapshot.

    Undefined values are None, never quiet zeros: deferral
    open/total counts when the sidecar is absent
    (never-fired / undefined-as-absent), and the view share
    over zero records. Private text is not carried in the
    dict.
    """
    v = _validated(state)
    tick = v["tick"]
    needs = v["needs"]
    records = v["records"]

    # -- 1. Cognition admission ----------------------------------
    focus = needs["focus"]
    fatigue = needs["fatigue"]
    body_weariness = friction.weariness(needs)
    base = v["base_threshold"]
    scaled = friction.cognition_threshold(base, needs)
    scale_factor = scaled / base
    # Derived values carry the inputs' finiteness contract:
    # finite extreme needs (focus -1e308) overflow the scaled
    # threshold and scale factor to infinity, and inf is not
    # a measured number to print or classify from.
    for label, value in (("body weariness", body_weariness),
                         ("scaled threshold", scaled),
                         ("scale factor", scale_factor)):
        if not math.isfinite(value):
            raise ValueError(
                f"malformed store: derived {label} is "
                f"non-finite from finite needs — never "
                f"printed as a measured number")
    binding = scaled > base
    cognition = {
        "focus": focus,
        "fatigue": fatigue,
        "focus_floor": friction.FOCUS_FLOOR,
        "fatigue_ceiling": 1.0 - friction.FOCUS_FLOOR,
        "body_weariness": body_weariness,
        "base_threshold": base,
        "scaled_threshold": scaled,
        "scale_factor": scale_factor,
        "binding_now": binding,
        # No firing ledger exists for this threshold, ever:
        # historical binding frequency is untested, not zero.
        "historical_binding": "untested-no-ledger",
        "classification": ("binding-now" if binding
                           else "present-not-binding"),
    }

    # -- 2. Deferral weariness -----------------------------------
    _path_present(inbox_path, "inbox", directory=True)
    inbox_depth = _inbox_depth(inbox_path)
    open_commitments = v["open_commitments"]
    pending_expectations = sum(
        1 for item in v["expectations_map"].values()
        if item["status"] == "pending")
    load_count = (open_commitments + pending_expectations
                  + inbox_depth)
    load_term = min(1.0, load_count / LOAD_SCALE)
    contact_count = social_contact_count(records, tick)
    social_term = social_load(records, tick)
    composed = composed_weariness(
        needs, open_commitments, pending_expectations,
        inbox_depth, social=social_term)
    terms = {"body": body_weariness, "load": load_term,
             "social": social_term}
    # The composed value is deferrals.weariness itself (the
    # agency composition); it must be the max of the printed
    # terms, or a term definition has forked — malformed-report
    # territory, never a number to print.
    if composed != max(terms.values()):
        raise ValueError(
            "malformed store: composed weariness disagrees with "
            "its printed terms")
    max_terms = [name for name in ("body", "load", "social")
                 if terms[name] == composed]
    _path_present(deferrals_path, "deferrals sidecar")
    deferral = _deferral(deferrals_path, tick, composed,
                         inbox_depth)
    if deferral["weariness"] != composed:
        raise ValueError(
            "malformed store: deferral weariness disagrees with "
            "the composed weariness")
    if deferral["present"]:
        # Whole release coherence (subsumes the zero-items
        # case): one row per released item, every row naming
        # a released item — never self-contradicting counts
        # beside a never-fired/binding verdict.
        _validate_release_coherence(deferrals_path)
    # Same derived-finiteness contract for the weariness
    # channel: composed/terms/gates printed and classified
    # from must be finite numbers.
    derived = [("composed weariness", composed)]
    derived += [(f"{name} weariness term", value)
                for name, value in terms.items()]
    derived += [(f"bucket {bucket['name']!r} gate",
                 bucket["gate"])
                for bucket in deferral["buckets"]]
    for label, value in derived:
        if not math.isfinite(value):
            raise ValueError(
                f"malformed store: derived {label} is "
                f"non-finite — never printed as a measured "
                f"number")
    effective_gates = _effective_gates(
        deferrals_path, deferral["buckets"], composed, tick)
    for bucket in effective_gates:
        if not math.isfinite(bucket["effective_gate"]):
            raise ValueError(
                "malformed store: derived effective gate for "
                f"bucket {bucket['name']!r} is non-finite — "
                "never printed as a measured number")
    if not deferral["present"] or deferral["total_items"] == 0:
        # Absent, or present with no item ever deferred (items
        # are retained after closing, so total 0 means no
        # deferral ever fired): never-fired, whatever the gate
        # verdicts say about a hypothetical deferral now.
        deferral_classification = "never-fired"
    elif any(bucket["at_or_above_effective_gate"]
             for bucket in effective_gates):
        # Binding is the effective gate decide() applies to a
        # first low-urgency defer, not the raw bucket gate:
        # the raw verdict claims binding when the forgotten/
        # overdue penalty makes decide() refuse, and misses
        # binding above a GATE_CAP-capped raw gate.
        deferral_classification = "binding-now"
    else:
        deferral_classification = "present-not-binding"
    deferral_channel = {
        "present": deferral["present"],
        "composed_weariness": composed,
        "terms": terms,
        "max_terms": max_terms,
        "open_commitments": open_commitments,
        "pending_expectations": pending_expectations,
        "inbox_depth": inbox_depth,
        "load_count": load_count,
        "load_scale": LOAD_SCALE,
        "social_contact_count": contact_count,
        "social_window": SOCIAL_LOAD_WINDOW,
        "social_baseline": SOCIAL_LOAD_BASELINE,
        "social_scale": SOCIAL_LOAD_SCALE,
        "buckets": deferral["buckets"],
        "effective_gates": effective_gates,
        "open_items": deferral["open_items"],
        "total_items": deferral["total_items"],
        "by_status": deferral["by_status"],
        "releases": deferral["releases"],
        "decisions": deferral["decisions"],
        "classification": deferral_classification,
    }

    # -- 3. Attention allocation ---------------------------------
    availability_present = _path_present(
        availability_path, "availability journal")
    if availability_present:
        _validate_availability(Path(availability_path))
    if view_size is not None:
        if not _is_int(view_size):
            raise ValueError(
                f"malformed view size: expected an integer, "
                f"got {_safe_repr(view_size)}")
        # A live view size must be possible (access.py's own
        # arithmetic): the view always shows its pinned
        # roots, and can show at most the available records
        # and at most the view limit. Anything else prints
        # ranked-admitted outside [0, ranked room] and a
        # classification from impossible numbers.
        excluded = (excluded_ids(availability_path)
                    if availability_present else frozenset())
        unavailable_ids = {
            record["id"] for record in records
            if record.get("available_to_cognition") is False
            or record["id"] in excluded}
        available_count = len(records) - len(unavailable_ids)
        pinned_count = min(
            sum(1 for record in records
                if record["id"] not in unavailable_ids
                and record.get("generated_by")
                == AUTHORED_GENERATOR),
            MAX_PINNED)
        upper = min(available_count, VIEW_LIMIT)
        if not pinned_count <= view_size <= upper:
            raise ValueError(
                f"malformed view size: {view_size} is "
                f"impossible — a live view shows at least its "
                f"{pinned_count} pinned records and at most "
                f"min({available_count} available, view limit "
                f"{VIEW_LIMIT}) = {upper}")
    try:
        access = access_report(
            state, availability_path=availability_path,
            view_size=view_size)
    except ConsolidationError as exc:
        # Availability was validated above, so this is a race
        # (the file changed under us) — still this report's
        # contract: malformed input is ValueError, never a
        # leaked ConsolidationError.
        raise ValueError(
            f"malformed availability journal at "
            f"{availability_path}: {exc}") from exc
    if access["total"] != len(records):
        raise ValueError(
            "malformed store: access record total disagrees "
            "with the validated records")
    if view_size is not None and (
            access["available"] != available_count
            or access["pinned"] != pinned_count
            or access["view_limit"] != VIEW_LIMIT):
        raise ValueError(
            "malformed store: access availability/pinned "
            "arithmetic disagrees with the view-size bounds")
    attention = {
        "view_limit": access["view_limit"],
        "max_pinned": access["max_pinned"],
        "pinned": access["pinned"],
        "pinned_eligible": access["pinned_eligible"],
        "ranked_room": access["ranked_room"],
        "ranked_admitted": access["ranked_admitted"],
        "view_size": access["view_size"],
        "records_total": access["total"],
        "records_available": access["available"],
        "records_unavailable": access["unavailable"],
        "view_share": access["view_share"],
        "availability_file_present":
            access["availability_file_present"],
        # Binding iff eligible records are actually excluded
        # from the view by the limit/caps/dedupe — not merely
        # because unavailable records exist.
        "classification": (
            "binding-now"
            if access["available"] > access["view_size"]
            else "present-not-binding"),
    }

    # -- 4. Deliberation bypass ----------------------------------
    formed = v["formed"]
    at_or_above = sum(1 for row in formed
                      if row["at_or_above_bypass"])
    _path_present(counterfactual_path, "counterfactual sidecar")
    traces = _read_bypass_traces(counterfactual_path, tick)
    traces_present = traces is not None
    traces = traces if traces_present else []
    traces_last_100 = sum(
        1 for trace in traces
        if tick - WINDOW < trace["tick"] <= tick)
    if traces_last_100 > 0:
        bypass_classification = "binding-now"
    elif traces or at_or_above:
        # Historical traces with none recent, or bypass
        # capacity with no recorded firing: present, not
        # binding in the window.
        bypass_classification = "present-not-binding"
    else:
        bypass_classification = "never-fired"
    bypass = {
        "formed_habits": len(formed),
        "at_or_above_bypass": at_or_above,
        "bypass_threshold": BYPASS_THRESHOLD,
        "traces_present": traces_present,
        "traces_total_recorded": len(traces),
        "traces_in_last_100_ticks": traces_last_100,
        "classification": bypass_classification,
    }

    # -- 5. Prompt revision --------------------------------------
    prompt = v["prompt_expectations"]
    refused_total = prompt["by_outcome"]["refused-stale-view"]
    refused_last_100 = sum(
        1 for key, item in v["expectations_map"].items()
        if key.startswith(PROMPT_EXPECTATION_PREFIX)
        and len(key) > len(PROMPT_EXPECTATION_PREFIX)
        and item["outcome"] == "refused-stale-view"
        and item["resolved_tick"] is not None
        and tick - WINDOW < item["resolved_tick"] <= tick)
    if refused_last_100 > 0:
        prompt_classification = "binding-now"
    elif prompt["total"] > 0:
        prompt_classification = "present-not-binding"
    else:
        prompt_classification = "never-fired"
    prompt_revision = {
        "prompt_total": prompt["total"],
        "continuity_total": prompt["continuity_total"],
        "by_status": prompt["by_status"],
        "by_outcome": prompt["by_outcome"],
        "other_outcomes": prompt["other_outcomes"],
        "refused_stale_view_total": refused_total,
        "refused_stale_view_in_last_100_ticks": refused_last_100,
        "classification": prompt_classification,
    }

    # -- 6. Claim floor ------------------------------------------
    claims_total = v["claims_total"]
    claims_at_floor = v["claims_at_floor"]
    if claims_at_floor > 0:
        claim_classification = "binding-now"
    elif claims_total > 0:
        claim_classification = "present-not-binding"
    else:
        claim_classification = "never-fired"
    claim_floor = {
        "total": claims_total,
        "at_floor": claims_at_floor,
        "informative": claims_total - claims_at_floor,
        "classification": claim_classification,
    }

    channels = {
        "cognition_admission": cognition["classification"],
        "deferral_weariness": deferral_channel["classification"],
        "attention_allocation": attention["classification"],
        "deliberation_bypass": bypass["classification"],
        "prompt_revision": prompt_revision["classification"],
        "claim_floor": claim_floor["classification"],
    }
    return {
        "tick": tick,
        "cognition_admission": cognition,
        "deferral_weariness": deferral_channel,
        "attention_allocation": attention,
        "deliberation_bypass": bypass,
        "prompt_revision": prompt_revision,
        "claim_floor": claim_floor,
        "summary": {
            "channel_count": len(CHANNELS),
            "channels": channels,
            "by_classification": {
                name: sum(1 for c in channels.values()
                          if c == name)
                for name in CLASSIFICATIONS},
        },
    }


def _gap_lines() -> list:
    """The always-printed gap lines."""
    return [
        "  gaps (unmeasured, not passed):",
        "    - no cognition-threshold firing ledger exists — "
        "whether the scaled threshold binds now is measured "
        "above, but how often it has bound historically is "
        "untested-no-ledger, never inferred from the current "
        "value",
        "    - no recovery curve is measured — the weariness "
        "trajectory is not recorded, so how fast weariness "
        "falls after binding (or whether it does) has no "
        "instrument here",
        "    - no latency/compute cost is measured — nothing "
        "here times cognition, retrieval, or rendering",
        "    - narrated burden in thought text is not compared "
        "against functional cost — private text is never read "
        "or rendered by this report, so a narrated burden with "
        "no binding limit (or the reverse) is not detected "
        "here",
        "    - efficiency is not a defect and no dysfunction "
        "is manufactured — a present-not-binding or never-fired "
        "limit is a finding about the limit, not a reason to "
        "install cost as theater",
    ]


def _printed(value: float, decimals: int) -> float:
    return float(f"{value:.{decimals}f}")


def _order_preserved(a: float, b: float, decimals_a: int,
                     decimals_b: int) -> bool:
    """The printed a/b order is the exact order (strictness
    included): printed equality only when a == b exactly, so
    no strict verdict sits beside printed equality."""
    printed_a = _printed(a, decimals_a)
    printed_b = _printed(b, decimals_b)
    return ((a < b) == (printed_a < printed_b)
            and (a > b) == (printed_a > printed_b))


def _cognition_decimals(cog: dict) -> int:
    """Decimals for focus/fatigue/base/scaled/scale: 4, widened
    until rounding cannot contradict a verdict (scaled ==
    base printed beside binding-now, scale factor 1.0000
    beside binding, focus/fatigue printing onto the floor/
    ceiling they sit strictly beside)."""
    decimals = 4
    while decimals < 25 and not (
            _order_preserved(cog["scaled_threshold"],
                             cog["base_threshold"],
                             decimals, decimals)
            and _order_preserved(cog["scale_factor"], 1.0,
                                 decimals, decimals)
            and _order_preserved(cog["focus"],
                                 cog["focus_floor"], decimals, 2)
            and _order_preserved(cog["fatigue"],
                                 cog["fatigue_ceiling"],
                                 decimals, 2)):
        decimals += 1
    return decimals


def _weariness_decimals(deferral: dict) -> int:
    """Decimals for composed weariness + its terms (gates print
    two decimals coarser): 4, widened until the printed
    composed value orders correctly against every raw and
    effective gate and every term orders correctly against
    the composed value — so a below-gate verdict never sits
    beside printed equality with the gate, and the printed
    max-term tie is exactly the named max term(s)."""
    composed = deferral["composed_weariness"]
    gates = [bucket["gate"] for bucket in deferral["buckets"]]
    gates += [bucket["effective_gate"]
              for bucket in deferral["effective_gates"]]
    decimals = 4
    while decimals < 25 and not (
            all(_order_preserved(composed, gate, decimals,
                                 max(2, decimals - 2))
                for gate in gates)
            and all(_order_preserved(term, composed,
                                     decimals, decimals)
                    for term in deferral["terms"].values())):
        decimals += 1
    return decimals


def format_friction_report(rep: dict) -> str:
    """The report as deterministic text: identical store +
    sidecars + inbox -> byte-identical text. Bucket names are
    quoted/escaped so an embedded quote or line boundary
    cannot forge a line; private text never appears."""
    lines = [
        f"friction (tick {rep['tick']}) — read-only",
        "  scope (Article 30): documented limits should affect "
        "allocation, performance, recovery, or revision "
        "predictably; narrated burden with no functional "
        "counterpart is the diagnostic discrepancy, and "
        "manufactured dysfunction is rejected. This is a "
        "constraint-cost audit over existing state; it does "
        "not measure friction or consciousness",
        "  classification (mechanical, from the printed "
        "numbers): binding-now = the limit is in force at "
        "this tick (scaled threshold above base; weariness "
        "at/above a bucket's effective deferral gate — the "
        "gate a first low-urgency defer faces, raw gate plus "
        "forgotten-item penalty capped at "
        f"{GATE_CAP:.2f} — after deferral has fired; "
        "available records excluded from the view; bypass "
        "traces or refused-stale-view outcomes in the last "
        f"{WINDOW} ticks; claims at the floor now); "
        "present-not-binding = the mechanism/state exists but "
        "is not binding now; never-fired = the recorded state "
        "shows the limit has never engaged; "
        "untested-no-ledger = no firing ledger exists, so "
        "historical binding frequency is not measured (the "
        "cognition channel's historical status, always)",
        "  channels:",
    ]

    cog = rep["cognition_admission"]
    deferral = rep["deferral_weariness"]
    cog_decimals = _cognition_decimals(cog)
    wear_decimals = _weariness_decimals(deferral)
    gate_decimals = max(2, wear_decimals - 2)
    verdict = ("binding now (scaled > base)" if cog["binding_now"]
               else "not binding now (scaled == base)")
    lines.append(
        f"    cognition admission [{cog['classification']}]: "
        f"focus {cog['focus']:.{cog_decimals}f} (floor "
        f"{cog['focus_floor']:.2f}), fatigue "
        f"{cog['fatigue']:.{cog_decimals}f} (ceiling "
        f"{cog['fatigue_ceiling']:.2f}), body weariness "
        f"{cog['body_weariness']:.{wear_decimals}f}; base "
        f"activation threshold "
        f"{cog['base_threshold']:.{cog_decimals}f}, scaled "
        f"{cog['scaled_threshold']:.{cog_decimals}f} (scale "
        f"factor {cog['scale_factor']:.{cog_decimals}f}) — "
        f"{verdict}; historical binding: "
        f"{cog['historical_binding']} (no firing ledger)")

    terms = deferral["terms"]
    max_text = ", ".join(deferral["max_terms"])
    lines.append(
        f"    deferral weariness "
        f"[{deferral['classification']}]: composed weariness "
        f"{deferral['composed_weariness']:.{wear_decimals}f} "
        f"= max(body {terms['body']:.{wear_decimals}f}, load "
        f"{terms['load']:.{wear_decimals}f}, social "
        f"{terms['social']:.{wear_decimals}f}); max term(s): "
        f"{max_text}")
    lines.append(
        f"      load term: {deferral['load_count']} open "
        f"({deferral['open_commitments']} open commitments + "
        f"{deferral['pending_expectations']} pending "
        f"expectations + {deferral['inbox_depth']} inbox "
        f"depth) over LOAD_SCALE {deferral['load_scale']}; "
        f"social term: {deferral['social_contact_count']} "
        f"contact events in the trailing "
        f"{deferral['social_window']} ticks (baseline "
        f"{deferral['social_baseline']}, scale "
        f"{deferral['social_scale']})")
    if not deferral["present"]:
        lines.append(
            "      deferrals sidecar: absent — deferral never "
            "fired / nothing minted; open items "
            "undefined-as-absent, not a measured zero")
    elif deferral["total_items"] == 0:
        lines.append(
            "      deferrals sidecar: present, but no item "
            "ever deferred (0 total items) — deferral never "
            "fired; open items 0 (measured)")
    else:
        status = deferral["by_status"]
        lines.append(
            f"      deferrals sidecar: present; "
            f"{deferral['open_items']} open items "
            f"({status['deferred']} deferred, "
            f"{status['overdue']} overdue), "
            f"{status['answered']} answered, "
            f"{status['released']} released "
            f"({deferral['total_items']} total items); "
            f"{deferral['releases']} releases, "
            f"{deferral['decisions']} bucket decisions")
    if deferral["present"] and not deferral["buckets"]:
        lines.append(
            "      no buckets — no deferral gate exists now")
    effective_by_name = {
        bucket["name"]: bucket
        for bucket in deferral["effective_gates"]}
    for bucket in deferral["buckets"]:
        gate_label = ("default gate" if bucket["default_gate"]
                      else "gate")
        gate_verdict = ("at/above gate"
                        if bucket["at_or_above_gate"]
                        else "below gate")
        effective = effective_by_name[bucket["name"]]
        effective_verdict = (
            "at/above effective gate"
            if effective["at_or_above_effective_gate"]
            else "below effective gate")
        open_text = (
            "open items undefined-as-absent"
            if bucket["open_items"] is None
            else f"{bucket['open_items']} open items")
        lines.append(
            f'      bucket "{_one_line(bucket["name"])}": '
            f"{gate_label} "
            f"{bucket['gate']:.{gate_decimals}f}, weariness "
            f"{gate_verdict} (raw gate, as mind agency "
            f"reports); effective gate "
            f"{effective['effective_gate']:.{gate_decimals}f} "
            f"(first low-urgency defer), weariness "
            f"{effective_verdict}; {open_text}")

    attention = rep["attention_allocation"]
    if attention["view_share"] is None:
        share = "share undefined — no records"
    else:
        share = f"{attention['view_share'] * 100:.1f}% of the store"
    lines.append(
        f"    attention allocation "
        f"[{attention['classification']}]: view limit "
        f"{attention['view_limit']}, pinned "
        f"{attention['pinned']} (of "
        f"{attention['pinned_eligible']} eligible, cap "
        f"{attention['max_pinned']}), ranked room "
        f"{attention['ranked_room']} "
        f"({attention['ranked_admitted']} admitted); view "
        f"shows {attention['view_size']} of "
        f"{attention['records_total']} records ({share}); "
        f"{attention['records_available']} available to "
        f"cognition, {attention['records_unavailable']} "
        f"unavailable; availability journal: "
        + ("present" if attention["availability_file_present"]
           else "absent — no availability file, so no "
                "archived-excluded count is measured (not a "
                "measured zero)"))

    bypass = rep["deliberation_bypass"]
    if not bypass["traces_present"]:
        traces_text = (
            "counterfactual bypass traces: none — no "
            "counterfactual sidecar (absent, not present-empty); "
            f"0 total recorded, 0 in last {WINDOW} ticks")
    else:
        traces_text = (
            f"counterfactual bypass traces: "
            f"{bypass['traces_total_recorded']} total recorded "
            f"(retained; the sidecar keeps only the last "
            f"{COUNTERFACTUAL_CAP} traces, so the total is "
            f"recorded traces, not a lifetime count), "
            f"{bypass['traces_in_last_100_ticks']} in last "
            f"{WINDOW} ticks")
    lines.append(
        f"    deliberation bypass "
        f"[{bypass['classification']}]: formed habits "
        f"{bypass['formed_habits']} total, "
        f"{bypass['at_or_above_bypass']} at/above bypass "
        f"threshold {bypass['bypass_threshold']:.2f}; "
        f"{traces_text}")

    prompt = rep["prompt_revision"]
    outcome = prompt["by_outcome"]
    lines.append(
        f"    prompt revision [{prompt['classification']}]: "
        f"{prompt['prompt_total']} prompt expectations (of "
        f"{prompt['continuity_total']} continuity "
        f"expectations); refused-stale-view "
        f"{prompt['refused_stale_view_total']} total, "
        f"{prompt['refused_stale_view_in_last_100_ticks']} in "
        f"last {WINDOW} ticks; let-pass {outcome['let-pass']}, "
        f"deferred {outcome['deferred']}, lapsed "
        f"{outcome['lapsed']}, answered {outcome['answered']}, "
        f"(none) {outcome['(none)']}")
    if prompt["other_outcomes"]:
        others = ", ".join(
            f'"{_one_line(name)}" {count}'
            for name, count in prompt["other_outcomes"].items())
        lines.append(
            f"      other outcomes as stored: {others}")

    claims = rep["claim_floor"]
    lines.append(
        f"    claim floor [{claims['classification']}]: "
        f"narrative claims {claims['total']} total, "
        f"{claims['at_floor']} at floor, "
        f"{claims['informative']} informative (claim text not "
        f"shown)")

    summary = rep["summary"]
    counts = summary["by_classification"]
    lines.append(
        f"  summary: {summary['channel_count']} channels — "
        + ", ".join(f"{name} {counts[name]}"
                    for name in CLASSIFICATIONS)
        + "; counts of channel classifications only, "
          "explicitly not a friction score; cognition "
          "historical binding is untested-no-ledger (no firing "
          "ledger) and is not counted as a channel")
    lines.extend(_gap_lines())
    return "\n".join(lines) + "\n"
