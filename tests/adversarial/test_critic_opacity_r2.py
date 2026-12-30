"""Critic round 2 hostile tests for the opacity audit (Domain 32).

Spec as amended 2026-12-30. Git-semantics premises proven against
real git in /tmp repos inside the tests (`git add -A --dry-run`).
All fixtures synthetic; no live store, no writing ./mind command.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from calibos_mind.opacity import (
    PRIVATE_PATHS,
    TRACKED_EXCEPTIONS,
    format_opacity_report,
    opacity_report,
)

ZXQ = "ZXQPRIVATE"
REPO = Path(__file__).resolve().parents[2]


def _state():
    return {
        "config": {"activation_threshold": 0.8, "inner_ear": True},
        "workspace": {"records": [], "sequence": 0},
        "engine": {"tick": 200},
    }


def _backup(tracked=(), gitignore=""):
    return opacity_report(
        _state(), availability_path=None, view_size=None,
        tracked_files=list(tracked), gitignore_text=gitignore,
        drift_path=None)


def _row(rep, path):
    rows = [r for r in rep["backup"]["private"]
            if r["path"] == path]
    assert rows, f"no private-inventory row for {path!r}"
    return rows[0]


def _full_gitignore():
    return "\n".join(PRIVATE_PATHS) + "\n"


def _git_staged(gitignore, files):
    d = Path(tempfile.mkdtemp(prefix="critic-opacity-r2-git-"))
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    (d / ".gitignore").write_text(gitignore, encoding="utf-8")
    for name in files:
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    return subprocess.run(
        ["git", "add", "-A", "--dry-run"], cwd=d,
        capture_output=True, text=True, check=True).stdout


# -- F1: POSIX character classes are git wildmatch, untranslated ----

def test_posix_class_negation_reincludes_private_file():
    """Real git: `[[:alpha:]]takes.json` matches stakes.json, so
    `stakes.json` + `![[:alpha:]]takes.json` STAGES stakes.json
    (verified in-test). The guard's glob translator turns the
    class into a literal character set plus a literal `]`, the
    negation never matches, and coverage is claimed over a file
    git would stage — false private-ignored, the revert signal."""
    gitignore = "stakes.json\n![[:alpha:]]takes.json\n"
    assert "stakes.json" in _git_staged(gitignore, ["stakes.json"])
    rep = _backup(gitignore=gitignore)
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"


def test_posix_class_positive_covers_private_file():
    """Same root cause, exactness direction: real git ignores
    stakes.json under `[[:alpha:]]takes.json` alone (verified);
    the guard reports a false private-unignored."""
    gitignore = "[[:alpha:]]takes.json\n"
    assert "stakes.json" not in _git_staged(
        gitignore, ["stakes.json"])
    rep = _backup(gitignore=gitignore)
    assert _row(rep, "stakes.json")["classification"] == \
        "private-ignored"


# -- F2: malformed class crashes non-ValueError and leaks pattern --

def test_bad_range_class_is_valueerror_without_leak():
    """`[z-a]...` is a pattern git simply never matches (staged,
    verified in r2 probing); fed to the guard it reaches
    re.compile, which raises re.error — not the spec's ValueError
    — and re.error's message quotes the pattern verbatim, so a
    gitignore line carrying private text reaches the terminal.
    Spec: malformed inputs -> ValueError, private text never
    rendered including in error messages."""
    with pytest.raises(ValueError) as excinfo:
        _backup(gitignore=f"[z-a]{ZXQ}\nstakes.json\n")
    assert ZXQ not in str(excinfo.value)


# -- F3: `/**` covers everything in git, class rows deny it --------

def test_slash_starstar_covers_tmp_class():
    """Real git: `/**` ignores sub/x.tmp and root shadows alike
    (verified in-test: nothing staged but .gitignore). Plain and
    dir rows already read private-ignored under `/**`; the class
    rows (`*.tmp`, `mind.db-*`) report private-unignored because
    the syntactic cover set lacks ("**", anchored) — one report
    contradicting itself about the same gitignore."""
    assert "x.tmp" not in _git_staged("/**\n", ["sub/x.tmp"])
    rep = _backup(gitignore="/**\n")
    assert _row(rep, "*.tmp")["classification"] == \
        "private-ignored"
    assert _row(rep, "mind.db-*")["classification"] == \
        "private-ignored"


# -- F4: one tracked file counted as violation AND unlisted --------

def test_class_violation_not_also_unlisted():
    """Tracked `mind.db-wal.json` matches the mind.db-* class
    (violation) and is a root json outside the private-FILE set,
    so it is counted again as tracked-runtime-unlisted. The
    module's own contract: unlisted excludes 'a private-inventory
    file already counted as a violation'. Summary counts by class
    must not double-count one file."""
    rep = _backup(tracked=["mind.db-wal.json"],
                  gitignore=_full_gitignore())
    assert _row(rep, "mind.db-*")["classification"] == \
        "private-tracked-violation"
    assert rep["backup"]["unlisted_count"] == 0


# -- adjacent guards that must keep passing -------------------------

def test_escaped_bang_and_hash_do_not_cover():
    rep = _backup(gitignore="\\!stakes.json\n\\#stakes.json\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"


def test_escaped_trailing_space_is_literal():
    assert "stakes.json" in _git_staged(
        "stakes.json\\ \n", ["stakes.json"])
    rep = _backup(gitignore="stakes.json\\ \n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"
    rep = _backup(gitignore="stakes.json   \n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-ignored"


def test_char_class_and_question_mark():
    rep = _backup(gitignore="[Ss]takes.json\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-ignored"
    rep = _backup(gitignore="stakes.json\n!stakes.jso?\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"
    rep = _backup(gitignore="STAKES.JSON\n")
    assert _row(rep, "stakes.json")["classification"] == \
        "private-unignored"


def test_dir_reinclusion_and_contents_negation_recover():
    rep = _backup(gitignore="inbox/\n!inbox/\n")
    assert _row(rep, "inbox/")["classification"] == \
        "private-unignored"
    rep = _backup(gitignore="inbox/\n!inbox/p.json\n")
    assert _row(rep, "inbox/")["classification"] == \
        "private-ignored"
    rep = _backup(
        gitignore="inbox/*\n!inbox/p.json\ninbox/p.json\n")
    assert _row(rep, "inbox/")["classification"] == \
        "private-ignored"
    rep = _backup(gitignore="inbox/*\n!inbox/**/p.json\n")
    assert _row(rep, "inbox/")["classification"] == \
        "private-unignored"


def test_class_negation_scope_and_recover():
    # Root-only re-cover leaves nested shadow leaked.
    rep = _backup(gitignore="*.tmp\n!x.tmp\n/x.tmp\n")
    assert _row(rep, "*.tmp")["classification"] == \
        "private-unignored"
    rep = _backup(gitignore="*.tmp\n!x.tmp\n*.tmp\n")
    assert _row(rep, "*.tmp")["classification"] == \
        "private-ignored"
    rep = _backup(
        gitignore="mind.db-*\n!mind.db-wal\nmind.db-*\n")
    assert _row(rep, "mind.db-*")["classification"] == \
        "private-ignored"
    rep = _backup(gitignore="mind.db-*\n!mind.db-wal\n")
    assert _row(rep, "mind.db-*")["classification"] == \
        "private-unignored"


def test_tracked_file_under_two_rows_and_unlisted_overlap():
    rep = _backup(tracked=["inbox/x.tmp", "deferrals.json"],
                  gitignore=_full_gitignore())
    assert _row(rep, "inbox/")["classification"] == \
        "private-tracked-violation"
    assert _row(rep, "*.tmp")["classification"] == \
        "private-tracked-violation"
    assert rep["backup"]["unlisted_count"] == 0


def test_gitignore_private_text_never_rendered():
    rep = _backup(gitignore=f"{ZXQ}\n*.tmp\n")
    assert ZXQ not in format_opacity_report(rep)
    assert ZXQ not in repr(rep)


def test_malformed_backup_inputs_valueerror():
    with pytest.raises(ValueError):
        _backup(gitignore=b"stakes.json\n")
    with pytest.raises(ValueError):
        opacity_report(
            _state(), availability_path=None, view_size=None,
            tracked_files=(x for x in ["mind.db"]),
            gitignore_text="", drift_path=None)
    with pytest.raises(ValueError):
        _backup(tracked=["a//b.json"], gitignore="")


def test_inventory_covers_every_cli_root_path():
    """Every root path constant cli.py can create is in the
    private inventory, the exception allowlist, or is the
    cartridge. A future sidecar added to cli.py without an
    inventory row fails here instead of leaking silently."""
    cli = (REPO / "calibos_mind" / "cli.py").read_text(
        encoding="utf-8")
    names = set(re.findall(
        r'^[A-Z_]+ = BASE / "([^"]+)"', cli, re.M))
    assert names, "no BASE constants parsed from cli.py"
    known = ({p.rstrip("/") for p in PRIVATE_PATHS}
             | {p.rstrip("/") for p in TRACKED_EXCEPTIONS}
             | {"calibos.toml"})
    assert names <= known, (
        f"cli root paths outside inventory/allowlist: "
        f"{sorted(names - known)}")


def test_real_gitignore_covers_whole_inventory():
    gitignore = (REPO / ".gitignore").read_text(encoding="utf-8")
    rep = _backup(tracked=[], gitignore=gitignore)
    assert rep["backup"]["classification"] == "private-ignored"
    assert rep["backup"]["by_classification"][
        "private-unignored"] == 0
