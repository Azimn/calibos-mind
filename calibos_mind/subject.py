"""CalibosSubject: the endogenous organism, personalized.

- Uses CalibosWorkspace (pinned identity roots, deduped views).
- Adds inject_thought(): my answers to queued cognition prompts, and my
  voluntary thoughts, enter through the same inner ear as live cognition —
  semantic interpretation, memory feedback, associative drift, echoes.
  A thought injected this way is a private cognitive occurrence, exactly
  like one produced during a heartbeat: no world authority, no conduct.
"""
from __future__ import annotations

import dataclasses
import math
import unicodedata

from jelly_psiduck.endogenous import EndogenousSubject
from jelly_psiduck.runtime import concepts
from jelly_psiduck.workspace import Thought

from .workspace import CalibosWorkspace
from . import friction as _friction

THOUGHT_MAX_CHARS = 600

# Thinker-identity stamp (Domain 23, 2026-11-16): the answering host's
# free-text label (e.g. a model identifier). There is no registry; the
# label is provenance, never an identity claim, and a mislabeled stamp
# is a data-quality note, not a mechanism failure.
THINKER_MAX_CHARS = 80


def validate_thinker_label(label: str) -> str:
    """Strip and validate a thinker label; return the stripped label.

    Raises ValueError on non-string, empty/whitespace-only, over-long,
    or control-character labels. Shared by inject_thought and by
    cmd_answer, which validates *before* consuming the prompt so a
    malformed label never eats the prompt it was meant to answer.
    "Control characters" is read Unicode-wide: category Cc (C0/C1
    controls and DEL), Cf (format characters), Zl (line separator
    U+2028) and Zp (paragraph separator U+2029). A label carrying one
    would break the one-label-per-line `mind thinkers` report, so it
    is refused here, not escaped later.
    """
    if not isinstance(label, str):
        raise ValueError("thinker label must be a string")
    label = label.strip()
    if not label:
        raise ValueError("thinker label must be non-empty")
    if len(label) > THINKER_MAX_CHARS:
        raise ValueError(
            f"thinker label must be 1..{THINKER_MAX_CHARS} characters "
            f"(got {len(label)})")
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")
           for c in label):
        raise ValueError(
            "thinker label must not contain newline or control characters")
    return label


def validate_thought_text(text: str) -> str:
    """Strip and validate a thought's text; return the stripped text.

    Raises ValueError naming the actual length. Shared by inject_thought
    and by cmd_answer, which validates *before* consuming the prompt so a
    malformed thought never eats the prompt it was meant to answer.
    """
    text = text.strip()
    if not 0 < len(text) <= THOUGHT_MAX_CHARS:
        raise ValueError(
            f"thought must be 1..{THOUGHT_MAX_CHARS} characters (got {len(text)})")
    return text


class CalibosSubject(EndogenousSubject):
    def __init__(self, *args, salience_path=None, interoception_path=None,
                 familiarity_path=None, ambivalence_path=None, habits_path=None,
                 counterfactual_path=None, dormancy_path=None,
                 expectation_path=None, prediction_errors_path=None,
                 mood_path=None, proposals_path=None,
                 availability_path=None, **kwargs):
        self._salience_path = salience_path
        self._interoception_path = interoception_path
        self._familiarity_path = familiarity_path
        self._ambivalence_path = ambivalence_path
        self._habits_path = habits_path
        self._counterfactual_path = counterfactual_path
        self._dormancy_path = dormancy_path
        self._expectation_path = expectation_path
        self._prediction_errors_path = prediction_errors_path
        self._mood_path = mood_path
        self._proposals_path = proposals_path
        self._availability_path = availability_path
        self._expectation_tracker = None
        self._prediction_error_tracker = None
        self._dreaming = False
        super().__init__(*args, **kwargs)
        # Fresh stores get a stock workspace from __init__; existing stores are
        # rebuilt by _restore. Normalize both to CalibosWorkspace.
        if not isinstance(self.workspace, CalibosWorkspace):
            self.workspace = CalibosWorkspace.from_dict(self.workspace.to_dict())
        # The self-relevance retrieval gain's name-mention signal (see
        # calibos_mind/selfgain.py) needs the organism's display name on
        # the workspace. Sourced from engine state (survives restore)
        # with a cartridge fallback; None disables only that signal.
        self.workspace.display_name = self._resolve_display_name()
        self._attach_salience()
        self._attach_interoception()
        self._attach_familiarity()
        self._attach_ambivalence()
        self._attach_counterfactual()
        self._attach_habits()
        self._attach_dormancy()
        self._attach_expectation()
        self._attach_prediction_errors()
        self._attach_mood()
        self._attach_contradiction()
        self._attach_availability()
        # Surprise-triggered reflection gate (domain 13, 2026-12-11):
        # the pre-transaction engine gets the same workspace link
        # _restore attaches on every transaction (see _restore).
        self.engine._workspace = self.workspace

    def _attach_availability(self):
        # Archive exclusion (see consolidate.excluded_ids). The path is
        # threaded onto the subject like _proposals_path and re-set on
        # every _restore: CalibosWorkspace.from_dict builds a fresh
        # workspace that does not persist it, so a post-hoc assignment
        # (the old cli._subject wiring) was silently dropped by the first
        # transaction of any process, and archived records became
        # eligible again (critic round 2, 2026-11-17). None -> no
        # exclusions (plain engine use).
        self.workspace.availability_path = self._availability_path

    def _attach_mood(self):
        # Slow affective residue (see mood.py). The tracker constructor
        # only reads the sidecar (failing loud on a corrupt file);
        # residues move exclusively via update()+save() on the waking-tick
        # path (cli._run_tick); read-only commands and dream ticks never
        # write. Re-attached on every _restore like the other trackers,
        # for the same reason (a fresh engine instance per transaction).
        if self._mood_path is not None:
            from .mood import MoodTracker
            self.workspace.mood_tracker = MoodTracker(self._mood_path)
        # The provider is always attached here, so "no provider" arises
        # only for a plain workspace, where the gain is likewise exactly
        # 0 by definition. No tracker, or no residue state yet, reads as
        # empty residues — zero gain, never a guessed mood.
        self.workspace.mood_provider = self._live_mood

    def _attach_contradiction(self):
        # Unresolved-constraint surfacing: pending contradiction-flag or
        # supersede parties (see contradiction.py). The
        # provider is always attached here, so "no provider" arises only
        # for a plain workspace, where the gain is likewise exactly 0 by
        # definition. No proposals path, or no journal yet, reads as an
        # empty flagged set — zero gain, never a guessed flag. The
        # provider reads only (load_journal with restore=False);
        # read-only commands and dream ticks never write the journal.
        # Re-attached on every _restore like the other providers, for
        # the same reason (a fresh workspace per transaction).
        self.workspace.contradiction_provider = self._live_contradiction_flags

    def _live_contradiction_flags(self) -> set[str]:
        """Record ids party to a pending contradiction-flag/supersede proposal.

        Reads the proposals journal at view time (read-only, restore=False
        — see contradiction.flagged_record_ids). No proposals path ->
        empty set. A missing/malformed journal reads as an empty set,
        never a crash inside view construction.
        """
        from .contradiction import flagged_record_ids
        if self._proposals_path is None:
            return set()
        return flagged_record_ids(self._proposals_path)

    def _attach_dormancy(self):
        # Authored-habit dormancy demotion (see authored_dormancy.py). The
        # tracker constructor only reads the sidecar; baselines come from
        # the cartridge [habits] entries (the toml is the single source of
        # truth — a cartridge change ships with a store migration, so the
        # map is stable for the store's life). Demotions land exclusively
        # via observe_tick() on the waking-tick path
        # (cli._run_tick); read-only commands and dream ticks never write.
        # Re-attached on every _restore like the habits tracker, for the
        # same reason (a fresh engine instance per transaction).
        if self._dormancy_path is not None:
            from .authored_dormancy import AuthoredDormancyTracker
            authored = {h.key: h.strength for h in self.cartridge.habits}
            self.workspace.dormancy_tracker = AuthoredDormancyTracker(
                self._dormancy_path, authored)

    def _attach_salience(self):
        if self._salience_path is not None:
            from .salience import SalienceTracker
            self.workspace.salience_tracker = SalienceTracker(self._salience_path)
        # Zeigarnik open-set: read live in-memory state (no DB, no writes),
        # so workspace.view() intersects links against what is actually open.
        self.workspace.open_keys_provider = self._live_open_keys
        # State-congruent retrieval gain (Domain 9): the felt levels the
        # view ranking reads, same provider pattern. Read live from the
        # interoception tracker at view time (attached by
        # _attach_interoception, also on every _restore); no tracker, or
        # no felt state yet, reads as an empty mapping — zero gain, never
        # a guessed level. The provider itself is always attached here,
        # so "no provider" arises only for a plain workspace, where the
        # gain is likewise exactly 0 by definition.
        self.workspace.felt_levels_provider = self._live_felt_levels

    def _attach_interoception(self):
        # Felt body state for the interoceptive gap (see interoception.py).
        # The tracker constructor only reads the sidecar; felt values move
        # exclusively via update()+save() on the waking-tick path.
        if self._interoception_path is not None:
            from .interoception import InteroceptionTracker
            self.workspace.interoception_tracker = InteroceptionTracker(
                self._interoception_path)

    def _attach_familiarity(self):
        # Near-miss retrieval streaks (see familiarity.py). The tracker
        # constructor only reads the sidecar; streaks move exclusively via
        # observe()+save() on the waking-tick path (cli._run_tick).
        if self._familiarity_path is not None:
            from .familiarity import FamiliarityTracker
            self.workspace.familiarity_tracker = FamiliarityTracker(
                self._familiarity_path)

    def _attach_ambivalence(self):
        # Contested-margin trace markers (see ambivalence.py). The tracker
        # constructor only reads the sidecar; markers move exclusively via
        # note()+flush() on the waking-tick path (cli._run_tick). The
        # observer is (re-)installed on the current engine instance here
        # because _restore swaps in a fresh engine on every transaction —
        # install_observer is idempotent, so re-attaching is a no-op when
        # the instance is already observed.
        if self._ambivalence_path is not None:
            from .ambivalence import AmbivalenceTracker, install_observer, \
                resume_open_run
            self.workspace.ambivalence_tracker = AmbivalenceTracker(
                self._ambivalence_path)
            install_observer(self)
            # Run persistence across process boundaries (2026-10-16): a
            # run that was open when the last process ended resumes onto
            # the subject so the next waking tick extends or closes it
            # honestly. Resume is a no-op when a live in-memory run
            # already exists (in-process _restore must never clobber it)
            # and never writes the sidecar (pure re-attachment), so
            # read-only commands and dream ticks stay byte-identical.
            resume_open_run(self)

    def _attach_counterfactual(self):
        # Foregone-option trace (see counterfactual.py). The tracker
        # constructor only reads the sidecar; records move exclusively via
        # note()+flush() on the waking-tick path (cli._run_tick). The
        # observer is (re-)installed on the current engine instance here
        # because _restore swaps in a fresh engine on every transaction —
        # install_observer is idempotent, so re-attaching is a no-op when
        # the instance is already observed.
        if self._counterfactual_path is not None:
            from .counterfactual import CounterfactualTracker, install_observer
            self.workspace.counterfactual_tracker = CounterfactualTracker(
                self._counterfactual_path)
            install_observer(self)

    def _attach_habits(self):
        # Conduct-chasing habit formation (see habits.py). The tracker
        # constructor only reads the sidecar; the select_conduct observer
        # notes (trigger, action) during the tick, and cli._run_tick folds
        # the note into the rolling window after the heartbeat. Waking
        # ticks only — dream_tick() never calls select_conduct. The
        # observer is (re-)installed on the current engine instance here
        # because _restore swaps in a fresh engine on every transaction —
        # install_habit_observer is idempotent, so re-attaching is a no-op
        # when the instance is already observed.
        if self._habits_path is not None:
            from .habits import HabitFormationTracker, install_habit_observer
            self.workspace.habits_tracker = HabitFormationTracker(
                self._habits_path)
            install_habit_observer(self)

    def _attach_expectation(self):
        # Learned event expectations (see expectation.py). The tracker
        # holds the EMA sidecar; the constructor only reads it. The
        # tracker is (re-)attached to the current engine instance here
        # because _restore swaps in a fresh engine on every transaction —
        # the patched _own_event resolves it per call via
        # engine._expectation_tracker. Re-attachment is a pure pointer
        # move: it never writes the sidecar, so read-only commands and
        # dream ticks stay byte-identical.
        if self._expectation_path is not None:
            from .expectation import ExpectationTracker
            if self._expectation_tracker is None:
                self._expectation_tracker = ExpectationTracker(
                    self._expectation_path)
            self.engine._expectation_tracker = self._expectation_tracker

    def _attach_prediction_errors(self):
        # Prediction-error traces (see prediction_errors.py). The tracker
        # holds the trace sidecar; the constructor only reads it. The
        # tracker is (re-)attached to the current engine instance here
        # because _restore swaps in a fresh engine on every transaction —
        # the patched _own_event resolves it per call via
        # engine._prediction_error_tracker. Re-attachment is a pure
        # pointer move: it never writes the sidecar, so read-only
        # commands and dream ticks stay byte-identical. No pending
        # carryover is needed: observe() writes synchronously inside the
        # overlay (like the expectations learn()), so the tracker never
        # holds unflushed state across a _restore.
        if self._prediction_errors_path is not None:
            from .prediction_errors import PredictionErrorTracker
            if self._prediction_error_tracker is None:
                self._prediction_error_tracker = PredictionErrorTracker(
                    self._prediction_errors_path)
            self.engine._prediction_error_tracker = self._prediction_error_tracker
            self.workspace.prediction_error_tracker = self._prediction_error_tracker

    def _live_open_keys(self) -> set[str]:
        from .unresolved import live_open_keys
        return live_open_keys(self.engine.state, self.continuity.state)

    def _live_mood(self):
        """Current mood residues plus fast pressure deviations, for the mood gain.

        Residues come from the mood tracker sidecar (the slow EMA); fast
        deviations are live engine pressures minus their baselines
        (baselines read from the engine, never hardcoded). Fail closed,
        twice over: a fast entry is emitted ONLY for a key present in
        BOTH pressures and pressure_baselines. A residue key the engine
        no longer tracks — in neither — gets no entry, and neither does
        a pressure with a live value but no baseline: with no baseline
        there is no recorded deviation, and reading it against a guessed
        0.0 would manufacture the same settled reading the residue-only
        case did (round-1 critic test 3 proved the half-record case is
        live: a waking tick's conduct re-adds a vanished pressure at a
        small value with no baseline, which read as settled and fired).
        In normal engine operation every pressure carries its baseline,
        so this strictness changes nothing in vivo; it only bites on
        partial or vanished pressure records, where the pure gain
        function must fail closed (mood.py: a pressure with no fast
        deviation on record never fires). A withheld key's residue still
        decays on the waking-tick path via MoodTracker.update, which
        keeps residue keys in its own key set; only this view-time fast
        mapping withholds the settled reading. Entries without genuine
        finite numbers are skipped, never defaulted. No tracker ->
        empty residues.
        """
        tracker = getattr(self.workspace, "mood_tracker", None)
        residues = tracker.residues if tracker is not None else {}
        state = getattr(self.engine, "state", None)
        pressures = getattr(state, "pressures", None)
        baselines = getattr(state, "pressure_baselines", None)
        if not isinstance(pressures, dict):
            pressures = {}
        if not isinstance(baselines, dict):
            baselines = {}
        fast: dict[str, float] = {}
        for key in set(pressures) & set(baselines):
            current = pressures[key]
            base = baselines[key]
            if (isinstance(current, (int, float))
                    and not isinstance(current, bool)
                    and isinstance(base, (int, float))
                    and not isinstance(base, bool)
                    and math.isfinite(current) and math.isfinite(base)):
                fast[key] = float(current) - float(base)
        return residues, fast

    def _live_felt_levels(self) -> dict[str, int]:
        """Current felt levels by need, for the state-congruent gain.

        Reads the interoception tracker's stored graded levels (the felt
        body, with lag and hysteresis already applied there — this method
        adds no math of its own). Entries without a genuine int level are
        skipped, never defaulted: a need with no felt state contributes
        nothing, so it can never gain. No tracker -> empty mapping.
        """
        tracker = getattr(self.workspace, "interoception_tracker", None)
        if tracker is None:
            return {}
        data = getattr(tracker, "data", None)
        needs = data.get("needs") if isinstance(data, dict) else None
        if not isinstance(needs, dict):
            return {}
        out: dict[str, int] = {}
        for key, entry in needs.items():
            if not isinstance(entry, dict):
                continue
            level = entry.get("level")
            if isinstance(level, int) and not isinstance(level, bool):
                out[key] = level
        return out

    def _restore(self, raw):
        # Ambivalence pending carryover (2026-10-03, critic round 1): the
        # trackers below are rebuilt from disk on every transaction, but
        # the ambivalence pending buffer stages real observations from a
        # tick that already happened — discarding it would strand a run's
        # onset on the dead tracker while the run itself survives on the
        # subject (orphan offset later). The staged markers move onto the
        # fresh tracker, so the tick's own flush still writes them. This
        # differs deliberately from the habits pending slot, which is
        # consume-or-drop by design (folding it twice would double-count
        # the observation); a staged sidecar marker is data, and losing
        # it is the hazard. Capture BEFORE super()._restore(raw): the
        # frozen restore already swaps in a fresh workspace.
        old_atracker = getattr(self.workspace, "ambivalence_tracker", None)
        stranded = old_atracker._pending if old_atracker is not None else []
        if old_atracker is not None:
            old_atracker._pending = []
        # Counterfactual pending carryover (same orphan class as the
        # ambivalence one above): a foregone-option record staged during
        # the heartbeat must survive the per-transaction tracker swap, or
        # a genuine bypass observation is silently lost.
        old_ctracker = getattr(self.workspace, "counterfactual_tracker", None)
        stranded_c = old_ctracker._pending if old_ctracker is not None else []
        if old_ctracker is not None:
            old_ctracker._pending = []
        # Thinker stamps (Domain 23, 2026-11-16): the persisted record
        # dicts carry a `thinker` key, but the frozen engine's
        # SubjectiveExperience has no such field, so the engine's
        # from_dict would raise on the unknown key. Hand the engine a
        # copy with the stamps stripped; they re-attach below via
        # CalibosWorkspace.from_dict on the original payload.
        sanitized = dict(raw)
        workspace_raw = raw.get("workspace") or {}
        sanitized["workspace"] = {
            **workspace_raw,
            "records": [{k: v for k, v in r.items() if k != "thinker"}
                        for r in workspace_raw.get("records", [])],
        }
        super()._restore(sanitized)
        self.workspace = CalibosWorkspace.from_dict(raw["workspace"])
        self._attach_salience()
        self._attach_interoception()
        self._attach_familiarity()
        self._attach_ambivalence()
        if stranded:
            self.workspace.ambivalence_tracker._pending = stranded
        self._attach_counterfactual()
        if stranded_c:
            self.workspace.counterfactual_tracker._pending = stranded_c
        self._attach_habits()
        self._attach_dormancy()
        self._attach_expectation()
        self._attach_prediction_errors()
        self._attach_mood()
        self._attach_contradiction()
        self._attach_availability()
        # Surprise-triggered reflection gate (domain 13, 2026-12-11): the
        # narrative overlay reads the workspace records from the engine
        # to find realization records minted at the previous tick. The
        # engine never sees workspace records otherwise, so the link is
        # attached here, on every _restore like the expectation tracker,
        # because _restore swaps in a fresh engine on every transaction.
        # Pure pointer move: never writes the sidecar or the store, so
        # read-only commands and dream ticks stay byte-identical.
        self.engine._workspace = self.workspace
        # from_dict builds a fresh CalibosWorkspace, dropping ad-hoc
        # attributes — re-set the display name (see __init__).
        self.workspace.display_name = self._resolve_display_name()
        self.trigger = {"kind": "none", "parents": [], "depth": 0}

    def _resolve_display_name(self):
        """The organism's display name for the self-relevance gain.

        Primary source is engine state (restored from the store, so it is
        available post-_restore); the cartridge is the fallback. Empty or
        missing -> None, which disables only the name-mention signal.
        """
        engine = getattr(self, "engine", None)
        name = getattr(getattr(engine, "state", None), "display_name", None)
        if not name:
            cartridge = getattr(self, "cartridge", None)
            name = getattr(cartridge, "display_name", None)
        name = (name or "").strip()
        return name or None

    def _add(self, source, text, **metadata):
        if getattr(self, "_dreaming", False) and source == "thought":
            # Echo resurfacing while asleep: the thought arose from the dream
            # process itself — not from any waker, provider, or prompt.
            metadata["generated_by"] = "dream-derived"
            # Dream ticks never stamp: a thinker label on a dream-derived
            # record would misattribute dream content to a waker. Drop
            # any stamp rather than let it through (fail closed).
            metadata.pop("thinker", None)
        return super()._add(source, text, **metadata)

    def dream_tick(self):
        """One sleep tick with isolation assertions.

        Runs the associative machinery with body, clock, and conduct frozen
        (see _sleep_tick), then asserts the frozen surface — needs,
        pressures, conduct state and its traces, pending events, store
        tick — is unchanged before and after, modulo mechanical front
        eviction on the action trace when the engine's 256-entry trace cap
        is reached (the dream's own allowed trace appends evict the oldest
        entries). A violation raises AssertionError instead of silently
        drifting the waking state.
        """
        from .sleep import assert_isolation, isolation_snapshot
        before = isolation_snapshot(self.inspect())
        with self._transaction():
            self._dreaming = True
            # Belt-and-braces: the _own_event overlay never learns while
            # this is set. The structural guarantee is that _sleep_tick
            # never calls step() at all, so no event reaches the overlay;
            # this flag defends against a future event-ingress path.
            self.engine._expectation_suspended = True
            try:
                result = self._sleep_tick()
            finally:
                self._dreaming = False
                self.engine._expectation_suspended = False
        assert_isolation(before, isolation_snapshot(self.inspect()))
        return result

    def _sleep_tick(self):
        """Dream variant of the engine tick: associative machinery only.

        Mirrors UnifiedSubject._tick's cognition loop (the engine is a
        frozen install, so the loop is restated here rather than refactored
        out of it). Skipped while asleep: advance_body, deadline advance,
        event ingress, select_conduct, finish_silent_activity, and any
        heartbeat/activity trace — the tick, the body, and conduct do not
        move. Only cognition_trigger traces and the records the machinery
        itself adds (interoception, memory, temporal, dream-derived
        thoughts) persist.
        """
        state = self.engine.state
        start = self.workspace.sequence
        fresh_body = self._project_body()
        temporal = self._project_temporal()

        warranted = self._warrants_cognition(False, fresh_body, temporal)
        thought_ids = []
        if warranted and self.config.autonomous_cognition:
            for _ in range(self.config.max_thoughts):
                try:
                    thought = self.cognition.think(self.workspace.view())
                except Exception as exc:
                    self._trace({"kind": "cognition_error",
                                 "error_type": type(exc).__name__})
                    break
                if thought is None:
                    break
                if (not isinstance(thought, Thought) or not isinstance(thought.text, str)
                        or not 0 < len(thought.text.strip()) <= THOUGHT_MAX_CHARS):
                    self._trace({"kind": "rejected_thought", "reason": "invalid_shape"})
                    break
                text = thought.text.strip()
                if any(r.source == "thought" and r.first_person == text
                       and state.tick - r.tick < 6 for r in self.workspace.records):
                    break
                item = self._add("thought", text,
                                 concepts=tuple(sorted(concepts(text))),
                                 generated_by="cognition",
                                 available_to_cognition=self.config.inner_ear)
                thought_ids.append(item.id)
                if not self.config.inner_ear:
                    break
                self._hear(item)
        return {"tick": state.tick, "action": "sleep", "thoughts": thought_ids,
                "experience_count": self.workspace.sequence - start}

    def _warrants_cognition(self, incoming, fresh_body, temporal):
        """Fatigue-scaled cognition admission (friction mutation, 2026-09-24).

        The frozen engine admits an unresolved concern when its activation
        reaches config.activation_threshold. Here the threshold is scaled by
        body weariness first: below the focus floor only high-urgency
        triggers warrant a cognition call, so silence becomes state-driven
        rather than merely the absence of triggers. The adjustment is
        temporary and restored before return; nothing persists. (The config
        dataclass is frozen, so the threshold is swapped via a replaced
        config object rather than a field assignment.)
        """
        base = self.config.activation_threshold
        scaled = _friction.cognition_threshold(base, self.engine.state.needs)
        if scaled == base:
            return super()._warrants_cognition(incoming, fresh_body, temporal)
        prior = self.config
        self.config = dataclasses.replace(prior, activation_threshold=scaled)
        try:
            return super()._warrants_cognition(incoming, fresh_body, temporal)
        finally:
            self.config = prior

    def inject_thought(self, text: str, trigger_kind: str = "answered",
                       generated_by: str = "cognition",
                       thinker: str | None = None) -> str:
        """Record a private thought through the inner ear, outside a heartbeat.

        Used for answering queued cognition prompts and for voluntary thinking.
        generated_by stamps the honest origin: "answered:<prompt-id>@<tick>"
        for inbox answers, "answered-external:<prompt-id>@<tick>" for answers
        to externally-authored prompts (`mind queue`), "voluntary" for
        unprompted thinking, "voluntary:inspection" for unprompted thinking
        that reports an instrument reading (`mind think --inspection`) —
        thinker-composed, therefore still self-authored — and "cognition"
        heartbeat produced (e.g. a live model provider). Echoes that
        resurface while asleep are stamped "dream-derived" by _add, not here.
        thinker optionally stamps the answering host's free-text label
        (e.g. a model identifier) as a `thinker` field on the record;
        None leaves the record unstamped (legacy behavior, byte-identical
        to today). The stamp is provenance metadata: it is never read by
        any ranking, retrieval, or conduct path. Only thinker-authored
        paths pass a label — engine, dream-derived, interoception, and
        all other record sources never carry one.
        Returns the thought's record id.
        """
        text = validate_thought_text(text)
        if thinker is not None:
            thinker = validate_thinker_label(thinker)
        with self._transaction():
            state = self.engine.state
            if any(r.source == "thought" and r.first_person == text
                   and state.tick - r.tick < 6 for r in self.workspace.records):
                raise ValueError("that thought was already recorded recently")
            item = self._add(
                "thought", text,
                concepts=tuple(sorted(concepts(text))),
                generated_by=generated_by,
                available_to_cognition=True,
                thinker=thinker,
            )
            self.trigger = {"kind": trigger_kind, "parents": [], "depth": 1}
            self._hear(item)
            return item.id

    def release_commitment(self, commitment_id: str, *, outcome: str, tick: int):
        """Close a commitment as deliberately released — a first-class state.

        The frozen engine's Continuity.resolve_commitment(kept=False) stores
        "broken" and writes a "did not follow through" insight. That is the
        correct semantics for a promise_broken event (a genuine breakage),
        but a deliberate release is psychologically different: let go on
        purpose, not failed. Releasing is not breaking, and the store must
        not conflate them — so this shadows the engine's resolve with the
        "released" category and honest prose, replicating its bookkeeping
        (outcome, resolved_tick, a commitment_result insight at the same
        weight the engine's resolve uses, 0.45 + importance*0.45). The
        caller owns the transaction. Pre-freeze gate 1 (categorical
        commitment-state semantics, Stage A): "released" is now stored,
        never reconstructed later from "broken".
        """
        item = self.continuity.state.commitments[commitment_id]
        if item.status not in {"open", "overdue"}:
            raise ValueError(
                f"commitment {commitment_id[:8]} is already {item.status}")
        item.status = "released"
        item.outcome = str(outcome)
        item.resolved_tick = int(tick)
        # _add_insight is the engine's only writer of ReflectionInsight
        # (it applies the retention limit); called from the calibos-mind
        # layer with the same weight formula the engine's resolve_commitment
        # uses. _add_insight clamps the confidence itself.
        self.continuity._add_insight(
            "commitment_result",
            f"{item.actor} deliberately released: {item.description}",
            0.45 + item.importance * 0.45,
            item.evidence_ids,
            int(tick),
            "commitment_resolution",
        )
        return item
