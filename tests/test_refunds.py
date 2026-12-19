import unittest

import pandas as pd

from analysis.cost_of_living import cost_rows
from analysis.insights import monthly_net, month_forecast
from analysis.processor import process_transactions
from analysis.summary import compute_summary


def _frame():
    df = pd.DataFrame({
        "Date": pd.to_datetime(["2026-05-01"] * 3),
        "Description": [
            "PRE-AUTH DEBIT PSS-RASAH * SEREMBAN, MY PREAUTH DEBIT",
            "PRE-AUTH REFUND PSS-RASAH * SEREMBAN, MY PRE-AUTH REFUND",
            "SALE DEBIT PSS-RASAH * SEREMBAN, MY SALE DEBIT",
        ],
        "Amount": [-100.0, 100.0, -30.0],
    })
    rules = [{"keywords": ["pss"], "category": "Fuel", "type_override": None}]
    return process_transactions(df, (), rules)


class RefundTest(unittest.TestCase):
    def test_pre_auth_refund_is_not_income_even_with_a_merchant_rule(self):
        df = _frame()
        self.assertEqual(list(df["Category"]), ["Fuel", "Refund", "Fuel"])
        summary = compute_summary(df)
        self.assertEqual(summary["total_income"], 0)
        self.assertEqual(summary["total_refunds"], 100)
        self.assertEqual(summary["total_expenses"], 30)
        self.assertEqual(summary["net_system_surplus"], -30)

    def test_refund_still_nets_off_fuel_and_the_forecast(self):
        df = _frame()
        self.assertEqual(cost_rows(df).groupby("Item")["Cost"].sum().to_dict(), {"Fuel": 30.0})
        self.assertEqual(month_forecast(df)["spent"], 30)

    def test_preauth_reversal_is_a_refund_and_matches_its_merchant(self):
        df = pd.DataFrame({
            "Date": pd.to_datetime(["2026-05-01"] * 2),
            "Description": [
                "PRE-AUTH MYDEBIT SHELL - HUTAN KAMPU* KEDAH PRE-AUTH MYDEBIT *",
                "REV PREAUTH MYDEBIT SHELL - HUTAN KAMPU* KEDAH",
            ],
            "Amount": [-50.0, 20.0],
        })
        out = process_transactions(df)
        self.assertEqual(list(out["Category"]), ["Fuel", "Refund"])
        self.assertEqual(cost_rows(out).groupby("Item")["Cost"].sum().to_dict(), {"Fuel": 30.0})

    def test_reimbursement_paid_back_reduces_money_in_everywhere(self):
        df = pd.DataFrame({
            "Date": pd.to_datetime(["2026-05-01"] * 2),
            "Amount": [100.0, -27.0],
            "Type": ["Reimbursement"] * 2,
            "Category": ["Expense Reimbursement"] * 2,
        })
        self.assertEqual(compute_summary(df)["total_reimbursements"], 73)
        self.assertEqual(month_forecast(df)["income"], 73)
        self.assertEqual(float(monthly_net(df).sum()), 73)

    def test_investment_withdrawal_lowers_the_amount_invested(self):
        df = pd.DataFrame({
            "Date": pd.to_datetime(["2026-05-01"] * 2),
            "Amount": [-500.0, 200.0],
            "Type": ["Investment"] * 2,
            "Category": ["Investment / ASB"] * 2,
        })
        summary = compute_summary(df)
        self.assertEqual(summary["total_investments"], 300)
        self.assertEqual(summary["net_system_surplus"], -300)
        self.assertEqual(month_forecast(df)["spent"], 300)
        self.assertEqual(float(monthly_net(df).sum()), -300)


if __name__ == "__main__":
    unittest.main()
