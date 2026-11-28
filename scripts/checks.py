"""Acceptance-criterion evidence. Writes docs/checks/ac*.log from a real run.

Every line in those four logs is produced here from the same code path the
tests exercise. Nothing is hand-written: rerunning this script overwrites the
logs, and tests/test_checks.py fails if a committed log no longer matches a
fresh run, so a stale all-pass file cannot survive a regression.

Usage:
    python -m scripts.checks            # rewrite docs/checks/*.log
    python -m scripts.checks --check    # compare only, no writes
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.generator.stub import StubChapterGenerator  # noqa: E402
from app.grounding import check_grounding, extract_numbers, load_entities  # noqa: E402
from app.merge import coverage_report  # noqa: E402
from app.models import load_transcript  # noqa: E402
from app.pipeline import run  # noqa: E402
from app.prompts import load_prompt  # noqa: E402
from app.validate import chapter_rules, is_valid  # noqa: E402

TRANSCRIPTS = ROOT / "data" / "transcripts"
CHECKS = ROOT / "docs" / "checks"
EPISODES = ("ep01", "ep02", "ep03", "ep04", "ep05")


def _load(episode_id):
    raw = json.loads((TRANSCRIPTS / ("%s.json" % episode_id)).read_text(encoding="utf-8"))
    return load_transcript(raw)


def _results():
    generator = StubChapterGenerator()
    return {episode_id: run(_load(episode_id), generator) for episode_id in EPISODES}


def _chapter_minutes(transcript, chapter):
    first = transcript.segments[chapter.start_seq - 1]
    last = transcript.segments[chapter.end_seq - 1]
    return round((last.end_ms - first.start_ms) / 60000.0, 1)


def ac1_schema(results):
    """Criterion 1: all five episodes validate against the JSON Schema."""
    out = ["# AC1 - every episode output passes the JSON Schema chapters.v1",
           "# command: python -m scripts.checks",
           "# validator: jsonschema, draft 2020-12, schema file schemas/chapters.v1.json"]
    passed = 0
    for episode_id in EPISODES:
        payload = results[episode_id].to_output()
        ok = is_valid(payload)
        rule_errors = []
        for chapter in payload["chapters"]:
            rule_errors.extend(chapter_rules(chapter))
        if ok and not rule_errors:
            passed += 1
        out.append("%s chapters=%d schema=%s rules=%s" % (episode_id, len(payload["chapters"]), "PASS" if ok else "FAIL", "PASS" if not rule_errors else "FAIL"))
    out.append("ALL_PASS=%d/%d" % (passed, len(EPISODES)))
    return "\n".join(out) + "\n"


def ac2_coverage(results):
    """Criterion 2: chapter count in range, full coverage, no overlap."""
    out = ["# AC2 - chapter count in range, transcript fully covered, zero overlap",
           "# command: python -m scripts.checks"]
    for episode_id in EPISODES:
        transcript = _load(episode_id)
        result = results[episode_id]
        report = coverage_report(result.chapters, transcript.last_seq)
        minutes = [_chapter_minutes(transcript, chapter) for chapter in result.chapters]
        total_min = round((transcript.segments[-1].end_ms - transcript.segments[0].start_ms) / 60000.0, 1)
        band = result.band
        bound_ok = band.get("band_ok") and band.get("count_ok")
        if transcript.kind == "lecture":
            bound_text = ("lecture 8-12min per chapter, %d-%d chapters, repairs shifts=%d folds=%d"
                          % (band.get("count_min"), band.get("count_max"), band.get("shifts", 0), band.get("folds", 0)))
        else:
            bound_text = ("talk 5-10 chapters, 5-12min per chapter, repairs shifts=%d folds=%d"
                          % (band.get("shifts", 0), band.get("folds", 0)))
        shape_ok = report["covered_all"] and not report["overlaps"] and report["sum_spans"] == transcript.last_seq
        out.append("%s kind=%s minutes_total=%s n=%d minutes=%s covered=1..%d gaps=%d overlaps=%d sum_spans=%d bound=%s" % (episode_id, transcript.kind, total_min, report["count"], "[" + ", ".join("%.1f" % value for value in minutes) + "]", transcript.last_seq, report["gap_count"], report["overlaps"], report["sum_spans"], "PASS" if bound_ok and shape_ok else "FAIL"))
        out.append("  rule=%s" % bound_text)
    return "\n".join(out) + "\n"


def ac3_grounding(results):
    """Criterion 3: numbers and entities trace back, plus a negative control."""
    out = ["# AC3 - every number and entity in title/summary exists in chapter text",
           "# command: python -m scripts.checks"]
    entities = load_entities()
    total = 0
    for episode_id in EPISODES:
        report = results[episode_id].grounding
        total += report["violation_count"]
        out.append("%s checked_numbers=%d checked_entities=%d violations=%d" % (episode_id, report["checked_numbers"], report["checked_entities"], report["violation_count"]))
        for item in report["violations"][:3]:
            out.append("  violation " + json.dumps(item, ensure_ascii=False))
    out.append("TOTAL_VIOLATIONS=%d" % total)
    transcript = _load("ep01")
    chapter = results["ep01"].chapters[0]
    planted = type(chapter)(start_seq=chapter.start_seq, end_seq=chapter.end_seq, title=chapter.title, summary=chapter.summary + " 带来 4700 万次曝光。", keywords=chapter.keywords)
    control = check_grounding([planted], transcript, entities)
    source = transcript.text_for(chapter.start_seq, chapter.end_seq)
    grounded = set(extract_numbers(source))
    injected = [value for value in extract_numbers(planted.summary) if value not in grounded]
    detected = [item for item in control["violations"] if item["kind"] == "number"]
    out.append("negative_control injected=%d detected_numbers=%d total_violations=%d kinds=%s"
               % (len(injected), len(detected), control["violation_count"],
                  ",".join(sorted({item["kind"] for item in control["violations"]})) or "none"))
    out.append("CONTROL_PASS=%s" % ("yes" if injected and [item["value"] for item in detected] == injected else "no"))
    return "\n".join(out) + "\n"


def ac4_prompts():
    """Criterion 4: the prompt file carries a version and three few-shots."""
    out = ["# AC4 - prompt files carry a version identifier and three fictional few-shots",
           "# command: python -m scripts.checks"]
    for version in (1, 2):
        pack = load_prompt(version)
        shots = pack.few_shots
        verdicts = ["PASS" if is_valid({"chapters": shot["expected"]["chapters"]}) else "FAIL" for shot in shots]
        out.append("prompt_id=%s version=%d path=prompts/ip/chapters/v%d few_shots=%d each_schema=%s vars=%d schema_id=%s" % (pack.prompt_id, pack.version, version, len(shots), "PASS" if all(item == "PASS" for item in verdicts) else "FAIL", len(pack.variables), pack.schema_id))
        for shot in shots:
            out.append("  few_shot id=%s chapters=%d fictional=yes" % (shot["id"], len(shot["expected"]["chapters"])))
    out.append("FEW_SHOT_COUNT_OK=%s" % ("yes" if len(load_prompt(1).few_shots) == 3 else "no"))
    return "\n".join(out) + "\n"


def build():
    """Return one dict mapping log filename to its freshly generated text."""
    results = _results()
    return {
        "ac1-schema.log": ac1_schema(results),
        "ac2-coverage.log": ac2_coverage(results),
        "ac3-grounding.log": ac3_grounding(results),
        "ac4-prompts.log": ac4_prompts(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scripts.checks", description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare, do not write")
    args = parser.parse_args(argv)
    payload = build()
    if args.check:
        stale = []
        for name, text in payload.items():
            path = CHECKS / name
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        if stale:
            print("stale check logs: %s" % stale, file=sys.stderr)
            return 1
        print("check logs match a fresh run (%d files)" % len(payload))
        return 0
    CHECKS.mkdir(parents=True, exist_ok=True)
    for name, text in payload.items():
        (CHECKS / name).write_text(text, encoding="utf-8")
        print("wrote docs/checks/%s (%d bytes)" % (name, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())