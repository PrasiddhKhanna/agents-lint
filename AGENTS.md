# agents-lint — Project Rules & Architecture

## Strict Anti-Slop Rules
- **Stdlib Only:** Use Python 3.11+ standard library only (pathlib, re, argparse, glob, sys). Zero third-party runtime dependencies.
- **Line Budget:** Keep every module in src/agents_lint/ under 120 lines. Total code in src/agents_lint/ must stay under 350 lines.
- **No Enterprise Boilerplate:** No abstract classes, factories, custom exceptions, or unnecessary helper files. Use clean dataclasses and pure functions.
- **Proof Required:** Always run python -m uv run pytest after editing code and fix any failure before finishing.

## Project Layout
- src/agents_lint/discovery.py — Finds AGENTS.md, CLAUDE.md, .cursorrules, .claude/rules/*.md
- src/agents_lint/parser.py — Extracts candidate file/folder paths and line numbers from Markdown
- src/agents_lint/checker.py — Checks dead-path errors and context-bloat warnings
- src/agents_lint/cli.py — CLI entrypoint (agents-lint check and agents-lint init)
- tests/ — Pytest test suite
