"""Personal Finance Insights: Streamlit entry point.

This file loads the data, draws the sidebar (page menu, filters)
and routes to the pages. Page content lives in ui/tabs/ (dashboards) and
ui/screens/ (Home, Import, Manage data); analysis in analysis/, parsing in
parsers/ and persistence in storage/.
"""
import streamlit as st

from analysis.merchants import clean_description, merchant_key
from analysis.processor import apply_overrides, process_transactions
from analysis.recurring import detect_recurring
from analysis.summary import compute_summary
from storage import database as _database
from storage.database import (
    get_db_stats, get_owner_names, init_db, load_custom_rules, load_hidden_recurring,
    load_overrides, load_transactions,
)
from ui import filters
from ui.common import empty_state, scope_note
from ui.i18n import t
from ui.screens import home, import_page, manage
from ui.tabs import (
    allocate, budgets, cash_flow, claims, cost_of_living, expenses, goals, income, insights, investments, kwsp, monthly, overview, periods, recurring,
    review, savings, tax, weekly, wrapped, zakat,
)
from ui.theme import apply_theme, page_header

init_db()
st.set_page_config(page_title="Personal Finance Insights", layout="wide", page_icon="💹")
apply_theme()
filters.keep_state()


# ── Data ─────────────────────────────────────────────────────────────────────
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
    # Strip statement footer text the PDF reader sometimes appends to the
    # last row of a page; the stored description (and its fingerprint) is
    # unchanged.
    raw["Description"] = raw["Description"].map(clean_description)
    processed = process_transactions(raw, get_owner_names(), load_custom_rules())
    processed = apply_overrides(processed, load_overrides())
    processed["Merchant"] = processed["Description"].map(merchant_key)
    return processed.sort_values("Date")


@st.cache_data(show_spinner=False, max_entries=4)
def cached_recurring(version, _frame):
    # The leading underscore stops Streamlit hashing the whole frame; the DB
    # version is the cache key.
    return detect_recurring(_frame, exclude=load_hidden_recurring())


data_version = _data_version()
clean_df = load_processed(data_version)
has_data = not clean_df.empty


# ── Pages ────────────────────────────────────────────────────────────────────
# Each page is a small function; FILTERED pages get the sidebar filters.
FILTERED = {"overview", "cash-flow", "weekly", "budgets", "review"}
view = {}  # filled in below with the filtered frame and its summary


def _needs_data():
    if not has_data:
        empty_state(t("no_data"), PAGES["import"], t("go_import"))
        return False
    return True


# Banner section colour and icon for each page.
HERO = {
    "page_home": ("sec_home", "🏠"),
    "page_wrapped": ("sec_home", "🎁"),
    "page_overview": ("sec_dashboard", "📊"),
    "page_income": ("sec_dashboard", "💰"),
    "page_expenses": ("sec_dashboard", "🛒"),
    "page_savings": ("sec_dashboard", "🐷"),
    "page_investments": ("sec_dashboard", "🌱"),
    "page_kwsp": ("sec_dashboard", "🏦"),
    "page_cash_flow": ("sec_dashboard", "💸"),
    "page_weekly": ("sec_dashboard", "🗓️"),
    "page_monthly": ("sec_dashboard", "📈"),
    "page_cost": ("sec_dashboard", "🧺"),
    "page_budgets": ("sec_planning", "🎯"),
    "page_periods": ("sec_planning", "📅"),
    "page_goals": ("sec_planning", "🏁"),
    "page_allocate": ("sec_planning", "🧮"),
    "page_insights": ("sec_planning", "💡"),
    "page_recurring": ("sec_planning", "🔁"),
    "page_tax": ("sec_admin", "🧾"),
    "page_zakat": ("sec_admin", "🕌"),
    "page_claims": ("sec_admin", "💼"),
    "page_review": ("sec_data", "✏️"),
    "page_import": ("sec_data", "📥"),
    "page_manage": ("sec_data", "🗄️"),
}


def _header(title_key):
    section, icon = HERO[title_key]
    page_header(t(title_key), t("sub_" + title_key.removeprefix("page_")), section, icon)


def _page(title_key, body, filtered=False):
    def run():
        _header(title_key)
        if not _needs_data():
            return
        if filtered:
            if len(view["df"]) < len(clean_df):
                scope_note("filtered", f=f"{len(view['df']):,}", t=f"{len(clean_df):,}")
            if view["df"].empty:
                st.info(t("no_match"))
                return
        else:
            scope_note("all")
        body()
    return run


def _home():
    _header("page_home")
    if not has_data:
        st.markdown("Welcome! This app turns your bank statements into a picture of "
                    "where your money goes. Everything stays on this computer.")
        empty_state(t("no_data"), PAGES["import"], t("go_import"))
        return
    home.render(clean_df=clean_df, pages=PAGES,
                recurring=cached_recurring(data_version, clean_df))


def _simple(title_key, body):
    def run():
        _header(title_key)
        body()
    return run


PAGE_SPECS = [
    # (url key, section, title key, icon, function)
    ("home", "sec_home", "page_home", ":material/home:", _home),
    ("wrapped", "sec_home", "page_wrapped", ":material/auto_awesome:", _page(
        "page_wrapped", lambda: wrapped.render(clean_df=clean_df))),
    ("overview", "sec_dashboard", "page_overview", ":material/table_chart:", _page(
        "page_overview", lambda: overview.render(df=view["df"], summary=view["summary"]), True)),
    ("income", "sec_dashboard", "page_income", ":material/payments:", _page(
        "page_income", lambda: income.render(clean_df=clean_df))),
    ("expenses", "sec_dashboard", "page_expenses", ":material/shopping_cart:", _page(
        "page_expenses", lambda: expenses.render(clean_df=clean_df))),
    ("savings", "sec_dashboard", "page_savings", ":material/account_balance:", _page(
        "page_savings", lambda: savings.render(clean_df=clean_df))),
    ("investments", "sec_dashboard", "page_investments", ":material/trending_up:", _page(
        "page_investments", lambda: investments.render(clean_df=clean_df))),
    ("kwsp", "sec_dashboard", "page_kwsp", ":material/elderly:", _simple("page_kwsp", kwsp.render)),
    ("cash-flow", "sec_dashboard", "page_cash_flow", ":material/account_tree:", _page(
        "page_cash_flow", lambda: cash_flow.render(summary=view["summary"]), True)),
    ("weekly", "sec_dashboard", "page_weekly", ":material/date_range:", _page(
        "page_weekly", lambda: weekly.render(df=view["df"], has_dates=view["df"]["Date"].notna().any()), True)),
    ("monthly", "sec_dashboard", "page_monthly", ":material/monitoring:", _page(
        "page_monthly", lambda: monthly.render(clean_df=clean_df))),
    ("cost-of-living", "sec_dashboard", "page_cost", ":material/local_gas_station:", _page(
        "page_cost", lambda: cost_of_living.render(clean_df=clean_df))),
    ("budgets", "sec_planning", "page_budgets", ":material/savings:", _page(
        "page_budgets", lambda: budgets.render(clean_df=clean_df, df=view["df"], summary=view["summary"]), True)),
    ("goals", "sec_planning", "page_goals", ":material/flag:", _page(
        "page_goals", lambda: goals.render(clean_df=clean_df))),
    ("allocate", "sec_planning", "page_allocate", ":material/pie_chart:", _simple("page_allocate", lambda: allocate.render(clean_df=clean_df))),
    ("periods", "sec_planning", "page_periods", ":material/timeline:", _simple(
        "page_periods", lambda: periods.render(clean_df=clean_df))),
    ("insights", "sec_planning", "page_insights", ":material/insights:", _page(
        "page_insights", lambda: insights.render(clean_df=clean_df, data_version=data_version))),
    ("recurring", "sec_planning", "page_recurring", ":material/event_repeat:", _page(
        "page_recurring", lambda: recurring.render(
            cached_recurring=cached_recurring, clean_df=clean_df, data_version=data_version))),
    ("tax", "sec_admin", "page_tax", ":material/receipt_long:", _page(
        "page_tax", lambda: tax.render(clean_df=clean_df))),
    ("zakat", "sec_admin", "page_zakat", ":material/volunteer_activism:", _page(
        "page_zakat", lambda: zakat.render(clean_df=clean_df))),
    ("claims", "sec_admin", "page_claims", ":material/work:", _page(
        "page_claims", lambda: claims.render(clean_df=clean_df))),
    ("review", "sec_data", "page_review", ":material/edit_note:", _page(
        "page_review", lambda: review.render(
            clean_df=clean_df, custom_rules=load_custom_rules(), df=view["df"]), True)),
    ("import", "sec_data", "page_import", ":material/upload_file:", _simple("page_import", import_page.render)),
    ("manage", "sec_data", "page_manage", ":material/database:", _simple("page_manage", manage.render)),
]

PAGES = {}
sections = {}
for key, section, title_key, icon, func in PAGE_SPECS:
    PAGES[key] = st.Page(func, title=t(title_key), icon=icon, url_path=key, default=key == "home")
    sections.setdefault(t(section), []).append(PAGES[key])

current = st.navigation(sections, expanded=True)


# ── Sidebar: filters (only where they apply), then stats ───────
if has_data and current.url_path in FILTERED:
    view["df"] = filters.render(clean_df)
    view["summary"] = compute_summary(view["df"])

with st.sidebar:
    st.divider()
    total_tx, total_stmts = get_db_stats()
    st.caption(t("stats", s=total_stmts, n=f"{total_tx:,}"))
    st.caption(t("theme_hint"))

current.run()
