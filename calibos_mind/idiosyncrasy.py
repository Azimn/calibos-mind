"""Idiosyncrasy inventory — the Article 29 (Lack of idiosyncrasy)
stable-differentiation signals, in one read-only command
(2026-12-27).

Article 29: idiosyncrasy is stable differentiation with a
traceable history, not arbitrary eccentricity; randomly injected
oddities are no stronger evidence than polished personas; the
diagnostic is comparable agents given different benign
experiences, coherent distinctions across later contexts, with
surface vocabulary controlled. No instrument separated
traceable-history differentiation from authored/generic template
or floor, and no comparable-agent differential-experience test
exists. This module builds only the inventory — per-channel
measured values with a mechanical classification — and installs
no quirk, eccentricity, grudge, or bias as theater. It does not
prove idiosyncrasy, and it says so every time.

Channels (seven; preferences split by class because learned and
authored are different kinds of evidence), each classified
mechanically from the measured values, never from an origin
story: ``differentiated`` = more than one distinct measured
value within the channel; ``identical-template`` = more than one
item carrying one distinct measured value (a mechanical label
for identical values, not by itself an origin claim);
``single`` = one item; ``none`` = no items; ``at-floor`` =
narrative claims all at motivation.py's floor, where confidence
is uninformative even if the stored values differ inside the
floor band. Authored channels are labelled initialization:
distinct authored values are differentiated as values, never
presented as traceable-history differentiation.

1. Conduct (personality_report.py's reader, reused whole):
   lifetime + window action counts/shares, actions present,
   top action(s) and top share, window-vs-lifetime drift L1
   (undefined — insufficient window, never a quiet zero — below
   personality.py's MIN_WINDOW, following personality_report's
   discipline). Classification is over distinct (lifetime count,
   window count) pairs per action — both printed measured
   values — so equal lifetime shares with a differentiated
   window are differentiated, never labelled identical-template
   over a printed drift (critic round 1).
2. Formed habits (learning.py's validator via development.py /
   personality_report.py): count, distinct strengths with
   values/range, distinct last-used (the never-used sentinel
   rendered "never used", never as a tick), at/above the bypass
   threshold count. Classification is over distinct
   (strength, last-used) pairs.
3. Authored habits: count, distinct strengths; labelled
   initialization, identical strengths across more than one =
   identical-template, not history (spec rule: last-used does
   not rescue an authored strength template).
4. Preferences, learned and authored separately (learning.py's
   validator): per class distinct (valence, confidence) pair
   count and valence sign counts (positive/negative/zero;
   -0.0 is zero); learned also updated_tick min/max and ticks
   since the max. Learned classification is over distinct
   (valence, confidence, updated_tick) triples — the printed
   recency is a measured value, so identical pairs updated at
   different ticks are differentiated, consistent with formed
   habits including last-used (critic round 1). Authored
   classification stays over the printed pair only (its
   updated_tick is not printed). Preference target text is
   never rendered and never carried in the report dict.
5. Narrative claims (learning.py's validator, at-floor via
   motivation.py): count, distinct confidences, at-floor count.
   Claim text is never rendered or carried.
6. Relationships (relationships.py's reader): count, distinct
   familiarity count + values. Person names/keys are never
   rendered or carried.

Summary line: counts of the seven channels by classification,
explicitly not a score of individuality.

Gap lines, always printed including a fresh store: no
comparable agent given different benign experiences has been run
(a live twin is Jay-gated); surface vocabulary is uncontrolled;
authored/template and floor channels are not traceable-history
differentiation; learned-preference recency wording tracks the
measured ticks-since-max (named-none/undefined when there are
no learned preferences); cross-context coherence is unmeasured;
an injected oddity would be theater and is refused.

Fail-loud discipline (same contract as development /
pathdependence; regression genome: silent defaults, silent zero
on missing sections, read-only violations):

- Malformed payload/sidecar — missing sections, wrong types,
  bool-as-int, non-finite anywhere in the payload tree including
  unread extra fields (development.py's whole-tree validation,
  reused), duplicate JSON keys (CLI payload parse and
  personality_report's strict sidecar parse), future ticks
  (record/habit/preference/claim/relationship/conduct window),
  non-string relationship keys (pathdependence.py's guard,
  reused, so relationships.py never leaks a TypeError) — raises
  ValueError before any report line; the CLI pre-validates the
  raw payload (mode=ro) and the personality-drift sidecar
  BEFORE constructing the subject, so loader defaults never
  print as measured zeros and the CLI prints zero stdout. The
  only sidecar read is personality-drift.json, through
  personality_report.py's writer-domain reader; no definition
  of formed habit, learned preference, at-floor claim, or
  familiarity is forked.
- Fresh/absent/present-empty are defined and nothing is minted:
  an absent drift sidecar is named absent, distinct from a
  present-but-empty one; undefined shares/top-share/drift/
  ranges/recency are named undefined, never quiet zeros.
- Distinct-value counting is exact: raw stored values go into
  sets with no float() conversion (pathdependence round-2
  lesson), so distinct large ints (authored habit strengths,
  familiarity) never collapse, while numerically equal int/float
  pairs (1 vs 1.0, -0.0 vs 0.0) collapse by equality, as they
  should. Rendered representatives are canonical, never
  insertion-chosen (critic round 1): an equal int/float class
  renders the exact int, a signed-zero class renders 0.0, so
  swapping which (unrendered) person holds 1 vs 1.0 changes no
  text, and large ints keep full precision. Bounded channels
  (formed strengths in [REMOVAL_FLOOR, GROWTH_CAP]) render
  canonical floats with -0.0 normalized to 0.0. Adjacent
  channels audited for the same class: authored strengths,
  claim confidences, and preference pairs render counts only
  (no values), so no representative can leak there.
- Read-only: the payload content and every sidecar are
  byte-identical after the command (subject construction's
  payload-row rewrite is the known CLI-construction genome
  item, scoped to payload content), no file is created or
  modified, no ``.tmp`` shadow. This module owns no sidecar.
- Dream isolation: dream ticks freeze tick/conduct and never
  call the habit/preference/claim/relationship writers, so the
  whole report is unchanged across a dream tick.
- Determinism: identical store + sidecar -> byte-identical
  text (actions/habits/values sorted, floats in fixed form,
  no clock). Rendered keys are quoted and escaped injectively
  (learning.py ``_one_line``) so an embedded quote or line
  boundary cannot forge a line.

It is an inventory, not a claim: differentiated values inside
one store show stable differentiation is present to be
explained; without a comparable agent, controlled vocabulary,
and cross-context coherence, they do not prove idiosyncrasy in
the Article 29 sense, and the gap lines say so every time.
"""
from __future__ import annotations

from .development import validate_raw_payload as _development_validate
from .learning import (
    BYPASS_THRESHOLD,
    FORMED_PREFIX,
    _narrative_claims,
    _one_line,
    _preference_counts,
)
from .pathdependence import _validate_relationship_keys
from .personality import MIN_WINDOW
from .personality_report import _fmt_shares, personality_report
from .relationships import relationships_report

# The never-fired habit stamp (learning.py validates last_used_tick
# as exactly this or a tick in [0, tick]). Rendered "never used",
# never as a literal tick. Same constant development.py names.
NEVER_USED_TICK = -10_000

CLASSIFICATIONS = ("differentiated", "identical-template",
                   "single", "none", "at-floor")

# Channel units for the summary count, in report order.
CHANNELS = ("conduct", "formed_habits", "authored_habits",
            "learned_preferences", "authored_preferences",
            "narrative_claims", "relationships")


def _classify(count: int, distinct: int) -> str:
    """The mechanical classification: none / single by item
    count, then identical-template (many items, one distinct
    measured value) vs differentiated (more than one distinct
    measured value)."""
    if count == 0:
        return "none"
    if count == 1:
        return "single"
    if distinct <= 1:
        return "identical-template"
    return "differentiated"


def _distinct_count(values) -> int:
    """Exact distinct count over raw stored values. No float()
    conversion: that would collapse distinct large ints
    (2**60 vs 2**60+1) into one value. Numerically equal
    int/float (1 vs 1.0, -0.0 vs 0.0) still collapses by
    equality/hash, as it should."""
    return len(set(values))


def _canonical_distinct_values(values) -> list:
    """Sorted distinct values with a canonical representative
    per equality class, independent of insertion order.

    A plain set keeps whichever equal variant was inserted
    first, so {1, 1.0} renders "1" or "1.0" (and {-0.0, 0.0}
    renders "-0.0" or "0.0") depending on which unrendered
    holder carried which spelling — rendering nondeterminism
    over identical channel values (critic round 1). Canonical
    choice: an int variant wins (exact, and large ints keep
    full precision — never float()); otherwise the float
    variant with signed zero normalized to 0.0. Sorting mixed
    int/float compares exactly, no float() conversion."""
    groups: dict = {}
    for value in values:
        groups.setdefault(value, []).append(value)
    canonical = []
    for variants in groups.values():
        ints = [v for v in variants
                if isinstance(v, int) and not isinstance(v, bool)]
        if ints:
            canonical.append(ints[0])
            continue
        floats = [v for v in variants if isinstance(v, float)]
        if floats:
            value = floats[0]
            canonical.append(0.0 if value == 0 else value)
            continue
        canonical.append(variants[0])
    return sorted(canonical)


def _canonical_float(value) -> float:
    """Bounded-channel float rendering with -0.0 normalized to
    0.0, so equal strengths render identically whichever habit
    holds the signed zero."""
    result = float(value)
    return 0.0 if result == 0 else result


def validate_raw_payload(payload, *, drift_path=None) -> int:
    """Raise ValueError on any malformed idiosyncrasy input in
    the raw persisted payload or the personality-drift sidecar;
    else return the validated tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (development/pathdependence pattern): the engine
    loader silently rebuilds missing/falsy sections as empty and
    defaults missing fields, which would print measured numbers
    over corrupted state. development.py's validation covers the
    whole payload tree (non-finite/absurd values anywhere,
    records, habits, preferences, claims via learning.py);
    relationships.py's reader covers familiarity/contact ticks
    (non-string keys refused first); personality_report.py's
    reader covers the drift sidecar's writer domains (duplicate
    keys, future window ticks, window/lifetime coherence).
    Read-only; builds no report, mints nothing.
    """
    _development_validate(payload)
    tick = payload["engine"]["tick"]
    _validate_relationship_keys(payload)
    relationships_report(payload)
    personality_report(payload, drift_path=drift_path,
                       counterfactual_path=None)
    return tick


def _conduct_channel(conduct: dict) -> dict:
    lifetime_counts = conduct["lifetime_counts"]
    window_counts = conduct["window_counts"]
    # Classification over distinct (lifetime, window) count
    # pairs per action: both are printed measured values, so a
    # differentiated window (or drift) can never sit under an
    # identical-template label earned on lifetime alone.
    actions = sorted(set(lifetime_counts) | set(window_counts))
    distinct_pairs = _distinct_count(
        (lifetime_counts.get(action, 0),
         window_counts.get(action, 0)) for action in actions)
    top_count = max(lifetime_counts.values(), default=None)
    top_actions = sorted(
        action for action, count in lifetime_counts.items()
        if count == top_count) if top_count is not None else []
    return {
        "present": conduct["present"],
        "lifetime_total": conduct["lifetime_total"],
        "lifetime_counts": lifetime_counts,
        "lifetime_shares": conduct["lifetime_shares"],
        "window_total": conduct["window_total"],
        "window_counts": conduct["window_counts"],
        "window_shares": conduct["window_shares"],
        "actions_present": sorted(lifetime_counts),
        "window_actions_present": sorted(conduct["window_counts"]),
        "top_actions": top_actions,
        "top_share": (conduct["lifetime_shares"][top_actions[0]]
                      if top_actions else None),
        "drift_l1": conduct["drift_l1"],
        "distinct_lifetime_window_pair_count": distinct_pairs,
        # One action is single however many ticks; several
        # actions are identical-template only when every
        # (lifetime, window) pair is the same measured value.
        "classification": _classify(len(actions), distinct_pairs),
    }


def _habit_channels(habits: dict, personality: dict) -> tuple:
    formed_keys = sorted(
        key for key in habits if key.startswith(FORMED_PREFIX))
    authored_keys = sorted(
        key for key in habits if not key.startswith(FORMED_PREFIX))
    # Cross-check the raw partition against personality_report's
    # validated formed rows: disagreement would mean a forked
    # definition crept in, which is malformed-report territory,
    # never a number to print.
    if len(formed_keys) != personality["formed_habit_count"]:
        raise ValueError(
            "malformed store: formed-habit partition disagrees "
            "with personality_report")
    formed_strengths = [habits[key]["strength"]
                        for key in formed_keys]
    formed_last_used = [habits[key]["last_used_tick"]
                        for key in formed_keys]
    strength_values = sorted(
        {_canonical_float(v) for v in formed_strengths})
    rows = [{
        "key": key,
        "strength": _canonical_float(habits[key]["strength"]),
        "last_used_tick": (
            None if habits[key]["last_used_tick"] == NEVER_USED_TICK
            else habits[key]["last_used_tick"]),
        "never_used":
            habits[key]["last_used_tick"] == NEVER_USED_TICK,
        "at_or_above_bypass":
            float(habits[key]["strength"]) >= BYPASS_THRESHOLD,
    } for key in formed_keys]
    formed = {
        "count": len(formed_keys),
        "distinct_strength_count": _distinct_count(formed_strengths),
        "strength_values": strength_values,
        "strength_min": strength_values[0] if strength_values else None,
        "strength_max": strength_values[-1] if strength_values else None,
        "distinct_last_used_count": _distinct_count(formed_last_used),
        "last_used_values": sorted(
            {t for t in formed_last_used if t != NEVER_USED_TICK}),
        "never_used_count": sum(
            1 for t in formed_last_used if t == NEVER_USED_TICK),
        "at_or_above_bypass": personality["formed_at_or_above_bypass"],
        "bypass_threshold": BYPASS_THRESHOLD,
        "rows": rows,
        "classification": _classify(
            len(formed_keys),
            _distinct_count(zip(formed_strengths, formed_last_used))),
    }
    authored_strengths = [habits[key]["strength"]
                          for key in authored_keys]
    authored = {
        "count": len(authored_keys),
        "distinct_strength_count":
            _distinct_count(authored_strengths),
        # Spec rule: identical authored strengths across more
        # than one habit are identical-template initialization,
        # whatever their last-used ticks say.
        "classification": _classify(
            len(authored_keys),
            _distinct_count(authored_strengths)),
    }
    return formed, authored


def _preference_channel(preferences: dict, learned: bool,
                        tick: int) -> dict:
    # Raw valence/confidence/updated_tick only: target text is
    # never extracted, so it cannot leak into the report dict.
    rows = [pref for pref in preferences.values()
            if pref["learned"] is learned]
    pairs = [(pref["valence"], pref["confidence"]) for pref in rows]
    channel = {
        "count": len(rows),
        "distinct_pair_count": _distinct_count(pairs),
        "valence_signs": {
            "positive": sum(1 for v, _c in pairs if v > 0),
            "negative": sum(1 for v, _c in pairs if v < 0),
            "zero": sum(1 for v, _c in pairs if v == 0),
        },
    }
    if learned:
        # Classification over (valence, confidence, updated_tick)
        # triples: updated_tick min/max/since are printed
        # measured values, so identical pairs learned at
        # different ticks are differentiated — consistent with
        # formed habits including last-used in their pair.
        triples = [(pref["valence"], pref["confidence"],
                    pref["updated_tick"]) for pref in rows]
        channel["distinct_triple_count"] = _distinct_count(triples)
        channel["classification"] = _classify(
            len(rows), channel["distinct_triple_count"])
        updated = [pref["updated_tick"] for pref in rows]
        channel["min_updated_tick"] = min(updated) if updated else None
        channel["max_updated_tick"] = max(updated) if updated else None
        channel["ticks_since_max"] = (
            tick - max(updated) if updated else None)
    else:
        # Authored: updated_tick is not printed, so the printed
        # pair is the whole classification basis.
        channel["classification"] = _classify(
            len(rows), _distinct_count(pairs))
    return channel


def idiosyncrasy_report(state: dict, *, drift_path=None) -> dict:
    """The stable-differentiation inventory from one inspect()
    snapshot plus the personality-drift sidecar path.

    Pure read: every input validates (development.py whole-tree
    + learning.py habit/preference/claim validators,
    relationships.py familiarity, personality_report.py conduct)
    before the report dict is built, so a malformed store or
    sidecar raises ValueError before any report line. Nothing
    is written; a fresh store reports defined empty state
    without minting anything. Preference target text, claim
    text, and person names are not carried in the dict.
    Undefined values are None, never quiet zeros: top share and
    drift L1 with no/insufficient conduct, strength range with
    no formed habits, learned-preference recency with none.
    """
    _development_validate(state)
    tick = state["engine"]["tick"]
    _validate_relationship_keys(state)
    rels = relationships_report(state)
    if rels["tick"] != tick:
        raise ValueError(
            f"malformed store: relationships tick {rels['tick']} "
            f"disagrees with store tick {tick}")
    personality = personality_report(
        state, drift_path=drift_path, counterfactual_path=None)
    if personality["tick"] != tick:
        raise ValueError(
            f"malformed store: personality tick "
            f"{personality['tick']} disagrees with store tick {tick}")

    engine = state["engine"]
    conduct = _conduct_channel(personality["conduct"])
    formed, authored_habits = _habit_channels(
        engine["habits"], personality)
    # _preference_counts re-validates the whole writer shape and
    # is the count definition; the per-class channels must agree.
    pref_counts = _preference_counts(engine["preferences"], tick)
    learned_prefs = _preference_channel(
        engine["preferences"], True, tick)
    authored_prefs = _preference_channel(
        engine["preferences"], False, tick)
    if (learned_prefs["count"] != pref_counts["learned"]
            or authored_prefs["count"] != pref_counts["authored"]):
        raise ValueError(
            "malformed store: preference partition disagrees "
            "with learning.py counts")
    claim_rows = _narrative_claims(engine["narrative"], tick)
    at_floor = sum(1 for row in claim_rows if row["at_floor"])
    distinct_confidences = _distinct_count(
        claim["confidence"] for claim in engine["narrative"].values())
    claims = {
        "count": len(claim_rows),
        "distinct_confidence_count": distinct_confidences,
        "at_floor": at_floor,
        # All-at-floor overrides distinctness: floor confidence
        # is uninformative even when values differ inside the
        # floor band.
        "classification": (
            "at-floor" if claim_rows and at_floor == len(claim_rows)
            else _classify(len(claim_rows), distinct_confidences)),
    }
    familiarity_values = _canonical_distinct_values(
        row["familiarity"] for row in rels["rows"])
    relationships = {
        "count": rels["n_relationships"],
        "distinct_familiarity_count": len(familiarity_values),
        "familiarity_values": familiarity_values,
        "classification": _classify(
            rels["n_relationships"], len(familiarity_values)),
    }
    channels = {
        "conduct": conduct["classification"],
        "formed_habits": formed["classification"],
        "authored_habits": authored_habits["classification"],
        "learned_preferences": learned_prefs["classification"],
        "authored_preferences": authored_prefs["classification"],
        "narrative_claims": claims["classification"],
        "relationships": relationships["classification"],
    }
    return {
        "tick": tick,
        "conduct": conduct,
        "formed_habits": formed,
        "authored_habits": authored_habits,
        "learned_preferences": learned_prefs,
        "authored_preferences": authored_prefs,
        "narrative_claims": claims,
        "relationships": relationships,
        "summary": {
            "channel_count": len(CHANNELS),
            "channels": channels,
            "by_classification": {
                name: sum(1 for c in channels.values() if c == name)
                for name in CLASSIFICATIONS},
        },
    }


def _gap_lines(rep: dict) -> list:
    """The always-printed gap lines; the learned-preference
    recency wording tracks the measured ticks-since-max, or is
    named-none/undefined when there are no learned preferences."""
    learned = rep["learned_preferences"]
    if learned["count"] == 0:
        recency = (
            "no learned preferences exist, so no "
            "ticks-since-most-recent-update interval is defined "
            "(named-none, not a measured zero recency)")
    else:
        recency = (
            f"the most recent learned-preference update was "
            f"{learned['ticks_since_max']} ticks ago (tick "
            f"{learned['max_updated_tick']} of {rep['tick']}) — "
            f"whether that interval is staleness or settled "
            f"disposition is not decided by this count")
    return [
        "  gaps (unmeasured, not passed):",
        "    - no comparable agent given different benign "
        "experiences has been run — the Article 29 diagnostic "
        "needs that comparison, and a live twin is Jay-gated, "
        "so differentiation here is inventory, not proof",
        "    - surface vocabulary is uncontrolled — distinct "
        "values could track wording rather than disposition, "
        "and nothing here separates the two",
        "    - authored, identical-template, and at-floor "
        "channels are not traceable-history differentiation — "
        "initialization and floor values are labelled as such, "
        "never counted as history",
        f"    - learned-preference recency: {recency}",
        "    - cross-context coherence is unmeasured — whether "
        "these distinctions hold coherently across later "
        "contexts has no instrument here",
        "    - an injected oddity would be theater and is "
        "refused — no quirk, eccentricity, grudge, or bias is "
        "installed to manufacture differentiation",
    ]


def format_idiosyncrasy_report(rep: dict) -> str:
    """The report as deterministic text: identical store +
    sidecar -> byte-identical text. Rendered keys (actions,
    formed habit keys) are quoted/escaped so an embedded quote
    or line boundary cannot forge a line; preference target
    text, claim text, and person names never appear."""
    lines = [
        f"idiosyncrasy (tick {rep['tick']}) — read-only",
        "  scope (Article 29): stable differentiation with a "
        "traceable history, not arbitrary eccentricity; this is "
        "an inventory of measured differentiation per channel "
        "and does not prove idiosyncrasy",
        "  classification (mechanical, from measured values): "
        "differentiated = more than one distinct measured value "
        "in the channel; identical-template = more than one "
        "item, one distinct measured value; single = one item; "
        "none = no items; at-floor = all narrative claims at "
        "the confidence floor. Basis per channel is the printed "
        "tuple: conduct (lifetime, window) counts, formed habits "
        "(strength, last-used), learned preferences (valence, "
        "confidence, updated_tick); authored habits, authored "
        "preferences, claims, and relationships classify on "
        "their printed value only (strength / pair / confidence "
        "/ familiarity)",
        "  channels:",
    ]
    conduct = rep["conduct"]
    lines.append(
        f"    conduct [{conduct['classification']}]: "
        f"classification over "
        f"{conduct['distinct_lifetime_window_pair_count']} "
        f"distinct (lifetime, window) count pairs")
    if not conduct["present"]:
        lines.append(
            "      no conduct recorded — no personality-drift "
            "sidecar (absent, not present-empty); lifetime 0 "
            "action-bearing ticks, shares undefined; window 0, "
            "shares undefined")
    elif conduct["lifetime_total"] == 0:
        lines.append(
            "      lifetime conduct: 0 action-bearing ticks; "
            "shares undefined — no conduct recorded "
            "(personality-drift sidecar present but empty)")
        lines.append(
            "      window conduct: 0 action-bearing ticks; "
            "shares undefined — no conduct recorded")
    else:
        lines.append(
            f"      lifetime conduct: "
            f"{conduct['lifetime_total']} action-bearing ticks; "
            f"actions present: {len(conduct['actions_present'])} "
            f"({', '.join(_one_line(a) for a in conduct['actions_present'])}); "
            f"shares: {_fmt_shares(conduct['lifetime_shares'], conduct['lifetime_counts'])}")
        lines.append(
            f"      window conduct: {conduct['window_total']} "
            f"action-bearing ticks; actions present: "
            f"{len(conduct['window_actions_present'])} "
            f"({', '.join(_one_line(a) for a in conduct['window_actions_present'])}); "
            f"shares: {_fmt_shares(conduct['window_shares'], conduct['window_counts'])}")
    if conduct["top_share"] is None:
        lines.append(
            "      top action share: undefined — no conduct "
            "recorded")
    else:
        lines.append(
            f"      top action(s): "
            f"{', '.join(_one_line(a) for a in conduct['top_actions'])}; "
            f"top-action share {conduct['top_share']:.4f}")
    if conduct["drift_l1"] is None:
        lines.append(
            f"      window-vs-lifetime drift L1: undefined — "
            f"insufficient window "
            f"({conduct['window_total']}/{MIN_WINDOW}), never a "
            f"quiet zero")
    else:
        lines.append(
            f"      window-vs-lifetime drift L1: "
            f"{conduct['drift_l1']:.4f}")

    formed = rep["formed_habits"]
    if formed["count"] == 0:
        lines.append(
            f"    formed habits [{formed['classification']}]: "
            f"none — 0 total; distinct strengths: 0 (none; range "
            f"undefined); distinct last-used: 0 (none); "
            f"at/above bypass threshold "
            f"{formed['bypass_threshold']:.2f}: 0")
    else:
        values = ", ".join(repr(v)
                            for v in formed["strength_values"])
        last_used = [str(t) for t in formed["last_used_values"]]
        if formed["never_used_count"]:
            last_used.append(
                f"never used x{formed['never_used_count']}")
        lines.append(
            f"    formed habits [{formed['classification']}]: "
            f"{formed['count']} total; distinct strengths: "
            f"{formed['distinct_strength_count']} ({values}; "
            f"range {formed['strength_min']!r}–"
            f"{formed['strength_max']!r}); distinct last-used: "
            f"{formed['distinct_last_used_count']} "
            f"({', '.join(last_used)}); at/above bypass "
            f"threshold {formed['bypass_threshold']:.2f}: "
            f"{formed['at_or_above_bypass']}")
        for row in formed["rows"]:
            last = ("never used" if row["never_used"] else
                    f"last used tick {row['last_used_tick']}")
            bypass = (" (at/above bypass)"
                      if row["at_or_above_bypass"] else "")
            lines.append(
                f'      "{_one_line(row["key"])}": strength '
                f"{row['strength']:.4f}, {last}{bypass}")

    authored = rep["authored_habits"]
    lines.append(
        f"    authored habits [{authored['classification']}]: "
        f"{authored['count']} total (initialization, not "
        f"traceable history); distinct strengths: "
        f"{authored['distinct_strength_count']}")

    for label, channel, note in (
            ("learned preferences", rep["learned_preferences"],
             "learned"),
            ("authored preferences", rep["authored_preferences"],
             "initialization, not traceable history")):
        signs = channel["valence_signs"]
        head = (
            f"    {label} [{channel['classification']}]: "
            f"{channel['count']} total ({note}); distinct "
            f"(valence, confidence) pairs: "
            f"{channel['distinct_pair_count']}; valence signs: "
            f"positive {signs['positive']}, negative "
            f"{signs['negative']}, zero {signs['zero']}")
        if label == "learned preferences":
            head += (
                f"; distinct (valence, confidence, updated_tick) "
                f"triples: {channel['distinct_triple_count']} "
                f"(classification basis)")
            if channel["count"] == 0:
                head += (
                    "; updated_tick min/max undefined, ticks "
                    "since most recent update undefined — no "
                    "learned preferences")
            else:
                head += (
                    f"; updated_tick min "
                    f"{channel['min_updated_tick']}, max "
                    f"{channel['max_updated_tick']}, "
                    f"{channel['ticks_since_max']} ticks since "
                    f"most recent update")
        lines.append(
            head + " (preference target text not shown)")

    claims = rep["narrative_claims"]
    lines.append(
        f"    narrative claims [{claims['classification']}]: "
        f"{claims['count']} total; distinct confidences: "
        f"{claims['distinct_confidence_count']}; at floor: "
        f"{claims['at_floor']} (claim text not shown)")

    rels = rep["relationships"]
    if rels["count"] == 0:
        lines.append(
            f"    relationships [{rels['classification']}]: "
            f"none — 0 total; distinct familiarity values: 0 "
            f"(none) (person names not shown)")
    else:
        values = ", ".join(repr(v)
                            for v in rels["familiarity_values"])
        lines.append(
            f"    relationships [{rels['classification']}]: "
            f"{rels['count']} total; distinct familiarity "
            f"values: {rels['distinct_familiarity_count']} "
            f"({values}) (person names not shown)")

    summary = rep["summary"]
    counts = summary["by_classification"]
    lines.append(
        f"  summary: {summary['channel_count']} channels — "
        + ", ".join(f"{name} {counts[name]}"
                    for name in CLASSIFICATIONS)
        + "; counts of channel classifications only, explicitly "
          "not a score of individuality")
    lines.extend(_gap_lines(rep))
    return "\n".join(lines) + "\n"
