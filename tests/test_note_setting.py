"""House-into-conduct v1 slice: `mind note --location/--sensorium`.

The engine always applied sensorium/location event metadata; no
wrapper path sent any (Domain 20, 2026-12-18). These tests pin the
sending path: truthful setting lands in engine state, garbage
refuses loudly before any tick, and a message note cannot silently
drop a setting. All stores are the conftest synthetic tree.
"""
from __future__ import annotations

import argparse

import pytest

from calibos_mind import cli


def _note(**over):
    args = dict(text="setting test", kind="observation", source="world",
                tags="", valence=0.0, location="", sensorium="",
                present_others=None, pip_care=None)
    args.update(over)
    return argparse.Namespace(**args)


def _init():
    assert cli.cmd_init(argparse.Namespace(force=False)) == 0


def test_parse_sensorium_arg_accepts_known_channels():
    assert cli._parse_sensorium_arg("temperature=0.30, light=0.1") == {
        "temperature": 0.30, "light": 0.1}
    assert cli._parse_sensorium_arg("") == {}


@pytest.mark.parametrize("raw", [
    "bogus=0.5",            # unknown channel
    "temperature=1.5",      # out of range, never clamped quietly
    "temperature=-0.1",
    "temperature=nan",
    "temperature=inf",
    "temperature=warm",
    "temperature",          # no value
    "temperature=0.3,temperature=0.4",  # duplicate
    ",",                    # carries nothing
])
def test_parse_sensorium_arg_refuses_garbage(raw):
    with pytest.raises(ValueError):
        cli._parse_sensorium_arg(raw)


def test_note_setting_lands_in_engine_state():
    _init()
    rc = cli.cmd_note(_note(location="scheduled wake",
                            sensorium="temperature=0.30,light=0.10"))
    assert rc == 0
    state = cli._subject().engine.state
    assert state.location == "scheduled wake"
    assert state.sensorium["temperature"] == 0.30
    assert state.sensorium["light"] == 0.10


def test_note_without_setting_leaves_defaults():
    _init()
    assert cli.cmd_note(_note()) == 0
    state = cli._subject().engine.state
    assert state.location == "unknown"


def test_bad_setting_refuses_before_any_tick(capsys):
    _init()
    tick_before = cli._subject().engine.state.tick
    rc = cli.cmd_note(_note(sensorium="temperature=9"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert cli._subject().engine.state.tick == tick_before


def test_message_note_cannot_drop_a_setting(capsys):
    _init()
    rc = cli.cmd_note(_note(kind="message", source="jay",
                            location="main chat"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert cli._subject().engine.state.location == "unknown"


def test_parse_present_others_arg():
    assert cli._parse_present_others_arg(None) is None
    assert cli._parse_present_others_arg("none") == []
    assert cli._parse_present_others_arg("Jay, Kiki") == ["Jay", "Kiki"]


@pytest.mark.parametrize("raw", [
    "",                 # empty is not a truthful alone; say none
    "Jay,,Kiki",        # empty entry
    "Jay,Jay",          # duplicate
    "world",            # reserved source name
    "Jay,none",         # none only stands alone
])
def test_parse_present_others_refuses_garbage(raw):
    with pytest.raises(ValueError):
        cli._parse_present_others_arg(raw)


def test_present_others_lands_and_alone_clears():
    _init()
    assert cli.cmd_note(_note(present_others="Jay,Kiki")) == 0
    assert cli._subject().engine.state.present_others == ["Jay", "Kiki"]
    # Reconcile, not append: Kiki leaves, Jay stays, no duplicate.
    assert cli.cmd_note(_note(present_others="Jay")) == 0
    assert cli._subject().engine.state.present_others == ["Jay"]
    assert cli.cmd_note(_note(present_others="none")) == 0
    assert cli._subject().engine.state.present_others == []


def test_present_others_omitted_leaves_presence():
    _init()
    assert cli.cmd_note(_note(present_others="Jay")) == 0
    assert cli.cmd_note(_note()) == 0
    assert cli._subject().engine.state.present_others == ["Jay"]


def test_bad_present_others_refuses_before_any_tick(capsys):
    _init()
    tick_before = cli._subject().engine.state.tick
    rc = cli.cmd_note(_note(present_others="Jay,Jay"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert cli._subject().engine.state.tick == tick_before


def test_message_note_cannot_drop_presence(capsys):
    _init()
    rc = cli.cmd_note(_note(kind="message", source="jay",
                            present_others="Jay"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert cli._subject().engine.state.present_others == []


def test_measured_alone_leaves_a_presence_record():
    _init()
    assert cli.cmd_note(_note(present_others="none")) == 0
    subject = cli._subject()
    assert subject.engine.state.present_others == []
    texts = [r.first_person for r in subject.workspace.records]
    assert any("Presence checked: no one else here" in t
               for t in texts)


def _open_care():
    subject = cli._subject()
    return [c for c in subject.continuity.state.commitments.values()
            if c.description == cli.PIP_CARE_DESCRIPTION
            and c.status in {"open", "overdue"}]


def test_parse_pip_care_arg():
    assert cli._parse_pip_care_arg(None) is None
    assert cli._parse_pip_care_arg("content") == "content"
    assert cli._parse_pip_care_arg(" Hungry ") == "hungry"
    assert cli._parse_pip_care_arg("danger") == "danger"


@pytest.mark.parametrize("raw", ["", "fed", "starving", "none"])
def test_parse_pip_care_refuses_garbage(raw):
    with pytest.raises(ValueError):
        cli._parse_pip_care_arg(raw)


def test_hungry_creates_one_care_debt_commitment():
    _init()
    assert cli.cmd_note(_note(pip_care="hungry")) == 0
    care = _open_care()
    assert len(care) == 1
    # Due inside the due-soon window conduct can see.
    tick = cli._subject().engine.state.tick
    assert care[0].due_tick is not None
    assert care[0].due_tick - tick <= 2
    # Re-reporting never duplicates the debt.
    assert cli.cmd_note(_note(pip_care="hungry")) == 0
    assert cli.cmd_note(_note(pip_care="danger")) == 0
    assert len(_open_care()) == 1


def test_content_resolves_care_debt_as_kept():
    _init()
    assert cli.cmd_note(_note(pip_care="danger")) == 0
    assert len(_open_care()) == 1
    assert cli.cmd_note(_note(pip_care="content")) == 0
    assert _open_care() == []
    subject = cli._subject()
    care = [c for c in subject.continuity.state.commitments.values()
            if c.description == cli.PIP_CARE_DESCRIPTION]
    assert len(care) == 1 and care[0].status == "kept"


def test_content_without_debt_leaves_a_care_record():
    _init()
    assert cli.cmd_note(_note(pip_care="content")) == 0
    assert _open_care() == []
    texts = [r.first_person
             for r in cli._subject().workspace.records]
    assert any("Care checked: Pip is content" in t for t in texts)


def test_bad_pip_care_refuses_before_any_tick(capsys):
    _init()
    tick_before = cli._subject().engine.state.tick
    rc = cli.cmd_note(_note(pip_care="starving"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert cli._subject().engine.state.tick == tick_before
    assert _open_care() == []


def test_message_note_cannot_drop_care_state(capsys):
    _init()
    rc = cli.cmd_note(_note(kind="message", source="jay",
                            pip_care="hungry"))
    assert rc == 1
    assert "refused" in capsys.readouterr().err
    assert _open_care() == []
