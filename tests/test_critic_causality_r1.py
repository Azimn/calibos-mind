"""Critic round 1 attacks on causality audit (spec 2026-12-20).
Every objection is a test; passing tests are boundary confirmations."""
from __future__ import annotations
import argparse, json, sqlite3, sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import calibos_mind.cli as cli
from calibos_mind.causality import (causality_report,
    format_causality_report, validate_mood_sidecar)

DEFAULTS = {"light": 0.5, "noise": 0.2, "temperature": 0.55,
            "novelty": 0.15, "social_presence": 0.0, "clutter": 0.15}

def _claim(key, conf, tick=100):
    return {"key": key, "proposition": f"claim {key}", "confidence": conf,
            "valence": 0.1, "updated_tick": tick,
            "evidence_memory_ids": ["r1"]}

def _state():
    return {"workspace": {"records": [{"id": "r1", "tick": 10}]},
            "engine": {"tick": 200, "location": "unknown",
                "relationships": {
                    "a": {"familiarity": 0.055, "last_contact_tick": 10},
                    "b": {"familiarity": 0.055, "last_contact_tick": 100}},
                "narrative": {"pattern:a": _claim("pattern:a", 0.5)},
                "sensorium": dict(DEFAULTS)}}

def _row(rep, name):
    return next(r for r in rep["rows"] if r["state"] == name)

def _rep(tmp_path, state=None, cf=None, gn=None, mood=None, **kw):
    return causality_report(_state() if state is None else state,
        counterfactual_path=cf, gains_path=gn, mood_inputs=mood, **kw)

# --- candidate failures -------------------------------------------------

def test_present_null_gains_ledger_is_malformed_not_never_fired(tmp_path):
    """Absent-vs-present invariant: a present sidecar containing JSON
    null is malformed, never labelled never-fired (quiet zero)."""
    gn = tmp_path / "gain_firings.json"; gn.write_text("null")
    with pytest.raises(ValueError):
        _rep(tmp_path, gn=gn)

def test_present_null_mood_sidecar_is_malformed_not_absent(tmp_path):
    p = tmp_path / "mood.json"; p.write_text("null")
    with pytest.raises(ValueError):
        validate_mood_sidecar(p)

def test_present_null_gains_cli_zero_stdout_value_error(capsys):
    cli.cmd_init(argparse.Namespace(force=False)); capsys.readouterr()
    Path(cli.GAINS).write_text("null", encoding="utf-8")
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

def test_below_floor_claim_not_counted_above_floor(tmp_path):
    """Evidence numbers exact: confidence 0.2 (writer-possible,
    bidirectional revision) is neither at floor nor above floor;
    above_floor must not count it and label must not call it above."""
    s = _state(); s["engine"]["narrative"] = {
        "pattern:a": _claim("pattern:a", 0.2)}
    row = _row(_rep(tmp_path, state=s), "narrative claims")
    assert row["evidence"]["above_floor"] == 0
    assert "above-floor" not in (row["label"] or "")

def test_relationship_mixed_type_keys_value_error(tmp_path):
    """Malformed wrong types -> ValueError, not TypeError from sorted()."""
    s = _state(); s["engine"]["relationships"] = {
        1: {"familiarity": 0.1}, "a": {"familiarity": 0.1}}
    with pytest.raises(ValueError):
        _rep(tmp_path, state=s)

def test_mood_inputs_none_records_or_view_ids_value_error(tmp_path):
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({}, {}, None, ()))
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({}, {}, [], None))

def test_mood_concepts_iterator_not_silently_undercounted(tmp_path):
    """Validator accepts iterable concepts; consuming it must not
    quietly zero the would-be count (exact numbers invariant)."""
    rec = SimpleNamespace(id="m0", concepts=iter(["fear"]))
    rep = _rep(tmp_path, mood=({"fear": 0.2}, {"fear": 0.5}, [rec], ()))
    assert _row(rep, "mood-residue gain")["evidence"]["would_be"] == 1

def test_cli_payload_non_object_value_error_zero_stdout(capsys):
    # (Payload NULL is schema-impossible: NOT NULL constraint.)
    cli.cmd_init(argparse.Namespace(force=False)); capsys.readouterr()
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload='123' WHERE id=1"); db.commit()
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

def test_cli_mood_huge_int_residue_value_error_zero_stdout(capsys):
    """Huge-int malformed sidecar -> ValueError, not OverflowError leak
    from MoodTracker's math.isfinite during _subject()."""
    cli.cmd_init(argparse.Namespace(force=False)); capsys.readouterr()
    Path(cli.MOOD).write_text(
        '{"residues": {"fear": 1' + "0" * 400 + "}}", encoding="utf-8")
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

# --- boundary confirmations (should pass) --------------------------------

def test_bool_as_int_rejected_everywhere(tmp_path):
    for mutate in (
        lambda s: s["engine"].update(tick=True),
        lambda s: s["engine"]["relationships"]["a"].update(familiarity=True),
        lambda s: s["engine"]["narrative"]["pattern:a"].update(confidence=True),
        lambda s: s["engine"]["sensorium"].update(noise=True),
    ):
        s = _state(); mutate(s)
        with pytest.raises(ValueError):
            _rep(tmp_path, state=s)
    gn = tmp_path / "g.json"
    gn.write_text(json.dumps({"ticks": [{"tick": 1, "firings": [],
        "near_miss": {"state-congruent": True, "mood-residue": 0}}]}))
    with pytest.raises(ValueError):
        _rep(tmp_path, gn=gn)
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({"fear": True}, {}, [], ()))

def test_huge_ints_rejected_not_leaked(tmp_path):
    s = _state(); s["engine"]["tick"] = 10 ** 400
    with pytest.raises(ValueError):
        _rep(tmp_path, state=s)
    s = _state()
    s["engine"]["relationships"]["a"]["familiarity"] = 10 ** 400
    with pytest.raises(ValueError):
        _rep(tmp_path, state=s)
    with pytest.raises(ValueError):
        _rep(tmp_path, mood=({"fear": 10 ** 400}, {}, [], ()))
    with pytest.raises(ValueError):
        _rep(tmp_path, sensitivities={"noise": 10 ** 400})

def test_writer_shapes_not_falsely_rejected(tmp_path):
    """Int familiarity/sensorium/confidence, empty-string extra channel,
    huge commitment due_tick (writer exemption), missing last-contact."""
    s = _state()
    s["engine"]["relationships"] = {
        "a": {"familiarity": 1}, "b": {"familiarity": 1.0}}
    s["engine"]["sensorium"] = dict(DEFAULTS, light=1, **{"": 0.5})
    s["engine"]["narrative"] = {"pattern:a": _claim("pattern:a", 1)}
    s["continuity"] = {"commitments": {"c1": {"due_tick": 10 ** 400}}}
    rep = _rep(tmp_path, state=s)
    assert _row(rep, "relationship familiarity")["class"] == "decorative"
    assert _row(rep, "narrative claims")["evidence"]["above_floor"] == 1
    assert "" in _row(rep, "sensorium channels")["evidence"]["extra_channels"]

def test_extra_channel_control_and_surrogate_escaped(tmp_path):
    s = _state()
    s["engine"]["sensorium"] = dict(DEFAULTS, **{"x\n\x1b[2J\ud800": 0.5})
    text = format_causality_report(_rep(tmp_path, state=s))
    text.encode("utf-8")  # must not raise
    assert "\x1b" not in text
    assert len([l for l in text.splitlines()
                if "sensorium channels" in l]) == 1

def test_present_null_counterfactual_raises(tmp_path):
    cf = tmp_path / "cf.json"; cf.write_text("null")
    with pytest.raises(ValueError):
        _rep(tmp_path, cf=cf)

def test_nested_duplicate_keys_raise(tmp_path):
    gn = tmp_path / "g.json"
    gn.write_text('{"ticks": [{"tick": 1, "tick": 2, "firings": [],'
                  ' "near_miss": {"state-congruent": 0,'
                  ' "mood-residue": 0}}]}')
    with pytest.raises(ValueError, match="duplicate"):
        _rep(tmp_path, gn=gn)

def test_gap_lines_and_no_overclaim(tmp_path):
    text = format_causality_report(_rep(tmp_path))
    for needle in ("renderer/LLM override unconstrained (absent)",
                   "functional causal contribution only",
                   "integrated-information",
                   "not run by this report"):
        assert needle in text
    assert "[causal] sensorium" not in text
    assert "[causal] narrative" not in text
    assert "[causal] relationship" not in text
