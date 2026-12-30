"""Critic round 1 hostile tests for the opacity audit (Domain 32).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
opacity-spec-2026-12-30.md. Every objection is a failing test.
Git-semantics premises were verified against real git in /tmp
repos (`git add -A --dry-run`, 2026-12-30) before encoding:
dir-only pattern on a file, leading-space pattern, `shadow-*.tmp`,
`*.tmp` + `!stakes.json.tmp`, negation order, `**/stakes.json`.

All fixtures synthetic; no live store, no writing ./mind command.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from calibos_mind.opacity import (
    PRIVATE_PATHS,
    format_opacity_report,
    opacity_report,
)

ZXQ = "ZXQPRIVATE"


def _state():
    return {
        "config": {"activation_threshold": 0.8, "inner_ear": True},
        "workspace": {"records": [], "sequence": 0},
        "engine": {"tick": 200},
    }


def _backup(tracked=(), gitignore=""):
    rep = opacity_report(
        _state(), availability_path=None, view_size=None,
        tracked_files=list(tracked), gitignore_text=gitignore,
        drift_path=None)
    return rep


def _row(rep, path):
    rows = [r for r in rep["backup"]["private"]
            if r["path"] == path]
    assert rows, (
        f"no private-inventory row for {path!r}; inventory is "
        f"{[r['path'] for r in rep['backup']['private']]}")
    return rows[0]


def _full_gitignore():
    return "\n".join(PRIVATE_PATHS) + "\n"


def _git_add_dry_run(gitignore, files):
    d = Path(tempfile.mkdtemp(prefix="critic-opacity-git-"))
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    (d / ".gitignore").write_text(gitignore, encoding="utf-8")
    for name in files:
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    out = subprocess.run(
        ["git", "add", "-A", "--dry-run"], cwd=d,
        capture_output=True, text=True, check=True).stdout
    return out


# -- F1: inventory misses a local-only sidecar the CLI can create --

def test_deferrals_sidecar_is_in_private_inventory():
    """deferrals.py:352: DeferralTracker sidecar `deferrals.json`
    is 'local-only' and items carry prompt `text`. cli.DEFERRALS
    writes it at repo root. It is in neither PRIVATE_PATHS nor
    .gitignore, so the first defer would be staged by the daily
    backup's `git add -A` while this guard reports clean — the
    exact latent-leak class the guard exists to catch. It must
    surface as private-unignored BEFORE it is ever tracked."""
    gitignore = "\n".join(
        p for p in PRIVATE_PATHS if p != "deferrals.json") + "\n"
    rep = _backup(tracked=[], gitignore=gitignore)
    row = _row(rep, "deferrals.json")
    assert row["classification"] == "private-unignored"
    assert rep["backup"]["classification"] != "private-ignored"


def test_mind_db_sqlite_shadows_are_violations_when_tracked():
    """.gitignore carries `mind.db-*` (SQLite -wal/-shm/-journal
    hold DB pages = private text) but the inventory has only
    `mind.db`. A tracked mind.db-wal is neither a violation nor
    unlisted (not json): the guard reports clean over tracked
    private state."""
    rep = _backup(tracked=["mind.db-wal"],
                  gitignore=_full_gitignore())
    assert rep["backup"]["classification"] == \
        "private-tracked-violation"
    assert rep["backup"]["by_classification"][
        "private-tracked-violation"] >= 1


def test_tracked_file_at_private_dir_path_is_violation():
    """A tracked FILE named `inbox` (dir replaced by a file, or
    force-added) falls under no `inbox/` prefix match and is
    missed entirely."""
    rep = _backup(tracked=["inbox"], gitignore=_full_gitignore())
    assert _row(rep, "inbox/")["classification"] == \
        "private-tracked-violation"


# -- F2: gitignore semantics claimed where real git stages the file --

def test_dir_only_pattern_does_not_cover_a_file():
    """Real git: `stakes.json/` ignores only a directory of that
    name; a stakes.json FILE is staged by git add -A (verified).
    The guard strips the trailing slash and claims coverage."""
    assert "stakes.json" in _git_add_dry_run(
        "stakes.json/\n", ["stakes.json"])
    rep = _backup(gitignore="stakes.json/\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"


def test_leading_space_pattern_does_not_cover():
    """Real git: a leading space is literal; ` stakes.json`
    stages stakes.json (verified). The guard strips each line
    and claims coverage."""
    assert "stakes.json" in _git_add_dry_run(
        " stakes.json\n", ["stakes.json"])
    rep = _backup(gitignore=" stakes.json\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"


def test_tmp_canaries_do_not_prove_class_coverage():
    """`shadow-*.tmp` matches both of the guard's canary names
    (shadow-one.tmp / shadow-two.tmp) but not stakes.json.tmp,
    which real git stages (verified). The guard claims the
    whole *.tmp class private-ignored."""
    assert "stakes.json.tmp" in _git_add_dry_run(
        "shadow-*.tmp\n", ["stakes.json.tmp"])
    rep = _backup(gitignore="shadow-*.tmp\n")
    assert _row(rep, "*.tmp")["classification"] == \
        "private-unignored"


def test_negated_single_tmp_shadow_is_not_covered():
    """`*.tmp` + `!stakes.json.tmp`: real git stages
    stakes.json.tmp (verified). The negation names one shadow,
    so it does not match the guard's canaries, coverage is
    claimed, and the one shadow holding verbatim commitment
    text is exactly the one that leaks."""
    assert "stakes.json.tmp" in _git_add_dry_run(
        "*.tmp\n!stakes.json.tmp\n", ["stakes.json.tmp"])
    rep = _backup(gitignore="*.tmp\n!stakes.json.tmp\n")
    assert _row(rep, "*.tmp")["classification"] == \
        "private-unignored"


# -- F3: gitignore semantics denied where real git ignores (exactness) --

def test_negation_before_positive_still_ignored():
    """Git is last-match-wins: `!stakes.json` then `stakes.json`
    ignores the file (verified: not staged). The guard lets any
    negation cancel coverage regardless of order."""
    assert "stakes.json" not in _git_add_dry_run(
        "!stakes.json\nstakes.json\n", ["stakes.json"])
    rep = _backup(gitignore="!stakes.json\nstakes.json\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-ignored"


def test_double_star_prefix_covers_root_file():
    """Real git: `**/stakes.json` ignores root stakes.json
    (verified via check-ignore). fnmatch needs the slash, so
    the guard reports a false private-unignored."""
    assert "stakes.json" not in _git_add_dry_run(
        "**/stakes.json\n", ["stakes.json"])
    rep = _backup(gitignore="**/stakes.json\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-ignored"


def test_dir_contents_pattern_covers_dir_entry():
    """Real git: `inbox/*` stages nothing under inbox/ (verified
    shape: contents ignored, empty dir untracked). The guard
    reports inbox/ private-unignored."""
    out = _git_add_dry_run("inbox/*\n", ["inbox/prompt-0001.json"])
    assert "prompt-0001" not in out
    rep = _backup(gitignore="inbox/*\n")
    assert _row(rep, "inbox/")["classification"] == \
        "private-ignored"


# -- regression-genome evidence that must keep passing ---------------

def test_unknown_filenames_never_rendered():
    rep = _backup(
        tracked=[f"{ZXQ}.json", f"{ZXQ}.tmp"],
        gitignore=_full_gitignore())
    text = format_opacity_report(rep)
    assert ZXQ not in text
    assert ZXQ not in repr(rep)
    assert rep["backup"]["unlisted_count"] == 1
    assert _row(rep, "*.tmp")["classification"] == \
        "private-tracked-violation"


def test_malformed_tracked_entry_name_withheld():
    with pytest.raises(ValueError) as excinfo:
        _backup(tracked=[f"/{ZXQ}.json"], gitignore="")
    assert ZXQ not in str(excinfo.value)
