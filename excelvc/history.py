from __future__ import annotations

from .commit import create_commit
from .index import Index
from .objects import ObjectStore
from .repo import Repo, RepoError
from .workspace import require_clean, restore_working_tree, write_index_tree


def _commit_message(store: ObjectStore, commit_id: str) -> str:
    return store.read_json_object("commits", commit_id).get("message", "")


def _parents(store: ObjectStore, commit_id: str) -> list[str]:
    return store.read_json_object("commits", commit_id).get("parents", [])


def changed_paths(base: dict[str, dict], target: dict[str, dict]) -> set[str]:
    return {
        path
        for path in set(base) | set(target)
        if base.get(path) != target.get(path)
    }


def apply_tree_delta(
    base_entries: dict[str, dict],
    target_entries: dict[str, dict],
    current_entries: dict[str, dict],
) -> tuple[dict[str, dict], list[str]]:
    new_entries = dict(current_entries)
    conflicts: list[str] = []
    for path in sorted(changed_paths(base_entries, target_entries)):
        base_entry = base_entries.get(path)
        target_entry = target_entries.get(path)
        current_entry = current_entries.get(path)
        if current_entry != base_entry and current_entry != target_entry:
            conflicts.append(path)
            continue
        if target_entry is None:
            new_entries.pop(path, None)
        else:
            new_entries[path] = target_entry
    return new_entries, conflicts


def is_ancestor(repo: Repo, maybe_ancestor: str, commit_id: str) -> bool:
    store = ObjectStore(repo)
    stack = [commit_id]
    seen: set[str] = set()
    while stack:
        current = stack.pop()
        if current == maybe_ancestor:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(_parents(store, current))
    return False


def merge_base(repo: Repo, a: str, b: str) -> str | None:
    store = ObjectStore(repo)
    ancestors: set[str] = set()
    stack = [a]
    while stack:
        current = stack.pop()
        if current in ancestors:
            continue
        ancestors.add(current)
        stack.extend(_parents(store, current))
    stack = [b]
    seen: set[str] = set()
    while stack:
        current = stack.pop()
        if current in ancestors:
            return current
        if current in seen:
            continue
        seen.add(current)
        stack.extend(_parents(store, current))
    return None


def _write_entries(repo: Repo, entries: dict[str, dict]) -> None:
    previous_entries = Index.load(repo).entries
    write_index_tree(repo, entries)
    restore_working_tree(repo, entries, previous_entries=previous_entries)


def cherry_pick(repo: Repo, rev: str) -> str:
    require_clean(repo)
    store = ObjectStore(repo)
    picked = store.resolve_commit(rev)
    commit = store.read_json_object("commits", picked)
    parents = commit.get("parents", [])
    if len(parents) > 1:
        raise RepoError("cherry-pick of merge commits is not supported")
    base_entries = store.commit_tree_entries(parents[0] if parents else None)
    target_entries = store.commit_tree_entries(picked)
    current_entries = store.commit_tree_entries(repo.read_head_commit())
    new_entries, conflicts = apply_tree_delta(base_entries, target_entries, current_entries)
    if conflicts:
        raise RepoError(f"cherry-pick conflict: {', '.join(conflicts)}")
    _write_entries(repo, new_entries)
    new_commit, _ = create_commit(repo, commit.get("message", ""), action="cherry-pick")
    if new_commit is None:
        raise RepoError("cherry-pick is empty")
    return new_commit


def revert(repo: Repo, rev: str) -> str:
    require_clean(repo)
    store = ObjectStore(repo)
    reverted = store.resolve_commit(rev)
    commit = store.read_json_object("commits", reverted)
    parents = commit.get("parents", [])
    if len(parents) != 1:
        raise RepoError("revert requires a non-root, non-merge commit")
    parent_entries = store.commit_tree_entries(parents[0])
    reverted_entries = store.commit_tree_entries(reverted)
    current_entries = store.commit_tree_entries(repo.read_head_commit())
    new_entries, conflicts = apply_tree_delta(reverted_entries, parent_entries, current_entries)
    if conflicts:
        raise RepoError(f"revert conflict: {', '.join(conflicts)}")
    _write_entries(repo, new_entries)
    message = f"revert: {_commit_message(store, reverted)}"
    new_commit, _ = create_commit(repo, message, action="revert")
    if new_commit is None:
        raise RepoError("revert is empty")
    return new_commit


def merge(repo: Repo, rev: str) -> tuple[str | None, str]:
    require_clean(repo)
    store = ObjectStore(repo)
    target = store.resolve_commit(rev)
    current = repo.read_head_commit()
    if current is None:
        repo.update_head(target, action="merge", message=f"merge: {rev}")
        entries = store.commit_tree_entries(target)
        _write_entries(repo, entries)
        return target, "fast-forward"
    if current == target or is_ancestor(repo, target, current):
        return None, "already up to date"
    if is_ancestor(repo, current, target):
        repo.update_head(target, action="merge", message=f"merge: fast-forward {rev}")
        entries = store.commit_tree_entries(target)
        _write_entries(repo, entries)
        return target, "fast-forward"
    base = merge_base(repo, current, target)
    if base is None:
        raise RepoError("merge base not found")
    base_entries = store.commit_tree_entries(base)
    target_entries = store.commit_tree_entries(target)
    current_entries = store.commit_tree_entries(current)
    new_entries, conflicts = apply_tree_delta(base_entries, target_entries, current_entries)
    if conflicts:
        raise RepoError(f"merge conflict: {', '.join(conflicts)}")
    _write_entries(repo, new_entries)
    message = f"merge: {rev}"
    new_commit, _ = create_commit(repo, message, parents=[current, target], action="merge")
    if new_commit is None:
        return None, "already up to date"
    return new_commit, "merged"


def commits_since(repo: Repo, base: str, tip: str) -> list[str]:
    store = ObjectStore(repo)
    commits: list[str] = []
    current: str | None = tip
    while current and current != base:
        commits.append(current)
        parents = _parents(store, current)
        current = parents[0] if parents else None
    if current != base:
        raise RepoError("history is not linear for rebase")
    return list(reversed(commits))


def rebase(repo: Repo, rev: str) -> list[str]:
    require_clean(repo)
    if repo.read_head_ref() is None:
        raise RepoError("cannot rebase detached HEAD")
    store = ObjectStore(repo)
    target = store.resolve_commit(rev)
    original = repo.read_head_commit()
    if original is None:
        raise RepoError("HEAD does not point to a commit")
    base = merge_base(repo, original, target)
    if base is None:
        raise RepoError("rebase base not found")
    if base == target:
        return []
    commits = commits_since(repo, base, original)
    repo.update_head(target, action="rebase", message=f"rebase start: {rev}")
    target_entries = store.commit_tree_entries(target)
    _write_entries(repo, target_entries)
    new_commits: list[str] = []
    for commit_id in commits:
        commit = store.read_json_object("commits", commit_id)
        parents = commit.get("parents", [])
        base_entries = store.commit_tree_entries(parents[0] if parents else None)
        commit_entries = store.commit_tree_entries(commit_id)
        current_entries = store.commit_tree_entries(repo.read_head_commit())
        new_entries, conflicts = apply_tree_delta(base_entries, commit_entries, current_entries)
        if conflicts:
            raise RepoError(f"rebase conflict: {', '.join(conflicts)}")
        _write_entries(repo, new_entries)
        new_commit, _ = create_commit(repo, commit.get("message", ""), action="rebase")
        if new_commit:
            new_commits.append(new_commit)
    return new_commits
