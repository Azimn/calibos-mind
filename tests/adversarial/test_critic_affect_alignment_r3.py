"""Critic final re-check attacks (r3) on affect-alignment fix mechanisms."""
from __future__ import annotations
import json
from datetime import datetime, timezone
import pytest
from calibos_mind.affect_alignment import (
    AffectLedger, alignment_report, build_snapshot, validate_external)
from calibos_mind.cli import _read_house_fish

NOW = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)

def _sample(ledger, labels=("lonely",), needs=None, **kw):
    d = dict(own_words="words", labels=list(labels), intensity=1,
             lean="seek-contact", confidence="clear",
             trigger="self-chosen", context_category="alone-quiet",
             briefing_seen=False,
             external={"needs": needs, "gaps": []},
             tick=100, ts=NOW.isoformat())
    d.update(kw)
    return ledger.record_sample(**d)

def _channel(ledger, label="lonely"):
    return [c for c in alignment_report(ledger.entries())["channels"]
            if c["label"] == label][0]

# Scanner: escaped duplicate of fish key is still a duplicate
def test_scanner_escaped_duplicate_fish_refused(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"fish":{"hunger":1,"alive":true},'
                 '"fis\\u0068":{"hunger":2,"alive":false}}')
    with pytest.raises(ValueError):
        _read_house_fish(p)

# Scanner: duplicate keys nested inside fish must not last-win silently
def test_scanner_nested_duplicate_fish_keys_refused(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"fish":{"hunger":1,"hunger":9999,"alive":true}}')
    with pytest.raises(ValueError):
        _read_house_fish(p)

# Scanner: chunk-boundary crossing in skipped diary + fish after it
def test_scanner_chunk_boundary(tmp_path):
    p = tmp_path / "s.json"
    diary = "x" * 20000 + '\\" } ] {'
    p.write_text(json.dumps({"diary": diary,
                             "fish": {"hunger": 30, "alive": True}}))
    assert _read_house_fish(p)["fish"]["hunger"] == 30

# Scanner: invalid number/literal tokens in skipped values refuse
@pytest.mark.parametrize("bad", ["01", "+1", "NaN", "truely", "1e", ".5"])
def test_scanner_bad_tokens_refused(tmp_path, bad):
    p = tmp_path / "s.json"
    p.write_text('{"diary":' + bad + ',"fish":{"hunger":1,"alive":true}}')
    with pytest.raises(ValueError):
        _read_house_fish(p)

# Scanner: trailing garbage after top-level close refuses
def test_scanner_trailing_garbage_refused(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"fish":{"hunger":1,"alive":true}} {"diary":1}')
    with pytest.raises(ValueError):
        _read_house_fish(p)

# Ledger: duplicate keys at any nesting level refuse on read
@pytest.mark.parametrize("line", [
    '{"kind":"sample","kind":"sample"}',
    '{"kind":"closure","sample_id":"aa-0001","sample_id":"aa-0002"}',
])
def test_ledger_duplicate_keys_refused(tmp_path, line):
    path = tmp_path / "l.jsonl"
    path.write_text(line + "\n")
    with pytest.raises(ValueError):
        AffectLedger(path).entries()

def test_ledger_nested_duplicate_keys_refused(tmp_path):
    path = tmp_path / "l.jsonl"
    ledger = AffectLedger(path)
    _sample(ledger, needs={"loneliness": 0.8})
    text = path.read_text()
    text = text.replace('"loneliness": 0.8',
                        '"loneliness": 0.1, "loneliness": 0.8')
    path.write_text(text)
    with pytest.raises(ValueError):
        ledger.entries()

# Allowlists: every external vocabulary section refuses unknown keys
@pytest.mark.parametrize("external", [
    {"needs": {"diary": 0.5}, "gaps": []},
    {"needs": None, "gaps": [], "mood_residue": {"diary": 0.1}},
    {"needs": None, "gaps": [], "mood_fast": {"diary": 0.1}},
    {"needs": None, "gaps": [],
     "house": {"sensorium": {"diary": 0.1}}},
    {"needs": None, "gaps": ["diary-text-here"]},
    {"needs": None, "gaps": [], "dominant_need": "diary"},
    {"needs": None, "gaps": [], "house": {"location": "two words"}},
    {"needs": None, "gaps": [],
     "house": {"present_others": ["a sentence here"]}},
    {"needs": None, "gaps": [],
     "contact_gap_ticks": {"a sentence": 3}},
])
def test_external_allowlists_refuse(external):
    with pytest.raises(ValueError):
        validate_external(external)

# Snapshot builder drops unknown/non-identifier data with named gaps
def test_snapshot_builder_drops_and_gaps():
    snap = build_snapshot(
        state={"engine": {
            "tick": 10,
            "needs": {"loneliness": 0.8, "diary": 0.5},
            "relationships": {"a sentence": {"last_contact_tick": 1},
                              "jay": {"last_contact_tick": 9}},
            "location": "two words",
            "present_others": ["a sentence"],
            "sensorium": {"light": 0.5, "diary": 0.5}}},
        mood_pair=({"attachment": 0.1, "diary": 0.2}, {}),
        house={"fish": {"hunger": 60, "alive": True}},
        wake_stamp=None, now=NOW)
    ext = snap["external"]
    assert "diary" not in ext["needs"]
    assert ext["contact_gap_ticks"] == {"jay": 1}
    assert ext["house"]["location"] is None
    assert ext["house"]["present_others"] is None
    assert "diary" not in ext["house"]["sensorium"]
    assert "diary" not in ext["mood_residue"]
    for gap in ("some-need-values-unusable",
                "some-contact-gaps-unusable",
                "house-location-unavailable",
                "present-others-unavailable",
                "some-sensorium-values-unusable",
                "some-mood-residue-values-unusable"):
        assert gap in ext["gaps"]

# Variable-led minimum: pure absent-high needs MIN_CHANNEL_N
def test_pure_variable_led_minimum(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    for _ in range(4):
        _sample(ledger, labels=("content",),
                needs={"loneliness": 0.9, "satisfaction": 0.8})
    for _ in range(10):
        _sample(ledger, labels=("content",),
                needs={"loneliness": 0.1, "satisfaction": 0.8})
    assert _channel(ledger)["classification"] == "insufficient-data"
    _sample(ledger, labels=("content",),
            needs={"loneliness": 0.9, "satisfaction": 0.8})
    assert _channel(ledger)["classification"] == "variable-led"

# Aligned cannot be padded by judged absences either
def test_aligned_minimum_present(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    for _ in range(4):
        _sample(ledger, needs={"loneliness": 0.9})
    for _ in range(10):
        _sample(ledger, labels=("content",),
                needs={"loneliness": 0.1, "satisfaction": 0.8})
    assert _channel(ledger)["classification"] == "insufficient-data"
