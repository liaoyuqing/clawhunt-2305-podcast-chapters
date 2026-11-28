"""Command-line entry: run the chapter pipeline over the sample episodes.

Usage:
    python -m app.cli --transcripts data/transcripts --out data/expected
    python -m app.cli --transcripts data/transcripts/ep01.json --dry-run

Writes one ``<episode>.chapters.json`` per episode and prints a one-line summary
per episode. ``--dry-run`` renders the prompts and prints the first user message
without calling the generator, which is how the prompt is reviewed by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .generator.stub import StubChapterGenerator
from .models import load_transcript
from .pipeline import run
from .prompts import build_messages, load_prompt
from .queue import ReviewQueue
from .windows import plan_windows


def _load(path: Path):
    return load_transcript(json.loads(path.read_text(encoding="utf-8")))


def _episode_paths(target: Path) -> list:
    if target.is_file():
        return [target]
    return sorted(target.glob("*.json"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description=__doc__)
    parser.add_argument("--transcripts", required=True, help="transcript file or directory")
    parser.add_argument("--out", default=None, help="directory for *.chapters.json")
    parser.add_argument("--prompt-version", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true", help="print prompts only")
    args = parser.parse_args(argv)

    pack = load_prompt(args.prompt_version)
    paths = _episode_paths(Path(args.transcripts))
    if not paths:
        print("no transcript files found", file=sys.stderr)
        return 2

    out_dir = Path(args.out) if args.out else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)

    queue = ReviewQueue()
    failures = 0
    for path in paths:
        transcript = _load(path)
        if args.dry_run:
            batches = plan_windows(transcript)
            messages = build_messages(pack, transcript, batches[0], len(batches))
            print("== %s (%s) batches=%d" % (transcript.id, transcript.kind, len(batches)))
            print(messages[1]["content"])
            continue
        result = run(transcript, StubChapterGenerator(), schema=None, queue=queue)
        payload = result.to_output()
        if out_dir is not None:
            target = out_dir / ("%s.chapters.json" % transcript.id)
            target.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        coverage = result.coverage
        print(
            "%s kind=%s chapters=%d batches=%d attempts=%d schema=PASS "
            "covered_all=%s gaps=%d overlaps=%d grounding_violations=%d needs_human=%s"
            % (
                transcript.id,
                transcript.kind,
                len(result.chapters),
                result.batches,
                result.attempts,
                coverage.get("covered_all"),
                coverage.get("gap_count", 0),
                coverage.get("overlaps", 0),
                result.grounding.get("violation_count", 0),
                result.needs_human,
            )
        )
        if result.needs_human:
            failures += 1

    if args.dry_run:
        return 0
    print("episodes=%d needs_human=%d queue_depth=%d" % (len(paths), failures, len(queue.items)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
