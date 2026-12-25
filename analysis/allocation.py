"""Money plans: how a lump sum is intended to be divided. Planning only."""


def clean_items(rows):
    """Tidy editor rows into [{"purpose", "amount", "done"}], dropping blank rows.

    Raises ValueError for a negative amount or an amount with no purpose.
    """
    items = []
    for row in rows:
        purpose = row.get("purpose")
        purpose = purpose.strip() if isinstance(purpose, str) else ""
        amount = row.get("amount")
        # NaN (an empty cell in a table) is the only value unequal to itself.
        amount = 0.0 if amount is None or amount != amount else round(float(amount), 2)
        if not purpose and not amount:
            continue
        if not purpose:
            raise ValueError(f"Say what the RM {amount:,.2f} is for.")
        if amount < 0:
            raise ValueError("Amounts cannot be negative.")
        done = row.get("done")
        items.append({"purpose": purpose, "amount": amount, "done": bool(done) if done == done else False})
    return items


def summarise(total, items):
    """Totals for a plan. ``left`` is negative when more is allocated than there is."""
    total = round(float(total or 0), 2)
    allocated = round(sum(item["amount"] for item in items), 2)
    used = round(sum(item["amount"] for item in items if item["done"]), 2)
    return {
        "total": total,
        "allocated": allocated,
        "left": round(total - allocated, 2),
        "used": used,
    }


# Published guidance behind the suggested order: expensive debt, then an
# emergency fund, then investing. None of these gives percentages for extra
# money, so the "enjoy / other" share is this app's own default.
SOURCES = [
    ("US SEC, Saving and Investing",
     "https://www.sec.gov/investor/pubs/sec-guide-to-savings-and-investing.pdf",
     "Pay off high-interest debt (about 8% a year or above) before saving and investing."),
    ("Financial Education Network (Bank Negara Malaysia and Securities Commission)",
     "https://www.fenetwork.my/financial-literacy-webinar/",
     "Keep 3 to 6 months of expenses for emergencies."),
    ("Tips to be financially prepared (on Bank Negara Malaysia's museum site)",
     "https://museum.bnm.gov.my/lat/Section/files/TIPS_ON_HOW_TO_BE_FINANCIALLY_PREPARED.pdf",
     "Keep an emergency fund of at least 6 months of expenses."),
    ("US Consumer Financial Protection Bureau, emergency fund guide",
     "https://www.consumerfinance.gov/an-essential-guide-to-building-an-emergency-fund/",
     "Consider putting all or part of one-off money into savings."),
]


def suggest_split(total, debt, savings, monthly_essentials, months=6, other_share=20):
    """Divide ``total``: a share for anything you like, then debt, emergency, invest.

    Returns [{"purpose", "amount", "percent"}] summing to ``total``.
    """
    total = max(round(float(total or 0), 2), 0.0)
    other = round(total * min(max(other_share, 0), 100) / 100, 2)
    rest = total - other
    pay_debt = round(min(max(float(debt or 0), 0.0), rest), 2)
    rest -= pay_debt
    gap = max(float(monthly_essentials or 0) * months - max(float(savings or 0), 0.0), 0.0)
    emergency = round(min(gap, rest), 2)
    parts = [
        ("Pay off high-interest debt", pay_debt),
        ("Emergency fund", emergency),
        ("Invest", round(rest - emergency, 2)),
        ("Other / enjoy", other),
    ]
    return [{"purpose": name, "amount": amount,
             "percent": round(amount / total * 100, 1) if total else 0.0}
            for name, amount in parts]
