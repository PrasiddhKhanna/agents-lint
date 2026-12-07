"""Command-line interface for agents-lint."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from agents_lint.checker import check_repo

HOOK_SNIPPET = (
    "if command -v agents-lint >/dev/null 2>&1; then\n"
    "    agents-lint check\n"
    "else\n"
    "    python -m agents_lint.cli check\n"
    "fi\n"
)
HOOK_SCRIPT = "#!/bin/sh\nset -e\n" + HOOK_SNIPPET


def _cmd_check(root: Path, max_lines: int) -> int:
    diagnostics = check_repo(root, max_lines=max_lines)
    for diag in diagnostics:
        print(diag.format(root))
    return 1 if any(d.severity == "error" for d in diagnostics) else 0


def _cmd_init(root: Path) -> int:
    if not (root / ".git").is_dir():
        print(f"Error: '{root}' is not a git repository (.git not found).", file=sys.stderr)
        return 1

    hooks_dir = root / ".git" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / "pre-commit"

    if hook_path.exists():
        existing = hook_path.read_text(encoding="utf-8")
        if "agents-lint check" in existing or "agents_lint.cli check" in existing:
            print(f"Pre-commit hook already configured at {hook_path}")
            return 0
        content = existing.rstrip("\r\n") + "\n\n" + HOOK_SNIPPET
        hook_path.write_text(content, encoding="utf-8", newline="\n")
    else:
        hook_path.write_text(HOOK_SCRIPT, encoding="utf-8", newline="\n")

    hook_path.chmod(hook_path.stat().st_mode | 0o111)
    print(f"Installed pre-commit hook at {hook_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agents-lint", description="Lint AI agent instruction files.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Check agent instruction files.")
    check_parser.add_argument(
        "--max-lines",
        type=int,
        default=300,
        help="Maximum line count before warning on context bloat (default: 300).",
    )
    check_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")

    init_parser = subparsers.add_parser("init", help="Install a git pre-commit hook.")
    init_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    if args.command == "check":
        return _cmd_check(root, max_lines=args.max_lines)
    if args.command == "init":
        return _cmd_init(root)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
