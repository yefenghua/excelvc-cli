from __future__ import annotations

from pathlib import Path

from .index import Index
from .objects import ObjectStore
from .repo import Repo
from .status import get_status
from .utils.time import now_iso


def has_uncommitted_changes(repo: Repo) -> bool:
    status = get_status(repo)
    return not status.is_clean()


def reset_hard(repo: Repo, rev: str) -> str:
    store = ObjectStore(repo)
    commit_id = store.resolve_commit(rev)
    target_entries = store.commit_tree_entries(commit_id)

    current_tracked = set(store.commit_tree_entries(repo.read_head_commit())) | set(Index.load(repo).entries)
    for path in sorted(current_tracked - set(target_entries)):
        absolute = repo.root / path
        if absolute.exists() and absolute.is_file():
            absolute.unlink()

    for path, entry in sorted(target_entries.items()):
        absolute = repo.root / path
        absolute.parent.mkdir(parents=True, exist_ok=True)
        absolute.write_bytes(store.read_file(entry["file_hash"]))

    index = Index.load(repo)
    index.replace_entries(
        {
            path: {
                **entry,
                "parser": entry.get("format"),
                "added_at": now_iso(),
            }
            for path, entry in target_entries.items()
        }
    )
    index.save()
    repo.update_head(commit_id, action="reset", message=f"reset --hard {rev}")
    return commit_id

