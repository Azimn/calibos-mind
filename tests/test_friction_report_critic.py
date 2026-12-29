"""Critic attacks on the friction audit (Domain 30, 2026-12-28).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
friction-spec-2026-12-28.md. Synthetic /tmp stores only via the
conftest autouse redirect; never the live store, never helpers
outside pytest.

Each test encodes a spec invariant the builder's suite does not
cover: classification must match the gate the deferral machinery
actually applies (effective gate, not raw bucket gate), printed
numbers must support the printed verdict (no rounding
contradictions), an impossible live view size is malformed,
unreadable-but-present sidecars (symlink loops) are not the
absent state, the availability journal's absence is named (not a
quiet zero), and a release row with no item is not
"never-fired".
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from contextlib import redirect_stdout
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


# -- fixtures ---------------------------------------------------------------

def _state(tick=200, focus=0.5, fatigue=0.5, records=None,
           expectations=None):
    needs = {need: 0.5 for need in NEEDS}
    needs["focus"] = focus
    needs["fatigue"] = fatigue
    return {
        "config": {"activation_threshold": 0.8},
        "workspace": {"records": records or [],
                      "sequence": len(records or [])},
        "engine": {"tick": tick, "needs": needs, "habits": {},
                   "preferences": {}, "narrative": {}},
        "continuity": {"commitments": {},
                       "expectations": expectations or {}},
    }


def _record(rid, tick, generated_by="voluntary", source="thought",
            **extra):
    record = {"id": rid, "tick": tick, "source": source,
              "first_person": f"ZXQCRITIC {rid} text.",
              "generated_by": generated_by}
    record.update(extra)
    return record


def _pending(eid):
    return {
        "id": eid, "proposition": "ZXQCRITIC reply comes",
        "created_tick": 100, "due_tick": 260, "confidence": 0.6,
        "source_record_ids": [], "status": "pending",
        "outcome": None, "prediction_error": None,
        "resolved_tick": None,
    }


def _item(bucket="work", status="deferred", revisit=210):
    return {
        "prompt_id": "p1", "bucket": bucket,
        "text": "ZXQCRITIC later", "urgency": "low",
        "defer_count": 1, "priority": 0.5,
        "revisit_tick": revisit, "status": status,
        "deferred_tick": 190, "reminder_id": None, "history": [],
    }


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


# -- effective gate, not raw gate -------------------------------------------
# deferrals.DeferralTracker.decide is the gate cmd_defer applies:
# effective = min(0.95, raw gate + escalation + forgotten penalty).
# A friction verdict/classification against the raw gate claims
# binding when deferral would be refused (and vice versa).

def test_forgotten_penalty_gate_not_binding():
    # Raw gate 0.55, forgotten 5 -> penalty capped 0.25 ->
    # effective gate 0.80. Weariness 0.70 meets the raw gate but
    # a first low-urgency defer is refused.
    _write_deferrals(bucket_cfg={"forgotten": 5})
    tracker = DeferralTracker(cli.DEFERRALS)
    allowed, _reason, gate = tracker.decide(
        bucket_name="work", urgency="low", weariness_value=0.70,
        defer_count=0, now_tick=200)
    assert (allowed, gate) == (False, pytest.approx(0.80))

    rep = _rep(_state(focus=1.0, fatigue=0.70))
    deferral = rep["deferral_weariness"]
    assert deferral["composed_weariness"] == pytest.approx(0.70)
    assert deferral["classification"] == "present-not-binding", (
        "binding claimed against the raw gate while the "
        "effective gate refuses the deferral")
    out = format_friction_report(rep)
    assert "effective gate 0.80" in out, out


def test_overdue_penalty_gate_not_binding():
    # No recorded forgotten count, but a deferred item already
    # past its revisit tick counts live: effective gate
    # 0.55 + 0.05 = 0.60. Weariness 0.57 is refused.
    _write_deferrals(items={"p1": _item(revisit=195)})
    tracker = DeferralTracker(cli.DEFERRALS)
    allowed, _reason, gate = tracker.decide(
        bucket_name="work", urgency="low", weariness_value=0.57,
        defer_count=0, now_tick=200)
    assert (allowed, gate) == (False, pytest.approx(0.60))

    rep = _rep(_state(focus=1.0, fatigue=0.57))
    assert rep["deferral_weariness"]["classification"] == \
        "present-not-binding"
    out = format_friction_report(rep)
    assert "effective gate 0.60" in out, out


def test_gate_cap_binding_above_raw_gate_verdict():
    # Raw gate 1.0 is capped to the 0.95 effective gate.
    # Weariness 0.97 is below the raw gate but the deferral is
    # allowed: the limit binds and the report must say so.
    _write_deferrals(bucket_cfg={"gate": 1.0})
    tracker = DeferralTracker(cli.DEFERRALS)
    allowed, _reason, gate = tracker.decide(
        bucket_name="work", urgency="low", weariness_value=0.97,
        defer_count=0, now_tick=200)
    assert (allowed, gate) == (True, pytest.approx(0.95))

    rep = _rep(_state(focus=1.0, fatigue=0.97))
    assert rep["deferral_weariness"]["classification"] == \
        "binding-now"
    out = format_friction_report(rep)
    assert "effective gate 0.95" in out, out


# -- printed numbers must support the printed verdict ------------------------
# Spec: classification is "defined mechanically from the printed
# numbers". Fixed 4dp/2dp rendering must not print equality
# beside a strict verdict (the defer-eligibility line already
# widens precision for exactly this reason).

def test_printed_threshold_supports_binding_verdict():
    # Focus a hair below the 0.35 floor: scaled > base exactly,
    # so binding-now is correct — but the printed base/scaled/
    # scale factor must not all print as equality.
    rep = _rep(_state(focus=0.34999, fatigue=0.0))
    cog = rep["cognition_admission"]
    assert cog["binding_now"] is True
    assert cog["scaled_threshold"] > cog["base_threshold"]
    out = format_friction_report(rep)
    match = re.search(
        r"base activation threshold ([0-9.]+), scaled ([0-9.]+)",
        out)
    assert match, out
    printed_base, printed_scaled = (float(match.group(1)),
                                    float(match.group(2)))
    assert printed_scaled > printed_base, (
        f"printed scaled == printed base ({printed_scaled}) "
        f"beside a binding-now verdict:\n{out}")


def test_printed_weariness_supports_gate_verdict():
    # Weariness 0.54996 against a 0.55 gate: below, exactly.
    # The printed composed weariness must not print as 0.5500
    # beside "below gate".
    _write_deferrals()
    rep = _rep(_state(focus=1.0, fatigue=0.54996))
    deferral = rep["deferral_weariness"]
    assert deferral["composed_weariness"] == pytest.approx(0.54996)
    assert deferral["classification"] == "present-not-binding"
    out = format_friction_report(rep)
    match = re.search(r"composed weariness ([0-9.]+) = max", out)
    gate = re.search(r'bucket "work": (?:default )?gate ([0-9.]+)',
                     out)
    assert match and gate, out
    assert float(match.group(1)) < float(gate.group(1)), (
        f"printed weariness {match.group(1)} is not below the "
        f"printed gate {gate.group(1)} beside a below-gate "
        f"verdict:\n{out}")


def test_printed_term_tie_names_all_max_terms():
    # Body 0.50004 vs load 0.5 (5 pending expectations / 10):
    # body alone attains the max exactly, but at 4dp both print
    # 0.5000 — a printed tie with only one term named.
    expectations = {f"e{i}": _pending(f"e{i}") for i in range(5)}
    rep = _rep(_state(focus=1.0, fatigue=0.50004,
                      expectations=expectations))
    deferral = rep["deferral_weariness"]
    assert deferral["terms"]["body"] == pytest.approx(0.50004)
    assert deferral["terms"]["load"] == pytest.approx(0.5)
    assert deferral["max_terms"] == ["body"]
    out = format_friction_report(rep)
    match = re.search(
        r"max\(body ([0-9.]+), load ([0-9.]+), "
        r"social ([0-9.]+)\); max term\(s\): ([a-z, ]+)", out)
    assert match, out
    printed = {"body": float(match.group(1)),
               "load": float(match.group(2)),
               "social": float(match.group(3))}
    named = [name.strip() for name in match.group(4).split(",")]
    printed_max = max(printed.values())
    printed_tied = [name for name, value in printed.items()
                    if value == printed_max]
    assert named == printed_tied, (
        f"printed terms {printed} tie at {printed_max} but "
        f"max term(s) names only {named}:\n{out}")


# -- impossible live view size is malformed ----------------------------------
# The builder already rejects view_size bool/negative/>records.
# A live view also cannot exceed the view limit or the available
# count, nor fall below the pinned count it always shows;
# accepting those prints ranked-admitted outside [0, room] and a
# classification from impossible numbers.

def test_view_size_above_available_rejected():
    records = [_record("r1", 1, "cartridge", source="memory"),
               _record("r2", 2),
               _record("r3", 3, source="social",
                       available_to_cognition=False)]
    with pytest.raises(ValueError):
        _rep(_state(records=records), view_size=3)


def test_view_size_below_pinned_rejected():
    records = [_record("r1", 1, "cartridge", source="memory"),
               _record("r2", 2)]
    with pytest.raises(ValueError):
        _rep(_state(records=records), view_size=0)


def test_view_size_above_view_limit_rejected():
    records = [_record(f"r{i}", i) for i in range(20)]
    with pytest.raises(ValueError):
        _rep(_state(records=records), view_size=17)


# -- symlink loops are present-but-unreadable, not absent --------------------
# Path.exists() is False for a symlink loop exactly as for a
# dangling symlink. Dangling = genuine absence (defined);
# a loop is a present, unreadable input and must fail loud,
# never read as never-fired / absent (deferrals.py's own
# tracker contract; the inbox eligibility line names it
# unavailable rather than defaulting).

def test_deferrals_symlink_loop_not_absent():
    Path(cli.DEFERRALS).symlink_to(cli.DEFERRALS)
    with pytest.raises(ValueError):
        _rep(_state())


def test_counterfactual_symlink_loop_not_absent():
    Path(cli.COUNTERFACTUAL).symlink_to(cli.COUNTERFACTUAL)
    with pytest.raises(ValueError):
        _rep(_state())


def test_availability_symlink_loop_not_absent(tmp_path):
    journal = tmp_path / "availability.json"
    journal.symlink_to(journal)
    with pytest.raises(ValueError):
        _rep(_state(), availability_path=journal)


def test_inbox_symlink_loop_not_empty(tmp_path):
    inbox = tmp_path / "inbox-loop"
    inbox.symlink_to(inbox)
    with pytest.raises(ValueError):
        _rep(_state(), inbox_path=inbox)


def test_dangling_symlinks_are_absent_defined(tmp_path):
    # The other half of the distinction: a dangling symlink is
    # genuine absence and must not become a false reject.
    Path(cli.DEFERRALS).symlink_to(tmp_path / "nope-deferrals.json")
    Path(cli.COUNTERFACTUAL).symlink_to(
        tmp_path / "nope-counterfactual.json")
    journal = tmp_path / "availability.json"
    journal.symlink_to(tmp_path / "nope-availability.json")
    rep = _rep(_state(), availability_path=journal)
    assert rep["deferral_weariness"]["present"] is False
    assert rep["deferral_weariness"]["classification"] == \
        "never-fired"
    assert rep["deliberation_bypass"]["traces_present"] is False
    assert rep["attention_allocation"][
        "availability_file_present"] is False


def test_cli_deferrals_symlink_loop_zero_stdout():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    Path(cli.DEFERRALS).symlink_to(cli.DEFERRALS)
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_friction(argparse.Namespace())
    assert buf.getvalue() == ""


# -- availability journal absence is named, not a quiet zero ------------------

def test_availability_absence_named_in_text(tmp_path):
    rep = _rep(_state(),
               availability_path=tmp_path / "availability.json")
    assert rep["attention_allocation"][
        "availability_file_present"] is False
    out = format_friction_report(rep)
    attention = [line for line in out.splitlines()
                 if "attention allocation" in line
                 or "availability" in line]
    assert any("availability" in line and "absent" in line
               for line in attention), (
        "archived-excluded count reads as a measured zero with "
        f"no journal named absent:\n{out}")


def test_availability_presence_named_in_text(tmp_path):
    journal = tmp_path / "availability.json"
    journal.write_text('{"excluded": {}}', encoding="utf-8")
    rep = _rep(_state(), availability_path=journal)
    assert rep["attention_allocation"][
        "availability_file_present"] is True
    out = format_friction_report(rep)
    assert any("availability" in line and "present" in line
               for line in out.splitlines()), out


# -- a release row with no item is not never-fired ---------------------------
# settle() keeps the released item in the items map, so a
# present sidecar with a release row and zero items is
# writer-impossible; classifying it never-fired contradicts the
# printed release count. Malformed input fails loud.

def test_release_without_item_not_never_fired():
    _write_deferrals(items={}, releases=[{
        "prompt_id": "p1", "bucket": "work", "tick": 195,
        "reason": "no longer needed", "reminder_id": None}])
    with pytest.raises(ValueError):
        _rep(_state())


# -- invariants that hold (regression anchors) --------------------------------

def test_summary_sums_to_channel_count_and_gaps_present():
    rep = _rep(_state())
    counts = rep["summary"]["by_classification"]
    assert sum(counts.values()) == rep["summary"]["channel_count"] == 6
    out = format_friction_report(rep)
    for gap in ("no cognition-threshold firing ledger exists",
                "no recovery curve is measured",
                "no latency/compute cost is measured",
                "narrated burden in thought text is not compared",
                "efficiency is not a defect",
                "no dysfunction is manufactured"):
        assert gap in out
    assert "ZXQCRITIC" not in out
    assert "ZXQCRITIC" not in repr(rep)
