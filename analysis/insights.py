"""Anomaly detection, month-end forecast, cash runway and savings goals."""
import calendar

import pandas as pd

from analysis.budgets import elapsed_fraction
from analysis.merchants import merchant_key

SPENDING_TYPES = ("Expense",)
OUTFLOW_TYPES = ("Expense", "External Transfer", "Investment")
INFLOW_TYPES = ("Income", "Reimbursement", "External Transfer")
# "Other" mixes unrelated merchants, so its median says nothing about what
# is unusual for it.
NO_BASELINE_CATEGORIES = ("Other",)


def _expenses(df):
    out = df[df["Type"].isin(SPENDING_TYPES) & (df["Amount"] < 0)].dropna(subset=["Date"]).copy()
    out["Spent"] = -out["Amount"]
    return out


# ── Anomalies ────────────────────────────────────────────────────────────────
def unusual_transactions(df, min_history=5, factor=3.0, min_amount=50.0):
    """Expenses far above what you usually spend in their category.

    A transaction is flagged when it is at least ``factor`` times the
    category's median, at least ``min_amount``, and the category has
    ``min_history`` or more transactions to compare with.
    """
    columns = ["Date", "Description", "Category", "Amount", "Usual", "Times Usual"]
    exp = _expenses(df)
    exp = exp[~exp["Category"].isin(NO_BASELINE_CATEGORIES)]
    if exp.empty:
        return pd.DataFrame(columns=columns)
    stats = exp.groupby("Category")["Spent"].agg(["median", "size"])
    exp = exp.join(stats, on="Category")
    flagged = exp[
        (exp["size"] >= min_history)
        & (exp["Spent"] >= min_amount)
        & (exp["Spent"] >= factor * exp["median"])
    ].copy()
    flagged["Usual"] = flagged["median"].round(2)
    flagged["Times Usual"] = (flagged["Spent"] / flagged["median"]).round(1)
    flagged["Amount"] = flagged["Spent"].round(2)
    return flagged.sort_values("Date", ascending=False)[columns].reset_index(drop=True)


def category_spikes(df, min_months=3, factor=1.5, min_increase=50.0):
    """Categories whose spending in the latest month is well above average.

    Compares the latest month in the data with the average of the previous
    months (at least ``min_months`` of them).
    """
    columns = ["Category", "Month", "Spent", "Usual", "Increase", "Times Usual"]
    exp = _expenses(df)
    if exp.empty:
        return pd.DataFrame(columns=columns)
    exp["Month"] = exp["Date"].dt.to_period("M")
    months = sorted(exp["Month"].unique())
    if len(months) < min_months + 1:
        return pd.DataFrame(columns=columns)
    latest, previous = months[-1], months[:-1]
    monthly = exp.groupby(["Category", "Month"])["Spent"].sum().unstack(fill_value=0.0)
    rows = []
    for category, series in monthly.iterrows():
        usual = float(series.reindex(previous, fill_value=0.0).mean())
        spent = float(series.get(latest, 0.0))
        if spent - usual >= min_increase and spent >= factor * max(usual, 1.0):
            rows.append({
                "Category": category, "Month": str(latest), "Spent": round(spent, 2),
                "Usual": round(usual, 2), "Increase": round(spent - usual, 2),
                "Times Usual": round(spent / usual, 1) if usual > 0 else None,
            })
    result = pd.DataFrame(rows, columns=columns)
    return result.sort_values("Increase", ascending=False).reset_index(drop=True)


def new_merchants(df, min_amount=100.0):
    """Large payments in the latest month to merchants never paid before."""
    columns = ["Date", "Merchant", "Category", "Amount"]
    exp = _expenses(df)
    if exp.empty:
        return pd.DataFrame(columns=columns)
    exp["Merchant"] = exp["Description"].map(merchant_key)
    exp["Month"] = exp["Date"].dt.to_period("M")
    latest = exp["Month"].max()
    seen_before = set(exp.loc[exp["Month"] < latest, "Merchant"])
    if not seen_before:
        return pd.DataFrame(columns=columns)
    fresh = exp[(exp["Month"] == latest) & ~exp["Merchant"].isin(seen_before) & (exp["Spent"] >= min_amount)]
    fresh = fresh.assign(Amount=fresh["Spent"].round(2))
    return fresh.sort_values("Spent", ascending=False)[columns].reset_index(drop=True)


# ── Forecast and runway ──────────────────────────────────────────────────────
def month_forecast(df, year=None, month=None, as_of=None, complete_slack_days=2):
    """Month-to-date totals and a projection to month end.

    Uses the same definitions as the dashboard's overall surplus: money in is
    income, reimbursements and transfers received; money out is spending,
    transfers sent and investments. Own-account movements are excluded.
    Money out is projected at the month's pace so far. Money in is not
    extrapolated (salary arrives once): if none has arrived yet, the average
    of earlier months is used.
    """
    data = df.dropna(subset=["Date"])
    if data.empty:
        return None
    if year is None or month is None:
        latest = data["Date"].max()
        year, month = latest.year, latest.month
    in_month = data[(data["Date"].dt.year == year) & (data["Date"].dt.month == month)]
    days = calendar.monthrange(year, month)[1]
    if as_of is None:
        as_of = in_month["Date"].max() if not in_month.empty else pd.Timestamp(year, month, 1)
    elapsed = as_of.day
    if days - elapsed <= complete_slack_days:
        elapsed = days
    fraction = max(elapsed / days, 1 / days)

    earlier = data[data["Date"] < pd.Timestamp(year, month, 1)]
    months_before = earlier["Date"].dt.to_period("M").nunique()
    return {"year": year, "month": month, "as_of": as_of, "fraction": fraction,
            **_totals(in_month, earlier, months_before, fraction)}


def cycle_forecast(df, cycles):
    """``month_forecast`` for the latest of the salary ``cycles``."""
    data = df.dropna(subset=["Date"])
    if data.empty or not cycles:
        return None
    current = cycles[-1]
    as_of = data["Date"].max()
    in_cycle = data[data["Date"] >= current["start"]]
    earlier = data[data["Date"] < current["start"]]
    before = sum(bool(((earlier["Date"] >= c["start"]) & (earlier["Date"] < c["end"] + pd.Timedelta(days=1))).any())
                 for c in cycles[:-1])
    fraction = elapsed_fraction(current["start"], current["end"], as_of)
    return {**current, "as_of": as_of, "fraction": fraction, **_totals(in_cycle, earlier, before, fraction)}


def _totals(period, earlier, periods_before, fraction):
    def money_out(frame):
        out = -frame.loc[frame["Type"].isin(OUTFLOW_TYPES) & (frame["Amount"] < 0), "Amount"].sum()
        back = (frame["Type"] == "Refund") | ((frame["Type"] == "Investment") & (frame["Amount"] > 0))
        return out - frame.loc[back, "Amount"].sum()

    def money_in(frame):
        # Income or a reimbursement paid back out reduces money in.
        counted = (frame["Amount"] > 0) | frame["Type"].isin(("Income", "Reimbursement"))
        return frame.loc[frame["Type"].isin(INFLOW_TYPES) & counted, "Amount"].sum()

    spent = money_out(period)
    income = money_in(period)
    avg_income = money_in(earlier) / periods_before if periods_before else 0.0
    expected_income = income if income > 0 else avg_income

    projected_spend = spent / fraction
    return {
        "spent": round(float(spent), 2),
        "income": round(float(income), 2),
        "projected_spend": round(float(projected_spend), 2),
        "expected_income": round(float(expected_income), 2),
        "projected_net": round(float(expected_income - projected_spend), 2),
    }


def monthly_net(df):
    """Income minus money going out, per complete calendar month."""
    data = df.dropna(subset=["Date"])
    if data.empty:
        return pd.Series(dtype=float)
    data = data.assign(Month=data["Date"].dt.to_period("M"))
    moving = data[data["Type"].isin(set(INFLOW_TYPES) | set(OUTFLOW_TYPES) | {"Refund"})]
    return moving.groupby("Month")["Amount"].sum().astype(float)


def cash_runway(df, balance, months=3):
    """How many months ``balance`` lasts at the recent average net burn.

    Uses the last ``months`` months before the latest (possibly partial)
    month. Returns a dict; ``months_left`` is None when you are not burning
    cash (income covers spending).
    """
    net = monthly_net(df)
    if len(net) > 1:
        net = net.iloc[:-1]  # drop the latest month, which may be incomplete
    recent = net.tail(months)
    if recent.empty or balance is None:
        return {"avg_net": None, "months_left": None, "months_used": 0}
    avg_net = float(recent.mean())
    months_left = (float(balance) / -avg_net) if avg_net < 0 and balance > 0 else None
    return {"avg_net": round(avg_net, 2), "months_left": None if months_left is None else round(months_left, 1),
            "months_used": int(len(recent))}


def latest_balance(df):
    """Most recent running balance from the statements, or None."""
    if "Balance" not in df.columns:
        return None
    rows = df.dropna(subset=["Balance", "Date"])
    if rows.empty:
        return None
    return float(rows.sort_values("Date")["Balance"].iloc[-1])


# ── Savings goals ────────────────────────────────────────────────────────────
TABUNG_IN = "Savings / Tabung"
TABUNG_OUT = "Tabung Withdrawal"


def tabung_balance(df):
    """Net amount moved into Future/Tabung (deposits minus withdrawals)."""
    deposits = -df.loc[(df["Category"] == TABUNG_IN) & (df["Amount"] < 0), "Amount"].sum()
    withdrawals = df.loc[(df["Category"] == TABUNG_OUT) & (df["Amount"] > 0), "Amount"].sum()
    return float(deposits - withdrawals)


def tabung_monthly_rate(df, months=3):
    """Average net Tabung saving per month over recent complete months."""
    data = df[df["Category"].isin([TABUNG_IN, TABUNG_OUT])].dropna(subset=["Date"])
    if data.empty:
        return 0.0
    per_month = (-data.groupby(data["Date"].dt.to_period("M"))["Amount"].sum())
    all_months = df.dropna(subset=["Date"])["Date"].dt.to_period("M")
    index = pd.period_range(all_months.min(), all_months.max(), freq="M")
    per_month = per_month.reindex(index, fill_value=0.0)
    if len(per_month) > 1:
        per_month = per_month.iloc[:-1]
    return float(per_month.tail(months).mean())


def goal_progress(goal, df, today=None):
    """Progress, required monthly saving and status for one goal row."""
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    if goal["source"] == "tabung":
        saved = tabung_balance(df)
        rate = tabung_monthly_rate(df)
    else:
        saved = float(goal["manual_amount"] or 0)
        rate = None
    target = float(goal["target_amount"])
    remaining = max(target - saved, 0.0)
    result = {
        "saved": round(saved, 2), "target": round(target, 2), "remaining": round(remaining, 2),
        "percent": round(min(saved / target, 1.0) * 100, 1) if target > 0 else 0.0,
        "monthly_needed": None, "monthly_rate": None if rate is None else round(rate, 2),
        "months_left": None, "status": "Reached" if remaining <= 0 else "In progress",
    }
    target_date = pd.to_datetime(goal.get("target_date"), errors="coerce")
    if remaining > 0 and not pd.isna(target_date):
        months_left = (target_date.year - today.year) * 12 + (target_date.month - today.month)
        result["months_left"] = months_left
        if months_left <= 0:
            result["status"] = "Past target date"
        else:
            needed = remaining / months_left
            result["monthly_needed"] = round(needed, 2)
            if rate is not None:
                result["status"] = "On track" if rate >= needed else "Behind"
    return result
