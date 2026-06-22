from __future__ import annotations

from pathlib import Path

from .index import Index
from .objects import ObjectStore
from .parsers import parse_file
from .repo import Repo
from .utils.paths import is_supported_file, scan_supported_files, to_repo_path
from .utils.time import now_iso


def expand_add_paths(repo: Repo, paths: tuple[Path, ...]) -> tuple[list[str], list[str]]:
    selected: list[str] = []
    ignored: list[str] = []
    for path in paths:
        absolute = path if path.is_absolute() else repo.root / path
        if path.as_posix() == "." or absolute.is_dir():
            for rel in scan_supported_files(absolute.resolve()):
                full = absolute.resolve() / rel
                selected.append(to_repo_path(repo.root, full))
            continue
        if is_supported_file(absolute):
            selected.append(to_repo_path(repo.root, absolute))
        else:
            ignored.append(path.as_posix())
    return sorted(set(selected)), ignored


def add_paths(repo: Repo, paths: tuple[Path, ...]) -> tuple[list[str], list[str]]:
    store = ObjectStore(repo)
    index = Index.load(repo)
    added: list[str] = []
    ignored: list[str] = []
    selected, ignored_paths = expand_add_paths(repo, paths)
    ignored.extend(ignored_paths)
    head_entries = store.commit_tree_entries(repo.read_head_commit())

    for rel_path in selected:
        absolute = repo.root / rel_path
        if not absolute.exists():
            if rel_path in index.entries or rel_path in head_entries:
                index.mark_deleted(rel_path)
                added.append(rel_path)
            else:
                ignored.append(rel_path)
            continue

        snapshot = parse_file(absolute, repo.config())
        snapshot_id = store.write_json_object("snapshots", snapshot)
        file_hash = store.write_file(absolute)
        file_format = absolute.suffix.lower().lstrip(".")
        index.set_entry(
            rel_path,
            {
                "path": rel_path,
                "file_hash": file_hash,
                "snapshot_id": snapshot_id,
                "parser": file_format,
                "format": file_format,
                "mode": "file",
                "added_at": now_iso(),
            },
        )
        added.append(rel_path)

    index.save()
    return added, ignored

