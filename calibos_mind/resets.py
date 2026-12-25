"""State-reset audit report — the Article 26 (State reset artifacts)
discontinuity surface, in one read-only command (2026-12-24).

Article 26 names the boundaries where continuity can silently break:
the cognition view boundary (most of the store is not shown), records
made unavailable, consolidation/compression proposals sitting
unadjudicated, thinker-stamp coverage across model invocations, and
wake liveness. Those facts were scattered across `mind access`,
`mind thinkers`, `mind consolidate --list`, the archive, and the
liveness stamp, so each rotation re-derived them by hand and the
unadjudicated pile's age was invisible at wake time. This module
measures them together and reports them with every number labelled
by what it counts, plus explicit gap lines for what is NOT measured.

It is a reporter, not a claim: it installs no fake continuity and no
manufactured reset, never presents a number it did not measure, and
never writes anything. It owns no sidecar and no state of its own.
View composition is `access.access_report`'s (same logic/constants,
not a fork); the thinker-stamp population is `thinkers.thinkers_report`'s
last-100 thinker-authored thoughts, reported as counts only — stamp
text is never rendered, so there is no spoofing surface.

Fail-loud discipline (regression genome: silent defaults, silent zero
on missing sections):

- Absent journal/archive/liveness/availability inputs are defined
  named-none states, never quiet zeros; present-but-empty is
  distinguished from absent.
- Malformed inputs (unparseable JSON, duplicate keys, non-finite
  constants or values, wrong types including bool-as-int, missing
  sections or required record fields, unknown record keys or
  proposal kind/status, a future proposal `created_tick` or
  liveness stamp tick beyond the store tick): ValueError before
  any report line. Legacy state the load boundary accepts —
  records missing defaulted fields, malformed thinker stamps
  loading as unstamped — is accepted and counted as the loader
  counts it, never rejected. The journal/archive/liveness
  files are read directly — deliberately NOT through
  `consolidate.load_journal`, whose backup-restore path can rewrite
  the primary and read a corrupt primary as empty, which would turn
  a corrupt journal into a lying "0 pending" report.
- The gap lines print in every output, including a fresh store:
  continuity across an actual reset operation is unmeasured, not
  passed, and the compression-preservation wording tracks the actual
  pending/accepted numbers.
"""
from __future__ import annotations

import json
import math
from dataclasses import MISSING as _MISSING
from dataclasses import fields as _dataclass_fields
from pathlib import Path

from .access import access_report
from .consolidate import ARCHIVE_OPS, KINDS, ConsolidationError
from .thinkers import thinkers_report
from .workspace import SubjectiveExperience

# Journal statuses the only writer (consolidate._mint/accept/reject)
# ever stores.
STATUSES = ("pending", "accepted", "rejected")

# Archive ops are imported, never hand-copied: ARCHIVE_OPS in
# consolidate.py sits beside the op constants every _archive_entry
# caller passes (accept: dedup/supersede, quarantine: quarantine,
# workspace eviction: eviction). A hand copy here omitted "eviction"
# and rejected writer-produced state (critic round 1, 2026-12-24).

# Record shape the writer (workspace to_dict) stores: the frozen
# engine's SubjectiveExperience fields, derived from the dataclass
# so the set cannot drift from the constructor the view rebuild
# feeds, plus the wrapper's optional `thinker` stamp. Fields with
# dataclass defaults are OPTIONAL in a persisted record: legacy
# records may lack them and CalibosWorkspace.from_dict loads them
# defaulted (critic round 2, 2026-12-24 — requiring every field
# rejected writer-produced legacy state the load boundary accepts).
# Only the no-default fields (id/tick/source/first_person) are
# required; the split is derived from the dataclass, not hand-listed.
RECORD_FIELDS = tuple(f.name for f in _dataclass_fields(SubjectiveExperience))
_RECORD_FIELD_SET = frozenset(RECORD_FIELDS)
REQUIRED_RECORD_FIELDS = tuple(
    f.name for f in _dataclass_fields(SubjectiveExperience)
    if f.default is _MISSING and f.default_factory is _MISSING)
# Tuple-of-string record fields (lists after a JSON round trip).
_RECORD_TUPLE_FIELDS = ("concepts", "affect", "memory_links",
                        "concern_links", "expectation_links")

# Wake liveness statuses the only writers (cli._stamp_wake_opened /
# _stamp_wake_reconciled) ever store.
LIVENESS_STATUSES = ("opened", "reconciled")

# Thinker-stamp window: the same last-100 population `mind thinkers`
# reports by default.
STAMP_WINDOW = 100


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool))


def _is_finite_number(value) -> bool:
    """Finite AND float-representable, overflow-safe.

    ``math.isfinite(10**400)`` raises OverflowError (int too large
    to convert to float) instead of returning False, so a huge-int
    ranking/confidence value leaked OverflowError past the
    malformed-input contract (critic round 2, 2026-12-24). A huge
    int is mathematically finite but not a writer value: ranking
    and confidence are floats, and view ranking would overflow
    converting it. Require the float conversion the consumers
    perform to succeed and stay finite.
    """
    if not _is_number(value):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _reject_nonfinite(data, label: str, path=None) -> None:
    """Reject any non-finite float anywhere in a parsed JSON tree.

    ``parse_constant`` catches the ``NaN``/``Infinity`` literals but
    not overflow: ``1e999`` parses to ``inf`` silently. The spec
    lists non-finite as malformed, so an overflow value in an extra
    field this report does not otherwise read is still corrupt
    input, never quietly ignored (critic round 1, 2026-12-24).
    Iterative walk: parser-accepted nesting must not turn the scan
    into a RecursionError leak.
    """
    stack = [data]
    while stack:
        value = stack.pop()
        if isinstance(value, float):
            if not math.isfinite(value):
                where = f" at {path}" if path is not None else ""
                raise ValueError(
                    f"malformed {label}{where}: non-finite value "
                    f"{value!r} — overflow (e.g. 1e999) is malformed "
                    f"input anywhere in the file, not only in fields "
                    f"this report reads")
        elif isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


def _strict_json_file(path: Path, label: str):
    """Parsed JSON of a present file, strict (causality.py pattern).

    Duplicate keys, non-finite constants (``NaN``/``Infinity``
    literals) or overflow values (``1e999`` -> inf, anywhere in the
    tree), unparseable JSON, and nesting deep enough to exhaust
    the parser all raise ValueError — plain ``json`` would last-win
    a duplicate key or leak RecursionError. A present top level that
    is not an object is malformed here too: every writer file this
    report reads is an object, so present ``null``/``[]`` is never
    the absent state.
    """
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
        raise ValueError(f"malformed {label} at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed {label} at {path}: top level is not an object "
            f"(got {type(data).__name__}) — a present file is never "
            f"the absent state")
    _reject_nonfinite(data, label, path)
    return data


def _validate_records(state) -> tuple[int, list]:
    """Store tick + records, validated before any counting.

    `access_report` raises on a missing workspace/records section;
    this adds the per-record shape the view rebuild and the counts
    rely on, aligned with the load boundary (CalibosWorkspace.
    from_dict) so the validator never rejects state the loader
    accepts (critic rounds 1-2, 2026-12-24):

    - Unknown keys and missing REQUIRED fields (the dataclass
      fields without defaults: id/tick/source/first_person) are
      malformed — the frozen constructor would leak TypeError.
    - Missing OPTIONAL fields (every defaulted field: salience,
      intensity, tuple links, generated_by, private,
      available_to_cognition) are legacy writer state: the loader
      defaults them, so they default here too (absent
      available_to_cognition reads available, as the dataclass
      default True does in the rebuilt view). Present optional
      fields must still carry writer types.
    - A malformed `thinker` stamp (non-string, empty, whitespace)
      is legacy state the loader drops to unstamped, never a
      crash; it is accepted here and counted unstamped (see
      resets_report's stamp normalization). A non-blank string
      stamp counts exactly as thinkers_report counts it.
    - Ranking values must be finite, non-bool, and
      float-representable (a huge int is malformed, never an
      OverflowError leak); tuple fields list/tuple-of-string;
      generated_by string-or-null; private/available bool.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: expected an inspect() snapshot dict, "
            f"got {type(state).__name__}")
    # Non-finite overflow values anywhere in the snapshot (1e999 in
    # a section this report does not read) are malformed, same tree
    # scan as the JSON files; the payload writer uses
    # allow_nan=False, so no writer state carries one.
    _reject_nonfinite(state, "store")
    engine = state.get("engine")
    tick = engine.get("tick") if isinstance(engine, dict) else None
    if not _is_int(tick) or tick < 0:
        raise ValueError(
            f"malformed store: engine tick is not a non-negative "
            f"integer (got {tick!r}) — ages cannot be measured "
            f"without it, never a quiet zero")
    try:
        workspace = state["workspace"]
        records = workspace["records"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing workspace/records section — "
            "the engine always writes workspace.records, so a missing "
            "section is corruption, not an empty store") from exc
    if not isinstance(workspace, dict):
        raise ValueError(
            "malformed store: workspace section is not an object")
    if not isinstance(records, list):
        raise ValueError("malformed store: workspace.records is not a list")
    sequence = workspace.get("sequence")
    if sequence is not None and (not _is_int(sequence) or sequence < 0):
        raise ValueError(
            f"malformed store: workspace.sequence is not a "
            f"non-negative integer (got {sequence!r})")
    seen_ids = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"malformed store: record #{index} is not an object "
                f"(got {type(record).__name__})")

        def bad(field, value, want):
            raise ValueError(
                f"malformed store: record #{index} has {want} "
                f"'{field}' (got {value!r})")

        keys = set(record)
        missing = [f for f in REQUIRED_RECORD_FIELDS if f not in keys]
        if missing:
            raise ValueError(
                f"malformed store: record #{index} is missing "
                f"required field(s) {missing} — these have no "
                f"dataclass default, so the load boundary cannot "
                f"construct the record; a missing defaulted field "
                f"would be legacy state and is accepted")
        unknown = sorted(keys - _RECORD_FIELD_SET - {"thinker"})
        if unknown:
            raise ValueError(
                f"malformed store: record #{index} carries unknown "
                f"field(s) {unknown} — the view rebuild feeds record "
                f"dicts to the frozen record constructor, which "
                f"would leak TypeError on a key it does not know")
        rid = record["id"]
        if not isinstance(rid, str) or not rid.strip():
            bad("id", rid, "no non-empty string")
        if rid in seen_ids:
            raise ValueError(
                f"malformed store: duplicate record id {rid!r} — "
                f"unavailable/view counts would miscount quietly")
        seen_ids.add(rid)
        rtick = record["tick"]
        if not _is_int(rtick) or rtick < 0:
            bad("tick", rtick, "no non-negative integer")
        source = record["source"]
        if not isinstance(source, str) or not source.strip():
            bad("source", source, "no non-empty string")
        if not isinstance(record["first_person"], str):
            bad("first_person", record["first_person"], "a non-string")
        # Optional (defaulted) fields: absent is legacy state the
        # loader defaults; present must carry the writer type.
        for field in ("salience", "intensity"):
            if field in record and not _is_finite_number(record[field]):
                bad(field, record[field],
                    "a non-numeric, non-finite, or "
                    "not-float-representable")
        for field in _RECORD_TUPLE_FIELDS:
            if field not in record:
                continue
            value = record[field]
            if (not isinstance(value, (list, tuple))
                    or not all(isinstance(item, str) for item in value)):
                bad(field, value, "a non-list/tuple-of-string")
        generated_by = record.get("generated_by")
        if generated_by is not None and not isinstance(generated_by, str):
            bad("generated_by", generated_by, "a non-string, non-null")
        for field in ("private", "available_to_cognition"):
            if field in record and not isinstance(record[field], bool):
                bad(field, record[field],
                    "a non-boolean (a truthy value would read "
                    "quietly as True)")
        # `thinker` is deliberately not type-checked here: a
        # malformed stamp (non-string/blank, pre-validator legacy)
        # loads as unstamped at the load boundary, so rejecting it
        # would reject writer-produced state. Counting normalizes
        # it to unstamped in resets_report.
    return tick, records


def _validate_availability(path: Path) -> None:
    """Availability journal shape, before `access_report` reads it.

    `consolidate.excluded_ids` raises ConsolidationError (not
    ValueError) on a malformed journal; validating here first keeps
    every malformed input on this report's ValueError contract.
    Fields the writer always sets are type-checked when present;
    presence is not required (older/hand-seeded exclusions carry a
    subset, and the count reads only the excluded ids).
    """
    data = _strict_json_file(path, "availability journal")
    excluded = data.get("excluded")
    if not isinstance(excluded, dict):
        raise ValueError(
            f"malformed availability journal at {path}: expected an "
            f"'excluded' map")
    for rid, entry in excluded.items():
        if not rid.strip():
            raise ValueError(
                f"malformed availability journal at {path}: blank "
                f"excluded record id")
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed availability journal at {path}: exclusion "
                f"{rid!r} is not an object "
                f"(got {type(entry).__name__})")
        archived_tick = entry.get("archived_tick")
        if archived_tick is not None and (
                not _is_int(archived_tick) or archived_tick < 0):
            raise ValueError(
                f"malformed availability journal at {path}: exclusion "
                f"{rid!r} has a non-integer 'archived_tick' "
                f"(got {archived_tick!r})")
        op = entry.get("op")
        if op is not None and op not in ARCHIVE_OPS:
            raise ValueError(
                f"malformed availability journal at {path}: exclusion "
                f"{rid!r} has unknown 'op' {op!r} (expected one of "
                f"{list(ARCHIVE_OPS)})")
        reason = entry.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ValueError(
                f"malformed availability journal at {path}: exclusion "
                f"{rid!r} has a non-string 'reason' (got {reason!r})")
        proposal = entry.get("proposal")
        if proposal is not None and not _is_int(proposal):
            raise ValueError(
                f"malformed availability journal at {path}: exclusion "
                f"{rid!r} has a non-integer 'proposal' "
                f"(got {proposal!r})")


def _validate_proposal(entry, key, tick: int, path: Path) -> dict:
    """One proposals-journal entry, validated field by field.

    The full writer shape (consolidate._mint, then accept/reject):
    a field this report does not render is still validated, because
    a wrong-typed field is corrupt input the counts must not paper
    over. `resolved_tick` is type-checked but never compared with
    `created_tick`: reject() can stamp store_tick 0 when the store
    is unreadable, so writer-produced state can carry
    resolved < created.
    """
    def bad(field, value, want):
        raise ValueError(
            f"malformed proposals journal at {path}: entry {key!r} "
            f"has {want} '{field}' (got {value!r})")

    if not isinstance(entry, dict):
        raise ValueError(
            f"malformed proposals journal at {path}: entry {key!r} "
            f"is not an object (got {type(entry).__name__})")
    pid = entry.get("id")
    if not _is_int(pid):
        bad("id", pid, "no integer")
    if key != str(pid):
        raise ValueError(
            f"malformed proposals journal at {path}: entry key "
            f"{key!r} does not match its proposal id {pid!r} — the "
            f"only writer keys proposals by str(id)")
    kind = entry.get("kind")
    if kind not in KINDS:
        bad("kind", kind, f"an unknown (expected one of {list(KINDS)})")
    for field in ("a", "b"):
        value = entry.get(field)
        if not isinstance(value, str) or not value.strip():
            bad(field, value, "no non-empty string")
    for field in ("winner", "loser"):
        value = entry.get(field)
        if value is not None and (
                not isinstance(value, str) or not value.strip()):
            bad(field, value, "a non-string, non-null")
    if kind == "contradiction-flag" and (
            entry.get("winner") is not None
            or entry.get("loser") is not None):
        raise ValueError(
            f"malformed proposals journal at {path}: flag #{pid} "
            f"carries a winner/loser — flags are zero-mutation and "
            f"the only writer mints them with neither")
    for field in ("rationale", "reason", "a_hash", "b_hash"):
        value = entry.get(field)
        if not isinstance(value, str):
            bad(field, value, "no string")
    if not entry["rationale"].strip():
        bad("rationale", entry["rationale"], "a blank")
    confidence = entry.get("confidence")
    if not _is_number(confidence):
        bad("confidence", confidence, "no numeric")
    # json.loads accepts 1e999 as inf without tripping parse_constant,
    # and the only writer clamps confidence to finite [0, 1]. The
    # finiteness check is overflow-safe: math.isfinite(10**400)
    # raises OverflowError (critic round 2, 2026-12-24).
    if not _is_finite_number(confidence) or not 0.0 <= confidence <= 1.0:
        bad("confidence", confidence, "a non-finite or out-of-range")
    for field in ("a_tick", "b_tick"):
        value = entry.get(field)
        if not _is_int(value) or value < 0:
            bad(field, value, "no non-negative integer")
    created_tick = entry.get("created_tick")
    if not _is_int(created_tick) or created_tick < 0:
        bad("created_tick", created_tick, "no non-negative integer")
    if created_tick > tick:
        raise ValueError(
            f"malformed proposals journal at {path}: proposal "
            f"#{pid} was created at tick {created_tick}, beyond the "
            f"store tick {tick} — a future proposal is corrupt "
            f"input, not a negative age")
    status = entry.get("status")
    if status not in STATUSES:
        bad("status", status,
            f"an unknown (expected one of {list(STATUSES)})")
    resolved_tick = entry.get("resolved_tick")
    rejected_reason = entry.get("rejected_reason")
    if status == "pending":
        if resolved_tick is not None:
            bad("resolved_tick", resolved_tick,
                "a set value on a pending proposal (expected null)")
        if rejected_reason is not None:
            bad("rejected_reason", rejected_reason,
                "a set value on a pending proposal (expected null)")
    else:
        if not _is_int(resolved_tick) or resolved_tick < 0:
            bad("resolved_tick", resolved_tick,
                f"no non-negative integer on a {status} proposal")
        if status == "rejected":
            if (not isinstance(rejected_reason, str)
                    or not rejected_reason.strip()):
                bad("rejected_reason", rejected_reason,
                    "no non-empty string on a rejected proposal")
        elif rejected_reason is not None:
            bad("rejected_reason", rejected_reason,
                "a set value on an accepted proposal (expected null)")
    return {"id": pid, "kind": kind, "status": status,
            "created_tick": created_tick}


def _journal_report(journal_path, tick: int) -> dict:
    """Consolidation state from the proposals journal, read directly."""
    if journal_path is None or not Path(journal_path).exists():
        return {
            "present": False,
            "path": (str(journal_path)
                     if journal_path is not None else None),
            "total": None,
            "pending": None,
            "pending_by_kind": None,
            "accepted": None,
            "rejected": None,
            "oldest_pending_tick": None,
            "oldest_pending_age": None,
        }
    path = Path(journal_path)
    data = _strict_json_file(path, "proposals journal")
    proposals = data.get("proposals")
    if not isinstance(proposals, dict):
        raise ValueError(
            f"malformed proposals journal at {path}: expected a JSON "
            f"object with a 'proposals' map")
    seq = data.get("seq")
    if seq is not None and (not _is_int(seq) or seq < 0):
        raise ValueError(
            f"malformed proposals journal at {path}: 'seq' is not a "
            f"non-negative integer (got {seq!r})")
    entries = [_validate_proposal(entry, key, tick, path)
               for key, entry in proposals.items()]
    pending = [e for e in entries if e["status"] == "pending"]
    oldest = (min(e["created_tick"] for e in pending)
              if pending else None)
    return {
        "present": True,
        "path": str(path),
        "total": len(entries),
        "pending": len(pending),
        "pending_by_kind": {
            kind: sum(1 for e in pending if e["kind"] == kind)
            for kind in KINDS},
        "accepted": sum(1 for e in entries if e["status"] == "accepted"),
        "rejected": sum(1 for e in entries if e["status"] == "rejected"),
        "oldest_pending_tick": oldest,
        "oldest_pending_age": (tick - oldest
                               if oldest is not None else None),
    }


def _archive_report(archive_path) -> dict:
    """Archive entry count from `archive/memories.jsonl`.

    Absent is a defined none (no archive file — not zero-claimed
    history); present-but-empty is a measured zero. Each non-blank
    line must be a writer-shaped archive entry; a corrupt line is
    malformed input, never a skipped count.
    """
    if archive_path is None or not Path(archive_path).exists():
        return {"present": False,
                "path": (str(archive_path)
                         if archive_path is not None else None),
                "entries": None}
    path = Path(archive_path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"malformed archive at {path}: {exc}") from exc
    count = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue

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
            entry = json.loads(
                line, object_pairs_hook=_no_duplicates,
                parse_constant=_no_constants)
        except (ValueError, RecursionError) as exc:
            raise ValueError(
                f"malformed archive at {path} line {lineno}: "
                f"{exc}") from exc
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed archive at {path} line {lineno}: entry "
                f"is not an object (got {type(entry).__name__})")
        # Overflow values (1e999 -> inf) anywhere in the entry,
        # including extra fields, are malformed — same tree scan
        # as the JSON files.
        _reject_nonfinite(entry, f"archive line {lineno}", path)
        record_id = entry.get("record_id")
        if not isinstance(record_id, str) or not record_id.strip():
            raise ValueError(
                f"malformed archive at {path} line {lineno}: no "
                f"non-empty string 'record_id' (got {record_id!r})")
        archived_tick = entry.get("archived_tick")
        if not _is_int(archived_tick) or archived_tick < 0:
            raise ValueError(
                f"malformed archive at {path} line {lineno}: no "
                f"non-negative integer 'archived_tick' "
                f"(got {archived_tick!r})")
        op = entry.get("op")
        if op not in ARCHIVE_OPS:
            raise ValueError(
                f"malformed archive at {path} line {lineno}: "
                f"unknown 'op' {op!r} (expected one of "
                f"{list(ARCHIVE_OPS)})")
        for field in ("reason", "original_text"):
            if not isinstance(entry.get(field), str):
                raise ValueError(
                    f"malformed archive at {path} line {lineno}: no "
                    f"string '{field}' (got {entry.get(field)!r})")
        proposal = entry.get("proposal")
        if proposal is not None and not _is_int(proposal):
            raise ValueError(
                f"malformed archive at {path} line {lineno}: "
                f"non-integer 'proposal' (got {proposal!r})")
        count += 1
    return {"present": True, "path": str(path), "entries": count}


def _liveness_report(liveness_path, tick: int) -> dict:
    """Wake liveness stamp: status, stamp tick, ticks since stamp.

    Absent is the defined "none recorded", never a quiet zero. A
    present stamp must carry a writer status and a stamp tick no
    later than the store tick (a future stamp is corrupt input,
    not a negative gap).
    """
    if liveness_path is None or not Path(liveness_path).exists():
        return {"present": False,
                "path": (str(liveness_path)
                         if liveness_path is not None else None),
                "status": None, "stamp_tick": None, "ticks_since": None}
    path = Path(liveness_path)
    data = _strict_json_file(path, "wake liveness stamp")
    status = data.get("status")
    if status not in LIVENESS_STATUSES:
        raise ValueError(
            f"malformed wake liveness stamp at {path}: unknown "
            f"'status' {status!r} (expected one of "
            f"{list(LIVENESS_STATUSES)})")
    stamp_tick = data.get("tick")
    if not _is_int(stamp_tick) or stamp_tick < 0:
        raise ValueError(
            f"malformed wake liveness stamp at {path}: 'tick' is "
            f"not a non-negative integer (got {stamp_tick!r})")
    if stamp_tick > tick:
        raise ValueError(
            f"malformed wake liveness stamp at {path}: stamp tick "
            f"{stamp_tick} is beyond the store tick {tick} — a "
            f"future stamp is corrupt input, not a negative gap")
    return {"present": True, "path": str(path), "status": status,
            "stamp_tick": stamp_tick, "ticks_since": tick - stamp_tick}


def _validated_inputs(state, availability_path, journal_path,
                      archive_path, liveness_path):
    """Every input validated, before any view is built or counted.

    Order matters (critic round 1, 2026-12-24): building the live
    view consults the availability journal through
    consolidate.excluded_ids, which raises ConsolidationError —
    not ValueError — on a corrupt file. Validating records,
    availability, journal, archive, and liveness first keeps every
    malformed input on this report's ValueError contract, and the
    CLI calls validate_resets_inputs before it touches the view.
    """
    tick, records = _validate_records(state)
    if availability_path is not None and Path(availability_path).exists():
        _validate_availability(Path(availability_path))
    journal = _journal_report(journal_path, tick)
    archive = _archive_report(archive_path)
    liveness = _liveness_report(liveness_path, tick)
    return tick, records, journal, archive, liveness


def validate_resets_inputs(state: dict, availability_path=None,
                           journal_path=None, archive_path=None,
                           liveness_path=None) -> None:
    """Raise ValueError on any malformed resets input; else return.

    The CLI runs this on the raw persisted payload BEFORE
    constructing the subject: _subject() feeds record dicts to
    the frozen constructor (unknown key / missing required field
    leaked TypeError, critic round 2) and view() reads the
    availability journal through consolidate.excluded_ids
    (ConsolidationError leak, critic round 1). Either would break
    the malformed-input contract (ValueError, zero stdout, no
    write) even though resets_report itself validates. Read-only;
    builds no report.
    """
    _validated_inputs(state, availability_path, journal_path,
                      archive_path, liveness_path)


def resets_report(state: dict, availability_path=None, view_size=None,
                  journal_path=None, archive_path=None,
                  liveness_path=None) -> dict:
    """State-reset audit facts for one loaded store. Read-only.

    ``state`` is an ``inspect()`` snapshot. ``view_size`` is the live
    view's size when the caller has it (the CLI does, exactly as
    `mind access`, after validate_resets_inputs); otherwise
    `access_report` measures it from the snapshot. The file paths
    name the availability journal, the proposals journal, the
    archive, and the wake liveness stamp; absent files are defined
    named-none states. Every input is validated before the view is
    measured or anything counted, and the whole report is built
    before anything is printed, so malformed input raises
    ValueError before any partial report.
    """
    tick, records, journal, archive, liveness = _validated_inputs(
        state, availability_path, journal_path, archive_path,
        liveness_path)
    if view_size is not None and (
            not _is_int(view_size)
            or not 0 <= view_size <= len(records)):
        raise ValueError(
            f"malformed view size: expected an integer in "
            f"[0, {len(records)}], got {view_size!r}")
    try:
        access = access_report(state,
                               availability_path=availability_path,
                               view_size=view_size)
    except ConsolidationError as exc:
        # Availability was validated above, so this is a race (the
        # file changed under us) — still this report's contract:
        # malformed input is ValueError, never a leaked
        # ConsolidationError.
        raise ValueError(
            f"malformed availability journal at "
            f"{availability_path}: {exc}") from exc
    # Stamp counting aligned with the load boundary: a malformed
    # stamp (non-string, empty, whitespace — pre-validator legacy)
    # loads as unstamped in CalibosWorkspace.from_dict, so it
    # counts unstamped here too, on copies (the input is never
    # mutated). thinkers_report alone would count a whitespace
    # label as stamped; a non-blank string label (padded, control
    # characters) counts exactly as thinkers_report counts it, so
    # the two reports agree on every stamp the loader keeps.
    stamp_records = [
        record if (isinstance(record.get("thinker"), str)
                   and record["thinker"].strip())
        else {k: v for k, v in record.items() if k != "thinker"}
        for record in records]
    thinkers = thinkers_report(stamp_records, window=STAMP_WINDOW)
    stamps = {
        "window": STAMP_WINDOW,
        "n": thinkers["n"],
        "stamped": thinkers["n"] - thinkers["unstamped"],
        "unstamped": thinkers["unstamped"],
        "distinct": len(thinkers["counts"]),
    }
    return {
        "tick": tick,
        "total": access["total"],
        "view_limit": access["view_limit"],
        "pinned": access["pinned"],
        "pinned_eligible": access["pinned_eligible"],
        "view_size": access["view_size"],
        "unavailable": access["unavailable"],
        "unavailable_flag_false": access["unavailable_flag_false"],
        "unavailable_archived": access["unavailable_archived"],
        "availability_file_present":
            access["availability_file_present"],
        "availability_path": access["availability_path"],
        "journal": journal,
        "archive": archive,
        "stamps": stamps,
        "liveness": liveness,
    }


def _gap_lines(rep: dict) -> list[str]:
    """The always-printed gap lines; (b) tracks the actual numbers."""
    journal = rep["journal"]
    if not journal["present"]:
        compression = (
            "compression preservation of causal information is "
            "unassessed — no proposals journal found, so there is "
            "no adjudication record to assess against")
    elif journal["accepted"] > 0:
        compression = (
            f"compression preservation of causal information is "
            f"still unmeasured per accepted item "
            f"({journal['accepted']} accepted, "
            f"{journal['pending']} pending) — acceptance archives "
            f"with a written reason, it does not measure what the "
            f"compression kept")
    elif journal["pending"] > 0:
        compression = (
            f"compression preservation of causal information is "
            f"unassessed while {journal['pending']} consolidation "
            f"proposals sit unadjudicated and none has been "
            f"accepted — the central Article 26 check is untestable "
            f"in vivo until adjudication happens")
    else:
        compression = (
            "compression preservation of causal information is "
            "unassessed — no consolidation proposal is pending or "
            "has been accepted, so no compression has run to assess")
    return [
        "  gaps (unmeasured, not passed):",
        "    - no controlled before/after reset test has been run — "
        "continuity across an actual reset operation is unmeasured, "
        "not passed",
        f"    - {compression}",
        "    - model-invocation discontinuity is measured only by "
        "thinker-stamp coverage, which says nothing about "
        "behavioral equivalence across invocations",
        f"    - deliberate resets (init --force reseed, quarantine) "
        f"are disclosed operations with guards, counted here via "
        f"archive/unavailable ({rep['unavailable']} unavailable, "
        f"{rep['unavailable_archived']} archived-excluded), not "
        f"hidden failures — and consented deletion remains possible "
        f"via quarantine",
    ]


def format_resets_report(rep: dict) -> str:
    """Deterministic rendering: every number labelled by what it counts."""
    journal = rep["journal"]
    archive = rep["archive"]
    stamps = rep["stamps"]
    liveness = rep["liveness"]
    if rep["availability_file_present"]:
        availability = f"present ({rep['availability_path']})"
    else:
        availability = "absent — no availability file"
    lines = [
        f"resets (tick {rep['tick']}, {rep['total']} records) "
        f"— read-only",
        f"  cognition view: limit {rep['view_limit']}, pinned "
        f"{rep['pinned']} shown (of {rep['pinned_eligible']} "
        f"eligible), view shows {rep['view_size']} of "
        f"{rep['total']} records",
        f"  unavailable: {rep['unavailable']} total — "
        f"{rep['unavailable_flag_false']} flagged unavailable "
        f"(available_to_cognition False), "
        f"{rep['unavailable_archived']} archived-excluded; "
        f"availability file: {availability}",
    ]
    if not journal["present"]:
        where = (f" ({journal['path']})" if journal["path"] else "")
        lines.append(
            f"  consolidation proposals: no proposals journal "
            f"found{where} — counts undefined because the journal "
            f"is absent, not zero because proposals were adjudicated")
        lines.append(
            "    oldest pending: undefined — no proposals journal")
    else:
        by_kind = ", ".join(
            f"{kind} {journal['pending_by_kind'][kind]}"
            for kind in KINDS)
        lines.append(
            f"  consolidation proposals: {journal['total']} total "
            f"— pending {journal['pending']} ({by_kind}), "
            f"accepted {journal['accepted']}, "
            f"rejected {journal['rejected']}")
        if journal["pending"] == 0:
            lines.append(
                "    oldest pending: none — no pending proposals, "
                "age undefined")
        else:
            lines.append(
                f"    oldest pending: created tick "
                f"{journal['oldest_pending_tick']}, age "
                f"{journal['oldest_pending_age']} ticks")
    if not archive["present"]:
        where = (f" ({archive['path']})" if archive["path"] else "")
        lines.append(
            f"  archive: absent — no archive file{where}; entry "
            f"count undefined, not zero-claimed history")
    elif archive["entries"] == 0:
        lines.append(
            f"  archive: present ({archive['path']}), empty — "
            f"0 entries")
    else:
        lines.append(
            f"  archive: {archive['entries']} entries "
            f"({archive['path']})")
    if stamps["n"] == 0:
        lines.append(
            f"  thinker stamps (last {stamps['window']} "
            f"thinker-authored thoughts): no thinker-authored "
            f"thoughts in range — stamp coverage undefined")
    else:
        lines.append(
            f"  thinker stamps (last {stamps['window']} "
            f"thinker-authored thoughts, {stamps['n']} in range): "
            f"{stamps['stamped']} stamped, {stamps['unstamped']} "
            f"unstamped, {stamps['distinct']} distinct stamps "
            f"(counts only; stamp text not shown)")
    if not liveness["present"]:
        where = (f" ({liveness['path']})" if liveness["path"] else "")
        lines.append(
            f"  wake liveness: none recorded — no wake liveness "
            f"stamp{where}; ticks since stamp undefined, not zero")
    else:
        lines.append(
            f"  wake liveness: status {liveness['status']} at "
            f"tick {liveness['stamp_tick']}, "
            f"{liveness['ticks_since']} ticks since stamp")
    lines.extend(_gap_lines(rep))
    return "\n".join(lines) + "\n"
