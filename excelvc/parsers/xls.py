from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any


def _address(row: int, col: int) -> str:
    col_num = col + 1
    letters = ""
    while col_num:
        col_num, rem = divmod(col_num - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row + 1}"


def _value_and_type(book: Any, cell: Any) -> tuple[Any, str]:
    import xlrd

    if cell.ctype == xlrd.XL_CELL_DATE:
        dt = datetime(*xlrd.xldate_as_tuple(cell.value, book.datemode))
        return dt.isoformat(timespec="seconds"), "date"
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        return cell.value, "number"
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value), "boolean"
    if cell.ctype == xlrd.XL_CELL_ERROR:
        return str(cell.value), "error"
    return cell.value, "str"


def parse_xls(path: Path) -> dict:
    import xlrd

    book = xlrd.open_workbook(path)
    sheets: list[dict] = []
    for index, sheet in enumerate(book.sheets()):
        cells: list[dict] = []
        for row in range(sheet.nrows):
            for col in range(sheet.ncols):
                cell = sheet.cell(row, col)
                if cell.ctype == xlrd.XL_CELL_EMPTY:
                    continue
                value, data_type = _value_and_type(book, cell)
                cells.append(
                    {
                        "address": _address(row, col),
                        "row": row + 1,
                        "column": col + 1,
                        "value": value,
                        "formula": None,
                        "data_type": data_type,
                    }
                )
        sheets.append(
            {
                "name": sheet.name,
                "index": index,
                "max_row": sheet.nrows,
                "max_column": sheet.ncols,
                "cells": cells,
                "merged_cells": [],
            }
        )
    return {
        "type": "workbook_snapshot",
        "version": 1,
        "format": "xls",
        "sheets": sheets,
    }

