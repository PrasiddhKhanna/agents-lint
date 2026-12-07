# agents-lint

Deterministic CI drift detection for AI agent instruction files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, and rule markdown files).

When codebases evolve—files get renamed, modules move, directories split—agent context files silently rot. `agents-lint` catches broken path references (`error[dead-path]`) and oversized instruction files (`warning[context-bloat]`) in milliseconds:

- **Zero LLM tokens:** Pure static analysis of Markdown links, inline code, and path tokens (ignoring fenced code blocks, URLs, flags, and versions).
- **Zero runtime dependencies:** Python 3.11+ standard library only.
- **Fast CI & git hook integration:** Exits `1` on `dead-path` errors, `0` on warnings or clean repos.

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
```

Install a git pre-commit hook:

```bash
agents-lint init
```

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

## Example (Before & After)

Suppose a refactor moved a module, leaving a stale path in `AGENTS.md`:

```console
$ agents-lint check
AGENTS.md:11: error[dead-path]: 'src/old_module.py' does not exist
$ echo $?
1
```

Update `AGENTS.md` to reference the new module path, then re-run:

```console
$ agents-lint check
$ echo $?
0
```

## Agent Skill & Slash-Command Setup

This repository includes [skills/agents-lint/SKILL.md](skills/agents-lint/SKILL.md), which teaches coding agents to run `agents-lint check`, trace moved/renamed files, and repair stale `AGENTS.md` / `CLAUDE.md` references automatically.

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
