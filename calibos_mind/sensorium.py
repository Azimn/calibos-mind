"""Sensorium report — the Article 11 (Embodiment) state, in one
read-only command.

Spec: research/spec-sensorium-report-2026-12-09.md

The engine's `_apply_sensorium` IS wired (code-live), but every
channel sits at its frozen default in vivo and location reads
`unknown`, because no event in vivo ever carries sensorium metadata.
The coupling is unexercised, and no instrument reported sensorium
state or its wiring, so the gap was invisible in routine operation.
This module is the instrument that makes it visible. It measures;
it does not install fake embodiment (no synthetic sensorium events,
no staged location).

What it reports, per channel (light, noise, temperature, novelty,
social_presence, clutter) plus location:

- the live value, against its DEFAULT_SENSORIUM default: equal to
  the default is "frozen at default (never varied in vivo)",
  differing is "varied" with the delta (live - default);
- the per-tick need deltas at the live value, computed from the
  engine's own `_apply_sensorium` formula
  (digital_subject/engine.py) and the cartridge's
  `sensory_sensitivity`;
- location: set only from event metadata
  (`_apply_environment_metadata`), never from the tick loop; `unknown`
  is reported "never set".

The engine formula, per channel (the spec's shorthand
"noise + clutter -> comfort -(noise + clutter) * 0.002" elides the
sensitivity scaling the engine applies first — the engine governs,
and the per-channel split below sums to the engine's combined
comfort delta exactly):

- noise: comfort -(noise * sens[noise]) * 0.002,
  focus -(noise * sens[noise]) * 0.002
- clutter: comfort -(clutter * sens[clutter]) * 0.002
- temperature: warmth (temperature - 0.5) * sens[temperature] * 0.004
- novelty: curiosity novelty * sens[novelty] * 0.002
  (novelty itself decays x0.97 per tick — a state change in
  `_apply_sensorium`, not a need delta; reported as a note)
- light, social_presence: no per-tick need wiring in
  `_apply_sensorium` — reported as unwired, never as a zero delta.

Sensitivity defaults mirror the engine's own `.get(key, 0.5)`:
a cartridge key absent from `sensory_sensitivity` reads 0.5, and
the report says so ("engine default") rather than silently
assuming the cartridge set it.

Design rules (mirroring access.py / mood.py / gains.py):

- Pure read: `sensorium_report(state, sensitivities)` builds the
  whole dict from one `inspect()` snapshot plus the cartridge
  sensitivities, and `format_sensorium_report` renders it
  deterministically. The report dict is built in full before
  anything is printed, so a malformed store raises before any
  partial report.
- This command owns no state: no sidecar, no file, no store write
  beyond what CLI construction itself does (regression genome:
  CLI construction is never mtime-silent — scope no-write
  assertions to payload-content equality, never file md5/mtime).
- Silent defaults: a channel missing from the store sensorium is
  reported "undefined", never a quiet zero; a missing
  workspace/records section is malformed and raises ValueError,
  never a quiet zero (the engine always writes
  workspace.records); a missing engine/sensorium section likewise
  raises; a non-numeric channel value raises. Only a genuinely
  empty records list may report zero records. Location `unknown`
  is "never set".
- Determinism: identical inputs give byte-identical text. No
  clock, no RNG.
- Engine + cartridge byte-identical (no engine or cartridge
  change). Every delta is derived from the engine's formula and
  the cartridge sensitivities — never reimplemented from a
  paraphrase.
"""
from __future__ import annotations

import math

from digital_subject.models import DEFAULT_SENSORIUM

# The six sensorium channels, in DEFAULT_SENSORIUM order.
CHANNELS = ("light", "noise", "temperature", "novelty",
            "social_presence", "clutter")

# The engine's location default: set only from event metadata, so
# this value means "never set".
LOCATION_UNKNOWN = "unknown"

# The engine's fallback when a cartridge sensitivity key is absent
# (`sensitivity.get(key, 0.5)` in `_apply_sensorium`).
ENGINE_SENSITIVITY_DEFAULT = 0.5

# Channels with no per-tick need wiring in `_apply_sensorium`.
UNWIRED = ("light", "social_presence")

# Novelty's per-tick state decay in `_apply_sensorium` (a state
# change, not a need delta).
NOVELTY_DECAY = 0.97


def _is_number(value) -> bool:
    """A genuine finite number: bools (an int subclass) never count."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _sensitivity(sensitivities, channel: str) -> tuple[float, str]:
    """The sensitivity `_apply_sensorium` uses for `channel`.

    The cartridge value when present, else the engine's own 0.5
    fallback. The source is reported, never silently assumed.
    Returns (value, source) with source "cartridge" or
    "engine default".
    """
    if sensitivities is not None and channel in sensitivities:
        value = sensitivities[channel]
        if not _is_number(value):
            raise ValueError(
                f"malformed sensitivities: sensitivity for {channel!r} "
                f"is not a number ({value!r})")
        return float(value), "cartridge"
    return ENGINE_SENSITIVITY_DEFAULT, "engine default"


def _channel_wiring(channel: str, value: float,
                    sensitivities) -> list[dict] | None:
    """Per-tick need deltas for one channel at `value`.

    The engine's `_apply_sensorium` formula, split per channel so
    each channel's contribution is attributable — the split sums
    to the engine's combined deltas exactly (noise and clutter
    each contribute their own term to comfort; the engine adds
    them). Returns a list of {"need", "delta_per_tick"} in engine
    order, or None for a channel with no per-tick need wiring
    (light, social_presence) — unwired, never a zero delta.
    """
    if channel in UNWIRED:
        return None
    if channel == "noise":
        scaled = value * _sensitivity(sensitivities, "noise")[0]
        return [{"need": "comfort", "delta_per_tick": -scaled * 0.002},
                {"need": "focus", "delta_per_tick": -scaled * 0.002}]
    if channel == "clutter":
        scaled = value * _sensitivity(sensitivities, "clutter")[0]
        return [{"need": "comfort", "delta_per_tick": -scaled * 0.002}]
    if channel == "temperature":
        sens = _sensitivity(sensitivities, "temperature")[0]
        return [{"need": "warmth",
                 "delta_per_tick": (value - 0.5) * sens * 0.004}]
    if channel == "novelty":
        sens = _sensitivity(sensitivities, "novelty")[0]
        return [{"need": "curiosity",
                 "delta_per_tick": value * sens * 0.002}]
    raise ValueError(f"unknown sensorium channel {channel!r}")


def sensorium_report(state: dict, sensitivities=None) -> dict:
    """Sensorium facts for one loaded store. Read-only (no save, no
    sidecar).

    ``state`` is an ``inspect()`` snapshot. ``sensitivities`` is the
    cartridge's ``sensory_sensitivity`` dict (or None: every channel
    reads the engine's 0.5 fallback, reported as such).

    - ``tick``: the engine tick at report time (None when the
      snapshot carries none — rendered "?", never a quiet zero).
    - per channel: ``value`` (None when the channel is missing from
      the store sensorium — "undefined", never a quiet zero),
      ``default`` from DEFAULT_SENSORIUM, ``verdict`` ("frozen",
      "varied", or "undefined"), ``delta_from_default`` (live -
      default, None when undefined), ``sensitivity`` + ``sensitivity_
      source`` for wired channels, ``wiring`` (the per-tick need
      deltas, or None when unwired / undefined), and ``note``.
    - ``location``: ``value`` plus ``verdict`` ("set" or "never
      set"); `unknown` is never set.
    - ``any_varied`` / ``n_varied``: whether / how many channels
      currently differ from default.

    Raises ValueError on a malformed store: a missing
    workspace/records section, a missing engine/sensorium section,
    a non-numeric channel value, or a non-string location. No
    writes, no clock, no RNG; identical inputs give an identical
    dict.
    """
    try:
        records = state["workspace"]["records"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "malformed store: missing workspace/records section — "
            "the engine always writes workspace.records, so a missing "
            "section is corruption, not an empty store") from exc
    if not isinstance(records, list):
        raise ValueError(
            "malformed store: workspace.records is not a list")
    engine = state.get("engine")
    if not isinstance(engine, dict):
        raise ValueError(
            "malformed store: missing engine section — no sensorium "
            "state to report")
    sensorium = engine.get("sensorium")
    if not isinstance(sensorium, dict):
        raise ValueError(
            "malformed store: missing engine.sensorium section — "
            "the engine always writes the sensorium")
    location = engine.get("location", LOCATION_UNKNOWN)
    if not isinstance(location, str):
        raise ValueError(
            "malformed store: engine.location is not a string "
            f"({location!r})")
    tick = engine.get("tick")

    channels = {}
    n_varied = 0
    for channel in CHANNELS:
        default = DEFAULT_SENSORIUM[channel]
        raw = sensorium.get(channel)
        if raw is None and channel not in sensorium:
            channels[channel] = {
                "value": None,
                "default": default,
                "verdict": "undefined",
                "delta_from_default": None,
                "sensitivity": None,
                "sensitivity_source": None,
                "wiring": None,
                "note": "channel missing from store sensorium",
            }
            continue
        if not _is_number(raw):
            raise ValueError(
                f"malformed store: sensorium channel {channel!r} is "
                f"not a number ({raw!r})")
        value = float(raw)
        if value == default:
            verdict = "frozen"
            delta = 0.0
        else:
            verdict = "varied"
            delta = value - default
            n_varied += 1
        if channel in UNWIRED:
            sensitivity = None
            source = None
            wiring = None
            note = ("no per-tick need wiring in _apply_sensorium")
        else:
            sensitivity, source = _sensitivity(sensitivities, channel)
            wiring = _channel_wiring(channel, value, sensitivities)
            note = None
            if channel == "novelty":
                note = (f"novelty decays x{NOVELTY_DECAY} per tick "
                        f"(state change, not a need delta)")
        channels[channel] = {
            "value": value,
            "default": default,
            "verdict": verdict,
            "delta_from_default": delta,
            "sensitivity": sensitivity,
            "sensitivity_source": source,
            "wiring": wiring,
            "note": note,
        }

    return {
        "tick": tick,
        "channels": channels,
        "location": {
            "value": location,
            "verdict": ("never set" if location == LOCATION_UNKNOWN
                        else "set"),
        },
        "any_varied": n_varied > 0,
        "n_varied": n_varied,
    }


def _fmt(value: float) -> str:
    """Compact deterministic number: 6 significant digits, so a
    decayed novelty (~9e-22) never prints as a misleading 0.0000."""
    return f"{value:.6g}"


def format_sensorium_report(rep: dict) -> str:
    """Render a sensorium report dict as deterministic text.

    Deterministic: identical dicts give byte-identical text.
    Unwired channels are named unwired, never given a zero delta;
    undefined channels are named undefined, never given a quiet
    zero; location `unknown` is "never set".
    """
    tick = rep["tick"] if rep["tick"] is not None else "?"
    lines = [f"sensorium (tick {tick}) — read-only"]
    if rep["any_varied"]:
        varied = [c for c in CHANNELS
                  if rep["channels"][c]["verdict"] == "varied"]
        lines.append(f"  varied: {', '.join(varied)} "
                     f"({rep['n_varied']} of {len(CHANNELS)} channels "
                     f"varied)")
    else:
        lines.append("  varied: none — all channels frozen at default")
    for channel in CHANNELS:
        entry = rep["channels"][channel]
        if entry["value"] is None:
            lines.append(f"  {channel}: undefined — "
                         f"{entry['note']} (default "
                         f"{_fmt(entry['default'])})")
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
        lines.append(f"  {channel}: {_fmt(entry['value'])} "
                     f"(default {_fmt(entry['default'])}{sens}) — "
                     f"{verdict}; {wiring}")
    location = rep["location"]
    if location["verdict"] == "set":
        lines.append(f"  location: {location['value']} (set)")
    else:
        lines.append("  location: unknown — never set")
    return "\n".join(lines) + "\n"
