"""Overview tab."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis.export import to_csv_bytes, to_excel_bytes
from ui.theme import DARK, PAL


def render(*, df, summary):
    cat_summary = summary["cat_summary"]
    st.subheader("All Transactions")
    st.dataframe(df.drop(columns=["tx_hash"], errors="ignore"), use_container_width=True)
    ex1, ex2, _ = st.columns([1, 1, 4])
    ex1.download_button(
        "Download CSV", to_csv_bytes(df), file_name="transactions.csv",
        mime="text/csv", help="Exports the transactions shown (filters applied).",
    )
    ex2.download_button(
        "Download Excel", to_excel_bytes(df), file_name="transactions.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="Transactions plus category and monthly summary sheets (filters applied).",
    )

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Income vs Expenses")
        s = (
            df[df["Type"].isin(["Income", "Expense"])]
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
        st.plotly_chart(fig1, use_container_width=True)

    with col2:
        st.subheader("Expenses by Category")
        if not cat_summary.empty:
            fig2 = px.pie(
                cat_summary, values="Amount", names="Category",
                hole=0.45, color_discrete_sequence=PAL,
                title="Spending Breakdown",
            )
            fig2.update_layout(**DARK)
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No expense data to display.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
    st.subheader("80/20 Expense Pareto Chart")
    if not cat_summary.empty:
        pareto_df = cat_summary.copy()
        pareto_df["CumPct"] = (pareto_df["Amount"].cumsum() / pareto_df["Amount"].sum()) * 100
        
        from plotly.subplots import make_subplots
        fig_p = make_subplots(specs=[[{"secondary_y": True}]])
        fig_p.add_trace(
            go.Bar(x=pareto_df["Category"], y=pareto_df["Amount"], name="Amount", marker_color="#775dd0"),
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
        st.plotly_chart(fig_p, use_container_width=True)
