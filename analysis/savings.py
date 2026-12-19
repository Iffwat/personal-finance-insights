"""Savings analysis: what was put away, whether it stays there and where it leads.

"Saved" is money moved into Future/Tabung minus money taken back out, plus
net investments. Money merely left in the main account is not counted: it has
not been set aside yet.

The observations are common budgeting rules of thumb, not licensed advice.
"""
import pandas as pd

from analysis.insights import TABUNG_IN, TABUNG_OUT

COLUMNS = ["Deposits", "Withdrawals", "Tabung", "Invested", "Saved", "Balance"]
GUIDE_RATE = 20.0
RECENT_MONTHS = 6


def savings_months(df, opening=0.0):
    """One row per month with data.

    ``Balance`` is the Tabung balance at the end of the month: ``opening``
    (what was there before the first statement) plus every movement since.
    """
    data = df.dropna(subset=["Date"])
    if data.empty:
        return pd.DataFrame(columns=COLUMNS)
    index = pd.PeriodIndex(sorted(data["Date"].dt.to_period("M").unique()), freq="M")
    period = data["Date"].dt.to_period("M")

    def per_month(mask, sign):
        total = data.loc[mask, "Amount"].groupby(period[mask]).sum() * sign
        return total.reindex(index, fill_value=0.0).astype(float)

    out = pd.DataFrame(index=index)
    out["Deposits"] = per_month((data["Category"] == TABUNG_IN) & (data["Amount"] < 0), -1)
    out["Withdrawals"] = per_month((data["Category"] == TABUNG_OUT) & (data["Amount"] > 0), 1)
    out["Tabung"] = out["Deposits"] - out["Withdrawals"]
    out["Invested"] = per_month(data["Type"] == "Investment", -1)
    out["Saved"] = out["Tabung"] + out["Invested"]
    out["Balance"] = float(opening) + out["Tabung"].cumsum()
    return out[COLUMNS].round(2)


def streak(months):
    """How many months in a row, counting back from the latest, saved something."""
    count = 0
    for value in reversed(list(months["Saved"])):
        if value <= 0:
            break
        count += 1
    return count


def savings_rate(months, flows):
    """Saved as a share of income over the last complete months, or None."""
    recent = months.tail(RECENT_MONTHS)
    income = float(flows.loc[recent.index, "Income"].sum()) if len(recent) else 0.0
    return float(recent["Saved"].sum()) / income * 100 if income > 0 else None


def unsaved_surplus(months, flows):
    """Average monthly income that was neither spent, sent, saved nor invested."""
    recent = months.tail(RECENT_MONTHS)
    if recent.empty:
        return 0.0
    used = flows.loc[recent.index, ["Commitments", "Other essentials", "Lifestyle",
                                    "Sent to others"]].sum(axis=1)
    return float((flows.loc[recent.index, "Income"] - used - recent["Saved"]).mean())


def observations(months, flows):
    """Adviser-style notes from complete months, as (level, title, text).

    ``level`` is "success", "warning" or "info".
    """
    notes = []
    recent = months.tail(RECENT_MONTHS)
    if recent.empty:
        return notes
    rate = savings_rate(months, flows)
    if rate is not None:
        income = float(flows.loc[recent.index, "Income"].mean())
        if rate >= GUIDE_RATE:
            notes.append(("success", f"You are saving {rate:.0f}% of your income",
                          "That meets the common 20% guide. Raise it when your pay rises."))
        else:
            short = income * (GUIDE_RATE - max(rate, 0)) / 100
            notes.append(("warning", f"You are saving {max(rate, 0):.0f}% of your income",
                          f"The common guide is 20%: about RM {short:,.0f} more a month. "
                          "Set an automatic transfer for payday."))
    used = int((recent["Withdrawals"] > 0).sum())
    if len(recent) >= 3 and used * 2 >= len(recent):
        notes.append(("warning", f"You took money out in {used} of the last {len(recent)} months",
                      "Your Tabung is working as a spending account. Keep a separate buffer for "
                      "planned costs and leave the savings alone."))
    surplus = unsaved_surplus(months, flows)
    if surplus >= 100:
        notes.append(("info", f"About RM {surplus:,.0f} a month is left in your account",
                      "It is not set aside yet, so it is easy to spend. Move part of it on payday."))
    run = streak(months)
    if run >= 3:
        notes.append(("success", f"{run} months in a row of saving",
                      "Consistency matters more than the amount. Keep the streak."))
    return notes


def project(balance, monthly, annual_rate, years):
    """Year-by-year value with monthly deposits and monthly compounding.

    Returns columns Year, Put in, Growth, Value.
    """
    rate = annual_rate / 100 / 12
    value, put_in = float(balance), float(balance)
    rows = [{"Year": 0, "Put in": put_in, "Growth": 0.0, "Value": value}]
    for month in range(1, int(years) * 12 + 1):
        value = value * (1 + rate) + monthly
        put_in += monthly
        if month % 12 == 0:
            rows.append({"Year": month // 12, "Put in": put_in, "Growth": value - put_in,
                         "Value": value})
    return pd.DataFrame(rows).round(2)
