"""Tax relief tagging and work-claim tracking."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analysis.claims import claim_table, claims_overview, match_payment, reimbursement_payments
from analysis.tax import load_reliefs, relief_summary, suggest_relief, tax_candidates, tax_years
from storage import database


def frame(rows):
    df = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type", "tx_hash"])
    df["Date"] = pd.to_datetime(df["Date"])
    return df


TAX_ROWS = [
    ("2026-02-01", "SALE DEBIT POPULAR BOOKSTORE * KL", -150, "Shopping", "Expense", "t1"),
    ("2026-03-01", "SALE DEBIT DECATHLON * PJ", -600, "Shopping", "Expense", "t2"),
    ("2026-04-01", "SALE DEBIT DECATHLON * PJ", -700, "Shopping", "Expense", "t3"),
    ("2026-05-01", "SALE DEBIT KLINIK DR ALI", -80, "Health", "Expense", "t4"),
    ("2026-06-01", "SALE DEBIT ZUS COFFEE", -15, "Food & Dining", "Expense", "t5"),
    ("2026-06-02", "FUND FUTURE GYM", -300, "Savings / Tabung", "Internal Transfer", "t6"),
    ("2025-12-31", "SALE DEBIT DECATHLON * PJ", -50, "Shopping", "Expense", "t7"),
    ("2026-07-01", "SALE DEBIT MPH BOOKS", -40, "Shopping", "Expense", "t8"),
]


class TaxTests(unittest.TestCase):
    def setUp(self):
        _, self.reliefs = load_reliefs()

    def test_config_is_valid(self):
        config, reliefs = load_reliefs()
        self.assertIn("lifestyle", reliefs)
        self.assertTrue(all(r["limit"] > 0 and r["note"] for r in reliefs.values()))
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"reliefs": [config["reliefs"][0]] * 2}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_reliefs(bad)

    def test_suggestions_match_whole_words(self):
        self.assertEqual(suggest_relief("SALE DEBIT DECATHLON * PJ", self.reliefs), "sports")
        self.assertEqual(suggest_relief("COURSERA.ORG US", self.reliefs), "lifestyle")
        self.assertEqual(suggest_relief("PRS CONTRIBUTION", self.reliefs), "prs")
        self.assertIsNone(suggest_relief("SPRS TRADING", self.reliefs))
        self.assertIsNone(suggest_relief("ZUS COFFEE", self.reliefs))

    def test_candidates_and_summary(self):
        tags = {"t2": ("sports", True), "t3": ("sports", False), "t8": ("", False),
                "t4": ("no_longer_exists", False)}
        c = tax_candidates(frame(TAX_ROWS), 2026, self.reliefs, tags, claimed_hashes=["t1"])
        # t1 is a work claim, t6 an internal transfer, t7 another year.
        self.assertEqual(c["tx_hash"].tolist(), ["t2", "t3", "t4", "t5", "t8"])
        self.assertEqual(c["Status"].tolist(),
                         ["Confirmed", "Confirmed", "Suggested", "", "Not claimable"])
        summary = relief_summary(c, self.reliefs).set_index("id")
        self.assertEqual(summary.loc["sports", "Confirmed"], 1300.0)
        self.assertEqual(summary.loc["sports", "Claimable"], 1000.0)
        self.assertEqual(summary.loc["sports", "Room left"], 0.0)
        self.assertEqual(summary.loc["sports", "Receipts missing"], 1)
        self.assertEqual(summary.loc["medical_self", "To review"], 80.0)
        self.assertEqual(summary.loc["lifestyle", "Confirmed"], 0.0)
        self.assertEqual(summary["Claimable"].sum(), 1000.0)

    def test_empty_and_years(self):
        empty = frame([])
        self.assertTrue(tax_candidates(empty, 2026, self.reliefs, {}).empty)
        self.assertEqual(tax_years(empty), [])
        self.assertEqual(tax_years(frame(TAX_ROWS)), [2026, 2025])


CLAIM_ROWS = [
    ("2026-01-05", "SHELL", -50.10, "Fuel", "Expense", "c1"),
    ("2026-01-09", "PLUS TOLL", -12.40, "Toll & Parking", "Expense", "c2"),
    ("2026-01-20", "HOTEL", -230.00, "Travel", "Expense", "c3"),
    ("2026-02-03", "SHELL", -61.00, "Fuel", "Expense", "c4"),
    ("2026-02-10", "ACME CLAIM 01022026", 292.50, "Expense Reimbursement", "Reimbursement", "p1"),
    ("2026-03-10", "ACME CLAIM 01032026", 61.00, "Expense Reimbursement", "Reimbursement", "p2"),
    ("2026-03-11", "ACME REFUND CLAIM", -5.00, "Expense Reimbursement", "Reimbursement", "p3"),
]


def claims_frame(rows):
    return pd.DataFrame(rows, columns=["tx_hash", "status", "paid_by", "note"])


class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.df = frame(CLAIM_ROWS)

    def test_oldest_claims_matched_first(self):
        claims = claims_frame([(h, "open", None, "") for h in ("c1", "c2", "c3", "c4")])
        table = claim_table(self.df, claims, today="2026-02-28")
        unpaid = table[table["Status"] == "Unpaid"]
        self.assertEqual(match_payment(unpaid, 292.50, "2026-02-10"), (["c1", "c2", "c3"], "oldest"))
        # 61.00 is only c4, which is not the oldest: a combination, not a prefix.
        self.assertEqual(match_payment(unpaid, 61.00, "2026-03-10"), (["c4"], "combination"))
        self.assertIsNone(match_payment(unpaid, 1.00, "2026-03-10"))
        self.assertIsNone(match_payment(unpaid, 61.00, "2026-02-01"))  # c4 is after the payment
        self.assertIsNone(match_payment(unpaid, 50.10, "2026-12-01"))  # outside the window
        self.assertIsNone(match_payment(unpaid.iloc[0:0], 10, "2026-03-10"))

    def test_combination_prefers_older_claims(self):
        rows = [("a", "2026-01-01", 10.0), ("b", "2026-01-02", 5.0), ("c", "2026-01-03", 10.0)]
        pool = pd.DataFrame(rows, columns=["tx_hash", "Date", "Amount"])
        pool["Date"] = pd.to_datetime(pool["Date"])
        self.assertEqual(match_payment(pool, 20.0, "2026-01-05"), (["a", "c"], "combination"))
        self.assertEqual(match_payment(pool, 15.0, "2026-01-05"), (["a", "b"], "oldest"))

    def test_table_payments_and_overview(self):
        claims = claims_frame([
            ("c1", "open", "p1", ""), ("c2", "open", "p1", ""), ("c3", "open", "p1", ""),
            ("c4", "open", None, ""), ("gone", "open", None, ""),
        ])
        table = claim_table(self.df, claims, today="2026-03-05")
        self.assertEqual(table["tx_hash"].tolist(), ["c1", "c2", "c3", "c4"])
        self.assertEqual(table["Status"].tolist(), ["Paid"] * 3 + ["Unpaid"])
        self.assertEqual(table["Days waiting"].tolist(), [36, 32, 21, 30])
        payments = reimbursement_payments(self.df, table)
        self.assertEqual(payments["tx_hash"].tolist(), ["p1", "p2"])  # refund out is not a payment
        self.assertEqual(payments["Unmatched"].tolist(), [0.0, 61.0])
        stats = claims_overview(table, payments)
        self.assertEqual(stats["outstanding"], 61.0)
        self.assertEqual(stats["oldest_days"], 30)
        self.assertEqual(stats["paid_total"], 292.5)
        self.assertEqual(stats["unmatched_received"], 61.0)

    def test_rejected_and_missing_payment(self):
        claims = claims_frame([("c1", "rejected", None, ""), ("c2", "open", "deleted", "")])
        table = claim_table(self.df, claims, today="2026-02-01")
        self.assertEqual(table["Status"].tolist(), ["Rejected", "Unpaid"])
        self.assertEqual(claims_overview(table, reimbursement_payments(self.df, table))["outstanding"], 12.4)
        self.assertTrue(claim_table(self.df, claims_frame([])).empty)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saved = (database.DATA_DIR, database.DB_PATH)
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "t.sqlite3"

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH = self.saved
        self.temp_dir.cleanup()

    def test_tax_tags(self):
        database.save_tax_tags({"a": ("sports", True), "b": ("", False)})
        database.save_tax_tags({"a": ("lifestyle", False)})
        self.assertEqual(database.load_tax_tags(), {"a": ("lifestyle", False), "b": ("", False)})
        database.delete_tax_tags(["a"])
        self.assertEqual(list(database.load_tax_tags()), ["b"])

    def test_claims(self):
        database.set_claimed(["a", "b", "c"], True)
        database.set_claimed(["a"], True)  # marking twice is harmless
        database.link_claims(["a", "b"], "pay")
        database.set_claim_status("c", "rejected")
        with self.assertRaises(ValueError):
            database.set_claim_status("c", "maybe")
        claims = database.load_claims().set_index("tx_hash")
        self.assertEqual(claims["paid_by"].tolist()[:2], ["pay", "pay"])
        self.assertTrue(pd.isna(claims.loc["c", "paid_by"]))
        self.assertEqual(claims.loc["c", "status"], "rejected")
        database.unlink_payment("pay")
        database.set_claimed(["b"], False)
        claims = database.load_claims()
        self.assertEqual(claims["tx_hash"].tolist(), ["a", "c"])
        self.assertTrue(claims["paid_by"].isna().all())

    def test_delete_all_clears_new_tables(self):
        database.save_tax_tags({"a": ("sports", True)})
        database.set_claimed(["a"], True)
        database.delete_all_data()
        self.assertEqual(database.load_tax_tags(), {})
        self.assertTrue(database.load_claims().empty)


if __name__ == "__main__":
    unittest.main()
