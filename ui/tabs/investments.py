"""Investments page: holdings, contributions, readiness checks and a projection."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis.income import complete_months, income_rows, month_flows, profile
from analysis.investments import (
    TYPES, holdings_from_json, holdings_to_json, investment_rows, portfolio, readiness,
)
from analysis.insights import tabung_balance
from analysis.savings import project
from storage.database import get_setting, load_claims, set_setting
from ui.common import metric_grid, rm
from ui.theme import DARK

HOLDINGS_KEY = "investment_holdings"


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def _chart(fig, height=360, legend_y=-0.15):
    fig.update_layout(**DARK, height=height, legend_title_text="",
                      legend=dict(orientation="h", y=legend_y))
    st.plotly_chart(fig, width="stretch")


def render(*, clean_df):
    rows = investment_rows(clean_df)
    claims = load_claims()
    flows = month_flows(clean_df, claims.loc[claims["status"] != "rejected", "tx_hash"])
    full = complete_months(flows, clean_df["Date"].max())

    holdings = holdings_from_json(get_setting(HOLDINGS_KEY, "[]"))
    info = portfolio(holdings)
    _headline(rows, full, info)
    _advice(clean_df, full, info)
    _holdings(holdings, info)
    _contributions(rows, flows)
    _dividends(clean_df)
    _projection(info, rows, full)
    st.caption("This page does not recommend any product, and these notes are general rules of "
               "thumb, not licensed financial advice.")


def _headline(rows, full, info):
    recent = full.tail(6)
    items = [("Worth now", rm(info["value"]), "From the holdings you record below.")]
    if info["gain"] is not None:
        items.append(("Gain or loss", rm(info["gain"]),
                      f"{info['gain_rate']:+.1f}% on what you put into those holdings."))
    items.append(("Net invested in statements", rm(float(rows["Put in"].sum())),
                  "Money moved to investments less money moved back, since your first statement."))
    if len(recent):
        items.append(("Average a month", rm(float(recent["Invested"].mean())),
                      "Last 6 complete months."))
        income = float(recent["Income"].sum())
        if income:
            items.append(("Share of income invested",
                          f"{float(recent['Invested'].sum()) / income * 100:.0f}%"))
    metric_grid(items)


def _advice(clean_df, full, info):
    _section("Your adviser's view")
    opening = 0.0
    try:
        opening = float(get_setting("savings_opening_balance", 0) or 0)
    except ValueError:
        pass
    recent = full.tail(6)
    notes = readiness(opening + tabung_balance(clean_df), profile(full)["essential_spend"],
                      int((recent["Invested"] > 0).sum()), len(recent), info)
    for level, title, text in notes:
        getattr(st, level)(f"**{title}.** {text}")
    st.caption("The emergency fund here is your Tabung, including the opening balance set on "
               "the Savings page.")


def _holdings(holdings, info):
    _section("Your holdings")
    st.caption("Add each account or fund with what you put in and what it is worth today, "
               "then press Save. Update the values whenever you check them.")
    edited = st.data_editor(
        holdings, num_rows="dynamic", hide_index=True, width="stretch",
        # A new key after each save, so a saved new row is not added a second time.
        key=f"invest_holdings_{hash(holdings_to_json(holdings))}",
        column_config={
            "Name": st.column_config.TextColumn("Name"),
            "Type": st.column_config.SelectboxColumn("Type", options=list(TYPES), default="Other"),
            "Put in": st.column_config.NumberColumn("Put in (RM)", min_value=0.0, format="%.2f"),
            "Value now": st.column_config.NumberColumn("Value now (RM)", min_value=0.0, format="%.2f"),
        },
    )
    if st.button("Save holdings", type="primary", key="invest_save"):
        set_setting(HOLDINGS_KEY, holdings_to_json(edited))
        st.rerun()
    if not info["value"]:
        return
    spread = info["by_type"].rename("Value").reset_index()
    fig = px.pie(spread, names="Type", values="Value", hole=0.55)
    _chart(fig, 340)
    if info["drop"]:
        st.warning(f"**If markets fell hard**, you could be down about **{rm(info['drop'], 0)}** "
                   f"({info['drop'] / info['value'] * 100:.0f}%). Would you still hold on?")
        st.caption("Assumed falls: " + ", ".join(
            f"{name} {drop:.0%}" for name, drop in TYPES.items() if name in info["by_type"].index)
            + ". Illustrations only; real falls can be larger.")


def _contributions(rows, flows):
    _section("Money put in")
    if rows.empty:
        st.info("No investment transfers in your statements yet. If one is listed as something "
                "else, set its type to Investment on Review & Edit.")
        return
    recent = flows.tail(12)
    fig = go.Figure()
    fig.add_bar(x=[p.strftime("%b %Y") for p in recent.index], y=recent["Invested"],
                name="Invested", marker_color="#775dd0")
    fig.update_xaxes(type="category")
    fig.update_yaxes(title="RM")
    _chart(fig, 320)
    st.dataframe(
        rows[["Date", "Platform", "Put in", "Description"]].sort_values("Date", ascending=False),
        hide_index=True, width="stretch",
        column_config={
            "Date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
            "Put in": st.column_config.NumberColumn("RM", format="%.2f",
                                                    help="Negative means money came back."),
        },
    )


def _dividends(clean_df):
    income = income_rows(clean_df)
    paid = income[income["Source"] == "Dividends & profit"]
    if paid.empty:
        return
    last_year = paid[paid["Date"] > clean_df["Date"].max() - pd.DateOffset(years=1)]
    _section("Dividends and profit received")
    metric_grid([("Last 12 months", rm(float(last_year["Amount"].sum()))),
                 ("All statements", rm(float(paid["Amount"].sum())))])
    st.caption("Only payouts that reached your bank account; ASB and Tabung Haji payouts that "
               "stay in the account are not visible.")


def _projection(info, rows, full):
    _section("Where could it get you?")
    usual = float(full["Invested"].tail(6).mean()) if len(full) else 0.0
    start = info["value"] or max(float(rows["Put in"].sum()), 0.0)
    monthly = st.number_input("Invest each month (RM)", min_value=0.0,
                              value=round(max(usual, 0.0), 2), step=50.0, key="invest_monthly")
    years = st.slider("Years", 1, 30, 10, key="invest_years")
    fig = go.Figure()
    ends = []
    for label, rate, colour in (("Cautious, 3% a year", 3, "#0984e3"),
                                ("Middle, 5% a year", 5, "#00b894"),
                                ("Optimistic, 7% a year", 7, "#f39c12")):
        table = project(start, monthly, rate, years)
        fig.add_scatter(x=table["Year"], y=table["Value"], name=label, line=dict(color=colour))
        ends.append((label, rm(float(table["Value"].iloc[-1]), 0)))
    metric_grid(ends)
    fig.update_xaxes(title="Years from now")
    fig.update_yaxes(title="RM")
    _chart(fig, 400, legend_y=-0.3)
    st.caption(f"Starts from {rm(start, 0)}. The rates are assumptions, not expected returns: "
               "you can lose money, and inflation reduces what the total will buy.")
