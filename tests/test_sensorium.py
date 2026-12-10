"""Tests for the sensorium report instrument (Domain 11, Embodiment).

Spec: research/spec-sensorium-report-2026-12-09.md
All fixtures on /tmp — the live store is never touched.

The mechanism: calibos_mind/sensorium.py — a pure read-only report
of the live sensorium channels against DEFAULT_SENSORIUM, the
per-tick need deltas at the live values computed from the engine's
own `_apply_sensorium` formula and the cartridge's
`sensory_sensitivity`, a frozen-vs-varied verdict per channel, and
location. `mind sensorium` prints it. The command owns no state:
no sidecar, no file, no store write beyond what CLI construction
itself does.

The engine formula (digital_subject/engine.py `_apply_sensorium`),
per channel — the spec's shorthand "noise + clutter -> comfort
-(noise + clutter) * 0.002" elides the sensitivity scaling the
engine applies first, so the per-channel split below is the
engine's formula, and the two comfort terms sum to the engine's
combined comfort delta exactly:

- noise: comfort -(noise * sens[noise]) * 0.002,
  focus -(noise * sens[noise]) * 0.002
- clutter: comfort -(clutter * sens[clutter]) * 0.002
- temperature: warmth (temperature - 0.5) * sens[temperature] * 0.004
- novelty: curiosity novelty * sens[novelty] * 0.002
  (novelty itself decays x0.97 per tick — a state change, not a
  need delta)
- light, social_presence: no per-tick need wiring — unwired, never
  a zero delta.

Live cartridge sensitivities (calibos.toml [sensory.sensitivity]):
noise 0.65, clutter 0.35, temperature 0.55, novelty 0.70,
light 0.45; no social_presence key (the engine's 0.5 fallback
applies, but social_presence is unwired so no delta ever reads it).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import sqlite3
import tempfile
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

from digital_subject.models import DEFAULT_SENSORIUM

import calibos_mind.cli as cli
from calibos_mind.sensorium import (
    CHANNELS,
    LOCATION_UNKNOWN,
    format_sensorium_report,
    sensorium_report,
)

# The live cartridge's sensory sensitivities (calibos.toml).
SENSITIVITIES = {"noise": 0.65, "clutter": 0.35, "temperature": 0.55,
                 "novelty": 0.70, "light": 0.45}

# A seeded sensorium: temperature, noise, novelty, social_presence
# varied; light and clutter exactly at default (frozen).
SEEDED = {"temperature": 0.9, "noise": 0.8, "novelty": 0.5,
          "social_presence": 1.0, "light": 0.5, "clutter": 0.15}


def _init_store():
    """Fresh synthetic store via the CLI (paths already redirected by
    the conftest autouse fixture). Returns the subject."""
    cli.cmd_init(argparse.Namespace(force=False))
    return cli._subject()


def _seed_sensorium(subject, values, location=None):
    """Set sensorium channels (+ location) on a synthetic store.
    Saved: the transaction persists the engine state to the payload,
    so a later CLI construction reads the seeded values."""
    with subject._transaction():
        subject.engine.state.sensorium.update(values)
        if location is not None:
            subject.engine.state.location = location


def _sensorium_output():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_sensorium(argparse.Namespace())
    assert rc == 0
    return buf.getvalue()


def _snapshot_files(root: Path):
    return {p for p in sorted(root.rglob("*")) if p.is_file()}


def _payload_hash():
    """SHA-256 of the store payload *string* (not the file: CLI
    construction rewrites the row, so file md5/mtime are not a
    no-write signal — regression genome, 2026-09-26)."""
    uri = f"file:{cli.DB}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _base_state(**overrides):
    """A minimal inspect() snapshot for pure-function tests."""
    state = {"workspace": {"records": []},
             "engine": {"tick": 0,
                        "sensorium": dict(DEFAULT_SENSORIUM),
                        "location": "unknown"}}
    state.update(overrides)
    return state


# -- constants ---------------------------------------------------------------

def test_constants_pinned():
    assert CHANNELS == ("light", "noise", "temperature", "novelty",
                        "social_presence", "clutter")
    assert LOCATION_UNKNOWN == "unknown"
    assert DEFAULT_SENSORIUM == {"light": 0.5, "noise": 0.2,
                                 "temperature": 0.55, "novelty": 0.15,
                                 "social_presence": 0.0, "clutter": 0.15}


# -- unit: seeded values, exact deltas ---------------------------------------

def test_seeded_store_exact_values_and_deltas():
    """Every reported number exact, including each per-tick need
    delta computed from the seeded values and the sensitivities,
    and each channel's varied/frozen verdict."""
    state = _base_state()
    state["engine"]["sensorium"] = dict(SEEDED)
    state["engine"]["location"] = "garden"
    rep = sensorium_report(state, SENSITIVITIES)

    assert rep["tick"] == 0
    assert rep["any_varied"] is True
    assert rep["n_varied"] == 4

    noise = rep["channels"]["noise"]
    assert noise["value"] == pytest.approx(0.8)
    assert noise["default"] == pytest.approx(0.2)
    assert noise["verdict"] == "varied"
    assert noise["delta_from_default"] == pytest.approx(0.6)
    assert noise["sensitivity"] == pytest.approx(0.65)
    assert noise["sensitivity_source"] == "cartridge"
    # 0.8 * 0.65 = 0.52; comfort and focus each -0.52 * 0.002.
    assert noise["wiring"] == [
        {"need": "comfort", "delta_per_tick": pytest.approx(-0.00104)},
        {"need": "focus", "delta_per_tick": pytest.approx(-0.00104)}]

    clutter = rep["channels"]["clutter"]
    assert clutter["verdict"] == "frozen"
    assert clutter["delta_from_default"] == pytest.approx(0.0)
    # 0.15 * 0.35 = 0.0525; comfort -0.0525 * 0.002.
    assert clutter["wiring"] == [
        {"need": "comfort", "delta_per_tick": pytest.approx(-0.000105)}]

    temperature = rep["channels"]["temperature"]
    assert temperature["verdict"] == "varied"
    assert temperature["delta_from_default"] == pytest.approx(0.35)
    # (0.9 - 0.5) * 0.55 * 0.004 = 0.00088.
    assert temperature["wiring"] == [
        {"need": "warmth", "delta_per_tick": pytest.approx(0.00088)}]

    novelty = rep["channels"]["novelty"]
    assert novelty["verdict"] == "varied"
    assert novelty["delta_from_default"] == pytest.approx(0.35)
    # 0.5 * 0.70 * 0.002 = 0.0007.
    assert novelty["wiring"] == [
        {"need": "curiosity", "delta_per_tick": pytest.approx(0.0007)}]
    assert "x0.97" in (novelty["note"] or "")

    social = rep["channels"]["social_presence"]
    assert social["value"] == pytest.approx(1.0)
    assert social["verdict"] == "varied"
    assert social["delta_from_default"] == pytest.approx(1.0)
    assert social["wiring"] is None
    assert social["note"] is not None and "no per-tick" in social["note"]

    light = rep["channels"]["light"]
    assert light["verdict"] == "frozen"
    assert light["wiring"] is None
    assert light["note"] is not None and "no per-tick" in light["note"]

    assert rep["location"] == {"value": "garden", "verdict": "set"}

    text = format_sensorium_report(rep)
    assert "varied: noise, temperature, novelty, social_presence" in text
    assert "noise: 0.8 (default 0.2, sensitivity 0.65) — varied (+0.6)" in text
    assert "comfort -0.00104/tick, focus -0.00104/tick" in text
    assert "temperature: 0.9 (default 0.55, sensitivity 0.55) — varied (+0.35)" in text
    assert "warmth +0.00088/tick" in text
    assert "novelty: 0.5 (default 0.15, sensitivity 0.7) — varied (+0.35)" in text
    assert "curiosity +0.0007/tick" in text
    assert "social_presence: 1 (default 0) — varied (+1); unwired" in text
    assert "light: 0.5 (default 0.5) — frozen at default" in text
    assert "location: garden (set)" in text


def test_deltas_match_engine_apply_sensorium():
    """The report's per-channel deltas are the engine's own: seed a
    synthetic subject's engine, run `_apply_sensorium` once, and
    compare the measured need deltas against the report wiring.
    The two comfort terms (noise + clutter) must sum to the
    engine's combined comfort delta exactly."""
    subject = _init_store()
    _seed_sensorium(subject, SEEDED)
    # The report reads the persisted store, the engine reads the
    # live object — both see the same seeded values.
    state = subject.inspect()
    rep = sensorium_report(
        state, subject.engine.cartridge.sensory_sensitivity)

    before = dict(subject.engine.state.needs)
    subject.engine._apply_sensorium()
    after = subject.engine.state.needs
    measured = {need: after[need] - before[need]
                for need in ("comfort", "focus", "warmth", "curiosity")}

    reported = {}
    for channel in CHANNELS:
        wiring = rep["channels"][channel]["wiring"]
        if wiring is None:
            continue
        for w in wiring:
            reported[w["need"]] = reported.get(w["need"], 0.0) \
                + w["delta_per_tick"]
    assert reported.keys() == measured.keys()
    for need in measured:
        assert reported[need] == pytest.approx(measured[need], abs=1e-12), \
            f"{need}: report {reported[need]} vs engine {measured[need]}"
    # Novelty decayed x0.97 in the live engine call (state change,
    # not a need delta) — the report's note says so, and the stored
    # value is untouched (the call ran in-memory only).
    assert subject.engine.state.sensorium["novelty"] == pytest.approx(
        SEEDED["novelty"] * 0.97)
    assert subject.inspect()["engine"]["sensorium"]["novelty"] == \
        pytest.approx(SEEDED["novelty"])


def test_defaults_store_all_frozen_headline_none_varied():
    """Sensorium exactly at DEFAULT_SENSORIUM -> every channel
    frozen at default; headline says none varied; location never
    set."""
    rep = sensorium_report(_base_state(), SENSITIVITIES)
    assert rep["any_varied"] is False
    assert rep["n_varied"] == 0
    for channel in CHANNELS:
        entry = rep["channels"][channel]
        assert entry["verdict"] == "frozen", channel
        assert entry["value"] == pytest.approx(entry["default"])
        assert entry["delta_from_default"] == pytest.approx(0.0)
    assert rep["location"] == {"value": "unknown", "verdict": "never set"}
    text = format_sensorium_report(rep)
    assert "varied: none — all channels frozen at default" in text
    assert "location: unknown — never set" in text


def test_sensitivity_fallback_is_engine_default():
    """A cartridge key absent from sensory_sensitivity reads the
    engine's 0.5 fallback — and the report says so, never silently
    assuming the cartridge set it."""
    partial = {"noise": 0.65}  # temperature / novelty / clutter absent
    state = _base_state()
    state["engine"]["sensorium"] = dict(SEEDED)
    rep = sensorium_report(state, partial)
    temperature = rep["channels"]["temperature"]
    assert temperature["sensitivity"] == pytest.approx(0.5)
    assert temperature["sensitivity_source"] == "engine default"
    # (0.9 - 0.5) * 0.5 * 0.004 = 0.0008.
    assert temperature["wiring"] == [
        {"need": "warmth", "delta_per_tick": pytest.approx(0.0008)}]
    assert "sensitivity 0.5 (engine default)" in \
        format_sensorium_report(rep)
    # None sensitivities: every wired channel reads the fallback.
    rep_none = sensorium_report(state, None)
    assert rep_none["channels"]["noise"]["wiring"] == [
        {"need": "comfort", "delta_per_tick": pytest.approx(-0.0008)},
        {"need": "focus", "delta_per_tick": pytest.approx(-0.0008)}]


def test_missing_channel_is_undefined_never_quiet_zero():
    """A channel absent from the store sensorium reports
    undefined — no value, no delta, no wiring."""
    state = _base_state()
    del state["engine"]["sensorium"]["noise"]
    rep = sensorium_report(state, SENSITIVITIES)
    noise = rep["channels"]["noise"]
    assert noise["value"] is None
    assert noise["verdict"] == "undefined"
    assert noise["delta_from_default"] is None
    assert noise["wiring"] is None
    text = format_sensorium_report(rep)
    assert "noise: undefined — channel missing from store sensorium" in text
    assert "noise: 0" not in text


def test_malformed_store_raises_before_any_report_line():
    """Missing workspace/records, missing engine/sensorium, a
    non-numeric channel value, or a non-string location raises
    ValueError — never a quiet zero, never a partial report."""
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report({"engine": {"tick": 0}})
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report({"workspace": {}, "engine": {"tick": 0}})
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report({"workspace": {"records": "not-a-list"}})
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report({"workspace": {"records": []}})
    state = _base_state()
    del state["engine"]["sensorium"]
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report(state, SENSITIVITIES)
    state = _base_state()
    state["engine"]["sensorium"]["noise"] = "loud"
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report(state, SENSITIVITIES)
    state = _base_state()
    state["engine"]["location"] = 42
    with pytest.raises(ValueError, match="malformed store"):
        sensorium_report(state, SENSITIVITIES)


def test_format_deterministic():
    """Identical report -> byte-identical text on replay."""
    state = _base_state()
    state["engine"]["sensorium"] = dict(SEEDED)
    state["engine"]["location"] = "garden"
    rep = sensorium_report(state, SENSITIVITIES)
    assert format_sensorium_report(rep) == format_sensorium_report(rep)


# -- CLI: fresh store ----------------------------------------------------------

def test_cli_fresh_store_defaults_all_frozen(tmp_path):
    """cmd_init store: defaults, all frozen, location never set,
    no file created — the command owns no state."""
    _init_store()
    files_before = _snapshot_files(tmp_path)
    out = _sensorium_output()
    assert "sensorium (tick 0) — read-only" in out
    assert "varied: none — all channels frozen at default" in out
    for channel, default in DEFAULT_SENSORIUM.items():
        assert f"{channel}: " in out
        assert "frozen at default (never varied in vivo)" in out
    assert "location: unknown — never set" in out
    assert _snapshot_files(tmp_path) == files_before


def test_cli_seeded_store_reports_live_values(tmp_path):
    """Seeded sensorium + location read back through the CLI with
    exact values, deltas, verdicts, and the headline."""
    subject = _init_store()
    _seed_sensorium(subject, SEEDED, location="garden")
    out = _sensorium_output()
    assert "varied: noise, temperature, novelty, social_presence" in out
    assert "noise: 0.8 (default 0.2, sensitivity 0.65) — varied (+0.6)" in out
    assert "comfort -0.00104/tick, focus -0.00104/tick" in out
    assert "temperature: 0.9 (default 0.55, sensitivity 0.55) — varied (+0.35)" in out
    assert "warmth +0.00088/tick" in out
    assert "novelty: 0.5 (default 0.15, sensitivity 0.7) — varied (+0.35)" in out
    assert "curiosity +0.0007/tick" in out
    assert "social_presence: 1 (default 0) — varied (+1); unwired" in out
    assert "clutter: 0.15 (default 0.15, sensitivity 0.35) — frozen at default" in out
    assert "comfort -0.000105/tick" in out
    assert "location: garden (set)" in out


# -- read-only sweep -----------------------------------------------------------

def test_readonly_sweep_payload_identical_no_file_created(tmp_path):
    """`mind sensorium` leaves the store payload byte-identical
    (payload-content hash, not file md5 — CLI construction rewrites
    the row), every sidecar byte-identical, and creates no file."""
    subject = _init_store()
    _seed_sensorium(subject, SEEDED, location="garden")
    before_hash = _payload_hash()
    files_before = _snapshot_files(tmp_path)
    # mind.db itself is excluded from the byte comparison: CLI
    # construction rewrites the payload row, so the SQLite file
    # bytes move (header change counter) while the payload string
    # stays identical — that is what the hash above covers (genome:
    # CLI construction is never mtime-silent; scope no-write
    # assertions to payload content, never file md5/mtime).
    sidecars_before = {p: p.read_bytes() for p in files_before
                       if p.name != "mind.db"}
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.cmd_sensorium(argparse.Namespace())
        cli.cmd_mood(argparse.Namespace())
        cli.cmd_drift(argparse.Namespace(window=30))
        cli.cmd_status(argparse.Namespace(raw=False))
    assert _payload_hash() == before_hash, \
        "a read-only sweep must leave the store payload identical"
    assert _snapshot_files(tmp_path) == files_before, \
        "a read-only sweep must create no file"
    for path, body in sidecars_before.items():
        assert path.read_bytes() == body, \
            f"read-only sweep rewrote sidecar {path.name}"


def test_dream_ticks_leave_report_identical():
    """Dream ticks freeze body/tick: the sensorium report after
    three dream ticks is byte-identical to before."""
    subject = _init_store()
    _seed_sensorium(subject, SEEDED, location="garden")
    before = _sensorium_output()
    for _ in range(3):
        subject.dream_tick()
    after = _sensorium_output()
    assert after == before


# -- determinism ---------------------------------------------------------------

def test_same_seeded_store_byte_identical(monkeypatch):
    """The same seeded store on two synthetic trees yields a
    byte-identical report."""
    outputs = []
    for i in range(2):
        root = Path(tempfile.mkdtemp(prefix=f"sensorium-determinism-{i}-"))
        from conftest import redirect_all_cli_paths
        redirect_all_cli_paths(root, setter=monkeypatch.setattr)
        subject = _init_store()
        _seed_sensorium(subject, SEEDED, location="garden")
        outputs.append(_sensorium_output())
    assert outputs[0] == outputs[1]


# -- help ----------------------------------------------------------------------

def test_help_lists_sensorium(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "sensorium" in capsys.readouterr().out
