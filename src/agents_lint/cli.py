"""Command-line interface for agents-lint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from agents_lint.checker import check_repo, fix_repo
from agents_lint.sarif import format_sarif, write_sarif

HOOK_SNIPPET = "if command -v agents-lint >/dev/null 2>&1; then\n    agents-lint check\nelse\n    python -m agents_lint.cli check\nfi\n"
HOOK_SCRIPT = "#!/bin/sh\nset -e\n" + HOOK_SNIPPET

def _cmd_check(
    root: Path,
    max_lines: int,
    as_json: bool = False,
    as_sarif: bool = False,
    sarif_file: Path | None = None,
) -> int:
    diagnostics = check_repo(root, max_lines=max_lines)
    errors = sum(d.severity == "error" for d in diagnostics)
    if sarif_file is not None:
        write_sarif(sarif_file, diagnostics, root)
    if as_json:
        warnings = sum(d.severity == "warning" for d in diagnostics)
        print(json.dumps({"status": "fail" if errors else "pass", "summary": {"errors": errors, "warnings": warnings}, "diagnostics": [d.to_dict(root) for d in diagnostics]}, indent=2))
    elif as_sarif:
        print(format_sarif(diagnostics, root))
    else:
        for diag in diagnostics:
            print(diag.format(root))
    return 1 if errors else 0

def _cmd_fix(root: Path) -> int:
    unresolved = 0
    for outcome in fix_repo(root):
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
    check_parser.add_argument("--max-lines", type=int, default=300, help="Maximum line count before warning on context bloat (default: 300).")
    fmt_group = check_parser.add_mutually_exclusive_group()
    fmt_group.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    fmt_group.add_argument("--sarif", action="store_true", dest="as_sarif", help="Emit SARIF v2.1.0 output.")
    check_parser.add_argument("--sarif-file", type=Path, default=None, metavar="PATH", help="Write SARIF v2.1.0 output to PATH while keeping normal stdout.")
    check_parser.add_argument("path", nargs="?", default=".", help="Repository root (default: .).")
    subparsers.add_parser("fix", help="Auto-fix moved or renamed paths in instruction files.").add_argument("path", nargs="?", default=".", help="Repository root (default: .).")
    subparsers.add_parser("init", help="Install a git pre-commit hook.").add_argument("path", nargs="?", default=".", help="Repository root (default: .).")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    return (
        _cmd_check(root, max_lines=args.max_lines, as_json=args.as_json, as_sarif=args.as_sarif, sarif_file=args.sarif_file)
        if args.command == "check"
        else (_cmd_fix(root) if args.command == "fix" else _cmd_init(root))
    )

if __name__ == "__main__":
    raise SystemExit(main())
