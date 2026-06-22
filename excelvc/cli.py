from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from .add import add_paths
from .commands import (
    archive_commit,
    checkout_paths,
    checkout_target,
    clean as clean_untracked,
    config_get,
    config_list,
    config_set,
    config_table_key,
    grep_snapshots,
    ls_files,
    mv_path,
    restore_paths,
    rm_paths,
    show_object,
    switch_to_branch,
)
from .commit import create_commit
from .diff.render_terminal import render_file_diffs
from .diffing import diff_cached, diff_commits, diff_working
from .history import cherry_pick as cherry_pick_commit
from .history import merge as merge_commit
from .history import rebase as rebase_branch
from .history import revert as revert_commit
from .logs import iter_commits, read_reflog
from .refs import create_branch, create_tag, delete_branch, delete_tag, list_branches, list_tags
from .repo import Repo, RepoError
from .reset import has_uncommitted_changes, reset_to
from .stash import apply_stash, create_stash, drop_stash, list_stashes, pop_stash
from .status import get_status


console = Console()
app = typer.Typer(no_args_is_help=True, help="Spreadsheet content version control.")


def _repo() -> Repo:
    try:
        return Repo.find()
    except RepoError as exc:
        console.print(f"error: {exc}", style="red")
        raise typer.Exit(1) from exc


def _short(object_id: str) -> str:
    return object_id.split(":", 1)[1][:7]


def _fail(exc: Exception) -> None:
    console.print(f"error: {exc}", style="red")
    raise typer.Exit(1)


@app.command()
def init() -> None:
    repo, created = Repo.init()
    if created:
        console.print(f"Initialized empty ExcelVC repository in {repo.vcs_dir}")
    else:
        console.print(f"ExcelVC repository already exists in {repo.vcs_dir}")


@app.command()
def add(paths: list[Path] = typer.Argument(..., help="Files or directories to stage.")) -> None:
    repo = _repo()
    try:
        added, ignored = add_paths(repo, tuple(paths))
    except Exception as exc:
        console.print(f"error: failed to add files: {exc}", style="red")
        raise typer.Exit(1) from exc
    for path in added:
        console.print(f"added: {path}")
    for path in ignored:
        console.print(f"ignored: {path}", style="yellow")


@app.command()
def status() -> None:
    repo = _repo()
    result = get_status(repo)
    console.print(f"On branch {result.branch}")
    printed = False
    if result.staged_new or result.staged_modified or result.staged_deleted:
        printed = True
        console.print("\nChanges to be committed:")
        for path in result.staged_new:
            console.print(f"  new file: {path}")
        for path in result.staged_modified:
            console.print(f"  modified: {path}")
        for path in result.staged_deleted:
            console.print(f"  deleted: {path}")
    if result.modified or result.deleted:
        printed = True
        console.print("\nChanges not staged for commit:")
        for path in result.modified:
            console.print(f"  modified: {path}")
        for path in result.deleted:
            console.print(f"  deleted: {path}")
    if result.untracked:
        printed = True
        console.print("\nUntracked files:")
        for path in result.untracked:
            console.print(f"  {path}")
    if not printed:
        console.print("\nnothing to commit, working tree clean")


@app.command()
def commit(message: str = typer.Option(..., "--message", "-m", help="Commit message.")) -> None:
    repo = _repo()
    commit_id, changed = create_commit(repo, message)
    if commit_id is None:
        console.print("nothing to commit")
        return
    console.print(f"[{repo.branch_name()} {_short(commit_id)}] {message}")
    console.print(f" {changed} files changed")


@app.command("log")
def log_cmd(oneline: bool = typer.Option(False, "--oneline")) -> None:
    repo = _repo()
    commits = iter_commits(repo)
    if not commits:
        console.print("no commits yet")
        return
    for commit_id, commit in commits:
        if oneline:
            console.print(f"{_short(commit_id)} {commit.get('message', '')}")
        else:
            author = commit.get("author", {})
            console.print(f"commit {commit_id}")
            console.print(f"Author: {author.get('name', 'local')}")
            console.print(f"Date:   {commit.get('created_at', '')}")
            console.print("")
            console.print(f"    {commit.get('message', '')}")
            console.print("")


@app.command()
def reflog() -> None:
    repo = _repo()
    records = read_reflog(repo)
    for index, record in enumerate(records):
        console.print(
            f"{_short(record['new'])} HEAD@{{{index}}}: "
            f"{record.get('action', '')}: {record.get('message', '')}"
        )


@app.command(
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True}
)
def diff(
    ctx: typer.Context,
    commit_a: Optional[str] = typer.Argument(None),
    commit_b: Optional[str] = typer.Argument(None),
    cached: bool = typer.Option(False, "--cached", help="Compare HEAD and index."),
    sheet: Optional[str] = typer.Option(None, "--sheet", help="Limit workbook diff to one sheet."),
    mode: str = typer.Option("cell", "--mode", help="Diff mode: cell or table."),
) -> None:
    repo = _repo()
    extra_paths = [arg for arg in ctx.args if arg != "--"]
    if commit_a and not commit_b and not cached:
        extra_paths.insert(0, commit_a)
        commit_a = None
    path_filter = set(extra_paths) if extra_paths else None
    if cached:
        diffs = diff_cached(repo, sheet=sheet, paths=path_filter, mode=mode)
    elif commit_a and commit_b:
        diffs = diff_commits(repo, commit_a, commit_b, sheet=sheet, paths=path_filter, mode=mode)
    else:
        diffs = diff_working(repo, sheet=sheet, paths=path_filter, mode=mode)
    rendered = render_file_diffs(diffs)
    if rendered:
        console.print(rendered)


@app.command()
def reset(
    commit: str = typer.Argument(..., help="Commit to reset to."),
    hard: bool = typer.Option(False, "--hard", help="Reset HEAD, index, and working tree."),
    mixed: bool = typer.Option(False, "--mixed", help="Reset HEAD and index."),
    soft: bool = typer.Option(False, "--soft", help="Reset only HEAD."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
) -> None:
    modes = [name for name, enabled in [("hard", hard), ("mixed", mixed), ("soft", soft)] if enabled]
    if len(modes) > 1:
        console.print("error: choose only one reset mode", style="red")
        raise typer.Exit(1)
    mode = modes[0] if modes else "mixed"
    repo = _repo()
    if mode == "hard" and has_uncommitted_changes(repo) and not yes:
        confirmed = typer.confirm("reset --hard will overwrite managed working files. Continue?")
        if not confirmed:
            raise typer.Exit(1)
    commit_id = reset_to(repo, commit, mode=mode)
    console.print(f"HEAD is now at {_short(commit_id)}")


@app.command("config", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def config_cmd(
    ctx: typer.Context,
    action: Optional[str] = typer.Argument(None, help="get, set, or omitted with --list."),
    key: Optional[str] = typer.Argument(None),
    value: Optional[str] = typer.Argument(None),
    list_: bool = typer.Option(False, "--list", help="List all config values."),
) -> None:
    repo = _repo()
    try:
        if list_ or action is None:
            for name, item in config_list(repo):
                console.print(f"{name}={item}")
            return
        if action == "get" and key:
            console.print(config_get(repo, key))
            return
        if action == "set" and key and value is not None:
            config_set(repo, key, value)
            return
        if action == "table-key" and key and value is not None:
            columns = list(ctx.args)
            if not columns:
                raise RepoError("usage: excelvc config table-key <path> <sheet> <column> [column...]")
            config_table_key(repo, key, value, columns)
            return
        raise RepoError("usage: excelvc config --list | config get <key> | config set <key> <value> | config table-key <path> <sheet> <column>...")
    except Exception as exc:
        _fail(exc)


@app.command()
def branch(
    name: Optional[str] = typer.Argument(None),
    delete: bool = typer.Option(False, "--delete", "-d", help="Delete a branch."),
) -> None:
    repo = _repo()
    try:
        if delete:
            if not name:
                raise RepoError("branch name required")
            delete_branch(repo, name)
            console.print(f"Deleted branch {name}")
            return
        if name:
            create_branch(repo, name)
            console.print(f"Created branch {name}")
            return
        for item in list_branches(repo):
            prefix = "*" if item.current else " "
            suffix = f" {_short(item.commit)}" if item.commit else ""
            console.print(f"{prefix} {item.name}{suffix}")
    except Exception as exc:
        _fail(exc)


@app.command()
def switch(
    branch: str = typer.Argument(...),
    create: bool = typer.Option(False, "--create", "-c", help="Create branch before switching."),
    force: bool = typer.Option(False, "--force", help="Discard local changes."),
) -> None:
    repo = _repo()
    try:
        switch_to_branch(repo, branch, create=create, force=force)
        console.print(f"Switched to branch {branch}")
    except Exception as exc:
        _fail(exc)


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def checkout(
    ctx: typer.Context,
    target: Optional[str] = typer.Argument(None),
    force: bool = typer.Option(False, "--force", help="Discard local changes."),
) -> None:
    repo = _repo()
    try:
        args = [arg for arg in ctx.args if arg != "--"]
        if target == "--":
            target = None
        if args or (target and Path(target).suffix):
            paths = [Path(arg) for arg in ([target] if target else []) + args]
            restored = checkout_paths(repo, paths)
            for path in restored:
                console.print(f"restored: {path}")
            return
        if not target:
            raise RepoError("checkout requires a branch, commit, or paths")
        checkout_target(repo, target, force=force)
        console.print(f"Checked out {target}")
    except Exception as exc:
        _fail(exc)


@app.command()
def restore(
    paths: list[Path] = typer.Argument(...),
    staged: bool = typer.Option(False, "--staged", help="Restore paths in the index from HEAD."),
) -> None:
    repo = _repo()
    try:
        restored = restore_paths(repo, paths, staged=staged)
        for path in restored:
            console.print(f"restored: {path}")
    except Exception as exc:
        _fail(exc)


@app.command("rm")
def rm_cmd(
    paths: list[Path] = typer.Argument(...),
    cached: bool = typer.Option(False, "--cached", help="Only remove from index."),
) -> None:
    repo = _repo()
    try:
        removed = rm_paths(repo, paths, cached=cached)
        for path in removed:
            console.print(f"removed: {path}")
    except Exception as exc:
        _fail(exc)


@app.command("mv")
def mv_cmd(source: Path, target: Path) -> None:
    repo = _repo()
    try:
        old, new = mv_path(repo, source, target)
        console.print(f"renamed: {old} -> {new}")
    except Exception as exc:
        _fail(exc)


@app.command("ls-files")
def ls_files_cmd() -> None:
    repo = _repo()
    for path in ls_files(repo):
        console.print(path)


@app.command()
def tag(
    name: Optional[str] = typer.Argument(None),
    commit: Optional[str] = typer.Argument(None),
    delete: bool = typer.Option(False, "--delete", "-d", help="Delete a tag."),
) -> None:
    repo = _repo()
    try:
        if delete:
            if not name:
                raise RepoError("tag name required")
            delete_tag(repo, name)
            console.print(f"Deleted tag {name}")
            return
        if name:
            create_tag(repo, name, commit)
            console.print(f"Created tag {name}")
            return
        for item in list_tags(repo):
            console.print(item.name)
    except Exception as exc:
        _fail(exc)


@app.command()
def show(rev: str = typer.Argument("HEAD")) -> None:
    repo = _repo()
    try:
        console.print(show_object(repo, rev))
    except Exception as exc:
        _fail(exc)


@app.command()
def clean(
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Show what would be removed."),
    force: bool = typer.Option(False, "--force", "-f", help="Remove untracked supported files."),
) -> None:
    repo = _repo()
    if not dry_run and not force:
        console.print("error: clean requires -n or -f", style="red")
        raise typer.Exit(1)
    removed = clean_untracked(repo, force=force)
    for path in removed:
        console.print(f"{'removed' if force else 'would remove'}: {path}")


@app.command("grep")
def grep_cmd(pattern: str) -> None:
    repo = _repo()
    for match in grep_snapshots(repo, pattern):
        console.print(match)


@app.command("archive")
def archive_cmd(
    commit: str = typer.Argument("HEAD"),
    output: Path = typer.Option(..., "--output", "-o", help="Output zip file."),
) -> None:
    repo = _repo()
    try:
        archive_commit(repo, commit, output)
        console.print(f"wrote: {output}")
    except Exception as exc:
        _fail(exc)


@app.command()
def stash(
    action: Optional[str] = typer.Argument(None, help="list, apply, pop, drop, or omitted to push."),
    ref: Optional[str] = typer.Argument(None),
    message: Optional[str] = typer.Option(None, "--message", "-m"),
) -> None:
    repo = _repo()
    try:
        if action is None or action == "push":
            item = create_stash(repo, message)
            console.print(f"Saved working directory and index state {item['id'].split(':', 1)[1][:7]}: {item['message']}")
            return
        if action == "list":
            for index, item in enumerate(list_stashes(repo)):
                console.print(f"stash@{{{index}}}: {item['message']}")
            return
        if action == "apply":
            item = apply_stash(repo, ref)
            console.print(f"Applied stash: {item['message']}")
            return
        if action == "pop":
            item = pop_stash(repo, ref)
            console.print(f"Applied and dropped stash: {item['message']}")
            return
        if action == "drop":
            item = drop_stash(repo, ref)
            console.print(f"Dropped stash: {item['message']}")
            return
        raise RepoError("usage: excelvc stash [list|apply|pop|drop] [stash@{n}]")
    except Exception as exc:
        _fail(exc)


@app.command("cherry-pick")
def cherry_pick_cmd(commit: str) -> None:
    repo = _repo()
    try:
        commit_id = cherry_pick_commit(repo, commit)
        console.print(f"[{repo.branch_name()} {_short(commit_id)}] cherry-picked {commit}")
    except Exception as exc:
        _fail(exc)


@app.command("revert")
def revert_cmd(commit: str) -> None:
    repo = _repo()
    try:
        commit_id = revert_commit(repo, commit)
        console.print(f"[{repo.branch_name()} {_short(commit_id)}] reverted {commit}")
    except Exception as exc:
        _fail(exc)


@app.command("merge")
def merge_cmd(commit: str) -> None:
    repo = _repo()
    try:
        commit_id, status = merge_commit(repo, commit)
        if commit_id:
            console.print(f"{status}: {_short(commit_id)}")
        else:
            console.print(status)
    except Exception as exc:
        _fail(exc)


@app.command("rebase")
def rebase_cmd(commit: str) -> None:
    repo = _repo()
    try:
        commits = rebase_branch(repo, commit)
        if commits:
            console.print(f"Successfully rebased {len(commits)} commits")
        else:
            console.print("Current branch is up to date")
    except Exception as exc:
        _fail(exc)


if __name__ == "__main__":
    app()
