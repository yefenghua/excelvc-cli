from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .index import Index
from .objects import ObjectStore
from .repo import Repo, RepoError
from .utils.paths import to_repo_path
from .utils.time import now_iso


def index_entries_from_tree(entries: dict[str, dict]) -> dict[str, dict]:
    return {
        path: {
            **entry,
            "parser": entry.get("format"),
            "added_at": now_iso(),
        }
        for path, entry in entries.items()
    }


def write_index_tree(repo: Repo, entries: dict[str, dict]) -> None:
    index = Index.load(repo)
    index.replace_entries(index_entries_from_tree(entries))
    index.save()


def restore_working_tree(
    repo: Repo,
    entries: dict[str, dict],
    *,
    remove_missing: bool = True,
    previous_entries: dict[str, dict] | None = None,
) -> None:
    store = ObjectStore(repo)
    previous_entries = previous_entries if previous_entries is not None else Index.load(repo).entries
    if remove_missing:
        for path in sorted(set(previous_entries) - set(entries)):
            absolute = repo.root / path
            if absolute.exists() and absolute.is_file():
                absolute.unlink()
    for path, entry in sorted(entries.items()):
        if entry.get("deleted"):
            continue
        absolute = repo.root / path
        absolute.parent.mkdir(parents=True, exist_ok=True)
        absolute.write_bytes(store.read_file(entry["file_hash"]))


def restore_paths_from_entries(
    repo: Repo,
    entries: dict[str, dict],
    paths: Iterable[Path],
    *,
    staged: bool,
) -> list[str]:
    store = ObjectStore(repo)
    index = Index.load(repo)
    restored: list[str] = []
    for path in paths:
        rel = to_repo_path(repo.root, path)
        entry = entries.get(rel)
        if staged:
            if entry is None:
                index.entries.pop(rel, None)
            else:
                index.entries[rel] = {
                    **entry,
                    "parser": entry.get("format"),
                    "added_at": now_iso(),
                }
        else:
            absolute = repo.root / rel
            if entry is None:
                if absolute.exists() and absolute.is_file():
                    absolute.unlink()
            else:
                absolute.parent.mkdir(parents=True, exist_ok=True)
                absolute.write_bytes(store.read_file(entry["file_hash"]))
        restored.append(rel)
    if staged:
        index.save()
    return restored


def require_clean(repo: Repo, *, force: bool = False) -> None:
    if force:
        return
    from .status import get_status

    if not get_status(repo).is_clean():
        raise RepoError("working tree has uncommitted changes; use --force to continue")

