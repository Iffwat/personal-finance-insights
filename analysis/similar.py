"""Copy your manual edits to other transactions with the same merchant or person."""
import pandas as pd

from analysis.merchants import merchant_key

# Categories that only mean "not sorted yet".
UNSORTED = ("Other", "Person-to-Person Transfer")
COLUMNS = ["Apply", "tx_hash", "Date", "Merchant", "Amount", "Category", "New Category",
           "New Type", "Description"]


def similar_to_edits(df, owner_names=()):
    """Unedited rows that could follow one of your manual edits.

    Rows match on merchant (or person) name and direction (money in or out).
    Merchants you edited in two different ways are left out.
    Transfers under your own name (``owner_names``) are never offered. ``Apply`` is
    pre-ticked only when none of that merchant's unedited rows has a specific
    category yet, so a mix of purposes is left for you to choose.
    """
    if df is None or df.empty or not df["Overridden"].any():
        return pd.DataFrame(columns=COLUMNS)
    data = df.assign(Merchant=df["Description"].map(merchant_key), In=df["Amount"] > 0)
    for name in owner_names:
        name = str(name).strip().rstrip("*").strip().upper()
        if name:
            # Banks cut long names short, so a long enough start of the name counts.
            own = data["Merchant"].map(
                lambda m: name in m or (len(m) >= 12 and name.startswith(m)))
            data = data[~own]
    keys = ["Merchant", "In"]
    edits = data[data["Overridden"] & (data["Merchant"] != "")]
    edits = edits[keys + ["Category", "Type"]].drop_duplicates()
    edits = edits.drop_duplicates(keys, keep=False)
    edits = edits.rename(columns={"Category": "New Category", "Type": "New Type"})

    rows = data[~data["Overridden"] & data["tx_hash"].notna()].merge(edits, on=keys)
    if rows.empty:
        return pd.DataFrame(columns=COLUMNS)
    unsorted = rows["Category"].isin(UNSORTED)
    rows["Apply"] = unsorted.groupby([rows["Merchant"], rows["In"]]).transform("all").astype(bool)
    rows = rows[(rows["Category"] != rows["New Category"]) | (rows["Type"] != rows["New Type"])]
    return rows.sort_values(["Merchant", "Date"])[COLUMNS].reset_index(drop=True)
