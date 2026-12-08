"""Tests for agents_lint.parser and agents_lint.discovery."""

from pathlib import Path

from agents_lint.discovery import discover_agent_files
from agents_lint.parser import CommandRef, PathRef, extract_commands, extract_paths, parse_file


def test_extracts_paths_and_line_numbers() -> None:
    md = (
        "# Architecture\n"
        "See `src/agents_lint/parser.py` and [docs](docs/guide.md#intro).\n"
        "Config lives in AGENTS.md, .cursorrules, and .claude/rules/*.md.\n"
        "Run tests inside tests/ or ./src/app.py:42.\n"
    )
    refs = extract_paths(md)
    assert refs == [
        PathRef("docs/guide.md", 2),
        PathRef("src/agents_lint/parser.py", 2),
        PathRef("AGENTS.md", 3),
        PathRef(".cursorrules", 3),
        PathRef(".claude/rules/*.md", 3),
        PathRef("tests/", 4),
        PathRef("src/app.py", 4),
    ]


def test_ignores_urls_domains_and_anchors() -> None:
    md = (
        "Visit https://example.com/src/app.py or http://localhost:8000/api.\n"
        "Email mailto:dev@example.com or check [site](https://github.com/org/repo/blob/main/a.py).\n"
        "Also skip www.example.com/docs/index.html, github.com/org/repo, and [top](#overview).\n"
    )
    assert extract_paths(md) == []


def test_ignores_cli_commands_and_flags() -> None:
    md = (
        "Run `python -m uv run pytest --tb=short` before pushing.\n"
        "Use `git commit -m 'fix'` or `agents-lint check` with --verbose and -q.\n"
        "Avoid `-rf` and `--config=pyproject.toml`.\n"
    )
    assert extract_paths(md) == []


def test_ignores_version_numbers() -> None:
    md = (
        "Supports Python 3.11+ and release v1.0.0.\n"
        "Pinned `v2.3.4-beta.1`, `0.1.0`, `>=9.2.0`, and `v1.2.3+build.5`.\n"
    )
    assert extract_paths(md) == []


def test_skips_fenced_code_blocks() -> None:
    md = (
        "Before fence: `src/before.py`\n"
        "```python\n"
        "# src/inside_backticks.py\n"
        "from pathlib import Path\n"
        "```\n"
        "~~~bash\n"
        "cat src/inside_tildes.py\n"
        "~~~\n"
        "After fence: `src/after.py`\n"
    )
    assert extract_paths(md) == [
        PathRef("src/before.py", 1),
        PathRef("src/after.py", 9),
    ]


def test_ignores_prose_slash_pairs_and_abbreviations() -> None:
    md = (
        "Extracts file/folder paths (e.g. read/write, and/or) via os.path or re.compile.\n"
        "Explicit backtick path `bin/deploy` still counts.\n"
    )
    assert extract_paths(md) == [PathRef("bin/deploy", 2)]


def test_parse_repo_agents_md() -> None:
    agents_md = Path(__file__).resolve().parents[1] / "AGENTS.md"
    refs = parse_file(agents_md)
    paths = [r.path for r in refs]
    assert "src/agents_lint/" in paths
    assert "src/agents_lint/discovery.py" in paths
    assert "src/agents_lint/commands.py" in paths
    assert "src/agents_lint/parser.py" in paths
    assert "src/agents_lint/checker.py" in paths
    assert "src/agents_lint/fixer.py" in paths
    assert "src/agents_lint/cli.py" in paths
    assert "tests/" in paths
    assert "3.11+" not in paths
    assert "file/folder" not in paths


def test_discover_agent_files(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("# root", encoding="utf-8")
    (tmp_path / ".cursorrules").write_text("rules", encoding="utf-8")
    nested = tmp_path / "packages" / "sub"
    nested.mkdir(parents=True)
    (nested / "CLAUDE.md").write_text("# sub", encoding="utf-8")

    rules_dir = tmp_path / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "style.md").write_text("# style", encoding="utf-8")
    (rules_dir / "notes.txt").write_text("ignored non-md", encoding="utf-8")

    ignored = tmp_path / ".venv" / "lib"
    ignored.mkdir(parents=True)
    (ignored / "AGENTS.md").write_text("should be ignored", encoding="utf-8")

    found = discover_agent_files(tmp_path)
    expected = sorted(
        [
            tmp_path / "AGENTS.md",
            tmp_path / ".cursorrules",
            nested / "CLAUDE.md",
            rules_dir / "style.md",
        ]
    )
    assert found == expected
    assert discover_agent_files(tmp_path / "missing") == []



def test_extract_commands_package_managers() -> None:
    md = (
        "Run `npm run build` or `npm run-script lint -- --fix` and `npm install`.\n"
        "Use `yarn test`, `yarn run dev`, `yarn install`, and `yarn add lodash`.\n"
        "Use `pnpm format`, `pnpm run check`, `pnpm dlx prettier`, and `pnpm exec vitest`.\n"
    )
    assert extract_commands(md) == [
        CommandRef("npm", "build", "npm run build", 1),
        CommandRef("npm", "lint", "npm run lint", 1),
        CommandRef("npm", "test", "yarn test", 2),
        CommandRef("npm", "dev", "yarn run dev", 2),
        CommandRef("npm", "format", "pnpm format", 3),
        CommandRef("npm", "check", "pnpm run check", 3),
    ]


def test_extract_commands_uv_make_and_scripts() -> None:
    md = (
        "Run `uv run pytest` or `uv run --with ruff ruff`.\n"
        "Run `uv run -p 3.11 python scripts/task.py` or `uv run ./bin/tool.sh`.\n"
        "Run `make build`, `make -C sub ENV=prod test`, `make test`, and `./scripts/foo.sh --dry-run`.\n"
        "Line ref `./src/app.py:42` is not a command.\n"
        "```bash\n"
        "`npm run fake`\n"
        "./scripts/ignored.sh\n"
        "```\n"
    )
    assert extract_commands(md) == [
        CommandRef("uv", "pytest", "uv run pytest", 1),
        CommandRef("uv", "ruff", "uv run ruff", 1),
        CommandRef("script", "scripts/task.py", "uv run scripts/task.py", 2),
        CommandRef("script", "bin/tool.sh", "uv run ./bin/tool.sh", 2),
        CommandRef("make", "build", "make build", 3),
        CommandRef("make", "test", "make test", 3),
        CommandRef("script", "scripts/foo.sh", "./scripts/foo.sh", 3),
    ]



def test_extract_commands_uv_flags_and_python_m() -> None:
    md = (
        "Run `uv run --from ruff --with pytest --python 3.11 --project . --package app ruff check`.\n"
        "Skip `uv run python -m mypkg.cli` and `uv run python3 -u -m http.server`.\n"
        "Keep `uv run -p 3.11 python scripts/task.py`.\n"
    )
    assert extract_commands(md) == [
        CommandRef("uv", "ruff", "uv run ruff", 1),
        CommandRef("script", "scripts/task.py", "uv run scripts/task.py", 3),
    ]


def test_extract_commands_workspace_filters() -> None:
    md = (
        "Build `pnpm --filter web build`, `pnpm --filter @scope/app dev`, and `pnpm -F web run test`.\n"
        "Lint `pnpm --filter=web lint`, `yarn workspace web build`, and `npm --filter api run build`.\n"
        "Skip `pnpm --filter web install` and `yarn workspace web add lodash`.\n"
    )
    assert extract_commands(md) == [
        CommandRef("npm", "build", "pnpm --filter web build", 1, "web"),
        CommandRef("npm", "dev", "pnpm --filter @scope/app dev", 1, "@scope/app"),
        CommandRef("npm", "test", "pnpm --filter web run test", 1, "web"),
        CommandRef("npm", "lint", "pnpm --filter web lint", 2, "web"),
        CommandRef("npm", "build", "yarn workspace web build", 2, "web"),
        CommandRef("npm", "build", "npm --filter api run build", 2, "api"),
    ]
