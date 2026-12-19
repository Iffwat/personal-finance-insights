"""English / Bahasa Melayu labels for navigation, the sidebar, Home and
shared notices. Page content beyond those is English for now; t() falls back
to English for any key without a Malay translation.
"""
import streamlit as st

from storage.database import get_setting, set_setting

LANGUAGES = {"en": "English", "ms": "Bahasa Melayu"}

STRINGS = {
    # Navigation
    "sec_home": ("Start", "Mula"),
    "sec_dashboard": ("Dashboard", "Papan pemuka"),
    "sec_planning": ("Planning", "Perancangan"),
    "sec_admin": ("Tax & claims", "Cukai & tuntutan"),
    "sec_data": ("Data", "Data"),
    "page_home": ("Home", "Utama"),
    "page_overview": ("Overview", "Gambaran keseluruhan"),
    "page_income": ("Income", "Pendapatan"),
    "page_expenses": ("Expenses", "Perbelanjaan"),
    "page_savings": ("Savings", "Simpanan"),
    "page_investments": ("Investments", "Pelaburan"),
    "page_kwsp": ("KWSP", "KWSP"),
    "page_cash_flow": ("Cash Flow", "Aliran tunai"),
    "page_weekly": ("Weekly", "Mingguan"),
    "page_monthly": ("Monthly Trends", "Trend bulanan"),
    "page_cost": ("Cost of Living", "Kos sara hidup"),
    "page_budgets": ("Budgets & Targets", "Bajet & sasaran"),
    "page_goals": ("Goals", "Matlamat simpanan"),
    "page_insights": ("Insights", "Analisis"),
    "page_recurring": ("Recurring", "Bayaran berulang"),
    "page_tax": ("Tax Relief", "Pelepasan cukai"),
    "page_zakat": ("Zakat", "Zakat"),
    "page_claims": ("Claims", "Tuntutan kerja"),
    "page_review": ("Review & Edit", "Semak & sunting"),
    "page_import": ("Import", "Import penyata"),
    "page_manage": ("Manage data", "Urus data"),
    # Page banner subtitles
    "sub_home": ("Your money at a glance", "Ringkasan kewangan anda"),
    "sub_overview": ("Every transaction, by category and type", "Semua transaksi, mengikut kategori dan jenis"),
    "sub_income": ("What you earn, how steady it is and what to do with it", "Pendapatan anda, kestabilannya dan apa patut dibuat"),
    "sub_expenses": ("What you spent, what changed and where you can cut", "Apa yang dibelanjakan, apa berubah dan di mana boleh jimat"),
    "sub_savings": ("What you have put away and where it could take you", "Simpanan anda dan ke mana ia boleh membawa anda"),
    "sub_investments": ("What you have put in, what it is worth and how ready you are", "Modal anda, nilainya sekarang dan tahap kesediaan anda"),
    "sub_kwsp": ("Your EPF statement, contributions and what they could grow to", "Penyata KWSP, caruman dan jumlah simpanan akan datang"),
    "sub_cash_flow": ("Where your money comes from and where it goes", "Dari mana wang datang dan ke mana ia pergi"),
    "sub_weekly": ("Spending week by week", "Perbelanjaan minggu demi minggu"),
    "sub_monthly": ("How each month compares", "Perbandingan setiap bulan"),
    "sub_cost": ("Fuel, toll, parking and other running costs", "Minyak, tol, parkir dan kos harian lain"),
    "sub_budgets": ("Monthly limits and how close you are", "Had bulanan dan kedudukan semasa anda"),
    "sub_goals": ("Progress towards what you are saving for", "Kemajuan simpanan anda"),
    "sub_insights": ("Forecasts, spikes and unusual spending", "Ramalan, lonjakan dan perbelanjaan luar biasa"),
    "sub_recurring": ("Subscriptions and regular bills", "Langganan dan bil tetap"),
    "sub_tax": ("Spending that may qualify for LHDN relief", "Perbelanjaan yang mungkin layak untuk pelepasan LHDN"),
    "sub_zakat": ("Estimate what is due on income, savings, investments and gold", "Anggaran zakat pendapatan, simpanan, pelaburan dan emas"),
    "sub_claims": ("Expenses your employer will pay back", "Perbelanjaan yang akan dibayar balik oleh majikan"),
    "sub_review": ("Fix categories and add rules", "Betulkan kategori dan tambah peraturan"),
    "sub_import": ("Add bank statements", "Tambah penyata bank"),
    "sub_manage": ("Settings, statements and backups", "Tetapan, penyata dan sandaran"),
    # Sidebar
    "filters": ("Filters", "Penapis"),
    "f_year": ("Year", "Tahun"),
    "f_month": ("Month", "Bulan"),
    "f_dates": ("Date range", "Julat tarikh"),
    "f_type": ("Transaction type", "Jenis transaksi"),
    "f_category": ("Category", "Kategori"),
    "f_search": ("Search description", "Cari keterangan"),
    "f_amount": ("Amount range (RM)", "Julat amaun (RM)"),
    "f_reset": ("Reset filters", "Set semula penapis"),
    "language": ("Language", "Bahasa"),
    "stats": ("{s} statement(s) · {n} transactions", "{s} penyata · {n} transaksi"),
    "theme_hint": (
        "Light or dark mode: ⋮ menu at the top right.",
        "Mod cerah atau gelap: menu ⋮ di atas kanan.",
    ),
    # Notices
    "scope_all": (
        "Uses all your data: the sidebar filters don't apply here.",
        "Menggunakan semua data anda: penapis di sisi tidak digunakan di sini.",
    ),
    "scope_filtered": (
        "Showing {f} of {t} transactions after filters.",
        "Memaparkan {f} daripada {t} transaksi selepas penapis.",
    ),
    "no_data": (
        "No statements yet. Import one to get started.",
        "Belum ada penyata. Import satu untuk bermula.",
    ),
    "go_import": ("Import a statement", "Import penyata"),
    "no_match": ("No transactions match the current filters.", "Tiada transaksi sepadan dengan penapis."),
    # Home
    "home_period": ("{start} – {end} · {n} transactions", "{start} – {end} · {n} transaksi"),
    "home_month": ("{month}", "{month}"),
    "home_in": ("Money in", "Wang masuk"),
    "home_out": ("Money out so far", "Wang keluar setakat ini"),
    "home_out_total": ("Money out", "Wang keluar"),
    "home_in_sub": ("Salary and other income", "Gaji dan pendapatan lain"),
    "home_out_sub": ("Purchases and bills", "Pembelian dan bil"),
    "home_net_sub": ("Money in minus money out", "Wang masuk tolak wang keluar"),
    "home_net_sub_projected": ("If spending continues at this pace", "Jika perbelanjaan kekal pada kadar ini"),
    "home_projected": ("Projected month end", "Unjuran hujung bulan"),
    "home_complete": ("Month total", "Jumlah bulan"),
    "home_budgets": ("Budgets", "Bajet"),
    "home_budgets_ok": ("All categories within budget.", "Semua kategori dalam bajet."),
    "home_budgets_none": ("No budgets set yet.", "Belum ada bajet."),
    "home_over": ("Over budget: {cats}", "Melebihi bajet: {cats}"),
    "home_risk": ("May go over: {cats}", "Mungkin melebihi: {cats}"),
    "home_bills": ("Bills due in the next 14 days", "Bil dalam 14 hari akan datang"),
    "home_bills_none": ("Nothing expected in the next 14 days.", "Tiada bil dijangka dalam 14 hari."),
    "home_claims": ("Work claims", "Tuntutan kerja"),
    "home_claims_owed": ("RM {amount} owed to you · oldest {days} days", "RM {amount} terhutang kepada anda · tertua {days} hari"),
    "home_claims_none": ("No unpaid claims.", "Tiada tuntutan belum dibayar."),
    "home_tax": ("Tax relief {year}", "Pelepasan cukai {year}"),
    "home_tax_status": ("RM {amount} confirmed · {n} item(s) to review", "RM {amount} disahkan · {n} item untuk disemak"),
    "home_goals": ("Savings goals", "Matlamat simpanan"),
    "home_goals_none": ("No goals yet.", "Belum ada matlamat."),
    "open": ("Open {page}", "Buka {page}"),
}


def current_language():
    if "lang" not in st.session_state:
        saved = get_setting("language", "en")
        st.session_state["lang"] = saved if saved in LANGUAGES else "en"
    return st.session_state["lang"]


def set_language(code):
    if code in LANGUAGES:
        st.session_state["lang"] = code
        set_setting("language", code)


def t(key, **values):
    english, malay = STRINGS[key]
    text = malay if current_language() == "ms" and malay else english
    return text.format(**values) if values else text
