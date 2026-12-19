"""Rule-based transaction categorization.

Default rules live in ``default_rules.json`` next to this module. User rules
(created in the app's Rules editor and stored in SQLite) are checked first.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

DEFAULT_RULES_PATH = Path(__file__).with_name("default_rules.json")


def load_default_rules(path=DEFAULT_RULES_PATH):
    """Load the ordered default rules as dicts with keywords/category/type/priority."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    rules = []
    for rule in data["rules"]:
        rules.append({
            "keywords": [str(k) for k in rule["keywords"]],
            "category": rule["category"],
            "type_override": rule.get("type"),
            "priority": bool(rule.get("priority", False)),
        })
    return rules


# Ordered rules: merchant-specific rules are evaluated before generic bank
# transfers because QR merchant payments may also be labelled "IBK FUND TFR".
RULES = load_default_rules()


@lru_cache(maxsize=4096)
def keyword_pattern(keyword):
    """Compile a keyword to a case-insensitive regex.

    Plain keywords match whole words: "shell" matches "SHELL KL" but not
    "SHELLAC". The boundary is only enforced on a side that ends in a letter
    or digit, so "grab-" still matches "GRAB-FOOD" and "plus-" matches
    "PLUS-KAJANG". Keywords starting with "re:" are used as raw regexes.
    """
    keyword = str(keyword)
    if keyword.startswith("re:"):
        return re.compile(keyword[3:], re.IGNORECASE)
    text = keyword.lower()
    body = re.escape(text)
    if text[:1].isalnum():
        body = r"(?<![a-z0-9])" + body
    if text[-1:].isalnum():
        body = body + r"(?![a-z0-9])"
    return re.compile(body, re.IGNORECASE)


def matches_keyword(description, keyword):
    try:
        return keyword_pattern(keyword).search(description) is not None
    except re.error:
        return False


def _rule_matches(rule, desc):
    return any(matches_keyword(desc, kw) for kw in rule["keywords"])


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


def categorize_transaction(description: str, amount: float = 0.0, owner_names=(),
                           custom_rules=(), rules=None):
    """Return (category, type override); internal transfers are not income/expense.

    Order: default rules marked priority (own Tabung/Booster accounts), then
    the owner-name check, then the user's ``custom_rules``, then the remaining
    default rules. Movements between the user's own accounts are settled
    first so a broad custom keyword (e.g. a branch name that also appears in
    transfer memos) cannot turn them into spending. ``owner_names`` are the
    account holder's names as printed on the statement.
    """
    desc = str(description or "").lower().strip()
    rules = RULES if rules is None else rules

    for rule in rules:
        if rule.get("priority") and _rule_matches(rule, desc):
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

    for rule in custom_rules:
        if _rule_matches(rule, desc):
            return rule["category"], rule.get("type_override") or None

    for rule in rules:
        if not rule.get("priority") and _rule_matches(rule, desc):
            return rule["category"], rule.get("type_override")
    return "Other", None

def process_transactions(df: pd.DataFrame, owner_names=(), custom_rules=()) -> pd.DataFrame:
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
    # Rules depend only on the description, so categorize each distinct
    # description once (statements repeat the same merchants many times).
    descriptions = clean["Description"].fillna("").astype(str) if "Description" in clean else pd.Series("", index=clean.index)
    owner_names = _normalize_owner_names(owner_names)
    lookup = {
        desc: categorize_transaction(desc, 0.0, owner_names, custom_rules)
        for desc in descriptions.unique()
    }
    results = descriptions.map(lookup)
    clean["Category"] = results.map(lambda r: r[0])
    overrides = results.map(lambda r: r[1])
    default_type = clean["Amount"].map(lambda a: "Income" if a >= 0 else "Expense")
    clean["Type"] = overrides.where(overrides.notna(), default_type)
    return clean


ALLOCATION_CATEGORIES = [
    "Toll Allocation", "Insurance Allocation", "Entertainment Allocation",
]
TRANSACTION_TYPES = [
    "Income", "Expense", "Internal Transfer", "External Transfer",
    "Investment", "Reimbursement", "Refund",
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
