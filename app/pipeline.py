"""Pipeline: redact, slice, generate, merge, validate, ground, enqueue.

Order matters and is fixed here so no caller can skip a stage:

1. ``redact_transcript`` - the unified redaction entry; nothing downstream
   ever sees the original values.
2. ``plan_windows`` - 20-minute batches cut on timestamps.
3. ``validate_with_retry`` per batch - one retry, then ``ChaptersStepFailed``.
4. ``merge_chapters`` - fold boundary duplicates and prove coverage.
5. ``enforce_band`` - shift or fold until every chapter fits its duration band.
6. ``reconcile`` - pull each title and summary back to text the chapter owns.
7. ``check_grounding`` - every number, entity and quoted run must trace back.
8. ``queue.push`` - the only exit, always as ``L1_DRAFT``.
"""

from __future__ import annotations

from .band import enforce_band
from .grounding import check_grounding
from .surface import reconcile
from .merge import assert_coverage, coverage_report, merge_chapters
from .models import Chapter, PipelineResult
from .queue import ReviewQueue
from .redact import redact_transcript
from .render import render_span
from .validate import ChaptersStepFailed, chapter_rules, validate_payload, validate_with_retry
from .windows import plan_windows


class PipelineError(RuntimeError):
    """Raised when a post-merge assertion fails for one episode."""


def run(
    transcript,
    generator,
    schema: dict | None = None,
    queue: ReviewQueue | None = None,
    window_ms: int | None = None,
) -> PipelineResult:
    """Run the whole chapter pipeline for one episode."""
    redacted, redact_report = redact_transcript(transcript)
    batches = plan_windows(redacted) if window_ms is None else plan_windows(redacted, window_ms=window_ms)

    drafts: list = []
    attempts_used = 0
    needs_human = False
    for batch in batches:
        def _call(attempt: int, errors):
            return generator.generate(batch, redacted, attempt=attempt, errors=errors)

        try:
            outcome = validate_with_retry(_call, schema)
        except ChaptersStepFailed as exc:
            needs_human = True
            attempts_used += exc.attempts
            result = PipelineResult(
                episode_id=redacted.id,
                kind=redacted.kind,
                chapters=(),
                batches=len(batches),
                attempts=attempts_used,
                needs_human=True,
                redact_counts=redact_report.counts,
                redact_chars_before=redact_report.chars_before,
                redact_chars_after=redact_report.chars_after,
                coverage={"failed_batch": batch.index, "errors": exc.errors},
            )
            if queue is not None:
                queue.push(redacted.id, (), needs_human=True)
            return result
        attempts_used += outcome["attempts"]
        drafts.extend(_to_chapters(outcome["payload"]))

    merged = merge_chapters(drafts, redacted)
    merged, band_report = enforce_band(redacted, merged)
    merged, surface_report = reconcile(redacted, merged)
    merged = _distinct_titles(redacted, merged)
    violations = []
    for chapter in merged:
        violations.extend(chapter_rules(chapter.to_dict()))
        violations.extend(validate_payload({"chapters": [chapter.to_dict()]}, _permissive(schema)))
    if violations:
        raise PipelineError("merged chapters failed rules: %s" % violations[:3])

    grounding = check_grounding(merged, redacted)
    coverage = coverage_report(merged, redacted.last_seq)

    result = PipelineResult(
        episode_id=redacted.id,
        kind=redacted.kind,
        chapters=tuple(merged),
        batches=len(batches),
        attempts=attempts_used,
        needs_human=needs_human,
        redact_counts=redact_report.counts,
        redact_chars_before=redact_report.chars_before,
        redact_chars_after=redact_report.chars_after,
        coverage=coverage,
        grounding=grounding,
        band=band_report,
        surface=surface_report,
    )
    if queue is not None:
        queue.push(redacted.id, merged, needs_human=needs_human)
    return result


def _distinct_titles(transcript, chapters) -> list:
    """Re-render chapters whose title duplicates an earlier one.

    Two chapters opening on the same sentence would give the reviewer two
    indistinguishable rows. The later chapter is re-rendered with the next
    candidate sentence from its own span, so the title still quotes text the
    chapter covers.
    """
    seen: dict = {}
    out = []
    for chapter in chapters:
        variant = 0
        while chapter.title in seen and variant < 4:
            variant += 1
            chapter = render_span(transcript, chapter.start_seq, chapter.end_seq, variant=variant)
        seen[chapter.title] = True
        out.append(chapter)
    return out

def _to_chapters(payload: dict) -> list:
    out = []
    for item in payload.get("chapters", []):
        out.append(
            Chapter(
                start_seq=int(item["start_seq"]),
                end_seq=int(item["end_seq"]),
                title=str(item["title"]),
                summary=str(item["summary"]),
                keywords=tuple(item.get("keywords", ())),
                topic_key=str(item.get("topic_key", "")),
            )
        )
    return out


def _permissive(schema: dict | None) -> dict:
    """Schema used for the post-merge re-check of one chapter at a time."""
    if schema is None:
        from .validate import load_schema

        schema = load_schema()
    import copy

    clone = copy.deepcopy(schema)
    clone["properties"]["chapters"]["minItems"] = 1
    clone["properties"]["chapters"]["maxItems"] = 1
    return clone
