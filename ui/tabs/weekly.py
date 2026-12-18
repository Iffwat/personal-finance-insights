"""Weekly Analysis tab."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ui.theme import DARK, PAL


def render(*, df, has_dates):

    if not has_dates or df["Date"].isna().all():
        st.warning(
            "No date information found in your transactions. "
            "Weekly analysis requires a Date column."
        )
        st.stop()

    # Build weekly aggregated dataframe
    wdf = df.dropna(subset=["Date"]).copy()
    wdf["Week"]      = wdf["Date"].dt.to_period("W").apply(lambda r: r.start_time)
    wdf["WeekLabel"] = wdf["Date"].dt.to_period("W").astype(str)
    wdf["DayOfWeek"] = wdf["Date"].dt.day_name()
    wdf["DayNum"]    = wdf["Date"].dt.dayofweek      # 0=Mon … 6=Sun

    # -- Weekly income / expense / transfer pivot --------------------------
    inc_w = (wdf[wdf["Type"] == "Income"]
             .groupby("Week")["Amount"].sum().reset_index()
             .rename(columns={"Amount": "Income"}))
    reim_w = (wdf[wdf["Type"] == "Reimbursement"]
              .groupby("Week")["Amount"].sum().reset_index()
              .rename(columns={"Amount": "Reimbursements"}))
    exp_w = (wdf[wdf["Type"] == "Expense"].copy()
             .assign(Amount=lambda x: x["Amount"].abs())
             .groupby("Week")["Amount"].sum().reset_index()
             .rename(columns={"Amount": "Expense"}))
    ext_in_w = (wdf[(wdf["Type"] == "External Transfer") & (wdf["Amount"] > 0)]
                .groupby("Week")["Amount"].sum().reset_index()
                .rename(columns={"Amount": "TransfersIn"}))
    ext_out_w = (wdf[(wdf["Type"] == "External Transfer") & (wdf["Amount"] < 0)].copy()
                 .assign(Amount=lambda x: x["Amount"].abs())
                 .groupby("Week")["Amount"].sum().reset_index()
                 .rename(columns={"Amount": "TransfersOut"}))
    inv_w = (wdf[wdf["Type"] == "Investment"].copy()
             .assign(Amount=lambda x: x["Amount"].abs())
             .groupby("Week")["Amount"].sum().reset_index()
             .rename(columns={"Amount": "Investments"}))
    tabung_w = (wdf[(wdf["Type"] == "Internal Transfer") & (wdf["Category"].isin(["Savings / Tabung", "Tabung Withdrawal"]))]
                .groupby("Week")["Amount"].sum().reset_index())
    tabung_w["Savings"] = -tabung_w["Amount"]
    tabung_w = tabung_w[["Week", "Savings"]]
    other_internal_w = (wdf[(wdf["Type"] == "Internal Transfer") & (~wdf["Category"].isin(["Savings / Tabung", "Tabung Withdrawal"]))]
                        .groupby("Week")["Amount"].sum().reset_index())
    other_internal_w["OtherInternalNet"] = -other_internal_w["Amount"]
    other_internal_w = other_internal_w[["Week", "OtherInternalNet"]]

    weekly = inc_w
    for part in [reim_w, exp_w, ext_in_w, ext_out_w, inv_w, tabung_w, other_internal_w]:
        weekly = weekly.merge(part, on="Week", how="outer")
    weekly = weekly.fillna(0).sort_values("Week")
    weekly["Net"] = (
        weekly["Income"] + weekly["Reimbursements"] + weekly["TransfersIn"]
        - weekly["Expense"] - weekly["TransfersOut"] - weekly["Investments"]
    )
    weekly["WeekLabel"] = weekly["Week"].dt.strftime("W%W\\n%d %b")
    weekly["NetClass"] = weekly["Net"].apply(lambda v: "Surplus" if v >= 0 else "Deficit")

    # ── SECTION 1: Weekly KPI strip ─────────────────────────────────────────
    num_weeks   = len(weekly)
    best_week_i = weekly["Net"].idxmax() if not weekly.empty else None
    worst_week_i= weekly["Net"].idxmin() if not weekly.empty else None
    best_week   = weekly.loc[best_week_i, "WeekLabel"].replace("\n", " ") if best_week_i is not None else "N/A"
    worst_week  = weekly.loc[worst_week_i, "WeekLabel"].replace("\n", " ") if worst_week_i is not None else "N/A"
    avg_weekly_exp = weekly["Expense"].mean() if not weekly.empty else 0
    avg_weekly_inc = weekly["Income"].mean()  if not weekly.empty else 0

    st.markdown(
        f"""
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-icon">Weeks</div>
            <div class="kpi-label">Weeks Analyzed</div>
            <div class="kpi-value neutral">{num_weeks}</div>
            <div class="kpi-sub neutral">Total periods</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Avg In</div>
            <div class="kpi-label">Avg Weekly Income</div>
            <div class="kpi-value positive">RM {avg_weekly_inc:,.2f}</div>
            <div class="kpi-sub positive">Per week</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Avg Out</div>
            <div class="kpi-label">Avg Weekly Expense</div>
            <div class="kpi-value negative">RM {avg_weekly_exp:,.2f}</div>
            <div class="kpi-sub negative">Per week</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Best</div>
            <div class="kpi-label">Best Week (Net)</div>
            <div class="kpi-value positive" style="font-size:1.05rem;">{best_week}</div>
            <div class="kpi-sub positive">RM {weekly.loc[best_week_i, "Net"]:,.2f} surplus</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Worst</div>
            <div class="kpi-label">Worst Week (Net)</div>
            <div class="kpi-value negative" style="font-size:1.05rem;">{worst_week}</div>
            <div class="kpi-sub negative">RM {abs(weekly.loc[worst_week_i, "Net"]):,.2f} deficit</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 1: Grouped bar — weekly income vs expense ──────────────────
    st.markdown(
        '<div class="section-header-week">Weekly Income, Expenses & Net Tabung Movement</div>',
        unsafe_allow_html=True,
    )
    fig_wb = go.Figure()
    fig_wb.add_trace(go.Bar(
        x=weekly["WeekLabel"], y=weekly["Income"],
        name="Income", marker_color="#00e396",
        hovertemplate="<b>%{x}</b><br>Income: RM %{y:,.2f}<extra></extra>",
    ))
    fig_wb.add_trace(go.Bar(
        x=weekly["WeekLabel"], y=weekly["Expense"],
        name="Expense", marker_color="#ff4560",
        hovertemplate="<b>%{x}</b><br>Expense: RM %{y:,.2f}<extra></extra>",
    ))
    fig_wb.add_trace(go.Bar(
        x=weekly["WeekLabel"], y=weekly["Savings"],
        name="Net Tabung Movement", marker_color="#00b4d8",
        hovertemplate="<b>%{x}</b><br>Net Tabung movement: RM %{y:,.2f}<extra></extra>",
    ))
    fig_wb.update_layout(
        **DARK,
        barmode="group",
        title=dict(text="Weekly Breakdown", font=dict(size=14, color="#c8d6e5")),
        xaxis=dict(tickangle=-20, gridcolor="rgba(255,255,255,0.04)"),
        yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
        legend=dict(orientation="h", y=1.1, bgcolor="rgba(0,0,0,0)"),
        bargap=0.25, bargroupgap=0.05,
        height=380,
    )
    st.plotly_chart(fig_wb, use_container_width=True)

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 2: Net flow line with surplus / deficit fill ───────────────
    col_w1, col_w2 = st.columns(2)

    with col_w1:
        st.markdown(
            '<div class="section-header-week">Weekly Net Cash Flow</div>',
            unsafe_allow_html=True,
        )
        fig_net = go.Figure()
        # Positive area (surplus)
        fig_net.add_trace(go.Scatter(
            x=weekly["WeekLabel"], y=weekly["Net"].clip(lower=0),
            fill="tozeroy", fillcolor="rgba(0,227,150,0.15)",
            line=dict(color="rgba(0,0,0,0)"), showlegend=False, hoverinfo="skip",
        ))
        # Negative area (deficit)
        fig_net.add_trace(go.Scatter(
            x=weekly["WeekLabel"], y=weekly["Net"].clip(upper=0),
            fill="tozeroy", fillcolor="rgba(255,69,96,0.15)",
            line=dict(color="rgba(0,0,0,0)"), showlegend=False, hoverinfo="skip",
        ))
        # Main line
        fig_net.add_trace(go.Scatter(
            x=weekly["WeekLabel"], y=weekly["Net"],
            mode="lines+markers+text",
            name="Net Flow",
            line=dict(color="#feb019", width=2.5),
            marker=dict(
                size=9,
                color=["#00e396" if v >= 0 else "#ff4560" for v in weekly["Net"]],
                line=dict(color="#1e2130", width=2),
            ),
            text=[f"RM {v:,.0f}" for v in weekly["Net"]],
            textposition="top center",
            textfont=dict(size=9, color="#c8d6e5"),
            hovertemplate="<b>%{x}</b><br>Net: RM %{y:,.2f}<extra></extra>",
        ))
        fig_net.add_hline(
            y=0, line=dict(color="rgba(255,255,255,0.2)", dash="dot", width=1),
        )
        fig_net.update_layout(
            **DARK,
            title=dict(text="Surplus (green) / Deficit (red)",
                       font=dict(size=14, color="#c8d6e5")),
            xaxis=dict(tickangle=-20, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
            showlegend=False, height=380,
        )
        st.plotly_chart(fig_net, use_container_width=True)

    with col_w2:
        st.markdown(
            '<div class="section-header-week">Weekly Spending Heatmap by Day</div>',
            unsafe_allow_html=True,
        )
        # Pivot: rows = day of week, cols = week label
        heat_df = (
            wdf[wdf["Type"] == "Expense"].copy()
            .assign(Amount=lambda x: x["Amount"].abs())
        )
        if not heat_df.empty:
            heat_df["WeekLabel2"] = heat_df["Date"].dt.strftime("Wk %d %b")
            pivot = (
                heat_df.groupby(["DayNum", "DayOfWeek", "WeekLabel2"])["Amount"]
                .sum().reset_index()
                .pivot_table(index="DayOfWeek", columns="WeekLabel2",
                             values="Amount", fill_value=0)
            )
            day_order = ["Monday","Tuesday","Wednesday","Thursday",
                         "Friday","Saturday","Sunday"]
            pivot = pivot.reindex([d for d in day_order if d in pivot.index])

            fig_heat = go.Figure(go.Heatmap(
                z=pivot.values,
                x=pivot.columns.tolist(),
                y=pivot.index.tolist(),
                colorscale=[
                    [0,   "#1e2130"],
                    [0.3, "#775dd0"],
                    [0.7, "#feb019"],
                    [1.0, "#ff4560"],
                ],
                hovertemplate=(
                    "<b>%{y}</b> — %{x}<br>"
                    "Spent: RM %{z:,.2f}<extra></extra>"
                ),
                colorbar=dict(
                    tickprefix="RM ",
                    tickfont=dict(color="#8899aa"),
                    outlinewidth=0,
                ),
            ))
            fig_heat.update_layout(
                **DARK,
                title=dict(text="Spending by Day (darker = more spending)",
                           font=dict(size=13, color="#c8d6e5")),
                xaxis=dict(tickangle=-25, tickfont=dict(size=9)),
                height=380,
            )
            st.plotly_chart(fig_heat, use_container_width=True)
        else:
            st.info("No expense data to build heatmap.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 3: Stacked area — weekly spending by category ──────────────
    st.markdown(
        '<div class="section-header-week">Weekly Spending by Category (Stacked Area)</div>',
        unsafe_allow_html=True,
    )
    cat_week = (
        wdf[wdf["Type"] == "Expense"].copy()
        .assign(Amount=lambda x: x["Amount"].abs())
        .groupby(["Week", "Category"])["Amount"].sum()
        .reset_index()
        .sort_values("Week")
    )
    cat_week["WeekLabel"] = cat_week["Week"].dt.strftime("W%W %d %b")
    if not cat_week.empty:
        cats_present = cat_week.groupby("Category")["Amount"].sum().sort_values(ascending=False).index.tolist()
        fig_area = go.Figure()
        for i, cat in enumerate(cats_present):
            cdf = cat_week[cat_week["Category"] == cat]
            fig_area.add_trace(go.Scatter(
                x=cdf["WeekLabel"], y=cdf["Amount"],
                name=cat,
                mode="lines",
                stackgroup="one",
                fillcolor=f"rgba({','.join(str(int(c)) for c in px.colors.hex_to_rgb(PAL[i % len(PAL)]))},0.7)",
                line=dict(color=PAL[i % len(PAL)], width=0.5),
                hovertemplate=(
                    f"<b>{cat}</b><br>Week: %{{x}}"
                    "<br>RM %{y:,.2f}<extra></extra>"
                ),
            ))
        fig_area.update_layout(
            **DARK,
            title=dict(text="How Each Category Evolves Week by Week",
                       font=dict(size=14, color="#c8d6e5")),
            xaxis=dict(tickangle=-20, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
            legend=dict(orientation="h", y=-0.25, bgcolor="rgba(0,0,0,0)",
                        font=dict(size=11)),
            height=420,
        )
        st.plotly_chart(fig_area, use_container_width=True)
    else:
        st.info("No expense data to display.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 4: Week-over-week delta bar ────────────────────────────────
    st.markdown(
        '<div class="section-header-week">Week-over-Week Spending Change</div>',
        unsafe_allow_html=True,
    )
    if len(weekly) >= 2:
        wow = weekly[["WeekLabel", "Expense"]].copy()
        wow["Delta"]  = wow["Expense"].diff()
        wow["DeltaPct"] = (wow["Expense"].pct_change() * 100).round(1)
        wow = wow.dropna()

        wow_colors = ["#00e396" if v <= 0 else "#ff4560" for v in wow["Delta"]]
        fig_wow = go.Figure(go.Bar(
            x=wow["WeekLabel"],
            y=wow["Delta"],
            marker_color=wow_colors,
            text=[
                f"{'▲' if v > 0 else '▼'} {abs(v):,.0f} ({p:+.1f}%)"
                for v, p in zip(wow["Delta"], wow["DeltaPct"])
            ],
            textposition="outside",
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Change vs prior week: RM %{y:,.2f}<extra></extra>"
            ),
        ))
        fig_wow.add_hline(
            y=0, line=dict(color="rgba(255,255,255,0.2)", dash="dot", width=1),
        )
        fig_wow.update_layout(
            **DARK,
            title=dict(
                text="Green = spent less than previous week | Red = spent more",
                font=dict(size=13, color="#c8d6e5"),
            ),
            xaxis=dict(tickangle=-20, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
            height=360,
        )
        st.plotly_chart(fig_wow, use_container_width=True)
    else:
        st.info("Need at least 2 weeks of data to show week-over-week changes.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 5: Weekly transaction table drill-down ─────────────────────
    st.markdown(
        '<div class="section-header-week">Drill-Down by Week</div>',
        unsafe_allow_html=True,
    )
    week_options = sorted(wdf["WeekLabel"].unique().tolist())
    if week_options:
        sel_week = st.selectbox("Select a week to inspect:", week_options)
        week_detail = wdf[wdf["WeekLabel"] == sel_week].copy()

        d1, d2, d3 = st.columns(3)
        w_inc = week_detail[week_detail["Type"] == "Income"]["Amount"].clip(lower=0).sum()
        w_reim = week_detail[week_detail["Type"] == "Reimbursement"]["Amount"].clip(lower=0).sum()
        w_exp = week_detail[week_detail["Type"] == "Expense"]["Amount"].abs().sum()
        w_ext = week_detail[week_detail["Type"] == "External Transfer"]
        w_ext_in = w_ext.loc[w_ext["Amount"] > 0, "Amount"].sum()
        w_ext_out = w_ext.loc[w_ext["Amount"] < 0, "Amount"].abs().sum()
        w_inv = week_detail[week_detail["Type"] == "Investment"]["Amount"].abs().sum()
        w_net = w_inc + w_reim + w_ext_in - w_exp - w_ext_out - w_inv
        nl    = "Surplus" if w_net >= 0 else "Deficit"

        d1.metric("Income", f"RM {w_inc:,.2f}")
        d2.metric("Actual expenses", f"RM {w_exp:,.2f}")
        d3.metric("Overall surplus", f"RM {w_net:,.2f}", delta=f"{nl}")
        st.caption(f"Weekly calculation also accounts for reimbursements (RM {w_reim:,.2f}), transfers in (RM {w_ext_in:,.2f}), transfers out (RM {w_ext_out:,.2f}) and investments (RM {w_inv:,.2f}). Own-account transfers are excluded.")

        col_det1, col_det2 = st.columns([2, 1])
        with col_det1:
            st.dataframe(
                week_detail[["Date","Description","Amount","Type","Category"]]
                .sort_values("Date"),
                use_container_width=True, height=300,
            )
        with col_det2:
            wd_exp = week_detail[week_detail["Type"] == "Expense"].copy()
            wd_exp["Amount"] = wd_exp["Amount"].abs()
            wd_cat = wd_exp.groupby("Category")["Amount"].sum().reset_index()
            if not wd_cat.empty:
                fig_dw = px.pie(
                    wd_cat, values="Amount", names="Category",
                    hole=0.5, color_discrete_sequence=PAL,
                    title="This Week's Spending",
                )
                fig_dw.update_layout(**DARK, height=300)
                st.plotly_chart(fig_dw, use_container_width=True)
            else:
                st.info("No expense history available for the selected range.")
