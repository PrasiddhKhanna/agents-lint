"""Serialize agents-lint diagnostics to SARIF v2.1.0 JSON."""

from __future__ import annotations

from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path

from agents_lint.checker import Diagnostic

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
SARIF_RULES: tuple[dict[str, object], ...] = (
    {"id": "dead-path", "shortDescription": {"text": "Referenced file, directory, or glob does not exist."}, "defaultConfiguration": {"level": "error"}},
    {"id": "stale-command", "shortDescription": {"text": "Referenced script or command target does not exist."}, "defaultConfiguration": {"level": "error"}},
    {"id": "context-bloat", "shortDescription": {"text": "Agent instruction file exceeds the configured line limit."}, "defaultConfiguration": {"level": "warning"}},
)


def _tool_version() -> str:
    try:
        return version("agents-lint")
    except PackageNotFoundError:
        return "0.1.0"


def _result(diag: Diagnostic, root: Path) -> dict[str, object]:
    return {
        "ruleId": diag.code,
        "level": "error" if diag.severity == "error" else "warning",
        "message": {"text": diag.message},
        "locations": [{"physicalLocation": {"artifactLocation": {"uri": diag.rel_path(root)}, "region": {"startLine": max(1, diag.line)}}}],
    }


def to_sarif(diagnostics: Sequence[Diagnostic], root: Path) -> dict[str, object]:
    """Build a SARIF v2.1.0 log dictionary for the given diagnostics."""
    driver = {"name": "agents-lint", "version": _tool_version(), "rules": list(SARIF_RULES)}
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [{"tool": {"driver": driver}, "results": [_result(diag, root) for diag in diagnostics]}],
    }


def format_sarif(diagnostics: Sequence[Diagnostic], root: Path) -> str:
    """Serialize diagnostics as formatted SARIF v2.1.0 JSON."""
    return json.dumps(to_sarif(diagnostics, root), indent=2)


def write_sarif(path: Path, diagnostics: Sequence[Diagnostic], root: Path) -> None:
    """Write SARIF v2.1.0 JSON to path, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_sarif(diagnostics, root) + "\n", encoding="utf-8", newline="\n")
