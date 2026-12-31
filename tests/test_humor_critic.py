"""Critic attack tests for `mind humor` (Domain 33).

Spec: humor-spec-2026-12-31.md. Every objection is a failing test.
Synthetic stores only via conftest autouse redirect; never live.
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.humor import (
    LEXICON, _matching_terms, format_humor_report, humor_report)

ZXQ = "ZXQPRIVATE"


def _record(rid, tick=100, source="thought", generated_by="cognition",
            concepts=()):
    return {"id": rid, "tick": tick, "source": source,
            "first_person": f"{ZXQ} record {rid}.",
            "generated_by": generated_by, "concepts": list(concepts)}


def _pref(key, target, learned, tick=100, valence=0.5, confidence=0.5):
    return {"key": key, "target": target, "valence": valence,
            "confidence": confidence, "learned": learned,
            "updated_tick": tick}


def _state(records=None, preferences=None, relationships=None, tick=200):
    return {
        "config": {"activation_threshold": 0.8, "inner_ear": True},
        "workspace": {"records": [] if records is None else records,
                      "sequence": 7},
        "engine": {"tick": tick,
                   "preferences": {} if preferences is None else preferences,
                   "relationships": ({} if relationships is None
                                     else relationships)},
    }


def _assert_sanitized_value_error(fn):
    with pytest.raises(ValueError) as exc:
        fn()
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None, "chained cause carries private text"
    # `raise ... from None` keeps __context__ set but suppresses it in
    # tracebacks; the invariant is no unsuppressed chained context.
    assert exc.value.__context__ is None or \
        exc.value.__suppress_context__, \
        "unsuppressed chained context carries private text"


# -- lexicon boundary semantics ----------------------------------------------

def test_critic_unicode_letter_digit_boundaries_block():
    # Spec/docstring: letter/digit boundary, not ASCII-only. A unicode
    # letter or digit adjacent to a term is still letter/digit adjacency.
    for canary in ("éhumor", "humoré", "αpun", "punα", "ñjoke",
                   "٣humor", "humor٣", "５pun", "pun５",
                   "Ωlaughter", "laughterΩ"):
        assert _matching_terms(canary) == (), canary


def test_critic_lexicon_punctuation_and_concatenation():
    for term in LEXICON:
        for wrapped in (f"({term})", f"[{term}]", f'"{term}"',
                        f"{term}.", f"...{term}...", f"{term}/{term}"):
            assert _matching_terms(wrapped) == (term,), wrapped
        # Letter/digit adjacency on either side blocks, every term.
        assert _matching_terms(f"x{term}") == (), term
        assert _matching_terms(f"{term}x") == (), term
        assert _matching_terms(f"9{term}") == (), term
        assert _matching_terms(f"{term}9") == (), term
    assert _matching_terms("humorjoke") == ()
    assert _matching_terms("joke-joke") == ("joke",)
    assert _matching_terms("") == ()
    assert _matching_terms("   ") == ()


def test_critic_per_term_counts_once_per_record_multi_concept():
    records = [
        _record("a", tick=1, concepts=["humor joke", "humor", "Joke"]),
        _record("b", tick=2, concepts=["humor-joke-laugh"]),
        _record("c", tick=3, concepts=["garden"]),
    ]
    rep = humor_report(_state(records))
    m = rep["marker_trace"]
    assert m["marker_records"] == 2
    assert m["per_term"]["humor"] == 2
    assert m["per_term"]["joke"] == 2
    assert m["per_term"]["laugh"] == 1
    assert sum(m["by_source"].values()) == 2
    assert sum(m["by_generated_by"].values()) == 2


def test_critic_breakdowns_all_buckets_sum():
    sources = ["thought", "memory", "perception", "temporal",
               "interoception", "social", "dream", "other", "Thought"]
    stamps = ["answered:p@1", "voluntary", "wake", "cognition",
              "body_change", "expectation:x", "cartridge",
              "dream-derived", "chat", "experience-3", None,
              "(none)", "whatever"]
    records = [_record(f"s{i}", tick=10 + i, source=s, concepts=["wit"])
               for i, s in enumerate(sources)]
    records += [_record(f"g{i}", tick=50 + i, generated_by=g,
                         concepts=["wit"])
                for i, g in enumerate(stamps)]
    rep = humor_report(_state(records))
    m = rep["marker_trace"]
    assert m["marker_records"] == len(sources) + len(stamps)
    assert sum(m["by_source"].values()) == m["marker_records"]
    assert sum(m["by_generated_by"].values()) == m["marker_records"]
    # Literal stored "other" source and unknown sources share other;
    # literal "(none)" stamp is other, only None is (none).
    assert m["by_generated_by"]["(none)"] == 1
    assert m["by_generated_by"]["other"] == 2
    assert ZXQ not in format_humor_report(rep)


def test_critic_window_small_tick_and_exact_edges():
    # tick < window: everything in [0, tick] is inside last-100.
    rep = humor_report(_state(
        [_record("a", tick=0, concepts=["humor"])], tick=50))
    assert rep["marker_trace"]["marker_records_last_window"] == 1
    # tick=101: window (1, 101]; tick 1 out, tick 2 in.
    rep = humor_report(_state(
        [_record("a", tick=1, concepts=["humor"]),
         _record("b", tick=2, concepts=["humor"]),
         _record("c", tick=101, concepts=["humor"])], tick=101))
    assert rep["marker_trace"]["marker_records_last_window"] == 2
    assert rep["marker_trace"]["span_ticks"] == 100
    # Single marker: span is a measured 0, first == last.
    rep = humor_report(_state(
        [_record("a", tick=7, concepts=["humor"])], tick=7))
    assert rep["marker_trace"]["span_ticks"] == 0
    assert rep["marker_trace"]["first_marker_tick"] == 7


# -- writer-possible shapes must not be rejected ------------------------------

def test_critic_writer_possible_extremes_accepted():
    records = [
        # Legacy: missing concepts/generated_by/salience etc.
        {"id": "legacy", "tick": 0, "source": "thought",
         "first_person": "x"},
        _record("empty-concept", tick=0, concepts=["", "humor"]),
        _record("tuple-concepts", tick=200, concepts=[]),
    ]
    records[2]["concepts"] = ("pun",)
    prefs = {
        # Empty-tag learned shape is writer-produced.
        "learned:": _pref("learned:", "", True, valence=-1.0,
                          confidence=0.0),
        "learned:humor": _pref("learned:humor", "humor", True,
                               valence=1, confidence=1),
        "edge": _pref("edge", "garden", False, valence=0,
                      confidence=0),
    }
    rels = {
        "a": {"familiarity": 0, "last_contact_tick": 0},
        "b": {"familiarity": -0.0},  # missing stamp: legacy undefined
        "c": {"familiarity": 2 ** 62, "last_contact_tick": 200},
        "d": {"familiarity": 2 ** 62 + 1, "last_contact_tick": 200},
    }
    rep = humor_report(_state(records, prefs, rels))
    assert rep["marker_trace"]["marker_records"] == 2
    assert rep["comic_preference"]["comic_matching"] == 1
    assert rep["comic_preference"]["total"] == 3
    partner = rep["partner_specificity"]
    assert partner["classification"] == "differentiated"
    assert partner["distinct_familiarity_count"] == 3
    assert partner["familiarity_values"] == [0, 2 ** 62, 2 ** 62 + 1]


def test_critic_preference_match_counted_once_and_canaries():
    prefs = {
        "humor": _pref("humor", "humor", False),          # both match
        "learned:humor2": _pref("learned:humor2", "humor2", True),
        "learned:pun": _pref("learned:pun", "pun", True),
    }
    rep = humor_report(_state([], prefs, {}))
    assert rep["comic_preference"]["comic_matching"] == 2
    assert rep["comic_preference"]["comic_authored"] == 1
    assert rep["comic_preference"]["comic_learned"] == 1


def test_critic_report_does_not_mutate_input():
    state = _state([_record("a", concepts=["humor"])],
                   {"learned:humor": _pref("learned:humor", "humor", True)},
                   {"x": {"familiarity": 0.5, "last_contact_tick": 1}})
    snapshot = copy.deepcopy(state)
    humor_report(state)
    assert state == snapshot


def test_critic_summary_counts_each_sum_to_one():
    rep = humor_report(_state())
    s = rep["summary"]
    assert sum(s["marker_by_classification"].values()) == 1
    assert sum(s["partner_by_classification"].values()) == 1
    assert sum(s["preference_by_classification"].values()) == 1
    assert s["channel_count"] == 3


# -- malformed matrix sanitization --------------------------------------------

def test_critic_deeply_nested_record_fields_value_error():
    # A deeply nested wrong-typed field must still be a sanitized
    # ValueError, not a RecursionError leaked from a repr in a
    # reused validator.
    for field in ("concepts", "id", "source", "first_person",
                  "generated_by"):
        nested = ZXQ
        for _ in range(3000):
            nested = [nested]
        record = _record("a", concepts=["humor"])
        record[field] = nested
        _assert_sanitized_value_error(
            lambda r=record: humor_report(_state([r])))


def test_critic_non_string_record_keys_value_error():
    record = _record("a", concepts=["humor"])
    record[1] = ZXQ
    record[ZXQ] = 1
    _assert_sanitized_value_error(lambda: humor_report(_state([record])))


def test_critic_malformed_matrix_no_chained_private():
    cases = []

    def add(mutate):
        state = _state([_record("a", concepts=["humor"])],
                       {"learned:humor": _pref("learned:humor",
                                               "humor", True)},
                       {f"{ZXQ}-person": {"familiarity": 0.5,
                                          "last_contact_tick": 1}})
        mutate(state)
        cases.append(state)

    add(lambda s: s["workspace"]["records"][0].update(
        concepts=[ZXQ, 1]))
    add(lambda s: s["workspace"]["records"][0].update(
        **{f"{ZXQ}-unknown": 1}))
    add(lambda s: s["engine"]["preferences"].update(
        {f"{ZXQ}-k": _pref(f"{ZXQ}-k", ZXQ, False, valence=9)}))
    add(lambda s: s["engine"]["relationships"].update(
        {f"{ZXQ}-p2": {"familiarity": ZXQ, "last_contact_tick": 1}}))
    add(lambda s: s.update(unread=float("inf")))
    add(lambda s: s["engine"].update(tick=2 ** 63))
    add(lambda s: s["engine"]["relationships"][f"{ZXQ}-person"]
        .update(familiarity=2 ** 63))
    for state in cases:
        _assert_sanitized_value_error(lambda s=state: humor_report(s))


# -- CLI: zero stdout, sanitized, no mint --------------------------------------

def _corrupt(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()


def _assert_cli_refused():
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError) as exc:
        cli.cmd_humor(argparse.Namespace())
    assert buf.getvalue() == "", "CLI printed before failing"
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None or \
        exc.value.__suppress_context__


@pytest.mark.parametrize("section,mutate", [
    ("needs", lambda p: p["engine"].update(needs=ZXQ)),
    ("habits", lambda p: p["engine"].update(habits=ZXQ)),
    ("narrative", lambda p: p["engine"].update(narrative=ZXQ)),
    ("beliefs", lambda p: p["engine"].update(beliefs=ZXQ)),
    ("config-threshold",
     lambda p: p["config"].update(activation_threshold=ZXQ)),
    ("sequence", lambda p: p["workspace"].update(sequence=ZXQ)),
    ("needs-missing", lambda p: p["engine"].pop("needs", None)),
    ("habits-missing", lambda p: p["engine"].pop("habits", None)),
    ("narrative-missing", lambda p: p["engine"].pop("narrative", None)),
    ("needs-value", lambda p: p["engine"].update(
        needs={k: ZXQ for k in p["engine"]["needs"]})),
])
def test_critic_cli_unread_writer_sections_wrong_type_refused(
        section, mutate):
    # Pre-validation must cover unread writer sections: corrupting one
    # to a wrong type must not print a measured report over it (loader
    # repair/default) nor leak a non-ValueError / private text.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    _corrupt(mutate)
    _assert_cli_refused()


def test_critic_cli_payload_shapes_zero_stdout():
    raws = [
        "[]", '"ZXQPRIVATE"', "123", "null", "true",
        '{"engine": {"tick": 0, "tick": 1}}',          # nested dup keys
        '{"unread": 1e999}',                            # inf via overflow
        '{"unread": -Infinity}',
        '{"unread": ' + "9" * 5000 + "}",               # int digit limit
        "[" * 5000 + "]" * 5000,                        # deep nesting
        "{not json",
    ]
    for raw in raws:
        assert cli.cmd_init(argparse.Namespace(force=True)) == 0
        with closing(sqlite3.connect(cli.DB)) as db:
            db.execute("UPDATE subject SET payload=? WHERE id=1", (raw,))
            db.commit()
        _assert_cli_refused()


def test_critic_cli_missing_row_and_missing_db_no_mint():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("DELETE FROM subject WHERE id=1")
        db.commit()
    _assert_cli_refused()


def test_critic_cli_commitment_due_tick_huge_writer_shape():
    # mind intend --due N stores tick+N for any argparse int: a huge
    # commitment due_tick is writer-produced (seeded here through the
    # real writer) and must not be rejected by the whole-tree check
    # (agency exemption), nor break the loader path.
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_intend(argparse.Namespace(
            description="critic due probe", due=10 ** 30,
            importance=0.5))
    assert rc == 0, buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_humor(argparse.Namespace())
    assert rc == 0
    assert "humor (tick" in buf.getvalue()


def test_critic_subcommand_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["humor", "--help"])
    assert exc.value.code == 0
    assert "humor" in capsys.readouterr().out
