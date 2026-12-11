"""Round-2 critic attack tests for the attention instrument
(calisbos_mind/attention.py).

Written cold by the critic from the spec + diff only, after the round-1
FAIL (float streak 3.0 fired the boost in the view but the summary
reported count 0) was fixed in code. Round-1 file
(tests/adversarial/test_attention_critic.py) re-runs green; this file
probes the adjacent holes the one-line filter change could have missed.

Operative principle (established round 1, from the spec's "live
near-miss streak count" and the module's own "the report reports what
the view sees"): the streak summary must agree with what the replay
proves is live — it must neither deny a boost the view fires nor claim
a streak at threshold the view can never act on. Every test runs on
synthetic /tmp stores under the conftest fixture; the live store is
never touched. Store design mirrors the round-1 critic file (same
cutoff store: 15 fillers at importance 1.0, target + control at 0.9,
6 pinned cartridge records, ranked room 10, target admitted at rank 7
with its gain).
"""
from __future__ import annotations

import argparse
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from calibos_mind import attention as AT
from calibos_mind import cli

_FILLERS = [
    ("thought", "I keep turning over the chess opening I lost last Tuesday."),
    ("thought", "The neighbor's dog barks in prime numbers, or so it seems."),
    ("thought", "Rain on the skylight makes the kitchen feel like a cave."),
    ("thought", "I should learn to sharpen knives properly this winter."),
    ("memory", "Grandmother's radio played static between the stations."),
    ("memory", "The ferry crossing took exactly as long as the song."),
    ("memory", "We got lost in the market and found the spice alley."),
    ("perception", "The hallway smells faintly of fresh paint today."),
    ("perception", "A moth is circling the desk lamp in slow ellipses."),
    ("perception", "The floorboards creak in a new place by the door."),
    ("social", "Mara laughed at the joke before I finished telling it."),
    ("social", "The meeting ended early and nobody knew what to do."),
    ("social", "The barista remembered my order without asking."),
    ("temporal", "The deadline moved again; the week reshuffles itself."),
    ("temporal", "Three days until the visit; the countdown has texture."),
]
_T_TEXT = "A quiet note about the garden gate."
_C_TEXT = "A postcard arrived with no message, only a stamp."


def _build_store(streaks=None):
    """Seed the cutoff store. ``streaks`` maps record keys ("T"/"C")
    or literal ids to streak values, written verbatim into the
    familiarity sidecar (json.dumps writes float('nan')/inf as NaN/
    Infinity, which json.loads reads back)."""
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add("memory", _T_TEXT,
                                concepts=("garden",)).id
        ids["C"] = subject._add("memory", _C_TEXT).id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("T", "C"):
        tracker.add_importance(ids[key], 0, 0.9)
    tracker.save()
    if streaks is not None:
        raw = {ids[k] if k in ids else k: v for k, v in streaks.items()}
        Path(cli.FAMILIARITY).write_text(
            json.dumps({"streaks": raw}), encoding="utf-8")
    return ids


def _expected_cascade(ids, gain_label):
    changes = [{"id": ids["T"], "rank_before": 7, "rank_after": None,
                "gain": gain_label}]
    for i in range(9):
        changes.append({"id": ids[f"F{i}"],
                        "rank_before": 8 + i, "rank_after": 7 + i,
                        "gain": gain_label})
    changes.append({"id": ids["F9"], "rank_before": None,
                    "rank_after": 16, "gain": gain_label})
    return changes


def _empty_streaks():
    return {"count": 0, "max": None, "at_threshold": 0,
            "threshold": 3, "boost": 0.5}


# -- FAILING: NaN streak -------------------------------------------------------

def test_critic_r2_nan_streak_dropped():
    """A NaN streak is a corrupt value the tracker can never produce
    (observe() only yields non-negative ints) and the view can never
    act on (NaN >= 3 is False, so no boost fires and the replay shows
    no changes). The summary must drop it like any other corrupt
    value — not count it and report a max of nan. Currently it prints
    the broken line 'near-miss streaks: 1 records, max streak nan'."""
    ids = _build_store({"T": float("nan")})
    rep = AT.run_attention()
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == _empty_streaks()
    assert "nan" not in AT.format_attention_report(rep)


# -- FAILING: streaks the view can never act on -------------------------------

def test_critic_r2_stale_streak_not_counted():
    """A streak for an id with no record in the store: the sidecar
    holds it, but no record exists for the boost to attach to, so the
    replay shows no effect. The summary must not claim a live streak
    at threshold (count 1, max 5, at_threshold 1) for a boost that
    cannot exist."""
    ids = _build_store({"no-such-record": 5})
    rep = AT.run_attention()
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == _empty_streaks()
    assert ids  # fixture guard


def test_critic_r2_stale_streak_filtered_mixed():
    """Live streak (target, 3) plus a stale streak (no such record, 5):
    only the live one counts — count 1, max 3, at_threshold 1 — and
    the replay shows the target's exact cascade."""
    ids = _build_store({"T": 3, "no-such-record": 5})
    rep = AT.run_attention()
    assert rep["streaks"] == {"count": 1, "max": 3, "at_threshold": 1,
                              "threshold": 3, "boost": 0.5}
    assert rep["replays"]["familiarity"]["changes"] == \
        _expected_cascade(ids, "familiarity boost")


def test_critic_r2_archived_record_streak_not_counted():
    """A streak of 3 on a record archived out of cognition
    (availability journal): the record is history, never admitted —
    it is absent from the baseline view and the replay shows no
    effect. The summary must not report it at threshold (count 1,
    max 3, at_threshold 1) for a boost the view can never fire."""
    ids = _build_store({"T": 3})
    avail = Path(cli.ARCHIVE) / "availability.json"
    avail.parent.mkdir(parents=True, exist_ok=True)
    avail.write_text(json.dumps(
        {"excluded": {ids["T"]: {"archived_tick": 0, "op": "archive",
                                 "reason": "probe", "proposal": None}}}),
        encoding="utf-8")
    rep = AT.run_attention()
    assert ids["T"] not in rep["baseline_view"]
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == _empty_streaks()


# -- PASSING PINS: adjacent numeric types agree with the view -----------------

def test_critic_r2_inf_streak_agrees_with_view():
    """inf >= 3 fires the boost in the view, so the summary must count
    it at threshold too — and the replay proves it with the cascade."""
    ids = _build_store({"T": float("inf")})
    rep = AT.run_attention()
    assert rep["streaks"]["count"] == 1
    assert rep["streaks"]["max"] == float("inf")
    assert rep["streaks"]["at_threshold"] == 1
    assert rep["replays"]["familiarity"]["changes"] == \
        _expected_cascade(ids, "familiarity boost")


def test_critic_r2_bool_streak_dropped_agrees_with_view():
    """A bool streak (True) is dropped by the filter, and the view
    agrees: True >= 3 is False, so no boost fires anywhere."""
    ids = _build_store({"T": True})
    rep = AT.run_attention()
    assert rep["streaks"] == _empty_streaks()
    assert rep["replays"]["familiarity"]["changes"] == []
    assert ids  # fixture guard


def test_critic_r2_negative_float_agrees_with_view():
    """A negative float streak (-3.0) fires no boost in the view, and
    the summary agrees (at_threshold 0, no replay changes); the max
    stays a real number."""
    ids = _build_store({"T": -3.0})
    rep = AT.run_attention()
    assert rep["streaks"] == {"count": 1, "max": -3.0, "at_threshold": 0,
                              "threshold": 3, "boost": 0.5}
    assert rep["replays"]["familiarity"]["changes"] == []


def test_critic_r2_float_below_threshold_agrees():
    """A float streak just below threshold (2.9) fires no boost and is
    counted as a live streak below threshold, exactly like int 2."""
    ids = _build_store({"T": 2.9})
    rep = AT.run_attention()
    assert rep["streaks"] == {"count": 1, "max": 2.9, "at_threshold": 0,
                              "threshold": 3, "boost": 0.5}
    assert rep["replays"]["familiarity"]["changes"] == []


def test_critic_r2_mixed_float_int_streaks():
    """Mixed int/float streaks (target 3.0, control 2): count 2,
    max 3.0, at_threshold 1, and the target's exact cascade."""
    ids = _build_store({"T": 3.0, "C": 2})
    rep = AT.run_attention()
    assert rep["streaks"] == {"count": 2, "max": 3.0, "at_threshold": 1,
                              "threshold": 3, "boost": 0.5}
    assert rep["replays"]["familiarity"]["changes"] == \
        _expected_cascade(ids, "familiarity boost")


def test_critic_r2_string_streak_fails_clean():
    """A string streak value on a live record: the tracker's >=
    comparison raises TypeError inside the arm view build. The command
    must fail clean (AttentionError from run_attention; CLI rc 1,
    nothing on stdout, no traceback) — never a raw traceback."""
    ids = _build_store({"T": "3"})
    with pytest.raises(AT.AttentionError):
        AT.run_attention()
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(["attention"])
    assert rc == 1
    assert buf.getvalue() == ""
    assert ids  # fixture guard
