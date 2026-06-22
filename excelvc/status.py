from __future__ import annotations

from dataclasses import dataclass, field

from .index import Index
from .objects import ObjectStore
from .parsers import parse_file
from .repo import Repo
from .utils.paths import load_ignore_patterns, scan_supported_files


@dataclass
class StatusResult:
    branch: str
    staged_new: list[str] = field(default_factory=list)
    staged_modified: list[str] = field(default_factory=list)
    staged_deleted: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)

    def is_clean(self) -> bool:
        return not any(
            [
                self.staged_new,
                self.staged_modified,
                self.staged_deleted,
                self.modified,
                self.deleted,
                self.untracked,
            ]
        )


def get_status(repo: Repo) -> StatusResult:
    store = ObjectStore(repo)
    index = Index.load(repo)
    head_entries = store.commit_tree_entries(repo.read_head_commit())
    result = StatusResult(branch=repo.branch_name())

    all_paths = sorted(set(head_entries) | set(index.entries))
    for path in all_paths:
        idx = index.entries.get(path)
        head = head_entries.get(path)
        if idx and idx.get("deleted"):
            if head:
                result.staged_deleted.append(path)
            continue
        if idx and not head:
            result.staged_new.append(path)
        elif idx and head and idx.get("snapshot_id") != head.get("snapshot_id"):
            result.staged_modified.append(path)

    for path, idx in sorted(index.entries.items()):
        if idx.get("deleted"):
            continue
        absolute = repo.root / path
        if not absolute.exists():
            result.deleted.append(path)
            continue
        snapshot = parse_file(absolute, repo.config())
        snapshot_id = store.write_json_object("snapshots", snapshot)
        if snapshot_id != idx.get("snapshot_id"):
            result.modified.append(path)

    tracked = set(head_entries) | {p for p, e in index.entries.items() if not e.get("deleted")}
    ignore_patterns = load_ignore_patterns(repo.root, repo.config().get("ignore", []))
    for path in scan_supported_files(repo.root, ignore_patterns):
        if path not in tracked:
            result.untracked.append(path)
    return result
