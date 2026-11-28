"""The model call: one HTTP round trip, OpenAI-compatible request shape.

This is the only module in the package that opens a socket, and it is kept
deliberately dumb: it takes rendered messages, posts them, and hands back the
assistant text. It does not validate the answer, retry, or know what a
chapter is - that belongs to :mod:`app.generator.prompted` and
:mod:`app.validate`, so the transport can be swapped (a hosted endpoint, a
local server, or a recorder in tests) without changing the failure semantics.

Nothing here runs during the delivered sample run: the five episodes use the
deterministic stub. A deployment that wants a real model constructs
:class:`HttpModelTransport` with its own endpoint and key and passes it to
:class:`app.generator.prompted.PromptedChapterGenerator`.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol, runtime_checkable


class ModelError(RuntimeError):
    """Base class for anything that goes wrong on the way to the model."""


class ModelConfigError(ModelError):
    """Raised when the transport is used without an endpoint or key."""


class ModelResponseError(ModelError):
    """Raised when the endpoint answers with an error or unparseable body."""


@runtime_checkable
class Transport(Protocol):
    """Whatever turns rendered messages into assistant text."""

    def complete(self, messages: list) -> str:
        ...


class HttpModelTransport:
    """POST ``messages`` to an OpenAI-compatible chat completions endpoint.

    The endpoint and key are constructor arguments, never module constants:
    the repository ships no credentials and no default endpoint, so a
    deployment cannot accidentally call somebody else's service.
    """

    def __init__(self, endpoint: str, api_key: str, model: str,
                 timeout: float = 60.0, temperature: float = 0.2,
                 max_tokens: int = 2000, opener=None) -> None:
        if not endpoint or not endpoint.startswith(("http://", "https://")):
            raise ModelConfigError("endpoint must be an absolute http(s) URL")
        if not api_key:
            raise ModelConfigError("api_key is required")
        if not model:
            raise ModelConfigError("model is required")
        self.endpoint = endpoint
        self._api_key = api_key
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._opener = opener or urllib.request.urlopen

    def __repr__(self) -> str:
        # The key must never reach a log line, a traceback or a test failure.
        return "HttpModelTransport(endpoint=%r, model=%r)" % (self.endpoint, self.model)

    def payload(self, messages: list) -> dict:
        """The request body, kept separate so tests can assert it exactly."""
        return {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
        }

    def complete(self, messages: list) -> str:
        body = json.dumps(self.payload(messages), ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "content-type": "application/json",
                "authorization": "Bearer " + self._api_key,
            },
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            raise ModelResponseError("model endpoint returned %s: %s" % (exc.code, detail)) from None
        except urllib.error.URLError as exc:
            raise ModelResponseError("model endpoint unreachable: %s" % exc.reason) from None
        return self._extract(raw)

    @staticmethod
    def _extract(raw: str) -> str:
        """Pull ``choices[0].message.content`` out of the response body."""
        try:
            parsed = json.loads(raw)
        except ValueError as exc:
            raise ModelResponseError("response is not JSON: %s" % exc) from None
        choices = parsed.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ModelResponseError("response has no choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelResponseError("response choice has no content")
        return content