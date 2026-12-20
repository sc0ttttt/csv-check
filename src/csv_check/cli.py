"""Command-line interface and machine-readable reports."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import sys
from pathlib import Path

from . import __version__
from .core import Rules, validate_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="csv-check", description="Validate CSV files before import.")
    parser.add_argument("files", nargs="+", help="CSV paths to validate")
    parser.add_argument("--config", type=Path, help="JSON rule configuration")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format")
    parser.add_argument("--max-issues", type=int, default=100, help="Maximum displayed issues per file")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.max_issues < 1:
        parser.error("--max-issues must be positive")
    try:
        rules = Rules.from_dict(json.loads(args.config.read_text(encoding="utf-8-sig"))
                                if args.config else {})
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    results = [validate_file(path, rules, args.max_issues) for path in args.files]
    code = 2 if any(r.input_error for r in results) else int(any(not r.valid for r in results))
    if args.format == "json":
        print(json.dumps({"valid": code == 0, "exit_code": code,
                          "files": [{**asdict(r), "valid": r.valid,
                                     "omitted_issues": r.issue_count - len(r.issues)}
                                    for r in results]}, ensure_ascii=True, indent=2))
    else:
        for r in results:
            state = "ERROR" if r.input_error else ("PASS" if r.valid else "FAIL")
            # Escape special characters in untrusted filenames and headers.
            print(f"{state} {r.file!r}: {r.rows_checked} rows, {r.issue_count} issues")
            if r.input_error:
                print(f"  {r.input_error}")
            for issue in r.issues:
                location = f"line {issue.line}" + (f", column {issue.column!r}" if issue.column else "")
                first = f" (first at line {issue.first_line})" if issue.first_line else ""
                print(f"  {location}: {issue.code}: {issue.message!r}{first}")
            omitted = r.issue_count - len(r.issues)
            if omitted:
                print(f"  ... {omitted} more issues")
    return code
