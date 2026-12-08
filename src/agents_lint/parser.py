"""Extract candidate paths and commands with line numbers from Markdown."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
import re

from agents_lint.commands import CommandRef, LINE_SUFFIX_RE, PATH_CHARS_RE, parse_command

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CODE_RE = re.compile(r"`([^`]+)`")
VERSION_RE = re.compile(r"^[~^<>=!]*v?\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.-]+|\+)?$", re.I)
DOMAIN_RE = re.compile(r"^(?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|dev|ai|edu|gov|co)(?:/|$)", re.I)
FILENAME_RE = re.compile(r"^\.?[A-Za-z0-9_*-][A-Za-z0-9._*-]*\.([A-Za-z][A-Za-z0-9]{0,5})$")
DOTFILES = frozenset(".cursorrules .gitignore .dockerignore .editorconfig .env .python-version".split())
EXTENSIONS = frozenset("py md txt json toml yaml yml js ts tsx jsx sh bash ps1 html css scss sql rs go java c h cpp hpp rb php xml ini cfg conf lock csv svg png jpg pdf".split())

@dataclass(frozen=True)
class PathRef:
    path: str
    line: int

def _iter_lines(text: str) -> Iterator[tuple[int, str]]:
    fence: tuple[str, int] | None = None
    for lineno, line in enumerate(text.splitlines(), start=1):
        if fence is not None:
            if re.match(rf"^\s*{re.escape(fence[0])}{{{fence[1]},}}\s*$", line):
                fence = None
            continue
        if (m := FENCE_RE.match(line)) and not (m.group(1)[0] == "`" and "`" in line[m.end() :]):
            fence = (m.group(1)[0], len(m.group(1)))
            continue
        yield lineno, line

def _clean_candidate(raw: str, *, explicit: bool) -> str | None:
    token = raw.strip()
    if not token or any(ch.isspace() for ch in token):
        return None
    token = token.strip("<>") if explicit else token.strip("\"'()[]{}<>,;:!?")
    while not explicit and token.startswith("*") and token.endswith("*") and len(token) > 2:
        token = token[1:-1]
    token = token if explicit else token.rstrip(".")
    if token.startswith(("-", "#", "mailto:", "tel:", "www.", "data:")) or "://" in token or "//" in token or DOMAIN_RE.match(token):
        return None
    token = LINE_SUFFIX_RE.sub("", token.split("#", 1)[0].split("?", 1)[0]).removeprefix("./")
    if not token or VERSION_RE.match(token) or not PATH_CHARS_RE.match(token):
        return None
    if "/" in token:
        return None if token.startswith("/") or (not explicit and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9-]+", token)) else token
    return token if token in DOTFILES or ((m := FILENAME_RE.match(token)) and m.group(1).lower() in EXTENSIONS) else None

def extract_paths(text: str) -> list[PathRef]:
    """Return candidate file/folder PathRefs with 1-based line numbers."""
    refs: list[PathRef] = []
    for lineno, line in _iter_lines(text):
        rest = LINK_RE.sub(" ", line)
        cands = [(m_t.group(1) if (m_t := re.match(r'^(\S+)\s+["\']', t := m.group(1).strip())) else t, True) for m in LINK_RE.finditer(line)]
        cands += [(m.group(1), True) for m in CODE_RE.finditer(rest)] + [(tok, False) for tok in CODE_RE.sub(" ", rest).split()]
        found = dict.fromkeys(c for raw, exp in cands if (c := _clean_candidate(raw, explicit=exp)))
        refs.extend(PathRef(path=p, line=lineno) for p in found)
    return refs

def extract_commands(text: str) -> list[CommandRef]:
    """Return candidate CommandRefs from inline backtick spans."""
    cmds: dict[tuple[int, str, str, str], CommandRef] = {}
    for lineno, line in _iter_lines(text):
        for m in CODE_RE.finditer(LINK_RE.sub(" ", line)):
            if cmd := parse_command(m.group(1), lineno):
                cmds.setdefault((lineno, cmd.kind, cmd.workspace, cmd.target), cmd)
    return list(cmds.values())

def parse_file(path: Path) -> list[PathRef]:
    """Read a Markdown file and extract candidate paths."""
    return extract_paths(Path(path).read_text(encoding="utf-8"))
