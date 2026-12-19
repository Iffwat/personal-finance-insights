"""Tests for the Savings page analysis."""
import unittest

import pandas as pd

from analysis.income import month_flows
from analysis.processor import process_transactions
from analysis.savings import (
    observations, project, savings_months, savings_rate, streak, unsaved_surplus,
)


def frame(rows):
    out = process_transactions(pd.DataFrame(rows, columns=["Date", "Description", "Amount"]))
    out["Date"] = pd.to_datetime(out["Date"], format="%d/%m/%Y")
    return out


def data():
    rows = []
    for m in range(1, 5):
        rows += [(f"25/{m:02d}/2026", "ACME SALARY", 1000.0),
                 (f"26/{m:02d}/2026", "TRANSFER FROM A/C ME FUND Future", -300.0),
                 (f"27/{m:02d}/2026", "SALE DEBIT SHELL * KL", -200.0)]
    rows.append(("28/04/2026", "WTDRW FUTURE", 100.0))
    return frame(rows)


class SavingsTests(unittest.TestCase):
    def test_months_and_balance(self):
        months = savings_months(data(), opening=50)
        self.assertEqual(months["Saved"].tolist(), [300.0, 300.0, 300.0, 200.0])
        self.assertEqual(months["Balance"].iloc[-1], 1150.0)
        self.assertEqual(streak(months), 4)

    def test_rate_surplus_and_notes(self):
        df = data()
        months, flows = savings_months(df), month_flows(df)
        self.assertAlmostEqual(savings_rate(months, flows), 27.5)
        self.assertEqual(unsaved_surplus(months, flows), 525.0)
        titles = [title for _, title, _ in observations(months, flows)]
        self.assertIn("4 months in a row of saving", titles)
        self.assertFalse(any("took money out" in t for t in titles))

    def test_projection(self):
        flat = project(1000, 100, 0, 2)
        self.assertEqual(flat["Value"].tolist(), [1000.0, 2200.0, 3400.0])
        grown = project(1000, 0, 12, 1)
        self.assertAlmostEqual(grown["Value"].iloc[-1], 1126.83, places=2)


if __name__ == "__main__":
    unittest.main()
