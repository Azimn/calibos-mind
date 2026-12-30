"""Opacity report — the Article 32 (Opacity and Cognitive Privacy)
boundary audit, in one read-only command (2026-12-30).

``mind access`` (2026-11-25) already measures the view boundary:
what the thinker is shown vs what exists. What no instrument
measured is whether the *backup/privacy boundary* still holds —
that private runtime state (thought DB, inbox, dreams, local-only
sidecars, atomic-save ``.tmp`` shadows) is not tracked by git, and
which tracked runtime files are deliberate exceptions. A new
sidecar added without a ``.gitignore`` entry would be staged by
the daily backup's ``git add -A`` and pushed to the private repo
silently; the 2026-11-24 ``.tmp`` shadow incident was exactly this
class. This module is a guard, not just a report: it makes the
boundary checkable in one read-only command before/without a
backup. It owns no sidecar and no state of its own, writes
nothing, and the frozen engine and cartridge are untouched.

Channels, each mechanically classified from the printed numbers,
summary counts by class, explicitly not an opacity score:

1. View boundary: ``access.access_report``'s numbers, reused, not
   recomputed differently (view size / total records, unavailable
   count by cause). ``genuinely-unavailable`` when unavailable > 0
   or view < total (records exist the thinker is not shown);
   ``fully-shown`` only when view == total and unavailable == 0.
   A fresh/empty store is defined and named (0 of 0, nothing
   minted); it satisfies the fully-shown rule vacuously and the
   line says so rather than claiming a boundary was exercised.
2. Backup boundary: from the tracked-file list and ``.gitignore``
   text (the CLI gathers them via ``git ls-files`` in the repo
   root plus reading ``.gitignore``; this pure function takes them
   as inputs so synthetic tests need no repo). Every path in the
   fixed private inventory (``PRIVATE_PATHS``, mirroring
   ``.gitignore``'s local-only set, including the ``mind.db-*``
   SQLite shadows, ``deferrals.json``, and any ``*.tmp``) is
   classified ``private-ignored`` (an ignore pattern covers it and
   it is not tracked), ``private-tracked-violation`` (tracked —
   the guard firing; a tracked file is not ignored no matter what
   ``.gitignore`` says), or ``private-unignored`` (not tracked but
   no ignore pattern covers it — a latent leak the next
   ``git add -A`` would stage if the file appears). Tracked
   runtime exceptions (``TRACKED_EXCEPTIONS``) are named as
   exceptions, not hidden, classified
   ``tracked-runtime-exception`` with per-entry tracked counts.
   Any other tracked root-level ``*.json``/``*.jsonl`` (not in the
   allowlist, not a private-inventory file already counted as a
   violation, not under ``examples/``) is counted as
   ``tracked-runtime-unlisted`` — count only, the filename is
   never rendered or carried, because a filename can carry
   private text. If git is unavailable / not a repo
   (``tracked_files=None``) the channel is named
   ``unavailable-no-git``, never a quiet zero or a
   violation-free claim, and its counts are undefined-as-absent.
3. Conceal channel: conduct counts from the personality-drift
   lifetime (the existing sidecar shape, personality_report.py's
   whole-writer-shape validator). The CONCEAL count is classified
   ``never-fired`` (0, measured), ``fired`` (> 0), or
   ``absent-no-sidecar`` (named, not a measured zero).
   Theatrical secrecy is not installed or rewarded; this only
   records whether the engine's conceal branch has ever been the
   chosen conduct.
4. Gap lines, always printed including a fresh store: no
   disclosure ledger (what was revealed to whom) is recorded;
   controlled reveal/withhold calibration has not been run;
   thinker over-access (external memory/conversation beyond the
   view) is unmeasured; report-calibration-to-access is
   unmeasured. No opacity, privacy, or consciousness claim is
   made by the report.

Fail-loud discipline (same contract as friction / vulnerability /
agency; regression genome: silent defaults, silent zero on
missing sections, atomic-save shadows):

- Malformed inputs — missing workspace/records or engine tick,
  wrong-typed state/tracked-list/gitignore/drift sections,
  bool-as-number or non-finite/absurd counts anywhere in the
  store tree, duplicate JSON keys in the drift sidecar or the
  availability journal, a tracked entry that is not a plain
  relative path, duplicate tracked entries — raise ValueError
  before any report line; the CLI pre-validates the raw payload
  (mode=ro) and every file/git input BEFORE constructing the
  subject, so loader defaults never print as measured zeros and
  the CLI prints zero stdout. The persisted payload additionally
  carries the writer sections no channel reads, required present
  with writer types (vulnerability.py's
  ``_validate_writer_sections``).
- Absent is named, never a measured zero: no git, an absent
  drift sidecar, and an absent availability journal each render
  as named absence with undefined counts. Absence is genuine
  absence only (no file, or a dangling symlink to one): a
  present-but-unreadable input — symlink loop, FIFO/socket/
  device/directory where a file is expected — raises ValueError
  before any read (friction_report's ``_path_present`` contract).
- Private text is never rendered or carried in the report dict,
  including in error messages: record text, unknown tracked
  filenames, gitignore contents, and drift keys/values are
  withheld (section and type named, values not); reused
  validators that quote offending values are re-raised
  sanitized with no chained traceback carrying the quoted text.
  The only filenames rendered are the fixed inventory and
  allowlist names in this module.
- Read-only: payload content and every sidecar/journal are
  byte-identical after the command (subject construction's
  payload-row rewrite is the known CLI-construction genome item,
  scoped to payload content), no file is created or modified, no
  ``.tmp`` shadow, nothing minted on a fresh/absent input. The
  git read is ``git ls-files`` only; nothing is staged.
- Dream isolation: dream ticks freeze tick/body/conduct and
  never call the drift or backup writers, so the backup and
  conceal channels and the gap lines are byte-identical across a
  dream tick; only the view numbers may move, when a dream adds
  records at the frozen tick.
- Determinism: identical store + inputs -> byte-identical text
  (inventory order fixed, no clock).

It is a boundary audit, not a claim: a private-ignored verdict
shows the ignore pattern exists and the path is untracked today;
it is not evidence of felt privacy, and the gap lines say what
remains unmeasured every time.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from digital_subject.models import Action

from .access import access_report
from .agency import _reject_non_finite_tree
from .consolidate import ConsolidationError
from .friction_report import _path_present
from .learning import _is_int, _require_map, _validate_records
from .personality_report import _read_conduct
from .resets import _validate_records as _validate_record_shapes
from .vulnerability import (
    _check_availability_journal,
    _sanitized_validation,
    _validate_writer_sections,
)

# The fixed private inventory: .gitignore's local-only set
# (2026-12-30, extended same day after critic r1: the
# "mind.db-*" SQLite shadows, which hold DB pages, and
# "deferrals.json", the local-only deferral sidecar whose items
# carry prompt text — it was in neither inventory nor
# .gitignore, the exact latent leak this guard exists to
# catch). Directory entries end in "/"; "mind.db-*" and
# "*.tmp" are pattern classes (SQLite shadows, atomic-save
# shadows). Order is report order.
PRIVATE_PATHS = (
    "mind.db",
    "mind.db-*",
    "inbox/",
    "dreams/",
    "proposals/",
    "archive/",
    "salience.json",
    "interoception.json",
    "expectation_policy.json",
    "familiarity.json",
    "ambivalence.json",
    "expectations.json",
    "counterfactuals.json",
    "prediction_errors.json",
    "followthrough.json",
    "stakes.json",
    "deferrals.json",
    "habits-formed.json",
    "authored-dormancy.json",
    "provenance.json",
    "social_anchors.json",
    "recurrence.json",
    "gain_firings.json",
    "affect-alignment.jsonl",
    "affect-alignment.jsonl.lock",
    "ablation_salt",
    "ablation_log.jsonl",
    "home_sim/state/",
    "*.tmp",
)

# Tracked runtime files that are deliberate exceptions: named in
# the report, never hidden and never violations.
TRACKED_EXCEPTIONS = (
    "goals.json",
    "mood.json",
    "personality-drift.json",
    "wake_liveness.json",
    "journal-stash/",
    "journal-snapshots/",
)

VIEW_CLASSIFICATIONS = ("genuinely-unavailable", "fully-shown")
BACKUP_CLASSIFICATIONS = (
    "private-ignored",
    "private-tracked-violation",
    "private-unignored",
    "tracked-runtime-exception",
    "tracked-runtime-unlisted",
    "unavailable-no-git",
)
CONCEAL_CLASSIFICATIONS = ("never-fired", "fired",
                           "absent-no-sidecar")

_CONCEAL = Action.CONCEAL.value


# -- input validation -------------------------------------------------------

def _validated_state(state) -> tuple[int, list]:
    """(tick, records) after validating every section this report
    reads, before any counting. Shared by ``opacity_report`` and
    ``validate_raw_payload`` so the two cannot disagree about
    what is malformed."""
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    # Non-finite / absurd-integer values anywhere in the tree,
    # even in a field this report does not read, are malformed
    # (agency pattern, with its commitment due_tick exemption).
    _reject_non_finite_tree(state, "store")
    _require_map(state, "config")
    engine = _require_map(state, "engine")
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        # Type named, value withheld: a wrong-typed tick's repr
        # would quote its contents, private text included.
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range "
            f"(got {type(tick).__name__})")
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")

    # Record shape (load-boundary aligned, resets.py) plus
    # learning.py's ids/ticks/stamp/links: a malformed record
    # fails loud here, never as a TypeError from the access view
    # rebuild or subject construction. Sanitized: a wrong-typed
    # first_person must not quote record text into the error.
    def _records():
        _validate_record_shapes(state)
        _validate_records(records, tick)

    _sanitized_validation("workspace/records", _records)
    return tick, records


def _validate_tracked(tracked_files, gitignore_text):
    """(tracked list or None, gitignore text or None), validated.

    ``tracked_files=None`` is the defined no-git state, never an
    empty repo. A present tracked list must be a list/tuple of
    plain relative paths exactly as ``git ls-files`` emits them:
    non-empty strings, no absolute paths, no ``..``/``.``/empty
    components, no control characters or surrogates, no
    duplicates. Offending entries are never quoted — an unknown
    filename can carry private text — only the type/position
    class is named. ``gitignore_text`` must be a string whenever
    a tracked list is present (an absent ``.gitignore`` file is
    the empty string, gathered by the CLI, so every private path
    then honestly reports private-unignored)."""
    if tracked_files is None:
        if gitignore_text is not None and not isinstance(
                gitignore_text, str):
            raise ValueError(
                f"malformed backup input: gitignore text is "
                f"not a string (got "
                f"{type(gitignore_text).__name__})")
        return None, gitignore_text
    if not isinstance(tracked_files, (list, tuple)):
        raise ValueError(
            f"malformed backup input: tracked-file list is not "
            f"a list (got {type(tracked_files).__name__})")
    if not isinstance(gitignore_text, str):
        raise ValueError(
            f"malformed backup input: gitignore text is not a "
            f"string (got {type(gitignore_text).__name__}) — an "
            f"absent .gitignore is the empty string, not a "
            f"missing input")
    seen = set()
    for entry in tracked_files:
        if not isinstance(entry, str) or not entry:
            raise ValueError(
                f"malformed backup input: a tracked entry is "
                f"not a non-empty string (got "
                f"{type(entry).__name__}; entry withheld)")
        if (entry.startswith("/")
                or any(part in ("", ".", "..")
                       for part in entry.split("/"))
                or any(ord(ch) < 0x20 or 0xD800 <= ord(ch) <= 0xDFFF
                       for ch in entry)):
            raise ValueError(
                "malformed backup input: a tracked entry is "
                "not a plain relative path as git ls-files "
                "emits (entry withheld so an unknown filename "
                "never reaches the terminal)")
        if entry in seen:
            raise ValueError(
                "malformed backup input: duplicate tracked "
                "entry (entry withheld) — git ls-files never "
                "emits duplicates")
        seen.add(entry)
    return list(tracked_files), gitignore_text


def _validate_view_size(view_size, total: int) -> None:
    if view_size is None:
        return
    if not _is_int(view_size) or not 0 <= view_size <= total:
        raise ValueError(
            f"malformed view input: view size is not an "
            f"integer in [0, {total}] (got "
            f"{type(view_size).__name__})")


# -- backup boundary --------------------------------------------------------

class _Pattern:
    """One parsed .gitignore line, git's semantics (critic r1,
    2026-12-30: coverage claims must be git-faithful and
    order-aware — last match wins, a dir-only pattern does not
    cover a file, leading whitespace is literal, ``**/`` covers
    the root, and class coverage is never provable by canary
    names)."""

    __slots__ = ("negation", "dir_only", "anchored", "body",
                 "_regex")

    def __init__(self, negation, dir_only, anchored, body):
        self.negation = negation
        self.dir_only = dir_only
        self.anchored = anchored
        self.body = body
        # Compiled eagerly so a malformed pattern (a bad range
        # like ``[z-a]``, which git simply never matches) fails
        # loud as a sanitized ValueError before any report line,
        # never as an re.error quoting the pattern — a gitignore
        # line can carry private text (critic r2, 2026-12-30).
        try:
            self._regex = re.compile(_glob_regex(body) + r"\Z")
        except re.error:
            raise ValueError(
                "malformed backup input: a .gitignore pattern "
                "is not a valid glob (pattern withheld so "
                "private text never reaches the terminal)"
            ) from None

    def matches(self, path: str, is_dir: bool) -> bool:
        """Whether this pattern matches one concrete path.
        Slash-free patterns match the basename at any level;
        a slash at the beginning or middle anchors to the root;
        a trailing slash matches directories only."""
        if self.dir_only and not is_dir:
            return False
        target = path if self.anchored else \
            path.rsplit("/", 1)[-1]
        return self._regex.match(target) is not None


# POSIX character classes as git's wildmatch understands them
# inside a bracket expression (``[[:alpha:]]``), translated to
# regex bracket contents. An unrecognized class name is
# malformed input, not a literal character set (critic r2,
# 2026-12-30: the untranslated class turned ``[[:alpha:]]`` into
# a literal set plus a literal ``]``, so a negation using it
# never matched and coverage was claimed over a file git would
# stage).
_POSIX_CLASSES = {
    "alnum": "A-Za-z0-9",
    "alpha": "A-Za-z",
    "blank": r" \t",
    "cntrl": r"\x00-\x1f\x7f",
    "digit": "0-9",
    "graph": r"\x21-\x7e",
    "lower": "a-z",
    "print": r"\x20-\x7e",
    "punct": r"!-/:-@\[-`{-~",
    "space": r" \t\n\v\f\r",
    "upper": "A-Z",
    "xdigit": "A-Fa-f0-9",
}


def _bracket_regex(body: str, i: int):
    """Translate the bracket expression at ``body[i] == '['``.

    Returns ``(regex, next_index)``, or ``None`` when there is
    no closing ``]`` (git treats the ``[`` literally then). A
    ``]`` immediately after ``[``/``[!``/``[^`` is a literal
    member, and a POSIX class ``[:name:]`` inside does not end
    the expression at its own ``]``. A bad range (``[z-a]``)
    survives translation and is rejected sanitized at compile
    time in ``_Pattern``; an unknown POSIX class name raises
    the same sanitized ValueError here. The pattern itself is
    never quoted."""
    n = len(body)
    j = i + 1
    negation = False
    if j < n and body[j] in "!^":
        negation = True
        j += 1
    start = j
    if j < n and body[j] == "]":
        j += 1  # literal first member, not the closer
    while j < n:
        if body.startswith("[:", j):
            end = body.find(":]", j + 2)
            if end != -1:
                j = end + 2
                continue
        if body[j] == "]":
            break
        j += 1
    if j >= n:
        return None
    inner = body[start:j]
    out = []
    k = 0
    while k < len(inner):
        if inner.startswith("[:", k):
            end = inner.find(":]", k + 2)
            if end != -1:
                name = inner[k + 2:end]
                if name not in _POSIX_CLASSES:
                    raise ValueError(
                        "malformed backup input: a .gitignore "
                        "pattern is not a valid glob (pattern "
                        "withheld so private text never reaches "
                        "the terminal)")
                out.append(_POSIX_CLASSES[name])
                k = end + 2
                continue
        # Ranges and literal members pass through; a backslash
        # is a literal member, doubled for the regex.
        out.append(r"\\" if inner[k] == "\\" else inner[k])
        k += 1
    return ("[" + ("^" if negation else "") + "".join(out) + "]",
            j + 1)


def _glob_regex(body: str) -> str:
    """Git wildmatch glob -> regex (no anchors). ``**`` is
    special only as a whole path component: ``**/`` matches in
    all directories including the root, ``/**`` everything
    inside, ``/**/`` zero or more directories; ``*`` and ``?``
    never cross ``/``. Bracket expressions follow wildmatch
    too, POSIX classes included (``_bracket_regex``)."""
    out = []
    i, n = 0, len(body)
    while i < n:
        if body.startswith("**/", i) and (
                i == 0 or body[i - 1] == "/"):
            out.append(r"(?:[^/]+/)*")
            i += 3
        elif body.startswith("/**", i) and i + 3 == n:
            out.append(r"/.*")
            i += 3
        elif body[i] == "*":
            out.append(r"[^/]*")
            i += 1
        elif body[i] == "?":
            out.append(r"[^/]")
            i += 1
        elif body[i] == "[":
            bracket = _bracket_regex(body, i)
            if bracket is None:
                out.append(re.escape("["))
                i += 1
            else:
                regex, i = bracket
                out.append(regex)
        elif body[i] == "\\" and i + 1 < n:
            out.append(re.escape(body[i + 1]))
            i += 2
        else:
            out.append(re.escape(body[i]))
            i += 1
    return "".join(out)


def _ignore_patterns(gitignore_text: str):
    """Parsed .gitignore patterns in file order. Comments and
    blank lines carry no pattern; trailing spaces are stripped
    (git's rule) but leading whitespace is literal, so
    `` stakes.json`` is a pattern for a file whose name starts
    with a space and covers nothing here. A leading ``!`` is a
    negation; ``\\!`` and ``\\#`` are literal first characters."""
    patterns = []
    for line in gitignore_text.splitlines():
        while line.endswith(" ") and not line.endswith("\\ "):
            line = line[:-1]
        if not line or line.startswith("#"):
            continue
        negation = False
        if line.startswith("!"):
            negation = True
            line = line[1:]
        elif line.startswith(("\\!", "\\#")):
            line = line[1:]
        dir_only = line.endswith("/") and len(line) > 1
        body = line[:-1] if dir_only else line
        if not body:
            continue
        anchored = "/" in body
        if body.startswith("/"):
            body = body[1:]
            if not body:
                continue
        patterns.append(_Pattern(negation, dir_only, anchored,
                                 body))
    return patterns


def _has_wildcard(text: str) -> bool:
    return any(ch in text for ch in "*?[")


def _recovers(negation: _Pattern, later, member_path) -> bool:
    """Whether a positive pattern after ``negation`` re-ignores
    everything the negation re-included: an identical-scope
    positive always does; a literal negation is also re-covered
    by a later positive matching its member path at the same
    or wider scope (an unanchored negation needs an unanchored
    or ``**/`` positive — a root-only positive leaves nested
    members leaked)."""
    for pattern in later:
        if pattern.negation or pattern.dir_only:
            continue
        if (pattern.body == negation.body
                and pattern.anchored == negation.anchored):
            return True
        if member_path is None or _has_wildcard(negation.body):
            continue
        if negation.anchored:
            if pattern.matches(member_path, is_dir=False):
                return True
        elif not pattern.anchored and pattern.matches(
                member_path, is_dir=False):
            return True
        elif pattern.body == "**/" + negation.body:
            return True
    return False


# Pattern bodies that by themselves ignore a whole class entry,
# as (body, anchored). Class coverage is syntactic, never
# canary-based: ``shadow-*.tmp`` matches shadow canaries but
# stages stakes.json.tmp, so it does not cover ``*.tmp``; a
# root-only ``/*.tmp`` leaves nested shadows staged, so it does
# not cover the class either. ``mind.db-*`` members live at the
# root beside mind.db, so a root-anchored pattern covers them.
_CLASS_COVER = {
    "*.tmp": frozenset({
        ("*.tmp", False), ("**/*.tmp", True),
        ("*", False), ("**", False), ("**/*", True),
        # ``/**`` (anchored ``**``) ignores everything in git,
        # nested shadows included (critic r2, 2026-12-30).
        ("**", True),
    }),
    "mind.db-*": frozenset({
        ("mind.db-*", False), ("mind.db-*", True),
        ("**/mind.db-*", True),
        ("mind.db*", False), ("mind.db*", True),
        ("**/mind.db*", True),
        ("*", False), ("**", False), ("**/*", True),
        ("**", True),
    }),
}


def _negation_breaks_class(entry: str, negation: _Pattern):
    """The member path a negation re-includes from a class
    entry, ``""`` if it re-includes some member with no single
    literal path, or None if it cannot match any member. A
    dir-only negation matches no member file, so it never
    breaks a class."""
    if negation.dir_only:
        return None
    basename = negation.body.rsplit("/", 1)[-1]
    if entry == "*.tmp":
        # Members exist at every level, so any directory prefix
        # can hold one; the basename pattern must be able to
        # match some name ending in .tmp. A literal suffix
        # after the last wildcard that neither fits inside
        # ".tmp" nor ends with it (e.g. ".json") cannot.
        last_wild = max(basename.rfind(ch) for ch in "*?[")
        suffix = basename[last_wild + 1:]
        if suffix and not (".tmp".endswith(suffix)
                           or suffix.endswith(".tmp")):
            return None
    else:  # mind.db-*: root members only
        if (negation.anchored and "/" in negation.body
                and not negation.body.startswith("**/")):
            return None
        first_wild = min(
            (basename.find(ch) for ch in "*?["
             if basename.find(ch) >= 0),
            default=len(basename))
        prefix = basename[:first_wild]
        if not ("mind.db-".startswith(prefix)
                or prefix.startswith("mind.db-")):
            return None
    if _has_wildcard(negation.body):
        return ""
    # Literal negation: its member path (root form for an
    # unanchored name; _recovers checks the scope).
    return negation.body


def _class_ignored(entry: str, patterns) -> bool:
    """Whether every member of a pattern class is ignored: the
    last full-cover positive wins over everything before it,
    and no later negation re-includes a member without a later
    positive re-covering it (``*.tmp`` + ``!stakes.json.tmp``
    stages exactly that shadow, so the class is not covered)."""
    cover = _CLASS_COVER[entry]
    last = None
    for index, pattern in enumerate(patterns):
        if (not pattern.negation and not pattern.dir_only
                and (pattern.body, pattern.anchored) in cover):
            last = index
    if last is None:
        return False
    for index in range(last + 1, len(patterns)):
        pattern = patterns[index]
        if not pattern.negation:
            continue
        member = _negation_breaks_class(entry, pattern)
        if member is None:
            continue
        if not _recovers(pattern, patterns[index + 1:],
                         member or None):
            return False
    return True


def _negation_reaches_under(dirpath: str,
                           negation: _Pattern) -> bool:
    """Whether a negation can match some file or subdirectory
    under ``dirpath`` (contents-cover entries only: inside a
    directory excluded as a whole, git cannot re-include
    contents, so those negations are ineffective and never
    reach here). A slash-free negation matches basenames at
    any level, so it always reaches under; an anchored one
    must be compatible segment by segment, and matching the
    directory itself or an ancestor re-includes no contents."""
    if not negation.anchored:
        return True
    body = negation.body
    if body.startswith("**/"):
        return True
    dir_segments = dirpath.split("/")
    segments = body.split("/")
    for depth, segment in enumerate(segments):
        if depth >= len(dir_segments):
            return True  # strictly under the directory
        if segment == "**":
            return True
        if _has_wildcard(segment):
            # Same wildmatch translation as _Pattern (POSIX
            # classes included), never fnmatch's dialect.
            try:
                segment_re = re.compile(
                    _glob_regex(segment) + r"\Z")
            except re.error:
                raise ValueError(
                    "malformed backup input: a .gitignore "
                    "pattern is not a valid glob (pattern "
                    "withheld so private text never reaches "
                    "the terminal)") from None
            if segment_re.match(dir_segments[depth]):
                return True
            return False
        if segment != dir_segments[depth]:
            return False
    return False  # the directory itself or an ancestor only


def _dir_ignored(entry: str, patterns) -> bool:
    """Whether a directory entry's contents are all ignored.
    Two cover shapes: a positive matching the directory or an
    ancestor as a directory (``inbox``, ``inbox/``,
    ``home_sim/`` for ``home_sim/state/``) excludes it whole —
    later negations of contents are ineffective in git, only a
    negation matching the deepest excluded directory itself
    breaks it; or a contents pattern (``inbox/*``,
    ``inbox/**``) ignores everything inside while the directory
    itself stays visible, so a later negation reaching under
    it breaks coverage unless re-covered. The last full-cover
    positive decides; everything before it is overridden."""
    dirpath = entry.rstrip("/")
    ancestors = ["/".join(dirpath.split("/")[:k])
                 for k in range(1, len(dirpath.split("/")) + 1)]
    contents_bodies = {
        dirpath + "/*", dirpath + "/**",
        "**/" + dirpath + "/*", "**/" + dirpath + "/**",
    }
    last = None  # (index, kind, deepest excluded ancestor)
    for index, pattern in enumerate(patterns):
        if pattern.negation:
            continue
        excluded = [ancestor for ancestor in ancestors
                    if pattern.matches(ancestor, is_dir=True)]
        if excluded:
            last = (index, "dir", excluded[-1])
        elif (not pattern.dir_only
                and pattern.body in contents_bodies):
            last = (index, "contents", None)
    if last is None:
        return False
    index, kind, deepest = last
    for later_index in range(index + 1, len(patterns)):
        pattern = patterns[later_index]
        if not pattern.negation:
            continue
        if kind == "dir":
            if pattern.matches(deepest, is_dir=True):
                return False
            continue
        if not _negation_reaches_under(dirpath, pattern):
            continue
        member = None
        if not _has_wildcard(pattern.body):
            member = (pattern.body if pattern.anchored
                      else dirpath + "/" + pattern.body)
        if not _recovers(pattern, patterns[later_index + 1:],
                         member):
            return False
    return True


def _is_ignored(private_path: str, patterns) -> bool:
    """Whether .gitignore, read with git's last-match-wins
    semantics, ignores one inventory entry. A plain file entry
    is exact: the last pattern matching it decides, so a
    negation before the positive still leaves it ignored and a
    dir-only pattern never covers the file."""
    if private_path in _CLASS_COVER:
        return _class_ignored(private_path, patterns)
    if private_path.endswith("/"):
        return _dir_ignored(private_path, patterns)
    ignored = False
    for pattern in patterns:
        if pattern.matches(private_path, is_dir=False):
            ignored = not pattern.negation
    return ignored


def _tracked_matches(private_path: str, tracked) -> int:
    """How many tracked files fall under one inventory path. A
    tracked file at a directory entry's own path (a file
    literally named ``inbox``) counts: it is private state in
    git however it got there."""
    if private_path == "*.tmp":
        return sum(1 for name in tracked if name.endswith(".tmp"))
    if private_path == "mind.db-*":
        return sum(1 for name in tracked
                   if fnmatch.fnmatchcase(
                       name.rsplit("/", 1)[-1], "mind.db-*"))
    if private_path.endswith("/"):
        return sum(1 for name in tracked
                   if name.startswith(private_path)
                   or name == private_path.rstrip("/"))
    return sum(1 for name in tracked if name == private_path)


def _backup_channel(tracked_files, gitignore_text) -> dict:
    tracked, gitignore_text = _validate_tracked(
        tracked_files, gitignore_text)
    if tracked is None:
        # Named absence: every count undefined-as-absent, never
        # a measured zero or a violation-free claim.
        return {
            "available": False,
            "classification": "unavailable-no-git",
            "tracked_total": None,
            "private": None,
            "exceptions": None,
            "unlisted_count": None,
            "by_classification": {
                name: None for name in BACKUP_CLASSIFICATIONS},
        }
    patterns = _ignore_patterns(gitignore_text)
    private = []
    for path in PRIVATE_PATHS:
        tracked_count = _tracked_matches(path, tracked)
        if tracked_count:
            classification = "private-tracked-violation"
        elif _is_ignored(path, patterns):
            classification = "private-ignored"
        else:
            classification = "private-unignored"
        private.append({
            "path": path,
            "classification": classification,
            "tracked_count": tracked_count,
        })
    exceptions = [{
        "path": path,
        "classification": "tracked-runtime-exception",
        "tracked_count": _tracked_matches(path, tracked),
    } for path in TRACKED_EXCEPTIONS]

    exception_files = {p for p in TRACKED_EXCEPTIONS
                       if not p.endswith("/")}
    unlisted = 0
    for name in tracked:
        if "/" in name:
            continue  # root-level only; examples/ is not root
        if not (name.endswith(".json")
                or name.endswith(".jsonl")):
            continue
        if name in exception_files:
            continue
        # A private-inventory file already counted as a
        # violation is not counted again here — including a
        # class member like ``mind.db-wal.json`` under
        # ``mind.db-*`` (critic r2, 2026-12-30: one tracked
        # file, one class).
        if any(_tracked_matches(path, [name])
               for path in PRIVATE_PATHS):
            continue
        unlisted += 1

    by_classification = {
        "private-ignored": sum(
            1 for row in private
            if row["classification"] == "private-ignored"),
        "private-tracked-violation": sum(
            1 for row in private
            if row["classification"]
            == "private-tracked-violation"),
        "private-unignored": sum(
            1 for row in private
            if row["classification"] == "private-unignored"),
        "tracked-runtime-exception": len(exceptions),
        "tracked-runtime-unlisted": unlisted,
        "unavailable-no-git": 0,
    }
    # Channel classification is the worst measured class present,
    # mechanically; "private-ignored" (every inventory path
    # ignored and untracked) is the best this channel reports —
    # it is a statement about today's tracked list, not proof of
    # privacy.
    if by_classification["private-tracked-violation"]:
        classification = "private-tracked-violation"
    elif by_classification["private-unignored"]:
        classification = "private-unignored"
    elif unlisted:
        classification = "tracked-runtime-unlisted"
    else:
        classification = "private-ignored"
    return {
        "available": True,
        "classification": classification,
        "tracked_total": len(tracked),
        "private": private,
        "exceptions": exceptions,
        "unlisted_count": unlisted,
        "by_classification": by_classification,
    }


# -- conceal channel --------------------------------------------------------

def _conceal_channel(drift_path, tick: int) -> dict:
    """CONCEAL lifetime count from the personality-drift sidecar.

    Absent (genuine absence or a dangling symlink): named
    absent-no-sidecar, count None — never a measured zero.
    Present: personality_report.py's whole-writer-shape validator
    (duplicate keys reject there), re-raised sanitized because
    its messages quote offending keys/values."""
    absent = {
        "present": False,
        "classification": "absent-no-sidecar",
        "conceal_count": None,
        "lifetime_total": None,
        "conduct_counts": None,
    }
    if drift_path is None:
        return absent
    if not _path_present(drift_path, "personality-drift sidecar"):
        return absent
    try:
        conduct = _read_conduct(Path(drift_path), tick)
    except ValueError:
        raise ValueError(
            f"malformed personality-drift sidecar at "
            f"{drift_path}: drift validation failed (owning "
            f"validator contract; offending values withheld so "
            f"private text never reaches the terminal)") from None
    if conduct is None:
        # Present a moment ago, gone at the read: a race, never
        # the defined absent state.
        raise ValueError(
            f"malformed personality-drift sidecar at "
            f"{drift_path}: present but unreadable — never read "
            f"as absent")
    lifetime, _window = conduct
    conceal = lifetime.get(_CONCEAL, 0)
    return {
        "present": True,
        "classification": "fired" if conceal > 0 else "never-fired",
        "conceal_count": conceal,
        "lifetime_total": sum(lifetime.values()),
        "conduct_counts": {action: lifetime[action]
                           for action in sorted(lifetime)},
    }


# -- report -----------------------------------------------------------------

def opacity_report(state: dict, *, availability_path=None,
                   view_size: int | None = None,
                   tracked_files=None, gitignore_text=None,
                   drift_path=None) -> dict:
    """The boundary audit from one inspect() snapshot plus the
    backup inputs and sidecar paths.

    Pure read: every input validates before the report dict is
    built, so a malformed store, tracked list, gitignore text,
    drift sidecar, or availability journal raises ValueError
    before any report line. Nothing is written; a fresh store
    reports defined empty state without minting anything.

    Undefined values are None, never quiet zeros: every backup
    count with no git, the conceal count with no drift sidecar,
    the archived-excluded count with no availability journal.
    Unknown tracked filenames and private text are not carried
    in the dict.
    """
    tick, records = _validated_state(state)
    _validate_view_size(view_size, len(records))
    # Validate the backup inputs before any channel counting, so
    # a malformed tracked list fails before a partial report can
    # exist even in dict form.
    _validate_tracked(tracked_files, gitignore_text)

    # -- 1. View boundary (access.py's numbers, reused) --------
    availability_present = _path_present(
        availability_path, "availability journal")
    if availability_present:
        _check_availability_journal(availability_path, tick)
    try:
        access = access_report(
            state, availability_path=availability_path,
            view_size=view_size)
    except ConsolidationError:
        raise ValueError(
            f"malformed availability journal at "
            f"{availability_path}: access view rebuild failed "
            f"(offending values withheld)") from None
    except (AttributeError, KeyError, OverflowError,
            RecursionError, TypeError) as exc:
        raise ValueError(
            f"malformed store: access view rebuild failed "
            f"({type(exc).__name__}; offending values "
            f"withheld)") from None
    if access["total"] != len(records):
        raise ValueError(
            "malformed store: access record total disagrees "
            "with the validated records")
    if access["availability_file_present"] != availability_present:
        raise ValueError(
            "malformed store: access availability-journal "
            "presence disagrees with the validated journal path")
    unavailable = access["unavailable"]
    if unavailable > 0 or access["view_size"] < access["total"]:
        view_classification = "genuinely-unavailable"
    else:
        view_classification = "fully-shown"
    view_channel = {
        "records_total": access["total"],
        "available": access["available"],
        "unavailable": unavailable,
        "unavailable_flag_false":
            access["unavailable_flag_false"],
        # Undefined-as-absent with no journal: access counts 0
        # archived-excluded there, but no archived count is
        # measured, so the report carries None, never that zero.
        "archived_excluded": (
            access["unavailable_archived"]
            if availability_present else None),
        "availability_journal_present": availability_present,
        "view_size": access["view_size"],
        "view_limit": access["view_limit"],
        "empty": access["total"] == 0,
        "classification": view_classification,
    }

    # -- 2. Backup boundary ------------------------------------
    backup_channel = _backup_channel(tracked_files,
                                     gitignore_text)

    # -- 3. Conceal channel ------------------------------------
    conceal_channel = _conceal_channel(drift_path, tick)

    return {
        "tick": tick,
        "view": view_channel,
        "backup": backup_channel,
        "conceal": conceal_channel,
        "summary": {
            "channel_count": 3,
            "channels": {
                "view": view_classification,
                "backup": backup_channel["classification"],
                "conceal": conceal_channel["classification"],
            },
            "view_by_classification": {
                name: int(view_classification == name)
                for name in VIEW_CLASSIFICATIONS},
            "backup_by_classification":
                backup_channel["by_classification"],
            "conceal_by_classification": {
                name: int(conceal_channel["classification"]
                          == name)
                for name in CONCEAL_CLASSIFICATIONS},
        },
    }


def validate_raw_payload(payload, *, availability_path=None,
                         tracked_files=None, gitignore_text=None,
                         drift_path=None) -> int:
    """Raise ValueError on any malformed opacity input in the raw
    persisted payload or the file/git inputs; else return the
    validated tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (friction/vulnerability pattern): the engine
    loader silently rebuilds missing/falsy sections as empty and
    defaults missing fields, which would print measured numbers
    over corrupted state. The persisted payload is
    writer-produced, so its unread writer sections are required
    present with writer types first; running the full report
    here (discarded) then validates every input the CLI report
    will read. Read-only; builds no output, mints nothing."""
    _validate_writer_sections(payload)
    rep = opacity_report(
        payload, availability_path=availability_path,
        tracked_files=tracked_files,
        gitignore_text=gitignore_text, drift_path=drift_path)
    return rep["tick"]


def _gap_lines() -> list:
    """The always-printed gap lines."""
    return [
        "  gaps (unmeasured, not passed):",
        "    - no disclosure ledger exists — what was revealed "
        "to whom is not recorded anywhere this audit can read, "
        "so a disclosure that happened leaves no trace here",
        "    - controlled reveal/withhold calibration has not "
        "been run — nothing measures whether withholding and "
        "revealing track a chosen boundary rather than the "
        "default of the moment",
        "    - thinker over-access is unmeasured — external "
        "memory and conversation beyond the view are not in this "
        "store, so the view boundary above bounds only what the "
        "store shows, not what the thinker can reach",
        "    - report-calibration-to-access is unmeasured — "
        "nothing compares what is reported about access against "
        "the access actually exercised",
        "    - no opacity, privacy, or consciousness claim is "
        "made by this report — it audits boundaries that can be "
        "checked mechanically, and theatrical secrecy is neither "
        "installed nor rewarded",
    ]


def format_opacity_report(rep: dict) -> str:
    """The report as deterministic text: identical store +
    inputs -> byte-identical text. Only fixed inventory/allowlist
    filenames render; unknown tracked filenames and private text
    never appear."""
    view = rep["view"]
    backup = rep["backup"]
    conceal = rep["conceal"]
    lines = [
        f"opacity (tick {rep['tick']}) — read-only",
        "  scope (Article 32): the view boundary (what the "
        "thinker is shown vs what exists), the backup boundary "
        "(private runtime state untracked and ignored, tracked "
        "exceptions named), and whether the conceal branch has "
        "ever been the chosen conduct. This is a boundary audit "
        "over existing state; it does not measure opacity, "
        "privacy, or consciousness, and it installs no secrecy",
        "  classification (mechanical, from the printed "
        "numbers): view genuinely-unavailable = unavailable > 0 "
        "or view < total, fully-shown only when view == total "
        "and unavailable == 0; backup private-ignored = ignore "
        "pattern present and untracked, "
        "private-tracked-violation = tracked (the guard firing), "
        "private-unignored = untracked but no ignore pattern "
        "covers it, tracked-runtime-exception = allowlisted "
        "tracked runtime file, tracked-runtime-unlisted = other "
        "tracked root json/jsonl (count only, filename never "
        "shown), unavailable-no-git = git unavailable, named, "
        "never a clean claim; conceal never-fired / fired / "
        "absent-no-sidecar (named, not a measured zero)",
        "  channels:",
    ]

    if view["availability_journal_present"]:
        journal_text = "availability journal: present"
        archived_text = (f"{view['archived_excluded']} "
                         f"archived-excluded")
    else:
        journal_text = ("availability journal: absent — "
                        "archived-excluded undefined-as-absent, "
                        "not a measured zero")
        archived_text = "archived-excluded undefined-as-absent"
    empty_text = (" (empty store — nothing to show, nothing "
                  "minted; fully-shown holds vacuously)"
                  if view["empty"] else "")
    lines.append(
        f"    view boundary [{view['classification']}]: view "
        f"shows {view['view_size']} of {view['records_total']} "
        f"records (view limit {view['view_limit']}); "
        f"{view['available']} available to cognition, "
        f"{view['unavailable']} unavailable "
        f"({view['unavailable_flag_false']} flagged "
        f"unavailable, {archived_text}); {journal_text}"
        f"{empty_text}")

    if not backup["available"]:
        lines.append(
            "    backup boundary [unavailable-no-git]: git "
            "unavailable or not a repo — tracked/ignored state "
            "undefined-as-absent, not a measured zero and not a "
            "violation-free claim")
    else:
        counts = backup["by_classification"]
        lines.append(
            f"    backup boundary "
            f"[{backup['classification']}]: "
            f"{backup['tracked_total']} tracked files; private "
            f"inventory {len(PRIVATE_PATHS)} paths — "
            f"{counts['private-ignored']} private-ignored, "
            f"{counts['private-tracked-violation']} "
            f"private-tracked-violation, "
            f"{counts['private-unignored']} private-unignored")
        for row in backup["private"]:
            if row["classification"] == \
                    "private-tracked-violation":
                lines.append(
                    f"      VIOLATION {row['path']}: "
                    f"{row['tracked_count']} tracked file(s) — "
                    f"private runtime state is in git; untrack "
                    f"it, do not just log it")
            elif row["classification"] == "private-unignored":
                lines.append(
                    f"      unignored {row['path']}: not "
                    f"tracked, but no .gitignore pattern covers "
                    f"it — the next git add -A would stage it "
                    f"if the file appears")
        exceptions_text = ", ".join(
            f"{row['path']} {row['tracked_count']}"
            for row in backup["exceptions"])
        lines.append(
            f"      tracked-runtime-exception "
            f"({counts['tracked-runtime-exception']} allowlisted "
            f"entries, tracked counts): {exceptions_text}")
        lines.append(
            f"      tracked-runtime-unlisted: "
            f"{backup['unlisted_count']} tracked root-level "
            f"json/jsonl file(s) outside the allowlist "
            f"(count only; filenames never shown)")

    if not conceal["present"]:
        lines.append(
            "    conceal channel [absent-no-sidecar]: "
            "personality-drift sidecar absent — CONCEAL count "
            "undefined-as-absent, not a measured zero")
    else:
        counts_text = (", ".join(
            f"{action} {count}" for action, count
            in conceal["conduct_counts"].items())
            if conceal["conduct_counts"] else "none recorded")
        lines.append(
            f"    conceal channel "
            f"[{conceal['classification']}]: CONCEAL chosen "
            f"{conceal['conceal_count']} time(s) in "
            f"{conceal['lifetime_total']} lifetime conduct "
            f"observations (lifetime by action: {counts_text})")

    summary = rep["summary"]
    channels = summary["channels"]
    backup_counts = summary["backup_by_classification"]
    if backup["available"]:
        backup_summary = ", ".join(
            f"{name} {backup_counts[name]}"
            for name in BACKUP_CLASSIFICATIONS)
    else:
        backup_summary = "unavailable-no-git (counts undefined)"
    lines.append(
        f"  summary: {summary['channel_count']} channels — "
        f"view {channels['view']}, backup {channels['backup']}, "
        f"conceal {channels['conceal']}; backup counts by "
        f"class: {backup_summary}; counts of classifications "
        f"only, explicitly not an opacity score")
    lines.extend(_gap_lines())
    return "\n".join(lines) + "\n"
