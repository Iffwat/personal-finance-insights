"""Detect recurring payments (subscriptions, bills, instalments).

A merchant counts as recurring when money goes out to it in at least
``min_months`` different months, at a regular interval, for a similar amount.
"""
import pandas as pd

from analysis.merchants import merchant_key

CADENCES = [
    # (label, min days, max days, payments per month)
    ("Weekly", 5, 9, 52 / 12),
    ("Fortnightly", 12, 17, 26 / 12),
    ("Monthly", 25, 35, 1.0),
    ("Quarterly", 80, 100, 1 / 3),
    ("Yearly", 340, 390, 1 / 12),
]
# Calendar-based cadences step by months so "next expected" keeps the same
# day of the month; the others step by the observed gap in days.
CALENDAR_STEP = {"Monthly": 1, "Quarterly": 3, "Yearly": 12}
EXCLUDED_TYPES = {"Internal Transfer"}

COLUMNS = [
    "Merchant", "Category", "Cadence", "Typical Amount", "Last Amount",
    "Price Change %", "Fixed Price", "Payments", "First Date", "Last Date",
    "Next Expected", "Monthly Cost",
]


def _cadence(median_days):
    for label, low, high, per_month in CADENCES:
        if low <= median_days <= high:
            return label, per_month
    return None, None


def detect_recurring(df, min_months=3, max_amount_variation=0.25, exclude=()):
    """Return one row per recurring merchant, most expensive per month first.

    Price changes are only meaningful when ``Fixed Price`` is True.
    ``max_amount_variation`` is the largest allowed median absolute deviation
    of the amount, relative to the median amount (0.25 = 25%). Merchants in
    ``exclude`` (ones you removed as coincidences) are left out.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=COLUMNS)

    out = df[(df["Amount"] < 0) & ~df["Type"].isin(EXCLUDED_TYPES)].copy()
    out = out.dropna(subset=["Date"])
    if out.empty:
        return pd.DataFrame(columns=COLUMNS)
    out["Merchant"] = out["Description"].map(merchant_key)
    out["Spent"] = -out["Amount"]

    results = []
    for merchant, group in out.groupby("Merchant"):
        if not merchant or merchant in exclude:
            continue
        group = group.sort_values("Date")
        months = group["Date"].dt.to_period("M").nunique()
        if months < min_months or len(group) < min_months:
            continue

        gaps = group["Date"].diff().dt.days.dropna()
        gaps = gaps[gaps > 0]
        if gaps.empty:
            continue
        cadence, per_month = _cadence(float(gaps.median()))
        if cadence is None:
            continue

        amounts = group["Spent"]
        typical = float(amounts.median())
        if typical <= 0:
            continue
        variation = float((amounts - typical).abs().median()) / typical
        if variation > max_amount_variation:
            continue

        last_amount = float(amounts.iloc[-1])
        # A fixed price (every earlier payment identical, like a subscription)
        # makes a change in the latest amount meaningful; for fuel or food the
        # amount varies naturally.
        earlier = amounts.iloc[:-1].round(2)
        fixed_price = bool(len(earlier) >= 2 and earlier.nunique() == 1)
        last_date = group["Date"].iloc[-1]
        if cadence in CALENDAR_STEP:
            next_date = last_date + pd.DateOffset(months=CALENDAR_STEP[cadence])
        else:
            next_date = last_date + pd.Timedelta(days=round(float(gaps.median())))
        results.append({
            "Merchant": merchant,
            "Category": group["Category"].mode().iloc[0],
            "Cadence": cadence,
            "Typical Amount": round(typical, 2),
            "Last Amount": round(last_amount, 2),
            "Price Change %": round((last_amount - typical) / typical * 100, 1),
            "Fixed Price": fixed_price,
            "Payments": int(len(group)),
            "First Date": group["Date"].iloc[0],
            "Last Date": last_date,
            "Next Expected": next_date,
            "Monthly Cost": round(typical * per_month, 2),
        })

    if not results:
        return pd.DataFrame(columns=COLUMNS)
    return (
        pd.DataFrame(results, columns=COLUMNS)
        .sort_values("Monthly Cost", ascending=False)
        .reset_index(drop=True)
    )
