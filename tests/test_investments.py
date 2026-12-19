"""Tests for the Investments page analysis."""
import unittest

import pandas as pd

from analysis.investments import (
    clean_holdings, holdings_from_json, holdings_to_json, investment_rows, portfolio, readiness,
)
from analysis.processor import process_transactions

HOLDINGS = [
    {"Name": "ASB", "Type": "ASB / fixed-price fund", "Put in": 1000, "Value now": 1100},
    {"Name": "ETF", "Type": "Shares / ETF", "Put in": 500, "Value now": 400},
    {"Name": "", "Type": None, "Put in": None, "Value now": None},
]


class InvestmentTests(unittest.TestCase):
    def test_rows_from_statements(self):
        df = process_transactions(pd.DataFrame(
            [("05/01/2026", "AMANAH SAHAM BUMIPUTERA", -200.0),
             ("06/01/2026", "ASNB TRANSFER REDEMPTION", 50.0),
             ("07/01/2026", "SALE DEBIT SHELL", -10.0)],
            columns=["Date", "Description", "Amount"]))
        df["Date"] = pd.to_datetime(df["Date"], format="%d/%m/%Y")
        rows = investment_rows(df)
        self.assertEqual(rows["Put in"].sum(), 150.0)
        self.assertEqual(set(rows["Platform"]), {"ASB / ASNB"})

    def test_portfolio(self):
        info = portfolio(clean_holdings(HOLDINGS))
        self.assertEqual((info["value"], info["gain"]), (1500.0, 0.0))
        self.assertAlmostEqual(info["high_risk"], 400 / 15)
        self.assertEqual(info["drop"], 120.0)

    def test_saved_holdings_round_trip_and_bad_data(self):
        saved = holdings_to_json(clean_holdings(HOLDINGS))
        self.assertEqual(len(holdings_from_json(saved)), 2)
        self.assertTrue(holdings_from_json("not json").empty)
        self.assertIsNone(portfolio(holdings_from_json(None))["gain"])

    def test_low_emergency_fund_comes_first(self):
        notes = readiness(1000, 1000, 6, 6, portfolio(clean_holdings([])))
        self.assertEqual(notes[0][0], "warning")
        self.assertIn("1.0 months", notes[0][1])


if __name__ == "__main__":
    unittest.main()
