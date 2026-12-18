"""Running-balance reconciliation for parsed statements.

Each statement row carries the account balance after the transaction, so
``previous balance + amount`` must equal the row's balance. A mismatch means a
row was dropped, parsed with the wrong amount or sign, or two rows were merged.
"""
import pandas as pd

TOLERANCE = 0.01


def reconcile_balances(df: pd.DataFrame, opening_balance=None, tolerance=TOLERANCE):
    """Return a DataFrame of rows whose running balance does not reconcile.

    Columns: Row (1-based position), Date, Description, Amount,
    Expected Balance, Statement Balance, Difference. An empty result means the
    statement reconciles (or carries no balance column to check).
    """
    columns = [
        "Row", "Date", "Description", "Amount",
        "Expected Balance", "Statement Balance", "Difference",
    ]
    if df is None or df.empty or "Balance" not in df.columns:
        return pd.DataFrame(columns=columns)

    issues = []
    previous = opening_balance
    for position, (_, row) in enumerate(df.iterrows(), start=1):
        amount = pd.to_numeric(row.get("Amount"), errors="coerce")
        balance = pd.to_numeric(row.get("Balance"), errors="coerce")
        if pd.isna(balance):
            previous = None
            continue
        if previous is not None and not pd.isna(amount):
            expected = round(float(previous) + float(amount), 2)
            difference = round(float(balance) - expected, 2)
            if abs(difference) > tolerance:
                issues.append({
                    "Row": position,
                    "Date": row.get("Date"),
                    "Description": row.get("Description"),
                    "Amount": float(amount),
                    "Expected Balance": expected,
                    "Statement Balance": float(balance),
                    "Difference": difference,
                })
        previous = float(balance)

    return pd.DataFrame(issues, columns=columns)
