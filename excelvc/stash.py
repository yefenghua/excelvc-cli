from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .commit import index_tree_entries
from .index import Index
from .objects import ObjectStore, hash_object
from .parsers import parse_file
from .repo import Repo, RepoError
from .utils.jsonio import read_json, write_json
from .utils.paths import load_ignore_patterns, scan_supported_files
from .utils.time import now_iso
from .workspace import restore_working_tree, write_index_tree


def _stash_path(repo: Repo) -> Path:
    return repo.vcs_dir / "stash" / "stashes.json"


def _read(repo: Repo) -> list[dict[str, Any]]:
    return read_json(_stash_path(repo), [])


def _write(repo: Repo, stashes: list[dict[str, Any]]) -> None:
    write_json(_stash_path(repo), stashes)


def _working_entries(repo: Repo) -> dict[str, dict]:
    store = ObjectStore(repo)
    entries: dict[str, dict] = {}
    ignore_patterns = load_ignore_patterns(repo.root, repo.config().get("ignore", []))
    for path in scan_supported_files(repo.root, ignore_patterns):
        absolute = repo.root / path
        snapshot = parse_file(absolute, repo.config())
        snapshot_id = store.write_json_object("snapshots", snapshot)
        file_hash = store.write_file(absolute)
        file_format = absolute.suffix.lower().lstrip(".")
        entries[path] = {
            "path": path,
            "file_hash": file_hash,
            "snapshot_id": snapshot_id,
            "mode": "file",
            "format": file_format,
        }
    return entries


def create_stash(repo: Repo, message: str | None = None) -> dict[str, Any]:
    store = ObjectStore(repo)
    head = repo.read_head_commit()
    head_entries = store.commit_tree_entries(head)
    index_entries = index_tree_entries(Index.load(repo))
    working_entries = _working_entries(repo)
    if index_entries == head_entries and working_entries == head_entries:
        raise RepoError("nothing to stash")
    stash = {
        "base": head,
        "index_entries": index_entries,
        "working_entries": working_entries,
        "message": message or "WIP",
        "created_at": now_iso(),
    }
    stash["id"] = hash_object(stash)
    stashes = _read(repo)
    stashes.insert(0, stash)
    _write(repo, stashes)
    write_index_tree(repo, head_entries)
    restore_working_tree(repo, head_entries, previous_entries=working_entries)
    return stash


def list_stashes(repo: Repo) -> list[dict[str, Any]]:
    return _read(repo)


def parse_stash_ref(ref: str | None) -> int:
    if ref is None:
        return 0
    if ref.startswith("stash@{") and ref.endswith("}"):
        ref = ref[7:-1]
    if not ref.isdigit():
        raise RepoError(f"invalid stash ref: {ref}")
    return int(ref)


def apply_stash(repo: Repo, ref: str | None = None) -> dict[str, Any]:
    from .workspace import require_clean

    require_clean(repo)
    stashes = _read(repo)
    index = parse_stash_ref(ref)
    if index >= len(stashes):
        raise RepoError(f"stash not found: {ref or 'stash@{0}'}")
    stash = stashes[index]
    write_index_tree(repo, stash["index_entries"])
    restore_working_tree(repo, stash["working_entries"])
    return stash


def drop_stash(repo: Repo, ref: str | None = None) -> dict[str, Any]:
    stashes = _read(repo)
    index = parse_stash_ref(ref)
    if index >= len(stashes):
        raise RepoError(f"stash not found: {ref or 'stash@{0}'}")
    stash = stashes.pop(index)
    _write(repo, stashes)
    return stash


def pop_stash(repo: Repo, ref: str | None = None) -> dict[str, Any]:
    stash = apply_stash(repo, ref)
    drop_stash(repo, ref)
    return stash
