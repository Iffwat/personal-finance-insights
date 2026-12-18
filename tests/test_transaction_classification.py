import unittest

import pandas as pd

from analysis.processor import apply_overrides, process_transactions

OWNER = ["Ahmad Bin Ali"]


class TransactionClassificationTests(unittest.TestCase):
    def classify(self, description, amount, owner_names=OWNER):
        result = process_transactions(pd.DataFrame([{
            "Date": "01/10/26",
            "Description": description,
            "Amount": amount,
        }]), owner_names=owner_names)
        return result.iloc[0]["Category"], result.iloc[0]["Type"]

    def test_future_tabung_deposit_is_internal(self):
        category, tx_type = self.classify(
            "TRANSFER FROM A/C AHMAD BIN ALI* 00000001 FUND Future",
            -200.00,
        )
        self.assertEqual(category, "Savings / Tabung")
        self.assertEqual(tx_type, "Internal Transfer")

    def test_future_tabung_withdrawal_is_not_income(self):
        category, tx_type = self.classify(
            "FUND TRANSFER TO A/ AHMAD BIN ALI* 00000001 WTDRW Future",
            73.95,
        )
        self.assertEqual(category, "Tabung Withdrawal")
        self.assertEqual(tx_type, "Internal Transfer")

    def test_booster_future_is_also_internal(self):
        category, tx_type = self.classify(
            "TRANSFER FROM A/C AHMAD BIN ALI* 00000001 BOOSTER Future",
            -0.50,
        )
        self.assertEqual(category, "Other Internal Transfer")
        self.assertEqual(tx_type, "Internal Transfer")

    def test_own_name_toll_allocation_is_not_expense(self):
        category, tx_type = self.classify(
            "IBK FUND TFR FR A/C AHMAD BIN ALI* Toll MBB CT",
            -12.00,
        )
        self.assertEqual(category, "Toll Allocation")
        self.assertEqual(tx_type, "Internal Transfer")

    def test_merchant_qr_payment_remains_an_expense(self):
        category, tx_type = self.classify(
            "IBK FUND TFR FR A/C NFA FOOD EMPIRE QR75797241 DUITNOW QR",
            -12.50,
        )
        self.assertEqual(category, "Food & Dining")
        self.assertEqual(tx_type, "Expense")

    def test_salary_and_reimbursement_are_separate(self):
        self.assertEqual(
            self.classify("ELVIRA SYSTEMS SDN. SALARY OCT 2026", 1751.70),
            ("Salary / Income", "Income"),
        )
        self.assertEqual(
            self.classify("ELVIRA SYSTEMS SDN. CLAIM 16102026", 1321.06),
            ("Expense Reimbursement", "Reimbursement"),
        )

    def test_person_transfer_is_not_automatically_income_or_expense(self):
        category, tx_type = self.classify(
            "IBK FUND TFR FR A/C JANE DOE QR123 DUITNOW QR",
            -50.00,
        )
        self.assertEqual(category, "Person-to-Person Transfer")
        self.assertEqual(tx_type, "External Transfer")

    def test_own_name_needs_configured_owner(self):
        description = "IBK FUND TFR FR A/C AHMAD BIN ALI* Toll MBB CT"
        self.assertEqual(
            self.classify(description, -12.00, owner_names=()),
            ("Toll & Parking", "Expense"),
        )
        # Comma-separated strings and trailing "*" are accepted too.
        self.assertEqual(
            self.classify(description, -12.00, owner_names="someone else, ahmad bin ali*"),
            ("Toll Allocation", "Internal Transfer"),
        )

    def test_manual_overrides_win_over_rules(self):
        df = process_transactions(pd.DataFrame([
            {"Date": "01/10/26", "Description": "MYSTERY SHOP", "Amount": -10.0, "tx_hash": "a"},
            {"Date": "02/10/26", "Description": "ZUS COFFEE", "Amount": -5.0, "tx_hash": "b"},
        ]))
        result = apply_overrides(df, {"a": ("Shopping", None)})
        self.assertEqual(result.loc[0, "Category"], "Shopping")
        self.assertEqual(result.loc[0, "Type"], "Expense")
        self.assertTrue(result.loc[0, "Overridden"])
        self.assertEqual(result.loc[1, "Category"], "Food & Dining")
        self.assertFalse(result.loc[1, "Overridden"])


if __name__ == "__main__":
    unittest.main()
