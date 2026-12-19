"""Zakat estimate using Lembaga Zakat Selangor's published method.

Rates, nisab values and their source pages live in ``zakat_rates.json``; other
states differ. This is an estimate to help you prepare, not a ruling: confirm
with your zakat authority.

Income is tested against nisab on its own. Wealth (savings, investments and
gold) is added together for the nisab test.
"""
import json
from pathlib import Path

import pandas as pd

from analysis.processor import matches_keyword

RATES_PATH = Path(__file__).with_name("zakat_rates.json")


def load_rates(path=RATES_PATH):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def period_for(rates, day):
    """(period, covered) for ``day``; the newest period when none covers it."""
    day = pd.Timestamp(day).normalize()
    for period in rates["periods"]:
        if pd.Timestamp(period["start"]) <= day <= pd.Timestamp(period["end"]):
            return period, True
    newest = max(rates["periods"], key=lambda p: p["end"])
    return newest, False


def had_kifayah(table, counts):
    """Yearly basic-needs deduction: the head of household plus each member.

    ``counts`` is {member id: number of people}.
    """
    return float(table["head"] + sum(
        member["amount"] * int(counts.get(member["id"], 0)) for member in table["members"]))


def income_zakat(gross, nisab, rate, had_kifayah=0.0, epf=0.0, non_halal=0.0, adjustments=0.0):
    """Yearly zakat on income. Leave the deductions at 0 for the gross method.

    Returns {"assessed", "zakatable", "due"}. ``assessed`` (income less had
    kifayah, EPF and non-Shariah income) is what nisab is tested against;
    ``adjustments`` are taken off afterwards.
    """
    assessed = max(gross - had_kifayah - epf - non_halal, 0.0)
    zakatable = max(assessed - adjustments, 0.0)
    due = zakatable * rate if assessed >= nisab else 0.0
    return {"assessed": round(assessed, 2), "zakatable": round(zakatable, 2), "due": round(due, 2)}


def gold_value(worn_grams, worn_price, other_value, uruf_grams):
    """Zakatable gold: worn jewellery above the uruf weight plus all other gold."""
    return round(max(worn_grams - uruf_grams, 0.0) * worn_price + max(other_value, 0.0), 2)


def wealth_zakat(parts, nisab, rate):
    """``parts`` is {name: zakatable amount}. Returns total, reaches and dues."""
    parts = {name: max(float(value), 0.0) for name, value in parts.items()}
    total = sum(parts.values())
    reaches = total >= nisab
    dues = {name: round(value * rate, 2) if reaches else 0.0 for name, value in parts.items()}
    return {"total": round(total, 2), "reaches": reaches, "dues": dues}


def paid_rows(df, year):
    """Payments in ``year`` whose description mentions zakat."""
    data = df.dropna(subset=["Date"])
    data = data[(data["Date"].dt.year == year) & (data["Amount"] < 0)]
    mask = data["Description"].fillna("").map(lambda d: matches_keyword(d, "re:zakat"))
    return data[mask.astype(bool)].sort_values("Date")
