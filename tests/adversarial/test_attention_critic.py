"""Critic attack tests for the attention instrument (calibos_mind/attention.py).

Written cold by the critic from the spec + diff only. Every test runs on
synthetic /tmp stores under the conftest fixture; the live store is never
touched. Store design mirrors tests/test_attention.py (same cutoff store:
15 fillers at importance 1.0, target + control at 0.9, 6 pinned cartridge
records, ranked room 10, target admitted at rank 7 with its gain).
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from calibos_mind import attention as AT
from calibos_mind import cli
from calibos_mind import selfgain as SG
from calibos_mind import workspace as WS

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


def _build_store(target_concepts=(), streak=None):
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add("memory", _T_TEXT,
                                concepts=target_concepts).id
        ids["C"] = subject._add("memory", _C_TEXT).id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("T", "C"):
        tracker.add_importance(ids[key], 0, 0.9)
    tracker.save()
    if streak is not None:
        Path(cli.FAMILIARITY).write_text(
            json.dumps({"streaks": {ids["T"]: streak}}),
            encoding="utf-8")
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


def _set_first_person(record_id, text):
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    for rec in raw["workspace"]["records"]:
        if rec["id"] == record_id:
            rec["first_person"] = text
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()


def _tree_snapshot(root: Path):
    return {p.relative_to(root): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts
            and p.suffix != ".pyc"}


# -- (a) self-gain seam: the THIRD signal ------------------------------------

def test_critic_selfgain_own_event_prefix_sole_cause():
    """The own-event-prefix signal ('This event concerns me: ...') is
    the third self signal and the builder's tests never exercise it.
    The seam must disable it too: the record drops out with the exact
    cascade when the gain is disabled."""
    ids = _build_store(target_concepts=("garden",))
    _set_first_person(ids["T"],
                      "This event concerns me: a quiet note about "
                      "the garden gate.")
    rep = AT.run_attention()
    assert rep["replays"]["self"]["changes"] == \
        _expected_cascade(ids, "self-relevance gain")
    for key in ("familiarity", "state_congruent", "mood_residue"):
        assert rep["replays"][key]["changes"] == [], key


def test_critic_selfgain_all_three_signals_combined():
    """All three self signals at once (prefix + identity concept +
    name mention) still yield exactly one flat +0.5: the disable drops
    the record with the same exact cascade, no double counting."""
    ids = _build_store(target_concepts=("identity",))
    _set_first_person(ids["T"],
                      "This event concerns me: Calibos kept a quiet "
                      "note about the garden gate.")
    rep = AT.run_attention()
    assert rep["replays"]["self"]["changes"] == \
        _expected_cascade(ids, "self-relevance gain")


def test_critic_seam_identity_wrong_module_patch_is_inert():
    """The gain resolves through the workspace module binding, not the
    definition module: patching selfgain.self_boost_for to zero must
    NOT change the view (the record stays admitted), proving the
    instrument patches the binding that actually governs the view."""
    ids = _build_store(target_concepts=("identity",))
    subject = cli._subject()
    ws = subject.workspace
    original = SG.self_boost_for
    SG.self_boost_for = lambda record, name: 0.0
    try:
        view = ws.view()
        view_ids = tuple(getattr(view, "record_ids", None)
                         or ws._last_view_ids)
    finally:
        SG.self_boost_for = original
    assert ids["T"] in view_ids, \
        "patching the definition module changed the view — the gain " \
        "does not resolve through workspace.self_boost_for"


# -- (b) "not replayable": a disable failure must fail loud, never fake -----

def test_critic_disable_failure_fails_loud_not_zero_changes(monkeypatch):
    """If the self-gain disable itself raises, the run must fail loud
    (AttentionError, no report) — never a fabricated zero-change row
    for that gain."""
    _build_store(target_concepts=("identity",))

    import contextlib

    @contextlib.contextmanager
    def _raising_disable(_ws):
        raise RuntimeError("seam exploded")
        yield

    # NOTE: _GAINS captures the disable functions at import time, so
    # patching the module attribute alone changes nothing — the raising
    # gain must be installed through the _GAINS tuple itself.
    gains = tuple(
        AT._Gain(g.key, g.label, g.prepare,
                 _raising_disable if g.key == "self" else g.disable)
        for g in AT._GAINS)
    monkeypatch.setattr(AT, "_GAINS", gains)
    with pytest.raises(AT.AttentionError):
        AT.run_attention()


# -- (c) float streak: summary must agree with the view ----------------------

def test_critic_float_streak_at_threshold_reported():
    """A non-integer streak of 3.0 fires the gain in the view
    (FamiliarityTracker.boost_for compares >= 3 with no type check),
    so the report's streak summary must count it at threshold.
    The replay proves the boost is live; the summary must not deny it."""
    ids = _build_store(target_concepts=("garden",), streak=3.0)
    rep = AT.run_attention()
    # The gain is live: the familiarity replay shows the full cascade.
    assert rep["replays"]["familiarity"]["changes"] == \
        _expected_cascade(ids, "familiarity boost")
    # ...so the summary must agree that a streak is at threshold.
    assert rep["streaks"]["count"] == 1
    assert rep["streaks"]["max"] == 3.0
    assert rep["streaks"]["at_threshold"] == 1


# -- (d) malformed payload: no traceback --------------------------------------

def test_critic_non_dict_record_fails_clean():
    """A non-dict entry in workspace.records must fail clean (ValueError
    / rc 1, nothing on stdout), never a raw traceback from the CLI."""
    cli.cmd_init(argparse.Namespace(force=False))
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    raw["workspace"]["records"].append("not-a-record")
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()
    with pytest.raises(ValueError):
        AT.run_attention()
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(["attention"])
    assert rc == 1
    assert buf.getvalue() == ""


# -- (e) live-tree hash on the failure path -----------------------------------

def test_critic_tree_unchanged_on_failure_path():
    """A malformed store (missing records section) fails — and the tree
    must still be byte-identical afterwards: the isolation proof runs
    on the failure path too, not only on success."""
    cli.cmd_init(argparse.Namespace(force=False))
    root = Path(cli.BASE)
    before = _tree_snapshot(root)
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    del raw["workspace"]["records"]
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()
    # The payload edit above is the fixture's own corruption, not the
    # command's: snapshot after corrupting, before running.
    before = _tree_snapshot(root)
    with pytest.raises(ValueError, match="workspace.records"):
        AT.run_attention()
    assert _tree_snapshot(root) == before


# -- (f) disable contexts restore on exception --------------------------------

def test_critic_disable_contexts_restore_on_exception():
    """Every disable context manager restores its original binding even
    when the view build raises inside it (genome: unrestored swapped
    config)."""
    ids = _build_store(target_concepts=("garden",))
    subject = cli._subject()
    ws = subject.workspace
    orig_self = WS.self_boost_for
    orig_felt = ws.felt_levels_provider
    orig_mood = ws.mood_provider
    with pytest.raises(RuntimeError):
        with AT._disable_self_gain(ws):
            raise RuntimeError("boom")
    assert WS.self_boost_for is orig_self
    with pytest.raises(RuntimeError):
        with AT._disable_state_congruence(ws):
            raise RuntimeError("boom")
    assert ws.felt_levels_provider is orig_felt
    with pytest.raises(RuntimeError):
        with AT._disable_mood(ws):
            raise RuntimeError("boom")
    assert ws.mood_provider is orig_mood
    assert ids  # fixture guard


def test_critic_run_restores_self_boost_and_cli_paths():
    """After a full run, workspace.self_boost_for is the original
    function object and every cli store path is back where the fixture
    put it (no leaked redirect, no leaked patch)."""
    _build_store(target_concepts=("identity",))
    db_before, base_before = cli.DB, cli.BASE
    AT.run_attention()
    assert WS.self_boost_for is SG.self_boost_for
    assert cli.DB == db_before and cli.BASE == base_before
    assert str(cli.DB).startswith(str(base_before))


# -- (g) rank reporting primitives --------------------------------------------

def test_critic_rank_changes_unit():
    """_rank_changes: pure reorder reports every moved record; a record
    admitted only in the disabled view reports rank_before None; a
    record admitted only in the baseline reports rank_after None;
    unmoved records are silent; order is baseline order first."""
    changes = AT._rank_changes(["a", "b", "c"], ["b", "a", "d"], "g")
    assert changes == [
        {"id": "a", "rank_before": 1, "rank_after": 2, "gain": "g"},
        {"id": "b", "rank_before": 2, "rank_after": 1, "gain": "g"},
        {"id": "c", "rank_before": 3, "rank_after": None, "gain": "g"},
        {"id": "d", "rank_before": None, "rank_after": 3, "gain": "g"},
    ]
    assert AT._rank_changes(["a", "b"], ["a", "b"], "g") == []
    assert AT._rank_changes([], [], "g") == []


# -- (h) no .tmp shadow ---------------------------------------------------------

def test_critic_no_tmp_shadow_after_runs():
    """Two runs leave no *.tmp file anywhere under the synthetic tree
    (genome: atomic-save shadows)."""
    _build_store(target_concepts=("garden",), streak=3)
    AT.run_attention()
    AT.run_attention()
    root = Path(cli.BASE)
    leftovers = [p for p in root.rglob("*.tmp")]
    assert leftovers == [], f".tmp shadows left: {leftovers}"
