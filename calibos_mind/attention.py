"""Attention intervention report instrument (V4 Article 12).

``mind attention`` runs the clause Article 12 adds — "Intervention on
an attention-related representation should affect the function
attributed to it" — as a repeatable instrument instead of an ad-hoc
hand-built A/B. Two parts:

1. Contention summary — view limit, pinned count, ranked room, records
   shown as a share of the live store, live near-miss streak count /
   max streak / count at or above the +0.5 boost threshold, per-gain
   would-be counts (state-congruent near-miss boosted, mood-residue
   would-be boosted), and current weariness (the deferrals figure).
2. Per-gain intervention replay — for each of the four bottom-up gains
   (familiarity boost, self-relevance gain, state-congruent gain,
   mood-residue gain), replay view construction on a copy of the live
   store under ``/tmp`` with that gain disabled, and report the records
   whose view rank changes (record id, rank before, rank after, gain
   name). Rank is the 1-based position in the view; a record admitted
   in one view and not the other reports ``None`` on the side where it
   is absent ("not in view"), never a silent omission.

Disable seams (one per gain — a gain with no clean seam would be
reported "not replayable" with the reason, never faked and never
silently skipped; all four gains below do have a seam):

- familiarity: the streaks live in the ``familiarity.json`` sidecar, so
  the arm copy's streaks are zeroed before the subject is constructed
  — the same disable the 2026-12-10 hand check used (zeroing the live
  streaks moved experience-2929 from view rank 11 to rank 15).
- self-relevance: the gain is the pure function ``self_boost_for``,
  imported by name into ``calibos_mind.workspace`` and resolved from
  the module globals at view time, so the replay patches that binding
  to a zero function for the duration of the arm's view build and
  restores it in a ``finally``. There is no provider seam: setting
  ``display_name`` to None disables only the name-mention signal, not
  the identity-concept or own-event-prefix signals. The synthetic
  sole-cause test pins the seam: if view construction ever stops
  resolving the gain through that binding, the test goes red instead
  of the replay silently reporting no effect.
- state-congruence: the ``felt_levels_provider`` override — a None
  provider is the gain's documented defined zero-gain case
  (statecongruence.py), so the arm workspace's provider is replaced
  with one returning None for the view build and restored after.
- mood-residue: the ``mood_provider`` override — same discipline; a
  None provider reads as no mood state, the gain's documented
  defined zero-gain case (mood.py).

Live-store isolation (the removal_test.py precedent, reused here):
the command constructs no live subject at all. The live store is read
only through a read-only SQLite open (``mode=ro``) plus read-only
sidecar reads, the baseline and disabled views are built on five
fresh ``/tmp`` arms, and a before/after hash of the live tree (every
file except ``.git``, ``.venv``, ``__pycache__`` and ``*.pyc``) is
compared — on EVERY exit path, never only on success — and a mismatch
raises instead of reporting. The arms are removed when the run ends.
No new sidecar is minted by this command, anywhere: the arms live in
``/tmp`` and are deleted, and the report goes to stdout only.

Read-only w.r.t. the live store is scoped the way the genome requires:
payload *content* byte-identical (payload hash, not file md5 — CLI
construction rewrites file bytes per the genome item), every live
sidecar byte-identical, no file created or modified under the live
tree; all replay work under ``/tmp``. No ``.tmp`` shadow is left
anywhere the backup could stage (the arm's familiarity zeroing is a
plain write_text into the /tmp arm, and the arm directory is removed
in a finally).
"""
from __future__ import annotations

import contextlib
import json
import math
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

from . import cli
from . import consolidate as C
from . import removal_test as RT
from .familiarity import FAMILIARITY_BOOST, FAMILIARITY_THRESHOLD
from .mood import mood_report
from .statecongruence import state_congruent_boost_for
from .workspace import MAX_PINNED, VIEW_LIMIT


class AttentionError(ValueError):
    """Clean, reportable failure (bad store, failed replay, live tree
    changed). A ValueError subclass: a malformed store must raise
    before any report line, never a quiet zero (regression genome:
    silent zero on missing sections)."""


# -- disable seams (one per gain) ---------------------------------------------

def _zero_familiarity_streaks(arm_root) -> None:
    """Zero the arm copy's familiarity streaks (familiarity disable).

    The streaks live in the ``familiarity.json`` sidecar, so the arm's
    copy is rewritten with empty streaks BEFORE the subject is
    constructed (the tracker loads at construction). Absent sidecar:
    nothing to zero — the gain is already exactly 0. Only the
    ``streaks`` key is ever written, matching FamiliarityTracker.save().
    """
    path = Path(arm_root) / "familiarity.json"
    if path.exists():
        path.write_text(json.dumps({"streaks": {}}, ensure_ascii=False,
                                   indent=1),
                        encoding="utf-8")


def _noop_prepare(_arm_root) -> None:
    """No pre-construction step: this gain disables at view time."""


@contextlib.contextmanager
def _no_disable(_ws):
    """No-op disable (familiarity: the prepare step already disabled)."""
    yield


@contextlib.contextmanager
def _disable_self_gain(_ws):
    """Disable the self-relevance gain by patching the workspace module's
    ``self_boost_for`` binding to a zero function for the view build.

    ``workspace.view()`` resolves ``self_boost_for`` from the workspace
    module globals at call time, so replacing that binding disables
    exactly the gain and nothing else; the original is restored in the
    ``finally``. There is no provider seam (display_name=None disables
    only the name-mention signal), so this patch IS the seam — and the
    synthetic sole-cause test pins it: if view construction ever stops
    resolving the gain through this binding, the test goes red instead
    of the replay silently reporting no effect.
    """
    from . import workspace as _ws_mod
    original = _ws_mod.self_boost_for
    _ws_mod.self_boost_for = lambda record, name: 0.0
    try:
        yield
    finally:
        _ws_mod.self_boost_for = original


@contextlib.contextmanager
def _disable_state_congruence(ws):
    """Disable the state-congruent gain: felt_levels_provider -> None.

    A None provider is the gain's documented defined zero-gain case
    (statecongruence.py: felt_levels None yields exactly 0.0). The
    override is set on the arm workspace instance after construction
    and restored in the ``finally``; no transaction intervenes between
    the override and the view build, so ``_restore`` cannot re-attach
    the live provider underneath it (the _set_mood precedent in
    tests/test_mood.py).
    """
    original = ws.felt_levels_provider
    ws.felt_levels_provider = lambda: None
    try:
        yield
    finally:
        ws.felt_levels_provider = original


@contextlib.contextmanager
def _disable_mood(ws):
    """Disable the mood-residue gain: mood_provider -> None.

    A None provider reads as no mood state, the gain's documented
    defined zero-gain case (mood.py: residues None yields exactly 0.0).
    Same override/restore discipline as the state-congruence disable.
    """
    original = ws.mood_provider
    ws.mood_provider = lambda: None
    try:
        yield
    finally:
        ws.mood_provider = original


class _Gain(NamedTuple):
    key: str
    label: str
    # prepare(arm_root): pre-construction disable step (familiarity
    # zeroes the arm's streak sidecar; the other gains need none).
    prepare: object
    # disable(ws): context manager disabling the gain for one view
    # build, restoring after (no-op for familiarity: prepare did it).
    disable: object


_GAINS: tuple[_Gain, ...] = (
    _Gain("familiarity", "familiarity boost",
          _zero_familiarity_streaks, _no_disable),
    _Gain("self", "self-relevance gain",
          _noop_prepare, _disable_self_gain),
    _Gain("state_congruent", "state-congruent gain",
          _noop_prepare, _disable_state_congruence),
    _Gain("mood_residue", "mood-residue gain",
          _noop_prepare, _disable_mood),
)


# -- live reads (read-only) ------------------------------------------------------

def _load_live_payload() -> dict:
    """Live store payload, read-only: records, tick, needs, commitments,
    expectations.

    Read through a ``mode=ro`` SQLite open (the same discipline as
    ``consolidate.load_records``). A missing ``workspace``/``records``
    section is malformed input, not an empty store (regression genome:
    silent zero on missing sections) — it raises AttentionError, a
    ValueError, before any report line. A genuinely empty records list
    still reads as zero records, honestly.
    """
    db_path = Path(cli.DB)
    if not db_path.exists():
        raise AttentionError(
            f"no store at {db_path} — run `mind init` first")
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.OperationalError as exc:
        raise AttentionError(
            f"cannot open store read-only: {exc}") from exc
    try:
        try:
            row = con.execute(
                "SELECT payload FROM subject WHERE id = 1").fetchone()
        except sqlite3.Error as exc:
            raise AttentionError(
                f"store at {db_path} has no readable snapshot: {exc}"
            ) from exc
    finally:
        con.close()
    if row is None:
        raise AttentionError("store has no subject snapshot (id=1)")
    try:
        raw = json.loads(row[0])
    except ValueError as exc:
        raise AttentionError(
            f"store payload is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise AttentionError("store payload is not a JSON object")
    if "workspace" not in raw:
        raise AttentionError(
            "store payload is missing the 'workspace' section")
    workspace = raw["workspace"]
    if not isinstance(workspace, dict):
        raise AttentionError(
            "store payload 'workspace' section is not an object")
    if "records" not in workspace:
        raise AttentionError(
            "store payload is missing the workspace.records section")
    records = workspace["records"]
    if not isinstance(records, list):
        raise AttentionError(
            "store payload workspace.records is not a list")
    engine = raw.get("engine")
    engine = engine if isinstance(engine, dict) else {}
    continuity = raw.get("continuity")
    continuity = continuity if isinstance(continuity, dict) else {}
    tick = engine.get("tick", 0)
    if not isinstance(tick, int) or isinstance(tick, bool):
        tick = 0
    needs = engine.get("needs")
    needs = needs if isinstance(needs, dict) else {}
    commitments = continuity.get("commitments")
    commitments = commitments if isinstance(commitments, dict) else {}
    expectations = continuity.get("expectations")
    expectations = expectations if isinstance(expectations, dict) else {}
    return {
        "records": records,
        "tick": tick,
        "needs": needs,
        "commitments": commitments,
        "expectations": expectations,
    }


def _live_streaks() -> dict:
    """The live familiarity streaks, read-only.

    Mirrors FamiliarityTracker.__init__'s load discipline exactly: a
    missing sidecar is the defined empty state, and a malformed one
    reads as no streaks — the tracker itself swallows load errors, so
    the view ranks on empty streaks too, and the report reports what
    the view sees, never a guessed streak. Numeric streak values are
    counted the way the gain counts them: FamiliarityTracker.boost_for
    fires on ``>= 3`` with no type check, so a float streak of 3.0
    mints a boost in the view and must be counted here too — the
    summary may never deny a boost the replay proves is live.
    Non-numeric values are dropped (fail closed: a corrupt value
    can never mint a boost in the report). NaN is dropped too: the
    tracker only ever produces non-negative ints, and NaN >= 3 is
    False, so the view can never act on it — reporting it as a max
    would claim a streak the view cannot see. inf is kept: inf >= 3
    fires the boost in the view, so the summary must count it.
    """
    path = Path(cli.FAMILIARITY)
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    streaks = loaded.get("streaks")
    if not isinstance(streaks, dict):
        return {}
    return {k: v for k, v in streaks.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
            and not math.isnan(v)}


def _live_weariness(payload: dict) -> float:
    """Current weariness, computed exactly as cli._deferral_weariness
    computes it — body + open load + social saturation, one number —
    but from the read-only payload instead of a live subject, so the
    report never constructs one: needs and tick from the engine
    section, open commitments / pending expectations from continuity,
    inbox depth from a directory glob, social load from the payload
    record dicts (social_contact_count reads dicts and objects the
    same). Pure read, no writes, no clock, no RNG.
    """
    from .deferrals import social_load, weariness
    commitments = payload["commitments"]
    expectations = payload["expectations"]
    open_comms = sum(
        1 for c in commitments.values()
        if isinstance(c, dict) and c.get("status") in {"open", "overdue"})
    open_exps = sum(
        1 for e in expectations.values()
        if isinstance(e, dict) and e.get("status") == "pending")
    inbox = Path(cli.INBOX)
    inbox_n = (len(list(inbox.glob("prompt-*.json")))
               if inbox.exists() else 0)
    social = social_load(payload["records"], payload["tick"])
    return weariness(payload["needs"], open_comms, open_exps, inbox_n,
                     social=social)


# -- arm view construction -------------------------------------------------------

def _build_arm_view(arm_root, gain) -> dict:
    """Build one view on the /tmp arm at ``arm_root``.

    ``gain`` is a _Gain to disable, or None for the untouched baseline.
    The cli store paths are redirected at the arm for the duration, so
    the subject, every tracker, and the inbox all live in /tmp; the
    live tree is never constructed as a subject. Paths are restored
    even when a tick raises. Returns the view capture: ordered view
    ids, near-miss ids, the provider values the view ranked on, the
    arm's records, and the pinned count (computed exactly as view()
    computes it, from the same eligible set).
    """
    with RT._redirected_cli_paths(arm_root):
        if gain is not None:
            gain.prepare(arm_root)
        subject = cli._subject()
        ws = subject.workspace
        disable = gain.disable if gain is not None else _no_disable
        with disable(ws):
            view = ws.view()
        view_ids = tuple(getattr(view, "record_ids", None)
                         or ws._last_view_ids)
        records = list(ws.records)
        archived = (C.excluded_ids(ws.availability_path)
                    if ws.availability_path else frozenset())
        eligible = [r for r in records
                    if r.available_to_cognition and r.id not in archived]
        pinned = [r for r in eligible
                  if r.generated_by == "cartridge"][:MAX_PINNED]
        return {
            "view_ids": view_ids,
            "near_miss_ids": tuple(ws._last_near_miss_ids),
            "felt_levels": ws._last_view_felt_levels,
            "mood_residues": ws._last_view_mood_residues,
            "mood_fast": ws._last_view_mood_fast,
            "records": records,
            "pinned_count": len(pinned),
            # Ids the view can admit (available to cognition and not
            # archived). Ids the view can rank on are the admissible
            # ids minus the pinned ids: view() excludes pinned records
            # from `rest` before ranking, so boost_for is never called
            # for them and a streak on a pinned record can never mint
            # a boost. The streak summary is filtered to the rankable
            # set in _run_arms so it agrees with what the replay
            # proves is live: a streak on a missing, archived, or
            # pinned record claims a boost the view can never fire.
            "eligible_ids": frozenset(r.id for r in eligible),
            "rankable_ids": frozenset(
                r.id for r in eligible
                if r.id not in {p.id for p in pinned}),
        }


def _rank_changes(baseline_ids, disabled_ids, gain_label) -> list:
    """Records whose view rank changes between the baseline view and
    the gain-disabled replay. Rank is the 1-based view position; a
    record admitted in one view and not the other reports ``None`` on
    the side where it is absent ("not in view"), never a silent
    omission. Deterministic order: baseline view order first, then
    records appearing only in the disabled view, in disabled-view
    order.
    """
    before = {rid: i + 1 for i, rid in enumerate(baseline_ids)}
    after = {rid: i + 1 for i, rid in enumerate(disabled_ids)}
    changes = []
    seen = set()
    for rid in list(baseline_ids) + [r for r in disabled_ids
                                     if r not in before]:
        if rid in seen:
            continue
        seen.add(rid)
        b, a = before.get(rid), after.get(rid)
        if b != a:
            changes.append({"id": rid, "rank_before": b,
                            "rank_after": a, "gain": gain_label})
    return changes


# -- orchestration ---------------------------------------------------------------

def _run_arms(payload, streaks, weariness_value) -> dict:
    """Build the five /tmp arms (baseline + one per gain), build one
    view in each, and assemble the report dict (with
    ``live_tree_unchanged`` left as None: the caller fills it from the
    after-hash, which runs on every exit path). Every operational
    failure inside an arm is wrapped as AttentionError here, so the CLI
    never sees a raw traceback from an arm.
    """
    try:
        tmpdir = Path(tempfile.mkdtemp(prefix="attention-"))
    except OSError as exc:
        raise AttentionError(
            f"cannot create attention arm directory: {exc}") from exc
    try:
        arms = {}
        for name in ("baseline",) + tuple(g.key for g in _GAINS):
            root = tmpdir / name
            try:
                RT._copy_live_tree(root)
            except OSError as exc:
                raise AttentionError(
                    f"cannot copy live tree into {name} arm: {exc}"
                ) from exc
            try:
                C.load_records(root / "mind.db")
            except C.ConsolidationError as exc:
                raise AttentionError(
                    f"malformed store copy in {root}: {exc}") from exc
            arms[name] = root
        try:
            baseline = _build_arm_view(arms["baseline"], None)
        except AttentionError:
            raise
        except Exception as exc:
            raise AttentionError(
                f"replay failed in baseline arm: {exc}") from exc
        view_ids = baseline["view_ids"]
        n_records = len(payload["records"])
        pinned = baseline["pinned_count"]
        # State-congruent near-miss boosted: near-miss ids receiving
        # the state-congruent gain in the baseline view, probed through
        # the gain function itself on the felt levels the view ranked
        # on — the gain is never reimplemented here.
        by_id = {r.id: r for r in baseline["records"]}
        felt = baseline["felt_levels"]
        sc_boosted = [rid for rid in baseline["near_miss_ids"]
                      if rid in by_id
                      and state_congruent_boost_for(by_id[rid], felt) > 0]
        # Mood-residue would-be boosted: the mood report's own latent
        # reach, computed on the residues/fast deviations the baseline
        # view ranked on.
        mood_rep = mood_report(baseline["mood_residues"],
                               baseline["mood_fast"],
                               baseline["records"], view_ids=view_ids)
        # Streaks the view can act on: only streaks attached to records
        # the baseline view can rank on (present in the store, available
        # to cognition, not archived, not pinned). A streak for a missing
        # id, an archived record, or a pinned record can never mint a
        # boost — the replay proves it with no rank changes — so the
        # summary must not count it. The filter uses the baseline arm's
        # rankable set, computed exactly as workspace.view() computes
        # it, never a re-read of the sidecar. inf stays: it fires the
        # boost; NaN and bools were already dropped in _live_streaks.
        streaks = {k: v for k, v in streaks.items()
                   if k in baseline["rankable_ids"]}
        streak_values = list(streaks.values())
        replays = {}
        for gain in _GAINS:
            try:
                capture = _build_arm_view(arms[gain.key], gain)
            except AttentionError:
                raise
            except Exception as exc:
                raise AttentionError(
                    f"replay failed in {gain.key} arm: {exc}") from exc
            replays[gain.key] = {
                "label": gain.label,
                "replayable": True,
                "reason": None,
                "changes": _rank_changes(view_ids, capture["view_ids"],
                                         gain.label),
            }
        return {
            "tick": payload["tick"],
            "view_limit": VIEW_LIMIT,
            "pinned": pinned,
            "ranked_room": VIEW_LIMIT - pinned,
            "view_size": len(view_ids),
            "n_records": n_records,
            "share": (len(view_ids) / n_records) if n_records else None,
            "streaks": {
                "count": len(streaks),
                "max": max(streak_values) if streak_values else None,
                "at_threshold": sum(
                    1 for v in streak_values
                    if v >= FAMILIARITY_THRESHOLD),
                "threshold": FAMILIARITY_THRESHOLD,
                "boost": FAMILIARITY_BOOST,
            },
            "would_be": {
                "state_congruent_near_miss_boosted": sc_boosted,
                "mood_residue_would_be_boosted": [
                    e["id"] for e in mood_rep["would_be_boosted"]],
            },
            "weariness": weariness_value,
            "baseline_view": list(view_ids),
            "replays": replays,
            "live_tree_unchanged": None,
        }
    finally:
        try:
            shutil.rmtree(tmpdir)
        except OSError as exc:
            print(f"attention: warning: could not remove {tmpdir} "
                  f"({exc})", file=sys.stderr)


def run_attention() -> dict:
    """Run the attention intervention report; return the report dict.

    Raises AttentionError (fail loud, no report) for a missing store,
    a malformed payload or store copy, a failed replay, or a live tree
    that changed during the run. A fresh store returns the defined
    output (contention summary at defaults, no rank changes, no "not
    replayable" unless genuinely so) instead of raising, and mints no
    sidecar.

    The live-tree after-hash runs on EVERY exit path — success,
    failure, or early return — in the finally below, never only on
    the success path (the removal_test.py precedent). Precedence,
    decided: a changed live tree takes precedence over the original
    failure — the reported error names the tree change, because a
    failure-path live write is the finding that matters — but the
    original failure is chained as the cause, never silently masked.
    When the hash itself cannot be computed, the isolation proof is
    unprovable and that, too, fails loud.
    """
    live_root = Path(cli.BASE)
    try:
        hash_before = RT._tree_hash(live_root)
    except OSError as exc:
        raise AttentionError(
            f"cannot hash live tree at {live_root}: {exc}") from exc
    failure = None
    report = None
    try:
        payload = _load_live_payload()
        streaks = _live_streaks()
        weariness_value = _live_weariness(payload)
        report = _run_arms(payload, streaks, weariness_value)
    except AttentionError as exc:
        failure = exc
    except OSError as exc:
        # Boundary wrap: any operational failure not already wrapped
        # inside an arm (a live-tree read failing mid-run) fails loud
        # as AttentionError, never as a raw traceback.
        failure = AttentionError(f"attention failed: {exc}")
    finally:
        # Isolation proof, on EVERY exit path — success, failure, or
        # early return — never only on the success path.
        hash_error = None
        try:
            tree_unchanged = RT._tree_hash(live_root) == hash_before
        except Exception as exc:
            # Defense in depth: _tree_hash's realistic failure modes are
            # all OSError, but any failure to compute the hash leaves the
            # isolation proof unprovable, and that fails loud either way.
            tree_unchanged = False
            hash_error = AttentionError(
                "live-tree hash check failed during attention: "
                f"{exc}")
        if report is not None:
            report["live_tree_unchanged"] = tree_unchanged
        if not tree_unchanged:
            err = hash_error or AttentionError(
                "live tree changed during attention — the report "
                "is void")
            if failure is not None:
                raise err from failure
            raise err
        if failure is not None:
            raise failure
    return report


def format_attention_report(rep: dict) -> str:
    """Render a report dict as deterministic text.

    Deterministic: identical dicts give byte-identical text. Empty
    states are explicit lines, never quiet zeros: no streaks, no
    residue above threshold, no boosted records, no rank changes, an
    empty store. A rank of None renders "not in view" on that side.
    """
    lines = [f"attention — read-only (tick {rep['tick']})"]
    share = rep["share"]
    share_text = (f"{share * 100:.1f}%"
                  if share is not None else "undefined — empty store")
    lines.append(
        f"  view limit {rep['view_limit']}; pinned {rep['pinned']}; "
        f"ranked room {rep['ranked_room']}; view shows "
        f"{rep['view_size']} of {rep['n_records']} records "
        f"({share_text})")
    st = rep["streaks"]
    max_text = str(st["max"]) if st["max"] is not None else "none"
    lines.append(
        f"  near-miss streaks: {st['count']} records, max streak "
        f"{max_text}, {st['at_threshold']} at/above the "
        f"+{st['boost']:.2f} threshold (streak >= {st['threshold']})")
    wb = rep["would_be"]
    lines.append(
        f"  would-be boosted: state-congruent near-miss "
        f"{len(wb['state_congruent_near_miss_boosted'])}; "
        f"mood-residue would-be "
        f"{len(wb['mood_residue_would_be_boosted'])}")
    lines.append(f"  weariness: {rep['weariness']:.2f}")
    for key in ("familiarity", "self", "state_congruent", "mood_residue"):
        r = rep["replays"][key]
        if not r["replayable"]:
            lines.append(f"  {r['label']} replay: not replayable — "
                         f"{r['reason']}")
            continue
        changes = r["changes"]
        if not changes:
            lines.append(f"  {r['label']} replay: no rank changes")
        else:
            noun = "change" if len(changes) == 1 else "changes"
            lines.append(f"  {r['label']} replay: {len(changes)} rank "
                         f"{noun}:")
            for c in changes:
                b = (str(c["rank_before"])
                     if c["rank_before"] is not None else "not in view")
                a = (str(c["rank_after"])
                     if c["rank_after"] is not None else "not in view")
                lines.append(f"    {c['id']}: rank {b} -> {a}")
    lines.append(f"live tree unchanged: {rep['live_tree_unchanged']}")
    return "\n".join(lines) + "\n"


def cmd_attention(args):
    """CLI entry point: `mind attention`."""
    try:
        report = run_attention()
        # Print inside the try: a stdout failure (broken pipe) after a
        # successful run must fail clean (return 1), never traceback
        # (the removal_test.py precedent).
        print(format_attention_report(report), end="")
    except AttentionError as exc:
        print(f"attention: {exc}", file=sys.stderr)
        return 1
    except C.ConsolidationError as exc:
        # Belt-and-braces: run_attention wraps every arm failure, but a
        # ConsolidationError escaping from any other step must still
        # fail clean, never a traceback.
        print(f"attention: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        # Belt-and-braces: same discipline for a raw OSError.
        print(f"attention: {exc}", file=sys.stderr)
        return 1
    # run_attention raises instead of returning a report when the
    # live-tree hash check fails, so reaching here means the tree is
    # unchanged and the report stands.
    return 0
