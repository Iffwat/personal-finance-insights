"""Overview tab."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis.export import to_csv_bytes, to_excel_bytes
from ui.colors import color_map
from ui.theme import DARK

TABLE_COLUMNS = ["Date", "Merchant", "Amount", "Category", "Type", "Description", "Balance"]


def transactions_table(frame, height=None):
    """Transactions with the short merchant name first and the full
    description further right."""
    columns = [c for c in TABLE_COLUMNS if c in frame.columns]
    options = dict(
        hide_index=True, width="stretch",
        column_config={
            "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
            "Amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
            "Balance": st.column_config.NumberColumn("Balance (RM)", format="%.2f"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )
    # Only cap the height for long lists; a short one stays compact.
    if height and len(frame) > 8:
        options["height"] = height
    st.dataframe(frame[columns], **options)


def render(*, df, summary):
    cat_summary = summary["cat_summary"]
    st.subheader("All Transactions")
    transactions_table(df)
    ex1 = ex2 = st.container(horizontal=True)
    ex1.download_button(
        "Download CSV", to_csv_bytes(df), file_name="transactions.csv",
        mime="text/csv", help="Exports the transactions shown (filters applied).",
    )
    ex2.download_button(
        "Download Excel", to_excel_bytes(df), file_name="transactions.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="Transactions plus category and monthly summary sheets (filters applied).",
    )

    # Stacked rather than side by side: the category chart needs the width
    # for its labels and bars.
    col1, col2 = st.container(), st.container()
    with col1:
        st.subheader("Income vs Expenses")
        s = (
            df[df["Type"].isin(["Income", "Expense", "Refund"])]
            .replace({"Type": {"Refund": "Expense"}})
            .groupby("Type")["Amount"].sum().reset_index()
        )
        s.loc[s["Type"] == "Expense", "Amount"] = s.loc[
            s["Type"] == "Expense", "Amount"
        ].abs()
        fig1 = px.bar(
            s, x="Type", y="Amount", color="Type",
            color_discrete_map={"Income": "#00e396", "Expense": "#ff4560"},
            title="Total Income vs Expenses",
        )
        fig1.update_layout(**DARK)
        st.plotly_chart(fig1, width="stretch")

    with col2:
        st.subheader("Expenses by Category")
        selected = None
        if not cat_summary.empty:
            ordered = cat_summary.sort_values("Amount")
            fig2 = px.bar(
                ordered, x="Amount", y="Category", orientation="h", color="Category",
                color_discrete_map=color_map(ordered["Category"]),
                title="Click a bar to see its transactions",
            )
            fig2.update_layout(**DARK, showlegend=False, yaxis_title="",
                               xaxis_title="RM", height=max(320, 28 * len(ordered) + 120))
            event = st.plotly_chart(fig2, width="stretch", on_select="rerun",
                                    selection_mode="points", key="overview_category_chart")
            points = event.selection.points if event and event.selection else []
            if points:
                selected = points[0].get("y")
        else:
            st.info("No expense data to display.")
    if selected:
        st.markdown(f"#### {selected}")
        spending = df[(df["Category"] == selected) & (df["Amount"] < 0)]
        st.caption(f"{len(spending)} transaction(s), RM {-spending['Amount'].sum():,.2f}. "
                   "Double-click the chart to clear.")
        transactions_table(spending.sort_values("Date", ascending=False), height=320)

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
    st.subheader("80/20 Expense Pareto Chart")
    if not cat_summary.empty:
        pareto_df = cat_summary.copy()
        pareto_df["CumPct"] = (pareto_df["Amount"].cumsum() / pareto_df["Amount"].sum()) * 100
        
        from plotly.subplots import make_subplots
        fig_p = make_subplots(specs=[[{"secondary_y": True}]])
        fig_p.add_trace(
            go.Bar(x=pareto_df["Category"], y=pareto_df["Amount"], name="Amount",
                   marker_color=[color_map(pareto_df["Category"])[c] for c in pareto_df["Category"]]),
            secondary_y=False,
        )
        fig_p.add_trace(
            go.Scatter(x=pareto_df["Category"], y=pareto_df["CumPct"], name="Cumulative %", marker_color="#00e396", mode="lines+markers"),
            secondary_y=True,
        )
        fig_p.add_hline(y=80, line_dash="dot", line_color="#feb019", annotation_text="80% Threshold", secondary_y=True)
        fig_p.update_layout(**DARK, title="Categories driving 80% of costs", height=400)
        fig_p.update_yaxes(title_text="Amount (RM)", secondary_y=False)
        fig_p.update_yaxes(title_text="Cumulative %", range=[0, 105], secondary_y=True)
        st.plotly_chart(fig_p, width="stretch")
