"""Income analysis: where money comes from, how steady it is and what to do with it.

"Income" means rows of Type "Income". Reimbursements, refunds, transfers from
other people and own-account moves are not earnings, so they are left out of
every income figure and only listed for reference. Statements show take-home
pay, so gross salary, EPF and PCB are not visible here.

The health checks are common budgeting rules of thumb, not licensed advice.
"""
import calendar
import re

import pandas as pd

from analysis.merchants import merchant_key

# (source, keywords); the first match wins, anything else is "Other income".
SOURCES = [
    ("Bonus & incentive", r"bonus|incentive|insentif"),
    ("Allowance", r"allowance|elaun"),
    ("Dividends & profit", r"dividen|dividend|hibah|interest|faedah|profit"),
    ("Salary", r"salary|gaji|payroll|emolumen"),
]
OTHER_SOURCE = "Other income"
SOURCE_NAMES = ["Salary", "Allowance", "Bonus & incentive", "Dividends & profit", OTHER_SOURCE]

# Bills you are committed to each month, whether or not it was a good month.
COMMITMENTS = {
    "Vehicle Commitment", "Rent", "Housing", "Utilities & Bills", "Insurance / Takaful",
    "Subscriptions & Digital Services", "Family Support", "Loan Repayment",
}
# Commitments plus the day-to-day things you cannot stop buying.
ESSENTIALS = COMMITMENTS | {"Groceries", "Fuel", "Toll & Parking", "Toll", "Parking",
                            "Transport", "Health"}

GOOD, WATCH, ACT = "good", "watch", "act"
AVERAGE_MONTHS = 6
FLOW_COLUMNS = ["Income", "Commitments", "Other essentials", "Lifestyle", "Sent to others",
                "Saved", "Invested"]


def source_of(description):
    text = str(description or "")
    for name, pattern in SOURCES:
        if re.search(pattern, text, re.IGNORECASE):
            return name
    return OTHER_SOURCE


def income_rows(df):
    """Every earning, with its Source, Payer and Period (month)."""
    data = df[(df["Type"] == "Income") & (df["Amount"] > 0)].dropna(subset=["Date"]).copy()
    data["Source"] = data["Description"].map(source_of)
    data["Payer"] = data["Description"].map(merchant_key)
    data["Period"] = data["Date"].dt.to_period("M")
    return data.sort_values("Date").reset_index(drop=True)


def other_money_in(df):
    """Money received that is not counted as income."""
    data = df[(df["Amount"] > 0) & df["Type"].isin(("Reimbursement", "External Transfer", "Refund"))]
    return data.dropna(subset=["Date"]).sort_values("Date", ascending=False)


def month_flows(df, claimed_hashes=()):
    """One row per month with data: income and where it went.

    Expenses claimed back from an employer are left out, refunds reduce
    lifestyle spending, and Saved is the net amount moved into Tabung.
    """
    data = df.dropna(subset=["Date"])
    if data.empty:
        return pd.DataFrame(columns=FLOW_COLUMNS)
    if "tx_hash" in data.columns:
        data = data[~data["tx_hash"].isin(set(claimed_hashes))]
    period = df["Date"].dropna().dt.to_period("M")
    index = pd.PeriodIndex(sorted(period.unique()), freq="M")
    data = data.assign(Period=data["Date"].dt.to_period("M"))

    def per_month(mask, sign=1):
        total = data.loc[mask].groupby("Period")["Amount"].sum() * sign
        return total.reindex(index, fill_value=0.0).astype(float)

    kind, category, amount = data["Type"], data["Category"], data["Amount"]
    spent = (kind == "Expense") & (amount < 0)
    out = pd.DataFrame(index=index)
    out["Income"] = per_month((kind == "Income") & (amount > 0))
    out["Commitments"] = per_month(spent & category.isin(COMMITMENTS), -1)
    out["Other essentials"] = per_month(spent & category.isin(ESSENTIALS - COMMITMENTS), -1)
    out["Lifestyle"] = (per_month(spent & ~category.isin(ESSENTIALS), -1)
                        - per_month(kind == "Refund"))
    out["Sent to others"] = per_month((kind == "External Transfer") & (amount < 0), -1)
    out["Saved"] = per_month(category.isin(("Savings / Tabung", "Tabung Withdrawal")), -1)
    out["Invested"] = per_month(kind == "Investment", -1)
    return out.round(2)


def is_complete(period, last_day, slack_days=2):
    """Whether the data covers the whole month."""
    if period != last_day.to_period("M"):
        return True
    return last_day.day >= calendar.monthrange(period.year, period.month)[1] - slack_days


def complete_months(flows, last_day):
    """Drop the current month when the statements stop part-way through it."""
    return flows[[is_complete(p, last_day) for p in flows.index]]


def profile(flows):
    """Averages over complete months; None where there is not enough data."""
    recent = flows.tail(AVERAGE_MONTHS)
    result = {"months": len(recent), "average": None, "typical": None, "last_12": None,
              "variation": None, "trend": None, "kept_rate": None,
              "commitment_rate": None, "essential_spend": None, "spend": None}
    if recent.empty:
        return result
    income = recent["Income"]
    average = float(income.mean())
    outgoing = recent[["Commitments", "Other essentials", "Lifestyle", "Sent to others"]].sum(axis=1)
    result.update(
        average=average, typical=float(income.median()),
        last_12=float(flows["Income"].tail(12).sum()),
        essential_spend=float((recent["Commitments"] + recent["Other essentials"]).mean()),
        spend=float(outgoing.mean()),
    )
    if average > 0:
        result["kept_rate"] = (average - float(outgoing.mean())) / average * 100
        result["commitment_rate"] = float(recent["Commitments"].mean()) / average * 100
        if len(income) >= 3:
            result["variation"] = float(income.std(ddof=0)) / average * 100
    if len(flows) >= 6:
        earlier = float(flows["Income"].iloc[-6:-3].mean())
        if earlier > 0:
            result["trend"] = (float(flows["Income"].iloc[-3:].mean()) - earlier) / earlier * 100
    return result


def payer_summary(rows):
    """Total, share and last payment per payer, biggest first."""
    columns = ["Payer", "Source", "Payments", "Total", "Share %", "Last paid"]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    out = rows.groupby(["Payer", "Source"]).agg(
        Payments=("Amount", "size"), Total=("Amount", "sum"), **{"Last paid": ("Date", "max")},
    ).reset_index()
    out["Share %"] = (out["Total"] / out["Total"].sum() * 100).round(1)
    out["Total"] = out["Total"].round(2)
    return out.sort_values("Total", ascending=False)[columns].reset_index(drop=True)


def salary_insight(rows):
    """Usual payday, latest salary and its change; None without salary rows."""
    salary = rows[rows["Source"] == "Salary"]
    if salary.empty:
        return None
    monthly = salary.groupby("Period").agg(Amount=("Amount", "sum"), Date=("Date", "min"))
    latest = float(monthly["Amount"].iloc[-1])
    earlier = monthly["Amount"].iloc[:-1].tail(AVERAGE_MONTHS)
    usual = float(earlier.median()) if len(earlier) else None
    payday = int(round(monthly["Date"].dt.day.median()))
    last_date = monthly["Date"].iloc[-1]
    following = (last_date.to_period("M") + 1)
    next_date = pd.Timestamp(following.year, following.month, min(payday, following.days_in_month))
    return {
        "latest": latest, "usual": usual, "change": None if usual is None else latest - usual,
        "payday": payday, "last_date": last_date, "next_date": next_date, "months": len(monthly),
    }


def emergency_months(savings, essential_spend):
    if not essential_spend or essential_spend <= 0:
        return None
    return max(float(savings), 0.0) / essential_spend


def health_checks(info, payers, savings):
    """Adviser-style checks, most urgent first.

    Each is {key, title, status, value, meaning, action}. A check without
    enough data is left out rather than guessed.
    """
    checks = []
    average = info["average"]
    if not average:
        return checks

    def add(key, title, status, value, meaning, action):
        checks.append({"key": key, "title": title, "status": status, "value": value,
                       "meaning": meaning, "action": action})

    cover = emergency_months(savings, info["essential_spend"])
    if cover is not None:
        need3 = max(info["essential_spend"] * 3 - savings, 0)
        need6 = max(info["essential_spend"] * 6 - savings, 0)
        if cover >= 6:
            status, action = GOOD, "Keep it where you can reach it quickly. Extra money can go to longer-term goals."
        elif cover >= 3:
            status, action = WATCH, f"You have the minimum. Add RM {need6:,.0f} to reach 6 months."
        else:
            status, action = ACT, (f"You need RM {need3:,.0f} more for 3 months; "
                                   f"RM {need3 / 12:,.0f} a month gets you there in a year.")
        add("emergency", "Emergency fund", status, f"{cover:.1f} months",
            "How long your savings cover essentials if income stopped.", action)

    kept = info["kept_rate"]
    short = average * 0.2 - average * kept / 100
    if kept >= 20:
        status, action = GOOD, "Move it on payday, before you can spend it, so it stays this way."
    elif kept >= 10:
        status, action = WATCH, f"Aim for 20%: keep about RM {short:,.0f} more each month."
    else:
        status, action = ACT, (f"Aim for 20%, about RM {short:,.0f} more each month. Start with a small "
                               "automatic transfer on payday and check your largest lifestyle costs.")
    add("kept", "Income you keep", status, f"{kept:.0f}%",
        "Share of income left after spending and money sent to others.", action)

    rate = info["commitment_rate"]
    if rate <= 40:
        status, action = GOOD, "You have room to absorb surprises."
    elif rate <= 60:
        status, action = WATCH, "Avoid new instalments until this is nearer 40%."
    else:
        status, action = ACT, ("Take on nothing new. Review subscriptions, insurance overlap and "
                               "any instalment you could end or refinance.")
    add("commitments", "Fixed commitments", status, f"{rate:.0f}% of income",
        "Rent, vehicle, bills, insurance, subscriptions and family support.", action)

    trend = info["trend"]
    if trend is not None:
        if trend >= -5:
            status, action = GOOD, ("If income has risen, raise your savings by the same amount "
                                    "before spending adjusts.")
        elif trend >= -15:
            status, action = WATCH, "Check whether an allowance or side income has stopped."
        else:
            status, action = ACT, "Cut back to match the lower income now rather than drawing on savings."
        add("trend", "Income trend", status, f"{trend:+.0f}%",
            "Last 3 complete months against the 3 before.", action)

    variation = info["variation"]
    if variation is not None:
        if variation <= 15:
            status, action = GOOD, "Steady enough to plan a fixed monthly budget."
        elif variation <= 35:
            status, action = WATCH, f"Budget on your typical month (RM {info['typical']:,.0f}), not your best one."
        else:
            status, action = ACT, ("Budget on your lowest months and hold a larger buffer, "
                                   "6 months or more.")
        add("stability", "Income stability", status, f"±{variation:.0f}%",
            "How much monthly income moves around its average.", action)

    if not payers.empty:
        top = float(payers.groupby("Payer")["Total"].sum().max() / payers["Total"].sum() * 100)
        if top <= 75:
            status, action = GOOD, "You do not depend on a single payer."
        else:
            status, action = WATCH, ("Normal for an employee. It is why the emergency fund matters; "
                                     "a skill you can earn from on the side lowers the risk further.")
        add("concentration", "Reliance on one payer", status, f"{top:.0f}%",
            "Share of income from your biggest payer.", action)

    order = {ACT: 0, WATCH: 1, GOOD: 2}
    return sorted(checks, key=lambda c: order[c["status"]])


def split_extra(extra, savings, essential_spend):
    """How to divide a bonus or raise: buffer first, then future, some to enjoy.

    Returns {"Emergency fund", "Long-term goals", "Enjoy"} summing to ``extra``.
    """
    extra = max(float(extra), 0.0)
    gap = max((essential_spend or 0) * 6 - max(float(savings), 0.0), 0.0)
    buffer = round(min(extra * 0.7, gap), 2)
    enjoy = round(extra * 0.2, 2)
    return {"Emergency fund": buffer, "Long-term goals": round(extra - buffer - enjoy, 2), "Enjoy": enjoy}
