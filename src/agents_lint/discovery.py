"""Discover agent instruction files in a repository."""

from __future__ import annotations

import os
from pathlib import Path

TARGET_FILES = frozenset({"AGENTS.md", "CLAUDE.md"})
IGNORED_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
    }
)


def discover_agent_files(root: Path) -> list[Path]:
    """Find AGENTS.md, CLAUDE.md, .cursorrules, and .claude/rules/*.md."""
    base = Path(root)
    if not base.is_dir():
        return []

    found: set[Path] = set()
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        current = Path(dirpath)
        for name in filenames:
            if name in TARGET_FILES:
                found.add(current / name)

    cursorrules = base / ".cursorrules"
    if cursorrules.is_file():
        found.add(cursorrules)

    rules_dir = base / ".claude" / "rules"
    if rules_dir.is_dir():
        for rule_file in rules_dir.glob("*.md"):
            if rule_file.is_file():
                found.add(rule_file)

    return sorted(found)
