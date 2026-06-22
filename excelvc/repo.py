from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_CONFIG
from .utils.jsonio import read_json, write_json


class RepoError(RuntimeError):
    pass


@dataclass(frozen=True)
class Repo:
    root: Path

    @property
    def vcs_dir(self) -> Path:
        return self.root / ".excelvc"

    @property
    def head_path(self) -> Path:
        return self.vcs_dir / "HEAD"

    @property
    def index_path(self) -> Path:
        return self.vcs_dir / "index.json"

    @property
    def config_path(self) -> Path:
        return self.vcs_dir / "config.json"

    @classmethod
    def find(cls, start: Path | None = None) -> "Repo":
        current = (start or Path.cwd()).resolve()
        for candidate in [current, *current.parents]:
            if (candidate / ".excelvc").is_dir():
                return cls(candidate)
        raise RepoError("not an ExcelVC repository (run 'excelvc init')")

    @classmethod
    def init(cls, root: Path | None = None) -> tuple["Repo", bool]:
        root = (root or Path.cwd()).resolve()
        repo = cls(root)
        if repo.vcs_dir.exists():
            return repo, False

        for directory in [
            repo.vcs_dir / "refs" / "heads",
            repo.vcs_dir / "refs" / "tags",
            repo.vcs_dir / "logs" / "refs" / "heads",
            repo.vcs_dir / "logs" / "refs" / "tags",
            repo.vcs_dir / "objects" / "commits",
            repo.vcs_dir / "objects" / "trees",
            repo.vcs_dir / "objects" / "snapshots",
            repo.vcs_dir / "objects" / "files",
            repo.vcs_dir / "stash",
        ]:
            directory.mkdir(parents=True, exist_ok=True)

        repo.head_path.write_text("ref: refs/heads/main\n", encoding="utf-8")
        write_json(repo.config_path, DEFAULT_CONFIG)
        write_json(repo.index_path, {"version": 1, "entries": {}})
        return repo, True

    def config(self) -> dict:
        return read_json(self.config_path, DEFAULT_CONFIG.copy())

    def read_head_target(self) -> str:
        if not self.head_path.exists():
            raise RepoError("missing HEAD")
        return self.head_path.read_text(encoding="utf-8").strip()

    def read_head_ref(self) -> str | None:
        text = self.read_head_target()
        if text.startswith("ref: "):
            return text[5:]
        return None

    def branch_name(self) -> str:
        ref = self.read_head_ref()
        if ref is None:
            commit = self.read_head_commit()
            short = commit.split(":", 1)[1][:7] if commit else "unknown"
            return f"HEAD detached at {short}"
        prefix = "refs/heads/"
        return ref[len(prefix) :] if ref.startswith(prefix) else ref

    def ref_path(self, ref: str | None = None) -> Path:
        ref = ref or self.read_head_ref()
        if ref is None:
            raise RepoError("HEAD is detached")
        return self.vcs_dir / ref

    def read_head_commit(self) -> str | None:
        ref = self.read_head_ref()
        if ref is None:
            value = self.read_head_target()
            return value or None
        path = self.ref_path(ref)
        if not path.exists():
            return None
        value = path.read_text(encoding="utf-8").strip()
        return value or None

    def update_head(self, new_commit: str, *, action: str, message: str) -> None:
        ref = self.read_head_ref()
        old = self.read_head_commit()
        if ref is None:
            self.head_path.write_text(f"{new_commit}\n", encoding="utf-8")
        else:
            self.ref_path(ref).parent.mkdir(parents=True, exist_ok=True)
            self.ref_path(ref).write_text(f"{new_commit}\n", encoding="utf-8")
        self._append_reflog("HEAD", old, new_commit, action, message)
        if ref is not None:
            self._append_reflog(ref, old, new_commit, action, message)

    def set_head_ref(self, ref: str, *, action: str, message: str) -> None:
        old = self.read_head_commit()
        self.head_path.write_text(f"ref: {ref}\n", encoding="utf-8")
        new = self.read_head_commit()
        if new is not None:
            self._append_reflog("HEAD", old, new, action, message)

    def detach_head(self, commit_id: str, *, action: str, message: str) -> None:
        old = self.read_head_commit()
        self.head_path.write_text(f"{commit_id}\n", encoding="utf-8")
        self._append_reflog("HEAD", old, commit_id, action, message)

    def _append_reflog(
        self, ref: str, old: str | None, new: str, action: str, message: str
    ) -> None:
        from .utils.time import now_iso
        import json

        log_path = self.vcs_dir / "logs" / ref
        log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "old": old,
            "new": new,
            "action": action,
            "message": message,
            "created_at": now_iso(),
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
            fh.write("\n")
