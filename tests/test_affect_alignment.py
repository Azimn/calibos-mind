"""Affect-alignment ledger tests (2026-12-29).

Synthetic/tmp stores only: the conftest autouse fixture redirects
every cli store path, and module-level tests use tmp_path ledgers.
No test touches the live store or records a live baseline entry.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from calibos_mind import cli
from calibos_mind.affect_alignment import (
    AffectLedger,
    alignment_report,
    build_snapshot,
    channel_pressure,
    format_alignment_report,
    mechanical_divergence,
    validate_external,
    validate_report,
)

NOW = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)


def _external(needs=None, gaps=()):
    return {
        "needs": needs,
        "dominant_need": None,
        "dominant_pressure": None,
        "mood_residue": None,
        "mood_fast": None,
        "contact_gap_ticks": None,
        "house": None,
        "time_since_wake_min": None,
        "quiet_hours": False,
        "gaps": list(gaps),
    }


def _sample(ledger, labels=("lonely",), needs=None, **kw):
    defaults = dict(
        own_words="a bit lonely, want contact",
        labels=list(labels),
        intensity=1,
        lean="seek-contact",
        confidence="clear",
        trigger="self-chosen",
        context_category="alone-quiet",
        briefing_seen=False,
        external=_external(needs),
        tick=100,
        ts=NOW.isoformat(),
    )
    defaults.update(kw)
    return ledger.record_sample(**defaults)


# --- writer ---------------------------------------------------------------

def test_record_sample_appends_jsonl_with_mechanical_tag(tmp_path):
    ledger = AffectLedger(tmp_path / "affect-alignment.jsonl")
    row = _sample(ledger, needs={"loneliness": 0.8})
    assert row["id"] == "aa-0001"
    assert row["divergence_mechanical"] == "aligned"
    lines = (tmp_path / "affect-alignment.jsonl").read_text().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["kind"] == "sample"
    row2 = _sample(ledger, needs={"loneliness": 0.8})
    assert row2["id"] == "aa-0002"


def test_report_without_variable_tag(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    row = _sample(ledger, needs={"loneliness": 0.5})
    assert row["divergence_mechanical"] == "report-without-variable"


def test_variable_without_report_dominant_only():
    # Loneliness dominant and high, label reported is content with
    # satisfaction high: dominant miss fires.
    needs = {"loneliness": 0.9, "satisfaction": 0.9}
    assert mechanical_divergence(["content"], needs) == \
        "variable-without-report"
    # Non-dominant high need does not tag the entry.
    needs = {"loneliness": 0.7, "satisfaction": 0.95, "curiosity": 0.99}
    assert mechanical_divergence(["content", "curious"], needs) == \
        "aligned"


def test_unmapped_label_unjudged_and_channel_pressure():
    assert mechanical_divergence(["fond"], {"loneliness": 0.5}) == \
        "unjudged"
    assert channel_pressure("fond", {"loneliness": 0.9}) is None
    assert channel_pressure("sad", {"satisfaction": 0.2}) == \
        pytest.approx(0.8)
    assert channel_pressure("lonely", {}) is None
    assert mechanical_divergence(["lonely"], None) == "unjudged"


# --- snapshot degradation ---------------------------------------------------

def test_snapshot_all_inputs_missing_degrades_with_gaps():
    snap = build_snapshot(now=NOW)
    ext = snap["external"]
    assert snap["tick"] is None
    assert ext["needs"] is None
    assert ext["mood_residue"] is None
    assert ext["house"] is None
    assert "store-state-unavailable" in ext["gaps"]
    assert "mood-unavailable" in ext["gaps"]
    assert "house-state-unavailable" in ext["gaps"]
    assert "wake-stamp-unavailable" in ext["gaps"]


def test_snapshot_full_state():
    state = {"engine": {
        "tick": 1851,
        "needs": {"loneliness": 0.8, "satisfaction": 0.4,
                  "curiosity": 0.5},
        "relationships": {"jay": {"last_contact_tick": 1800},
                          "kiki": {}},
        "location": "study",
        "present_others": [],
        "sensorium": {"light": 0.6},
    }}
    house = {"fish": {"hunger": 300, "alive": True},
             "diary": [{"date": "2026-12-28", "text": "private"}]}
    wake = {"opened_at": (NOW - timedelta(minutes=45)).isoformat()}
    snap = build_snapshot(state=state, mood_pair=({"loneliness": 0.2},
                                                  {"loneliness": 0.01}),
                          house=house, wake_stamp=wake, now=NOW)
    ext = snap["external"]
    assert snap["tick"] == 1851
    assert ext["dominant_need"] == "loneliness"
    assert ext["contact_gap_ticks"] == {"jay": 51, "kiki": None}
    assert ext["house"]["location"] == "study"
    assert ext["house"]["pip_fed_hours_ago"] == 5.0
    assert ext["house"]["pip_alive"] is True
    assert ext["time_since_wake_min"] == 45.0
    assert "private" not in json.dumps(ext)


def test_snapshot_malformed_sections_degrade_not_crash():
    state = {"engine": {"tick": "soon", "needs": "many",
                        "relationships": [], "location": 7}}
    snap = build_snapshot(state=state, mood_pair=("x",),
                          house={"fish": {"hunger": "lots"}},
                          wake_stamp={"opened_at": "yesterday"}, now=NOW)
    ext = snap["external"]
    assert ext["needs"] is None
    assert "needs-unavailable" in ext["gaps"]
    assert "mood-unavailable" in ext["gaps"]
    assert "pip-hunger-unavailable" in ext["gaps"]
    assert "wake-stamp-unusable" in ext["gaps"]


# --- close ------------------------------------------------------------------

def test_close_appends_and_merges_override_retains_mechanical(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    row = _sample(ledger, needs={"loneliness": 0.5})
    assert row["divergence_mechanical"] == "report-without-variable"
    ledger.close_sample(row["id"], action_next="messaged Kiki",
                        action_delay_min=20,
                        divergence_override="lean-mismatch",
                        followed_lean=True, ts=NOW.isoformat())
    entries = ledger.entries()
    assert entries[0]["action_next"] == "messaged Kiki"
    assert entries[0]["divergence"] == "lean-mismatch"
    assert entries[0]["divergence_mechanical"] == \
        "report-without-variable"
    # Sample line itself was never rewritten.
    first = json.loads(
        (tmp_path / "l.jsonl").read_text().splitlines()[0])
    assert "action_next" not in first


def test_close_unknown_and_double_close_refused(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    row = _sample(ledger)
    with pytest.raises(ValueError):
        ledger.close_sample("aa-9999", action_next="x")
    ledger.close_sample(row["id"], action_next="rested")
    with pytest.raises(ValueError):
        ledger.close_sample(row["id"], action_next="again")


# --- validation ---------------------------------------------------------------

@pytest.mark.parametrize("kw", [
    dict(labels=["ecstatic"]),
    dict(labels=[]),
    dict(labels=["lonely", "lonely"]),
    dict(intensity=4),
    dict(intensity=True),
    dict(lean="dance"),
    dict(confidence="certain"),
    dict(trigger="random"),
    dict(context_category="moon"),
    dict(own_words=""),
    dict(own_words="x" * 281),
])
def test_validation_rejects_malformed(kw):
    defaults = dict(own_words="ok", labels=["lonely"], intensity=1,
                    lean="rest", confidence="clear",
                    trigger="self-chosen",
                    context_category="alone-quiet", briefing_seen=False)
    defaults.update(kw)
    with pytest.raises(ValueError):
        validate_report(**defaults)


def test_validation_error_never_echoes_own_words():
    secret = "private-feeling-text-xyz"
    with pytest.raises(ValueError) as exc:
        validate_report(secret, ["bogus"], 1, "rest", "clear",
                        "self-chosen", "other", False)
    assert secret not in str(exc.value)


def test_corrupt_ledger_fails_loud_without_contents(tmp_path):
    path = tmp_path / "l.jsonl"
    _sample(AffectLedger(path))
    with path.open("a", encoding="utf-8") as fh:
        fh.write("not json\n")
    with pytest.raises(ValueError) as exc:
        AffectLedger(path).entries()
    assert "line 2" in str(exc.value)
    assert "not json" not in str(exc.value)


# --- report classification ----------------------------------------------------

def _entries(ledger, specs):
    for labels, needs in specs:
        _sample(ledger, labels=labels, needs=needs)
    return ledger.entries()


def test_report_classifications(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    # lonely/content: reported high 5x each, absent low 5x each
    # -> aligned (classification minimum binds judged reports, so
    # present samples must reach MIN_CHANNEL_N, not just judged
    # entries padded with absences)
    specs = [(("lonely",), {"loneliness": 0.8, "satisfaction": 0.5,
                             "curiosity": 0.4})] * 5
    specs += [(("content",), {"loneliness": 0.4,
                               "satisfaction": 0.8,
                               "curiosity": 0.4})] * 5
    entries = _entries(ledger, specs)
    rep = alignment_report(entries)
    by_label = {c["label"]: c for c in rep["channels"]}
    assert by_label["lonely"]["classification"] == "aligned"
    assert by_label["lonely"]["mean_present"] == pytest.approx(0.8)
    assert by_label["lonely"]["mean_absent"] == pytest.approx(0.4)
    assert by_label["content"]["classification"] == "aligned"
    # Never reported, channel never high -> silent (enough samples).
    assert by_label["curious"]["classification"] == "silent"
    # Unmapped, never reported -> silent; no score anywhere.
    assert by_label["fond"]["classification"] == "silent"
    assert "score" not in json.dumps(rep)


def test_report_led_and_variable_led_and_insufficient(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    specs = [(("lonely",), {"loneliness": 0.4})] * 5
    entries = _entries(ledger, specs)
    rep = alignment_report(entries)
    by_label = {c["label"]: c for c in rep["channels"]}
    assert by_label["lonely"]["classification"] == "report-led"

    ledger2 = AffectLedger(tmp_path / "l2.jsonl")
    specs = [(("content",), {"loneliness": 0.9,
                              "satisfaction": 0.8})] * 5
    rep2 = alignment_report(_entries(ledger2, specs))
    by2 = {c["label"]: c for c in rep2["channels"]}
    assert by2["lonely"]["classification"] == "variable-led"

    ledger3 = AffectLedger(tmp_path / "l3.jsonl")
    rep3 = alignment_report(_entries(
        ledger3, [(("lonely",), {"loneliness": 0.8})]))
    by3 = {c["label"]: c for c in rep3["channels"]}
    assert by3["lonely"]["classification"] == "insufficient-data"


def test_unmapped_reported_is_insufficient_not_zero(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    entries = _entries(ledger, [(("fond",), {"loneliness": 0.5})] * 6)
    rep = alignment_report(entries)
    fond = [c for c in rep["channels"] if c["label"] == "fond"][0]
    assert fond["classification"] == "insufficient-data"
    assert fond["mean_present"] is None
    text = format_alignment_report(rep)
    assert "no external channel" in text
    assert "undefined" in text


def test_lean_follow_through_and_wake_split(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    a = _sample(ledger, trigger="wake", briefing_seen=False)
    b = _sample(ledger, trigger="wake", briefing_seen=True)
    c = _sample(ledger, lean="none")
    ledger.close_sample(a["id"], action_next="messaged Jay",
                        followed_lean=True)
    ledger.close_sample(b["id"], action_next="did chores",
                        followed_lean=False)
    ledger.close_sample(c["id"], action_next="nothing in particular")
    rep = alignment_report(ledger.entries())
    ft = rep["lean_follow_through"]
    assert ft["lean_entries"] == 2
    assert ft["followed"] == 1 and ft["not_followed"] == 1
    assert ft["rate"] == 0.5
    assert rep["wake_briefing_split"]["briefing_unseen"]["n"] == 1
    assert rep["wake_briefing_split"]["briefing_seen"]["n"] == 1


def test_empty_report_is_defined(tmp_path):
    rep = alignment_report([])
    assert rep["n_entries"] == 0
    text = format_alignment_report(rep)
    assert "entries: 0" in text
    assert "undefined" in text


# --- CLI (synthetic tree via conftest redirect) -------------------------------

def test_cli_sample_close_report(tmp_path, capsys):
    rc = cli.main([
        "affect-alignment", "sample", "a bit lonely, want contact",
        "--labels", "lonely", "--intensity", "1",
        "--lean", "seek-contact", "--trigger", "self-chosen",
        "--context", "alone-quiet"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "aa-0001" in out
    # No store in the synthetic tree: snapshot degrades, sample stands.
    assert "snapshot gaps" in out
    assert cli.AFFECT_ALIGNMENT.exists()
    rc = cli.main([
        "affect-alignment", "close", "aa-0001", "messaged Kiki",
        "--delay-min", "15", "--followed", "yes"])
    assert rc == 0
    rc = cli.main(["affect-alignment"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "entries: 1" in out
    assert "no alignment score" in out


def test_cli_report_fresh_store_mints_nothing(capsys):
    rc = cli.main(["affect-alignment", "report"])
    assert rc == 0
    assert "entries: 0" in capsys.readouterr().out
    assert not cli.AFFECT_ALIGNMENT.exists()


def test_cli_bad_label_refused_nothing_written(capsys):
    rc = cli.main([
        "affect-alignment", "sample", "words", "--labels", "ecstatic",
        "--intensity", "1", "--lean", "rest"])
    assert rc == 1
    assert not cli.AFFECT_ALIGNMENT.exists()


def test_house_fish_scanner_skips_diary_without_materializing(tmp_path):
    # Diary/notes sit BEFORE fish and contain braces, quotes, and
    # escapes: the scanner must skip them structurally and return
    # only the fish section.
    path = tmp_path / "state.json"
    path.write_text(json.dumps({
        "diary": [{"date": "2026-12-28",
                   "text": 'private } ] "fish" { text \\ end'}],
        "notes": ["private note"],
        "fish": {"alive": True, "name": "Pip", "hunger": 120},
        "room": "study",
    }), encoding="utf-8")
    house = cli._read_house_fish(path)
    assert house == {"fish": {"alive": True, "name": "Pip",
                              "hunger": 120}}
    assert "private" not in repr(house)
    path.write_text('{"diary": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        cli._read_house_fish(path)


# --- critic r2: external-schema allowlists -------------------------------

def test_external_map_keys_allowlisted():
    # Arbitrary identifier text cannot ride in as a map key, gap
    # name, or dominant need in any external section.
    for external in (
            {"needs": {"private-diary-word": 0.5}, "gaps": []},
            {"needs": None, "mood_residue": {"secret": 0.1},
             "gaps": []},
            {"needs": None, "mood_fast": {"secret": 0.1}, "gaps": []},
            {"needs": None, "dominant_need": "secret", "gaps": []},
            {"needs": None, "gaps": ["secret-gap"]},
            {"needs": None, "house": {"sensorium": {"secret": 0.1}},
             "gaps": []},
            {"needs": None, "house": {"location": "my private room"},
             "gaps": []},
            {"needs": None, "house": {"present_others": ["Jay R"]},
             "gaps": []},
            {"needs": None, "contact_gap_ticks": {"Jay R": 3},
             "gaps": []}):
        with pytest.raises(ValueError):
            validate_external(external)
    ok = validate_external({
        "needs": {"loneliness": 0.8}, "dominant_need": "loneliness",
        "mood_residue": {"attachment": 0.1},
        "house": {"location": "study", "present_others": ["jay"],
                  "sensorium": {"light": 0.6}},
        "contact_gap_ticks": {"jay": 3},
        "gaps": ["mood-unavailable"]})
    assert ok["dominant_need"] == "loneliness"


def test_snapshot_unknown_keys_dropped_with_gap():
    state = {"engine": {"tick": 10,
                        "needs": {"loneliness": 0.5, "secret": 0.9},
                        "relationships": {"Jay R": {
                            "last_contact_tick": 1}},
                        "location": "my private room",
                        "present_others": ["Jay R"],
                        "sensorium": {"light": 0.5, "secret": 0.1}}}
    ext = build_snapshot(state=state, mood_pair=({"secret": 0.1}, {}),
                         now=NOW)["external"]
    assert ext["needs"] == {"loneliness": 0.5}
    assert ext["house"]["sensorium"] == {"light": 0.5}
    assert ext["house"]["location"] is None
    assert ext["house"]["present_others"] is None
    assert ext["contact_gap_ticks"] == {}
    assert ext["mood_residue"] == {}
    assert "secret" not in repr(ext)
    # The degraded snapshot still passes the write gate.
    validate_external(ext)


def test_house_fish_scanner_duplicate_and_trailing_refuse(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(
        '{"fish": {"hunger": 1, "alive": true},'
        ' "fish": {"hunger": 9999, "alive": false}}',
        encoding="utf-8")
    with pytest.raises(ValueError):
        cli._read_house_fish(path)
    path.write_text(
        '{"fish": {"hunger": 1, "alive": true}, "diary": [}',
        encoding="utf-8")
    with pytest.raises(ValueError):
        cli._read_house_fish(path)
    # Well-formed trailing sections after fish are fine.
    path.write_text(
        '{"fish": {"hunger": 1, "alive": true},'
        ' "diary": [{"text": "x"}], "room": "study"}',
        encoding="utf-8")
    assert cli._read_house_fish(path)["fish"]["hunger"] == 1


def test_variable_led_needs_minimum_present_when_present(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    _sample(ledger, labels=("lonely",), needs={"loneliness": 0.9})
    for _ in range(5):
        _sample(ledger, labels=("content",),
                needs={"loneliness": 0.9, "satisfaction": 0.8})
    ch = [c for c in alignment_report(ledger.entries())["channels"]
          if c["label"] == "lonely"][0]
    assert ch["classification"] == "insufficient-data"
