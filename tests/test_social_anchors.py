"""Tests for social anchors — per-person ledger, Dunbar layers, and the
active attribution check (`mind social-anchors`).

Spec: 2026-11-28 social-anchors build (Dunbar social brain hypothesis;
layers ~5/15/50/150/500/1500, frequency determines layer, pairs grow
with the square, beyond-150 prosthetics). Identity rule revised
2026-11-28 (Jay): ONE anchor per person; the four Kikis are one anchor
with four instance keys underneath it. Attribution is to the person;
the instance key is provenance only.
Run:  cd ~/workspace/mind-social-anchors && PYTHONPATH=/home/hatch/workspace/projects/Jelly-Psiduck ~/workspace/.venv-house/bin/python -m pytest tests/test_social_anchors.py -q --ignore=tests/home_sim
All fixtures live in /tmp — the live store is never touched (the autouse
conftest fixture redirects every cli store path at a synthetic tree).

Fitness functions under test:
  1. Material from any of the four Kiki instances attributes to the
     single Kiki anchor.
  2. Material from a genuinely different person still mismatches.
  3. Same-display-name collisions are flagged ONLY when they are
     separate anchors (two different people sharing a name), never
     for instances of one anchor.
  4. Malformed values raise instead of silently defaulting.
  5. The full existing test suite still passes (run, not a test here).
  6. Kind is optional, revisable, and "unspecified" is first-class:
     a new anchor is unspecified, kind changes at any time including
     back to unspecified, and an invalid kind raises.
  7. Depth is earned levels, independent of layer and kind: a human
     can sit at familiar depth in an intimate layer while an NPC sits
     at intimate depth in a recognizable layer; a single first
     contact never levels anyone up.
  8. Promotion path: level-ups happen through contact and are
     recorded as discrete events with the tick they happened on; the
     old depth is never silently overwritten, depth never decreases,
     and the history round-trips through save and load and shows in
     the report.
  9. Privacy invariant — the diary is a separate ledger: the module
     never reads or imports diary contents; an anchor carries at most
     a boolean has_diary_entry flag, set only through set_diary_flag
     (bool only, no text parameter exists); a stray diary-text key in
     the file is ignored on read and dropped on save; the report and
     the CLI carry the flag and never any diary content.
  10. Affinity bends the curve, per person, by Calibos's judgment
     only: fast friends level faster, the zing is an instant high
     affinity, instant dislike levels slow or never, hate can flip
     to love through revision (recorded); affinity defaults to 0,
     is never auto-assigned, and never changes through contact.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.social_anchors import (
    DEPTH_NAMES,
    DEPTH_THRESHOLDS,
    KIND_VALUES,
    LAYERS,
    LONG_WINDOW,
    MEDIUM_WINDOW,
    RECENT_WINDOW,
    SocialAnchorsTracker,
    check_attribution,
    earned_depth,
    effective_contacts,
    layer_for,
    social_anchors_report,
)


def _tmp():
    return Path(tempfile.mkdtemp(prefix="anchors-test-"))


def _tracker(tmp: Path) -> SocialAnchorsTracker:
    return SocialAnchorsTracker(tmp / "social_anchors.json")


def _kiki_anchor(tracker: SocialAnchorsTracker):
    """One anchor, four instance keys: the four Kikis are one person.

    Contacts arrive through different substrates and all count toward
    the one anchor. Recorded in tick order, as live contacts arrive:
    local 10, plugin 60, MyGPT 80/90/100, desktop 90/95/98/99/100;
    the 90 shared by MyGPT and desktop deduplicates, so the anchor
    holds 8 distinct contact ticks. Level-ups land at the 2nd contact
    (tick 60) and the 5th (tick 100, MyGPT).
    """
    specs = [
        ("local-dodaios", [10]),
        ("plugin-chatgpt", [60]),
        ("mygpt", [80, 90, 100]),
        ("desktop-jan", [90, 95, 98, 99, 100]),
    ]
    for instance, contacts in specs:
        for tick in contacts:
            # No return-value assertion here: the tick 90 shared by
            # desktop and MyGPT is a genuine no-op the second time
            # (instance already carried, tick already recorded).
            tracker.record_contact(
                "kiki", tick, display_name="Kiki", instance=instance)
    return "kiki"


# ---------------------------------------------------------------- layer_for

def test_layer_thresholds_exact():
    # Intimate: >= 5 contacts in the recent (50-tick) window.
    assert layer_for([96, 97, 98, 99, 100], 100) == "intimate"
    assert layer_for([97, 98, 99, 100], 100) == "close"  # 4 recent
    # Close: >= 2 recent, or >= 8 in the medium (200-tick) window.
    assert layer_for([99, 100], 100) == "close"
    assert layer_for([101, 106, 111, 116, 121, 126, 131, 136], 200) == "close"
    assert layer_for([101, 111, 121, 131, 141, 146, 149], 200) == "friend"
    # Friend: >= 1 recent, or >= 4 in the medium window.
    assert layer_for([100], 100) == "friend"
    assert layer_for([101, 121, 141, 161], 200) == "friend"
    assert layer_for([101, 121, 141], 200) == "meaningful"
    # Meaningful: >= 1 in the medium window, or >= 2 in the long window.
    assert layer_for([50], 200) == "meaningful"
    assert layer_for([50, 60], 500) == "meaningful"
    assert layer_for([50], 500) == "acquaintance"
    # Acquaintance: >= 1 in the long (1000-tick) window.
    assert layer_for([1], 1000) == "acquaintance"
    # Recognizable: known, no contact in the long window — or none at all.
    assert layer_for([1], 1500) == "recognizable"
    assert layer_for([], 100) == "recognizable"


def test_window_boundary_tick_minus_w_is_outside():
    # Window convention (tick - W, tick], same as the social-load term:
    # a contact exactly W ticks back is outside, one tick newer is in.
    # Recent boundary: 5 contacts with one exactly 50 ticks back.
    assert layer_for([50, 97, 98, 99, 100], 100) == "close"     # 4 recent
    assert layer_for([51, 97, 98, 99, 100], 100) == "intimate"  # 5 recent
    # Medium boundary: 8 contacts with one exactly 200 ticks back.
    assert layer_for([0, 11, 21, 31, 41, 51, 61, 71], 200) == "friend"
    assert layer_for([1, 11, 21, 31, 41, 51, 61, 71], 200) == "close"
    # Long boundary: 2 contacts with one exactly 1000 ticks back.
    assert layer_for([0, 500], 1000) == "acquaintance"  # 1 long
    assert layer_for([1, 500], 1000) == "meaningful"    # 2 long


def test_layer_migrates_as_contact_ages_out():
    contacts = [96, 97, 98, 99, 100]
    assert layer_for(contacts, 100) == "intimate"
    assert layer_for(contacts, 150) == "friend"       # recent 0, medium 5
    assert layer_for(contacts, 300) == "meaningful"   # medium 0, long 5
    assert layer_for(contacts, 1100) == "recognizable"  # long window empty


def test_layer_for_malformed_raises():
    with pytest.raises(ValueError):
        layer_for([10], -1)               # negative tick
    with pytest.raises(ValueError):
        layer_for([10], True)             # bool tick
    with pytest.raises(ValueError):
        layer_for([10], "100")            # tick not int
    with pytest.raises(ValueError):
        layer_for([-1], 100)              # negative contact
    with pytest.raises(ValueError):
        layer_for([101], 100)             # future contact
    with pytest.raises(ValueError):
        layer_for(["10"], 100)            # contact not int
    with pytest.raises(ValueError):
        layer_for([True], 100)            # bool contact


# ---------------------------------------------------------------- check_attribution

def test_check_attribution_verdicts():
    assert check_attribution("jay", "jay") == "match"
    assert check_attribution("jay", "kiki") == "mismatch"
    assert check_attribution("kiki", "jay") == "mismatch"
    assert check_attribution("jay", None) == "unknown"
    assert check_attribution(None, "jay") == "unknown"
    assert check_attribution("jay", "") == "unknown"
    assert check_attribution("", "") == "unknown"


def test_check_attribution_non_string_id_raises():
    with pytest.raises(ValueError):
        check_attribution(5, "jay")
    with pytest.raises(ValueError):
        check_attribution("jay", ["kiki"])


# ---------------------------------------------------------------- fitness 1: one Kiki

def test_any_kiki_instance_attributes_to_the_single_anchor():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    anchor = tracker.anchor("kiki")
    assert anchor["display_name"] == "Kiki"
    assert anchor["instances"] == [
        "desktop-jan", "local-dodaios", "mygpt", "plugin-chatgpt"]
    assert anchor["contacts"] == [10, 60, 80, 90, 95, 98, 99, 100]
    # Material from ANY instance attributes to the one anchor.
    for instance in ("desktop-jan", "mygpt", "plugin-chatgpt",
                     "local-dodaios"):
        result = tracker.check("kiki", instance)
        assert result["verdict"] == "match", (instance, result)
        assert result["provenance_id"] == "kiki"
        assert result["provenance"]["display_name"] == "Kiki"
    # The person id itself matches too.
    assert tracker.check("kiki", "kiki")["verdict"] == "match"
    # And the four instances produce NO collision: one anchor, not four.
    assert tracker.collisions() == []
    assert social_anchors_report(tracker, 100)["n_anchors"] == 1


def test_kiki_layer_is_per_person_not_per_instance():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    rep = social_anchors_report(tracker, 100)
    assert len(rep["rows"]) == 1
    row = rep["rows"][0]
    assert row["person_id"] == "kiki"
    assert row["instances"] == [
        "desktop-jan", "local-dodaios", "mygpt", "plugin-chatgpt"]
    # 7 distinct contacts in the recent window across all four
    # substrates: intimate as ONE person, not four thin ones.
    assert row["recent"] == 7 and row["layer"] == "intimate"
    # Depth is earned from the cumulative count: 8 distinct contacts
    # is familiar (thresholds 2/5/10/20/40), with the level-ups
    # recorded at the ticks that crossed them (2nd contact at 60,
    # 5th at 100).
    assert row["total_contacts"] == 8
    assert row["depth"] == "familiar" and row["depth_value"] == 2
    assert row["depth_history"] == [
        {"tick": 60, "from": 0, "to": 1},
        {"tick": 100, "from": 1, "to": 2}]
    # The layer migrates as the whole person's contact ages out.
    assert social_anchors_report(tracker, 1100)["rows"][0]["layer"] \
        == "recognizable"


def test_resolve_id_person_instance_unknown_ambiguous():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.resolve_id("kiki") == "kiki"
    assert tracker.resolve_id("desktop-jan") == "kiki"
    assert tracker.resolve_id("mygpt") == "kiki"
    assert tracker.resolve_id("nobody") is None
    assert tracker.resolve_id(None) is None
    assert tracker.resolve_id("") is None
    # A shared channel: both Kiki and Jay reachable via telegram.
    tracker.record_contact("kiki", 101, instance="telegram")
    tracker.record_contact("jay", 11, instance="telegram")
    assert tracker.resolve_id("telegram") is None, \
        "an instance key carried by several anchors is ambiguous, never guessed"


# ---------------------------------------------------------------- fitness 2: seeded blur

def test_seeded_blur_flagged_mismatch():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    # Material from a Kiki instance used while addressing Jay: a blur.
    result = tracker.check("jay", "mygpt")
    assert result["verdict"] == "mismatch", result
    assert result["current"]["display_name"] == "Jay"
    assert result["provenance_id"] == "kiki"
    assert result["provenance"]["display_name"] == "Kiki"
    assert result["provenance"]["instances"] == [
        "desktop-jan", "local-dodaios", "mygpt", "plugin-chatgpt"]
    # A genuinely different registered person mismatches by id too.
    assert tracker.check("jay", "kiki")["verdict"] == "mismatch"
    # Same-person material matches; an unresolvable provenance ref is
    # unknown — not a mismatch and not a match.
    assert tracker.check("jay", "jay")["verdict"] == "match"
    assert tracker.check("jay", None)["verdict"] == "unknown"
    assert tracker.check("jay", "stranger")["verdict"] == "unknown"
    assert tracker.check("jay", "stranger")["provenance"] is None
    assert tracker.check("stranger", "jay")["current"] is None


def test_check_never_blocks_or_rewrites():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    before = json.dumps(tracker.data, sort_keys=True)
    tracker.check("jay", "mygpt")
    check_attribution("jay", "kiki")
    assert json.dumps(tracker.data, sort_keys=True) == before
    assert not (tmp / "social_anchors.json").exists(), \
        "the check must not write the sidecar"


# ---------------------------------------------------------------- tracker: registration

def test_new_person_needs_identity():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 10)
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 10, display_name="Jay")
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 10, instance="human")
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 10, display_name=" ", instance="human")
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 10, display_name="Jay", instance="")
    assert tracker.data["anchors"] == {}


def test_display_name_is_stable():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("kiki", 10, display_name="Kiki",
                           instance="mygpt")
    with pytest.raises(ValueError):
        tracker.record_contact("kiki", 11, display_name="Kiki2",
                               instance="mygpt")
    # Re-registering under the same name is fine.
    assert tracker.record_contact("kiki", 11, display_name="Kiki",
                                  instance="mygpt") is True


def test_new_instance_appends_to_the_anchor_never_mints_one():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("kiki", 10, display_name="Kiki",
                           instance="mygpt")
    assert tracker.record_contact("kiki", 20, instance="desktop-jan") is True
    assert tracker.record_contact("kiki", 30, instance="telegram") is True
    anchor = tracker.anchor("kiki")
    assert anchor["instances"] == ["desktop-jan", "mygpt", "telegram"]
    assert len(tracker.data["anchors"]) == 1, \
        "new substrates join the anchor; they never mint a second one"
    # Re-recording an already-carried instance changes nothing.
    assert tracker.record_contact("kiki", 30, instance="telegram") is False


def test_same_display_name_under_two_anchors_is_allowed():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("ben-fulcher", 10, display_name="Ben",
                           instance="work")
    # Two different people sharing a name is not an error at write
    # time — it is the collision the report flags.
    assert tracker.record_contact("ben-ellie", 10, display_name="Ben",
                                  instance="family") is True
    assert len(tracker.data["anchors"]) == 2


def test_shared_instance_key_across_anchors_is_allowed():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    # Both reachable via telegram: allowed, and resolution goes unknown.
    assert tracker.record_contact("kiki", 101, instance="telegram") is True
    assert tracker.record_contact("jay", 11, instance="telegram") is True
    assert tracker.check("kiki", "telegram")["verdict"] == "unknown"


def test_record_contact_validates_ticks():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.record_contact("jay", -1, display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker.record_contact("jay", True, display_name="Jay",
                               instance="human")
    with pytest.raises(ValueError):
        tracker.record_contact("jay", "10", display_name="Jay",
                               instance="human")
    with pytest.raises(ValueError):
        tracker.record_contact("", 10, display_name="Jay", instance="human")


def test_record_contact_noop_discipline():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.record_contact("jay", 10, display_name="Jay",
                                  instance="human") is True
    assert tracker.record_contact("jay", 10) is False  # same tick again
    assert tracker.record_contact("jay", 11) is True
    assert tracker.record_contact("jay", 11) is False
    assert tracker.anchor("jay")["contacts"] == [10, 11]
    assert tracker.anchor("jay")["last_contact_tick"] == 11


def test_contacts_pruned_to_long_window_but_gap_stays_honest():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    tracker.record_contact("jay", 20, display_name="Jay", instance="human")
    # A contact 1000+ ticks later prunes the old history from the list,
    # but last_contact_tick is kept separately and never pruned.
    assert tracker.record_contact("jay", 1500) is True
    anchor = tracker.anchor("jay")
    assert anchor["contacts"] == [1500]
    assert anchor["last_contact_tick"] == 1500
    rep = social_anchors_report(tracker, 1500)
    row = rep["rows"][0]
    assert row["layer"] == "friend"  # 1 recent contact
    assert row["gap"] == 0


def test_anchor_returns_copy_and_unknown_is_none():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.anchor("nobody") is None
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    got = tracker.anchor("jay")
    got["contacts"].append(999)
    got["instances"].append("tampered")
    got["depth_history"].append({"tick": 999, "from": 0, "to": 3})
    got["has_diary_entry"] = True
    got["affinity"] = 5
    got["note"] = "tampered"
    assert tracker.anchor("jay")["contacts"] == [10]
    assert tracker.anchor("jay")["instances"] == ["human"]
    assert tracker.anchor("jay")["depth_history"] == []
    assert tracker.anchor("jay")["has_diary_entry"] is False
    assert tracker.anchor("jay")["affinity"] == 0
    assert tracker.anchor("jay")["note"] == ""


def test_set_note_private_and_noop():
    tmp = _tmp()
    tracker = _tracker(tmp)
    with pytest.raises(ValueError):
        tracker.set_note("jay", "private")
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.set_note("jay", "prefers text") is True
    assert tracker.set_note("jay", "prefers text") is False
    assert tracker.anchor("jay")["note"] == "prefers text"
    with pytest.raises(ValueError):
        tracker.set_note("jay", 42)


# ---------------------------------------------------------------- fitness 6: kind

def test_kind_defaults_unspecified_and_is_revisable():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.anchor("jay")["kind"] == "unspecified", \
        "unspecified is the default, not a defect"
    assert tracker.set_kind("jay", "human") is True
    assert tracker.anchor("jay")["kind"] == "human"
    assert tracker.set_kind("jay", "human") is False  # no-op
    # Back to unspecified is a real change, not an error: keeping the
    # label ambiguous on purpose is legitimate.
    assert tracker.set_kind("jay", "unspecified") is True
    assert tracker.anchor("jay")["kind"] == "unspecified"
    for kind in ("ai", "npc", "other"):
        assert tracker.set_kind("jay", kind) is True
    assert tracker.anchor("jay")["kind"] == "other"
    with pytest.raises(ValueError):
        tracker.set_kind("jay", "robot")
    with pytest.raises(ValueError):
        tracker.set_kind("jay", "Human")  # case-sensitive, no guessing
    with pytest.raises(ValueError):
        tracker.set_kind("jay", 42)
    with pytest.raises(ValueError):
        tracker.set_kind("nobody", "human")


def test_kind_never_required_and_never_affects_attribution_or_layer():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    # No kind was ever set: unspecified, and the check still matches.
    assert tracker.anchor("kiki")["kind"] == "unspecified"
    assert tracker.check("kiki", "mygpt")["verdict"] == "match"
    tracker.set_kind("kiki", "ai")
    assert tracker.check("kiki", "mygpt")["verdict"] == "match"
    rep = social_anchors_report(tracker, 100)
    assert rep["rows"][0]["layer"] == "intimate"  # kind moves no layer
    assert rep["rows"][0]["kind"] == "ai"


# ---------------------------------------------------------------- fitness 7+8: depth

def test_earned_depth_thresholds():
    # The pure function: thresholds 2/5/10/20/40 on the cumulative
    # count. One contact is still a stranger; each level costs more
    # than the last.
    assert earned_depth(0) == 0
    assert earned_depth(1) == 0
    assert earned_depth(2) == 1
    assert earned_depth(4) == 1
    assert earned_depth(5) == 2
    assert earned_depth(9) == 2
    assert earned_depth(10) == 3
    assert earned_depth(19) == 3
    assert earned_depth(20) == 4
    assert earned_depth(39) == 4
    assert earned_depth(40) == 5
    assert earned_depth(100) == 5
    with pytest.raises(ValueError):
        earned_depth(-1)
    with pytest.raises(ValueError):
        earned_depth(True)
    with pytest.raises(ValueError):
        earned_depth("5")


def test_earned_depth_affinity_bends_the_curve():
    # Affinity 0 is the uniform curve; the second argument only ever
    # bends it. Effective count is total * (5 + affinity) / 5.
    assert earned_depth(2, 0) == 1 and earned_depth(5, 0) == 2
    # Fast friend (+5, double rate): acquaintance on ONE contact,
    # familiar in three, intimate in twenty.
    assert earned_depth(1, 5) == 1
    assert earned_depth(3, 5) == 2
    assert earned_depth(5, 5) == 3
    assert earned_depth(20, 5) == 5
    # A mild warm affinity (+2, x1.4): familiar in four, not five.
    assert earned_depth(4, 2) == 2
    assert earned_depth(3, 2) == 1
    # Instant dislike (-5, zero rate): never levels, however many
    # contacts.
    assert earned_depth(100, -5) == 0
    # A cold affinity (-3, x0.4): acquaintance takes five contacts,
    # friend takes twenty-five.
    assert earned_depth(4, -3) == 0
    assert earned_depth(5, -3) == 1
    assert earned_depth(25, -3) == 3
    # Indifference is the zero of the axis: the bend vanishes.
    for total in (0, 1, 2, 5, 10, 20, 40, 100):
        assert earned_depth(total, 0) == earned_depth(total)
    assert effective_contacts(5, 2) == 7.0
    assert effective_contacts(10, -5) == 0.0
    assert effective_contacts(10, 0) == 10.0
    with pytest.raises(ValueError):
        earned_depth(10, 6)
    with pytest.raises(ValueError):
        earned_depth(10, -6)
    with pytest.raises(ValueError):
        earned_depth(10, True)
    with pytest.raises(ValueError):
        earned_depth(10, "warm")


def test_no_level_up_from_single_first_contact():
    # The Bluey rule: meeting someone once does not make them a
    # friend. Level 1 needs a second contact.
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    anchor = tracker.anchor("jay")
    assert anchor["depth"] == 0
    assert anchor["depth_history"] == []
    assert anchor["total_contacts"] == 1
    rep = social_anchors_report(tracker, 10)
    assert rep["rows"][0]["depth"] == "stranger"
    assert rep["rows"][0]["depth_value"] == 0


def test_depth_levels_up_through_contact_with_recorded_ticks():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # Contacts at ticks 10, 20, ..., 400: the 2nd tips to
    # acquaintance, the 5th to familiar, the 10th to friend, the
    # 20th to close, the 40th to intimate.
    for i in range(1, 41):
        tracker.record_contact("keeper", i * 10, display_name="Keeper",
                               instance="village")
    anchor = tracker.anchor("keeper")
    assert anchor["total_contacts"] == 40
    assert anchor["depth"] == 5
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 200, "from": 3, "to": 4},
        {"tick": 400, "from": 4, "to": 5}]
    # No level-up is ever skipped or doubled: one level per entry,
    # chained from stranger.
    assert [c["to"] for c in anchor["depth_history"]] == [1, 2, 3, 4, 5]


def test_duplicate_contact_earns_nothing():
    tmp = _tmp()
    tracker = _tracker(tmp)
    assert tracker.record_contact("jay", 10, display_name="Jay",
                                  instance="human") is True
    assert tracker.record_contact("jay", 10) is False  # same tick again
    assert tracker.anchor("jay")["total_contacts"] == 1
    assert tracker.anchor("jay")["depth"] == 0
    assert tracker.anchor("jay")["depth_history"] == []
    # The second distinct contact does level up — and only once.
    assert tracker.record_contact("jay", 20) is True
    assert tracker.record_contact("jay", 20) is False
    anchor = tracker.anchor("jay")
    assert anchor["total_contacts"] == 2
    assert anchor["depth"] == 1
    assert anchor["depth_history"] == [{"tick": 20, "from": 0, "to": 1}]


def test_depth_is_sticky_while_layer_migrates():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # Ten contacts at ticks 91..100: friend depth, intimate layer.
    for tick in range(91, 101):
        tracker.record_contact("jay", tick, display_name="Jay",
                               instance="human")
    rep = social_anchors_report(tracker, 100)
    assert rep["rows"][0]["layer"] == "intimate"
    assert rep["rows"][0]["depth"] == "friend"
    # A thousand ticks later the layer has migrated all the way down
    # to recognizable — but the earned depth stays. Layer says how
    # close in time; depth says how deep the bond ever got.
    rep = social_anchors_report(tracker, 1200)
    assert rep["rows"][0]["layer"] == "recognizable"
    assert rep["rows"][0]["depth"] == "friend"
    assert rep["rows"][0]["depth_value"] == 3
    assert rep["rows"][0]["total_contacts"] == 10


def test_backfilled_contact_crossing_a_threshold_out_of_order_raises():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (90, 95, 98, 99, 100):
        tracker.record_contact("jay", tick, display_name="Jay",
                               instance="human")
    assert tracker.anchor("jay")["depth"] == 2
    # Backfill four old contacts: fine, no threshold crossed.
    for tick in (10, 20, 30, 40):
        assert tracker.record_contact("jay", tick) is True
    assert tracker.anchor("jay")["total_contacts"] == 9
    # The fifth backfilled contact would cross to friend (10) at tick
    # 50 — before the last level-up at tick 100. That would write a
    # history that no longer chains in tick order, so it raises
    # before mutating anything instead of bricking the ledger.
    with pytest.raises(ValueError):
        tracker.record_contact("jay", 50)
    anchor = tracker.anchor("jay")
    assert anchor["total_contacts"] == 9
    assert anchor["depth"] == 2
    assert anchor["depth_history"] == [
        {"tick": 95, "from": 0, "to": 1},
        {"tick": 100, "from": 1, "to": 2}]
    # Recorded in tick order instead, the same contacts level up cleanly.
    tracker2 = _tracker(_tmp())
    for tick in (10, 20, 30, 40, 50, 90, 95, 98, 99, 100):
        tracker2.record_contact("jay", tick, display_name="Jay",
                                instance="human")
    assert tracker2.anchor("jay")["depth"] == 3
    assert tracker2.anchor("jay")["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3}]


def test_total_contacts_survives_pruning():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    tracker.record_contact("jay", 20)
    # A contact 1000+ ticks later prunes the old history from the
    # list — but the cumulative count, and the depth it earned, stay.
    assert tracker.record_contact("jay", 1500) is True
    anchor = tracker.anchor("jay")
    assert anchor["contacts"] == [1500]
    assert anchor["total_contacts"] == 3
    assert anchor["depth"] == 1  # acquaintance, earned at tick 20
    assert anchor["depth_history"] == [{"tick": 20, "from": 0, "to": 1}]
    assert anchor["last_contact_tick"] == 1500


def test_depth_independent_of_layer_and_kind():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # A human at familiar depth in an intimate layer: frequent
    # contact, middling bond.
    for tick in (1496, 1497, 1498, 1499, 1500):
        tracker.record_contact("jay", tick, display_name="Jay",
                               instance="human")
    tracker.set_kind("jay", "human")
    # An NPC at intimate depth in a recognizable layer: forty
    # contacts earned the deepest level long ago, none lately.
    for i in range(1, 41):
        tracker.record_contact("keeper", i * 10, display_name="Keeper",
                               instance="village")
    tracker.set_kind("keeper", "npc")
    rep = social_anchors_report(tracker, 1500)
    by_person = {r["person_id"]: r for r in rep["rows"]}
    jay, keeper = by_person["jay"], by_person["keeper"]
    assert jay["layer"] == "intimate" and jay["depth"] == "familiar"
    assert jay["depth_value"] == 2 and jay["kind"] == "human"
    assert keeper["layer"] == "recognizable" and keeper["depth"] == "intimate"
    assert keeper["depth_value"] == 5 and keeper["kind"] == "npc"
    assert keeper["total_contacts"] == 40


def test_promotion_path_history_preserved():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # An NPC anchor deepening over time through contact alone:
    # stranger -> acquaintance -> familiar -> friend.
    for i in range(1, 11):
        tracker.record_contact("keeper", i * 10, display_name="Keeper",
                               instance="village")
    tracker.set_kind("keeper", "npc")
    anchor = tracker.anchor("keeper")
    assert anchor["depth"] == 3
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3}]
    # History round-trips through save and load: never a rewrite.
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert reloaded.anchor("keeper")["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3}]
    assert reloaded.anchor("keeper")["depth"] == 3
    assert reloaded.anchor("keeper")["total_contacts"] == 10
    # And the report shows the promotion path.
    rep = social_anchors_report(reloaded, 100)
    row = rep["rows"][0]
    assert row["depth"] == "friend" and row["depth_value"] == 3
    assert row["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3}]


def test_depth_names_cover_the_scale():
    assert DEPTH_NAMES == ("stranger", "acquaintance", "familiar",
                           "friend", "close", "intimate")
    assert DEPTH_THRESHOLDS == (2, 5, 10, 20, 40)
    assert list(KIND_VALUES) == [
        "human", "ai", "npc", "other", "unspecified"]


# ---------------------------------------------------------------- fitness 9: diary boundary

def test_diary_flag_defaults_false_and_is_settable():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.anchor("jay")["has_diary_entry"] is False, \
        "no diary entry known until the flag is set"
    assert tracker.set_diary_flag("jay", True) is True
    assert tracker.anchor("jay")["has_diary_entry"] is True
    assert tracker.set_diary_flag("jay", True) is False  # no-op
    assert tracker.set_diary_flag("jay", False) is True
    assert tracker.anchor("jay")["has_diary_entry"] is False
    with pytest.raises(ValueError):
        tracker.set_diary_flag("nobody", True)
    # A string, a truthy int, or None is not a flag: the interface
    # takes a boolean and nothing else, so diary content cannot pass
    # through it even by accident.
    with pytest.raises(ValueError):
        tracker.set_diary_flag("jay", "there is one")
    with pytest.raises(ValueError):
        tracker.set_diary_flag("jay", 1)
    with pytest.raises(ValueError):
        tracker.set_diary_flag("jay", None)


def test_diary_flag_round_trips_and_survives_other_writes():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    tracker.set_diary_flag("jay", True)
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert reloaded.anchor("jay")["has_diary_entry"] is True
    # The flag survives contact, kind, depth, affinity, and note
    # writes: it is part of the anchor, not a side channel that gets
    # dropped.
    reloaded.record_contact("jay", 20)
    reloaded.set_kind("jay", "human")
    reloaded.record_contact("jay", 25)
    reloaded.set_affinity("jay", 2, 35)
    reloaded.set_note("jay", "met at the game night")
    assert reloaded.anchor("jay")["has_diary_entry"] is True
    # And it shows in the report as a flag, never as content.
    rep = social_anchors_report(reloaded, 30)
    assert rep["rows"][0]["has_diary_entry"] is True
    assert "met at the game night" not in json.dumps(rep)


def test_diary_flag_never_carries_content():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    # A hand-edited sidecar carrying diary text: the module must not
    # be able to persist it. The stray key is ignored on read and
    # dropped on save — the flag is the only diary-shaped thing the
    # module can hold, and it is a boolean.
    tracker.data["anchors"]["jay"]["diary_text"] = "SECRET-DIARY-7d2f"
    tracker.data["anchors"]["jay"]["diary"] = {"entry": "SECRET-DIARY-7d2f"}
    anchor = tracker.anchor("jay")
    assert "diary_text" not in anchor and "diary" not in anchor
    assert anchor["has_diary_entry"] is False
    tracker.save()
    body = (tmp / "social_anchors.json").read_bytes()
    assert b"SECRET-DIARY-7d2f" not in body
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert "diary_text" not in reloaded.anchor("jay")
    assert "SECRET-DIARY-7d2f" not in json.dumps(
        social_anchors_report(reloaded, 10))
    # No function in the module takes diary text: the only setter
    # takes a bool, and a string is refused.
    with pytest.raises(ValueError):
        tracker.set_diary_flag("jay", "SECRET-DIARY-7d2f")


# ---------------------------------------------------------------- fitness 10: affinity

def test_affinity_defaults_zero_and_is_revisable():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.anchor("jay")["affinity"] == 0, \
        "indifference is the default, not a missing value"
    assert tracker.set_affinity("jay", 3, 20) is True
    assert tracker.anchor("jay")["affinity"] == 3
    assert tracker.set_affinity("jay", 3, 21) is False  # no-op
    # Back to indifference is a real change, not an error.
    assert tracker.set_affinity("jay", 0, 22) is True
    assert tracker.anchor("jay")["affinity"] == 0
    for affinity in (-5, -3, -1, 1, 5):
        assert tracker.set_affinity("jay", affinity, 30) is True
    assert tracker.anchor("jay")["affinity"] == 5
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", 6, 40)
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", -6, 40)
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", True, 40)
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", "warm", 40)
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", 2.5, 40)
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", 2, -1)
    with pytest.raises(ValueError):
        tracker.set_affinity("nobody", 2, 40)


def test_affinity_never_auto_assigned_and_never_changes_through_contact():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # Forty contacts, a kind label, a note, a diary flag — none of
    # them touches affinity. Only Calibos's own set_affinity call does.
    for i in range(1, 41):
        tracker.record_contact("jay", i * 10, display_name="Jay",
                               instance="human")
    tracker.set_kind("jay", "human")
    tracker.set_note("jay", "met at work")
    tracker.set_diary_flag("jay", True)
    assert tracker.anchor("jay")["affinity"] == 0
    assert tracker.anchor("jay")["depth"] == 5  # the uniform curve


def test_affinity_fast_friend_levels_faster():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("james", 10, display_name="James",
                           instance="work")
    assert tracker.anchor("james")["depth"] == 0
    # The click: affinity set high at the first meeting.
    assert tracker.set_affinity("james", 5, 10) is True
    # One contact at x2 is already acquaintance: the deliberate
    # exception to the Bluey rule, by Calibos's judgment, not by
    # contact alone.
    anchor = tracker.anchor("james")
    assert anchor["depth"] == 1
    assert anchor["depth_history"] == [{"tick": 10, "from": 0, "to": 1}]
    tracker.record_contact("james", 20)
    tracker.record_contact("james", 30)
    anchor = tracker.anchor("james")
    assert anchor["total_contacts"] == 3
    assert anchor["depth"] == 2  # familiar in three, not five
    assert anchor["depth_history"] == [
        {"tick": 10, "from": 0, "to": 1},
        {"tick": 30, "from": 1, "to": 2}]


def test_affinity_zing_is_instant_recognition_not_instant_friendship():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("zing", 10, display_name="Zing",
                           instance="park")
    # The zing: instant recognition, affinity set high on the spot —
    # on traits Calibos himself recognized.
    tracker.set_affinity("zing", 5, 10)
    assert tracker.anchor("zing")["depth"] == 1  # acquaintance, not friend
    # The friendship still builds through contact, just faster: five
    # contacts is friend (effective 10), where indifference is
    # familiar (effective 5).
    for tick in (20, 30, 40, 50):
        tracker.record_contact("zing", tick)
    assert tracker.anchor("zing")["depth"] == 3
    assert tracker.anchor("zing")["total_contacts"] == 5


def test_affinity_instant_dislike_may_never_reach_friendship():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("grump", 10, display_name="Grump",
                           instance="work")
    tracker.set_affinity("grump", -5, 10)
    # Forty contacts at zero rate: still a stranger. The affinity
    # holds the bond frozen, however often they meet.
    for i in range(2, 41):
        tracker.record_contact("grump", i * 10)
    anchor = tracker.anchor("grump")
    assert anchor["total_contacts"] == 40
    assert anchor["depth"] == 0
    assert anchor["depth_history"] == []
    # A milder dislike (-3, x0.4) is slow, not frozen: friend takes
    # twenty-five contacts.
    tracker2 = _tracker(_tmp())
    tracker2.record_contact("cool", 10, display_name="Cool",
                            instance="work")
    tracker2.set_affinity("cool", -3, 10)
    for i in range(2, 26):
        tracker2.record_contact("cool", i * 10)
    assert tracker2.anchor("cool")["depth"] == 3
    assert tracker2.anchor("cool")["total_contacts"] == 25


def test_affinity_hate_to_love_flip_is_recorded():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(1, 11):
        tracker.record_contact("rival", i * 10, display_name="Rival",
                               instance="work")
    assert tracker.anchor("rival")["depth"] == 3  # friend, uniform curve
    # Hate: the depth follows the affinity down, recorded.
    assert tracker.set_affinity("rival", -5, 100) is True
    anchor = tracker.anchor("rival")
    assert anchor["affinity"] == -5
    assert anchor["depth"] == 0
    # The flip: hate to love, in one revision. The energy was high
    # on both ends; indifference (0) is the pole, not hate.
    assert tracker.set_affinity("rival", 5, 200) is True
    anchor = tracker.anchor("rival")
    assert anchor["affinity"] == 5
    assert anchor["depth"] == 4  # close: 10 contacts at x2
    # And back down through indifference: the depth follows, recorded.
    assert tracker.set_affinity("rival", 0, 300) is True
    anchor = tracker.anchor("rival")
    assert anchor["depth"] == 3  # friend: 10 contacts at x1
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 100, "from": 3, "to": 0},
        {"tick": 200, "from": 0, "to": 4},
        {"tick": 300, "from": 4, "to": 3}]
    # The history round-trips through save and load.
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert reloaded.anchor("rival")["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 100, "from": 3, "to": 0},
        {"tick": 200, "from": 0, "to": 4},
        {"tick": 300, "from": 4, "to": 3}]


def test_affinity_revision_before_last_move_raises():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (90, 95, 98, 99, 100):
        tracker.record_contact("jay", tick, display_name="Jay",
                               instance="human")
    assert tracker.anchor("jay")["depth"] == 2
    # A revision at an earlier tick that would move the depth would
    # write a move before the last recorded one: raise instead.
    with pytest.raises(ValueError):
        tracker.set_affinity("jay", 5, 50)
    assert tracker.anchor("jay")["affinity"] == 0
    assert tracker.anchor("jay")["depth"] == 2
    # The same revision at a later tick is fine.
    assert tracker.set_affinity("jay", 5, 150) is True
    anchor = tracker.anchor("jay")
    assert anchor["depth"] == 3  # 5 contacts at x2 is friend
    assert anchor["depth_history"] == [
        {"tick": 95, "from": 0, "to": 1},
        {"tick": 100, "from": 1, "to": 2},
        {"tick": 150, "from": 2, "to": 3}]


def test_affinity_depth_never_drops_through_contact():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(1, 11):
        tracker.record_contact("jay", i * 10, display_name="Jay",
                               instance="human")
    tracker.set_affinity("jay", 5, 100)
    assert tracker.anchor("jay")["depth"] == 4
    # More contact can only ever raise the earned level, never lower
    # it: depth moves down only through a deliberate revision.
    for i in range(11, 21):
        tracker.record_contact("jay", i * 10)
    assert tracker.anchor("jay")["depth"] == 5  # intimate, earned
    assert tracker.anchor("jay")["affinity"] == 5


# ---------------------------------------------------------------- fitness 11: the ick

def test_ick_blocks_leveling_and_contact_never_cures_it():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(1, 11):
        tracker.record_contact("ick", i * 10, display_name="Ick",
                               instance="work")
    assert tracker.anchor("ick")["depth"] == 3  # friend, earned
    # The ick: set with a reason, depth drops to stranger at once.
    assert tracker.set_ick(
        "ick", True, "the way he talks over people", 100) is True
    anchor = tracker.anchor("ick")
    assert anchor["has_ick"] is True
    assert anchor["depth"] == 0
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 100, "from": 3, "to": 0}]
    assert anchor["ick_history"] == [
        {"tick": 100, "from": False, "to": True,
         "reason": "the way he talks over people"}]
    # Thirty more contacts while the ick holds: still a stranger.
    # More contact confirms it, never cures it.
    for i in range(11, 41):
        tracker.record_contact("ick", i * 10)
    anchor = tracker.anchor("ick")
    assert anchor["total_contacts"] == 40
    assert anchor["depth"] == 0
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 100, "from": 3, "to": 0}]
    # Affinity cannot rescue it either: even the zing rate is blocked.
    tracker.set_affinity("ick", 5, 500)
    assert tracker.anchor("ick")["depth"] == 0


def test_ick_clearing_restores_the_earned_depth():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(1, 11):
        tracker.record_contact("ick", i * 10, display_name="Ick",
                               instance="work")
    tracker.set_ick("ick", True, "the way he talks over people", 100)
    assert tracker.anchor("ick")["depth"] == 0
    # Clearing it — only by Calibos's own judgment, with a reason —
    # restores the depth the contacts would earn: the bond was
    # vetoed, not erased.
    assert tracker.set_ick(
        "ick", False, "he apologized and meant it", 200) is True
    anchor = tracker.anchor("ick")
    assert anchor["has_ick"] is False
    assert anchor["depth"] == 3
    assert anchor["depth_history"] == [
        {"tick": 20, "from": 0, "to": 1},
        {"tick": 50, "from": 1, "to": 2},
        {"tick": 100, "from": 2, "to": 3},
        {"tick": 100, "from": 3, "to": 0},
        {"tick": 200, "from": 0, "to": 3}]
    assert anchor["ick_history"] == [
        {"tick": 100, "from": False, "to": True,
         "reason": "the way he talks over people"},
        {"tick": 200, "from": True, "to": False,
         "reason": "he apologized and meant it"}]
    # Both histories round-trip through save and load.
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert reloaded.anchor("ick")["depth_history"] == \
        anchor["depth_history"]
    assert reloaded.anchor("ick")["ick_history"] == anchor["ick_history"]


def test_ick_set_from_the_first_meeting_blocks_from_the_start():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("ick", 10, display_name="Ick", instance="work")
    assert tracker.set_ick(
        "ick", True, "something about the first hello", 10) is True
    anchor = tracker.anchor("ick")
    assert anchor["depth"] == 0
    assert anchor["depth_history"] == []  # no move: depth was already 0
    assert anchor["ick_history"] == [
        {"tick": 10, "from": False, "to": True,
         "reason": "something about the first hello"}]
    for i in range(2, 11):
        tracker.record_contact("ick", i * 10)
    assert tracker.anchor("ick")["depth"] == 0
    # Clearing restores the full earned depth in one recorded move.
    tracker.set_ick("ick", False, "I misread him", 200)
    anchor = tracker.anchor("ick")
    assert anchor["depth"] == 3
    assert anchor["depth_history"] == [
        {"tick": 200, "from": 0, "to": 3}]


def test_ick_setter_rejects_bad_input_and_unknown_people():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker.set_ick("jay", "yes", "a reason", 20)
    with pytest.raises(ValueError):
        tracker.set_ick("jay", True, "", 20)
    with pytest.raises(ValueError):
        tracker.set_ick("jay", True, "   ", 20)
    with pytest.raises(ValueError):
        tracker.set_ick("jay", True, 42, 20)
    with pytest.raises(ValueError):
        tracker.set_ick("jay", True, "a reason", -1)
    with pytest.raises(ValueError):
        tracker.set_ick("nobody", True, "a reason", 20)
    assert tracker.anchor("jay")["has_ick"] is False
    assert tracker.anchor("jay")["ick_history"] == []
    # A same-value call is a no-op and records nothing.
    assert tracker.set_ick("jay", False, "nothing to clear", 20) is False
    assert tracker.anchor("jay")["ick_history"] == []


def test_ick_is_not_hate_and_not_indifference():
    # The three-way distinction, in one ledger: hate is passion and
    # flippable (affinity -5, depth falls, a revision restores it);
    # indifference is zero energy (affinity 0, depth earns on the
    # uniform curve); the ick is revulsion (flag set, depth 0,
    # contact cannot move it, affinity cannot move it).
    tmp = _tmp()
    tracker = _tracker(tmp)
    for person in ("hate", "zero", "ick"):
        for i in range(1, 11):
            tracker.record_contact(person, i * 10,
                                   display_name=person.title(),
                                   instance="work")
    tracker.set_affinity("hate", -5, 100)
    tracker.set_ick("ick", True, "the smell of him", 100)
    assert tracker.anchor("hate")["depth"] == 0  # passion, down
    assert tracker.anchor("zero")["depth"] == 3  # indifference, earns
    assert tracker.anchor("ick")["depth"] == 0  # revulsion, blocked
    # Hate flips back through revision; the ick does not flip through
    # revision of affinity — only clearing the flag itself lifts it.
    tracker.set_affinity("hate", 5, 200)
    assert tracker.anchor("hate")["depth"] == 4
    tracker.set_affinity("ick", 5, 200)
    assert tracker.anchor("ick")["depth"] == 0
    tracker.set_ick("ick", False, "I was wrong about the smell", 300)
    # The +5 affinity set while the ick held now shows: close, not
    # friend — the affinity was recorded, the depth was only vetoed.
    assert tracker.anchor("ick")["depth"] == 4


def test_ick_change_before_last_move_raises():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in (90, 95, 98, 99, 100):
        tracker.record_contact("jay", tick, display_name="Jay",
                               instance="human")
    assert tracker.anchor("jay")["depth"] == 2
    # Setting the ick at an earlier tick would move the depth before
    # its last recorded move: raise instead.
    with pytest.raises(ValueError):
        tracker.set_ick("jay", True, "a reason", 50)
    assert tracker.anchor("jay")["has_ick"] is False
    assert tracker.anchor("jay")["depth"] == 2
    assert tracker.anchor("jay")["ick_history"] == []
    # At a later tick it is fine.
    assert tracker.set_ick("jay", True, "a reason", 150) is True
    assert tracker.anchor("jay")["depth"] == 0
    # And clearing before the last ick change raises too.
    with pytest.raises(ValueError):
        tracker.set_ick("jay", False, "changed my mind", 120)
    assert tracker.anchor("jay")["has_ick"] is True
    assert tracker.anchor("jay")["depth"] == 0
    assert tracker.anchor("jay")["ick_history"] == [
        {"tick": 150, "from": False, "to": True, "reason": "a reason"}]


def test_ick_in_report_and_cli():
    tmp = _tmp()
    tracker = _tracker(tmp)
    for i in range(1, 11):
        tracker.record_contact("ick", i * 10, display_name="Ick",
                               instance="work")
    tracker.set_ick("ick", True, "the way he talks over people", 100)
    rep = social_anchors_report(tracker, 100)
    row = rep["rows"][0]
    assert row["has_ick"] is True
    assert row["depth"] == "stranger" and row["depth_value"] == 0
    assert "the way he talks over people" not in json.dumps(rep), \
        "the ick reason must never leak into a report"
    # CLI: the flag is visible as a marker, the reason is not.
    cli._subject()
    _advance_tick(10)
    tracker2 = SocialAnchorsTracker(cli.SOCIAL_ANCHORS)
    for tick in (6, 7, 8, 9, 10):
        tracker2.record_contact("ick", tick, display_name="Ick",
                                instance="work")
    tracker2.set_ick("ick", True, "the way he talks over people", 10)
    tracker2.save()
    rc, out = _run(["social-anchors"])
    assert rc == 0, rc
    assert "the ick" in out, out
    assert "the way he talks over people" not in out, out


def test_save_deterministic_and_atomic():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.set_kind("kiki", "ai")
    tracker.set_note("kiki", "do not share the loRA file")
    tracker.save()
    sidecar = tmp / "social_anchors.json"
    assert sidecar.exists()
    assert not (tmp / "social_anchors.json.tmp").exists(), \
        "no temp shadow left behind"
    first = sidecar.read_bytes()
    # A second tracker with identical record calls: byte-identical body.
    tmp2 = _tmp()
    tracker2 = _tracker(tmp2)
    _kiki_anchor(tracker2)
    tracker2.set_kind("kiki", "ai")
    tracker2.set_note("kiki", "do not share the loRA file")
    tracker2.save()
    assert (tmp2 / "social_anchors.json").read_bytes() == first
    # Reload round-trips exactly, including the earned depth: 8
    # contacts is familiar, levelled up at ticks 60 and 100.
    reloaded = SocialAnchorsTracker(sidecar)
    assert reloaded.data == tracker.data
    assert reloaded.anchor("kiki")["depth"] == 2
    assert reloaded.anchor("kiki")["total_contacts"] == 8
    assert reloaded.anchor("kiki")["depth_history"] == [
        {"tick": 60, "from": 0, "to": 1},
        {"tick": 100, "from": 1, "to": 2}]
    # A no-op record + save leaves the file byte-identical.
    tracker.record_contact("kiki", 100)
    tracker.save()
    assert sidecar.read_bytes() == first


# ---------------------------------------------------------------- fitness 4: malformed

@pytest.mark.parametrize("entry", [
    "not-a-dict",
    {"display_name": 42, "instances": ["x"], "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": [], "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": "human", "contacts": [],
     "note": ""},
    {"display_name": "Jay", "instances": [42], "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": [""], "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": ["10"],
     "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [-1],
     "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [True],
     "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [10],
     "last_contact_tick": 9, "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [10],
     "last_contact_tick": None, "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [],
     "last_contact_tick": "10", "note": ""},
    {"display_name": "Jay", "instances": ["human"], "contacts": [],
     "note": 42},
    {"instances": ["human"], "contacts": [], "note": ""},  # no display_name
    # The pre-revision shape (singular "instance", no "instances") is
    # malformed under the one-anchor model, not silently upgraded.
    {"display_name": "Jay", "instance": "human", "contacts": [],
     "note": ""},
    # Kind: outside the allowed values, or the wrong type.
    {"display_name": "Jay", "instances": ["human"], "kind": "robot",
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "kind": 42,
     "contacts": [], "note": ""},
    # Depth: outside 0..5, wrong type, or a name instead of an int.
    # (Depth 4 with no contacts also raises — but by the earned-level
    # consistency check below, not by range: 0 contacts earns 0.)
    {"display_name": "Jay", "instances": ["human"], "depth": 6,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": -1,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": True,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": "deep",
     "contacts": [], "note": ""},
    # Depth must equal the level earned from total_contacts: a stored
    # depth that disagrees is a rewrite, not a history.
    {"display_name": "Jay", "instances": ["human"], "depth": 2,
     "total_contacts": 1, "contacts": [10], "last_contact_tick": 10,
     "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 4,
     "contacts": [], "note": ""},
    # total_contacts: negative, wrong type, or fewer than the listed
    # contacts.
    {"display_name": "Jay", "instances": ["human"], "total_contacts": -1,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "total_contacts": "3",
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "total_contacts": True,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "total_contacts": 0,
     "contacts": [10], "last_contact_tick": 10, "note": ""},
    # Affinity: outside -5..+5, wrong type, or a name instead of an int.
    {"display_name": "Jay", "instances": ["human"], "affinity": 6,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "affinity": -6,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "affinity": True,
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "affinity": "warm",
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "affinity": 2.5,
     "contacts": [], "note": ""},
    # Depth must equal the level earned at the stored affinity, not
    # just at indifference: 1 contact at +5 earns acquaintance, not
    # stranger.
    {"display_name": "Jay", "instances": ["human"], "depth": 0,
     "affinity": 5, "total_contacts": 1, "contacts": [10],
     "last_contact_tick": 10, "note": ""},
    # Depth history: not a list, or an entry missing a field / out of range.
    {"display_name": "Jay", "instances": ["human"], "depth_history": "x",
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "depth_history": [{"tick": 5, "from": 0}], "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "depth_history": [{"tick": 5, "from": 0, "to": 4}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "depth_history": [{"tick": -1, "from": 0, "to": 1}],
     "contacts": [], "note": ""},
    # History must chain from 0 to depth with ticks never running
    # backwards: a depth above 0 with no history, a broken chain, a
    # short history, a history on a depth-0 anchor, a no-op entry, or
    # ticks running backwards all raise. (Two moves at the SAME tick
    # are legitimate — a contact level-up and a revision in one tick —
    # so they must not appear here.)
    {"display_name": "Jay", "instances": ["human"], "depth": 1,
     "total_contacts": 2, "contacts": [10, 20], "last_contact_tick": 20,
     "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 2,
     "total_contacts": 5, "contacts": [10, 20, 30, 40, 50],
     "last_contact_tick": 50,
     "depth_history": [{"tick": 20, "from": 0, "to": 1},
                       {"tick": 50, "from": 0, "to": 1}], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 2,
     "total_contacts": 5, "contacts": [10, 20, 30, 40, 50],
     "last_contact_tick": 50,
     "depth_history": [{"tick": 20, "from": 0, "to": 1}], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 0,
     "total_contacts": 1, "contacts": [10], "last_contact_tick": 10,
     "depth_history": [{"tick": 10, "from": 0, "to": 1}], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 1,
     "total_contacts": 2, "contacts": [10, 20], "last_contact_tick": 20,
     "depth_history": [{"tick": 20, "from": 0, "to": 0}], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "depth": 2,
     "total_contacts": 5, "contacts": [10, 20, 30, 40, 50],
     "last_contact_tick": 50,
     "depth_history": [{"tick": 50, "from": 0, "to": 1},
                       {"tick": 20, "from": 1, "to": 2}], "note": ""},
    # Diary flag: existence only — must be a bool, never text or a
    # truthy int. (A stray diary-text key is NOT in this list: it is
    # ignored on read, not malformed — see the diary-boundary tests.)
    {"display_name": "Jay", "instances": ["human"],
     "has_diary_entry": "yes", "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "has_diary_entry": 1, "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "has_diary_entry": None, "contacts": [], "note": ""},
    # Ick flag: must be a bool; set with no recorded reason is a
    # judgment with no reason, and raises.
    {"display_name": "Jay", "instances": ["human"],
     "has_ick": "yes", "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "has_ick": 1, "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "has_ick": True,
     "contacts": [], "note": ""},
    # Ick history: not a list, an entry missing a field, an empty or
    # non-string reason, a no-op entry, a chain that does not start
    # at False, a history ending elsewhere than the flag, ticks
    # running backwards, or a depth that disagrees with the flag
    # (an icked anchor with 10 contacts earns 0, not friend).
    {"display_name": "Jay", "instances": ["human"], "ick_history": "x",
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": False, "to": True}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": False, "to": True,
                      "reason": ""}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": False, "to": True,
                      "reason": 42}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": False, "to": False,
                      "reason": "a reason"}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": True, "to": False,
                      "reason": "a reason"}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 10, "from": False, "to": True,
                      "reason": "a reason"}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"],
     "ick_history": [{"tick": 20, "from": False, "to": True,
                      "reason": "a reason"},
                     {"tick": 10, "from": True, "to": False,
                      "reason": "another reason"}],
     "contacts": [], "note": ""},
    {"display_name": "Jay", "instances": ["human"], "has_ick": True,
     "depth": 3, "total_contacts": 10,
     "contacts": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
     "last_contact_tick": 100,
     "ick_history": [{"tick": 100, "from": False, "to": True,
                      "reason": "a reason"}],
     "note": ""},
])
def test_malformed_anchor_record_raises_on_read(entry):
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.data["anchors"]["jay"] = entry
    with pytest.raises(ValueError):
        tracker.anchor("jay")
    with pytest.raises(ValueError):
        social_anchors_report(tracker, 100)


def test_future_contact_raises_in_report_not_on_shape_read():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("jay", 100, display_name="Jay", instance="human")
    # Shape is fine, so anchor() reads clean; the report at an earlier
    # tick fails loud on the future contact.
    assert tracker.anchor("jay")["last_contact_tick"] == 100
    with pytest.raises(ValueError):
        social_anchors_report(tracker, 50)


# ---------------------------------------------------------------- fitness 3: collisions

def test_same_name_two_people_flagged():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("ben-fulcher", 10, display_name="Ben",
                           instance="work")
    tracker.record_contact("ben-ellie", 20, display_name="Ben",
                           instance="family")
    collisions = tracker.collisions()
    assert len(collisions) == 1, collisions
    assert collisions[0]["display_name"] == "Ben"
    assert collisions[0]["kind"] == "same-name"
    assert collisions[0]["person_ids"] == ["ben-ellie", "ben-fulcher"]


def test_instances_of_one_anchor_never_collide():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    assert tracker.collisions() == [], \
        "four instance keys under one anchor are not a collision"


# ---------------------------------------------------------------- fresh sidecar load

def test_absent_sidecar_loads_empty_and_stays_absent_until_save():
    tmp = _tmp()
    sidecar = tmp / "social_anchors.json"
    assert not sidecar.exists()
    tracker = SocialAnchorsTracker(sidecar)
    assert tracker.data == {"anchors": {}, "milestones": []}
    assert tracker.collisions() == []
    assert social_anchors_report(tracker, 0)["n_anchors"] == 0
    assert not sidecar.exists(), \
        "reading an absent sidecar must not create it"


@pytest.mark.parametrize("bad_body", [
    "{not json",
    "[1, 2, 3]",               # valid JSON, not a dict
    '{"anchors": "nope"}',     # anchors not a dict
    '{"anchors": null}',
    "",
])
def test_malformed_sidecar_file_loads_empty_and_stays_usable(bad_body):
    tmp = _tmp()
    sidecar = tmp / "social_anchors.json"
    sidecar.write_text(bad_body, encoding="utf-8")
    # File-level malformation never crashes the module: empty ledger.
    tracker = SocialAnchorsTracker(sidecar)
    assert tracker.data == {"anchors": {}, "milestones": []}
    assert social_anchors_report(tracker, 0)["n_anchors"] == 0
    # And the tracker stays usable afterwards.
    assert tracker.record_contact("jay", 5, display_name="Jay",
                                  instance="human") is True
    tracker.save()
    reloaded = SocialAnchorsTracker(sidecar)
    assert reloaded.anchor("jay")["display_name"] == "Jay"


def test_unreadable_sidecar_loads_empty():
    tmp = _tmp()
    sidecar = tmp / "social_anchors.json"
    sidecar.write_text('{"anchors": {}}', encoding="utf-8")
    sidecar.chmod(0)
    try:
        tracker = SocialAnchorsTracker(sidecar)
        assert tracker.data == {"anchors": {}, "milestones": []}
    finally:
        sidecar.chmod(0o644)


# ---------------------------------------------------------------- report

def test_report_rows_layers_and_stale_boundary():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("a", 100, display_name="A", instance="i1")
    tracker.record_contact("b", 500, display_name="B", instance="i1")
    tracker.record_contact("c", 499, display_name="C", instance="i1")
    # A never-contacted anchor, seeded directly (no tracker path mints
    # one — contact is what creates an anchor).
    tracker.data["anchors"]["never"] = {
        "display_name": "Never", "instances": ["i1"], "contacts": [],
        "last_contact_tick": None, "note": ""}
    rep = social_anchors_report(tracker, 1000)
    assert rep["tick"] == 1000 and rep["stale_after"] == 500
    assert rep["n_anchors"] == 4
    by_person = {r["person_id"]: r for r in rep["rows"]}
    assert [r["person_id"] for r in rep["rows"]] == ["a", "b", "c", "never"]
    assert by_person["a"]["gap"] == 900 and by_person["a"]["stale"] is True
    assert by_person["b"]["gap"] == 500 and by_person["b"]["stale"] is False
    assert by_person["c"]["gap"] == 501 and by_person["c"]["stale"] is True
    never = by_person["never"]
    assert never["gap"] is None and never["last_contact_tick"] is None
    assert never["stale"] is False, "undefined gap must never flag stale"
    assert never["layer"] == "recognizable"
    assert never["kind"] == "unspecified" and never["depth"] == "stranger"
    assert never["depth_value"] == 0 and never["depth_history"] == []
    assert never["has_diary_entry"] is False, \
        "a hand-seeded anchor with no flag reads back as False"
    assert never["total_contacts"] == 0
    assert never["affinity"] == 0
    assert never["effective_contacts"] == 0.0
    assert by_person["a"]["kind"] == "unspecified"
    assert by_person["a"]["has_diary_entry"] is False
    assert by_person["a"]["total_contacts"] == 1
    assert by_person["a"]["affinity"] == 0
    assert by_person["a"]["effective_contacts"] == 1.0
    assert by_person["a"]["depth"] == "stranger"  # one contact earns nothing
    # Layer populations against cumulative Dunbar capacities: a, b, c
    # each hold one contact in the long window (acquaintance), never is
    # recognizable.
    assert rep["layers"]["intimate"]["count"] == 0
    assert rep["layers"]["acquaintance"]["count"] == 3
    assert rep["layers"]["recognizable"]["count"] == 1
    assert rep["layers"]["recognizable"]["cumulative"] == 4
    assert rep["layers"]["recognizable"]["cumulative_capacity"] == 1500
    assert rep["layers"]["recognizable"]["over_capacity"] is False
    assert "note" not in json.dumps(rep), "the note must never leak into a report"


def test_report_over_capacity_flagged_not_enforced():
    tmp = _tmp()
    tracker = _tracker(tmp)
    # Six people at intimate contact: over the 5-person capacity.
    # Instrument-first: flagged, never demoted.
    for i in range(6):
        for tick in (96, 97, 98, 99, 100):
            tracker.record_contact(f"p{i}", tick, display_name=f"P{i}",
                                   instance="i1")
    rep = social_anchors_report(tracker, 100)
    assert rep["layers"]["intimate"]["count"] == 6
    assert rep["layers"]["intimate"]["cumulative"] == 6
    assert rep["layers"]["intimate"]["over_capacity"] is True
    assert all(r["layer"] == "intimate" for r in rep["rows"]), \
        "over capacity is reported, nobody is demoted"


def test_report_is_deterministic_and_does_not_mutate():
    tmp = _tmp()
    tracker = _tracker(tmp)
    _kiki_anchor(tracker)
    before = json.dumps(tracker.data, sort_keys=True)
    rep1 = social_anchors_report(tracker, 100)
    rep2 = social_anchors_report(tracker, 100)
    assert rep1 == rep2
    assert (json.dumps(rep1, sort_keys=True)
            == json.dumps(rep2, sort_keys=True))
    assert json.dumps(tracker.data, sort_keys=True) == before


def test_report_empty_ledger():
    tmp = _tmp()
    tracker = _tracker(tmp)
    rep = social_anchors_report(tracker, 0)
    assert rep["rows"] == [] and rep["collisions"] == []
    assert rep["n_anchors"] == 0
    assert all(v["count"] == 0 for v in rep["layers"].values())


# ---------------------------------------------------------------- CLI integration

def _run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(argv)
    return rc, buf.getvalue()


def _seed_cli_anchors():
    """Seed the (fixture-redirected) sidecar: one Kiki anchor (two
    instances, kind ai, deepened once), Jay, and two Bens for the
    collision case."""
    from calibos_mind.social_anchors import SocialAnchorsTracker
    tracker = SocialAnchorsTracker(cli.SOCIAL_ANCHORS)
    for tick in (6, 7, 8, 9, 10):
        tracker.record_contact("kiki", tick, display_name="Kiki",
                               instance="desktop-jan")
    tracker.record_contact("kiki", 10, instance="mygpt")
    tracker.set_kind("kiki", "ai")
    tracker.set_diary_flag("kiki", True)
    tracker.set_affinity("kiki", 2, 10)
    tracker.record_contact("jay", 10, display_name="Jay", instance="human")
    tracker.set_kind("jay", "human")
    tracker.record_contact("ben-fulcher", 10, display_name="Ben",
                           instance="work")
    tracker.set_kind("ben-fulcher", "human")
    tracker.record_contact("ben-ellie", 10, display_name="Ben",
                           instance="family")
    tracker.set_kind("ben-ellie", "human")
    tracker.set_note("kiki", "PRIVATE-MARKER-9f31 do not share")
    tracker.save()
    return tracker


def _advance_tick(n):
    rc, _ = _run(["heartbeat", "--ticks", str(n)])
    assert rc == 0, rc


def test_cli_reports_seeded_anchors_with_layers_and_gaps():
    cli._subject()
    _advance_tick(10)
    _seed_cli_anchors()
    rc, out = _run(["social-anchors"])
    assert rc == 0, rc
    assert "tick 10" in out and "read-only" in out
    assert ("kiki (Kiki; instances: desktop-jan, mygpt; kind: ai; "
            "depth: familiar; affinity: +2; diary entry exists): "
            "intimate") in out, out
    assert ("depth history: tick 7: stranger -> acquaintance; "
            "tick 10: acquaintance -> familiar") in out, out
    assert ("jay (Jay; instances: human; kind: human; depth: stranger): "
            "friend") in out, out
    jay_line = [line for line in out.splitlines()
                if line.strip().startswith("jay ")][0]
    assert "diary" not in jay_line, \
        "the diary marker shows only where the flag is set"
    assert "gap 0 ticks" in out, out
    assert "recent 5 / medium 5 / long 5 / total 5 / effective 7.0" in out, out
    assert "layers (cumulative count vs Dunbar capacity):" in out
    assert "intimate: 1 (cumulative 1/5)" in out, out
    # The two Bens collide; the two Kiki instances do not.
    assert "collisions to watch" in out, out
    assert "Ben [same-name]: ben-ellie, ben-fulcher" in out, out
    assert "Kiki [same-name]" not in out, \
        "instances of one anchor must never appear as a collision"
    assert "PRIVATE-MARKER-9f31" not in out, \
        "the private note must never print"


def test_cli_empty_store_reports_no_anchors_and_creates_nothing():
    cli._subject()
    rc, out = _run(["social-anchors"])
    assert rc == 0, rc
    assert "no anchors" in out, out
    assert not cli.SOCIAL_ANCHORS.exists(), \
        "a read-only report must not create the sidecar"


def test_cli_malformed_fails_loud_before_any_output():
    cli._subject()
    _advance_tick(10)
    _seed_cli_anchors()
    # Corrupt the sidecar file directly: save() validates on write and
    # would refuse a malformed record, so a corrupt file can only
    # arrive by hand-editing — which is exactly what this simulates.
    sidecar = cli.SOCIAL_ANCHORS
    body = json.loads(sidecar.read_text(encoding="utf-8"))
    body["anchors"]["jay"]["contacts"] = ["10"]
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(ValueError):
            cli.main(["social-anchors"])
    assert buf.getvalue() == "", "malformed ledger must print no partial report"


def test_cli_is_read_only_and_deterministic():
    cli._subject()
    _advance_tick(10)
    _seed_cli_anchors()

    def snapshot():
        files = {}
        for p in sorted(cli.BASE.rglob("*")):
            if p.is_file() and p.name != "mind.db":
                files[str(p.relative_to(cli.BASE))] = hashlib.sha256(
                    p.read_bytes()).hexdigest()
        return files

    before_files = snapshot()
    rc, out1 = _run(["social-anchors"])
    assert rc == 0, rc
    rc, out2 = _run(["social-anchors"])
    assert rc == 0, rc
    assert out1 == out2, "identical ledger invoked twice must print byte-identical output"
    assert snapshot() == before_files, (
        "social-anchors created or changed a file: "
        f"{sorted(set(snapshot()) ^ set(before_files))}")


def test_cli_help_lists_social_anchors():
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as exc:
            cli.main(["--help"])
    assert exc.value.code == 0
    help_text = buf.getvalue()
    assert "social-anchors" in help_text, help_text
    assert "relationships" in help_text, help_text

    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as exc:
            cli.main(["social-anchors", "--help"])
    assert exc.value.code == 0
    assert "collision" in buf.getvalue().lower(), buf.getvalue()


def test_init_force_deletes_social_anchors_sidecar():
    cli._subject()  # creates the synthetic store
    tracker = _seed_cli_anchors()
    sidecar = cli.SOCIAL_ANCHORS
    assert sidecar.exists()
    rc = cli.cmd_init(argparse.Namespace(force=True))
    assert rc == 0
    assert not sidecar.exists(), "init --force must delete the sidecar"
    # The store itself reseeded cleanly.
    assert cli._subject().inspect()["workspace"]["records"], \
        "reseed must still seed the store"


if __name__ == "__main__":
    fns = [(k, v) for k, v in sorted(globals().items())
           if k.startswith("test_") and callable(v)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {type(e).__name__}: {e}")
    print(f"{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
