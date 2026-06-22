from __future__ import annotations

from pathlib import Path

from .csv import parse_csv
from .xls import parse_xls
from .xlsx import parse_xlsx


def parse_file(path: Path, config: dict | None = None) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return parse_xlsx(path)
    if suffix == ".xls":
        return parse_xls(path)
    if suffix == ".csv":
        encodings = None
        if config:
            encodings = config.get("csv", {}).get("encodings")
        return parse_csv(path, encodings=encodings)
    raise ValueError(f"unsupported file format: {path}")

