"""Critic battery R1 for the affect-gain firing ledger (Domain 10).

Spec: research/specs/spec-gain-firings-ledger-2026-12-08.md
Diff under attack: calibos_mind/gains.py (new) + cli.py hook +
`mind gains` + conftest/removal_test GAINS registration.

Verdict: FAIL — one concrete defect, demonstrated end to end
(test_ledger_must_not_log_firing_for_record_boostless_at_view_time).
The hook re-derives both gains with POST-update providers while the
view it observes may have been ranked PRE-update. On a tick where the
heartbeat thinks and no transaction intervenes between the heartbeat
and the familiarity block, the ledger observes the heartbeat's view
directly — and logs a firing for a record that carried no gain when
that view ranked it. That is the spec's own revert signal, verbatim:
"a logged id that a hand check shows carried no gain at that tick"
(hand check = re-derive with the view-time felt levels, boost 0.0).

Why the builder's tests miss it: every seeded provider in
tests/test_gains.py is STABLE across the tick (felt 0.75 holds level 2,
mood residue settled holds), so pre- and post-update reads agree and
the timing choice is untestable there. The defect needs a provider
that moves inside the tick — a felt band crossed by the update — on a
tick where the heartbeat's view survives to the hook. Probe series
(/tmp, synthetic stores):
- probe 2: 2 views/tick (heartbeat pre-update + familiarity rebuild
  post-update); the rebuild is forced by dormancy transactions wiping
  _last_view_ids (cli.py:753/763) on tick 1.
- probe 4: ticks 2-3 are quiet (heartbeat builds no view) — the
  rebuild is the only view, so the ledger is right about it.
- probe 5 (the defect): tick 2 with a message event — the heartbeat
  thinks exactly once, pre-update, zero intervening restores, no
  rebuild — and the ledger still logs the crossing record as firing.

The near-miss half is wrong the same way on that tick: the counted
record (the tick-1 body record) carried no boost at view time either.

The remaining tests PASS and pin the parts that are sound: the
read-only claim for `mind gains` (full-file snapshot, payload-content
equality), the atomic-save shadow gitignore via a real `git add -A`
dry run (genome), and no shadowing definitions (genome).

All fixtures are synthetic /tmp stores via the conftest autouse
fixture. The live store is never opened.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.gains import GainLedger
from calibos_mind.statecongruence import state_congruent_boost_for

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
]


def _init_store():
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _seed_cutoff_9(subject):
    """9 fillers + hunger record H + control C. Room is 10 unpinned
    (VIEW_LIMIT 16 - 6 pinned), so H at importance 1.0 ties the
    fillers and is admitted 10th on store order, WITHOUT any boost."""
    ids = {}
    with subject._transaction():
        for i, (source, text) in enumerate(_FILLERS):
            ids[f"F{i}"] = subject._add(source, text).id
        ids["H"] = subject._add(
            "memory", "A note about feeling hungry at noon.",
            concepts=("hunger",)).id
        ids["C"] = subject._add(
            "memory", "A postcard arrived with no message, only a stamp.").id
    tracker = subject.workspace.salience_tracker
    for i in range(len(_FILLERS)):
        tracker.add_importance(ids[f"F{i}"], 0, 1.0)
    tracker.add_importance(ids["H"], 0, 1.0)
    tracker.add_importance(ids["C"], 0, 0.9)
    tracker.save()
    return ids


def _seed_felt(subject, felt, level, actual):
    itracker = subject.workspace.interoception_tracker
    itracker.data["needs"]["hunger"] = {
        "felt": felt, "last_tick": 0, "level": level}
    itracker.save()
    with subject._transaction():
        subject.engine.state.needs["hunger"] = actual


# -- the defect ---------------------------------------------------------------

def test_ledger_must_not_log_firing_for_record_boostless_at_view_time():
    """FAIL (R1): a felt-band crossing inside the tick's update logs a
    firing the observed view never ranked with.

    Tick 1 settles dormancy (its transactions force a post-update
    rebuild, so the ledger is right about tick 1). Tick 2 is forced
    non-quiet with a message event: the heartbeat thinks exactly once,
    pre-update (felt 0.645, level 1, boost 0.0), admits H on activation
    alone, and no transaction intervenes before the hook, so no rebuild
    happens and the ledger observes the heartbeat's view directly.
    The update then chases felt to ~0.695 (level 2) and the hook's
    post-update re-derivation logs H as a state-congruent firing —
    plus a near-miss for the body record, which was likewise unboosted
    at view time. Per the spec's fitness case ("exactly those ids
    logged ... and no extras") and its revert signal ("a logged id
    that a hand check shows carried no gain at that tick"), tick 2
    must contribute NO ledger entry: at view time nothing fired and
    nothing near-missed.
    """
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.75, 2, 0.75)
    cli._run_tick(subject)
    assert len(GainLedger(cli.GAINS).entries) == 1, \
        "premise: tick 1 logs exactly one firing entry"

    # Re-seed the crossing just below the 0.65 band edge: 0.645 + a
    # 0.35 onset chase toward 0.75 lands ~0.695 even at maximum
    # strain-scaled noise (-0.03), so the level-2 crossing is
    # guaranteed, while pre-update urgency 0.645 < 0.65 is level 1.
    _seed_felt(subject, 0.645, 1, 0.75)
    ws = subject.workspace
    h_rec = next(r for r in ws.records if r.id == ids["H"])
    assert state_congruent_boost_for(h_rec, {"hunger": 1}) == 0.0, \
        "premise: H carries no state-congruent gain at view time"
    subject.message("neighbor", "Hello there, lovely morning.")
    cli._run_tick(subject)

    # Premise: the crossing happened inside the tick's update.
    post = subject.workspace.interoception_tracker.data["needs"]["hunger"]
    assert post["level"] == 2, \
        f"premise: felt must cross to level 2 in the update, got {post}"
    # Premise: the observed view is the heartbeat's pre-update view —
    # H was admitted in it, with no gain.
    assert ids["H"] in subject.workspace._last_view_ids, \
        "premise: H was admitted in the tick's observed view"
    # Verdict: the tick contributes no firing entry. At view time no
    # admitted record carried a gain and no boosted record near-missed,
    # so the >= 1 admitted firing gate must keep the ledger silent.
    ledger = GainLedger(cli.GAINS)
    assert len(ledger.entries) == 1, \
        f"tick 2 must log nothing: H carried no gain when the observed " \
        f"view ranked it, but the ledger recorded {ledger.entries[1:]}"


# -- read-only rigor (passes: pins what is sound) ------------------------------

def _snapshot_files(root: Path):
    return {p: p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_gains_command_writes_nothing_but_construction_rewrite(tmp_path):
    """`mind gains` on a store WITH a ledger: no new file, every file
    except mind.db byte-identical, and the store payload content
    (subject.inspect()) identical. mind.db bytes alone may move: cli
    construction rewrites the SQLite row (genome: CLI construction is
    never mtime-silent) — the assertion is scoped to payload content,
    exactly as the genome prescribes."""
    subject = _init_store()
    ids = _seed_cutoff_9(subject)
    _seed_felt(subject, 0.75, 2, 0.75)
    cli._run_tick(subject)
    assert Path(cli.GAINS).exists(), "premise: a firing tick minted a ledger"
    before_files = _snapshot_files(tmp_path)
    before_payload = subject.inspect()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_gains(argparse.Namespace()) == 0
    assert buf.getvalue(), "premise: the report printed"
    after_files = _snapshot_files(tmp_path)
    assert set(after_files) == set(before_files), \
        "mind gains must create no file"
    changed = [p for p in before_files
               if p != Path(cli.DB) and after_files[p] != before_files[p]]
    assert not changed, \
        f"mind gains rewrote sidecar bytes: {[p.name for p in changed]}"
    assert cli._subject().inspect() == before_payload, \
        "mind gains must not change store payload content"


def test_gains_command_on_fresh_store_mints_nothing(tmp_path):
    subject = _init_store()
    before_files = _snapshot_files(tmp_path)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_gains(argparse.Namespace()) == 0
    assert not Path(cli.GAINS).exists()
    after_files = _snapshot_files(tmp_path)
    assert set(after_files) == set(before_files), \
        "mind gains on a fresh store must create no file"
    # mind.db bytes alone may move (genome: CLI construction rewrites
    # the SQLite row); every other file must be byte-identical.
    changed = [p for p in before_files
               if p != Path(cli.DB) and after_files[p] != before_files[p]]
    assert not changed, \
        f"mind gains rewrote sidecar bytes: {[p.name for p in changed]}"


# -- regression genome: atomic-save shadow + shadowing definitions -----------

def test_git_add_dry_run_ignores_tmp_shadow():
    """Genome (atomic-save shadows are publishable files): plant a
    leftover `gain_firings.json.tmp` shadow and dry-run the backup's
    `git add -A` — the shadow must not be staged. (check-ignore alone
    is not the genome's bar; the dry run is.)"""
    repo_root = Path(cli.__file__).resolve().parent.parent
    shadow = repo_root / "gain_firings.json.tmp"
    assert not shadow.exists(), "premise: no leftover shadow in the repo"
    shadow.write_text('{"ticks": [{"tick": 1, "firings": [], '
                      '"near_miss": {"state-congruent": 0, '
                      '"mood-residue": 0}}]}', encoding="utf-8")
    try:
        result = subprocess.run(
            ["git", "add", "-A", "-n"], cwd=repo_root,
            capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        staged = result.stdout
        assert "gain_firings.json" not in staged, \
            f"leftover atomic-save shadow would be staged by the backup: " \
            f"{[l for l in staged.splitlines() if 'gain_firings' in l]}"
    finally:
        shadow.unlink(missing_ok=True)


def test_no_duplicate_definitions_for_new_names():
    """Genome (shadowing definitions): no top-level name is defined
    twice in cli.py or gains.py — a second `cmd_gains` or `GAINS`
    would silently win."""
    for rel in ("calibos_mind/cli.py", "calibos_mind/gains.py"):
        path = Path(cli.__file__).resolve().parent.parent / rel
        tree = ast.parse(path.read_text(encoding="utf-8"))
        seen: dict[str, list[int]] = {}
        for node in tree.body:
            names = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets
                         if isinstance(t, ast.Name)]
            for name in names:
                seen.setdefault(name, []).append(node.lineno)
        dups = {k: v for k, v in seen.items() if len(v) > 1}
        assert not dups, f"{rel} defines names twice: {dups}"
    cli_src = (Path(cli.__file__).resolve().parent.parent
               / "calibos_mind/cli.py").read_text(encoding="utf-8")
    assert "def cmd_gains(" in cli_src
    assert cli_src.count("def cmd_gains(") == 1
    assert cli_src.count("GAINS = ") == 1
