"""Self-model calibration report — one consistent source for Article 1.

Domain 1 (Self and introspection), 2026-11-29: the mind's calibration
state was scattered across five separate reads (`mind drift`,
`mind followthrough`, narrative-claim SQL, a marker grep over record
text, and a first-person-coverage check). The Dec 7 snapshot needs one
consistent source, and V4's standard for this article is "accurate,
limited self-monitoring" — the mind should be able to report its own
calibration state without ad-hoc SQL. This module consolidates those
reads into one report; it installs no new mechanism and no new
behavior.

Sections (all read-only, all computed from the live store):

1. Drift — tick, record count, grown/authored salience share R,
   trigger KL. Reuses the existing drift computation, never
   reimplements it.
2. Narrative claims — key, proposition, confidence, valence,
   ``updated_tick``, staleness in ticks (current tick minus
   ``updated_tick``). No claims -> a defined "no narrative claims"
   line, never a quiet zero.
3. Realizations — count of realization records, measurable count,
   mean tv distance, insufficient-window count. Reuses
   ``followthrough.report()`` read-only. If ``followthrough.json`` is
   absent, the report says "no follow-through data" (the tracker has
   not run yet), never a fabricated zero.
4. Self-monitoring markers — literal mention counts in records'
   ``first_person`` text for: ``embarrass``, ``self-decept``,
   ``rationaliz``, ``defensive``, ``blind spot``. These are labeled in
   the output as TEXT MENTIONS, not felt states — a mention of
   self-deception is not a felt self-deception, and presenting it as
   one would manufacture evidence. Counts are per record (a record
   mentioning ``self-deception`` twice still counts once), and only
   ``first_person`` text counts — a mention in a concept list or a
   ``generated_by`` field does not.
5. First-person coverage — count of records missing ``first_person``
   text out of total records.

The command owns no state: it writes no sidecar, creates no file, and
mutates nothing. No atomic-save shadow exists, so the genome's
``.tmp``-shadow rule is satisfied vacuously. Determinism: identical
store -> byte-identical report text (claims sorted by key, markers in
fixed order, floats in repr form).

Fail-loud discipline (regression genome: silent defaults, silent zero
on missing sections): a missing ``workspace``/``records`` section
raises ValueError — the engine always writes it, so its absence is a
malformed store, never a quiet zero. Only a genuinely empty records
list may report zero counts, with the "no ..." lines. A missing
``engine``/``narrative`` section likewise raises: the engine always
writes it.
"""
from __future__ import annotations

# Self-monitoring markers, in fixed report order. Substrings, matched
# case-insensitively against first_person text only.
MARKERS = ("embarrass", "self-decept", "rationaliz", "defensive",
           "blind spot")


def _require_records(state: dict) -> list:
    """The store's records list, or ValueError on a malformed store."""
    try:
        records = state["workspace"]["records"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing workspace/records section") from exc
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list, "
            f"got {type(records).__name__}")
    return records


def _require_narrative(state: dict) -> dict:
    """The engine's narrative-claim map, or ValueError on a malformed store."""
    try:
        narrative = state["engine"]["narrative"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing engine/narrative section") from exc
    if not isinstance(narrative, dict):
        raise ValueError(
            f"malformed store: engine/narrative is not a mapping, "
            f"got {type(narrative).__name__}")
    return narrative


def _require_tick(state: dict) -> int:
    try:
        tick = state["engine"]["tick"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing engine/tick") from exc
    if isinstance(tick, bool) or not isinstance(tick, int):
        raise ValueError(
            f"malformed store: engine/tick must be an integer tick, "
            f"got {tick!r}")
    return tick


def count_markers(records: list) -> dict:
    """Per-record mention counts for each marker in first_person text.

    Counts records, not occurrences: a record mentioning a marker twice
    still counts once. Only ``first_person`` text is searched — a
    marker in a concept list or a ``generated_by`` field does not count.
    Records with no first_person text count toward no marker.
    """
    counts = {m: 0 for m in MARKERS}
    for record in records:
        text = record.get("first_person") if isinstance(record, dict) else None
        if not isinstance(text, str):
            continue
        lowered = text.casefold()
        for marker in MARKERS:
            if marker in lowered:
                counts[marker] += 1
    return counts


def count_missing_first_person(records: list) -> int:
    """Records with no usable first_person text (missing, non-string,
    or empty)."""
    missing = 0
    for record in records:
        text = record.get("first_person") if isinstance(record, dict) else None
        if not isinstance(text, str) or not text:
            missing += 1
    return missing


def selfmodel_report(state: dict, drift_rep: dict,
                     followthrough_rep: dict | None,
                     has_followthrough: bool) -> dict:
    """The self-model calibration report from one inspect() snapshot.

    ``drift_rep`` is a ``drift.drift_report()`` dict for the same state;
    ``followthrough_rep`` is a ``followthrough.report()`` dict, or None
    when the sidecar is absent (``has_followthrough`` False) — the
    caller owns the sidecar-exists check, since constructing a tracker
    on an absent path silently yields an empty log. Pure read: builds
    the whole report dict before anything is printed, so a malformed
    store raises before any partial report.
    """
    records = _require_records(state)
    narrative = _require_narrative(state)
    tick = _require_tick(state)
    claims = []
    for key in sorted(narrative):
        claim = narrative[key]
        claims.append({
            "key": key,
            "proposition": claim["proposition"],
            "confidence": claim["confidence"],
            "valence": claim["valence"],
            "updated_tick": claim["updated_tick"],
            "staleness": tick - claim["updated_tick"],
        })
    return {
        "tick": tick,
        "n_records": len(records),
        "drift": drift_rep,
        "claims": claims,
        "followthrough": followthrough_rep,
        "has_followthrough": has_followthrough,
        "markers": count_markers(records),
        "missing_first_person": count_missing_first_person(records),
    }


def format_report(rep: dict) -> str:
    """The report as deterministic text: identical store ->
    byte-identical text."""
    lines = [f"selfmodel (tick {rep['tick']}, {rep['n_records']} records)"
             f" — read-only"]
    drift = rep["drift"]
    ratio = drift["ratio"]
    if ratio["R"] is None:
        lines.append("drift: grown salience share R: undefined — "
                     "all records tie at equal salience")
    else:
        lines.append(f"drift: grown salience share R = {ratio['R']:.3f}")
    kl = drift["trigger_kl"]
    if kl["ok"]:
        lines.append(f"  trigger KL (recent {kl['n_recent']} vs prior "
                     f"{kl['n_baseline']}): {kl['kl']:.4f} nats")
    else:
        lines.append(f"  trigger KL: not scored — {kl['reason']}")
    if not rep["claims"]:
        lines.append("narrative claims: none — no narrative claims yet")
    else:
        lines.append(f"narrative claims ({len(rep['claims'])}):")
        for claim in rep["claims"]:
            lines.append(
                f"  {claim['key']}: confidence {claim['confidence']!r}, "
                f"valence {claim['valence']!r}, updated tick "
                f"{claim['updated_tick']}, stale "
                f"{claim['staleness']} ticks")
            lines.append(f"    \"{claim['proposition']}\"")
    if not rep["has_followthrough"]:
        lines.append("follow-through: no follow-through data — "
                     "the tracker has not run yet")
    else:
        ft = rep["followthrough"]
        if not ft["rows"]:
            lines.append("follow-through: no realization records yet")
        elif ft["mean_tv"] is None:
            lines.append(
                f"follow-through: {ft['realizations']} realization(s), "
                f"mean tv distance: undefined — no measurable "
                f"realization ({ft['insufficient']} insufficient-window)")
        else:
            lines.append(
                f"follow-through: {ft['realizations']} realization(s), "
                f"mean tv distance {ft['mean_tv']:.2f} over "
                f"{ft['measurable']} measurable "
                f"({ft['insufficient']} insufficient-window)")
    lines.append("self-monitoring markers (text mentions, NOT felt "
                 "states — a mention is not a felt state):")
    for marker in MARKERS:
        lines.append(f"  {marker}: {rep['markers'][marker]} record(s)")
    lines.append(
        f"first-person coverage: {rep['missing_first_person']} of "
        f"{rep['n_records']} records missing first-person text")
    return "\n".join(lines) + "\n"
