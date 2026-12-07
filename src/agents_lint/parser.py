"""Extract candidate file and folder paths with line numbers from Markdown."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CODE_RE = re.compile(r"`([^`]+)`")
TITLE_RE = re.compile(r'^(\S+)\s+["\']')
VERSION_RE = re.compile(r"^[~^<>=!]*v?\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.-]+|\+)?$", re.I)
DOMAIN_RE = re.compile(r"^(?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|dev|ai|edu|gov|co)(?:/|$)", re.I)
LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")
PATH_CHARS_RE = re.compile(r"^[A-Za-z0-9._*/-]+$")
FILENAME_RE = re.compile(r"^\.?[A-Za-z0-9_*-][A-Za-z0-9._*-]*\.([A-Za-z][A-Za-z0-9]{0,5})$")
PROSE_PAIR_RE = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9-]+$")
STRIP_CHARS = "\"'()[]{}<>,;:!?"
URL_PREFIXES = ("-", "#", "mailto:", "tel:", "www.", "data:")
DOTFILES = frozenset(
    ".cursorrules .gitignore .dockerignore .editorconfig .env .python-version".split()
)
EXTENSIONS = frozenset(
    "py md txt json toml yaml yml js ts tsx jsx sh bash ps1 html css scss sql "
    "rs go java c h cpp hpp rb php xml ini cfg conf lock csv svg png jpg pdf".split()
)


@dataclass(frozen=True)
class PathRef:
    path: str
    line: int


def _clean_candidate(raw: str, *, explicit: bool) -> str | None:
    token = raw.strip()
    if not token or any(ch.isspace() for ch in token):
        return None
    if explicit:
        token = token.strip("<>")
    else:
        token = token.strip(STRIP_CHARS)
        while token.startswith("*") and token.endswith("*") and len(token) > 2:
            token = token[1:-1]
        token = token.rstrip(".")
    if token.startswith(URL_PREFIXES) or "://" in token or "//" in token or DOMAIN_RE.match(token):
        return None
    token = LINE_SUFFIX_RE.sub("", token.split("#", 1)[0].split("?", 1)[0]).removeprefix("./")
    if not token or VERSION_RE.match(token) or not PATH_CHARS_RE.match(token):
        return None
    if "/" in token:
        return None if token.startswith("/") or (not explicit and PROSE_PAIR_RE.match(token)) else token
    if token in DOTFILES:
        return token
    match = FILENAME_RE.match(token)
    return token if match and match.group(1).lower() in EXTENSIONS else None


def extract_paths(text: str) -> list[PathRef]:
    """Return candidate file/folder PathRefs with 1-based line numbers."""
    refs: list[PathRef] = []
    fence: tuple[str, int] | None = None

    for lineno, line in enumerate(text.splitlines(), start=1):
        if fence is not None:
            if re.match(rf"^\s*{re.escape(fence[0])}{{{fence[1]},}}\s*$", line):
                fence = None
            continue
        m_fence = FENCE_RE.match(line)
        if m_fence and not (m_fence.group(1)[0] == "`" and "`" in line[m_fence.end() :]):
            fence = (m_fence.group(1)[0], len(m_fence.group(1)))
            continue

        candidates: list[tuple[str, bool]] = []
        for m in LINK_RE.finditer(line):
            target = m.group(1).strip()
            titled = TITLE_RE.match(target)
            candidates.append((titled.group(1) if titled else target, True))
        rest = LINK_RE.sub(" ", line)
        candidates.extend((m.group(1), True) for m in CODE_RE.finditer(rest))
        candidates.extend((tok, False) for tok in CODE_RE.sub(" ", rest).split())

        seen: set[str] = set()
        for raw, explicit in candidates:
            cleaned = _clean_candidate(raw, explicit=explicit)
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                refs.append(PathRef(path=cleaned, line=lineno))
    return refs


def parse_file(path: Path) -> list[PathRef]:
    """Read a Markdown file and extract candidate paths."""
    return extract_paths(Path(path).read_text(encoding="utf-8"))
