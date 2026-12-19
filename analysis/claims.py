"""Work expense claims: what you paid for your employer and what was repaid.

Expenses are marked as claims by the user. Reimbursement payments (type
"Reimbursement") are linked to the claims they paid, either confirmed by the
user from an exact-amount suggestion or picked by hand.
"""
import pandas as pd

MATCH_WINDOW_DAYS = 120
# With many open claims almost any amount can be made up by chance, so the
# general search only looks at a limited number of the most recent claims.
MAX_MATCH_CANDIDATES = 25


def _cents(value):
    return int(round(float(value) * 100))


def claim_table(df, claims, today=None):
    """Claims joined to their transactions.

    Returns Date, Description, Amount (positive), tx_hash, Status (Unpaid,
    Paid or Rejected), paid_by, Paid on, Days waiting and note. Claims whose
    transaction is no longer in the data (statement deleted) are dropped.
    """
    columns = ["Date", "Description", "Amount", "tx_hash", "Status", "paid_by",
               "Paid on", "Days waiting", "note"]
    if claims.empty or df.empty:
        return pd.DataFrame(columns=columns)
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    tx = df.drop_duplicates("tx_hash").set_index("tx_hash")
    out = claims[claims["tx_hash"].isin(tx.index)].copy()
    out["Date"] = out["tx_hash"].map(tx["Date"])
    out["Description"] = out["tx_hash"].map(tx["Description"])
    out["Amount"] = out["tx_hash"].map(-tx["Amount"])
    # A link to a payment that is no longer imported does not count as paid.
    out.loc[out["paid_by"].notna() & ~out["paid_by"].isin(tx.index), "paid_by"] = None
    out["Paid on"] = out["paid_by"].map(tx["Date"])
    out["Status"] = "Unpaid"
    out.loc[out["paid_by"].notna(), "Status"] = "Paid"
    out.loc[(out["status"] == "rejected") & out["paid_by"].isna(), "Status"] = "Rejected"
    end = out["Paid on"].where(out["Paid on"].notna(), today)
    out["Days waiting"] = (end - out["Date"]).dt.days
    return out[columns].sort_values("Date").reset_index(drop=True)


def reimbursement_payments(df, table):
    """Reimbursements received, with how much of each is linked to claims."""
    columns = ["Date", "Description", "Amount", "tx_hash", "Linked", "Unmatched", "Claims"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    pay = df[(df["Type"] == "Reimbursement") & (df["Amount"] > 0)].copy()
    paid = table[table["Status"] == "Paid"]
    linked = paid.groupby("paid_by")["Amount"].sum()
    count = paid.groupby("paid_by").size()
    # With no paid claims these lookups are empty, and pandas 3.1 types them as
    # text, so convert to numbers before doing arithmetic.
    pay["Linked"] = pd.to_numeric(pay["tx_hash"].map(linked)).astype(float).fillna(0.0).round(2)
    pay["Unmatched"] = (pay["Amount"] - pay["Linked"]).round(2)
    pay["Claims"] = pd.to_numeric(pay["tx_hash"].map(count)).astype(float).fillna(0).astype(int)
    return pay[columns].sort_values("Date").reset_index(drop=True)


def match_payment(open_claims, amount, paid_on, window_days=MATCH_WINDOW_DAYS):
    """Find unpaid claims that add up exactly to a payment.

    Only claims dated on or before the payment, and at most `window_days`
    before it, are considered. Employers usually repay a batch of the oldest
    claims, so "the oldest claims up to some date" is tried first. Otherwise
    any set adding up exactly is returned, preferring older claims.
    Returns (list of tx_hash, kind) with kind "oldest" or "combination",
    or None.
    """
    target = _cents(amount)
    if target <= 0 or open_claims.empty:
        return None
    paid_on = pd.Timestamp(paid_on)
    pool = open_claims[
        (open_claims["Date"] <= paid_on)
        & (open_claims["Date"] >= paid_on - pd.Timedelta(days=window_days))
    ].sort_values("Date", kind="stable")
    running = 0
    for count, value in enumerate(pool["Amount"], start=1):
        running += _cents(value)
        if running == target:
            return pool["tx_hash"].head(count).tolist(), "oldest"
        if running > target:
            break
    # Keep the most recent claims if there are too many to search.
    pool = pool.tail(MAX_MATCH_CANDIDATES)
    values = [_cents(v) for v in pool["Amount"]]
    hashes = pool["tx_hash"].tolist()
    mask = (1 << (target + 1)) - 1
    # reach[k] has bit s set when some subset of the first k claims sums to s.
    reach = [1]
    for value in values:
        previous = reach[-1]
        reach.append((previous | (previous << value)) & mask if value > 0 else previous)
    if not (reach[-1] >> target) & 1:
        return None
    # Walk back, leaving out the newest claims whenever the rest still adds up.
    chosen, remaining = [], target
    for k in range(len(values), 0, -1):
        if (reach[k - 1] >> remaining) & 1:
            continue
        chosen.append(hashes[k - 1])
        remaining -= values[k - 1]
    return (list(reversed(chosen)), "combination") if remaining == 0 else None


def claims_overview(table, payments):
    unpaid = table[table["Status"] == "Unpaid"]
    paid = table[table["Status"] == "Paid"]
    return {
        "outstanding": round(float(unpaid["Amount"].sum()), 2),
        "unpaid_count": int(len(unpaid)),
        "oldest_days": int(unpaid["Days waiting"].max()) if not unpaid.empty else 0,
        "paid_total": round(float(paid["Amount"].sum()), 2),
        "received": round(float(payments["Amount"].sum()), 2) if not payments.empty else 0.0,
        "unmatched_received": round(float(payments["Unmatched"].clip(lower=0).sum()), 2)
        if not payments.empty else 0.0,
    }
