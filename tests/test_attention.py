"""Tests for the attention intervention report instrument
(calisbos_mind/attention.py).

Spec: ~/workspace/goals/calibos-autonomous-mind-operation/hidden_files/
attention-instrument-spec-2026-12-10.md (V4 Article 12). Every test runs
on synthetic /tmp stores only — the conftest fixture redirects every cli
store path at a fresh tmp tree, and the instrument itself replays only
on /tmp copies. The live store is never touched.

Cutoff-store design (mirrors tests/test_mood.py): 15 fillers at
importance 1.0 (activation 0.6) plus a target and a control at 0.9
(0.54). Six pinned cartridge records leave a ranked room of 10; the
fillers fill it exactly (4 thought + 3 memory + 3 perception), so the
target sits just below the cut without its gain and is admitted at
view rank 7 with it — displacing the 3rd perception filler (F9), which
enters at rank 16 when the gain is disabled. One gain firing moves 11
ranks in a cascade: the target, F0..F8 shifting up one, and F9. Every
sole-cause test asserts that cascade exactly (id, rank before, rank
after, gain name), and asserts the other three replays are empty —
the disable must disable exactly its own gain, nothing else.

Importance is saved to disk explicitly (tracker.save()): add_importance
is in-memory only, and the instrument constructs fresh subjects on arm
copies, so unsaved importances would never reach a replay.
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

from calibos_mind import cli
from calibos_mind import attention as AT
from calibos_mind.familiarity import (
    FAMILIARITY_BOOST,
    FAMILIARITY_THRESHOLD,
)
from calibos_mind.mood import MOOD_BOOST
from calibos_mind.statecongruence import STATE_CONGRUENT_BOOST
from calibos_mind.workspace import MAX_PINNED, VIEW_LIMIT

# Same filler set as tests/test_mood.py: no filler text names a pressure
# (trust, attachment, shame, fear, anger, arousal, self_story_stability)
# or a need, and no two fillers near-duplicate — verified by the
# no-filler-incidentally-boosted tests there.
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
_W_TEXT = "The attic window rattles when the wind turns north."


def _build_store(target_concepts=(), streak=None, felt=None,
                 residues=None, extra=()):
    """Seed the cutoff store. Returns the ids dict.

    ``extra`` is a list of (source, text, concepts) records seeded at
    default importance 0 (no salience entry): near-miss material for
    would-be counts. ``streak`` writes a familiarity sidecar with the
    target at that streak; ``felt`` writes an interoception sidecar
    with {need: level}; ``residues`` writes a mood sidecar.
    """
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["T"] = subject._add("memory", _T_TEXT,
                                concepts=target_concepts).id
        ids["C"] = subject._add("memory", _C_TEXT).id
        for j, (source, text, concepts) in enumerate(extra):
            ids[f"W{j}"] = subject._add(source, text,
                                        concepts=concepts).id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    for key in ("T", "C"):
        tracker.add_importance(ids[key], 0, 0.9)
    # add_importance is in-memory only: the instrument re-reads from
    # disk on arm copies, so the importances must be saved.
    tracker.save()
    if streak is not None:
        Path(cli.FAMILIARITY).write_text(
            json.dumps({"streaks": {ids["T"]: streak}}),
            encoding="utf-8")
    if felt is not None:
        Path(cli.INTEROCEPTION).write_text(json.dumps(
            {"needs": {need: {"felt": 0.8, "last_tick": 0, "level": lvl}
                       for need, lvl in felt.items()}}),
            encoding="utf-8")
    if residues is not None:
        Path(cli.MOOD).write_text(
            json.dumps({"residues": residues}), encoding="utf-8")
    return ids


def _expected_cascade(ids, gain_label):
    """The exact 11-change cascade of a sole-cause admission: the
    target drops out of the view, F0..F8 each shift up one rank, and
    F9 enters at rank 16."""
    changes = [{"id": ids["T"], "rank_before": 7, "rank_after": None,
                "gain": gain_label}]
    for i in range(9):
        changes.append({"id": ids[f"F{i}"],
                        "rank_before": 8 + i, "rank_after": 7 + i,
                        "gain": gain_label})
    changes.append({"id": ids["F9"], "rank_before": None,
                    "rank_after": 16, "gain": gain_label})
    return changes


def _set_pressure(pressure, value):
    """Edit one engine pressure in the synthetic store's payload (a
    fixture manipulation, never a production path): the subject
    restores engine state from the payload, so the arm's mood provider
    reads the edited fast deviation."""
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    raw["engine"]["pressures"][pressure] = value
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()


def _payload_bytes():
    """The store payload *string* (not the file: CLI construction
    rewrites the row, so file md5/mtime are not a no-write signal —
    regression genome, 2026-09-26)."""
    uri = f"file:{cli.DB}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        return db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]


def _tree_snapshot(root: Path):
    return {p.relative_to(root): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts
            and p.suffix != ".pyc"}


def _attention_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(["attention"])
    assert rc == 0
    return buf.getvalue()


# -- constants ---------------------------------------------------------------

def test_constants_pinned():
    assert VIEW_LIMIT == 16
    assert MAX_PINNED == 6
    assert FAMILIARITY_THRESHOLD == 3
    assert FAMILIARITY_BOOST == 0.5
    assert STATE_CONGRUENT_BOOST == 0.5
    assert MOOD_BOOST == 0.5


# -- fitness: sole-cause rank changes, exact ---------------------------------

def test_familiarity_sole_cause_exact_rank_changes():
    """A record admitted only via the familiarity boost: disabling the
    streaks (the hand-check seam) drops it out, with the exact cascade,
    and no other gain's replay moves."""
    ids = _build_store(target_concepts=("garden",), streak=3)
    rep = AT.run_attention()
    assert rep["replays"]["familiarity"]["replayable"] is True
    assert rep["replays"]["familiarity"]["changes"] == \
        _expected_cascade(ids, "familiarity boost")
    for key in ("self", "state_congruent", "mood_residue"):
        assert rep["replays"][key]["changes"] == [], key
    assert rep["streaks"] == {"count": 1, "max": 3, "at_threshold": 1,
                              "threshold": 3, "boost": 0.5}
    assert rep["pinned"] == 6 and rep["ranked_room"] == 10
    assert rep["view_size"] == 16 and rep["n_records"] == 23
    assert rep["share"] == pytest.approx(16 / 23)


def test_familiarity_below_threshold_no_effect():
    """A streak of 2 is below the +0.5 threshold: the familiarity gain
    is live-zero, so its replay reports no changes."""
    _build_store(target_concepts=("garden",), streak=2)
    rep = AT.run_attention()
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == {"count": 1, "max": 2, "at_threshold": 0,
                              "threshold": 3, "boost": 0.5}


def test_selfgain_sole_cause_exact_rank_changes():
    """A record admitted only via the identity-concept signal: the
    self-gain disable (workspace.self_boost_for patched to zero)
    drops it out with the exact cascade — the patch seam genuinely
    disables the gain, it does not merely report that it does."""
    ids = _build_store(target_concepts=("identity",))
    rep = AT.run_attention()
    assert rep["replays"]["self"]["replayable"] is True
    assert rep["replays"]["self"]["changes"] == \
        _expected_cascade(ids, "self-relevance gain")
    for key in ("familiarity", "state_congruent", "mood_residue"):
        assert rep["replays"][key]["changes"] == [], key


def test_selfgain_name_mention_sole_cause():
    """The name-mention signal alone (display name in the text, no
    identity concept) is also disabled by the same seam: the record
    drops out when the gain is disabled."""
    ids = _build_store(target_concepts=("garden",))
    # Rewrite the target's text to mention the display name: the
    # seam must disable all three self signals, not just the concept.
    # (Payload edit: a fixture manipulation, never a production path.)
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    for rec in raw["workspace"]["records"]:
        if rec["id"] == ids["T"]:
            rec["first_person"] = "Calibos kept a quiet note about the garden gate."
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()
    rep = AT.run_attention()
    assert rep["replays"]["self"]["changes"] == \
        _expected_cascade(ids, "self-relevance gain")


def test_state_congruence_sole_cause_exact_rank_changes():
    """A record admitted only via a pressing felt need: the
    felt_levels_provider -> None disable drops it out with the exact
    cascade."""
    ids = _build_store(target_concepts=("hunger",), felt={"hunger": 2})
    rep = AT.run_attention()
    assert rep["replays"]["state_congruent"]["replayable"] is True
    assert rep["replays"]["state_congruent"]["changes"] == \
        _expected_cascade(ids, "state-congruent gain")
    for key in ("familiarity", "self", "mood_residue"):
        assert rep["replays"][key]["changes"] == [], key


def test_state_congruence_non_pressing_level_no_effect():
    """Felt level 1 (stirring) is not pressing: the gain is live-zero,
    so its replay reports no changes."""
    _build_store(target_concepts=("hunger",), felt={"hunger": 1})
    rep = AT.run_attention()
    assert rep["replays"]["state_congruent"]["changes"] == []


def test_mood_residue_sole_cause_exact_rank_changes():
    """A record admitted only via a settled high residue: the
    mood_provider -> None disable drops it out with the exact cascade.
    At init every engine pressure equals its baseline, so the fast
    deviation is 0.0 (settled) with no payload edit."""
    ids = _build_store(target_concepts=("attachment",),
                       residues={"attachment": 0.5})
    rep = AT.run_attention()
    assert rep["replays"]["mood_residue"]["replayable"] is True
    assert rep["replays"]["mood_residue"]["changes"] == \
        _expected_cascade(ids, "mood-residue gain")
    for key in ("familiarity", "self", "state_congruent"):
        assert rep["replays"][key]["changes"] == [], key


def test_mood_live_spike_blocks_gain_no_replay_changes():
    """Residue above threshold but fast deviation unsettled (live
    spike): the gain fires nowhere, so the mood replay reports no
    changes — a gain with no live effect reports no changes."""
    _build_store(target_concepts=("attachment",),
                 residues={"attachment": 0.5})
    _set_pressure("attachment", 0.5)  # baseline 0.2 -> fast 0.3
    rep = AT.run_attention()
    assert rep["replays"]["mood_residue"]["changes"] == []


# -- fitness: would-be counts ---------------------------------------------------

def test_state_congruent_would_be_near_miss_count():
    """A near-miss record carrying the pressing need's concept at
    default importance is boosted (+0.5) but still loses the race:
    it counts as state-congruent near-miss boosted, while the
    admitted target's own replay cascade is unchanged."""
    ids = _build_store(target_concepts=("hunger",), felt={"hunger": 2},
                       extra=[("memory", _W_TEXT, ("hunger",))])
    rep = AT.run_attention()
    assert rep["would_be"]["state_congruent_near_miss_boosted"] == \
        [ids["W0"]]
    assert rep["replays"]["state_congruent"]["changes"] == \
        _expected_cascade(ids, "state-congruent gain")


def test_mood_would_be_count_live_spike():
    """Residue above threshold, fast deviation unsettled: the target
    and a low-importance attachment record would both fire if fast
    deviations settled, so the mood would-be count is 2 — while the
    mood replay itself reports no changes (no live effect)."""
    ids = _build_store(target_concepts=("attachment",),
                       residues={"attachment": 0.5},
                       extra=[("memory", _W_TEXT, ("attachment",))])
    _set_pressure("attachment", 0.5)  # baseline 0.2 -> fast 0.3
    rep = AT.run_attention()
    assert rep["would_be"]["mood_residue_would_be_boosted"] == \
        [ids["T"], ids["W0"]]
    assert rep["replays"]["mood_residue"]["changes"] == []


def test_weariness_matches_deferral_weariness():
    """The payload-derived weariness equals cli._deferral_weariness on
    the same store: the report reads the same figure the deferral
    gate reads, without constructing a live subject to get it."""
    _build_store(target_concepts=("garden",), streak=3)
    subject = cli._subject()
    expected = cli._deferral_weariness(subject)
    rep = AT.run_attention()
    assert rep["weariness"] == pytest.approx(expected)


# -- fitness: fresh store, defined output ---------------------------------------

def test_fresh_store_defined_output_no_sidecar_minted():
    """A fresh store (init only): contention summary at defaults, no
    rank changes, no 'not replayable', and no file created, removed,
    or modified under the tree — the command mints no sidecar."""
    cli.cmd_init(argparse.Namespace(force=False))
    root = Path(cli.BASE)
    before = _tree_snapshot(root)
    rep = AT.run_attention()
    assert rep["tick"] == 0
    assert rep["pinned"] == 6 and rep["ranked_room"] == 10
    assert rep["view_size"] == 6 and rep["n_records"] == 6
    assert rep["share"] == pytest.approx(1.0)
    assert rep["streaks"] == {"count": 0, "max": None, "at_threshold": 0,
                              "threshold": 3, "boost": 0.5}
    assert rep["would_be"] == {"state_congruent_near_miss_boosted": [],
                               "mood_residue_would_be_boosted": []}
    assert 0.0 <= rep["weariness"] <= 1.0
    for key, gain in rep["replays"].items():
        assert gain["replayable"] is True, key
        assert gain["changes"] == [], key
    assert rep["live_tree_unchanged"] is True
    assert _tree_snapshot(root) == before


# -- fitness: malformed store fails loud -----------------------------------------

def test_missing_records_section_raises_valueerror_before_output(capsys):
    """Missing workspace.records: ValueError before any report line,
    never a quiet zero (genome: silent zero on missing sections).
    run_attention raises (a ValueError); the CLI entry fails clean
    (return 1, nothing on stdout)."""
    cli.cmd_init(argparse.Namespace(force=False))
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    del raw["workspace"]["records"]
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()
    # Drain cmd_init's stdout: the "no output before the raise" assertion
    # is about run_attention, not the fixture's own prints.
    capsys.readouterr()
    with pytest.raises(ValueError, match="workspace.records"):
        AT.run_attention()
    out, err = capsys.readouterr()
    assert out == ""
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(["attention"])
    assert rc == 1
    assert buf.getvalue() == ""
    assert "workspace.records" in capsys.readouterr().err


def test_no_store_raises_valueerror():
    """No store at all: ValueError, not a traceback and not an empty
    report."""
    with pytest.raises(ValueError, match="no store"):
        AT.run_attention()


# -- fitness: read-only, determinism, CLI -----------------------------------------

def test_readonly_sweep_and_determinism():
    """Two runs: byte-identical text, store payload content identical,
    every sidecar byte-identical, no file created or removed, no .tmp
    shadow. Scoped to payload content, per the CLI-construction genome
    item (construction rewrites the row, so mtime is out of scope)."""
    _build_store(target_concepts=("garden",), streak=3,
                 residues={"attachment": 0.5})
    root = Path(cli.BASE)
    before_payload = _payload_bytes()
    before_tree = _tree_snapshot(root)
    out1 = _attention_output()
    out2 = _attention_output()
    assert out1 == out2, "identical store must give byte-identical text"
    assert _payload_bytes() == before_payload, \
        "a read-only command wrote the store!"
    assert _tree_snapshot(root) == before_tree, \
        "a read-only command created, removed, or modified a file!"
    assert not [f for f in before_tree if str(f).endswith(".tmp")], \
        "a .tmp shadow exists in the tree"
    assert "live tree unchanged: True" in out1


def test_attention_does_not_advance_tick():
    """The command never ticks: engine tick identical before/after."""
    ids = _build_store(target_concepts=("garden",), streak=3)
    subject = cli._subject()
    before = subject.engine.state.tick
    AT.run_attention()
    assert cli._subject().engine.state.tick == before
    assert ids  # the store is the fixture; the tick is the assertion


def test_dream_ticks_leave_gain_sidecars_and_tick():
    """Dream ticks leave the gain state the instrument reads
    (familiarity streaks, mood residues) byte-identical and the tick
    unchanged — the waking-only update paths never run in sleep."""
    _build_store(target_concepts=("garden",), streak=3,
                 residues={"attachment": 0.5})
    subject = cli._subject()
    before_fam = Path(cli.FAMILIARITY).read_bytes()
    before_mood = Path(cli.MOOD).read_bytes()
    before_tick = subject.engine.state.tick
    subject.dream_tick()
    subject.dream_tick()
    assert Path(cli.FAMILIARITY).read_bytes() == before_fam, \
        "a dream tick wrote familiarity.json!"
    assert Path(cli.MOOD).read_bytes() == before_mood, \
        "a dream tick wrote mood.json!"
    assert cli._subject().engine.state.tick == before_tick


def test_cli_entry_and_help(capsys):
    """`mind attention` exits 0 with the report header; --help lists
    the command."""
    _build_store(target_concepts=("garden",), streak=3)
    # Drain cmd_init's stdout: the header assertion is about `mind
    # attention`, not the fixture's own prints.
    capsys.readouterr()
    rc = cli.main(["attention"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.startswith("attention — read-only (tick 0)")
    assert "familiarity boost replay: 11 rank changes:" in out
    assert "experience-" in out
    with pytest.raises(SystemExit) as exc:
        cli.main(["attention", "--help"])
    assert exc.value.code == 0
    assert "attention" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "attention" in capsys.readouterr().out
