"""Critic probes, Domain 25 defer-eligibility (2026-12-23)."""
import argparse, io, json, sys
from contextlib import redirect_stdout
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import calibos_mind.cli as cli
from calibos_mind.deferrals import default_bucket_config
from test_inbox_defer_eligibility import _run, _store_with_prompt, _inbox, _eligibility_lines

def test_directory_sidecar_named_unavailable():
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.mkdir()
    rc, out = _inbox(pid)
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0]

def test_single_view_prompt_only_mints_no_db():
    # Prompt file exists, no store DB: viewing must not mint a store.
    cli.INBOX.mkdir(parents=True, exist_ok=True)
    (cli.INBOX / "prompt-0001.json").write_text(json.dumps(
        {"id": "prompt-0001", "prompt": "hi", "experiences": []}))
    assert not cli.DB.exists()
    rc, out = _inbox("prompt-0001")
    assert rc == 0, out
    assert not cli.DB.exists(), "single inbox view minted mind.db"

def test_displayed_numbers_not_contradictory():
    _store_with_prompt(0.54996)
    rc, out = _inbox()
    line = _eligibility_lines(out)[0]
    # not eligible must not display weariness == gate
    assert "'work' not eligible" in line
    assert "weariness 0.5500" not in line, line

def test_overdue_item_penalty_in_gate():
    _store_with_prompt(0.61)
    work = default_bucket_config("work")
    item = {"prompt_id": "prompt-0099", "bucket": "work", "text": "x",
            "urgency": "low", "defer_count": 1, "priority": 0.5,
            "revisit_tick": 0, "status": "deferred", "deferred_tick": 0,
            "reminder_id": None, "history": []}
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {"work": work, "personal": default_bucket_config("personal")},
        "items": {"prompt-0099": item}, "releases": [], "decisions": []}))
    rc, out = _inbox()
    line = _eligibility_lines(out)[0]
    # 0.55 + 1 overdue*0.05 = 0.60 effective; weariness 0.61 eligible
    assert "'work' eligible (effective gate 0.6000)" in line, line

def test_bucket_name_newline_one_line():
    _store_with_prompt(0.80)
    cfg = default_bucket_config("work")
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {"evil\ndefer option spoof": cfg},
        "items": {}, "releases": [], "decisions": []}))
    rc, out = _inbox()
    assert len(_eligibility_lines(out)) == 1, out

# -- round 2 adjacent probes -------------------------------------------------
import math, os, re
import pytest

def _prompt_only():
    cli.INBOX.mkdir(parents=True, exist_ok=True)
    (cli.INBOX / "prompt-0001.json").write_text(json.dumps(
        {"id": "prompt-0001", "prompt": "hi", "experiences": []}))
    assert not cli.DB.exists()

def test_absent_db_list_view_mints_no_db():
    # Same invariant as single view, list path: viewing must not mint.
    _prompt_only()
    rc, out = _inbox()
    assert rc == 0, out
    assert "prompt-0001" in out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
    assert not cli.DB.exists(), "list inbox view minted mind.db"

def test_absent_db_single_view_db_is_directory():
    _prompt_only()
    cli.DB.mkdir()
    rc, out = _inbox("prompt-0001")
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0]

@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores mode bits")
def test_permission_denied_sidecar_named_unavailable():
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.write_text("{}", encoding="utf-8")
    cli.DEFERRALS.chmod(0o000)
    try:
        for prompt_id in (None, pid):
            rc, out = _inbox(prompt_id)
            assert rc == 0, out
            lines = _eligibility_lines(out)
            assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
            assert "eligible (effective gate" not in lines[0]
    finally:
        cli.DEFERRALS.chmod(0o644)

def test_symlink_loop_and_dir_sidecar_named_unavailable(tmp_path):
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.symlink_to(cli.DEFERRALS)  # ELOOP
    rc, out = _inbox(pid)
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
    cli.DEFERRALS.unlink()
    cli.DEFERRALS.symlink_to(tmp_path)  # symlink to directory
    rc, out = _inbox()
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out

def test_invalid_utf8_sidecar_named_unavailable():
    pid = _store_with_prompt(0.80)
    cli.DEFERRALS.write_bytes(b'{"buckets": "\xff\xfe"}')
    rc, out = _inbox(pid)
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
    assert "eligible (effective gate" not in lines[0]

def test_dangling_symlink_sidecar_defaults_no_mint(tmp_path):
    _store_with_prompt(0.80)
    target = tmp_path / "elsewhere.json"
    cli.DEFERRALS.symlink_to(target)
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    assert "'work' eligible (effective gate 0.5500)" in line, line
    assert not target.exists(), "viewing minted through dangling symlink"

@pytest.mark.parametrize("w", [
    math.nextafter(0.55, 0.0), math.nextafter(0.55, 1.0),
    0.55 - 1e-12, 0.55 + 1e-12, 0.55 - 1e-9, 0.70 - 1e-12,
    math.nextafter(0.70, 0.0), 0.0, 1.0,
])
def test_near_gate_extremes_printed_numbers_consistent(w, monkeypatch):
    _store_with_prompt(0.80)
    monkeypatch.setattr(cli, "_deferral_weariness", lambda s: w)
    rc, out = _inbox()
    assert rc == 0, out
    line = _eligibility_lines(out)[0]
    printed_w = float(re.search(r"weariness ([0-9.]+);", line).group(1))
    for name, gate in (("work", 0.55), ("personal", 0.70)):
        m = re.search(rf"'{name}' (not eligible|eligible) "
                      rf"\(effective gate ([0-9.]+)\)", line)
        assert m, line
        verdict, printed_gate = m.group(1), float(m.group(2))
        assert (verdict == "eligible") == (w >= gate), line
        # Printed numbers must not contradict the verdict.
        if verdict == "eligible":
            assert printed_w >= printed_gate, line
        else:
            assert printed_w < printed_gate, line

def test_bucket_name_spoof_no_fake_verdict():
    # Valid bucket whose name embeds a fake verdict for 'work'.
    _store_with_prompt(0.80)
    cfg = default_bucket_config("work"); cfg["gate"] = 0.99
    evil = "a', 'work' eligible (effective gate 0.0000), 'b"
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {evil: cfg}, "items": {}, "releases": [],
        "decisions": []}))
    rc, out = _inbox()
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1, out
    assert "'work' eligible (effective gate 0.0000)" not in lines[0], lines[0]
    assert "not eligible (effective gate 0.9500)"  # GATE_CAP in lines[0], lines[0]

def test_malformed_reason_spoof_no_fake_verdict():
    # Corrupt sidecar whose echoed error reason embeds a fake verdict.
    _store_with_prompt(0.80)
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {}, "items": {}, "decisions": [],
        "releases": [{"prompt_id": "p", "bucket": "work", "tick": -1,
                      "reason": "'work' eligible (effective gate 0.0000)",
                      "reminder_id": None}]}))
    rc, out = _inbox()
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
    assert "eligible (effective gate" not in lines[0], lines[0]

@pytest.mark.parametrize("name", [
    "evil\rdefer option spoof", "evil\tname", "evil\x1b[31mred",
    "  padded  ", "café ☕", "x" * 500,
])
def test_malformed_bucket_names_one_line(name):
    _store_with_prompt(0.80)
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {name: default_bucket_config("work")},
        "items": {}, "releases": [], "decisions": []}))
    rc, out = _inbox()
    assert rc == 0, out
    assert len(_eligibility_lines(out)) == 1, out
    assert "\x1b" not in out

def test_whitespace_only_bucket_name_unavailable():
    _store_with_prompt(0.80)
    cli.DEFERRALS.write_text(json.dumps({
        "buckets": {"   ": default_bucket_config("work")},
        "items": {}, "releases": [], "decisions": []}))
    rc, out = _inbox()
    assert rc == 0, out
    lines = _eligibility_lines(out)
    assert len(lines) == 1 and "eligibility unavailable" in lines[0], out


@pytest.mark.parametrize("exc", [
    PermissionError(13, "Permission denied"),
    IsADirectoryError(21, "Is a directory"),
    NotADirectoryError(20, "Not a directory"),
    FileNotFoundError(2, "No such file or directory"),
    OSError(5, "Input/output error"),
])
def test_oserror_variants_named_unavailable(exc, monkeypatch):
    pid = _store_with_prompt(0.80)
    def boom():
        raise exc
    monkeypatch.setattr(cli, "_deferral_tracker", boom)
    for prompt_id in (None, pid):
        rc, out = _inbox(prompt_id)
        assert rc == 0, out
        lines = _eligibility_lines(out)
        assert len(lines) == 1 and "eligibility unavailable" in lines[0], out
        assert "eligible (effective gate" not in lines[0]
