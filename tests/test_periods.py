import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analysis.periods import OTHER_MONTHS, clean_period, compare
from analysis.wrapped import year_review
from storage import database
from ui.tabs.periods import month_range
from ui.tabs.wrapped import story_slides


def statements():
    rows = []
    for month, pay in ((3, 1000.0), (4, 1500.0), (5, 1500.0), (10, 4000.0)):
        rows.append((f"2026-{month:02d}-01", "ACME SALARY", pay, "Salary / Income", "Income"))
        rows.append((f"2026-{month:02d}-05", "ZUS COFFEE", -600.0, "Food & Dining", "Expense"))
    data = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type"])
    data["Date"] = pd.to_datetime(data["Date"])
    data["tx_hash"] = [f"h{i}" for i in range(len(data))]
    return data


def period(name, start, end):
    return clean_period(name, start, end)


class CompareTests(unittest.TestCase):
    def test_totals_and_averages_use_months_with_statements(self):
        internship, others = compare(statements(), [period("Internship", "2026-04", "2026-09")])
        self.assertEqual((internship["months"], internship["with_data"]), (6, 2))
        self.assertEqual(internship["income"], 3000.0)
        self.assertEqual(internship["income_month"], 1500.0)
        self.assertEqual(internship["spent_month"], 600.0)
        self.assertEqual(internship["kept_month"], 900.0)
        self.assertEqual(others["name"], OTHER_MONTHS)
        self.assertEqual(others["income"], 5000.0)  # March and October

    def test_periods_may_overlap_and_are_cut_to_the_year(self):
        periods = [period("Part time", "2026-05", "2026-10"), period("Study", "2025-06", "2026-04")]
        study, part_time, *rest = compare(statements(), periods, year=2026)
        self.assertEqual(study["name"], "Study")
        self.assertEqual(study["start"], pd.Period("2026-01"))
        self.assertEqual(study["income"], 2500.0)
        self.assertEqual(part_time["income"], 5500.0)
        self.assertEqual(rest, [])  # every month is in a period
        self.assertEqual(compare(statements(), [period("Old", "2024-01", "2024-02")], year=2026), [])

    def test_bad_periods_are_refused(self):
        for name, start, end in ((" ", "2026-04", "2026-05"), ("Back", "2026-05", "2026-04")):
            with self.assertRaises(ValueError):
                clean_period(name, start, end)

    def test_month_range(self):
        self.assertEqual(month_range(pd.Period("2026-04"), pd.Period("2026-09")), "Apr – Sep 2026")
        self.assertEqual(month_range(pd.Period("2025-11"), pd.Period("2026-02")), "Nov 2025 – Feb 2026")
        self.assertEqual(month_range(pd.Period("2026-04"), pd.Period("2026-04")), "Apr 2026")


class ChapterSlideTests(unittest.TestCase):
    def slide(self, periods):
        data = statements()
        slides = story_slides(year_review(data, 2026), compare(data, periods, year=2026))
        return next((s for s in slides if s["kicker"] == "Chapters of your year"), None)

    def test_slide_compares_the_periods(self):
        slide = self.slide([period("Internship", "2026-04", "2026-09")])
        self.assertEqual(slide["title"], "You kept the most outside your periods")
        self.assertEqual(slide["chapters"][0],
                         {"name": "Internship", "when": "Apr – Sep 2026", "income": "RM 1,500",
                          "spent": "RM 600", "kept": "RM 900", "share": 1.0})

    def test_no_slide_without_periods_that_have_statements(self):
        self.assertIsNone(self.slide([]))
        self.assertIsNone(self.slide([period("Later", "2026-11", "2026-12")]))


class PeriodStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saved = (database.DATA_DIR, database.DB_PATH)
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "periods.sqlite3"
        database.init_db()

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH = self.saved
        self.temp_dir.cleanup()

    def test_add_change_delete(self):
        first = database.save_period(period("Internship", "2026-04", "2026-09"))
        second = database.save_period(period("Part time", "2026-04", "2026-09"))
        database.save_period(period("Intern", "2026-04", "2026-08"), first)
        names = {p["id"]: (p["name"], p["end"]) for p in database.load_periods()}
        self.assertEqual(names, {first: ("Intern", "2026-08"), second: ("Part time", "2026-09")})
        database.delete_period(first)
        self.assertEqual([p["id"] for p in database.load_periods()], [second])
        database.delete_all_data()
        self.assertEqual(database.load_periods(), [])


if __name__ == "__main__":
    unittest.main()
