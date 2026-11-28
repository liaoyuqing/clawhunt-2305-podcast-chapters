"""Shared fixtures: the five fictional episodes loaded once per session."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.generator.stub import StubChapterGenerator  # noqa: E402
from app.models import load_transcript  # noqa: E402

TRANSCRIPTS = ROOT / "data" / "transcripts"
EPISODES = ("ep01", "ep02", "ep03", "ep04", "ep05")


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def transcripts() -> dict:
    return {ep: load_transcript(read_json(TRANSCRIPTS / (ep + ".json"))) for ep in EPISODES}


@pytest.fixture(scope="session")
def episodes(transcripts) -> dict:
    return dict(transcripts)


@pytest.fixture()
def generator():
    return StubChapterGenerator()


@pytest.fixture(scope="session")
def prompts_root() -> Path:
    return ROOT / "prompts" / "ip" / "chapters"
