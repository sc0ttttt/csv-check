# CSV Check

A small, dependency-free Python command-line tool that catches common CSV problems before importing data into a database. Designed for local checks and automated CI.

## Quick start

Requires Python 3.10 or newer. Clone or download this repository, then from its root:

```sh
python -m pip install .
csv-check --config examples/rules.json examples/valid.csv
csv-check --config examples/rules.json examples/invalid.csv
```

Example failure (the example file intentionally contains bad data):

```text
FAIL 'examples/invalid.csv': 2 rows, 2 issues
  line 2, column 'order_date': invalid_date: 'Date does not match %Y-%m-%d.'
  line 3: duplicate_row: 'Duplicate row or configured key.' (first at line 2)
```

Without a configuration file, CSV Check checks structural integrity and exact duplicate rows. Date and required-column checks must be configured explicitly.

## Configure validation

Create a JSON file like this:

```json
{
  "required_columns": ["order_id", "customer", "order_date"],
  "date_columns": {"order_date": "%Y-%m-%d"},
  "duplicate_key": ["order_id"],
  "check_duplicates": true,
  "allow_blank_dates": false,
  "delimiter": ","
}
```

| Rule | Default | Description |
| --- | --- | --- |
| required_columns | [] | Case-sensitive column names that must exist |
| date_columns | {} | Column-to-Python-strptime format mapping; these columns must exist |
| duplicate_key | null | Exact full-row matching by default; otherwise match configured columns |
| check_duplicates | true | Enable duplicate checks |
| allow_blank_dates | false | Permit whitespace-only or empty dates |
| delimiter | comma | One-character CSV delimiter |

Dates must match the specified format exactly, e.g. `%Y-%m-%d` for ISO dates or `%d/%m/%Y` for day-first dates. Use numeric formats for predictable cross-platform behavior. CSV Check also rejects empty headers, duplicated header names, wrong field counts and CSV parser errors.

```sh
csv-check --config examples/rules.json data/orders.csv data/refunds.csv
csv-check --format json --max-issues 50 --config examples/rules.json data/orders.csv
```

Exit codes: **0** all inputs pass; **1** at least one validation issue; **2** invalid configuration, CLI usage or unreadable input. JSON reports retain per-file counts, physical line numbers and omitted issue counts.

## GitHub Actions

The repository includes an automated test workflow and a working sample data check. In your own repository, after adding CSV Check source as a local directory called `csv-check`, use the following step in a workflow that checks out your repository and sets up Python:

```yaml
- name: Install CSV Check
  run: python -m pip install ./csv-check
- name: Validate before database import
  run: csv-check --config csv-rules.json data/orders.csv
```

Set the file paths to your own data and rules. A failed check will stop subsequent steps by default. Do not commit sensitive production CSV data to a public repository.

## Scope and limitations

- Reads UTF-8 CSV files (with or without BOM); commas and standard double quotes by default.
- Compares exact decoded field strings; it does not normalize case, whitespace or Unicode.
- Uses an in-memory map for duplicate keys. Extremely large files may need an external-memory implementation.
- Does not modify data, upload files, or automatically connect to databases. Reports omit cell values but may contain paths and column names.
- Header-only files pass if configured columns exist. This is not a complete schema, security or database constraint validator.
- This is the initial release, not a claim of existing adoption or external contributions.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) to report issues or propose changes. See [LICENSE](LICENSE) for MIT licensing.
