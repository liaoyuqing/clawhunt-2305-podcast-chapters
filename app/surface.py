"""Reconcile a generated surface with the chapter text it is supposed to describe.

A model-authored title is an opinion until it is checked. Before the grounding
assertion runs, every chapter title and summary are pulled back to something
the transcript actually says, using the helper in app/render.py. The repair is
ordered from least to most destructive and the report records which rung each
chapter landed on, so a run that needed a lot of repair is visible rather than
looking identical to a clean one:

1. as_is    - the surface already occurs verbatim, nothing touched.
2. trimmed  - a prefix of the text occurs verbatim; the rest was dropped.
3. replaced - nothing of the generated surface survived, so the text is
   re-derived from the chapter segments themselves.

The repair deliberately does not invent anything: it can only remove or
re-quote. A chapter whose claim was wrong stays wrong in substance and is
still caught by the grounding check - what this stage guarantees is that the
quote is real, not that the model was right.
"""

from __future__ import annotations

from .render import build_vocab, groundable, render_from_source

LEVELS = ("as_is", "trimmed", "replaced")


def _rebuild(chapter, title, summary):
    return type(chapter)(
        start_seq=chapter.start_seq,
        end_seq=chapter.end_seq,
        title=title,
        summary=summary,
        keywords=chapter.keywords,
        topic_key=chapter.topic_key,
        review_state=chapter.review_state,
    )


def reconcile(transcript, chapters):
    """Return (chapters, report) with every surface pulled back to the text."""
    vocab = build_vocab(transcript)
    counts = dict.fromkeys(LEVELS, 0)
    out = []
    details = []
    for chapter in chapters:
        source = transcript.text_for(chapter.start_seq, chapter.end_seq)
        title = groundable(chapter.title, source, limit=20)
        summary = groundable(chapter.summary, source, limit=60)
        if title == chapter.title and summary == chapter.summary:
            level = "as_is"
        elif title and summary:
            level = "trimmed"
        else:
            level = "replaced"
            segments = [seg for seg in transcript.segments
                        if chapter.start_seq <= seg.seq <= chapter.end_seq]
            form = render_from_source(segments, source, vocab)
            title = title or form["title"]
            summary = summary or form["summary"]
        counts[level] += 1
        if level != "as_is":
            details.append({"chapter": [chapter.start_seq, chapter.end_seq],
                            "level": level, "title": title})
        out.append(_rebuild(chapter, title, summary))
    return out, {"levels": counts, "repaired": len(details), "details": details}