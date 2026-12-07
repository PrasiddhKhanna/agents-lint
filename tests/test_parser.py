"""Tests for agents_lint.parser and agents_lint.discovery."""

from pathlib import Path

from agents_lint.discovery import discover_agent_files
from agents_lint.parser import PathRef, extract_paths, parse_file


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
    assert "src/agents_lint/parser.py" in paths
    assert "src/agents_lint/checker.py" in paths
    assert "src/agents_lint/cli.py" in paths
    assert "AGENTS.md" in paths
    assert "CLAUDE.md" in paths
    assert ".cursorrules" in paths
    assert ".claude/rules/*.md" in paths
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
