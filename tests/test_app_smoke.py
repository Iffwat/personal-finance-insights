"""Smoke test: run the whole Streamlit app on a seeded temporary database."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from streamlit.navigation import page as _nav_page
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


PAGES = ["home", "wrapped", "overview", "income", "expenses", "savings", "investments", "kwsp", "cash-flow", "weekly", "monthly", "cost-of-living", "budgets", "goals", "allocate", "periods",
         "insights", "recurring", "tax", "zakat", "claims", "review", "import", "manage"]


def goto(app, url_path):
    """Open one of the app's pages (st.navigation hashes function pages by URL path)."""
    app._page_hash = _nav_page.calc_hash(url_path)
    app.run()
    return app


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
        self.assert_ok(app)
        return app

    def assert_ok(self, app):
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])

    def test_empty_database_points_to_import(self):
        app = self.run_app()
        self.assertTrue(any("No statements yet" in i.value for i in app.info))
        for page in PAGES:
            goto(app, page)
            self.assert_ok(app)

    def test_every_page_renders_with_data(self):
        seed()
        app = self.run_app()
        for page in PAGES:
            goto(app, page)
            self.assert_ok(app)

    def test_every_page_renders_with_one_short_statement(self):
        # A new user's first import covers only a few weeks.
        frame = process_transactions(pd.DataFrame([
            {"Date": "01/10/26", "Description": "SALE DEBIT ZUS COFFEE * KL", "Amount": -15.0},
            {"Date": "20/10/26", "Description": "SALE DEBIT SHELL * KL", "Amount": -50.0},
        ]))
        database.save_transactions(frame, "first.pdf::2026-10", 10, 2026)
        app = self.run_app()
        for page in PAGES:
            goto(app, page)
            self.assert_ok(app)

    def test_page_contents(self):
        seed()
        app = self.run_app()
        # Home: claims owed and tax status from the seeded data.
        home_text = " ".join(m.value for m in app.markdown)
        self.assertIn("RM 62.40 owed to you", home_text)
        self.assertIn("RM 600.00 confirmed", home_text)
        # Spotify, ZUS, PS Springhill and the transfer to Jane Doe repeat
        # monthly; salary (income) and the Tabung transfer (internal) do not count.
        self.assertEqual(goto(app, "recurring").metric[0].value, "4")
        self.assertFalse(any("Food & Dining" in e.value for e in goto(app, "budgets").error))
        self.assertEqual(len(goto(app, "goals").get("progress")), 2)
        self.assertTrue(any(b.label == "Download PDF report" for b in goto(app, "insights").get("download_button")))
        tax = goto(app, "tax")
        self.assertEqual(tax.metric[0].value, "RM 600.00")
        self.assertEqual(tax.metric[1].value, "1")  # Coursera, waiting for review
        self.assertEqual(goto(app, "claims").metric[0].value, "RM 62.40")

    def test_remove_and_restore_recurring_rows(self):
        seed()
        app = goto(self.run_app(), "recurring")
        merchant = app.dataframe[0].value["Merchant"].iloc[0]
        database.set_hidden_recurring([merchant])
        app.run()
        self.assert_ok(app)
        self.assertEqual(app.metric[0].value, "3")
        self.assertNotIn(merchant, list(app.dataframe[0].value["Merchant"]))
        app.multiselect(key="rec_restore").set_value([merchant]).run()
        app.button(key="rec_restore_btn").click().run()
        self.assert_ok(app)
        self.assertEqual(app.metric[0].value, "4")
        self.assertEqual(database.load_hidden_recurring(), [])

    def test_link_reimbursement_to_claims(self):
        seed()
        app = goto(self.run_app(), "claims")
        next(b for b in app.button if b.label == "Link these claims").click().run()
        self.assert_ok(app)
        self.assertEqual(app.metric[0].value, "RM 0.00")
        self.assertEqual(app.metric[2].value, "RM 62.40")

    def test_money_plan_start_save_and_delete(self):
        app = goto(self.run_app(), "allocate")  # works before any import
        next(t for t in app.text_input if t.label == "What is this money?").input("Bonus")
        app.number_input[0].set_value(5000.0)
        next(b for b in app.button if b.label == "Start plan").click().run()
        self.assert_ok(app)
        plan_id = database.load_plans()[0]["id"]
        database.save_plan("Bonus", 5000, [{"purpose": "Car", "amount": 1500.0, "done": True}], plan_id)
        app.run()
        self.assertEqual([m.value for m in app.metric], ["RM 1,500.00", "RM 3,500.00"])
        app.button(key=f"plan_{plan_id}_save").click().run()
        self.assert_ok(app)
        self.assertEqual(database.load_plans()[0]["items"][0]["purpose"], "Car")
        app.button(key=f"plan_{plan_id}_use").click().run()
        self.assert_ok(app)
        self.assertEqual([i["purpose"] for i in database.load_plans()[0]["items"]],
                         ["Invest", "Other / enjoy"])
        app.button(key=f"plan_{plan_id}_delete").click().run()
        self.assert_ok(app)
        self.assertEqual(database.load_plans(), [])

    def test_add_change_and_delete_a_period(self):
        seed()
        app = goto(self.run_app(), "periods")
        next(t for t in app.text_input if t.label == "Name").input("Internship")
        app.selectbox(key="period_new_start").set_value(pd.Period("2026-02", freq="M"))
        app.selectbox(key="period_new_end").set_value(pd.Period("2026-04", freq="M"))
        next(b for b in app.button if b.label == "Add period").click().run()
        self.assert_ok(app)
        period = database.load_periods()[0]
        self.assertEqual((period["name"], period["start"], period["end"]),
                         ("Internship", "2026-02", "2026-04"))
        self.assertTrue(any("RM 9,000.00" in m.value for m in app.markdown))  # three salaries
        goto(app, "wrapped")
        self.assert_ok(app)
        goto(app, "periods")
        app.text_input(key=f"period_{period['id']}_name").input("Part time")
        app.button(key=f"period_{period['id']}_save").click().run()
        self.assert_ok(app)
        self.assertEqual(database.load_periods()[0]["name"], "Part time")
        app.button(key=f"period_{period['id']}_delete").click().run()
        self.assert_ok(app)
        self.assertEqual(database.load_periods(), [])

    def test_salary_cycle_option(self):
        seed()
        app = goto(self.run_app(), "budgets")
        app.radio(key="pay_cycle_mode").set_value("salary").run()
        self.assert_ok(app)
        self.assertTrue(any("05 May to 04 Jun 2026" in m.value for m in app.markdown))
        for page, heading in (("home", app.subheader), ("insights", None)):
            goto(app, page)
            self.assert_ok(app)
            texts = [e.value for e in (app.subheader if page == "home" else app.markdown)]
            self.assertTrue(any("to 04 Jun 2026" in v for v in texts), page)

    def test_search_box_accepts_regex_characters(self):
        seed()
        app = goto(self.run_app(), "overview")
        search = next(t for t in app.sidebar.text_input if t.label == "Search description")
        search.input("(").run()
        self.assert_ok(app)

    def test_filters_only_on_filtered_pages_and_kept_across_pages(self):
        seed()
        app = goto(self.run_app(), "overview")
        months = next(m for m in app.sidebar.multiselect if m.label == "Month")
        months.set_value([1]).run()
        self.assertTrue(any("Showing" in m.value for m in app.markdown))
        goto(app, "tax")
        self.assertFalse(any(m.label == "Month" for m in app.sidebar.multiselect))
        self.assertTrue(any("filters don't apply" in m.value for m in app.markdown))
        goto(app, "weekly")
        months = next(m for m in app.sidebar.multiselect if m.label == "Month")
        self.assertEqual(months.value, [1])
        next(b for b in app.sidebar.button if b.label == "Reset filters").click().run()
        months = next(m for m in app.sidebar.multiselect if m.label == "Month")
        self.assertEqual(months.value, [1, 2, 3, 4, 5])

    def test_tax_quick_review_with_keyboard_buttons(self):
        seed()
        app = goto(self.run_app(), "tax")
        app.toggle(key="tax_quick").set_value(True).run()
        self.assert_ok(app)
        self.assertEqual(app.button(key="tax_quick_yes").proto.shortcut.upper(), "Y")
        app.button(key="tax_quick_yes").click().run()
        self.assert_ok(app)
        self.assertEqual(app.metric[0].value, "RM 720.00")  # Decathlon 600 + Coursera 120
        self.assertEqual(app.metric[1].value, "0")


if __name__ == "__main__":
    unittest.main()
