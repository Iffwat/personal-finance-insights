"""Tests for the zakat estimate, using the worked examples on ezakat.org."""
import unittest

import pandas as pd

from analysis.zakat import gold_value, had_kifayah, income_zakat, load_rates, paid_rows, period_for, wealth_zakat


class ZakatTests(unittest.TestCase):
    def test_income_examples(self):
        self.assertEqual(income_zakat(48000, 38748, 0.025)["due"], 1200.0)
        after = income_zakat(120000, 38748, 0.025, had_kifayah=31416, epf=13200)
        self.assertEqual((after["assessed"], after["due"]), (75384.0, 1884.6))
        self.assertEqual(income_zakat(38747, 38748, 0.025)["due"], 0.0)

    def test_had_kifayah_matches_the_ezakat_example(self):
        table = load_rates()["had_kifayah"]
        self.assertEqual(had_kifayah(table, {}), 14580.0)
        family = {"working_adult": 1, "child_7_17": 2, "child_0_6": 1}
        self.assertEqual(had_kifayah(table, family), 31416.0)

    def test_wealth_is_pooled_for_nisab(self):
        alone = wealth_zakat({"Savings": 30000}, 38748, 0.025)
        self.assertEqual(alone["dues"]["Savings"], 0.0)
        pooled = wealth_zakat({"Savings": 30000, "Shares": 20000}, 38748, 0.025)
        self.assertEqual(pooled["dues"], {"Savings": 750.0, "Shares": 500.0})

    def test_gold_example(self):
        value = gold_value(900, 477.44, 86 * 521.23, 800)
        self.assertEqual(value, 92569.78)
        self.assertEqual(gold_value(500, 477.44, 0, 800), 0.0)

    def test_periods(self):
        rates = load_rates()
        period, covered = period_for(rates, "2026-12-19")
        self.assertEqual((period["nisab"], covered), (38748.0, True))
        period, covered = period_for(rates, "2027-02-01")
        self.assertEqual((period["nisab"], covered), (38748.0, False))

    def test_paid_from_statements(self):
        df = pd.DataFrame({
            "Date": pd.to_datetime(["2026-03-01", "2026-04-01", "2025-04-01"]),
            "Description": ["FPX LEMBAGA ZAKAT SELANGOR", "SALE DEBIT SHELL", "ZAKAT"],
            "Amount": [-120.0, -50.0, -30.0],
        })
        self.assertEqual(paid_rows(df, 2026)["Amount"].sum(), -120.0)


if __name__ == "__main__":
    unittest.main()
