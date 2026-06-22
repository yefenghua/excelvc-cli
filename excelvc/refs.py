from __future__ import annotations

from dataclasses import dataclass

from .objects import ObjectStore
from .repo import Repo, RepoError


@dataclass(frozen=True)
class RefInfo:
    name: str
    commit: str | None
    current: bool = False


def _validate_name(name: str) -> None:
    if not name or name.startswith("-") or ".." in name or "/" in name or name.endswith("."):
        raise RepoError(f"invalid ref name: {name}")


def list_branches(repo: Repo) -> list[RefInfo]:
    current_ref = repo.read_head_ref()
    refs_dir = repo.vcs_dir / "refs" / "heads"
    result: list[RefInfo] = []
    for path in sorted(refs_dir.glob("*")):
        if not path.is_file():
            continue
        ref = f"refs/heads/{path.name}"
        value = path.read_text(encoding="utf-8").strip() or None
        result.append(RefInfo(path.name, value, current_ref == ref))
    return result


def branch_exists(repo: Repo, name: str) -> bool:
    return (repo.vcs_dir / "refs" / "heads" / name).exists()


def create_branch(repo: Repo, name: str, start: str | None = None) -> str:
    _validate_name(name)
    path = repo.vcs_dir / "refs" / "heads" / name
    if path.exists():
        raise RepoError(f"branch already exists: {name}")
    store = ObjectStore(repo)
    commit = store.resolve_commit(start or "HEAD")
    path.write_text(f"{commit}\n", encoding="utf-8")
    repo._append_reflog(f"refs/heads/{name}", None, commit, "branch", f"branch: Created from {start or 'HEAD'}")
    return commit


def delete_branch(repo: Repo, name: str) -> None:
    _validate_name(name)
    if repo.branch_name() == name:
        raise RepoError(f"cannot delete current branch: {name}")
    path = repo.vcs_dir / "refs" / "heads" / name
    if not path.exists():
        raise RepoError(f"branch not found: {name}")
    path.unlink()


def list_tags(repo: Repo) -> list[RefInfo]:
    refs_dir = repo.vcs_dir / "refs" / "tags"
    result: list[RefInfo] = []
    for path in sorted(refs_dir.glob("*")):
        if path.is_file():
            result.append(RefInfo(path.name, path.read_text(encoding="utf-8").strip() or None))
    return result


def create_tag(repo: Repo, name: str, rev: str | None = None) -> str:
    _validate_name(name)
    path = repo.vcs_dir / "refs" / "tags" / name
    if path.exists():
        raise RepoError(f"tag already exists: {name}")
    commit = ObjectStore(repo).resolve_commit(rev or "HEAD")
    path.write_text(f"{commit}\n", encoding="utf-8")
    repo._append_reflog(f"refs/tags/{name}", None, commit, "tag", f"tag: {name}")
    return commit


def delete_tag(repo: Repo, name: str) -> None:
    _validate_name(name)
    path = repo.vcs_dir / "refs" / "tags" / name
    if not path.exists():
        raise RepoError(f"tag not found: {name}")
    path.unlink()

