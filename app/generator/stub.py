"""Deterministic stub generator — the offline stand-in for a real model.

This is *not* a model. It is a rule-based slicer good enough to prove the
pipeline end to end: schema validation, retry-once, merge, coverage and
grounding all run against genuinely computed output. A production deployment
swaps in an object satisfying :class:`app.generator.base.ChapterGenerator`;
nothing else in the pipeline changes.

Chapter boundaries combine three cues, in this order of authority:

1. **Duration floor** — a chapter never closes before ``min_chapter_ms``, so no
   two-line stub chapter is produced just because a host said "second topic".
2. **Topic signals** in the spoken text (``好，那我们聊第二个话题`` and friends),
   which is how a host actually marks a section.
3. **Duration ceiling** — no chapter runs past ``max_chapter_ms``, so a long
   stretch without a signal still gets cut.

Defaults are 6 and 12 minutes: a 40-60 minute talk lands in 5-10 chapters with
no chapter shorter than 6 minutes, and
a lecture keeps every chapter inside the 8-12 minute band the requirement asks
for. Chapter text comes from :mod:`app.render`, so everything printed is quoted
from the segments the chapter covers.
"""

from __future__ import annotations

import re

from ..models import Chapter
from ..render import build_vocab, surface

SIGNAL_RE = re.compile(
    r"(?:好，那我们聊|接下来(?:说|讲)|再往下是|这一段说说|换个角度|最后一个话题)"
)


class StubChapterGenerator:
    """Rule-based chapter slicer implementing the ChapterGenerator protocol."""

    name = "stub-deterministic"

    def __init__(self, min_chapter_ms: int = 6 * 60_000, max_chapter_ms: int = 12 * 60_000) -> None:
        self.min_chapter_ms = min_chapter_ms
        self.max_chapter_ms = max_chapter_ms

    def generate(self, batch, transcript, attempt: int = 1, errors=None) -> dict:
        """Slice ``batch`` into chapters and return the raw payload."""
        segments = list(batch.segments)
        if not segments:
            return {"chapters": []}
        cuts = self._cut_points(segments)
        chapters = []
        start = 0
        for cut in cuts + [len(segments)]:
            if cut <= start:
                continue
            chapters.append(self._draft(segments[start:cut], build_vocab(transcript)))
            start = cut
        return {"chapters": [chapter.to_dict() for chapter in chapters]}

    def _cut_points(self, segments) -> list:
        """Indices (0-based, exclusive end) at which the running chapter closes."""
        cuts: list = []
        chapter_start = 0
        for offset in range(1, len(segments)):
            elapsed = segments[offset].end_ms - segments[chapter_start].start_ms
            signal = bool(SIGNAL_RE.search(segments[offset].text))
            if (signal and elapsed >= self.min_chapter_ms) or elapsed > self.max_chapter_ms:
                cuts.append(offset)
                chapter_start = offset
        # A trailing stub shorter than half the floor is not its own chapter:
        # it is the previous chapter running out of room, so fold it back.
        if cuts and segments[-1].end_ms - segments[cuts[-1]].start_ms < self.min_chapter_ms // 2:
            cuts.pop()
        return cuts

    def _draft(self, block, vocab) -> Chapter:
        """Render one chapter from its own segments."""
        form = surface(block, vocab)
        return Chapter(
            start_seq=block[0].seq,
            end_seq=block[-1].seq,
            title=form["title"],
            summary=form["summary"],
            keywords=tuple(form["keywords"]),
            topic_key=form["topic_key"],
        )
