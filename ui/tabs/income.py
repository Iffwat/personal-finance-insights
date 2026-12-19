"""Income page: sources, stability, payday and an adviser-style health check."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis.income import (
    ACT, GOOD, SOURCE_NAMES, WATCH, complete_months, health_checks, income_rows, is_complete,
    month_flows, other_money_in, payer_summary, profile, salary_insight, split_extra,
)
from analysis.insights import latest_balance, tabung_balance
from storage.database import load_claims
from ui.common import metric_grid, rm
from ui.theme import DARK

SOURCE_COLORS = dict(zip(SOURCE_NAMES, ["#00b894", "#0984e3", "#f39c12", "#7c5cff", "#95a5a6"]))
BADGES = {GOOD: ("✅", "Good"), WATCH: ("⚠️", "Watch"), ACT: ("🔴", "Act now")}
MONEY = st.column_config.NumberColumn("RM", format="%.2f")
DAY = st.column_config.DateColumn("Date", format="DD MMM YYYY")


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def render(*, clean_df):
    rows = income_rows(clean_df)
    if rows.empty:
        st.info("No income found yet. If your salary is listed as something else, "
                "fix its type on Review & Edit.")
        return

    claims = load_claims()
    claimed = claims.loc[claims["status"] != "rejected", "tx_hash"]
    flows = month_flows(clean_df, claimed)
    last_day = clean_df["Date"].max()
    full = complete_months(flows, last_day)
    info = profile(full)
    payers = payer_summary(rows[rows["Period"].isin(full.tail(12).index)])

    _headline(flows, full, info, last_day)
    savings = _savings_input(clean_df)
    _health(info, payers, savings)
    _monthly(rows, flows)
    _where_it_goes(full)
    _sources(rows)
    _salary(rows)
    _planner(savings, info)
    _other_money(clean_df)
    st.caption("Income is what reached your account (take-home), so EPF, SOCSO and PCB are not "
               "included; use your EA form for tax. These checks are general rules of thumb, "
               "not licensed financial advice.")


def _headline(flows, full, info, last_day):
    latest = flows.index[-1]
    label = f"Income, {latest.strftime('%b %Y')}"
    if not is_complete(latest, last_day):
        label += " (so far)"
    items = [(label, rm(float(flows["Income"].iloc[-1])))]
    if info["average"] is not None:
        items += [
            ("Average month", rm(info["average"]), f"Last {info['months']} complete month(s)."),
            ("Typical month", rm(info["typical"]), "The middle month, so one bonus does not skew it."),
            (f"Last {min(len(full), 12)} months, total", rm(info["last_12"], 0), "Complete months only."),
        ]
    metric_grid(items)


def _savings_input(clean_df):
    default = max(float(latest_balance(clean_df) or 0), 0.0) + max(tabung_balance(clean_df), 0.0)
    return st.number_input(
        "Savings you could use in an emergency (RM)", min_value=0.0, value=round(default, 2),
        step=500.0, key="inc_savings",
        help="Pre-filled with your latest statement balance plus what you moved into Tabung. "
             "Correct it to your real total.",
    )


def _health(info, payers, savings):
    _section("Your adviser's view")
    checks = health_checks(info, payers, savings)
    if not checks:
        st.info("Import at least one complete month with income to get an assessment.")
        return
    if info["months"] < 3:
        st.caption(f"Based on only {info['months']} complete month(s), so treat this as a first look.")
    urgent = [c for c in checks if c["status"] != GOOD]
    if urgent:
        first = urgent[0]
        box = st.error if first["status"] == ACT else st.warning
        box(f"**Do this first: {first['title'].lower()}.** {first['action']}")
    else:
        st.success("**Your income is in good shape.** Keep the habits and put spare money to your goals.")
    cols = None
    for i, check in enumerate(checks):
        if i % 2 == 0:
            cols = st.columns(2)
        icon, word = BADGES[check["status"]]
        with cols[i % 2].container(border=True):
            st.markdown(f"{icon} **{check['title']}** · {word}")
            st.markdown(f"### {check['value']}")
            st.caption(check["meaning"])
            st.write(check["action"])


def _monthly(rows, flows):
    _section("Month by month")
    table = rows.pivot_table(index="Period", columns="Source", values="Amount", aggfunc="sum")
    table = table.reindex(flows.index).fillna(0.0).tail(12)
    labels = [p.strftime("%b %Y") for p in table.index]
    long = table.assign(Month=labels).melt("Month", var_name="Source", value_name="RM")
    fig = px.bar(long, x="Month", y="RM", color="Source", color_discrete_map=SOURCE_COLORS,
                 category_orders={"Source": SOURCE_NAMES})
    out = flows.loc[table.index, ["Commitments", "Other essentials", "Lifestyle",
                                  "Sent to others"]].sum(axis=1)
    fig.add_trace(go.Scatter(x=labels, y=out, name="Money out", mode="lines+markers",
                             line=dict(color="#e8384f", width=3)))
    fig.update_layout(**DARK, height=430, legend_title_text="",
                      legend=dict(orientation="h", y=-0.15))
    fig.update_xaxes(type="category", title=None)
    st.plotly_chart(fig, width="stretch")


def _where_it_goes(full):
    recent = full.tail(6)
    if recent.empty or recent["Income"].sum() <= 0:
        return
    _section("Where each RM 100 of income goes")
    mean = recent.mean()
    per_100 = mean / mean["Income"] * 100
    spent = mean[["Commitments", "Other essentials", "Lifestyle", "Sent to others"]].sum()
    parts = [(name, mean[name], per_100[name]) for name in
             ("Commitments", "Other essentials", "Lifestyle", "Sent to others", "Saved", "Invested")]
    rest = mean["Income"] - spent - mean["Saved"] - mean["Invested"]
    parts.append(("Left in account" if rest >= 0 else "Overspent", rest, rest / mean["Income"] * 100))
    st.dataframe(
        pd.DataFrame(parts, columns=["Where", "Monthly", "Per 100"]), hide_index=True, width="stretch",
        column_config={
            "Monthly": st.column_config.NumberColumn("RM a month", format="%.2f"),
            "Per 100": st.column_config.NumberColumn("Out of RM 100", format="%.0f"),
        },
    )
    st.caption(f"Average of the last {len(recent)} complete month(s). Saved means moved into Tabung; "
               "a minus means you took money out.")


def _sources(rows):
    _section("Who pays you")
    st.dataframe(
        payer_summary(rows), hide_index=True, width="stretch",
        column_config={
            "Total": st.column_config.NumberColumn("Total (RM)", format="%.2f"),
            "Share %": st.column_config.ProgressColumn("Share", format="%.0f%%", min_value=0, max_value=100),
            "Last paid": st.column_config.DateColumn("Last paid", format="DD MMM YYYY"),
        },
    )
    unsure = rows[rows["Category"] == "Other"]
    if not unsure.empty:
        with st.expander(f"{len(unsure)} payment(s) counted as income with no category: check these"):
            st.dataframe(unsure[["Date", "Amount", "Description"]].sort_values("Date", ascending=False),
                         hide_index=True, width="stretch",
                         column_config={"Date": DAY, "Amount": MONEY})


def _salary(rows):
    salary = salary_insight(rows)
    if not salary:
        return
    _section("Salary and payday")
    change = salary["change"]
    cols = st.columns(2)
    cols[0].metric(
        "Latest salary", rm(salary["latest"]),
        delta=None if change is None or abs(change) < 0.01 else
        f"{'-' if change < 0 else '+'}RM {abs(change):,.2f} vs usual",
    )
    cols[1].metric("Next payday (estimate)", f"{salary['next_date']:%d %b %Y}",
                   help=f"Usually around day {salary['payday']} of the month.")
    st.markdown("**Payday routine:** 1) move your savings amount the same day, "
                "2) pay rent and instalments, 3) spend what is left.")


def _planner(savings, info):
    _section("Got a bonus or a raise?")
    extra = st.number_input("Extra amount (RM)", min_value=0.0, value=1000.0, step=100.0, key="inc_extra")
    plan = split_extra(extra, savings, info["essential_spend"])
    metric_grid((name, rm(value)) for name, value in plan.items())
    st.caption("Up to 70% fills the emergency fund until it covers 6 months, 20% is yours to enjoy, "
               "and the rest goes to long-term goals or paying off expensive debt. "
               "For a raise, enter the monthly increase.")


def _other_money(clean_df):
    other = other_money_in(clean_df)
    if other.empty:
        return
    with st.expander(f"Money received that is not counted as income ({rm(float(other['Amount'].sum()))})"):
        st.dataframe(other[["Date", "Type", "Amount", "Description"]], hide_index=True,
                     width="stretch", column_config={"Date": DAY, "Amount": MONEY})
        st.caption("Claims paid back, refunds and transfers from people. If one is really income, "
                   "change its type on Review & Edit.")
