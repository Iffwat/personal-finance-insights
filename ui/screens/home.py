"""Home: one screen answering "how am I doing this month?"."""
import pandas as pd
import streamlit as st

from analysis.budgets import STATUS_AT_RISK, STATUS_OVER, cycle_status, month_status
from analysis.claims import claim_table, claims_overview, reimbursement_payments
from analysis.insights import goal_progress
from analysis.tax import load_reliefs, relief_summary, tax_candidates, tax_years
from storage.database import load_budgets, load_claims, load_goals, load_tax_tags
from ui.common import rm, scope_note
from ui.i18n import t
from ui.period import current_forecast, cycle_note, period_label

BILL_WINDOW_DAYS = 14


def render(*, clean_df, pages, recurring, today=None):
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    first, last = clean_df["Date"].min(), clean_df["Date"].max()
    st.markdown(
        f'<span class="muted-note">{t("home_period", start=f"{first:%d %b %Y}", end=f"{last:%d %b %Y}", n=f"{len(clean_df):,}")}</span>',
        unsafe_allow_html=True,
    )
    scope_note("all")
    _this_month(clean_df, pages)

    left, right = st.columns(2)
    with left:
        _budgets(clean_df, pages)
        _claims(clean_df, pages)
    with right:
        _bills(recurring, today, pages)
        _tax(clean_df, pages)
    _goals(clean_df, pages)


def _card(name, icon, title, page, page_title):
    """A bordered card; its colour comes from the CSS class st-key-card_<name>."""
    box = st.container(border=True, key=f"card_{name}")
    box.markdown(f'<div class="card-title"><span class="card-icon">{icon}</span>{title}</div>',
                 unsafe_allow_html=True)
    return box, lambda: box.page_link(page, label=t("open", page=page_title), icon=":material/arrow_forward:")


def _tile(icon, label, value, css, sub):
    return (f'<div class="kpi-card"><div class="kpi-icon">{icon} {label}</div>'
            f'<div class="kpi-value {css}">{value}</div><div class="kpi-sub">{sub}</div></div>')


def _this_month(clean_df, pages):
    forecast = current_forecast(clean_df)
    if not forecast:
        return
    st.subheader(period_label(forecast))
    if "start" in forecast:
        st.caption(cycle_note(forecast))
    complete = forecast["fraction"] >= 1
    net = forecast["projected_net"]
    cycle = "_cycle" if "start" in forecast else ""
    tiles = [
        _tile("💰", t("home_in"), rm(forecast["income"], 0), "positive", t("home_in_sub")),
        _tile("🛒", t("home_out_total") if complete else t("home_out"), rm(forecast["spent"], 0),
              "negative", t("home_out_sub")),
        _tile("📊", t("home_complete" + cycle) if complete else t("home_projected" + cycle), rm(net, 0),
              "neutral" if net >= 0 else "negative",
              t("home_net_sub") if complete else t("home_net_sub_projected")),
    ]
    st.markdown(f'<div class="kpi-grid">{"".join(tiles)}</div>', unsafe_allow_html=True)
    st.page_link(pages["insights"], label=t("open", page=t("page_insights")), icon=":material/arrow_forward:")


def _budgets(clean_df, pages):
    box, link = _card("budgets", "🎯", t("home_budgets"), pages["budgets"], t("page_budgets"))
    budgets = load_budgets()
    expenses = clean_df[clean_df["Type"] == "Expense"].copy()
    if not any(v > 0 for v in budgets.values()) or expenses.empty:
        box.caption(t("home_budgets_none"))
    else:
        expenses["Amount"] = expenses["Amount"].abs()
        latest = expenses["Date"].max()
        forecast = current_forecast(clean_df)
        if "start" in forecast:
            status = cycle_status(expenses, budgets, forecast["start"], forecast["end"], forecast["as_of"])
        else:
            status = month_status(expenses, budgets, latest.year, latest.month)
        over = status.loc[status["Status"] == STATUS_OVER, "Category"].tolist()
        risk = status.loc[status["Status"] == STATUS_AT_RISK, "Category"].tolist()
        if over:
            box.error(t("home_over", cats=", ".join(over)))
        if risk:
            box.warning(t("home_risk", cats=", ".join(risk)))
        if not over and not risk:
            box.success(t("home_budgets_ok"))
    link()


def _bills(recurring, today, pages):
    box, link = _card("bills", "📅", t("home_bills"), pages["recurring"], t("page_recurring"))
    upcoming = recurring.dropna(subset=["Next Expected"]) if not recurring.empty else recurring
    if not upcoming.empty:
        due = pd.to_datetime(upcoming["Next Expected"])
        upcoming = upcoming[(due >= today) & (due <= today + pd.Timedelta(days=BILL_WINDOW_DAYS))]
    if upcoming.empty:
        box.caption(t("home_bills_none"))
    else:
        upcoming = upcoming.sort_values("Next Expected")
        lines = [
            f"- {pd.Timestamp(r['Next Expected']):%d %b} · {r['Merchant']} · {rm(abs(r['Last Amount']))}"
            for _, r in upcoming.iterrows()
        ]
        box.markdown("\n".join(lines))
    link()


def _claims(clean_df, pages):
    box, link = _card("claims", "💼", t("home_claims"), pages["claims"], t("page_claims"))
    table = claim_table(clean_df, load_claims())
    stats = claims_overview(table, reimbursement_payments(clean_df, table))
    if stats["unpaid_count"]:
        box.markdown(t("home_claims_owed", amount=f"{stats['outstanding']:,.2f}", days=stats["oldest_days"]))
    else:
        box.caption(t("home_claims_none"))
    link()


def _tax(clean_df, pages):
    years = tax_years(clean_df)
    if not years:
        return
    _, reliefs = load_reliefs()
    claimed = load_claims()["tx_hash"]
    summary = relief_summary(tax_candidates(clean_df, years[0], reliefs, load_tax_tags(), claimed), reliefs)
    box, link = _card("tax", "🧾", t("home_tax", year=years[0]), pages["tax"], t("page_tax"))
    box.markdown(t("home_tax_status", amount=f"{summary['Claimable'].sum():,.2f}",
                   n=int(summary["Items to review"].sum())))
    link()


def _goals(clean_df, pages):
    box, link = _card("goals", "🏁", t("home_goals"), pages["goals"], t("page_goals"))
    goals = load_goals()
    if goals.empty:
        box.caption(t("home_goals_none"))
    for _, goal in goals.head(4).iterrows():
        progress = goal_progress(goal, clean_df)
        box.progress(progress["percent"] / 100,
                     text=f"{goal['name']} · {progress['percent']:.0f}% · {progress['status']}")
    link()
