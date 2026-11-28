"""Generator protocol: the one seam where a real model plugs in.

Nothing else in the pipeline knows how chapters are produced. A production
deployment implements :class:`ChapterGenerator` against its own model endpoint
and passes that object to :func:`app.pipeline.run`; the deterministic stub in
``app/generator/stub.py`` implements the same protocol so the whole pipeline,
including schema validation, retries, coverage assertions and grounding, can be
exercised offline with no network access and no credentials.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ChapterGenerator(Protocol):
    """Turn one redacted batch into a ``{"chapters": [...]}`` payload.

    Implementations must return the raw payload without pre-validating it;
    schema validation and the single retry belong to :mod:`app.validate`, so
    that every backend gets identical failure semantics.
    """

    name: str

    def generate(self, batch, transcript, attempt: int = 1, errors=None) -> dict:
        """Return a chapter payload for ``batch``.

        ``attempt`` is 1 on the first call and 2 on the single retry; ``errors``
        carries the previous attempt's schema violations so a real backend can
        feed them back into its repair prompt.
        """
        ...


class RecordingGenerator:
    """Test double: wraps any generator and records every call it receives."""

    name = "recording"

    def __init__(self, inner: ChapterGenerator) -> None:
        self.inner = inner
        self.calls: list = []

    def generate(self, batch, transcript, attempt: int = 1, errors=None) -> dict:
        self.calls.append({"batch": batch.index, "attempt": attempt, "errors": list(errors or [])})
        return self.inner.generate(batch, transcript, attempt=attempt, errors=errors)
