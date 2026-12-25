"""Salary cycles and the figures that follow them."""
import unittest

import pandas as pd

from analysis.budgets import cycle_status
from analysis.cycles import salary_cycles
from analysis.insights import cycle_forecast


def frame(*rows):
    df = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type"])
    df["Date"] = pd.to_datetime(df["Date"])
    return df


def pay(date, amount=3000):
    return (date, "ACME SALARY", amount, "Salary / Income", "Income")


def buy(date, amount=100):
    return (date, "SHOP", -amount, "Groceries", "Expense")


def spans(cycles):
    return [(f"{c['start']:%m-%d}", f"{c['end']:%m-%d}", c["estimated"]) for c in cycles]


class SalaryCycleTests(unittest.TestCase):
    def test_cycles_follow_the_actual_salary_dates(self):
        cycles = salary_cycles(frame(pay("2026-09-25"), pay("2026-10-23"), pay("2026-11-25"), buy("2026-12-01")))
        self.assertEqual(spans(cycles), [("09-25", "10-22", False), ("10-23", "11-24", False),
                                         ("11-25", "12-24", False)])

    def test_spending_before_the_first_salary_and_a_missing_month(self):
        cycles = salary_cycles(frame(buy("2026-09-10"), pay("2026-09-25"), pay("2026-11-25")))
        self.assertEqual(spans(cycles)[:3], [("08-25", "09-24", True), ("09-25", "10-24", False),
                                             ("10-25", "11-24", True)])

    def test_late_salary_waits_a_week_and_split_pay_is_one_cycle(self):
        base = [pay("2026-09-25"), pay("2026-10-02", 200), pay("2026-10-25")]
        self.assertEqual(len(salary_cycles(frame(*base, buy("2026-11-28")))), 2)
        late = salary_cycles(frame(*base, buy("2026-12-03")))
        self.assertEqual(spans(late)[-1], ("11-25", "12-24", True))

    def test_without_a_salary_the_given_payday_is_used(self):
        cycles = salary_cycles(frame(buy("2026-10-05"), buy("2026-11-29")), 28)
        self.assertEqual(spans(cycles), [("09-28", "10-27", True), ("10-28", "11-27", True),
                                         ("11-28", "12-27", True)])

    def test_payday_at_month_start_paid_early(self):
        cycles = salary_cycles(frame(pay("2026-10-01"), pay("2026-10-30"), buy("2026-11-15")))
        self.assertEqual(spans(cycles)[-1][:1], ("10-30",))
        self.assertGreaterEqual((cycles[-1]["end"] - cycles[-1]["start"]).days, 27)

    def test_forecast_and_budgets_count_only_the_current_cycle(self):
        df = frame(pay("2026-09-25"), buy("2026-10-01", 500), pay("2026-10-25"),
                   buy("2026-10-26", 100), buy("2026-11-08", 50))
        cycles = salary_cycles(df)
        forecast = cycle_forecast(df, cycles)
        self.assertEqual((forecast["income"], forecast["spent"]), (3000, 150))
        self.assertAlmostEqual(forecast["fraction"], 15 / 31)
        expenses = df[df["Type"] == "Expense"].assign(Amount=lambda d: -d["Amount"])
        status = cycle_status(expenses, {"Groceries": 200}, forecast["start"], forecast["end"], forecast["as_of"])
        self.assertEqual(status.iloc[0]["Spent"], 150)
        self.assertEqual(status.iloc[0]["Status"], "On pace to exceed")


if __name__ == "__main__":
    unittest.main()
