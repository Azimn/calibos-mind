"""Critic round-2 re-verification attacks on the non-string-key
fix for the culture audit (Domain 34).

Round 1 FAIL: culture_report tolerated non-string dict keys at
8+ map levels. Builder added _reject_non_string_keys walking
the whole tree in _validated_state and validate_raw_payload.
These tests attack that fix itself: other key types, private
text carried in keys, list/tuple-nested and unread sections,
deep nesting, shared/cyclic structures, sidecar shapes, CLI
zero stdout, and writer-produced state not falsely rejected.

Synthetic /tmp stores only via the conftest autouse redirect;
never the live store, never run outside pytest.
"""
from __future__ import annotations

import argparse
import io
import json
import signal
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.culture import culture_report, validate_raw_payload
from tests.test_culture_critic import ZXQ, _bucket, _state, _write_deferrals


def _bad(mutate):
    state = _state()
    mutate(state)
    with pytest.raises(ValueError) as exc:
        culture_report(state)
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None


# -- every hashable non-string key type, private text in key ----

@pytest.mark.parametrize("key", [
    1, 1.5, True, False, None, b"bytes", (ZXQ, 1),
    frozenset({ZXQ}), complex(1, 2),
])
def test_non_string_key_types_rejected_sanitized(key):
    _bad(lambda s: s["engine"].update({key: ZXQ}))


def test_private_string_key_beside_non_string_key_not_leaked():
    def mutate(s):
        s["engine"]["unread"] = {ZXQ: 1, 7: 2}
    _bad(mutate)


# -- nested inside lists/tuples and unread sections --------------

def test_non_string_key_list_nested_unread():
    _bad(lambda s: s["engine"].update(
        unread=[{"x": [{None: ZXQ}]}]))


def test_non_string_key_tuple_nested_unread():
    _bad(lambda s: s["engine"].update(
        unread=({"x": (1, {2: ZXQ})},)))


def test_non_string_key_in_record_concepts_list():
    _bad(lambda s: s["workspace"]["records"][0].update(
        concepts=[{3: ZXQ}]))


def test_non_string_key_in_claim_evidence_list():
    _bad(lambda s: s["engine"]["narrative"]["pattern:a"].update(
        evidence_memory_ids=[{4: ZXQ}]))


def test_non_string_key_in_continuity_unread():
    _bad(lambda s: s["continuity"].update({5: {}}))
    _bad(lambda s: s["continuity"]["commitments"].update(
        {"c1": {6: ZXQ}}))


def test_non_string_key_deeply_nested():
    def mutate(s):
        node = {9: ZXQ}
        for _ in range(5000):
            node = {"a": [node]}
        s["engine"]["unread"] = node
    _bad(mutate)


# -- validate_raw_payload parity ----------------------------------

@pytest.mark.parametrize("key", [1, None, (ZXQ,)])
def test_validate_raw_payload_non_string_keys(key):
    payload = _state()
    payload["engine"]["unread"] = [{key: ZXQ}]
    with pytest.raises(ValueError) as exc:
        validate_raw_payload(payload)
    assert ZXQ not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None


@pytest.mark.parametrize("payload", [None, 7, "text", [], [{1: 2}]])
def test_validate_raw_payload_non_object(payload):
    with pytest.raises(ValueError):
        validate_raw_payload(payload)


# -- shared / cyclic structures -----------------------------------

def test_shared_subtree_not_falsely_rejected():
    rel = {"familiarity": 0.055, "last_contact_tick": 190}
    state = _state(relationships={"a": rel, "b": rel})
    rep = culture_report(state)
    assert rep["partner_differentiation"]["count"] == 2
    assert rep["partner_differentiation"]["classification"] == \
        "identical-template"


def test_shared_unread_subtree_accepted():
    shared = {"x": [1, 2, {"y": "z"}]}
    state = _state()
    state["engine"]["unread_a"] = shared
    state["engine"]["unread_b"] = [shared, shared]
    rep = culture_report(state)
    assert rep["tick"] == 200


class _Hang(Exception):
    pass


def _call_with_alarm(fn, seconds=3.0):
    def handler(signum, frame):
        raise _Hang()
    old = signal.signal(signal.SIGALRM, handler)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return fn()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def test_cyclic_state_rejected_not_hung():
    # A cyclic tree is not writer/JSON-producible: malformed
    # input must raise ValueError before any line, never hang
    # the audit (the fix's own docstring claims cyclic
    # subtrees cannot loop the walk).
    state = _state()
    cycle = {"a": {}}
    cycle["a"]["self"] = cycle
    state["engine"]["unread"] = cycle
    try:
        with pytest.raises(ValueError):
            _call_with_alarm(lambda: culture_report(state))
    except _Hang:
        pytest.fail("culture_report hung on cyclic state "
                    "(>3s) instead of raising ValueError")


def test_cyclic_list_state_rejected_not_hung():
    state = _state()
    cycle = []
    cycle.append(cycle)
    state["engine"]["unread"] = cycle
    try:
        with pytest.raises(ValueError):
            _call_with_alarm(lambda: culture_report(state))
    except _Hang:
        pytest.fail("culture_report hung on cyclic list state "
                    "(>3s) instead of raising ValueError")


def test_cyclic_with_non_string_key_rejected():
    state = _state()
    cycle = {1: {}}
    cycle[1]["self"] = cycle
    state["engine"]["unread"] = cycle
    _bad(lambda s: s["engine"].update(unread=cycle))


# -- sidecars: JSON keys are strings; shapes still guarded --------

def test_sidecar_numeric_looking_bucket_name_counted_not_shown(
        tmp_path):
    path = _write_deferrals(tmp_path / "d.json",
                            {"work": _bucket(0.55),
                             "1": _bucket(0.6)})
    rep = culture_report(_state(), deferrals_path=path)
    assert rep["local_categories"]["classification"] == "extended"
    assert rep["local_categories"]["non_default"] == 1


def test_sidecar_nested_extra_dict_in_item_rejected(tmp_path):
    # Extra nested structure in a deferral item is not writer
    # shape; strict reader must refuse, sanitized.
    from tests.test_culture_critic import _item
    item = _item("p1", "work", "deferred")
    item["history"] = [{"tick": 10, "action": "deferred",
                        "extra": {ZXQ: 1}}]
    path = _write_deferrals(tmp_path / "d.json",
                            {"work": _bucket(0.55)},
                            items={"p1": item})
    with pytest.raises(ValueError) as exc:
        culture_report(_state(), deferrals_path=path)
    assert ZXQ not in str(exc.value)
    assert exc.value.__context__ is None


# -- writer-produced state not falsely rejected -------------------

def test_writer_fresh_store_via_cli_not_rejected():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.cmd_culture(argparse.Namespace()) == 0
    assert "culture (tick" in buf.getvalue()


def test_tuple_values_string_keys_not_rejected():
    # inspect()-adjacent tolerance: tuples carrying string-keyed
    # dicts in an unread field are not non-string keys.
    state = _state()
    state["engine"]["unread"] = ({"x": (1, 2)},)
    assert culture_report(state)["tick"] == 200


# -- CLI zero stdout on malformed payload shapes ------------------

@pytest.mark.parametrize("raw", ["[]", '"text"', "7", "null",
                                 '{"a": {"b": 1}}'])
def test_cli_non_object_payload_zero_stdout(raw):
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (raw,))
        db.commit()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_culture(argparse.Namespace())
    assert buf.getvalue() == ""
