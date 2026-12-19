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
                tags="", valence=0.0, location="", sensorium="")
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
