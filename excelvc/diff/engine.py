from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FileDiff:
    path: str
    status: str
    lines: list[str] = field(default_factory=list)


def diff_trees(
    old_entries: dict[str, dict],
    new_entries: dict[str, dict],
    old_snapshots: dict[str, dict],
    new_snapshots: dict[str, dict],
    *,
    sheet_filter: str | None = None,
    path_filter: set[str] | None = None,
) -> list[FileDiff]:
    result: list[FileDiff] = []
    for path in sorted(set(old_entries) | set(new_entries)):
        if path_filter and path not in path_filter:
            continue
        old_entry = old_entries.get(path)
        new_entry = new_entries.get(path)
        if old_entry and not new_entry:
            snapshot = old_snapshots[path]
            result.append(FileDiff(path, "deleted", _render_snapshot(snapshot, "-", sheet_filter)))
            continue
        if new_entry and not old_entry:
            snapshot = new_snapshots[path]
            result.append(FileDiff(path, "added", _render_snapshot(snapshot, "+", sheet_filter)))
            continue
        assert old_entry and new_entry
        if old_entry.get("snapshot_id") == new_entry.get("snapshot_id"):
            continue
        old_snapshot = old_snapshots[path]
        new_snapshot = new_snapshots[path]
        lines = diff_snapshots(old_snapshot, new_snapshot, sheet_filter=sheet_filter)
        if lines:
            result.append(FileDiff(path, "modified", lines))
    return result


def diff_snapshots(old: dict, new: dict, *, sheet_filter: str | None = None) -> list[str]:
    if old.get("format") == "csv" or old.get("type") == "csv_snapshot":
        return _diff_csv(old, new)
    return _diff_workbook(old, new, sheet_filter=sheet_filter)


def _display_cell(cell: dict) -> str:
    if cell.get("formula") is not None:
        return f"{cell['address']}\tformula: {cell['formula']}"
    return f"{cell['address']}\t{_format_value(cell.get('value'))}"


def _format_value(value: Any) -> str:
    if value is None:
        return "null"
    return str(value)


def _render_snapshot(snapshot: dict, prefix: str, sheet_filter: str | None) -> list[str]:
    if snapshot.get("type") == "csv_snapshot":
        lines = [f"[CSV]"]
        for row_index, row in enumerate(snapshot.get("rows", []), start=1):
            for col_index, value in enumerate(row, start=1):
                lines.append(f"{prefix} row {row_index} col {col_index}\t{value}")
        return lines

    lines: list[str] = []
    for sheet in snapshot.get("sheets", []):
        if sheet_filter and sheet["name"] != sheet_filter:
            continue
        lines.append(f"{prefix} Sheet: {sheet['name']}")
        for cell in sheet.get("cells", []):
            lines.append(f"{prefix} {_display_cell(cell)}")
        for merged in sheet.get("merged_cells", []):
            lines.append(f"{prefix} merged: {merged}")
    return lines


def _diff_workbook(old: dict, new: dict, *, sheet_filter: str | None) -> list[str]:
    lines: list[str] = []
    old_sheets = {sheet["name"]: sheet for sheet in old.get("sheets", [])}
    new_sheets = {sheet["name"]: sheet for sheet in new.get("sheets", [])}
    for name in sorted(set(old_sheets) | set(new_sheets)):
        if sheet_filter and name != sheet_filter:
            continue
        old_sheet = old_sheets.get(name)
        new_sheet = new_sheets.get(name)
        if old_sheet and not new_sheet:
            lines.extend(_render_snapshot({"sheets": [old_sheet]}, "-", None))
            continue
        if new_sheet and not old_sheet:
            lines.extend(_render_snapshot({"sheets": [new_sheet]}, "+", None))
            continue
        assert old_sheet and new_sheet
        sheet_lines = _diff_sheet(old_sheet, new_sheet)
        if sheet_lines:
            lines.append(f"[Sheet: {name}]")
            lines.extend(sheet_lines)
    return lines


def _diff_sheet(old: dict, new: dict) -> list[str]:
    lines: list[str] = []
    old_cells = {cell["address"]: cell for cell in old.get("cells", [])}
    new_cells = {cell["address"]: cell for cell in new.get("cells", [])}
    for address in sorted(set(old_cells) | set(new_cells), key=_cell_sort_key):
        old_cell = old_cells.get(address)
        new_cell = new_cells.get(address)
        if old_cell and not new_cell:
            lines.append(f"- {_display_cell(old_cell)}")
        elif new_cell and not old_cell:
            lines.append(f"+ {_display_cell(new_cell)}")
        elif old_cell and new_cell:
            old_key = (
                old_cell.get("value"),
                old_cell.get("formula"),
                old_cell.get("data_type"),
            )
            new_key = (
                new_cell.get("value"),
                new_cell.get("formula"),
                new_cell.get("data_type"),
            )
            if old_key != new_key:
                lines.append(f"~ {address}")
                if old_cell.get("value") != new_cell.get("value"):
                    lines.append(f"- value: {_format_value(old_cell.get('value'))}")
                    lines.append(f"+ value: {_format_value(new_cell.get('value'))}")
                if old_cell.get("formula") != new_cell.get("formula"):
                    lines.append(f"- formula: {_format_value(old_cell.get('formula'))}")
                    lines.append(f"+ formula: {_format_value(new_cell.get('formula'))}")
                if old_cell.get("data_type") != new_cell.get("data_type"):
                    lines.append(f"- type: {old_cell.get('data_type')}")
                    lines.append(f"+ type: {new_cell.get('data_type')}")
    old_merged = set(old.get("merged_cells", []))
    new_merged = set(new.get("merged_cells", []))
    for merged in sorted(old_merged - new_merged):
        lines.append(f"- merged: {merged}")
    for merged in sorted(new_merged - old_merged):
        lines.append(f"+ merged: {merged}")
    return lines


def _cell_sort_key(address: str) -> tuple[int, int]:
    letters = "".join(ch for ch in address if ch.isalpha())
    digits = "".join(ch for ch in address if ch.isdigit())
    col = 0
    for ch in letters:
        col = col * 26 + ord(ch.upper()) - 64
    return int(digits or 0), col


def _diff_csv(old: dict, new: dict) -> list[str]:
    lines = ["[CSV]"]
    old_rows = old.get("rows", [])
    new_rows = new.get("rows", [])
    max_rows = max(len(old_rows), len(new_rows))
    for row_idx in range(max_rows):
        old_row = old_rows[row_idx] if row_idx < len(old_rows) else []
        new_row = new_rows[row_idx] if row_idx < len(new_rows) else []
        max_cols = max(len(old_row), len(new_row))
        for col_idx in range(max_cols):
            old_value = old_row[col_idx] if col_idx < len(old_row) else None
            new_value = new_row[col_idx] if col_idx < len(new_row) else None
            if old_value == new_value:
                continue
            coord = f"row {row_idx + 1} col {col_idx + 1}"
            if old_value is not None:
                lines.append(f"- {coord}\t{old_value}")
            if new_value is not None:
                lines.append(f"+ {coord}\t{new_value}")
    return lines if len(lines) > 1 else []

