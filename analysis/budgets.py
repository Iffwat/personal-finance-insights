"""Budget comparisons: period totals and month-end projections."""
import calendar

import pandas as pd

STATUS_OVER = "Over budget"
STATUS_AT_RISK = "On pace to exceed"
STATUS_OK = "On track"
STATUS_NO_TARGET = "No target"

COMPLETE_MONTH_SLACK_DAYS = 2

STATUS_COLUMNS = ["Category", "Target", "Spent", "Projected", "% Used", "Status"]


def months_in_period(df):
    """Number of distinct statement months in ``df`` (at least 1)."""
    if df is None or df.empty:
        return 1
    if {"year", "month"}.issubset(df.columns):
        count = df[["year", "month"]].dropna().drop_duplicates().shape[0]
    else:
        count = df["Date"].dropna().dt.to_period("M").nunique()
    return max(int(count), 1)


def period_comparison(expense_df, budgets, n_months):
    """Compare spending over a period with monthly targets scaled to it.

    ``expense_df`` has positive Amounts. Returns Category, Target (monthly
    target x n_months), Actual, Monthly Average, % Used.
    """
    actuals = expense_df.groupby("Category")["Amount"].sum() if not expense_df.empty else pd.Series(dtype=float)
    categories = sorted(set(actuals.index) | {c for c, v in budgets.items() if v > 0})
    rows = []
    for cat in categories:
        target = float(budgets.get(cat, 0.0)) * n_months
        actual = float(actuals.get(cat, 0.0))
        rows.append({
            "Category": cat,
            "Target": round(target, 2),
            "Actual": round(actual, 2),
            "Monthly Average": round(actual / n_months, 2),
            "% Used": round(actual / target * 100, 1) if target > 0 else None,
        })
    return pd.DataFrame(rows, columns=["Category", "Target", "Actual", "Monthly Average", "% Used"])


def month_status(expense_df, budgets, year, month, as_of=None):
    """Spending vs target for one month, projected to month end.

    ``as_of`` is the last date covered by the data (defaults to the latest
    expense date in that month). The projection scales month-to-date spend by
    the fraction of the month that has elapsed; data ending within
    ``COMPLETE_MONTH_SLACK_DAYS`` of month end counts as a complete month.
    """
    days_in_month = calendar.monthrange(int(year), int(month))[1]
    month_rows = expense_df[
        (expense_df["Date"].dt.year == int(year)) & (expense_df["Date"].dt.month == int(month))
    ]
    if as_of is None:
        as_of = month_rows["Date"].max() if not month_rows.empty else None
    elapsed_days = as_of.day if as_of is not None and not pd.isna(as_of) else days_in_month
    if days_in_month - elapsed_days <= COMPLETE_MONTH_SLACK_DAYS:
        # A statement whose last transaction is within a couple of days of
        # month end covers the whole month: do not extrapolate one-off bills.
        elapsed_days = days_in_month
    fraction = max(min(elapsed_days / days_in_month, 1.0), 1 / days_in_month)

    result = _status(month_rows, budgets, fraction)
    result.attrs["as_of"] = as_of
    return result


def cycle_status(expense_df, budgets, start, end, as_of):
    """Spending vs target for one salary cycle, projected to its last day."""
    rows = expense_df[(expense_df["Date"] >= start) & (expense_df["Date"] < end + pd.Timedelta(days=1))]
    result = _status(rows, budgets, elapsed_fraction(start, end, as_of))
    result.attrs["as_of"] = as_of
    return result


def elapsed_fraction(start, end, as_of):
    """Share of the period from ``start`` to ``end`` that the data covers."""
    days = (end - start).days + 1
    elapsed = (as_of.normalize() - start).days + 1
    if days - elapsed <= COMPLETE_MONTH_SLACK_DAYS:
        elapsed = days
    return max(min(elapsed / days, 1.0), 1 / days)


def _status(period_rows, budgets, fraction):
    spent = period_rows.groupby("Category")["Amount"].sum() if not period_rows.empty else pd.Series(dtype=float)
    categories = sorted(set(spent.index) | {c for c, v in budgets.items() if v > 0})
    rows = []
    for cat in categories:
        target = float(budgets.get(cat, 0.0))
        so_far = float(spent.get(cat, 0.0))
        projected = so_far / fraction
        if target <= 0:
            status = STATUS_NO_TARGET
        elif so_far > target:
            status = STATUS_OVER
        elif projected > target:
            status = STATUS_AT_RISK
        else:
            status = STATUS_OK
        rows.append({
            "Category": cat,
            "Target": round(target, 2),
            "Spent": round(so_far, 2),
            "Projected": round(projected, 2),
            "% Used": round(so_far / target * 100, 1) if target > 0 else None,
            "Status": status,
        })
    result = pd.DataFrame(rows, columns=STATUS_COLUMNS)
    result.attrs["fraction_elapsed"] = fraction
    return result
