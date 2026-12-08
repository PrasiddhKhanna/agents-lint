"""Extract candidate paths and commands with line numbers from Markdown."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
import re

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CODE_RE = re.compile(r"`([^`]+)`")
VERSION_RE = re.compile(r"^[~^<>=!]*v?\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.-]+|\+)?$", re.I)
DOMAIN_RE = re.compile(r"^(?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|dev|ai|edu|gov|co)(?:/|$)", re.I)
LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")
PATH_CHARS_RE = re.compile(r"^[A-Za-z0-9._*/-]+$")
FILENAME_RE = re.compile(r"^\.?[A-Za-z0-9_*-][A-Za-z0-9._*-]*\.([A-Za-z][A-Za-z0-9]{0,5})$")
DOTFILES = frozenset(".cursorrules .gitignore .dockerignore .editorconfig .env .python-version".split())
EXTENSIONS = frozenset("py md txt json toml yaml yml js ts tsx jsx sh bash ps1 html css scss sql rs go java c h cpp hpp rb php xml ini cfg conf lock csv svg png jpg pdf".split())
NODE_BUILTINS = frozenset("install i add remove rm uninstall up update upgrade init dlx exec create info list ls outdated audit pack publish login logout config cache link unlink why version workspace workspaces help patch store env setup prune dedupe fetch import licenses set node bin run".split())

@dataclass(frozen=True)
class PathRef:
    path: str
    line: int

@dataclass(frozen=True)
class CommandRef:
    kind: str
    target: str
    raw: str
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

def _first_arg(parts: list[str], val_flags: frozenset[str] = frozenset(), skip_eq: bool = False) -> str | None:
    it = iter(parts)
    for tok in it:
        if tok == "--":
            return next(it, None)
        if tok in val_flags:
            next(it, None)
        elif not (tok.startswith("-") or (skip_eq and "=" in tok)):
            return tok
    return None

def _parse_command(span: str, line: int) -> CommandRef | None:
    parts = span.strip().split()
    if not parts:
        return None
    head, rest = parts[0], parts[1:]
    if head.startswith("./") and len(head) > 2 and not LINE_SUFFIX_RE.search(head):
        rel = head[2:]
        return CommandRef("script", rel, head, line) if PATH_CHARS_RE.match(rel) and not rel.endswith("/") else None
    if head in ("npm", "yarn", "pnpm") and rest:
        has_run = rest[0] in ("run", "run-script") if head == "npm" else rest[0] == "run"
        if (head != "npm" or has_run) and (name := _first_arg(rest[1 if has_run else 0 :])) and (has_run or name not in NODE_BUILTINS):
            return CommandRef("npm", name, f"{head} {'run ' if has_run else ''}{name}", line)
    if head == "uv" and len(rest) >= 2 and rest[0] == "run":
        uv_flags = frozenset({"-p", "--python", "--with", "--extra", "--group", "--directory", "-C"})
        if (name := _first_arg(rest[1:], uv_flags)) in ("python", "python3"):
            name = _first_arg(rest[rest.index(name) + 1 :], uv_flags)
        if name:
            kind = "script" if name.startswith("./") or "/" in name or name.endswith((".py", ".sh")) else "uv"
            return CommandRef(kind, name.removeprefix("./"), f"uv run {name}", line)
    if head == "make" and rest and (name := _first_arg(rest, frozenset({"-C", "-f", "--file", "--makefile", "--directory"}), skip_eq=True)):
        return CommandRef("make", name, f"make {name}", line)
    return None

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
    cmds: dict[tuple[int, str, str], CommandRef] = {}
    for lineno, line in _iter_lines(text):
        for m in CODE_RE.finditer(LINK_RE.sub(" ", line)):
            if cmd := _parse_command(m.group(1), lineno):
                cmds.setdefault((lineno, cmd.kind, cmd.target), cmd)
    return list(cmds.values())

def parse_file(path: Path) -> list[PathRef]:
    """Read a Markdown file and extract candidate paths."""
    return extract_paths(Path(path).read_text(encoding="utf-8"))
