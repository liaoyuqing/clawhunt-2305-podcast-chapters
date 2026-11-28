"""Grounding check: nothing in a chapter may appear from thin air.

Acceptance criterion 3 says every number and every company name printed in a
title or summary must be traceable to the transcript. That is checked here by
extraction, not by trust, and with three rules that are deliberately stronger
than the obvious implementation.

**Rule 1 - numbers are compared as whole tokens, never as substrings.** The
obvious implementation is ``"4700" in chapter_text``, and it is wrong in two
directions: ``1`` is "found" inside ``10``, and a fabricated ``4700`` is
"found" inside a real ``47000``. Each numeric token therefore keeps its digit
run together with its unit (``3800万`` and ``3800`` are different claims), the
chapter text is scanned into a token set the same way, and a token only counts
as grounded when it is a member of that set.

**Rule 2 - a whitelist alone cannot catch an unknown name.** An entity list
only contains names somebody remembered to add; a fabricated company that is
not on the list would sail straight through a whitelist-only check, which is
exactly the hallucination this criterion is about. So the check also takes
every run of four or more Chinese characters from the title and summary and
requires the run to appear verbatim in the chapter text. A name the transcript
never says cannot survive that, whitelisted or not.

**Rule 3 - the range, not the episode.** Grounding is checked against
``transcript.text_for(start_seq, end_seq)``, the text this chapter actually
covers. A figure that is real somewhere else in the episode but not in this
chapter is still a violation, because the summary would be quoting text the
chapter does not own.

A zero-violation result only means something if the checker can also fail, so
``tests/test_grounding.py`` feeds it invented figures that are prefixes and
extensions of real ones and asserts each one is caught.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ENTITY_PATH = Path(__file__).resolve().parents[1] / "data" / "entities.json"

# Longest units first, so "万元" is not read as "万" followed by "元".
_UNIT = ("(?:万元|亿元|百分点|分钟|小时|万|亿|千|百|个|次|家|人|期|章|位|元|"
         "年|月|日|条|档|成|倍|分|秒|%|％)")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?\s*" + _UNIT + "?")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fa5]{4,}")
_SPACE_RE = re.compile(r"\s+")


class GroundingError(AssertionError):
    """Raised when a chapter quotes something the transcript does not say."""


def load_entities(path=None):
    """Read the fictional entity whitelist."""
    target = Path(path) if path else ENTITY_PATH
    return list(json.loads(target.read_text(encoding="utf-8"))["entities"])


def normalize_number(token):
    """Drop the whitespace a transcript may put between digits and unit."""
    return _SPACE_RE.sub("", token)


def extract_numbers(text):
    """Numeric tokens in order of appearance, digits and unit as one token.

    ``"叠加 3800 万次"`` yields ``"3800万"``. Keeping the unit attached is
    what stops ``3800`` from being satisfied by ``3800万`` and the other way
    round: the two say different things.
    """
    return [normalize_number(found) for found in NUMBER_RE.findall(text)]


def number_tokens(text):
    """The set a token has to be a member of to count as grounded."""
    return set(extract_numbers(text))


def extract_entities(text, entities):
    """Whitelisted entity names mentioned in ``text``, longest match first.

    A shorter name that only occurs inside an already-matched longer name is
    not reported again: ``云栖`` inside ``云栖智造`` is one entity, not two,
    and counting it twice would inflate the checked-entity tally.
    """
    found = []
    for name in sorted(entities, key=len, reverse=True):
        if name not in text:
            continue
        if any(name in existing for existing in found):
            continue
        found.append(name)
    return found


def check_numbers(chapter, source, grounded=None):
    """Rule 1: every numeric token in the surface must be a token in ``source``."""
    tokens = grounded if grounded is not None else number_tokens(source)
    violations = []
    for number in extract_numbers("%s %s" % (chapter.title, chapter.summary)):
        if number in tokens:
            continue
        violations.append({
            "kind": "number",
            "value": number,
            "chapter": [chapter.start_seq, chapter.end_seq],
            "reason": "not a numeric token of the chapter text",
        })
    return violations


def check_entities(chapter, source, entities):
    """Rule 2a: a whitelisted name in the surface must be in the chapter text."""
    violations = []
    surface = "%s %s" % (chapter.title, chapter.summary)
    for entity in extract_entities(surface, entities):
        if entity in source:
            continue
        violations.append({
            "kind": "entity",
            "value": entity,
            "chapter": [chapter.start_seq, chapter.end_seq],
            "reason": "whitelisted name not present in the chapter text",
        })
    return violations


def check_provenance(chapter, source):
    """Rule 2b: every Chinese run of length >= 4 must occur verbatim in ``source``.

    This is what catches a company the whitelist has never heard of. It is
    also what the renderer has to satisfy: titles and summaries are cut from
    the chapter text, never paraphrased, so they pass here by construction
    rather than by luck.
    """
    violations = []
    for run in CJK_RUN_RE.findall("%s %s" % (chapter.title, chapter.summary)):
        if run in source:
            continue
        violations.append({
            "kind": "text",
            "value": run,
            "chapter": [chapter.start_seq, chapter.end_seq],
            "reason": "run not present verbatim in the chapter text",
        })
    return violations


def check_chapter(chapter, transcript, entities):
    """All three rules for one chapter, against that chapter's own range."""
    source = transcript.text_for(chapter.start_seq, chapter.end_seq)
    violations = []
    violations.extend(check_numbers(chapter, source))
    violations.extend(check_entities(chapter, source, entities))
    violations.extend(check_provenance(chapter, source))
    return violations


def check_grounding(chapters, transcript, entities=None):
    """Run the check over every chapter and return counters plus violations."""
    names = entities if entities is not None else load_entities()
    violations = []
    checked_numbers = 0
    checked_entities = 0
    for chapter in chapters:
        surface = "%s %s" % (chapter.title, chapter.summary)
        checked_numbers += len(extract_numbers(surface))
        checked_entities += len(extract_entities(surface, names))
        violations.extend(check_chapter(chapter, transcript, names))
    by_kind = {}
    for item in violations:
        by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1
    return {
        "checked_numbers": checked_numbers,
        "checked_entities": checked_entities,
        "violations": violations,
        "violation_count": len(violations),
        "by_kind": by_kind,
        "ok": not violations,
    }


def assert_grounded(chapters, transcript, entities=None):
    """Hard gate: raise instead of returning counters when anything is ungrounded."""
    report = check_grounding(chapters, transcript, entities)
    if report["violations"]:
        raise GroundingError("ungrounded text: %s" % report["violations"][:3])
    return report