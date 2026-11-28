"""Real generator: renders the delivered prompt and parses what comes back.

This is the answer to "where does the prompt actually get used".
:class:`StubChapterGenerator` proves the pipeline; this class is what a
deployment runs. It takes a versioned :class:`app.prompts.PromptPack` and a
:class:`app.generator.transport.Transport`, renders the delivered system and
user messages for the batch, sends them, and parses the reply into the raw
payload the validator expects.

Parsing is deliberately unforgiving. A reply that is not JSON, or is JSON
without a ``chapters`` list, is returned as an empty payload rather than
being repaired by guesswork - the schema then rejects it, the retry fires
once with the error list fed back into the prompt, and a second failure hands
the episode to a human. Silently guessing at malformed output would hide
exactly the failure the retry budget exists to surface.

The retry carries the previous errors back in the user message (
``{{previous_errors}}`` is not a v1 variable, so the repair hint is appended
as a second user turn), which is what makes the second attempt a repair
rather than a repeat of the same call.
"""

from __future__ import annotations

import json

from ..prompts import build_messages, load_prompt


def parse_payload(text: str) -> dict:
    """``{"chapters": [...]}`` from a model reply, or an empty payload.

    Accepts a bare object, or an object wrapped in a ```json fence, which is
    what several providers do despite ``response_format``. Anything else
    yields ``{"chapters": []}`` so the schema rejects it and the retry path
    runs, instead of the pipeline crashing on a None.
    """
    body = (text or "").strip()
    if not body:
        return {"chapters": []}
    if body.startswith("```"):
        body = body.split("```", 2)[1] if body.count("```") >= 2 else body
        body = body.split("\n", 1)[1] if "\n" in body and body.split("\n", 1)[0].strip().lower() in ("json", "") else body
    try:
        parsed = json.loads(body)
    except ValueError:
        return {"chapters": []}
    if isinstance(parsed, dict) and isinstance(parsed.get("chapters"), list):
        return {"chapters": parsed["chapters"]}
    return {"chapters": []}


class PromptedChapterGenerator:
    """Render ``ip.chapters.v{n}``, call the model, parse the payload."""

    name = "prompted"

    def __init__(self, transport, version: int = 1, prompt=None) -> None:
        self.transport = transport
        self.version = version
        self.prompt = prompt if prompt is not None else load_prompt(version)

    def messages(self, batch, transcript, total_batches, attempt: int = 1, errors=None) -> list:
        """Exactly the messages a deployment sends for this attempt."""
        messages = build_messages(self.prompt, transcript, batch, total_batches)
        if attempt > 1 and errors:
            messages.append({
                "role": "user",
                "content": (
                    "上一次的输出没有通过 JSON Schema 校验，错误如下：\n"
                    + "\n".join("- %s" % item for item in list(errors)[:12])
                    + "\n请修正后重新输出完整的 chapters 数组，不要解释。"
                ),
            })
        return messages

    def generate(self, batch, transcript, attempt: int = 1, errors=None) -> dict:
        total = getattr(batch, "total", None) or 0
        messages = self.messages(batch, transcript, total, attempt=attempt, errors=errors)
        return parse_payload(self.transport.complete(messages))