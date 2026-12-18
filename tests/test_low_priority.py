"""Insights, goals, report, suggestions, migrations and backups."""
import datetime as dt
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analysis import insights as I
from analysis.merchants import brand_word, suggest_categories
from analysis.processor import categorize_transaction, process_transactions
from analysis.report import build_monthly_report
from storage import database


def frame(rows):
    df = pd.DataFrame(rows, columns=["Date", "Description", "Amount", "Category", "Type"])
    df["Date"] = pd.to_datetime(df["Date"])
    df["Balance"] = None
    return df


def history():
    rows = []
    for m in range(1, 6):
        rows += [
            (f"2026-{m:02d}-01", "ACME SALARY", 3000, "Salary / Income", "Income"),
            (f"2026-{m:02d}-03", "SALE DEBIT ZUS COFFEE * KL", -15, "Food & Dining", "Expense"),
            (f"2026-{m:02d}-04", "SALE DEBIT ZUS COFFEE * PJ", -16, "Food & Dining", "Expense"),
            (f"2026-{m:02d}-05", "SALE DEBIT SHELL * KL", -80, "Fuel", "Expense"),
            (f"2026-{m:02d}-06", "FUND FUTURE", -300, "Savings / Tabung", "Internal Transfer"),
            (f"2026-{m:02d}-07", "IBK FUND TFR JANE DUITNOW QR", -500, "Person-to-Person Transfer", "External Transfer"),
        ]
    return rows


class InsightTests(unittest.TestCase):
    def test_unusual_transactions(self):
        rows = history() + [("2026-05-20", "SALE DEBIT ZUS COFFEE * KL", -90, "Food & Dining", "Expense"),
                            ("2026-05-21", "SALE DEBIT MYSTERY", -999, "Other", "Expense")]
        out = I.unusual_transactions(frame(rows))
        self.assertEqual(out["Amount"].tolist(), [90.0])  # "Other" has no baseline
        self.assertEqual(out.iloc[0]["Times Usual"], 5.6)  # median 16

    def test_category_spike_and_new_merchant(self):
        rows = history() + [("2026-05-22", "SALE DEBIT PETRON * PD", -300, "Fuel", "Expense"),
                            ("2026-05-23", "SALE DEBIT IKEA * DAMANSARA", -450, "Shopping", "Expense")]
        spikes = I.category_spikes(frame(rows))
        self.assertEqual(spikes["Category"].tolist(), ["Shopping", "Fuel"])
        self.assertEqual(spikes.iloc[1]["Usual"], 80.0)
        fresh = I.new_merchants(frame(rows))
        self.assertEqual(fresh["Merchant"].tolist(), ["IKEA", "PETRON"])

    def test_forecast_projects_spending_not_income(self):
        rows = history() + [
            ("2026-06-01", "ACME SALARY", 3000, "Salary / Income", "Income"),
            ("2026-06-10", "SALE DEBIT SHELL * KL", -300, "Fuel", "Expense"),
        ]
        f = I.month_forecast(frame(rows))
        self.assertEqual((f["year"], f["month"]), (2026, 6))
        self.assertAlmostEqual(f["fraction"], 10 / 30)
        self.assertEqual(f["projected_spend"], 900.0)
        self.assertEqual(f["projected_net"], 2100.0)

    def test_forecast_uses_average_income_before_payday(self):
        rows = history() + [("2026-06-10", "SALE DEBIT SHELL * KL", -100, "Fuel", "Expense")]
        f = I.month_forecast(frame(rows))
        self.assertEqual(f["income"], 0.0)
        self.assertEqual(f["expected_income"], 3000.0)

    def test_runway(self):
        rows = history()  # each month: +3000 - 111 - 500 = +2389
        self.assertIsNone(I.cash_runway(frame(rows), 1000)["months_left"])
        burning = [r if r[4] != "Income" else (r[0], r[1], 100, r[3], r[4]) for r in rows]
        runway = I.cash_runway(frame(burning), 1533)
        self.assertEqual(runway["avg_net"], -511.0)
        self.assertEqual(runway["months_left"], 3.0)
        self.assertEqual(runway["months_used"], 3)

    def test_latest_balance(self):
        df = frame(history())
        self.assertIsNone(I.latest_balance(df))
        df.loc[3, "Balance"] = 1234.5
        self.assertEqual(I.latest_balance(df), 1234.5)

    def test_goal_progress(self):
        df = frame(history() + [("2026-05-15", "WTDRW FUTURE", 100, "Tabung Withdrawal", "Internal Transfer")])
        self.assertEqual(I.tabung_balance(df), 1400.0)
        goal = {"source": "tabung", "target_amount": 5000, "manual_amount": 0, "target_date": "2027-05-01"}
        p = I.goal_progress(goal, df, today="2026-05-31")
        self.assertEqual((p["saved"], p["remaining"], p["months_left"]), (1400.0, 3600.0, 12))
        self.assertEqual(p["monthly_needed"], 300.0)
        self.assertEqual(p["monthly_rate"], 300.0)
        self.assertEqual(p["status"], "On track")
        manual = I.goal_progress({"source": "manual", "target_amount": 100, "manual_amount": 150,
                                  "target_date": None}, df)
        self.assertEqual((manual["status"], manual["percent"]), ("Reached", 100.0))


class ReportTests(unittest.TestCase):
    def test_pdf_report(self):
        rows = history() + [("2026-05-09", "CAF\u00c9 \u5496\u5561 \U0001F600", -20, "Food & Dining", "Expense")]
        pdf = build_monthly_report(frame(rows), 2026, 5, {"Fuel": 50})
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 1500)
        empty = build_monthly_report(frame(rows), 2025, 1)
        self.assertTrue(empty.startswith(b"%PDF"))


class SuggestionAndSpeedTests(unittest.TestCase):
    def test_brand_word(self):
        self.assertEqual(brand_word("KK SUPER MART - CGC"), "kk")
        self.assertEqual(brand_word("THE KEDAI 99 SPEEDMART"), "speedmart")
        self.assertEqual(brand_word("1234"), "")

    def test_suggestions_ignore_place_names(self):
        df = frame([
            ("2026-01-01", "SALE DEBIT KK MART CGC * KL", -5, "Convenience Stores", "Expense"),
            ("2026-01-02", "SALE DEBIT SHELL - TAPAH * PERAK", -50, "Fuel", "Expense"),
            ("2026-01-03", "SALE DEBIT GRAB - TAPAH", -9, "Transport", "Expense"),
            ("2026-01-04", "SALE DEBIT GRAB - KL", -9, "Food & Dining", "Expense"),
        ])
        out = suggest_categories(df, ["KK SUPER MART - NLS", "SUBWAY TAPAH", "GRAB X"])
        self.assertEqual(out, {"KK SUPER MART - NLS": ("Convenience Stores", "KK MART CGC")})

    def test_vectorized_processing_matches_row_by_row(self):
        descriptions = ["ZUS COFFEE", "SHELL KL", "TRANSFER FROM A/C AHMAD BIN ALI* Toll", "MYSTERY",
                        "FUND FUTURE", "ZUS COFFEE"]
        df = pd.DataFrame({"Date": "01/10/26", "Description": descriptions,
                           "Amount": [-5, -50, -12, 20, -100, -6]})
        out = process_transactions(df, ["Ahmad Bin Ali"])
        for (_, row), desc in zip(out.iterrows(), descriptions):
            category, override = categorize_transaction(desc, 0, ["Ahmad Bin Ali"])
            self.assertEqual(row["Category"], category)
            expected_type = override or ("Income" if row["Amount"] >= 0 else "Expense")
            self.assertEqual(row["Type"], expected_type)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saved = (database.DATA_DIR, database.DB_PATH)
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "t.sqlite3"
        database.init_db()

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH = self.saved
        self.temp_dir.cleanup()

    def _seed(self):
        rows = pd.DataFrame([{"Date": "01/10/26", "Description": "ZUS", "Amount": -5.0,
                              "Category": "Food & Dining", "Type": "Expense"}])
        database.save_transactions(rows, "a.pdf::2026-10", 10, 2026)
        database.save_budget("Fuel", 100)

    def test_schema_version_and_newer_database_refused(self):
        self.assertEqual(database.schema_version(), database.SCHEMA_VERSION)
        with closing(sqlite3.connect(str(database.DB_PATH))) as conn:
            conn.execute(f"PRAGMA user_version = {database.SCHEMA_VERSION + 1}")
            conn.commit()
        database._initialized_paths.clear()
        with self.assertRaisesRegex(RuntimeError, "newer version"):
            database.init_db()

    def test_backup_restore_round_trip(self):
        self._seed()
        backup = database.backup_bytes()
        database.delete_all_data()
        self.assertEqual(database.get_db_stats(), (0, 0))
        self.assertEqual(database.load_budgets(), {})
        safety = database.restore_backup(backup)
        self.assertTrue(safety.exists())
        self.assertEqual(database.get_db_stats(), (1, 1))
        self.assertEqual(database.load_budgets(), {"Fuel": 100.0})

    def test_delete_all_keeps_safety_copy(self):
        self._seed()
        safety = database.delete_all_data()
        self.assertEqual(database.get_db_stats(), (0, 0))
        with closing(sqlite3.connect(str(safety))) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 1)

    def test_restore_rejects_bad_files(self):
        with self.assertRaisesRegex(ValueError, "not a database backup"):
            database.restore_backup(b"hello")
        other = database.DATA_DIR / "other.sqlite3"
        with closing(sqlite3.connect(str(other))) as conn:
            conn.execute("CREATE TABLE x (a)")
            conn.commit()
        with self.assertRaisesRegex(ValueError, "not a database backup"):
            database.restore_backup(other.read_bytes())

    def test_restoring_an_old_backup_upgrades_it(self):
        old = database.DATA_DIR / "old.sqlite3"
        with closing(sqlite3.connect(str(old))) as conn:
            conn.executescript("""
                CREATE TABLE statements (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL UNIQUE, month INTEGER NOT NULL,
                    year INTEGER NOT NULL, imported_at TEXT);
                CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    statement_id INTEGER NOT NULL, transaction_date TEXT,
                    description TEXT NOT NULL DEFAULT '', amount REAL NOT NULL DEFAULT 0,
                    balance REAL, category TEXT NOT NULL DEFAULT 'Other',
                    type TEXT NOT NULL DEFAULT 'Expense');
                INSERT INTO statements VALUES (1, 'old.pdf::2026-01', 1, 2026, NULL);
                INSERT INTO transactions (statement_id, transaction_date, description, amount)
                    VALUES (1, '01/01/26', 'TNB', -80);
            """)
            conn.commit()
        database.restore_backup(old.read_bytes())
        self.assertEqual(database.schema_version(), database.SCHEMA_VERSION)
        self.assertFalse(database.load_transactions()["tx_hash"].isna().any())
        self.assertTrue(database.load_goals().empty)

    def test_goals_crud(self):
        goal_id = database.save_goal("Emergency fund", 5000, dt.date(2027, 6, 1).isoformat(), "tabung")
        database.save_goal("Emergency fund", 6000, None, "manual", 250, goal_id=goal_id)
        goals = database.load_goals()
        self.assertEqual(goals.iloc[0][["target_amount", "source", "manual_amount"]].tolist(),
                         [6000.0, "manual", 250.0])
        self.assertIsNone(goals.iloc[0]["target_date"])
        for bad in [("", 10), ("x", 0)]:
            with self.assertRaises(ValueError):
                database.save_goal(*bad)
        with self.assertRaises(ValueError):
            database.save_goal("x", 10, None, "crypto")
        database.delete_goal(goal_id)
        self.assertTrue(database.load_goals().empty)


if __name__ == "__main__":
    unittest.main()
