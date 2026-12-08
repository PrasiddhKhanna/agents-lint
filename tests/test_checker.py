"""Tests for agents_lint.checker and agents_lint.cli."""

import json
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



def test_stale_command_package_json(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"build": "vite build", "test": "vitest"}}),
        encoding="utf-8",
    )
    (tmp_path / "AGENTS.md").write_text(
        "Valid: `npm run build`, `yarn test`, `pnpm build`, `yarn install`.\n"
        "Stale: `npm run missing`, `yarn lint`, `pnpm deploy`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'npm run missing' target 'missing' not found",
        "AGENTS.md:2: error[stale-command]: 'yarn lint' target 'lint' not found",
        "AGENTS.md:2: error[stale-command]: 'pnpm deploy' target 'deploy' not found",
    ]


def test_stale_command_uv_pyproject(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\n'
        'dependencies = ["my_pkg>=1.0"]\n'
        '[project.optional-dependencies]\ndocs = ["mkdocs"]\n'
        '[project.scripts]\nmy-cli = "demo:main"\n'
        '[tool.uv.scripts]\nfmt = "ruff format"\n'
        '[dependency-groups]\ndev = ["pytest>=9.0", {include-group = "base"}]\n',
        encoding="utf-8",
    )
    (tmp_path / "AGENTS.md").write_text(
        "Valid: `uv run my-cli`, `uv run fmt`, `uv run my-pkg`, `uv run mkdocs`, `uv run pytest`.\n"
        "Stale: `uv run missing-tool`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'uv run missing-tool' target 'missing-tool' not found",
    ]


def test_stale_command_makefile_and_scripts(tmp_path: Path) -> None:
    (tmp_path / "Makefile").write_text(
        ".PHONY: all clean\nVAR := 1\nbuild test: deps\n\techo ok\nlint:\n\techo lint\n$(OBJ):\n\techo obj\n",
        encoding="utf-8",
    )
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    nested = tmp_path / "packages" / "sub"
    nested.mkdir(parents=True)
    (nested / "local.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    (tmp_path / "AGENTS.md").write_text(
        "Valid: `make build`, `make test`, `make lint`, `./scripts/run.sh`, `uv run scripts/run.sh`.\n"
        "Stale: `make .PHONY`, `make missing`, `./scripts/missing.sh`.\n",
        encoding="utf-8",
    )
    (nested / "CLAUDE.md").write_text(
        "Local `./local.sh` and root `make build`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'make .PHONY' target '.PHONY' not found",
        "AGENTS.md:2: error[stale-command]: 'make missing' target 'missing' not found",
        "AGENTS.md:2: error[stale-command]: './scripts/missing.sh' does not exist",
    ]


def test_cli_fix_resolves_unique_and_close_matches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "src" / "utils").mkdir(parents=True)
    (tmp_path / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "parser.py").write_text("x = 2\n", encoding="utf-8")
    (tmp_path / "my_app.py").write_text("x = 3\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# guide\n", encoding="utf-8")

    # Ignored directories must not pollute fix candidates
    for ignored in (".git", ".venv", "node_modules"):
        d = tmp_path / ignored
        d.mkdir()
        (d / "app.py").write_text("ignored\n", encoding="utf-8")
        (d / "ghost.py").write_text("ignored\n", encoding="utf-8")

    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text(
        "Keep `my_app.py` and fix `old/app.py:42` and `old/utils/`.\n"
        "Typo `src/parsr.py` and [guide](old/guide.md#intro).\n",
        encoding="utf-8",
        newline="\n",
    )

    assert main(["fix", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "fixed AGENTS.md:1: 'old/app.py' -> 'src/app.py'" in out
    assert "fixed AGENTS.md:1: 'old/utils/' -> 'src/utils/'" in out
    assert "fixed AGENTS.md:2: 'src/parsr.py' -> 'src/parser.py'" in out
    assert "fixed AGENTS.md:2: 'old/guide.md' -> 'docs/guide.md'" in out

    fixed_text = agents_md.read_text(encoding="utf-8")
    assert fixed_text == (
        "Keep `my_app.py` and fix `src/app.py:42` and `src/utils/`.\n"
        "Typo `src/parser.py` and [guide](docs/guide.md#intro).\n"
    )
    assert main(["check", str(tmp_path)]) == 0


def test_cli_fix_unresolvable_cases(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "dup.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "mod_a.py").write_text("1\n", encoding="utf-8")
    (tmp_path / "mod_b.py").write_text("2\n", encoding="utf-8")

    original = "Ambiguous `old/dup.py`, tie `mod_c.py`, glob `docs/*.md`, missing `totally_gone.py`.\n"
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text(original, encoding="utf-8")

    assert main(["fix", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "unresolvable AGENTS.md:1: 'old/dup.py'" in out
    assert "unresolvable AGENTS.md:1: 'mod_c.py'" in out
    assert "unresolvable AGENTS.md:1: 'docs/*.md'" in out
    assert "unresolvable AGENTS.md:1: 'totally_gone.py'" in out
    assert agents_md.read_text(encoding="utf-8") == original


def test_cli_check_json_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.py").write_text("pass\n", encoding="utf-8")
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("See `src/ok.py`.\n", encoding="utf-8")

    assert main(["check", "--json", str(tmp_path)]) == 0
    clean = json.loads(capsys.readouterr().out)
    assert clean == {"status": "pass", "summary": {"errors": 0, "warnings": 0}, "diagnostics": []}

    agents_md.write_text("See `src/ok.py`.\n" + "line\n" * 3, encoding="utf-8")
    assert main(["check", "--max-lines", "2", "--json", str(tmp_path)]) == 0
    warn_only = json.loads(capsys.readouterr().out)
    assert warn_only["status"] == "pass"
    assert warn_only["summary"] == {"errors": 0, "warnings": 1}

    agents_md.write_text("Broken `missing.py` and `npm run nope`.\nline\nline\n", encoding="utf-8")
    assert main(["check", "--max-lines", "2", "--json", str(tmp_path)]) == 1
    failed = json.loads(capsys.readouterr().out)
    assert failed["status"] == "fail"
    assert failed["summary"] == {"errors": 2, "warnings": 1}
    assert len(failed["diagnostics"]) == 3
    for diag in failed["diagnostics"]:
        assert set(diag) == {"file", "line", "severity", "code", "message"}
    assert [d["code"] for d in failed["diagnostics"]] == ["context-bloat", "dead-path", "stale-command"]



def test_stale_command_uv_dev_dependencies_and_python_m(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.uv]\ndev-dependencies = ["ruff", "pytest"]\n\n'
        '[project.scripts]\nmycli = "mypkg.cli:main"\n',
        encoding="utf-8",
    )
    (tmp_path / "AGENTS.md").write_text(
        "Pass: `uv run --with ruff ruff check`, `uv run pytest -k 'not slow'`, `uv run python -m mypkg.cli`, `uv run mycli`.\n"
        "Fail: `uv run ghost`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'uv run ghost' target 'ghost' not found",
    ]


def test_stale_command_monorepo_workspaces(tmp_path: Path) -> None:
    # Without workspace config, workspace-filtered commands are skipped cleanly
    (tmp_path / "package.json").write_text(json.dumps({"name": "root", "scripts": {"lint": "eslint ."}}), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(
        "Unconfigured: `pnpm --filter web build`, `yarn workspace web build`, `pnpm --filter webb build`.\n",
        encoding="utf-8",
    )
    assert check_repo(tmp_path) == []

    # With package.json workspaces configured, validate workspace package & script
    web_dir = tmp_path / "packages" / "web"
    web_dir.mkdir(parents=True)
    (web_dir / "package.json").write_text(json.dumps({"name": "@scope/web", "scripts": {"build": "vite build"}}), encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({"name": "root", "workspaces": ["packages/*"]}), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(
        "Pass: `pnpm --filter web build`, `pnpm --filter @scope/web build`, `yarn workspace web build`.\n"
        "Fail: `pnpm --filter webb build` and `pnpm --filter web missing`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'pnpm --filter webb build' target 'build' not found",
        "AGENTS.md:2: error[stale-command]: 'pnpm --filter web missing' target 'missing' not found",
    ]

    # With pnpm-workspace.yaml configured (and negation), validate apps/*
    (tmp_path / "package.json").write_text(json.dumps({"name": "root"}), encoding="utf-8")
    (tmp_path / "pnpm-workspace.yaml").write_text("packages:\n  - 'apps/*'\n  - '!apps/ignored'\n", encoding="utf-8")
    app_dir = tmp_path / "apps" / "api"
    ignored_dir = tmp_path / "apps" / "ignored"
    app_dir.mkdir(parents=True)
    ignored_dir.mkdir(parents=True)
    (app_dir / "package.json").write_text(json.dumps({"name": "api", "scripts": {"dev": "tsx watch"}}), encoding="utf-8")
    (ignored_dir / "package.json").write_text(json.dumps({"name": "ignored", "scripts": {"dev": "nope"}}), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(
        "Pass: `pnpm --filter api dev`.\nFail: `pnpm --filter ignored dev`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'pnpm --filter ignored dev' target 'dev' not found",
    ]


def test_stale_command_makefile_includes_and_cycles(tmp_path: Path) -> None:
    inc_dir = tmp_path / "make-includes"
    inc_dir.mkdir()
    (inc_dir / "extra.mk").write_text("-include cycle.mk\ndeploy:\n\techo deploy\n", encoding="utf-8")
    (inc_dir / "cycle.mk").write_text("include extra.mk\nfmt:\n\techo fmt\n", encoding="utf-8")
    (tmp_path / "Makefile").write_text(
        "include make-includes/extra.mk\n-include make-includes/*.mk\n-include missing.mk\nbuild:\n\techo build\n",
        encoding="utf-8",
    )
    (tmp_path / "AGENTS.md").write_text(
        "Pass: `make build`, `make deploy`, `make fmt`.\nFail: `make nonexistent`.\n",
        encoding="utf-8",
    )
    assert [d.format(tmp_path) for d in check_repo(tmp_path)] == [
        "AGENTS.md:2: error[stale-command]: 'make nonexistent' target 'nonexistent' not found",
    ]
