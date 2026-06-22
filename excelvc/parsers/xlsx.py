from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def _cell_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value


def _data_type(cell) -> str:
    if cell.data_type == "f":
        return "formula"
    if cell.is_date:
        return "date"
    if cell.data_type == "n":
        return "number"
    if cell.data_type == "b":
        return "boolean"
    if cell.data_type == "e":
        return "error"
    if cell.data_type == "s":
        return "str"
    return str(cell.data_type)


def parse_xlsx(path: Path) -> dict:
    workbook = load_workbook(path, data_only=False, read_only=False)
    sheets: list[dict] = []
    for index, sheet in enumerate(workbook.worksheets):
        cells: list[dict] = []
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                formula = cell.value if cell.data_type == "f" else None
                value = None if formula else _cell_value(cell.value)
                cells.append(
                    {
                        "address": f"{get_column_letter(cell.column)}{cell.row}",
                        "row": cell.row,
                        "column": cell.column,
                        "value": value,
                        "formula": formula,
                        "data_type": _data_type(cell),
                    }
                )
        sheets.append(
            {
                "name": sheet.title,
                "index": index,
                "max_row": sheet.max_row,
                "max_column": sheet.max_column,
                "cells": sorted(cells, key=lambda c: (c["row"], c["column"])),
                "merged_cells": sorted(str(rng) for rng in sheet.merged_cells.ranges),
            }
        )
    return {
        "type": "workbook_snapshot",
        "version": 1,
        "format": "xlsx",
        "sheets": sheets,
    }

