"""Check discovered agent instruction files for dead paths and bloat."""

from __future__ import annotations

from dataclasses import dataclass
import glob
from pathlib import Path

from agents_lint.discovery import discover_agent_files
from agents_lint.parser import extract_paths


@dataclass(frozen=True)
class Diagnostic:
    file: Path
    line: int
    severity: str
    code: str
    message: str

    def format(self, root: Path) -> str:
        try:
            rel = self.file.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = self.file.as_posix()
        return f"{rel}:{self.line}: {self.severity}[{self.code}]: {self.message}"


def _path_exists(raw_path: str, base: Path) -> bool:
    if glob.has_magic(raw_path):
        return any(glob.iglob(raw_path, root_dir=base, recursive=True))
    target = base / raw_path
    return target.is_dir() if raw_path.endswith("/") else target.exists()


def check_file(file_path: Path, root: Path, max_lines: int = 300) -> list[Diagnostic]:
    """Check a single Markdown instruction file for context bloat and dead paths."""
    text = file_path.read_text(encoding="utf-8")
    diagnostics: list[Diagnostic] = []

    line_count = len(text.splitlines())
    if line_count > max_lines:
        diagnostics.append(
            Diagnostic(
                file=file_path,
                line=1,
                severity="warning",
                code="context-bloat",
                message=f"{line_count} lines exceeds limit of {max_lines}",
            )
        )

    for ref in extract_paths(text):
        found = _path_exists(ref.path, root) or (
            file_path.parent != root and _path_exists(ref.path, file_path.parent)
        )
        if not found:
            diagnostics.append(
                Diagnostic(
                    file=file_path,
                    line=ref.line,
                    severity="error",
                    code="dead-path",
                    message=f"'{ref.path}' does not exist",
                )
            )

    return diagnostics


def check_repo(root: Path, max_lines: int = 300) -> list[Diagnostic]:
    """Discover and check all agent instruction files under root."""
    base = Path(root)
    return [
        diag
        for file_path in discover_agent_files(base)
        for diag in check_file(file_path, base, max_lines=max_lines)
    ]
