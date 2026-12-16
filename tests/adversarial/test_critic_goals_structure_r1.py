"""Critic round 1: Domain 17 goal-structure summary (2026-12-15).

Cold brief: spec + diff only. Every objection is a failing test or a
passing control pinning a premise. Synthetic stores/sidecars only,
under pytest (conftest autouse fixture redirects every cli path to a
tmp tree); the live store/sidecars are never touched.

Attack classes:
- Silent-zero on missing sidecar sections (regression genome): save()
  always writes rows/known/tension; a sidecar missing a section is
  malformed, not a fresh empty population.
- Documented exact shape ("No other fields", goals.py docstring):
  extra fields and duplicate JSON keys must not be silently absorbed.
- Tension vs rows coherence: ever_observed_open is now a reported
  structure claim derived from tension.longest; tension that
  contradicts the retained rows (when no cap eviction can explain it)
  is a false claim, not data.
- Row sequence coherence: observe() is fed once per waking tick with
  a strictly increasing tick and caps rows at ROW_CAP; duplicate /
  non-monotonic / over-cap rows are writer-impossible and corrupt
  latest_observation_tick / new_in_latest_observation.
- Known first_tick vs rows: observe() records a newly seen id and
  the snapshot row in the same call at the same tick; with fewer
  than ROW_CAP rows nothing was evicted, so every first_tick must
  be a retained row tick.
- observe() self-bricking: anything observe()+save() writes must
  reload. kind is derived from item.actor but the stored actor is
  str(item.actor); a non-str actor whose str() is "self" saves a
  candidate/"self" pair the new coherence validator then rejects,
  bricking the next tick's tracker construction. Negative observe
  tick likewise saves an unloadable row.
- cmd_drift partial print: the new future-tick validation raises
  inside goals_report AFTER drift has printed its earlier sections.
  Precedent (cmd_relationships): build in full, print after, so a
  malformed sidecar raises before any partial report.
- kept_share rendering: a nonzero share must not render as 0.0000
  (quiet zero in the text layer), nor a non-1 share as 1.0000.
- Controls: cap-eviction-legitimate tension/first_tick, escape
  injectivity + \\xNN/\\uNNNN truncation boundaries, bool/float
  rejection, read-only/no-mint/determinism, exact key sets,
  writer-producible empty/near-self actors, known ids absent from
  the live population still counted (historical formed set, per the
  builder's seeded fitness test), no shadowed definitions.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.decisions import _one_line
from calibos_mind.goals import ROW_CAP, GoalTracker, report

BASE = Path(__file__).resolve().parents[2]


# -- fixtures ---------------------------------------------------------------

def _item(cid, status="kept", created_tick=0, due_tick=None,
          actor="self", description="d"):
    return SimpleNamespace(id=cid, status=status,
                           created_tick=created_tick, due_tick=due_tick,
                           actor=actor, description=description)


def _subject(tick=5, commitments=None, expectations=None):
    return SimpleNamespace(
        engine=SimpleNamespace(state=SimpleNamespace(tick=tick)),
        continuity=SimpleNamespace(state=SimpleNamespace(
            commitments=commitments or {},
            expectations=expectations or {})))


def _row(tick=1, open_=0, **over):
    row = {"tick": tick, "open": open_,
           "oldest_open_age": tick if open_ else None,
           "commitments": {"open": open_, "overdue": 0, "kept": 0,
                           "broken": 0, "released": 0},
           "due_soon": 0, "open_expectations": 0,
           "expectations": {"pending": 0, "confirmed": 0, "violated": 0,
                            "expired": 0}}
    row.update(over)
    return row


def _write(path, rows=None, known=None, tension=None):
    path.write_text(json.dumps({
        "rows": rows if rows is not None else [],
        "known": known if known is not None else {},
        "tension": tension if tension is not None
        else {"current": 0, "longest": 0}}), encoding="utf-8")
    return path


def _entry(actor="world", kind="candidate", first_tick=1, description="d"):
    return {"actor": actor, "description": description, "kind": kind,
            "first_tick": first_tick}


# -- silent zero on missing sections (genome) --------------------------------

def test_missing_sidecar_sections_raise_not_silent_zero(tmp_path):
    """save() always writes rows+known+tension. A sidecar missing any
    section (or tension keys) is malformed: ValueError, never a fresh
    structure report of zeros/undefined."""
    subject = _subject()
    cases = {
        "empty-object": {},
        "no-rows": {"known": {}, "tension": {"current": 0, "longest": 0}},
        "no-known": {"rows": [], "tension": {"current": 0, "longest": 0}},
        "no-tension": {"rows": [], "known": {}},
        "tension-empty": {"rows": [], "known": {}, "tension": {}},
        "tension-no-longest": {"rows": [], "known": {},
                               "tension": {"current": 0}},
        "tension-no-current": {"rows": [], "known": {},
                               "tension": {"longest": 0}},
    }
    for name, data in cases.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ValueError):
            GoalTracker(path)
        with pytest.raises(ValueError):
            report(subject, path)


def test_extra_fields_raise_exact_shape(tmp_path):
    """goals.py documents the sidecar shape with 'No other fields'.
    Extra top-level/row/known/tension fields are writer-impossible
    and must fail loud, not be silently dropped on the next save."""
    subject = _subject()
    good_row = _row(tick=1)
    cases = {}
    p = tmp_path / "top.json"
    p.write_text(json.dumps({"rows": [], "known": {},
                             "tension": {"current": 0, "longest": 0},
                             "surprise": 1}), encoding="utf-8")
    cases["top"] = p
    cases["row"] = _write(tmp_path / "row.json",
                          rows=[dict(good_row, surprise=1)])
    cases["known"] = _write(
        tmp_path / "known.json", rows=[_row(tick=1)],
        known={"x": dict(_entry(), surprise=1)})
    cases["tension"] = _write(
        tmp_path / "tension.json",
        tension={"current": 0, "longest": 0, "surprise": 1})
    cases["row-commitments"] = _write(
        tmp_path / "rowc.json",
        rows=[_row(tick=1, commitments={"open": 0, "overdue": 0,
                                        "kept": 0, "broken": 0,
                                        "released": 0, "surprise": 1})])
    for name, path in cases.items():
        with pytest.raises(ValueError):
            report(subject, path)


def test_duplicate_json_keys_raise(tmp_path):
    """Duplicate keys: json.loads last-wins would let a second
    'tension'/'kind' silently override the first, flipping
    ever_observed_open or authored/candidate counts. save() never
    emits duplicates; malformed must raise."""
    subject = _subject()
    dup_tension = tmp_path / "dup-tension.json"
    dup_tension.write_text(
        '{"rows": [], "known": {},'
        ' "tension": {"current": 0, "longest": 5},'
        ' "tension": {"current": 0, "longest": 0}}', encoding="utf-8")
    with pytest.raises(ValueError):
        report(subject, dup_tension)
    dup_kind = tmp_path / "dup-kind.json"
    dup_kind.write_text(
        '{"rows": [{"tick": 1, "open": 0, "oldest_open_age": null,'
        ' "commitments": {"open": 0, "overdue": 0, "kept": 0,'
        ' "broken": 0, "released": 0}, "due_soon": 0,'
        ' "open_expectations": 0, "expectations": {"pending": 0,'
        ' "confirmed": 0, "violated": 0, "expired": 0}}],'
        ' "known": {"x": {"actor": "self", "description": "d",'
        ' "kind": "candidate", "kind": "authored", "first_tick": 1}},'
        ' "tension": {"current": 0, "longest": 0}}', encoding="utf-8")
    with pytest.raises(ValueError):
        report(subject, dup_kind)


# -- tension vs rows coherence ----------------------------------------------

def test_tension_longest_without_any_open_row_raises(tmp_path):
    """longest > 0 with no rows, or with only zero-open rows and no
    cap eviction possible (< ROW_CAP rows), contradicts the retained
    evidence: ever_observed_open would be a false structure claim."""
    subject = _subject()
    p1 = _write(tmp_path / "a.json", rows=[],
                tension={"current": 0, "longest": 3})
    with pytest.raises(ValueError):
        report(subject, p1)
    p2 = _write(tmp_path / "b.json",
                rows=[_row(tick=1), _row(tick=2), _row(tick=3)],
                tension={"current": 0, "longest": 2})
    with pytest.raises(ValueError):
        report(subject, p2)


def test_tension_current_contradicting_rows_raises(tmp_path):
    """current > 0 while the latest retained row has zero open is
    impossible at any cap (a zero observation resets current).
    With < ROW_CAP rows, current must equal the trailing open run
    and longest the maximum open run exactly."""
    subject = _subject()
    p1 = _write(tmp_path / "a.json",
                rows=[_row(tick=1, open_=1), _row(tick=2)],
                tension={"current": 1, "longest": 1})
    with pytest.raises(ValueError):
        report(subject, p1)
    p2 = _write(tmp_path / "b.json",
                rows=[_row(tick=1, open_=1), _row(tick=2, open_=1),
                      _row(tick=3, open_=1)],
                tension={"current": 1, "longest": 3})
    with pytest.raises(ValueError):
        report(subject, p2)
    p3 = _write(tmp_path / "c.json",
                rows=[_row(tick=1, open_=1), _row(tick=2, open_=1)],
                tension={"current": 2, "longest": 5})
    with pytest.raises(ValueError):
        report(subject, p3)


def test_cap_eviction_legitimate_tension_and_first_tick(tmp_path):
    """Control: at exactly ROW_CAP retained rows, eviction explains
    longest > 0 with all-zero retained rows and a first_tick older
    than every retained row. Must NOT raise (no over-validation)."""
    rows = [_row(tick=t) for t in range(50, 50 + ROW_CAP)]
    path = _write(tmp_path / "cap.json", rows=rows,
                  known={"old": _entry(first_tick=10)},
                  tension={"current": 0, "longest": 5})
    rep = report(_subject(tick=149), path)
    assert rep["structure"]["ever_observed_open"] is True
    assert rep["structure"]["last_open_tick_retained"] is None
    assert rep["structure"]["ticks_since_last_formed"] == 139
    assert rep["observed_ticks"] == ROW_CAP


# -- row sequence coherence ---------------------------------------------------

def test_duplicate_or_nonmonotonic_row_ticks_raise(tmp_path):
    """One row per waking tick, tick strictly increasing: duplicate
    or decreasing row ticks are writer-impossible and corrupt
    latest_observation_tick/new_in_latest_observation."""
    subject = _subject()
    for name, ticks in (("dup", [1, 2, 2]), ("down", [1, 3, 2]),
                        ("same", [2, 2])):
        path = _write(tmp_path / f"{name}.json",
                      rows=[_row(tick=t) for t in ticks])
        with pytest.raises(ValueError):
            report(subject, path)


def test_rows_over_cap_raise(tmp_path):
    """save() caps rows at ROW_CAP; 101 retained rows cannot be
    writer output."""
    rows = [_row(tick=t) for t in range(1, ROW_CAP + 2)]
    path = _write(tmp_path / "over.json", rows=rows)
    with pytest.raises(ValueError):
        report(_subject(tick=ROW_CAP + 1), path)


def test_known_first_tick_must_be_a_row_tick_below_cap(tmp_path):
    """observe() adds a known entry and its snapshot row in the same
    call at the same tick. Below ROW_CAP nothing was evicted, so a
    first_tick matching no retained row (or known with no rows) is
    writer-impossible; ticks_since_last_formed would be phantom."""
    subject = _subject()
    p1 = _write(tmp_path / "a.json", rows=[_row(tick=2), _row(tick=3)],
                known={"x": _entry(first_tick=1)})
    with pytest.raises(ValueError):
        report(subject, p1)
    p2 = _write(tmp_path / "b.json", rows=[],
                known={"x": _entry(first_tick=1)})
    with pytest.raises(ValueError):
        report(subject, p2)


# -- observe() self-bricking --------------------------------------------------

def test_observe_non_str_actor_str_self_reloads_coherently(tmp_path):
    """kind derives from item.actor == 'self' but the stored actor is
    str(item.actor). A non-str actor stringifying to 'self' currently
    saves candidate/'self', which the new coherence validator
    rejects on reload -- bricking the next tick. Whatever observe()
    writes must reload, with kind coherent with the stored actor."""
    class Actor:
        def __str__(self):
            return "self"

    subject = _subject(tick=1, commitments={
        "c1": _item("c1", status="open", actor=Actor())})
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    tracker.observe(subject, 1)
    tracker.save()
    reloaded = GoalTracker(path)  # must not raise
    entry = reloaded.known["c1"]
    assert entry["actor"] == "self"
    assert entry["kind"] == "authored"
    rep = report(subject, path)
    assert rep["structure"]["authored_formed"] == 1
    assert rep["structure"]["candidate_formed"] == 0


def test_observe_negative_tick_refused(tmp_path):
    """observe() accepts tick=-1 and saves a row its own loader
    rejects (non-negative tick). Refuse at observe time."""
    tracker = GoalTracker(tmp_path / "goals.json")
    with pytest.raises(ValueError):
        tracker.observe(_subject(tick=0), -1)


# -- cmd_drift partial print ---------------------------------------------------

def test_cmd_drift_future_row_prints_nothing_before_raising():
    """The new future-tick validation fires inside cmd_drift's goals
    section, after drift/traits lines have printed: a partial report
    followed by ValueError. Build-then-print (cmd_relationships
    precedent): stdout must stay empty on malformed sidecar."""
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        subject.continuity.create_commitment(
            "self", "drift partial", beneficiary="self",
            tick=subject.engine.state.tick, commitment_id="dp-1")
    cli._run_tick(subject)  # tick 1, goals sidecar written
    _write(cli.GOALS, rows=[_row(tick=99)])
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError, match="future"):
        cli.cmd_drift(argparse.Namespace(window=10))
    assert buf.getvalue() == "", buf.getvalue()


def test_cmd_goals_incoherent_prints_nothing(monkeypatch):
    """Control: cmd_goals itself validates before printing."""
    monkeypatch.setattr(cli, "_subject", lambda: _subject(tick=5))
    _write(cli.GOALS, rows=[_row(tick=1)],
           known={"x": _entry(actor="self", kind="candidate")})
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_goals(argparse.Namespace())
    assert buf.getvalue() == ""


# -- kept_share rendering -------------------------------------------------------

def test_kept_share_tiny_nonzero_not_rendered_quiet_zero(monkeypatch):
    """1 kept of 100000 resolved: dict share is 1e-05 but .4f renders
    'kept share 0.0000' -- a quiet zero in the text layer while kept
    > 0. Symmetrically 99999/100000 must not render 1.0000."""
    for kept, broken in ((1, 99999), (99999, 1)):
        commitments = {}
        for i in range(kept):
            commitments[f"k{i}"] = _item(f"k{i}", status="kept")
        for i in range(broken):
            commitments[f"b{i}"] = _item(f"b{i}", status="broken")
        subject = _subject(tick=5, commitments=commitments)
        monkeypatch.setattr(cli, "_subject", lambda s=subject: s)
        if cli.GOALS.exists():
            cli.GOALS.unlink()
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_goals(argparse.Namespace())
        out = buf.getvalue()
        assert "kept share 0.0000" not in out, out
        assert "kept share 1.0000" not in out, out


# -- controls -------------------------------------------------------------------

def test_bool_float_string_counts_raise(tmp_path):
    """Control: bool/float/str counts never pass as ints."""
    subject = _subject()
    cases = [
        _write(tmp_path / "a.json", rows=[_row(tick=1)],
               known={"x": _entry(first_tick=True)}),
        _write(tmp_path / "b.json", rows=[_row(tick=1.0)]),
        _write(tmp_path / "c.json", tension={"current": 0,
                                             "longest": True}),
        _write(tmp_path / "d.json", rows=[_row(tick=1, open_="1")]),
    ]
    for path in cases:
        with pytest.raises(ValueError):
            report(subject, path)


def test_escape_injectivity_and_truncation_boundaries():
    """Control: literal backslash sequences never collide with real
    control escapes; \\xNN (4) and \\uNNNN (6) tokens are never split
    at the 80-char truncation boundary, exact fits are kept."""
    pairs = [("\\n", "\n"), ("\\r", "\r"), ("\\x1b", "\x1b"),
             ("\\\\", "\\"), ("\\u2028", "\u2028"),
             ("a\r\nb", "a\nb"), ("a\r\nb", "a\rb")]
    for a, b in pairs:
        assert _one_line(a) != _one_line(b), (a, b)
    trunc = cli._truncate_escaped
    # \x1b token straddling: 77 a + 4 = 81 > 80, dropped whole.
    assert trunc(_one_line("a" * 77 + "\x1b")) == "a" * 77
    # exact fit: 76 a + 4 = 80.
    assert trunc(_one_line("a" * 76 + "\x1b")) == "a" * 76 + "\\x1b"
    # surrogate \ud800 token straddling: 75 a + 6 = 81, dropped.
    assert trunc(_one_line("a" * 75 + "\ud800")) == "a" * 75
    # exact fit: 74 a + 6 = 80.
    assert trunc(_one_line("a" * 74 + "\ud800")) == "a" * 74 + "\\ud800"
    # bidi override escaped, never raw.
    assert _one_line("x\u202ey") == "x\\u202ey"


def test_read_only_no_mint_determinism_exact_keys(monkeypatch):
    """Control: missing sidecar stays missing, repeat renders are
    byte-identical, structure/existing key sets exact."""
    subject = _subject(tick=5, commitments={
        "k1": _item("k1", status="kept")})
    monkeypatch.setattr(cli, "_subject", lambda: subject)
    assert not cli.GOALS.exists()
    rep = report(subject, cli.GOALS)
    assert set(rep) == {"tick", "commitments", "expectations",
                        "tension", "formed",
                        "new_in_latest_observation", "observed_ticks",
                        "latest_observation_tick", "structure"}
    assert set(rep["structure"]) == {
        "authored_formed", "candidate_formed", "active_intentions",
        "resolved_total", "kept_share", "ever_observed_open",
        "last_open_tick_retained", "ticks_since_last_formed"}
    assert rep["structure"]["kept_share"] == 1.0
    outs = []
    for _ in range(2):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_goals(argparse.Namespace())
        outs.append(buf.getvalue())
    assert outs[0] == outs[1]
    assert not cli.GOALS.exists()


def test_writer_producible_actors_and_historical_known(tmp_path):
    """Controls against over-validation: empty actor and near-self
    actors ('self ', 'Self') are candidate-coherent writer output;
    a known id absent from the live population still counts (the
    formed set is historical -- builder's seeded fitness premise)."""
    path = _write(
        tmp_path / "g.json", rows=[_row(tick=1), _row(tick=2)],
        known={"a": _entry(actor="", first_tick=1),
               "b": _entry(actor="self ", first_tick=2),
               "c": _entry(actor="Self", first_tick=2),
               "gone": _entry(actor="world", first_tick=1)})
    rep = report(_subject(tick=5), path)
    assert rep["structure"]["candidate_formed"] == 4
    assert rep["structure"]["authored_formed"] == 0
    assert rep["structure"]["ticks_since_last_formed"] == 3


def test_no_shadowed_definitions():
    """Genome: exactly one definition each of the touched entry
    points (duplicate cmd_init class)."""
    for fname, names in (("calibos_mind/cli.py",
                          ("cmd_goals", "_truncate_escaped")),
                         ("calibos_mind/goals.py",
                          ("report", "GoalTracker"))):
        tree = ast.parse((BASE / fname).read_text(encoding="utf-8"))
        defs = [n.name for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        for name in names:
            assert defs.count(name) == 1, (fname, name, defs.count(name))
