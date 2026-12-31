"""Tests for the humor audit instrument (Domain 33).

Spec: goals/calibos-autonomous-mind-operation/hidden_files/
humor-spec-2026-12-31.md (2026-12-31).
All fixtures on /tmp synthetic stores via the conftest autouse
redirect — the live store is never touched. No monkeypatch undo
anywhere (it would revert the conftest live-store redirect).

The instrument: calibos_mind/humor.py — a read-only history-trace
audit over three channels (humor-family marker concepts in
records, partner specificity via relationship familiarity,
comic-preference state), each mechanically classified, summary
counts by class, never a humor score, and never a claim of humor,
amusement, or consciousness.

Fitness under test:
  1. Seeded records/preferences/relationships -> every number and
     classification exact, incl per-term counts, source and
     generated_by breakdowns summing to the marker total,
     first/last/span, last-100 boundary; agreement with agency
     generated_by classes and idiosyncrasy/pathdependence
     familiarity distinctness on the same seed.
  2. Every lexicon alternative matches its target directly;
     canaries (humorousness, pun inside other words, ...) do not.
  3. Boundaries: trace present/absent, fresh defined nothing
     minted; identical-template/differentiated/single/none;
     comic-preference present/absent/none.
  4. Malformed inputs (missing sections, wrong types,
     bool-as-number, non-finite incl extra fields, duplicate
     JSON keys, future ticks, non-string relationship keys,
     huge-int familiarity) -> ValueError before any line; CLI
     zero stdout, no writes.
  5. Private text (concepts, preference keys, relationship
     names) never rendered or carried, including in errors.
  6. Read-only byte-identical, no .tmp; dream isolation;
     determinism / order independence.
  7. --help lists humor; exactly one cmd definition and one
     parser registration (shadowing genome).
  8. Full suite green (run separately).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import math
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.agency import CLASSES, _classify as agency_classify
from calibos_mind.humor import (
    LEXICON,
    _matching_terms,
    format_humor_report,
    humor_report,
    validate_raw_payload,
)
from calibos_mind.idiosyncrasy import _canonical_distinct_values
from calibos_mind.relationships import relationships_report

ZXQ = "ZXQPRIVATE"


# -- fixtures ---------------------------------------------------------------

def _record(rid, tick=100, source="thought", generated_by="cognition",
            concepts=()):
    return {"id": rid, "tick": tick, "source": source,
            "first_person": f"{ZXQ} record {rid} text.",
            "generated_by": generated_by,
            "concepts": list(concepts)}


def _pref(key, target, learned, tick=100):
    return {"key": key, "target": target, "valence": 0.5,
            "confidence": 0.5, "learned": learned,
            "updated_tick": tick}


def _seeded_records():
    return [
        _record("r0", tick=10, source="thought",
                generated_by="voluntary",
                concepts=["humor", "shared"]),
        _record("r1", tick=50, source="thought",
                generated_by="answered:p1@50",
                concepts=["funny", "joke"]),
        # Canaries only: no marker, despite the substrings.
        _record("r2", tick=100, source="memory",
                generated_by="cognition",
                concepts=["humorousness", "punch"]),
        _record("r3", tick=101, source="social",
                generated_by=None,
                concepts=["laughter", "Humor"]),
        _record("r4", tick=150, source=f"{ZXQ}-source",
                generated_by=f"{ZXQ}-stamp",
                concepts=["pun", "pun"]),
        _record("r5", tick=200, source="perception",
                generated_by="cartridge", concepts=["garden"]),
        _record("r6", tick=120, source="thought",
                generated_by="voluntary:inspection",
                concepts=["shared-humor", "humor_family"]),
    ]


def _seeded_preferences():
    return {
        "learned:humor": _pref("learned:humor", "humor", True),
        "learned:garden": _pref("learned:garden", "garden", True),
        "comic-timing": _pref("comic-timing", "timing", False),
        "quiet": _pref("quiet", "quiet", False),
    }


def _seeded_relationships():
    return {
        f"{ZXQ}-alice": {"familiarity": 0.055,
                         "last_contact_tick": 190},
        "bob": {"familiarity": 0.055, "last_contact_tick": 180},
        "carol": {"familiarity": 0.5, "last_contact_tick": 200},
    }


def _state(records=None, preferences=None, relationships=None,
           tick=200):
    return {
        "config": {"activation_threshold": 0.8,
                   "inner_ear": True},
        "workspace": {
            "records": (_seeded_records() if records is None
                        else records),
            "sequence": 7,
        },
        "engine": {
            "tick": tick,
            "preferences": (_seeded_preferences()
                            if preferences is None
                            else preferences),
            "relationships": (_seeded_relationships()
                              if relationships is None
                              else relationships),
        },
    }


def _run(func, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = func(args)
    return rc, buf.getvalue()


# -- lexicon inventory (dead-regex-branch genome) ----------------------------

def test_lexicon_exact_and_every_term_matches_its_target():
    assert LEXICON == (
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
    for term in LEXICON:
        # The term alone matches exactly itself — no dead branch,
        # no term shadowed by a longer/shorter neighbour.
        assert _matching_terms(term) == (term,), term
        assert _matching_terms(term.upper()) == (term,), term
        # Hyphen/underscore/colon separate; the boundary is
        # letter/digit adjacency, not \b.
        assert _matching_terms(f"shared-{term}") == (term,), term
        assert _matching_terms(f"{term}_family") == (term,), term
        assert _matching_terms(f"learned:{term}") == (term,), term
        assert _matching_terms(f"a {term}'s b") == (term,), term


def test_lexicon_canaries_do_not_match():
    for canary in (
            "humorousness", "punch", "spun", "punish", "pun2",
            "2pun", "with", "witness", "funnybone", "jokester",
            "laughterhouse", "comical", "bantering", "teaser",
            "garden", "quiet", "shared", "timing"):
        assert _matching_terms(canary) == (), canary


# -- seeded exactness + agreement -------------------------------------------

def test_seeded_exact_numbers_and_classifications():
    rep = humor_report(_state())
    assert rep["tick"] == 200
    assert rep["lexicon"] == list(LEXICON)

    marker = rep["marker_trace"]
    assert marker["classification"] == "trace-present"
    assert marker["records_total"] == 7
    assert marker["marker_records"] == 5
    assert marker["empty"] is False
    expected_terms = {term: 0 for term in LEXICON}
    expected_terms.update({"humor": 3, "funny": 1, "joke": 1,
                           "laughter": 1, "pun": 1})
    assert marker["per_term"] == expected_terms
    assert marker["by_source"] == {
        "thought": 3, "memory": 0, "perception": 0,
        "temporal": 0, "interoception": 0, "social": 1,
        "other": 1,
    }
    assert sum(marker["by_source"].values()) == 5
    expected_classes = {name: 0 for name in CLASSES}
    expected_classes.update({"voluntary": 2, "answered": 1,
                             "(none)": 1, "other": 1})
    assert marker["by_generated_by"] == expected_classes
    assert sum(marker["by_generated_by"].values()) == 5
    assert marker["first_marker_tick"] == 10
    assert marker["last_marker_tick"] == 150
    assert marker["span_ticks"] == 140
    assert marker["window_ticks"] == 100
    assert marker["marker_records_last_window"] == 3

    partner = rep["partner_specificity"]
    assert partner["classification"] == "differentiated"
    assert partner["count"] == 3
    assert partner["distinct_familiarity_count"] == 2
    assert partner["familiarity_values"] == [0.055, 0.5]

    pref = rep["comic_preference"]
    assert pref["classification"] == "comic-preference-present"
    assert pref["total"] == 4
    assert pref["learned"] == 2
    assert pref["authored"] == 2
    assert pref["comic_matching"] == 2
    assert pref["comic_learned"] == 1
    assert pref["comic_authored"] == 1

    assert rep["summary"]["channels"] == {
        "marker_trace": "trace-present",
        "partner_specificity": "differentiated",
        "comic_preference": "comic-preference-present",
    }
    text = format_humor_report(rep)
    assert "not a humor score" in text
    assert "gaps (unmeasured, not passed):" in text
    assert "5 marker records of 7 records" in text
    assert "marker trace-present 1, trace-absent 0" in text
    assert "partner identical-template 0, differentiated 1, " \
        "single 0, none 0" in text
    assert "preference comic-preference-present 1, " \
        "no-comic-preference 0, no-preferences 0" in text
    assert ZXQ not in text
    assert ZXQ not in repr(rep)


def test_agreement_with_agency_and_familiarity_instruments():
    state = _state()
    rep = humor_report(state)
    # Agency generated_by classes over the same marker records.
    marker_stamps = ["voluntary", "answered:p1@50", None,
                     f"{ZXQ}-stamp", "voluntary:inspection"]
    expected = {name: 0 for name in CLASSES}
    for stamp in marker_stamps:
        expected[agency_classify(stamp)] += 1
    assert rep["marker_trace"]["by_generated_by"] == expected
    # Idiosyncrasy canonical distinct values and pathdependence's
    # exact-set distinct count over the same relationships.
    rows = relationships_report(state)["rows"]
    assert rep["partner_specificity"]["familiarity_values"] == \
        _canonical_distinct_values(
            row["familiarity"] for row in rows)
    assert rep["partner_specificity"][
        "distinct_familiarity_count"] == len(
            {row["familiarity"] for row in rows})


def test_last_100_window_boundary():
    records = [
        _record("edge-out", tick=100, concepts=["humor"]),
        _record("edge-in", tick=101, concepts=["humor"]),
        _record("now", tick=200, concepts=["joke"]),
    ]
    rep = humor_report(_state(records, preferences={},
                              relationships={}))
    marker = rep["marker_trace"]
    assert marker["marker_records"] == 3
    # Window is (tick - 100, tick]: tick 100 is out, 101 in.
    assert marker["marker_records_last_window"] == 2
    assert marker["first_marker_tick"] == 100
    assert marker["last_marker_tick"] == 200
    assert marker["span_ticks"] == 100


# -- channel boundaries -----------------------------------------------------

def test_trace_absent_measured_and_fresh_vacuous():
    records = [_record("r0", tick=10, concepts=["garden"]),
               _record("r1", tick=20, concepts=[])]
    rep = humor_report(_state(records, preferences={},
                              relationships={}))
    marker = rep["marker_trace"]
    assert marker["classification"] == "trace-absent"
    assert marker["marker_records"] == 0
    assert marker["records_total"] == 2
    assert marker["empty"] is False
    assert marker["first_marker_tick"] is None
    assert marker["last_marker_tick"] is None
    assert marker["span_ticks"] is None
    assert marker["marker_records_last_window"] == 0
    text = format_humor_report(rep)
    assert "0 marker records of 2 records (measured)" in text
    assert "undefined-as-absent" in text

    # Fresh/empty: defined, named vacuous, nothing minted.
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rep = humor_report(_state([], preferences={},
                              relationships={}, tick=0))
    assert rep["marker_trace"]["classification"] == "trace-absent"
    assert rep["marker_trace"]["empty"] is True
    assert rep["partner_specificity"]["classification"] == "none"
    assert rep["comic_preference"]["classification"] == \
        "no-preferences"
    text = format_humor_report(rep)
    assert "empty store, nothing minted" in text
    assert "vacuously" in text
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before


def test_partner_classifications_and_exact_familiarity():
    def partner(rels):
        return humor_report(_state(
            [], preferences={}, relationships=rels)
        )["partner_specificity"]

    assert partner({})["classification"] == "none"
    assert partner({})["distinct_familiarity_count"] == 0
    assert partner({})["familiarity_values"] == []

    single = partner({"a": {"familiarity": 0.25,
                            "last_contact_tick": 1}})
    assert single["classification"] == "single"
    assert single["familiarity_values"] == [0.25]

    identical = partner({
        "a": {"familiarity": 0.055, "last_contact_tick": 1},
        "b": {"familiarity": 0.055, "last_contact_tick": 2},
    })
    assert identical["classification"] == "identical-template"
    assert identical["distinct_familiarity_count"] == 1

    # Exact large ints never collapse through float().
    large = partner({
        "a": {"familiarity": 2 ** 60, "last_contact_tick": 1},
        "b": {"familiarity": 2 ** 60 + 1,
              "last_contact_tick": 2},
    })
    assert large["classification"] == "differentiated"
    assert large["distinct_familiarity_count"] == 2
    assert large["familiarity_values"] == [2 ** 60, 2 ** 60 + 1]

    # Numerically equal int/float collapse by equality, with a
    # canonical representative regardless of which holder has
    # which spelling.
    for rels in (
            {"a": {"familiarity": 1, "last_contact_tick": 1},
             "b": {"familiarity": 1.0, "last_contact_tick": 2}},
            {"a": {"familiarity": 1.0, "last_contact_tick": 1},
             "b": {"familiarity": 1, "last_contact_tick": 2}}):
        equal = partner(rels)
        assert equal["classification"] == "identical-template"
        assert equal["familiarity_values"] == [1]
    signed_zero = partner({
        "a": {"familiarity": -0.0, "last_contact_tick": 1},
        "b": {"familiarity": 0.0, "last_contact_tick": 2},
    })
    assert signed_zero["familiarity_values"] == [0.0]
    assert repr(signed_zero["familiarity_values"][0]) == "0.0"


def test_comic_preference_classifications():
    def pref(prefs):
        return humor_report(_state(
            [], preferences=prefs, relationships={})
        )["comic_preference"]

    none = pref({})
    assert none["classification"] == "no-preferences"
    assert none["total"] == 0
    assert none["comic_matching"] == 0

    absent = pref({
        "learned:garden": _pref("learned:garden", "garden", True),
        "quiet": _pref("quiet", "quiet", False),
    })
    assert absent["classification"] == "no-comic-preference"
    assert absent["total"] == 2
    assert absent["comic_matching"] == 0

    # Match by target tag alone (authored key carries no term),
    # and by learned key/target coherence.
    present = pref({
        "timing": _pref("timing", "comedy", False),
        "learned:pun": _pref("learned:pun", "pun", True),
        "learned:garden": _pref("learned:garden", "garden", True),
    })
    assert present["classification"] == \
        "comic-preference-present"
    assert present["comic_matching"] == 2
    assert present["comic_authored"] == 1
    assert present["comic_learned"] == 1

    # Canary tags do not count as comic preferences.
    canary = pref({
        "learned:punch": _pref("learned:punch", "punch", True),
    })
    assert canary["classification"] == "no-comic-preference"
    assert canary["comic_matching"] == 0


def test_gap_lines_always_present_no_claim():
    for rep in (humor_report(_state()),
                humor_report(_state([], preferences={},
                                    relationships={},
                                    tick=0))):
        text = format_humor_report(rep)
        assert "prompted vs unprompted humor is not recorded" \
            in text
        assert "partner response is not recorded" in text
        assert "laughter, callback, and misfire" in text
        assert "renderer-generated wordplay vs history-shaped" \
            in text
        assert "paraphrase / renderer-substitution robustness " \
            "is untested" in text
        assert "no longitudinal probe has been run" in text
        assert "without restating the setup" in text
        assert "marker presence is lexicon bookkeeping, not " \
            "amusement" in text
        assert "no humor, amusement, or consciousness claim" \
            in text
        assert "joke generation is not installed or rewarded" \
            in text
        assert "wit, laughter, and comic quality are not " \
            "criteria" in text


# -- malformed inputs -------------------------------------------------------

def test_malformed_state_raises_sanitized():
    def bad(state):
        with pytest.raises(ValueError) as exc:
            humor_report(state)
        assert ZXQ not in str(exc.value)
        assert exc.value.__cause__ is None
        assert exc.value.__context__ is None

    bad(None)
    bad([])
    bad("state")
    for section in ("config", "workspace", "engine"):
        state = _state()
        del state[section]
        bad(state)
    state = _state()
    state["workspace"]["records"] = {"r0": {}}
    bad(state)
    state = _state()
    del state["engine"]["tick"]
    bad(state)
    for tick in (True, math.inf, math.nan, -1, 10 ** 30, [ZXQ],
                 "200"):
        state = _state()
        state["engine"]["tick"] = tick
        bad(state)
    # Non-finite / absurd values in unread extra fields.
    state = _state()
    state["unread"] = math.nan
    bad(state)
    state = _state()
    state["unread"] = {"nested": [10 ** 30]}
    bad(state)
    state = _state()
    state["engine"]["unread"] = math.inf
    bad(state)
    # Missing read sections are corruption, not absence.
    for section in ("preferences", "relationships"):
        state = _state()
        del state["engine"][section]
        bad(state)
        state = _state()
        state["engine"][section] = []
        bad(state)


def test_malformed_records_raise_sanitized():
    def bad(mutate):
        state = _state()
        mutate(state["workspace"]["records"])
        with pytest.raises(ValueError) as exc:
            humor_report(state)
        assert ZXQ not in str(exc.value)

    bad(lambda rs: rs[0].update(first_person=[ZXQ]))
    bad(lambda rs: rs[0].pop("id"))
    bad(lambda rs: rs[1].update(id="r0"))  # duplicate id
    bad(lambda rs: rs[0].update(tick=201))  # future tick
    bad(lambda rs: rs[0].update(tick=True))
    bad(lambda rs: rs[0].update(tick=[ZXQ]))
    bad(lambda rs: rs[0].update(source=""))
    bad(lambda rs: rs[0].update(source="   "))
    bad(lambda rs: rs[0].update(source=123))
    bad(lambda rs: rs[0].pop("source"))
    bad(lambda rs: rs[0].update(generated_by="Cartridge"))
    bad(lambda rs: rs[0].update(generated_by=""))
    bad(lambda rs: rs[0].update(generated_by=[ZXQ]))
    bad(lambda rs: rs[0].update(concepts="humor"))
    bad(lambda rs: rs[0].update(concepts=[123]))
    bad(lambda rs: rs[0].update(concepts=[[ZXQ]]))
    bad(lambda rs: rs[0].update(concepts=None))
    bad(lambda rs: rs[0].update(unknown_field=ZXQ))
    bad(lambda rs: rs.append("not-a-record"))

    # Legacy record missing the defaulted concepts field reads
    # as no concepts, exactly as the loader counts it.
    state = _state()
    for record in state["workspace"]["records"]:
        record.pop("concepts", None)
    rep = humor_report(state)
    assert rep["marker_trace"]["marker_records"] == 0
    assert rep["marker_trace"]["classification"] == \
        "trace-absent"


def test_malformed_preferences_and_relationships_raise():
    def bad(mutate):
        state = _state()
        mutate(state)
        with pytest.raises(ValueError) as exc:
            humor_report(state)
        assert ZXQ not in str(exc.value)

    def pref_mutate(fn):
        return lambda state: fn(
            state["engine"]["preferences"]["learned:humor"])

    bad(pref_mutate(lambda p: p.update(valence=True)))
    bad(pref_mutate(lambda p: p.update(valence=math.nan)))
    bad(pref_mutate(lambda p: p.update(confidence=math.inf)))
    bad(pref_mutate(lambda p: p.update(updated_tick=201)))
    bad(pref_mutate(lambda p: p.update(updated_tick=True)))
    bad(pref_mutate(lambda p: p.update(learned="yes")))
    bad(pref_mutate(lambda p: p.update(key=f"{ZXQ}-key")))
    bad(pref_mutate(lambda p: p.update(target=f"{ZXQ}-tag")))
    bad(pref_mutate(lambda p: p.pop("target")))
    bad(lambda state: state["engine"]["preferences"].update(
        {1: _pref("x", "x", False)}))
    bad(lambda state: state["engine"]["preferences"].update(
        {f"{ZXQ}-pref": [ZXQ]}))

    def rel_mutate(fn):
        return lambda state: fn(
            state["engine"]["relationships"][f"{ZXQ}-alice"])

    bad(rel_mutate(lambda r: r.update(familiarity=True)))
    bad(rel_mutate(lambda r: r.update(familiarity=math.nan)))
    bad(rel_mutate(lambda r: r.update(familiarity=math.inf)))
    bad(rel_mutate(lambda r: r.update(familiarity=10 ** 30)))
    bad(rel_mutate(lambda r: r.update(familiarity="0.5")))
    bad(rel_mutate(lambda r: r.pop("familiarity")))
    bad(rel_mutate(lambda r: r.update(last_contact_tick=201)))
    bad(rel_mutate(lambda r: r.update(last_contact_tick=True)))
    bad(rel_mutate(lambda r: r.update(last_contact_tick=-1)))
    # Non-string relationship key beside string keys.
    bad(lambda state: state["engine"]["relationships"].update(
        {1: {"familiarity": 0.1, "last_contact_tick": 1}}))
    bad(lambda state: state["engine"]["relationships"].update(
        {f"{ZXQ}-rel": [ZXQ]}))


def test_validate_raw_payload_requires_writer_sections():
    # The in-memory report is channel-scoped; the persisted
    # payload must carry every writer section, so the minimal
    # synthetic snapshot is refused on the raw-payload path
    # (vulnerability pattern) rather than loader-repaired.
    with pytest.raises(ValueError):
        validate_raw_payload(_state())
    with pytest.raises(ValueError):
        validate_raw_payload(None)


# -- determinism / dream isolation (pure) -----------------------------------

def test_determinism_and_order_independence():
    rep1 = humor_report(_state())
    state = _state()
    state["workspace"]["records"] = list(reversed(
        state["workspace"]["records"]))
    state["engine"]["preferences"] = dict(reversed(list(
        state["engine"]["preferences"].items())))
    state["engine"]["relationships"] = dict(reversed(list(
        state["engine"]["relationships"].items())))
    rep2 = humor_report(state)
    assert rep1 == rep2
    assert format_humor_report(rep1) == format_humor_report(rep2)
    assert humor_report(copy.deepcopy(_state())) == rep1


def test_dream_record_moves_only_marker_channel():
    rep1 = humor_report(_state())
    state = _state()
    state["workspace"]["records"].append(
        _record("dream-1", tick=200, source="dream",
                generated_by="dream-derived",
                concepts=["dream"]))
    rep2 = humor_report(state)
    assert rep2["marker_trace"]["records_total"] == \
        rep1["marker_trace"]["records_total"] + 1
    assert rep2["marker_trace"]["marker_records"] == \
        rep1["marker_trace"]["marker_records"]
    assert rep2["partner_specificity"] == \
        rep1["partner_specificity"]
    assert rep2["comic_preference"] == rep1["comic_preference"]

    # A dream record carrying a marker moves the marker channel
    # by exactly its own marker, nothing else.
    state["workspace"]["records"].append(
        _record("dream-2", tick=200, source="dream",
                generated_by="dream-derived",
                concepts=["giggle"]))
    rep3 = humor_report(state)
    assert rep3["marker_trace"]["marker_records"] == \
        rep1["marker_trace"]["marker_records"] + 1
    assert rep3["marker_trace"]["per_term"]["giggle"] == 1
    assert rep3["partner_specificity"] == \
        rep1["partner_specificity"]
    assert rep3["comic_preference"] == rep1["comic_preference"]


# -- CLI tests (synthetic stores via the conftest fixture) ------------------

def _corrupt_payload(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def test_cli_fresh_store_report_nothing_minted():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent
    before = {str(p.relative_to(root)) for p in root.rglob("*")
              if p.is_file()}
    rc, out = _run(cli.cmd_humor, argparse.Namespace())
    assert rc == 0, out
    assert "humor (tick 0) — read-only" in out, out
    assert "marker trace [" in out, out
    assert "partner specificity [" in out, out
    assert "comic-preference state [" in out, out
    assert "not a humor score" in out, out
    assert "gaps (unmeasured, not passed):" in out, out
    after = {str(p.relative_to(root)) for p in root.rglob("*")
             if p.is_file()}
    assert after == before, "fresh-store report minted a file!"


def test_cli_read_only_sweep_and_determinism():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    root = Path(cli.DB).parent

    def snapshot():
        # Every file byte-identical except mind.db itself:
        # subject construction rewrites the payload row with
        # identical content (CLI-construction genome item), so
        # the store is scoped to payload content below.
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}

    def payload():
        return json.dumps(cli._subject().inspect(),
                          sort_keys=True).encode("utf-8")

    before_files, before_payload = snapshot(), payload()
    rc1, out1 = _run(cli.cmd_humor, argparse.Namespace())
    rc2, out2 = _run(cli.cmd_humor, argparse.Namespace())
    assert rc1 == 0 and rc2 == 0
    assert out1 == out2, \
        "identical state must give byte-identical text"
    assert payload() == before_payload, "report wrote the store!"
    assert snapshot() == before_files, "report wrote/created a file!"
    assert not [p for p in root.rglob("*.tmp")], "tmp shadow left!"


def test_cli_malformed_zero_stdout_no_writes():
    def assert_refused():
        root = Path(cli.DB).parent
        before = {str(p.relative_to(root)): p.read_bytes()
                  for p in sorted(root.rglob("*")) if p.is_file()}
        buf = io.StringIO()
        with redirect_stdout(buf), pytest.raises(ValueError) as exc:
            cli.cmd_humor(argparse.Namespace())
        assert buf.getvalue() == "", buf.getvalue()
        assert ZXQ not in str(exc.value)
        after = {str(p.relative_to(root)): p.read_bytes()
                 for p in sorted(root.rglob("*")) if p.is_file()}
        assert after == before, "malformed run wrote a file!"

    # Missing workspace section in the raw payload (loader would
    # default/rebuild it).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(lambda p: p.pop("workspace"))
    assert_refused()
    # Missing preferences section (a read channel).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(
        lambda p: p["engine"].pop("preferences"))
    assert_refused()
    # Missing relationships section (a read channel).
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt_payload(
        lambda p: p["engine"].pop("relationships"))
    assert_refused()
    # Huge-int familiarity in the raw payload.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0

    def huge_familiarity(payload):
        payload["engine"]["relationships"] = {
            f"{ZXQ}-person": {"familiarity": 10 ** 30,
                              "last_contact_tick": 0}}
    _corrupt_payload(huge_familiarity)
    assert_refused()
    # Duplicate keys in the raw payload JSON, key name withheld.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (f'{{"engine": {{}}, "{ZXQ}": 1, '
                    f'"{ZXQ}": 2}}',))
        db.commit()
    assert_refused()
    # Non-finite constant in the raw payload JSON.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   ('{"engine": {"tick": NaN}}',))
        db.commit()
    assert_refused()
    # Non-text payload cell: ValueError, never a TypeError leak.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (12345,))
        db.commit()
    assert_refused()


def test_cli_dream_tick_isolation():
    """Dream freezes tick/body/conduct and never calls the
    preference or relationship writers: the partner and
    comic-preference channels and the gap lines are
    byte-identical across a dream tick; only the marker channel
    may move, by records a dream adds at the frozen tick."""
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0
    rc1, out1 = _run(cli.cmd_humor, argparse.Namespace())
    assert rc1 == 0, out1
    rc_d, _ = _run(cli.cmd_dream, argparse.Namespace(ticks=1))
    assert rc_d == 0
    rc2, out2 = _run(cli.cmd_humor, argparse.Namespace())
    assert rc2 == 0, out2

    def non_marker(text):
        return [line for line in text.splitlines()
                if "marker trace" not in line
                and "per-term marker" not in line
                and "marker records by" not in line
                and not line.startswith("  summary:")]

    assert non_marker(out1) == non_marker(out2), (out1, out2)


def test_help_lists_humor(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "humor" in capsys.readouterr().out


def test_no_shadowing_cmd_humor():
    import inspect as _inspect
    src = _inspect.getsource(cli)
    assert src.count("def cmd_humor(") == 1
    assert src.count('add_parser("humor"') == 1
