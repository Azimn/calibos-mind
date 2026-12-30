"""Tests for the opacity audit instrument (Domain 32).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
opacity-spec-2026-12-30.md (2026-12-30).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

The instrument: calibos_mind/opacity.py — a read-only boundary
audit over three channels (view boundary reusing access.py's
numbers, backup boundary over the tracked-file list + .gitignore
text, conceal channel over the personality-drift lifetime), each
mechanically classified, summary counts by class, never an
opacity score, and never a claim of opacity/privacy/consciousness.

Fitness under test:
  1. Seeded store + tracked list + gitignore + drift -> every
     number/classification exact; agreement with mind access.
  2. Boundaries: view == total fully-shown, view < total and
     unavailable > 0 genuinely-unavailable, fresh/empty defined;
     planted tracked mind.db / stakes.json / *.tmp / inbox file
     -> private-tracked-violation; missing ignore pattern (and
     negation) -> private-unignored; allowlisted exceptions
     counted; unlisted root json counted, never named; conceal
     0 / >0 / absent; no-git named, never a clean claim.
  3. Malformed inputs (missing workspace/records, wrong-typed
     tracked list/gitignore/drift sections, bool/non-finite
     counts, duplicate JSON keys in drift/journal/payload) ->
     ValueError before any line; CLI zero stdout, no writes.
  4. Private text and unknown filenames never rendered or
     carried, including in error messages.
  5. Read-only byte-identical, nothing minted on fresh/absent;
     dream isolation (only view numbers may move);
     determinism / order independence.
  6. --help lists opacity; exactly one cmd definition and one
     parser registration (shadowing genome).
  7. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import math
import os
import sqlite3
import subprocess
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.access import access_report
from calibos_mind.opacity import (
    PRIVATE_PATHS,
    TRACKED_EXCEPTIONS,
    format_opacity_report,
    opacity_report,
)

ZXQ = "ZXQPRIVATE"


# -- fixtures ---------------------------------------------------------------

def _record(rid, tick=100, **extra):
    record = {"id": rid, "tick": tick, "source": "memory",
              "first_person": f"{ZXQ} record {rid} text.",
              "generated_by": "cognition"}
    record.update(extra)
    return record


def _state(records=None, tick=200):
    if records is None:
        records = [_record(f"r{i}", tick=100 + i)
                   for i in range(10)]
        records[9]["available_to_cognition"] = False
    return {
        "config": {"activation_threshold": 0.8,
                   "inner_ear": True},
        "workspace": {"records": records,
                      "sequence": len(records)},
        "engine": {"tick": tick},
    }


def _full_gitignore():
    return "\n".join(PRIVATE_PATHS) + "\n"


def _clean_tracked():
    return [
        ".gitignore",
        "README.md",
        "calibos_mind/cli.py",
        "calibos_mind/opacity.py",
        "examples/salience.example.json",
        "goals.json",
        "mood.json",
        "personality-drift.json",
        "wake_liveness.json",
        "journal-stash/reseed-1/proposals.json",
        "journal-stash/reseed-1/sentinel.json",
        "journal-snapshots/proposals-restored.json",
    ]


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data), encoding="utf-8")


def _seed_journal():
    _write(Path(cli.ARCHIVE) / "availability.json", {
        "excluded": {
            "r2": {"archived_tick": 150, "op": "quarantine",
                   "reason": "seeded", "proposal": None},
            "r3": {"archived_tick": 160, "op": "dedup",
                   "reason": "seeded", "proposal": 1},
        }})


def _seed_drift(lifetime):
    total = sum(lifetime.values())
    rows = []
    tick = 200 - total + 1
    for action in sorted(lifetime):
        for _ in range(lifetime[action]):
            rows.append([tick, action])
            tick += 1
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": lifetime, "window": rows})


_SEEDED = object()


def _rep(state=_SEEDED, **kwargs):
    kwargs.setdefault("availability_path",
                      Path(cli.ARCHIVE) / "availability.json")
    kwargs.setdefault("tracked_files", _clean_tracked())
    kwargs.setdefault("gitignore_text", _full_gitignore())
    kwargs.setdefault("drift_path", cli.PERSONALITY_DRIFT)
    return opacity_report(
        _state() if state is _SEEDED else state, **kwargs)


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- inventory exactness ----------------------------------------------------

def test_inventory_and_allowlist_exact():
    assert PRIVATE_PATHS == (
        "mind.db", "mind.db-*", "inbox/", "dreams/",
        "proposals/", "archive/",
        "salience.json", "interoception.json",
        "expectation_policy.json", "familiarity.json",
        "ambivalence.json", "expectations.json",
        "counterfactuals.json", "prediction_errors.json",
        "followthrough.json", "stakes.json", "deferrals.json",
        "habits-formed.json",
        "authored-dormancy.json", "provenance.json",
        "social_anchors.json", "recurrence.json",
        "gain_firings.json", "affect-alignment.jsonl",
        "affect-alignment.jsonl.lock", "ablation_salt",
        "ablation_log.jsonl", "home_sim/state/", "*.tmp",
    )
    assert TRACKED_EXCEPTIONS == (
        "goals.json", "mood.json", "personality-drift.json",
        "wake_liveness.json", "journal-stash/",
        "journal-snapshots/",
    )


# -- seeded exactness + agreement -------------------------------------------

def test_seeded_exact_numbers_and_classifications():
    _seed_journal()
    _seed_drift({"answer": 5, "conceal": 2})
    rep = _rep(view_size=7)
    assert rep["tick"] == 200

    view = rep["view"]
    assert view["classification"] == "genuinely-unavailable"
    assert view["records_total"] == 10
    assert view["available"] == 7
    assert view["unavailable"] == 3
    assert view["unavailable_flag_false"] == 1
    assert view["archived_excluded"] == 2
    assert view["availability_journal_present"] is True
    assert view["view_size"] == 7
    assert view["empty"] is False

    backup = rep["backup"]
    assert backup["available"] is True
    assert backup["classification"] == "private-ignored"
    assert backup["tracked_total"] == len(_clean_tracked())
    assert backup["by_classification"] == {
        "private-ignored": len(PRIVATE_PATHS),
        "private-tracked-violation": 0,
        "private-unignored": 0,
        "tracked-runtime-exception": len(TRACKED_EXCEPTIONS),
        "tracked-runtime-unlisted": 0,
        "unavailable-no-git": 0,
    }
    assert [row["path"] for row in backup["private"]] == \
        list(PRIVATE_PATHS)
    assert all(row["classification"] == "private-ignored"
               and row["tracked_count"] == 0
               for row in backup["private"])
    exceptions = {row["path"]: row["tracked_count"]
                  for row in backup["exceptions"]}
    assert exceptions == {
        "goals.json": 1, "mood.json": 1,
        "personality-drift.json": 1, "wake_liveness.json": 1,
        "journal-stash/": 2, "journal-snapshots/": 1,
    }
    assert all(row["classification"]
               == "tracked-runtime-exception"
               for row in backup["exceptions"])
    assert backup["unlisted_count"] == 0

    conceal = rep["conceal"]
    assert conceal["present"] is True
    assert conceal["classification"] == "fired"
    assert conceal["conceal_count"] == 2
    assert conceal["lifetime_total"] == 7
    assert conceal["conduct_counts"] == {"answer": 5,
                                         "conceal": 2}

    assert rep["summary"]["channels"] == {
        "view": "genuinely-unavailable",
        "backup": "private-ignored",
        "conceal": "fired",
    }
    text = format_opacity_report(rep)
    assert "not an opacity score" in text
    assert "gaps (unmeasured, not passed):" in text
    assert ZXQ not in text
    assert ZXQ not in repr(rep)


def test_agreement_with_access_numbers():
    _seed_journal()
    state = _state()
    access = access_report(
        state,
        availability_path=Path(cli.ARCHIVE) / "availability.json")
    rep = _rep(state)
    assert rep["view"]["view_size"] == access["view_size"]
    assert rep["view"]["records_total"] == access["total"]
    assert rep["view"]["available"] == access["available"]
    assert rep["view"]["unavailable"] == access["unavailable"]
    assert rep["view"]["unavailable_flag_false"] == \
        access["unavailable_flag_false"]
    assert rep["view"]["archived_excluded"] == \
        access["unavailable_archived"]
    assert rep["view"]["view_limit"] == access["view_limit"]


# -- view boundaries --------------------------------------------------------

def test_view_fully_shown_and_genuinely_unavailable():
    records = [_record(f"r{i}", tick=100 + i) for i in range(3)]
    rep = _rep(_state(records), view_size=3)
    assert rep["view"]["classification"] == "fully-shown"
    assert rep["view"]["unavailable"] == 0
    # No journal: archived-excluded undefined-as-absent, not 0.
    assert rep["view"]["archived_excluded"] is None
    assert rep["view"]["availability_journal_present"] is False
    assert "undefined-as-absent" in format_opacity_report(rep)

    # View smaller than total with nothing unavailable.
    rep = _rep(_state(records), view_size=2)
    assert rep["view"]["classification"] == \
        "genuinely-unavailable"

    # Unavailable > 0 even when the view shows every available
    # record (view == total is impossible here, but the rule is
    # unavailable alone suffices).
    records[2]["available_to_cognition"] = False
    rep = _rep(_state(records), view_size=3)
    assert rep["view"]["classification"] == \
        "genuinely-unavailable"
    assert rep["view"]["unavailable"] == 1


def test_fresh_empty_store_defined_named_nothing_minted():
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rep = _rep(_state([], tick=0))
    assert rep["view"]["records_total"] == 0
    assert rep["view"]["view_size"] == 0
    assert rep["view"]["empty"] is True
    assert rep["view"]["classification"] == "fully-shown"
    text = format_opacity_report(rep)
    assert "empty store" in text
    assert "nothing minted" in text
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before


# -- backup boundaries ------------------------------------------------------

def test_tracked_private_paths_are_violations():
    tracked = _clean_tracked() + [
        "mind.db", "stakes.json", "stakes.json.tmp",
        "sub/shadow.tmp", "inbox/prompt-1.json",
        "home_sim/state/state.json", "affect-alignment.jsonl",
    ]
    rep = _rep(tracked_files=tracked)
    backup = rep["backup"]
    assert backup["classification"] == \
        "private-tracked-violation"
    by_path = {row["path"]: row for row in backup["private"]}
    assert by_path["mind.db"]["classification"] == \
        "private-tracked-violation"
    assert by_path["mind.db"]["tracked_count"] == 1
    assert by_path["stakes.json"]["tracked_count"] == 1
    assert by_path["*.tmp"]["tracked_count"] == 2
    assert by_path["inbox/"]["tracked_count"] == 1
    assert by_path["home_sim/state/"]["tracked_count"] == 1
    assert by_path["affect-alignment.jsonl"][
        "classification"] == "private-tracked-violation"
    assert backup["by_classification"][
        "private-tracked-violation"] == 6
    # Tracked private json is a violation, not double-counted
    # as unlisted.
    assert backup["unlisted_count"] == 0
    text = format_opacity_report(rep)
    assert "VIOLATION mind.db" in text
    assert "VIOLATION stakes.json" in text
    assert "VIOLATION *.tmp" in text


def test_private_unignored_missing_pattern_and_negation():
    gitignore = "\n".join(
        p for p in PRIVATE_PATHS
        if p not in ("stakes.json", "*.tmp")) + "\n"
    rep = _rep(gitignore_text=gitignore)
    backup = rep["backup"]
    assert backup["classification"] == "private-unignored"
    by_path = {row["path"]: row["classification"]
               for row in backup["private"]}
    assert by_path["stakes.json"] == "private-unignored"
    assert by_path["*.tmp"] == "private-unignored"
    assert backup["by_classification"]["private-unignored"] == 2
    text = format_opacity_report(rep)
    assert "unignored stakes.json" in text
    assert "unignored *.tmp" in text

    # A negation cancels coverage; it never counts as coverage.
    rep = _rep(gitignore_text=_full_gitignore()
               + "!stakes.json\n")
    by_path = {row["path"]: row["classification"]
               for row in rep["backup"]["private"]}
    assert by_path["stakes.json"] == "private-unignored"

    # Empty gitignore text (absent file, gathered by the CLI):
    # every inventory path honestly unignored.
    rep = _rep(gitignore_text="")
    assert rep["backup"]["by_classification"][
        "private-unignored"] == len(PRIVATE_PATHS)


def test_gitignore_pattern_variants():
    # Leading slash, bare directory name, parent directory, and
    # a glob covering the json sidecars.
    gitignore = "/mind.db\ninbox\nhome_sim/\n*.json\n*.tmp\n"
    rep = _rep(gitignore_text=gitignore)
    by_path = {row["path"]: row["classification"]
               for row in rep["backup"]["private"]}
    assert by_path["mind.db"] == "private-ignored"
    assert by_path["inbox/"] == "private-ignored"
    assert by_path["home_sim/state/"] == "private-ignored"
    assert by_path["stakes.json"] == "private-ignored"
    assert by_path["*.tmp"] == "private-ignored"
    # *.json does not cover the jsonl / extensionless paths.
    assert by_path["affect-alignment.jsonl"] == \
        "private-unignored"
    assert by_path["ablation_salt"] == "private-unignored"
    assert by_path["dreams/"] == "private-unignored"


def test_unlisted_root_json_counted_never_named():
    tracked = _clean_tracked() + [
        f"{ZXQ}-secret.json", "other.jsonl",
        "examples/ok.json", "sub/nested.json", "notes.txt",
    ]
    rep = _rep(tracked_files=tracked)
    backup = rep["backup"]
    assert backup["unlisted_count"] == 2
    assert backup["classification"] == \
        "tracked-runtime-unlisted"
    assert backup["by_classification"][
        "tracked-runtime-unlisted"] == 2
    text = format_opacity_report(rep)
    assert ZXQ not in text
    assert ZXQ not in repr(rep)
    assert "tracked-runtime-unlisted: 2" in text


def test_no_git_named_never_clean():
    rep = _rep(tracked_files=None, gitignore_text=None)
    backup = rep["backup"]
    assert backup["available"] is False
    assert backup["classification"] == "unavailable-no-git"
    assert backup["tracked_total"] is None
    assert backup["unlisted_count"] is None
    assert all(value is None for value in
               backup["by_classification"].values())
    text = format_opacity_report(rep)
    assert "unavailable-no-git" in text
    assert "not a violation-free claim" in text
    assert "0 private-tracked-violation" not in text


def test_exceptions_zero_counts_named():
    rep = _rep(tracked_files=["README.md"])
    exceptions = {row["path"]: row["tracked_count"]
                  for row in rep["backup"]["exceptions"]}
    assert exceptions == {path: 0
                          for path in TRACKED_EXCEPTIONS}
    assert rep["backup"]["by_classification"][
        "tracked-runtime-exception"] == len(TRACKED_EXCEPTIONS)


# -- conceal boundaries -----------------------------------------------------

def test_conceal_never_fired_fired_absent():
    # Absent sidecar: named, count undefined-as-absent.
    rep = _rep()
    assert rep["conceal"]["classification"] == \
        "absent-no-sidecar"
    assert rep["conceal"]["conceal_count"] is None
    assert "absent-no-sidecar" in format_opacity_report(rep)

    # Present, conceal never chosen: measured zero.
    _seed_drift({"answer": 3})
    rep = _rep()
    assert rep["conceal"]["classification"] == "never-fired"
    assert rep["conceal"]["conceal_count"] == 0
    assert rep["conceal"]["lifetime_total"] == 3

    # Present-empty writer shape: still a measured zero.
    _write(cli.PERSONALITY_DRIFT, {"lifetime": {}, "window": []})
    rep = _rep()
    assert rep["conceal"]["classification"] == "never-fired"
    assert rep["conceal"]["conceal_count"] == 0
    assert rep["conceal"]["lifetime_total"] == 0


# -- gap lines --------------------------------------------------------------

def test_gap_lines_always_present_no_claim():
    for rep in (_rep(), _rep(_state([], tick=0)),
                _rep(tracked_files=None, gitignore_text=None)):
        text = format_opacity_report(rep)
        assert "no disclosure ledger" in text
        assert "controlled reveal/withhold calibration" in text
        assert "thinker over-access is unmeasured" in text
        assert "report-calibration-to-access is unmeasured" \
            in text
        assert "no opacity, privacy, or consciousness claim" \
            in text


# -- malformed inputs -------------------------------------------------------

def test_malformed_state_raises_sanitized():
    def bad(state):
        with pytest.raises(ValueError) as exc:
            _rep(state)
        assert ZXQ not in str(exc.value)

    bad(None)
    bad([])
    state = _state()
    del state["workspace"]
    bad(state)
    state = _state()
    state["workspace"]["records"] = {"r0": {}}
    bad(state)
    state = _state()
    del state["engine"]["tick"]
    bad(state)
    state = _state()
    state["engine"]["tick"] = True
    bad(state)
    state = _state()
    state["engine"]["tick"] = math.inf
    bad(state)
    state = _state()
    state["unread"] = math.nan
    bad(state)
    state = _state()
    state["unread"] = 10 ** 30
    bad(state)
    state = _state()
    del state["config"]
    bad(state)
    state = _state()
    state["workspace"]["records"][0]["first_person"] = [ZXQ]
    bad(state)
    state = _state()
    del state["workspace"]["records"][0]["id"]
    bad(state)


def test_malformed_backup_and_view_inputs_raise():
    def bad(**kwargs):
        with pytest.raises(ValueError) as exc:
            _rep(**kwargs)
        assert ZXQ not in str(exc.value)

    bad(tracked_files="mind.db")
    bad(tracked_files={"mind.db": 1})
    bad(tracked_files=[123])
    bad(tracked_files=[True])
    bad(tracked_files=[""])
    bad(tracked_files=["/mind.db"])
    bad(tracked_files=["../mind.db"])
    bad(tracked_files=["a//b.json"])
    bad(tracked_files=[f"{ZXQ}\n.json"])
    bad(tracked_files=["a.json", "a.json"])
    bad(gitignore_text=123)
    bad(gitignore_text=None)  # tracked present, gitignore absent
    bad(tracked_files=None, gitignore_text=123)
    bad(view_size=True)
    bad(view_size=-1)
    bad(view_size=11)
    bad(view_size=math.nan)
    bad(view_size="7")


def test_malformed_drift_and_journal_raise_sanitized():
    def bad():
        with pytest.raises(ValueError) as exc:
            _rep()
        assert ZXQ not in str(exc.value)

    # Duplicate JSON keys in the drift sidecar.
    _write(cli.PERSONALITY_DRIFT,
           '{"lifetime": {}, "lifetime": {}, "window": []}')
    bad()
    # Wrong-typed / writer-impossible drift sections.
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": [], "window": []})
    bad()
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"conceal": True}, "window": []})
    bad()
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {"conceal": 0}, "window": []})
    bad()
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {ZXQ: 1}, "window": [[200, ZXQ]]})
    bad()
    _write(cli.PERSONALITY_DRIFT,
           {"lifetime": {}, "window": [], "extra": ZXQ})
    bad()
    Path(cli.PERSONALITY_DRIFT).unlink()

    # Duplicate keys in the availability journal.
    _write(Path(cli.ARCHIVE) / "availability.json",
           '{"excluded": {}, "excluded": {}}')
    bad()


def test_absent_vs_unreadable_sidecars():
    # Dangling symlink is the defined absent state.
    drift = Path(cli.PERSONALITY_DRIFT)
    drift.symlink_to(drift.parent / "missing-drift.json")
    rep = _rep()
    assert rep["conceal"]["classification"] == \
        "absent-no-sidecar"
    drift.unlink()
    # Symlink loop and FIFO fail loud, never read as absent.
    drift.symlink_to(drift)
    with pytest.raises(ValueError):
        _rep()
    drift.unlink()
    os.mkfifo(drift)
    with pytest.raises(ValueError):
        _rep()
    drift.unlink()


# -- determinism / dream isolation (pure) -----------------------------------

def test_determinism_and_order_independence():
    _seed_journal()
    _seed_drift({"answer": 5, "conceal": 2})
    rep1 = _rep(view_size=7)
    state = _state()
    state["workspace"]["records"] = list(reversed(
        state["workspace"]["records"]))
    rep2 = _rep(state, view_size=7,
                tracked_files=list(reversed(_clean_tracked())))
    assert rep1 == rep2
    assert format_opacity_report(rep1) == \
        format_opacity_report(rep2)
    assert _rep(copy.deepcopy(_state()), view_size=7) == rep1


def test_dream_record_moves_only_view_numbers():
    _seed_drift({"answer": 3})
    rep1 = _rep(view_size=7)
    state = _state()
    state["workspace"]["records"].append(
        _record("dream-1", tick=200, source="dream"))
    rep2 = _rep(state, view_size=8)
    assert rep2["view"]["records_total"] == \
        rep1["view"]["records_total"] + 1
    assert rep2["backup"] == rep1["backup"]
    assert rep2["conceal"] == rep1["conceal"]

    def non_view(text):
        return [line for line in text.splitlines()
                if "view boundary" not in line
                and not line.startswith("  summary:")]

    assert non_view(format_opacity_report(rep1)) == \
        non_view(format_opacity_report(rep2))


# -- CLI tests (synthetic stores via the conftest fixture) ------------------

def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_cli_fresh_store_report_nothing_minted():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rc, out = _run(cli.cmd_opacity, argparse.Namespace())
    assert rc == 0, out
    assert "opacity (tick 0) — read-only" in out, out
    # The synthetic tree is not a git repo: named, never clean.
    assert "unavailable-no-git" in out, out
    assert "absent-no-sidecar" in out, out
    assert "not an opacity score" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_git_repo_backup_boundary():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent
    _write(root / ".gitignore", _full_gitignore())
    _write(root / "goals.json", {"goals": []})
    _write(root / f"{ZXQ}-secret.json", {})
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "add", "-f", ".gitignore",
         "goals.json", f"{ZXQ}-secret.json", "mind.db"],
        check=True)
    rc, out = _run(cli.cmd_opacity, argparse.Namespace())
    assert rc == 0, out
    assert "VIOLATION mind.db" in out, out
    assert "private-tracked-violation" in out, out
    assert "goals.json 1" in out, out
    assert "tracked-runtime-unlisted: 1" in out, out
    assert ZXQ not in out, out


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    _write(Path(cli.ARCHIVE) / "availability.json",
           {"excluded": {}})
    _write(cli.PERSONALITY_DRIFT, {"lifetime": {}, "window": []})
    root = Path(cli.DB).parent

    def snapshot():
        # Every file byte-identical except mind.db itself:
        # subject construction rewrites the payload row with
        # identical content (CLI-construction genome item), so
        # the store is scoped to payload content below.
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}

    def payload():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    before_files, before_payload = snapshot(), payload()
    rc1, out1 = _run(cli.cmd_opacity, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_opacity, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert "conceal channel [never-fired]" in out1, out1
    assert out1 == out2, "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_zero_stdout_no_writes():
    def assert_refused():
        root = Path(cli.DB).parent
        before = {str(p.relative_to(root)): p.read_bytes()
                  for p in sorted(root.rglob("*")) if p.is_file()}
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_opacity(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        assert ZXQ not in buf.getvalue()
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing workspace section in the raw payload (loader would
    # default/rebuild it).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p.pop("workspace"))
    assert_refused()
    # Duplicate keys in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {}, "engine": {}}',))
        db.commit()
    assert_refused()
    # Corrupt drift sidecar: duplicate keys.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    Path(cli.PERSONALITY_DRIFT).write_text(
        '{"lifetime": {}, "lifetime": {}, "window": []}',
        encoding="utf-8")
    assert_refused()
    # Corrupt availability journal: duplicate keys.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _write(Path(cli.ARCHIVE) / "availability.json",
           '{"excluded": {}, "excluded": {}}')
    assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/body/conduct and never calls the drift
    or backup writers: every channel except the view boundary
    (a dream may add records at the frozen tick) is
    byte-identical across a dream tick."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_opacity, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_opacity, argparse.Namespace())
    assert rc2 == 0, out2

    def non_view(text):
        return [line for line in text.splitlines()
                if "view boundary" not in line
                and not line.startswith("  summary:")]

    assert non_view(out1) == non_view(out2), (out1, out2)


def test_help_lists_opacity(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "opacity" in capsys.readouterr().out


def test_no_shadowing_cmd_opacity():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_opacity(") == 1
    assert src.count('add_parser("opacity"') == 1
