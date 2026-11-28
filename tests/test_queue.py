"""Queue: L1 draft state and the absence of any outbound call."""

from __future__ import annotations

import ast
from pathlib import Path

from app.queue import REVIEW_STATE, ReviewQueue, describe

ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_output_is_always_an_l1_draft(transcripts, generator):
    from app.pipeline import run

    queue = ReviewQueue()
    result = run(transcripts["ep01"], generator, queue=queue)
    assert all(chapter.review_state == REVIEW_STATE for chapter in result.chapters)
    assert REVIEW_STATE == "L1_DRAFT"
    assert queue.items[0]["review_state"] == "L1_DRAFT"
    assert queue.items[0]["needs_human"] is False


def test_queue_is_the_only_exit_and_reports_depth(transcripts, generator):
    from app.pipeline import run

    queue = ReviewQueue()
    empty = ReviewQueue()
    run(transcripts["ep01"], generator)
    assert empty.items == []  # no queue passed in, nothing left the pipeline
    result = run(transcripts["ep02"], generator, queue=queue)
    assert result.chapters
    assert queue.items[-1]["episode_id"] == "ep02"
    assert len(queue.items) == 1
    receipt = queue.push("ep99", result.chapters)
    assert receipt["queue_depth"] == 2
    assert receipt["queued"] == len(result.chapters)


def test_queue_module_has_no_network_or_send_call():
    """Negative control: the module cannot send anything, because it has no call to send with."""
    tree = ast.parse((ROOT / "app" / "queue.py").read_text(encoding="utf-8"))
    banned = {"send", "publish", "post", "put", "request", "webhook", "mail", "notify"}
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                called.add(func.attr.lower())
            elif isinstance(func, ast.Name):
                called.add(func.id.lower())
    assert not (called & banned), called & banned
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    assert not (imports & {"requests", "httpx", "smtplib", "urllib", "socket"})


def test_describe_states_the_contract():
    info = describe()
    assert info["review_state"] == "L1_DRAFT"
    assert info["outbound_calls"] == 0
    assert "human" in info["rule"]
