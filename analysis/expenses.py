"""Expense analysis: what was spent, what changed and where there is room to cut.

Spending means rows of Type "Expense", net of refunds. Money sent to other
people can be included on request. Own-account moves, investments and expenses
claimed back from an employer are never counted. Groups (commitments, other
essentials, lifestyle) match the Income page.

The observations are common budgeting rules of thumb, not licensed advice.
"""
import pandas as pd

from analysis.income import COMMITMENTS, ESSENTIALS, is_complete
from analysis.merchants import merchant_key

SENT = "Sent to others"
GROUPS = ["Commitments", "Other essentials", "Lifestyle", SENT]
SMALL_PURCHASE = 20.0
AVERAGE_MONTHS = 6
COLUMNS = ["Date", "Period", "Category", "Group", "Merchant", "Description", "Spent"]


def group_of(category):
    if category in COMMITMENTS:
        return "Commitments"
    return "Other essentials" if category in ESSENTIALS else "Lifestyle"


def expense_rows(df, claimed_hashes=(), include_sent=False):
    """One row per payment; ``Spent`` is negative for a refund.

    A refund goes to the category its merchant is normally paid under, or
    stays under "Refund" when that merchant was never paid.
    """
    data = df.dropna(subset=["Date"])
    if "tx_hash" in data.columns:
        data = data[~data["tx_hash"].isin(set(claimed_hashes))]
    spent = (data["Type"] == "Expense") & (data["Amount"] < 0)
    sent = (data["Type"] == "External Transfer") & (data["Amount"] < 0) & include_sent
    refund = data["Type"] == "Refund"
    data = data[spent | sent | refund].copy()
    if data.empty:
        return pd.DataFrame(columns=COLUMNS)
    data["Merchant"] = data["Description"].map(merchant_key)
    paid = data[data["Type"] == "Expense"]
    category_of = dict(zip(paid["Merchant"], paid["Category"]))
    refund = data["Type"] == "Refund"
    data.loc[refund, "Category"] = data.loc[refund, "Merchant"].map(category_of).fillna("Refund")
    data["Group"] = data["Category"].map(group_of)
    data.loc[data["Type"] == "External Transfer", "Group"] = SENT
    data["Spent"] = -data["Amount"]
    data["Period"] = data["Date"].dt.to_period("M")
    return data[COLUMNS].sort_values("Date").reset_index(drop=True)


def compare_periods(periods, period, last_day):
    """The months to compare with and the day to cut them at.

    Returns (up to six complete months other than ``period``, day). The day is
    None unless the statements stop part-way through ``period``, so that a
    half month is compared with the same days of earlier months.
    """
    day = None if is_complete(period, last_day) else last_day.day
    others = [p for p in sorted(periods) if p < period and is_complete(p, last_day)]
    return others[-AVERAGE_MONTHS:], day


def category_changes(rows, period, others, day=None):
    """Per category: spent in ``period``, usual amount and the difference."""
    columns = ["Category", "Spent", "Usual", "Change"]
    if day is not None:
        rows = rows[rows["Date"].dt.day <= day]
    now = rows[rows["Period"] == period].groupby("Category")["Spent"].sum()
    if others:
        before = rows[rows["Period"].isin(others)].groupby("Category")["Spent"].sum() / len(others)
    else:
        before = pd.Series(dtype=float)
    out = pd.DataFrame({"Spent": now, "Usual": before}).fillna(0.0).round(2)
    if out.empty:
        return pd.DataFrame(columns=columns)
    out["Change"] = (out["Spent"] - out["Usual"]).round(2) if others else 0.0
    out = out.rename_axis("Category").reset_index()
    return out.sort_values("Spent", ascending=False)[columns].reset_index(drop=True)


def top_merchants(rows, limit=10):
    columns = ["Merchant", "Category", "Payments", "Total"]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    out = rows.groupby("Merchant").agg(
        Category=("Category", "first"), Payments=("Spent", "size"), Total=("Spent", "sum"),
    ).reset_index()
    out["Total"] = out["Total"].round(2)
    return out[out["Total"] > 0].nlargest(limit, "Total")[columns].reset_index(drop=True)


def small_purchases(rows, limit=SMALL_PURCHASE):
    """(count, total) of lifestyle payments of ``limit`` or less."""
    small = rows[(rows["Group"] == "Lifestyle") & (rows["Spent"] > 0) & (rows["Spent"] <= limit)]
    return len(small), round(float(small["Spent"].sum()), 2)


def observations(rows, period, changes, has_history, income=None):
    """Adviser-style notes about one month, as (level, title, text).

    ``level`` is "warning" or "info". ``income`` is the average monthly income.
    """
    month = rows[rows["Period"] == period]
    total = float(month["Spent"].sum())
    notes = []
    if total <= 0:
        return notes

    if has_history:
        rising = changes[(changes["Change"] >= 50) & (changes["Spent"] >= changes["Usual"] * 1.25)]
        if not rising.empty:
            top = rising.nlargest(1, "Change").iloc[0]
            notes.append(("warning", f"{top['Category']} is up RM {top['Change']:,.0f}",
                          "Check whether this was a one-off. If not, give the category a budget."))

    lifestyle = float(month.loc[month["Group"] == "Lifestyle", "Spent"].sum())
    if income and lifestyle > income * 0.3:
        notes.append(("warning", f"Lifestyle takes {lifestyle / income * 100:.0f}% of your income",
                      f"A common guide is 30%, which is about RM {income * 0.3:,.0f} a month for you."))

    count, small = small_purchases(month)
    if count >= 10 and small >= 100:
        notes.append(("info", f"{count} small purchases added up to RM {small:,.0f}",
                      f"Payments of RM {SMALL_PURCHASE:,.0f} or less. At this pace that is "
                      f"RM {small * 12:,.0f} a year. A weekly cash limit works well here."))

    unsorted = float(month.loc[month["Category"] == "Other", "Spent"].sum())
    if unsorted > total * 0.1:
        notes.append(("info", f"{unsorted / total * 100:.0f}% of spending has no category",
                      "Sort it on Review & Edit so these figures are accurate."))

    weekend = float(month.loc[month["Date"].dt.dayofweek >= 5, "Spent"].sum())
    if weekend > total * 0.45:
        notes.append(("info", f"{weekend / total * 100:.0f}% is spent at weekends",
                      "Decide a weekend amount on Friday and stick to it."))
    return notes


def cut_savings(changes, categories, percent):
    """Monthly amount saved by cutting ``categories`` by ``percent``."""
    picked = changes[changes["Category"].isin(categories)]
    # Use the usual month where there is one, so a one-off does not inflate it.
    base = picked["Usual"].where(picked["Usual"] > 0, picked["Spent"])
    return round(float(base.clip(lower=0).sum()) * percent / 100, 2)
