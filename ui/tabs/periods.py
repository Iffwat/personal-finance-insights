"""Periods page: name stretches of months and compare the money in them."""
import pandas as pd
import streamlit as st

from analysis.periods import clean_period, compare
from storage.database import delete_period, load_claims, load_periods, save_period
from ui.common import rm


def month_range(start, end):
    """"Apr – Sep 2026", with both years when they differ."""
    if start == end:
        return start.strftime("%b %Y")
    first = start.strftime("%b" if start.year == end.year else "%b %Y")
    return f"{first} – {end.strftime('%b %Y')}"


def _month_options(clean_df, periods):
    """Months to choose from: three years back to next year, widened to fit."""
    today = pd.Timestamp.today()
    years = {today.year - 3, today.year + 1}
    years.update(int(text[:4]) for p in periods for text in (p["start"], p["end"]))
    if not clean_df.empty:
        years.update(int(y) for y in clean_df["Date"].dropna().dt.year)
    return list(pd.period_range(f"{min(years)}-01", f"{max(years)}-12", freq="M"))


def _month_pickers(key, options, start, end):
    left, right = st.columns(2)
    first = left.selectbox("From", options, index=options.index(start),
                           format_func=lambda m: m.strftime("%B %Y"), key=f"{key}_start")
    last = right.selectbox("Until (included)", options, index=options.index(end),
                           format_func=lambda m: m.strftime("%B %Y"), key=f"{key}_end")
    return first, last


def _save(name, start, end, period_id=None):
    try:
        period = clean_period(name, start, end)
    except ValueError as exc:
        st.error(str(exc))
        return
    save_period(period, period_id)
    st.session_state["period_notice"] = f"Saved {period['name']}."
    st.rerun()


def render(*, clean_df):
    st.caption(
        'Give a stretch of months a name, such as "Internship" or "Part time". Everything dated '
        "in those months belongs to it, so there is nothing to tag one by one. Periods may "
        "overlap. Year Wrapped compares them."
    )
    if notice := st.session_state.pop("period_notice", None):
        st.success(notice)
    periods = load_periods()
    options = _month_options(clean_df, periods)
    latest = pd.Timestamp.today() if clean_df.empty else clean_df["Date"].max()
    latest = latest.to_period("M")

    with st.form("period_new", clear_on_submit=True):
        name = st.text_input("Name", placeholder="e.g. Internship and part time")
        start, end = _month_pickers("period_new", options, latest, latest)
        if st.form_submit_button("Add period", type="primary"):
            _save(name, start, end)

    if not periods:
        st.info("No periods yet. Add one above.")
        return

    claims = load_claims()
    claimed = claims.loc[claims["status"] != "rejected", "tx_hash"]
    results = compare(clean_df, periods, claimed) if not clean_df.empty else []
    if any(r["with_data"] for r in results):
        _table(results)
    named = sorted(periods, key=lambda p: (p["start"], p["end"], p["name"]))
    for period in named:
        _card(period, options, clean_df, claimed)


def _table(results):
    st.markdown('<div class="section-header">Side by side, per month</div>', unsafe_allow_html=True)
    money = st.column_config.NumberColumn(format="%.2f")
    st.dataframe(
        pd.DataFrame([{
            "Period": r["name"],
            "Months with statements": r["with_data"],
            "Money in": r["income_month"],
            "Spent": r["spent_month"],
            "Kept": r["kept_month"],
        } for r in results]),
        hide_index=True, width="stretch",
        column_config={"Money in": money, "Spent": money, "Kept": money},
    )
    st.caption("RM a month, averaged over the months that have statements. Own-account moves, "
               "investments and work claims are not counted as spending; money sent to other "
               "people comes off what you kept.")


def _figures(totals):
    """The period's totals as tiles; unlike st.metric, they do not cut amounts off."""
    figures = [("Money in", totals["income"], "positive"), ("Spent", totals["spent"], "negative")]
    if totals["sent"]:
        figures.append(("Sent to others", totals["sent"], "neutral"))
    figures.append(("Kept", totals["kept"], "savings" if totals["kept"] >= 0 else "negative"))
    tiles = "".join(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value {colour}">{rm(value)}</div></div>'
        for label, value, colour in figures
    )
    st.markdown(f'<div class="kpi-grid">{tiles}</div>', unsafe_allow_html=True)


def _card(period, options, clean_df, claimed):
    key = f"period_{period['id']}"
    start, end = pd.Period(period["start"], freq="M"), pd.Period(period["end"], freq="M")
    with st.container(border=True):
        st.subheader(period["name"])
        results = compare(clean_df, [period], claimed) if not clean_df.empty else []
        totals = results[0] if results else {"with_data": 0, "months": (end - start).n + 1}
        st.caption(f"{month_range(start, end)} · statements for {totals['with_data']} of "
                   f"{totals['months']} month{'s' if totals['months'] != 1 else ''}")
        if totals["with_data"]:
            _figures(totals)
        with st.expander("Change or delete"):
            name = st.text_input("Name", value=period["name"], key=f"{key}_name")
            first, last = _month_pickers(key, options, start, end)
            save, remove = st.columns([4, 1])
            if save.button("Save changes", key=f"{key}_save", type="primary"):
                _save(name, first, last, period["id"])
            if remove.button("Delete", key=f"{key}_delete"):
                delete_period(period["id"])
                st.rerun()
