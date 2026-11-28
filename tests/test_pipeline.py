"""End-to-end pipeline: schema, coverage, grounding, retry and hand-off."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.generator.base import ChapterGenerator, RecordingGenerator
from app.models import load_transcript
from app.pipeline import PipelineError, run
from app.queue import ReviewQueue
from app.validate import is_valid

ROOT = Path(__file__).resolve().parents[1]
EPISODES = ("ep01", "ep02", "ep03", "ep04", "ep05")


class FlakyGenerator:
    """Fails the schema once per batch, then behaves like the stub."""

    name = "flaky"

    def __init__(self, inner):
        self.inner = inner
        self.calls = 0

    def generate(self, batch, transcript, attempt=1, errors=None) -> dict:
        self.calls += 1
        if attempt == 1:
            return {"chapters": [{"start_seq": "oops"}]}
        return self.inner.generate(batch, transcript, attempt=attempt, errors=errors)


class BrokenGenerator:
    """Never returns a valid payload."""

    name = "broken"

    def __init__(self):
        self.calls = 0

    def generate(self, batch, transcript, attempt=1, errors=None) -> dict:
        self.calls += 1
        return {"chapters": []}


def test_five_episodes_all_pass_the_schema(transcripts, generator):
    assert len(EPISODES) == 5
    for episode_id in EPISODES:
        result = run(transcripts[episode_id], generator)
        payload = result.to_output()
        assert is_valid(payload), (episode_id, payload)
        assert result.needs_human is False


def test_expected_outputs_match_a_fresh_run(transcripts, generator):
    """data/expected is a real regression baseline, not decoration."""
    expected_dir = ROOT / "data" / "expected"
    for episode_id in EPISODES:
        stored = json.loads((expected_dir / ("%s.chapters.json" % episode_id)).read_text(encoding="utf-8"))
        fresh = run(transcripts[episode_id], generator).to_output()
        assert fresh == stored, episode_id


def test_generator_protocol_is_satisfied(generator):
    assert isinstance(generator, ChapterGenerator)
    assert hasattr(generator, "generate") and hasattr(generator, "name")


def test_recording_generator_sees_every_batch(transcripts, generator):
    recorder = RecordingGenerator(generator)
    result = run(transcripts["ep02"], recorder)
    assert len(recorder.calls) == result.batches
    assert [call["batch"] for call in recorder.calls] == list(range(result.batches))
    assert all(call["attempt"] == 1 for call in recorder.calls)


def test_first_attempt_failure_recovers_on_retry(transcripts, generator):
    flaky = FlakyGenerator(generator)
    result = run(transcripts["ep03"], flaky)
    assert result.needs_human is False
    assert result.attempts == 2 * result.batches
    assert flaky.calls == 2 * result.batches
    assert result.chapters


def test_double_failure_routes_to_human_and_emits_no_chapters(transcripts):
    broken = BrokenGenerator()
    queue = ReviewQueue()
    result = run(transcripts["ep04"], broken, queue=queue)
    assert result.needs_human is True
    assert result.chapters == ()
    assert broken.calls == 2  # exactly one retry on the first failing batch
    assert queue.items[-1]["needs_human"] is True
    assert queue.items[-1]["review_state"] == "L1_DRAFT"


def test_redaction_happens_before_generation(transcripts):
    seen = []

    class Spy:
        name = "spy"

        def generate(self, batch, transcript, attempt=1, errors=None):
            for seg in batch.segments:
                seen.append(seg.text)
            return {"chapters": [{"start_seq": batch.start_seq, "end_seq": batch.end_seq,
                                 "title": "整段切片", "summary": "把整批作为一个章节输出。",
                                 "keywords": ["切片"]}]}

    run(transcripts["ep03"], Spy())
    joined = "".join(seen)
    assert "13800138000" not in joined
    assert "weilan@example-fictional.cn" not in joined


def test_no_money_arithmetic_anywhere_in_the_package():
    """AI must not compute money: no arithmetic on parsed amounts."""
    banned = ("amount_cents", "total_amount", "sum_amount", "profit", "revenue_cents")
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in banned:
            assert token not in text, (path.name, token)
