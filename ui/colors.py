"""One colour per category, the same in every chart."""
import hashlib

# Fixed colours for the built-in categories; anything else gets a stable
# colour from FALLBACK chosen by the category name.
CATEGORY_COLORS = {
    "Food & Dining": "#ff7f50",
    "Groceries": "#2ecc71",
    "Fuel": "#e74c3c",
    "Toll & Parking": "#c0392b",
    "Transport": "#e67e22",
    "Vehicle Commitment": "#d35400",
    "Shopping": "#9b59b6",
    "Convenience Stores": "#f39c12",
    "Subscriptions & Digital Services": "#3498db",
    "Utilities & Bills": "#1abc9c",
    "Other Internal Transfer": "#b2bec3",
    "Insurance / Takaful": "#16a085",
    "Personal Care": "#fd79a8",
    "Health": "#00cec9",
    "Entertainment": "#a29bfe",
    "Family Support": "#fdcb6e",
    "Cash Withdrawal": "#95a5a6",
    "Person-to-Person Transfer": "#74b9ff",
    "Savings / Tabung": "#00b4d8",
    "Tabung Withdrawal": "#48cae4",
    "Investment / ASB": "#775dd0",
    "Salary / Income": "#00e396",
    "Expense Reimbursement": "#55efc4",
    "Other": "#7f8c8d",
}
FALLBACK = ["#008ffb", "#feb019", "#ff4560", "#775dd0", "#00e396", "#e17055",
            "#6c5ce7", "#00b894", "#fab1a0", "#81ecec"]


def category_color(category):
    if category in CATEGORY_COLORS:
        return CATEGORY_COLORS[category]
    digest = hashlib.md5(str(category).encode("utf-8")).digest()
    return FALLBACK[digest[0] % len(FALLBACK)]


def color_map(categories):
    """{category: colour} for Plotly's color_discrete_map."""
    return {c: category_color(c) for c in categories}
