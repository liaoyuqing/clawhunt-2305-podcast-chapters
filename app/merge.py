"""Merge per-batch chapter drafts into one non-overlapping chapter list.

Overlapping windows mean a chapter that straddles a cut is generated twice,
once as the tail of batch *i* and once as the head of batch *i+1*. Only those
two seams are candidates: everything before the tail and everything after the
head is already committed, so a later batch can never retroactively rewrite an
earlier chapter.

At a seam the two drafts are folded into one chapter when

* they share at least one segment (the windows overlap),
* they carry the same ``topic_key``, and
* the union still fits inside the profile ceiling for the episode kind.

Otherwise the earlier chapter wins and the later draft is clipped to start
after it, or dropped when nothing of it would survive. That is what keeps a
chapter from silently growing to 19 minutes just because the seam fell in the
middle of a topic.

:func:`assert_coverage` then proves the result covers ``1..N`` exactly once.
"""

from __future__ import annotations

from .models import Chapter
from .render import render_span

TALK_CEILING_MS = 12 * 60_000
LECTURE_CEILING_MS = 12 * 60_000


class CoverageError(AssertionError):
    """Raised when merged chapters leave a gap, overlap, or miss a segment."""


def _duration_ms(transcript, start_seq: int, end_seq: int) -> int:
    first = transcript.segments[start_seq - 1]
    last = transcript.segments[end_seq - 1]
    return last.end_ms - first.start_ms


def _ceiling(kind: str) -> int:
    return LECTURE_CEILING_MS if kind == "lecture" else TALK_CEILING_MS


def _same_chapter(left: Chapter, right: Chapter) -> bool:
    """True when the two drafts describe one chapter, not two neighbours."""
    if right.start_seq > left.end_seq:
        return False
    if left.topic_key and right.topic_key and left.topic_key != right.topic_key:
        return False
    return True


def _absorb(left: Chapter, right: Chapter) -> Chapter:
    """Fold two drafts of one chapter, keeping the wider span and richer text."""
    keywords: list = []
    for word in list(left.keywords) + list(right.keywords):
        if word not in keywords:
            keywords.append(word)
    return Chapter(
        start_seq=min(left.start_seq, right.start_seq),
        end_seq=max(left.end_seq, right.end_seq),
        title=left.title if len(left.title) >= len(right.title) else right.title,
        summary=left.summary if len(left.summary) >= len(right.summary) else right.summary,
        keywords=tuple(keywords[:3]),
        topic_key=left.topic_key or right.topic_key,
        review_state=left.review_state,
    )


def _rerender(transcript, chapter: Chapter, start_seq: int, end_seq: int) -> Chapter:
    """Re-derive ``chapter``'s text for a new span.

    The surface has to be rebuilt rather than carried over: a summary quoting
    a segment the chapter no longer covers would fail the grounding check, and
    that failure would be a real one, not a false alarm.
    """
    rebuilt = render_span(transcript, start_seq, end_seq)
    return Chapter(
        start_seq=rebuilt.start_seq,
        end_seq=rebuilt.end_seq,
        title=rebuilt.title,
        summary=rebuilt.summary,
        keywords=rebuilt.keywords,
        topic_key=rebuilt.topic_key,
        review_state=chapter.review_state,
    )


def merge_chapters(chapters, transcript, ceiling_ms: int | None = None) -> list:
    """Fold seam duplicates and return a dense, gap-free chapter list."""
    limit = ceiling_ms if ceiling_ms is not None else _ceiling(transcript.kind)
    ordered = sorted(
        (chapter for chapter in chapters if chapter.end_seq >= chapter.start_seq),
        key=lambda chapter: (chapter.start_seq, -chapter.end_seq),
    )
    merged: list = []
    for chapter in ordered:
        if not merged:
            merged.append(chapter)
            continue
        tail = merged[-1]
        if chapter.start_seq > tail.end_seq:
            merged.append(chapter)
            continue
        union_ms = _duration_ms(transcript, min(tail.start_seq, chapter.start_seq),
                                max(tail.end_seq, chapter.end_seq))
        if _same_chapter(tail, chapter) and union_ms <= limit:
            merged[-1] = _absorb(tail, chapter)
            continue
        if chapter.end_seq > tail.end_seq:
            merged.append(_rerender(transcript, chapter, tail.end_seq + 1, chapter.end_seq))
    return _extend_to_bounds(transcript, merged)


def _extend_to_bounds(transcript, chapters: list) -> list:
    """Stretch the first and last chapters so the list spans 1..total_segments."""
    if not chapters:
        return chapters
    head = chapters[0]
    if head.start_seq > 1:
        chapters[0] = _rerender(transcript, head, 1, head.end_seq)
    tail = chapters[-1]
    if tail.end_seq < transcript.last_seq:
        chapters[-1] = _rerender(transcript, tail, tail.start_seq, transcript.last_seq)
    return chapters


def coverage_report(chapters, total_segments: int) -> dict:
    """Numbers copied verbatim into ``docs/checks/ac2-coverage.log``."""
    covered: list = []
    for chapter in chapters:
        covered.extend(range(chapter.start_seq, chapter.end_seq + 1))
    covered_set = set(covered)
    expected = set(range(1, total_segments + 1))
    return {
        "count": len(chapters),
        "total_segments": total_segments,
        "spans": [chapter.span for chapter in chapters],
        "sum_spans": sum(chapter.span for chapter in chapters),
        "covered_all": covered_set == expected,
        "gap_count": len(expected - covered_set),
        "gaps": sorted(expected - covered_set)[:10],
        "overlaps": len(covered) - len(covered_set),
    }


def assert_coverage(chapters, total_segments: int) -> None:
    """Assertions from acceptance criterion 2, run after every merge."""
    if not chapters:
        raise CoverageError("no chapters produced")
    report = coverage_report(chapters, total_segments)
    if report["overlaps"]:
        raise CoverageError("chapters overlap by %d segments" % report["overlaps"])
    if report["gap_count"]:
        raise CoverageError("chapters leave %d segments uncovered: %s"
                            % (report["gap_count"], report["gaps"]))
    if report["sum_spans"] != total_segments:
        raise CoverageError("span sum %d != %d segments"
                            % (report["sum_spans"], total_segments))
