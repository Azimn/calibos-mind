"""Round-3 critic attack tests for the attention instrument
(calisbos_mind/attention.py).

Written cold by the critic from the spec + diff only, after the round-2
FAIL (NaN streak, stale streaks, mixed live + stale max, archived
streak) was fixed in code. Round-1 file
(tests/adversarial/test_attention_critic.py) and round-2 file
(tests/adversarial/test_attention_critic_r2.py) re-run green (11 + 10
tests); this file probes the adjacent holes the round-3 eligibility
filter could have missed.

Operative principle (established round 1, from the spec's "live
near-miss streak count" and the module's own "the report reports what
the view sees", restated in the round-2 file): the streak summary must
agree with what the replay proves is live — it must neither deny a
boost the view fires nor claim a streak at threshold the view can
never act on. Every test runs on synthetic /tmp stores under the
conftest fixture; the live store is never touched.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from calibos_mind import attention as AT
from calibos_mind import cli


def _set_payload_field(record_id, field, value):
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    for rec in raw["workspace"]["records"]:
        if rec["id"] == record_id:
            rec[field] = value
    con.execute("UPDATE subject SET payload = ? WHERE id = 1",
                (json.dumps(raw),))
    con.commit()
    con.close()


def _cartridge_ids():
    con = sqlite3.connect(str(cli.DB))
    raw = json.loads(con.execute(
        "SELECT payload FROM subject WHERE id = 1").fetchone()[0])
    con.close()
    return [r["id"] for r in raw["workspace"]["records"]
            if r.get("generated_by") == "cartridge"]


def _empty_streaks():
    return {"count": 0, "max": None, "at_threshold": 0,
            "threshold": 3, "boost": 0.5}


# -- PASSING PIN: unavailable-but-not-archived is filtered --------------------

def test_critic_r3_unavailable_not_archived_streak_not_counted():
    """A streak of 3 on a record with available_to_cognition False
    but NOT archived: the view can never admit it (workspace.view()
    requires available_to_cognition), so the summary must not count
    it and the replay must show no effect. The round-3 filter handles
    this: it reuses the view's own eligibility predicate."""
    cli.cmd_init(argparse.Namespace(force=False))
    subject = cli._subject()
    with subject._transaction():
        rid = subject._add(
            "memory", "A quiet note about the garden gate.").id
    tracker = subject.workspace.salience_tracker
    tracker.add_importance(rid, 0, 0.9)
    tracker.save()
    _set_payload_field(rid, "available_to_cognition", False)
    Path(cli.FAMILIARITY).write_text(
        json.dumps({"streaks": {rid: 3}}), encoding="utf-8")
    rep = AT.run_attention()
    assert rid not in rep["baseline_view"]
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == _empty_streaks()


# -- FAILING: streak on a pinned record ---------------------------------------

def test_critic_r3_pinned_record_streak_not_counted():
    """A streak of 3 on a pinned cartridge record: pinned records are
    never ranked — workspace.view() excludes them from `rest`, so
    FamiliarityTracker.boost_for is never called for them in the sort
    key and the boost can never fire, whatever the streak. The replay
    proves it with no rank changes. The summary must not report the
    streak at threshold (count 1, max 3, at_threshold 1) for a boost
    the view can never fire. The round-3 filter counts every
    eligible id, but eligibility is not the same as rankability:
    pinned records are eligible yet never ranked, so
    attention.py's claim that eligible_ids are "the only streaks that
    can ever mint a boost" is false for pinned ids."""
    cli.cmd_init(argparse.Namespace(force=False))
    cart = _cartridge_ids()
    assert cart, "no cartridge records in fresh store"
    rid = cart[0]
    Path(cli.FAMILIARITY).write_text(
        json.dumps({"streaks": {rid: 3}}), encoding="utf-8")
    rep = AT.run_attention()
    assert rid in rep["baseline_view"]
    assert rep["replays"]["familiarity"]["changes"] == []
    assert rep["streaks"] == _empty_streaks()
