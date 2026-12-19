"""Savings page: balance, habit, emergency fund, goals and a projection."""
import plotly.graph_objects as go
import streamlit as st

from analysis.income import complete_months, month_flows, profile
from analysis.insights import goal_progress
from analysis.savings import observations, project, savings_months, savings_rate, streak
from storage.database import get_setting, load_claims, load_goals, set_setting
from ui.common import metric_grid, rm
from ui.theme import DARK

OPENING_KEY = "savings_opening_balance"


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def _chart(fig, height=400):
    fig.update_layout(**DARK, height=height, legend_title_text="",
                      legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(fig, width="stretch")


def _opening():
    try:
        saved = float(get_setting(OPENING_KEY, 0) or 0)
    except ValueError:
        saved = 0.0
    value = st.number_input(
        "Tabung balance before your first statement (RM)", min_value=0.0, value=saved,
        step=100.0, key="sav_opening",
        help="Statements only show money moving in and out. Add what was already there "
             "so the balance is right. Saved for next time.",
    )
    if value != saved:
        set_setting(OPENING_KEY, value)
    return value


def render(*, clean_df):
    opening = _opening()
    months = savings_months(clean_df, opening)
    if not months[["Deposits", "Withdrawals", "Invested"]].to_numpy().any() and not opening:
        st.info("No savings or investment transfers found yet. Money moved to Future/Tabung "
                "or ASB shows up here.")
        return

    claims = load_claims()
    flows = month_flows(clean_df, claims.loc[claims["status"] != "rejected", "tx_hash"])
    last_day = clean_df["Date"].max()
    full_flows = complete_months(flows, last_day)
    full = months.loc[full_flows.index]
    balance = float(months["Balance"].iloc[-1])

    _headline(months, full, full_flows, balance)
    _advice(full, full_flows)
    _history(months)
    _emergency(balance, profile(full_flows)["essential_spend"])
    _goals(clean_df)
    _projection(balance, full)
    st.caption("Saved means money moved into Future/Tabung (less withdrawals) plus net "
               "investments; investment values and dividends held elsewhere are not visible. "
               "General rules of thumb, not licensed financial advice.")


def _headline(months, full, flows, balance):
    latest = months.index[-1]
    items = [("Tabung balance", rm(balance)),
             (f"Saved, {latest.strftime('%b %Y')}", rm(float(months["Saved"].iloc[-1])))]
    if len(full):
        rate = savings_rate(full, flows)
        items.append(("Average saved a month", rm(float(full["Saved"].tail(6).mean())),
                      "Last 6 complete months."))
        items.append(("Savings rate", "-" if rate is None else f"{rate:.0f}%",
                      "Saved as a share of income, last 6 complete months."))
    items.append(("Months in a row", str(streak(full)), "Complete months that added to savings."))
    invested = float(months["Invested"].sum())
    if invested:
        items.append(("Net invested", rm(invested), "Since your first statement."))
    metric_grid(items)


def _advice(full, flows):
    _section("Your adviser's view")
    notes = observations(full, flows)
    if not notes:
        st.info("Import at least one complete month to get an assessment.")
    for level, title, text in notes:
        getattr(st, level)(f"**{title}.** {text}")


def _history(months):
    _section("Month by month")
    recent = months.tail(12)
    labels = [p.strftime("%b %Y") for p in recent.index]
    fig = go.Figure()
    fig.add_bar(x=labels, y=recent["Deposits"], name="Put in", marker_color="#00b894")
    fig.add_bar(x=labels, y=-recent["Withdrawals"], name="Taken out", marker_color="#e8384f")
    if recent["Invested"].any():
        fig.add_bar(x=labels, y=recent["Invested"], name="Invested", marker_color="#775dd0")
    fig.add_scatter(x=labels, y=recent["Balance"], name="Tabung balance", mode="lines+markers",
                    line=dict(color="#0984e3", width=3))
    fig.update_layout(barmode="relative")
    fig.update_xaxes(type="category")
    fig.update_yaxes(title="RM")
    _chart(fig)


def _emergency(balance, essential):
    if not essential:
        return
    _section("Emergency fund")
    target_months = st.radio("Target", [3, 6, 9], index=1, horizontal=True, key="sav_target",
                             format_func=lambda m: f"{m} months")
    target = essential * target_months
    share = min(max(balance, 0.0) / target, 1.0)
    st.progress(share, text=f"{rm(max(balance, 0.0))} of {rm(target)} ({share * 100:.0f}%)")
    gap = target - max(balance, 0.0)
    if gap > 0:
        st.write(f"To get there in a year, set aside **{rm(gap / 12)}** a month.")
    else:
        st.write("Target reached. New savings can go to your longer-term goals.")
    st.caption(f"Based on essential spending of {rm(essential)} a month. "
               "Only your Tabung is counted here.")


def _goals(clean_df):
    goals = load_goals()
    if goals.empty:
        return
    _section("Your goals")
    for _, goal in goals.iterrows():
        progress = goal_progress(goal, clean_df)
        text = f"{goal['name']} · {progress['percent']:.0f}% · {progress['status']}"
        if progress["monthly_needed"]:
            text += f" · {rm(progress['monthly_needed'])} a month needed"
        st.progress(progress["percent"] / 100, text=text)
    st.caption("Add or edit goals on the Goals page.")


def _projection(balance, full):
    _section("Where could it get you?")
    usual = float(full["Saved"].tail(6).mean()) if len(full) else 0.0
    monthly = st.number_input("Save each month (RM)", min_value=0.0,
                              value=round(max(usual, 0.0), 2), step=50.0, key="sav_monthly")
    rate = st.slider("Assumed yearly return (%)", 0.0, 10.0, 3.0, 0.5, key="sav_rate")
    years = st.slider("Years", 1, 30, 10, key="sav_years")
    table = project(max(balance, 0.0), monthly, rate, years)
    end = table.iloc[-1]
    metric_grid([(f"In {years} year(s)", rm(float(end["Value"]), 0)),
                 ("of which growth", rm(float(end["Growth"]), 0))])
    fig = go.Figure()
    for column, colour in (("Put in", "#0984e3"), ("Growth", "#00b894")):
        fig.add_scatter(x=table["Year"], y=table[column], name=column, stackgroup="value",
                        line=dict(color=colour))
    fig.update_xaxes(title="Years from now")
    fig.update_yaxes(title="RM")
    _chart(fig, 340)
    st.caption("An illustration, not a promise: returns are never guaranteed, and prices rise "
               "too, so the same ringgit will buy less later.")
