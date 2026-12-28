"""Life periods: named stretches of months ("Internship") and the money in each.

A period runs from a first to a last month, both included, and periods may
overlap. Money is counted as in analysis.wrapped. Averages are per month that
has statements, so a month not yet imported does not drag them down.
"""
import pandas as pd

from analysis.expenses import expense_rows
from analysis.income import month_flows

OTHER_MONTHS = "Other months"
COLUMNS = ["Income", "Spent", "Sent", "Kept"]


def clean_period(name, start, end):
    """A period ready to store, or ValueError saying what is wrong."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("A period needs a name.")
    start, end = pd.Period(start, freq="M"), pd.Period(end, freq="M")
    if end < start:
        raise ValueError("The last month is before the first month.")
    return {"name": name, "start": str(start), "end": str(end)}


def monthly_money(df, claimed_hashes=()):
    """One row per month with statements: Income, Spent, Sent and Kept."""
    data = df.dropna(subset=["Date"])
    if data.empty:
        return pd.DataFrame(columns=COLUMNS)
    flows = month_flows(data, claimed_hashes)
    rows = expense_rows(data, claimed_hashes)
    spent = rows.groupby("Period")["Spent"].sum() if not rows.empty else pd.Series(dtype=float)
    out = pd.DataFrame({
        "Income": flows["Income"],
        "Spent": spent.reindex(flows.index, fill_value=0.0).astype(float),
        "Sent": flows["Sent to others"],
    })
    out["Kept"] = out["Income"] - out["Spent"] - out["Sent"]
    return out


def _totals(name, money, start, end, length):
    """Sums and monthly averages of the rows of ``money``."""
    count = len(money)
    out = {"name": name, "start": start, "end": end, "months": length, "with_data": count}
    for column in COLUMNS:
        total = float(money[column].sum())
        out[column.lower()] = round(total, 2)
        out[f"{column.lower()}_month"] = round(total / count, 2) if count else 0.0
    return out


def compare(df, periods, claimed_hashes=(), year=None):
    """Money per period, in order of first month.

    With ``year``, periods are cut to that calendar year and those outside it
    are left out. When some months with statements fall in no period, they are
    added last as "Other months".
    """
    money = monthly_money(df, claimed_hashes)
    if year is not None:
        money = money[[month.year == year for month in money.index]]
    results, covered = [], set()
    for period in sorted(periods, key=lambda p: (p["start"], p["end"], p["name"])):
        start, end = pd.Period(period["start"], freq="M"), pd.Period(period["end"], freq="M")
        if year is not None:
            start = max(start, pd.Period(f"{year}-01", freq="M"))
            end = min(end, pd.Period(f"{year}-12", freq="M"))
            if end < start:
                continue
        inside = money[[start <= month <= end for month in money.index]]
        covered.update(inside.index)
        results.append(_totals(period["name"], inside, start, end, (end - start).n + 1))
    others = money[[month not in covered for month in money.index]]
    if results and len(others):
        results.append(_totals(OTHER_MONTHS, others, None, None, len(others)))
    return results
