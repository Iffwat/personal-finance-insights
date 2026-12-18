import pandas as pd
import numpy as np

# Ordered rules: merchant-specific rules are evaluated before generic bank
# transfers because QR merchant payments may also be labelled "IBK FUND TFR".
RULES = [
    {"keywords": ["wtdrw future", "wtdrw tabung"], "category": "Tabung Withdrawal", "type_override": "Internal Transfer"},
    {"keywords": ["fund future", "tabung future"], "category": "Savings / Tabung", "type_override": "Internal Transfer"},
    {"keywords": ["booster future"], "category": "Other Internal Transfer", "type_override": "Internal Transfer"},
    {"keywords": ["amanah saham", "asnb transfer", "asb transfer"], "category": "Investment / ASB", "type_override": "Investment"},
    {"keywords": ["salary", "gaji", "payroll", "emolumen", "allowance", "elaun", "bonus", "dividen", "dividend", "incentive"], "category": "Salary / Income", "type_override": "Income"},
    {"keywords": ["claim"], "category": "Expense Reimbursement", "type_override": "Reimbursement"},
    {"keywords": ["spotify", "apple.com/bill", "openai", "chatgpt", "netflix", "youtube", "disney", "hbo", "viu", "steam"], "category": "Subscriptions & Digital Services"},
    {"keywords": ["petronas", "shell", "petron", "caltex", "setel fuel"], "category": "Fuel"},
    {"keywords": ["plus-", "plus highway", "lebuhraya", "toll", "ldp", "kesas", "elite"], "category": "Toll & Parking"},
    {"keywords": ["grab-", "grab car", "myrapid", "rapidkl", "lrt", "mrt", "ktm", "parking", "maxim", "indriver"], "category": "Transport"},
    {"keywords": ["zus coffee", "foodpanda", "grabfood", "grab food", "mcdonald", "kfc", "pizza hut", "domino", "tealive", "starbucks", "restaurant", "restoran", "kedai makan", "mamak", "cafe", "coffee", "bakery", "ayam gepuk", "warong", "breakfast station", "food empire"], "category": "Food & Dining"},
    {"keywords": ["mydin", "giant", "tesco", "aeon", "jaya grocer", "99 speedmart", "lotus", "cold storage", "econsave", "village grocer", "supermarket", "pasar raya"], "category": "Groceries"},
    {"keywords": ["7-eleven", "7 eleven", "kk mart", "mynews", "99-mynews", "my news"], "category": "Convenience Stores"},
    {"keywords": ["shopee", "lazada", "zalora", "amazon", "taobao", "h&m", "uniqlo", "parkson", "sogo", "padini", "mr diy"], "category": "Shopping"},
    {"keywords": ["insurans", "insurance", "takaful", "great eastern", "allianz", "prudential", "aia ", "etiqa", "zurich"], "category": "Insurance / Takaful"},
    {"keywords": ["tnb", "tenaga nasional", "syabas", "indah water", "unifi", "maxis", "celcom", "digi", "astro", "utility", "bill payment"], "category": "Utilities & Bills"},
    {"keywords": ["barber", "salon"], "category": "Personal Care"},
    {"keywords": ["duit keta", "axia"], "category": "Vehicle Commitment"},
    {"keywords": ["duit berkat", "family"], "category": "Family Support"},
    {"keywords": ["atm withdrawal", "cash withdrawal", "pengeluaran tunai", "cdm"], "category": "Cash Withdrawal"},
    # Only generic/unidentified transfers reach this rule. Known merchant QR
    # payments have already been classified above.
    {"keywords": ["transfer to", "transfer from", "transfer drpd", "ibk fund tfr", "duitnow qr", "mae qr", "fund transfer"], "category": "Person-to-Person Transfer", "type_override": "External Transfer"},
]

def _normalize_owner_names(owner_names):
    """Return lower-cased, non-empty owner name fragments."""
    if not owner_names:
        return ()
    if isinstance(owner_names, str):
        owner_names = owner_names.split(",")
    return tuple(
        name.strip().lower().rstrip("*").strip()
        for name in owner_names
        if name and name.strip().rstrip("*").strip()
    )


def categorize_transaction(description: str, amount: float = 0.0, owner_names=()):
    """Return (category, type override); internal transfers are not income/expense.

    ``owner_names`` are the account holder's names as they appear on the
    statement (configured in the app settings). Transfers whose counterparty is
    one of these names are treated as movements between the user's own accounts.
    """
    desc = str(description or "").lower().strip()
    # Match named own-account destinations (Future/Tabung and Booster) first.
    for rule in RULES[:3]:
        if any(keyword in desc for keyword in rule["keywords"]):
            return rule["category"], rule.get("type_override")
    # Rows where the counterparty is the account holder's own name and the
    # memo is a wallet/budget label are account allocations, not spend.
    names = _normalize_owner_names(owner_names)
    if names and any(name in desc for name in names):
        if "toll" in desc:
            return "Toll Allocation", "Internal Transfer"
        if "insurans" in desc or "insurance" in desc:
            return "Insurance Allocation", "Internal Transfer"
        if "game" in desc:
            return "Entertainment Allocation", "Internal Transfer"
        return "Other Internal Transfer", "Internal Transfer"
    for rule in RULES[3:]:
        if any(keyword in desc for keyword in rule["keywords"]):
            return rule["category"], rule.get("type_override")
    return "Other", None

def process_transactions(df: pd.DataFrame, owner_names=()) -> pd.DataFrame:
    clean = df.copy()

    def parse_amount(value):
        if pd.isna(value) or value is None:
            return 0.0
        text = str(value).replace("$", "").replace("RM", "").replace(",", "").strip()
        if text.startswith("(") and text.endswith(")"):
            text = "-" + text[1:-1]
        try:
            return float(text)
        except (TypeError, ValueError):
            return 0.0

    clean["Amount"] = clean["Amount"].apply(parse_amount)
    categories, types = [], []
    for _, row in clean.iterrows():
        category, override = categorize_transaction(
            row.get("Description", ""), row["Amount"], owner_names
        )
        categories.append(category)
        types.append(override or ("Income" if row["Amount"] >= 0 else "Expense"))
    clean["Category"] = categories
    clean["Type"] = types
    return clean


ALLOCATION_CATEGORIES = [
    "Toll Allocation", "Insurance Allocation", "Entertainment Allocation",
]
TRANSACTION_TYPES = [
    "Income", "Expense", "Internal Transfer", "External Transfer",
    "Investment", "Reimbursement",
]


def known_categories(extra=()):
    """All categories the rules can produce, plus any extra (e.g. from data)."""
    cats = {rule["category"] for rule in RULES}
    cats.update(ALLOCATION_CATEGORIES)
    cats.update({"Other", "Other Internal Transfer"})
    cats.update(c for c in extra if isinstance(c, str) and c)
    return sorted(cats)


def apply_overrides(df: pd.DataFrame, overrides: dict) -> pd.DataFrame:
    """Apply manual {tx_hash: (category, type)} overrides on top of the rules.

    Adds a boolean ``Overridden`` column so the UI can show which rows were
    changed by hand.
    """
    result = df.copy()
    result["Overridden"] = False
    if not overrides or "tx_hash" not in result.columns:
        return result
    for idx, tx_hash in result["tx_hash"].items():
        override = overrides.get(tx_hash)
        if not override:
            continue
        category, tx_type = override
        if category:
            result.at[idx, "Category"] = category
        if tx_type:
            result.at[idx, "Type"] = tx_type
        result.at[idx, "Overridden"] = True
    return result
