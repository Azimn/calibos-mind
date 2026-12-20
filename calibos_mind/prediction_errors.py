"""Prediction-error trace — the engine's own surprise, made visible.

Domain 21 (Error and imperfection) audit: the mind already has a real
prediction loop — ``ExpectationTracker`` (``calibos_mind/expectation.py``)
holds a per-key EMA of actual event valence and the ``_own_event`` overlay
feeds it to the frozen engine as ``expected_valence``, so the engine's
surprise becomes ``|actual - ema|`` — a function of lived history. But
that surprise is computed and consumed silently inside the engine:
nothing ever observes a failed prediction, so domain 21 check (10) "No
failed predictions" stays partial and check (15) "Errors have no
downstream consequences" has no visible error to carry consequences.

This module makes the engine's own surprise visible. It mirrors
``counterfactual.py`` exactly in shape and discipline:

- Sidecar ``prediction_errors.json``,
  ``{"records": [...], "prediction_carrying_events": N,
  "aggregate": {...}}``. One record per suprathreshold prediction
  error: ``tick``, ``key``, ``expected``, ``actual``, ``error``,
  ``n``. No store record is ever minted from this path — sidecar
  only, like counterfactual traces. ``n`` is the prediction-event
  ordinal (the 1-based count of prediction-carrying owned events so
  far) and ``prediction_carrying_events`` is the running total: both
  exist so ``mind predictions`` can report the trace rate over the
  last 100 prediction-carrying owned events exactly, from the
  sidecar alone. They carry no other semantics.
- Aggregate (2026-12-19, Domain 21): every observed error, not only
  suprathreshold traces, folds into a bounded numeric aggregate
  ``{"count": N, "sum": S, "max": M-or-null, "buckets": [b0..b4]}``
  for buckets [0,0.1) [0.1,0.2) [0.2,0.3) [0.3,0.45) [0.45,inf).
  Only the tail was retained before, so 0 traces could not
  distinguish a well-calibrated EMA from an unreachable threshold or
  an over-smooth valence stream; the aggregate makes the whole
  distribution readable without minting records or changing
  behavior (no threshold change, no staged errors — deliberately
  inserting errors would contaminate the evaluation). A legacy
  sidecar without the aggregate loads with aggregate count 0: its
  pre-aggregate events are never claimed in the distribution, whose
  window is labelled aggregate-count events since aggregate start.
  Mean/max are undefined (None / null), never a quiet zero, at
  aggregate count 0. Numbers only — no private text in the
  aggregate.
- Hook inside the existing ``_own_event_with_expectations`` overlay in
  ``expectation.py``: when a non-explicit event carries a tracker
  prediction (EMA exists for its key), compute ``error = |actual - ema|``
  with the same ``actual`` the overlay already hands the engine
  (``event.actual_valence if not None else event.valence``), using the
  pre-learn EMA captured before the engine body runs. If
  ``error >= THRESHOLD``, append the trace. The observation runs AFTER
  the engine's own body (use-then-update ordering, like ``learn``), so a
  failed event never traces, and it is strictly subordinate to the tick:
  an observation failure is swallowed (counterfactual discipline) and
  can never break a tick the pristine engine would have completed. The
  overlay already writes the expectations sidecar from ``learn()`` inside
  this same call, so a second sidecar write here is precedented, not a
  new write-site class.
- ``mind predictions``: a read-only report command (counts, trace rate
  over the last 100 prediction-carrying owned events, the aggregate
  error distribution since aggregate start, recent traces, largest
  errors). It constructs the tracker directly from the sidecar
  path — no subject, no store touch — so it never writes the sidecar and
  never mints one on a fresh store.
- No change to the frozen engine or the cartridge (fingerprint
  unchanged). Revert = delete this module + the hook lines in
  ``expectation.py`` + the ``_attach_prediction_errors`` wiring in
  ``subject.py`` + the ``cmd_predictions``/path wiring in ``cli.py`` +
  the sidecar, same as the counterfactual precedent.

Threshold calibration (measured 2026-11-14 on synthetic streams with
``ExpectationTracker`` directly, before fixing the constant; script at
/tmp/calibrate_prediction_errors.py, seeds in the CHANGELOG entry).
Valence lives in [-1, 1] (``clamp_signed``), so ``|actual - ema|`` spans
[0, 2]:

- Step stream (20 same-key events at 0.5, then 0.0): errors after the
  step are 0.5, 0.35, 0.245, 0.1715, ... — the EMA tail decays by
  (1 - 0.3) per event. Exactly one trace requires THRESHOLD in
  (0.35, 0.5]: the first error must fire, the second (0.35) must not.
- Mixed stream (6 keys, per-key random-walk valence, start U(-0.5, 0.5),
  step N(0, 0.1), clipped to [-1, 1], 600 events, seed 20261114):
  mean error 0.109, median 0.093, p90 0.224, p95 0.276, p99 0.373,
  max 0.444. Trace rates: 0.40 -> 0.34%, 0.45 -> 0.00%, 0.50 -> 0.00%.
  Seed sweep (5 seeds): at 0.45 the rate stays <= 0.17% at sigma 0.1
  and <= 3.03% at sigma 0.15; at 0.40 one sigma-0.15 seed reaches
  6.57%, over the 5% tripwire. At sigma 0.2 (a key wandering that fast
  is near-noise) even 0.50 exceeds 5% — that regime is what the
  in-vivo revert signal watches, not what the threshold is tuned for.
- Constant stream (100 same-key events at 0.3): every error exactly
  0.0 — zero traces at any threshold > 0.
- IID-uniform reference (6 keys, valence U(-1, 1) per event): mean
  error 0.517, ~54% trace rate at 0.45. Reported, not calibrated
  against: a key whose valence is pure noise carries no predictive
  signal, so its errors SHOULD trace often. The calibration target is
  temporally coherent lived events, not noise.

Chosen THRESHOLD = 0.45: above the mixed stream's p99 (0.373) and the
deterministic step-tail second error (0.35), below the 0.5 step that
must trace, with <5% on coherent streams up to sigma 0.15. A 0.50
threshold was rejected despite a lower rate: it sits exactly on the
fitness step's error, with zero margin. A 0.40 threshold was rejected:
it fails the <5% bar on a sigma-0.15 seed.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

# Calibrated threshold on |actual - ema| (see module docstring): a
# prediction error at or above this mints a trace. Must stay in
# (0.35, 0.5] — the fitness step's first error is 0.5 and its EMA-tail
# second error is 0.35, so the step traces exactly once iff the
# threshold sits strictly between them.
THRESHOLD = 0.45

# Bounded sidecar: only the most recent records are kept. A failed
# prediction is evidence for a falsification pass, not history worth
# keeping forever — and suprathreshold errors are rare (<5% of
# prediction-carrying events by the fitness window).
PREDICTION_ERROR_CAP = 128

# Default window for the trace-rate report: the last 100
# prediction-carrying owned events.
RATE_WINDOW = 100

# Aggregate bucket edges (2026-12-19): buckets are
# [0,0.1) [0.1,0.2) [0.2,0.3) [0.3,0.45) [0.45,inf). The last edge
# is THRESHOLD, so the top bucket is exactly the suprathreshold
# population (before the trace cap evicts old records).
AGGREGATE_BUCKET_EDGES = (0.1, 0.2, 0.3, THRESHOLD)
AGGREGATE_BUCKET_LABELS = (
    "[0,0.1)", "[0.1,0.2)", "[0.2,0.3)", "[0.3,0.45)", "[0.45,inf)")
_AGGREGATE_FIELDS = frozenset({"count", "sum", "max", "buckets"})
# Writer-range bound for sidecar integers — aggregate count and
# buckets and the prediction-carrying total alike
# (prospection.py's sidecar pre-scan precedent): a value past
# this has no writer, and observe() refuses to cross it.
_WRITER_INT_MAX = 2 ** 63 - 1


def _finite_number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # A JSON integer with hundreds of digits has no float value:
        # malformed, not a leaked OverflowError.
        return False


def _safe_repr(value) -> str:
    """Truncated repr for malformed-input messages that cannot
    itself leak (huge-int digit limit, deep nesting)."""
    try:
        text = repr(value)
    except (RecursionError, ValueError):
        return f"<{type(value).__name__}>"
    return text[:80]


def _is_writer_int(value) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= _WRITER_INT_MAX)


def loads_sidecar_json(text: str):
    """Parse sidecar JSON rejecting duplicate keys at any level.

    The writer never emits a duplicate key; json's default
    last-wins would silently override an earlier (possibly
    malformed) value, so every reader of this sidecar shares
    this parse (prospection.py's pre-scan precedent). Nesting
    deep enough to exhaust the parser is malformed input
    (ValueError), never a leaked RecursionError. Callers wrap
    the ValueError with their own sidecar context.
    """
    def no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(
                    f"duplicate key {key!r} — the writer emits "
                    f"each key once; last-wins would silently "
                    f"override the earlier value")
            obj[key] = value
        return obj

    try:
        return json.loads(text, object_pairs_hook=no_duplicate_keys)
    except RecursionError as exc:
        raise ValueError(
            "JSON nesting too deep — not a sidecar the writer "
            "could have produced") from exc


def empty_aggregate() -> dict:
    """The defined aggregate before any aggregate-count event."""
    return {"count": 0, "sum": 0.0, "max": None,
            "buckets": [0, 0, 0, 0, 0]}


def aggregate_bucket_index(error: float) -> int:
    """Bucket for a non-negative error; edges belong to the bucket
    above them ([0.1,0.2) holds exactly 0.1, and so on)."""
    for index, edge in enumerate(AGGREGATE_BUCKET_EDGES):
        if error < edge:
            return index
    return len(AGGREGATE_BUCKET_EDGES)


def validate_aggregate(raw, total: int, path=None, records=()) -> dict:
    """Strictly validate a stored aggregate; return it normalized.

    The one validator every reader shares (the tracker loader and
    learning.py's exact-shape reader, which prospection.py consumes
    through), so the accepted shape cannot drift between reports.
    Only writer-possible shapes pass: exactly the four fields;
    bucket counts sum to count; count never exceeds the
    prediction-carrying total (a legacy sidecar's pre-aggregate
    events are not in the distribution); mean (sum/count) within
    [0, max]; max in the highest non-empty bucket; and sum within
    the bounds those buckets plus max imply (one element is the
    max, every element lies in its bucket and at or below max).
    Bounds carry a small relative tolerance so float accumulation
    in the writer can never make its own state unreadable.

    ``records`` is the retained traces as ``(n, error)`` pairs.
    Aggregate-count events are the last ``count`` prediction
    ordinals, so a retained trace with ``total - count < n <=
    total`` is one of the distribution's own suprathreshold
    events and must cohere with it. In-window traces are the
    newest traces overall (their ordinals exceed every
    pre-aggregate ordinal), so eviction alone fixes how many
    are retained: exactly ``min(top_bucket, PREDICTION_ERROR_CAP)``
    — all of them under the cap, a full cap over it. Fewer
    means traces the writer minted and kept are missing; more
    means the top bucket dropped its own traces. Max reaches
    at least the largest retained in-window trace, and sum
    fits their contribution plus the remaining elements'
    bucket bounds — all allowing the traces' 4dp rounding (a
    recorded error is within 0.00005 of the true error the
    aggregate folded). A pre-aggregate trace
    (``n <= total - count``, e.g. every legacy trace at count 0)
    is not claimed by the distribution and is not cross-checked.
    Anything else — extra/missing keys, bool/non-finite/negative/
    wrong-typed values — raises ValueError before any report line.
    """
    where = f" at {path}" if path is not None else ""

    def bad(why):
        raise ValueError(
            f"malformed prediction-errors sidecar{where}: "
            f"aggregate {why}")

    if not isinstance(raw, dict):
        bad(f"is not an object (got {type(raw).__name__})")
    if set(raw) != _AGGREGATE_FIELDS:
        bad(f"fields {sorted(raw)} are not exactly "
            f"count/sum/max/buckets — the writer emits no other field")
    count = raw["count"]
    if not _is_writer_int(count):
        bad(f"'count' is not a non-negative integer in writer "
            f"range (got {_safe_repr(count)})")
    if count > total:
        bad(f"'count' {count} exceeds prediction-carrying events "
            f"{total} — the distribution cannot claim events the "
            f"sidecar never counted")
    buckets = raw["buckets"]
    if (not isinstance(buckets, list) or len(buckets) != 5
            or not all(_is_writer_int(b) for b in buckets)):
        bad(f"'buckets' is not five non-negative integers "
            f"(got {_safe_repr(buckets)})")
    if sum(buckets) != count:
        bad(f"bucket counts {buckets} sum to {sum(buckets)}, "
            f"not count {count}")
    total_sum = raw["sum"]
    if not _finite_number(total_sum) or float(total_sum) < 0.0:
        bad(f"'sum' is not a finite non-negative number "
            f"(got {_safe_repr(total_sum)})")
    total_sum = float(total_sum) + 0.0  # normalize -0.0
    maximum = raw["max"]
    if count == 0:
        if maximum is not None:
            bad(f"'max' must be null at count 0 — undefined, never "
                f"a quiet zero (got {_safe_repr(maximum)})")
        if total_sum != 0.0:
            bad(f"'sum' is {total_sum} at count 0")
        return empty_aggregate()
    if not _finite_number(maximum) or float(maximum) < 0.0:
        bad(f"'max' is not a finite non-negative number "
            f"(got {_safe_repr(maximum)})")
    maximum = float(maximum) + 0.0
    highest = max(i for i, b in enumerate(buckets) if b > 0)
    if aggregate_bucket_index(maximum) != highest:
        bad(f"'max' {maximum} falls in bucket "
            f"{AGGREGATE_BUCKET_LABELS[aggregate_bucket_index(maximum)]}"
            f" but the highest non-empty bucket is "
            f"{AGGREGATE_BUCKET_LABELS[highest]}")
    lows = (0.0,) + AGGREGATE_BUCKET_EDGES
    # Lower bound: one highest-bucket element is the max itself;
    # every other element is at least its bucket's low edge.
    lower = maximum + sum(
        lows[i] * buckets[i] for i in range(5)) - lows[highest]
    # Upper bound (closure): every element is at most the max and
    # at most its bucket's high edge.
    upper = sum(
        min(maximum, AGGREGATE_BUCKET_EDGES[i]) * buckets[i]
        for i in range(4)) + maximum * buckets[4]
    # Cross-validate against retained traces inside the aggregate
    # window (the last `count` prediction ordinals): each is a
    # suprathreshold event the aggregate folded, so the top
    # bucket, max, and sum must all account for it. Recorded
    # trace errors are rounded to 4dp, so the true error folded
    # into the aggregate lies within 0.00005 of the recorded one.
    in_window = [float(error) for n, error in records
                 if total - count < n <= total]
    # Converse coherence, exact in both directions: retained
    # in-window traces are the newest traces overall, so the
    # writer retains exactly min(top_bucket, cap) of them.
    # (At count 0 the window is empty and the top bucket is 0,
    # so this holds trivially; the early return above already
    # handled that shape.)
    expected_retained = min(buckets[4], PREDICTION_ERROR_CAP)
    if len(in_window) != expected_retained:
        bad(f"top bucket {AGGREGATE_BUCKET_LABELS[4]} holds "
            f"{buckets[4]} but {len(in_window)} retained "
            f"suprathreshold traces fall in the aggregate "
            f"window (ordinals {total - count + 1}..{total}); "
            f"in-window traces are the newest traces overall, "
            f"so eviction at the {PREDICTION_ERROR_CAP} cap "
            f"retains exactly {expected_retained} of them — "
            f"any other count is a shape no writer produced")
    if in_window:
        rounding = 0.00005
        for recorded in in_window:
            if recorded < THRESHOLD - rounding - 1e-9:
                bad(f"retained trace error {recorded} in the "
                    f"aggregate window is below the trace "
                    f"threshold {THRESHOLD} beyond 4dp rounding — "
                    f"no suprathreshold event folds to it")
        if maximum < max(in_window) - rounding - 1e-9:
            bad(f"'max' {maximum} sits below retained in-window "
                f"trace error {max(in_window)} beyond 4dp "
                f"rounding — the aggregate folded that event, so "
                f"its max cannot be smaller")
        if (len(in_window) == count
                and maximum > max(in_window) + rounding + 1e-9):
            bad(f"'max' {maximum} exceeds every retained trace "
                f"(largest {max(in_window)}) beyond 4dp rounding "
                f"but all {count} aggregate-count events are "
                f"retained traces — no other event could be "
                f"the max")
        # Sum bounds tightened by the traces: they contribute
        # their recorded errors (within rounding); the remaining
        # elements are the buckets with the traces removed from
        # the top bucket, each within its bucket and at/below max.
        remaining = list(buckets)
        remaining[4] -= len(in_window)
        lower = max(lower, sum(e - rounding for e in in_window)
                    + sum(lows[i] * remaining[i] for i in range(5)))
        upper = min(upper, sum(e + rounding for e in in_window)
                    + sum(min(maximum, AGGREGATE_BUCKET_EDGES[i])
                          * remaining[i] for i in range(4))
                    + maximum * remaining[4])
    tolerance = 1e-9 * max(1.0, total_sum, upper)
    if total_sum < lower - tolerance or total_sum > upper + tolerance:
        bad(f"'sum' {total_sum} over count {count} (mean "
            f"{total_sum / count}) is outside the writer-possible "
            f"range [{lower}, {upper}] implied by buckets "
            f"{buckets}, max {maximum}, and any retained "
            f"in-window traces")
    return {"count": count, "sum": total_sum, "max": maximum,
            "buckets": list(buckets)}


def aggregate_report(aggregate: dict) -> dict:
    """Report view of a validated aggregate: count, mean, max,
    buckets. Mean/max are None (undefined) at count 0."""
    count = aggregate["count"]
    return {
        "count": count,
        "mean": (aggregate["sum"] / count) if count else None,
        "max": aggregate["max"],
        "buckets": list(aggregate["buckets"]),
    }


def format_aggregate_lines(report: dict, indent: str) -> list:
    """The distribution lines every report shares, so the window
    labelling cannot drift: aggregate-count events since aggregate
    start, never lifetime / all prediction-carrying events."""
    buckets = ", ".join(
        f"{label}: {n}"
        for label, n in zip(AGGREGATE_BUCKET_LABELS, report["buckets"]))
    if report["count"] == 0:
        head = (f"{indent}error distribution since aggregate start "
                f"(0 aggregate-count events): mean undefined, max "
                f"undefined — no aggregate-count events yet")
    else:
        head = (f"{indent}error distribution since aggregate start "
                f"({report['count']} aggregate-count events): mean "
                f"{report['mean']:.4f}, max {report['max']:.4f}")
    return [head, f"{indent}  buckets {buckets}"]


class PredictionErrorTracker:
    """Bounded local sidecar for suprathreshold prediction errors.

    ``data`` is ``{"records": [...], "prediction_carrying_events": N,
    "aggregate": {...}}``, records oldest first, capped at
    PREDICTION_ERROR_CAP. The constructor only reads the sidecar;
    observations move exclusively through ``observe()`` on the
    waking-event path (the ``_own_event`` overlay). Read-only
    commands and dream ticks never write.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.records: list = []
        self.prediction_carrying_events: int = 0
        self.aggregate: dict = empty_aggregate()
        if self.path.exists():
            loaded = self._load(self.path)
            self.records = loaded["records"]
            self.prediction_carrying_events = loaded["prediction_carrying_events"]
            self.aggregate = loaded["aggregate"]

    @staticmethod
    def _load(path: Path) -> dict:
        try:
            # Shared parse: duplicate keys reject (never last-wins)
            # and deep nesting is ValueError, not RecursionError.
            raw = loads_sidecar_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(
                f"corrupt prediction-errors sidecar at {path}: {exc}") from exc
        if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
            raise ValueError(
                f"corrupt prediction-errors sidecar at {path}: "
                "expected {'records': [...], 'prediction_carrying_events': N}"
            )
        if "prediction_carrying_events" not in raw:
            raise ValueError(
                f"corrupt prediction-errors sidecar at {path}: "
                "missing 'prediction_carrying_events' section"
            )
        count = raw["prediction_carrying_events"]
        if not _is_writer_int(count):
            # Same writer bound as the aggregate integers (and
            # prospection's pre-scan): observe() refuses to
            # cross 2**63 - 1, so a stored total past it has
            # no writer and no reader may accept it.
            raise ValueError(
                f"corrupt prediction-errors sidecar at {path}: "
                f"bad 'prediction_carrying_events' value "
                f"{_safe_repr(count)} — not a non-negative "
                f"integer in writer range (the bound the "
                f"aggregate integers share)"
            )
        records: list = []
        seen_ordinals: set = set()
        for rec in raw["records"]:
            if not isinstance(rec, dict):
                raise ValueError(
                    f"corrupt prediction-errors sidecar at {path}: bad record")
            tick, key = rec.get("tick"), rec.get("key")
            expected, actual, error = (rec.get("expected"), rec.get("actual"),
                                       rec.get("error"))
            n = rec.get("n")
            if (isinstance(tick, bool) or not isinstance(tick, int)
                    or not isinstance(key, str)
                    or not _finite_number(expected)
                    or not _finite_number(actual)
                    or not _finite_number(error)
                    or isinstance(n, bool) or not isinstance(n, int)):
                raise ValueError(
                    f"corrupt prediction-errors sidecar at {path}: "
                    f"bad record for {key!r}")
            # Writer ordinals are 1..total, each assigned once
            # (learning.py's exact-shape reader enforces the
            # same; the readers must not disagree on one
            # sidecar). An ordinal past the total would also
            # escape the aggregate window cross-check.
            if not 1 <= n <= count:
                raise ValueError(
                    f"corrupt prediction-errors sidecar at {path}: "
                    f"record for {key!r} has prediction ordinal "
                    f"'n' {_safe_repr(n)} outside 1..{count} — "
                    f"observe() assigns ordinals within the "
                    f"prediction-carrying total")
            if n in seen_ordinals:
                raise ValueError(
                    f"corrupt prediction-errors sidecar at {path}: "
                    f"duplicate prediction ordinal 'n' {n} — "
                    f"observe() assigns each ordinal once")
            seen_ordinals.add(n)
            records.append({
                "tick": tick,
                "key": key,
                "expected": float(expected),
                "actual": float(actual),
                "error": float(error),
                "n": n,
            })
        # Backward compatible: a legacy sidecar without the
        # aggregate loads at aggregate count 0 — its events are
        # pre-aggregate and never claimed in the distribution. A
        # present aggregate must be exactly writer-shaped and
        # cohere with the retained traces in its window.
        retained = records[-PREDICTION_ERROR_CAP:]
        aggregate = (validate_aggregate(
                         raw["aggregate"], count, path,
                         records=[(r["n"], r["error"])
                                  for r in retained])
                     if "aggregate" in raw else empty_aggregate())
        return {
            "records": retained,
            "prediction_carrying_events": count,
            "aggregate": aggregate,
        }

    def observe(self, *, tick: int, key: str, expected: float,
                actual: float, error: float) -> bool:
        """Record one prediction-carrying owned event; trace iff suprathreshold.

        Call only for events that carried a tracker prediction (EMA
        existed for the key) — unknown-key first events and explicit
        ``expected_valence`` events never reach here; the overlay owns
        that gating. Increments the prediction-event counter, folds
        the error into the aggregate (every event, subthreshold
        included), and, when ``error >= THRESHOLD``, appends the
        trace. Saves unconditionally: the counter is data the
        report's rate denominator needs, so a below-threshold event
        still moves the sidecar (same write frequency as the
        expectations ``learn()`` in the same call). Returns True
        iff a trace was minted.
        """
        if isinstance(tick, bool) or not isinstance(tick, int):
            raise ValueError(f"bad tick for prediction-error observe: {tick!r}")
        if not isinstance(key, str):
            raise ValueError(f"bad key for prediction-error observe: {key!r}")
        if not (_finite_number(expected) and _finite_number(actual)
                and _finite_number(error)):
            raise ValueError(
                "non-finite value for prediction-error observe: "
                f"expected={expected!r} actual={actual!r} error={error!r}")
        error_value = float(error)
        if error_value < 0.0:
            # An error is |actual - expected|; a negative one has
            # no bucket and would make the aggregate unloadable.
            raise ValueError(
                f"negative error for prediction-error observe: {error!r}")
        if error_value == 0.0:
            error_value = 0.0  # normalize -0.0
        if not math.isfinite(self.aggregate["sum"] + error_value):
            # Refuse before mutating: an infinite sum would make
            # the sidecar unloadable by its own validator.
            raise ValueError(
                "aggregate sum overflow for prediction-error observe: "
                f"error={error!r}")
        bucket = aggregate_bucket_index(error_value)
        if (self.prediction_carrying_events >= _WRITER_INT_MAX
                or self.aggregate["count"] >= _WRITER_INT_MAX
                or self.aggregate["buckets"][bucket]
                >= _WRITER_INT_MAX):
            # Refuse before mutating: incrementing past the
            # writer-range bound would mint a sidecar its own
            # loader (and prospection's pre-scan) then rejects.
            raise ValueError(
                "aggregate integer bound for prediction-error "
                f"observe: total={self.prediction_carrying_events} "
                f"count={self.aggregate['count']} "
                f"bucket[{bucket}]="
                f"{self.aggregate['buckets'][bucket]}")
        self.prediction_carrying_events += 1
        aggregate = self.aggregate
        aggregate["count"] += 1
        aggregate["sum"] += error_value
        aggregate["max"] = (error_value if aggregate["max"] is None
                            else max(aggregate["max"], error_value))
        aggregate["buckets"][bucket] += 1
        traced = False
        if float(error) >= THRESHOLD:
            self.records.append({
                "tick": int(tick),
                "key": str(key),
                "expected": round(float(expected), 4),
                "actual": round(float(actual), 4),
                "error": round(float(error), 4),
                "n": self.prediction_carrying_events,
            })
            self.records = self.records[-PREDICTION_ERROR_CAP:]
            traced = True
        self.save()
        return traced

    def report(self, window: int = RATE_WINDOW) -> dict:
        """Pure-read summary for ``mind predictions``. Never writes.

        The window rate counts traces whose prediction-event ordinal
        falls in the last ``window`` prediction-carrying events. The
        rate is None (reported as "undefined", never a quiet zero) when
        no prediction-carrying event has been observed yet. The window
        is clamped to ``PREDICTION_ERROR_CAP``: the sidecar keeps only
        the newest 128 records, so a wider window could not be
        counted exactly — the cap would evict in-window traces and
        the rate would be silently diluted. The reported ``window``
        is the effective (clamped) window, so the rate is exact for
        the window reported. ``aggregate`` is the error distribution
        over aggregate-count events since aggregate start (mean/max
        None at count 0), never over all prediction-carrying
        events.
        """
        total = self.prediction_carrying_events
        w = min(window, total, PREDICTION_ERROR_CAP)
        if w == 0:
            rate = None
            window_traces = 0
        else:
            window_traces = sum(
                1 for r in self.records if r["n"] > total - w)
            rate = window_traces / w
        return {
            "prediction_carrying_events": total,
            "traces": len(self.records),
            "window": w,
            "window_traces": window_traces,
            "window_rate": rate,
            "aggregate": aggregate_report(self.aggregate),
            "recent": self.records[-5:],
            "largest": sorted(self.records, key=lambda r: -r["error"])[:5],
        }

    def reset(self) -> None:
        """Clear the sidecar (used when the store is reseeded).

        Stale failed predictions must never attach to a new
        incarnation's ticks — same bug class as the
        ambivalence/salience resets.
        """
        self.records = []
        self.prediction_carrying_events = 0
        self.aggregate = empty_aggregate()
        self.save()

    def save(self) -> None:
        # sort_keys makes the bytes deterministic: identical event
        # sequences replay to a byte-identical sidecar (record order is
        # insertion order; sort_keys sorts dict keys, not list items).
        self.path.write_text(
            json.dumps(
                {
                    "records": self.records,
                    "prediction_carrying_events": self.prediction_carrying_events,
                    "aggregate": self.aggregate,
                },
                sort_keys=True,
            ) + "\n",
            encoding="utf-8",
        )
