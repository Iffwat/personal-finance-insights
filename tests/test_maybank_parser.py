"""Parser regression tests using anonymized statement text (no real PDFs)."""
import unittest
from pathlib import Path

from analysis.reconcile import reconcile_balances
from parsers.maybank import parse_lines

FIXTURE = Path(__file__).parent / "fixtures" / "maybank_sample.txt"


class MaybankParserTests(unittest.TestCase):
    def setUp(self):
        lines = FIXTURE.read_text(encoding="utf-8").splitlines()
        self.df, self.opening, self.ending = parse_lines(lines)

    def test_extracts_every_transaction_with_balance(self):
        self.assertEqual(list(self.df.columns), ["Date", "Description", "Amount", "Balance"])
        self.assertEqual(len(self.df), 4)
        self.assertEqual(self.df["Amount"].tolist(), [-15.50, -200.00, 1751.70, -12.50])
        self.assertEqual(self.df["Balance"].tolist(), [984.50, 784.50, 2536.20, 2523.70])

    def test_multiline_descriptions_are_joined(self):
        self.assertEqual(self.df.loc[0, "Description"], "SALE DEBIT ZUS COFFEE KL")
        self.assertEqual(
            self.df.loc[1, "Description"],
            "TRANSFER FROM A/C AHMAD BIN ALI* 00000001 FUND Future",
        )

    def test_footer_and_header_lines_are_not_glued_to_descriptions(self):
        salary = self.df.loc[2, "Description"]
        self.assertEqual(salary, "SALARY ELVIRA SYSTEMS SDN.")
        last = self.df.loc[3, "Description"]
        self.assertNotIn("ENDING BALANCE", last)
        self.assertTrue(last.endswith("DUITNOW QR"))

    def test_opening_and_ending_balance(self):
        self.assertEqual(self.opening, 1000.00)
        self.assertEqual(self.ending, 2523.70)

    def test_sample_statement_reconciles(self):
        self.assertTrue(reconcile_balances(self.df, self.opening).empty)

    def test_empty_input(self):
        df, opening, ending = parse_lines([])
        self.assertTrue(df.empty)
        self.assertIsNone(opening)
        self.assertEqual(ending, 0.0)


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        lines = FIXTURE.read_text(encoding="utf-8").splitlines()
        self.df, self.opening, _ = parse_lines(lines)

    def test_dropped_row_is_detected(self):
        missing = self.df.drop(index=1).reset_index(drop=True)
        issues = reconcile_balances(missing, self.opening)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues.iloc[0]["Description"], "SALARY ELVIRA SYSTEMS SDN.")
        self.assertAlmostEqual(issues.iloc[0]["Difference"], -200.00)

    def test_wrong_sign_is_detected(self):
        flipped = self.df.copy()
        flipped.loc[0, "Amount"] = 15.50
        issues = reconcile_balances(flipped, self.opening)
        self.assertEqual(issues["Row"].tolist(), [1])

    def test_without_opening_balance_first_row_is_skipped(self):
        flipped = self.df.copy()
        flipped.loc[0, "Amount"] = 15.50
        self.assertTrue(reconcile_balances(flipped, None).empty)

    def test_no_balance_column_means_nothing_to_check(self):
        self.assertTrue(reconcile_balances(self.df.drop(columns=["Balance"])).empty)


if __name__ == "__main__":
    unittest.main()


class PasswordTests(unittest.TestCase):
    def test_password_error_is_reported_clearly(self):
        from unittest import mock

        from pdfminer.pdfdocument import PDFPasswordIncorrect

        from parsers.base import PasswordRequiredError, open_pdf

        def locked(*_args, **_kwargs):
            # pdfplumber wraps pdfminer's error in its own exception.
            try:
                raise PDFPasswordIncorrect()
            except PDFPasswordIncorrect as exc:
                raise RuntimeError("wrapped") from exc

        with mock.patch("parsers.base.pdfplumber.open", side_effect=locked):
            with self.assertRaisesRegex(PasswordRequiredError, "password-protected"):
                open_pdf("statement.pdf")
            with self.assertRaisesRegex(PasswordRequiredError, "incorrect"):
                open_pdf("statement.pdf", password="wrong")

    def test_other_errors_pass_through(self):
        from unittest import mock

        from parsers.base import open_pdf

        with mock.patch("parsers.base.pdfplumber.open", side_effect=FileNotFoundError("x")):
            with self.assertRaises(FileNotFoundError):
                open_pdf("missing.pdf")

    def test_password_is_passed_to_pdfplumber(self):
        from unittest import mock

        from parsers.maybank import MaybankParser

        with mock.patch("parsers.base.pdfplumber.open") as opened:
            opened.return_value.__enter__.return_value.pages = []
            parser = MaybankParser("statement.pdf", password="secret-test")
            parser.extract_transactions()
            parser.extract_ending_balance()
        opened.assert_called_once_with("statement.pdf", password="secret-test")
