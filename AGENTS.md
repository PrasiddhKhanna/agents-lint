# agents-lint — Project Rules & Architecture

## Strict Anti-Slop Rules
- **Stdlib Only:** Use Python 3.11+ standard library only (pathlib, re, argparse, glob, sys, json, tomllib, difflib). Zero third-party runtime dependencies.
- **Line Budget:** Keep every module in src/agents_lint/ under 120 lines. Total code in src/agents_lint/ must stay under 600 lines.
- **No Enterprise Boilerplate:** No abstract classes, factories, custom exceptions, or unnecessary helper files. Use clean dataclasses and pure functions.
- **Proof Required:** Always run python -m uv run pytest after editing code and fix any failure before finishing.

## Project Layout
- src/agents_lint/discovery.py — Locates agent context files across the repository
- src/agents_lint/commands.py — Parses inline command refs and resolves Node/workspace scripts
- src/agents_lint/parser.py — Extracts candidate file/folder paths, command refs, and line numbers from Markdown
- src/agents_lint/checker.py — Checks dead-path errors, stale-command errors, context-bloat warnings, and JSON serialization
- src/agents_lint/sarif.py — Serializes diagnostics to SARIF v2.1.0 JSON for GitHub Code Scanning
- src/agents_lint/fixer.py — Auto-fixes uniquely resolvable dead paths in-place
- src/agents_lint/cli.py — CLI entrypoint (agents-lint check, agents-lint fix, and agents-lint init)
- tests/ — Pytest test suite
