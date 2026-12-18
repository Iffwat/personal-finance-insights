"""CSV / Excel export of transactions."""
import io

import pandas as pd

EXPORT_COLUMNS = ["Date", "Description", "Amount", "Balance", "Category", "Type", "Overridden"]


def export_frame(df):
    """Transactions in a clean, user-facing column order."""
    cols = [c for c in EXPORT_COLUMNS if c in df.columns]
    out = df[cols].copy()
    if "Date" in out.columns:
        out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.date
    return out.reset_index(drop=True)


def to_csv_bytes(df):
    # utf-8-sig so Excel opens it with the right encoding.
    return export_frame(df).to_csv(index=False).encode("utf-8-sig")


def to_excel_bytes(df):
    """Workbook with Transactions, Category Summary and Monthly Summary sheets."""
    tx = export_frame(df)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        tx.to_excel(writer, sheet_name="Transactions", index=False)
        if not tx.empty:
            (
                tx.groupby(["Type", "Category"])["Amount"]
                .agg(["count", "sum"]).reset_index()
                .rename(columns={"count": "Transactions", "sum": "Total"})
                .to_excel(writer, sheet_name="Category Summary", index=False)
            )
            monthly = tx.dropna(subset=["Date"]).copy()
            monthly["Month"] = pd.to_datetime(monthly["Date"]).dt.to_period("M").astype(str)
            (
                monthly.pivot_table(index="Month", columns="Type", values="Amount",
                                    aggfunc="sum", fill_value=0)
                .reset_index()
                .to_excel(writer, sheet_name="Monthly Summary", index=False)
            )
    return buffer.getvalue()
