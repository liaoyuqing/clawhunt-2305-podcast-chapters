"""Grounding: every number, entity and quoted phrase must be traceable."""

from __future__ import annotations

import pytest

from app.grounding import (
    GroundingError,
    assert_grounded,
    check_chapter,
    check_grounding,
    check_numbers,
    check_provenance,
    extract_entities,
    extract_numbers,
    load_entities,
    number_tokens,
)
from app.models import Chapter
from app.render import render_span


def _plant(episode, start_seq, end_seq, title=None, summary=None):
    base = render_span(episode, start_seq, end_seq)
    return Chapter(
        start_seq=base.start_seq,
        end_seq=base.end_seq,
        title=base.title if title is None else title,
        summary=base.summary if summary is None else summary,
        keywords=base.keywords,
    )


def test_numbers_keep_their_unit():
    assert extract_numbers("去年 3800 万，覆盖 12 个城市，93% 续约") == ["3800万", "12个", "93%"]
    assert extract_numbers("没有数字的一段话") == []
    assert extract_numbers("增长 1.2 亿") == ["1.2亿"]
    assert extract_numbers("一共 3 期，每期 20 分钟") == ["3期", "20分钟"]


def test_whitespace_between_digits_and_unit_is_ignored():
    assert number_tokens("铺到 3 条产线") == number_tokens("铺到3条产线")
    assert extract_numbers("铺到 3 条产线") == ["3条"]


def test_entities_match_whitelist_longest_first():
    entities = ["云栖智造", "云栖"]
    assert extract_entities("云栖智造去年扩产", entities) == ["云栖智造"]
    assert extract_entities("与云栖无关的一句话", entities) == ["云栖"]


def test_prefix_of_a_real_number_does_not_pass(transcripts):
    """470 must not be grounded by a real 4700: containment would let it through."""
    episode = transcripts["ep01"]
    source = "去年做了 4700 万次曝光。"
    chapter = _plant(episode, 1, 10, summary="去年做了 470 万次曝光。")
    violations = check_numbers(chapter, source)
    assert [item["value"] for item in violations] == ["470万"]


def test_extension_of_a_real_number_does_not_pass(transcripts):
    """47000 must not be grounded by a real 4700 either."""
    episode = transcripts["ep01"]
    source = "去年做了 4700 万次曝光。"
    chapter = _plant(episode, 1, 10, summary="去年做了 47000 万次曝光。")
    violations = check_numbers(chapter, source)
    assert [item["value"] for item in violations] == ["47000万"]


def test_matching_number_passes(transcripts):
    episode = transcripts["ep01"]
    source = "去年做了 4700 万次曝光。"
    chapter = _plant(episode, 1, 10, summary="去年做了4700万次曝光。")
    assert check_numbers(chapter, source) == []


def test_unit_must_match_too(transcripts):
    """3800 by itself is not the same claim as 3800万."""
    episode = transcripts["ep01"]
    source = "叠加 3800 万次曝光。"
    chapter = _plant(episode, 1, 10, summary="叠加 3800 次曝光。")
    assert [item["value"] for item in check_numbers(chapter, source)] == ["3800次"]


def test_all_five_episodes_have_zero_violations(transcripts, generator):
    from app.pipeline import run

    for episode in transcripts.values():
        result = run(episode, generator)
        assert result.grounding["violation_count"] == 0, (episode.id, result.grounding["violations"][:3])
        assert result.grounding["checked_numbers"] > 0


def test_every_episode_has_verbatim_provenance_too(transcripts, generator):
    """Zero violations must not be zero checks: the provenance rule has to run."""
    from app.pipeline import run

    for episode in transcripts.values():
        result = run(episode, generator)
        for chapter in result.chapters:
            source = episode.text_for(chapter.start_seq, chapter.end_seq)
            assert check_provenance(chapter, source) == [], (episode.id, chapter.title)


def test_invented_company_not_on_the_whitelist_is_caught(transcripts):
    """The whitelist cannot know every name; the verbatim rule must."""
    episode = transcripts["ep01"]
    source = episode.text_for(1, 10)
    chapter = _plant(episode, 1, 10, title="启元数科的产线改造")
    assert "启元数科" not in load_entities()
    violations = check_provenance(chapter, source)
    assert [item["value"] for item in violations] == ["启元数科的产线改造"]


def test_injected_number_is_reported(transcripts):
    episode = transcripts["ep01"]
    planted = _plant(episode, 1, 10, title="营收 4200 万的产线改造")
    violations = check_chapter(planted, episode, load_entities())
    numbers = [item["value"] for item in violations if item["kind"] == "number"]
    assert numbers == ["4200万"]
    # The same title also trips the verbatim rule; two rules, two reasons.
    assert "text" in [item["kind"] for item in violations]


def test_injected_entity_is_reported(transcripts):
    episode = transcripts["ep01"]
    planted = Chapter(1, 10, "敏行资本的做法", "这一章讲资本怎么配合。", ("资本",))
    violations = check_chapter(planted, episode, load_entities())
    kinds = [item["kind"] for item in violations]
    assert "entity" in kinds
    assert ("敏行资本" in [item["value"] for item in violations])


def test_number_outside_the_chapter_range_is_reported(transcripts):
    """Real somewhere else in the episode is still a violation in this chapter."""
    episode = transcripts["ep02"]
    first = render_span(episode, 1, 10)
    planted = Chapter(first.start_seq, first.end_seq, first.title,
                      "这一段提到 1.2 亿的规模。", first.keywords)
    violations = check_chapter(planted, episode, load_entities())
    assert "1.2亿" in [item["value"] for item in violations]


def test_grounding_sample_is_not_vacuous(transcripts, generator):
    from app.pipeline import run

    report = run(transcripts["ep03"], generator).grounding
    assert report["checked_numbers"] >= 3
    assert report["ok"] is True


def test_check_grounding_aggregates_over_chapters(transcripts):
    episode = transcripts["ep04"]
    chapters = [render_span(episode, 1, 15), render_span(episode, 16, episode.last_seq)]
    report = check_grounding(chapters, episode)
    assert report["violation_count"] == 0
    assert report["ok"] is True
    assert report["by_kind"] == {}


def test_assert_grounded_raises_instead_of_reporting(transcripts):
    episode = transcripts["ep01"]
    planted = Chapter(1, 10, "启元数科的做法", "这一章讲怎么做。", ("做法",))
    with pytest.raises(GroundingError):
        assert_grounded([planted], episode)