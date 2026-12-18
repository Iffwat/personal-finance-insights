"""Tests for merchants, recurring detection, budgets, filters, summary, export."""
import datetime as dt
import io
import unittest

import pandas as pd

from analysis.budgets import (
    STATUS_AT_RISK, STATUS_NO_TARGET, STATUS_OK, STATUS_OVER,
    month_status, months_in_period, period_comparison,
)
from analysis.export import to_csv_bytes, to_excel_bytes
from analysis.filters import apply_filters
from analysis.merchants import merchant_key, uncategorized_merchants
from analysis.recurring import detect_recurring
from analysis.summary import compute_summary


def frame(rows):
    df = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type"])
    df["Date"] = pd.to_datetime(df["Date"])
    df["year"] = df["Date"].dt.year
    df["month"] = df["Date"].dt.month
    return df


class MerchantTests(unittest.TestCase):
    def test_merchant_key_strips_channel_and_location(self):
        cases = {
            "SALE DEBIT SEOUL GARDEN * MELAKA, MY SALE DEBIT": "SEOUL GARDEN",
            "PRE-AUTH DEBIT PS SPRINGHILL * PORT DICKSON, MY PREAUTH": "PS SPRINGHILL",
            "PYMT FROM A/C UMOBILE * PREPAID RELOAD 0183523158": "UMOBILE",
            "FPX PAYMENT FR A/ 20260314M0000041861* SPayLater Repayment 260119": "SPAYLATER REPAYMENT",
            "IBK FUND TFR FR A/C NFA FOOD EMPIRE QR75797241 DUITNOW QR": "NFA FOOD EMPIRE",
        }
        for description, expected in cases.items():
            self.assertEqual(merchant_key(description), expected, description)

    def test_merchant_key_never_empty_for_reference_only_rows(self):
        self.assertTrue(merchant_key("FPX PAYMENT FR A/ P26093008248964600A* 2610010"))

    def test_uncategorized_queue_ranked_by_spend(self):
        df = frame([
            ("2026-01-01", "SALE DEBIT PS SPRINGHILL * PD", -50, "Other", "Expense"),
            ("2026-01-08", "SALE DEBIT PS SPRINGHILL * PD", -40, "Other", "Expense"),
            ("2026-01-09", "SALE DEBIT TINY SHOP * KL", -5, "Other", "Expense"),
            ("2026-01-10", "SALE DEBIT ZUS COFFEE * KL", -500, "Food & Dining", "Expense"),
            ("2026-01-11", "REFUND PS SPRINGHILL", 10, "Other", "Income"),
        ])
        queue = uncategorized_merchants(df)
        self.assertEqual(queue["Merchant"].tolist(), ["PS SPRINGHILL", "TINY SHOP"])
        self.assertEqual(queue.loc[0, "Transactions"], 2)
        self.assertAlmostEqual(queue.loc[0, "Total"], 90.0)


class RecurringTests(unittest.TestCase):
    def test_monthly_subscription_with_price_change(self):
        rows = [(f"2026-{m:02d}-05", "SALE DEBIT SPOTIFY * STOCKHOLM", -17.5, "Subscriptions", "Expense")
                for m in range(1, 6)]
        rows.append(("2026-06-05", "SALE DEBIT SPOTIFY * STOCKHOLM", -19.9, "Subscriptions", "Expense"))
        result = detect_recurring(frame(rows))
        self.assertEqual(len(result), 1)
        row = result.iloc[0]
        self.assertEqual((row["Merchant"], row["Cadence"]), ("SPOTIFY", "Monthly"))
        self.assertAlmostEqual(row["Typical Amount"], 17.5)
        self.assertGreater(row["Price Change %"], 10)
        self.assertTrue(row["Fixed Price"])
        self.assertEqual(row["Next Expected"].date(), dt.date(2026, 7, 5))

    def test_irregular_amounts_and_internal_transfers_are_ignored(self):
        rows = []
        for m in range(1, 6):
            rows.append((f"2026-{m:02d}-03", "SALE DEBIT MYDIN * KL", -(20 + m * 40), "Groceries", "Expense"))
            rows.append((f"2026-{m:02d}-01", "FUND FUTURE", -200, "Savings / Tabung", "Internal Transfer"))
        self.assertTrue(detect_recurring(frame(rows)).empty)

    def test_varying_amounts_are_not_fixed_price(self):
        amounts = [20.0, 25.0, 22.0, 24.0, 30.0]
        rows = [(f"2026-{m:02d}-05", "SALE DEBIT SHELL * KL", -a, "Fuel", "Expense")
                for m, a in zip(range(1, 6), amounts)]
        result = detect_recurring(frame(rows))
        self.assertEqual(len(result), 1)
        self.assertFalse(result.iloc[0]["Fixed Price"])

    def test_needs_three_months(self):
        rows = [(f"2026-0{m}-05", "SALE DEBIT SPOTIFY *", -17.5, "Subscriptions", "Expense") for m in (1, 2)]
        self.assertTrue(detect_recurring(frame(rows)).empty)


class BudgetTests(unittest.TestCase):
    def test_period_targets_scale_with_months(self):
        expenses = frame([
            ("2026-01-10", "A", 300, "Food & Dining", "Expense"),
            ("2026-02-10", "B", 500, "Food & Dining", "Expense"),
        ])
        self.assertEqual(months_in_period(expenses), 2)
        result = period_comparison(expenses, {"Food & Dining": 400}, 2).iloc[0]
        self.assertEqual(result["Target"], 800)
        self.assertEqual(result["Monthly Average"], 400)
        self.assertEqual(result["% Used"], 100.0)

    def test_month_status_projection(self):
        # 10 of 30 days elapsed in June 2026.
        expenses = frame([
            ("2026-06-02", "A", 150, "Food & Dining", "Expense"),
            ("2026-06-10", "B", 50, "Transport", "Expense"),
            ("2026-06-10", "C", 30, "Shopping", "Expense"),
            ("2026-06-10", "D", 80, "Fuel", "Expense"),
            ("2026-05-10", "E", 999, "Transport", "Expense"),
        ])
        budgets = {"Food & Dining": 400, "Transport": 100, "Fuel": 70}
        result = month_status(expenses, budgets, 2026, 6).set_index("Category")
        self.assertAlmostEqual(result.attrs["fraction_elapsed"], 10 / 30)
        self.assertEqual(result.loc["Food & Dining", "Status"], STATUS_AT_RISK)  # 150 -> 450
        self.assertEqual(result.loc["Transport", "Status"], STATUS_AT_RISK)      # 50 -> 150
        self.assertEqual(result.loc["Fuel", "Status"], STATUS_OVER)
        self.assertEqual(result.loc["Shopping", "Status"], STATUS_NO_TARGET)
        # Data ending on the 30th of a 31-day month is a complete month.
        october = frame([("2026-10-30", "FAMILY", 100, "Family Support", "Expense")])
        full = month_status(october, {"Family Support": 100}, 2026, 10)
        self.assertEqual(full.attrs["fraction_elapsed"], 1.0)
        self.assertEqual(full.iloc[0]["Status"], STATUS_OK)
        relaxed = month_status(expenses, {"Transport": 500}, 2026, 6).set_index("Category")
        self.assertEqual(relaxed.loc["Transport", "Status"], STATUS_OK)


class FilterSummaryExportTests(unittest.TestCase):
    def setUp(self):
        self.df = frame([
            ("2026-01-05", "SALARY ACME (JAN)", 3000, "Salary / Income", "Income"),
            ("2026-01-06", "ZUS COFFEE", -15, "Food & Dining", "Expense"),
            ("2026-02-06", "SHELL KL", -80, "Fuel", "Expense"),
            ("2026-02-07", "FUND FUTURE", -200, "Savings / Tabung", "Internal Transfer"),
        ])

    def test_keyword_search_is_plain_text(self):
        self.assertEqual(len(apply_filters(self.df, keyword="(jan")), 1)
        self.assertEqual(len(apply_filters(self.df, keyword="*")), 0)

    def test_combined_filters(self):
        out = apply_filters(self.df, months=[2], types=["Expense"], amount_range=(0, 100))
        self.assertEqual(out["Description"].tolist(), ["SHELL KL"])
        out = apply_filters(self.df, date_range=(dt.date(2026, 1, 6), dt.date(2026, 2, 6)))
        self.assertEqual(len(out), 2)

    def test_summary_excludes_internal_transfers(self):
        s = compute_summary(self.df)
        self.assertEqual(s["total_income"], 3000)
        self.assertEqual(s["total_expenses"], 95)
        self.assertEqual(s["total_savings_in"], 200)
        self.assertEqual(s["top_cat"], "Fuel")
        self.assertAlmostEqual(s["savings_rate"], (3000 - 95) / 3000 * 100)

    def test_csv_and_excel_export(self):
        csv_text = to_csv_bytes(self.df).decode("utf-8-sig")
        self.assertTrue(csv_text.startswith("Date,Description,Amount,Category,Type"))
        self.assertIn("SHELL KL", csv_text)
        sheets = pd.read_excel(io.BytesIO(to_excel_bytes(self.df)), sheet_name=None)
        self.assertEqual(list(sheets), ["Transactions", "Category Summary", "Monthly Summary"])
        self.assertEqual(len(sheets["Transactions"]), 4)


if __name__ == "__main__":
    unittest.main()
