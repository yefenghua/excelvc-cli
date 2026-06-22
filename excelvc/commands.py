from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

from .add import add_paths
from .commit import create_commit
from .index import Index
from .objects import ObjectStore
from .parsers import parse_file
from .refs import branch_exists
from .repo import Repo, RepoError
from .utils.jsonio import write_json
from .utils.paths import load_ignore_patterns, scan_supported_files, to_repo_path
from .workspace import require_clean, restore_paths_from_entries, restore_working_tree, write_index_tree


def _get_nested(data: dict[str, Any], key: str) -> Any:
    current: Any = data
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            raise RepoError(f"config key not found: {key}")
        current = current[part]
    return current


def _set_nested(data: dict[str, Any], key: str, value: Any) -> None:
    current: Any = data
    parts = key.split(".")
    for part in parts[:-1]:
        if part not in current or not isinstance(current[part], dict):
            current[part] = {}
        current = current[part]
    current[parts[-1]] = value


def config_list(repo: Repo) -> list[tuple[str, Any]]:
    result: list[tuple[str, Any]] = []

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key in sorted(value):
                walk(f"{prefix}.{key}" if prefix else key, value[key])
        else:
            result.append((prefix, value))

    walk("", repo.config())
    return result


def config_get(repo: Repo, key: str) -> Any:
    return _get_nested(repo.config(), key)


def config_set(repo: Repo, key: str, value: str) -> None:
    config = repo.config()
    parsed: Any
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = value
    _set_nested(config, key, parsed)
    write_json(repo.config_path, config)


def config_table_key(repo: Repo, path: str, sheet: str, columns: list[str]) -> None:
    if not columns:
        raise RepoError("at least one key column is required")
    config = repo.config()
    table_keys = config.setdefault("table_keys", {})
    table_keys.setdefault(path, {})[sheet] = columns
    write_json(repo.config_path, config)


def switch_to_branch(repo: Repo, branch: str, *, create: bool = False, force: bool = False) -> str | None:
    from .refs import create_branch

    require_clean(repo, force=force)
    if create:
        create_branch(repo, branch)
    if not branch_exists(repo, branch):
        raise RepoError(f"branch not found: {branch}")
    ref = f"refs/heads/{branch}"
    repo.set_head_ref(ref, action="switch", message=f"switch: {branch}")
    commit_id = repo.read_head_commit()
    entries = ObjectStore(repo).commit_tree_entries(commit_id)
    previous_entries = Index.load(repo).entries
    write_index_tree(repo, entries)
    restore_working_tree(repo, entries, previous_entries=previous_entries)
    return commit_id


def checkout_target(repo: Repo, target: str, *, force: bool = False) -> str | None:
    require_clean(repo, force=force)
    if branch_exists(repo, target):
        return switch_to_branch(repo, target, force=True)
    store = ObjectStore(repo)
    commit_id = store.resolve_commit(target)
    repo.detach_head(commit_id, action="checkout", message=f"checkout: {target}")
    entries = store.commit_tree_entries(commit_id)
    previous_entries = Index.load(repo).entries
    write_index_tree(repo, entries)
    restore_working_tree(repo, entries, previous_entries=previous_entries)
    return commit_id


def checkout_paths(repo: Repo, paths: list[Path]) -> list[str]:
    entries = Index.load(repo).entries
    return restore_paths_from_entries(repo, entries, paths, staged=False)


def restore_paths(repo: Repo, paths: list[Path], *, staged: bool = False) -> list[str]:
    if staged:
        entries = ObjectStore(repo).commit_tree_entries(repo.read_head_commit())
    else:
        entries = Index.load(repo).entries
    return restore_paths_from_entries(repo, entries, paths, staged=staged)


def rm_paths(repo: Repo, paths: list[Path], *, cached: bool = False) -> list[str]:
    index = Index.load(repo)
    removed: list[str] = []
    for path in paths:
        rel = to_repo_path(repo.root, path)
        if rel not in index.entries:
            raise RepoError(f"path is not tracked: {rel}")
        index.mark_deleted(rel)
        if not cached:
            absolute = repo.root / rel
            if absolute.exists() and absolute.is_file():
                absolute.unlink()
        removed.append(rel)
    index.save()
    return removed


def mv_path(repo: Repo, source: Path, target: Path) -> tuple[str, str]:
    source_rel = to_repo_path(repo.root, source)
    target_abs = target if target.is_absolute() else repo.root / target
    target_abs.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(repo.root / source_rel), str(target_abs))
    target_rel = to_repo_path(repo.root, target_abs)
    rm_paths(repo, [Path(source_rel)], cached=True)
    add_paths(repo, (Path(target_rel),))
    return source_rel, target_rel


def ls_files(repo: Repo) -> list[str]:
    return sorted(path for path, entry in Index.load(repo).entries.items() if not entry.get("deleted"))


def show_object(repo: Repo, rev: str) -> str:
    store = ObjectStore(repo)
    commit_id = store.resolve_commit(rev)
    commit = store.read_json_object("commits", commit_id)
    entries = store.commit_tree_entries(commit_id)
    lines = [
        f"commit {commit_id}",
        f"Author: {commit.get('author', {}).get('name', 'local')}",
        f"Date:   {commit.get('created_at', '')}",
        "",
        f"    {commit.get('message', '')}",
        "",
        "Files:",
    ]
    lines.extend(f"  {path}" for path in sorted(entries))
    return "\n".join(lines)


def clean(repo: Repo, *, force: bool = False) -> list[str]:
    ignore_patterns = load_ignore_patterns(repo.root, repo.config().get("ignore", []))
    untracked = [
        path
        for path in scan_supported_files(repo.root, ignore_patterns)
        if path not in Index.load(repo).entries
        and path not in ObjectStore(repo).commit_tree_entries(repo.read_head_commit())
    ]
    if force:
        for path in untracked:
            absolute = repo.root / path
            if absolute.exists():
                absolute.unlink()
    return untracked


def grep_snapshots(repo: Repo, pattern: str) -> list[str]:
    store = ObjectStore(repo)
    entries = store.commit_tree_entries(repo.read_head_commit())
    matches: list[str] = []
    for path, entry in sorted(entries.items()):
        snapshot = store.read_json_object("snapshots", entry["snapshot_id"])
        if snapshot.get("type") == "csv_snapshot":
            for row_index, row in enumerate(snapshot.get("rows", []), start=1):
                for col_index, value in enumerate(row, start=1):
                    if pattern in str(value):
                        matches.append(f"{path}:row {row_index} col {col_index}:{value}")
        else:
            for sheet in snapshot.get("sheets", []):
                for cell in sheet.get("cells", []):
                    haystack = f"{cell.get('value')} {cell.get('formula')}"
                    if pattern in haystack:
                        matches.append(f"{path}:{sheet['name']}!{cell['address']}:{cell.get('value') or cell.get('formula')}")
    return matches


def archive_commit(repo: Repo, rev: str, output: Path) -> None:
    store = ObjectStore(repo)
    commit_id = store.resolve_commit(rev)
    entries = store.commit_tree_entries(commit_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, entry in sorted(entries.items()):
            archive.writestr(path, store.read_file(entry["file_hash"]))
