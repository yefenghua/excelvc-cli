from __future__ import annotations

from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "default_branch": "main",
    "user": {
        "name": "local",
        "email": None,
    },
    "diff": {
        "show_formulas": True,
        "show_merged_cells": True,
        "show_styles": False,
    },
    "csv": {
        "encodings": ["utf-8-sig", "utf-8", "gb18030"],
    },
    "ignore": ["~$*.xlsx"],
}

