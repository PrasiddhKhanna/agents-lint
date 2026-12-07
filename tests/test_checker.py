"""Tests for agents_lint.checker and agents_lint.cli."""

from pathlib import Path
import subprocess
import sys

import pytest

from agents_lint.checker import check_repo
from agents_lint.cli import main


def test_dead_path_root_and_parent_relative(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    nested = tmp_path / "packages" / "sub"
    nested.mkdir(parents=True)
    (nested / "helper.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# readme\n", encoding="utf-8")

    (tmp_path / "AGENTS.md").write_text(
        "Use `src/app.py` and `src/`.\n"
        "Missing `src/missing.py`, `missing_dir/`, and `README.md/`.\n",
        encoding="utf-8",
    )
    (nested / "CLAUDE.md").write_text(
        "Local `helper.py` and root `src/app.py`.\n"
        "Missing `nope.py`.\n",
        encoding="utf-8",
    )

    formatted = [d.format(tmp_path) for d in check_repo(tmp_path)]
    assert formatted == [
        "AGENTS.md:2: error[dead-path]: 'src/missing.py' does not exist",
        "AGENTS.md:2: error[dead-path]: 'missing_dir/' does not exist",
        "AGENTS.md:2: error[dead-path]: 'README.md/' does not exist",
        "packages/sub/CLAUDE.md:2: error[dead-path]: 'nope.py' does not exist",
    ]


def test_glob_patterns(tmp_path: Path) -> None:
    rules_dir = tmp_path / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "style.md").write_text("# style\n", encoding="utf-8")
    deep_dir = tmp_path / "src" / "pkg"
    deep_dir.mkdir(parents=True)
    (deep_dir / "mod.py").write_text("x = 1\n", encoding="utf-8")

    (tmp_path / "AGENTS.md").write_text(
        "Rules: `.claude/rules/*.md` and `src/**/*.py`.\n"
        "Missing: `docs/*.md` and `lib/**/*.py`.\n",
        encoding="utf-8",
    )

    formatted = [d.format(tmp_path) for d in check_repo(tmp_path)]
    assert formatted == [
        "AGENTS.md:2: error[dead-path]: 'docs/*.md' does not exist",
        "AGENTS.md:2: error[dead-path]: 'lib/**/*.py' does not exist",
    ]


def test_context_bloat_limits(tmp_path: Path) -> None:
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("\n".join(["just prose"] * 300) + "\n", encoding="utf-8")
    assert check_repo(tmp_path) == []

    agents_md.write_text("\n".join(["just prose"] * 301) + "\n", encoding="utf-8")
    formatted = [d.format(tmp_path) for d in check_repo(tmp_path)]
    assert formatted == [
        "AGENTS.md:1: warning[context-bloat]: 301 lines exceeds limit of 300"
    ]

    custom = [d.format(tmp_path) for d in check_repo(tmp_path, max_lines=10)]
    assert custom == [
        "AGENTS.md:1: warning[context-bloat]: 301 lines exceeds limit of 10"
    ]


def test_cli_check_exit_codes_and_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.py").write_text("pass\n", encoding="utf-8")
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("See `src/ok.py`.\n", encoding="utf-8")

    assert main(["check", str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""

    # Warnings-only still exits 0
    agents_md.write_text("See `src/ok.py`.\n" + "line\n" * 300, encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "AGENTS.md:1: warning[context-bloat]: 301 lines exceeds limit of 300" in out

    # Custom --max-lines triggers warning on shorter file
    agents_md.write_text("a\nb\nc\n", encoding="utf-8")
    assert main(["check", "--max-lines", "2", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "AGENTS.md:1: warning[context-bloat]: 3 lines exceeds limit of 2" in out

    # Errors exit 1
    agents_md.write_text("Broken `src/missing.py`.\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "AGENTS.md:1: error[dead-path]: 'src/missing.py' does not exist" in out


def test_cli_module_subprocess(tmp_path: Path) -> None:
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("# empty\n", encoding="utf-8")
    clean = subprocess.run(
        [sys.executable, "-m", "agents_lint.cli", "check", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert clean.returncode == 0

    agents_md.write_text("Missing `ghost.py`.\n", encoding="utf-8")
    broken = subprocess.run(
        [sys.executable, "-m", "agents_lint.cli", "check", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert broken.returncode == 1
    assert "error[dead-path]: 'ghost.py' does not exist" in broken.stdout


def test_cli_init_hook_lifecycle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Fails when .git is missing
    assert main(["init", str(tmp_path)]) == 1
    assert ".git not found" in capsys.readouterr().err

    (tmp_path / ".git").mkdir()
    assert main(["init", str(tmp_path)]) == 0
    capsys.readouterr()

    hook_path = tmp_path / ".git" / "hooks" / "pre-commit"
    raw = hook_path.read_bytes()
    assert b"\r\n" not in raw
    content = raw.decode("utf-8")
    assert content.startswith("#!/bin/sh\n")
    assert "agents-lint check" in content
    assert "python -m agents_lint.cli check" in content

    # Idempotent re-run does not duplicate
    assert main(["init", str(tmp_path)]) == 0
    capsys.readouterr()
    assert hook_path.read_text(encoding="utf-8") == content

    # Preserves existing pre-commit hook and appends check
    hook_path.write_text("#!/bin/sh\necho existing\n", encoding="utf-8", newline="\n")
    assert main(["init", str(tmp_path)]) == 0
    capsys.readouterr()
    updated = hook_path.read_text(encoding="utf-8")
    assert updated.startswith("#!/bin/sh\necho existing\n")
    assert "agents-lint check" in updated
    assert "python -m agents_lint.cli check" in updated
