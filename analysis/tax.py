"""Tax relief summary for Malaysian individual income tax (LHDN).

Spending is matched to relief types by keyword as a *suggestion*; the user
confirms or rejects each one. Only confirmed amounts count towards the
estimate, capped at each relief's limit. This is a checklist to help with
e-Filing, not tax advice: receipts are still needed and the rules have
conditions a bank statement cannot show.
"""
import json
from pathlib import Path

import pandas as pd

from analysis.processor import matches_keyword

RELIEFS_PATH = Path(__file__).with_name("tax_reliefs.json")
# Money that never leaves the user's own accounts can't be a relief.
EXCLUDED_TYPES = ("Internal Transfer", "Income", "Reimbursement", "Refund")


def load_reliefs(path=RELIEFS_PATH):
    """Return (config dict, {relief_id: relief})."""
    with open(path, encoding="utf-8") as handle:
        config = json.load(handle)
    reliefs = {}
    for relief in config["reliefs"]:
        if relief["id"] in reliefs or not relief["id"]:
            raise ValueError(f"Duplicate or empty relief id: {relief['id']!r}")
        if float(relief["limit"]) <= 0:
            raise ValueError(f"Relief {relief['id']} needs a positive limit")
        reliefs[relief["id"]] = relief
    return config, reliefs


def suggest_relief(description, reliefs):
    """Return the first relief whose keywords match the description, else None."""
    for relief_id, relief in reliefs.items():
        if any(matches_keyword(description, kw) for kw in relief.get("keywords", [])):
            return relief_id
    return None


def tax_candidates(df, year, reliefs, tags, claimed_hashes=()):
    """Spending in `year` with its suggested and confirmed relief.

    Returns the year's outgoing transactions with columns Spent, Suggested,
    Relief (confirmed: a relief id, '' for "not claimable", or None if not
    reviewed), Receipt and Status. Expenses claimed back from an employer
    are left out: you can't claim relief on money that is repaid to you.
    """
    columns = ["Date", "Description", "Category", "Spent", "tx_hash",
               "Suggested", "Relief", "Receipt", "Status"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    claimed = set(claimed_hashes)
    out = df[
        (df["Date"].dt.year == year)
        & (df["Amount"] < 0)
        & ~df["Type"].isin(EXCLUDED_TYPES)
        & ~df["tx_hash"].isin(claimed)
    ].copy()
    out["Spent"] = -out["Amount"]
    suggestions = {d: suggest_relief(d, reliefs) for d in out["Description"].unique()}
    out["Suggested"] = out["Description"].map(suggestions)
    out["Relief"] = out["tx_hash"].map(lambda h: tags[h][0] if h in tags else None).astype(object)
    out["Receipt"] = out["tx_hash"].map(lambda h: tags[h][1] if h in tags else False)
    # A tag for a relief that was removed from the config counts as unreviewed.
    out.loc[out["Relief"].notna() & (out["Relief"] != "") & ~out["Relief"].isin(reliefs), "Relief"] = None

    def status(row):
        if pd.isna(row["Relief"]):
            return "Suggested" if pd.notna(row["Suggested"]) else ""
        return "Confirmed" if row["Relief"] else "Not claimable"

    out["Status"] = out.apply(status, axis=1) if not out.empty else pd.Series(dtype=str)
    return out[columns].sort_values("Date").reset_index(drop=True)


def relief_summary(candidates, reliefs):
    """One row per relief: limit, confirmed spending, claimable amount and
    the suggestions still waiting for review."""
    rows = []
    confirmed = candidates[candidates["Status"] == "Confirmed"]
    pending = candidates[candidates["Status"] == "Suggested"]
    for relief_id, relief in reliefs.items():
        mine = confirmed[confirmed["Relief"] == relief_id]
        waiting = pending[pending["Suggested"] == relief_id]
        spent = float(mine["Spent"].sum())
        limit = float(relief["limit"])
        rows.append({
            "Relief": relief["name"],
            "id": relief_id,
            "Limit": limit,
            "Confirmed": round(spent, 2),
            "Claimable": round(min(spent, limit), 2),
            "Room left": round(max(limit - spent, 0.0), 2),
            "To review": round(float(waiting["Spent"].sum()), 2),
            "Items to review": int(len(waiting)),
            "Receipts missing": int((~mine["Receipt"].astype(bool)).sum()),
        })
    return pd.DataFrame(rows)


def tax_years(df):
    """Years with data, newest first."""
    if df.empty:
        return []
    return sorted(df["Date"].dropna().dt.year.unique().astype(int).tolist(), reverse=True)
