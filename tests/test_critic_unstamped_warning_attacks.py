"""Critic attacks on the unstamped-thought warning (2026-12-21).

Spec: leakage-spec-2026-12-21. Builder tests cover the happy paths and
invalid-label/missing-prompt refusals. These attack the refusal paths
the builder did not pin (duplicate-recent, empty/whitespace text and
label, stale prompt, no-text answer), label normalization edges
(stripped/unicode/repeated --thinker), and that read-only commands
never warn. Every objection is a test; all stores are /tmp via the
autouse conftest redirect.
"""
from __future__ import annotations

import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from calibos_mind import cli

WARNING = cli._UNSTAMPED_WARNING


def _capture(*argv):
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


# Refusals after the builder's coverage must never warn -------------------

def test_think_duplicate_recent_refused_no_second_warning():
    rc, _, err = _capture("think", "a thought said twice in a row")
    assert rc == 0 and err == WARNING + "\n"
    rc, out, err = _capture("think", "a thought said twice in a row")
    assert rc == 1
    assert "nothing recorded" in out
    assert WARNING not in out and err == ""
    _thought("a thought said twice in a row")  # exactly one record


def test_think_empty_and_whitespace_text_refused_no_warning():
    before = len(_records())
    for text in ("", "   "):
        rc, out, err = _capture("think", text)
        assert rc == 1
        assert WARNING not in out and err == ""
    assert len(_records()) == before


def test_think_empty_and_whitespace_label_refused_no_warning_no_record():
    # An explicitly supplied but blank label is not "no label": it must
    # be refused (existing validator), never silently treated as
    # unstamped-with-warning or stamped-with-blank.
    before = len(_records())
    for label in ("", "   "):
        rc, out, err = _capture("think", "--thinker", label,
                                "a thought with a blank label")
        assert rc == 1
        assert "nothing recorded" in out
        assert WARNING not in out and err == ""
    assert len(_records()) == before


def test_answer_no_text_no_warning_prompt_kept():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001")
    assert rc == 1
    assert WARNING not in out and err == ""
    rc, _, err = _capture("answer", "prompt-0001", "a considered answer")
    assert rc == 0 and err == WARNING + "\n"


def test_answer_whitespace_text_refused_no_warning_prompt_kept():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    before = len(_records())
    rc, out, err = _capture("answer", "prompt-0001", "   ")
    assert rc == 1
    assert "prompt kept" in out
    assert WARNING not in out and err == ""
    assert len(_records()) == before
    rc, _, err = _capture("answer", "prompt-0001", "a considered answer")
    assert rc == 0 and err == WARNING + "\n"


def test_answer_duplicate_recent_refused_no_warning():
    rc, _, err = _capture("think", "words already thought recently")
    assert rc == 0 and err == WARNING + "\n"
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001",
                            "words already thought recently")
    assert rc == 1
    assert "nothing recorded" in out
    assert WARNING not in out and err == ""


def test_answer_stale_prompt_refused_no_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    # Unseen external material between queue and answer stales the view.
    rc, _, _ = _capture("note", "something happened in the world")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001", "a considered answer")
    assert rc == 1, out
    assert "refused" in out
    assert WARNING not in out and err == ""


# Label normalization edges: stamped means no warning ---------------------

def test_think_label_with_surrounding_space_stamped_stripped_no_warning():
    rc, _, err = _capture("think", "--thinker", "  model-A  ",
                          "a thought with a padded label")
    assert rc == 0 and err == ""
    assert _thought("a thought with a padded label")["thinker"] == "model-A"


def test_think_unicode_label_no_warning():
    rc, _, err = _capture("think", "--thinker", "modèle-ü",
                          "a thought with a unicode label")
    assert rc == 0 and err == ""
    assert _thought("a thought with a unicode label")["thinker"] == "modèle-ü"


def test_think_repeated_thinker_flag_last_wins_no_warning():
    rc, _, err = _capture("think", "--thinker", "model-A",
                          "--thinker", "model-B",
                          "a thought with two labels offered")
    assert rc == 0 and err == ""
    assert _thought("a thought with two labels offered")["thinker"] == "model-B"


def test_answer_blank_label_refused_prompt_kept_no_warning():
    rc, _, _ = _capture("queue", "an invitation to think")
    assert rc == 0
    rc, out, err = _capture("answer", "prompt-0001", "a considered answer",
                            "--thinker", "   ")
    assert rc == 1
    assert "prompt kept" in out
    assert WARNING not in out and err == ""
    rc, _, err = _capture("answer", "prompt-0001", "a considered answer",
                          "--thinker", "model-B")
    assert rc == 0 and err == ""


# Stream discipline and read-only paths -----------------------------------

def test_warning_never_on_stdout_and_stdout_shape_unchanged():
    rc, out, err = _capture("think", "stdout stays clean of warnings")
    assert rc == 0
    assert WARNING not in out
    assert out.startswith("thought recorded as ")
    assert err == WARNING + "\n"
    assert err.count("\n") == 1  # one line, exactly


def test_read_only_thinkers_command_never_warns():
    rc, _, err = _capture("think", "an unstamped thought for the report")
    assert rc == 0 and err == WARNING + "\n"
    rc, out, err = _capture("thinkers")
    assert rc == 0
    assert err == "" and WARNING not in out
    assert "unstamped: 1" in out


def test_thinkers_counts_stamped_after_warning_path():
    rc, _, _ = _capture("think", "first unstamped thought here")
    assert rc == 0
    rc, _, err = _capture("think", "--thinker", "model-A",
                          "then a stamped thought here")
    assert rc == 0 and err == ""
    rc, out, err = _capture("thinkers")
    assert rc == 0 and err == ""
    assert "unstamped: 1" in out
    assert '"model-A": 1' in out
