"""Prompted generator: the delivered prompt actually drives the model call."""

from __future__ import annotations

import json

import pytest

from app.generator.prompted import PromptedChapterGenerator, parse_payload
from app.models import Batch
from app.prompts import load_prompt
from app.validate import is_valid

FENCE = chr(96) * 3


class FakeTransport:
    """Records what would have gone over the wire and answers from a script."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []

    def complete(self, messages):
        self.sent.append(messages)
        return self.replies.pop(0) if self.replies else self.replies_default


class ScriptedTransport(FakeTransport):
    replies_default = "{}"


def _batch(transcript, index=0):
    from app.windows import plan_windows

    return plan_windows(transcript)[index]


def test_messages_come_from_the_delivered_prompt_file(transcripts):
    transport = ScriptedTransport(["{}"])
    generator = PromptedChapterGenerator(transport, version=1)
    transcript = transcripts["ep01"]
    batch = _batch(transcript)
    messages = generator.messages(batch, transcript, 3)
    pack = load_prompt(1)
    assert messages[0]["content"] == pack.system
    assert "ip.chapters.v1" in messages[0]["content"]
    assert "{{" not in messages[1]["content"]
    assert transcript.title in messages[1]["content"]
    assert "[%d] " % batch.start_seq in messages[1]["content"]


def test_transport_receives_the_rendered_pair(transcripts):
    transport = ScriptedTransport(["{}"])
    generator = PromptedChapterGenerator(transport)
    transcript = transcripts["ep01"]
    generator.generate(_batch(transcript), transcript)
    assert len(transport.sent) == 1
    assert [item["role"] for item in transport.sent[0]] == ["system", "user"]


def test_retry_appends_the_previous_errors(transcripts):
    transport = ScriptedTransport(["{}"])
    generator = PromptedChapterGenerator(transport)
    transcript = transcripts["ep01"]
    batch = _batch(transcript)
    messages = generator.messages(batch, transcript, 3, attempt=2,
                                  errors=["chapters/0/title: too long"])
    assert len(messages) == 3
    assert messages[2]["role"] == "user"
    assert "chapters/0/title: too long" in messages[2]["content"]


def test_first_attempt_has_no_repair_turn(transcripts):
    transport = ScriptedTransport(["{}"])
    generator = PromptedChapterGenerator(transport)
    transcript = transcripts["ep01"]
    assert len(generator.messages(_batch(transcript), transcript, 3)) == 2


def test_a_valid_reply_passes_the_schema(transcripts):
    transcript = transcripts["ep01"]
    batch = _batch(transcript)
    reply = json.dumps({"chapters": [{
        "start_seq": batch.start_seq,
        "end_seq": batch.end_seq,
        "title": "数据中台",
        "summary": "这一段讲数据中台。",
        "keywords": ["数据中台"],
    }]}, ensure_ascii=False)
    generator = PromptedChapterGenerator(ScriptedTransport([reply]))
    payload = generator.generate(batch, transcript)
    assert is_valid(payload) is True
    assert payload["chapters"][0]["start_seq"] == batch.start_seq


def test_parse_payload_accepts_a_fenced_reply():
    body = json.dumps({"chapters": [{"start_seq": 1}]})
    assert parse_payload(FENCE + "json\n" + body + "\n" + FENCE) == {
        "chapters": [{"start_seq": 1}]
    }


def test_parse_payload_returns_empty_for_garbage():
    assert parse_payload("sure! here are your chapters") == {"chapters": []}
    assert parse_payload("") == {"chapters": []}
    assert parse_payload("[1, 2, 3]") == {"chapters": []}
    assert parse_payload('{"items": []}') == {"chapters": []}


def test_garbage_reply_routes_to_a_human(transcripts, generator):
    from app.pipeline import run

    transport = ScriptedTransport(["not json", "still not json"])
    result = run(transcripts["ep05"], PromptedChapterGenerator(transport))
    assert result.needs_human is True
    assert result.chapters == ()
    assert len(transport.sent) == 2  # one call, one retry, then stop


def test_retry_after_a_bad_reply_succeeds(transcripts, generator):
    from app.generator.stub import StubChapterGenerator
    from app.pipeline import run

    transcript = transcripts["ep05"]
    stub = StubChapterGenerator()
    batch = _batch(transcript)
    good = json.dumps(stub.generate(batch, transcript), ensure_ascii=False)
    transport = ScriptedTransport(["nope", good])
    generator_ = PromptedChapterGenerator(transport)
    first = generator_.generate(batch, transcript)
    assert first == {"chapters": []}
    second = generator_.generate(batch, transcript, attempt=2, errors=["bad"])
    assert second["chapters"]
    assert transport.sent[1][-1]["role"] == "user"