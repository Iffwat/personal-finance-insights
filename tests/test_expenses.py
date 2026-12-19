"""Tests for the Expenses page analysis."""
import unittest

import pandas as pd

from analysis.expenses import (
    category_changes, compare_periods, cut_savings, expense_rows, observations,
    small_purchases, top_merchants,
)
from analysis.processor import process_transactions


def frame(rows):
    out = process_transactions(pd.DataFrame(rows, columns=["Date", "Description", "Amount"]))
    out["Date"] = pd.to_datetime(out["Date"], format="%d/%m/%Y")
    out["tx_hash"] = [str(i) for i in range(len(out))]
    return out


DATA = [
    ("05/01/2026", "SALE DEBIT SHELL * KL", -100.0),
    ("06/01/2026", "SALE DEBIT ZUS COFFEE * KL", -40.0),
    ("31/01/2026", "TRANSFER FROM A/C ALI FUND TFR", 500.0),
    ("05/02/2026", "SALE DEBIT SHELL * KL", -100.0),
    ("06/02/2026", "SALE DEBIT ZUS COFFEE * KL", -200.0),
    ("07/02/2026", "IBK FUND TFR FR A/C JANE DUITNOW QR", -70.0),
    ("28/02/2026", "SALE DEBIT AEON * KL", -30.0),
]


class ExpenseTests(unittest.TestCase):
    def test_spending_only_unless_transfers_are_included(self):
        df = frame(DATA)
        self.assertEqual(expense_rows(df)["Spent"].sum(), 470.0)
        self.assertEqual(expense_rows(df, include_sent=True)["Spent"].sum(), 540.0)
        self.assertEqual(expense_rows(df, ["0"])["Spent"].sum(), 370.0)

    def test_changes_against_earlier_months(self):
        df = frame(DATA)
        rows = expense_rows(df)
        period = pd.Period("2026-02")
        others, day = compare_periods(rows["Period"].unique(), period, df["Date"].max())
        self.assertIsNone(day)
        changes = category_changes(rows, period, others, day)
        food = changes[changes["Category"] == "Food & Dining"].iloc[0]
        self.assertEqual((food["Spent"], food["Usual"], food["Change"]), (200.0, 40.0, 160.0))
        notes = observations(rows, period, changes, True, income=500.0)
        self.assertTrue(notes[0][1].startswith("Food & Dining is up"))
        self.assertEqual(cut_savings(changes, ["Food & Dining"], 50), 20.0)

    def test_partial_month_compares_the_same_days(self):
        df = frame(DATA[:-1])
        rows = expense_rows(df)
        others, day = compare_periods(rows["Period"].unique(), pd.Period("2026-02"), df["Date"].max())
        self.assertEqual((others, day), ([pd.Period("2026-01")], 6 + 1))

    def test_refund_lowers_its_merchants_category(self):
        df = frame(DATA)
        df.loc[len(df)] = df.iloc[0]
        df.loc[len(df) - 1, ["Amount", "Type", "Category", "tx_hash"]] = [25.0, "Refund", "Refund", "r"]
        rows = expense_rows(df)
        self.assertEqual(rows.loc[rows["Category"] == "Fuel", "Spent"].sum(), 175.0)

    def test_merchants_and_small_purchases(self):
        rows = expense_rows(frame(DATA))
        self.assertEqual(top_merchants(rows).iloc[0]["Total"], 240.0)
        self.assertEqual(small_purchases(rows, 40), (1, 40.0))

    def test_no_spending(self):
        rows = expense_rows(frame([("01/01/2026", "ACME SALARY", 100.0)]))
        self.assertTrue(rows.empty)


if __name__ == "__main__":
    unittest.main()
