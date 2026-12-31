"""Humor report — the Article 33 (Humor) history-trace audit, in
one read-only command (2026-12-31).

Article 33's diagnostic concern is a claimed shared-amusement
history leaving no trace in what later becomes salient, surprising,
or funny. The claim exists (Jay, 2026-11-23, working additions:
shared amusement in live interaction), and lived unprompted
circumstance-tied humor is on record outside the store — but the
in-store trace is thin, and no instrument separated that trace
from a sense-of-humor claim. This module builds only the audit
surface: a read-only report over existing state, each channel
mechanically classified from the printed numbers. It installs no
joke generation, rewards no wit, laughter, or comic quality (the
V4 scope rule: those are not criteria), and it does not measure
humor, amusement, or consciousness; it says so every time. The
frozen engine and the cartridge are untouched, and it owns no
sidecar or state of its own.

Channels, each mechanically classified from the printed numbers,
summary counts by class, explicitly not a humor score:

1. Marker trace: a fixed humor-family lexicon (``LEXICON``,
   printed in the report so the count is reproducible) matched
   against record concepts — the record text carrier this audit
   reads; record ``first_person`` text is never read or rendered.
   Matching is case-insensitive, and a term counts only when
   neither adjacent character blocks the boundary. A blocker is
   a Unicode word character other than underscore (``[^\\W_]``:
   letters and digit-like numbers), a mark (categories Mn, Me,
   Mc), or a format character (category Cf) other than soft
   hyphen (U+00AD) and zero-width space (U+200B), which
   separate like a hyphen or a space. So ``humor`` matches in
   ``shared-humor``, ``humor_family``, ``learned:humor``, and
   ``humor's`` (hyphen, underscore, colon, and apostrophe
   separate), but not in ``humorousness`` (``humorous`` does
   not match inside it), ``punch`` / ``spun`` / ``punish``
   (``pun`` does not match inside them), ``éhumor``, ``punα``,
   or ``٣humor``. Mark and format blockers make the counts
   invariant under canonical normalization (NFC/NFD): the
   decomposed ``e`` + combining acute + ``humor`` is blocked
   exactly as precomposed ``éhumor`` is, ``humor`` + combining
   acute is blocked, and joiner or variation-selector
   adjacency (``humor`` + ZWJ, ``humor`` + U+FE0F) is blocked
   rather than separating (critic rounds 1-2, 2026-12-31).
   Every lexicon alternative is tested
   directly against its target and against canaries (dead-regex-
   branch genome item). Reported: total records, records with at
   least one marker, per-term record counts (a record counts once
   per term it matches, however many concepts carry it), marker
   records by source (environment.py's known sources plus an
   other count — an unknown source string is counted, never
   rendered, because a stored string can carry private text) and
   by ``generated_by`` class (agency.py's classifier and class
   list, reused whole; other stamps are counted, never listed),
   first/last marker tick and span, and marker records in the
   last 100 ticks (agency.py's window, ``(tick - 100, tick]``)
   against the lifetime count. Both breakdowns sum to the marker
   total by construction. Classification: ``trace-present``
   (marker records > 0), ``trace-absent`` (0 of > 0 records, a
   measured zero), and a fresh/empty store is defined and named
   (0 of 0, nothing minted; the vacuous line says so rather than
   claiming a trace was looked for in a history that does not
   exist yet). First/last/span are None — named, never a quiet
   zero tick — when no marker record exists.
2. Partner specificity: relationship count and the distinct
   familiarity values (exact, large-int safe — idiosyncrasy.py's
   canonical distinct values, never ``float()``-converted, so
   2**60 and 2**60 + 1 stay distinct while 1 and 1.0 collapse by
   equality). Classification is idiosyncrasy.py's mechanical
   rule, reused: ``identical-template`` (count > 1, one distinct
   value), ``differentiated`` (more than one distinct value),
   ``single``, ``none``. Relationship keys/names are never
   rendered or carried. This measures whether partner-
   differentiated state exists at all for humor to be partner-
   specific through; it does not claim any relationship is a
   humor partner.
3. Comic-preference state: authored vs learned preference counts
   (learning.py's whole-writer-shape validator, as opacity /
   vulnerability reuse theirs), and the count of preferences
   whose key or target tag matches the humor lexicon — count
   only, split by learned/authored; preference text, keys, and
   targets are never rendered or carried. Classification:
   ``comic-preference-present`` (matching > 0),
   ``no-comic-preference`` (0 matching of > 0 total, measured),
   ``no-preferences`` (0 total, named).

Gap lines, always printed including a fresh store: prompted vs
unprompted humor is not recorded; partner response (laughter,
callback, misfire) is not recorded; renderer-generated wordplay
vs history-shaped humor is indistinguishable in this trace;
paraphrase / renderer-substitution robustness is untested; no
longitudinal probe (differing benign incidents, then later
recognition/reuse without restating the setup) has been run;
marker presence is lexicon bookkeeping, not amusement. No humor,
amusement, or consciousness claim is made.

Fail-loud discipline (same contract as opacity / vulnerability /
friction; regression genome: silent defaults, silent zero on
missing sections, dead regex branches):

- Malformed inputs — missing config / engine tick / workspace
  records / engine preferences / engine relationships sections,
  wrong types, bool-as-number, non-finite or absurd-integer
  values anywhere in the store tree including unread extra
  fields (agency.py's whole-tree check with its commitment
  due_tick exemption), duplicate JSON keys in the payload (CLI
  parse), future ticks (records, preference updated_tick,
  relationship last_contact_tick), non-string relationship keys,
  huge-int familiarity (out of writer range in the whole-tree
  check, before relationships.py's ``math.isfinite`` could leak
  OverflowError) — raise ValueError before any report line; the
  CLI pre-validates the raw payload (mode=ro) BEFORE constructing
  the subject, so loader defaults never print as measured zeros
  and the CLI prints zero stdout. The persisted payload
  additionally carries the writer sections no channel reads,
  required present with writer types (vulnerability.py's
  ``_validate_writer_sections``), plus engine needs/habits/
  narrative required present and shape-validated by their
  owning validators (agency.py's ``_validate_needs``,
  learning.py's ``_formed_habits`` / ``_narrative_claims``) —
  the requirements vulnerability.py's own ``_validated`` adds
  on top of the writer sections, without which a corrupted
  needs/habits/narrative section would be loader-defaulted
  under a printed report (critic round 1, 2026-12-31).
  Non-string record keys are refused before resets.py's
  unknown-field ``sorted()`` can leak TypeError on mixed-type
  keys. Record shape validation is
  resets.py's load-boundary-aligned check plus learning.py's
  record validator, so a legacy record missing the defaulted
  ``concepts`` field reads as no concepts (as the loader counts
  it), while a present-but-wrong-typed ``concepts`` fails loud.
- Absent is named, never a measured zero: this report reads no
  sidecar, so there is no absent-sidecar state to name; the
  named absences are the fresh/empty store (0 of 0), no marker
  record (first/last/span undefined-as-absent), no relationships
  (``none``), and no preferences (``no-preferences``) — each
  distinct from its measured-zero counterpart. A missing
  preferences/relationships *section* is corruption, not
  absence: the writer always writes both.
- Private text is never rendered or carried in the report dict,
  including in error messages: record concepts and first_person
  text, preference keys/targets, relationship keys/names, unknown
  source strings, and other ``generated_by`` stamps are withheld
  (section and type named, values not); reused validators that
  quote offending values are re-raised sanitized with no chained
  traceback carrying the quoted text. The only strings rendered
  are the fixed lexicon, class names, known sources, and
  familiarity values.
- Read-only: payload content is byte-identical after the
  command (subject construction's payload-row rewrite is the
  known CLI-construction genome item, scoped to payload
  content), no file is created or modified, no ``.tmp`` shadow,
  nothing minted on a fresh store. This module owns no sidecar.
- Dream isolation: dream ticks freeze tick/body/conduct and
  never call the preference or relationship writers, so the
  partner and comic-preference channels and the gap lines are
  byte-identical across a dream tick; only the marker channel
  may move, when a dream adds records at the frozen tick, and
  then only by the added records' own markers.
- Determinism: identical store -> byte-identical text (lexicon,
  source, and class order fixed; familiarity representatives
  canonical, never insertion-chosen; no clock).

It is a trace audit, not a claim: a marker record shows a
humor-family concept was stored, not that anything was funny to
anyone, and the gap lines say what would actually discriminate
(prompted/unprompted, partner response, the longitudinal probe)
every time.
"""
from __future__ import annotations

import re
import unicodedata

from .agency import CLASSES, WINDOW, _classify, _reject_non_finite_tree
from .agency import _validate_needs
from .environment import KNOWN_SOURCES
from .idiosyncrasy import _canonical_distinct_values
from .idiosyncrasy import _classify as _differentiation_classify
from .learning import _formed_habits, _is_int, _narrative_claims
from .learning import _preference_counts, _require_map
from .learning import _validate_records
from .pathdependence import _validate_relationship_keys
from .relationships import relationships_report
from .resets import _validate_records as _validate_record_shapes
from .vulnerability import (
    _sanitized_validation,
    _validate_writer_sections,
)

# The fixed humor-family lexicon, in report order. Every term is
# a single word matched with the boundary in _is_boundary_blocker
# on both sides; inflections are separate terms
# because the boundary deliberately does not let "joke" match
# inside "jokes" or "laugh" inside "laughing". The list is
# printed in every report so a marker count can be re-derived by
# hand against exactly these terms.
LEXICON = (
    "humor", "humour", "humorous", "humorously",
    "funny", "joke", "jokes", "joking", "jest", "jesting",
    "laugh", "laughs", "laughed", "laughing", "laughter",
    "amusing", "amusement", "amused",
    "comic", "comedy", "comedic",
    "wit", "witty", "pun", "puns",
    "playful", "playfulness", "silly", "silliness",
    "giggle", "giggles", "giggling",
    "chuckle", "chuckles", "chuckling",
    "hilarious", "mirth", "levity", "farce",
    "banter", "tease", "teasing",
)

MARKER_CLASSIFICATIONS = ("trace-present", "trace-absent")
PARTNER_CLASSIFICATIONS = ("identical-template", "differentiated",
                           "single", "none")
PREFERENCE_CLASSIFICATIONS = ("comic-preference-present",
                              "no-comic-preference",
                              "no-preferences")

# Source buckets in report order: environment.py's known sources
# plus the other count (unknown source strings counted, never
# rendered — see the module docstring).
SOURCE_BUCKETS = KNOWN_SOURCES + ("other",)


# Boundary blockers, exactly as stated in the module docstring
# and the printed report. ``re`` has no Unicode category classes,
# so the mark/format part of the boundary is checked per
# occurrence in _matching_terms rather than in the regex.
_WORD_CHAR = re.compile(r"[^\W_]")
_MARK_CATEGORIES = frozenset(("Mn", "Me", "Mc"))
# The two Cf characters that separate instead of blocking: soft
# hyphen and zero-width space are word-break characters, like
# the hyphen and space they stand in for. Every other format
# character (ZWJ, ZWNJ, word joiner, bidi controls, tags, ...)
# blocks, as do all marks — variation selectors are Mn, so
# they block through the mark rule.
_FORMAT_SEPARATORS = frozenset(("\u00ad", "\u200b"))


def _is_boundary_blocker(char: str) -> bool:
    """True when ``char`` adjacent to a term blocks the match:
    a Unicode word character other than underscore
    (``[^\\W_]``), a mark (Mn/Me/Mc), or a format character
    (Cf) other than soft hyphen (U+00AD) and zero-width space
    (U+200B). Hyphen, underscore, colon, apostrophe, other
    punctuation, symbols, and whitespace separate. The mark
    rule is what makes counts invariant under canonical
    normalization: decomposed ``e`` + combining acute before
    ``humor`` blocks exactly as precomposed ``é`` does, and a
    combining mark on the term's last letter blocks exactly as
    the composed letter breaks the term (critic round 2,
    2026-12-31)."""
    if char in _FORMAT_SEPARATORS:
        return False
    category = unicodedata.category(char)
    if category in _MARK_CATEGORIES or category == "Cf":
        return True
    return _WORD_CHAR.match(char) is not None


def _term_pattern(term: str) -> re.Pattern:
    """One lexicon term, case-insensitive. The boundary is not
    in the regex (``re`` cannot express mark/format categories);
    _matching_terms checks the characters adjacent to each
    occurrence against _is_boundary_blocker."""
    return re.compile(re.escape(term), re.IGNORECASE)


_TERM_PATTERNS = tuple((term, _term_pattern(term))
                       for term in LEXICON)


def _matching_terms(text: str) -> tuple:
    """The lexicon terms matching one string, in lexicon order.
    An occurrence counts only when neither adjacent character
    is a boundary blocker; occurrences are scanned one position
    at a time so a blocked occurrence never hides an overlapping
    or later unblocked one."""
    matched = []
    for term, pattern in _TERM_PATTERNS:
        pos = 0
        while True:
            match = pattern.search(text, pos)
            if match is None:
                break
            start, end = match.span()
            if ((start == 0
                    or not _is_boundary_blocker(text[start - 1]))
                    and (end == len(text)
                         or not _is_boundary_blocker(text[end]))):
                matched.append(term)
                break
            pos = start + 1
    return tuple(matched)


def _validated_state(state) -> tuple:
    """(tick, records, preferences, preference counts,
    relationship rows) after validating every section this
    report reads, before any counting. Shared by
    ``humor_report`` and ``validate_raw_payload`` so the two
    cannot disagree about what is malformed."""
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    # Non-finite / absurd-integer values anywhere in the tree,
    # even in a field this report does not read, are malformed
    # (agency pattern, with its commitment due_tick exemption).
    # This also bounds familiarity to writer range before
    # relationships.py's math.isfinite can overflow on a huge int.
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
    preferences = _require_map(state, "engine", "preferences")
    _require_map(state, "engine", "relationships")

    # Record shape (load-boundary aligned, resets.py) plus
    # learning.py's ids/ticks/stamp/links: a malformed record —
    # including a present-but-wrong-typed concepts field — fails
    # loud here, never as a TypeError from the counting below.
    # Sanitized: a wrong-typed first_person/concepts must not
    # quote record text into the error.
    def _records():
        # Non-string record keys refused first: resets.py sorts
        # the unknown-field set, and mixed-type keys would leak
        # TypeError past the sanitized wrapper (which converts
        # ValueError only) — critic round 1, 2026-12-31. Key
        # values withheld; the wrapper sanitizes regardless.
        for record in records:
            if isinstance(record, dict) and any(
                    not isinstance(key, str) for key in record):
                raise ValueError(
                    "malformed store: a record carries a "
                    "non-string field key")
        _validate_record_shapes(state)
        _validate_records(records, tick)

    _sanitized_validation("workspace/records", _records)
    # Preference writer shape (learning.py): authored/learned
    # counts and every field the comic-preference count reads.
    # Sanitized: its messages quote preference keys/targets.
    pref_counts = _sanitized_validation(
        "engine/preferences", _preference_counts,
        preferences, tick)
    # Relationships (relationships.py's reader): familiarity and
    # contact ticks. Non-string keys refused first so its
    # sorted() never leaks TypeError; sanitized because its
    # messages quote person names.
    _validate_relationship_keys(state)
    rels = _sanitized_validation(
        "engine/relationships", relationships_report, state)
    if rels["tick"] != tick:
        raise ValueError(
            "malformed store: relationships tick disagrees with "
            "the store tick")
    return tick, records, preferences, pref_counts, rels["rows"]


def humor_report(state: dict) -> dict:
    """The history-trace audit from one inspect() snapshot.

    Pure read: every section validates before the report dict is
    built, so a malformed store raises ValueError before any
    report line. Nothing is written; a fresh store reports
    defined empty state without minting anything.

    Undefined values are None, never quiet zeros: first/last
    marker tick and span when no marker record exists. Private
    text (concepts, preference keys/targets, relationship names,
    unknown sources, other generated_by stamps) is not carried
    in the dict.
    """
    tick, records, preferences, pref_counts, rel_rows = \
        _validated_state(state)

    # -- 1. Marker trace ---------------------------------------
    per_term = {term: 0 for term in LEXICON}
    by_source = {name: 0 for name in SOURCE_BUCKETS}
    by_generated_by = {name: 0 for name in CLASSES}
    marker_total = 0
    marker_window = 0
    marker_ticks = []
    for record in records:
        # Missing concepts is legacy writer state the loader
        # defaults to empty (resets.py validation above); a
        # present concepts was validated list/tuple-of-string.
        terms = set()
        for concept in record.get("concepts") or ():
            terms.update(_matching_terms(concept))
        if not terms:
            continue
        marker_total += 1
        for term in terms:
            per_term[term] += 1
        source = record["source"]
        by_source[source if source in KNOWN_SOURCES
                  else "other"] += 1
        by_generated_by[_classify(record.get("generated_by"))] += 1
        marker_ticks.append(record["tick"])
        if tick - WINDOW < record["tick"] <= tick:
            marker_window += 1
    if sum(by_source.values()) != marker_total \
            or sum(by_generated_by.values()) != marker_total:
        raise ValueError(
            "malformed store: marker breakdowns disagree with "
            "the marker total")
    total_records = len(records)
    if marker_total > 0:
        marker_classification = "trace-present"
        first_tick = min(marker_ticks)
        last_tick = max(marker_ticks)
        span = last_tick - first_tick
    else:
        # 0 of 0 (fresh) and 0 of >0 (measured absent) share the
        # classification; the empty flag and the printed line
        # keep the vacuous case named, never a measured zero
        # over a history.
        marker_classification = "trace-absent"
        first_tick = last_tick = span = None
    marker_channel = {
        "records_total": total_records,
        "marker_records": marker_total,
        "empty": total_records == 0,
        "per_term": per_term,
        "by_source": by_source,
        "by_generated_by": by_generated_by,
        "first_marker_tick": first_tick,
        "last_marker_tick": last_tick,
        "span_ticks": span,
        "window_ticks": WINDOW,
        "marker_records_last_window": marker_window,
        "classification": marker_classification,
    }

    # -- 2. Partner specificity --------------------------------
    familiarity_values = _canonical_distinct_values(
        row["familiarity"] for row in rel_rows)
    partner_count = len(rel_rows)
    partner_channel = {
        "count": partner_count,
        "distinct_familiarity_count": len(familiarity_values),
        "familiarity_values": familiarity_values,
        "classification": _differentiation_classify(
            partner_count, len(familiarity_values)),
    }

    # -- 3. Comic-preference state -----------------------------
    comic_learned = comic_authored = 0
    for key, pref in preferences.items():
        # Count only: the key/target strings are matched, never
        # carried or rendered. Validation above guarantees key
        # and target are strings with writer coherence.
        if _matching_terms(key) or _matching_terms(pref["target"]):
            if pref["learned"]:
                comic_learned += 1
            else:
                comic_authored += 1
    comic_total = comic_learned + comic_authored
    pref_total = pref_counts["learned"] + pref_counts["authored"]
    if comic_total > 0:
        preference_classification = "comic-preference-present"
    elif pref_total > 0:
        preference_classification = "no-comic-preference"
    else:
        preference_classification = "no-preferences"
    preference_channel = {
        "total": pref_total,
        "learned": pref_counts["learned"],
        "authored": pref_counts["authored"],
        "comic_matching": comic_total,
        "comic_learned": comic_learned,
        "comic_authored": comic_authored,
        "classification": preference_classification,
    }

    channels = {
        "marker_trace": marker_classification,
        "partner_specificity": partner_channel["classification"],
        "comic_preference": preference_classification,
    }
    return {
        "tick": tick,
        "lexicon": list(LEXICON),
        "marker_trace": marker_channel,
        "partner_specificity": partner_channel,
        "comic_preference": preference_channel,
        "summary": {
            "channel_count": len(channels),
            "channels": channels,
            "marker_by_classification": {
                name: int(marker_classification == name)
                for name in MARKER_CLASSIFICATIONS},
            "partner_by_classification": {
                name: int(partner_channel["classification"] == name)
                for name in PARTNER_CLASSIFICATIONS},
            "preference_by_classification": {
                name: int(preference_classification == name)
                for name in PREFERENCE_CLASSIFICATIONS},
        },
    }


def validate_raw_payload(payload) -> int:
    """Raise ValueError on any malformed humor input in the raw
    persisted payload; else return the validated tick.

    The CLI runs this on the mode=ro payload BEFORE constructing
    the subject (friction/vulnerability pattern): the engine
    loader silently rebuilds missing/falsy sections as empty and
    defaults missing fields, which would print measured numbers
    over corrupted state. The persisted payload is
    writer-produced, so its unread writer sections are required
    present with writer types first; running the full report
    here (discarded) then validates every section the CLI report
    will read. Engine needs/habits/narrative — which no humor
    channel reads and ``_validate_writer_sections`` does not
    cover — are additionally required present and shape-
    validated by their owning validators, mirroring
    vulnerability.py's ``_validated``; without this a missing
    or wrong-typed needs/habits/narrative section (or string-
    typed need levels) would be loader-defaulted under a full
    printed report (critic round 1, 2026-12-31). Sanitized:
    the owning validators quote offending values. Read-only;
    builds no output, mints nothing."""
    _validate_writer_sections(payload)
    needs = _require_map(payload, "engine", "needs")
    habits = _require_map(payload, "engine", "habits")
    narrative = _require_map(payload, "engine", "narrative")
    rep = humor_report(payload)
    tick = rep["tick"]
    _sanitized_validation("engine/needs", _validate_needs, needs)
    _sanitized_validation("engine/habits", _formed_habits,
                          habits, tick)
    _sanitized_validation("engine/narrative", _narrative_claims,
                          narrative, tick)
    return tick


def _gap_lines() -> list:
    """The always-printed gap lines."""
    return [
        "  gaps (unmeasured, not passed):",
        "    - prompted vs unprompted humor is not recorded — "
        "nothing in this store distinguishes humor that arrived "
        "unprompted from humor produced because the moment asked "
        "for it, so the marker trace cannot show spontaneity",
        "    - partner response is not recorded — laughter, "
        "callback, and misfire leave no row here, so a shared-"
        "amusement history cannot be checked against how any "
        "partner actually responded",
        "    - renderer-generated wordplay vs history-shaped "
        "humor is indistinguishable in this trace — a marker "
        "concept records that a humor-family word was stored, "
        "not whether history shaped it or the renderer supplied "
        "it in the moment",
        "    - paraphrase / renderer-substitution robustness is "
        "untested — nothing measures whether the trace survives "
        "rewording or a different renderer, so surface vocabulary "
        "is uncontrolled",
        "    - no longitudinal probe has been run — differing "
        "benign incidents followed by later recognition/reuse "
        "without restating the setup is the discriminating test, "
        "and it has not been run",
        "    - marker presence is lexicon bookkeeping, not "
        "amusement — a matched concept is a stored word, not "
        "evidence anything was funny to anyone",
        "    - no humor, amusement, or consciousness claim is "
        "made by this report; joke generation is not installed "
        "or rewarded, and wit, laughter, and comic quality are "
        "not criteria (V4 scope rule) — a thin trace is a "
        "finding, not a reason to manufacture one",
    ]


def _fmt_counts(counts: dict) -> str:
    """``name count`` pairs, comma-joined, in dict order. Every
    name rendered through here is a fixed lexicon term, known
    source, or class name from this module — never stored text —
    so no quoting/escaping surface exists."""
    return ", ".join(f"{name} {counts[name]}" for name in counts)


def format_humor_report(rep: dict) -> str:
    """The report as deterministic text: identical store ->
    byte-identical text. Only fixed lexicon terms, known sources,
    class names, and familiarity values render; private text
    never appears."""
    marker = rep["marker_trace"]
    partner = rep["partner_specificity"]
    pref = rep["comic_preference"]
    lines = [
        f"humor (tick {rep['tick']}) — read-only",
        "  scope (Article 33): the in-store history trace a "
        "claimed shared-amusement history would leave — humor-"
        "family marker concepts in records, whether partner-"
        "differentiated state exists for humor to be partner-"
        "specific through, and whether any stored preference is "
        "comic. This is a trace audit over existing state; it "
        "does not measure humor, amusement, or consciousness, "
        "and it installs no joke generation",
        f"  lexicon (fixed, {len(rep['lexicon'])} terms, "
        f"case-insensitive; a term counts only when neither "
        f"adjacent character is a Unicode word character other "
        f"than underscore, a mark (Mn/Me/Mc), or a format "
        f"character (Cf) other than soft hyphen (U+00AD) and "
        f"zero-width space (U+200B), which separate like hyphen "
        f"and space — so hyphen/underscore/colon/apostrophe "
        f"separate, letter/digit/mark/joiner adjacency blocks, "
        f"and counts are invariant under canonical "
        f"normalization NFC/NFD): "
        f"{', '.join(rep['lexicon'])}",
        "  classification (mechanical, from the printed "
        "numbers): marker trace-present = marker records > 0, "
        "trace-absent = 0 marker records (measured over > 0 "
        "records; a fresh store is named vacuous); partner "
        "identical-template = > 1 relationship, 1 distinct "
        "familiarity value, differentiated = > 1 distinct value, "
        "single = 1 relationship, none = 0; comic preference "
        "comic-preference-present = > 0 preferences matching "
        "the lexicon, no-comic-preference = 0 matching of > 0 "
        "preferences (measured), no-preferences = 0 preferences "
        "(named)",
        "  channels:",
    ]

    if marker["empty"]:
        lines.append(
            "    marker trace [trace-absent]: 0 marker records "
            "of 0 records — empty store, nothing minted; "
            "trace-absent holds vacuously over no history, not "
            "as a measured zero")
    elif marker["marker_records"] == 0:
        lines.append(
            f"    marker trace [trace-absent]: 0 marker records "
            f"of {marker['records_total']} records (measured); "
            f"first/last marker tick and span undefined-as-"
            f"absent, not zero ticks; 0 marker records in the "
            f"last {marker['window_ticks']} ticks vs 0 lifetime")
    else:
        lines.append(
            f"    marker trace [trace-present]: "
            f"{marker['marker_records']} marker records of "
            f"{marker['records_total']} records; first marker "
            f"tick {marker['first_marker_tick']}, last marker "
            f"tick {marker['last_marker_tick']}, span "
            f"{marker['span_ticks']} ticks; "
            f"{marker['marker_records_last_window']} marker "
            f"records in the last {marker['window_ticks']} ticks "
            f"vs {marker['marker_records']} lifetime")
    lines.append(
        f"      per-term marker records: "
        f"{_fmt_counts(marker['per_term'])}")
    lines.append(
        f"      marker records by source: "
        f"{_fmt_counts(marker['by_source'])}")
    lines.append(
        f"      marker records by generated_by class: "
        f"{_fmt_counts(marker['by_generated_by'])}")

    if partner["count"] == 0:
        lines.append(
            "    partner specificity [none]: 0 relationships; "
            "distinct familiarity values: 0 (none) — no partner-"
            "differentiated state exists for humor to be "
            "partner-specific through")
    else:
        values = ", ".join(repr(value) for value
                           in partner["familiarity_values"])
        lines.append(
            f"    partner specificity "
            f"[{partner['classification']}]: {partner['count']} "
            f"relationships; distinct familiarity values: "
            f"{partner['distinct_familiarity_count']} ({values}) "
            f"— partner-differentiated state "
            f"{'exists' if partner['classification'] == 'differentiated' else 'does not differentiate partners'}; "
            f"no relationship is claimed to be a humor partner")

    if pref["total"] == 0:
        lines.append(
            "    comic-preference state [no-preferences]: 0 "
            "preferences total (0 learned, 0 authored), named — "
            "no comic preference is stored because no preference "
            "is stored")
    else:
        lines.append(
            f"    comic-preference state "
            f"[{pref['classification']}]: {pref['comic_matching']} "
            f"of {pref['total']} preferences match the humor "
            f"lexicon by key/tag ({pref['comic_learned']} learned, "
            f"{pref['comic_authored']} authored); preferences "
            f"total {pref['learned']} learned, "
            f"{pref['authored']} authored; count only, "
            f"preference keys/targets never shown")

    summary = rep["summary"]
    channels = summary["channels"]
    lines.append(
        f"  summary: {summary['channel_count']} channels — "
        f"marker trace {channels['marker_trace']}, partner "
        f"specificity {channels['partner_specificity']}, comic "
        f"preference {channels['comic_preference']}; counts by "
        f"class: marker "
        f"{_fmt_counts(summary['marker_by_classification'])}; "
        f"partner "
        f"{_fmt_counts(summary['partner_by_classification'])}; "
        f"preference "
        f"{_fmt_counts(summary['preference_by_classification'])}; "
        f"counts of classifications only, explicitly not a "
        f"humor score")
    lines.extend(_gap_lines())
    return "\n".join(lines) + "\n"
