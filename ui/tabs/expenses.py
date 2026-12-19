"""Expenses page: what was spent, what changed and where there is room to cut."""
import plotly.express as px
import streamlit as st

from analysis.expenses import (
    GROUPS, category_changes, compare_periods, cut_savings, expense_rows, observations,
    top_merchants,
)
from analysis.income import complete_months, month_flows, profile
from storage.database import load_claims
from ui.colors import color_map
from ui.common import metric_grid, rm
from ui.theme import DARK

GROUP_COLORS = dict(zip(GROUPS, ["#0984e3", "#00b894", "#f39c12", "#a55eea"]))
MONEY = st.column_config.NumberColumn("RM", format="%.2f")
DAY = st.column_config.DateColumn("Date", format="DD MMM YYYY")


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def _against(value, usual):
    diff = value - usual
    return f"{'-' if diff < 0 else '+'}RM {abs(diff):,.2f} vs usual"


def render(*, clean_df):
    include_sent = st.toggle(
        "Include money sent to other people", value=False, key="exp_sent",
        help="Transfers and QR payments to individuals. Turn on if most of yours are purchases.",
    )
    claims = load_claims()
    claimed = claims.loc[claims["status"] != "rejected", "tx_hash"]
    rows = expense_rows(clean_df, claimed, include_sent)
    if rows.empty:
        st.info("No spending found yet. Check transaction types on Review & Edit.")
        return

    last_day = clean_df["Date"].max()
    months = sorted(rows["Period"].unique(), reverse=True)
    period = st.selectbox("Month", months, format_func=lambda p: p.strftime("%B %Y"), key="exp_month")
    others, day = compare_periods(clean_df["Date"].dropna().dt.to_period("M").unique(), period, last_day)
    changes = category_changes(rows, period, others, day)
    month = rows[rows["Period"] == period]
    if day is not None:
        st.caption(f"Data only runs to {last_day:%d %b %Y}, so this month is compared with the "
                   f"first {day} days of earlier months.")

    income = profile(complete_months(month_flows(clean_df, claimed), last_day))["average"]
    _headline(month, changes, others, day or period.days_in_month, income)
    _advice(rows, period, changes, bool(others), income)
    _categories(changes, others)
    _trend(rows)
    _merchants(month)
    _cut(changes, income)
    st.caption("Refunds are netted off; own-account moves, investments and work claims are left "
               "out. These notes are general rules of thumb, not licensed financial advice.")


def _headline(month, changes, others, days, income):
    total = float(month["Spent"].sum())
    usual = float(changes["Usual"].sum())
    cols = st.columns(2)
    cols[0].metric("Spent", rm(total), delta=_against(total, usual) if others and abs(total - usual) >= 0.01 else None,
                   delta_color="inverse")
    cols[1].metric("Per day", rm(total / days))
    by_group = month.groupby("Group")["Spent"].sum()
    items = [("Commitments and essentials",
              rm(float(by_group.get("Commitments", 0) + by_group.get("Other essentials", 0)))),
             ("Lifestyle", rm(float(by_group.get("Lifestyle", 0))))]
    if "Sent to others" in by_group:
        items.append(("Sent to others", rm(float(by_group["Sent to others"]))))
    if income:
        items.append(("Share of average income", f"{total / income * 100:.0f}%"))
    metric_grid(items)


def _advice(rows, period, changes, has_history, income):
    _section("Your adviser's view")
    notes = observations(rows, period, changes, has_history, income)
    if not notes:
        st.success("Nothing stands out this month.")
    for level, title, text in notes:
        box = st.warning if level == "warning" else st.info
        box(f"**{title}.** {text}")


def _categories(changes, others):
    _section("By category")
    shown = changes[changes["Spent"] > 0]
    if not shown.empty:
        fig = px.bar(shown.sort_values("Spent"), x="Spent", y="Category", orientation="h",
                     color="Category", color_discrete_map=color_map(shown["Category"]))
        fig.update_layout(**DARK, showlegend=False, height=max(260, 34 * len(shown) + 80))
        fig.update_xaxes(title="RM")
        fig.update_yaxes(title=None)
        st.plotly_chart(fig, width="stretch")
    table = changes if others else changes[["Category", "Spent"]]
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "Spent": st.column_config.NumberColumn("This month", format="%.2f"),
            "Usual": st.column_config.NumberColumn("Usual", format="%.2f"),
            "Change": st.column_config.NumberColumn("Change", format="%+.2f"),
        },
    )
    if others:
        st.caption(f"Usual is the average of {len(others)} earlier month(s).")


def _trend(rows):
    _section("Month by month")
    table = rows.pivot_table(index="Period", columns="Group", values="Spent", aggfunc="sum")
    table = table.fillna(0.0).sort_index().tail(12)
    long = table.assign(Month=[p.strftime("%b %Y") for p in table.index]).melt(
        "Month", var_name="Group", value_name="RM")
    fig = px.bar(long, x="Month", y="RM", color="Group", color_discrete_map=GROUP_COLORS,
                 category_orders={"Group": GROUPS})
    fig.update_layout(**DARK, barmode="relative", height=400, legend_title_text="",
                      legend=dict(orientation="h", y=-0.15))
    fig.update_xaxes(type="category", title=None)
    st.plotly_chart(fig, width="stretch")


def _merchants(month):
    _section("Where the money went")
    st.markdown("**Top merchants**")
    st.dataframe(top_merchants(month), hide_index=True, width="stretch",
                 column_config={"Total": MONEY})
    st.markdown("**Largest payments**")
    largest = month[month["Spent"] > 0].nlargest(10, "Spent")
    st.dataframe(largest[["Date", "Spent", "Category", "Description"]], hide_index=True,
                 width="stretch", column_config={"Date": DAY, "Spent": MONEY})


def _cut(changes, income):
    options = changes.loc[(changes["Spent"] > 0) | (changes["Usual"] > 0), "Category"].tolist()
    if not options:
        return
    _section("What if you cut back?")
    lifestyle = [c for c in ("Food & Dining", "Shopping", "Entertainment",
                             "Subscriptions & Digital Services", "Convenience Stores") if c in options]
    picked = st.multiselect("Categories to cut", options, default=lifestyle[:2], key="exp_cut_cats")
    percent = st.slider("Cut by (%)", min_value=5, max_value=50, value=20, step=5, key="exp_cut_pct")
    saved = cut_savings(changes, picked, percent)
    items = [("Saved a month", rm(saved)), ("Saved a year", rm(saved * 12, 0))]
    if income:
        items.append(("Extra share of income kept", f"{saved / income * 100:.1f}%"))
    metric_grid(items)
