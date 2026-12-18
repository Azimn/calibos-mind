"""Tests for the agency report instrument (Domain 19).

Spec: goals hidden_files/agency-spec-2026-12-17.md
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

Fitness under test: seeded exact numbers (provenance classes incl.
the tick-100 window boundary and sum-to-total, commitment
actor/status/self-authored counts, prompt-expectation outcomes
incl. let-pass vs refused-stale-view separation, deferral
absent-defined vs present buckets/items/gates, weariness value
and at/above-gate verdicts at the exact gate boundary, conduct
shares and bypass counts), fresh/absent/present-empty defined
with nothing minted, malformed -> ValueError before any line with
no partial CLI output, read-only byte-identical, dream isolation,
determinism, --help lists agency.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.agency import agency_report, format_agency_report
from calibos_mind.deferrals import default_bucket_config
from calibos_mind.motivation import NEEDS


def _record(rid, tick, generated_by):
    return {"id": rid, "tick": tick, "generated_by": generated_by,
            "source": "memory"}


def _commitment(cid, actor, status, created=100, due=None,
                resolved=None):
    return {
        "id": cid, "actor": actor, "description": f"do {cid}",
        "beneficiary": "self", "created_tick": created,
        "due_tick": due, "importance": 0.5, "evidence_ids": [],
        "status": status,
        "outcome": None if status in ("open", "overdue") else "done",
        "resolved_tick": resolved,
    }


def _expectation(eid, status, outcome, created=100, due=103,
                 resolved=None):
    return {
        "id": eid, "proposition": "reply comes",
        "created_tick": created, "due_tick": due,
        "confidence": 0.6, "source_record_ids": [],
        "status": status, "outcome": outcome,
        "prediction_error": (None if status == "pending" else 0.4
                             if status == "confirmed" else 0.6),
        "resolved_tick": resolved,
    }


def _state():
    """Seeded inspect() snapshot at tick 200 with known everything.

    Weariness: focus 1.0 / fatigue 0.55 -> body term exactly 0.55;
    load (2 open commitments + 1 pending expectation + 2 inbox)
    / 10 = 0.5; social load 0 (no answered:/social contact in the
    trailing 50 ticks). Weariness is exactly the work gate 0.55.
    """
    needs = {need: 0.5 for need in NEEDS}
    needs["focus"] = 1.0
    needs["fatigue"] = 0.55
    return {
        "workspace": {"records": [
            # tick-100 boundary: excluded from the window.
            _record("r1", 100, "answered:p1@100"),
            _record("r2", 101, "answered-external:p2@101"),
            _record("r3", 200, "voluntary"),
            _record("r4", 199, "voluntary:inspection"),
            _record("r5", 50, "wake"),
            _record("r6", 150, "cognition"),
            _record("r7", 150, "body_change"),
            _record("r8", 150, "expectation:e-seeded"),
            _record("r9", 0, "cartridge"),
            _record("r10", 150, "dream-derived"),
            _record("r11", 150, "chat"),
            _record("r12", 150, "experience-42"),
            _record("r13", 150, None),
            _record("r14", 150, "mystery\nstamp"),
            _record("r15", 200, "wake"),
        ]},
        "engine": {
            "tick": 200,
            "needs": needs,
            "habits": {
                "curious_question": {
                    "key": "curious_question", "trigger": "curiosity",
                    "action": "explore", "strength": 0.72,
                    "cooldown": 0, "last_used_tick": -10000},
                "formed:curiosity:explore": {
                    "key": "formed:curiosity:explore",
                    "trigger": "curiosity", "action": "explore",
                    "strength": 0.65, "cooldown": 2,
                    "last_used_tick": 190},
                "formed:loneliness:seek_contact": {
                    "key": "formed:loneliness:seek_contact",
                    "trigger": "loneliness", "action": "seek_contact",
                    "strength": 0.649, "cooldown": 2,
                    "last_used_tick": -10000},
            },
        },
        "continuity": {
            "commitments": {
                "c-self-open": _commitment(
                    "c-self-open", "self", "open", due=210),
                "c-self-kept": _commitment(
                    "c-self-kept", "self", "kept", due=150,
                    resolved=140),
                "c-world-open": _commitment(
                    "c-world-open", "world", "overdue", due=190),
                "c-other": _commitment(
                    "c-other", "jay\nx", "released", resolved=170),
            },
            "expectations": {
                "inbox:p1": _expectation(
                    "inbox:p1", "confirmed", "answered", resolved=101),
                "inbox:p2": _expectation(
                    "inbox:p2", "confirmed", "let-pass", resolved=102),
                "inbox:p3": _expectation(
                    "inbox:p3", "confirmed", "refused-stale-view",
                    resolved=103),
                "inbox:p4": _expectation(
                    "inbox:p4", "confirmed", "lapsed", resolved=120),
                "inbox:p5": _expectation(
                    "inbox:p5", "confirmed", "deferred", resolved=104),
                "inbox:p6": _expectation(
                    "inbox:p6", "pending", None, created=150, due=260),
                "inbox:p7": _expectation(
                    "inbox:p7", "expired", None, created=0, due=50,
                    resolved=60),
                "inbox:p8": _expectation(
                    "inbox:p8", "confirmed", "weird\noutcome",
                    resolved=105),
                # Not a prompt expectation: continuity total only.
                "e-other": _expectation(
                    "e-other", "confirmed", "answered", resolved=101),
            },
        },
    }


def _deferral_item(pid, bucket, status):
    return {
        "prompt_id": pid, "bucket": bucket, "text": "later",
        "urgency": "low", "defer_count": 1, "priority": 0.5,
        "revisit_tick": 210, "status": status,
        "deferred_tick": 190, "reminder_id": None, "history": [],
    }


def _deferrals_fixture():
    return {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {
            "p1": _deferral_item("p1", "work", "deferred"),
            "p2": _deferral_item("p2", "personal", "overdue"),
            "p3": _deferral_item("p3", "work", "answered"),
            "p4": _deferral_item("p4", "work", "released"),
        },
        "releases": [{
            "prompt_id": "p4", "bucket": "work", "tick": 195,
            "reason": "no longer needed", "reminder_id": None}],
        "decisions": [{
            "tick": 190, "action": "add", "bucket": "work",
            "detail": "gate 0.55", "reason": "seeded"}],
    }


def _drift_fixture():
    first = ["approach"] * 6 + ["explore"] * 4
    second = ["approach"] * 3 + ["explore"] * 5 + ["seek_contact"] * 3
    window = [[180 + i, action]
              for i, action in enumerate(first + second)]
    return {
        "lifetime": {"approach": 9, "explore": 9, "seek_contact": 3},
        "window": window,
    }


def _trace(tick):
    return {
        "tick": tick,
        "habit_key": "formed:curiosity:ask",
        "trigger_channel": "need",
        "chosen_action": "ask",
        "foregone_action": "explore",
        "dominant_need": "curiosity",
        "dominant_pressure": "trust",
        "margin": -0.1234,
    }


def _counterfactual_fixture():
    # Last-100 window (100, 200] holds exactly 2 of the 4 traces.
    return {"records": [_trace(50), _trace(100), _trace(101),
                        _trace(200)]}


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sidecars():
    _write(cli.DEFERRALS, _deferrals_fixture())
    _write(cli.PERSONALITY_DRIFT, _drift_fixture())
    _write(cli.COUNTERFACTUAL, _counterfactual_fixture())
    for name in ("prompt-a.json", "prompt-b.json"):
        (cli.INBOX / name).write_text("{}", encoding="utf-8")


def _rep(state=None):
    return agency_report(
        _state() if state is None else state,
        deferrals_path=cli.DEFERRALS,
        drift_path=cli.PERSONALITY_DRIFT,
        counterfactual_path=cli.COUNTERFACTUAL,
        inbox_path=cli.INBOX)


def _init_store(tick=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _agency_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_agency(argparse.Namespace())
    assert rc == 0
    return buf.getvalue()


def _tree_snapshot(root: Path):
    return {str(p.relative_to(root)) for p in sorted(root.rglob("*"))
            if p.is_file()}


def _sidecar_bytes(root: Path):
    return {p.name: p.read_bytes() for p in sorted(root.iterdir())
            if p.is_file() and p.name != "mind.db"}


def _payload_bytes():
    uri = f"file:{cli.DB}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# -- fitness 1: seeded, every number exact -----------------------------------

def test_seeded_store_every_number_exact():
    _seed_sidecars()
    rep = _rep()
    assert rep["tick"] == 200
    init = rep["initiation"]
    assert init["total"] == 15
    assert init["classes"] == {
        "answered": 2, "voluntary": 2, "wake": 2, "cognition": 1,
        "body_change": 1, "expectation": 1, "cartridge": 1,
        "dream-derived": 1, "chat": 1, "echo/experience-ref": 1,
        "(none)": 1, "other": 1}
    assert sum(init["classes"].values()) == init["total"]
    # Window (100, 200]: tick 100 excluded, 101..200 included.
    assert init["window_total"] == 12
    assert init["window_classes"] == {
        "answered": 1, "voluntary": 2, "wake": 1, "cognition": 1,
        "body_change": 1, "expectation": 1, "cartridge": 0,
        "dream-derived": 1, "chat": 1, "echo/experience-ref": 1,
        "(none)": 1, "other": 1}
    assert sum(init["window_classes"].values()) == \
        init["window_total"]
    assert init["other_values"] == {"mystery\nstamp": 1}

    comms = rep["commitments"]
    assert comms["total"] == 4
    assert comms["by_actor"] == {"jay\nx": 1, "self": 2, "world": 1}
    assert comms["by_status"] == {
        "open": 1, "overdue": 1, "kept": 1, "broken": 0,
        "released": 1}
    assert comms["open"] == 2
    assert comms["self_authored_ever"] == 2
    assert comms["open_self_authored"] == 1
    assert comms["nearest_due_tick"] == 190

    prompt = rep["prompt_expectations"]
    assert prompt["continuity_total"] == 9
    assert prompt["total"] == 8
    assert prompt["by_status"] == {
        "pending": 1, "confirmed": 6, "violated": 0, "expired": 1}
    assert prompt["by_outcome"] == {
        "answered": 1, "let-pass": 1, "refused-stale-view": 1,
        "lapsed": 1, "deferred": 1, "(none)": 2}
    assert prompt["other_outcomes"] == {"weird\noutcome": 1}
    assert (sum(prompt["by_outcome"].values())
            + sum(prompt["other_outcomes"].values())) == prompt["total"]

    deferral = rep["deferral"]
    assert deferral["present"] is True
    assert deferral["open_items"] == 2
    assert deferral["total_items"] == 4
    assert deferral["by_status"] == {
        "deferred": 1, "overdue": 1, "answered": 1, "released": 1}
    assert deferral["releases"] == 1
    assert deferral["decisions"] == 1
    assert deferral["weariness"] == pytest.approx(0.55)
    assert deferral["inbox_depth"] == 2
    buckets = {b["name"]: b for b in deferral["buckets"]}
    # Exact gate boundary: weariness == work gate -> at/above.
    assert buckets["work"]["gate"] == pytest.approx(0.55)
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["work"]["open_items"] == 1
    assert buckets["work"]["default_gate"] is False
    assert buckets["personal"]["gate"] == pytest.approx(0.70)
    assert buckets["personal"]["at_or_above_gate"] is False
    assert buckets["personal"]["open_items"] == 1

    conduct = rep["conduct"]
    assert conduct["present"] is True
    assert conduct["lifetime_total"] == 21
    assert conduct["lifetime_counts"] == {
        "approach": 9, "explore": 9, "seek_contact": 3}
    assert conduct["lifetime_shares"]["approach"] == \
        pytest.approx(3 / 7)
    assert conduct["window_total"] == 21
    assert conduct["window_counts"] == conduct["lifetime_counts"]
    assert conduct["window_shares"]["seek_contact"] == \
        pytest.approx(1 / 7)
    assert conduct["formed_habits"] == 2
    assert conduct["formed_at_or_above_bypass"] == 1
    assert conduct["bypass_present"] is True
    assert conduct["bypass_total_recorded"] == 4
    assert conduct["bypass_in_last_100_ticks"] == 2

    text = format_agency_report(rep)
    assert "agency (tick 200) — read-only" in text
    assert "voluntary/wake/answered are parent-agent authored" in text
    assert "schedule initiation (cron) is external" in text
    assert "self-authored ever 2 (measured)" in text
    assert "nearest due tick 190" in text
    assert ("refused-stale-view is stale-view policy, not priority "
            "postponement; let-pass/deferred are the "
            "priority-structure outcomes") in text
    assert "current weariness 0.5500; inbox depth 2" in text
    assert 'bucket "work": gate 0.55, weariness at/above gate' in text
    assert 'bucket "personal": gate 0.70, weariness below gate' in text
    assert "self-started projects: not measured" in text
    assert "commitment-initiated action without redundant " \
           "instruction: not measured" in text
    assert "refusal cause beyond the recorded outcome is not " \
           "inferred" in text
    assert "no autonomy/disobedience claim is made" in text
    # Stored strings escaped injectively, never raw newlines.
    assert '"jay\\nx" 1' in text
    assert '"weird\\noutcome" 1' in text
    assert '"mystery\\nstamp" 1' in text
    assert "\r" not in text


def test_absent_deferrals_defined_never_fired():
    rep = _rep()
    deferral = rep["deferral"]
    assert deferral["present"] is False
    assert deferral["open_items"] is None
    assert deferral["total_items"] is None
    assert deferral["by_status"] is None
    assert deferral["releases"] is None
    assert deferral["decisions"] is None
    buckets = {b["name"]: b for b in deferral["buckets"]}
    assert buckets["work"]["gate"] == pytest.approx(0.55)
    assert buckets["work"]["default_gate"] is True
    assert buckets["work"]["open_items"] is None
    # Inbox empty here: load (2+1+0)/10 = 0.3, body 0.55 wins.
    assert deferral["weariness"] == pytest.approx(0.55)
    assert deferral["inbox_depth"] == 0
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["personal"]["at_or_above_gate"] is False
    # Absent conduct/bypass sidecars: defined none.
    assert rep["conduct"]["present"] is False
    assert rep["conduct"]["bypass_present"] is False
    text = format_agency_report(rep)
    assert ("none — no deferrals sidecar; deferral never fired / "
            "nothing minted") in text
    assert "open items undefined-as-absent, not a measured zero" \
        in text
    assert 'bucket "work": default gate 0.55' in text
    assert "no personality-drift sidecar" in text
    assert "no counterfactual sidecar" in text
    assert not cli.DEFERRALS.exists()


def test_present_empty_sidecars_measured_zeros():
    _write(cli.DEFERRALS, {
        "buckets": {}, "items": {}, "releases": [], "decisions": []})
    _write(cli.PERSONALITY_DRIFT, {"lifetime": {}, "window": []})
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep()
    assert rep["deferral"]["present"] is True
    assert rep["deferral"]["open_items"] == 0
    assert rep["deferral"]["buckets"] == []
    assert rep["conduct"]["present"] is True
    assert rep["conduct"]["lifetime_total"] == 0
    assert rep["conduct"]["lifetime_shares"] == {}
    assert rep["conduct"]["bypass_present"] is True
    assert rep["conduct"]["bypass_total_recorded"] == 0
    text = format_agency_report(rep)
    assert "0 open items" in text
    assert "personality-drift sidecar present but empty" in text
    assert "no deferrals sidecar" not in text


def test_zero_self_authored_measured_zero():
    state = _state()
    state["continuity"]["commitments"] = {
        "c1": _commitment("c1", "world", "kept", resolved=140)}
    rep = _rep(state)
    assert rep["commitments"]["self_authored_ever"] == 0
    assert rep["commitments"]["open_self_authored"] == 0
    assert rep["commitments"]["nearest_due_tick"] is None
    text = format_agency_report(rep)
    assert "self-authored ever 0 (measured)" in text
    assert "nearest due tick: none" in text


def test_other_stamp_escaping_injective():
    state = _state()
    records = state["workspace"]["records"]
    records[13]["generated_by"] = "a\nb"
    records.append(_record("r16", 150, "a\\nb"))
    rep = _rep(state)
    assert rep["initiation"]["other_values"] == {"a\nb": 1, "a\\nb": 1}
    text = format_agency_report(rep)
    assert '"a\\nb" 1' in text
    assert '"a\\\\nb" 1' in text


def test_expectation_prefix_class_bare_stamp_is_other():
    # Writer stamps "expectation:<id>"; bare "expectation" and
    # empty-id "expectation:" are writer-impossible and stay
    # visible under other, never absorbed into the class.
    state = _state()
    state["workspace"]["records"] = [
        _record("r1", 190, "expectation:inbox:p1"),
        _record("r2", 191, "expectation"),
        _record("r3", 192, "expectation:"),
    ]
    init = _rep(state)["initiation"]
    assert init["classes"]["expectation"] == 1
    assert init["classes"]["other"] == 2
    assert init["other_values"] == {"expectation": 1, "expectation:": 1}
    assert sum(init["classes"].values()) == init["total"] == 3


def test_writer_stamp_shape_discipline_all_prefix_classes():
    # Answered/experience stamps must match the full writer
    # shape, not just the prefix; a stored "(none)" stamp is
    # other (only a None stamp is the (none) class).
    state = _state()
    state["workspace"]["records"] = [
        _record("r1", 190, "answered:p1@190"),
        _record("r2", 191, "answered-external:p2@191"),
        _record("r3", 192, "answered:"),
        _record("r4", 193, "answered:@193"),
        _record("r5", 194, "answered:p5"),
        _record("r6", 195, "answered:p6@soon"),
        _record("r7", 196, "experience-42"),
        _record("r8", 197, "experience-"),
        _record("r9", 198, "experience-foo"),
        _record("r10", 199, "experience-0"),
        _record("r11", 200, "(none)"),
        _record("r12", 200, None),
    ]
    init = _rep(state)["initiation"]
    assert init["classes"]["answered"] == 2
    assert init["classes"]["echo/experience-ref"] == 1
    assert init["classes"]["(none)"] == 1
    assert init["classes"]["other"] == 8
    assert init["other_values"]["(none)"] == 1
    assert sum(init["classes"].values()) == init["total"] == 12


def test_bare_inbox_key_and_stored_none_outcome():
    # Bare "inbox:" is not a prompt expectation; a stored
    # "(none)" outcome is other-as-stored, not the None bucket.
    state = _state()
    state["continuity"]["expectations"] = {
        "inbox:p1": _expectation("inbox:p1", "pending", None),
        "inbox:": _expectation("inbox:", "pending", None),
        "inbox:p2": _expectation(
            "inbox:p2", "confirmed", "(none)", resolved=110),
    }
    prompt = _rep(state)["prompt_expectations"]
    assert prompt["continuity_total"] == 3
    assert prompt["total"] == 2
    assert prompt["by_outcome"]["(none)"] == 1
    assert prompt["other_outcomes"] == {"(none)": 1}


def test_huge_commitment_due_tick_writer_domain_exemption():
    # mind intend --due stores any int; nearest due is exact.
    # The exemption is that field only: an absurd int in an
    # unread field alongside still rejects.
    state = _state()
    state["continuity"]["commitments"] = {
        "c1": _commitment("c1", "self", "open", due=2 ** 70),
        "c2": _commitment("c2", "self", "open", due=-(2 ** 70)),
    }
    comms = _rep(state)["commitments"]
    assert comms["nearest_due_tick"] == -(2 ** 70)
    state["engine"]["zzz_probe"] = 2 ** 70
    with pytest.raises(ValueError):
        _rep(state)


def test_count_list_framing_injective_all_lists():
    # Quoted-name framing: a name embedding the separator/count
    # pattern must not collide with two separate entries, in any
    # rendered count/share list (other stamps, actors, other
    # outcomes, conduct shares).
    from calibos_mind.agency import _fmt_counts, _fmt_shares
    assert _fmt_counts({"a 1, b": 1}) != _fmt_counts({"a": 1, "b": 1})
    assert _fmt_counts({'a" 1, "b': 1}) != _fmt_counts({"a": 1, "b": 1})
    assert _fmt_shares({"a 0.5000 (1), b": 0.5},
                       {"a 0.5000 (1), b": 1}) != \
        _fmt_shares({"a": 0.5, "b": 0.5}, {"a": 1, "b": 1})
    # Actors and other outcomes through the full report.
    def actor_line(actor_map):
        state = _state()
        state["continuity"]["commitments"] = {
            f"c{i}": _commitment(f"c{i}", actor, "kept", resolved=140)
            for i, actor in enumerate(actor_map)}
        text = format_agency_report(_rep(state))
        return [ln for ln in text.splitlines() if "by actor" in ln]
    assert actor_line(["a 1, b"]) != actor_line(["a", "b"])

    def outcome_line(outcomes):
        state = _state()
        state["continuity"]["expectations"] = {
            f"inbox:p{i}": _expectation(
                f"inbox:p{i}", "confirmed", outcome, resolved=101)
            for i, outcome in enumerate(outcomes)}
        text = format_agency_report(_rep(state))
        return [ln for ln in text.splitlines()
                if "other outcomes" in ln]
    assert outcome_line(["a 1, b"]) != outcome_line(["a", "b"])


def test_non_finite_or_absurd_in_unread_field_is_malformed():
    # 1e999-style inf / absurd ints reject even where the report
    # never reads the field (whole-tree scan).
    for bad in (float("inf"), float("-inf"), float("nan"), 2 ** 64):
        state = _state()
        state["engine"]["zzz_probe"] = {"nested": [bad]}
        with pytest.raises(ValueError):
            _rep(state)


# -- fitness 2: fresh store ---------------------------------------------------

def test_fresh_store_defined_empty_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _agency_output()
    assert "agency (tick 0) — read-only" in out
    assert "no deferrals sidecar; deferral never fired" in out
    assert "self-authored ever 0 (measured)" in out
    assert "self-started projects: not measured" in out
    assert not cli.DEFERRALS.exists()
    assert _tree_snapshot(root) == before_tree


def test_cli_seeded_sidecars_exact_lines():
    _init_store(tick=200)
    _seed_sidecars()
    out = _agency_output()
    assert "agency (tick 200) — read-only" in out
    assert "inbox depth 2" in out
    assert ("counterfactual bypass traces: 4 total recorded"
            in out)


# -- fitness 3: malformed ------------------------------------------------------

def _bad_states():
    cases = {}

    def case(name, mutate):
        state = _state()
        mutate(state)
        cases[name] = state

    case("missing-workspace", lambda s: s.pop("workspace"))
    case("records-not-list",
         lambda s: s["workspace"].update(records={}))
    case("record-future-tick", lambda s: s["workspace"]["records"]
         [0].update(tick=201))
    case("record-duplicate-id", lambda s: s["workspace"]["records"]
         [1].update(id="r1"))
    case("record-empty-stamp", lambda s: s["workspace"]["records"]
         [0].update(generated_by=""))
    case("record-source-int", lambda s: s["workspace"]["records"]
         [0].update(source=3))
    case("missing-needs", lambda s: s["engine"].pop("needs"))
    case("need-bool", lambda s: s["engine"]["needs"]
         .update(fatigue=True))
    case("need-nan", lambda s: s["engine"]["needs"]
         .update(focus=float("nan")))
    case("need-missing", lambda s: s["engine"]["needs"].pop("focus"))
    case("missing-habits", lambda s: s["engine"].pop("habits"))
    case("missing-commitments",
         lambda s: s["continuity"].pop("commitments"))
    case("commitment-unknown-status", lambda s: s["continuity"]
         ["commitments"]["c-self-open"].update(status="pending"))
    case("missing-expectations",
         lambda s: s["continuity"].pop("expectations"))
    case("expectation-unknown-status", lambda s: s["continuity"]
         ["expectations"]["inbox:p1"].update(status="open"))
    case("tick-bool", lambda s: s["engine"].update(tick=True))
    return cases


def test_malformed_state_raises_value_error():
    _seed_sidecars()
    for name, state in _bad_states().items():
        with pytest.raises(ValueError, match="malformed"):
            _rep(state)


def _bad_sidecars():
    deferrals = _deferrals_fixture()
    cases = [
        (cli.DEFERRALS, "{not json"),
        (cli.DEFERRALS, '{"buckets": {}, "buckets": {},'
                        ' "items": {}, "releases": [],'
                        ' "decisions": []}'),
        (cli.DEFERRALS, json.dumps({"buckets": {}, "items": {}})),
        (cli.PERSONALITY_DRIFT, "{not json"),
        (cli.PERSONALITY_DRIFT,
         '{"lifetime": {}, "lifetime": {}, "window": []}'),
        (cli.PERSONALITY_DRIFT, json.dumps(
            {"lifetime": {"fly": 1}, "window": [[200, "fly"]]})),
        (cli.COUNTERFACTUAL, "{not json"),
        (cli.COUNTERFACTUAL,
         '{"records": [], "records": []}'),
        (cli.COUNTERFACTUAL, json.dumps(
            {"records": [_trace(201)]})),
    ]
    bad_item = copy.deepcopy(deferrals)
    bad_item["items"]["p1"]["status"] = "parked"
    cases.append((cli.DEFERRALS, json.dumps(bad_item)))
    future_item = copy.deepcopy(deferrals)
    future_item["items"]["p1"]["deferred_tick"] = 201
    future_item["items"]["p1"]["revisit_tick"] = 210
    cases.append((cli.DEFERRALS, json.dumps(future_item)))
    bad_gate = copy.deepcopy(deferrals)
    bad_gate["buckets"]["work"]["gate"] = 1.5
    cases.append((cli.DEFERRALS, json.dumps(bad_gate)))
    return cases


def test_malformed_sidecar_raises_value_error():
    for path, text in _bad_sidecars():
        _seed_sidecars()
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="malformed|corrupt"):
            _rep()


def test_malformed_raises_before_any_cli_output(capsys):
    _init_store(tick=200)
    _seed_sidecars()
    capsys.readouterr()
    cli.DEFERRALS.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        cli.cmd_agency(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_missing_raw_section_raises_before_any_cli_output(capsys):
    _init_store(tick=200)
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        del payload["continuity"]["commitments"]
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    capsys.readouterr()
    with pytest.raises(ValueError, match="malformed store"):
        cli.cmd_agency(argparse.Namespace())
    assert capsys.readouterr().out == ""


# -- fitness 4+5: read-only, dream, determinism --------------------------------

def test_readonly_sweep_byte_identical():
    _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)
    out1 = _agency_output()
    out2 = _agency_output()
    assert out1 == out2
    assert _payload_bytes() == before_payload
    assert _tree_snapshot(root) == before_tree
    assert not any(name.endswith(".tmp") for name in before_tree)
    assert _sidecar_bytes(root) == before_sidecars


def test_report_repeatable_and_order_independent():
    _seed_sidecars()
    rep1 = _rep()
    state = _state()
    for section in ("commitments", "expectations"):
        items = list(state["continuity"][section].items())
        state["continuity"][section] = dict(reversed(items))
    state["workspace"]["records"] = list(
        reversed(state["workspace"]["records"]))
    rep2 = _rep(state)
    assert rep1 == rep2
    assert format_agency_report(rep1) == format_agency_report(rep2)


def test_dream_ticks_leave_report_untouched():
    subject = _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)

    def _rep_live():
        return agency_report(
            cli._subject().inspect(),
            deferrals_path=cli.DEFERRALS,
            drift_path=cli.PERSONALITY_DRIFT,
            counterfactual_path=cli.COUNTERFACTUAL,
            inbox_path=cli.INBOX)

    before = _rep_live()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    after = _rep_live()
    # Dream isolation (learning/access precedent): dream ticks may
    # legitimately mint dream-process records (dream-derived echo
    # resurfacing, endogenous body_change), and only those — tick,
    # commitments, prompt expectations, deferral/weariness,
    # conduct, and every other provenance class (no parent-agent
    # or cognition initiation while asleep) are unchanged.
    assert after["tick"] == before["tick"]
    for section in ("commitments", "prompt_expectations",
                    "deferral", "conduct"):
        assert after[section] == before[section], section
    dream_classes = ("dream-derived", "body_change")
    delta = sum(
        after["initiation"]["classes"][name]
        - before["initiation"]["classes"][name]
        for name in dream_classes)
    assert delta >= 0
    assert after["initiation"]["total"] == \
        before["initiation"]["total"] + delta
    for name, count in before["initiation"]["classes"].items():
        if name not in dream_classes:
            assert after["initiation"]["classes"][name] == count


# -- fitness 6: CLI surface -----------------------------------------------------

def test_help_lists_agency(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "agency" in capsys.readouterr().out


def test_no_shadowing_cmd_agency():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_agency(") == 1
    assert src.count('add_parser("agency"') == 1
