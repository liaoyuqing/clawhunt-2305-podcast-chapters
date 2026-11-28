"""The four evidence logs must match a fresh run, line for line.

Without this test, ``docs/checks/*.log`` would be a screenshot: correct on
the day it was taken and silently wrong afterwards. Every assertion here
regenerates the log in memory, so a regression in the pipeline turns the
committed log red instead of leaving a stale all-pass file behind.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import checks

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "docs" / "checks"
NAMES = ("ac1-schema.log", "ac2-coverage.log", "ac3-grounding.log", "ac4-prompts.log")


@pytest.fixture(scope="module")
def fresh():
    return checks.build()


def test_all_four_logs_exist():
    for name in NAMES:
        assert (LOG_DIR / name).exists(), name


@pytest.mark.parametrize("name", NAMES)
def test_log_matches_a_fresh_run(name, fresh):
    committed = (LOG_DIR / name).read_text(encoding="utf-8")
    assert committed == fresh[name], "docs/checks/%s is stale" % name


def test_ac1_log_ends_with_five_of_five(fresh):
    lines = fresh["ac1-schema.log"].strip().splitlines()
    assert lines[-1] == "ALL_PASS=5/5"
    body = [line for line in lines if line.startswith("ep")]
    assert len(body) == 5
    assert all("schema=PASS" in line and "rules=PASS" in line for line in body)


def test_ac2_log_reports_zero_gaps_and_overlaps(fresh):
    body = [line for line in fresh["ac2-coverage.log"].splitlines() if line.startswith("ep")]
    assert len(body) == 5
    for line in body:
        assert "gaps=0" in line, line
        assert "overlaps=0" in line, line
        assert "bound=PASS" in line, line
        assert "minutes=[" in line and "covered=1.." in line


def test_ac3_log_carries_a_working_negative_control(fresh):
    text = fresh["ac3-grounding.log"]
    assert "TOTAL_VIOLATIONS=0" in text
    assert "injected=1 detected_numbers=1" in text
    assert "CONTROL_PASS=yes" in text
    assert "checked_numbers=" in text and "checked_entities=" in text


def test_ac4_log_names_the_prompt_version_and_three_shots(fresh):
    text = fresh["ac4-prompts.log"]
    assert "prompt_id=ip.chapters.v1 version=1" in text
    assert "few_shots=3" in text
    assert "each_schema=PASS" in text
    assert "FEW_SHOT_COUNT_OK=yes" in text


def test_check_mode_reports_a_match(capsys):
    assert checks.main(["--check"]) == 0
    assert "match a fresh run" in capsys.readouterr().out