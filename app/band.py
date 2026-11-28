"""Final band pass: every chapter lands inside its duration band.

Seam merging in :mod:`app.merge` decides where chapters split; this module
decides whether the split is presentable. Two leftovers survive a merge: a
chapter that falls below the duration floor (typically what is left of a
20-minute batch after the seam clip), and a transcript whose tail does not
divide evenly. Both are repaired here, in this order of preference:

1. **Shift the boundary.** Move whole segments from the longer neighbour to
   the shorter one, as long as both stay inside the band. Nothing is merged
   and nothing is dropped, so the chapter count is preserved.
2. **Fold.** Only when a shift cannot help (the neighbour has no slack) and
   the union still fits under the ceiling.

Whatever survives both repairs is reported in ``unfixed`` rather than being
stretched into compliance: a chapter that quietly grew to make an assertion
pass would be a worse outcome than the assertion failing.
"""

from __future__ import annotations

from .render import render_span

BANDS = {
    "talk": {"min_ms": 5 * 60_000, "max_ms": 12 * 60_000, "min_chapters": 5, "max_chapters": 10},
    "lecture": {"min_ms": 8 * 60_000, "max_ms": 12 * 60_000, "min_chapters": 4, "max_chapters": 9},
}
DEFAULT_BAND = BANDS["talk"]


def band_for(kind):
    """Duration band for one episode kind."""
    return BANDS.get(kind, DEFAULT_BAND)


def span_ms(transcript, start_seq, end_seq):
    first = transcript.segments[start_seq - 1]
    last = transcript.segments[end_seq - 1]
    return last.end_ms - first.start_ms


def chapter_ms(transcript, chapter):
    return span_ms(transcript, chapter.start_seq, chapter.end_seq)


def _rebuild(transcript, chapter, start_seq, end_seq):
    """Re-derive the surface text for a new span, keeping the review state."""
    form = render_span(transcript, start_seq, end_seq)
    return type(chapter)(
        start_seq=form.start_seq,
        end_seq=form.end_seq,
        title=form.title,
        summary=form.summary,
        keywords=form.keywords,
        topic_key=form.topic_key,
        review_state=chapter.review_state,
    )


def _shift(transcript, chapters, index, floor, ceiling):
    """Move segments across the boundary next to ``chapters[index]``.

    ``index`` is the short chapter. Taking from the previous neighbour moves
    the boundary right; taking from the next neighbour moves it left. The
    first option that leaves both sides inside the band wins.
    """
    short = chapters[index]
    short_ms = chapter_ms(transcript, short)
    for side in (-1, 1):
        other_index = index + side
        if not 0 <= other_index < len(chapters):
            continue
        other = chapters[other_index]
        other_ms = chapter_ms(transcript, other)
        if other_ms <= floor:
            continue
        limit = min(floor - short_ms, other_ms - floor)
        if limit <= 0:
            continue
        step = 1
        best = None
        while step <= limit and step < other.span:
            if side == -1:
                left_end = other.end_seq - step
                right_start = left_end + 1
                candidate = (
                    _rebuild(transcript, other, other.start_seq, left_end),
                    _rebuild(transcript, short, right_start, short.end_seq),
                )
            else:
                left_end = short.end_seq + step
                right_start = left_end + 1
                candidate = (
                    _rebuild(transcript, short, short.start_seq, left_end),
                    _rebuild(transcript, other, right_start, other.end_seq),
                )
            spans = [chapter_ms(transcript, item) for item in candidate]
            if all(floor <= value <= ceiling for value in spans):
                best = candidate
                break
            step += 1
        if best is None:
            continue
        low = min(index, other_index)
        chapters[low], chapters[low + 1] = best if side == -1 else (best[0], best[1])
        return True
    return False


def _fold(transcript, chapters, index, ceiling):
    """Join the short chapter with its shorter neighbour when the union fits."""
    options = []
    for neighbour in (index - 1, index + 1):
        if not 0 <= neighbour < len(chapters):
            continue
        start = min(chapters[neighbour].start_seq, chapters[index].start_seq)
        end = max(chapters[neighbour].end_seq, chapters[index].end_seq)
        options.append((span_ms(transcript, start, end), neighbour))
    if not options:
        return False
    span, neighbour = min(options)
    if span > ceiling:
        return False
    low = min(index, neighbour)
    left, right = chapters[low], chapters[low + 1]
    chapters[low] = _rebuild(transcript, left, left.start_seq, right.end_seq)
    del chapters[low + 1]
    return True


def enforce_band(transcript, chapters, band=None):
    """Repair the chapter list until every chapter fits its duration band.

    Returns ``(chapters, report)``. The report carries the numbers printed in
    ``docs/checks/ac2-coverage.log``.
    """
    profile = band or band_for(transcript.kind)
    floor = profile["min_ms"]
    ceiling = profile["max_ms"]
    work = list(chapters)
    shifts = 0
    folds = 0
    unfixed = []
    for _ in range(len(work) * 4):
        short = [(chapter_ms(transcript, chapter), index) for index, chapter in enumerate(work)]
        short = [(ms, index) for ms, index in short if ms < floor]
        if not short:
            break
        _, index = min(short)
        if _shift(transcript, work, index, floor, ceiling):
            shifts += 1
            continue
        if len(work) > 1 and _fold(transcript, work, index, ceiling):
            folds += 1
            continue
        unfixed.append(index)
        break
    durations = [chapter_ms(transcript, chapter) for chapter in work]
    report = {
        "count": len(work),
        "durations_ms": durations,
        "minutes": [round(value / 60000.0, 1) for value in durations],
        "shifts": shifts,
        "folds": folds,
        "unfixed": unfixed,
        "floor_min": round(floor / 60000.0, 1),
        "ceiling_min": round(ceiling / 60000.0, 1),
        "count_min": profile["min_chapters"],
        "count_max": profile["max_chapters"],
        "count_ok": profile["min_chapters"] <= len(work) <= profile["max_chapters"],
        "band_ok": all(floor <= value <= ceiling for value in durations),
    }
    return work, report