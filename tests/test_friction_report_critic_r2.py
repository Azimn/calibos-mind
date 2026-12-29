"""Critic round-2 attacks on the friction audit (2026-12-28).

Re-verifies the round-1 fix classes at their edges and attacks
the adjacent classes the fixes opened:

- the release-with-zero-items fix checks only the total; the
  same writer invariant (settle() retains the item, closed is
  terminal, one release row per released item) also forbids a
  release row naming no item, a released item with no row, and
  duplicate rows — each prints self-contradicting counts;
- _path_present distinguishes absent from symlink-loop, but a
  present non-regular file (FIFO) blocks the read forever
  instead of failing loud as malformed;
- precision widening at float-adjacency extremes, and derived
  values overflowing to non-finite from finite input;
- view-size bounds at exact equality (anchors: must accept);
- effective-gate equality and the first-defer definition
  against escalation for a repeat defer (anchor: the printed
  definition must carry the classification).
"""
from __future__ import annotations

import json
import math
import os
import re
import signal
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.deferrals import DeferralTracker, default_bucket_config
from calibos_mind.friction_report import (
    format_friction_report,
    friction_report,
)
from calibos_mind.motivation import NEEDS


def _state(tick=200, focus=0.5, fatigue=0.5, records=None):
    needs = {need: 0.5 for need in NEEDS}
    needs["focus"] = focus
    needs["fatigue"] = fatigue
    return {
        "config": {"activation_threshold": 0.8},
        "workspace": {"records": records or [],
                      "sequence": len(records or [])},
        "engine": {"tick": tick, "needs": needs, "habits": {},
                   "preferences": {}, "narrative": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _record(rid, tick, generated_by="voluntary", source="thought",
            **extra):
    record = {"id": rid, "tick": tick, "source": source,
              "first_person": f"ZXQCRITIC {rid} text.",
              "generated_by": generated_by}
    record.update(extra)
    return record


def _item(bucket="work", status="deferred", revisit=210,
          defer_count=1):
    return {
        "prompt_id": "p1", "bucket": bucket,
        "text": "ZXQCRITIC later", "urgency": "low",
        "defer_count": defer_count, "priority": 0.5,
        "revisit_tick": revisit, "status": status,
        "deferred_tick": 190, "reminder_id": None, "history": [],
    }


def _release(prompt_id="p1", bucket="work", tick=195):
    return {"prompt_id": prompt_id, "bucket": bucket,
            "tick": tick, "reason": "no longer needed",
            "reminder_id": None}


def _write_deferrals(bucket_cfg=None, items=None, releases=None):
    cfg = default_bucket_config("work")
    cfg.update(bucket_cfg or {})
    Path(cli.DEFERRALS).write_text(json.dumps({
        "buckets": {"work": cfg},
        "items": items if items is not None else {"p1": _item()},
        "releases": releases or [], "decisions": [],
    }), encoding="utf-8")


def _rep(state, **kwargs):
    kwargs.setdefault("deferrals_path", cli.DEFERRALS)
    kwargs.setdefault("counterfactual_path", cli.COUNTERFACTUAL)
    kwargs.setdefault("inbox_path", cli.INBOX)
    kwargs.setdefault("availability_path",
                      cli.ARCHIVE / "availability.json")
    kwargs.setdefault("view_size", 0)
    return friction_report(state, **kwargs)


# -- release coherence: the zero-items fix generalized -----------------------
# settle() retains the released item in the items map and closed
# is terminal (defer() refuses a closed item), so exactly one
# release row exists per released item and every row names a
# released item. Anything else is writer-impossible and prints
# counts that contradict each other (releases N beside released
# by-status M, N != M) — malformed, fail loud, same contract as
# the round-1 zero-items case.

def test_release_row_naming_unknown_item_rejected():
    _write_deferrals(items={"p1": _item()},
                     releases=[_release(prompt_id="ghost")])
    with pytest.raises(ValueError):
        _rep(_state())


def test_released_item_without_release_row_rejected():
    _write_deferrals(items={"p1": _item(status="released")},
                     releases=[])
    with pytest.raises(ValueError):
        _rep(_state())


def test_duplicate_release_rows_rejected():
    _write_deferrals(items={"p1": _item(status="released")},
                     releases=[_release(), _release(tick=196)])
    with pytest.raises(ValueError):
        _rep(_state())


def test_coherent_release_accepted():
    # Anchor: the writer shape itself must not false-reject.
    _write_deferrals(items={"p1": _item(status="released")},
                     releases=[_release()])
    rep = _rep(_state(focus=1.0, fatigue=0.9))
    deferral = rep["deferral_weariness"]
    assert deferral["releases"] == 1
    assert deferral["by_status"]["released"] == 1
    assert deferral["classification"] == "binding-now"


# -- present-but-non-regular inputs fail loud, never block -------------------

def test_deferrals_fifo_not_absent_or_blocking():
    fifo = Path(cli.DEFERRALS)
    os.mkfifo(fifo)

    class _Blocked(Exception):
        pass

    def _alarm(signum, frame):
        # Not TimeoutError: that is an OSError subclass the
        # sidecar readers convert to ValueError, which would
        # mask the block as a pass.
        raise _Blocked("friction report blocked on a FIFO")

    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, 3.0)
    try:
        with pytest.raises(ValueError):
            _rep(_state())
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def test_directory_in_place_of_sidecars_rejected(tmp_path):
    # Anchor for the same class: directories already fail loud.
    Path(cli.DEFERRALS).mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError):
        _rep(_state())


# -- extreme values: derived non-finite is malformed -------------------------
# Input needs are finite (the tree check passes), but the scaled
# threshold/scale factor overflow to inf and print as numbers.
# Spec: non-finite anywhere is malformed, every printed number
# exact; a report dict carrying inf is not a measured number.

def test_extreme_needs_derived_inf_rejected():
    with pytest.raises(ValueError):
        _rep(_state(focus=-1e308, fatigue=0.0))


# -- precision widening at float adjacency (anchors) --------------------------

def test_weariness_one_ulp_below_gate_printed_below():
    _write_deferrals()
    just_below = math.nextafter(0.55, 0.0)
    rep = _rep(_state(focus=1.0, fatigue=just_below))
    assert rep["deferral_weariness"]["classification"] == \
        "present-not-binding"
    out = format_friction_report(rep)
    match = re.search(r"composed weariness ([0-9.]+) = max", out)
    gate = re.search(r'effective gate ([0-9.]+)', out)
    assert match and gate, out
    assert float(match.group(1)) < float(gate.group(1)), out


def test_focus_one_ulp_below_floor_printed_consistently():
    rep = _rep(_state(focus=math.nextafter(0.35, 0.0),
                      fatigue=0.0))
    cog = rep["cognition_admission"]
    out = format_friction_report(rep)
    match = re.search(
        r"base activation threshold ([0-9.]+), scaled ([0-9.]+)",
        out)
    assert match, out
    printed_base, printed_scaled = (float(match.group(1)),
                                    float(match.group(2)))
    # Printed order must be the exact order, whichever way the
    # float scaling lands.
    assert (printed_scaled > printed_base) == cog["binding_now"]
    assert (printed_scaled == printed_base) == \
        (cog["scaled_threshold"] == cog["base_threshold"])


# -- effective gate at equality / escalation definition (anchors) ------------

def test_weariness_exactly_at_effective_gate_binding():
    _write_deferrals(bucket_cfg={"forgotten": 5})
    tracker = DeferralTracker(cli.DEFERRALS)
    allowed, _reason, gate = tracker.decide(
        bucket_name="work", urgency="low", weariness_value=0.80,
        defer_count=0, now_tick=200)
    assert (allowed, gate) == (True, pytest.approx(0.80))
    rep = _rep(_state(focus=1.0, fatigue=0.80))
    assert rep["deferral_weariness"]["classification"] == \
        "binding-now"
    out = format_friction_report(rep)
    assert "at/above effective gate" in out, out


def test_escalation_first_defer_definition_printed():
    # A repeat defer of the open item faces escalation past the
    # threshold; the classification is defined on a first
    # low-urgency defer, and that definition must be printed
    # wherever the verdict is, so binding-now cannot be read as
    # "the open item can be re-deferred now".
    _write_deferrals(items={"p1": _item(defer_count=9)})
    tracker = DeferralTracker(cli.DEFERRALS)
    allowed, _reason, gate = tracker.decide(
        bucket_name="work", urgency="low", weariness_value=0.60,
        defer_count=9, now_tick=200)
    assert allowed is False and gate > 0.60
    rep = _rep(_state(focus=1.0, fatigue=0.60))
    assert rep["deferral_weariness"]["classification"] == \
        "binding-now"
    out = format_friction_report(rep)
    assert "first low-urgency defer" in out, out


# -- view-size bounds at exact equality (anchors: must accept) ----------------

def test_view_size_at_pinned_and_upper_bounds_accepted():
    records = [_record("r1", 1, "cartridge", source="memory"),
               _record("r2", 2),
               _record("r3", 3, source="social",
                       available_to_cognition=False)]
    # pinned 1, available 2: both equalities are possible views.
    low = _rep(_state(records=records), view_size=1)
    assert low["attention_allocation"]["ranked_admitted"] == 0
    high = _rep(_state(records=records), view_size=2)
    assert high["attention_allocation"]["classification"] == \
        "present-not-binding"


def test_view_size_at_view_limit_accepted():
    records = [_record(f"r{i}", i) for i in range(20)]
    rep = _rep(_state(records=records), view_size=16)
    assert rep["attention_allocation"]["classification"] == \
        "binding-now"
