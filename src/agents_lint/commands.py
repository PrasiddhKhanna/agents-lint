"""Parse inline command references and resolve Node/workspace scripts."""

from __future__ import annotations

from dataclasses import dataclass
import glob
import json
from pathlib import Path
import re

LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")
PATH_CHARS_RE = re.compile(r"^[A-Za-z0-9._*/-]+$")
NODE_BUILTINS = frozenset("install i add remove rm uninstall up update upgrade init dlx exec create info list ls outdated audit pack publish login logout config cache link unlink why version workspace workspaces help patch store env setup prune dedupe fetch import licenses set node bin run".split())

@dataclass(frozen=True)
class CommandRef:
    kind: str
    target: str
    raw: str
    line: int
    workspace: str = ""

def _first_arg_idx(parts: list[str], val_flags: frozenset[str] = frozenset(), skip_eq: bool = False) -> tuple[str | None, int]:
    i = 0
    while i < len(parts):
        tok = parts[i]
        if tok == "--":
            return (parts[i + 1], i + 1) if i + 1 < len(parts) else (None, i)
        if tok not in val_flags and not (tok.startswith("-") or (skip_eq and "=" in tok)):
            return tok, i
        i += 2 if tok in val_flags else 1
    return None, len(parts)

def _parse_node(head: str, rest: list[str], line: int) -> CommandRef | None:
    ws, tail, is_yarn_ws, i = "", [], False, 0
    if head == "yarn" and len(rest) >= 3 and rest[0] == "workspace":
        ws, tail, is_yarn_ws = rest[1], rest[2:], True
    else:
        while i < len(rest):
            tok = rest[i]
            if tok in ("--filter", "-F") and i + 1 < len(rest):
                ws, i = rest[i + 1], i + 2
            elif tok.startswith(("--filter=", "-F=")):
                ws, i = tok.split("=", 1)[1], i + 1
            else:
                tail.append(tok)
                i += 1
    if not tail:
        return None
    has_run = tail[0] in ("run", "run-script") if head == "npm" else tail[0] == "run"
    if (head == "npm" and not has_run) or not (name := _first_arg_idx(tail[1 if has_run else 0 :])[0]) or (not has_run and name in NODE_BUILTINS):
        return None
    mid = f"workspace {ws} " if is_yarn_ws else (f"--filter {ws} " if ws else "")
    return CommandRef("npm", name, f"{head} {mid}{'run ' if has_run else ''}{name}", line, ws)

def parse_command(span: str, line: int) -> CommandRef | None:
    """Parse an inline backtick span into a CommandRef if recognized."""
    if not (parts := span.strip().split()):
        return None
    head, rest = parts[0], parts[1:]
    if head.startswith("./") and len(head) > 2 and not LINE_SUFFIX_RE.search(head):
        rel = head[2:]
        return CommandRef("script", rel, head, line) if PATH_CHARS_RE.match(rel) and not rel.endswith("/") else None
    if head in ("npm", "yarn", "pnpm") and rest:
        return _parse_node(head, rest, line)
    if head == "uv" and len(rest) >= 2 and rest[0] == "run":
        uv_flags = frozenset({"-p", "--python", "--with", "--from", "--directory", "-C", "--project", "--package", "--extra", "--group"})
        name, idx = _first_arg_idx(rest[1:], uv_flags)
        if name in ("python", "python3"):
            name = next((t for t in rest[idx + 2 :] if t in ("-m", "-c") or not t.startswith("-")), None)
        if name and name not in ("-m", "-c"):
            kind = "script" if name.startswith("./") or "/" in name or name.endswith((".py", ".sh")) else "uv"
            return CommandRef(kind, name.removeprefix("./"), f"uv run {name}", line)
    if head == "make" and rest and (name := _first_arg_idx(rest, frozenset({"-C", "-f", "--file", "--makefile", "--directory"}), skip_eq=True)[0]):
        return CommandRef("make", name, f"make {name}", line)
    return None

def _read_pkg_json(path: Path) -> dict[str, object]:
    try:
        return data if isinstance(data := json.loads(path.read_text(encoding="utf-8")), dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}

def package_scripts(base: Path) -> set[str]:
    scripts = _read_pkg_json(base / "package.json").get("scripts")
    return {str(k) for k in scripts} if isinstance(scripts, dict) else set()

def _workspace_patterns(base: Path) -> list[str] | None:
    ws = _read_pkg_json(base / "package.json").get("workspaces")
    ws = ws.get("packages") if isinstance(ws, dict) else ws
    if isinstance(ws, list):
        return [str(p) for p in ws if isinstance(p, str)]
    if yml := next((base / n for n in ("pnpm-workspace.yaml", "pnpm-workspace.yml") if (base / n).is_file()), None):
        pats, in_pkgs = [], False
        for raw in yml.read_text(encoding="utf-8").splitlines():
            if ln := re.sub(r"(?:^|\s+)#.*$", "", raw).strip():
                if not raw[0].isspace() and not ln.startswith("-"):
                    in_pkgs = ln.startswith("packages:")
                elif in_pkgs and ln.startswith("-") and (item := ln[1:].strip().strip("\"'")):
                    pats.append(item)
        return pats
    return None

def workspace_scripts(base: Path) -> dict[str, set[str]] | None:
    """Map workspace names/dirs to script sets, or None if no workspace config."""
    if (pats := _workspace_patterns(base)) is None:
        return None
    inc, exc = set(), set()
    for pat in pats:
        neg = pat.startswith("!")
        if clean := (pat[1:] if neg else pat).strip().rstrip("/"):
            (exc if neg else inc).update(p for rel in glob.iglob(clean, root_dir=base, recursive=True) if (p := (base / rel).resolve()).is_dir())
    out: dict[str, set[str]] = {}
    for pkg_dir in sorted(inc - exc):
        if (pkg_json := pkg_dir / "package.json").is_file():
            data = _read_pkg_json(pkg_json)
            scripts = {str(k) for k in s} if isinstance(s := data.get("scripts"), dict) else set()
            out.update({key: scripts for key in (data.get("name"), pkg_dir.name, pkg_dir.relative_to(base.resolve()).as_posix()) if isinstance(key, str) and key})
    return out
