"""CSV and OFX/QFX statement import.

CSV exports differ between banks and e-wallets, so columns are matched by
name: a date column, a description column, and either one signed amount
column or separate money-out / money-in columns. A balance column is used
when present.
"""
import re
from pathlib import Path

import pandas as pd

from parsers.base import BaseParser

COLUMNS = ["Date", "Description", "Amount", "Balance"]

DATE_NAMES = ("transaction date", "posting date", "date", "tarikh", "time", "datetime")
DESC_NAMES = ("description", "details", "transaction details", "particulars", "keterangan",
              "merchant", "narrative", "reference", "remarks", "transaction type", "type")
AMOUNT_NAMES = ("amount", "amount (rm)", "transaction amount", "jumlah", "amaun")
DEBIT_NAMES = ("debit", "withdrawal", "withdrawals", "money out", "paid out", "debit amount", "dr")
CREDIT_NAMES = ("credit", "deposit", "deposits", "money in", "paid in", "credit amount", "cr")
BALANCE_NAMES = ("balance", "running balance", "baki", "wallet balance")


def _norm(name):
    return re.sub(r"\s+", " ", str(name).strip().lower())


def _find(columns, names):
    """First column whose normalized name equals, then contains, a candidate."""
    normalized = {c: _norm(c) for c in columns}
    for name in names:
        for col, norm in normalized.items():
            if norm == name:
                return col
    for name in names:
        for col, norm in normalized.items():
            if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", norm):
                return col
    return None


def parse_money(value):
    """Parse '1,234.50', 'RM -12.00', '(12.00)', '12.00 DR', '12.00-' etc."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().upper().replace("RM", "").replace("MYR", "").replace(" ", "").strip()
    # "3,00" or "1.234,56" use a decimal comma; "1,234.56" and "1,234" use
    # commas for thousands.
    if re.fullmatch(r"[(+-]?\d{1,3}(\.\d{3})*,\d{2}[)+-]?(DR|CR)?", text) or \
            re.fullmatch(r"[(+-]?\d+,\d{2}[)+-]?(DR|CR)?", text):
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    if not text or text in {"-", "NAN"}:
        return None
    sign = 1.0
    if text.startswith("(") and text.endswith(")"):
        sign, text = -1.0, text[1:-1]
    if text.endswith("DR"):
        sign, text = -1.0, text[:-2]
    elif text.endswith("CR"):
        text = text[:-2]
    text = text.strip()
    if text.endswith("-"):
        sign, text = -sign, text[:-1]
    elif text.endswith("+"):
        text = text[:-1]
    try:
        return sign * float(text.strip())
    except ValueError:
        return None


def _format_dates(series):
    dates = pd.to_datetime(series, dayfirst=True, errors="coerce", format="mixed")
    return dates.dt.strftime("%d/%m/%Y")


def parse_csv_frame(raw):
    """Map an arbitrary statement table to Date/Description/Amount/Balance."""
    raw = raw.dropna(how="all")
    cols = list(raw.columns)
    date_col = _find(cols, DATE_NAMES)
    desc_col = _find([c for c in cols if c != date_col], DESC_NAMES)
    amount_col = _find(cols, AMOUNT_NAMES)
    debit_col = _find(cols, DEBIT_NAMES)
    credit_col = _find([c for c in cols if c != debit_col], CREDIT_NAMES)
    balance_col = _find(cols, BALANCE_NAMES)
    if date_col is None or desc_col is None or (amount_col is None and debit_col is None and credit_col is None):
        raise ValueError(
            "Could not find date, description and amount columns in this CSV. "
            f"Columns found: {', '.join(map(str, cols))}"
        )

    if amount_col is not None:
        amounts = raw[amount_col].map(parse_money)
    else:
        out = raw[debit_col].map(parse_money) if debit_col is not None else 0
        inc = raw[credit_col].map(parse_money) if credit_col is not None else 0
        out = pd.Series(out, index=raw.index).fillna(0).abs()
        inc = pd.Series(inc, index=raw.index).fillna(0).abs()
        amounts = inc - out

    df = pd.DataFrame({
        "Date": _format_dates(raw[date_col]),
        "Description": raw[desc_col].fillna("").astype(str).str.strip(),
        "Amount": amounts,
        "Balance": raw[balance_col].map(parse_money) if balance_col is not None else None,
    })
    df = df.dropna(subset=["Date", "Amount"])
    df = df[df["Amount"] != 0]
    return df[COLUMNS].reset_index(drop=True)


class CsvParser(BaseParser):
    """CSV or Excel export from a bank or e-wallet."""

    def _read(self):
        path = Path(self.pdf_path)
        if path.suffix.lower() in (".xlsx", ".xls"):
            raw = pd.read_excel(path, dtype=str)
        else:
            raw = pd.read_csv(path, dtype=str, sep=None, engine="python", encoding="utf-8-sig")
        return parse_csv_frame(raw)

    def extract_transactions(self):
        if not hasattr(self, "_df"):
            self._df = self._read()
        return self._df.copy()

    def extract_ending_balance(self):
        df = self.extract_transactions()
        balances = df["Balance"].dropna()
        return float(balances.iloc[-1]) if not balances.empty else 0.0


_OFX_TX = re.compile(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>))", re.S | re.I)


def _ofx_field(block, tag):
    match = re.search(rf"<{tag}>\s*([^<\r\n]*)", block, re.I)
    return match.group(1).strip() if match else None


def parse_ofx_text(text):
    """Parse OFX/QFX (SGML or XML) into Date/Description/Amount/Balance."""
    rows = []
    for block in _OFX_TX.findall(text):
        posted = _ofx_field(block, "DTPOSTED")
        amount = parse_money(_ofx_field(block, "TRNAMT"))
        if not posted or amount is None:
            continue
        name = _ofx_field(block, "NAME") or ""
        memo = _ofx_field(block, "MEMO") or ""
        description = name if not memo or memo == name else f"{name} {memo}".strip()
        date = pd.to_datetime(posted[:8], format="%Y%m%d", errors="coerce")
        if pd.isna(date):
            continue
        rows.append({"Date": date.strftime("%d/%m/%Y"), "Description": description.strip(),
                     "Amount": amount, "Balance": None})
    df = pd.DataFrame(rows, columns=COLUMNS)
    ledger = re.search(r"<LEDGERBAL>.*?<BALAMT>\s*([^<\r\n]+)", text, re.S | re.I)
    ending = parse_money(ledger.group(1)) if ledger else None
    return df, ending


class OfxParser(BaseParser):
    """OFX / QFX export (Quicken / Money format)."""

    def _parse(self):
        if not hasattr(self, "_result"):
            raw = Path(self.pdf_path).read_bytes()
            text = raw.decode("utf-8", errors="replace")
            self._result = parse_ofx_text(text)
        return self._result

    def extract_transactions(self):
        return self._parse()[0].copy()

    def extract_ending_balance(self):
        ending = self._parse()[1]
        return float(ending) if ending is not None else 0.0
