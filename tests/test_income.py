"""Tests for the Income page analysis."""
import unittest

import pandas as pd

from analysis.income import (
    ACT, complete_months, health_checks, income_rows, month_flows, payer_summary,
    profile, salary_insight, split_extra,
)
from analysis.processor import process_transactions


def frame(rows):
    out = process_transactions(pd.DataFrame(rows, columns=["Date", "Description", "Amount"]))
    out["Date"] = pd.to_datetime(out["Date"], format="%d/%m/%Y")
    out["tx_hash"] = [str(i) for i in range(len(out))]
    return out


def months(count):
    rows = []
    for m in range(1, count + 1):
        rows += [
            (f"25/{m:02d}/2026", "ACME SDN BHD SALARY", 3000.0),
            (f"26/{m:02d}/2026", "SALE DEBIT SHELL * KL", -200.0),
            (f"27/{m:02d}/2026", "SEWA RUMAH BILL PAYMENT", -900.0),
            (f"28/{m:02d}/2026", "TRANSFER FROM A/C ALI FUND TFR", 500.0),
            (f"28/{m:02d}/2026", "ACME CLAIM", 80.0),
        ]
    return rows


class IncomeTests(unittest.TestCase):
    def test_only_earnings_count_as_income(self):
        rows = income_rows(frame(months(2)))
        self.assertEqual(rows["Amount"].sum(), 6000.0)
        self.assertEqual(set(rows["Source"]), {"Salary"})

    def test_flows_and_profile(self):
        df = frame(months(4))
        flows = month_flows(df)
        self.assertEqual(flows["Commitments"].tolist(), [900.0] * 4)
        self.assertEqual(flows["Other essentials"].tolist(), [200.0] * 4)
        info = profile(flows)
        self.assertEqual(info["average"], 3000.0)
        self.assertEqual(info["variation"], 0.0)
        self.assertIsNone(info["trend"])
        self.assertAlmostEqual(info["commitment_rate"], 30.0)

    def test_claimed_expenses_are_left_out(self):
        df = frame(months(1))
        self.assertEqual(month_flows(df, ["1"])["Other essentials"].iloc[0], 0.0)

    def test_partial_month_is_dropped(self):
        df = frame(months(2) + [("03/03/2026", "SALE DEBIT SHELL * KL", -10.0)])
        flows = month_flows(df)
        self.assertEqual(len(complete_months(flows, df["Date"].max())), 2)

    def test_salary_and_checks(self):
        df = frame(months(3) + [("25/04/2026", "ACME SDN BHD SALARY", 3300.0)])
        rows = income_rows(df)
        salary = salary_insight(rows)
        self.assertEqual(salary["change"], 300.0)
        self.assertEqual(salary["next_date"], pd.Timestamp("2026-05-25"))
        info = profile(month_flows(df))
        checks = health_checks(info, payer_summary(rows), 0.0)
        self.assertEqual((checks[0]["key"], checks[0]["status"]), ("emergency", ACT))

    def test_no_income_gives_no_checks(self):
        df = frame([("01/01/2026", "SALE DEBIT SHELL * KL", -10.0)])
        self.assertTrue(income_rows(df).empty)
        self.assertEqual(health_checks(profile(month_flows(df)), payer_summary(income_rows(df)), 0), [])

    def test_split_extra(self):
        self.assertEqual(split_extra(1000, 0, 1000),
                         {"Emergency fund": 700.0, "Long-term goals": 100.0, "Enjoy": 200.0})
        self.assertEqual(split_extra(1000, 10000, 1000)["Emergency fund"], 0.0)


if __name__ == "__main__":
    unittest.main()
