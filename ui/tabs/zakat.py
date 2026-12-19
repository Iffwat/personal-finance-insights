"""Zakat page: an estimate by Lembaga Zakat Selangor's method, with sources."""
import json

import pandas as pd
import streamlit as st

from analysis.income import income_rows
from analysis.insights import latest_balance, tabung_balance
from analysis.investments import holdings_from_json
from analysis.zakat import (
    gold_value, had_kifayah, income_zakat, load_rates, paid_rows, period_for, wealth_zakat,
)
from storage.database import get_setting, set_setting
from ui.common import metric_grid, rm

INPUTS_KEY = "zakat_inputs"
ASB_TYPE = "ASB / fixed-price fund"
# Holdings that are not asked about here: Tabung Haji pays for its depositors.
NOT_SHARES = (ASB_TYPE, "Tabung Haji", "Fixed deposit", "PRS / retirement", "Gold")


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def _saved():
    try:
        return dict(json.loads(get_setting(INPUTS_KEY, "{}") or "{}"))
    except (ValueError, TypeError):
        return {}


class _Form:
    """Number inputs that start from your saved figure, else from your data."""

    def __init__(self):
        self.saved = _saved()
        self.values = {}

    def amount(self, key, label, default=0.0, help=None, step=100.0):
        start = float(self.saved.get(key, default) or 0)
        self.values[key] = st.number_input(label, min_value=0.0, value=round(max(start, 0.0), 2),
                                           step=step, help=help, key=f"zak_{key}")
        return self.values[key]


def _from_statements(clean_df):
    """Starting figures: (last 12 months income, savings, ASB value, other investments)."""
    income = income_rows(clean_df)
    last = clean_df["Date"].max()
    year_income = float(income.loc[income["Date"] > last - pd.DateOffset(years=1), "Amount"].sum())
    try:
        opening = float(get_setting("savings_opening_balance", 0) or 0)
    except ValueError:
        opening = 0.0
    savings = (max(float(latest_balance(clean_df) or 0), 0.0)
               + max(opening + tabung_balance(clean_df), 0.0))
    holdings = holdings_from_json(get_setting("investment_holdings", "[]"))
    asb = float(holdings.loc[holdings["Type"] == ASB_TYPE, "Value now"].sum())
    other = float(holdings.loc[~holdings["Type"].isin(NOT_SHARES), "Value now"].sum())
    return year_income, savings, asb, other


def render(*, clean_df, today=None):
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    rates = load_rates()
    st.info(f"Figures follow {rates['authority']} and were checked on "
            f"{pd.Timestamp(rates['checked_on']):%d %b %Y}. If you pay zakat in another state, "
            "its nisab and rules differ. This is an estimate, not a ruling.")

    current, covered = period_for(rates, today)
    labels = [p["label"] for p in rates["periods"]]
    chosen = st.selectbox("Haul ending in", labels, index=labels.index(current["label"]),
                          key="zak_period")
    period = rates["periods"][labels.index(chosen)]
    if not covered:
        st.warning(f"No nisab is listed for today. The latest one here ended on "
                   f"{pd.Timestamp(current['end']):%d %b %Y}: check the current value and type "
                   "it below.")
    nisab = st.number_input("Nisab (RM)", min_value=0.0, value=period["nisab"], step=100.0,
                            key=f"zak_nisab_{chosen}")
    rate = rates["rate"]

    form = _Form()
    year_income, savings, asb, other = _from_statements(clean_df)
    income = _income(form, rates, chosen, year_income, nisab, rate)
    wealth = _wealth(form, rates, savings, asb, other, nisab, rate)

    if st.button("Save my figures", key="zak_save"):
        set_setting(INPUTS_KEY, json.dumps({**form.saved, **form.values}))
        st.success("Saved. These will be filled in next time.")

    _summary(clean_df, today, income, wealth)
    _fitrah(rates)
    _sources(rates)


def _household(form, rates, period):
    """The had kifayah total, from who is in the household or typed in."""
    table = rates["had_kifayah"]
    # A total saved earlier keeps being used until you switch it off.
    manual = st.checkbox(
        "Enter the had kifayah total myself", key="zak_hk_manual",
        value=bool(form.saved.get("hk_manual", form.saved.get("had_kifayah", 0))),
        help="For a case the list does not cover. A working wife counts only herself: "
             "get her figure from the LZS calculator under Sources.")
    form.values["hk_manual"] = manual
    if manual:
        return form.amount("had_kifayah", "Had kifayah for your household, a year (RM)")
    st.markdown(f"**Your household** (head of household, {rm(table['head'], 0)}, is always counted)")
    counts, columns = {}, st.columns(2)
    for i, member in enumerate(table["members"]):
        key = f"hk_{member['id']}"
        counts[member["id"]] = columns[i % 2].number_input(
            f"{member['label']}: {rm(member['amount'], 0)}", min_value=0, max_value=20, step=1,
            value=int(form.saved.get(key, 0) or 0), key=f"zak_{key}")
        form.values[key] = counts[member["id"]]
    total = had_kifayah(table, counts)
    st.write(f"Had kifayah: **{rm(total)}** a year.")
    if period not in table["checked_periods"]:
        st.caption("These rates were not checked for this haul period.")
    return total


def _income(form, rates, period, year_income, nisab, rate):
    _section("Zakat on income (zakat pendapatan)")
    method = st.radio("Method", ["Without deductions (on gross)", "With deductions"],
                      horizontal=True, key="zak_method")
    gross = form.amount(
        "gross", "Gross income for the year (RM)", year_income,
        help="Pre-filled from the last 12 months in your statements. That is take-home pay: "
             "for gross, use your payslips or EA form. Include side income, rent and gifts.")
    deductions = {}
    if method == "With deductions":
        deductions = {
            "had_kifayah": _household(form, rates, period),
            "epf": form.amount("epf", "Your own EPF contribution for the year (RM)"),
            "non_halal": form.amount("non_halal", "Non-Shariah income included above (RM)"),
            "adjustments": form.amount(
                "adjustments", "Income already placed where zakat is paid for you (RM)",
                help="For example Tabung Haji or Co-opbank Pertama."),
        }
    result = income_zakat(gross, nisab, rate, **deductions)
    metric_grid([("Zakat on income, a year", rm(result["due"])),
                 ("A month", rm(result["due"] / 12))])
    if not result["due"]:
        st.caption(f"{rm(result['assessed'])} is below the nisab of {rm(nisab)}, so none is due.")
    return result["due"]


def _wealth(form, rates, savings, asb, other, nisab, rate):
    _section("Savings")
    st.caption("Use the balance of all accounts at the end of your haul (your zakat year).")
    balance = form.amount("savings", "Total savings at end of haul (RM)", savings,
                          help="Pre-filled with your latest statement balance plus Tabung. "
                               "Add other banks, fixed deposits, e-wallets and cash.")
    interest = form.amount("interest", "Less: interest, and non-Shariah money (RM)")
    zakated = form.amount("zakated", "Less: savings from income you already paid zakat on (RM)")
    debts = form.amount("debts", "Less: debts already due now (RM)")

    _section("Investments")
    shares = form.amount(
        "shares", "Shares, unit trusts, ETFs and crypto at end of haul (RM)", other,
        help="Pre-filled from your holdings. Add Shariah dividends and realised profit.")
    asnb_capital = form.amount("asnb_capital", "ASB / ASNB capital (RM)", asb)
    asnb_dividend = form.amount("asnb_dividend", "ASB / ASNB dividend and bonus this year (RM)")
    kelas_b = st.checkbox("PNB pays the zakat on my ASNB (Kelas B)",
                          value=bool(form.saved.get("kelas_b", False)), key="zak_kelas_b")
    form.values["kelas_b"] = kelas_b
    st.caption("Do not include Tabung Haji: it pays zakat for its depositors. If your ASNB "
               "units are bought with a loan, check the current LZS rule.")

    _section("Gold")
    uruf = rates["jewellery_uruf_grams"]
    worn = form.amount("worn_grams", "Gold jewellery you wear (grams)", step=10.0,
                       help=f"Only the weight above {uruf} g is counted.")
    karats = list(rates["gold_price_per_gram"])
    karat = st.selectbox("Purity of that jewellery", karats, index=karats.index("22K"),
                         key="zak_karat")
    price = st.number_input(
        f"Price per gram, {karat} (RM)", min_value=0.0,
        value=rates["gold_price_per_gram"][karat], step=1.0, key=f"zak_price_{karat}",
        help=f"LZS page value on {rates['gold_price_date']}. Gold moves daily.")
    other_gold = form.amount("other_gold", "Value of other gold: bars, coins, savings (RM)")

    parts = {
        "Savings": balance - interest - zakated - debts,
        "Shares and other investments": shares,
        "ASB / ASNB": 0.0 if kelas_b else asnb_capital + asnb_dividend,
        "Gold": gold_value(worn, price, other_gold, uruf),
    }
    result = wealth_zakat(parts, nisab, rate)
    if result["reaches"]:
        st.success(f"Your wealth of {rm(result['total'])} reaches the nisab of {rm(nisab)}.")
    else:
        st.info(f"Your wealth of {rm(result['total'])} is below the nisab of {rm(nisab)}, "
                "so no zakat is due on it.")
    return result["dues"]


def _summary(clean_df, today, income, wealth):
    _section("What you owe")
    dues = {"Income": income, **wealth}
    total = sum(dues.values())
    paid = paid_rows(clean_df, today.year)
    paid_total = float(-paid["Amount"].sum())
    metric_grid([("Estimated zakat", rm(total)),
                 (f"Paid in {today.year}", rm(paid_total), "Statement payments mentioning zakat."),
                 ("Still to pay", rm(max(total - paid_total, 0.0)))])
    st.dataframe([{"Type": name, "RM": value} for name, value in dues.items()],
                 hide_index=True, width="stretch",
                 column_config={"RM": st.column_config.NumberColumn("RM", format="%.2f")})
    if not paid.empty:
        with st.expander("Zakat payments found"):
            st.dataframe(paid[["Date", "Amount", "Description"]], hide_index=True, width="stretch")
    st.markdown("Pay through [eZakat](https://ezakat.org/) or "
                "[Lembaga Zakat Selangor](https://www.zakatselangor.com.my/). Keep the receipt: "
                "LZS states zakat paid in a year can be claimed as an income tax rebate for "
                "that year.")


def _fitrah(rates):
    _section("Zakat fitrah")
    options = rates["fitrah_per_person"]
    kind = st.selectbox("Rate for the rice your household eats", list(options), key="zak_rice")
    people = st.number_input("People you pay for", min_value=1, value=1, step=1, key="zak_people")
    metric_grid([("Fitrah", rm(options[kind] * people))])
    st.caption("Rates as listed on eZakat when checked; confirm the figure announced for Ramadan.")


def _sources(rates):
    with st.expander("Sources"):
        st.markdown("\n".join(f"- [{s['name']}]({s['url']})" for s in rates["sources"]))
        st.caption("Edit analysis/zakat_rates.json when a new nisab is announced.")
