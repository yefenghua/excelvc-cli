from __future__ import annotations

from .index import Index
from .objects import ObjectStore
from .repo import Repo
from .utils.time import now_iso


def index_tree_entries(index: Index) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    for path, entry in sorted(index.entries.items()):
        if entry.get("deleted"):
            continue
        entries[path] = {
            "path": path,
            "file_hash": entry["file_hash"],
            "snapshot_id": entry["snapshot_id"],
            "mode": "file",
            "format": entry.get("format") or entry.get("parser"),
        }
    return entries


def create_commit(
    repo: Repo,
    message: str,
    *,
    parents: list[str | None] | None = None,
    action: str = "commit",
) -> tuple[str | None, int]:
    store = ObjectStore(repo)
    index = Index.load(repo)
    tree_entries = index_tree_entries(index)
    head_commit = repo.read_head_commit()
    head_entries = store.commit_tree_entries(head_commit)
    if tree_entries == head_entries:
        return None, 0

    tree = {
        "type": "tree",
        "version": 1,
        "entries": tree_entries,
    }
    tree_id = store.write_json_object("trees", tree)
    config = repo.config()
    commit = {
        "type": "commit",
        "version": 1,
        "tree": tree_id,
        "parents": [parent for parent in (parents if parents is not None else [head_commit]) if parent],
        "author": config.get("user", {"name": "local", "email": None}),
        "message": message,
        "created_at": now_iso(),
    }
    commit_id = store.write_json_object("commits", commit)
    repo.update_head(commit_id, action=action, message=message)
    index.replace_entries(
        {
            path: {
                **entry,
                "parser": entry.get("format"),
                "added_at": now_iso(),
            }
            for path, entry in tree_entries.items()
        }
    )
    index.save()
    return commit_id, len(tree_entries)
