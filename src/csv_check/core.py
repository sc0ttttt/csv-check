"""Pure-Python validation with structured, value-free diagnostics."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Rules:
    required_columns: tuple[str, ...] = ()
    date_columns: dict[str, str] = field(default_factory=dict)
    duplicate_key: tuple[str, ...] | None = None
    check_duplicates: bool = True
    delimiter: str = ","
    allow_blank_dates: bool = False

    @classmethod
    def from_dict(cls, data: Any) -> Rules:
        if not isinstance(data, dict):
            raise ValueError("Configuration must be a JSON object.")
        unknown = data.keys() - {
            "required_columns", "date_columns", "duplicate_key",
            "check_duplicates", "delimiter", "allow_blank_dates",
        }
        if unknown:
            raise ValueError("Unknown configuration keys: " + ", ".join(sorted(unknown)))
        def names(key: str, default: Any) -> tuple[str, ...] | None:
            value = data.get(key, default)
            if value is None and key == "duplicate_key":
                return None
            if not isinstance(value, list) or any(
                not isinstance(name, str) or not name.strip() for name in value
            ) or len(set(value)) != len(value):
                raise ValueError(f"{key} must be a list of unique nonempty strings.")
            if key == "duplicate_key" and not value:
                raise ValueError("duplicate_key cannot be empty.")
            return tuple(value)
        dates = data.get("date_columns", {})
        if not isinstance(dates, dict) or any(
            not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v
            for k, v in dates.items()
        ):
            raise ValueError("date_columns must map column names to nonempty date formats.")
        delimiter = data.get("delimiter", ",")
        if not isinstance(delimiter, str) or len(delimiter) != 1 or delimiter in '\r\n\x00"':
            raise ValueError("delimiter must be one character other than a newline, NUL, or quote.")
        for key in ("check_duplicates", "allow_blank_dates"):
            if key in data and not isinstance(data[key], bool):
                raise ValueError(f"{key} must be a boolean.")
        return cls(
            required_columns=names("required_columns", []),
            date_columns=dates,
            duplicate_key=names("duplicate_key", None),
            check_duplicates=data.get("check_duplicates", True),
            delimiter=delimiter,
            allow_blank_dates=data.get("allow_blank_dates", False),
        )


@dataclass(frozen=True)
class Issue:
    code: str
    line: int
    message: str
    column: str | None = None
    first_line: int | None = None


@dataclass
class Result:
    file: str
    rows_checked: int = 0
    issue_count: int = 0
    issues: list[Issue] = field(default_factory=list)
    input_error: str | None = None

    @property
    def valid(self) -> bool:
        return not self.issue_count and self.input_error is None


def validate_file(path: str | Path, rules: Rules, max_issues: int = 100) -> Result:
    """Validate one UTF-8 CSV; report physical starting line numbers."""
    if max_issues < 1:
        raise ValueError("max_issues must be positive")
    result = Result(str(path))
    def add(code: str, line: int, message: str, column: str | None = None,
            first_line: int | None = None) -> None:
        result.issue_count += 1
        if len(result.issues) < max_issues:
            result.issues.append(Issue(code, line, message, column, first_line))

    try:
        with open(path, encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, delimiter=rules.delimiter, strict=True)
            header = next(reader, None)
            if not header:
                add("missing_header", 1, "CSV has no header.")
                return result
            positions = {}
            for index, name in enumerate(header):
                if not name.strip():
                    add("blank_header", 1, "Header contains an empty column name.")
                elif name in positions:
                    add("duplicate_header", 1, "Header repeats a column name.", name)
                else:
                    positions[name] = index
            needed = dict.fromkeys((*rules.required_columns, *rules.date_columns,
                                    *(rules.duplicate_key or ())))
            for name in needed:
                if name not in positions:
                    add("missing_column", 1, "Required column is missing.", name)
            seen: dict[tuple[str, ...], int] = {}
            key_enabled = rules.check_duplicates and (
                rules.duplicate_key is None or all(n in positions for n in rules.duplicate_key))
            while True:
                line = reader.line_num + 1
                try:
                    row = next(reader)
                except StopIteration:
                    break
                result.rows_checked += 1
                if len(row) != len(header):
                    add("row_width", line, f"Expected {len(header)} fields; found {len(row)}.")
                    continue
                if key_enabled:
                    key = tuple(row if rules.duplicate_key is None else
                                (row[positions[n]] for n in rules.duplicate_key))
                    if key in seen:
                        add("duplicate_row", line, "Duplicate row or configured key.",
                            first_line=seen[key])
                    else:
                        seen[key] = line
                for name, fmt in rules.date_columns.items():
                    if name not in positions:
                        continue
                    value = row[positions[name]]
                    if rules.allow_blank_dates and not value.strip():
                        continue
                    try:
                        parsed = datetime.strptime(value, fmt)
                        # strptime accepts unpadded dates; require the configured format exactly.
                        if parsed.strftime(fmt) != value:
                            raise ValueError
                    except (ValueError, OverflowError):
                        add("invalid_date", line, f"Date does not match {fmt}.", name)
    except csv.Error:
        add("malformed_csv", reader.line_num or 1, "CSV parser rejected malformed content.")
    except (OSError, UnicodeError) as exc:
        result.input_error = f"Cannot read UTF-8 CSV ({type(exc).__name__})."
    return result
