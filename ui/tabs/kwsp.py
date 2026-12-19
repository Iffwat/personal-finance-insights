"""KWSP page: member statements, contribution estimate and projection."""
import json

import pandas as pd
import streamlit as st

from analysis.kwsp import (
    LAST_DIVIDEND, RETIREMENT_AGE, TARGETS, account_split, contributions, missing_months,
    salary_from_contribution,
)
from analysis.savings import project
from parsers.kwsp import read_statement
from storage.database import get_setting, set_setting
from ui.common import metric_grid, rm

INPUTS_KEY = "kwsp_inputs"
# Dates and amounts only, one entry per statement year.
STATEMENTS_KEY = "kwsp_statements"


def _section(title):
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def _load(key):
    try:
        return dict(json.loads(get_setting(key, "{}") or "{}"))
    except (ValueError, TypeError):
        return {}


def _statements():
    """Upload, keep and show member statements; returns the newest, or None."""
    stored = _load(STATEMENTS_KEY)
    _section("Your KWSP statement")
    upload = st.file_uploader("Upload your Penyata Ahli (PDF from i-Akaun)", type=["pdf"],
                              key="kwsp_upload")
    password = st.text_input("PDF password, if it has one", type="password", key="kwsp_password")
    if upload is not None:
        try:
            data = read_statement(upload, password)
        except ValueError as error:
            st.error(str(error))
        except Exception:  # pdfplumber raises several types for locked or broken files
            st.error("Could not open that PDF. If it is locked, type its password above.")
        else:
            # A statement replaces the one saved for the same year, unless it is older.
            old = stored.get(str(data["year"]))
            if not old or (data["date"] or "") >= (old["date"] or ""):
                if old != data:
                    stored[str(data["year"])] = data
                    set_setting(STATEMENTS_KEY, json.dumps(stored))
                st.success(f"Read the {data['year']} statement. Only dates and amounts are kept.")
            else:
                st.info("A newer statement for that year is already saved.")
    if not stored:
        st.caption("Nothing uploaded yet. You can still use the estimate below.")
        return None

    latest = stored[max(stored)]
    for warning in latest["warnings"]:
        st.warning(warning)
    st.caption(f"As at {pd.Timestamp(latest['date']):%d %b %Y}." if latest["date"]
               else f"{latest['year']} statement.")
    rows = [c for year in sorted(stored) for c in stored[year]["contributions"]]
    mine = sum(c["employee"] for c in latest["contributions"])
    theirs = sum(c["employer"] for c in latest["contributions"])
    metric_grid([("Total savings", rm(latest["total"])),
                 (f"Paid in during {latest['year']}", rm(mine + theirs)),
                 ("From you", rm(mine)), ("From your employer", rm(theirs))])
    metric_grid((f"Akaun {name}", rm(a["balance"])) for name, a in latest["accounts"].items())
    if rows:
        table = pd.DataFrame(rows)
        table["month"] = pd.to_datetime(table["month"])
        table["total"] = table["employer"] + table["employee"]
        money = {name: st.column_config.NumberColumn(label, format="%.2f") for name, label in
                 (("employer", "Employer"), ("employee", "You"), ("total", "Total"))}
        st.dataframe(table[["month", "employer", "employee", "total"]].iloc[::-1], hide_index=True,
                     width="stretch",
                     column_config={"month": st.column_config.DateColumn("Month", format="MMM YYYY"),
                                    **money})
        gaps = missing_months(rows)
        if gaps:
            names = ", ".join(f"{pd.Timestamp(m):%b %Y}" for m in gaps)
            st.warning(f"No contribution recorded for {names}. If you were employed then, "
                       "check with your employer.")
    if st.button("Remove saved statements", key="kwsp_remove"):
        set_setting(STATEMENTS_KEY, "{}")
        st.session_state.pop("kwsp_upload", None)
        st.rerun()
    return latest


def render():
    latest = _statements()
    saved = _load(INPUTS_KEY)
    _section("Estimate")
    salary_start, balance_start = float(saved.get("salary", 0)), float(saved.get("balance", 0))
    if latest:
        balance_start = latest["total"]
        if not salary_start and latest["contributions"]:
            last = max(latest["contributions"], key=lambda c: c["month"])
            salary_start = salary_from_contribution(last["employee"])
            st.caption(f"Salary filled in from your latest contribution: about {rm(salary_start)}.")
    # New keys after a new statement, so the boxes pick up its figures.
    stamp = f"{latest['date']}_{latest['total']}" if latest else "none"
    salary = st.number_input(
        "Monthly gross salary (RM)", min_value=0.0, value=salary_start,
        step=100.0, key=f"kwsp_salary_{stamp}",
        help="Before EPF, SOCSO and tax. The amount reaching your bank is lower.")
    age = st.number_input("Your age", min_value=16, max_value=80,
                          value=int(saved.get("age", 25)), key="kwsp_age")
    balance = st.number_input(
        "Current KWSP balance, all accounts (RM)", min_value=0.0,
        value=balance_start, step=1000.0, key=f"kwsp_balance_{stamp}",
        help="Taken from your statement when one is uploaded.")
    if st.button("Save my figures", key="kwsp_save"):
        set_setting(INPUTS_KEY, json.dumps({"salary": salary, "age": age, "balance": balance}))
        st.success("Saved.")

    month = contributions(salary, age)
    _section("Each month")
    metric_grid([("Your share", rm(month["employee"])),
                 ("Employer's share", rm(month["employer"])),
                 ("Total into KWSP", rm(month["total"])),
                 ("A year", rm(month["total"] * 12, 0))])
    if month["total"] and age < 55:
        st.markdown("**Where it goes**")
        metric_grid((name, rm(value)) for name, value in account_split(month["total"]).items())

    years = RETIREMENT_AGE - age
    if years > 0 and (month["total"] or balance):
        _section(f"At age {RETIREMENT_AGE}")
        rate = st.slider("Assumed yearly dividend (%)", 2.5, 7.0, 5.0, 0.25, key="kwsp_rate",
                         help=f"KWSP declared {LAST_DIVIDEND}% for 2025. Future years may differ.")
        value = float(project(balance, month["total"], rate, years)["Value"].iloc[-1])
        st.metric(f"Estimated balance in {years} years", rm(value, 0))
        for name, target in TARGETS:
            share = min(value / target, 1.0)
            st.progress(share, text=f"{name} target {rm(target, 0)} · {share * 100:.0f}%")
        st.caption("Assumes your salary never changes and nothing is withdrawn, and does not "
                   "allow for rising prices. The targets are KWSP's figures for age 60, which "
                   "news reports say are being phased in up to 2030.")

    st.caption("The estimate uses rates gathered from sources other than kwsp.gov.my, and a "
               "straight percentage, so a payslip can differ slightly. Check "
               "[kwsp.gov.my](https://www.kwsp.gov.my/) before relying on it.")
