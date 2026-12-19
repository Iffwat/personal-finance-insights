"""Day-to-day cost of living: fuel, toll, parking and other running costs.

Items are built on top of the transaction categories, so category fixes and
custom rules carry over. Toll and parking share categories, so parking is
told apart by the description. Refunds and reversals are netted off.
"""
import re

import pandas as pd

from analysis.merchants import merchant_key

PARKING_PATTERN = r"(?<![a-z])(?:parking|parkir)"
RENT_PATTERN = r"sewa rumah|rumah sewa|house rent|room rent|sewa bilik"

# (item, icon, categories that belong to it)
ITEMS = [
    ("Fuel", "⛽", ("Fuel",)),
    ("Toll", "🛣️", ("Toll & Parking", "Toll", "Toll Allocation")),
    ("Parking", "🅿️", ("Parking",)),
    ("Public transport & e-hailing", "🚆", ("Transport",)),
    ("Vehicle", "🚗", ("Vehicle Commitment",)),
    ("Home rent", "🏠", ("Rent", "Housing")),
    ("Utilities & bills", "💡", ("Utilities & Bills",)),
    ("Groceries", "🛒", ("Groceries", "Convenience Stores")),
    ("Food & dining", "🍽️", ("Food & Dining",)),
    ("Insurance", "🛡️", ("Insurance / Takaful", "Insurance Allocation")),
]
ITEM_NAMES = [name for name, _, _ in ITEMS]
ICONS = {name: icon for name, icon, _ in ITEMS}
# Always shown, even with nothing spent.
CORE_ITEMS = ("Fuel", "Toll", "Parking")

# Money moved to your own account and labelled for a cost.
ALLOCATIONS = ("Toll Allocation", "Insurance Allocation")
_TRANSFER = re.compile(r"\btfr\b|transfer", re.IGNORECASE)

COLUMNS = ["Date", "Period", "Item", "Description", "Cost", "OwnTransfer", "tx_hash"]


def cost_rows(df, claimed_hashes=()):
    """One row per cost-of-living transaction.

    ``Cost`` is positive for spending and negative for a refund. Expenses you
    claim back from an employer are left out. ``OwnTransfer`` marks money
    moved to your own account (e.g. a transfer labelled "toll").
    """
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    data = df.dropna(subset=["Date"]).copy()
    if "tx_hash" not in data.columns:
        data["tx_hash"] = None
    data = data[~data["tx_hash"].isin(set(claimed_hashes))]

    by_category = {cat: name for name, _, cats in ITEMS for cat in cats}
    data["Item"] = data["Category"].map(by_category)
    text = data["Description"].fillna("").astype(str)
    parking = text.str.contains(PARKING_PATTERN, case=False, regex=True)
    data.loc[parking & data["Category"].isin(("Toll & Parking", "Transport")), "Item"] = "Parking"
    rent = text.str.contains(RENT_PATTERN, case=False, regex=True)
    data.loc[rent & data["Item"].isna(), "Item"] = "Home rent"

    # A "Refund" row belongs to the item its merchant is normally paid under.
    returned = data["Type"] == "Refund"
    if returned.any():
        merchants = text.map(merchant_key)
        paid = (data["Amount"] < 0) & data["Item"].notna()
        item_of = dict(zip(merchants[paid], data.loc[paid, "Item"]))
        data.loc[returned, "Item"] = merchants[returned].map(item_of)

    allocation = data["Category"].isin(ALLOCATIONS)
    own = allocation | (data["Item"].eq("Toll") & text.str.contains(_TRANSFER))
    data["OwnTransfer"] = own

    # Spending, plus money coming back in the same category (a refund).
    spending = data["Type"].isin(("Expense", "External Transfer")) & (data["Amount"] < 0)
    refund = data["Type"].isin(("Expense", "Income", "Refund")) & (data["Amount"] > 0)
    moved = allocation & (data["Type"] == "Internal Transfer")
    data = data[data["Item"].notna() & (spending | refund | moved)].copy()

    data["Cost"] = -data["Amount"]
    data["Period"] = data["Date"].dt.to_period("M")
    return data[COLUMNS].sort_values("Date").reset_index(drop=True)


def monthly_table(rows, periods):
    """Net cost per month (rows) and item (columns); quiet months are zero."""
    periods = sorted(set(periods))
    if rows.empty:
        return pd.DataFrame(index=periods)
    table = rows.pivot_table(index="Period", columns="Item", values="Cost", aggfunc="sum")
    table = table.reindex(index=periods).fillna(0.0)
    return table[[name for name in ITEM_NAMES if name in table.columns]].round(2)


def item_summary(table, period):
    """For each item: cost in ``period`` and the average of the other months."""
    others = table.drop(index=period, errors="ignore")
    out = []
    for name in ITEM_NAMES:
        in_table = name in table.columns
        spent = float(table.at[period, name]) if in_table and period in table.index else 0.0
        average = float(others[name].mean()) if in_table and len(others) else None
        if name in CORE_ITEMS or spent or (average or 0) > 0:
            out.append({"Item": name, "Spent": round(spent, 2),
                        "Average": None if average is None else round(average, 2)})
    return out
