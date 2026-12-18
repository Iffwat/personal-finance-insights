import re

import pandas as pd
import pdfplumber

from parsers.base import BaseParser

# Matches: 02/05/26 SALE DEBIT 2.62- 12.90
# Groups: date (DD/MM/YY), description, amount, sign (+/-), running balance
TX_PATTERN = re.compile(
    r"^(\d{2}/\d{2}/\d{2})\s+(.+?)\s+([\d,]+\.\d{2})([+-])\s+([\d,]+\.\d{2})$"
)
OPENING_PATTERN = re.compile(r"BEGINNING BALANCE\s+([\d,]+\.\d{2})")

# Lines that belong to page headers/footers, never to a transaction memo.
IGNORED_MARKERS = (
    "Perhatian",
    "All items and balances",
    "STATEMENT DATE",
    "BEGINNING BALANCE",
    "ENDING BALANCE",
)

COLUMNS = ["Date", "Description", "Amount", "Balance"]


def _to_float(text):
    return float(text.replace(",", ""))


def parse_lines(lines):
    """Parse Maybank statement text lines.

    Returns ``(transactions_df, opening_balance, ending_balance)``. The opening
    balance is ``None`` when the statement does not show one. This function is
    pure so it can be tested without a PDF.
    """
    transactions = []
    current = None
    opening_balance = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue

        if opening_balance is None:
            opening = OPENING_PATTERN.search(line)
            if opening:
                opening_balance = _to_float(opening.group(1))
                continue

        match = TX_PATTERN.match(line)
        if match:
            if current:
                transactions.append(current)
            amount = _to_float(match.group(3))
            if match.group(4) == "-":
                amount = -amount
            current = {
                "Date": match.group(1),
                "Description": match.group(2).strip(),
                "Amount": amount,
                "Balance": _to_float(match.group(5)),
            }
        elif current:
            # Continuation of the previous transaction's description, unless
            # it is a known header/footer line.
            if line.startswith("(") or any(m in line for m in IGNORED_MARKERS):
                continue
            current["Description"] += f" {line}"

    if current:
        transactions.append(current)

    df = pd.DataFrame(transactions, columns=COLUMNS)
    ending_balance = float(df["Balance"].iloc[-1]) if not df.empty else 0.0
    return df, opening_balance, ending_balance


class MaybankParser(BaseParser):
    def __init__(self, pdf_path):
        super().__init__(pdf_path)
        self._result = None

    def _parse(self):
        # Read the PDF once; later calls reuse the cached result.
        if self._result is None:
            lines = []
            with pdfplumber.open(self.pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        lines.extend(text.split("\n"))
            self._result = parse_lines(lines)
        return self._result

    def extract_transactions(self) -> pd.DataFrame:
        return self._parse()[0].copy()

    def extract_opening_balance(self):
        return self._parse()[1]

    def extract_ending_balance(self) -> float:
        return self._parse()[2]
