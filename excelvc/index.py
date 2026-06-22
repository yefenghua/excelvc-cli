from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .repo import Repo
from .utils.jsonio import read_json, write_json


@dataclass
class Index:
    repo: Repo
    data: dict[str, Any]

    @classmethod
    def load(cls, repo: Repo) -> "Index":
        data = read_json(repo.index_path, {"version": 1, "entries": {}})
        data.setdefault("version", 1)
        data.setdefault("entries", {})
        return cls(repo, data)

    @property
    def entries(self) -> dict[str, dict[str, Any]]:
        return self.data["entries"]

    def set_entry(self, path: str, entry: dict[str, Any]) -> None:
        self.entries[path] = entry

    def mark_deleted(self, path: str) -> None:
        self.entries[path] = {"path": path, "deleted": True}

    def replace_entries(self, entries: dict[str, dict[str, Any]]) -> None:
        self.data["entries"] = entries

    def save(self) -> None:
        write_json(self.repo.index_path, self.data)

