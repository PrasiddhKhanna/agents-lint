"""Check discovered agent instruction files for bloat, dead paths, and stale commands."""

from __future__ import annotations

from dataclasses import dataclass
import glob
from pathlib import Path
import re
import tomllib

from agents_lint.commands import CommandRef, package_scripts, workspace_scripts
from agents_lint.discovery import discover_agent_files
from agents_lint.parser import extract_commands, extract_paths

DEP_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
MAKE_TARGET_RE = re.compile(r"^([A-Za-z0-9_.\s/-]+?)\s*:(?![=:])")
INCLUDE_RE = re.compile(r"^\s*(?:-?include|sinclude)\s+(.+)$")

@dataclass(frozen=True)
class Diagnostic:
    file: Path
    line: int
    severity: str
    code: str
    message: str
    target: str = ""
    def rel_path(self, root: Path) -> str:
        try:
            return self.file.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return self.file.as_posix()
    def format(self, root: Path) -> str:
        return f"{self.rel_path(root)}:{self.line}: {self.severity}[{self.code}]: {self.message}"
    def to_dict(self, root: Path) -> dict[str, object]:
        return {"file": self.rel_path(root), "line": self.line, "severity": self.severity, "code": self.code, "message": self.message}

def _path_exists(raw_path: str, base: Path) -> bool:
    if glob.has_magic(raw_path):
        return any(glob.iglob(raw_path, root_dir=base, recursive=True))
    target = base / raw_path
    return target.is_dir() if raw_path.endswith("/") else target.exists()

def _norm_pkg(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.lower())

def _uv_targets(base: Path) -> tuple[set[str], set[str]]:
    try:
        data = tomllib.loads((base / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return set(), set()
    proj = data.get("project") if isinstance(data.get("project"), dict) else {}
    uv = data.get("tool", {}).get("uv") if isinstance(data.get("tool"), dict) else {}
    uv_dict = uv if isinstance(uv, dict) else {}
    scripts = {str(k) for sec in (proj.get("scripts"), uv_dict.get("scripts")) if isinstance(sec, dict) for k in sec}
    raw: list[object] = list(proj.get("dependencies", [])) if isinstance(proj.get("dependencies"), list) else []
    if isinstance(uv_dict.get("dev-dependencies"), list):
        raw.extend(uv_dict["dev-dependencies"])
    for grp in (proj.get("optional-dependencies"), data.get("dependency-groups")):
        if isinstance(grp, dict):
            raw.extend(x for v in grp.values() if isinstance(v, list) for x in v)
    return scripts, {_norm_pkg(m.group(1)) for x in raw if isinstance(x, str) and (m := DEP_NAME_RE.match(x.strip()))}

def _read_makefile(path: Path, visited: set[Path], targets: set[str]) -> None:
    if not path.is_file() or (resolved := path.resolve()) in visited:
        return
    visited.add(resolved)
    for line in resolved.read_text(encoding="utf-8").splitlines():
        if m_inc := INCLUDE_RE.match(line):
            for pat in m_inc.group(1).split("#", 1)[0].split():
                for rel in (() if "$" in pat else glob.iglob(pat, root_dir=resolved.parent, recursive=True) if glob.has_magic(pat) else [pat]):
                    _read_makefile(resolved.parent / rel, visited, targets)
        elif line and not line[0].isspace() and line[0] not in "#." and (m := MAKE_TARGET_RE.match(line)):
            targets.update(t for t in m.group(1).split() if not t.startswith(".") and "$" not in t)

def _make_targets(base: Path) -> set[str]:
    targets: set[str] = set()
    for name in ("Makefile", "makefile"):
        if (mk := base / name).is_file():
            _read_makefile(mk, set(), targets)
            break
    return targets

def _command_exists(cmd: CommandRef, bases: tuple[Path, ...]) -> bool:
    if cmd.kind == "script":
        return any((b / cmd.target).is_file() for b in bases)
    if cmd.kind == "npm" and cmd.workspace:
        ws_maps = [m for b in bases if (m := workspace_scripts(b)) is not None]
        sel = cmd.workspace.removeprefix("...").removesuffix("...").removeprefix("./").rstrip("/")
        return not ws_maps or any(sel in m and cmd.target in m[sel] for m in ws_maps)
    if cmd.kind == "npm":
        return any(cmd.target in package_scripts(b) for b in bases)
    if cmd.kind == "uv":
        return any(cmd.target in (uv := _uv_targets(b))[0] or _norm_pkg(cmd.target) in uv[1] for b in bases)
    return any(cmd.target in _make_targets(b) for b in bases)

def check_file(file_path: Path, root: Path, max_lines: int = 300) -> list[Diagnostic]:
    """Check a single Markdown instruction file for bloat, dead paths, and stale commands."""
    text = file_path.read_text(encoding="utf-8")
    diagnostics: list[Diagnostic] = []
    if (line_count := len(text.splitlines())) > max_lines:
        diagnostics.append(Diagnostic(file_path, 1, "warning", "context-bloat", f"{line_count} lines exceeds limit of {max_lines}"))
    bases = (root,) if file_path.parent == root else (file_path.parent, root)
    commands = extract_commands(text)
    script_keys = {(c.line, c.target) for c in commands if c.kind == "script"}
    for ref in extract_paths(text):
        if (ref.line, ref.path) not in script_keys and not any(_path_exists(ref.path, b) for b in bases):
            diagnostics.append(Diagnostic(file_path, ref.line, "error", "dead-path", f"'{ref.path}' does not exist", ref.path))
    for cmd in commands:
        if not _command_exists(cmd, bases):
            msg = f"'{cmd.raw}' does not exist" if cmd.kind == "script" else f"'{cmd.raw}' target '{cmd.target}' not found"
            diagnostics.append(Diagnostic(file_path, cmd.line, "error", "stale-command", msg, cmd.target))
    return diagnostics

def check_repo(root: Path, max_lines: int = 300) -> list[Diagnostic]:
    """Discover and check all agent instruction files under root."""
    base = Path(root)
    return [diag for file_path in discover_agent_files(base) for diag in check_file(file_path, base, max_lines=max_lines)]

from agents_lint.fixer import FixOutcome, fix_repo  # noqa: E402, F401
