"""Money plans: tidying rows, totals, storage, backup and delete-all."""
import tempfile
import unittest
from pathlib import Path

from analysis.allocation import clean_items, suggest_split, summarise
from storage import database


class ItemTests(unittest.TestCase):
    def test_blank_rows_dropped_and_values_tidied(self):
        nan = float("nan")
        items = clean_items([
            {"purpose": " Car ", "amount": 1500, "done": True},
            {"purpose": None, "amount": nan, "done": nan},
            {"purpose": "Gift", "amount": nan, "done": None},
        ])
        self.assertEqual(items, [{"purpose": "Car", "amount": 1500.0, "done": True},
                                 {"purpose": "Gift", "amount": 0.0, "done": False}])

    def test_invalid_rows_refused(self):
        for row in ({"purpose": "", "amount": 10}, {"purpose": "Car", "amount": -1}):
            with self.assertRaises(ValueError):
                clean_items([row])

    def test_totals_including_over_allocation(self):
        items = clean_items([{"purpose": "A", "amount": 0.1, "done": True},
                             {"purpose": "B", "amount": 0.2}])
        self.assertEqual(summarise(0.3, items)["left"], 0)
        self.assertEqual(summarise(0.3, items)["used"], 0.1)
        self.assertEqual(summarise(0.2, items)["left"], -0.1)


class SuggestionTests(unittest.TestCase):
    def amounts(self, *args, **kwargs):
        return [p["amount"] for p in suggest_split(*args, **kwargs)]

    def test_debt_then_emergency_then_invest(self):
        # 20% aside, RM 1000 debt, RM 3000 short of 6 x 1000, the rest invested.
        self.assertEqual(self.amounts(10000, 1000, 3000, 1000), [1000, 3000, 4000, 2000])

    def test_small_amount_goes_to_the_first_needs(self):
        self.assertEqual(self.amounts(1000, 500, 0, 1000), [500, 300, 0, 200])

    def test_parts_add_up_and_nothing_negative(self):
        parts = suggest_split(999.99, 0, 99999, 1000, other_share=33)
        self.assertAlmostEqual(sum(p["amount"] for p in parts), 999.99)
        self.assertTrue(all(p["amount"] >= 0 for p in parts))


class PlanStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saved = (database.DATA_DIR, database.DB_PATH)
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "app.sqlite3"

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH = self.saved
        self.temp_dir.cleanup()

    def test_save_update_backup_and_delete_all(self):
        items = [{"purpose": "Car", "amount": 100.0, "done": False}]
        plan_id = database.save_plan("Bonus", 500, items)
        database.save_plan("Bonus 2026", 600, items, plan_id)
        backup = database.backup_bytes()
        database.delete_all_data()
        self.assertEqual(database.load_plans(), [])
        database.restore_backup(backup)
        self.assertEqual(database.load_plans(),
                         [{"id": plan_id, "name": "Bonus 2026", "total": 600.0, "items": items}])

    def test_name_and_amount_required(self):
        for name, total in (("", 5), ("Bonus", 0)):
            with self.assertRaises(ValueError):
                database.save_plan(name, total, [])


if __name__ == "__main__":
    unittest.main()
