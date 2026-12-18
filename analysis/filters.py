"""Sidebar filter logic, kept free of Streamlit so it can be tested."""


def apply_filters(df, years=None, months=None, date_range=None, types=None,
                  categories=None, keyword="", amount_range=None):
    """Return the rows of ``df`` matching every given filter.

    Empty/None filters are ignored. ``keyword`` is a case-insensitive plain
    text search in Description (not a regex, so "(" or "*" are safe).
    ``amount_range`` is (min, max) on the absolute amount, inclusive.
    """
    out = df.copy()
    if years:
        out = out[out["year"].isin(years)]
    if months:
        out = out[out["month"].isin(months)]
    if date_range and all(date_range) and out["Date"].notna().any():
        start, end = date_range
        out = out[(out["Date"].dt.date >= start) & (out["Date"].dt.date <= end)]
    if types:
        out = out[out["Type"].isin(types)]
    if categories:
        out = out[out["Category"].isin(categories)]
    keyword = (keyword or "").strip()
    if keyword:
        out = out[out["Description"].str.contains(keyword, case=False, na=False, regex=False)]
    if amount_range is not None:
        low, high = amount_range
        out = out[out["Amount"].abs().between(low, high)]
    return out
