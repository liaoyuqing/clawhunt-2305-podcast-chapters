"""Unified redaction entry for transcripts.

Every transcript passes through :func:`redact_text` before a single character is
handed to a generator. The patterns cover the three shapes that appear in the
fictional fixtures: mainland mobile numbers, e-mail addresses and 18-character
identity-document numbers. Matches are replaced with a bracketed marker so the
downstream prompt never carries the original value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

PHONE_MARK = "[手机号]"
EMAIL_MARK = "[邮箱]"
ID_MARK = "[证件号]"

_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ID_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")

RULES = (
    ("email", _EMAIL_RE, EMAIL_MARK),
    ("id_card", _ID_RE, ID_MARK),
    ("phone", _PHONE_RE, PHONE_MARK),
)


@dataclass(frozen=True)
class RedactReport:
    """Per-rule hit counts plus the character delta caused by redaction."""

    counts: dict
    chars_before: int
    chars_after: int

    @property
    def hits(self) -> int:
        return sum(self.counts.values())


def redact_text(text: str) -> tuple[str, dict]:
    """Return the redacted text and a per-rule hit counter."""
    counts = {}
    out = text
    for name, pattern, mark in RULES:
        out, n = pattern.subn(mark, out)
        counts[name] = n
    return out, counts


def redact_transcript(transcript):
    """Redact every segment of a transcript and return a new transcript."""
    counts = {}
    chars_before = 0
    chars_after = 0
    segments = []
    for seg in transcript.segments:
        cleaned, hits = redact_text(seg.text)
        for key, value in hits.items():
            counts[key] = counts.get(key, 0) + value
        chars_before += len(seg.text)
        chars_after += len(cleaned)
        segments.append(replace(seg, text=cleaned))
    report = RedactReport(counts=counts, chars_before=chars_before, chars_after=chars_after)
    return replace(transcript, segments=tuple(segments)), report
