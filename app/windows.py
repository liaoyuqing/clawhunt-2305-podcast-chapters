"""20-minute sliding-window batching, driven by transcript timestamps.

The batch boundary is decided by ``start_ms``/``end_ms``, never by character
count. That matters because Chinese speech runs at roughly 200 characters per
minute: a character budget would silently produce 40-minute batches for a
slow, pause-heavy interview and 8-minute batches for a fast lecture. Cuts are
made only between segments, so no sentence is ever split across two batches.

Consecutive windows overlap by ``overlap_ms`` so a chapter that straddles a
cut appears whole in both neighbours; :mod:`app.merge` then decides whether
the two copies are the same chapter and folds them.
"""

from __future__ import annotations

from .models import Batch, Segment, Transcript

WINDOW_MS = 20 * 60 * 1000
OVERLAP_MS = 2 * 60 * 1000


class WindowingError(ValueError):
    """Raised when a transcript cannot be sliced without losing a segment."""


def plan_windows(
    transcript: Transcript,
    window_ms: int = WINDOW_MS,
    overlap_ms: int = OVERLAP_MS,
) -> list:
    """Slice ``transcript`` into overlapping 20-minute batches.

    Every segment lands in at least one batch, batches are ordered, and each
    batch advances by at least one segment, so the loop always terminates.
    """
    if window_ms <= 0:
        raise WindowingError("window_ms must be positive")
    if not 0 <= overlap_ms < window_ms:
        raise WindowingError("overlap_ms must be in [0, window_ms)")
    segments = list(transcript.segments)
    if not segments:
        raise WindowingError("transcript has no segments")

    batches: list = []
    cursor = 0
    while cursor < len(segments):
        window_start = segments[cursor].start_ms
        window_end = window_start + window_ms
        stop = cursor + 1
        while stop < len(segments) and segments[stop].start_ms < window_end:
            stop += 1
        batches.append(
            Batch(
                index=len(batches),
                start_ms=window_start,
                end_ms=min(window_end, segments[stop - 1].end_ms),
                segments=tuple(segments[cursor:stop]),
            )
        )
        if stop >= len(segments):
            break
        # Advance to the first segment at or after the overlap start, but never
        # past ``stop - 1``: keeping one shared segment is what lets the merge
        # step recognise a chapter that straddles the cut.
        next_cursor = stop
        threshold = window_end - overlap_ms
        for probe in range(cursor + 1, stop):
            if segments[probe].start_ms >= threshold:
                next_cursor = min(probe, stop - 1) if stop - 1 > cursor else probe
                break
        cursor = next_cursor

    _assert_covered(transcript, batches)
    return batches


def _assert_covered(transcript: Transcript, batches: list) -> None:
    seen = set()
    for batch in batches:
        if not batch.segments:
            raise WindowingError("empty batch produced")
        for seg in batch.segments:
            seen.add(seg.seq)
    expected = {seg.seq for seg in transcript.segments}
    if seen != expected:
        missing = sorted(expected - seen)[:10]
        raise WindowingError("segments not covered by any batch: %s" % missing)


def overlap_stats(batches: list) -> dict:
    """Evidence counters for the check log: how much neighbours share."""
    shared = []
    for left, right in zip(batches, batches[1:]):
        left_seqs = {seg.seq for seg in left.segments}
        right_seqs = {seg.seq for seg in right.segments}
        shared.append(len(left_seqs & right_seqs))
    return {
        "batches": len(batches),
        "shared_segments": shared,
        "min_shared": min(shared) if shared else 0,
        "max_span_ms": max((b.end_ms - b.start_ms) for b in batches),
    }
