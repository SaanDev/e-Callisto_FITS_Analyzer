"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

# Result tables written as CSV, plain text or JSON, next to the Excel exports.
#
# A table is ``(headers, rows)``; an export has one or more named tables (the
# band-splitting export has Summary, Points and BvR). Every format can add rows
# to a file it made earlier, and refuses one whose columns differ, leaving it
# untouched.
#
# - CSV: the first table goes to ``path``; the others to ``<stem>_<name>.csv``
#   beside it (a CSV file holds one table).
# - TXT: tab-separated sections, each a ``# <name>`` line, a header line and
#   the rows. Appending adds a new section per table.
# - JSON: ``{"format", "version", "tables": {name: [{column: value}, ...]}}``.

from __future__ import annotations

import csv
import json
import math
import os
from typing import Any, Mapping, Sequence

Table = tuple[Sequence[str], Sequence[Sequence[Any]]]

#: File extensions this module writes, as save-dialog filters.
DATA_EXPORT_FILTERS = "Excel Workbook (*.xlsx);;CSV (*.csv);;Text (*.txt);;JSON (*.json)"
DATA_EXPORT_OPEN_FILTER = "Data Files (*.xlsx *.csv *.txt *.json)"
DATA_EXPORT_EXTENSIONS = (".xlsx", ".csv", ".txt", ".json")
JSON_VERSION = 1


def export_format(path: str) -> str:
    """"xlsx", "csv", "txt" or "json" from the file name; "" when it is none of them."""
    ext = os.path.splitext(str(path or ""))[1].lower()
    return ext[1:] if ext in DATA_EXPORT_EXTENSIONS else ""


def path_with_extension(path: str, selected_filter: str = "", default: str = ".xlsx") -> str:
    """``path`` with the extension of the chosen filter when it has none of ours."""
    path = str(path or "")
    if not path or export_format(path):
        return path
    for ext in DATA_EXPORT_EXTENSIONS:
        if f"*{ext}" in str(selected_filter or ""):
            return f"{path}{ext}"
    return f"{path}{default}"


def _plain(value: Any) -> Any:
    """A JSON-safe value: numpy numbers become Python ones, NaN and infinity become None."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, int):
        return value
    return str(value)


def _cell(value: Any) -> str:
    value = _plain(value)
    return "" if value is None else str(value)


def companion_path(path: str, name: str) -> str:
    """``<stem>_<name>.csv`` beside ``path``: where a CSV export puts its other tables."""
    stem, _ext = os.path.splitext(str(path))
    safe = "".join(ch if ch.isalnum() else "_" for ch in str(name)).strip("_").lower() or "table"
    return f"{stem}_{safe}.csv"


def _read_csv_header(path: str) -> tuple[str, ...]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return tuple(next(csv.reader(handle), []))


def _write_csv(path: str, tables: Mapping[str, Table], append: bool) -> list[str]:
    targets = []
    for index, (name, (headers, rows)) in enumerate(tables.items()):
        target = path if index == 0 else companion_path(path, name)
        targets.append((name, target, tuple(str(h) for h in headers), list(rows)))
    # Check every file first, so a refused append changes nothing.
    for name, target, headers, _rows in targets:
        if append and os.path.exists(target) and os.path.getsize(target) > 0:
            if _read_csv_header(target) != headers:
                raise ValueError(f"{os.path.basename(target)} has different columns; choose a file made by this export.")
    written = []
    for index, (name, target, headers, rows) in enumerate(targets):
        if index and not rows and not (append and os.path.exists(target)):
            continue
        adding = append and os.path.exists(target) and os.path.getsize(target) > 0
        with open(target, "a" if adding else "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if not adding:
                writer.writerow(headers)
            writer.writerows([[_cell(value) for value in row] for row in rows])
        written.append(target)
    return written


def _txt_section(name: str, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [f"# {name}", "\t".join(str(h) for h in headers)]
    lines += ["\t".join(_cell(value).replace("\t", " ").replace("\n", " ") for value in row) for row in rows]
    return "\n".join(lines) + "\n\n"


def _write_txt(path: str, tables: Mapping[str, Table], append: bool, title: str) -> list[str]:
    if append and os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        first = next(iter(tables))
        if f"# {first}\n" not in text:
            raise ValueError(f"{os.path.basename(path)} was not made by this export; it has no '{first}' section.")
    adding = append and os.path.exists(path)
    parts = [] if adding else ([f"# {title}\n\n"] if title else [])
    for index, (name, (headers, rows)) in enumerate(tables.items()):
        if index and not rows:
            continue
        parts.append(_txt_section(name, headers, rows))
    with open(path, "a" if adding else "w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(parts))
    return [path]


def _write_json(path: str, tables: Mapping[str, Table], append: bool, format_id: str) -> list[str]:
    document: dict[str, Any] = {"format": format_id, "version": JSON_VERSION, "tables": {}}
    if append and os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            existing = json.load(handle)
        if not isinstance(existing, dict) or existing.get("format") != format_id or not isinstance(existing.get("tables"), dict):
            raise ValueError(f"{os.path.basename(path)} was not made by this export.")
        document = existing
    for index, (name, (headers, rows)) in enumerate(tables.items()):
        if index and not rows and name not in document["tables"]:
            continue
        records = [{str(h): _plain(v) for h, v in zip(headers, row)} for row in rows]
        document["tables"].setdefault(name, []).extend(records)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return [path]


def write_tables(
    path: str,
    tables: Mapping[str, Table],
    *,
    append: bool = False,
    format_id: str = "e-callisto-fits-analyzer-table",
    title: str = "",
) -> list[str]:
    """Write ``tables`` as CSV, TXT or JSON (from the extension of ``path``); returns the files written.

    The first table is always written; the others only when they have rows (or
    are already in the file appended to). Raises ValueError for another
    extension, or when appending to a file this export did not make.
    """
    fmt = export_format(path)
    if fmt == "csv":
        return _write_csv(path, tables, append)
    if fmt == "txt":
        return _write_txt(path, tables, append, title)
    if fmt == "json":
        return _write_json(path, tables, append, format_id)
    raise ValueError(f"Choose a .csv, .txt or .json file (not {os.path.basename(str(path)) or 'nothing'}).")
