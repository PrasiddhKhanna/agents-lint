---
name: agents-lint
description: Run agents-lint to detect and fix dead file paths, stale commands, and context bloat in AGENTS.md and CLAUDE.md.
---

# Fix Agent Context Drift with `agents-lint`

Use this skill whenever `agents-lint` reports stale paths, stale commands, or context bloat, or before wrapping up repository changes that rename, move, or delete files or scripts.

## Workflow

1. **Run the linter** from the repository root (add `--json` for machine-readable output):

```bash
agents-lint check
agents-lint check --json
```

If `agents-lint` is not installed globally, run `python -m uv run agents-lint check` or `python -m agents_lint.cli check`.

2. **Auto-fix moved or renamed `dead-path` references** when paths moved cleanly:

```bash
agents-lint fix
```

`agents-lint fix` resolves unique basename and close filename matches in-place and reports any ambiguous or deleted paths as `unresolvable`.

3. **Inspect remaining diagnostics**. Errors follow this format:

```text
AGENTS.md:12: error[dead-path]: 'src/old_module.py' does not exist
AGENTS.md:14: error[stale-command]: 'npm run old-build' target 'old-build' not found
```

4. **Resolve remaining `error[dead-path]` and `error[stale-command]` entries**:
   - Locate where a deleted or ambiguous path moved (for example with `git log --follow`, `git status`, or workspace file search) and update or remove the reference.
   - For `stale-command`, verify the target in `package.json`, `pyproject.toml`, `Makefile`, or on disk (`./scripts/...`) and update the instruction file to match the active script/target.
   - Never create dummy files or dummy scripts just to silence a diagnostic.

5. **Resolve `warning[context-bloat]`** (when present):
   - Trim redundant prose or move verbose reference details out of the main instruction file without dropping essential rules.

6. **Verify the fix** by re-running the linter and confirming exit code `0` with zero errors:

```bash
agents-lint check
```
