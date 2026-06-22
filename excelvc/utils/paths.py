from __future__ import annotations

from pathlib import Path


SUPPORTED_EXTENSIONS = {".xlsx", ".xls", ".csv"}


def is_supported_file(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS and not path.name.startswith("~$")


def to_repo_path(root: Path, path: Path) -> str:
    absolute = path if path.is_absolute() else root / path
    try:
        rel = absolute.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"path is outside repository: {path}") from exc
    if ".excelvc" in rel.parts:
        raise ValueError(f"path is inside .excelvc: {path}")
    return rel.as_posix()


def scan_supported_files(root: Path) -> list[str]:
    files: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if ".excelvc" in rel_parts:
            continue
        if is_supported_file(path):
            files.append(path.relative_to(root).as_posix())
    return sorted(files)

