import unittest

import pandas as pd

from analysis.similar import similar_to_edits


def _frame(rows):
    names = ["Description", "Amount", "Category", "Type", "Overridden"]
    df = pd.DataFrame(rows, columns=names)
    df["Date"] = pd.Timestamp("2026-05-01")
    df["tx_hash"] = [str(i) for i in range(len(df))]
    return df


P2P = ("Person-to-Person Transfer", "External Transfer")
GYM = "IBK FUND TFR FR A/C GYM PARADISE * QR1234567 DUITNOW QR"


class SimilarTest(unittest.TestCase):
    def test_same_merchant_and_direction_follow_the_edit(self):
        out = similar_to_edits(_frame([
            (GYM, -10, "Personal Care", "Expense", True),
            (GYM, -12, *P2P, False),
            (GYM, 12, *P2P, False),
        ]))
        self.assertEqual(list(out["tx_hash"]), ["1"])
        self.assertEqual(list(out["New Category"]), ["Personal Care"])
        self.assertTrue(out["Apply"].all())

    def test_mixed_merchant_is_not_pre_ticked(self):
        out = similar_to_edits(_frame([
            (GYM, -10, "Personal Care", "Expense", True),
            (GYM, -12, *P2P, False),
            (GYM, -15, "Vehicle Commitment", "Expense", False),
        ]))
        self.assertEqual(len(out), 2)
        self.assertFalse(out["Apply"].any())

    def test_own_name_transfers_are_never_offered(self):
        df = _frame([
            ("TRANSFER FROM A/C ALI BIN ABU* Toll", -10, "Insurance / Takaful", "Expense", True),
            ("TRANSFER FROM A/C ALI BIN ABU* Lunch", -12, *P2P, False),
        ])
        self.assertTrue(similar_to_edits(df, ["ALI BIN ABU"]).empty)
        # The bank prints only the start of a long name.
        self.assertTrue(similar_to_edits(
            _frame([("TRANSFER FROM A/C MUHAMMAD ALI BIN* Toll", -10, "Toll", "Expense", True),
                    ("TRANSFER FROM A/C MUHAMMAD ALI BIN* Lunch", -12, *P2P, False)]),
            ["MUHAMMAD ALI BIN ABU"]).empty)

    def test_conflicting_edits_suggest_nothing(self):
        out = similar_to_edits(_frame([
            (GYM, -10, "Personal Care", "Expense", True),
            (GYM, -11, "Shopping", "Expense", True),
            (GYM, -12, *P2P, False),
        ]))
        self.assertTrue(out.empty)


if __name__ == "__main__":
    unittest.main()
