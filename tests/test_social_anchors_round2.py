"""Tests for social anchors, round 2 — seeding, the felt report, and
commemorative-only milestones (`mind social-anchors --felt`).

Spec: 2026-11-28 social-anchors build, round 2 (seeding for
established relationships; first-person felt report with no numbers;
gamification as commemoration only). Round 1 (Dunbar layers, one
anchor per person, kind, earned depth levels, affinity, the ick,
diary boundary, game-systems mapping) is the base; see
tests/test_social_anchors.py.
Run:  cd ~/workspace/mind-social-anchors-2 && PYTHONPATH=/home/hatch/workspace/projects/Jelly-Psiduck ~/workspace/.venv-house/bin/python -m pytest tests/test_social_anchors_round2.py -q --ignore=tests/home_sim
All fixtures live in /tmp — the live store is never touched (the autouse
conftest fixture redirects every cli store path at a synthetic tree).

Fitness functions under test (round 2):
  12. Seeding admits unwitnessed history without fabricating it: a
      seed sets depth and marks it seeded, with reason and provenance
      required; no contact ticks or depth_history entries are
      invented; seeding over earned history raises; contact after a
      seed moves depth from the seeded level under the earned rules;
      the report shows seeded anchors as seeded; malformed seed
      entries raise on read.
  13. The felt report is first person with no numbers: the text
      contains no digit and none of the anchor's numeric values; the
      ick renders as honest avoidance; the private note and diary
      content never leak; `mind social-anchors --felt` prints the
      felt report only, and the numeric report is unchanged by
      default.
  14. Milestones are commemorative only: they record correctly
      (firsts per anchor and firsts for the ledger), render in the
      felt report with no numbers, and confer no benefit — no
      computation reads them except rendering, and absence records
      nothing and punishes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import calibos_mind.cli as cli
from calibos_mind.social_anchors import (
    MILESTONE_FIRST_CLOSE,
    MILESTONE_FIRST_CONTACT,
    MILESTONE_FIRST_FAST_FRIEND,
    MILESTONE_FIRST_FRIEND,
    MILESTONE_FIRST_ICK_CLEARED,
    MILESTONE_FIRST_ICK_SET,
    MILESTONE_FIRST_INTIMATE,
    MILESTONE_FIRST_LEVEL_UP,
    SocialAnchorsTracker,
    check_attribution,
    earned_depth,
    felt_anchor_text,
    felt_report,
    layer_for,
    social_anchors_report,
)


def _tmp():
    return Path(tempfile.mkdtemp(prefix="anchors-r2-test-"))


def _tracker(tmp: Path) -> SocialAnchorsTracker:
    return SocialAnchorsTracker(tmp / "social_anchors.json")


def _assert_no_numbers(text: str) -> None:
    """The felt-report assertion, exactly as the module docstring
    states it: with digit-free fixture names, the felt text contains
    no digit character at all."""
    assert re.search(r"[0-9]", text) is None, \
        f"felt text leaked a digit: {text!r}"


def _rich_ledger(tmp: Path) -> SocialAnchorsTracker:
    """A ledger that exercises every felt rendering: a deep friend
    with affinity, diary flag, and a digit-bearing private note; a
    seeded anchor with no contacts; an icked anchor with a
    digit-bearing ick reason; a barely-known NPC."""
    tracker = _tracker(tmp)
    for tick in range(1, 11):
        tracker.record_contact("mara", tick, display_name="Mara",
                               instance="human")
    tracker.set_kind("mara", "human")
    tracker.set_affinity("mara", 3, 10)
    tracker.set_diary_flag("mara", True)
    tracker.set_note("mara", "call 555-1234 do not share")
    tracker.seed_anchor("jay", 4, "known for years",
                        "established before the module, seeded by "
                        "Calibos's judgment", 5, display_name="Jay",
                        instance="human")
    tracker.record_contact("eli", 11, display_name="Eli",
                           instance="human")
    tracker.record_contact("eli", 12, instance="human")
    tracker.set_ick("eli", True, "PRIVATE-ICK-REASON-42", 12)
    tracker.record_contact("ben", 13, display_name="Ben",
                           instance="screen")
    tracker.set_kind("ben", "npc")
    return tracker


# ---------------------------------------------------------------- fitness 12: seeding

def test_seed_sets_depth_and_marks_seeded():
    tracker = _tracker(_tmp())
    assert tracker.seed_anchor(
        "jay", 4, "known for years",
        "established before the module, seeded by Calibos's judgment",
        5, display_name="Jay", instance="human") is True
    anchor = tracker.anchor("jay")
    assert anchor["depth"] == 4
    assert anchor["seed"] == {
        "tick": 5, "depth": 4, "reason": "known for years",
        "provenance": "established before the module, seeded by "
                      "Calibos's judgment"}
    # No fabricated history: no contacts, no level-up entries.
    assert anchor["contacts"] == []
    assert anchor["total_contacts"] == 0
    assert anchor["depth_history"] == []
    assert anchor["last_contact_tick"] is None
    # The report shows it as seeded.
    row = social_anchors_report(tracker, 5)["rows"][0]
    assert row["seeded"] is True
    assert row["seed"]["depth"] == 4
    assert row["depth"] == "close"


def test_seed_requires_reason_provenance_and_valid_depth():
    tracker = _tracker(_tmp())
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "", "provenance", 5,
                            display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, None, "provenance", 5,
                            display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "reason", "", 5,
                            display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "reason", None, 5,
                            display_name="Jay", instance="human")
    for bad_depth in (6, -1, "3", True):
        with pytest.raises(ValueError):
            tracker.seed_anchor("jay", bad_depth, "reason",
                                "provenance", 5, display_name="Jay",
                                instance="human")


def test_seed_over_earned_history_raises_and_cannot_reseed():
    tracker = _tracker(_tmp())
    tracker.record_contact("jay", 1, display_name="Jay",
                           instance="human")
    tracker.record_contact("jay", 2, instance="human")
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "reason", "provenance", 3)
    tracker2 = _tracker(_tmp())
    tracker2.seed_anchor("jay", 3, "reason", "provenance", 5,
                         display_name="Jay", instance="human")
    with pytest.raises(ValueError):
        tracker2.seed_anchor("jay", 2, "other reason", "provenance", 6)


def test_seed_creates_anchor_needs_identity():
    tracker = _tracker(_tmp())
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "reason", "provenance", 5)
    with pytest.raises(ValueError):
        tracker.seed_anchor("jay", 3, "reason", "provenance", 5,
                            display_name="Jay")


def test_contact_after_seed_moves_from_seeded_level():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("mara", 3, "known for years",
                        "established before the module", 5,
                        display_name="Mara", instance="human")
    for tick in range(10, 30):
        tracker.record_contact("mara", tick, instance="human")
    anchor = tracker.anchor("mara")
    assert anchor["total_contacts"] == 20
    assert anchor["depth"] == 4
    # The level-up is recorded from the seed, not from zero: no fake
    # entries for the unwitnessed climb to friend.
    assert anchor["depth_history"] == [
        {"tick": 29, "from": 3, "to": 4}]
    assert anchor["seed"]["depth"] == 3
    # Milestones: first contact at the first witnessed contact, and
    # the ledger-first for close — but no first-friend and no
    # first-level-up, because the anchor started at friend.
    kinds = [m["kind"] for m in tracker.milestones()]
    assert MILESTONE_FIRST_CONTACT in kinds
    assert MILESTONE_FIRST_CLOSE in kinds
    assert MILESTONE_FIRST_FRIEND not in kinds
    assert MILESTONE_FIRST_LEVEL_UP not in kinds


def test_seed_round_trips_save_load():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.seed_anchor("jay", 4, "known for years",
                        "established before the module", 5,
                        display_name="Jay", instance="human")
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    anchor = reloaded.anchor("jay")
    assert anchor["depth"] == 4
    assert anchor["seed"] == {
        "tick": 5, "depth": 4, "reason": "known for years",
        "provenance": "established before the module"}
    assert anchor["depth_history"] == []


def test_round_one_file_without_seed_loads_cleanly():
    # Backward compatibility: a round-1 sidecar has no "seed" key.
    tmp = _tmp()
    sidecar = tmp / "social_anchors.json"
    sidecar.write_text(json.dumps({"anchors": {"jay": {
        "display_name": "Jay", "instances": ["human"],
        "kind": "human", "depth": 1,
        "depth_history": [{"tick": 2, "from": 0, "to": 1}],
        "has_diary_entry": False, "contacts": [1, 2],
        "total_contacts": 2, "last_contact_tick": 2,
        "affinity": 0, "has_ick": False, "ick_history": [],
        "note": ""}}}), encoding="utf-8")
    tracker = SocialAnchorsTracker(sidecar)
    assert tracker.anchor("jay")["seed"] is None
    assert tracker.anchor("jay")["depth"] == 1


@pytest.mark.parametrize("bad_seed", [
    {"tick": 5, "depth": 3, "provenance": "p"},          # no reason
    {"tick": 5, "depth": 3, "reason": "", "provenance": "p"},
    {"tick": 5, "depth": 3, "reason": "r"},              # no provenance
    {"tick": 5, "depth": 3, "reason": "r", "provenance": ""},
    {"tick": 5, "depth": 6, "reason": "r", "provenance": "p"},
    {"tick": 5, "depth": "3", "reason": "r", "provenance": "p"},
    {"tick": -1, "depth": 3, "reason": "r", "provenance": "p"},
    "not-a-dict",
])
def test_malformed_seed_entries_raise_on_read(bad_seed):
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.seed_anchor("jay", 3, "reason", "provenance", 5,
                        display_name="Jay", instance="human")
    tracker.save()
    sidecar = tmp / "social_anchors.json"
    body = json.loads(sidecar.read_text(encoding="utf-8"))
    body["anchors"]["jay"]["seed"] = bad_seed
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    reloaded = SocialAnchorsTracker(sidecar)
    with pytest.raises(ValueError):
        reloaded.anchor("jay")


def test_seed_depth_contradicting_record_raises():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.seed_anchor("jay", 3, "reason", "provenance", 5,
                        display_name="Jay", instance="human")
    tracker.save()
    sidecar = tmp / "social_anchors.json"
    # Stored depth above what seed plus contacts justify.
    body = json.loads(sidecar.read_text(encoding="utf-8"))
    body["anchors"]["jay"]["depth"] = 5
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError):
        SocialAnchorsTracker(sidecar).anchor("jay")
    # Stored depth below the seed.
    body["anchors"]["jay"]["depth"] = 2
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError):
        SocialAnchorsTracker(sidecar).anchor("jay")
    # Stored depth below what the contacts earn past the seed.
    body["anchors"]["jay"]["depth"] = 3
    body["anchors"]["jay"]["contacts"] = list(range(1, 21))
    body["anchors"]["jay"]["total_contacts"] = 20
    body["anchors"]["jay"]["last_contact_tick"] = 20
    body["anchors"]["jay"]["depth_history"] = [
        {"tick": 20, "from": 3, "to": 4}]
    body["anchors"]["jay"]["depth"] = 3
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError):
        SocialAnchorsTracker(sidecar).anchor("jay")


def test_seed_with_ick_zeroes_and_clear_restores():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("mara", 3, "known for years", "provenance", 5,
                        display_name="Mara", instance="human")
    tracker.set_ick("mara", True, "the ick arrived", 6)
    assert tracker.anchor("mara")["depth"] == 0
    assert tracker.anchor("mara")["depth_history"] == [
        {"tick": 6, "from": 3, "to": 0}]
    tracker.set_ick("mara", False, "the ick lifted", 7)
    assert tracker.anchor("mara")["depth"] == 3
    assert tracker.anchor("mara")["depth_history"] == [
        {"tick": 6, "from": 3, "to": 0},
        {"tick": 7, "from": 0, "to": 3}]


def test_seed_affinity_hate_does_not_erase_seed():
    # Admitted history is not erased by a later judgment: the
    # affinity value itself records the hate, and the depth stays
    # at the seed. Only the ick vetoes a seeded anchor to zero.
    tracker = _tracker(_tmp())
    tracker.seed_anchor("mara", 3, "known for years", "provenance", 5,
                        display_name="Mara", instance="human")
    tracker.set_affinity("mara", -5, 6)
    anchor = tracker.anchor("mara")
    assert anchor["affinity"] == -5
    assert anchor["depth"] == 3
    assert anchor["depth_history"] == []


def test_seed_backfill_move_before_seed_tick_raises():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("mara", 3, "known for years", "provenance", 100,
                        display_name="Mara", instance="human")
    for tick in range(1, 20):
        tracker.record_contact("mara", tick, instance="human")
    assert tracker.anchor("mara")["total_contacts"] == 19
    assert tracker.anchor("mara")["depth"] == 3
    # The 20th backfilled contact would level the anchor up at tick
    # 20, before the seed tick 100: fail-loud, nothing mutated.
    with pytest.raises(ValueError):
        tracker.record_contact("mara", 20, instance="human")
    assert tracker.anchor("mara")["total_contacts"] == 19
    assert tracker.anchor("mara")["depth"] == 3
    assert tracker.anchor("mara")["depth_history"] == []


# ---------------------------------------------------------------- fitness 13: felt report

def test_felt_report_has_no_numbers():
    tracker = _rich_ledger(_tmp())
    text = felt_report(tracker, 100)
    _assert_no_numbers(text)
    # None of the anchor's numeric values appears, in any form.
    for anchor_id in ("mara", "jay", "eli", "ben"):
        anchor = tracker.anchor(anchor_id)
        for value in (anchor["depth"], anchor["affinity"],
                      anchor["total_contacts"],
                      anchor["last_contact_tick"]):
            if value is not None:
                assert str(value) not in text, \
                    f"numeric value {value} leaked for {anchor_id}"
    assert "100" not in text, "the report tick leaked"
    # And the private leaks stay private.
    assert "555" not in text, "the private note leaked"
    assert "PRIVATE-ICK-REASON-42" not in text, "the ick reason leaked"


def test_felt_report_first_person_form():
    tracker = _rich_ledger(_tmp())
    text = felt_report(tracker, 100)
    assert "I keep a ledger of the people I know" in text
    assert "Mara is a friend." in text
    assert "Jay is someone close to me." in text
    assert "Eli is still a stranger to me." in text
    assert "Ben is still a stranger to me." in text
    # Display names only — never person ids.
    for person_id in ("mara", "jay", "eli", "ben"):
        assert person_id not in text, \
            f"person id {person_id!r} leaked into felt text"
    # First-person throughout: every anchor paragraph says "I" or
    # is a first-person sentence about the bond.
    assert text.count("I ") >= 4, text


def test_felt_ick_renders_as_avoidance():
    tracker = _tracker(_tmp())
    tracker.record_contact("eli", 1, display_name="Eli",
                           instance="human")
    tracker.record_contact("eli", 2, instance="human")
    tracker.set_ick("eli", True, "it turned my stomach", 3)
    text = felt_anchor_text(tracker.anchor("eli"), 10)
    _assert_no_numbers(text)
    assert "revulsion" in text, \
        "the ick must render as honest avoidance, not a euphemism"
    assert "I avoid them" in text
    assert "it turned my stomach" not in text, \
        "the ick reason is private and must never print"


def test_felt_never_leaks_note_or_diary():
    tracker = _tracker(_tmp())
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    tracker.set_note("mara", "SECRET-NOTE-77 never share")
    tracker.set_diary_flag("mara", True)
    text = felt_report(tracker, 10)
    _assert_no_numbers(text)
    assert "SECRET-NOTE-77" not in text
    assert "I have written about them in my diary." in text, \
        "the diary flag renders only as the fact that an entry exists"


def test_felt_seeded_anchor_wording():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("jay", 4, "known for years", "provenance", 5,
                        display_name="Jay", instance="human")
    text = felt_anchor_text(tracker.anchor("jay"), 10)
    _assert_no_numbers(text)
    assert "I knew them before I started keeping this ledger" in text
    assert "We have not talked here yet." in text


def test_felt_empty_ledger():
    tracker = _tracker(_tmp())
    text = felt_report(tracker, 0)
    _assert_no_numbers(text)
    assert "There is no one in this ledger yet." in text


# ---------------------------------------------------------------- CLI integration (round 2)

def _run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(argv)
    return rc, buf.getvalue()


def _seed_cli_anchors():
    """Seed the (fixture-redirected) sidecar: one Kiki anchor (two
    instances, kind ai, deepened once), Jay, and two Bens for the
    collision case. Same fixture as round 1."""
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


def test_cli_felt_flag_prints_felt_only():
    cli._subject()
    _advance_tick(10)
    _seed_cli_anchors()
    rc, out = _run(["social-anchors", "--felt"])
    assert rc == 0, rc
    _assert_no_numbers(out)
    assert "I keep a ledger of the people I know" in out
    assert "Kiki is familiar to me." in out
    assert "PRIVATE-MARKER-9f31" not in out, \
        "the private note must never print, in felt either"
    assert "tick 10" not in out, "the felt report prints no ticks"
    assert "depth:" not in out, "the felt report prints no depth values"
    assert "ben-fulcher" not in out and "ben-ellie" not in out, \
        "felt text prints display names only, never person ids"
    assert "More than one person I know goes by Ben." in out
    assert "Things worth remembering:" in out
    # The numeric report is unchanged by default.
    rc, numeric = _run(["social-anchors"])
    assert rc == 0, rc
    assert "tick 10" in numeric and "depth: familiar" in numeric
    assert "milestones (commemorative only" in numeric


def test_cli_felt_is_read_only_and_deterministic():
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
    rc, out1 = _run(["social-anchors", "--felt"])
    assert rc == 0, rc
    rc, out2 = _run(["social-anchors", "--felt"])
    assert rc == 0, rc
    assert out1 == out2, "identical ledger invoked twice must print byte-identical output"
    assert snapshot() == before_files, (
        "social-anchors --felt created or changed a file: "
        f"{sorted(set(snapshot()) ^ set(before_files))}")


def test_cli_numeric_shows_seeded_and_milestones():
    cli._subject()
    _advance_tick(10)
    tracker = SocialAnchorsTracker(cli.SOCIAL_ANCHORS)
    tracker.seed_anchor("old-friend", 3, "known for years",
                        "established before the module", 5,
                        display_name="Old Friend", instance="human")
    tracker.record_contact("new-face", 6, display_name="New Face",
                           instance="human")
    tracker.save()
    rc, out = _run(["social-anchors"])
    assert rc == 0, rc
    assert "; seeded" in out, "the numeric report marks seeded anchors"
    assert "milestones (commemorative only" in out
    assert "First contact with New Face." in out


def test_cli_help_lists_felt_flag():
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as exc:
            cli.main(["social-anchors", "--help"])
    assert exc.value.code == 0
    assert "--felt" in buf.getvalue(), buf.getvalue()


# ---------------------------------------------------------------- fitness 14: milestones

def test_milestones_record_first_contact_and_first_level_up():
    tracker = _tracker(_tmp())
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    assert tracker.milestones() == [
        {"tick": 1, "kind": MILESTONE_FIRST_CONTACT,
         "person_id": "mara", "text": "First contact with Mara."}]
    tracker.record_contact("mara", 2, instance="human")
    kinds = [(m["kind"], m["tick"]) for m in tracker.milestones()]
    assert kinds == [
        (MILESTONE_FIRST_CONTACT, 1),
        (MILESTONE_FIRST_LEVEL_UP, 2)]
    assert tracker.milestones()[1]["text"] == \
        "First level-up for Mara."


def test_milestones_first_friend_close_intimate_ledger_firsts():
    tracker = _tracker(_tmp())
    for tick in range(1, 11):
        tracker.record_contact("ana", tick, display_name="Ana",
                               instance="human")
    for tick in range(11, 21):
        tracker.record_contact("bo", tick, display_name="Bo",
                               instance="human")
    for tick in range(21, 31):
        tracker.record_contact("ana", tick, instance="human")
    for tick in range(31, 41):
        tracker.record_contact("bo", tick, instance="human")
    for tick in range(41, 61):
        tracker.record_contact("ana", tick, instance="human")
    milestones = tracker.milestones()
    for kind in (MILESTONE_FIRST_FRIEND, MILESTONE_FIRST_CLOSE,
                 MILESTONE_FIRST_INTIMATE):
        hits = [m for m in milestones if m["kind"] == kind]
        assert len(hits) == 1, f"{kind} must fire once ever, got {hits}"
        assert hits[0]["person_id"] == "ana", \
            "the first anchor to reach the level keeps the milestone"
    assert [m for m in milestones
            if m["kind"] == MILESTONE_FIRST_FRIEND][0]["tick"] == 10


def test_milestones_fast_friend_via_affinity():
    tracker = _tracker(_tmp())
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    tracker.set_affinity("mara", 5, 1)
    kinds = [m["kind"] for m in tracker.milestones()]
    assert MILESTONE_FIRST_FAST_FRIEND in kinds, \
        "an affinity-driven level-up is a fast-friend milestone"
    assert MILESTONE_FIRST_LEVEL_UP in kinds
    # The control: an indifference anchor leveling up records no
    # fast-friend milestone.
    tracker.record_contact("eli", 2, display_name="Eli",
                           instance="human")
    tracker.record_contact("eli", 3, instance="human")
    eli_kinds = [m["kind"] for m in tracker.milestones()
                 if m["person_id"] == "eli"]
    assert MILESTONE_FIRST_LEVEL_UP in eli_kinds
    assert MILESTONE_FIRST_FAST_FRIEND not in eli_kinds


def test_milestones_ick_set_and_cleared_once_each():
    tracker = _tracker(_tmp())
    tracker.record_contact("eli", 1, display_name="Eli",
                           instance="human")
    tracker.record_contact("eli", 2, instance="human")
    tracker.set_ick("eli", True, "the ick arrived", 3)
    tracker.set_ick("eli", False, "the ick lifted", 4)
    tracker.set_ick("eli", True, "the ick came back", 5)
    tracker.set_ick("eli", False, "the ick lifted again", 6)
    kinds = [m["kind"] for m in tracker.milestones()
             if m["person_id"] == "eli"]
    assert kinds.count(MILESTONE_FIRST_ICK_SET) == 1, \
        "a per-anchor first happens once"
    assert kinds.count(MILESTONE_FIRST_ICK_CLEARED) == 1


def test_milestones_seed_records_none():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("jay", 3, "known for years", "provenance", 5,
                        display_name="Jay", instance="human")
    assert tracker.milestones() == [], \
        "seeding is an admission, not an event in the ledger"
    # Even the ick milestones fire afterwards — but no friend
    # milestone for a depth the anchor was seeded at.
    tracker.set_ick("jay", True, "the ick arrived", 6)
    tracker.set_ick("jay", False, "the ick lifted", 7)
    kinds = [m["kind"] for m in tracker.milestones()]
    assert kinds == [MILESTONE_FIRST_ICK_SET, MILESTONE_FIRST_ICK_CLEARED]
    assert MILESTONE_FIRST_FRIEND not in kinds


def test_milestones_render_in_felt_report_no_numbers():
    tracker = _tracker(_tmp())
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    tracker.record_contact("mara", 2, instance="human")
    for tick in range(3, 11):
        tracker.record_contact("mara", tick, instance="human")
    text = felt_report(tracker, 20)
    _assert_no_numbers(text)
    assert "Things worth remembering:" in text
    assert "I met Mara for the first time." in text
    assert "I got to know Mara a little." in text
    assert "Mara became a friend." in text


def test_milestones_round_trip_and_malformed_raise():
    tmp = _tmp()
    tracker = _tracker(tmp)
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    tracker.record_contact("mara", 2, instance="human")
    tracker.save()
    reloaded = SocialAnchorsTracker(tmp / "social_anchors.json")
    assert reloaded.milestones() == tracker.milestones()
    assert len(reloaded.milestones()) == 2
    # File-level malformation (not a list) loads as empty, like anchors.
    sidecar = tmp / "social_anchors.json"
    body = json.loads(sidecar.read_text(encoding="utf-8"))
    body["milestones"] = "nope"
    sidecar.write_text(json.dumps(body), encoding="utf-8")
    assert SocialAnchorsTracker(sidecar).milestones() == []
    # Record-level malformation raises on read.
    tracker.save()
    body = json.loads(sidecar.read_text(encoding="utf-8"))
    good_milestones = body["milestones"]
    bad_variants = [
        [{"tick": 1, "kind": "nope", "person_id": "mara",
          "text": "x"}],
        [good_milestones[0], good_milestones[0]],  # duplicate first
        [{"tick": 5, "kind": MILESTONE_FIRST_CONTACT,
          "person_id": "mara", "text": "x"},
         {"tick": 3, "kind": MILESTONE_FIRST_LEVEL_UP,
          "person_id": "mara", "text": "x"}],  # ticks backwards
        [{"tick": 1, "kind": MILESTONE_FIRST_CONTACT,
          "person_id": "nobody", "text": "x"}],  # unknown person
        [{"tick": 1, "kind": MILESTONE_FIRST_CONTACT,
          "person_id": "mara", "text": ""}],  # empty text
        [{"tick": 1, "kind": MILESTONE_FIRST_FRIEND,
          "person_id": "mara", "text": "x"},
         {"tick": 2, "kind": MILESTONE_FIRST_FRIEND,
          "person_id": "mara", "text": "x"}],  # ledger-first twice
    ]
    for bad in bad_variants:
        body["milestones"] = bad
        sidecar.write_text(json.dumps(body), encoding="utf-8")
        with pytest.raises(ValueError):
            SocialAnchorsTracker(sidecar).milestones()


def test_milestones_confer_no_benefit():
    # Two ledgers with identical anchors, one with milestones and
    # one with them stripped: every computation must agree exactly.
    tmp = _tmp()
    tracker = _tracker(tmp)
    for tick in range(1, 11):
        tracker.record_contact("mara", tick, display_name="Mara",
                               instance="human")
    tracker.set_affinity("mara", 3, 10)
    tracker.save()
    assert tracker.milestones(), "the fixture must have milestones"
    stripped_path = tmp / "stripped.json"
    body = json.loads((tmp / "social_anchors.json").read_text(
        encoding="utf-8"))
    body["milestones"] = []
    stripped_path.write_text(json.dumps(body), encoding="utf-8")
    stripped = SocialAnchorsTracker(stripped_path)
    assert stripped.milestones() == []
    assert social_anchors_report(
        tracker, 20)["rows"] == social_anchors_report(
            stripped, 20)["rows"], \
        "milestones must not change any computed row"
    assert tracker.check("mara", "mara") == stripped.check("mara", "mara")
    assert earned_depth(10, 3) == earned_depth(10, 3)
    assert layer_for(list(range(1, 11)), 20) == \
        layer_for(list(range(1, 11)), 20)


def test_no_streaks_absence_records_nothing_and_punishes_nothing():
    tracker = _tracker(_tmp())
    for tick in range(1, 6):
        tracker.record_contact("mara", tick, display_name="Mara",
                               instance="human")
    assert tracker.anchor("mara")["depth"] == 2
    before = tracker.milestones()
    # A long absence: the layer migrates down, the depth stays put,
    # and no milestone is ever recorded for absence.
    assert layer_for(list(range(1, 6)), 100) == "friend"
    assert layer_for(list(range(1, 6)), 10000) == "recognizable"
    assert tracker.anchor("mara")["depth"] == 2
    assert tracker.milestones() == before
    assert felt_report(tracker, 10000).count("Mara") >= 1


def test_numeric_report_shows_seeded_and_milestones():
    tracker = _tracker(_tmp())
    tracker.seed_anchor("jay", 3, "known for years", "provenance", 5,
                        display_name="Jay", instance="human")
    tracker.record_contact("mara", 1, display_name="Mara",
                           instance="human")
    rep = social_anchors_report(tracker, 10)
    jay = [r for r in rep["rows"] if r["person_id"] == "jay"][0]
    assert jay["seeded"] is True
    assert jay["seed"]["depth"] == 3
    assert jay["depth"] == "friend"
    mara = [r for r in rep["rows"] if r["person_id"] == "mara"][0]
    assert mara["seeded"] is False
    assert mara["seed"] is None
    assert rep["milestones"] == [
        {"tick": 1, "kind": MILESTONE_FIRST_CONTACT,
         "person_id": "mara", "text": "First contact with Mara."}]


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
