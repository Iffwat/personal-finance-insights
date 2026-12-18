"""Import page: parse uploaded statements and save them."""
import calendar as _cal
import datetime as _dt
import os
import tempfile

import pandas as pd
import streamlit as st

from analysis.processor import process_transactions
from analysis.reconcile import reconcile_balances
from parsers.base import PasswordRequiredError
from parsers.registry import UPLOAD_TYPES, make_parser, parser_names
from storage.database import get_owner_names, load_custom_rules, save_transactions, statement_exists


def render():
    st.caption(
        "Upload PDF, CSV, Excel or OFX statements. Pick the month each statement "
        "covers; a statement already imported for that month is skipped."
    )
    if not get_owner_names():
        st.warning(
            "Your name isn't set yet, so transfers between your own accounts may be "
            "counted as spending. Add it under **Manage data → Settings** first."
        )
    left, right = st.columns(2)
    now = _dt.datetime.now()
    with left:
        bank_choice = st.selectbox(
            "Statement format", parser_names(),
            help="Auto-detect recognises Maybank PDFs and picks CSV/Excel/OFX by file type.",
        )
        month = st.selectbox(
            "Statement month", list(range(1, 13)), index=now.month - 1,
            format_func=lambda m: _dt.date(2000, m, 1).strftime("%B"),
        )
        year = int(st.number_input("Statement year", min_value=2000, max_value=2035,
                                   value=now.year, step=1))
    with right:
        password = st.text_input(
            "PDF password (if protected)", type="password",
            help="Only used to open the file during import; it is never saved.",
        )
        debug_mode = st.checkbox("Show raw text if nothing is found (PDF)")
    files = st.file_uploader("Statements", type=UPLOAD_TYPES, accept_multiple_files=True)
    if not files:
        return
    for file in files:
        _import_one(file, bank_choice, month, year, password, debug_mode)


def _import_one(file, bank_choice, month, year, password, debug_mode):
    safe_name = f"{file.name}::{year}-{month:02d}"
    if statement_exists(safe_name):
        st.warning(
            f"**{file.name}** for {_cal.month_name[month]} {year} was already imported. "
            "Delete it first under Manage data if you want to re-import it."
        )
        return
    # Write the upload to a private temp file (never next to the code).
    suffix = os.path.splitext(file.name)[1].lower()
    fd, temp_path = tempfile.mkstemp(suffix=suffix, prefix="statement_")
    with os.fdopen(fd, "wb") as handle:
        handle.write(file.getbuffer())
    parser = None
    try:
        format_name, parser = make_parser(temp_path, bank_choice, password)
        st.write(f"Processing `{file.name}` as **{format_name}**...")
        transactions = parser.extract_transactions()
        balance = parser.extract_ending_balance()
        if transactions is None or transactions.empty:
            st.warning(f"No transactions found in {file.name}.")
            if debug_mode and suffix == ".pdf":
                with parser.open() as pdf:
                    if pdf.pages:
                        st.text_area("Raw PDF text", pdf.pages[0].extract_text(), height=300)
            return
        # Warn when the chosen month does not match the statement dates (the
        # usual cause of one PDF being imported twice).
        dates = pd.to_datetime(transactions["Date"], dayfirst=True, format="mixed",
                               errors="coerce").dropna()
        if not dates.empty:
            top = dates.dt.to_period("M").mode().iloc[0]
            if (top.month, top.year) != (month, year):
                st.warning(
                    f"`{file.name}`: most transactions are dated **{_cal.month_name[top.month]} "
                    f"{top.year}**, but you selected {_cal.month_name[month]} {year}. "
                    "Check the statement month."
                )
        issues = reconcile_balances(transactions, parser.extract_opening_balance())
        if not issues.empty:
            st.warning(
                f"`{file.name}`: running balance does not reconcile on {len(issues)} row(s). "
                "Some transactions may be missing or mis-parsed; the rows were saved, "
                "please review them."
            )
            with st.expander("Rows that do not reconcile"):
                st.dataframe(issues, width="stretch", hide_index=True)
        processed = process_transactions(transactions, get_owner_names(), load_custom_rules())
        result = save_transactions(processed, safe_name, month, year)
        if result.saved:
            st.success(
                f"Saved **{result.saved}** transactions from `{file.name}` "
                f"({_cal.month_name[month]} {year}). Ending balance: RM {balance:,.2f}"
            )
        if result.duplicates:
            st.info(
                f"Skipped **{result.duplicates}** transaction(s) from `{file.name}` that "
                "were already imported from another statement."
            )
    except PasswordRequiredError as exc:
        st.error(f"`{file.name}`: {exc}")
    except Exception as exc:
        st.error(f"Error parsing {file.name}: {exc}")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
