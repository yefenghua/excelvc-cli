from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from .add import add_paths
from .commit import create_commit
from .diff.render_terminal import render_file_diffs
from .diffing import diff_cached, diff_commits, diff_working
from .logs import iter_commits, read_reflog
from .repo import Repo, RepoError
from .reset import has_uncommitted_changes, reset_hard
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
) -> None:
    repo = _repo()
    extra_paths = [arg for arg in ctx.args if arg != "--"]
    if commit_a and not commit_b and not cached:
        extra_paths.insert(0, commit_a)
        commit_a = None
    path_filter = set(extra_paths) if extra_paths else None
    if cached:
        diffs = diff_cached(repo, sheet=sheet, paths=path_filter)
    elif commit_a and commit_b:
        diffs = diff_commits(repo, commit_a, commit_b, sheet=sheet, paths=path_filter)
    else:
        diffs = diff_working(repo, sheet=sheet, paths=path_filter)
    rendered = render_file_diffs(diffs)
    if rendered:
        console.print(rendered)


@app.command()
def reset(
    commit: str = typer.Argument(..., help="Commit to reset to."),
    hard: bool = typer.Option(False, "--hard", help="Reset HEAD, index, and working tree."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
) -> None:
    if not hard:
        console.print("error: MVP only supports reset --hard <commit>", style="red")
        raise typer.Exit(1)
    repo = _repo()
    if has_uncommitted_changes(repo) and not yes:
        confirmed = typer.confirm("reset --hard will overwrite managed working files. Continue?")
        if not confirmed:
            raise typer.Exit(1)
    commit_id = reset_hard(repo, commit)
    console.print(f"HEAD is now at {_short(commit_id)}")


if __name__ == "__main__":
    app()
