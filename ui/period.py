"""The current budget period: calendar month or salary cycle, as chosen by the user."""
import json

import streamlit as st

from analysis.cycles import DEFAULT_PAYDAY, salary_cycles, salary_dates
from analysis.insights import cycle_forecast, month_forecast
from storage.database import get_setting, set_setting

SETTING = "pay_cycle"
MODES = {"calendar": "Calendar month", "salary": "Salary cycle"}


def _saved():
    try:
        saved = json.loads(get_setting(SETTING) or "{}")
        payday = min(max(int(saved.get("payday", DEFAULT_PAYDAY)), 1), 31)
        mode = saved.get("mode")
    except (ValueError, TypeError, AttributeError):
        return "calendar", DEFAULT_PAYDAY
    return (mode if mode in MODES else "calendar"), payday


def current_forecast(clean_df):
    """Forecast for the latest period; it has a "start" key in salary mode."""
    mode, payday = _saved()
    if mode == "salary":
        return cycle_forecast(clean_df, salary_cycles(clean_df, payday))
    return month_forecast(clean_df)


def period_label(forecast):
    if "start" in forecast:
        return f"{forecast['start']:%d %b} to {forecast['end']:%d %b %Y}"
    return f"{forecast['as_of']:%B %Y}"


def cycle_note(forecast):
    """One line on where the salary cycle's start date came from."""
    if forecast["estimated"]:
        return "No salary found for the start of this cycle, so its start date is estimated."
    return f"Starts with the salary received on {forecast['start']:%d %b %Y}."


def choose_period(clean_df):
    mode, payday = _saved()
    chosen = st.radio("Count each month by", list(MODES), index=list(MODES).index(mode),
                      format_func=MODES.get, horizontal=True, key="pay_cycle_mode",
                      help="Salary cycle runs from one salary to the next. It applies to this "
                           "progress view, Home and the Insights forecast.")
    day = payday
    if chosen == "salary" and not salary_dates(clean_df):
        day = st.number_input("Day of the month you are paid", 1, 31, payday, key="pay_cycle_day",
                              help="Used because no salary was found in your statements.")
    if (chosen, day) != (mode, payday):
        set_setting(SETTING, json.dumps({"mode": chosen, "payday": int(day)}))
