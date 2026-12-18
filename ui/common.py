"""Small UI building blocks shared by the pages."""
import streamlit as st

from ui.i18n import t


def metric_grid(items, per_row=2):
    """Show (label, value[, help]) metrics, `per_row` to a row.

    Two per row keeps RM amounts readable in a narrow window; long rows of
    four or five metrics get cut off ("RM 3...").
    """
    items = list(items)
    for start in range(0, len(items), per_row):
        cols = st.columns(per_row)
        for col, item in zip(cols, items[start:start + per_row]):
            label, value, *rest = item
            col.metric(label, value, help=rest[0] if rest else None)


def scope_note(kind="all", **values):
    """A small badge saying which data a page uses."""
    text = t("scope_all") if kind == "all" else t("scope_filtered", **values)
    st.markdown(f'<span class="scope-badge">{text}</span>', unsafe_allow_html=True)


def empty_state(message, page=None, label=None, icon="➡️"):
    """An info message with a link to the page that fixes it."""
    st.info(message)
    if page is not None:
        st.page_link(page, label=label, icon=icon)


def rm(value, decimals=2):
    return f"RM {value:,.{decimals}f}"
