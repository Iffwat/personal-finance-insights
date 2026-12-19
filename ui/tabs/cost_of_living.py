"""Cost of Living page: fuel, toll, parking and other running costs."""
import plotly.express as px
import streamlit as st

from analysis.cost_of_living import ICONS, ITEM_NAMES, cost_rows, item_summary, monthly_table
from storage.database import load_claims
from ui.common import metric_grid, rm
from ui.theme import DARK

# One clearly different colour per item (several share a spending category,
# and the category colours for fuel and toll are both red).
ITEM_COLORS = dict(zip(ITEM_NAMES, [
    "#e74c3c", "#8e6cff", "#0984e3", "#00cec9", "#d35400",
    "#fd79a8", "#1abc9c", "#2ecc71", "#feb019", "#95a5a6",
]))


def render(*, clean_df):
    include_own = st.toggle(
        "Include money moved to my own account for toll or insurance", value=True,
        key="col_own",
        help="Turn off if you already see that money being spent elsewhere, "
             "so it is not counted twice.",
    )
    rows = cost_rows(clean_df, load_claims()["tx_hash"])
    if not include_own:
        rows = rows[~rows["OwnTransfer"]]
    if rows.empty:
        st.info("No cost of living spending found yet. Check categories on Review & Edit.")
        return

    periods = clean_df["Date"].dropna().dt.to_period("M").unique()
    table = monthly_table(rows, periods)
    months = sorted(table.index, reverse=True)
    period = st.selectbox("Month", months, format_func=lambda p: p.strftime("%B %Y"), key="col_month")
    last_day = clean_df["Date"].max()
    if period == last_day.to_period("M") and last_day.day < period.days_in_month - 2:
        st.caption(f"Data only runs to {last_day:%d %b %Y}, so this month is not complete.")

    summary = item_summary(table, period)
    total = float(table.loc[period].sum())
    others = table.drop(index=period)
    headline = [(f"Total, {period.strftime('%b %Y')}", rm(total))]
    if len(others):
        headline.append(("Average of other months", rm(float(others.sum(axis=1).mean()))))
    metric_grid(headline)

    st.markdown('<div class="section-header">By item</div>', unsafe_allow_html=True)
    cols = None
    for i, item in enumerate(summary):
        if i % 2 == 0:
            cols = st.columns(2)
        delta = None
        if item["Average"] is not None:
            diff = item["Spent"] - item["Average"]
            delta = f"{'-' if diff < 0 else '+'}RM {abs(diff):,.2f} vs average"
        cols[i % 2].metric(f"{ICONS[item['Item']]} {item['Item']}", rm(item["Spent"]),
                           delta=delta, delta_color="inverse")

    st.markdown('<div class="section-header">Month by month</div>', unsafe_allow_html=True)
    long = table.rename_axis("Month").reset_index().melt("Month", var_name="Item", value_name="RM")
    long["Month"] = long["Month"].map(lambda p: p.strftime("%b %Y"))
    fig = px.bar(long, x="Month", y="RM", color="Item",
                 color_discrete_map=ITEM_COLORS)
    fig.update_layout(**DARK, barmode="relative", height=430, legend_title_text="",
                      legend=dict(orientation="h", y=-0.15))
    fig.update_xaxes(type="category", title=None)
    st.plotly_chart(fig, width="stretch")

    st.markdown('<div class="section-header">Transactions</div>', unsafe_allow_html=True)
    item = st.selectbox("Item", [s["Item"] for s in summary],
                        format_func=lambda n: f"{ICONS[n]} {n}", key="col_item")
    picked = rows[(rows["Item"] == item) & (rows["Period"] == period)]
    if picked.empty:
        st.info(f"Nothing for {item.lower()} in {period.strftime('%B %Y')}.")
    else:
        st.dataframe(
            picked[["Date", "Cost", "Description"]].sort_values("Date", ascending=False),
            hide_index=True, width="stretch",
            column_config={
                "Date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
                "Cost": st.column_config.NumberColumn("RM", format="%.2f"),
            },
        )
    st.caption("A negative amount is a refund or reversal. Expenses marked as work claims are "
               "left out. Wrong item? Fix the category on Review & Edit.")
