"""Critic round-2 attack tests for `mind resets` (Domain 26, 2026-12-24).

Probe the round-1 fix surfaces adjacently:
  1. Archive-op single-sourcing: no other archive-op writer anywhere.
  2. Validate-before-view ordering: other malformed inputs reaching
     view()/load first, TOCTOU conversion.
  3. Record-shape validator: writer-possible shapes it might falsely
     reject (legacy optional fields, legacy malformed stamps, int
     salience, tuple/list, thinker variants) and shapes it still
     accepts wrongly (huge-int overflow leaks).
  4. Non-finite tree scan: deep nesting, huge ints, archive lines.
  5. wake_liveness wipe: orphan guard, fresh init, reseed with stamp
     present (incl. corrupt/directory/live-located), conftest redirect
     completeness.
Synthetic only (conftest autouse redirect); live store untouched.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import sqlite3
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.consolidate import ARCHIVE_OPS, _write_availability
from calibos_mind.resets import format_resets_report, resets_report
from calibos_mind.thinkers import thinkers_report

ROOT = Path(__file__).resolve().parents[1]


def _run(cmd, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cmd(args)
    return rc, buf.getvalue()


def _rec(rid, tick=0, source="memory", text="synthetic record",
         generated_by=None, available_to_cognition=True, thinker=None):
    record = {
        "id": rid, "tick": tick, "source": source,
        "first_person": text, "salience": 0.5, "intensity": 0.5,
        "concepts": (), "affect": (), "memory_links": (),
        "concern_links": (), "expectation_links": (),
        "generated_by": generated_by, "private": True,
        "available_to_cognition": available_to_cognition,
    }
    if thinker is not None:
        record["thinker"] = thinker
    return record


def _state(records, tick=50):
    return {"workspace": {"records": records, "sequence": len(records)},
            "engine": {"tick": tick}, "config": {"inner_ear": True}}


def _edit_payload(mutate):
    """Rewrite the synthetic store payload directly (legacy/corrupt
    persisted shapes the load boundary must survive)."""
    db = sqlite3.connect(cli.DB)
    try:
        payload = json.loads(
            db.execute("SELECT payload FROM subject WHERE id=1")
            .fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    finally:
        db.close()


# -- 1. archive-op single-sourcing --------------------------------------------

def test_r2_every_archive_writer_passes_a_single_sourced_constant():
    """AST scan: every _archive_entry call in the package passes an
    ARCHIVE_OP_* constant (or a conditional of them), and ARCHIVE_OPS
    is exactly those constants' values. A literal op string anywhere
    is a second source the validator cannot see."""
    import calibos_mind.consolidate as consolidate
    constants = {name: getattr(consolidate, name)
                 for name in dir(consolidate)
                 if name.startswith("ARCHIVE_OP_") and name != "ARCHIVE_OPS"}
    assert set(constants.values()) == set(ARCHIVE_OPS), constants
    assert len(ARCHIVE_OPS) == len(set(ARCHIVE_OPS))

    def op_names(node):
        if isinstance(node, ast.Name):
            return {node.id}
        if isinstance(node, ast.IfExp):
            return op_names(node.body) | op_names(node.orelse)
        return set()

    callers = 0
    for path in sorted((ROOT / "calibos_mind").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = (func.id if isinstance(func, ast.Name)
                    else func.attr if isinstance(func, ast.Attribute)
                    else None)
            if name != "_archive_entry":
                continue
            callers += 1
            op_node = next((kw.value for kw in node.keywords
                            if kw.arg == "op"), None)
            if op_node is None and len(node.args) >= 4:
                op_node = node.args[3]
            assert op_node is not None, (path, node.lineno)
            names = op_names(op_node)
            assert names and names <= set(constants), (
                f"{path.name}:{node.lineno} passes op as "
                f"{ast.dump(op_node)} — not a single-sourced constant")
    assert callers >= 3, callers  # accept, quarantine, eviction


@pytest.mark.parametrize("op", list(ARCHIVE_OPS))
def test_r2_every_single_sourced_op_accepted_both_files(tmp_path, op):
    archive_dir = tmp_path / "archive"
    _write_availability(archive_dir, {"excluded": {"rec-1": {
        "archived_tick": 1, "op": op, "reason": "r", "proposal": None}}})
    (archive_dir / "memories.jsonl").write_text(json.dumps({
        "record_id": "rec-1", "archived_tick": 1, "op": op,
        "reason": "r", "proposal": None, "original_text": "t"}) + "\n",
        encoding="utf-8")
    rep = resets_report(
        _state([_rec("rec-1")]),
        availability_path=archive_dir / "availability.json",
        archive_path=archive_dir / "memories.jsonl")
    assert rep["archive"]["entries"] == 1, rep
    assert rep["unavailable_archived"] == 1, rep


# -- 2. validate-before-view: other malformed inputs --------------------------

@pytest.mark.parametrize("payload", [
    '{"excluded": {"rec-1": {"op": "quarantine"},'
    ' "rec-1": {"op": "eviction"}}}',               # duplicate key
    '{"excluded": {}, "extra": 1e999}',             # non-finite extra
    '{"excluded": []}',                             # wrong type
    '{"excluded": {"rec-1": "quarantine"}}',        # entry not object
    '{"excluded": {"rec-1": {"op": "bogus"}}}',     # unknown op
    '{"excluded": {"rec-1": {"archived_tick": true}}}',  # bool-as-int
    '{"excluded": {"": {"op": "quarantine"}}}',     # blank id
])
def test_r2_cli_malformed_availability_variants_valueerror(payload):
    """view() consults availability first in the old order and
    excluded_ids last-wins duplicates / ignores unknown ops; every
    variant must still be ValueError, zero stdout."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.ARCHIVE.mkdir(parents=True, exist_ok=True)
    target = cli.ARCHIVE / "availability.json"
    target.write_text(payload, encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""
    assert target.read_text(encoding="utf-8") == payload


def test_r2_cli_malformed_journal_zero_stdout_despite_view_first():
    """The live view reads the proposals journal (contradiction
    provider, malformed reads as empty there); resets must still
    fail loud with zero stdout."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.PROPOSALS.mkdir(parents=True, exist_ok=True)
    (cli.PROPOSALS / "proposals.json").write_text(
        '{"seq": 0, "proposals": {}, "extra": 1e999}', encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""


@pytest.mark.parametrize("race", ["corrupt", "directory"])
def test_r2_toctou_availability_change_converted_to_valueerror(
        monkeypatch, race):
    """Availability validated, then changed under us before view():
    the residual ConsolidationError must convert to ValueError,
    zero stdout (builder's claimed TOCTOU conversion)."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.ARCHIVE.mkdir(parents=True, exist_ok=True)
    target = cli.ARCHIVE / "availability.json"
    target.write_text('{"excluded": {}}', encoding="utf-8")
    import calibos_mind.resets as resets
    real_validate = resets.validate_resets_inputs

    def validate_then_corrupt(*args, **kwargs):
        real_validate(*args, **kwargs)
        if race == "corrupt":
            target.write_text("{not json", encoding="utf-8")
        else:
            target.unlink()
            target.mkdir()

    monkeypatch.setattr(resets, "validate_resets_inputs",
                        validate_then_corrupt)
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""


def test_r2_cli_unknown_record_key_valueerror_not_typeerror():
    """Persisted record with an unknown key: _subject() load feeds it
    to the frozen constructor before resets validation ever runs.
    Spec: malformed input -> ValueError, zero stdout; a TypeError
    leak from the load boundary breaks the contract the builder
    claimed to close."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _edit_payload(lambda p: p["workspace"]["records"][0]
                  .update(bogus_field=1))
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""


def test_r2_cli_missing_required_record_field_valueerror():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _edit_payload(lambda p: p["workspace"]["records"][0].pop("id"))
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_resets(argparse.Namespace())
    assert buf.getvalue() == ""


# -- 3. record-shape validator: false rejects / false accepts -----------------

def test_r2_legacy_record_missing_optional_fields_accepted():
    """Legacy persisted records may lack defaulted fields
    (salience/intensity/tuple links/generated_by/private/
    available_to_cognition): the dataclass defaults them and
    CalibosWorkspace.from_dict explicitly tolerates their absence.
    inspect() returns the raw payload, so resets sees the legacy
    shape. Rejecting it is rejecting writer-produced state."""
    record = {"id": "rec-legacy", "tick": 1, "source": "memory",
              "first_person": "legacy synthetic record"}
    rep = resets_report(_state([record]))
    assert rep["total"] == 1, rep
    assert rep["unavailable"] == 0, rep


def test_r2_cli_legacy_record_missing_optional_fields_renders():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0

    def strip(p):
        for record in p["workspace"]["records"]:
            for field in ("expectation_links", "concern_links",
                          "salience"):
                record.pop(field, None)
    _edit_payload(strip)
    rc, out = _run(cli.cmd_resets, argparse.Namespace())
    assert rc == 0, out
    assert "gaps (unmeasured, not passed):" in out, out


@pytest.mark.parametrize("stamp", ["", "   ", 42, None])
def test_r2_legacy_malformed_thinker_stamp_loads_unstamped(stamp):
    """workspace.from_dict: malformed stamps (non-string, empty,
    pre-validator) load as unstamped, never crash. resets must not
    crash on the same writer-produced legacy shape either; it
    counts as unstamped, agreeing with the load boundary."""
    record = _rec("th-1", 1, "thought", "synthetic thought",
                  generated_by="voluntary")
    record["thinker"] = stamp
    rep = resets_report(_state([record]))
    assert rep["stamps"]["unstamped"] == 1, rep
    assert rep["stamps"]["stamped"] == 0, rep


def test_r2_int_salience_and_list_tuple_fields_accepted():
    record = _rec("rec-1")
    record.update(salience=1, intensity=0,
                  concepts=["seed"], affect=["calm"],
                  memory_links=[], concern_links=[],
                  expectation_links=[])
    rep = resets_report(_state([record]))
    assert rep["total"] == 1, rep


def test_r2_thinker_variants_agree_with_thinkers_report():
    """Stamp on a memory, stamp on a cognition thought, padded and
    control-character labels: whatever resets counts must agree
    with thinkers_report on the same records (spec revert signal),
    and stamp text must not render."""
    records = [
        _rec("m-1", 1, "memory", "synthetic memory", thinker="alpha"),
        _rec("th-1", 2, "thought", "synthetic cognition thought",
             generated_by="cognition", thinker="alpha"),
        _rec("th-2", 3, "thought", "synthetic padded thought",
             generated_by="voluntary", thinker=" alpha "),
        _rec("th-3", 4, "thought", "synthetic control thought",
             generated_by="wake", thinker="be\tta"),
        _rec("th-4", 5, "thought", "synthetic plain thought",
             generated_by="answered:1", thinker="alpha"),
    ]
    rep = resets_report(_state(records))
    expected = thinkers_report(records, window=100)
    assert rep["stamps"]["n"] == expected["n"], rep
    assert rep["stamps"]["unstamped"] == expected["unstamped"], rep
    assert rep["stamps"]["distinct"] == len(expected["counts"]), rep
    text = format_resets_report(rep)
    assert "be\tta" not in text and " alpha " not in text, text


@pytest.mark.parametrize("field", ["salience", "intensity"])
def test_r2_huge_int_ranking_field_valueerror_not_overflow(field):
    """10**400 is a JSON-representable int; math.isfinite(huge int)
    raises OverflowError. Malformed ranking values must be
    ValueError, never a non-ValueError leak."""
    record = _rec("rec-1")
    record[field] = 10 ** 400
    with pytest.raises(ValueError):
        resets_report(_state([record]))


def test_r2_huge_int_proposal_confidence_valueerror_not_overflow(tmp_path):
    path = tmp_path / "proposals.json"
    entry = {
        "id": 1, "kind": "dedup", "a": "rec-a", "b": "rec-b",
        "winner": "rec-a", "loser": "rec-b", "rationale": "r",
        "reason": "r", "confidence": 10 ** 400, "a_hash": "aa",
        "b_hash": "bb", "a_tick": 1, "b_tick": 2, "status": "pending",
        "created_tick": 1, "resolved_tick": None,
        "rejected_reason": None,
    }
    path.write_text(json.dumps({"seq": 1, "proposals": {"1": entry}}),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        resets_report(_state([]), journal_path=path)


# -- 4. non-finite tree scan: depth, huge ints, archive lines -----------------

def _nested(depth, leaf):
    value = leaf
    for _ in range(depth):
        value = [value]
    return value


def test_r2_deep_finite_nesting_renders_deep_nonfinite_raises(tmp_path):
    path = tmp_path / "proposals.json"
    path.write_text(json.dumps(
        {"seq": 0, "proposals": {}, "extra": _nested(200, 1.5)}),
        encoding="utf-8")
    rep = resets_report(_state([]), journal_path=path)
    assert rep["journal"]["total"] == 0, rep
    path.write_text(
        '{"seq": 0, "proposals": {}, "extra": '
        + "[" * 200 + "1e999" + "]" * 200 + "}", encoding="utf-8")
    with pytest.raises(ValueError):
        resets_report(_state([]), journal_path=path)


def test_r2_very_deep_nesting_no_recursionerror_leak(tmp_path):
    """5000-deep finite nesting: rendering it is legitimate, and
    refusing it as ValueError is legitimate; leaking RecursionError
    from parser or scan is not."""
    for kind in ("journal", "archive", "liveness"):
        if kind == "journal":
            path = tmp_path / "proposals.json"
            path.write_text('{"seq": 0, "proposals": {}, "extra": '
                            + "[" * 5000 + "]" * 5000 + "}",
                            encoding="utf-8")
            kwargs = {"journal_path": path}
        elif kind == "liveness":
            path = tmp_path / "wake_liveness.json"
            path.write_text('{"status": "opened", "tick": 1, "x": '
                            + "[" * 5000 + "]" * 5000 + "}",
                            encoding="utf-8")
            kwargs = {"liveness_path": path}
        else:
            path = tmp_path / "memories.jsonl"
            path.write_text(
                '{"record_id": "r", "archived_tick": 1, '
                '"op": "quarantine", "reason": "r", "proposal": null, '
                '"original_text": "t", "extra": '
                + "[" * 5000 + "]" * 5000 + "}\n", encoding="utf-8")
            kwargs = {"archive_path": path}
        try:
            resets_report(_state([]), **kwargs)
        except ValueError:
            pass
        except RecursionError:
            raise AssertionError(
                f"{kind}: RecursionError leaked on deep nesting")


def test_r2_huge_int_extra_fields_are_finite_and_render(tmp_path):
    """A huge int literal is finite (unlike 1e999): extra fields
    carrying one are not non-finite malformed input."""
    journal = tmp_path / "proposals.json"
    journal.write_text('{"seq": 0, "proposals": {}, "extra": '
                       + "1" + "0" * 400 + "}", encoding="utf-8")
    liveness = tmp_path / "wake_liveness.json"
    liveness.write_text('{"status": "opened", "tick": 1, "extra": '
                        + "1" + "0" * 400 + "}", encoding="utf-8")
    rep = resets_report(_state([], tick=50), journal_path=journal,
                        liveness_path=liveness)
    assert rep["journal"]["total"] == 0, rep
    assert rep["liveness"]["ticks_since"] == 49, rep


def test_r2_absurd_digit_count_int_valueerror(tmp_path):
    """Beyond Python's int-string limit the parser itself refuses;
    that refusal must surface as ValueError, not leak."""
    path = tmp_path / "memories.jsonl"
    path.write_text(
        '{"record_id": "r", "archived_tick": 1, "op": "quarantine", '
        '"reason": "r", "proposal": null, "original_text": "t", '
        '"extra": ' + "1" * 6000 + "}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        resets_report(_state([]), archive_path=path)


def test_r2_archive_line_nested_duplicate_and_nonfinite_raise(tmp_path):
    path = tmp_path / "memories.jsonl"
    base = ('{"record_id": "r", "archived_tick": 1, "op": "quarantine", '
            '"reason": "r", "proposal": null, "original_text": "t", '
            '"extra": %s}\n')
    path.write_text(base % '{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(ValueError):
        resets_report(_state([]), archive_path=path)
    path.write_text(base % '{"deep": [1, [2, [1e999]]]}',
                    encoding="utf-8")
    with pytest.raises(ValueError):
        resets_report(_state([]), archive_path=path)


# -- 5. wake_liveness wipe -----------------------------------------------------

def test_r2_fresh_init_creates_no_stamp_and_resets_renders_none():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    assert not cli.WAKE_LIVENESS.exists(), \
        "fresh init must not mint a wake liveness stamp"
    rc, out = _run(cli.cmd_resets, argparse.Namespace())
    assert rc == 0, out
    assert "wake liveness: none recorded" in out, out


@pytest.mark.parametrize("stamp", [
    "{not json",
    '{"status": "opened", "tick": 999}',
    '{"status": "bogus", "tick": 1}',
])
def test_r2_reseed_with_corrupt_stamp_wipes_and_resets_renders(stamp):
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    cli.WAKE_LIVENESS.write_text(stamp, encoding="utf-8")
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    assert not cli.WAKE_LIVENESS.exists()
    rc, out = _run(cli.cmd_resets, argparse.Namespace())
    assert rc == 0, out
    assert "wake liveness: none recorded" in out, out


def test_r2_orphan_stamp_directory_refused_cleanly():
    """A directory where the stamp file belongs is corrupt state;
    the orphan guard + wipe must refuse cleanly (rc 1, intact, no
    store), not leak IsADirectoryError mid-init."""
    cli.WAKE_LIVENESS.mkdir(parents=True)
    rc, _out = _run(cli.cmd_init, argparse.Namespace(force=True))
    assert rc == 1
    assert cli.WAKE_LIVENESS.is_dir(), "refused init destroyed state"
    assert not cli.DB.exists(), "refused init created a store"


def test_r2_live_located_stamp_refused_even_with_store_present(
        monkeypatch, tmp_path):
    """Builder claim: live-location state refused even under
    --force. The orphan guard only runs when no store exists; a
    redirected store + live-located stamp (partial redirect, the
    historical loss class) must not delete the live stamp."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    fake_live = tmp_path / "fake-live"
    fake_live.mkdir()
    live_stamp = fake_live / "wake_liveness.json"
    live_stamp.write_text('{"status": "opened", "tick": 999}',
                          encoding="utf-8")
    monkeypatch.setattr(cli, "_live_base", fake_live)
    monkeypatch.setattr(cli, "WAKE_LIVENESS", live_stamp)
    rc, _out = _run(cli.cmd_init, argparse.Namespace(force=True))
    assert live_stamp.exists(), \
        "forced reseed deleted a live-located wake liveness stamp"
    assert rc == 1


def test_r2_conftest_redirect_covers_wake_liveness_and_wipe_targets(
        tmp_path):
    sys.path.insert(0, str(ROOT / "tests"))
    import conftest
    assert "WAKE_LIVENESS" in conftest.REDIRECTED
    assert conftest._FILENAMES["WAKE_LIVENESS"] == "wake_liveness.json"
    assert cli.WAKE_LIVENESS.parent == cli.BASE == tmp_path
    assert cli.WAKE_LIVENESS.parent != cli._live_base
    for name, path, _is_dir in cli._init_wipe_targets():
        assert Path(path).is_relative_to(tmp_path), (
            f"wipe target {name}={path} escapes the synthetic tree")
