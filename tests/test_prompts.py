"""Prompt files: version, few-shots, and variable hygiene."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.prompts import PromptError, build_messages, load_prompt
from app.validate import is_valid
from app.windows import plan_windows

ROOT = Path(__file__).resolve().parents[1]


def test_v1_identifies_itself_as_ip_chapters_v1(prompts_root):
    pack = load_prompt(1, prompts_root)
    assert pack.prompt_id == "ip.chapters.v1"
    assert pack.version == 1
    assert pack.schema_id == "chapters.v1"


def test_exactly_three_few_shot_examples(prompts_root):
    pack = load_prompt(1, prompts_root)
    assert len(pack.few_shots) == 3
    for shot in pack.few_shots:
        assert shot["input"], shot["id"]
        assert shot["expected"]["chapters"], shot["id"]


def test_every_few_shot_passes_the_schema(prompts_root):
    pack = load_prompt(1, prompts_root)
    for shot in pack.few_shots:
        payload = shot["expected"]
        assert is_valid({"chapters": payload["chapters"]}), shot["id"]


def test_few_shot_titles_obey_the_writing_rules(prompts_root):
    pack = load_prompt(1, prompts_root)
    for shot in pack.few_shots:
        for chapter in shot["expected"]["chapters"]:
            title = chapter["title"]
            assert len(title) <= 20, (shot["id"], title)
            assert title[-1] not in "，。！？、；：,.!?;:", (shot["id"], title)
            assert len(chapter["summary"]) <= 60, (shot["id"], chapter["summary"])
            assert 1 <= len(chapter["keywords"]) <= 3


def test_v1_and_v2_coexist_and_share_the_schema(prompts_root):
    v1 = load_prompt(1, prompts_root)
    v2 = load_prompt(2, prompts_root)
    assert v1.prompt_id == "ip.chapters.v1"
    assert v2.prompt_id == "ip.chapters.v2"
    assert v2.version == 2
    assert v1.schema_id == v2.schema_id == "chapters.v1"
    assert len(v2.few_shots) == 3


def test_version_directory_mismatch_is_rejected(prompts_root):
    with pytest.raises(PromptError):
        load_prompt(2, prompts_root / "v1")


def test_system_prompt_states_the_hard_rules(prompts_root):
    pack = load_prompt(1, prompts_root)
    system = pack.system
    for phrase in ("20 字", "60 字", "5–10 章", "8–12 分钟", "不得出现", "ip.chapters.v1"):
        assert phrase in system, phrase


def test_user_template_renders_every_variable(transcripts, prompts_root):
    pack = load_prompt(1, prompts_root)
    episode = transcripts["ep01"]
    batches = plan_windows(episode)
    messages = build_messages(pack, episode, batches[0], len(batches))
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    body = messages[1]["content"]
    assert "{{" not in body
    assert episode.title in body
    assert "[1] 00:00:00" in body
    assert "第 1 批" in body and "共 %d 批" % len(batches) in body


def test_missing_variable_raises(prompts_root):
    pack = load_prompt(1, prompts_root)
    with pytest.raises(PromptError):
        pack.render_user({"episode_title": "只有标题"})


def test_unknown_variable_raises(prompts_root):
    pack = load_prompt(1, prompts_root)
    values = {name: "x" for name in pack.variables}
    values["nope"] = "1"
    with pytest.raises(PromptError):
        pack.render_user(values)
