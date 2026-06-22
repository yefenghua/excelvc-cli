from __future__ import annotations

from pathlib import Path
from fnmatch import fnmatch


SUPPORTED_EXTENSIONS = {".xlsx", ".xls", ".csv"}


def is_supported_file(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS and not path.name.startswith("~$")


def load_ignore_patterns(root: Path, extra: list[str] | None = None) -> list[str]:
    patterns = ["~$*.xlsx"]
    patterns.extend(extra or [])
    ignore_file = root / ".excelvcignore"
    if ignore_file.exists():
        for line in ignore_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                patterns.append(stripped)
    return patterns


def is_ignored(rel_path: str, patterns: list[str]) -> bool:
    name = Path(rel_path).name
    return any(fnmatch(rel_path, pattern) or fnmatch(name, pattern) for pattern in patterns)


def to_repo_path(root: Path, path: Path) -> str:
    absolute = path if path.is_absolute() else root / path
    try:
        rel = absolute.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"path is outside repository: {path}") from exc
    if ".excelvc" in rel.parts:
        raise ValueError(f"path is inside .excelvc: {path}")
    return rel.as_posix()


def scan_supported_files(root: Path, ignore_patterns: list[str] | None = None) -> list[str]:
    ignore_patterns = load_ignore_patterns(root) if ignore_patterns is None else ignore_patterns
    files: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if ".excelvc" in rel_parts:
            continue
        rel = path.relative_to(root).as_posix()
        if is_ignored(rel, ignore_patterns):
            continue
        if is_supported_file(path):
            files.append(rel)
    return sorted(files)
