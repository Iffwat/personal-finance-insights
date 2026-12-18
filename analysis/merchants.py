"""Merchant-name extraction and grouping helpers.

Bank descriptions wrap the merchant in channel boilerplate, reference numbers
and locations, e.g. ``SALE DEBIT SEOUL GARDEN * MELAKA, MY SALE DEBIT``.
``merchant_key`` reduces that to ``SEOUL GARDEN`` so rows can be grouped.
"""
import re

import pandas as pd

_CHANNEL_PREFIX = re.compile(
    r"^(?:"
    r"sale debit|payment via mydebit|pre-auth (?:debit|refund|mydebit)|"
    r"pymt from a/c|fpx payment fr a/|ibk fund tfr (?:fr|to) a/c|"
    r"transfer (?:from|to) a/c|fund transfer (?:from|to) a/c?|"
    r"interbank giro|instant transfer|debit advice"
    r")\s*",
    re.IGNORECASE,
)
# Tokens that are reference numbers: anything containing 4+ digits.
_REFERENCE = re.compile(r"\S*\d{4,}\S*")
_CHANNEL_SUFFIX = re.compile(
    r"\b(?:sale debit|payment via mydebit|pre-?auth(?: mydebit| debit)?|duitnow qr|"
    r"mae qr|prepaid reload)\b.*$",
    re.IGNORECASE,
)


def _clean_segment(segment):
    text = _REFERENCE.sub(" ", segment)
    text = _CHANNEL_SUFFIX.sub(" ", text)
    text = text.split(",")[0]  # drop ", MY" style location suffixes
    text = re.sub(r"[^\w&.'/-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip(" -./")


def merchant_key(description):
    """Return a short, upper-case merchant label for grouping, or ''."""
    text = re.sub(r"\s+", " ", str(description or "")).strip()
    text = _CHANNEL_PREFIX.sub("", text)
    for segment in text.split("*"):
        cleaned = _clean_segment(segment)
        if sum(ch.isalpha() for ch in cleaned) >= 3:
            return cleaned.upper()
    fallback = _clean_segment(text)
    if fallback:
        return fallback.upper()
    # No merchant name at all (e.g. a bare FPX reference): keep the channel
    # so the row still lands in a recognisable group.
    original = re.sub(r"\s+", " ", str(description or "")).strip()
    return original.split("*")[0].strip().upper()[:40]


def uncategorized_merchants(df, category="Other"):
    """Rank merchants of uncategorised spending by total amount spent.

    Returns columns: Merchant, Transactions, Total (RM, positive), Example.
    """
    columns = ["Merchant", "Transactions", "Total", "Example"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    rows = df[(df["Category"] == category) & (df["Amount"] < 0)].copy()
    if rows.empty:
        return pd.DataFrame(columns=columns)
    rows["Merchant"] = rows["Description"].map(merchant_key)
    grouped = (
        rows.groupby("Merchant")
        .agg(
            Transactions=("Amount", "size"),
            Total=("Amount", lambda s: float(-s.sum())),
            Example=("Description", "first"),
        )
        .reset_index()
        .sort_values(["Total", "Transactions"], ascending=False)
    )
    return grouped[columns].reset_index(drop=True)
