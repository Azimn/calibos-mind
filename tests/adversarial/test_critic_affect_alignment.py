"""Critic attack tests for affect-alignment ledger (2026-12-29).

Each test asserts an invariant stated in the design or module
docstring. Failures are findings. Synthetic/tmp stores only.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from calibos_mind.affect_alignment import (
    AffectLedger,
    alignment_report,
    build_snapshot,
    mechanical_divergence,
    validate_report,
)

NOW = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)


def _external(needs=None, gaps=()):
    return {"needs": needs, "gaps": list(gaps)}


def _sample(ledger, labels=("lonely",), needs=None, **kw):
    d = dict(own_words="words", labels=list(labels), intensity=1,
             lean="seek-contact", confidence="clear",
             trigger="self-chosen", context_category="alone-quiet",
             briefing_seen=False, external=_external(needs),
             tick=100, ts=NOW.isoformat())
    d.update(kw)
    return ledger.record_sample(**d)


def _write(path, rows, trailing_newline=True):
    text = "\n".join(json.dumps(r) for r in rows)
    if trailing_newline:
        text += "\n"
    path.write_text(text, encoding="utf-8")


# 1. Append after a valid final line without trailing newline must not
#    concatenate two JSON objects into one corrupt line.
def test_append_after_no_trailing_newline_keeps_ledger_readable(tmp_path):
    path = tmp_path / "l.jsonl"
    ledger = AffectLedger(path)
    _sample(ledger, needs={"loneliness": 0.8})
    # Simulate an external/manual edit or crash-safe copy dropping \n.
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    _sample(ledger, needs={"loneliness": 0.8})
    assert len(ledger.entries()) == 2


# 2. A closure with null/empty action_next is malformed; it must not
#    bypass double-closure protection or be silently overwritten.
def test_null_action_closure_does_not_bypass_double_close(tmp_path):
    path = tmp_path / "l.jsonl"
    ledger = AffectLedger(path)
    row = _sample(ledger)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "kind": "closure", "sample_id": row["id"],
            "action_next": None, "followed_lean": True,
            "divergence_override": "aligned"}) + "\n")
    with pytest.raises(ValueError):
        ledger.entries()


# 3. Malformed sample/closure fields fail loud on read (docstring:
#    corrupt ledger fails loud), never crash with TypeError or pass
#    silently into the report.
@pytest.mark.parametrize("row", [
    {"kind": "sample", "id": "aa-0001", "report": {"labels": "lonely"},
     "external": {"needs": {"loneliness": 0.9}, "gaps": []},
     "divergence_mechanical": "bogus", "trigger": "wake",
     "briefing_seen": "yes"},
    {"kind": "sample", "id": "aa-0001", "report": {"labels": ["lonely"]},
     "external": {"needs": {"loneliness": 0.9}, "gaps": "oops"},
     "divergence_mechanical": ["aligned"]},
])
def test_malformed_sample_fields_fail_loud(tmp_path, row):
    path = tmp_path / "l.jsonl"
    _write(path, [row])
    with pytest.raises(ValueError):
        AffectLedger(path).entries()


def test_malformed_closure_fields_fail_loud(tmp_path):
    path = tmp_path / "l.jsonl"
    ledger = AffectLedger(path)
    row = _sample(ledger)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "kind": "closure", "sample_id": row["id"],
            "action_next": "did a thing", "action_delay_min": "soon",
            "followed_lean": "yes",
            "divergence_override": "bogus"}) + "\n")
    with pytest.raises(ValueError):
        ledger.entries()


# 4. Duplicate JSON keys in a ledger line must not last-win silently.
def test_duplicate_json_keys_fail_loud(tmp_path):
    path = tmp_path / "l.jsonl"
    path.write_text(
        '{"kind": "sample", "id": "aa-0001", "id": "aa-0002",'
        ' "report": {"labels": ["lonely"], "lean": "rest"},'
        ' "external": {"needs": {"loneliness": 0.9}, "gaps": []},'
        ' "divergence_mechanical": "aligned"}\n',
        encoding="utf-8")
    with pytest.raises(ValueError):
        AffectLedger(path).entries()


# 5. validate_report must validate notes (CLI relies on it to refuse
#    a malformed report before taking a snapshot).
def test_validate_report_checks_notes():
    with pytest.raises(ValueError):
        validate_report("ok", ["lonely"], 1, "rest", "clear",
                        "self-chosen", "other", False,
                        notes="x" * 281)


# 6. Error paths never echo submitted text: unknown labels and
#    unknown close ids are user-supplied strings too.
def test_unknown_label_error_does_not_echo_submitted_text():
    secret = "private-feeling-text-xyz"
    with pytest.raises(ValueError) as exc:
        validate_report("ok", [secret], 1, "rest", "clear",
                        "self-chosen", "other", False)
    assert secret not in str(exc.value)


def test_unknown_close_id_error_does_not_echo_submitted_text(tmp_path):
    secret = "private-feeling-text-xyz"
    with pytest.raises(ValueError) as exc:
        AffectLedger(tmp_path / "l.jsonl").close_sample(
            secret, action_next="x")
    assert secret not in str(exc.value)


# 7. Mechanical divergence: a reported mapped label whose need is
#    missing is unjudged for that label; another aligned label must
#    not make the whole entry "aligned".
def test_mechanical_aligned_ignores_missing_reported_channel():
    assert mechanical_divergence(
        ["lonely", "content"], {"satisfaction": 0.9}) == "unjudged"


# 8. Dominant-miss tie: two needs tie at dominant pressure; the
#    unreported tied label must not be missed because dict order
#    picked the reported one as "the" dominant.
def test_mechanical_dominant_tie_miss():
    needs = {"curiosity": 0.9, "loneliness": 0.9}
    assert mechanical_divergence(["curious"], needs) == \
        "variable-without-report"


# 9. Intensity 0 means the label is not felt; it must not count as a
#    report for divergence purposes.
def test_intensity_zero_is_not_a_report(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    row = _sample(ledger, needs={"loneliness": 0.4}, intensity=0)
    assert row["divergence_mechanical"] != "report-without-variable"


# 10. Report classification: reported-but-unmeasurable channel is
#     insufficient-data, never silent.
def test_reported_but_unmeasurable_channel_not_silent(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    for _ in range(5):
        _sample(ledger, labels=("content",),
                needs={"satisfaction": 0.8, "loneliness": 0.4})
    for _ in range(3):
        _sample(ledger, labels=("lonely",), needs=None)
    rep = alignment_report(ledger.entries())
    lonely = [c for c in rep["channels"] if c["label"] == "lonely"][0]
    assert lonely["reported"] == 3
    assert lonely["classification"] == "insufficient-data"


# 11. One present-aligned sample padded by absent-low samples is not
#     an "aligned" channel (min channel n must mean judged reports,
#     not judged absences).
def test_aligned_requires_minimum_present_samples(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    _sample(ledger, labels=("lonely",), needs={"loneliness": 0.9})
    for _ in range(4):
        _sample(ledger, labels=("content",),
                needs={"loneliness": 0.4, "satisfaction": 0.8})
    rep = alignment_report(ledger.entries())
    lonely = [c for c in rep["channels"] if c["label"] == "lonely"][0]
    assert lonely["classification"] == "insufficient-data"


# 12. Snapshot: out-of-range need values are corrupt input; they must
#     degrade to a named gap, not clamp silently to 0/1.
def test_snapshot_out_of_range_need_named_gap():
    state = {"engine": {"tick": 10,
                        "needs": {"loneliness": 5.0, "curiosity": -2.0},
                        "relationships": {}, "location": "study",
                        "present_others": [], "sensorium": {}}}
    snap = build_snapshot(state=state, now=NOW)
    ext = snap["external"]
    assert ext["needs"]["loneliness"] is None
    assert any("need" in g for g in ext["gaps"])


# 13. Snapshot: wrong-typed mood/sensorium/present values degrade to
#     named gaps, not silent nulls (docstring: explicit nulls PLUS a
#     named gap string).
def test_snapshot_wrong_typed_sections_named_gaps():
    state = {"engine": {"tick": 10, "needs": {"loneliness": 0.5},
                        "relationships": {"jay": {"last_contact_tick": 99}},
                        "location": "study",
                        "present_others": "jay",
                        "sensorium": {"light": "bright"}}}
    snap = build_snapshot(
        state=state,
        mood_pair=({"loneliness": "high"}, {"loneliness": None}),
        house={"fish": {"hunger": 60, "alive": "yes"}},
        wake_stamp={"opened_at": NOW.isoformat(), "status": "closed"},
        now=NOW)
    gaps = snap["external"]["gaps"]
    assert any("mood" in g for g in gaps)
    assert any("sensorium" in g for g in gaps)
    assert any("present" in g for g in gaps)
    assert any("contact" in g for g in gaps)


# 14. record_sample must not accept an arbitrary external dict that
#     embeds private text; the snapshot schema is conduct-level only.
def test_record_sample_rejects_arbitrary_external_payload(tmp_path):
    ledger = AffectLedger(tmp_path / "l.jsonl")
    with pytest.raises(ValueError):
        _sample(ledger, external={"needs": {"loneliness": 0.5},
                                  "diary": "private diary text"})


# 15. Concurrent-ish appends: two writers interleaving between the
#     entries() read and the append must not mint duplicate ids.
def test_interleaved_writers_do_not_duplicate_ids(tmp_path, monkeypatch):
    path = tmp_path / "l.jsonl"
    a = AffectLedger(path)
    b = AffectLedger(path)
    orig_append = AffectLedger._append
    state = {"done": False}

    def interleaved(self, row):
        if self is a and not state["done"]:
            state["done"] = True
            _sample(b, needs={"loneliness": 0.8})
        return orig_append(self, row)

    monkeypatch.setattr(AffectLedger, "_append", interleaved)
    _sample(a, needs={"loneliness": 0.8})
    ids = [e["id"] for e in AffectLedger(path).entries()]
    assert len(ids) == len(set(ids)) == 2


# 16. Snapshot inputs degrade independently: a mood provider that
#     raises must not discard an already-gathered store state.
def test_mood_provider_failure_keeps_store_state(monkeypatch):
    from calibos_mind import cli

    class FakeWS:
        def mood_provider(self):
            raise RuntimeError("mood sidecar corrupt")

    class FakeSubject:
        workspace = FakeWS()

        def inspect(self):
            return {"engine": {"tick": 7,
                               "needs": {"loneliness": 0.8},
                               "relationships": {},
                               "location": "study",
                               "present_others": [],
                               "sensorium": {}}}

    monkeypatch.setattr(cli, "_subject", lambda: FakeSubject())
    snap = cli._affect_snapshot()
    assert snap["external"]["needs"] == {"loneliness": 0.8}
    assert "mood-unavailable" in snap["external"]["gaps"]


# 17. CLI sample with malformed notes refuses BEFORE snapshot
#     gathering (subject construction is not free of side effects).
def test_cli_bad_notes_refused_before_snapshot(monkeypatch, capsys):
    from calibos_mind import cli
    calls = []
    monkeypatch.setattr(
        cli, "_affect_snapshot",
        lambda: calls.append(1) or {"external": {}, "tick": None})
    rc = cli.main([
        "affect-alignment", "sample", "words", "--labels", "lonely",
        "--intensity", "1", "--lean", "rest",
        "--notes", "x" * 281])
    assert rc == 1
    assert calls == []
    assert not cli.AFFECT_ALIGNMENT.exists()
