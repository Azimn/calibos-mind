"""Critic round 2: Domain 17 goal-structure summary (2026-12-15).

Builder round 2 claims all 12 round-1 attacks fixed. This file
verifies adjacent classes cold. Key class: the new validators must
never reject writer-produced state (long observe sequences crossing
ROW_CAP eviction, reload after every save). Attacks are failing
tests; controls pin premises. Synthetic stores/sidecars only, under
pytest; live store/sidecars never touched.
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
from calibos_mind.goals import ROW_CAP, GoalTracker, report

BASE = Path(__file__).resolve().parents[2]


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


def _cap_rows(open_ticks, start=50):
    return [_row(tick=t, open_=1 if t in open_ticks else 0)
            for t in range(start, start + ROW_CAP)]


# -- KEY: writer-produced state must never false-positive --------------------

def test_writer_long_sequence_crossing_eviction_reloads(tmp_path):
    """160 observes: open run ticks 1-120 (crosses eviction), then
    zero-open; a candidate forms at 130. Save+reload throughout; the
    evicted first_tick and longest>retained-run must load, counts
    exact. New validators must not reject writer output."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    comms = {"a": _item("a", status="open", created_tick=1)}
    subject = _subject(commitments=comms)
    for tick in range(1, 161):
        if tick == 121:
            comms["a"].status = "kept"
        if tick == 130:
            comms["b"] = _item("b", status="open", created_tick=130,
                                actor="world")
        if tick == 131:
            comms["b"].status = "kept"
        subject.engine.state.tick = tick
        tracker.observe(subject, tick)
        tracker.save()
        tracker = GoalTracker(path)  # reload every tick: no false positive
    assert len(tracker.rows) == ROW_CAP
    assert tracker.rows[0]["tick"] == 61
    assert tracker.tension == {"current": 0, "longest": 120}
    assert tracker.known["a"]["first_tick"] == 1  # evicted row, retained known
    rep = report(subject, path)
    assert rep["structure"]["authored_formed"] == 1
    assert rep["structure"]["candidate_formed"] == 1
    assert rep["structure"]["ever_observed_open"] is True
    assert rep["structure"]["last_open_tick_retained"] == 130
    assert rep["structure"]["ticks_since_last_formed"] == 30


def test_writer_open_run_spanning_eviction_then_zero_reloads(tmp_path):
    """Open every tick 1-150: at cap, current=150 > trailing retained
    100 and must load. Zero at 151: current 0, longest 150 > max
    retained run, must load."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    comms = {"a": _item("a", status="open", created_tick=1)}
    subject = _subject(commitments=comms)
    for tick in range(1, 152):
        if tick == 151:
            comms["a"].status = "kept"
        subject.engine.state.tick = tick
        tracker.observe(subject, tick)
        tracker.save()
        tracker = GoalTracker(path)
        if tick == 150:
            assert tracker.tension == {"current": 150, "longest": 150}
    assert tracker.tension == {"current": 0, "longest": 150}
    rep = report(subject, path)
    assert rep["structure"]["ever_observed_open"] is True
    assert rep["structure"]["last_open_tick_retained"] == 150


def test_writer_gapped_ticks_and_late_start_reload(tmp_path):
    """Observe ticks need not be consecutive or start near 0: gapped
    ticks and a first observe at a large tick reload fine."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    comms = {"a": _item("a", status="open", created_tick=100000,
                        actor="world")}
    subject = _subject(commitments=comms)
    for i in range(120):
        tick = 100000 + i * 7
        subject.engine.state.tick = tick
        tracker.observe(subject, tick)
        tracker.save()
        tracker = GoalTracker(path)
    assert tracker.tension == {"current": 120, "longest": 120}
    rep = report(subject, path)
    assert rep["structure"]["candidate_formed"] == 1


# -- tension coherence at cap boundaries -------------------------------------

def test_tension_cap_boundary_controls(tmp_path):
    """At cap: longest == max retained run loads; current spanning
    evicted+retained loads; a zero inside the retained window bounds
    current exactly (current above trailing raises even at cap);
    longest below max retained run raises; current > longest raises."""
    subject = _subject(tick=200)
    all_open = _cap_rows(set(range(50, 150)))
    p = _write(tmp_path / "a.json", rows=all_open,
               tension={"current": 150, "longest": 150})
    assert report(subject, p)["tension"]["current"] == 150
    p = _write(tmp_path / "b.json", rows=all_open,
               tension={"current": 100, "longest": 100})
    assert report(subject, p)["tension"]["longest"] == 100
    # Zero at tick 140, trailing open run 9: current must be exactly 9.
    rows = _cap_rows(set(range(50, 150)) - {140})
    p = _write(tmp_path / "c.json", rows=rows,
               tension={"current": 9, "longest": 140})
    assert report(subject, p)["tension"]["current"] == 9
    p = _write(tmp_path / "d.json", rows=rows,
               tension={"current": 50, "longest": 140})
    with pytest.raises(ValueError):
        report(subject, p)
    # Longest below the max retained run (90) at cap.
    p = _write(tmp_path / "e.json", rows=rows,
               tension={"current": 9, "longest": 89})
    with pytest.raises(ValueError):
        report(subject, p)
    # Current above longest at cap.
    p = _write(tmp_path / "f.json", rows=all_open,
               tension={"current": 120, "longest": 110})
    with pytest.raises(ValueError):
        report(subject, p)


def test_huge_tension_beyond_observation_bound_raises(tmp_path):
    """ATTACK: observations are distinct non-negative ticks, so with
    latest retained tick 149 there were at most 150 observations;
    tension current/longest above latest_tick+1 is writer-impossible
    at any cap. A huge longest currently loads and makes
    ever_observed_open a phantom claim."""
    subject = _subject(tick=149)
    zero_rows = _cap_rows(set())  # ticks 50..149, all zero-open
    p = _write(tmp_path / "a.json", rows=zero_rows,
               tension={"current": 0, "longest": 10 ** 18})
    with pytest.raises(ValueError):
        report(subject, p)
    p = _write(tmp_path / "b.json", rows=zero_rows,
               tension={"current": 0, "longest": 151})
    with pytest.raises(ValueError):
        report(subject, p)
    open_rows = _cap_rows(set(range(50, 150)))
    p = _write(tmp_path / "c.json", rows=open_rows,
               tension={"current": 151, "longest": 151})
    with pytest.raises(ValueError):
        report(subject, p)
    # Boundary control: exactly latest+1 loads (observed every tick).
    p = _write(tmp_path / "d.json", rows=open_rows,
               tension={"current": 150, "longest": 150})
    assert report(subject, p)["structure"]["ever_observed_open"] is True


# -- first_tick at cap edges ---------------------------------------------------

def test_first_tick_cap_edges(tmp_path):
    """At cap: first_tick == oldest retained and == latest retained
    load; a gap between retained ticks and after-latest raise even
    at cap; older-than-all-retained loads; huge first_tick raises."""
    subject = _subject(tick=300)
    rows = [_row(tick=t) for t in range(50, 50 + 2 * ROW_CAP, 2)]  # 50..248 even
    assert len(rows) == ROW_CAP
    for name, first, ok in (("oldest", 50, True), ("latest", 248, True),
                            ("older", 49, True), ("gap", 51, False),
                            ("after", 249, False),
                            ("huge", 10 ** 18, False)):
        p = _write(tmp_path / f"{name}.json", rows=rows,
                   known={"x": _entry(first_tick=first)})
        if ok:
            assert report(subject, p)["structure"]["candidate_formed"] == 1
        else:
            with pytest.raises(ValueError):
                report(subject, p)


# -- known vs rows population coherence ---------------------------------------

def test_known_smaller_than_row_population_raises(tmp_path):
    """ATTACK: observe() adds every live commitment id to known in
    the same call that writes the row, and known never shrinks, so
    len(known) >= every retained row's total commitment count, and
    entries first seen at a row tick were live at that tick (count
    <= that row's total). A row showing 5 commitments with empty
    known currently loads: formed counts contradict retained rows."""
    subject = _subject(tick=5)
    row = _row(tick=1, commitments={"open": 0, "overdue": 0, "kept": 5,
                                    "broken": 0, "released": 0})
    p = _write(tmp_path / "a.json", rows=[row], known={})
    with pytest.raises(ValueError):
        report(subject, p)
    # 3 entries first seen at tick 1 but row total at tick 1 is 2.
    row2 = _row(tick=1, commitments={"open": 0, "overdue": 0, "kept": 2,
                                     "broken": 0, "released": 0})
    known = {cid: _entry(first_tick=1) for cid in ("a", "b", "c")}
    p = _write(tmp_path / "b.json", rows=[row2], known=known)
    with pytest.raises(ValueError):
        report(subject, p)
    # Control: known >= row total loads (deletions make known larger).
    p = _write(tmp_path / "c.json", rows=[row2],
               known={cid: _entry(first_tick=1) for cid in ("a", "b")})
    assert report(subject, p)["structure"]["candidate_formed"] == 2


# -- observe guards / atomicity -------------------------------------------------

def test_observe_non_advancing_tick_refused_atomically(tmp_path):
    """Equal and lesser observe ticks refuse before mutating: rows,
    known, tension, and the saved file are unchanged."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    subject = _subject(tick=5, commitments={
        "a": _item("a", status="open", created_tick=5)})
    tracker.observe(subject, 5)
    tracker.save()
    before = path.read_bytes()
    state_before = (tracker.rows, tracker.known, tracker.tension)
    subject2 = _subject(tick=5, commitments={
        "a": _item("a", status="open", created_tick=5),
        "b": _item("b", status="open", created_tick=5, actor="world")})
    for bad_tick in (5, 4, True, 5.0):
        with pytest.raises(ValueError):
            tracker.observe(subject2, bad_tick)
    assert (tracker.rows, tracker.known, tracker.tension) == state_before
    assert path.read_bytes() == before


def test_observe_str_raising_actor_or_description_atomic(tmp_path):
    """str() raising on actor/description must not half-apply: no
    known entry, row, or tension change, file untouched."""
    class Boom:
        def __str__(self):
            raise RuntimeError("boom")

    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    tracker.observe(_subject(tick=1), 1)
    tracker.save()
    before = path.read_bytes()
    for field in ("actor", "description"):
        item = _item("x", status="open", created_tick=2)
        setattr(item, field, Boom())
        subject = _subject(tick=2, commitments={"x": item})
        with pytest.raises(Exception):
            tracker.observe(subject, 2)
        assert tracker.known == {}
        assert len(tracker.rows) == 1
        assert tracker.tension == {"current": 0, "longest": 0}
        assert path.read_bytes() == before


def test_observe_after_corrupt_sidecar_file_unchanged(tmp_path):
    """Constructor raises on corrupt sidecar; file byte-identical."""
    path = tmp_path / "goals.json"
    path.write_text('{"rows": [], "known": {}}', encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        GoalTracker(path)
    assert path.read_bytes() == before


def test_observe_surrogate_text_save_reloads_not_truncates(tmp_path):
    """ATTACK: a lone-surrogate description/actor is loadable from a
    sidecar (\\ud800 escape) and recordable by observe(), but save()
    writes ensure_ascii=False as UTF-8: UnicodeEncodeError mid-write
    truncates the existing sidecar. Whatever observe/load accepts,
    save must persist reloadably (or refuse before touching the
    file)."""
    path = tmp_path / "goals.json"
    _write(path, rows=[_row(tick=1)],
           known={"x": _entry(description="bad \ud800 text")})
    before = path.read_bytes()
    tracker = GoalTracker(path)  # loads: validator accepts it
    tracker.observe(_subject(tick=2), 2)
    tracker.save()  # must not raise / truncate
    reloaded = GoalTracker(path)
    assert reloaded.known["x"]["description"] == "bad \ud800 text"
    assert len(reloaded.rows) == 2
    assert path.read_bytes() != before  # genuinely saved the new row
    # Same via observe() recording a fresh surrogate description.
    path2 = tmp_path / "goals2.json"
    tracker2 = GoalTracker(path2)
    subject = _subject(tick=1, commitments={
        "y": _item("y", status="open", created_tick=1,
                   description="s \udfff", actor="w\ud800rld")})
    tracker2.observe(subject, 1)
    tracker2.save()
    reloaded2 = GoalTracker(path2)
    assert reloaded2.known["y"]["description"] == "s \udfff"
    assert reloaded2.known["y"]["kind"] == "candidate"


def test_observe_non_str_commitment_id_never_bricks(tmp_path):
    """ATTACK: commitment ids 1 and '1' both record; save() emits
    duplicate JSON keys '1' and reload raises -- observe bricks the
    sidecar. A single int id likewise re-detects as new after
    reload (int vs str key). Refuse atomically or coerce coherently:
    anything written must reload with stable identity."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    subject = _subject(tick=1, commitments={
        1: _item(1, status="open", created_tick=1),
        "1": _item("1", status="open", created_tick=1, actor="world")})
    try:
        tracker.observe(subject, 1)
    except ValueError:
        assert tracker.known == {} and tracker.rows == []
        assert not path.exists()
    else:
        tracker.save()
        reloaded = GoalTracker(path)  # must not raise duplicate keys
        assert len(reloaded.known) == 2
    # Single int id: refuse, or reload + re-observe without re-detect.
    path2 = tmp_path / "goals2.json"
    tracker2 = GoalTracker(path2)
    subject2 = _subject(tick=1, commitments={
        7: _item(7, status="open", created_tick=1)})
    try:
        tracker2.observe(subject2, 1)
    except ValueError:
        assert tracker2.known == {}
    else:
        tracker2.save()
        reloaded2 = GoalTracker(path2)
        subject2.engine.state.tick = 2
        reloaded2.observe(subject2, 2)
        assert len(reloaded2.known) == 1


def test_empty_string_known_id_round_trips(tmp_path):
    """Control: empty-string commitment id is coherent writer output
    via observe; it round-trips and counts once, one formed line."""
    path = tmp_path / "goals.json"
    tracker = GoalTracker(path)
    subject = _subject(tick=1, commitments={
        "": _item("", status="open", created_tick=1)})
    tracker.observe(subject, 1)
    tracker.save()
    rep = report(subject, path)
    assert rep["structure"]["authored_formed"] == 1
    assert rep["formed"][0]["id"] == ""


# -- future-created live commitments --------------------------------------------

def test_future_created_commitment_report_and_observe_raise(tmp_path):
    """ATTACK: builder's observe guard refuses a future-created open
    commitment only when it is the oldest (negative age). report()
    happily returns oldest_open_age=-94 and cmd_goals prints it; a
    future-created commitment beside an older open one observes
    fine; a future-created resolved one counts in kept_share.
    created_tick > tick is the same future incoherence as a future
    first_tick/row: ValueError, no partial report, no mutation."""
    path = tmp_path / "goals.json"
    future_open = _subject(tick=5, commitments={
        "f": _item("f", status="open", created_tick=99)})
    with pytest.raises(ValueError):
        report(future_open, path)
    future_kept = _subject(tick=5, commitments={
        "f": _item("f", status="kept", created_tick=99)})
    with pytest.raises(ValueError):
        report(future_kept, path)
    tracker = GoalTracker(path)
    mixed = _subject(tick=5, commitments={
        "old": _item("old", status="open", created_tick=0),
        "f": _item("f", status="open", created_tick=99, actor="world")})
    with pytest.raises(ValueError):
        tracker.observe(mixed, 5)
    assert tracker.known == {} and tracker.rows == []
    assert tracker.tension == {"current": 0, "longest": 0}


# -- exact shape / duplicate keys, nested ---------------------------------------

def test_nested_duplicate_keys_and_expectations_shape_raise(tmp_path):
    """Duplicate keys inside row commitments/expectations raise;
    expectations sub-object exact shape (extra/missing) raises;
    bool tension raises; unicode-escaped duplicate top key raises."""
    subject = _subject()
    row_json = ('{"tick": 1, "open": 0, "oldest_open_age": null,'
                ' "commitments": {"open": 0, "open": 0, "overdue": 0,'
                ' "kept": 0, "broken": 0, "released": 0},'
                ' "due_soon": 0, "open_expectations": 0,'
                ' "expectations": {"pending": 0, "confirmed": 0,'
                ' "violated": 0, "expired": 0}}')
    p = tmp_path / "dupc.json"
    p.write_text('{"rows": [' + row_json + '], "known": {},'
                 ' "tension": {"current": 0, "longest": 0}}',
                 encoding="utf-8")
    with pytest.raises(ValueError):
        report(subject, p)
    p = tmp_path / "dupe.json"
    p.write_text('{"rows": [], "known": {}, "row\\u0073": [],'
                 ' "tension": {"current": 0, "longest": 0}}',
                 encoding="utf-8")
    with pytest.raises(ValueError):
        report(subject, p)
    for name, exp in (("extra", {"pending": 0, "confirmed": 0,
                                 "violated": 0, "expired": 0, "x": 0}),
                      ("missing", {"pending": 0, "confirmed": 0,
                                   "violated": 0})):
        p = _write(tmp_path / f"{name}.json",
                   rows=[_row(tick=1, expectations=exp)])
        with pytest.raises(ValueError):
            report(subject, p)
    p = _write(tmp_path / "bool.json",
               tension={"current": False, "longest": 0})
    with pytest.raises(ValueError):
        report(subject, p)


# -- cmd_drift build-then-print, other malformed classes ------------------------

def test_cmd_drift_malformed_goals_variants_print_nothing(monkeypatch):
    """Missing section / duplicate keys / tension-incoherent /
    future first_tick goals sidecars: cmd_drift raises ValueError
    with stdout empty (build-then-print covers every section)."""
    real_subject = cli._subject
    monkeypatch.setattr(cli, "_subject", lambda: _subject(tick=5))
    monkeypatch.setattr(cli, "_subject", real_subject)
    # subject stub lacks inspect(); use the real tmp store instead.
    # Restore ONLY _subject: monkeypatch.undo() would also revert the
    # conftest live-store redirect fixture and point cli.GOALS/DB at
    # the live tree (builder round 3 safety repair, assertions
    # unchanged; the undo form overwrote the live goals.json).
    cli.cmd_init(argparse.Namespace(force=False))
    cli._run_tick(cli._subject())
    variants = [
        '{"rows": [], "known": {}}',
        '{"rows": [], "known": {}, "tension": {"current": 0,'
        ' "longest": 0}, "tension": {"current": 0, "longest": 9}}',
        json.dumps({"rows": [], "known": {},
                    "tension": {"current": 0, "longest": 3}}),
        json.dumps({"rows": [_row(tick=1)],
                    "known": {"x": _entry(first_tick=99)},
                    "tension": {"current": 0, "longest": 0}}),
    ]
    for text in variants:
        cli.GOALS.write_text(text, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError):
            cli.cmd_drift(argparse.Namespace(window=10))
        assert buf.getvalue() == "", buf.getvalue()


def test_cmd_goals_and_drift_read_only_byte_identical():
    """Genome read-only: goals+drift leave the sidecar byte-identical
    (payload scope; CLI construction mtime is the known exception)."""
    cli.cmd_init(argparse.Namespace(force=False))
    cli._run_tick(cli._subject())
    before = cli.GOALS.read_bytes()
    for cmd, ns in ((cli.cmd_goals, argparse.Namespace()),
                    (cli.cmd_drift, argparse.Namespace(window=10))):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd(ns)
        assert buf.getvalue()
    assert cli.GOALS.read_bytes() == before


def test_init_force_wipes_corrupt_goals_sidecar():
    """Genome reseed: cmd_init --force wipes goals.json before
    construction, so a corrupt sidecar never bricks a reseed."""
    cli.cmd_init(argparse.Namespace(force=False))
    cli.GOALS.write_text("{corrupt", encoding="utf-8")
    cli.cmd_init(argparse.Namespace(force=True))
    assert not cli.GOALS.exists()
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_goals(argparse.Namespace())
    assert "kept share undefined" in buf.getvalue()


# -- kept_share rendering boundaries ---------------------------------------------

def test_kept_share_rendering_boundaries(monkeypatch):
    """1/20000 (=0.00005), 19999/20000 (=0.99995), 1/3: nonzero
    never renders 0.0000, non-one never 1.0000, dict value exact."""
    for kept, broken in ((1, 19999), (19999, 1), (1, 2)):
        commitments = {}
        for i in range(kept):
            commitments[f"k{i}"] = _item(f"k{i}", status="kept")
        for i in range(broken):
            commitments[f"b{i}"] = _item(f"b{i}", status="broken")
        subject = _subject(tick=5, commitments=commitments)
        monkeypatch.setattr(cli, "_subject", lambda s=subject: s)
        if cli.GOALS.exists():
            cli.GOALS.unlink()
        rep = report(subject, cli.GOALS)
        assert rep["structure"]["kept_share"] == kept / (kept + broken)
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_goals(argparse.Namespace())
        out = buf.getvalue()
        assert "kept share 0.0000" not in out, out
        assert "kept share 1.0000" not in out, out
        if (kept, broken) == (1, 2):
            assert "kept share 0.3333" in out, out


# -- genome: no shadowed definitions ----------------------------------------------

def test_no_shadowed_definitions_r2():
    """Genome: exactly one cmd_drift/cmd_goals/_truncate_escaped in
    cli.py, one report/GoalTracker in goals.py, no duplicate method
    definitions inside GoalTracker."""
    for fname, names in (("calibos_mind/cli.py",
                          ("cmd_drift", "cmd_goals", "_truncate_escaped")),
                         ("calibos_mind/goals.py", ("report", "GoalTracker"))):
        tree = ast.parse((BASE / fname).read_text(encoding="utf-8"))
        defs = [n.name for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        for name in names:
            assert defs.count(name) == 1, (fname, name)
    tree = ast.parse((BASE / "calibos_mind/goals.py").read_text(
        encoding="utf-8"))
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "GoalTracker")
    methods = [n.name for n in cls.body if isinstance(n, ast.FunctionDef)]
    assert len(methods) == len(set(methods)), methods
