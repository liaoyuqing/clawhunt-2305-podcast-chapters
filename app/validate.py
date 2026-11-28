"""JSON Schema validation with the single-retry contract.

The requirement is explicit: an invalid payload buys exactly one more model
call; a second failure fails the step and hands the episode to a human. The
retry budget is therefore a parameter of :func:`validate_with_retry`, not a
``while True`` loop, and the failure path raises :class:`ChaptersStepFailed`
with ``needs_human=True`` so the caller cannot accidentally continue.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "chapters.v1.json"
MAX_ATTEMPTS = 2  # first call + exactly one retry


class ChaptersStepFailed(RuntimeError):
    """Both attempts produced schema-invalid output; the step must stop."""

    def __init__(self, message: str, errors: list, attempts: int) -> None:
        super().__init__(message)
        self.errors = errors
        self.attempts = attempts
        self.needs_human = True


def load_schema(path: Path | None = None) -> dict:
    """Read the chapter schema from disk (draft 2020-12)."""
    target = path or SCHEMA_PATH
    return json.loads(Path(target).read_text(encoding="utf-8"))


def validate_payload(payload: dict, schema: dict | None = None) -> list:
    """Return a list of human-readable violations; empty list means valid."""
    validator_schema = schema if schema is not None else load_schema()
    validator = jsonschema.Draft202012Validator(validator_schema)
    errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.absolute_path))
    return [
        "%s: %s" % ("/".join(str(part) for part in err.absolute_path) or "<root>", err.message)
        for err in errors
    ]


def is_valid(payload: dict, schema: dict | None = None) -> bool:
    return not validate_payload(payload, schema)


def validate_with_retry(generate, schema: dict | None = None) -> dict:
    """Call ``generate`` until the payload validates, allowing one retry.

    ``generate`` is a zero-argument callable returning the raw model payload.
    It is called at most twice. When both payloads are invalid the collected
    errors are attached to :class:`ChaptersStepFailed` and the caller is
    expected to route the episode to manual review.
    """
    validator_schema = schema if schema is not None else load_schema()
    attempts = 0
    collected: list = []
    while attempts < MAX_ATTEMPTS:
        attempts += 1
        payload = generate(attempt=attempts, errors=list(collected))
        errors = validate_payload(payload, validator_schema)
        if not errors:
            return {"payload": payload, "attempts": attempts, "errors": []}
        collected.extend(errors)
    raise ChaptersStepFailed(
        "chapter payload failed schema validation after %d attempts" % attempts,
        errors=collected,
        attempts=attempts,
    )


def chapter_rules(chapter: dict) -> list:
    """Business rules the JSON Schema cannot express on its own.

    Covers the length limits in characters (the schema counts code points,
    which matches Chinese characters) and the trailing-punctuation ban on
    titles. These are re-checked here so a generator that bypasses the schema
    still cannot emit a 25-character title.
    """
    violations = []
    title = chapter.get("title", "")
    summary = chapter.get("summary", "")
    keywords = chapter.get("keywords", [])
    if len(title) > 20:
        violations.append("title longer than 20 characters: %d" % len(title))
    if title and title[-1] in "，。！？、；：,.!?;:":
        violations.append("title ends with punctuation: %r" % title[-1])
    if len(summary) > 60:
        violations.append("summary longer than 60 characters: %d" % len(summary))
    if len(keywords) > 3:
        violations.append("more than 3 keywords: %d" % len(keywords))
    if chapter.get("start_seq", 1) > chapter.get("end_seq", 0):
        violations.append("start_seq greater than end_seq")
    return violations
