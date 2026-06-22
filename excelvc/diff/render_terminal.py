from __future__ import annotations

from .engine import FileDiff


def render_file_diffs(diffs: list[FileDiff]) -> str:
    chunks: list[str] = []
    for diff in diffs:
        chunks.append(f"diff --excelvc a/{diff.path} b/{diff.path}")
        chunks.extend(diff.lines)
    return "\n".join(chunks)

