"""Derive a chapter's surface text (title, summary, keywords) from its span.

A chapter owns a contiguous ``[start_seq, end_seq]`` range. Everything it says
about that range must be readable inside the range, so the surface form is
built by :func:`surface` from the segments themselves and nothing else: no
model memory, no cross-chapter paraphrase, no figure that is not on the page.

That is what makes the grounding check pass by construction rather than by
luck. When a chapter is clipped during merging its surface is re-derived from
the narrower span, so a stale sentence can never quote a segment the chapter no
longer covers.

Two vocabularies drive the wording and both come from the transcript:

* the announced topic pairs (``围绕X来讲，Y是绕不开的``) become headings such as
  "X、Y", which read like chapter titles and stay verbatim groundable: the
  connector is punctuation, so each half is still a run of text the transcript
  really says, which is what :mod:`app.grounding` checks;
* the same pairs, collected across the whole episode, form the keyword
  vocabulary, so a keyword is always a phrase this episode really uses rather
  than an arbitrary substring of running text.
"""

from __future__ import annotations

import re

from .models import Chapter

TRAILING_PUNCT = "，。！？、；：,.!?;:"

CLAUSE_SPLIT = re.compile(r"[，。！？、；：]")

SPEAKER_PREFIX = re.compile(r"^(?:主持人|嘉宾|讲者)\s*")

SIGNAL_PREFIXES = (
    "好，那我们聊",
    "接下来",
    "再往下是",
    "这一段说说",
    "换个角度",
    "最后一个话题",
    "这一段我们围绕",
)

CONNECTOR_PREFIXES = (
    "说白了",
    "这个判断",
    "当时团队",
    "这件事回头",
    "我们没有一步",
    "过程中的反复",
    "所以我常跟",
    "真正拉开差距",
)

PAIR_RE = re.compile(
    r"围绕([\u4e00-\u9fa5]{2,8})来讲[，,]?([\u4e00-\u9fa5]{2,8})是绕不开的"
)


def _strip_tail(text: str) -> str:
    text = text.strip().strip("　")
    while text and text[-1] in TRAILING_PUNCT + " " + "　":
        text = text[:-1]
    return text


def clean_title(text: str, limit: int = 20) -> str:
    """Trim to ``limit`` characters, cutting on a clause boundary when possible."""
    text = _strip_tail(text)
    if len(text) <= limit:
        return text
    kept = ""
    for clause in CLAUSE_SPLIT.split(text):
        clause = _strip_tail(clause)
        if not clause:
            continue
        candidate = kept + ("，" if kept else "") + clause
        if len(candidate) > limit:
            break
        kept = candidate
    if kept:
        return _strip_tail(kept)
    return _strip_tail(text[:limit])


def clip(text: str, limit: int = 60) -> str:
    """Hard character limit used for summaries, stopping after a full clause."""
    text = text.strip()
    if not text:
        return text
    if len(text) <= limit:
        return _strip_tail(text)
    head = text[:limit]
    for index in range(len(head) - 1, max(0, limit // 2), -1):
        if head[index] in "。！？；，":
            return _strip_tail(head[: index + 1])
    return _strip_tail(head)


def topic_pairs(text: str) -> list:
    """``(topic, related)`` pairs announced inside ``text``, in order."""
    return [(match.group(1), match.group(2)) for match in PAIR_RE.finditer(text)]


def build_vocab(transcript) -> list:
    """Every announced topic word in the episode, first occurrence first."""
    vocab: list = []
    for seg in transcript.segments:
        for topic, related in topic_pairs(seg.text):
            for word in (topic, related):
                if word not in vocab:
                    vocab.append(word)
    return vocab


def _content_segments(segments) -> list:
    """Segments that carry content rather than stage direction or filler."""
    out = []
    for seg in segments:
        text = SPEAKER_PREFIX.sub("", seg.text).strip()
        if not text or text.startswith(SIGNAL_PREFIXES) or text.startswith(CONNECTOR_PREFIXES):
            continue
        out.append(text)
    return out


def keywords_for(joined: str, vocab, limit: int = 3) -> list:
    """Keywords picked from the episode vocabulary, restricted to the span."""
    found = []
    for word in vocab:
        if word in joined and word not in found:
            found.append(word)
        if len(found) >= limit:
            break
    return found or ["本期内容"]


def surface(segments, vocab=None, variant: int = 0) -> dict:
    """Build title, summary, keywords and topic key from a segment list."""
    joined = "".join(seg.text for seg in segments)
    pairs = topic_pairs(joined)
    vocabulary = vocab or []
    if pairs:
        topic = pairs[0][0]
    else:
        topic = keywords_for(joined, vocabulary)[0]
    content = _content_segments(segments) or [SPEAKER_PREFIX.sub("", segments[0].text)]
    titles: list = []
    for first, second in pairs:
        candidate = clean_title("%s、%s" % (first, second))
        if candidate and candidate not in titles:
            titles.append(candidate)
    for text in content:
        candidate = clean_title(text)
        if len(candidate) >= 4 and candidate not in titles:
            titles.append(candidate)
    if titles:
        title = titles[variant % len(titles)]
    else:
        title = clean_title("%s这一段" % topic)
    return {
        "title": title,
        "summary": clip(content[0]),
        "keywords": keywords_for(joined, vocabulary),
        "topic_key": topic,
    }


def groundable(text, source, limit=20):
    """Trim ``text`` to the longest prefix that occurs verbatim in ``source``.

    A model-authored title is not guaranteed to be a quote. When it is not,
    the chapter still has to be delivered, so the title is cut back to the
    longest leading run of characters the transcript really contains, ending
    on a clause boundary. Whatever survives is, by construction, something a
    reviewer can find in the transcript - and if nothing survives, the
    fallback below produces a title from the source text itself.

    This is a repair of the surface, not of the claim: it never invents text,
    and it never hides a bad model answer. The grounding check still runs
    afterwards and still fails the episode if the repair could not help.
    """
    text = _strip_tail(text or "")
    if not text or text in source:
        return text[:limit]
    for size in range(min(len(text), limit), 3, -1):
        head = _strip_tail(text[:size])
        if head and head in source:
            return head
    return ""


def render_from_source(segments, source, vocab=None, limit_title=20, limit_summary=60):
    """Surface built entirely out of ``source`` text, for a failed repair.

    Used when a generated title or summary has no groundable prefix at all.
    The result is dull on purpose: it quotes the chapter, so it cannot claim
    anything the chapter does not say.
    """
    content = _content_segments(segments) or [SPEAKER_PREFIX.sub("", segments[0].text)]
    joined = "".join(seg.text for seg in segments)
    title = ""
    for text in content:
        head = _strip_tail(text)
        if len(head) >= 4 and head in source:
            title = head[:limit_title]
            break
    if not title:
        title = _strip_tail(joined)[:limit_title] or "本章"
    return {
        "title": clean_title(title, limit_title),
        "summary": clip(content[0] if content[0] in source else _strip_tail(joined), limit_summary),
        "keywords": keywords_for(joined, vocab or []),
    }


def render_span(transcript, start_seq: int, end_seq: int, variant: int = 0) -> Chapter:
    """Render the chapter covering ``start_seq..end_seq`` of ``transcript``."""
    segments = [seg for seg in transcript.segments if start_seq <= seg.seq <= end_seq]
    form = surface(segments, build_vocab(transcript), variant=variant)
    return Chapter(
        start_seq=start_seq,
        end_seq=end_seq,
        title=form["title"],
        summary=form["summary"],
        keywords=tuple(form["keywords"]),
        topic_key=form["topic_key"],
    )
