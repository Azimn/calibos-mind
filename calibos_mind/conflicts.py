"""Contradiction-flag report — the Article 24 flags, listed for adjudication.

Article 24's contradiction-flag surfacing (shipped 2026-11-17) assumes the
waker adjudicates flags, but the only listing, ``consolidate --list``,
buries them among ~1000 dedup/supersede proposals, so flags sat pending
for ~700 ticks with none ever resolved or rejected. This module is the
list the design assumed existed: every contradiction-flag proposal in
``proposals/proposals.json``, one line each, with the fields the waker
needs to adjudicate — proposal id, both record ids, both record ticks,
confidence, created tick, age in ticks, and the rationale verbatim.

It is a reporter, not a claim: it never presents a number it did not
measure, and it never writes anything. It owns no sidecar and no state
of its own, so the regression genome's atomic-save-shadow rule is
satisfied vacuously — there is no ``.tmp`` file because there is no
write at all. Determinism: identical journal + tick + view -> byte-
identical text (flags sorted by proposal id).

Status vocabulary: the journal stores ``accepted`` for a flag the waker
reviewed and ``rejected`` for one dismissed with a reason; this report
calls the accepted ones "resolved", matching the header's
pending/resolved/rejected counts. A resolved flag carries its
``resolved_tick``; a rejected flag carries its ``rejected_reason``.

Fail-loud discipline (regression genome: silent defaults, silent zero
on missing sections):

- Missing journal (fresh store, no ``proposals/`` dir or no
  ``proposals.json``): an explicit "no proposals journal found" line
  with zero counts — never a quiet zero.
- Empty journal (zero flags of any kind): a defined "no contradiction
  flags recorded" line, never a quiet zero.
- Malformed journal (unparseable JSON, a top level that is not an
  object with a ``proposals`` map, a non-dict entry, a journal entry
  with no string ``kind``, a flag entry missing a field the report
  reads, a flag with a non-finite or out-of-range ``confidence``, an
  empty or whitespace-only record id or rationale, a rejected flag
  with no non-empty ``rejected_reason``, or an unknown flag status):
  ValueError before any partial report. The journal is read directly
  with plain ``json.load`` — deliberately NOT through
  ``consolidate.load_journal``, whose backup-restore path can rewrite
  the primary and read a corrupt primary as empty, which would turn a
  corrupt journal into a lying "0 flags" report. A rationale carrying
  an embedded newline is the one corrupt shape the validator does
  NOT reject: the text layer escapes it (see ``_flag_line``) so the
  "one line each" promise holds instead of a line-counting consumer
  miscounting flags.

The flagged-in-live-view count is measured from the live view when the
caller passes its record ids (the CLI does, exactly as ``access_report``
takes ``view_size``); when no view is passed it reports undefined,
never an assumed count.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

FLAG_KIND = "contradiction-flag"

# Journal statuses, and the label this report shows for each.
STATUS_LABELS = {"pending": "pending", "accepted": "resolved",
                 "rejected": "rejected"}


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool))


def _validate_flag(entry: dict, key) -> dict:
    """One contradiction-flag entry, validated field by field.

    Raises ValueError naming the proposal and the field on the first
    defect — a flag the report cannot read honestly is malformed
    input, never a skipped line.
    """
    pid = entry.get("id")
    if not _is_int(pid):
        raise ValueError(
            f"malformed proposals journal: contradiction-flag entry "
            f"{key!r} has no integer 'id' (got {pid!r})")
    # Record ids: the only writer always sets real record ids, so an
    # empty or whitespace-only id names no record and is corrupt
    # input, same class as round 1's null rejected_reason.
    for field in ("a", "b"):
        value = entry.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"malformed proposals journal: flag #{pid} is missing "
                f"a non-empty string '{field}' (got {value!r})")
    # Rationale: the only writer always mints a non-empty single-line
    # template, so an empty or whitespace-only rationale leaves the
    # waker with nothing to adjudicate on. A rationale carrying an
    # embedded newline is NOT rejected here — it is escaped at render
    # time in _flag_line so the flag still prints on one line.
    rationale = entry.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError(
            f"malformed proposals journal: flag #{pid} is missing a "
            f"non-empty string 'rationale' (got {rationale!r})")
    for field in ("a_tick", "b_tick", "created_tick"):
        if not _is_int(entry.get(field)):
            raise ValueError(
                f"malformed proposals journal: flag #{pid} is missing "
                f"an integer '{field}' (got {entry.get(field)!r})")
    confidence = entry.get("confidence")
    if not _is_number(confidence):
        raise ValueError(
            f"malformed proposals journal: flag #{pid} is missing a "
            f"numeric 'confidence' (got {confidence!r})")
    # json.loads accepts bare NaN/Infinity, and the only writer
    # (consolidate._mint) clamps every confidence to finite [0, 1],
    # so a non-finite or out-of-range confidence is corrupt input,
    # not a measurement — never render it as a waker-facing fact.
    if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
        raise ValueError(
            f"malformed proposals journal: flag #{pid} has a "
            f"non-finite or out-of-range 'confidence' "
            f"(got {confidence!r}; the only writer clamps "
            f"confidence to [0, 1])")
    status = entry.get("status")
    if status not in STATUS_LABELS:
        raise ValueError(
            f"malformed proposals journal: flag #{pid} has unknown "
            f"status {status!r} (expected one of "
            f"{sorted(STATUS_LABELS)})")
    resolved_tick = entry.get("resolved_tick")
    if resolved_tick is not None and not _is_int(resolved_tick):
        raise ValueError(
            f"malformed proposals journal: flag #{pid} has a "
            f"non-integer 'resolved_tick' (got {resolved_tick!r})")
    rejected_reason = entry.get("rejected_reason")
    if status == "rejected":
        # The only writer (consolidate.reject) refuses an empty reason
        # and always stores a non-empty stripped reason, so a rejected
        # flag with a null/empty/blank reason is corrupt input, not a
        # reason the report can render honestly.
        if (not isinstance(rejected_reason, str)
                or not rejected_reason.strip()):
            raise ValueError(
                f"malformed proposals journal: flag #{pid} is a "
                f"rejected flag with no non-empty 'rejected_reason' "
                f"(got {rejected_reason!r})")
    elif rejected_reason is not None and not isinstance(rejected_reason,
                                                       str):
        raise ValueError(
            f"malformed proposals journal: flag #{pid} has a "
            f"non-string 'rejected_reason' (got {rejected_reason!r})")
    return {
        "id": pid,
        "a": entry["a"],
        "b": entry["b"],
        "a_tick": entry["a_tick"],
        "b_tick": entry["b_tick"],
        "confidence": entry["confidence"],
        "created_tick": entry["created_tick"],
        "status": status,
        "rationale": entry["rationale"],
        "resolved_tick": resolved_tick,
        "rejected_reason": rejected_reason,
    }


def conflicts_report(journal_path, tick: int,
                     view_ids=None) -> dict:
    """The contradiction-flag report from one proposals journal.

    ``journal_path`` is ``proposals/proposals.json``. ``tick`` is the
    store's current tick (age = tick - created_tick). ``view_ids`` is
    the set of record ids in the live view when the caller has it;
    None means the flagged-in-view count is undefined. Pure read:
    builds the whole report dict before anything is printed, so a
    malformed journal raises before any partial report.
    """
    if not _is_int(tick):
        raise ValueError(
            f"malformed tick: expected an integer tick, got {tick!r}")
    path = Path(journal_path)
    if not path.exists():
        return {
            "tick": tick,
            "journal_present": False,
            "journal_path": str(path),
            "counts": {"pending": 0, "resolved": 0, "rejected": 0,
                       "total": 0},
            "distinct_flagged": 0,
            "flagged_in_view": 0,
            "flags": [],
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError(
            f"malformed proposals journal at {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(
            data.get("proposals"), dict):
        raise ValueError(
            f"malformed proposals journal at {path}: expected a JSON "
            f"object with a 'proposals' map")
    flags = []
    for key, entry in data["proposals"].items():
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed proposals journal at {path}: entry {key!r} "
                f"is not an object (got {type(entry).__name__})")
        # Kind is the field the report reads to decide what an entry
        # is, so a missing or non-string kind is malformed, not a
        # skippable line: the only writer always sets a kind in
        # consolidate.KINDS, and a silently skipped flag-shaped entry
        # is the exact failure mode (flags the waker never sees) this
        # instrument exists to fix. Known non-flag kinds (dedup,
        # supersede) are skipped as before.
        kind = entry.get("kind")
        if not isinstance(kind, str):
            raise ValueError(
                f"malformed proposals journal at {path}: entry {key!r} "
                f"has no string 'kind' (got {kind!r})")
        if kind != FLAG_KIND:
            continue
        flags.append(_validate_flag(entry, key))
    flags.sort(key=lambda f: f["id"])
    for flag in flags:
        flag["age"] = tick - flag["created_tick"]
    counts = {
        "pending": sum(1 for f in flags if f["status"] == "pending"),
        "resolved": sum(1 for f in flags if f["status"] == "accepted"),
        "rejected": sum(1 for f in flags if f["status"] == "rejected"),
        "total": len(flags),
    }
    distinct = {f["a"] for f in flags} | {f["b"] for f in flags}
    if view_ids is None:
        flagged_in_view = None
    else:
        flagged_in_view = len(distinct & set(view_ids))
    return {
        "tick": tick,
        "journal_present": True,
        "journal_path": str(path),
        "counts": counts,
        "distinct_flagged": len(distinct),
        "flagged_in_view": flagged_in_view,
        "flags": flags,
    }


def _one_line(value: str) -> str:
    """Escape embedded newlines as literal ``\\n`` so a rendered field
    stays on one line. The report dict keeps values verbatim; only the
    text layer escapes."""
    return (value.replace("\r\n", "\\n")
                 .replace("\n", "\\n").replace("\r", "\\n"))


def _flag_line(flag: dict) -> str:
    """One flag, one line: every reported field plus the rationale
    verbatim. Resolved flags carry their resolved tick; rejected
    flags carry their rejected reason (and resolved tick).

    The report dict keeps the rationale, the rejected reason, and the
    record ids verbatim; this text layer escapes embedded newlines as
    literal ``\\n`` in all three, so the line stays one line even for
    a corrupt multi-line value — the writer never mints one, and a
    flag spanning two lines would miscount for any line-counting
    consumer.
    """
    rationale = _one_line(flag["rationale"])
    head = (f"  #{flag['id']} [{STATUS_LABELS[flag['status']]}] "
            f"{_one_line(flag['a'])} (tick {flag['a_tick']}) / "
            f"{_one_line(flag['b'])} (tick {flag['b_tick']}), "
            f"confidence {flag['confidence']!r}, "
            f"created tick {flag['created_tick']}, "
            f"age {flag['age']} ticks")
    if flag["status"] == "accepted":
        resolved = (flag["resolved_tick"] if flag["resolved_tick"]
                    is not None else "unknown")
        head += f", resolved tick {resolved}"
    elif flag["status"] == "rejected":
        resolved = (flag["resolved_tick"] if flag["resolved_tick"]
                    is not None else "unknown")
        head += (f", resolved tick {resolved}, rejected: "
                 f"{_one_line(flag['rejected_reason'])}")
    return f"{head}: {rationale}"


def format_conflicts_report(rep: dict, show_all: bool = False) -> str:
    """The report as deterministic text: identical journal + tick +
    view -> byte-identical text."""
    counts = rep["counts"]
    lines = [
        f"conflicts (tick {rep['tick']}, {counts['pending']} pending / "
        f"{counts['resolved']} resolved / {counts['rejected']} rejected / "
        f"{counts['total']} total flags) — read-only",
    ]
    if not rep["journal_present"]:
        lines.append(
            f"  no proposals journal found ({rep['journal_path']}) — "
            f"no contradiction flags recorded; counts are zero because "
            f"the journal is absent, not because flags were adjudicated")
    elif counts["total"] == 0:
        lines.append("  no contradiction flags recorded")
    if rep["flagged_in_view"] is None:
        view_line = "undefined — no live view passed"
    else:
        view_line = (f"{rep['flagged_in_view']} currently in the "
                     f"live view")
    lines.append(f"  distinct flagged records: "
                 f"{rep['distinct_flagged']}; {view_line}")
    listed = (rep["flags"] if show_all
              else [f for f in rep["flags"] if f["status"] == "pending"])
    for flag in listed:
        lines.append(_flag_line(flag))
    return "\n".join(lines) + "\n"
