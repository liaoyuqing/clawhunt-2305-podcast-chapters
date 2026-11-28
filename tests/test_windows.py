"""Batch slicing: timestamps, overlap and total coverage."""

from __future__ import annotations

import pytest

from app.models import Batch, Segment, Transcript
from app.windows import (
    OVERLAP_MS,
    WINDOW_MS,
    WindowingError,
    overlap_stats,
    plan_windows,
)


def _mini(minutes: int, per_minute: int = 2) -> Transcript:
    """A synthetic transcript with ``per_minute`` segments per minute."""
    segments = []
    seq = 0
    step = 60_000 // per_minute
    for index in range(minutes * per_minute):
        seq += 1
        start = index * step
        segments.append(Segment(seq=seq, start_ms=start, end_ms=start + step,
                                speaker="嘉宾 测试", text="第%d段。" % seq))
    return Transcript(id="mini", kind="talk", title="合成稿", speakers=("嘉宾 测试",),
                      total_ms=minutes * 60_000, segments=tuple(segments))


def test_windows_cover_every_segment(transcripts):
    for episode in transcripts.values():
        batches = plan_windows(episode)
        seen = {seg.seq for batch in batches for seg in batch.segments}
        assert seen == {seg.seq for seg in episode.segments}


def test_windows_are_ordered_and_bounded(transcripts):
    for episode in transcripts.values():
        batches = plan_windows(episode)
        assert [b.index for b in batches] == list(range(len(batches)))
        for batch in batches:
            assert batch.start_ms <= batch.end_ms
            assert batch.end_ms - batch.start_ms <= WINDOW_MS


def test_consecutive_windows_overlap(transcripts):
    for episode in transcripts.values():
        batches = plan_windows(episode)
        stats = overlap_stats(batches)
        assert stats["batches"] == len(batches)
        if len(batches) > 1:
            assert stats["min_shared"] >= 1


def test_boundary_follows_timestamps_not_length():
    slow = _mini(45, per_minute=1)
    fast = _mini(45, per_minute=6)
    slow_batches = plan_windows(slow)
    fast_batches = plan_windows(fast)
    assert len(slow_batches) == len(fast_batches)
    for left, right in zip(slow_batches, fast_batches):
        assert left.start_ms == right.start_ms
        assert left.end_ms == right.end_ms


def test_invalid_parameters_raise():
    transcript = _mini(10)
    with pytest.raises(WindowingError):
        plan_windows(transcript, window_ms=0)
    with pytest.raises(WindowingError):
        plan_windows(transcript, window_ms=WINDOW_MS, overlap_ms=WINDOW_MS)
    empty = Transcript(id="x", kind="talk", title="空", speakers=(), total_ms=0, segments=())
    with pytest.raises(WindowingError):
        plan_windows(empty)


def test_single_batch_when_shorter_than_window():
    batches = plan_windows(_mini(8))
    assert len(batches) == 1
    assert batches[0].start_seq == 1
    assert overlap_stats(batches)["shared_segments"] == []
