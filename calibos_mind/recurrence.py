"""Admission-recurrence trace — the "why am I thinking about this again?"
instrument (Domain 2, Spontaneous Thought).

V4 Article 2's "why am I thinking about this again?" check is absent
(0 records). It must emerge, not be installed as composed prose. The
engine-level substrate is a measurable recurrence signal: a record that
keeps being admitted to the view across widely separated ticks is,
measurably, something that keeps coming back. This module builds only
the instrument — a tracker plus a read-only report — and composes no
prose about any record. Whether the marker later surfaces into the
view is a separate decision, not this mutation.

Design rules (mirroring stakes.py / followthrough.py):
- Sidecar ``recurrence.json`` (local-only, gitignored)::
    ``{"records": {"<record id>": {"first": <int>, "last": <int>,
                                    "count": <int>, "marked": <bool>}}}``
  One entry per tracked record id: first admission tick, last admission
  tick, admission count, and marker state.
- A record becomes a recurrence when it reaches >= 3 admissions
  spanning >= 100 ticks (last - first >= 100). Exactly one marker per
  record: the ``marked`` flag latches; further admissions update
  count/span but mint no second marker.
- The tracker is fed ONLY from the waking-tick path (``cli._run_tick``),
  observing the tick's admitted view ids (``workspace._last_view_ids``,
  the top-16 view) at the tick's own tick. Read-only commands
  (``drift``, ``status``, ``review``, ``inbox``, ``recurrence``,
  ``stakes``, ``goals``, ``followthrough``, ``predictions``,
  ``selfmodel``, ``access``) and dream ticks NEVER write the sidecar;
  ``cmd_init --force`` wipes it.
- View construction is byte-identical with and without the tracker:
  the tracker is an observer, never a selector. No store records are
  minted, no prose is composed, no retrieval / salience / drift /
  conduct outcome changes.
- Determinism: identical admission sequences yield byte-identical
  sidecars. No clock, no RNG, no model calls. (Admission ticks are
  engine ticks, deterministic inputs.)
- Bounded growth: at most MAX_TRACKED (512) tracked records are kept —
  the most recent by last_tick (ties: first tick, then record id).
  A record evicted by the cap loses its marker with it; the cap is a
  documented bound, not a second marker store. The cap is enforced on
  the load path as well as in observe(), so it holds as a state
  invariant regardless of how the sidecar was produced.
- Corrupt sidecar fails loud: invalid JSON, a non-dict top level, a
  malformed ``records`` section, a record entry whose fields are the
  wrong type, negative ticks, first > last, count < 1, an entry
  ``observe()`` could never produce (count == 1 with a nonzero span,
  count >= 2 with a zero span), or a marker state contradicting the
  marking rule (marked with fewer than 3 admissions or a span under
  100 ticks, or unmarked with >= 3 admissions spanning >= 100 ticks)
  raises ValueError at construction. Never silent-delete, never
  silent-zero.
  (``cmd_init --force`` wipes the sidecar before construction, so a
  corrupt file can never brick a reseed.)
- ``observe()`` is idempotent per (record, tick): a record admitted
  twice at the same tick counts once — one view per tick is observed,
  and a view holds each id once, so a same-tick re-observation is a
  duplicate, never a second admission. Out-of-order ticks (tick <=
  last) are ignored for that record: a missed observation is safe, a
  misattributed one is the hazard.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# A record becomes a recurrence at this many admissions spanning at
# least this many ticks.
MARK_COUNT = 3
MARK_SPAN = 100

# Growth bound: keep the most recent tracked records by last_tick.
MAX_TRACKED = 512


def _is_int(value) -> bool:
    """A genuine int tick/count: bools (an int subclass) never count."""
    return isinstance(value, int) and not isinstance(value, bool)


class RecurrenceTracker:
    """Admission-recurrence sidecar (``recurrence.json``, local-only).

    ``data`` is ``{"records": {rid: {"first": int, "last": int,
    "count": int, "marked": bool}}}``. The constructor only reads
    the sidecar; entries move exclusively via ``observe()`` + ``save()``
    on the waking-tick path (``cli._run_tick``).
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict = {"records": {}}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError as exc:
                raise ValueError(
                    f"corrupt recurrence sidecar {self.path}: "
                    f"invalid JSON ({exc})"
                ) from exc
            if not isinstance(loaded, dict):
                raise ValueError(
                    f"corrupt recurrence sidecar {self.path}: top level "
                    f"is not an object")
            records = loaded.get("records")
            if records is None:
                raise ValueError(
                    f"corrupt recurrence sidecar {self.path}: missing "
                    f"'records' section")
            if not isinstance(records, dict):
                raise ValueError(
                    f"corrupt recurrence sidecar {self.path}: 'records' "
                    f"is not an object")
            for rid, entry in records.items():
                self._validate_entry(rid, entry)
            self.data["records"] = {
                rid: {"first": entry["first"], "last": entry["last"],
                      "count": entry["count"], "marked": entry["marked"]}
                for rid, entry in records.items()
            }
            # The cap is a state invariant, not a write-path courtesy:
            # a sidecar observe() could never have written (over-cap,
            # e.g. hand-edited or produced by an older build) is
            # trimmed to the most recent MAX_TRACKED records by
            # last_tick on load, with the same eviction rule observe()
            # uses. report() and save() then operate on the trimmed
            # state, so the documented bound holds regardless of how
            # the sidecar was produced.
            self._enforce_cap()

    def _validate_entry(self, rid, entry) -> None:
        """One tracked-record entry: exact shape and marking rule, or loud."""
        path = self.path

        def bad(why: str):
            raise ValueError(
                f"corrupt recurrence sidecar {path}: record {rid!r} {why}")

        if not isinstance(rid, str) or not rid:
            bad("has a non-string or empty record id")
        if not isinstance(entry, dict):
            bad("is not an object")
        first = entry.get("first")
        last = entry.get("last")
        count = entry.get("count")
        marked = entry.get("marked")
        if not _is_int(first) or first < 0:
            bad("has no non-negative integer 'first' tick")
        if not _is_int(last) or last < 0:
            bad("has no non-negative integer 'last' tick")
        if not _is_int(count) or count < 1:
            bad("has no positive integer 'count'")
        if not isinstance(marked, bool):
            bad("has no boolean 'marked'")
        if last < first:
            bad(f"'last' {last} is before 'first' {first}")
        # Production invariants of observe(): a single admission sets
        # first == last, and every further admission needs a strictly
        # later tick, so count >= 2 implies last > first. An entry
        # violating them is a tampered or half-written sidecar — it
        # loads silently otherwise and the forged span feeds the
        # marking rule.
        if count == 1 and first != last:
            bad(f"has count 1 but spans {last - first} ticks — a "
                f"single admission sets first == last")
        if count >= 2 and last == first:
            bad(f"has {count} admissions but a zero span — further "
                f"admissions need a strictly later tick")
        # The marking invariant observe() always produces: a record is
        # marked exactly when it has >= MARK_COUNT admissions spanning
        # >= MARK_SPAN ticks. An entry violating it is a tampered or
        # half-written sidecar, not data.
        qualifies = count >= MARK_COUNT and last - first >= MARK_SPAN
        if marked and not qualifies:
            bad(f"is marked with {count} admission(s) spanning "
                f"{last - first} ticks — below the "
                f"{MARK_COUNT}-admission / {MARK_SPAN}-tick line")
        if qualifies and not marked:
            bad(f"qualifies ({count} admissions spanning "
                f"{last - first} ticks) but is not marked")

    @property
    def records(self) -> dict:
        """A copy of the per-record tracking entries."""
        return {rid: dict(entry)
                for rid, entry in self.data["records"].items()}

    @property
    def recurrences(self) -> list:
        """Marked recurrences, most recently recurring first.

        Each row is ``{"record_id", "first", "last", "span", "count"}``.
        Ties on last tick keep first-tick order, then record id — the
        order is deterministic.
        """
        rows = [{
            "record_id": rid,
            "first": entry["first"],
            "last": entry["last"],
            "span": entry["last"] - entry["first"],
            "count": entry["count"],
        } for rid, entry in self.data["records"].items()
            if entry["marked"]]
        rows.sort(key=lambda r: (-r["last"], r["first"], r["record_id"]))
        return rows

    def observe(self, record_ids, tick: int) -> bool:
        """Record one waking tick's view admissions.

        ``record_ids`` is the tick's admitted view ids (the top-16
        view); ``tick`` is the engine tick that admitted them. Each id
        counts once per tick. Returns True when the sidecar moved (a
        record first tracked, a count/span updated, a marker minted,
        or an entry evicted by the cap) — the caller saves only then
        (no-op write discipline). A call whose admissions are all
        immediately evicted by the cap reports False: the net state
        is unchanged, so there is nothing to save.
        """
        if not _is_int(tick):
            raise ValueError(
                f"observe() needs an integer tick, got {tick!r}")
        if tick < 0:
            raise ValueError(
                f"observe() needs a non-negative tick, got {tick!r}")
        if isinstance(record_ids, str):
            raise ValueError(
                "observe() needs an iterable of record ids, got a "
                "bare string — a string would shred into one-"
                "character ids")
        # Validate the whole id list BEFORE mutating anything: a
        # raising observe() must leave the tracker untouched (fail-
        # atomic), and each id must be checked before any of them
        # counts. Duplicates within one observation are collapsed
        # here, preserving first-seen order.
        validated: list = []
        seen: set = set()
        for rid in record_ids:
            if not isinstance(rid, str) or not rid:
                raise ValueError(
                    f"observe() needs non-empty string record ids, "
                    f"got {rid!r}")
            if rid in seen:
                # One view holds each id once; a repeated id in one
                # observation is a duplicate, never a second admission.
                continue
            seen.add(rid)
            validated.append(rid)
        changed = False
        # Snapshot for the return contract: observe() reports True when
        # the sidecar MOVED. A call whose admissions are all immediately
        # evicted by the cap (backdated ticks against a trimmed tracker)
        # leaves the net state identical, so it reports no change and
        # the caller does not save a byte-identical sidecar.
        before = {rid: dict(entry)
                  for rid, entry in self.data["records"].items()}
        for rid in validated:
            entry = self.data["records"].get(rid)
            if entry is None:
                self.data["records"][rid] = {
                    "first": tick, "last": tick, "count": 1,
                    "marked": False}
                changed = True
                continue
            if tick <= entry["last"]:
                # Same tick observed twice, or an out-of-order tick:
                # already counted (or superseded) — a missed
                # observation is safe, a misattributed one is the
                # hazard.
                continue
            entry["last"] = tick
            entry["count"] += 1
            if (not entry["marked"] and entry["count"] >= MARK_COUNT
                    and entry["last"] - entry["first"] >= MARK_SPAN):
                entry["marked"] = True
            changed = True
        if changed:
            self._enforce_cap()
        return self.data["records"] != before

    def _enforce_cap(self) -> None:
        """Keep at most MAX_TRACKED records, most recent by last_tick.

        Eviction order is deterministic: oldest last tick first, ties
        by first tick, then record id. A marked record evicted by the
        cap loses its marker with it — the cap bounds the instrument,
        it is not a second marker store.
        """
        records = self.data["records"]
        while len(records) > MAX_TRACKED:
            victim = min(
                records,
                key=lambda rid: (records[rid]["last"],
                                 records[rid]["first"], rid))
            del records[victim]

    def save(self) -> None:
        """Atomically persist the sidecar (temp file + os.replace + fsync).

        A crash mid-write leaves either the complete old body or the
        complete new body — never a truncated shell. The temp file lives
        in the same directory so the replace is an atomic rename. The
        body is deterministic: records sorted by id, fixed form. The
        ``*.tmp`` shadow is covered by the blanket ``*.tmp`` gitignore
        (regression genome: atomic-save shadows are publishable files).
        """
        body = json.dumps(
            {"records": {rid: {
                "count": entry["count"],
                "first": entry["first"],
                "last": entry["last"],
                "marked": entry["marked"],
            } for rid, entry in sorted(self.data["records"].items())}},
            ensure_ascii=False, indent=1, sort_keys=True)
        tmp = self.path.parent / (self.path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(body)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)


def report(sidecar) -> dict:
    """Pure read of the sidecar: the Domain 2 recurrence report.

    ``sidecar`` is a ``RecurrenceTracker`` or a path to
    ``recurrence.json``. Nothing is written: calling this twice
    returns equal dicts and leaves the sidecar byte-identical, and a
    fresh store reports empty state without minting a sidecar.

    Returns ``{"recurrences": [{"record_id", "first", "last", "span",
    "count"}], "tracked": <records under observation>,
    "marked": <marked recurrences>, "mark_count", "mark_span",
    "cap"}``. Recurrences are most recently recurring first.
    """
    tracker = (sidecar if isinstance(sidecar, RecurrenceTracker)
               else RecurrenceTracker(sidecar))
    recurrences = tracker.recurrences
    return {
        "recurrences": recurrences,
        "tracked": len(tracker.data["records"]),
        "marked": len(recurrences),
        "mark_count": MARK_COUNT,
        "mark_span": MARK_SPAN,
        "cap": MAX_TRACKED,
    }
