"""Investment analysis: money put in, holdings you record and readiness checks.

Statements only show money moving to and from investments, not what they are
worth, so current values come from holdings you enter yourself. Nothing here
recommends a product: the checks are general rules of thumb, not licensed
advice.
"""
import json
import re

import pandas as pd

HOLDING_COLUMNS = ["Name", "Type", "Put in", "Value now"]
# Type -> the fall used in the "what if markets drop" test (0.3 = 30%).
# These are illustrations, not forecasts or limits.
TYPES = {
    "ASB / fixed-price fund": 0.0,
    "Tabung Haji": 0.0,
    "Fixed deposit": 0.0,
    "PRS / retirement": 0.2,
    "Unit trust / robo-advisor": 0.2,
    "Shares / ETF": 0.3,
    "Gold": 0.2,
    "Crypto": 0.7,
    "Other": 0.3,
}
HIGH_RISK = ("Shares / ETF", "Crypto", "Other")
PLATFORMS = [
    ("ASB / ASNB", r"amanah saham|asnb|\basb\b"),
    ("Tabung Haji", r"tabung haji"),
    ("Robo-advisor", r"stashaway|wahed|versa"),
    ("Brokerage", r"rakuten|moomoo|m\+ online|bursa"),
    ("Crypto exchange", r"luno|tokenize|binance"),
    ("Gold", r"\bgold\b|\bemas\b"),
]


def platform_of(description):
    for name, pattern in PLATFORMS:
        if re.search(pattern, str(description or ""), re.IGNORECASE):
            return name
    return "Other"


def investment_rows(df):
    """Investment transactions; ``Put in`` is negative for money coming back."""
    data = df[df["Type"] == "Investment"].dropna(subset=["Date"]).copy()
    data["Platform"] = data["Description"].map(platform_of)
    data["Put in"] = -data["Amount"]
    data["Period"] = data["Date"].dt.to_period("M")
    return data.sort_values("Date").reset_index(drop=True)


def clean_holdings(table):
    """Drop blank rows and make the numbers safe to add up."""
    out = pd.DataFrame(table, columns=HOLDING_COLUMNS)
    out["Name"] = out["Name"].fillna("").astype(str).str.strip()
    out["Type"] = out["Type"].where(out["Type"].isin(TYPES), "Other")
    for column in ("Put in", "Value now"):
        out[column] = pd.to_numeric(out[column], errors="coerce").fillna(0.0).clip(lower=0).astype(float)
    return out[(out["Name"] != "") | (out["Value now"] > 0) | (out["Put in"] > 0)].reset_index(drop=True)


def holdings_from_json(text):
    try:
        return clean_holdings(json.loads(text or "[]"))
    except (ValueError, TypeError):
        return clean_holdings([])


def holdings_to_json(table):
    return json.dumps(clean_holdings(table).to_dict("records"))


def portfolio(holdings):
    """Totals, gain and how the money is spread."""
    value = float(holdings["Value now"].sum())
    put_in = float(holdings["Put in"].sum())
    # Gain only counts holdings where the cost was entered.
    known = holdings[holdings["Put in"] > 0]
    cost = float(known["Put in"].sum())
    gain = float(known["Value now"].sum()) - cost
    by_type = holdings.groupby("Type")["Value now"].sum()
    return {
        "value": value, "put_in": put_in,
        "gain": gain if cost else None,
        "gain_rate": gain / cost * 100 if cost else None,
        "by_type": by_type[by_type > 0].sort_values(ascending=False),
        "largest": float(holdings["Value now"].max()) / value * 100 if value else 0.0,
        "high_risk": float(holdings.loc[holdings["Type"].isin(HIGH_RISK), "Value now"].sum())
                     / value * 100 if value else 0.0,
        "drop": float((holdings["Value now"] * holdings["Type"].map(TYPES)).sum()) if value else 0.0,
    }


def readiness(savings, essential_spend, invested_months, months, info):
    """Adviser-style notes, as (level, title, text).

    ``savings`` is money you can reach quickly, ``invested_months`` how many of
    the last ``months`` complete months had money invested and ``info`` the
    result of ``portfolio``.
    """
    notes = []
    if essential_spend:
        cover = max(float(savings), 0.0) / essential_spend
        if cover < 3:
            notes.append(("warning", f"Your emergency fund covers {cover:.1f} months",
                          "Build it to at least 3 months before adding to anything that can fall in "
                          "value, so a surprise bill does not force you to sell."))
        else:
            notes.append(("success", f"Your emergency fund covers {cover:.1f} months",
                          "You can invest money you will not need for at least five years."))
    if months >= 3:
        if invested_months >= months * 0.8:
            notes.append(("success", f"Invested in {invested_months} of the last {months} months",
                          "Regular amounts spare you from guessing the right time to buy."))
        else:
            notes.append(("info", f"Invested in {invested_months} of the last {months} months",
                          "A small standing amount on payday usually beats occasional large ones."))
    if info["value"]:
        if info["largest"] > 70 and info["high_risk"] > 0:
            notes.append(("warning", f"One holding is {info['largest']:.0f}% of the total",
                          "Check you would be comfortable if that one did badly. Spreading money "
                          "lowers the risk."))
        if info["high_risk"] > 50:
            notes.append(("warning", f"{info['high_risk']:.0f}% is in higher-risk holdings",
                          "Fine only if you will not need it for many years and can sit through a "
                          "large fall."))
    notes.append(("info", "Before you invest anywhere",
                  "Pay off credit card and other high-interest debt, and check the provider is "
                  "licensed by the Securities Commission or Bank Negara. A promised high return "
                  "with no risk is a scam sign."))
    return notes
