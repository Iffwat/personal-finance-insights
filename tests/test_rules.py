import unittest

import pandas as pd

from analysis.processor import (
    RULES, categorize_transaction, load_default_rules, matches_keyword,
    process_transactions,
)


class KeywordMatchingTests(unittest.TestCase):
    def test_whole_word_matching(self):
        self.assertTrue(matches_keyword("sale debit shell kl", "shell"))
        self.assertFalse(matches_keyword("sale debit shellac store", "shell"))
        # "hbo" must not match inside "southbo"
        self.assertFalse(matches_keyword("petron juru southbo* penang", "hbo"))

    def test_punctuation_edge_keeps_prefix_matching(self):
        self.assertTrue(matches_keyword("grab-food order", "grab-"))
        self.assertTrue(matches_keyword("plus-kajang toll", "plus-"))

    def test_regex_keywords(self):
        self.assertTrue(matches_keyword("ibk fund tfr restorantokkeramat", "re:(?<![a-z])restoran"))
        self.assertFalse(matches_keyword("anything", "re:[unclosed"))

    def test_default_rules_load_from_json(self):
        rules = load_default_rules()
        self.assertEqual(rules, RULES)
        self.assertTrue(all(r["keywords"] and r["category"] for r in rules))
        self.assertEqual([r["category"] for r in rules if r["priority"]],
                         ["Refund", "Tabung Withdrawal", "Savings / Tabung", "Other Internal Transfer"])

    def test_previously_misclassified_merchants(self):
        self.assertEqual(
            categorize_transaction("SALE DEBIT FAMILYMART-SBAN GAT* SEREMBAN, MY SALE DEBIT")[0],
            "Convenience Stores",
        )
        self.assertEqual(
            categorize_transaction("PRE-AUTH MYDEBIT PETRON JURU SOUTHBO* PENANG")[0],
            "Fuel",
        )


class CustomRuleTests(unittest.TestCase):
    def test_custom_rules_win_over_defaults(self):
        custom = [{"keywords": ["zus coffee"], "category": "Treats", "type_override": None}]
        self.assertEqual(
            categorize_transaction("ZUS COFFEE KL", -5, custom_rules=custom),
            ("Treats", None),
        )

    def test_custom_rules_do_not_touch_own_account_transfers(self):
        custom = [{"keywords": ["springhill"], "category": "Fuel", "type_override": None}]
        tabung = "TRANSFER FROM A/C AHMAD BIN ALI* MBB SPRINGHILL FUND Future"
        self.assertEqual(
            categorize_transaction(tabung, -100, custom_rules=custom),
            ("Savings / Tabung", "Internal Transfer"),
        )
        allocation = "IBK FUND TFR FR A/C AHMAD BIN ALI* SPRINGHILL Toll"
        self.assertEqual(
            categorize_transaction(allocation, -12, owner_names=["Ahmad Bin Ali"], custom_rules=custom),
            ("Toll Allocation", "Internal Transfer"),
        )
        self.assertEqual(
            categorize_transaction("PRE-AUTH DEBIT PS SPRINGHILL", -50, custom_rules=custom),
            ("Fuel", None),
        )

    def test_custom_rule_type_override(self):
        custom = [{"keywords": ["springhill"], "category": "Fuel", "type_override": None},
                  {"keywords": ["kiplepay"], "category": "Investment / ASB", "type_override": "Investment"}]
        df = process_transactions(pd.DataFrame([
            {"Date": "01/10/26", "Description": "PRE-AUTH DEBIT PS SPRINGHILL * PORT DICKSON", "Amount": -50.0},
            {"Date": "02/10/26", "Description": "FPX KIPLEPAY SDN BHD", "Amount": -100.0},
        ]), custom_rules=custom)
        self.assertEqual(df["Category"].tolist(), ["Fuel", "Investment / ASB"])
        self.assertEqual(df["Type"].tolist(), ["Expense", "Investment"])


if __name__ == "__main__":
    unittest.main()
