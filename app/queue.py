"""L1 review queue stub.

Every generated chapter is a draft for a human reviewer. ``push`` is the only
way a chapter leaves the pipeline, and this module deliberately contains no
send, publish, post, webhook or mail call: the executable form of the rule
"all output enters the review queue as an L1 draft and is never sent directly"
is that no such code path exists to call.
"""

from __future__ import annotations

REVIEW_STATE = "L1_DRAFT"


class ReviewQueue:
    """In-memory stand-in for the reviewer workbench queue."""

    def __init__(self) -> None:
        self.items: list = []

    def push(self, episode_id: str, chapters, needs_human: bool = False) -> dict:
        """Enqueue chapters as L1 drafts and return the receipt."""
        batch = {
            "episode_id": episode_id,
            "review_state": REVIEW_STATE,
            "needs_human": needs_human,
            "chapters": [chapter.to_dict() for chapter in chapters],
        }
        self.items.append(batch)
        return {
            "queued": len(batch["chapters"]),
            "episode_id": episode_id,
            "review_state": REVIEW_STATE,
            "needs_human": needs_human,
            "queue_depth": len(self.items),
        }

    def drain(self) -> list:
        items, self.items = self.items, []
        return items


def describe() -> dict:
    """Machine-readable statement of the queue contract."""
    return {
        "review_state": REVIEW_STATE,
        "outbound_calls": 0,
        "rule": "chapters are drafts; a human reviewer approves before anything leaves the platform",
    }
