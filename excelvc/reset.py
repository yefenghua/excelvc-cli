from __future__ import annotations

from .index import Index
from .objects import ObjectStore
from .repo import Repo
from .status import get_status
from .workspace import restore_working_tree, write_index_tree


def has_uncommitted_changes(repo: Repo) -> bool:
    status = get_status(repo)
    return not status.is_clean()


def reset_to(repo: Repo, rev: str, *, mode: str) -> str:
    store = ObjectStore(repo)
    commit_id = store.resolve_commit(rev)
    target_entries = store.commit_tree_entries(commit_id)
    previous_entries = store.commit_tree_entries(repo.read_head_commit())

    repo.update_head(commit_id, action="reset", message=f"reset --{mode} {rev}")
    if mode == "soft":
        return commit_id
    write_index_tree(repo, target_entries)
    if mode == "mixed":
        return commit_id
    if mode == "hard":
        current_tracked = {path: entry for path, entry in previous_entries.items()}
        current_tracked.update(Index.load(repo).entries)
        restore_working_tree(
            repo,
            target_entries,
            remove_missing=True,
            previous_entries=current_tracked,
        )
        return commit_id
    raise ValueError(f"unknown reset mode: {mode}")


def reset_hard(repo: Repo, rev: str) -> str:
    return reset_to(repo, rev, mode="hard")
