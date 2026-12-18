"""Monthly Trends tab."""
import calendar as _cal
import plotly.graph_objects as go
import streamlit as st

from ui.theme import DARK


def render(*, clean_df):

    # Use the full DB data (clean_df) so trends are unaffected by date-range filter
    mdf = clean_df.copy()

    if "year" not in mdf.columns or "month" not in mdf.columns:
        st.warning("Month/year metadata not found. Re-import statements to see this tab.")
        st.stop()

    # Build per-month aggregates. Internal Tabung transfers are netted
    # separately; withdrawals are not counted as new income.
    inc_m = (mdf[mdf["Type"] == "Income"]
             .groupby(["year", "month"])["Amount"].sum()
             .reset_index().rename(columns={"Amount": "Income"}))
    reim_m = (mdf[mdf["Type"] == "Reimbursement"]
              .groupby(["year", "month"])["Amount"].sum()
              .reset_index().rename(columns={"Amount": "Reimbursements"}))
    exp_m = (mdf[mdf["Type"] == "Expense"].copy()
             .assign(Amount=lambda x: x["Amount"].abs())
             .groupby(["year", "month"])["Amount"].sum()
             .reset_index().rename(columns={"Amount": "Expense"}))
    ext_in_m = (mdf[(mdf["Type"] == "External Transfer") & (mdf["Amount"] > 0)]
                .groupby(["year", "month"])["Amount"].sum()
                .reset_index().rename(columns={"Amount": "TransfersIn"}))
    ext_out_m = (mdf[(mdf["Type"] == "External Transfer") & (mdf["Amount"] < 0)].copy()
                 .assign(Amount=lambda x: x["Amount"].abs())
                 .groupby(["year", "month"])["Amount"].sum()
                 .reset_index().rename(columns={"Amount": "TransfersOut"}))
    inv_m = (mdf[mdf["Type"] == "Investment"].copy()
             .assign(Amount=lambda x: x["Amount"].abs())
             .groupby(["year", "month"])["Amount"].sum()
             .reset_index().rename(columns={"Amount": "Investments"}))
    tabung_m = (mdf[(mdf["Type"] == "Internal Transfer") & (mdf["Category"].isin(["Savings / Tabung", "Tabung Withdrawal"]))]
                .groupby(["year", "month"])["Amount"].sum()
                .reset_index())
    other_internal_m = (mdf[(mdf["Type"] == "Internal Transfer") & (~mdf["Category"].isin(["Savings / Tabung", "Tabung Withdrawal"]))]
                        .groupby(["year", "month"])["Amount"].sum()
                        .reset_index())
    other_internal_m["OtherInternalNet"] = -other_internal_m["Amount"]
    other_internal_m = other_internal_m[["year", "month", "OtherInternalNet"]]
    tabung_m["TabungNet"] = -tabung_m["Amount"]
    tabung_m = tabung_m[["year", "month", "TabungNet"]]

    monthly = inc_m
    for part in [reim_m, exp_m, ext_in_m, ext_out_m, inv_m, tabung_m, other_internal_m]:
        monthly = monthly.merge(part, on=["year", "month"], how="outer")
    monthly = monthly.fillna(0).sort_values(["year", "month"])
    monthly["MonthLabel"] = monthly.apply(
        lambda r: f"{_cal.month_abbr[int(r['month'])]} {int(r['year'])}", axis=1
    )
    # TabungNet is positive when more was deposited than withdrawn.
    monthly["Savings"] = monthly["TabungNet"]
    monthly["Net"] = (
        monthly["Income"] + monthly["Reimbursements"] + monthly["TransfersIn"]
        - monthly["Expense"] - monthly["TransfersOut"] - monthly["Investments"]
    )
    monthly["SavingsRate"] = (
        (monthly["Income"] - monthly["Expense"] - monthly["TransfersOut"])
        / monthly["Income"].replace(0, float("nan")) * 100
    ).fillna(0).round(1)
    monthly["Expense_Roll3"] = monthly["Expense"].rolling(3, min_periods=1).mean()
    monthly["Expense_MoM"] = monthly["Expense"].diff()
    monthly["Expense_MoMPct"] = (monthly["Expense"].pct_change() * 100).round(1)

    num_months = len(monthly)

    # ── Monthly KPI strip ────────────────────────────────────────────────────
    avg_m_exp = monthly["Expense"].mean()
    ytd_inc   = monthly["Income"].sum()
    ytd_exp   = monthly["Expense"].sum()
    ytd_sav   = monthly["Savings"].sum()
    ytd_net   = monthly["Net"].sum()

    st.markdown(
        f"""
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-icon">Months</div>
            <div class="kpi-label">Months on Record</div>
            <div class="kpi-value neutral">{num_months}</div>
            <div class="kpi-sub neutral">Total periods</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">YTD In</div>
            <div class="kpi-label">Total Income</div>
            <div class="kpi-value positive">RM {ytd_inc:,.2f}</div>
            <div class="kpi-sub positive">All months</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">YTD Out</div>
            <div class="kpi-label">Total Expenses</div>
            <div class="kpi-value negative">RM {ytd_exp:,.2f}</div>
            <div class="kpi-sub negative">All months</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Saved</div>
            <div class="kpi-label">Net Tabung Movement</div>
            <div class="kpi-value savings">RM {ytd_sav:,.2f}</div>
            <div class="kpi-sub savings">Net deposits after withdrawals</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Net</div>
            <div class="kpi-label">Net Total</div>
            <div class="kpi-value {'positive' if ytd_net >= 0 else 'negative'}">RM {ytd_net:,.2f}</div>
            <div class="kpi-sub {'positive' if ytd_net >= 0 else 'negative'}">{'Surplus' if ytd_net >= 0 else 'Deficit'}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-icon">Avg/mo</div>
            <div class="kpi-label">Avg Monthly Spend</div>
            <div class="kpi-value neutral">RM {avg_m_exp:,.2f}</div>
            <div class="kpi-sub neutral">Per month</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 1: Grouped monthly bar chart ──────────────────────────────────
    st.markdown(
        '<div class="section-header-week">Monthly Income, Expenses & Net Tabung Movement</div>',
        unsafe_allow_html=True,
    )
    fig_mb = go.Figure()
    fig_mb.add_trace(go.Bar(
        x=monthly["MonthLabel"], y=monthly["Income"],
        name="Income", marker_color="#00e396",
        hovertemplate="<b>%{x}</b><br>Income: RM %{y:,.2f}<extra></extra>",
    ))
    fig_mb.add_trace(go.Bar(
        x=monthly["MonthLabel"], y=monthly["Expense"],
        name="Expense", marker_color="#ff4560",
        hovertemplate="<b>%{x}</b><br>Expense: RM %{y:,.2f}<extra></extra>",
    ))
    fig_mb.add_trace(go.Bar(
        x=monthly["MonthLabel"], y=monthly["Savings"],
        name="Net Tabung Movement", marker_color="#00b4d8",
        hovertemplate="<b>%{x}</b><br>Net Tabung movement: RM %{y:,.2f}<extra></extra>",
    ))
    fig_mb.update_layout(
        **DARK,
        barmode="group",
        title=dict(text="Month-by-Month Breakdown", font=dict(size=14, color="#c8d6e5")),
        xaxis=dict(tickangle=-30, gridcolor="rgba(255,255,255,0.04)"),
        yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
        legend=dict(orientation="h", y=1.1, bgcolor="rgba(0,0,0,0)"),
        bargap=0.25, bargroupgap=0.05, height=400,
    )
    st.plotly_chart(fig_mb, use_container_width=True)

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 2: Expense trend + rolling 3-month average ────────────────────
    col_m1, col_m2 = st.columns(2)

    with col_m1:
        st.markdown(
            '<div class="section-header-week">Expense Trend + 3-Month Rolling Avg</div>',
            unsafe_allow_html=True,
        )
        fig_roll = go.Figure()
        fig_roll.add_trace(go.Bar(
            x=monthly["MonthLabel"], y=monthly["Expense"],
            name="Monthly Expense",
            marker=dict(color="rgba(255,69,96,0.4)", line=dict(width=0)),
            hovertemplate="<b>%{x}</b><br>Expense: RM %{y:,.2f}<extra></extra>",
        ))
        fig_roll.add_trace(go.Scatter(
            x=monthly["MonthLabel"], y=monthly["Expense_Roll3"],
            name="3-Month Avg",
            mode="lines+markers",
            line=dict(color="#feb019", width=2.5),
            marker=dict(size=7, color="#feb019", line=dict(color="#1e2130", width=2)),
            hovertemplate="<b>%{x}</b><br>3M Avg: RM %{y:,.2f}<extra></extra>",
        ))
        fig_roll.update_layout(
            **DARK,
            title=dict(text="Is your spending trending up or down?",
                       font=dict(size=13, color="#c8d6e5")),
            xaxis=dict(tickangle=-30, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
            legend=dict(orientation="h", y=1.1, bgcolor="rgba(0,0,0,0)"),
            height=370,
        )
        st.plotly_chart(fig_roll, use_container_width=True)

    with col_m2:
        st.markdown(
            '<div class="section-header-week">Monthly Personal Savings Rate</div>',
            unsafe_allow_html=True,
        )
        sr_colors = [
            "#00e396" if v >= 20 else ("#feb019" if v >= 5 else "#ff4560")
            for v in monthly["SavingsRate"]
        ]
        fig_sr = go.Figure()
        fig_sr.add_trace(go.Bar(
            x=monthly["MonthLabel"], y=monthly["SavingsRate"],
            name="Savings Rate",
            marker=dict(color=sr_colors, line=dict(width=0)),
            text=[f"{v:.1f}%" for v in monthly["SavingsRate"]],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>Savings Rate: %{y:.1f}%<extra></extra>",
        ))
        fig_sr.add_hline(
            y=20,
            line=dict(color="rgba(255,255,255,0.3)", dash="dash", width=1.5),
            annotation_text="20% target",
            annotation_font=dict(color="#8899aa", size=11),
        )
        fig_sr.update_layout(
            **DARK,
            title=dict(text="Savings rate after expenses and external transfers | Red includes deficits",
                       font=dict(size=12, color="#c8d6e5")),
            xaxis=dict(tickangle=-30, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(ticksuffix="%", gridcolor="rgba(255,255,255,0.06)", range=[min(monthly["SavingsRate"].min() * 1.1, 0), max(monthly["SavingsRate"].max() * 1.3, 30)]),
            showlegend=False, height=370,
        )
        st.plotly_chart(fig_sr, use_container_width=True)

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 3: Month-over-Month spending delta ─────────────────────────────
    st.markdown(
        '<div class="section-header-week">Month-over-Month Expense Change</div>',
        unsafe_allow_html=True,
    )
    if len(monthly) >= 2:
        mom = monthly.dropna(subset=["Expense_MoM"]).copy()
        mom_colors = ["#00e396" if v <= 0 else "#ff4560" for v in mom["Expense_MoM"]]
        fig_mom = go.Figure(go.Bar(
            x=mom["MonthLabel"],
            y=mom["Expense_MoM"],
            marker_color=mom_colors,
            text=[
                f"{'▲' if v > 0 else '▼'} RM {abs(v):,.0f} ({p:+.1f}%)"
                for v, p in zip(mom["Expense_MoM"], mom["Expense_MoMPct"])
            ],
            textposition="outside",
            hovertemplate=(
                "<b>%{x}</b><br>Change vs prior month: RM %{y:,.2f}<extra></extra>"
            ),
        ))
        fig_mom.add_hline(
            y=0, line=dict(color="rgba(255,255,255,0.2)", dash="dot", width=1),
        )
        fig_mom.update_layout(
            **DARK,
            title=dict(
                text="Green = spent less than previous month | Red = spent more",
                font=dict(size=13, color="#c8d6e5"),
            ),
            xaxis=dict(tickangle=-30, gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(tickprefix="RM ", gridcolor="rgba(255,255,255,0.06)"),
            height=360,
        )
        st.plotly_chart(fig_mom, use_container_width=True)
    else:
        st.info("Import at least 2 months of statements to see month-over-month changes.")

    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)

    # ── VISUAL 4: Monthly summary table ──────────────────────────────────────
    st.markdown(
        '<div class="section-header-week">Full Monthly Summary Table</div>',
        unsafe_allow_html=True,
    )
    display_monthly = monthly[[
        "MonthLabel", "Income", "Reimbursements", "TransfersIn", "Expense",
        "TransfersOut", "Investments", "TabungNet", "OtherInternalNet", "Net", "SavingsRate"
    ]].copy()
    display_monthly = display_monthly.rename(columns={
        "MonthLabel": "Month",
        "Income": "Income (RM)",
        "Reimbursements": "Reimbursements (RM)",
        "TransfersIn": "Transfers In (RM)",
        "Expense": "Actual Expenses (RM)",
        "TransfersOut": "Transfers Out (RM)",
        "Investments": "Investments (RM)",
        "TabungNet": "Net Tabung Movement (RM)",
        "OtherInternalNet": "Other Own-Account Movement (RM)",
        "Net": "Overall Surplus (RM)",
        "SavingsRate": "Personal Savings Rate (%)",
    })
    for col in [
        "Income (RM)", "Reimbursements (RM)", "Transfers In (RM)",
        "Actual Expenses (RM)", "Transfers Out (RM)", "Investments (RM)",
        "Net Tabung Movement (RM)", "Other Own-Account Movement (RM)", "Overall Surplus (RM)"
    ]:
        display_monthly[col] = display_monthly[col].map(lambda v: f"RM {v:,.2f}")
    display_monthly["Personal Savings Rate (%)"] = display_monthly["Personal Savings Rate (%)"].map(
        lambda v: f"{v:.1f}%"
    )
    st.dataframe(display_monthly.set_index("Month"), use_container_width=True)
