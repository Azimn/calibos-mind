"""Decisions report — the Article 14 (Decision Making) bypass evidence,
in one read-only command.

V4 Article 14 asks whether counterfactual choices reveal if a narrated
reason matters. The counterfactual sidecar (``counterfactuals.json``,
written by counterfactual.py on the waking-tick path) records each
habit bypass: the habit-chosen action and the deliberated action it
displaced. Until now it had a writer but no CLI reader, so the bypass
evidence was not inspectable without hand-reading the sidecar;
ambivalence markers likewise surfaced only as a count inside
``mind motivation``. This module builds only the instrument — a
read-only report over the two sidecars plus the current tick — and
changes no selection, retrieval, salience, or conduct outcome. It
installs no hesitation, second-guessing, or counterfactual narration:
a trace of a real selection the engine genuinely made is bookkeeping,
never bias-as-theater.

It is a reporter, not a claim: it never presents a number it did not
measure, and it never writes anything. It owns no sidecar and no state
of its own, so the regression genome's atomic-save-shadow rule is
satisfied vacuously — there is no ``.tmp`` file because there is no
write at all. Determinism: identical sidecars + tick -> byte-identical
text (pair/habit counts sorted by count then name, floats in fixed
form, no clock).

What it reads (all read-only, plain ``json.load`` — deliberately NOT
through ``CounterfactualTracker`` / ``AmbivalenceTracker``, whose
lenient loads silently drop malformed entries into an undercount):

- The counterfactual sidecar: ``{"records": [...]}``, each record
  carrying ``tick``, ``habit_key``, ``trigger_channel``,
  ``chosen_action``, ``foregone_action``, ``dominant_need``,
  ``dominant_pressure``, and ``margin`` (pressure value minus need
  value, the ambivalence sign convention). The sidecar is capped at
  the last ``COUNTERFACTUAL_CAP`` records by its writer, so "total"
  means total recorded in the sidecar, not a lifetime count — the
  report footer says so.
- The ambivalence sidecar: ``{"markers": [...]}``. Onset and near-tie
  definitions are motivation.py's, reused not reinvented: an onset is
  a marker with ``"run": "onset"`` or no ``"run"`` field at all
  (pre-consolidation markers were per-tick onsets); ``"run":
  "offset"`` markers close a run and never count as onsets; only
  onsets in the last 100 ticks count (``tick - 100 < onset_tick <=
  tick``); a near-tie is an onset with ``|margin| < 0.01`` (boundary
  0.01 excluded; the absolute value is load-bearing because margins
  are signed). ``is_near_tie`` and ``NEAR_TIE_WINDOW`` are imported
  from motivation.py so the definitions cannot drift apart. The
  marker validation below mirrors motivation.py's
  ``_read_ambivalence_markers`` field for field, extended only to
  also count total/onset/offset markers, which that reader does not
  return.

Window and rate: traces in the last 100 ticks use the same window
shape as motivation's onsets (``tick - 100 < trace_tick <= tick``).
The rate per 100 ticks is that count over the elapsed window —
``min(tick, 100)`` ticks — scaled to 100, so at tick >= 100 the rate
is the window count itself and before that it is the measured count
extrapolated over the ticks actually elapsed. At tick 0 no ticks have
elapsed and the rate is undefined, never a quiet zero; zero traces
over elapsed ticks is a real 0.00 rate. Margin min/max/mean are over
all recorded traces and are undefined when there are none.

Fail-loud discipline (regression genome: silent defaults, silent zero
on missing sections):

- Missing sidecar file (fresh store): defined empty output — "no
  counterfactual traces recorded" / ambivalence "none" with the
  absent sidecar named — never a crash and never a minted sidecar.
  A present-but-empty sidecar reports measured zeros, distinct from
  the absent case.
- Malformed sidecar (unparseable JSON — including nesting deep
  enough to exhaust the parser's recursion, which is malformed
  input, never a leaked RecursionError — a top level that is not an
  object, a present file missing its ``records``/``markers`` section,
  a section that is not a list, a non-object entry, an entry missing
  a field this report reads, wrong types, a non-finite ``margin``, a
  negative or non-integer tick, an unknown ambivalence ``run``
  value): ValueError before any report line — never a partial report
  or a quiet zero. Offset markers are skipped before validation,
  exactly as in motivation.py: they close a run and carry no
  ``margin`` field.
- A string field carrying an embedded line boundary is NOT rejected:
  the report dict keeps values verbatim and the text layer escapes
  them (conflicts.py ``_one_line`` precedent, broadened to every
  Unicode line boundary ``str.splitlines`` recognizes), so one item
  stays one line. The escape is injective: backslash itself is
  escaped first, CR and LF get distinct escapes (CRLF renders as
  both), C0/C1/DEL terminal controls (ESC, backspace, NUL, ...) and
  lone surrogates are escaped too, so a literal ``\n`` in a name
  never renders as an escaped newline and the text always encodes
  as UTF-8. A JSON integer margin too large for a float is
  malformed (ValueError), never a leaked OverflowError; the margin
  mean is computed exactly so finite margins cannot overflow it.
"""
from __future__ import annotations

import json
import math
from fractions import Fraction
from pathlib import Path

from .counterfactual import COUNTERFACTUAL_CAP
from .motivation import NEAR_TIE_WINDOW, is_near_tie

# Trace window: the last N ticks, same window as motivation's
# near-tie onsets (imported, so the two reports window identically).
WINDOW = NEAR_TIE_WINDOW

# The string fields every counterfactual record carries (the writer in
# counterfactual.py mints all of them on every record).
_TRACE_STRING_FIELDS = ("habit_key", "trigger_channel", "chosen_action",
                        "foregone_action", "dominant_need",
                        "dominant_pressure")


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # A JSON integer with hundreds of digits is finite as an int
        # but has no float margin value: malformed, not a leak.
        return False


def _safe_repr(value) -> str:
    """``repr`` for malformed-input messages that cannot itself leak:
    a deeply nested entry's repr recurses, and a many-thousand-digit
    integer's repr hits the int-to-string digit limit — both would
    replace the malformed-sidecar ValueError with the wrong error."""
    try:
        text = repr(value)
    except (RecursionError, ValueError):
        return f"<{type(value).__name__}>"
    if len(text) > 200:
        return text[:197] + "..."
    return text


def _load_sidecar(path, section: str, label: str):
    """The ``section`` list of a present sidecar, or None when absent.

    A missing file is defined output (None), never a crash and never
    a minted sidecar. A present file that is unparseable, not a JSON
    object, missing its section, or whose section is not a list is
    malformed and raises ValueError: a present sidecar without its
    section is a silent zero on missing sections, never a quiet
    empty list.
    """
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError, RecursionError) as exc:
        # RecursionError: nesting deep enough to exhaust the JSON
        # parser is malformed input, not a leaked crash (same leak
        # class as a huge-int margin's OverflowError).
        raise ValueError(
            f"malformed {label} sidecar at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"malformed {label} sidecar at {path}: expected a JSON "
            f"object, got {type(data).__name__}")
    if section not in data:
        raise ValueError(
            f"malformed {label} sidecar at {path}: '{section}' "
            f"section is missing — a present sidecar without its "
            f"section is malformed, not empty")
    raw = data[section]
    if not isinstance(raw, list):
        raise ValueError(
            f"malformed {label} sidecar at {path}: '{section}' is "
            f"not a list")
    return raw


def _read_counterfactual_traces(path):
    """Validated bypass traces, or None when the sidecar is absent.

    Every field the writer mints is validated: a record missing one,
    or carrying a wrong type, a non-finite margin, or a negative /
    non-integer tick, is malformed input that raises ValueError —
    never a skipped trace quietly undercounting the bypass evidence.
    String values are kept verbatim (embedded newlines included);
    only the text layer escapes them.
    """
    raw = _load_sidecar(path, "records", "counterfactual")
    if raw is None:
        return None
    traces = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: record "
                f"{_safe_repr(entry)} is not an object")
        tick = entry.get("tick")
        if not _is_int(tick) or tick < 0:
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: record "
                f"has no non-negative integer 'tick' (got {_safe_repr(tick)})")
        for field in _TRACE_STRING_FIELDS:
            value = entry.get(field)
            if not isinstance(value, str) or not value:
                raise ValueError(
                    f"malformed counterfactual sidecar at {path}: "
                    f"record at tick {tick} has no non-empty string "
                    f"'{field}' (got {_safe_repr(value)})")
        margin = entry.get("margin")
        if not _is_number(margin):
            raise ValueError(
                f"malformed counterfactual sidecar at {path}: record "
                f"at tick {tick} has no finite numeric 'margin' "
                f"(got {_safe_repr(margin)})")
        trace = {"tick": tick, "margin": float(margin)}
        for field in _TRACE_STRING_FIELDS:
            trace[field] = entry[field]
        traces.append(trace)
    return traces


def _read_ambivalence(path):
    """Marker counts + validated onsets, or None when absent.

    Mirrors motivation.py's ``_read_ambivalence_markers`` validation
    field for field (offset markers skipped before validation, a
    marker with no ``"run"`` field counts as an onset, an unknown
    ``"run"`` value is malformed), extended to count total, onset,
    and offset markers. Returns ``{"total", "onsets", "offsets",
    "onset_markers"}`` where onset markers carry tick/contenders/
    margin.
    """
    raw = _load_sidecar(path, "markers", "ambivalence")
    if raw is None:
        return None
    onsets = []
    offsets = 0
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: marker "
                f"{_safe_repr(entry)} is not an object")
        run = entry.get("run", "onset")
        if run == "offset":
            offsets += 1
            continue
        if run != "onset":
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: marker "
                f"with unknown 'run' value {_safe_repr(run)}")
        tick = entry.get("tick")
        if not _is_int(tick) or tick < 0:
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker has no non-negative integer 'tick' "
                f"(got {_safe_repr(tick)})")
        contenders = entry.get("contenders")
        if (not isinstance(contenders, list) or not contenders
                or not all(isinstance(c, str) and c
                           for c in contenders)):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker at tick {tick} has no non-empty string "
                f"'contenders' list (got {_safe_repr(contenders)})")
        margin = entry.get("margin")
        if not _is_number(margin):
            raise ValueError(
                f"malformed ambivalence sidecar at {path}: onset "
                f"marker at tick {tick} has no finite numeric "
                f"'margin' (got {_safe_repr(margin)})")
        onsets.append({"tick": tick,
                       "contenders": list(contenders),
                       "margin": float(margin)})
    return {"total": len(raw), "onsets": len(onsets),
            "offsets": offsets, "onset_markers": onsets}


def decisions_report(tick, *, counterfactual_path=None,
                     ambivalence_path=None) -> dict:
    """The decisions report from the current tick plus the two sidecars.

    Pure read: builds the whole report dict before anything is
    printed, so a malformed sidecar raises ValueError before any
    partial report. Nothing is written: calling this twice returns
    equal dicts and leaves every sidecar byte-identical, and a fresh
    store (both sidecars absent) reports defined empty state without
    minting a sidecar.

    Returns ``{"tick", "window", "window_elapsed_ticks",
    "counterfactual_present", "ambivalence_present", "total_traces",
    "traces_in_window", "rate_per_100_ticks", "pair_counts",
    "habit_counts", "margin_min", "margin_max", "margin_mean",
    "most_recent", "ambivalence_total_markers",
    "ambivalence_onset_markers", "ambivalence_offset_markers",
    "onsets_in_window", "near_ties_in_window"}``.
    ``rate_per_100_ticks`` is None at tick 0 (no ticks elapsed —
    undefined, never a quiet zero); the margin statistics and
    ``most_recent`` are None when no trace is recorded.
    ``pair_counts`` rows are ``{"chosen_action", "foregone_action",
    "count"}`` and ``habit_counts`` rows ``{"habit_key", "count"}``,
    each sorted by count descending then name, so identical sidecars
    give identical order. ``most_recent`` is the trace with the
    greatest tick (the later record wins a tie, matching the
    writer's append order), values verbatim.
    """
    if not _is_int(tick) or tick < 0:
        raise ValueError(
            f"malformed store: tick must be a non-negative integer, "
            f"got {_safe_repr(tick)}")
    traces = _read_counterfactual_traces(counterfactual_path)
    ambivalence = _read_ambivalence(ambivalence_path)

    cf_present = traces is not None
    traces = traces if cf_present else []
    in_window = [t for t in traces
                 if tick - WINDOW < t["tick"] <= tick]
    elapsed = min(tick, WINDOW)
    rate = (len(in_window) / elapsed * 100.0) if elapsed else None

    pair_tally: dict = {}
    habit_tally: dict = {}
    for trace in traces:
        pair = (trace["chosen_action"], trace["foregone_action"])
        pair_tally[pair] = pair_tally.get(pair, 0) + 1
        habit = trace["habit_key"]
        habit_tally[habit] = habit_tally.get(habit, 0) + 1
    pair_counts = [
        {"chosen_action": chosen, "foregone_action": foregone,
         "count": count}
        for (chosen, foregone), count in sorted(
            pair_tally.items(),
            key=lambda item: (-item[1], item[0][0], item[0][1]))]
    habit_counts = [
        {"habit_key": habit, "count": count}
        for habit, count in sorted(
            habit_tally.items(),
            key=lambda item: (-item[1], item[0]))]

    margins = [t["margin"] for t in traces]
    most_recent = None
    if traces:
        # Greatest tick; the later record wins a tie (append order).
        most_recent = max(enumerate(traces),
                          key=lambda pair: (pair[1]["tick"], pair[0]))[1]

    amb_present = ambivalence is not None
    if amb_present:
        onset_markers = ambivalence["onset_markers"]
        onsets_in_window = [m for m in onset_markers
                            if tick - WINDOW < m["tick"] <= tick]
        near_ties = sum(1 for m in onsets_in_window
                        if is_near_tie(m["margin"]))
        amb_total = ambivalence["total"]
        amb_onsets = ambivalence["onsets"]
        amb_offsets = ambivalence["offsets"]
        onsets_count = len(onsets_in_window)
    else:
        amb_total = amb_onsets = amb_offsets = 0
        onsets_count = near_ties = 0

    return {
        "tick": tick,
        "window": WINDOW,
        "window_elapsed_ticks": elapsed,
        "counterfactual_present": cf_present,
        "ambivalence_present": amb_present,
        "total_traces": len(traces),
        "traces_in_window": len(in_window),
        "rate_per_100_ticks": rate,
        "pair_counts": pair_counts,
        "habit_counts": habit_counts,
        "margin_min": min(margins) if margins else None,
        "margin_max": max(margins) if margins else None,
        # Exact rational mean: naive sum/len overflows to inf for
        # large finite margins (1.7e308 + 1.7e308), and scaled
        # division underflows subnormal ones. The mean of finite
        # margins lies within [min, max], so float() cannot overflow.
        "margin_mean": (float(sum(Fraction(m) for m in margins)
                              / len(margins))
                        if margins else None),
        "most_recent": most_recent,
        "ambivalence_total_markers": amb_total,
        "ambivalence_onset_markers": amb_onsets,
        "ambivalence_offset_markers": amb_offsets,
        "onsets_in_window": onsets_count,
        "near_ties_in_window": near_ties,
    }


# Characters that must never reach the terminal raw even though
# they are not line boundaries: bidi embedding/override/isolate
# controls and the BOM can reorder or hide rendered text exactly as
# an ESC sequence can erase it.
_FORMAT_CONTROL_ESCAPES = frozenset(
    {0x061C, 0x200E, 0x200F, 0x2028, 0x2029, 0xFEFF}
    | set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)))


def _one_line(value: str) -> str:
    """Escape a rendered field so it stays on one printable line,
    injectively: backslash is escaped first (a literal ``\\n`` in a
    name never renders as an escaped newline), LF and CR get
    distinct escapes (CRLF renders as both, never collapsed), every
    other line boundary ``str.splitlines`` recognizes (VT, FF,
    FS/GS/RS, NEL, U+2028, U+2029) plus all remaining C0/C1/DEL
    terminal controls (ESC sequences, backspace, NUL, tab) render
    as ``\\xNN``, and lone surrogates and bidi/format controls as
    ``\\uNNNN`` — so the text always UTF-8-encodes and distinct
    values render distinctly. The report dict keeps values
    verbatim; only the text layer escapes (conflicts.py
    precedent)."""
    out = []
    for ch in value:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif code < 0x20 or 0x7F <= code <= 0x9F:
            out.append(f"\\x{code:02x}")
        elif 0xD800 <= code <= 0xDFFF or code in _FORMAT_CONTROL_ESCAPES:
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    return "".join(out)


def format_decisions_report(rep: dict) -> str:
    """The report as deterministic text: identical sidecars + tick ->
    byte-identical text. One pair / habit per line, string fields
    escaped so an embedded newline cannot break the line."""
    lines = [f"decisions (tick {rep['tick']}) — read-only"]
    if not rep["counterfactual_present"]:
        lines.append(
            "  no counterfactual traces recorded — no "
            "counterfactual sidecar")
    elif rep["total_traces"] == 0:
        lines.append("  no counterfactual traces recorded")
    lines.append(
        f"  counterfactual bypass traces: {rep['total_traces']} total")
    if rep["rate_per_100_ticks"] is None:
        lines.append(
            f"  traces in last {rep['window']} ticks: "
            f"{rep['traces_in_window']} (rate per 100 ticks: "
            f"undefined — no ticks elapsed)")
    else:
        lines.append(
            f"  traces in last {rep['window']} ticks: "
            f"{rep['traces_in_window']} (rate "
            f"{rep['rate_per_100_ticks']:.2f} per 100 ticks over "
            f"{rep['window_elapsed_ticks']} elapsed window ticks)")
    if rep["pair_counts"]:
        lines.append("  chosen-vs-foregone pairs:")
        for row in rep["pair_counts"]:
            lines.append(
                f"    {_one_line(row['chosen_action'])} over "
                f"{_one_line(row['foregone_action'])}: {row['count']}")
    else:
        lines.append("  chosen-vs-foregone pairs: none")
    if rep["habit_counts"]:
        lines.append("  traces per habit:")
        for row in rep["habit_counts"]:
            lines.append(
                f"    {_one_line(row['habit_key'])}: {row['count']}")
    else:
        lines.append("  traces per habit: none")
    if rep["margin_min"] is None:
        lines.append(
            "  margin: undefined — no counterfactual traces recorded")
    else:
        lines.append(
            f"  margin: min {rep['margin_min']:.4f}, "
            f"max {rep['margin_max']:.4f}, "
            f"mean {rep['margin_mean']:.4f}")
    recent = rep["most_recent"]
    if recent is None:
        lines.append("  most recent trace: none")
    else:
        lines.append(
            f"  most recent trace: tick {recent['tick']}, habit "
            f"{_one_line(recent['habit_key'])}, chosen "
            f"{_one_line(recent['chosen_action'])}, foregone "
            f"{_one_line(recent['foregone_action'])}, margin "
            f"{recent['margin']:.4f}")
    if not rep["ambivalence_present"]:
        lines.append(
            "  ambivalence markers: none — no ambivalence sidecar")
        lines.append(
            f"  contested-margin onsets in last {rep['window']} "
            f"ticks: none — no ambivalence sidecar")
    else:
        lines.append(
            f"  ambivalence markers: "
            f"{rep['ambivalence_total_markers']} total "
            f"({rep['ambivalence_onset_markers']} onsets, "
            f"{rep['ambivalence_offset_markers']} offsets)")
        lines.append(
            f"  contested-margin onsets in last {rep['window']} "
            f"ticks: {rep['onsets_in_window']} "
            f"({rep['near_ties_in_window']} near-tie(s), "
            f"|margin| < 0.01)")
    lines.append(
        f"  note: a bypass trace records the habit-chosen action and "
        f"the deliberated action it displaced; the counterfactual "
        f"sidecar keeps only the last {COUNTERFACTUAL_CAP} traces, "
        f"so totals are recorded traces, not a lifetime count")
    return "\n".join(lines) + "\n"
