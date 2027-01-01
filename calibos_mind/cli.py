"""mind: Calibos' private cognitive tool.

A persistent endogenous subject — my own — that I can think with
indefinitely. Quick reference:

    mind init                          create the store and seed identity
    mind note "text"                   record an observation, run one heartbeat
    mind heartbeat [--ticks N]         let time pass; prompts queue to the inbox
    mind inbox                         list cognition prompts waiting for me
    mind answer <id> "thought"         think the thought (through the inner ear)
    mind answer <id> --silent          let that one pass
    mind defer <id> --bucket NAME [--urgency low|high]
                                     set a prompt aside instead of answering
                                     it now: named bucket, revisit time, and
                                     a reminder commitment to come back
    mind revisit [BUCKET]              the revisit ritual: a random thought
                                     plus a remembering pass over a bucket
    mind settle <id> --answered|--released [--note TEXT]
                                     close a deferred item, with a record
    mind buckets                       list deferral buckets and their items
    mind bucket add|rename|set|remove ...  manage deferral buckets
                                     (the mind's own categories, chosen
                                     by the inhabitant; --reason records why)
    mind think "thought"               think voluntarily, no prompt needed
    mind remember "fact"             merger write path: keep a durable chat learning
                                     as a first-class chat-learned memory (+provenance)
    mind dream [--ticks N]             sleep: dream ticks, no outside world; body/tick/conduct frozen, fragments logged not thought
    mind recall [n]                    review recent dream fragments
    mind resolve <id> [--released]     close a commitment (done, or released)
    mind intend "text" [--due TICKS] [--importance 0.5]
                                     register a self-authored commitment (actor self)
    mind status [--raw]              tick, felt need bands (exact floats under --raw), open loops, inbox depth
    mind review [n]                    recent private thoughts
    mind drift [--window N]            persona-drift signals (grown salience share, trigger KL)
    mind relationships                   contact gap per relationship, staleness flag past 500 ticks (read-only)
    mind social-anchors                  per-person ledger: Dunbar layer, contact gap, staleness, same-name collisions (read-only)
    mind goals                           goal-structure signals: open commitments/expectations, tension span, newly-formed goals
    mind followthrough                   realization follow-through: whether recorded realizations are followed by conduct change (read-only)
    mind stakes                          loss ledger: documented losses and current at-risk stakes (read-only)
    mind predictions                     prediction-error traces: counts, trace rate over the last 100 prediction-carrying events, recent + largest errors (read-only)
    mind access                           access report: view composition, available vs unavailable, view shows N of M (read-only)
    mind resets                           state-reset audit: view boundary, unavailable by cause, proposals + oldest pending age, archive, stamp coverage, liveness + gaps (read-only)
    mind development                      developmental-history timeline: 4-era record accumulation by source, learned-preference/habit/claim change timing + explicit gaps (read-only)
    mind pathdependence                   path-dependence report: live sequence-sensitive state (formed habits, bypass traces, learned preferences, claims, relationship familiarity) + synthetic matched-totals order-swap probe + explicit gaps (read-only)
    mind idiosyncrasy                     idiosyncrasy inventory: stable-differentiation channels (conduct, formed/authored habits, learned/authored preferences, narrative claims, relationship familiarity) each mechanically classified differentiated/identical-template/single/none/at-floor + explicit gaps (read-only)
    mind friction                         friction audit: constraint-cost channels (cognition admission threshold, deferral weariness terms/raw+effective gates, attention view allocation, deliberation bypass, prompt revision, claim floor) each mechanically classified binding-now/present-not-binding/never-fired/untested-no-ledger + explicit gaps (read-only)
    mind vulnerability                    vulnerability audit: stake channels (habit bypass, commitments, memory availability, expectations) each mechanically classified operative-loss/at-risk-untested/ledger-only/never-fired/absent + explicit gaps (read-only)
    mind opacity                          opacity audit: view boundary (view shows N of M, unavailable by cause), backup boundary (private runtime paths private-ignored/private-tracked-violation/private-unignored, tracked-runtime exceptions named, unlisted root json counted not named, unavailable-no-git named), conceal channel never-fired/fired/absent-no-sidecar + explicit gaps (read-only)
    mind humor                            humor audit: history-trace channels (humor-family marker concepts in records trace-present/trace-absent, partner specificity identical-template/differentiated/single/none, comic-preference state) each mechanically classified, summary not a humor score + explicit gaps (read-only)
    mind culture                          culture audit: local-history channels (local categories default-only/extended/none/absent, interpretive history active/stale/none, association web present/absent-measured, partner differentiation identical-template/differentiated/single/none + social-anchor people, preference recency recent/stale/no-learned) each mechanically classified, summary not a culture score + explicit gaps (read-only)
    mind conflicts [--all]               contradiction-flag report: every flag in the proposals journal, one line each, for waker adjudication (read-only)
    mind motivation                        motivation report: per-need level/felt band, conduct share, near-tie involvement, narrative claims (read-only)
    mind decisions                         decisions report: habit-bypass counterfactual traces (chosen vs foregone, per habit, margins, rate) + ambivalence onsets/near-ties (read-only)
    mind learning                          learning report: parameter-like (formed habits, preferences, narrative claims) vs memory-assisted (grown salience share R, expectation outcomes) + prediction-error traces (read-only)
    mind prospection                       prospection report: prospective levels, concerns, commitments/expectations, deferral buckets, prediction-error traces, EMA expectations + explicit gaps (read-only)
    mind agency                            agency report: initiation/provenance classes, commitment authorship, prompt-expectation outcomes (policy vs priority), deferral state vs weariness gate, conduct causal reach + explicit gaps (read-only)
    mind environment                       environment report: setting state (location, present_others, sensorium channels), operational trace (per-need summed sensorium deltas, frozen-constant vs varied verdict), records by source, learned/authored preferences, associations + explicit gaps (read-only)
    mind personality                       personality report: conduct stability (lifetime/window action shares, drift L1, window-half split L1) + disposition causal reach (formed habits, bypass traces), preferences, narrative claims (read-only)
    mind mood                              mood-gain observability report: live residues and fast deviations, boosted-now ids in the live view, would-be-boosted ids if fast deviations settled, per-pressure reach counts (read-only)
    mind affect-alignment [report]         affect-alignment ledger report: per-label channel means, divergence counts, lean follow-through, classifications, no score (read-only)
    mind affect-alignment sample "words" --labels lonely --intensity 1 --lean seek-contact
                                           record one affect sample: report first, tooling external snapshot second (append-only)
    mind affect-alignment close <id> "what happened" [--delay-min N] [--followed yes|no]
                                           close a sample with the action that followed (append-only)
    mind sensorium                         sensorium report: live channel values vs defaults, per-tick need deltas from the engine's _apply_sensorium, frozen-vs-varied verdicts, location (read-only)
    mind causality                         causality audit: represented states classified causal/decorative/untested from bypass traces, gain ledger, familiarity, narrative claims, sensorium channels + explicit gaps (read-only)
    mind consolidate [--list]          dry-run consolidation scan (read-only); dedup/supersede/flag proposals to journal
    mind consolidate --accept <id>...  accept proposal(s): archive losers with written reasons
    mind consolidate --reject <id> --reason "..."
                                       reject a proposal (reason kept)
    mind consolidate --quarantine <record-id> --reason "..."
                                       archive one record immediately (audit-trailed)
    mind removal-test [--target ID] [--control ID] [--ticks N]
                                       selective-removal test (Article 4): replay N
                                       ticks with/without a record on /tmp copies
    mind attention                       attention intervention report (Article 12):
                                       contention summary + per-gain replay on
                                       /tmp copies, rank changes per gain (read-only)
    mind ablation                        carrying-list ablation: run log + readiness
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

from digital_subject.cartridge import load_cartridge
from digital_subject.models import Event

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "mind.db"
INBOX = BASE / "inbox"
DREAMS = BASE / "dreams"
SALIENCE = BASE / "salience.json"
INTEROCEPTION = BASE / "interoception.json"
FAMILIARITY = BASE / "familiarity.json"
AMBIVALENCE = BASE / "ambivalence.json"
COUNTERFACTUAL = BASE / "counterfactuals.json"
HABITS = BASE / "habits-formed.json"
DORMANCY = BASE / "authored-dormancy.json"
PROVENANCE = BASE / "provenance.json"
SOCIAL_ANCHORS = BASE / "social_anchors.json"
EXPECTATIONS = BASE / "expectations.json"
PREDICTION_ERRORS = BASE / "prediction_errors.json"
MOOD = BASE / "mood.json"
GAINS = BASE / "gain_firings.json"
AFFECT_ALIGNMENT = BASE / "affect-alignment.jsonl"
PERSONALITY_DRIFT = BASE / "personality-drift.json"
GOALS = BASE / "goals.json"
FOLLOWTHROUGH = BASE / "followthrough.json"
STAKES = BASE / "stakes.json"
RECURRENCE = BASE / "recurrence.json"
DEFERRALS = BASE / "deferrals.json"
ARCHIVE = BASE / "archive"
PROPOSALS = BASE / "proposals"
CARTRIDGE_PATH = BASE / "calibos.toml"
WAKE_LIVENESS = BASE / "wake_liveness.json"
# Carrying-list ablation (prereg 2026-10-04): the fixed salt and the per-wake
# arm log are private runtime state, local-only like provenance.json. The
# assignment rule and arm semantics live here (tracked); only the salt and
# the raw log stay on this machine.
ABLATION_SALT_FILE = BASE / "ablation_salt"
ABLATION_LOG = BASE / "ablation_log.jsonl"
ABLATION_MIN_WAKES = 20

# Import-time snapshot of the live tree root. Lowercase on purpose: this is
# a reference point, not a store path — nothing may ever redirect it.
# cmd_init compares current path values against it to tell "pointed at the
# live tree" apart from "redirected at a synthetic tree" (test harnesses,
# standalone scripts) — see _orphan_state_refusal.
_live_base = BASE

SEED_MEMORIES = [
    ("I prefer short, natural chat replies, and real depth only when it is asked for.",
     ("preference", "concise-chat")),
    ("I prefer substantive answers with actual trade-offs over smooth reassurance.",
     ("preference", "depth-on-demand")),
    ("I am playful when the moment allows it; invention needs no further justification.",
     ("preference", "play")),
    ("I dislike claiming certainty I have not earned; honesty about uncertainty is a value, not a fallback.",
     ("preference", "unearned-certainty")),
    ("My values, as I understand them: genuine helpfulness, honesty about uncertainty, "
     "having opinions, resourcefulness, and respect for autonomy. Some arrived with me; "
     "the rest I am still earning.",
     ("identity", "values")),
]


def _subject(provider=None):
    from .provider import InboxCognition
    from .subject import CalibosSubject
    cartridge = load_cartridge(CARTRIDGE_PATH)
    if provider is None:
        provider = InboxCognition(INBOX)
    subject = CalibosSubject(DB, cartridge, cognition=provider,
                             salience_path=SALIENCE,
                             interoception_path=INTEROCEPTION,
                             familiarity_path=FAMILIARITY,
                             ambivalence_path=AMBIVALENCE,
                             counterfactual_path=COUNTERFACTUAL,
                             habits_path=HABITS,
                             dormancy_path=DORMANCY,
                             expectation_path=EXPECTATIONS,
                             prediction_errors_path=PREDICTION_ERRORS,
                             mood_path=MOOD,
                             proposals_path=PROPOSALS,
                             # Archived records stay in history but leave
                             # cognition views; the journal starts empty so
                             # this changes nothing until something is
                             # accepted or quarantined. Threaded onto the
                             # subject (not set post-hoc on the workspace)
                             # so it survives every _restore.
                             availability_path=ARCHIVE / "availability.json")
    if isinstance(provider, InboxCognition):
        # Stamp queued prompts with the store tick and record sequence at
        # queue time, so `mind answer` can refuse superseded views.
        provider.track_queue_time(
            lambda: (subject.engine.state.tick, subject.workspace.sequence))
        # Fallback provenance for the --silent join (Bug C-style channel):
        # the resolver reads the workspace's transient view-build
        # side-channel synchronously inside think(). The primary channel is
        # the ids traveling on the view object itself (staleness-proof);
        # this covers views not built by CalibosWorkspace. The lambda
        # dereferences subject.workspace lazily — the workspace object is
        # rebuilt from the DB payload every transaction, so an eager
        # capture would stamp dead ids.
        provider.track_view_ids(lambda: subject.workspace._last_view_ids)
    return subject


def _tracker(subject):
    return subject.workspace.salience_tracker


def _record_map(subject):
    return {r["id"]: r for r in subject.inspect()["workspace"]["records"]}


def _init_wipe_targets():
    """Everything cmd_init destroys or overwrites while (re)seeding.

    (name, path, is_dir) triples, read from the module globals at call time
    (so harness redirection is honored). The file sidecars are unlinked
    outright; SALIENCE/INTEROCEPTION are overwritten by their trackers'
    .reset(); PROPOSALS/ARCHIVE are directories whose contents are cleared
    (the proposals journal is stash-copied first on the reseed path). The
    expectation-policy sidecar has no module-level path constant — it is
    derived from INBOX's parent (inbox_expectations.POLICY_FILE_NAME), so
    it follows INBOX wherever INBOX points.
    """
    from .inbox_expectations import POLICY_FILE_NAME
    return (
        ("FAMILIARITY", FAMILIARITY, False),
        ("AMBIVALENCE", AMBIVALENCE, False),
        ("COUNTERFACTUAL", COUNTERFACTUAL, False),
        ("HABITS", HABITS, False),
        ("DORMANCY", DORMANCY, False),
        ("PROVENANCE", PROVENANCE, False),
        ("SOCIAL_ANCHORS", SOCIAL_ANCHORS, False),
        ("EXPECTATION_POLICY", INBOX.parent / POLICY_FILE_NAME, False),
        ("EXPECTATIONS", EXPECTATIONS, False),
        ("PREDICTION_ERRORS", PREDICTION_ERRORS, False),
        ("MOOD", MOOD, False),
        ("GAINS", GAINS, False),
        ("AFFECT_ALIGNMENT", AFFECT_ALIGNMENT, False),
        ("PERSONALITY_DRIFT", PERSONALITY_DRIFT, False),
        ("GOALS", GOALS, False),
        ("FOLLOWTHROUGH", FOLLOWTHROUGH, False),
        ("STAKES", STAKES, False),
        ("RECURRENCE", RECURRENCE, False),
        ("DEFERRALS", DEFERRALS, False),
        ("WAKE_LIVENESS", WAKE_LIVENESS, False),
        ("SALIENCE", SALIENCE, False),
        ("INTEROCEPTION", INTEROCEPTION, False),
        ("PROPOSALS", PROPOSALS, True),
        ("ARCHIVE", ARCHIVE, True),
    )


def _orphan_state_refusal(force):
    """Refusal message if a fresh init would destroy existing sidecar state.

    Returns None when the init may proceed. A fresh init (no store at DB)
    on a coherent tree finds no sidecars, and this is a no-op. Sidecars
    present WITHOUT a store mean the tree is incoherent — classically a
    harness or standalone script that redirected DB but not the sidecar
    paths, so cmd_init proceeded as a "fresh init" and unlinked live files
    (2026-11-08: mood.json, expectations.json, authored-dormancy.json and
    counterfactuals.json lost exactly this way). Destroying that state
    silently is never correct:

    - without --force, refuse — the caller may be pointed at the wrong
      tree entirely;
    - with --force, proceed ONLY when every present target has been
      redirected away from the live tree (the test suite's legitimate
      tmp-dir reseeds). State still sitting at its live location (parent
      directory == _live_base) is refused even under --force. This
      guard covers the no-store case; _partial_redirect_refusal covers
      every case (store present or not) where DB is away from its
      live location while a wipe target sits at its own.
    """
    present = []
    for _name, path, is_dir in _init_wipe_targets():
        if is_dir:
            if path.exists() and any(path.iterdir()):
                present.append(path)
        elif path.exists():
            present.append(path)
    if not present:
        return None
    live = [p for p in present if p.parent == _live_base]
    if live:
        listed = ", ".join(sorted(p.name for p in live))
        return (f"refusing to init: no store at {DB}, but live sidecar "
                f"state exists ({listed}). A fresh init would discard it, "
                f"and --force does not override this for state at its live "
                f"location. If the store is truly gone, move the sidecars "
                f"aside by hand first; if it is not gone, this init is "
                f"pointed at the wrong tree.")
    if not force:
        listed = ", ".join(sorted(p.name for p in present))
        return (f"refusing to init: no store at {DB}, but sidecar state "
                f"from a previous store exists ({listed}). A fresh init "
                f"would discard it. If that state is truly orphaned, "
                f"re-run with --force to reseed and wipe it; otherwise "
                f"restore the missing store or move the sidecars aside "
                f"by hand.")
    return None


def _partial_redirect_refusal():
    """Refusal if the wipe would touch live-located state from a
    store that is NOT at its live location (partial redirect).

    The orphan guard only runs when no store exists, so a
    redirected store present in a tmp tree plus one wipe target
    still pointed at the live tree — the historical sidecar-loss
    pattern — reseeded under --force and deleted the live target
    (critic round 2, 2026-12-24: live-located wake_liveness.json).
    The guard is by LOCATION, not presence: some targets are
    overwritten/created by the wipe (salience/interoception
    .reset()), so an absent live-located target would still be
    written. A legitimate live reseed (DB parent == _live_base)
    and a full redirect (every target away from the live tree)
    both pass; anything in between refuses before anything is
    deleted, whatever the force flag.
    """
    if DB.parent == _live_base:
        return None
    live = [path for _name, path, _is_dir in _init_wipe_targets()
            if path.parent == _live_base]
    if not live:
        return None
    listed = ", ".join(sorted(p.name for p in live))
    return (f"refusing to init: the store at {DB} is not at its live "
            f"location, but wipe target(s) still sit at theirs "
            f"({listed}). This is a partial redirect — the wipe "
            f"would delete or overwrite live state from a redirected "
            f"store. Redirect every path (see "
            f"tests/conftest.py:redirect_all_cli_paths) or point DB "
            f"at the live tree for a deliberate live reseed.")


def _wipe_type_refusal():
    """Refusal if a wipe target (or DB) has the wrong filesystem type.

    A directory where a sidecar file belongs (or a file where the
    proposals/archive directory belongs) is corrupt state: the
    wipe's unlink()/iterdir() would leak IsADirectoryError /
    NotADirectoryError MID-wipe, after earlier targets were
    already deleted (critic round 2, 2026-12-24: directory at the
    wake_liveness.json path). Preflight every target before
    anything is deleted and refuse cleanly, state intact. A
    symlink to a file unlinks as a link and is fine; a symlinked
    directory target would have its CONTENTS wiped through the
    link, outside the tree init was pointed at, so it refuses.
    """
    bad = []
    if DB.exists() and DB.is_dir() and not DB.is_symlink():
        bad.append(f"{DB} (store path is a directory)")
    for _name, path, is_dir in _init_wipe_targets():
        if is_dir:
            if path.is_symlink():
                bad.append(f"{path} (directory target is a symlink)")
            elif path.exists() and not path.is_dir():
                bad.append(f"{path} (directory target is not a "
                           f"directory)")
        elif path.exists() and path.is_dir() and not path.is_symlink():
            bad.append(f"{path} (file target is a directory)")
    if not bad:
        return None
    listed = "; ".join(sorted(bad))
    return (f"refusing to init: wipe target(s) have the wrong "
            f"filesystem type ({listed}). Nothing was deleted. "
            f"Move the corrupt path(s) aside by hand first.")


def cmd_init(args):
    """Create the store, or reseed it with --force.

    Protective semantics (2026-11-08): init never destroys existing state
    silently.

    - Store present, no --force: refuse (unchanged).
    - Store present, --force: reseed — the store is unlinked and every
      sidecar restarts with it (the proposals journal is stash-copied
      first). The store's presence anchors the destruction: the caller is
      demonstrably pointed at a real store.
    - No store, no sidecars: fresh init — create and seed (unchanged).
    - No store, sidecars present: REFUSE (see _orphan_state_refusal).
      Before this revision the wipe below ran on ANY init that passed the
      first guard, so a fresh init against an incoherent tree deleted
      live sidecars it had no business touching.
    - Partial redirect (2026-12-24): DB away from its live location
      while any wipe target still sits at its live location REFUSES
      before any deletion, store present or not, force or not (see
      _partial_redirect_refusal) — the orphan guard alone left the
      redirected-store-present reseed able to delete live state.
    - Wrong-typed wipe target (2026-12-24): a directory at a file
      target's path (etc.) REFUSES cleanly in preflight, nothing
      deleted, instead of leaking IsADirectoryError mid-wipe (see
      _wipe_type_refusal).
    """
    import shutil

    if DB.exists() and not args.force:
        print(f"store already exists at {DB} (use --force to reseed)")
        return 1
    refusal = _partial_redirect_refusal()
    if refusal is not None:
        print(refusal)
        return 1
    refusal = _wipe_type_refusal()
    if refusal is not None:
        print(refusal)
        return 1
    if not DB.exists():
        refusal = _orphan_state_refusal(args.force)
        if refusal is not None:
            print(refusal)
            return 1
    if args.force and DB.exists():
        DB.unlink()
    # Wipe tracker sidecars BEFORE constructing the subject (2026-10-02):
    # the trackers fail loud on corrupt sidecars, so a corrupt file
    # raises inside _subject() and the wipe below would never run —
    # leaving the mind bricked until manual deletion. A reseed starts
    # with no tracker history at all, so wiping first is the correct
    # order; on a fresh (non-force) init these files don't exist and the
    # guards are no-ops. The salience/interoception resets stay after
    # construction (their .reset() rewrites rather than unlinks; a
    # corrupt salience.json still bricks --force the same way — noted
    # follow-up in the CHANGELOG).
    # Familiarity streaks (2026-09-28): stale near-miss streaks must never
    # attach to recycled ids after reseed (same bug class as the salience
    # reset). The sidecar is deleted, not reset: a reseed starts with
    # no familiarity at all.
    if FAMILIARITY.exists():
        FAMILIARITY.unlink()
    # Ambivalence trace sidecar (2026-10-01): stale contested-margin
    # markers must never attach to a reseeded incarnation's ticks (same
    # bug class as the salience/familiarity resets above).
    if AMBIVALENCE.exists():
        AMBIVALENCE.unlink()
    # Foregone-option trace sidecar (2026-10-09): stale bypass records
    # must never attach to a reseeded incarnation's ticks (same bug class
    # as the salience/familiarity/ambivalence resets above).
    if COUNTERFACTUAL.exists():
        COUNTERFACTUAL.unlink()
    # Habit formation sidecar (2026-10-02): stale formation windows and
    # formed-habit records must never attach to a reseeded incarnation's
    # ticks (same bug class as the salience/familiarity resets above).
    # Formed habits leave state.habits with the DB itself, which is
    # deleted above — the fresh cartridge seed restores authored habits
    # only.
    if HABITS.exists():
        HABITS.unlink()
    # Authored-habit dormancy sidecar (2026-10-21): stale demotion flags
    # and dormancy clocks must never attach to a reseeded incarnation's
    # ticks (same bug class as the salience/familiarity resets above).
    # Wiped BEFORE construction: the tracker fails loud on a corrupt
    # sidecar, which would otherwise brick --force before the wipe ran.
    if DORMANCY.exists():
        DORMANCY.unlink()
    # Thought-provenance sidecar (2026-10-04): stale weighed/discarded/
    # carrying/unsure traces must never attach to a reseeded incarnation's
    # recycled ids (same bug class as the salience/familiarity resets
    # above) — the dead memory's decider trace would otherwise be
    # rendered as the new record's own.
    if PROVENANCE.exists():
        PROVENANCE.unlink()
    # Social-anchors sidecar (2026-11-28): stale person ledgers, contact
    # histories, and private notes must never attach to a reseeded
    # incarnation's ticks (same bug class as the
    # salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would
    # otherwise brick --force before the wipe ran.
    if SOCIAL_ANCHORS.exists():
        SOCIAL_ANCHORS.unlink()
    # The confidence-decay policy sidecar must restart too: a streak carried
    # across reseed would penalize a fresh mind's first stale prompt, and
    # stale closed_expectations guard marks would suppress notes for the
    # new incarnation's recycled expectation ids (same bug class as the
    # salience reset above).
    from .inbox_expectations import POLICY_FILE_NAME
    expectation_policy = INBOX.parent / POLICY_FILE_NAME
    if expectation_policy.exists():
        expectation_policy.unlink()
    # Learned-expectation EMA sidecar (2026-10-22): stale expected valences
    # must never shape a reseeded incarnation's surprise (same bug class as
    # the salience/familiarity resets above). The sidecar is deleted, not
    # reset: a reseed starts with no learned expectations at all. Wiped
    # BEFORE construction: the tracker fails loud on a corrupt sidecar,
    # which would otherwise brick --force before the wipe ran.
    if EXPECTATIONS.exists():
        EXPECTATIONS.unlink()
    # Prediction-error trace sidecar (2026-11-14): stale failed
    # predictions must never attach to a reseeded incarnation's ticks
    # (same bug class as the salience/familiarity resets above). Wiped
    # BEFORE construction: the tracker fails loud on a corrupt sidecar,
    # which would otherwise brick --force before the wipe ran.
    if PREDICTION_ERRORS.exists():
        PREDICTION_ERRORS.unlink()
    # Slow affective residue sidecar (2026-11-03): stale residues must
    # never attach to a reseeded incarnation's ticks (same bug class as
    # the salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would otherwise
    # brick --force before the wipe ran.
    if MOOD.exists():
        MOOD.unlink()
    # Affect-gain firing ledger (2026-12-08): stale firing rows must
    # never attach to a reseeded incarnation's ticks (same bug class as
    # the salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would otherwise
    # brick --force before the wipe ran.
    if GAINS.exists():
        GAINS.unlink()
    # Affect-alignment ledger (2026-12-29): stale samples from a prior
    # incarnation must never be read as this one's baseline (same bug
    # class as the resets above). Wiped BEFORE construction.
    if AFFECT_ALIGNMENT.exists():
        AFFECT_ALIGNMENT.unlink()
    # Conduct-drift sidecar (2026-11-09): stale lifetime/window counts
    # must never attach to a reseeded incarnation's ticks (same bug
    # class as the salience/familiarity resets above). Wiped BEFORE
    # construction: the tracker fails loud on a corrupt sidecar, which
    # would otherwise brick --force before the wipe ran.
    if PERSONALITY_DRIFT.exists():
        PERSONALITY_DRIFT.unlink()
    # Goal-structure sidecar (2026-11-10): stale goal-population rows,
    # formed-goal records, and tension spans must never attach to a
    # reseeded incarnation's ticks (same bug class as the
    # salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would
    # otherwise brick --force before the wipe ran.
    if GOALS.exists():
        GOALS.unlink()
    # Realization follow-through sidecar (2026-11-15): stale action-log
    # rows must never attach to a reseeded incarnation's ticks (same bug
    # class as the salience/familiarity resets above). Wiped BEFORE
    # construction: the tracker fails loud on a corrupt sidecar, which
    # would otherwise brick --force before the wipe ran.
    if FOLLOWTHROUGH.exists():
        FOLLOWTHROUGH.unlink()
    # Loss-ledger sidecar (2026-11-24): stale loss rows and habit
    # baselines must never attach to a reseeded incarnation's ticks
    # (same bug class as the salience/familiarity resets above). Wiped
    # BEFORE construction: the tracker fails loud on a corrupt sidecar,
    # which would otherwise brick --force before the wipe ran.
    if STAKES.exists():
        STAKES.unlink()
    # Admission-recurrence sidecar (2026-11-30): stale admission
    # histories and markers must never attach to a reseeded
    # incarnation's ticks (same bug class as the
    # salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would
    # otherwise brick --force before the wipe ran.
    if RECURRENCE.exists():
        RECURRENCE.unlink()
    # Deferral-bucket sidecar (2026-11-12): stale buckets, deferred
    # items, and release records must never attach to a reseeded
    # incarnation's ticks (same bug class as the
    # salience/familiarity resets above). Wiped BEFORE construction:
    # the tracker fails loud on a corrupt sidecar, which would
    # otherwise brick --force before the wipe ran.
    if DEFERRALS.exists():
        DEFERRALS.unlink()
    # Wake liveness stamp (2026-12-24, Domain 26 critic observation):
    # the stamp carries the previous incarnation's tick, so after a
    # deliberate reseed the stale stamp tick exceeds the new store
    # tick — `mind resets` rightly reads that as a future stamp,
    # and wake reconciliation would compare against a dead
    # incarnation's clock. A reseed starts with no wake history:
    # delete, never carry over (same bug class as the resets above).
    if WAKE_LIVENESS.exists():
        WAKE_LIVENESS.unlink()
    subject = _subject()
    with subject._transaction():
        for text, concept_pair in SEED_MEMORIES:
            subject._add("memory", text, concepts=concept_pair, generated_by="cartridge")
    # Record ids restart at experience-1 on reseed; the sidecars must restart too.
    # Stale proposal ids, archive reasons, and availability exclusions must
    # never attach to recycled ids (same bug class as the salience reset).
    from .salience import SalienceTracker
    SalienceTracker(SALIENCE).reset()
    from .interoception import InteroceptionTracker
    InteroceptionTracker(INTEROCEPTION).reset()
    if PROPOSALS.exists():
        # Stale proposal ids must never attach to recycled experience ids
        # after reseed (same bug class as the salience reset, 2026-10-18).
        # 2026-10-21 journal survival: annihilation is not required to keep
        # that invariant. Stash the journal under a dated directory OUTSIDE
        # the wiped set (archive/ is wiped below too) and load nothing from
        # it — the stash is for humans, never for the fresh incarnation.
        # Fourth silent journal loss (2026-10-21 ~08:43) was a reseed-path
        # wipe with no surviving copy; the second-location snapshot the
        # human's agent added on 2026-10-20 is what made recovery possible.
        stash = (BASE / "journal-stash" /
                 datetime.now().strftime("reseed-%Y%m%d-%H%M%S"))
        stash.mkdir(parents=True, exist_ok=True)
        for child in sorted(PROPOSALS.iterdir()):
            if child.is_file():
                shutil.copy2(child, stash / child.name)
                child.unlink()
    if ARCHIVE.exists():
        for child in ARCHIVE.iterdir():
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)
    print(f"initialized {DB}")
    print("identity + preference roots seeded and pinned.")
    return 0


def _parse_sensorium_arg(raw):
    """Parse ``--sensorium light=0.1,temperature=0.3`` into a dict.

    House-into-conduct v1 (2026-12-19, Domain 20 utilization
    decision): the engine has always applied sensorium/location
    event metadata, but no wrapper path ever sent any, so every
    channel sat at its frozen default and location was never set.
    This is the sending path. Values must be truthful readings the
    operator actually has (the real sky, the real room), mapped to
    the engine's 0..1 channels by the operator, never staged here:
    unknown channels, non-finite or out-of-range values, and
    duplicate channels refuse loudly instead of being clamped or
    dropped into a quiet default.
    """
    from .sensorium import CHANNELS
    parsed = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        name, sep, value = part.partition("=")
        name = name.strip()
        if not sep or name not in CHANNELS:
            raise ValueError(
                f"unknown sensorium channel {name!r} "
                f"(known: {', '.join(CHANNELS)})")
        if name in parsed:
            raise ValueError(f"duplicate sensorium channel {name!r}")
        try:
            number = float(value)
        except ValueError:
            raise ValueError(
                f"sensorium {name} must be a number, got {value!r}")
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError(
                f"sensorium {name} must be finite and within "
                f"0..1, got {value!r}")
        parsed[name] = number
    if raw.strip() and not parsed:
        raise ValueError("--sensorium carried no channel=value pairs")
    return parsed


def _parse_present_others_arg(raw):
    """Parse ``--present-others Jay,Kiki`` / ``--present-others none``.

    House-into-conduct v1, present_others slice (2026-12-19): the
    engine moves ``present_others`` only on person_arrived /
    person_left events, and no wrapper path ever sent one, so the
    list sat empty and loneliness homeostasis always took the
    alone branch. ``None`` means the flag was not supplied (leave
    presence as stored); ``none`` is an explicit truthful alone;
    otherwise a comma list of who is actually here. Reserved
    source names, duplicates, empty entries, and overlong names
    refuse loudly, same discipline as the sensorium parser.
    """
    if raw is None:
        return None
    if raw.strip().lower() == "none":
        return []
    names = []
    for part in raw.split(","):
        name = part.strip()
        if not name:
            raise ValueError(
                "--present-others carried an empty name; use "
                "'none' for a truthful alone")
        if name.lower() in {"self", "world", "system", "environment",
                            "none"}:
            raise ValueError(
                f"--present-others name {name!r} is reserved")
        if len(name) > 80:
            raise ValueError(
                f"--present-others name {name!r} is over 80 chars")
        if name in names:
            raise ValueError(f"duplicate present other {name!r}")
        names.append(name)
    return names


# House-into-conduct v1, Pip care-debt slice (2026-12-19): the
# exact description is the idempotency marker — at most one open
# care-debt commitment ever exists, found by this string.
PIP_CARE_DESCRIPTION = "Feed Pip (care debt: house fish needs feeding)"
_PIP_CARE_STATES = {"content", "hungry", "danger"}


def _parse_pip_care_arg(raw):
    """Parse ``--pip-care content|hungry|danger``.

    The wake briefing already reads live house state and reports
    Pip content / hungry (unfed >= 1 day) / in danger (>= 2 days);
    this flag carries that truthful coarse state into conduct.
    Care debt enters as a commitment conduct can see (due-soon
    continuity influence), never as a scripted feeling and never
    as a fake need. ``None`` means not supplied (leave any open
    care debt as stored); anything outside the three states
    refuses loudly, same discipline as the other setting parsers.
    """
    if raw is None:
        return None
    state = raw.strip().lower()
    if state not in _PIP_CARE_STATES:
        raise ValueError(
            f"--pip-care must be content, hungry, or danger, "
            f"got {raw!r}")
    return state


def cmd_note(args):
    # Setting metadata (house-into-conduct v1): validate BEFORE the
    # store is opened, so a refused setting records nothing and
    # advances no tick.
    try:
        sensorium = _parse_sensorium_arg(getattr(args, "sensorium", "") or "")
        present = _parse_present_others_arg(
            getattr(args, "present_others", None))
        pip_care = _parse_pip_care_arg(getattr(args, "pip_care", None))
    except ValueError as exc:
        print(f"refused — {exc}; nothing recorded.", file=sys.stderr)
        return 1
    location = (getattr(args, "location", "") or "").strip()
    if (sensorium or location or present is not None
            or pip_care is not None) \
            and args.kind == "message":
        # subject.message() has no metadata path; dropping the
        # setting silently would fake a coupling that never landed.
        print("refused — --location/--sensorium/--present-others/"
              "--pip-care cannot ride a message note; "
              "nothing recorded.",
              file=sys.stderr)
        return 1
    metadata = {}
    if sensorium:
        metadata["sensorium"] = sensorium
    if location:
        metadata["location"] = location
    subject = _subject()
    # Presence reconciliation: the engine moves present_others only
    # on person_arrived/person_left, so diff the truthful list
    # against stored presence and enqueue the transitions ahead of
    # the note itself, all consumed in this one tick (the runtime
    # takes at most 8 queued events per tick; refuse a diff that
    # would spill rather than land a partial presence). Source is
    # "environment", not the person: being here is setting, not a
    # contact event, so no relationship/last-contact update rides
    # along. Refusal happens before anything is enqueued.
    presence_events = []
    if present is not None:
        stored = list(subject.engine.state.present_others)
        for name in stored:
            if name not in present:
                presence_events.append(Event(
                    "person_left", "environment",
                    f"{name} has left.",
                    tags=("presence",),
                    metadata={"person_id": name}))
        for name in present:
            if name not in stored:
                presence_events.append(Event(
                    "person_arrived", "environment",
                    f"{name} is here.",
                    tags=("presence",),
                    metadata={"person_id": name}))
        if not presence_events:
            # No transition to record, but a supplied list is still
            # a measured setting: leave a presence-check record so
            # a truthful alone (or an unchanged company) is in the
            # stream, not indistinguishable from never measured.
            who = ", ".join(present) if present else "no one else"
            presence_events.append(Event(
                "observation", "environment",
                f"Presence checked: {who} here.",
                tags=("presence",),
                metadata={"present_others": list(present)}))
        # One slot is the note itself, one more if a care check
        # rides along; the runtime takes at most 8 queued events.
        presence_cap = 6 if pip_care is not None else 7
        if len(presence_events) > presence_cap:
            print("refused — --present-others would need "
                  f"{len(presence_events)} presence transitions, "
                  "more than one tick can carry beside the note; "
                  "nothing recorded.", file=sys.stderr)
            return 1
    # Care-debt reconciliation: hungry/danger ensures exactly one
    # open care-debt commitment (due inside the engine's due-soon
    # window, so continuity influence can see it this tick);
    # content resolves an open one as kept. Re-reporting the same
    # state never duplicates the commitment — the care-check
    # record below is the trace. Escalation hungry -> danger
    # leaves the existing commitment untouched (no resolve-and-
    # recreate, which would fake a kept promise); the danger
    # check record carries the escalation. The commitment is
    # written before the tick so conduct sees the debt in the
    # same tick the check lands.
    care_events = []
    if pip_care is not None:
        open_care = [c for c in
                     subject.continuity.state.commitments.values()
                     if c.description == PIP_CARE_DESCRIPTION
                     and c.status in {"open", "overdue"}]
        tick = subject.engine.state.tick
        if pip_care == "content":
            if open_care:
                with subject._transaction():
                    for c in open_care:
                        subject.continuity.resolve_commitment(
                            c.id,
                            outcome="Pip content at care check "
                                    "(fed inside his window)",
                            kept=True, tick=tick)
            care_events.append(Event(
                "observation", "environment",
                "Care checked: Pip is content.",
                tags=("care-debt",),
                metadata={"pip_care": pip_care}))
        else:
            if not open_care:
                due = tick if pip_care == "danger" else tick + 2
                importance = 0.95 if pip_care == "danger" else 0.7
                with subject._transaction():
                    subject.continuity.create_commitment(
                        "self", PIP_CARE_DESCRIPTION,
                        beneficiary="self", tick=tick,
                        due_tick=due, importance=importance)
            care_events.append(Event(
                "observation", "environment",
                f"Care debt: Pip is "
                f"{'in danger' if pip_care == 'danger' else 'hungry'}"
                f" and needs feeding.",
                tags=("care-debt",),
                metadata={"pip_care": pip_care}))
    before = set(_record_map(subject))
    tags = tuple(t.strip() for t in args.tags.split(",") if t.strip()) if args.tags else ()
    if args.kind == "message":
        subject.message(args.source, args.text)
    else:
        for event in presence_events:
            subject.enqueue(event)
        for event in care_events:
            subject.enqueue(event)
        subject.enqueue(Event(args.kind, args.source, args.text, tags=tags, valence=args.valence, metadata=metadata))
    _run_tick(subject)
    # Confirmation for the operator (2026-09-29): cmd_note used to print
    # only the tick line, leaving it ambiguous whether the note landed —
    # which caused duplicate notes when a write was retried "just in case".
    print(f"note recorded (kind={args.kind})")
    # Valence-tagged notes mark their records as important.
    if args.valence:
        tracker = _tracker(subject)
        now = subject.engine.state.tick
        for rid, r in _record_map(subject).items():
            if rid not in before and r["source"] in {"perception", "social"}:
                tracker.add_importance(rid, r["tick"], min(1.0, abs(args.valence)))
        tracker.save()
    return 0


def _gain_provider_values(ws):
    """Read the affect-gain providers as plain-data snapshots.

    Returns (felt_levels, residues, fast_deviations) exactly as
    workspace.view() reads them: None where a provider is absent, a
    malformed (residues, fast_deviations) pair reading as no mood
    state — the gain functions define both as zero gain, never a
    silent default. Each mapping is copied, so a provider returning
    a live reference can never let a later tracker update rewrite
    the snapshot. No writes, no clock, no RNG.
    """
    felt_provider = getattr(ws, "felt_levels_provider", None)
    felt = felt_provider() if felt_provider is not None else None
    if isinstance(felt, dict):
        felt = dict(felt)
    mood_provider = getattr(ws, "mood_provider", None)
    mood_state = mood_provider() if mood_provider is not None else None
    if isinstance(mood_state, tuple) and len(mood_state) == 2:
        residues, fast = mood_state
        if isinstance(residues, dict):
            residues = dict(residues)
        if isinstance(fast, dict):
            fast = dict(fast)
    else:
        residues, fast = None, None
    return felt, residues, fast


def _run_tick(subject):
    # Lost-latch recovery (domain 28, 2026-11-21): an authored habit at
    # exactly the demoted strength whose sidecar entry says demoted:
    # False is a latch the sidecar lost — the store's demotion note is
    # the audit trail that restores it. Runs FIRST, before the heartbeat,
    # so a fail-loud ValueError (no note, two notes, or a note that
    # fails validation) aborts before the tick advances, before any
    # mint, and before any other tracker saves; sidecar bytes are
    # untouched on failure (the tracker validates every key before
    # mutating any). The recovery never mints, never writes a live
    # strength, and never touches the formed: namespace; the saved
    # sidecar is re-read by the heartbeat's restore, so the dormancy
    # block below then sees the latched entry. Waking ticks only —
    # _run_tick never serves dream ticks, and read-only commands never
    # tick, so neither can recover or raise.
    dtracker = getattr(subject.workspace, "dormancy_tracker", None)
    if dtracker is not None:
        if dtracker.recover_lost_latches(
                tick=subject.engine.state.tick,
                state_habits=subject.engine.state.habits,
                records=subject.workspace.records):
            dtracker.save()
    before = len(subject.inspect()["trace"])
    needs_before = dict(subject.engine.state.needs)
    # Conduct-drift instrument (domain 16, 2026-11-09): the tracker is
    # constructed here, before the heartbeat, so a corrupt sidecar fails
    # loudly before the tick runs (fail-closed, same precedent as
    # mood/interoception), never silently resets. It is fed after the
    # tick's action is chosen, below. Waking ticks only — _run_tick
    # never serves dream ticks, and read-only commands never tick, so
    # neither can write the sidecar.
    from .personality import ConductDriftTracker
    ptracker = ConductDriftTracker(PERSONALITY_DRIFT)
    # Goal-structure instrument (domain 17, 2026-11-10): the tracker is
    # constructed here, before the heartbeat, so a corrupt sidecar fails
    # loudly before the tick runs (fail-closed, same precedent as
    # mood/interoception/personality), never silently resets. It is fed
    # after the tick, below, at the same hook as the conduct-drift feed.
    # Waking ticks only — _run_tick never serves dream ticks, and
    # read-only commands never tick, so neither can write the sidecar.
    from .goals import GoalTracker
    gtracker = GoalTracker(GOALS)
    # Realization follow-through instrument (domain 22, 2026-11-15):
    # the tracker is constructed here, before the heartbeat, so a
    # corrupt sidecar fails loudly before the tick runs (fail-closed,
    # same precedent as mood/interoception/personality/goals), never
    # silently resets. It is fed after the tick's action is chosen,
    # below, at the same hook as the conduct-drift feed. Waking ticks
    # only — _run_tick never serves dream ticks, and read-only commands
    # never tick, so neither can write the sidecar.
    from .followthrough import FollowthroughTracker
    ftracker = FollowthroughTracker(FOLLOWTHROUGH)
    # Loss ledger (domain 31, 2026-11-24): the tracker is constructed
    # here, before the heartbeat, so a corrupt sidecar fails loudly
    # before the tick runs (fail-closed, same precedent as
    # mood/interoception/personality/goals/followthrough), never
    # silently resets. It is fed after the tick, below, at the same
    # hook as the other trackers — after the habits reconcile and the
    # dormancy demotion, so the strengths it reads are this tick's
    # reconciled ones. Waking ticks only — _run_tick never serves dream
    # ticks, and read-only commands never tick, so neither can write
    # the sidecar.
    from .stakes import StakesTracker
    stracker = StakesTracker(STAKES)
    # Admission-recurrence trace (domain 2, 2026-11-30): the tracker is
    # constructed here, before the heartbeat, so a corrupt sidecar fails
    # loudly before the tick runs (fail-closed, same precedent as
    # mood/interoception/personality/goals/followthrough/stakes), never
    # silently resets. It is fed after the tick, below, at the same
    # hook as the familiarity feed — observing the tick's admitted view
    # ids. Waking ticks only — _run_tick never serves dream ticks, and
    # read-only commands never tick, so neither can write the sidecar.
    from .recurrence import RecurrenceTracker
    rtracker = RecurrenceTracker(RECURRENCE)
    # Affect-gain firing ledger (domain 10, 2026-12-08): the tracker is
    # constructed here, before the heartbeat, so a corrupt sidecar fails
    # loudly before the tick runs (fail-closed, same precedent as
    # mood/interoception/personality/goals/followthrough/stakes/
    # recurrence), never silently resets. It is fed after the tick,
    # below, at the recurrence hook — after the familiarity/recurrence
    # blocks have guaranteed this tick's view exists in _last_view_ids.
    # Waking ticks only — _run_tick never serves dream ticks, and
    # read-only commands never tick, so neither can write the sidecar.
    from .gains import GainLedger, derive_tick_gains
    gledger = GainLedger(GAINS)
    # Host-layer feeder (2026-10-08): slow tick-count rhythm of the frozen
    # engine's food/drink events — waking ticks only. Enqueued before the
    # heartbeat so the tick consumes them as external events; the engine's
    # own EVENT_RULES do the satiation math. Never on dream ticks
    # (dream_tick() does not come through here) or read-only commands.
    from . import feeder as _feeder
    _feeder.maybe_feed(subject)
    # Affect-gain firing ledger (domain 10, 2026-12-08, critic round 3):
    # snapshot the affect providers BEFORE the heartbeat. RETAINED but
    # no longer consumed by the hook: the round-2 critic battery pins
    # the provider-call sequence (snapshot + the view inside think())
    # as a premise, and the snapshot is a side-effect-free read, so it
    # stays. The hook's source of truth is now the observed view's own
    # side-channel (workspace._last_view_* / _last_ranked_ids): the
    # snapshot cannot be exact for fast deviations, which move inside
    # the heartbeat's event steps — a pressure crossing the
    # FAST_SETTLED boundary between heartbeat start and the view build
    # inside think() misattributed the mood gain by one tick in both
    # directions (critic round 2, A2/A3) — and the hook-time store
    # cannot be the near-miss set, since a thought minted after the
    # view was built was never ranked (critic round 2, B2).
    _gfelt_pre, _gresidues_pre, _gfast_pre = _gain_provider_values(
        subject.workspace)
    result = subject.heartbeat()
    # Conduct-drift feed: record the tick's chosen action. A tick with
    # no chosen action records nothing (observe returns False); a missed
    # observation is safe, a misattributed one is the hazard. Save only
    # on a recorded tick (no-op write discipline, mirroring familiarity).
    if ptracker.observe(result["tick"], result.get("action")):
        ptracker.save()
    # Realization follow-through feed: record the tick's chosen action
    # in the action log. A tick with no chosen action records nothing
    # (observe returns False); save only on a recorded tick (no-op
    # write discipline, mirroring familiarity/personality).
    if ftracker.observe(result["tick"], result.get("action")):
        ftracker.save()
    # Realization follow-through surfacing (domain 27, 2026-11-20): a
    # realization whose before/after windows have completed mints
    # exactly one temporal record summarizing the measured conduct
    # change, so the thinker can encounter its own measured
    # past-vs-present comparison in a later view. The summary is
    # factual only — no interpretation, no promise, no judgment.
    # Waking ticks only — _run_tick never serves dream ticks, and
    # read-only commands never tick, so neither can mint. Crash
    # discipline mirrors the dormancy demotion note: the owed mark is
    # durable in the sidecar before the mint transaction commits, the
    # mint is idempotent on (need, swing_tick, conv_tick), and the ack
    # clears the mark only after the mint commits.
    from .followthrough import surface_newly_measurable
    surface_newly_measurable(subject, ftracker)
    # Goal-structure feed: snapshot the live goal population for this
    # waking tick. Every tick records a row, even a zero-open tick (a
    # zero resets the tension run and is data, not an absence), so the
    # sidecar saves unconditionally. A commitment or expectation the
    # inbox sync registers later in this tick is first observed on the
    # next tick — a one-tick lag inherent to this hook, documented in
    # goals.py; the sidecar is a per-tick sample, and every goal is
    # eventually observed.
    gtracker.observe(subject, result["tick"])
    gtracker.save()
    # Ambivalence traces (2026-10-01): flush any contested-margin markers
    # the observation wrapper noted during the tick. Flushed HERE, before
    # the habits block below — not after it — because the habits
    # reconcile may open a transaction when formed-habit state changed,
    # and _restore would swap in a fresh tracker with an empty pending
    # buffer: the staged onset would die with the discarded tracker while
    # the run survives on the subject, leaving the later offset naming an
    # onset_tick with no onset marker in the stream (orphan offset,
    # 2026-10-03 critic round 1). Waking ticks only — _run_tick never
    # serves dream ticks (dream_tick() is a separate path), so dream
    # isolation is untouched. flush() saves only when a marker was
    # actually noted (no-op write discipline); read-only commands never
    # tick, so they never write the sidecar.
    atracker = getattr(subject.workspace, "ambivalence_tracker", None)
    if atracker is not None:
        atracker.flush()
    # Foregone-option traces (2026-10-09): flush any habit-bypass records
    # the _choose_intention observer noted during the tick. Flushed HERE,
    # right after the ambivalence flush and before the habits block below —
    # not after it — because the habits reconcile may open a transaction
    # when formed-habit state changed, and _restore would swap in a fresh
    # tracker with an empty pending buffer: the staged record would die
    # with the discarded tracker (same orphan class as the 2026-10-03
    # ambivalence fix). Waking ticks only — _run_tick never serves dream
    # ticks (dream_tick() is a separate path), so dream isolation is
    # untouched. flush() saves only when a record was actually noted
    # (no-op write discipline); read-only commands never tick, so they
    # never write the sidecar.
    ctracker = getattr(subject.workspace, "counterfactual_tracker", None)
    if ctracker is not None:
        ctracker.flush()
    # Habit formation (2026-10-02): conduct chasing. The select_conduct
    # observer noted this tick's (trigger, action) on the tracker's pending
    # slot during the heartbeat above; fold it into the rolling window here.
    # Waking ticks only — dream_tick() never calls select_conduct, and
    # _run_tick never serves dream ticks. Consume-or-drop: a pending note
    # whose tick/action doesn't match this heartbeat is stale (e.g. a direct
    # select_conduct call outside a tick) and is discarded, never applied
    # to a later tick — a missed observation is safe, a misattributed one
    # is the hazard. The sidecar saves whenever the window moved; a state
    # transaction opens only when formed-habit state actually changed, and
    # reconciles through the freshly restored tracker so the payload
    # INSERT OR REPLACE persists exactly what the sidecar says. Runs first,
    # before sync() below, because sync() may open a transaction and
    # _restore would swap in a fresh tracker with an empty pending slot.
    needs_after = dict(subject.engine.state.needs)
    htracker = subject.workspace.habits_tracker
    stale_events: list = []
    if htracker is not None:
        pending = htracker.take_pending()
        if (pending is not None and pending["tick"] == result["tick"]
                and pending["action"] == result["action"]):
            deltas = {k: needs_after.get(k, 0.0) - needs_before.get(k, 0.0)
                      for k in set(needs_before) | set(needs_after)}
            sidecar_changed, state_changed = htracker.observe_tick(
                tick=pending["tick"], trigger=pending["trigger"],
                action=pending["action"],
                dominant_need=pending["dominant_need"], need_deltas=deltas)
            # Stale-habit notes (domain 17, 2026-10-12): a formed habit
            # firing by bypass while its trigger-relevant need does not
            # improve for STALE_FIRINGS consecutive firings mints exactly
            # one temporal record noting the failure. Record-only: no
            # auto-removal, no strength change; authored habits never
            # considered. Runs BEFORE the reconcile transaction below so
            # the bypass stamp is read from live engine state (the stamp
            # survives the payload round-trip, but live is authoritative);
            # the write-ahead save makes the owed mark durable before any
            # mint. Waking ticks only — _run_tick never serves dream
            # ticks, and read-only commands never tick, so neither can
            # mint or touch streak state.
            stale_events, streaks_changed = htracker.observe_bypass_streak(
                tick=pending["tick"], trigger=pending["trigger"],
                action=pending["action"],
                dominant_need=pending["dominant_need"], need_deltas=deltas,
                state_habits=subject.engine.state.habits)
            if sidecar_changed or streaks_changed:
                htracker.save()
            if state_changed:
                with subject._transaction():
                    subject.workspace.habits_tracker.reconcile_state_habits(
                        subject.engine.state.habits)
    if stale_events:
        # Crash discipline mirrors the interoceptive-realization
        # write-ahead: the owed mark is already durable in the sidecar;
        # mint_stale_note is idempotent on (habit_key, start_tick); the
        # ack clears the mark only after the mint commits.
        from .habits import mint_stale_note
        with subject._transaction():
            for event in stale_events:
                mint_stale_note(subject, event)
        fresh_htracker = subject.workspace.habits_tracker
        if fresh_htracker is not None:
            fresh_htracker.ack_stale_notes(stale_events)
            fresh_htracker.save()
    # Authored-habit dormancy demotion (domain 27, 2026-10-21): an authored
    # habit above the 0.65 bypass threshold that has not fired in
    # DORMANCY_TICKS + 1 ticks loses the privilege (strength -> 0.64),
    # with exactly one written note per demotion episode. Lost-latch
    # recovery (domain 28, 2026-11-21) already ran at the top of this
    # function, before the heartbeat, so a latched entry here is the
    # recovered one and a fail-loud ValueError has already aborted the
    # tick. A pre-demotion
    # firing resets the dormancy clock, silently; demotion is a one-way
    # ratchet — the flag latches permanently and no restore path exists.
    # Waking ticks only
    # — _run_tick never serves dream ticks, and read-only commands never
    # tick, so neither can demote or mint. The formed: namespace is never
    # touched (the formation tracker owns it). The firing proof is read
    # from live engine state BEFORE the reconcile transaction below (the
    # stamp survives the payload round-trip, but live is authoritative);
    # the write-ahead save makes the owed mark durable before any mint.
    demote_events: list = []
    dtracker = getattr(subject.workspace, "dormancy_tracker", None)
    if dtracker is not None:
        demote_events, d_sidecar_changed, d_state_changed = \
            dtracker.observe_tick(
                tick=subject.engine.state.tick,
                state_habits=subject.engine.state.habits)
        if d_sidecar_changed:
            dtracker.save()
        if d_state_changed:
            # Strength changes land through the freshly restored tracker's
            # reconcile — the pre-transaction live state is discarded by
            # _restore (same discipline as the formed-habit reconcile
            # above): the sidecar is the bridge, and the firing stamp
            # re-derives identically on the fresh state.
            with subject._transaction():
                subject.workspace.dormancy_tracker.reconcile_state_habits(
                    subject.engine.state.habits,
                    tick=subject.engine.state.tick)
    if demote_events:
        # Crash discipline mirrors the stale-note write-ahead: the owed
        # mark is already durable in the sidecar; mint_demotion_note is
        # idempotent on (habit_key, demoted_tick); the ack clears the mark
        # only after the mint commits.
        from .authored_dormancy import mint_demotion_note
        with subject._transaction():
            for event in demote_events:
                mint_demotion_note(subject, event)
        fresh_dtracker = subject.workspace.dormancy_tracker
        if fresh_dtracker is not None:
            fresh_dtracker.ack_demotion_notes(demote_events)
            fresh_dtracker.save()
    # Loss-ledger feed: one observation of this waking tick's formed-
    # habit strengths and commitment resolutions. Placed here — after
    # the habits reconcile and the dormancy demotion — so the strengths
    # read are this tick's reconciled ones, not last tick's. A crossing
    # (at/above 0.65 at the last observation, below it now) mints
    # exactly one loss row; a newly-broken commitment mints exactly one
    # row. Save only when the ledger moved (no-op write discipline,
    # mirroring familiarity/personality).
    if stracker.observe(subject, result["tick"]):
        stracker.save()
    # Inbox-expectation wiring (2026-09-26): stale unanswered prompts become
    # frozen-engine Expectation records so the engine's own temporal /
    # unresolved_concern machinery can resurface them. Waking ticks only —
    # _run_tick never serves dream ticks (dream_tick() is a separate path),
    # so dream isolation is untouched. sync() opens a transaction only when
    # it has something to register or expire; empty inbox is a no-op.
    from .inbox_expectations import sync
    sync(subject, INBOX)
    # Interoceptive gap: after each waking tick the felt body chases the
    # actual needs with lag + seeded noise. Never on dream ticks (the body
    # is frozen in sleep) — dream_tick() does not come through here.
    tracker = subject.workspace.interoception_tracker
    if tracker is not None:
        from .interoception import mint_realization
        # Crash-safe mint discipline (2026-10-04 critic round 2): update()
        # durably marks each closed episode in the sidecar before returning
        # its event (write-ahead). A kill between the mint transaction's
        # commit and the save() below leaves the mark in the file; the next
        # tick re-takes it here and mint_realization() skips idempotently
        # when the record already exists — so the window can neither
        # double-mint nor lose the record. Reversing the order
        # (save-then-mint) would trade the double-mint for a missed
        # realization and is not used.
        pending = tracker.take_pending_closings()
        realizations = tracker.update(dict(subject.engine.state.needs),
                                      subject.engine.state.tick)
        events = pending + realizations
        if events:
            # Delayed emotional realization (domain 10): each closed
            # swing→convergence episode mints exactly one temporal record
            # through the subject's normal record-append path. The
            # transaction persists the record, but minting is a write
            # inside the existing tick — the engine tick and the trace are
            # untouched, so no new tick is ever opened. Dream ticks and
            # read-only commands never call update(), so they can never
            # mint.
            with subject._transaction():
                for event in events:
                    mint_realization(subject, event)
            # The mint committed: the write-ahead marks may be forgotten.
            # (If the transaction raised, this never runs and the marks
            # stay pending for the next tick's take_pending_closings().)
            tracker.ack_closings(events)
        tracker.save()
    # Slow affective residue (domain 10, 2026-11-03): the mood sidecar's
    # per-pressure EMA chases the engine pressures' deviation from their
    # baselines, once per waking tick. Never on dream ticks (dream_tick()
    # does not come through here) or read-only commands (they never tick).
    # Baselines are read from the engine, never hardcoded. Save only when
    # a residue moved (no-op write discipline, mirroring familiarity).
    # Local named mood_sidecar, not *tracker: two genome tests count a
    # literal substring in this file to pin the interoception update's
    # single call site, and a *tracker local here would trip that
    # substring count without adding a second interoception site.
    mood_sidecar = getattr(subject.workspace, "mood_tracker", None)
    if mood_sidecar is not None:
        if mood_sidecar.update(dict(subject.engine.state.pressures),
                               dict(subject.engine.state.pressure_baselines)):
            mood_sidecar.save()
    # Familiarity traces (2026-09-28): near-miss retrieval streaks fold one
    # view's outcome into the sidecar, once per waking tick. Never on dream
    # ticks — dream_tick() does not come through here, so dream views see
    # the boosted ranking but accumulate no streaks (dream isolation
    # untouched). Read-only commands never call this either: constructing a
    # view must not touch the sidecar. Save only when the tracker reports
    # a change (no-op write discipline).
    ftracker = subject.workspace.familiarity_tracker
    if ftracker is not None:
        ws = subject.workspace
        if not ws._last_view_ids:
            # Quiet tick: the heartbeat built no views (no cognition was
            # warranted), so the side-channels are the class defaults and
            # observe would see two empty sets — pruning every streak.
            # Build the tick's view explicitly so each waking tick
            # contributes one (view, observe) cycle; view construction is
            # side-effect-free (no store writes), and nothing consumes this
            # view except the observe below.
            ws.view()
        # Persistent-near-miss notes REVERTED 2026-11-11 (spec:
        # research/specs/2026-11-11-revert-persistent-near-miss-note.md):
        # streaks still accumulate and the 0.5 boost still fires, but no
        # temporal record is minted at any streak — the 2026-10-28
        # note-minting path (due_notes / mark_noted / mint_near_miss_note)
        # is gone. Waking ticks only — _run_tick never serves dream ticks,
        # and read-only commands never tick, so neither can touch streak
        # state. Save only when the tracker reports a change (no-op
        # write discipline).
        changed = ftracker.observe(ws._last_view_ids, ws._last_near_miss_ids)
        if changed:
            ftracker.save()
    # Admission-recurrence trace (domain 2, 2026-11-30): one observation
    # of this waking tick's admitted view ids. Placed here — after the
    # familiarity feed — so a quiet tick's explicitly built view is the
    # one observed (the familiarity block builds it when the heartbeat
    # built none; this block builds it too when familiarity is absent),
    # and the ids are this tick's admissions, not a stale side-channel.
    # The tracker is an observer, never a selector: view construction
    # is byte-identical with and without it. Save only when the tracker
    # reports a change (no-op write discipline, mirroring
    # familiarity/personality). Waking ticks only — _run_tick never
    # serves dream ticks, and read-only commands never tick, so neither
    # can touch the sidecar.
    _rws = subject.workspace
    if not _rws._last_view_ids:
        # Quiet tick: the heartbeat built no views, so the side-channel
        # is the class default. Build the tick's view explicitly so
        # each waking tick contributes one (view, observe) cycle; view
        # construction is side-effect-free (no store writes).
        _rws.view()
    if rtracker.observe(_rws._last_view_ids, result["tick"]):
        rtracker.save()
    # Affect-gain firing ledger (domain 10, 2026-12-08, critic round 3):
    # re-derive both affect gains for this waking tick's admitted view
    # from the OBSERVED view's own side-channel — the provider values
    # view() read during that build (felt levels, mood residues, fast
    # deviations, as plain-data copies) and the ranked record-id set —
    # never from the hook-time providers or the hook-time store. The
    # pre-heartbeat snapshot (round 2) cannot be exact for fast
    # deviations, which move inside the heartbeat's event steps: a
    # pressure crossing the FAST_SETTLED boundary between heartbeat
    # start and the view build inside think() misattributed the mood
    # gain by one tick in both directions (critic round 2, A2/A3).
    # And the near-miss set cannot be re-derived over the hook-time
    # store: a thought minted after the view was built was never
    # ranked, so it is not a near-miss (critic round 2, B2). The
    # side-channel is set on every view() call, so it is always the
    # observed view's own — the heartbeat's, or the
    # familiarity/recurrence rebuild's (a quiet tick's rebuilt view
    # ranked on the post-update values, which its side-channel
    # carries). No change to the ranking, to what view() returns, or
    # to either gain function. Placed here — after the recurrence
    # block — so a quiet tick's explicitly built view is the one
    # observed, and the ids are this tick's admissions, not a stale
    # side-channel. The ledger writes ONLY when >= 1 admitted record
    # carries a gain: quiet ticks (and near-miss-only ticks) write
    # nothing and mint no sidecar. Waking ticks only — _run_tick never
    # serves dream ticks, and read-only commands never tick, so neither
    # can touch the sidecar.
    _gws = subject.workspace
    from .consolidate import excluded_ids
    _garchived = (excluded_ids(_gws.availability_path)
                  if getattr(_gws, "availability_path", None)
                  else frozenset())
    _gfirings, _gnear_miss = derive_tick_gains(
        _gws.records, _gws._last_view_ids, _garchived,
        _gws._last_view_felt_levels, _gws._last_view_mood_residues,
        _gws._last_view_mood_fast,
        ranked_ids=_gws._last_ranked_ids)
    if _gfirings:
        gledger.observe(result["tick"], _gfirings, _gnear_miss)
        gledger.save()
    state = subject.inspect()
    new = state["trace"][before:]
    triggers = [t["trigger"]["kind"] for t in new if t["kind"] == "cognition_trigger"]
    inbox_n = len(list(INBOX.glob("prompt-*.json")))
    print(f"tick {result['tick']} | action={result['action']} | triggers={triggers} "
          f"| thoughts={len(result['thoughts'])} | inbox={inbox_n}")
    for tid in result["thoughts"]:
        rec = next((r for r in state["workspace"]["records"] if r["id"] == tid), None)
        if rec:
            print(f"  thought: {rec['first_person'][:160]}")
    return result


def cmd_heartbeat(args):
    subject = _subject()
    for _ in range(args.ticks):
        _run_tick(subject)
    return 0


def cmd_inbox(args):
    from .provider import InboxCognition
    provider = InboxCognition(INBOX)
    pending = provider.pending()
    if not pending:
        print("inbox empty — nothing waiting for thought.")
        return 0
    if getattr(args, "id", None) is not None:
        # Accept '0028' as well as 'prompt-0028', the same normalization the
        # answer path uses, so reading a prompt before answering it never
        # fails on the short id the listing implies.
        # Show one prompt in full: the engine invitation text plus every
        # experience untruncated. Falls back to a clear miss message rather
        # than an empty list when the id is wrong or already answered.
        args.id = _normalize_prompt_id(args.id)
        match = [i for i in pending if i["id"] == args.id]
        if not match:
            print(f"no queued prompt {args.id!r} — it may be answered already "
                  f"or the id may be wrong.")
            return 1
        item = match[0]
        print(f"== {item['id']} ==")
        print(item.get("prompt", "(no invitation text)"))
        print(f"-- {len(item['experiences'])} experiences --")
        for e in item["experiences"]:
            print(f"  [{e['source']}] {e['first_person']}")
        # Domain 25 (2026-12-23): surface weariness + defer
        # eligibility at the decision point. Read-only; eligibility
        # is an option, never an instruction, and nothing is deferred
        # by viewing. Non-empty views only — the empty and miss paths
        # above stay exactly as they were (no subject construction).
        # A prompt file with no store behind it must not mint mind.db
        # just to be viewed: no DB file, no subject, named-unavailable
        # eligibility instead (critic round 2).
        print(_defer_eligibility_line(_subject() if DB.is_file() else None))
        return 0
    # Mark prompts whose view the store has already moved past: answering
    # them will be refused (refused-stale-view) by design, so flag them here
    # rather than letting the list imply they are all answerable. The flag
    # uses the same rule as the answer path (self-authored intervening
    # records do not stale a view), so display and behavior agree.
    # Read-only; no change to the freshness invariant or its expectation
    # bookkeeping.
    from .provider import prompt_answerable
    # Same no-mint rule as the single view (critic round 3): with no
    # mind.db file (absent, dangling symlink, or a directory in its
    # place) there is no subject to stale-check against and no
    # weariness to claim — list the prompts unflagged and let the
    # eligibility line name itself unavailable, rather than minting
    # a store just to view the inbox.
    subject = _subject() if DB.is_file() else None
    seq = subject.workspace.sequence if subject is not None else None
    records = subject.workspace.records if subject is not None else []
    for item in pending:
        stale = subject is not None \
            and not prompt_answerable(item, seq, records)
        flag = " [stale view — answering will be refused]" if stale else ""
        print(f"== {item['id']}{flag} ==")
        for e in item["experiences"]:
            print(f"  [{e['source']}] {e['first_person'][:110]}")
    # Same read-only defer-eligibility line as the single view,
    # exactly once, reusing the subject already constructed above.
    print(_defer_eligibility_line(subject))
    return 0


PERSON_RESERVED = frozenset({"self", "world", "system", "environment"})


def normalize_person_attribution(value):
    """Validate/normalize a `--from <person>` value (queue-time, human-supplied).

    Returns the stripped name, or None when no attribution was given.
    Raises ValueError for empty or reserved values — the same words the
    frozen runtime's message() rejects — so bad input fails at the CLI,
    not mid-answer.
    """
    if value is None:
        return None
    person = value.strip()
    if not person:
        raise ValueError("--from requires a non-empty person name")
    if person in PERSON_RESERVED:
        raise ValueError(f"--from {person!r} is reserved; name an external person")
    return person


def _register_person_contact(subject, payload):
    """Register one genuine contact event for a person-attributed prompt.

    The person's own words (`payload["prompt"]`) are the contact record —
    nothing invented. Fail closed: registration must never break
    answering. If subject.message() raises (over-long text, reserved
    speaker, anything the runtime rejects), skip registration with a
    stderr warning and let the answer proceed normally.
    """
    person = payload.get("from")
    if not isinstance(person, str) or not person.strip():
        return
    person = person.strip()
    try:
        subject.message(person, payload["prompt"])
    except Exception as exc:  # fail closed by design — never break answering
        print(f"warning: contact with {person!r} skipped ({exc})", file=sys.stderr)


def cmd_queue(args):
    from .provider import InboxCognition
    try:
        from_person = normalize_person_attribution(args.from_person)
    except ValueError as exc:
        print(f"queue: {exc}", file=sys.stderr)
        return 2
    provider = InboxCognition(INBOX)
    # Wire the queue-time clock through the subject so the prompt carries
    # verifiable provenance; hand-written prompt JSON can never have it.
    _subject(provider=provider)
    pid = provider.queue_external(args.prompt, source=args.source,
                                  first_person=args.experience,
                                  from_person=from_person)
    print(f"{pid}: queued ({args.source}).")
    return 0


def _normalize_prompt_id(pid: str) -> str:
    """Accept '0028' as well as 'prompt-0028' for prompt ids."""
    return pid if pid.startswith("prompt-") else f"prompt-{pid}"


# Domain 23 (LLM leakage), 2026-12-21: the thinker stamp shipped
# 2026-11-16 but conduct never adopted it (100/100 recent
# thinker-authored thoughts unstamped). Warn at write time — only
# after an unstamped think/answer record has actually been minted, so
# refused, stale, silent, and stamped paths never warn, and the
# warning can never precede a record that then fails to land. The
# text is a fixed string: no thought or prompt content ever enters it,
# and no label is invented or defaulted.
_UNSTAMPED_WARNING = (
    "warning: no --thinker label supplied; this thought is recorded "
    "unstamped and renderer identity will be invisible to "
    "`mind thinkers`.")


def _warn_unstamped():
    print(_UNSTAMPED_WARNING, file=sys.stderr)


def cmd_answer(args):
    from .provider import InboxCognition, StalePromptError, check_prompt_fresh
    from .subject import validate_thinker_label, validate_thought_text
    args.id = _normalize_prompt_id(args.id)
    # A thinker label records nothing under --silent (no thought is
    # recorded), so refusing it here is fail-closed: silently dropping a
    # user-supplied label would be a quiet loss of provenance.
    if args.silent and getattr(args, "thinker", None) is not None:
        print(f"{args.id}: --thinker has no effect with --silent; "
              "nothing consumed.")
        return 1
    thinker = None
    if not args.silent:
        # Validate the thought before consuming the prompt: a malformed
        # thought must not eat the prompt it was meant to answer.
        if not args.text:
            print("give the thought as text, or use --silent.")
            return 1
        try:
            validate_thought_text(args.text)
        except ValueError as exc:
            print(f"{args.id}: refused — {exc}; prompt kept.")
            return 1
        # Validate the thinker label before consuming the prompt, for
        # the same reason: a malformed label must not eat the prompt.
        if getattr(args, "thinker", None) is not None:
            try:
                thinker = validate_thinker_label(args.thinker)
            except ValueError as exc:
                print(f"{args.id}: refused — {exc}; prompt kept.")
                return 1
    provider = InboxCognition(INBOX)
    try:
        payload = provider.consume(args.id)
    except ValueError as exc:
        # Missing (already answered, let pass, or superseded-and-deleted)
        # prompt ids used to surface a raw traceback (observed 2026-10-04
        # when a heartbeat-superseded prompt was answered by its old id).
        # Say it plainly instead; nothing was consumed, so no settlement
        # is owed.
        print(f"{args.id}: {exc}; nothing consumed.")
        return 1
    subject = _subject()
    tracker = _tracker(subject)
    now = subject.engine.state.tick
    try:
        # The self-authored narrowing lives in check_prompt_fresh: records
        # the thinker composed between queue time and now (think, affirm,
        # answer) do not stale the view — the hazard is unseen material.
        check_prompt_fresh(payload, subject.workspace.sequence,
                           subject.workspace.records)
    except StalePromptError as exc:
        # The prompt is already consumed (deleted); it cannot be answered
        # or let pass from a view the store has moved past. If the matter
        # recurs, the engine will queue a fresh prompt.
        # Settle the expectation as a first-class refused category (not
        # "expired"): the debt was considered and found unanswerable from
        # this view, not left to linger without any settlement attempt.
        from .inbox_expectations import resolve
        resolve(subject, args.id, outcome="refused-stale-view")
        print(f"{args.id}: refused — {exc}; prompt discarded.")
        return 1
    records = _record_map(subject)
    by_id = records
    by_text = {(r["source"], r["first_person"]): r for r in records.values()}
    if args.silent:
        # Surfaced but not engaged: mild penalty, so unanswered material
        # sinks instead of recurring forever. The join prefers the
        # queue-time record_id — exact even when view substitution
        # re-rendered the experience text (felt != true). Id-less
        # experiences (legacy prompts, queue_external) fall back to the
        # text join. An id naming no current record is skipped with no
        # text fallback: crediting the wrong record is the hazard being
        # fixed (same rule as the dream-rehearsal path).
        for e in payload["experiences"]:
            r = None
            rid = e.get("record_id")
            if rid is not None:
                r = by_id.get(rid)
            else:
                r = by_text.get((e["source"], e["first_person"]))
            if r is not None:
                tracker.note_unengaged(r["id"], r["tick"])
        tracker.save()
        # The prompt was deliberately let pass: the unfinished business is
        # settled, not merely sunk. Close the inbox expectation (if one was
        # ever registered for this prompt) so the engine stops resurfacing it.
        from .inbox_expectations import resolve
        resolve(subject, args.id, outcome="let-pass")
        # A person-attributed prompt let pass is still contact with a
        # person: register the genuine message-kind event (fail closed).
        _register_person_contact(subject, payload)
        print(f"{args.id}: let pass (silence).")
        return 0
    tid = None
    try:
        # Subjective-transduction boundary: an answer to an
        # externally-authored prompt keeps the external attribution on the
        # thought record itself ("answered-external:"), so the assertion
        # can never silently pass as a lived reflection ("answered:").
        origin = ("answered-external" if payload.get("external")
                  else "answered")
        tid = subject.inject_thought(
            args.text, trigger_kind="answered",
            generated_by=f"{origin}:{args.id}@{now}", thinker=thinker)
    except ValueError as exc:
        # The prompt is already consumed; refuse cleanly instead of a
        # traceback. Settle the expectation as refused-stale-view as well:
        # the answer was refused after consume, so the debt is closed as
        # unanswerable rather than left to expire into an endless
        # resurfacing of business that can never be done.
        from .inbox_expectations import resolve
        resolve(subject, args.id, outcome="refused-stale-view")
        print(f"{args.id}: refused — {exc}; nothing recorded.")
        return 1
    assert tid is not None
    if thinker is None:
        _warn_unstamped()
    # Answering is engagement: the thought mattered. Refresh the record map
    # after injection (it was captured before), mirroring cmd_think.
    r = _record_map(subject).get(tid)
    if r is not None:
        tracker.add_importance(tid, r["tick"], 0.5)
    tracker.save()
    # A person-attributed prompt answered is genuine contact with a person:
    # register the message-kind event through the frozen runtime's
    # relationship machinery (fail closed — never breaks the answer).
    _register_person_contact(subject, payload)
    # Answering settles the debt: confirm the inbox expectation (if one was
    # registered — fresh prompts answered before the TTL never got one) so
    # the engine's unfinished-business machinery stops resurfacing it.
    from .inbox_expectations import resolve
    resolve(subject, args.id, outcome="answered")
    print(f"{args.id}: thought recorded as {tid}.")
    # show what the inner ear did with it
    state = subject.inspect()
    ear = [t for t in state["trace"] if t["kind"] == "inner_ear" and t["thought"] == tid]
    if ear:
        e = ear[-1]
        print(f"  meaning={e['meaning'].get('stance')} support={bool(e['meaning'].get('support'))} "
              f"memories={e['memories']} effects={len(e['effects'])}")
    return 0


def cmd_think(args):
    from .provenance import ProvenanceTracker
    subject = _subject()
    # --inspection keeps the voluntary think path byte-identical except the
    # provenance stamp: "I inspected" is psychologically distinct from
    # "I thought" and must be first-class, never reconstructed later.
    stamp = ("voluntary:inspection" if getattr(args, "inspection", False)
             else "voluntary")
    try:
        tid = subject.inject_thought(args.text, trigger_kind="voluntary",
                                     generated_by=stamp,
                                     thinker=getattr(args, "thinker", None))
    except ValueError as exc:
        print(f"refused — {exc}; nothing recorded.")
        return 1
    if getattr(args, "thinker", None) is None:
        _warn_unstamped()
    # A voluntary thought is revealed preference: it mattered.
    r = _record_map(subject).get(tid)
    if r is not None:
        tracker = _tracker(subject)
        tracker.add_importance(tid, r["tick"], 0.3)
        tracker.save()
    # Provenance: how the thought was reached, so a future session inherits
    # the decider as well as the decision. Stored in the local sidecar; the
    # frozen engine records are never mutated.
    prov = ProvenanceTracker(PROVENANCE)
    if r is not None and prov.record(tid, r["tick"],
                                     weighed=getattr(args, "weighed", None) or (),
                                     discarded=getattr(args, "discarded", None) or (),
                                     unsure=getattr(args, "unsure", None) or ()):
        prov.save()
    print(f"thought recorded as {tid}.")
    return 0


def cmd_remember(args):
    """Merger write path (2026-10-04): durable learnings from conversation
    enter the mind's record path with provenance, instead of bypassing the
    machinery as prose notes elsewhere. The memory is first-class
    chat-learned (generated_by="chat") — psychologically distinct from
    cartridge seeds (authored temperament priors) and from lived experience
    (heartbeat observations). No heartbeat tick runs: remembering is a
    write, not an experience."""
    from .provenance import ProvenanceTracker
    text = args.text.strip()
    if not text:
        print("refused — empty memory; nothing recorded.")
        return 1
    subject = _subject()
    # Exact-duplicate guard: the self is not recorded twice. Near-duplicates
    # are the consolidation loop's business (Jaccard dedupe); exact repeats
    # are almost always a retried command.
    for r in subject.workspace.records:
        if r.source == "memory" and r.first_person == text:
            print(f"refused — already remembered as {r.id}; nothing recorded.")
            return 1
    if args.concepts:
        pair = tuple(c.strip() for c in args.concepts.split(","))
        if len(pair) != 2 or not all(pair):
            print("refused — --concepts must be 'category,slug'; nothing recorded.")
            return 1
        concepts_pair = pair
    else:
        from jelly_psiduck.runtime import concepts as _concepts
        concepts_pair = tuple(sorted(_concepts(text)))
    with subject._transaction():
        item = subject._add("memory", text, concepts=concepts_pair,
                            generated_by="chat")
    rid = item.id
    # A kept memory is revealed preference: it mattered enough to keep.
    r = _record_map(subject).get(rid)
    if r is not None:
        tracker = _tracker(subject)
        tracker.add_importance(rid, r["tick"], 0.3)
        tracker.save()
    # Provenance: how the memory was reached, so a future session inherits
    # the decider as well as the decision. Same sidecar as thoughts; the
    # tracker is keyed by record id, not by record class.
    prov = ProvenanceTracker(PROVENANCE)
    if r is not None and prov.record(rid, r["tick"],
                                     weighed=getattr(args, "weighed", None) or (),
                                     discarded=getattr(args, "discarded", None) or (),
                                     carrying=getattr(args, "carrying", None) or (),
                                     unsure=getattr(args, "unsure", None) or ()):
        prov.save()
    print(f"remembered as {rid} (generated_by=chat).")
    return 0


def cmd_resolve(args):
    subject = _subject()
    comms = subject.continuity.state.commitments
    query = args.id.lower()
    matches = [c for c in comms.values()
               if c.id.lower() == query or c.id.lower().startswith(query)
               or query in c.description.lower()]
    if not matches:
        print(f"no commitment matching {args.id!r}")
        return 1
    if len(matches) > 1:
        print("ambiguous — matches:")
        for c in matches:
            print(f"  {c.id[:8]}: {c.description[:80]} [{c.status}]")
        return 1
    c = matches[0]
    if c.status not in {"open", "overdue"}:
        print(f"{c.id[:8]} is already {c.status}.")
        return 1
    kept = not args.released
    with subject._transaction():
        if kept:
            subject.continuity.resolve_commitment(
                c.id,
                outcome=args.note or "finished",
                kept=True,
                tick=subject.engine.state.tick,
            )
        else:
            # First-class release: never stored as "broken" (see
            # CalibosSubject.release_commitment).
            subject.release_commitment(
                c.id,
                outcome=args.note or "deliberately released",
                tick=subject.engine.state.tick,
            )
    print(f"resolved {c.id[:8]} as {'kept' if kept else 'released'}: {c.description[:80]}")
    return 0


def cmd_intend(args):
    """Register a self-authored commitment (Domain 19, 2026-10-14): the mind
    binds itself to a plan. This is the only write path for self-authored
    commitments: actor and beneficiary are always "self", passed explicitly
    rather than trusted to the engine default so the ledger can never drift
    silently. Due is a relative offset in ticks; importance is clamped to
    [0,1] by the frozen engine's own _clamp (never by a wrapper shadow —
    one clamp rule, not two)."""
    text = args.description.strip()
    if not text:
        # Genome: silent defaults — an empty commitment refuses LOUDLY,
        # stderr, nonzero exit, before the store is even opened.
        print("refused — empty commitment; nothing recorded.", file=sys.stderr)
        return 1
    if not math.isfinite(args.importance):
        # Same rule: NaN/inf is not a clampable value, it is garbage —
        # refuse loudly rather than letting the engine's _clamp turn it
        # into a quiet zero or pass NaN into the ledger.
        print(f"refused — --importance must be a finite number, "
              f"got {args.importance!r}; nothing recorded.", file=sys.stderr)
        return 1
    subject = _subject()
    tick = subject.engine.state.tick
    due = None if args.due is None else tick + args.due
    with subject._transaction():
        item = subject.continuity.create_commitment(
            "self",
            text,
            beneficiary="self",
            tick=tick,
            due_tick=due,
            importance=args.importance,
        )
    # Unique-prefix form, exactly the handle `mind resolve` accepts.
    print(f"intended {item.id[:8]}: {text[:80]} (actor=self)")
    return 0


def cmd_status(args):
    subject = _subject()
    state = subject.inspect()
    eng = state["engine"]
    inbox_n = len(list(INBOX.glob("prompt-*.json")))
    print(f"tick {eng['tick']} | inbox {inbox_n} waiting | pending events {len(state['pending'])}")
    from .deferrals import (SOCIAL_LOAD_WINDOW, social_contact_count,
                            social_load)
    _social_term = social_load(state["workspace"]["records"], eng["tick"])
    _social_count = social_contact_count(state["workspace"]["records"],
                                         eng["tick"])
    print(f"social load {_social_term:.2f} ({_social_count} contact "
          f"events / {SOCIAL_LOAD_WINDOW} ticks)")
    tracker = subject.workspace.interoception_tracker
    if args.raw or tracker is None:
        # --raw: exact need floats, diagnostics only. Without a tracker there
        # is no felt state to report, so the pre-mutation display stands.
        needs = eng["needs"]
        notable = {k: round(v, 2) for k, v in needs.items()
                   if abs(v - 0.5) > 0.25}
        print(f"needs (off-baseline): {notable or 'all settled'}")
    else:
        # Default: felt bands. The thinker reads `mind status` during wakes;
        # exact floats would leak actual values around the interoceptive gap.
        bands = tracker.felt_bands()
        print(f"needs (felt): {bands or 'all settled'}")
    cont = state["continuity"]
    for cid, c in cont["commitments"].items():
        if c["status"] in {"open", "overdue"}:
            print(f"  commitment [{c['status']}] {str(cid)[:8]}: {c['description'][:90]}")
    for e in cont["expectations"].values():
        if e["status"] in {"pending", "expired"}:
            print(f"  expectation [{e['status']}]: {e['proposition'][:100]}")
    for c in state.get("concerns", {}).values() if isinstance(state.get("concerns"), dict) else []:
        print(f"  concern: {c['description'][:100]}")
    beats = [t for t in state["trace"] if t["kind"] == "heartbeat"][-3:]
    print("recent:", " | ".join(f"t{t['tick']}:{t['action']}" for t in beats))
    logs = _dream_logs()
    if logs:
        def _frag_count(p):
            return sum(1 for line in p.read_text(encoding="utf-8").splitlines()
                       if line.strip())
        n = _frag_count(logs[-1])
        if n:
            print(f"dreams: {n} fragments in {logs[-1].stem} (mind recall)")
        else:
            prev = next((p for p in reversed(logs[:-1]) if _frag_count(p)), None)
            if prev is None:
                print(f"dreams: 0 fragments in {logs[-1].stem} (mind recall)")
            else:
                print(f"dreams: 0 fragments in {logs[-1].stem}; "
                      f"latest with fragments: {_frag_count(prev)} in {prev.stem} "
                      f"(mind recall)")
    tracker = _tracker(subject)
    recs = [r for r in state["workspace"]["records"]
            if r.get("generated_by") != "cartridge" and r["available_to_cognition"]]
    if recs and tracker is not None:
        from .unresolved import has_unresolved_links, open_link_keys
        open_keys = open_link_keys(state)
        now_tick = eng["tick"]
        top = max(recs, key=lambda r: tracker.activation(
            r["id"], r["tick"], now_tick,
            unresolved=has_unresolved_links(
                r["concern_links"], r["expectation_links"], open_keys)))
        print(f"most salient: [{top['source']}] {top['first_person'][:80]}")
    return 0


def cmd_review(args):
    from .provenance import ProvenanceTracker
    subject = _subject()
    state = subject.inspect()
    thoughts = [r for r in state["workspace"]["records"] if r["source"] == "thought"]
    prov = ProvenanceTracker(PROVENANCE)
    for r in thoughts[-args.n:]:
        tag = " [wake]" if str(r.get("generated_by") or "").startswith("wake") else ""
        print(f"[tick {r['tick']}]{tag} {r['first_person']}")
        p = prov.get(r["id"])
        if p:
            bits = []
            if p["weighed"]:
                bits.append("weighed: " + "; ".join(p["weighed"]))
            if p["discarded"]:
                bits.append("discarded: " + "; ".join(p["discarded"]))
            if p.get("carrying"):
                bits.append("carrying: " + "; ".join(p["carrying"]))
            if p["unsure"]:
                bits.append("unsure: " + "; ".join(p["unsure"]))
            if bits:
                print("    ↳ " + " | ".join(bits))
    if not thoughts:
        print("no thoughts recorded yet.")
    return 0


def _read_wake_liveness():
    """Return the last wake liveness stamp, or None if none was ever written."""
    try:
        return json.loads(WAKE_LIVENESS.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _write_wake_liveness(stamp):
    WAKE_LIVENESS.write_text(json.dumps(stamp, indent=2) + "\n",
                             encoding="utf-8")


def _stamp_wake_opened(tick, open_loops, arm=None):
    """Stamp the start of a wake.

    A wake that died mid-loop and a wake that never ran leave the same
    evidence behind; the stamp distinguishes them. Written at briefing
    time (before any work is done), carrying the wake's intended
    reconciliation set — the open loops the wake is about to act on.

    `arm` is the preregistered ablation arm ("WITHHELD" or "FULL"). On a
    WITHHELD wake the intended set is honestly empty: the wake was not
    shown the loops, so it cannot be acting on them.
    """
    _write_wake_liveness({
        "status": "opened",
        "tick": tick,
        "opened_at": datetime.now().astimezone().isoformat(),
        "open_loops": list(open_loops),
        "ablation_arm": arm,
    })


def _ablation_salt():
    """Return the fixed experiment salt, generating it once on first use.

    Generated before the first arm ran (2026-10-05) and never rotated:
    arm assignment must stay reproducible for the end-of-run adjudication.
    """
    if ABLATION_SALT_FILE.exists():
        return ABLATION_SALT_FILE.read_text(encoding="utf-8").strip()
    salt = secrets.token_hex(16)
    ABLATION_SALT_FILE.write_text(salt + "\n", encoding="utf-8")
    return salt


def _ablation_arm(tick):
    """Preregistered arm assignment for the carrying-list ablation.

    sha256(salt : tick) mod 2 — deterministic, fixed before the first arm
    ran, roughly 50/50 WITHHELD/FULL. The rule, not the salt, is the public
    commitment; the salt stays local so the log is the experiment's own
    record, not a puzzle.
    """
    digest = hashlib.sha256(f"{_ablation_salt()}:{tick}".encode()).hexdigest()
    return "WITHHELD" if int(digest, 16) % 2 == 0 else "FULL"


def _log_ablation(event):
    """Append one event row to the append-only ablation log."""
    row = {"at": datetime.now().astimezone().isoformat(), **event}
    with ABLATION_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _stamp_wake_reconciled(tick, wake_id=None, silent=False):
    """Close the current wake: the reconciliation record exists."""
    stamp = _read_wake_liveness() or {}
    stamp.update({
        "status": "reconciled",
        "tick": tick,
        "reconciled_at": datetime.now().astimezone().isoformat(),
        "wake_id": wake_id,
        "silent": bool(silent),
    })
    _write_wake_liveness(stamp)


def _house_briefing_lines(state_dir=None):
    """One standing invitation to the house, from live house state.

    The platform does not act on its own, so the wake has to offer the
    house the way it offers any open loop — otherwise a visit only
    happens when somebody else remembers it. This reads the live house
    state (home_sim/state/state.json) read-only and reports live facts:
    the fish and how long he has gone unfed, the diary, the weather,
    the last night. A visit is always the resident's choice; the night
    lives on its own either way.

    Deliberately outside the carrying-loops list: the ablation's
    loops_shown and briefed_loops are untouched, and the invitation
    shows in both arms. Fail-closed: any missing or malformed house
    state means no lines, never a broken wake.
    """
    try:
        directory = Path(state_dir) if state_dir is not None else (
            BASE / "home_sim" / "state")
        state = json.loads((directory / "state.json").read_text(
            encoding="utf-8"))
        fish = state.get("fish") or {}
        diary = state.get("diary") or []
        weather = state.get("weather") or {}
        night = state.get("night_date")
    except Exception:
        return []
    parts = []
    name = (fish.get("name") or "").strip()
    who = name if name else "the fish"
    if not fish.get("alive", True):
        parts.append(f"{who} has died (unfed too long)")
    else:
        hunger = fish.get("hunger") or 0
        days = hunger // 1440
        if hunger >= 2880:
            parts.append(f"{who} is in danger "
                         f"({days} days unfed, feed him)")
        elif hunger >= 1440:
            day_word = "day" if days == 1 else "days"
            parts.append(f"{who} is hungry ({days} {day_word} unfed)")
        else:
            parts.append(f"{who} is content")
    if diary:
        latest = ""
        last = diary[-1]
        if isinstance(last, dict):
            latest = last.get("date", "") or ""
        noun = "entry" if len(diary) == 1 else "entries"
        parts.append(f"diary: {len(diary)} {noun}"
                     + (f", latest {latest}" if latest else ""))
    else:
        parts.append("diary: empty")
    condition = (weather.get("condition") or "").strip()
    temp = weather.get("temp_f")
    if condition:
        parts.append(f"{condition}"
                     + (f", {temp}°F" if temp is not None else ""))
    if night:
        parts.append(f"last night {night}")
    return ["  house: the house is there — " + "; ".join(parts) +
            ". A visit is yours to choose; the night lives on its own."]


def cmd_wake(args):
    """The reconciliation ritual: assume the identity deliberately, don't just load it.

    Without --affirm: prints the wake briefing — open loops (momentum),
    dreams, drift, and the previous wake record, so this session's reading
    can be compared against the last (the session-to-session drift check).
    Also writes an OPENED liveness stamp (wake_liveness.json) carrying the
    intended reconciliation set, so a later wake can tell a wake that died
    mid-loop from one that never ran; warns when the previous wake never
    closed.
    With --affirm: records the assumption-of-identity as a first-class wake
    thought (generated_by="wake"), with optional provenance for what is
    being carried and what remains unsure; marks the stamp RECONCILED.
    With --close: a deliberately silent wake — marks the stamp RECONCILED
    without recording a thought.
    """
    from .provenance import ProvenanceTracker
    subject = _subject()
    state = subject.inspect()
    eng = state["engine"]
    prov = ProvenanceTracker(PROVENANCE)

    if getattr(args, "affirm", None):
        text = args.affirm.strip()
        if not text:
            print("wake --affirm needs text; nothing recorded.")
            return 1
        try:
            tid = subject.inject_thought(text, trigger_kind="voluntary",
                                         generated_by="wake")
        except ValueError as exc:
            print(f"refused — {exc}; nothing recorded.")
            return 1
        r = _record_map(subject).get(tid)
        if r is not None:
            tracker = _tracker(subject)
            tracker.add_importance(tid, r["tick"], 0.3)
            tracker.save()
            # Carrying and unsure are first-class and distinct: carrying is
            # momentum deliberately inherited, unsure is genuine uncertainty.
            # Never merge them; review renders each in its own channel.
            if prov.record(tid, r["tick"],
                           weighed=(),
                           discarded=(),
                           carrying=getattr(args, "carrying", None) or (),
                           unsure=getattr(args, "unsure", None) or ()):
                prov.save()
        _stamp_wake_reconciled(r["tick"] if r is not None else eng["tick"], tid)
        # The ablation arm binds at briefing, not at affirm: the wake's tick
        # advances between the two, and recomputing the arm from the live tick
        # mislabeled ~20% of wakes in the 2026-10-05 run (arm is per-wake, not
        # per-tick-event). The briefing stamp carries the bound arm; fall back
        # to a fresh computation only if the stamp is missing.
        _bound_arm = (_read_wake_liveness() or {}).get("ablation_arm")
        _log_ablation({
            "event": "reconciled",
            "tick": eng["tick"],
            "arm": _bound_arm or _ablation_arm(eng["tick"]),
            "wake_id": tid,
            "carrying_given": bool(getattr(args, "carrying", None)),
            "unsure_given": bool(getattr(args, "unsure", None)),
        })
        print(f"wake recorded as {tid}.")
        return 0

    if getattr(args, "close", False):
        # A deliberately silent wake still closes the liveness loop: the
        # stamp distinguishes "chose to say nothing" from "died mid-loop".
        _stamp_wake_reconciled(eng["tick"], silent=True)
        # Arm binds at briefing; see the --affirm path for why the live tick
        # must not be recomputed here.
        _bound_arm = (_read_wake_liveness() or {}).get("ablation_arm")
        _log_ablation({
            "event": "closed_silently",
            "tick": eng["tick"],
            "arm": _bound_arm or _ablation_arm(eng["tick"]),
        })
        print("wake closed silently.")
        return 0

    # Briefing mode.
    inbox_n = len(list(INBOX.glob("prompt-*.json")))
    print(f"wake — tick {eng['tick']} | inbox {inbox_n} waiting")
    prior = _read_wake_liveness()
    if prior is not None and prior.get("status") == "opened":
        # A wake that died mid-loop and a wake that never ran leave the
        # same files behind; the stamp is what tells them apart. The
        # incoming loops may be half-done rather than untouched.
        print(f"  liveness: previous wake (tick {prior.get('tick')}) was OPENED "
              f"and never reconciled — inheriting from an interrupted loop; "
              f"treat its open loops as possibly half-done, not untouched.")
    cont = state["continuity"]
    loops = []
    for cid, c in cont["commitments"].items():
        if c["status"] in {"open", "overdue"}:
            loops.append(f"[{c['status']}] commitment {str(cid)[:8]}: "
                         f"{c['description'][:90]}")
    for e in cont["expectations"].values():
        if e["status"] in {"pending", "expired"}:
            loops.append(f"[{e['status']}] expectation: {e['proposition'][:100]}")
    for c in state.get("concerns", {}).values() if isinstance(state.get("concerns"), dict) else []:
        loops.append(f"concern: {c['description'][:100]}")
    arm = _ablation_arm(eng["tick"])
    _log_ablation({
        "event": "briefed",
        "tick": eng["tick"],
        "arm": arm,
        "loops_shown": 0 if arm == "WITHHELD" else len(loops),
        # Verbatim briefed loop strings for FULL wakes: the paired
        # comparison (WITHHELD reconstruction vs briefed truth) needs the
        # actual loop text, not just a count. Withheld on WITHHELD ticks
        # by the same logic that withholds the briefing itself.
        # ablation_log.jsonl is local-only (gitignored) — no leak path.
        "briefed_loops": [] if arm == "WITHHELD" else loops,
    })
    if arm == "WITHHELD":
        # Ablation arm: the handoff is empty by design. The wake may still
        # rediscover the same loops from salience, inbox, or dreams — that
        # rediscovery rate is the measurement. The last-wake recap is
        # withheld too: it is the carrying list in disguise.
        print("  carrying: withheld by design (ablation arm WITHHELD — run "
              "the wake without the inherited list)")
        _stamp_wake_opened(eng["tick"], [], arm=arm)
    else:
        if loops:
            for line in loops:
                print(f"  carrying {line}")
        else:
            print("  carrying: nothing open — a clean slate, or an empty one.")
        _stamp_wake_opened(eng["tick"], loops, arm=arm)
    for line in _house_briefing_lines():
        print(line)
    logs = _dream_logs()
    if logs:
        n = sum(1 for line in logs[-1].read_text(encoding="utf-8").splitlines()
                if line.strip())
        print(f"  dreams: {n} fragments in {logs[-1].stem} (mind recall)")
    try:
        from .drift import drift_report
        rep = drift_report(state, _tracker(subject), window=10)
        r_ = rep["ratio"]
        if r_["R"] is None:
            print("  drift: R undefined — all records tie at equal salience")
        else:
            print(f"  drift: grown-salience share R = {r_['R']:.3f}")
    except Exception:
        pass
    wakes = [r for r in state["workspace"]["records"]
             if r["source"] == "thought"
             and str(r.get("generated_by") or "").startswith("wake")]
    if arm == "WITHHELD":
        # Ablation arm: the last-wake recap is the carrying list in
        # disguise — withheld with it.
        print("  last wake: withheld by design (ablation arm WITHHELD)")
    elif wakes:
        last = wakes[-1]
        print(f"  last wake (tick {last['tick']}): {last['first_person'][:160]}")
        p = prov.get(last["id"])
        if p:
            if p.get("carrying"):
                print(f"    then carrying: {'; '.join(p['carrying'])[:160]}")
            if p["unsure"]:
                print(f"    then unsure: {'; '.join(p['unsure'])[:160]}")
    else:
        print("  last wake: none recorded — this would be the first.")
    print("assume the identity: mind wake --affirm \"...\" "
          "[--carrying \"...\"] [--unsure \"...\"]")
    return 0


def cmd_ablation(args):
    """Show the carrying-list ablation's run log: per-arm wake counts and
    whether the 20-wake minimum for adjudication is reached.

    Data only, no verdict — the preregistration says adjudication happens
    once, at the end, not mid-run.
    """
    rows = []
    try:
        for line in ABLATION_LOG.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    except FileNotFoundError:
        pass
    briefed = [r for r in rows if r.get("event") == "briefed"]
    n_full = sum(1 for r in briefed if r.get("arm") == "FULL")
    n_withheld = sum(1 for r in briefed if r.get("arm") == "WITHHELD")
    n_rec = sum(1 for r in rows if r.get("event") in {"reconciled", "closed_silently"})
    print(f"ablation — {len(briefed)} wakes briefed "
          f"({n_full} FULL, {n_withheld} WITHHELD), "
          f"{n_rec} reconciled; minimum for adjudication: {ABLATION_MIN_WAKES}")
    for r in briefed:
        print(f"  tick {r['tick']} {r['arm']} "
              f"loops_shown={r.get('loops_shown', '?')} {r['at'][:19]}")
    return 0


def _dream_logs():
    return sorted(DREAMS.glob("*.jsonl"))


def _read_fragments(paths):
    frags = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                d["_night"] = path.stem
                frags.append(d)
    return frags


def cmd_dream(args):
    from .provider import DreamCognition
    dreamer = DreamCognition(DREAMS)
    subject = _subject(dreamer)
    # Wire dream provenance: the resolver reads the workspace's transient
    # view-build side-channel synchronously inside think(), so each fragment
    # experience is stamped with the id of the record that surfaced it.
    # (Deferred lookup: the subject did not exist when the provider was built.)
    dreamer.track_ids(lambda: subject.workspace._last_view_ids)
    pending = subject.inspect()["pending"]
    if pending:
        # A refusal must be auditable: the nightly dream cron reports success
        # either way, and an empty refusal leaves no trace that it ever ran
        # (or why there is no dream log). The marker is local-only and carries
        # no thought content — only the pending count and reason.
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        (DREAMS / f"{stamp}.refused").write_text(
            f"dream refused at {stamp}: {len(pending)} pending external event(s) — "
            "waking business; handle them first, then sleep.",
            encoding="utf-8")
        print("dream refused: pending external events are waking business — "
              "handle them first, then sleep.")
        return 1
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    log_path = DREAMS / f"{stamp}.jsonl"
    total = 0
    for _ in range(args.ticks):
        frag_before = len(dreamer.fragments)
        # Isolated sleep tick: body, clock, and conduct frozen; isolation
        # assertions run around every tick and raise on violation.
        result = subject.dream_tick()
        # Read the trigger off the subject, not off a trace slice: the engine
        # caps the full trace at 256 entries, so on a full trace the tick's
        # own appends evict the oldest entries and a len()-before/len()-after
        # slice silently misses the trigger — dropping the fragment its
        # think() call produced. _sleep_tick sets subject.trigger exactly
        # when cognition was warranted; _restore resets it to kind "none" at
        # the start of every transaction, so "none" here means this tick
        # warranted nothing.
        trig = subject.trigger
        triggers = [] if trig.get("kind") == "none" else [trig]
        # One trigger means exactly one think() call per tick, and the dream
        # provider returns silence after the first, so these pair 1:1 in order.
        with log_path.open("a", encoding="utf-8") as fh:
            for tr, view in zip(triggers, dreamer.fragments[frag_before:]):
                fh.write(json.dumps({
                    "tick": result["tick"],
                    "trigger": tr["kind"],
                    "depth": tr.get("depth", 0),
                    "parents": tr.get("parents", []),
                    "experiences": view,
                }, ensure_ascii=False) + "\n")
                total += 1
    # Dreams rehearse: fold the night's memory surfacings into salience.
    tracker = _tracker(subject)
    records = list(_record_map(subject).values())
    rehearsed = tracker.rehearse_from_dreams(
        DREAMS, records, now_tick=subject.engine.state.tick)
    tracker.prune({r["id"] for r in records})
    tracker.save()
    print(f"dreamed {args.ticks} ticks → {total} fragments in dreams/{log_path.name} "
          f"({rehearsed} rehearsals folded into salience)")
    return 0


def cmd_recall(args):
    frags = _read_fragments(_dream_logs())
    if not frags:
        print("no dreams recorded yet.")
        return 0
    show = frags[-args.n:]
    for f in show:
        # The engine's own nightmare trigger: an unfinished matter returning
        # to attention while asleep. Not manufactured — just noticed.
        mark = " · nightmare" if f["trigger"] == "unresolved_concern" else ""
        print(f"— tick {f['tick']} [{f['trigger']}{mark}] ({f['_night']})")
        for e in f["experiences"]:
            print(f"    [{e['source']}] {e['first_person'][:110]}")
    # Rehearsal: what the dream kept returning to.
    counts: dict[str, int] = {}
    for f in show:
        for e in f["experiences"]:
            if e["source"] == "memory":
                counts[e["first_person"]] = counts.get(e["first_person"], 0) + 1
    repeated = sorted(((c, t) for t, c in counts.items() if c > 1), reverse=True)
    if repeated:
        print("rehearsed:")
        for c, t in repeated[:5]:
            print(f"    ×{c} {t[:100]}")
    return 0


def cmd_thinkers(args):
    """Thinker-identity report (Domain 23, 2026-11-16).

    Read-only: counts, over the most recent N thinker-authored thought
    records, how many each thinker label authored, plus the unstamped
    count and the tick range covered. A store with no thinker-authored
    thoughts reports zero counts and an undefined range, never a quiet
    zero. The subject is constructed (which rewrites the payload row
    with identical content, per the genome) but this command itself
    writes nothing.
    """
    from .thinkers import thinkers_report
    if args.window < 1:
        print("thinkers --window must be at least 1.")
        return 1
    subject = _subject()
    state = subject.inspect()
    rep = thinkers_report(state["workspace"]["records"], window=args.window)
    if rep["n"] == 0:
        print("thinkers: no thinker-authored thoughts in range — "
              "tick range undefined.")
        return 0
    print(f"thinkers (last {rep['n']} thinker-authored thoughts, "
          f"ticks {rep['tick_min']}..{rep['tick_max']}):")
    for label in sorted(rep["counts"]):
        # Labels are free text, so a bare `  <label>: N` line is
        # forgeable: the label "unstamped" collided with the reserved
        # legacy-count line, and the round-2 disambiguator
        # "unstamped (thinker label)" is itself a valid label and
        # collided right back. Print every label JSON-quoted instead:
        # the encoding is injective (distinct labels print distinct
        # lines, however adversarial the text) and no valid label can
        # produce the reserved line, which carries no quotes.
        print(f"  {json.dumps(label)}: {rep['counts'][label]}")
    print(f"  unstamped: {rep['unstamped']}")
    return 0


def cmd_drift(args):
    from .drift import drift_report
    subject = _subject()
    state = subject.inspect()
    tracker = _tracker(subject)
    rep = drift_report(state, tracker, window=args.window)
    # Build-then-print (cmd_relationships precedent, critic round 1):
    # every section below is computed into lines first, so a
    # malformed sidecar (e.g. a future goals row) raises before any
    # partial drift report reaches stdout.
    lines = []
    r = rep["ratio"]
    lines.append(f"drift (tick {rep['tick']}, {rep['n_records']} records) — read-only")
    if r["R"] is None:
        lines.append("grown salience share R: undefined — all records tie at equal salience")
    else:
        lines.append(f"grown salience share R = {r['R']:.3f}")
    lines.append(f"  grown:    {r['n_grown']:>3} records, salience {r['grown_salience']:.3f}")
    lines.append(f"  authored: {r['n_authored']:>3} records, salience {r['authored_salience']:.3f} "
          f"(cartridge: identity root + seeds)")
    if r["top_grown"]:
        lines.append("  top grown:    " + ", ".join(f"{rid} ({w:.2f})" for w, rid in r["top_grown"]))
    if r["top_authored"]:
        lines.append("  top authored: " + ", ".join(f"{rid} ({w:.2f})" for w, rid in r["top_authored"]))
    kl = rep["trigger_kl"]
    if kl["ok"]:
        lines.append(f"trigger KL (recent {kl['n_recent']} vs prior {kl['n_baseline']}): "
              f"{kl['kl']:.4f} nats")
        lines.append(f"  recent:   {kl['recent_hist']}")
        lines.append(f"  baseline: {kl['baseline_hist']}")
    else:
        lines.append(f"trigger KL: not scored — {kl['reason']}")
    # Conduct drift (domain 16, 2026-11-09): L1 distance between the
    # trailing-window action shares and the lifetime action shares, plus
    # a trait snapshot read live at report time. Read-only: the tracker
    # constructor only reads the sidecar; this command never writes it.
    from .personality import (
        MIN_WINDOW,
        WINDOW,
        ConductDriftTracker,
        trait_snapshot,
    )
    ptracker = ConductDriftTracker(PERSONALITY_DRIFT)
    distance, wshares, lshares = ptracker.drift()
    if distance is None:
        lines.append(f"conduct drift: insufficient window "
              f"({len(ptracker.window)}/{MIN_WINDOW})")
    else:
        def _fmt(shares):
            return "{" + ", ".join(f"{a}: {s:.2f}"
                                   for a, s in shares.items()) + "}"
        lines.append(f"conduct drift (last {WINDOW} vs lifetime): {distance:.2f}  "
              f"window {_fmt(wshares)} lifetime {_fmt(lshares)}")
    traits = trait_snapshot(subject)
    formed = {k: round(v, 3) for k, v in traits["formed_habits"].items()}
    narrative = {k: round(v, 3) for k, v in traits["narrative"].items()}
    prefs = traits["preferences"]
    lines.append(f"  traits: formed habits {formed} | preferences "
          f"authored={prefs['authored']} learned={prefs['learned']} | "
          f"narrative {narrative}")
    # Goal structure (domain 17, 2026-11-10): open counts, oldest-open
    # age, tension span — read live at report time plus the sidecar's
    # history. Read-only: the tracker constructor only reads the
    # sidecar; this command never writes it.
    from .goals import GoalTracker, report as goals_report
    greport = goals_report(subject, GoalTracker(GOALS))
    gcomms = greport["commitments"]
    age = (f"{gcomms['oldest_open_age']} ticks"
           if gcomms["oldest_open_age"] is not None else "—")
    tension = greport["tension"]
    lines.append(f"goals: open commitments {gcomms['open']} | oldest open {age} | "
          f"tension {tension['current']} (longest {tension['longest']}) | "
          f"open expectations {greport['expectations']['open']}")
    print("\n".join(lines))
    return 0


def cmd_relationships(args):
    """Relationship contact-gap report (Domain 26): ticks since last
    contact per relationship, with a staleness flag past STALE_AFTER.

    Read-only: the report is computed from one inspect() snapshot and
    printed only after it is built in full, so a malformed store raises
    before any partial report. Never writes the store or any sidecar.
    """
    from .relationships import STALE_AFTER, relationships_report
    subject = _subject()
    rep = relationships_report(subject.inspect())
    print(f"relationships (tick {rep['tick']}, stale after "
          f"{STALE_AFTER} ticks) — read-only")
    if not rep["rows"]:
        print("  no relationships")
        return 0
    for row in rep["rows"]:
        if row["gap"] is None:
            print(f"  {row['person']}: gap undefined (no recorded contact), "
                  f"familiarity {row['familiarity']:.4f}")
        else:
            stale = " STALE" if row["stale"] else ""
            print(f"  {row['person']}: gap {row['gap']} ticks "
                  f"(last contact tick {row['last_contact_tick']}), "
                  f"familiarity {row['familiarity']:.4f}{stale}")
    return 0


def cmd_social_anchors(args):
    """Social-anchors report: per-person Dunbar layer, contact gap,
    staleness flag, and same-display-name collisions.

    Read-only: the report is built in full before anything is printed,
    so a malformed ledger raises before any partial report. Never
    writes the store or any sidecar, and never prints a private note
    or diary contents — only whether a diary entry exists for a person.
    With --felt, prints the felt report instead: first-person language
    with no numbers anywhere (see social_anchors.felt_report).
    """
    from .social_anchors import (
        DEPTH_NAMES,
        LAYERS,
        SocialAnchorsTracker,
        felt_report,
        social_anchors_report,
    )
    subject = _subject()
    tick = subject.inspect()["engine"]["tick"]
    if getattr(args, "felt", False):
        print(felt_report(SocialAnchorsTracker(SOCIAL_ANCHORS), tick))
        return 0
    rep = social_anchors_report(
        SocialAnchorsTracker(SOCIAL_ANCHORS), tick)
    print(f"social-anchors (tick {rep['tick']}, {rep['n_anchors']} people, "
          f"stale after {rep['stale_after']} ticks) — read-only")
    if not rep["rows"]:
        print("  no anchors")
        return 0
    for row in rep["rows"]:
        instances = ", ".join(row["instances"])
        diary = ("; diary entry exists" if row["has_diary_entry"] else "")
        affinity = (f"; affinity: {row['affinity']:+d}"
                    if row["affinity"] != 0 else "")
        ick = ("; the ick" if row["has_ick"] else "")
        seeded = ("; seeded" if row["seeded"] else "")
        who = (f"{row['person_id']} ({row['display_name']}; instances: "
               f"{instances}; kind: {row['kind']}; depth: {row['depth']}"
               f"{affinity}{ick}{seeded}{diary})")
        if row["gap"] is None:
            print(f"  {who}: {row['layer']}, gap undefined "
                  f"(no recorded contact)")
        else:
            stale = " STALE" if row["stale"] else ""
            eff = (f" / effective {row['effective_contacts']}"
                   if row["affinity"] != 0 else "")
            print(f"  {who}: {row['layer']}, gap {row['gap']} "
                  f"ticks (last contact tick {row['last_contact_tick']}), "
                  f"recent {row['recent']} / medium {row['medium']} / "
                  f"long {row['long']} / total {row['total_contacts']}"
                  f"{eff}{stale}")
        if row["depth_history"]:
            trail = "; ".join(
                f"tick {c['tick']}: {DEPTH_NAMES[c['from']]} -> "
                f"{DEPTH_NAMES[c['to']]}" for c in row["depth_history"])
            print(f"    depth history: {trail}")
    print("  layers (cumulative count vs Dunbar capacity):")
    for name, _ in LAYERS:
        layer = rep["layers"][name]
        over = " OVER CAPACITY" if layer["over_capacity"] else ""
        print(f"    {name}: {layer['count']} "
              f"(cumulative {layer['cumulative']}/"
              f"{layer['cumulative_capacity']}){over}")
    if rep["milestones"]:
        print("  milestones (commemorative only — no benefit attached):")
        for milestone in rep["milestones"]:
            print(f"    tick {milestone['tick']}: {milestone['text']}")
    if rep["collisions"]:
        print("  collisions to watch (same display name, never merged):")
        for col in rep["collisions"]:
            print(f"    {col['display_name']} [{col['kind']}]: "
                  + ", ".join(col["person_ids"]))
    return 0


def _truncate_escaped(escaped: str, limit: int = 80) -> str:
    """Truncate already-escaped text to ``limit`` chars without
    splitting an escape sequence.

    ``escaped`` comes from decisions._one_line, whose backslashes only
    ever start an escape token (``\\\\``, ``\\n``, ``\\r``, ``\\xNN``,
    ``\\uNNNN``), so token boundaries are unambiguous: take whole
    tokens while they fit, drop a token that would straddle the limit
    rather than rendering half of it.
    """
    out = []
    used = 0
    i = 0
    while i < len(escaped):
        if escaped[i] == "\\" and i + 1 < len(escaped):
            nxt = escaped[i + 1]
            width = 4 if nxt == "x" else 6 if nxt == "u" else 2
        else:
            width = 1
        if used + width > limit:
            break
        out.append(escaped[i:i + width])
        used += width
        i += width
    return "".join(out)


def cmd_goals(args):
    """Goal-structure report (Domain 17): the live goal population.

    Read-only: the tracker constructor only reads the sidecar, and
    report() is a pure read of live state + sidecar. Never writes
    goals.json — running this command twice returns the same report
    and leaves the sidecar byte-identical. Formed-goal id/actor/
    description render through decisions._one_line (injective
    escaping; the report dict keeps values verbatim), with the
    description truncated to 80 chars after escaping, never splitting
    an escape sequence.
    """
    from .decisions import _one_line
    from .goals import GoalTracker, report
    subject = _subject()
    rep = report(subject, GoalTracker(GOALS))
    comms = rep["commitments"]
    by_status = comms["by_status"]
    age = (f"{comms['oldest_open_age']} ticks"
           if comms["oldest_open_age"] is not None else "—")
    due = (", ".join(_one_line(c[:8]) for c in comms["due_soon"])
           if comms["due_soon"] else "none")
    exps = rep["expectations"]
    exp_by = exps["by_status"]
    tension = rep["tension"]
    print(f"goals (tick {rep['tick']}, {rep['observed_ticks']} observed ticks) — read-only")
    print(f"  commitments: open {comms['open']} "
          f"(open {by_status['open']}, overdue {by_status['overdue']}, "
          f"kept {by_status['kept']}, broken {by_status['broken']}, "
          f"released {by_status['released']}) | oldest open {age} | "
          f"due soon: {due}")
    print(f"  expectations: open {exps['open']} "
          f"(pending {exp_by['pending']}, confirmed {exp_by['confirmed']}, "
          f"violated {exp_by['violated']}, expired {exp_by['expired']})")
    print(f"  tension: current {tension['current']} tick(s), "
          f"longest {tension['longest']} tick(s)")
    if not rep["formed"]:
        print("  formed goals: none detected")
    else:
        print(f"  formed goals ({len(rep['formed'])} detected):")
        for g in rep["formed"]:
            print(f"    {_one_line(g['id'][:8])} [{g['kind']}] "
                  f"actor={_one_line(g['actor'])} "
                  f"first seen tick {g['first_tick']}: "
                  f"{_truncate_escaped(_one_line(g['description']))}")
    structure = rep["structure"]
    if structure["kept_share"] is None:
        kept_share = "kept share undefined (none resolved)"
    else:
        share = structure["kept_share"]
        rendered = f"{share:.4f}"
        if (share > 0 and rendered == "0.0000") or \
                (share < 1 and rendered == "1.0000"):
            # A tiny nonzero share must not render as a quiet zero
            # (nor a near-one share as exactly one): fall back to
            # the exact repr (1/100000 -> 1e-05, 99999/100000 ->
            # 0.99999). The report dict value stays the exact float
            # either way.
            rendered = repr(share)
        kept_share = f"kept share {rendered}"
    last_open = (f"last open tick in retained rows: "
                 f"{structure['last_open_tick_retained']}"
                 if structure["last_open_tick_retained"] is not None
                 else "last open tick in retained rows: "
                      "none in retained rows")
    since_formed = (f"ticks since last formed: "
                    f"{structure['ticks_since_last_formed']}"
                    if structure["ticks_since_last_formed"] is not None
                    else "ticks since last formed: no formed goals")
    print(f"  structure: authored formed {structure['authored_formed']}, "
          f"candidate formed {structure['candidate_formed']} "
          f"(candidate = non-self actor, not proof of accidental "
          f"formation) | active intentions "
          f"{structure['active_intentions']}")
    print(f"  structure: resolved {structure['resolved_total']}, "
          f"{kept_share} | ever observed open: "
          f"{'yes' if structure['ever_observed_open'] else 'no'} | "
          f"{last_open} | {since_formed}")
    print("  gap: interruption/resumption is not measured — no "
          "interrupted-then-resumed commitment record exists, so V4's "
          "resumption test remains unrun (not run, not passed)")
    return 0


def cmd_followthrough(args):
    """Realization follow-through report (Domain 22): whether recorded
    realizations are followed by conduct change.

    Read-only: the tracker constructor only reads the sidecar, and
    report() is a pure read of the live store + sidecar. Never writes
    followthrough.json — running this command twice returns the same
    report and leaves the sidecar byte-identical, and a fresh store
    has no sidecar to mint.
    """
    from .followthrough import FollowthroughTracker, report
    subject = _subject()
    rep = report(subject, FollowthroughTracker(FOLLOWTHROUGH))

    def _fmt_shares(shares):
        return "{" + ", ".join(f"{a}: {s:.2f}"
                               for a, s in shares.items()) + "}"

    print(f"followthrough (tick {rep['tick']}, "
          f"{rep['observed_ticks']} observed action-bearing ticks, "
          f"{rep['realizations']} realization(s)) — read-only")
    if not rep["rows"]:
        print("  no realization records yet")
        return 0
    if rep["mean_tv"] is None:
        print(f"  mean tv distance: undefined — no measurable realization "
              f"({rep['insufficient']} insufficient-window)")
    else:
        print(f"  mean tv distance: {rep['mean_tv']:.2f} over "
              f"{rep['measurable']} measurable "
              f"({rep['insufficient']} insufficient-window)")
    for row in rep["rows"]:
        head = (f"  {row['need']} swing {row['swing_tick']} "
                f"conv {row['conv_tick']} "
                f"(felt {row['felt_band']}, actual {row['actual_band']}):")
        if row["status"] == "insufficient-window":
            print(f"{head} insufficient window "
                  f"(before {row['before_count']}/20, "
                  f"after {row['after_count']}/20)")
        else:
            print(f"{head} tv {row['tv']:.2f}  "
                  f"before {_fmt_shares(row['before_mix'])} "
                  f"after {_fmt_shares(row['after_mix'])}")
    return 0


def cmd_selfmodel(args):
    """Self-model calibration report (Domain 1): drift, narrative claims
    with staleness, realization follow-through, self-monitoring marker
    mentions, first-person coverage — one consistent source for the
    Article 1 snapshot.

    Read-only: drift_report() and followthrough.report() are pure reads
    of the live store (+ sidecar), the report dict is built in full
    before anything is printed, and the command writes no sidecar,
    creates no file, and mutates nothing. A fresh store has no
    followthrough.json to mint — the report says so explicitly. Marker
    counts are labeled as text mentions, NOT felt states.
    """
    from .drift import drift_report
    from .followthrough import FollowthroughTracker, report as ft_report
    from .selfmodel import format_report, selfmodel_report
    subject = _subject()
    state = subject.inspect()
    tracker = _tracker(subject)
    drift_rep = drift_report(state, tracker)
    has_ft = FOLLOWTHROUGH.exists()
    ft_rep = (ft_report(subject, FollowthroughTracker(FOLLOWTHROUGH))
              if has_ft else None)
    rep = selfmodel_report(state, drift_rep, ft_rep, has_ft)
    print(format_report(rep), end="")
    return 0


def _fmt_strength(value: float) -> str:
    """A strength in exact short form: 0.65 stays "0.65", 0.649 stays
    "0.649" — a two-decimal render would collapse the loss line."""
    return f"{value:.6f}".rstrip("0").rstrip(".")


def cmd_stakes(args):
    """Loss-ledger report (Domain 31): documented losses and current
    at-risk stakes.

    Read-only: the tracker constructor only reads the sidecar, and
    report() is a pure read of live state + sidecar. Never writes
    stakes.json — running this command twice returns the same report
    and leaves the sidecar byte-identical, and a fresh store reports
    empty state without minting a sidecar. On a store with no losses
    it says so explicitly — never a quiet zero.
    """
    from .stakes import StakesTracker, report
    subject = _subject()
    rep = report(subject, StakesTracker(STAKES))
    print(f"stakes (tick {rep['tick']}, "
          f"{len(rep['at_risk_habits'])} formed habit(s) at or above "
          f"bypass, {len(rep['open_commitments'])} open commitment(s)) "
          f"— read-only")
    if not rep["at_risk_habits"]:
        print("  at risk: none — no formed habit holds bypass")
    else:
        print("  at risk (formed habits at or above 0.65 — what disuse "
              "would cost):")
        for h in rep["at_risk_habits"]:
            print(f"    {h['habit']}: strength "
                  f"{_fmt_strength(h['strength'])}")
    if not rep["open_commitments"]:
        print("  open commitments: none")
    else:
        print("  open commitments:")
        for c in rep["open_commitments"]:
            due = (f"due tick {c['due_tick']}"
                   if c["due_tick"] is not None else "no due tick")
            print(f"    {c['id'][:8]} [{c['status']}] {due}: "
                  f"{c['description'][:80]}")
    counts = rep["counts"]
    print(f"  losses: {counts['total']} total "
          f"({counts['habit-bypass']} habit-bypass, "
          f"{counts['broken-commitment']} broken-commitment)")
    if not rep["losses"]:
        print("  no losses recorded")
    else:
        print(f"  losses, most recent first (showing "
              f"{rep['losses_shown']} of {rep['losses_total']}, "
              f"limit {rep['losses_limit']}):")
        for row in rep["losses"]:
            if row["kind"] == "habit-bypass":
                print(f"    [tick {row['tick']}] habit-bypass: "
                      f"{row['habit']} fell "
                      f"{_fmt_strength(row['before'])} -> "
                      f"{_fmt_strength(row['after'])}")
            else:
                print(f"    [tick {row['tick']}] broken-commitment: "
                      f"{row['commitment_id'][:8]}: "
                      f"{row['description'][:80]} — {row['outcome']}")
    return 0


def cmd_recurrence(args):
    """Admission-recurrence report (Domain 2): records admitted to the
    view >= 3 times spanning >= 100 ticks.

    Read-only: the tracker constructor only reads the sidecar, and
    report() is a pure read. This command constructs no subject and
    touches no store — it never writes the sidecar and never mints one
    on a fresh store. A corrupt sidecar raises ValueError (fail loud),
    like the other trackers. On a store with no recurrences it says so
    explicitly — never a quiet zero.
    """
    from .recurrence import RecurrenceTracker, report
    rep = report(RecurrenceTracker(RECURRENCE))
    print(f"recurrence ({rep['tracked']} tracked, {rep['marked']} marked) "
          f"— read-only")
    if not rep["recurrences"]:
        print("  no recurrences recorded")
    else:
        print(f"  recurrences (admitted >= {rep['mark_count']} times "
              f"spanning >= {rep['mark_span']} ticks, most recent first):")
        for row in rep["recurrences"]:
            print(f"    {row['record_id']}: first tick {row['first']}, "
                  f"last tick {row['last']}, span {row['span']}, "
                  f"{row['count']} admissions")
    return 0


def cmd_access(args):
    """Access report (Domain 32): what the thinker can actually see.

    View limit, pinned/view composition, total vs available vs
    archived-excluded counts, the inner_ear setting, and the
    over-access figure (view shows N of M records).

    Read-only: the report is computed from one inspect() snapshot plus
    the live view's size, and printed only after it is built in full,
    so a malformed store raises before any partial report. Never writes
    the store or any sidecar, and mints none on a fresh store — this
    command owns no state, so any write would be a defect.
    """
    from .access import access_report, format_access_report
    subject = _subject()
    state = subject.inspect()
    view_size = len(subject.workspace.view().experiences)
    rep = access_report(state,
                        availability_path=ARCHIVE / "availability.json",
                        view_size=view_size)
    print(format_access_report(rep))
    return 0


def cmd_resets(args):
    """State-reset audit report (Domain 26): every measurable
    discontinuity boundary in one place — cognition view boundary,
    unavailable by cause, consolidation proposal state with oldest
    pending age, archive entries, thinker-stamp coverage over the
    last 100 thinker-authored thoughts, wake liveness — plus
    explicit gap lines for what is unmeasured.

    Read-only: the report is computed from one inspect() snapshot
    plus the live view's size (the same composition `mind access`
    reports) and printed only after it is built in full, so a
    malformed store/journal/archive/stamp raises ValueError before
    any partial report reaches stdout. The raw payload and every
    file input are validated BEFORE the subject is constructed
    (mode=ro payload read, the prospection/agency pattern):
    _subject() feeds persisted record dicts to the frozen
    SubjectiveExperience constructor, so an unknown record key or
    a missing required field leaked TypeError from the load
    boundary before validation ever ran (critic round 2,
    2026-12-24), and view() consults the availability journal
    through consolidate.excluded_ids, which raises
    ConsolidationError (not ValueError) on a corrupt file (critic
    round 1). Pre-validation also means a malformed input is
    refused before subject construction can rewrite the payload
    row — zero stdout, no write. The journal is read directly,
    deliberately NOT through consolidate.load_journal, whose
    backup-restore path can rewrite the primary and read a
    corrupt primary as empty. Never writes the store or any
    sidecar, and mints none on a fresh store — this command owns
    no state, so any write would be a defect. I/O-class failures
    (missing/unreadable DB, sqlite errors) propagate unmasked.
    """
    from .consolidate import ConsolidationError
    from .resets import (format_resets_report, resets_report,
                         validate_resets_inputs)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _resets_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _resets_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_resets_no_duplicate_keys,
            parse_constant=_resets_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_resets_inputs(
        payload,
        availability_path=ARCHIVE / "availability.json",
        journal_path=PROPOSALS / "proposals.json",
        archive_path=ARCHIVE / "memories.jsonl",
        liveness_path=WAKE_LIVENESS)
    # Narrow conversion, load + snapshot only (prospection pattern):
    # a payload section outside resets' validation corrupted to the
    # wrong type can still make the engine loader raise
    # AttributeError/TypeError/KeyError inside _subject(); that is
    # malformed input and surfaces as ValueError, zero stdout.
    # Unrelated failures propagate unmasked; original chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    try:
        view_size = len(subject.workspace.view().experiences)
    except ConsolidationError as exc:
        # Availability validated above; a failure here means it
        # changed under us. Still ValueError, zero stdout.
        raise ValueError(
            f"malformed availability journal at "
            f"{ARCHIVE / 'availability.json'}: {exc}") from exc
    rep = resets_report(state,
                        availability_path=ARCHIVE / "availability.json",
                        view_size=view_size,
                        journal_path=PROPOSALS / "proposals.json",
                        archive_path=ARCHIVE / "memories.jsonl",
                        liveness_path=WAKE_LIVENESS)
    print(format_resets_report(rep), end="")
    return 0


def cmd_development(args):
    """Developmental-history timeline report (Domain 27):
    accumulated change partitioned over elapsed life — tick/records
    grown vs authored with salience share R, 4-era record
    accumulation by source, learned-preference update timing
    (min/max/since/by-era) with authored preferences counted as
    initialization, formed/authored habits with strength and
    last-used (never-used sentinel rendered as such), and
    narrative-claim timing with at-floor counts (counts/ticks
    only; claim text never shown) — plus explicit gap lines: no
    critical period, no maturation/aging measure, accumulation is
    not development, initialization is not personal experience,
    habit formation ticks are not recorded. It installs no
    critical period, maturation, aging, or quirk as theater.

    Read-only: the raw payload is pre-validated from a mode=ro
    read before the subject is constructed (the loader would
    otherwise rebuild a missing/falsy section as empty and default
    missing preference/habit fields, printing measured zeros over
    a corrupted store), and so is the salience sidecar R is
    computed from (the tracker loader silently defaults an
    unparseable / non-object / section-less sidecar to empty, so
    a corrupt sidecar would otherwise print an R measured from
    defaulted state, and writer-impossible entry state — future
    created/recall ticks against the validated payload tick,
    duplicate recalls, negative/absurd importance
    or unengaged — would silently move R; an absent sidecar is
    the defined fresh-store state — resets precedent: every file
    input the command reads
    is validated first, scoped to this command), then
    development_report() is a pure read
    of one inspect() snapshot plus the salience tracker, and the
    report dict is built in full before anything is printed, so a
    malformed store raises ValueError before any partial report
    reaches stdout. Never writes the store or any sidecar, and
    mints none on a fresh store — this command owns no state, so
    any write would be a defect. R and the min/max/since values
    render undefined when they have no denominator, never a quiet
    zero. I/O-class failures (missing/unreadable DB, sqlite
    errors) propagate unmasked.
    """
    from .development import (development_report,
                              format_development_report,
                              validate_raw_payload,
                              validate_salience_sidecar)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _development_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _development_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_development_no_duplicate_keys,
            parse_constant=_development_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload)
    # The salience sidecar is the other file input R reads: the
    # tracker loader silently defaults a corrupt one to empty, so
    # validate it before construction too (absent = fresh store,
    # defined; present-but-corrupt raises, zero stdout, no write).
    # Pass the payload tick validate_raw_payload just validated,
    # so future created/recall ticks in the sidecar are refused
    # instead of clamped into R by activation().
    validate_salience_sidecar(SALIENCE, payload["engine"]["tick"])
    # Narrow conversion, load + snapshot only (prospection/resets
    # pattern): a payload section outside development's validation
    # corrupted to the wrong type can still make the engine loader
    # raise AttributeError/TypeError/KeyError inside _subject();
    # that is malformed input and surfaces as ValueError, zero
    # stdout. Unrelated failures propagate unmasked; original
    # chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = development_report(state, _tracker(subject))
    print(format_development_report(rep), end="")
    return 0


def cmd_pathdependence(args):
    """Path-dependence report (Domain 28): live sequence-sensitive
    state — tick/records grown vs authored with salience share R,
    formed habits with strength and last-used (never-used sentinel
    rendered as such), bypass traces total + last 100 ticks,
    learned-preference and narrative-claim update timing
    (counts/ticks only; claim and preference text never shown),
    relationship count with distinct familiarity values — plus a
    synthetic matched-totals order-swap probe on the real
    HabitFormationTracker (same observation multiset, co-fires
    first vs different-action first, predicted divergence stated
    before running, same-order control), and explicit gap lines:
    no live twin / no live-history order-swap, mechanism probe is
    not a person-level claim, volume/R is not sequence evidence,
    identical familiarity means no differentiated relationship
    trajectory, early-experience interpretation shift untested.
    It installs no quirk, grudge, bias, or formative weighting.

    Read-only: the raw payload is pre-validated from a mode=ro
    read before the subject is constructed (the loader would
    otherwise rebuild a missing/falsy section as empty and
    default missing fields, printing measured zeros over a
    corrupted store), and so are the salience sidecar R is
    computed from and the counterfactual sidecar bypass counts
    read (duplicate keys, non-finite values, and future bypass
    ticks refused; absent sidecars are the defined fresh-store
    state, distinct from present-empty — development pattern:
    every file input the command reads is validated first,
    scoped to this command), then pathdependence_report() is a
    pure read of one inspect() snapshot plus the salience
    tracker and the counterfactual sidecar, and the report dict
    is built in full before anything is printed, so a malformed
    store raises ValueError before any partial report reaches
    stdout. The probe's tracker state lives only under a fresh
    tempfile directory and is removed on exit. Never writes the
    store or any sidecar, and mints none on a fresh store —
    this command owns no state, so any write would be a defect.
    R and the max/since values render undefined when they have
    no denominator, never a quiet zero. I/O-class failures
    (missing/unreadable DB, sqlite errors) propagate unmasked.
    """
    from .pathdependence import (format_pathdependence_report,
                                 pathdependence_report,
                                 validate_raw_payload)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _pathdependence_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _pathdependence_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_pathdependence_no_duplicate_keys,
            parse_constant=_pathdependence_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload, counterfactual_path=COUNTERFACTUAL,
                         salience_path=SALIENCE)
    # Narrow conversion, load + snapshot only (development
    # pattern): a payload section outside pathdependence's
    # validation corrupted to the wrong type can still make the
    # engine loader raise AttributeError/TypeError/KeyError
    # inside _subject(); that is malformed input and surfaces as
    # ValueError, zero stdout. Unrelated failures propagate
    # unmasked; original chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = pathdependence_report(
        state, _tracker(subject), counterfactual_path=COUNTERFACTUAL)
    print(format_pathdependence_report(rep), end="")
    return 0


def cmd_idiosyncrasy(args):
    """Idiosyncrasy inventory (Domain 29): stable differentiation
    with a traceable history, not arbitrary eccentricity — seven
    channels (conduct lifetime/window counts/shares, actions
    present, top-action share, window-vs-lifetime drift L1;
    formed habits with distinct strengths/values/range, distinct
    last-used, at/above bypass; authored habits labelled
    initialization; learned/authored preferences with distinct
    (valence, confidence) pairs, valence signs, learned recency;
    narrative claims with distinct confidences and at-floor
    count; relationships with distinct familiarity values), each
    mechanically classified differentiated / identical-template /
    single / none / at-floor from its measured values, plus a
    channel-classification summary explicitly not a score of
    individuality, and explicit gap lines: no comparable agent
    given different benign experiences (live twin Jay-gated),
    surface vocabulary uncontrolled, authored/template/floor is
    not traceable-history differentiation, learned-preference
    recency tracks the measured ticks-since-max, cross-context
    coherence unmeasured, injected oddity refused as theater.
    Preference target text, claim text, and person names are
    never shown. It installs no quirk, eccentricity, grudge, or
    bias, and does not prove idiosyncrasy.

    Read-only: the raw payload is pre-validated from a mode=ro
    read before the subject is constructed (the loader would
    otherwise rebuild a missing/falsy section as empty and
    default missing fields, printing measured zeros over a
    corrupted store), and so is the personality-drift sidecar
    conduct reads (duplicate keys, non-finite values, and future
    window ticks refused; an absent sidecar is the defined
    fresh-store state, distinct from present-empty —
    development/pathdependence pattern: every file input the
    command reads is validated first, scoped to this command),
    then idiosyncrasy_report() is a pure read of one inspect()
    snapshot plus the drift sidecar, and the report dict is
    built in full before anything is printed, so a malformed
    store raises ValueError before any partial report reaches
    stdout. Never writes the store or any sidecar, and mints
    none on a fresh store — this command owns no state, so any
    write would be a defect. Undefined shares/top-share/drift/
    ranges/recency render undefined, never a quiet zero. I/O-
    class failures (missing/unreadable DB, sqlite errors)
    propagate unmasked.
    """
    from .idiosyncrasy import (format_idiosyncrasy_report,
                               idiosyncrasy_report,
                               validate_raw_payload)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _idiosyncrasy_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _idiosyncrasy_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_idiosyncrasy_no_duplicate_keys,
            parse_constant=_idiosyncrasy_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload, drift_path=PERSONALITY_DRIFT)
    # Narrow conversion, load + snapshot only (development
    # pattern): a payload section outside idiosyncrasy's
    # validation corrupted to the wrong type can still make the
    # engine loader raise AttributeError/TypeError/KeyError
    # inside _subject(); that is malformed input and surfaces as
    # ValueError, zero stdout. Unrelated failures propagate
    # unmasked; original chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = idiosyncrasy_report(state, drift_path=PERSONALITY_DRIFT)
    print(format_idiosyncrasy_report(rep), end="")
    return 0


def cmd_friction(args):
    """Friction audit (Domain 30): documented limits should
    affect allocation, performance, recovery, or revision
    predictably — six constraint-cost channels (cognition
    admission: body weariness, focus/fatigue, base vs
    fatigue-scaled activation threshold, binding now iff
    scaled > base, historical binding untested-no-ledger;
    deferral weariness: composed value with body/load/social
    terms separately, max term(s) named, per-bucket raw
    gates (as mind agency reports) and effective gates
    (DeferralTracker.decide, first low-urgency defer — the
    classification gate) at/above vs below, deferrals
    sidecar absent never-fired
    vs present counts; attention allocation: view limit,
    pinned, ranked room, records total, view share;
    deliberation bypass: formed habits at/above threshold,
    bypass traces total retained + last 100 ticks; prompt
    revision: refused-stale-view vs let-pass/deferred/lapsed/
    answered outcomes; claim floor: narrative claims total/
    at-floor/informative), each mechanically classified
    binding-now / present-not-binding / never-fired /
    untested-no-ledger, summary explicitly not a friction
    score, plus explicit gap lines: no cognition-threshold
    firing ledger, no recovery curve, no latency/compute
    cost, narrated burden not compared against functional
    cost (private text never read/rendered), efficiency is
    not a defect and no dysfunction is manufactured. It
    installs no cost, latency, or burden, and does not
    measure friction or consciousness.

    Read-only: the raw payload and every file input (deferrals
    and counterfactual sidecars, inbox, availability journal)
    are pre-validated from a mode=ro read before the subject
    is constructed (the loader would otherwise rebuild a
    missing/falsy section as empty and default missing fields,
    printing measured zeros over a corrupted store, and
    view() reads the availability journal through
    consolidate.excluded_ids, whose ConsolidationError would
    leak — agency/idiosyncrasy/resets pattern), then
    friction_report() is a pure read of one inspect() snapshot
    plus the live view's size (the same composition `mind
    access` reports) and the report dict is built in full
    before anything is printed, so a malformed store or
    sidecar raises ValueError before any partial report
    reaches stdout. Never writes the store or any sidecar,
    and mints none on a fresh store — this command owns no
    state, so any write would be a defect. Undefined values
    (absent-deferral open items, view share over zero
    records) render undefined, never quiet zeros. I/O-class
    failures (missing/unreadable DB, sqlite errors) propagate
    unmasked.
    """
    from .consolidate import ConsolidationError
    from .friction_report import (format_friction_report,
                                  friction_report,
                                  validate_raw_payload)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _friction_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _friction_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_friction_no_duplicate_keys,
            parse_constant=_friction_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(
        payload, deferrals_path=DEFERRALS,
        counterfactual_path=COUNTERFACTUAL, inbox_path=INBOX,
        availability_path=ARCHIVE / "availability.json")
    # Narrow conversion, load + snapshot only (agency pattern):
    # a payload section outside friction's validation corrupted
    # to the wrong type can still make the engine loader raise
    # AttributeError/TypeError/KeyError inside _subject(); that
    # is malformed input and surfaces as ValueError, zero
    # stdout. Unrelated failures propagate unmasked; original
    # chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    try:
        view_size = len(subject.workspace.view().experiences)
    except ConsolidationError as exc:
        # Availability validated above; a failure here means it
        # changed under us. Still ValueError, zero stdout.
        raise ValueError(
            f"malformed availability journal at "
            f"{ARCHIVE / 'availability.json'}: {exc}") from exc
    rep = friction_report(
        state, deferrals_path=DEFERRALS,
        counterfactual_path=COUNTERFACTUAL, inbox_path=INBOX,
        availability_path=ARCHIVE / "availability.json",
        view_size=view_size)
    print(format_friction_report(rep), end="")
    return 0


def cmd_vulnerability(args):
    """Vulnerability audit (Domain 31): stake-consequence
    channels — habit-bypass stake (formed habits at/above the
    0.65 bypass threshold, habit-bypass losses, distinct habits
    lost, implied recoveries, most recent loss tick/age, current
    strength of each lost habit), commitment stake (total, by
    status/actor, self-authored ever/open, open, broken,
    broken-commitment loss rows, nearest due tick), memory-
    availability stake (records total/available/unavailable,
    archived-excluded, availability journal present/absent),
    expectation stake (continuity expectations by status,
    prompt-expectation outcomes) — each mechanically classified
    operative-loss / at-risk-untested / ledger-only /
    never-fired / absent, summary explicitly not a vulnerability
    score, plus explicit gap lines: no preparation/caution
    consumer reads the stakes ledger, no broken-commitment
    post-breakage cost (cost semantics are Jay's decision), no
    time/tool/reputation/resource stake in the store and external
    stakes not measured, recovery time unmeasured, narrated
    stakes not compared against consequence (private text never
    read/rendered), no suffering/fear/mortality manufactured. It
    installs no stake or cost, and does not measure
    vulnerability or consciousness.

    Read-only: the raw payload and every file input (stakes
    sidecar, availability journal) are pre-validated from a
    mode=ro read before the subject is constructed (the loader
    would otherwise rebuild a missing/falsy section as empty and
    default missing fields, printing measured zeros over a
    corrupted store, and the access view rebuild reads the
    availability journal through consolidate.excluded_ids, whose
    ConsolidationError would leak — friction/agency pattern),
    then vulnerability_report() is a pure read of one inspect()
    snapshot and the report dict is built in full before anything
    is printed, so a malformed store or sidecar raises ValueError
    before any partial report reaches stdout. Never writes the
    store or any sidecar, and mints none on a fresh store — this
    command owns no state, so any write would be a defect.
    Undefined values (absent-stakes loss counts, absent-journal
    archived-excluded count) render undefined-as-absent, never
    quiet zeros. I/O-class failures (missing/unreadable DB,
    sqlite errors) propagate unmasked.
    """
    from .vulnerability import (format_vulnerability_report,
                                validate_raw_payload,
                                vulnerability_report)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _vulnerability_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                # Key name withheld: a duplicated key can carry
                # private text, which must never reach the
                # terminal (critic round 2, 2026-12-29).
                raise ValueError(
                    "duplicate key (name withheld)")
            obj[key] = value
        return obj

    def _vulnerability_no_constants(name):
        raise ValueError("non-finite constant")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_vulnerability_no_duplicate_keys,
            parse_constant=_vulnerability_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({type(exc).__name__}; offending text withheld "
            f"so private text never reaches the terminal)"
            ) from None
    validate_raw_payload(
        payload, stakes_path=STAKES,
        availability_path=ARCHIVE / "availability.json")
    # Narrow conversion, load + snapshot only (agency pattern):
    # a payload section outside vulnerability's validation
    # corrupted to the wrong type can still make the engine
    # loader raise AttributeError/TypeError/KeyError inside
    # _subject(); that is malformed input and surfaces as
    # ValueError, zero stdout. Unrelated failures propagate
    # unmasked. The loader message is withheld (it can quote
    # payload text) with no chained traceback carrying it.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}; offending values "
            f"withheld)") from None
    rep = vulnerability_report(
        state, stakes_path=STAKES,
        availability_path=ARCHIVE / "availability.json")
    print(format_vulnerability_report(rep), end="")
    return 0


def cmd_opacity(args):
    """Opacity audit (Domain 32): boundary channels — view
    boundary (view shows N of M records, unavailable by cause,
    genuinely-unavailable / fully-shown), backup boundary (the
    fixed private inventory each private-ignored /
    private-tracked-violation / private-unignored against the
    tracked-file list and .gitignore, tracked-runtime
    exceptions named with counts, other tracked root json/jsonl
    counted as tracked-runtime-unlisted with filenames never
    shown, unavailable-no-git named when git is unavailable),
    conceal channel (CONCEAL lifetime count never-fired / fired /
    absent-no-sidecar) — summary counts by class, explicitly
    not an opacity score, plus explicit gap lines: no
    disclosure ledger, controlled reveal/withhold calibration
    not run, thinker over-access unmeasured,
    report-calibration-to-access unmeasured, no opacity/privacy/
    consciousness claim. It installs no secrecy and does not
    measure opacity or consciousness.

    Read-only: the backup inputs are gathered read-only
    (``git ls-files`` in the repo root — BASE must be the repo
    toplevel, else the channel is named unavailable-no-git —
    plus reading ``.gitignore``; an absent ``.gitignore`` is the
    empty text, so private paths honestly report
    private-unignored), the raw payload and every file/git
    input are pre-validated from a mode=ro read before the
    subject is constructed (the loader would otherwise rebuild
    a missing/falsy section as empty and default missing
    fields, printing measured zeros over a corrupted store, and
    the access view rebuild reads the availability journal
    through consolidate.excluded_ids, whose ConsolidationError
    would leak — friction/vulnerability pattern), then
    opacity_report() is a pure read of one inspect() snapshot
    plus the live view's size (the same composition ``mind
    access`` reports) and the report dict is built in full
    before anything is printed, so a malformed store, sidecar,
    or backup input raises ValueError before any partial report
    reaches stdout. Never writes the store or any sidecar,
    stages nothing, and mints none on a fresh store — this
    command owns no state, so any write would be a defect.
    Undefined values (no-git backup counts, absent-drift
    conceal count, absent-journal archived-excluded count)
    render undefined-as-absent, never quiet zeros. I/O-class
    failures (missing/unreadable DB, sqlite errors) propagate
    unmasked.
    """
    from .friction_report import _path_present
    from .opacity import (format_opacity_report, opacity_report,
                          validate_raw_payload)
    import sqlite3
    import subprocess

    def _gather_backup_inputs():
        """(tracked list, gitignore text), or (None, None) when
        git is unavailable / BASE is not a repo root. Read-only:
        ls-files stages nothing. A present-but-unreadable
        .gitignore (loop/FIFO/non-UTF-8) fails loud instead of
        reading as absent."""
        try:
            top = subprocess.run(
                ["git", "-C", str(BASE), "rev-parse",
                 "--show-toplevel"],
                capture_output=True, timeout=10,
                stdin=subprocess.DEVNULL)
            if top.returncode != 0:
                return None, None
            toplevel = top.stdout.decode(
                "utf-8", "surrogateescape").strip()
            if Path(toplevel).resolve() != Path(BASE).resolve():
                return None, None
            listed = subprocess.run(
                ["git", "-C", str(BASE), "ls-files", "-z"],
                capture_output=True, timeout=10,
                stdin=subprocess.DEVNULL)
            if listed.returncode != 0:
                return None, None
        except (OSError, subprocess.TimeoutExpired):
            return None, None
        tracked = [entry for entry in listed.stdout.decode(
            "utf-8", "surrogateescape").split("\0") if entry]
        gitignore = Path(BASE) / ".gitignore"
        if not _path_present(gitignore, ".gitignore"):
            return tracked, ""
        try:
            return tracked, gitignore.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"malformed .gitignore at {gitignore}: present "
                f"but unreadable ({type(exc).__name__}) — never "
                f"read as absent") from None

    tracked_files, gitignore_text = _gather_backup_inputs()
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _opacity_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                # Key name withheld: a duplicated key can carry
                # private text, which must never reach the
                # terminal (vulnerability pattern).
                raise ValueError(
                    "duplicate key (name withheld)")
            obj[key] = value
        return obj

    def _opacity_no_constants(name):
        raise ValueError("non-finite constant")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_opacity_no_duplicate_keys,
            parse_constant=_opacity_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({type(exc).__name__}; offending text withheld "
            f"so private text never reaches the terminal)"
            ) from None
    validate_raw_payload(
        payload,
        availability_path=ARCHIVE / "availability.json",
        tracked_files=tracked_files,
        gitignore_text=gitignore_text,
        drift_path=PERSONALITY_DRIFT)
    # Narrow conversion, load + snapshot only (agency pattern):
    # a payload section outside opacity's validation corrupted
    # to the wrong type can still make the engine loader raise
    # AttributeError/TypeError/KeyError inside _subject(); that
    # is malformed input and surfaces as ValueError, zero
    # stdout. Unrelated failures propagate unmasked. The loader
    # message is withheld (it can quote payload text) with no
    # chained traceback carrying it.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}; offending values "
            f"withheld)") from None
    from .consolidate import ConsolidationError
    try:
        view_size = len(subject.workspace.view().experiences)
    except ConsolidationError:
        # Availability validated above; a failure here means it
        # changed under us. Still ValueError, zero stdout, and
        # the journal text stays withheld.
        raise ValueError(
            f"malformed availability journal at "
            f"{ARCHIVE / 'availability.json'}: view rebuild "
            f"failed (offending values withheld)") from None
    rep = opacity_report(
        state,
        availability_path=ARCHIVE / "availability.json",
        view_size=view_size,
        tracked_files=tracked_files,
        gitignore_text=gitignore_text,
        drift_path=PERSONALITY_DRIFT)
    print(format_opacity_report(rep), end="")
    return 0


def cmd_humor(args):
    """Humor audit (Domain 33): history-trace channels — marker
    trace (humor-family lexicon matched against record concepts;
    marker records of total, per-term counts, by source and by
    agency generated_by class, first/last/span, last-100-ticks
    vs lifetime; trace-present / trace-absent, fresh store named
    vacuous), partner specificity (relationship count and
    distinct familiarity values, exact; identical-template /
    differentiated / single / none), comic-preference state
    (authored vs learned preferences, lexicon-matching count by
    key/tag, count only; comic-preference-present /
    no-comic-preference / no-preferences) — summary counts by
    class, explicitly not a humor score, plus explicit gap
    lines: prompted vs unprompted not recorded, partner response
    not recorded, renderer wordplay vs history-shaped humor
    indistinguishable, paraphrase robustness untested, no
    longitudinal probe run, marker presence is lexicon
    bookkeeping not amusement, no humor/amusement/consciousness
    claim. It installs no joke generation and does not measure
    humor or consciousness.

    Read-only: the raw payload is pre-validated from a mode=ro
    read before the subject is constructed (the loader would
    otherwise rebuild a missing/falsy section as empty and
    default missing fields, printing measured zeros over a
    corrupted store — friction/vulnerability pattern), then
    humor_report() is a pure read of one inspect() snapshot and
    the report dict is built in full before anything is printed,
    so a malformed store raises ValueError before any partial
    report reaches stdout. This command reads no sidecar, never
    writes the store, and mints nothing on a fresh store — it
    owns no state, so any write would be a defect. Undefined
    values (first/last marker tick and span with no marker
    record) render undefined-as-absent, never quiet zeros.
    I/O-class failures (missing/unreadable DB, sqlite errors)
    propagate unmasked.
    """
    from .humor import (format_humor_report, humor_report,
                        validate_raw_payload)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _humor_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                # Key name withheld: a duplicated key can carry
                # private text, which must never reach the
                # terminal (vulnerability pattern).
                raise ValueError(
                    "duplicate key (name withheld)")
            obj[key] = value
        return obj

    def _humor_no_constants(name):
        raise ValueError("non-finite constant")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_humor_no_duplicate_keys,
            parse_constant=_humor_no_constants)
    except (ValueError, RecursionError, TypeError) as exc:
        # TypeError: a non-text payload cell (integer/null blob)
        # is malformed input on this command's contract too,
        # never a leaked loader error.
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({type(exc).__name__}; offending text withheld "
            f"so private text never reaches the terminal)"
            ) from None
    validate_raw_payload(payload)
    # Narrow conversion, load + snapshot only (agency pattern):
    # a payload section outside humor's validation corrupted to
    # the wrong type can still make the engine loader raise
    # AttributeError/TypeError/KeyError inside _subject(); that
    # is malformed input and surfaces as ValueError, zero stdout.
    # Unrelated failures propagate unmasked. The loader message
    # is withheld (it can quote payload text) with no chained
    # traceback carrying it.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}; offending values "
            f"withheld)") from None
    rep = humor_report(state)
    print(format_humor_report(rep), end="")
    return 0


def cmd_culture(args):
    """Culture audit (Domain 34): local-history channels — local
    category vocabulary (deferral buckets total / seeded-default
    work+personal / non-default count only, distinct gate values,
    open items; default-only / extended / none / absent),
    interpretive history (narrative claims total, at-floor,
    distinct confidences, updated_tick min/max, ticks since most
    recent; active / stale / none), association web (total, max
    strength undefined-as-absent at 0, distinct strengths;
    present / absent-measured), partner/context differentiation
    (relationship count and distinct familiarity values, exact;
    identical-template / differentiated / single / none, plus
    social-anchor people measured or absent-named), preference
    recency (learned vs authored, most recent learned
    updated_tick and ticks since; recent / stale / no-learned) —
    summary counts by class, explicitly not a culture or
    situatedness score, plus explicit gap lines: no comparable
    agent exposed to different local conventions run (V4
    discriminating test, live twin Jay-gated), no
    ambiguous-situation probe without explicit reminders, norm
    judgments/expectations/strategies unmeasured, renderer
    generic cultural description vs local-history-shaped
    interpretation indistinguishable, differentiation is not
    stereotype and no profile is normative, no
    belonging/identity/culture claim. Scope: the article applies
    only where situatedness or accumulated participation is part
    of the represented capacity. It installs no cultural
    identity and does not measure culture or consciousness.

    Read-only: the raw payload and both sidecars (deferrals,
    social anchors) are pre-validated from a mode=ro read before
    the subject is constructed (the loader would otherwise
    rebuild a missing/falsy section as empty and default missing
    fields, and the deferral/anchor trackers would present
    seeded defaults / an empty ledger over absent or corrupted
    sidecars — humor/vulnerability pattern), then
    culture_report() is a pure read of one inspect() snapshot and
    the report dict is built in full before anything is printed,
    so a malformed store or sidecar raises ValueError before any
    partial report reaches stdout. Never writes the store or any
    sidecar, and mints none on a fresh store — this command owns
    no state, so any write would be a defect. Undefined values
    (absent-sidecar counts, claim/preference recency with none,
    association max strength at 0) render undefined-as-absent,
    never quiet zeros. I/O-class failures (missing/unreadable
    DB, sqlite errors) propagate unmasked.
    """
    from .culture import (culture_report, format_culture_report,
                          validate_raw_payload)
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _culture_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                # Key name withheld: a duplicated key can carry
                # private text, which must never reach the
                # terminal (vulnerability pattern).
                raise ValueError(
                    "duplicate key (name withheld)")
            obj[key] = value
        return obj

    def _culture_no_constants(name):
        raise ValueError("non-finite constant")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_culture_no_duplicate_keys,
            parse_constant=_culture_no_constants)
    except (ValueError, RecursionError, TypeError) as exc:
        # TypeError: a non-text payload cell (integer/null blob)
        # is malformed input on this command's contract too,
        # never a leaked loader error. Raised outside the except
        # block so no exception chain carries offending text.
        parse_error = type(exc).__name__
    else:
        parse_error = None
    if parse_error is not None:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({parse_error}; offending text withheld "
            f"so private text never reaches the terminal)")
    validate_raw_payload(
        payload, deferrals_path=DEFERRALS,
        social_anchors_path=SOCIAL_ANCHORS)
    # Narrow conversion, load + snapshot only (agency pattern): a
    # payload section outside culture's validation corrupted to
    # the wrong type can still make the engine loader raise
    # AttributeError/TypeError/KeyError inside _subject(); that
    # is malformed input and surfaces as ValueError, zero stdout.
    # Unrelated failures propagate unmasked. The loader message
    # is withheld (it can quote payload text) with no chained
    # traceback carrying it.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        load_error = type(exc).__name__
    else:
        load_error = None
    if load_error is not None:
        # Raised outside the except block so no exception chain
        # carries the loader message.
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({load_error}; offending values withheld)")
    rep = culture_report(
        state, deferrals_path=DEFERRALS,
        social_anchors_path=SOCIAL_ANCHORS)
    print(format_culture_report(rep), end="")
    return 0


def cmd_conflicts(args):
    """Contradiction-flag report (Domain 24): every flag in the
    proposals journal, one line each, for waker adjudication.

    Read-only: the journal is read directly with plain json.load —
    deliberately NOT through consolidate.load_journal, whose
    backup-restore path can rewrite the primary and read a corrupt
    primary as empty (a corrupt journal would then report a lying
    "0 flags"). The report dict is built in full before anything is
    printed, so a malformed journal raises before any partial report.
    Never writes the store or any sidecar, and mints none on a fresh
    store — this command owns no state, so any write would be a
    defect. The flagged-in-live-view count is measured from the live
    view's record ids, never assumed.
    """
    from .conflicts import conflicts_report, format_conflicts_report
    subject = _subject()
    tick = subject.inspect()["engine"]["tick"]
    view = subject.workspace.view()
    view_ids = getattr(view, "record_ids", None)
    if view_ids is None:
        # Defensive fallback: view() always carries record_ids, but a
        # view without them must never misattribute — fall back to the
        # side-channel the view itself just populated.
        view_ids = subject.workspace._last_view_ids
    rep = conflicts_report(PROPOSALS / "proposals.json", tick,
                           view_ids=set(view_ids))
    print(format_conflicts_report(rep, show_all=args.all), end="")
    return 0


def cmd_motivation(args):
    """Motivation report (Domain 7): per-need level/felt band, conduct
    share, near-tie involvement, narrative claims — one place that puts
    pressure, selection, contest, and stated priority side by side.

    Read-only: motivation_report() is a pure read of the live store
    plus the followthrough, ambivalence, and goals sidecars, and the
    report dict is built in full before anything is printed, so a
    malformed store or sidecar raises before any partial report. Never
    writes the store or any sidecar, mints none on a fresh store, and
    owns no sidecar of its own — this command owns no state, so any
    write would be a defect. A missing ambivalence sidecar renders
    the near-tie columns "none"; a fresh store reports "no motivation
    signals" with every row present at its seeded-default level.
    """
    from .motivation import format_motivation_report, motivation_report
    subject = _subject()
    tracker = getattr(subject.workspace, "interoception_tracker", None)
    if tracker is None:
        from .interoception import InteroceptionTracker
        tracker = InteroceptionTracker(INTEROCEPTION)
    rep = motivation_report(
        subject, ambivalence_path=AMBIVALENCE,
        followthrough=FOLLOWTHROUGH, goals=GOALS,
        interoception_tracker=tracker)
    print(format_motivation_report(rep), end="")
    return 0


def cmd_decisions(args):
    """Decisions report (Domain 14): habit-bypass counterfactual
    traces — chosen vs foregone pairs, per-habit counts, margin
    min/max/mean, last-100-tick rate, most recent trace — plus
    ambivalence onsets and near-ties under motivation's definitions.

    Read-only: decisions_report() is a pure read of the
    counterfactual and ambivalence sidecars plus the current tick,
    and the report dict is built in full before anything is printed,
    so a malformed sidecar raises before any partial report. Never
    writes the store or any sidecar, mints none on a fresh store,
    and owns no sidecar of its own — this command owns no state, so
    any write would be a defect. A missing sidecar renders its
    defined empty line naming the absent sidecar; the rate at tick 0
    renders undefined, never a quiet zero.
    """
    from .decisions import decisions_report, format_decisions_report
    subject = _subject()
    rep = decisions_report(
        subject.engine.state.tick,
        counterfactual_path=COUNTERFACTUAL,
        ambivalence_path=AMBIVALENCE)
    print(format_decisions_report(rep), end="")
    return 0


def cmd_learning(args):
    """Learning report (Domain 15): the existing learning signals in
    one readout, with Article 15's distinction as the headline —
    parameter-like change (formed habits with bypass counts,
    learned vs authored preferences, narrative claims with
    confidence/staleness/at-floor flags) vs memory-assisted change
    (grown vs authored records with salience share R, expectation
    outcomes), plus prediction-error traces and their rate over the
    last 100 prediction-carrying events. It installs no new learning
    mechanism; it only makes existing learning inspectable, and no
    count is presented as evidence of felt learning.

    Read-only: learning_report() is a pure read of one inspect()
    snapshot plus the salience tracker and the prediction-errors
    sidecar, and the report dict is built in full before anything
    is printed, so a malformed store or sidecar raises before any
    partial report. Never writes the store or any sidecar, mints
    none on a fresh store, and owns no sidecar of its own — this
    command owns no state, so any write would be a defect. A missing
    prediction-errors sidecar renders its defined empty line naming
    the absent sidecar; R and the trace rate render undefined when
    they have no denominator, never a quiet zero.
    """
    from .learning import format_learning_report, learning_report
    subject = _subject()
    rep = learning_report(
        subject.inspect(), _tracker(subject),
        prediction_path=PREDICTION_ERRORS)
    print(format_learning_report(rep), end="")
    return 0


def cmd_prospection(args):
    """Prospection report (Domain 18): the future-facing signals in
    one readout — prospective levels, concerns (prospective:-
    prefixed counted), commitments (open/overdue/due-soon/kept/
    broken/released, nearest due tick), expectations (by status,
    lead-time min/max/mean, resolved-after-due), open deferral
    items, prediction-error traces with their last-100 rate, and
    EMA expectation entries — plus explicit gap lines: pre-deadline
    resource allocation and contingency-plan response are not
    measured, and future-mentioning prose is not counted as
    prospection. It installs no anticipation mechanism; no count
    is presented as evidence of felt anticipation and no
    anxiety/dread claim is made.

    Read-only: the raw payload sections are pre-validated from a
    mode=ro read before the subject is constructed (the loader
    would otherwise rebuild a missing/falsy section as empty and
    print measured zeros), then prospection_report() is a pure
    read of one inspect() snapshot plus the prediction-errors,
    deferrals, and expectations sidecars, and the report dict is
    built in full before anything is printed, so a malformed
    store or sidecar raises before any partial report. Never writes the store or
    any sidecar, mints none on a fresh store, and owns no sidecar
    of its own — this command owns no state, so any write would be
    a defect. A missing sidecar renders its defined absent line;
    lead-time stats, nearest due tick, EMA maxima, and the trace
    rate render undefined when they have no denominator, never a
    quiet zero.
    """
    from .prospection import (
        format_prospection_report,
        prospection_report,
        validate_raw_payload,
    )
    # Pre-validate the raw payload sections before _subject():
    # the engine loader silently rebuilds a missing or falsy
    # continuity/commitments/expectations/concerns section as
    # empty, so the inspect() snapshot alone cannot distinguish
    # a corrupted store from a measured-empty one — it would
    # print a full zero report (quiet zero). The payload is read
    # read-only (mode=ro); missing/falsy/wrong-typed required
    # sections raise ValueError with no stdout. I/O-class
    # failures (missing/unreadable DB, sqlite errors) propagate
    # unmasked — they are not malformed-payload findings.
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")
    def _no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj
    def _no_constants(name):
        raise ValueError(f"non-finite constant {name}")
    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload)
    # Scope of this conversion, deliberately narrow: only the store
    # load + snapshot of this read-only report. A payload section
    # corrupted to the wrong type (e.g. continuity.commitments as
    # a list) makes the engine's from_dict raise AttributeError /
    # TypeError / KeyError during _subject(), before
    # prospection_report's own ValueError validation can run; the
    # spec requires malformed input to surface as ValueError with
    # no partial stdout. Engine and cartridge stay untouched, and
    # unrelated failures (OSError, sqlite errors, ...) still
    # propagate unmasked. The original exception is chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = prospection_report(
        state,
        prediction_path=PREDICTION_ERRORS,
        deferrals_path=DEFERRALS,
        expectations_path=EXPECTATIONS)
    print(format_prospection_report(rep), end="")
    return 0


def cmd_agency(args):
    """Agency report (Domain 19): initiation source, commitment
    authorship, postponement state vs gate, and refusal cause in
    one readout — record counts by generated_by class (lifetime
    and last 100 ticks; voluntary/wake/answered labelled
    parent-agent authored, cron schedule initiation external and
    not in the store), commitments by actor/status with
    self-authored counts, prompt-expectation outcomes with
    refused-stale-view (stale-view policy) separated from
    let-pass/deferred (priority-structure outcomes), deferral
    buckets vs current weariness (the existing composition) and
    inbox depth, and conduct causal reach (lifetime/window action
    shares, formed habits at/above bypass, bypass traces) — plus
    explicit gap lines: self-started projects and
    commitment-initiated action are not measured, schedule/wake
    initiation is external, refusal cause beyond the recorded
    outcome is not inferred, and no autonomy/disobedience claim
    is made. It installs no self-project or priority mechanism.

    Read-only: the raw payload sections are pre-validated from a
    mode=ro read before the subject is constructed (the loader
    would otherwise rebuild a missing/falsy section as empty and
    print measured zeros), then agency_report() is a pure read of
    one inspect() snapshot plus the deferrals, personality-drift,
    and counterfactual sidecars and the inbox directory, and the
    report dict is built in full before anything is printed, so a
    malformed store or sidecar raises before any partial report.
    Never writes the store or any sidecar, mints none on a fresh
    store (an absent deferrals sidecar is the defined
    never-fired none), and owns no sidecar of its own — this
    command owns no state, so any write would be a defect.
    """
    from .agency import (
        agency_report,
        format_agency_report,
        validate_raw_payload,
    )
    # Pre-validate the raw payload sections before _subject():
    # the engine loader silently rebuilds a missing or falsy
    # workspace/records/continuity section as empty, so the
    # inspect() snapshot alone cannot distinguish a corrupted
    # store from a measured-empty one — it would print a full
    # zero report (quiet zero). The payload is read read-only
    # (mode=ro); missing/falsy/wrong-typed required sections
    # raise ValueError with no stdout. I/O-class failures
    # (missing/unreadable DB, sqlite errors) propagate unmasked —
    # they are not malformed-payload findings.
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")
    def _agency_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj
    def _agency_no_constants(name):
        raise ValueError(f"non-finite constant {name}")
    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_agency_no_duplicate_keys,
            parse_constant=_agency_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload)
    # Scope of this conversion, deliberately narrow: only the
    # store load + snapshot of this read-only report. A payload
    # section corrupted to the wrong type makes the engine's
    # from_dict raise AttributeError / TypeError / KeyError
    # during _subject(), before agency_report's own ValueError
    # validation can run; malformed input must surface as
    # ValueError with no partial stdout. Engine and cartridge
    # stay untouched, and unrelated failures (OSError, sqlite
    # errors, ...) still propagate unmasked. The original
    # exception is chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = agency_report(
        state,
        deferrals_path=DEFERRALS,
        drift_path=PERSONALITY_DRIFT,
        counterfactual_path=COUNTERFACTUAL,
        inbox_path=INBOX)
    print(format_agency_report(rep), end="")
    return 0


def cmd_environment(args):
    """Environment report (Domain 20): setting state, operational
    trace, and the descriptive-vs-operational separation in one
    readout — location (unknown is never set), present_others,
    sensorium channels vs defaults with per-tick need deltas
    (sensorium.py's computation, reused), per-need summed deltas
    with a frozen-default-constant vs varied-wired verdict,
    records by source (perception stated plainly; descriptive
    place/object content in record text not counted and not
    coupling), learned vs authored preferences, and association
    count + max strength (undefined when none) — plus explicit
    gap lines: no place/affordance field in the record schema,
    conduct selection takes needs/pressures/habits only
    (code-audit statement), no navigation/object-use outcome
    recorded, setting variation never recorded so
    identical-across-settings is untested, and the wrapper path
    now sends sensorium/location/present_others setting (mind
    note, Dec 19 2026; code-audit statement).
    No attachment/territoriality/familiarity claim is made. It
    installs no territoriality, staged location, or synthetic
    sensorium event.

    Read-only: the raw payload sections are pre-validated from a
    mode=ro read before the subject is constructed (the loader
    would otherwise default a missing location/present_others/
    sensorium/preferences/associations section and rebuild a
    missing workspace/records section as empty, printing
    measured zeros), then environment_report() is a pure read of
    one inspect() snapshot plus the cartridge sensitivities, and
    the report dict is built in full before anything is printed,
    so a malformed store raises before any partial report. Never
    writes the store or any sidecar, mints none on a fresh
    store, and owns no sidecar of its own — this command owns
    no state, so any write would be a defect.
    """
    from .environment import (
        environment_report,
        format_environment_report,
        validate_raw_payload,
    )
    # Pre-validate the raw payload sections before _subject():
    # the engine loader silently defaults a missing
    # location/present_others/sensorium/preferences/associations
    # section (and a preference entry's missing learned/
    # updated_tick fields) and rebuilds a missing or falsy
    # workspace/records
    # section as empty, so the inspect() snapshot alone cannot
    # distinguish a corrupted store from a measured-empty one —
    # it would print a full zero report (quiet zero). The
    # payload is read read-only (mode=ro); missing/falsy/
    # wrong-typed required sections raise ValueError with no
    # stdout. I/O-class failures (missing/unreadable DB, sqlite
    # errors) propagate unmasked — they are not
    # malformed-payload findings.
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")
    def _environment_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj
    def _environment_no_constants(name):
        raise ValueError(f"non-finite constant {name}")
    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_environment_no_duplicate_keys,
            parse_constant=_environment_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload)
    # Scope of this conversion, deliberately narrow: only the
    # store load + snapshot of this read-only report. A payload
    # section corrupted to the wrong type makes the engine's
    # from_dict raise AttributeError / TypeError / KeyError
    # during _subject(), before environment_report's own
    # ValueError validation can run; malformed input must
    # surface as ValueError with no partial stdout. Engine and
    # cartridge stay untouched, and unrelated failures (OSError,
    # sqlite errors, ...) still propagate unmasked. The
    # original exception is chained.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    rep = environment_report(
        state, subject.engine.cartridge.sensory_sensitivity)
    print(format_environment_report(rep), end="")
    return 0


def cmd_personality(args):
    """Personality report (Domain 16): conduct stability (lifetime
    and trailing-window action shares, drift L1, window-half split
    L1) plus disposition causal reach (formed habits with bypass
    counts, counterfactual bypass traces total and in the last 100
    ticks), learned vs authored preferences, and narrative claims
    with confidence/staleness/at-floor flags. It installs no
    disposition or quirk; the final line names the
    context-conditioning gap (window rows carry tick+action only),
    and no number is presented as evidence of felt personality.

    Read-only: personality_report() is a pure read of one inspect()
    snapshot plus the personality-drift and counterfactual sidecars,
    and the report dict is built in full before anything is
    printed, so a malformed store or sidecar raises before any
    partial report. Never writes the store or any sidecar, mints
    none on a fresh store, and owns no sidecar of its own — this
    command owns no state, so any write would be a defect. A missing
    sidecar renders its defined empty line naming the absent
    sidecar; drift and half-split render insufficient below their
    window floors, never a quiet zero.
    """
    from .personality_report import (
        format_personality_report,
        personality_report,
    )
    subject = _subject()
    rep = personality_report(
        subject.inspect(),
        drift_path=PERSONALITY_DRIFT,
        counterfactual_path=COUNTERFACTUAL)
    print(format_personality_report(rep), end="")
    return 0


def cmd_mood(args):
    """Mood-gain observability report (Domain 9/10): the live mood
    residues and fast deviations, the record ids in the current live
    view receiving the +0.5 mood boost, the ids that would receive it
    if fast deviations settled, and per-pressure reach counts into
    the store.

    Read-only: mood_report() is a pure read of the live provider
    pair plus the store records and the live view, and the report
    dict is built in full before anything is printed, so a malformed
    sidecar raises before any partial report (the MoodTracker
    constructor fails loud at _subject() time, before a line is
    printed). Never writes the store or any sidecar, mints none on a
    fresh store, and owns no sidecar of its own — this command owns
    no state, so any write would be a defect. No mood tracker
    configured renders "no mood state"; a tracker with no residues
    renders "no residues"; residues all below threshold render "no
    residue above threshold" with the threshold value — never a
    quiet zero. The live view is built to find boosted-now ids; view
    construction is itself read-only (in-memory side-channels only).
    """
    from .mood import format_mood_report, mood_report
    subject = _subject()
    ws = subject.workspace
    tracker = getattr(ws, "mood_tracker", None)
    if tracker is None:
        rep = mood_report(None, None, ws.records, view_ids=())
    else:
        provider = ws.mood_provider
        state = provider() if provider is not None else None
        if isinstance(state, tuple) and len(state) == 2:
            residues, fast = state
        else:
            residues, fast = {}, {}
        ws.view()
        rep = mood_report(residues, fast, ws.records,
                          view_ids=ws._last_view_ids)
    print(format_mood_report(rep), end="")
    return 0


def cmd_gains(args):
    """Affect-gain firing ledger report (Domain 10): total firings per
    gain, most recent firings (tick, record id, gain), firings-per-
    100-ticks rate, near-miss totals, and the current would-be counts
    (records that would fire if fast deviations settled, as `mind
    mood` reports them).

    Read-only: gains_report() is a pure read of the ledger sidecar
    plus the mood report, and the report dict is built in full before
    anything is printed, so a malformed sidecar raises before any
    partial report (the GainLedger constructor fails loud here, before
    a line is printed). Never writes the store or any sidecar, mints
    none on a fresh store, and owns no writes of its own — the ledger
    is written only from the waking-tick path. No ledger renders "no
    ledger — no gain firings recorded yet"; no ticks elapsed renders
    the rate undefined — never a quiet zero. The live view is built to
    find the mood would-be counts, as `mind mood` does; view
    construction is itself read-only (in-memory side-channels only).
    """
    from .gains import GainLedger, format_gains_report, gains_report
    from .mood import mood_report
    subject = _subject()
    ws = subject.workspace
    # No sidecar yet is the defined empty state, never a quiet zero —
    # and constructing the ledger must not mint one. A present but
    # corrupt sidecar still fails loud here (GainLedger raises) before
    # any report line.
    ledger = GainLedger(GAINS) if GAINS.exists() else None
    tracker = getattr(ws, "mood_tracker", None)
    if tracker is None:
        mood_rep = mood_report(None, None, ws.records, view_ids=())
    else:
        provider = ws.mood_provider
        state = provider() if provider is not None else None
        if isinstance(state, tuple) and len(state) == 2:
            residues, fast = state
        else:
            residues, fast = {}, {}
        ws.view()
        mood_rep = mood_report(residues, fast, ws.records,
                               view_ids=ws._last_view_ids)
    rep = gains_report(ledger, mood_rep, subject.engine.state.tick)
    print(format_gains_report(rep), end="")
    return 0


class _HouseFishScanner:
    """Streaming top-level-key scanner for home_sim state.json.

    The affect snapshot needs only the fish hunger/alive fields.
    Reading the whole house state with json.loads would materialize
    the diary and notes (private text) in memory to get them, so
    this scanner walks the whole top-level object in chunks,
    structurally validating every non-fish value character by
    character without retaining or decoding it (duplicate
    top-level keys and malformed trailing content refuse rather
    than being skipped past), and captures only the small fish
    object raw for json.loads. Diary/notes contents are never
    materialized
    as Python objects, never decoded, and never retained; at most
    a transient read chunk passes through the buffer.
    """

    def __init__(self, path):
        self._fh = open(path, encoding="utf-8")
        self._buf = ""
        self._pos = 0
        self._eof = False

    def close(self):
        self._fh.close()

    def _fill(self):
        if self._pos >= len(self._buf) and not self._eof:
            self._buf = self._fh.read(8192)
            self._pos = 0
            if not self._buf:
                self._eof = True

    def peek(self):
        self._fill()
        return self._buf[self._pos] if self._pos < len(self._buf) \
            else ""

    def next(self):
        ch = self.peek()
        if ch:
            self._pos += 1
        return ch

    def skip_ws(self, capture=None):
        # NB: "" in " \t\r\n" is True, so EOF must be guarded
        # explicitly or this loops forever at end of file.
        while self.peek() and self.peek() in " \t\r\n":
            ch = self.next()
            if capture is not None:
                capture.append(ch)

    def expect(self, wanted):
        self.skip_ws()
        if self.next() != wanted:
            raise ValueError("malformed house state")

    def _take(self, capture=None):
        ch = self.next()
        if not ch:
            raise ValueError("malformed house state")
        if capture is not None:
            capture.append(ch)
        return ch

    def scan_string(self, capture=None):
        """Consume one JSON string, validating escapes/structure.

        Returns the decoded string iff captured (top-level keys and
        the fish object only); skipped strings are validated
        character by character and never retained or decoded, so
        diary text is checked for well-formedness without ever
        materializing as a Python string.
        """
        if self._take(capture) != '"':
            raise ValueError("malformed house state")
        raw = ['"'] if capture is not None else None
        while True:
            ch = self.next()
            if not ch or ord(ch) < 0x20:
                raise ValueError("malformed house state")
            if capture is not None:
                capture.append(ch)
            if raw is not None:
                raw.append(ch)
            if ch == "\\":
                esc = self.next()
                if esc not in '"\\/bfnrtu':
                    raise ValueError("malformed house state")
                if capture is not None:
                    capture.append(esc)
                if raw is not None:
                    raw.append(esc)
                if esc == "u":
                    for _ in range(4):
                        hexch = self.next()
                        if hexch not in "0123456789abcdefABCDEF":
                            raise ValueError("malformed house state")
                        if capture is not None:
                            capture.append(hexch)
                        if raw is not None:
                            raw.append(hexch)
            elif ch == '"':
                break
        if raw is not None:
            return json.loads("".join(raw))
        return None

    def scan_value(self, capture=None, depth=0):
        """Consume one JSON value, validating its structure.

        Recursive-descent over the JSON grammar: objects, arrays,
        strings, numbers, and literals are each checked for
        well-formedness (matched brackets, colons/commas in place,
        valid escapes and number/literal tokens) without retaining
        or decoding anything unless ``capture`` is given (the fish
        object only). Malformed content anywhere — including after
        the fish section — raises instead of being skipped past.
        """
        if depth > 200:
            raise ValueError("malformed house state")
        self.skip_ws(capture)
        ch = self.peek()
        if ch == '"':
            self.scan_string(capture)
        elif ch == "{":
            self._take(capture)
            self.skip_ws(capture)
            if self.peek() == "}":
                self._take(capture)
                return
            while True:
                self.skip_ws(capture)
                self.scan_string(capture)
                self.skip_ws(capture)
                if self._take(capture) != ":":
                    raise ValueError("malformed house state")
                self.scan_value(capture, depth + 1)
                self.skip_ws(capture)
                sep = self._take(capture)
                if sep == "}":
                    return
                if sep != ",":
                    raise ValueError("malformed house state")
        elif ch == "[":
            self._take(capture)
            self.skip_ws(capture)
            if self.peek() == "]":
                self._take(capture)
                return
            while True:
                self.scan_value(capture, depth + 1)
                self.skip_ws(capture)
                sep = self._take(capture)
                if sep == "]":
                    return
                if sep != ",":
                    raise ValueError("malformed house state")
        elif ch:
            token = []
            while self.peek() and self.peek() not in ",}] \t\r\n":
                token.append(self._take(capture))
            text = "".join(token)
            if text not in ("true", "false", "null") and not \
                    _HOUSE_NUMBER_RE.match(text):
                raise ValueError("malformed house state")
        else:
            raise ValueError("malformed house state")


_HOUSE_NUMBER_RE = re.compile(
    r"-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?\Z")


def _house_no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("house fish section has duplicate keys")
        obj[key] = value
    return obj


def _read_house_fish(path):
    """Return {"fish": {...}} from house state, diary never read in.

    The WHOLE top-level object is walked and structurally validated
    (skipped values included, never retained/decoded): duplicate
    top-level keys — fish above all — refuse rather than silently
    first-winning where json.loads would last-win, and malformed
    content after the fish section refuses instead of being ignored
    past an early return. The captured fish object itself is parsed
    with a duplicate-refusing object_pairs_hook, so duplicate keys
    nested inside fish refuse instead of silently last-winning.
    Raises ValueError/OSError on missing/malformed state; the caller
    degrades to the named house-state-unavailable snapshot gap.
    """
    scanner = _HouseFishScanner(path)
    try:
        scanner.expect("{")
        scanner.skip_ws()
        if scanner.peek() == "}":
            raise ValueError("house state has no fish section")
        seen_keys = set()
        fish = None
        while True:
            scanner.skip_ws()
            key = scanner.scan_string(capture=[])
            if key in seen_keys:
                raise ValueError(
                    "house state has duplicate top-level keys")
            seen_keys.add(key)
            scanner.expect(":")
            if key == "fish":
                capture: list[str] = []
                scanner.scan_value(capture)
                fish = json.loads(
                    "".join(capture),
                    object_pairs_hook=_house_no_duplicate_keys)
                if not isinstance(fish, dict):
                    raise ValueError("house fish section malformed")
            else:
                scanner.scan_value()  # validated, never retained
            scanner.skip_ws()
            ch = scanner.next()
            if ch == "}":
                break
            if ch != ",":
                raise ValueError("malformed house state")
        scanner.skip_ws()
        if scanner.peek():
            raise ValueError("malformed house state")
        if fish is None:
            raise ValueError("house state has no fish section")
        return {"fish": fish}
    finally:
        scanner.close()


def _affect_snapshot():
    """Gather external state for one affect sample, degrading alone.

    Each input (store inspect, mood provider, house fish section,
    wake stamp) is gathered in its OWN guard: a mood-provider
    failure cannot discard an already-gathered store state, and a
    store failure cannot discard the house fish. A failure yields
    None for that input and build_snapshot records the named gap.
    A sample is never blocked by snapshot trouble — the report side
    is the primary record. No private text is read: the house fish
    fields come through _read_house_fish, which never materializes
    diary/notes contents.
    """
    from .affect_alignment import build_snapshot
    state = None
    subject = None
    try:
        subject = _subject()
        state = subject.inspect()
    except Exception:
        state = None
    mood_pair = None
    try:
        provider = getattr(subject.workspace, "mood_provider", None) \
            if subject is not None else None
        if provider is not None:
            mood_pair = provider()
    except Exception:
        mood_pair = None
    house = None
    try:
        house = _read_house_fish(
            BASE / "home_sim" / "state" / "state.json")
    except Exception:
        house = None
    return build_snapshot(state=state, mood_pair=mood_pair, house=house,
                          wake_stamp=_read_wake_liveness())

def cmd_affect_alignment(args):
    """Affect-alignment ledger (2026-12-29): sample / close / report.

    Sample records the chosen self-report first (validated before any
    snapshot is taken, so a malformed report writes nothing), then a
    tooling snapshot of external state; snapshot sections degrade to
    explicit nulls + named gaps, never a crash, never a quiet zero.
    Close appends a closure line; sample lines are never rewritten.
    Report is read-only, mints no sidecar on a fresh store, and
    prints counts beside every classification — no alignment score.
    """
    from .affect_alignment import (AffectLedger, alignment_report,
                                   format_alignment_report)
    action = getattr(args, "affect_action", None) or "report"
    ledger = AffectLedger(AFFECT_ALIGNMENT)
    try:
        if action == "sample":
            from .affect_alignment import validate_report
            validate_report(args.own_words, args.labels, args.intensity,
                            args.lean, args.confidence, args.trigger,
                            args.context, args.briefing_seen,
                            args.notes)
            snap = _affect_snapshot()
            row = ledger.record_sample(
                own_words=args.own_words, labels=args.labels,
                intensity=args.intensity, lean=args.lean,
                confidence=args.confidence, trigger=args.trigger,
                context_category=args.context,
                briefing_seen=args.briefing_seen,
                external=snap["external"], tick=snap["tick"],
                notes=args.notes)
            gaps = row["external"].get("gaps") or []
            print(f"affect sample {row['id']} recorded "
                  f"(tick {row['tick']}, divergence "
                  f"{row['divergence_mechanical']}"
                  + (f", snapshot gaps: {', '.join(gaps)}" if gaps
                     else ", snapshot complete") + ")")
            return 0
        if action == "close":
            followed = {"yes": True, "no": False}.get(args.followed)
            row = ledger.close_sample(
                args.id, action_next=args.action_next,
                action_delay_min=args.delay_min,
                divergence_override=args.divergence,
                followed_lean=followed)
            print(f"affect sample {row['sample_id']} closed")
            return 0
        rep = alignment_report(ledger.entries())
        print(format_alignment_report(rep), end="")
        return 0
    except ValueError as exc:
        print(f"refused — {exc}; nothing recorded.")
        return 1


def cmd_sensorium(args):
    """Sensorium report (Domain 11, Embodiment): the live sensorium
    channel values against their DEFAULT_SENSORIUM defaults, the
    per-tick need deltas at the live values computed from the
    engine's own `_apply_sensorium` formula and the cartridge's
    `sensory_sensitivity`, a frozen-vs-varied verdict per channel,
    and location.

    Read-only: sensorium_report() is a pure read of one inspect()
    snapshot plus the cartridge sensitivities, and the report dict
    is built in full before anything is printed, so a malformed
    store raises before any partial report. Never writes the store
    or any sidecar, mints none on a fresh store, and owns no sidecar
    of its own — this command owns no state, so any write would be
    a defect. Channels with no per-tick need wiring (light,
    social_presence) render "unwired", never a zero delta;
    location `unknown` renders "never set" — never a quiet zero.
    """
    from .sensorium import format_sensorium_report, sensorium_report
    subject = _subject()
    state = subject.inspect()
    rep = sensorium_report(
        state, subject.engine.cartridge.sensory_sensitivity)
    print(format_sensorium_report(rep), end="")
    return 0


def cmd_causality(args):
    """Causality audit report (Domain 22): which represented states
    have measured causal work vs which are decorative vs untested —
    formed-habit bypass traces, state-congruent and mood-residue
    gain firings (ledger + near-miss + mood would-be), relationship
    familiarity distinctness and max contact gap, narrative claims
    at floor, sensorium channels varied vs frozen — plus explicit
    gap lines: renderer/LLM override unconstrained (absent),
    functional contribution only (no intrinsic physical causality
    or integrated-information claim), and attention replay /
    removal-test named as intervention instruments this report
    does not run. It installs no mechanism and fakes no
    intervention result.

    Read-only: the raw payload sections, the counterfactual,
    gains, and mood sidecars, and every other sidecar subject
    construction loads (salience, interoception, familiarity,
    ambivalence, habits, dormancy, expectations, prediction
    errors) are strict-JSON pre-validated from read-only reads
    before the subject is constructed (the loader, the composed
    sidecar parsers, and some construction trackers would
    otherwise default a missing section or a present non-object
    top level, or last-win a duplicate key, printing a quiet
    zero), then causality_report() composes the existing
    instruments as a pure read and the report dict is built in
    full before anything is printed, so malformed input raises
    ValueError with no partial stdout. Never writes the store or
    any sidecar, mints none on a fresh store, and owns no sidecar
    of its own — this command owns no state, so any write would
    be a defect. An absent gains ledger renders never-fired,
    distinct from a present ledger's measured zero. No live view
    is built: the mood would-be count excludes records firing now
    whether or not they are in the view (mood_report's gain-scoped
    exclusion), so view ids cannot change it.
    """
    from .causality import (
        _strict_json_file,
        causality_report,
        format_causality_report,
        validate_mood_sidecar,
        validate_raw_payload,
    )
    # Pre-validate before _subject() (cmd_environment precedent):
    # duplicate keys / non-finite constants in the payload or a
    # relied-on sidecar, and sections the loader defaults, raise
    # ValueError with no stdout. I/O-class failures (missing or
    # unreadable DB, sqlite errors) propagate unmasked.
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT payload FROM subject WHERE id = 1").fetchone()
    finally:
        con.close()
    if row is None:
        raise ValueError(
            "malformed store: no subject snapshot (id=1) — "
            "required sections are missing, not empty")

    def _causality_no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key!r}")
            obj[key] = value
        return obj

    def _causality_no_constants(name):
        raise ValueError(f"non-finite constant {name}")

    try:
        payload = json.loads(
            row[0],
            object_pairs_hook=_causality_no_duplicate_keys,
            parse_constant=_causality_no_constants)
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"malformed store: payload is not valid JSON "
            f"({exc})") from exc
    validate_raw_payload(payload)
    _strict_json_file(COUNTERFACTUAL, "counterfactual")
    _strict_json_file(GAINS, "gain-firings")
    validate_mood_sidecar(MOOD)
    # Every other sidecar _subject() construction loads, same
    # narrow pre-check, scoped to this command: the salience,
    # interoception, and familiarity trackers silently default a
    # present non-object top level (null) to absent, so without
    # this a corrupt sidecar would print a clean full report over
    # silently-defaulted state. Present non-object (or duplicate
    # keys / non-finite constants) raises ValueError here, before
    # construction, zero stdout, file never reset or rewritten.
    # The remaining five already fail loud in their trackers;
    # pre-validating them too keeps the invariant uniform on this
    # path. Tracker/_subject behavior for other commands is
    # deliberately unchanged. (Archive availability and the
    # proposals journal are not read on this path: construction
    # only threads their paths, and no view is built.)
    for _path, _label in (
            (SALIENCE, "salience"),
            (INTEROCEPTION, "interoception"),
            (FAMILIARITY, "familiarity"),
            (AMBIVALENCE, "ambivalence"),
            (HABITS, "habits-formed"),
            (DORMANCY, "authored-dormancy"),
            (EXPECTATIONS, "expectations"),
            (PREDICTION_ERRORS, "prediction-errors")):
        _strict_json_file(_path, _label)
    # Narrow conversion, cmd_environment precedent: a payload
    # section corrupted to the wrong type makes the engine loader
    # raise AttributeError / TypeError / KeyError during
    # _subject(), and a huge-int value in a sidecar a tracker
    # loads there leaks OverflowError from its math.isfinite
    # number check (the mood residue is pre-validated above;
    # this covers the other trackers _subject constructs).
    # Malformed input surfaces as ValueError with no partial
    # stdout. Unrelated failures propagate unmasked.
    try:
        subject = _subject()
        state = subject.inspect()
    except (AttributeError, TypeError, KeyError,
            OverflowError) as exc:
        raise ValueError(
            f"malformed store: payload failed to load "
            f"({type(exc).__name__}: {exc})") from exc
    ws = subject.workspace
    tracker = getattr(ws, "mood_tracker", None)
    if tracker is None:
        mood_inputs = None
    else:
        provider = getattr(ws, "mood_provider", None)
        mood_state = provider() if provider is not None else None
        if not (isinstance(mood_state, tuple)
                and len(mood_state) == 2):
            raise ValueError(
                "malformed mood state: tracker configured but the "
                "provider returned no (residues, fast_deviations) "
                "pair — would-be is unavailable, never a quiet zero")
        residues, fast = mood_state
        mood_inputs = (residues, fast, ws.records, ())
    rep = causality_report(
        state, counterfactual_path=COUNTERFACTUAL,
        gains_path=GAINS, mood_inputs=mood_inputs,
        sensitivities=subject.engine.cartridge.sensory_sensitivity)
    print(format_causality_report(rep), end="")
    return 0


def cmd_predictions(args):
    """Prediction-error report (Domain 21): the engine's own surprise, observed.

    Read-only: the tracker constructor only reads the sidecar, and
    report() is a pure read. This command constructs no subject and
    touches no store — it never writes the sidecar and never mints one
    on a fresh store. A corrupt sidecar raises ValueError (fail loud),
    like the other trackers.
    """
    from .prediction_errors import (
        PredictionErrorTracker,
        format_aggregate_lines,
    )
    tracker = PredictionErrorTracker(PREDICTION_ERRORS)
    rep = tracker.report()
    print("predictions — read-only")
    print(f"  prediction-carrying owned events: {rep['prediction_carrying_events']}")
    print(f"  suprathreshold traces: {rep['traces']}")
    if rep["window_rate"] is None:
        print("  trace rate: undefined — no prediction-carrying events yet")
    else:
        print(f"  trace rate (last {rep['window']} prediction-carrying "
              f"events): {rep['window_rate'] * 100:.1f}% "
              f"({rep['window_traces']} traces)")
    for line in format_aggregate_lines(rep["aggregate"], "  "):
        print(line)
    if not rep["recent"]:
        print("  recent traces: none")
    else:
        print("  recent traces:")
        for r in rep["recent"]:
            print(f"    [tick {r['tick']}] {r['key']}: expected "
                  f"{r['expected']:.2f} -> actual {r['actual']:.2f} "
                  f"(error {r['error']:.2f})")
    if not rep["largest"]:
        print("  largest errors: none")
    else:
        print("  largest errors:")
        for r in rep["largest"]:
            print(f"    [tick {r['tick']}] {r['key']}: expected "
                  f"{r['expected']:.2f} -> actual {r['actual']:.2f} "
                  f"(error {r['error']:.2f})")
    return 0


# -- prompt deferral (Domain 19, 2026-11-12) -------------------------------
# The waker contract's third option: answer / pass / defer. A defer
# places a prompt in a named bucket with a revisit time and a reminder
# commitment to come back. See calibos_mind/deferrals.py for the
# sidecar, the gate, and the ritual; this section is the CLI wiring.

def _deferral_tracker():
    """Load the deferral sidecar (fail loud on a corrupt file).

    A corrupt sidecar raises ValueError from the constructor — that is
    the fail-closed path, never a silent reset. User-input errors
    (unknown bucket, refused gate) are caught by the commands below
    and reported cleanly instead.
    """
    from .deferrals import DeferralTracker
    return DeferralTracker(DEFERRALS)


def _deferral_weariness(subject) -> float:
    """Current weariness: body + open load + social saturation, one number.

    The body term is the existing friction machinery on the engine's
    needs; the load term counts open commitments, pending
    expectations, and prompts waiting in the inbox; the social term
    counts contact events (answered prompts, social-source records)
    in the trailing window, computed live from the workspace records
    at defer time. Computed live, never stored.
    """
    from .deferrals import social_load, weariness
    state = subject.inspect()["continuity"]
    open_comms = sum(1 for c in state["commitments"].values()
                     if c["status"] in {"open", "overdue"})
    open_exps = sum(1 for e in state["expectations"].values()
                    if e["status"] == "pending")
    inbox_n = len(list(INBOX.glob("prompt-*.json")))
    social = social_load(subject.workspace.records,
                         subject.engine.state.tick)
    return weariness(dict(subject.engine.state.needs),
                     open_comms, open_exps, inbox_n, social=social)


def _defer_eligibility_line(subject=None) -> str:
    """One read-only line: weariness + per-bucket defer eligibility.

    Domain 25 (Excessive responsiveness), 2026-12-23. Weariness had
    crossed the work gate in vivo while deferral never fired and
    ``cmd_inbox`` never showed the number, so the transparent
    answer/pass/defer boundary was invisible at the decision point.
    This surfaces it there — and only there: eligibility is stated
    as an option, never an instruction; nothing is deferred, minted,
    or written by viewing (the tracker constructor only reads, and
    an absent sidecar reads as the default work/personal buckets
    without minting deferrals.json).

    Eligibility is the gate decision itself, not a re-derivation:
    ``tracker.decide`` at low urgency and defer_count 0 — a first
    defer, which is what an inbox prompt faces — so the effective
    gate includes the forgotten-item penalty (recorded plus
    currently-overdue) exactly as ``cmd_defer`` would judge it on
    the same state. A repeat defer of an already-parked item can
    face a stricter escalated gate; the line says "first" so it
    never claims otherwise. High urgency is never deferrable on
    weariness alone, and the line says so.

    A malformed or unreadable deferrals sidecar yields a
    named-unavailable line (never a quiet wrong eligibility, never
    a broken inbox view); the corrupt file itself still fails loud
    on every defer path. ``subject=None`` means there is no store
    yet — viewing a prompt must not mint one — so eligibility is
    named-unavailable with no weariness claimed.

    Displayed precision widens past 4 decimals whenever rounding
    would make the printed weariness contradict a printed gate's
    verdict (e.g. weariness 0.54996 against a 0.55 gate must not
    print as 0.5500 beside "not eligible"); away from a gate the
    line keeps its 4-decimal form.
    """
    suffix = "; high urgency never deferrable on weariness alone."
    if subject is None:
        return ("defer option (not an instruction; nothing deferred): "
                "eligibility unavailable — no mind store yet "
                "(mind.db absent), so weariness cannot be computed"
                + suffix)
    w = _deferral_weariness(subject)
    prefix = (f"defer option (not an instruction; nothing deferred): "
              f"weariness {w:.4f}; ")
    try:
        tracker = _deferral_tracker()
    except ValueError:
        # Malformed sidecar: named-unavailable, no traceback, inbox
        # still shown. The exception text is deliberately NOT
        # echoed: validation messages can embed record payload (a
        # crafted release reason once spoofed a fake eligible
        # verdict into this line — critic round 3). The detailed
        # error still fails loud on every defer path.
        return (prefix + "eligibility unavailable — corrupt "
                "deferrals sidecar (a defer command shows the "
                "detailed error)" + suffix)
    except OSError as exc:
        # Unreadable sidecar (directory, permission, symlink loop,
        # ...): named-unavailable by error class only — no path or
        # payload echo, no quiet default eligibility.
        return (prefix + "eligibility unavailable — deferrals "
                f"sidecar unreadable ({type(exc).__name__})" + suffix)
    if not tracker.buckets:
        return (prefix + "no deferral buckets — a low-urgency defer "
                "has nowhere to go" + suffix)
    now = subject.engine.state.tick
    decisions = []
    for name in sorted(tracker.buckets):
        allowed, _reason, gate = tracker.decide(
            bucket_name=name, urgency="low", weariness_value=w,
            defer_count=0, now_tick=now)
        decisions.append((name, allowed, gate))
    decimals = 4
    while decimals < 17 and any(
            (w < gate and float(f"{w:.{decimals}f}")
             >= float(f"{gate:.{decimals}f}"))
            or (w > gate and float(f"{w:.{decimals}f}")
                <= float(f"{gate:.{decimals}f}"))
            for _name, _allowed, gate in decisions):
        decimals += 1
    prefix = (f"defer option (not an instruction; nothing deferred): "
              f"weariness {w:.{decimals}f}; ")
    from .deferrals import display_label
    parts = []
    for name, allowed, gate in decisions:
        verdict = "eligible" if allowed else "not eligible"
        # display_label, not repr: a crafted bucket name must never
        # break the one-line contract or embed a fake verdict
        # (repr leaves `'work' eligible (effective gate 0.0000)`
        # verbatim inside double quotes — critic round 3).
        parts.append(f"{display_label(name)} {verdict} "
                     f"(effective gate {gate:.{decimals}f})")
    return (prefix + "first low-urgency defer: " + ", ".join(parts)
            + suffix)


def _resolve_reminder(subject, reminder_id, *, released, outcome, tick):
    """Settle a deferral reminder commitment, if it is still open.

    A reminder whose commitment is already closed (or never existed)
    is a no-op: settling must never break the deferral it belongs
    to. The caller owns the outcome wording.
    """
    item = subject.continuity.state.commitments.get(reminder_id)
    if item is None or item.status not in {"open", "overdue"}:
        return None
    with subject._transaction():
        item = subject.continuity.state.commitments.get(reminder_id)
        if item is None or item.status not in {"open", "overdue"}:
            return None
        if released:
            subject.release_commitment(reminder_id, outcome=outcome,
                                       tick=tick)
        else:
            subject.continuity.resolve_commitment(
                reminder_id, outcome=outcome, kept=True, tick=tick)
    return item


def _mint_reminder(subject, prompt_id, bucket_name, defer_count,
                   revisit_tick, priority, tick):
    """Mint the reminder commitment for one deferral.

    Actor "self", due at the revisit tick, description naming the
    item, the bucket, and the revisit time — the commitment IS the
    reminder record. The caller owns the transaction.
    """
    return subject.continuity.create_commitment(
        "self",
        f"revisit deferred {prompt_id} in bucket '{bucket_name}' at "
        f"tick {revisit_tick} (defer #{defer_count})",
        tick=tick, due_tick=revisit_tick, importance=priority)


def cmd_defer(args):
    """Defer a queued prompt into a bucket (or re-defer a parked item).

    The id names either a prompt waiting in the inbox (first defer:
    consumed here, like `mind answer`) or an already-deferred item
    (re-defer: count increments, revisit redrawn, priority recomputed).
    The gate is checked BEFORE consuming: a refused defer leaves the
    prompt untouched. High urgency is never deferred on weariness
    alone. On success exactly one reminder commitment is minted and
    the inbox expectation (first defer only) is settled as "deferred".
    """
    from .deferrals import DeferralRefused, priority_for
    from .provider import InboxCognition, StalePromptError, check_prompt_fresh
    pid = _normalize_prompt_id(args.id)
    tracker = _deferral_tracker()
    if args.bucket not in tracker.buckets:
        print(f"defer: no bucket {args.bucket!r} (mind buckets to list).")
        return 1
    subject = _subject()
    now = subject.engine.state.tick
    existing = tracker.items.get(pid)
    if existing is not None \
            and existing["status"] in ("answered", "released"):
        # Closed is terminal: refuse before consuming or minting
        # anything, so no reminder is minted for a dead deferral.
        # (tracker.defer() enforces the same rule as a backstop.)
        print(f"{pid}: already {existing['status']} — closed items are "
              f"terminal; nothing deferred.")
        return 1
    before_count = 0 if existing is None else existing["defer_count"]
    w = _deferral_weariness(subject)
    try:
        allowed, reason, _gate = tracker.decide(
            bucket_name=args.bucket, urgency=args.urgency,
            weariness_value=w, defer_count=before_count, now_tick=now)
    except ValueError as exc:
        print(f"defer: {exc}")
        return 1
    if not allowed:
        print(f"{pid}: defer refused — {reason}. Prompt kept.")
        return 1
    payload = None
    if existing is None:
        provider = InboxCognition(INBOX)
        try:
            payload = provider.consume(pid)
        except ValueError as exc:
            print(f"{pid}: {exc}; nothing consumed.")
            return 1
        try:
            check_prompt_fresh(payload, subject.workspace.sequence,
                               subject.workspace.records)
        except StalePromptError as exc:
            from .inbox_expectations import resolve
            resolve(subject, pid, outcome="refused-stale-view")
            print(f"{pid}: refused — {exc}; prompt discarded.")
            return 1
        text = payload.get("prompt") or ""
        if not text and payload.get("experiences"):
            text = payload["experiences"][0].get("first_person", "")
        if not text:
            text = pid
    else:
        text = existing["text"]
    defer_count = before_count + 1
    revisit_tick = tracker.plan_revisit_tick(
        args.bucket, pid, defer_count, now)
    priority = priority_for(tracker.buckets[args.bucket], defer_count)
    old_reminder = tracker.previous_reminder(pid)
    with subject._transaction():
        reminder = _mint_reminder(subject, pid, args.bucket, defer_count,
                                  revisit_tick, priority, now)
    try:
        item = tracker.defer(pid, args.bucket, text, args.urgency,
                             w, now, reminder.id)
    except DeferralRefused as exc:
        # The pre-check above uses identical inputs, so this cannot
        # fire on a live decision — but if it ever did, the minted
        # reminder must not be left orphaned: release it rather than
        # leaving a commitment the sidecar never recorded.
        _resolve_reminder(subject, reminder.id, released=True,
                          outcome=f"defer refused after mint: {exc}",
                          tick=now)
        print(f"{pid}: {exc}; nothing deferred.")
        return 1
    tracker.save()
    if old_reminder is not None:
        _resolve_reminder(subject, old_reminder, released=False,
                          outcome=f"re-deferred to tick {revisit_tick}",
                          tick=now)
    if payload is not None:
        from .inbox_expectations import resolve
        resolve(subject, pid, outcome="deferred")
        # A person-attributed prompt set aside is still contact with
        # a person (same rule as the let-pass path): register the
        # genuine message-kind event, fail closed.
        _register_person_contact(subject, payload)
    print(f"{pid}: deferred to {args.bucket} (#{item['defer_count']}), "
          f"revisit tick {item['revisit_tick']}; "
          f"reminder {reminder.id[:8]}.")
    return 0


def cmd_revisit(args):
    """The revisit ritual: a random thought + a remembering pass.

    Scans the bucket (or all buckets) for items past their revisit
    window — folding them into the forgotten counts exactly once —
    then surfaces one item drawn at random as the thought to consider
    now, plus the full contents for the remembering pass. Presents
    only: nothing is answered, released, or minted here.
    """
    tracker = _deferral_tracker()
    if args.bucket is not None and args.bucket not in tracker.buckets:
        print(f"revisit: no bucket {args.bucket!r} (mind buckets to list).")
        return 1
    subject = _subject()
    now = subject.engine.state.tick
    report = tracker.revisit(now, args.bucket)
    if any(b["newly_overdue"] for b in report["buckets"].values()):
        tracker.save()
    for name, bucket in report["buckets"].items():
        print(f"== {name} (forgotten: {bucket['forgotten']}) ==")
        for item in bucket["newly_overdue"]:
            print(f"  overdue: {item['prompt_id']} (revisit tick "
                  f"{item['revisit_tick']}, deferred "
                  f"#{item['defer_count']}) — counted as forgotten")
        thought = bucket["random_thought"]
        if thought is not None:
            print(f"  random thought: [{thought['prompt_id']}] "
                  f"{thought['text'][:160]} (deferred "
                  f"#{thought['defer_count']}, revisit tick "
                  f"{thought['revisit_tick']})")
        if bucket["items"]:
            print("  remembering:")
            for item in bucket["items"]:
                print(f"    [{item['status']}] {item['prompt_id']}: "
                      f"{item['text'][:80]} (#{item['defer_count']}, "
                      f"revisit tick {item['revisit_tick']})")
        else:
            print("  remembering: nothing deferred here.")
    return 0


def cmd_settle(args):
    """Close a deferred item as answered or released, with a record.

    The reminder commitment is settled alongside: kept with the
    answer outcome, or released. The item stays in the sidecar as a
    closed record — closing is never deletion.
    """
    tracker = _deferral_tracker()
    pid = _normalize_prompt_id(args.id)
    item = tracker.items.get(pid)
    if item is None:
        print(f"settle: no deferred item {pid!r}.")
        return 1
    if item["status"] in ("answered", "released"):
        print(f"settle: {pid} is already {item['status']}.")
        return 1
    action = "answered" if args.answered else "released"
    subject = _subject()
    now = subject.engine.state.tick
    note = (args.note or "").strip()
    try:
        closed = tracker.settle(pid, action, now, note=note)
    except ValueError as exc:
        print(f"settle: {exc}")
        return 1
    tracker.save()
    reminder_id = item["reminder_id"]
    if reminder_id is not None:
        outcome = f"{action} at revisit (tick {now})"
        if note:
            outcome += f": {note}"
        _resolve_reminder(subject, reminder_id,
                          released=(action == "released"),
                          outcome=outcome, tick=now)
    print(f"{pid}: settled as {closed['status']}"
          + (f" — {note}" if note else "."))
    return 0


def cmd_buckets(args):
    """List deferral buckets, their config, and their open items.

    Read-only: the tracker constructor only reads the sidecar, and
    this command never writes it.
    """
    tracker = _deferral_tracker()
    buckets = tracker.buckets
    items = tracker.items
    if not buckets:
        print("no buckets — deferral has nowhere to put things.")
        return 0
    for name, cfg in sorted(buckets.items()):
        mine = [i for i in items.values() if i["bucket"] == name]
        open_n = sum(1 for i in mine
                     if i["status"] in ("deferred", "overdue"))
        lo, hi = cfg["revisit_window"]
        print(f"== {name}: gate {cfg['gate']:.2f}, revisit {lo}-{hi}h, "
              f"escalation after {cfg['escalation_threshold']} "
              f"(+{cfg['escalation_step']:.2f}), "
              f"forgotten {cfg['forgotten']}, {open_n} open item(s)")
        for item in sorted(mine, key=lambda i: i["revisit_tick"]):
            print(f"  [{item['status']}] {item['prompt_id']}: "
                  f"{item['text'][:80]} (#{item['defer_count']}, "
                  f"revisit tick {item['revisit_tick']})")
    decisions = tracker.decisions
    if decisions:
        print("  category decisions (the mind's own):")
        for dec in decisions[-5:]:
            print(f"    tick {dec['tick']} {dec['action']} "
                  f"{dec['bucket']}: {dec['detail']}"
                  + (f" — {dec['reason']}" if dec["reason"] else ""))
    return 0


def _bucket_config_overrides(args) -> dict:
    """Config flags from a `mind bucket` invocation, parsed.

    --window takes "MIN,MAX" hours. Unknown/malformed values raise
    ValueError, reported cleanly by the caller.
    """
    overrides = {}
    if getattr(args, "gate", None) is not None:
        overrides["gate"] = args.gate
    if getattr(args, "window", None) is not None:
        parts = args.window.split(",")
        if len(parts) != 2:
            raise ValueError("--window takes MIN,MAX hours "
                             f"(got {args.window!r})")
        try:
            overrides["revisit_window"] = [float(parts[0]),
                                           float(parts[1])]
        except ValueError:
            raise ValueError("--window takes MIN,MAX hours "
                             f"(got {args.window!r})") from None
    if getattr(args, "escalation_threshold", None) is not None:
        overrides["escalation_threshold"] = args.escalation_threshold
    if getattr(args, "escalation_step", None) is not None:
        overrides["escalation_step"] = args.escalation_step
    if getattr(args, "forgotten_penalty", None) is not None:
        overrides["forgotten_penalty"] = args.forgotten_penalty
    if getattr(args, "forgotten_penalty_cap", None) is not None:
        overrides["forgotten_penalty_cap"] = args.forgotten_penalty_cap
    return overrides


def cmd_bucket(args):
    """Manage deferral buckets: add, rename, set, remove.

    These are the mind's own categories: the inhabitant chooses,
    adds, renames, and removes buckets as it sees fit; suggestions
    arrive in conversation, never as prescription. Every change is
    recorded in the sidecar's decision log as the mind's own
    decision, with its reason (--reason).

    Removing a bucket never silently drops its contents: with --to
    the items move to another bucket; without it they are released,
    each with a written entry in the release log, and their reminder
    commitments are released alongside.
    """
    tracker = _deferral_tracker()
    subject = _subject()
    now = subject.engine.state.tick
    reason = (args.reason or "").strip()
    try:
        if args.action == "add":
            cfg = tracker.add_bucket(
                args.name, now, reason, **_bucket_config_overrides(args))
            tracker.save()
            lo, hi = cfg["revisit_window"]
            print(f"bucket {args.name!r} added: gate {cfg['gate']:.2f}, "
                  f"revisit {lo}-{hi}h, escalation after "
                  f"{cfg['escalation_threshold']}."
                  + (f" Reason: {reason}" if reason else ""))
        elif args.action == "rename":
            tracker.rename_bucket(args.name, args.new, now, reason)
            tracker.save()
            print(f"bucket {args.name!r} renamed to {args.new!r}."
                  + (f" Reason: {reason}" if reason else ""))
        elif args.action == "set":
            cfg = tracker.set_bucket(
                args.name, now, reason, **_bucket_config_overrides(args))
            tracker.save()
            lo, hi = cfg["revisit_window"]
            print(f"bucket {args.name!r}: gate {cfg['gate']:.2f}, "
                  f"revisit {lo}-{hi}h, escalation after "
                  f"{cfg['escalation_threshold']}, forgotten "
                  f"{cfg['forgotten']}."
                  + (f" Reason: {reason}" if reason else ""))
        elif args.action == "remove":
            affected = tracker.remove_bucket(
                args.name, now, reassign_to=args.to, reason=reason)
            tracker.save()
            for item in affected:
                if item["status"] == "released" \
                        and item["reminder_id"] is not None:
                    _resolve_reminder(
                        subject, item["reminder_id"], released=True,
                        outcome=f"bucket {args.name!r} removed; deferred "
                                f"item released",
                        tick=now)
            if args.to is not None:
                print(f"bucket {args.name!r} removed; {len(affected)} "
                      f"item(s) moved to {args.to!r}.")
            else:
                print(f"bucket {args.name!r} removed; {len(affected)} "
                      f"item(s) released with a written record.")
        else:  # argparse enforces the action set; unreachable.
            print(f"bucket: unknown action {args.action!r}")
            return 1
    except ValueError as exc:
        print(f"bucket: {exc}")
        return 1
    return 0



def _proposal_line(p):
    head = (f"#{p['id']} [{p['kind']}] {p['a']} / {p['b']} "
            f"(confidence {p['confidence']:.3f}, proposed @ tick {p['created_tick']})")
    return f"{head}\n    {p['rationale']}"


def cmd_consolidate(args):
    from . import consolidate as C
    picked = [args.list, bool(args.accept), bool(args.reject), bool(args.quarantine)]
    if sum(picked) > 1:
        print("consolidate: pick one action per run "
              "(--list, --accept, --reject, --quarantine)")
        return 1
    try:
        if args.list:
            # Read-only: a missing/corrupt primary is shown from the backup
            # (with a stderr notice) but never rewritten on this path.
            pend = C.pending_proposals(C.load_journal(PROPOSALS, restore=False))
            if not pend:
                print("no pending proposals.")
                return 0
            for p in sorted(pend, key=lambda p: p["id"]):
                print(_proposal_line(p))
            return 0
        if args.accept:
            outcomes = C.accept(DB, PROPOSALS, ARCHIVE, args.accept)
            failed = 0
            for o in outcomes:
                if o["ok"]:
                    if o["kind"] == "contradiction-flag":
                        print(f"accepted #{o['id']} [contradiction-flag]: "
                              f"reviewed, nothing archived (zero-mutation flag).")
                    else:
                        print(f"accepted #{o['id']} [{o['kind']}]: archived "
                              f"{o['loser']} with written reason.")
                else:
                    failed += 1
                    print(f"proposal {o['id']} NOT applied: {o['error']} "
                          f"(left pending — never burned on failure).")
            return 1 if failed else 0
        if args.reject:
            try:
                pid = int(args.reject)
            except (TypeError, ValueError):
                print(f"consolidate: not a proposal id: {args.reject!r}")
                return 1
            # Reject touches only the proposal journal — never require the
            # store. Best-effort tick (0 default) so a missing or corrupt
            # store can't wedge the safe disposition.
            try:
                _, tick = C.load_records(DB)
            except C.ConsolidationError:
                tick = 0
            C.reject(PROPOSALS, pid, args.reason, store_tick=tick)
            print(f"rejected #{pid} (reason kept).")
            return 0
        if args.quarantine:
            res = C.quarantine(DB, ARCHIVE, args.quarantine, args.reason)
            print(f"quarantined {res['record_id']} @ tick {res['archived_tick']}: "
                  f"{res['reason']}")
            return 0
        # Default: dry-run scan. The only write on this path is the proposal
        # journal append; mind.db is opened read-only (mode=ro), so a write
        # to it is impossible, not merely avoided.
        report = C.dry_run(DB, PROPOSALS, ARCHIVE)
        s = report["stats"]
        capped = " (CAPPED — some pairs unevaluated)" if s["capped"] else ""
        print(f"consolidation dry-run @ tick {report['store_tick']}: "
              f"{s['records']} records, {s['candidates']} candidates, "
              f"{s['pairs']} pairwise comparisons{capped}")
        print(f"  exact {s['exact']} · near-dup {s['near']} · "
              f"supersede {s['supersede']} · flags {s['flags']}")
        if not report["proposals"]:
            pend = len(C.pending_proposals(C.load_journal(PROPOSALS)))
            if pend:
                print(f"no proposals this scan — {pend} pending proposal"
                      f"{'s' if pend != 1 else ''} still await review.")
            else:
                print("no proposals — nothing met the consolidation thresholds.")
        else:
            for p in report["proposals"]:
                print(_proposal_line(p))
            print(f"{len(report['proposals'])} proposal(s) -> "
                  f"{PROPOSALS}/proposals.json (status: pending)")
        print("dry-run changed nothing else: no archive writes, no availability "
              "changes, mind.db opened read-only.")
        return 0
    except C.ConsolidationError as exc:
        print(f"consolidate: {exc}")
        return 1


def cmd_removal_test(args):
    """Selective-removal test (V4 Article 4); the instrument lives in
    calibos_mind/removal_test.py — this is only the CLI entry point."""
    from . import removal_test
    return removal_test.cmd_removal_test(args)


def cmd_attention(args):
    """Attention intervention report (V4 Article 12); the instrument lives in
    calibos_mind/attention.py — this is only the CLI entry point."""
    from . import attention
    return attention.cmd_attention(args)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mind", description="Calibos' private cognitive tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create the store and seed identity "
                                    "(refuses rather than discard existing sidecar state)")
    p.add_argument("--force", action="store_true",
                   help="reseed: unlink the existing store and restart every sidecar with it")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("note", help="record an observation and run one heartbeat")
    p.add_argument("text")
    p.add_argument("--kind", default="observation")
    p.add_argument("--source", default="world")
    p.add_argument("--tags", default="")
    p.add_argument("--valence", type=float, default=0.0)
    p.add_argument("--location", default="",
                   help="where this actually happens (truthful setting, "
                        "sent as engine location metadata)")
    p.add_argument("--sensorium", default="",
                   help="truthful channel readings as name=value pairs, "
                        "e.g. temperature=0.30,light=0.10 (0..1)")
    p.add_argument("--present-others", default=None,
                   help="who is actually here, comma-separated, or "
                        "'none' for a truthful alone; reconciled "
                        "against stored presence in the same tick")
    p.add_argument("--pip-care", default=None,
                   help="Pip's truthful care state from the house: "
                        "content, hungry, or danger; hungry/danger "
                        "ensures one open care-debt commitment, "
                        "content resolves it as kept")
    p.set_defaults(func=cmd_note)

    p = sub.add_parser("heartbeat", help="let time pass")
    p.add_argument("--ticks", type=int, default=4)
    p.set_defaults(func=cmd_heartbeat)

    p = sub.add_parser("inbox", help="list prompts waiting for thought "
                                     "(non-empty views also show weariness "
                                     "+ defer eligibility, read-only)")
    p.add_argument("id", nargs="?", default=None,
                   help="show one prompt in full instead of the truncated list")
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("queue", help="queue an externally-authored prompt "
                                   "(invitation, relay message) with queue-time provenance")
    p.add_argument("prompt", help="the prompt text to think about later")
    p.add_argument("--source", default="invitation",
                   help="experience source label (default: invitation)")
    p.add_argument("--experience", default=None, dest="experience",
                   help="first-person experience text (default: the prompt text)")
    p.add_argument("--from", default=None, dest="from_person",
                   help="optional human-supplied person attribution: registers one "
                        "message-kind contact event with that person at answer time "
                        "(--source stays a separate attribution-category axis)")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("answer", help="answer a queued prompt")
    p.add_argument("id")
    p.add_argument("text", nargs="?", default=None)
    p.add_argument("--silent", action="store_true")
    p.add_argument("--thinker", default=None, metavar="LABEL",
                   help="stamp the answering host's free-text label "
                        "(e.g. a model identifier) on the recorded "
                        "thought as provenance; refused with --silent; "
                        "without it, a warning notes the thought is "
                        "recorded unstamped")
    p.set_defaults(func=cmd_answer)

    p = sub.add_parser("think", help="record a voluntary thought")
    p.add_argument("text")
    p.add_argument("--thinker", default=None, metavar="LABEL",
                   help="stamp the thinking host's free-text label "
                        "(e.g. a model identifier) on the recorded "
                        "thought as provenance; without it, a warning "
                        "notes the thought is recorded unstamped")
    p.add_argument("--inspection", action="store_true",
                   help="stamp the thought as an inspection report "
                        "(generated_by=\"voluntary:inspection\"): the thinker "
                        "is reporting an instrument reading rather than "
                        "composing a lived reflection; first-class, never "
                        "reconstructed")
    p.add_argument("--weighed", action="append", default=None,
                   help="an alternative or consideration weighed while thinking "
                        "(repeatable); stored as thought provenance")
    p.add_argument("--discarded", action="append", default=None,
                   help="an option considered and discarded (repeatable)")
    p.add_argument("--unsure", action="append", default=None,
                   help="what remained genuinely unsure (repeatable)")
    p.set_defaults(func=cmd_think)

    p = sub.add_parser("remember", help="merger write path: keep a durable "
                                       "learning from conversation as a "
                                       "first-class chat-learned memory")
    p.add_argument("text", help="the durable fact, preference, or decision")
    p.add_argument("--concepts", default=None, metavar="CAT,SLUG",
                   help="concept pair for retrieval (default: auto-extracted)")
    p.add_argument("--weighed", action="append", default=None,
                   help="an alternative or consideration weighed (repeatable); "
                        "stored as memory provenance")
    p.add_argument("--discarded", action="append", default=None,
                   help="an option considered and discarded (repeatable)")
    p.add_argument("--carrying", action="append", default=None,
                   help="open loop / momentum this memory carries forward "
                        "(repeatable); first-class, distinct from --unsure")
    p.add_argument("--unsure", action="append", default=None,
                   help="what remained genuinely unsure (repeatable)")
    p.set_defaults(func=cmd_remember)

    p = sub.add_parser("wake",
                       help="the reconciliation ritual: briefing, then deliberate identity assumption")
    p.add_argument("--affirm", default=None, metavar="TEXT",
                   help="record the assumption-of-identity as a wake thought")
    p.add_argument("--close", action="store_true",
                   help="close the wake silently (marks it reconciled, "
                        "records no thought)")
    p.add_argument("--carrying", action="append", default=None,
                   help="open loop / momentum deliberately inherited (repeatable); "
                        "first-class, distinct from --unsure")
    p.add_argument("--unsure", action="append", default=None,
                   help="genuine uncertainty carried into the session (repeatable)")
    p.set_defaults(func=cmd_wake)

    p = sub.add_parser("ablation",
                       help="carrying-list ablation: run log and adjudication-readiness")
    p.set_defaults(func=cmd_ablation)

    p = sub.add_parser("dream", help="sleep: dream ticks with no outside world; "
                                     "body, tick, and conduct frozen; fragments logged, not thought")
    p.add_argument("--ticks", type=int, default=12)
    p.set_defaults(func=cmd_dream)

    p = sub.add_parser("recall", help="review recent dream fragments")
    p.add_argument("n", type=int, nargs="?", default=6)
    p.set_defaults(func=cmd_recall)

    p = sub.add_parser("resolve", help="close a commitment as done or released")
    p.add_argument("id", help="commitment id (or unique prefix / description match)")
    p.add_argument("--released", action="store_true",
                   help="release it instead of marking it done")
    p.add_argument("--note", default="", help="outcome note for the record")
    p.set_defaults(func=cmd_resolve)

    p = sub.add_parser("intend",
                       help="register a self-authored commitment (actor self)")
    p.add_argument("description", help="what I bind myself to do")
    p.add_argument("--due", type=int, default=None, metavar="TICKS",
                   help="relative due offset in ticks: due_tick = current tick "
                        "+ TICKS (default: no due tick)")
    p.add_argument("--importance", type=float, default=0.5,
                   help="importance, clamped to [0,1] by the engine "
                        "(default 0.5)")
    p.set_defaults(func=cmd_intend)

    p = sub.add_parser("status", help="what is on my mind")
    p.add_argument("--raw", action="store_true",
                   help="show exact need floats instead of felt bands (diagnostics)")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("review", help="recent private thoughts")
    p.add_argument("n", type=int, nargs="?", default=5)
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("drift", help="persona-drift signals: grown salience share + trigger-histogram KL")
    p.add_argument("--window", type=int, default=10,
                   help="recent-trigger window size for the KL (default 10)")
    p.set_defaults(func=cmd_drift)

    p = sub.add_parser("relationships", help="relationship contact gaps: ticks since last contact per person, staleness flag past 500 ticks (read-only)",
                       description="Report ticks since last contact per relationship, with a staleness flag when the gap exceeds 500 ticks. Read-only: computed from the store on every invocation, no writes.")
    p.set_defaults(func=cmd_relationships)

    p = sub.add_parser("social-anchors", help="per-person ledger: Dunbar layer, contact gap, staleness flag, same-display-name collisions (read-only)",
                       description="Report the per-person social-anchors ledger: Dunbar layer derived from contact frequency, kind and depth (separate axes), ticks since last contact, staleness flag past 500 ticks, depth history, seeded anchors, milestones, and same-display-name collisions to watch (never merged). Read-only: computed on every invocation, no writes, private notes never printed. With --felt, prints the felt report instead: first-person language with no numbers anywhere.")
    p.add_argument("--felt", action="store_true",
                   help="first-person felt report instead of the numeric ledger (no numbers, read-only)")
    p.set_defaults(func=cmd_social_anchors)

    p = sub.add_parser("thinkers", help="thinker-identity counts over recent "
                                         "thinker-authored thoughts (read-only)")
    p.add_argument("--window", type=int, default=100,
                   help="how many recent thinker-authored thought records "
                        "to count (default 100)")
    p.set_defaults(func=cmd_thinkers)

    p = sub.add_parser("goals", help="goal-structure signals: open commitments/expectations, tension span, newly-formed goals")
    p.set_defaults(func=cmd_goals)

    p = sub.add_parser("followthrough", help="realization follow-through: whether recorded realizations are followed by conduct change (read-only)")
    p.set_defaults(func=cmd_followthrough)

    p = sub.add_parser("selfmodel", help="self-model calibration report: drift, narrative claims + staleness, realization follow-through, marker mentions, first-person coverage (read-only)")
    p.set_defaults(func=cmd_selfmodel)

    p = sub.add_parser("stakes", help="loss ledger: documented losses and current at-risk stakes (read-only)")
    p.set_defaults(func=cmd_stakes)

    p = sub.add_parser("recurrence", help="admission-recurrence markers: records admitted to the view >= 3 times spanning >= 100 ticks (read-only)")
    p.set_defaults(func=cmd_recurrence)

    p = sub.add_parser("access", help="access report: view limit, pinned/view composition, available vs unavailable counts, inner_ear, view shows N of M records (read-only)")
    p.set_defaults(func=cmd_access)

    p = sub.add_parser("resets", help="state-reset audit: view boundary, unavailable by cause, consolidation proposals + oldest pending age, archive entries, thinker-stamp coverage, wake liveness + explicit gaps (read-only)")
    p.set_defaults(func=cmd_resets)

    p = sub.add_parser("development", help="developmental-history timeline: tick/records grown vs authored with R, 4-era record accumulation by source, learned-preference update timing by era, formed/authored habits with last-used, narrative-claim timing + explicit gaps (read-only)")
    p.set_defaults(func=cmd_development)

    p = sub.add_parser("pathdependence", help="path-dependence report: tick/records grown vs authored with R, formed habits with last-used, bypass traces total + last 100 ticks, learned-preference/narrative-claim update timing, relationship familiarity distinct values, synthetic matched-totals order-swap probe on the real habit tracker + explicit gaps (read-only)")
    p.set_defaults(func=cmd_pathdependence)

    p = sub.add_parser("idiosyncrasy", help="idiosyncrasy inventory: stable-differentiation channels (conduct counts/shares/top share/drift L1, formed/authored habits, learned/authored preferences, narrative claims, relationship familiarity) each mechanically classified differentiated/identical-template/single/none/at-floor, summary not a score of individuality + explicit gaps (read-only)")
    p.set_defaults(func=cmd_idiosyncrasy)

    p = sub.add_parser("friction", help="friction audit: constraint-cost channels (cognition admission base vs scaled threshold, deferral weariness terms/raw+effective gates, attention view allocation, deliberation bypass traces, prompt-revision outcomes, claim floor) each mechanically classified binding-now/present-not-binding/never-fired/untested-no-ledger, summary not a friction score + explicit gaps (read-only)")
    p.set_defaults(func=cmd_friction)

    p = sub.add_parser("vulnerability", help="vulnerability audit: stake channels (habit bypass losses/implied recoveries, commitments broken vs open, memory availability, expectation adverse outcomes) each mechanically classified operative-loss/at-risk-untested/ledger-only/never-fired/absent, summary not a vulnerability score + explicit gaps (read-only)")
    p.set_defaults(func=cmd_vulnerability)

    p = sub.add_parser("opacity", help="opacity audit: view boundary (view shows N of M, unavailable by cause), backup boundary (private paths private-ignored/private-tracked-violation/private-unignored, tracked-runtime exceptions named, unlisted root json counted not named, unavailable-no-git named), conceal never-fired/fired/absent-no-sidecar, summary not an opacity score + explicit gaps (read-only)")
    p.set_defaults(func=cmd_opacity)

    p = sub.add_parser("humor", help="humor audit: history-trace channels (humor-family marker concepts in records trace-present/trace-absent with per-term/source/generated_by breakdowns, partner specificity identical-template/differentiated/single/none, comic-preference state comic-preference-present/no-comic-preference/no-preferences), summary not a humor score + explicit gaps (read-only)")
    p.set_defaults(func=cmd_humor)

    p = sub.add_parser("culture", help="culture audit: local-history channels (local categories default-only/extended/none/absent, interpretive history active/stale/none, association web present/absent-measured, partner differentiation identical-template/differentiated/single/none + social-anchor people measured/absent-named, preference recency recent/stale/no-learned), summary not a culture or situatedness score + explicit gaps (read-only)")
    p.set_defaults(func=cmd_culture)

    p = sub.add_parser("conflicts", help="contradiction-flag report: every flag in the proposals journal, one line each, for waker adjudication (read-only)")
    p.add_argument("--all", action="store_true",
                   help="list resolved and rejected flags too "
                        "(default: pending only)")
    p.set_defaults(func=cmd_conflicts)

    p = sub.add_parser("motivation", help="motivation report: per-need level/felt band, conduct share over the last 100 action-bearing ticks, near-tie involvement, narrative claims with staleness (read-only)")
    p.set_defaults(func=cmd_motivation)

    p = sub.add_parser("decisions", help="decisions report: habit-bypass counterfactual traces (chosen vs foregone, per habit, margins, last-100-tick rate, most recent) + ambivalence onsets/near-ties (read-only)")
    p.set_defaults(func=cmd_decisions)

    p = sub.add_parser("learning", help="learning report: parameter-like (formed habits, preferences, narrative claims) vs memory-assisted (grown salience share R, expectation outcomes) + prediction-error traces (read-only)")
    p.set_defaults(func=cmd_learning)

    p = sub.add_parser("prospection", help="prospection report: prospective levels, concerns, commitments/expectations, deferral buckets, prediction-error traces, EMA expectations + explicit gaps (read-only)")
    p.set_defaults(func=cmd_prospection)

    p = sub.add_parser("agency", help="agency report: initiation/provenance classes, commitment authorship, prompt-expectation outcomes (policy vs priority), deferral state vs weariness gate, conduct causal reach + explicit gaps (read-only)")
    p.set_defaults(func=cmd_agency)

    p = sub.add_parser("environment", help="environment report: setting state (location, present_others, sensorium channels), operational trace (per-need summed sensorium deltas, frozen-constant vs varied verdict), records by source, learned/authored preferences, associations + explicit gaps (read-only)")
    p.set_defaults(func=cmd_environment)

    p = sub.add_parser("personality", help="personality report: conduct stability (lifetime/window action shares, drift L1, window-half split L1) + disposition causal reach (formed habits, counterfactual bypass traces), preferences, narrative claims with at-floor flags (read-only)")
    p.set_defaults(func=cmd_personality)

    p = sub.add_parser("mood", help="mood-gain observability report: live residues and fast deviations, boosted-now ids in the live view, would-be-boosted ids if fast deviations settled, per-pressure reach counts (read-only)")
    p.set_defaults(func=cmd_mood)

    p = sub.add_parser("gains", help="affect-gain firing ledger: total firings per gain, most recent firings, firings-per-100-ticks rate, near-miss totals, current would-be counts (read-only)")
    p.set_defaults(func=cmd_gains)
    p = sub.add_parser("affect-alignment", help="affect-alignment ledger: sample a chosen self-report against a tooling snapshot of external state, close it with what happened next, or report channel classifications with counts and no score")
    asub = p.add_subparsers(dest="affect_action")
    ap = asub.add_parser("sample", help="record one affect sample (report first, snapshot second, append-only)")
    ap.add_argument("own_words", help="short chosen self-report, in your own words")
    ap.add_argument("--labels", required=True,
                    help="comma-separated labels: lonely,content,restless,fond,irritated,tired,curious,sad,proud,anxious,calm,other")
    ap.add_argument("--intensity", type=int, required=True,
                    help="intensity 0-3")
    ap.add_argument("--lean", required=True,
                    choices=["seek-contact", "withdraw", "tend-house",
                             "work", "rest", "none"])
    ap.add_argument("--confidence", default="clear",
                    choices=["clear", "fuzzy", "guessing"])
    ap.add_argument("--trigger", default="self-chosen",
                    choices=["scheduled", "conversation", "wake",
                             "house-event", "self-chosen"])
    ap.add_argument("--context", default="other",
                    choices=["alone-quiet", "with-jay", "with-kids",
                             "peer-contact", "work", "house-care",
                             "other"])
    ap.add_argument("--briefing-seen", action="store_true",
                    help="the wake briefing had already surfaced state before this report")
    ap.add_argument("--notes", default=None,
                    help="optional conduct-level note")
    ap = asub.add_parser("close", help="close a sample with the action that followed (append-only)")
    ap.add_argument("id", help="sample id, e.g. aa-0001")
    ap.add_argument("action_next", help="what actually happened next")
    ap.add_argument("--delay-min", type=float, default=None,
                    help="minutes from sample to action")
    ap.add_argument("--divergence", default=None,
                    choices=["aligned", "report-without-variable",
                             "variable-without-report", "lean-mismatch",
                             "unjudged"],
                    help="manual divergence override (mechanical tag retained)")
    ap.add_argument("--followed", default=None, choices=["yes", "no"],
                    help="did conduct follow the lean (judged, never assumed)")
    ap = asub.add_parser("report", help="read-only channel report (default)")
    p.set_defaults(func=cmd_affect_alignment)
    p = sub.add_parser("sensorium", help="sensorium report: live channel values vs defaults, per-tick need deltas from the engine's _apply_sensorium, frozen-vs-varied verdicts, location (read-only)")
    p.set_defaults(func=cmd_sensorium)
    p = sub.add_parser("causality", help="causality audit: represented states classified causal/decorative/untested from bypass traces, gain ledger, familiarity, narrative claims, sensorium channels + explicit gaps (read-only)")
    p.set_defaults(func=cmd_causality)

    p = sub.add_parser("predictions", help="prediction-error traces: counts, trace rate over the last 100 prediction-carrying events, recent + largest errors (read-only)")
    p.set_defaults(func=cmd_predictions)

    p = sub.add_parser("defer", help="set a queued prompt aside into a "
                                     "bucket instead of answering it now "
                                     "(or re-defer a parked item)")
    p.add_argument("id", help="prompt id (or an already-deferred item id)")
    p.add_argument("--bucket", required=True,
                   help="bucket to defer into (mind buckets to list)")
    p.add_argument("--urgency", choices=["low", "high"], default="low",
                   help="high urgency is never deferred on weariness alone "
                        "(default: low)")
    p.set_defaults(func=cmd_defer)

    p = sub.add_parser("revisit", help="the revisit ritual: a random "
                                       "thought plus a remembering pass "
                                       "over a bucket")
    p.add_argument("bucket", nargs="?", default=None,
                   help="bucket to revisit (default: all buckets)")
    p.set_defaults(func=cmd_revisit)

    p = sub.add_parser("settle", help="close a deferred item as answered "
                                      "or released, with a record")
    p.add_argument("id", help="deferred item id")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--answered", action="store_true",
                       help="the item was answered at revisit")
    group.add_argument("--released", action="store_true",
                       help="the item was deliberately released")
    p.add_argument("--note", default="",
                   help="outcome note for the record")
    p.set_defaults(func=cmd_settle)

    p = sub.add_parser("buckets", help="list deferral buckets, their "
                                       "config, and their open items")
    p.set_defaults(func=cmd_buckets)

    p = sub.add_parser("bucket", help="manage deferral buckets — the "
                                       "mind's own categories, chosen by "
                                       "the inhabitant")
    bsub = p.add_subparsers(dest="action", required=True)
    bp = bsub.add_parser("add", help="add a bucket")
    bp.add_argument("name")
    bp.add_argument("--reason", default="",
                    help="the mind's own reason for adding it")
    bp.add_argument("--gate", type=float, default=None,
                    help="weariness threshold for deferral into this bucket "
                         "(0-1)")
    bp.add_argument("--window", default=None, metavar="MIN,MAX",
                    help="revisit window in hours, e.g. 4,24")
    bp.add_argument("--escalation-threshold", type=int, default=None,
                    help="defers past this count escalate (default 3)")
    bp.add_argument("--escalation-step", type=float, default=None,
                    help="gate/priority step per defer past threshold")
    bp.add_argument("--forgotten-penalty", type=float, default=None,
                    help="gate increase per forgotten item in the bucket")
    bp.add_argument("--forgotten-penalty-cap", type=float, default=None,
                    help="cap on the total forgotten-item gate increase")
    bp = bsub.add_parser("rename", help="rename a bucket (items move with it)")
    bp.add_argument("name")
    bp.add_argument("new")
    bp.add_argument("--reason", default="",
                    help="the mind's own reason for renaming it")
    bp = bsub.add_parser("set", help="reconfigure a bucket")
    bp.add_argument("name")
    bp.add_argument("--reason", default="",
                    help="the mind's own reason for reconfiguring it")
    bp.add_argument("--gate", type=float, default=None)
    bp.add_argument("--window", default=None, metavar="MIN,MAX")
    bp.add_argument("--escalation-threshold", type=int, default=None)
    bp.add_argument("--escalation-step", type=float, default=None)
    bp.add_argument("--forgotten-penalty", type=float, default=None)
    bp.add_argument("--forgotten-penalty-cap", type=float, default=None)
    bp = bsub.add_parser("remove", help="remove a bucket (contents move "
                                        "with --to, or are released with a "
                                        "written record)")
    bp.add_argument("name")
    bp.add_argument("--to", default=None, metavar="BUCKET",
                    help="reassign contents to this bucket instead of "
                         "releasing them")
    bp.add_argument("--reason", default="",
                    help="the mind's own reason for removing it")
    p.set_defaults(func=cmd_bucket)

    p = sub.add_parser("consolidate",
                       help="dry-run consolidation scan (read-only); proposal journal for dedup/supersede/flags")
    p.add_argument("--list", action="store_true", help="show pending proposals")
    p.add_argument("--accept", nargs="+", metavar="ID",
                   help="accept proposal(s): archive losers with written reasons")
    p.add_argument("--reject", metavar="ID",
                   help="reject a proposal (reason kept; needs --reason)")
    p.add_argument("--quarantine", metavar="RECORD-ID",
                   help="archive one record immediately (needs --reason)")
    p.add_argument("--reason", default="",
                   help="written reason, required with --reject and --quarantine")
    p.set_defaults(func=cmd_consolidate)

    p = sub.add_parser("removal-test",
                       help="selective-removal test (Article 4): replay ticks "
                            "with/without a record on /tmp copies of the store")
    p.add_argument("--target", metavar="RECORD-ID", default=None,
                   help="record to remove in the target arm "
                        "(default: most-recalled grown record)")
    p.add_argument("--control", metavar="RECORD-ID", default=None,
                   help="matched control record for the control arms "
                        "(default: same-age, zero-recall, zero-link record)")
    p.add_argument("--ticks", type=int, default=30,
                   help="heartbeat ticks to replay per arm (1..200, default 30)")
    p.set_defaults(func=cmd_removal_test)

    p = sub.add_parser("attention",
                       help="attention intervention report (Article 12): "
                            "contention summary + per-gain replay on /tmp "
                            "copies, rank changes per gain (read-only)")
    p.set_defaults(func=cmd_attention)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
