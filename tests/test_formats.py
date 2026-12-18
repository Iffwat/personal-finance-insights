"""CSV / Excel / OFX import and format auto-detection."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from parsers.registry import AUTO, detect_parser_name, make_parser, parser_names
from parsers.tabular import parse_csv_frame, parse_money, parse_ofx_text

OFX_SGML = """OFXHEADER:100
DATA:OFXSGML
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>MYR
<BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261005120000<TRNAMT>-15.50<NAME>ZUS COFFEE<MEMO>KL
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261028<TRNAMT>3000.00<NAME>ACME SALARY<MEMO>ACME SALARY
</BANKTRANLIST>
<LEDGERBAL><BALAMT>2984.50<DTASOF>20261031</LEDGERBAL>
</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""


class MoneyTests(unittest.TestCase):
    def test_formats(self):
        cases = {"1,234.50": 1234.5, "RM -12.00": -12.0, "(12.00)": -12.0, "12.00 DR": -12.0,
                 "12.00 CR": 12.0, "12.00-": -12.0, "12.00+": 12.0, "": None, "-": None, "abc": None,
                 "3,00": 3.0, "-3,00": -3.0, "1.234,56": 1234.56, "1,234": 1234.0, "1,234.5": 1234.5}
        for text, expected in cases.items():
            self.assertEqual(parse_money(text), expected, text)
        self.assertEqual(parse_money(5), 5.0)


class CsvTests(unittest.TestCase):
    def test_single_amount_column(self):
        raw = pd.DataFrame({
            "Transaction Date": ["05/10/2026", "06/10/2026"],
            "Description": ["ZUS COFFEE", "SALARY"],
            "Amount (RM)": ["-15.50", "3,000.00"],
            "Balance": ["984.50", "3,984.50"],
        })
        df = parse_csv_frame(raw)
        self.assertEqual(df["Date"].tolist(), ["05/10/2026", "06/10/2026"])
        self.assertEqual(df["Amount"].tolist(), [-15.5, 3000.0])
        self.assertEqual(df["Balance"].tolist(), [984.5, 3984.5])

    def test_debit_credit_columns_and_blank_rows(self):
        raw = pd.DataFrame({
            "Date": ["2026-10-05", "2026-10-06", None],
            "Details": ["Grab ride", "Top up", None],
            "Money Out": ["12.00", "", None],
            "Money In": ["", "50.00", None],
        })
        df = parse_csv_frame(raw)
        self.assertEqual(df["Amount"].tolist(), [-12.0, 50.0])
        self.assertEqual(df["Description"].tolist(), ["Grab ride", "Top up"])
        self.assertTrue(df["Balance"].isna().all())

    def test_missing_columns_explain_what_was_found(self):
        with self.assertRaisesRegex(ValueError, "Columns found: Foo, Bar"):
            parse_csv_frame(pd.DataFrame({"Foo": ["1"], "Bar": ["2"]}))

    def test_csv_file_through_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wallet.csv"
            path.write_text("Date;Description;Amount\n05/10/2026;Parking;-3,00\n", encoding="utf-8")
            # Semicolon-separated with a decimal comma: -3,00 is RM 3, not 300.
            name, parser = make_parser(str(path))
            self.assertEqual(name, "CSV / Excel")
            self.assertEqual(parser.extract_transactions()["Amount"].tolist(), [-3.0])
            path.write_text("Date,Description,Amount\n05/10/2026,Parking,-3.00\n", encoding="utf-8")
            _, parser = make_parser(str(path))
            self.assertEqual(parser.extract_transactions()["Amount"].tolist(), [-3.0])

    def test_excel_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.xlsx"
            pd.DataFrame({"Date": ["05/10/2026"], "Description": ["Shopee"],
                          "Debit": ["40.00"], "Credit": [""]}).to_excel(path, index=False)
            _, parser = make_parser(str(path))
            df = parser.extract_transactions()
            self.assertEqual(df["Amount"].tolist(), [-40.0])
            self.assertEqual(parser.extract_ending_balance(), 0.0)


class OfxTests(unittest.TestCase):
    def test_sgml_ofx(self):
        df, ending = parse_ofx_text(OFX_SGML)
        self.assertEqual(df["Date"].tolist(), ["05/10/2026", "28/10/2026"])
        self.assertEqual(df["Description"].tolist(), ["ZUS COFFEE KL", "ACME SALARY"])
        self.assertEqual(df["Amount"].tolist(), [-15.5, 3000.0])
        self.assertEqual(ending, 2984.5)

    def test_xml_ofx_file(self):
        xml = OFX_SGML.replace("<TRNAMT>-15.50", "<TRNAMT>-15.50</TRNAMT>").replace(
            "<MEMO>KL", "<MEMO>KL</MEMO></STMTTRN>")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "statement.qfx"
            path.write_text(xml, encoding="utf-8")
            name, parser = make_parser(str(path))
            self.assertEqual(name, "OFX / QFX")
            self.assertEqual(len(parser.extract_transactions()), 2)
            self.assertEqual(parser.extract_ending_balance(), 2984.5)


class DetectionTests(unittest.TestCase):
    def test_parser_names(self):
        self.assertEqual(parser_names()[0], AUTO)
        self.assertIn("Maybank", parser_names())

    def _detect_pdf(self, text):
        with mock.patch("parsers.registry._first_pages_text", return_value=text):
            return detect_parser_name("statement.pdf")

    def test_pdf_detection(self):
        self.assertEqual(self._detect_pdf("MALAYAN BANKING BERHAD\nStatement"), "Maybank")
        lines = "01/10/26 SALE DEBIT 15.50- 984.50\n02/10/26 SALARY 100.00+ 1,084.50"
        self.assertEqual(self._detect_pdf(lines), "Maybank")
        self.assertEqual(self._detect_pdf("Some Other Bank\nDate Description Amount"), "Generic PDF")

    def test_unsupported_and_mismatched_files(self):
        with self.assertRaisesRegex(ValueError, "Unsupported file type"):
            detect_parser_name("notes.txt")
        with self.assertRaisesRegex(ValueError, "cannot read .csv"):
            make_parser("statement.csv", "Maybank")


if __name__ == "__main__":
    unittest.main()
