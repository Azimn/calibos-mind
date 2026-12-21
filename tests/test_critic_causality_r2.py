"""Critic round 2: re-verification adjacent attacks on causality
audit (spec 2026-12-20). Every objection is a test."""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import calibos_mind.cli as cli
from calibos_mind.causality import (causality_report,
    format_causality_report, validate_mood_sidecar, validate_raw_payload)

DEFAULTS = {"light": 0.5, "noise": 0.2, "temperature": 0.55,
            "novelty": 0.15, "social_presence": 0.0, "clutter": 0.15}
HUGE = 10 ** 400
NON_OBJECTS = ["null", "[]", "[1]", "123", "1.5", '"x"', "true", "false"]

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

def _rep(state=None, cf=None, gn=None, mood=None, **kw):
    return causality_report(_state() if state is None else state,
        counterfactual_path=cf, gains_path=gn, mood_inputs=mood, **kw)

def _trace(tick=150, margin=0.2):
    return {"tick": tick, "habit_key": "h", "trigger_channel": "need",
            "chosen_action": "approach", "foregone_action": "rest",
            "dominant_need": "loneliness",
            "dominant_pressure": "attachment", "margin": margin}

# --- present non-object top level, every sidecar causality reads ---------

@pytest.mark.parametrize("body", NON_OBJECTS)
def test_present_nonobject_counterfactual_and_gains(tmp_path, body):
    for kw in ("cf", "gn"):
        p = tmp_path / f"{kw}.json"; p.write_text(body)
        with pytest.raises(ValueError):
            _rep(**{kw: p})

@pytest.mark.parametrize("body", NON_OBJECTS)
def test_present_nonobject_mood_sidecar(tmp_path, body):
    p = tmp_path / "mood.json"; p.write_text(body)
    with pytest.raises(ValueError):
        validate_mood_sidecar(p)

@pytest.mark.parametrize("residues", ["null", "[]", "123", '"x"', "true"])
def test_mood_residues_section_nonobject(tmp_path, residues):
    p = tmp_path / "mood.json"
    p.write_text('{"residues": ' + residues + "}")
    with pytest.raises(ValueError):
        validate_mood_sidecar(p)

@pytest.mark.parametrize("value", ["true", '"x"', "[]", "{}", "null",
                                   "1e999", "NaN", "Infinity",
                                   "1" + "0" * 400])
def test_mood_residue_bad_values(tmp_path, value):
    p = tmp_path / "mood.json"
    p.write_text('{"residues": {"fear": ' + value + "}}")
    with pytest.raises(ValueError):
        validate_mood_sidecar(p)

def test_sentinel_never_leaks_into_output(tmp_path):
    rep = _rep()  # both sidecars absent
    text = format_causality_report(rep)
    for blob in (repr(rep), text):
        assert "_ABSENT" not in blob
        assert "object at 0x" not in blob
    assert validate_mood_sidecar(tmp_path / "absent.json") is None
    assert "never fired" in text and "never recorded" in text

# --- claim partition boundaries ------------------------------------------

def test_claim_partition_boundaries_and_mixed_sum():
    confs = [0.499, 0.498, 0.501, 0.502, 0.5, 0.2, 0.9]
    s = _state()
    s["engine"]["narrative"] = {
        f"pattern:c{i}": _claim(f"pattern:c{i}", c)
        for i, c in enumerate(confs)}
    row = _row(_rep(state=s), "narrative claims")
    assert row["evidence"] == {"total": 7, "at_floor": 3,
                               "above_floor": 2, "below_floor": 2}
    ev = row["evidence"]
    assert ev["at_floor"] + ev["above_floor"] + ev["below_floor"] \
        == ev["total"]
    assert row["class"] == "untested"
    assert "above-floor" in row["label"]
    assert "below-floor" in row["label"]
    assert "not priorities" in row["label"]

@pytest.mark.parametrize("conf,bucket", [
    (0.499, "at_floor"), (0.498, "below_floor"),
    (0.501, "at_floor"), (0.502, "above_floor"),
    (0.0, "below_floor"), (1.0, "above_floor")])
def test_claim_single_boundaries(conf, bucket):
    s = _state()
    s["engine"]["narrative"] = {"pattern:a": _claim("pattern:a", conf)}
    ev = _row(_rep(state=s), "narrative claims")["evidence"]
    assert ev[bucket] == 1 and ev["total"] == 1
    assert sum(ev[k] for k in
               ("at_floor", "above_floor", "below_floor")) == 1

# --- relationship key / value types ---------------------------------------

@pytest.mark.parametrize("key", [None, True, False, 1, 1.5,
                                 ("a",), b"a", frozenset("a")])
def test_relationship_key_types_value_error(key):
    s = _state()
    s["engine"]["relationships"] = {key: {"familiarity": 0.1},
                                    "a": {"familiarity": 0.1}}
    with pytest.raises(ValueError):
        _rep(state=s)
    with pytest.raises(ValueError):
        validate_raw_payload(s)

@pytest.mark.parametrize("mutate", [
    lambda r: r.update(familiarity=HUGE),
    lambda r: r.update(familiarity=True),
    lambda r: r.update(familiarity=float("nan")),
    lambda r: r.update(familiarity=float("inf")),
    lambda r: r.update(last_contact_tick=HUGE),
    lambda r: r.update(last_contact_tick=True),
    lambda r: r.update(last_contact_tick=201),
    lambda r: r.update(last_contact_tick=-1),
    lambda r: r.update(last_contact_tick=1.5),
])
def test_relationship_numeric_fields(mutate):
    s = _state(); mutate(s["engine"]["relationships"]["a"])
    with pytest.raises(ValueError):
        _rep(state=s)

# --- mood_inputs wrong types ----------------------------------------------

GOOD_MOOD = ({"fear": 0.2}, {"fear": 0.5},
             [SimpleNamespace(id="m0", concepts=("fear",))], ())

@pytest.mark.parametrize("mood", [
    "abcd", {"a": 1, "b": 2, "c": 3, "d": 4}, 123, ( {}, {}, []),
    (None, {}, [], ()), ({}, None, [], ()), ([], {}, [], ()),
    ({}, "x", [], ()),
    ({1: 0.2}, {}, [], ()), ({None: 0.2}, {}, [], ()),
    ({True: 0.2}, {}, [], ()), ({("f",): 0.2}, {}, [], ()),
    ({"fear": True}, {}, [], ()), ({"fear": HUGE}, {}, [], ()),
    ({"fear": float("nan")}, {}, [], ()),
    ({"fear": float("inf")}, {}, [], ()),
    ({}, {"fear": "x"}, [], ()),
    ({}, {}, "records", ()), ({}, {}, {"m0": 1}, ()),
    ({}, {}, [None], ()), ({}, {}, ["m0"], ()),
    ({}, {}, [{"id": "m0", "concepts": ("fear",)}], ()),
    ({}, {}, [SimpleNamespace(id="", concepts=())], ()),
    ({}, {}, [SimpleNamespace(id=True, concepts=())], ()),
    ({}, {}, [SimpleNamespace(concepts=())], ()),
    ({}, {}, [], "m0"), ({}, {}, [], b"m0"),
    ({}, {}, [], [1]), ({}, {}, [], [None]), ({}, {}, [], [True]),
])
def test_mood_inputs_wrong_types(mood):
    with pytest.raises(ValueError):
        _rep(mood=mood)

@pytest.mark.parametrize("concepts", [
    "fear", b"fear", 123, True,
    iter([1]), iter([None]), [1], [None], bytearray(b"fear"),
])
def test_mood_concepts_wrong_types(concepts):
    rec = SimpleNamespace(id="m0", concepts=concepts)
    with pytest.raises(ValueError):
        _rep(mood=({"fear": 0.2}, {"fear": 0.5}, [rec], ()))

def test_mood_iterable_forms_exact_not_undercounted():
    # Generator records, generator view_ids, generator/set/list
    # concepts: materialized once, would-be exact.
    for concepts in (iter(["fear"]), {"fear"}, ["fear"], ("fear",)):
        rec = SimpleNamespace(id="m0", concepts=concepts)
        rep = _rep(mood=({"fear": 0.2}, {"fear": 0.5},
                         iter([rec]), iter(())))
        assert _row(rep, "mood-residue gain")["evidence"][
            "would_be"] == 1
    # Original record not mutated by materialization.
    rec = SimpleNamespace(id="m0", concepts=iter(["fear"]))
    _rep(mood=({"fear": 0.2}, {"fear": 0.5}, [rec], ()))
    assert list(rec.concepts) == []  # consumed once, by validation

# --- huge-int / bool / non-finite in every numeric field ------------------

@pytest.mark.parametrize("mutate", [
    lambda s: s["engine"].update(tick=HUGE),
    lambda s: s["engine"].update(tick=True),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        confidence=HUGE),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        confidence=float("nan")),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        valence=HUGE),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        valence=False),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        updated_tick=HUGE),
    lambda s: s["engine"]["narrative"]["pattern:a"].update(
        updated_tick=True),
    lambda s: s["engine"]["sensorium"].update(noise=HUGE),
    lambda s: s["engine"]["sensorium"].update(noise=float("inf")),
])
def test_state_numeric_fields(mutate):
    s = _state(); mutate(s)
    with pytest.raises(ValueError):
        _rep(state=s)
    with pytest.raises(ValueError):
        validate_raw_payload(s)

@pytest.mark.parametrize("sens", [
    {"noise": HUGE}, {"noise": True}, {"noise": float("nan")},
    {1: 0.5}, {None: 0.5}, [("noise", 0.5)], "noise", 123])
def test_sensitivities_wrong_types(sens):
    with pytest.raises(ValueError):
        _rep(sensitivities=sens)

def test_sidecar_numeric_fields_huge_bool(tmp_path):
    cf = tmp_path / "cf.json"; gn = tmp_path / "gn.json"
    for trace in (_trace(tick=HUGE), _trace(tick=True),
                  _trace(margin=HUGE), _trace(margin=True),
                  _trace(margin="x")):
        cf.write_text(json.dumps({"records": [trace]}))
        with pytest.raises(ValueError):
            _rep(cf=cf)
    cf.write_text('{"records": [{"tick": 1, "habit_key": "h",'
                  ' "trigger_channel": "n", "chosen_action": "a",'
                  ' "foregone_action": "r", "dominant_need": "l",'
                  ' "dominant_pressure": "p", "margin": 1e999}]}')
    with pytest.raises(ValueError):
        _rep(cf=cf)
    entry = {"tick": 10, "firings": [],
             "near_miss": {"state-congruent": 0, "mood-residue": 0}}
    for bad in (dict(entry, tick=HUGE), dict(entry, tick=True),
                dict(entry, near_miss={"state-congruent": 0,
                                       "mood-residue": True}),
                dict(entry, near_miss={"state-congruent": -1,
                                       "mood-residue": 0})):
        gn.write_text(json.dumps({"ticks": [bad]}))
        with pytest.raises(ValueError):
            _rep(gn=gn)

# --- CLI zero stdout on each malformed shape -------------------------------

def _init(capsys):
    cli.cmd_init(argparse.Namespace(force=False))
    capsys.readouterr()

@pytest.mark.parametrize("body", NON_OBJECTS)
@pytest.mark.parametrize("attr", ["COUNTERFACTUAL", "GAINS", "MOOD"])
def test_cli_nonobject_sidecar_zero_stdout(capsys, attr, body):
    _init(capsys)
    Path(getattr(cli, attr)).write_text(body)
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

@pytest.mark.parametrize("body", NON_OBJECTS)
def test_cli_nonobject_payload_zero_stdout(capsys, body):
    _init(capsys)
    with closing(sqlite3.connect(cli.DB)) as db:
        db.execute("UPDATE subject SET payload=? WHERE id=1", (body,))
        db.commit()
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

def _corrupt(mutate):
    with closing(sqlite3.connect(cli.DB)) as db:
        payload = json.loads(db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0])
        mutate(payload)
        db.execute("UPDATE subject SET payload=? WHERE id=1",
                   (json.dumps(payload),))
        db.commit()

@pytest.mark.parametrize("mutate", [
    lambda p: p["engine"].update(tick=HUGE),
    lambda p: p["engine"].update(tick=True),
    lambda p: p["engine"]["relationships"].update(
        {"x": {"familiarity": HUGE}}),
    lambda p: p["engine"]["sensorium"].update(noise=HUGE),
    lambda p: p["engine"]["sensorium"].update(noise=True),
    lambda p: p["engine"]["narrative"].update(
        {"pattern:a": _claim("pattern:a", HUGE)}),
    lambda p: p["engine"]["narrative"].update(
        {"pattern:a": _claim("pattern:a", True)}),
])
def test_cli_huge_bool_payload_zero_stdout(capsys, mutate):
    _init(capsys); _corrupt(mutate)
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

def test_cli_mood_residue_shapes_zero_stdout(capsys):
    _init(capsys)
    for body in ('{"residues": []}', '{"residues": {"fear": true}}',
                 '{"residues": {"fear": 1e999}}',
                 '{"residues": {"fear": ' + "1" + "0" * 400 + "}}"):
        Path(cli.MOOD).write_text(body)
        with pytest.raises(ValueError):
            cli.cmd_causality(argparse.Namespace())
        assert capsys.readouterr().out == ""

# Sidecars _subject() construction loads (not rows, but the CLI path
# reads them): present-null must not silently default to absent, and
# a read-only command must not reset/rewrite them.
CONSTRUCTION_SIDECARS = ["SALIENCE", "INTEROCEPTION", "FAMILIARITY",
    "AMBIVALENCE", "HABITS", "DORMANCY", "EXPECTATIONS",
    "PREDICTION_ERRORS"]

@pytest.mark.parametrize("attr", CONSTRUCTION_SIDECARS)
def test_cli_construction_sidecar_present_null(capsys, attr):
    _init(capsys)
    path = Path(getattr(cli, attr))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("null")
    with pytest.raises(ValueError):
        cli.cmd_causality(argparse.Namespace())
    assert capsys.readouterr().out == ""

@pytest.mark.parametrize("attr", CONSTRUCTION_SIDECARS)
def test_cli_construction_sidecar_null_not_rewritten(capsys, attr):
    _init(capsys)
    path = Path(getattr(cli, attr))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("null")
    try:
        cli.cmd_causality(argparse.Namespace())
    except ValueError:
        pass
    capsys.readouterr()
    assert path.read_text() == "null"  # not reset by read-only cmd

# --- read-only / determinism / dream ---------------------------------------

def _payload_hash():
    with closing(sqlite3.connect(f"file:{cli.DB}?mode=ro",
                                 uri=True)) as db:
        payload = db.execute(
            "SELECT payload FROM subject WHERE id=1").fetchone()[0]
    return hashlib.sha256(payload.encode()).hexdigest()

def test_cli_readonly_determinism_dream(capsys):
    _init(capsys)
    root = Path(cli.DB).parent
    def snap():
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "mind.db"}
    before, payload = snap(), _payload_hash()
    outs = []
    for _ in range(2):
        assert cli.cmd_causality(argparse.Namespace()) == 0
        outs.append(capsys.readouterr().out)
    assert outs[0] == outs[1] and outs[0]
    assert snap() == before and _payload_hash() == payload
    assert not any(n.endswith(".tmp") for n in snap())
    subject = cli._subject()
    subject.dream_tick(); subject.dream_tick()
    assert cli.cmd_causality(argparse.Namespace()) == 0
    assert capsys.readouterr().out == outs[0]
    # Dream bookkeeping may persist outside report inputs; spec
    # invariant is report inputs/output unchanged (above).

def test_determinism_insertion_order_and_distinct_rendering():
    s1 = _state(); s2 = _state()
    s1["engine"]["sensorium"] = dict(DEFAULTS, zz=0.5, aa=0.5)
    s2["engine"]["sensorium"] = dict(reversed(
        list(dict(DEFAULTS, aa=0.5, zz=0.5).items())))
    assert format_causality_report(_rep(state=s1)) == \
        format_causality_report(_rep(state=s2))
    # Distinct familiarity values that round alike at 4dp must not
    # render as one frozen-looking value.
    s = _state()
    s["engine"]["relationships"] = {
        "a": {"familiarity": 0.05501}, "b": {"familiarity": 0.05502}}
    row = _row(_rep(state=s), "relationship familiarity")
    assert row["class"] == "untested"
    text = format_causality_report(_rep(state=s))
    assert "0.05501" in text and "0.05502" in text

def test_negative_margin_mean_exact(tmp_path):
    cf = tmp_path / "cf.json"
    cf.write_text(json.dumps({"records": [_trace(150, -0.3),
                                          _trace(160, 0.1)]}))
    ev = _row(_rep(cf=cf), "formed-habit bypass")["evidence"]
    assert ev["margin_mean"] == pytest.approx(-0.1)

# --- writer-produced shapes not falsely rejected ----------------------------

def test_writer_shapes_accepted(tmp_path):
    s = _state()
    s["engine"]["relationships"] = {
        "a": {"familiarity": 0, "last_contact_tick": 200},
        "b": {"familiarity": 0.0}}  # missing stamp: undefined gap
    s["engine"]["sensorium"] = dict(DEFAULTS, light=1, noise=0,
                                    **{"": 0.5, "extra": 1})
    s["engine"]["narrative"] = {
        "pattern:a": dict(_claim("pattern:a", 0), valence=-1),
        "pattern:b": dict(_claim("pattern:b", 1), valence=1)}
    s["continuity"] = {"commitments": {"c1": {"due_tick": HUGE}}}
    rep = _rep(state=s, mood=({"fear": 0}, {"fear": 1},
               [SimpleNamespace(id="m0", concepts=()),
                SimpleNamespace(id="m1", concepts=None)], ("m0",)),
               sensitivities={"noise": 0, "light": 1.5})
    assert _row(rep, "relationship familiarity")["class"] == \
        "decorative"
    # Present-empty sidecars are defined measured zeros.
    cf = tmp_path / "cf.json"; cf.write_text('{"records": []}')
    gn = tmp_path / "gn.json"; gn.write_text('{"ticks": []}')
    mood_p = tmp_path / "mood.json"
    mood_p.write_text('{"residues": {}}')
    validate_mood_sidecar(mood_p)
    rep = _rep(cf=cf, gn=gn, mood=({}, {}, [], ()))
    assert "measured zero" in _row(rep, "mood-residue gain")["label"]

def test_gitignore_covers_tmp_shadows():
    root = Path(__file__).resolve().parents[1]
    assert "*.tmp" in (root / ".gitignore").read_text().splitlines()

def test_no_shadowing_or_regex_or_config_swap_in_module():
    src = (Path(__file__).resolve().parents[1]
           / "calibos_mind" / "causality.py").read_text()
    cli_src = (Path(__file__).resolve().parents[1]
               / "calibos_mind" / "cli.py").read_text()
    assert cli_src.count("def cmd_causality(") == 1
    assert "\nimport re" not in src and "from re " not in src
    assert "dataclasses.replace" not in src
    assert "monkeypatch" not in src


# --- named round-2 objections ----------------------------------------------

def test_view_ids_dict_is_wrong_type_not_id_collection():
    """view_ids writer shape is a collection of id strings; a dict
    silently iterating its keys is a wrong type accepted."""
    with pytest.raises(ValueError):
        _rep(mood=({}, {}, [], {"m0": 1}))

def test_concepts_dict_is_wrong_type_not_concept_collection():
    """Record concepts writer shape is a tuple of strings; a dict
    silently iterating its keys is a wrong type accepted."""
    rec = SimpleNamespace(id="m0", concepts={"fear": 1})
    with pytest.raises(ValueError):
        _rep(mood=({"fear": 0.2}, {"fear": 0.5}, [rec], ()))

def test_gains_near_miss_huge_int_is_malformed(tmp_path):
    """Near-miss is a per-tick count bounded by records; a 400-digit
    count is writer-impossible huge-int malformed input, like every
    other numeric field, not an evidence number to print."""
    gn = tmp_path / "gn.json"
    gn.write_text(json.dumps({"ticks": [
        {"tick": 10, "firings": [],
         "near_miss": {"state-congruent": HUGE, "mood-residue": 0}}]}))
    with pytest.raises(ValueError):
        _rep(gn=gn)
