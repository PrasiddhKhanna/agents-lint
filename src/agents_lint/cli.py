"""Command-line interface for agents-lint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from agents_lint.checker import check_repo, fix_repo

HOOK_SNIPPET = (
    "if command -v agents-lint >/dev/null 2>&1; then\n"
    "    agents-lint check\n"
    "else\n"
    "    python -m agents_lint.cli check\n"
    "fi\n"
)
HOOK_SCRIPT = "#!/bin/sh\nset -e\n" + HOOK_SNIPPET


def _cmd_check(root: Path, max_lines: int, as_json: bool = False) -> int:
    diagnostics = check_repo(root, max_lines=max_lines)
    errors = sum(d.severity == "error" for d in diagnostics)
    if as_json:
        warnings = sum(d.severity == "warning" for d in diagnostics)
        payload = {
            "status": "fail" if errors else "pass",
            "summary": {"errors": errors, "warnings": warnings},
            "diagnostics": [d.to_dict(root) for d in diagnostics],
        }
        print(json.dumps(payload, indent=2))
    else:
        for diag in diagnostics:
            print(diag.format(root))
    return 1 if errors else 0


def _cmd_fix(root: Path) -> int:
    outcomes = fix_repo(root)
    unresolved = 0
    for outcome in outcomes:
        rel = outcome.rel_path(root)
        if outcome.new_path is not None:
            print(f"fixed {rel}:{outcome.line}: '{outcome.old_path}' -> '{outcome.new_path}'")
        else:
            unresolved += 1
            print(f"unresolvable {rel}:{outcome.line}: '{outcome.old_path}'")
    return 1 if unresolved else 0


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
        hook_path.write_text(existing.rstrip("\r\n") + "\n\n" + HOOK_SNIPPET, encoding="utf-8", newline="\n")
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
    check_parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    check_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")

    fix_parser = subparsers.add_parser("fix", help="Auto-fix moved or renamed paths in instruction files.")
    fix_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")

    init_parser = subparsers.add_parser("init", help="Install a git pre-commit hook.")
    init_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    if args.command == "check":
        return _cmd_check(root, max_lines=args.max_lines, as_json=args.as_json)
    if args.command == "fix":
        return _cmd_fix(root)
    if args.command == "init":
        return _cmd_init(root)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
