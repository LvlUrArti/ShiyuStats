"""Helpers for inspecting raw CSV data files."""

from __future__ import annotations

import csv
from pathlib import Path


def csv_has_data(file_path: str | Path) -> bool:
    """Return True if the CSV file exists and has at least one data row."""
    csv_path = Path(file_path)
    if not csv_path.is_file():
        return False

    with csv_path.open(encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return False
        return any(row for row in reader if any(cell.strip() for cell in row))
