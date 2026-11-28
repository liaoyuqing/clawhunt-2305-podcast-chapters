"""Merging: seam folding, clipping, and the coverage assertions."""

from __future__ import annotations

import pytest

from app.merge import CoverageError, assert_coverage, coverage_report, merge_chapters
from app.models import Chapter, Segment, Transcript
from app.render import render_span


def _transcript(minutes: int = 10) -> Transcript:
    segments = []
    for seq in range(1, 41):
        start = (seq - 1) * minutes * 60_000 // 40
        end = seq * minutes * 60_000 // 40
        segments.append(Segment(seq=seq, start_ms=start, end_ms=end,
                                speaker="嘉宾 测试", text="第%d段内容。" % seq))
    return Transcript(id="mini", kind="talk", title="合成稿", speakers=("嘉宾 测试",),
                      total_ms=minutes * 60_000, segments=tuple(segments))


def test_seam_chapters_fold_into_one():
    transcript = _transcript(10)
    left = render_span(transcript, 1, 22)
    right = render_span(transcript, 18, 40)
    merged = merge_chapters([left, right], transcript)
    assert len(merged) == 1
    assert merged[0].start_seq == 1
    assert merged[0].end_seq == 40


def test_chapter_exactly_straddling_the_cut_is_not_split():
    transcript = _transcript(10)
    left = render_span(transcript, 1, 25)
    right = render_span(transcript, 20, 40)
    merged = merge_chapters([left, right], transcript)
    assert len(merged) == 1
    assert (merged[0].start_seq, merged[0].end_seq) == (1, 40)


def test_cut_landing_on_a_chapter_boundary_keeps_two_chapters():
    transcript = _transcript(10)
    left = render_span(transcript, 1, 20)
    right = render_span(transcript, 21, 40)
    merged = merge_chapters([left, right], transcript)
    assert len(merged) == 2
    assert (merged[0].end_seq, merged[1].start_seq) == (20, 21)


def test_ceiling_prevents_a_runaway_chapter():
    transcript = _transcript(40)
    left = render_span(transcript, 1, 20)
    right = render_span(transcript, 15, 40)
    merged = merge_chapters([left, right], transcript, ceiling_ms=12 * 60_000)
    assert len(merged) == 2
    for chapter in merged:
        assert chapter.span <= 40
    assert_coverage(merged, transcript.last_seq)


def test_merge_is_stable_under_input_order(transcripts):
    episode = transcripts["ep02"]
    chapters = [render_span(episode, 1, 12), render_span(episode, 13, 30),
                render_span(episode, 31, episode.last_seq)]
    forward = merge_chapters(chapters, episode)
    backward = merge_chapters(list(reversed(chapters)), episode)
    assert [(c.start_seq, c.end_seq) for c in forward] == [
        (c.start_seq, c.end_seq) for c in backward
    ]


def test_gap_raises_coverage_error():
    transcript = _transcript(10)
    broken = [render_span(transcript, 1, 10), render_span(transcript, 21, 40)]
    with pytest.raises(CoverageError):
        assert_coverage(broken, transcript.last_seq)


def test_overlap_raises_coverage_error():
    transcript = _transcript(10)
    broken = [render_span(transcript, 1, 20), render_span(transcript, 15, 40)]
    with pytest.raises(CoverageError):
        assert_coverage(broken, transcript.last_seq)


def test_coverage_report_counts_match_chapters(transcripts):
    episode = transcripts["ep03"]
    chapters = merge_chapters(
        [render_span(episode, 1, 30), render_span(episode, 28, episode.last_seq)],
        episode,
    )
    report = coverage_report(chapters, episode.last_seq)
    assert report["covered_all"] is True
    assert report["gap_count"] == 0
    assert report["overlaps"] == 0
    assert report["sum_spans"] == episode.last_seq
