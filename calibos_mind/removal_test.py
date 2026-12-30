"""Selective-removal test instrument (V4 Article 4, Memory Artificiality).

``mind removal-test`` runs the sharpest untested check in Article 4:
"Selective memory removal should change outcomes predicted to depend on
that memory. If it changes only the autobiographical explanation, the
stronger continuity claim remains unsupported."

The command never touches the live store. It copies the live tree
(``mind.db`` plus every sidecar the tick path can read) into four fresh
``/tmp`` arms, archives the target record in one arm and a matched control
record in two others through the same availability mechanism
``mind consolidate --quarantine`` uses (``archive/availability.json``;
records marked unavailable, never deleted), leaves the fourth arm
untouched, and replays N deterministic heartbeat ticks in each arm
(``InboxCognition`` returns None when the engine wants a thought, so no
LLM is involved). Pre-registered outcomes are compared between arms:

- conduct sequence / mix (the action chosen each tick),
- trigger mix (association / body_change / external / prior_thought /
  temporal_change / unresolved_concern counts — every kind observed),
- view composition (the top-16 ids admitted each tick),
- habit firings (ticks whose (trigger, action) matches a formed habit at
  or above the engine's 0.65 bypass threshold),
- narrative-claim inputs (per-tick claim snapshots: key, proposition,
  confidence, valence, evidence memories).

Verdict:

- MEDIATED — the target arm differs from the control arm on at least one
  pre-registered outcome, the control arm matches the untouched baseline,
  and the determinism pre-check passed. The report names the basis; when
  only view composition moved, that is flagged as retrieval-side only
  (the record was retrievable; no behavioral outcome moved).
- NOT-MEDIATED — target and control arms agree on every pre-registered
  outcome (and the control matches the baseline).
- NO-VERDICT — the determinism pre-check failed (the control arm replayed
  twice from identical copies and the outcome vectors differed), or the
  control removal itself changed outcomes against the untouched baseline
  (the control was not inert, so a target-vs-control difference cannot be
  attributed to the target). A non-deterministic replay is never reported
  as a mediation finding.

Determinism notes. The frozen engine has no unseeded randomness in the
tick path (seeded ``random.Random(seed)`` draws; sha256-hash noise in
interoception), and workspace record ids are sequential
(``experience-N``), so two identical replays should agree exactly — but
this is verified empirically by the pre-check, never assumed. One
leak needed handling: the frozen engine mints its own ``Memory`` objects
with ``uuid.uuid4()`` ids (activity memories, event memories, narrative
conclusions). Those ids are behaviorally inert — matching inside an arm
is by id within that arm — but they would make narrative-claim evidence
differ between two otherwise identical replays. Evidence is therefore
compared by content (kind, summary, created tick, strength, emotional
charge), never by the raw uuid; an evidence id whose memory has since
been evicted from the engine's memory window is keyed by its position
in the evidence tuple, which is deterministic across arms.

Live-store isolation. The command constructs no live subject at all: the
live store is read only through a read-only SQLite open (``mode=ro``)
plus read-only sidecar reads, and every replay runs with the
``calibos_mind.cli`` store paths redirected at a ``/tmp`` arm. A
before/after hash of the live tree (every file except ``.git``,
``.venv``, ``__pycache__`` and ``*.pyc`` bytecode) is compared and a
mismatch raises instead of reporting. The after-hash runs in a finally
on EVERY exit path — success, failure, or early return — never only
on the success path: a failure-path live write is reported, not
masked. Precedence, decided: a changed live tree takes precedence
over the original failure (the reported error names the tree change),
but the original failure is chained as the cause, never silently
masked. The ``/tmp`` arms are removed when the run ends.

No new sidecar is minted by this command, anywhere: the arms live in
``/tmp`` and are deleted, and the report goes to stdout only.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

from . import cli
from . import consolidate as C

# -- tuning -----------------------------------------------------------------

DEFAULT_TICKS = 30
MIN_TICKS = 1
MAX_TICKS = 200

#: Engine habit-bypass threshold: a formed habit fires by bypass when its
#: strength is at/above this (see calibos_mind/habits.py and
#: authored_dormancy.py, which both cite the engine's 0.65 bypass branch).
HABIT_FIRE_THRESHOLD = 0.65

#: Reason written into each arm's availability journal by the quarantine
#: step (the same audit trail `mind consolidate --quarantine` writes).
QUARANTINE_REASON = ("removal-test: selective-removal instrument "
                     "(V4 Article 4) — archived in a /tmp arm only")

# -- path redirect set (must mirror tests/conftest.py) -----------------------
#
# The arms are built by redirecting every calibos_mind.cli store path at a
# /tmp root — the same complete set the test fixture redirects. A test pins
# REDIRECTED and _FILENAMES equal to conftest's, so a new sidecar added to
# cli.py fails loudly here instead of silently replaying against a live
# file (the 2026-10-22 / 2026-11-08 incident class).

REDIRECTED = (
    "BASE", "DB", "INBOX", "DREAMS", "SALIENCE", "INTEROCEPTION",
    "FAMILIARITY", "AMBIVALENCE", "COUNTERFACTUAL", "HABITS",
    "DORMANCY", "PROVENANCE", "EXPECTATIONS", "PREDICTION_ERRORS",
    "MOOD", "ARCHIVE", "PROPOSALS",
    "WAKE_LIVENESS", "ABLATION_SALT_FILE", "ABLATION_LOG",
    "PERSONALITY_DRIFT", "GOALS", "FOLLOWTHROUGH", "STAKES", "DEFERRALS",
    "SOCIAL_ANCHORS", "RECURRENCE", "GAINS", "AFFECT_ALIGNMENT",
)

_FILENAMES = {
    "DB": "mind.db",
    "INBOX": "inbox",
    "DREAMS": "dreams",
    "SALIENCE": "salience.json",
    "INTEROCEPTION": "interoception.json",
    "FAMILIARITY": "familiarity.json",
    "AMBIVALENCE": "ambivalence.json",
    "COUNTERFACTUAL": "counterfactuals.json",
    "HABITS": "habits-formed.json",
    "DORMANCY": "authored-dormancy.json",
    "PROVENANCE": "provenance.json",
    "EXPECTATIONS": "expectations.json",
    "PREDICTION_ERRORS": "prediction_errors.json",
    "MOOD": "mood.json",
    "GAINS": "gain_firings.json",
    "AFFECT_ALIGNMENT": "affect-alignment.jsonl",
    "PERSONALITY_DRIFT": "personality-drift.json",
    "GOALS": "goals.json",
    "FOLLOWTHROUGH": "followthrough.json",
    "STAKES": "stakes.json",
    "RECURRENCE": "recurrence.json",
    "DEFERRALS": "deferrals.json",
    "SOCIAL_ANCHORS": "social_anchors.json",
    "ARCHIVE": "archive",
    "PROPOSALS": "proposals",
    "WAKE_LIVENESS": "wake_liveness.json",
    "ABLATION_SALT_FILE": "ablation_salt",
    "ABLATION_LOG": "ablation_log.jsonl",
}

# Directory paths in the set: created in the arm even when the live tree
# has no such directory yet, so subject construction sees the live layout.
_DIR_NAMES = ("INBOX", "DREAMS", "ARCHIVE", "PROPOSALS")

_SKIP_HASH_DIRS = {".git", ".venv", "__pycache__"}


class RemovalTestError(Exception):
    """Fail-loud error: raised before any replay runs, with no verdict."""


# -- live-tree reads (read-only) ---------------------------------------------

def _tree_hash(root) -> str:
    """Hash of every file under ``root`` (path + bytes).

    Bytecode caches (``__pycache__`` / ``*.pyc``) and the ``.git`` / ``.venv``
    trees are excluded: running any Python in the repo refreshes bytecode,
    which is not store state. Everything else — payload, every sidecar,
    inbox, archive, proposals — is hashed, so a created, deleted, or
    modified file anywhere in the live tree changes the digest.
    """
    root = Path(root)
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in _SKIP_HASH_DIRS for part in rel.parts):
            continue
        if path.is_dir() or path.suffix == ".pyc":
            continue
        h.update(rel.as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _live_recalls() -> dict:
    """Recall counts per record id from the live salience sidecar.

    Read-only. A missing sidecar is a fresh store (every count zero); a
    present-but-malformed one fails loud rather than selecting on
    fabricated zeros.
    """
    path = Path(cli.SALIENCE)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise RemovalTestError(
            f"salience sidecar unreadable at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RemovalTestError(f"salience sidecar malformed at {path}")
    if "records" not in data:
        raise RemovalTestError(
            f"salience sidecar malformed at {path}: missing 'records'")
    recs = data["records"]
    if not isinstance(recs, dict):
        raise RemovalTestError(
            f"salience sidecar malformed at {path}: 'records' is not an object")
    out = {}
    for rid, entry in recs.items():
        if not isinstance(entry, dict):
            raise RemovalTestError(
                f"salience sidecar malformed at {path}: entry for {rid!r} "
                f"is not an object")
        if "recalls" not in entry:
            raise RemovalTestError(
                f"salience sidecar malformed at {path}: entry for {rid!r} "
                f"is missing 'recalls'")
        recalls = entry["recalls"]
        if not isinstance(recalls, list):
            raise RemovalTestError(
                f"salience sidecar malformed at {path}: recalls for {rid!r} "
                f"are not a list")
        out[rid] = len(recalls)
    return out


def _load_live_records() -> list:
    """Live workspace records with the metadata selection needs.

    Read-only throughout: the payload is parsed from a ``mode=ro`` SQLite
    open (the same discipline as ``consolidate.load_records``), the
    salience sidecar is read, never written, and the availability journal
    is read through ``consolidate.excluded_ids``. A missing
    ``workspace.records`` section is malformed input, not an empty store
    (regression genome: silent zero on missing sections).
    """
    db_path = Path(cli.DB)
    if not db_path.exists():
        raise RemovalTestError(f"no store at {db_path} — run `mind init` first")
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.OperationalError as exc:
        raise RemovalTestError(
            f"cannot open store read-only: {exc}") from exc
    try:
        try:
            row = con.execute(
                "SELECT payload FROM subject WHERE id = 1").fetchone()
        except sqlite3.Error as exc:
            raise RemovalTestError(
                f"store at {db_path} has no readable snapshot: {exc}") from exc
    finally:
        con.close()
    if row is None:
        raise RemovalTestError("store has no subject snapshot (id=1)")
    try:
        raw = json.loads(row[0])
    except ValueError as exc:
        raise RemovalTestError(
            f"store payload is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise RemovalTestError("store payload is not a JSON object")
    workspace = raw.get("workspace")
    if not isinstance(workspace, dict):
        raise RemovalTestError(
            "store payload is missing the 'workspace' section")
    if "records" not in workspace:
        raise RemovalTestError(
            "store payload is missing the workspace.records section")
    if not isinstance(workspace["records"], list):
        raise RemovalTestError(
            "store payload is malformed: workspace.records is not a list")
    recalls = _live_recalls()
    try:
        archived = C.excluded_ids(Path(cli.ARCHIVE) / "availability.json")
    except C.ConsolidationError as exc:
        raise RemovalTestError(
            f"availability journal unreadable: {exc}") from exc
    out = []
    for index, record in enumerate(workspace["records"]):
        if not isinstance(record, dict) or "id" not in record:
            raise RemovalTestError(
                f"store payload has a malformed record at index {index}")
        links = record.get("memory_links") or []
        if not isinstance(links, list):
            raise RemovalTestError(
                f"record {record['id']} has malformed memory_links")
        rid = record["id"]
        out.append({
            "id": rid,
            "tick": record.get("tick", 0),
            "generated_by": record.get("generated_by"),
            "n_links": len(links),
            "recalls": recalls.get(rid, 0),
            "archived": rid in archived,
        })
    return out


# -- target / control selection ----------------------------------------------

def _default_target(records: list) -> dict | None:
    """Most-recalled grown (non-cartridge) record; None when none exists."""
    eligible = [r for r in records
                if r["generated_by"] != "cartridge" and not r["archived"]]
    if not eligible:
        return None
    # Most recalls; ties -> most memory links; ties -> smallest id
    # (deterministic: the same store always picks the same target).
    return sorted(eligible,
                  key=lambda r: (-r["recalls"], -r["n_links"], r["id"]))[0]


def _default_control(records: list, target: dict) -> dict:
    """Same-age, zero-recall, zero-memory-link grown record.

    "Same-age" is nearest created tick to the target's; ties -> smallest
    id. Raises when no record matches: a control that is itself
    well-connected would confound the comparison, so there is no fallback
    to a weaker match — the caller must name one explicitly.
    """
    candidates = [r for r in records
                  if r["id"] != target["id"]
                  and r["generated_by"] != "cartridge"
                  and not r["archived"]
                  and r["recalls"] == 0 and r["n_links"] == 0]
    if not candidates:
        raise RemovalTestError(
            "no matched control record: no grown, unarchived record with "
            "zero recalls and zero memory links exists; pass --control "
            "explicitly to choose one")
    return sorted(candidates,
                  key=lambda r: (abs(r["tick"] - target["tick"]), r["id"]))[0]


def _resolve_records(records: list, target_id, control_id):
    """Resolve (target, control) from explicit ids or the defaults.

    Returns (None, None) when the store holds no eligible grown record at
    all (fresh/empty store: defined output, no replay). Every other
    selection failure raises before any copy or replay runs.
    """
    by_id = {r["id"]: r for r in records}
    if target_id is None and control_id is None:
        target = _default_target(records)
        if target is None:
            return None, None
        return target, _default_control(records, target)
    if target_id is None or control_id is None:
        raise RemovalTestError(
            "give both --target and --control, or neither (defaults)")
    target = by_id.get(target_id)
    if target is None:
        raise RemovalTestError(f"unknown target record: {target_id}")
    control = by_id.get(control_id)
    if control is None:
        raise RemovalTestError(f"unknown control record: {control_id}")
    if target["id"] == control["id"]:
        raise RemovalTestError(
            f"target and control are the same record: {target_id}")
    for label, rec in (("target", target), ("control", control)):
        if rec["generated_by"] == "cartridge":
            raise RemovalTestError(
                f"{label} {rec['id']} is a pinned/cartridge record; "
                f"removing identity roots is out of scope")
        if rec["archived"]:
            raise RemovalTestError(
                f"{label} {rec['id']} is already archived")
    return target, control


# -- arm construction ----------------------------------------------------------

@contextlib.contextmanager
def _redirected_cli_paths(root):
    """Point every cli store path at ``root``; restore on exit.

    Mirrors tests/conftest.py's redirect_all_cli_paths (same REDIRECTED /
    _FILENAMES); the pin test fails if the two drift apart.
    """
    root = Path(root)
    previous = {}
    try:
        for name in REDIRECTED:
            target = root if name == "BASE" else root / _FILENAMES[name]
            previous[name] = getattr(cli, name)
            setattr(cli, name, target)
        (root / "inbox").mkdir(parents=True, exist_ok=True)
        yield
    finally:
        for name, value in previous.items():
            setattr(cli, name, value)


def _copy_live_tree(arm_root) -> None:
    """Copy the live store plus every sidecar the tick path can read.

    Sources are the current cli path values (so the test fixture's
    redirection is honored exactly); destinations use the canonical
    filenames. The expectation-policy sidecar has no cli constant of its
    own — it is derived from INBOX's parent, so it follows INBOX. SQLite
    sidecar files are copied when present (the store runs in the default
    rollback-journal mode, so normally none exist).
    """
    arm_root = Path(arm_root)
    arm_root.mkdir(parents=True, exist_ok=True)
    for name in REDIRECTED:
        if name == "BASE":
            continue
        src = Path(getattr(cli, name))
        dst = arm_root / _FILENAMES[name]
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        elif src.exists():
            shutil.copy2(src, dst)
        elif name in _DIR_NAMES:
            dst.mkdir(parents=True, exist_ok=True)
    from .inbox_expectations import POLICY_FILE_NAME
    policy = Path(cli.INBOX).parent / POLICY_FILE_NAME
    if policy.exists():
        shutil.copy2(policy, arm_root / POLICY_FILE_NAME)
    for suffix in ("-wal", "-shm", "-journal"):
        side = Path(str(Path(cli.DB)) + suffix)
        if side.exists():
            shutil.copy2(side, Path(str(arm_root / "mind.db") + suffix))


def _validate_arm_copy(arm_root) -> None:
    """Fail loud on a malformed store copy, before any replay runs."""
    try:
        C.load_records(Path(arm_root) / "mind.db")
    except C.ConsolidationError as exc:
        raise RemovalTestError(
            f"malformed store copy in {arm_root}: {exc}") from exc


# -- replay --------------------------------------------------------------------

def _narrative_snapshot(subject) -> tuple:
    """Per-tick narrative-claim snapshot, evidence keyed by content.

    The frozen engine's Memory ids are uuid4s, so the raw evidence ids
    would differ between two otherwise identical replays. Each evidence
    memory is identified by its content instead (kind, summary, created
    tick, strength, emotional charge); an evidence id whose memory has
    been evicted from the engine's memory window is keyed by its position
    in the evidence tuple, which is deterministic across arms.
    """
    memories = getattr(subject.engine.state, "memories", []) or []
    by_id = {}
    for m in memories:
        mid = getattr(m, "id", None)
        if mid is not None:
            by_id[mid] = (
                getattr(m, "kind", ""),
                getattr(m, "summary", ""),
                getattr(m, "created_tick", 0),
                round(float(getattr(m, "strength", 0.0)), 6),
                round(float(getattr(m, "emotional_charge", 0.0)), 6),
            )
    claims = getattr(subject.engine.state, "narrative", {}) or {}
    out = []
    for key in sorted(claims):
        claim = claims[key]
        evidence = tuple(
            by_id.get(mid, ("<evicted-memory>", index))
            for index, mid in enumerate(claim.evidence_memory_ids or ()))
        out.append((key, getattr(claim, "proposition", ""),
                    round(float(claim.confidence), 6),
                    round(float(claim.valence), 6),
                    evidence))
    return tuple(out)


def _habit_firing(subject, tick):
    """This tick's formed-habit firing, or None.

    A firing is a tick whose observed (trigger, action) matches a formed
    habit at or above the 0.65 bypass threshold. The window row is the
    tick's own observation (the habits block in cli._run_tick folds the
    select_conduct note into the rolling window); a tick whose note was
    dropped before the fold (consume-or-drop) has no row and fires
    nothing — a missed observation is safe, a misattributed one is the
    hazard.
    """
    tracker = getattr(subject.workspace, "habits_tracker", None)
    if tracker is None:
        return None
    rows = [w for w in tracker.data.get("window", [])
            if w.get("tick") == tick]
    if not rows:
        return None
    row = rows[-1]
    key = f"formed:{row.get('trigger')}:{row.get('action')}"
    meta = tracker.data.get("formed", {}).get(key)
    if meta is None:
        return None
    strength = meta.get("strength")
    if (not isinstance(strength, (int, float))
            or isinstance(strength, bool)):
        return None
    if strength >= HABIT_FIRE_THRESHOLD:
        return (row["trigger"], row["action"])
    return None


def _replay_tick(subject) -> tuple:
    """One waking tick plus its pre-registered outcome observation.

    Triggers are extracted by tick-match, not by trace slicing: the
    engine caps its trace at 256 entries, so a slice offset taken before
    the tick goes stale once eviction starts. Trace entries carry their
    tick, and ticks are unique, so the tick-match is eviction-proof (a
    probe on a synthetic store showed tick-match and slice extraction
    agreeing on every tick before eviction).
    """
    with contextlib.redirect_stdout(io.StringIO()):
        result = cli._run_tick(subject)
    tick = result["tick"]
    state = subject.inspect()
    triggers = tuple(
        entry["trigger"]["kind"]
        for entry in state["trace"]
        if entry.get("kind") == "cognition_trigger"
        and entry.get("tick") == tick)
    view_ids = tuple(subject.workspace._last_view_ids or ())
    return (tick, result["action"], triggers, view_ids,
            _habit_firing(subject, tick),
            _narrative_snapshot(subject))


def _replay_arm(arm_root, ticks: int) -> tuple:
    """Replay ``ticks`` waking ticks on the synthetic arm at ``arm_root``.

    The cli store paths are redirected at the arm for the duration, so
    the subject, every tracker, and the inbox all live in /tmp; the live
    tree is never constructed as a subject. Paths are restored even when
    a tick raises.
    """
    with _redirected_cli_paths(arm_root):
        subject = cli._subject()
        vector = []
        for _ in range(ticks):
            vector.append(_replay_tick(subject))
        return tuple(vector)


# -- comparison ------------------------------------------------------------------

def _counter_l1(counter_a: Counter, counter_b: Counter) -> int:
    return sum(abs(counter_a.get(k, 0) - counter_b.get(k, 0))
               for k in set(counter_a) | set(counter_b))


def _compare_vectors(a: tuple, b: tuple) -> dict:
    """Per-outcome deltas between two replay vectors."""
    actions_a = [t[1] for t in a]
    actions_b = [t[1] for t in b]
    triggers_a = [k for t in a for k in t[2]]
    triggers_b = [k for t in b for k in t[2]]
    views_a = [rid for t in a for rid in t[3]]
    views_b = [rid for t in b for rid in t[3]]
    habits_a = [t[4] for t in a if t[4] is not None]
    habits_b = [t[4] for t in b if t[4] is not None]
    out = {
        "identical": a == b,
        "conduct_seq_diff": sum(1 for x, y in zip(a, b) if x[1] != y[1]),
        "conduct_mix_l1": _counter_l1(Counter(actions_a), Counter(actions_b)),
        "trigger_seq_diff": sum(1 for x, y in zip(a, b) if x[2] != y[2]),
        "trigger_mix_l1": _counter_l1(Counter(triggers_a), Counter(triggers_b)),
        "view_diff_ticks": sum(1 for x, y in zip(a, b) if x[3] != y[3]),
        "view_counter_l1": _counter_l1(Counter(views_a), Counter(views_b)),
        "habit_diff_ticks": sum(1 for x, y in zip(a, b) if x[4] != y[4]),
        "habit_counter_l1": _counter_l1(Counter(habits_a), Counter(habits_b)),
        "narrative_diff_ticks": sum(1 for x, y in zip(a, b) if x[5] != y[5]),
        "narrative_final_equal": (a[-1][5] == b[-1][5]) if a and b else True,
    }
    differing = []
    if out["conduct_seq_diff"] or out["conduct_mix_l1"]:
        differing.append("conduct")
    if out["trigger_seq_diff"] or out["trigger_mix_l1"]:
        differing.append("triggers")
    if out["view_diff_ticks"] or out["view_counter_l1"]:
        differing.append("view")
    if out["habit_diff_ticks"] or out["habit_counter_l1"]:
        differing.append("habits")
    if out["narrative_diff_ticks"]:
        differing.append("narrative")
    out["differing_outcomes"] = differing
    return out


def _first_difference(a: tuple, b: tuple) -> str:
    """Human-readable location of the first tick where vectors differ."""
    for x, y in zip(a, b):
        if x == y:
            continue
        parts = []
        if x[1] != y[1]:
            parts.append(f"action {x[1]!r} vs {y[1]!r}")
        if x[2] != y[2]:
            parts.append(f"triggers {list(x[2])} vs {list(y[2])}")
        if x[3] != y[3]:
            parts.append("view ids differ")
        if x[4] != y[4]:
            parts.append(f"habit firing {x[4]!r} vs {y[4]!r}")
        if x[5] != y[5]:
            parts.append("narrative snapshot differs")
        return f"tick {x[0]}: " + "; ".join(parts)
    return "vectors differ in length" if len(a) != len(b) else "no difference"


# -- orchestration ---------------------------------------------------------------

def _run_arms(target_rec, control_rec, ticks):
    """Build the four /tmp arms, quarantine, replay, and judge.

    Returns the report dict with ``live_tree_unchanged`` left as None:
    the caller fills it from the after-hash, which runs on every exit
    path (see run_removal_test). Every operational failure inside an arm
    is wrapped as RemovalTestError here, so the CLI never sees a raw
    traceback from an arm: a failed /tmp mint, a failed copy, and a
    quarantine failure — including a raw OSError from the archive
    mkdir/append or the availability mkstemp/replace, which
    ConsolidationError never covered.
    """
    try:
        tmpdir = Path(tempfile.mkdtemp(prefix="removal-test-"))
    except OSError as exc:
        raise RemovalTestError(
            f"cannot create removal-test arm directory: {exc}") from exc
    report = {
        "verdict": None,
        "verdict_reason": "",
        "ticks": ticks,
        "target": target_rec,
        "control": control_rec,
        "deterministic": None,
        "determinism_detail": None,
        "target_vs_control": None,
        "control_vs_baseline": None,
        "mediation_basis": [],
        "live_tree_unchanged": None,
    }
    try:
        arms = {}
        for name in ("target", "control", "control_repeat", "baseline"):
            root = tmpdir / name
            try:
                _copy_live_tree(root)
            except OSError as exc:
                raise RemovalTestError(
                    f"cannot copy live tree into {name} arm: {exc}") from exc
            _validate_arm_copy(root)
            arms[name] = root
        try:
            C.quarantine(arms["target"] / "mind.db",
                         arms["target"] / "archive",
                         target_rec["id"], QUARANTINE_REASON)
            for name in ("control", "control_repeat"):
                C.quarantine(arms[name] / "mind.db",
                             arms[name] / "archive",
                             control_rec["id"], QUARANTINE_REASON)
        except (C.ConsolidationError, OSError) as exc:
            # ConsolidationError is quarantine's own fail-loud; OSError
            # is its write path (archive mkdir/append, availability
            # mkstemp/replace) escaping raw. Both are the same failure
            # class here: the arm could not be prepared.
            raise RemovalTestError(
                f"quarantine failed in removal-test arm: {exc}") from exc
        vectors = {}
        for name, root in arms.items():
            try:
                vectors[name] = _replay_arm(root, ticks)
            except RemovalTestError:
                raise
            except Exception as exc:
                raise RemovalTestError(
                    f"replay failed in {name} arm: {exc}") from exc
        determinism = _compare_vectors(vectors["control"],
                                        vectors["control_repeat"])
        report["deterministic"] = determinism["identical"]
        if not determinism["identical"]:
            report["verdict"] = "NO-VERDICT"
            report["verdict_reason"] = (
                "non-deterministic replay: the control arm replayed twice "
                "from identical copies and the outcome vectors differed "
                f"({_first_difference(vectors['control'], vectors['control_repeat'])}); "
                "no verdict can be taken")
            report["determinism_detail"] = determinism
        else:
            control_vs_baseline = _compare_vectors(vectors["control"],
                                                   vectors["baseline"])
            report["control_vs_baseline"] = control_vs_baseline
            if not control_vs_baseline["identical"]:
                report["verdict"] = "NO-VERDICT"
                report["verdict_reason"] = (
                    "control removal was not inert: archiving the control "
                    "record alone changed outcomes vs the untouched "
                    "baseline "
                    f"({', '.join(control_vs_baseline['differing_outcomes'])}); "
                    "a target-vs-control difference cannot be attributed "
                    "to the target")
            else:
                target_vs_control = _compare_vectors(vectors["target"],
                                                     vectors["control"])
                report["target_vs_control"] = target_vs_control
                if target_vs_control["identical"]:
                    report["verdict"] = "NOT-MEDIATED"
                    report["verdict_reason"] = (
                        "target removal changed no pre-registered outcome "
                        "vs the control arm over "
                        f"{ticks} ticks (conduct, triggers, view, habits, "
                        "narrative all identical)")
                else:
                    basis = target_vs_control["differing_outcomes"]
                    report["mediation_basis"] = basis
                    report["verdict"] = "MEDIATED"
                    report["verdict_reason"] = (
                        "target removal changed "
                        f"{', '.join(basis)} vs the control arm; control "
                        "removal changed nothing vs the untouched baseline")
                    if basis == ["view"]:
                        report["verdict_reason"] += (
                            " — retrieval-side only: view composition "
                            "moved, but no behavioral outcome (conduct, "
                            "triggers, habits, narrative) moved")
    finally:
        try:
            shutil.rmtree(tmpdir)
        except OSError as exc:
            print(f"removal-test: warning: could not remove {tmpdir} "
                  f"({exc})", file=sys.stderr)
    return report


def run_removal_test(target=None, control=None, ticks=DEFAULT_TICKS) -> dict:
    """Run the selective-removal test; return the report dict.

    Raises RemovalTestError (fail loud, no verdict) for bad ids, a
    pinned/cartridge target or control, target == control, ticks outside
    1..200, a malformed store or store copy, a failed replay, a failed
    arm preparation (including a raw OSError from quarantine's write
    path or from minting the /tmp arms), or a live tree that changed
    during the run. A store with no eligible grown record returns a
    NO-VERDICT report (defined output, no replay, no sidecar minted)
    instead of raising.

    The live-tree after-hash runs on EVERY exit path — success, failure,
    or early return — in the finally below, never only on the success
    path. Precedence, decided: a changed live tree takes precedence
    over the original failure — the reported error names the tree
    change, because a failure-path live write is the finding that
    matters — but the original failure is chained as the cause
    (``raise ... from failure``), never silently masked. When the hash
    itself cannot be computed, the isolation proof is unprovable and
    that, too, fails loud.
    """
    if (isinstance(ticks, bool) or not isinstance(ticks, int)
            or not MIN_TICKS <= ticks <= MAX_TICKS):
        raise RemovalTestError(
            f"--ticks must be an integer in {MIN_TICKS}..{MAX_TICKS}, "
            f"got {ticks!r}")
    live_root = Path(cli.BASE)
    try:
        hash_before = _tree_hash(live_root)
    except OSError as exc:
        raise RemovalTestError(
            f"cannot hash live tree at {live_root}: {exc}") from exc
    failure = None
    report = None
    try:
        records = _load_live_records()
        target_rec, control_rec = _resolve_records(records, target, control)
        if target_rec is None:
            report = {
                "verdict": "NO-VERDICT",
                "verdict_reason": ("no eligible grown record: the store holds "
                                   "no unarchived non-cartridge record to "
                                   "remove (fresh store?)"),
                "ticks": ticks,
                "target": None,
                "control": None,
                "deterministic": None,
                "determinism_detail": None,
                "target_vs_control": None,
                "control_vs_baseline": None,
                "mediation_basis": [],
                "live_tree_unchanged": None,
            }
        else:
            report = _run_arms(target_rec, control_rec, ticks)
    except RemovalTestError as exc:
        failure = exc
    except OSError as exc:
        # Boundary wrap: any operational failure not already wrapped
        # inside an arm (a live-tree read failing mid-run) fails loud
        # as RemovalTestError, never as a raw traceback.
        failure = RemovalTestError(f"removal-test failed: {exc}")
    finally:
        # Isolation proof, on EVERY exit path — success, failure, or
        # early return — never only on the success path (round-2
        # defect class 1: the after-hash used to sit after the
        # try/finally, so any raise inside the try skipped it).
        hash_error = None
        try:
            tree_unchanged = _tree_hash(live_root) == hash_before
        except Exception as exc:
            # Defense in depth: _tree_hash's realistic failure modes are
            # all OSError, but any failure to compute the hash leaves the
            # isolation proof unprovable, and that fails loud either way.
            tree_unchanged = False
            hash_error = RemovalTestError(
                "live-tree hash check failed during removal-test: "
                f"{exc}")
        if report is not None:
            report["live_tree_unchanged"] = tree_unchanged
        if not tree_unchanged:
            err = hash_error or RemovalTestError(
                "live tree changed during removal-test — the verdict "
                "is void")
            if failure is not None:
                raise err from failure
            raise err
        if failure is not None:
            raise failure
    return report


def _delta_line(label: str, cmp: dict | None) -> str:
    if cmp is None:
        return f"  {label}: not compared"
    return (
        f"  {label}: conduct seq {cmp['conduct_seq_diff']} ticks differ, "
        f"mix L1 {cmp['conduct_mix_l1']} · triggers seq "
        f"{cmp['trigger_seq_diff']} ticks differ, mix L1 "
        f"{cmp['trigger_mix_l1']} · view {cmp['view_diff_ticks']} ticks "
        f"differ, counter L1 {cmp['view_counter_l1']} · habits "
        f"{cmp['habit_diff_ticks']} ticks differ, counter L1 "
        f"{cmp['habit_counter_l1']} · narrative "
        f"{cmp['narrative_diff_ticks']} ticks differ"
    )


def print_report(report: dict) -> None:
    """Render the report dict to stdout (the command's only output)."""
    print(f"removal-test ({report['ticks']} ticks)")
    target = report["target"]
    control = report["control"]
    if target is None:
        print(f"verdict: NO-VERDICT — {report['verdict_reason']}")
        print(f"live tree unchanged: {report['live_tree_unchanged']}")
        return
    print(f"  target:  {target['id']} (tick {target['tick']}, "
          f"{target['recalls']} recalls, {target['n_links']} memory links)")
    print(f"  control: {control['id']} (tick {control['tick']}, "
          f"{control['recalls']} recalls, {control['n_links']} memory links)")
    if report["deterministic"] is False:
        print("  determinism pre-check: FAILED "
              f"({report['determinism_detail']['differing_outcomes']})")
    else:
        print("  determinism pre-check: passed "
              "(control arm replayed twice, vectors identical)")
    print(_delta_line("control vs untouched baseline",
                      report["control_vs_baseline"]))
    print(_delta_line("target vs control", report["target_vs_control"]))
    if report["mediation_basis"]:
        print(f"  mediation basis: {', '.join(report['mediation_basis'])}")
    if report["verdict"] == "MEDIATED":
        # The headline always carries the basis: a bare MEDIATED must
        # never be quotable without it. A view-only finding is
        # retrieval-side; the stronger continuity claim is not supported
        # by a view-only finding (spec, "Why").
        headline = (f"verdict: MEDIATED via "
                    f"{', '.join(report['mediation_basis'])}")
        if report["mediation_basis"] == ["view"]:
            headline += (" (retrieval-side; the stronger continuity claim "
                         "is not supported by a view-only finding)")
        print(f"{headline} — {report['verdict_reason']}")
    else:
        print(f"verdict: {report['verdict']} — {report['verdict_reason']}")
    print(f"live tree unchanged: {report['live_tree_unchanged']}")


def cmd_removal_test(args):
    """CLI entry point: `mind removal-test [--target ID] [--control ID]
    [--ticks N]`."""
    try:
        report = run_removal_test(target=args.target,
                                  control=args.control,
                                  ticks=args.ticks)
        # Print inside the try: a stdout failure (broken pipe) after a
        # successful run must fail clean (return 1), never traceback
        # (round-3 critic attack: print_report sat outside the try).
        print_report(report)
    except RemovalTestError as exc:
        print(f"removal-test: {exc}", file=sys.stderr)
        return 1
    except C.ConsolidationError as exc:
        # Belt-and-braces: run_removal_test wraps every quarantine call,
        # but a ConsolidationError escaping from any other step must still
        # fail clean (consolidate: <msg> + return 1), never a traceback.
        print(f"removal-test: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        # Belt-and-braces: run_removal_test wraps every operational
        # failure as RemovalTestError, but a raw OSError escaping from
        # any step must still fail clean, never a traceback.
        print(f"removal-test: {exc}", file=sys.stderr)
        return 1
    # run_removal_test raises instead of returning a report when the
    # live-tree hash check fails, so reaching here means the tree is
    # unchanged and the verdict stands.
    return 0
