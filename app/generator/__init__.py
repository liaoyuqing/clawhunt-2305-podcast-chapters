"""Generator package: protocol plus the deterministic stub."""

from .base import ChapterGenerator, RecordingGenerator
from .stub import StubChapterGenerator

__all__ = ["ChapterGenerator", "RecordingGenerator", "StubChapterGenerator"]
