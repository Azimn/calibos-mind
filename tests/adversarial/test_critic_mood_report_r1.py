"""Critic round 1 for the mood-gain observability report (Domain 9,
2026-12-07, spec research/specs/2026-12-07-mood-gain-observability.md).

Brief: spec + diff only. Attack tests run on synthetic /tmp stores,
never the live store.

Finding 1 (FAIL): the would-be-boosted "latent only" exclusion is
view-scoped, not gain-scoped. The spec defines would-be as "the gain's
latent reach", and the shipped docstring/CHANGELOG both state
"records already firing now are excluded". But mood_report excludes
only records already listed in boosted_now (i.e. in the live view and
firing). A record OUTSIDE the live view that fires right now under the
live fast deviations still lands in would-be-boosted — it is already
firing, not latent, yet the report presents it as latent reach, and
would_be_counts counts its pressure. A future Article 9 run quoting
those ids would overstate the latent reach by records that already
fire. Fix direction (builder's call): exclude every record firing
under the live (residues, fast) pair, not just those in boosted_now —
one-line change to the would-be loop condition. All builder tests are
unaffected: in them every record is in the view, so the two scopes
coincide.

Findings 2-5 are verified PASSes, kept as regression guards:
- boosted-now decisions match mood_residue_boost_for record by record
  across boundary values (threshold, FAST_SETTLED edge, missing fast
  entry, dual pressures, bare-string / unhashable concepts);
- reach counts are store-scoped (a record outside the view still
  counts) and exact, one count per record no matter how many of its
  concepts name the pressure;
- non-dict top-level sidecar raises ValueError before any report line
  (the builder's malformed-sidecar test covered invalid JSON,
  non-dict residues, non-numeric residue, NaN — but not the non-dict
  top level the spec lists);
- would-be counts stay honest once the latent rule is gain-scoped
  (see test 1's invariant form).

Observation (not a defect of this mutation, recorded for the file):
the pre-existing gain's fail-closed path on unhashable concepts is
order-dependent — `any(...)` short-circuits, so ("attachment",
["nested"]) fires while (["nested"], "attachment") returns 0.0
(measured in the boundary test). The report reuses the gain, so it
faithfully mirrors both orders; the reuse pin is what the boundary
test asserts.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import types
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import calibos_mind.cli as cli
from calibos_mind.mood import (
    FAST_SETTLED,
    MOOD_BOOST,
    MOOD_THRESHOLD,
    mood_report,
    mood_residue_boost_for,
)


def _tmp():
    return Path(tempfile.mkdtemp(prefix="critic-mood-report-r1-"))


def _rec(rid, concepts):
    r = types.SimpleNamespace()
    r.id = rid
    r.first_person = f"record {rid}."
    r.concepts = concepts
    return r


# -- Finding 1: would-be latent exclusion is view-scoped, not gain-scoped --

def test_critic_would_be_excludes_out_of_view_record_firing_now():
    """A record outside the live view that fires NOW under the live
    fast deviations is already firing, not latent — it must not appear
    in would-be-boosted (spec: 'the gain's latent reach'; shipped
    docstring: 'records already firing now are excluded').

    Premise measured, not assumed: the gain itself returns MOOD_BOOST
    for B on the live inputs before the report is consulted.
    """
    residues = {"attachment": 0.78, "trust": 0.49}
    fast = {"attachment": 0.0, "trust": 0.0}  # both settled: both fire now
    a = _rec("a", ("attachment",))
    b = _rec("b", ("attachment",))  # fires now, but NOT in the live view
    assert mood_residue_boost_for(b, residues, fast) == MOOD_BOOST
    rep = mood_report(residues, fast, [a, b], view_ids=["a"])
    assert rep["boosted_now"] == [
        {"id": "a", "pressures": ["attachment"]}]
    # B fires now, so it is not latent reach: it must be in neither list
    # beyond boosted_now's view scope — i.e. excluded from would-be.
    assert rep["would_be_boosted"] == [], rep["would_be_boosted"]
    assert rep["would_be_counts"] == {}


def test_critic_would_be_latent_invariant_over_mixed_view():
    """Invariant form: no would-be entry may fire under the LIVE fast
    deviations. Mix in-view / out-of-view records, a live-spike
    pressure, a settled pressure, and a pressure with no fast entry
    (which must never fire, fail closed like the gain)."""
    residues = {"attachment": 0.78, "trust": 0.49, "fear": 0.60}
    fast = {"attachment": 0.0, "trust": 0.5}  # trust live-spike; fear: no entry
    records = [
        _rec("in-settled", ("attachment",)),      # in view, fires now
        _rec("out-settled", ("attachment",)),     # out of view, fires now
        _rec("in-spike", ("trust",)),             # in view, latent only
        _rec("out-spike", ("trust",)),            # out of view, latent only
        _rec("no-fast", ("fear",)),               # never fires: no fast entry
        _rec("dual", ("attachment", "trust")),    # in view, fires now (att.)
        _rec("plain", ()),                        # never fires
    ]
    view_ids = ["in-settled", "in-spike", "dual"]
    # Premises measured against the gain itself.
    assert mood_residue_boost_for(records[1], residues, fast) == MOOD_BOOST
    assert mood_residue_boost_for(records[3], residues, fast) == 0.0
    assert mood_residue_boost_for(records[4], residues, fast) == 0.0
    settled_fast = {k: 0.0 for k in fast}
    assert mood_residue_boost_for(records[3], residues, settled_fast) == MOOD_BOOST
    rep = mood_report(residues, fast, records, view_ids=view_ids)
    would_be_ids = {e["id"] for e in rep["would_be_boosted"]}
    for rid in would_be_ids:
        rec = next(r for r in records if r.id == rid)
        assert mood_residue_boost_for(rec, residues, fast) == 0.0, (
            f"{rid} fires now but is listed as would-be (latent)")
        assert mood_residue_boost_for(rec, residues, settled_fast) == MOOD_BOOST, (
            f"{rid} listed as would-be but does not fire under settled fast")
    # The live-spike records (in and out of view) are the latent reach;
    # the settled records (in and out of view) are not.
    assert would_be_ids == {"in-spike", "out-spike"}, rep["would_be_boosted"]
    assert rep["would_be_counts"] == {"trust": 2}


# -- Verified PASSes (regression guards) -------------------------------------

def test_critic_boosted_now_matches_gain_across_boundaries():
    """Reuse pin: every boosted-now decision matches
    mood_residue_boost_for on the same inputs — threshold boundary,
    FAST_SETTLED boundary, missing fast entry, dual pressures,
    bare-string and unhashable concepts."""
    residues = {"attachment": 0.15, "trust": 0.149999, "fear": 0.9}
    fast = {"attachment": 0.05, "trust": 0.0}  # fear: no fast entry
    records = [
        _rec("at-threshold", ("attachment",)),       # 0.15, |0.05| -> fires
        _rec("below-threshold", ("trust",)),         # 0.149999 -> never
        _rec("no-fast-entry", ("fear",)),            # no fast entry -> never
        _rec("dual", ("attachment", "trust")),       # fires via attachment
    ]
    stringy = _rec("stringy", ("attachment",))
    stringy.concepts = "attachment"  # bare string: no substring match
    # Unhashable entry AFTER a firing concept: the gain's `any(...)`
    # short-circuits on "attachment" before ever evaluating the
    # unhashable entry, so the gain fires — measured, not assumed —
    # and the report must agree (reuse pin). The fail-closed path is
    # the unhashable entry FIRST (see listy_blocked below).
    listy = _rec("listy", ("attachment",))
    listy.concepts = ["attachment", ["nested"]]
    assert mood_residue_boost_for(listy, residues, fast) == MOOD_BOOST
    listy_blocked = _rec("listy-blocked", ("attachment",))
    listy_blocked.concepts = [["nested"], "attachment"]
    assert mood_residue_boost_for(listy_blocked, residues, fast) == 0.0
    records += [stringy, listy, listy_blocked]
    view_ids = [r.id for r in records]
    rep = mood_report(residues, fast, records, view_ids=view_ids)
    by_id = {r.id: r for r in records}
    for entry in rep["boosted_now"]:
        assert mood_residue_boost_for(
            by_id[entry["id"]], residues, fast) == MOOD_BOOST
    boosted_ids = {e["id"] for e in rep["boosted_now"]}
    for r in records:
        assert (mood_residue_boost_for(r, residues, fast) == MOOD_BOOST) == (
            r.id in boosted_ids), r.id
    assert boosted_ids == {"at-threshold", "dual", "listy"}
    assert rep["boosted_now"] == [
        {"id": "at-threshold", "pressures": ["attachment"]},
        {"id": "dual", "pressures": ["attachment"]},
        {"id": "listy", "pressures": ["attachment"]},
    ]
    # Just past the settled boundary the gain goes silent — and so must
    # the report (measured, not assumed).
    fast_live = {"attachment": 0.050001, "trust": 0.0}
    assert mood_residue_boost_for(
        records[0], residues, fast_live) == 0.0
    rep2 = mood_report(residues, fast_live, records, view_ids=view_ids)
    assert rep2["boosted_now"] == []


def test_critic_reach_counts_are_store_scoped_and_exact():
    """Reach counts run over ALL store records, not the admitted view:
    a record outside the view still counts; a record naming the same
    pressure twice (two concepts, one pressure) counts once; a record
    with no concepts counts never."""
    residues = {"attachment": 0.78, "trust": 0.49}
    fast = {"attachment": 0.0, "trust": 0.0}
    records = [
        _rec("in-view", ("attachment",)),
        _rec("out-view", ("attachment", "trust")),
        _rec("trust-only", ("trust",)),
        _rec("plain", ()),
        _rec("other", ("fear",)),
    ]
    rep = mood_report(residues, fast, records, view_ids=["in-view"])
    assert rep["reach_counts"] == {"attachment": 2, "trust": 2}, (
        "reach must count out-of-view carriers too, once each")


def test_critic_malformed_sidecar_non_dict_top_level():
    """Spec lists non-dict top level among the malformed sidecars that
    must raise ValueError before any report line; the builder's test
    covered the other three shapes but not this one."""
    for text in ("[1, 2]", '"just a string"', "null",
                 json.dumps({"residues": None})):
        cli.MOOD.write_text(text, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            with pytest.raises(ValueError):
                cli.cmd_mood(argparse.Namespace())
        assert buf.getvalue() == "", (
            f"{text!r}: partial report printed before the raise")
