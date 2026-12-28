import json
import re
import unittest

import pandas as pd

from analysis.wrapped import persona, review_years, year_review
from ui.tabs.wrapped import story_html, story_slides


def frame(rows):
    data = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type"])
    data["Date"] = pd.to_datetime(data["Date"])
    data["tx_hash"] = [f"h{i}" for i in range(len(data))]
    return data


def coffee(date, amount=-10.0):
    return (date, "ZUS COFFEE", amount, "Food & Dining", "Expense")


ROWS = [
    ("2025-12-30", "OLD SHOP", -999.0, "Shopping", "Expense"),
    ("2026-01-01", "ACME SALARY", 5000.0, "Salary / Income", "Income"),
    coffee("2026-01-02"), coffee("2026-01-03"), coffee("2026-01-04"),
    ("2026-01-10", "LANDLORD", -1200.0, "Rent", "Expense"),
    ("2026-01-12", "GADGET STORE", -800.0, "Shopping", "Expense"),
    ("2026-01-15", "TABUNG FUTURE", -500.0, "Savings / Tabung", "Internal Transfer"),
    ("2026-01-16", "ASNB", -300.0, "Investment / ASB", "Investment"),
    ("2026-01-18", "AHMAD", -50.0, "Person-to-Person Transfer", "Expense"),
    ("2026-01-20", "CLIENT FUEL", -100.0, "Fuel", "Expense"),
    ("2026-01-25", "PRE-AUTH REFUND GADGET STORE", 100.0, "Refund", "Refund"),
    ("2026-02-01", "ACME SALARY", 5000.0, "Salary / Income", "Income"),
    coffee("2026-02-28"),
]


class YearReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = frame(ROWS)
        claimed = self.data.loc[self.data["Description"] == "CLIENT FUEL", "tx_hash"]
        self.review = year_review(self.data, 2026, claimed)

    def test_totals_leave_out_own_moves_investments_and_claims(self):
        self.assertEqual(review_years(self.data), [2026, 2025])
        self.assertEqual(self.review["income"], 10000.0)
        # 4 coffees + rent + gadget + person - refund
        self.assertEqual(self.review["spent"], 1990.0)
        self.assertEqual(self.review["payments"], 7)
        self.assertEqual(self.review["kept"], 8010.0)
        self.assertEqual(self.review["tabung"], 500.0)
        self.assertEqual(self.review["invested"], 300.0)

    def test_highlights(self):
        self.assertEqual(self.review["categories"][0], ("Rent", 1200.0))
        merchants = [name for name, _ in self.review["merchants"]]
        self.assertNotIn("AHMAD", merchants)  # people are not "spots"
        self.assertNotIn("LANDLORD", merchants)  # nor are standing bills
        self.assertEqual(self.review["regular"], ("ZUS COFFEE", 4, 40.0))
        self.assertEqual(self.review["biggest"][:2], ("GADGET STORE", 800.0))  # not the rent
        self.assertEqual(self.review["top_month"], pd.Period("2026-01"))
        self.assertEqual(self.review["calm_month"], pd.Period("2026-02"))
        # 59 days of January and February, less the 6 with a chosen purchase.
        self.assertEqual(self.review["days"], 59)
        self.assertEqual(self.review["quiet_days"], 53)

    def test_year_without_data(self):
        self.assertIsNone(year_review(self.data, 2024))

    def test_persona(self):
        self.assertEqual(persona(-5.0, "Food & Dining")[0], "The Big Liver")
        self.assertEqual(persona(45.0, "Food & Dining")[0], "The Squirrel")
        self.assertEqual(persona(12.0, "Food & Dining")[0], "The Foodie")
        self.assertEqual(persona(12.0, "Rent")[0], "The Steady Hand")
        self.assertEqual(persona(None, None)[0], "The Explorer")


class StorySlideTests(unittest.TestCase):
    def test_slides_end_with_a_summary_card(self):
        slides = story_slides(year_review(frame(ROWS), 2026))
        self.assertEqual(slides[0]["title"], "Your 2026, Wrapped")
        self.assertEqual(slides[-1]["save"], "wrapped-2026.png")
        self.assertIn(("Money in", "RM 10,000"), slides[-1]["stats"])

    def test_income_only_and_spending_only_years_still_work(self):
        for row in (ROWS[1], ROWS[2]):
            slides = story_slides(year_review(frame([row]), 2026))
            self.assertEqual(slides[-1]["kicker"], "That's a wrap")

    def test_merchant_names_cannot_break_out_of_the_script(self):
        rows = [("2026-03-01", "x", -20.0, "Shopping", "Expense")]
        data = frame(rows)
        data["Description"] = ["</SCRIPT><IMG SRC=X ONERROR=ALERT(1)>"]
        slides = story_slides(year_review(data, 2026))
        html = story_html(slides)
        self.assertEqual(len(re.findall(r"</script>", html, re.IGNORECASE)), 1)
        embedded = re.search(r"const slides = (.*);\n", html).group(1)
        self.assertEqual(json.loads(embedded), json.loads(json.dumps(slides)))


if __name__ == "__main__":
    unittest.main()
