"""Tests for the decisions report instrument (Domain 14, Decision Making).

All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched.

The instrument: calibos_mind/decisions.py — a read-only report over
counterfactuals.json (habit-bypass traces: the habit-chosen action
and the deliberated action it displaced) plus ambivalence.json
(contested-margin markers) and the current tick. It owns no sidecar,
mints nothing, and writes nothing. Onset/near-tie definitions are
motivation.py's, reused: onset = "run": "onset" or no "run" field,
offsets never count, window tick-100 < onset_tick <= tick, near-tie
|margin| < 0.01 (boundary excluded).

Fitness functions under test:
  1. Seeded sidecars with known traces/markers -> every reported
     number exact (totals, last-100 count/rate, pair counts,
     per-habit counts, margin min/max/mean, most-recent trace,
     ambivalence total/onsets/near-ties), window boundaries exact.
  2. Rate: extrapolated over elapsed window ticks before tick 100;
     undefined at tick 0, never a quiet zero; zero traces over
     elapsed ticks is a real 0.00.
  3. Fresh store / missing sidecars -> defined empty output naming
     the absent sidecar, nothing minted; present-but-empty sidecars
     report measured zeros, distinct from absent.
  4. Malformed sidecars (bad JSON, non-dict top, missing section,
     records/markers not a list, entry missing a read field, wrong
     types, non-finite margin, negative tick, unknown run) ->
     ValueError before any report line, no partial output.
  5. Newline-bearing string fields render one line per item; the
     report dict keeps values verbatim.
  6. Read-only sweep: payload content byte-identical, every sidecar
     byte-identical, no file created/modified, no .tmp shadow;
     dream ticks leave the sidecars and the report untouched.
  7. Determinism: identical sidecars + tick -> byte-identical text.
  8. --help lists decisions; exactly one cmd_decisions definition
     and one parser registration (shadowing genome item).
  9. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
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
from calibos_mind.decisions import (
    decisions_report,
    format_decisions_report,
)


# -- fixtures ---------------------------------------------------------------

def _trace(tick, habit, chosen, foregone, margin, **over):
    record = {"tick": tick, "habit_key": habit,
              "trigger_channel": "need", "chosen_action": chosen,
              "foregone_action": foregone, "dominant_need": "curiosity",
              "dominant_pressure": "trust", "margin": margin}
    record.update(over)
    return record


def _traces_fixture():
    """5 traces at report tick 200. Window (100 < tick <= 200) holds
    the last four; the tick-100 trace is exactly on the boundary and
    falls out. Pairs: approach-over-observe 3, explore-over-answer 2.
    Habits: habit-a 3, habit-b 2. Margins -0.20/0.10/0.30/-0.05/0.15:
    min -0.20, max 0.30, mean 0.06. Most recent: tick 200."""
    return {"records": [
        _trace(100, "habit-a", "approach", "observe", -0.20),
        _trace(101, "habit-a", "approach", "observe", 0.10),
        _trace(150, "habit-b", "explore", "answer", 0.30),
        _trace(199, "habit-a", "explore", "answer", -0.05),
        _trace(200, "habit-b", "approach", "observe", 0.15),
    ]}


def _ambivalence_fixture():
    """6 markers at report tick 200: 5 onsets + 1 offset. The
    tick-100 onset is on the window boundary and falls out; in-window
    onsets: 101 (0.0099, near-tie), 150 (0.01, boundary — not a
    near-tie), 199 (-0.0099, near-tie by absolute margin), 200 (0.5,
    no "run" field — pre-consolidation onset, counts). The offset
    carries no margin and must neither count nor raise."""
    return {"markers": [
        {"tick": 100, "contenders": ["hunger", "thirst"],
         "margin": 0.001, "run": "onset"},
        {"tick": 101, "contenders": ["loneliness", "hunger"],
         "margin": 0.0099, "run": "onset"},
        {"tick": 150, "contenders": ["curiosity", "focus"],
         "margin": 0.01, "run": "onset"},
        {"tick": 199, "contenders": ["trust", "safety"],
         "margin": -0.0099, "run": "onset"},
        {"tick": 200, "contenders": ["comfort", "warmth"],
         "margin": 0.5},
        {"tick": 200, "contenders": ["loneliness", "hunger"],
         "run": "offset", "reason": "clear"},
    ], "open_run": None}


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sidecars():
    _write(cli.COUNTERFACTUAL, _traces_fixture())
    _write(cli.AMBIVALENCE, _ambivalence_fixture())


def _rep(tick=200):
    return decisions_report(tick, counterfactual_path=cli.COUNTERFACTUAL,
                            ambivalence_path=cli.AMBIVALENCE)


def _init_store(tick=None):
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    if tick is not None:
        with subject._transaction():
            subject.engine.state.tick = tick
    return subject


def _decisions_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_decisions(argparse.Namespace())
    assert rc == 0
    return buf.getvalue()


def _tree_snapshot(root: Path):
    return {str(p.relative_to(root)) for p in sorted(root.rglob("*"))
            if p.is_file()}


def _sidecar_bytes(root: Path):
    """{name: bytes} for every root-level sidecar file (mind.db
    excluded — payload content is hashed separately; inbox/ and
    dreams/ are mechanism output directories, not sidecars, and
    file creation anywhere is covered by _tree_snapshot)."""
    return {p.name: p.read_bytes() for p in sorted(root.iterdir())
            if p.is_file() and p.name != "mind.db"}


def _payload_bytes():
    uri = f"file:{cli.DB}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# -- fitness 1: seeded sidecars, every number exact --------------------------

def test_seeded_sidecars_every_number_exact():
    _seed_sidecars()
    rep = _rep(200)
    assert rep["tick"] == 200
    assert rep["window"] == 100
    assert rep["window_elapsed_ticks"] == 100
    assert rep["counterfactual_present"] is True
    assert rep["ambivalence_present"] is True
    assert rep["total_traces"] == 5
    assert rep["traces_in_window"] == 4
    assert rep["rate_per_100_ticks"] == 4.0
    assert rep["pair_counts"] == [
        {"chosen_action": "approach", "foregone_action": "observe",
         "count": 3},
        {"chosen_action": "explore", "foregone_action": "answer",
         "count": 2},
    ]
    assert rep["habit_counts"] == [
        {"habit_key": "habit-a", "count": 3},
        {"habit_key": "habit-b", "count": 2},
    ]
    assert rep["margin_min"] == -0.20
    assert rep["margin_max"] == 0.30
    assert rep["margin_mean"] == pytest.approx(0.06)
    recent = rep["most_recent"]
    assert recent["tick"] == 200
    assert recent["habit_key"] == "habit-b"
    assert recent["chosen_action"] == "approach"
    assert recent["foregone_action"] == "observe"
    assert recent["margin"] == 0.15
    assert rep["ambivalence_total_markers"] == 6
    assert rep["ambivalence_onset_markers"] == 5
    assert rep["ambivalence_offset_markers"] == 1
    assert rep["onsets_in_window"] == 4
    assert rep["near_ties_in_window"] == 2

    text = format_decisions_report(rep)
    assert "decisions (tick 200) — read-only" in text
    assert "counterfactual bypass traces: 5 total" in text
    assert ("traces in last 100 ticks: 4 (rate 4.00 per 100 ticks "
            "over 100 elapsed window ticks)") in text
    assert "    approach over observe: 3" in text
    assert "    explore over answer: 2" in text
    assert "    habit-a: 3" in text
    assert "    habit-b: 2" in text
    assert "margin: min -0.2000, max 0.3000, mean 0.0600" in text
    assert ("most recent trace: tick 200, habit habit-b, chosen "
            "approach, foregone observe, margin 0.1500") in text
    assert "ambivalence markers: 6 total (5 onsets, 1 offsets)" in text
    assert ("contested-margin onsets in last 100 ticks: 4 "
            "(2 near-tie(s), |margin| < 0.01)") in text


def test_cli_seeded_store_reports_exact_numbers():
    _init_store(tick=200)
    _seed_sidecars()
    out = _decisions_output()
    assert out == format_decisions_report(_rep(200))


def test_most_recent_tie_later_record_wins_and_future_trace():
    """Most recent is the greatest tick; a tie goes to the later
    record (append order). A trace past the current tick counts in
    the total but not in the last-100 window."""
    _write(cli.COUNTERFACTUAL, {"records": [
        _trace(50, "habit-a", "approach", "observe", 0.1),
        _trace(50, "habit-b", "explore", "answer", 0.2),
        _trace(500, "habit-c", "rest", "observe", 0.3),
    ]})
    rep = _rep(200)
    assert rep["total_traces"] == 3
    assert rep["traces_in_window"] == 0
    assert rep["most_recent"]["tick"] == 500
    _write(cli.COUNTERFACTUAL, {"records": [
        _trace(50, "habit-a", "approach", "observe", 0.1),
        _trace(50, "habit-b", "explore", "answer", 0.2),
    ]})
    rep = _rep(200)
    assert rep["most_recent"]["habit_key"] == "habit-b"
    assert rep["traces_in_window"] == 0  # 100 < 50 is false: stale


def test_pair_and_habit_sorting_ties_deterministic():
    """Equal counts sort by name, so identical sidecars always give
    identical order regardless of record order."""
    records = [
        _trace(10, "habit-z", "rest", "observe", 0.1),
        _trace(11, "habit-a", "approach", "observe", 0.1),
        _trace(12, "habit-z", "approach", "answer", 0.1),
        _trace(13, "habit-a", "rest", "observe", 0.1),
    ]
    _write(cli.COUNTERFACTUAL, {"records": records})
    rep = _rep(200)
    assert [(r["chosen_action"], r["foregone_action"], r["count"])
            for r in rep["pair_counts"]] == [
        ("rest", "observe", 2),
        ("approach", "answer", 1),
        ("approach", "observe", 1),
    ]
    assert [(r["habit_key"], r["count"]) for r in rep["habit_counts"]] \
        == [("habit-a", 2), ("habit-z", 2)]


# -- fitness 2: rate semantics ------------------------------------------------

def test_rate_extrapolated_over_elapsed_window_before_tick_100():
    """At tick 50 the window has 50 elapsed ticks; 5 traces in it is
    a rate of 10.00 per 100 ticks, stated with its denominator."""
    _write(cli.COUNTERFACTUAL, {"records": [
        _trace(t, "habit-a", "approach", "observe", 0.1)
        for t in (10, 20, 30, 40, 50)]})
    rep = _rep(50)
    assert rep["traces_in_window"] == 5
    assert rep["window_elapsed_ticks"] == 50
    assert rep["rate_per_100_ticks"] == 10.0
    assert ("rate 10.00 per 100 ticks over 50 elapsed window ticks"
            in format_decisions_report(rep))


def test_rate_undefined_at_tick_zero_never_quiet_zero():
    rep = _rep(0)
    assert rep["rate_per_100_ticks"] is None
    assert rep["window_elapsed_ticks"] == 0
    text = format_decisions_report(rep)
    assert "rate per 100 ticks: undefined — no ticks elapsed" in text
    assert "rate 0.00" not in text


def test_zero_traces_over_elapsed_ticks_is_a_real_rate():
    _write(cli.COUNTERFACTUAL, {"records": []})
    rep = _rep(200)
    assert rep["rate_per_100_ticks"] == 0.0
    assert "rate 0.00 per 100 ticks" in format_decisions_report(rep)


# -- fitness 3: fresh store / missing / present-empty -------------------------

def test_fresh_store_defined_empty_output_nothing_minted():
    _init_store()
    root = Path(cli.DB).parent
    before_tree = _tree_snapshot(root)
    out = _decisions_output()
    assert "decisions (tick 0) — read-only" in out
    assert ("no counterfactual traces recorded — no counterfactual "
            "sidecar") in out
    assert "counterfactual bypass traces: 0 total" in out
    assert "chosen-vs-foregone pairs: none" in out
    assert "traces per habit: none" in out
    assert "margin: undefined — no counterfactual traces recorded" \
        in out
    assert "most recent trace: none" in out
    assert "ambivalence markers: none — no ambivalence sidecar" in out
    assert ("contested-margin onsets in last 100 ticks: none — no "
            "ambivalence sidecar") in out
    assert not cli.COUNTERFACTUAL.exists()
    assert not cli.AMBIVALENCE.exists()
    assert _tree_snapshot(root) == before_tree, \
        "the report minted a file on a fresh store"


def test_present_empty_sidecars_report_measured_zeros():
    _write(cli.COUNTERFACTUAL, {"records": []})
    _write(cli.AMBIVALENCE, {"markers": [], "open_run": None})
    rep = _rep(200)
    assert rep["counterfactual_present"] is True
    assert rep["ambivalence_present"] is True
    assert rep["total_traces"] == 0
    assert rep["margin_min"] is None
    assert rep["margin_max"] is None
    assert rep["margin_mean"] is None
    assert rep["most_recent"] is None
    assert rep["ambivalence_total_markers"] == 0
    text = format_decisions_report(rep)
    assert "no counterfactual traces recorded\n" in text
    assert "no counterfactual sidecar" not in text
    assert "ambivalence markers: 0 total (0 onsets, 0 offsets)" in text
    assert "no ambivalence sidecar" not in text


def test_one_sidecar_missing_the_other_present():
    _write(cli.COUNTERFACTUAL, _traces_fixture())
    rep = _rep(200)
    assert rep["total_traces"] == 5
    assert rep["ambivalence_present"] is False
    assert "ambivalence markers: none" in format_decisions_report(rep)
    assert not cli.AMBIVALENCE.exists()


# -- fitness 4: malformed sidecars fail loud ----------------------------------

def _bad_counterfactuals():
    good = _trace(10, "habit-a", "approach", "observe", 0.1)
    bad = {
        "bad-json": "{not json",
        "truncated-json": '{"records": [{"tick": 1,',
        "non-object": "[]",
        "missing-records": '{"other": []}',
        "records-null": '{"records": null}',
        "records-not-list": '{"records": {}}',
        "record-not-object": '{"records": ["x"]}',
        "nan-margin": ('{"records": [{"tick": 1, "habit_key": "h", '
                       '"trigger_channel": "need", '
                       '"chosen_action": "approach", '
                       '"foregone_action": "observe", '
                       '"dominant_need": "curiosity", '
                       '"dominant_pressure": "trust", '
                       '"margin": NaN}]}'),
        "inf-margin": ('{"records": [{"tick": 1, "habit_key": "h", '
                       '"trigger_channel": "need", '
                       '"chosen_action": "approach", '
                       '"foregone_action": "observe", '
                       '"dominant_need": "curiosity", '
                       '"dominant_pressure": "trust", '
                       '"margin": Infinity}]}'),
    }
    for field in ("tick", "habit_key", "trigger_channel",
                  "chosen_action", "foregone_action", "dominant_need",
                  "dominant_pressure", "margin"):
        record = {k: v for k, v in good.items() if k != field}
        bad[f"missing-{field}"] = json.dumps({"records": [record]})
    for name, mutate in {
            "bool-tick": {"tick": True},
            "float-tick": {"tick": 1.5},
            "negative-tick": {"tick": -1},
            "string-tick": {"tick": "10"},
            "int-habit": {"habit_key": 7},
            "empty-chosen": {"chosen_action": ""},
            "null-foregone": {"foregone_action": None},
            "string-margin": {"margin": "small"},
            "bool-margin": {"margin": True},
    }.items():
        record = dict(good)
        record.update(mutate)
        bad[name] = json.dumps({"records": [record]})
    return bad


def test_malformed_counterfactual_sidecar_raises_loud():
    for name, text in _bad_counterfactuals().items():
        cli.COUNTERFACTUAL.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError,
                           match="malformed counterfactual"):
            _rep(200)


def test_malformed_ambivalence_sidecar_raises_loud():
    """Same shapes motivation.py rejects, mirrored: the decisions
    reader must never quietly undercount what motivation would
    refuse to read."""
    bad = {
        "bad-json": "{not json",
        "non-object": "[]",
        "missing-markers": '{"open_run": null}',
        "markers-null": '{"markers": null}',
        "markers-not-list": '{"markers": {}}',
        "marker-not-object": '{"markers": ["x"]}',
        "missing-tick": json.dumps({"markers": [
            {"contenders": ["loneliness", "hunger"], "margin": 0.01,
             "run": "onset"}]}),
        "bool-tick": json.dumps({"markers": [
            {"tick": True, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "onset"}]}),
        "negative-tick": json.dumps({"markers": [
            {"tick": -1, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "onset"}]}),
        "bad-margin": json.dumps({"markers": [
            {"tick": 1, "contenders": ["loneliness", "hunger"],
             "margin": "small", "run": "onset"}]}),
        "nan-margin": ('{"markers": [{"tick": 1, "contenders": '
                       '["loneliness", "hunger"], "margin": NaN, '
                       '"run": "onset"}]}'),
        "unknown-run": json.dumps({"markers": [
            {"tick": 1, "contenders": ["loneliness", "hunger"],
             "margin": 0.01, "run": "sideways"}]}),
        "missing-contenders": json.dumps({"markers": [
            {"tick": 1, "margin": 0.01, "run": "onset"}]}),
        "empty-contenders": json.dumps({"markers": [
            {"tick": 1, "contenders": [], "margin": 0.01,
             "run": "onset"}]}),
    }
    for name, text in bad.items():
        cli.AMBIVALENCE.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="malformed ambivalence"):
            _rep(200)


def test_malformed_raises_before_any_cli_output(capsys):
    """A malformed sidecar raises before a single report line is
    printed — never a partial report."""
    _init_store(tick=200)
    _seed_sidecars()
    capsys.readouterr()  # drain the init banner
    cli.COUNTERFACTUAL.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed counterfactual"):
        cli.cmd_decisions(argparse.Namespace())
    assert capsys.readouterr().out == ""
    _write(cli.COUNTERFACTUAL, _traces_fixture())
    cli.AMBIVALENCE.write_text('{"markers": {}}', encoding="utf-8")
    with pytest.raises(ValueError, match="malformed ambivalence"):
        cli.cmd_decisions(argparse.Namespace())
    assert capsys.readouterr().out == ""


def test_malformed_tick_raises():
    for tick in (-1, 1.5, "200", True, None):
        with pytest.raises(ValueError, match="malformed store"):
            _rep(tick)


# -- fitness 5: newline-bearing strings stay one line -------------------------

def test_newline_strings_render_one_line_dict_verbatim():
    _write(cli.COUNTERFACTUAL, {"records": [
        _trace(10, "habit\nkey", "cho\r\nsen", "fore\rgone", 0.1),
        _trace(11, "habit\nkey", "cho\r\nsen", "fore\rgone", 0.2),
    ]})
    rep = _rep(200)
    # The dict keeps values verbatim; only the text layer escapes.
    assert rep["habit_counts"][0]["habit_key"] == "habit\nkey"
    assert rep["pair_counts"][0]["chosen_action"] == "cho\r\nsen"
    assert rep["most_recent"]["foregone_action"] == "fore\rgone"
    text = format_decisions_report(rep)
    # CR, LF, and CRLF render distinctly (critic r2: escape
    # collisions) — CRLF is both escapes, never collapsed to LF.
    assert "    cho\\r\\nsen over fore\\rgone: 2" in text
    assert "    habit\\nkey: 2" in text
    assert ("most recent trace: tick 11, habit habit\\nkey, chosen "
            "cho\\r\\nsen, foregone fore\\rgone, margin 0.2000") in text
    # No raw carriage returns, and every line is a whole item: the
    # only newlines are the line terminators.
    assert "\r" not in text
    lines = text.splitlines()
    assert len(lines) == 12, lines


# -- fitness 6: read-only sweep + dream isolation -----------------------------

def test_readonly_sweep_payload_and_sidecars_byte_identical():
    """decisions (twice) plus its sibling read-only reports never
    write: payload content byte-identical, every sidecar
    byte-identical, no file created or removed, no .tmp shadow.
    Scoped to payload content, per the CLI-construction genome item
    (construction rewrites the row, so mtime/file bytes are out of
    scope)."""
    _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    before_sidecars = _sidecar_bytes(root)

    def _run(cmd, args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cmd(args)
        assert rc == 0, buf.getvalue()
        return buf.getvalue()

    out1 = _run(cli.cmd_decisions, argparse.Namespace())
    out2 = _run(cli.cmd_decisions, argparse.Namespace())
    _run(cli.cmd_motivation, argparse.Namespace())
    _run(cli.cmd_conflicts, argparse.Namespace(all=False))
    _run(cli.cmd_drift, argparse.Namespace(window=10))
    _run(cli.cmd_status, argparse.Namespace(raw=False))
    assert out1 == out2, "identical store must give byte-identical text"
    assert _payload_bytes() == before_payload, \
        "a read-only command wrote the store!"
    assert _tree_snapshot(root) == before_tree, \
        "a read-only command created or removed a file!"
    assert not any(name.endswith(".tmp") for name in before_tree)
    assert _sidecar_bytes(root) == before_sidecars, \
        "a read-only command wrote a sidecar!"


def test_report_is_repeatable_and_sidecar_stable():
    _seed_sidecars()
    root = Path(cli.COUNTERFACTUAL).parent
    before = _sidecar_bytes(root)
    rep1 = _rep(200)
    rep2 = _rep(200)
    assert rep1 == rep2
    assert _sidecar_bytes(root) == before


def test_dream_ticks_leave_sidecars_and_report_untouched():
    """Dream ticks freeze body/tick/conduct: the sidecars stay
    byte-identical, no sidecar is minted, and the report after is
    byte-identical to before. Only dreams/*.log fragments and an
    inbox prompt may appear (the dream mechanism's own output)."""
    subject = _init_store(tick=200)
    _seed_sidecars()
    root = Path(cli.DB).parent
    before_sidecars = _sidecar_bytes(root)
    before_files = _tree_snapshot(root)
    before_out = _decisions_output()
    subject.dream_tick()
    subject.dream_tick()
    assert _sidecar_bytes(root) == before_sidecars, \
        "a dream tick wrote a sidecar!"
    new_files = [f for f in _tree_snapshot(root)
                 if f not in before_files]
    assert all(f.startswith(("dreams/", "inbox/"))
               for f in new_files), new_files
    assert _decisions_output() == before_out


# -- fitness 7: determinism ----------------------------------------------------

def test_format_deterministic_on_same_dict():
    _seed_sidecars()
    rep = _rep(200)
    assert format_decisions_report(rep) == format_decisions_report(rep)


def test_record_order_does_not_change_report_text():
    """Same traces/markers in a different file order (most-recent
    tick unique) -> byte-identical text: counts sort, margins are
    order-free, most-recent is by tick."""
    _seed_sidecars()
    text1 = format_decisions_report(_rep(200))
    traces = _traces_fixture()
    traces["records"] = list(reversed(traces["records"]))
    _write(cli.COUNTERFACTUAL, traces)
    amb = _ambivalence_fixture()
    amb["markers"] = list(reversed(amb["markers"]))
    _write(cli.AMBIVALENCE, amb)
    assert format_decisions_report(_rep(200)) == text1


# -- fitness 8: CLI surface -----------------------------------------------------

def test_help_lists_decisions(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "decisions" in capsys.readouterr().out


def test_no_shadowing_cmd_decisions():
    """Exactly one cmd_decisions definition; exactly one argparse
    registration (regression genome: shadowing definitions)."""
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_decisions(") == 1
    assert src.count('add_parser("decisions"') == 1
