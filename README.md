# agents-lint

Deterministic CI drift detection for AI agent instruction files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, and rule markdown files).

When codebases evolve—files get renamed, scripts change, modules move—agent context files silently rot. `agents-lint` catches broken path references (`error[dead-path]`), stale script/target invocations (`error[stale-command]`), and oversized instruction files (`warning[context-bloat]`) in milliseconds:

- **Zero LLM tokens:** Pure static analysis of Markdown links, inline code, command invocations, and path tokens (ignoring fenced code blocks, URLs, flags, and versions).
- **Zero runtime dependencies:** Python 3.11+ standard library only.
- **Fast CI, auto-fix, & structured output:** Exits `1` on errors, `0` on warnings or clean repos, auto-fixes moved paths with `agents-lint fix`, and emits JSON (`--json`) or SARIF v2.1.0 (`--sarif` / `--sarif-file`).

## Quickstart

Install with `uv` or `pip`:

```bash
uv tool install git+https://github.com/prasiddha/agents-lint.git
# or
pip install git+https://github.com/prasiddha/agents-lint.git
```

Check your repository:

```bash
agents-lint check
# Optional custom bloat threshold (default: 300 lines)
agents-lint check --max-lines 200
# Machine-readable JSON output for CI or agents
agents-lint check --json
# SARIF v2.1.0 output to stdout or to a file while keeping normal stdout
agents-lint check --sarif
agents-lint check --sarif-file agents-lint.sarif
```

Auto-fix moved or renamed paths:

```bash
agents-lint fix
```

Install a git pre-commit hook:

```bash
agents-lint init
```

## Rules

- `error[dead-path]`: Referenced file, directory, or glob does not exist on disk.
- `error[stale-command]`: Inline backtick command (`npm run <script>`, `yarn <script>`, `pnpm <script>`, `uv run <script>`, `make <target>`, or `./scripts/...`) is missing from `package.json`, `pyproject.toml`, `Makefile`, or disk.
- `warning[context-bloat]`: Instruction file exceeds `--max-lines` (default: `300`).

## GitHub Actions

Add `agents-lint` to any workflow using the composite action:

```yaml
name: Lint Agent Instructions

on: [push, pull_request]

jobs:
  agents-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: prasiddha/agents-lint@v1
        with:
          max-lines: "300"
```

### GitHub Code Scanning (SARIF)

Write a SARIF v2.1.0 report with `sarif-file` and upload it with `if: always()` so annotations still appear in the GitHub Security tab when lint errors fail the check step:

```yaml
name: Lint Agent Instructions (Code Scanning)

on: [push, pull_request]

permissions:
  contents: read
  security-events: write

jobs:
  agents-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: prasiddha/agents-lint@v1
        with:
          max-lines: "300"
          sarif-file: "agents-lint.sarif"
      - uses: github/codeql-action/upload-sarif@v4
        if: always()
        with:
          sarif_file: agents-lint.sarif
```

## Example (Before & After)

Suppose a refactor moved a module and renamed a script, leaving stale references in `AGENTS.md`:

```console
$ agents-lint check
AGENTS.md:11: error[dead-path]: 'src/old_module.py' does not exist
AGENTS.md:12: error[stale-command]: 'npm run old-lint' target 'old-lint' not found
$ echo $?
1
```

Auto-fix moved paths with `agents-lint fix` (or inspect via `agents-lint check --json`), update any remaining stale command, and re-run:

```console
$ agents-lint fix
fixed AGENTS.md:11: 'src/old_module.py' -> 'src/new_module.py'
$ agents-lint check --json
{
  "status": "pass",
  "summary": {
    "errors": 0,
    "warnings": 0
  },
  "diagnostics": []
}
```

## Agent Skill & Slash-Command Setup

This repository includes [skills/agents-lint/SKILL.md](skills/agents-lint/SKILL.md), which teaches coding agents to run `agents-lint check` (or `--json`), auto-repair moved paths with `agents-lint fix`, and fix stale command references automatically.

**Antigravity** (copy into your project's Antigravity skills directory):

```bash
mkdir -p .agents/skills/agents-lint
cp skills/agents-lint/SKILL.md .agents/skills/agents-lint/SKILL.md
```

**Claude Code** (copy into your project's Claude skills directory to invoke via `/agents-lint`):

```bash
mkdir -p .claude/skills/agents-lint
cp skills/agents-lint/SKILL.md .claude/skills/agents-lint/SKILL.md
```
