"""Tests for SARIF v2.1.0 output and CLI integration."""

import json
from pathlib import Path

import pytest

from agents_lint.checker import Diagnostic
from agents_lint.cli import main
from agents_lint.sarif import SARIF_SCHEMA, SARIF_VERSION, to_sarif


def test_sarif_structure_rules_and_all_diagnostic_types(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nested = tmp_path / "packages" / "sub"
    nested.mkdir(parents=True)
    (tmp_path / "AGENTS.md").write_text(
        "Missing `src/missing.py` and `npm run nope`.\nline\nline\n",
        encoding="utf-8",
    )
    (nested / "CLAUDE.md").write_text("Missing `local_ghost.py`.\n", encoding="utf-8")

    assert main(["check", "--max-lines", "2", "--sarif", str(tmp_path)]) == 1
    payload = json.loads(capsys.readouterr().out)

    assert payload["$schema"] == SARIF_SCHEMA
    assert payload["version"] == SARIF_VERSION
    assert len(payload["runs"]) == 1

    run = payload["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "agents-lint"
    rules = {r["id"]: r for r in driver["rules"]}
    assert set(rules) == {"dead-path", "stale-command", "context-bloat"}
    assert rules["dead-path"]["defaultConfiguration"]["level"] == "error"
    assert rules["stale-command"]["defaultConfiguration"]["level"] == "error"
    assert rules["context-bloat"]["defaultConfiguration"]["level"] == "warning"
    for rule in rules.values():
        assert rule["shortDescription"]["text"]

    results = run["results"]
    assert [r["ruleId"] for r in results] == [
        "context-bloat",
        "dead-path",
        "stale-command",
        "dead-path",
    ]
    for result in results:
        assert result["ruleId"] in rules
        phys = result["locations"][0]["physicalLocation"]
        uri = phys["artifactLocation"]["uri"]
        assert "\\" not in uri
        assert phys["region"]["startLine"] >= 1

    assert results[0]["level"] == "warning"
    assert results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 1
    assert results[3]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "packages/sub/CLAUDE.md"


def test_sarif_clamps_non_positive_line_to_one(tmp_path: Path) -> None:
    diag = Diagnostic(tmp_path / "AGENTS.md", 0, "warning", "context-bloat", "too long")
    sarif = to_sarif([diag], tmp_path)
    region = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]
    assert region["startLine"] == 1


def test_cli_sarif_clean_warning_only_and_mutual_exclusion(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "AGENTS.md").write_text("# clean\n", encoding="utf-8")
    assert main(["check", "--sarif", str(tmp_path)]) == 0
    clean = json.loads(capsys.readouterr().out)
    assert clean["runs"][0]["results"] == []

    (tmp_path / "AGENTS.md").write_text("a\nb\nc\n", encoding="utf-8")
    assert main(["check", "--max-lines", "2", "--sarif", str(tmp_path)]) == 0
    warn = json.loads(capsys.readouterr().out)
    assert len(warn["runs"][0]["results"]) == 1
    assert warn["runs"][0]["results"][0]["ruleId"] == "context-bloat"
    assert warn["runs"][0]["results"][0]["level"] == "warning"

    with pytest.raises(SystemExit) as exc_info:
        main(["check", "--json", "--sarif", str(tmp_path)])
    assert exc_info.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_cli_sarif_file_preserves_stdout_and_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sarif_out = tmp_path / "reports" / "agents-lint.sarif"
    agents_md = tmp_path / "AGENTS.md"

    agents_md.write_text("a\nb\nc\n", encoding="utf-8")
    assert main(["check", "--max-lines", "2", "--sarif-file", str(sarif_out), str(tmp_path)]) == 0
    stdout = capsys.readouterr().out
    assert "AGENTS.md:1: warning[context-bloat]: 3 lines exceeds limit of 2" in stdout
    assert sarif_out.is_file()
    warn_sarif = json.loads(sarif_out.read_text(encoding="utf-8"))
    assert warn_sarif["runs"][0]["results"][0]["ruleId"] == "context-bloat"

    agents_md.write_text("Broken `missing.py`.\n", encoding="utf-8")
    assert main(["check", "--sarif-file", str(sarif_out), str(tmp_path)]) == 1
    stdout = capsys.readouterr().out
    assert "AGENTS.md:1: error[dead-path]: 'missing.py' does not exist" in stdout
    err_sarif = json.loads(sarif_out.read_text(encoding="utf-8"))
    assert err_sarif["runs"][0]["results"][0]["ruleId"] == "dead-path"
    assert err_sarif["runs"][0]["results"][0]["level"] == "error"
