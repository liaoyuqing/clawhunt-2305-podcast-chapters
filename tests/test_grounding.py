"""Grounding: every number and entity must be traceable to the transcript."""

from __future__ import annotations

import pytest

from app.grounding import (
    check_chapter,
    check_grounding,
    extract_entities,
    extract_numbers,
    load_entities,
)
from app.models import Chapter
from app.render import render_span


def test_numbers_are_extracted_in_order():
    assert extract_numbers("去年 3800 万，覆盖 12 个城市，93% 续约") == ["3800", "12", "93%"]
    assert extract_numbers("没有数字的一段话") == []
    assert extract_numbers("增长 1.2 亿") == ["1.2"]


def test_entities_match_whitelist_longest_first():
    entities = ["云栖智造", "云栖"]
    assert extract_entities("云栖智造去年扩产", entities) == ["云栖智造"]
    assert extract_entities("与云栖无关的一句话", entities) == ["云栖"]


def test_all_five_episodes_have_zero_violations(transcripts, generator):
    from app.pipeline import run

    for episode in transcripts.values():
        result = run(episode, generator)
        assert result.grounding["violation_count"] == 0, (episode.id, result.grounding)
        assert result.grounding["checked_numbers"] > 0


def test_injected_number_is_reported(transcripts):
    episode = transcripts["ep01"]
    chapter = render_span(episode, 1, 10)
    planted = Chapter(
        start_seq=chapter.start_seq,
        end_seq=chapter.end_seq,
        title="营收 4200 万的产线改造",
        summary=chapter.summary,
        keywords=chapter.keywords,
    )
    violations = check_chapter(planted, episode, load_entities())
    assert [item["value"] for item in violations] == ["4200"]
    assert violations[0]["kind"] == "number"


def test_injected_entity_is_reported(transcripts):
    episode = transcripts["ep01"]
    chapter = render_span(episode, 1, 10)
    planted = Chapter(
        start_seq=chapter.start_seq,
        end_seq=chapter.end_seq,
        title="敏行资本的做法",
        summary=chapter.summary,
        keywords=chapter.keywords,
    )
    violations = check_chapter(planted, episode, load_entities())
    assert [item["value"] for item in violations] == ["敏行资本"]
    assert violations[0]["kind"] == "entity"


def test_number_outside_the_chapter_range_is_reported(transcripts):
    episode = transcripts["ep02"]
    # 1.2 亿 is spoken in a later block; quoting it in the first chapter is a
    # real grounding break even though the string exists somewhere downstream.
    first = render_span(episode, 1, 10)
    planted = Chapter(
        start_seq=first.start_seq,
        end_seq=first.end_seq,
        title=first.title,
        summary="这一段提到 1.2 亿的规模。",
        keywords=first.keywords,
    )
    violations = check_chapter(planted, episode, load_entities())
    assert [item["value"] for item in violations] == ["1.2"]


def test_grounding_sample_is_not_vacuous(transcripts, generator):
    """The checker must be reading something: counts are non-zero."""
    from app.pipeline import run

    result = run(transcripts["ep03"], generator)
    report = result.grounding
    assert report["checked_numbers"] >= 3
    assert report["checked_entities"] >= 3
    assert report["ok"] is True


def test_check_grounding_aggregates_over_chapters(transcripts):
    episode = transcripts["ep04"]
    chapters = [render_span(episode, 1, 15), render_span(episode, 16, episode.last_seq)]
    report = check_grounding(chapters, episode)
    assert report["violation_count"] == 0
    assert report["ok"] is True
    assert len(report["violations"]) == 0
