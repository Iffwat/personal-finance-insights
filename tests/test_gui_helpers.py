"""Helpers behind the interface: descriptions, colours, labels, filters."""
import unittest
from unittest import mock

from analysis.merchants import clean_description
from ui import i18n
from ui.colors import CATEGORY_COLORS, category_color, color_map
from ui.filters import _sync_choice, _sync_range


class DescriptionTests(unittest.TestCase):
    HEADER = ("Perhatian / Note tempoh 21 hari. Please notify us of any change of address in writing. "
              "Some Bank Berhad (123-M) MUKA/PAGE : 2 TARIKH PENYATA AHMAD BIN ALI 12 JALAN X "
              "ACCOUNT NUMBER PROTECTED BY PIDM UP TO RM250,000 ENTRY DATE TRANSACTION DESCRIPTION "
              "TRANSACTION AMOUNT STATEMENT BALANCE")

    def test_page_break_block_removed_and_text_after_it_kept(self):
        text = f"IBK FUND TFR FR A/C {self.HEADER} JANE DOE* QR123 DUITNOW QR"
        self.assertEqual(clean_description(text), "IBK FUND TFR FR A/C JANE DOE* QR123 DUITNOW QR")

    def test_last_page_footer_removed(self):
        text = "SALE DEBIT SHELL * KL ENDING BALANCE : 15.52 TOTAL CREDIT : 3,489.90 PROTECTED BY PIDM"
        self.assertEqual(clean_description(text), "SALE DEBIT SHELL * KL")

    def test_two_page_breaks_and_untouched_text(self):
        text = f"A {self.HEADER} B {self.HEADER} C"
        self.assertEqual(clean_description(text), "A B C")
        self.assertEqual(clean_description("SALE DEBIT SHELL * KL"), "SALE DEBIT SHELL * KL")
        # A description that is only footer text is kept rather than emptied.
        self.assertEqual(clean_description("ENDING BALANCE : 1.00"), "ENDING BALANCE : 1.00")
        self.assertEqual(clean_description(None), "")


class ColourTests(unittest.TestCase):
    def test_fixed_and_stable_colours(self):
        self.assertEqual(category_color("Fuel"), CATEGORY_COLORS["Fuel"])
        self.assertEqual(category_color("My Own Category"), category_color("My Own Category"))
        self.assertEqual(set(color_map(["Fuel", "X"])), {"Fuel", "X"})


class LanguageTests(unittest.TestCase):
    def test_translation_and_fallback(self):
        state = {}
        with mock.patch.object(i18n.st, "session_state", state), \
                mock.patch.object(i18n, "get_setting", return_value="ms"):
            self.assertEqual(i18n.t("page_home"), "Utama")
            self.assertEqual(i18n.t("stats", s=2, n="10"), "2 penyata · 10 transaksi")
        state = {"lang": "en"}
        with mock.patch.object(i18n.st, "session_state", state):
            self.assertEqual(i18n.t("page_home"), "Home")
        for key, (english, malay) in i18n.STRINGS.items():
            self.assertTrue(english and malay, key)


class FilterStateTests(unittest.TestCase):
    def test_choice_sync(self):
        state = {}
        with mock.patch("ui.filters.st.session_state", state):
            _sync_choice("k", [2026, 2025])
            self.assertEqual(state["k"], [2026, 2025])
            state["k"] = [2025]                     # user picked 2025 only
            _sync_choice("k", [2027, 2026, 2025])   # 2027 imported later
            self.assertEqual(state["k"], [2025, 2027])
            _sync_choice("k", [2027, 2026])         # 2025 deleted
            self.assertEqual(state["k"], [2027])

    def test_range_sync(self):
        state = {}
        with mock.patch("ui.filters.st.session_state", state):
            _sync_range("r", 0, 100)
            self.assertEqual(state["r"], (0, 100))
            _sync_range("r", 0, 200)                # covered everything: widen
            self.assertEqual(state["r"], (0, 200))
            state["r"] = (50, 150)
            _sync_range("r", 0, 120)                # narrowed by the user: clamp
            self.assertEqual(state["r"], (50, 120))


if __name__ == "__main__":
    unittest.main()
