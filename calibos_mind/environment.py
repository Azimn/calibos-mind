"""Environment report — the Article 20 (Environmental coupling)
signals, in one read-only command.

V4 Article 20 asks whether interaction histories change how a
system uses its surroundings: familiar places without learned
significance and identical behaviour across materially different
settings are the symptoms, and coupling is unsupported when the
world supplies descriptive content but leaves no relevant
operational trace. Functional familiarity need not involve
attachment or territoriality. The Dec 18 review found descriptive
place/object content abundant in record text and learned tag
preferences present, but no operational environmental trace:
location never set, present_others empty, one of six sensorium
channels varied (novelty, decayed), light/social_presence unwired
in ``_apply_sensorium``, no wrapper path sending sensorium/
location event metadata, conduct selection taking needs/
pressures/habits only, and no place/affordance field or
navigation/object-use outcome in the record schema. ``mind
sensorium`` (Dec 9) reports channels/location but does not
separate descriptive content from operational trace. This module
builds only the instrument — a read-only report making that
separation auditable — and installs no territoriality,
attachment, staged location, or synthetic sensorium event. A
count here is bookkeeping, never evidence of felt familiarity,
and the report says so.

Sections, all derived from existing state, no new state owned:

1. Setting state: location (``unknown`` is "never set", never a
   quiet zero), present_others count + names (quoted, one-line
   escaped), and the sensorium summary — varied count of six,
   per-channel value/default/frozen-or-varied-or-undefined/
   unwired verdict and per-tick need deltas exactly as
   sensorium.py computes them. The channel computation is
   sensorium.py's ``sensorium_report`` itself, reused, not a
   parallel formula, so the two reports cannot disagree on the
   same store.
2. Operational trace: which needs currently receive a non-zero
   sensorium per-tick delta, summed per need across channels
   (comfort receives from noise + clutter), the novelty decay
   note, and an explicit verdict separating a frozen-default
   constant offset (no wired channel varied, or only novelty
   differing in the decay direction) from a varied wired channel
   actually moving needs — actually meaning its own per-tick
   contribution is non-zero, so a varied channel at a neutral
   value or with zero sensitivity is reported as contributing
   zero, never as moving needs. A constant offset is never
   presented as adaptation or coupling; a varied channel is a
   present-tense trace, not by itself learned coupling.
3. Descriptive-vs-operational separation: records total and by
   source (thought/memory/perception/temporal/interoception/
   social, plus other-as-stored listed verbatim; counts sum to
   the total; the perception count stated plainly), learned vs
   authored preference counts (learning.py's whole-writer-shape
   validator), and association count + maximum strength
   (undefined when none, never a quiet zero). Descriptive
   place/object content in record text is NOT counted here and
   is not coupling; no lexicon counting of private text.
4. Explicit gap lines: no place/affordance field in the record
   schema; conduct selection takes needs/pressures/habits only
   (code-audit statement, labelled as such, not a measured
   count); no navigation/object-use outcome recorded; setting
   variation is never recorded, so identical-across-settings is
   untested; the wrapper path now sends sensorium/location/
   present_others setting (mind note, Dec 19 2026), so that gap
   is closed as a sending path, not as learned coupling. No
   attachment/territoriality/
   familiarity claim.

Fail-loud discipline (regression genome: silent defaults, silent
zero on missing sections): a missing ``workspace``/``records``,
``engine`` (or its ``tick`` / ``sensorium`` / ``location`` /
``present_others`` / ``preferences`` / ``associations``) section
raises ValueError before any report line — the writers always
write them, so absence is corruption, never a quiet zero.
Validation reuses the established instruments rather than
duplicating loosely: records through learning.py's validator,
preferences through learning.py's preference validator, channels
through sensorium.py's report, and the non-finite/absurd-integer
tree check is agency.py's (with its writer-domain due_tick
exemption). Writer-impossible values reject: channel values
outside the clamped [0, 1] writer domain, bool-as-number
channel/association values, non-string location/present_others
entries, association strengths outside the clamped [0, 1]
domain, duplicate association pairs. Sensorium keys beyond the
six known channels are writer-possible (event metadata may set
any key, clamped) and are counted and named, never silently
dropped; a known channel missing from the store sensorium is
"undefined" (sensorium.py discipline), and any need it would
move reports an undefined delta, never a partial sum. String
fields carrying line boundaries are not rejected: the report
dict keeps values verbatim and the text layer escapes them
injectively (learning.py ``_one_line``, the decisions.py
discipline broadened to escape the quote the quoted framing
needs), so one item stays one line.

It owns no sidecar and no state of its own, so the regression
genome's atomic-save-shadow rule is satisfied vacuously — there
is no ``.tmp`` file because there is no write at all. Determinism:
identical store -> byte-identical text (keys sorted where the
state is a map, floats in fixed form, no clock).
"""
from __future__ import annotations

from .agency import _reject_non_finite_tree
from .learning import (
    _is_int,
    _is_number,
    _one_line,
    _preference_counts,
    _require_map,
    _safe_repr,
    _validate_records,
)
from .sensorium import CHANNELS, UNWIRED, sensorium_report

# Record sources named in report order. The writer's full source
# set also includes imagination and action_consequence; those —
# and any other stored string — count under other-as-stored,
# listed verbatim, so the buckets sum to the total by
# construction and nothing is silently absorbed.
KNOWN_SOURCES = (
    "thought", "memory", "perception", "temporal",
    "interoception", "social",
)

# Needs the sensorium wiring can move, in engine order
# (_apply_sensorium: comfort, focus, warmth, curiosity).
WIRED_NEEDS = ("comfort", "focus", "warmth", "curiosity")

# Which channels feed each wired need (sensorium.py wiring).
_NEED_CHANNELS = {
    "comfort": ("noise", "clutter"),
    "focus": ("noise",),
    "warmth": ("temperature",),
    "curiosity": ("novelty",),
}


def _validate_tick(engine: dict) -> int:
    tick = engine.get("tick")
    if not _is_int(tick) or tick < 0 or tick.bit_length() > 63:
        raise ValueError(
            f"malformed store: engine/tick must be a "
            f"non-negative integer tick in writer range, got "
            f"{_safe_repr(tick)}")
    return tick


def _validate_setting(engine: dict) -> tuple[str, list]:
    """Location + present_others, whole writer shape.

    Location is always written (default ``unknown``); a missing
    or non-string location is corruption, never a quiet
    "never set". present_others is always written as a list of
    person strings; a missing section or non-string entry is
    corruption, never a quiet empty room."""
    if "location" not in engine:
        raise ValueError(
            "malformed store: missing engine/location section — "
            "the engine always writes it, so a missing section "
            "is corruption, not a never-set location")
    location = engine["location"]
    if not isinstance(location, str):
        raise ValueError(
            f"malformed store: engine/location is not a string "
            f"(got {_safe_repr(location)})")
    if "present_others" not in engine:
        raise ValueError(
            "malformed store: missing engine/present_others "
            "section — the engine always writes it, so a missing "
            "section is corruption, not an empty room")
    present = engine["present_others"]
    if not isinstance(present, list):
        raise ValueError(
            f"malformed store: engine/present_others is not a "
            f"list (got {type(present).__name__})")
    for entry in present:
        if not isinstance(entry, str):
            raise ValueError(
                f"malformed store: engine/present_others entry "
                f"{_safe_repr(entry)} is not a string")
    return location, list(present)


def _validate_sensorium_keys(sensorium: dict) -> list:
    """Channel values over the writer domain, plus extra keys.

    Every stored channel value is clamped to [0, 1] by the
    writer (``_apply_environment_metadata`` clamps on set,
    novelty decay clamps), so a value outside [0, 1] — or a
    bool/non-finite/non-number — is writer-impossible. Keys
    beyond the six known channels are writer-possible (metadata
    may set any key) and are returned sorted so the report can
    count and name them instead of dropping them silently. A
    known channel absent from the map is sensorium.py's
    "undefined", handled by sensorium_report, not here."""
    extra = []
    for key, value in sensorium.items():
        # An empty-string key is writer-possible: event metadata
        # stores sensorium[str(key)] clamped, "" included, so it
        # is counted/named as an extra channel, never rejected.
        if not isinstance(key, str):
            raise ValueError(
                f"malformed store: sensorium key "
                f"{_safe_repr(key)} is not a string")
        if not _is_number(value) or not (0.0 <= float(value) <= 1.0):
            raise ValueError(
                f"malformed store: sensorium channel {key!r} "
                f"value {_safe_repr(value)} is not a finite "
                f"number in [0, 1] — the writer clamps channel "
                f"values")
        if key not in CHANNELS:
            extra.append(key)
    return sorted(extra)


def _validate_sensitivities(sensitivities) -> None:
    """The cartridge sensitivity map shape. sensorium.py reads
    wired-channel values and rejects non-numbers there; the map
    itself being a non-map (a list would answer ``in``) or
    carrying non-string keys is malformed here, before any
    line."""
    if sensitivities is None:
        return
    if not isinstance(sensitivities, dict):
        raise ValueError(
            f"malformed sensitivities: not an object "
            f"(got {type(sensitivities).__name__})")
    for key, value in sensitivities.items():
        if not isinstance(key, str):
            raise ValueError(
                f"malformed sensitivities: key {_safe_repr(key)} "
                f"is not a string")
        if not _is_number(value):
            raise ValueError(
                f"malformed sensitivities: sensitivity for "
                f"{key!r} is not a finite number "
                f"(got {_safe_repr(value)})")


def _records_by_source(records: list) -> dict:
    """Record counts by source, summing to the total.

    The counted field itself is validated: a record source is
    always a non-empty string the writer stamped, so a missing,
    non-string, or empty source is malformed, never an
    other-as-stored bucket. Any other stored string — including
    the writer's imagination/action_consequence — counts under
    other-as-stored, listed verbatim."""
    by_source = {name: 0 for name in KNOWN_SOURCES}
    other_values: dict[str, int] = {}
    for record in records:
        source = record.get("source")
        if not isinstance(source, str) or not source:
            raise ValueError(
                f"malformed store: record {record['id']!r} has "
                f"no non-empty string 'source' "
                f"(got {_safe_repr(source)})")
        if source in by_source:
            by_source[source] += 1
        else:
            other_values[source] = other_values.get(source, 0) + 1
    by_source["other"] = sum(other_values.values())
    return {
        "total": len(records),
        "by_source": by_source,
        "other_values": {key: other_values[key]
                         for key in sorted(other_values)},
    }


def _associations(associations, tick: int) -> dict:
    """Association count + maximum strength, whole writer shape.

    The writer mints ``Association(left, right, 0.25, tick)``
    for distinct tag pairs, strengthens clamped to [0, 1],
    decays clamped, and never holds the same unordered pair
    twice — so a missing/extra field, equal endpoints, a
    strength outside [0, 1] (bool included), a last_used_tick
    outside [0, tick], or a duplicate pair is writer-impossible.
    An empty-string endpoint is writer-possible (an empty event
    tag mints ``Association("", tag, ...)``) and is counted, not
    rejected; only equal endpoints ("" / "" included) reject.
    Maximum strength is None when there are none: undefined,
    never a quiet zero."""
    if not isinstance(associations, list):
        raise ValueError(
            f"malformed store: engine/associations is not a "
            f"list (got {type(associations).__name__})")
    seen_pairs = set()
    max_strength = None
    for entry in associations:
        if not isinstance(entry, dict):
            raise ValueError(
                f"malformed store: association "
                f"{_safe_repr(entry)} is not an object")
        if set(entry) != {"left", "right", "strength",
                          "last_used_tick"}:
            raise ValueError(
                f"malformed store: association "
                f"{_safe_repr(entry)} does not carry exactly the "
                f"writer fields left/right/strength/"
                f"last_used_tick")
        left, right = entry["left"], entry["right"]
        if (not isinstance(left, str)
                or not isinstance(right, str)
                or left == right):
            raise ValueError(
                f"malformed store: association endpoints "
                f"{_safe_repr(left)}/{_safe_repr(right)} are not "
                f"two distinct strings")
        pair = frozenset((left, right))
        if pair in seen_pairs:
            raise ValueError(
                f"malformed store: duplicate association pair "
                f"{_safe_repr(left)}/{_safe_repr(right)} — the "
                f"writer strengthens the existing pair instead")
        seen_pairs.add(pair)
        strength = entry["strength"]
        if (not _is_number(strength)
                or not (0.0 <= float(strength) <= 1.0)):
            raise ValueError(
                f"malformed store: association "
                f"{_safe_repr(left)}/{_safe_repr(right)} strength "
                f"{_safe_repr(strength)} is not a finite number "
                f"in [0, 1] — the writer clamps strength")
        last_used = entry["last_used_tick"]
        if not _is_int(last_used) or not (0 <= last_used <= tick):
            raise ValueError(
                f"malformed store: association "
                f"{_safe_repr(left)}/{_safe_repr(right)} "
                f"last_used_tick {_safe_repr(last_used)} is not "
                f"an integer in [0, {tick}]")
        strength = float(strength)
        if max_strength is None or strength > max_strength:
            max_strength = strength
    return {"count": len(associations),
            "max_strength": max_strength}


def _operational_trace(channels: dict) -> dict:
    """Per-need summed sensorium deltas + the trace verdict.

    Deltas come from sensorium.py's per-channel wiring (the
    engine formula), summed per need across contributing
    channels. A need whose contributing channel is undefined
    reports delta None — undefined, never a partial sum. The
    verdict separates the frozen-default constant offset from a
    varied wired channel actually moving needs — "actually"
    means its own per-tick need contribution is non-zero: a
    varied channel at a neutral value (temperature 0.5) or with
    zero sensitivity contributes exactly 0 and is never described
    as moving needs, whatever frozen channels contribute.
    Novelty differing only below its default is the decay
    direction (novelty decays x0.97/tick), stated as such
    without claiming provenance the store cannot show; a decayed
    novelty is not by itself the moving-needs verdict either."""
    need_deltas = {}
    for need in WIRED_NEEDS:
        contributors = []
        undefined = False
        total = 0.0
        for channel in _NEED_CHANNELS[need]:
            entry = channels[channel]
            if entry["wiring"] is None:
                undefined = True
                contributors.append({
                    "channel": channel,
                    "delta_per_tick": None,
                    "verdict": entry["verdict"],
                })
                continue
            delta = next(w["delta_per_tick"]
                         for w in entry["wiring"]
                         if w["need"] == need)
            total += delta
            contributors.append({
                "channel": channel,
                "delta_per_tick": delta,
                "verdict": entry["verdict"],
            })
        need_deltas[need] = {
            "delta_per_tick": None if undefined else total,
            "contributors": contributors,
        }
    varied_wired = [c for c in CHANNELS if c not in UNWIRED
                    and channels[c]["verdict"] == "varied"]
    varied_unwired = [c for c in UNWIRED
                      if channels[c]["verdict"] == "varied"]
    undefined_channels = [c for c in CHANNELS
                          if channels[c]["verdict"] == "undefined"]
    # Actual movement is per-channel: a varied wired channel
    # moves needs only when its own wiring contribution is
    # non-zero (temperature at the 0.5 neutral point, or any
    # channel with zero sensitivity, contributes exactly 0).
    moving_varied = [
        c for c in varied_wired
        if any(w["delta_per_tick"] != 0.0
               for w in channels[c]["wiring"])]
    zero_delta_varied = [c for c in varied_wired
                         if c not in moving_varied]
    novelty = channels["novelty"]
    novelty_decayed = ("novelty" in varied_wired
                       and novelty["value"] < novelty["default"])
    # A decayed novelty's tiny curiosity delta is the decay
    # direction, not the moving-needs verdict; only a moving
    # varied channel other than decayed novelty earns it.
    moving_beyond_decay = [
        c for c in moving_varied
        if not (c == "novelty" and novelty_decayed)]
    if any(c not in UNWIRED for c in undefined_channels):
        verdict = "undefined"
    elif not varied_wired:
        verdict = "frozen-constant"
    elif (varied_wired == ["novelty"] and novelty_decayed):
        verdict = "novelty-decay-only"
    elif moving_beyond_decay:
        verdict = "varied-wired"
    elif novelty_decayed:
        verdict = "novelty-decay-plus-zero-delta"
    else:
        verdict = "varied-wired-zero-delta"
    return {
        "need_deltas": need_deltas,
        "nonzero_needs": [need for need in WIRED_NEEDS
                          if need_deltas[need]["delta_per_tick"]],
        "varied_wired": varied_wired,
        "varied_unwired": varied_unwired,
        "moving_varied_wired": moving_beyond_decay,
        "zero_delta_varied_wired": zero_delta_varied,
        "novelty_decayed": novelty_decayed,
        "undefined_channels": undefined_channels,
        "verdict": verdict,
    }


# Raw payload sections this report reads, as key paths. The CLI
# pre-validates these on the stored payload BEFORE constructing
# the subject: the engine loader silently defaults a missing
# location/present_others/sensorium/preferences/associations
# section (unknown / [] / {} / [] / {}) and rebuilds a missing
# or falsy workspace/records section as empty, so validating
# only the inspect() snapshot would print a full measured-zero
# report over a corrupted store — the quiet zero the spec
# forbids. Empty leaf maps/lists are writer shape and pass; a
# missing, falsy, or wrong-typed section does not.
_RAW_PAYLOAD_MAPS = (
    ("workspace",),
    ("engine",),
    ("engine", "sensorium"),
    ("engine", "preferences"),
)


def validate_raw_payload(payload) -> None:
    """Raise ValueError unless every raw payload section the
    report reads is present with its writer type, engine/tick
    is a writer-range tick, and every preference entry carries
    its whole writer shape (the loader defaults a missing
    ``learned``/``updated_tick`` silently). Pure check over the
    parsed payload
    dict; reading the payload (read-only) is the caller's job,
    and I/O-class failures there stay unmasked."""
    if not isinstance(payload, dict):
        raise ValueError(
            f"malformed store: payload is not an object "
            f"(got {type(payload).__name__})")
    _reject_non_finite_tree(payload, "store")
    for keys in _RAW_PAYLOAD_MAPS:
        _require_map(payload, *keys)
    records = payload["workspace"].get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    engine = payload["engine"]
    tick = _validate_tick(engine)
    _validate_setting(engine)
    # Whole writer shape for preferences, before _subject():
    # Preference(**entry) silently defaults a missing `learned`
    # to False and a missing `updated_tick` to 0, so validating
    # only the inspect() snapshot would count a corrupted entry
    # as authored / tick-0. _preference_counts requires every
    # writer field (key/target/valence/confidence/learned/
    # updated_tick) with writer domains and key coherence; the
    # remaining fields are loader-required, but checking them
    # here too keeps the rejection pre-construction and uniform.
    _preference_counts(engine["preferences"], tick)
    associations = engine.get("associations")
    if not isinstance(associations, list):
        raise ValueError(
            f"malformed store: engine/associations is not a "
            f"list (got {type(associations).__name__}) — the "
            f"writer always writes it, so a missing section is "
            f"corruption, not zero associations")


def environment_report(state: dict, sensitivities=None) -> dict:
    """The environment report from one inspect() snapshot plus
    the cartridge's ``sensory_sensitivity`` dict (or None: every
    wired channel reads the engine's 0.5 fallback, reported as
    such by sensorium.py).

    Pure read: builds the whole report dict before anything is
    printed, so a malformed store raises ValueError before any
    partial report. Nothing is written: calling this twice
    returns equal dicts, and a fresh store reports defined
    empty state (location never set, present_others 0, channels
    at defaults, counts defined) without minting anything.

    Undefined values are None, never a quiet zero:
    ``associations.max_strength`` with no associations, and a
    wired need's ``delta_per_tick`` when a contributing channel
    is undefined.
    """
    if not isinstance(state, dict):
        raise ValueError(
            f"malformed store: state is not an object "
            f"(got {type(state).__name__})")
    _reject_non_finite_tree(state, "store")
    engine = _require_map(state, "engine")
    tick = _validate_tick(engine)
    workspace = _require_map(state, "workspace")
    records = workspace.get("records")
    if not isinstance(records, list):
        raise ValueError(
            f"malformed store: workspace/records is not a list "
            f"(got {type(records).__name__}) — the writer always "
            f"writes it, so a missing section is corruption, not "
            f"an empty store")
    sensorium = _require_map(state, "engine", "sensorium")
    preferences = _require_map(state, "engine", "preferences")
    if "associations" not in engine:
        raise ValueError(
            "malformed store: missing engine/associations "
            "section — the engine always writes it, so a "
            "missing section is corruption, not zero "
            "associations")
    _location, present = _validate_setting(engine)
    extra_channels = _validate_sensorium_keys(sensorium)
    _validate_sensitivities(sensitivities)
    _validate_records(records, tick)

    # The channel computation is sensorium.py's own report on
    # the same snapshot — reused, so channel values, verdicts,
    # and per-tick deltas cannot disagree with `mind sensorium`.
    sensorium_rep = sensorium_report(state, sensitivities)
    channels = sensorium_rep["channels"]

    return {
        "tick": tick,
        "location": sensorium_rep["location"],
        "present_others": {
            "count": len(present),
            "names": present,
        },
        "sensorium": {
            "n_varied": sensorium_rep["n_varied"],
            "any_varied": sensorium_rep["any_varied"],
            "channels": channels,
            "extra_channels": extra_channels,
        },
        "operational_trace": _operational_trace(channels),
        "records": _records_by_source(records),
        "preferences": _preference_counts(preferences, tick),
        "associations": _associations(engine["associations"], tick),
    }


def _fmt(value: float) -> str:
    """Compact deterministic number, sensorium.py's form: 6
    significant digits, so a decayed novelty (~1e-23) never
    prints as a misleading 0.0000."""
    return f"{value:.6g}"


def _fmt_counts(counts: dict) -> str:
    """``"name" count`` pairs, comma-joined, quoted so the list
    framing stays injective for arbitrary stored names
    (agency.py discipline; _one_line escapes embedded quotes)."""
    return ", ".join(f'"{_one_line(name)}" {counts[name]}'
                     for name in counts)


def _fmt_names(names: list) -> str:
    """Quoted one-line-escaped names, comma-joined — injective
    framing for arbitrary present_others entries."""
    return ", ".join(f'"{_one_line(name)}"' for name in names)


def format_environment_report(rep: dict) -> str:
    """The report as deterministic text: identical store ->
    byte-identical text. Stored strings (location,
    present_others names, other sources, extra channels) are
    escaped so an embedded newline cannot break the line.
    Descriptive content is never presented as coupling, a
    frozen-default constant is never presented as adaptation,
    and code-audit gap statements are labelled as such."""
    lines = [f"environment (tick {rep['tick']}) — read-only"]
    lines.append(
        "  scope (Article 20): whether interaction histories "
        "change how surroundings are used — descriptive content "
        "without an operational trace is not coupling; "
        "functional familiarity need not involve attachment or "
        "territoriality")
    location = rep["location"]
    if location["verdict"] == "set":
        lines.append(
            f'  location: "{_one_line(location["value"])}" (set)')
    else:
        lines.append(
            "  location: unknown — never set (not a measured "
            "setting)")
    present = rep["present_others"]
    if present["count"]:
        lines.append(
            f"  present_others: {present['count']} present: "
            f"{_fmt_names(present['names'])}")
    else:
        lines.append(
            "  present_others: 0 present (empty as stored; a "
            "measured alone and a never-set list look the same "
            "in state, the presence-check record is in the "
            "stream)")
    sensorium = rep["sensorium"]
    channels = sensorium["channels"]
    undefined = [c for c in CHANNELS
                 if channels[c]["verdict"] == "undefined"]
    if sensorium["any_varied"]:
        varied = [c for c in CHANNELS
                  if channels[c]["verdict"] == "varied"]
        headline = (
            f"  sensorium: {sensorium['n_varied']} of "
            f"{len(CHANNELS)} channels varied "
            f"({', '.join(varied)})")
        if undefined:
            headline += (
                f"; {len(undefined)} undefined "
                f"({', '.join(undefined)})")
        lines.append(headline)
    elif undefined:
        # Undefined is not frozen: never headline a missing
        # channel as "all frozen at default".
        lines.append(
            f"  sensorium: 0 of {len(CHANNELS)} channels varied; "
            f"{len(undefined)} undefined "
            f"({', '.join(undefined)}), the rest frozen at "
            f"default")
    else:
        lines.append(
            f"  sensorium: 0 of {len(CHANNELS)} channels varied "
            f"— all frozen at default")
    for channel in CHANNELS:
        entry = channels[channel]
        if entry["value"] is None:
            lines.append(
                f"    {channel}: undefined — {entry['note']} "
                f"(default {_fmt(entry['default'])})")
            continue
        sens = ""
        if entry["sensitivity"] is not None:
            sens = f", sensitivity {_fmt(entry['sensitivity'])}"
            if entry["sensitivity_source"] == "engine default":
                sens += " (engine default)"
        if entry["verdict"] == "frozen":
            verdict = "frozen at default (never varied in vivo)"
        else:
            verdict = (f"varied "
                       f"({entry['delta_from_default']:+.6g})")
        if entry["wiring"] is None:
            wiring = f"unwired — {entry['note']}"
        else:
            wiring = ", ".join(
                f"{w['need']} {w['delta_per_tick']:+.6g}/tick"
                for w in entry["wiring"])
            if entry["note"]:
                wiring += f"; {entry['note']}"
        lines.append(
            f"    {channel}: {_fmt(entry['value'])} "
            f"(default {_fmt(entry['default'])}{sens}) — "
            f"{verdict}; {wiring}")
    if sensorium["extra_channels"]:
        lines.append(
            f"    sensorium keys beyond the six known "
            f"channels: {len(sensorium['extra_channels'])} "
            f"({_fmt_names(sensorium['extra_channels'])}) — "
            f"stored, no wiring known")
    trace = rep["operational_trace"]
    lines.append("  operational trace (sensorium -> needs):")
    for need in WIRED_NEEDS:
        row = trace["need_deltas"][need]
        parts = ", ".join(
            f"{c['channel']} "
            + ("undefined" if c["delta_per_tick"] is None
               else f"{c['delta_per_tick']:+.6g}")
            for c in row["contributors"])
        if row["delta_per_tick"] is None:
            lines.append(
                f"    {need}: delta undefined — a contributing "
                f"channel is undefined ({parts})")
        else:
            lines.append(
                f"    {need}: {row['delta_per_tick']:+.6g}/tick "
                f"({parts})")
    nonzero = trace["nonzero_needs"]
    lines.append(
        "    needs receiving a non-zero sensorium delta: "
        + (", ".join(nonzero) if nonzero else "none"))
    lines.append(
        "    novelty decays x0.97 per tick (state change, not "
        "a need delta)")
    if trace["verdict"] == "frozen-constant":
        lines.append(
            "    verdict: every wired delta above is the "
            "frozen-default constant — no wired channel has "
            "varied; a constant offset is not adaptation or "
            "coupling")
    elif trace["verdict"] == "novelty-decay-only":
        lines.append(
            "    verdict: no wired channel has varied except "
            "novelty, differing from default only in the decay "
            "direction; the other wired deltas are "
            "frozen-default constants — a constant offset is "
            "not adaptation or coupling")
    elif trace["verdict"] == "varied-wired":
        # Name only the varied channels whose own contribution
        # is non-zero; a varied zero-delta channel (neutral
        # value / zero sensitivity) is called out separately,
        # never folded into the moving claim.
        verdict_line = (
            "    verdict: varied wired channel(s) "
            f"{', '.join(trace['moving_varied_wired'])} "
            "currently move needs (non-zero deltas above) — a "
            "present-tense operational trace, not by itself "
            "learned coupling or adaptation")
        if trace["zero_delta_varied_wired"]:
            verdict_line += (
                "; varied wired channel(s) "
                f"{', '.join(trace['zero_delta_varied_wired'])} "
                "contribute a zero per-tick delta and do not "
                "move needs")
        if trace["novelty_decayed"]:
            verdict_line += (
                "; novelty differs from default only in the "
                "decay direction")
        lines.append(verdict_line)
    elif trace["verdict"] == "varied-wired-zero-delta":
        tail = ("any non-zero delta above comes from frozen "
                "channels — a constant offset is not adaptation "
                "or coupling" if nonzero else
                "no need receives a sensorium delta at all")
        lines.append(
            "    verdict: varied wired channel(s) "
            f"{', '.join(trace['zero_delta_varied_wired'])} "
            "contribute a zero per-tick need delta (neutral "
            "value or zero sensitivity, as shown above) and do "
            f"not move needs; {tail}")
    elif trace["verdict"] == "novelty-decay-plus-zero-delta":
        lines.append(
            "    verdict: novelty differs from default only in "
            "the decay direction and no other varied wired "
            "channel moves needs; varied wired channel(s) "
            f"{', '.join(trace['zero_delta_varied_wired'])} "
            "contribute a zero per-tick need delta and do not "
            "move needs, and the other wired deltas are "
            "frozen-default constants — a constant offset is "
            "not adaptation or coupling")
    else:
        lines.append(
            "    verdict: undefined — wired channel(s) "
            f"{', '.join(c for c in trace['undefined_channels'] if c not in UNWIRED)} "
            "missing from the store sensorium, so the trace "
            "cannot be verdicted")
    if trace["varied_unwired"]:
        lines.append(
            "    varied unwired channel(s) "
            f"{', '.join(trace['varied_unwired'])} move no "
            "needs — no per-tick need wiring in "
            "_apply_sensorium")
    records = rep["records"]
    lines.append(
        f"  records by source: {records['total']} total: "
        f"{_fmt_counts(records['by_source'])}")
    if records["other_values"]:
        lines.append(
            f"    other sources as stored: "
            f"{_fmt_counts(records['other_values'])}")
    lines.append(
        f"    perception records: "
        f"{records['by_source']['perception']} (plain count)")
    prefs = rep["preferences"]
    lines.append(
        f"  preferences: {prefs['learned']} learned, "
        f"{prefs['authored']} authored")
    assoc = rep["associations"]
    if assoc["count"]:
        lines.append(
            f"  associations: {assoc['count']} total, max "
            f"strength {_fmt(assoc['max_strength'])}")
    else:
        lines.append(
            "  associations: 0 total, max strength undefined "
            "— no associations (not a measured familiarity)")
    lines.append(
        "  descriptive-vs-operational: descriptive place/object "
        "content in record text is NOT counted here and is not "
        "coupling; no lexicon counting of private text")
    lines.append(
        "  gaps: no place/affordance field in the record "
        "schema; conduct selection takes needs/pressures/habits "
        "only, no location/sensorium/affordance input "
        "(code-audit statement, not a measured count); no "
        "navigation/object-use outcome recorded; setting "
        "variation is never recorded, so "
        "identical-across-settings is untested; wrapper path "
        "sends sensorium/location/present_others setting "
        "(mind note, Dec 19 2026; code-audit statement)")
    lines.append(
        "  note: these counts are bookkeeping over existing "
        "state, not evidence of felt familiarity; no "
        "attachment/territoriality/familiarity claim is made")
    return "\n".join(lines) + "\n"
