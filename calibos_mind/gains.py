"""Affect-gain firing ledger (Domain 10, Affect and emotion).

Spec: research/specs/spec-gain-firings-ledger-2026-12-08.md

The state-congruent and mood-residue retrieval gains are view-time
only and leave no trace: after a tick, nothing records whether either
gain fired, on which records, or how often. The Dec 8 cycle-3 probe
found the affect-to-memory link rests on mechanism-only evidence —
the state-congruent gain fires on 68 store records but admitted none
at tick 1510, and the mood-residue gain has fired on 0 records in vivo
since shipping Nov 3. Without a firing record, "never fired" is an
absence of evidence, not evidence. This module is the instrument that
converts it into a checkable rate. It is diagnostic instrumentation,
not a behavior change: it tunes no gain, threshold, or rate.

Design rules (mirroring mood.py / recurrence.py):
- Sidecar ``gain_firings.json`` (local-only, gitignored)::
    ``{"ticks": [{"tick": <int>,
                  "firings": [{"id": <record id>,
                               "gains": ["state-congruent",
                                         "mood-residue"]}],
                  "near_miss": {"state-congruent": <int>,
                                "mood-residue": <int>}}]}``
  One entry per waking tick on which >= 1 admitted record carried a
  gain: the tick, the admitted records that fired with which gain(s),
  and — as context — the count per gain of boosted records in the
  ranked set that were NOT admitted. A record on which both gains fire
  gets one entry naming both gains, never a double entry.
- The ledger is written ONLY from the waking-tick path
  (``cli._run_tick``), and ONLY when >= 1 admitted record carries a
  gain. Quiet ticks — and ticks whose boosted records all near-miss —
  write nothing and mint no sidecar. The gate lives at the _run_tick
  call site, not in ``observe()``: observe() records whatever it is
  given, so a zero-firing tick with near-miss counts is representable
  (and unit-tested) even though the tick path never writes one. The
  near-miss-only fitness case is therefore tested at the observe
  level; the tick-path test pins that such a tick writes nothing.
- No changes to the ranking in ``workspace.view()`` or to either gain
  function. The waking-tick path re-derives the boosts for admitted
  records by calling the gain functions with the provider values the
  observed view ranked on — read from the view's own side-channel
  (``_last_view_*`` / ``_last_ranked_ids``, plain-data copies taken
  at build time; spec amendment 2026-12-08, critic round 3) — exactly
  as an external probe would (``derive_tick_gains`` below). Every boost
  decision goes through ``state_congruent_boost_for`` /
  ``mood_residue_boost_for`` — the firing rule is never reimplemented,
  so the ledger and the gains cannot drift apart. The side-channel
  changes nothing about ranking, nothing about what ``view()``
  returns, and nothing about either gain function.
- Timing (read this before hand-checking a logged id): the ledger hook
  runs at the END of ``_run_tick``, after the recurrence block — so a
  quiet tick's explicitly built view is the one observed — and it
  re-derives the gains from the OBSERVED view's own side-channel
  (``workspace._last_view_*`` / ``_last_ranked_ids``): the provider
  values ``view()`` read during that build, as plain-data copies, and
  the ranked record-id set. A hand check re-derives the same way —
  with the view-time felt levels / residues / fast deviations, over
  the view-time ranked set — so a logged id always carried its gain
  at that tick. (Critic round 2, 2026-12-08: the round-1 hook always
  read post-update providers and logged a firing for a record that
  carried no gain when the heartbeat's view ranked it — the spec's
  own revert signal, verbatim. Critic round 3, same day: the round-2
  fix's pre-heartbeat snapshot could not be exact for fast
  deviations, which move inside the heartbeat's event steps — it
  logged a firing for a record unsettled at view time and missed a
  firing settled at view time — and the hook-time store re-derivation
  counted a thought minted after the view was built as a near-miss.
  The spec was amended the same day to authorize this minimal
  read-only side-channel in the established ``_last_view_ids`` /
  ``_last_near_miss_ids`` pattern; the hook reads the side-channel
  instead of any re-derivation. The pre-heartbeat snapshot call is
  retained in ``_run_tick`` — the round-2 critic battery pins the
  snapshot + view provider-call sequence as a premise, and the read
  is side-effect-free — but the hook no longer consumes it.) The
  near-miss set is the ranked set: every eligible
  (``available_to_cognition`` and not archived), non-admitted record
  in the view-time ranked set — dedupe-losers and cap-excluded
  records included, since they were ranked and lost the admission
  race — judged with the same view-time providers, so a near-miss
  likewise carried its gain when the view ranked it. A record minted
  after the view was built is not in the ranked set and is never
  counted. ``_last_near_miss_ids`` is NOT the near-miss set here: it
  covers only the familiarity window (``ranked[:32]``), while the
  spec defines near-miss over the full ranked set.
- Read-only commands (``drift``, ``status``, ``mood``, ``stakes``,
  ``gains``, ...) and dream ticks never write the ledger and never
  mint the sidecar. ``mind init --force`` wipes it.
- ``mind gains`` is a read-only report: total firings per gain, most
  recent firings (tick, record id, gain), firings-per-100-ticks rate,
  near-miss totals, and the current would-be counts (records that
  would fire if fast deviations settled, as ``mind mood`` reports
  them). Fresh store: defined output, no sidecar minted.
- Corrupt sidecar fails loud: invalid JSON, a non-dict top level, a
  missing/non-list ``ticks`` section, an entry missing tick/id/gain,
  an unknown gain name, a non-integer or negative tick, a negative
  near-miss count, or ticks out of order raises ValueError at
  construction. Never silent-delete, never silent-zero.
  (``cmd_init --force`` wipes the sidecar before construction, so a
  corrupt file can never brick a reseed.)
- Determinism: identical tick sequences produce a byte-identical
  sidecar. No clock, no RNG in the observe or report path.
- Atomic save via ``<sidecar>.tmp`` + ``os.replace`` (the blanket
  ``*.tmp`` gitignore covers the shadow; regression genome).
- Engine + cartridge byte-identical (no engine or cartridge change).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from .mood import MOOD_BOOST, mood_residue_boost_for
from .statecongruence import STATE_CONGRUENT_BOOST, state_congruent_boost_for

# The two affect gains, in spec order. The ledger names gains, never
# the earning need/pressure: the gain is flat +0.5 either way, and the
# earning concept is recoverable from the record + provider state.
GAIN_STATE_CONGRUENT = "state-congruent"
GAIN_MOOD_RESIDUE = "mood-residue"
GAINS = (GAIN_STATE_CONGRUENT, GAIN_MOOD_RESIDUE)

# How many of the most recent firings the report shows.
RECENT_LIMIT = 10


def _is_int(value) -> bool:
    """A genuine int: bools (an int subclass) never count."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    """A genuine finite number: bools (an int subclass) never count."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _validate_gains_list(gains, where: str) -> list:
    """A firing's gain list: non-empty, known names only, no duplicates."""
    if not isinstance(gains, list) or not gains:
        raise ValueError(f"corrupt gain-firings sidecar: {where} has no "
                         f"non-empty list of gain names")
    seen = set()
    for gain in gains:
        if gain not in GAINS:
            raise ValueError(f"corrupt gain-firings sidecar: {where} names "
                             f"unknown gain {gain!r}")
        if gain in seen:
            raise ValueError(f"corrupt gain-firings sidecar: {where} names "
                             f"gain {gain!r} twice")
        seen.add(gain)
    return [g for g in GAINS if g in seen]


def _validate_near_miss(near_miss, where: str) -> dict:
    """A tick's near-miss counts: exactly one non-negative int per gain."""
    if not isinstance(near_miss, dict):
        raise ValueError(f"corrupt gain-firings sidecar: {where} "
                         f"'near_miss' is not an object")
    for gain in GAINS:
        if gain not in near_miss:
            raise ValueError(f"corrupt gain-firings sidecar: {where} "
                             f"'near_miss' is missing gain {gain!r}")
    for gain, count in near_miss.items():
        if gain not in GAINS:
            raise ValueError(f"corrupt gain-firings sidecar: {where} "
                             f"'near_miss' names unknown gain {gain!r}")
        if not _is_int(count) or count < 0:
            raise ValueError(f"corrupt gain-firings sidecar: {where} "
                             f"'near_miss' count for {gain!r} is not a "
                             f"non-negative integer")
    return {gain: near_miss[gain] for gain in GAINS}


def _validate_entry(entry, where: str) -> dict:
    """One tick entry: exact shape, or loud. Returns a canonical copy."""
    if not isinstance(entry, dict):
        raise ValueError(f"corrupt gain-firings sidecar: {where} entry is "
                         f"not an object")
    tick = entry.get("tick")
    if not _is_int(tick) or tick < 0:
        raise ValueError(f"corrupt gain-firings sidecar: {where} entry has "
                         f"no non-negative integer 'tick'")
    firings = entry.get("firings")
    if not isinstance(firings, list):
        raise ValueError(f"corrupt gain-firings sidecar: {where} entry for "
                         f"tick {tick} has no 'firings' list")
    seen_ids = set()
    clean_firings = []
    for firing in firings:
        if not isinstance(firing, dict):
            raise ValueError(f"corrupt gain-firings sidecar: {where} entry "
                             f"for tick {tick} has a firing that is not an "
                             f"object")
        rid = firing.get("id")
        if not isinstance(rid, str) or not rid:
            raise ValueError(f"corrupt gain-firings sidecar: {where} entry "
                             f"for tick {tick} has a firing with no "
                             f"non-empty string 'id'")
        if rid in seen_ids:
            raise ValueError(f"corrupt gain-firings sidecar: {where} entry "
                             f"for tick {tick} lists record {rid!r} twice")
        seen_ids.add(rid)
        gains = _validate_gains_list(
            firing.get("gains"),
            f"{where} entry for tick {tick}, record {rid!r}")
        clean_firings.append({"id": rid, "gains": gains})
    near_miss = _validate_near_miss(
        entry.get("near_miss"), f"{where} entry for tick {tick}")
    return {"tick": tick, "firings": clean_firings, "near_miss": near_miss}


class GainLedger:
    """Affect-gain firing ledger sidecar (``gain_firings.json``).

    ``data`` is ``{"ticks": [entry]}`` with one entry per firing tick
    (see module docstring). The constructor only reads the sidecar;
    entries move exclusively via ``observe()`` + ``save()`` on the
    waking-tick path (``cli._run_tick``).
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict = {"ticks": []}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError as exc:
                raise ValueError(
                    f"corrupt gain-firings sidecar {self.path}: "
                    f"invalid JSON ({exc})"
                ) from exc
            if not isinstance(loaded, dict):
                raise ValueError(
                    f"corrupt gain-firings sidecar {self.path}: top level "
                    f"is not an object")
            ticks = loaded.get("ticks")
            if ticks is None:
                raise ValueError(
                    f"corrupt gain-firings sidecar {self.path}: missing "
                    f"'ticks' section")
            if not isinstance(ticks, list):
                raise ValueError(
                    f"corrupt gain-firings sidecar {self.path}: 'ticks' "
                    f"is not a list")
            entries = [_validate_entry(entry, str(self.path))
                       for entry in ticks]
            for prev, cur in zip(entries, entries[1:]):
                if cur["tick"] <= prev["tick"]:
                    raise ValueError(
                        f"corrupt gain-firings sidecar {self.path}: ticks "
                        f"are not strictly increasing "
                        f"({prev['tick']} then {cur['tick']}) — one entry "
                        f"per tick, appended in tick order")
            self.data["ticks"] = entries

    @property
    def entries(self) -> list:
        """A copy of the tick entries, in tick order."""
        return [{"tick": e["tick"],
                 "firings": [dict(f) for f in e["firings"]],
                 "near_miss": dict(e["near_miss"])}
                for e in self.data["ticks"]]

    def totals(self) -> dict:
        """Total admitted firings per gain, over all recorded ticks."""
        out = {gain: 0 for gain in GAINS}
        for entry in self.data["ticks"]:
            for firing in entry["firings"]:
                for gain in firing["gains"]:
                    out[gain] += 1
        return out

    def near_miss_totals(self) -> dict:
        """Total near-miss boosted records per gain, over recorded ticks."""
        out = {gain: 0 for gain in GAINS}
        for entry in self.data["ticks"]:
            for gain in GAINS:
                out[gain] += entry["near_miss"][gain]
        return out

    def recent(self, limit: int = RECENT_LIMIT) -> list:
        """Most recent firings, newest first: {"tick", "id", "gains"}.

        Within a tick, firings keep view order. ``limit`` bounds the
        rows; 0 returns none.
        """
        rows = []
        if limit <= 0:
            return rows
        for entry in reversed(self.data["ticks"]):
            for firing in entry["firings"]:
                rows.append({"tick": entry["tick"], "id": firing["id"],
                             "gains": list(firing["gains"])})
                if len(rows) >= limit:
                    return rows
        return rows

    def observe(self, tick, firings, near_miss) -> bool:
        """Record one waking tick's affect-gain firings.

        ``tick`` is the engine tick that admitted them; ``firings`` is
        a list of ``{"id", "gains"}`` for admitted records carrying a
        gain (in view order); ``near_miss`` is the per-gain count of
        boosted records in the ranked set that were NOT admitted.
        ``firings`` may be empty — a zero-firing tick with near-miss
        counts is representable here (the tick path never writes one:
        the >= 1 admitted firing gate lives at the _run_tick call
        site, not in observe()). Returns True: an observed tick always
        moves the sidecar, so the caller saves. A call with a tick at
        or before the last recorded tick raises ValueError — one entry
        per tick, appended in tick order; a duplicate or out-of-order
        observation is a bug, never a second admission. Validation
        runs BEFORE any mutation: a raising observe() leaves the
        ledger untouched (fail-atomic).
        """
        if not _is_int(tick) or tick < 0:
            raise ValueError(
                f"observe() needs a non-negative integer tick, got {tick!r}")
        if self.data["ticks"] and tick <= self.data["ticks"][-1]["tick"]:
            raise ValueError(
                f"observe() needs a tick after the last recorded tick "
                f"({self.data['ticks'][-1]['tick']}), got {tick}")
        entry = _validate_entry(
            {"tick": tick, "firings": firings, "near_miss": near_miss},
            "observe()")
        self.data["ticks"].append(entry)
        return True

    def save(self) -> None:
        """Atomically persist the sidecar (temp file + os.replace + fsync).

        A crash mid-write leaves either the complete old body or the
        complete new body — never a truncated shell. The temp file lives
        in the same directory so the replace is an atomic rename. The
        body is deterministic: ticks in tick order, firings in view
        order, gains in spec order, fixed form. The ``*.tmp`` shadow
        is covered by the blanket ``*.tmp`` gitignore (regression
        genome: atomic-save shadows are publishable files).
        """
        body = json.dumps(
            {"ticks": self.data["ticks"]},
            ensure_ascii=False, indent=1, sort_keys=True)
        tmp = self.path.parent / (self.path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(body)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)


def _firing_gains(record, felt_levels, residues, fast_deviations) -> list:
    """The gain names firing for one record, in spec order.

    Each gain is probed through its own pure function — the firing
    rule is never reimplemented here, so this list and the gains
    themselves cannot drift apart. A record firing neither returns [].
    """
    gains = []
    if state_congruent_boost_for(record, felt_levels) \
            == STATE_CONGRUENT_BOOST:
        gains.append(GAIN_STATE_CONGRUENT)
    if mood_residue_boost_for(record, residues, fast_deviations) \
            == MOOD_BOOST:
        gains.append(GAIN_MOOD_RESIDUE)
    return gains


def derive_tick_gains(records, admitted_ids, archived_ids, felt_levels,
                      residues, fast_deviations, ranked_ids=None):
    """Re-derive both affect gains over the store for one tick.

    ``records`` is every record in the store; ``admitted_ids`` the ids
    in the tick's view, in view order; ``archived_ids`` the ids
    excluded from cognition; ``felt_levels`` / ``residues`` /
    ``fast_deviations`` the provider values the observed view ranked
    on (the view's side-channel copies, never the hook-time live
    values — None where a provider is absent: the gain functions
    define that as zero gain, never a silent default); ``ranked_ids``
    the record ids in the view's ranked set, in rank order (the
    view's ``_last_ranked_ids`` side-channel). ``ranked_ids`` is None
    only for direct unit calls, where every store record is a
    near-miss candidate — the tick path always passes the view's
    ranked set, so a record minted after the view was built is never
    counted as a near-miss (critic round 2, B2: it was never ranked).
    Returns ``(firings, near_miss)``:

    - ``firings``: ``[{"id", "gains"}]`` for admitted records carrying
      a nonzero gain, in view order. A record firing both gains gets
      one entry naming both.
    - ``near_miss``: ``{gain: count}`` of eligible records carrying
      that gain that were NOT admitted — the ranked set that lost the
      admission race. Eligible mirrors ``view()``: ``available_to_
      cognition`` and not archived. Pinned records are always admitted,
      so they never near-miss; dedupe-losers and cap-excluded records
      DO near-miss, since they were ranked and lost. Records missing
      from the store (a stale admitted or ranked id) are skipped,
      never counted.
    No writes, no clock, no RNG; identical inputs give identical
    outputs.
    """
    records = list(records)
    by_id = {}
    for record in records:
        rid = getattr(record, "id", None)
        if rid is not None:
            by_id.setdefault(rid, record)
    admitted_set = set()
    firings = []
    for rid in admitted_ids:
        if rid in admitted_set:
            # One view holds each id once; a repeated id in one
            # observation is a duplicate, never a second firing.
            continue
        admitted_set.add(rid)
        record = by_id.get(rid)
        if record is None:
            continue
        gains = _firing_gains(record, felt_levels, residues,
                              fast_deviations)
        if gains:
            firings.append({"id": rid, "gains": gains})
    archived = set(archived_ids) if archived_ids is not None else set()
    near_miss = {gain: 0 for gain in GAINS}
    if ranked_ids is None:
        candidates = records
    else:
        # The view-time ranked set only: a record minted after the
        # view was built is absent here and can never near-miss.
        # Stale ranked ids (no longer in the store) are skipped.
        candidates = [by_id[rid] for rid in ranked_ids if rid in by_id]
    for record in candidates:
        rid = getattr(record, "id", None)
        if rid is None or rid in admitted_set:
            continue
        if not getattr(record, "available_to_cognition", True):
            continue
        if rid in archived:
            continue
        for gain in _firing_gains(record, felt_levels, residues,
                                  fast_deviations):
            near_miss[gain] += 1
    return firings, near_miss


def gains_report(ledger, mood_rep, current_tick) -> dict:
    """Build the gain-firing observability report dict (pure read).

    ``ledger`` is a ``GainLedger`` (or None: no sidecar yet — the
    defined empty state, never a quiet zero); ``mood_rep`` is a
    ``mood.mood_report`` dict (or None: no mood state at all — the
    would-be counts are unavailable, not zero); ``current_tick`` is
    the engine tick at report time, the rate's denominator.

    - ``totals``: admitted firings per gain, over all recorded ticks.
    - ``rates_per_100_ticks``: firings per 100 ticks elapsed
      (``total / current_tick * 100``); None per gain when no ticks
      have elapsed — a rate over zero ticks is undefined, never a
      quiet zero.
    - ``recent``: the most recent firings, newest first (see
      ``GainLedger.recent``).
    - ``near_miss_totals``: boosted-but-never-admitted records per
      gain, over recorded ticks.
    - ``would_be``: the mood gain's current latent reach, as
      ``mind mood`` reports it — per-pressure counts plus the total
      would-be record count. No mood state renders the counts
      unavailable, not zero.
    No writes, no clock, no RNG; identical inputs give an identical
    dict.
    """
    entries = ledger.entries if ledger is not None else []
    totals = ledger.totals() if ledger is not None else {
        gain: 0 for gain in GAINS}
    near_miss_totals = (ledger.near_miss_totals()
                        if ledger is not None else {gain: 0 for gain in GAINS})
    if current_tick and current_tick > 0:
        rates = {gain: totals[gain] / current_tick * 100.0
                 for gain in GAINS}
    else:
        rates = {gain: None for gain in GAINS}
    if mood_rep is None:
        would_be = {"has_mood_state": False, "counts": {},
                    "total_records": 0}
    else:
        would_be = {
            "has_mood_state": mood_rep["has_mood_state"],
            "counts": dict(mood_rep["would_be_counts"]),
            "total_records": len(mood_rep["would_be_boosted"]),
        }
    return {
        "has_ledger": ledger is not None,
        "ticks_recorded": len(entries),
        "first_tick": entries[0]["tick"] if entries else None,
        "last_tick": entries[-1]["tick"] if entries else None,
        "current_tick": current_tick,
        "totals": totals,
        "rates_per_100_ticks": rates,
        "near_miss_totals": near_miss_totals,
        "recent": ledger.recent() if ledger is not None else [],
        "would_be": would_be,
    }


def format_gains_report(rep: dict) -> str:
    """Render a gains report dict as deterministic text.

    Deterministic: identical dicts give byte-identical text. Empty
    states are explicit lines, never quiet zeros: no ledger, no
    firings, no ticks elapsed, no near-misses, no would-be records,
    no mood state.
    """
    lines = ["gains — read-only"]
    if not rep["has_ledger"]:
        lines.append("  no ledger — no gain firings recorded yet")
    else:
        first = rep["first_tick"]
        last = rep["last_tick"]
        lines.append(f"  ledger: {rep['ticks_recorded']} firing tick(s) "
                     f"recorded (ticks {first}–{last} of "
                     f"{rep['current_tick']} elapsed)")
    if any(rep["totals"].values()):
        lines.append("  totals: " + ", ".join(
            f"{gain} {rep['totals'][gain]}" for gain in GAINS))
    else:
        lines.append("  totals: none recorded")
    rates = rep["rates_per_100_ticks"]
    if any(rate is not None for rate in rates.values()):
        lines.append("  rate per 100 ticks: " + ", ".join(
            f"{gain} {rates[gain]:.2f}" for gain in GAINS))
    else:
        lines.append("  rate per 100 ticks: undefined — no ticks elapsed")
    if rep["has_ledger"]:
        lines.append("  near-miss boosted records (never admitted): "
                     + ", ".join(
                         f"{gain} {rep['near_miss_totals'][gain]}"
                         for gain in GAINS))
    if rep["recent"]:
        lines.append("  most recent firings:")
        for row in rep["recent"]:
            lines.append(f"    tick {row['tick']} {row['id']} "
                         f"({', '.join(row['gains'])})")
    else:
        lines.append("  most recent firings: none")
    would_be = rep["would_be"]
    if not would_be["has_mood_state"]:
        lines.append("  would-be boosted if fast deviations settled "
                     "(mood): no mood state — no mood tracker configured")
    elif not would_be["counts"]:
        lines.append("  would-be boosted if fast deviations settled "
                     "(mood): none")
    else:
        lines.append("  would-be boosted if fast deviations settled "
                     f"(mood): {would_be['total_records']} record(s)")
        for pressure in sorted(would_be["counts"], key=str):
            lines.append(f"    {pressure}: {would_be['counts'][pressure]}")
    return "\n".join(lines) + "\n"
