"""Cash Flow Map tab."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from ui.colors import color_map
from ui.theme import DARK, PAL, THEME


def render(*, summary):
    cat_summary = summary["cat_summary"]
    net_flow = summary["net_flow"]
    net_other_internal_movement = summary["net_other_internal_movement"]
    net_remaining = summary["net_remaining"]
    net_tabung_movement = summary["net_tabung_movement"]
    other_internal_df = summary["other_internal_df"]
    savings_rate = summary["savings_rate"]
    tabung_df = summary["tabung_df"]
    top_cat = summary["top_cat"]
    top_cat_amt = summary["top_cat_amt"]
    total_expenses = summary["total_expenses"]
    total_external_transfer_in = summary["total_external_transfer_in"]
    total_external_transfer_out = summary["total_external_transfer_out"]
    total_income = summary["total_income"]
    total_investments = summary["total_investments"]
    total_other_internal_in = summary["total_other_internal_in"]
    total_other_internal_out = summary["total_other_internal_out"]
    total_reimbursements = summary["total_reimbursements"]
    total_savings_in = summary["total_savings_in"]
    total_savings_out = summary["total_savings_out"]

    # KPI Cards
    net_class = "positive" if net_flow >= 0 else "negative"
    net_label = "Surplus" if net_flow >= 0 else "Deficit"
    sr_class  = "positive" if savings_rate >= 20 else (
        "neutral" if savings_rate >= 5 else "negative"
    )
    sr_label  = "Healthy" if savings_rate >= 20 else "Below target"

    st.markdown(
        f"""
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-icon">Income</div>
            <div class="kpi-label">Total Income</div>
            <div class="kpi-value positive">RM {total_income:,.2f}</div>
            <div class="kpi-sub positive">Salary / earned income</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Expenses</div>
            <div class="kpi-label">Total Expenses</div>
            <div class="kpi-value negative">RM {total_expenses:,.2f}</div>
            <div class="kpi-sub negative">Purchases and bills only</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Tabung</div>
            <div class="kpi-label">Net Tabung Movement</div>
            <div class="kpi-value savings">RM {net_tabung_movement:,.2f}</div>
            <div class="kpi-sub savings">Positive = added to Tabung</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Net</div>
            <div class="kpi-label">Overall Surplus</div>
            <div class="kpi-value {net_class}">RM {net_flow:,.2f}</div>
            <div class="kpi-sub {net_class}">{net_label}, excluding own-account movements</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Rate</div>
            <div class="kpi-label">Personal Savings Rate</div>
            <div class="kpi-value {sr_class}">{savings_rate:.1f}%</div>
            <div class="kpi-sub {sr_class}">{sr_label}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Top</div>
            <div class="kpi-label">Biggest Expense</div>
            <div class="kpi-value neutral" style="font-size:1.05rem;">{top_cat}</div>
            <div class="kpi-sub neutral">RM {top_cat_amt:,.2f} spent</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    st.markdown('<div class="section-header">Future / Tabung Reconciliation</div>', unsafe_allow_html=True)
    tabung_a, tabung_b = st.columns(2)
    tabung_a.metric("Deposited into Tabung", f"RM {total_savings_in:,.2f}")
    tabung_b.metric("Withdrawn from Tabung", f"RM {total_savings_out:,.2f}")
    st.metric(
        "Net Tabung Movement",
        f"RM {net_tabung_movement:,.2f}",
        help="Positive means more money was moved into Tabung than withdrawn. This is an internal movement, not an expense or income."
    )
    st.caption("Future / Tabung is your own holding account. Deposits and withdrawals are shown for visibility but are excluded from income and actual spending.")
    if not tabung_df.empty:
        st.dataframe(
            tabung_df[["Date", "Description", "Amount", "Category"]].sort_values("Date"),
            width="stretch",
            hide_index=True,
            column_config={"Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY")},
        )
    haji = other_internal_df[other_internal_df["Category"] == "Tabung Haji"]
    if not haji.empty:
        taken = haji[haji["Amount"] > 0]
        st.metric("Taken from Tabung Haji", f"RM {taken['Amount'].sum():,.2f}",
                  help="Your own savings coming back, so it is not counted as income. Follows the sidebar filters.")
        with st.expander("Tabung Haji by month"):
            by_month = taken.groupby(taken["Date"].dt.to_period("M"))["Amount"].agg(["size", "sum"])
            by_month.index = by_month.index.strftime("%b %Y")
            st.dataframe(
                by_month.rename_axis("Month").rename(columns={"size": "Times", "sum": "Taken (RM)"}).round(2),
                width="stretch",
            )
    if not other_internal_df.empty:
        with st.expander("Other own-account allocations (Toll, Insurance, Booster, etc.)"):
            st.caption("These are detected account movements, not confirmed purchases. They are excluded from living expenses and shown separately.")
            st.metric("Net moved to other own-account allocations", f"RM {net_other_internal_movement:,.2f}")
            st.dataframe(
                other_internal_df[["Date", "Description", "Amount", "Category"]].sort_values("Date"),
                width="stretch",
                hide_index=True,
                column_config={"Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY")},
            )

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # Sankey: Tabung withdrawals are a funding source for the main account,
    # not salary. Deposits are an internal allocation, not an expense.
    st.markdown(
        '<div class="section-header">Cash Flow Sankey Map</div>',
        unsafe_allow_html=True,
    )
    nodes = ["Your Income", "Cash Pool"]
    node_colors = ["#00e396", "#775dd0"]
    srcs, tgts, vals, lcolors = [], [], [], []

    def add_inflow(label, amount, color):
        if amount > 0:
            nodes.append(label)
            node_colors.append(color)
            srcs.append(len(nodes) - 1)
            tgts.append(1)
            vals.append(float(amount))
            lcolors.append("rgba(0,180,216,0.35)")

    if total_income > 0:
        srcs.append(0); tgts.append(1)
        vals.append(float(total_income)); lcolors.append("rgba(0,227,150,0.35)")
    add_inflow("Withdrawn from Investments", -total_investments, "#00cec9")
    add_inflow("Refunds", summary["total_refunds"], "#74b9ff")
    add_inflow("Expense Reimbursements", total_reimbursements, "#74b9ff")
    add_inflow("Other Transfers In", total_external_transfer_in, "#74b9ff")
    add_inflow("Tabung Withdrawal (Own Funds)", total_savings_out, "#feb019")
    add_inflow("Other Own-Account Transfers Returned", total_other_internal_in, "#74b9ff")

    # When outflows exceed inflows, show the gap as a deficit source so the
    # Sankey remains balanced without pretending the gap is new income.
    if net_remaining < 0:
        nodes.append("Deficit / Opening Funds")
        node_colors.append("#ff4560")
        srcs.append(len(nodes) - 1); tgts.append(1)
        vals.append(float(abs(net_remaining))); lcolors.append("rgba(255,69,96,0.35)")

    for i, (_, row) in enumerate(cat_summary.iterrows()):
        if row["Amount"] > 0:
            nodes.append(row["Category"])
            node_colors.append(PAL[i % len(PAL)])
            srcs.append(1); tgts.append(len(nodes) - 1)
            vals.append(float(row["Amount"]))
            r, g, b = px.colors.hex_to_rgb(PAL[i % len(PAL)])
            lcolors.append(f"rgba({r},{g},{b},0.4)")

    def add_outflow(label, amount, color):
        if amount > 0:
            nodes.append(label)
            node_colors.append(color)
            srcs.append(1); tgts.append(len(nodes) - 1)
            vals.append(float(amount))
            lcolors.append(THEME["line"])

    add_outflow("Transfers to Other People", total_external_transfer_out, "#e17055")
    add_outflow("Investments / ASB", total_investments, "#00cec9")
    add_outflow("Moved into Tabung (Own Funds)", total_savings_in, "#00b4d8")
    add_outflow("Other Own-Account Allocations", total_other_internal_out, "#74b9ff")
    if net_remaining > 0:
        add_outflow("Net Remaining in Main Account", net_remaining, "#26de81")

    fig_s = go.Figure(go.Sankey(
        arrangement="snap",
        node=dict(
            pad=18, thickness=22,
            line=dict(color=THEME["line_faint"], width=0.5),
            label=nodes, color=node_colors,
            hovertemplate="<b>%{label}</b><br>RM %{value:,.2f}<extra></extra>",
        ),
        link=dict(
            source=srcs, target=tgts, value=vals, color=lcolors,
            hovertemplate=(
                "<b>%{source.label}</b> to <b>%{target.label}</b>"
                "<br>RM %{value:,.2f}<extra></extra>"
            ),
        ),
    ))
    fig_s.update_layout(
        **DARK,
        title=dict(text="Income, spending and movement between your own accounts",
                   font=dict(size=16, color=THEME["text"])),
        height=520,
    )
    st.plotly_chart(fig_s, width="stretch")
    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # Waterfall + Treemap
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(
            '<div class="section-header">Waterfall — Income to Net Flow</div>',
            unsafe_allow_html=True,
        )
        wf_x = ["Income"]
        wf_y = [total_income]
        wf_m = ["absolute"]
        for label, amount in [
            ("Withdrawn from investments", -total_investments),
            ("Refunds", summary["total_refunds"]),
            ("Reimbursements", total_reimbursements),
            ("Other transfers in", total_external_transfer_in),
            ("Tabung withdrawals", total_savings_out),
            ("Other own-account transfers returned", total_other_internal_in),
        ]:
            if amount > 0:
                wf_x.append(label); wf_y.append(amount); wf_m.append("relative")
        for _, row in cat_summary.iterrows():
            wf_x.append(row["Category"]); wf_y.append(-row["Amount"]); wf_m.append("relative")
        for label, amount in [
            ("Transfers to others", total_external_transfer_out),
            ("Investments / ASB", total_investments),
            ("Tabung deposits", total_savings_in),
            ("Other own-account allocations", total_other_internal_out),
        ]:
            if amount > 0:
                wf_x.append(label); wf_y.append(-amount); wf_m.append("relative")
        wf_x.append("Main Account Net Change")
        wf_y.append(net_remaining)
        wf_m.append("total")

        fig_wf = go.Figure(go.Waterfall(
            orientation="v", measure=wf_m, x=wf_x, y=wf_y,
            texttemplate="RM %{y:,.0f}", textposition="outside",
            connector=dict(line=dict(color=THEME["line"], width=1, dash="dot")),
            increasing=dict(marker=dict(color="#00e396")),
            decreasing=dict(marker=dict(color="#ff4560")),
            totals=dict(marker=dict(color="#00b4d8")),
        ))
        fig_wf.update_layout(
            **DARK,
            title=dict(text="From Income to Net Savings",
                       font=dict(size=14, color=THEME["text"])),
            yaxis=dict(tickprefix="RM ", gridcolor=THEME["grid"]),
            xaxis=dict(tickangle=-30), height=400,
        )
        st.plotly_chart(fig_wf, width="stretch")

    with col_b:
        st.markdown(
            '<div class="section-header">Expense Treemap</div>',
            unsafe_allow_html=True,
        )
        if not cat_summary.empty:
            fig_tree = px.treemap(
                cat_summary, path=["Category"], values="Amount",
                color="Category", color_discrete_map=color_map(cat_summary["Category"]),
                title="Spending Breakdown by Category",
            )
            fig_tree.update_traces(
                texttemplate="<b>%{label}</b><br>RM %{value:,.0f}",
                hovertemplate=(
                    "<b>%{label}</b><br>RM %{value:,.2f}"
                    " (%{percentRoot:.1%})<extra></extra>"
                ),
            )
            fig_tree.update_layout(
                **DARK, height=400,
                title=dict(font=dict(size=14, color=THEME["text"])),
            )
            st.plotly_chart(fig_tree, width="stretch")
        else:
            st.info("No expense data to display.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # Ranked bar + Gauge
    col_c, col_d = st.columns([3, 2])
    with col_c:
        st.markdown(
            '<div class="section-header">Expense Category Rankings</div>',
            unsafe_allow_html=True,
        )
        if not cat_summary.empty:
            ranked = cat_summary.sort_values("Amount", ascending=True)
            pct = (
                (ranked["Amount"] / ranked["Amount"].sum() * 100).round(1)
                if total_expenses > 0 else [0] * len(ranked)
            )
            fig_bar = go.Figure(go.Bar(
                x=ranked["Amount"], y=ranked["Category"], orientation="h",
                text=[f"RM {v:,.0f}  ({p}%)" for v, p in zip(ranked["Amount"], pct)],
                textposition="outside",
                marker=dict(
                    color=ranked["Amount"],
                    colorscale=[[0, "#775dd0"], [0.5, "#feb019"], [1, "#ff4560"]],
                    line=dict(width=0),
                ),
            ))
            fig_bar.update_layout(
                **DARK,
                title=dict(text="Spending by Category (Low to High)",
                           font=dict(size=14, color=THEME["text"])),
                xaxis=dict(tickprefix="RM ", gridcolor=THEME["grid"]),
                yaxis=dict(automargin=True), height=380,
            )
            st.plotly_chart(fig_bar, width="stretch")

    with col_d:
        st.markdown(
            '<div class="section-header">Savings Rate Gauge</div>',
            unsafe_allow_html=True,
        )
        gc = (
            "#00e396" if savings_rate >= 20
            else ("#feb019" if savings_rate >= 5 else "#ff4560")
        )
        fig_g = go.Figure(go.Indicator(
            mode="gauge+number+delta",
            value=max(0.0, savings_rate),
            number=dict(suffix="%", font=dict(size=36, color=THEME["text"])),
            delta=dict(reference=20, increasing=dict(color="#00e396"),
                       decreasing=dict(color="#ff4560"), suffix="%"),
            gauge=dict(
                axis=dict(range=[0, 60], tickcolor=THEME["muted"],
                          tickwidth=1, tickfont=dict(color=THEME["muted"])),
                bar=dict(color=gc, thickness=0.3),
                bgcolor="rgba(0,0,0,0)", borderwidth=0,
                steps=[
                    dict(range=[0,  5],  color="rgba(255,69,96,0.15)"),
                    dict(range=[5,  20], color="rgba(254,176,25,0.15)"),
                    dict(range=[20, 60], color="rgba(0,227,150,0.15)"),
                ],
                threshold=dict(line=dict(color=THEME["strong"], width=2),
                               thickness=0.8, value=20),
            ),
            title=dict(text="Savings Rate (Target 20%)",
                       font=dict(size=15, color=THEME["text"])),
        ))
        fig_g.update_layout(**DARK, height=380)
        st.plotly_chart(fig_g, width="stretch")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # Pareto
    st.markdown(
        '<div class="section-header">Pareto Analysis — Where Does Your Money Go?</div>',
        unsafe_allow_html=True,
    )
    if not cat_summary.empty:
        pareto = cat_summary.sort_values("Amount", ascending=False).reset_index(drop=True)
        pareto["Cumulative %"] = (
            pareto["Amount"].cumsum() / pareto["Amount"].sum() * 100
        ).round(1)
        fig_p = make_subplots(specs=[[{"secondary_y": True}]])
        fig_p.add_trace(
            go.Bar(
                x=pareto["Category"], y=pareto["Amount"], name="Amount",
                marker=dict(color=PAL[:len(pareto)], line=dict(width=0)),
                text=[f"RM {v:,.0f}" for v in pareto["Amount"]],
                textposition="outside",
            ), secondary_y=False,
        )
        fig_p.add_trace(
            go.Scatter(
                x=pareto["Category"], y=pareto["Cumulative %"],
                name="Cumulative %", mode="lines+markers",
                line=dict(color="#feb019", width=2.5),
                marker=dict(size=7, color="#feb019"),
            ), secondary_y=True,
        )
        fig_p.add_hline(
            y=80, secondary_y=True,
            line=dict(color=THEME["line"], dash="dash", width=1),
        )
        fig_p.update_layout(
            **DARK,
            title=dict(text="Pareto Chart — Top Spending Categories (80/20 Rule)",
                       font=dict(size=14, color=THEME["text"])),
            yaxis=dict(title="Amount (RM)", tickprefix="RM ",
                       gridcolor=THEME["grid"]),
            yaxis2=dict(title="Cumulative %", ticksuffix="%", range=[0, 110]),
            legend=dict(orientation="h", y=1.12, bgcolor="rgba(0,0,0,0)"),
            height=400, bargap=0.3,
        )
        st.plotly_chart(fig_p, width="stretch")
    else:
        st.info("No expense data available for Pareto analysis.")
