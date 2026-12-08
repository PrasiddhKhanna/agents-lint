"""Auto-fix resolvable dead paths in agent instruction files."""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import glob
import os
from pathlib import Path
import re

from agents_lint.discovery import IGNORED_DIRS


@dataclass(frozen=True)
class FixOutcome:
    file: Path
    line: int
    old_path: str
    new_path: str | None

    def rel_path(self, root: Path) -> str:
        try:
            return self.file.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return self.file.as_posix()


def _index_repo(root: Path) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    files: dict[str, list[str]] = {}
    dirs: dict[str, list[str]] = {}
    base = Path(root)
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        rel_dir = Path(dirpath).relative_to(base)
        for d in dirnames:
            dirs.setdefault(d, []).append((rel_dir / d).as_posix() + "/")
        for name in filenames:
            files.setdefault(name, []).append((rel_dir / name).as_posix())
    return files, dirs


def _resolve_path(dead: str, index: dict[str, list[str]]) -> str | None:
    if glob.has_magic(dead):
        return None
    name = dead.rstrip("/").rsplit("/", 1)[-1]
    exact = index.get(name, [])
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return None
    close = difflib.get_close_matches(name, list(index), n=2, cutoff=0.75)
    if not close:
        return None
    if len(close) == 2:
        r0 = difflib.SequenceMatcher(None, name, close[0]).ratio()
        r1 = difflib.SequenceMatcher(None, name, close[1]).ratio()
        if r0 - r1 < 0.1:
            return None
    candidates = index[close[0]]
    return candidates[0] if len(candidates) == 1 else None


def _replace_in_line(line: str, old: str, new: str) -> str:
    after = r"(?![A-Za-z0-9_/-])" if old.endswith("/") else r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])"
    pattern = re.compile(rf"(?<![A-Za-z0-9._/-])(?:\./)?{re.escape(old)}{after}")
    return pattern.sub(lambda _: new, line)


def fix_repo(root: Path, max_lines: int = 300) -> list[FixOutcome]:
    """Attempt to auto-fix dead-path diagnostics under root."""
    from agents_lint.checker import check_repo

    base = Path(root)
    dead_diags = [d for d in check_repo(base, max_lines=max_lines) if d.code == "dead-path"]
    if not dead_diags:
        return []

    file_idx, dir_idx = _index_repo(base)
    by_file: dict[Path, list[tuple[int, str, str]]] = {}
    outcomes: list[FixOutcome] = []

    for diag in dead_diags:
        new_path = _resolve_path(diag.target, dir_idx if diag.target.endswith("/") else file_idx)
        outcomes.append(FixOutcome(file=diag.file, line=diag.line, old_path=diag.target, new_path=new_path))
        if new_path is not None:
            by_file.setdefault(diag.file, []).append((diag.line, diag.target, new_path))

    for file_path, edits in by_file.items():
        lines = file_path.read_text(encoding="utf-8").splitlines(keepends=True)
        changed = False
        for lineno, old_path, new_path in edits:
            if 1 <= lineno <= len(lines):
                updated = _replace_in_line(lines[lineno - 1], old_path, new_path)
                if updated != lines[lineno - 1]:
                    lines[lineno - 1] = updated
                    changed = True
        if changed:
            file_path.write_text("".join(lines), encoding="utf-8", newline="")

    return outcomes
