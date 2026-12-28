"""Year in review: the highlights shown on the Year Wrapped page.

Counts money the same way as the Expenses and Income pages: own-account moves,
investments and work claims are not spending, refunds are netted off and only
rows of Type "Income" are earnings.
"""
import pandas as pd

from analysis.expenses import expense_rows
from analysis.income import is_complete, month_flows

TOP = 5
# Not a place you "go to": left out of the merchant and purchase highlights,
# which would otherwise show people's names or cash machines.
NOT_A_SPOT = {"Person-to-Person Transfer", "Cash Withdrawal", "Refund"}
# Not informative as "your top category".
NOT_RANKED = {"Other", "Person-to-Person Transfer", "Refund"}

PERSONAS = {
    "Food & Dining": ("The Foodie", "Good food was your favourite line item."),
    "Groceries": ("The Home Chef", "Your kitchen did the heavy lifting this year."),
    "Shopping": ("The Treat Hunter", "You know a good find when you see one."),
    "Fuel": ("The Road Warrior", "You spent the year on the move."),
    "Toll & Parking": ("The Road Warrior", "You spent the year on the move."),
    "Transport": ("The Road Warrior", "You spent the year on the move."),
    "Vehicle Commitment": ("The Road Warrior", "You spent the year on the move."),
    "Family Support": ("The Provider", "Your money looked after your people."),
}


def review_years(df):
    """Calendar years with data, newest first."""
    return sorted({int(y) for y in df["Date"].dropna().dt.year}, reverse=True)


def persona(kept_rate, top_category):
    """A light-hearted money personality as (name, reason)."""
    if kept_rate is not None and kept_rate < 0:
        return "The Big Liver", "You said yes to this year, and then some."
    if kept_rate is not None and kept_rate >= 30:
        return "The Squirrel", f"You kept {kept_rate:.0f}% of what came in. Winter is covered."
    if top_category in PERSONAS:
        return PERSONAS[top_category]
    if kept_rate is not None and kept_rate >= 10:
        return "The Steady Hand", "No drama: you earned, you spent, you kept some."
    return "The Explorer", "Your spending went in every direction."


def _covered_days(data, year):
    """Every day of the months that have statements, within the data's range."""
    first, last = data["Date"].min(), data["Date"].max()
    days = []
    for period in sorted(data.loc[data["Date"].dt.year == year, "Date"].dt.to_period("M").unique()):
        start = max(period.start_time, first.normalize())
        end = min(period.end_time.normalize(), last.normalize())
        days.extend(pd.date_range(start, end))
    return days


def year_review(df, year, claimed_hashes=()):
    """Highlights of one calendar year, or None when it has no data."""
    data = df.dropna(subset=["Date"])
    in_year = data[data["Date"].dt.year == year]
    if in_year.empty:
        return None

    days = _covered_days(data, year)
    flows = month_flows(data, claimed_hashes)
    flows = flows[flows.index.year == year]
    income = float(flows["Income"].sum())
    sent = float(flows["Sent to others"].sum())

    rows = expense_rows(data, claimed_hashes)
    rows = rows[rows["Date"].dt.year == year] if not rows.empty else rows
    spent = float(rows["Spent"].sum()) if not rows.empty else 0.0
    paid = rows[rows["Spent"] > 0] if not rows.empty else rows
    # Choices rather than standing bills: used for habits and highlights.
    chosen = paid[paid["Group"] != "Commitments"] if not paid.empty else paid
    spots = chosen[~chosen["Category"].isin(NOT_A_SPOT)] if not chosen.empty else chosen

    kept = income - spent - sent
    review = {
        "year": int(year),
        "first": in_year["Date"].min(),
        "last": in_year["Date"].max(),
        "months": len(flows),
        "days": len(days),
        "income": round(income, 2),
        "spent": round(spent, 2),
        "payments": len(paid),
        "sent": round(sent, 2),
        "kept": round(kept, 2),
        "kept_rate": kept / income * 100 if income > 0 else None,
        "tabung": round(float(flows["Saved"].sum()), 2),
        "invested": round(float(flows["Invested"].sum()), 2),
        "family": 0.0,
        "categories": [],
        "merchants": [],
        "regular": None,
        "biggest": None,
        "month_spend": [],
        "top_month": None,
        "calm_month": None,
        "weekday": None,
        "quiet_days": None,
    }

    if not rows.empty:
        by_category = rows.groupby("Category")["Spent"].sum()
        review["family"] = round(max(float(by_category.get("Family Support", 0.0)), 0.0), 2)
        ranked = by_category[~by_category.index.isin(NOT_RANKED) & (by_category > 0)]
        review["categories"] = [(name, round(float(total), 2))
                                for name, total in ranked.nlargest(TOP).items()]

        # Places, not standing bills. Refunds count against their merchant.
        places = rows[(rows["Group"] != "Commitments") & ~rows["Category"].isin(NOT_A_SPOT)]
        merchants = places.groupby("Merchant")["Spent"].sum()
        merchants = merchants[merchants > 0].nlargest(TOP)
        review["merchants"] = [(name, round(float(total), 2)) for name, total in merchants.items()]

        by_month = rows.groupby("Period")["Spent"].sum().reindex(flows.index, fill_value=0.0)
        review["month_spend"] = [(period, round(float(total), 2)) for period, total in by_month.items()]
        if len(by_month) > 1 and by_month.max() > 0:
            review["top_month"] = by_month.idxmax()
            complete = by_month[[is_complete(p, data["Date"].max())
                                 and p.start_time >= data["Date"].min().to_period("M").start_time
                                 for p in by_month.index]]
            if len(complete) > 1 and complete.idxmin() != review["top_month"]:
                review["calm_month"] = complete.idxmin()

    if not spots.empty:
        visits = spots.groupby("Merchant")["Spent"].agg(["size", "sum"])
        visits = visits.sort_values(["size", "sum"], ascending=False)
        if visits["size"].iloc[0] >= 3:
            review["regular"] = (visits.index[0], int(visits["size"].iloc[0]),
                                 round(float(visits["sum"].iloc[0]), 2))
        top = spots.loc[spots["Spent"].idxmax()]
        review["biggest"] = (top["Merchant"], round(float(top["Spent"]), 2), top["Date"])

    if not chosen.empty:
        review["weekday"] = chosen.groupby(chosen["Date"].dt.day_name())["Spent"].sum().idxmax()
        busy = set(chosen["Date"].dt.normalize())
        review["quiet_days"] = sum(day not in busy for day in days)

    top_category = review["categories"][0][0] if review["categories"] else None
    review["persona"] = persona(review["kept_rate"], top_category)
    return review
