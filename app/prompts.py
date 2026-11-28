"""Prompt loading and rendering for ``ip.chapters.*``.

Prompts live on disk (``prompts/ip/chapters/v{n}/``) rather than in Python
strings, because the prompt is a deliverable in its own right: it is reviewed,
versioned and diffed like code. This module is the only place that reads those
files, so a typo in a variable name fails loudly at render time instead of
shipping a literal ``{{batch_minutes}}`` into a paid model call.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

PROMPT_ROOT = Path(__file__).resolve().parents[1] / "prompts" / "ip" / "chapters"

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


class PromptError(ValueError):
    """Raised for a missing prompt file, unknown variable, or unrendered slot."""


@dataclass(frozen=True)
class PromptPack:
    """One version of the chapter prompt, loaded from its directory."""

    prompt_id: str
    version: int
    schema_id: str
    system: str
    user_template: str
    few_shots: tuple
    variables: tuple
    rules: dict

    def variables_used(self) -> list:
        """Every ``{{var}}`` mentioned by the user template, in order."""
        seen: list = []
        for name in PLACEHOLDER_RE.findall(self.user_template):
            if name not in seen:
                seen.append(name)
        return seen

    def render_user(self, values: dict) -> str:
        """Fill the user template; raise if a variable is missing or extra."""
        expected = set(self.variables)
        provided = set(values)
        missing = sorted(expected - provided)
        if missing:
            raise PromptError("missing prompt variables: %s" % missing)
        unused = sorted(provided - expected)
        if unused:
            raise PromptError("unknown prompt variables: %s" % unused)
        rendered = self.user_template
        for name in sorted(expected):
            rendered = rendered.replace("{{" + name + "}}", str(values[name]))
        leftover = PLACEHOLDER_RE.findall(rendered)
        if leftover:
            raise PromptError("unrendered placeholders: %s" % sorted(set(leftover)))
        return rendered


def _split_template(raw: str) -> str:
    """Extract the body between the first pair of fenced blocks in ``user.md``."""
    marker = "```"
    if raw.count(marker) < 2:
        raise PromptError("user template file has no fenced template block")
    return raw.split(marker, 1)[1].rsplit(marker, 1)[0].strip("\n")


def load_prompt(version: int = 1, root: Path | None = None) -> PromptPack:
    """Load ``prompts/ip/chapters/v{version}/`` into a :class:`PromptPack`."""
    base = Path(root) if root else PROMPT_ROOT
    folder = base / ("v%d" % version)
    if not folder.is_dir():
        raise PromptError("prompt directory not found: %s" % folder)

    meta = yaml.safe_load((folder / "meta.yaml").read_text(encoding="utf-8"))
    files = dict(meta.get("files", {}))
    system = (folder / files.get("system", "system.md")).read_text(encoding="utf-8")
    user_raw = (folder / files.get("user_template", "user.md")).read_text(encoding="utf-8")
    shots_rel = str(files.get("few_shots", "few_shots.json")).split("#")[0].strip()
    shots_path = (folder / shots_rel).resolve()
    if not shots_path.is_file():
        raise PromptError("few-shot file not found: %s" % shots_path)
    shots = json.loads(shots_path.read_text(encoding="utf-8"))

    if meta.get("version") != version:
        raise PromptError("meta.yaml version %r does not match directory v%d"
                          % (meta.get("version"), version))
    expected_id = "ip.chapters.v%d" % version
    if meta.get("prompt_id") != expected_id:
        raise PromptError("prompt_id %r != %r" % (meta.get("prompt_id"), expected_id))

    variables = []
    for item in meta.get("variables", []):
        if not isinstance(item, dict) or len(item) != 1:
            raise PromptError("variable declaration must be a single-key mapping: %r" % (item,))
        variables.append(next(iter(item)))

    pack = PromptPack(
        prompt_id=meta["prompt_id"],
        version=int(meta["version"]),
        schema_id=str(meta["schema_id"]),
        system=system,
        user_template=_split_template(user_raw),
        few_shots=tuple(shots["examples"]),
        variables=tuple(variables),
        rules=dict(meta.get("rules", {})),
    )
    declared = set(pack.variables)
    used = set(pack.variables_used())
    if used - declared:
        raise PromptError("template uses undeclared variables: %s" % sorted(used - declared))
    if declared - used:
        raise PromptError("declared variables never used: %s" % sorted(declared - used))
    return pack


def hms(ms: int) -> str:
    """``HH:MM:SS`` for a millisecond offset."""
    seconds = ms // 1000
    return "%02d:%02d:%02d" % (seconds // 3600, (seconds % 3600) // 60, seconds % 60)


def batch_times(batch) -> tuple:
    """``(start_hms, end_hms, minutes)`` for one batch, for the template."""
    span_ms = batch.end_ms - batch.start_ms
    return hms(batch.start_ms), hms(batch.end_ms), round(span_ms / 60_000, 1)


def render_blocks(segments) -> str:
    """One line per segment: ``[seq] start-end speaker: text``."""
    lines = []
    for seg in segments:
        lines.append(
            "[%d] %s-%s %s: %s"
            % (seg.seq, hms(seg.start_ms), hms(seg.end_ms), seg.speaker, seg.text)
        )
    return "\n".join(lines)


def build_messages(pack: PromptPack, transcript, batch, batch_total: int, extra=None) -> list:
    """Assemble the system/user message pair for one batch."""
    start_hms, end_hms, minutes = batch_times(batch)
    values = {
        "episode_title": transcript.title,
        "episode_kind": transcript.kind,
        "batch_index": batch.index + 1,
        "batch_total": batch_total,
        "batch_start_hms": start_hms,
        "batch_end_hms": end_hms,
        "batch_minutes": minutes,
        "batch_start_seq": batch.start_seq,
        "batch_end_seq": batch.end_seq,
        "transcript_blocks": render_blocks(batch.segments),
    }
    values.update(extra or {})
    return [
        {"role": "system", "content": pack.system},
        {"role": "user", "content": pack.render_user(values)},
    ]
