"""agents-lint package."""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    from agents_lint.cli import main as cli_main

    return cli_main(argv)
