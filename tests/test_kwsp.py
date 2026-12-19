"""Tests for the draft EPF estimate."""
import unittest
from pathlib import Path

from analysis.kwsp import account_split, contributions, missing_months, salary_from_contribution
from parsers.kwsp import parse_statement

SAMPLE = Path(__file__).with_name("fixtures") / "kwsp_sample.txt"


class KwspTests(unittest.TestCase):
    def test_rates_by_wage_and_age(self):
        self.assertEqual(contributions(3000, 30), {"employee": 330.0, "employer": 390.0, "total": 720.0})
        self.assertEqual(contributions(6000, 30)["employer"], 720.0)
        self.assertEqual(contributions(3000, 60), {"employee": 0.0, "employer": 120.0, "total": 120.0})

    def test_statement_amounts(self):
        data = parse_statement(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual((data["year"], data["date"], data["total"]), (2026, "2026-12-15", 2940.0))
        self.assertEqual(data["accounts"]["Persaraan"]["balance"], 2205.0)
        self.assertEqual([c["month"] for c in data["contributions"]], ["2026-09", "2026-11"])
        self.assertEqual(data["contributions"][0]["employer"], 390.0)
        self.assertEqual(data["warnings"], [])
        self.assertNotIn("ALI", str(data))
        self.assertEqual(missing_months(data["contributions"]), ["2026-10"])
        self.assertEqual(salary_from_contribution(330), 3000.0)

    def test_other_documents_and_bad_totals(self):
        with self.assertRaises(ValueError):
            parse_statement("Maybank statement")
        broken = SAMPLE.read_text(encoding="utf-8").replace("Nov-26", "???")
        self.assertEqual(len(parse_statement(broken)["warnings"]), 1)

    def test_account_split_adds_up(self):
        self.assertEqual(sum(account_split(720).values()), 720.0)


if __name__ == "__main__":
    unittest.main()
