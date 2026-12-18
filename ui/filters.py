"""Sidebar filters that keep their values when you switch pages.

Streamlit forgets a widget's value when a page that doesn't draw it runs, so
keep_state() re-assigns the filter keys on every run. Widgets are created
without default values (the defaults go into session state first), and the
stored values are checked against the current data each run: a year that is
no longer there is dropped, and a newly imported one is added.
"""
import calendar as _cal

import streamlit as st

from analysis.filters import apply_filters
from ui.i18n import t

KEYS = ("flt_years", "flt_months", "flt_types", "flt_cats", "flt_dates", "flt_kw", "flt_amount")


def keep_state():
    for key in KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def reset():
    for key in KEYS + tuple(f"_seen_{k}" for k in KEYS):
        st.session_state.pop(key, None)


def _sync_choice(key, options):
    """Keep a multiselect's stored selection valid for the current options."""
    seen_key = f"_seen_{key}"
    if key not in st.session_state:
        st.session_state[key] = list(options)
    else:
        seen = set(st.session_state.get(seen_key, options))
        current = [v for v in st.session_state[key] if v in options]
        st.session_state[key] = current + [v for v in options if v not in seen and v not in current]
    st.session_state[seen_key] = list(options)


def _sync_range(key, low, high):
    """Clamp a stored (low, high) range; widen it if it covered everything."""
    seen_key = f"_seen_{key}"
    stored = st.session_state.get(key)
    seen = st.session_state.get(seen_key)
    if not isinstance(stored, (tuple, list)) or len(stored) != 2 or tuple(stored) == tuple(seen or ()):
        st.session_state[key] = (low, high)
    else:
        start = min(max(stored[0], low), high)
        end = max(min(stored[1], high), start)
        st.session_state[key] = (start, end)
    st.session_state[seen_key] = (low, high)


def render(clean_df):
    """Draw the filters in the sidebar and return the filtered frame."""
    years = sorted(clean_df["year"].dropna().unique().astype(int).tolist(), reverse=True)
    months = sorted(clean_df["month"].dropna().unique().astype(int).tolist())
    types = sorted(clean_df["Type"].dropna().unique().tolist())
    cats = sorted(clean_df["Category"].dropna().unique().tolist())
    has_dates = clean_df["Date"].notna().any()

    with st.sidebar:
        top_l, top_r = st.columns([3, 2], vertical_alignment="center")
        top_l.markdown(f"### {t('filters')}")
        top_r.button(t("f_reset"), on_click=reset, key="flt_reset_btn", type="tertiary")

        _sync_choice("flt_years", years)
        st.multiselect(t("f_year"), years, key="flt_years")
        _sync_choice("flt_months", months)
        st.multiselect(t("f_month"), months, key="flt_months",
                       format_func=lambda m: _cal.month_name[m])

        date_range = None
        if has_dates:
            first, last = clean_df["Date"].min().date(), clean_df["Date"].max().date()
            _sync_range("flt_dates", first, last)
            picked = st.date_input(t("f_dates"), min_value=first, max_value=last, key="flt_dates")
            if isinstance(picked, (tuple, list)) and len(picked) == 2:
                date_range = tuple(picked)
            else:
                date_range = (first, last)

        _sync_choice("flt_types", types)
        st.multiselect(t("f_type"), types, key="flt_types")
        _sync_choice("flt_cats", cats)
        st.multiselect(t("f_category"), cats, key="flt_cats")
        st.text_input(t("f_search"), placeholder="e.g. Grab, TNB, FUND", key="flt_kw")

        amounts = clean_df["Amount"].abs()
        low, high = float(amounts.min()), float(amounts.max())
        if low < high:
            _sync_range("flt_amount", low, high)
            amount_range = st.slider(t("f_amount"), min_value=low, max_value=high,
                                     step=1.0, key="flt_amount")
        else:
            amount_range = (low, high)

    return apply_filters(
        clean_df,
        years=st.session_state["flt_years"],
        months=st.session_state["flt_months"],
        date_range=date_range,
        types=st.session_state["flt_types"],
        categories=st.session_state["flt_cats"],
        keyword=st.session_state.get("flt_kw", ""),
        amount_range=amount_range,
    )
