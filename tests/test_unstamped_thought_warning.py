"""Tests for the unstamped-thought CLI warning (Domain 23, LLM leakage).

Spec: leakage-spec-2026-12-21 (goal hidden_files). The thinker stamp
shipped 2026-11-16 but conduct never adopted it (100/100 recent
thinker-authored thoughts unstamped at tick 1723), so `mind think` and
non-silent `mind answer` warn on stderr when no --thinker label is
supplied. Recording still succeeds exactly as before; no label is
invented or defaulted; stamped and --silent paths never warn.

All fixtures live in /tmp via the autouse conftest redirect — the live
store is never touched.
"""
from __future__ import annotations

import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from calibos_mind import cli

WARNING = cli._UNSTAMPED_WARNING


def _capture(*argv):
    """Run the CLI, returning (rc, stdout, stderr) kept separate so the
    warning's stream is part of the contract under test."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def _records():
    return cli._subject().inspect()["workspace"]["records"]


def _thought(text):
    matches = [r for r in _records()
               if r["source"] == "thought" and r["first_person"] == text]
    assert len(matches) == 1
    return matches[0]


# 1. think ----------------------------------------------------------------

def test_think_without_label_warns_once_on_stderr_and_records_unstamped():
    rc, out, err = _capture("think", "an unstamped voluntary thought")
    assert rc == 0
    assert "thought recorded as" in out
    assert err == WARNING + "\n"
    assert err.count("warning:") == 1
    assert "unstamped" in err and "mind thinkers" in err
    match = _thought("an unstamped voluntary thought")
    assert "thinker" not in match
    assert match["generated_by"] == "voluntary"


def test_think_with_label_stamped_and_no_warning():
    rc, out, err = _capture("think", "--thinker", "model-A",
                            "a stamped voluntary thought")
    assert rc == 0
    assert "thought recorded as" in out
    assert err == ""
    assert _thought("a stamped voluntary thought")["thinker"] == "model-A"


def test_think_inspection_without_label_also_warns():
    rc, _, err = _capture("think", "--inspection",
                          "an unstamped inspection report")
    assert rc == 0
    assert err == WARNING + "\n"
    match = _thought("an unstamped inspection report")
    assert "thinker" not in match
    assert match["generated_by"] == "voluntary:inspection"


# 2. answer ---------------------------------------------------------------

def test_answer_without_label_warns_once_and_records_unstamped():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001", "a considered answer")
    assert rc == 0
    assert "thought recorded as" in out
    assert err == WARNING + "\n"
    assert err.count("warning:") == 1
    assert "thinker" not in _thought("a considered answer")


def test_answer_with_label_stamped_and_no_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001", "a considered answer",
                            "--thinker", "model-B")
    assert rc == 0
    assert "thought recorded as" in out
    assert err == ""
    assert _thought("a considered answer")["thinker"] == "model-B"


def test_answer_silent_unchanged_no_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    before = len(_records())
    rc, out, err = _capture("answer", "prompt-0001", "--silent")
    assert rc == 0
    assert "let pass (silence)" in out
    assert err == ""
    assert WARNING not in out
    assert len(_records()) == before


def test_answer_silent_with_thinker_keeps_existing_notice_no_new_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001", "--silent",
                            "--thinker", "model-A")
    assert rc == 1
    assert "--thinker has no effect with --silent" in out
    assert WARNING not in out and WARNING not in err
    # Prompt still waiting: nothing was consumed.
    rc, _, err = _capture("answer", "prompt-0001", "--silent")
    assert rc == 0
    assert err == ""


# 3. Refusals never warn ----------------------------------------------------

def test_think_invalid_label_rejected_no_warning_no_record():
    before = len(_records())
    rc, out, err = _capture("think", "--thinker", "bad\nlabel",
                            "a thought with a bad label")
    assert rc == 1
    assert "nothing recorded" in out
    assert WARNING not in out and WARNING not in err
    assert len(_records()) == before


def test_answer_invalid_label_rejected_prompt_kept_no_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    before = len(_records())
    rc, out, err = _capture("answer", "prompt-0001", "a considered answer",
                            "--thinker", "bad\nlabel")
    assert rc == 1
    assert "prompt kept" in out
    assert WARNING not in out and WARNING not in err
    assert len(_records()) == before
    # The prompt survived: answering it cleanly still works (and warns,
    # since that answer is unstamped).
    rc, _, err = _capture("answer", "prompt-0001", "a considered answer")
    assert rc == 0
    assert err == WARNING + "\n"


def test_answer_missing_prompt_no_warning():
    rc, out, err = _capture("answer", "prompt-9999", "an answer to nothing")
    assert rc == 1
    assert "nothing consumed" in out
    assert WARNING not in out and WARNING not in err


# 4. No private content in the warning; determinism -------------------------

def test_warning_contains_no_thought_or_prompt_text():
    secret_thought = "zxqv distinctive private thought wording"
    rc, _, err = _capture("think", secret_thought)
    assert rc == 0
    assert err == WARNING + "\n"
    assert secret_thought not in err and "zxqv" not in err

    secret_prompt = "wqjk distinctive private prompt wording"
    secret_answer = "plmn distinctive private answer wording"
    rc, _, _ = _capture("queue", secret_prompt)
    assert rc == 0
    rc, _, err = _capture("answer", "prompt-0001", secret_answer)
    assert rc == 0
    assert err == WARNING + "\n"
    assert secret_prompt not in err and secret_answer not in err
    assert "wqjk" not in err and "plmn" not in err


def test_warning_is_deterministic_across_unstamped_thinks():
    errs = []
    for text in ("first deterministic unstamped thought",
                 "second deterministic unstamped thought"):
        rc, _, err = _capture("think", text)
        assert rc == 0
        errs.append(err)
    assert errs[0] == errs[1] == WARNING + "\n"


# 5. Help -------------------------------------------------------------------

@pytest.mark.parametrize("cmd", ["think", "answer"])
def test_help_notes_unstamped_warning(cmd):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        with pytest.raises(SystemExit) as exc:
            cli.main([cmd, "--help"])
    assert exc.value.code == 0
    # argparse wraps help text; normalize whitespace before matching.
    normalized = " ".join(out.getvalue().split())
    assert "without it, a warning notes the thought is recorded " \
           "unstamped" in normalized
