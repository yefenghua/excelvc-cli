from __future__ import annotations

from pathlib import Path

from .commit import index_tree_entries
from .diff.engine import FileDiff, diff_trees
from .index import Index
from .objects import ObjectStore
from .parsers import parse_file
from .repo import Repo


def _load_snapshots(store: ObjectStore, entries: dict[str, dict]) -> dict[str, dict]:
    return {
        path: store.read_json_object("snapshots", entry["snapshot_id"])
        for path, entry in entries.items()
    }


def diff_cached(
    repo: Repo,
    *,
    sheet: str | None = None,
    paths: set[str] | None = None,
    mode: str = "cell",
) -> list[FileDiff]:
    store = ObjectStore(repo)
    head_entries = store.commit_tree_entries(repo.read_head_commit())
    index_entries = index_tree_entries(Index.load(repo))
    return diff_trees(
        head_entries,
        index_entries,
        _load_snapshots(store, head_entries),
        _load_snapshots(store, index_entries),
        sheet_filter=sheet,
        path_filter=paths,
        mode=mode,
        table_keys=repo.config().get("table_keys", {}),
    )


def diff_working(
    repo: Repo,
    *,
    sheet: str | None = None,
    paths: set[str] | None = None,
    mode: str = "cell",
) -> list[FileDiff]:
    store = ObjectStore(repo)
    index_entries = index_tree_entries(Index.load(repo))
    working_entries: dict[str, dict] = {}
    for path, entry in index_entries.items():
        absolute = repo.root / path
        if not absolute.exists():
            continue
        snapshot = parse_file(absolute, repo.config())
        snapshot_id = store.write_json_object("snapshots", snapshot)
        working_entries[path] = {
            **entry,
            "snapshot_id": snapshot_id,
        }
    return diff_trees(
        index_entries,
        working_entries,
        _load_snapshots(store, index_entries),
        _load_snapshots(store, working_entries),
        sheet_filter=sheet,
        path_filter=paths,
        mode=mode,
        table_keys=repo.config().get("table_keys", {}),
    )


def diff_commits(
    repo: Repo,
    commit_a: str,
    commit_b: str,
    *,
    sheet: str | None = None,
    paths: set[str] | None = None,
    mode: str = "cell",
) -> list[FileDiff]:
    store = ObjectStore(repo)
    old_id = store.resolve_commit(commit_a)
    new_id = store.resolve_commit(commit_b)
    old_entries = store.commit_tree_entries(old_id)
    new_entries = store.commit_tree_entries(new_id)
    return diff_trees(
        old_entries,
        new_entries,
        _load_snapshots(store, old_entries),
        _load_snapshots(store, new_entries),
        sheet_filter=sheet,
        path_filter=paths,
        mode=mode,
        table_keys=repo.config().get("table_keys", {}),
    )
