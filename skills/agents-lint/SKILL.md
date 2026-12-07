---
name: agents-lint
description: Run agents-lint to detect and fix dead file paths and context bloat in AGENTS.md and CLAUDE.md.
---

# Fix Agent Context Drift with `agents-lint`

Use this skill whenever `agents-lint` reports stale paths or context bloat, or before wrapping up repository changes that rename, move, or delete files.

## Workflow

1. **Run the linter** from the repository root:

```bash
agents-lint check
```

If `agents-lint` is not installed globally, run `python -m uv run agents-lint check` or `python -m agents_lint.cli check`.

2. **Inspect diagnostics**. Dead-path errors follow this format:

```text
AGENTS.md:12: error[dead-path]: 'src/old_module.py' does not exist
```

3. **Resolve each `error[dead-path]`**:
   - Locate where the referenced file or directory moved or whether it was deleted (for example with `git log --follow`, `git status`, or workspace file search).
   - Update the affected instruction file (`AGENTS.md`, `CLAUDE.md`, or `.claude/rules/` markdown files) to point to the current path, or remove the stale reference if the target was intentionally deleted.
   - Never create dummy files just to silence a `dead-path` diagnostic.

4. **Resolve `warning[context-bloat]`** (when present):
   - Trim redundant prose or move verbose reference details out of the main instruction file without dropping essential rules.

5. **Verify the fix** by re-running the linter and confirming exit code `0` with zero `error[dead-path]` diagnostics:

```bash
agents-lint check
```
