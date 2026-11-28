"""Grounding check: nothing in a chapter may appear from thin air.

Acceptance criterion 3 says every number and every company name printed in a
title or summary must be traceable to the transcript. That is checked here by
extraction, not by trust: digits are pulled out with a regex, entity names are
matched against a whitelist of the fictional names, and each hit must appear
verbatim inside the segment range the chapter covers.

A zero-violation result only means something if the checker can also fail, so
``tests/test_grounding.py`` feeds it an invented figure and asserts one
violation comes back.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ENTITY_PATH = Path(__file__).resolve().parents[1] / "data" / "entities.json"

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")


def load_entities(path: Path | None = None) -> list:
    """Read the fictional entity whitelist."""
    target = Path(path) if path else ENTITY_PATH
    return list(json.loads(target.read_text(encoding="utf-8"))["entities"])


def extract_numbers(text: str) -> list:
    """Every numeric token, in order of appearance."""
    return NUMBER_RE.findall(text)


def extract_entities(text: str, entities) -> list:
    """Whitelisted entity names present in ``text``, longest match first.

    A shorter name that only occurs inside an already-matched longer name is
    not reported again: "云栖" inside "云栖智造" is one entity, not two, and
    counting it twice would inflate the checked-entity tally.
    """
    found = []
    for name in sorted(entities, key=len, reverse=True):
        if name not in text:
            continue
        if any(name in existing for existing in found):
            continue
        found.append(name)
    return found


def check_chapter(chapter, transcript, entities) -> list:
    """Return violation dicts for one chapter.

    A violation means a number or entity in title/summary cannot be found in
    the transcript text of the chapter range. Numbers are compared as exact
    substrings of the segment text, so ``3800 万`` in the transcript satisfies
    ``3800`` in the summary while a fabricated ``4200`` does not.
    """
    surface = "%s %s" % (chapter.title, chapter.summary)
    source = transcript.text_for(chapter.start_seq, chapter.end_seq)
    violations = []
    for number in extract_numbers(surface):
        if number not in source:
            violations.append(
                {
                    "kind": "number",
                    "value": number,
                    "chapter": [chapter.start_seq, chapter.end_seq],
                    "reason": "not present in transcript range",
                }
            )
    for entity in extract_entities(surface, entities):
        if entity not in source:
            violations.append(
                {
                    "kind": "entity",
                    "value": entity,
                    "chapter": [chapter.start_seq, chapter.end_seq],
                    "reason": "not present in transcript range",
                }
            )
    return violations


def check_grounding(chapters, transcript, entities=None) -> dict:
    """Run the check over every chapter and return counters plus violations."""
    names = entities if entities is not None else load_entities()
    violations: list = []
    checked_numbers = 0
    checked_entities = 0
    for chapter in chapters:
        surface = "%s %s" % (chapter.title, chapter.summary)
        checked_numbers += len(extract_numbers(surface))
        checked_entities += len(extract_entities(surface, names))
        violations.extend(check_chapter(chapter, transcript, names))
    return {
        "checked_numbers": checked_numbers,
        "checked_entities": checked_entities,
        "violations": violations,
        "violation_count": len(violations),
        "ok": not violations,
    }
