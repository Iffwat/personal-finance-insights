"""Budgets & Targets tab."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis.budgets import STATUS_AT_RISK, STATUS_OVER, cycle_status, month_status, months_in_period, period_comparison
from ui.period import choose_period, current_forecast, cycle_note, period_label
from ui.theme import DARK, THEME


def render(*, clean_df, df, summary):
    expense_df = summary["expense_df"]
    st.markdown('<div class="section-header">Monthly Budget Targets</div>', unsafe_allow_html=True)
    st.write("Set your desired monthly spending and savings targets. These apply to any month you analyze.")
    
    from storage.database import load_budgets, save_budget
    budgets = load_budgets()
    
    from analysis.processor import RULES
    all_known_cats = sorted(list(set(r["category"] for r in RULES if r["category"] not in ["Salary / Income", "Expense Reimbursement", "Person-to-Person Transfer", "Savings / Tabung", "Tabung Withdrawal", "Investment / ASB", "Other Internal Transfer", "Toll Allocation", "Insurance Allocation", "Entertainment Allocation"])))
    
    data_cats = set(expense_df["Category"].unique())
    all_cats = sorted(list(set(all_known_cats).union(data_cats)))
    
    col_l, col_r = st.columns([1, 2])
    
    with col_l:
        st.markdown("### Set Targets")
        with st.form("budget_form"):
            new_budgets = {}
            for cat in all_cats:
                current_val = budgets.get(cat, 0.0)
                new_budgets[cat] = st.number_input(cat, min_value=0.0, value=float(current_val), step=50.0)
                
            if st.form_submit_button("Save Targets"):
                for cat, amt in new_budgets.items():
                    save_budget(cat, amt)
                st.success("Budgets updated!")
                st.rerun()

    with col_r:
        # ── This month: progress and month-end projection ────────────────────
        choose_period(clean_df)
        latest = clean_df[clean_df["Type"] == "Expense"]["Date"].max()
        if pd.notna(latest) and any(v > 0 for v in budgets.values()):
            all_expenses = clean_df[clean_df["Type"] == "Expense"].copy()
            all_expenses["Amount"] = all_expenses["Amount"].abs()
            forecast = current_forecast(clean_df)
            if "start" in forecast:
                unit, as_of = "cycle", forecast["as_of"]
                status = cycle_status(all_expenses, budgets, forecast["start"], forecast["end"], as_of)
                st.caption(cycle_note(forecast))
            else:
                unit, as_of = "month", latest
                status = month_status(all_expenses, budgets, latest.year, latest.month)
            st.markdown(f"### {period_label(forecast) if unit == 'cycle' else f'{latest:%B %Y}'}: progress")
            pct = status.attrs["fraction_elapsed"] * 100
            st.caption(
                f"Data up to {as_of:%d %b %Y} ({pct:.0f}% of the {unit}). "
                f"Projected = spending so far scaled to the full {unit}. "
                f"Uses your latest {unit} regardless of the sidebar filters."
            )
            for _, row in status[status["Status"] == STATUS_OVER].iterrows():
                st.error(
                    f"**{row['Category']}**: RM {row['Spent']:,.2f} spent, over the "
                    f"RM {row['Target']:,.2f} target by RM {row['Spent'] - row['Target']:,.2f}."
                )
            for _, row in status[status["Status"] == STATUS_AT_RISK].iterrows():
                st.warning(
                    f"**{row['Category']}**: on pace for RM {row['Projected']:,.2f} "
                    f"vs RM {row['Target']:,.2f} target."
                )
            tracked = status[status["Target"] > 0]
            for _, row in tracked.iterrows():
                used = min(row["Spent"] / row["Target"], 1.0)
                st.progress(
                    used,
                    text=f"{row['Category']}: RM {row['Spent']:,.2f} / "
                         f"RM {row['Target']:,.2f} ({row['Status']})",
                )
            st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

        # ── Selected period: monthly targets scaled to the number of months ──
        n_months = months_in_period(df)
        st.markdown(
            f"### Budget vs Actual (Selected Period: {n_months} month"
            f"{'s' if n_months != 1 else ''})"
        )
        st.caption("Targets are monthly, so they are multiplied by the number of months selected.")
        bdf = period_comparison(expense_df, budgets, n_months)
        bdf = bdf[(bdf["Target"] > 0) | (bdf["Actual"] > 0)]
        if not bdf.empty:
            fig_b = go.Figure()
            fig_b.add_trace(go.Bar(
                x=bdf["Category"], y=bdf["Target"], name="Target",
                marker_color=THEME["fill_faint"],
                marker_line_color=THEME["line"],
                marker_line_width=2
            ))
            colors = [
                "#ff4560" if row["Target"] > 0 and row["Actual"] > row["Target"] else "#00e396"
                for _, row in bdf.iterrows()
            ]
            fig_b.add_trace(go.Bar(
                x=bdf["Category"], y=bdf["Actual"], name="Actual",
                marker_color=colors
            ))
            fig_b.update_layout(
                **DARK, barmode="overlay", height=500,
                title="Budget vs Actual Spending",
                yaxis_title="Amount (RM)"
            )
            st.plotly_chart(fig_b, width="stretch")
            st.dataframe(
                bdf, hide_index=True, width="stretch",
                column_config={
                    "Target": st.column_config.NumberColumn("Target (RM)", format="%.2f"),
                    "Actual": st.column_config.NumberColumn("Actual (RM)", format="%.2f"),
                    "Monthly Average": st.column_config.NumberColumn("Monthly Avg (RM)", format="%.2f"),
                    "% Used": st.column_config.NumberColumn("% Used", format="%.1f%%"),
                },
            )
        else:
            st.info("Set some targets on the left to see the comparison.")
