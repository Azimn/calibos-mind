"""Goal-structure instrument — a number for Domain 17's "Goal structure".

Domain 17 (Goal structure), 2026-11-10, tick 1056, 1876 records: the
entire goal machinery was unexercised in vivo. Zero open commitments (2
total, both kept CLI test commitments), zero open expectations (21 total,
all confirmed ``inbox:pr``), engine concerns ``{}`` empty, ``unresolved``
empty, zero ``promise_made`` events in 1056 ticks / ~47 days. Behavioural
mechanisms (dormancy, shielding, wish-to-plan staging) would be dead code
against a goal population of zero. Measurement first, following the
personality-drift instrument precedent (2026-11-09): make the gap visible
and tracked, then decide on behaviour from evidence. Nothing here installs
a goal, an aspiration, a quirk, or any goal content as theater.

This is measurement, not a new behavior: it observes the goal population,
it never steers it. No commitment or expectation is created, resolved, or
re-ranked here. No cartridge or engine change. No store migration (new
sidecar only).

Design rules (mirroring personality.py):
- Sidecar ``goals.json`` (next to ``personality-drift.json``)::
    ``{"rows": [row, ...],
       "known": {"<commitment-id>": {"actor": ..., "description": ...,
                                     "kind": "authored"|"candidate",
                                     "first_tick": ...}, ...},
       "tension": {"current": <int>, "longest": <int>}}``
  A row is one observed waking tick::
    ``{"tick": <int>, "open": <int>, "oldest_open_age": <int>|null,
       "commitments": {"open": n, "overdue": n, "kept": n, "broken": n,
                       "released": n},
       "due_soon": <int>,
       "open_expectations": <int>,
       "expectations": {"pending": n, "confirmed": n, "violated": n,
                        "expired": n}}``
  ``rows`` holds the last ROW_CAP observed ticks (oldest dropped on
  append); ``known`` records every commitment id the instrument has ever
  seen, with the tick it first appeared; ``tension`` tracks the longest
  run of consecutive observed ticks with >= 1 open commitment (``open``
  = status ``open`` or ``overdue``, the engine's own ``summary()``
  definition) and the current run. No other fields, no timestamps, no
  thought text. Commitment descriptions ARE recorded in ``known`` — the
  spec requires actor + description for each detected goal — but the
  sidecar is local-only and gitignored like every other sidecar.
- The tracker is fed ONLY from the waking-tick path (``cli._run_tick``),
  right after the tick, at the same hook as the personality instrument's
  ``observe()``. Every waking tick records one row, even a tick with zero
  open commitments: a zero is data (it resets the tension run), not an
  absence. Read-only commands (``drift``, ``status``, ``review``,
  ``inbox``, ``goals``, ``think``, the ``dream`` command) and dream ticks
  NEVER write the sidecar; ``cmd_init --force`` wipes it.
- New-goal detection: the commitment id set is diffed against the ids
  already known to the sidecar. A newly-appeared id whose actor is not
  ``"self"`` is recorded as a ``candidate`` formed goal — candidate
  means non-self actor only, not proof of accidental formation (the
  frozen engine creates such commitments only from ``promise_made``
  events or event metadata, continuity.py:384,413; the CLI ``mind
  commit`` path always sets actor ``"self"``). A new commitment with
  actor ``"self"`` is recorded as ``authored``. Formation is never
  inferred from text content. A commitment that appears and disappears
  between two observations is never seen — sampling, not a defect.
- Tension span counts consecutive *observations*, not consecutive tick
  numbers: an unobserved tick carries no evidence either way, so only an
  observed tick with zero open commitments resets the current run. In
  practice every waking tick is observed, so the two coincide.
- Due-soon: an ``open`` commitment whose ``due_tick`` is within 2 ticks
  (``due_tick - tick <= 2``, no lower bound), exactly the window
  ``derive_continuity_influence`` uses for its ``commitment_due_soon``
  reason. An open commitment already past due still counts — the engine
  counts it too.
- ``report()`` is a pure read of live state + sidecar: counts and
  oldest-open age come from the live store at call time (so a commitment
  registered by ``mind intend`` shows immediately, before any tick),
  tension spans and the formed-goal history come from the sidecar. It
  returns the accumulated formed-goal list with first-seen ticks; there
  is no "reported" watermark, because the ``goals`` command itself must
  leave the sidecar byte-identical and a watermark would be a write.
  ``new_in_latest_observation`` is the delta of the most recent
  observed tick.
- Determinism: identical store evolutions yield byte-identical sidecars.
  No clock, no RNG, no model calls. (Commitment ids are store input: two
  runs that mint different ids legitimately differ.)
- Corrupt sidecar fails loud: invalid JSON (duplicate keys
  included), a non-dict top level, a missing/extra section or field
  at any level (exact documented shape; a nonexistent file, by
  contrast, is a fresh empty tracker), a non-integer count, rows
  over ROW_CAP or with non-increasing ticks, tension contradicting
  the retained rows beyond what cap eviction can explain, a known
  ``first_tick`` matching no retained row tick beyond eviction, or
  a row whose fields contradict each other (``open`` vs the status
  counts, ``due_soon`` vs ``open`` and vs the status-``open`` count,
  ``oldest_open_age`` vs ``open`` and vs ``tick``,
  ``open_expectations`` vs pending), tension beyond the
  latest-retained-tick + 1 observation bound, or known/row
  population incoherence (``len(known)`` below a retained row's
  commitment total, or more entries first seen at a row tick than
  that row's total) raises ValueError at construction. Live state
  with a non-string commitment id or a commitment created after
  the current tick likewise raises in ``observe()``/``report()``
  before any mutation or partial report; ``save()`` escapes
  non-ASCII (``ensure_ascii=True``) so even lone-surrogate text
  round-trips verbatim and a failed save never truncates. Never silent-delete, never silent-zero. (``cmd_init --force`` wipes the sidecar before
  construction, so a corrupt file can never brick a reseed.)
- Fail closed on a subject without continuity state: a report that
  silently said "0 commitments" when it could not read the store would
  be the silent-zero genome bug. ``observe()`` and ``report()`` raise
  ValueError instead.
"""
from __future__ import annotations

import json
from pathlib import Path

# Bounded history, like the personality sidecar's window.
ROW_CAP = 100

# Due-soon window in ticks, matching derive_continuity_influence.
DUE_SOON_WINDOW = 2

# The only commitment statuses the frozen engine produces.
COMMITMENT_STATUSES = ("open", "overdue", "kept", "broken", "released")

# The only expectation statuses the frozen engine produces.
EXPECTATION_STATUSES = ("pending", "confirmed", "violated", "expired")

# Statuses counting as an open commitment (engine summary() definition).
OPEN_COMMITMENT_STATUSES = ("open", "overdue")


def _is_int(value) -> bool:
    """A genuine int count: bools (an int subclass) never count."""
    return isinstance(value, int) and not isinstance(value, bool)


def _continuity_state(subject):
    """The subject's continuity state, or a loud failure.

    A missing state is not an empty goal population — it is a subject
    this instrument cannot read, and reporting zero would be the
    silent-zero genome bug.
    """
    state = getattr(getattr(subject, "continuity", None), "state", None)
    if state is None:
        raise ValueError(
            "goals instrument needs a subject with continuity state")
    return state


def _live_counts(state, tick: int) -> dict:
    """Exact goal-population counts from live continuity state.

    Shared by ``observe()`` (snapshot row) and ``report()`` (live
    reading) so the two can never drift apart in definition. Raises
    ValueError on a commitment/expectation status the frozen engine
    cannot produce — a loud failure, never a silently dropped bucket.
    """
    by_status: dict[str, int] = {s: 0 for s in COMMITMENT_STATUSES}
    oldest_created: int | None = None
    due_soon_ids: list[str] = []
    for cid, item in state.commitments.items():
        # Engine commitment ids are strings. A non-string id can
        # never round-trip through the JSON sidecar (1 and "1"
        # collide as duplicate keys; a lone int id re-detects as
        # new after reload), so refuse it here — the shared path
        # observe() and report() both take, before any mutation.
        if not isinstance(cid, str):
            raise ValueError(
                f"non-string commitment id {cid!r} (engine ids "
                f"are strings; a non-string id cannot round-trip "
                f"through the goals sidecar)")
        status = item.status
        if status not in by_status:
            raise ValueError(
                f"unknown commitment status {status!r} for {item.id!r}")
        # A commitment created after the current tick (or at a
        # negative/non-integer tick) is the same future incoherence
        # as a future first_tick/row, whatever its status: it would
        # otherwise surface as a negative oldest_open_age or count
        # in kept_share. Refuse before any count is returned.
        created = getattr(item, "created_tick", None)
        if not _is_int(created) or created < 0 or created > tick:
            raise ValueError(
                f"commitment {cid!r} created_tick {created!r} is "
                f"not a non-negative integer at or before tick "
                f"{tick}")
        by_status[status] += 1
        if status in OPEN_COMMITMENT_STATUSES:
            if oldest_created is None or item.created_tick < oldest_created:
                oldest_created = created
        if (status == "open" and item.due_tick is not None
                and item.due_tick - tick <= DUE_SOON_WINDOW):
            due_soon_ids.append(item.id)
    by_exp: dict[str, int] = {s: 0 for s in EXPECTATION_STATUSES}
    for item in state.expectations.values():
        status = item.status
        if status not in by_exp:
            raise ValueError(
                f"unknown expectation status {status!r} for {item.id!r}")
        by_exp[status] += 1
    open_count = by_status["open"] + by_status["overdue"]
    return {
        "open": open_count,
        "oldest_open_age": (None if oldest_created is None
                            else tick - oldest_created),
        "commitments": by_status,
        "due_soon": len(due_soon_ids),
        "due_soon_ids": sorted(due_soon_ids),
        "open_expectations": by_exp["pending"],
        "expectations": by_exp,
    }


class GoalTracker:
    """Goal-population sidecar (``goals.json``, local-only).

    ``data`` is ``{"rows": [...], "known": {...}, "tension": {...}}``.
    The constructor only reads the sidecar; rows move exclusively via
    ``observe()`` + ``save()`` on the waking-tick path
    (``cli._run_tick``).
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict = {"rows": [], "known": {},
                           "tension": {"current": 0, "longest": 0}}
        if self.path.exists():
            def no_duplicate_keys(pairs):
                # save() never emits duplicate keys; json's default
                # last-wins would let a second 'tension'/'kind'
                # silently override the first (critic round 1).
                obj = {}
                for key, value in pairs:
                    if key in obj:
                        raise ValueError(f"duplicate key {key!r}")
                    obj[key] = value
                return obj

            try:
                loaded = json.loads(
                    self.path.read_text(encoding="utf-8"),
                    object_pairs_hook=no_duplicate_keys)
            except ValueError as exc:
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: "
                    f"invalid JSON ({exc})"
                ) from exc
            if not isinstance(loaded, dict):
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: top level is "
                    f"not an object")
            # Exact shape: save() always writes exactly these three
            # sections. A missing section is malformed, never a fresh
            # empty population (silent zero); an extra field is
            # writer-impossible and must not be silently dropped on
            # the next save.
            if set(loaded) != {"rows", "known", "tension"}:
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: top level "
                    f"must have exactly 'rows', 'known', 'tension', "
                    f"got {sorted(loaded)}")
            rows = loaded["rows"]
            if not isinstance(rows, list):
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: 'rows' is not "
                    f"a list")
            if len(rows) > ROW_CAP:
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: {len(rows)} "
                    f"rows exceeds ROW_CAP {ROW_CAP} (save() caps "
                    f"retained rows)")
            for row in rows:
                self._validate_row(row)
            # One row per observed waking tick, tick strictly
            # increasing: duplicate/non-monotonic ticks corrupt
            # latest_observation_tick / new_in_latest_observation.
            for prev, row in zip(rows, rows[1:]):
                if row["tick"] <= prev["tick"]:
                    raise ValueError(
                        f"corrupt goals sidecar {self.path}: row "
                        f"ticks not strictly increasing "
                        f"({prev['tick']} then {row['tick']})")
            known = loaded["known"]
            if not isinstance(known, dict):
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: 'known' is not "
                    f"an object")
            for cid, entry in known.items():
                self._validate_known_entry(cid, entry)
            # observe() records a newly seen id and its snapshot row
            # in the same call at the same tick, and eviction drops
            # oldest rows first. So a first_tick must be a retained
            # row tick, except at exactly ROW_CAP rows where a
            # first_tick older than every retained row may have been
            # evicted. A first_tick in a gap between retained ticks,
            # or after the latest retained tick, can never be writer
            # output at any cap (its row would still be retained).
            row_ticks = {row["tick"] for row in rows}
            for cid, entry in known.items():
                first = entry["first_tick"]
                if first in row_ticks:
                    continue
                if (len(rows) == ROW_CAP and rows
                        and first < rows[0]["tick"]):
                    continue
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: known entry "
                    f"{cid!r} first_tick {first} matches no retained "
                    f"row tick (observe() writes the known entry and "
                    f"its row atomically at the same tick)")
            # Known/row population coherence (critic round 2),
            # enforced below ROW_CAP where the retained rows are
            # the complete observation history: observe() adds
            # every live commitment id to known in the same call
            # that writes the row, and known never shrinks, so
            # len(known) covers every retained row's total
            # commitment count; and entries first seen at a row
            # tick were live at that tick, so their count fits
            # that row's total where the row shows a population.
            # (Not cumulative across ticks: commitments may leave
            # the live ledger, so known legitimately outgrows
            # later row totals. At ROW_CAP the retained window is
            # partial and this check is not applied; a zero-total
            # row makes no population claim for the first-seen
            # count to contradict.)
            if len(rows) < ROW_CAP:
                first_seen_at: dict[int, int] = {}
                for entry in known.values():
                    first_seen_at[entry["first_tick"]] = (
                        first_seen_at.get(entry["first_tick"], 0) + 1)
                for row in rows:
                    total = sum(row["commitments"].values())
                    if len(known) < total:
                        raise ValueError(
                            f"corrupt goals sidecar {self.path}: row "
                            f"at tick {row['tick']} shows {total} "
                            f"commitments but known holds only "
                            f"{len(known)} ids (observe() records "
                            f"every live id in known in the same "
                            f"call)")
                    if (total > 0
                            and first_seen_at.get(row["tick"], 0) > total):
                        raise ValueError(
                            f"corrupt goals sidecar {self.path}: "
                            f"{first_seen_at[row['tick']]} known "
                            f"entries first seen at tick "
                            f"{row['tick']} exceed that row's "
                            f"{total} commitments (entries first "
                            f"seen at a tick were live at it)")
            tension = loaded["tension"]
            if not isinstance(tension, dict):
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: 'tension' is "
                    f"not an object")
            if set(tension) != {"current", "longest"}:
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: 'tension' "
                    f"must have exactly 'current' and 'longest', "
                    f"got {sorted(tension)}")
            for key in ("current", "longest"):
                value = tension[key]
                if not _is_int(value) or value < 0:
                    raise ValueError(
                        f"corrupt goals sidecar {self.path}: tension "
                        f"{key!r} is not a non-negative integer")
            if tension["current"] > tension["longest"]:
                raise ValueError(
                    f"corrupt goals sidecar {self.path}: tension "
                    f"'current' exceeds 'longest' (observe() maintains "
                    f"longest = max(longest, current) on every tick)")
            self._validate_tension_coherence(rows, tension)
            self.data["rows"] = [dict(row) for row in rows]
            self.data["known"] = {cid: dict(entry)
                                  for cid, entry in known.items()}
            self.data["tension"] = {"current": tension["current"],
                                    "longest": tension["longest"]}

    def _validate_tension_coherence(self, rows, tension) -> None:
        """Tension vs retained rows: writer invariants, or ValueError.

        observe() appends one row per tick and updates tension from
        that row's open count; the cap evicts oldest rows. Below
        ROW_CAP nothing was ever evicted, so tension must match the
        retained rows exactly: current = trailing consecutive open
        rows, longest = maximum open run. At exactly ROW_CAP,
        evicted history may explain a longest above every retained
        run (and a current above the trailing run only when the
        trailing run spans all retained rows); a latest zero-open
        row still forces current 0 at any cap, and longest must
        cover every retained run.
        """
        trailing = 0
        for row in reversed(rows):
            if row["open"] < 1:
                break
            trailing += 1
        longest_retained = run = 0
        for row in rows:
            run = run + 1 if row["open"] >= 1 else 0
            longest_retained = max(longest_retained, run)

        def bad(why):
            raise ValueError(
                f"corrupt goals sidecar {self.path}: tension "
                f"{tension} {why}")

        # Observation bound (critic round 2): observations are
        # distinct non-negative ticks, so with latest retained tick
        # T there were at most T + 1 observations ever (evicted
        # ones included), and no tension run can exceed that. With
        # no rows the exact-match branch below already forces 0/0.
        if rows:
            bound = rows[-1]["tick"] + 1
            if tension["current"] > bound or tension["longest"] > bound:
                bad(f"exceeds the {bound} observations possible at "
                    f"or before latest retained tick "
                    f"{rows[-1]['tick']}")

        if len(rows) < ROW_CAP:
            if tension["current"] != trailing:
                bad(f"'current' contradicts the trailing open run "
                    f"{trailing} of the retained rows (no eviction "
                    f"below ROW_CAP can explain it)")
            if tension["longest"] != longest_retained:
                bad(f"'longest' contradicts the maximum open run "
                    f"{longest_retained} of the retained rows (no "
                    f"eviction below ROW_CAP can explain it)")
        else:
            if trailing < len(rows):
                # A zero row bounds the current run inside the
                # retained window: current is exact even at cap.
                if tension["current"] != trailing:
                    bad(f"'current' contradicts the trailing open "
                        f"run {trailing} of the retained rows")
            elif tension["current"] < trailing:
                bad(f"'current' is below the trailing open run "
                    f"{trailing} spanning all retained rows")
            if tension["longest"] < longest_retained:
                bad(f"'longest' is below the maximum retained open "
                    f"run {longest_retained}")

    def _validate_row(self, row) -> None:
        """One snapshot row: exact shape, or a loud ValueError."""
        path = self.path

        def bad(why: str):
            raise ValueError(
                f"corrupt goals sidecar {path}: row {row!r} {why}")

        if not isinstance(row, dict):
            bad("is not an object")
        if set(row) != {"tick", "open", "oldest_open_age",
                        "commitments", "due_soon", "open_expectations",
                        "expectations"}:
            bad("does not have exactly the documented row fields")
        if not _is_int(row.get("tick")) or row["tick"] < 0:
            bad("has no non-negative integer 'tick'")
        if not _is_int(row.get("open")) or row["open"] < 0:
            bad("has no non-negative integer 'open'")
        age = row.get("oldest_open_age")
        if age is not None and (not _is_int(age) or age < 0):
            bad("has no null-or-non-negative-integer 'oldest_open_age'")
        by_status = row.get("commitments")
        if not isinstance(by_status, dict):
            bad("has no 'commitments' object")
        if set(by_status) != set(COMMITMENT_STATUSES):
            bad("'commitments' does not have exactly the documented "
                "status fields")
        for status in COMMITMENT_STATUSES:
            value = by_status.get(status)
            if not _is_int(value) or value < 0:
                bad(f"has no non-negative integer commitments[{status!r}]")
        if not _is_int(row.get("due_soon")) or row["due_soon"] < 0:
            bad("has no non-negative integer 'due_soon'")
        if not _is_int(row.get("open_expectations")) \
                or row["open_expectations"] < 0:
            bad("has no non-negative integer 'open_expectations'")
        by_exp = row.get("expectations")
        if not isinstance(by_exp, dict):
            bad("has no 'expectations' object")
        if set(by_exp) != set(EXPECTATION_STATUSES):
            bad("'expectations' does not have exactly the documented "
                "status fields")
        for status in EXPECTATION_STATUSES:
            value = by_exp.get(status)
            if not _is_int(value) or value < 0:
                bad(f"has no non-negative integer expectations[{status!r}]")
        # Cross-field invariants save() always produces (critic round 1):
        # a row violating any of these is a tampered or half-written
        # sidecar, not data — fail closed.
        if row["open"] != by_status["open"] + by_status["overdue"]:
            bad("'open' does not equal commitments['open'] + "
                "commitments['overdue']")
        if row["due_soon"] > row["open"]:
            bad("'due_soon' exceeds 'open'")
        if row["open_expectations"] != by_exp["pending"]:
            bad("'open_expectations' does not equal "
                "expectations['pending']")
        # Stricter invariants of the same class (critic round 2):
        # due_soon counts status "open" commitments ONLY (_live_counts
        # gates the due-soon bucket on status == "open"), so an
        # overdue-only row can never carry due_soon; oldest_open_age
        # is null exactly when no open/overdue commitment exists to
        # age, and an integer whenever one does.
        if row["due_soon"] > by_status["open"]:
            bad("'due_soon' exceeds commitments['open'] (due-soon "
                "counts status 'open' only)")
        if row["open"] == 0 and age is not None:
            bad("'oldest_open_age' is present with zero open "
                "commitments")
        if row["open"] >= 1 and age is None:
            bad("'oldest_open_age' is null with open commitments")
        # Age is tick - oldest_created and a commitment is never
        # created at a negative tick, so an age above the observation
        # tick implies a negative created tick — save() can never
        # produce it.
        if age is not None and age > row["tick"]:
            bad("'oldest_open_age' exceeds 'tick'")

    def _validate_known_entry(self, cid, entry) -> None:
        """One known-goal entry: exact shape, or a loud ValueError."""
        path = self.path

        def bad(why: str):
            raise ValueError(
                f"corrupt goals sidecar {path}: known entry {cid!r} {why}")

        if not isinstance(cid, str):
            bad("has a non-string id")
        if not isinstance(entry, dict):
            bad("is not an object")
        if set(entry) != {"actor", "description", "kind", "first_tick"}:
            bad("does not have exactly the documented entry fields")
        if not isinstance(entry.get("actor"), str):
            bad("has no string 'actor'")
        if not isinstance(entry.get("description"), str):
            bad("has no string 'description'")
        if entry.get("kind") not in ("authored", "candidate"):
            bad("has no 'kind' of 'authored' or 'candidate'")
        # Kind/actor coherence (2026-12-15): observe() is the only
        # writer of known entries and derives kind from actor exactly
        # this way, so an incoherent pair is a tampered or half-written
        # sidecar, not data. Empty/whitespace actor or description is
        # deliberately NOT rejected: the frozen engine's promise_made
        # and event-metadata commitment paths copy event source /
        # description (and metadata actor) without stripping or
        # non-emptiness checks, so the writer can produce them.
        if (entry["kind"] == "authored") != (entry["actor"] == "self"):
            bad("has kind/actor incoherence ('authored' iff actor "
                "'self', 'candidate' iff actor is not 'self')")
        if not _is_int(entry.get("first_tick")) or entry["first_tick"] < 0:
            bad("has no non-negative integer 'first_tick'")

    @property
    def rows(self) -> list:
        """A copy of the snapshot rows."""
        return [dict(row) for row in self.data["rows"]]

    @property
    def known(self) -> dict:
        """A copy of the known-goal map."""
        return {cid: dict(entry)
                for cid, entry in self.data["known"].items()}

    @property
    def tension(self) -> dict:
        """A copy of the tension spans."""
        return dict(self.data["tension"])

    def observe(self, subject, tick: int) -> bool:
        """Record one waking tick's goal-population snapshot.

        Reads the live commitment/expectation population, diffs the
        commitment id set against the ids already known (recording
        newly-appeared ids with actor, description, and kind), updates
        the tension run, and appends the snapshot row (oldest dropped
        past ROW_CAP). Always returns True: every waking tick records a
        row, even a tick with zero open commitments — a zero resets the
        tension run and is data, not an absence.
        """
        if not _is_int(tick) or tick < 0:
            raise ValueError(
                f"observe() needs a non-negative integer tick, "
                f"got {tick!r}")
        # Anything observe()+save() writes must reload: refuse a tick
        # that would make row ticks non-increasing, before mutating.
        if self.data["rows"] and tick <= self.data["rows"][-1]["tick"]:
            raise ValueError(
                f"observe() tick {tick} does not advance past the "
                f"latest observed tick "
                f"{self.data['rows'][-1]['tick']}")
        state = _continuity_state(subject)
        # _live_counts refuses non-string ids and future-created
        # commitments before anything here mutates.
        counts = _live_counts(state, tick)
        # New-goal detection: ids the sidecar has never seen. Never infer
        # formation from text content — actor alone decides the kind.
        # Kind derives from the STORED actor string, so a non-str
        # actor stringifying to "self" saves authored/"self" and
        # reloads coherently instead of bricking the next tick.
        new_known = {}
        for cid, item in state.commitments.items():
            if cid not in self.data["known"]:
                actor = str(item.actor)
                new_known[cid] = {
                    "actor": actor,
                    "description": str(item.description),
                    "kind": ("authored" if actor == "self"
                             else "candidate"),
                    "first_tick": tick,
                }
        self.data["known"].update(new_known)
        # Tension span: a run of consecutive observed ticks with >= 1
        # open commitment. An observed zero-open tick resets the run;
        # the longest run is retained.
        if counts["open"] >= 1:
            self.data["tension"]["current"] += 1
            self.data["tension"]["longest"] = max(
                self.data["tension"]["longest"],
                self.data["tension"]["current"])
        else:
            self.data["tension"]["current"] = 0
        self.data["rows"].append({
            "tick": tick,
            "open": counts["open"],
            "oldest_open_age": counts["oldest_open_age"],
            "commitments": dict(counts["commitments"]),
            "due_soon": counts["due_soon"],
            "open_expectations": counts["open_expectations"],
            "expectations": dict(counts["expectations"]),
        })
        del self.data["rows"][:-ROW_CAP]
        return True

    def save(self) -> None:
        """Write the sidecar deterministically (sorted keys, fixed form)."""
        ordered = {
            "known": {cid: self.data["known"][cid]
                      for cid in sorted(self.data["known"], key=str)},
            "rows": [{
                "commitments": {s: row["commitments"][s]
                                for s in COMMITMENT_STATUSES},
                "due_soon": row["due_soon"],
                "expectations": {s: row["expectations"][s]
                                 for s in EXPECTATION_STATUSES},
                "oldest_open_age": row["oldest_open_age"],
                "open": row["open"],
                "open_expectations": row["open_expectations"],
                "tick": row["tick"],
            } for row in self.data["rows"]],
            "tension": {"current": self.data["tension"]["current"],
                        "longest": self.data["tension"]["longest"]},
        }
        # ensure_ascii=True (critic round 2): a lone-surrogate
        # actor/description is loadable from a sidecar (\ud800
        # escape) and recordable by observe(), but ensure_ascii=False
        # UTF-8 writing raised UnicodeEncodeError mid-write and
        # truncated the existing sidecar. Escaped output reloads
        # verbatim, surrogates included; non-ASCII text changes
        # byte form (\uXXXX escapes) but reloads identical, and
        # plain-ASCII sidecars are byte-unchanged. Serialize fully
        # before touching the file, so a failed save never
        # truncates what was there.
        text = json.dumps(ordered, ensure_ascii=True, indent=1,
                          sort_keys=True)
        self.path.write_text(text, encoding="utf-8")


def report(subject, sidecar) -> dict:
    """Pure read of live state + sidecar: the Domain 17 report.

    ``sidecar`` is a ``GoalTracker`` or a path to ``goals.json``. Counts,
    oldest-open age, and due-soon ids come from the live store at call
    time; tension spans and the formed-goal history come from the
    sidecar. Nothing is written: calling this twice returns equal dicts
    and leaves the sidecar byte-identical.

    Returns ``{"tick", "commitments": {"by_status", "open",
    "oldest_open_age", "due_soon": [ids]}, "expectations": {"by_status",
    "open", "outcomes": {"confirmed", "violated", "expired"}}, "tension":
    {"current", "longest"}, "formed": [{id, kind, actor, description,
    first_tick}], "new_in_latest_observation": [...], "observed_ticks",
    "latest_observation_tick", "structure": {...}}``. ``formed`` is the
    accumulated detected set, ordered by first-seen tick;
    ``new_in_latest_observation`` is the subset first seen at the latest
    observed tick.

    ``structure`` (2026-12-15) is derived exactly from the live counts
    and the sidecar, installing no goal or behaviour: authored vs
    candidate formed counts (candidate = non-self actor, not proof of
    accidental formation), active intentions (open + overdue, the
    existing ``open`` definition), resolved total (kept + broken +
    released) with kept share (``None`` — undefined, never a quiet 0 —
    when nothing has resolved), whether an open commitment was ever
    observed (tension longest > 0, tracker-lifetime, so it survives the
    row cap), the last retained row tick with an open commitment (or
    ``None``), and ticks since the most recently formed goal (or
    ``None`` when none formed). A formed ``first_tick`` or a retained
    row tick in the future relative to the live tick is writer-domain
    incoherence and raises ValueError before any report is returned.
    Interruption/resumption is not measured: no interrupted-then-
    resumed commitment record exists.
    """
    tracker = (sidecar if isinstance(sidecar, GoalTracker)
               else GoalTracker(sidecar))
    state = _continuity_state(subject)
    tick = subject.engine.state.tick
    counts = _live_counts(state, tick)
    rows = tracker.rows
    known = tracker.known
    for cid, entry in known.items():
        if entry["first_tick"] > tick:
            raise ValueError(
                f"corrupt goals sidecar {tracker.path}: known entry "
                f"{cid!r} first_tick {entry['first_tick']} is in the "
                f"future at tick {tick}")
    for row in rows:
        if row["tick"] > tick:
            raise ValueError(
                f"corrupt goals sidecar {tracker.path}: row tick "
                f"{row['tick']} is in the future at tick {tick}")
    latest_tick = rows[-1]["tick"] if rows else None
    formed = [{
        "id": cid,
        "kind": entry["kind"],
        "actor": entry["actor"],
        "description": entry["description"],
        "first_tick": entry["first_tick"],
    } for cid, entry in sorted(known.items(),
                               key=lambda kv: (kv[1]["first_tick"], kv[0]))]
    by_status = counts["commitments"]
    resolved_total = (by_status["kept"] + by_status["broken"]
                      + by_status["released"])
    open_row_ticks = [row["tick"] for row in rows if row["open"] >= 1]
    structure = {
        "authored_formed": sum(1 for g in formed
                               if g["kind"] == "authored"),
        "candidate_formed": sum(1 for g in formed
                                if g["kind"] == "candidate"),
        "active_intentions": counts["open"],
        "resolved_total": resolved_total,
        "kept_share": (by_status["kept"] / resolved_total
                       if resolved_total else None),
        "ever_observed_open": tracker.tension["longest"] > 0,
        "last_open_tick_retained": (max(open_row_ticks)
                                    if open_row_ticks else None),
        "ticks_since_last_formed": (
            tick - max(g["first_tick"] for g in formed)
            if formed else None),
    }
    return {
        "tick": tick,
        "commitments": {
            "by_status": dict(counts["commitments"]),
            "open": counts["open"],
            "oldest_open_age": counts["oldest_open_age"],
            "due_soon": list(counts["due_soon_ids"]),
        },
        "expectations": {
            "by_status": dict(counts["expectations"]),
            "open": counts["open_expectations"],
            "outcomes": {s: counts["expectations"][s]
                         for s in ("confirmed", "violated", "expired")},
        },
        "tension": dict(tracker.tension),
        "formed": formed,
        "new_in_latest_observation": [
            g for g in formed if g["first_tick"] == latest_tick],
        "observed_ticks": len(rows),
        "latest_observation_tick": latest_tick,
        "structure": structure,
    }
