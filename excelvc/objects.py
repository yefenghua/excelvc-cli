from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .repo import Repo, RepoError
from .utils.jsonio import canonical_bytes, read_json, write_json


def hash_bytes(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def hash_object(data: Any) -> str:
    return hash_bytes(canonical_bytes(data))


def object_filename(object_id: str) -> str:
    if not object_id.startswith("sha256:"):
        raise RepoError(f"invalid object id: {object_id}")
    return object_id.split(":", 1)[1]


class ObjectStore:
    def __init__(self, repo: Repo):
        self.repo = repo

    def _path(self, category: str, object_id: str) -> Path:
        return self.repo.vcs_dir / "objects" / category / f"{object_filename(object_id)}.json"

    def file_path(self, object_id: str) -> Path:
        return self.repo.vcs_dir / "objects" / "files" / object_filename(object_id)

    def write_json_object(self, category: str, data: Any) -> str:
        object_id = hash_object(data)
        path = self._path(category, object_id)
        if not path.exists():
            write_json(path, data, canonical=True)
        return object_id

    def read_json_object(self, category: str, object_id: str) -> Any:
        path = self._path(category, object_id)
        if not path.exists():
            raise RepoError(f"missing {category} object: {object_id}")
        return read_json(path)

    def write_file(self, path: Path) -> str:
        data = path.read_bytes()
        object_id = hash_bytes(data)
        out = self.file_path(object_id)
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists():
            out.write_bytes(data)
        return object_id

    def read_file(self, object_id: str) -> bytes:
        path = self.file_path(object_id)
        if not path.exists():
            raise RepoError(f"missing file object: {object_id}")
        return path.read_bytes()

    def resolve_commit(self, rev: str) -> str:
        if rev == "HEAD":
            head = self.repo.read_head_commit()
            if head is None:
                raise RepoError("HEAD does not point to a commit")
            return head
        if rev.startswith("sha256:"):
            path = self._path("commits", rev)
            if path.exists():
                return rev
            raise RepoError(f"unknown commit: {rev}")
        commits_dir = self.repo.vcs_dir / "objects" / "commits"
        matches = [
            f.stem
            for f in commits_dir.glob(f"{rev}*.json")
            if f.is_file()
        ]
        if not matches:
            raise RepoError(f"unknown commit: {rev}")
        if len(matches) > 1:
            raise RepoError(f"ambiguous commit prefix: {rev}")
        return f"sha256:{matches[0]}"

    def commit_tree_entries(self, commit_id: str | None) -> dict[str, dict[str, Any]]:
        if commit_id is None:
            return {}
        commit = self.read_json_object("commits", commit_id)
        tree = self.read_json_object("trees", commit["tree"])
        return tree.get("entries", {})

