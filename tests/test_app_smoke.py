"""Smoke test: run the whole Streamlit app on a seeded temporary database."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from analysis.processor import process_transactions
from storage import database

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def seed():
    rows = []
    for month in range(1, 5):
        rows += [
            {"Date": f"05/{month:02d}/26", "Description": "ACME SDN BHD SALARY", "Amount": 3000.0},
            {"Date": f"06/{month:02d}/26", "Description": "SALE DEBIT SPOTIFY * STOCKHOLM", "Amount": -17.5},
            {"Date": f"07/{month:02d}/26", "Description": "SALE DEBIT ZUS COFFEE * KL", "Amount": -15.0},
            {"Date": f"08/{month:02d}/26", "Description": "SALE DEBIT PS SPRINGHILL * PD", "Amount": -60.0},
            {"Date": f"09/{month:02d}/26", "Description": "TRANSFER FROM A/C AHMAD BIN ALI* FUND Future", "Amount": -200.0},
            {"Date": f"10/{month:02d}/26", "Description": "IBK FUND TFR FR A/C JANE DOE DUITNOW QR", "Amount": -50.0},
        ]
        frame = process_transactions(pd.DataFrame(rows[-6:]))
        database.save_transactions(frame, f"stmt{month}.pdf::2026-{month:02d}", month, 2026)
    database.save_budget("Food & Dining", 40)
    database.set_owner_names(["Ahmad Bin Ali"])
    database.add_custom_rule("springhill", "Fuel")
    database.save_goal("Emergency fund", 5000, "2027-06-01", "tabung")
    database.save_goal("New phone", 3000, None, "manual", 500)
    extra = process_transactions(pd.DataFrame([
        {"Date": "02/05/26", "Description": "SALE DEBIT COURSERA.ORG US", "Amount": -120.0},
        {"Date": "03/05/26", "Description": "SALE DEBIT DECATHLON * PJ", "Amount": -600.0},
        {"Date": "04/05/26", "Description": "SALE DEBIT SHELL * KL", "Amount": -50.0},
        {"Date": "05/05/26", "Description": "PLUS TOLL LANE", "Amount": -12.4},
        {"Date": "20/05/26", "Description": "ACME SDN BHD CLAIM 15052026", "Amount": 62.4},
    ]))
    database.save_transactions(extra, "stmt5.pdf::2026-05", 5, 2026)
    hashes = dict(zip(database.load_transactions()["Description"], database.load_transactions()["tx_hash"]))
    database.save_tax_tags({hashes["SALE DEBIT DECATHLON * PJ"]: ("sports", True)})
    database.set_claimed([hashes["SALE DEBIT SHELL * KL"], hashes["PLUS TOLL LANE"]], True)


class AppSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saved = (database.DATA_DIR, database.DB_PATH)
        database.DATA_DIR = Path(self.temp_dir.name)
        database.DB_PATH = database.DATA_DIR / "app.sqlite3"
        database.init_db()

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH = self.saved
        self.temp_dir.cleanup()

    def run_app(self):
        app = AppTest.from_file(APP, default_timeout=60)
        app.run()
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
        return app

    def test_empty_database_shows_getting_started(self):
        app = self.run_app()
        self.assertTrue(any("No saved data found" in i.value for i in app.info))

    def test_all_tabs_render_with_data(self):
        seed()
        app = self.run_app()
        labels = [t.label for t in app.tabs]
        self.assertEqual(labels, [
            "Overview", "Cash Flow Map", "Weekly Analysis", "Monthly Trends",
            "Budgets & Targets", "Recurring", "Insights", "Goals", "Tax Relief", "Claims",
            "Review & Edit",
        ])
        # Spotify, ZUS, PS Springhill and the transfer to Jane Doe repeat
        # monthly; salary (income) and the Tabung transfer (internal) do not count.
        recurring = app.tabs[5]
        self.assertEqual(recurring.metric[0].value, "4")
        # Budget alert: Food & Dining (RM 15 vs RM 40 target) is fine, nothing over.
        self.assertFalse(any("Food & Dining" in e.value for e in app.tabs[4].error))
        goals = app.tabs[7]
        self.assertEqual(len(goals.get("progress")), 2)
        self.assertTrue(any("Download PDF report" == b.label for b in app.tabs[6].get("download_button")))
        tax = app.tabs[8]
        self.assertEqual(tax.metric[0].value, "RM 600.00")
        self.assertEqual(tax.metric[1].value, "1")  # Coursera, waiting for review
        claims = app.tabs[9]
        self.assertEqual(claims.metric[0].value, "RM 62.40")

    def test_link_reimbursement_to_claims(self):
        seed()
        app = self.run_app()
        link = next(b for b in app.tabs[9].button if b.label == "Link these claims")
        link.click().run()
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
        self.assertEqual(app.tabs[9].metric[0].value, "RM 0.00")
        self.assertEqual(app.tabs[9].metric[2].value, "RM 62.40")

    def test_search_box_accepts_regex_characters(self):
        seed()
        app = self.run_app()
        search = next(t for t in app.sidebar.text_input if t.label == "Search Description")
        search.input("(").run()
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])


if __name__ == "__main__":
    unittest.main()
