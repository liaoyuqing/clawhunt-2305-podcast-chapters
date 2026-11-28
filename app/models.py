"""Data model for transcripts, batches and generated chapters."""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Segment:
    """One redacted transcript segment with a global sequence number."""

    seq: int
    start_ms: int
    end_ms: int
    speaker: str
    text: str


@dataclass(frozen=True)
class Transcript:
    """A whole episode: metadata plus segments whose seq runs 1..N with no gaps."""

    id: str
    kind: str
    title: str
    speakers: tuple
    total_ms: int
    segments: tuple

    @property
    def last_seq(self) -> int:
        return self.segments[-1].seq if self.segments else 0

    def text_for(self, start_seq: int, end_seq: int) -> str:
        """Concatenated text of the segments inside [start_seq, end_seq]."""
        return "".join(
            seg.text for seg in self.segments if start_seq <= seg.seq <= end_seq
        )


@dataclass(frozen=True)
class Batch:
    """One 20-minute sliding-window slice handed to the generator."""

    index: int
    start_ms: int
    end_ms: int
    segments: tuple

    @property
    def start_seq(self) -> int:
        return self.segments[0].seq

    @property
    def end_seq(self) -> int:
        return self.segments[-1].seq


@dataclass(frozen=True)
class Chapter:
    """A generated chapter. Only the first five fields reach the public output."""

    start_seq: int
    end_seq: int
    title: str
    summary: str
    keywords: tuple
    topic_key: str = ""
    review_state: str = "L1_DRAFT"

    @property
    def span(self) -> int:
        return self.end_seq - self.start_seq + 1

    def to_dict(self) -> dict:
        """Public shape: exactly the five fields the JSON Schema allows."""
        return {
            "start_seq": self.start_seq,
            "end_seq": self.end_seq,
            "title": self.title,
            "summary": self.summary,
            "keywords": list(self.keywords),
        }


@dataclass(frozen=True)
class ChapterDraft:
    """What a generator returns before merging: same fields plus an internal hint."""

    start_seq: int
    end_seq: int
    title: str
    summary: str
    keywords: tuple
    topic_key: str = ""

    def to_dict(self) -> dict:
        """Payload shape handed to the schema validator."""
        return {
            "start_seq": self.start_seq,
            "end_seq": self.end_seq,
            "title": self.title,
            "summary": self.summary,
            "keywords": list(self.keywords),
        }

    def to_chapter(self, review_state: str = "L1_DRAFT") -> Chapter:
        return Chapter(
            start_seq=self.start_seq,
            end_seq=self.end_seq,
            title=self.title,
            summary=self.summary,
            keywords=tuple(self.keywords),
            topic_key=self.topic_key,
            review_state=review_state,
        )


@dataclass(frozen=True)
class PipelineResult:
    """Everything one episode produced, including the evidence counters."""

    episode_id: str
    kind: str
    chapters: tuple
    batches: int
    attempts: int
    needs_human: bool
    redact_counts: dict
    redact_chars_before: int
    redact_chars_after: int
    coverage: dict = field(default_factory=dict)
    grounding: dict = field(default_factory=dict)
    band: dict = field(default_factory=dict)
    surface: dict = field(default_factory=dict)

    def to_output(self) -> dict:
        return {"chapters": [chapter.to_dict() for chapter in self.chapters]}


def load_transcript(raw: dict) -> Transcript:
    """Build a :class:`Transcript` from the on-disk JSON document."""
    segments = tuple(
        Segment(
            seq=int(item["seq"]),
            start_ms=int(item["start_ms"]),
            end_ms=int(item["end_ms"]),
            speaker=str(item["speaker"]),
            text=str(item["text"]),
        )
        for item in raw["segments"]
    )
    segments = tuple(sorted(segments, key=lambda seg: seg.seq))
    if [seg.seq for seg in segments] != list(range(1, len(segments) + 1)):
        raise ValueError("transcript segments must be numbered 1..N without gaps")
    return Transcript(
        id=str(raw["id"]),
        kind=str(raw["kind"]),
        title=str(raw["title"]),
        speakers=tuple(raw.get("speakers", ())),
        total_ms=int(raw.get("total_ms", segments[-1].end_ms if segments else 0)),
        segments=segments,
    )
