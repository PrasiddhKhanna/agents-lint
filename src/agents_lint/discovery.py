"""Discover agent instruction files in a repository."""

from __future__ import annotations

import os
from pathlib import Path

TARGET_FILES = frozenset({"AGENTS.md", "CLAUDE.md"})
IGNORED_DIRS = frozenset(".git .venv venv node_modules __pycache__ dist build .pytest_cache .mypy_cache .ruff_cache .tox".split())


def discover_agent_files(root: Path) -> list[Path]:
    """Find AGENTS.md, CLAUDE.md, .cursorrules, and .claude/rules/*.md."""
    base = Path(root)
    if not base.is_dir():
        return []
    found: set[Path] = set()
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        current = Path(dirpath)
        found.update(current / name for name in filenames if name in TARGET_FILES)
    if (cursorrules := base / ".cursorrules").is_file():
        found.add(cursorrules)
    if (rules_dir := base / ".claude" / "rules").is_dir():
        found.update(p for p in rules_dir.glob("*.md") if p.is_file())
    return sorted(found)
