"""Acceptance criterion 2: count in range, full coverage, no overlap, band."""

from __future__ import annotations

import pytest

from app.band import BANDS, band_for, chapter_ms, enforce_band, span_ms
from app.merge import coverage_report
from app.models import Chapter, Segment, Transcript

EPISODES = ("ep01", "ep02", "ep03", "ep04", "ep05")


def _clean_run(transcript):
    """Chapters straight out of the pipeline, before any hand-made damage."""
    from app.generator.stub import StubChapterGenerator
    from app.pipeline import run

    return run(transcript, StubChapterGenerator()).chapters


def _covered(chapters, total):
    """The two expressions the brief pins the assertion to."""
    covered = []
    for chapter in chapters:
        covered.extend(range(chapter.start_seq, chapter.end_seq + 1))
    return covered, set(covered) == set(range(1, total + 1))


@pytest.mark.parametrize("episode_id", EPISODES)
def test_coverage_is_exact_and_disjoint(episode_id, transcripts, generator):
    from app.pipeline import run

    transcript = transcripts[episode_id]
    result = run(transcript, generator)
    covered, complete = _covered(result.chapters, transcript.last_seq)
    assert complete, episode_id
    assert len(covered) == transcript.last_seq, episode_id
    assert sum(chapter.span for chapter in result.chapters) == transcript.last_seq


def test_pairs_never_overlap(transcripts, generator):
    from app.pipeline import run

    for episode_id in EPISODES:
        result = run(transcripts[episode_id], generator)
        chapters = result.chapters
        for left, right in zip(chapters, chapters[1:]):
            assert left.end_seq < right.start_seq, episode_id
            assert left.start_seq < right.start_seq, episode_id


def test_talk_chapter_count_is_between_five_and_ten(transcripts, generator):
    from app.pipeline import run

    for episode_id in EPISODES:
        transcript = transcripts[episode_id]
        if transcript.kind != "talk":
            continue
        count = len(run(transcript, generator).chapters)
        assert 5 <= count <= 10, (episode_id, count)


def test_lecture_chapters_are_eight_to_twelve_minutes(transcripts, generator):
    from app.pipeline import run

    lecture_seen = 0
    for episode_id in EPISODES:
        transcript = transcripts[episode_id]
        if transcript.kind != "lecture":
            continue
        lecture_seen += 1
        result = run(transcript, generator)
        for chapter in result.chapters:
            minutes = chapter_ms(transcript, chapter) / 60000.0
            assert 8.0 <= minutes <= 12.0, (episode_id, chapter.title, minutes)
    assert lecture_seen >= 1, "the sample set must include a lecture episode"


def test_every_talk_chapter_is_five_to_twelve_minutes(transcripts, generator):
    from app.pipeline import run

    for episode_id in EPISODES:
        transcript = transcripts[episode_id]
        if transcript.kind != "talk":
            continue
        for chapter in run(transcript, generator).chapters:
            minutes = chapter_ms(transcript, chapter) / 60000.0
            assert 5.0 <= minutes <= 12.0, (episode_id, chapter.title, minutes)


def test_band_report_is_consistent_with_the_chapters(transcripts, generator):
    from app.pipeline import run

    for episode_id in EPISODES:
        result = run(transcripts[episode_id], generator)
        report = result.band
        assert report["band_ok"] is True, episode_id
        assert report["count_ok"] is True, episode_id
        assert report["count"] == len(result.chapters)
        assert len(report["minutes"]) == len(result.chapters)


def _synthetic(count=30, step_ms=30_000, kind="talk"):
    """A perfectly even transcript: ``count`` segments, ``step_ms`` apart."""
    segments = tuple(
        Segment(seq=index + 1, start_ms=index * step_ms, end_ms=(index + 1) * step_ms,
                speaker="主持", text="第 %d 段。" % (index + 1))
        for index in range(count)
    )
    return Transcript(id="synth", kind=kind, title="合成", speakers=("主持",),
                      total_ms=segments[-1].end_ms, segments=segments)


def test_band_repair_shifts_rather_than_merges():
    """A 30-second chapter beside a long neighbour moves the boundary only."""
    transcript = _synthetic()  # 15 minutes in 30-second segments
    head = Chapter(1, 10, "前半", "前半内容。", ("前半",))    # 5.0 min, at the floor
    sliver = Chapter(11, 11, "过渡", "过渡一句。", ("过渡",))  # 0.5 min, below it
    tail = Chapter(12, 30, "后半", "后半内容。", ("后半",))    # 9.5 min, has slack
    work, report = enforce_band(transcript, [head, sliver, tail], BANDS["talk"])
    assert len(work) == 3, "a shift must not change the chapter count"
    assert report["shifts"] >= 1
    assert report["folds"] == 0
    assert report["band_ok"] is True
    assert work[0].start_seq == 1 and work[-1].end_seq == 30
    # The sliver took 9 segments from the tail: 0.5 min + 4.5 min = exactly 5.0,
    # the shortest shift that clears the floor.
    assert [chapter.end_seq for chapter in work] == [10, 20, 30]


def test_band_repair_folds_when_no_boundary_can_move():
    """Two chapters, the first already at the floor: only a fold can help."""
    segments = tuple(
        Segment(seq=index + 1, start_ms=index * 30_000, end_ms=(index + 1) * 30_000,
                speaker="主持", text="第 %d 段。" % (index + 1))
        for index in range(14)
    )
    transcript = Transcript(id="seam", kind="talk", title="缝", speakers=("主持",),
                            total_ms=segments[-1].end_ms, segments=segments)
    left = Chapter(1, 10, "前半", "前半内容。", ("前半",))
    right = Chapter(11, 14, "后半", "后半内容。", ("后半",))
    work, report = enforce_band(transcript, [left, right], BANDS["talk"])
    assert len(work) == 1
    assert report["folds"] == 1
    assert report["band_ok"] is True
    assert work[0].start_seq == 1 and work[0].end_seq == 14


def test_unrepairable_span_is_reported_not_hidden(transcripts):
    """A chapter that no repair can fix is named, never quietly stretched."""
    transcript = transcripts["ep01"]
    alone = Chapter(1, 3, "开场", "开场白。", ("开场",))
    work, report = enforce_band(transcript, [alone], BANDS["talk"])
    assert len(work) == 1
    assert report["band_ok"] is False
    assert report["unfixed"], "an unrepairable span must be reported, not hidden"


def test_band_repair_is_idempotent(transcripts, generator):
    from app.pipeline import run

    transcript = transcripts["ep02"]
    once = run(transcript, generator).chapters
    twice, report = enforce_band(transcript, list(once))
    assert [chapter.to_dict() for chapter in twice] == [chapter.to_dict() for chapter in once]
    assert report["shifts"] == 0 and report["folds"] == 0


def test_coverage_report_counts_gaps_and_overlaps():
    chapters = [Chapter(1, 5, "a", "a。", ("a",)), Chapter(8, 10, "b", "b。", ("b",))]
    report = coverage_report(chapters, 10)
    assert report["gap_count"] == 2
    assert report["gaps"] == [6, 7]
    assert report["overlaps"] == 0

    overlapping = [Chapter(1, 6, "a", "a。", ("a",)), Chapter(5, 10, "b", "b。", ("b",))]
    report = coverage_report(overlapping, 10)
    assert report["overlaps"] == 2
    assert report["covered_all"] is True


def test_band_lookup_falls_back_to_the_talk_profile():
    assert band_for("lecture")["min_ms"] == 8 * 60_000
    assert band_for("talk")["max_chapters"] == 10
    assert band_for("webinar") is BANDS["talk"]


def test_span_ms_is_measured_from_the_segments(transcripts):
    transcript = transcripts["ep01"]
    assert span_ms(transcript, 1, transcript.last_seq) == chapter_ms(
        transcript, Chapter(1, transcript.last_seq, "全篇", "全篇。", ("全篇",))
    )