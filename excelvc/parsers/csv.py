from __future__ import annotations

import csv
from pathlib import Path


def parse_csv(path: Path, encodings: list[str] | None = None) -> dict:
    encodings = encodings or ["utf-8-sig", "utf-8", "gb18030"]
    last_error: Exception | None = None
    text = ""
    encoding_used = encodings[0]
    for encoding in encodings:
        try:
            text = path.read_text(encoding=encoding)
            encoding_used = encoding
            break
        except UnicodeDecodeError as exc:
            last_error = exc
    else:
        assert last_error is not None
        raise last_error

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample) if sample else csv.excel
    except csv.Error:
        dialect = csv.excel
    rows = [list(row) for row in csv.reader(text.splitlines(), dialect)]
    return {
        "type": "csv_snapshot",
        "version": 1,
        "format": "csv",
        "dialect": {
            "delimiter": dialect.delimiter,
            "quotechar": dialect.quotechar,
            "encoding": encoding_used,
        },
        "rows": rows,
    }

