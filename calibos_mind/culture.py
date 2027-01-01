"""Culture report — the Article 34 (Cultural Situatedness)
local-history audit, in one read-only command (2027-01-01).

Article 34's diagnostic concern is claimed accumulated
participation leaving no trace in later interpretation. The
weaker in-vivo claim — local history shapes salience — is
supported in the live store (grown salience share R 1.000,
narrative claims updated recently, an association web, formed
habits differentiated), but the V4 discriminating test, a
comparable agent exposed to different local conventions, has not
been run and cannot be run unilaterally (a live twin is
Jay-gated). This module builds only the audit surface: a
read-only report over existing state making the local-history
trace — and its thin spots (default-only local categories,
identical-template partners, stale learned preferences, zero
social anchors) — checkable in one command. It installs no
cultural identity, stereotype profile, performed belonging, or
invented local custom as theater, and it does not measure
culture, situatedness, belonging, or consciousness; it says so
every time. The frozen engine and the cartridge are untouched,
and it owns no sidecar or state of its own.

Scope (V4): the article applies only where situatedness or
accumulated participation is part of the represented capacity.

Channels, each mechanically classified from the printed numbers,
summary counts by class, explicitly not a culture or
situatedness score:

1. Local category vocabulary: deferral buckets from the
   deferrals sidecar — total count, seeded-default count (the
   two known defaults, ``work`` / ``personal``), non-default
   count (added or renamed by the inhabitant), distinct gate
   values (count and exact values), total open items
   (deferred/overdue, prospection.py's definition). Bucket
   names beyond the two known defaults are never rendered or
   carried, count only. Classification: ``default-only`` (only
   seeded defaults present), ``extended`` (>= 1 non-default),
   ``none`` (0 buckets in a present sidecar, named), ``absent``
   (sidecar absent, named, counts undefined-as-absent, never a
   measured zero and never the tracker's seeded defaults
   presented as measured state). This measures whether
   self-chosen local categories exist at all; it does not claim
   a category is a cultural convention.
2. Interpretive history: narrative claims (learning.py's
   validator, at-floor via motivation.is_at_floor through it) —
   total, at-floor count, distinct confidences (count and exact
   values), updated_tick min/max and ticks since the most
   recent update. Claim text is never rendered or carried.
   Classification: ``active`` (most recent update within the
   last 100 ticks, ticks-since <= 100), ``stale`` (> 100),
   ``none`` (0 claims, named; min/max/since undefined).
3. Association web: associations total and maximum strength
   (environment.py's whole-writer-shape validator; undefined
   named at 0, never a quiet zero), distinct strengths (count
   and exact values). Endpoint text is never rendered or
   carried. Classification: ``present`` (> 0),
   ``absent-measured`` (0 in a present section).
4. Partner/context differentiation: relationship count and
   distinct familiarity values (exact, large-int safe —
   idiosyncrasy.py's canonical distinct values, never
   ``float()``-converted, so 2**60 and 2**60 + 1 stay distinct
   while 1 and 1.0 collapse by equality), classified by
   idiosyncrasy.py's mechanical rule (``identical-template`` /
   ``differentiated`` / ``single`` / ``none``), plus the
   social-anchor people count (social_anchors.py's report),
   printed as measured or absent-named per its sidecar state.
   Names are never rendered or carried.
5. Preference recency: learned vs authored preference counts
   (learning.py's whole-writer-shape validator), most recent
   learned updated_tick and ticks since. Preference text is
   never rendered or carried. Classification: ``recent``
   (ticks-since <= 100), ``stale`` (> 100), ``no-learned``
   (0 learned, named; most-recent/since undefined).

Gap lines, always printed including a fresh store: no
comparable agent exposed to different local conventions has
been run (the V4 discriminating test; a live twin is
Jay-gated); no ambiguous-situation probe without explicit
reminders has been run; norm judgments / expectations /
strategies in ambiguous situations are unmeasured; generic
cultural description by the renderer vs local-history-shaped
interpretation is indistinguishable in these counts;
differentiation must not be read as stereotype and no one
profile is normative; no belonging/identity/culture claim is
made.

Fail-loud discipline (same contract as humor / opacity /
vulnerability; regression genome: silent defaults, silent zero
on missing sections):

- Malformed inputs — missing config / engine tick / workspace
  records / engine needs / habits / narrative / preferences /
  relationships / associations sections, wrong types,
  bool-as-number, non-finite or absurd-integer values anywhere
  in the store tree including unread extra fields (agency.py's
  whole-tree check with its commitment due_tick exemption),
  duplicate JSON keys in the payload (CLI parse) or in either
  sidecar, future ticks (records, claim/preference
  updated_tick, relationship last_contact_tick, association
  last_used_tick, deferral deferred/history/release/decision
  ticks, anchor contact/depth-history/seed/milestone ticks),
  non-string keys anywhere in the store tree, cyclic
  (self-referential) structures anywhere in the store tree —
  raise ValueError before any report line; the CLI
  pre-validates the raw payload (mode=ro) BEFORE constructing
  the subject, so loader defaults never print as measured
  zeros and the CLI prints zero stdout. The
  persisted payload additionally carries the writer sections
  no channel reads, required present with writer types
  (vulnerability.py's ``_validate_writer_sections``).
- Sidecars are validated raw before any loader that silently
  defaults: the deferrals sidecar through prospection.py's
  exact-shape reader (``_read_deferrals``) before
  DeferralTracker — whose constructor would otherwise present
  the seeded work/personal defaults for an absent file — and
  the social-anchors sidecar through a strict parse (duplicate
  keys, non-finite/absurd tree) plus exact top-level sections
  before SocialAnchorsTracker — whose constructor loads
  file-level malformation as an empty ledger. Counts from the
  raw read and the owning tracker/report must agree, or the
  report refuses. Within a present anchors sidecar, anchor
  records are held to social_anchors.py's owning validator,
  which tolerates legacy missing fields (kind/affinity/note/…)
  and drops unknown extra keys: that is writer-accepted state,
  not corruption, so it is not re-rejected here; a non-finite
  value in an extra field still fails the strict tree check.
- Absent is named, never a measured zero: an absent deferrals
  sidecar is ``absent`` with undefined counts (distinct from a
  present sidecar's ``none`` / ``default-only`` / ``extended``),
  an absent social-anchors sidecar prints people undefined-as-
  absent (distinct from a present sidecar's measured 0), no
  claims is ``none``, no learned preferences is ``no-learned``,
  and association max strength at 0 associations is undefined-
  as-absent. A missing narrative/preferences/relationships/
  associations *section* is corruption, not absence: the
  writer always writes them.
- Private text is never rendered or carried in the report
  dict, including in error messages: bucket names beyond the
  two known defaults, claim propositions/keys, preference
  keys/targets, association endpoints, relationship keys/names,
  anchor ids/names/notes are withheld (section and type named,
  values not); reused validators that quote offending values
  are re-raised sanitized with no chained traceback carrying
  the quoted text. The only strings rendered are fixed channel
  and class names and the two known default bucket names.
- Read-only: payload content and both sidecars are
  byte-identical after the command (subject construction's
  payload-row rewrite is the known CLI-construction genome
  item, scoped to payload content), no file is created or
  modified, no ``.tmp`` shadow, nothing minted on a fresh
  store. This module owns no sidecar.
- Dream isolation: dream ticks freeze tick/body/conduct and
  never call the narrative, preference, relationship,
  association, deferral, or social-anchor writers, and no
  channel reads records, so the whole report is byte-identical
  across a dream tick.
- Determinism: identical store + sidecars -> byte-identical
  text (channel and class order fixed; distinct-value
  representatives canonical, never insertion-chosen; no clock).

It is a trace audit, not a claim: a non-default bucket shows a
self-chosen local category exists, not that a convention is
shared; local conventions in conversation (cairns, rituals,
callbacks) stay conduct, not a mechanism claim.
"""
from __future__ import annotations

from pathlib import Path

from .agency import _reject_non_finite_tree, _validate_needs
from .deferrals import DEFAULT_GATES, DeferralTracker
from .environment import _associations
from .friction_report import _path_present
from .idiosyncrasy import _canonical_distinct_values
from .idiosyncrasy import _classify as _differentiation_classify
from .learning import _formed_habits, _is_int, _narrative_claims
from .learning import _preference_counts, _require_map
from .learning import _validate_records
from .pathdependence import _validate_relationship_keys
from .prospection import OPEN_DEFERRAL_STATUSES
from .prospection import _read_deferrals, _read_sidecar_json
from .relationships import relationships_report
from .resets import _validate_records as _validate_record_shapes
from .social_anchors import SocialAnchorsTracker
from .social_anchors import social_anchors_report
from .vulnerability import (
    _sanitized_validation,
    _validate_writer_sections,
)

# Recency window for the claim and preference channels, in
# ticks: ticks-since <= WINDOW is active/recent, > WINDOW is
# stale. The boundary is exact and stated in the report.
WINDOW = 100

# The two seeded deferral buckets (deferrals.py DEFAULT_GATES).
# Only these names may render; any other bucket name is counted,
# never shown.
SEEDED_DEFAULTS = tuple(sorted(DEFAULT_GATES))

CATEGORY_CLASSIFICATIONS = ("default-only", "extended", "none",
                            "absent")
CLAIM_CLASSIFICATIONS = ("active", "stale", "none")
ASSOCIATION_CLASSIFICATIONS = ("present", "absent-measured")
PARTNER_CLASSIFICATIONS = ("identical-template", "differentiated",
                           "single", "none")
PREFERENCE_CLASSIFICATIONS = ("recent", "stale", "no-learned")


def _sanitized_sidecar(label, path, read, *args):
    """Run an owning sidecar reader/validator, re-raising any
    ValueError/OSError with offending values withheld.

    The reused readers quote bucket/item/person names and
    duplicate-key names in their messages; a non-default bucket
    name or an anchor name is private text that must never
    reach the terminal. The validation is the owning reader's,
    unchanged; only the message is this report's, naming the
    sidecar that failed, with no chained traceback."""
    try:
        return read(*args)
    except (ValueError, OSError) as exc:
        error_type = type(exc).__name__
    # Raised outside the except block: the new exception carries
    # no __context__ chain back to the reader's message, which
    # can quote private names.
    raise ValueError(
        f"malformed {label} sidecar at {path}: validation "
        f"failed (owning reader contract; offending values "
        f"withheld so private text never reaches the "
        f"terminal; {error_type})")


def _sanitized_store(label, validate, *args):
    """vulnerability.py's sanitized validation, re-raised with
    no exception chain at all.

    ``_sanitized_validation`` raises ``from None``, which
    suppresses the traceback display but leaves the original
    exception — whose message can quote private text — on
    ``__context__``. Capturing its (already sanitized) message
    and raising outside the except block drops that chain, so
    private text is carried nowhere in the error object."""
    try:
        return _sanitized_validation(label, validate, *args)
    except ValueError as exc:
        message = str(exc)
    raise ValueError(message)


def _read_categories(path, tick: int) -> dict:
    """The local-category channel from the deferrals sidecar.

    Absent (no path, genuine absence, dangling symlink):
    classification ``absent``, every count None — undefined-as-
    absent, never a measured zero and never DeferralTracker's
    seeded defaults presented as measured state (the tracker is
    not constructed on this path). Present: prospection.py's
    exact-shape reader validates first (duplicate keys,
    non-finite/absurd tree, exact writer shapes, future ticks),
    then the tracker supplies bucket gates; the two reads must
    agree on bucket/open/total counts. Bucket names beyond the
    seeded defaults are counted, never carried."""
    absent = {
        "present": False,
        "total": None,
        "seeded_default": None,
        "non_default": None,
        "distinct_gate_count": None,
        "gate_values": None,
        "open_items": None,
        "classification": "absent",
    }
    if path is None or not _path_present(path, "deferrals sidecar"):
        return absent
    path = Path(path)
    base = _sanitized_sidecar(
        "deferrals", path, _read_deferrals, path, tick)
    if not base["present"]:
        # Present a moment ago, gone at the strict read: a race,
        # never the defined absent state.
        raise ValueError(
            f"malformed deferrals sidecar at {path}: present but "
            f"unreadable — never read as absent")
    tracker = _sanitized_sidecar(
        "deferrals", path, DeferralTracker, path)
    buckets = tracker.data["buckets"]
    open_items = sum(
        1 for item in tracker.data["items"].values()
        if item["status"] in OPEN_DEFERRAL_STATUSES)
    if (base["buckets"] != len(buckets)
            or base["total_items"] != len(tracker.data["items"])
            or base["open_items"] != open_items):
        raise ValueError(
            f"malformed deferrals sidecar at {path}: strict read "
            f"and tracker counts disagree")
    if any(name != name.strip() for name in buckets):
        # add_bucket/rename_bucket strip names, so an unstripped
        # name (e.g. " work") is writer-impossible; counting it
        # as a non-default would present a corrupted default as
        # self-chosen. Name withheld.
        raise ValueError(
            f"malformed deferrals sidecar at {path}: a bucket "
            f"name is not in writer (stripped) form")
    seeded = sum(1 for name in buckets if name in DEFAULT_GATES)
    total = len(buckets)
    non_default = total - seeded
    gate_values = _canonical_distinct_values(
        cfg["gate"] for cfg in buckets.values())
    if total == 0:
        classification = "none"
    elif non_default >= 1:
        classification = "extended"
    else:
        classification = "default-only"
    return {
        "present": True,
        "total": total,
        "seeded_default": seeded,
        "non_default": non_default,
        "distinct_gate_count": len(gate_values),
        "gate_values": gate_values,
        "open_items": open_items,
        "classification": classification,
    }


def _read_anchors(path, tick: int) -> dict:
    """The social-anchor people count, or the absent state.

    Absent: present False, people_count None — undefined-as-
    absent, never a measured zero. Present: the raw file is
    strict-parsed first (prospection.py's sidecar JSON: duplicate
    keys and non-finite/absurd values anywhere in the tree,
    extra fields included, reject) and the top level must carry
    exactly the writer's ``anchors`` / ``milestones`` sections,
    before SocialAnchorsTracker is constructed — its constructor
    loads file-level malformation as an empty ledger, which
    would print a measured 0 over a corrupted sidecar. Anchor
    records and milestones are then validated by
    social_anchors.py's own report against the store tick
    (future contact/depth/seed/milestone ticks reject there);
    its people count must agree with the raw anchor count.
    Anchor ids/names/notes are never carried."""
    absent = {"present": False, "people_count": None}
    if path is None or not _path_present(
            path, "social-anchors sidecar"):
        return absent
    path = Path(path)
    data = _sanitized_sidecar(
        "social-anchors", path, _read_sidecar_json, path,
        "social-anchors")
    if data is None:
        raise ValueError(
            f"malformed social-anchors sidecar at {path}: "
            f"present but unreadable — never read as absent")
    if not isinstance(data, dict) or set(data) != {
            "anchors", "milestones"}:
        raise ValueError(
            f"malformed social-anchors sidecar at {path}: top "
            f"level must have exactly 'anchors' and 'milestones' "
            f"— the writer emits no other section, and a missing "
            f"section is corruption, not an empty ledger "
            f"(got {type(data).__name__})")
    anchors = data["anchors"]
    if not isinstance(anchors, dict):
        raise ValueError(
            f"malformed social-anchors sidecar at {path}: "
            f"'anchors' is not an object "
            f"(got {type(anchors).__name__})")
    if not isinstance(data["milestones"], list):
        raise ValueError(
            f"malformed social-anchors sidecar at {path}: "
            f"'milestones' is not a list "
            f"(got {type(data['milestones']).__name__})")
    for person_id in anchors:
        if not isinstance(person_id, str) or not person_id:
            raise ValueError(
                f"malformed social-anchors sidecar at {path}: "
                f"an anchor key is not a non-empty string "
                f"(got {type(person_id).__name__})")

    def _report():
        tracker = SocialAnchorsTracker(path)
        # The constructor silently empties file-level
        # malformation; the strict parse above already passed,
        # so any disagreement here is a race or corruption,
        # never a measured zero.
        if set(tracker.data["anchors"]) != set(anchors) or len(
                tracker.data["milestones"]) != len(
                data["milestones"]):
            raise ValueError(
                "tracker ledger disagrees with the strict raw "
                "read")
        return social_anchors_report(tracker, tick)

    rep = _sanitized_sidecar("social-anchors", path, _report)
    if rep["n_anchors"] != len(anchors) or rep["tick"] != tick:
        raise ValueError(
            f"malformed social-anchors sidecar at {path}: "
            f"report people count disagrees with the raw anchor "
            f"count")
    return {"present": True, "people_count": rep["n_anchors"]}


def _reject_non_string_keys_and_cycles(root) -> None:
    """Reject any non-string dict key and any cyclic
    (self-referential) structure anywhere in the store tree,
    even in a section no channel reads.

    JSON object keys and inspect() keys are always strings and
    a JSON tree is never cyclic, so no writer-produced state
    can trip either check; both are corruption, never a field
    to print past (spec fitness clause: malformed, non-string
    keys included, raises ValueError before any line — and a
    cycle must raise, never hang: agency.py's whole-tree
    non-finite walk, which runs next, has no cycle guard, so
    this culture-local guard runs first and rejects the cycle
    before that walk can loop on it; agency's walk itself is
    left untouched because its commitment due_tick exemption
    is path-sensitive).

    Iterative enter/exit DFS, so a deeply nested tree cannot
    leak RecursionError here. A container id on the current
    path (``on_path``) met again is a cycle and rejects; a
    container id whose subtree already completed (``done``)
    met again via another branch is a shared-but-acyclic
    subtree — writer-adjacent state a plain seen-set that
    rejected on revisit would falsely refuse — and is skipped
    (its keys and acyclicity are already proven, and every
    node stays reachable from ``root`` for the whole walk, so
    no id can be recycled mid-walk). The errors name only the
    key's / container's type, never a key or value: a tuple
    key could carry private text, and private text is carried
    nowhere in the error object."""
    # Stack entries are (node, exiting): the exit marker for a
    # container is pushed before its children, so it pops only
    # after the whole subtree has been walked.
    stack = [(root, False)]
    on_path = set()
    done = set()
    while stack:
        node, exiting = stack.pop()
        if not isinstance(node, (dict, list, tuple)):
            continue
        node_id = id(node)
        if exiting:
            on_path.discard(node_id)
            done.add(node_id)
            continue
        if node_id in on_path:
            raise ValueError(
                f"malformed store: cyclic structure in store "
                f"tree (a {type(node).__name__} reachable from "
                f"itself) — writer state is a JSON tree and "
                f"never self-referential, so this is "
                f"corruption, not a field to read past")
        if node_id in done:
            continue
        if isinstance(node, dict):
            for key in node:
                if not isinstance(key, str):
                    raise ValueError(
                        f"malformed store: non-string key in "
                        f"store tree (got "
                        f"{type(key).__name__}) — writer keys "
                        f"are always strings, so this is "
                        f"corruption, not a field to read past")
            children = list(node.values())
        else:
            children = list(node)
        on_path.add(node_id)
        stack.append((node, True))
        stack.extend((child, False) for child in children)


def _validated_state(state) -> dict:
    """Every store section this report reads (plus needs/habits,
    which no channel reads but subject construction would
    loader-default under a printed report — the humor r1
    lesson), validated before any counting. Shared by
    ``culture_report`` and ``validate_raw_payload`` so the two
    cannot disagree about what is malformed."""
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    # Non-string keys and cyclic structures anywhere in the
    # tree are malformed (see
    # _reject_non_string_keys_and_cycles): checked first, so
    # no section validator can silently tolerate one, leak a
    # TypeError sorting mixed-type keys, or hang walking a
    # cycle (agency's whole-tree walk below has no cycle
    # guard of its own).
    _reject_non_string_keys_and_cycles(state)
    # Non-finite / absurd-integer values anywhere in the tree,
    # even in a field this report does not read, are malformed
    # (agency pattern, with its commitment due_tick exemption).
    # This also bounds familiarity to writer range before
    # relationships.py's math.isfinite can overflow on a huge
    # int.
    _reject_non_finite_tree(state, "store")
    _require_map(state, "config")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        # Type named, value withheld: a wrong-typed tick's repr
        # would quote its contents, private text included.
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range "
            f"(got {type(tick).__name__})")
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    needs = _require_map(state, "engine", "needs")
    habits = _require_map(state, "engine", "habits")
    narrative = _require_map(state, "engine", "narrative")
    preferences = _require_map(state, "engine", "preferences")
    _require_map(state, "engine", "relationships")
    if "associations" not in engine:
        raise ValueError(
            "malformed store: missing engine/associations "
            "section — the engine always writes it, so a "
            "missing section is corruption, not zero "
            "associations")

    # Record shape (load-boundary aligned, resets.py) plus
    # learning.py's ids/ticks/stamp/links, even though no
    # channel counts records: a malformed record fails loud
    # here, never as a loader error under a printed report.
    # Sanitized: a wrong-typed first_person/concepts must not
    # quote record text into the error.
    def _records():
        # Non-string record keys refused first: resets.py sorts
        # the unknown-field set, and mixed-type keys would leak
        # TypeError past the sanitized wrapper (which converts
        # ValueError only) — humor critic round 1, 2026-12-31.
        for record in records:
            if isinstance(record, dict) and any(
                    not isinstance(key, str) for key in record):
                raise ValueError(
                    "malformed store: a record carries a "
                    "non-string field key")
        _validate_record_shapes(state)
        _validate_records(records, tick)

    _sanitized_store("workspace/records", _records)
    _sanitized_store("engine/needs", _validate_needs, needs)
    _sanitized_store("engine/habits", _formed_habits,
                          habits, tick)
    # Narrative claims (learning.py): at-floor flags and update
    # ticks. Sanitized: its messages quote claim keys and
    # propositions.
    claims = _sanitized_store(
        "engine/narrative", _narrative_claims, narrative, tick)
    # Preference writer shape (learning.py): learned/authored
    # counts. Sanitized: its messages quote preference
    # keys/targets.
    pref_counts = _sanitized_store(
        "engine/preferences", _preference_counts,
        preferences, tick)
    # Associations (environment.py): count and max strength.
    # Sanitized: its messages quote endpoint text.
    associations = _sanitized_store(
        "engine/associations", _associations,
        engine["associations"], tick)
    # Relationships (relationships.py's reader): familiarity and
    # contact ticks. Non-string keys refused first so its
    # sorted() never leaks TypeError; sanitized because its
    # messages quote person names.
    _validate_relationship_keys(state)
    rels = _sanitized_store(
        "engine/relationships", relationships_report, state)
    if rels["tick"] != tick:
        raise ValueError(
            "malformed store: relationships tick disagrees with "
            "the store tick")
    return {
        "tick": tick,
        "narrative": narrative,
        "claims": claims,
        "preferences": preferences,
        "pref_counts": pref_counts,
        "associations_raw": engine["associations"],
        "associations": associations,
        "rel_rows": rels["rows"],
    }


def culture_report(state: dict, *, deferrals_path=None,
                   social_anchors_path=None) -> dict:
    """The local-history audit from one inspect() snapshot plus
    the deferrals and social-anchors sidecar paths.

    Pure read: every input validates before the report dict is
    built, so a malformed store or sidecar raises ValueError
    before any report line. Nothing is written; a fresh store
    reports defined empty/absent state without minting
    anything.

    Undefined values are None, never quiet zeros: every category
    count when the deferrals sidecar is absent, claim
    min/max/since with no claims, association max strength with
    no associations, anchor people count when that sidecar is
    absent, learned-preference most-recent/since with none
    learned. Private text (non-default bucket names, claim and
    preference text, association endpoints, relationship and
    anchor names) is not carried in the dict.
    """
    v = _validated_state(state)
    tick = v["tick"]

    # -- 1. Local category vocabulary --------------------------
    categories = _read_categories(deferrals_path, tick)

    # -- 2. Interpretive history -------------------------------
    claim_rows = v["claims"]
    claim_ticks = [row["updated_tick"] for row in claim_rows]
    confidence_values = _canonical_distinct_values(
        claim["confidence"]
        for claim in v["narrative"].values())
    if claim_rows:
        most_recent = max(claim_ticks)
        ticks_since = tick - most_recent
        claim_classification = (
            "active" if ticks_since <= WINDOW else "stale")
        min_tick, max_tick = min(claim_ticks), most_recent
    else:
        ticks_since = min_tick = max_tick = None
        claim_classification = "none"
    claims_channel = {
        "total": len(claim_rows),
        "at_floor": sum(1 for row in claim_rows if row["at_floor"]),
        "distinct_confidence_count": len(confidence_values),
        "confidence_values": confidence_values,
        "min_updated_tick": min_tick,
        "max_updated_tick": max_tick,
        "ticks_since_most_recent": ticks_since,
        "window_ticks": WINDOW,
        "classification": claim_classification,
    }

    # -- 3. Association web ------------------------------------
    assoc = v["associations"]
    strength_values = _canonical_distinct_values(
        entry["strength"] for entry in v["associations_raw"])
    max_strength = assoc["max_strength"]
    if max_strength == 0:
        # Normalize -0.0: equal strengths render identically
        # whichever spelling the writer stored.
        max_strength = 0.0
    associations_channel = {
        "total": assoc["count"],
        "max_strength": max_strength,
        "distinct_strength_count": len(strength_values),
        "strength_values": strength_values,
        "classification": (
            "present" if assoc["count"] > 0
            else "absent-measured"),
    }

    # -- 4. Partner/context differentiation --------------------
    familiarity_values = _canonical_distinct_values(
        row["familiarity"] for row in v["rel_rows"])
    partner_count = len(v["rel_rows"])
    partner_channel = {
        "count": partner_count,
        "distinct_familiarity_count": len(familiarity_values),
        "familiarity_values": familiarity_values,
        "classification": _differentiation_classify(
            partner_count, len(familiarity_values)),
        "social_anchors": _read_anchors(
            social_anchors_path, tick),
    }

    # -- 5. Preference recency ---------------------------------
    learned_ticks = [
        pref["updated_tick"]
        for pref in v["preferences"].values()
        if pref["learned"] is True]
    if len(learned_ticks) != v["pref_counts"]["learned"]:
        raise ValueError(
            "malformed store: learned-preference tick count "
            "disagrees with learning.py counts")
    if learned_ticks:
        most_recent_learned = max(learned_ticks)
        learned_since = tick - most_recent_learned
        preference_classification = (
            "recent" if learned_since <= WINDOW else "stale")
    else:
        most_recent_learned = learned_since = None
        preference_classification = "no-learned"
    preferences_channel = {
        "learned": v["pref_counts"]["learned"],
        "authored": v["pref_counts"]["authored"],
        "most_recent_learned_updated_tick": most_recent_learned,
        "ticks_since_most_recent_learned": learned_since,
        "window_ticks": WINDOW,
        "classification": preference_classification,
    }

    channels = {
        "local_categories": categories["classification"],
        "interpretive_history": claim_classification,
        "association_web": associations_channel["classification"],
        "partner_differentiation":
            partner_channel["classification"],
        "preference_recency": preference_classification,
    }
    return {
        "tick": tick,
        "local_categories": categories,
        "interpretive_history": claims_channel,
        "association_web": associations_channel,
        "partner_differentiation": partner_channel,
        "preference_recency": preferences_channel,
        "summary": {
            "channel_count": len(channels),
            "channels": channels,
            "categories_by_classification": {
                name: int(categories["classification"] == name)
                for name in CATEGORY_CLASSIFICATIONS},
            "claims_by_classification": {
                name: int(claim_classification == name)
                for name in CLAIM_CLASSIFICATIONS},
            "associations_by_classification": {
                name: int(
                    associations_channel["classification"] == name)
                for name in ASSOCIATION_CLASSIFICATIONS},
            "partner_by_classification": {
                name: int(partner_channel["classification"] == name)
                for name in PARTNER_CLASSIFICATIONS},
            "preference_by_classification": {
                name: int(preference_classification == name)
                for name in PREFERENCE_CLASSIFICATIONS},
        },
    }


def validate_raw_payload(payload, *, deferrals_path=None,
                         social_anchors_path=None) -> int:
    """Raise ValueError on any malformed culture input in the raw
    persisted payload or the sidecars; else return the validated
    tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (humor/vulnerability pattern): the engine loader
    silently rebuilds missing/falsy sections as empty and
    defaults missing fields, which would print measured numbers
    over corrupted state. The persisted payload is
    writer-produced, so its unread writer sections are required
    present with writer types first; running the full report
    here (discarded) then validates every section and sidecar
    the CLI report will read, needs/habits included. Sanitized
    throughout. Read-only; builds no output, mints nothing."""
    # Non-string keys and cycles first, before the
    # writer-section check: the same whole-tree rejection
    # _validated_state applies, so the raw-payload path cannot
    # tolerate a key or cycle the report path refuses (JSON
    # keys are always strings and a JSON tree is never cyclic,
    # so no writer-produced payload can trip this).
    _reject_non_string_keys_and_cycles(payload)
    _validate_writer_sections(payload)
    rep = culture_report(
        payload, deferrals_path=deferrals_path,
        social_anchors_path=social_anchors_path)
    return rep["tick"]


def _gap_lines() -> list:
    """The always-printed gap lines."""
    return [
        "  gaps (unmeasured, not passed):",
        "    - no comparable agent exposed to different local "
        "conventions has been run — that comparison is the V4 "
        "discriminating test for cultural situatedness, and a "
        "live twin is Jay-gated, so nothing here separates "
        "local-history-shaped interpretation from a generic "
        "renderer by comparison",
        "    - no ambiguous-situation probe without explicit "
        "reminders has been run — nothing measures whether "
        "accumulated participation changes interpretation when "
        "the situation does not restate the local conventions",
        "    - norm judgments, expectations, and strategies in "
        "ambiguous situations are unmeasured — no channel here "
        "records what is judged normal, expected, or done when "
        "a situation is ambiguous",
        "    - generic cultural description by the renderer vs "
        "local-history-shaped interpretation is "
        "indistinguishable in these counts — a stored category, "
        "claim, or association records that local history "
        "exists, not whether it or the renderer supplied the "
        "interpretation in the moment",
        "    - differentiation must not be read as stereotype, "
        "and no one profile is normative — distinct categories, "
        "partners, or preferences are bookkeeping about this "
        "store, not a profile to match or a norm to meet",
        "    - no belonging, identity, or culture claim is "
        "made by this report; no cultural identity or "
        "stereotype profile is installed, and local conventions "
        "in conversation stay conduct, not a mechanism claim — "
        "a thin trace is a finding, not a reason to manufacture "
        "one",
    ]


def _fmt_counts(counts: dict) -> str:
    """``name count`` pairs, comma-joined, in dict order. Every
    name rendered through here is a fixed class name from this
    module — never stored text — so no quoting/escaping surface
    exists."""
    return ", ".join(f"{name} {counts[name]}" for name in counts)


def _fmt_values(values) -> str:
    """Exact distinct values, comma-joined by repr. Values are
    validated finite numbers (gates, confidences, strengths,
    familiarity); repr is exact, so the printed values support
    the printed distinct counts, large ints included."""
    return ", ".join(repr(value) for value in values)


def format_culture_report(rep: dict) -> str:
    """The report as deterministic text: identical store +
    sidecars -> byte-identical text. Only fixed channel/class
    names, the two known default bucket names, and exact numeric
    values render; private text never appears."""
    categories = rep["local_categories"]
    claims = rep["interpretive_history"]
    assoc = rep["association_web"]
    partner = rep["partner_differentiation"]
    anchors = partner["social_anchors"]
    pref = rep["preference_recency"]
    lines = [
        f"culture (tick {rep['tick']}) — read-only",
        "  scope (Article 34): the local-history trace "
        "accumulated participation would leave — self-chosen "
        "local categories, interpretive-history claims, the "
        "association web, partner/context differentiation, and "
        "learned-preference recency. The article applies only "
        "where situatedness or accumulated participation is "
        "part of the represented capacity. This is a trace "
        "audit over existing state; it does not measure "
        "culture, situatedness, belonging, or consciousness, "
        "and it installs no cultural identity",
        "  classification (mechanical, from the printed "
        "numbers): local categories default-only = only the "
        "seeded defaults (work/personal) present, extended = "
        ">= 1 non-default bucket, none = 0 buckets in a present "
        "sidecar, absent = deferrals sidecar absent (counts "
        "undefined-as-absent); interpretive history active = "
        "most recent claim update within the last 100 ticks "
        "(ticks-since <= 100), stale = > 100, none = 0 claims; "
        "association web present = > 0 associations, "
        "absent-measured = 0 in a present section (max strength "
        "undefined-as-absent); partner identical-template = "
        "> 1 relationship, 1 distinct familiarity value, "
        "differentiated = > 1 distinct value, single = 1 "
        "relationship, none = 0; preference recency recent = "
        "most recent learned update ticks-since <= 100, stale "
        "= > 100, no-learned = 0 learned preferences",
        "  channels:",
    ]

    if not categories["present"]:
        lines.append(
            "    local categories [absent]: deferrals sidecar "
            "absent — bucket counts undefined-as-absent, not "
            "measured zeros, and the seeded defaults (work/"
            "personal) are not presented as measured state; "
            "whether self-chosen local categories exist is "
            "unrecorded, not answered no")
    elif categories["total"] == 0:
        lines.append(
            "    local categories [none]: 0 buckets in a "
            "present deferrals sidecar (measured), named — no "
            "local category vocabulary is stored; distinct gate "
            "values: 0 (none); 0 open items")
    else:
        lines.append(
            f"    local categories "
            f"[{categories['classification']}]: "
            f"{categories['total']} buckets total, "
            f"{categories['seeded_default']} seeded-default "
            f"(work/personal), {categories['non_default']} "
            f"non-default (added or renamed by the inhabitant; "
            f"names beyond the defaults never shown, count "
            f"only); distinct gate values: "
            f"{categories['distinct_gate_count']} "
            f"({_fmt_values(categories['gate_values'])}); "
            f"{categories['open_items']} open items — "
            f"{'self-chosen local categories exist' if categories['classification'] == 'extended' else 'no self-chosen local category exists yet'}; "
            f"a category is not claimed to be a cultural "
            f"convention")

    if claims["total"] == 0:
        lines.append(
            "    interpretive history [none]: 0 narrative "
            "claims, named — updated_tick min/max and ticks "
            "since most recent update undefined-as-absent, not "
            "zero ticks; claim text never shown")
    else:
        lines.append(
            f"    interpretive history "
            f"[{claims['classification']}]: {claims['total']} "
            f"narrative claims, {claims['at_floor']} at floor; "
            f"distinct confidences: "
            f"{claims['distinct_confidence_count']} "
            f"({_fmt_values(claims['confidence_values'])}); "
            f"updated_tick min {claims['min_updated_tick']}, "
            f"max {claims['max_updated_tick']}, "
            f"{claims['ticks_since_most_recent']} ticks since "
            f"most recent update (window "
            f"{claims['window_ticks']} ticks); claim text never "
            f"shown")

    if assoc["total"] == 0:
        lines.append(
            "    association web [absent-measured]: 0 "
            "associations in a present section (measured); max "
            "strength undefined-as-absent, not a quiet zero; "
            "distinct strengths: 0 (none); endpoint text never "
            "shown")
    else:
        lines.append(
            f"    association web [present]: {assoc['total']} "
            f"associations; max strength "
            f"{assoc['max_strength']!r}; distinct strengths: "
            f"{assoc['distinct_strength_count']} "
            f"({_fmt_values(assoc['strength_values'])}); "
            f"endpoint text never shown")

    if partner["count"] == 0:
        partner_text = (
            "    partner/context differentiation [none]: 0 "
            "relationships; distinct familiarity values: 0 "
            "(none)")
    else:
        partner_text = (
            f"    partner/context differentiation "
            f"[{partner['classification']}]: {partner['count']} "
            f"relationships; distinct familiarity values: "
            f"{partner['distinct_familiarity_count']} "
            f"({_fmt_values(partner['familiarity_values'])})")
    if anchors["present"]:
        partner_text += (
            f"; social-anchor people: {anchors['people_count']} "
            f"(measured); names never shown")
    else:
        partner_text += (
            "; social-anchor people: undefined-as-absent "
            "(social-anchors sidecar absent, not a measured "
            "zero); names never shown")
    lines.append(partner_text)

    if pref["learned"] == 0:
        lines.append(
            f"    preference recency [no-learned]: 0 learned "
            f"preferences, {pref['authored']} authored, named — "
            f"most recent learned updated_tick and ticks since "
            f"undefined-as-absent, not zero ticks; preference "
            f"text never shown")
    else:
        lines.append(
            f"    preference recency "
            f"[{pref['classification']}]: {pref['learned']} "
            f"learned preferences, {pref['authored']} authored; "
            f"most recent learned updated_tick "
            f"{pref['most_recent_learned_updated_tick']}, "
            f"{pref['ticks_since_most_recent_learned']} ticks "
            f"since (window {pref['window_ticks']} ticks); "
            f"preference text never shown")

    summary = rep["summary"]
    channels = summary["channels"]
    lines.append(
        f"  summary: {summary['channel_count']} channels — "
        f"local categories {channels['local_categories']}, "
        f"interpretive history "
        f"{channels['interpretive_history']}, association web "
        f"{channels['association_web']}, partner/context "
        f"differentiation "
        f"{channels['partner_differentiation']}, preference "
        f"recency {channels['preference_recency']}; counts by "
        f"class: categories "
        f"{_fmt_counts(summary['categories_by_classification'])}; "
        f"claims "
        f"{_fmt_counts(summary['claims_by_classification'])}; "
        f"associations "
        f"{_fmt_counts(summary['associations_by_classification'])}; "
        f"partner "
        f"{_fmt_counts(summary['partner_by_classification'])}; "
        f"preference "
        f"{_fmt_counts(summary['preference_by_classification'])}; "
        f"counts of classifications only, explicitly not a "
        f"culture or situatedness score")
    lines.extend(_gap_lines())
    return "\n".join(lines) + "\n"
