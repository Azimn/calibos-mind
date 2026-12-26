"""Critic round 2 attacks on `mind development` salience fix.

Round 1 FAIL: corrupt salience.json silently defaulted R. Builder
added validate_salience_sidecar pre-validation in cmd_development.
This file verifies that fix cold and attacks adjacently: writer-
possible vs corrupt salience shapes, zero stdout + no writes on
refusal, absent still defined and mints nothing, validator never
rejecting SalienceTracker-produced state, spot-checks that round-1
passing areas still hold. Synthetic conftest stores only; the live
store is never touched.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.development import (
    development_report,
    era_boundaries,
    format_development_report,
    validate_salience_sidecar,
)
from calibos_mind.salience import SalienceTracker


def _init():
    assert cli.cmd_init(argparse.Namespace(force=True)) == 0


def _tree():
    root = Path(cli.DB).parent
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _cli_refused():
    before = _tree()
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_development(argparse.Namespace())
    assert buf.getvalue() == "", buf.getvalue()
    assert _tree() == before, "refusal wrote something"


def _cli_ok():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.cmd_development(argparse.Namespace())
    assert rc == 0
    out = buf.getvalue()
    assert "gaps (unmeasured, not passed):" in out, out
    return out


def _entry(created=0, recalls=(), importance=0.0, unengaged=0, **extra):
    e = {"created": created,
         "recalls": list(recalls) if isinstance(recalls, (list, tuple))
         else recalls,
         "importance": importance, "unengaged": unengaged}
    e.update(extra)
    return e


def _write(data):
    raw = data if isinstance(data, (str, bytes)) else json.dumps(data)
    if isinstance(raw, bytes):
        Path(cli.SALIENCE).write_bytes(raw)
    else:
        Path(cli.SALIENCE).write_text(raw, encoding="utf-8")


# -- absent / present-empty: defined, mints nothing ---------------------------

def test_absent_sidecar_defined_mints_nothing():
    _init()
    Path(cli.SALIENCE).unlink(missing_ok=True)
    assert validate_salience_sidecar(cli.SALIENCE) is None
    assert not Path(cli.SALIENCE).exists()
    before = set(_tree())
    _cli_ok()
    assert set(_tree()) == before
    assert not Path(cli.SALIENCE).exists(), "report minted salience"


def test_dangling_symlink_sidecar_is_absent_defined():
    _init()
    Path(cli.SALIENCE).unlink(missing_ok=True)
    Path(cli.SALIENCE).symlink_to(Path(cli.DB).parent / "nope.json")
    before = set(_tree())
    _cli_ok()
    assert set(_tree()) == before


def test_present_empty_records_accepted():
    _init()
    _write({"records": {}})
    validate_salience_sidecar(cli.SALIENCE)
    _cli_ok()


# -- writer-produced state must never be rejected ------------------------------

def test_tracker_api_produced_state_accepted():
    """Produce state through SalienceTracker itself: recalls (with
    dedupe), accumulated importance, unengaged, unknown-to-store
    ids, unsorted recalls (dream rehearsal appends older fragment
    ticks), then save() — validator + CLI must accept verbatim."""
    _init()
    Path(cli.SALIENCE).unlink(missing_ok=True)
    tracker = SalienceTracker(cli.SALIENCE)
    assert tracker.note_recall("r-a", 0, 0) is True
    assert tracker.note_recall("r-a", 0, 0) is False  # deduped
    tracker.note_recall("r-a", 0, 0)
    tracker.add_importance("r-a", 0, 0.5)
    tracker.add_importance("r-a", 0, 0.3)
    tracker.add_importance("r-a", 0, 1.0)
    tracker.note_unengaged("r-b", 0)
    tracker.note_unengaged("r-b", 0)
    tracker.save()
    validate_salience_sidecar(cli.SALIENCE)  # must not raise
    _cli_ok()
    # reset() shape (reseed) likewise.
    tracker.reset()
    validate_salience_sidecar(cli.SALIENCE)
    _cli_ok()


def test_tracker_large_accumulated_values_accepted():
    """Importance/unengaged accumulate without a writer cap: large
    but event-count-plausible values must not be rejected."""
    _init()
    Path(cli.SALIENCE).unlink(missing_ok=True)
    tracker = SalienceTracker(cli.SALIENCE)
    for _ in range(2000):
        tracker.add_importance("r-a", 0, 1.0)
        tracker.note_unengaged("r-a", 0)
    tracker.save()
    validate_salience_sidecar(cli.SALIENCE)
    _cli_ok()


def test_extra_keys_roundtripped_by_tracker_accepted():
    """The tracker loader preserves unknown top/entry keys through
    save(), so they are writer-round-tripped state: accept (but
    still tree-check them — see corrupt table)."""
    _init()
    _write({"records": {"r1": _entry(junk={"deep": [1, "x"]})},
            "future_section": {"anything": True}})
    validate_salience_sidecar(cli.SALIENCE)
    _cli_ok()
    # And after a tracker load+save cycle it stays accepted.
    tracker = SalienceTracker(cli.SALIENCE)
    tracker.note_unengaged("r1", 0)
    tracker.save()
    validate_salience_sidecar(cli.SALIENCE)


def test_moderately_deep_extra_field_accepted():
    _init()
    deep = cur = []
    for _ in range(200):
        nxt = []
        cur.append(nxt)
        cur = nxt
    _write({"records": {}, "junk": deep})
    validate_salience_sidecar(cli.SALIENCE)


# -- corrupt shapes: ValueError, zero stdout, no writes ------------------------

_CORRUPT_RAW = {
    "empty-file": "",
    "whitespace-only": "  \n ",
    "bom": "\ufeff{\"records\": {}}",
    "non-utf8": b"\xff\xfe{\"records\": {}}",
    "top-null": "null",
    "top-bool": "true",
    "top-number": "42",
    "top-string": "\"records\"",
    "records-null": '{"records": null}',
    "records-list": '{"records": []}',
    "entry-null": '{"records": {"r1": null}}',
    "entry-list": '{"records": {"r1": []}}',
    "dup-top-key": '{"records": {}, "records": {"r1": {}}}',
    "dup-entry-key": ('{"records": {"r1": {"created": 0, "created": 1,'
                      ' "recalls": [], "importance": 0.0,'
                      ' "unengaged": 0}}}'),
    "dup-extra-key": '{"records": {}, "junk": {"a": 1, "a": 2}}',
    "nan-constant": '{"records": {}, "junk": NaN}',
    "inf-constant": '{"records": {}, "junk": Infinity}',
    "neg-inf-importance": (
        '{"records": {"r1": {"created": 0, "recalls": [],'
        ' "importance": -Infinity, "unengaged": 0}}}'),
    "overflow-float-extra": '{"records": {}, "junk": [1e999]}',
    "overflow-float-nested-entry-extra": (
        '{"records": {"r1": {"created": 0, "recalls": [],'
        ' "importance": 0.0, "unengaged": 0,'
        ' "junk": {"deep": [1e999]}}}}'),
    "huge-int-extra": '{"records": {}, "junk": %d}' % (2 ** 70),
    # The payload tree-check exempts continuity/commitments/*/due_tick
    # (mind intend --due N). That exemption must not leak into the
    # salience sidecar, where no such writer field exists.
    "huge-int-due-tick-shaped-extra": (
        '{"continuity": {"commitments": {"c1": {"due_tick": %d}}},'
        ' "records": {}}' % (2 ** 70)),
    "deep-nesting": "[" * 10000 + "]" * 10000,
    "deep-nesting-extra": ('{"records": {}, "junk": '
                           + "[" * 10000 + "]" * 10000 + "}"),
}


@pytest.mark.parametrize("name", sorted(_CORRUPT_RAW))
def test_corrupt_raw_sidecar_refused(name):
    _init()
    _write(_CORRUPT_RAW[name])
    with pytest.raises(ValueError):
        validate_salience_sidecar(cli.SALIENCE)
    _cli_refused()


_CORRUPT_ENTRIES = {
    "missing-created": {"recalls": [], "importance": 0.0,
                        "unengaged": 0},
    "missing-recalls": {"created": 0, "importance": 0.0,
                        "unengaged": 0},
    "missing-importance": {"created": 0, "recalls": [],
                           "unengaged": 0},
    "missing-unengaged": {"created": 0, "recalls": [],
                          "importance": 0.0},
    "created-bool": _entry(created=True),
    "created-float": _entry(created=0.0),
    "created-string": _entry(created="0"),
    "created-null": _entry(created=None),
    "created-negative": _entry(created=-1),
    "created-huge": _entry(created=2 ** 70),
    "recalls-not-list": _entry(recalls=0),
    "recalls-string": _entry(recalls="0"),
    "recall-bool": _entry(recalls=[True]),
    "recall-float": _entry(recalls=[0.0]),
    "recall-string": _entry(recalls=["0"]),
    "recall-null": _entry(recalls=[None]),
    "recall-negative": _entry(recalls=[-1]),
    "recall-huge": _entry(recalls=[2 ** 70]),
    "recall-nested-list": _entry(recalls=[[0]]),
    "recall-dict": _entry(recalls=[{"tick": 0}]),
    "importance-bool": _entry(importance=True),
    "importance-string": _entry(importance="heavy"),
    "importance-null": _entry(importance=None),
    "importance-list": _entry(importance=[0.5]),
    "unengaged-bool": _entry(unengaged=True),
    "unengaged-float": _entry(unengaged=1.0),
    "unengaged-negative": _entry(unengaged=-1),
    "unengaged-huge": _entry(unengaged=2 ** 70),
    "unengaged-string": _entry(unengaged="0"),
}


@pytest.mark.parametrize("name", sorted(_CORRUPT_ENTRIES))
def test_corrupt_entry_refused(name):
    _init()
    _write({"records": {"r1": _CORRUPT_ENTRIES[name]}})
    with pytest.raises(ValueError):
        validate_salience_sidecar(cli.SALIENCE)
    _cli_refused()


def test_sidecar_directory_refused_not_crash():
    _init()
    Path(cli.SALIENCE).unlink(missing_ok=True)
    Path(cli.SALIENCE).mkdir()
    with pytest.raises(ValueError):
        validate_salience_sidecar(cli.SALIENCE)
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(ValueError):
        cli.cmd_development(argparse.Namespace())
    assert buf.getvalue() == ""


# -- temporal coherence + writer bounds (fresh store is tick 0) ----------------
# House pattern: future ticks are malformed everywhere (learning.py
# record/preference/claim validation; salience fragment validation
# rejects future ticks fail-closed). activation() clamps
# max(now - t, 1), so a future recall silently inflates R instead
# of being refused — the silent-default/clamp class.

def test_future_recall_tick_refused():
    _init()  # tick 0
    _write({"records": {"r1": _entry(created=0, recalls=[9999])}})
    _cli_refused()


def test_future_created_tick_refused():
    _init()  # tick 0
    _write({"records": {"r1": _entry(created=9999)}})
    _cli_refused()


def test_duplicate_recall_ticks_refused():
    """note_recall dedupes (set semantics, docstring + rehearsal);
    the writer cannot produce duplicates, and activation() counts
    each list element, so duplicates silently inflate R."""
    _init()
    _write({"records": {"r1": _entry(created=0, recalls=[0, 0, 0])}})
    _cli_refused()


def test_recall_before_created_accepted():
    """Recall < created is accepted: live-state premise correction
    (design-lead authorized, 2026-12-25; genome test-premise
    drift). This test originally pinned recall<created as
    writer-impossible, but live verification found the live
    salience.json (2221 entries, tick 1787) contains 1 entry with
    recall tick 39 < created tick 45 — writer-produced state —
    and refusing it bricked `mind development` in vivo (the
    spec's revert signal). Assertions changed for this one test
    only; every other round-3 check stands."""
    _init()
    # Advance the synthetic store to tick 10 so created=5 is not
    # itself future: the only oddity is recall 3 < created 5.
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        payload["engine"]["tick"] = 10
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()
    _write({"records": {"r1": _entry(created=0, recalls=[0, 10]),
                         "r2": _entry(created=5, recalls=[3])}})
    validate_salience_sidecar(cli.SALIENCE, 10)  # must not raise
    _cli_ok()


def test_negative_importance_refused():
    """Every add_importance caller passes a non-negative delta
    (0.3 / 0.5 / min(1, |valence|)); importance starts at 0.0 and
    only accumulates. Negative importance is corrupt state that
    silently depresses R."""
    _init()
    _write({"records": {"r1": _entry(importance=-0.5)}})
    with pytest.raises(ValueError):
        validate_salience_sidecar(cli.SALIENCE)
    _cli_refused()


def test_absurd_importance_refused():
    """1e308 needs ~1e308 importance events at <=1.0 each; the
    tree-check rejects absurd ints (>2^63) as out of writer range
    but a finite absurd float slips through and pins R."""
    _init()
    _write({"records": {"r1": _entry(importance=1e308)}})
    _cli_refused()


def test_absurd_unengaged_refused():
    """unengaged increments by 1 per surfacing; 2^62 drives
    activation to ~-1e18 and silently pins R via the floor shift.
    Absurd-integer class, inside the tree-check's 63-bit bound."""
    _init()
    _write({"records": {"r1": _entry(unengaged=2 ** 62)}})
    _cli_refused()


# -- spot-checks: round-1 passing areas still hold ------------------------------

def test_spot_era_sums_and_gap_lines():
    state = {
        "engine": {"tick": 7, "habits": {}, "preferences": {},
                   "narrative": {}, "concerns": {}, "unresolved": []},
        "continuity": {"commitments": {}, "expectations": {}},
        "workspace": {"records": [
            {"id": f"r{t}", "tick": t, "source": "thought",
             "generated_by": "cognition"} for t in range(8)]},
        "trace": [],
    }

    class W:
        def activation(self, rid, created, now, unresolved=False):
            return float(int(rid[1:]) + 1)

    rep = development_report(state, W())
    assert era_boundaries(7) == [0, 2, 4, 6, 8]
    assert [e["total"] for e in rep["eras"]] == [2, 2, 2, 2]
    out = format_development_report(rep)
    for marker in ("no critical period", "no maturation",
                   "not development",
                   "habit formation ticks are not recorded"):
        assert marker in out


def test_spot_r1_corrupt_shapes_still_refused():
    for corrupt in ("not json {{{", '{"weights": "corrupt"}',
                    '["a", "list"]'):
        _init()
        _write(corrupt)
        _cli_refused()


def test_spot_valid_sidecar_determinism_and_no_tmp():
    _init()
    tracker = SalienceTracker(cli.SALIENCE)
    tracker.note_recall("r-a", 0, 0)
    tracker.add_importance("r-a", 0, 0.5)
    tracker.save()
    out1 = _cli_ok()
    out2 = _cli_ok()
    assert out1 == out2
    root = Path(cli.DB).parent
    assert not [p for p in root.rglob("*.tmp") if p.is_file()]
