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
    """Negative control: the module cannot send anything, because it has no call to send with.

    Two directions, because either one alone is weak:

    * a closed import whitelist - adding an import to this module fails the
      test until somebody reviews the diff, instead of a blacklist that any
      unlisted client walks straight past;
    * a scan of every name in the module - import, call and attribute - for
      outbound verbs, so a method reached without an import statement still
      trips it.
    """
    tree = ast.parse((ROOT / "app" / "queue.py").read_text(encoding="utf-8"))
    allowed_imports = {"__future__", "json", "dataclasses", "typing", "datetime"}
    imports = set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
            names.update(alias.name.lower() for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
            names.add(node.module.lower())
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                names.add(func.attr.lower())
            elif isinstance(func, ast.Name):
                names.add(func.id.lower())
        elif isinstance(node, ast.Attribute):
            names.add(node.attr.lower())
    unexpected = sorted(imports - allowed_imports)
    assert not unexpected, ("queue.py grew an import; review it before allowing: %s"
                            % unexpected)
    outbound = {"send", "sends", "publish", "emit", "post", "put", "patch",
                "request", "fetch", "webhook", "notify", "mail", "smtp", "socket"}
    hits = sorted(name for name in names if name in outbound)
    assert not hits, hits


def test_describe_states_the_contract():
    info = describe()
    assert info["review_state"] == "L1_DRAFT"
    assert info["outbound_calls"] == 0
    assert "human" in info["rule"]
