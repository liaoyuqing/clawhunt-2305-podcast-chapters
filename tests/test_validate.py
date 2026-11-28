"""Validation: schema, business rules, and the one-retry contract."""

from __future__ import annotations

import copy

import pytest

from app.validate import (
    ChaptersStepFailed,
    chapter_rules,
    is_valid,
    load_schema,
    validate_payload,
    validate_with_retry,
)


def _good() -> dict:
    return {
        "chapters": [
            {
                "start_seq": 1,
                "end_seq": 10,
                "title": "数据中台与流程线上化",
                "summary": "从三条产线起步，先做标准化再谈规模。",
                "keywords": ["数据中台", "流程线上化"],
            }
        ]
    }


def test_valid_payload_passes():
    assert is_valid(_good())
    assert validate_payload(_good()) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["chapters"][0].pop("keywords"),
        lambda p: p["chapters"][0].update(topic_key="x"),
        lambda p: p["chapters"][0].update(title="标题结尾带句号。"),
        lambda p: p["chapters"][0].update(title="这是一个超过二十个字符的标题用来触发长度校验失败的情况"),
        lambda p: p["chapters"][0].update(summary="太长" * 31),
        lambda p: p["chapters"][0].update(keywords=["一", "二", "三", "四"]),
    ],
)
def test_invalid_payload_reports_violation(mutate):
    payload = _good()
    mutate(payload)
    assert is_valid(payload) is False
    assert validate_payload(payload)


def test_single_retry_succeeds_on_second_attempt():
    calls = []

    def generate(attempt, errors):
        calls.append((attempt, len(errors)))
        return _good() if attempt == 2 else {"chapters": [{"start_seq": 1}]}

    outcome = validate_with_retry(generate)
    assert outcome["attempts"] == 2
    assert outcome["errors"] == []
    assert calls[0] == (1, 0)
    assert calls[1][0] == 2
    # the retry is told exactly how many violations the first payload had
    assert calls[1][1] == len(validate_payload({"chapters": [{"start_seq": 1}]}))


def test_two_failures_raise_and_flag_human():
    calls = []

    def generate(attempt, errors):
        calls.append(attempt)
        return {"chapters": "not a list"}

    with pytest.raises(ChaptersStepFailed) as excinfo:
        validate_with_retry(generate)
    assert excinfo.value.attempts == 2
    assert excinfo.value.needs_human is True
    assert calls == [1, 2]
    assert excinfo.value.errors


def test_retry_budget_is_exactly_one_extra_call():
    counter = {"n": 0}

    def generate(attempt, errors):
        counter["n"] += 1
        return {"chapters": []}

    with pytest.raises(ChaptersStepFailed):
        validate_with_retry(generate)
    assert counter["n"] == 2


def test_chapter_rules_catch_what_schema_cannot():
    assert chapter_rules({"start_seq": 1, "end_seq": 2, "title": "正常标题",
                          "summary": "正常摘要内容", "keywords": ["甲", "乙"]}) == []
    assert chapter_rules({"start_seq": 5, "end_seq": 2, "title": "倒序",
                          "summary": "摘要正常", "keywords": ["甲"]})
    assert chapter_rules({"start_seq": 1, "end_seq": 2, "title": "标题，",
                          "summary": "摘要正常", "keywords": ["甲"]})


def test_schema_file_is_draft_2020_12():
    schema = load_schema()
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["properties"]["chapters"]["items"]["additionalProperties"] is False


def test_schema_rejects_extra_top_level_field():
    payload = _good()
    payload["meta"] = {"model": "stub"}
    assert is_valid(payload) is False
