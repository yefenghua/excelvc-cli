from __future__ import annotations

import json

from .objects import ObjectStore
from .repo import Repo


def iter_commits(repo: Repo) -> list[tuple[str, dict]]:
    store = ObjectStore(repo)
    current = repo.read_head_commit()
    commits: list[tuple[str, dict]] = []
    while current:
        commit = store.read_json_object("commits", current)
        commits.append((current, commit))
        parents = commit.get("parents", [])
        current = parents[0] if parents else None
    return commits


def read_reflog(repo: Repo) -> list[dict]:
    path = repo.vcs_dir / "logs" / "HEAD"
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return list(reversed(records))

