"""Personal Finance Insights: Streamlit entry point.

This file wires the sidebar (import, settings, statement manager, filters) to
the dashboard tabs in ui/tabs/. Analysis lives in analysis/, parsing in
parsers/ and persistence in storage/.
"""
import calendar as _cal
import datetime as _dt
import os
import tempfile

import pandas as pd
import streamlit as st

from analysis.filters import apply_filters
from analysis.processor import apply_overrides, process_transactions
from analysis.reconcile import reconcile_balances
from analysis.recurring import detect_recurring
from analysis.summary import compute_summary
from parsers.base import PasswordRequiredError
from parsers.registry import AUTO, UPLOAD_TYPES, make_parser, parser_names
from storage import database as _database
from storage.database import (
    init_db, statement_exists, save_transactions,
    load_transactions, list_statements, delete_statement, get_db_stats,
    find_duplicate_statements, load_overrides,
    get_owner_names, set_owner_names, load_custom_rules,
    backup_bytes, restore_backup, delete_all_data,
)
from ui.tabs import (
    budgets, cash_flow, claims, goals, insights, monthly, overview, recurring, review, tax,
    weekly,
)
from ui.theme import apply_theme, render_header

# Initialise SQLite DB (creates tables on first run)
init_db()

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Bank Statement Analyzer",
    layout="wide",
    page_icon="💹",
)

apply_theme()
render_header()


# ── Sidebar — Mode + Import + Statement Manager ──────────────────────────────
with st.sidebar:
    st.markdown("### Mode")
    mode = st.radio(
        "Data source",
        ["Load from History", "Import New Statement"],
        label_visibility="collapsed",
    )
    st.markdown("---")

    if mode == "Import New Statement":
        st.markdown("### Import Settings")
        debug_mode  = st.checkbox("Debug Mode")
        bank_choice = st.selectbox(
            "Statement Format", parser_names(),
            help="Auto-detect recognises Maybank PDFs and picks CSV/Excel/OFX by file type.",
        )
        now_dt      = _dt.datetime.now()
        imp_month   = st.selectbox(
            "Statement Month",
            list(range(1, 13)),
            index=now_dt.month - 1,
            format_func=lambda m: _dt.date(2000, m, 1).strftime("%B"),
        )
        imp_year = int(
            st.number_input("Statement Year", min_value=2000,
                            max_value=2035, value=now_dt.year, step=1)
        )
        uploaded_files = st.file_uploader(
            "Upload Statements (PDF, CSV, Excel, OFX)", type=UPLOAD_TYPES,
            accept_multiple_files=True
        )
        pdf_password = st.text_input(
            "PDF password (if protected)", type="password",
            help="Only used to open the file during import; it is never saved.",
        )
    else:
        debug_mode     = False
        bank_choice    = AUTO
        uploaded_files = None
        pdf_password   = ""
        imp_month      = None
        imp_year       = None

    st.markdown("---")

    # Settings: account-holder names used to detect own-account transfers
    owner_names = get_owner_names()
    with st.expander("Settings", expanded=not owner_names):
        names_text = st.text_area(
            "Your name(s) as shown on statements",
            value="\n".join(owner_names),
            help=(
                "One per line, e.g. the truncated name your bank prints on "
                "transfers between your own accounts. Matching transfers are "
                "treated as internal, not income or spending."
            ),
            placeholder="e.g. AHMAD BIN ALI",
        )
        if st.button("Save settings"):
            set_owner_names(names_text.splitlines())
            st.rerun()
        if not owner_names:
            st.caption("Not set yet: transfers to your own accounts may be counted as spending.")

    # Statement Manager
    with st.expander("Statement Manager", expanded=False):
        stmts = list_statements()
        dupes = find_duplicate_statements()
        if not dupes.empty:
            st.warning(
                "Some statements share transactions with another statement "
                "(usually the same PDF imported under two months). These rows "
                "are counted twice. Delete the wrong copy:"
            )
            for _, drow in dupes.iterrows():
                st.markdown(
                    f"- **{_cal.month_abbr[int(drow['month'])]} {int(drow['year'])}** "
                    f"`{str(drow['filename']).split('::')[0]}`: "
                    f"{int(drow['duplicate_rows'])}/{int(drow['total_rows'])} rows also in "
                    f"`{drow['also_in']}`"
                )
        if stmts.empty:
            st.info("No statements imported yet.")
        else:
            for _, row in stmts.iterrows():
                mname = _cal.month_abbr[int(row["month"])]
                lc, rc = st.columns([3, 1])
                lc.markdown(
                    f"**{mname} {int(row['year'])}** — {int(row['num_rows'])} rows"
                )
                if rc.button("Del", key=f"del_{row['filename']}"):
                    delete_statement(row["filename"])
                    st.rerun()

    # Backup, restore and delete everything
    with st.expander("Backup & Data", expanded="data_notice" in st.session_state):
        if "data_notice" in st.session_state:
            st.success(st.session_state.pop("data_notice"))
        st.download_button(
            "Download backup", backup_bytes(),
            file_name=f"finance-backup-{_dt.date.today():%Y%m%d}.sqlite3",
            mime="application/octet-stream",
            help="A copy of everything: statements, transactions, rules, budgets, goals and settings.",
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
                    "Backup restored." + (f" Previous data saved to data/backups/{safety.name}." if safety else "")
                )
                st.rerun()
        st.markdown("**Delete all data**")
        confirm_text = st.text_input("Type DELETE to confirm", key="confirm_delete_all")
        if st.button("Delete all data", type="primary", disabled=confirm_text.strip() != "DELETE"):
            safety = delete_all_data()
            st.cache_data.clear()
            st.session_state["data_notice"] = (
                "All data deleted."
                + (f" A safety copy was kept in data/backups/{safety.name}." if safety else "")
            )
            st.rerun()
        st.caption("Restore and delete keep a copy of your previous data in data/backups/ first.")

    st.markdown("---")
    total_tx, total_stmts = get_db_stats()
    st.markdown(
        f"<small style='color:#8899aa;'>"
        f"{total_stmts} statement(s) &bull; {total_tx} transactions saved"
        f"</small>",
        unsafe_allow_html=True,
    )

# ── Import mode: parse and save new PDFs ──────────────────────────────────────
if mode == "Import New Statement" and uploaded_files:
    for file in uploaded_files:
        safe_name = f"{file.name}::{imp_year}-{imp_month:02d}"
        if statement_exists(safe_name):
            st.warning(
                f"**{file.name}** for "
                f"{_cal.month_name[imp_month]} {imp_year} was already imported. "
                "Delete it first from the Statement Manager if you want to re-import."
            )
            continue

        # Write the upload to a private temp file (never next to the code).
        suffix = os.path.splitext(file.name)[1].lower()
        fd, temp_path = tempfile.mkstemp(suffix=suffix, prefix="statement_")
        with os.fdopen(fd, "wb") as fh:
            fh.write(file.getbuffer())
        parser = None
        try:
            format_name, parser = make_parser(temp_path, bank_choice, pdf_password)
            st.write(f"Processing `{file.name}` as **{format_name}**...")
            transactions_df = parser.extract_transactions()
            balance         = parser.extract_ending_balance()
            if transactions_df is not None and not transactions_df.empty:
                # Warn when the chosen month does not match the statement dates
                # (the usual cause of one PDF being imported twice).
                parsed_dates = pd.to_datetime(
                    transactions_df["Date"], dayfirst=True, format="mixed", errors="coerce"
                ).dropna()
                if not parsed_dates.empty:
                    top = parsed_dates.dt.to_period("M").mode().iloc[0]
                    if (top.month, top.year) != (imp_month, imp_year):
                        st.warning(
                            f"`{file.name}`: most transactions are dated "
                            f"**{_cal.month_name[top.month]} {top.year}**, but you "
                            f"selected {_cal.month_name[imp_month]} {imp_year}. "
                            "Check the Statement Month setting."
                        )

                issues = reconcile_balances(
                    transactions_df, parser.extract_opening_balance()
                )
                if not issues.empty:
                    st.warning(
                        f"`{file.name}`: running balance does not reconcile on "
                        f"{len(issues)} row(s). Some transactions may be missing "
                        "or mis-parsed; the rows were saved, please review them."
                    )
                    with st.expander("Rows that do not reconcile"):
                        st.dataframe(issues, use_container_width=True, hide_index=True)

                processed = process_transactions(
                    transactions_df, owner_names, load_custom_rules()
                )
                result = save_transactions(processed, safe_name, imp_month, imp_year)
                if result.saved:
                    st.success(
                        f"Saved **{result.saved}** transactions from `{file.name}` "
                        f"({_cal.month_name[imp_month]} {imp_year}). "
                        f"Ending Balance: RM {balance:,.2f}"
                    )
                if result.duplicates:
                    st.info(
                        f"Skipped **{result.duplicates}** transaction(s) from "
                        f"`{file.name}` that were already imported from another statement."
                    )
            else:
                st.warning(f"No transactions found in {file.name}.")
                if debug_mode and suffix == ".pdf":
                    with parser.open() as pdf:
                        if pdf.pages:
                            raw_text = pdf.pages[0].extract_text()
                            st.text_area("Raw PDF Text", raw_text, height=300)
        except PasswordRequiredError as e:
            st.error(f"`{file.name}`: {e}")
        except Exception as e:
            st.error(f"Error parsing {file.name}: {e}")
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

# ── Load all data from DB ──────────────────────────────────────────────────────
def _data_version():
    """Changes whenever the SQLite file is written (imports, rules, edits)."""
    try:
        info = _database.DB_PATH.stat()
        return (str(_database.DB_PATH), info.st_mtime_ns, info.st_size)
    except FileNotFoundError:
        return None


@st.cache_data(show_spinner="Loading transactions...", max_entries=4)
def load_processed(version):
    """Load, categorize and apply manual overrides; cached per DB version."""
    raw = load_transactions()
    if raw.empty:
        return raw
    processed = process_transactions(raw, get_owner_names(), load_custom_rules())
    # Manual edits from the "Review & Edit" tab take priority over the rules.
    return apply_overrides(processed, load_overrides())


@st.cache_data(show_spinner=False, max_entries=4)
def cached_recurring(version, _frame):
    # The leading underscore stops Streamlit hashing the whole frame; the DB
    # version is the cache key.
    return detect_recurring(_frame)


data_version = _data_version()
clean_df = load_processed(data_version)

if clean_df.empty:
    if mode == "Import New Statement":
        st.info("Upload a PDF statement above to get started.")
    else:
        st.info(
            "No saved data found. Switch to **Import New Statement** in the sidebar "
            "to add your first bank statement."
        )
    st.stop()

# Rows are reclassified with the current rules inside load_processed.
custom_rules = load_custom_rules()
clean_df = clean_df.sort_values("Date")

# ── Sidebar Filters (rendered after data is ready) ────────────────────────────
with st.sidebar:
    st.markdown("---")
    st.markdown("### Filters")

    # Year multiselect
    all_years = sorted(clean_df["year"].dropna().unique().astype(int).tolist(), reverse=True)
    sel_years = st.multiselect("Year", all_years, default=all_years)

    # Month multiselect (only months present in data)
    all_months_raw = sorted(clean_df["month"].dropna().unique().astype(int).tolist())
    all_months = {m: _cal.month_name[m] for m in all_months_raw}
    sel_months = st.multiselect(
        "Month",
        options=list(all_months.keys()),
        default=list(all_months.keys()),
        format_func=lambda m: all_months.get(m, m),
    )

    # Date range (fine-grained)
    has_dates = clean_df["Date"].notna().any()
    if has_dates:
        min_d = clean_df["Date"].min().date()
        max_d = clean_df["Date"].max().date()
        date_range = st.date_input(
            "Date Range",
            value=(min_d, max_d),
            min_value=min_d,
            max_value=max_d,
        )
        if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            d_start, d_end = date_range
        else:
            d_start, d_end = min_d, max_d
    else:
        d_start, d_end = None, None

    # Transaction type
    all_types = sorted(clean_df["Type"].dropna().unique().tolist())
    sel_types = st.multiselect("Transaction Type", all_types, default=all_types)

    # Category
    all_cats = sorted(clean_df["Category"].dropna().unique().tolist())
    sel_cats = st.multiselect("Category", all_cats, default=all_cats)

    # Keyword search
    kw = st.text_input("Search Description", placeholder="e.g. Grab, TNB, FUND")

    # Amount range
    amt_abs = clean_df["Amount"].abs()
    if not amt_abs.empty:
        amt_min = float(amt_abs.min())
        amt_max = float(amt_abs.max())
        if amt_min < amt_max:
            amt_range = st.slider(
                "Amount Range (RM)",
                min_value=amt_min,
                max_value=amt_max,
                value=(amt_min, amt_max),
                step=1.0,
            )
        else:
            amt_range = (amt_min, amt_max)
    else:
        amt_range = (0.0, 0.0)

    st.markdown("---")
    st.markdown(
        "<small style='color:#8899aa;'>Filters apply to all tabs.</small>",
        unsafe_allow_html=True,
    )

# ── Apply filters ─────────────────────────────────────────────────────────────
df = apply_filters(
    clean_df,
    years=sel_years,
    months=sel_months,
    date_range=(d_start, d_end) if has_dates else None,
    types=sel_types,
    categories=sel_cats,
    keyword=kw,
    amount_range=amt_range,
)

# ── Show active filter summary ────────────────────────────────────────────────
total_rows = len(clean_df)
filtered   = len(df)
if filtered < total_rows:
    st.markdown(
        f"<small style='color:#feb019;'>Showing <b>{filtered}</b> of "
        f"<b>{total_rows}</b> transactions after filters.</small>",
        unsafe_allow_html=True,
    )

# ── Derived aggregates from filtered data ─────────────────────────────────────
summary = compute_summary(df)

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab5, tab7, tab8, tab9, tab10, tab11, tab6 = st.tabs([
    "Overview", "Cash Flow Map", "Weekly Analysis", "Monthly Trends",
    "Budgets & Targets", "Recurring", "Insights", "Goals", "Tax Relief", "Claims",
    "Review & Edit",
])


with tab1:
    overview.render(df=df, summary=summary)

with tab2:
    cash_flow.render(summary=summary)


with tab3:
    weekly.render(df=df, has_dates=has_dates)


with tab5:
    budgets.render(clean_df=clean_df, df=df, summary=summary)


with tab4:
    monthly.render(clean_df=clean_df)


with tab6:
    review.render(clean_df=clean_df, custom_rules=custom_rules, df=df)


with tab7:
    recurring.render(cached_recurring=cached_recurring, clean_df=clean_df, data_version=data_version)

with tab8:
    insights.render(clean_df=clean_df, data_version=data_version)

with tab9:
    goals.render(clean_df=clean_df)

with tab10:
    tax.render(clean_df=clean_df)

with tab11:
    claims.render(clean_df=clean_df)
