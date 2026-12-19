"""Cost of living items: toll/parking split, refunds, claims, transfers."""
import unittest

import pandas as pd

from analysis.cost_of_living import cost_rows, item_summary, monthly_table


def frame(*rows):
    out = pd.DataFrame(rows, columns=["Date", "Description", "Category", "Type", "Amount"])
    out["Date"] = pd.to_datetime(out["Date"])
    out["tx_hash"] = [str(i) for i in range(len(out))]
    return out


class CostOfLivingTests(unittest.TestCase):
    def test_parking_is_separated_from_toll_and_transport(self):
        rows = cost_rows(frame(
            ("2026-01-02", "PLUS-LUKUT TOLL", "Toll & Parking", "Expense", -3.0),
            ("2026-01-03", "PARKING-MAHKOTA PAR", "Transport", "Expense", -4.0),
            ("2026-01-04", "GRAB-EC", "Transport", "Expense", -9.0),
            ("2026-01-05", "QR SEWA RUMAH", "Person-to-Person Transfer", "External Transfer", -500.0),
            ("2026-01-06", "QR JANE DOE", "Person-to-Person Transfer", "External Transfer", -20.0),
        ))
        self.assertEqual(list(rows["Item"]),
                         ["Toll", "Parking", "Public transport & e-hailing", "Home rent"])

    def test_refunds_netted_and_claims_left_out(self):
        data = frame(
            ("2026-01-02", "SHELL", "Fuel", "Expense", -100.0),
            ("2026-01-03", "REV SHELL", "Fuel", "Income", 40.0),
            ("2026-01-04", "PETRON", "Fuel", "Expense", -30.0),
        )
        self.assertEqual(cost_rows(data, claimed_hashes=["2"])["Cost"].sum(), 60.0)

    def test_own_account_transfers_are_marked(self):
        rows = cost_rows(frame(
            ("2026-01-02", "TRANSFER TO A/C AHMAD* Toll", "Toll Allocation", "Internal Transfer", -50.0),
            ("2026-01-03", "IBK FUND TFR AHMAD* Toll", "Toll & Parking", "Expense", -20.0),
            ("2026-01-04", "PLUS TOLL LANE", "Toll & Parking", "Expense", -5.0),
        ))
        self.assertEqual(list(rows["OwnTransfer"]), [True, True, False])

    def test_monthly_summary_compares_with_other_months(self):
        rows = cost_rows(frame(
            ("2026-01-02", "SHELL", "Fuel", "Expense", -100.0),
            ("2026-03-02", "SHELL", "Fuel", "Expense", -40.0),
        ))
        months = [pd.Period(m, "M") for m in ("2026-01", "2026-02", "2026-03")]
        fuel = item_summary(monthly_table(rows, months), months[2])[0]
        self.assertEqual(fuel, {"Item": "Fuel", "Spent": 40.0, "Average": 50.0})

    def test_empty_data(self):
        self.assertTrue(cost_rows(pd.DataFrame()).empty)


if __name__ == "__main__":
    unittest.main()
