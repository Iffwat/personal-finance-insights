"""Manage data page: settings, imported statements, backup and delete-all."""
import calendar as _cal
import datetime as _dt

import streamlit as st

from storage import database
from storage.database import (
    backup_bytes, delete_all_data, delete_statement, find_duplicate_statements,
    get_owner_names, list_statements, restore_backup, set_owner_names,
)


def render():
    if notice := st.session_state.pop("data_notice", None):
        st.success(notice)
    settings_tab, statements_tab, backup_tab = st.tabs(["Settings", "Statements", "Backup & delete"])
    with settings_tab:
        _settings()
    with statements_tab:
        _statements()
    with backup_tab:
        _backup()


def _settings():
    owner_names = get_owner_names()
    names_text = st.text_area(
        "Your name(s) as shown on statements",
        value="\n".join(owner_names),
        help=(
            "One per line, e.g. the truncated name your bank prints on transfers "
            "between your own accounts. Matching transfers are treated as internal, "
            "not income or spending."
        ),
        placeholder="e.g. AHMAD BIN ALI",
    )
    if not owner_names:
        st.caption("Not set yet: transfers to your own accounts may be counted as spending.")
    if st.button("Save settings", type="primary"):
        set_owner_names(names_text.splitlines())
        st.session_state["data_notice"] = "Settings saved."
        st.rerun()


def _statements():
    dupes = find_duplicate_statements()
    if not dupes.empty:
        st.warning(
            "Some statements share transactions with another statement (usually the "
            "same PDF imported under two months). These rows are counted twice. "
            "Delete the wrong copy:"
        )
        for _, row in dupes.iterrows():
            st.markdown(
                f"- **{_cal.month_abbr[int(row['month'])]} {int(row['year'])}** "
                f"`{str(row['filename']).split('::')[0]}`: "
                f"{int(row['duplicate_rows'])}/{int(row['total_rows'])} rows also in "
                f"`{row['also_in']}`"
            )
    statements = list_statements()
    if statements.empty:
        st.info("No statements imported yet.")
        return
    for _, row in statements.iterrows():
        left, mid, right = st.columns([2, 3, 1], vertical_alignment="center")
        left.markdown(f"**{_cal.month_abbr[int(row['month'])]} {int(row['year'])}**")
        mid.markdown(
            f"`{str(row['filename']).split('::')[0]}` · {int(row['num_rows'])} rows"
        )
        if right.button("Delete", key=f"del_{row['filename']}"):
            delete_statement(row["filename"])
            st.session_state["data_notice"] = "Statement deleted."
            st.rerun()


def _backup():
    st.download_button(
        "Download backup", backup_bytes(),
        file_name=f"finance-backup-{_dt.date.today():%Y%m%d}.sqlite3",
        mime="application/octet-stream",
        help="A copy of everything: statements, transactions, rules, budgets, goals, money plans, tax tags and claims.",
    )
    st.markdown("**Restore a backup**")
    restore_file = st.file_uploader("Backup file", type=["sqlite3", "db"], key="restore_file",
                                    label_visibility="collapsed")
    confirm_restore = st.checkbox("Replace my current data with this backup", key="confirm_restore")
    if st.button("Restore", disabled=not (restore_file and confirm_restore)):
        try:
            safety = restore_backup(restore_file.getvalue())
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.cache_data.clear()
            st.session_state["data_notice"] = (
                "Backup restored." + (f" Previous data saved to {safety}." if safety else "")
            )
            st.rerun()
    st.markdown("**Delete all data**")
    confirm_text = st.text_input("Type DELETE to confirm", key="confirm_delete_all")
    if st.button("Delete all data", type="primary", disabled=confirm_text.strip() != "DELETE"):
        safety = delete_all_data()
        st.cache_data.clear()
        st.session_state["data_notice"] = (
            "All data deleted."
            + (f" A safety copy was kept at {safety}." if safety else "")
        )
        st.rerun()
    st.caption(f"Your data is stored in `{database.DATA_DIR}`. Restore and delete keep a copy "
               "of your previous data in its `backups` folder first.")
