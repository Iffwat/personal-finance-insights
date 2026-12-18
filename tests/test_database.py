import sqlite3
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from storage import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        self.original_data_dir = database.DATA_DIR
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "test.sqlite3"
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        database.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def test_statement_round_trip_and_delete(self):
        transactions = pd.DataFrame([
            {
                "Date": "01/10/26",
                "Description": "TRANSFER FROM A/C FUND Future",
                "Amount": -100.0,
                "Category": "Savings / Tabung",
                "Type": "Internal Transfer",
            },
            {
                "Date": "02/10/26",
                "Description": "ZUS COFFEE",
                "Amount": -15.0,
                "Category": "Food & Dining",
                "Type": "Expense",
            },
        ])

        result = database.save_transactions(
            transactions, "october.pdf::2026-10", 10, 2026
        )
        self.assertEqual(result, (2, 0))
        self.assertTrue(database.statement_exists("october.pdf::2026-10"))

        loaded = database.load_transactions()
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded.iloc[0]["month"], 10)
        self.assertEqual(loaded.iloc[0]["year"], 2026)
        self.assertEqual(loaded.iloc[0]["Category"], "Savings / Tabung")

        statements = database.list_statements()
        self.assertEqual(len(statements), 1)
        self.assertEqual(int(statements.iloc[0]["num_rows"]), 2)
        self.assertEqual(database.get_db_stats(), (2, 1))

        database.delete_statement("october.pdf::2026-10")
        self.assertFalse(database.statement_exists("october.pdf::2026-10"))
        self.assertTrue(database.load_transactions().empty)
        self.assertEqual(database.get_db_stats(), (0, 0))

    def test_budget_upsert(self):
        database.save_budget("Food & Dining", 400)
        database.save_budget("Food & Dining", 450)
        self.assertEqual(database.load_budgets(), {"Food & Dining": 450.0})

    def _rows(self, *specs):
        return pd.DataFrame([
            {"Date": d, "Description": desc, "Amount": amt,
             "Category": "Other", "Type": "Expense"}
            for d, desc, amt in specs
        ])

    def test_renamed_statement_is_not_double_counted(self):
        rows = self._rows(("01/10/26", "ZUS COFFEE", -15.0), ("02/10/26", "GRAB", -9.0))
        self.assertEqual(database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026), (2, 0))
        # Same content, different name and month: everything is a duplicate
        # and no empty statement is created.
        self.assertEqual(database.save_transactions(rows, "renamed.pdf::2026-11", 11, 2026), (0, 2))
        self.assertEqual(database.get_db_stats(), (2, 1))

    def test_overlapping_statement_keeps_only_new_rows(self):
        first = self._rows(("30/09/26", "TNB", -80.0), ("01/10/26", "ZUS COFFEE", -15.0))
        second = self._rows(("01/10/26", "zus  coffee", -15.0), ("02/10/26", "GRAB", -9.0))
        database.save_transactions(first, "a.pdf::2026-09", 9, 2026)
        self.assertEqual(database.save_transactions(second, "b.pdf::2026-10", 10, 2026), (1, 1))
        self.assertEqual(len(database.load_transactions()), 3)

    def test_identical_rows_inside_one_statement_are_kept(self):
        rows = self._rows(("01/10/26", "ZUS COFFEE", -15.0), ("01/10/26", "ZUS COFFEE", -15.0))
        self.assertEqual(database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026), (2, 0))

    def test_reimporting_same_statement_replaces_rows(self):
        rows = self._rows(("01/10/26", "ZUS COFFEE", -15.0))
        database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026)
        self.assertEqual(database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026), (1, 0))
        self.assertEqual(database.get_db_stats(), (1, 1))

    def test_legacy_database_is_migrated_and_duplicates_reported(self):
        # Simulate a database created before tx_hash existed, with one PDF
        # imported under two different months.
        legacy_path = database.DATA_DIR / "legacy.sqlite3"
        conn = sqlite3.connect(str(legacy_path))
        conn.executescript("""
            CREATE TABLE statements (id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE, month INTEGER NOT NULL,
                year INTEGER NOT NULL, imported_at TEXT);
            CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT,
                statement_id INTEGER NOT NULL, transaction_date TEXT,
                description TEXT NOT NULL DEFAULT '', amount REAL NOT NULL DEFAULT 0,
                balance REAL, category TEXT NOT NULL DEFAULT 'Other',
                type TEXT NOT NULL DEFAULT 'Expense');
            INSERT INTO statements VALUES (1, 'mar.pdf::2026-03', 3, 2026, NULL);
            INSERT INTO statements VALUES (2, 'mar.pdf::2026-04', 4, 2026, NULL);
            INSERT INTO transactions (statement_id, transaction_date, description, amount)
                VALUES (1, '01/03/26', 'TNB', -80), (2, '01/03/26', 'TNB', -80);
        """)
        conn.commit()
        conn.close()
        database.DB_PATH = legacy_path
        database.init_db()

        loaded = database.load_transactions()
        self.assertEqual(loaded["tx_hash"].isna().sum(), 0)
        self.assertEqual(loaded["tx_hash"].nunique(), 1)
        dupes = database.find_duplicate_statements()
        self.assertEqual(sorted(dupes["filename"]), ["mar.pdf::2026-03", "mar.pdf::2026-04"])

    def test_overrides_survive_statement_reimport(self):
        rows = self._rows(("01/10/26", "MYSTERY SHOP", -10.0))
        database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026)
        tx_hash = database.load_transactions().iloc[0]["tx_hash"]
        database.save_override(tx_hash, "Shopping", "Expense")

        database.delete_statement("oct.pdf::2026-10")
        database.save_transactions(rows, "oct.pdf::2026-10", 10, 2026)
        self.assertEqual(database.load_transactions().iloc[0]["tx_hash"], tx_hash)
        self.assertEqual(database.load_overrides(), {tx_hash: ("Shopping", "Expense")})

        database.delete_override(tx_hash)
        self.assertEqual(database.load_overrides(), {})

    def test_owner_names_setting(self):
        self.assertEqual(database.get_owner_names(), [])
        database.set_owner_names(["  AHMAD BIN ALI ", "", "A. ALI"])
        self.assertEqual(database.get_owner_names(), ["AHMAD BIN ALI", "A. ALI"])

    def test_custom_rules_order_and_replace(self):
        database.add_custom_rule("springhill", "Fuel")
        database.add_custom_rule("kiplepay", "Investment / ASB", "Investment")
        rules = database.load_custom_rules()
        # Newest rule is checked first.
        self.assertEqual([r["keywords"][0] for r in rules], ["kiplepay", "springhill"])
        self.assertEqual(rules[0]["type_override"], "Investment")
        self.assertIsNone(rules[1]["type_override"])

        kept = database.replace_custom_rules([
            ("springhill", "Fuel", None),
            ("", "Shopping", None),          # dropped: no keyword
            ("tiny shop", None, None),       # dropped: no category
            ("umobile", "Utilities & Bills", float("nan")),
        ])
        self.assertEqual(kept, 2)
        self.assertEqual(
            [(r["keywords"][0], r["category"], r["type_override"]) for r in database.load_custom_rules()],
            [("springhill", "Fuel", None), ("umobile", "Utilities & Bills", None)],
        )
        with self.assertRaises(ValueError):
            database.add_custom_rule("  ", "Fuel")


if __name__ == "__main__":
    unittest.main()
