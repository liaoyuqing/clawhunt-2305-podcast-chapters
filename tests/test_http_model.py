"""The transport: request shape, error handling, and key hygiene."""

from __future__ import annotations

import io

import pytest

from app.generator.http_model import (
    HttpModelTransport,
    ModelConfigError,
    ModelResponseError,
)

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]


class FakeResponse:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _opener(body, captured=None):
    def opener(request, timeout=None):
        if captured is not None:
            captured.append(request)
        return FakeResponse(body)

    return opener


def test_missing_endpoint_or_key_is_rejected_at_construction():
    with pytest.raises(ModelConfigError):
        HttpModelTransport("", "k", "m")
    with pytest.raises(ModelConfigError):
        HttpModelTransport("ftp://x", "k", "m")
    with pytest.raises(ModelConfigError):
        HttpModelTransport("https://example.invalid/v1/chat", "", "m")
    with pytest.raises(ModelConfigError):
        HttpModelTransport("https://example.invalid/v1/chat", "k", "")


def test_repr_never_leaks_the_key():
    transport = HttpModelTransport("https://example.invalid/v1/chat", "sk-secret", "m")
    assert "sk-secret" not in repr(transport)
    assert "example.invalid" in repr(transport)


def test_request_body_is_the_chat_completions_shape():
    captured = []
    body = '{"choices": [{"message": {"content": "{}"}}]}'
    transport = HttpModelTransport("https://example.invalid/v1/chat", "k", "m",
                                   opener=_opener(body, captured))
    transport.complete(MESSAGES)
    assert len(captured) == 1
    sent = captured[0].data.decode("utf-8")
    assert '"model": "m"' in sent
    assert '"messages"' in sent
    assert '"response_format": {"type": "json_object"}' in sent


def test_content_is_extracted_from_the_first_choice():
    body = '{"choices": [{"message": {"content": "hello"}}]}'
    transport = HttpModelTransport("https://example.invalid/v1/chat", "k", "m",
                                   opener=_opener(body))
    assert transport.complete(MESSAGES) == "hello"


def test_response_without_choices_is_an_error():
    transport = HttpModelTransport("https://example.invalid/v1/chat", "k", "m",
                                   opener=_opener('{"error": "boom"}'))
    with pytest.raises(ModelResponseError):
        transport.complete(MESSAGES)


def test_non_json_response_is_an_error():
    transport = HttpModelTransport("https://example.invalid/v1/chat", "k", "m",
                                   opener=_opener("<html>502</html>"))
    with pytest.raises(ModelResponseError):
        transport.complete(MESSAGES)


def test_empty_content_is_an_error():
    body = '{"choices": [{"message": {"content": "   "}}]}'
    transport = HttpModelTransport("https://example.invalid/v1/chat", "k", "m",
                                   opener=_opener(body))
    with pytest.raises(ModelResponseError):
        transport.complete(MESSAGES)