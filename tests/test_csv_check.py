import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from csv_check.core import Rules, validate_file
from csv_check.cli import main


class CSVTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "input.csv"

    def check(self, text, **rules):
        self.path.write_text(text, encoding="utf-8")
        return validate_file(self.path, Rules.from_dict(rules))

    def codes(self, result):
        return [i.code for i in result.issues]

    def test_valid(self):
        self.assertTrue(self.check("id,date\n1,2024-02-29\n", required_columns=["id"],
                                   date_columns={"date": "%Y-%m-%d"}).valid)

    def test_missing(self):
        self.assertEqual(self.codes(self.check("id\n1\n", required_columns=["date"])),
                         ["missing_column"])

    def test_full_duplicate(self):
        result = self.check("id,date\n1,x\n1,x\n")
        self.assertEqual(self.codes(result), ["duplicate_row"])
        self.assertEqual(result.issues[0].first_line, 2)
        self.assertEqual(result.issues[0].line, 3)

    def test_key_duplicate(self):
        self.assertEqual(self.codes(self.check("id,name\n1,a\n1,b\n", duplicate_key=["id"])),
                         ["duplicate_row"])

    def test_duplicate_disabled(self):
        self.assertTrue(self.check("id\n1\n1\n", check_duplicates=False).valid)

    def test_invalid_dates(self):
        result = self.check("date\n2025-02-29\n2024-2-1\n2024-02-01\n",
                            date_columns={"date": "%Y-%m-%d"})
        self.assertEqual(self.codes(result), ["invalid_date", "invalid_date"])

    def test_blank_date(self):
        self.assertTrue(self.check('date\n""\n', date_columns={"date": "%Y-%m-%d"},
                                   allow_blank_dates=True).valid)

    def test_blank_date_default(self):
        self.assertEqual(self.codes(self.check('date\n""\n', date_columns={"date": "%Y-%m-%d"})),
                         ["invalid_date"])

    def test_width(self):
        self.assertEqual(self.codes(self.check("id,name\n1\n2,a,b\n")), ["row_width", "row_width"])

    def test_bom_and_delimiter(self):
        self.assertTrue(self.check("\ufeffid;name\n1;a\n", delimiter=";",
                                   required_columns=["id"]).valid)

    def test_multiline(self):
        result = self.check('id,name\n1,"hello\nworld"\n1,"hello\nworld"\n')
        self.assertEqual(result.issues[0].line, 4)
        self.assertEqual(result.issues[0].first_line, 2)

    def test_empty(self):
        self.assertEqual(self.codes(self.check("")), ["missing_header"])

    def test_headers(self):
        self.assertEqual(self.codes(self.check("id,,id\n")), ["blank_header", "duplicate_header"])

    def test_bad_quoting(self):
        self.assertEqual(self.codes(self.check('id\n"unfinished\n')), ["malformed_csv"])

    def test_missing_file(self):
        self.assertIsNotNone(validate_file(self.path, Rules()).input_error)

    def test_invalid_utf8(self):
        self.path.write_bytes(b"\xff")
        self.assertIsNotNone(validate_file(self.path, Rules()).input_error)

    def test_limit(self):
        self.path.write_text("id\n1\n1\n1\n", encoding="utf-8")
        result = validate_file(self.path, Rules(), max_issues=1)
        self.assertEqual(result.issue_count, 2)
        self.assertEqual(len(result.issues), 1)

    def test_config(self):
        for rules in [{"required_columns": "id"}, {"unknown": True}, {"duplicate_key": []},
                      {"delimiter": "\n"}, {"check_duplicates": 1}, {"date_columns": []},
                      {"required_columns": ["id", "id"]}]:
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                Rules.from_dict(rules)

    def test_cli_json(self):
        self.path.write_text("id\n1\n1\n", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([str(self.path), "--format", "json"]), 1)
        report = json.loads(output.getvalue())
        self.assertFalse(report["valid"])
        self.assertEqual(report["files"][0]["issue_count"], 1)

    def test_cli_success(self):
        self.path.write_text("id\n1\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.path)]), 0)

    def test_cli_unreadable(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.path)]), 2)

    def test_config_file_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.path), "--config", str(self.path)]), 2)


if __name__ == "__main__":
    unittest.main()
