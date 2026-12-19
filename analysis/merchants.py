"""Merchant-name extraction and grouping helpers.

Bank descriptions wrap the merchant in channel boilerplate, reference numbers
and locations, e.g. ``SALE DEBIT SEOUL GARDEN * MELAKA, MY SALE DEBIT``.
``merchant_key`` reduces that to ``SEOUL GARDEN`` so rows can be grouped.
"""
import re

import pandas as pd

_CHANNEL_PREFIX = re.compile(
    r"^(?:"
    r"rev preauth mydebit|sale debit|payment via mydebit|pre-auth (?:debit|refund|mydebit)|"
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


# When a transaction's description runs over a page break, the PDF reader
# glues the page footer and the next page's header (bank address, the account
# holder's name and address, column titles) into the middle of it. The real
# description continues after the column titles. That block is cut out; on
# the last page there is no next header, so everything from the footer on is
# dropped.
_FOOTER_START = re.compile(
    r"(?:perhatian|perhation)\s*/\s*note|beginning balance|ending balance|total debit|"
    r"total credit|protected by pidm|please notify us of any change",
    re.IGNORECASE,
)
_HEADER_END = re.compile(
    r"entry\s+date\s+transaction\s+description\s+transaction\s+amount\s+statement\s+balance",
    re.IGNORECASE,
)


def clean_description(description):
    """Remove page footer/header text a PDF reader inserted into a description."""
    text = str(description or "")
    out = text
    while (start := _FOOTER_START.search(out)) is not None:
        end = _HEADER_END.search(out, start.end())
        if end is None:
            out = out[:start.start()]
            break
        out = out[:start.start()] + " " + out[end.end():]
    out = re.sub(r"\s+", " ", out).strip()
    return out if out else text.strip()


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


# ── Category suggestions (local, no external service) ────────────────────────
# Categories that describe money movements rather than what was bought; a
# merchant should not be suggested into these.
_NOT_SUGGESTED = {
    "Other", "Person-to-Person Transfer", "Other Internal Transfer",
    "Savings / Tabung", "Tabung Withdrawal", "Toll Allocation",
    "Insurance Allocation", "Entertainment Allocation", "Salary / Income",
    "Expense Reimbursement",
}
_GENERIC_WORDS = {"the", "sdn", "bhd", "kedai", "restoran", "pasar", "pusat", "shop", "store"}


def brand_word(merchant):
    """The merchant's leading word ("KK SUPER MART - CGC" -> "kk"), or ''.

    Bank descriptions put the brand first and the branch or place after it,
    so only the leading word is compared; place names would otherwise make
    "SUBWAY TAPAH" look like "SHELL TAPAH".
    """
    for word in re.findall(r"[a-z0-9]+", str(merchant).lower()):
        if len(word) >= 2 and not word.isdigit() and word not in _GENERIC_WORDS:
            return word
    return ""


def suggest_categories(df, merchants):
    """Suggest a category for uncategorised merchants from your own history.

    A merchant gets a suggestion when a merchant you have already
    categorised (by rules, your own rules or manual edits) has the same
    brand word and that brand always had one category. Returns
    {merchant: (category, matched merchant)}. Runs locally on your data.
    """
    if df is None or df.empty or not len(merchants):
        return {}
    known = df[~df["Category"].isin(_NOT_SUGGESTED) & (df["Amount"] < 0)]
    if known.empty:
        return {}
    known = known.assign(Merchant=known["Description"].map(merchant_key))
    known = known.assign(Brand=known["Merchant"].map(brand_word))
    known = known[known["Brand"] != ""]
    by_brand = known.groupby("Brand").agg(
        categories=("Category", lambda s: sorted(set(s))),
        example=("Merchant", "first"),
    )
    suggestions = {}
    for merchant in merchants:
        brand = brand_word(merchant)
        if brand in by_brand.index:
            categories = by_brand.loc[brand, "categories"]
            if len(categories) == 1:
                suggestions[merchant] = (categories[0], by_brand.loc[brand, "example"])
    return suggestions
