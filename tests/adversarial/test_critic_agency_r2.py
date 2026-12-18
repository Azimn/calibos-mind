"""Critic round-2 attacks on the agency report instrument.

Re-verifies round-1 fixes (expectation: prefix class, quoted
count/share framing, whole-tree non-finite/absurd-int scan with CLI
zero stdout) and attacks adjacent classes: other writer stamps,
framing injectivity edges, scan holes/boundaries, malformed shapes
adjacent to round-1 passes, weariness/gate boundary, absent vs
present deferrals, sum-to-total under odd stamps.

Every objection is a test. Synthetic stores only via the conftest
autouse redirect; no undo call anywhere; nothing outside pytest.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.agency import agency_report, format_agency_report
from calibos_mind.deferrals import default_bucket_config
from calibos_mind.motivation import NEEDS


def _record(rid, tick, generated_by, source="memory"):
    return {"id": rid, "tick": tick, "generated_by": generated_by,
            "source": source}


def _commitment(cid, actor="self", status="open", due=None,
                created=100, resolved=None):
    return {
        "id": cid, "actor": actor, "description": f"do {cid}",
        "beneficiary": "self", "created_tick": created,
        "due_tick": due, "importance": 0.5, "evidence_ids": [],
        "status": status,
        "outcome": None if status in ("open", "overdue") else "done",
        "resolved_tick": resolved,
    }


def _expectation(eid, status, outcome, created=100, due=260,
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


def _state(records=(), tick=200):
    needs = {need: 0.5 for need in NEEDS}
    return {
        "workspace": {"records": list(records)},
        "engine": {"tick": tick, "needs": needs, "habits": {}},
        "continuity": {"commitments": {}, "expectations": {}},
    }


def _rep(state):
    return agency_report(
        state,
        deferrals_path=cli.DEFERRALS,
        drift_path=cli.PERSONALITY_DRIFT,
        counterfactual_path=cli.COUNTERFACTUAL,
        inbox_path=cli.INBOX)


# -- round-1 fix 1 re-verification + adjacent classifier stamps --------------

def test_r1_expectation_fix_holds_and_bare_stamps_stay_other():
    state = _state([
        _record("r1", 190, "expectation:inbox:p1"),
        _record("r2", 191, "expectation"),
        _record("r3", 192, "expectation:"),
    ])
    init = _rep(state)["initiation"]
    assert init["classes"]["expectation"] == 1
    assert init["other_values"] == {"expectation": 1, "expectation:": 1}
    assert sum(init["classes"].values()) == init["total"] == 3


def test_writer_stamp_inventory_sums_to_total():
    # Every stamp a writer actually emits (wrapper cli/provider/
    # subject + engine endogenous/runtime), plus near-misses that
    # must stay visible under other, never absorbed into a class.
    stamps = [
        "answered:p1@190", "answered-external:p2@191",
        "voluntary", "voluntary:inspection", "wake", "cognition",
        "body_change", "expectation:inbox:p1", "cartridge",
        "dream-derived", "chat", "experience-42", None,
        # other-as-stored writer stamps (no named class in spec):
        "commitment:c1", "concern:prospective:x", "attention",
        # near-misses of named classes:
        "Wake", " wake", "voluntary:inspection:x", "chat:x",
        "cognition:x", "experience", "expectationx:y", "wake:now",
    ]
    state = _state([_record(f"r{i}", 150, s)
                    for i, s in enumerate(stamps)])
    init = _rep(state)["initiation"]
    assert init["total"] == len(stamps)
    assert sum(init["classes"].values()) == init["total"]
    assert sum(init["window_classes"].values()) == \
        init["window_total"] == len(stamps)
    assert init["classes"]["answered"] == 2
    assert init["classes"]["voluntary"] == 2
    assert init["classes"]["expectation"] == 1
    assert init["classes"]["echo/experience-ref"] == 1
    assert init["classes"]["(none)"] == 1
    assert init["classes"]["other"] == 11
    assert sum(init["other_values"].values()) == 11


def test_answered_writer_impossible_stamps_stay_other():
    # Same principle the round-1 expectation fix established: the
    # writer stamp is "answered:<prompt-id>@<tick>" /
    # "answered-external:<prompt-id>@<tick>" (cli cmd_answer).
    # Empty id, missing @tick, and non-tick suffix are
    # writer-impossible and must stay visible under other, never
    # silently absorbed into the answered class (which the report
    # labels parent-agent authored initiation).
    state = _state([
        _record("r1", 190, "answered:p1@190"),
        _record("r2", 191, "answered:"),
        _record("r3", 192, "answered:@192"),
        _record("r4", 193, "answered:p4"),
        _record("r5", 194, "answered-external:"),
        _record("r6", 195, "answered:p6@soon"),
    ])
    init = _rep(state)["initiation"]
    assert init["classes"]["answered"] == 1
    assert init["classes"]["other"] == 5
    assert init["other_values"] == {
        "answered:": 1, "answered:@192": 1, "answered:p4": 1,
        "answered-external:": 1, "answered:p6@soon": 1}
    assert sum(init["classes"].values()) == init["total"] == 6


def test_bare_inbox_expectation_key_is_not_a_prompt_expectation():
    # inbox_expectations writer id is "inbox:<prompt-id>" with a
    # real prompt id; a bare "inbox:" key is writer-impossible and
    # must not inflate the prompt-expectation total (it is still a
    # continuity expectation).
    state = _state()
    state["continuity"]["expectations"] = {
        "inbox:p1": _expectation("inbox:p1", "pending", None),
        "inbox:": _expectation("inbox:", "pending", None),
    }
    prompt = _rep(state)["prompt_expectations"]
    assert prompt["continuity_total"] == 2
    assert prompt["total"] == 1


def test_stored_none_outcome_is_other_not_the_none_bucket():
    # "(none)" is the report's label for a None outcome
    # (pending/expired). A stored outcome string "(none)" on a
    # resolved expectation is other-as-stored; absorbing it into
    # the (none) bucket mislabels a resolved outcome as no outcome.
    state = _state()
    state["continuity"]["expectations"] = {
        "inbox:p1": _expectation("inbox:p1", "pending", None),
        "inbox:p2": _expectation(
            "inbox:p2", "confirmed", "(none)", resolved=110),
    }
    prompt = _rep(state)["prompt_expectations"]
    assert prompt["total"] == 2
    assert prompt["by_outcome"]["(none)"] == 1
    assert prompt["other_outcomes"] == {"(none)": 1}
    assert sum(prompt["by_outcome"].values()) + \
        sum(prompt["other_outcomes"].values()) == prompt["total"]


# -- round-1 fix 2 re-verification + framing edges ---------------------------

def test_framing_injective_under_quotes_backslashes_separators():
    from calibos_mind.agency import _fmt_counts, _fmt_shares

    # Round-1 collision pair still distinct.
    assert _fmt_counts({"a 1, b": 1}) != _fmt_counts({"a": 1, "b": 1})
    # Quote-forging names vs the two-entry framing they mimic.
    assert _fmt_counts({'a" 1, "b': 1}) != _fmt_counts({"a": 1, "b": 1})
    # A literal quote vs the literal escape text for a quote.
    assert _fmt_counts({'a"b': 1}) != _fmt_counts({"a\\u0022b": 1})
    # Trailing backslash cannot escape the closing quote away.
    assert _fmt_counts({"a\\": 1, "b": 1}) != _fmt_counts({"a\\": 2})
    # Empty name is a real entry, distinct from no entries.
    assert _fmt_counts({"": 1}) != _fmt_counts({})
    assert _fmt_counts({"": 1, "a": 1}) != _fmt_counts({"a": 2})
    # Newline vs literal backslash-n; unicode line separators vs
    # their literal escape text; CRLF vs LF.
    assert _fmt_counts({"a\nb": 1}) != _fmt_counts({"a\\nb": 1})
    assert _fmt_counts({"a\u2028b": 1}) != _fmt_counts({"a\\u2028b": 1})
    assert _fmt_counts({"a\u2029b": 1}) != _fmt_counts({"a\\u2029b": 1})
    assert _fmt_counts({"a\r\nb": 1}) != _fmt_counts({"a\nb": 1})
    # Shares framing, same edges.
    assert _fmt_shares({"a\\": 0.5, "b": 0.5},
                       {"a\\": 1, "b": 1}) != \
        _fmt_shares({"a\\": 1.0}, {"a\\": 2})


def test_nasty_actor_stays_one_line_and_distinct():
    def text_for(actor):
        state = _state()
        state["continuity"]["commitments"] = {
            "c1": _commitment("c1", actor=actor, status="kept",
                              resolved=140)}
        return format_agency_report(_rep(state))

    benign = text_for("jay")
    for nasty in ('a"b', "a\\", "a\nb", "a\u2028b", "a\u2029b",
                  'x" 1; 0 open (0 open', ""):
        text = text_for(nasty)
        assert len(text.splitlines()) == len(benign.splitlines())
        assert text != benign
    # The empty actor renders as an entry, not as "none".
    assert 'by actor: "" 1' in text_for("")


# -- round-1 fix 3 re-verification + scan holes/boundaries -------------------

@pytest.mark.parametrize("bad", [
    float("inf"), float("-inf"), float("nan"), 2 ** 63, -(2 ** 63),
    {"deep": [1, [2, {"x": float("inf")}]]},
    [2 ** 64], {"k": -(2 ** 64)},
])
def test_scan_rejects_non_finite_and_absurd_in_unread_fields(bad):
    state = _state()
    state["engine"]["zzz_probe"] = bad
    with pytest.raises(ValueError):
        _rep(state)


def test_scan_boundary_and_bool_in_unread_field_pass():
    # 2**63 - 1 is the stated writer-range bound; a JSON bool in an
    # unread field is a valid boolean, not a number.
    state = _state()
    state["engine"]["zzz_probe"] = {
        "max": 2 ** 63 - 1, "min": -(2 ** 63 - 1), "flag": True}
    rep = _rep(state)
    assert rep["tick"] == 200


def test_huge_commitment_due_tick_is_writer_producible():
    # prospection.py's whole-writer-shape validation deliberately
    # imposes NO bound on commitment due_tick: `mind intend --due N`
    # stores tick + N for any argparse int N, huge included, and
    # the report math is integer-only. The whole-tree absurd-int
    # scan must not reject writer-produced state as malformed —
    # nearest due tick is exactly reportable.
    state = _state()
    state["continuity"]["commitments"] = {
        "c1": _commitment("c1", due=2 ** 70),
        "c2": _commitment("c2", due=-(2 ** 70)),
    }
    comms = _rep(state)["commitments"]
    assert comms["total"] == 2
    assert comms["open"] == 2
    assert comms["self_authored_ever"] == 2
    assert comms["nearest_due_tick"] == -(2 ** 70)


def test_bool_as_number_rejected_in_read_fields():
    state = _state()
    state["engine"]["needs"]["fatigue"] = True
    with pytest.raises(ValueError):
        _rep(state)
    state = _state([_record("r1", True, "wake")])
    with pytest.raises(ValueError):
        _rep(state)
    state = _state()
    state["engine"]["tick"] = True
    with pytest.raises(ValueError):
        _rep(state)


# -- malformed shapes adjacent to round-1 passes (CLI) -----------------------

def _init_and_mutate_payload(mutate):
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _assert_cli_value_error(capsys):
    capsys.readouterr()
    with pytest.raises(ValueError):
        cli.cmd_agency(argparse.Namespace())
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("raw", ["", "   ", "null", "[]", "123",
                                 '"text"', "true"])
def test_cli_non_object_payload_is_value_error(capsys, raw):
    # Adjacent to round-1's integer payload column: a payload that
    # parses to a non-object (or does not parse) is malformed and
    # must surface as ValueError with zero stdout.
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1", (raw,))
        db.commit()
    _assert_cli_value_error(capsys)


def test_cli_blob_payload_column_is_value_error(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (sqlite3.Binary(b"\xff\xfe not json"),))
        db.commit()
    _assert_cli_value_error(capsys)


def test_cli_duplicate_keys_and_constants_are_malformed(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        text = json.dumps(payload)
        # Duplicate top-level key (last-wins would silently win).
        dup = '{"engine": ' + json.dumps(payload["engine"]) + \
            ", " + text[1:]
        db.execute("UPDATE subject SET payload=? WHERE id=1", (dup,))
        db.commit()
    _assert_cli_value_error(capsys)


@pytest.mark.parametrize("constant", ["Infinity", "-Infinity", "NaN"])
def test_cli_non_finite_constants_are_malformed(capsys, constant):
    cli.cmd_init(argparse.Namespace(force=False))
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        payload["engine"]["zzz_probe"] = 0
        text = json.dumps(payload).replace(
            '"zzz_probe": 0', f'"zzz_probe": {constant}')
        assert constant in text
        db.execute("UPDATE subject SET payload=? WHERE id=1", (text,))
        db.commit()
    _assert_cli_value_error(capsys)


def test_cli_absurd_int_nested_in_record_is_malformed(capsys):
    def mutate(p):
        p["workspace"]["records"][0]["zzz_probe"] = [2 ** 64]
    _init_and_mutate_payload(mutate)
    _assert_cli_value_error(capsys)


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(workspace=[]),
    lambda p: p["workspace"].update(records={}),
    lambda p: p.update(continuity=[]),
    lambda p: p["continuity"].update(commitments=[]),
    lambda p: p["continuity"].update(expectations="x"),
    lambda p: p["engine"].update(habits=[]),
    lambda p: p["engine"].update(needs=[]),
    lambda p: p["engine"].update(tick="200"),
    lambda p: p["engine"].update(tick=200.0),
    lambda p: p["engine"].update(tick=-1),
    lambda p: p.pop("continuity"),
    lambda p: p.pop("workspace"),
    lambda p: p["workspace"]["records"][0].update(source=123),
    lambda p: p["workspace"]["records"][0].update(
        generated_by=b"wake".decode("utf-8") + "\ud800"),
])
def test_cli_malformed_adjacent_shapes(capsys, mutate):
    # The last case: a lone-surrogate stamp cannot round-trip
    # through json.dumps into the payload as a real string the
    # loader accepts verbatim... if it loads, the report must
    # still escape it injectively and UTF-8-encode. Either
    # ValueError-with-zero-stdout or a clean report is acceptable;
    # a leaked non-ValueError is not.
    _init_and_mutate_payload(mutate)
    capsys.readouterr()
    try:
        cli.cmd_agency(argparse.Namespace())
    except ValueError:
        assert capsys.readouterr().out == ""
    else:
        out = capsys.readouterr().out
        out.encode("utf-8")  # must not raise


# -- sidecar malformed / absent-vs-present -----------------------------------

def _write_raw(path, text):
    Path(path).write_text(text, encoding="utf-8")


def test_sidecar_non_finite_and_duplicate_keys_rejected():
    state = _state()
    _write_raw(cli.PERSONALITY_DRIFT,
               '{"lifetime": {"explore": 1e999}, "window": []}')
    with pytest.raises(ValueError):
        _rep(state)
    cli.PERSONALITY_DRIFT.unlink()
    _write_raw(cli.COUNTERFACTUAL,
               '{"records": [], "records": []}')
    with pytest.raises(ValueError):
        _rep(state)
    cli.COUNTERFACTUAL.unlink()
    _write_raw(cli.DEFERRALS, '{"buckets": {}, "items": {}, '
               '"releases": [], "decisions": [], "zzz": 1e999}')
    with pytest.raises(ValueError):
        _rep(state)


def test_present_empty_deferrals_is_measured_not_absent():
    state = _state()
    fixture = {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {}, "releases": [], "decisions": [],
    }
    _write_raw(cli.DEFERRALS, json.dumps(fixture))
    deferral = _rep(state)["deferral"]
    assert deferral["present"] is True
    assert deferral["open_items"] == 0
    assert deferral["total_items"] == 0
    assert deferral["releases"] == 0
    assert deferral["decisions"] == 0
    for bucket in deferral["buckets"]:
        assert bucket["open_items"] == 0
        assert bucket["default_gate"] is False


def test_absent_deferrals_never_minted_and_undefined():
    state = _state()
    deferral = _rep(state)["deferral"]
    assert deferral["present"] is False
    assert deferral["open_items"] is None
    assert not cli.DEFERRALS.exists()
    text = format_agency_report(_rep(state))
    assert "deferral never fired" in text
    assert not cli.DEFERRALS.exists()


def test_empty_deferrals_file_is_malformed_not_absent():
    _write_raw(cli.DEFERRALS, "")
    with pytest.raises(ValueError):
        _rep(_state())


def test_gate_boundary_present_bucket_exact_and_epsilon():
    # Weariness exactly 0.55 (fatigue term; focus 1.0, no load).
    state = _state()
    state["engine"]["needs"]["focus"] = 1.0
    state["engine"]["needs"]["fatigue"] = 0.55
    work = default_bucket_config("work")
    work["gate"] = 0.55
    personal = default_bucket_config("personal")
    personal["gate"] = 0.550001
    fixture = {"buckets": {"work": work, "personal": personal},
               "items": {}, "releases": [], "decisions": []}
    _write_raw(cli.DEFERRALS, json.dumps(fixture))
    deferral = _rep(state)["deferral"]
    assert deferral["weariness"] == pytest.approx(0.55)
    buckets = {b["name"]: b for b in deferral["buckets"]}
    assert buckets["work"]["at_or_above_gate"] is True
    assert buckets["personal"]["at_or_above_gate"] is False


def test_inbox_depth_counts_only_prompt_files():
    (cli.INBOX / "prompt-a.json").write_text("{}", encoding="utf-8")
    (cli.INBOX / "notes.json").write_text("{}", encoding="utf-8")
    (cli.INBOX / "prompt-b.txt").write_text("{}", encoding="utf-8")
    deferral = _rep(_state())["deferral"]
    assert deferral["inbox_depth"] == 1


def test_inbox_path_is_file_is_malformed():
    cli.INBOX.rmdir()
    cli.INBOX.write_text("not a dir", encoding="utf-8")
    with pytest.raises(ValueError):
        _rep(_state())


# -- regression genome spot checks -------------------------------------------

def test_no_shadowing_and_engine_cartridge_untouched():
    src = Path(cli.__file__).read_text(encoding="utf-8")
    assert src.count("def cmd_agency(") == 1
    assert src.count('add_parser("agency"') == 1
    repo = Path(__file__).resolve().parents[2]
    changed = subprocess.run(
        ["git", "diff", "--name-only"], cwd=repo,
        capture_output=True, text=True).stdout.splitlines()
    assert "calibos.toml" not in changed
    assert not any("jelly" in name.lower() for name in changed)


def test_tmp_shadow_is_gitignored():
    repo = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        ["git", "check-ignore", "-v", "deferrals.json.tmp"],
        cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "*.tmp" in result.stdout


def test_readonly_present_sidecars_no_tmp_shadow():
    cli.cmd_init(argparse.Namespace(force=False))
    fixture = {
        "buckets": {name: default_bucket_config(name)
                    for name in ("work", "personal")},
        "items": {}, "releases": [], "decisions": [],
    }
    _write_raw(cli.DEFERRALS, json.dumps(fixture))
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)): p.read_bytes()
              for p in sorted(root.rglob("*")) if p.is_file()
              and p.name != "mind.db"}
    with closing(sqlite3.connect(
            f"file:{cli.DB}?mode=ro", uri=True)) as db:
        payload_before = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    cli.cmd_agency(argparse.Namespace())
    after = {str(p.relative_to(root)): p.read_bytes()
             for p in sorted(root.rglob("*")) if p.is_file()
             and p.name != "mind.db"}
    assert after == before
    assert not list(root.rglob("*.tmp"))
    with closing(sqlite3.connect(
            f"file:{cli.DB}?mode=ro", uri=True)) as db:
        payload_after = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    assert payload_after == payload_before
