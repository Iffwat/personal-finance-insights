"""Insights tab: unusual spending, month-end forecast and cash runway."""
import calendar as _cal

import streamlit as st

from analysis.insights import (
    cash_runway, category_spikes, latest_balance,
    monthly_net, new_merchants, unusual_transactions,
)
from analysis.report import build_monthly_report
from storage.database import load_budgets, load_hidden_recurring
from ui.period import current_forecast, cycle_note, period_label


@st.cache_data(show_spinner="Building report...", max_entries=12)
def _report_pdf(data_version, year, month, _clean_df):
    # data_version changes whenever the database (transactions or budgets)
    # changes, so it is a sufficient cache key.
    return build_monthly_report(_clean_df, year, month, load_budgets(), load_hidden_recurring())


def render(*, clean_df, data_version):

    # ── Monthly PDF report ───────────────────────────────────────────────────
    months = sorted(clean_df["Date"].dropna().dt.to_period("M").unique(), reverse=True)
    if months:
        r1, r2 = st.columns([2, 1])
        chosen = r1.selectbox(
            "Monthly report", months, format_func=lambda m: f"{_cal.month_name[m.month]} {m.year}",
            key="report_month",
        )
        r2.download_button(
            "Download PDF report",
            _report_pdf(data_version, chosen.year, chosen.month, clean_df),
            file_name=f"finance-report-{chosen.year}-{chosen.month:02d}.pdf",
            mime="application/pdf",
            help="Totals, categories vs your average, budgets, recurring payments and unusual spending.",
        )

    # ── Month-end forecast ───────────────────────────────────────────────────
    forecast = current_forecast(clean_df)
    if forecast:
        unit = "cycle" if "start" in forecast else "month"
        st.markdown(f"### {period_label(forecast)}: forecast")
        if unit == "cycle":
            st.caption(cycle_note(forecast))
        complete = forecast["fraction"] >= 1.0
        st.caption(
            f"Data up to {forecast['as_of']:%d %b %Y}"
            + (f" (complete {unit})." if complete else
               f" ({forecast['fraction'] * 100:.0f}% of the {unit}). Money out is projected "
               "at the pace so far.")
            + " Same definitions as the Overview surplus: own-account moves are excluded."
        )
        c1, c2 = st.columns(2)
        c3, c4 = st.columns(2)
        c1.metric("Money in so far", f"RM {forecast['income']:,.2f}")
        c2.metric("Money out so far", f"RM {forecast['spent']:,.2f}")
        c3.metric("Projected money out", f"RM {forecast['projected_spend']:,.2f}")
        c4.metric(
            "Projected surplus" if forecast["projected_net"] >= 0 else "Projected deficit",
            f"RM {forecast['projected_net']:,.2f}",
        )
        if forecast["income"] == 0 and forecast["expected_income"] > 0:
            st.caption(
                f"No money in yet this {unit}; using your earlier average of "
                f"RM {forecast['expected_income']:,.2f}."
            )

    # ── Cash runway ──────────────────────────────────────────────────────────
    st.markdown("### Cash runway")
    statement_balance = latest_balance(clean_df)
    balance = st.number_input(
        "Current balance across your accounts (RM)",
        min_value=0.0,
        value=float(statement_balance or 0.0),
        step=100.0,
        help="Pre-filled with the latest statement balance of the main account. "
             "Add savings you could draw on for a fuller picture.",
    )
    runway = cash_runway(clean_df, balance)
    if runway["avg_net"] is None:
        st.info("Import a few months of statements to estimate your runway.")
    elif runway["months_left"] is None:
        st.success(
            f"Over the last {runway['months_used']} complete month(s) you kept on average "
            f"**RM {runway['avg_net']:,.2f}** a month more than went out, so you are not "
            "using up your balance."
        )
    else:
        st.warning(
            f"Over the last {runway['months_used']} complete month(s) about "
            f"**RM {-runway['avg_net']:,.2f}** more went out than came in each month. "
            f"At that pace RM {balance:,.2f} lasts about **{runway['months_left']} months**."
        )
    net = monthly_net(clean_df)
    if not net.empty:
        chart = net.rename("Surplus (RM)").to_frame()
        chart.index = chart.index.astype(str)
        st.bar_chart(chart, height=220)

    # ── Unusual spending ─────────────────────────────────────────────────────
    st.markdown("### Unusual spending")
    spikes = category_spikes(clean_df)
    if spikes.empty:
        st.caption("No category is well above its usual monthly spend in the latest month.")
    else:
        for _, row in spikes.iterrows():
            st.warning(
                f"**{row['Category']}** in {row['Month']}: RM {row['Spent']:,.2f} vs a usual "
                f"RM {row['Usual']:,.2f} a month (+RM {row['Increase']:,.2f})."
            )

    unusual = unusual_transactions(clean_df)
    st.markdown("**Large one-off transactions** (at least 3x your usual amount in that category)")
    if unusual.empty:
        st.caption("None found.")
    else:
        st.dataframe(
            unusual, hide_index=True, width="stretch",
            column_config={
                "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                "Amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
                "Usual": st.column_config.NumberColumn("Usual (RM)", format="%.2f"),
                "Times Usual": st.column_config.NumberColumn("x Usual", format="%.1fx"),
            },
        )

    fresh = new_merchants(clean_df)
    st.markdown("**New merchants this month** (RM 100 or more, never paid before)")
    if fresh.empty:
        st.caption("None found.")
    else:
        st.dataframe(
            fresh, hide_index=True, width="stretch",
            column_config={
                "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                "Amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
            },
        )
